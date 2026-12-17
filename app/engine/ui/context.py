from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.data.database.database import DB, Database
from app.engine.text_evaluator import TextEvaluator

_LOGGER = logging.getLogger(__name__)

_SAFE_BUILTINS: Dict[str, Any] = {
    'abs': abs,
    'bool': bool,
    'float': float,
    'int': int,
    'len': len,
    'list': list,
    'max': max,
    'min': min,
    'range': range,
    'round': round,
    'str': str,
    'sum': sum,
}


def get_growth_color(value: int) -> str:
    """Match DXD's InfoMenuState growth-rate color gradient."""
    if value <= 20:
        return 'red-orange'
    if value <= 30:
        return 'light-red'
    if value <= 40:
        return 'pink-orange'
    if value <= 50:
        return 'light-orange'
    if value <= 60:
        return 'corn-yellow'
    if value <= 70:
        return 'light-green'
    if value <= 80:
        return 'olive-green'
    if value <= 90:
        return 'soft-green'
    return 'yellow-green'


def _const_value(name: str) -> Any:
    return DB.constants.value(name)  # type: ignore[no-untyped-call]


def _resolve_growth_rate(unit: Any, stat_nid: str) -> int:
    if unit is None:
        return 0
    if hasattr(unit, 'growth_bonus'):
        try:
            from app.engine import unit_funcs
            return int(unit_funcs.growth_rate(unit, stat_nid))
        except Exception:
            pass
    if hasattr(unit, 'growths') and isinstance(unit.growths, dict):
        return int(unit.growths.get(stat_nid, 0))
    return 0


def get_stat_label_color(
    stat_nid: str,
    unit: Any = None,
    growths: bool = False,
    default_color: str = 'yellow',
    db: Database = DB,
) -> str:
    """Resolve DXD's stat label palette matching ``InfoMenuState.get_stat_label_color``."""
    stat_obj = db.stats.get(stat_nid)
    if not stat_obj:
        return default_color
    stat_col = getattr(stat_obj, 'stat_color', None) or default_color
    has_colored = bool(getattr(stat_obj, 'colored_stat', False))
    has_growth = bool(getattr(stat_obj, 'growth_colors', False))
    is_player = unit is not None and getattr(unit, 'team', 'player') == 'player'
    if growths:
        if has_growth and is_player:
            return get_growth_color(_resolve_growth_rate(unit, stat_nid))
        if has_colored:
            return stat_col
        return default_color
    if has_colored:
        return stat_col
    if has_growth and is_player:
        return get_growth_color(_resolve_growth_rate(unit, stat_nid))
    return default_color


@dataclass
class UIContext:
    """Evaluation context shared between runtime UI screens and editor previews."""
    game: Any = None
    unit: Any = None
    unit2: Any = None
    position: Optional[Tuple[int, int]] = None
    local_args: Dict[str, Any] = field(default_factory=dict)
    strict: bool = False

    def child(self, extra_args: Dict[str, Any]) -> UIContext:
        merged = dict(self.local_args)
        merged.update(extra_args)
        return UIContext(
            game=self.game,
            unit=self.unit,
            unit2=self.unit2,
            position=self.position,
            local_args=merged,
            strict=self.strict,
        )

    def _effective_locals(self) -> Dict[str, Any]:
        args = dict(self.local_args)
        args.setdefault('max_skills', int(_const_value('max_skills') or 12))
        args.setdefault('growth_color', get_growth_color)
        unit_ref = self.unit
        default_growths = bool(args.get('growth_flag', False))
        args.setdefault(
            'stat_color',
            lambda stat_nid, growths=default_growths, default='yellow': get_stat_label_color(
                stat_nid, unit=unit_ref, growths=bool(growths), default_color=str(default)
            ),
        )
        return args

    def _build_namespace(self) -> Dict[str, Any]:
        ns: Dict[str, Any] = {
            'DB': DB,
            'game': self.game,
            'unit': self.unit,
            'unit1': self.unit,
            'unit2': self.unit2,
            'position': self.position,
        }
        ns.update(self._effective_locals())
        return ns

    def eval_expr(self, expr: str, default: Any = None) -> Tuple[Any, Optional[str]]:
        expr = (expr or '').strip()
        if not expr:
            return default, None
        try:
            if self.game is not None and hasattr(self.game, 'game_vars'):
                from app.engine import evaluate
                return evaluate.evaluate(
                    expr, self.unit, self.unit2, self.position, self._effective_locals(), self.game
                ), None
            ns = self._build_namespace()
            return eval(expr, {'__builtins__': _SAFE_BUILTINS}, ns), None
        except Exception as exc:
            if self.strict:
                raise
            return default, str(exc)

    def eval_condition(self, condition: str) -> Tuple[bool, Optional[str]]:
        condition = (condition or '').strip()
        if not condition:
            return True, None
        value, err = self.eval_expr(condition, default=False)
        return bool(value), err

    def eval_text(self, template: str) -> Tuple[str, Optional[str]]:
        if not template or '{' not in template:
            return template or '', None
        try:
            eff_locals = self._effective_locals()
            if self.game is not None and hasattr(self.game, 'game_vars'):
                evaluator = TextEvaluator(_LOGGER, self.game, self.unit, self.unit2, self.position, eff_locals)
                return str(evaluator._evaluate_all(template, eff_locals)), None
            return self._eval_text_offline(template, eff_locals)
        except Exception as exc:
            if self.strict:
                raise
            return template, str(exc)

    def _eval_text_offline(self, template: str, eff_locals: Dict[str, Any]) -> Tuple[str, Optional[str]]:
        """Evaluate ``{local}``, ``{e:expr|fallback}``, ``{v:var}``, and ``{br}`` without a GameState."""
        from app.utilities import str_utils

        first_err: Optional[str] = None
        text = template
        matches = sorted(set(str_utils.matched_expr(text, '{', '}')), key=len, reverse=True)
        for token in matches:
            inner = token[1:-1]
            replacement: Optional[str] = None
            if inner.startswith('e:') or inner.startswith('eval:'):
                body = inner.split(':', 1)[1]
                if '|' in body:
                    expr, fallback = body.split('|', 1)
                    fallback_opt: Optional[str] = fallback
                else:
                    expr = body
                    fallback_opt = None
                val, err = self.eval_expr(expr, default=None)
                if err is not None:
                    if fallback_opt is not None:
                        fb_val, _ = self.eval_expr(fallback_opt, default=fallback_opt)
                        replacement = str(fb_val) if fb_val is not None else ''
                    else:
                        first_err = first_err or err
                elif val is not None:
                    replacement = str(val)
            elif inner.startswith('v:') or inner.startswith('var:'):
                key = inner.split(':', 1)[1]
                if key in eff_locals:
                    replacement = str(eff_locals[key])
            elif inner == 'br':
                replacement = '\n'
            elif ':' not in inner and inner in eff_locals:
                replacement = str(eff_locals[inner])
            if replacement is not None:
                text = text.replace(token, replacement)
        return text, first_err


def _unit_display_name(unit: Any) -> str:
    if unit is None:
        return ''
    name = getattr(unit, 'name', '') or ''
    if not name:
        klass_nid = getattr(unit, 'klass', None)
        klass = DB.classes.get(klass_nid) if klass_nid else None
        if klass is not None:
            return f'{klass.name} {getattr(unit, "level", 1)}'
    return name


def build_unit_info_context(game_obj: Any, unit: Any) -> UIContext:
    current_hp = 0
    max_hp = 1
    weapon = None
    klass = None
    if unit is not None:
        klass_nid = getattr(unit, 'klass', None)
        klass = DB.classes.get(klass_nid) if klass_nid else None
        current_hp = unit.get_hp() if hasattr(unit, 'get_hp') else int(getattr(unit, 'bases', {}).get('HP', 10))
        max_hp = unit.get_max_hp() if hasattr(unit, 'get_max_hp') else max(1, current_hp)
        if hasattr(unit, 'get_weapon'):
            weapon = unit.get_weapon()
        elif getattr(unit, 'starting_items', None):
            first_item = unit.starting_items[0]
            item_nid = first_item[0] if isinstance(first_item, (list, tuple)) else first_item
            weapon = DB.items.get(item_nid)
    return UIContext(
        game=game_obj,
        unit=unit,
        local_args={
            'unit_display_name': _unit_display_name(unit),
            'current_hp': current_hp,
            'max_hp': max_hp,
            'weapon': weapon,
            'klass': klass,
            'class_name': getattr(klass, 'name', '') if klass is not None else '',
            'level': getattr(unit, 'level', 1) if unit is not None else 1,
            'exp': getattr(unit, 'exp', 0) if unit is not None else 0,
        },
    )


def build_tile_info_context(
    game_obj: Any,
    terrain: Any,
    current_hp: Optional[int],
    tile_def: int,
    tile_avoid: int,
) -> UIContext:
    return UIContext(
        game=game_obj,
        local_args={
            'terrain': terrain,
            'terrain_nid': getattr(terrain, 'nid', '') if terrain is not None else '',
            'terrain_name': getattr(terrain, 'name', '') if terrain is not None else '',
            'current_hp': current_hp,
            'tile_def': tile_def,
            'tile_avoid': tile_avoid,
        },
    )


def build_obj_info_context(game_obj: Any, text_lines: Sequence[str]) -> UIContext:
    lines = tuple(text_lines)
    return UIContext(
        game=game_obj,
        local_args={
            'objective_lines': lines,
            'objective_text': '\n'.join(lines),
        },
    )


def build_stat_rows(unit: Any, stat_nids: Sequence[str], growths: bool = False, db: Database = DB) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for nid in stat_nids:
        prefab = db.stats.get(nid)
        if prefab is None:
            continue
        value: Any = 0
        max_val = int(getattr(prefab, 'maximum', 30) or 30)
        if unit is not None:
            if growths:
                value = _resolve_growth_rate(unit, nid)
                max_val = 100
            elif hasattr(unit, 'get_stat'):
                value = unit.get_stat(nid)
            elif hasattr(unit, 'stats') and isinstance(unit.stats, dict):
                value = unit.stats.get(nid, 0)
        rows.append({
            'nid': nid,
            'name': prefab.name,
            'desc': getattr(prefab, 'desc', '') or '',
            'value': value,
            'display': f'{value}%' if growths else str(value),
            'max': max(1, max_val),
            'color': get_stat_label_color(nid, unit=unit, growths=growths, db=db),
        })
    return rows


def build_equipment_rows(unit: Any) -> List[Dict[str, Any]]:
    """Build declarative item/equipment rows for Info Menu Equipment pages."""
    if unit is None:
        return []
    rows: List[Dict[str, Any]] = []
    weapon = unit.get_weapon() if hasattr(unit, 'get_weapon') else None
    accessory = unit.get_accessory() if hasattr(unit, 'get_accessory') else None
    items_src = []
    if hasattr(unit, 'nonaccessories') or hasattr(unit, 'accessories'):
        items_src.extend(list(getattr(unit, 'nonaccessories', []) or []))
        items_src.extend(list(getattr(unit, 'accessories', []) or []))
    else:
        items_src.extend(list(getattr(unit, 'items', []) or []))

    for item in items_src:
        if item is None:
            continue
        is_eq = (item is weapon) or (item is accessory)
        if not is_eq and getattr(item, 'multi_item', False):
            subs = getattr(item, 'subitems', ()) or ()
            is_eq = any(s is weapon or s is accessory for s in subs)
        uses_str = '--/--'
        data = getattr(item, 'data', None)
        if isinstance(data, dict) and 'uses' in data and 'starting_uses' in data:
            uses_str = f"{data['uses']}/{data['starting_uses']}"
        elif isinstance(data, dict) and 'c_uses' in data and 'starting_c_uses' in data:
            uses_str = f"{data['c_uses']}/{data['starting_c_uses']}"
        elif hasattr(item, 'components') and 'uses' in item.components:
            try:
                u_val = item.components.get('uses').value
                uses_str = f'{u_val}/{u_val}'
            except Exception:
                pass
        uid_key = getattr(item, 'uid', None)
        help_token = f'__item_help__:{uid_key}' if uid_key is not None else (getattr(item, 'desc', '') or getattr(item, 'name', ''))
        rows.append({
            'item': item,
            'nid': getattr(item, 'nid', ''),
            'name': getattr(item, 'name', ''),
            'uses_text': uses_str,
            'equipped': is_eq,
            'color': '',
            'desc': getattr(item, 'desc', '') or getattr(item, 'name', ''),
            'help_token': help_token,
        })
    return rows


def build_wexp_rows(unit: Any, db: Database = DB) -> List[Dict[str, Any]]:
    """Build declarative weapon rank mastery rows for Info Menu Weapon/Supports pages."""
    if unit is None:
        return []
    wexp_map = getattr(unit, 'wexp', None)
    if not isinstance(wexp_map, dict):
        return []
    try:
        visible_wtypes = set(db.weapons.get_visible_weapon_types())
    except Exception:
        visible_wtypes = set(db.weapons.keys()) if db.weapons else set()
    rows: List[Dict[str, Any]] = []
    for w_nid, value in wexp_map.items():
        if value <= 0:
            continue
        if visible_wtypes and w_nid not in visible_wtypes:
            continue
        w_prefab = db.weapons.get(w_nid) if db.weapons else None
        rank_obj = db.weapon_ranks.get_rank_from_wexp(value) if hasattr(db, 'weapon_ranks') else None
        next_obj = db.weapon_ranks.get_next_rank_from_wexp(value) if hasattr(db, 'weapon_ranks') else None
        if not rank_obj:
            prog = 0.0
            rank_nid = '-'
        elif not next_obj:
            prog = 1.0
            rank_nid = rank_obj.nid
        else:
            span = max(1, next_obj.requirement - rank_obj.requirement)
            prog = float(max(0.0, min(1.0, (value - rank_obj.requirement) / span)))
            rank_nid = rank_obj.nid
        w_name = w_prefab.name if w_prefab is not None else str(w_nid)
        rows.append({
            'weapon': w_nid,
            'weapon_obj': w_prefab,
            'name': w_name,
            'rank': rank_nid,
            'wexp': int(value),
            'progress': prog,
            'progress_pct': int(round(prog * 100)),
            'desc': f'{w_name} mastery level: {int(value)}',
        })
    return rows


def build_support_rows(game_obj: Any, unit: Any, db: Database = DB) -> List[Dict[str, Any]]:
    """Build declarative unlocked support partner rows."""
    if game_obj is None or unit is None:
        return []
    gvars = getattr(game_obj, 'game_vars', None)
    if not (gvars and gvars.get('_supports')):
        return []
    supports = getattr(game_obj, 'supports', None)
    if supports is None:
        return []
    rows: List[Dict[str, Any]] = []
    for pair in supports.get_pairs(unit.nid):
        if not pair.unlocked_ranks:
            continue
        other_nid = pair.unit2 if pair.unit1 == unit.nid else pair.unit1
        other = game_obj.get_unit(other_nid) if hasattr(game_obj, 'get_unit') else None
        if other is None:
            continue
        aff = db.affinities.get(getattr(other, 'affinity', None)) if db.affinities else None
        aff_desc = getattr(aff, 'desc', '') if aff is not None else ''
        rows.append({
            'partner_nid': other.nid,
            'partner_name': other.name,
            'affinity': aff,
            'affinity_desc': aff_desc or other.name,
            'rank': pair.unlocked_ranks[-1],
        })
        if len(rows) >= 6:
            break
    return rows


def build_info_menu_context(
    game_obj: Any,
    unit: Any,
    *,
    page_id: str,
    page_title: str,
    page_index: int,
    page_count: int,
    growth_flag: bool,
    left_stats: Sequence[str],
    right_stats: Sequence[str],
    unique_skills: Sequence[Any] = (),
    class_skills: Sequence[Any] = (),
    personal_skills: Sequence[Any] = (),
    status_skills: Sequence[Any] = (),
    max_skills: Optional[int] = None,
    equipment_rows: Optional[Sequence[Dict[str, Any]]] = None,
    combat_stats: Optional[Dict[str, Any]] = None,
    wexp_rows: Optional[Sequence[Dict[str, Any]]] = None,
    support_rows: Optional[Sequence[Dict[str, Any]]] = None,
) -> UIContext:
    base = build_unit_info_context(game_obj, unit)
    ordered_stats = list(left_stats) + list(right_stats)
    eff_max_skills = int(max_skills if max_skills is not None else (_const_value('max_skills') or 12))
    klass = base.local_args.get('klass')
    class_desc = getattr(klass, 'desc', '') if klass is not None else ''
    lv_desc = 'Level_desc'
    exp_desc = 'Exp_desc'
    hp_desc = 'HP_desc'
    atk_desc, hit_desc, crit_desc, avoid_desc, as_desc, rng_desc = (
        'Atk_desc', 'Hit_desc', 'Crit_desc', 'Avoid_desc', 'AS_desc', 'Rng_desc'
    )
    if unit is not None:
        try:
            from app.engine import text_funcs
            if class_desc:
                class_desc = text_funcs.translate_and_text_evaluate(class_desc, self=klass, unit=unit)
            lv_desc = text_funcs.translate_and_text_evaluate('Level_desc', unit=unit)
            exp_desc = text_funcs.translate_and_text_evaluate('Exp_desc', unit=unit)
            hp_desc = text_funcs.translate_and_text_evaluate('HP_desc', unit=unit)
            atk_desc = text_funcs.translate_and_text_evaluate('Atk_desc', unit=unit)
            hit_desc = text_funcs.translate_and_text_evaluate('Hit_desc', unit=unit)
            crit_desc = text_funcs.translate_and_text_evaluate('Crit_desc', unit=unit)
            avoid_desc = text_funcs.translate_and_text_evaluate('Avoid_desc', unit=unit)
            as_desc = text_funcs.translate_and_text_evaluate('AS_desc', unit=unit)
            rng_desc = text_funcs.translate_and_text_evaluate('Rng_desc', unit=unit)
        except Exception:
            pass
    cstats = dict(combat_stats or {})
    eq_rows = list(equipment_rows) if equipment_rows is not None else build_equipment_rows(unit)
    wx_rows = list(wexp_rows) if wexp_rows is not None else build_wexp_rows(unit)
    sp_rows = list(support_rows) if support_rows is not None else build_support_rows(game_obj, unit)
    base.local_args.update({
        'page_id': page_id,
        'page_title': page_title,
        'page_index': page_index,
        'page_count': page_count,
        'page_counter': f'{page_index + 1}/{max(1, page_count)}',
        'growth_flag': bool(growth_flag),
        'left_stats': build_stat_rows(unit, left_stats, growths=growth_flag),
        'right_stats': build_stat_rows(unit, right_stats, growths=growth_flag),
        'stat_rows': build_stat_rows(unit, ordered_stats, growths=growth_flag),
        'equipment_rows': eq_rows,
        'wexp_rows': wx_rows,
        'support_rows': sp_rows,
        'combat_atk': str(cstats.get('atk', '--')),
        'combat_hit': str(cstats.get('hit', '--')),
        'combat_crit': str(cstats.get('crit', '--')),
        'combat_avoid': str(cstats.get('avoid', '--')),
        'combat_as': str(cstats.get('attack_speed', '--')),
        'combat_rng': str(cstats.get('rng', '--')),
        'atk_desc': atk_desc,
        'hit_desc': hit_desc,
        'crit_desc': crit_desc,
        'avoid_desc': avoid_desc,
        'as_desc': as_desc,
        'rng_desc': rng_desc,
        'unique_skills': list(unique_skills),
        'class_skills': list(class_skills),
        'personal_skills': list(personal_skills)[:eff_max_skills],
        'status_skills': list(status_skills),
        'items': list(getattr(unit, 'items', []) or []) if unit is not None else [],
        'unit_desc': getattr(unit, 'desc', '') if unit is not None else '',
        'class_desc': class_desc,
        'lv_desc': lv_desc,
        'exp_desc': exp_desc,
        'hp_desc': hp_desc,
        'max_skills': eff_max_skills,
        'has_notes': bool(_const_value('unit_notes') and unit is not None and getattr(unit, 'notes', None)),
    })
    return base


def build_objective_menu_context(
    game_obj: Any,
    leader: Any,
    win_lines: Sequence[str],
    loss_lines: Sequence[str],
    playtime_str: str,
) -> UIContext:
    def _fmt_count(units: Sequence[Any]) -> str:
        return str(len(units)) if units else '--'

    player_units = game_obj.get_player_units() if game_obj is not None and hasattr(game_obj, 'get_player_units') else []
    enemy_units = game_obj.get_enemy1_units() if game_obj is not None and hasattr(game_obj, 'get_enemy1_units') else []
    enemy2_units = game_obj.get_enemy2_units() if game_obj is not None and hasattr(game_obj, 'get_enemy2_units') else []
    other_units = game_obj.get_other_units() if game_obj is not None and hasattr(game_obj, 'get_other_units') else []
    level = getattr(game_obj, 'level', None) if game_obj is not None else None
    game_vars = getattr(game_obj, 'game_vars', {}) if game_obj is not None else {}

    ctx = build_unit_info_context(game_obj, leader)
    ctx.local_args.update({
        'leader': leader,
        'chapter_name': getattr(level, 'name', '') if level is not None else '',
        'turncount': getattr(game_obj, 'turncount', 1) if game_obj is not None else 1,
        'money': game_obj.get_money() if game_obj is not None and hasattr(game_obj, 'get_money') else 0,
        'playtime': playtime_str,
        'seed': str(game_vars.get('_random_seed', '')) if isinstance(game_vars, dict) else str(game_vars['_random_seed']),
        'win_lines': list(win_lines),
        'loss_lines': list(loss_lines),
        'win_text': '\n'.join(w for w in win_lines if w),
        'loss_text': '\n'.join(l for l in loss_lines if l),
        'player_count': _fmt_count(player_units),
        'enemy_count': _fmt_count(enemy_units),
        'enemy2_count': _fmt_count(enemy2_units),
        'other_count': _fmt_count(other_units),
        'party_boxes': [
            {'label': 'Player', 'count': _fmt_count(player_units), 'bg': 'menu_bg_base', 'shimmer': 'menu_shimmer1'},
            {'label': 'Enemy', 'count': _fmt_count(enemy_units), 'bg': 'menu_bg_red', 'shimmer': 'menu_shimmer_red'},
            {'label': 'Other', 'count': _fmt_count(other_units), 'bg': 'menu_bg_green', 'shimmer': 'menu_shimmer_green'},
            {'label': 'Enemy2', 'count': _fmt_count(enemy2_units), 'bg': 'menu_bg_purple', 'shimmer': 'menu_shimmer_purple'},
        ],
    })
    return ctx


def build_attack_info_context(
    game_obj: Any,
    attacker: Any,
    weapon: Any,
    defender: Any,
    stats: Dict[str, Any],
    flags: Optional[Dict[str, bool]] = None,
) -> UIContext:
    def _fmt(v: Any) -> str:
        return '--' if v is None else str(v)

    def_weapon = defender.get_weapon() if defender is not None and hasattr(defender, 'get_weapon') else None
    local: Dict[str, Any] = {
        'attacker': attacker,
        'defender': defender,
        'attacker_name': _unit_display_name(attacker),
        'defender_name': _unit_display_name(defender),
        'weapon': weapon,
        'weapon_name': getattr(weapon, 'name', '') if weapon is not None else '',
        'defender_weapon': def_weapon,
        'defender_weapon_name': getattr(def_weapon, 'name', '') if def_weapon is not None else '---',
        'hp': attacker.get_hp() if attacker is not None and hasattr(attacker, 'get_hp') else 0,
        'max_hp': attacker.get_max_hp() if attacker is not None and hasattr(attacker, 'get_max_hp') else 1,
        'e_hp': defender.get_hp() if defender is not None and hasattr(defender, 'get_hp') else 0,
        'e_max_hp': defender.get_max_hp() if defender is not None and hasattr(defender, 'get_max_hp') else 1,
    }
    for key in ('mt', 'atk', 'res', 'hit', 'crit', 'e_mt', 'e_atk', 'e_res', 'e_hit', 'e_crit'):
        local[key] = _fmt(stats.get(key))
    if flags:
        local.update(flags)
    return UIContext(game=game_obj, unit=attacker, unit2=defender, local_args=local)


def build_spell_info_context(
    game_obj: Any,
    attacker: Any,
    spell: Any,
    defender: Any,
    mt: Any,
    hit: Any,
    crit: Any,
) -> UIContext:
    return UIContext(
        game=game_obj,
        unit=attacker,
        unit2=defender,
        local_args={
            'attacker': attacker,
            'defender': defender,
            'defender_name': _unit_display_name(defender),
            'spell': spell,
            'spell_name': getattr(spell, 'name', '') if spell is not None else '',
            'e_hp': defender.get_hp() if defender is not None and hasattr(defender, 'get_hp') else 0,
            'e_max_hp': defender.get_max_hp() if defender is not None and hasattr(defender, 'get_max_hp') else 1,
            'mt': '--' if mt is None else str(mt),
            'hit': '--' if hit is None else str(hit),
            'crit': '--' if crit is None else str(crit),
            'show_crit': bool(_const_value('crit') and crit is not None),
        },
    )


def build_item_desc_context(
    game_obj: Any,
    unit: Any,
    item: Any,
    *,
    is_weapon: bool,
    available: bool,
    damage: Any = '--',
    accuracy: Any = '--',
    crit: Any = '--',
    attack_speed: Any = '--',
    avoid: Any = '--',
    desc_lines: Sequence[str] = (),
) -> UIContext:
    ctx = build_unit_info_context(game_obj, unit)
    ctx.local_args.update({
        'item': item,
        'item_name': getattr(item, 'name', '') if item is not None else '',
        'item_desc': '\n'.join(desc_lines) if desc_lines else (getattr(item, 'desc', '') if item is not None else ''),
        'is_weapon': bool(is_weapon),
        'available': bool(available),
        'damage': '--' if damage is None else str(damage),
        'accuracy': '--' if accuracy is None else str(accuracy),
        'crit': '--' if crit is None else str(crit),
        'attack_speed': '--' if attack_speed is None else str(attack_speed),
        'avoid': '--' if avoid is None else str(avoid),
        'show_crit': bool(_const_value('crit')),
    })
    return ctx


def build_level_up_context(
    game_obj: Any,
    unit: Any,
    stat_rows: Sequence[Dict[str, Any]],
    *,
    old_level: int,
    new_level: int,
    display_level: int,
    class_name: str,
) -> UIContext:
    ctx = build_unit_info_context(game_obj, unit)
    ctx.local_args.update({
        'level_up_stats': list(stat_rows),
        'old_level': old_level,
        'new_level': new_level,
        'display_level': display_level,
        'class_name': class_name,
    })
    return ctx


def build_skill_swap_context(
    game_obj: Any,
    unit: Any,
    new_skill: Any,
    equipped_skills: Sequence[Any],
    desc_lines: Sequence[str],
    *,
    confirming: bool = False,
    confirm_prompt: str = '',
) -> UIContext:
    max_s = int(getattr(unit, 'max_skills', None) or (_const_value('max_skills') or 12))
    ctx = build_unit_info_context(game_obj, unit)
    ctx.local_args.update({
        'new_skill': new_skill,
        'new_skill_name': getattr(new_skill, 'name', '') if new_skill is not None else '',
        'new_skill_desc': '\n'.join(desc_lines),
        'equipped_skills': list(equipped_skills),
        'slots_count': f'{len(equipped_skills)}/{max_s}',
        'slots_full': len(equipped_skills) >= max_s,
        'confirming': bool(confirming),
        'confirm_prompt': confirm_prompt,
    })
    return ctx


def resolve_option_pairs(
    raw_items: Any, static_options: Sequence[str], ctx: UIContext
) -> List[Tuple[Any, str]]:
    """Normalize dynamic or static menu options into ``(value, display_label)`` pairs."""
    source: Sequence[Any]
    if raw_items is not None and not isinstance(raw_items, (str, bytes)):
        try:
            source = list(raw_items)
        except TypeError:
            source = static_options
    else:
        source = static_options

    pairs: List[Tuple[Any, str]] = []
    for entry in source:
        if isinstance(entry, (tuple, list)) and len(entry) >= 2:
            val = entry[0]
            lbl, _ = ctx.eval_text(str(entry[1]))
            pairs.append((val, lbl))
        elif hasattr(entry, 'nid') and hasattr(entry, 'name'):
            pairs.append((entry.nid, str(entry.name)))
        else:
            text, _ = ctx.eval_text(str(entry))
            if '|' in text:
                val_s, lbl_s = text.split('|', 1)
                pairs.append((val_s, lbl_s))
            else:
                pairs.append((text, text))
    return pairs


def build_promotion_context(
    game_obj: Any,
    unit: Any,
    klass: Any,
    *,
    in_details: bool = False,
    stat_view_mode: str = 'bases',
    confirming: bool = False,
    confirm_prompt: str = '',
    can_go_back: bool = False,
) -> UIContext:
    ctx = build_unit_info_context(game_obj, unit)
    ctx.local_args.update({
        'preview_class': klass,
        'preview_class_nid': getattr(klass, 'nid', '') if klass is not None else '',
        'preview_class_name': getattr(klass, 'name', '') if klass is not None else '',
        'preview_class_desc': getattr(klass, 'desc', '') if klass is not None else '',
        'in_details': bool(in_details),
        'stat_view_mode': stat_view_mode,
        'confirming': bool(confirming),
        'confirm_prompt': confirm_prompt,
        'can_go_back': bool(can_go_back),
    })
    return ctx


def build_title_context(
    game_obj: Any, *, attribution: str = '', state_name: str = ''
) -> UIContext:
    title = str(_const_value('title') or '')
    return UIContext(
        game=game_obj,
        local_args={
            'game_title': title,
            'attribution': attribution,
            'state_name': state_name,
        },
    )


def build_chapter_title_context(
    game_obj: Any,
    title: str,
    *,
    phase_state: str = 'wait',
    sigil_fade: float = 1.0,
    banner_fade: float = 1.0,
) -> UIContext:
    return UIContext(
        game=game_obj,
        local_args={
            'chapter_title': title,
            'title': title,
            'phase_state': phase_state,
            'sigil_fade': float(sigil_fade),
            'banner_fade': float(banner_fade),
        },
    )


def build_game_over_context(
    game_obj: Any, *, phase_state: str = 'stasis', text_transparency: float = 0.0
) -> UIContext:
    return UIContext(
        game=game_obj,
        local_args={
            'phase_state': phase_state,
            'text_transparency': float(text_transparency),
        },
    )


def build_victory_context(
    game_obj: Any,
    *,
    turns: int,
    mvp_name: str,
    chapter_name: str = '',
    progress: float = 1.0,
) -> UIContext:
    return UIContext(
        game=game_obj,
        local_args={
            'turns': str(turns),
            'mvp_name': mvp_name,
            'chapter_name': chapter_name,
            'progress': float(progress),
        },
    )


def build_base_skills_context(
    game_obj: Any,
    unit: Any,
    *,
    equipped_count: int,
    max_skills: int,
    current_pane: str = 'personal',
    action_label: str = 'Equip',
) -> UIContext:
    ctx = build_unit_info_context(game_obj, unit)
    ctx.local_args.update({
        'equipped_count': int(equipped_count),
        'max_skills': max(1, int(max_skills)),
        'slots_count': f'{equipped_count}/{max(1, int(max_skills))}',
        'slots_full': equipped_count >= max(1, int(max_skills)),
        'current_pane': current_pane,
        'action_label': action_label,
    })
    return ctx


def build_prep_context(
    game_obj: Any,
    *,
    current_option: str = '',
    title_text: str = '',
    pick_count: int = 0,
    max_units: int = 0,
    unit: Any = None,
    active_modal: Optional[str] = None,
) -> UIContext:
    ctx = build_unit_info_context(game_obj, unit)
    level = getattr(game_obj, 'level', None) if game_obj is not None else None
    money = game_obj.get_money() if game_obj is not None and hasattr(game_obj, 'get_money') else 0
    ctx.local_args.update({
        'chapter_name': getattr(level, 'name', '') if level is not None else '',
        'money': money,
        'current_option': current_option,
        'title_text': title_text or current_option,
        'pick_count': int(pick_count),
        'max_units': int(max_units),
        'pick_text': f'{pick_count}/{max_units}' if max_units > 0 else str(pick_count),
        'active_modal': active_modal or '',
        'has_modal': bool(active_modal),
    })
    return ctx


def build_base_main_context(
    game_obj: Any, *, current_option: str = '', is_from_overworld: bool = False
) -> UIContext:
    level = getattr(game_obj, 'level', None) if game_obj is not None else None
    money = game_obj.get_money() if game_obj is not None and hasattr(game_obj, 'get_money') else 0
    return UIContext(
        game=game_obj,
        local_args={
            'chapter_name': getattr(level, 'name', '') if level is not None else '',
            'money': money,
            'current_option': current_option,
            'is_from_overworld': bool(is_from_overworld),
        },
    )


def build_trade_context(
    game_obj: Any, initiator: Any, partner: Any, *, active_side: int = 0
) -> UIContext:
    return UIContext(
        game=game_obj,
        unit=initiator,
        unit2=partner,
        local_args={
            'initiator': initiator,
            'partner': partner,
            'initiator_name': _unit_display_name(initiator),
            'partner_name': _unit_display_name(partner),
            'active_side': int(active_side),
        },
    )
