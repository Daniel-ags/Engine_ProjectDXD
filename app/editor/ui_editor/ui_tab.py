from __future__ import annotations

from typing import Optional

from PyQt5.QtGui import QBrush, QIcon, QPalette
from PyQt5.QtWidgets import QDialog, QGridLayout, QMessageBox, QPushButton

from app import constants
from app.data.database.database import Database
from app.data.database.database_types import DatabaseType as DType
from app.data.database.ui_presets import BUILTIN_PRESETS
from app.data.database.ui_screens import UIScreenCatalog
from app.data.resources.resources import Resources
from app.editor import reference_dialogs
from app.editor.edit_history import HISTORY
from app.editor.new_editor_tab import NewEditorTab
from app.editor.ui_editor import ui_assets
from app.editor.ui_editor.template_dialog import TemplateBrowserDialog
from app.editor.ui_editor.ui_properties import UIScreenProperties
from app.editor.ui_editor.ui_widgets import element_type_icon, lt_icon
from app.utilities import str_utils
from app.utilities.typing import NID


class UIScreenDatabase(NewEditorTab):
    """Master editor tab for UI screens following the standard NewEditorTab layout."""

    catalog_type = UIScreenCatalog
    properties_type = UIScreenProperties
    allow_copy_and_paste = True
    allow_duplicate = True
    allow_rename = True
    icon_size = 16
    reads_maps = False

    def __init__(self, parent, database: Database, resources: Optional[Resources] = None) -> None:
        super().__init__(parent, database, resources)
        self.resize(1320, 780)

        # Keep NewEditorTab's classic left_frame (Screens list at full height) and integrate
        # Template & Sprite Manager actions directly into NewEditorTab's own button_frame grid.
        left_layout = self.left_frame.layout()
        btn_grid: Optional[QGridLayout] = None
        if left_layout is not None and left_layout.count() >= 2:
            btn_frame = left_layout.itemAt(1).widget()
            if btn_frame is not None and isinstance(btn_frame.layout(), QGridLayout):
                btn_grid = btn_frame.layout()

        if btn_grid is not None:
            template_btn = QPushButton('Add from Template...', self.left_frame)
            template_btn.setIcon(lt_icon('file-plus'))
            template_btn.setToolTip('Create a screen from a categorized built-in UI template')
            template_btn.clicked.connect(self._open_template_browser)
            btn_grid.addWidget(template_btn, 0, 0, 1, 4)

            sprites_btn = QPushButton('Manage Sprites...', self.left_frame)
            sprites_btn.setIcon(lt_icon('image'))
            sprites_btn.setToolTip('Manage project UI sprites (custom_sprites) with staging and undo')
            sprites_btn.clicked.connect(self._open_sprite_manager)
            btn_grid.addWidget(sprites_btn, 1, 0, 1, 4)

        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([240, 1080])

        if hasattr(self.right_frame, 'request_templates'):
            self.right_frame.request_templates.connect(self._open_template_browser)
        if hasattr(self.right_frame, 'reload_requested'):
            self.right_frame.reload_requested.connect(self._reload_assets)
        if hasattr(self.right_frame, 'select_screen_requested'):
            self.right_frame.select_screen_requested.connect(self._select_screen_by_nid)
        if hasattr(self.right_frame, 'add_info_page_requested'):
            self.right_frame.add_info_page_requested.connect(self._add_info_menu_page)
        if hasattr(self.right_frame, 'screen_status_changed'):
            self.right_frame.screen_status_changed.connect(self._refresh_list_foregrounds)

        # Select initial screen if any exists (without mutating the database).
        if len(self.data) > 0:
            self.tree_list.select_item(self.data[0].nid)
        else:
            self.on_select(None)

        self._history_listening = True
        HISTORY.listen(self._on_history_changed)
        self._sprite_mgr_dlg = None

    @property
    def data(self):
        return self._db.ui_screens

    def get_icon(self, nid: NID) -> Optional[QIcon]:
        return element_type_icon('screen')

    def get_foreground(self, nid: NID) -> Optional[QBrush]:
        screen = self.data.get(nid)
        if screen is not None and screen.target != 'custom' and not screen.enabled:
            return self.palette().brush(QPalette.Disabled, QPalette.Text)
        return None

    def _refresh_list_foregrounds(self) -> None:
        tw = self.tree_list.tree_widget
        tw.blockSignals(True)
        try:
            default_brush = self.palette().brush(QPalette.Active, QPalette.Text)

            def _walk(item) -> None:
                for i in range(item.childCount()):
                    child = item.child(i)
                    if child.childCount() > 0:
                        _walk(child)
                    else:
                        nid = child.text(0)
                        brush = self.get_foreground(nid)
                        child.setForeground(0, brush if brush is not None else default_brush)

            _walk(tw.invisibleRootItem())
        finally:
            tw.blockSignals(False)

    def _select_screen_by_nid(self, nid: str) -> None:
        if nid and self.data.get(nid) is not None:
            self.tree_list.select_item(nid)

    def _add_info_menu_page(self) -> Optional[NID]:
        existing_pages = [s for s in self.data if s.target == 'info_menu_page']
        next_order = max((s.page_order for s in existing_pages), default=0) + 10
        nid = str_utils.get_next_name('info_page_custom', self.data.keys())
        screen = self.data.datatype(
            nid=nid,
            name='Custom Page',
            target='info_menu_page',
            enabled=True,
            page_id=nid,
            page_order=next_order,
            design_width=constants.WINWIDTH,
            design_height=constants.WINHEIGHT,
            h_align='left',
            v_align='top',
            width=204,
            height=172,
            width_mode='fill',
            height_mode='fill',
        )
        with HISTORY.change_set(f'Add Info Menu page {nid}', origin=self):
            self.data.append(screen)
        self.tree_list.reset(self.data.keys(), self.data.categories)
        self.tree_list.select_item(screen.nid)
        return screen.nid

    def get_search_text(self, nid: NID) -> str:
        screen = self.data.get(nid)
        if not screen:
            return nid
        return '\n'.join([nid, screen.name, screen.target, screen.desc])

    def create_new(self, nid: NID) -> bool:
        if self.data.get(nid):
            QMessageBox.warning(self, 'Warning', 'ID %s already in use' % nid)
            return False
        screen = self.data.datatype(
            nid=nid,
            name=nid,
            design_width=constants.WINWIDTH,
            design_height=constants.WINHEIGHT,
            h_align='center',
            v_align='center',
            width=128,
            height=56,
        )
        self.data.append(screen)
        return True

    def _open_template_browser(self) -> None:
        dlg = TemplateBrowserDialog(self)
        if dlg.exec_() == QDialog.Accepted and dlg.selected_preset:
            self.add_builtin_preset(dlg.selected_preset)

    def add_builtin_preset(self, preset_name: str) -> Optional[NID]:
        factory = BUILTIN_PRESETS.get(preset_name)
        if factory is None:
            return None
        screen = factory()
        screen.nid = str_utils.get_next_name(screen.nid, self.data.keys())
        with HISTORY.change_set(f'Add {preset_name} UI', origin=self):
            self.data.append(screen)
        self.tree_list.reset(self.data.keys(), self.data.categories)
        self.tree_list.select_item(screen.nid)
        return screen.nid

    def delete_from_db(self, nid: NID) -> bool:
        if nid not in self.data:
            return False
        with HISTORY.change_set('Delete %s' % nid, origin=self):
            if self._on_delete(nid):
                self.data.remove_key(nid)
                return True
        return False

    def _on_nid_changed(self, old_nid: NID, new_nid: NID) -> None:
        HISTORY.rewrite(DType.UI_SCREENS, old_nid, new_nid)

    def _on_delete(self, nid: NID) -> bool:
        return reference_dialogs.check_delete(DType.UI_SCREENS, nid, 'UI Screen', self)

    def reset(self) -> None:
        prev_nid = self.right_frame.current.nid if self.right_frame.current is not None else None
        prev_sel = self.right_frame.selected_nid
        ui_assets.mark_fonts_dirty()
        self.right_frame._refresh_sample_combos()
        self.right_frame.canvas.clear_renderer_cache()
        super().reset()
        # Preserve the active layer selection when resetting the same screen
        # (e.g. after focus changes or non-destructive external history commits).
        cur = self.right_frame.current
        if cur is not None and cur.nid == prev_nid and prev_sel and cur.find_element(prev_sel) is not None:
            self.right_frame.selected_nid = prev_sel
            self.right_frame.canvas.set_selected_nid(prev_sel)
            self.right_frame._rebuild_hierarchy_tree()
            self.right_frame._sync_inspector()

    def _reload_assets(self) -> None:
        ui_assets.reload_sprites(self._res)
        self.right_frame.canvas.clear_renderer_cache()
        self.right_frame.canvas.refresh_preview()
        self.right_frame._sync_inspector()

    def _open_sprite_manager(self) -> None:
        from app.editor.ui_editor.sprite_manager import UISpriteManagerDialog
        if self._sprite_mgr_dlg is None:
            dlg = UISpriteManagerDialog(resources=self._res, parent=self)
            dlg.sprites_changed.connect(self._on_sprites_changed)
            dlg.finished.connect(self._on_sprite_mgr_closed)
            self._sprite_mgr_dlg = dlg
        self._sprite_mgr_dlg.show()
        self._sprite_mgr_dlg.raise_()
        self._sprite_mgr_dlg.activateWindow()

    def _on_sprite_mgr_closed(self) -> None:
        self._sprite_mgr_dlg = None

    def _on_sprites_changed(self) -> None:
        self.right_frame.canvas.clear_renderer_cache()
        self.right_frame.canvas.refresh_preview()
        self.right_frame._sync_inspector()

    def _on_history_changed(self, _origin, change_set) -> None:
        deltas = getattr(change_set, 'deltas', ())
        fonts_changed = any(getattr(d, 'catalog', None) is self._res.fonts for d in deltas)
        sprites_changed = any(getattr(d, 'catalog', None) is self._res.custom_sprites for d in deltas)
        if fonts_changed:
            ui_assets.mark_fonts_dirty()
        if sprites_changed:
            ui_assets.sync_custom_sprites(self._res)
        if fonts_changed or sprites_changed:
            try:
                self.right_frame.canvas.clear_renderer_cache()
                self.right_frame.canvas.refresh_preview()
                self.right_frame._sync_inspector()
            except RuntimeError:
                self._detach_history()

    def _detach_history(self) -> None:
        if getattr(self, '_history_listening', False):
            try:
                HISTORY.unlisten(self._on_history_changed)
            except ValueError:
                pass
            self._history_listening = False

    def closeEvent(self, event) -> None:
        self._detach_history()
        super().closeEvent(event)
