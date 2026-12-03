'''
Units that walk through others: one with the pass_through hook walks through
enemies, and anyone walks through an enemy with the can_be_passed_through
hook. Neither may end its move on another unit, and a move stopped short on
the way never leaves two units on one tile.
'''
from app.data.database.components import ComponentData
from app.data.database.database import DB
from app.data.database.skills import SkillPrefab
from app.engine import action, engine
from app.engine.movement import movement_funcs
from app.engine.movement.unit_path_movement_component import UnitPathMovementComponent
from app.engine.skill_components.movement_components import CanBePassed, Pass
from app.tests.engine_harness import EngineTestCase

# The Prologue: Eirika and Seth, player units, and the fighters 101 and 102.
# Row 5 is plains from x = 4 to x = 9, and at x = 6 cliffs stand above and
# below it, so a unit there blocks the way along the row
LEVEL = '0'

class PassThroughMovementTests(EngineTestCase):
    project = 'default.ltproj'

    def setUp(self):
        super().setUp()
        DB.skills.append(SkillPrefab('TestPass', 'TestPass', '', components=ComponentData([Pass()])))
        DB.skills.append(SkillPrefab('TestCanBePassed', 'TestCanBePassed', '', components=ComponentData([CanBePassed()])))
        self.harness = self.start_harness()
        self.harness.click_through_events = True
        self.harness.start_level(LEVEL)
        self.harness.run_until_state('free', 5000)
        self.game = self.harness.game
        self.seth = self.game.get_unit('Seth')
        self.fighter_101 = self.game.get_unit('101')
        self.fighter_102 = self.game.get_unit('102')
        self.place(self.game.get_unit('Eirika'), (3, 4))
        self.place(self.seth, (4, 5))
        self.place(self.fighter_102, (6, 5))
        self.place(self.fighter_101, (7, 5))

    def place(self, unit, pos):
        action.do(action.Teleport(unit, pos))

    def give(self, unit, skill_nid):
        action.do(action.AddSkill(unit, skill_nid))

    def walk(self, unit, goal):
        '''Walks unit along its row to goal, as a Move does, and returns where it ends'''
        x, y = unit.position
        path = [(gx, y) for gx in range(goal[0], x - 1, -1)]
        movement = UnitPathMovementComponent(unit, path)
        time = engine.get_time()
        while movement.active:
            time += 100
            movement.update(time)
        return unit.position

    def occupants(self, pos):
        return [unit for unit in self.game.units if unit.position == pos]

    # The board and its checks
    def test_an_enemy_blocks_the_way(self):
        self.assertFalse(self.game.board.can_move_through('player', (6, 5)))
        self.assertFalse(movement_funcs.check_position(self.seth, (6, 5), is_final_pos=False))

    def test_an_enemy_that_can_be_passed_does_not_block_the_way(self):
        self.give(self.fighter_102, 'TestCanBePassed')
        self.assertTrue(self.game.board.can_move_through('player', (6, 5)))
        self.assertTrue(self.game.board.can_move_through_ally_block('player', (6, 5)))
        self.assertTrue(movement_funcs.check_position(self.seth, (6, 5), is_final_pos=False))

    def test_no_one_stops_on_an_enemy_that_can_be_passed(self):
        self.give(self.fighter_102, 'TestCanBePassed')
        self.assertFalse(movement_funcs.check_position(self.seth, (6, 5), is_final_pos=True))

    def test_valid_moves_reach_past_an_enemy_that_can_be_passed(self):
        self.place(self.fighter_101, (10, 7))
        self.assertNotIn((7, 5), self.game.path_system.get_valid_moves(self.seth))
        self.give(self.fighter_102, 'TestCanBePassed')
        self.assertIn((7, 5), self.game.path_system.get_valid_moves(self.seth))

    # Walking
    def test_walks_through_an_enemy_that_can_be_passed(self):
        self.place(self.fighter_101, (10, 7))
        self.give(self.fighter_102, 'TestCanBePassed')
        self.assertEqual(self.walk(self.seth, (8, 5)), (8, 5))

    def test_stopped_by_an_enemy_after_one_that_can_be_passed(self):
        '''101, unseen in fog, stops Seth after he walks through 102: he goes back to the tile before 102'''
        self.give(self.fighter_102, 'TestCanBePassed')
        self.assertEqual(self.walk(self.seth, (8, 5)), (5, 5))
        self.assertEqual(self.occupants((6, 5)), [self.fighter_102])

    def test_stopped_by_an_enemy_that_can_be_passed_on_the_goal(self):
        '''101, unseen in fog, stands on Seth's goal: he goes back to the tile before 102'''
        self.give(self.fighter_102, 'TestCanBePassed')
        self.give(self.fighter_101, 'TestCanBePassed')
        self.assertEqual(self.walk(self.seth, (7, 5)), (5, 5))
        self.assertEqual(self.occupants((6, 5)), [self.fighter_102])

    def test_pass_stopped_by_an_enemy_on_the_goal(self):
        '''Seth, with Pass, walks through 102, but 101, unseen in fog, stands on his goal'''
        self.give(self.seth, 'TestPass')
        self.assertEqual(self.walk(self.seth, (7, 5)), (5, 5))
        self.assertEqual(self.occupants((6, 5)), [self.fighter_102])

    def test_pass_walks_through_enemies(self):
        self.give(self.seth, 'TestPass')
        self.assertEqual(self.walk(self.seth, (8, 5)), (8, 5))
