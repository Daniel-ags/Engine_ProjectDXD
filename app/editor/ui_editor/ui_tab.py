from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app import constants, dark_theme
from app.data.database.database import Database
from app.data.database.database_types import DatabaseType as DType
from app.data.database.ui_presets import BUILTIN_PRESETS
from app.data.database.ui_screens import UIScreenCatalog
from app.data.resources.resources import Resources
from app.editor import reference_dialogs
from app.editor.edit_history import HISTORY
from app.editor.new_editor_tab import NewEditorTab
from app.editor.ui_editor import ui_assets
from app.editor.ui_editor.ui_properties import UIScreenProperties
from app.utilities import str_utils
from app.utilities.typing import NID


class UIScreenDatabase(NewEditorTab):
    """Master editor tab for creating, editing, and deleting declarative UI screens."""

    catalog_type = UIScreenCatalog
    properties_type = UIScreenProperties
    allow_copy_and_paste = True
    allow_duplicate = True
    allow_rename = True
    icon_size = 16
    reads_maps = False

    def __init__(self, parent, database: Database, resources: Optional[Resources] = None) -> None:
        super().__init__(parent, database, resources)
        self.resize(1220, 740)

        # Arrange the left column as a vertical splitter: Screens (top) + Element Hierarchy (bottom).
        screens_container = QWidget(self.left_frame)
        screens_layout = QVBoxLayout(screens_container)
        screens_layout.setContentsMargins(0, 0, 0, 0)
        screens_layout.setSpacing(4)

        old_layout = self.left_frame.layout()
        widgets_to_move = []
        while old_layout.count():
            item = old_layout.takeAt(0)
            if item.widget() is not None:
                widgets_to_move.append(item.widget())
        for w in widgets_to_move:
            screens_layout.addWidget(w)

        action_row = QHBoxLayout()
        action_row.setSpacing(4)
        preset_btn = QToolButton(screens_container)
        preset_btn.setText('Customize Built-in')
        preset_btn.setPopupMode(QToolButton.InstantPopup)
        preset_menu = QMenu(preset_btn)
        for label in BUILTIN_PRESETS:
            preset_menu.addAction(label, lambda name=label: self.add_builtin_preset(name))
        preset_btn.setMenu(preset_menu)
        action_row.addWidget(preset_btn, 1)

        import_btn = QPushButton('Sprites...', screens_container)
        import_btn.setToolTip('Manage project UI sprites (custom_sprites) with staging and undo')
        import_btn.clicked.connect(self._open_sprite_manager)
        action_row.addWidget(import_btn)

        reload_btn = QPushButton('Reload', screens_container)
        reload_btn.setToolTip('Reload UI sprites and fonts for preview')
        reload_btn.clicked.connect(self._reload_assets)
        action_row.addWidget(reload_btn)
        screens_layout.addLayout(action_row)

        self.left_splitter = QSplitter(Qt.Vertical, self.left_frame)
        self.left_splitter.setChildrenCollapsible(False)
        self.left_splitter.setStyleSheet(dark_theme.splitter_handle_style())
        self.left_splitter.addWidget(screens_container)
        self.left_splitter.addWidget(self.right_frame.hierarchy_panel)
        self.left_splitter.setStretchFactor(0, 1)
        self.left_splitter.setStretchFactor(1, 2)
        old_layout.addWidget(self.left_splitter)

        self.splitter.setSizes([250, 950])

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
        return None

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
        # Unlike core catalogs (units/classes), UI screens may be emptied completely to restore defaults.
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
        ui_assets.mark_fonts_dirty()
        self.right_frame._refresh_sample_combos()
        self.right_frame.canvas.clear_renderer_cache()
        super().reset()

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
