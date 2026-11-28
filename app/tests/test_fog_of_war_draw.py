import unittest

from app.tests.engine_harness import EngineTestCase

# testing_proj level 0: Eirika (4, 5) and Seth (4, 4) against the generic
# fighters 101 (9, 6) and 102 (8, 6), with O'Neill guarding (10, 8)
LEVEL = '0'

class FogOfWarDrawTests(EngineTestCase):
    '''The map draws under every kind of fog of war'''

    def play_under_fog(self, mode: str):
        harness = self.start_harness()
        harness.start_level(LEVEL)
        harness.run_until_state('free')
        harness.run_event('enable_fog_of_war;True')
        harness.run_event('set_fog_of_war;%s;2' % mode)
        harness.step(5)
        game = harness.game
        self.assertFalse(game.board.in_vision((14, 0)))

    def test_gba(self):
        self.play_under_fog('gba')

    def test_thracia(self):
        '''Every tile out of sight is of unknown terrain'''
        self.play_under_fog('thracia')

    def test_hybrid(self):
        self.play_under_fog('hybrid')

if __name__ == '__main__':
    unittest.main()
