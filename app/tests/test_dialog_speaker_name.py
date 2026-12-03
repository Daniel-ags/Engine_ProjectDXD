from types import SimpleNamespace
from unittest.mock import patch

from app.data.database.database import DB
from app.engine import dialog, engine, fonts, game_state
from app.engine.dialog_log import DialogLog
from app.tests.engine_harness import EngineTestCase


class DialogSpeakerNameTests(EngineTestCase):
    '''
    A unit speaks under its nid, but the dialog log and the nametag show its name
    '''
    def setUp(self):
        super().setUp()
        fonts.load_fonts(headless=True)
        game_state.game.unit_registry = {}
        DB.units.get('Seth').name = 'Sir Seth'

    def test_unit_not_in_game_shows_its_prefab_name(self):
        self.assertEqual(dialog.speaker_name('Seth'), 'Sir Seth')

    def test_unit_in_game_shows_its_current_name(self):
        game_state.game.unit_registry['Seth'] = SimpleNamespace(nid='Seth', name='Seth the Silver', portrait_nid=None)
        self.assertEqual(dialog.speaker_name('Seth'), 'Seth the Silver')

    def test_other_speakers_show_as_written(self):
        self.assertEqual(dialog.speaker_name('Mysterious Voice'), 'Mysterious Voice')

    def test_dialog_log_shows_name_and_keeps_nid(self):
        log = DialogLog()
        log.append('Seth', 'Princess!', None)
        self.assertEqual(log.ui.entries[-1].name, 'Sir Seth')
        self.assertEqual(log.save(), [('Seth', 'Princess!', None)])

    def test_dialog_log_shows_given_name(self):
        log = DialogLog()
        log.append('SethAngry', 'Halt!', 'Seth')
        self.assertEqual(log.ui.entries[-1].name, 'Seth')
        restored = DialogLog.restore(log.save())
        self.assertEqual(restored.ui.entries[-1].name, 'Seth')
        self.assertEqual(restored.save(), [('SethAngry', 'Halt!', 'Seth')])

    def test_dialog_log_restores_entries_saved_without_a_name(self):
        log = DialogLog.restore([('Seth', 'Princess!')])
        self.assertEqual(log.ui.entries[-1].name, 'Sir Seth')
        self.assertEqual(log.save(), [('Seth', 'Princess!', None)])

    def test_log_dialog_action_saved_without_a_name(self):
        from app.engine import action
        game_state.game.dialog_log = DialogLog()
        saved = action.LogDialog('Seth', 'Princess!', None).save()[1]
        del saved['name']
        action.LogDialog.restore(saved).do()
        self.assertEqual(game_state.game.dialog_log.ui.entries[-1].name, 'Sir Seth')

    def test_nametag_shows_name(self):
        box = dialog.Dialog('Princess!', speaker='Seth')
        box.warp_speed()
        box.state = dialog.DialogState.WAIT
        with patch.object(dialog.Dialog, 'draw_nametag') as draw_nametag:
            box.draw(engine.create_surface((240, 160)))
        draw_nametag.assert_called_once()
        self.assertEqual(draw_nametag.call_args.args[1], 'Sir Seth')

    def nametag(self, box: dialog.Dialog) -> str:
        box.warp_speed()
        box.state = dialog.DialogState.WAIT
        with patch.object(dialog.Dialog, 'draw_nametag') as draw_nametag:
            box.draw(engine.create_surface((240, 160)))
        draw_nametag.assert_called_once()
        return draw_nametag.call_args.args[1]

    def test_nametag_shows_given_name(self):
        self.assertEqual(self.nametag(dialog.Dialog('Halt!', speaker='Seth', name='???')), '???')
        # Even with no speaker at all
        self.assertEqual(self.nametag(dialog.Dialog('Halt!', speaker='', name='???')), '???')

    def test_event_logs_given_name(self):
        harness = self.start_harness()
        harness.start_level('0')
        harness.run_until_state('free')
        harness.start_event('speak_style;john_angry;Speaker=JohnAngry;Name=John\n'
                            'speak;john_angry;Now I am mad\n'
                            'speak;Seth;Halt!;Name=???')
        harness.click_through_events = True
        harness.run_until_state('free', 3000)
        self.assertEqual(game_state.game.dialog_log.save(),
                         [('JohnAngry', 'Now I am mad', 'John'), ('Seth', 'Halt!', '???')])
        self.assertEqual([entry.name for entry in game_state.game.dialog_log.ui.entries], ['John', '???'])
