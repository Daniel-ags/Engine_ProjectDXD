import pygame
import math
import random
import logging
from dataclasses import dataclass
from typing import List, Tuple, Dict, Optional
from app.constants import WINWIDTH, WINHEIGHT
from app.utilities import utils

from app.data.resources.resources import RESOURCES
from app.data.database.database import DB
from app.data.database.supports import Affinity

from app.engine.achievements import ACHIEVEMENTS

from app.engine.sprites import SPRITES
from app.engine.sound import get_sound_thread
from app.engine.fonts import FONT, get_font
from app.engine.input_manager import get_input_manager
from app.engine.state import State

from app.engine.state import MapState
from app.engine.game_state import game
from app.engine import menus, base_surf, background, text_funcs, \
    image_mods, gui, icons, prep, record_book, action, \
    engine, equations, evaluate, skill_system, help_menu, aura_funcs, banner
from app.engine.fluid_scroll import FluidScroll
from app.engine.graphics.text.text_renderer import render_text
from app.engine.persistent_records import RECORDS
from app.engine.unit_sprite import MapSprite, load_map_sprite
import app.engine.config as cf

from app.utilities.utils import linspace
from app.utilities.enums import HAlignment
from app.events import triggers
from app.events.mock_event import MockEvent, IfStatementStrategy

def base_background():
    # build background
    bg_name = game.game_vars.get('_base_bg_name')
    panorama = None
    if bg_name:
        panorama = RESOURCES.panoramas.get(bg_name)
    if panorama:
        panorama = RESOURCES.panoramas.get(bg_name)
        bg = background.PanoramaBackground(panorama)
    else:
        panorama = RESOURCES.panoramas.get('default_background')
        bg = background.ScrollingBackground(panorama)
        bg.scroll_speed = 50
    game.memory['base_bg'] = bg
    return bg

class BaseMainState(State):
    name = 'base_main'

    def __init__(self, name=None):
        super().__init__(name)
        self.fluid = FluidScroll()

    def populate_options(self) -> Tuple[List[str], List[str], List[str]]:
        """return (options, ignore, events), which should all be the same size
        """
        # basic options
        options = ['Manage', 'Convos', 'Codex', 'Options', 'Save', 'Continue']
        ignore = [True, True, False, False, False, self.is_from_overworld]

        # options from environment
        # Make sure there's at least one unit before turning on Manage
        if game.get_units_in_party():
            ignore[0] = False

        options.insert(1, 'Skills')
        ignore.insert(1, not bool(game.get_units_in_party()))

        if game.base_convos:
            ignore[1] = False
        if game.game_vars.get('_supports') and DB.support_constants.value('base_convos'):
            options.insert(2, 'Supports')
            # make sure we have supports to begin with
            player_units = game.get_units_in_party()
            units = [unit for unit in player_units if
                     any(prefab.unit1 == unit.nid or prefab.unit2 == unit.nid for prefab in DB.support_pairs)]
            if units:
                ignore.insert(2, False)
            else:
                ignore.insert(2, True)
        if DB.constants.value('bexp'):
            options.insert(2, 'Bonus EXP')
            ignore.insert(2, False)
        if game.game_vars.get('_base_market'):
            options.insert(1, 'Market')
            if game.market_items:
                ignore.insert(1, False)
            else:
                ignore.insert(1, True)
        if cf.SETTINGS['debug']:
            options.insert(0, 'Debug')
            ignore.insert(0, False)

        # initialize custom options and events
        events = [None for option in options]
        additional_options = game.game_vars.get('_base_additional_options', [])
        additional_ignore = game.game_vars.get('_base_options_disabled', [])
        additional_events = game.game_vars.get('_base_options_events', [])

        option_idx = options.index('Options')

        options = options[:option_idx] + additional_options + options[option_idx:]
        ignore = ignore[:option_idx] + additional_ignore + ignore[option_idx:]
        events = events[:option_idx] + additional_events + events[option_idx:]
        return options, ignore, events

    def start(self):
        base_music = game.game_vars.get('_base_music')
        if base_music:
            get_sound_thread().fade_in(base_music)
        game.cursor.hide()
        game.cursor.autocursor()
        game.boundary.hide()

        self.bg = base_background()

        self.is_from_overworld = game.is_displaying_overworld()

        options, ignore, events_on_options = self.populate_options()
        self.events_on_option_select = events_on_options

        max_num_options = 9
        num_options = min(len(options), max_num_options)
        topleft = 4, WINHEIGHT // 2 - (num_options * 16 + 8) // 2
        self.menu = menus.Choice(None, options, topleft=topleft)
        self.menu.set_limit(max_num_options)
        self.menu.set_ignore(ignore)

        game.events.trigger(triggers.OnBaseStart())

        game.state.change('transition_in')
        return 'repeat'

    def begin(self):
        self.fluid.reset_on_change_state()
        base_music = game.game_vars.get('_base_music')
        if base_music:
            get_sound_thread().fade_in(base_music)

    def take_input(self, event):
        first_push = self.fluid.update()
        directions = self.fluid.get_directions()

        self.menu.handle_mouse()
        if 'DOWN' in directions:
            if self.menu.move_down(first_push):
                get_sound_thread().play_sfx('Select 6')
        elif 'UP' in directions:
            if self.menu.move_up(first_push):
                get_sound_thread().play_sfx('Select 6')

        elif event == 'BACK':
            if self.is_from_overworld:
                game.state.back()

        elif event == 'SELECT':
            get_sound_thread().play_sfx('Select 1')
            selection = self.menu.get_current()
            if selection == 'Debug':
                game.state.change('debug')
            elif selection == 'Manage':
                game.memory['next_state'] = 'base_manage'
                game.state.change('transition_to')

            elif selection == 'Skills':
                game.memory['next_state'] = 'base_skills_select'
                game.state.change('transition_to')

            elif selection == 'Market':
                game.memory['next_state'] = 'base_market_select'
                game.state.change('transition_to')
            elif selection == 'Convos':
                game.memory['option_owner'] = selection
                game.memory['option_menu'] = self.menu
                game.state.change('base_convos_child')
            elif selection == 'Supports':
                game.memory['next_state'] = 'base_supports'
                game.state.change('transition_to')
            elif selection == 'Codex':
                game.memory['option_owner'] = selection
                game.memory['option_menu'] = self.menu
                game.state.change('base_codex_child')
            elif selection == 'Options':
                game.memory['next_state'] = 'settings_menu'
                game.state.change('transition_to')
            elif selection == 'Save':
                game.memory['save_kind'] = 'base'
                if self.is_from_overworld:
                    game.memory['next_state'] = 'title_save'
                else:
                    game.memory['next_state'] = 'in_chapter_save'
                game.state.change('transition_to')
            elif selection == 'Continue':
                game.state.change('transition_pop')
            elif selection == 'Bonus EXP':
                game.memory['next_state'] = 'base_bexp_select'
                game.state.change('transition_to')
            else:
                option_index = self.menu.get_current_index()
                if self.events_on_option_select[option_index]:
                    event_to_trigger = self.events_on_option_select[option_index]
                    valid_events = DB.events.get_by_nid_or_name(event_to_trigger, game.level.nid)
                    for event_prefab in valid_events:
                        game.events.trigger_specific_event(event_prefab.nid)

    def update(self):
        super().update()
        if self.menu:
            self.menu.update()

    def draw(self, surf):
        if game.game_vars.get('_base_transparent'):
            surf = MapState.draw(self, surf)
        else:
            surf = super().draw(surf)
            if self.bg:
                self.bg.draw(surf)
        if DB.ui_screens and DB.ui_screens.find_by_target('base_main'):
            from app.engine.ui import DEFAULT_RENDERER, build_base_main_context, get_runtime_viewport
            cur_opt = str(self.menu.get_current() or '') if getattr(self, 'menu', None) else ''
            ctx = build_base_main_context(game, current_option=cur_opt, is_from_overworld=bool(getattr(self, 'is_from_overworld', False)))

            def _base_menu(dest, rect, _elem, _ctx):
                if getattr(self, 'menu', None) is not None:
                    self.menu.topleft = (rect[0], rect[1])
                    self.menu.draw(dest)

            rendered = DEFAULT_RENDERER.render_target(
                'base_main', ctx,
                viewport=get_runtime_viewport(game),
                slot_renderers={'base_menu': _base_menu},
                use_cache=False,
            )
            if rendered is not None:
                sx, sy, _, _ = rendered.layout.screen_rect
                surf.blit(rendered.surface, (sx, sy))
                if getattr(self, 'menu', None) is not None and 'base_menu' in rendered.slot_rects:
                    rx, ry, _, _ = rendered.slot_rects['base_menu']
                    self.menu.topleft = (sx + rx, sy + ry)
                return surf
        if self.menu:
            self.menu.draw(surf)
        return surf

class BaseMarketSelectState(prep.PrepManageState):
    name = 'base_market_select'

    def create_quick_disp(self):
        sprite = SPRITES.get('buttons')
        buttons = [sprite.subsurface(0, 66, 14, 13)]
        font = get_font('ui_prep', 'text')
        commands = ['Market']
        commands = [text_funcs.translate(c) for c in commands]
        size = (49 + max(font.width(c) for c in commands), 24)
        bg_surf = base_surf.create_base_surf(size[0], size[1], 'menu_bg_brown')
        bg_surf = image_mods.make_translucent(bg_surf, 0.1)
        bg_surf.blit(buttons[0], (12 - buttons[0].get_width() // 2, 18 - buttons[0].get_height()))
        for idx, command in enumerate(commands):
            font.blit(command, bg_surf, (30, idx * 16 + 3))
        return bg_surf

    def take_input(self, event):
        first_push = self.fluid.update()
        directions = self.fluid.get_directions()

        self.menu.handle_mouse()
        if 'DOWN' in directions:
            if self.menu.move_down(first_push):
                get_sound_thread().play_sfx('Select 5')
        elif 'UP' in directions:
            if self.menu.move_up(first_push):
                get_sound_thread().play_sfx('Select 5')
        elif 'LEFT' in directions:
            if self.menu.move_left(first_push):
                get_sound_thread().play_sfx('Select 5')
        elif 'RIGHT' in directions:
            if self.menu.move_right(first_push):
                get_sound_thread().play_sfx('Select 5')

        if event == 'SELECT':
            unit = self.menu.get_current()
            game.memory['current_unit'] = unit
            game.memory['next_state'] = 'prep_market'
            game.state.change('transition_to')
            get_sound_thread().play_sfx('Select 1')
        elif event == 'BACK':
            game.state.change('transition_pop')
            get_sound_thread().play_sfx('Select 4')
        elif event == 'INFO':
            get_sound_thread().play_sfx('Select 1')
            game.memory['scroll_units'] = game.get_units_in_party()
            game.memory['current_unit'] = self.menu.get_current()
            game.memory['next_state'] = 'info_menu'
            game.state.change('transition_to')

def _apply_grayscale_filter(surf, brightness: float = 0.68):
    """Converte ícone e texto da linha para escala de cinza preservando transparência."""
    gray = pygame.transform.grayscale(surf)
    if brightness < 1.0:
        shade = int(255 * brightness)
        gray.fill((shade, shade, shade, 255), special_flags=pygame.BLEND_RGBA_MULT)
    return gray

class TitledChoice(menus.Choice):
    """
    Subclasse de menus.Choice com contêiner integrado, geometria parametrizada
    e suporte a filtro grayscale por linha para itens inativos.
    """
    TITLE_TOP_PAD = 3
    TITLE_LEFT_PAD = 4
    TITLE_HEIGHT = 14
    LIST_INDENT = 2
    SCROLLBAR_RIGHT_OFFSET = 3
    BG_TRANSLUCENCY = 0.1
    OPTION_EXTRA_WIDTH = 16
    DEFAULT_GRAY_BRIGHTNESS = 0.68

    def __init__(self, options, topleft, title="", width=112, height=72, limit=3, background='menu_bg_base'):
        self.title = title
        self.box_width = width
        self.box_height = height
        self.box_topleft = topleft

        self.title_x = self.box_topleft[0] + self.TITLE_LEFT_PAD
        inner_x = self.title_x + self.LIST_INDENT
        inner_topleft = (inner_x, self.box_topleft[1] + self.TITLE_HEIGHT)

        super().__init__(None, options, inner_topleft, background=None)
        self.set_limit(limit)
        self.width = self.get_menu_width()

        self._custom_bg = base_surf.create_base_surf(self.box_width, self.box_height, background)
        self._custom_bg = image_mods.make_translucent(self._custom_bg, self.BG_TRANSLUCENCY)

        self.target_scroll_x = self.box_topleft[0] + self.box_width + self.SCROLLBAR_RIGHT_OFFSET
        self._lock_internal_scrollbar()

    def _lock_internal_scrollbar(self):
        sb = getattr(self, 'scroll_bar', None) or getattr(self, 'scrollbar', None)
        if sb and hasattr(sb, 'draw'):
            orig_draw = sb.draw
            fixed_x = self.target_scroll_x

            def locked_draw(surf, topright=None, *args, **kwargs):
                if topright is not None:
                    topright = (fixed_x, topright[1])
                elif 'topright' in kwargs:
                    kwargs['topright'] = (fixed_x, kwargs['topright'][1])
                return orig_draw(surf, topright, *args, **kwargs)

            sb.draw = locked_draw

    def set_title(self, title: str):
        self.title = title

    def set_option_grayscale(self, idx: int, grayscale: bool, brightness: float = DEFAULT_GRAY_BRIGHTNESS):
        """Aplica ou remove o filtro monocromático cinza na linha especificada."""
        if not (0 <= idx < len(self.options)):
            return

        opt = self.options[idx]
        if not hasattr(opt, '_orig_draw'):
            opt._orig_draw = opt.draw

        opt._is_grayscale = grayscale
        opt._gray_brightness = brightness
        opt._gray_cache = None

        if not getattr(opt, '_gray_wrapped', False):
            opt._gray_wrapped = True
            menu_ref = self

            def filtered_draw(surf, x, y):
                if not getattr(opt, '_is_grayscale', False):
                    return opt._orig_draw(surf, x, y)

                row_w = max(menu_ref.box_width, opt.width() + menu_ref.OPTION_EXTRA_WIDTH)
                row_h = opt.height()
                cache_key = (getattr(opt, 'display_text', str(opt.get())), row_w, row_h, opt._gray_brightness)

                if getattr(opt, '_gray_cache_key', None) != cache_key or getattr(opt, '_gray_cache', None) is None:
                    raw_row = engine.create_surface((row_w, row_h), transparent=True)
                    opt._orig_draw(raw_row, 0, 0)
                    opt._gray_cache = _apply_grayscale_filter(raw_row, opt._gray_brightness)
                    opt._gray_cache_key = cache_key

                surf.blit(opt._gray_cache, (x, y))

            opt.draw = filtered_draw

    def get_menu_width(self):
        left_margin = (self.title_x + self.LIST_INDENT) - self.box_topleft[0]
        return self.box_width - left_margin

    def draw_scroll_bar(self, surf, topleft):
        sb = getattr(self, 'scroll_bar', None) or getattr(self, 'scrollbar', None)
        if sb and hasattr(sb, 'draw'):
            target_y = self.box_topleft[1] + self.TITLE_HEIGHT
            sb.draw(surf, (self.target_scroll_x, target_y), self.scroll, self.limit, len(self.options))

    def draw(self, surf):
        if not getattr(self, 'options', None):
            return surf

        surf.blit(self._custom_bg, self.box_topleft)

        if self.title:
            title_color = 'yellow' if getattr(self, 'draw_cursor', False) else 'grey'
            title_pos = (self.title_x, self.box_topleft[1] + self.TITLE_TOP_PAD)
            base_font = 'ui_prep' if 'ui_prep' in FONT else 'text'
            render_text(surf, [base_font], [self.title], [title_color], title_pos)

        super().draw(surf)
        return surf


class BaseSkillsManageState(State):
    name = 'base_skills_manage'

    # Dimensões e espaçamento horizontal da tela
    SCREEN_MARGIN_X = 4
    PANEL_GAP_X = 8
    FULL_PANEL_W = WINWIDTH - (SCREEN_MARGIN_X * 2)
    HALF_PANEL_W = (FULL_PANEL_W - PANEL_GAP_X) // 2
    LEFT_PANEL_X = SCREEN_MARGIN_X
    RIGHT_PANEL_X = LEFT_PANEL_X + HALF_PANEL_W + PANEL_GAP_X

    # Dimensões e ancoragem vertical dos 3 blocos
    HEADER_Y = 0
    HEADER_H = 40
    FOOTER_PANEL_H = 32
    FOOTER_PANEL_Y = WINHEIGHT - FOOTER_PANEL_H
    LIST_PANEL_Y = HEADER_Y + HEADER_H
    LIST_PANEL_H = FOOTER_PANEL_Y - LIST_PANEL_Y

    # Grade interna das listas de habilidades
    ROW_HEIGHT = 16
    BORDER_PAD_Y = 8
    VISIBLE_SKILL_ROWS = (LIST_PANEL_H - TitledChoice.TITLE_HEIGHT - BORDER_PAD_Y) // ROW_HEIGHT

    # Estilo visual padrão
    MENU_BG_STYLE = 'menu_bg_base'
    BG_TRANSLUCENCY = 0.1
    EMPTY_PLACEHOLDER = '---'
    INACTIVE_SKILL_BRIGHTNESS = 0.68

    # Coordenadas internas do cabeçalho superior
    CHIBI_POS = (8, 3)
    MAP_SPRITE_POS = (8, 5)
    UNIT_TEXT_X = 46
    UNIT_NAME_Y = 5
    UNIT_CLASS_Y = 19
    SLOTS_LABEL_X = 146
    SLOTS_COUNT_X = 188
    SLOTS_Y = 12

    # Sprites e espaçamento da barra de comandos inferior
    BUTTON_SPRITE_SHEET = 'buttons'
    BUTTON_A_RECT = (0, 66, 14, 13)
    BUTTON_B_RECT = (0, 82, 14, 13)
    BUTTON_R_RECT = (0, 146, 24, 13)
    BUTTON_ICON_TEXT_GAP = 2
    BUTTON_GROUP_GAP = 12
    BUTTON_VERTICAL_NUDGE = 1

    # Parâmetros do balão de ajuda (INFO)
    HELP_PANEL_RIGHT_INSET = 4

    def start(self):
        self.fluid = FluidScroll()
        self.unit = game.memory['current_unit']
        self.bg = game.memory.get('base_bg') or base_background()

        for u in game.get_units_in_party():
            aura_funcs.remove_all_auras(u)

        self.current_pane = 'personal'
        self.help_dialog = None
        self.help_pos = (0, 0)

        self._load_button_sprites()
        self.refresh_skill_lists()
        self.build_menus()

        game.state.change('transition_in')
        return 'repeat'

    def begin(self):
        self.fluid.reset_on_change_state()

    def _load_button_sprites(self):
        sprite = SPRITES.get(self.BUTTON_SPRITE_SHEET)
        self.btn_a_surf = sprite.subsurface(*self.BUTTON_A_RECT)
        self.btn_b_surf = sprite.subsurface(*self.BUTTON_B_RECT)
        self.btn_r_surf = sprite.subsurface(*self.BUTTON_R_RECT)

    def refresh_skill_lists(self):
        # 1. Habilidades Inatas da Classe (Painel Direito)
        self.class_skills = list(self.unit.current_class_skills)

        # 2. Habilidades Pessoais (Painel Esquerdo: Ativas no topo, Inativas no fim)
        self.equipped_skills = list(self.unit.personal_skills)

        active_nids = {s.nid for s in self.unit.skills}
        self.available_skills = []
        for s_nid in getattr(self.unit, 'learned_skills', []):
            if s_nid not in active_nids:
                skill_prefab = DB.skills.get(s_nid)
                if skill_prefab:
                    self.available_skills.append(skill_prefab)

        self.personal_skills = self.equipped_skills + self.available_skills

    def build_menus(self):
        personal_names = [s.name for s in self.personal_skills] or [self.EMPTY_PLACEHOLDER]
        class_names = [s.name for s in self.class_skills] or [self.EMPTY_PLACEHOLDER]

        self.personal_menu = TitledChoice(
            options=personal_names,
            topleft=(self.LEFT_PANEL_X, self.LIST_PANEL_Y),
            title="Personal Skills",
            width=self.HALF_PANEL_W,
            height=self.LIST_PANEL_H,
            limit=self.VISIBLE_SKILL_ROWS,
            background=self.MENU_BG_STYLE
        )

        # Aplica o filtro cinza nas habilidades pessoais desequipadas (ou no placeholder)
        equipped_count = len(self.equipped_skills)
        for idx in range(len(self.personal_menu.options)):
            is_inactive = (not self.personal_skills) or (idx >= equipped_count)
            self.personal_menu.set_option_grayscale(idx, is_inactive, self.INACTIVE_SKILL_BRIGHTNESS)

        self.class_menu = TitledChoice(
            options=class_names,
            topleft=(self.RIGHT_PANEL_X, self.LIST_PANEL_Y),
            title="Class Skills",
            width=self.HALF_PANEL_W,
            height=self.LIST_PANEL_H,
            limit=self.VISIBLE_SKILL_ROWS,
            background=self.MENU_BG_STYLE
        )

        for idx in range(len(self.class_menu.options)):
            self.class_menu.set_option_grayscale(idx, not self.class_skills, self.INACTIVE_SKILL_BRIGHTNESS)

        self._update_cursors()

    def _update_cursors(self):
        self.personal_menu.draw_cursor = (self.current_pane == 'personal')
        self.class_menu.draw_cursor = (self.current_pane == 'class')

    def _is_personal_idx_equipped(self, idx: int) -> bool:
        return 0 <= idx < len(self.equipped_skills)

    def _get_hovered_skill(self):
        if self.current_pane == 'personal':
            idx = self.personal_menu.get_current_index()
            return self.personal_skills[idx] if idx < len(self.personal_skills) else None
        else:
            idx = self.class_menu.get_current_index()
            return self.class_skills[idx] if idx < len(self.class_skills) else None

    def _update_help_dialog(self):
        hovered = self._get_hovered_skill()
        if not hovered:
            self.help_dialog = None
            return

        active_menu = self.personal_menu if self.current_pane == 'personal' else self.class_menu
        rel_idx = active_menu.get_current_index() - getattr(active_menu, 'scroll', 0)
        panel_x = self.LEFT_PANEL_X if self.current_pane == 'personal' else self.RIGHT_PANEL_X

        anchor_x = panel_x + self.HALF_PANEL_W - self.HELP_PANEL_RIGHT_INSET
        anchor_y = active_menu.topleft[1] + (rel_idx * self.ROW_HEIGHT) + (self.ROW_HEIGHT // 2)
        self.help_pos = (anchor_x, anchor_y)

        desc = getattr(hovered, 'desc', '') or "No description available."
        HelpDialogClass = getattr(help_menu, 'HelpDialog', getattr(help_menu, 'HelpBox', None))
        self.help_dialog = HelpDialogClass(desc) if HelpDialogClass else None

    def take_input(self, event):
        first_push = self.fluid.update()
        directions = self.fluid.get_directions()
        active_menu = self.personal_menu if self.current_pane == 'personal' else self.class_menu

        # 1. Navegação com Balão de Ajuda (INFO / R) Aberto
        if self.help_dialog:
            if event in ('INFO', 'BACK', 'SELECT'):
                self.help_dialog = None
                get_sound_thread().play_sfx('Info Out')
                return

            moved = False
            if 'DOWN' in directions:
                moved = active_menu.move_down(first_push)
            elif 'UP' in directions:
                moved = active_menu.move_up(first_push)
            elif 'RIGHT' in directions and self.current_pane == 'personal':
                self.current_pane = 'class'
                self._update_cursors()
                moved = True
            elif 'LEFT' in directions and self.current_pane == 'class':
                self.current_pane = 'personal'
                self._update_cursors()
                moved = True

            if moved:
                get_sound_thread().play_sfx('Select 5')
                self._update_help_dialog()
            return

        # 2. Navegação Normal entre Personal Skills e Class Skills
        active_menu.handle_mouse()

        if 'DOWN' in directions:
            if active_menu.move_down(first_push):
                get_sound_thread().play_sfx('Select 5')

        elif 'UP' in directions:
            if active_menu.move_up(first_push):
                get_sound_thread().play_sfx('Select 5')

        elif 'RIGHT' in directions and self.current_pane == 'personal':
            self.current_pane = 'class'
            self._update_cursors()
            get_sound_thread().play_sfx('Select 6')

        elif 'LEFT' in directions and self.current_pane == 'class':
            self.current_pane = 'personal'
            self._update_cursors()
            get_sound_thread().play_sfx('Select 6')

        elif event == 'SELECT':
            if self.current_pane == 'personal' and self.personal_skills:
                cur_idx = self.personal_menu.get_current_index()
                skill = self.personal_skills[cur_idx]

                if self._is_personal_idx_equipped(cur_idx):
                    success = self.unit.unequip_skill(skill.nid)
                else:
                    success = self.unit.equip_skill(skill.nid)

                if success:
                    get_sound_thread().play_sfx('Select 1')
                    self.refresh_skill_lists()
                    self.build_menus()
                    clamped_idx = min(cur_idx, max(0, len(self.personal_skills) - 1))
                    self.personal_menu.move_to(clamped_idx)
                else:
                    get_sound_thread().play_sfx('Error')
            else:
                get_sound_thread().play_sfx('Error')

        elif event == 'INFO':
            if self._get_hovered_skill():
                self._update_help_dialog()
                get_sound_thread().play_sfx('Info In')

        elif event == 'BACK':
            get_sound_thread().play_sfx('Select 4')
            game.state.change('transition_pop')

    def update(self):
        super().update()
        if self.personal_menu:
            self.personal_menu.update()
        if self.class_menu:
            self.class_menu.update()
        if self.help_dialog and hasattr(self.help_dialog, 'update'):
            self.help_dialog.update()

    def _draw_footer_commands(self, surf):
        footer_surf = base_surf.create_base_surf(self.FULL_PANEL_W, self.FOOTER_PANEL_H, self.MENU_BG_STYLE)
        footer_surf = image_mods.make_translucent(footer_surf, self.BG_TRANSLUCENCY)
        surf.blit(footer_surf, (self.LEFT_PANEL_X, self.FOOTER_PANEL_Y))

        if self.current_pane == 'personal' and self.personal_skills:
            cur_idx = self.personal_menu.get_current_index()
            if self._is_personal_idx_equipped(cur_idx):
                a_label, a_color = "Unequip", 'white'
            else:
                a_label, a_color = "Equip", 'white'
        else:
            a_label, a_color = self.EMPTY_PLACEHOLDER, 'grey'

        commands = [
            (self.btn_a_surf, a_label, a_color),
            (self.btn_b_surf, "Back", None),
            (self.btn_r_surf, "Info", None),
        ]

        base_font = 'ui_prep' if 'ui_prep' in FONT else 'text'
        prep_font = get_font('ui_prep', 'text')
        group_widths = [
            btn.get_width() + self.BUTTON_ICON_TEXT_GAP + prep_font.width(label)
            for btn, label, _ in commands
        ]
        total_w = sum(group_widths) + self.BUTTON_GROUP_GAP * (len(commands) - 1)

        curr_x = self.LEFT_PANEL_X + (self.FULL_PANEL_W - total_w) // 2
        text_y = self.FOOTER_PANEL_Y + (self.FOOTER_PANEL_H - self.ROW_HEIGHT) // 2
        btn_y = text_y + self.BUTTON_VERTICAL_NUDGE

        for (btn, label, color), item_w in zip(commands, group_widths):
            surf.blit(btn, (curr_x, btn_y))
            text_x = curr_x + btn.get_width() + self.BUTTON_ICON_TEXT_GAP
            render_text(surf, [base_font], [label], [color], (text_x, text_y))
            curr_x += item_w + self.BUTTON_GROUP_GAP

    def draw(self, surf):
        if self.bg:
            self.bg.draw(surf)

        if DB.ui_screens and DB.ui_screens.find_by_target('base_skills_manage'):
            from app.engine.ui import DEFAULT_RENDERER, build_base_skills_context, get_runtime_viewport
            max_s = max(1, int(getattr(self.unit, 'max_skills', 12) or 12))
            if self.current_pane == 'personal' and getattr(self, 'personal_skills', None):
                cur_idx = self.personal_menu.get_current_index()
                a_label = 'Unequip' if self._is_personal_idx_equipped(cur_idx) else 'Equip'
            else:
                a_label = getattr(self, 'EMPTY_PLACEHOLDER', '---')
            ctx = build_base_skills_context(
                game, self.unit,
                equipped_count=len(getattr(self, 'equipped_skills', [])),
                max_skills=max_s,
                current_pane=getattr(self, 'current_pane', 'personal'),
                action_label=a_label,
            )

            def _personal_menu(dest, rect, _elem, _ctx):
                if getattr(self, 'personal_menu', None) is not None:
                    self.personal_menu.topleft = (rect[0], rect[1])
                    self.personal_menu.draw(dest)

            def _class_menu(dest, rect, _elem, _ctx):
                if getattr(self, 'class_menu', None) is not None:
                    self.class_menu.topleft = (rect[0], rect[1])
                    self.class_menu.draw(dest)

            def _footer(dest, rect, _elem, _ctx):
                tmp = engine.create_surface((max(WINWIDTH, 240), max(WINHEIGHT, 160)), transparent=True)
                self._draw_footer_commands(tmp)
                fx, fy, fw, fh = self.LEFT_PANEL_X, self.FOOTER_PANEL_Y, self.FULL_PANEL_W, self.FOOTER_PANEL_H
                cw = min(fw, max(1, tmp.get_width() - fx))
                ch = min(fh, max(1, tmp.get_height() - fy))
                dest.blit(engine.subsurface(tmp, (fx, fy, cw, ch)), (rect[0], rect[1]))

            def _help(dest, _rect, _elem, _ctx):
                if getattr(self, 'help_dialog', None) is not None:
                    self.help_dialog.draw(dest, self.help_pos)

            rendered = DEFAULT_RENDERER.render_target(
                'base_skills_manage', ctx,
                viewport=get_runtime_viewport(game),
                slot_renderers={
                    'personal_menu': _personal_menu,
                    'class_menu': _class_menu,
                    'footer': _footer,
                    'help_dialog': _help,
                },
                use_cache=False,
            )
            if rendered is not None:
                sx, sy, _, _ = rendered.layout.screen_rect
                surf.blit(rendered.surface, (sx, sy))
                for m_attr, s_name in (('personal_menu', 'personal_menu'), ('class_menu', 'class_menu')):
                    m_obj = getattr(self, m_attr, None)
                    if m_obj is not None and s_name in rendered.slot_rects:
                        rx, ry, _, _ = rendered.slot_rects[s_name]
                        m_obj.topleft = (sx + rx, sy + ry)
                if getattr(self, 'help_dialog', None) is not None and 'help_dialog' not in rendered.slot_rects:
                    self.help_dialog.draw(surf, self.help_pos)
                return surf

        # 1. Cabeçalho Superior
        top_surf = base_surf.create_base_surf(self.FULL_PANEL_W, self.HEADER_H, self.MENU_BG_STYLE)
        top_surf = image_mods.make_translucent(top_surf, self.BG_TRANSLUCENCY)
        surf.blit(top_surf, (self.LEFT_PANEL_X, self.HEADER_Y))

        drawn_visual = False
        if hasattr(icons, 'draw_chibi') and getattr(self.unit, 'portrait_nid', None):
            try:
                icons.draw_chibi(surf, self.unit.portrait_nid, self.CHIBI_POS)
                drawn_visual = True
            except Exception:
                drawn_visual = False
        if not drawn_visual and hasattr(self.unit, 'sprite'):
            try:
                char_surf = self.unit.sprite.create_image('active')
                surf.blit(char_surf, self.MAP_SPRITE_POS)
            except Exception:
                pass

        base_font = 'ui_prep' if 'ui_prep' in FONT else 'text'
        render_text(surf, [base_font], [self.unit.name], [None], (self.UNIT_TEXT_X, self.UNIT_NAME_Y))
        klass = DB.classes.get(self.unit.klass)
        klass_name = klass.name if klass else ''
        render_text(surf, [base_font], [klass_name], [None], (self.UNIT_TEXT_X, self.UNIT_CLASS_Y))

        slots_count = f"{len(self.equipped_skills)}/{self.unit.max_skills}"
        slots_color = 'yellow' if len(self.equipped_skills) < self.unit.max_skills else 'green'
        render_text(surf, [base_font], ["Slots:"], [None], (self.SLOTS_LABEL_X, self.SLOTS_Y))
        render_text(surf, [base_font], [slots_count], [slots_color], (self.SLOTS_COUNT_X, self.SLOTS_Y))

        # 2. Painéis Centrais Simétricos (Personal Skills e Class Skills)
        if self.personal_menu:
            self.personal_menu.draw(surf)

        if self.class_menu:
            self.class_menu.draw(surf)

        # 3. Rodapé de Atalhos Contextuais
        self._draw_footer_commands(surf)

        # 4. Balão Flutuante de Ajuda (INFO)
        if self.help_dialog:
            self.help_dialog.draw(surf, self.help_pos)

        return surf
    
class BaseSkillsSelectState(prep.PrepManageState):
    name = 'base_skills_select'

    def start(self):
        super().start()
        for u in game.get_units_in_party():
            aura_funcs.remove_all_auras(u)
        self.quick_disp = self.create_quick_disp()
        return 'repeat'

    def create_quick_disp(self):
        sprite = SPRITES.get('buttons')
        button_a = sprite.subsurface(0, 66, 14, 13)
        button_b = sprite.subsurface(0, 82, 14, 13)
        button_r = sprite.subsurface(0, 146, 24, 13)
        buttons = [button_a, button_b, button_r]

        font = get_font('ui_prep', 'text')
        commands = ['Manage', 'Back', 'Info']

        max_btn_w = max(btn.get_width() for btn in buttons)

        start_x = 8
        text_x = start_x + max_btn_w + 2

        box_w = 80
        # Altura reduzida para 56px para acomodar o espaçamento mais compacto
        box_h = 56

        bg_surf = base_surf.create_base_surf(box_w, box_h, 'menu_bg_base')
        bg_surf = image_mods.make_translucent(bg_surf, 0.1)

        start_y = 6
        for idx, (btn, cmd) in enumerate(zip(buttons, commands)):
            # Passo de 15px (13px de altura do botão + 2px de vão)
            y_text = start_y + idx * 15
            y_btn = y_text + 1
            btn_x = start_x + (max_btn_w - btn.get_width()) // 2
            bg_surf.blit(btn, (btn_x, y_btn))
            font.blit(cmd, bg_surf, (text_x, y_text))

        return bg_surf

    def draw_unit_skills_card(self, surf, topleft, unit):
        card_w, card_h = 126, 88
        card_surf = base_surf.create_base_surf(card_w, card_h, 'menu_bg_base')
        card_surf = image_mods.make_translucent(card_surf, 0.1)
        actual_w = card_surf.get_width()

        base_font = 'ui_prep' if 'ui_prep' in FONT else 'text'
        prep_font = get_font('ui_prep', 'text')
        # Nome da unidade
        render_text(card_surf, [base_font], [unit.name], [None], (6, 4))

        # Contador de Slots Pessoais (Slots: X/Max)
        eq_skills = unit.get_equipped_skills()
        slots_color = 'yellow' if len(eq_skills) < unit.max_skills else 'green'
        slots_label = "Slots:"
        slots_num = f"{len(eq_skills)}/{unit.max_skills}"

        label_w = prep_font.width(slots_label)
        num_w = prep_font.width(slots_num)
        total_slots_w = label_w + 3 + num_w

        start_x = actual_w - total_slots_w - 6
        render_text(card_surf, [base_font], [slots_label], [None], (start_x, 4))
        render_text(card_surf, [base_font], [slots_num], [slots_color], (start_x + label_w + 3, 4))

        # Lista exclusiva de Personal Skills Equipadas (até 3 linhas + indicador)
        if not eq_skills:
            render_text(card_surf, [base_font], ["---"], ['grey'], (6, 18))
        elif len(eq_skills) <= 3:
            for idx, skill in enumerate(eq_skills):
                y_offset = 18 + idx * 16
                render_text(card_surf, [base_font], [skill.name], [None], (6, y_offset))
        else:
            for idx, skill in enumerate(eq_skills[:3]):
                y_offset = 18 + idx * 16
                render_text(card_surf, [base_font], [skill.name], [None], (6, y_offset))
            render_text(card_surf, [base_font], [f"+{len(eq_skills) - 3} more..."], ['grey'], (6, 65))

        surf.blit(card_surf, topleft)

    def draw(self, surf):
        if self.bg:
            self.bg.draw(surf)
        self.menu.draw(surf)
        unit = self.menu.get_current()

        card_x = 6
        card_y = 72
        card_w = 126
        card_h = 88

        if unit:
            self.draw_unit_skills_card(surf, (card_x, card_y), unit)

        if hasattr(self, 'quick_disp') and self.quick_disp:
            disp_w = self.quick_disp.get_width()
            disp_h = self.quick_disp.get_height()

            disp_y = (card_y + card_h // 2) - disp_h // 2

            card_right = card_x + card_w
            disp_x = card_right + (WINWIDTH - card_right - disp_w) // 2

            surf.blit(self.quick_disp, (disp_x, disp_y))

        return surf

    def take_input(self, event):
        first_push = self.fluid.update()
        directions = self.fluid.get_directions()

        self.menu.handle_mouse()
        if 'DOWN' in directions:
            if self.menu.move_down(first_push):
                get_sound_thread().play_sfx('Select 5')
        elif 'UP' in directions:
            if self.menu.move_up(first_push):
                get_sound_thread().play_sfx('Select 5')
        elif 'LEFT' in directions:
            if self.menu.move_left(first_push):
                get_sound_thread().play_sfx('Select 5')
        elif 'RIGHT' in directions:
            if self.menu.move_right(first_push):
                get_sound_thread().play_sfx('Select 5')

        if event == 'SELECT':
            unit = self.menu.get_current()
            game.memory['current_unit'] = unit
            game.memory['next_state'] = 'base_skills_manage'
            game.state.change('transition_to')
            get_sound_thread().play_sfx('Select 1')
        elif event == 'BACK':
            game.state.change('transition_pop')
            get_sound_thread().play_sfx('Select 4')
        elif event == 'INFO':
            get_sound_thread().play_sfx('Select 1')
            game.memory['scroll_units'] = game.get_units_in_party()
            game.memory['current_unit'] = self.menu.get_current()
            game.memory['next_state'] = 'info_menu'
            game.state.change('transition_to')

class BaseConvosChildState(State):
    name = 'base_convos_child'
    transparent = True

    def start(self):
        self.fluid = FluidScroll()
        self.options = [event_nid for event_nid in game.base_convos.keys()]
        ignore = [game.base_convos[event_nid] for event_nid in self.options]

        selection = game.memory['option_owner']
        topleft_menu = game.memory['option_menu']

        self.menu = menus.Choice(selection, self.options, topleft_menu)
        self.menu.set_limit(5)
        self.menu.set_ignore(ignore)

    def begin(self):
        if not game.base_convos:
            game.state.back()
            return 'repeat'
        self.fluid.reset_on_change_state()
        self.options = [event_nid for event_nid in game.base_convos.keys()]
        ignore = [game.base_convos[event_nid] for event_nid in self.options]
        self.menu.update_options(self.options)
        self.menu.set_ignore(ignore)
        base_music = game.game_vars.get('_base_music')
        if base_music:
            get_sound_thread().fade_in(base_music)

    def take_input(self, event):
        first_push = self.fluid.update()
        directions = self.fluid.get_directions()

        self.menu.handle_mouse()
        if 'DOWN' in directions:
            if self.menu.move_down(first_push):
                get_sound_thread().play_sfx('Select 6')
        elif 'UP' in directions:
            if self.menu.move_up(first_push):
                get_sound_thread().play_sfx('Select 6')

        elif event == 'BACK':
            get_sound_thread().play_sfx('Select 4')
            game.state.back()

        elif event == 'SELECT':
            selection = self.menu.get_current()
            if not game.base_convos[selection]:
                get_sound_thread().play_sfx('Select 1')
                # Auto-ignore
                game.base_convos[selection] = True
                game.events.trigger(triggers.OnBaseConvo(selection, selection))

    def update(self):
        if self.menu:
            self.menu.update()

    def draw(self, surf):
        if self.menu:
            self.menu.draw(surf)
        return surf


@dataclass
class SupportPartner:
    name: str
    affinity: Optional[Affinity]
    map_sprite: Optional[MapSprite]
    rank_colors: Dict[str, Optional[str]]

class SupportDisplay():
    support_word_sprite = SPRITES.get('support_words')

    def __init__(self):
        self.unit_nid = None
        self.topleft = (84, 4)
        self.limit = 8
        self.width = WINWIDTH - 100
        self.bg_surf = base_surf.create_base_surf(self.width, WINHEIGHT - 8)
        shimmer = SPRITES.get('menu_shimmer2')
        self.bg_surf.blit(shimmer, (
            self.bg_surf.get_width() - shimmer.get_width() - 1, self.bg_surf.get_height() - shimmer.get_height() - 5))
        self.bg_surf = image_mods.make_translucent(self.bg_surf, .1)

        self.cursor = menus.Cursor()
        self.draw_cursor = False
        self.scroll_bar = gui.ScrollBar()

        self.char_idx = 0
        self.rank_idx = 0

        self.next_scroll_time = 0

    def update_entry(self, unit_nid):
        if self.unit_nid and unit_nid == self.unit_nid:
            return  # No need to update
        self.unit_nid = unit_nid
        self.options = self.get_other_unit_nids()
        self.char_idx = 0
        self.rank_idx = 0

    def get_other_unit_nids(self) -> list:
        other_unit_nids = []
        for prefab in DB.support_pairs:
            if prefab.unit1 == self.unit_nid:
                other_unit_nid = prefab.unit2
            elif prefab.unit2 == self.unit_nid:
                other_unit_nid = prefab.unit1
            else:
                continue
            other_unit_nids.append(other_unit_nid)
        return other_unit_nids

    def click_selection(self) -> bool:
        other_unit_nids = self.options
        other_unit_nid = other_unit_nids[self.char_idx]
        prefabs = DB.support_pairs.get_pairs(self.unit_nid, other_unit_nid)
        if prefabs:
            prefab = prefabs[0]
            pair = game.supports.create_pair(prefab.nid)
            bonus = prefab.requirements[self.rank_idx]
            rank = bonus.support_rank
            if rank in pair.unlocked_ranks:
                game.events.trigger(triggers.OnSupport(game.get_unit(self.unit_nid), game.get_unit(other_unit_nid), None, rank, True))
                return True
            elif pair.can_support() and rank in pair.locked_ranks:
                game.events.trigger(triggers.OnSupport(game.get_unit(self.unit_nid), game.get_unit(other_unit_nid), None, rank, False))
                action.do(action.UnlockSupportRank(pair.nid, rank))
                return True
            elif bonus.gate and not game.game_vars[bonus.gate]:
                if bonus.gate_message and rank in pair.locked_ranks:
                    gate_message = bonus.gate_message
                    game.alerts.append(banner.Custom(gate_message, 'Select 1'))
                    game.state.change('alert')
                    return True
                else:
                    return False
        return False

    def get_num_ranks(self, other_unit_nid) -> int:
        prefabs = DB.support_pairs.get_pairs(self.unit_nid, other_unit_nid)
        if prefabs:
            prefab = prefabs[0]
            return len(prefab.requirements)

    def move_down(self, first_push=True) -> bool:
        self.char_idx += 1
        if self.char_idx > len(self.options) - 1:
            if first_push:
                self.char_idx = 0
            else:
                self.char_idx -= 1
                return False
        else:
            self.cursor.y_offset_down()
        # check limit for new row
        limit = max(0, self.get_num_ranks(self.options[self.char_idx]) - 1)
        self.rank_idx = utils.clamp(self.rank_idx, 0, limit)
        return True

    def move_up(self, first_push=True) -> bool:
        self.char_idx -= 1
        if self.char_idx < 0:
            if first_push:
                self.char_idx = len(self.options) - 1
            else:
                self.char_idx += 1
                return False
        else:
            self.cursor.y_offset_up()
        # check limit for new row
        limit = max(0, self.get_num_ranks(self.options[self.char_idx]) - 1)
        self.rank_idx = utils.clamp(self.rank_idx, 0, limit)
        return True

    def move_left(self, first_push=True) -> bool:
        self.rank_idx -= 1
        if self.rank_idx < 0:
            if first_push:
                self.rank_idx = 0
                return False
            else:
                self.rank_idx = 0
        return True

    def move_right(self, first_push=True) -> bool:
        self.rank_idx += 1
        num_ranks = self.get_num_ranks(self.options[self.char_idx])
        if self.rank_idx > num_ranks - 1:
            if first_push:
                self.rank_idx = 0
            else:
                self.rank_idx -= 1
                return False
        return True

    def _process_support_partner(self, other_unit_nid: str, hover: bool) -> SupportPartner:
        if game.get_unit(other_unit_nid) and game.get_unit(other_unit_nid).party == game.get_unit(self.unit_nid).party:
            other_unit = game.get_unit(other_unit_nid)
            if other_unit.dead:
                map_sprite = other_unit.sprite.create_image('gray')
            elif hover:
                map_sprite = other_unit.sprite.create_image('active')
            else:
                map_sprite = other_unit.sprite.create_image('passive')
            image = map_sprite
            name = other_unit.name
            affinity = DB.affinities.get(other_unit.affinity)
        elif DB.units.get(other_unit_nid):  # Not loaded into game yet
            other_unit_prefab = DB.units.get(other_unit_nid)
            map_sprite = load_map_sprite(other_unit_prefab, 'black')
            image = map_sprite.passive.get_frame()
            # name = other_unit_prefab.name
            name = '---'
            affinity = DB.affinities.get(other_unit_prefab.affinity)
        else:
            image = None
            name = '---'
            affinity = None

        ranks = {}
        prefabs = DB.support_pairs.get_pairs(self.unit_nid, other_unit_nid)
        if prefabs:
            prefab = prefabs[0] 
            pair = game.supports.create_pair(prefab.nid)
            for bonus in prefab.requirements:
                rank = bonus.support_rank
                if rank in pair.locked_ranks:
                    if bonus.gate and not game.game_vars[bonus.gate]:
                        font_color = 'red'
                    else:
                        font_color = 'green'
                elif rank in pair.unlocked_ranks:
                    font_color = None
                else:
                    font_color = 'grey'
                ranks[rank] = font_color
        return SupportPartner(name, affinity, image, ranks)

    def draw(self, surf):
        if self.unit_nid:
            bg_surf = self.bg_surf.copy()
            other_unit_nids = self.options

            map_sprites = []

            start_index = utils.clamp(self.char_idx - 4, 0, max(0, len(other_unit_nids) - self.limit))
            end_index = start_index + self.limit
            choices = other_unit_nids[start_index:end_index]

            for idx, other_unit_nid in enumerate(choices):
                hover = self.draw_cursor and self.char_idx - start_index == idx
                partner = self._process_support_partner(other_unit_nid, hover)
                map_sprites.append(partner.map_sprite)
                base_font = 'ui_prep' if 'ui_prep' in FONT else 'text'
                # Blit name
                render_text(bg_surf, [base_font], partner.name, None, (25, idx * 16 + 20))
                # Blit affinity
                if partner.affinity:
                    icons.draw_item(bg_surf, partner.affinity, (72, idx * 16 + 19))
                # Blit support levels
                for ridx, (rank, font_color) in enumerate(partner.rank_colors.items()):
                    render_text(bg_surf, [base_font], [rank], [font_color], (90 + ridx * 10, idx * 16 + 20))

            for idx, map_sprite in enumerate(map_sprites):
                if map_sprite:
                    bg_surf.blit(map_sprite, (-20, idx * 16 - 4))

            surf.blit(bg_surf, (100, 4))

            surf.blit(self.support_word_sprite, (120, 11))

            # Scroll Bar
            if len(self.options) > self.limit:
                right = 100 + self.width
                topright = (right, 4)
                self.scroll_bar.draw(surf, topright, start_index, self.limit, len(self.options))

            # Cursor
            if self.draw_cursor:
                left = self.rank_idx * 10 + 82 + 100
                top = (self.char_idx - start_index) * 16 + 12 + 12
                self.cursor.update()
                self.cursor.draw(surf, left, top)

        return surf

    # MOUSE STUFF FOR SUPPORT DISPLAY MENU
    def handle_mouse(self) -> bool:
        mouse_position = get_input_manager().get_mouse_position()
        if mouse_position:
            mouse_x, mouse_y = mouse_position
            idxs, option_rects = self.get_rects()
            for idx, option_rect in zip(idxs, option_rects):
                char_idx, rank_idx = idx
                x, y, width, height = option_rect
                if x <= mouse_x <= x + width and y <= mouse_y <= y + height:
                    self.mouse_move(char_idx, rank_idx)
                    return True
        return False

    def mouse_move(self, char_idx, rank_idx):
        if engine.get_time() > self.next_scroll_time:
            self.char_idx, self.rank_idx = char_idx, rank_idx
            self.next_scroll_time = engine.get_time() + 50

    def get_rects(self) -> tuple:
        idxs = []
        rects = []
        if self.unit_nid:
            other_unit_nids = self.options

            start_index = utils.clamp(self.char_idx - 4, 0, max(0, len(other_unit_nids) - self.limit))
            end_index = start_index + self.limit
            choices = other_unit_nids[start_index:end_index]

            for idx, other_unit_nid in enumerate(choices):
                # Blit support levels
                prefabs = DB.support_pairs.get_pairs(self.unit_nid, other_unit_nid)
                if prefabs:
                    prefab = prefabs[0]
                    for ridx, bonus in enumerate(prefab.requirements):
                        idxs.append((idx, ridx))
                        rects.append((190 + ridx * 10, idx * 16 + 24, 10, 16))
        return idxs, rects

class ExtrasSupportDisplay(SupportDisplay):
    def __init__(self, fully_unlocked: bool = False):
        super().__init__()
        self.fully_unlocked = fully_unlocked

    def get_num_ranks(self, other_unit_nid) -> int:
        if self.fully_unlocked or RECORDS.check_unit_loaded(other_unit_nid):
            return super().get_num_ranks(other_unit_nid)
        return 0

    def get_background(self, bg_name: str = 'support_room_bg'):
        if (imgs := RESOURCES.panoramas.get(bg_name)):
            bg = background.PanoramaBackground(imgs)
        elif (imgs := RESOURCES.panoramas.get('default_background')):
            bg = background.ScrollingBackground(imgs)
            bg.scroll_speed = 50
        else:
            bg = None
        return bg

    def trigger(self, trigger: triggers.EventTrigger):
        default_bg = self.get_background()
        args = trigger.to_args()
        triggered_events = []
        for event_prefab in DB.events.get(trigger.nid, None):
            try:
                if evaluate.evaluate(event_prefab.condition,
                                     unit1=args.get('unit1', None),
                                     unit2=args.get('unit2', None),
                                     position=args.get('position', None),
                                     local_args=args):
                    triggered_events.append(event_prefab)
            except:
                logging.error("Condition {%s} could not be evaluated" % event_prefab.condition)

        sorted_events = sorted(triggered_events, key=lambda x: x.priority)
        game.memory['mock_events'] = []
        for event_prefab in sorted_events:
            # EVALUATE + the trigger args so a single support event that branches
            # internally on support_rank_nid plays the rank the player picked,
            # instead of always falling through to the first (C) branch.
            mock_event = MockEvent('extra_support', event_prefab,
                                   if_statement_strategy=IfStatementStrategy.EVALUATE,
                                   local_args=args)
            if not mock_event.background:
                mock_event.background = default_bg
            game.memory['mock_events'].append(mock_event)
            game.state.change('mock_event')

    def click_selection(self) -> bool:
        other_unit_nids = self.options
        other_unit_nid = other_unit_nids[self.char_idx]
        prefabs = DB.support_pairs.get_pairs(self.unit_nid, other_unit_nid)
        if prefabs:
            prefab = prefabs[0]
            bonus = prefab.requirements[self.rank_idx]
            rank = bonus.support_rank
            if self.fully_unlocked or RECORDS.check_support_unlocked(prefab.nid, rank):
                self.trigger(triggers.OnSupport(DB.units.get(self.unit_nid),
                                                DB.units.get(other_unit_nid),
                                                None, rank, True))
                return True
        return False

    def _process_support_partner(self, other_unit_nid: str, hover: bool) -> SupportPartner:
        other_unit_prefab = DB.units.get(other_unit_nid)

        if not (self.fully_unlocked or RECORDS.check_unit_loaded(other_unit_nid)):
            map_sprite = load_map_sprite(other_unit_prefab, 'black')
            image = map_sprite.passive.get_frame()
            return SupportPartner('---', None, image, {})

        name = other_unit_prefab.name
        map_sprite = load_map_sprite(other_unit_prefab)
        if hover:
            image = map_sprite.active.get_frame()
        else:
            image = map_sprite.passive.get_frame()
        affinity = DB.affinities.get(other_unit_prefab.affinity)

        ranks = {}
        if (prefabs := DB.support_pairs.get_pairs(self.unit_nid, other_unit_nid)):
            prefab = prefabs[0]
            for bonus in prefab.requirements:
                rank = bonus.support_rank
                if self.fully_unlocked or RECORDS.check_support_unlocked(prefab.nid, rank):
                    ranks[rank] = None
                else:
                    ranks[rank] = 'grey'
        return SupportPartner(name, affinity, image, ranks)

class BaseSupportsState(State):
    name = 'base_supports'

    def start(self):
        self.fluid = FluidScroll()
        self.bg = game.memory['base_bg']

        # Filter only to units with supports
        if self.name == 'base_supports':
            self.units = [unit for unit in game.get_units_in_party() if
                            any(prefab.unit1 == unit.nid or prefab.unit2 == unit.nid for prefab in DB.support_pairs)]
            self.display = SupportDisplay()

        elif self.name == 'extras_supports':
            fully_unlocked = DB.constants.value('title_full_support')
            self.units = [unit for nid, unit in DB.units.items() if (fully_unlocked or RECORDS.check_unit_loaded(nid)) and \
                            any(prefab.unit1 == unit.nid or prefab.unit2 == unit.nid for prefab in DB.support_pairs)]
            self.display = ExtrasSupportDisplay(fully_unlocked)

        if not self.units:
            # Empty table, let's quickly bail
            self.menu = None
            get_sound_thread().play_sfx('Error')
            game.state.back()
            return

        # sort to official unit order
        self.units = sorted(self.units, key=lambda unit: DB.units.index(unit.nid) if unit.nid in DB.units else 999999)

        self.menu = menus.Table(None, self.units, (9, 1), (4, 4))
        self.menu.set_mode('unit')

        self.display.update_entry(self.menu.get_current().nid)

        self.in_display = False

        game.state.change('transition_in')
        return 'repeat'

    def begin(self):
        self.fluid.reset_on_change_state()
        music = None
        if self.name == 'base_supports':
            music = game.game_vars.get('_base_music')
        elif self.name == 'extras_supports':
            music = RECORDS.get('_music_title_screen') or DB.constants.value('music_main')
        if music:
            get_sound_thread().fade_in(music, fade_in=50)

    def take_input(self, event):
        if not self.menu:
            return

        first_push = self.fluid.update()
        directions = self.fluid.get_directions()

        self.menu.handle_mouse()
        if not self.display.unit_nid or self.display.unit_nid != self.menu.get_current().nid:
            self.display.update_entry(self.menu.get_current().nid)
        self.display.handle_mouse()

        if 'DOWN' in directions:
            if self.in_display:
                if self.display.move_down(first_push):
                    get_sound_thread().play_sfx('Select 6')
            else:
                if self.menu.move_down(first_push):
                    get_sound_thread().play_sfx('Select 6')
                self.display.update_entry(self.menu.get_current().nid)
        elif 'UP' in directions:
            if self.in_display:
                if self.display.move_up(first_push):
                    get_sound_thread().play_sfx('Select 6')
            else:
                if self.menu.move_up(first_push):
                    get_sound_thread().play_sfx('Select 6')
                self.display.update_entry(self.menu.get_current().nid)
        elif 'RIGHT' in directions:
            if self.in_display:
                if self.display.move_right(first_push):
                    get_sound_thread().play_sfx('TradeRight')
                else:
                    get_sound_thread().play_sfx('Error')
            else:
                get_sound_thread().play_sfx('TradeRight')
                self.in_display = True
                self.display.draw_cursor = True
        elif 'LEFT' in directions:
            if self.in_display:
                if self.display.move_left(first_push):
                    get_sound_thread().play_sfx('TradeRight')
                else:
                    self.in_display = False
                    self.display.draw_cursor = False
                    get_sound_thread().play_sfx('Select 6')

        if event == 'BACK':
            if self.in_display:
                get_sound_thread().play_sfx('TradeRight')
                self.in_display = False
                self.display.draw_cursor = False
            else:
                get_sound_thread().play_sfx('Select 4')
                game.state.change('transition_pop')

        elif event == 'SELECT':
            if self.in_display:
                success = self.display.click_selection()
                if success:
                    pass
                else:
                    get_sound_thread().play_sfx('Error')
            else:
                get_sound_thread().play_sfx('TradeRight')
                self.in_display = True
                self.display.draw_cursor = True

        elif event == 'INFO' and self.name == 'base_supports':
            get_sound_thread().play_sfx('Select 1')
            game.memory['scroll_units'] = self.units
            game.memory['current_unit'] = self.menu.get_current()
            game.memory['next_state'] = 'info_menu'
            game.state.change('transition_to')

    def update(self):
        if self.menu and not self.display.draw_cursor:
            self.menu.update()

    def draw(self, surf):
        if self.bg:
            self.bg.draw(surf)
        if self.menu:
            self.menu.draw(surf)
        if self.display:
            self.display.draw(surf)
        return surf


class BaseCodexChildState(State):
    name = 'base_codex_child'
    transparent = True

    def get_options(self) -> List[str]:
        options = []
        unlocked_lore = [lore for lore in DB.lore if lore.nid in game.unlocked_lore]
        if unlocked_lore:
            options.append('Library')
        if game.game_vars['_world_map_in_base']:
            options.append('Map')
        if len(game.records.get_levels()) > 1:
            # Ignore current level. Only appears if there's been at least one level
            options.append('Records')
        if DB.constants.value('sound_room_in_codex'):
            options.append('Sound Room')
        if ACHIEVEMENTS:
            options.append('Achievements')
        unlocked_guide = [lore for lore in unlocked_lore if lore.category == 'Guide']
        if unlocked_guide:
            options.append('Guide')
        return options

    def start(self):
        self.fluid = FluidScroll()

        options = self.get_options()

        selection = game.memory['option_owner']
        topleft = game.memory['option_menu']

        self.menu = menus.Choice(selection, options, topleft)

    def begin(self):
        self.fluid.reset_on_change_state()

    def take_input(self, event):
        first_push = self.fluid.update()
        directions = self.fluid.get_directions()

        self.menu.handle_mouse()
        if 'DOWN' in directions:
            if self.menu.move_down(first_push):
                get_sound_thread().play_sfx('Select 6')
        elif 'UP' in directions:
            if self.menu.move_up(first_push):
                get_sound_thread().play_sfx('Select 6')

        elif event == 'BACK':
            get_sound_thread().play_sfx('Select 4')
            game.state.back()

        elif event == 'SELECT':
            selection = self.menu.get_current()
            get_sound_thread().play_sfx('Select 1')

            if selection == 'Library':
                game.memory['next_state'] = 'base_library'
                game.state.change('transition_to')
            elif selection == 'Map':
                game.memory['next_state'] = 'base_world_map'
                game.state.change('transition_to')
            elif selection == 'Records':
                game.memory['next_state'] = 'base_records'
                game.state.change('transition_to')
            elif selection == 'Guide':
                game.memory['next_state'] = 'base_guide'
                game.state.change('transition_to')
            elif selection == 'Sound Room':
                game.memory['next_state'] = 'base_sound_room'
                game.state.change('transition_to')
            elif selection == 'Achievements':
                game.memory['next_state'] = 'base_achievement'
                game.state.change('transition_to')

    def update(self):
        if self.menu:
            self.menu.update()

    def draw(self, surf):
        if self.menu:
            self.menu.draw(surf)
        return surf


class LoreDisplay():
    def __init__(self):
        self.lore = None
        self.topleft = (84, 4)
        self.width = WINWIDTH - 84
        self.bg_surf = base_surf.create_base_surf(self.width, WINHEIGHT - 8, 'menu_bg_brown')
        shimmer = SPRITES.get('menu_shimmer3')
        self.bg_surf.blit(shimmer, (
            self.bg_surf.get_width() - shimmer.get_width() - 1, self.bg_surf.get_height() - shimmer.get_height() - 5))
        self.bg_surf = image_mods.make_translucent(self.bg_surf, .1)

        self.left_arrow = gui.ScrollArrow('left', (self.topleft[0] + 4, 8))
        self.right_arrow = gui.ScrollArrow('right', (self.topleft[0] + self.width - 11, 8), 0.5)

        self.dialogs = []

    def update_entry(self, lore_nid):
        from app.engine import dialog

        if self.lore and lore_nid == self.lore.nid:
            return  # No need to update

        self.lore = DB.lore.get(lore_nid)
        text = text_funcs.translate_and_text_evaluate(self.lore.text, self=self.lore).split('\n')
        self.page_num = 0
        self.dialogs.clear()
        lore_font = 'ui_prep' if 'ui_prep' in FONT else 'text'
        for line in text:
            dlg = dialog.Dialog(line, font_type=lore_font, font_color=None, num_lines=8, draw_cursor=False, speed=0)
            dlg.position = self.topleft[0], self.topleft[1] + 12
            dlg.text_width = WINWIDTH - 100
            dlg.reformat()
            self.dialogs.append(dlg)
        self.num_pages = len(text)

    def page_right(self, first_push=False) -> bool:
        if self.page_num < self.num_pages - 1:
            self.page_num += 1
            self.right_arrow.pulse()
            return True
        elif first_push:
            self.page_num = (self.page_num + 1) % self.num_pages
            self.right_arrow.pulse()
            return True
        return False

    def page_left(self, first_push=False) -> bool:
        if self.page_num > 0:
            self.page_num -= 1
            self.left_arrow.pulse()
            return True
        elif first_push:
            self.page_num = (self.page_num - 1) % self.num_pages
            self.left_arrow.pulse()
            return True
        return False

    def draw(self, surf):
        bottom_right = (self.width, WINHEIGHT - 12)
        topleft_pad = (2, 4)     # Paddings from the bg sprite
        bottomright_pad = (1, 5)
        if self.lore:
            image = self.bg_surf.copy()
            width, height = utils.tuple_sub(image.get_size(), topleft_pad, bottomright_pad)
            unit = None
            if game.get_unit(self.lore.nid):
                unit = game.get_unit(self.lore.nid)
            elif self.lore.nid in DB.units:
                unit = DB.units.get(self.lore.nid)
            portrait = icons.get_portrait_with_size(unit, width, height) if unit else None
            if portrait:
                portrait = image_mods.make_translucent(portrait.convert_alpha(), 0.5)
                image.blit(portrait, (utils.tuple_sub(image.get_size(), portrait.get_size(), bottomright_pad)))

            lore_font = 'ui_prep' if 'ui_prep' in FONT else 'text'
            render_text(image, [lore_font], [self.lore.title], ['blue'], (self.width // 2, 4), HAlignment.CENTER)

            if self.num_pages > 1:
                text = '%d / %d' % (self.page_num + 1, self.num_pages)
                render_text(image, [lore_font], [text], ['yellow'], (self.width - 8, WINHEIGHT - 12 - 16), HAlignment.RIGHT)

            surf.blit(image, self.topleft)

            if self.dialogs and self.page_num < len(self.dialogs):
                self.dialogs[self.page_num].update()
                self.dialogs[self.page_num].draw(surf)

            if self.num_pages > 1:
                self.left_arrow.draw(surf)
                self.right_arrow.draw(surf)

        return surf


class BaseLibraryState(State):
    name = 'base_library'

    def __init__(self, name=None):
        super().__init__(name)
        self.fluid = FluidScroll()

    def _build_menu(self, unlocked_lore, ignore=None):
        topleft = 4, 4
        self.options = unlocked_lore
        self.menu = menus.Choice(None, self.options, topleft=topleft, background='menu_bg_brown')
        self.menu.shimmer = 3
        self.menu.gem = 'brown'
        self.menu.set_limit(9)
        self.menu.set_hard_limit(True)
        if ignore:
            self.menu.set_ignore(ignore)

    def start(self):
        if game.memory.get('base_bg'):
            self.bg = game.memory['base_bg']
        else:
            self.bg = base_background()

        unlocked_lore = [lore for lore in DB.lore if lore.nid in game.unlocked_lore and lore.category != 'Guide']
        sorted_lore = sorted(unlocked_lore, key=lambda x: x.category)
        self.categories = []
        options = []
        ignore = []
        for lore in sorted_lore:
            if lore.category not in self.categories:
                self.categories.append(lore.category)
                options.append(lore)
                ignore.append(True)
            options.append(lore)
            ignore.append(False)
        self._build_menu(options, ignore)

        self.display = LoreDisplay()
        self.display.update_entry(self.menu.get_current().nid)

        game.state.change('transition_in')
        return 'repeat'

    def begin(self):
        self.fluid.reset_on_change_state()

    def take_input(self, event):
        first_push = self.fluid.update()
        directions = self.fluid.get_directions()

        self.menu.handle_mouse()
        if not self.display.lore or self.display.lore.nid != self.menu.get_current().nid:
            self.display.update_entry(self.menu.get_current().nid)

        if 'DOWN' in directions:
            if self.menu.move_down(first_push):
                get_sound_thread().play_sfx('Select 6')
            self.display.update_entry(self.menu.get_current().nid)
        elif 'UP' in directions:
            if self.menu.move_up(first_push):
                get_sound_thread().play_sfx('Select 6')
            self.display.update_entry(self.menu.get_current().nid)
        elif 'RIGHT' in directions:
            if self.display.page_right():
                get_sound_thread().play_sfx('Status_Page_Change')
        elif 'LEFT' in directions:
            if self.display.page_left():
                get_sound_thread().play_sfx('Status_Page_Change')

        if event == 'BACK':
            get_sound_thread().play_sfx('Select 4')
            game.state.change('transition_pop')

        elif event == 'SELECT':
            if self.display.page_right(True):
                get_sound_thread().play_sfx('Status_Page_Change')

        elif event == 'AUX':
            get_sound_thread().play_sfx('Info')
            lore = self.menu.get_current()
            # Go to previous category
            cidx = self.categories.index(lore.category)
            new_category = self.categories[(cidx + 1) % len(self.categories)]
            if new_category in self.options:
                idx = self.options.index(new_category)
                if len(self.option) > idx + 1:
                    get_sound_thread().play_sfx('Info')
                    option = self.options[idx + 1]
                    self.display.update_entry(option.nid)
            else:
                pass  # Doesn't do anything if that category is not present

        elif event == 'INFO':
            lore = self.menu.get_current()
            # Go to next category
            cidx = self.categories.index(lore.category)
            new_category = self.categories[(cidx - 1) % len(self.categories)]
            if new_category in self.options:
                idx = self.options.index(new_category)
                if len(self.option) > idx + 1:
                    get_sound_thread().play_sfx('Info')
                    option = self.options[idx + 1]
                    self.display.update_entry(option.nid)
            else:
                pass  # Doesn't do anything if that category is not present

    def update(self):
        if self.menu:
            self.menu.update()

    def draw(self, surf):
        if self.bg:
            self.bg.draw(surf)
        if self.menu:
            self.menu.draw(surf)
        if self.display:
            self.display.draw(surf)
        return surf


class BaseGuideState(BaseLibraryState):
    name = 'base_guide'

    def start(self):
        if game.memory.get('base_bg'):
            self.bg = game.memory['base_bg']
        else:
            self.bg = base_background()

        unlocked_lore = [lore for lore in DB.lore if lore.nid in game.unlocked_lore and lore.category == 'Guide']
        self.categories = ["Guide"]

        self._build_menu(unlocked_lore)

        self.display = LoreDisplay()
        self.display.update_entry(self.menu.get_current().nid)

        game.state.change('transition_in')
        return 'repeat'


class BaseRecordsState(State):
    name = 'base_records'

    def __init__(self, name=None):
        super().__init__(name)
        self.fluid = FluidScroll()

    def start(self):
        self.mouse_indicator = gui.MouseIndicator()
        self.bg = game.memory.get('base_bg')
        if not self.bg:
            panorama = RESOURCES.panoramas.get('default_background')
            self.bg = background.ScrollingBackground(panorama)
            self.bg.scroll_speed = 50

        self.record_menu = record_book.RecordsDisplay()
        self.chapter_menus = [record_book.ChapterStats(option.get()[0]) for option in self.record_menu.options if
                              not option.ignore]
        self.mvp = record_book.MVPDisplay()
        self.unit_menus = [record_book.UnitStats(option.get()[0]) for option in self.mvp.options if not option.ignore]

        self.state = 'records'
        self.current_menu = self.record_menu
        self.prev_menu = None

        self.current_offset_x = 0
        self.current_offset_y = 0
        self.prev_offset_x = 0
        self.prev_offset_y = 0

        game.state.change('transition_in')
        return 'repeat'

    def begin(self):
        self.fluid.reset_on_change_state()

    def take_input(self, event):
        first_push = self.fluid.update()
        directions = self.fluid.get_directions()

        self.current_menu.handle_mouse()

        if 'DOWN' in directions:
            if self.current_menu.move_down(first_push):
                get_sound_thread().play_sfx('Select 6')
        elif 'UP' in directions:
            if self.current_menu.move_up(first_push):
                get_sound_thread().play_sfx('Select 6')

        if event == 'LEFT':
            self.move_left()

        elif event == 'RIGHT':
            self.move_right()

        elif event == 'BACK':
            get_sound_thread().play_sfx('Select 4')
            if self.state in ('records', 'mvp'):
                game.state.change('transition_pop')
            else:
                self.prev_menu = self.current_menu
                self.current_offset_y = -WINHEIGHT
                self.prev_offset_y = 1

            if self.state == 'unit':
                self.state = 'mvp'
                self.current_menu = self.mvp
            elif self.state == 'chapter':
                self.state = 'records'
                self.current_menu = self.record_menu

        elif event == 'SELECT':
            if self.check_mouse_position():
                pass
            else:
                get_sound_thread().play_sfx('Select 1')
                if self.state in ('records', 'mvp'):
                    self.prev_menu = self.current_menu
                    self.current_offset_y = WINHEIGHT
                    self.prev_offset_y = -1

                if self.state == 'records':
                    self.state = 'chapter'
                    self.current_menu = self.chapter_menus[self.current_menu.get_current_index()]
                elif self.state == 'mvp':
                    self.state = 'unit'
                    self.current_menu = self.unit_menus[self.current_menu.get_current_index()]

    def check_mouse_position(self):
        mouse_position = get_input_manager().get_mouse_position()
        if mouse_position:
            mouse_x, mouse_y = mouse_position
            if mouse_x <= 16:
                self.move_left()
                return True
            elif mouse_x >= WINWIDTH - 16:
                self.move_right()
                return True
            elif mouse_y <= 16:
                get_sound_thread().play_sfx('Select 6')
                self.current_menu.move_up()
                return True
            elif mouse_y >= WINHEIGHT - 16:
                get_sound_thread().play_sfx('Select 6')
                self.current_menu.move_down()
                return True
        return False

    def move_left(self):
        get_sound_thread().play_sfx('Status_Page_Change')
        self.prev_menu = self.current_menu
        self.current_offset_x = -WINWIDTH
        self.prev_offset_x = 1
        if self.state == 'records':
            self.state = 'mvp'
            self.current_menu = self.mvp
        elif self.state == 'mvp':
            self.state = 'records'
            self.current_menu = self.record_menu
        elif self.state == 'chapter':
            self.record_menu.move_up(True)
            self.current_menu = self.chapter_menus[self.record_menu.get_current_index()]
        elif self.state == 'unit':
            self.mvp.move_up(True)
            self.current_menu = self.unit_menus[self.mvp.get_current_index()]

    def move_right(self):
        get_sound_thread().play_sfx('Status_Page_Change')
        self.prev_menu = self.current_menu
        self.current_offset_x = WINWIDTH
        self.prev_offset_x = -1
        if self.state == 'records':
            self.state = 'mvp'
            self.current_menu = self.mvp
        elif self.state == 'mvp':
            self.state = 'records'
            self.current_menu = self.record_menu
        elif self.state == 'chapter':
            self.record_menu.move_down(True)
            self.current_menu = self.chapter_menus[self.record_menu.get_current_index()]
        elif self.state == 'unit':
            self.mvp.move_down(True)
            self.current_menu = self.unit_menus[self.mvp.get_current_index()]

    def update(self):
        if self.current_menu:
            self.current_menu.update()

        # X axis
        if self.current_offset_x > 0:
            self.current_offset_x -= 16
        elif self.current_offset_x < 0:
            self.current_offset_x += 16
        if self.prev_menu:
            if self.prev_offset_x > 0:
                self.prev_offset_x += 16
            elif self.prev_offset_x < 0:
                self.prev_offset_x -= 16
            if self.prev_offset_x > WINWIDTH or self.prev_offset_x < -WINWIDTH:
                self.prev_offset_x = 0
                self.prev_menu = None

        # Y axis
        if self.current_offset_y > 0:
            self.current_offset_y -= 16
        elif self.current_offset_y < 0:
            self.current_offset_y += 16
        if self.prev_menu:
            if self.prev_offset_y > 0:
                self.prev_offset_y += 16
            elif self.prev_offset_y < 0:
                self.prev_offset_y -= 16
            if self.prev_offset_y > WINHEIGHT or self.prev_offset_y < -WINHEIGHT:
                self.prev_offset_y = 0
                self.prev_menu = None

    def draw(self, surf):
        if self.bg:
            self.bg.draw(surf)
        if self.current_menu:
            self.current_menu.draw(surf, offset=(self.current_offset_x, self.current_offset_y))
        if self.prev_menu:
            self.prev_menu.draw(surf, offset=(self.prev_offset_x, self.prev_offset_y))
        if self.mouse_indicator:
            self.mouse_indicator.draw(surf)
        return surf


class BaseBEXPSelectState(prep.PrepManageState):
    name = 'base_bexp_select'

    def begin(self):
        ignore = []
        for unit in self.units:
            auto_promote = (DB.constants.value('auto_promote') or 'AutoPromote' in unit.tags) and \
                DB.classes.get(unit.klass).turns_into and 'NoAutoPromote' not in unit.tags
            ignore.append(unit.level >= DB.classes.get(unit.klass).max_level and not auto_promote)
        self.menu.set_ignore(ignore)
        base_music = game.game_vars.get('_bexp_menu_music')
        if base_music:
            get_sound_thread().fade_in(base_music)
        super().begin()

    def create_quick_disp(self):
        sprite = SPRITES.get('buttons')
        buttons = [sprite.subsurface(0, 66, 14, 13)]
        font = get_font('ui_prep', 'text')
        commands = ['Manage']
        commands = [text_funcs.translate(c) for c in commands]
        size = (49 + max(font.width(c) for c in commands), 24)
        bg_surf = base_surf.create_base_surf(size[0], size[1], 'menu_bg_brown')
        bg_surf = image_mods.make_translucent(bg_surf, 0.1)
        bg_surf.blit(buttons[0], (12 - buttons[0].get_width() // 2, 18 - buttons[0].get_height()))
        for idx, command in enumerate(commands):
            font.blit(command, bg_surf, (30, idx * 16 + 3))
        return bg_surf

    def take_input(self, event):
        first_push = self.fluid.update()
        directions = self.fluid.get_directions()

        self.menu.handle_mouse()
        if 'DOWN' in directions:
            if self.menu.move_down(first_push):
                get_sound_thread().play_sfx('Select 5')
        elif 'UP' in directions:
            if self.menu.move_up(first_push):
                get_sound_thread().play_sfx('Select 5')
        elif 'LEFT' in directions:
            if self.menu.move_left(first_push):
                get_sound_thread().play_sfx('Select 5')
        elif 'RIGHT' in directions:
            if self.menu.move_right(first_push):
                get_sound_thread().play_sfx('Select 5')

        if event == 'SELECT':
            unit = self.menu.get_current()
            game.memory['current_unit'] = unit
            game.memory['next_state'] = 'base_bexp_allocate'
            game.state.change('transition_to')
            get_sound_thread().play_sfx('Select 1')
        elif event == 'BACK':
            game.state.change('transition_pop')
            get_sound_thread().play_sfx('Select 4')
        elif event == 'INFO':
            get_sound_thread().play_sfx('Select 1')
            game.memory['scroll_units'] = game.get_units_in_party()
            game.memory['current_unit'] = self.menu.get_current()
            game.memory['next_state'] = 'info_menu'
            game.state.change('transition_to')


class BaseBEXPAllocateState(State):
    show_map = False
    name = 'base_bexp_allocate'

    def start(self):
        self.fluid = FluidScroll()
        self.unit = game.memory['current_unit']
        # These 2 need removal
        options = ['Right: +1 EXP', 'Left: -1 EXP', 'Up: To Next Level',
                   'Down: Reset']
        self.menu = menus.Choice(self.unit, options, (128, 80))
        self.menu.draw_cursor = False

        # This draws the controls
        self.buttons = [SPRITES.get('buttons').subsurface(1, 19, 13, 12),
                        SPRITES.get('buttons').subsurface(1, 4, 13, 12),
                        SPRITES.get('buttons').subsurface(1, 50, 12, 13),
                        SPRITES.get('buttons').subsurface(1, 34, 12, 13)]
        self.font = get_font('ui_prep', 'text')
        self.commands = ['+1 EXP', '-1 EXP', 'To Next Level', 'Reset']
        pos = (
            33 + self.font.size(self.commands[2])[0] + 4, self.font.size(self.commands[2])[1] * len(self.commands) + 8)
        self.quick_sort_disp = base_surf.create_base_surf(pos[0], pos[1], 'menu_bg_brown')
        self.quick_sort_disp = image_mods.make_translucent(self.quick_sort_disp, 10)
        for idx, button in enumerate(self.buttons):
            self.quick_sort_disp.blit(button, (
                10 - button.get_width() // 2, idx * self.font.height + 8 - button.get_height() // 2 + 4))
        for idx, command in enumerate(self.commands):
            self.font.blit(command, self.quick_sort_disp, (25, idx * self.font.height + 4))

        self.bg = game.memory['base_bg']

        # Sets up variables, needed for display and calculations
        self.original_bexp = int(game.get_bexp())
        self.new_bexp = int(game.get_bexp())
        self.original_exp = int(self.unit.exp)
        self.new_exp = int(self.unit.exp)

        self.determine_needed_bexp(self.unit)

    def begin(self):
        self.fluid.reset_on_change_state()

    def determine_needed_bexp(self, unit):
        necessary_exp = equations.parser.get('BONUS_EXP', unit)  # The amount of EXP needed to get to the next level
        if necessary_exp > 0:
            self.bexp_needed = max(1, int(necessary_exp))
        else:
            # This is Radiant Dawn's formula as a default
            self.bexp_needed = max(1, 50 * int(self.unit.get_internal_level()) + 50)

    def get_bexp_cost_for_an_experience_point(self, current_exp: int) -> Tuple[int, int]:
        """Takes in the current exp of the unit as the input
        Effectively does a linear interpolation between the range [0, 1, 2, 3, ..., 100] (the valid exp values)
        and the range [0, N, N2, ..., self.bexp_needed], where N is self.bexp_needed divided by 100.

        This enables us to figure out, for something like needing 120 bexp to gain 100 exp, at which points we
        will need to take out 2 BEXP for one EXP point, instead of the usual 1 point.
        """
        # Numbers from 0 to bexp_needed, with 101 values
        bexp_values = linspace(0, self.bexp_needed, 101)
        bexp_cost = int(bexp_values[current_exp + 1]) - int(bexp_values[current_exp])
        if self.bexp_needed >= 100:
            exp_gain = 1
        else:  # bexp_needed is less than 100
            # Numbers from 0 to 100, with bexp_needed+1 values
            exp_values = linspace(0, 100, self.bexp_needed + 1)
            idx = int(current_exp * self.bexp_needed / 100)
            exp_gain = int(exp_values[idx + 1]) - int(exp_values[idx])
        return max(bexp_cost, 1), max(exp_gain, 1)

    # Player input is handled here
    def take_input(self, event):
        first_push = self.fluid.update(game)
        directions = self.fluid.get_directions()

        # Down resets values to their starting values
        if 'DOWN' in directions:
            if self.new_exp > self.original_exp:
                get_sound_thread().play_sfx('Select 5')
                self.new_bexp = self.original_bexp
                self.new_exp = self.original_exp
            elif first_push:
                get_sound_thread().play_sfx('Error')
        # Right increments by 1 EXP
        elif 'RIGHT' in directions:
            if self.new_exp < 100:
                bexp_cost, exp_gain = self.get_bexp_cost_for_an_experience_point(self.new_exp)
            else:
                bexp_cost, exp_gain = 0, 0
            # If we aren't at 100 exp and we have at least than bexp_cost bexp
            if self.new_exp + exp_gain <= 100 and self.new_bexp >= bexp_cost:
                get_sound_thread().play_sfx('Select 5')
                self.new_exp += exp_gain
                self.new_bexp -= bexp_cost
            elif first_push:
                get_sound_thread().play_sfx('Error')
        # Left decrements by 1 EXP
        elif 'LEFT' in directions:
            # If we've gained at least some exp from bonus exp
            if self.new_exp > self.original_exp:
                # Go back to the original value
                bexp_cost, exp_gain = self.get_bexp_cost_for_an_experience_point(self.new_exp - 1)
                get_sound_thread().play_sfx('Select 5')
                self.new_exp -= exp_gain
                self.new_bexp += bexp_cost
            elif first_push:
                get_sound_thread().play_sfx('Error')
        # Up attempts to get us to 100 EXP, or the highest amount possible if 100 cannot be reached.
        elif 'UP' in directions:
            get_sound_thread().play_sfx('Select 5')
            if self.new_exp < 100:
                bexp_cost, exp_gain = self.get_bexp_cost_for_an_experience_point(self.new_exp)
                while self.new_exp + exp_gain <= 100 and self.new_bexp >= bexp_cost:
                    self.new_exp += exp_gain
                    self.new_bexp -= bexp_cost
                    if self.new_exp < 100:
                        bexp_cost, exp_gain = self.get_bexp_cost_for_an_experience_point(self.new_exp)
                    else:
                        break

        # Allocates EXP, performs level up, and sets values as needed
        if event == 'SELECT':
            if self.new_exp > self.original_exp:
                get_sound_thread().play_sfx('Select 1')
                exp_to_gain = self.new_exp - self.original_exp
                # Whether to only gain 3 stats on bonus exp gain
                if DB.constants.value('rd_bexp_lvl'):
                    game.memory['exp_method'] = 'Bexp'
                game.exp_instance.append((self.unit, exp_to_gain, None, 'init'))
                game.state.change('bonus_exp')
                if self.new_exp == 100:
                    self.original_exp = 0
                    self.new_exp = 0
                    self.determine_needed_bexp(self.unit)
                else:
                    self.original_exp = self.new_exp
                self.original_bexp = self.new_bexp
                game.set_bexp(self.new_bexp)

            # Resets values to starting values and goes back to previous menu
        elif event == 'BACK':
            get_sound_thread().play_sfx('Select 4')
            self.new_bexp = self.original_exp
            self.new_bexp = self.original_bexp
            game.state.change('transition_pop')

    def draw(self, surf):
        if self.bg:
            self.bg.draw(surf)
        self.menu.draw(surf)
        menus.draw_unit_bexp(surf, (6, 72), self.unit, self.new_exp, self.new_bexp, self.original_bexp,
                             include_face=True, include_top=True, shimmer=2)
        return surf

class BaseAchievementState(State):
    name = 'base_achievement'

    def start(self):
        self.fluid = FluidScroll()
        if game.memory.get('base_bg'):
            self.bg = game.memory['base_bg']
        else:
            self.bg = base_background()

        topleft = (10, 34)
        layout = (3, 1)
        self.achievements = ACHIEVEMENTS.values()
        self.menu = menus.Table(None, self.achievements, layout, topleft)
        self.menu.gem = True
        self.menu.shimmer = 2
        self.menu.set_mode('achievements')

        game.state.change('transition_in')
        return 'repeat'

    def begin(self):
        self.fluid.reset_on_change_state()

    def take_input(self, event):
        first_push = self.fluid.update()
        directions = self.fluid.get_directions()

        self.menu.handle_mouse()

        if 'DOWN' in directions:
            if self.menu.move_down(first_push):
                get_sound_thread().play_sfx('Select 6')
        elif 'UP' in directions:
            if self.menu.move_up(first_push):
                get_sound_thread().play_sfx('Select 6')

        if event == 'BACK':
            get_sound_thread().play_sfx('Select 4')
            game.state.change('transition_pop')

        elif event == 'SELECT':
            pass

        elif event == 'START':
            pass

        elif event == 'INFO':
            pass

    def update(self):
        if self.menu:
            self.menu.update()

    def draw(self, surf):
        if self.bg:
            self.bg.draw(surf)
        self.menu.draw(surf)
        num_complete = len([a for a in self.achievements if a.get_complete()])
        num_total = len(self.achievements)
        text = text_funcs.translate('Unlocked: ') + str(num_complete) + ' / ' + str(num_total)
        self.draw_top_section(surf, (24, 2), text)
        return surf

    def draw_top_section(self, surf, topleft, title):
        surf.blit(SPRITES.get('chapter_select_green'), (topleft[0], topleft[1]))
        ach_font = 'ui_prep' if 'ui_prep' in FONT else 'text'
        render_text(surf, [ach_font], [title], ['yellow'], (topleft[0] + 98, topleft[1] + 8), HAlignment.CENTER)
        return surf

class BaseSoundRoomState(State):
    name = 'base_sound_room'

    def start(self):
        self.fluid = FluidScroll()
        self.bg = game.memory.get('base_bg')
        sorted_list = sorted(RESOURCES.music.keys(), key=lambda x: RESOURCES.music.get(x).soundroom_idx)
        if sorted_list:
            self.music_names = sorted_list[-RESOURCES.music.get(sorted_list[-1]).soundroom_idx:]
        else:
            self.music_names = []

        layout = (6, 4)
        topleft = (80, 48)
        self.menu = menus.Table(None, [str(i + 1) for i in range(len(self.music_names))], layout, topleft)
        self.menu.gem = True
        self.menu.shimmer = 2

        if DB.constants.value('locked_soundroom'):
            ignore = [not RECORDS.check_song_unlocked(music) for music in self.music_names]
            self.menu.set_ignore(ignore)
            self.unlocked_idxes = [idx for idx, ig in enumerate(ignore) if not ig]
        else:
            self.unlocked_idxes = range(len(self.music_names))

        self.playing = False
        full_sound_room_volume_sprite = SPRITES.get('sound_room_volume')
        self.green_volume = engine.subsurface(full_sound_room_volume_sprite, (0, 0, 2, 8))
        self.yellow_volume = engine.subsurface(full_sound_room_volume_sprite, (2, 0, 2, 8))
        self.red_volume = engine.subsurface(full_sound_room_volume_sprite, (4, 0, 2, 8))

        game.state.change('transition_in')
        return 'repeat'

    def begin(self):
        self.fluid.reset_on_change_state()

        self.prev_state_music = None
        if get_sound_thread().get_current_song():
            self.prev_state_music = get_sound_thread().get_current_song().nid

        get_sound_thread().fade_clear()
        self.playing = False
        self.last_choice = None

    def take_input(self, event):
        first_push = self.fluid.update()
        directions = self.fluid.get_directions()

        self.menu.handle_mouse()

        if 'DOWN' in directions:
            if self.menu.move_down(first_push):
                get_sound_thread().play_sfx('Select 5')
        elif 'UP' in directions:
            if self.menu.move_up(first_push):
                get_sound_thread().play_sfx('Select 5')
        elif 'LEFT' in directions:
            if self.menu.move_left(first_push):
                get_sound_thread().play_sfx('Select 5')
        elif 'RIGHT' in directions:
            if self.menu.move_right(first_push):
                get_sound_thread().play_sfx('Select 5')

        if event == 'BACK':
            get_sound_thread().play_sfx('Select 4')
            game.state.change('transition_pop')
            if self.name == 'base_sound_room':
                music = game.game_vars.get('_base_music')
            elif self.name == 'extras_sound_room':
                music = DB.constants.value('music_main')
            elif self.name == 'event_sound_room':
                music = self.prev_state_music

            get_sound_thread().clear()
            if music:
                get_sound_thread().fade_in(music, fade_in=50)
            action.do(action.SetGameVar('_soundroom_choice', self.last_choice))

        elif event and not self.unlocked_idxes:
            pass    # If all songs are locked, then stop Play and Random from working

        elif event == 'SELECT':
            current_music_index = int(self.menu.get_current()) - 1
            music = self.music_names[current_music_index]
            get_sound_thread().fade_in(music)
            self.playing = True
            self.last_choice = music

        elif event == 'START':
            get_sound_thread().fade_clear()
            self.playing = False

        elif event == 'INFO':
            rand_idx = random.choice(self.unlocked_idxes)
            self.menu.move_to(rand_idx)
            music = self.music_names[rand_idx]
            get_sound_thread().fade_in(music)
            self.playing = True

        elif event == 'AUX':
            current_music_index = int(self.menu.get_current()) - 1
            music = self.music_names[current_music_index]
            song_prefab = RESOURCES.music.get(music)

            if self.playing and song_prefab.battle_full_path \
                    and get_sound_thread().get_current_song() \
                    and get_sound_thread().get_current_song().nid == music:
                get_sound_thread().battle_fade_in(music)
            else:
                get_sound_thread().play_sfx('Error')

    def update(self):
        if self.menu:
            self.menu.update()

    def draw(self, surf):
        if self.bg:
            self.bg.draw(surf)

        player = 'sound_player'
        music = ''

        if self.unlocked_idxes:
            current_music_index = int(self.menu.get_current()) - 1
            music = self.music_names[current_music_index]
            song_prefab = RESOURCES.music.get(music)
            if song_prefab.battle_full_path:
                player += '_variant'

        surf.blit(SPRITES.get(player), (8, 56))

        if self.playing:
            self.draw_volume(surf)
        self.menu.draw(surf)
        self.draw_sound_room_title(surf, (WINWIDTH//2, 22), music)
        return surf

    def draw_sound_room_title(self, surf, center, music_name):
        display_name = RESOURCES.music.get(music_name).display_name
        engine.blit_center(surf, SPRITES.get('chapter_select_green'), center)
        render_text(surf, ['convo'], [display_name], ['white'], (center[0], center[1] - 8), HAlignment.CENTER)
        return surf

    def draw_volume(self, surf):
        scale = 1500
        t = engine.get_time() / scale
        n = 13
        t2 = t + (20/scale)
        left_volume = n * math.sin(n * (t + 1)) + n*0.5 * math.sin(n*2 * (t + 2)) + n*0.25 * math.sin(n*4 * (t + 3))
        right_volume = n * math.sin(n * (t2 + 1)) + n*0.5 * math.sin(n*2 * (t2 + 2)) + n*0.25 * math.sin(n*4 * (t2 + 3))
        left_volume = int(abs(left_volume)) + 4
        right_volume = int(abs(right_volume)) + 4
        for idx, vol in enumerate([left_volume, right_volume]):
            for i in range(vol):
                if i > 22:
                    sprite = self.red_volume
                elif i > 12:
                    sprite = self.yellow_volume
                else:
                    sprite = self.green_volume
                surf.blit(sprite, (9 + i * 2, 60 + idx * 8))
