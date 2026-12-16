from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional, Tuple, Type

from app import constants
from app.data.category import CategorizedCatalog
from app.utilities import str_utils
from app.utilities.data import Prefab
from app.utilities.typing import NID

SCREEN_TARGETS = (
    'custom',
    'unit_info',
    'tile_info',
    'obj_info',
    'info_menu',
    'info_menu_page',
    'objective_menu',
    'attack_info',
    'spell_info',
    'item_description',
    'level_up',
    'skill_swap_levelup',
    'promotion_choice',
    'title_start',
    'title_main',
    'chapter_title',
    'game_over',
    'victory',
    'base_skills_manage',
    'prep_main',
    'prep_pick_units',
    'prep_manage',
    'base_main',
    'trade',
)
BOUNDS_MODES = ('screen', 'map_viewport', 'safe_area')
LAYOUT_MODES = ('none', 'list_v', 'list_h', 'grid')
H_ALIGNMENTS = ('left', 'center', 'right', 'stretch')
V_ALIGNMENTS = ('top', 'center', 'bottom', 'stretch')
POS_UNITS = ('px', 'percent')
SIZE_MODES = ('px', 'percent', 'auto')
SCREEN_SIZE_MODES = ('px', 'percent', 'fill', 'auto')
PANEL_SCALE_MODES = ('slice9', 'custom_slice', 'stretch', 'tile', 'none')
SPRITE_SCALE_MODES = ('none', 'stretch', 'tile', 'contain', 'cover', 'slice9', 'custom_slice')
SPRITE_SOURCES = ('sprite', 'panorama')
GEM_MODES = ('none', 'top_left', 'diagonal', 'all')
GEM_TYPES = ('small', 'brown')
FONT_MODES = ('role', 'font')
TEXT_ALIGNMENTS = ('left', 'center', 'right')
BAR_DIRECTIONS = ('ltr', 'rtl', 'btt')
ICON_SOURCES = ('icons16', 'icons32', 'icons80', 'item', 'skill', 'weapon', 'affinity', 'faction', 'expr')
PORTRAIT_SOURCES = ('context_unit', 'unit', 'portrait', 'faction', 'expr')
PORTRAIT_DISPLAY_MODES = ('chibi', 'portrait', 'portrait_fit', 'faction')
UI_ACTION_TYPES = ('none', 'call_event', 'open_screen', 'back', 'set_game_var')
MENU_STYLES = ('choice', 'visual_choice', 'grid_choice')
MENU_ORIENTATIONS = ('vertical', 'horizontal')
MENU_DATA_TYPES = (
    'text',
    'type_skill',
    'type_base_item',
    'type_game_item',
    'type_unit',
    'type_class',
    'type_icon',
    'type_portrait',
    'type_chibi',
)
MENU_DECORATION_MODES = ('none', 'class_map_sprite', 'icon')

KNOWN_SLOTS: Dict[str, Tuple[str, ...]] = {
    'info_menu': (
        'background',
        'portrait_section',
        'portrait',
        'hp_section',
        'map_sprite',
        'page_header',
        'page_arrows',
        'page_content',
    ),
    'info_menu_page': (
        'personal_data',
        'growths',
        'fatigue',
        'equipment',
        'wexp',
        'supports',
        'skills',
        'notes',
    ),
    'objective_menu': ('conditions_table', 'leader_map_sprite', 'playtime'),
    'attack_info': (
        'attacker_weapon_icon',
        'defender_weapon_icon',
        'attacker_adv_arrow',
        'defender_adv_arrow',
    ),
    'spell_info': ('spell_icon',),
    'item_description': ('unit_portrait', 'item_deltas', 'item_icon', 'weapon_type_icon'),
    'level_up': ('portrait', 'stat_gains', 'animations'),
    'skill_swap_levelup': ('equipped_menu', 'button_hints', 'confirm_dialog', 'new_skill_icon'),
    'promotion_choice': (
        'platforms',
        'battle_preview',
        'header',
        'class_menu',
        'description',
        'name_card',
        'skill_card',
        'stat_bonuses',
        'inspector',
        'confirm_dialog',
    ),
    'title_start': ('background', 'particles', 'logo', 'press_start'),
    'title_main': ('background', 'particles', 'main_menu'),
    'chapter_title': ('background', 'sigil', 'ribbon', 'banner'),
    'game_over': ('background', 'title_sprite', 'fade_overlay'),
    'victory': ('background', 'victory_banner', 'stat_card'),
    'base_skills_manage': ('personal_menu', 'class_menu', 'footer', 'help_dialog'),
    'prep_main': ('radial_menu', 'sub_menu', 'title_card'),
    'prep_pick_units': ('unit_menu', 'unit_items', 'pick_card', 'fatigue_card'),
    'prep_manage': ('unit_menu', 'unit_items', 'quick_disp', 'funds'),
    'base_main': ('base_menu',),
    'trade': ('trade_menu', 'owner_menu', 'partner_menu', 'owner_portrait', 'partner_portrait'),
}

# Property name -> ('int' | 'float' | 'bool' | 'str' | 'choice', optional choices tuple)
OVERRIDEABLE_PROPS: Dict[str, Tuple[str, Tuple[str, ...]]] = {
    'x': ('int', ()),
    'y': ('int', ()),
    'width': ('int', ()),
    'height': ('int', ()),
    'h_align': ('choice', H_ALIGNMENTS),
    'v_align': ('choice', V_ALIGNMENTS),
    'width_mode': ('choice', SCREEN_SIZE_MODES),
    'height_mode': ('choice', SCREEN_SIZE_MODES),
    'margin_right': ('int', ()),
    'margin_bottom': ('int', ()),
    'pad_x': ('int', ()),
    'pad_y': ('int', ()),
    'visible': ('bool', ()),
    'layout_mode': ('choice', LAYOUT_MODES),
    'spacing_x': ('int', ()),
    'spacing_y': ('int', ()),
    'grid_columns': ('int', ()),
    'grid_cell_w': ('int', ()),
    'grid_cell_h': ('int', ()),
    'bounds_mode': ('choice', BOUNDS_MODES),
    'opacity': ('float', ()),
    'scale_mode': ('choice', SPRITE_SCALE_MODES),
    'font': ('str', ()),
    'color': ('str', ()),
    'text_align': ('choice', TEXT_ALIGNMENTS),
    'line_spacing': ('int', ()),
    'max_items': ('int', ()),
    'radius_x': ('int', ()),
    'radius_y': ('int', ()),
    'columns': ('int', ()),
    'rows': ('int', ()),
    'row_width': ('int', ()),
    'offset_x': ('int', ()),
    'offset_y': ('int', ()),
}


def coerce_override_value(prop: str, raw: Any) -> Any:
    spec = OVERRIDEABLE_PROPS.get(prop)
    if spec is None:
        return raw
    kind, choices = spec
    if kind == 'int':
        return int(round(float(raw)))
    if kind == 'float':
        return float(raw)
    if kind == 'bool':
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, str):
            return raw.strip().lower() in ('1', 'true', 'yes', 'on')
        return bool(raw)
    text = str(raw)
    if kind == 'choice' and choices and text not in choices:
        return choices[0]
    return text


def _copy_rgba(value: Any, default: List[int]) -> List[int]:
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        r = max(0, min(255, int(value[0])))
        g = max(0, min(255, int(value[1])))
        b = max(0, min(255, int(value[2])))
        a = max(0, min(255, int(value[3]))) if len(value) >= 4 else 255
        return [r, g, b, a]
    return list(default)


def _copy_pair(value: Any, default: List[int]) -> List[int]:
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        return [int(value[0]), int(value[1])]
    return list(default)


@dataclass
class UIResolutionOverride(Prefab):
    """Conditional property override applied when the active viewport matches ``min/max`` bounds."""
    nid: str = ''
    min_width: int = 0
    max_width: int = 0
    min_height: int = 0
    max_height: int = 0
    target_nid: str = ''  # '' targets the screen itself; otherwise an element nid
    overrides: Dict[str, Any] = field(default_factory=dict)

    def matches(self, width: int, height: int) -> bool:
        if self.min_width > 0 and width < self.min_width:
            return False
        if self.max_width > 0 and width > self.max_width:
            return False
        if self.min_height > 0 and height < self.min_height:
            return False
        if self.max_height > 0 and height > self.max_height:
            return False
        return True

    def summary(self) -> str:
        conds: List[str] = []
        if self.min_width > 0 and self.max_width > 0:
            conds.append(f'{self.min_width}<=w<={self.max_width}')
        elif self.min_width > 0:
            conds.append(f'w>={self.min_width}')
        elif self.max_width > 0:
            conds.append(f'w<={self.max_width}')
        if self.min_height > 0 and self.max_height > 0:
            conds.append(f'{self.min_height}<=h<={self.max_height}')
        elif self.min_height > 0:
            conds.append(f'h>={self.min_height}')
        elif self.max_height > 0:
            conds.append(f'h<={self.max_height}')
        cond_str = ', '.join(conds) if conds else 'always'
        target = self.target_nid or '(Screen)'
        prefix = f'{self.nid}: ' if self.nid else ''
        return f'{prefix}{cond_str} -> {target} ({len(self.overrides)})'

    def save_attr(self, name: str, value: Any) -> Any:
        if name == 'overrides':
            return dict(value) if isinstance(value, dict) else {}
        return super().save_attr(name, value)  # type: ignore[no-untyped-call]

    def restore_attr(self, name: str, value: Any) -> Any:
        if name == 'overrides':
            if not isinstance(value, dict):
                return {}
            return {str(k): v for k, v in value.items()}
        return super().restore_attr(name, value)  # type: ignore[no-untyped-call]

    @classmethod
    def restore(cls, s_dict: Any) -> UIResolutionOverride:
        if not isinstance(s_dict, dict):
            return cls()
        instance: UIResolutionOverride = cls.default()  # type: ignore[no-untyped-call]
        for attr_name in instance.__dict__:
            if attr_name in s_dict:
                setattr(instance, attr_name, instance.restore_attr(attr_name, s_dict[attr_name]))
        return instance


@dataclass
class UIElementPrefab(Prefab):
    """Base declarative node inside a UIScreenPrefab tree."""
    nid: str = ''
    element_type: str = 'group'
    visible: bool = True
    condition: str = ''

    h_align: str = 'left'
    v_align: str = 'top'
    x: int = 0
    y: int = 0
    pos_unit: str = 'px'
    width: int = 32
    height: int = 16
    width_mode: str = 'px'
    height_mode: str = 'px'
    margin_right: int = 0
    margin_bottom: int = 0
    pad_x: int = 0
    pad_y: int = 0

    layout_mode: str = 'none'
    spacing_x: int = 0
    spacing_y: int = 0
    grid_columns: int = 2
    grid_cell_w: int = 0
    grid_cell_h: int = 0

    opacity: float = 1.0
    help_text: str = ''
    children: List[UIElementPrefab] = field(default_factory=list)

    def save_attr(self, name: str, value: Any) -> Any:
        if name == 'children':
            return [child.save() for child in value]
        if isinstance(value, list):
            return list(value)
        return super().save_attr(name, value)  # type: ignore[no-untyped-call]

    def restore_attr(self, name: str, value: Any) -> Any:
        if name == 'children':
            if not isinstance(value, list):
                return []
            return [UIElementPrefab.restore(child) for child in value if isinstance(child, dict)]
        if name == 'opacity':
            return max(0.0, min(1.0, float(value))) if value is not None else 1.0
        return super().restore_attr(name, value)  # type: ignore[no-untyped-call]

    @classmethod
    def restore(cls, s_dict: Any) -> UIElementPrefab:
        if not isinstance(s_dict, dict):
            return cls()
        if cls is UIElementPrefab:
            elem_type = s_dict.get('element_type', 'group')
            target_cls = ELEMENT_TYPES.get(elem_type, GroupElement)
            return target_cls.restore(s_dict)
        instance: UIElementPrefab = cls.default()  # type: ignore[no-untyped-call]
        for attr_name in instance.__dict__:
            if attr_name in s_dict:
                setattr(instance, attr_name, instance.restore_attr(attr_name, s_dict[attr_name]))
        return instance

    def iter_elements(self) -> Iterator[UIElementPrefab]:
        yield self
        for child in self.children:
            yield from child.iter_elements()

    def clone(self) -> UIElementPrefab:
        return UIElementPrefab.restore(self.save())  # type: ignore[no-untyped-call]


@dataclass
class GroupElement(UIElementPrefab):
    element_type: str = 'group'
    width: int = 64
    height: int = 32


@dataclass
class PanelElement(UIElementPrefab):
    element_type: str = 'panel'
    sprite: Optional[NID] = 'menu_bg_base'
    scale_mode: str = 'slice9'
    slice_l: int = 8
    slice_r: int = 8
    slice_t: int = 8
    slice_b: int = 8
    bg_color: List[int] = field(default_factory=lambda: [0, 0, 0, 180])
    gems: str = 'none'
    gem_type: str = 'small'
    shimmer: str = ''
    width: int = 80
    height: int = 40

    def restore_attr(self, name: str, value: Any) -> Any:
        if name == 'bg_color':
            return _copy_rgba(value, [0, 0, 0, 180])
        return super().restore_attr(name, value)


@dataclass
class SpriteElement(UIElementPrefab):
    element_type: str = 'sprite'
    source: str = 'sprite'
    sprite: Optional[NID] = None
    scale_mode: str = 'none'
    slice_l: int = 0
    slice_r: int = 0
    slice_t: int = 0
    slice_b: int = 0
    use_subrect: bool = False
    sub_x: int = 0
    sub_y: int = 0
    sub_w: int = 0
    sub_h: int = 0
    flip_x: bool = False
    flip_y: bool = False
    width: int = 32
    height: int = 32


@dataclass
class TextElement(UIElementPrefab):
    element_type: str = 'text'
    text: str = 'Text'
    font_mode: str = 'role'
    font: Optional[NID] = 'text'
    color: str = ''
    color_expr: str = ''
    text_align: str = 'left'
    wrap: bool = False
    line_spacing: int = 16
    width: int = 64
    height: int = 16
    width_mode: str = 'auto'
    height_mode: str = 'auto'


@dataclass
class BarElement(UIElementPrefab):
    element_type: str = 'bar'
    value_expr: str = '10'
    max_expr: str = '20'
    bg_sprite: Optional[NID] = 'health_bar2_bg'
    fill_sprite: Optional[NID] = 'health_bar2'
    fill_offset_x: int = 1
    fill_offset_y: int = 1
    bg_color: List[int] = field(default_factory=lambda: [32, 32, 32, 255])
    fill_color: List[int] = field(default_factory=lambda: [80, 220, 100, 255])
    direction: str = 'ltr'
    width: int = 53
    height: int = 5

    def restore_attr(self, name: str, value: Any) -> Any:
        if name == 'bg_color':
            return _copy_rgba(value, [32, 32, 32, 255])
        if name == 'fill_color':
            return _copy_rgba(value, [80, 220, 100, 255])
        return super().restore_attr(name, value)


@dataclass
class IconElement(UIElementPrefab):
    element_type: str = 'icon'
    icon_source: str = 'icons16'
    icon_nid: Optional[NID] = None
    icon_index: List[int] = field(default_factory=lambda: [0, 0])
    expr: str = ''
    width: int = 16
    height: int = 16

    def restore_attr(self, name: str, value: Any) -> Any:
        if name == 'icon_index':
            return _copy_pair(value, [0, 0])
        return super().restore_attr(name, value)


@dataclass
class PortraitElement(UIElementPrefab):
    element_type: str = 'portrait'
    portrait_source: str = 'context_unit'
    source_nid: Optional[NID] = None
    expr: str = ''
    display_mode: str = 'chibi'
    flip_x: bool = False
    width: int = 32
    height: int = 32


@dataclass
class SlotElement(UIElementPrefab):
    """Named placeholder where a Python game state draws a built-in widget."""
    element_type: str = 'slot'
    slot_name: str = ''
    slot_args: str = ''
    placeholder_label: str = ''
    width: int = 96
    height: int = 64


@dataclass
class RepeaterElement(UIElementPrefab):
    """Clones ``children`` once per item yielded by ``items_expr`` without mutating the prefab."""
    element_type: str = 'repeater'
    layout_mode: str = 'list_v'
    items_expr: str = ''
    item_var: str = 'entry'
    index_var: str = 'idx'
    max_items: int = 0
    width: int = 120
    height: int = 64


@dataclass
class ButtonElement(UIElementPrefab):
    """Focusable interactive button used inside ``CustomUIState``."""
    element_type: str = 'button'
    label: str = 'Button'
    font_mode: str = 'role'
    font: Optional[NID] = 'ui_choice'
    color: str = ''
    focus_color: str = 'yellow'
    bg_sprite: Optional[NID] = 'menu_bg_base'
    focus_sprite: Optional[NID] = None
    gems: str = 'none'
    gem_type: str = 'small'
    action_type: str = 'none'
    action_arg: str = ''
    action_value: str = ''
    close_on_action: bool = False
    disabled_condition: str = ''
    width: int = 80
    height: int = 24


@dataclass
class MenuElement(UIElementPrefab):
    """Interactive choice menu backed by ``Choice``, DXD ``VisualChoice``, or ``GridChoiceMenu``."""
    element_type: str = 'menu'
    menu_style: str = 'choice'
    title: str = ''
    items_expr: str = ''
    options: List[str] = field(default_factory=lambda: ['Option 1', 'Option 2'])
    decoration_mode: str = 'none'
    decorations_expr: str = ''
    data_type: str = 'text'
    orientation: str = 'vertical'
    columns: int = 1
    rows: int = 4
    row_width: int = 0
    bg_sprite: Optional[NID] = 'menu_bg_base'
    result_var: str = ''
    action_type: str = 'none'
    action_arg: str = ''
    action_value: str = ''
    close_on_action: bool = False
    width: int = 96
    height: int = 72

    def restore_attr(self, name: str, value: Any) -> Any:
        if name == 'options':
            return [str(v) for v in value] if isinstance(value, list) else []
        return super().restore_attr(name, value)


@dataclass
class RadialMenuElement(UIElementPrefab):
    """Interactive radial menu backed by DXD's ``RadialMenu`` with anchored center and radii."""
    element_type: str = 'radial_menu'
    center_option: str = 'Confirm'
    ring_options: List[str] = field(default_factory=lambda: ['North', 'East', 'South', 'West'])
    items_expr: str = ''
    radius_x: int = 76
    radius_y: int = 54
    result_var: str = ''
    action_type: str = 'none'
    action_arg: str = ''
    action_value: str = ''
    close_on_action: bool = False
    width: int = 200
    height: int = 140

    def restore_attr(self, name: str, value: Any) -> Any:
        if name == 'ring_options':
            return [str(v) for v in value] if isinstance(value, list) else []
        return super().restore_attr(name, value)


@dataclass
class BattlePreviewElement(UIElementPrefab):
    """Animated combat animation preview backed by DXD's ``PreviewCombat``."""
    element_type: str = 'battle_preview'
    unit_expr: str = 'unit'
    class_expr: str = 'preview_class'
    offset_x: int = 26
    offset_y: int = 0
    show_platform: bool = True
    width: int = 128
    height: int = 96


CONTAINER_TYPES = ('group', 'panel', 'repeater')

ELEMENT_TYPES: Dict[str, Type[UIElementPrefab]] = {
    'group': GroupElement,
    'panel': PanelElement,
    'sprite': SpriteElement,
    'text': TextElement,
    'bar': BarElement,
    'icon': IconElement,
    'portrait': PortraitElement,
    'slot': SlotElement,
    'repeater': RepeaterElement,
    'button': ButtonElement,
    'menu': MenuElement,
    'radial_menu': RadialMenuElement,
    'battle_preview': BattlePreviewElement,
}

ELEMENT_LABELS: Dict[str, str] = {
    'panel': 'Panel',
    'sprite': 'Sprite',
    'text': 'Text',
    'bar': 'Bar',
    'icon': 'Icon',
    'portrait': 'Portrait',
    'button': 'Button',
    'menu': 'Menu',
    'radial_menu': 'Radial Menu',
    'battle_preview': 'Battle Preview',
    'slot': 'Slot',
    'repeater': 'Repeater',
    'group': 'Group',
}


def create_element(element_type: str, nid: str) -> UIElementPrefab:
    cls = ELEMENT_TYPES.get(element_type, GroupElement)
    return cls(nid=nid)


@dataclass
class UIScreenPrefab(Prefab):
    """Top-level declarative UI screen, HUD panel, or Info Menu page definition."""
    nid: str = ''
    name: str = ''
    desc: str = ''
    target: str = 'custom'
    enabled: bool = True
    transparent: bool = True
    allow_back: bool = True

    page_id: str = ''
    page_order: int = 0
    page_logo: Optional[NID] = None

    design_width: int = 240
    design_height: int = 160
    bounds_mode: str = 'screen'
    h_align: str = 'left'
    v_align: str = 'top'
    x: int = 0
    y: int = 0
    width: int = 120
    height: int = 48
    width_mode: str = 'px'
    height_mode: str = 'px'
    margin_right: int = 0
    margin_bottom: int = 0
    pad_x: int = 0
    pad_y: int = 0

    layout_mode: str = 'none'
    spacing_x: int = 0
    spacing_y: int = 0
    grid_columns: int = 2
    grid_cell_w: int = 0
    grid_cell_h: int = 0

    condition: str = ''
    elements: List[UIElementPrefab] = field(default_factory=list)
    resolution_overrides: List[UIResolutionOverride] = field(default_factory=list)

    def effective_page_id(self) -> str:
        return self.page_id or self.nid

    def save_attr(self, name: str, value: Any) -> Any:
        if name == 'elements':
            return [elem.save() for elem in value]
        if name == 'resolution_overrides':
            return [ov.save() for ov in value]
        if isinstance(value, list):
            return list(value)
        return super().save_attr(name, value)  # type: ignore[no-untyped-call]

    def restore_attr(self, name: str, value: Any) -> Any:
        if name == 'elements':
            if not isinstance(value, list):
                return []
            return [UIElementPrefab.restore(elem) for elem in value if isinstance(elem, dict)]
        if name == 'resolution_overrides':
            if not isinstance(value, list):
                return []
            return [UIResolutionOverride.restore(ov) for ov in value if isinstance(ov, dict)]
        return super().restore_attr(name, value)  # type: ignore[no-untyped-call]

    @classmethod
    def restore(cls, s_dict: Any) -> UIScreenPrefab:
        if not isinstance(s_dict, dict):
            return cls()
        instance: UIScreenPrefab = cls.default()  # type: ignore[no-untyped-call]
        for attr_name in instance.__dict__:
            if attr_name in s_dict:
                setattr(instance, attr_name, instance.restore_attr(attr_name, s_dict[attr_name]))
        return instance

    def clone(self) -> UIScreenPrefab:
        return UIScreenPrefab.restore(self.save())  # type: ignore[no-untyped-call]

    def iter_elements(self) -> Iterator[UIElementPrefab]:
        for elem in self.elements:
            yield from elem.iter_elements()

    def all_element_nids(self) -> List[str]:
        return [elem.nid for elem in self.iter_elements()]

    def next_element_nid(self, base: str) -> str:
        return str_utils.get_next_name(base, self.all_element_nids())

    def find_element(self, nid: str) -> Optional[UIElementPrefab]:
        for elem in self.iter_elements():
            if elem.nid == nid:
                return elem
        return None

    def find_parent_and_index(
        self, nid: str
    ) -> Optional[Tuple[Optional[UIElementPrefab], List[UIElementPrefab], int]]:
        def _search(
            parent: Optional[UIElementPrefab], container: List[UIElementPrefab]
        ) -> Optional[Tuple[Optional[UIElementPrefab], List[UIElementPrefab], int]]:
            for idx, elem in enumerate(container):
                if elem.nid == nid:
                    return (parent, container, idx)
                found = _search(elem, elem.children)
                if found is not None:
                    return found
            return None

        return _search(None, self.elements)


class UIScreenCatalog(CategorizedCatalog[UIScreenPrefab]):
    datatype = UIScreenPrefab

    def create_new(self, db: Any = None) -> UIScreenPrefab:
        nid = str_utils.get_next_name('New UI Screen', self.keys())
        screen = UIScreenPrefab(
            nid=nid,
            name=nid,
            target='custom',
            design_width=constants.WINWIDTH,
            design_height=constants.WINHEIGHT,
            bounds_mode='screen',
            h_align='center',
            v_align='center',
            width=128,
            height=56,
            elements=[
                PanelElement(
                    nid='bg',
                    h_align='stretch',
                    v_align='stretch',
                    sprite='menu_bg_base',
                    gems='top_left',
                    opacity=0.9,
                ),
                TextElement(
                    nid='title',
                    h_align='center',
                    v_align='center',
                    text=nid,
                    font_mode='role',
                    font='text',
                    text_align='center',
                ),
            ],
        )
        self.append(screen)
        return screen

    def find_by_target(self, target: str) -> List[UIScreenPrefab]:
        return [screen for screen in self if screen.enabled and screen.target == target]

    def get_info_menu_pages(self) -> List[UIScreenPrefab]:
        indexed = [
            (screen.page_order, idx, screen)
            for idx, screen in enumerate(self)
            if screen.enabled and screen.target == 'info_menu_page'
        ]
        indexed.sort(key=lambda entry: (entry[0], entry[1]))
        return [entry[2] for entry in indexed]
