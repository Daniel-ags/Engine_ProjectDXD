from __future__ import annotations

from typing import Callable, List, Optional, Tuple

from PyQt5.QtCore import QPoint, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QDropEvent, QKeySequence
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QAction,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QShortcut,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStyle,
    QTabBar,
    QToolBar,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app import dark_theme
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
from app.editor.ui_editor.ui_widgets import ELEMENT_CATEGORIES, element_type_icon, lt_icon
from app.extensions.custom_gui import ComboBox, Dialog
from app.utilities.typing import NID


class _CustomResolutionDialog(Dialog):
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
        form.addRow(self.buttonbox)


class _LayersTreeWidget(QTreeWidget):
    """Hierarchy tree supporting safe Drag & Drop reordering and container reparenting."""

    reparent_requested = pyqtSignal(str, object, int)  # (dragged_nid, new_parent_nid_or_None, insert_index)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setContextMenuPolicy(Qt.CustomContextMenu)

    def dropEvent(self, event: QDropEvent) -> None:
        dragged = self.currentItem()
        if dragged is None:
            event.ignore()
            return
        dragged_nid = dragged.data(0, Qt.UserRole)
        if not dragged_nid:
            event.ignore()
            return

        target = self.itemAt(event.pos())
        pos = self.dropIndicatorPosition()
        if target is None:
            event.ignore()
            return

        target_nid = target.data(0, Qt.UserRole)  # None means Screen root
        target_is_container = bool(target.data(1, Qt.UserRole))

        if pos == QAbstractItemView.OnItem:
            if target_nid is None or target_is_container:
                new_parent_nid = target_nid
                insert_idx = target.childCount()
            else:
                parent_item = target.parent()
                new_parent_nid = parent_item.data(0, Qt.UserRole) if parent_item is not None else None
                insert_idx = (parent_item.indexOfChild(target) + 1) if parent_item is not None else 0
        elif pos in (QAbstractItemView.AboveItem, QAbstractItemView.BelowItem):
            if target_nid is None:
                new_parent_nid = None
                insert_idx = 0 if pos == QAbstractItemView.AboveItem else target.childCount()
            else:
                parent_item = target.parent()
                new_parent_nid = parent_item.data(0, Qt.UserRole) if parent_item is not None else None
                base_idx = parent_item.indexOfChild(target) if parent_item is not None else 0
                insert_idx = base_idx if pos == QAbstractItemView.AboveItem else base_idx + 1
        else:
            event.ignore()
            return

        event.ignore()
        self.reparent_requested.emit(dragged_nid, new_parent_nid, insert_idx)


class UIScreenProperties(QWidget):
    """Main workspace widget: LT QToolBar + Canvas (center) and Layers + Tabbed Inspector (right)."""

    title = 'UI Screen'
    request_templates = pyqtSignal()
    reload_requested = pyqtSignal()
    select_screen_requested = pyqtSignal(str)
    add_info_page_requested = pyqtSignal()
    screen_status_changed = pyqtSignal()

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
        self._clipboard_elem: Optional[UIElementPrefab] = None
        self._loading_tree = False
        self._loading_toolbar = False
        self._selected_preview_page_nid: Optional[str] = None
        self._info_tab_nids: List[str] = []

        center_panel = self._build_center_panel()
        self.hierarchy_panel = self._build_hierarchy_panel()
        self.inspector = UIInspector(
            self._db,
            self._res,
            attempt_change_nid,
            self,
            context_provider=lambda: self.canvas.context,
            layout_provider=self._get_current_layout_rects,
        )
        self.inspector.changed.connect(self._on_inspector_changed)
        self.inspector.element_nid_changed.connect(self._on_element_nid_changed)
        self.inspector.align_requested.connect(self._align_selected)
        self.inspector.duplicate_requested.connect(self._duplicate_element)
        self.inspector.delete_requested.connect(self._delete_element)

        # Standard NewEditorTab / undo test contract
        self.nid_box = self.inspector.screen_nid_box

        # Right side: vertical splitter matching MapEditor (Layers on top, Properties below)
        self.right_splitter = QSplitter(Qt.Vertical, self)
        self.right_splitter.setChildrenCollapsible(False)
        self.right_splitter.setStyleSheet(dark_theme.splitter_handle_style())
        self.right_splitter.addWidget(self.hierarchy_panel)
        self.right_splitter.addWidget(self.inspector)
        self.right_splitter.setStretchFactor(0, 2)
        self.right_splitter.setStretchFactor(1, 3)
        self.right_splitter.setSizes([250, 480])

        self.inner_splitter = QSplitter(Qt.Horizontal, self)
        self.inner_splitter.setChildrenCollapsible(False)
        self.inner_splitter.setStyleSheet(dark_theme.splitter_handle_style())
        self.inner_splitter.addWidget(center_panel)
        self.inner_splitter.addWidget(self.right_splitter)
        self.inner_splitter.setStretchFactor(0, 3)
        self.inner_splitter.setStretchFactor(1, 1)
        self.inner_splitter.setSizes([700, 380])

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.inner_splitter)

        self._setup_shortcuts()
        self._refresh_sample_combos()
        self.set_current(current)

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence('Ctrl+D'), self, activated=self._duplicate_element)
        QShortcut(QKeySequence('F2'), self, activated=self._rename_selected_dialog)
        QShortcut(QKeySequence('Ctrl+0'), self, activated=self._fit_canvas_zoom)

    def nid_done_editing(self) -> None:
        self.inspector.nid_done_editing()

    def save_state(self):
        return [self.inner_splitter.saveState(), self.right_splitter.saveState()]

    def restore_state(self, state) -> None:
        if isinstance(state, (list, tuple)) and len(state) >= 2:
            if state[0]:
                self.inner_splitter.restoreState(state[0])
            if state[1]:
                self.right_splitter.restoreState(state[1])
        elif state:
            self.inner_splitter.restoreState(state)

    # ------------------------------------------------------------------
    # Layers panel (MapEditor / CombatAnimProperties QGroupBox + LT icon row)
    # ------------------------------------------------------------------
    def _populate_add_menu(self, menu: QMenu, insert_pos: Optional[Tuple[int, int]] = None) -> None:
        for cat_name, items in ELEMENT_CATEGORIES:
            sub = menu.addMenu(cat_name)
            for key, label, desc in items:
                act = sub.addAction(element_type_icon(key), label)
                act.setToolTip(desc)
                act.triggered.connect(lambda _c=False, k=key, p=insert_pos: self._add_element(k, pos=p))

    def _build_hierarchy_panel(self) -> QWidget:
        group = QGroupBox('Layers', self)
        lay = QVBoxLayout(group)
        lay.setContentsMargins(4, 6, 4, 4)
        lay.setSpacing(4)

        self.layer_filter = QLineEdit(group)
        self.layer_filter.setPlaceholderText('Filter layers...')
        self.layer_filter.setClearButtonEnabled(True)
        self.layer_filter.textChanged.connect(self._apply_layer_filter)
        lay.addWidget(self.layer_filter)

        self.hierarchy_tree = _LayersTreeWidget(group)
        self.hierarchy_tree.setHeaderLabels(['Layer', 'Active'])
        self.hierarchy_tree.headerItem().setToolTip(1, 'Include this layer in the game (unchecking hides it in-game too)')
        self.hierarchy_tree.setRootIsDecorated(True)
        self.hierarchy_tree.setSelectionMode(QTreeWidget.SingleSelection)
        hdr = self.hierarchy_tree.header()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.hierarchy_tree.itemSelectionChanged.connect(self._on_tree_selection_changed)
        self.hierarchy_tree.itemChanged.connect(self._on_tree_item_changed)
        self.hierarchy_tree.itemDoubleClicked.connect(self._on_tree_double_clicked)
        self.hierarchy_tree.customContextMenuRequested.connect(self._on_tree_context_menu)
        self.hierarchy_tree.reparent_requested.connect(self._reparent_element)
        lay.addWidget(self.hierarchy_tree, 1)

        # Native LT icon button bar (matching CombatAnimProperties / MapEditor)
        btn_row = QHBoxLayout()
        btn_row.setSpacing(2)

        add_btn = QToolButton(group)
        add_btn.setIcon(lt_icon('plus'))
        add_btn.setText('Add')
        add_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        add_btn.setToolTip('Add a new UI element')
        add_btn.setPopupMode(QToolButton.InstantPopup)
        add_menu = QMenu(add_btn)
        self._populate_add_menu(add_menu)
        add_btn.setMenu(add_menu)
        btn_row.addWidget(add_btn)

        btn_row.addStretch(1)

        for icon_name, tip, slot in (
            ('up', 'Move backward (earlier in draw order)', lambda: self._move_element(-1)),
            ('down', 'Move forward (later in draw order)', lambda: self._move_element(1)),
            ('folder', 'Wrap selected element in a Group container', self._wrap_in_group),
            ('duplicate', 'Duplicate element (Ctrl+D)', self._duplicate_element),
            ('x', 'Delete element (Del)', self._delete_element),
        ):
            b = QPushButton(group)
            b.setIcon(lt_icon(icon_name))
            b.setToolTip(tip)
            b.setMaximumWidth(28)
            b.clicked.connect(slot)
            btn_row.addWidget(b)
        lay.addLayout(btn_row)
        return group

    # ------------------------------------------------------------------
    # Center panel (Official LT QToolBar + Canvas + Status Footer)
    # ------------------------------------------------------------------
    def _build_center_panel(self) -> QWidget:
        panel = QWidget(self)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)

        # Official Lex Talionis QToolBar (same pattern as tilemap_editor.py)
        self.toolbar = QToolBar(panel)
        self.toolbar.setIconSize(QSize(18, 18))
        self.toolbar.setMovable(False)

        # Undo / Redo actions
        self.undo_act = QAction(lt_icon('corner-up-left'), 'Undo', self)
        self.undo_act.setToolTip('Undo (Ctrl+Z)')
        self.undo_act.triggered.connect(self._do_undo)
        self.redo_act = QAction(lt_icon('corner-up-right'), 'Redo', self)
        self.redo_act.setToolTip('Redo (Ctrl+Y)')
        self.redo_act.triggered.connect(self._do_redo)
        self.toolbar.addAction(self.undo_act)
        self.toolbar.addAction(self.redo_act)
        self.toolbar.addSeparator()

        # Resolution selector (compact width so QToolBar never overflows)
        self.res_combo = ComboBox(self.toolbar)
        self.res_combo.setMaximumWidth(148)
        self.res_combo.setToolTip('Preview resolution (does not mutate project settings)')
        for label, size in RESOLUTION_PRESETS:
            self.res_combo.addItem(label, size)
        self.res_combo.addItem('Custom...', 'custom')
        self.res_combo.activated.connect(self._on_res_changed)
        self.toolbar.addWidget(self.res_combo)

        # Zoom controls (Zoom Out / Zoom Combo / Zoom In / Fit)
        self.zoom_out_act = QAction(lt_icon('zoom_out'), 'Zoom Out', self)
        self.zoom_out_act.triggered.connect(lambda: self.canvas.set_zoom(self.canvas.zoom - 1))
        self.toolbar.addAction(self.zoom_out_act)

        self.zoom_combo = ComboBox(self.toolbar)
        self.zoom_combo.setMaximumWidth(62)
        self.zoom_combo.setToolTip('Canvas zoom (Ctrl+Scroll or Ctrl+0 to Fit)')
        self.zoom_combo.addItem('Fit', 'fit')
        for z in (1, 2, 3, 4, 5, 6):
            self.zoom_combo.addItem(f'{z}×', z)
        self.zoom_combo.setCurrentIndex(0)
        self.zoom_combo.activated.connect(self._on_zoom_changed)
        self.toolbar.addWidget(self.zoom_combo)

        self.zoom_in_act = QAction(lt_icon('zoom_in'), 'Zoom In', self)
        self.zoom_in_act.triggered.connect(lambda: self.canvas.set_zoom(self.canvas.zoom + 1))
        self.toolbar.addAction(self.zoom_in_act)

        self.fit_act = QAction(lt_icon('resize'), 'Fit Canvas', self)
        self.fit_act.setToolTip('Fit screen inside view (Ctrl+0)')
        self.fit_act.triggered.connect(self._fit_canvas_zoom)
        self.toolbar.addAction(self.fit_act)
        self.toolbar.addSeparator()

        # Grid toggle + dropdown for grid step & snap
        grid_btn = QToolButton(self.toolbar)
        grid_btn.setIcon(lt_icon('gridlines'))
        grid_btn.setToolTip('Grid & Snap options')
        grid_btn.setPopupMode(QToolButton.InstantPopup)
        grid_menu = QMenu(grid_btn)
        self._grid_actions = {}
        for label, step in (('Grid: Off', 0), ('Grid: 1 px', 1), ('Grid: 8 px', 8), ('Grid: 16 px', 16)):
            act = grid_menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(step == 0)
            act.triggered.connect(lambda _c=False, s=step: self._set_grid_step(s))
            self._grid_actions[step] = act
        grid_menu.addSeparator()
        self.snap_act = grid_menu.addAction('Snap to Grid')
        self.snap_act.setCheckable(True)
        self.snap_act.toggled.connect(self._on_snap_toggled)
        grid_btn.setMenu(grid_menu)
        self.toolbar.addWidget(grid_btn)

        # Guides & overlays dropdown (move.png)
        guides_btn = QToolButton(self.toolbar)
        guides_btn.setIcon(lt_icon('move'))
        guides_btn.setToolTip('Guides, Smart Alignment & Map Simulation')
        guides_btn.setPopupMode(QToolButton.InstantPopup)
        guides_menu = QMenu(guides_btn)
        self.guides_act = guides_menu.addAction('Show Safe & Anchor Guides')
        self.guides_act.setCheckable(True)
        self.guides_act.setChecked(True)
        self.guides_act.toggled.connect(self._on_guides_toggled)

        self.smart_snap_act = guides_menu.addAction('Smart Alignment Guides (Alt to bypass)')
        self.smart_snap_act.setCheckable(True)
        self.smart_snap_act.setChecked(True)
        self.smart_snap_act.toggled.connect(self._on_smart_snap_toggled)

        self.small_map_act = guides_menu.addAction('Simulate 15×10 Small Map')
        self.small_map_act.setCheckable(True)
        self.small_map_act.setChecked(False)
        self.small_map_act.toggled.connect(self._on_small_map_toggled)
        guides_btn.setMenu(guides_menu)
        self.toolbar.addWidget(guides_btn)

        # Direct toggle for editor-only dashed outlines around built-in slots (real visuals always render!)
        self.slot_boxes_act = QAction(lt_icon('component_template'), 'Slot Outlines', self)
        self.slot_boxes_act.setCheckable(True)
        self.slot_boxes_act.setChecked(True)
        self.slot_boxes_act.setToolTip('Show/hide dashed outlines around built-in slots (never affects the game)')
        self.slot_boxes_act.toggled.connect(self._on_slot_boxes_toggled)
        self.toolbar.addAction(self.slot_boxes_act)

        # Show/hide R-button Help Tooltip bounding boxes on canvas
        self.help_overlay_act = QAction(lt_icon('component_attribute'), 'Help Regions (R)', self)
        self.help_overlay_act.setCheckable(True)
        self.help_overlay_act.setChecked(False)
        self.help_overlay_act.setToolTip('Highlight R-button Info tooltip regions on the canvas')
        self.help_overlay_act.toggled.connect(self._on_help_overlay_toggled)
        self.toolbar.addAction(self.help_overlay_act)

        # Preview Info Page inside Shell toggle (focus_layer.png — mirrors MapEditor!)
        self.shell_preview_act = QAction(lt_icon('focus_layer'), 'Preview Inside Shell', self)
        self.shell_preview_act.setCheckable(True)
        self.shell_preview_act.setChecked(True)
        self.shell_preview_act.setToolTip('When editing an Info Menu Page, preview it mounted inside info_menu_shell')
        self.shell_preview_act.toggled.connect(self._on_shell_preview_toggled)
        self.toolbar.addAction(self.shell_preview_act)

        # Backdrop selector
        bg_btn = QToolButton(self.toolbar)
        bg_btn.setIcon(lt_icon('image'))
        bg_btn.setToolTip('Canvas Backdrop (Checker / Dark / Panorama)')
        bg_btn.setPopupMode(QToolButton.InstantPopup)
        bg_menu = QMenu(bg_btn)
        self._bg_actions = {}
        for label, key in (('Checkerboard', 'checker'), ('Dark Solid', 'dark'), ('Panorama...', 'panorama')):
            act = bg_menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(key == 'checker')
            act.triggered.connect(lambda _c=False, k=key: self._set_bg_mode(k))
            self._bg_actions[key] = act
        bg_btn.setMenu(bg_menu)
        self.toolbar.addWidget(bg_btn)

        self.bg_pano_combo = ComboBox(self.toolbar)
        self.bg_pano_combo.activated[str].connect(self._on_bg_pano_changed)
        self._bg_pano_action = self.toolbar.addWidget(self.bg_pano_combo)
        self._bg_pano_action.setVisible(False)

        # Preview sample data drawer toggle (database.png)
        self.preview_data_act = QAction(lt_icon('database'), 'Preview Data', self)
        self.preview_data_act.setCheckable(True)
        self.preview_data_act.setChecked(False)
        self.preview_data_act.setToolTip('Show/hide sample unit, HP, terrain, and objective controls')
        self.preview_data_act.toggled.connect(self._on_preview_data_toggled)
        self.toolbar.addAction(self.preview_data_act)
        self.toolbar.addSeparator()

        # Export PNG (mirrors MapEditor.export_as_png) & Reload Assets (mirrors CombatAnimProperties)
        self.export_png_act = QAction(lt_icon('export_as_png'), 'Export Preview as PNG', self)
        self.export_png_act.setToolTip('Export current rendered preview as PNG...')
        self.export_png_act.triggered.connect(self.export_preview_as_png)
        self.toolbar.addAction(self.export_png_act)

        self.reload_act = QAction(self.style().standardIcon(QStyle.SP_BrowserReload), 'Reload Assets', self)
        self.reload_act.setToolTip('Reload UI sprites and fonts for preview')
        self.reload_act.triggered.connect(self.reload_requested.emit)
        self.toolbar.addAction(self.reload_act)

        lay.addWidget(self.toolbar)

        # Collapsible Preview Data QGroupBox (hidden by default)
        self.preview_drawer = QGroupBox('Preview Sample Data', panel)
        drawer_lay = QHBoxLayout(self.preview_drawer)
        drawer_lay.setContentsMargins(6, 4, 6, 4)
        drawer_lay.setSpacing(6)

        self._unit_lbl = QLabel('Unit:', self.preview_drawer)
        drawer_lay.addWidget(self._unit_lbl)
        self.sample_unit = ComboBox(self.preview_drawer)
        self.sample_unit.activated.connect(self._rebuild_mock_context)
        drawer_lay.addWidget(self.sample_unit)

        self._hp_lbl = QLabel('HP%:', self.preview_drawer)
        drawer_lay.addWidget(self._hp_lbl)
        self.sample_hp = QSpinBox(self.preview_drawer)
        self.sample_hp.setRange(0, 100)
        self.sample_hp.setValue(75)
        self.sample_hp.setFixedWidth(54)
        self.sample_hp.valueChanged.connect(self._rebuild_mock_context)
        drawer_lay.addWidget(self.sample_hp)

        self._terrain_lbl = QLabel('Terrain:', self.preview_drawer)
        drawer_lay.addWidget(self._terrain_lbl)
        self.sample_terrain = ComboBox(self.preview_drawer)
        self.sample_terrain.activated.connect(self._rebuild_mock_context)
        drawer_lay.addWidget(self.sample_terrain)

        self.sample_tile_hp_cb = QCheckBox('Tile HP', self.preview_drawer)
        self.sample_tile_hp_cb.clicked.connect(self._rebuild_mock_context)
        drawer_lay.addWidget(self.sample_tile_hp_cb)

        self.sample_tile_hp = QSpinBox(self.preview_drawer)
        self.sample_tile_hp.setRange(1, 999)
        self.sample_tile_hp.setValue(20)
        self.sample_tile_hp.setFixedWidth(52)
        self.sample_tile_hp.setEnabled(False)
        self.sample_tile_hp.valueChanged.connect(self._rebuild_mock_context)
        drawer_lay.addWidget(self.sample_tile_hp)

        self._obj_lbl = QLabel('Objective:', self.preview_drawer)
        drawer_lay.addWidget(self._obj_lbl)
        self.sample_obj = QLineEdit('Seize gate', self.preview_drawer)
        self.sample_obj.setFixedWidth(110)
        self.sample_obj.textEdited.connect(self._rebuild_mock_context)
        drawer_lay.addWidget(self.sample_obj)
        drawer_lay.addStretch(1)
        self.preview_drawer.hide()
        lay.addWidget(self.preview_drawer)

        # Unified Info Menu workspace bar (only visible when editing Info Menu shell or pages)
        self.info_bar = QFrame(panel)
        self.info_bar.setFrameShape(QFrame.StyledPanel)
        self.info_bar.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        info_lay = QHBoxLayout(self.info_bar)
        info_lay.setContentsMargins(4, 2, 6, 2)
        info_lay.setSpacing(4)

        self.info_tabs = QTabBar(self.info_bar)
        self.info_tabs.setDrawBase(False)
        self.info_tabs.setExpanding(False)
        self.info_tabs.setUsesScrollButtons(True)
        self.info_tabs.setElideMode(Qt.ElideRight)
        self.info_tabs.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.info_tabs.currentChanged.connect(self._on_info_tab_changed)
        info_lay.addWidget(self.info_tabs, 1)

        self.add_info_page_btn = QToolButton(self.info_bar)
        self.add_info_page_btn.setIcon(lt_icon('plus'))
        self.add_info_page_btn.setToolTip('Add a new Info Menu content page')
        self.add_info_page_btn.setAutoRaise(True)
        self.add_info_page_btn.clicked.connect(self.add_info_page_requested.emit)
        info_lay.addWidget(self.add_info_page_btn)

        self._preview_page_lbl = QLabel('Preview:', self.info_bar)
        info_lay.addWidget(self._preview_page_lbl)
        self.preview_page_combo = ComboBox(self.info_bar)
        self.preview_page_combo.setMaximumWidth(128)
        self.preview_page_combo.setToolTip('Choose which Info Menu page renders inside page_content while editing the Frame')
        self.preview_page_combo.activated.connect(self._on_preview_page_changed)
        info_lay.addWidget(self.preview_page_combo)

        self.growths_toggle = QCheckBox('Growths', self.info_bar)
        self.growths_toggle.setToolTip('Preview Growth Rates mode (same as toggling Growths in-game)')
        self.growths_toggle.toggled.connect(self._on_growths_toggled)
        info_lay.addWidget(self.growths_toggle)
        self.info_bar.hide()
        lay.addWidget(self.info_bar)

        # Non-intrusive slot diagnostic warning banner (only shown when critical engine slots are hidden)
        self.warning_bar = QFrame(panel)
        self.warning_bar.setFrameShape(QFrame.StyledPanel)
        warn_lay = QHBoxLayout(self.warning_bar)
        warn_lay.setContentsMargins(6, 4, 6, 4)
        warn_lay.setSpacing(6)
        warn_ico = QLabel(self.warning_bar)
        warn_ico.setPixmap(self.style().standardIcon(QStyle.SP_MessageBoxWarning).pixmap(16, 16))
        warn_lay.addWidget(warn_ico)
        self.warning_label = QLabel('', self.warning_bar)
        self.warning_label.setWordWrap(True)
        warn_lay.addWidget(self.warning_label, 1)
        self.warning_fix_btn = QPushButton('Unhide Slot(s)', self.warning_bar)
        self.warning_fix_btn.clicked.connect(self._fix_hidden_slots)
        warn_lay.addWidget(self.warning_fix_btn)
        self.warning_bar.hide()
        lay.addWidget(self.warning_bar)

        # Canvas
        self.canvas = UICanvasView(self._db, self._res, panel)
        self.canvas.element_selected.connect(self._on_canvas_selected)
        self.canvas.geometry_changed.connect(self._on_canvas_geometry_changed)
        self.canvas.edit_committed.connect(self._on_canvas_committed)
        self.canvas.delete_requested.connect(self._delete_element)
        self.canvas.cursor_moved.connect(self._on_cursor_moved)
        self.canvas.zoom_changed.connect(self._on_canvas_zoom_changed)
        self.canvas.context_menu_requested.connect(self._on_canvas_context_menu)
        self.canvas.element_double_clicked.connect(self._on_canvas_double_clicked)
        self.canvas.copy_requested.connect(self._copy_selected_element)
        self.canvas.paste_requested.connect(self._paste_element)
        self.canvas.duplicate_requested.connect(self._duplicate_element)
        self.canvas.toggle_visible_requested.connect(self._toggle_selected_visibility)
        self.canvas.fit_requested.connect(self._fit_canvas_zoom)
        lay.addWidget(self.canvas, 1)

        # Standard status line
        self.status_label = QLabel('', panel)
        lay.addWidget(self.status_label)
        return panel

    # ------------------------------------------------------------------
    # Toolbar actions (Undo/Redo/Export)
    # ------------------------------------------------------------------
    def _do_undo(self) -> None:
        HISTORY.undo()
        if hasattr(self.window, 'reset'):
            self.window.reset()

    def _do_redo(self) -> None:
        HISTORY.redo()
        if hasattr(self.window, 'reset'):
            self.window.reset()

    def export_preview_as_png(self, path: Optional[str] = None) -> bool:
        if self.current is None or self.canvas._rendered_pixmap.isNull():
            return False
        if not path:
            default_name = f'{self.current.nid}.png'
            path, _ = QFileDialog.getSaveFileName(self, 'Export UI Preview as PNG', default_name, 'PNG Files (*.png)')
            if not path:
                return False
        return bool(self.canvas._rendered_pixmap.save(path, 'PNG'))

    # ------------------------------------------------------------------
    # Helpers for Inspector & Canvas coordination
    # ------------------------------------------------------------------
    def _get_current_layout_rects(self) -> Optional[Tuple[Tuple[int, int, int, int], Tuple[int, int, int, int]]]:
        res = self.canvas.last_result
        if res is None or self.current is None:
            return None
        layout = res.layout
        if self.selected_nid:
            obj_rect = layout.rect_in_viewport(self.selected_nid)
            if obj_rect is None:
                return None
            parent_rect = self.canvas._parent_viewport_rect(self.selected_nid, layout)
            return obj_rect, parent_rect
        return layout.screen_rect, layout.bounds_rect

    def _update_preview_drawer_relevance(self) -> None:
        target = self.current.target if self.current is not None else 'custom'
        show_tile = target in ('tile_info', 'custom')
        show_obj = target in ('obj_info', 'objective_menu', 'custom')
        for w in (self._terrain_lbl, self.sample_terrain, self.sample_tile_hp_cb, self.sample_tile_hp):
            w.setVisible(show_tile)
        for w in (self._obj_lbl, self.sample_obj):
            w.setVisible(show_obj)

    def _find_preview_shell(self) -> Optional[UIScreenPrefab]:
        if self.current is None or self.current.target != 'info_menu_page':
            return None
        if not self.shell_preview_act.isChecked():
            return None
        for scr in self._db.ui_screens:
            if scr.target in ('info_menu', 'info_menu_shell') and scr.enabled:
                return scr
        for scr in self._db.ui_screens:
            if scr.target in ('info_menu', 'info_menu_shell'):
                return scr
        return None

    def _find_any_info_shell(self) -> Optional[UIScreenPrefab]:
        for scr in self._db.ui_screens:
            if scr.target in ('info_menu', 'info_menu_shell') and scr.enabled:
                return scr
        for scr in self._db.ui_screens:
            if scr.target in ('info_menu', 'info_menu_shell'):
                return scr
        return None

    def _sorted_info_pages(self) -> List[UIScreenPrefab]:
        pages = [
            (scr.page_order, idx, scr)
            for idx, scr in enumerate(self._db.ui_screens)
            if scr.target == 'info_menu_page'
        ]
        pages.sort(key=lambda item: (item[0], item[1]))
        return [scr for _o, _i, scr in pages]

    def _resolve_preview_page(self) -> Optional[UIScreenPrefab]:
        if self.current is None or self.current.target not in ('info_menu', 'info_menu_shell'):
            return None
        pages = self._sorted_info_pages()
        if not pages:
            return None
        if self._selected_preview_page_nid == '__none__':
            return None
        if self._selected_preview_page_nid:
            for p in pages:
                if p.nid == self._selected_preview_page_nid:
                    return p
        for p in pages:
            if p.enabled:
                return p
        return pages[0]

    def _rebuild_info_bar(self) -> None:
        is_info = (
            self.current is not None
            and self.current.target in ('info_menu', 'info_menu_shell', 'info_menu_page')
        )
        self.info_bar.setVisible(is_info)
        if not is_info:
            return

        self._loading_toolbar = True
        try:
            self.info_tabs.blockSignals(True)
            try:
                while self.info_tabs.count() > 0:
                    self.info_tabs.removeTab(0)
                self._info_tab_nids.clear()

                shell = self._find_any_info_shell()
                pages = self._sorted_info_pages()
                active_idx = -1

                if shell is not None:
                    tab_i = self.info_tabs.addTab('Frame')
                    self.info_tabs.setTabData(tab_i, shell.nid)
                    self.info_tabs.setTabToolTip(tab_i, f'Edit outer Info Menu frame ({shell.nid})')
                    self._info_tab_nids.append(shell.nid)
                    if self.current is shell:
                        active_idx = tab_i

                for idx, page in enumerate(pages, start=1):
                    raw_title = (page.name or page.page_id or page.nid).strip()
                    if len(raw_title) > 16:
                        raw_title = raw_title[:15] + '…'
                    label = f'{idx}. {raw_title}'
                    if not page.enabled:
                        label += ' (off)'
                    tab_i = self.info_tabs.addTab(label)
                    self.info_tabs.setTabData(tab_i, page.nid)
                    self.info_tabs.setTabToolTip(tab_i, f'Edit Info Menu page "{page.nid}" (order {page.page_order})')
                    self._info_tab_nids.append(page.nid)
                    if self.current is page:
                        active_idx = tab_i

                if active_idx >= 0:
                    self.info_tabs.setCurrentIndex(active_idx)
            finally:
                self.info_tabs.blockSignals(False)

            is_shell = self.current is not None and self.current.target in ('info_menu', 'info_menu_shell')
            show_preview_picker = is_shell and len(pages) > 0
            self._preview_page_lbl.setVisible(show_preview_picker)
            self.preview_page_combo.setVisible(show_preview_picker)
            if show_preview_picker:
                self.preview_page_combo.clear()
                self.preview_page_combo.addItem('(Empty Slot)', '__none__')
                for idx, page in enumerate(pages, start=1):
                    title = (page.name or page.page_id or page.nid).strip()
                    self.preview_page_combo.addItem(f'{idx}. {title}', page.nid)
                active_prev = self._resolve_preview_page()
                target_data = active_prev.nid if active_prev is not None else '__none__'
                ci = self.preview_page_combo.findData(target_data)
                if ci >= 0:
                    self.preview_page_combo.setCurrentIndex(ci)
        finally:
            self._loading_toolbar = False

    def _on_info_tab_changed(self, index: int) -> None:
        if self._loading_toolbar or index < 0:
            return
        nid = self.info_tabs.tabData(index)
        if nid:
            self._request_select_screen(str(nid))

    def _request_select_screen(self, nid: str) -> None:
        if self.current is not None and self.current.nid == nid:
            self._rebuild_info_bar()
            return
        self.select_screen_requested.emit(nid)

    def _on_preview_page_changed(self) -> None:
        if self._loading_toolbar:
            return
        self._selected_preview_page_nid = self.preview_page_combo.currentData()
        self.canvas.set_preview_page(self._resolve_preview_page())
        self.canvas.set_context(self._make_context())
        self._update_status_and_error()

    def _on_growths_toggled(self, _checked: bool) -> None:
        if self._loading_toolbar:
            return
        self._rebuild_mock_context()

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
        page_id = 'personal_data'
        page_title = 'Personal Data'
        page_index = 0
        page_count = 4
        if self.current is not None and self.current.target in ('info_menu', 'info_menu_shell', 'info_menu_page'):
            all_pages = self._sorted_info_pages()
            enabled_pages = [p for p in all_pages if p.enabled] or all_pages
            active_page = self.current if self.current.target == 'info_menu_page' else self._resolve_preview_page()
            if enabled_pages:
                page_count = len(enabled_pages)
            if active_page is not None:
                page_id = active_page.page_id or 'personal_data'
                page_title = active_page.name or active_page.nid
                if active_page in enabled_pages:
                    page_index = enabled_pages.index(active_page)
                elif active_page in all_pages:
                    page_index = all_pages.index(active_page)
        return ui_assets.build_mock_context(
            db=self._db,
            unit_nid=self.sample_unit.currentText() or None,
            terrain_nid=self.sample_terrain.currentText() or None,
            terrain_hp=tile_hp,
            objective_text=self.sample_obj.text(),
            hp_ratio=self.sample_hp.value() / 100.0,
            growth_flag=bool(self.growths_toggle.isChecked()),
            page_id=page_id,
            page_title=page_title,
            page_index=page_index,
            page_count=page_count,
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
        self._update_preview_drawer_relevance()
        self._rebuild_info_bar()
        self._rebuild_hierarchy_tree()
        self.canvas.context = self._make_context()
        self.canvas.set_preview_shell(self._find_preview_shell())
        self.canvas.set_preview_page(self._resolve_preview_page())
        self.canvas.set_screen(self.current, self.selected_nid)
        if not same_screen and self.zoom_combo.currentData() == 'fit':
            self.canvas.fit_to_view()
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
            root_item = QTreeWidgetItem([f'{self.current.nid}', ''])
            root_item.setIcon(0, element_type_icon('screen'))
            root_item.setData(0, Qt.UserRole, None)
            root_item.setData(1, Qt.UserRole, True)
            root_item.setToolTip(0, f'Screen Root ({self.current.target})')
            self.hierarchy_tree.addTopLevelItem(root_item)

            target_item: Optional[QTreeWidgetItem] = root_item if self.selected_nid is None else None

            def add_children(parent_item: QTreeWidgetItem, elems: List[UIElementPrefab]) -> None:
                nonlocal target_item
                for elem in elems:
                    type_label = ELEMENT_LABELS.get(elem.element_type, elem.element_type)
                    item = QTreeWidgetItem([elem.nid, ''])
                    item.setIcon(0, element_type_icon(elem.element_type))
                    item.setToolTip(0, f'{elem.nid} ({type_label})')
                    item.setData(0, Qt.UserRole, elem.nid)
                    item.setData(1, Qt.UserRole, elem.element_type in CONTAINER_TYPES)
                    item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsDragEnabled | Qt.ItemIsDropEnabled)
                    item.setCheckState(1, Qt.Checked if elem.visible else Qt.Unchecked)
                    item.setToolTip(1, 'Active in game (unchecking hides this layer in-game too)')
                    parent_item.addChild(item)
                    if elem.nid == self.selected_nid:
                        target_item = item
                    add_children(item, elem.children)

            add_children(root_item, self.current.elements)
            self.hierarchy_tree.expandAll()
            self._apply_layer_filter(self.layer_filter.text())
            if target_item is not None:
                self.hierarchy_tree.setCurrentItem(target_item)
        finally:
            self._loading_tree = False

    def _apply_layer_filter(self, query: str) -> None:
        needle = (query or '').strip().lower()
        root_item = self.hierarchy_tree.topLevelItem(0)
        if root_item is None:
            return

        def _filter_node(item: QTreeWidgetItem) -> bool:
            any_child_vis = False
            for i in range(item.childCount()):
                if _filter_node(item.child(i)):
                    any_child_vis = True
            nid = str(item.data(0, Qt.UserRole) or '')
            tip = (item.toolTip(0) or '').lower()
            matches = (not needle) or (needle in nid.lower()) or (needle in tip)
            vis = matches or any_child_vis or (nid == '')
            item.setHidden(not vis)
            return matches or any_child_vis

        _filter_node(root_item)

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
            self.status_label.setText('Space + Drag: Pan  |  Ctrl + Scroll: Zoom  |  Right-click canvas for options')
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
        self.status_label.setText('  |  '.join(parts))
        if self.selected_nid is not None:
            self.inspector.set_error(self._error_for_nid(self.selected_nid))
        self._update_slot_warning()

    def _collect_hidden_slots(self, screen: UIScreenPrefab) -> Tuple[List[str], List[UIElementPrefab]]:
        """Find any SlotElement hidden directly or via a hidden ancestor container."""
        slot_names: List[str] = []
        nodes_to_unhide: List[UIElementPrefab] = []
        seen_ids = set()

        def _walk(elems: List[UIElementPrefab], hidden_ancestors: List[UIElementPrefab]) -> None:
            for elem in elems:
                next_hidden = hidden_ancestors if elem.visible else hidden_ancestors + [elem]
                if elem.element_type == 'slot' and next_hidden:
                    slot_names.append(getattr(elem, 'slot_name', '') or elem.nid)
                    for node in next_hidden:
                        if id(node) not in seen_ids:
                            seen_ids.add(id(node))
                            nodes_to_unhide.append(node)
                if elem.children:
                    _walk(elem.children, next_hidden)

        _walk(screen.elements, [])
        return slot_names, nodes_to_unhide

    def _find_active_info_shell(self) -> Optional[UIScreenPrefab]:
        for scr in self._db.ui_screens:
            if scr.target in ('info_menu', 'info_menu_shell') and scr.enabled:
                return scr
        return None

    def _update_slot_warning(self) -> None:
        if self.current is None:
            self.warning_bar.hide()
            return

        hidden_names, _ = self._collect_hidden_slots(self.current)
        if hidden_names:
            joined = ', '.join(f"'{n}'" for n in hidden_names[:4])
            if len(hidden_names) > 4:
                joined += f' (+{len(hidden_names) - 4})'
            self.warning_label.setText(
                f'Hidden engine slot(s): {joined} — this content will NOT render in-game. '
                f'Use the toolbar Slot Preview button to hide cyan boxes only.'
            )
            self.warning_fix_btn.setText('Unhide Slot(s)')
            self.warning_bar.show()
            return

        if self.current.target == 'info_menu_page':
            shell = self._find_active_info_shell()
            if shell is not None:
                sh_names, _ = self._collect_hidden_slots(shell)
                if 'page_content' in sh_names:
                    self.warning_label.setText(
                        f"'{shell.nid}' has slot 'page_content' hidden (Active unchecked) — "
                        f"this Info Menu page will NOT render in-game!"
                    )
                    self.warning_fix_btn.setText('Unhide in Shell')
                    self.warning_bar.show()
                    return

        self.warning_bar.hide()

    def _fix_hidden_slots(self) -> None:
        if self.current is None:
            return
        hidden_names, nodes = self._collect_hidden_slots(self.current)
        if nodes:
            for node in nodes:
                node.visible = True
            self._commit('Unhide engine slots')
            self.set_current(self.current)
            return

        if self.current.target == 'info_menu_page':
            shell = self._find_active_info_shell()
            if shell is not None:
                _, sh_nodes = self._collect_hidden_slots(shell)
                if sh_nodes:
                    with HISTORY.change_set(f'Unhide slots in {shell.nid}', origin=self.window), \
                            HISTORY.modifying([(shell, self._db.ui_screens)]):
                        for node in sh_nodes:
                            node.visible = True
                    self.set_current(self.current)

    def _commit(self, label: str) -> None:
        HISTORY.commit(label, origin=self.window)

    # ------------------------------------------------------------------
    # Element mutations
    # ------------------------------------------------------------------
    def _add_element(self, elem_type: str, pos: Optional[Tuple[int, int]] = None) -> None:
        if self.current is None:
            return
        new_nid = self.current.next_element_nid(elem_type)
        elem = create_element(elem_type, new_nid)
        if pos is not None:
            elem.h_align = 'left'
            elem.v_align = 'top'
            elem.x = int(pos[0])
            elem.y = int(pos[1])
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

    def _unique_clone(self, source: UIElementPrefab) -> UIElementPrefab:
        clone = source.clone()
        taken = set(self.current.all_element_nids()) if self.current else set()
        for node in clone.iter_elements():
            base = node.nid or node.element_type
            cand = base
            suffix = 2
            while cand in taken:
                cand = f'{base}_{suffix}'
                suffix += 1
            node.nid = cand
            taken.add(cand)
        return clone

    def _duplicate_element(self) -> None:
        if self.current is None or not self.selected_nid:
            return
        info = self.current.find_parent_and_index(self.selected_nid)
        if info is None:
            return
        _, container, idx = info
        clone = self._unique_clone(container[idx])
        clone.x += 4
        clone.y += 4
        container.insert(idx + 1, clone)
        self.selected_nid = clone.nid
        self._commit(f'Duplicate {clone.nid}')
        self.set_current(self.current)

    def _copy_selected_element(self) -> None:
        if self.current is None or not self.selected_nid:
            return
        elem = self.current.find_element(self.selected_nid)
        if elem is not None:
            self._clipboard_elem = elem.clone()

    def _paste_element(self) -> None:
        if self.current is None or self._clipboard_elem is None:
            return
        clone = self._unique_clone(self._clipboard_elem)
        clone.x += 4
        clone.y += 4
        parent_elem = self.current.find_element(self.selected_nid) if self.selected_nid else None
        if parent_elem is not None and parent_elem.element_type in CONTAINER_TYPES:
            parent_elem.children.append(clone)
        elif parent_elem is not None:
            info = self.current.find_parent_and_index(parent_elem.nid)
            if info is not None:
                info[1].insert(info[2] + 1, clone)
            else:
                self.current.elements.append(clone)
        else:
            self.current.elements.append(clone)
        self.selected_nid = clone.nid
        self._commit(f'Paste {clone.nid}')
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

    def _move_to_edge(self, to_front: bool) -> None:
        if self.current is None or not self.selected_nid:
            return
        info = self.current.find_parent_and_index(self.selected_nid)
        if info is None:
            return
        _, container, idx = info
        elem = container.pop(idx)
        if to_front:
            container.append(elem)
        else:
            container.insert(0, elem)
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
        if new_parent.element_type not in CONTAINER_TYPES:
            return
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

    def _wrap_in_group(self) -> None:
        if self.current is None or not self.selected_nid:
            return
        info = self.current.find_parent_and_index(self.selected_nid)
        if info is None:
            return
        _, container, idx = info
        elem = container[idx]
        grp_nid = self.current.next_element_nid('group')
        grp = create_element('group', grp_nid)
        grp.h_align = elem.h_align
        grp.v_align = elem.v_align
        grp.x = elem.x
        grp.y = elem.y
        grp.width = elem.width
        grp.height = elem.height
        elem.h_align = 'left'
        elem.v_align = 'top'
        elem.x = 0
        elem.y = 0
        container[idx] = grp
        grp.children.append(elem)
        self.selected_nid = grp.nid
        self._commit(f'Wrap {elem.nid} in {grp.nid}')
        self.set_current(self.current)

    def _reparent_element(self, dragged_nid: str, new_parent_nid: Optional[str], insert_idx: int) -> None:
        if self.current is None or dragged_nid == new_parent_nid:
            return
        drag_info = self.current.find_parent_and_index(dragged_nid)
        if drag_info is None:
            return
        _old_parent, old_list, old_idx = drag_info
        elem = old_list[old_idx]

        if new_parent_nid is not None:
            for desc in elem.iter_elements():
                if desc.nid == new_parent_nid:
                    return
            new_parent = self.current.find_element(new_parent_nid)
            if new_parent is None or new_parent.element_type not in CONTAINER_TYPES:
                return
            dest_list = new_parent.children
        else:
            dest_list = self.current.elements

        if dest_list is old_list and old_idx < insert_idx:
            insert_idx -= 1
        if dest_list is old_list and old_idx == insert_idx:
            return

        old_list.pop(old_idx)
        clamped_idx = max(0, min(insert_idx, len(dest_list)))
        dest_list.insert(clamped_idx, elem)
        self.selected_nid = elem.nid
        self._commit(f'Move layer {elem.nid}')
        self.set_current(self.current)

    def _toggle_selected_visibility(self) -> None:
        if self.current is None or not self.selected_nid:
            return
        elem = self.current.find_element(self.selected_nid)
        if elem is None:
            return
        elem.visible = not elem.visible
        self._commit(f'Toggle {elem.nid}')
        self.set_current(self.current)

    def _rename_selected_dialog(self) -> None:
        if self.current is None or not self.selected_nid:
            return
        elem = self.current.find_element(self.selected_nid)
        if elem is None:
            return
        new_nid, ok = QInputDialog.getText(self, 'Rename Layer', 'Layer ID:', text=elem.nid)
        if not ok:
            return
        new_nid = new_nid.strip()
        if not new_nid or new_nid == elem.nid or self.current.find_element(new_nid) is not None:
            return
        old_nid = elem.nid
        elem.nid = new_nid
        self.selected_nid = new_nid
        self._commit(f'Rename element {old_nid}')
        self.set_current(self.current)

    def _align_selected(self, action: str) -> None:
        if self.current is None:
            return
        rects = self._get_current_layout_rects()
        if rects is None:
            return
        (ox, oy, ow, oh), (px, py, pw, ph) = rects
        obj = self.current.find_element(self.selected_nid) if self.selected_nid else self.current
        if obj is None:
            return

        if action == 'left':
            target_x = px
        elif action == 'hcenter':
            target_x = px + (pw - ow) // 2
        elif action == 'right':
            target_x = px + pw - ow
        else:
            target_x = ox

        if action == 'top':
            target_y = py
        elif action == 'vcenter':
            target_y = py + (ph - oh) // 2
        elif action == 'bottom':
            target_y = py + ph - oh
        else:
            target_y = oy

        dx = target_x - ox
        dy = target_y - oy
        if dx == 0 and dy == 0:
            return

        if dx != 0:
            obj.x += dx
            if obj.h_align == 'stretch':
                obj.margin_right -= dx
        if dy != 0:
            obj.y += dy
            if obj.v_align == 'stretch':
                obj.margin_bottom -= dy

        self._commit(f'Align {obj.nid}')
        self.canvas.refresh_preview()
        self.inspector.refresh_geometry()
        self._update_status_and_error()

    # ------------------------------------------------------------------
    # Context menus (Tree + Canvas)
    # ------------------------------------------------------------------
    def _on_tree_context_menu(self, point: QPoint) -> None:
        if self.current is None:
            return
        item = self.hierarchy_tree.itemAt(point)
        if item is not None:
            self.hierarchy_tree.setCurrentItem(item)
        menu = QMenu(self)
        add_sub = menu.addMenu(lt_icon('plus'), 'Add Element')
        self._populate_add_menu(add_sub)
        if self.selected_nid:
            elem = self.current.find_element(self.selected_nid)
            menu.addSeparator()
            menu.addAction(lt_icon('edit'), 'Rename (F2)', self._rename_selected_dialog)
            menu.addAction(lt_icon('duplicate'), 'Duplicate (Ctrl+D)', self._duplicate_element)
            menu.addAction(lt_icon('clipboard'), 'Copy (Ctrl+C)', self._copy_selected_element)
            if self._clipboard_elem is not None:
                menu.addAction('Paste (Ctrl+V)', self._paste_element)
            menu.addSeparator()
            menu.addAction(lt_icon('folder'), 'Wrap in Group', self._wrap_in_group)
            menu.addAction(lt_icon('down'), 'Bring to Front', lambda: self._move_to_edge(True))
            menu.addAction(lt_icon('up'), 'Send to Back', lambda: self._move_to_edge(False))
            if elem is not None:
                menu.addAction('Hide' if elem.visible else 'Show', self._toggle_selected_visibility)
            menu.addSeparator()
            menu.addAction(lt_icon('x'), 'Delete', self._delete_element)
        elif self._clipboard_elem is not None:
            menu.addSeparator()
            menu.addAction('Paste (Ctrl+V)', self._paste_element)
        menu.exec_(self.hierarchy_tree.viewport().mapToGlobal(point))

    def _on_canvas_context_menu(self, scene_pos, global_pos: QPoint) -> None:
        if self.current is None:
            return
        menu = QMenu(self)

        hits = self.canvas.elements_at(scene_pos)
        if len(hits) > 1:
            sel_sub = menu.addMenu('Select Underlying Layer')
            for h_nid in hits:
                el = self.current.find_element(h_nid)
                icon = element_type_icon(el.element_type) if el else element_type_icon('group')
                sel_sub.addAction(icon, h_nid, lambda _c=False, n=h_nid: self._on_canvas_selected(n))
            menu.addSeparator()

        local_pos = None
        if self.canvas.last_result is not None:
            sx, sy, _, _ = self.canvas.last_result.layout.screen_rect
            local_pos = (int(round(scene_pos.x() - sx)), int(round(scene_pos.y() - sy)))

        add_sub = menu.addMenu(lt_icon('plus'), 'Add Element Here')
        self._populate_add_menu(add_sub, insert_pos=local_pos)

        if self.selected_nid:
            elem = self.current.find_element(self.selected_nid)
            menu.addSeparator()
            align_sub = menu.addMenu('Align in Parent')
            for key, label in (
                ('left', 'Align Left'),
                ('hcenter', 'Center Horizontally'),
                ('right', 'Align Right'),
                ('top', 'Align Top'),
                ('vcenter', 'Center Vertically'),
                ('bottom', 'Align Bottom'),
            ):
                align_sub.addAction(label, lambda _c=False, k=key: self._align_selected(k))
            menu.addAction(lt_icon('duplicate'), 'Duplicate (Ctrl+D)', self._duplicate_element)
            menu.addAction(lt_icon('clipboard'), 'Copy (Ctrl+C)', self._copy_selected_element)
            if self._clipboard_elem is not None:
                menu.addAction('Paste (Ctrl+V)', self._paste_element)
            menu.addAction(lt_icon('folder'), 'Wrap in Group', self._wrap_in_group)
            menu.addAction(lt_icon('down'), 'Bring to Front', lambda: self._move_to_edge(True))
            menu.addAction(lt_icon('up'), 'Send to Back', lambda: self._move_to_edge(False))
            if elem is not None:
                menu.addAction('Hide (H)' if elem.visible else 'Show (H)', self._toggle_selected_visibility)
            menu.addSeparator()
            menu.addAction(lt_icon('x'), 'Delete', self._delete_element)
        elif self._clipboard_elem is not None:
            menu.addSeparator()
            menu.addAction('Paste (Ctrl+V)', self._paste_element)

        menu.exec_(global_pos)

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
        if self._loading_tree or self.current is None or column != 1:
            return
        nid = item.data(0, Qt.UserRole)
        if not nid:
            return
        elem = self.current.find_element(nid)
        if elem is None:
            return
        new_vis = item.checkState(1) == Qt.Checked
        if elem.visible != new_vis:
            elem.visible = new_vis
            self._commit(f'Toggle {nid}')
            self.canvas.refresh_preview()
            self._update_status_and_error()
            if self.selected_nid == nid:
                self._sync_inspector()

    def _on_tree_double_clicked(self, item: QTreeWidgetItem, column: int) -> None:
        if column == 0 and item.data(0, Qt.UserRole):
            self._rename_selected_dialog()

    def _on_canvas_selected(self, nid: Optional[str]) -> None:
        self.selected_nid = nid
        self._rebuild_hierarchy_tree()
        self._sync_inspector()

    def _on_canvas_double_clicked(self, nid: str) -> None:
        if not nid or self.current is None:
            return
        self._on_canvas_selected(nid)
        self.inspector.focus_primary_editor()

    def _on_canvas_geometry_changed(self) -> None:
        self.inspector.refresh_geometry()
        self._update_status_and_error()

    def _on_canvas_committed(self, label: str) -> None:
        self._commit(label)
        self._update_status_and_error()

    def _on_cursor_moved(self, x: int, y: int) -> None:
        self._update_status_and_error((x, y))

    def _on_inspector_changed(self, label: str, commit_now: bool) -> None:
        self._rebuild_info_bar()
        self.canvas.context = self._make_context()
        self.canvas.set_preview_shell(self._find_preview_shell())
        self.canvas.set_preview_page(self._resolve_preview_page())
        self.canvas.refresh_preview()
        self._update_status_and_error()
        if commit_now:
            self._commit(label)
            self._rebuild_hierarchy_tree()
            self.screen_status_changed.emit()

    def _on_element_nid_changed(self, old_nid: str, new_nid: str) -> None:
        if self.selected_nid == old_nid:
            self.selected_nid = new_nid
        self.canvas.set_selected_nid(self.selected_nid)
        self._rebuild_hierarchy_tree()

    # ------------------------------------------------------------------
    # Toolbar handlers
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
        if self.zoom_combo.currentData() == 'fit':
            self.canvas.fit_to_view()
        self._update_status_and_error()

    def _on_small_map_toggled(self, checked: bool) -> None:
        self.canvas.simulate_small_map = bool(checked)
        self.canvas.refresh_preview()
        self._update_status_and_error()

    def _on_guides_toggled(self, checked: bool) -> None:
        self.canvas.show_guides = bool(checked)
        self.canvas.viewport().update()

    def _on_smart_snap_toggled(self, checked: bool) -> None:
        self.canvas.smart_guides = bool(checked)

    def _on_slot_boxes_toggled(self, checked: bool) -> None:
        self.canvas.show_placeholders = bool(checked)
        self.canvas.refresh_preview()

    def _on_help_overlay_toggled(self, checked: bool) -> None:
        self.canvas.show_help_overlay = bool(checked)
        self.canvas.viewport().update()

    def _on_shell_preview_toggled(self, _checked: bool) -> None:
        self.canvas.set_preview_shell(self._find_preview_shell())
        self.canvas.refresh_preview()

    def _set_grid_step(self, step: int) -> None:
        for s, act in self._grid_actions.items():
            act.setChecked(s == step)
        self.canvas.grid_step = int(step)
        self.canvas.viewport().update()

    def _on_snap_toggled(self, checked: bool) -> None:
        self.canvas.snap_to_grid = bool(checked)

    def _fit_canvas_zoom(self) -> None:
        self.canvas.fit_to_view()
        self._loading_toolbar = True
        try:
            self.zoom_combo.setCurrentIndex(0)
        finally:
            self._loading_toolbar = False

    def _on_zoom_changed(self) -> None:
        if self._loading_toolbar:
            return
        val = self.zoom_combo.currentData()
        if val == 'fit':
            self.canvas.fit_to_view()
        else:
            self.canvas.set_zoom(int(val or 2))

    def _on_canvas_zoom_changed(self, zoom: int) -> None:
        self._loading_toolbar = True
        try:
            idx = self.zoom_combo.findData(int(zoom))
            if idx >= 0:
                self.zoom_combo.setCurrentIndex(idx)
        finally:
            self._loading_toolbar = False

    def _set_bg_mode(self, mode: str) -> None:
        for k, act in self._bg_actions.items():
            act.setChecked(k == mode)
        self.canvas.bg_mode = mode
        self._bg_pano_action.setVisible(mode == 'panorama')
        if mode == 'panorama':
            self.canvas.set_bg_panorama(self.bg_pano_combo.currentText())
        else:
            self.canvas.viewport().update()

    def _on_bg_pano_changed(self, nid: str) -> None:
        self.canvas.set_bg_panorama(nid)

    def _on_preview_data_toggled(self, checked: bool) -> None:
        self.preview_drawer.setVisible(bool(checked))
