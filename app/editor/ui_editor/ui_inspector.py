from __future__ import annotations

from typing import Any, Callable, Dict, Optional, Tuple

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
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
    QTabWidget,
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
    ICON_SOURCES,
    KNOWN_SLOTS,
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
    UI_ACTION_TYPES,
    BarElement,
    BattlePreviewElement,
    ButtonElement,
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
from app.editor.ui_editor.ui_widgets import (
    BAR_DATA_PRESETS,
    ICON_DATA_PRESETS,
    REPEATER_SOURCE_PRESETS,
    SLOT_DESCRIPTIONS,
    TEXT_DATA_PRESETS,
    AnchorPickerWidget,
    QuickAlignBar,
    SegmentedControl,
    attach_variable_picker,
    element_type_icon,
    humanize_target,
    lt_icon,
)
from app.extensions.custom_gui import ComboBox, Dialog, PropertyBox, QHLine
from app.utilities.typing import NID

_BOUNDS_LABELS = {
    'screen': 'Full Screen',
    'safe_area': 'Safe Area (Margin)',
    'map_viewport': 'Map Viewport',
}

_PANEL_SCALE_LABELS = {
    'slice9': '9-Slice (Auto)',
    'custom_slice': 'Custom 9-Slice',
    'stretch': 'Stretch',
}

_SPRITE_SCALE_LABELS = {
    'none': 'Original Size',
    'stretch': 'Stretch to Box',
    'contain': 'Fit (Keep Aspect)',
    'cover': 'Fill (Crop)',
    'tile': 'Tile',
    'slice9': '9-Slice',
    'custom_slice': 'Custom 9-Slice',
}

_SIZE_MODE_LABELS = {
    'px': 'px',
    'percent': '%',
    'auto': 'Auto',
    'fill': 'Fill',
}


def _wrap_scroll(widget: QWidget, parent: QWidget) -> QScrollArea:
    sc = QScrollArea(parent)
    sc.setWidgetResizable(True)
    sc.setFrameShape(QFrame.NoFrame)
    sc.setWidget(widget)
    return sc


def _spin(min_v: int, max_v: int, parent: QWidget) -> QSpinBox:
    sb = QSpinBox(parent)
    sb.setRange(min_v, max_v)
    return sb


def _opt_spin(min_v: int, max_v: int, parent: QWidget, zero_text: str = 'Auto') -> QSpinBox:
    sb = QSpinBox(parent)
    sb.setRange(min_v, max_v)
    sb.setSpecialValueText(zero_text)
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


def _fill_labeled_combo(combo: QComboBox, values, label_map: Dict[str, str]) -> None:
    combo.clear()
    for val in values:
        combo.addItem(label_map.get(val, val.replace('_', ' ').title()), val)


def _set_combo_data(combo: QComboBox, value: str) -> None:
    idx = combo.findData(value)
    if idx >= 0:
        combo.setCurrentIndex(idx)
    else:
        combo.setCurrentText(value)


def _set_form_row_visible(form: QFormLayout, field_widget: QWidget, visible: bool) -> None:
    field_widget.setVisible(visible)
    lbl = form.labelForField(field_widget)
    if lbl is not None:
        lbl.setVisible(visible)


def _convert_axis_for_anchor(
    obj_pos: int,
    obj_span: int,
    parent_start: int,
    parent_span: int,
    new_align: str,
) -> Tuple[int, Optional[int]]:
    if new_align == 'stretch':
        new_off = obj_pos - parent_start
        new_margin_end = (parent_start + parent_span) - (obj_pos + obj_span)
        return int(new_off), int(new_margin_end)
    if new_align == 'center':
        base = parent_start + (parent_span - obj_span) // 2
        return int(obj_pos - base), None
    if new_align in ('right', 'bottom'):
        base = parent_start + parent_span - obj_span
        return int(obj_pos - base), None
    return int(obj_pos - parent_start), None


class _AutoSizeStackedWidget(QStackedWidget):
    """QStackedWidget whose sizeHint tracks only the currently active page."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.currentChanged.connect(self._sync_sizes)

    def _sync_sizes(self, _idx: int = -1) -> None:
        cur = self.currentWidget()
        for i in range(self.count()):
            w = self.widget(i)
            if w is None:
                continue
            pol = w.sizePolicy()
            pol.setVerticalPolicy(pol.Preferred if w is cur else pol.Ignored)
            w.setSizePolicy(pol)
        self.updateGeometry()

    def sizeHint(self):
        cur = self.currentWidget()
        return cur.sizeHint() if cur is not None else super().sizeHint()

    def minimumSizeHint(self):
        cur = self.currentWidget()
        return cur.minimumSizeHint() if cur is not None else super().minimumSizeHint()


class _ResolutionOverrideDialog(Dialog):
    """LT-native Dialog for adding or editing a UIResolutionOverride breakpoint."""

    def __init__(
        self,
        screen: UIScreenPrefab,
        override: Optional[UIResolutionOverride] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle('Resolution Override')
        self.resize(380, 360)
        ov = override or UIResolutionOverride()

        root = QVBoxLayout(self)
        form = QFormLayout()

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

        self.target_combo = ComboBox(self)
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
        add_btn = QPushButton('Add Property', self)
        add_btn.setIcon(lt_icon('plus'))
        del_btn = QPushButton('Remove', self)
        del_btn.setIcon(lt_icon('x'))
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

        root.addWidget(self.buttonbox)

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
            combo = ComboBox(self.table)
            combo.addItems(choices)
            if value is not None and str(value) in choices:
                combo.setCurrentText(str(value))
            return combo
        return QLineEdit('' if value is None else str(value), self.table)

    def add_property_row(self, prop: str, value) -> int:
        row = self.table.rowCount()
        self.table.insertRow(row)
        p_combo = ComboBox(self.table)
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


class UIInspector(QWidget):
    """Lex Talionis native tabbed inspector (QTabWidget + QGroupBox + LT widgets)."""

    changed = pyqtSignal(str, bool)  # (history_label, commit_now)
    element_nid_changed = pyqtSignal(str, str)  # (old_nid, new_nid)
    align_requested = pyqtSignal(str)
    duplicate_requested = pyqtSignal()
    delete_requested = pyqtSignal()

    def __init__(
        self,
        db: Database = DB,
        resources: Resources = RESOURCES,
        attempt_change_nid: Optional[Callable[[NID, NID], bool]] = None,
        parent: Optional[QWidget] = None,
        context_provider: Optional[Callable[[], Any]] = None,
        layout_provider: Optional[Callable[[], Optional[Tuple[Tuple[int, int, int, int], Tuple[int, int, int, int]]]]] = None,
    ) -> None:
        super().__init__(parent)
        self._db = db
        self._res = resources
        self._attempt_change_nid = attempt_change_nid
        self._context_provider = context_provider
        self._layout_provider = layout_provider
        self._loading = False
        self._screen: Optional[UIScreenPrefab] = None
        self._elem: Optional[UIElementPrefab] = None

        self.setMinimumWidth(330)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self._stack = QStackedWidget(self)
        root.addWidget(self._stack)

        self._empty_page = QLabel('Select a screen or layer to edit its properties.', self._stack)
        self._empty_page.setAlignment(Qt.AlignCenter)
        self._empty_page.setWordWrap(True)
        self._stack.addWidget(self._empty_page)

        self._screen_page = self._build_screen_page()
        self._stack.addWidget(self._screen_page)

        self._elem_page = self._build_element_page()
        self._stack.addWidget(self._elem_page)

    # ------------------------------------------------------------------
    # Screen Page — QTabWidget: [ General | Layout | Overrides ]
    # ------------------------------------------------------------------
    def _build_screen_page(self) -> QWidget:
        page = QWidget(self._stack)
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)

        self.scr_tabs = QTabWidget(page)
        self.scr_tabs.setUsesScrollButtons(False)
        root.addWidget(self.scr_tabs)

        # --- Tab 1: General ---
        tab_gen = QWidget(self.scr_tabs)
        gen_lay = QVBoxLayout(tab_gen)

        general = QGroupBox('Screen', tab_gen)
        gf = QFormLayout(general)
        self.screen_nid_box = PropertyBox('Unique ID', NidLineEdit, general)
        self.screen_nid_box.edit.editingFinished.connect(self.nid_done_editing)
        gf.addRow(self.screen_nid_box)

        self.scr_name = QLineEdit(general)
        self.scr_name.setPlaceholderText('Display name')
        self.scr_name.textEdited.connect(lambda v: self._set_scr('name', v, 'Edit screen name', False))
        self.scr_name.editingFinished.connect(lambda: self._commit_if_active('Edit screen name'))
        gf.addRow('Display Name', self.scr_name)

        self.scr_target = ComboBox(general)
        for t in SCREEN_TARGETS:
            self.scr_target.addItem(humanize_target(t), t)
        self.scr_target.activated.connect(self._on_scr_target_changed)
        gf.addRow('Applies To', self.scr_target)

        self.scr_enabled = QCheckBox('Active in game (replace built-in UI)', general)
        self.scr_enabled.clicked.connect(lambda v: self._set_scr('enabled', bool(v), 'Toggle screen enabled', True))
        gf.addRow(self.scr_enabled)
        gen_lay.addWidget(general)

        self.scr_page_box = QGroupBox('Info Menu Page', tab_gen)
        pf = QFormLayout(self.scr_page_box)
        self.scr_page_id = QLineEdit(self.scr_page_box)
        self.scr_page_id.setPlaceholderText('Defaults to screen ID')
        self.scr_page_id.textEdited.connect(lambda v: self._set_scr('page_id', v.strip(), 'Edit page ID', False))
        self.scr_page_id.editingFinished.connect(lambda: self._commit_if_active('Edit page ID'))
        pf.addRow('Page ID', self.scr_page_id)

        self.scr_page_order = _spin(-100, 1000, self.scr_page_box)
        self.scr_page_order.valueChanged.connect(lambda v: self._set_scr('page_order', int(v), 'Edit page order', False))
        self.scr_page_order.editingFinished.connect(lambda: self._commit_if_active('Edit page order'))
        pf.addRow('Tab Order', self.scr_page_order)

        self.scr_page_logo = SpriteSelectorWidget(self._res, self.scr_page_box)
        self.scr_page_logo.value_changed.connect(lambda v, c: self._set_scr('page_logo', v or None, 'Edit page logo', c))
        pf.addRow('Header Logo', self.scr_page_logo)
        gen_lay.addWidget(self.scr_page_box)

        self.scr_interactive_box = QGroupBox('Window Behavior', tab_gen)
        iaf = QFormLayout(self.scr_interactive_box)
        self.scr_transparent = QCheckBox('Show game underneath (transparent)', self.scr_interactive_box)
        self.scr_transparent.clicked.connect(lambda v: self._set_scr('transparent', bool(v), 'Toggle transparent', True))
        iaf.addRow(self.scr_transparent)
        self.scr_allow_back = QCheckBox('Allow Back key to close', self.scr_interactive_box)
        self.scr_allow_back.clicked.connect(lambda v: self._set_scr('allow_back', bool(v), 'Toggle allow back', True))
        iaf.addRow(self.scr_allow_back)
        gen_lay.addWidget(self.scr_interactive_box)
        gen_lay.addStretch(1)
        self.scr_tabs.addTab(_wrap_scroll(tab_gen, self.scr_tabs), 'General')

        # --- Tab 2: Layout (Pixel-Art Direct first, Responsive collapsible below) ---
        tab_lay = QWidget(self.scr_tabs)
        lay_col = QVBoxLayout(tab_lay)

        geo_grp = QGroupBox('Position & Size (Pixels)', tab_lay)
        self._scr_pos_form = QFormLayout(geo_grp)

        self.scr_x = _spin(-2048, 2048, geo_grp)
        self.scr_y = _spin(-2048, 2048, geo_grp)
        self.scr_x.valueChanged.connect(lambda v: self._set_scr('x', int(v), 'Move screen', False))
        self.scr_y.valueChanged.connect(lambda v: self._set_scr('y', int(v), 'Move screen', False))
        self.scr_x.editingFinished.connect(lambda: self._commit_if_active('Move screen'))
        self.scr_y.editingFinished.connect(lambda: self._commit_if_active('Move screen'))
        self._scr_pos_form.addRow('Position', _pair_row(geo_grp, 'X', self.scr_x, 'Y', self.scr_y))

        self.scr_w = _spin(1, 4096, geo_grp)
        self.scr_w_mode = ComboBox(geo_grp)
        _fill_labeled_combo(self.scr_w_mode, SCREEN_SIZE_MODES, _SIZE_MODE_LABELS)
        self.scr_w.valueChanged.connect(lambda v: self._set_scr('width', int(v), 'Resize screen', False))
        self.scr_w.editingFinished.connect(lambda: self._commit_if_active('Resize screen'))
        self.scr_w_mode.activated.connect(lambda: self._set_scr_and_refresh_enabled('width_mode', self.scr_w_mode.currentData(), 'Change screen width mode'))
        self._scr_w_row = _pair_row(geo_grp, '', self.scr_w, '', self.scr_w_mode)
        self._scr_pos_form.addRow('Width', self._scr_w_row)

        self.scr_h = _spin(1, 4096, geo_grp)
        self.scr_h_mode = ComboBox(geo_grp)
        _fill_labeled_combo(self.scr_h_mode, SCREEN_SIZE_MODES, _SIZE_MODE_LABELS)
        self.scr_h.valueChanged.connect(lambda v: self._set_scr('height', int(v), 'Resize screen', False))
        self.scr_h.editingFinished.connect(lambda: self._commit_if_active('Resize screen'))
        self.scr_h_mode.activated.connect(lambda: self._set_scr_and_refresh_enabled('height_mode', self.scr_h_mode.currentData(), 'Change screen height mode'))
        self._scr_h_row = _pair_row(geo_grp, '', self.scr_h, '', self.scr_h_mode)
        self._scr_pos_form.addRow('Height', self._scr_h_row)

        self.scr_mr = _spin(-2048, 2048, geo_grp)
        self.scr_mb = _spin(-2048, 2048, geo_grp)
        self.scr_mr.valueChanged.connect(lambda v: self._set_scr('margin_right', int(v), 'Edit screen margins', False))
        self.scr_mb.valueChanged.connect(lambda v: self._set_scr('margin_bottom', int(v), 'Edit screen margins', False))
        self.scr_mr.editingFinished.connect(lambda: self._commit_if_active('Edit screen margins'))
        self.scr_mb.editingFinished.connect(lambda: self._commit_if_active('Edit screen margins'))
        self._scr_margin_row = _pair_row(geo_grp, 'Right', self.scr_mr, 'Bottom', self.scr_mb)
        self._scr_pos_form.addRow('Stretch Inset', self._scr_margin_row)

        scr_align_bar = QuickAlignBar(geo_grp)
        scr_align_bar.align_requested.connect(self.align_requested.emit)
        self._scr_pos_form.addRow('Quick Align', scr_align_bar)

        self._scr_resp_row = QWidget(geo_grp)
        scr_resp_l = QHBoxLayout(self._scr_resp_row)
        scr_resp_l.setContentsMargins(0, 0, 0, 0)
        self.scr_resp_lbl = QLabel('', self._scr_resp_row)
        scr_resp_l.addWidget(self.scr_resp_lbl, 1)
        scr_fix_btn = QPushButton('Convert to Fixed px', self._scr_resp_row)
        scr_fix_btn.setToolTip('Convert anchors/stretch to simple left/top pixel coordinates preserving visual position')
        scr_fix_btn.clicked.connect(self.convert_screen_to_fixed_pixels)
        scr_resp_l.addWidget(scr_fix_btn)
        self._scr_pos_form.addRow(self._scr_resp_row)
        lay_col.addWidget(geo_grp)

        self.scr_resp_toggle = QCheckBox('Show Responsive & Auto-Layout (Advanced)', tab_lay)
        lay_col.addWidget(self.scr_resp_toggle)

        self._scr_resp_panel = QWidget(tab_lay)
        scr_rp_lay = QVBoxLayout(self._scr_resp_panel)
        scr_rp_lay.setContentsMargins(0, 0, 0, 0)

        anc_grp = QGroupBox('Anchor & Bounds', self._scr_resp_panel)
        anc_lay = QVBoxLayout(anc_grp)
        self.scr_anchor = AnchorPickerWidget(anc_grp)
        self.scr_anchor.anchor_changed.connect(self._on_scr_anchor_changed)
        anc_lay.addWidget(self.scr_anchor)
        anc_form = QFormLayout()
        self.scr_bounds = ComboBox(anc_grp)
        _fill_labeled_combo(self.scr_bounds, BOUNDS_MODES, _BOUNDS_LABELS)
        self.scr_bounds.activated.connect(lambda: self._set_scr('bounds_mode', self.scr_bounds.currentData(), 'Change bounds mode', True))
        anc_form.addRow('Anchor To', self.scr_bounds)
        self.scr_px = _spin(0, 512, anc_grp)
        self.scr_py = _spin(0, 512, anc_grp)
        self.scr_px.valueChanged.connect(lambda v: self._set_scr('pad_x', int(v), 'Edit screen padding', False))
        self.scr_py.valueChanged.connect(lambda v: self._set_scr('pad_y', int(v), 'Edit screen padding', False))
        self.scr_px.editingFinished.connect(lambda: self._commit_if_active('Edit screen padding'))
        self.scr_py.editingFinished.connect(lambda: self._commit_if_active('Edit screen padding'))
        anc_form.addRow('Padding', _pair_row(anc_grp, 'X', self.scr_px, 'Y', self.scr_py))
        anc_lay.addLayout(anc_form)
        scr_rp_lay.addWidget(anc_grp)

        flow_grp = QGroupBox('Child Layout', self._scr_resp_panel)
        flow_v = QVBoxLayout(flow_grp)
        self.scr_layout_seg = SegmentedControl(
            [('none', 'Free'), ('list_v', 'Vertical'), ('list_h', 'Horizontal'), ('grid', 'Grid')],
            flow_grp,
        )
        self.scr_layout_seg.value_changed.connect(lambda v: self._set_scr_and_refresh_enabled('layout_mode', v, 'Change screen layout mode'))
        flow_v.addWidget(self.scr_layout_seg)

        self._scr_flow_form = QFormLayout()
        flow_v.addLayout(self._scr_flow_form)

        self.scr_sp_x = _spin(-256, 256, flow_grp)
        self.scr_sp_y = _spin(-256, 256, flow_grp)
        self.scr_sp_x.valueChanged.connect(lambda v: self._set_scr('spacing_x', int(v), 'Edit spacing', False))
        self.scr_sp_y.valueChanged.connect(lambda v: self._set_scr('spacing_y', int(v), 'Edit spacing', False))
        self.scr_sp_x.editingFinished.connect(lambda: self._commit_if_active('Edit spacing'))
        self.scr_sp_y.editingFinished.connect(lambda: self._commit_if_active('Edit spacing'))
        self._scr_sp_row = _pair_row(flow_grp, 'X', self.scr_sp_x, 'Y', self.scr_sp_y)
        self._scr_flow_form.addRow('Gap', self._scr_sp_row)

        self.scr_grid_cols = _opt_spin(0, 64, flow_grp, 'Auto')
        self.scr_grid_cols.valueChanged.connect(lambda v: self._set_scr('grid_columns', int(v), 'Edit grid columns', False))
        self.scr_grid_cols.editingFinished.connect(lambda: self._commit_if_active('Edit grid columns'))
        self._scr_flow_form.addRow('Columns', self.scr_grid_cols)

        self.scr_cell_w = _opt_spin(0, 1024, flow_grp, 'Auto')
        self.scr_cell_h = _opt_spin(0, 1024, flow_grp, 'Auto')
        self.scr_cell_w.valueChanged.connect(lambda v: self._set_scr('grid_cell_w', int(v), 'Edit grid cell size', False))
        self.scr_cell_h.valueChanged.connect(lambda v: self._set_scr('grid_cell_h', int(v), 'Edit grid cell size', False))
        self.scr_cell_w.editingFinished.connect(lambda: self._commit_if_active('Edit grid cell size'))
        self.scr_cell_h.editingFinished.connect(lambda: self._commit_if_active('Edit grid cell size'))
        self._scr_cell_row = _pair_row(flow_grp, 'W', self.scr_cell_w, 'H', self.scr_cell_h)
        self._scr_flow_form.addRow('Cell Size', self._scr_cell_row)
        scr_rp_lay.addWidget(flow_grp)

        self.scr_resp_toggle.toggled.connect(self._scr_resp_panel.setVisible)
        self._scr_resp_panel.setVisible(False)
        lay_col.addWidget(self._scr_resp_panel)
        lay_col.addStretch(1)
        self.scr_tabs.addTab(_wrap_scroll(tab_lay, self.scr_tabs), 'Layout')

        # --- Tab 3: Overrides & Advanced ---
        tab_ov = QWidget(self.scr_tabs)
        ov_col = QVBoxLayout(tab_ov)

        adv_grp = QGroupBox('Condition & Metadata', tab_ov)
        af = QFormLayout(adv_grp)
        self.scr_condition = QLineEdit(adv_grp)
        self.scr_condition.setPlaceholderText('Optional Python condition')
        self.scr_condition.textEdited.connect(lambda v: self._set_scr('condition', v, 'Edit screen condition', False))
        self.scr_condition.editingFinished.connect(lambda: self._commit_if_active('Edit screen condition'))
        af.addRow(
            'Show If',
            attach_variable_picker(
                adv_grp, self.scr_condition, self._context_provider, as_template=False,
                on_inserted=lambda: self._set_scr('condition', self.scr_condition.text(), 'Edit screen condition', True),
            ),
        )

        self.scr_desc = QLineEdit(adv_grp)
        self.scr_desc.setPlaceholderText('Notes')
        self.scr_desc.textEdited.connect(lambda v: self._set_scr('desc', v, 'Edit screen description', False))
        self.scr_desc.editingFinished.connect(lambda: self._commit_if_active('Edit screen description'))
        af.addRow('Notes', self.scr_desc)

        self.scr_dw = _spin(32, 4096, adv_grp)
        self.scr_dh = _spin(32, 4096, adv_grp)
        self.scr_dw.valueChanged.connect(lambda v: self._set_scr('design_width', int(v), 'Edit design resolution', False))
        self.scr_dh.valueChanged.connect(lambda v: self._set_scr('design_height', int(v), 'Edit design resolution', False))
        self.scr_dw.editingFinished.connect(lambda: self._commit_if_active('Edit design resolution'))
        self.scr_dh.editingFinished.connect(lambda: self._commit_if_active('Edit design resolution'))
        af.addRow('Design Size', _pair_row(adv_grp, 'W', self.scr_dw, 'H', self.scr_dh))
        ov_col.addWidget(adv_grp)

        ov_grp = QGroupBox('Resolution Overrides', tab_ov)
        ov_lay = QVBoxLayout(ov_grp)
        self.scr_ov_list = QListWidget(ov_grp)
        self.scr_ov_list.setMaximumHeight(120)
        self.scr_ov_list.itemDoubleClicked.connect(lambda _item: self._edit_override())
        self.scr_ov_list.currentRowChanged.connect(lambda _r: self._update_override_buttons())
        ov_lay.addWidget(self.scr_ov_list)

        ov_btns = QHBoxLayout()
        self.ov_add_btn = QPushButton('Add', ov_grp)
        self.ov_add_btn.setIcon(lt_icon('plus'))
        self.ov_edit_btn = QPushButton('Edit', ov_grp)
        self.ov_edit_btn.setIcon(lt_icon('edit'))
        self.ov_del_btn = QPushButton('Remove', ov_grp)
        self.ov_del_btn.setIcon(lt_icon('x'))
        self.ov_add_btn.clicked.connect(self._add_override)
        self.ov_edit_btn.clicked.connect(self._edit_override)
        self.ov_del_btn.clicked.connect(self._delete_override)
        ov_btns.addWidget(self.ov_add_btn)
        ov_btns.addWidget(self.ov_edit_btn)
        ov_btns.addWidget(self.ov_del_btn)
        ov_lay.addLayout(ov_btns)
        ov_col.addWidget(ov_grp)
        ov_col.addStretch(1)
        self.scr_tabs.addTab(_wrap_scroll(tab_ov, self.scr_tabs), 'Overrides')

        return page

    # ------------------------------------------------------------------
    # Element Page — Compact LT Header + QTabWidget: [ Properties | Layout | Advanced ]
    # ------------------------------------------------------------------
    def _build_element_page(self) -> QWidget:
        page = QWidget(self._stack)
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(4)

        # Native header row (no webby card styling)
        hdr = QWidget(page)
        hdr_lay = QVBoxLayout(hdr)
        hdr_lay.setContentsMargins(4, 2, 4, 2)
        hdr_lay.setSpacing(4)

        top_row = QHBoxLayout()
        top_row.setSpacing(4)
        self.el_icon_lbl = QLabel(hdr)
        self.el_icon_lbl.setFixedSize(16, 16)
        top_row.addWidget(self.el_icon_lbl)

        self.el_type_label = QLabel('', hdr)
        top_row.addWidget(self.el_type_label, 1)

        self.el_visible = QCheckBox('Visible', hdr)
        self.el_visible.clicked.connect(lambda v: self._set_el('visible', bool(v), 'Toggle visibility', True))
        top_row.addWidget(self.el_visible)

        dup_btn = QPushButton(hdr)
        dup_btn.setIcon(lt_icon('duplicate'))
        dup_btn.setMaximumWidth(28)
        dup_btn.setToolTip('Duplicate layer (Ctrl+D)')
        dup_btn.clicked.connect(self.duplicate_requested.emit)
        top_row.addWidget(dup_btn)

        del_btn = QPushButton(hdr)
        del_btn.setIcon(lt_icon('x'))
        del_btn.setMaximumWidth(28)
        del_btn.setToolTip('Delete layer (Del)')
        del_btn.clicked.connect(self.delete_requested.emit)
        top_row.addWidget(del_btn)
        hdr_lay.addLayout(top_row)

        id_row = QHBoxLayout()
        id_row.setSpacing(6)
        id_row.addWidget(QLabel('ID:', hdr))
        self.el_nid = QLineEdit(hdr)
        self.el_nid.editingFinished.connect(self._on_elem_nid_finished)
        id_row.addWidget(self.el_nid, 1)
        hdr_lay.addLayout(id_row)
        root.addWidget(hdr)

        self.el_error_label = QLabel('', page)
        self.el_error_label.setWordWrap(True)
        self.el_error_label.setStyleSheet('color: #ff6b6b;')
        self.el_error_label.hide()
        root.addWidget(self.el_error_label)

        root.addWidget(QHLine())

        self.el_tabs = QTabWidget(page)
        self.el_tabs.setUsesScrollButtons(False)
        root.addWidget(self.el_tabs, 1)

        # --- Tab 1: Properties (Content & Style) ---
        tab_props = QWidget(self.el_tabs)
        props_lay = QVBoxLayout(tab_props)
        self._type_stack = _AutoSizeStackedWidget(tab_props)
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
        props_lay.addWidget(self._type_stack)
        props_lay.addStretch(1)
        self.el_tabs.addTab(_wrap_scroll(tab_props, self.el_tabs), 'Properties')

        # --- Tab 2: Layout (Pixel-Art Direct first, Responsive collapsible below) ---
        tab_lay = QWidget(self.el_tabs)
        lay_col = QVBoxLayout(tab_lay)

        geo_grp = QGroupBox('Position & Size (Pixels)', tab_lay)
        self._el_pos_form = QFormLayout(geo_grp)

        self.el_x = _spin(-2048, 2048, geo_grp)
        self.el_y = _spin(-2048, 2048, geo_grp)
        self.el_x.valueChanged.connect(lambda v: self._set_el('x', int(v), 'Move element', False))
        self.el_y.valueChanged.connect(lambda v: self._set_el('y', int(v), 'Move element', False))
        self.el_x.editingFinished.connect(lambda: self._commit_if_active('Move element'))
        self.el_y.editingFinished.connect(lambda: self._commit_if_active('Move element'))
        self._el_pos_form.addRow('Position', _pair_row(geo_grp, 'X', self.el_x, 'Y', self.el_y))

        self.el_w = _spin(0, 4096, geo_grp)
        self.el_w_mode = ComboBox(geo_grp)
        _fill_labeled_combo(self.el_w_mode, SIZE_MODES, _SIZE_MODE_LABELS)
        self.el_w.valueChanged.connect(lambda v: self._set_el('width', int(v), 'Resize element', False))
        self.el_w.editingFinished.connect(lambda: self._commit_if_active('Resize element'))
        self.el_w_mode.activated.connect(lambda: self._set_el_and_refresh_enabled('width_mode', self.el_w_mode.currentData(), 'Change width mode'))
        self._el_w_row = _pair_row(geo_grp, '', self.el_w, '', self.el_w_mode)
        self._el_pos_form.addRow('Width', self._el_w_row)

        self.el_h = _spin(0, 4096, geo_grp)
        self.el_h_mode = ComboBox(geo_grp)
        _fill_labeled_combo(self.el_h_mode, SIZE_MODES, _SIZE_MODE_LABELS)
        self.el_h.valueChanged.connect(lambda v: self._set_el('height', int(v), 'Resize element', False))
        self.el_h.editingFinished.connect(lambda: self._commit_if_active('Resize element'))
        self.el_h_mode.activated.connect(lambda: self._set_el_and_refresh_enabled('height_mode', self.el_h_mode.currentData(), 'Change height mode'))
        self._el_h_row = _pair_row(geo_grp, '', self.el_h, '', self.el_h_mode)
        self._el_pos_form.addRow('Height', self._el_h_row)

        self.el_mr = _spin(-2048, 2048, geo_grp)
        self.el_mb = _spin(-2048, 2048, geo_grp)
        self.el_mr.valueChanged.connect(lambda v: self._set_el('margin_right', int(v), 'Edit margins', False))
        self.el_mb.valueChanged.connect(lambda v: self._set_el('margin_bottom', int(v), 'Edit margins', False))
        self.el_mr.editingFinished.connect(lambda: self._commit_if_active('Edit margins'))
        self.el_mb.editingFinished.connect(lambda: self._commit_if_active('Edit margins'))
        self._el_margin_row = _pair_row(geo_grp, 'Right', self.el_mr, 'Bottom', self.el_mb)
        self._el_pos_form.addRow('Stretch Inset', self._el_margin_row)

        el_align_bar = QuickAlignBar(geo_grp)
        el_align_bar.align_requested.connect(self.align_requested.emit)
        self._el_pos_form.addRow('Quick Align', el_align_bar)

        self._el_resp_row = QWidget(geo_grp)
        el_resp_l = QHBoxLayout(self._el_resp_row)
        el_resp_l.setContentsMargins(0, 0, 0, 0)
        self.el_resp_lbl = QLabel('', self._el_resp_row)
        el_resp_l.addWidget(self.el_resp_lbl, 1)
        el_fix_btn = QPushButton('Convert to Fixed px', self._el_resp_row)
        el_fix_btn.setToolTip('Convert anchors/stretch to simple left/top pixel coordinates preserving visual position')
        el_fix_btn.clicked.connect(self.convert_element_to_fixed_pixels)
        el_resp_l.addWidget(el_fix_btn)
        self._el_pos_form.addRow(self._el_resp_row)
        lay_col.addWidget(geo_grp)

        self.el_resp_toggle = QCheckBox('Show Responsive & Auto-Layout (Advanced)', tab_lay)
        lay_col.addWidget(self.el_resp_toggle)

        self._el_resp_panel = QWidget(tab_lay)
        el_rp_lay = QVBoxLayout(self._el_resp_panel)
        el_rp_lay.setContentsMargins(0, 0, 0, 0)

        anc_grp = QGroupBox('Anchor & Padding', self._el_resp_panel)
        anc_lay = QVBoxLayout(anc_grp)
        self.el_anchor = AnchorPickerWidget(anc_grp)
        self.el_anchor.anchor_changed.connect(self._on_el_anchor_changed)
        anc_lay.addWidget(self.el_anchor)
        self._el_pad_form = QFormLayout()
        self.el_px = _spin(0, 512, anc_grp)
        self.el_py = _spin(0, 512, anc_grp)
        self.el_px.valueChanged.connect(lambda v: self._set_el('pad_x', int(v), 'Edit padding', False))
        self.el_py.valueChanged.connect(lambda v: self._set_el('pad_y', int(v), 'Edit padding', False))
        self.el_px.editingFinished.connect(lambda: self._commit_if_active('Edit padding'))
        self.el_py.editingFinished.connect(lambda: self._commit_if_active('Edit padding'))
        self._el_pad_row = _pair_row(anc_grp, 'X', self.el_px, 'Y', self.el_py)
        self._el_pad_form.addRow('Inner Padding', self._el_pad_row)
        anc_lay.addLayout(self._el_pad_form)
        el_rp_lay.addWidget(anc_grp)

        self.el_flow_grp = QGroupBox('Child Layout', self._el_resp_panel)
        flow_v = QVBoxLayout(self.el_flow_grp)
        self.el_layout_seg = SegmentedControl(
            [('none', 'Free'), ('list_v', 'Vertical'), ('list_h', 'Horizontal'), ('grid', 'Grid')],
            self.el_flow_grp,
        )
        self.el_layout_seg.value_changed.connect(lambda v: self._set_el_and_refresh_enabled('layout_mode', v, 'Change layout mode'))
        flow_v.addWidget(self.el_layout_seg)

        self._el_flow_form = QFormLayout()
        flow_v.addLayout(self._el_flow_form)

        self.el_sp_x = _spin(-256, 256, self.el_flow_grp)
        self.el_sp_y = _spin(-256, 256, self.el_flow_grp)
        self.el_sp_x.valueChanged.connect(lambda v: self._set_el('spacing_x', int(v), 'Edit spacing', False))
        self.el_sp_y.valueChanged.connect(lambda v: self._set_el('spacing_y', int(v), 'Edit spacing', False))
        self.el_sp_x.editingFinished.connect(lambda: self._commit_if_active('Edit spacing'))
        self.el_sp_y.editingFinished.connect(lambda: self._commit_if_active('Edit spacing'))
        self._el_sp_row = _pair_row(self.el_flow_grp, 'X', self.el_sp_x, 'Y', self.el_sp_y)
        self._el_flow_form.addRow('Gap', self._el_sp_row)

        self.el_grid_cols = _opt_spin(0, 64, self.el_flow_grp, 'Auto')
        self.el_grid_cols.valueChanged.connect(lambda v: self._set_el('grid_columns', int(v), 'Edit grid columns', False))
        self.el_grid_cols.editingFinished.connect(lambda: self._commit_if_active('Edit grid columns'))
        self._el_flow_form.addRow('Columns', self.el_grid_cols)

        self.el_cell_w = _opt_spin(0, 1024, self.el_flow_grp, 'Auto')
        self.el_cell_h = _opt_spin(0, 1024, self.el_flow_grp, 'Auto')
        self.el_cell_w.valueChanged.connect(lambda v: self._set_el('grid_cell_w', int(v), 'Edit grid cell size', False))
        self.el_cell_h.valueChanged.connect(lambda v: self._set_el('grid_cell_h', int(v), 'Edit grid cell size', False))
        self.el_cell_w.editingFinished.connect(lambda: self._commit_if_active('Edit grid cell size'))
        self.el_cell_h.editingFinished.connect(lambda: self._commit_if_active('Edit grid cell size'))
        self._el_cell_row = _pair_row(self.el_flow_grp, 'W', self.el_cell_w, 'H', self.el_cell_h)
        self._el_flow_form.addRow('Cell Size', self._el_cell_row)
        el_rp_lay.addWidget(self.el_flow_grp)

        self.el_resp_toggle.toggled.connect(self._el_resp_panel.setVisible)
        self._el_resp_panel.setVisible(False)
        lay_col.addWidget(self._el_resp_panel)
        lay_col.addStretch(1)
        self.el_tabs.addTab(_wrap_scroll(tab_lay, self.el_tabs), 'Layout')

        # --- Tab 3: Advanced ---
        tab_adv = QWidget(self.el_tabs)
        adv_col = QVBoxLayout(tab_adv)
        adv_grp = QGroupBox('Dynamic & Behavior', tab_adv)
        self._el_adv_form = QFormLayout(adv_grp)

        self.el_opacity = QDoubleSpinBox(adv_grp)
        self.el_opacity.setRange(0.0, 1.0)
        self.el_opacity.setSingleStep(0.05)
        self.el_opacity.setDecimals(2)
        self.el_opacity.valueChanged.connect(lambda v: self._set_el('opacity', float(v), 'Edit opacity', False))
        self.el_opacity.editingFinished.connect(lambda: self._commit_if_active('Edit opacity'))
        self._el_adv_form.addRow('Opacity', self.el_opacity)

        self.el_condition = QLineEdit(adv_grp)
        self.el_condition.setPlaceholderText('e.g. current_hp is not None')
        self.el_condition.textEdited.connect(lambda v: self._set_el('condition', v, 'Edit condition', False))
        self.el_condition.editingFinished.connect(lambda: self._commit_if_active('Edit condition'))
        self._el_adv_form.addRow(
            'Show If',
            attach_variable_picker(
                adv_grp, self.el_condition, self._context_provider, as_template=False,
                on_inserted=lambda: self._set_el('condition', self.el_condition.text(), 'Edit condition', True),
            ),
        )

        self.el_help = QLineEdit(adv_grp)
        self.el_help.setPlaceholderText('R-button Info tooltip text (optional)')
        self.el_help.textEdited.connect(lambda v: self._set_el('help_text', v, 'Edit help text', False))
        self.el_help.editingFinished.connect(lambda: self._commit_if_active('Edit help text'))
        self._el_adv_form.addRow(
            'Info Tooltip',
            attach_variable_picker(
                adv_grp, self.el_help, self._context_provider, as_template=True,
                on_inserted=lambda: self._set_el('help_text', self.el_help.text(), 'Edit help text', True),
            ),
        )

        self.el_pos_unit = ComboBox(adv_grp)
        _fill_labeled_combo(self.el_pos_unit, POS_UNITS, {'px': 'Pixels (px)', 'percent': 'Percent (%)'})
        self.el_pos_unit.activated.connect(lambda: self._set_el('pos_unit', self.el_pos_unit.currentData(), 'Change position unit', True))
        self._el_adv_form.addRow('Position Unit', self.el_pos_unit)

        self.txt_color_expr = QLineEdit(adv_grp)
        self.txt_color_expr.setPlaceholderText("e.g. stat_color(entry['nid'])")
        self.txt_color_expr.textEdited.connect(lambda v: self._set_el('color_expr', v, 'Edit color expr', False))
        self.txt_color_expr.editingFinished.connect(lambda: self._commit_if_active('Edit color expr'))
        self._txt_color_expr_wrap = attach_variable_picker(
            adv_grp, self.txt_color_expr, self._context_provider, as_template=False,
            on_inserted=lambda: self._set_el('color_expr', self.txt_color_expr.text(), 'Edit color expr', True),
        )
        self._el_adv_form.addRow('Dynamic Color', self._txt_color_expr_wrap)

        adv_col.addWidget(adv_grp)
        adv_col.addStretch(1)
        self.el_tabs.addTab(_wrap_scroll(tab_adv, self.el_tabs), 'Advanced')

        return page

    # ------------------------------------------------------------------
    # Per-Type Content Builders (Native QGroupBox + QFormLayout)
    # ------------------------------------------------------------------
    def _build_panel_props(self) -> QWidget:
        box = QGroupBox('Panel', self._type_stack)
        f = QFormLayout(box)
        self._pan_form = f

        self.pan_sprite = SpriteSelectorWidget(self._res, box)
        self.pan_sprite.value_changed.connect(lambda v, c: self._set_el('sprite', v or None, 'Edit panel sprite', c))
        f.addRow('Background', self.pan_sprite)

        self.pan_scale = ComboBox(box)
        _fill_labeled_combo(self.pan_scale, PANEL_SCALE_MODES, _PANEL_SCALE_LABELS)
        self.pan_scale.activated.connect(lambda: self._set_el_and_refresh_enabled('scale_mode', self.pan_scale.currentData(), 'Change panel scale'))
        f.addRow('Style', self.pan_scale)

        self.pan_sl = _spin(0, 1024, box)
        self.pan_sr = _spin(0, 1024, box)
        self.pan_st = _spin(0, 1024, box)
        self.pan_sb = _spin(0, 1024, box)
        for attr, sb in (('slice_l', self.pan_sl), ('slice_r', self.pan_sr), ('slice_t', self.pan_st), ('slice_b', self.pan_sb)):
            sb.valueChanged.connect(lambda v, a=attr: self._set_el(a, int(v), 'Edit custom slice', False))
            sb.editingFinished.connect(lambda: self._commit_if_active('Edit custom slice'))
        self._pan_slice_row = _quad_row(box, ('L', self.pan_sl), ('R', self.pan_sr), ('T', self.pan_st), ('B', self.pan_sb))
        f.addRow('Slice Borders', self._pan_slice_row)

        self.pan_color = ColorButton(box)
        self.pan_color.color_changed.connect(lambda v: self._set_el('bg_color', v, 'Edit panel color', True))
        f.addRow('Fill Color', self.pan_color)

        self.pan_gems = ComboBox(box)
        self.pan_gems.addItems(GEM_MODES)
        self.pan_gems.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('gems', v, 'Change panel gems'))
        self.pan_gem_type = ComboBox(box)
        self.pan_gem_type.addItems(GEM_TYPES)
        self.pan_gem_type.activated[str].connect(lambda v: self._set_el('gem_type', v, 'Change gem type', True))
        f.addRow('Ornate Gems', _pair_row(box, '', self.pan_gems, '', self.pan_gem_type))

        self.pan_shimmer = SpriteSelectorWidget(self._res, box)
        self.pan_shimmer.value_changed.connect(lambda v, c: self._set_el('shimmer', v, 'Edit panel shimmer', c))
        f.addRow('Corner Detail', self.pan_shimmer)
        return box

    def _build_sprite_props(self) -> QWidget:
        box = QGroupBox('Sprite', self._type_stack)
        f = QFormLayout(box)
        self._sp_form = f

        self.sp_source = ComboBox(box)
        _fill_labeled_combo(self.sp_source, SPRITE_SOURCES, {'sprite': 'UI Sprite', 'panorama': 'Panorama'})
        self.sp_source.activated.connect(lambda: self._on_sprite_source_changed(self.sp_source.currentData()))
        f.addRow('Source', self.sp_source)

        self.sp_selector = SpriteSelectorWidget(self._res, box)
        self.sp_selector.value_changed.connect(lambda v, c: self._set_el('sprite', v or None, 'Edit sprite', c))
        f.addRow('Sprite', self.sp_selector)

        self.sp_pano = ComboBox(box)
        self.sp_pano.activated[str].connect(lambda v: self._set_el('sprite', v or None, 'Edit panorama', True))
        f.addRow('Panorama', self.sp_pano)

        self.sp_scale = ComboBox(box)
        _fill_labeled_combo(self.sp_scale, SPRITE_SCALE_MODES, _SPRITE_SCALE_LABELS)
        self.sp_scale.activated.connect(lambda: self._set_el_and_refresh_enabled('scale_mode', self.sp_scale.currentData(), 'Change sprite scale'))
        f.addRow('Scaling', self.sp_scale)

        self.sp_sl = _spin(0, 1024, box)
        self.sp_sr = _spin(0, 1024, box)
        self.sp_st = _spin(0, 1024, box)
        self.sp_sb = _spin(0, 1024, box)
        for attr, sb in (('slice_l', self.sp_sl), ('slice_r', self.sp_sr), ('slice_t', self.sp_st), ('slice_b', self.sp_sb)):
            sb.valueChanged.connect(lambda v, a=attr: self._set_el(a, int(v), 'Edit custom slice', False))
            sb.editingFinished.connect(lambda: self._commit_if_active('Edit custom slice'))
        self._sp_slice_row = _quad_row(box, ('L', self.sp_sl), ('R', self.sp_sr), ('T', self.sp_st), ('B', self.sp_sb))
        f.addRow('Slice Borders', self._sp_slice_row)

        self.sp_use_sub = QCheckBox('Crop region (subrect)', box)
        self.sp_use_sub.clicked.connect(lambda v: self._set_el_and_refresh_enabled('use_subrect', bool(v), 'Toggle subrect'))
        f.addRow(self.sp_use_sub)

        self.sp_sx = _spin(0, 4096, box)
        self.sp_sy = _spin(0, 4096, box)
        self.sp_sw = _spin(0, 4096, box)
        self.sp_sh = _spin(0, 4096, box)
        for attr, sb in (('sub_x', self.sp_sx), ('sub_y', self.sp_sy), ('sub_w', self.sp_sw), ('sub_h', self.sp_sh)):
            sb.valueChanged.connect(lambda v, a=attr: self._set_el(a, int(v), 'Edit subrect', False))
            sb.editingFinished.connect(lambda: self._commit_if_active('Edit subrect'))
        self._sp_sub_row = _quad_row(box, ('X', self.sp_sx), ('Y', self.sp_sy), ('W', self.sp_sw), ('H', self.sp_sh))
        f.addRow('Crop Area', self._sp_sub_row)

        self.sp_fx = QCheckBox('Horizontal', box)
        self.sp_fy = QCheckBox('Vertical', box)
        self.sp_fx.clicked.connect(lambda v: self._set_el('flip_x', bool(v), 'Toggle flip X', True))
        self.sp_fy.clicked.connect(lambda v: self._set_el('flip_y', bool(v), 'Toggle flip Y', True))
        f.addRow('Flip', _pair_row(box, '', self.sp_fx, '', self.sp_fy))
        return box

    def _build_text_props(self) -> QWidget:
        box = QGroupBox('Text', self._type_stack)
        f = QFormLayout(box)
        self._txt_form = f

        self.txt_binding = ComboBox(box)
        self.txt_binding.setToolTip('Pick a live game value without writing expressions manually')
        for idx, (label, *_rest) in enumerate(TEXT_DATA_PRESETS):
            self.txt_binding.addItem(label, idx)
        self.txt_binding.activated[int].connect(self._on_text_binding_changed)
        f.addRow('Data Binding', self.txt_binding)

        self.txt_edit = QPlainTextEdit(box)
        self.txt_edit.setFixedHeight(64)
        self.txt_edit.setPlaceholderText('Type text or click { } to insert variables...')
        self.txt_edit.textChanged.connect(self._on_text_changed)
        f.addRow(
            'Text',
            attach_variable_picker(
                box, self.txt_edit, self._context_provider, as_template=True,
                on_inserted=lambda: self._commit_if_active('Insert variable'),
            ),
        )

        self.txt_font_mode = ComboBox(box)
        _fill_labeled_combo(self.txt_font_mode, FONT_MODES, {'role': 'Theme Role', 'font': 'Specific Font'})
        self.txt_font_mode.activated.connect(lambda: self._on_font_mode_changed(self.txt_font_mode.currentData()))
        self.txt_font = ComboBox(box)
        self.txt_font.activated[str].connect(self._on_font_changed)
        f.addRow('Font', _pair_row(box, '', self.txt_font_mode, '', self.txt_font))

        self.txt_color = ComboBox(box)
        self.txt_color.activated.connect(self._on_color_changed)
        f.addRow('Palette', self.txt_color)

        self.txt_align_seg = SegmentedControl([('left', 'Left'), ('center', 'Center'), ('right', 'Right')], box)
        self.txt_align_seg.value_changed.connect(lambda v: self._set_el('text_align', v, 'Change text alignment', True))
        f.addRow('Align', self.txt_align_seg)

        self.txt_wrap = QCheckBox('Wrap long text to width', box)
        self.txt_wrap.clicked.connect(lambda v: self._set_el_and_refresh_enabled('wrap', bool(v), 'Toggle text wrap'))
        f.addRow(self.txt_wrap)

        self.txt_spacing = _spin(1, 128, box)
        self.txt_spacing.valueChanged.connect(lambda v: self._set_el('line_spacing', int(v), 'Edit line spacing', False))
        self.txt_spacing.editingFinished.connect(lambda: self._commit_if_active('Edit line spacing'))
        f.addRow('Line Spacing', self.txt_spacing)
        return box

    def _build_bar_props(self) -> QWidget:
        box = QGroupBox('Progress Bar', self._type_stack)
        f = QFormLayout(box)

        self.bar_binding = ComboBox(box)
        self.bar_binding.setToolTip('Pick a common progress bar source without writing expressions')
        for idx, (label, *_rest) in enumerate(BAR_DATA_PRESETS):
            self.bar_binding.addItem(label, idx)
        self.bar_binding.activated[int].connect(self._on_bar_binding_changed)
        f.addRow('Data Binding', self.bar_binding)

        self.bar_val = QLineEdit(box)
        self.bar_val.setPlaceholderText('e.g. current_hp')
        self.bar_val.textEdited.connect(lambda v: self._set_el('value_expr', v, 'Edit bar value', False))
        self.bar_val.editingFinished.connect(lambda: self._commit_if_active('Edit bar value'))
        f.addRow(
            'Current Value',
            attach_variable_picker(
                box, self.bar_val, self._context_provider, as_template=False,
                on_inserted=lambda: self._set_el('value_expr', self.bar_val.text(), 'Edit bar value', True),
            ),
        )

        self.bar_max = QLineEdit(box)
        self.bar_max.setPlaceholderText('e.g. max_hp')
        self.bar_max.textEdited.connect(lambda v: self._set_el('max_expr', v, 'Edit bar max', False))
        self.bar_max.editingFinished.connect(lambda: self._commit_if_active('Edit bar max'))
        f.addRow(
            'Max Value',
            attach_variable_picker(
                box, self.bar_max, self._context_provider, as_template=False,
                on_inserted=lambda: self._set_el('max_expr', self.bar_max.text(), 'Edit bar max', True),
            ),
        )

        self.bar_bg = SpriteSelectorWidget(self._res, box)
        self.bar_bg.value_changed.connect(lambda v, c: self._set_el('bg_sprite', v or None, 'Edit bar background', c))
        f.addRow('Track Sprite', self.bar_bg)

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
        f.addRow('Track Color', self.bar_bg_col)

        self.bar_fill_col = ColorButton(box)
        self.bar_fill_col.color_changed.connect(lambda v: self._set_el('fill_color', v, 'Edit bar fill color', True))
        f.addRow('Fill Color', self.bar_fill_col)

        self.bar_dir = ComboBox(box)
        self.bar_dir.addItems(BAR_DIRECTIONS)
        self.bar_dir.activated[str].connect(lambda v: self._set_el('direction', v, 'Change bar direction', True))
        f.addRow('Direction', self.bar_dir)
        return box

    def _build_icon_props(self) -> QWidget:
        box = QGroupBox('Icon', self._type_stack)
        f = QFormLayout(box)
        self._ic_form = f

        self.ic_binding = ComboBox(box)
        self.ic_binding.setToolTip('Pick a dynamic icon binding or choose Custom for manual icons')
        for idx, (label, *_rest) in enumerate(ICON_DATA_PRESETS):
            self.ic_binding.addItem(label, idx)
        self.ic_binding.activated[int].connect(self._on_icon_binding_changed)
        f.addRow('Data Binding', self.ic_binding)

        self.ic_source = ComboBox(box)
        self.ic_source.addItems(ICON_SOURCES)
        self.ic_source.activated[str].connect(self._on_icon_source_changed)
        f.addRow('Source', self.ic_source)

        self.ic_nid = ComboBox(box)
        self.ic_nid.activated.connect(self._on_icon_nid_changed)
        f.addRow('Pick Icon', self.ic_nid)

        self.ic_x = _spin(0, 128, box)
        self.ic_y = _spin(0, 128, box)
        self.ic_x.valueChanged.connect(lambda v: self._set_icon_index(0, int(v), False))
        self.ic_y.valueChanged.connect(lambda v: self._set_icon_index(1, int(v), False))
        self.ic_x.editingFinished.connect(lambda: self._commit_if_active('Edit icon index'))
        self.ic_y.editingFinished.connect(lambda: self._commit_if_active('Edit icon index'))
        self._ic_idx_row = _pair_row(box, 'Col', self.ic_x, 'Row', self.ic_y)
        f.addRow('Sheet Cell', self._ic_idx_row)

        self.ic_expr = QLineEdit(box)
        self.ic_expr.setPlaceholderText('e.g. weapon or unit.get_weapon()')
        self.ic_expr.textEdited.connect(lambda v: self._set_el('expr', v, 'Edit icon expr', False))
        self.ic_expr.editingFinished.connect(lambda: self._commit_if_active('Edit icon expr'))
        self._ic_expr_wrap = attach_variable_picker(
            box, self.ic_expr, self._context_provider, as_template=False,
            on_inserted=lambda: self._set_el('expr', self.ic_expr.text(), 'Edit icon expr', True),
        )
        f.addRow('Expression', self._ic_expr_wrap)
        return box

    def _build_portrait_props(self) -> QWidget:
        box = QGroupBox('Portrait', self._type_stack)
        f = QFormLayout(box)
        self._pt_form = f

        self.pt_source = ComboBox(box)
        self.pt_source.addItems(PORTRAIT_SOURCES)
        self.pt_source.activated[str].connect(self._on_portrait_source_changed)
        f.addRow('Source', self.pt_source)

        self.pt_nid = ComboBox(box)
        self.pt_nid.activated.connect(self._on_portrait_nid_changed)
        f.addRow('Character', self.pt_nid)

        self.pt_expr = QLineEdit(box)
        self.pt_expr.setPlaceholderText('e.g. unit2')
        self.pt_expr.textEdited.connect(lambda v: self._set_el('expr', v, 'Edit portrait expr', False))
        self.pt_expr.editingFinished.connect(lambda: self._commit_if_active('Edit portrait expr'))
        self._pt_expr_wrap = attach_variable_picker(
            box, self.pt_expr, self._context_provider, as_template=False,
            on_inserted=lambda: self._set_el('expr', self.pt_expr.text(), 'Edit portrait expr', True),
        )
        f.addRow('Expression', self._pt_expr_wrap)

        self.pt_mode = ComboBox(box)
        self.pt_mode.addItems(PORTRAIT_DISPLAY_MODES)
        self.pt_mode.activated[str].connect(lambda v: self._set_el('display_mode', v, 'Change portrait mode', True))
        f.addRow('Style', self.pt_mode)

        self.pt_flip = QCheckBox('Flip horizontally', box)
        self.pt_flip.clicked.connect(lambda v: self._set_el('flip_x', bool(v), 'Toggle portrait flip', True))
        f.addRow(self.pt_flip)
        return box

    def _build_button_props(self) -> QWidget:
        box = QGroupBox('Button', self._type_stack)
        f = QFormLayout(box)
        self._btn_form = f

        self.btn_label = QLineEdit(box)
        self.btn_label.textEdited.connect(lambda v: self._set_el('label', v, 'Edit button label', False))
        self.btn_label.editingFinished.connect(lambda: self._commit_if_active('Edit button label'))
        f.addRow('Label', self.btn_label)

        self.btn_action = ComboBox(box)
        self.btn_action.addItems(UI_ACTION_TYPES)
        self.btn_action.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('action_type', v, 'Change button action'))
        f.addRow('On Click', self.btn_action)

        self.btn_action_arg = QLineEdit(box)
        self.btn_action_arg.setPlaceholderText('Event / screen / variable name')
        self.btn_action_arg.textEdited.connect(lambda v: self._set_el('action_arg', v, 'Edit action arg', False))
        self.btn_action_arg.editingFinished.connect(lambda: self._commit_if_active('Edit action arg'))
        f.addRow('Target', self.btn_action_arg)

        self.btn_action_val = QLineEdit(box)
        self.btn_action_val.setPlaceholderText('Value expression')
        self.btn_action_val.textEdited.connect(lambda v: self._set_el('action_value', v, 'Edit action value', False))
        self.btn_action_val.editingFinished.connect(lambda: self._commit_if_active('Edit action value'))
        f.addRow('Value', self.btn_action_val)

        self.btn_close = QCheckBox('Close screen after clicking', box)
        self.btn_close.clicked.connect(lambda v: self._set_el('close_on_action', bool(v), 'Toggle close on action', True))
        f.addRow(self.btn_close)

        self.btn_font_mode = ComboBox(box)
        _fill_labeled_combo(self.btn_font_mode, FONT_MODES, {'role': 'Role', 'font': 'Font'})
        self.btn_font_mode.activated.connect(lambda: self._on_btn_font_mode_changed(self.btn_font_mode.currentData()))
        self.btn_font = ComboBox(box)
        self.btn_font.activated[str].connect(lambda v: self._set_el('font', v or None, 'Change button font', True))
        f.addRow('Font', _pair_row(box, '', self.btn_font_mode, '', self.btn_font))

        self.btn_color = QLineEdit(box)
        self.btn_color.setPlaceholderText('default')
        self.btn_color.textEdited.connect(lambda v: self._set_el('color', v.strip(), 'Edit button color', False))
        self.btn_color.editingFinished.connect(lambda: self._commit_if_active('Edit button color'))
        self.btn_focus_color = QLineEdit(box)
        self.btn_focus_color.setPlaceholderText('yellow')
        self.btn_focus_color.textEdited.connect(lambda v: self._set_el('focus_color', v.strip(), 'Edit focus color', False))
        self.btn_focus_color.editingFinished.connect(lambda: self._commit_if_active('Edit focus color'))
        f.addRow('Colors', _pair_row(box, 'Normal', self.btn_color, 'Focus', self.btn_focus_color))

        self.btn_bg = SpriteSelectorWidget(self._res, box)
        self.btn_bg.value_changed.connect(lambda v, c: self._set_el('bg_sprite', v or None, 'Edit button BG', c))
        f.addRow('Background', self.btn_bg)

        self.btn_focus_bg = SpriteSelectorWidget(self._res, box)
        self.btn_focus_bg.value_changed.connect(lambda v, c: self._set_el('focus_sprite', v or None, 'Edit focus BG', c))
        f.addRow('Focused BG', self.btn_focus_bg)

        self.btn_gems = ComboBox(box)
        self.btn_gems.addItems(GEM_MODES)
        self.btn_gems.activated[str].connect(lambda v: self._set_el('gems', v, 'Change button gems', True))
        self.btn_gem_type = ComboBox(box)
        self.btn_gem_type.addItems(GEM_TYPES)
        self.btn_gem_type.activated[str].connect(lambda v: self._set_el('gem_type', v, 'Change button gem type', True))
        f.addRow('Gems', _pair_row(box, '', self.btn_gems, '', self.btn_gem_type))

        self.btn_disabled = QLineEdit(box)
        self.btn_disabled.setPlaceholderText('Optional disabled condition')
        self.btn_disabled.textEdited.connect(lambda v: self._set_el('disabled_condition', v, 'Edit disabled cond', False))
        self.btn_disabled.editingFinished.connect(lambda: self._commit_if_active('Edit disabled cond'))
        f.addRow('Disable If', self.btn_disabled)
        return box

    def _build_menu_props(self) -> QWidget:
        box = QGroupBox('Menu', self._type_stack)
        f = QFormLayout(box)
        self._mn_form = f

        self.mn_style = ComboBox(box)
        self.mn_style.addItems(MENU_STYLES)
        self.mn_style.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('menu_style', v, 'Change menu style'))
        f.addRow('Style', self.mn_style)

        self.mn_title = QLineEdit(box)
        self.mn_title.setPlaceholderText('Optional menu title')
        self.mn_title.textEdited.connect(lambda v: self._set_el('title', v, 'Edit menu title', False))
        self.mn_title.editingFinished.connect(lambda: self._commit_if_active('Edit menu title'))
        f.addRow('Title', self.mn_title)

        self.mn_options = QPlainTextEdit(box)
        self.mn_options.setFixedHeight(60)
        self.mn_options.setPlaceholderText('One option per line (value|Label supported)')
        self.mn_options.textChanged.connect(self._on_menu_options_changed)
        f.addRow('Options', self.mn_options)

        self.mn_items_expr = QLineEdit(box)
        self.mn_items_expr.setPlaceholderText('Optional dynamic list expression')
        self.mn_items_expr.textEdited.connect(lambda v: self._set_el('items_expr', v, 'Edit menu items expr', False))
        self.mn_items_expr.editingFinished.connect(lambda: self._commit_if_active('Edit menu items expr'))
        f.addRow(
            'Dynamic List',
            attach_variable_picker(
                box, self.mn_items_expr, self._context_provider, as_template=False,
                on_inserted=lambda: self._set_el('items_expr', self.mn_items_expr.text(), 'Edit menu items expr', True),
            ),
        )

        self.mn_bg = SpriteSelectorWidget(self._res, box)
        self.mn_bg.value_changed.connect(lambda v, c: self._set_el('bg_sprite', v or None, 'Edit menu BG', c))
        f.addRow('Background', self.mn_bg)

        self.mn_deco_mode = ComboBox(box)
        self.mn_deco_mode.addItems(MENU_DECORATION_MODES)
        self.mn_deco_mode.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('decoration_mode', v, 'Change decoration mode'))
        f.addRow('Decorations', self.mn_deco_mode)

        self.mn_deco_expr = QLineEdit(box)
        self.mn_deco_expr.setPlaceholderText('List of class IDs or icons')
        self.mn_deco_expr.textEdited.connect(lambda v: self._set_el('decorations_expr', v, 'Edit decorations expr', False))
        self.mn_deco_expr.editingFinished.connect(lambda: self._commit_if_active('Edit decorations expr'))
        f.addRow('Deco List', self.mn_deco_expr)

        self.mn_data_type = ComboBox(box)
        self.mn_data_type.addItems(MENU_DATA_TYPES)
        self.mn_data_type.activated[str].connect(lambda v: self._set_el('data_type', v, 'Change menu data type', True))
        f.addRow('Item Type', self.mn_data_type)

        self.mn_orient = ComboBox(box)
        self.mn_orient.addItems(MENU_ORIENTATIONS)
        self.mn_orient.activated[str].connect(lambda v: self._set_el('orientation', v, 'Change orientation', True))
        f.addRow('Orientation', self.mn_orient)

        self.mn_cols = _spin(1, 32, box)
        self.mn_rows = _spin(1, 64, box)
        self.mn_cols.valueChanged.connect(lambda v: self._set_el('columns', int(v), 'Edit menu columns', False))
        self.mn_rows.valueChanged.connect(lambda v: self._set_el('rows', int(v), 'Edit menu rows', False))
        self.mn_cols.editingFinished.connect(lambda: self._commit_if_active('Edit menu columns'))
        self.mn_rows.editingFinished.connect(lambda: self._commit_if_active('Edit menu rows'))
        self._mn_grid_row = _pair_row(box, 'Cols', self.mn_cols, 'Rows', self.mn_rows)
        f.addRow('Grid Size', self._mn_grid_row)

        self.mn_row_w = _opt_spin(0, 1024, box, 'Auto')
        self.mn_row_w.valueChanged.connect(lambda v: self._set_el('row_width', int(v), 'Edit row width', False))
        self.mn_row_w.editingFinished.connect(lambda: self._commit_if_active('Edit row width'))
        f.addRow('Row Width', self.mn_row_w)

        self.mn_res_var = QLineEdit(box)
        self.mn_res_var.setPlaceholderText('Save chosen value to game_var')
        self.mn_res_var.textEdited.connect(lambda v: self._set_el('result_var', v.strip(), 'Edit result var', False))
        self.mn_res_var.editingFinished.connect(lambda: self._commit_if_active('Edit result var'))
        f.addRow('Save To Var', self.mn_res_var)

        self.mn_action = ComboBox(box)
        self.mn_action.addItems(UI_ACTION_TYPES)
        self.mn_action.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('action_type', v, 'Change menu action'))
        f.addRow('On Select', self.mn_action)

        self.mn_action_arg = QLineEdit(box)
        self.mn_action_arg.textEdited.connect(lambda v: self._set_el('action_arg', v, 'Edit action arg', False))
        self.mn_action_arg.editingFinished.connect(lambda: self._commit_if_active('Edit action arg'))
        f.addRow('Target', self.mn_action_arg)

        self.mn_action_val = QLineEdit(box)
        self.mn_action_val.textEdited.connect(lambda v: self._set_el('action_value', v, 'Edit action value', False))
        self.mn_action_val.editingFinished.connect(lambda: self._commit_if_active('Edit action value'))
        f.addRow('Value', self.mn_action_val)

        self.mn_close = QCheckBox('Close screen after selection', box)
        self.mn_close.clicked.connect(lambda v: self._set_el('close_on_action', bool(v), 'Toggle close on select', True))
        f.addRow(self.mn_close)
        return box

    def _build_radial_menu_props(self) -> QWidget:
        box = QGroupBox('Radial Menu', self._type_stack)
        f = QFormLayout(box)
        self._rm_form = f

        self.rm_center = QLineEdit(box)
        self.rm_center.textEdited.connect(lambda v: self._set_el('center_option', v, 'Edit center option', False))
        self.rm_center.editingFinished.connect(lambda: self._commit_if_active('Edit center option'))
        f.addRow('Center Option', self.rm_center)

        self.rm_options = QPlainTextEdit(box)
        self.rm_options.setFixedHeight(64)
        self.rm_options.setPlaceholderText('One ring option per line (clockwise from top)')
        self.rm_options.textChanged.connect(self._on_radial_options_changed)
        f.addRow('Ring Options', self.rm_options)

        self.rm_rx = _spin(8, 512, box)
        self.rm_ry = _spin(8, 512, box)
        self.rm_rx.valueChanged.connect(lambda v: self._set_el('radius_x', int(v), 'Edit radial radius', False))
        self.rm_ry.valueChanged.connect(lambda v: self._set_el('radius_y', int(v), 'Edit radial radius', False))
        self.rm_rx.editingFinished.connect(lambda: self._commit_if_active('Edit radial radius'))
        self.rm_ry.editingFinished.connect(lambda: self._commit_if_active('Edit radial radius'))
        f.addRow('Ring Radius', _pair_row(box, 'X', self.rm_rx, 'Y', self.rm_ry))

        self.rm_items_expr = QLineEdit(box)
        self.rm_items_expr.setPlaceholderText('Optional dynamic list expression')
        self.rm_items_expr.textEdited.connect(lambda v: self._set_el('items_expr', v, 'Edit radial items expr', False))
        self.rm_items_expr.editingFinished.connect(lambda: self._commit_if_active('Edit radial items expr'))
        f.addRow('Dynamic List', self.rm_items_expr)

        self.rm_res_var = QLineEdit(box)
        self.rm_res_var.textEdited.connect(lambda v: self._set_el('result_var', v.strip(), 'Edit result var', False))
        self.rm_res_var.editingFinished.connect(lambda: self._commit_if_active('Edit result var'))
        f.addRow('Save To Var', self.rm_res_var)

        self.rm_action = ComboBox(box)
        self.rm_action.addItems(UI_ACTION_TYPES)
        self.rm_action.activated[str].connect(lambda v: self._set_el_and_refresh_enabled('action_type', v, 'Change radial action'))
        f.addRow('On Select', self.rm_action)

        self.rm_action_arg = QLineEdit(box)
        self.rm_action_arg.textEdited.connect(lambda v: self._set_el('action_arg', v, 'Edit action arg', False))
        self.rm_action_arg.editingFinished.connect(lambda: self._commit_if_active('Edit action arg'))
        f.addRow('Target', self.rm_action_arg)

        self.rm_close = QCheckBox('Close screen after selection', box)
        self.rm_close.clicked.connect(lambda v: self._set_el('close_on_action', bool(v), 'Toggle close on select', True))
        f.addRow(self.rm_close)
        return box

    def _build_battle_preview_props(self) -> QWidget:
        box = QGroupBox('Battle Preview', self._type_stack)
        f = QFormLayout(box)

        self.bp_unit = QLineEdit(box)
        self.bp_unit.setPlaceholderText('unit')
        self.bp_unit.textEdited.connect(lambda v: self._set_el('unit_expr', v, 'Edit preview unit expr', False))
        self.bp_unit.editingFinished.connect(lambda: self._commit_if_active('Edit preview unit expr'))
        f.addRow('Unit Source', self.bp_unit)

        self.bp_class = QLineEdit(box)
        self.bp_class.setPlaceholderText('preview_class')
        self.bp_class.textEdited.connect(lambda v: self._set_el('class_expr', v, 'Edit preview class expr', False))
        self.bp_class.editingFinished.connect(lambda: self._commit_if_active('Edit preview class expr'))
        f.addRow('Class Source', self.bp_class)

        self.bp_ox = _spin(-512, 512, box)
        self.bp_oy = _spin(-512, 512, box)
        self.bp_ox.valueChanged.connect(lambda v: self._set_el('offset_x', int(v), 'Edit preview offset', False))
        self.bp_oy.valueChanged.connect(lambda v: self._set_el('offset_y', int(v), 'Edit preview offset', False))
        self.bp_ox.editingFinished.connect(lambda: self._commit_if_active('Edit preview offset'))
        self.bp_oy.editingFinished.connect(lambda: self._commit_if_active('Edit preview offset'))
        f.addRow('Sprite Offset', _pair_row(box, 'X', self.bp_ox, 'Y', self.bp_oy))

        self.bp_plat = QCheckBox('Show battle platform', box)
        self.bp_plat.clicked.connect(lambda v: self._set_el('show_platform', bool(v), 'Toggle preview platform', True))
        f.addRow(self.bp_plat)
        return box

    def _build_slot_props(self) -> QWidget:
        box = QGroupBox('Built-in Slot', self._type_stack)
        f = QFormLayout(box)

        self.slot_name = ComboBox(box)
        self.slot_name.setEditable(True)
        self.slot_name.activated[str].connect(self._on_slot_name_changed)
        if self.slot_name.lineEdit() is not None:
            self.slot_name.lineEdit().editingFinished.connect(
                lambda: self._on_slot_name_changed(self.slot_name.currentText())
            )
        f.addRow('Slot Name', self.slot_name)

        self.slot_desc_lbl = QLabel('', box)
        self.slot_desc_lbl.setWordWrap(True)
        f.addRow(self.slot_desc_lbl)

        slot_hint = QLabel('Tip: Unchecking Visible hides this slot in-game. Use the toolbar Slot Preview toggle to hide cyan boxes only.', box)
        slot_hint.setWordWrap(True)
        f.addRow(slot_hint)

        self.slot_placeholder = QLineEdit(box)
        self.slot_placeholder.setPlaceholderText('Label shown in editor preview')
        self.slot_placeholder.textEdited.connect(lambda v: self._set_el('placeholder_label', v, 'Edit placeholder', False))
        self.slot_placeholder.editingFinished.connect(lambda: self._commit_if_active('Edit placeholder'))
        f.addRow('Preview Label', self.slot_placeholder)

        self.slot_args = QLineEdit(box)
        self.slot_args.setPlaceholderText('Optional slot arguments')
        self.slot_args.textEdited.connect(lambda v: self._set_el('slot_args', v, 'Edit slot args', False))
        self.slot_args.editingFinished.connect(lambda: self._commit_if_active('Edit slot args'))
        f.addRow('Arguments', self.slot_args)
        return box

    def _build_repeater_props(self) -> QWidget:
        box = QGroupBox('Repeater', self._type_stack)
        f = QFormLayout(box)

        self.rep_binding = ComboBox(box)
        self.rep_binding.setToolTip('Choose which game list this repeater iterates over')
        for idx, (label, *_rest) in enumerate(REPEATER_SOURCE_PRESETS):
            self.rep_binding.addItem(label, idx)
        self.rep_binding.activated[int].connect(self._on_repeater_binding_changed)
        f.addRow('Data Binding', self.rep_binding)

        self.rep_items = QLineEdit(box)
        self.rep_items.setPlaceholderText('e.g. stat_rows or personal_skills')
        self.rep_items.textEdited.connect(lambda v: self._set_el('items_expr', v, 'Edit repeater items', False))
        self.rep_items.editingFinished.connect(lambda: self._commit_if_active('Edit repeater items'))
        f.addRow(
            'Source List',
            attach_variable_picker(
                box, self.rep_items, self._context_provider, as_template=False,
                on_inserted=lambda: self._set_el('items_expr', self.rep_items.text(), 'Edit repeater items', True),
            ),
        )

        self.rep_item_var = QLineEdit(box)
        self.rep_item_var.setPlaceholderText('entry')
        self.rep_item_var.textEdited.connect(lambda v: self._set_el('item_var', v.strip(), 'Edit item variable', False))
        self.rep_item_var.editingFinished.connect(lambda: self._commit_if_active('Edit item variable'))
        self.rep_index_var = QLineEdit(box)
        self.rep_index_var.setPlaceholderText('idx')
        self.rep_index_var.textEdited.connect(lambda v: self._set_el('index_var', v.strip(), 'Edit index variable', False))
        self.rep_index_var.editingFinished.connect(lambda: self._commit_if_active('Edit index variable'))
        f.addRow('Loop Vars', _pair_row(box, 'Item', self.rep_item_var, 'Idx', self.rep_index_var))

        self.rep_max = _opt_spin(0, 256, box, 'All')
        self.rep_max.valueChanged.connect(lambda v: self._set_el('max_items', int(v), 'Edit max items', False))
        self.rep_max.editingFinished.connect(lambda: self._commit_if_active('Edit max items'))
        f.addRow('Max Items', self.rep_max)
        return box

    def _build_group_props(self) -> QWidget:
        box = QGroupBox('Group', self._type_stack)
        lay = QVBoxLayout(box)
        lbl = QLabel('Organizes child layers so you can anchor, move, arrange, or conditionally hide them together.', box)
        lbl.setWordWrap(True)
        lay.addWidget(lbl)
        return box

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------
    def focus_primary_editor(self) -> None:
        if self._elem is None:
            return
        self.el_tabs.setCurrentIndex(0)
        if isinstance(self._elem, TextElement):
            self.txt_edit.setFocus()
            self.txt_edit.selectAll()
        elif isinstance(self._elem, ButtonElement):
            self.btn_label.setFocus()
            self.btn_label.selectAll()
        elif isinstance(self._elem, PanelElement):
            self.pan_sprite._browse()
        elif isinstance(self._elem, SpriteElement) and self._elem.source == 'sprite':
            self.sp_selector._browse()

    def set_target(self, screen: Optional[UIScreenPrefab], elem: Optional[UIElementPrefab], error_msg: str = '') -> None:
        self._loading = True
        try:
            if screen is not self._screen or elem is not self._elem:
                focused = self.focusWidget()
                if focused is not None:
                    focused.clearFocus()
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
        _set_combo_data(self.scr_target, screen.target)
        self.scr_enabled.setChecked(bool(screen.enabled))
        self.scr_condition.setText(screen.condition)
        self.scr_desc.setText(screen.desc)
        _set_combo_data(self.scr_bounds, screen.bounds_mode)
        self.scr_anchor.set_alignment(screen.h_align, screen.v_align)
        self.scr_x.setValue(int(screen.x))
        self.scr_y.setValue(int(screen.y))
        self.scr_w.setValue(int(screen.width))
        _set_combo_data(self.scr_w_mode, screen.width_mode)
        self.scr_h.setValue(int(screen.height))
        _set_combo_data(self.scr_h_mode, screen.height_mode)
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
        self.scr_layout_seg.set_value(screen.layout_mode)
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
        _set_form_row_visible(self._scr_pos_form, self._scr_w_row, not h_stretch)
        _set_form_row_visible(self._scr_pos_form, self._scr_h_row, not v_stretch)
        self.scr_w.setEnabled(not h_stretch and screen.width_mode in ('px', 'percent'))
        self.scr_h.setEnabled(not v_stretch and screen.height_mode in ('px', 'percent'))
        _set_form_row_visible(self._scr_pos_form, self._scr_margin_row, h_stretch or v_stretch)
        self.scr_mr.setEnabled(h_stretch)
        self.scr_mb.setEnabled(v_stretch)

        is_resp = (
            screen.h_align != 'left'
            or screen.v_align != 'top'
            or screen.width_mode != 'px'
            or screen.height_mode != 'px'
        )
        _set_form_row_visible(self._scr_pos_form, self._scr_resp_row, is_resp)
        if is_resp:
            self.scr_resp_lbl.setText(f'Anchor: {screen.h_align} / {screen.v_align}')

        is_page = screen.target == 'info_menu_page'
        self.scr_page_box.setVisible(is_page)
        is_custom = screen.target == 'custom'
        self.scr_interactive_box.setVisible(is_custom)
        self.scr_enabled.setVisible(not is_custom)

        has_flow = screen.layout_mode != 'none'
        is_grid = screen.layout_mode == 'grid'
        _set_form_row_visible(self._scr_flow_form, self._scr_sp_row, has_flow)
        _set_form_row_visible(self._scr_flow_form, self.scr_grid_cols, is_grid)
        _set_form_row_visible(self._scr_flow_form, self._scr_cell_row, is_grid)

        ov_n = len(screen.resolution_overrides)
        self.scr_tabs.setTabText(2, f'Overrides ({ov_n})' if ov_n else 'Overrides')
        self._update_override_buttons()

    def _populate_element(self, elem: UIElementPrefab) -> None:
        type_name = ELEMENT_LABELS.get(elem.element_type, elem.element_type)
        self.el_type_label.setText(type_name)
        self.el_icon_lbl.setPixmap(element_type_icon(elem.element_type).pixmap(16, 16))
        self.el_nid.setText(elem.nid)
        self.el_visible.setChecked(bool(elem.visible))
        self.el_opacity.setValue(float(elem.opacity))
        self.el_condition.setText(elem.condition)
        self.el_help.setText(elem.help_text)

        self.el_anchor.set_alignment(elem.h_align, elem.v_align)
        _set_combo_data(self.el_pos_unit, elem.pos_unit)
        self.el_x.setValue(int(elem.x))
        self.el_y.setValue(int(elem.y))
        self.el_w.setValue(int(elem.width))
        _set_combo_data(self.el_w_mode, elem.width_mode)
        self.el_h.setValue(int(elem.height))
        _set_combo_data(self.el_h_mode, elem.height_mode)
        self.el_mr.setValue(int(elem.margin_right))
        self.el_mb.setValue(int(elem.margin_bottom))
        self.el_px.setValue(int(elem.pad_x))
        self.el_py.setValue(int(elem.pad_y))
        self.el_layout_seg.set_value(elem.layout_mode)
        self.el_sp_x.setValue(int(elem.spacing_x))
        self.el_sp_y.setValue(int(elem.spacing_y))
        self.el_grid_cols.setValue(int(elem.grid_columns))
        self.el_cell_w.setValue(int(elem.grid_cell_w))
        self.el_cell_h.setValue(int(elem.grid_cell_h))

        page = self._type_pages.get(elem.element_type, self._type_pages['group'])
        self._type_stack.setCurrentWidget(page)
        self._type_stack._sync_sizes()

        if isinstance(elem, PanelElement):
            self.pan_sprite.set_value(elem.sprite)
            _set_combo_data(self.pan_scale, elem.scale_mode)
            self.pan_sl.setValue(int(elem.slice_l))
            self.pan_sr.setValue(int(elem.slice_r))
            self.pan_st.setValue(int(elem.slice_t))
            self.pan_sb.setValue(int(elem.slice_b))
            self.pan_color.set_color(elem.bg_color)
            self.pan_gems.setCurrentText(elem.gems)
            self.pan_gem_type.setCurrentText(elem.gem_type)
            self.pan_shimmer.set_value(elem.shimmer)
        elif isinstance(elem, SpriteElement):
            _set_combo_data(self.sp_source, elem.source)
            self._refill_panorama_combo(elem.sprite if elem.source == 'panorama' else None)
            self.sp_selector.set_value(elem.sprite if elem.source == 'sprite' else None)
            _set_combo_data(self.sp_scale, elem.scale_mode)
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
            self.txt_binding.setCurrentIndex(self._match_text_binding(elem))
            self.txt_edit.setPlainText(elem.text)
            _set_combo_data(self.txt_font_mode, elem.font_mode)
            self._refill_font_combo(elem.font_mode, elem.font)
            self._refill_color_combo(elem.font_mode, elem.font, elem.color)
            self.txt_color_expr.setText(elem.color_expr)
            self.txt_align_seg.set_value(elem.text_align)
            self.txt_wrap.setChecked(bool(elem.wrap))
            self.txt_spacing.setValue(int(elem.line_spacing))
        elif isinstance(elem, BarElement):
            self.bar_binding.setCurrentIndex(self._match_bar_binding(elem))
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
            self.ic_binding.setCurrentIndex(self._match_icon_binding(elem))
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
            self._update_slot_desc(elem.slot_name)
            self.slot_args.setText(elem.slot_args)
            self.slot_placeholder.setText(elem.placeholder_label)
        elif isinstance(elem, RepeaterElement):
            self.rep_binding.setCurrentIndex(self._match_repeater_binding(elem))
            self.rep_items.setText(elem.items_expr)
            self.rep_item_var.setText(elem.item_var)
            self.rep_index_var.setText(elem.index_var)
            self.rep_max.setValue(int(elem.max_items))
        elif isinstance(elem, ButtonElement):
            self.btn_label.setText(elem.label)
            _set_combo_data(self.btn_font_mode, elem.font_mode)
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
        _set_form_row_visible(self._el_pos_form, self._el_w_row, not h_stretch)
        _set_form_row_visible(self._el_pos_form, self._el_h_row, not v_stretch)
        self.el_w.setEnabled(not h_stretch and elem.width_mode != 'auto')
        self.el_h.setEnabled(not v_stretch and elem.height_mode != 'auto')
        _set_form_row_visible(self._el_pos_form, self._el_margin_row, h_stretch or v_stretch)
        self.el_mr.setEnabled(h_stretch)
        self.el_mb.setEnabled(v_stretch)

        is_resp = (
            elem.h_align != 'left'
            or elem.v_align != 'top'
            or elem.width_mode != 'px'
            or elem.height_mode != 'px'
            or elem.pos_unit != 'px'
        )
        _set_form_row_visible(self._el_pos_form, self._el_resp_row, is_resp)
        if is_resp:
            self.el_resp_lbl.setText(f'Anchor: {elem.h_align} / {elem.v_align}')

        is_container = elem.element_type in CONTAINER_TYPES
        _set_form_row_visible(self._el_pad_form, self._el_pad_row, is_container)
        self.el_flow_grp.setVisible(is_container)
        has_flow = is_container and elem.layout_mode != 'none'
        is_grid = is_container and elem.layout_mode == 'grid'
        _set_form_row_visible(self._el_flow_form, self._el_sp_row, has_flow)
        _set_form_row_visible(self._el_flow_form, self.el_grid_cols, is_grid)
        _set_form_row_visible(self._el_flow_form, self._el_cell_row, is_grid)

        _set_form_row_visible(self._el_adv_form, self._txt_color_expr_wrap, isinstance(elem, TextElement))

        adv_count = (
            (1 if elem.opacity < 0.999 else 0)
            + (1 if elem.condition else 0)
            + (1 if elem.help_text else 0)
            + (1 if elem.pos_unit != 'px' else 0)
            + (1 if isinstance(elem, TextElement) and elem.color_expr else 0)
        )
        self.el_tabs.setTabText(2, f'Advanced ({adv_count})' if adv_count else 'Advanced')

        if isinstance(elem, PanelElement):
            _set_form_row_visible(self._pan_form, self._pan_slice_row, elem.scale_mode == 'custom_slice')
            _set_form_row_visible(self._pan_form, self.pan_color, elem.scale_mode == 'solid' or not elem.sprite)
            self.pan_gem_type.setVisible(elem.gems != 'none')
        elif isinstance(elem, SpriteElement):
            is_pano = elem.source == 'panorama'
            _set_form_row_visible(self._sp_form, self.sp_selector, not is_pano)
            _set_form_row_visible(self._sp_form, self.sp_pano, is_pano)
            _set_form_row_visible(self._sp_form, self._sp_slice_row, elem.scale_mode == 'custom_slice')
            _set_form_row_visible(self._sp_form, self._sp_sub_row, bool(elem.use_subrect))
        elif isinstance(elem, TextElement):
            is_multi = bool(elem.wrap) or ('\n' in elem.text) or ('{br}' in elem.text)
            _set_form_row_visible(self._txt_form, self.txt_spacing, is_multi)
        elif isinstance(elem, IconElement):
            is_expr = elem.icon_source == 'expr'
            is_sheet = elem.icon_source in ('icons16', 'icons32', 'icons80')
            _set_form_row_visible(self._ic_form, self.ic_nid, not is_expr)
            _set_form_row_visible(self._ic_form, self._ic_idx_row, is_sheet)
            _set_form_row_visible(self._ic_form, self._ic_expr_wrap, is_expr)
        elif isinstance(elem, PortraitElement):
            needs_nid = elem.portrait_source in ('unit', 'portrait', 'faction')
            _set_form_row_visible(self._pt_form, self.pt_nid, needs_nid)
            _set_form_row_visible(self._pt_form, self._pt_expr_wrap, elem.portrait_source == 'expr')
        elif isinstance(elem, ButtonElement):
            has_arg = elem.action_type in ('call_event', 'open_screen', 'set_game_var')
            _set_form_row_visible(self._btn_form, self.btn_action_arg, has_arg)
            _set_form_row_visible(self._btn_form, self.btn_action_val, elem.action_type == 'set_game_var')
        elif isinstance(elem, MenuElement):
            is_visual = elem.menu_style == 'visual_choice'
            is_grid_m = elem.menu_style == 'grid_choice'
            _set_form_row_visible(self._mn_form, self.mn_deco_mode, is_visual)
            _set_form_row_visible(self._mn_form, self.mn_deco_expr, is_visual and elem.decoration_mode != 'none')
            _set_form_row_visible(self._mn_form, self.mn_data_type, is_grid_m)
            _set_form_row_visible(self._mn_form, self.mn_orient, is_grid_m)
            _set_form_row_visible(self._mn_form, self._mn_grid_row, is_grid_m)
            has_arg = elem.action_type in ('call_event', 'open_screen', 'set_game_var')
            _set_form_row_visible(self._mn_form, self.mn_action_arg, has_arg)
            _set_form_row_visible(self._mn_form, self.mn_action_val, elem.action_type == 'set_game_var')
        elif isinstance(elem, RadialMenuElement):
            has_arg = elem.action_type in ('call_event', 'open_screen', 'set_game_var')
            _set_form_row_visible(self._rm_form, self.rm_action_arg, has_arg)
        self._type_stack.updateGeometry()

    def _update_slot_desc(self, slot_name: str) -> None:
        desc = SLOT_DESCRIPTIONS.get(slot_name, 'Custom engine slot - rendered dynamically by the active game state.')
        self.slot_desc_lbl.setText(desc)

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
    def _apply_visual_preserving_anchor(self, obj, new_h: str, new_v: str) -> None:
        rects = self._layout_provider() if self._layout_provider is not None else None
        pos_unit = getattr(obj, 'pos_unit', 'px')
        if rects is not None and pos_unit == 'px':
            (ox, oy, ow, oh), (px, py, pw, ph) = rects
            if new_h != obj.h_align:
                nx, mr = _convert_axis_for_anchor(ox, ow, px, pw, new_h)
                obj.x = nx
                if mr is not None:
                    obj.margin_right = mr
                elif obj.h_align == 'stretch' and obj.width_mode == 'px':
                    obj.width = max(1, ow)
            if new_v != obj.v_align:
                ny, mb = _convert_axis_for_anchor(oy, oh, py, ph, new_v)
                obj.y = ny
                if mb is not None:
                    obj.margin_bottom = mb
                elif obj.v_align == 'stretch' and obj.height_mode == 'px':
                    obj.height = max(1, oh)
        obj.h_align = new_h
        obj.v_align = new_v

    def _on_scr_anchor_changed(self, new_h: str, new_v: str) -> None:
        if self._loading or self._screen is None:
            return
        self._apply_visual_preserving_anchor(self._screen, new_h, new_v)
        self.refresh_geometry()
        self._update_screen_enabled_states(self._screen)
        self.changed.emit('Change screen anchor', True)

    def _on_el_anchor_changed(self, new_h: str, new_v: str) -> None:
        if self._loading or self._elem is None:
            return
        self._apply_visual_preserving_anchor(self._elem, new_h, new_v)
        self.refresh_geometry()
        self._update_element_enabled_states(self._elem)
        self.changed.emit('Change element anchor', True)

    def _convert_obj_to_fixed_pixels(self, obj) -> None:
        rects = self._layout_provider() if self._layout_provider is not None else None
        if rects is not None:
            (ox, oy, ow, oh), (px, py, _pw, _ph) = rects
            obj.x = int(ox - px)
            obj.y = int(oy - py)
            obj.width = max(1, int(ow))
            obj.height = max(1, int(oh))
        obj.h_align = 'left'
        obj.v_align = 'top'
        obj.width_mode = 'px'
        obj.height_mode = 'px'
        obj.margin_right = 0
        obj.margin_bottom = 0
        if hasattr(obj, 'pos_unit'):
            obj.pos_unit = 'px'

    def convert_screen_to_fixed_pixels(self) -> None:
        if self._loading or self._screen is None:
            return
        self._convert_obj_to_fixed_pixels(self._screen)
        self._loading = True
        try:
            self._populate_screen(self._screen)
        finally:
            self._loading = False
        self.changed.emit('Convert screen to fixed pixels', True)

    def convert_element_to_fixed_pixels(self) -> None:
        if self._loading or self._elem is None:
            return
        self._convert_obj_to_fixed_pixels(self._elem)
        self._loading = True
        try:
            self._populate_element(self._elem)
        finally:
            self._loading = False
        self.changed.emit('Convert element to fixed pixels', True)

    def _on_scr_target_changed(self) -> None:
        val = self.scr_target.currentData()
        if val:
            self._set_scr_and_refresh_enabled('target', val, 'Change screen target')

    def _on_slot_name_changed(self, value: str) -> None:
        if self._loading or not isinstance(self._elem, SlotElement):
            return
        clean = (value or '').strip()
        self._update_slot_desc(clean)
        self._set_el('slot_name', clean, 'Change slot name', True)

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
        if self._loading or self._screen is None or not hasattr(self._screen, attr):
            return
        if getattr(self._screen, attr) == value:
            return
        setattr(self._screen, attr, value)
        self.changed.emit(label, commit_now)

    def _set_scr_and_refresh_enabled(self, attr: str, value, label: str) -> None:
        if self._loading or self._screen is None or not hasattr(self._screen, attr):
            return
        setattr(self._screen, attr, value)
        self._update_screen_enabled_states(self._screen)
        self.changed.emit(label, True)

    def _set_el(self, attr: str, value, label: str, commit_now: bool) -> None:
        if self._loading or self._elem is None or not hasattr(self._elem, attr):
            return
        if getattr(self._elem, attr) == value:
            return
        setattr(self._elem, attr, value)
        self.changed.emit(label, commit_now)

    def _set_el_and_refresh_enabled(self, attr: str, value, label: str) -> None:
        if self._loading or self._elem is None or not hasattr(self._elem, attr):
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

    @staticmethod
    def _match_text_binding(elem: TextElement) -> int:
        txt = elem.text
        col = (elem.color_expr or '').strip()
        for idx, (_label, tpl, col_expr, _help) in enumerate(TEXT_DATA_PRESETS):
            if tpl is None:
                continue
            if txt == tpl and col == (col_expr or '').strip():
                return idx
        return 0

    @staticmethod
    def _match_bar_binding(elem: BarElement) -> int:
        ve = (elem.value_expr or '').strip()
        me = (elem.max_expr or '').strip()
        for idx, (_label, pv, pm) in enumerate(BAR_DATA_PRESETS):
            if pv is None:
                continue
            if ve == pv and me == (pm or ''):
                return idx
        return 0

    @staticmethod
    def _match_icon_binding(elem: IconElement) -> int:
        src = elem.icon_source
        expr = (elem.expr or '').strip()
        for idx, (_label, psrc, pexpr) in enumerate(ICON_DATA_PRESETS):
            if psrc is None:
                continue
            if src == psrc and expr == (pexpr or ''):
                return idx
        return 0

    @staticmethod
    def _match_repeater_binding(elem: RepeaterElement) -> int:
        expr = (elem.items_expr or '').strip()
        for idx, (_label, pexpr) in enumerate(REPEATER_SOURCE_PRESETS):
            if pexpr is None:
                continue
            if expr == pexpr:
                return idx
        return 0

    def _on_text_binding_changed(self, idx: int) -> None:
        if self._loading or not isinstance(self._elem, TextElement):
            return
        if idx < 0 or idx >= len(TEXT_DATA_PRESETS):
            return
        label, tpl, col_expr, help_tpl = TEXT_DATA_PRESETS[idx]
        if tpl is None:
            return
        known_helps = {h for (_l, _t, _c, h) in TEXT_DATA_PRESETS if h}
        self._elem.text = tpl
        if col_expr is not None:
            self._elem.color_expr = col_expr
        if help_tpl and (not self._elem.help_text or self._elem.help_text in known_helps):
            self._elem.help_text = help_tpl
        self._loading = True
        try:
            self.txt_edit.setPlainText(self._elem.text)
            self.txt_color_expr.setText(self._elem.color_expr)
            self.el_help.setText(self._elem.help_text)
            self._update_element_enabled_states(self._elem)
        finally:
            self._loading = False
        self.changed.emit(f'Bind text: {label}', True)

    def _on_bar_binding_changed(self, idx: int) -> None:
        if self._loading or not isinstance(self._elem, BarElement):
            return
        if idx < 0 or idx >= len(BAR_DATA_PRESETS):
            return
        label, val_expr, max_expr = BAR_DATA_PRESETS[idx]
        if val_expr is None:
            return
        self._elem.value_expr = val_expr
        self._elem.max_expr = max_expr or '100'
        self._loading = True
        try:
            self.bar_val.setText(self._elem.value_expr)
            self.bar_max.setText(self._elem.max_expr)
        finally:
            self._loading = False
        self.changed.emit(f'Bind bar: {label}', True)

    def _on_icon_binding_changed(self, idx: int) -> None:
        if self._loading or not isinstance(self._elem, IconElement):
            return
        if idx < 0 or idx >= len(ICON_DATA_PRESETS):
            return
        label, src, expr = ICON_DATA_PRESETS[idx]
        if src is None:
            return
        self._elem.icon_source = src
        self._elem.icon_nid = None
        self._elem.expr = expr or ''
        self._loading = True
        try:
            self.ic_source.setCurrentText(self._elem.icon_source)
            self._refill_icon_nid_combo(self._elem.icon_source, None)
            self.ic_expr.setText(self._elem.expr)
            self._update_element_enabled_states(self._elem)
        finally:
            self._loading = False
        self.changed.emit(f'Bind icon: {label}', True)

    def _on_repeater_binding_changed(self, idx: int) -> None:
        if self._loading or not isinstance(self._elem, RepeaterElement):
            return
        if idx < 0 or idx >= len(REPEATER_SOURCE_PRESETS):
            return
        label, items_expr = REPEATER_SOURCE_PRESETS[idx]
        if items_expr is None:
            return
        self._elem.items_expr = items_expr
        self._loading = True
        try:
            self.rep_items.setText(self._elem.items_expr)
        finally:
            self._loading = False
        self.changed.emit(f'Bind list: {label}', True)

    def _on_text_changed(self) -> None:
        if self._loading or not isinstance(self._elem, TextElement):
            return
        val = self.txt_edit.toPlainText()
        if self._elem.text == val:
            return
        self._elem.text = val
        self._loading = True
        try:
            self.txt_binding.setCurrentIndex(self._match_text_binding(self._elem))
        finally:
            self._loading = False
        self._update_element_enabled_states(self._elem)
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
        self._update_screen_enabled_states(self._screen)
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
            self._update_screen_enabled_states(self._screen)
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
        self._update_screen_enabled_states(self._screen)
        self._loading = False
        self.changed.emit('Delete resolution override', True)
