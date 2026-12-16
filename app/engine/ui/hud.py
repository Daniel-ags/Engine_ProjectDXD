from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from app.data.database.database import DB
from app.engine import engine
from app.engine.ui.context import UIContext
from app.engine.ui.renderer import DEFAULT_RENDERER
from app.engine.ui.viewport import get_runtime_viewport
from app.utilities.typing import NID

_LOGGER = logging.getLogger(__name__)

_HUD_HIDDEN_STATES = frozenset({
    'title_start',
    'title_main',
    'title_load',
    'title_restart',
    'title_mode',
    'title_new',
    'title_new_child',
    'title_extras',
    'title_all_saves',
    'title_wait',
    'game_over',
})

HUDRecord = Dict[str, Any]


def _sanitize_local_args(local_args: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Keep only pickle-safe primitive values so persistent HUDs serialize cleanly in saves."""
    if not local_args:
        return {}
    out: Dict[str, Any] = {}
    for key, val in local_args.items():
        if isinstance(val, (type(None), bool, int, float, str)):
            out[str(key)] = val
        elif isinstance(val, (list, tuple)) and all(isinstance(v, (type(None), bool, int, float, str)) for v in val):
            out[str(key)] = list(val)
    return out


def add_persistent_hud(
    game_obj: Any,
    screen_nid: NID,
    instance_nid: Optional[NID] = None,
    position: Optional[Tuple[int, int]] = None,
    z_level: int = 0,
    foreground: bool = False,
    unit_nid: Optional[NID] = None,
    local_args: Optional[Dict[str, Any]] = None,
) -> HUDRecord:
    """Register or replace a persistent UI HUD entry stored on ``game_obj.active_ui_huds``."""
    huds: List[HUDRecord] = getattr(game_obj, 'active_ui_huds', [])
    if not hasattr(game_obj, 'active_ui_huds'):
        game_obj.active_ui_huds = huds
    nid = str(instance_nid or screen_nid)
    pos_val = (int(position[0]), int(position[1])) if position is not None else None
    record: HUDRecord = {
        'nid': nid,
        'screen_nid': str(screen_nid),
        'position': pos_val,
        'z_level': int(z_level),
        'foreground': bool(foreground),
        'unit_nid': str(unit_nid) if unit_nid else None,
        'local_args': _sanitize_local_args(local_args),
    }
    huds[:] = [entry for entry in huds if entry.get('nid') != nid]
    huds.append(record)
    huds.sort(key=lambda entry: (bool(entry.get('foreground', False)), int(entry.get('z_level', 0))))
    return record


def remove_persistent_hud(game_obj: Any, instance_nid: NID) -> bool:
    """Remove a persistent UI HUD by instance nid. Returns True if an entry was removed."""
    huds: List[HUDRecord] = getattr(game_obj, 'active_ui_huds', [])
    before = len(huds)
    huds[:] = [entry for entry in huds if entry.get('nid') != instance_nid]
    return len(huds) != before


def clear_persistent_huds(game_obj: Any) -> None:
    huds: Optional[List[HUDRecord]] = getattr(game_obj, 'active_ui_huds', None)
    if huds is not None:
        huds.clear()


def draw_persistent_huds(surf: engine.Surface, game_obj: Any) -> engine.Surface:
    """Draw all active persistent UI HUDs whose screen conditions pass."""
    huds: List[HUDRecord] = getattr(game_obj, 'active_ui_huds', None) or []
    if not huds or not DB.ui_screens:
        return surf
    state_machine = getattr(game_obj, 'state', None)
    curr_state = state_machine.current() if state_machine is not None and hasattr(state_machine, 'current') else None
    if curr_state in _HUD_HIDDEN_STATES:
        return surf

    viewport = get_runtime_viewport(game_obj)
    for entry in huds:
        screen_nid = entry.get('screen_nid')
        if not screen_nid:
            continue
        screen = DB.ui_screens.get(screen_nid)
        if screen is None:
            continue
        unit_nid = entry.get('unit_nid')
        unit = game_obj.get_unit(unit_nid) if (unit_nid and hasattr(game_obj, 'get_unit')) else None
        ctx = UIContext(
            game=game_obj,
            unit=unit,
            local_args=dict(entry.get('local_args') or {}),
        )
        ok, err = ctx.eval_condition(screen.condition)
        if err:
            _LOGGER.warning("Persistent HUD '%s' condition error: %s", screen.nid, err)
            continue
        if not ok:
            continue
        rendered = DEFAULT_RENDERER.render_screen(screen, ctx, viewport=viewport, use_cache=True)
        pos = entry.get('position')
        if pos is not None:
            dest_pos = (int(pos[0]), int(pos[1]))
        else:
            sx, sy, _, _ = rendered.layout.screen_rect
            dest_pos = (sx, sy)
        surf.blit(rendered.surface, dest_pos)
    return surf
