import os
import unittest

from app.data.database.components import ComponentData
from app.data.database.database import DB
from app.data.database.equations import Equation
from app.data.serialization.versions import CURRENT_SERIALIZATION_VERSION
from app.engine import combat_calcs, equations, skill_system
from app.engine.codegen import source_generator
from app.engine.game_state import game
from app.engine.item_components.defense_pierce_components import (
    DynamicIgnoreDefense as ItemDynamicIgnoreDefense,
    IgnoreDefense as ItemIgnoreDefense,
)
from app.engine.item_components.formula_components import AlternateResistFormula, ResistFormulaOverride
from app.engine.item_components.weapon_components import Damage, Magic
from app.engine.objects.item import ItemObject
from app.engine.objects.skill import SkillObject
from app.engine.skill_components.advanced_components import ItemOverride
from app.engine.skill_components.combat_components import Resist, StatChange
from app.engine.skill_components.conditional_components import Condition
from app.engine.skill_components.defense_pierce_components import (
    DynamicIgnoreDefense,
    IgnoreDefense,
    TargetResistFormula,
    TargetResistFormulaOverride,
)
from app.engine.skill_components.formula_components import (
    AlternateResistFormula as SkillAlternateResistFormula,
    ResistFormulaOverride as SkillResistFormulaOverride,
)
from app.engine.utils import ltcache
from app.utilities.primitive_counter import PrimitiveCounter


class FakeUnit:
    def __init__(self, nid: str, stats: dict, skills=None, equipped_weapon=None):
        self.nid = nid
        self.stats = dict(stats)
        self.skills = list(skills or [])
        self.position = (0, 0)
        self.team = 'player'
        self.wexp = {}
        self.tags = set()
        self.equipped_weapon = equipped_weapon

    def get_weapon(self):
        return self.equipped_weapon

    def stat_bonus(self, stat_nid: str) -> int:
        bonus = 0
        for skill in self.skills:
            if not skill_system.condition(skill, self):
                continue
            for comp in skill.components.with_hook('stat_change'):
                changes = comp.stat_change(self)
                bonus += changes.get(stat_nid, 0)
        return bonus

    def get_stat(self, stat_nid: str) -> int:
        return self.stats.get(stat_nid, 0) + self.stat_bonus(stat_nid)


def make_weapon(nid: str, might: int, *, magic: bool = False, resist_formula: str = None) -> ItemObject:
    comps = [Damage(might)]
    if magic:
        comps.append(Magic())
    if resist_formula:
        comps.append(AlternateResistFormula(resist_formula))
    item = ItemObject(nid, nid, nid, components=ComponentData(comps))
    return item


def make_skill(nid: str, components) -> SkillObject:
    skill = SkillObject(nid, nid, nid, components=ComponentData(components))
    for comp in skill.components:
        comp.skill = skill
    return skill


class DefensePierceTests(unittest.TestCase):
    def setUp(self):
        source_generator.generate_component_system_source()
        proj = 'testing_proj.ltproj' if os.path.exists(os.path.join('testing_proj.ltproj', 'game_data', 'constants.json')) else 'default.ltproj'
        DB.load(proj, CURRENT_SERIALIZATION_VERSION)
        if 'LOWEST_DEF_RES' not in DB.equations:
            DB.equations.append(Equation('LOWEST_DEF_RES', 'min(DEF, RES)'))
        if 'ZERO' not in DB.equations:
            DB.equations.append(Equation('ZERO', '0'))
        equations.clear()
        ltcache.init()
        game.game_vars = PrimitiveCounter()

        self.sword = make_weapon('test_sword', 10)
        self.tome = make_weapon('test_tome', 10, magic=True)
        self.luna_tome = make_weapon('test_luna_tome', 10, magic=True, resist_formula='ZERO')

        self.attacker = FakeUnit('atk', {'STR': 20, 'MAG': 20, 'SKL': 10, 'DEF': 8, 'RES': 8}, equipped_weapon=self.sword)
        self.defender = FakeUnit('def', {'STR': 10, 'MAG': 10, 'SKL': 10, 'DEF': 15, 'RES': 6}, equipped_weapon=self.sword)

    def _add_adaptive_skill(self, unit: FakeUnit):
        # Mirrors Keen_Eye using item_override -> dummy item with alternate_resist_formula: LOWEST_DEF_RES
        override_item = ItemObject('lowest_def_res', 'lowest_def_res', '', components=ComponentData([AlternateResistFormula('LOWEST_DEF_RES')]))
        override_comp = ItemOverride('lowest_def_res')
        override_comp.item = override_item
        unit.skills.append(make_skill('keen_eye', [override_comp]))
        ltcache.alter_state()

    def test_baseline_without_ignore_defense(self):
        # Physical: 20 STR + 10 Mt - 15 DEF = 15
        self.assertEqual(combat_calcs.defense(self.attacker, self.defender, self.sword, self.sword), 15)
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 15)
        self.assertEqual(combat_calcs.compute_damage(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 15)

        # Magic: 20 MAG + 10 Mt - 6 RES = 24
        self.assertEqual(combat_calcs.defense(self.attacker, self.defender, self.sword, self.tome), 6)
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.tome, self.sword, 'attack', (0, 0)), 6)
        self.assertEqual(combat_calcs.compute_damage(self.attacker, self.defender, self.tome, self.sword, 'attack', (0, 0)), 24)

    def test_luna_50_percent_physical_and_magic_feh_rounding(self):
        self.attacker.skills.append(make_skill('luna', [IgnoreDefense(0.5)]))

        # Physical vs 15 DEF: ignored = floor(15 * 0.5) = 7 -> remaining DEF = 8 -> damage = 30 - 8 = 22
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 8)
        self.assertEqual(combat_calcs.compute_damage(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 22)
        # Public defense() remains unchanged for backward compatibility
        self.assertEqual(combat_calcs.defense(self.attacker, self.defender, self.sword, self.sword), 15)

        # Magic vs 6 RES: ignored = floor(6 * 0.5) = 3 -> remaining RES = 3 -> damage = 30 - 3 = 27
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.tome, self.sword, 'attack', (0, 0)), 3)
        self.assertEqual(combat_calcs.compute_damage(self.attacker, self.defender, self.tome, self.sword, 'attack', (0, 0)), 27)

    def test_black_luna_80_percent_ieee754_exact_and_rounding(self):
        self.attacker.skills.append(make_skill('black_luna', [IgnoreDefense(0.8)]))

        # Expected (DEF, remaining_DEF) under FEH/3H floor(DEF * 0.8) ignored
        cases = [
            (0, 0),
            (1, 1),   # floor(0.8) = 0 ignored -> 1 left
            (2, 1),   # floor(1.6) = 1 ignored -> 1 left
            (5, 1),   # floor(4.0) = 4 ignored -> 1 left
            (10, 2),  # exact 8.0 ignored -> 2 left (guards against float drift)
            (12, 3),  # floor(9.6) = 9 ignored -> 3 left
            (15, 3),  # exact 12.0 ignored -> 3 left
            (20, 4),  # exact 16.0 ignored -> 4 left
            (25, 5),  # exact 20.0 ignored -> 5 left
        ]
        for def_val, expected_remaining in cases:
            self.defender.stats['DEF'] = def_val
            actual_res = combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0))
            actual_dmg = combat_calcs.compute_damage(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0))
            self.assertEqual(actual_res, expected_remaining, f'Failed remaining DEF for DEF={def_val}')
            self.assertEqual(actual_dmg, 30 - expected_remaining, f'Failed damage for DEF={def_val}')

    def test_luna_50_percent_odd_and_edge_values(self):
        self.attacker.skills.append(make_skill('luna', [IgnoreDefense(0.5)]))

        cases = [
            (0, 0),
            (1, 1),   # FEH/3H: floor(0.5) = 0 ignored -> 1 left
            (2, 1),
            (3, 2),   # floor(1.5) = 1 ignored -> 2 left
            (15, 8),  # floor(7.5) = 7 ignored -> 8 left
            (20, 10),
        ]
        for def_val, expected_remaining in cases:
            self.defender.stats['DEF'] = def_val
            actual_res = combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0))
            self.assertEqual(actual_res, expected_remaining, f'Failed remaining DEF for DEF={def_val}')

    def test_adaptive_lowest_defense_with_luna_and_black_luna(self):
        self._add_adaptive_skill(self.attacker)
        self.attacker.skills.append(make_skill('black_luna', [IgnoreDefense(0.8)]))

        # Physical sword, defender DEF=20, RES=10 -> targets min(20, 10) = 10 -> 80% ignored -> 2 remaining -> dmg 28
        self.defender.stats['DEF'] = 20
        self.defender.stats['RES'] = 10
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 2)
        self.assertEqual(combat_calcs.compute_damage(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 28)

        # Magic tome, defender DEF=5, RES=25 -> targets min(5, 25) = 5 -> 80% ignored -> 1 remaining -> dmg 29
        self.defender.stats['DEF'] = 5
        self.defender.stats['RES'] = 25
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.tome, self.sword, 'attack', (0, 0)), 1)
        self.assertEqual(combat_calcs.compute_damage(self.attacker, self.defender, self.tome, self.sword, 'attack', (0, 0)), 29)

    def test_zero_resist_tome_does_not_double_dip(self):
        self.attacker.skills.append(make_skill('black_luna', [IgnoreDefense(0.8)]))
        # Luna tome already sets resist_formula = ZERO -> effective resist stays 0, damage stays 30
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.luna_tome, self.sword, 'attack', (0, 0)), 0)
        self.assertEqual(combat_calcs.compute_damage(self.attacker, self.defender, self.luna_tome, self.sword, 'attack', (0, 0)), 30)

    def test_maximum_policy_stacking_luna_and_black_luna(self):
        self.attacker.skills.append(make_skill('luna', [IgnoreDefense(0.5)]))
        self.attacker.skills.append(make_skill('black_luna', [IgnoreDefense(0.8)]))

        # Highest wins: max(0.5, 0.8) = 0.8 (not 1.3 and not 0.9)
        self.defender.stats['DEF'] = 20
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 4)
        self.assertEqual(combat_calcs.compute_damage(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 26)

    def test_preserves_pavise_and_flat_resist_while_piercing_stat_buffs(self):
        self.attacker.skills.append(make_skill('black_luna', [IgnoreDefense(0.8)]))

        # Defender has 10 base DEF + 5 DEF stat buff (e.g. terrain/stance) = 15 stat DEF, plus +3 flat resist (Hero Stance)
        self.defender.stats['DEF'] = 10
        self.defender.skills.append(make_skill('stance', [StatChange([('DEF', 5)]), Resist(3)]))
        # 80% of 15 = 12 ignored -> 3 stat DEF remaining + 3 flat resist = 6 total resist -> dmg = 24
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 6)
        self.assertEqual(combat_calcs.compute_damage(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 24)

        # Pavise (+1000 flat resist) still blocks completely even against 100% pierce
        self.attacker.skills.append(make_skill('full_luna', [IgnoreDefense(1.0)]))
        self.defender.skills.append(make_skill('pavise_proc', [Resist(1000)]))
        self.assertEqual(combat_calcs.compute_damage(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 0)

    def test_negative_defense_and_value_clamping(self):
        self.attacker.skills.append(make_skill('over_pierce', [IgnoreDefense(1.5)]))
        self.defender.stats['DEF'] = 10
        # Clamped to 1.0 -> 0 remaining DEF -> damage = 30 (never exceeds 100% pierce)
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 0)
        self.assertEqual(combat_calcs.compute_damage(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 30)

        # Negative DEF is never reduced toward 0 (would lower attacker's damage)
        self.defender.stats['DEF'] = -4
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), -4)
        self.assertEqual(combat_calcs.compute_damage(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 34)

        # Negative pierce value clamped to 0.0
        self.attacker.skills = [make_skill('neg_pierce', [IgnoreDefense(-0.5)])]
        self.defender.stats['DEF'] = 10
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 10)

        # None / NaN values safely fall back to 0.0 pierce
        none_comp = IgnoreDefense()
        none_comp.value = None
        self.attacker.skills = [make_skill('none_pierce', [none_comp])]
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 10)

        self.attacker.skills = [make_skill('nan_pierce', [DynamicIgnoreDefense("float('nan')")])]
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 10)

    def test_forecast_breakdown_crit_and_assist_consistency(self):
        self.attacker.skills.append(make_skill('black_luna', [IgnoreDefense(0.8)]))
        self.defender.stats['DEF'] = 20

        # Detailed forecast: ATK stays pure (30), RES is reduced (4), MT = 26
        atk = combat_calcs.compute_damage_before_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0))
        res = combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0))
        mt = combat_calcs.compute_damage(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0))
        self.assertEqual(atk, 30)
        self.assertEqual(res, 4)
        self.assertEqual(mt, atk - res)

        # Crit multiplies post-pierce damage: 3 * 26 = 78
        crit_mt = combat_calcs.compute_damage(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0), crit=True)
        self.assertEqual(crit_mt, 78)

        # Assist halves post-pierce damage: 26 // 2 = 13
        assist_mt = combat_calcs.compute_damage(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0), assist=True)
        self.assertEqual(assist_mt, 13)

    def test_dynamic_ignore_defense_and_condition_gating(self):
        self.attacker.skills.append(make_skill('dyn_luna', [DynamicIgnoreDefense("0.8 if mode == 'attack' else 0.5")]))
        self.defender.stats['DEF'] = 20

        # Attack mode -> 80% -> 4 remaining
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 4)
        # Defense mode (counterattack) -> 50% -> 10 remaining
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'defense', (0, 0)), 10)

        # Condition=False disables IgnoreDefense
        self.attacker.skills = [make_skill('cond_luna', [IgnoreDefense(0.8), Condition('False')])]
        ltcache.alter_state()
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 20)

    def test_component_access_and_serialization_round_trip(self):
        from app.engine import skill_component_access as sca

        components = sca.get_skill_components()
        self.assertIsNotNone(components.get('ignore_defense'))
        self.assertIsNotNone(components.get('dynamic_ignore_defense'))

        comp = sca.get_component('ignore_defense')
        self.assertEqual(comp.value, 0.5)
        comp.value = 0.8
        saved = comp.save()
        self.assertEqual(saved, ('ignore_defense', 0.8))
        restored = sca.restore_component(saved)
        self.assertIsInstance(restored, IgnoreDefense)
        self.assertEqual(restored.value, 0.8)

        dyn = sca.get_component('dynamic_ignore_defense')
        dyn.value = "0.8 if mode == 'attack' else 0.5"
        restored_dyn = sca.restore_component(dyn.save())
        self.assertIsInstance(restored_dyn, DynamicIgnoreDefense)
        self.assertEqual(restored_dyn.value, "0.8 if mode == 'attack' else 0.5")

        trf = sca.get_component('target_resist_formula')
        trf.value = 'LOWEST_DEF_RES'
        restored_trf = sca.restore_component(trf.save())
        self.assertIsInstance(restored_trf, TargetResistFormula)
        self.assertEqual(restored_trf.value, 'LOWEST_DEF_RES')

        trfo = sca.get_component('target_resist_formula_override')
        trfo.value = 'MAGIC_DEFENSE'
        restored_trfo = sca.restore_component(trfo.save())
        self.assertIsInstance(restored_trfo, TargetResistFormulaOverride)
        self.assertEqual(restored_trfo.value, 'MAGIC_DEFENSE')

    def test_target_resist_formula_adaptive_with_luna_and_black_luna(self):
        # Direct skill component without needing a ghost item or item_override
        self.attacker.skills.append(make_skill('keen_eye_native', [TargetResistFormula('LOWEST_DEF_RES')]))
        self.attacker.skills.append(make_skill('black_luna', [IgnoreDefense(0.8)]))

        # Physical weapon vs DEF=20, RES=10 -> targets min(20, 10) = 10 -> 80% ignored -> 2 left -> dmg 28
        self.defender.stats['DEF'] = 20
        self.defender.stats['RES'] = 10
        self.assertEqual(combat_calcs.defense(self.attacker, self.defender, self.sword, self.sword), 10)
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 2)
        self.assertEqual(combat_calcs.compute_damage(self.attacker, self.defender, self.sword, self.sword, 'attack', (0, 0)), 28)

        # Magic tome vs DEF=5, RES=25 -> overrides Magic (MAGIC_DEFENSE) -> targets min(5, 25) = 5 -> 80% ignored -> 1 left
        self.defender.stats['DEF'] = 5
        self.defender.stats['RES'] = 25
        self.assertEqual(combat_calcs.defense(self.attacker, self.defender, self.sword, self.tome), 5)
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, self.tome, self.sword, 'attack', (0, 0)), 1)
        self.assertEqual(combat_calcs.compute_damage(self.attacker, self.defender, self.tome, self.sword, 'attack', (0, 0)), 29)

    def test_target_resist_formula_priority_hierarchy(self):
        self.defender.stats['DEF'] = 20
        self.defender.stats['RES'] = 6
        weapon_override_zero = ItemObject(
            'zero_override_weapon', 'zero_override_weapon', '',
            components=ComponentData([Damage(10), ResistFormulaOverride('ZERO')]),
        )

        # 1. Attacker TargetResistFormula overrides weapon's normal Magic (MAGIC_DEFENSE -> DEFENSE)
        self.attacker.skills = [make_skill('force_def', [TargetResistFormula('DEFENSE')])]
        ltcache.alter_state()
        self.assertEqual(combat_calcs.defense(self.attacker, self.defender, self.sword, self.tome), 20)

        # 2. Defender AlternateResistFormula beats Attacker TargetResistFormula
        self.defender.skills = [make_skill('def_uses_res', [SkillAlternateResistFormula('MAGIC_DEFENSE')])]
        ltcache.alter_state()
        self.assertEqual(combat_calcs.defense(self.attacker, self.defender, self.sword, self.sword), 6)

        # 3. Weapon ResistFormulaOverride beats Defender AlternateResistFormula and Attacker TargetResistFormula
        self.assertEqual(combat_calcs.defense(self.attacker, self.defender, self.sword, weapon_override_zero), 0)

        # 4. Attacker TargetResistFormulaOverride beats Weapon ResistFormulaOverride
        self.attacker.skills.append(make_skill('atk_override_def', [TargetResistFormulaOverride('DEFENSE')]))
        ltcache.alter_state()
        self.assertEqual(combat_calcs.defense(self.attacker, self.defender, self.sword, weapon_override_zero), 20)

        # 5. Defender ResistFormulaOverride beats Attacker TargetResistFormulaOverride
        self.defender.skills.append(make_skill('def_override_res', [SkillResistFormulaOverride('MAGIC_DEFENSE')]))
        ltcache.alter_state()
        self.assertEqual(combat_calcs.defense(self.attacker, self.defender, self.sword, weapon_override_zero), 6)

    def test_target_resist_formula_weapon_condition(self):
        self.defender.stats['DEF'] = 20
        self.defender.stats['RES'] = 6
        # Only targets RES when attacking with test_sword (even when another weapon is equipped)
        self.attacker.skills = [
            make_skill('sword_targets_res', [TargetResistFormula('MAGIC_DEFENSE'), Condition("item and item.nid == 'test_sword'")])
        ]
        ltcache.alter_state()
        self.assertEqual(combat_calcs.defense(self.attacker, self.defender, self.sword, self.sword), 6)
        other_sword = make_weapon('other_sword', 10)
        self.assertEqual(combat_calcs.defense(self.attacker, self.defender, self.sword, other_sword), 20)

    def test_item_ignore_defense_and_dynamic_and_max_with_skills(self):
        self.defender.stats['DEF'] = 20
        self.defender.stats['RES'] = 10

        # Physical weapon with 30% pierce: floor(20 * 0.3) = 6 ignored -> 14 left -> dmg 16
        pierce_lance = ItemObject('pierce_lance', 'Pierce Lance', '', components=ComponentData([Damage(10), ItemIgnoreDefense(0.3)]))
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, pierce_lance, self.sword, 'attack', (0, 0)), 14)
        self.assertEqual(combat_calcs.compute_damage(self.attacker, self.defender, pierce_lance, self.sword, 'attack', (0, 0)), 16)

        # Magic weapon with 50% pierce: floor(10 * 0.5) = 5 ignored -> 5 left -> dmg 25
        half_luna_tome = ItemObject('half_luna', 'Half Luna', '', components=ComponentData([Damage(10), Magic(), ItemIgnoreDefense(0.5)]))
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, half_luna_tome, self.sword, 'attack', (0, 0)), 5)
        self.assertEqual(combat_calcs.compute_damage(self.attacker, self.defender, half_luna_tome, self.sword, 'attack', (0, 0)), 25)

        # Skill (0.5) > Item (0.3) -> max = 0.5 -> floor(20 * 0.5) = 10 ignored -> 10 left
        self.attacker.skills = [make_skill('luna', [IgnoreDefense(0.5)])]
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, pierce_lance, self.sword, 'attack', (0, 0)), 10)

        # Item (0.6) > Skill (0.5) -> max = 0.6 -> floor(20 * 0.6) = 12 ignored -> 8 left
        strong_lance = ItemObject('strong_lance', 'Strong Lance', '', components=ComponentData([Damage(10), ItemIgnoreDefense(0.6)]))
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, strong_lance, self.sword, 'attack', (0, 0)), 8)

        # Skill (0.8) > Item (0.6) -> max = 0.8 -> floor(20 * 0.8) = 16 ignored -> 4 left
        self.attacker.skills.append(make_skill('black_luna', [IgnoreDefense(0.8)]))
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, strong_lance, self.sword, 'attack', (0, 0)), 4)

        # Adaptive TargetResistFormula (LOWEST_DEF_RES = 10) + Item (0.3): floor(10 * 0.3) = 3 ignored -> 7 left
        self.attacker.skills = [make_skill('keen_eye', [TargetResistFormula('LOWEST_DEF_RES')])]
        ltcache.alter_state()
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, pierce_lance, self.sword, 'attack', (0, 0)), 7)

        # DynamicIgnoreDefense on item (e.g., 50% vs Armor, 20% otherwise)
        self.attacker.skills = []
        ltcache.alter_state()
        armor_breaker = ItemObject(
            'armor_breaker', 'Armor Breaker', '',
            components=ComponentData([Damage(10), ItemDynamicIgnoreDefense("0.5 if 'Armor' in target.tags else 0.2")]),
        )
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, armor_breaker, self.sword, 'attack', (0, 0)), 16)
        self.defender.tags.add('Armor')
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, armor_breaker, self.sword, 'attack', (0, 0)), 10)

        # None / NaN safeguards on item components
        none_item_comp = ItemIgnoreDefense()
        none_item_comp.value = None
        none_weapon = ItemObject('none_w', 'None', '', components=ComponentData([Damage(10), none_item_comp]))
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, none_weapon, self.sword, 'attack', (0, 0)), 20)
        nan_weapon = ItemObject('nan_w', 'NaN', '', components=ComponentData([Damage(10), ItemDynamicIgnoreDefense("float('nan')")]))
        self.assertEqual(combat_calcs.compute_resist(self.attacker, self.defender, nan_weapon, self.sword, 'attack', (0, 0)), 20)

    def test_item_component_access_and_serialization_round_trip(self):
        from app.engine import item_component_access as ica

        components = ica.get_item_components()
        self.assertIsNotNone(components.get('ignore_defense'))
        self.assertIsNotNone(components.get('dynamic_ignore_defense'))

        comp = ica.get_component('ignore_defense')
        self.assertEqual(comp.value, 0.5)
        comp.value = 0.3
        restored = ica.restore_component(comp.save())
        self.assertIsInstance(restored, ItemIgnoreDefense)
        self.assertEqual(restored.value, 0.3)

        dyn = ica.get_component('dynamic_ignore_defense')
        dyn.value = "0.5 if 'Armor' in target.tags else 0.0"
        restored_dyn = ica.restore_component(dyn.save())
        self.assertIsInstance(restored_dyn, ItemDynamicIgnoreDefense)
        self.assertEqual(restored_dyn.value, "0.5 if 'Armor' in target.tags else 0.0")


if __name__ == '__main__':
    unittest.main()
