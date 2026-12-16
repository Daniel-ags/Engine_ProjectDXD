from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from app.data.database.database import DB
from app.data.database.ui_screens import (
    BattlePreviewElement,
    ButtonElement,
    MenuElement,
    RadialMenuElement,
    UIElementPrefab,
    UIScreenPrefab,
)
from app.engine import engine
from app.engine.fluid_scroll import FluidScroll
from app.engine.game_state import game
from app.engine.input_manager import get_input_manager
from app.engine.sound import get_sound_thread
from app.engine.state import State
from app.engine.ui.context import UIContext, resolve_option_pairs
from app.engine.ui.help import build_help_inspector
from app.engine.ui.renderer import DEFAULT_RENDERER, RenderResult
from app.engine.ui.viewport import get_runtime_viewport
from app.utilities.typing import NID

_LOGGER = logging.getLogger(__name__)


def _set_game_var(game_obj: Any, var_name: str, value: Any) -> None:
    if not var_name:
        return
    if getattr(game_obj, 'action_log', None) is not None:
        from app.engine import action
        action.do(action.SetGameVar(var_name, value))  # type: ignore[no-untyped-call]
    elif hasattr(game_obj, 'game_vars') and game_obj.game_vars is not None:
        game_obj.game_vars[var_name] = value


class CustomUIState(State):
    """Interactive screen state driven by a ``UIScreenPrefab`` with ``HelpInspector`` and actions."""

    name = 'custom_ui'
    in_level = False
    show_map = False
    transparent = True

    def __init__(self, name: Optional[str] = None) -> None:
        super().__init__(name or 'custom_ui')  # type: ignore[no-untyped-call]
        self.screen_nid: Optional[NID] = None
        self.screen: Optional[UIScreenPrefab] = None
        self.unit: Any = None
        self.unit2: Any = None
        self.position: Optional[Tuple[int, int]] = None
        self.local_args: Dict[str, Any] = {}
        self.allow_back: bool = True
        self.fluid: Any = None
        self.cursor: Any = None
        self.live_widgets: Dict[str, Any] = {}
        self.widget_values: Dict[str, List[Any]] = {}
        self.focus_order: List[str] = []
        self.focus_idx: int = 0
        self.last_result: Optional[RenderResult] = None
        self.help_inspector: Any = None

    @staticmethod
    def _state_back() -> None:
        game.state.back()  # type: ignore[no-untyped-call]

    @staticmethod
    def _state_change(name: str) -> None:
        game.state.change(name)  # type: ignore[no-untyped-call]

    def start(self) -> Optional[str]:
        spec = game.memory.pop('custom_ui', None) if isinstance(getattr(game, 'memory', None), dict) else None
        if isinstance(spec, str):
            spec = {'screen_nid': spec}
        if not isinstance(spec, dict) or not spec.get('screen_nid'):
            self._state_back()
            return 'repeat'

        screen_nid = str(spec['screen_nid'])
        self.screen_nid = screen_nid
        self.screen = DB.ui_screens.get(screen_nid) if DB.ui_screens else None
        if self.screen is None:
            _LOGGER.error("CustomUIState: UI Screen '%s' not found", screen_nid)
            self._state_back()
            return 'repeat'

        self.unit = spec.get('unit')
        self.unit2 = spec.get('unit2')
        self.position = spec.get('position')
        self.local_args = dict(spec.get('local_args') or {})
        self.transparent = bool(spec['transparent']) if 'transparent' in spec and spec['transparent'] is not None else bool(self.screen.transparent)
        self.allow_back = bool(spec['allow_back']) if 'allow_back' in spec and spec['allow_back'] is not None else bool(self.screen.allow_back)
        self.fluid = FluidScroll()  # type: ignore[no-untyped-call]
        from app.engine import menus
        self.cursor = menus.Cursor()  # type: ignore[no-untyped-call]
        self.help_inspector = None
        self._build_widgets()
        self._refresh_layout()
        return None

    def begin(self) -> None:
        if self.fluid is not None:
            self.fluid.reset_on_change_state()

    def _make_context(self) -> UIContext:
        return UIContext(
            game=game,
            unit=self.unit,
            unit2=self.unit2,
            position=self.position,
            local_args=dict(self.local_args),
        )

    def _build_widgets(self) -> None:
        self.live_widgets.clear()
        self.widget_values.clear()
        self.focus_order.clear()
        if self.screen is None:
            return
        ctx = self._make_context()
        from app.engine import icons, menus
        from app.utilities.enums import Orientation

        for elem in self.screen.iter_elements():
            if not elem.nid or not elem.visible:
                continue
            ok, _ = ctx.eval_condition(elem.condition)
            if not ok:
                continue
            if isinstance(elem, ButtonElement):
                disabled, _ = ctx.eval_condition(elem.disabled_condition) if elem.disabled_condition else (False, None)
                if not disabled:
                    self.focus_order.append(elem.nid)
            elif isinstance(elem, MenuElement):
                raw_opts: Any = None
                if elem.items_expr:
                    raw_opts, _ = ctx.eval_expr(elem.items_expr, default=None)
                pairs = resolve_option_pairs(raw_opts, elem.options, ctx)
                values = [v for v, _ in pairs]
                labels = [lbl for _, lbl in pairs]
                self.widget_values[elem.nid] = values
                bg = elem.bg_sprite or 'menu_bg_base'
                try:
                    if elem.menu_style == 'grid_choice':
                        from app.engine.game_menus.menu_components.generic_menu.grid_choice import GridChoiceMenu
                        orient = Orientation.HORIZONTAL if elem.orientation == 'horizontal' else Orientation.VERTICAL
                        title_str = ctx.eval_text(elem.title)[0] if elem.title else None
                        size = (max(1, int(elem.columns)), max(1, int(elem.rows)))
                        widget: Any = GridChoiceMenu(
                            values or [''],
                            labels or [''],
                            title=title_str,
                            data_type=elem.data_type or 'text',
                            size=size,
                            row_width=int(elem.row_width),
                            alignment=(elem.x, elem.y),
                            orientation=orient,
                            bg=bg,
                        )
                    elif elem.menu_style == 'visual_choice':
                        decos: List[Any] = []
                        if elem.decoration_mode != 'none' and elem.decorations_expr:
                            raw_decos, _ = ctx.eval_expr(elem.decorations_expr, default=())
                            if isinstance(raw_decos, (list, tuple)):
                                for d in raw_decos:
                                    if elem.decoration_mode == 'class_map_sprite' and isinstance(d, str):
                                        try:
                                            decos.append(menus.MapSpriteDecoration(d))  # type: ignore[no-untyped-call]
                                        except Exception:
                                            decos.append(None)
                                    elif elem.decoration_mode == 'icon':
                                        decos.append(icons.get_icon_by_name(d) if isinstance(d, str) else icons.get_icon(d))
                                    else:
                                        decos.append(None)
                        widget = menus.VisualChoice(  # type: ignore[no-untyped-call]
                            None, labels, topleft=(elem.x, elem.y), decorations=decos,
                            background=bg, limit=max(1, int(elem.rows)),
                        )
                    else:
                        widget = menus.Choice(None, labels, topleft=(elem.x, elem.y), background=bg)  # type: ignore[no-untyped-call]
                        if elem.rows > 0:
                            widget.set_limit(int(elem.rows))
                    self.live_widgets[elem.nid] = widget
                    self.focus_order.append(elem.nid)
                except Exception as exc:
                    _LOGGER.warning("CustomUIState failed to build menu '%s': %s", elem.nid, exc)
            elif isinstance(elem, RadialMenuElement):
                center_str = ctx.eval_text(elem.center_option)[0]
                raw_ring: Any = None
                if elem.items_expr:
                    raw_ring, _ = ctx.eval_expr(elem.items_expr, default=None)
                pairs = resolve_option_pairs(raw_ring, elem.ring_options, ctx)
                self.widget_values[elem.nid] = [v for v, _ in pairs]
                ring_labels = [lbl for _, lbl in pairs]
                rm = menus.RadialMenu(
                    center_str, ring_labels,
                    center_pos=(elem.x + elem.width // 2, elem.y + elem.height // 2),
                    radius=(max(8, int(elem.radius_x)), max(8, int(elem.radius_y))),
                )
                self.live_widgets[elem.nid] = rm
                self.focus_order.append(elem.nid)
            elif isinstance(elem, BattlePreviewElement):
                p_unit, _ = ctx.eval_expr(elem.unit_expr, default=self.unit) if elem.unit_expr else (self.unit, None)
                p_klass, _ = ctx.eval_expr(elem.class_expr, default=None) if elem.class_expr else (None, None)
                k_nid = p_klass if isinstance(p_klass, str) else getattr(p_klass, 'nid', None)
                if p_unit is not None and k_nid:
                    try:
                        from app.engine.combat.preview_combat import PreviewCombat
                        self.live_widgets[elem.nid] = PreviewCombat(p_unit, [k_nid])  # type: ignore[no-untyped-call]
                    except Exception as exc:
                        _LOGGER.warning("CustomUIState failed to build BattlePreview '%s': %s", elem.nid, exc)

        if self.focus_idx >= len(self.focus_order):
            self.focus_idx = 0

    def _focused_nid(self) -> Optional[str]:
        if 0 <= self.focus_idx < len(self.focus_order):
            return self.focus_order[self.focus_idx]
        return None

    def _focused_element(self) -> Optional[UIElementPrefab]:
        nid = self._focused_nid()
        if nid and self.screen is not None:
            return self.screen.find_element(nid)
        return None

    def _move_focus(self, delta: int) -> bool:
        if len(self.focus_order) <= 1:
            return False
        self.focus_idx = (self.focus_idx + delta) % len(self.focus_order)
        return True

    def _refresh_layout(self) -> None:
        if self.screen is None:
            return
        vp = get_runtime_viewport(game)
        self.last_result = DEFAULT_RENDERER.render_screen(
            self.screen,
            self._make_context(),
            viewport=vp,
            use_cache=False,
            focused_nid=self._focused_nid(),
            live_widgets=self.live_widgets,
        )

    def _execute_action(self, elem: UIElementPrefab, selected_value: Any) -> None:
        result_var = getattr(elem, 'result_var', '') or ''
        if result_var:
            _set_game_var(game, result_var, selected_value)
            _set_game_var(game, '_last_choice', selected_value)

        atype = getattr(elem, 'action_type', 'none') or 'none'
        arg = (getattr(elem, 'action_arg', '') or '').strip()
        val_expr = (getattr(elem, 'action_value', '') or '').strip()
        close_after = bool(getattr(elem, 'close_on_action', False))

        if atype == 'back':
            self._state_back()
            return
        if atype == 'open_screen':
            if arg and DB.ui_screens and DB.ui_screens.get(arg) is not None:
                game.memory['custom_ui'] = {
                    'screen_nid': arg,
                    'unit': self.unit,
                    'unit2': self.unit2,
                    'position': self.position,
                    'local_args': {**self.local_args, 'selection': selected_value},
                }
                if close_after:
                    self._state_back()
                self._state_change('custom_ui')
            else:
                _LOGGER.warning("CustomUIState: open_screen target '%s' not found", arg)
            return
        if atype == 'set_game_var':
            if arg:
                if val_expr:
                    ctx = self._make_context().child({'selection': selected_value})
                    eval_val, err = ctx.eval_expr(val_expr, default=val_expr)
                    final_val = val_expr if err is not None else eval_val
                else:
                    final_val = selected_value
                _set_game_var(game, arg, final_val)
            if close_after:
                self._state_back()
            return
        if atype == 'call_event':
            if arg and hasattr(game, 'events') and game.events is not None:
                level_nid = game.level.nid if getattr(game, 'level', None) is not None else None
                valid = DB.events.get_by_nid_or_name(arg, level_nid)
                for ev in valid:
                    game.events.trigger_specific_event(  # type: ignore[no-untyped-call]
                        ev.nid,
                        unit=self.unit,
                        unit2=self.unit2,
                        position=self.position,
                        local_args={**self.local_args, 'selection': selected_value},
                    )
            if close_after:
                self._state_back()
            return
        if close_after:
            self._state_back()

    def _handle_button_mouse(self) -> None:
        if self.last_result is None or not self.focus_order:
            return
        mouse_pos = get_input_manager().get_mouse_position()
        if not mouse_pos:
            return
        mx, my = mouse_pos
        for idx, nid in enumerate(self.focus_order):
            rect = self.last_result.layout.rect_in_viewport(nid)
            if rect is None:
                continue
            rx, ry, rw, rh = rect
            if rx <= mx <= rx + rw and ry <= my <= ry + rh:
                elem = self.screen.find_element(nid) if self.screen is not None else None
                if isinstance(elem, ButtonElement):
                    self.focus_idx = idx
                    return

    def take_input(self, event: Optional[str]) -> Optional[str]:
        if self.screen is None:
            self._state_back()
            return 'repeat'

        first_push = self.fluid.update() if self.fluid is not None else False
        directions: List[str] = list(self.fluid.get_directions()) if self.fluid is not None else []
        if event in ('UP', 'DOWN', 'LEFT', 'RIGHT') and event not in directions:
            directions.append(event)
            first_push = True

        if self.help_inspector is not None:
            if not self.help_inspector.handle_input(event, directions):
                self.help_inspector = None
            return None

        if event == 'INFO':
            if self.last_result is not None and self.last_result.help_regions:
                self.help_inspector = build_help_inspector(
                    self.last_result.help_regions_in_viewport(), orientation='both'
                )
            else:
                get_sound_thread().play_sfx('Error')  # type: ignore[no-untyped-call]
            return None

        self._handle_button_mouse()

        if event == 'AUX' and self._move_focus(1):
            get_sound_thread().play_sfx('Select 5')  # type: ignore[no-untyped-call]
            return None

        focused = self._focused_element()
        if isinstance(focused, MenuElement):
            widget = self.live_widgets.get(focused.nid)
            if widget is not None:
                if hasattr(widget, 'handle_mouse'):
                    widget.handle_mouse()
                if focused.menu_style == 'grid_choice':
                    if 'UP' in directions and widget.move_up(first_push):
                        get_sound_thread().play_sfx('Select 6')  # type: ignore[no-untyped-call]
                    elif 'DOWN' in directions and widget.move_down(first_push):
                        get_sound_thread().play_sfx('Select 6')  # type: ignore[no-untyped-call]
                    if 'LEFT' in directions and widget.move_left(first_push):
                        get_sound_thread().play_sfx('Select 6')  # type: ignore[no-untyped-call]
                    elif 'RIGHT' in directions and widget.move_right(first_push):
                        get_sound_thread().play_sfx('Select 6')  # type: ignore[no-untyped-call]
                else:
                    if 'UP' in directions and widget.move_up(first_push):
                        get_sound_thread().play_sfx('Select 6')  # type: ignore[no-untyped-call]
                    elif 'DOWN' in directions and widget.move_down(first_push):
                        get_sound_thread().play_sfx('Select 6')  # type: ignore[no-untyped-call]
                    elif 'LEFT' in directions and first_push and self._move_focus(-1):
                        get_sound_thread().play_sfx('Select 5')  # type: ignore[no-untyped-call]
                    elif 'RIGHT' in directions and first_push and self._move_focus(1):
                        get_sound_thread().play_sfx('Select 5')  # type: ignore[no-untyped-call]
                if event == 'SELECT':
                    values = self.widget_values.get(focused.nid, [])
                    selected: Any = None
                    if focused.menu_style == 'grid_choice':
                        selected = widget.get_selected() if values else None
                    else:
                        idx = widget.get_current_index()
                        if 0 <= idx < len(values):
                            selected = values[idx]
                        else:
                            selected = widget.get_current()
                    if selected is not None:
                        get_sound_thread().play_sfx('Select 1')  # type: ignore[no-untyped-call]
                        self._execute_action(focused, selected)
                    return None
        elif isinstance(focused, RadialMenuElement):
            rm = self.live_widgets.get(focused.nid)
            if rm is not None:
                rm.handle_input(directions, first_push)
                if event == 'BACK' and rm.return_to_center():
                    return None
                if event == 'SELECT':
                    if rm.selection == 'CENTER':
                        selected = rm.center_option
                    else:
                        values = self.widget_values.get(focused.nid, [])
                        sel_idx = int(rm.selection)
                        selected = values[sel_idx] if 0 <= sel_idx < len(values) else rm.get_current()
                    get_sound_thread().play_sfx('Select 1')  # type: ignore[no-untyped-call]
                    self._execute_action(focused, selected)
                    return None
        elif isinstance(focused, ButtonElement):
            if first_push:
                if 'UP' in directions or 'LEFT' in directions:
                    if self._move_focus(-1):
                        get_sound_thread().play_sfx('Select 5')  # type: ignore[no-untyped-call]
                elif 'DOWN' in directions or 'RIGHT' in directions:
                    if self._move_focus(1):
                        get_sound_thread().play_sfx('Select 5')  # type: ignore[no-untyped-call]
            if event == 'SELECT':
                get_sound_thread().play_sfx('Select 1')  # type: ignore[no-untyped-call]
                ctx = self._make_context()
                lbl, _ = ctx.eval_text(focused.label)
                self._execute_action(focused, lbl)
                return None

        if event == 'BACK' and self.allow_back:
            get_sound_thread().play_sfx('Select 4')  # type: ignore[no-untyped-call]
            self._state_back()
        return None

    def update(self) -> None:
        if self.cursor is not None:
            self.cursor.update()
        for widget in self.live_widgets.values():
            if hasattr(widget, 'update'):
                widget.update()
        if self.help_inspector is not None:
            self.help_inspector.update()

    def draw(self, surf: engine.Surface) -> engine.Surface:
        if self.screen is None:
            return surf
        if not self.transparent:
            engine.fill(surf, (0, 0, 0))  # type: ignore[no-untyped-call]
        self._refresh_layout()
        if self.last_result is not None:
            sx, sy, _, _ = self.last_result.layout.screen_rect
            surf.blit(self.last_result.surface, (sx, sy))
            if sx != 0 or sy != 0:
                for w_nid, widget in self.live_widgets.items():
                    w_rect = self.last_result.layout.rect_in_viewport(w_nid)
                    if w_rect is None:
                        continue
                    if hasattr(widget, 'topleft'):
                        widget.topleft = (w_rect[0], w_rect[1])
                    elif hasattr(widget, '_alignment'):
                        widget._alignment = (w_rect[0], w_rect[1])
            focused = self._focused_element()
            if isinstance(focused, ButtonElement) and self.cursor is not None:
                rect = self.last_result.layout.rect_in_viewport(focused.nid)
                if rect is not None:
                    rx, ry, _, rh = rect
                    self.cursor.draw(surf, rx - 10, ry + max(0, (rh - 16) // 2))
        if self.help_inspector is not None:
            self.help_inspector.draw(surf)
        return surf
