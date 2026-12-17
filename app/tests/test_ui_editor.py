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

    def test_visual_preserving_anchor_conversion(self):
        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        tab = dlg.tab
        props = tab.right_frame

        screen = UIScreenPrefab(
            nid='anchor_test',
            width=200,
            height=100,
            elements=[TextElement(nid='lbl', h_align='left', v_align='top', x=30, y=20, width=40, height=16)],
        )
        DB.ui_screens.append(screen)
        props.set_current(screen)
        props._on_canvas_selected('lbl')

        before_rect = props.canvas.last_result.layout.rect_in_viewport('lbl')
        self.assertIsNotNone(before_rect)

        # Switching anchor to right/bottom, center/center, and stretch/stretch must keep exact visual pixel rect
        for new_h, new_v in (('right', 'bottom'), ('center', 'center'), ('stretch', 'stretch'), ('left', 'top')):
            props.inspector._on_el_anchor_changed(new_h, new_v)
            after_rect = props.canvas.last_result.layout.rect_in_viewport('lbl')
            self.assertEqual(before_rect, after_rect, msg=f'Anchor ({new_h}, {new_v}) teleported element')

    def test_layers_reparent_and_wrap_in_group_undo(self):
        from app.data.database.ui_screens import GroupElement
        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        tab = dlg.tab
        props = tab.right_frame

        screen = UIScreenPrefab(
            nid='layer_test',
            elements=[
                TextElement(nid='t1'),
                GroupElement(nid='grp'),
                TextElement(nid='t2'),
            ],
        )
        DB.ui_screens.append(screen)
        HISTORY.commit()
        tab.tree_list.reset(DB.ui_screens.keys(), DB.ui_screens.categories)
        tab.on_select('layer_test')

        # Reparenting into a leaf (non-container) must be rejected safely
        props._reparent_element('t2', 't1', 0)
        self.assertEqual(['t1', 'grp', 't2'], [e.nid for e in screen.elements])

        # Reparenting t2 inside grp succeeds and is undoable
        props._reparent_element('t2', 'grp', 0)
        self.assertEqual(['t1', 'grp'], [e.nid for e in screen.elements])
        self.assertEqual(['t2'], [c.nid for c in screen.find_element('grp').children])

        # Wrap t1 in a Group container
        props._on_canvas_selected('t1')
        props._wrap_in_group()
        self.assertEqual('group', screen.elements[0].element_type)
        self.assertEqual(['t1'], [c.nid for c in screen.elements[0].children])

        HISTORY.undo()
        self.assertEqual('t1', DB.ui_screens.get('layer_test').elements[0].nid)

    def test_template_browser_and_variable_picker_context(self):
        from app.editor.ui_editor.template_dialog import TemplateBrowserDialog
        from app.editor.ui_editor.ui_widgets import collect_context_variables
        from app.editor.ui_editor import ui_assets

        dlg = TemplateBrowserDialog()
        self.addCleanup(dlg.close)
        # Every preset in BUILTIN_PRESETS must appear in All Templates
        self.assertEqual(len(BUILTIN_PRESETS), dlg.tpl_list.count())

        vars_list = collect_context_variables(lambda: ui_assets.build_mock_context(DB))
        var_names = {v[0] for v in vars_list}
        self.assertIn('unit_display_name', var_names)
        self.assertIn('current_hp', var_names)
        self.assertIn('max_hp', var_names)

    def test_info_page_preview_in_shell(self):
        from app.data.database.ui_presets import create_info_menu_shell_preset, create_info_page_stats_preset
        shell = create_info_menu_shell_preset()
        page = create_info_page_stats_preset()
        DB.ui_screens.append(shell)
        DB.ui_screens.append(page)
        HISTORY.clear()
        before_shell = saved(shell)
        before_page = saved(page)

        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        props = dlg.tab.right_frame
        props.set_current(page)

        self.assertIs(props.canvas.preview_shell, shell)
        self.assertFalse(props.canvas._shell_pixmap.isNull())
        self.assertEqual(before_shell, saved(shell))
        self.assertEqual(before_page, saved(page))
        self.assertEqual(0, len(HISTORY._undo))

    def test_lt_toolbar_tabs_export_and_state_round_trip(self):
        from PyQt5.QtWidgets import QToolBar
        from app import dark_theme
        from app.editor.ui_editor.ui_widgets import lt_icon

        screen = UIScreenPrefab(
            nid='lt_conventions',
            elements=[TextElement(nid='title', text='Hello')],
        )
        DB.ui_screens.append(screen)
        HISTORY.clear()
        before = saved(screen)

        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        props = dlg.tab.right_frame
        props.set_current(screen)

        # Native LT QToolBar is present and icons load cleanly
        self.assertIsInstance(props.toolbar, QToolBar)
        self.assertFalse(lt_icon('export_as_png').isNull())

        # Switching across all Screen and Element inspector tabs must never mutate DB/HISTORY
        for idx in range(props.inspector.scr_tabs.count()):
            props.inspector.scr_tabs.setCurrentIndex(idx)
        props._on_canvas_selected('title')
        for idx in range(props.inspector.el_tabs.count()):
            props.inspector.el_tabs.setCurrentIndex(idx)

        self.assertEqual(before, saved(screen))
        self.assertEqual(0, len(HISTORY._undo))

        # Splitter state save/restore handles both inner_splitter and right_splitter
        state = props.save_state()
        self.assertEqual(2, len(state))
        props.restore_state(state)

        # Export Preview as PNG writes a valid PNG file
        with tempfile.TemporaryDirectory() as td:
            out_png = os.path.join(td, 'preview.png')
            self.assertTrue(props.export_preview_as_png(out_png))
            self.assertTrue(os.path.isfile(out_png))
            self.assertGreater(os.path.getsize(out_png), 0)

        # Light theme palette switches lt_icon cleanly without errors
        prev_palette = self.app.palette()
        try:
            dark_theme.set(self.app, dark_theme.ThemeType.Light)
            self.assertFalse(lt_icon('plus').isNull())
        finally:
            self.app.setPalette(prev_palette)

    def test_hidden_slot_warning_and_selection_preserved_on_reset(self):
        from app.data.database.ui_presets import create_info_menu_shell_preset, create_info_page_stats_preset

        shell = create_info_menu_shell_preset()
        page = create_info_page_stats_preset()
        DB.ui_screens.append(shell)
        DB.ui_screens.append(page)
        HISTORY.commit()

        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        tab = dlg.tab
        props = tab.right_frame
        tab.tree_list.reset(DB.ui_screens.keys(), DB.ui_screens.categories)
        tab.on_select(shell.nid)

        # Initially all slots are visible -> warning banner hidden
        self.assertTrue(props.warning_bar.isHidden())

        # Hide page_content slot -> warning banner appears on shell
        pc = shell.find_element('page_content')
        self.assertIsNotNone(pc)
        props._on_canvas_selected('page_content')
        pc.visible = False
        props._commit('Hide page_content')
        props.set_current(shell)
        self.assertFalse(props.warning_bar.isHidden())
        self.assertIn('page_content', props.warning_label.text())

        # Resetting tab on the same screen must preserve the active element selection
        tab.reset()
        self.assertEqual('page_content', props.selected_nid)

        # Switching to info_page_stats must warn about hidden page_content in shell
        # AND still compute the page_content preview offset (not falling back to 0, 0)
        tab.on_select(page.nid)
        self.assertFalse(props.warning_bar.isHidden())
        self.assertIn('page_content', props.warning_label.text())
        self.assertGreater(props.canvas._page_offset[0], 0)

        # One-click fix unhides page_content in shell and clears warning
        props._fix_hidden_slots()
        self.assertTrue(shell.find_element('page_content').visible)
        self.assertTrue(props.warning_bar.isHidden())

        # Undo reverts the cross-screen unhide cleanly
        HISTORY.undo()
        self.assertFalse(DB.ui_screens.get(shell.nid).find_element('page_content').visible)

        # Late editingFinished from a previously focused Slot field after switching to a TextElement must not crash
        tab.on_select(shell.nid)
        props._on_canvas_selected('unit_name')
        props.inspector._on_slot_name_changed('page_content')
        props.inspector._set_el('slot_name', 'page_content', 'Stale edit', True)

    def test_wysiwyg_slot_previews_and_help_overlay(self) -> None:
        from app.data.database.ui_presets import (
            create_info_menu_shell_preset,
            create_info_page_equipment_preset,
            create_info_page_stats_preset,
            create_info_page_supports_preset,
        )
        from app.editor.ui_editor import ui_slot_previews

        shell = create_info_menu_shell_preset()
        stats = create_info_page_stats_preset()
        equip = create_info_page_equipment_preset()
        supp = create_info_page_supports_preset()
        DB.ui_screens.append(shell)
        DB.ui_screens.append(stats)
        DB.ui_screens.append(equip)
        DB.ui_screens.append(supp)
        HISTORY.commit()

        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        tab = dlg.tab
        props = tab.right_frame
        tab.tree_list.reset(DB.ui_screens.keys(), DB.ui_screens.categories)

        before_snap = DB.ui_screens.save()
        before_hist = len(HISTORY._undo)

        tab.on_select(shell.nid)
        self.assertIsNotNone(props.canvas.last_result)
        self.assertFalse(props.canvas._rendered_pixmap.isNull())
        self.assertIs(props.canvas.preview_page, stats)

        # Build slot renderers directly and verify known slots render non-None surfaces
        renderers = ui_slot_previews.build_preview_slot_renderers(
            DB, RESOURCES, props.canvas.context, active_page_screen=stats, renderer=props.canvas._renderer
        )
        for key in ('portrait', 'hp_section', 'page_header', 'page_arrows', 'page_content', 'map_sprite'):
            self.assertIn(key, renderers)

        # Help Regions (R) overlay toggles cleanly and finds real help regions without mutating DB/HISTORY
        props.help_overlay_act.setChecked(True)
        self.assertTrue(props.canvas.show_help_overlay)
        self.assertGreater(len(props.canvas.last_result.help_regions_in_viewport()), 0)

        # Declarative Equipment and Supports presets render cleanly with zero errors
        tab.on_select(equip.nid)
        self.assertEqual({}, props.canvas.last_result.errors)
        self.assertGreater(len(props.canvas.last_result.help_regions_in_viewport()), 0)
        tab.on_select(supp.nid)
        self.assertEqual({}, props.canvas.last_result.errors)

        self.assertEqual(before_snap, DB.ui_screens.save())
        self.assertEqual(before_hist, len(HISTORY._undo))

    def test_convert_to_fixed_pixels_preserves_rect(self) -> None:
        from app.data.database.ui_presets import create_info_menu_shell_preset

        shell = create_info_menu_shell_preset()
        DB.ui_screens.append(shell)
        HISTORY.commit()

        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        tab = dlg.tab
        props = tab.right_frame
        tab.tree_list.reset(DB.ui_screens.keys(), DB.ui_screens.categories)
        tab.on_select(shell.nid)

        # page_content is stretched (h_align='stretch', v_align='stretch')
        props._on_canvas_selected('page_content')
        elem = shell.find_element('page_content')
        self.assertEqual('stretch', elem.h_align)
        before_rect = props.canvas.last_result.layout.rect_in_viewport('page_content')
        self.assertIsNotNone(before_rect)

        props.inspector.convert_element_to_fixed_pixels()
        self.assertEqual('left', elem.h_align)
        self.assertEqual('top', elem.v_align)
        self.assertEqual('px', elem.width_mode)
        self.assertEqual('px', elem.height_mode)
        after_rect = props.canvas.last_result.layout.rect_in_viewport('page_content')
        self.assertEqual(before_rect, after_rect)

        # Undo restores stretch cleanly
        HISTORY.undo()
        self.assertEqual('stretch', DB.ui_screens.get(shell.nid).find_element('page_content').h_align)

    def test_no_code_data_binding_presets_and_undo(self) -> None:
        screen = UIScreenPrefab(nid='binding_test', name='Binding Test')
        DB.ui_screens.append(screen)
        HISTORY.commit()

        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        tab = dlg.tab
        props = tab.right_frame
        tab.tree_list.reset(DB.ui_screens.keys(), DB.ui_screens.categories)
        tab.on_select(screen.nid)

        # Text Data Binding
        props._add_element('text')
        txt = screen.find_element(props.selected_nid)
        props.inspector._on_text_binding_changed(1)  # Unit Name
        self.assertEqual('{unit_display_name}', txt.text)
        self.assertEqual('{unit_desc}', txt.help_text)
        self.assertEqual(1, props.inspector._match_text_binding(txt))

        # Bar Data Binding
        props._add_element('bar')
        bar = screen.find_element(props.selected_nid)
        props.inspector._on_bar_binding_changed(1)  # Unit HP
        self.assertEqual('current_hp', bar.value_expr)
        self.assertEqual('max_hp', bar.max_expr)
        self.assertEqual(1, props.inspector._match_bar_binding(bar))

        # Icon Data Binding
        props._add_element('icon')
        ic = screen.find_element(props.selected_nid)
        props.inspector._on_icon_binding_changed(2)  # Repeater: Item Icon
        self.assertEqual('expr', ic.icon_source)
        self.assertEqual('entry["item"]', ic.expr)
        self.assertEqual(2, props.inspector._match_icon_binding(ic))

        # Repeater Data Binding + Undo
        props._add_element('repeater')
        rep = screen.find_element(props.selected_nid)
        props.inspector._on_repeater_binding_changed(2)  # equipment_rows
        self.assertEqual('equipment_rows', rep.items_expr)
        self.assertEqual(2, props.inspector._match_repeater_binding(rep))
        HISTORY.undo()
        self.assertNotEqual('equipment_rows', DB.ui_screens.get(screen.nid).find_element(rep.nid).items_expr)

    def test_unified_info_menu_bar_preview_page_and_growths_toggle(self) -> None:
        from app.data.database.ui_presets import (
            create_info_menu_shell_preset,
            create_info_page_equipment_preset,
            create_info_page_stats_preset,
        )

        shell = create_info_menu_shell_preset()
        stats = create_info_page_stats_preset()
        equip = create_info_page_equipment_preset()
        other = UIScreenPrefab(nid='standalone_ui', name='Standalone', target='custom')
        DB.ui_screens.append(shell)
        DB.ui_screens.append(stats)
        DB.ui_screens.append(equip)
        DB.ui_screens.append(other)
        HISTORY.commit()

        dlg = UIScreenDatabase.edit(None)
        self.addCleanup(dlg.close)
        tab = dlg.tab
        props = tab.right_frame
        tab.tree_list.reset(DB.ui_screens.keys(), DB.ui_screens.categories)

        before_snap = DB.ui_screens.save()
        before_hist = len(HISTORY._undo)

        # Hidden for non-Info-Menu screens
        tab.on_select(other.nid)
        self.assertTrue(props.info_bar.isHidden())

        # Visible for Info Menu shell with Frame + 2 pages tabs & Preview Page switcher
        tab.on_select(shell.nid)
        self.assertFalse(props.info_bar.isHidden())
        self.assertFalse(props.preview_page_combo.isHidden())
        self.assertEqual(3, props.info_tabs.count())

        # Switch preview page inside Frame -> updates canvas.preview_page and context page_id
        idx = props.preview_page_combo.findData(equip.nid)
        self.assertGreaterEqual(idx, 0)
        props.preview_page_combo.setCurrentIndex(idx)
        props._on_preview_page_changed()
        self.assertIs(props.canvas.preview_page, equip)
        self.assertEqual('equipment', props.canvas.context.local_args.get('page_id'))

        # Toggle Growths -> updates context growth_flag live
        props.growths_toggle.setChecked(True)
        self.assertTrue(props.canvas.context.local_args.get('growth_flag'))

        # Click page tab -> switches active screen to stats page
        props._request_select_screen(stats.nid)
        self.assertIs(props.current, stats)
        self.assertTrue(props.preview_page_combo.isHidden())

        # None of those workspace navigation / preview toggles mutated DB or HISTORY
        self.assertEqual(before_snap, DB.ui_screens.save())
        self.assertEqual(before_hist, len(HISTORY._undo))

        # Disabled screen gets dimmed foreground in left list
        stats.enabled = False
        self.assertIsNotNone(tab.get_foreground(stats.nid))
        stats.enabled = True
        self.assertIsNone(tab.get_foreground(stats.nid))


if __name__ == '__main__':
    unittest.main()
