from __future__ import annotations

import os
from typing import Any, Callable, Dict, List, Optional, Tuple

import pygame

from app.constants import COLORKEY
from app.data.database.database import DB, Database
from app.data.database.ui_screens import SlotElement, UIScreenPrefab
from app.data.resources.resources import RESOURCES, Resources
from app.engine import base_surf, engine, icons
from app.engine.fonts import FONT
from app.engine.graphics.text.text_renderer import render_text
from app.engine.ui.context import UIContext
from app.engine.ui.renderer import HelpRegion
from app.engine.ui.viewport import Rect, make_viewport
from app.sprites import SPRITES
from app.utilities import utils
from app.utilities.enums import HAlignment

SlotRenderer = Callable[[engine.Surface, Rect, SlotElement, UIContext], None]

_MAP_SPRITE_CACHE: Dict[Tuple[str, float], engine.Surface] = {}


def _font_key(preferred: str = 'ui_info') -> Optional[str]:
    if not FONT:
        return None
    for cand in (preferred, 'text', 'small'):
        if cand in FONT:
            return cand
    return next(iter(FONT))


def _draw_text(
    surf: engine.Surface,
    text: str,
    pos: Tuple[int, int],
    *,
    role: str = 'ui_info',
    color: Optional[str] = None,
    align: HAlignment = HAlignment.LEFT,
) -> None:
    fk = _font_key(role)
    if not fk or not text:
        return
    try:
        render_text(surf, [fk], [str(text)], [color], pos, align)
    except Exception:
        pass


def _draw_groove(surf: engine.Surface, topleft: Tuple[int, int], width: int, fill: float) -> None:
    if width < 6 or 'groove_back' not in SPRITES or 'groove_fill' not in SPRITES:
        return
    bg = SPRITES.get('groove_back')
    fg = SPRITES.get('groove_fill')
    if bg is None or fg is None or bg.get_width() < 5 or bg.get_height() < 5:
        return
    start = engine.subsurface(bg, (0, 0, 2, 5))
    mid = engine.subsurface(bg, (2, 0, 1, 5))
    end = engine.subsurface(bg, (3, 0, 2, 5))
    surf.blit(start, topleft)
    for idx in range(max(0, width - 2)):
        surf.blit(mid, (topleft[0] + 2 + idx, topleft[1]))
    surf.blit(end, (topleft[0] + width, topleft[1]))
    num_fill = int(utils.clamp(fill, 0.0, 1.0) * max(0, width - 1))
    for g in range(num_fill):
        surf.blit(fg, (topleft[0] + 1 + g, topleft[1] + 1))


def _load_standing_map_sprite(unit: Any, db: Database, resources: Resources) -> Optional[engine.Surface]:
    if unit is None:
        return None
    klass_nid = getattr(unit, 'klass', None)
    klass = db.classes.get(klass_nid) if klass_nid else None
    ms_nid = getattr(klass, 'map_sprite_nid', None) if klass is not None else None
    if not ms_nid:
        return None
    ms = resources.map_sprites.get(ms_nid)
    path = getattr(ms, 'stand_full_path', None) if ms is not None else None
    if not path or not os.path.isfile(path):
        return None
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return None
    key = (path, mtime)
    cached = _MAP_SPRITE_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        sheet = engine.image_load(path)
        sw, sh = sheet.get_size()
        cols = 3 if sw >= 48 else 1
        rows = 3 if sh >= 48 else 1
        fw = max(1, sw // cols)
        fh = max(1, sh // rows)
        frame = engine.subsurface(sheet, (0, 0, fw, fh))
        copied = engine.convert_surface(frame)
        engine.set_colorkey(copied, COLORKEY, rleaccel=True)
        _MAP_SPRITE_CACHE[key] = copied
        return copied
    except Exception:
        return None


def _draw_unit_portrait(dest: engine.Surface, rect: Rect, unit: Any) -> None:
    if unit is None:
        return
    try:
        im, offset = icons.get_portrait(unit)
        if im is None:
            return
        pw = min(80, im.get_width())
        ph = min(72, im.get_height())
        if offset is not None and len(offset) == 2:
            sub = engine.subsurface(im, (offset[0], offset[1], pw, ph))
        else:
            sub = im
        px = rect[0] + (rect[2] - sub.get_width()) // 2
        py = rect[1] + (rect[3] - sub.get_height()) // 2
        dest.blit(sub, (px, py))
    except Exception:
        pass


def _page_logo_sprite_name(page_id: str, active_page: Optional[UIScreenPrefab]) -> Optional[str]:
    if active_page is not None and active_page.page_logo:
        return active_page.page_logo
    mapping = {
        'personal_data': 'info_title_personal_data',
        'equipment': 'info_title_items',
        'supports_wlvl': 'info_title_weapon',
        'skills': 'skills',
        'notes': 'info_title_notes',
    }
    return mapping.get(page_id)


def _draw_panel_box(dest: engine.Surface, rect: Rect, sprite: str = 'menu_bg_base') -> None:
    x, y, w, h = rect
    if w < 16 or h < 16:
        return
    try:
        surf = base_surf.create_base_surf(w, h, sprite)
        dest.blit(surf, (x, y))
    except Exception:
        box = engine.create_surface((w, h), transparent=True)
        box.fill((28, 34, 52, 210))
        dest.blit(box, (x, y))


def build_preview_slot_renderers(
    db: Database = DB,
    resources: Resources = RESOURCES,
    ctx: Optional[UIContext] = None,
    *,
    active_page_screen: Optional[UIScreenPrefab] = None,
    renderer: Optional[Any] = None,
    out_help_regions: Optional[List[HelpRegion]] = None,
    _nested: bool = False,
) -> Dict[str, SlotRenderer]:
    """Build real Pygame slot renderers for the UI Editor so slots render live game visuals."""
    active_ctx = ctx or UIContext()

    def _portrait(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        _draw_unit_portrait(dest, rect, c.unit)

    def _portrait_right(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        _draw_unit_portrait(dest, rect, c.unit2 or c.unit)

    def _hp_section(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        x, y, w, h = rect
        growth_flag = bool(c.local_args.get('growth_flag', False))
        if growth_flag:
            hp_g = 0
            if c.unit is not None and getattr(c.unit, 'growths', None):
                hp_g = int(c.unit.growths.get('HP', 60))
            _draw_text(dest, f'{hp_g}%', (x + 39, y), role='ui_info', color='blue', align=HAlignment.RIGHT)
            return
        cur_hp = c.local_args.get('current_hp', 20)
        max_hp = c.local_args.get('max_hp', 20)
        if 'info_unit' in SPRITES:
            iu = SPRITES.get('info_unit')
            if iu is not None and iu.get_width() >= 40 and iu.get_height() >= 28:
                slash = engine.subsurface(iu, (24, 14, 16, 14))
                dest.blit(slash, (x + 24, y))
        _draw_text(dest, str(cur_hp), (x + 26, y), role='ui_info', color='blue', align=HAlignment.RIGHT)
        _draw_text(dest, str(max_hp), (x + 56, y), role='ui_info', color='blue', align=HAlignment.RIGHT)

    def _portrait_section(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        x, y, w, h = rect
        _draw_unit_portrait(dest, (x + 8, y + 8, 80, 72), c.unit)
        _draw_text(dest, str(c.local_args.get('unit_display_name', '')), (x + w // 2, y + 86), align=HAlignment.CENTER)
        _draw_text(dest, str(c.local_args.get('class_name', '')), (x + 8, y + 110))
        lv = c.local_args.get('level', 1)
        exp = c.local_args.get('exp', 0)
        _draw_text(dest, f'Lv {lv}  E {exp}', (x + 8, y + 134), color='yellow')
        _hp_section(dest, (x + 8, y + 158, 64, 16), _elem, c)

    def _map_sprite(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        frame = _load_standing_map_sprite(c.unit, db, resources)
        if frame is not None:
            px = rect[0] + (rect[2] - frame.get_width()) // 2
            py = rect[1] + (rect[3] - frame.get_height()) // 2
            dest.blit(frame, (px, py))

    def _page_header(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        x, y, w, h = rect
        page_id = str(c.local_args.get('page_id', 'personal_data'))
        logo_nid = _page_logo_sprite_name(page_id, active_page_screen)
        if logo_nid and logo_nid in SPRITES:
            img = SPRITES.get(logo_nid)
            if img is not None:
                # gui.Logo uses an 8-frame vertical animated sprite strip
                if img.get_height() >= 64 and img.get_height() > h * 2:
                    frame_h = max(1, img.get_height() // 8)
                    img = engine.subsurface(img, (0, 0, img.get_width(), frame_h))
                dest.blit(img, (x + (w - img.get_width()) // 2, y + (h - img.get_height()) // 2))
                return
        title = str(c.local_args.get('page_title', 'Personal Data'))
        _draw_text(dest, title, (x + w // 2, y + max(0, (h - 16) // 2)), align=HAlignment.CENTER)

    def _page_arrows(dest: engine.Surface, rect: Rect, _elem: SlotElement, _c: UIContext) -> None:
        x, y, w, h = rect
        if 'scroll_arrow' in SPRITES:
            sheet = SPRITES.get('scroll_arrow')
            if sheet is not None and sheet.get_width() >= 8 and sheet.get_height() >= 14:
                left_arr = engine.subsurface(sheet, (0, 0, 8, 14))
                right_arr = engine.flip_horiz(left_arr)
                ay = y + max(0, (h - 14) // 2)
                dest.blit(left_arr, (x, ay))
                dest.blit(right_arr, (max(x, x + w - 8), ay))
                return
        _draw_text(dest, '<', (x, y), color='yellow')
        _draw_text(dest, '>', (x + max(0, w - 8), y), color='yellow')

    def _personal_data(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        x, y, w, h = rect
        growths = bool(c.local_args.get('growth_flag', False))
        left_rows = list(c.local_args.get('left_stats') or [])
        right_rows = list(c.local_args.get('right_stats') or [])
        col_w = max(48, (w - 16) // 2)
        val_off = col_w * 39 // 64
        max_groove = max(12, col_w - 22)
        for idx, row in enumerate(left_rows):
            ry = y + 4 + idx * 16
            if ry + 14 > y + h:
                break
            if not growths:
                frac = float(row.get('value', 0)) / max(1, int(row.get('max', 30)))
                _draw_groove(dest, (x + 27, ry + 8), max_groove, frac)
            _draw_text(dest, row.get('name', ''), (x + 8, ry), color=row.get('color') or 'yellow')
            _draw_text(dest, row.get('display', ''), (x + 8 + val_off, ry), color='blue', align=HAlignment.RIGHT)
        for idx, row in enumerate(right_rows):
            ry = y + 4 + idx * 16
            if ry + 14 > y + h:
                break
            _draw_text(dest, row.get('name', ''), (x + 8 + col_w, ry), color=row.get('color') or 'yellow')
            _draw_text(dest, row.get('display', ''), (x + 8 + col_w + val_off, ry), color='blue', align=HAlignment.RIGHT)

    def _equipment(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        x, y, w, h = rect
        eq_rows = list(c.local_args.get('equipment_rows') or [])
        top_y = 4
        for idx, row in enumerate(eq_rows[:6]):
            ry = y + top_y + idx * 16
            if row.get('equipped') and 'equipment_highlight' in SPRITES:
                hl = SPRITES.get('equipment_highlight')
                if hl is not None:
                    dest.blit(hl, (x + 8, ry + 8))
            item_obj = row.get('item')
            if item_obj is not None:
                ic = icons.get_icon(item_obj)
                if ic is not None:
                    dest.blit(ic, (x + 8, ry))
            _draw_text(dest, row.get('name', ''), (x + 26, ry), color=row.get('color') or None)
            _draw_text(dest, row.get('uses_text', '--/--'), (x + min(w - 8, 128), ry), color='blue', align=HAlignment.RIGHT)

        col_w = max(48, (w - 16) // 2)
        col1_x = x + 8
        col2_x = col1_x + col_w
        val_off = col_w * 39 // 64
        row_step = 20 if h >= 180 else 16
        y_crit = min(y + 194, max(y + top_y + 96, y + h - 22))
        y_hit = y_crit - row_step
        y_atk = y_hit - row_step
        div_y = y_atk - 10
        if div_y > y + 8:
            pygame.draw.line(dest, (100, 90, 80), (col1_x, div_y), (x + w - 8, div_y))
        stats_l = (
            ('Atk', str(c.local_args.get('combat_atk', c.local_args.get('atk', '--'))), y_atk),
            ('Hit', str(c.local_args.get('combat_hit', c.local_args.get('hit', '--'))), y_hit),
            ('Crit', str(c.local_args.get('combat_crit', c.local_args.get('crit', '--'))), y_crit),
        )
        stats_r = (
            ('Avoid', str(c.local_args.get('combat_avoid', c.local_args.get('avoid', '--'))), y_atk),
            ('AS', str(c.local_args.get('combat_as', c.local_args.get('attack_speed', '--'))), y_hit),
            ('Rng', str(c.local_args.get('combat_rng', '1')), y_crit),
        )
        for lbl, val, sy in stats_l:
            _draw_text(dest, lbl, (col1_x, sy), color='yellow')
            _draw_text(dest, val, (col1_x + val_off, sy), color='white', align=HAlignment.RIGHT)
        for lbl, val, sy in stats_r:
            _draw_text(dest, lbl, (col2_x, sy), color='yellow')
            _draw_text(dest, val, (col2_x + val_off, sy), color='white', align=HAlignment.RIGHT)

    def _wexp(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        x, y, w, h = rect
        rows = list(c.local_args.get('wexp_rows') or [])
        col_w = max(48, (w - 16) // 2)
        for idx, row in enumerate(rows[:4]):
            cx = idx % 2
            cy = idx // 2
            ox = x + 8 + cx * col_w
            oy = y + 4 + cy * 16
            if oy + 14 > y + h:
                break
            w_nid = row.get('weapon')
            if w_nid:
                try:
                    icons.draw_weapon(dest, w_nid, (ox, oy))
                except Exception:
                    pass
            _draw_groove(dest, (ox + 18, oy + 6), max(12, col_w - 24), float(row.get('progress', 0.5)))
            _draw_text(dest, row.get('rank', 'C'), (ox + 7 + col_w // 2, oy), color='blue', align=HAlignment.CENTER)

    def _supports(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        x, y, w, h = rect
        rows = list(c.local_args.get('support_rows') or [])
        col_w = max(48, (w - 16) // 2)
        for idx, row in enumerate(rows[:6]):
            cx = idx % 2
            cy = idx // 2
            ox = x + 8 + cx * col_w
            oy = y + 4 + cy * 16
            if oy + 14 > y + h:
                break
            aff = row.get('affinity')
            if aff is not None:
                try:
                    icons.draw_item(dest, aff, (ox, oy))
                except Exception:
                    pass
            _draw_text(dest, row.get('partner_name', ''), (ox + 16, oy), role='narrow')
            _draw_text(dest, row.get('rank', 'C'), (ox + col_w - 4, oy), color='yellow', align=HAlignment.RIGHT)

    def _skills(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        x, y, w, h = rect
        sections = (
            ('Unique', list(c.local_args.get('unique_skills') or [])),
            ('Personal', list(c.local_args.get('personal_skills') or [])),
            ('Class', list(c.local_args.get('class_skills') or [])),
            ('Status', list(c.local_args.get('status_skills') or [])),
        )
        cy = y + 4
        for title, items in sections:
            if cy + 16 > y + h:
                break
            _draw_text(dest, title, (x + 8, cy), role='small', color='yellow')
            cy += 14
            for i, sk in enumerate(items[:6]):
                ic = icons.get_icon(sk)
                if ic is not None:
                    dest.blit(ic, (x + 10 + i * 20, cy))
            cy += 22

    def _fatigue(dest: engine.Surface, rect: Rect, _elem: SlotElement, _c: UIContext) -> None:
        x, y, w, h = rect
        _draw_text(dest, 'Ftg', (x + 4, y), color='yellow')
        _draw_groove(dest, (x + 28, y + 6), max(20, min(88, w - 36)), 0.35)

    def _notes(dest: engine.Surface, rect: Rect, _elem: SlotElement, _c: UIContext) -> None:
        x, y, w, h = rect
        _draw_text(dest, 'Bio', (x + 8, y + 4), color='blue')
        _draw_text(dest, 'Sample unit note', (x + 56, y + 4))

    def _page_content(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        rx, ry, rw, rh = rect
        if rw <= 0 or rh <= 0 or _nested:
            return
        if active_page_screen is not None and renderer is not None:
            try:
                page_vp = make_viewport(max(16, rw), max(16, rh))
                nested_slots = build_preview_slot_renderers(
                    db, resources, c, active_page_screen=None, renderer=renderer, _nested=True
                )
                page_res = renderer.render_screen(
                    active_page_screen,
                    c,
                    viewport=page_vp,
                    db=db,
                    resources=resources,
                    use_cache=False,
                    show_placeholders=False,
                    slot_renderers=nested_slots,
                )
                sx, sy, _, _ = page_res.layout.screen_rect
                dest.blit(page_res.surface, (rx + sx, ry + sy))
                if out_help_regions is not None:
                    for hr in page_res.help_regions_in_viewport():
                        hx, hy, hw, hh = hr.rect
                        out_help_regions.append(HelpRegion(nid=hr.nid, rect=(rx + hx, ry + hy, hw, hh), text=hr.text))
                return
            except Exception:
                pass
        _personal_data(dest, rect, _elem, c)

    def _weapon_icon(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        wep = c.local_args.get('weapon')
        if wep is not None:
            ic = icons.get_icon(wep)
            if ic is not None:
                dest.blit(ic, (rect[0], rect[1]))

    def _def_weapon_icon(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        wep = c.local_args.get('defender_weapon') or c.local_args.get('weapon')
        if wep is not None:
            ic = icons.get_icon(wep)
            if ic is not None:
                dest.blit(ic, (rect[0], rect[1]))

    def _new_skill_icon(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        sk = c.local_args.get('new_skill')
        if sk is not None:
            ic = icons.get_icon(sk)
            if ic is not None:
                dest.blit(ic, (rect[0], rect[1]))

    def _item_deltas(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        x, y, w, h = rect
        _draw_text(dest, f"Atk {c.local_args.get('damage', 14)}", (x + 4, y + 2), color='yellow')
        _draw_text(dest, f"Hit {c.local_args.get('accuracy', 92)}", (x + 4, y + 18), color='yellow')
        _draw_text(dest, f"Crit {c.local_args.get('crit', 10)}", (x + max(48, w // 2), y + 2), color='yellow')
        _draw_text(dest, f"AS {c.local_args.get('attack_speed', 11)}", (x + max(48, w // 2), y + 18), color='yellow')

    def _playtime(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        _draw_text(dest, str(c.local_args.get('playtime', '0:12:34')), (rect[0] + rect[2] // 2, rect[1]), align=HAlignment.CENTER)

    def _funds(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        _draw_panel_box(dest, rect)
        money = c.local_args.get('money', 5000)
        _draw_text(dest, f'Funds  {money}G', (rect[0] + 8, rect[1] + max(2, (rect[3] - 16) // 2)), color='yellow')

    def _conditions_table(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        x, y, w, h = rect
        _draw_text(dest, 'Win:', (x + 6, y + 4), color='yellow')
        _draw_text(dest, str(c.local_args.get('win_text', 'Seize gate')), (x + 42, y + 4))
        _draw_text(dest, 'Loss:', (x + 6, y + 22), color='red')
        _draw_text(dest, str(c.local_args.get('loss_text', 'Lord falls')), (x + 42, y + 22))

    def _stat_gains(dest: engine.Surface, rect: Rect, _elem: SlotElement, c: UIContext) -> None:
        x, y, w, h = rect
        rows = list(c.local_args.get('stat_rows') or [])[:6]
        col_w = max(56, w // 2)
        for idx, row in enumerate(rows):
            cx = idx % 2
            cy = idx // 2
            rx = x + 6 + cx * col_w
            ry = y + 4 + cy * 16
            if ry + 14 > y + h:
                break
            _draw_text(dest, row.get('name', ''), (rx, ry), color='yellow')
            _draw_text(dest, str(row.get('value', 5)), (rx + col_w - 28, ry), color='blue', align=HAlignment.RIGHT)
            if idx % 2 == 0:
                _draw_text(dest, '+1', (rx + col_w - 6, ry), color='green', align=HAlignment.RIGHT)

    def _generic_panel(label: str) -> SlotRenderer:
        def _fn(dest: engine.Surface, rect: Rect, _elem: SlotElement, _c: UIContext) -> None:
            _draw_panel_box(dest, rect)
            _draw_text(dest, label, (rect[0] + rect[2] // 2, rect[1] + max(2, (rect[3] - 16) // 2)), role='small', align=HAlignment.CENTER)
        return _fn

    def _background(dest: engine.Surface, rect: Rect, _elem: SlotElement, _c: UIContext) -> None:
        if 'bg_black' in SPRITES and SPRITES.get('bg_black') is not None:
            dest.blit(SPRITES.get('bg_black'), (rect[0], rect[1]))

    return {
        'background': _background,
        'portrait': _portrait,
        'unit_portrait': _portrait,
        'portrait_left': _portrait,
        'portrait_right': _portrait_right,
        'portrait_section': _portrait_section,
        'hp_section': _hp_section,
        'map_sprite': _map_sprite,
        'unit_map_sprite': _map_sprite,
        'leader_map_sprite': _map_sprite,
        'page_header': _page_header,
        'page_title': _page_header,
        'page_arrows': _page_arrows,
        'page_content': _page_content,
        'personal_data': _personal_data,
        'growths': _personal_data,
        'equipment': _equipment,
        'wexp': _wexp,
        'supports': _supports,
        'skills': _skills,
        'fatigue': _fatigue,
        'notes': _notes,
        'attacker_weapon_icon': _weapon_icon,
        'defender_weapon_icon': _def_weapon_icon,
        'spell_icon': _weapon_icon,
        'item_icon': _weapon_icon,
        'weapon_type_icon': _weapon_icon,
        'new_skill_icon': _new_skill_icon,
        'item_deltas': _item_deltas,
        'playtime': _playtime,
        'funds': _funds,
        'conditions_table': _conditions_table,
        'stat_gains': _stat_gains,
        'pick_card': _generic_panel('Pick 6/8'),
        'fatigue_card': _generic_panel('Fatigue'),
        'quick_disp': _generic_panel('Manage'),
        'main_menu': _generic_panel('Command Menu'),
        'unit_menu': _generic_panel('Unit Grid'),
        'unit_items': _generic_panel('Inventory'),
        'class_menu': _generic_panel('Class List'),
        'description': _generic_panel('Description'),
        'name_card': _generic_panel('Class Name'),
        'skill_card': _generic_panel('Skills & Weapons'),
        'stat_bonuses': _generic_panel('Stat Bonuses'),
        'header': _generic_panel('Header'),
        'trade_menu': _generic_panel('Trade'),
        'equipped_menu': _generic_panel('Equipped Skills'),
        'button_hints': _generic_panel('Select / Back'),
        'confirm_dialog': _generic_panel('Confirm?'),
    }
