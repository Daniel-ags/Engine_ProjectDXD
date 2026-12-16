from __future__ import annotations

from typing import Callable, List, Optional

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QSpinBox,
    QSplitter,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app import constants, dark_theme
from app.data.database.database import DB, Database
from app.data.database.ui_screens import (
    CONTAINER_TYPES,
    ELEMENT_LABELS,
    UIElementPrefab,
    UIScreenPrefab,
    create_element,
)
from app.data.resources.resources import RESOURCES, Resources
from app.editor.edit_history import HISTORY
from app.editor.ui_editor import ui_assets
from app.editor.ui_editor.ui_canvas import RESOLUTION_PRESETS, UICanvasView
from app.editor.ui_editor.ui_inspector import UIInspector
from app.utilities.typing import NID


class _CustomResolutionDialog(QDialog):
    def __init__(self, width: int, height: int, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle('Custom Preview Resolution')
        form = QFormLayout(self)
        self.w_spin = QSpinBox(self)
        self.w_spin.setRange(64, 1920)
        self.w_spin.setValue(width)
        self.h_spin = QSpinBox(self)
        self.h_spin.setRange(64, 1080)
        self.h_spin.setValue(height)
        form.addRow('Width (px)', self.w_spin)
        form.addRow('Height (px)', self.h_spin)
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        form.addRow(btns)


class UIScreenProperties(QWidget):
    """Main workspace widget for a UIScreenPrefab: hierarchy panel, preview canvas, and inspector."""

    title = 'UI Screen'

    def __init__(
        self,
        parent,
        current: Optional[UIScreenPrefab] = None,
        attempt_change_nid: Optional[Callable[[NID, NID], bool]] = None,
        on_icon_change: Optional[Callable] = None,
    ) -> None:
        super().__init__(parent)
        self.window = parent
        self._db: Database = getattr(parent, '_db', None) or DB
        self._res: Resources = getattr(parent, '_res', None) or RESOURCES
        self.current: Optional[UIScreenPrefab] = None
        self.selected_nid: Optional[str] = None
        self._loading_tree = False
        self._loading_toolbar = False

        self.hierarchy_panel = self._build_hierarchy_panel()
        center_panel = self._build_center_panel()
        self.inspector = UIInspector(self._db, self._res, attempt_change_nid, self)
        self.inspector.changed.connect(self._on_inspector_changed)
        self.inspector.element_nid_changed.connect(self._on_element_nid_changed)

        # Standard NewEditorTab / undo test contract
        self.nid_box = self.inspector.screen_nid_box

        self.inner_splitter = QSplitter(Qt.Horizontal, self)
        self.inner_splitter.setChildrenCollapsible(False)
        self.inner_splitter.setStyleSheet(dark_theme.splitter_handle_style())
        self.inner_splitter.addWidget(center_panel)
        self.inner_splitter.addWidget(self.inspector)
        self.inner_splitter.setStretchFactor(0, 3)
        self.inner_splitter.setStretchFactor(1, 1)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.inner_splitter)

        self._refresh_sample_combos()
        self.set_current(current)

    def nid_done_editing(self) -> None:
        self.inspector.nid_done_editing()

    def save_state(self):
        return self.inner_splitter.saveState()

    def restore_state(self, state) -> None:
        if state:
            self.inner_splitter.restoreState(state)

    # ------------------------------------------------------------------
    # Sub-panels
    # ------------------------------------------------------------------
    def _build_hierarchy_panel(self) -> QWidget:
        panel = QWidget(self)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(4)

        header = QHBoxLayout()
        header.setContentsMargins(2, 0, 2, 0)
        title = QLabel('Elements', panel)
        title.setStyleSheet('font-weight: bold;')
        header.addWidget(title)
        header.addStretch(1)

        add_btn = QToolButton(panel)
        add_btn.setText('+ Add')
        add_btn.setPopupMode(QToolButton.InstantPopup)
        add_menu = QMenu(add_btn)
        for key, label in ELEMENT_LABELS.items():
            add_menu.addAction(label, lambda k=key: self._add_element(k))
        add_btn.setMenu(add_menu)
        header.addWidget(add_btn)
        lay.addLayout(header)

        self.hierarchy_tree = QTreeWidget(panel)
        self.hierarchy_tree.setHeaderLabels(['ID', 'Type', 'Vis'])
        self.hierarchy_tree.setRootIsDecorated(True)
        self.hierarchy_tree.setSelectionMode(QTreeWidget.SingleSelection)
        hdr = self.hierarchy_tree.header()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.hierarchy_tree.itemSelectionChanged.connect(self._on_tree_selection_changed)
        self.hierarchy_tree.itemChanged.connect(self._on_tree_item_changed)
        lay.addWidget(self.hierarchy_tree, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(2)
        for text, tip, slot in (
            ('↑', 'Move earlier (back)', lambda: self._move_element(-1)),
            ('↓', 'Move later (front)', lambda: self._move_element(1)),
            ('→', 'Nest into previous sibling', self._nest_element),
            ('←', 'Move out to parent', self._unnest_element),
            ('Dup', 'Duplicate element', self._duplicate_element),
            ('Del', 'Delete element', self._delete_element),
        ):
            b = QPushButton(text, panel)
            b.setToolTip(tip)
            b.setFixedHeight(22)
            b.setMinimumWidth(26)
            b.clicked.connect(slot)
            btn_row.addWidget(b)
        lay.addLayout(btn_row)
        return panel

    def _build_center_panel(self) -> QWidget:
        panel = QWidget(self)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)

        # Row 1: Resolution, small-map simulation, guides, grid, zoom, backdrop
        row1 = QHBoxLayout()
        row1.setSpacing(6)
        row1.addWidget(QLabel('Res:', panel))
        self.res_combo = QComboBox(panel)
        for label, size in RESOLUTION_PRESETS:
            self.res_combo.addItem(label, size)
        self.res_combo.addItem('Custom...', 'custom')
        self.res_combo.activated.connect(self._on_res_changed)
        row1.addWidget(self.res_combo)

        self.small_map_cb = QCheckBox('15×10 Map', panel)
        self.small_map_cb.setToolTip('Simulate a centered 15×10 tilemap inside the preview resolution')
        self.small_map_cb.clicked.connect(self._on_small_map_toggled)
        row1.addWidget(self.small_map_cb)

        self.guides_cb = QCheckBox('Guides', panel)
        self.guides_cb.setChecked(True)
        self.guides_cb.clicked.connect(self._on_guides_toggled)
        row1.addWidget(self.guides_cb)

        row1.addWidget(QLabel('Grid:', panel))
        self.grid_combo = QComboBox(panel)
        for label, step in (('Off', 0), ('1px', 1), ('8px', 8), ('16px', 16)):
            self.grid_combo.addItem(label, step)
        self.grid_combo.activated.connect(self._on_grid_changed)
        row1.addWidget(self.grid_combo)

        self.snap_cb = QCheckBox('Snap', panel)
        self.snap_cb.clicked.connect(self._on_snap_toggled)
        row1.addWidget(self.snap_cb)

        row1.addWidget(QLabel('Zoom:', panel))
        self.zoom_combo = QComboBox(panel)
        for z in (1, 2, 3, 4, 5, 6):
            self.zoom_combo.addItem(f'{z}×', z)
        self.zoom_combo.setCurrentIndex(2)
        self.zoom_combo.activated.connect(self._on_zoom_changed)
        row1.addWidget(self.zoom_combo)

        row1.addWidget(QLabel('BG:', panel))
        self.bg_combo = QComboBox(panel)
        self.bg_combo.addItem('Checker', 'checker')
        self.bg_combo.addItem('Dark', 'dark')
        self.bg_combo.addItem('Panorama', 'panorama')
        self.bg_combo.activated.connect(self._on_bg_changed)
        row1.addWidget(self.bg_combo)

        self.bg_pano_combo = QComboBox(panel)
        self.bg_pano_combo.hide()
        self.bg_pano_combo.activated[str].connect(self._on_bg_pano_changed)
        row1.addWidget(self.bg_pano_combo)
        row1.addStretch(1)
        lay.addLayout(row1)

        # Row 2: Mock sample context for previewing HUD bindings
        row2 = QHBoxLayout()
        row2.setSpacing(6)
        row2.addWidget(QLabel('Sample Unit:', panel))
        self.sample_unit = QComboBox(panel)
        self.sample_unit.activated.connect(self._rebuild_mock_context)
        row2.addWidget(self.sample_unit)

        row2.addWidget(QLabel('HP%:', panel))
        self.sample_hp = QSpinBox(panel)
        self.sample_hp.setRange(0, 100)
        self.sample_hp.setValue(75)
        self.sample_hp.setFixedWidth(54)
        self.sample_hp.valueChanged.connect(self._rebuild_mock_context)
        row2.addWidget(self.sample_hp)

        row2.addWidget(QLabel('Terrain:', panel))
        self.sample_terrain = QComboBox(panel)
        self.sample_terrain.activated.connect(self._rebuild_mock_context)
        row2.addWidget(self.sample_terrain)

        self.sample_tile_hp_cb = QCheckBox('Tile HP', panel)
        self.sample_tile_hp_cb.clicked.connect(self._rebuild_mock_context)
        row2.addWidget(self.sample_tile_hp_cb)

        self.sample_tile_hp = QSpinBox(panel)
        self.sample_tile_hp.setRange(1, 999)
        self.sample_tile_hp.setValue(20)
        self.sample_tile_hp.setFixedWidth(52)
        self.sample_tile_hp.setEnabled(False)
        self.sample_tile_hp.valueChanged.connect(self._rebuild_mock_context)
        row2.addWidget(self.sample_tile_hp)

        row2.addWidget(QLabel('Obj:', panel))
        self.sample_obj = QLineEdit('Seize gate', panel)
        self.sample_obj.setFixedWidth(110)
        self.sample_obj.textEdited.connect(self._rebuild_mock_context)
        row2.addWidget(self.sample_obj)
        row2.addStretch(1)
        lay.addLayout(row2)

        # Canvas
        self.canvas = UICanvasView(self._db, self._res, panel)
        self.canvas.element_selected.connect(self._on_canvas_selected)
        self.canvas.geometry_changed.connect(self._on_canvas_geometry_changed)
        self.canvas.edit_committed.connect(self._on_canvas_committed)
        self.canvas.delete_requested.connect(self._delete_element)
        self.canvas.cursor_moved.connect(self._on_cursor_moved)
        lay.addWidget(self.canvas, 1)

        # Footer status line
        self.status_label = QLabel('', panel)
        self.status_label.setStyleSheet('color: #aaa; font-size: 9pt;')
        lay.addWidget(self.status_label)
        return panel

    # ------------------------------------------------------------------
    # State synchronization (never mutates DB/prefabs)
    # ------------------------------------------------------------------
    def _refresh_sample_combos(self) -> None:
        self._loading_toolbar = True
        try:
            prev_unit = self.sample_unit.currentText()
            self.sample_unit.clear()
            for u in self._db.units:
                self.sample_unit.addItem(u.nid)
            if prev_unit and self.sample_unit.findText(prev_unit) >= 0:
                self.sample_unit.setCurrentText(prev_unit)

            prev_terrain = self.sample_terrain.currentText()
            self.sample_terrain.clear()
            for t in self._db.terrain:
                self.sample_terrain.addItem(t.nid)
            if prev_terrain and self.sample_terrain.findText(prev_terrain) >= 0:
                self.sample_terrain.setCurrentText(prev_terrain)

            prev_pano = self.bg_pano_combo.currentText()
            self.bg_pano_combo.clear()
            for p in sorted(self._res.panoramas.keys()):
                self.bg_pano_combo.addItem(p)
            if prev_pano and self.bg_pano_combo.findText(prev_pano) >= 0:
                self.bg_pano_combo.setCurrentText(prev_pano)
        finally:
            self._loading_toolbar = False

    def _make_context(self):
        tile_hp = self.sample_tile_hp.value() if self.sample_tile_hp_cb.isChecked() else None
        return ui_assets.build_mock_context(
            db=self._db,
            unit_nid=self.sample_unit.currentText() or None,
            terrain_nid=self.sample_terrain.currentText() or None,
            terrain_hp=tile_hp,
            objective_text=self.sample_obj.text(),
            hp_ratio=self.sample_hp.value() / 100.0,
        )

    def _rebuild_mock_context(self, *_args) -> None:
        if self._loading_toolbar:
            return
        self.sample_tile_hp.setEnabled(self.sample_tile_hp_cb.isChecked())
        self.canvas.set_context(self._make_context())
        self._update_status_and_error()

    def set_current(self, current: Optional[UIScreenPrefab]) -> None:
        same_screen = current is self.current
        self.current = current
        if not same_screen or (self.current is not None and self.selected_nid and self.current.find_element(self.selected_nid) is None):
            self.selected_nid = None
        self.hierarchy_panel.setEnabled(self.current is not None)
        self._rebuild_hierarchy_tree()
        self.canvas.context = self._make_context()
        self.canvas.set_screen(self.current, self.selected_nid)
        self._sync_inspector()
        self._update_status_and_error()

    def refresh_after_external_change(self) -> None:
        self._refresh_sample_combos()
        self.canvas.clear_renderer_cache()
        self.set_current(self.current)

    def _rebuild_hierarchy_tree(self) -> None:
        self._loading_tree = True
        try:
            self.hierarchy_tree.clear()
            if self.current is None:
                return
            root_item = QTreeWidgetItem([f'{self.current.nid} (Screen)', 'Screen', ''])
            root_item.setData(0, Qt.UserRole, None)
            self.hierarchy_tree.addTopLevelItem(root_item)

            target_item: Optional[QTreeWidgetItem] = root_item if self.selected_nid is None else None

            def add_children(parent_item: QTreeWidgetItem, elems: List[UIElementPrefab]) -> None:
                nonlocal target_item
                for elem in elems:
                    item = QTreeWidgetItem([elem.nid, ELEMENT_LABELS.get(elem.element_type, elem.element_type), ''])
                    item.setData(0, Qt.UserRole, elem.nid)
                    item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                    item.setCheckState(2, Qt.Checked if elem.visible else Qt.Unchecked)
                    parent_item.addChild(item)
                    if elem.nid == self.selected_nid:
                        target_item = item
                    add_children(item, elem.children)

            add_children(root_item, self.current.elements)
            self.hierarchy_tree.expandAll()
            if target_item is not None:
                self.hierarchy_tree.setCurrentItem(target_item)
        finally:
            self._loading_tree = False

    def _error_for_nid(self, nid: str) -> str:
        if self.canvas.last_result is None:
            return ''
        errs = self.canvas.last_result.errors
        if nid in errs:
            return errs[nid]
        tmap = self.canvas.last_result.template_nid_map
        for key, msg in errs.items():
            if tmap.get(key) == nid:
                return msg
        return ''

    def _sync_inspector(self) -> None:
        elem = self.current.find_element(self.selected_nid) if (self.current and self.selected_nid) else None
        err = self._error_for_nid(elem.nid) if elem is not None else ''
        self.inspector.set_target(self.current, elem, err)

    def _update_status_and_error(self, cursor: Optional[tuple[int, int]] = None) -> None:
        if self.current is None or self.canvas.last_result is None:
            self.status_label.setText('')
            return
        vp_w, vp_h = self.canvas.current_viewport().size
        sx, sy, sw, sh = self.canvas.last_result.layout.screen_rect
        parts = [f'Viewport: {vp_w}×{vp_h}', f'Screen: ({sx}, {sy}) {sw}×{sh}']
        ov_count = self.canvas.last_result.applied_override_count
        if ov_count > 0:
            parts.append(f'Overrides: {ov_count}')
        if cursor is not None:
            parts.append(f'Cursor: ({cursor[0]}, {cursor[1]})')
        errs = self.canvas.last_result.errors
        if errs:
            parts.append(f'Errors: {len(errs)}')
        self.status_label.setText('   |   '.join(parts))
        if self.selected_nid is not None:
            self.inspector.set_error(self._error_for_nid(self.selected_nid))

    def _commit(self, label: str) -> None:
        HISTORY.commit(label, origin=self.window)

    # ------------------------------------------------------------------
    # Element mutations
    # ------------------------------------------------------------------
    def _add_element(self, elem_type: str) -> None:
        if self.current is None:
            return
        new_nid = self.current.next_element_nid(elem_type)
        elem = create_element(elem_type, new_nid)
        parent_elem = self.current.find_element(self.selected_nid) if self.selected_nid else None
        if parent_elem is not None and parent_elem.element_type in CONTAINER_TYPES:
            parent_elem.children.append(elem)
        elif parent_elem is not None:
            info = self.current.find_parent_and_index(parent_elem.nid)
            if info is not None:
                info[1].insert(info[2] + 1, elem)
            else:
                self.current.elements.append(elem)
        else:
            self.current.elements.append(elem)
        self.selected_nid = new_nid
        self._commit(f'Add {elem_type} {new_nid}')
        self.set_current(self.current)

    def _duplicate_element(self) -> None:
        if self.current is None or not self.selected_nid:
            return
        info = self.current.find_parent_and_index(self.selected_nid)
        if info is None:
            return
        _, container, idx = info
        clone = container[idx].clone()
        taken = set(self.current.all_element_nids())
        for node in clone.iter_elements():
            base = node.nid or node.element_type
            cand = base
            suffix = 2
            while cand in taken:
                cand = f'{base}_{suffix}'
                suffix += 1
            node.nid = cand
            taken.add(cand)
        clone.x += 4
        clone.y += 4
        container.insert(idx + 1, clone)
        self.selected_nid = clone.nid
        self._commit(f'Duplicate {clone.nid}')
        self.set_current(self.current)

    def _delete_element(self) -> None:
        if self.current is None or not self.selected_nid:
            return
        info = self.current.find_parent_and_index(self.selected_nid)
        if info is None:
            return
        _, container, idx = info
        removed = container.pop(idx)
        if container:
            self.selected_nid = container[min(idx, len(container) - 1)].nid
        else:
            self.selected_nid = info[0].nid if info[0] is not None else None
        self._commit(f'Delete {removed.nid}')
        self.set_current(self.current)

    def _move_element(self, delta: int) -> None:
        if self.current is None or not self.selected_nid:
            return
        info = self.current.find_parent_and_index(self.selected_nid)
        if info is None:
            return
        _, container, idx = info
        new_idx = idx + delta
        if new_idx < 0 or new_idx >= len(container):
            return
        elem = container.pop(idx)
        container.insert(new_idx, elem)
        self._commit(f'Reorder {elem.nid}')
        self.set_current(self.current)

    def _nest_element(self) -> None:
        if self.current is None or not self.selected_nid:
            return
        info = self.current.find_parent_and_index(self.selected_nid)
        if info is None or info[2] == 0:
            return
        _, container, idx = info
        new_parent = container[idx - 1]
        elem = container.pop(idx)
        new_parent.children.append(elem)
        self._commit(f'Nest {elem.nid}')
        self.set_current(self.current)

    def _unnest_element(self) -> None:
        if self.current is None or not self.selected_nid:
            return
        info = self.current.find_parent_and_index(self.selected_nid)
        if info is None or info[0] is None:
            return
        parent_elem, container, idx = info
        grand = self.current.find_parent_and_index(parent_elem.nid)
        if grand is None:
            return
        elem = container.pop(idx)
        grand[1].insert(grand[2] + 1, elem)
        self._commit(f'Unnest {elem.nid}')
        self.set_current(self.current)

    # ------------------------------------------------------------------
    # Signal handlers
    # ------------------------------------------------------------------
    def _on_tree_selection_changed(self) -> None:
        if self._loading_tree or self.current is None:
            return
        item = self.hierarchy_tree.currentItem()
        nid = item.data(0, Qt.UserRole) if item is not None else None
        if nid != self.selected_nid:
            self.selected_nid = nid
            self.canvas.set_selected_nid(nid)
            self._sync_inspector()

    def _on_tree_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if self._loading_tree or self.current is None or column != 2:
            return
        nid = item.data(0, Qt.UserRole)
        if not nid:
            return
        elem = self.current.find_element(nid)
        if elem is None:
            return
        new_vis = item.checkState(2) == Qt.Checked
        if elem.visible != new_vis:
            elem.visible = new_vis
            self._commit(f'Toggle {nid}')
            self.canvas.refresh_preview()
            if self.selected_nid == nid:
                self._sync_inspector()

    def _on_canvas_selected(self, nid: Optional[str]) -> None:
        self.selected_nid = nid
        self._rebuild_hierarchy_tree()
        self._sync_inspector()

    def _on_canvas_geometry_changed(self) -> None:
        self.inspector.refresh_geometry()
        self._update_status_and_error()

    def _on_canvas_committed(self, label: str) -> None:
        self._commit(label)
        self._update_status_and_error()

    def _on_cursor_moved(self, x: int, y: int) -> None:
        self._update_status_and_error((x, y))

    def _on_inspector_changed(self, label: str, commit_now: bool) -> None:
        self.canvas.refresh_preview()
        self._update_status_and_error()
        if commit_now:
            self._commit(label)
            self._rebuild_hierarchy_tree()

    def _on_element_nid_changed(self, old_nid: str, new_nid: str) -> None:
        if self.selected_nid == old_nid:
            self.selected_nid = new_nid
        self.canvas.set_selected_nid(self.selected_nid)
        self._rebuild_hierarchy_tree()

    # ------------------------------------------------------------------
    # Preview toolbar handlers
    # ------------------------------------------------------------------
    def _on_res_changed(self) -> None:
        data = self.res_combo.currentData()
        if data == 'custom':
            w, h = self.canvas.current_viewport().size
            dlg = _CustomResolutionDialog(w, h, self)
            if dlg.exec_() == QDialog.Accepted:
                self.canvas.set_preview_resolution((dlg.w_spin.value(), dlg.h_spin.value()))
            self._update_status_and_error()
            return
        self.canvas.set_preview_resolution(data)
        self._update_status_and_error()

    def _on_small_map_toggled(self, checked: bool) -> None:
        self.canvas.simulate_small_map = bool(checked)
        self.canvas.refresh_preview()
        self._update_status_and_error()

    def _on_guides_toggled(self, checked: bool) -> None:
        self.canvas.show_guides = bool(checked)
        self.canvas.viewport().update()

    def _on_grid_changed(self) -> None:
        self.canvas.grid_step = int(self.grid_combo.currentData() or 0)
        self.canvas.viewport().update()

    def _on_snap_toggled(self, checked: bool) -> None:
        self.canvas.snap_to_grid = bool(checked)

    def _on_zoom_changed(self) -> None:
        self.canvas.set_zoom(int(self.zoom_combo.currentData() or 3))

    def _on_bg_changed(self) -> None:
        mode = self.bg_combo.currentData() or 'checker'
        self.canvas.bg_mode = mode
        self.bg_pano_combo.setVisible(mode == 'panorama')
        if mode == 'panorama':
            self.canvas.set_bg_panorama(self.bg_pano_combo.currentText())
        else:
            self.canvas.viewport().update()

    def _on_bg_pano_changed(self, nid: str) -> None:
        self.canvas.set_bg_panorama(nid)
