import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.data.database.database import DB
from app.data.resources.fonts import Font, FontCatalog, adapt_palette_to_font
from app.data.resources.resources import RESOURCES
from app.data.serialization.versions import CURRENT_SERIALIZATION_VERSION
from app.data.validation.db_validation import DBChecker
from app.editor.edit_history import HISTORY
from app.tests.engine_harness import EngineTestCase


class FontCatalogSerializationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='lt_font_palettes_')
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _copy_default_fonts(self) -> Path:
        dst = Path(self.tmp, 'default.ltproj')
        shutil.copytree('default.ltproj', dst)
        return dst

    def test_adapt_palette_preserves_color4_and_alpha(self):
        # 3-tuple inputs normalize to 4-tuples
        two_out = adapt_palette_to_font([(10, 20, 30), (40, 50, 60), (70, 80, 90)], 2)
        self.assertEqual(two_out, [(10, 20, 30, 255), (40, 50, 60, 255)])
        # Alpha is interpolated when expanding 2 -> 3 or 2 -> 5
        three_out = adapt_palette_to_font([(0, 0, 0, 100), (200, 100, 50, 200)], 3)
        self.assertEqual(three_out, [(0, 0, 0, 100), (200, 100, 50, 200), (100, 50, 25, 150)])
        five_out = adapt_palette_to_font([(0, 0, 0, 0), (100, 200, 40, 200)], 5)
        self.assertEqual(len(five_out), 5)
        self.assertEqual(five_out[2], (50, 100, 20, 100))

    def test_deleted_and_renamed_default_palettes_persist_and_profiles_name_safe(self):
        proj = self._copy_default_fonts()
        fonts_dir = proj / 'resources' / 'fonts'

        catalog = FontCatalog()
        catalog.load(str(fonts_dir), {})
        # Delete a default palette, rename another, and add one literally named 'profiles'
        catalog.palette_profiles['ui_3color'].pop('pink', None)
        catalog.palette_profiles['ui_3color']['royal'] = catalog.palette_profiles['ui_3color'].pop('navy')
        catalog.palette_profiles['ui_3color']['profiles'] = [(1, 2, 3, 255), (4, 5, 6, 255), (7, 8, 9, 255)]
        catalog.palette_profiles['dialogue_2color']['custom_ink'] = [(10, 10, 10, 255), (220, 220, 220, 255)]
        catalog.save_resources(str(fonts_dir), repoint=True)

        reloaded = FontCatalog()
        reloaded.load(str(fonts_dir), {})
        self.assertNotIn('pink', reloaded.palette_profiles['ui_3color'])
        self.assertNotIn('navy', reloaded.palette_profiles['ui_3color'])
        self.assertIn('royal', reloaded.palette_profiles['ui_3color'])
        self.assertEqual(
            reloaded.palette_profiles['ui_3color']['profiles'],
            [(1, 2, 3, 255), (4, 5, 6, 255), (7, 8, 9, 255)],
        )
        self.assertIn('custom_ink', reloaded.palette_profiles['dialogue_2color'])

    def test_get_unused_files_keeps_assignments_and_palettes(self):
        proj = self._copy_default_fonts()
        fonts_dir = proj / 'resources' / 'fonts'

        catalog = FontCatalog()
        catalog.load(str(fonts_dir), {})
        catalog.save_resources(str(fonts_dir), repoint=True)

        unused = {os.path.basename(p) for p in catalog.get_unused_files(str(fonts_dir))}
        self.assertNotIn(FontCatalog.ASSIGNMENTS_FILE, unused)
        self.assertNotIn(FontCatalog.PALETTES_FILE, unused)

    def test_autosave_repoint_false_preserves_loc(self):
        proj = self._copy_default_fonts()
        fonts_dir = proj / 'resources' / 'fonts'
        autosave_fonts = Path(self.tmp, 'autosave_fonts')

        catalog = FontCatalog()
        catalog.load(str(fonts_dir), {})
        orig_loc = catalog._loc
        catalog.save_resources(str(autosave_fonts), repoint=False)
        self.assertEqual(catalog._loc, orig_loc)
        self.assertTrue((autosave_fonts / FontCatalog.ASSIGNMENTS_FILE).exists())
        self.assertTrue((autosave_fonts / FontCatalog.PALETTES_FILE).exists())

    def test_legacy_project_preserves_physical_default_color(self):
        proj = self._copy_default_fonts()
        fonts_dir = proj / 'resources' / 'fonts'
        # Remove font_assignments.json to simulate a legacy project
        (fonts_dir / FontCatalog.ASSIGNMENTS_FILE).unlink()
        catalog = FontCatalog()
        catalog.load(str(fonts_dir), {})
        # chapter's fonts.json default_color is 'yellow', not 'white'
        self.assertEqual(catalog.ui_assignments['chapter']['color'], 'yellow')


class FontHistoryAndValidationTests(unittest.TestCase):
    def setUp(self):
        RESOURCES.load('default.ltproj', CURRENT_SERIALIZATION_VERSION)
        DB.load('default.ltproj', CURRENT_SERIALIZATION_VERSION)
        HISTORY.clear()

    def test_undo_redo_and_describe_for_catalog_extras_and_equal_reorder(self):
        orig_choice = dict(RESOURCES.fonts.ui_assignments['ui_choice'])
        RESOURCES.fonts.ui_assignments['ui_choice'] = {'font': 'small', 'color': 'red'}
        HISTORY.commit()
        self.assertIn('edit to', HISTORY.describe(HISTORY._undo[-1]))

        HISTORY.undo()
        self.assertEqual(RESOURCES.fonts.ui_assignments['ui_choice'], orig_choice)
        HISTORY.redo()
        self.assertEqual(RESOURCES.fonts.ui_assignments['ui_choice'], {'font': 'small', 'color': 'red'})
        HISTORY.undo()

        # Reordering two structurally equal records still reports 'reordering', not 'edit to'
        from app.editor.edit_history import CatalogChange, CatalogState, ChangeSet
        f1 = Font(nid='same')
        f2 = Font(nid='same')
        self.assertEqual(f1, f2)
        self.assertIsNot(f1, f2)
        cs = ChangeSet(
            'Edit',
            deltas=[CatalogChange(RESOURCES.fonts, CatalogState((f1, f2), ()), CatalogState((f2, f1), ()))],
        )
        self.assertTrue(HISTORY.describe(cs).startswith('reordering '))

    def test_validate_resource_references_catches_dangling_ui_assignments(self):
        checker = DBChecker(DB, RESOURCES)
        self.assertEqual(checker.validate_resource_references().warnings, [])

        RESOURCES.fonts.ui_assignments['ui_choice'] = {'font': 'nonexistent_font', 'color': 'white'}
        warnings = checker.validate_resource_references().warnings
        self.assertTrue(any('nonexistent_font' in str(w) for w in warnings), warnings)


class FontEngineRenderingTests(EngineTestCase):
    def setUp(self):
        super().setUp()
        from app.engine import fonts as engine_fonts
        engine_fonts.load_fonts(headless=True)

    def test_load_fonts_determinism_and_chapter_default_color(self):
        from app.engine import fonts as engine_fonts

        # Vanilla chapter default color stays 'yellow'
        engine_fonts.load_fonts(headless=True)
        self.assertEqual(engine_fonts.FONT['chapter'].default_color, 'yellow')

        # Redirecting 'text' -> 'convo' while 'ui_choice' targets 'text' stays deterministic
        orig_text = dict(RESOURCES.fonts.ui_assignments['text'])
        orig_choice = dict(RESOURCES.fonts.ui_assignments['ui_choice'])
        try:
            RESOURCES.fonts.ui_assignments['text'] = {'font': 'convo', 'color': 'black'}
            RESOURCES.fonts.ui_assignments['ui_choice'] = {'font': 'text', 'color': 'white'}
            engine_fonts.load_fonts(headless=True)
            # ui_choice-blue must ALWAYS resolve to physical 'text', never 'convo'
            self.assertEqual(engine_fonts.FONT['ui_choice-blue'].font_info.nid, 'text')
            # Stale text-only palettes like 'yellow-green' are removed from redirected 'text-*'
            self.assertNotIn('text-yellow-green', engine_fonts.FONT)
        finally:
            RESOURCES.fonts.ui_assignments['text'] = orig_text
            RESOURCES.fonts.ui_assignments['ui_choice'] = orig_choice
            engine_fonts.load_fonts(headless=True)

    def test_inline_font_tags_preserve_white_color_on_dark_styles(self):
        from app.engine.graphics.text.styled_text_parser import parse_styled_text
        from app.engine.graphics.text.text_effects import ColorEffect

        parsed = parse_styled_text("Try <b>Iron Sword</> now!", 'convo', 'white')
        # Locate the chunk for 'Iron Sword' and verify its active ColorEffect is still 'white', not 'black'
        bold_chunks = [c for c in parsed.chunks if c.text == 'Iron Sword']
        self.assertEqual(len(bold_chunks), 1)
        color_effects = [e for e in bold_chunks[0].effects if isinstance(e, ColorEffect)]
        self.assertEqual(color_effects[-1]._color, 'white')

    def test_stat_dialog_emits_no_literal_black_tag(self):
        from app.engine import help_menu
        dlg = help_menu.StatDialog('Strength', {'Base Value': 4, 'Iron Sword': 2})
        rendered_text = ''.join(c.text for c in dlg.dlg.tagged_text.chunks)
        self.assertNotIn('<black>', rendered_text)
        self.assertNotIn('</>', rendered_text)
        self.assertIn('4', rendered_text)

    def test_paired_ending_with_only_right_unit_does_not_crash(self):
        from app.engine import dialog, engine as lt_engine
        from app.engine.game_state import game

        portrait = lt_engine.create_surface((32, 32), transparent=True)
        right_unit = MagicMock()
        right_unit.nid = 'Eirika'
        with patch.object(game, 'records') as mock_records:
            mock_records.get_kills.return_value = 3
            mock_records.get_damage.return_value = 120
            mock_records.get_heal.return_value = 0
            ending = dialog.PairedEnding(
                portrait, portrait, 'Left', 'Right', 'Ending text',
                left_unit=None, right_unit=right_unit,
            )
            self.assertIsNotNone(ending.bg)

    def test_normal_font_colors_mutated_in_place(self):
        from app.engine import fonts as engine_fonts
        from app.engine.fonts import NORMAL_FONT_COLORS

        engine_fonts.load_fonts(headless=True)
        self.assertIs(NORMAL_FONT_COLORS, engine_fonts.NORMAL_FONT_COLORS)
        self.assertIn('white', NORMAL_FONT_COLORS)

        text_prefab = RESOURCES.fonts.get('text')
        self.assertIsNotNone(text_prefab)
        orig_palettes = dict(text_prefab.palettes)
        try:
            text_prefab.palettes['emerald_test'] = list(orig_palettes['white'])
            engine_fonts.load_fonts(headless=True)
            self.assertIs(NORMAL_FONT_COLORS, engine_fonts.NORMAL_FONT_COLORS)
            self.assertIn('emerald_test', NORMAL_FONT_COLORS)
        finally:
            text_prefab.palettes = orig_palettes
            engine_fonts.load_fonts(headless=True)

    def test_help_dialog_custom_speak_style_and_none_style(self):
        from app.engine import help_menu
        from app.engine.game_state import game
        from app.events.speak_style import SpeakStyle

        orig_style = game.speak_styles.get('__default_help')
        try:
            custom_style = SpeakStyle(
                nid='__default_help',
                font_type='text',
                font_color='yellow',
            )
            game.speak_styles['__default_help'] = custom_style
            dlg = help_menu.HelpDialog('Sample description', 'Header')
            self.assertEqual(dlg.font, 'text')
            self.assertEqual(dlg.text_font, 'text')
            self.assertEqual(dlg.dlg.font_type, 'text')
            self.assertEqual(dlg._resolve_help_style(None)[0], 'text')
        finally:
            if orig_style is not None:
                game.speak_styles['__default_help'] = orig_style
            else:
                game.speak_styles.pop('__default_help', None)

    def test_redirected_dialogue_style_alias_preserves_standard_color_fallbacks(self):
        from app.engine import fonts as engine_fonts

        orig_bold = dict(RESOURCES.fonts.ui_assignments['convo_bold'])
        try:
            # 'chapter' does not have every STANDARD_ENGINE_COLORS entry (e.g. 'purple')
            RESOURCES.fonts.ui_assignments['convo_bold'] = {'font': 'chapter', 'color': 'yellow'}
            engine_fonts.load_fonts(headless=True)
            self.assertEqual(engine_fonts.FONT['bconvo'].font_info.nid, 'chapter')
            self.assertIn('bconvo-white', engine_fonts.FONT)
            self.assertIn('bconvo-purple', engine_fonts.FONT)
            self.assertEqual(engine_fonts.FONT['bconvo-white'].font_info.nid, 'chapter')
        finally:
            RESOURCES.fonts.ui_assignments['convo_bold'] = orig_bold
            engine_fonts.load_fonts(headless=True)

    def test_get_font_falls_back_when_text_absent(self):
        from app.engine import fonts as engine_fonts

        engine_fonts.load_fonts(headless=True)
        saved_text = engine_fonts.FONT.pop('text')
        try:
            fallback = engine_fonts.get_font('nonexistent_role', 'also_missing')
            self.assertIsNotNone(fallback)
        finally:
            engine_fonts.FONT['text'] = saved_text

    def test_grid_choice_and_feat_choice_use_ui_choice_role(self):
        from app.engine import feat_choice, fonts as engine_fonts
        from app.engine.game_menus.menu_components.generic_menu.grid_choice import wrap_title

        orig_choice = dict(RESOURCES.fonts.ui_assignments['ui_choice'])
        try:
            RESOURCES.fonts.ui_assignments['ui_choice'] = {'font': 'narrow', 'color': 'yellow'}
            engine_fonts.load_fonts(headless=True)

            # A long word wraps differently under 'narrow' than under 'text'
            narrow_lines = wrap_title('Supercalifragilistic', 80)
            RESOURCES.fonts.ui_assignments['ui_choice'] = {'font': 'text', 'color': 'white'}
            engine_fonts.load_fonts(headless=True)
            text_lines = wrap_title('Supercalifragilistic', 80)
            self.assertLessEqual(len(narrow_lines), len(text_lines))

            skill = MagicMock()
            skill.name = 'Canto'
            opt = feat_choice.SkillOption(0, skill)
            self.assertEqual(opt.font, 'ui_choice')
            self.assertIsNone(opt.get_color())
            opt.ignore = True
            self.assertEqual(opt.get_color(), 'grey')
        finally:
            RESOURCES.fonts.ui_assignments['ui_choice'] = orig_choice
            engine_fonts.load_fonts(headless=True)

    def test_ending_and_location_card_use_semantic_roles(self):
        from app.engine import dialog, engine as lt_engine

        portrait = lt_engine.create_surface((32, 32), transparent=True)
        card = dialog.LocationCard('Castle Frelia')
        self.assertEqual(card.font_name, 'ui_banner')

        ending = dialog.Ending(portrait, 'Eirika', 'Restored Renais', unit=None)
        self.assertEqual(ending.font_name, 'ui_record_book')

        paired = dialog.PairedEnding(portrait, portrait, 'Eirika', 'Seth', 'Together', left_unit=None, right_unit=None)
        self.assertEqual(paired.font_name, 'ui_record_book')

    def test_shop_dialog_survives_missing_convo_white_palette(self):
        from app.engine import fonts as engine_fonts, general_states

        engine_fonts.load_fonts(headless=True)
        saved = engine_fonts.FONT.pop('convo-white', None)
        try:
            shop = general_states.ShopState('shop')
            dlg = shop.get_dialog('Welcome!')
            self.assertIsNotNone(dlg)
            self.assertIsNotNone(dlg.font)
        finally:
            if saved is not None:
                engine_fonts.FONT['convo-white'] = saved


if __name__ == '__main__':
    unittest.main()
