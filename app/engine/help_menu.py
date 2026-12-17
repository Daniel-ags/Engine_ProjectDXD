from __future__ import annotations

from typing import Any, Callable, List, Optional, Tuple, TYPE_CHECKING

from app.constants import WINHEIGHT, WINWIDTH
from app.data.database.database import DB
from app.engine import (base_surf, engine, icons, item_funcs,
                        item_system, skill_system, text_funcs)
from app.engine.fonts import FONT
from app.engine.game_state import game
from app.engine.graphics.text.text_renderer import (fix_tags, font_height, render_text,
                                                    text_width)
from app.engine.sprites import SPRITES
from app.utilities import utils
from app.utilities.enums import HAlignment
from app.utilities.typing import NID

if TYPE_CHECKING:
    from app.engine.objects.skill import SkillObject
    from app.engine.objects.unit import UnitObject
    from app.engine.objects.item import ItemObject
    
MAX_TEXT_WIDTH = min(200, WINWIDTH - 40)

class DeferredHelpDialog():
    """
    A help box made only once something first asks it for anything. A menu has a help
    box for each of its options, but shows at most the one under the cursor, and only
    once asked to: making every box as the menu opens was a hitch on every menu
    """
    def __init__(self, make: Callable[[], Any]):
        self._make = make
        self._help_box = None

    def __getattr__(self, name: str):
        # Only called for what the deferred box itself does not have
        if self._help_box is None:
            self._help_box = self._make()
        return getattr(self._help_box, name)

class HelpDialog():
    font: NID = 'convo'
    text_font: NID = 'text'

    def _init_help_fonts(self):
        style = game.speak_styles.get('__default_help')
        if style and style.font_type and style.font_type != 'convo' and style.font_type in FONT:
            self.font = style.font_type
            style_bmp = FONT[style.font_type]
            if style_bmp.font_info and style_bmp.font_info.nid != 'convo':
                self.text_font = style.font_type
        elif 'ui_help' in FONT:
            self.font = 'ui_help'
            help_bmp = FONT['ui_help']
            if help_bmp.font_info and help_bmp.font_info.nid != 'convo':
                self.text_font = 'ui_help'

    def _resolve_help_style(self, style) -> Tuple[NID, Optional[NID]]:
        font_type = style.font_type if (style and style.font_type and style.font_type != 'convo') else self.font
        if style and style.font_color is not None:
            font_color = style.font_color
        elif font_type in FONT:
            font_color = FONT[font_type].default_color
        else:
            font_color = None
        return font_type, font_color

    def __init__(self, desc: str = '', name: str = ''):
        self.name = name
        self.last_time = self.start_time = 0
        self.transition_in = False
        self.transition_out = 0

        self._init_help_fonts()

        desc = text_funcs.translate(desc)
        num_lines, self.greatest_line_len = self.measure_dialog(desc)
        if self.name:
            self.greatest_line_len = max(self.greatest_line_len, text_width(self.font, self.name))
            num_lines += 1

        self.create_dialog(desc)

        height = font_height(self.font) * num_lines + 16
        self.help_surf = base_surf.create_base_surf(self.dlg.width, height, 'help_bg_base')
        self.h_surf = engine.create_surface((self.dlg.width, height + 3), transparent=True)

    def create_dialog(self, desc):
        from app.engine import dialog
        desc = desc.replace('\n', '{br}')
        style = game.speak_styles.get('__default_help')
        font_type, font_color = self._resolve_help_style(style)
        self.dlg = \
            dialog.Dialog.from_style(style, desc,
                                     width=self.greatest_line_len + 16,
                                     font_type=font_type,
                                     font_color=font_color)
        self.dlg.position = (0, (16 if self.name else 0))

    def get_width(self):
        return self.help_surf.get_width()

    def get_height(self):
        return self.help_surf.get_height()

    def next_page(self) -> bool:
        """Turns to the next page, returning whether there was one to turn to"""
        return False

    def _wrap_at(self, styled: str, width: int) -> Tuple[int, int]:
        '''Wrap `styled` in a throwaway dialog of the given box width and
        return (num_lines, widest_rendered_line). Uses the dialog's own
        per-character font metrics, so inline font tags like <nconvo> are
        measured with their true widths.'''
        from app.engine import dialog
        style = game.speak_styles.get('__default_help')
        font_type, font_color = self._resolve_help_style(style)
        d = dialog.Dialog.from_style(
            style, styled, width=width,
            font_type=font_type, font_color=font_color)
        d.warp_speed()
        if not d.text_indices:
            return 0, 8
        greatest = max(d.tagged_text[t.start:t.stop].width() for t in d.text_indices)
        return len(d.text_indices), max(8, greatest)

    def measure_dialog(self, desc: str) -> Tuple[int, int]:
        '''Measure how the description should wrap, returning
        (num_lines, greatest_line_len).

        Wrapping at max width gives the fewest lines the text needs. We then
        binary-search the *narrowest* box that still wraps into that same
        number of lines -- the tightest fit packs the lines to roughly equal
        length, minimising whitespace, instead of leaving the last line nearly
        empty. Measurement goes through the real dialog so inline font tags
        (e.g. <nconvo>) are sized with their own metrics rather than the base
        help font.'''
        styled = desc.replace('\n', '{br}')
        num_lines, greatest = self._wrap_at(styled, MAX_TEXT_WIDTH + 16)
        if num_lines <= 1:
            return max(1, num_lines), greatest
        # A box of width `greatest + 16` is the widest we need (it fits the
        # greedy layout in num_lines lines); search down from there.
        lo, hi, best = 8, greatest + 16, greatest
        while lo <= hi:
            mid = (lo + hi) // 2
            count, wide = self._wrap_at(styled, mid)
            if 0 < count <= num_lines:  # still fits in num_lines -> try narrower
                best = wide
                hi = mid - 1
            else:                       # too narrow, spilled to more lines
                lo = mid + 1
        return num_lines, best

    # As on the GBA (HelpBox_OnLoop, HelpBox_WaitClose), a help box grows to its full size
    # over 12 frames, quickly at first and slowing at the end, and shrinks away over 4
    grow_time = utils.frames2ms(12)
    shrink_time = utils.frames2ms(4)

    def _grown_size(self, time: int) -> float:
        """How big the growing box is drawn, from 0 to its full size of 1"""
        progress = utils.clamp((time - self.start_time) / self.grow_time, 0, 1)
        return 1 - (1 - progress) ** 3

    def _shrunk_size(self, time: int) -> float:
        """How big the shrinking box is drawn, from its full size of 1 down to 0"""
        return max(0, 1 - (time - self.transition_out) / self.shrink_time)

    def set_transition_in(self):
        """The box grows to full size from however big it is drawn: nothing, unless it is still shrinking away"""
        time = engine.get_time()
        size = self._shrunk_size(time) if self.transition_out else 0
        self.transition_in = True
        self.transition_out = 0
        # When it would have started growing to be this big now
        self.start_time = time - self.grow_time * (1 - (1 - size) ** (1 / 3))

    def handle_transition_in(self, time, h_surf):
        if self.transition_in:
            size = self._grown_size(time)
            if size >= 1:
                self.transition_in = False
            else:
                h_surf = engine.transform_scale(h_surf, (int(size * h_surf.get_width()), int(size * h_surf.get_height())))
        return h_surf

    def set_transition_out(self):
        """The box shrinks away from however big it is drawn: its full size, unless it is still growing"""
        time = engine.get_time()
        size = self._grown_size(time) if self.transition_in else 1
        self.transition_in = False
        # When it would have started shrinking to be this big now
        self.transition_out = time - self.shrink_time * (1 - size)

    def handle_transition_out(self, time, h_surf):
        """The help box as it shrinks away, or None once it is gone"""
        if self.transition_out:
            size = self._shrunk_size(time)
            if size <= 0:
                self.transition_out = 0
                return None
            h_surf = engine.transform_scale(h_surf, (int(size * h_surf.get_width()), int(size * h_surf.get_height())))
        return h_surf

    def is_closing(self) -> bool:
        return bool(self.transition_out)

    def top_left(self, pos, right=False):
        if right:
            pos = (pos[0] - self.help_surf.get_width(), pos[1])
        if pos[0] + self.help_surf.get_width() >= WINWIDTH:
            pos = (WINWIDTH - self.help_surf.get_width() - 8, pos[1])
        if pos[1] + self.help_surf.get_height() >= WINHEIGHT:
            pos = (pos[0], max(0, pos[1] - self.help_surf.get_height() - 16))
        if pos[0] < 0:
            pos = (0, pos[1])
        return pos

    def final_draw(self, surf, pos, time, help_surf):
        # Draw help logo
        h_surf = engine.copy_surface(self.h_surf)
        h_surf.blit(help_surf, (0, 3))
        h_surf.blit(SPRITES.get('help_logo'), (9, 0))

        if self.transition_in:
            h_surf = self.handle_transition_in(time, h_surf)
        elif self.transition_out:
            h_surf = self.handle_transition_out(time, h_surf)

        if h_surf:
            surf.blit(h_surf, pos)
        return surf

    def draw(self, surf, pos, right=False):
        time = engine.get_time()
        if time > self.last_time + 1000:  # If it's been at least a second since last update
            self.start_time = time - 16
            self.transition_in = True
            self.transition_out = 0
            self.create_dialog(self.dlg.plain_text)
        self.last_time = time

        help_surf = engine.copy_surface(self.help_surf)
        if self.name:
            style = game.speak_styles.get('__default_help')
            font_type, font_color = self._resolve_help_style(style)
            render_text(help_surf, [font_type], [self.name], [font_color], (8, 8))

        self.dlg.update()
        self.dlg.draw(help_surf)
        surf = self.final_draw(surf, self.top_left(pos, right), time, help_surf)
        return surf

class StatDialog(HelpDialog):
    text_font: NID = 'text'

    def __init__(self, desc, bonuses):
        self.last_time = self.start_time = 0
        self.transition_in = False
        self.transition_out = 0

        self._init_help_fonts()

        desc = text_funcs.translate(desc)
        self.plain_desc = desc
        self.bonuses = bonuses

        self.lines = fix_tags(text_funcs.line_wrap(self.font, desc, 144))
        height = font_height(self.font) * (len(self.lines) + len(self.bonuses)) + 16

        self.create_dialog(desc)

        self.help_surf = base_surf.create_base_surf(self.dlg.width, height, 'help_bg_base')
        self.h_surf = engine.create_surface((self.dlg.width, height + 3), transparent=True)

    def create_dialog(self, desc):
        from app.engine import dialog
        desc = desc.replace('\n', '{br}')

        bonuses = sorted(self.bonuses.items(), key=lambda x: x[0] != 'Base Value')
        style = game.speak_styles.get('__default_help')
        font_type, color = self._resolve_help_style(style)

        def wrap_styled(f_nid: NID, c_name: Optional[NID], txt: str) -> str:
            bmp = FONT.get(f_nid)
            if c_name and bmp and bmp.font_info and c_name in bmp.font_info.palettes:
                return '<%s><%s>%s</></>' % (f_nid, c_name, txt)
            return '<%s>%s</>' % (f_nid, txt)

        style_color = style.font_color if style else None
        base_val_color = style_color if style_color is not None else (color if self.text_font == font_type else None)
        for idx, (bonus, val) in enumerate(bonuses):
            if idx == 0:
                width = text_width(self.text_font, str(val))
                desc += '{br}' + wrap_styled(self.text_font, base_val_color, str(val))
            elif val > 0:
                width = text_width(self.text_font, '+' + str(val))
                desc += '{br}' + wrap_styled(self.text_font, 'green', '+' + str(val))
            elif val < 0:
                width = text_width(self.text_font, str(val))
                desc += '{br}' + wrap_styled(self.text_font, 'red', str(val))
            else:
                width = text_width(font_type, str(val))
                desc += '{br}' + wrap_styled(font_type, color, str(val))
            desc += '{max_speed}' + ('﹘' * (24 - width)) + '{starting_speed}' + wrap_styled(font_type, color, bonus)

        self.dlg = \
            dialog.Dialog.from_style(style, desc,
                                     width=160,
                                     font_type=font_type,
                                     font_color=color)
        self.dlg.position = (0, 0)

    def draw(self, surf, pos, right=False):
        time = engine.get_time()
        if time > self.last_time + 1000:  # If it's been at least a second since last update
            self.start_time = time - 16
            self.transition_in = True
            self.transition_out = 0
            self.create_dialog(self.plain_desc)
        self.last_time = time

        help_surf = engine.copy_surface(self.help_surf)

        if self.dlg:
            self.dlg.update()
            self.dlg.draw(help_surf)

        surf = self.final_draw(surf, self.top_left(pos, right), time, help_surf)
        return surf

ITEM_HELP_WIDTH = 160

class ItemHelpDialog(HelpDialog):
    text_font: NID = 'text'

    def __init__(self, item: ItemObject, first: bool = True, unit_override: Optional[UnitObject]=None):
        self.last_time = self.start_time = 0
        self.transition_in = False
        self.transition_out = 0

        self._init_help_fonts()
            
        self.item = item
        self.unit = self._resolve_unit(self.item, unit_override)
        
        show_name: bool = item_system.show_item_name_in_help_dlg(self.unit, self.item)
        self.name_override: Optional[str] = None
        self.v_offset: int = 0
        if not first or show_name:
            self.name_override = item_system.multi_desc_name_override(self.unit, self.item)
            if self.name_override is None:
                self.name_override = self.item.name # We still want to show the name, so just show the default.
            else:
                # maintain parity with item evals allowing reference to the item object via the 'item' name
                self.name_override = text_funcs.translate_and_text_evaluate(self.name_override, self.unit, self=self.item, local_args={'item': self.item})
            self.v_offset += 16

        weapon_rank = item_system.weapon_rank(self.unit, self.item)
        if not weapon_rank:
            if item.prf_unit or item.prf_class or item.prf_tag:
                weapon_rank = 'Prf'
            else:
                weapon_rank = '--'

        might = item_system.damage(self.unit, self.item)
        hit = item_system.hit(self.unit, self.item)
        if DB.constants.value('crit'):
            crit = item_system.crit(self.unit, self.item)
        else:
            crit = None
        weight = self.item.weight.value if self.item.weight else None
        # Get range
        rng = item_funcs.get_range_string(self.unit, self.item)

        self.vals = [weapon_rank, rng, weight, might, hit, crit]

        desc = text_funcs.translate_and_text_evaluate(
            self.item.desc,
            unit=self.unit,
            self=self.item)

        self.num_present = len([v for v in self.vals if v is not None])

        self.dlg = self.create_dialog(desc)
        fake_dlg = self.create_dialog(desc)
        if fake_dlg:
            fake_dlg.warp_speed()
            num_lines = len(fake_dlg.text_indices)
        else:
            num_lines = 0

        if self.num_present > 3:
            height = 48 + font_height(self.font) * num_lines
        else:
            height = 32 + font_height(self.font) * num_lines
            
        height += self.v_offset

        self.help_surf = base_surf.create_base_surf(ITEM_HELP_WIDTH, height, 'help_bg_base')
        self.h_surf = engine.create_surface((ITEM_HELP_WIDTH, height + 3), transparent=True)

    def _resolve_unit(self, item: ItemObject, unit: Optional[UnitObject]) -> Optional[UnitObject]:
        if unit:
            return unit
        if item.owner_nid:
            return game.get_unit(item.owner_nid)
        return None
            
    def create_dialog(self, desc: str):
        if desc:
            from app.engine import dialog
            desc = desc.replace('\n', '{br}')
            style = game.speak_styles.get('__default_help')
            font_type, font_color = self._resolve_help_style(style)
            dlg: dialog.Dialog = \
                dialog.Dialog.from_style(style, desc,
                                         width=ITEM_HELP_WIDTH,
                                         font_type=font_type,
                                         font_color=font_color)
            y_height = 32 if self.num_present > 3 else 16
            dlg.position = (0, y_height + self.v_offset)
        else:
            dlg = None
        return dlg

    def build_lines(self, desc, width):
        if not desc:
            desc = ''
        # Hard set num lines if desc is very short
        if '\n' in desc:
            lines = desc.splitlines()
            self.lines = []
            for line in lines:
                line = text_funcs.line_wrap(self.font, line, width)
                self.lines.extend(line)
        else:
            self.lines = text_funcs.line_wrap(self.font, desc, width)
        self.lines = fix_tags(self.lines)

    def draw(self, surf, pos, right=False):
        time = engine.get_time()
        if time > self.last_time + 1000:  # If it's been at least a second since last update
            self.start_time = time - 16
            self.transition_in = True
            self.transition_out = 0
            if self.dlg:
                self.create_dialog(self.dlg.plain_text)
        self.last_time = time

        help_surf = engine.copy_surface(self.help_surf)
        assigned_help_color = FONT[self.font].default_color if self.font in FONT else None
        name_color = assigned_help_color if (assigned_help_color and assigned_help_color != 'black') else 'blue'
        weapon_type = item_system.weapon_type(self.unit, self.item)
        if weapon_type:
            icons.draw_weapon(help_surf, weapon_type, (8, 8 + self.v_offset))
        render_text(help_surf, [self.text_font], [str(self.vals[0])], ['blue'], (50, 8 + self.v_offset), HAlignment.RIGHT)

        if self.name_override is not None:
            render_text(help_surf, [self.text_font], [self.name_override], [name_color], (8, 6))
            
        name_positions = [(56, 8), (106, 8), (8, 24), (56, 24), (106, 24)]
        name_positions.reverse()
        val_positions = [(100, 8), (144, 8), (50, 24), (100, 24), (144, 24)]
        val_positions.reverse()
        names = ['Rng', 'Wt', 'Mt', 'Hit', 'Crit']
        for v, n in zip(self.vals[1:], names):
            if v is not None:
                name_pos = name_positions.pop()
                render_text(help_surf, [self.text_font], [n], ['yellow'], (name_pos[0], name_pos[1] + self.v_offset))
                val_pos = val_positions.pop()
                render_text(help_surf, [self.text_font], [str(v)], ['blue'], (val_pos[0], val_pos[1] + self.v_offset), HAlignment.RIGHT)

        if self.dlg:
            self.dlg.update()
            self.dlg.draw(help_surf)

        surf = self.final_draw(surf, self.top_left(pos, right), time, help_surf)
        return surf

class SkillHelpDialog(HelpDialog):
    def __init__(self, skill: SkillObject, first: bool = True, unit_override: Optional[UnitObject] = None):
        self._init_help_fonts()

        # old behavior where the charge is just shown next to the name
        self.name = skill.name + self._get_charge_str(skill)
        self.last_time = self.start_time = 0
        self.transition_in = False
        self.transition_out = 0
        
        unit = self._resolve_unit(skill, unit_override)
        
        name_override: Optional[str] = skill_system.get_multi_desc_name_override(skill, unit)
        if not first and name_override is not None:
            # maintain parity with skill evals allowing access to the skill object via the 'skill' name
            self.name = text_funcs.translate_and_text_evaluate(name_override, unit, self=skill, local_args={'skill': skill})

        desc = skill.desc
        desc = text_funcs.translate_and_text_evaluate(desc, unit=unit_override, self=skill, local_args={'skill': skill})
        num_lines, self.greatest_line_len = self.measure_dialog(desc)
        if self.name:
            self.greatest_line_len = max(self.greatest_line_len, text_width(self.font, self.name))
            num_lines += 1

        self.create_dialog(desc)

        height = font_height(self.font) * num_lines + 16
        self.help_surf = base_surf.create_base_surf(self.dlg.width, height, 'help_bg_base')
        self.h_surf = engine.create_surface((self.dlg.width, height + 3), transparent=True)

    def _get_charge_str(self, skill: SkillObject) -> str:
        if skill.data.get('total_charge'): # this is so programmer-coded
            charge = ' %d / %d' % (skill.data['charge'], skill.data['total_charge'])
        else:
            charge = ''
        return charge

    def _resolve_unit(self, skill: SkillObject, unit: Optional[UnitObject]) -> Optional[UnitObject]:
        if unit:
            return unit
        if skill.owner_nid:
            return game.get_unit(skill.owner_nid)
        return None

class HelpInspector:
    """
    Gerencia uma sessão de inspeção de ajuda (Botão R):
    Unifica a navegação direcional, o balão flutuante (HelpDialog),
    o posicionamento das âncoras e a animação nativa do cursor (menus.Cursor).
    """
    def __init__(self, targets, start_idx: int = 0, orientation: str = 'horizontal', play_sfx: bool = True):
        from app.engine import menus
        from app.engine.sound import get_sound_thread

        self.get_sound_thread = get_sound_thread
        self.orientation = orientation
        self.play_sfx = play_sfx
        self.cursor = menus.Cursor()
        self.dialog = None
        self.dialog_pos = (0, 0)
        self.cursor_pos = (0, 0)

        self._parsed_targets = [self._parse_target(t) for t in targets] if targets else []
        self.idx = max(0, min(start_idx, len(self._parsed_targets) - 1)) if self._parsed_targets else 0

        if self.play_sfx:
            self.get_sound_thread().play_sfx('Info In')

        self._refresh()

    def _parse_target(self, t):
        if len(t) == 3 and isinstance(t[0], (tuple, list)) and isinstance(t[1], (tuple, list)):
            return t[0], t[1], t[2]
        elif len(t) == 3:
            x, y, text = t
            # Aplica o recuo nativo da engine (-12px em X e +2px em Y)
            return (x - 6, y), (x + 8, y + 16), text
        elif len(t) == 2:
            pos, text = t
            return (pos[0] - 6, pos[1]), (pos[0] + 8, pos[1] + 16), text
        elif len(t) == 4:
            x, y, text, dialog_pos = t
            return (x - 6, y), dialog_pos, text
        raise ValueError(f"Formato de alvo inválido para HelpInspector: {t}")

    def _refresh(self):
        if not self._parsed_targets:
            self.dialog = None
            return
        cursor_pos, dialog_pos, text = self._parsed_targets[self.idx]
        self.cursor_pos = cursor_pos
        self.dialog_pos = dialog_pos

        HelpDialogClass = getattr(self, 'HelpDialog', None) or globals().get('HelpDialog') or globals().get('HelpBox')
        self.dialog = HelpDialogClass(text) if HelpDialogClass else None

    def handle_input(self, event, directions=None) -> bool:
        directions = directions or []

        if event in ('INFO', 'BACK', 'SELECT'):
            if self.play_sfx:
                self.get_sound_thread().play_sfx('Info Out')
            return False

        if not self._parsed_targets:
            return True

        prev_idx = self.idx

        if self.orientation in ('horizontal', 'both', 'any'):
            if event == 'LEFT' or 'LEFT' in directions:
                self.idx = (self.idx - 1) % len(self._parsed_targets)
            elif event == 'RIGHT' or 'RIGHT' in directions:
                self.idx = (self.idx + 1) % len(self._parsed_targets)

        if self.orientation in ('vertical', 'both', 'any'):
            if event == 'UP' or 'UP' in directions:
                self.idx = (self.idx - 1) % len(self._parsed_targets)
            elif event == 'DOWN' or 'DOWN' in directions:
                self.idx = (self.idx + 1) % len(self._parsed_targets)

        if self.idx != prev_idx:
            if self.play_sfx:
                self.get_sound_thread().play_sfx('Select 5')
            self._refresh()

        return True

    def update(self):
        self.cursor.update()
        if self.dialog and hasattr(self.dialog, 'update'):
            self.dialog.update()

    def draw(self, surf):
        if not self._parsed_targets:
            return
        self.cursor.draw(surf, self.cursor_pos[0], self.cursor_pos[1])
        if self.dialog:
            self.dialog.draw(surf, self.dialog_pos)