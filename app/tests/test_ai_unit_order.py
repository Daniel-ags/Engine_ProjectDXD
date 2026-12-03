import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.tests import engine_harness  # noqa: F401 -- imports the state modules while the sprites are loaded
from app.engine import general_states, target_system

class FakeUnit():
    def __init__(self, nid: str, ai: str, distance: int):
        self.nid = nid
        self.ai = ai
        self.distance = distance

    def get_ai(self) -> str:
        return self.ai

class AIUnitOrderTests(unittest.TestCase):
    '''AIState.first_to_act: which AI unit acts next'''

    def setUp(self):
        self.measured = []
        priorities = {'high': SimpleNamespace(priority=2), 'low': SimpleNamespace(priority=1)}
        def distances(units):
            self.measured.extend(unit.nid for unit in units)
            return [unit.distance for unit in units]
        for patcher in (patch.object(general_states.DB.ai, 'get', side_effect=priorities.get),
                        patch.object(general_states.game, 'target_system', SimpleNamespace(distances_to_closest_enemy=distances))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def first(self, *units: FakeUnit) -> str:
        return general_states.AIState.first_to_act(list(units)).nid

    def test_higher_priority_acts_first_however_far(self):
        self.assertEqual('far', self.first(FakeUnit('near', 'low', 1), FakeUnit('far', 'high', 9)))

    def test_closest_to_an_enemy_acts_first_within_a_priority(self):
        self.assertEqual('near', self.first(FakeUnit('far', 'high', 9), FakeUnit('near', 'high', 1)))

    def test_no_enemy_at_all_counts_as_closest(self):
        '''distance_to_closest_enemy is -1 when there are no enemies'''
        self.assertEqual('none', self.first(FakeUnit('near', 'high', 1), FakeUnit('none', 'high', -1)))

    def test_a_tie_goes_to_the_first(self):
        self.assertEqual('a', self.first(FakeUnit('a', 'high', 3), FakeUnit('b', 'high', 3)))
        self.assertEqual('b', self.first(FakeUnit('b', 'high', 3), FakeUnit('a', 'high', 3)))

    def test_only_the_highest_priority_is_measured(self):
        self.first(FakeUnit('low1', 'low', 1), FakeUnit('high', 'high', 5), FakeUnit('low2', 'low', 2))
        self.assertEqual(['high'], self.measured)

class FakeComponents():
    def __init__(self, hooks: tuple):
        self.hooks = hooks

    def with_hook(self, hook: str) -> list:
        return [hook] if hook in self.hooks else []

class MapUnit():
    def __init__(self, nid: str, team: str, position, decides_enemies: bool = False):
        self.nid = nid
        self.team = team
        self.position = position
        hooks = ('check_enemy',) if decides_enemies else ()
        self.skills = [SimpleNamespace(components=FakeComponents(hooks))]

class ClosestEnemyTests(unittest.TestCase):
    '''TargetSystem.distances_to_closest_enemy'''

    def setUp(self):
        # player and ally are allies; enemy is against both
        alliances = {'player': ['player', 'ally'], 'ally': ['ally', 'player'], 'enemy': ['enemy']}
        patcher = patch.object(target_system.DB.teams, 'get_allies', side_effect=alliances.get)
        patcher.start()
        self.addCleanup(patcher.stop)

    def distances(self, units: list, asked: list) -> list:
        system = target_system.TargetSystem(SimpleNamespace(units=units))
        return system.distances_to_closest_enemy(asked)

    def test_closest_unit_of_an_enemy_team(self):
        a = MapUnit('a', 'enemy', (0, 0))
        b = MapUnit('b', 'enemy', (5, 0))
        units = [a, b, MapUnit('ally', 'ally', (1, 0)), MapUnit('p1', 'player', (3, 3)),
                 MapUnit('p2', 'player', (9, 0)), MapUnit('gone', 'player', None)]
        self.assertEqual([1, 4], self.distances(units, [a, b]))

    def test_no_enemy_is_minus_one(self):
        a = MapUnit('a', 'enemy', (0, 0))
        self.assertEqual([-1], self.distances([a, MapUnit('b', 'enemy', (1, 1))], [a]))

    def test_a_unit_whose_skills_decide_is_asked(self):
        '''An allied unit whose skill makes it an enemy counts; an enemy whose skill says no does not'''
        a = MapUnit('a', 'player', (0, 0))
        turncoat = MapUnit('turncoat', 'ally', (2, 0), decides_enemies=True)
        friend = MapUnit('friend', 'enemy', (1, 0), decides_enemies=True)
        foe = MapUnit('foe', 'enemy', (7, 0))
        verdicts = {'turncoat': True, 'friend': False}
        with patch.object(target_system.skill_system, 'check_enemy', side_effect=lambda u, target: verdicts[u.nid]):
            self.assertEqual([2], self.distances([a, turncoat, friend, foe], [a]))

if __name__ == '__main__':
    unittest.main()
