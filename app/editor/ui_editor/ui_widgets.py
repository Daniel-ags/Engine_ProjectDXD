from __future__ import annotations

import os
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from PyQt5.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QFont, QIcon, QMouseEvent, QPainter, QPalette, QPen, QPixmap, QPolygonF
from PyQt5.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app import dark_theme
from app.extensions.custom_gui import Dialog

# ---------------------------------------------------------------------------
# Official Lex Talionis icon loader (adapts to Light/Dark themes automatically)
# ---------------------------------------------------------------------------

def lt_icon(name: str) -> QIcon:
    """Load an official Lex Talionis editor icon matching the active Qt palette / theme."""
    app = QApplication.instance()
    if app is not None:
        win_lightness = app.palette().color(QPalette.Window).lightness()
        icon_dir = 'icons/icons' if win_lightness >= 160 else 'icons/dark_icons'
    else:
        icon_dir = dark_theme.get_theme().icon_dir()
    filename = name if name.endswith('.png') else f'{name}.png'
    path = os.path.join(icon_dir, filename)
    if os.path.isfile(path):
        return QIcon(path)
    return QIcon()


# ---------------------------------------------------------------------------
# Human-friendly labels & categorizations
# ---------------------------------------------------------------------------

ELEMENT_CATEGORIES: List[Tuple[str, List[Tuple[str, str, str]]]] = [
    (
        'Basic',
        [
            ('panel', 'Panel', '9-slice or solid background box'),
            ('text', 'Text', 'Static text or live data label'),
            ('sprite', 'Sprite', 'Image, banner, or panorama'),
            ('bar', 'Progress Bar', 'HP, EXP, or custom fill bar'),
            ('icon', 'Icon', 'Item, skill, weapon, or sheet icon'),
            ('portrait', 'Portrait', 'Unit bust, chibi, or faction emblem'),
        ],
    ),
    (
        'Interactive',
        [
            ('button', 'Button', 'Focusable action button'),
            ('menu', 'Menu', 'Choice list, visual list, or grid'),
            ('radial_menu', 'Radial Menu', 'Ring selector with center option'),
        ],
    ),
    (
        'Layout & Dynamic',
        [
            ('group', 'Group', 'Invisible container to organize children'),
            ('repeater', 'Repeater', 'Repeats template children over a list'),
            ('slot', 'Built-in Slot', 'Hosts native engine content'),
            ('battle_preview', 'Battle Preview', 'Live animated combat sprite preview'),
        ],
    ),
]

TARGET_LABELS: Dict[str, str] = {
    'custom': 'Custom Screen (Standalone)',
    'unit_info': 'Map HUD - Unit Info',
    'tile_info': 'Map HUD - Tile Info',
    'obj_info': 'Map HUD - Objective Box',
    'spell_info': 'Combat - Spell Forecast',
    'attack_info': 'Combat - Attack Forecast',
    'item_description': 'Item Description Panel',
    'info_menu': 'Info Menu - Outer Frame',
    'info_menu_page': 'Info Menu - Content Page',
    'objective_menu': 'Status - Objective Menu',
    'level_up': 'Level Up Screen',
    'skill_swap_levelup': 'Skill Swap Dialog',
    'promotion_choice': 'Promotion Choice Screen',
    'prep_main': 'Prep - Main Menu',
    'prep_pick_units': 'Prep - Pick Units',
    'prep_manage': 'Prep - Manage Units',
    'base_main': 'Base - Main Menu',
    'base_skills_manage': 'Base - Skills Manage',
    'trade': 'Trade Screen',
    'title_start': 'Title - Press Start',
    'title_main': 'Title - Main Menu',
    'chapter_title': 'Chapter Title Card',
    'game_over': 'Game Over Screen',
    'victory': 'Victory Screen',
}

SLOT_DESCRIPTIONS: Dict[str, str] = {
    'page_content': 'Renders the active Info Menu page inside this area.',
    'page_title': 'Displays the animated header logo for the current page.',
    'page_header': 'Displays the animated header logo for the current page.',
    'page_arrows': 'Left/right page scroll arrows flanking the title.',
    'portrait': 'Draws the unit portrait with idle blink/talk frames.',
    'unit_portrait': 'Draws the unit portrait with idle blink/talk frames.',
    'map_sprite': 'Draws the unit animated map sprite.',
    'unit_map_sprite': 'Draws the unit animated map sprite.',
    'hp_section': 'Draws the unit HP label and bar.',
    'personal_data': 'Native Personal Data stats block (with R-help regions).',
    'growths': 'Native Growths block when toggling growth view.',
    'equipment': 'Native equipped items list and combat stats block.',
    'wexp': 'Native weapon rank bars (Sword, Lance, etc.).',
    'supports': 'Native unit supports list.',
    'skills': 'Native categorized skills display.',
    'notes': 'Native unit notes section.',
    'conditions_table': 'Scrollable win and loss conditions list.',
    'leader_map_sprite': 'Party leader passive map sprite.',
    'playtime': 'Live formatted campaign playtime clock.',
    'main_menu': 'Interactive command menu handled by this state.',
    'unit_menu': 'Interactive unit selection grid.',
    'unit_items': 'Selected unit inventory preview card.',
    'pick_card': 'Remaining deployment slots counter banner.',
    'fatigue_card': 'Unit fatigue / readiness status bar.',
    'quick_disp': 'Shortcut legend (Manage / Optimize All).',
    'funds': 'Current party gold and Info shortcut footer.',
    'platforms': 'Melee/ranged combat platforms.',
    'battle_preview': 'Animated combat preview sprite.',
    'header': 'Promotion screen title banner.',
    'class_menu': 'Promotable class selection list.',
    'description': 'Class description dialogue box.',
    'name_card': 'Selected class ornate title badge.',
    'skill_card': 'Skills & weapons gained on promotion.',
    'stat_bonuses': 'Stat gain / growth modifier footer.',
    'inspector': 'R-button help inspection tooltip overlay.',
    'confirm_dialog': 'Yes / No promotion confirmation prompt.',
    'trade_menu': 'Two-column item trade menus.',
    'portrait_left': 'Initiator unit portrait.',
    'portrait_right': 'Partner unit portrait.',
}

VARIABLE_DOCS: Dict[str, Tuple[str, str, str]] = {
    'unit_display_name': ('Unit', 'Unit Name', 'Display name of the unit'),
    'class_name': ('Unit', 'Class Name', 'Unit class display name'),
    'level': ('Unit', 'Level', 'Current unit level'),
    'exp': ('Unit', 'EXP', 'Current experience points (0-99)'),
    'hp': ('Unit', 'HP', 'Unit current hit points (short alias)'),
    'current_hp': ('Unit', 'Current HP', 'Unit current hit points'),
    'max_hp': ('Unit', 'Max HP', 'Unit maximum hit points'),
    'hp_ratio': ('Unit', 'HP Ratio', 'Current HP / Max HP (0.0 to 1.0)'),
    'team': ('Unit', 'Team', 'Unit team (player, enemy, other)'),
    'unit_desc': ('Unit', 'Unit Bio', 'Unit description text'),
    'class_desc': ('Unit', 'Class Description', 'Description text of the unit class'),
    'lv_desc': ('Unit', 'Level Help', 'Localized Level help tooltip text'),
    'exp_desc': ('Unit', 'EXP Help', 'Localized EXP help tooltip text'),
    'hp_desc': ('Unit', 'HP Help', 'Localized HP help tooltip text'),
    'weapon_name': ('Combat', 'Equipped Weapon', 'Name of equipped weapon'),
    'atk': ('Combat', 'Attack', 'Total attack power'),
    'hit': ('Combat', 'Hit', 'Accuracy percentage'),
    'crit': ('Combat', 'Crit', 'Critical rate percentage'),
    'avoid': ('Combat', 'Avoid', 'Evasion percentage'),
    'attack_speed': ('Combat', 'Attack Speed', 'Effective attack speed'),
    'mt': ('Combat', 'Damage (Mt)', 'Forecast damage per hit'),
    'e_mt': ('Combat', 'Enemy Damage', 'Enemy forecast damage per hit'),
    'e_hit': ('Combat', 'Enemy Hit', 'Enemy forecast accuracy'),
    'e_crit': ('Combat', 'Enemy Crit', 'Enemy forecast crit rate'),
    'terrain_name': ('Map & Tile', 'Terrain Name', 'Hovered tile terrain name'),
    'tile_def': ('Map & Tile', 'Tile DEF', 'Defense bonus of hovered tile'),
    'tile_avoid': ('Map & Tile', 'Tile AVO', 'Avoid bonus of hovered tile'),
    'objective_text': ('Map & Tile', 'Objective Text', 'Current map objective string'),
    'objective_lines': ('Map & Tile', 'Objective Lines', 'List of objective lines'),
    'page_title': ('Info Menu', 'Page Title', 'Title of the current Info Menu page'),
    'page_counter': ('Info Menu', 'Page Counter', 'Formatted page counter (e.g. 1/4)'),
    'page_index': ('Info Menu', 'Page Index', '0-based active page index'),
    'page_count': ('Info Menu', 'Total Pages', 'Total number of Info Menu pages'),
    'stat_rows': ('Info Menu', 'Stat Rows', 'List of stat entries for Repeater'),
    'unique_skills': ('Info Menu', 'Unique Skills', 'Unit unique skills list'),
    'class_skills': ('Info Menu', 'Class Skills', 'Unit class skills list'),
    'status_skills': ('Info Menu', 'Status Skills', 'Active status effects list'),
    'personal_skills': ('Info Menu', 'Personal Skills', 'Equipped personal skills list'),
    'max_skills': ('Info Menu', 'Max Skills', 'Maximum personal skill capacity'),
    'chapter_name': ('Chapter & Party', 'Chapter Name', 'Current chapter title'),
    'turncount': ('Chapter & Party', 'Turn Count', 'Current chapter turn number'),
    'money': ('Chapter & Party', 'Gold / Funds', 'Current party money'),
    'playtime': ('Chapter & Party', 'Playtime', 'Formatted playtime (H:MM:SS)'),
    'player_count': ('Chapter & Party', 'Player Count', 'Number of player units on map'),
    'enemy_count': ('Chapter & Party', 'Enemy Count', 'Number of enemy units on map'),
    'other_count': ('Chapter & Party', 'Other Count', 'Number of ally/other units on map'),
    'pick_count': ('Prep & Base', 'Deployed Count', 'Units currently deployed'),
    'max_units': ('Prep & Base', 'Max Deployable', 'Maximum formation slots'),
    'old_level': ('Level Up', 'Old Level', 'Level before leveling up'),
    'new_level': ('Level Up', 'New Level', 'Level after leveling up'),
    'display_level': ('Level Up', 'Display Level', 'Animated current level number'),
    'mvp_name': ('Chapter & Party', 'MVP Name', 'Victory screen MVP unit name'),
}

# ---------------------------------------------------------------------------
# No-code Data Binding presets (Text, Repeater, Bar, Icon)
# ---------------------------------------------------------------------------

TEXT_DATA_PRESETS: List[Tuple[str, Optional[str], Optional[str], Optional[str]]] = [
    ('Custom / Static Text', None, None, None),
    ('Unit Name', '{unit_display_name}', '', '{unit_desc}'),
    ('Class Name', '{class_name}', '', '{class_desc}'),
    ('Level & EXP', 'Lv {level}  E {exp}', '', '{lv_desc}'),
    ('HP (Current / Max)', '{current_hp}/{max_hp}', '', '{hp_desc}'),
    ('Page Counter (e.g. 1/4)', '{page_counter}', '', ''),
    ('Page Title', '{page_title}', '', ''),
    ('Combat: Atk', '{combat_atk}', '', '{atk_desc}'),
    ('Combat: Hit', '{combat_hit}', '', '{hit_desc}'),
    ('Combat: Crit', '{combat_crit}', '', '{crit_desc}'),
    ('Combat: Avoid', '{combat_avoid}', '', '{avoid_desc}'),
    ('Combat: AS', '{combat_as}', '', '{as_desc}'),
    ('Combat: Range', '{combat_rng}', '', '{rng_desc}'),
    ('Repeater: Stat Name (Auto Color)', '{e:entry["name"]}', 'stat_color(entry["nid"])', ''),
    ('Repeater: Stat Value / Growth', '{e:entry["display"]}', '', ''),
    ('Repeater: Item Name', '{e:entry["name"]}', '', ''),
    ('Repeater: Item Uses', '{e:entry["uses_text"]}', '', ''),
    ('Repeater: Weapon Rank', '{e:entry["rank"]}', '', ''),
    ('Repeater: Support Partner', '{e:entry["partner_name"]}', '', ''),
    ('Repeater: Support Rank', '{e:entry["rank"]}', '', ''),
    ('Terrain Name', '{terrain_name}', '', ''),
    ('Objective Text', '{objective_text}', '', ''),
    ('Gold / Funds', '{money}G', '', ''),
    ('Turn Count', 'Turn {turncount}', '', ''),
    ('Playtime', '{playtime}', '', ''),
]

REPEATER_SOURCE_PRESETS: List[Tuple[str, Optional[str]]] = [
    ('Custom Expression...', None),
    ('Unit Stats (Personal Data / Growths)', 'stat_rows'),
    ('Equipped & Inventory Items', 'equipment_rows'),
    ('Weapon Ranks (WEXP)', 'wexp_rows'),
    ('Unlocked Support Partners', 'support_rows'),
    ('Unique Skills', 'unique_skills'),
    ('Personal Skills', 'personal_skills'),
    ('Class Skills', 'class_skills'),
    ('Status Effects', 'status_skills'),
    ('Party Counts (Objective Menu)', 'party_boxes'),
]

BAR_DATA_PRESETS: List[Tuple[str, Optional[str], Optional[str]]] = [
    ('Custom Expression...', None, None),
    ('Unit HP', 'current_hp', 'max_hp'),
    ('Unit EXP (0-100)', 'exp', '100'),
    ('Repeater: Weapon Mastery Progress', 'entry["progress_pct"]', '100'),
    ('Repeater: Stat vs Max', 'entry["value"]', 'entry["max"]'),
]

ICON_DATA_PRESETS: List[Tuple[str, Optional[str], Optional[str]]] = [
    ('Custom / Manual', None, None),
    ('Equipped Weapon', 'expr', 'weapon'),
    ('Repeater: Item Icon', 'expr', 'entry["item"]'),
    ('Repeater: Skill Icon', 'expr', 'entry'),
    ('Repeater: Weapon Type Icon', 'expr', 'entry["weapon_obj"]'),
    ('Repeater: Support Affinity Icon', 'expr', 'entry["affinity"]'),
]


def humanize_target(target: str) -> str:
    return TARGET_LABELS.get(target, target.replace('_', ' ').title())


# ---------------------------------------------------------------------------
# Element type icons: reuse official LT icons where available, theme-matched fallbacks otherwise
# ---------------------------------------------------------------------------

_LT_TYPE_ICONS: Dict[str, str] = {
    'sprite': 'image',
    'group': 'folder',
    'battle_preview': 'play',
    'slot': 'component_template',
    'repeater': 'component_dynamic',
    'button': 'component_utility',
    'menu': 'database',
    'radial_menu': 'component_target',
}

_ICON_CACHE: Dict[Tuple[str, str], QIcon] = {}


def _palette_fg_color(widget: Optional[QWidget] = None) -> QColor:
    pal = widget.palette() if widget is not None else QApplication.palette()
    return pal.color(QPalette.WindowText)


def element_type_icon(elem_type: str, color: Optional[QColor] = None) -> QIcon:
    if elem_type in _LT_TYPE_ICONS:
        icon = lt_icon(_LT_TYPE_ICONS[elem_type])
        if not icon.isNull():
            return icon

    fg = color or _palette_fg_color()
    key = (elem_type, fg.name())
    cached = _ICON_CACHE.get(key)
    if cached is not None:
        return cached

    pix = QPixmap(16, 16)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setPen(QPen(fg, 1.3))
    accent = QColor(fg)
    accent.setAlpha(60)

    if elem_type == 'screen':
        p.drawRect(QRectF(1.5, 2.5, 13, 9.5))
        p.drawLine(5, 14, 11, 14)
    elif elem_type == 'panel':
        p.setBrush(accent)
        p.drawRect(QRectF(2, 2, 12, 12))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(4.5, 4.5, 7, 7))
    elif elem_type == 'text':
        f = QFont()
        f.setBold(True)
        f.setPixelSize(13)
        p.setFont(f)
        p.drawText(QRect(0, 0, 16, 16), Qt.AlignCenter, 'T')
    elif elem_type == 'bar':
        p.drawRect(QRectF(1.5, 5.5, 13, 5))
        p.setBrush(fg)
        p.drawRect(QRectF(2.5, 6.5, 7.5, 3))
    elif elem_type == 'icon':
        poly = QPolygonF([QPointF(8, 2), QPointF(14, 8), QPointF(8, 14), QPointF(2, 8)])
        p.setBrush(accent)
        p.drawPolygon(poly)
    elif elem_type == 'portrait':
        p.drawRect(QRectF(2, 1.5, 12, 13))
        p.drawEllipse(QRectF(5.5, 3.5, 5, 5))
        p.drawArc(QRectF(3.5, 9, 9, 7), 0, 180 * 16)
    else:
        p.drawRect(QRectF(3, 3, 10, 10))

    p.end()
    icon = QIcon(pix)
    _ICON_CACHE[key] = icon
    return icon


def _align_icon(kind: str, color: QColor) -> QIcon:
    key = (f'align_{kind}', color.name())
    cached = _ICON_CACHE.get(key)
    if cached is not None:
        return cached
    pix = QPixmap(14, 14)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setPen(QPen(color, 1.4))
    p.setBrush(color)
    if kind == 'left':
        p.drawLine(2, 2, 2, 12)
        p.drawRect(4, 4, 7, 2)
        p.drawRect(4, 8, 4, 2)
    elif kind == 'hcenter':
        p.drawLine(7, 1, 7, 13)
        p.drawRect(3, 4, 8, 2)
        p.drawRect(4, 8, 6, 2)
    elif kind == 'right':
        p.drawLine(12, 2, 12, 12)
        p.drawRect(3, 4, 7, 2)
        p.drawRect(6, 8, 4, 2)
    elif kind == 'top':
        p.drawLine(2, 2, 12, 2)
        p.drawRect(4, 4, 2, 7)
        p.drawRect(8, 4, 2, 4)
    elif kind == 'vcenter':
        p.drawLine(1, 7, 13, 7)
        p.drawRect(4, 3, 2, 8)
        p.drawRect(8, 4, 2, 6)
    elif kind == 'bottom':
        p.drawLine(2, 12, 12, 12)
        p.drawRect(4, 3, 2, 7)
        p.drawRect(8, 6, 2, 4)
    p.end()
    icon = QIcon(pix)
    _ICON_CACHE[key] = icon
    return icon


# ---------------------------------------------------------------------------
# Native Qt SegmentedControl (no custom web CSS, respects LT theme completely)
# ---------------------------------------------------------------------------

class SegmentedControl(QWidget):
    """Native Qt checkable push-button row using QButtonGroup."""

    value_changed = pyqtSignal(str)

    def __init__(self, options: Sequence[Tuple[str, str]], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._loading = False
        self._value = options[0][0] if options else ''
        self._buttons: Dict[str, QPushButton] = {}
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        for val, label in options:
            btn = QPushButton(label, self)
            btn.setCheckable(True)
            btn.clicked.connect(lambda _c, v=val: self._select(v, emit=True))
            self._group.addButton(btn)
            lay.addWidget(btn, 1)
            self._buttons[val] = btn
        if self._value:
            self.set_value(self._value)

    def value(self) -> str:
        return self._value

    def set_value(self, value: str) -> None:
        self._loading = True
        try:
            self._value = value
            for val, btn in self._buttons.items():
                btn.setChecked(val == value)
        finally:
            self._loading = False

    def _select(self, value: str, emit: bool) -> None:
        if self._loading:
            return
        self.set_value(value)
        if emit:
            self.value_changed.emit(value)


# ---------------------------------------------------------------------------
# AnchorPickerWidget — Visual 3×3 anchor grid + native Qt Stretch buttons
# ---------------------------------------------------------------------------

class _AnchorGrid(QWidget):
    """Interactive 3×3 visual anchor square using native QPalette colors."""

    point_clicked = pyqtSignal(str, str)  # (h_align, v_align)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(62, 62)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip('Click a point to pin this element to an edge or center of its parent')
        self._h = 'left'
        self._v = 'top'
        self._hover: Optional[Tuple[int, int]] = None
        self.setMouseTracking(True)

    def set_alignment(self, h: str, v: str) -> None:
        self._h = h
        self._v = v
        self.update()

    def _cell_at(self, pos: QPoint) -> Tuple[int, int]:
        col = 0 if pos.x() < 21 else (1 if pos.x() < 41 else 2)
        row = 0 if pos.y() < 21 else (1 if pos.y() < 41 else 2)
        return col, row

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self._hover = self._cell_at(event.pos())
        self.update()

    def leaveEvent(self, event) -> None:
        self._hover = None
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.LeftButton:
            return
        col, row = self._cell_at(event.pos())
        h_map = ('left', 'center', 'right')
        v_map = ('top', 'center', 'bottom')
        self.point_clicked.emit(h_map[col], v_map[row])

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        pal = self.palette()
        bg = pal.color(QPalette.Base)
        border = pal.color(QPalette.Mid)
        hi = pal.color(QPalette.Highlight)
        fg = pal.color(QPalette.WindowText)

        p.fillRect(self.rect().adjusted(1, 1, -1, -1), bg)
        p.setPen(QPen(border, 1))
        p.drawRect(QRectF(1.5, 1.5, self.width() - 3, self.height() - 3))

        guide_col = QColor(border)
        guide_col.setAlpha(95)
        p.setPen(QPen(guide_col, 1, Qt.DotLine))
        p.drawLine(31, 6, 31, 56)
        p.drawLine(6, 31, 56, 31)

        xs = (12, 31, 50)
        ys = (12, 31, 50)

        if self._h == 'stretch' and self._v == 'stretch':
            fill = QColor(hi)
            fill.setAlpha(70)
            p.fillRect(QRectF(10, 10, 42, 42), fill)
            p.setPen(QPen(hi, 2))
            p.drawRect(QRectF(10, 10, 42, 42))
        elif self._h == 'stretch':
            vy = ys[0] if self._v == 'top' else (ys[2] if self._v == 'bottom' else ys[1])
            p.setPen(QPen(hi, 3))
            p.drawLine(12, vy, 50, vy)
        elif self._v == 'stretch':
            hx = xs[0] if self._h == 'left' else (xs[2] if self._h == 'right' else xs[1])
            p.setPen(QPen(hi, 3))
            p.drawLine(hx, 12, hx, 50)

        h_idx = {'left': 0, 'center': 1, 'right': 2}.get(self._h, -1)
        v_idx = {'top': 0, 'center': 1, 'bottom': 2}.get(self._v, -1)

        for ci, cx in enumerate(xs):
            for ri, cy in enumerate(ys):
                is_active = (ci == h_idx and ri == v_idx)
                is_hover = (self._hover == (ci, ri))
                if is_active:
                    p.setPen(QPen(hi, 1.5))
                    p.setBrush(QBrush(hi))
                    p.drawEllipse(QPoint(cx, cy), 4.5, 4.5)
                elif is_hover:
                    hov = QColor(hi)
                    hov.setAlpha(150)
                    p.setPen(QPen(hi, 1))
                    p.setBrush(QBrush(hov))
                    p.drawEllipse(QPoint(cx, cy), 4, 4)
                else:
                    dot = QColor(fg)
                    dot.setAlpha(110)
                    p.setPen(Qt.NoPen)
                    p.setBrush(QBrush(dot))
                    p.drawEllipse(QPoint(cx, cy), 2.5, 2.5)
        p.end()


class AnchorPickerWidget(QWidget):
    """Visual anchor picker combining a 3×3 point grid with native Qt Stretch toggles."""

    anchor_changed = pyqtSignal(str, str)  # (h_align, v_align)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._h = 'left'
        self._v = 'top'
        self._loading = False

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        self.grid = _AnchorGrid(self)
        self.grid.point_clicked.connect(self._on_grid_clicked)
        lay.addWidget(self.grid)

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(3)

        self.status_lbl = QLabel('Top - Left', self)
        col.addWidget(self.status_lbl)

        row_s = QHBoxLayout()
        row_s.setSpacing(3)
        self.stretch_h_btn = QPushButton('Stretch W', self)
        self.stretch_h_btn.setCheckable(True)
        self.stretch_h_btn.setToolTip('Stretch horizontally between left X and right margin')
        self.stretch_h_btn.clicked.connect(self._on_stretch_h)
        row_s.addWidget(self.stretch_h_btn)

        self.stretch_v_btn = QPushButton('Stretch H', self)
        self.stretch_v_btn.setCheckable(True)
        self.stretch_v_btn.setToolTip('Stretch vertically between top Y and bottom margin')
        self.stretch_v_btn.clicked.connect(self._on_stretch_v)
        row_s.addWidget(self.stretch_v_btn)
        col.addLayout(row_s)

        self.fill_btn = QPushButton('Fill Parent', self)
        self.fill_btn.setCheckable(True)
        self.fill_btn.setToolTip('Stretch both width and height to fill the parent area')
        self.fill_btn.clicked.connect(self._on_fill)
        col.addWidget(self.fill_btn)
        col.addStretch(1)

        lay.addLayout(col, 1)

    def set_alignment(self, h: str, v: str) -> None:
        self._loading = True
        try:
            self._h = h
            self._v = v
            self.grid.set_alignment(h, v)
            self.stretch_h_btn.setChecked(h == 'stretch')
            self.stretch_v_btn.setChecked(v == 'stretch')
            self.fill_btn.setChecked(h == 'stretch' and v == 'stretch')
            self.status_lbl.setText(self._describe(h, v))
        finally:
            self._loading = False

    @staticmethod
    def _describe(h: str, v: str) -> str:
        if h == 'stretch' and v == 'stretch':
            return 'Fill Parent'
        if h == 'center' and v == 'center':
            return 'Center'
        v_str = {'top': 'Top', 'center': 'Middle', 'bottom': 'Bottom', 'stretch': 'Stretch H'}.get(v, v)
        h_str = {'left': 'Left', 'center': 'Center', 'right': 'Right', 'stretch': 'Stretch W'}.get(h, h)
        return f'{v_str} - {h_str}'

    def _emit(self, h: str, v: str) -> None:
        if self._loading:
            return
        self.set_alignment(h, v)
        self.anchor_changed.emit(h, v)

    def _on_grid_clicked(self, h: str, v: str) -> None:
        self._emit(h, v)

    def _on_stretch_h(self, checked: bool) -> None:
        new_h = 'stretch' if checked else 'left'
        self._emit(new_h, self._v)

    def _on_stretch_v(self, checked: bool) -> None:
        new_v = 'stretch' if checked else 'top'
        self._emit(self._h, new_v)

    def _on_fill(self, checked: bool) -> None:
        if checked:
            self._emit('stretch', 'stretch')
        else:
            self._emit('left', 'top')


# ---------------------------------------------------------------------------
# QuickAlignBar — 1-click alignment inside parent container
# ---------------------------------------------------------------------------

class QuickAlignBar(QWidget):
    """Single-row 6-button quick alignment bar (L/C/R, T/M/B)."""

    align_requested = pyqtSignal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        fg = _palette_fg_color(self)
        items = (
            ('left', 'Align Left edge to parent'),
            ('hcenter', 'Center Horizontally in parent'),
            ('right', 'Align Right edge to parent'),
            ('top', 'Align Top edge to parent'),
            ('vcenter', 'Center Vertically in parent'),
            ('bottom', 'Align Bottom edge to parent'),
        )
        for idx, (key, tip) in enumerate(items):
            if idx == 3:
                sep = QFrame(self)
                sep.setFrameShape(QFrame.VLine)
                sep.setFixedHeight(16)
                lay.addWidget(sep)
            btn = QToolButton(self)
            btn.setIcon(_align_icon(key, fg))
            btn.setIconSize(QSize(14, 14))
            btn.setToolTip(tip)
            btn.clicked.connect(lambda _c, k=key: self.align_requested.emit(k))
            lay.addWidget(btn)
        lay.addStretch(1)


# ---------------------------------------------------------------------------
# Context-Aware Variable Picker Dialog (inherits LT's Dialog) & Button ({ })
# ---------------------------------------------------------------------------

class VariablePickerDialog(Dialog):
    """Searchable popup showing live context variables for the current screen."""

    def __init__(
        self,
        variables: List[Tuple[str, str, str, str]],
        as_template: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle('Insert Variable')
        self.resize(460, 380)
        self._variables = variables
        self._as_template = as_template
        self.chosen_snippet: Optional[str] = None

        root = QVBoxLayout(self)

        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText('Filter by name, category, or sample value...')
        self.search_edit.textChanged.connect(self._populate)
        root.addWidget(self.search_edit)

        self.list_widget = QListWidget(self)
        self.list_widget.itemDoubleClicked.connect(lambda _it: self._accept_current())
        root.addWidget(self.list_widget, 1)

        desc_box = QGroupBox('Variable Info', self)
        desc_lay = QVBoxLayout(desc_box)
        self.desc_label = QLabel('Select a variable to insert.', desc_box)
        self.desc_label.setWordWrap(True)
        desc_lay.addWidget(self.desc_label)
        root.addWidget(desc_box)

        self.list_widget.currentItemChanged.connect(self._on_current_changed)

        # Override OK click to capture selected snippet
        self.buttonbox.accepted.disconnect()
        self.buttonbox.accepted.connect(self._accept_current)
        root.addWidget(self.buttonbox)

        self._populate()
        self.search_edit.setFocus()

    def _populate(self) -> None:
        q = self.search_edit.text().strip().lower()
        self.list_widget.clear()
        for var_name, cat, label, preview in self._variables:
            hay = f'{var_name} {cat} {label} {preview}'.lower()
            if q and q not in hay:
                continue
            token = f'{{{var_name}}}' if self._as_template else var_name
            display = f'[{cat}]  {label}  —  {token}  (e.g. {preview})'
            item = QListWidgetItem(display)
            item.setData(Qt.UserRole, (token, var_name, label, preview))
            self.list_widget.addItem(item)
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)

    def _on_current_changed(self, current: Optional[QListWidgetItem], _prev) -> None:
        if current is None:
            return
        token, var_name, label, preview = current.data(Qt.UserRole)
        doc = VARIABLE_DOCS.get(var_name)
        desc = doc[2] if doc else label
        self.desc_label.setText(f'{token} — {desc} (Sample: {preview})')

    def _accept_current(self) -> None:
        item = self.list_widget.currentItem()
        if item is None:
            return
        self.chosen_snippet = item.data(Qt.UserRole)[0]
        self.accept()


def collect_context_variables(context_provider: Optional[Callable[[], Any]]) -> List[Tuple[str, str, str, str]]:
    """Build a sorted list of (var_name, category, friendly_label, sample_preview) from live mock context."""
    local_args: Dict[str, Any] = {}
    if context_provider is not None:
        try:
            ctx = context_provider()
            if ctx is not None and getattr(ctx, 'local_args', None):
                local_args = dict(ctx.local_args)
        except Exception:
            pass

    results: List[Tuple[str, str, str, str]] = []
    seen = set()

    def _preview(val: Any) -> str:
        if isinstance(val, (list, tuple)):
            return f'list[{len(val)}]'
        if isinstance(val, dict):
            return f'dict[{len(val)}]'
        text = str(val)
        return text if len(text) <= 28 else text[:25] + '...'

    for var_name, (cat, label, _desc) in VARIABLE_DOCS.items():
        if var_name in local_args:
            results.append((var_name, cat, label, _preview(local_args[var_name])))
            seen.add(var_name)

    for var_name in sorted(local_args.keys()):
        if var_name in seen or var_name.startswith('_'):
            continue
        val = local_args[var_name]
        if callable(val):
            continue
        results.append((var_name, 'Context', var_name.replace('_', ' ').title(), _preview(val)))

    results.append(('unit.name', 'Unit', 'Unit Object Name', 'unit.name'))
    results.append(('game.turncount', 'Game', 'Current Turn (Game)', 'game.turncount'))
    results.append(('game.get_money()', 'Game', 'Party Gold (Game)', 'game.get_money()'))
    return results


def attach_variable_picker(
    parent: QWidget,
    editor_widget: QWidget,
    context_provider: Optional[Callable[[], Any]],
    as_template: bool = True,
    on_inserted: Optional[Callable[[], None]] = None,
) -> QWidget:
    """Wrap a QLineEdit or QPlainTextEdit with a compact `{ }` Insert Variable button."""
    wrap = QWidget(parent)
    lay = QHBoxLayout(wrap)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(2)
    lay.addWidget(editor_widget, 1)

    btn = QPushButton('{ }', wrap)
    btn.setToolTip('Insert a live game variable')
    btn.setMaximumWidth(30)
    if isinstance(editor_widget, QPlainTextEdit):
        lay.setAlignment(btn, Qt.AlignTop)

    def _open() -> None:
        variables = collect_context_variables(context_provider)
        dlg = VariablePickerDialog(variables, as_template=as_template, parent=wrap)
        if dlg.exec_() == QDialog.Accepted and dlg.chosen_snippet:
            if isinstance(editor_widget, QPlainTextEdit):
                editor_widget.insertPlainText(dlg.chosen_snippet)
            elif isinstance(editor_widget, QLineEdit):
                editor_widget.insert(dlg.chosen_snippet)
            if on_inserted is not None:
                on_inserted()

    btn.clicked.connect(_open)
    lay.addWidget(btn)
    return wrap
