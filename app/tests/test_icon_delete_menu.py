import sys
import unittest
from typing import List
from unittest.mock import patch

from app.tests import qt_headless  # noqa: F401 -- before any QApplication

from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QMenu

from app.data.resources.resources import RESOURCES
from app.data.serialization.versions import CURRENT_SERIALIZATION_VERSION
from app.editor import reference_dialogs
from app.editor.icon_editor import icon_tab


class IconDeleteMenuTests(unittest.TestCase):
    '''
    The icon editor deletes an icon sheet from a right-click menu on the sheet
    list or on any of the sheet's icons, as well as with the Delete key, and
    the sheet list keeps up with a deletion made from the icon grid
    '''
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def setUp(self):
        # Deleting a sheet the project uses asks for confirmation in a modal dialog
        dialog_patch = patch.object(reference_dialogs.DeletionDialog, 'inform', return_value=True)
        dialog_patch.start()
        self.addCleanup(dialog_patch.stop)
        RESOURCES.load('default.ltproj', CURRENT_SERIALIZATION_VERSION)

    def open_menu(self, view, pos: QPoint) -> List[str]:
        '''Requests view's context menu at pos, returning its actions' labels and keeping the menu'''
        menus: List[QMenu] = []
        with patch.object(QMenu, 'popup', lambda menu, _pos: menus.append(menu)):
            view.customContextMenuRequested.emit(pos)
        self.menu = menus[0] if menus else None
        return [action.text() for action in self.menu.actions()] if self.menu else []

    def trigger(self, label: str):
        next(action for action in self.menu.actions() if action.text() == label).trigger()

    def sheet_list(self, tab) -> List[str]:
        return [tab.icon_sheet_list.item(i).text() for i in range(tab.icon_sheet_list.count())]

    def test_sheet_list_menu_deletes_sheet(self):
        tab = icon_tab.Icon16Database.create()
        sheet = RESOURCES.icons16[0].nid
        pos = tab.icon_sheet_list.visualItemRect(tab.icon_sheet_list.item(0)).center()
        self.assertEqual(self.open_menu(tab.icon_sheet_list, pos), ['Delete Icon Sheet'])
        self.trigger('Delete Icon Sheet')
        self.assertNotIn(sheet, RESOURCES.icons16.keys())
        self.assertNotIn(sheet, self.sheet_list(tab))

    def test_icon_grid_menu_deletes_sheet(self):
        tab = icon_tab.Icon16Database.create()
        tab.resize(800, 600)
        index = tab.model.index(0, 0)
        sheet = tab.full_model.sub_data[tab.model.mapToSource(index).row()].parent_nid
        self.assertEqual(self.open_menu(tab.view, tab.view.visualRect(index).center()), ['Delete Icon Sheet'])
        self.trigger('Delete Icon Sheet')
        self.assertNotIn(sheet, RESOURCES.icons16.keys())
        self.assertNotIn(sheet, [icon.parent_nid for icon in tab.full_model.sub_data])
        self.assertNotIn(sheet, self.sheet_list(tab))

    def test_delete_key_on_icon_grid_updates_sheet_list(self):
        tab = icon_tab.Icon16Database.create()
        index = tab.model.index(0, 0)
        sheet = tab.full_model.sub_data[tab.model.mapToSource(index).row()].parent_nid
        tab.view.setCurrentIndex(index)
        QTest.keyClick(tab.view, Qt.Key_Delete)
        self.assertNotIn(sheet, RESOURCES.icons16.keys())
        self.assertNotIn(sheet, self.sheet_list(tab))

    def test_map_icon_menu(self):
        tab = icon_tab.MapIconDatabase.create()
        tab.resize(800, 600)
        index = tab.model.index(0, 0)
        icon = tab.full_model.sub_data[tab.model.mapToSource(index).row()].nid
        self.assertEqual(self.open_menu(tab.view, tab.view.visualRect(index).center()), ['Delete Map Icon'])
        self.trigger('Delete Map Icon')
        self.assertNotIn(icon, RESOURCES.map_icons.keys())

    def test_no_menu_off_any_item(self):
        tab = icon_tab.Icon32Database.create()
        self.assertEqual(self.open_menu(tab.view, QPoint(-5, -5)), [])


if __name__ == '__main__':
    unittest.main()
