from PyQt5.QtWidgets import QItemDelegate
from PyQt5.QtCore import Qt

from app.utilities import str_utils
from app.data.database.database import DB
from app.data.resources.resources import RESOURCES

from app.extensions.custom_gui import ComboBox, DeletionTab
from app.extensions.list_models import MultiAttrListModel, DefaultMultiAttrListModel

from app.editor.edit_history import HISTORY
from app.editor.recorded_list_dialog import RecordedListDialog
from app.data.database.database_types import DatabaseType as DType
from app.data.database.weapons import WeaponRank
from app.editor import reference_dialogs
from app.editor.custom_widgets import ObjBox
from app.utilities.data import Data

class WeaponRankMultiModel(MultiAttrListModel):
    def delete(self, idx):
        element = DB.weapon_ranks[idx]
        # A class's weapon experience cap names a rank by its requirement, not by nid
        affected_classes = [klass for klass in DB.classes if
                            any([wexp_gain.cap == element.requirement for wexp_gain in klass.wexp_gain.values()])]
        extra_tabs = []
        if affected_classes:
            from app.editor.class_editor.class_model import ClassModel
            msg = "Deleting WeaponRank <b>%s</b> would modify these classes." % element.rank
            extra_tabs.append(DeletionTab(affected_classes, ClassModel, msg, "Classes"))

        def swap_caps(swap_nid):
            swap = DB.weapon_ranks.get(swap_nid)
            with HISTORY.modifying([(klass, DB.classes) for klass in affected_classes]):
                for klass in affected_classes:
                    for wexp_gain in klass.wexp_gain.values():
                        if wexp_gain.cap == element.requirement:
                            wexp_gain.cap = swap.requirement

        others = Data([rank for rank in DB.weapon_ranks if rank is not element])
        with HISTORY.change_set('Delete %s' % element.rank):
            if reference_dialogs.check_delete(DType.WEAPON_RANKS, element.rank, 'Weapon Rank', self.window,
                                              lambda: ObjBox("Rank", reference_dialogs.NidListModel, lambda: others, self.window),
                                              extra_tabs=extra_tabs, on_swap=swap_caps):
                RESOURCES.fonts.ui_assignments.pop(f'weapon_rank_{element.rank}', None)
                super().delete(idx)

    def create_new(self):
        nids = DB.weapon_ranks.keys()
        nid = str_utils.get_next_name("Rank", nids)
        new_weapon_rank = WeaponRank(nid, 1)
        DB.weapon_ranks.append(new_weapon_rank)
        return new_weapon_rank

    def on_attr_changed(self, data, attr, old_value, new_value):
        if attr == 'rank':
            self._data.update_nid(data, new_value)
            old_role = f'weapon_rank_{old_value}'
            if old_role in RESOURCES.fonts.ui_assignments:
                RESOURCES.fonts.ui_assignments[f'weapon_rank_{new_value}'] = RESOURCES.fonts.ui_assignments.pop(old_role)
            HISTORY.rewrite(DType.WEAPON_RANKS, old_value, new_value)
        elif attr == 'requirement':
            with HISTORY.modifying([(klass, DB.classes) for klass in DB.classes]):
                # With the caps that name it, as one undo step
                data.requirement = new_value
                for klass in DB.classes.values():
                    for weapon_type, wexp_gain in klass.wexp_gain.items():
                        if wexp_gain.cap == old_value:
                            wexp_gain.cap = new_value

class RankDialog(RecordedListDialog):
    @classmethod
    def create(cls):
        def deletion_func(model, index):
            return model.rowCount() > 1

        return cls(DB.weapon_ranks, "Weapon Rank",
                   ("rank", "requirement"),
                   WeaponRankMultiModel, (deletion_func, None, None))

class WexpGainDelegate(QItemDelegate):
    bool_column = 0
    weapon_type_column = 1
    rank_columns = (2, 3)

    def createEditor(self, parent, option, index):
        if index.column() in self.rank_columns:
            editor = ComboBox(parent)
            editor.setEditable(True)
            editor.addItem('0')
            for rank in DB.weapon_ranks:
                editor.addItem(rank.rank)
            return editor
        else:
            return None

class WexpGainMultiAttrModel(DefaultMultiAttrListModel):
    def rowCount(self, parent=None):
        return len(DB.weapons)

    def data(self, index, role):
        if not index.isValid():
            return None
        if index.column() in self.checked_columns:
            if role == Qt.CheckStateRole:
                weapon_key = DB.weapons.keys()[index.row()]
                data = self._data.get(weapon_key, DB.weapons.default(DB))
                attr = self._headers[index.column()]
                val = getattr(data, attr)
                return Qt.Checked if bool(val) else Qt.Unchecked
            else:
                return None
        elif role == Qt.DisplayRole or role == Qt.EditRole:
            weapon_key = DB.weapons.keys()[index.row()]
            data = self._data.get(weapon_key, DB.weapons.default(DB))
            attr = self._headers[index.column()]
            if attr == 'nid':
                return weapon_key
            elif attr == 'cap':
                cap = getattr(data, attr)
                if cap is None:
                    return DB.weapon_ranks.get_highest_rank().requirement
                return cap
            else:
                return getattr(data, attr)
        return None

    def setData(self, index, value, role):
        if not index.isValid():
            return False
        weapon_key = DB.weapons.keys()[index.row()]
        data = self._data.get(weapon_key)
        if not data:
            self._data[weapon_key] = DB.weapons.default(DB)
            data = self._data[weapon_key]
        attr = self._headers[index.column()]

        current_value = getattr(data, attr)
        if attr in ('wexp_gain', 'cap'):
            if value in DB.weapon_ranks:
                value = DB.weapon_ranks.get(value).requirement
            elif str_utils.is_int(value):
                value = int(value)
            else:
                value = 0
            setattr(data, attr, value)
            if attr == 'wexp_gain':
                usable = getattr(data, 'usable')
                if value > 0 and not usable:
                    self.on_attr_changed(data, 'usable', usable, True)
                    setattr(data, 'usable', True)
            self.on_attr_changed(data, attr, current_value, value)
            setattr(data, attr, value)
        elif attr == 'usable':
            self.on_attr_changed(data, 'usable', current_value, value)
            if value == Qt.Checked:
                setattr(data, 'usable', True)
            else:
                setattr(data, 'usable', False)
        self.dataChanged.emit(index, index)
        return True
