from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple, cast

from app.constants import COLORKEY
from app.data.database.database import DB, Database
from app.data.database.ui_screens import (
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
    UIScreenPrefab,
)
from app.data.resources.resources import RESOURCES, Resources
from app.engine import base_surf, engine, icons, image_mods, text_funcs
from app.engine.fonts import FONT
from app.engine.graphics.text.text_renderer import fix_tags, render_text, text_width
from app.engine.ui.context import UIContext, resolve_option_pairs
from app.engine.ui.help import HelpRegion
from app.engine.ui.layout import ResolvedLayout, ResolvedNode, resolve_layout
from app.engine.ui.overrides import apply_resolution_overrides, matching_overrides
from app.engine.ui.viewport import Rect, UIViewport, get_runtime_viewport
from app.sprites import SPRITES
from app.utilities import utils
from app.utilities.enums import HAlignment

_LOGGER = logging.getLogger(__name__)
_ICON_CELL_SIZES: Dict[str, Tuple[int, int]] = {
    'icons16': (16, 16),
    'icons32': (32, 32),
    'icons80': (80, 72),
}
_HALIGN_MAP: Dict[str, HAlignment] = {
    'left': HAlignment.LEFT,
    'center': HAlignment.CENTER,
    'right': HAlignment.RIGHT,
}
_MAX_CACHE_ENTRIES = 64

SlotRenderer = Callable[[engine.Surface, Rect, SlotElement, UIContext], None]


@dataclass
class RenderResult:
    surface: engine.Surface
    layout: ResolvedLayout
    errors: Dict[str, str] = field(default_factory=dict)
    help_regions: List[HelpRegion] = field(default_factory=list)
    slot_rects: Dict[str, Rect] = field(default_factory=dict)
    template_nid_map: Dict[str, str] = field(default_factory=dict)
    applied_override_count: int = 0

    def slot_rect_in_viewport(self, slot_name: str) -> Optional[Rect]:
        rect = self.slot_rects.get(slot_name)
        if rect is None:
            return None
        sx, sy, _, _ = self.layout.screen_rect
        return (sx + rect[0], sy + rect[1], rect[2], rect[3])

    def help_regions_in_viewport(self) -> List[HelpRegion]:
        sx, sy, _, _ = self.layout.screen_rect
        return [
            HelpRegion(r.nid, (sx + r.rect[0], sy + r.rect[1], r.rect[2], r.rect[3]), r.text)
            for r in self.help_regions
        ]


def _get_sprite(nid: Optional[str]) -> Optional[engine.Surface]:
    """Fetch a sprite surface without substituting the global black-tile fallback."""
    if not nid or nid not in SPRITES:
        return None
    entry = dict.__getitem__(SPRITES, nid)
    if entry.image is None and getattr(entry, 'full_path', None):
        if not os.path.exists(entry.full_path):
            return None
        img = engine.image_load(entry.full_path)  # type: ignore[no-untyped-call]
        if engine.has_display() and img.get_bitsize() > 8:
            img = engine.convert_for_display(img)
        entry.image = img
    return cast(Optional[engine.Surface], entry.image)


def _apply_opacity(surf: engine.Surface, opacity: float) -> engine.Surface:
    opacity = float(utils.clamp(float(opacity), 0.0, 1.0))
    if opacity >= 0.999:
        return surf
    alpha_surf = engine.convert_alpha_surface(surf)
    return cast(engine.Surface, image_mods.make_translucent(alpha_surf, 1.0 - opacity))  # type: ignore[no-untyped-call]


def scale_surface(
    surf: engine.Surface,
    target_w: int,
    target_h: int,
    mode: str,
    slice_l: int = 0,
    slice_r: int = 0,
    slice_t: int = 0,
    slice_b: int = 0,
) -> engine.Surface:
    """Scale or slice ``surf`` into ``(target_w, target_h)`` according to ``mode``."""
    tw = max(0, int(target_w))
    th = max(0, int(target_h))
    sw, sh = surf.get_size()
    if tw == 0 or th == 0 or sw == 0 or sh == 0:
        return engine.create_surface((max(1, tw), max(1, th)), transparent=True)
    if mode == 'none' or (sw == tw and sh == th):
        return surf
    if mode == 'stretch':
        return cast(engine.Surface, engine.transform_scale(surf, (tw, th)))  # type: ignore[no-untyped-call]
    if mode == 'tile':
        out = engine.create_surface((tw, th), transparent=True)
        for y in range(0, th, sh):
            for x in range(0, tw, sw):
                out.blit(surf, (x, y))
        return out
    if mode == 'contain':
        factor = min(tw / sw, th / sh)
        nw = max(1, int(round(sw * factor)))
        nh = max(1, int(round(sh * factor)))
        scaled = engine.transform_scale(surf, (nw, nh))  # type: ignore[no-untyped-call]
        out = engine.create_surface((tw, th), transparent=True)
        out.blit(scaled, ((tw - nw) // 2, (th - nh) // 2))
        return out
    if mode == 'cover':
        factor = max(tw / sw, th / sh)
        nw = max(1, int(round(sw * factor)))
        nh = max(1, int(round(sh * factor)))
        scaled = engine.transform_scale(surf, (nw, nh))  # type: ignore[no-untyped-call]
        out = engine.create_surface((tw, th), transparent=True)
        out.blit(scaled, ((tw - nw) // 2, (th - nh) // 2))
        return out
    if mode == 'custom_slice':
        return _custom_slice_surface(surf, tw, th, slice_l, slice_r, slice_t, slice_b)
    return surf


def _custom_slice_surface(
    surf: engine.Surface,
    tw: int,
    th: int,
    slice_l: int,
    slice_r: int,
    slice_t: int,
    slice_b: int,
) -> engine.Surface:
    """Arbitrary 9-slice preserving exact pixel borders (e.g. legacy 240x160 info backgrounds)."""
    sw, sh = surf.get_size()
    l = int(utils.clamp(int(slice_l), 0, sw))
    r = int(utils.clamp(int(slice_r), 0, sw - l))
    t = int(utils.clamp(int(slice_t), 0, sh))
    b = int(utils.clamp(int(slice_b), 0, sh - t))
    mid_sw = sw - l - r
    mid_sh = sh - t - b

    dl = min(l, tw)
    dr = min(r, max(0, tw - dl))
    dt = min(t, th)
    db = min(b, max(0, th - dt))
    mid_dw = max(0, tw - dl - dr)
    mid_dh = max(0, th - dt - db)

    src_xs = [(0, l, 0, dl), (l, mid_sw, dl, mid_dw), (sw - r, r, tw - dr, dr)]
    src_ys = [(0, t, 0, dt), (t, mid_sh, dt, mid_dh), (sh - b, b, th - db, db)]

    out = engine.create_surface((tw, th), transparent=True)
    for sx, s_w, dx, d_w in src_xs:
        if s_w <= 0 or d_w <= 0:
            continue
        for sy, s_h, dy, d_h in src_ys:
            if s_h <= 0 or d_h <= 0:
                continue
            patch = engine.subsurface(surf, (sx, sy, s_w, s_h))
            if s_w != d_w or s_h != d_h:
                patch = engine.transform_scale(patch, (d_w, d_h))  # type: ignore[no-untyped-call]
            out.blit(patch, (dx, dy))
    return out


def _resolve_font_key(elem: TextElement, color_override: Optional[str] = None) -> Optional[Tuple[str, Optional[str]]]:
    if not FONT:
        return None
    requested = elem.font or 'text'
    color = color_override if color_override is not None else (elem.color or None)
    if requested in FONT:
        return (requested, color)
    if 'text' in FONT:
        return ('text', color)
    return (next(iter(FONT)), color)


def _split_and_wrap_lines(
    text: str, font_key: str, wrap: bool, max_width: Optional[int]
) -> List[str]:
    if not text:
        return ['']
    raw_lines = text.split('\n')
    if wrap and max_width is not None and max_width > 0:
        wrapped: List[str] = []
        for raw in raw_lines:
            if not raw:
                wrapped.append('')
            else:
                wrapped.extend(text_funcs.line_wrap(font_key, raw, max_width))
        raw_lines = wrapped or ['']
    return list(fix_tags(raw_lines))


def _is_slice9_sprite_name(sprite_nid: str) -> bool:
    return '_bg' in sprite_nid or sprite_nid in base_surf.HARDCODED_BG_SURFS


def _draw_missing_placeholder(
    dest: engine.Surface,
    rect: Rect,
    fill: Tuple[int, int, int, int] = (220, 40, 180, 96),
    border: Tuple[int, int, int, int] = (255, 80, 220, 220),
    label: str = '',
) -> None:
    x, y, w, h = rect
    if w <= 0 or h <= 0:
        return
    box = engine.create_surface((w, h), transparent=True)
    box.fill(fill)
    for px in range(w):
        if (px // 3) % 2 == 0 or not label:
            box.set_at((px, 0), border)
            box.set_at((px, h - 1), border)
    for py in range(h):
        if (py // 3) % 2 == 0 or not label:
            box.set_at((0, py), border)
            box.set_at((w - 1, py), border)
    if label and FONT:
        fk = 'small' if 'small' in FONT else ('text' if 'text' in FONT else next(iter(FONT)))
        try:
            render_text(box, [fk], [label], [None], (w // 2, max(1, (h - FONT[fk].height) // 2)), HAlignment.CENTER)
        except Exception:
            pass
    dest.blit(box, (x, y))


def _hashable_value(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if hasattr(value, 'uid'):
        return ('uid', value.uid, getattr(value, 'nid', None))
    if hasattr(value, 'nid'):
        return ('nid', value.nid, getattr(value, 'portrait_nid', None), getattr(value, 'icon_nid', None))
    if isinstance(value, dict):
        return tuple(sorted((str(k), _hashable_value(v)) for k, v in value.items()))
    if isinstance(value, (list, tuple)):
        return tuple(_hashable_value(v) for v in value)
    return id(value)


def _prefix_clone_nids(
    elem: UIElementPrefab, prefix: str, template_nid_map: Dict[str, str]
) -> None:
    orig = elem.nid or elem.element_type
    expanded = f'{prefix}.{orig}'
    elem.nid = expanded
    template_nid_map[expanded] = orig
    for child in elem.children:
        _prefix_clone_nids(child, prefix, template_nid_map)


class UIRenderer:
    """Shared pygame renderer for UIScreenPrefab used by both runtime and editor preview."""

    def __init__(self) -> None:
        self._cache: Dict[str, Tuple[Any, RenderResult]] = {}
        self._panorama_cache: Dict[Tuple[str, int], engine.Surface] = {}
        self._cache_generation: int = -1

    def clear_cache(self) -> None:
        self._cache.clear()
        self._panorama_cache.clear()

    def _check_generation(self) -> None:
        if self._cache_generation != engine.display_generation:
            self.clear_cache()
            self._cache_generation = engine.display_generation

    def _get_panorama(self, nid: Optional[str], resources: Resources) -> Optional[engine.Surface]:
        if not nid:
            return None
        pano = resources.panoramas.get(nid)
        if not pano:
            return None
        full_path = getattr(pano, 'full_path', None)
        if not full_path:
            return None
        if not os.path.exists(full_path):
            if getattr(pano, 'get_all_paths', None):
                paths = pano.get_all_paths()  # type: ignore[no-untyped-call]
                full_path = paths[0] if paths else None
            if not full_path or not os.path.exists(full_path):
                return None
        key = (full_path, engine.display_generation)
        cached = self._panorama_cache.get(key)
        if cached is None:
            cached = engine.image_load(full_path)  # type: ignore[no-untyped-call]
            if engine.has_display() and cached.get_bitsize() > 8:
                cached = engine.convert_for_display(cached)
            self._panorama_cache[key] = cached
        return cached

    def _get_sheet_icon(
        self, catalog_name: str, nid: Optional[str], index: Tuple[int, int], resources: Resources
    ) -> Optional[engine.Surface]:
        if not nid or catalog_name not in _ICON_CELL_SIZES:
            return None
        sheet = getattr(resources, catalog_name).get(nid)
        if not sheet or not getattr(sheet, 'full_path', None):
            return None
        if not os.path.exists(sheet.full_path):
            return None
        if sheet.image is None:
            sheet.image = engine.image_load(sheet.full_path)  # type: ignore[no-untyped-call]
        cw, ch = _ICON_CELL_SIZES[catalog_name]
        ix, iy = max(0, int(index[0])), max(0, int(index[1]))
        sub = engine.subsurface(sheet.image, (ix * cw, iy * ch, cw, ch))
        if sub.get_width() <= 0 or sub.get_height() <= 0:
            return None
        copied = engine.convert_surface(sub)
        engine.set_colorkey(copied, COLORKEY, rleaccel=True)  # type: ignore[no-untyped-call]
        return copied

    def _resolve_icon_surface(
        self, elem: IconElement, eval_val: Any, db: Database, resources: Resources
    ) -> Optional[engine.Surface]:
        src = elem.icon_source
        if src in _ICON_CELL_SIZES:
            ix = elem.icon_index[0] if len(elem.icon_index) >= 1 else 0
            iy = elem.icon_index[1] if len(elem.icon_index) >= 2 else 0
            return self._get_sheet_icon(src, elem.icon_nid, (ix, iy), resources)
        db_icon_catalogs: Dict[str, Any] = {
            'item': db.items,
            'skill': db.skills,
            'weapon': db.weapons,
            'affinity': db.affinities,
        }
        if src in db_icon_catalogs:
            obj: Any = db_icon_catalogs[src].get(elem.icon_nid) if elem.icon_nid else None
            return icons.get_icon(obj)
        if src == 'faction':
            faction = db.factions.get(elem.icon_nid) if elem.icon_nid else None
            if not faction:
                return None
            surf = engine.create_surface((32, 32), transparent=True)
            icons.draw_faction(surf, faction, (0, 0))
            return surf
        if src == 'expr':
            if eval_val is None:
                return None
            if isinstance(eval_val, (tuple, list)) and len(eval_val) == 2 and isinstance(eval_val[1], (tuple, list)):
                return self._get_sheet_icon('icons16', str(eval_val[0]), (eval_val[1][0], eval_val[1][1]), resources)
            if hasattr(eval_val, 'icon_nid') and hasattr(eval_val, 'icon_index'):
                return icons.get_icon(eval_val)
            if isinstance(eval_val, str):
                by_alias = icons.get_icon_by_name(eval_val)
                if by_alias is not None:
                    return by_alias
                for catalog in db_icon_catalogs.values():
                    found = catalog.get(eval_val)
                    if found is not None:
                        return icons.get_icon(found)
        return None

    def _resolve_portrait_surface(
        self, elem: PortraitElement, target: Any, width: int, height: int, db: Database, resources: Resources
    ) -> Optional[engine.Surface]:
        mode = elem.display_mode
        surf: Optional[engine.Surface] = None
        if elem.portrait_source == 'portrait':
            nid = elem.source_nid
            if nid:
                if mode == 'chibi':
                    p = resources.portraits.get(nid)
                    if p:
                        surf = icons.get_chibi(p)
                else:
                    surf, _ = icons.get_portrait_from_nid(nid)
        elif elem.portrait_source == 'faction' or mode == 'faction':
            if hasattr(target, 'icon_nid'):
                faction = target
            elif isinstance(target, str):
                faction = db.factions.get(target)
            else:
                fac_nid = getattr(target, 'faction', None) if target is not None else None
                faction = db.factions.get(fac_nid) if isinstance(fac_nid, str) and fac_nid else None
            if faction:
                surf = engine.create_surface((32, 32), transparent=True)
                icons.draw_faction(surf, faction, (0, 0))
        elif target is not None:
            portrait_nid = getattr(target, 'portrait_nid', None)
            faction_nid = getattr(target, 'faction', None)
            if mode == 'chibi':
                if not portrait_nid and faction_nid:
                    faction = db.factions.get(faction_nid)
                    if faction:
                        surf = engine.create_surface((32, 32), transparent=True)
                        icons.draw_faction(surf, faction, (0, 0))
                elif portrait_nid:
                    p = resources.portraits.get(portrait_nid)
                    if p:
                        surf = icons.get_chibi(p)
            elif mode == 'portrait_fit' and width > 0 and height > 0:
                surf = icons.get_portrait_with_size(target, width, height)
            else:
                surf, _ = icons.get_portrait(target)

        if surf is not None and elem.flip_x:
            surf = engine.flip_horiz(surf)  # type: ignore[no-untyped-call]
        return surf

    def _resolve_sprite_surface(self, elem: SpriteElement, resources: Resources) -> Optional[engine.Surface]:
        if elem.source == 'panorama':
            surf = self._get_panorama(elem.sprite, resources)
        else:
            surf = _get_sprite(elem.sprite)
        if surf is None:
            return None
        if elem.use_subrect and elem.sub_w > 0 and elem.sub_h > 0:
            surf = engine.subsurface(surf, (elem.sub_x, elem.sub_y, elem.sub_w, elem.sub_h))
        if elem.flip_x:
            surf = engine.flip_horiz(surf)  # type: ignore[no-untyped-call]
        if elem.flip_y:
            surf = engine.flip_vert(surf)  # type: ignore[no-untyped-call]
        return surf

    def render_screen(
        self,
        screen: UIScreenPrefab,
        ctx: UIContext,
        viewport: Optional[UIViewport] = None,
        db: Database = DB,
        resources: Resources = RESOURCES,
        use_cache: bool = True,
        show_placeholders: bool = False,
        slot_renderers: Optional[Dict[str, SlotRenderer]] = None,
        focused_nid: Optional[str] = None,
        live_widgets: Optional[Dict[str, Any]] = None,
    ) -> RenderResult:
        """Apply resolution overrides, expand repeaters, lay out, and render ``screen``."""
        self._check_generation()
        vp = viewport if viewport is not None else get_runtime_viewport(ctx.game)
        applied_count = len(matching_overrides(screen, vp)) if screen.resolution_overrides else 0
        eff_screen = apply_resolution_overrides(screen, vp) if applied_count > 0 else screen
        errors: Dict[str, str] = {}

        # Phase 1: evaluate visibility, dynamic bindings, and repeater expansions.
        vis_map: Dict[int, bool] = {}
        elem_ctx_map: Dict[int, UIContext] = {}
        expanded_children: Dict[int, List[UIElementPrefab]] = {}
        template_nid_map: Dict[str, str] = {}
        eval_text_map: Dict[int, str] = {}
        eval_color_map: Dict[int, Optional[str]] = {}
        eval_help_map: Dict[int, str] = {}
        eval_bar_map: Dict[int, Tuple[float, float]] = {}
        eval_expr_map: Dict[int, Any] = {}
        eval_disabled_map: Dict[int, bool] = {}
        eval_options_map: Dict[int, List[Tuple[Any, str]]] = {}
        eval_preview_map: Dict[int, Tuple[Any, Any]] = {}
        slot_keys = tuple(sorted(slot_renderers.keys())) if slot_renderers else ()
        live_keys = tuple(sorted(live_widgets.keys())) if live_widgets else ()
        sig_parts: List[Any] = [engine.display_generation, vp, show_placeholders, applied_count, slot_keys, focused_nid, live_keys]

        def evaluate_elem(elem: UIElementPrefab, elem_ctx: UIContext) -> None:
            eid = id(elem)
            elem_ctx_map[eid] = elem_ctx
            if not elem.visible:
                vis_map[eid] = False
                return
            cond_ok, cond_err = elem_ctx.eval_condition(elem.condition)
            if cond_err and elem.nid:
                errors[elem.nid] = f'condition: {cond_err}'
            vis_map[eid] = cond_ok
            sig_parts.append((elem.nid, cond_ok))
            if not cond_ok:
                return

            if elem.help_text:
                h_text, h_err = elem_ctx.eval_text(elem.help_text)
                if h_err and elem.nid and elem.nid not in errors:
                    errors[elem.nid] = f'help_text: {h_err}'
                eval_help_map[eid] = h_text
                sig_parts.append(h_text)

            if isinstance(elem, TextElement):
                rendered_str, err = elem_ctx.eval_text(elem.text)
                if err and elem.nid:
                    errors[elem.nid] = f'text: {err}'
                eval_text_map[eid] = rendered_str
                resolved_color: Optional[str] = None
                if elem.color_expr:
                    c_val, c_err = elem_ctx.eval_expr(elem.color_expr, default=None)
                    if c_err and elem.nid and elem.nid not in errors:
                        errors[elem.nid] = f'color_expr: {c_err}'
                    elif isinstance(c_val, str) and c_val:
                        resolved_color = c_val
                eval_color_map[eid] = resolved_color
                sig_parts.append((rendered_str, elem.font, resolved_color or elem.color))
            elif isinstance(elem, BarElement):
                raw_val, err_v = elem_ctx.eval_expr(elem.value_expr, default=0.0)
                raw_max, err_m = elem_ctx.eval_expr(elem.max_expr, default=1.0)
                if (err_v or err_m) and elem.nid:
                    errors[elem.nid] = err_v or err_m or ''
                try:
                    fval = float(raw_val) if raw_val is not None else 0.0
                except (TypeError, ValueError):
                    fval = 0.0
                try:
                    fmax = float(raw_max) if raw_max is not None else 1.0
                except (TypeError, ValueError):
                    fmax = 1.0
                eval_bar_map[eid] = (fval, fmax)
                sig_parts.append((fval, fmax))
            elif isinstance(elem, IconElement) and elem.icon_source == 'expr':
                val, err = elem_ctx.eval_expr(elem.expr, default=None)
                if err and elem.nid:
                    errors[elem.nid] = f'expr: {err}'
                eval_expr_map[eid] = val
                sig_parts.append(_hashable_value(val))
            elif isinstance(elem, PortraitElement):
                target: Any = None
                if elem.portrait_source == 'context_unit':
                    target = elem_ctx.unit
                elif elem.portrait_source == 'unit':
                    target = db.units.get(elem.source_nid) if elem.source_nid else None
                elif elem.portrait_source == 'faction':
                    target = db.factions.get(elem.source_nid) if elem.source_nid else None
                elif elem.portrait_source == 'expr':
                    target, err = elem_ctx.eval_expr(elem.expr, default=None)
                    if err and elem.nid:
                        errors[elem.nid] = f'expr: {err}'
                eval_expr_map[eid] = target
                sig_parts.append(_hashable_value(target))
            elif isinstance(elem, ButtonElement):
                lbl_str, lbl_err = elem_ctx.eval_text(elem.label)
                if lbl_err and elem.nid:
                    errors[elem.nid] = f'label: {lbl_err}'
                dis_val, dis_err = elem_ctx.eval_condition(elem.disabled_condition) if elem.disabled_condition else (False, None)
                if dis_err and elem.nid and elem.nid not in errors:
                    errors[elem.nid] = f'disabled_condition: {dis_err}'
                eval_text_map[eid] = lbl_str
                eval_disabled_map[eid] = bool(dis_val)
                sig_parts.append((lbl_str, bool(dis_val), elem.nid == focused_nid))
            elif isinstance(elem, MenuElement):
                title_str, t_err = elem_ctx.eval_text(elem.title) if elem.title else ('', None)
                if t_err and elem.nid:
                    errors[elem.nid] = f'title: {t_err}'
                raw_opts: Any = None
                if elem.items_expr:
                    raw_opts, o_err = elem_ctx.eval_expr(elem.items_expr, default=None)
                    if o_err and elem.nid and elem.nid not in errors:
                        errors[elem.nid] = f'items_expr: {o_err}'
                pairs = resolve_option_pairs(raw_opts, elem.options, elem_ctx)
                eval_text_map[eid] = title_str
                eval_options_map[eid] = pairs
                sig_parts.append((title_str, tuple(lbl for _, lbl in pairs), elem.menu_style))
            elif isinstance(elem, RadialMenuElement):
                center_str, c_err = elem_ctx.eval_text(elem.center_option)
                if c_err and elem.nid:
                    errors[elem.nid] = f'center_option: {c_err}'
                raw_ring: Any = None
                if elem.items_expr:
                    raw_ring, r_err = elem_ctx.eval_expr(elem.items_expr, default=None)
                    if r_err and elem.nid and elem.nid not in errors:
                        errors[elem.nid] = f'items_expr: {r_err}'
                pairs = resolve_option_pairs(raw_ring, elem.ring_options, elem_ctx)
                eval_text_map[eid] = center_str
                eval_options_map[eid] = pairs
                sig_parts.append((center_str, tuple(lbl for _, lbl in pairs), elem.radius_x, elem.radius_y))
            elif isinstance(elem, BattlePreviewElement):
                p_unit: Any = None
                p_klass: Any = None
                if elem.unit_expr:
                    p_unit, u_err = elem_ctx.eval_expr(elem.unit_expr, default=None)
                    if u_err and elem.nid:
                        errors[elem.nid] = f'unit_expr: {u_err}'
                if elem.class_expr:
                    p_klass, k_err = elem_ctx.eval_expr(elem.class_expr, default=None)
                    if k_err and elem.nid and elem.nid not in errors:
                        errors[elem.nid] = f'class_expr: {k_err}'
                eval_preview_map[eid] = (p_unit, p_klass)
                sig_parts.append((_hashable_value(p_unit), _hashable_value(p_klass)))

            if isinstance(elem, RepeaterElement):
                raw_items, r_err = elem_ctx.eval_expr(elem.items_expr, default=())
                if r_err and elem.nid:
                    errors[elem.nid] = f'items_expr: {r_err}'
                items_list: List[Any] = []
                if raw_items is not None and not isinstance(raw_items, (str, bytes)):
                    try:
                        items_list = list(cast(Iterable[Any], raw_items))
                    except TypeError:
                        if elem.nid and elem.nid not in errors:
                            errors[elem.nid] = 'items_expr did not return an iterable'
                if elem.max_items > 0:
                    items_list = items_list[:int(elem.max_items)]
                clones: List[UIElementPrefab] = []
                item_var = (elem.item_var or 'entry').strip() or 'entry'
                index_var = (elem.index_var or 'idx').strip() or 'idx'
                sig_parts.append(('rep', len(items_list)))
                for idx, entry in enumerate(items_list):
                    child_ctx = elem_ctx.child({item_var: entry, index_var: idx})
                    prefix = f'{elem.nid or "rep"}[{idx}]'
                    for tpl in elem.children:
                        clone = tpl.clone()
                        _prefix_clone_nids(clone, prefix, template_nid_map)
                        clones.append(clone)
                        evaluate_elem(clone, child_ctx)
                expanded_children[eid] = clones
                return

            for child in elem.children:
                evaluate_elem(child, elem_ctx)

        for elem in eff_screen.elements:
            evaluate_elem(elem, ctx)

        cache_key = screen.nid or str(id(screen))
        signature = tuple(sig_parts)
        if use_cache:
            cached = self._cache.get(cache_key)
            if cached is not None and cached[0] == signature:
                return cached[1]

        # Phase 2: resolve layout using measured intrinsic sizes and expanded repeaters.
        sprite_cache: Dict[int, Optional[engine.Surface]] = {}
        font_cache: Dict[int, Optional[Tuple[str, Optional[str]]]] = {}

        def get_sprite_for(elem: SpriteElement) -> Optional[engine.Surface]:
            eid = id(elem)
            if eid not in sprite_cache:
                sprite_cache[eid] = self._resolve_sprite_surface(elem, resources)
            return sprite_cache[eid]

        def get_font_for(elem: TextElement) -> Optional[Tuple[str, Optional[str]]]:
            eid = id(elem)
            if eid not in font_cache:
                font_cache[eid] = _resolve_font_key(elem, eval_color_map.get(eid))
            return font_cache[eid]

        def measure(elem: UIElementPrefab, max_width: Optional[int]) -> Tuple[int, int]:
            eid = id(elem)
            if isinstance(elem, TextElement):
                resolved = get_font_for(elem)
                if resolved is None:
                    return (max(1, elem.width), max(1, elem.line_spacing))
                font_key, _ = resolved
                lines = _split_and_wrap_lines(eval_text_map.get(eid, ''), font_key, elem.wrap, max_width)
                w = max((text_width(font_key, line) for line in lines), default=0)
                line_h = max(1, elem.line_spacing or FONT[font_key].height)
                h = max(FONT[font_key].height, line_h * max(1, len(lines)))
                return (max(1, w), max(1, h))
            if isinstance(elem, SpriteElement):
                surf = get_sprite_for(elem)
                return surf.get_size() if surf is not None else (elem.width, elem.height)
            if isinstance(elem, BarElement):
                bg = _get_sprite(elem.bg_sprite) if elem.bg_sprite else None
                return bg.get_size() if bg is not None else (elem.width, elem.height)
            if isinstance(elem, IconElement):
                if elem.icon_source in _ICON_CELL_SIZES:
                    return _ICON_CELL_SIZES[elem.icon_source]
                if elem.icon_source == 'faction':
                    return (32, 32)
                return (16, 16)
            if isinstance(elem, PortraitElement):
                if elem.display_mode in ('chibi', 'faction') or elem.portrait_source == 'faction':
                    return (32, 32)
                return (96, 80)
            if isinstance(elem, RepeaterElement):
                return (0, 0)
            return (elem.width, elem.height)

        def children_for(elem: UIElementPrefab) -> Sequence[UIElementPrefab]:
            if isinstance(elem, RepeaterElement):
                return expanded_children.get(id(elem), ())
            return elem.children

        layout = resolve_layout(
            eff_screen,
            vp,
            measure_fn=measure,
            visible_fn=lambda e: vis_map.get(id(e), False),
            children_fn=children_for,
        )

        # Phase 3: draw onto a surface matching the resolved screen size.
        _, _, sw, sh = layout.screen_rect
        canvas = engine.create_surface((max(1, sw), max(1, sh)), transparent=True)
        help_regions: List[HelpRegion] = []
        slot_rects: Dict[str, Rect] = {}

        def draw_node(node: ResolvedNode) -> None:
            elem = node.element
            eid = id(elem)
            x, y, w, h = node.rect
            h_text = eval_help_map.get(eid)
            if h_text and w > 0 and h > 0:
                help_regions.append(HelpRegion(elem.nid, node.rect, h_text))
            if isinstance(elem, SlotElement) and elem.slot_name:
                slot_rects[elem.slot_name] = node.rect
            if w > 0 and h > 0:
                self._draw_element(
                    canvas, elem, node.rect, elem_ctx_map.get(eid, ctx),
                    eval_text_map, eval_bar_map, eval_expr_map,
                    get_sprite_for, get_font_for, db, resources, errors,
                    show_placeholders, slot_renderers, expanded_children,
                    focused_nid, live_widgets, eval_disabled_map,
                    eval_options_map, eval_preview_map,
                )
            for child in node.children:
                draw_node(child)

        for node in layout.nodes:
            draw_node(node)

        result = RenderResult(
            surface=canvas,
            layout=layout,
            errors=errors,
            help_regions=help_regions,
            slot_rects=slot_rects,
            template_nid_map=template_nid_map,
            applied_override_count=applied_count,
        )
        if use_cache:
            if len(self._cache) >= _MAX_CACHE_ENTRIES and cache_key not in self._cache:
                self._cache.pop(next(iter(self._cache)))
            self._cache[cache_key] = (signature, result)
        return result

    def _draw_element(
        self,
        dest: engine.Surface,
        elem: UIElementPrefab,
        rect: Rect,
        elem_ctx: UIContext,
        eval_text_map: Dict[int, str],
        eval_bar_map: Dict[int, Tuple[float, float]],
        eval_expr_map: Dict[int, Any],
        get_sprite_for: Callable[[SpriteElement], Optional[engine.Surface]],
        get_font_for: Callable[[TextElement], Optional[Tuple[str, Optional[str]]]],
        db: Database,
        resources: Resources,
        errors: Dict[str, str],
        show_placeholders: bool,
        slot_renderers: Optional[Dict[str, SlotRenderer]],
        expanded_children: Dict[int, List[UIElementPrefab]],
        focused_nid: Optional[str] = None,
        live_widgets: Optional[Dict[str, Any]] = None,
        eval_disabled_map: Optional[Dict[int, bool]] = None,
        eval_options_map: Optional[Dict[int, List[Tuple[Any, str]]]] = None,
        eval_preview_map: Optional[Dict[int, Tuple[Any, Any]]] = None,
    ) -> None:
        eid = id(elem)
        x, y, w, h = rect

        if isinstance(elem, GroupElement):
            return

        if isinstance(elem, RepeaterElement):
            if show_placeholders and not expanded_children.get(eid):
                _draw_missing_placeholder(
                    dest, rect,
                    fill=(100, 120, 220, 40),
                    border=(140, 170, 255, 190),
                    label=f'[{elem.nid or "repeater"}: 0]',
                )
            return

        if isinstance(elem, SlotElement):
            renderer_fn = slot_renderers.get(elem.slot_name) if (slot_renderers and elem.slot_name) else None
            if renderer_fn is not None:
                try:
                    renderer_fn(dest, rect, elem, elem_ctx)
                except Exception as exc:
                    if elem.nid:
                        errors[elem.nid] = f'slot {elem.slot_name}: {exc}'
            elif show_placeholders:
                lbl = elem.placeholder_label or elem.slot_name or elem.nid or 'slot'
                _draw_missing_placeholder(
                    dest, rect,
                    fill=(30, 160, 160, 56),
                    border=(90, 230, 220, 210),
                    label=f'[{lbl}]',
                )
            return

        if isinstance(elem, PanelElement):
            panel_surf: Optional[engine.Surface] = None
            if elem.sprite:
                raw = _get_sprite(elem.sprite)
                if raw is None:
                    if show_placeholders:
                        _draw_missing_placeholder(dest, rect)
                    return
                if elem.scale_mode == 'slice9' and _is_slice9_sprite_name(elem.sprite):
                    try:
                        if elem.gems and elem.gems != 'none':
                            inner_w = max(16, ((max(16, w - 8)) // 8) * 8)
                            inner_h = max(16, ((max(16, h - 12)) // 8) * 8)
                            panel_surf = base_surf.create_ornate_base_surf(
                                inner_w, inner_h, elem.sprite,
                                gems=elem.gems, gem_type=elem.gem_type, translucency=0.0,
                            )
                        else:
                            bw = max(16, w)
                            bh = max(16, h)
                            panel_surf = base_surf.create_base_surf(bw, bh, elem.sprite)
                    except (AssertionError, ValueError) as exc:
                        if elem.nid:
                            errors[elem.nid] = f'panel: {exc}'
                        panel_surf = scale_surface(raw, w, h, 'stretch')
                else:
                    panel_surf = scale_surface(
                        raw, w, h, elem.scale_mode,
                        elem.slice_l, elem.slice_r, elem.slice_t, elem.slice_b,
                    )
            else:
                panel_surf = engine.create_surface((w, h), transparent=True)
                r, g, b, a = (elem.bg_color + [0, 0, 0, 255])[:4]
                panel_surf.fill((int(r), int(g), int(b), int(a)))

            if panel_surf is not None:
                if elem.shimmer:
                    shimmer_surf = _get_sprite(elem.shimmer)
                    if shimmer_surf is not None:
                        panel_surf = panel_surf.copy()
                        panel_surf.blit(
                            shimmer_surf,
                            (
                                max(0, panel_surf.get_width() - shimmer_surf.get_width() - 1),
                                max(0, panel_surf.get_height() - shimmer_surf.get_height() - 5),
                            ),
                        )
                panel_surf = _apply_opacity(panel_surf, elem.opacity)
                dest.blit(panel_surf, (x, y))
            return

        if isinstance(elem, SpriteElement):
            raw = get_sprite_for(elem)
            if raw is None:
                if show_placeholders:
                    _draw_missing_placeholder(dest, rect)
                return
            if elem.scale_mode == 'slice9' and elem.source == 'sprite' and elem.sprite and _is_slice9_sprite_name(elem.sprite):
                try:
                    surf = base_surf.create_base_surf(max(16, w), max(16, h), elem.sprite)
                except (AssertionError, ValueError):
                    surf = scale_surface(raw, w, h, 'stretch')
            else:
                surf = scale_surface(
                    raw, w, h, elem.scale_mode,
                    elem.slice_l, elem.slice_r, elem.slice_t, elem.slice_b,
                )
            surf = _apply_opacity(surf, elem.opacity)
            dest.blit(surf, (x, y))
            return

        if isinstance(elem, TextElement):
            resolved = get_font_for(elem)
            if resolved is None:
                if show_placeholders:
                    _draw_missing_placeholder(dest, rect)
                return
            font_key, color = resolved
            text_str = eval_text_map.get(eid, '')
            lines = _split_and_wrap_lines(text_str, font_key, elem.wrap, w)
            h_align = _HALIGN_MAP.get(elem.text_align, HAlignment.LEFT)
            if h_align is HAlignment.CENTER:
                anchor_x = x + w // 2
            elif h_align is HAlignment.RIGHT:
                anchor_x = x + w
            else:
                anchor_x = x
            line_h = max(1, elem.line_spacing or FONT[font_key].height)
            target_surf = dest if elem.opacity >= 0.999 else engine.create_surface(dest.get_size(), transparent=True)
            for idx, line in enumerate(lines):
                if line:
                    try:
                        render_text(target_surf, [font_key], [line], [color], (anchor_x, y + idx * line_h), h_align)
                    except Exception as exc:
                        if elem.nid:
                            errors[elem.nid] = f'render_text: {exc}'
            if target_surf is not dest:
                dest.blit(_apply_opacity(target_surf, elem.opacity), (0, 0))
            return

        if isinstance(elem, BarElement):
            cur_val, max_val = eval_bar_map.get(eid, (0.0, 1.0))
            ratio = utils.clamp(cur_val / max_val, 0.0, 1.0) if max_val > 0 else 0.0
            bar_surf = engine.create_surface((w, h), transparent=True)
            bg = _get_sprite(elem.bg_sprite) if elem.bg_sprite else None
            if bg is not None:
                bar_surf.blit(scale_surface(bg, w, h, 'none' if bg.get_size() == (w, h) else 'stretch'), (0, 0))
            elif not elem.bg_sprite:
                r, g, b, a = (elem.bg_color + [32, 32, 32, 255])[:4]
                bar_surf.fill((int(r), int(g), int(b), int(a)))
            elif show_placeholders:
                _draw_missing_placeholder(bar_surf, (0, 0, w, h))

            if ratio > 0:
                fill_sp = _get_sprite(elem.fill_sprite) if elem.fill_sprite else None
                ox, oy = int(elem.fill_offset_x), int(elem.fill_offset_y)
                if fill_sp is not None:
                    scaled_fill: engine.Surface = fill_sp
                    if bg is not None and bg.get_size() != (w, h):
                        target_fw = max(1, w - ox * 2)
                        target_fh = max(1, h - oy * 2)
                        scaled_fill = cast(engine.Surface, engine.transform_scale(fill_sp, (target_fw, target_fh)))  # type: ignore[no-untyped-call]
                    fw, fh = scaled_fill.get_size()
                    if elem.direction == 'btt':
                        ch = max(0, int(ratio * fh))
                        if ch > 0:
                            bar_surf.blit(engine.subsurface(scaled_fill, (0, fh - ch, fw, ch)), (ox, oy + fh - ch))
                    elif elem.direction == 'rtl':
                        cw = max(0, int(ratio * fw))
                        if cw > 0:
                            bar_surf.blit(engine.subsurface(scaled_fill, (fw - cw, 0, cw, fh)), (ox + fw - cw, oy))
                    else:
                        cw = max(0, int(ratio * fw))
                        if cw > 0:
                            bar_surf.blit(engine.subsurface(scaled_fill, (0, 0, cw, fh)), (ox, oy))
                elif not elem.fill_sprite:
                    fw = max(0, w - ox * 2)
                    fh = max(0, h - oy * 2)
                    fr, fg, fb, fa = (elem.fill_color + [80, 220, 100, 255])[:4]
                    if elem.direction == 'btt':
                        ch = int(ratio * fh)
                        if ch > 0 and fw > 0:
                            bar_surf.fill((int(fr), int(fg), int(fb), int(fa)), (ox, oy + fh - ch, fw, ch))
                    elif elem.direction == 'rtl':
                        cw = int(ratio * fw)
                        if cw > 0 and fh > 0:
                            bar_surf.fill((int(fr), int(fg), int(fb), int(fa)), (ox + fw - cw, oy, cw, fh))
                    else:
                        cw = int(ratio * fw)
                        if cw > 0 and fh > 0:
                            bar_surf.fill((int(fr), int(fg), int(fb), int(fa)), (ox, oy, cw, fh))
            dest.blit(_apply_opacity(bar_surf, elem.opacity), (x, y))
            return

        if isinstance(elem, IconElement):
            icon_surf = self._resolve_icon_surface(elem, eval_expr_map.get(eid), db, resources)
            if icon_surf is None:
                if show_placeholders and elem.icon_nid:
                    _draw_missing_placeholder(dest, rect)
                return
            if icon_surf.get_size() != (w, h) and elem.width_mode != 'auto' and elem.height_mode != 'auto':
                icon_surf = scale_surface(icon_surf, w, h, 'contain')
            dest.blit(_apply_opacity(icon_surf, elem.opacity), (x, y))
            return

        if isinstance(elem, PortraitElement):
            p_surf = self._resolve_portrait_surface(elem, eval_expr_map.get(eid), w, h, db, resources)
            if p_surf is None:
                if show_placeholders:
                    _draw_missing_placeholder(dest, rect)
                return
            dest.blit(_apply_opacity(p_surf, elem.opacity), (x, y))
            return

        if isinstance(elem, ButtonElement):
            is_focused = bool(elem.nid and elem.nid == focused_nid)
            is_disabled = bool(eval_disabled_map.get(eid, False)) if eval_disabled_map else False
            sp_nid = (elem.focus_sprite if (is_focused and elem.focus_sprite) else elem.bg_sprite)
            btn_surf: Optional[engine.Surface] = None
            if sp_nid:
                raw = _get_sprite(sp_nid)
                if raw is not None and _is_slice9_sprite_name(sp_nid):
                    try:
                        if elem.gems and elem.gems != 'none':
                            inner_w = max(16, (max(16, w - 8) // 8) * 8)
                            inner_h = max(16, (max(16, h - 12) // 8) * 8)
                            btn_surf = base_surf.create_ornate_base_surf(
                                inner_w, inner_h, sp_nid, gems=elem.gems, gem_type=elem.gem_type, translucency=0.0
                            )
                        else:
                            btn_surf = base_surf.create_base_surf(max(16, w), max(16, h), sp_nid)
                    except (AssertionError, ValueError):
                        btn_surf = scale_surface(raw, w, h, 'stretch')
                elif raw is not None:
                    btn_surf = scale_surface(raw, w, h, 'stretch')
            if btn_surf is None:
                btn_surf = engine.create_surface((w, h), transparent=True)
                btn_surf.fill((60, 75, 110, 220) if is_focused else (28, 34, 52, 200))
            btn_surf = _apply_opacity(btn_surf.copy(), elem.opacity)
            if is_focused and not is_disabled:
                bw, bh = btn_surf.get_size()
                hi = (255, 224, 96, 230)
                for px in range(bw):
                    btn_surf.set_at((px, 0), hi)
                    btn_surf.set_at((px, bh - 1), hi)
                for py in range(bh):
                    btn_surf.set_at((0, py), hi)
                    btn_surf.set_at((bw - 1, py), hi)
            label_str = eval_text_map.get(eid, elem.label)
            if label_str and FONT:
                req = elem.font or 'ui_choice'
                fk = req if req in FONT else ('text' if 'text' in FONT else next(iter(FONT)))
                col: Optional[str] = 'grey' if is_disabled else (elem.focus_color if is_focused else (elem.color or None))
                bw, bh = btn_surf.get_size()
                ty = max(0, (bh - FONT[fk].height) // 2)
                try:
                    render_text(btn_surf, [fk], [label_str], [col], (bw // 2, ty), HAlignment.CENTER)
                except Exception as exc:
                    if elem.nid:
                        errors[elem.nid] = f'button text: {exc}'
            dest.blit(btn_surf, (x, y))
            return

        if isinstance(elem, MenuElement):
            live = live_widgets.get(elem.nid) if (live_widgets and elem.nid) else None
            if live is not None:
                try:
                    if hasattr(live, 'topleft'):
                        live.topleft = (x, y)
                        if hasattr(live, 'width') and elem.row_width > 0:
                            live.width = int(elem.row_width)
                    elif hasattr(live, '_alignment'):
                        live._alignment = (x, y)
                    live.draw(dest)
                except Exception as exc:
                    if elem.nid:
                        errors[elem.nid] = f'menu draw: {exc}'
                return
            # Static / editor preview
            bg_nid = elem.bg_sprite or 'menu_bg_base'
            raw = _get_sprite(bg_nid) if bg_nid else None
            if raw is not None and _is_slice9_sprite_name(bg_nid):
                try:
                    menu_surf = base_surf.create_base_surf(max(16, w), max(16, h), bg_nid)
                except (AssertionError, ValueError):
                    menu_surf = scale_surface(raw, w, h, 'stretch')
            elif raw is not None:
                menu_surf = scale_surface(raw, w, h, 'stretch')
            else:
                menu_surf = engine.create_surface((w, h), transparent=True)
                menu_surf.fill((22, 28, 48, 220))
            menu_surf = menu_surf.copy()
            pairs = eval_options_map.get(eid, []) if eval_options_map else []
            title_str = eval_text_map.get(eid, '')
            fk = 'ui_choice' if 'ui_choice' in FONT else ('text' if 'text' in FONT else (next(iter(FONT)) if FONT else ''))
            if fk:
                top_y = 6
                if title_str:
                    render_text(menu_surf, [fk], [title_str], ['yellow'], (menu_surf.get_width() // 2, top_y), HAlignment.CENTER)
                    top_y += max(14, FONT[fk].height + 2)
                is_visual = elem.menu_style == 'visual_choice' and elem.decoration_mode != 'none'
                row_h = 20 if is_visual else max(14, FONT[fk].height)
                cols = max(1, int(elem.columns)) if elem.menu_style == 'grid_choice' else (
                    max(1, len(pairs)) if elem.orientation == 'horizontal' and elem.menu_style != 'choice' else 1
                )
                max_rows = max(1, int(elem.rows))
                col_w = max(24, (menu_surf.get_width() - 12) // cols)
                for idx, (_, lbl) in enumerate(pairs[:cols * max_rows]):
                    c = idx % cols
                    r = idx // cols
                    ox = 6 + c * col_w
                    oy = top_y + r * row_h
                    if oy + 8 > menu_surf.get_height():
                        break
                    if is_visual:
                        _draw_missing_placeholder(
                            menu_surf, (ox, oy + 1, 16, 16),
                            fill=(80, 120, 190, 90), border=(150, 190, 255, 200),
                        )
                        ox += 20
                    col = 'yellow' if idx == 0 else None
                    ty = oy + (row_h - FONT[fk].height) // 2
                    render_text(menu_surf, [fk], [lbl], [col], (ox, ty), HAlignment.LEFT)
            dest.blit(_apply_opacity(menu_surf, elem.opacity), (x, y))
            return

        if isinstance(elem, RadialMenuElement):
            cx = x + w // 2
            cy = y + h // 2
            rx = max(8, int(elem.radius_x))
            ry = max(8, int(elem.radius_y))
            live = live_widgets.get(elem.nid) if (live_widgets and elem.nid) else None
            if live is not None:
                try:
                    live.center_pos = (cx, cy)
                    live.radius = (rx, ry)
                    live._calculate_geometry()
                    live.draw(dest)
                except Exception as exc:
                    if elem.nid:
                        errors[elem.nid] = f'radial_menu draw: {exc}'
                return
            if not FONT:
                if show_placeholders:
                    _draw_missing_placeholder(dest, rect, label='[RadialMenu]')
                return
            try:
                from app.engine.menus import RadialMenu
                center_str = eval_text_map.get(eid, elem.center_option) or 'Center'
                pairs = eval_options_map.get(eid, []) if eval_options_map else []
                ring_labels = [lbl for _, lbl in pairs]
                preview_rm = RadialMenu(center_str, ring_labels, center_pos=(cx, cy), radius=(rx, ry))
                preview_rm.draw(dest)  # type: ignore[no-untyped-call]
            except Exception as exc:
                if elem.nid:
                    errors[elem.nid] = f'radial_menu preview: {exc}'
            return

        if isinstance(elem, BattlePreviewElement):
            live = live_widgets.get(elem.nid) if (live_widgets and elem.nid) else None
            if live is not None:
                try:
                    live.draw(dest, (x + int(elem.offset_x), y + int(elem.offset_y)))
                except Exception as exc:
                    if elem.nid:
                        errors[elem.nid] = f'battle_preview draw: {exc}'
                return
            if show_placeholders:
                _, p_klass = eval_preview_map.get(eid, (None, None)) if eval_preview_map else (None, None)
                if isinstance(p_klass, str):
                    k_obj = db.classes.get(p_klass)
                    k_label = k_obj.name if k_obj else p_klass
                else:
                    k_label = getattr(p_klass, 'name', '') if p_klass is not None else ''
                lbl = f'Preview: {k_label}' if k_label else 'Battle Preview'
                _draw_missing_placeholder(
                    dest, rect,
                    fill=(70, 58, 110, 72),
                    border=(210, 180, 110, 210),
                    label=f'[{lbl}]',
                )
            return

    def render_target(
        self,
        target: str,
        ctx: UIContext,
        viewport: Optional[UIViewport] = None,
        db: Database = DB,
        resources: Resources = RESOURCES,
        use_cache: bool = True,
        slot_renderers: Optional[Dict[str, SlotRenderer]] = None,
        focused_nid: Optional[str] = None,
        live_widgets: Optional[Dict[str, Any]] = None,
    ) -> Optional[RenderResult]:
        """Render the first enabled screen targeting ``target`` whose condition passes."""
        screens = db.ui_screens.find_by_target(target)
        for screen in screens:
            cond_ok, err = ctx.eval_condition(screen.condition)
            if err:
                _LOGGER.warning("UI screen '%s' condition error: %s", screen.nid, err)
                continue
            if cond_ok:
                return self.render_screen(
                    screen, ctx, viewport=viewport, db=db, resources=resources,
                    use_cache=use_cache, slot_renderers=slot_renderers,
                    focused_nid=focused_nid, live_widgets=live_widgets,
                )
        return None


DEFAULT_RENDERER = UIRenderer()
