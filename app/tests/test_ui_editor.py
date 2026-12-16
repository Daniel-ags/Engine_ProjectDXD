import logging
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from app.tests import qt_headless  # noqa: F401

from PyQt5.QtWidgets import QApplication

from app.data.database import references
from app.data.database.database import DB
from app.data.database.ui_presets import BUILTIN_PRESETS, create_unit_info_preset
from app.data.database.ui_screens import (
    BattlePreviewElement,
    ButtonElement,
    MenuElement,
    RadialMenuElement,
    RepeaterElement,
    SlotElement,
    SpriteElement,
    TextElement,
    UIResolutionOverride,
    UIScreenPrefab,
)
from app.data.resources.resource_types import ResourceType as RType
from app.data.resources.resources import RESOURCES
from app.data.serialization.versions import CURRENT_SERIALIZATION_VERSION
from app.data.validation.db_validation import DBChecker
from app.editor.edit_history import HISTORY, saved
from app.editor.ui_editor.ui_tab import UIScreenDatabase


class UIEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app.editor.editor_locale import init_locale
        init_locale()
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        RESOURCES.load('default.ltproj', CURRENT_SERIALIZATION_VERSION)
        DB.load('default.ltproj', CURRENT_SERIALIZATION_VERSION)
        DB.ui_screens.clear()
        HISTORY.clear()

    def tearDown(self):
        DB.ui_screens.clear()
        HISTORY.clear()

    def test_showing_screen_and_elements_changes_nothing(self):
        preset = create_unit_info_preset()
        DB.ui_screens.append(preset)
        HISTORY.clear()
        before = saved(preset)

        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        tab = dlg.tab
        for elem in preset.iter_elements():
            tab.right_frame._on_canvas_selected(elem.nid)
        tab.right_frame._on_canvas_selected(None)
        HISTORY.commit()

        self.assertEqual(before, saved(preset))
        self.assertEqual(0, len(HISTORY._undo))

    def test_add_duplicate_reorder_nest_delete_and_undo(self):
        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        tab = dlg.tab
        props = tab.right_frame

        nid = tab.add_builtin_preset('Unit Info (Minimug)')
        self.assertIsNotNone(nid)
        initial_count = len(DB.ui_screens.get(nid).elements)

        props._on_canvas_selected(None)
        props._add_element('text')
        screen = DB.ui_screens.get(nid)
        self.assertEqual(initial_count + 1, len(screen.elements))
        added_nid = props.selected_nid

        props._duplicate_element()
        self.assertEqual(initial_count + 2, len(screen.elements))
        dup_nid = props.selected_nid

        props._move_element(-1)
        self.assertEqual(dup_nid, screen.elements[initial_count].nid)

        props._delete_element()
        self.assertEqual(initial_count + 1, len(screen.elements))

        # Undo delete -> duplicate is back
        HISTORY.undo()
        self.assertIsNotNone(DB.ui_screens.get(nid).find_element(dup_nid))
        # Redo delete -> duplicate removed again
        HISTORY.redo()
        self.assertIsNone(DB.ui_screens.get(nid).find_element(dup_nid))
        self.assertIsNotNone(DB.ui_screens.get(nid).find_element(added_nid))

    def test_delete_last_screen_allowed(self):
        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        tab = dlg.tab
        nid = tab.add_builtin_preset('Objective Info')
        self.assertEqual(1, len(DB.ui_screens))
        self.assertTrue(tab.delete_from_db(nid))
        self.assertEqual(0, len(DB.ui_screens))
        tab.reset()
        self.assertIsNone(tab.right_frame.current)

    def test_preview_resolution_and_small_map_do_not_mutate_screen(self):
        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        tab = dlg.tab
        nid = tab.add_builtin_preset('Tile Info')
        screen = DB.ui_screens.get(nid)
        HISTORY.commit()
        before = saved(screen)

        canvas = tab.right_frame.canvas
        canvas.set_preview_resolution((384, 240))
        canvas.simulate_small_map = True
        canvas.refresh_preview()
        self.assertEqual((72, 40, 240, 160), canvas.current_viewport().map_rect)
        self.assertEqual(before, saved(screen))

    def test_references_rewrite_and_missing_sprite_warning(self):
        font_nid = RESOURCES.fonts[0].nid
        screen = UIScreenPrefab(
            nid='ref_test',
            elements=[
                TextElement(nid='t', font_mode='font', font=font_nid),
                SpriteElement(nid='s', source='sprite', sprite='definitely_missing_sprite_xyz'),
            ],
        )
        DB.ui_screens.append(screen)
        self.assertEqual([], references.check_schema(DB))

        references.rewrite(DB, RType.FONTS, font_nid, 'RenamedFont')
        self.assertEqual('RenamedFont', screen.find_element('t').font)

        checker = DBChecker(DB, RESOURCES)
        warnings = checker.validate_ui_screens().warnings
        self.assertTrue(any('definitely_missing_sprite_xyz' in str(w) for w in warnings))

    def test_rename_screen_and_legacy_load_without_ui_screens(self):
        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        tab = dlg.tab
        old_nid = tab.add_builtin_preset('Unit Info (Minimug)')
        tab.right_frame.nid_box.edit.setText('CustomMinimug')
        tab.right_frame.nid_done_editing()
        self.assertIsNone(DB.ui_screens.get(old_nid))
        self.assertIsNotNone(DB.ui_screens.get('CustomMinimug'))

        tmp_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp_dir, True)
        proj = Path(tmp_dir, 'legacy.ltproj')
        shutil.copytree(Path('default.ltproj', 'game_data'), Path(proj, 'game_data'))
        ui_dir = Path(proj, 'game_data', 'ui_screens')
        ui_file = Path(proj, 'game_data', 'ui_screens.json')
        if ui_dir.exists():
            shutil.rmtree(ui_dir)
        if ui_file.exists():
            os.remove(ui_file)
        DB.load(proj, CURRENT_SERIALIZATION_VERSION)
        self.assertEqual(0, len(DB.ui_screens))
        self.assertTrue(DB.serialize(str(proj), as_chunks=True))
        self.assertTrue(ui_dir.exists())

    def test_slot_repeater_child_insertion_and_undo(self):
        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        tab = dlg.tab
        props = tab.right_frame
        nid = tab.add_builtin_preset('Info Page: Stats (Repeater)')
        screen = DB.ui_screens.get(nid)

        props._on_canvas_selected(None)
        props._add_element('slot')
        self.assertIsInstance(screen.find_element(props.selected_nid), SlotElement)

        props._on_canvas_selected(None)
        props._add_element('repeater')
        rep_nid = props.selected_nid
        self.assertIsInstance(screen.find_element(rep_nid), RepeaterElement)

        # Adding while a Repeater is selected nests inside it as a template child
        props._add_element('text')
        child_nid = props.selected_nid
        rep = screen.find_element(rep_nid)
        self.assertEqual([child_nid], [c.nid for c in rep.children])

        HISTORY.undo()
        self.assertEqual([], DB.ui_screens.get(nid).find_element(rep_nid).children)
        HISTORY.redo()
        self.assertEqual([child_nid], [c.nid for c in DB.ui_screens.get(nid).find_element(rep_nid).children])

    def test_resolution_overrides_inspector_and_page_logo_validation(self):
        from app.editor.ui_editor.ui_inspector import _ResolutionOverrideDialog
        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        tab = dlg.tab
        props = tab.right_frame
        nid = tab.add_builtin_preset('Unit Info (Minimug)')
        screen = DB.ui_screens.get(nid)
        props._on_canvas_selected(None)

        ov_dlg = _ResolutionOverrideDialog(screen, None, props)
        ov_dlg.nid_edit.setText('compact')
        ov_dlg.max_w.setValue(240)
        ov = ov_dlg.to_override()
        ov.overrides = {'width': 96}
        props.inspector.add_override(ov)
        self.assertEqual(1, len(screen.resolution_overrides))
        before = saved(screen)

        props.canvas.set_preview_resolution((240, 160))
        props._update_status_and_error()
        self.assertEqual(1, props.canvas.last_result.applied_override_count)
        self.assertEqual(96, props.canvas.last_result.layout.screen_rect[2])
        self.assertIn('Overrides: 1', props.status_label.text())
        self.assertEqual(before, saved(screen))

        props.inspector.scr_ov_list.setCurrentRow(0)
        props.inspector._delete_override()
        self.assertEqual(0, len(screen.resolution_overrides))

        # info_menu_page fields & missing page_logo warning
        page = UIScreenPrefab(nid='bad_page', target='info_menu_page', page_id='bio', page_order=7, page_logo='no_such_logo_xyz')
        DB.ui_screens.append(page)
        props.set_current(page)
        self.assertEqual('bio', props.inspector.scr_page_id.text())
        self.assertEqual(7, props.inspector.scr_page_order.value())
        warnings = DBChecker(DB, RESOURCES).validate_ui_screens().warnings
        self.assertTrue(any('no_such_logo_xyz' in str(w) for w in warnings))

    def test_all_presets_pass_schema_and_show_cleanly(self):
        for label, factory in BUILTIN_PRESETS.items():
            screen = factory()
            DB.ui_screens.append(screen)
        self.assertEqual([], references.check_schema(DB))
        HISTORY.clear()
        snapshots = {s.nid: saved(s) for s in DB.ui_screens}
        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        for s in list(DB.ui_screens):
            dlg.tab.on_select(s.nid)
            for elem in s.iter_elements():
                dlg.tab.right_frame._on_canvas_selected(elem.nid)
            dlg.tab.right_frame._on_canvas_selected(None)
        HISTORY.commit()
        for s in DB.ui_screens:
            self.assertEqual(snapshots[s.nid], saved(s), msg=f'Mutated while showing {s.nid}')
        self.assertEqual(0, len(HISTORY._undo))

    def test_phase3_widgets_creation_and_open_screen_ref_rewrite(self):
        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        tab = dlg.tab
        props = tab.right_frame

        target_scr = UIScreenPrefab(nid='TargetMenu', target='custom')
        DB.ui_screens.append(target_scr)
        nid = tab.add_builtin_preset('Custom Menu (Interactive)')
        screen = DB.ui_screens.get(nid)

        for etype, cls in (
            ('button', ButtonElement),
            ('menu', MenuElement),
            ('radial_menu', RadialMenuElement),
            ('battle_preview', BattlePreviewElement),
        ):
            props._on_canvas_selected(None)
            props._add_element(etype)
            self.assertIsInstance(screen.find_element(props.selected_nid), cls)

        btn = ButtonElement(nid='go_target', action_type='open_screen', action_arg='TargetMenu')
        screen.elements.append(btn)
        from app.data.database.database_types import DatabaseType as DType
        self.assertEqual([], references.check_schema(DB))
        references.rewrite(DB, DType.UI_SCREENS, 'TargetMenu', 'RenamedMenu')
        self.assertEqual('RenamedMenu', screen.find_element('go_target').action_arg)

    def test_custom_sprite_manager_staging_undo_and_save_round_trip(self):
        from PyQt5.QtGui import QColor, QImage
        from app.editor.ui_editor.sprite_manager import UISpriteManagerDialog
        from app.editor.file_manager.staging import STAGING
        from app import sprites as sprite_reg

        tmp_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp_dir, True)
        self.addCleanup(STAGING.end)
        self.addCleanup(RESOURCES.load, 'default.ltproj', CURRENT_SERIALIZATION_VERSION)
        proj = Path(tmp_dir, 'spr_proj.ltproj')
        shutil.copytree('default.ltproj', proj)

        RESOURCES.load(str(proj), CURRENT_SERIALIZATION_VERSION)
        DB.load(str(proj), CURRENT_SERIALIZATION_VERSION)
        STAGING.start(str(proj))
        HISTORY.clear()

        def _make_png(name: str, rgb: tuple[int, int, int]) -> str:
            p = os.path.join(tmp_dir, name)
            img = QImage(16, 16, QImage.Format_RGBA8888)
            img.fill(QColor(*rgb, 255))
            img.save(p, 'PNG')
            return p

        src_a = _make_png('ui_badge.png', (255, 0, 0))
        src_b = _make_png('ui_badge_v2.png', (0, 255, 0))

        mgr = UISpriteManagerDialog(resources=RESOURCES)
        self.addCleanup(mgr.close)

        # Import stages file without mutating project disk folder yet
        mgr.import_files([src_a])
        self.assertIn('ui_badge', RESOURCES.custom_sprites)
        self.assertTrue(STAGING.is_staged(RESOURCES.custom_sprites.get('ui_badge').full_path))
        self.assertFalse((proj / 'resources' / 'custom_sprites' / 'ui_badge.png').exists())
        self.assertIn('ui_badge', sprite_reg.SPRITES)

        # Replace + Rename + Delete + Undo back to imported
        self.assertTrue(mgr.replace_sprite('ui_badge', src_b))
        self.assertTrue(mgr.rename_sprite('ui_badge', 'ui_crest'))
        self.assertIn('ui_crest', RESOURCES.custom_sprites)
        self.assertNotIn('ui_badge', RESOURCES.custom_sprites)

        self.assertTrue(mgr.delete_sprite('ui_crest'))
        self.assertNotIn('ui_crest', RESOURCES.custom_sprites)

        HISTORY.undo()
        self.assertIn('ui_crest', RESOURCES.custom_sprites)

        # Save to project and verify reload preserves ui_crest without custom_sprites.json
        self.assertTrue(RESOURCES.save(str(proj), specific=['custom_sprites']))
        saved_png = proj / 'resources' / 'custom_sprites' / 'ui_crest.png'
        self.assertTrue(saved_png.exists())
        self.assertFalse((proj / 'resources' / 'custom_sprites' / 'custom_sprites.json').exists())
        self.assertEqual(QColor(0, 255, 0), QImage(str(saved_png)).pixelColor(0, 0))

        RESOURCES.load(str(proj), CURRENT_SERIALIZATION_VERSION, specific=['custom_sprites'])
        self.assertIn('ui_crest', RESOURCES.custom_sprites)


if __name__ == '__main__':
    unittest.main()
