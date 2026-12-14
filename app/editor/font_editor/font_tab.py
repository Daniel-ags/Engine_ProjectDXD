import logging
import os
from typing import Optional

import pygame

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QScrollArea, QGridLayout, QLineEdit,
    QSplitter, QListWidget, QListWidgetItem, QTabWidget
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage, QPixmap

from app.data.database.database import DB
from app.data.resources.resources import RESOURCES
from app.data.resources.fonts import (
    DEFAULT_FONT_ASSIGNMENTS, get_default_font_for_role, get_default_color_for_role
)
from app.editor.base_database_gui import DatabaseTab
from app.editor.data_editor import SingleResourceEditor
from app.editor.edit_history import HISTORY
from app.editor.font_editor import font_model, font_properties
from app.editor.font_editor.palette_tab import PaletteEditorWidget
from app.engine.bmpfont import BmpFont
from app.engine import engine
from app.extensions.custom_gui import ComboBox


FONT_ROLE_CATEGORIES = [
    ('global', "Core & Fallbacks"),
    ('story', "Dialogue & Story"),
    ('menu', "Menus & Navigation"),
    ('status', "Unit Status & Stats"),
    ('combat', "Combat HUD"),
    ('progression', "Progression"),
    ('postgame', "Records & Credits"),
]

def get_ui_font_roles(db=None) -> list[tuple[str, str, str, str]]:
    """
    Returns the game interface roles (role_key, label_text, sample_text, cat_key).
    Reads weapon ranks dynamically from the database (DB.weapon_ranks),
    allowing for individual customization of any rank defined within the project.
    """
    roles = [
        # 1. Global & System
        ('text', "General UI & Base Text", "Iron Sword  Mt 5  Hit 90", 'global'),
        ('narrow', "Condensed / Narrow Text", "Vulnerary (3/3)  Longsword", 'global'),
        ('small', "Small Labels & Indicators", "Def +2  Avo +10  Cost 1", 'global'),
        ('system_debug', "FPS Counter & Diagnostics", "FPS: 60 (Min: 58)  Speed: 1x", 'global'),

        # 2. Narrative & Dialogues
        ('convo', "Main Dialogue", "Shall we head into battle, commander?", 'story'),
        ('convo_bold', "Emphasized Dialogue (<b>)", "Stand back! This is dangerous!", 'story'),
        ('convo_italic', "Thoughts & Narration (<i>)", "(Could this be the legendary blade...?)", 'story'),
        ('convo_narrow', "Compact Dialogue", "We must reach the fortress before nightfall!", 'story'),
        ('chapter_title', "Chapter Title Ribbon", "Chapter 1: Maiden of the Plains", 'story'),

        # 3. Menus & Navigation
        ('ui_choice', "Action & Command Menus", "Attack   Item   Trade   Wait", 'menu'),
        ('ui_prep', "Battle Preparation Screens", "Manage Items   Check Map   Fight!", 'menu'),
        ('ui_save_load', "Save / Load Slots", "File 1: Ch 4  Turn 12  Gold 5400G", 'menu'),

        # 4. Unit Info & Stats
        ('ui_info', "Status & Profile Screen", "STR 14   MAG 8   SKL 16   SPD 15", 'status'),
        ('ui_stat_buff', "Stat Buffs & Bonuses (+)", "+3 SPD   +5 HIT   +2 ATK", 'status'),
        ('ui_stat_debuff', "Stat Debuffs & Penalties (-)", "-2 DEF   -4 ATK   -3 AVO", 'status'),
        ('ui_weapon_rank', "Weapon Mastery Ranks (Default)", "S   A   B   C   D   E", 'status'),
    ]

    # Dynamic discovery of Weapon Ranks
    target_db = db or DB
    weapon_ranks = target_db.weapon_ranks if target_db else []
    for wr in weapon_ranks:
        rank_name = wr.nid or wr.rank
        roles.append((
            f'weapon_rank_{rank_name}',
            f"Weapon Rank ({rank_name})",
            f"Rank {rank_name}",
            'status'
        ))

    roles.extend([
        ('ui_help', "Tooltips & Help Boxes", "Effective against cavalry and armored units.", 'status'),

        # 5. Combat & Battle HUD
        ('ui_combat', "Combat Forecast HUD", "Atk 24   Hit 85%   Crit 12%   AS 14", 'combat'),
        ('combat_numbers', "Battle Hit, Damage & Crit", "32 / 45   Dmg 14   Hit 95", 'combat'),
        ('combat_multiplier_2', "Attack Multiplier (x2)", "x2", 'combat'),
        ('combat_multiplier_3', "Attack Multiplier (x3)", "x3", 'combat'),
        ('combat_multiplier_4', "Attack Multiplier (x4)", "x4", 'combat'),
        ('combat_multiplier_5', "Attack Multiplier (x5+)", "x5", 'combat'),
        ('health_bar', "Overhead Health Bars", "HP 28 / 28   Guard 100%", 'combat'),

        # 6. Progression, Promotion & Banners
        ('ui_level_up', "Level Up Screen", "Level 12 Paladin   EXP 100", 'progression'),
        ('ui_level_up_bonus', "Level Up Stat Ticks (+1)", "+1 HP   +1 STR   +1 SPD", 'progression'),
        ('ui_promo', "Promotion & Class Change", "Promote to Hero?  Gain Sol & Axes", 'progression'),
        ('ui_banner', "Alerts & Notifications", "Learned Skill: Adept!   Item: Silver Bow", 'progression'),

        # 7. Post-Game, Records & Credits
        ('ui_record_book', "Hall of Fame & Record Book", "Overall MVP: Ephraim   Total Turns: 84", 'postgame'),
        ('ui_victory', "Chapter Victory Summary", "Chapter Complete!   Cleared in 8 Turns", 'postgame'),
        ('ui_credits_title', "Credits Department Titles", "Lead Designer & Programmer", 'postgame'),
        ('ui_credits_body', "Credits Staff Roll & Thanks", "Special Thanks to the Lex Talionis Community", 'postgame'),
    ])
    return roles


class FontAssignmentsWidget(QWidget):
    """Font Editor tab: allows you to choose which font and palette each part of the game uses."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.window = parent
        self._combos: dict[str, ComboBox] = {}
        self._color_combos: dict[str, ComboBox] = {}
        self._previews: dict[str, QLabel] = {}
        self._role_widgets: dict[str, tuple] = {}
        self._bmp_cache: dict[str, BmpFont] = {}
        self._current_category: str = 'all'

        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(main_layout)

        self.splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(self.splitter)

        # Left Panel: Search filter, categories and reset actions
        self.left_frame = QWidget()
        left_layout = QVBoxLayout()
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.left_frame.setLayout(left_layout)

        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Filter roles...")
        self._search_input.textChanged.connect(self._on_search_changed)
        left_layout.addWidget(self._search_input)

        self.category_list = QListWidget()
        all_item = QListWidgetItem("All Roles")
        all_item.setData(Qt.UserRole, 'all')
        self.category_list.addItem(all_item)
        for cat_key, cat_title in FONT_ROLE_CATEGORIES:
            item = QListWidgetItem(cat_title)
            item.setData(Qt.UserRole, cat_key)
            self.category_list.addItem(item)
        self.category_list.setCurrentRow(0)
        self.category_list.currentRowChanged.connect(self._on_category_changed)
        left_layout.addWidget(self.category_list, 1)

        self.reset_cat_btn = QPushButton("Reset Category")
        self.reset_cat_btn.setEnabled(False)
        self.reset_cat_btn.clicked.connect(self._on_reset_active_category)
        left_layout.addWidget(self.reset_cat_btn)

        self.reset_all_btn = QPushButton("Reset All to Defaults")
        self.reset_all_btn.clicked.connect(self._reset_defaults)
        left_layout.addWidget(self.reset_all_btn)

        self.splitter.addWidget(self.left_frame)

        # Right Panel: Font and Palette assignment grid
        self.right_frame = QWidget()
        right_layout = QVBoxLayout()
        self.right_frame.setLayout(right_layout)

        self.category_title_label = QLabel("All Roles")
        self.category_title_label.setStyleSheet("font-weight: bold;")
        right_layout.addWidget(self.category_title_label)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._scroll_container = QWidget()
        self._grid = QGridLayout()
        self._grid.setAlignment(Qt.AlignTop)
        self._grid.setColumnStretch(0, 0)
        self._grid.setColumnStretch(1, 0)
        self._grid.setColumnStretch(2, 0)
        self._grid.setColumnStretch(3, 1)
        self._scroll_container.setLayout(self._grid)

        scroll.setWidget(self._scroll_container)
        right_layout.addWidget(scroll, 1)

        self.splitter.addWidget(self.right_frame)
        self.splitter.setSizes([180, 560])

    def _populate_grid(self):
        # Clear previous widgets if rebuilding
        while self._grid.count():
            item = self._grid.takeAt(0)
            w = item.widget() if item else None
            if w:
                w.setParent(None)
                w.deleteLater()
        self._combos.clear()
        self._color_combos.clear()
        self._previews.clear()
        self._role_widgets.clear()

        # Grid column headers
        h_role = QLabel("Role")
        h_role.setFixedWidth(180)
        h_font = QLabel("Font")
        h_font.setFixedWidth(130)
        h_color = QLabel("Palette / Color")
        h_color.setFixedWidth(130)
        h_prev = QLabel("Sample Preview")

        self._grid.addWidget(h_role, 0, 0)
        self._grid.addWidget(h_font, 0, 1)
        self._grid.addWidget(h_color, 0, 2)
        self._grid.addWidget(h_prev, 0, 3)

        roles = get_ui_font_roles()
        for row_idx, (role_key, label_text, sample_text, cat_key) in enumerate(roles, start=1):
            lbl = QLabel(label_text)
            lbl.setToolTip(f"Engine role: FONT['{role_key}']")
            lbl.setFixedWidth(180)

            font_combo = ComboBox()
            font_combo.setFixedWidth(130)
            font_combo.activated[str].connect(lambda val, rk=role_key: self._on_font_changed(rk, val))
            self._combos[role_key] = font_combo

            color_combo = ComboBox()
            color_combo.setFixedWidth(130)
            color_combo.activated[str].connect(lambda val, rk=role_key: self._on_color_changed(rk, val))
            self._color_combos[role_key] = color_combo

            preview_lbl = QLabel()
            preview_lbl.setMinimumHeight(32)
            preview_lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            preview_lbl.setStyleSheet("border: 1px solid #333; padding-left: 4px;")
            preview_lbl.setProperty("sample_text", sample_text)
            self._previews[role_key] = preview_lbl

            self._grid.addWidget(lbl, row_idx, 0)
            self._grid.addWidget(font_combo, row_idx, 1)
            self._grid.addWidget(color_combo, row_idx, 2)
            self._grid.addWidget(preview_lbl, row_idx, 3)

            self._role_widgets[role_key] = (lbl, font_combo, color_combo, preview_lbl, cat_key, label_text)

    def _on_category_changed(self, row: int):
        item = self.category_list.item(row)
        if not item:
            return
        self._current_category = item.data(Qt.UserRole) or 'all'
        self.category_title_label.setText(item.text())
        if self._current_category == 'all':
            self.reset_cat_btn.setText("Reset Category")
            self.reset_cat_btn.setEnabled(False)
        else:
            self.reset_cat_btn.setText(f"Reset {item.text()}")
            self.reset_cat_btn.setEnabled(True)
        self._update_visibility()

    def _on_search_changed(self, _):
        self._update_visibility()

    def _update_visibility(self):
        query = self._search_input.text().strip().lower()
        active_cat = self._current_category

        for role_key, (lbl, font_combo, color_combo, preview_lbl, cat_key, label_text) in self._role_widgets.items():
            cat_match = (active_cat == 'all' or cat_key == active_cat)
            text_match = (not query) or (query in role_key.lower()) or (query in label_text.lower())
            visible = cat_match and text_match
            lbl.setVisible(visible)
            font_combo.setVisible(visible)
            color_combo.setVisible(visible)
            preview_lbl.setVisible(visible)

    def _on_reset_active_category(self):
        if self._current_category and self._current_category != 'all':
            self._reset_category(self._current_category)

    def refresh_fonts(self):
        self._bmp_cache.clear()
        current_role_keys = set(self._combos.keys())
        expected_roles = get_ui_font_roles()
        expected_role_keys = {rk for rk, _, _, _ in expected_roles}
        if current_role_keys != expected_role_keys:
            self._populate_grid()
            self._update_visibility()

        font_nids = [f.nid for f in RESOURCES.fonts]
        assignments = RESOURCES.fonts.ui_assignments

        for role_key in self._combos:
            font_combo = self._combos[role_key]
            color_combo = self._color_combos[role_key]

            font_combo.blockSignals(True)
            font_combo.clear()
            for fnid in font_nids:
                font_combo.addItem(fnid)

            raw = assignments.get(role_key)
            if isinstance(raw, dict):
                assigned_font = raw.get('font', get_default_font_for_role(role_key))
                assigned_color = raw.get('color', get_default_color_for_role(role_key))
            elif isinstance(raw, (list, tuple)) and len(raw) >= 2:
                assigned_font, assigned_color = raw[0], raw[1]
            elif isinstance(raw, str):
                assigned_font = raw
                assigned_color = get_default_color_for_role(role_key)
            else:
                assigned_font = get_default_font_for_role(role_key)
                assigned_color = get_default_color_for_role(role_key)

            if assigned_font not in font_nids and font_nids:
                default_target = get_default_font_for_role(role_key)
                assigned_font = default_target if default_target in font_nids else ('text' if 'text' in font_nids else font_nids[0])

            idx = font_combo.findText(assigned_font)
            if idx >= 0:
                font_combo.setCurrentIndex(idx)
            font_combo.blockSignals(False)

            # Populate color ComboBox with palettes from selected font
            font_prefab = RESOURCES.fonts.get(assigned_font)
            palettes = list(font_prefab.palettes.keys()) if font_prefab and font_prefab.palettes else ['white']
            color_combo.blockSignals(True)
            color_combo.clear()
            for p in palettes:
                color_combo.addItem(p)

            if assigned_color not in palettes:
                assigned_color = font_prefab.default_color if font_prefab and font_prefab.default_color in palettes else palettes[0]

            c_idx = color_combo.findText(assigned_color)
            if c_idx >= 0:
                color_combo.setCurrentIndex(c_idx)
            color_combo.blockSignals(False)

            self._update_role_preview(role_key, assigned_font, assigned_color)

    def _on_font_changed(self, role_key: str, font_nid: str):
        if not font_nid:
            return
        font_prefab = RESOURCES.fonts.get(font_nid)
        palettes = list(font_prefab.palettes.keys()) if font_prefab and font_prefab.palettes else ['white']

        color_combo = self._color_combos.get(role_key)
        if color_combo:
            color_combo.blockSignals(True)
            cur_color = color_combo.currentText()
            color_combo.clear()
            for p in palettes:
                color_combo.addItem(p)

            if cur_color in palettes:
                chosen_color = cur_color
            elif font_prefab and font_prefab.default_color in palettes:
                chosen_color = font_prefab.default_color
            else:
                chosen_color = palettes[0]

            idx = color_combo.findText(chosen_color)
            if idx >= 0:
                color_combo.setCurrentIndex(idx)
            color_combo.blockSignals(False)
        else:
            chosen_color = 'white'

        RESOURCES.fonts.ui_assignments[role_key] = {'font': font_nid, 'color': chosen_color}
        HISTORY.commit(f"Assign font for '{role_key}'", origin=self.window)
        self._update_role_preview(role_key, font_nid, chosen_color)

    def _on_color_changed(self, role_key: str, color_name: str):
        if not color_name:
            return
        font_combo = self._combos.get(role_key)
        current_font = font_combo.currentText() if font_combo else 'text'

        RESOURCES.fonts.ui_assignments[role_key] = {'font': current_font, 'color': color_name}
        HISTORY.commit(f"Assign color for '{role_key}'", origin=self.window)
        self._update_role_preview(role_key, current_font, color_name)

    def _resolve_default_assignment(self, role_key: str, font_nids: list[str]) -> tuple[str, str]:
        default_font = get_default_font_for_role(role_key)
        default_color = get_default_color_for_role(role_key)
        if default_font not in font_nids and font_nids:
            default_font = 'text' if 'text' in font_nids else font_nids[0]
        font_prefab = RESOURCES.fonts.get(default_font)
        palettes = list(font_prefab.palettes.keys()) if font_prefab and font_prefab.palettes else ['white']
        if default_color not in palettes:
            default_color = font_prefab.default_color if font_prefab and font_prefab.default_color in palettes else palettes[0]
        return default_font, default_color

    def _reset_category(self, cat_key: str):
        roles_in_cat = [rk for rk, _, _, ck in get_ui_font_roles() if ck == cat_key]
        font_nids = [f.nid for f in RESOURCES.fonts]
        for role_key in roles_in_cat:
            default_font, default_color = self._resolve_default_assignment(role_key, font_nids)

            font_combo = self._combos.get(role_key)
            if font_combo:
                font_combo.blockSignals(True)
                idx = font_combo.findText(default_font)
                if idx >= 0:
                    font_combo.setCurrentIndex(idx)
                font_combo.blockSignals(False)

            font_prefab = RESOURCES.fonts.get(default_font)
            palettes = list(font_prefab.palettes.keys()) if font_prefab and font_prefab.palettes else ['white']

            color_combo = self._color_combos.get(role_key)
            if color_combo:
                color_combo.blockSignals(True)
                color_combo.clear()
                for p in palettes:
                    color_combo.addItem(p)
                idx = color_combo.findText(default_color)
                if idx >= 0:
                    color_combo.setCurrentIndex(idx)
                color_combo.blockSignals(False)

            RESOURCES.fonts.ui_assignments[role_key] = {'font': default_font, 'color': default_color}
            self._update_role_preview(role_key, default_font, default_color)

        HISTORY.commit(f"Reset '{cat_key}' font assignments", origin=self.window)

    def _reset_defaults(self):
        font_nids = [f.nid for f in RESOURCES.fonts]
        new_assignments = {}
        all_role_keys = list(DEFAULT_FONT_ASSIGNMENTS.keys())
        for rk, _, _, _ in get_ui_font_roles():
            if rk not in all_role_keys:
                all_role_keys.append(rk)
        for rk in all_role_keys:
            default_font, default_color = self._resolve_default_assignment(rk, font_nids)
            new_assignments[rk] = {'font': default_font, 'color': default_color}
        RESOURCES.fonts.ui_assignments.clear()
        RESOURCES.fonts.ui_assignments.update(new_assignments)
        HISTORY.commit("Reset all font assignments", origin=self.window)
        self.refresh_fonts()

    def _get_bmp(self, font_nid: str):
        if font_nid not in self._bmp_cache:
            font_prefab = RESOURCES.fonts.get(font_nid)
            if font_prefab and font_prefab.image_path() and os.path.exists(font_prefab.image_path()):
                try:
                    self._bmp_cache[font_nid] = BmpFont(font_prefab, headless=True)
                except (KeyError, ValueError, OSError, pygame.error) as e:
                    logging.warning("Could not build preview font for %s: %s", font_nid, e)
                    self._bmp_cache[font_nid] = None
            else:
                self._bmp_cache[font_nid] = None
        return self._bmp_cache[font_nid]

    def _update_role_preview(self, role_key: str, font_nid: str, color_name: Optional[str] = None):
        lbl = self._previews.get(role_key)
        if not lbl:
            return
        sample_text = lbl.property("sample_text") or "Sample Text 123"
        bmp = self._get_bmp(font_nid)
        if not bmp:
            lbl.setText(f"({font_nid} preview unavailable)")
            return
        try:
            w = max(bmp.width(sample_text), 1) + 8
            h = bmp.height + 4
            surf = pygame.Surface((w, h), pygame.SRCALPHA, 32)
            bmp.blit(sample_text, surf, (2, 2), color=color_name)
            raw = engine.surf_to_raw(surf, 'RGBA')
            img = QImage(raw, w, h, QImage.Format_RGBA8888)
            pix = QPixmap.fromImage(img)
            scaled = pix.scaled(w * 2, h * 2, Qt.KeepAspectRatio, Qt.FastTransformation)
            lbl.setPixmap(scaled)
        except (KeyError, ValueError, OSError, pygame.error) as e:
            logging.warning("Preview error for %s: %s", role_key, e)
            lbl.setText(f"Preview error: {e}")


class FontDatabase(DatabaseTab):
    def __init__(self, data, title, right_frame, deletion_criteria, collection_model, parent=None):
        self.tab_widget: Optional[QTabWidget] = None
        self.palette_tab: Optional[PaletteEditorWidget] = None
        self.assignments_tab: Optional[FontAssignmentsWidget] = None
        super().__init__(data, title, right_frame, deletion_criteria, collection_model, parent)
        self.setWindowTitle("Fonts")

        self.layout.removeWidget(self.splitter)
        self.tab_widget = QTabWidget(self)
        self.palette_tab = PaletteEditorWidget(self)
        self.assignments_tab = FontAssignmentsWidget(self)

        self.tab_widget.addTab(self.splitter, "Fonts")
        self.tab_widget.addTab(self.palette_tab, "Global Palettes")
        self.tab_widget.addTab(self.assignments_tab, "UI Font Assignments")
        self.layout.addWidget(self.tab_widget)

        self.tab_widget.currentChanged.connect(self._on_tab_changed)

    def _on_tab_changed(self, index: int):
        HISTORY.commit(origin=self)
        if index == 0:
            super().reset()
        elif index == 1 and self.palette_tab is not None:
            self.palette_tab.reset()
        elif index == 2 and self.assignments_tab is not None:
            self.assignments_tab.refresh_fonts()

    def windowTitle(self) -> str:
        return "Fonts"

    def reset(self):
        super().reset()
        if self.tab_widget is None:
            return
        idx = self.tab_widget.currentIndex()
        if idx == 1 and self.palette_tab is not None:
            self.palette_tab.reset()
        elif idx == 2 and self.assignments_tab is not None:
            self.assignments_tab.refresh_fonts()

    @classmethod
    def create(cls, parent=None):
        data = RESOURCES.fonts
        title = 'Font'
        right_frame = font_properties.FontProperties
        collection_model = font_model.FontModel
        dialog = cls(data, title, right_frame, (None, lambda *_: False, None), collection_model, parent)
        return dialog

    @classmethod
    def edit(cls, parent=None):
        return SingleResourceEditor(FontDatabase, ['fonts'], parent)


# Testing
# Run "python -m app.editor.font_editor.font_tab" from main directory
if __name__ == '__main__':
    import sys
    from PyQt5.QtWidgets import QApplication
    app = QApplication(sys.argv)
    from app.data.serialization.versions import CURRENT_SERIALIZATION_VERSION
    RESOURCES.load('default.ltproj', CURRENT_SERIALIZATION_VERSION)
    window = SingleResourceEditor(FontDatabase, ['fonts'])
    window.show()
    app.exec_()