from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.data.database.ui_presets import BUILTIN_PRESETS
from app.extensions.custom_gui import Dialog

_TEMPLATE_META: List[Tuple[str, str, str, str]] = [
    # Map HUD
    ('Unit Info (Minimug)', 'Map HUD', 'Unit Info Box', 'Corner minimug card showing unit name, HP bar, and portrait.'),
    ('Tile Info', 'Map HUD', 'Tile Info Box', 'Corner terrain panel displaying DEF, AVO, and destructible tile HP.'),
    ('Objective Info', 'Map HUD', 'Objective Box', 'Compact chapter goal box pinned to the top corner of the map.'),
    # Info Menu
    ('Info Menu Shell (384×240)', 'Info Menu', 'Info Menu Frame (Shell)', 'Outer frame with portrait, unit summary, header logo, and page container.'),
    ('Info Page: Stats (Repeater)', 'Info Menu', 'Info Page - Personal Stats', 'Two-column stat list driven by a Repeater with stat colors.'),
    ('Info Page: Equipment (Slot)', 'Info Menu', 'Info Page - Equipment', 'Equipped weapons and combat stats page using the native equipment slot.'),
    ('Info Page: Supports & WEXP (Slot)', 'Info Menu', 'Info Page - Supports & Weapon Ranks', 'Weapon experience bars and support partners page.'),
    ('Info Page: Skills (DXD)', 'Info Menu', 'Info Page - Skills', 'Categorized unique, class, status, and personal skills page.'),
    # Combat & Progression
    ('Attack Forecast (Compact)', 'Combat & Growth', 'Attack Forecast', 'Pre-battle combat comparison panel (HP, Mt, Hit, Crit).'),
    ('Item Description (Ornate)', 'Combat & Growth', 'Item Description Panel', 'Ornate weapon/item stats and description card.'),
    ('Level Up (Responsive)', 'Combat & Growth', 'Level Up Screen', 'Stat gains presentation panel when a unit levels up.'),
    ('Skill Swap (DXD)', 'Combat & Growth', 'Skill Swap Dialog', 'Modal dialog for replacing an equipped skill when full.'),
    ('Promotion Choice (DXD)', 'Combat & Growth', 'Promotion Choice Screen', 'Class promotion picker with animated preview and bonus stats.'),
    # Prep & Base
    ('Prep Main (Radial Menu)', 'Prep & Base', 'Prep - Main Menu', 'Radial preparations menu (Fight, Units, Inventory, Save, etc.).'),
    ('Prep Pick Units (Responsive)', 'Prep & Base', 'Prep - Pick Units', 'Unit deployment roster with selected unit items and fatigue card.'),
    ('Prep Manage (Responsive)', 'Prep & Base', 'Prep - Manage Units', 'Party inventory overview, quick actions, and party funds.'),
    ('Base Main (Responsive)', 'Prep & Base', 'Base - Main Menu', 'Base camp command menu with gold display.'),
    ('Base Skills Manage (DXD)', 'Prep & Base', 'Base - Skills Manager', 'Equip and unequip personal skills between chapters.'),
    ('Trade (Responsive)', 'Prep & Base', 'Trade Screen', 'Side-by-side unit item trading screen with portraits.'),
    # Status & Flow Screens
    ('Objective Menu (Responsive)', 'Status & Flow', 'Status / Objective Menu', 'Full chapter overview with win/loss conditions, unit counts, and leader.'),
    ('Title Start (Responsive)', 'Status & Flow', 'Title - Press Start', 'Opening title screen banner and press-start prompt.'),
    ('Title Main (Responsive)', 'Status & Flow', 'Title - Main Menu', 'New Game / Continue / Extras main title menu.'),
    ('Chapter Title (Responsive)', 'Status & Flow', 'Chapter Title Card', 'Cinematic chapter title banner between maps.'),
    ('Game Over (Responsive)', 'Status & Flow', 'Game Over Screen', 'Defeat overlay screen.'),
    ('Victory (Responsive)', 'Status & Flow', 'Victory Screen', 'Post-chapter clear summary with turns and MVP.'),
    # Custom & Examples
    ('Custom Menu (Interactive)', 'Custom & Examples', 'Interactive Custom Menu', 'Standalone menu opened via events with buttons and actions.'),
    ('Ornate Banner (Example)', 'Custom & Examples', 'Ornate Banner Overlay', 'Decorative example banner showing ornate gems and text tags.'),
]

_CATEGORIES: List[str] = [
    'All Templates',
    'Map HUD',
    'Info Menu',
    'Combat & Growth',
    'Prep & Base',
    'Status & Flow',
    'Custom & Examples',
]


class TemplateBrowserDialog(Dialog):
    """Categorized, searchable template browser using LT's native Dialog frame."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle('Add UI Screen from Template')
        self.resize(640, 440)
        self.selected_preset: Optional[str] = None

        self._entries: List[Tuple[str, str, str, str]] = []
        meta_by_key: Dict[str, Tuple[str, str, str, str]] = {m[0]: m for m in _TEMPLATE_META}
        for key in BUILTIN_PRESETS.keys():
            if key in meta_by_key:
                self._entries.append(meta_by_key[key])
            else:
                self._entries.append((key, 'Custom & Examples', key, 'Built-in UI screen template.'))

        root = QVBoxLayout(self)

        intro = QLabel(
            'Choose a built-in screen to customize. Adding a template creates an editable copy in your project; '
            'deleting it restores the engine default.',
            self,
        )
        intro.setWordWrap(True)
        root.addWidget(intro)

        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText('Filter templates...')
        self.search_edit.textChanged.connect(self._populate)
        root.addWidget(self.search_edit)

        body = QHBoxLayout()
        self.cat_list = QListWidget(self)
        self.cat_list.setFixedWidth(155)
        for cat in _CATEGORIES:
            self.cat_list.addItem(cat)
        self.cat_list.setCurrentRow(0)
        self.cat_list.currentRowChanged.connect(lambda _r: self._populate())
        body.addWidget(self.cat_list)

        right = QVBoxLayout()
        self.tpl_list = QListWidget(self)
        self.tpl_list.itemDoubleClicked.connect(lambda _it: self._accept_current())
        self.tpl_list.currentItemChanged.connect(self._on_template_changed)
        right.addWidget(self.tpl_list, 1)

        desc_group = QGroupBox('Description', self)
        desc_lay = QVBoxLayout(desc_group)
        self.desc_box = QLabel('', desc_group)
        self.desc_box.setWordWrap(True)
        desc_lay.addWidget(self.desc_box)
        right.addWidget(desc_group)

        body.addLayout(right, 1)
        root.addLayout(body, 1)

        self.buttonbox.accepted.disconnect()
        self.buttonbox.accepted.connect(self._accept_current)
        root.addWidget(self.buttonbox)

        self._populate()
        self.search_edit.setFocus()

    def _populate(self) -> None:
        cat_item = self.cat_list.currentItem()
        active_cat = cat_item.text() if cat_item is not None else 'All Templates'
        query = self.search_edit.text().strip().lower()

        self.tpl_list.clear()
        for key, cat, title, desc in self._entries:
            if active_cat != 'All Templates' and cat != active_cat:
                continue
            if query and query not in f'{key} {cat} {title} {desc}'.lower():
                continue
            item = QListWidgetItem(f'{title}  [{cat}]' if active_cat == 'All Templates' else title)
            item.setData(Qt.UserRole, (key, title, desc))
            self.tpl_list.addItem(item)

        ok_btn = self.buttonbox.button(self.buttonbox.Ok)
        if self.tpl_list.count() > 0:
            self.tpl_list.setCurrentRow(0)
            if ok_btn is not None:
                ok_btn.setEnabled(True)
        else:
            self.desc_box.setText('No templates match your search.')
            if ok_btn is not None:
                ok_btn.setEnabled(False)

    def _on_template_changed(self, current: Optional[QListWidgetItem], _prev) -> None:
        if current is None:
            return
        _key, title, desc = current.data(Qt.UserRole)
        self.desc_box.setText(f'<b>{title}</b><br>{desc}')

    def _accept_current(self) -> None:
        item = self.tpl_list.currentItem()
        if item is None:
            return
        self.selected_preset = item.data(Qt.UserRole)[0]
        self.accept()
