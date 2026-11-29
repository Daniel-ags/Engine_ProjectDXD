import unittest

from app.data.database.database import DB
from app.tests.engine_harness import EngineTestCase

# testing_proj level 0 holds the generic fighter 101
LEVEL = '0'
TEMPLATE = '101'
COPY = 'Copy'

class CreateUnitTests(EngineTestCase):
    '''
    create_unit makes a generic copy of a unit, which keeps the template's skills
    '''

    def test_copy_keeps_generic_skills(self):
        DB.levels.get(LEVEL).units.get(TEMPLATE).starting_skills = ['Avoid10']
        harness = self.start_harness()
        harness.start_level(LEVEL)
        harness.run_until_state('free')
        harness.run_event('create_unit;%s;%s' % (TEMPLATE, COPY))
        game = harness.game
        self.assertIn('Avoid10', [skill.nid for skill in game.get_unit(TEMPLATE).skills])
        self.assertIn('Avoid10', [skill.nid for skill in game.get_unit(COPY).skills])

    def test_copy_keeps_affinity(self):
        harness = self.start_harness()
        harness.start_level(LEVEL)
        harness.run_until_state('free')
        harness.run_event('change_affinity;%s;Fire' % TEMPLATE)
        harness.run_event('create_unit;%s;%s' % (TEMPLATE, COPY))
        self.assertEqual(harness.game.get_unit(COPY).affinity, 'Fire')

if __name__ == '__main__':
    unittest.main()
