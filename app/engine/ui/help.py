from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Optional, Sequence, Tuple

from app.engine.ui.viewport import Rect


@dataclass(frozen=True)
class HelpRegion:
    """Evaluated tooltip/help bounding box generated from a UIElementPrefab's ``help_text``."""
    nid: str
    rect: Rect
    text: str


def register_with_info_graph(
    info_graph: Any,
    regions: Sequence[HelpRegion],
    state: str,
    offset: Tuple[int, int] = (0, 0),
    first_nid: Optional[str] = None,
) -> int:
    """Register evaluated UI help regions on an ``InfoGraph`` instance."""
    ox, oy = int(offset[0]), int(offset[1])
    count = 0
    for idx, region in enumerate(regions):
        if not region.text:
            continue
        rx, ry, rw, rh = region.rect
        if rw <= 0 or rh <= 0:
            continue
        is_first = (region.nid == first_nid) if first_nid is not None else (idx == 0)
        info_graph.register((rx + ox, ry + oy, rw, rh), region.text, state, first=is_first)
        count += 1
    return count


def build_help_inspector(
    regions: Sequence[HelpRegion],
    offset: Tuple[int, int] = (0, 0),
    start_idx: int = 0,
    orientation: str = 'horizontal',
    play_sfx: bool = True,
) -> Any:
    """Construct DXD's ``HelpInspector`` directly from evaluated UI help regions."""
    from app.engine.help_menu import HelpInspector

    ox, oy = int(offset[0]), int(offset[1])
    targets: List[Tuple[int, int, str]] = [
        (r.rect[0] + ox, r.rect[1] + oy, r.text)
        for r in regions
        if r.text and r.rect[2] > 0 and r.rect[3] > 0
    ]
    return HelpInspector(targets, start_idx=start_idx, orientation=orientation, play_sfx=play_sfx)
