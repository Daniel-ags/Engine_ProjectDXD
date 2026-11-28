import unittest
from types import SimpleNamespace

from app.tests.engine_harness import EngineTestCase

# testing_proj level 0: Eirika (4, 5) and Seth (4, 4) against the generic
# fighters 101 (9, 6) and 102 (8, 6), with O'Neill guarding (10, 8)
LEVEL = '0'

class GameBoardTests(EngineTestCase):
    '''
    The board's grids hold only the tiles with something in them: a tile
    emptied again leaves no entry behind
    '''

    def setUp(self):
        super().setUp()
        harness = self.start_harness()
        harness.start_level(LEVEL)
        harness.run_until_state('free')
        self.game = harness.game
        self.board = self.game.board
        self.eirika = self.game.get_unit('Eirika')

    def test_moving_a_unit_leaves_no_empty_tile_behind(self):
        board = self.board
        board.remove_unit((4, 5), self.eirika)
        self.assertNotIn((4, 5), board.unit_grid)
        self.assertNotIn((4, 5), board.team_grid)
        self.assertIsNone(board.get_unit((4, 5)))
        self.assertEqual([], board.get_units((4, 5)))
        self.assertIsNone(board.get_team((4, 5)))
        board.set_unit((0, 0), self.eirika)
        self.assertIs(self.eirika, board.get_unit((0, 0)))
        self.assertEqual('player', board.get_team((0, 0)))

    def test_vision_moves_with_the_unit(self):
        board = self.board
        grid = board.fog_of_war_grids['player']
        board.update_fow((4, 5), self.eirika, 1)
        self.assertEqual({(4, 5), (3, 5), (5, 5), (4, 4), (4, 6)},
                         {pos for pos, seers in grid.items() if 'Eirika' in seers})
        board.update_fow((0, 0), self.eirika, 0)
        self.assertEqual({(0, 0)}, {pos for pos, seers in grid.items() if 'Eirika' in seers})
        board.update_fow(None, self.eirika, 0)
        self.assertFalse(any('Eirika' in seers for seers in grid.values()))

    def test_vision_is_taken_from_the_team_it_was_given_to(self):
        '''A unit that changed team since it last looked loses its old team's vision'''
        board = self.board
        board.update_fow((0, 0), self.eirika, 0)
        self.eirika.team = 'enemy'
        board.update_fow((1, 1), self.eirika, 0)
        self.assertFalse(any('Eirika' in seers for seers in board.fog_of_war_grids['player'].values()))
        self.assertIn('Eirika', board.fog_of_war_grids['enemy'][(1, 1)])

    def test_fog_and_vision_regions_come_and_go(self):
        board = self.board
        fog = SimpleNamespace(nid='fog', position=(1, 1), sub_nid='1', get_all_positions=lambda: [(1, 1)])
        vision = SimpleNamespace(nid='vision', position=(6, 6), sub_nid='0', get_all_positions=lambda: [(6, 6)])
        board.add_fog_region(fog)
        board.add_vision_region(vision)
        self.assertEqual({(1, 1), (0, 1), (2, 1), (1, 0), (1, 2)}, set(board.fog_regions))
        self.assertEqual({(6, 6)}, set(board.vision_regions))
        board.remove_fog_region(fog)
        board.remove_vision_region(vision)
        self.assertEqual({}, board.fog_regions)
        self.assertEqual({}, board.vision_regions)
        self.assertNotIn('fog', board.fog_region_set)

    def test_auras_come_and_go(self):
        board = self.board
        skill = SimpleNamespace(uid=999)
        board.add_aura((2, 2), skill, 'Ally')
        self.assertEqual({(999, 'Ally')}, board.get_auras((2, 2)))
        board.remove_aura((2, 2), skill)
        self.assertNotIn((2, 2), board.aura_grid)
        self.assertEqual(set(), board.get_auras((2, 2)))

if __name__ == '__main__':
    unittest.main()
