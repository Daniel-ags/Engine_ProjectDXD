from __future__ import annotations

from typing import List

from app.data.database.ui_screens import (
    OVERRIDEABLE_PROPS,
    UIResolutionOverride,
    UIScreenPrefab,
    coerce_override_value,
)
from app.engine.ui.viewport import UIViewport


def matching_overrides(screen: UIScreenPrefab, viewport: UIViewport) -> List[UIResolutionOverride]:
    """Return all breakpoint overrides on ``screen`` that match ``viewport.size``."""
    if not screen.resolution_overrides:
        return []
    width, height = viewport.size
    return [ov for ov in screen.resolution_overrides if ov.matches(width, height)]


def apply_resolution_overrides(screen: UIScreenPrefab, viewport: UIViewport) -> UIScreenPrefab:
    """Return a screen with matching resolution overrides applied, without mutating ``screen``.

    Returns ``screen`` itself (zero allocation) when no overrides match.
    """
    matched = matching_overrides(screen, viewport)
    if not matched:
        return screen

    cloned = screen.clone()
    for ov in matched:
        if not ov.overrides:
            continue
        target = cloned if not ov.target_nid else cloned.find_element(ov.target_nid)
        if target is None:
            continue
        for prop, raw_val in ov.overrides.items():
            if prop not in OVERRIDEABLE_PROPS or not hasattr(target, prop):
                continue
            try:
                setattr(target, prop, coerce_override_value(prop, raw_val))
            except (TypeError, ValueError):
                continue
    return cloned
