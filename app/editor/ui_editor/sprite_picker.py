from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

from PyQt5.QtCore import QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QPixmap
from PyQt5.QtWidgets import (
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.data.resources.resources import RESOURCES, Resources
from app.editor.ui_editor import ui_assets

_THUMB_CACHE: Dict[Tuple[str, float, int], QPixmap] = {}


def _load_thumbnail(path: Optional[str], size: int = 32) -> QPixmap:
    if not path or not os.path.isfile(path):
        return QPixmap()
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return QPixmap()
    key = (path, mtime, size)
    cached = _THUMB_CACHE.get(key)
    if cached is not None:
        return cached
    pix = QPixmap(path)
    if pix.isNull():
        return QPixmap()
    if pix.width() > size or pix.height() > size:
        pix = pix.scaled(size, size, Qt.KeepAspectRatio, Qt.FastTransformation)
    _THUMB_CACHE[key] = pix
    return pix


class SpritePickerDialog(QDialog):
    """Searchable picker over built-in ``sprites/`` and project ``custom_sprites/``."""

    def __init__(self, current: str = '', resources: Resources = RESOURCES, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle('Select UI Sprite')
        self.resize(560, 440)
        self._res = resources
        self.selected_sprite: Optional[str] = current or None

        layout = QVBoxLayout(self)

        top_bar = QHBoxLayout()
        self.search_box = QLineEdit(self)
        self.search_box.setPlaceholderText('Search sprite name...')
        self.search_box.textChanged.connect(self._populate)
        top_bar.addWidget(self.search_box, 1)

        self.filter_box = QComboBox(self)
        self.filter_box.addItems(['All', '9-Slice / BG', 'Custom Sprites'])
        self.filter_box.currentIndexChanged.connect(self._populate)
        top_bar.addWidget(self.filter_box)

        import_btn = QPushButton('Import PNG...', self)
        import_btn.clicked.connect(self._import_png)
        top_bar.addWidget(import_btn)
        layout.addLayout(top_bar)

        self.list_widget = QListWidget(self)
        self.list_widget.setIconSize(QSize(32, 32))
        self.list_widget.setUniformItemSizes(False)
        self.list_widget.itemSelectionChanged.connect(self._on_selection_changed)
        self.list_widget.itemDoubleClicked.connect(lambda _item: self.accept())
        layout.addWidget(self.list_widget, 1)

        self.info_label = QLabel('', self)
        layout.addWidget(self.info_label)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        clear_btn = buttons.addButton('Clear', QDialogButtonBox.ResetRole)
        clear_btn.clicked.connect(self._clear)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._populate()
        if current:
            matches = self.list_widget.findItems(current, Qt.MatchExactly)
            if matches:
                self.list_widget.setCurrentItem(matches[0])
                self.list_widget.scrollToItem(matches[0])

    def _populate(self) -> None:
        query = self.search_box.text().strip().lower()
        mode = self.filter_box.currentText()
        all_names = ui_assets.list_available_sprites(self._res)
        custom_names = ui_assets.list_custom_sprite_names(self._res)

        self.list_widget.clear()
        for name in all_names:
            if query and query not in name.lower():
                continue
            if mode == '9-Slice / BG' and '_bg' not in name and name != 'name_tag':
                continue
            if mode == 'Custom Sprites' and name not in custom_names:
                continue
            path = ui_assets.sprite_file_path(name, self._res)
            item = QListWidgetItem(name)
            item.setData(Qt.UserRole, path or '')
            thumb = _load_thumbnail(path, 32)
            if not thumb.isNull():
                item.setIcon(QIcon(thumb))
            self.list_widget.addItem(item)

    def _on_selection_changed(self) -> None:
        item = self.list_widget.currentItem()
        if item is None:
            self.info_label.setText('')
            return
        self.selected_sprite = item.text()
        path = item.data(Qt.UserRole) or ''
        pix = QPixmap(path) if path and os.path.isfile(path) else QPixmap()
        if not pix.isNull():
            self.info_label.setText(f'{item.text()} — {pix.width()} × {pix.height()} px ({path})')
        else:
            self.info_label.setText(item.text())

    def _import_png(self) -> None:
        if not self._res.main_folder:
            QMessageBox.warning(self, 'Import Sprite', 'Save or open a project before importing custom sprites.')
            return
        fn, _ = QFileDialog.getOpenFileName(self, 'Import UI Sprite', '', 'PNG Images (*.png)')
        if not fn:
            return
        stem = ui_assets.import_custom_sprite(fn, self._res)
        if stem:
            self.search_box.setText(stem)
            self.filter_box.setCurrentText('All')
            self._populate()
            matches = self.list_widget.findItems(stem, Qt.MatchExactly)
            if matches:
                self.list_widget.setCurrentItem(matches[0])

    def _clear(self) -> None:
        self.selected_sprite = None
        self.accept()


class SpriteSelectorWidget(QWidget):
    """Compact sprite field with thumbnail preview, browse dialog, and clear button."""

    value_changed = pyqtSignal(str, bool)  # (sprite_nid_or_empty, commit_now)

    def __init__(self, resources: Resources = RESOURCES, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._res = resources
        self._loading = False
        self._value = ''

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.thumb = QLabel(self)
        self.thumb.setFixedSize(22, 22)
        self.thumb.setAlignment(Qt.AlignCenter)
        self.thumb.setStyleSheet('border: 1px solid #555; background: #222;')
        layout.addWidget(self.thumb)

        self.edit = QLineEdit(self)
        self.edit.setPlaceholderText('(none)')
        self.edit.textEdited.connect(self._on_text_edited)
        self.edit.editingFinished.connect(self._on_editing_finished)
        layout.addWidget(self.edit, 1)

        browse_btn = QPushButton('...', self)
        browse_btn.setFixedWidth(26)
        browse_btn.clicked.connect(self._browse)
        layout.addWidget(browse_btn)

        clear_btn = QPushButton('×', self)
        clear_btn.setFixedWidth(22)
        clear_btn.clicked.connect(self._clear)
        layout.addWidget(clear_btn)

    def set_value(self, value: Optional[str]) -> None:
        self._loading = True
        try:
            self._value = value or ''
            self.edit.setText(self._value)
            self._refresh_thumb()
        finally:
            self._loading = False

    def _refresh_thumb(self) -> None:
        if not self._value:
            self.thumb.clear()
            return
        path = ui_assets.sprite_file_path(self._value, self._res)
        pix = _load_thumbnail(path, 20)
        if pix.isNull():
            self.thumb.setText('?')
        else:
            self.thumb.setPixmap(pix)

    def _on_text_edited(self, text: str) -> None:
        if self._loading:
            return
        self._value = text.strip()
        self._refresh_thumb()
        self.value_changed.emit(self._value, False)

    def _on_editing_finished(self) -> None:
        if self._loading:
            return
        self.value_changed.emit(self._value, True)

    def _browse(self) -> None:
        dlg = SpritePickerDialog(self._value, self._res, self)
        if dlg.exec_() == QDialog.Accepted:
            self.set_value(dlg.selected_sprite or '')
            self.value_changed.emit(self._value, True)

    def _clear(self) -> None:
        if not self._value:
            return
        self.set_value('')
        self.value_changed.emit('', True)


class ColorButton(QPushButton):
    """Push button showing an RGBA swatch that opens QColorDialog with alpha support."""

    color_changed = pyqtSignal(list)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._color: List[int] = [0, 0, 0, 255]
        self.setFixedHeight(24)
        self.clicked.connect(self._pick)
        self._apply_style()

    def set_color(self, rgba: List[int]) -> None:
        self._color = [int(c) for c in (list(rgba) + [0, 0, 0, 255])[:4]]
        self._apply_style()

    def _apply_style(self) -> None:
        r, g, b, a = self._color
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        fg = '#111' if (lum > 140 and a > 128) else '#eee'
        self.setText(f'rgba({r}, {g}, {b}, {a})')
        self.setStyleSheet(
            f'background-color: rgba({r}, {g}, {b}, {a}); color: {fg}; border: 1px solid #666; padding: 2px 6px;'
        )

    def _pick(self) -> None:
        r, g, b, a = self._color
        chosen = QColorDialog.getColor(QColor(r, g, b, a), self, 'Choose Color', QColorDialog.ShowAlphaChannel)
        if chosen.isValid():
            self._color = [chosen.red(), chosen.green(), chosen.blue(), chosen.alpha()]
            self._apply_style()
            self.color_changed.emit(list(self._color))
