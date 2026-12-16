from __future__ import annotations

from typing import Callable, List, Optional, Tuple

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from app.data.database.database import DB, Database
from app.data.database.ui_screens import (
    BAR_DIRECTIONS,
    BOUNDS_MODES,
    CONTAINER_TYPES,
    ELEMENT_LABELS,
    FONT_MODES,
    GEM_MODES,
    GEM_TYPES,
    H_ALIGNMENTS,
    ICON_SOURCES,
    KNOWN_SLOTS,
    LAYOUT_MODES,
    MENU_DATA_TYPES,
    MENU_DECORATION_MODES,
    MENU_ORIENTATIONS,
    MENU_STYLES,
    OVERRIDEABLE_PROPS,
    PANEL_SCALE_MODES,
    PORTRAIT_DISPLAY_MODES,
    PORTRAIT_SOURCES,
    POS_UNITS,
    SCREEN_SIZE_MODES,
    SCREEN_TARGETS,
    SIZE_MODES,
    SPRITE_SCALE_MODES,
    SPRITE_SOURCES,
    TEXT_ALIGNMENTS,
    UI_ACTION_TYPES,
    V_ALIGNMENTS,
    BarElement,
    BattlePreviewElement,
    ButtonElement,
    GroupElement,
    IconElement,
    MenuElement,
    PanelElement,
    PortraitElement,
    RadialMenuElement,
    RepeaterElement,
    SlotElement,
    SpriteElement,
    TextElement,
    UIElementPrefab,
    UIResolutionOverride,
    UIScreenPrefab,
    coerce_override_value,
)
from app.data.resources.resources import RESOURCES, Resources
from app.editor.lib.components.validated_line_edit import NidLineEdit
from app.editor.ui_editor import ui_assets
from app.editor.ui_editor.sprite_picker import ColorButton, SpriteSelectorWidget
from app.extensions.custom_gui import PropertyBox
from app.utilities.typing import NID


def _spin(min_v: int, max_v: int, parent: QWidget) -> QSpinBox:
    sb = QSpinBox(parent)
    sb.setRange(min_v, max_v)
    return sb


def _pair_row(parent: QWidget, label_a: str, widget_a: QWidget, label_b: str, widget_b: QWidget) -> QWidget:
    box = QWidget(parent)
    lay = QHBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(4)
    if label_a:
        lay.addWidget(QLabel(label_a, box))
    lay.addWidget(widget_a, 1)
    if label_b:
        lay.addWidget(QLabel(label_b, box))
    lay.addWidget(widget_b, 1)
    return box


def _quad_row(
    parent: QWidget,
    a: Tuple[str, QWidget],
    b: Tuple[str, QWidget],
    c: Tuple[str, QWidget],
    d: Tuple[str, QWidget],
) -> QWidget:
    box = QWidget(parent)
    lay = QHBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(3)
    for lbl, w in (a, b, c, d):
        lay.addWidget(QLabel(lbl, box))
        lay.addWidget(w, 1)
    return box


def _opt_spin(min_v: int, max_v: int, parent: QWidget, zero_text: str = 'Auto') -> QSpinBox:
    sb = QSpinBox(parent)
    sb.setRange(min_v, max_v)
    sb.setSpecialValueText(zero_text)
    return sb


class _ResolutionOverrideDialog(QDialog):
    """Dialog for adding or editing a UIResolutionOverride breakpoint."""

    def __init__(
        self,
        screen: UIScreenPrefab,
        override: Optional[UIResolutionOverride] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle('Resolution Override')
        self.resize(360, 340)
        ov = override or UIResolutionOverride()

        root = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(4)

        self.nid_edit = QLineEdit(ov.nid, self)
        self.nid_edit.setPlaceholderText('Optional label (e.g. compact_gba)')
        form.addRow('Label', self.nid_edit)

        self.min_w = _opt_spin(0, 4096, self, 'Any')
        self.max_w = _opt_spin(0, 4096, self, 'Any')
        self.min_w.setValue(int(ov.min_width))
        self.max_w.setValue(int(ov.max_width))
        form.addRow('Width (px)', _pair_row(self, 'Min', self.min_w, 'Max', self.max_w))

        self.min_h = _opt_spin(0, 4096, self, 'Any')
        self.max_h = _opt_spin(0, 4096, self, 'Any')
        self.min_h.setValue(int(ov.min_height))
        self.max_h.setValue(int(ov.max_height))
        form.addRow('Height (px)', _pair_row(self, 'Min', self.min_h, 'Max', self.max_h))

        self.target_combo = QComboBox(self)
        self.target_combo.addItem('[Screen root]', '')
        for nid in screen.all_element_nids():
            if nid:
                self.target_combo.addItem(nid, nid)
        idx = self.target_combo.findData(ov.target_nid or '')
        if idx >= 0:
            self.target_combo.setCurrentIndex(idx)
        elif ov.target_nid:
            self.target_combo.addItem(f'{ov.target_nid} (missing)', ov.target_nid)
            self.target_combo.setCurrentIndex(self.target_combo.count() - 1)
        form.addRow('Target', self.target_combo)
        root.addLayout(form)

        self._prop_names = sorted(OVERRIDEABLE_PROPS.keys())
        self.table = QTableWidget(0, 2, self)
        self.table.setHorizontalHeaderLabels(['Property', 'Value'])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        root.addWidget(self.table, 1)

        prop_btns = QHBoxLayout()
        add_btn = QPushButton('+ Property', self)
        del_btn = QPushButton('Remove', self)
        add_btn.clicked.connect(lambda: self.add_property_row(self._next_unused_prop(), None))
        del_btn.clicked.connect(self._remove_selected_row)
        prop_btns.addWidget(add_btn)
        prop_btns.addWidget(del_btn)
        prop_btns.addStretch(1)
        root.addLayout(prop_btns)

        if ov.overrides:
            for k, v in ov.overrides.items():
                if k in OVERRIDEABLE_PROPS:
                    self.add_property_row(k, v)
        else:
            self.add_property_row('width', 240)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        root.addWidget(btns)

    def _next_unused_prop(self) -> str:
        used = set()
        for r in range(self.table.rowCount()):
            cb = self.table.cellWidget(r, 0)
            if isinstance(cb, QComboBox):
                used.add(cb.currentText())
        for name in self._prop_names:
            if name not in used:
                return name
        return self._prop_names[0]

    def _make_value_widget(self, prop: str, value) -> QWidget:
        kind, choices = OVERRIDEABLE_PROPS[prop]
        if kind == 'int':
            sb = QSpinBox(self.table)
            sb.setRange(-4096, 4096)
            sb.setValue(int(round(float(value))) if value is not None else 0)
            return sb
        if kind == 'float':
            dsb = QDoubleSpinBox(self.table)
            dsb.setRange(0.0, 1.0)
            dsb.setSingleStep(0.05)
            dsb.setDecimals(2)
            dsb.setValue(float(value) if value is not None else 1.0)
            return dsb
        if kind == 'bool':
            cb = QCheckBox(self.table)
            cb.setChecked(coerce_override_value(prop, value) if value is not None else True)
            return cb
        if kind == 'choice':
            combo = QComboBox(self.table)
            combo.addItems(choices)
            if value is not None and str(value) in choices:
                combo.setCurrentText(str(value))
            return combo
        return QLineEdit('' if value is None else str(value), self.table)

    def add_property_row(self, prop: str, value) -> int:
        row = self.table.rowCount()
        self.table.insertRow(row)
        p_combo = QComboBox(self.table)
        p_combo.addItems(self._prop_names)
        if prop in self._prop_names:
            p_combo.setCurrentText(prop)
        p_combo.currentTextChanged.connect(lambda new_p, cb=p_combo: self._on_prop_changed(cb, new_p))
        self.table.setCellWidget(row, 0, p_combo)
        self.table.setCellWidget(row, 1, self._make_value_widget(p_combo.currentText(), value))
        return row

    def _on_prop_changed(self, combo: QComboBox, new_prop: str) -> None:
        for r in range(self.table.rowCount()):
            if self.table.cellWidget(r, 0) is combo:
                self.table.setCellWidget(r, 1, self._make_value_widget(new_prop, None))
                break

    def _remove_selected_row(self) -> None:
        row = self.table.currentRow()
        if row >= 0:
            self.table.removeRow(row)

    def to_override(self) -> UIResolutionOverride:
        props = {}
        for r in range(self.table.rowCount()):
            p_cb = self.table.cellWidget(r, 0)
            val_w = self.table.cellWidget(r, 1)
            if not isinstance(p_cb, QComboBox) or val_w is None:
                continue
            prop = p_cb.currentText()
            raw = None
            if isinstance(val_w, QSpinBox):
                raw = val_w.value()
            elif isinstance(val_w, QDoubleSpinBox):
                raw = val_w.value()
            elif isinstance(val_w, QCheckBox):
                raw = val_w.isChecked()
            elif isinstance(val_w, QComboBox):
                raw = val_w.currentText()
            elif isinstance(val_w, QLineEdit):
                raw = val_w.text()
            props[prop] = coerce_override_value(prop, raw)
        return UIResolutionOverride(
            nid=self.nid_edit.text().strip(),
            min_width=int(self.min_w.value()),
            max_width=int(self.max_w.value()),
            min_height=int(self.min_h.value()),
            max_height=int(self.max_h.value()),
            target_nid=self.target_combo.currentData() or '',
            overrides=props,
        )


class UIInspector(QScrollArea):
    """Context-sensitive inspector editing either a UIScreenPrefab or a selected UIElementPrefab.

    All signal handlers guard against ``self._loading`` so displaying a record never mutates it.
    """

    changed = pyqtSignal(str, bool)  # (history_label, commit_now)
    element_nid_changed = pyqtSignal(str, str)  # (old_nid, new_nid)

    def __init__(
        self,
        db: Database = DB,
        resources: Resources = RESOURCES,
        attempt_change_nid: Optional[Callable[[NID, NID], bool]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._db = db
        self._res = resources
        self._attempt_change_nid = attempt_change_nid
        self._loading = False
        self._screen: Optional[UIScreenPrefab] = None
        self._elem: Optional[UIElementPrefab] = None

        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setMinimumWidth(260)

        self._stack = QStackedWidget(self)
        self.setWidget(self._stack)

        self._empty_page = QLabel('No UI screen selected.', self._stack)
        self._empty_page.setAlignment(Qt.AlignCenter)
        self._stack.addWidget(self._empty_page)

        self._screen_page = self._build_screen_page()
        self._stack.addWidget(self._screen_page)

        self._elem_page = self._build_element_page()
        self._stack.addWidget(self._elem_page)

    # ------------------------------------------------------------------
    # Builders
    # ------------------------------------------------------------------
    def _build_screen_page(self) -> QWidget:
        page = QWidget(self._stack)
        root = QVBoxLayout(page)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(8)

        general = QGroupBox('Screen', page)
        gf = QFormLayout(general)
        gf.setSpacing(4)

        self.screen_nid_box = PropertyBox('Unique ID', NidLineEdit, general)
        self.screen_nid_box.edit.editingFinished.connect(self.nid_done_editing)
        gf.addRow(self.screen_nid_box)

        self.scr_name = QLineEdit(general)
        self.scr_name.textEdited.connect(lambda v: self._set_scr('name', v, 'Edit screen name', False))
        self.scr_name.editingFinished.connect(lambda: self._commit_if_active('Edit screen name'))
        gf.addRow('Name', self.scr_name)

        self.scr_target = QComboBox(general)
        self.scr_target.addItems(SCREEN_TARGETS)
        self.scr_target.activated[str].connect(lambda v: self._set_scr_and_refresh_enabled('target', v, 'Change screen target'))
        gf.addRow('Target', self.scr_target)

        self.scr_enabled = QCheckBox('Enabled (overrides built-in when target != custom)', general)
        self.scr_enabled.clicked.connect(lambda v: self._set_scr('enabled', bool(v), 'Toggle screen enabled', True))
        gf.addRow(self.scr_enabled)

        self.scr_condition = QLineEdit(general)
        self.scr_condition.setPlaceholderText('Optional Python condition')
        self.scr_condition.textEdited.connect(lambda v: self._set_scr('condition', v, 'Edit screen condition', False))
        self.scr_condition.editingFinished.connect(lambda: self._commit_if_active('Edit screen condition'))
        gf.addRow('Condition', self.scr_condition)

        self.scr_desc = QLineEdit(general)
        self.scr_desc.textEdited.connect(lambda v: self._set_scr('desc', v, 'Edit screen description', False))
        self.scr_desc.editingFinished.connect(lambda: self._commit_if_active('Edit screen description'))
        gf.addRow('Notes', self.scr_desc)
        root.addWidget(general)

        self.scr_page_box = QGroupBox('Info Menu Page', page)
        pf = QFormLayout(self.scr_page_box)
        pf.setSpacing(4)
        self.scr_page_id = QLineEdit(self.scr_page_box)
        self.scr_page_id.setPlaceholderText('Defaults to screen ID')
        self.scr_page_id.textEdited.connect(lambda v: self._set_scr('page_id', v.strip(), 'Edit page ID', False))
        self.scr_page_id.editingFinished.connect(lambda: self._commit_if_active('Edit page ID'))
        pf.addRow('Page ID', self.scr_page_id)

        self.scr_page_order = _spin(-100, 1000, self.scr_page_box)
        self.scr_page_order.valueChanged.connect(lambda v: self._set_scr('page_order', int(v), 'Edit page order', False))
        self.scr_page_order.editingFinished.connect(lambda: self._commit_if_active('Edit page order'))
        pf.addRow('Order', self.scr_page_order)

        self.scr_page_logo = SpriteSelectorWidget(self._res, self.scr_page_box)
        self.scr_page_logo.value_changed.connect(lambda v, c: self._set_scr('page_logo', v or None, 'Edit page logo', c))
        pf.addRow('Logo Sprite', self.scr_page_logo)
        root.addWidget(self.scr_page_box)

        self.scr_interactive_box = QGroupBox('Interactive (custom_ui)', page)
        iaf = QFormLayout(self.scr_interactive_box)
        iaf.setSpacing(4)
        self.scr_transparent = QCheckBox('Transparent (draw state underneath)', self.scr_interactive_box)
        self.scr_transparent.clicked.connect(lambda v: self._set_scr('transparent', bool(v), 'Toggle transparent', True))
        iaf.addRow(self.scr_transparent)
        self.scr_allow_back = QCheckBox('Allow Back key to close', self.scr_interactive_box)
        self.scr_allow_back.clicked.connect(lambda v: self._set_scr('allow_back', bool(v), 'Toggle allow back', True))
        iaf.addRow(self.scr_allow_back)
        root.addWidget(self.scr_interactive_box)

        layout_box = QGroupBox('Responsive Layout', page)
        lf = QFormLayout(layout_box)
        lf.setSpacing(4)

        self.scr_bounds = QComboBox(layout_box)
        self.scr_bounds.addItems(BOUNDS_MODES)
        self.scr_bounds.activated[str].connect(lambda v: self._set_scr('bounds_mode', v, 'Change bounds mode', True))
        lf.addRow('Bounds', self.scr_bounds)

        self.scr_h_align = QComboBox(layout_box)
        self.scr_h_align.addItems(H_ALIGNMENTS)
        self.scr_h_align.activated[str].connect(lambda v: self._set_scr_and_refresh_enabled('h_align', v, 'Change screen alignment'))
        self.scr_v_align = QComboBox(layout_box)
        self.scr_v_align.addItems(V_ALIGNMENTS)
        self.scr_v_align.activated[str].connect(lambda v: self._set_scr_and_refresh_enabled('v_align', v, 'Change screen alignment'))
        lf.addRow('Align', _pair_row(layout_box, 'H', self.scr_h_align, 'V', self.scr_v_align))

        self.scr_x = _spin(-2048, 2048, layout_box)
        self.scr_y = _spin(-2048, 2048, layout_box)
        self.scr_x.valueChanged.connect(lambda v: self._set_scr('x', int(v), 'Move screen', False))
        self.scr_y.valueChanged.connect(lambda v: self._set_scr('y', int(v), 'Move screen', False))
        self.scr_x.editingFinished.connect(lambda: self._commit_if_active('Move screen'))
        self.scr_y.editingFinished.connect(lambda: self._commit_if_active('Move screen'))
        lf.addRow('Offset', _pair_row(layout_box, 'X', self.scr_x, 'Y', self.scr_y))

        self.scr_w = _spin(1, 4096, layout_box)
        self.scr_w_mode = QComboBox(layout_box)
        self.scr_w_mode.addItems(SCREEN_SIZE_MODES)
        self.scr_w.valueChanged.connect(lambda v: self._set_scr('width', int(v), 'Resize screen', False))
        self.scr_w.editingFinished.connect(lambda: self._commit_if_active('Resize screen'))
        self.scr_w_mode.activated[str].connect(lambda v: self._set_scr_and_refresh_enabled('width_mode', v, 'Change screen width mode'))
        lf.addRow('Width', _pair_row(layout_box, '', self.scr_w, '', self.scr_w_mode))

        self.scr_h = _spin(1, 4096, layout_box)
        self.scr_h_mode = QComboBox(layout_box)
        self.scr_h_mode.addItems(SCREEN_SIZE_MODES)
        self.scr_h.valueChanged.connect(lambda v: self._set_scr('height', int(v), 'Resize screen', False))
        self.scr_h.editingFinished.connect(lambda: self._commit_if_active('Resize screen'))
        self.scr_h_mode.activated[str].connect(lambda v: self._set_scr_and_refresh_enabled('height_mode', v, 'Change screen height mode'))
        lf.addRow('Height', _pair_row(layout_box, '', self.scr_h, '', self.scr_h_mode))

        self.scr_mr = _spin(-2048, 2048, layout_box)
        self.scr_mb = _spin(-2048, 2048, layout_box)
        self.scr_mr.valueChanged.connect(lambda v: self._set_scr('margin_right', int(v), 'Edit screen margins', False))
        self.scr_mb.valueChanged.connect(lambda v: self._set_scr('margin_bottom', int(v), 'Edit screen margins', False))
        self.scr_mr.editingFinished.connect(lambda: self._commit_if_active('Edit screen margins'))
        self.scr_mb.editingFinished.connect(lambda: self._commit_if_active('Edit screen margins'))
        lf.addRow('Margins', _pair_row(layout_box, 'R', self.scr_mr, 'B', self.scr_mb))

        self.scr_px = _spin(0, 512, layout_box)
        self.scr_py = _spin(0, 512, layout_box)
        self.scr_px.valueChanged.connect(lambda v: self._set_scr('pad_x', int(v), 'Edit screen padding', False))
        self.scr_py.valueChanged.connect(lambda v: self._set_scr('pad_y', int(v), 'Edit screen padding', False))
        self.scr_px.editingFinished.connect(lambda: self._commit_if_active('Edit screen padding'))
        self.scr_py.editingFinished.connect(lambda: self._commit_if_active('Edit screen padding'))
        lf.addRow('Padding', _pair_row(layout_box, 'X', self.scr_px, 'Y', self.scr_py))

        self.scr_dw = _spin(32, 4096, layout_box)
        self.scr_dh = _spin(32, 4096, layout_box)
        self.scr_dw.valueChanged.connect(lambda v: self._set_scr('design_width', int(v), 'Edit design resolution', False))
        self.scr_dh.valueChanged.connect(lambda v: self._set_scr('design_height', int(v), 'Edit design resolution', False))
        self.scr_dw.editingFinished.connect(lambda: self._commit_if_active('Edit design resolution'))
        self.scr_dh.editingFinished.connect(lambda: self._commit_if_active('Edit design resolution'))
        lf.addRow('Design Ref', _pair_row(layout_box, 'W', self.scr_dw, 'H', self.scr_dh))
        root.addWidget(layout_box)

        scr_flow = QGroupBox('Container Flow', page)
        sff = QFormLayout(scr_flow)
        sff.setSpacing(4)
        self.scr_layout_mode = QComboBox(scr_flow)
        self.scr_layout_mode.addItems(LAYOUT_MODES)
        self.scr_layout_mode.activated[str].connect(lambda v: self._set_scr_and_refresh_enabled('layout_mode', v, 'Change screen layout mode'))
        sff.addRow('Mode', self.scr_layout_mode)

        self.scr_sp_x = _spin(-256, 256, scr_flow)
        self.scr_sp_y = _spin(-256, 256, scr_flow)
        self.scr_sp_x.valueChanged.connect(lambda v: self._set_scr('spacing_x', int(v), 'Edit spacing', False))
        self.scr_sp_y.valueChanged.connect(lambda v: self._set_scr('spacing_y', int(v), 'Edit spacing', False))
        self.scr_sp_x.editingFinished.connect(lambda: self._commit_if_active('Edit spacing'))
        self.scr_sp_y.editingFinished.connect(lambda: self._commit_if_active('Edit spacing'))
        sff.addRow('Spacing', _pair_row(scr_flow, 'X', self.scr_sp_x, 'Y', self.scr_sp_y))

        self.scr_grid_cols = _opt_spin(0, 64, scr_flow, 'Auto')
        self.scr_grid_cols.valueChanged.connect(lambda v: self._set_scr('grid_columns', int(v), 'Edit grid columns', False))
        self.scr_grid_cols.editingFinished.connect(lambda: self._commit_if_active('Edit grid columns'))
        sff.addRow('Grid Cols', self.scr_grid_cols)

        self.scr_cell_w = _opt_spin(0, 1024, scr_flow, 'Auto')
        self.scr_cell_h = _opt_spin(0, 1024, scr_flow, 'Auto')
        self.scr_cell_w.valueChanged.connect(lambda v: self._set_scr('grid_cell_w', int(v), 'Edit grid cell size', False))
        self.scr_cell_h.valueChanged.connect(lambda v: self._set_scr('grid_cell_h', int(v), 'Edit grid cell size', False))
        self.scr_cell_w.editingFinished.connect(lambda: self._commit_if_active('Edit grid cell size'))
        self.scr_cell_h.editingFinished.connect(lambda: self._commit_if_active('Edit grid cell size'))
        sff.addRow('Cell Size', _pair_row(scr_flow, 'W', self.scr_cell_w, 'H', self.scr_cell_h))
        root.addWidget(scr_flow)

        self.scr_ov_box = QGroupBox('Resolution Overrides', page)
        ov_lay = QVBoxLayout(self.scr_ov_box)
        ov_lay.setSpacing(4)
        self.scr_ov_list = QListWidget(self.scr_ov_box)
        self.scr_ov_list.setMaximumHeight(110)
        self.scr_ov_list.itemDoubleClicked.connect(lambda _item: self._edit_override())
        self.scr_ov_list.currentRowChanged.connect(lambda _r: self._update_override_buttons())
        ov_lay.addWidget(self.scr_ov_list)
        ov_btns = QHBoxLayout()
        ov_btns.setSpacing(4)
        self.ov_add_btn = QPushButton('Add', self.scr_ov_box)
        self.ov_edit_btn = QPushButton('Edit', self.scr_ov_box)
        self.ov_del_btn = QPushButton('Del', self.scr_ov_box)
        self.ov_add_btn.clicked.connect(self._add_override)
        self.ov_edit_btn.clicked.connect(self._edit_override)
        self.ov_del_btn.clicked.connect(self._delete_override)
        ov_btns.addWidget(self.ov_add_btn)
        ov_btns.addWidget(self.ov_edit_btn)
        ov_btns.addWidget(self.ov_del_btn)
        ov_lay.addLayout(ov_btns)
        root.addWidget(self.scr_ov_box)

        root.addStretch(1)
        return page

    def _build_element_page(self) -> QWidget:
        page = QWidget(self._stack)
        root = QVBoxLayout(page)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(8)

        common = QGroupBox('Element', page)
        cf = QFormLayout(common)
        cf.setSpacing(4)

        self.el_type_label = QLabel('', common)
        cf.addRow('Type', self.el_type_label)

        self.el_nid = QLineEdit(common)
        self.el_nid.editingFinished.connect(self._on_elem_nid_finished)
        cf.addRow('ID', self.el_nid)

        self.el_visible = QCheckBox('Visible', common)
        self.el_visible.clicked.connect(lambda v: self._set_el('visible', bool(v), 'Toggle visibility', True))
        cf.addRow(self.el_visible)

        self.el_opacity = QDoubleSpinBox(common)
        self.el_opacity.setRange(0.0, 1.0)
        self.el_opacity.setSingleStep(0.05)
        self.el_opacity.setDecimals(2)
        self.el_opacity.valueChanged.connect(lambda v: self._set_el('opacity', float(v), 'Edit opacity', False))
        self.el_opacity.editingFinished.connect(lambda: self._commit_if_active('Edit opacity'))
        cf.addRow('Opacity', self.el_opacity)

        self.el_condition = QLineEdit(common)
        self.el_condition.setPlaceholderText('e.g. current_hp is None')
        self.el_condition.textEdited.connect(lambda v: self._set_el('condition', v, 'Edit condition', False))
        self.el_condition.editingFinished.connect(lambda: self._commit_if_active('Edit condition'))
        cf.addRow('Condition', self.el_condition)

        self.el_help = QLineEdit(common)
        self.el_help.setPlaceholderText('Tooltip / Info text (optional)')
        self.el_help.textEdited.connect(lambda v: self._set_el('help_text', v, 'Edit help text', False))
        self.el_help.editingFinished.connect(lambda: self._commit_if_active('Edit help text'))
        cf.addRow('Help Text', self.el_help)
        root.addWidget(common)

        layout_box = QGroupBox('Layout', page)
        lf = QFormLayout(layout_box)
        lf.setSpacing(4)

        self.el_h_align = QComboBox(layout_box)
        self.el_h_align.addItems(H_ALIGNMENTS)
        self.el_h_align.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('h_align', v, 'Change alignment'))
        self.el_v_align = QComboBox(layout_box)
        self.el_v_align.addItems(V_ALIGNMENTS)
        self.el_v_align.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('v_align', v, 'Change alignment'))
        lf.addRow('Align', _pair_row(layout_box, 'H', self.el_h_align, 'V', self.el_v_align))

        self.el_pos_unit = QComboBox(layout_box)
        self.el_pos_unit.addItems(POS_UNITS)
        self.el_pos_unit.activated[str].connect(lambda v: self._set_el('pos_unit', v, 'Change position unit', True))
        lf.addRow('Pos Unit', self.el_pos_unit)

        self.el_x = _spin(-2048, 2048, layout_box)
        self.el_y = _spin(-2048, 2048, layout_box)
        self.el_x.valueChanged.connect(lambda v: self._set_el('x', int(v), 'Move element', False))
        self.el_y.valueChanged.connect(lambda v: self._set_el('y', int(v), 'Move element', False))
        self.el_x.editingFinished.connect(lambda: self._commit_if_active('Move element'))
        self.el_y.editingFinished.connect(lambda: self._commit_if_active('Move element'))
        lf.addRow('Offset', _pair_row(layout_box, 'X', self.el_x, 'Y', self.el_y))

        self.el_w = _spin(0, 4096, layout_box)
        self.el_w_mode = QComboBox(layout_box)
        self.el_w_mode.addItems(SIZE_MODES)
        self.el_w.valueChanged.connect(lambda v: self._set_el('width', int(v), 'Resize element', False))
        self.el_w.editingFinished.connect(lambda: self._commit_if_active('Resize element'))
        self.el_w_mode.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('width_mode', v, 'Change width mode'))
        lf.addRow('Width', _pair_row(layout_box, '', self.el_w, '', self.el_w_mode))

        self.el_h = _spin(0, 4096, layout_box)
        self.el_h_mode = QComboBox(layout_box)
        self.el_h_mode.addItems(SIZE_MODES)
        self.el_h.valueChanged.connect(lambda v: self._set_el('height', int(v), 'Resize element', False))
        self.el_h.editingFinished.connect(lambda: self._commit_if_active('Resize element'))
        self.el_h_mode.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('height_mode', v, 'Change height mode'))
        lf.addRow('Height', _pair_row(layout_box, '', self.el_h, '', self.el_h_mode))

        self.el_mr = _spin(-2048, 2048, layout_box)
        self.el_mb = _spin(-2048, 2048, layout_box)
        self.el_mr.valueChanged.connect(lambda v: self._set_el('margin_right', int(v), 'Edit margins', False))
        self.el_mb.valueChanged.connect(lambda v: self._set_el('margin_bottom', int(v), 'Edit margins', False))
        self.el_mr.editingFinished.connect(lambda: self._commit_if_active('Edit margins'))
        self.el_mb.editingFinished.connect(lambda: self._commit_if_active('Edit margins'))
        lf.addRow('Margins', _pair_row(layout_box, 'R', self.el_mr, 'B', self.el_mb))

        self.el_px = _spin(0, 512, layout_box)
        self.el_py = _spin(0, 512, layout_box)
        self.el_px.valueChanged.connect(lambda v: self._set_el('pad_x', int(v), 'Edit padding', False))
        self.el_py.valueChanged.connect(lambda v: self._set_el('pad_y', int(v), 'Edit padding', False))
        self.el_px.editingFinished.connect(lambda: self._commit_if_active('Edit padding'))
        self.el_py.editingFinished.connect(lambda: self._commit_if_active('Edit padding'))
        lf.addRow('Padding', _pair_row(layout_box, 'X', self.el_px, 'Y', self.el_py))
        root.addWidget(layout_box)

        self.el_flow_box = QGroupBox('Container Flow', page)
        eff = QFormLayout(self.el_flow_box)
        eff.setSpacing(4)
        self.el_layout_mode = QComboBox(self.el_flow_box)
        self.el_layout_mode.addItems(LAYOUT_MODES)
        self.el_layout_mode.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('layout_mode', v, 'Change layout mode'))
        eff.addRow('Mode', self.el_layout_mode)

        self.el_sp_x = _spin(-256, 256, self.el_flow_box)
        self.el_sp_y = _spin(-256, 256, self.el_flow_box)
        self.el_sp_x.valueChanged.connect(lambda v: self._set_el('spacing_x', int(v), 'Edit spacing', False))
        self.el_sp_y.valueChanged.connect(lambda v: self._set_el('spacing_y', int(v), 'Edit spacing', False))
        self.el_sp_x.editingFinished.connect(lambda: self._commit_if_active('Edit spacing'))
        self.el_sp_y.editingFinished.connect(lambda: self._commit_if_active('Edit spacing'))
        eff.addRow('Spacing', _pair_row(self.el_flow_box, 'X', self.el_sp_x, 'Y', self.el_sp_y))

        self.el_grid_cols = _opt_spin(0, 64, self.el_flow_box, 'Auto')
        self.el_grid_cols.valueChanged.connect(lambda v: self._set_el('grid_columns', int(v), 'Edit grid columns', False))
        self.el_grid_cols.editingFinished.connect(lambda: self._commit_if_active('Edit grid columns'))
        eff.addRow('Grid Cols', self.el_grid_cols)

        self.el_cell_w = _opt_spin(0, 1024, self.el_flow_box)
        self.el_cell_h = _opt_spin(0, 1024, self.el_flow_box)
        self.el_cell_w.valueChanged.connect(lambda v: self._set_el('grid_cell_w', int(v), 'Edit grid cell size', False))
        self.el_cell_h.valueChanged.connect(lambda v: self._set_el('grid_cell_h', int(v), 'Edit grid cell size', False))
        self.el_cell_w.editingFinished.connect(lambda: self._commit_if_active('Edit grid cell size'))
        self.el_cell_h.editingFinished.connect(lambda: self._commit_if_active('Edit grid cell size'))
        eff.addRow('Cell Size', _pair_row(self.el_flow_box, 'W', self.el_cell_w, 'H', self.el_cell_h))
        root.addWidget(self.el_flow_box)

        self._type_stack = QStackedWidget(page)
        self._type_pages = {
            'panel': self._build_panel_props(),
            'sprite': self._build_sprite_props(),
            'text': self._build_text_props(),
            'bar': self._build_bar_props(),
            'icon': self._build_icon_props(),
            'portrait': self._build_portrait_props(),
            'button': self._build_button_props(),
            'menu': self._build_menu_props(),
            'radial_menu': self._build_radial_menu_props(),
            'battle_preview': self._build_battle_preview_props(),
            'slot': self._build_slot_props(),
            'repeater': self._build_repeater_props(),
            'group': self._build_group_props(),
        }
        for w in self._type_pages.values():
            self._type_stack.addWidget(w)
        root.addWidget(self._type_stack)

        self.el_error_label = QLabel('', page)
        self.el_error_label.setWordWrap(True)
        self.el_error_label.setStyleSheet('color: #ff6b6b; font-size: 9pt;')
        self.el_error_label.hide()
        root.addWidget(self.el_error_label)

        root.addStretch(1)
        return page

    def _build_panel_props(self) -> QWidget:
        box = QGroupBox('Panel', self._type_stack)
        f = QFormLayout(box)
        f.setSpacing(4)
        self.pan_sprite = SpriteSelectorWidget(self._res, box)
        self.pan_sprite.value_changed.connect(lambda v, c: self._set_el('sprite', v or None, 'Edit panel sprite', c))
        f.addRow('Sprite', self.pan_sprite)

        self.pan_scale = QComboBox(box)
        self.pan_scale.addItems(PANEL_SCALE_MODES)
        self.pan_scale.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('scale_mode', v, 'Change panel scale'))
        f.addRow('Scale Mode', self.pan_scale)

        self.pan_sl = _spin(0, 1024, box)
        self.pan_sr = _spin(0, 1024, box)
        self.pan_st = _spin(0, 1024, box)
        self.pan_sb = _spin(0, 1024, box)
        for attr, sb in (('slice_l', self.pan_sl), ('slice_r', self.pan_sr), ('slice_t', self.pan_st), ('slice_b', self.pan_sb)):
            sb.valueChanged.connect(lambda v, a=attr: self._set_el(a, int(v), 'Edit custom slice', False))
            sb.editingFinished.connect(lambda: self._commit_if_active('Edit custom slice'))
        f.addRow('Slice px', _quad_row(box, ('L', self.pan_sl), ('R', self.pan_sr), ('T', self.pan_st), ('B', self.pan_sb)))

        self.pan_color = ColorButton(box)
        self.pan_color.color_changed.connect(lambda v: self._set_el('bg_color', v, 'Edit panel color', True))
        f.addRow('Solid Color', self.pan_color)

        self.pan_gems = QComboBox(box)
        self.pan_gems.addItems(GEM_MODES)
        self.pan_gems.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('gems', v, 'Change panel gems'))
        self.pan_gem_type = QComboBox(box)
        self.pan_gem_type.addItems(GEM_TYPES)
        self.pan_gem_type.activated[str].connect(lambda v: self._set_el('gem_type', v, 'Change gem type', True))
        f.addRow('Ornate Gems', _pair_row(box, '', self.pan_gems, '', self.pan_gem_type))

        self.pan_shimmer = SpriteSelectorWidget(self._res, box)
        self.pan_shimmer.value_changed.connect(lambda v, c: self._set_el('shimmer', v, 'Edit panel shimmer', c))
        f.addRow('Shimmer', self.pan_shimmer)
        return box

    def _build_sprite_props(self) -> QWidget:
        box = QGroupBox('Sprite', self._type_stack)
        f = QFormLayout(box)
        f.setSpacing(4)
        self.sp_source = QComboBox(box)
        self.sp_source.addItems(SPRITE_SOURCES)
        self.sp_source.activated[str].connect(self._on_sprite_source_changed)
        f.addRow('Source', self.sp_source)

        self.sp_selector = SpriteSelectorWidget(self._res, box)
        self.sp_selector.value_changed.connect(lambda v, c: self._set_el('sprite', v or None, 'Edit sprite', c))
        f.addRow('Sprite', self.sp_selector)

        self.sp_pano = QComboBox(box)
        self.sp_pano.activated[str].connect(lambda v: self._set_el('sprite', v or None, 'Edit panorama', True))
        f.addRow('Panorama', self.sp_pano)

        self.sp_scale = QComboBox(box)
        self.sp_scale.addItems(SPRITE_SCALE_MODES)
        self.sp_scale.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('scale_mode', v, 'Change sprite scale'))
        f.addRow('Scale Mode', self.sp_scale)

        self.sp_sl = _spin(0, 1024, box)
        self.sp_sr = _spin(0, 1024, box)
        self.sp_st = _spin(0, 1024, box)
        self.sp_sb = _spin(0, 1024, box)
        for attr, sb in (('slice_l', self.sp_sl), ('slice_r', self.sp_sr), ('slice_t', self.sp_st), ('slice_b', self.sp_sb)):
            sb.valueChanged.connect(lambda v, a=attr: self._set_el(a, int(v), 'Edit custom slice', False))
            sb.editingFinished.connect(lambda: self._commit_if_active('Edit custom slice'))
        f.addRow('Slice px', _quad_row(box, ('L', self.sp_sl), ('R', self.sp_sr), ('T', self.sp_st), ('B', self.sp_sb)))

        self.sp_use_sub = QCheckBox('Use Subrect', box)
        self.sp_use_sub.clicked.connect(lambda v: self._set_el_and_refresh_enabled('use_subrect', bool(v), 'Toggle subrect'))
        f.addRow(self.sp_use_sub)

        self.sp_sx = _spin(0, 4096, box)
        self.sp_sy = _spin(0, 4096, box)
        self.sp_sw = _spin(0, 4096, box)
        self.sp_sh = _spin(0, 4096, box)
        for attr, sb in (('sub_x', self.sp_sx), ('sub_y', self.sp_sy), ('sub_w', self.sp_sw), ('sub_h', self.sp_sh)):
            sb.valueChanged.connect(lambda v, a=attr: self._set_el(a, int(v), 'Edit subrect', False))
            sb.editingFinished.connect(lambda: self._commit_if_active('Edit subrect'))
        f.addRow('Subrect', _quad_row(box, ('X', self.sp_sx), ('Y', self.sp_sy), ('W', self.sp_sw), ('H', self.sp_sh)))

        self.sp_fx = QCheckBox('Flip X', box)
        self.sp_fy = QCheckBox('Flip Y', box)
        self.sp_fx.clicked.connect(lambda v: self._set_el('flip_x', bool(v), 'Toggle flip X', True))
        self.sp_fy.clicked.connect(lambda v: self._set_el('flip_y', bool(v), 'Toggle flip Y', True))
        f.addRow('Flip', _pair_row(box, '', self.sp_fx, '', self.sp_fy))
        return box

    def _build_text_props(self) -> QWidget:
        box = QGroupBox('Text (DXD Fonts & Roles)', self._type_stack)
        f = QFormLayout(box)
        f.setSpacing(4)

        self.txt_edit = QPlainTextEdit(box)
        self.txt_edit.setFixedHeight(64)
        self.txt_edit.setPlaceholderText('Supports {e:expr}, {v:var}, {local}, <blue>tags</>')
        self.txt_edit.textChanged.connect(self._on_text_changed)
        f.addRow('Text', self.txt_edit)

        self.txt_font_mode = QComboBox(box)
        self.txt_font_mode.addItems(FONT_MODES)
        self.txt_font_mode.activated[str].connect(self._on_font_mode_changed)
        f.addRow('Font Mode', self.txt_font_mode)

        self.txt_font = QComboBox(box)
        self.txt_font.activated[str].connect(self._on_font_changed)
        f.addRow('Role / Font', self.txt_font)

        self.txt_color = QComboBox(box)
        self.txt_color.activated.connect(self._on_color_changed)
        f.addRow('Palette', self.txt_color)

        self.txt_color_expr = QLineEdit(box)
        self.txt_color_expr.setPlaceholderText("e.g. stat_color(entry['nid'])")
        self.txt_color_expr.textEdited.connect(lambda v: self._set_el('color_expr', v, 'Edit color expr', False))
        self.txt_color_expr.editingFinished.connect(lambda: self._commit_if_active('Edit color expr'))
        f.addRow('Color Expr', self.txt_color_expr)

        self.txt_align = QComboBox(box)
        self.txt_align.addItems(TEXT_ALIGNMENTS)
        self.txt_align.activated[str].connect(lambda v: self._set_el('text_align', v, 'Change text alignment', True))
        f.addRow('Text Align', self.txt_align)

        self.txt_wrap = QCheckBox('Wrap to Width', box)
        self.txt_wrap.clicked.connect(lambda v: self._set_el('wrap', bool(v), 'Toggle text wrap', True))
        f.addRow(self.txt_wrap)

        self.txt_spacing = _spin(1, 128, box)
        self.txt_spacing.valueChanged.connect(lambda v: self._set_el('line_spacing', int(v), 'Edit line spacing', False))
        self.txt_spacing.editingFinished.connect(lambda: self._commit_if_active('Edit line spacing'))
        f.addRow('Line Step', self.txt_spacing)
        return box

    def _build_bar_props(self) -> QWidget:
        box = QGroupBox('Bar', self._type_stack)
        f = QFormLayout(box)
        f.setSpacing(4)

        self.bar_val = QLineEdit(box)
        self.bar_val.textEdited.connect(lambda v: self._set_el('value_expr', v, 'Edit bar value', False))
        self.bar_val.editingFinished.connect(lambda: self._commit_if_active('Edit bar value'))
        f.addRow('Value Expr', self.bar_val)

        self.bar_max = QLineEdit(box)
        self.bar_max.textEdited.connect(lambda v: self._set_el('max_expr', v, 'Edit bar max', False))
        self.bar_max.editingFinished.connect(lambda: self._commit_if_active('Edit bar max'))
        f.addRow('Max Expr', self.bar_max)

        self.bar_bg = SpriteSelectorWidget(self._res, box)
        self.bar_bg.value_changed.connect(lambda v, c: self._set_el('bg_sprite', v or None, 'Edit bar background', c))
        f.addRow('BG Sprite', self.bar_bg)

        self.bar_fill = SpriteSelectorWidget(self._res, box)
        self.bar_fill.value_changed.connect(lambda v, c: self._set_el('fill_sprite', v or None, 'Edit bar fill', c))
        f.addRow('Fill Sprite', self.bar_fill)

        self.bar_ox = _spin(-64, 64, box)
        self.bar_oy = _spin(-64, 64, box)
        self.bar_ox.valueChanged.connect(lambda v: self._set_el('fill_offset_x', int(v), 'Edit bar fill offset', False))
        self.bar_oy.valueChanged.connect(lambda v: self._set_el('fill_offset_y', int(v), 'Edit bar fill offset', False))
        self.bar_ox.editingFinished.connect(lambda: self._commit_if_active('Edit bar fill offset'))
        self.bar_oy.editingFinished.connect(lambda: self._commit_if_active('Edit bar fill offset'))
        f.addRow('Fill Offset', _pair_row(box, 'X', self.bar_ox, 'Y', self.bar_oy))

        self.bar_bg_col = ColorButton(box)
        self.bar_bg_col.color_changed.connect(lambda v: self._set_el('bg_color', v, 'Edit bar BG color', True))
        f.addRow('BG Color', self.bar_bg_col)

        self.bar_fill_col = ColorButton(box)
        self.bar_fill_col.color_changed.connect(lambda v: self._set_el('fill_color', v, 'Edit bar fill color', True))
        f.addRow('Fill Color', self.bar_fill_col)

        self.bar_dir = QComboBox(box)
        self.bar_dir.addItems(BAR_DIRECTIONS)
        self.bar_dir.activated[str].connect(lambda v: self._set_el('direction', v, 'Change bar direction', True))
        f.addRow('Direction', self.bar_dir)
        return box

    def _build_icon_props(self) -> QWidget:
        box = QGroupBox('Icon', self._type_stack)
        f = QFormLayout(box)
        f.setSpacing(4)

        self.ic_source = QComboBox(box)
        self.ic_source.addItems(ICON_SOURCES)
        self.ic_source.activated[str].connect(self._on_icon_source_changed)
        f.addRow('Source', self.ic_source)

        self.ic_nid = QComboBox(box)
        self.ic_nid.activated.connect(self._on_icon_nid_changed)
        f.addRow('Record', self.ic_nid)

        self.ic_x = _spin(0, 128, box)
        self.ic_y = _spin(0, 128, box)
        self.ic_x.valueChanged.connect(lambda v: self._set_icon_index(0, int(v), False))
        self.ic_y.valueChanged.connect(lambda v: self._set_icon_index(1, int(v), False))
        self.ic_x.editingFinished.connect(lambda: self._commit_if_active('Edit icon index'))
        self.ic_y.editingFinished.connect(lambda: self._commit_if_active('Edit icon index'))
        f.addRow('Sheet Index', _pair_row(box, 'X', self.ic_x, 'Y', self.ic_y))

        self.ic_expr = QLineEdit(box)
        self.ic_expr.setPlaceholderText('e.g. weapon or unit.get_weapon()')
        self.ic_expr.textEdited.connect(lambda v: self._set_el('expr', v, 'Edit icon expr', False))
        self.ic_expr.editingFinished.connect(lambda: self._commit_if_active('Edit icon expr'))
        f.addRow('Expr', self.ic_expr)
        return box

    def _build_portrait_props(self) -> QWidget:
        box = QGroupBox('Portrait', self._type_stack)
        f = QFormLayout(box)
        f.setSpacing(4)

        self.pt_source = QComboBox(box)
        self.pt_source.addItems(PORTRAIT_SOURCES)
        self.pt_source.activated[str].connect(self._on_portrait_source_changed)
        f.addRow('Source', self.pt_source)

        self.pt_nid = QComboBox(box)
        self.pt_nid.activated.connect(self._on_portrait_nid_changed)
        f.addRow('Record', self.pt_nid)

        self.pt_expr = QLineEdit(box)
        self.pt_expr.setPlaceholderText('e.g. unit2')
        self.pt_expr.textEdited.connect(lambda v: self._set_el('expr', v, 'Edit portrait expr', False))
        self.pt_expr.editingFinished.connect(lambda: self._commit_if_active('Edit portrait expr'))
        f.addRow('Expr', self.pt_expr)

        self.pt_mode = QComboBox(box)
        self.pt_mode.addItems(PORTRAIT_DISPLAY_MODES)
        self.pt_mode.activated[str].connect(lambda v: self._set_el('display_mode', v, 'Change portrait mode', True))
        f.addRow('Display', self.pt_mode)

        self.pt_flip = QCheckBox('Flip X', box)
        self.pt_flip.clicked.connect(lambda v: self._set_el('flip_x', bool(v), 'Toggle portrait flip', True))
        f.addRow(self.pt_flip)
        return box

    def _build_button_props(self) -> QWidget:
        box = QGroupBox('Button (CustomUIState)', self._type_stack)
        f = QFormLayout(box)
        f.setSpacing(4)
        self.btn_label = QLineEdit(box)
        self.btn_label.textEdited.connect(lambda v: self._set_el('label', v, 'Edit button label', False))
        self.btn_label.editingFinished.connect(lambda: self._commit_if_active('Edit button label'))
        f.addRow('Label', self.btn_label)

        self.btn_font_mode = QComboBox(box)
        self.btn_font_mode.addItems(FONT_MODES)
        self.btn_font_mode.activated[str].connect(self._on_btn_font_mode_changed)
        f.addRow('Font Mode', self.btn_font_mode)

        self.btn_font = QComboBox(box)
        self.btn_font.activated[str].connect(lambda v: self._set_el('font', v or None, 'Change button font', True))
        f.addRow('Role / Font', self.btn_font)

        self.btn_color = QLineEdit(box)
        self.btn_color.setPlaceholderText('(default)')
        self.btn_color.textEdited.connect(lambda v: self._set_el('color', v.strip(), 'Edit button color', False))
        self.btn_color.editingFinished.connect(lambda: self._commit_if_active('Edit button color'))
        self.btn_focus_color = QLineEdit(box)
        self.btn_focus_color.setPlaceholderText('yellow')
        self.btn_focus_color.textEdited.connect(lambda v: self._set_el('focus_color', v.strip(), 'Edit focus color', False))
        self.btn_focus_color.editingFinished.connect(lambda: self._commit_if_active('Edit focus color'))
        f.addRow('Colors', _pair_row(box, 'N', self.btn_color, 'F', self.btn_focus_color))

        self.btn_bg = SpriteSelectorWidget(self._res, box)
        self.btn_bg.value_changed.connect(lambda v, c: self._set_el('bg_sprite', v or None, 'Edit button BG', c))
        f.addRow('BG Sprite', self.btn_bg)

        self.btn_focus_bg = SpriteSelectorWidget(self._res, box)
        self.btn_focus_bg.value_changed.connect(lambda v, c: self._set_el('focus_sprite', v or None, 'Edit focus BG', c))
        f.addRow('Focus BG', self.btn_focus_bg)

        self.btn_gems = QComboBox(box)
        self.btn_gems.addItems(GEM_MODES)
        self.btn_gems.activated[str].connect(lambda v: self._set_el('gems', v, 'Change button gems', True))
        self.btn_gem_type = QComboBox(box)
        self.btn_gem_type.addItems(GEM_TYPES)
        self.btn_gem_type.activated[str].connect(lambda v: self._set_el('gem_type', v, 'Change button gem type', True))
        f.addRow('Gems', _pair_row(box, '', self.btn_gems, '', self.btn_gem_type))

        self.btn_action = QComboBox(box)
        self.btn_action.addItems(UI_ACTION_TYPES)
        self.btn_action.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('action_type', v, 'Change button action'))
        f.addRow('Action', self.btn_action)

        self.btn_action_arg = QLineEdit(box)
        self.btn_action_arg.setPlaceholderText('event / screen / game_var')
        self.btn_action_arg.textEdited.connect(lambda v: self._set_el('action_arg', v, 'Edit action arg', False))
        self.btn_action_arg.editingFinished.connect(lambda: self._commit_if_active('Edit action arg'))
        f.addRow('Arg', self.btn_action_arg)

        self.btn_action_val = QLineEdit(box)
        self.btn_action_val.setPlaceholderText('Value expr (for set_game_var)')
        self.btn_action_val.textEdited.connect(lambda v: self._set_el('action_value', v, 'Edit action value', False))
        self.btn_action_val.editingFinished.connect(lambda: self._commit_if_active('Edit action value'))
        f.addRow('Value', self.btn_action_val)

        self.btn_close = QCheckBox('Close screen after action', box)
        self.btn_close.clicked.connect(lambda v: self._set_el('close_on_action', bool(v), 'Toggle close on action', True))
        f.addRow(self.btn_close)

        self.btn_disabled = QLineEdit(box)
        self.btn_disabled.setPlaceholderText('Optional disabled condition')
        self.btn_disabled.textEdited.connect(lambda v: self._set_el('disabled_condition', v, 'Edit disabled cond', False))
        self.btn_disabled.editingFinished.connect(lambda: self._commit_if_active('Edit disabled cond'))
        f.addRow('Disabled If', self.btn_disabled)
        return box

    def _build_menu_props(self) -> QWidget:
        box = QGroupBox('Menu (Choice / Visual / Grid)', self._type_stack)
        f = QFormLayout(box)
        f.setSpacing(4)
        self.mn_style = QComboBox(box)
        self.mn_style.addItems(MENU_STYLES)
        self.mn_style.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('menu_style', v, 'Change menu style'))
        f.addRow('Style', self.mn_style)

        self.mn_title = QLineEdit(box)
        self.mn_title.textEdited.connect(lambda v: self._set_el('title', v, 'Edit menu title', False))
        self.mn_title.editingFinished.connect(lambda: self._commit_if_active('Edit menu title'))
        f.addRow('Title', self.mn_title)

        self.mn_items_expr = QLineEdit(box)
        self.mn_items_expr.setPlaceholderText('Optional Python list expr')
        self.mn_items_expr.textEdited.connect(lambda v: self._set_el('items_expr', v, 'Edit menu items expr', False))
        self.mn_items_expr.editingFinished.connect(lambda: self._commit_if_active('Edit menu items expr'))
        f.addRow('Items Expr', self.mn_items_expr)

        self.mn_options = QPlainTextEdit(box)
        self.mn_options.setFixedHeight(60)
        self.mn_options.setPlaceholderText('One option per line (value|Label supported)')
        self.mn_options.textChanged.connect(self._on_menu_options_changed)
        f.addRow('Options', self.mn_options)

        self.mn_deco_mode = QComboBox(box)
        self.mn_deco_mode.addItems(MENU_DECORATION_MODES)
        self.mn_deco_mode.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('decoration_mode', v, 'Change decoration mode'))
        f.addRow('Decorations', self.mn_deco_mode)

        self.mn_deco_expr = QLineEdit(box)
        self.mn_deco_expr.setPlaceholderText('List of class nids or icons')
        self.mn_deco_expr.textEdited.connect(lambda v: self._set_el('decorations_expr', v, 'Edit decorations expr', False))
        self.mn_deco_expr.editingFinished.connect(lambda: self._commit_if_active('Edit decorations expr'))
        f.addRow('Deco Expr', self.mn_deco_expr)

        self.mn_data_type = QComboBox(box)
        self.mn_data_type.addItems(MENU_DATA_TYPES)
        self.mn_data_type.activated[str].connect(lambda v: self._set_el('data_type', v, 'Change menu data type', True))
        f.addRow('Data Type', self.mn_data_type)

        self.mn_orient = QComboBox(box)
        self.mn_orient.addItems(MENU_ORIENTATIONS)
        self.mn_orient.activated[str].connect(lambda v: self._set_el('orientation', v, 'Change orientation', True))
        f.addRow('Orientation', self.mn_orient)

        self.mn_cols = _spin(1, 32, box)
        self.mn_rows = _spin(1, 64, box)
        self.mn_cols.valueChanged.connect(lambda v: self._set_el('columns', int(v), 'Edit menu columns', False))
        self.mn_rows.valueChanged.connect(lambda v: self._set_el('rows', int(v), 'Edit menu rows', False))
        self.mn_cols.editingFinished.connect(lambda: self._commit_if_active('Edit menu columns'))
        self.mn_rows.editingFinished.connect(lambda: self._commit_if_active('Edit menu rows'))
        f.addRow('Grid', _pair_row(box, 'Cols', self.mn_cols, 'Rows', self.mn_rows))

        self.mn_row_w = _opt_spin(0, 1024, box, 'Auto')
        self.mn_row_w.valueChanged.connect(lambda v: self._set_el('row_width', int(v), 'Edit row width', False))
        self.mn_row_w.editingFinished.connect(lambda: self._commit_if_active('Edit row width'))
        f.addRow('Row Width', self.mn_row_w)

        self.mn_bg = SpriteSelectorWidget(self._res, box)
        self.mn_bg.value_changed.connect(lambda v, c: self._set_el('bg_sprite', v or None, 'Edit menu BG', c))
        f.addRow('BG Sprite', self.mn_bg)

        self.mn_res_var = QLineEdit(box)
        self.mn_res_var.setPlaceholderText('Store selection in game_var')
        self.mn_res_var.textEdited.connect(lambda v: self._set_el('result_var', v.strip(), 'Edit result var', False))
        self.mn_res_var.editingFinished.connect(lambda: self._commit_if_active('Edit result var'))
        f.addRow('Result Var', self.mn_res_var)

        self.mn_action = QComboBox(box)
        self.mn_action.addItems(UI_ACTION_TYPES)
        self.mn_action.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('action_type', v, 'Change menu action'))
        f.addRow('On Select', self.mn_action)

        self.mn_action_arg = QLineEdit(box)
        self.mn_action_arg.textEdited.connect(lambda v: self._set_el('action_arg', v, 'Edit action arg', False))
        self.mn_action_arg.editingFinished.connect(lambda: self._commit_if_active('Edit action arg'))
        f.addRow('Arg', self.mn_action_arg)

        self.mn_action_val = QLineEdit(box)
        self.mn_action_val.textEdited.connect(lambda v: self._set_el('action_value', v, 'Edit action value', False))
        self.mn_action_val.editingFinished.connect(lambda: self._commit_if_active('Edit action value'))
        f.addRow('Value', self.mn_action_val)

        self.mn_close = QCheckBox('Close screen after select', box)
        self.mn_close.clicked.connect(lambda v: self._set_el('close_on_action', bool(v), 'Toggle close on select', True))
        f.addRow(self.mn_close)
        return box

    def _build_radial_menu_props(self) -> QWidget:
        box = QGroupBox('Radial Menu (DXD)', self._type_stack)
        f = QFormLayout(box)
        f.setSpacing(4)
        self.rm_center = QLineEdit(box)
        self.rm_center.textEdited.connect(lambda v: self._set_el('center_option', v, 'Edit center option', False))
        self.rm_center.editingFinished.connect(lambda: self._commit_if_active('Edit center option'))
        f.addRow('Center', self.rm_center)

        self.rm_items_expr = QLineEdit(box)
        self.rm_items_expr.setPlaceholderText('Optional Python list expr')
        self.rm_items_expr.textEdited.connect(lambda v: self._set_el('items_expr', v, 'Edit radial items expr', False))
        self.rm_items_expr.editingFinished.connect(lambda: self._commit_if_active('Edit radial items expr'))
        f.addRow('Items Expr', self.rm_items_expr)

        self.rm_options = QPlainTextEdit(box)
        self.rm_options.setFixedHeight(64)
        self.rm_options.setPlaceholderText('One ring option per line (clockwise from 12:00)')
        self.rm_options.textChanged.connect(self._on_radial_options_changed)
        f.addRow('Ring', self.rm_options)

        self.rm_rx = _spin(8, 512, box)
        self.rm_ry = _spin(8, 512, box)
        self.rm_rx.valueChanged.connect(lambda v: self._set_el('radius_x', int(v), 'Edit radial radius', False))
        self.rm_ry.valueChanged.connect(lambda v: self._set_el('radius_y', int(v), 'Edit radial radius', False))
        self.rm_rx.editingFinished.connect(lambda: self._commit_if_active('Edit radial radius'))
        self.rm_ry.editingFinished.connect(lambda: self._commit_if_active('Edit radial radius'))
        f.addRow('Radius', _pair_row(box, 'X', self.rm_rx, 'Y', self.rm_ry))

        self.rm_res_var = QLineEdit(box)
        self.rm_res_var.textEdited.connect(lambda v: self._set_el('result_var', v.strip(), 'Edit result var', False))
        self.rm_res_var.editingFinished.connect(lambda: self._commit_if_active('Edit result var'))
        f.addRow('Result Var', self.rm_res_var)

        self.rm_action = QComboBox(box)
        self.rm_action.addItems(UI_ACTION_TYPES)
        self.rm_action.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('action_type', v, 'Change radial action'))
        f.addRow('On Select', self.rm_action)

        self.rm_action_arg = QLineEdit(box)
        self.rm_action_arg.textEdited.connect(lambda v: self._set_el('action_arg', v, 'Edit action arg', False))
        self.rm_action_arg.editingFinished.connect(lambda: self._commit_if_active('Edit action arg'))
        f.addRow('Arg', self.rm_action_arg)

        self.rm_close = QCheckBox('Close screen after select', box)
        self.rm_close.clicked.connect(lambda v: self._set_el('close_on_action', bool(v), 'Toggle close on select', True))
        f.addRow(self.rm_close)
        return box

    def _build_battle_preview_props(self) -> QWidget:
        box = QGroupBox('Battle Preview (PreviewCombat)', self._type_stack)
        f = QFormLayout(box)
        f.setSpacing(4)
        self.bp_unit = QLineEdit(box)
        self.bp_unit.setPlaceholderText('unit')
        self.bp_unit.textEdited.connect(lambda v: self._set_el('unit_expr', v, 'Edit preview unit expr', False))
        self.bp_unit.editingFinished.connect(lambda: self._commit_if_active('Edit preview unit expr'))
        f.addRow('Unit Expr', self.bp_unit)

        self.bp_class = QLineEdit(box)
        self.bp_class.setPlaceholderText('preview_class')
        self.bp_class.textEdited.connect(lambda v: self._set_el('class_expr', v, 'Edit preview class expr', False))
        self.bp_class.editingFinished.connect(lambda: self._commit_if_active('Edit preview class expr'))
        f.addRow('Class Expr', self.bp_class)

        self.bp_ox = _spin(-512, 512, box)
        self.bp_oy = _spin(-512, 512, box)
        self.bp_ox.valueChanged.connect(lambda v: self._set_el('offset_x', int(v), 'Edit preview offset', False))
        self.bp_oy.valueChanged.connect(lambda v: self._set_el('offset_y', int(v), 'Edit preview offset', False))
        self.bp_ox.editingFinished.connect(lambda: self._commit_if_active('Edit preview offset'))
        self.bp_oy.editingFinished.connect(lambda: self._commit_if_active('Edit preview offset'))
        f.addRow('Anim Offset', _pair_row(box, 'X', self.bp_ox, 'Y', self.bp_oy))

        self.bp_plat = QCheckBox('Show platform', box)
        self.bp_plat.clicked.connect(lambda v: self._set_el('show_platform', bool(v), 'Toggle preview platform', True))
        f.addRow(self.bp_plat)
        return box

    def _build_slot_props(self) -> QWidget:
        box = QGroupBox('Slot (Built-in Widget)', self._type_stack)
        f = QFormLayout(box)
        f.setSpacing(4)
        self.slot_name = QComboBox(box)
        self.slot_name.setEditable(True)
        self.slot_name.activated[str].connect(lambda v: self._set_el('slot_name', v.strip(), 'Change slot name', True))
        if self.slot_name.lineEdit() is not None:
            self.slot_name.lineEdit().editingFinished.connect(
                lambda: self._set_el('slot_name', self.slot_name.currentText().strip(), 'Change slot name', True)
            )
        f.addRow('Slot Name', self.slot_name)

        self.slot_args = QLineEdit(box)
        self.slot_args.setPlaceholderText('Optional slot arguments')
        self.slot_args.textEdited.connect(lambda v: self._set_el('slot_args', v, 'Edit slot args', False))
        self.slot_args.editingFinished.connect(lambda: self._commit_if_active('Edit slot args'))
        f.addRow('Args', self.slot_args)

        self.slot_placeholder = QLineEdit(box)
        self.slot_placeholder.setPlaceholderText('Label shown in editor preview')
        self.slot_placeholder.textEdited.connect(lambda v: self._set_el('placeholder_label', v, 'Edit placeholder', False))
        self.slot_placeholder.editingFinished.connect(lambda: self._commit_if_active('Edit placeholder'))
        f.addRow('Label', self.slot_placeholder)
        return box

    def _build_repeater_props(self) -> QWidget:
        box = QGroupBox('Repeater', self._type_stack)
        f = QFormLayout(box)
        f.setSpacing(4)
        self.rep_items = QLineEdit(box)
        self.rep_items.setPlaceholderText('e.g. stat_rows or personal_skills')
        self.rep_items.textEdited.connect(lambda v: self._set_el('items_expr', v, 'Edit repeater items', False))
        self.rep_items.editingFinished.connect(lambda: self._commit_if_active('Edit repeater items'))
        f.addRow('Items Expr', self.rep_items)

        self.rep_item_var = QLineEdit(box)
        self.rep_item_var.setPlaceholderText('entry')
        self.rep_item_var.textEdited.connect(lambda v: self._set_el('item_var', v.strip(), 'Edit item variable', False))
        self.rep_item_var.editingFinished.connect(lambda: self._commit_if_active('Edit item variable'))
        f.addRow('Item Var', self.rep_item_var)

        self.rep_index_var = QLineEdit(box)
        self.rep_index_var.setPlaceholderText('idx')
        self.rep_index_var.textEdited.connect(lambda v: self._set_el('index_var', v.strip(), 'Edit index variable', False))
        self.rep_index_var.editingFinished.connect(lambda: self._commit_if_active('Edit index variable'))
        f.addRow('Index Var', self.rep_index_var)

        self.rep_max = _opt_spin(0, 256, box, 'All')
        self.rep_max.valueChanged.connect(lambda v: self._set_el('max_items', int(v), 'Edit max items', False))
        self.rep_max.editingFinished.connect(lambda: self._commit_if_active('Edit max items'))
        f.addRow('Max Items', self.rep_max)
        return box

    def _build_group_props(self) -> QWidget:
        box = QGroupBox('Group', self._type_stack)
        lay = QVBoxLayout(box)
        lbl = QLabel('Logical container for anchoring, moving, or conditionally hiding child elements together.', box)
        lbl.setWordWrap(True)
        lay.addWidget(lbl)
        return box

    # ------------------------------------------------------------------
    # Public population helpers (never mutate prefabs)
    # ------------------------------------------------------------------
    def set_target(self, screen: Optional[UIScreenPrefab], elem: Optional[UIElementPrefab], error_msg: str = '') -> None:
        self._loading = True
        try:
            self._screen = screen
            self._elem = elem
            if screen is None:
                self._stack.setCurrentWidget(self._empty_page)
                return
            if elem is None:
                self._populate_screen(screen)
                self._stack.setCurrentWidget(self._screen_page)
            else:
                self._populate_element(elem)
                self.set_error(error_msg)
                self._stack.setCurrentWidget(self._elem_page)
        finally:
            self._loading = False

    def set_error(self, error_msg: str) -> None:
        if error_msg:
            self.el_error_label.setText(error_msg)
            self.el_error_label.show()
        else:
            self.el_error_label.clear()
            self.el_error_label.hide()

    def refresh_geometry(self) -> None:
        self._loading = True
        try:
            if self._elem is not None:
                self.el_x.setValue(int(self._elem.x))
                self.el_y.setValue(int(self._elem.y))
                self.el_w.setValue(int(self._elem.width))
                self.el_h.setValue(int(self._elem.height))
                self.el_mr.setValue(int(self._elem.margin_right))
                self.el_mb.setValue(int(self._elem.margin_bottom))
            elif self._screen is not None:
                self.scr_x.setValue(int(self._screen.x))
                self.scr_y.setValue(int(self._screen.y))
                self.scr_w.setValue(int(self._screen.width))
                self.scr_h.setValue(int(self._screen.height))
                self.scr_mr.setValue(int(self._screen.margin_right))
                self.scr_mb.setValue(int(self._screen.margin_bottom))
        finally:
            self._loading = False

    def _populate_screen(self, screen: UIScreenPrefab) -> None:
        self.screen_nid_box.edit.setText(screen.nid)
        self.scr_name.setText(screen.name)
        self.scr_target.setCurrentText(screen.target)
        self.scr_enabled.setChecked(bool(screen.enabled))
        self.scr_condition.setText(screen.condition)
        self.scr_desc.setText(screen.desc)
        self.scr_bounds.setCurrentText(screen.bounds_mode)
        self.scr_h_align.setCurrentText(screen.h_align)
        self.scr_v_align.setCurrentText(screen.v_align)
        self.scr_x.setValue(int(screen.x))
        self.scr_y.setValue(int(screen.y))
        self.scr_w.setValue(int(screen.width))
        self.scr_w_mode.setCurrentText(screen.width_mode)
        self.scr_h.setValue(int(screen.height))
        self.scr_h_mode.setCurrentText(screen.height_mode)
        self.scr_mr.setValue(int(screen.margin_right))
        self.scr_mb.setValue(int(screen.margin_bottom))
        self.scr_px.setValue(int(screen.pad_x))
        self.scr_py.setValue(int(screen.pad_y))
        self.scr_dw.setValue(int(screen.design_width))
        self.scr_dh.setValue(int(screen.design_height))
        self.scr_page_id.setText(screen.page_id)
        self.scr_page_order.setValue(int(screen.page_order))
        self.scr_page_logo.set_value(screen.page_logo)
        self.scr_transparent.setChecked(bool(screen.transparent))
        self.scr_allow_back.setChecked(bool(screen.allow_back))
        self.scr_layout_mode.setCurrentText(screen.layout_mode)
        self.scr_sp_x.setValue(int(screen.spacing_x))
        self.scr_sp_y.setValue(int(screen.spacing_y))
        self.scr_grid_cols.setValue(int(screen.grid_columns))
        self.scr_cell_w.setValue(int(screen.grid_cell_w))
        self.scr_cell_h.setValue(int(screen.grid_cell_h))
        self._refill_overrides_list(screen)
        self._update_screen_enabled_states(screen)

    def _update_screen_enabled_states(self, screen: UIScreenPrefab) -> None:
        h_stretch = screen.h_align == 'stretch'
        v_stretch = screen.v_align == 'stretch'
        self.scr_w.setEnabled(not h_stretch and screen.width_mode in ('px', 'percent'))
        self.scr_w_mode.setEnabled(not h_stretch)
        self.scr_h.setEnabled(not v_stretch and screen.height_mode in ('px', 'percent'))
        self.scr_h_mode.setEnabled(not v_stretch)
        self.scr_mr.setEnabled(h_stretch)
        self.scr_mb.setEnabled(v_stretch)
        is_page = screen.target == 'info_menu_page'
        self.scr_page_box.setVisible(is_page)
        self.scr_page_box.setEnabled(is_page)
        is_custom = screen.target == 'custom'
        self.scr_interactive_box.setVisible(is_custom)
        self.scr_interactive_box.setEnabled(is_custom)
        has_flow = screen.layout_mode != 'none'
        is_grid = screen.layout_mode == 'grid'
        self.scr_sp_x.setEnabled(has_flow)
        self.scr_sp_y.setEnabled(has_flow)
        self.scr_grid_cols.setEnabled(is_grid)
        self.scr_cell_w.setEnabled(is_grid)
        self.scr_cell_h.setEnabled(is_grid)
        self._update_override_buttons()

    def _populate_element(self, elem: UIElementPrefab) -> None:
        self.el_type_label.setText(ELEMENT_LABELS.get(elem.element_type, elem.element_type))
        self.el_nid.setText(elem.nid)
        self.el_visible.setChecked(bool(elem.visible))
        self.el_opacity.setValue(float(elem.opacity))
        self.el_condition.setText(elem.condition)
        self.el_help.setText(elem.help_text)

        self.el_h_align.setCurrentText(elem.h_align)
        self.el_v_align.setCurrentText(elem.v_align)
        self.el_pos_unit.setCurrentText(elem.pos_unit)
        self.el_x.setValue(int(elem.x))
        self.el_y.setValue(int(elem.y))
        self.el_w.setValue(int(elem.width))
        self.el_w_mode.setCurrentText(elem.width_mode)
        self.el_h.setValue(int(elem.height))
        self.el_h_mode.setCurrentText(elem.height_mode)
        self.el_mr.setValue(int(elem.margin_right))
        self.el_mb.setValue(int(elem.margin_bottom))
        self.el_px.setValue(int(elem.pad_x))
        self.el_py.setValue(int(elem.pad_y))
        self.el_layout_mode.setCurrentText(elem.layout_mode)
        self.el_sp_x.setValue(int(elem.spacing_x))
        self.el_sp_y.setValue(int(elem.spacing_y))
        self.el_grid_cols.setValue(int(elem.grid_columns))
        self.el_cell_w.setValue(int(elem.grid_cell_w))
        self.el_cell_h.setValue(int(elem.grid_cell_h))

        page = self._type_pages.get(elem.element_type, self._type_pages['group'])
        self._type_stack.setCurrentWidget(page)

        if isinstance(elem, PanelElement):
            self.pan_sprite.set_value(elem.sprite)
            self.pan_scale.setCurrentText(elem.scale_mode)
            self.pan_sl.setValue(int(elem.slice_l))
            self.pan_sr.setValue(int(elem.slice_r))
            self.pan_st.setValue(int(elem.slice_t))
            self.pan_sb.setValue(int(elem.slice_b))
            self.pan_color.set_color(elem.bg_color)
            self.pan_gems.setCurrentText(elem.gems)
            self.pan_gem_type.setCurrentText(elem.gem_type)
            self.pan_shimmer.set_value(elem.shimmer)
        elif isinstance(elem, SpriteElement):
            self.sp_source.setCurrentText(elem.source)
            self._refill_panorama_combo(elem.sprite if elem.source == 'panorama' else None)
            self.sp_selector.set_value(elem.sprite if elem.source == 'sprite' else None)
            self.sp_scale.setCurrentText(elem.scale_mode)
            self.sp_sl.setValue(int(elem.slice_l))
            self.sp_sr.setValue(int(elem.slice_r))
            self.sp_st.setValue(int(elem.slice_t))
            self.sp_sb.setValue(int(elem.slice_b))
            self.sp_use_sub.setChecked(bool(elem.use_subrect))
            self.sp_sx.setValue(int(elem.sub_x))
            self.sp_sy.setValue(int(elem.sub_y))
            self.sp_sw.setValue(int(elem.sub_w))
            self.sp_sh.setValue(int(elem.sub_h))
            self.sp_fx.setChecked(bool(elem.flip_x))
            self.sp_fy.setChecked(bool(elem.flip_y))
        elif isinstance(elem, TextElement):
            self.txt_edit.setPlainText(elem.text)
            self.txt_font_mode.setCurrentText(elem.font_mode)
            self._refill_font_combo(elem.font_mode, elem.font)
            self._refill_color_combo(elem.font_mode, elem.font, elem.color)
            self.txt_color_expr.setText(elem.color_expr)
            self.txt_align.setCurrentText(elem.text_align)
            self.txt_wrap.setChecked(bool(elem.wrap))
            self.txt_spacing.setValue(int(elem.line_spacing))
        elif isinstance(elem, BarElement):
            self.bar_val.setText(elem.value_expr)
            self.bar_max.setText(elem.max_expr)
            self.bar_bg.set_value(elem.bg_sprite)
            self.bar_fill.set_value(elem.fill_sprite)
            self.bar_ox.setValue(int(elem.fill_offset_x))
            self.bar_oy.setValue(int(elem.fill_offset_y))
            self.bar_bg_col.set_color(elem.bg_color)
            self.bar_fill_col.set_color(elem.fill_color)
            self.bar_dir.setCurrentText(elem.direction)
        elif isinstance(elem, IconElement):
            self.ic_source.setCurrentText(elem.icon_source)
            self._refill_icon_nid_combo(elem.icon_source, elem.icon_nid)
            ix = elem.icon_index[0] if len(elem.icon_index) >= 1 else 0
            iy = elem.icon_index[1] if len(elem.icon_index) >= 2 else 0
            self.ic_x.setValue(int(ix))
            self.ic_y.setValue(int(iy))
            self.ic_expr.setText(elem.expr)
        elif isinstance(elem, PortraitElement):
            self.pt_source.setCurrentText(elem.portrait_source)
            self._refill_portrait_nid_combo(elem.portrait_source, elem.source_nid)
            self.pt_expr.setText(elem.expr)
            self.pt_mode.setCurrentText(elem.display_mode)
            self.pt_flip.setChecked(bool(elem.flip_x))
        elif isinstance(elem, SlotElement):
            self.slot_name.clear()
            target = self._screen.target if self._screen is not None else ''
            known = list(KNOWN_SLOTS.get(target, ()))
            if elem.slot_name and elem.slot_name not in known:
                known.insert(0, elem.slot_name)
            self.slot_name.addItems(known)
            self.slot_name.setCurrentText(elem.slot_name)
            self.slot_args.setText(elem.slot_args)
            self.slot_placeholder.setText(elem.placeholder_label)
        elif isinstance(elem, RepeaterElement):
            self.rep_items.setText(elem.items_expr)
            self.rep_item_var.setText(elem.item_var)
            self.rep_index_var.setText(elem.index_var)
            self.rep_max.setValue(int(elem.max_items))
        elif isinstance(elem, ButtonElement):
            self.btn_label.setText(elem.label)
            self.btn_font_mode.setCurrentText(elem.font_mode)
            self._refill_btn_font_combo(elem.font_mode, elem.font)
            self.btn_color.setText(elem.color)
            self.btn_focus_color.setText(elem.focus_color)
            self.btn_bg.set_value(elem.bg_sprite)
            self.btn_focus_bg.set_value(elem.focus_sprite)
            self.btn_gems.setCurrentText(elem.gems)
            self.btn_gem_type.setCurrentText(elem.gem_type)
            self.btn_action.setCurrentText(elem.action_type)
            self.btn_action_arg.setText(elem.action_arg)
            self.btn_action_val.setText(elem.action_value)
            self.btn_close.setChecked(bool(elem.close_on_action))
            self.btn_disabled.setText(elem.disabled_condition)
        elif isinstance(elem, MenuElement):
            self.mn_style.setCurrentText(elem.menu_style)
            self.mn_title.setText(elem.title)
            self.mn_items_expr.setText(elem.items_expr)
            self.mn_options.setPlainText('\n'.join(elem.options))
            self.mn_deco_mode.setCurrentText(elem.decoration_mode)
            self.mn_deco_expr.setText(elem.decorations_expr)
            self.mn_data_type.setCurrentText(elem.data_type)
            self.mn_orient.setCurrentText(elem.orientation)
            self.mn_cols.setValue(int(elem.columns))
            self.mn_rows.setValue(int(elem.rows))
            self.mn_row_w.setValue(int(elem.row_width))
            self.mn_bg.set_value(elem.bg_sprite)
            self.mn_res_var.setText(elem.result_var)
            self.mn_action.setCurrentText(elem.action_type)
            self.mn_action_arg.setText(elem.action_arg)
            self.mn_action_val.setText(elem.action_value)
            self.mn_close.setChecked(bool(elem.close_on_action))
        elif isinstance(elem, RadialMenuElement):
            self.rm_center.setText(elem.center_option)
            self.rm_items_expr.setText(elem.items_expr)
            self.rm_options.setPlainText('\n'.join(elem.ring_options))
            self.rm_rx.setValue(int(elem.radius_x))
            self.rm_ry.setValue(int(elem.radius_y))
            self.rm_res_var.setText(elem.result_var)
            self.rm_action.setCurrentText(elem.action_type)
            self.rm_action_arg.setText(elem.action_arg)
            self.rm_close.setChecked(bool(elem.close_on_action))
        elif isinstance(elem, BattlePreviewElement):
            self.bp_unit.setText(elem.unit_expr)
            self.bp_class.setText(elem.class_expr)
            self.bp_ox.setValue(int(elem.offset_x))
            self.bp_oy.setValue(int(elem.offset_y))
            self.bp_plat.setChecked(bool(elem.show_platform))

        self._update_element_enabled_states(elem)

    def _update_element_enabled_states(self, elem: UIElementPrefab) -> None:
        h_stretch = elem.h_align == 'stretch'
        v_stretch = elem.v_align == 'stretch'
        self.el_w.setEnabled(not h_stretch and elem.width_mode != 'auto')
        self.el_w_mode.setEnabled(not h_stretch)
        self.el_h.setEnabled(not v_stretch and elem.height_mode != 'auto')
        self.el_h_mode.setEnabled(not v_stretch)
        self.el_mr.setEnabled(h_stretch)
        self.el_mb.setEnabled(v_stretch)
        is_container = elem.element_type in CONTAINER_TYPES
        self.el_flow_box.setVisible(is_container)
        self.el_flow_box.setEnabled(is_container)
        has_flow = is_container and elem.layout_mode != 'none'
        is_grid = is_container and elem.layout_mode == 'grid'
        self.el_sp_x.setEnabled(has_flow)
        self.el_sp_y.setEnabled(has_flow)
        self.el_grid_cols.setEnabled(is_grid)
        self.el_cell_w.setEnabled(is_grid)
        self.el_cell_h.setEnabled(is_grid)

        if isinstance(elem, PanelElement):
            is_cs = elem.scale_mode == 'custom_slice'
            for sb in (self.pan_sl, self.pan_sr, self.pan_st, self.pan_sb):
                sb.setEnabled(is_cs)
            self.pan_gem_type.setEnabled(elem.gems != 'none')
        elif isinstance(elem, SpriteElement):
            is_pano = elem.source == 'panorama'
            self.sp_selector.setEnabled(not is_pano)
            self.sp_pano.setEnabled(is_pano)
            is_cs = elem.scale_mode == 'custom_slice'
            for sb in (self.sp_sl, self.sp_sr, self.sp_st, self.sp_sb):
                sb.setEnabled(is_cs)
            for sb in (self.sp_sx, self.sp_sy, self.sp_sw, self.sp_sh):
                sb.setEnabled(bool(elem.use_subrect))
        elif isinstance(elem, IconElement):
            is_expr = elem.icon_source == 'expr'
            is_sheet = elem.icon_source in ('icons16', 'icons32', 'icons80')
            self.ic_nid.setEnabled(not is_expr)
            self.ic_x.setEnabled(is_sheet)
            self.ic_y.setEnabled(is_sheet)
            self.ic_expr.setEnabled(is_expr)
        elif isinstance(elem, PortraitElement):
            needs_nid = elem.portrait_source in ('unit', 'portrait', 'faction')
            self.pt_nid.setEnabled(needs_nid)
            self.pt_expr.setEnabled(elem.portrait_source == 'expr')
        elif isinstance(elem, ButtonElement):
            has_arg = elem.action_type in ('call_event', 'open_screen', 'set_game_var')
            self.btn_action_arg.setEnabled(has_arg)
            self.btn_action_val.setEnabled(elem.action_type == 'set_game_var')
        elif isinstance(elem, MenuElement):
            is_visual = elem.menu_style == 'visual_choice'
            is_grid = elem.menu_style == 'grid_choice'
            self.mn_deco_mode.setEnabled(is_visual)
            self.mn_deco_expr.setEnabled(is_visual and elem.decoration_mode != 'none')
            self.mn_data_type.setEnabled(is_grid)
            self.mn_orient.setEnabled(is_grid)
            self.mn_cols.setEnabled(is_grid)
            has_arg = elem.action_type in ('call_event', 'open_screen', 'set_game_var')
            self.mn_action_arg.setEnabled(has_arg)
            self.mn_action_val.setEnabled(elem.action_type == 'set_game_var')
        elif isinstance(elem, RadialMenuElement):
            self.rm_action_arg.setEnabled(elem.action_type in ('call_event', 'open_screen', 'set_game_var'))

    def _refill_panorama_combo(self, current: Optional[str]) -> None:
        self.sp_pano.clear()
        self.sp_pano.addItem('')
        for nid in sorted(self._res.panoramas.keys()):
            self.sp_pano.addItem(nid)
        if current:
            self.sp_pano.setCurrentText(current)

    def _refill_font_combo(self, font_mode: str, current: Optional[str]) -> None:
        self.txt_font.clear()
        items = ui_assets.list_semantic_font_roles(self._res) if font_mode == 'role' else sorted(self._res.fonts.keys())
        self.txt_font.addItems(items)
        if current and current in items:
            self.txt_font.setCurrentText(current)

    def _refill_color_combo(self, font_mode: str, font_key: Optional[str], current: str) -> None:
        self.txt_color.clear()
        colors = ui_assets.list_colors_for_font(font_mode, font_key, self._res)
        for col in colors:
            self.txt_color.addItem('(Default)' if col == '' else col, col)
        idx = self.txt_color.findData(current or '')
        if idx >= 0:
            self.txt_color.setCurrentIndex(idx)

    def _refill_icon_nid_combo(self, source: str, current: Optional[str]) -> None:
        self.ic_nid.clear()
        self.ic_nid.addItem('(none)', None)
        catalog_map = {
            'icons16': self._res.icons16,
            'icons32': self._res.icons32,
            'icons80': self._res.icons80,
            'item': self._db.items,
            'skill': self._db.skills,
            'weapon': self._db.weapons,
            'affinity': self._db.affinities,
            'faction': self._db.factions,
        }
        cat = catalog_map.get(source)
        if cat is not None:
            for nid in sorted(cat.keys()):
                self.ic_nid.addItem(nid, nid)
        if current:
            idx = self.ic_nid.findData(current)
            if idx >= 0:
                self.ic_nid.setCurrentIndex(idx)

    def _refill_portrait_nid_combo(self, source: str, current: Optional[str]) -> None:
        self.pt_nid.clear()
        self.pt_nid.addItem('(none)', None)
        catalog_map = {
            'unit': self._db.units,
            'portrait': self._res.portraits,
            'faction': self._db.factions,
        }
        cat = catalog_map.get(source)
        if cat is not None:
            for nid in sorted(cat.keys()):
                self.pt_nid.addItem(nid, nid)
        if current:
            idx = self.pt_nid.findData(current)
            if idx >= 0:
                self.pt_nid.setCurrentIndex(idx)

    # ------------------------------------------------------------------
    # Handlers (user edits only)
    # ------------------------------------------------------------------
    def nid_done_editing(self) -> None:
        if self._loading or self._screen is None:
            return
        new_nid = self.screen_nid_box.edit.text().strip()
        if not new_nid or new_nid == self._screen.nid:
            return
        if self._attempt_change_nid is not None and not self._attempt_change_nid(self._screen.nid, new_nid):
            self._loading = True
            self.screen_nid_box.edit.setText(self._screen.nid)
            self._loading = False

    def _on_elem_nid_finished(self) -> None:
        if self._loading or self._screen is None or self._elem is None:
            return
        new_nid = self.el_nid.text().strip()
        old_nid = self._elem.nid
        if not new_nid or new_nid == old_nid:
            self._loading = True
            self.el_nid.setText(old_nid)
            self._loading = False
            return
        if self._screen.find_element(new_nid) is not None:
            self._loading = True
            self.el_nid.setText(old_nid)
            self._loading = False
            return
        self._elem.nid = new_nid
        self.element_nid_changed.emit(old_nid, new_nid)
        self.changed.emit(f'Rename element {old_nid}', True)

    def _commit_if_active(self, label: str) -> None:
        if not self._loading and self._screen is not None:
            self.changed.emit(label, True)

    def _set_scr(self, attr: str, value, label: str, commit_now: bool) -> None:
        if self._loading or self._screen is None:
            return
        if getattr(self._screen, attr) == value:
            return
        setattr(self._screen, attr, value)
        self.changed.emit(label, commit_now)

    def _set_scr_and_refresh_enabled(self, attr: str, value, label: str) -> None:
        if self._loading or self._screen is None:
            return
        setattr(self._screen, attr, value)
        self._update_screen_enabled_states(self._screen)
        self.changed.emit(label, True)

    def _set_el(self, attr: str, value, label: str, commit_now: bool) -> None:
        if self._loading or self._elem is None:
            return
        if getattr(self._elem, attr) == value:
            return
        setattr(self._elem, attr, value)
        self.changed.emit(label, commit_now)

    def _set_el_and_refresh_enabled(self, attr: str, value, label: str) -> None:
        if self._loading or self._elem is None:
            return
        setattr(self._elem, attr, value)
        self._update_element_enabled_states(self._elem)
        self.changed.emit(label, True)

    def _on_sprite_source_changed(self, value: str) -> None:
        if self._loading or not isinstance(self._elem, SpriteElement):
            return
        self._elem.source = value
        self._elem.sprite = None
        self._loading = True
        self._refill_panorama_combo(None)
        self.sp_selector.set_value(None)
        self._update_element_enabled_states(self._elem)
        self._loading = False
        self.changed.emit('Change sprite source', True)

    def _on_text_changed(self) -> None:
        if self._loading or not isinstance(self._elem, TextElement):
            return
        val = self.txt_edit.toPlainText()
        if self._elem.text == val:
            return
        self._elem.text = val
        self.changed.emit('Edit text', False)

    def _on_font_mode_changed(self, value: str) -> None:
        if self._loading or not isinstance(self._elem, TextElement):
            return
        self._elem.font_mode = value
        self._loading = True
        self._refill_font_combo(value, self._elem.font)
        if self.txt_font.count() > 0:
            self._elem.font = self.txt_font.currentText()
        self._refill_color_combo(value, self._elem.font, self._elem.color)
        self._loading = False
        self.changed.emit('Change font mode', True)

    def _on_font_changed(self, value: str) -> None:
        if self._loading or not isinstance(self._elem, TextElement):
            return
        self._elem.font = value or None
        self._loading = True
        self._refill_color_combo(self._elem.font_mode, self._elem.font, self._elem.color)
        self._loading = False
        self.changed.emit('Change font', True)

    def _on_color_changed(self) -> None:
        if self._loading or not isinstance(self._elem, TextElement):
            return
        self._elem.color = self.txt_color.currentData() or ''
        self.changed.emit('Change text palette', True)

    def _on_icon_source_changed(self, value: str) -> None:
        if self._loading or not isinstance(self._elem, IconElement):
            return
        self._elem.icon_source = value
        self._elem.icon_nid = None
        self._loading = True
        self._refill_icon_nid_combo(value, None)
        self._update_element_enabled_states(self._elem)
        self._loading = False
        self.changed.emit('Change icon source', True)

    def _on_icon_nid_changed(self) -> None:
        if self._loading or not isinstance(self._elem, IconElement):
            return
        self._elem.icon_nid = self.ic_nid.currentData()
        self.changed.emit('Change icon record', True)

    def _set_icon_index(self, axis: int, value: int, commit_now: bool) -> None:
        if self._loading or not isinstance(self._elem, IconElement):
            return
        idx = list(self._elem.icon_index)
        while len(idx) < 2:
            idx.append(0)
        if idx[axis] == value:
            return
        idx[axis] = value
        self._elem.icon_index = idx
        self.changed.emit('Edit icon index', commit_now)

    def _on_portrait_source_changed(self, value: str) -> None:
        if self._loading or not isinstance(self._elem, PortraitElement):
            return
        self._elem.portrait_source = value
        self._elem.source_nid = None
        self._loading = True
        self._refill_portrait_nid_combo(value, None)
        self._update_element_enabled_states(self._elem)
        self._loading = False
        self.changed.emit('Change portrait source', True)

    def _on_portrait_nid_changed(self) -> None:
        if self._loading or not isinstance(self._elem, PortraitElement):
            return
        self._elem.source_nid = self.pt_nid.currentData()
        self.changed.emit('Change portrait record', True)

    def _refill_btn_font_combo(self, font_mode: str, current: Optional[str]) -> None:
        self.btn_font.clear()
        items = ui_assets.list_semantic_font_roles(self._res) if font_mode == 'role' else sorted(self._res.fonts.keys())
        self.btn_font.addItems(items)
        if current and current in items:
            self.btn_font.setCurrentText(current)

    def _on_btn_font_mode_changed(self, value: str) -> None:
        if self._loading or not isinstance(self._elem, ButtonElement):
            return
        self._elem.font_mode = value
        self._loading = True
        self._refill_btn_font_combo(value, self._elem.font)
        if self.btn_font.count() > 0:
            self._elem.font = self.btn_font.currentText()
        self._loading = False
        self.changed.emit('Change button font mode', True)

    def _on_menu_options_changed(self) -> None:
        if self._loading or not isinstance(self._elem, MenuElement):
            return
        lines = [line for line in self.mn_options.toPlainText().splitlines() if line.strip()]
        if self._elem.options == lines:
            return
        self._elem.options = lines
        self.changed.emit('Edit menu options', False)

    def _on_radial_options_changed(self) -> None:
        if self._loading or not isinstance(self._elem, RadialMenuElement):
            return
        lines = [line for line in self.rm_options.toPlainText().splitlines() if line.strip()]
        if self._elem.ring_options == lines:
            return
        self._elem.ring_options = lines
        self.changed.emit('Edit radial options', False)

    # ------------------------------------------------------------------
    # Resolution overrides
    # ------------------------------------------------------------------
    def _refill_overrides_list(self, screen: UIScreenPrefab) -> None:
        self.scr_ov_list.clear()
        for ov in screen.resolution_overrides:
            self.scr_ov_list.addItem(ov.summary())

    def _update_override_buttons(self) -> None:
        has_sel = self.scr_ov_list.currentRow() >= 0
        self.ov_edit_btn.setEnabled(has_sel)
        self.ov_del_btn.setEnabled(has_sel)

    def add_override(self, override: UIResolutionOverride) -> None:
        if self._screen is None:
            return
        self._screen.resolution_overrides.append(override)
        self._loading = True
        self._refill_overrides_list(self._screen)
        self.scr_ov_list.setCurrentRow(len(self._screen.resolution_overrides) - 1)
        self._update_override_buttons()
        self._loading = False
        self.changed.emit('Add resolution override', True)

    def _add_override(self) -> None:
        if self._loading or self._screen is None:
            return
        dlg = _ResolutionOverrideDialog(self._screen, None, self)
        if dlg.exec_() == QDialog.Accepted:
            self.add_override(dlg.to_override())

    def _edit_override(self) -> None:
        if self._loading or self._screen is None:
            return
        row = self.scr_ov_list.currentRow()
        if row < 0 or row >= len(self._screen.resolution_overrides):
            return
        dlg = _ResolutionOverrideDialog(self._screen, self._screen.resolution_overrides[row], self)
        if dlg.exec_() == QDialog.Accepted:
            self._screen.resolution_overrides[row] = dlg.to_override()
            self._loading = True
            self._refill_overrides_list(self._screen)
            self.scr_ov_list.setCurrentRow(row)
            self._update_override_buttons()
            self._loading = False
            self.changed.emit('Edit resolution override', True)

    def _delete_override(self) -> None:
        if self._loading or self._screen is None:
            return
        row = self.scr_ov_list.currentRow()
        if row < 0 or row >= len(self._screen.resolution_overrides):
            return
        self._screen.resolution_overrides.pop(row)
        self._loading = True
        self._refill_overrides_list(self._screen)
        if self._screen.resolution_overrides:
            self.scr_ov_list.setCurrentRow(min(row, len(self._screen.resolution_overrides) - 1))
        self._update_override_buttons()
        self._loading = False
        self.changed.emit('Delete resolution override', True)
