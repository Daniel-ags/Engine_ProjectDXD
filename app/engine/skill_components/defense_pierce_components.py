import logging
import math

from app.data.database.components import ComponentType
from app.data.database.skill_components import SkillComponent, SkillTags
from app.utilities import utils


class IgnoreDefense(SkillComponent):
    nid = 'ignore_defense'
    desc = "Ignores a fraction of the target's defensive stat (e.g. 0.5 = 50%, 0.8 = 80%). Respects DEF/RES and adaptive defense formulas."
    tag = SkillTags.COMBAT

    expose = ComponentType.Float
    value = 0.5

    def ignore_defense(self, unit, item, target, item2, mode, attack_info, base_value) -> float:
        if self.value is None:
            return 0.0
        val = float(self.value)
        if math.isnan(val):
            return 0.0
        return utils.clamp(val, 0.0, 1.0)


class DynamicIgnoreDefense(SkillComponent):
    nid = 'dynamic_ignore_defense'
    desc = "Ignores a fraction of the target's defensive stat solved dynamically via Python expression (0.0 to 1.0)."
    tag = SkillTags.DYNAMIC

    expose = ComponentType.String
    value = '0.5'

    def ignore_defense(self, unit, item, target, item2, mode, attack_info, base_value) -> float:
        from app.engine import evaluate
        try:
            local_args = {
                'item': item,
                'item2': item2,
                'mode': mode,
                'skill': self.skill,
                'attack_info': attack_info,
                'base_value': base_value,
            }
            val = float(evaluate.evaluate(self.value, unit, target, unit.position, local_args))
            if math.isnan(val):
                return 0.0
            return utils.clamp(val, 0.0, 1.0)
        except Exception as e:
            logging.error("Couldn't evaluate %s conditional (%s)", self.value, e)
            return 0.0


class TargetResistFormula(SkillComponent):
    nid = 'target_resist_formula'
    desc = "Unit's attacks use a different resist formula against targets (e.g. LOWEST_DEF_RES). Overrides normal weapon resist formulas like Magic."
    tag = SkillTags.FORMULA

    expose = ComponentType.Equation
    value = 'DEFENSE'

    def target_resist_formula(self, unit, item):
        return self.value


class TargetResistFormulaOverride(SkillComponent):
    nid = 'target_resist_formula_override'
    desc = "Unit's attacks use a different resist formula against targets. Overrides weapon resist formula overrides."
    tag = SkillTags.FORMULA

    expose = ComponentType.Equation
    value = 'DEFENSE'

    def target_resist_formula_override(self, unit, item):
        return self.value

