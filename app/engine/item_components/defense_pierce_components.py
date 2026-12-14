import logging
import math

from app.data.database.components import ComponentType
from app.data.database.item_components import ItemComponent, ItemTags
from app.utilities import utils


class IgnoreDefense(ItemComponent):
    nid = 'ignore_defense'
    desc = "Ignores a fraction of the target's defensive stat (e.g. 0.3 = 30%, 0.5 = 50%). Respects DEF/RES and adaptive defense formulas."
    tag = ItemTags.EXTRA

    expose = ComponentType.Float
    value = 0.5

    def ignore_defense(self, unit, item, target, item2, mode, attack_info, base_value) -> float:
        if self.value is None:
            return 0.0
        val = float(self.value)
        if math.isnan(val):
            return 0.0
        return utils.clamp(val, 0.0, 1.0)


class DynamicIgnoreDefense(ItemComponent):
    nid = 'dynamic_ignore_defense'
    desc = "Ignores a fraction of the target's defensive stat solved dynamically via Python expression (0.0 to 1.0)."
    tag = ItemTags.EXTRA

    expose = ComponentType.String
    value = '0.5'

    def ignore_defense(self, unit, item, target, item2, mode, attack_info, base_value) -> float:
        from app.engine import evaluate
        try:
            local_args = {
                'item': item,
                'item2': item2,
                'mode': mode,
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
