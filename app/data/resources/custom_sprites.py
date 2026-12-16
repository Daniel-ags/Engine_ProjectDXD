from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path
from typing import Any, List, Optional, override

from app import sprites
from app.data.resources.base_catalog import ManifestCatalog
from app.data.resources.resource_prefab import WithResources
from app.utilities.data import Prefab


class CustomSprite(WithResources, Prefab):
    """A project-local PNG inside ``resources/custom_sprites/`` tracked by STAGING and HISTORY."""

    def __init__(self, nid: str, full_path: Optional[str] = None) -> None:
        self.nid = nid
        self.full_path = full_path
        self.image: Any = None
        self.pixmap: Any = None

    @override
    def set_full_path(self, full_path: str) -> None:
        self.full_path = full_path
        self.image = None
        self.pixmap = None

    @override
    def used_resources(self) -> List[Optional[Path]]:
        return [Path(self.full_path)] if self.full_path else []

    def save(self) -> str:
        return self.nid

    @classmethod
    def restore(cls, nid: Any) -> CustomSprite:
        return cls(str(nid))


class CustomSpriteCatalog(ManifestCatalog[CustomSprite]):
    """Manifest-free catalog over top-level PNGs in ``resources/custom_sprites/``.

    Leaves nested subdirectories (such as ``platforms/``) untouched for full compatibility
    with existing projects that have no ``custom_sprites.json``.
    """

    manifest = 'custom_sprites.json'  # type: ignore[assignment]
    title = 'custom sprites'
    datatype = CustomSprite  # type: ignore[misc]

    def load(self, loc: str, resource_dict: Any = None) -> None:
        self.clear()  # type: ignore[no-untyped-call]
        if not loc or not os.path.isdir(loc):
            return
        for name in sorted(os.listdir(loc)):
            if not name.lower().endswith('.png'):
                continue
            full_path = os.path.join(loc, name)
            if os.path.isfile(full_path):
                stem = name[:-4]
                if stem not in self:
                    self.append(CustomSprite(stem, full_path))

    def apply_to_sprites(self, platforms_dir: Optional[str] = None) -> None:
        """Rebuild global ``sprites.SPRITES`` overlay from this catalog (including staged PNGs)."""
        sprites.reset()  # type: ignore[no-untyped-call]
        for cs in self:
            if cs.full_path and os.path.isfile(cs.full_path):
                sprites.SPRITES[cs.nid] = sprites.BasicSprite(cs.full_path)
        if platforms_dir and os.path.isdir(platforms_dir):
            sprites.load_sprites(platforms_dir)  # type: ignore[no-untyped-call]

    def save_resources(self, loc: str, repoint: bool = True, source_platforms_dir: Optional[str] = None) -> None:
        os.makedirs(loc, exist_ok=True)
        super().save_resources(loc, repoint=repoint)  # type: ignore[no-untyped-call]
        valid_names = {f'{cs.nid}.png' for cs in self}
        for name in list(os.listdir(loc)):
            if not name.lower().endswith('.png'):
                continue
            full = os.path.join(loc, name)
            if os.path.isfile(full) and name not in valid_names:
                try:
                    os.remove(full)
                except OSError as exc:
                    logging.warning("Could not remove obsolete custom sprite %s: %s", full, exc)
        if source_platforms_dir and os.path.isdir(source_platforms_dir):
            dst_plat = os.path.join(loc, 'platforms')
            if os.path.abspath(source_platforms_dir) != os.path.abspath(dst_plat) and not os.path.exists(dst_plat):
                shutil.copytree(source_platforms_dir, dst_plat)

    def get_unused_files(self, loc: str) -> List[str]:
        if not os.path.isdir(loc):
            return []
        valid_names = {f'{cs.nid}.png' for cs in self}
        unused: List[str] = []
        for name in os.listdir(loc):
            if not name.lower().endswith('.png'):
                continue
            full = os.path.normpath(os.path.join(loc, name))
            if os.path.isfile(full) and name not in valid_names:
                unused.append(full)
        return unused
