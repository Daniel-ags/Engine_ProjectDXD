from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

from PyQt5.QtCore import QSize, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QGroupBox,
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
from app.editor.ui_editor.ui_widgets import lt_icon
from app.extensions.color_icon import AlphaColorIcon
from app.extensions.custom_gui import ComboBox, Dialog

_THUMB_CACHE: Dict[Tuple[str, float, int, bool], QPixmap] = {}


def _checker_pixmap(size: int = 16) -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(QColor(48, 50, 56))
    p = QPainter(pix)
    half = size // 2
    p.fillRect(0, 0, half, half, QColor(64, 67, 75))
    p.fillRect(half, half, half, half, QColor(64, 67, 75))
    p.end()
    return pix


def _load_thumbnail(path: Optional[str], size: int = 32, on_checker: bool = False) -> QPixmap:
    if not path or not os.path.isfile(path):
        return QPixmap()
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return QPixmap()
    key = (path, mtime, size, on_checker)
    cached = _THUMB_CACHE.get(key)
    if cached is not None:
        return cached
    pix = QPixmap(path)
    if pix.isNull():
        return QPixmap()
    if pix.width() > size or pix.height() > size:
        scaled = pix.scaled(size, size, Qt.KeepAspectRatio, Qt.FastTransformation)
    elif on_checker and pix.width() * 2 <= size and pix.height() * 2 <= size:
        scaled = pix.scaled(pix.width() * 2, pix.height() * 2, Qt.KeepAspectRatio, Qt.FastTransformation)
    else:
        scaled = pix

    if on_checker:
        canvas = QPixmap(size, size)
        p = QPainter(canvas)
        p.fillRect(canvas.rect(), QBrush(_checker_pixmap(12)))
        ox = (size - scaled.width()) // 2
        oy = (size - scaled.height()) // 2
        p.drawPixmap(ox, oy, scaled)
        p.end()
        result = canvas
    else:
        result = scaled

    _THUMB_CACHE[key] = result
    return result


def _sprite_matches_category(name: str, mode: str, custom_names: set[str]) -> bool:
    low = name.lower()
    if mode == 'All':
        return True
    if mode == 'Custom Sprites':
        return name in custom_names
    if mode == 'Panels & Boxes':
        return ('_bg' in low) or ('menu' in low) or ('box' in low) or ('window' in low) or low == 'name_tag'
    if mode == 'Bars & Gauges':
        return ('bar' in low) or ('hp' in low) or ('exp' in low) or ('meter' in low) or ('gauge' in low)
    if mode == 'Frames & Banners':
        return ('banner' in low) or ('frame' in low) or ('logo' in low) or ('title' in low) or ('shimmer' in low) or ('gem' in low)
    return True


class SpritePickerDialog(Dialog):
    """Visual thumbnail-grid sprite picker matching LT's TileTab grid and Dialog conventions."""

    def __init__(self, current: str = '', resources: Resources = RESOURCES, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle('Select UI Sprite')
        self.resize(740, 500)
        self._res = resources
        self.selected_sprite: Optional[str] = current or None

        layout = QVBoxLayout(self)

        top_bar = QHBoxLayout()
        self.search_box = QLineEdit(self)
        self.search_box.setPlaceholderText('Filter sprite name...')
        self.search_box.textChanged.connect(self._populate)
        top_bar.addWidget(self.search_box, 1)

        self.filter_box = ComboBox(self)
        self.filter_box.addItems(['All', 'Panels & Boxes', 'Bars & Gauges', 'Frames & Banners', 'Custom Sprites'])
        self.filter_box.currentIndexChanged.connect(self._populate)
        top_bar.addWidget(self.filter_box)

        import_btn = QPushButton('Import PNG...', self)
        import_btn.setIcon(lt_icon('file-plus'))
        import_btn.clicked.connect(self._import_png)
        top_bar.addWidget(import_btn)
        layout.addLayout(top_bar)

        body = QHBoxLayout()

        self.list_widget = QListWidget(self)
        self.list_widget.setViewMode(QListWidget.IconMode)
        self.list_widget.setResizeMode(QListWidget.Adjust)
        self.list_widget.setMovement(QListWidget.Static)
        self.list_widget.setWrapping(True)
        self.list_widget.setIconSize(QSize(56, 56))
        self.list_widget.setGridSize(QSize(104, 88))
        self.list_widget.setWordWrap(True)
        self.list_widget.itemSelectionChanged.connect(self._on_selection_changed)
        self.list_widget.itemDoubleClicked.connect(lambda _item: self.accept())
        body.addWidget(self.list_widget, 3)

        preview_group = QGroupBox('Preview', self)
        preview_col = QVBoxLayout(preview_group)
        self.preview_box = QLabel('Select a sprite', preview_group)
        self.preview_box.setAlignment(Qt.AlignCenter)
        self.preview_box.setFixedSize(200, 200)
        preview_col.addWidget(self.preview_box)

        self.info_label = QLabel('', preview_group)
        self.info_label.setWordWrap(True)
        self.info_label.setFixedWidth(200)
        preview_col.addWidget(self.info_label)
        preview_col.addStretch(1)
        body.addWidget(preview_group)

        layout.addLayout(body, 1)

        clear_btn = self.buttonbox.addButton('Clear', QDialogButtonBox.ResetRole)
        clear_btn.clicked.connect(self._clear)
        layout.addWidget(self.buttonbox)

        self._populate()
        if current:
            matches = self.list_widget.findItems(current, Qt.MatchExactly)
            if matches:
                self.list_widget.setCurrentItem(matches[0])
                self.list_widget.scrollToItem(matches[0])
        self.search_box.setFocus()

    def _populate(self) -> None:
        query = self.search_box.text().strip().lower()
        mode = self.filter_box.currentText()
        all_names = ui_assets.list_available_sprites(self._res)
        custom_names = ui_assets.list_custom_sprite_names(self._res)

        self.list_widget.clear()
        for name in all_names:
            if query and query not in name.lower():
                continue
            if not _sprite_matches_category(name, mode, custom_names):
                continue
            path = ui_assets.sprite_file_path(name, self._res)
            item = QListWidgetItem(name)
            item.setData(Qt.UserRole, path or '')
            item.setData(Qt.UserRole + 1, name in custom_names)
            item.setToolTip(f'{name} (Custom)' if name in custom_names else name)
            item.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop)
            thumb = _load_thumbnail(path, 56, on_checker=True)
            if not thumb.isNull():
                item.setIcon(QIcon(thumb))
            self.list_widget.addItem(item)

    def _on_selection_changed(self) -> None:
        item = self.list_widget.currentItem()
        if item is None:
            self.preview_box.setPixmap(QPixmap())
            self.preview_box.setText('Select a sprite')
            self.info_label.setText('')
            return
        self.selected_sprite = item.text()
        path = item.data(Qt.UserRole) or ''
        is_custom = bool(item.data(Qt.UserRole + 1))
        pix = QPixmap(path) if path and os.path.isfile(path) else QPixmap()
        if not pix.isNull():
            w, h = pix.width(), pix.height()
            max_dim = 192
            scale = min(4, max(1, min(max_dim // max(1, w), max_dim // max(1, h))))
            if w > max_dim or h > max_dim:
                scaled = pix.scaled(max_dim, max_dim, Qt.KeepAspectRatio, Qt.FastTransformation)
            else:
                scaled = pix.scaled(w * scale, h * scale, Qt.KeepAspectRatio, Qt.FastTransformation)
            bg = QPixmap(scaled.size())
            p = QPainter(bg)
            p.fillRect(bg.rect(), QBrush(_checker_pixmap(16)))
            p.drawPixmap(0, 0, scaled)
            p.end()
            self.preview_box.setPixmap(bg)
            kind = 'Project custom sprite' if is_custom else 'Built-in sprite'
            self.info_label.setText(f'<b>{item.text()}</b><br>{w} × {h} px<br>{kind}')
        else:
            self.preview_box.setPixmap(QPixmap())
            self.preview_box.setText('Preview unavailable')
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
    """LT-style sprite field with thumbnail preview, '...' browse button, and official clear icon."""

    value_changed = pyqtSignal(str, bool)  # (sprite_nid_or_empty, commit_now)

    def __init__(self, resources: Resources = RESOURCES, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._res = resources
        self._loading = False
        self._value = ''

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self.thumb = QLabel(self)
        self.thumb.setFixedSize(22, 22)
        self.thumb.setAlignment(Qt.AlignCenter)
        self.thumb.setCursor(Qt.PointingHandCursor)
        self.thumb.setToolTip('Click to select sprite')
        self.thumb.mousePressEvent = lambda _e: self._browse()
        layout.addWidget(self.thumb)

        self.edit = QLineEdit(self)
        self.edit.setPlaceholderText('(none)')
        self.edit.textEdited.connect(self._on_text_edited)
        self.edit.editingFinished.connect(self._on_editing_finished)
        layout.addWidget(self.edit, 1)

        browse_btn = QPushButton('...', self)
        browse_btn.setMaximumWidth(28)
        browse_btn.setToolTip('Browse sprites')
        browse_btn.clicked.connect(self._browse)
        layout.addWidget(browse_btn)

        clear_btn = QPushButton(self)
        clear_btn.setIcon(lt_icon('x'))
        clear_btn.setMaximumWidth(26)
        clear_btn.setToolTip('Clear sprite')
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


class ColorButton(QWidget):
    """LT-native RGBA color control wrapping AlphaColorIcon (same widget used in FontEditor)."""

    color_changed = pyqtSignal(list)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._loading = False
        self._color: List[int] = [0, 0, 0, 255]

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        self.swatch = AlphaColorIcon(QColor(0, 0, 0, 255), self)
        self.swatch.set_size(22)
        self.swatch.colorChanged.connect(self._on_swatch_changed)
        lay.addWidget(self.swatch)

        self.label = QLabel('#000000', self)
        lay.addWidget(self.label, 1)

    def set_color(self, rgba: List[int]) -> None:
        self._loading = True
        try:
            self._color = [int(c) for c in (list(rgba) + [0, 0, 0, 255])[:4]]
            r, g, b, a = self._color
            self.swatch.blockSignals(True)
            self.swatch.change_color(QColor(r, g, b, a))
            self.swatch.blockSignals(False)
            self._update_label()
        finally:
            self._loading = False

    def _update_label(self) -> None:
        r, g, b, a = self._color
        suffix = f' ({int(round(a * 100 / 255))}%)' if a < 255 else ''
        self.label.setText(f'#{r:02X}{g:02X}{b:02X}{suffix}')

    def _on_swatch_changed(self, col: QColor) -> None:
        if self._loading or not col.isValid():
            return
        self._color = [col.red(), col.green(), col.blue(), col.alpha()]
        self._update_label()
        self.color_changed.emit(list(self._color))
