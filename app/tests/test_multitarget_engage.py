import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.engine import action  # noqa: F401 -- avoids a circular import, see test_menu_options
from app.engine.combat import interaction

A = SimpleNamespace(nid='A', sequence_item=False, subitems=[])
B = SimpleNamespace(nid='B', sequence_item=False, subitems=[])

def sequence(*subitems):
    return SimpleNamespace(nid='Sequence', sequence_item=True, subitems=list(subitems))

class MultiTargetEngageTests(unittest.TestCase):
    '''
    The combat solver resolves items[i] against target_positions[i], so engage has to line up one
    item per target. A multi-target sub-item is copied once per extra target, and those copies used
    to go in at the sub-item's index in the original list, which ignored the copies already inserted
    for any earlier multi-target sub-item
    '''
    def pairs(self, main_item, positions):
        captured = {}
        def combat(attacker, main_item, items, target_positions, main_targets, splashes, script, total_rounds):
            captured['pairs'] = [(item.nid, pos) for item, pos in zip(items, target_positions)]
            captured['lengths'] = (len(items), len(target_positions), len(main_targets), len(splashes))
        with patch.object(interaction.item_system, 'splash', lambda unit, item, pos: (pos, [])), \
             patch.object(interaction, 'SimpleCombat', combat), \
             patch.object(interaction, 'game', MagicMock()):
            interaction.engage(SimpleNamespace(nid='Eirika'), positions, main_item, skip=True)
        self.assertEqual(len(set(captured['lengths'])), 1, captured['lengths'])
        return captured['pairs']

    def test_multi_target_item(self):
        self.assertEqual(self.pairs(A, [[(1, 1), (2, 2), (3, 3)]]),
                         [('A', (1, 1)), ('A', (2, 2)), ('A', (3, 3))])

    def test_sequence_multi_target_then_single(self):
        self.assertEqual(self.pairs(sequence(A, B), [[(1, 1), (2, 2)], (3, 3)]),
                         [('A', (1, 1)), ('A', (2, 2)), ('B', (3, 3))])

    def test_sequence_single_then_multi_target(self):
        self.assertEqual(self.pairs(sequence(A, B), [(1, 1), [(3, 3), (4, 4)]]),
                         [('A', (1, 1)), ('B', (3, 3)), ('B', (4, 4))])

    def test_sequence_of_two_multi_target_items(self):
        self.assertEqual(self.pairs(sequence(A, B), [[(1, 1), (2, 2)], [(3, 3), (4, 4)]]),
                         [('A', (1, 1)), ('A', (2, 2)), ('B', (3, 3)), ('B', (4, 4))])

class ChooseTargetsTests(unittest.TestCase):
    '''
    The AI and events start combat against a single position. A multi-target item without
    allow_same_target used to strike that position once per target
    '''
    def choose(self, item, valid, num_targets, allow_same=False):
        game = MagicMock()
        game.target_system.get_valid_targets = lambda unit, subitem: set(valid)
        with patch.object(interaction.item_system, 'num_targets', lambda unit, i: num_targets[i.nid]), \
             patch.object(interaction.item_system, 'allow_same_target', lambda unit, i: allow_same), \
             patch.object(interaction, 'game', game):
            return interaction.choose_targets(SimpleNamespace(nid='Fighter'), (5, 5), item)

    def test_extra_targets_are_the_closest_others(self):
        valid = [(5, 5), (5, 6), (7, 5), (9, 9)]
        self.assertEqual(self.choose(A, valid, {'A': 3}), [[(5, 5), (5, 6), (7, 5)]])

    def test_fewer_targets_when_no_more_are_left(self):
        self.assertEqual(self.choose(A, [(5, 5)], {'A': 2}), [(5, 5)])

    def test_allow_same_target_repeats_the_target(self):
        self.assertEqual(self.choose(A, [(5, 5), (5, 6)], {'A': 2}, allow_same=True), [[(5, 5), (5, 5)]])

    def test_single_target_item(self):
        self.assertEqual(self.choose(A, [], {'A': 1}), [(5, 5)])

    def test_sequence_subitems_take_distinct_targets(self):
        valid = [(5, 5), (5, 6), (6, 6)]
        self.assertEqual(self.choose(sequence(A, B), valid, {'A': 2, 'B': 1}),
                         [[(5, 5), (5, 6)], (6, 6)])

    def test_sequence_with_allow_same_target(self):
        self.assertEqual(self.choose(sequence(A, B), [(5, 5)], {'A': 1, 'B': 2}, allow_same=True),
                         [(5, 5), [(5, 5), (5, 5)]])

if __name__ == '__main__':
    unittest.main()
