from __future__ import annotations

import functools
import logging
from typing import Any, Dict, List, Optional, Set, Tuple, TYPE_CHECKING

from app.constants import WINHEIGHT, WINWIDTH
from app.data.database.database import DB
from app.data.resources.portraits import INFO_PORTRAIT_WIDTH, INFO_PORTRAIT_HEIGHT
from app.data.resources.resources import RESOURCES
from app.engine import (background, combat_calcs, engine, equations, gui,
                        help_menu, icons, image_mods, item_funcs, item_system,
                        skill_system, text_funcs, unit_funcs)
from app.engine.fluid_scroll import FluidScroll
from app.engine.game_menus.icon_options import BasicItemOption
from app.engine.game_menus.uses_display_config import ItemOptionModes
from app.engine.game_state import game
from app.engine.graphics.ingame_ui.build_groove import build_groove
from app.engine.graphics.text.text_renderer import render_text, text_width
from app.engine.info_menu.info_graph import InfoGraph, info_states
from app.engine.info_menu.info_menu_portrait import InfoMenuPortrait
from app.engine.input_manager import get_input_manager
from app.engine.objects.unit import UnitObject
from app.engine.sound import get_sound_thread
from app.engine.sprites import SPRITES
from app.engine.state import State
from app.engine.text_evaluator import TextEvaluator
from app.utilities import utils
from app.utilities.enums import HAlignment
from app.engine.fonts import FONT
from app.engine.info_menu.multi_desc import PageType, build_dialog_list

from app.engine.ui import (
    DEFAULT_RENDERER,
    Rect,
    build_info_menu_context,
    get_runtime_viewport,
    make_viewport,
    register_with_info_graph,
)

if TYPE_CHECKING:
    from app.data.database.ui_screens import UIScreenPrefab
    from app.engine.objects.item import ItemObject

class InfoMenuState(State):
    name = 'info_menu'
    in_level = False
    show_map = False 
    font_name = 'ui_info' 

    def _init(self):
        left_stats = [stat.nid for stat in DB.stats if stat.position == 'left']
        if len(left_stats) >= 7:
            _extra_stat_row = True
            right_stats = left_stats[7:]
        else:
            _extra_stat_row = False
            right_stats = left_stats[6:]
        right_stats += [stat.nid for stat in DB.stats if stat.position == 'right']
        if _extra_stat_row:
            left_stats = left_stats[:7]
            right_stats = right_stats[:7]
        else:
            left_stats = left_stats[:6]
            right_stats = right_stats[:6]
        self._extra_stat_row = _extra_stat_row
        self.left_stats = left_stats
        self.right_stats = right_stats

    def create_background(self):
        panorama = RESOURCES.panoramas.get('info_menu_background')
        if not panorama:
            panorama = RESOURCES.panoramas.get('default_background')
        if panorama:
            if panorama.nid == 'info_menu_background' and (WINWIDTH, WINHEIGHT) != (240, 160):
                self.bg = background.PanoramaBackground(panorama, autoscale=False)
                if self.bg.panorama and self.bg.panorama.images:
                    for idx, img in enumerate(self.bg.panorama.images):
                        if img.get_size() == (240, 160) and WINWIDTH >= 96 and WINHEIGHT >= 86:
                            top_box = engine.subsurface(img, (0, 0, 96, 86))
                            bot_stripes = engine.subsurface(img, (0, 86, 96, 74))
                            bot_scaled = engine.transform_scale(bot_stripes, (96, WINHEIGHT - 86))
                            right = engine.subsurface(img, (96, 0, 144, 160))
                            right_scaled = engine.transform_scale(right, (WINWIDTH - 96, WINHEIGHT))
                            new_surf = engine.create_surface((WINWIDTH, WINHEIGHT))
                            new_surf.blit(top_box, (0, 0))
                            new_surf.blit(bot_scaled, (0, 86))
                            new_surf.blit(right_scaled, (96, 0))
                            self.bg.panorama.images[idx] = new_surf
            else:
                self.bg = background.PanoramaBackground(panorama)
        else:
            self.bg = None

    def start(self):
        self._init()
        self.mouse_indicator = gui.MouseIndicator()
        self.create_background()

        # Unit to be displayed
        self.unit: UnitObject = game.memory.get('current_unit')
        self.scroll_units = game.memory.get('scroll_units')
        if self.scroll_units is None:
            self.scroll_units = [unit for unit in game.units if not unit.dead and unit.team == self.unit.team and unit.party == self.unit.party]
            if self.unit.position:
                self.scroll_units = [unit for unit in self.scroll_units if unit.position and game.board.in_vision(unit.position)]
        self.scroll_units = [unit for unit in self.scroll_units if 'Tile' not in unit.tags]
        game.memory['scroll_units'] = None

        self.growth_flag = False
        self.active_pages: List[Tuple[str, Optional[UIScreenPrefab]]] = []
        self.page_ids: List[str] = []
        self.custom_page_surfs: Dict[str, Any] = {}
        self._registered_page_help: Set[str] = set()
        self._shell_help_registered = False
        self._refresh_pages(self.unit)

        self.state = game.memory.get('info_menu_state', self.page_ids[0])
        if self.state not in self.page_ids:
            self.state = self.page_ids[0]

        self.fluid = FluidScroll()

        self.build_arrows()

        self.logo = None
        self.switch_logo(self.state)

        self.info_graph = InfoGraph()
        self.info_flag = False
        self.info_graph.set_current_state(self.state)
        self.reset_surfs()

        # For transitions between states
        self.rescuer = None
        self.next_unit = None
        self.next_state = None
        self.scroll_offset_x = 0
        self.scroll_offset_y = 0
        self.transition = None
        self.transition_counter = 0
        self.transparency = 0

        game.state.change('transition_in')
        return 'repeat'

    def begin(self):
        self.fluid.reset_on_change_state()

    def reset_surfs(self, keep_last_info_graph_aabb=False):
        self.info_graph.clear(keep_last_aabb=keep_last_info_graph_aabb)
        self.portrait_surf = None
        self.hp_surf: engine.Surface = None
        self.hp_growth_surf: engine.Surface = None
        self.current_portrait = None

        self.personal_data_surf: engine.Surface = None
        self.growths_surf: engine.Surface = None
        self.wexp_surf: engine.Surface = None
        self.equipment_surf: engine.Surface = None
        self.support_surf: engine.Surface = None
        self.skill_surf: engine.Surface = None
        self.class_skill_surf: engine.Surface = None
        self.fatigue_surf: engine.Surface = None
        self.notes_surf: engine.Surface = None
        self.custom_page_surfs = {}
        self._custom_slot_surfs: Dict[Any, Any] = {}
        self._registered_page_help = set()
        self._shell_help_registered = False
        for pid in getattr(self, 'page_ids', ()):
            self.info_graph.registry.setdefault(pid, [])
        self.info_graph.registry.setdefault('growths', [])

    def build_arrows(self):
        self.left_arrow = gui.ScrollArrow('left', (WINWIDTH - 137, 3))
        self.right_arrow = gui.ScrollArrow('right', (WINWIDTH - 23, 3), 0.5)

    def _split_skills(self, unit=None):
        target = unit if unit is not None else self.unit
        is_uniq = getattr(target, 'is_unique_skill', lambda s: 'unique_skill' in getattr(s, 'components', []))
        unique_skills = [
            s for s in target.skills
            if not skill_system.hidden(s, target) and is_uniq(s)
        ]
        class_skills = [
            s for s in getattr(target, 'current_class_skills', [])
            if not skill_system.hidden(s, target) and not is_uniq(s)
        ]
        personal_skills = [
            s for s in getattr(target, 'personal_skills', [])
            if not skill_system.hidden(s, target) and not is_uniq(s)
        ]
        categorized_uids = {
            getattr(s, 'uid', id(s))
            for s in (unique_skills + class_skills + personal_skills)
        }
        status_skills = [
            s for s in target.skills
            if not skill_system.hidden(s, target)
            and getattr(s, 'uid', id(s)) not in categorized_uids
        ]
        return unique_skills, class_skills, personal_skills, status_skills

    def _build_ui_context(self, unit=None, page_id: Optional[str] = None, page_title: str = '',
                          page_index: int = 0, page_count: int = 1, include_skills: bool = True):
        target = unit if unit is not None else self.unit
        pid = page_id if page_id is not None else getattr(self, 'state', info_states[0])
        if include_skills and target is not None:
            unique_s, class_s, personal_s, status_s = self._split_skills(target)
        else:
            unique_s = class_s = personal_s = status_s = []
        max_skills = max(1, int(getattr(target, 'max_skills', 0) or (DB.constants.value('max_skills') or 12))) if target is not None else None
        combat_stats: Dict[str, Any] = {}
        if target is not None and include_skills:
            weapon = target.get_weapon() if hasattr(target, 'get_weapon') else None

            def _safe_calc(fn, *args):
                try:
                    return fn(*args)
                except Exception:
                    return None

            atk = _safe_calc(combat_calcs.damage, target, weapon)
            hit = _safe_calc(combat_calcs.accuracy, target, weapon)
            crit = _safe_calc(combat_calcs.crit_accuracy, target, weapon)
            avo = _safe_calc(combat_calcs.avoid, target, weapon)
            aspd = _safe_calc(combat_calcs.attack_speed, target, weapon)
            if weapon:
                min_rng = _safe_calc(item_system.minimum_range, target, weapon)
                max_rng = _safe_calc(item_system.maximum_range, target, weapon)
                if min_rng is not None and max_rng is not None:
                    rng_str = f'{min_rng}-{max_rng}' if min_rng != max_rng else str(max_rng)
                else:
                    rng_str = '--'
            else:
                rng_str = '--'
            combat_stats = {
                'atk': str(atk) if atk is not None else '--',
                'hit': str(hit) if hit is not None else '--',
                'crit': str(crit) if crit is not None else '--',
                'avoid': str(avo) if avo is not None else '--',
                'attack_speed': str(aspd) if aspd is not None else '--',
                'rng': rng_str,
            }
        return build_info_menu_context(
            game, target,
            page_id=pid,
            page_title=page_title or pid.replace('_', ' ').title(),
            page_index=page_index,
            page_count=page_count,
            growth_flag=bool(getattr(self, 'growth_flag', False) and pid == 'personal_data'),
            left_stats=getattr(self, 'left_stats', ()),
            right_stats=getattr(self, 'right_stats', ()),
            unique_skills=unique_s,
            class_skills=class_s,
            personal_skills=personal_s,
            status_skills=status_s,
            max_skills=max_skills,
            combat_stats=combat_stats,
        )

    def _default_pages(self, unit) -> List[Tuple[str, Optional[UIScreenPrefab]]]:
        pages: List[Tuple[str, Optional[UIScreenPrefab]]] = [
            (pid, None) for pid in info_states
            if pid != 'notes' or (DB.constants.value('unit_notes') and unit is not None and unit.notes)
        ]
        return pages or [(info_states[0], None)]

    def _resolve_pages(self, unit) -> List[Tuple[str, Optional[UIScreenPrefab]]]:
        custom_pages = DB.ui_screens.get_info_menu_pages() if DB.ui_screens else []
        if not custom_pages:
            return self._default_pages(unit)
        resolved: List[Tuple[str, Optional[UIScreenPrefab]]] = []
        ctx = None
        for page in custom_pages:
            if page.condition:
                if ctx is None:
                    ctx = self._build_ui_context(unit, page_id=page.effective_page_id(), include_skills=False)
                ok, err = ctx.eval_condition(page.condition)
                if err:
                    logging.warning("InfoMenu page '%s' condition error: %s", page.nid, err)
                    continue
                if not ok:
                    continue
            resolved.append((page.effective_page_id(), page))
        return resolved if resolved else self._default_pages(unit)

    def _refresh_pages(self, unit):
        self.active_pages = self._resolve_pages(unit)
        self.page_ids = [pid for pid, _ in self.active_pages]
        if hasattr(self, 'info_graph') and self.info_graph is not None:
            for pid in self.page_ids:
                self.info_graph.registry.setdefault(pid, [])
            self.info_graph.registry.setdefault('growths', [])

    def _get_page_screen(self, page_id: str) -> Optional[UIScreenPrefab]:
        for pid, screen in getattr(self, 'active_pages', ()):
            if pid == page_id:
                return screen
        return None

    def _graph_state_for(self, page_id: Optional[str] = None) -> str:
        pid = page_id if page_id is not None else self.state
        return 'growths' if (pid == 'personal_data' and self.growth_flag) else pid

    def switch_logo(self, name):
        page_screen = self._get_page_screen(name)
        image = None
        if page_screen is not None and page_screen.page_logo:
            image = SPRITES.get(page_screen.page_logo) if page_screen.page_logo in SPRITES else None
        elif name == 'personal_data':
            image = SPRITES.get('info_title_personal_data')
        elif name == 'equipment':
            image = SPRITES.get('info_title_items')
        elif name == 'supports_wlvl':
            image = SPRITES.get('info_title_weapon')
        elif name == 'skills':
            image = SPRITES.get('skills')
        elif name == 'notes':
            image = SPRITES.get('info_title_notes')
        if image is None:
            self.logo = None
            return
        if self.logo:
            self.logo.switch_image(image)
        else:
            self.logo = gui.Logo(image, (WINWIDTH - 76, 10))

    def back(self):
        get_sound_thread().play_sfx('Select 4')
        game.memory['info_menu_state'] = self.state
        game.memory['current_unit'] = self.unit
        if self.unit.position and not game.is_roam():
            game.cursor.set_pos(self.unit.position)
        game.state.change('transition_pop')

    def take_input(self, event):
        first_push = self.fluid.update()
        directions = self.fluid.get_directions()

        self.handle_mouse()
        if self.info_flag:
            if event == 'INFO' or event == 'BACK':
                get_sound_thread().play_sfx('Info Out')
                self.info_graph.set_transition_out()
                self.info_flag = False
                return
            
            if event == 'AUX':
                self.info_graph.switch_info()
                get_sound_thread().play_sfx('Select 6')

            if 'RIGHT' in directions:
                if self.info_graph.move_right():
                    get_sound_thread().play_sfx('Select 6')
            elif 'LEFT' in directions:
                if self.info_graph.move_left():
                    get_sound_thread().play_sfx('Select 6')
            elif 'UP' in directions:
                if self.info_graph.move_up():
                    get_sound_thread().play_sfx('Select 6')
            elif 'DOWN' in directions:
                if self.info_graph.move_down():
                    get_sound_thread().play_sfx('Select 6')

        elif not self.transition:
            if event == 'INFO':
                get_sound_thread().play_sfx('Info In')
                self.info_graph.set_transition_in()
                self.info_flag = True
                return
            elif event == 'AUX':
                if self.state == 'personal_data' and self.unit.team == 'player' and DB.constants.value('growth_info'):
                    get_sound_thread().play_sfx('Select 3')
                    self.growth_flag = not self.growth_flag
                    if self.growth_flag:
                        self.info_graph.set_current_state('growths')
                    else:
                        self.info_graph.set_current_state('personal_data')
            elif event == 'BACK':
                if self.rescuer:
                    self.move_up()
                else:
                    self.back()
                    return
            elif event == 'SELECT':
                mouse_position = get_input_manager().get_mouse_position()
                if mouse_position:
                    mouse_x, mouse_y = mouse_position
                    if mouse_x <= 16:
                        self.move_left()
                    elif mouse_x >= WINWIDTH - 16:
                        self.move_right()
                    elif mouse_y <= 16:
                        self.move_up()
                    elif mouse_y >= WINHEIGHT - 16:
                        self.move_down()
                if not self.transition:
                    if self.unit.traveler:
                        self.move_traveler()

            if 'RIGHT' in directions:
                self.move_right()
            elif 'LEFT' in directions:
                self.move_left()
            elif 'DOWN' in directions:
                self.move_down()
            elif 'UP' in directions:
                self.move_up()

    def move_left(self):
        if len(self.page_ids) > 1:
            get_sound_thread().play_sfx('Status_Page_Change')
            index = self.page_ids.index(self.state) if self.state in self.page_ids else 0
            new_index = (index - 1) % len(self.page_ids)
            self.next_state = self.page_ids[new_index]
            self.info_graph.last_bb = None
            self.transition = 'LEFT'
            self.left_arrow.pulse()
            self.switch_logo(self.next_state)

    def move_right(self):
        if len(self.page_ids) > 1:
            get_sound_thread().play_sfx('Status_Page_Change')
            index = self.page_ids.index(self.state) if self.state in self.page_ids else 0
            new_index = (index + 1) % len(self.page_ids)
            self.next_state = self.page_ids[new_index]
            self.info_graph.last_bb = None
            self.transition = 'RIGHT'
            self.right_arrow.pulse()
            self.switch_logo(self.next_state)

    def _validate_state_for_unit(self, unit):
        next_ids = [pid for pid, _ in self._resolve_pages(unit)]
        if self.state not in next_ids:
            self.state = next_ids[0]
            self.switch_logo(self.state)

    def move_down(self):
        get_sound_thread().play_sfx('Status_Character')
        if self.rescuer:
            new_index = self.scroll_units.index(self.rescuer)
            self.rescuer = None
        elif len(self.scroll_units) > 1:
            index = self.scroll_units.index(self.unit)
            new_index = (index + 1) % len(self.scroll_units)
        else:
            return
        self.next_unit = self.scroll_units[new_index]
        self._validate_state_for_unit(self.next_unit)
        self.transition = 'UP'

    def move_up(self):
        get_sound_thread().play_sfx('Status_Character')
        if self.rescuer:
            new_index = self.scroll_units.index(self.rescuer)
            self.rescuer = None
        elif len(self.scroll_units) > 1:
            index = self.scroll_units.index(self.unit)
            new_index = (index - 1) % len(self.scroll_units)
        else:
            return
        self.next_unit = self.scroll_units[new_index]
        self._validate_state_for_unit(self.next_unit)
        self.transition = 'DOWN'

    def move_traveler(self):
        get_sound_thread().play_sfx('Status_Character')
        self.rescuer = self.unit
        self.next_unit = game.get_unit(self.unit.traveler)
        self._validate_state_for_unit(self.next_unit)
        self.transition = 'DOWN'

    def handle_mouse(self):
        mouse_position = get_input_manager().get_mouse_position()
        if not mouse_position:
            return
        if self.info_flag:
            self.info_graph.handle_mouse(mouse_position)

    def update(self):
        if self.next_unit:
            self.transition_counter += 1
            if self.next_unit == self.unit:
                if self.transition_counter == 1:
                    self.transparency = .75
                    self.scroll_offset_y = -80 if self.transition == 'DOWN' else 80
                elif self.transition_counter == 2:
                    self.transparency = .6
                    self.scroll_offset_y = -32 if self.transition == 'DOWN' else 32
                elif self.transition_counter == 3:
                    self.transparency = .48
                    self.scroll_offset_y = -16 if self.transition == 'DOWN' else 16
                elif self.transition_counter == 4:
                    self.transparency = .15
                    self.scroll_offset_y = -4 if self.transition == 'DOWN' else 4
                elif self.transition_counter == 5:
                    self.scroll_offset_y = 0
                else:
                    self.transition = None
                    self.transparency = 0
                    self.next_unit = None
                    self.transition_counter = 0
            else:
                if self.transition_counter == 1:
                    self.transparency = .15
                elif self.transition_counter == 2:
                    self.transparency = .48
                elif self.transition_counter == 3:
                    self.transparency = .6
                    self.scroll_offset_y = 8 if self.transition == 'DOWN' else -8
                elif self.transition_counter == 4:
                    self.transparency = .75
                    self.scroll_offset_y = 16 if self.transition == 'DOWN' else -16
                elif self.transition_counter < 8:
                    self.transparency = 1.
                    self.scroll_offset_y = WINHEIGHT if self.transition == 'DOWN' else -WINHEIGHT
                else:
                    self.unit = self.next_unit
                    self._refresh_pages(self.unit)
                    if self.state not in self.page_ids:
                        self.state = self.page_ids[0]
                    self.info_graph.set_current_state(self._graph_state_for())
                    self.switch_logo(self.state)
                    self.reset_surfs(keep_last_info_graph_aabb=True)
                    self.transition_counter = 0

        elif self.next_state is not None:
            self.transition_counter += 1
            in_offsets = (104, 72, 56, 40, 24, 16, 8)
            if self.next_state == self.state:
                counter = self.transition_counter - 1
                if 0 <= counter < len(in_offsets):
                    self.scroll_offset_x = in_offsets[counter] if self.transition == 'RIGHT' else -in_offsets[counter]
                else:
                    self.transition = None
                    self.scroll_offset_x = 0
                    self.next_state = None
                    self.transition_counter = 0
            else:
                out_offsets = (-32, -56, -80, -96, -112)
                counter = self.transition_counter - 1
                if 0 <= counter < len(out_offsets):
                    self.scroll_offset_x = out_offsets[counter] if self.transition == 'RIGHT' else -out_offsets[counter]
                else:
                    self.state = self.next_state
                    self.info_graph.set_current_state(self._graph_state_for())
                    self.transition_counter = 1
                    self.scroll_offset_x = in_offsets[0] if self.transition == 'RIGHT' else -in_offsets[0]

    def _shift_registered_bbs(self, graph_state: str, start_idx: int, dx: int, dy: int):
        if dx == 0 and dy == 0:
            return
        for bb in self.info_graph.registry.get(graph_state, [])[start_idx:]:
            ax, ay, aw, ah = bb.aabb
            bb.aabb = (ax + dx, ay + dy, aw, ah)

    def _get_page_slot_renderers(
        self,
        page_offset: Tuple[int, int] = (0, 0),
        graph_state: Optional[str] = None,
        register_help: bool = True,
    ):
        ox, oy = int(page_offset[0]), int(page_offset[1])
        target_state = graph_state or self._graph_state_for()
        self.info_graph.registry.setdefault(target_state, [])
        if not hasattr(self, '_custom_slot_surfs'):
            self._custom_slot_surfs = {}

        def _run_slot(slot_key: str, rect: Rect, build_fn, dy_adjust: int = 0):
            cache_key = (target_state, slot_key, rect)
            cached_surf = self._custom_slot_surfs.get(cache_key)
            if cached_surf is None:
                prev = len(self.info_graph.registry.get(target_state, []))
                had_first = any(bb.first for bb in self.info_graph.registry.get(target_state, []))
                cached_surf = build_fn()
                if register_help:
                    self._shift_registered_bbs(target_state, prev, ox + rect[0] - 96, oy + rect[1] + dy_adjust)
                    if had_first:
                        for bb in self.info_graph.registry.get(target_state, [])[prev:]:
                            bb.first = False
                else:
                    del self.info_graph.registry[target_state][prev:]
                self._custom_slot_surfs[cache_key] = cached_surf
            return cached_surf

        def _personal(dest, rect, _elem, _ctx):
            use_growths = bool(self.growth_flag and self.state == 'personal_data')
            slot_key = 'growths' if use_growths else 'personal_data'
            surf = _run_slot(
                slot_key,
                rect,
                lambda: self.create_personal_data_surf(
                    growths=use_growths,
                    panel_width=rect[2],
                    panel_height=rect[3],
                    top_offset=4,
                    graph_state=target_state,
                ),
            )
            if not use_growths:
                self.draw_stat_surf(surf, panel_width=rect[2], top_offset=4)
            dest.blit(surf, (rect[0], rect[1]))

        def _growths(dest, rect, _elem, _ctx):
            surf = _run_slot(
                'growths',
                rect,
                lambda: self.create_personal_data_surf(
                    growths=True,
                    panel_width=rect[2],
                    panel_height=rect[3],
                    top_offset=4,
                    graph_state=target_state,
                ),
            )
            dest.blit(surf, (rect[0], rect[1]))

        def _fatigue(dest, rect, _elem, _ctx):
            if DB.constants.value('fatigue') and self.unit.team == 'player' and game.game_vars.get('_fatigue'):
                surf = _run_slot('fatigue', rect, lambda: self.create_fatigue_surf())
                dest.blit(surf, (rect[0], rect[1]))

        def _equipment(dest, rect, _elem, _ctx):
            surf = _run_slot(
                'equipment',
                rect,
                lambda: self.create_equipment_surf(
                    panel_width=rect[2],
                    panel_height=rect[3],
                    top_offset=4,
                    graph_state=target_state,
                ),
            )
            dest.blit(surf, (rect[0], rect[1]))

        def _wexp(dest, rect, _elem, _ctx):
            surf = _run_slot(
                'wexp',
                rect,
                lambda: self.create_wexp_surf(panel_width=rect[2], graph_state=target_state),
                dy_adjust=-24,
            )
            dest.blit(surf, (rect[0], rect[1]))

        def _supports(dest, rect, _elem, _ctx):
            surf = _run_slot(
                'supports',
                rect,
                lambda: self.create_support_surf(
                    panel_width=rect[2],
                    panel_height=rect[3],
                    top_offset=4,
                    graph_state=target_state,
                ),
            )
            dest.blit(surf, (rect[0], rect[1]))

        def _skills(dest, rect, _elem, _ctx):
            surf = _run_slot(
                'skills',
                rect,
                lambda: self.create_skill_surf(
                    panel_width=rect[2],
                    panel_height=rect[3],
                    top_offset=4,
                    graph_state=target_state,
                ),
            )
            dest.blit(surf, (rect[0], rect[1]))

        def _notes(dest, rect, _elem, _ctx):
            surf = _run_slot(
                'notes',
                rect,
                lambda: self.create_notes_surf(
                    panel_width=rect[2],
                    panel_height=rect[3],
                    top_offset=4,
                    graph_state=target_state,
                ),
            )
            dest.blit(surf, (rect[0], rect[1]))

        return {
            'personal_data': _personal,
            'growths': _growths,
            'fatigue': _fatigue,
            'equipment': _equipment,
            'wexp': _wexp,
            'supports': _supports,
            'skills': _skills,
            'notes': _notes,
        }

    def _render_custom_page(self, page_screen: UIScreenPrefab, page_w: int, page_h: int,
                            page_offset: Tuple[int, int]):
        graph_state = self._graph_state_for()
        cache_key = (graph_state, page_w, page_h, page_offset)
        cached = self.custom_page_surfs.get(cache_key)
        if cached is not None:
            return cached
        self.info_graph.registry.setdefault(graph_state, [])
        need_help = graph_state not in self._registered_page_help
        slot_bb_start = len(self.info_graph.registry.get(graph_state, []))
        page_idx = self.page_ids.index(self.state) if self.state in self.page_ids else 0
        ctx = self._build_ui_context(
            self.unit,
            page_id=self.state,
            page_title=page_screen.name or self.state.replace('_', ' ').title(),
            page_index=page_idx,
            page_count=len(self.page_ids),
        )
        vp = make_viewport(max(1, page_w), max(1, page_h))
        rendered = DEFAULT_RENDERER.render_screen(
            page_screen, ctx, viewport=vp,
            slot_renderers=self._get_page_slot_renderers(
                page_offset=page_offset,
                graph_state=graph_state,
                register_help=need_help,
            ),
            use_cache=False,
        )
        page_surf = engine.create_surface((max(1, page_w), max(1, page_h)), transparent=True)
        sx, sy, _, _ = rendered.layout.screen_rect
        page_surf.blit(rendered.surface, (sx, sy))
        self.custom_page_surfs[cache_key] = page_surf
        if need_help:
            if sx != 0 or sy != 0:
                self._shift_registered_bbs(graph_state, slot_bb_start, sx, sy)
            ox, oy = int(page_offset[0]), int(page_offset[1])
            plain_regions = []
            items_by_uid = {str(getattr(it, 'uid', '')): it for it in getattr(self.unit, 'items', [])}
            first_registered = any(bb.first for bb in self.info_graph.registry.get(graph_state, []))
            for reg in rendered.help_regions_in_viewport():
                if reg.text.startswith('__item_help__:'):
                    uid_key = reg.text.split(':', 1)[1]
                    item_obj = items_by_uid.get(uid_key)
                    if item_obj is not None:
                        rx, ry, rw, rh = reg.rect
                        dlg_list = build_dialog_list(item_obj, PageType.ITEM, unit=self.unit)
                        self.info_graph.register((rx + ox, ry + oy, rw, rh), dlg_list, graph_state, first=(not first_registered))
                        first_registered = True
                        continue
                plain_regions.append(reg)
            register_with_info_graph(
                self.info_graph,
                plain_regions,
                graph_state,
                offset=page_offset,
                first_nid=('' if first_registered else None),
            )
            self._registered_page_help.add(graph_state)
        return page_surf

    def _draw_builtin_page(self, main_surf):
        if self.state == 'personal_data':
            if self.growth_flag:
                if not self.growths_surf:
                    self.growths_surf = self.create_personal_data_surf(growths=True)
                self.draw_growths_surf(main_surf)
            else:
                if not self.personal_data_surf:
                    self.personal_data_surf = self.create_personal_data_surf()
                self.draw_stat_surf(self.personal_data_surf)
                self.draw_personal_data_surf(main_surf)
            if DB.constants.value('fatigue') and self.unit.team == 'player' and \
                    game.game_vars.get('_fatigue'):
                if not self.fatigue_surf:
                    self.fatigue_surf = self.create_fatigue_surf()
                self.draw_fatigue_surf(main_surf)

        elif self.state == 'equipment':
            if not self.equipment_surf:
                self.equipment_surf = self.create_equipment_surf()
            self.draw_equipment_surf(main_surf)

        elif self.state == 'supports_wlvl':
            if not self.wexp_surf:
                self.wexp_surf = self.create_wexp_surf()
            self.draw_wexp_surf(main_surf)
            if not self.support_surf:
                self.support_surf = self.create_support_surf()
            self.draw_support_surf(main_surf)

        elif self.state == 'skills':
            if not self.skill_surf:
                self.skill_surf = self.create_skill_surf()
            self.draw_skill_surf(main_surf)

        elif self.state == 'notes':
            if not self.notes_surf:
                self.notes_surf = self.create_notes_surf()
            self.draw_notes_surf(main_surf)

    def _draw_custom_shell(self, surf):
        for pid in self.page_ids:
            self.info_graph.registry.setdefault(pid, [])
        self.info_graph.registry.setdefault('growths', [])

        page_screen = self._get_page_screen(self.state)
        page_idx = self.page_ids.index(self.state) if self.state in self.page_ids else 0
        page_title = (page_screen.name if page_screen and page_screen.name else self.state.replace('_', ' ').title())
        ctx = self._build_ui_context(
            self.unit, page_id=self.state, page_title=page_title,
            page_index=page_idx, page_count=len(self.page_ids),
        )
        vp = get_runtime_viewport(game)
        num_states = len(self.page_ids)
        pre_render_counts = {s: len(bbs) for s, bbs in self.info_graph.registry.items()}

        def _bg(dest, rect, _elem, _ctx):
            if self.bg:
                self.bg.draw(dest)
            else:
                dest.blit(SPRITES.get('bg_black'), (rect[0], rect[1]))

        def _portrait_section(dest, rect, _elem, _ctx):
            if not self.portrait_surf:
                prev_all = {s: len(bbs) for s, bbs in self.info_graph.registry.items()}
                self.portrait_surf = self.create_portrait_section()
                if rect[0] != 0 or rect[1] != 0:
                    for s, start_i in prev_all.items():
                        self._shift_registered_bbs(s, start_i, rect[0], rect[1])
            section = self.portrait_surf.copy()
            if self.transparency:
                section = image_mods.make_translucent(section, self.transparency)
            dest.blit(section, (rect[0], rect[1] + self.scroll_offset_y))

        def _portrait(dest, rect, _elem, _ctx):
            im, offset = None, (0, 0)
            if not self.current_portrait:
                portrait = RESOURCES.portraits.get(self.unit.portrait_nid)
                if portrait:
                    self.current_portrait = InfoMenuPortrait(portrait, DB.constants.value('info_menu_blink'))
                else:
                    im, offset = icons.get_portrait(self.unit)
            if self.current_portrait:
                self.current_portrait.update()
                im = self.current_portrait.create_image()
                offset = self.current_portrait.portrait.get_info_coord()
            if im:
                im_surf = engine.subsurface(im, (*offset, INFO_PORTRAIT_WIDTH, INFO_PORTRAIT_HEIGHT))
                if self.transparency:
                    im_surf = image_mods.make_translucent(im_surf, self.transparency)
                px = rect[0] + (rect[2] - im_surf.get_width()) // 2
                py = rect[1] + (rect[3] - im_surf.get_height()) // 2 + self.scroll_offset_y
                dest.blit(im_surf, (px, py))

        def _hp_section(dest, rect, _elem, _ctx):
            if self.state == 'personal_data' and self.growth_flag:
                if not self.hp_growth_surf:
                    self.hp_growth_surf = self.create_hp_section(growths=True)
                hp_s = self.hp_growth_surf
            else:
                if not self.hp_surf:
                    self.hp_surf = self.create_hp_section()
                hp_s = self.hp_surf
            if not self._shell_help_registered and not getattr(_elem, 'help_text', ''):
                hp_desc = text_funcs.translate_and_text_evaluate('HP_desc', unit=self.unit)
                self.info_graph.register((rect[0], rect[1], max(rect[2], 64), max(rect[3], 16)), hp_desc, 'all')
            if self.transparency:
                hp_s = image_mods.make_translucent(hp_s, self.transparency)
            dest.blit(hp_s, (rect[0], rect[1] + self.scroll_offset_y))

        def _map_sprite(dest, rect, _elem, _ctx):
            if not self.transparency:
                active_sprite = self.unit.sprite.create_image('active')
                px = rect[0] + (rect[2] - active_sprite.get_width()) // 2
                py = rect[1] + (rect[3] - active_sprite.get_height()) // 2 + self.scroll_offset_y
                dest.blit(active_sprite, (px, py))

        def _page_header(dest, rect, _elem, _ctx):
            if self.logo:
                self.logo.update()
                img = getattr(self.logo, 'image', None)
                if img is not None:
                    dest.blit(img, (rect[0] + (rect[2] - img.get_width()) // 2,
                                    rect[1] + (rect[3] - img.get_height()) // 2))
                else:
                    self.logo.draw(dest)
            else:
                render_text(dest, [self.font_name], [page_title], [None],
                            (rect[0] + rect[2] // 2, rect[1]), HAlignment.CENTER)

        def _page_arrows(dest, rect, _elem, _ctx):
            if num_states > 1:
                self.left_arrow.topleft = (rect[0], rect[1])
                self.right_arrow.topleft = (max(rect[0], rect[0] + rect[2] - 8), rect[1])
                self.draw_top_arrows(dest)

        def _page_content(dest, rect, _elem, _ctx):
            rx, ry, rw, rh = rect
            if rw <= 0 or rh <= 0:
                return
            if page_screen is not None:
                content = self._render_custom_page(page_screen, rw, rh, (rx, ry))
            else:
                full = engine.create_surface((WINWIDTH, WINHEIGHT), transparent=True)
                self._draw_builtin_page(full)
                cw = min(rw, max(0, WINWIDTH - 96))
                ch = min(rh, WINHEIGHT)
                content = engine.subsurface(full, (96, 0, cw, ch)) if (cw > 0 and ch > 0) else engine.create_surface((1, 1), transparent=True)
            cw, ch = content.get_size()
            src_x = max(0, -self.scroll_offset_x)
            dst_x = max(0, self.scroll_offset_x)
            vis_w = min(cw - src_x, rw - dst_x)
            vis_h = min(ch, rh)
            if vis_w > 0 and vis_h > 0:
                clipped = engine.subsurface(content, (src_x, 0, vis_w, vis_h))
                dest.blit(clipped, (rx + dst_x, ry + self.scroll_offset_y))

        slot_renderers = {
            'background': _bg,
            'portrait_section': _portrait_section,
            'portrait': _portrait,
            'hp_section': _hp_section,
            'map_sprite': _map_sprite,
            'page_header': _page_header,
            'page_arrows': _page_arrows,
            'page_content': _page_content,
        }
        rendered = DEFAULT_RENDERER.render_target(
            'info_menu', ctx, viewport=vp, slot_renderers=slot_renderers, use_cache=False
        )
        if rendered is None:
            return False
        sx, sy, _, _ = rendered.layout.screen_rect
        if sx != 0 or sy != 0:
            for s, start_i in pre_render_counts.items():
                self._shift_registered_bbs(s, start_i, sx, sy)
        if not self._shell_help_registered:
            regions = list(rendered.help_regions_in_viewport())
            registered_nids = {r.nid for r in regions}
            # Fallback for older saved info_menu_shell prefabs whose standard text elements
            # predate default help_text bindings: keep their tooltips tracking element position.
            fallback_specs = (
                ('unit_name', '{unit_display_name}', ctx.local_args.get('unit_desc', '')),
                ('class_name', '{class_name}', ctx.local_args.get('class_desc', '')),
                ('lv_exp', '{level}', ctx.local_args.get('lv_desc', '')),
            )
            shell_screens = DB.ui_screens.find_by_target('info_menu') if DB.ui_screens else []
            active_shell = shell_screens[0] if shell_screens else None
            if active_shell is not None:
                from app.engine.ui.help import HelpRegion
                for elem in active_shell.iter_elements():
                    if not elem.visible or elem.element_type != 'text' or elem.nid in registered_nids:
                        continue
                    if getattr(elem, 'help_text', ''):
                        continue
                    txt_val = getattr(elem, 'text', '') or ''
                    for f_nid, f_token, f_desc in fallback_specs:
                        if f_desc and (elem.nid == f_nid or f_token in txt_val):
                            erect = rendered.layout.rect_in_viewport(elem.nid)
                            if erect is not None:
                                regions.append(HelpRegion(nid=elem.nid, rect=erect, text=str(f_desc)))
                                registered_nids.add(elem.nid)
                            break
            register_with_info_graph(self.info_graph, regions, 'all', first_nid='')
            self._shell_help_registered = True
        surf.blit(rendered.surface, (sx, sy))
        return True

    def draw(self, surf):
        if DB.ui_screens and DB.ui_screens.find_by_target('info_menu') and self._draw_custom_shell(surf):
            if self.info_graph.current_bb or self.info_graph.last_bb:
                self.info_graph.draw(surf)
            if not self.transition:
                self.mouse_indicator.draw(surf)
            return surf

        if self.bg:
            self.bg.draw(surf)
        else:
            surf.blit(SPRITES.get('bg_black'), (0, 0))

        num_frames = 8
        blend_perc = abs(num_frames - ((engine.get_time()/134) % (num_frames * 2))) / float(num_frames)
        sprite = SPRITES.get('info_menu_flash')
        im = image_mods.make_translucent_blend(sprite, 128. * blend_perc)
        surf.blit(im, (98, 0), None, engine.BLEND_RGB_ADD)

        self.draw_portrait(surf)
        self.draw_slide(surf)

        if self.info_graph.current_bb or self.info_graph.last_bb:
            self.info_graph.draw(surf)

        if not self.transition:
            self.mouse_indicator.draw(surf)

        return surf

    def draw_portrait(self, surf):
        if not self.portrait_surf:
            self.portrait_surf = self.create_portrait_section()
        portrait_surf = self.portrait_surf.copy()
        hp_y = 158
        if self.state == 'personal_data' and self.growth_flag:
            if not self.hp_growth_surf:
                self.hp_growth_surf = self.create_hp_section(growths=True)
            portrait_surf.blit(self.hp_growth_surf, (8, hp_y))
        else:
            if not self.hp_surf:
                self.hp_surf = self.create_hp_section()
            portrait_surf.blit(self.hp_surf, (8, hp_y))

        if not self.current_portrait:
            portrait = RESOURCES.portraits.get(self.unit.portrait_nid)
            if portrait:
                self.current_portrait = InfoMenuPortrait(portrait, DB.constants.value('info_menu_blink'))
            else:
                im, offset = icons.get_portrait(self.unit)
        if self.current_portrait:
            self.current_portrait.update()
            im = self.current_portrait.create_image()
            offset = self.current_portrait.portrait.get_info_coord()
        if im:
            im_surf = engine.subsurface(im, (*offset, INFO_PORTRAIT_WIDTH, INFO_PORTRAIT_HEIGHT))
            portrait_surf.blit(im_surf, (8 + (INFO_PORTRAIT_WIDTH - im_surf.get_width()) // 2,
                                         8 + (INFO_PORTRAIT_HEIGHT- im_surf.get_height())// 2))

        if self.transparency:
            im = image_mods.make_translucent(portrait_surf, self.transparency)
            surf.blit(im, (0, self.scroll_offset_y))
        else:
            surf.blit(portrait_surf, (0, self.scroll_offset_y))

        if not self.transparency:
            active_sprite = self.unit.sprite.create_image('active')
            x_pos = 48 - active_sprite.get_width() // 2
            y_pos = WINHEIGHT - 64
            surf.blit(active_sprite, (x_pos, y_pos + self.scroll_offset_y))

    def growth_colors(self, value: int) -> str:
        color = 'yellow'
        if value <= 20:
            color = 'red-orange'
        elif value <= 30:
            color = 'light-red'
        elif value <= 40:
            color = 'pink-orange'
        elif value <= 50:
            color = 'light-orange'
        elif value <= 60:
            color = 'corn-yellow'
        elif value <= 70:
            color = 'light-green'
        elif value <= 80:
            color = 'olive-green'
        elif value <= 90:
            color = 'soft-green'
        else:  # > 90
            color = 'yellow-green'
        return color

    def get_stat_label_color(self, stat_nid: str, growths: bool = False, default_color: str = 'yellow') -> str:
        stat_obj = DB.stats.get(stat_nid)
        if not stat_obj:
            return default_color
        has_growth_colors = bool(stat_obj.growth_colors)
        has_colored_stat = bool(stat_obj.colored_stat)
        stat_color = stat_obj.stat_color or default_color

        if growths:
            # 1. Growth view: dynamic growth gradient takes precedence if enabled for player unit
            if has_growth_colors and self.unit.team == 'player':
                rate = unit_funcs.growth_rate(self.unit, stat_nid)
                return self.growth_colors(rate)
            # 2. If Colored Stat is enabled, use custom stat color
            if has_colored_stat:
                return stat_color
            # 3. Fallback to default
            return default_color
        else:
            # 1. Standard view: custom stat color takes precedence if enabled
            if has_colored_stat:
                return stat_color
            # 2. If Colored Stat is disabled but Colored Growths is enabled, follow growth intervals
            if has_growth_colors and self.unit.team == 'player':
                rate = unit_funcs.growth_rate(self.unit, stat_nid)
                return self.growth_colors(rate)
            # 3. Fallback to default
            return default_color

    def _info_color(self, vanilla_color: str) -> str:
        """Preserve vanilla GBA accent colors when ui_info uses default white,
        while honoring custom palettes explicitly chosen for ui_info."""
        assigned = FONT[self.font_name].default_color if self.font_name in FONT else None
        if assigned and assigned != 'white':
            return assigned
        return vanilla_color

    def create_portrait_section(self):
        surf = engine.create_surface((96, WINHEIGHT), transparent=True)
        info_unit = SPRITES.get('info_unit')

        val_color = self._info_color('blue')
        name_y = 86
        class_y = 110
        lvl_y = 134
        hp_y = 158
        platform_x = 48 - 15  # Centered in 96px column
        platform_y = WINHEIGHT - 32  # 208

        surf.blit(engine.subsurface(info_unit, (0, 0, 40, 14)), (8, lvl_y + 2))  # Lv and E
        surf.blit(engine.subsurface(info_unit, (0, 14, 24, 14)), (8, hp_y))  # HP

        render_text(surf, [self.font_name], [self.unit.name], [None], (48, name_y), HAlignment.CENTER)
        unit_desc = text_funcs.translate_and_text_evaluate(self.unit.desc, self=self.unit, unit=self.unit)
        self.info_graph.register((24, name_y, 52, 24), unit_desc, 'all')
        class_obj = DB.classes.get(self.unit.klass)
        render_text(surf, [self.font_name], [class_obj.name], [None], (8, class_y))
        class_desc = text_funcs.translate_and_text_evaluate(class_obj.desc, self=class_obj, unit=self.unit)
        self.info_graph.register((8, class_y, 72, 16), class_desc, 'all')
        render_text(surf, [self.font_name], [str(self.unit.level)], [val_color], (39, lvl_y), HAlignment.RIGHT)
        desc = text_funcs.translate_and_text_evaluate('Level_desc', unit=self.unit)
        self.info_graph.register((8, lvl_y, 30, 16), desc, 'all')
        render_text(surf, [self.font_name], [str(self.unit.exp)], [val_color], (63, lvl_y), HAlignment.RIGHT)
        desc = text_funcs.translate_and_text_evaluate('Exp_desc', unit=self.unit)
        self.info_graph.register((38, lvl_y, 30, 16), desc, 'all')
        
        desc = text_funcs.translate_and_text_evaluate('HP_desc', unit=self.unit)
        self.info_graph.register((8, hp_y, 72, 16), desc, 'all')

        surf.blit(SPRITES.get('status_platform'), (platform_x, platform_y))
        affinity = DB.affinities.get(self.unit.affinity)
        if affinity:
            icons.draw_item(surf, affinity, (78, name_y + 1))
            affinity_desc = text_funcs.translate_and_text_evaluate(affinity.desc, self=affinity, unit=self.unit)
            self.info_graph.register((76, name_y, 16, 16), affinity_desc, 'all')
        return surf

    def create_hp_section(self, growths=False):
        surf = engine.create_surface((64, 16), transparent=True)
        if growths:
            icons.draw_growth(surf, 'HP', self.unit, (39, 0), percent=True)
            return surf

        surf.blit(engine.subsurface(SPRITES.get('info_unit'), (24, 14, 16, 14)), (24, 0))  # Slash
        current_hp = str(self.unit.get_hp())
        max_hp = str(self.unit.get_max_hp())
        if text_width(self.font_name, current_hp) > 14 or text_width(self.font_name, max_hp) > 14:
            hp_font = 'narrow'
        else:
            hp_font = self.font_name
        val_color = self._info_color('blue')
        render_text(surf, [hp_font], [current_hp], [val_color], (31, 0), HAlignment.RIGHT)
        render_text(surf, [hp_font], [max_hp], [val_color], (55, 0), HAlignment.RIGHT)
        return surf

    def draw_top_arrows(self, surf):
        self.left_arrow.draw(surf)
        self.right_arrow.draw(surf)

    def draw_slide(self, surf):
        top_surf = engine.create_surface((WINWIDTH, WINHEIGHT), transparent=True)
        main_surf = engine.copy_surface(top_surf)

        top_surf.blit(SPRITES.get('info_title_background'), (WINWIDTH - 128, 8))
        if self.logo:
            self.logo.update()
            self.logo.draw(top_surf)
        num_states = len(self.page_ids)
        page_idx = self.page_ids.index(self.state) if self.state in self.page_ids else 0
        page = str(page_idx + 1) + '/' + str(num_states)
        typeface = 'number_small4' if 'number_small4' in FONT else 'small'
        render_text(top_surf, [typeface], [page], [], (WINWIDTH - 4, 13), HAlignment.RIGHT)

        if num_states > 1:
            self.draw_top_arrows(top_surf)

        page_screen = self._get_page_screen(self.state)
        if page_screen is not None:
            custom_surf = self._render_custom_page(page_screen, max(1, WINWIDTH - 96), WINHEIGHT, (96, 0))
            main_surf.blit(custom_surf, (96, 0))
        else:
            self._draw_builtin_page(main_surf)

        offset_x = max(96, 96 - self.scroll_offset_x)
        main_surf = engine.subsurface(main_surf, (offset_x, 0, main_surf.get_width() - offset_x, WINHEIGHT))
        surf.blit(main_surf, (max(96, 96 + self.scroll_offset_x), self.scroll_offset_y))
        if self.transparency:
            top_surf = image_mods.make_translucent(top_surf, self.transparency)
        surf.blit(top_surf, (0, self.scroll_offset_y)) 

    def draw_stat_surf(self, surf, panel_width: Optional[int] = None, top_offset: int = 24):
        surf_w = panel_width if panel_width else (WINWIDTH - 96)
        col_width = (surf_w - 16) // 2
        val_offset = col_width * 39 // 64
        col1_val_x = 8 + val_offset
        col2_val_x = 8 + col_width + val_offset
        for idx, stat_nid in enumerate(self.left_stats):
            icons.draw_stat(surf, stat_nid, self.unit, (col1_val_x, 16 * idx + top_offset))

        for idx, stat_nid in enumerate(self.right_stats):
            icons.draw_stat(surf, stat_nid, self.unit, (col2_val_x, 16 * idx + top_offset))

    def create_personal_data_surf(
        self,
        growths=False,
        panel_width: Optional[int] = None,
        panel_height: Optional[int] = None,
        top_offset: int = 24,
        graph_state: Optional[str] = None,
    ):
        if graph_state:
            state = graph_state
        elif growths:
            state = 'growths'
        else:
            state = 'personal_data'

        surf_w = panel_width if panel_width else (WINWIDTH - 96)
        surf_h = panel_height if panel_height else WINHEIGHT
        surf = engine.create_surface((surf_w, surf_h), transparent=True)

        lbl_color = self._info_color('yellow')
        val_color = self._info_color('blue')
        col_width = (surf_w - 16) // 2
        col1_x = 8
        col2_x = col1_x + col_width
        val_offset = col_width * 39 // 64
        col1_val_x = col1_x + val_offset
        col2_val_x = col2_x + val_offset
        max_groove = col_width - 22
        groove_x = col1_x + 19
        for idx, stat_nid in enumerate(self.left_stats):
            curr_stat = DB.stats.get(stat_nid)
            row_y = 16 * idx + top_offset
            if growths:
                icons.draw_growth(surf, stat_nid, self.unit, (col1_val_x, row_y))
            else:
                highest_stat = curr_stat.maximum
                max_stat = self.unit.get_stat_cap(stat_nid)
                if max_stat > 0:
                    total_length = int(max_stat / highest_stat * max_groove)
                    base_value = self.unit.stats.get(stat_nid, 0)
                    subtle_stat_bonus = self.unit.subtle_stat_bonus(stat_nid)
                    base_value += subtle_stat_bonus
                    frac = utils.clamp(base_value / max_stat, 0, 1)
                    build_groove(surf, (groove_x, row_y + 8), total_length, frac)

            name = curr_stat.name
            color = self.get_stat_label_color(stat_nid, growths=growths, default_color=lbl_color)
            render_text(surf, [self.font_name], [name], [color], (col1_x, row_y))
            if growths:
                contribution = unit_funcs.growth_contribution(self.unit, stat_nid)
            else:
                base_value = self.unit.stats.get(stat_nid, 0)
                subtle_stat_bonus = self.unit.subtle_stat_bonus(stat_nid)
                base_value += subtle_stat_bonus
                contribution = self.unit.stat_contribution(stat_nid)
                contribution['Base Value'] = base_value
            desc_text = text_funcs.translate_and_text_evaluate(curr_stat.desc, self=curr_stat, unit=self.unit)
            help_box = functools.partial(help_menu.StatDialog, desc_text or ('%s_desc' % stat_nid), contribution)
            self.info_graph.register((96 + col1_x, row_y, col_width, 16), help_box, state, first=(idx == 0))

        for idx, stat_nid in enumerate(self.right_stats):
            curr_stat = DB.stats.get(stat_nid)
            row_y = 16 * idx + top_offset

            name = curr_stat.name
            color = self.get_stat_label_color(stat_nid, growths=growths, default_color=lbl_color)
            render_text(surf, [self.font_name], [name], [color], (col2_x, row_y))
            if growths:
                icons.draw_growth(surf, stat_nid, self.unit, (col2_val_x, row_y))
                contribution = unit_funcs.growth_contribution(self.unit, stat_nid)
            else:
                base_value = self.unit.stats.get(stat_nid, 0)
                subtle_stat_bonus = self.unit.subtle_stat_bonus(stat_nid)
                base_value += subtle_stat_bonus
                contribution = self.unit.stat_contribution(stat_nid)
                contribution['Base Value'] = base_value
            desc_text = text_funcs.translate_and_text_evaluate(curr_stat.desc, self=curr_stat, unit=self.unit)
            help_box = functools.partial(help_menu.StatDialog, desc_text or ('%s_desc' % stat_nid), contribution)
            self.info_graph.register((96 + col2_x, row_y, col_width, 16), help_box, state)

        other_stats = []
        if DB.constants.value('enable_rating'):
            other_stats.append('RAT')
        if DB.constants.value('talk_display'):
            other_stats.insert(0, 'TALK')
        if DB.constants.value('pairup'):
            if DB.constants.value('attack_stance_only'):
                pass
            else:
                other_stats.insert(0, 'GAUGE')
                other_stats.insert(0, 'TRV')
        else:
            other_stats.insert(0, 'AID')
            other_stats.insert(0, 'TRV')
        if self.unit.get_max_mana() > 0:
            other_stats.insert(0, 'MANA')
        if DB.constants.value('lead'):
            other_stats.append('LEAD')

        other_stats = other_stats[:6 - len(self.right_stats)]

        for idx, stat in enumerate(other_stats):
            true_idx = idx + len(self.right_stats)
            row_y = 16 * true_idx + top_offset

            if stat == 'TRV':
                if self.unit.traveler:
                    trav = game.get_unit(self.unit.traveler)
                    render_text(surf, [self.font_name], [trav.name], [val_color], (col2_x + 24, row_y))
                else:
                    render_text(surf, [self.font_name], ['--'], [val_color], (col2_val_x, row_y), HAlignment.RIGHT)
                render_text(surf, [self.font_name], [text_funcs.translate('Trv')], [lbl_color], (col2_x, row_y))
                desc = text_funcs.translate_and_text_evaluate('Trv_desc', unit=self.unit)
                self.info_graph.register((96 + col2_x, row_y, col_width, 16), desc, state)

            elif stat == 'AID':
                if growths:
                    icons.draw_growth(surf, 'HP', self.unit, (col2_val_x, row_y))
                    color = self.get_stat_label_color('HP', growths=growths, default_color=lbl_color)
                    render_text(surf, [self.font_name], [text_funcs.translate('HP')], [color], (col2_x, row_y))
                    desc = text_funcs.translate_and_text_evaluate('HP_desc', unit=self.unit)
                    self.info_graph.register((96 + col2_x, row_y, col_width, 16), desc, state)
                else:
                    aid = equations.parser.rescue_aid(self.unit)
                    render_text(surf, [self.font_name], [str(aid)], [val_color], (col2_val_x, row_y), HAlignment.RIGHT)

                for tag in self.unit.tags:
                    if ('aid_icon_%s' % tag) in SPRITES:
                        aid_surf = SPRITES.get('aid_icon_%s' % tag)
                        break
                else:
                    if 'Dragon' in self.unit.tags:
                        aid_surf = engine.subsurface(SPRITES.get('aid_icons'), (0, 48, 16, 16))
                    elif 'Flying' in self.unit.tags:
                        aid_surf = engine.subsurface(SPRITES.get('aid_icons'), (0, 32, 16, 16))
                    elif 'Mounted' in self.unit.tags:
                        aid_surf = engine.subsurface(SPRITES.get('aid_icons'), (0, 16, 16, 16))
                    else:
                        aid_surf = engine.subsurface(SPRITES.get('aid_icons'), (0, 0, 16, 16))
                surf.blit(aid_surf, (col2_val_x + 1, row_y))
                render_text(surf, [self.font_name], [text_funcs.translate('Aid')], [lbl_color], (col2_x, row_y))
                desc = text_funcs.translate_and_text_evaluate('Aid_desc', unit=self.unit)
                self.info_graph.register((96 + col2_x, row_y, col_width, 16), desc, state)

            elif stat == 'RAT':
                rat = str(equations.parser.rating(self.unit))
                render_text(surf, [self.font_name], [rat], [val_color], (col2_val_x, row_y), HAlignment.RIGHT)
                render_text(surf, [self.font_name], [text_funcs.translate('Rat')], [lbl_color], (col2_x, row_y))
                desc = text_funcs.translate_and_text_evaluate('Rating_desc', unit=self.unit)
                self.info_graph.register((96 + col2_x, row_y, col_width, 16), desc, state)

            elif stat == 'MANA':
                mana = str(self.unit.current_mana)
                render_text(surf, [self.font_name], [mana], [val_color], (col2_val_x, row_y), HAlignment.RIGHT)
                render_text(surf, [self.font_name], [text_funcs.translate('MANA')], [lbl_color], (col2_x, row_y))
                desc = text_funcs.translate_and_text_evaluate('MANA_desc', unit=self.unit)
                self.info_graph.register((96 + col2_x, row_y, col_width, 16), desc, state)

            elif stat == 'GAUGE':
                gge = str(self.unit.get_guard_gauge())
                render_text(surf, [self.font_name], [gge], [val_color], (col2_val_x, row_y), HAlignment.RIGHT)
                render_text(surf, [self.font_name], [text_funcs.translate('GAUGE')], [lbl_color], (col2_x, row_y))
                desc = text_funcs.translate_and_text_evaluate('GAUGE_desc', unit=self.unit)
                self.info_graph.register((96 + col2_x, row_y, col_width, 16), desc, state)

            elif stat == 'TALK':
                if (len([talk for talk in game.talk_options if talk[0] == self.unit.nid and talk not in game.talk_hidden]) != 0):
                    talkee = [talk for talk in game.talk_options if talk[0] == self.unit.nid][0][1]
                    render_text(surf, [self.font_name], [game.get_unit(talkee).name], [val_color], (col2_x + 24, row_y))
                else:
                    render_text(surf, [self.font_name], ['--'], [val_color], (col2_val_x, row_y), HAlignment.RIGHT)
                render_text(surf, [self.font_name], [text_funcs.translate('Talk')], [lbl_color], (col2_x, row_y))
                desc = text_funcs.translate_and_text_evaluate('Talk_desc', unit=self.unit)
                self.info_graph.register((96 + col2_x, row_y, col_width, 16), desc, state)

            elif stat == 'LEAD':
                render_text(surf, [self.font_name], [text_funcs.translate('Lead')], [lbl_color], (col2_x, row_y))
                desc = text_funcs.translate_and_text_evaluate('Lead_desc', unit=self.unit)
                self.info_graph.register((96 + col2_x, row_y, col_width, 16), desc, state)

                if growths:
                    icons.draw_growth(surf, 'LEAD', self.unit, (col2_val_x, row_y))
                else:
                    icons.draw_stat(surf, 'LEAD', self.unit, (col2_val_x, row_y))
                    lead_surf = engine.subsurface(SPRITES.get('lead_star'), (0, 0, 16, 16))
                    surf.blit(lead_surf, (col2_val_x, row_y))

        return surf

    def draw_personal_data_surf(self, surf):
        surf.blit(self.personal_data_surf, (96, 0))

    def draw_growths_surf(self, surf):
        surf.blit(self.growths_surf, (96, 0))

    def create_wexp_surf(self, panel_width: Optional[int] = None, graph_state: Optional[str] = None):
        target_state = graph_state or 'supports_wlvl'
        wexp_to_draw: List[Tuple[str, int]] = []
        for weapon, wexp in self.unit.wexp.items():
            if wexp > 0 and weapon in unit_funcs.usable_wtypes(self.unit) \
                and weapon in DB.weapons.get_visible_weapon_types():
                wexp_to_draw.append((weapon, wexp))
        surf_w = panel_width if panel_width else (WINWIDTH - 96)
        width = max(48, (surf_w - 16) // 2)
        height = 16 * 2 + 4

        surf = engine.create_surface((surf_w, height), transparent=True)
        if not wexp_to_draw:
            return surf
        counter = 0
        for y in range(0, 32, 16):
            for x in range(0, 2):
                weapon, value = wexp_to_draw[counter]
                weapon_rank = DB.weapon_ranks.get_rank_from_wexp(value)
                next_weapon_rank = DB.weapon_ranks.get_next_rank_from_wexp(value)
                if not weapon_rank:
                    perc = 0
                elif not next_weapon_rank:
                    perc = 1
                else:
                    perc = (value - weapon_rank.requirement) / (next_weapon_rank.requirement - weapon_rank.requirement)
                offset = 8 + x * width

                icons.draw_weapon(surf, weapon, (offset, 4 + y))

                build_groove(surf, (offset + 18, 10 + y), width - 24, perc)
                pos = (offset + 7 + width//2, 4 + y)
                if weapon_rank:
                    rank_role = f'weapon_rank_{weapon_rank.nid}'
                    rank_font = rank_role if rank_role in FONT else ('ui_weapon_rank' if 'ui_weapon_rank' in FONT else ('rank' if 'rank' in FONT else self.font_name))
                    render_text(surf, [rank_font], [weapon_rank.nid], [None], pos, HAlignment.CENTER)
                self.info_graph.register((96 + pos[0] - width//2 - 8, 24 + pos[1], width, 16), "%s mastery level: %d" % (DB.weapons.get(weapon).name, value), target_state, first=(counter==0))
                counter += 1
                if counter >= len(wexp_to_draw):
                    break
            if counter >= len(wexp_to_draw):
                break

        return surf

    def draw_wexp_surf(self, surf):
        surf.blit(self.wexp_surf, (96, 24))

    def create_equipment_surf(
        self,
        panel_width: Optional[int] = None,
        panel_height: Optional[int] = None,
        top_offset: int = 24,
        graph_state: Optional[str] = None,
    ):
        target_state = graph_state or 'equipment'
        surf_w = panel_width if panel_width else (WINWIDTH - 96)
        surf_h = panel_height if panel_height else WINHEIGHT
        item_w = min(120, max(48, surf_w - 16))

        def create_item_option(idx, item):
            return BasicItemOption.from_item(idx, item, width=item_w, mode=ItemOptionModes.FULL_USES, text_color=item_system.text_color(None, item))

        surf = engine.create_surface((surf_w, surf_h), transparent=True)

        weapon = self.unit.get_weapon()
        accessory = self.unit.get_accessory()

        for idx, item in enumerate(self.unit.nonaccessories):
            y_pos = idx * 16 + top_offset
            equipped_subitem: Optional[ItemObject] = None
            if item.multi_item and any(subitem is weapon for subitem in item.subitems):
                surf.blit(SPRITES.get('equipment_highlight'), (8, y_pos + 8))
                for subitem in item.subitems:
                    if subitem is weapon:
                        equipped_subitem = subitem
                        item_option = create_item_option(idx, subitem)
                        break
                else:
                    item_option = create_item_option(idx, item)
            else:
                if item is weapon:
                    surf.blit(SPRITES.get('equipment_highlight'), (8, y_pos + 8))
                item_option = create_item_option(idx, item)
            item_option.draw(surf, 8, y_pos)
            help_dlg = build_dialog_list(equipped_subitem if equipped_subitem else item, PageType.ITEM, unit=self.unit)
            self.info_graph.register((96 + 8, y_pos, item_w, 16), help_dlg, target_state, first=(idx == 0))

        for idx, item in enumerate(self.unit.accessories):
            aidx = item_funcs.get_num_items(self.unit) + idx
            y_pos = aidx * 16 + top_offset
            equipped_subitem: Optional[ItemObject] = None
            if item.multi_item and any(subitem is accessory for subitem in item.subitems):
                surf.blit(SPRITES.get('equipment_highlight'), (8, y_pos + 8))
                for subitem in item.subitems:
                    if subitem is accessory:
                        equipped_subitem = subitem
                        item_option = create_item_option(aidx, subitem)
                        break
                else:
                    item_option = create_item_option(aidx, item)
            else:
                if item is accessory:
                    surf.blit(SPRITES.get('equipment_highlight'), (8, y_pos + 8))
                item_option = create_item_option(aidx, item)
            item_option.draw(surf, 8, y_pos)
            first = (idx == 0 and not self.unit.nonaccessories)
            help_dlg = build_dialog_list(equipped_subitem if equipped_subitem else item, PageType.ITEM, unit=self.unit)
            self.info_graph.register((96 + 8, y_pos, item_w, 16), help_dlg, target_state, first=first)

        has_items = bool(self.unit.nonaccessories or self.unit.accessories)

        # Combat battle stats section
        col_width = (surf_w - 16) // 2
        col1_x = 8
        col2_x = col1_x + col_width
        val_offset = col_width * 39 // 64
        col1_val_x = col1_x + val_offset
        col2_val_x = col2_x + val_offset

        if panel_height is not None:
            row_step = 20 if surf_h >= 180 else 16
            y_crit = min(194, max(top_offset + 96, surf_h - 6 - 16))
            y_hit = y_crit - row_step
            y_atk = y_hit - row_step
            div_y = y_atk - 10
        else:
            div_y = 138
            y_atk = 150
            y_hit = 172
            y_crit = 194

        engine.draw_line(surf, (100, 90, 80), (col1_x, div_y), (surf_w - 8, div_y))

        atk = combat_calcs.damage(self.unit, weapon)
        atk_str = str(atk) if atk is not None else '--'
        hit = combat_calcs.accuracy(self.unit, weapon)
        hit_str = str(hit) if hit is not None else '--'
        crit = combat_calcs.crit_accuracy(self.unit, weapon)
        crit_str = str(crit) if crit is not None else '--'

        avo = combat_calcs.avoid(self.unit, weapon)
        avo_str = str(avo) if avo is not None else '--'
        aspeed = combat_calcs.attack_speed(self.unit, weapon)
        as_str = str(aspeed) if aspeed is not None else '--'

        if weapon:
            min_rng = item_system.minimum_range(self.unit, weapon)
            max_rng = item_system.maximum_range(self.unit, weapon)
            rng_str = f'{min_rng}-{max_rng}' if min_rng != max_rng else str(max_rng)
        else:
            rng_str = '--'

        y_avo = y_atk
        y_as = y_hit
        y_rng = y_crit

        # Col 1: Atk, Hit, Crit
        render_text(surf, [self.font_name], [text_funcs.translate('Atk')], ['yellow'], (col1_x, y_atk))
        render_text(surf, [self.font_name], [atk_str], ['new-white'], (col1_val_x, y_atk), HAlignment.RIGHT)
        self.info_graph.register((96 + col1_x, y_atk, col_width, 16), text_funcs.translate_and_text_evaluate('Atk_desc', unit=self.unit), target_state, first=not has_items)

        render_text(surf, [self.font_name], [text_funcs.translate('Hit')], ['yellow'], (col1_x, y_hit))
        render_text(surf, [self.font_name], [hit_str], ['new-white'], (col1_val_x, y_hit), HAlignment.RIGHT)
        self.info_graph.register((96 + col1_x, y_hit, col_width, 16), text_funcs.translate_and_text_evaluate('Hit_desc', unit=self.unit), target_state)

        render_text(surf, [self.font_name], [text_funcs.translate('Crit')], ['yellow'], (col1_x, y_crit))
        render_text(surf, [self.font_name], [crit_str], ['new-white'], (col1_val_x, y_crit), HAlignment.RIGHT)
        self.info_graph.register((96 + col1_x, y_crit, col_width, 16), text_funcs.translate_and_text_evaluate('Crit_desc', unit=self.unit), target_state)

        # Col 2: Avoid, AS, Rng
        render_text(surf, [self.font_name], [text_funcs.translate('Avoid')], ['yellow'], (col2_x, y_avo))
        render_text(surf, [self.font_name], [avo_str], ['new-white'], (col2_val_x, y_avo), HAlignment.RIGHT)
        self.info_graph.register((96 + col2_x, y_avo, col_width, 16), text_funcs.translate_and_text_evaluate('Avoid_desc', unit=self.unit), target_state)

        render_text(surf, [self.font_name], [text_funcs.translate('AS')], ['yellow'], (col2_x, y_as))
        render_text(surf, [self.font_name], [as_str], ['new-white'], (col2_val_x, y_as), HAlignment.RIGHT)
        self.info_graph.register((96 + col2_x, y_as, col_width, 16), text_funcs.translate_and_text_evaluate('AS_desc', unit=self.unit), target_state)

        render_text(surf, [self.font_name], [text_funcs.translate('Rng')], ['yellow'], (col2_x, y_rng))
        render_text(surf, [self.font_name], [rng_str], ['new-white'], (col2_val_x, y_rng), HAlignment.RIGHT)
        self.info_graph.register((96 + col2_x, y_rng, col_width, 16), text_funcs.translate_and_text_evaluate('Rng_desc', unit=self.unit), target_state)

        return surf

    def draw_equipment_surf(self, surf):
        surf.blit(self.equipment_surf, (96, 0))

    @staticmethod
    def _dedup_skills(skills_list):
        counter = {}
        unique = []
        for s in skills_list:
            if s.nid not in counter:
                counter[s.nid] = 1
                unique.append(s)
            else:
                counter[s.nid] += 1
        return unique, counter

    def _draw_skill_group(self, surf, skills_list, limit: int, cols: int,
                          start_x: int, start_y: int, col_pitch: int = 24, row_pitch: int = 22,
                          first_registered: bool = False, graph_state: str = 'skills') -> bool:
        unique_skills, skill_counter = self._dedup_skills(skills_list)
        registered_any = first_registered

        for idx, skill in enumerate(unique_skills[:limit]):
            col = idx % cols
            row = idx // cols
            icon_x = start_x + col * col_pitch
            icon_y = start_y + row * row_pitch

            icons.draw_skill(
                surf, skill, (icon_x, icon_y),
                compact=False, grey=skill_system.is_grey(skill, self.unit)
            )

            if skill_counter[skill.nid] > 1:
                text = str(skill_counter[skill.nid])
                render_text(
                    surf, ['small'], [text], [None],
                    (icon_x + 12 - 4 * len(text), icon_y + 6)
                )

            help_dlg = build_dialog_list(skill, PageType.SKILL, unit=self.unit)
            self.info_graph.register(
                (96 + icon_x, icon_y, 16, 16),
                help_dlg, graph_state, first=(not registered_any)
            )
            registered_any = True

        return registered_any

    def create_skill_surf(
        self,
        panel_width: Optional[int] = None,
        panel_height: Optional[int] = None,
        top_offset: Optional[int] = None,
        graph_state: Optional[str] = None,
    ):
        target_state = graph_state or 'skills'
        surf_w = panel_width if panel_width else (WINWIDTH - 96)
        surf_h = panel_height if panel_height else WINHEIGHT
        surf = engine.create_surface((surf_w, surf_h), transparent=True)

        unique_skills, class_skills, personal_skills, status_skills = self._split_skills()

        class_logo = SPRITES.get('class_skills') if 'class_skills' in SPRITES else None
        unique_logo = SPRITES.get('unique_skill') if 'unique_skill' in SPRITES else None
        status_logo = SPRITES.get('status_logo') if 'status_logo' in SPRITES else None
        personal_logo = SPRITES.get('personal_skills') if 'personal_skills' in SPRITES else None

        max_personal = max(1, getattr(self.unit, 'max_skills', 12))
        personal_rows = min(2, max(1, (max_personal + 5) // 6))
        personal_limit = min(12, max_personal)

        y_shift = (top_offset - 22) if top_offset is not None else 0
        if personal_rows == 1:
            row1_header_y, row1_icons_y = max(2, 26 + y_shift), max(16, 40 + y_shift)
            row2_header_y, row2_icons_y = max(42, 66 + y_shift), max(56, 80 + y_shift)
            row3_header_y, row3_icons_y = max(82, 106 + y_shift), max(96, 120 + y_shift)
        else:
            row1_header_y, row1_icons_y = max(2, 22 + y_shift), max(16, 36 + y_shift)
            row2_header_y, row2_icons_y = max(36, 56 + y_shift), max(50, 70 + y_shift)
            row3_header_y, row3_icons_y = max(70, 90 + y_shift), max(84, 104 + y_shift)

        first_reg = False

        if unique_skills:
            if unique_logo:
                surf.blit(unique_logo, (12, row1_header_y))
            else:
                render_text(surf, [self.font_name], [text_funcs.translate('Unique')], ['yellow'], (12, row1_header_y))
            first_reg = self._draw_skill_group(
                surf, unique_skills, limit=1, cols=1,
                start_x=14, start_y=row1_icons_y, first_registered=first_reg, graph_state=target_state
            )
            class_start_x = 60
        else:
            class_start_x = 12

        if class_logo:
            surf.blit(class_logo, (class_start_x, row1_header_y))
        else:
            render_text(surf, [self.font_name], [text_funcs.translate('Class')], ['yellow'], (class_start_x, row1_header_y))

        first_reg = self._draw_skill_group(
            surf, class_skills, limit=6, cols=6,
            start_x=class_start_x + 2, start_y=row1_icons_y, first_registered=first_reg, graph_state=target_state
        )

        if status_logo:
            surf.blit(status_logo, (12, row2_header_y))
        else:
            render_text(surf, [self.font_name], [text_funcs.translate('Status')], ['yellow'], (12, row2_header_y))

        first_reg = self._draw_skill_group(
            surf, status_skills, limit=6, cols=6,
            start_x=14, start_y=row2_icons_y, first_registered=first_reg, graph_state=target_state
        )

        if personal_logo:
            surf.blit(personal_logo, (12, row3_header_y))
        else:
            render_text(surf, [self.font_name], [text_funcs.translate('Personal')], ['yellow'], (12, row3_header_y))

        self._draw_skill_group(
            surf, personal_skills, limit=personal_limit, cols=6,
            start_x=14, start_y=row3_icons_y, row_pitch=20,
            first_registered=first_reg, graph_state=target_state
        )

        return surf

    def draw_skill_surf(self, surf):
        surf.blit(self.skill_surf, (96, 0))

    def create_support_surf(
        self,
        panel_width: Optional[int] = None,
        panel_height: Optional[int] = None,
        top_offset: Optional[int] = None,
        graph_state: Optional[str] = None,
    ):
        target_state = graph_state or 'supports_wlvl'
        surf_w = panel_width if panel_width else (WINWIDTH - 96)
        surf_h = panel_height if panel_height else WINHEIGHT
        surf = engine.create_surface((surf_w, surf_h), transparent=True)
        width = max(48, (surf_w - 16) // 2)

        if game.game_vars.get('_supports'):
            pairs = game.supports.get_pairs(self.unit.nid)
            pairs = [pair for pair in pairs if pair.unlocked_ranks]
        else:
            pairs = []

        pairs = pairs[:6]

        top = top_offset if top_offset is not None else ((self.wexp_surf.get_height() if self.wexp_surf else 0) + 24)
        for idx, pair in enumerate(pairs):
            x, y = (idx) % 2, idx // 2
            other_unit = None
            if pair.unit1 == self.unit.nid:
                other_unit = game.get_unit(pair.unit2)
            elif pair.unit2 == self.unit.nid:
                other_unit = game.get_unit(pair.unit1)
            if not other_unit:
                continue
            affinity = DB.affinities.get(other_unit.affinity)
            if affinity:
                icons.draw_item(surf, affinity, (x * width + 8, y * 16 + top))
                affinity_desc = text_funcs.translate_and_text_evaluate(affinity.desc, unit=self.unit)
                self.info_graph.register((96 + x * width + 8, y * 16 + top, width, 16), affinity_desc, target_state)
            render_text(surf, ['narrow'], [other_unit.name], [], (x * width + 22, y * 16 + top))
            highest_rank = pair.unlocked_ranks[-1]
            render_text(surf, [self.font_name], [highest_rank], [self._info_color('yellow')], ((x + 1) * width + 8 - 4, y * 16 + top), HAlignment.RIGHT)
        return surf

    def draw_support_surf(self, surf):
        surf.blit(self.support_surf, (96, 0))

    def create_fatigue_surf(self):
        surf = engine.create_surface((WINWIDTH - 96, WINHEIGHT), transparent=True)
        max_fatigue = max(1, self.unit.get_max_fatigue())
        fatigue = self.unit.get_fatigue()
        build_groove(surf, (27, WINHEIGHT - 9), 88, utils.clamp(fatigue / max_fatigue, 0, 1))
        x_pos = 27 + 88 // 2
        text = str(fatigue) + '/' + str(max_fatigue)
        x_pos -= text_width(self.font_name, text)//2
        render_text(surf, [self.font_name], [text], [self._info_color('blue')], (x_pos, WINHEIGHT - 17))
        if fatigue >= max_fatigue:
            render_text(surf, [self.font_name], [str(fatigue)], ['red'], (x_pos, WINHEIGHT - 17))
        render_text(surf, [self.font_name], [text_funcs.translate('Ftg')], [self._info_color('yellow')], (8, WINHEIGHT - 17))

        return surf

    def draw_fatigue_surf(self, surf):
        surf.blit(self.fatigue_surf, (96, 0))

    def create_notes_surf(
        self,
        panel_width: Optional[int] = None,
        panel_height: Optional[int] = None,
        top_offset: int = 24,
        graph_state: Optional[str] = None,
    ):
        target_state = graph_state or 'notes'
        surf_w = panel_width if panel_width else (WINWIDTH - 96)
        surf_h = panel_height if panel_height else WINHEIGHT
        menu_surf = engine.create_surface((surf_w, surf_h), transparent=True)

        text_parser = TextEvaluator(logging.getLogger(), game, self.unit)
        my_notes = self.unit.notes

        if my_notes:
            total_height = top_offset
            help_offset = 0
            for idx, note in enumerate(my_notes):
                category = note[0]
                entries = note[1].split(',')
                render_text(menu_surf, [self.font_name], [category], [self._info_color('blue')], (10, total_height))
                for entry in entries:
                    category_length = text_width(self.font_name, category)
                    left_pos = 64 if category_length <= 64 else (category_length + 8)
                    render_text(menu_surf, [self.font_name], [text_parser._evaluate_all(entry)], [], (left_pos, total_height))
                    total_height += 16
                self.info_graph.register((96, 16 * help_offset + top_offset, 64, 16), '%s_desc' % category, target_state, first=(idx == 0))
                help_offset += len(entries)

        return menu_surf

    def draw_notes_surf(self, surf):
        surf.blit(self.notes_surf, (96, 0))