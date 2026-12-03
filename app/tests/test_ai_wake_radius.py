import unittest

from app.tests.engine_harness import EngineTestCase

# testing_proj level 0: Eirika (4, 5) and Seth (4, 4) against the generic
# fighters 101 (9, 6) and 102 (8, 6), with O'Neill guarding (10, 8).
# 102 is 5 tiles from Eirika, 101 is 6
LEVEL = '0'

class AIWakeRadiusTests(EngineTestCase):
    '''
    With the level var _ai_wake_radius set, an AI unit farther than that from
    every player unit sleeps through its phase
    '''

    def play_enemy_phase(self, script: str = None) -> dict:
        harness = self.start_harness()
        harness.start_level(LEVEL)
        harness.run_until_state('free')
        if script:
            harness.run_event(script)
        game = harness.game
        before = {nid: game.get_unit(nid).position for nid in ('101', '102')}
        harness.end_turn()
        harness.run_until_player_turn(2)
        return {nid: game.get_unit(nid).position != pos for nid, pos in before.items()}

    def test_every_unit_acts_without_it(self):
        self.assertEqual({'101': True, '102': True}, self.play_enemy_phase())

    def test_a_far_unit_sleeps(self):
        self.assertEqual({'101': False, '102': True}, self.play_enemy_phase('level_var;_ai_wake_radius;5'))

if __name__ == '__main__':
    unittest.main()
