from __future__ import annotations

import logging
import os
from typing import Any, List, Optional

import pygame

from app import sprites
from app.data.database.database import DB, Database
from app.data.resources.custom_sprites import CustomSprite
from app.data.resources.fonts import (
    DEFAULT_FONT_ASSIGNMENTS,
    get_default_font_for_role,
)
from app.data.resources.resources import RESOURCES, Resources
from app.editor.edit_history import HISTORY
from app.editor.file_manager.staging import STAGING
from app.engine import engine, fonts
from app.engine.ui.context import (
    UIContext,
    build_attack_info_context,
    build_base_main_context,
    build_base_skills_context,
    build_chapter_title_context,
    build_game_over_context,
    build_info_menu_context,
    build_item_desc_context,
    build_level_up_context,
    build_obj_info_context,
    build_objective_menu_context,
    build_prep_context,
    build_promotion_context,
    build_skill_swap_context,
    build_spell_info_context,
    build_tile_info_context,
    build_title_context,
    build_trade_context,
    build_unit_info_context,
    build_victory_context,
    get_stat_label_color,
)
from app.engine.ui.renderer import DEFAULT_RENDERER

_loaded_project_dir: Optional[str] = None
_loaded_display_gen: int = -1
_fonts_dirty: bool = True


def mark_fonts_dirty() -> None:
    global _fonts_dirty
    _fonts_dirty = True


def custom_sprites_dir(resources: Resources = RESOURCES) -> Optional[str]:
    if not resources.main_folder:
        return None
    return os.path.join(resources.main_folder, 'custom_sprites')


def ensure_preview_assets(resources: Resources = RESOURCES, force_reload: bool = False) -> None:
    """Ensure pygame sprites and DXD fonts/palettes are loaded without creating a display."""
    global _loaded_project_dir, _loaded_display_gen, _fonts_dirty
    from app.engine import sprites as engine_sprites

    if not pygame.font.get_init():
        pygame.font.init()

    proj_dir = resources.main_folder
    display_gen = engine.display_generation
    needs_sprites = force_reload or _loaded_project_dir != proj_dir or _loaded_display_gen != display_gen
    needs_fonts = needs_sprites or _fonts_dirty or not fonts.FONT

    if needs_sprites:
        if force_reload:
            custom_dir = custom_sprites_dir(resources)
            plat_dir = os.path.join(custom_dir, 'platforms') if custom_dir else None
            resources.custom_sprites.apply_to_sprites(plat_dir)
        engine_sprites.load_images()
        DEFAULT_RENDERER.clear_cache()

    if needs_fonts and resources.fonts:
        try:
            fonts.load_fonts(headless=not engine.has_display())
        except Exception as exc:
            logging.warning("UI Editor could not load preview fonts: %s", exc)
        _fonts_dirty = False
        DEFAULT_RENDERER.clear_cache()

    _loaded_project_dir = proj_dir
    _loaded_display_gen = display_gen


def reload_sprites(resources: Resources = RESOURCES) -> None:
    ensure_preview_assets(resources, force_reload=True)


def ensure_staging(resources: Resources = RESOURCES) -> None:
    if not STAGING.project_name:
        proj_path = os.path.dirname(resources.main_folder) if resources.main_folder else 'untitled'
        STAGING.start(proj_path)


def sync_custom_sprites(resources: Resources = RESOURCES) -> None:
    """Apply ``resources.custom_sprites`` (including staged PNGs) to ``sprites.SPRITES`` and reload surfaces."""
    from app.engine import sprites as engine_sprites
    custom_dir = custom_sprites_dir(resources)
    plat_dir = os.path.join(custom_dir, 'platforms') if custom_dir else None
    resources.custom_sprites.apply_to_sprites(plat_dir)
    engine_sprites.load_images()
    DEFAULT_RENDERER.clear_cache()


def list_available_sprites(resources: Resources = RESOURCES) -> List[str]:
    names = set(sprites.sprite_files('sprites/').keys())
    names.update(resources.custom_sprites.keys())
    names.discard('bg_black')
    return sorted(names)


def list_custom_sprite_names(resources: Resources = RESOURCES) -> set[str]:
    return set(resources.custom_sprites.keys())


def sprite_file_path(nid: str, resources: Resources = RESOURCES) -> Optional[str]:
    cs = resources.custom_sprites.get(nid)
    if cs is not None and cs.full_path:
        return cs.full_path
    if nid in sprites.SPRITES:
        return dict.__getitem__(sprites.SPRITES, nid).full_path
    return sprites.sprite_files('sprites/').get(nid)


def import_custom_sprite(source_path: str, resources: Resources = RESOURCES) -> Optional[str]:
    """Stage a PNG into ``STAGING`` and register it in ``resources.custom_sprites`` with HISTORY."""
    if not source_path or not os.path.isfile(source_path):
        return None
    ensure_staging(resources)
    stem = os.path.splitext(os.path.basename(source_path))[0]
    staged = STAGING.stage_file(source_path)
    existing = resources.custom_sprites.get(stem)
    old_path = existing.full_path if existing is not None else None
    with HISTORY.change_set(f'Import UI sprite {stem}'):
        if existing is not None:
            existing.set_full_path(staged)
        else:
            resources.custom_sprites.append(CustomSprite(stem, staged))
    if old_path and os.path.isfile(old_path) and not STAGING.is_staged(old_path):
        HISTORY.keep_files([old_path])
    sync_custom_sprites(resources)
    return stem


def list_semantic_font_roles(resources: Resources = RESOURCES) -> List[str]:
    roles = set(DEFAULT_FONT_ASSIGNMENTS.keys())
    if getattr(resources.fonts, 'ui_assignments', None):
        roles.update(resources.fonts.ui_assignments.keys())
    return sorted(roles)


def list_colors_for_font(font_mode: str, font_key: Optional[str], resources: Resources = RESOURCES) -> List[str]:
    target_nid = font_key or 'text'
    if font_mode == 'role':
        assignments = getattr(resources.fonts, 'ui_assignments', None) or {}
        assigned = assignments.get(target_nid)
        if isinstance(assigned, dict):
            target_nid = assigned.get('font') or get_default_font_for_role(target_nid)
        elif isinstance(assigned, (list, tuple)) and assigned:
            target_nid = assigned[0]
        elif isinstance(assigned, str):
            target_nid = assigned
        else:
            target_nid = get_default_font_for_role(target_nid)

    colors: set[str] = set()
    prefab = resources.fonts.get(target_nid) if resources.fonts else None
    if prefab and getattr(prefab, 'palettes', None):
        colors.update(prefab.palettes.keys())
    if hasattr(resources.fonts, 'global_palettes'):
        try:
            colors.update(resources.fonts.global_palettes().keys())
        except Exception:
            pass
    return [''] + sorted(colors)


class _SampleUnitProxy:
    """Read-only wrapper over a UnitPrefab exposing runtime UnitObject getters without mutating it."""

    def __init__(self, prefab: Any, db: Database, hp_ratio: float = 1.0) -> None:
        self._prefab = prefab
        self._db = db
        self.nid = prefab.nid
        self.name = prefab.name
        self.desc = getattr(prefab, 'desc', '') or ''
        self.klass = prefab.klass
        self.level = getattr(prefab, 'level', 1)
        self.exp = 45
        self.portrait_nid = getattr(prefab, 'portrait_nid', None)
        self.affinity = getattr(prefab, 'affinity', None)
        self.faction = getattr(prefab, 'faction', None) or (db.factions[0].nid if db.factions else None)
        self.team = 'player'
        self.tags = list(getattr(prefab, 'tags', []) or [])
        self.stats = {k: int(v) for k, v in (getattr(prefab, 'bases', None) or {}).items()}
        self.growths = {k: int(v) for k, v in (getattr(prefab, 'growths', None) or {}).items()}
        self.notes = list(getattr(prefab, 'notes', None) or [])
        self.wexp: dict[str, int] = {}
        wexp_gain = getattr(prefab, 'wexp_gain', None)
        if isinstance(wexp_gain, dict):
            for w_nid, gain_obj in wexp_gain.items():
                val = getattr(gain_obj, 'wexp_gain', 0) if not isinstance(gain_obj, (int, float)) else gain_obj
                if val and int(val) > 0:
                    self.wexp[w_nid] = int(val)
        if not self.wexp and db.weapons:
            for idx, w in enumerate(list(db.weapons)[:2]):
                self.wexp[w.nid] = 95 if idx == 0 else 50
        self.max_skills = max(1, int(db.constants.value('max_skills') or 12))
        base_hp = int(self.stats.get('HP', 20))
        self._max_hp = max(1, base_hp)
        self._hp = max(0, min(self._max_hp, int(round(self._max_hp * hp_ratio))))
        self.items: List[Any] = []
        for entry in getattr(prefab, 'starting_items', None) or []:
            item_nid = entry[0] if isinstance(entry, (list, tuple)) else entry
            item = db.items.get(item_nid)
            if item is not None:
                self.items.append(item)
        self._weapon = self.items[0] if self.items else None
        self.skills: List[Any] = []
        for s_nid in getattr(prefab, 'starting_skills', None) or []:
            skill = db.skills.get(s_nid)
            if skill is not None:
                self.skills.append(skill)
        if not self.skills and db.skills:
            for skill in db.skills:
                if 'hidden' not in getattr(skill, 'components', ()):
                    self.skills.append(skill)
                    if len(self.skills) >= 6:
                        break

    def is_unique_skill(self, skill: Any) -> bool:
        return 'unique_skill' in getattr(skill, 'components', ())

    def get_hp(self) -> int:
        return self._hp

    def get_max_hp(self) -> int:
        return self._max_hp

    def get_weapon(self) -> Any:
        return self._weapon

    def get_stat(self, stat_nid: str) -> int:
        return int((getattr(self._prefab, 'bases', None) or {}).get(stat_nid, 0))


def build_mock_context(
    db: Database = DB,
    unit_nid: Optional[str] = None,
    terrain_nid: Optional[str] = None,
    terrain_hp: Optional[int] = None,
    objective_text: str = 'Seize gate',
    hp_ratio: float = 0.75,
    growth_flag: bool = False,
    page_id: str = 'personal_data',
    page_title: str = 'Personal Data',
    page_index: int = 0,
    page_count: int = 4,
) -> UIContext:
    """Create a merged sample UIContext so any HUD target renders meaningfully in the editor."""
    unit_prefab = db.units.get(unit_nid) if unit_nid else (db.units[0] if db.units else None)
    sample_unit = _SampleUnitProxy(unit_prefab, db, hp_ratio=hp_ratio) if unit_prefab is not None else None
    terrain = db.terrain.get(terrain_nid) if terrain_nid else (db.terrain[0] if db.terrain else None)

    tile_def, tile_avoid = 0, 0
    if terrain is not None and getattr(terrain, 'status', None):
        status = db.skills.get(terrain.status)
        if status is not None:
            for comp in status.components:
                if comp.defines('tile_def'):
                    tile_def += comp.tile_def()
                if comp.defines('tile_avoid'):
                    tile_avoid += comp.tile_avoid()

    unit_ctx = build_unit_info_context(None, sample_unit)
    tile_ctx = build_tile_info_context(None, terrain, terrain_hp, tile_def, tile_avoid)
    lines = tuple(line for line in objective_text.split('\n')) if objective_text else ('',)
    obj_ctx = build_obj_info_context(None, lines)

    unit2_prefab = db.units[1] if len(db.units) > 1 else unit_prefab
    sample_unit2 = _SampleUnitProxy(unit2_prefab, db, hp_ratio=0.9) if unit2_prefab is not None else None
    sample_weapon = sample_unit.get_weapon() if sample_unit is not None else (db.items[0] if db.items else None)
    sample_skills = list(sample_unit.skills) if sample_unit is not None else []
    unique_skills = [s for s in sample_skills if sample_unit is not None and sample_unit.is_unique_skill(s)]
    other_skills = [s for s in sample_skills if s not in unique_skills]
    if not unique_skills and other_skills:
        unique_skills = other_skills[:1]
        other_skills = other_skills[1:]
    class_skills = other_skills[:2]
    status_skills = other_skills[2:4]
    personal_skills = other_skills[4:] if other_skills[4:] else sample_skills[:4]

    left_stats = [stat.nid for stat in db.stats if stat.position == 'left']
    extra_row = len(left_stats) >= 7
    right_stats = left_stats[7 if extra_row else 6:] + [stat.nid for stat in db.stats if stat.position == 'right']
    left_stats = left_stats[:7 if extra_row else 6]
    right_stats = right_stats[:7 if extra_row else 6]

    sample_support_rows = []
    if sample_unit2 is not None:
        aff2 = db.affinities.get(sample_unit2.affinity) if (db.affinities and sample_unit2.affinity) else (db.affinities[0] if db.affinities else None)
        sample_support_rows.append({
            'partner_nid': sample_unit2.nid,
            'partner_name': sample_unit2.name,
            'affinity': aff2,
            'affinity_desc': getattr(aff2, 'desc', '') if aff2 is not None else sample_unit2.name,
            'rank': 'B',
        })

    info_ctx = build_info_menu_context(
        None, sample_unit,
        page_id=page_id,
        page_title=page_title,
        page_index=page_index,
        page_count=page_count,
        growth_flag=growth_flag,
        left_stats=left_stats,
        right_stats=right_stats,
        unique_skills=unique_skills,
        class_skills=class_skills,
        personal_skills=personal_skills,
        status_skills=status_skills,
        max_skills=sample_unit.max_skills if sample_unit is not None else None,
        combat_stats={'atk': 15, 'hit': 100, 'crit': 14, 'avoid': 20, 'attack_speed': 10, 'rng': '1-2'},
        support_rows=sample_support_rows,
    )
    obj_menu_ctx = build_objective_menu_context(None, sample_unit, lines, ('Lord falls',), '0:12:34')
    obj_menu_ctx.local_args.update({
        'chapter_name': 'Prologue',
        'turncount': 3,
        'money': 5000,
        'seed': '42',
        'player_count': '6',
        'enemy_count': '9',
        'other_count': '1',
        'enemy2_count': '--',
        'party_boxes': [
            {'label': 'Player', 'count': '6', 'bg': 'menu_bg_base', 'shimmer': 'menu_shimmer1'},
            {'label': 'Enemy', 'count': '9', 'bg': 'menu_bg_red', 'shimmer': 'menu_shimmer_red'},
            {'label': 'Other', 'count': '1', 'bg': 'menu_bg_green', 'shimmer': 'menu_shimmer_green'},
            {'label': 'Enemy2', 'count': '--', 'bg': 'menu_bg_purple', 'shimmer': 'menu_shimmer_purple'},
        ],
    })
    spell_ctx = build_spell_info_context(None, sample_unit, sample_weapon, sample_unit2, 11, 90, 5)
    attack_ctx = build_attack_info_context(
        None, sample_unit, sample_weapon, sample_unit2,
        {'mt': 12, 'atk': 18, 'res': 6, 'hit': 88, 'crit': 10, 'e_mt': 7, 'e_atk': 13, 'e_res': 6, 'e_hit': 64, 'e_crit': 0},
        flags={'crit_flag': True, 'detailed_flag': False, 'grandmaster': False, 'guard_flag': False, 'a_assist_flag': False, 'd_assist_flag': False},
    )
    item_ctx = build_item_desc_context(
        None, sample_unit, sample_weapon,
        is_weapon=True, available=True,
        damage=14, accuracy=92, crit=10, attack_speed=11, avoid=26,
        desc_lines=['A reliable iron weapon.'],
    )
    lvl_rows = []
    for idx, stat in enumerate(list(db.stats)[:8]):
        base_val = sample_unit.get_stat(stat.nid) if sample_unit is not None else 5
        gain = 1 if idx % 2 == 0 else 0
        lvl_rows.append({
            'nid': stat.nid,
            'name': stat.name,
            'value': base_val + gain,
            'gain': gain,
            'gain_text': f'+{gain}' if gain else '',
            'revealed': True,
            'color': get_stat_label_color(stat.nid, unit=sample_unit, db=db),
        })
    klass_name = unit_ctx.local_args.get('class_name', '') or 'Lord'
    old_lvl = int(getattr(sample_unit, 'level', 1) or 1)
    lvl_ctx = build_level_up_context(
        None, sample_unit, lvl_rows,
        old_level=old_lvl, new_level=old_lvl + 1, display_level=old_lvl + 1, class_name=klass_name,
    )
    new_skill = sample_skills[0] if sample_skills else (db.skills[0] if db.skills else None)
    swap_ctx = build_skill_swap_context(
        None, sample_unit, new_skill, sample_skills[:4],
        [getattr(new_skill, 'desc', '') or 'Sample skill description.'],
        confirming=False, confirm_prompt='Replace skill?',
    )

    sample_klass = db.classes.get(sample_unit.klass) if sample_unit is not None else (db.classes[0] if db.classes else None)
    promo_ctx = build_promotion_context(
        None, sample_unit, sample_klass,
        in_details=False, stat_view_mode='bases', confirming=False,
        confirm_prompt=f'Promote to {sample_klass.name if sample_klass else "Class"}?', can_go_back=True,
    )
    title_ctx = build_title_context(None, attribution='ProjectDXD', state_name='title_start')
    chap_ctx = build_chapter_title_context(None, 'Prologue: A New Dawn')
    go_ctx = build_game_over_context(None)
    vic_ctx = build_victory_context(
        None, turns=7, mvp_name=getattr(sample_unit, 'name', 'Hero') or 'Hero',
        chapter_name='Prologue', progress=1.0,
    )
    base_skills_ctx = build_base_skills_context(
        None, sample_unit, equipped_count=min(4, len(sample_skills)),
        max_skills=sample_unit.max_skills if sample_unit is not None else 12,
        current_pane='personal', action_label='Equip',
    )
    prep_ctx = build_prep_context(
        None, current_option='Fight', title_text='To Battle',
        pick_count=6, max_units=8, unit=sample_unit,
    )
    prep_ctx.local_args['money'] = 5000
    base_main_ctx = build_base_main_context(None, current_option='Manage')
    base_main_ctx.local_args['money'] = 5000
    trade_ctx = build_trade_context(None, sample_unit, sample_unit2, active_side=0)

    merged: dict[str, Any] = {}
    for part in (
        promo_ctx, title_ctx, chap_ctx, go_ctx, vic_ctx, base_skills_ctx, prep_ctx, base_main_ctx, trade_ctx,
        spell_ctx, attack_ctx, item_ctx, obj_menu_ctx, lvl_ctx, swap_ctx, info_ctx, tile_ctx, obj_ctx, unit_ctx,
    ):
        merged.update(part.local_args)
    return UIContext(game=None, unit=sample_unit, unit2=sample_unit2, local_args=merged, strict=False)
