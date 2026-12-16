from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, Tuple

from app import constants

Rect = Tuple[int, int, int, int]  # (x, y, width, height)
BASE_DESIGN_WIDTH = 240
BASE_DESIGN_HEIGHT = 160


@dataclass(frozen=True)
class UIViewport:
    """Active resolution rectangles used to anchor and size UI screens.

    - ``screen_rect``: Full logical screen ``(0, 0, WINWIDTH, WINHEIGHT)``.
    - ``map_rect``: Visible tilemap region when a map is smaller than the screen
      (centered with letterboxing/pillarboxing, as in ``screen-resolution``).
    - ``safe_rect``: Horizontally inset area for widescreen layouts, matching
      ``_edge_margin = max(0, (WINWIDTH - 240) // 4)`` in ``screen_positions``.
    """
    screen_rect: Rect
    map_rect: Rect
    safe_rect: Rect

    @property
    def size(self) -> Tuple[int, int]:
        return (self.screen_rect[2], self.screen_rect[3])

    def bounds_for(self, bounds_mode: str) -> Rect:
        if bounds_mode == 'map_viewport':
            return self.map_rect
        if bounds_mode == 'safe_area':
            return self.safe_rect
        return self.screen_rect


def make_viewport(
    width: int,
    height: int,
    map_rect: Optional[Rect] = None,
    safe_rect: Optional[Rect] = None,
) -> UIViewport:
    w = max(1, int(width))
    h = max(1, int(height))
    screen = (0, 0, w, h)
    if map_rect is None:
        resolved_map = screen
    else:
        mx, my, mw, mh = map_rect
        left = max(0, min(w, int(mx)))
        top = max(0, min(h, int(my)))
        right = max(left + 1, min(w, int(mx) + int(mw))) if left < w else w
        bottom = max(top + 1, min(h, int(my) + int(mh))) if top < h else h
        resolved_map = (left, top, max(1, right - left), max(1, bottom - top))
    if safe_rect is None:
        edge_margin = max(0, (w - BASE_DESIGN_WIDTH) // 4)
        resolved_safe = (edge_margin, 0, max(1, w - 2 * edge_margin), h)
    else:
        sx, sy, sw, sh = safe_rect
        resolved_safe = (int(sx), int(sy), max(1, int(sw)), max(1, int(sh)))
    return UIViewport(screen_rect=screen, map_rect=resolved_map, safe_rect=resolved_safe)


def make_centered_map_viewport(
    screen_width: int,
    screen_height: int,
    map_tiles_w: int,
    map_tiles_h: int,
    tile_w: Optional[int] = None,
    tile_h: Optional[int] = None,
) -> UIViewport:
    """Build a viewport simulating a tilemap centered inside a larger logical screen."""
    tw = tile_w if tile_w is not None else constants.TILEWIDTH
    th = tile_h if tile_h is not None else constants.TILEHEIGHT
    map_w = max(1, int(map_tiles_w) * tw)
    map_h = max(1, int(map_tiles_h) * th)
    sw = max(1, int(screen_width))
    sh = max(1, int(screen_height))
    left = max(0, (sw - map_w) // 2)
    top = max(0, (sh - map_h) // 2)
    return make_viewport(sw, sh, map_rect=(left, top, min(sw, map_w), min(sh, map_h)))


def get_runtime_viewport(game_obj: Any = None) -> UIViewport:
    """Read the current logical screen size and active map bounds from the engine."""
    w = constants.WINWIDTH
    h = constants.WINHEIGHT
    tilemap = getattr(game_obj, 'tilemap', None) if game_obj is not None else None
    camera = getattr(game_obj, 'camera', None) if game_obj is not None else None
    if tilemap is not None and camera is not None:
        tw = constants.TILEWIDTH
        th = constants.TILEHEIGHT
        cam_x = camera.get_x()
        cam_y = camera.get_y()
        map_left = max(0, int(round(-cam_x * tw)))
        map_top = max(0, int(round(-cam_y * th)))
        map_right = min(w, int(round((tilemap.width - cam_x) * tw)))
        map_bottom = min(h, int(round((tilemap.height - cam_y) * th)))
        if map_right > map_left and map_bottom > map_top:
            return make_viewport(w, h, map_rect=(map_left, map_top, map_right - map_left, map_bottom - map_top))
    return make_viewport(w, h)
