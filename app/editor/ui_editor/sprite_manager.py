from __future__ import annotations

import os
from typing import Iterable, List, Optional

from PyQt5.QtCore import QSize, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app import sprites
from app.data.resources.custom_sprites import CustomSprite
from app.data.resources.resources import RESOURCES, Resources
from app.editor.edit_history import HISTORY
from app.editor.file_manager.staging import STAGING
from app.editor.ui_editor import ui_assets
from app.editor.ui_editor.sprite_picker import _load_thumbnail
from app.utilities import str_utils


def _checker_pixmap(size: int = 16) -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(QColor(46, 48, 54))
    p = QPainter(pix)
    half = size // 2
    p.fillRect(0, 0, half, half, QColor(62, 65, 72))
    p.fillRect(half, half, half, half, QColor(62, 65, 72))
    p.end()
    return pix


class UISpriteManagerDialog(QDialog):
    """Dedicated manager for project ``custom_sprites`` backed by ``STAGING`` and ``HISTORY``."""

    sprites_changed = pyqtSignal()

    def __init__(self, resources: Resources = RESOURCES, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle('UI Sprite Manager (custom_sprites)')
        self.resize(680, 440)
        self._res = resources
        self._builtin_names = set(sprites.sprite_files('sprites/').keys())
        self._listening = False

        root = QVBoxLayout(self)

        top = QHBoxLayout()
        self.search_box = QLineEdit(self)
        self.search_box.setPlaceholderText('Filter custom sprites...')
        self.search_box.textChanged.connect(self._populate)
        top.addWidget(self.search_box, 1)
        root.addLayout(top)

        body = QHBoxLayout()

        left = QVBoxLayout()
        self.list_widget = QListWidget(self)
        self.list_widget.setIconSize(QSize(32, 32))
        self.list_widget.itemSelectionChanged.connect(self._update_preview)
        left.addWidget(self.list_widget, 1)

        btn_row = QHBoxLayout()
        self.import_btn = QPushButton('Import PNG...', self)
        self.replace_btn = QPushButton('Replace...', self)
        self.rename_btn = QPushButton('Rename...', self)
        self.delete_btn = QPushButton('Delete', self)
        self.import_btn.clicked.connect(self._on_import_clicked)
        self.replace_btn.clicked.connect(self._on_replace_clicked)
        self.rename_btn.clicked.connect(self._on_rename_clicked)
        self.delete_btn.clicked.connect(self._on_delete_clicked)
        for b in (self.import_btn, self.replace_btn, self.rename_btn, self.delete_btn):
            btn_row.addWidget(b)
        left.addLayout(btn_row)
        body.addLayout(left, 3)

        right = QVBoxLayout()
        self.preview_label = QLabel('Select a sprite', self)
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.preview_label.setMinimumSize(240, 240)
        self.preview_label.setStyleSheet('border: 1px solid #444; background: #26282e;')
        right.addWidget(self.preview_label, 1)

        self.info_label = QLabel('', self)
        self.info_label.setWordWrap(True)
        self.info_label.setStyleSheet('color: #bbb; font-size: 9pt;')
        right.addWidget(self.info_label)
        body.addLayout(right, 2)

        root.addLayout(body, 1)

        note = QLabel('Changes are staged until you save the project and support Undo/Redo.', self)
        note.setStyleSheet('color: #999; font-size: 8.5pt;')
        root.addWidget(note)

        btns = QDialogButtonBox(QDialogButtonBox.Close, self)
        btns.rejected.connect(self.close)
        root.addWidget(btns)

        HISTORY.listen(self._on_history_changed)
        self._listening = True
        self._populate()

    def closeEvent(self, event) -> None:
        if self._listening:
            try:
                HISTORY.unlisten(self._on_history_changed)
            except ValueError:
                pass
            self._listening = False
        super().closeEvent(event)

    def _on_history_changed(self, origin, change_set) -> None:
        if origin is self:
            return
        cat = self._res.custom_sprites
        touched = any(getattr(delta, 'catalog', None) is cat for delta in getattr(change_set, 'deltas', ()))
        if touched:
            ui_assets.sync_custom_sprites(self._res)
            self._populate()
            self.sprites_changed.emit()

    def _populate(self) -> None:
        prev = self.selected_nid()
        needle = self.search_box.text().strip().lower()
        self.list_widget.clear()
        for cs in sorted(self._res.custom_sprites, key=lambda c: c.nid.lower()):
            if needle and needle not in cs.nid.lower():
                continue
            tags: List[str] = []
            if cs.nid in self._builtin_names:
                tags.append('override')
            if cs.full_path and STAGING.is_staged(cs.full_path):
                tags.append('staged')
            suffix = f'  [{", ".join(tags)}]' if tags else ''
            item = QListWidgetItem(f'{cs.nid}{suffix}')
            item.setData(Qt.UserRole, cs.nid)
            thumb = _load_thumbnail(cs.full_path, 32)
            if not thumb.isNull():
                item.setIcon(QIcon(thumb))
            self.list_widget.addItem(item)
            if cs.nid == prev:
                self.list_widget.setCurrentItem(item)
        self._update_preview()

    def selected_nid(self) -> Optional[str]:
        item = self.list_widget.currentItem()
        return item.data(Qt.UserRole) if item is not None else None

    def _update_preview(self) -> None:
        nid = self.selected_nid()
        cs = self._res.custom_sprites.get(nid) if nid else None
        has_sel = cs is not None
        self.replace_btn.setEnabled(has_sel)
        self.rename_btn.setEnabled(has_sel)
        self.delete_btn.setEnabled(has_sel)
        if cs is None or not cs.full_path or not os.path.isfile(cs.full_path):
            self.preview_label.setPixmap(QPixmap())
            self.preview_label.setText('No custom sprite selected')
            self.info_label.setText('')
            return
        pix = QPixmap(cs.full_path)
        if pix.isNull():
            self.preview_label.setPixmap(QPixmap())
            self.preview_label.setText('Could not load PNG')
            self.info_label.setText(cs.full_path)
            return
        w, h = pix.width(), pix.height()
        max_dim = 224
        scale = min(4, max(1, min(max_dim // max(1, w), max_dim // max(1, h))))
        if w > max_dim or h > max_dim:
            scaled = pix.scaled(max_dim, max_dim, Qt.KeepAspectRatio, Qt.FastTransformation)
        else:
            scaled = pix.scaled(w * scale, h * scale, Qt.KeepAspectRatio, Qt.FastTransformation)
        bg = QPixmap(scaled.size())
        painter = QPainter(bg)
        painter.fillRect(bg.rect(), QBrush(_checker_pixmap(16)))
        painter.drawPixmap(0, 0, scaled)
        painter.end()
        self.preview_label.setPixmap(bg)
        kind = 'Overrides built-in sprite' if cs.nid in self._builtin_names else 'Custom sprite'
        staged = ' (staged, unsaved)' if STAGING.is_staged(cs.full_path) else ''
        self.info_label.setText(f'{cs.nid}.png — {w}×{h}px\n{kind}{staged}\n{cs.full_path}')

    # ------------------------------------------------------------------
    # Staged mutations (all tracked by HISTORY)
    # ------------------------------------------------------------------
    def _after_mutation(self, select_nid: Optional[str] = None) -> None:
        ui_assets.sync_custom_sprites(self._res)
        self._populate()
        if select_nid:
            for row in range(self.list_widget.count()):
                it = self.list_widget.item(row)
                if it is not None and it.data(Qt.UserRole) == select_nid:
                    self.list_widget.setCurrentRow(row)
                    break
        self.sprites_changed.emit()

    def import_files(self, paths: Iterable[str], overwrite: bool = False) -> List[str]:
        ui_assets.ensure_staging(self._res)
        added: List[str] = []
        paths_list = [p for p in paths if p and os.path.isfile(p)]
        if not paths_list:
            return added
        kept_paths: List[str] = []
        with HISTORY.change_set('Import UI sprite(s)', origin=self):
            for path in paths_list:
                stem = os.path.splitext(os.path.basename(path))[0]
                staged = STAGING.stage_file(path)
                existing = self._res.custom_sprites.get(stem)
                if existing is not None and overwrite:
                    if existing.full_path and os.path.isfile(existing.full_path) and not STAGING.is_staged(existing.full_path):
                        kept_paths.append(existing.full_path)
                    existing.set_full_path(staged)
                    added.append(existing.nid)
                else:
                    nid = str_utils.get_next_name(stem, self._res.custom_sprites.keys())
                    self._res.custom_sprites.append(CustomSprite(nid, staged))
                    added.append(nid)
        if kept_paths:
            HISTORY.keep_files(kept_paths)
        if added:
            self._after_mutation(added[-1])
        return added

    def replace_sprite(self, nid: str, path: str) -> bool:
        cs = self._res.custom_sprites.get(nid)
        if cs is None or not path or not os.path.isfile(path):
            return False
        ui_assets.ensure_staging(self._res)
        old_path = cs.full_path
        staged = STAGING.stage_file(path)
        with HISTORY.change_set(f'Replace UI sprite {nid}', origin=self):
            cs.set_full_path(staged)
        if old_path and os.path.isfile(old_path) and not STAGING.is_staged(old_path):
            HISTORY.keep_files([old_path])
        self._after_mutation(nid)
        return True

    def rename_sprite(self, old_nid: str, new_nid: str) -> bool:
        new_nid = (new_nid or '').strip()
        if not new_nid or new_nid == old_nid or new_nid in self._res.custom_sprites:
            return False
        cs = self._res.custom_sprites.get(old_nid)
        if cs is None:
            return False
        with HISTORY.change_set(f'Rename UI sprite {old_nid}', origin=self):
            self._res.custom_sprites.update_nid(cs, new_nid)
        self._after_mutation(new_nid)
        return True

    def delete_sprite(self, nid: str) -> bool:
        cs = self._res.custom_sprites.get(nid)
        if cs is None:
            return False
        ui_assets.ensure_staging(self._res)
        old_path = cs.full_path
        with HISTORY.change_set(f'Delete UI sprite {nid}', origin=self):
            self._res.custom_sprites.remove_key(nid)
        if old_path and os.path.isfile(old_path) and not STAGING.is_staged(old_path):
            HISTORY.keep_files([old_path])
        self._after_mutation()
        return True

    # ------------------------------------------------------------------
    # UI slots
    # ------------------------------------------------------------------
    def _on_import_clicked(self) -> None:
        fns, _ = QFileDialog.getOpenFileNames(self, 'Import UI Sprites', '', 'PNG Images (*.png)')
        if not fns:
            return
        conflicts = [
            os.path.splitext(os.path.basename(fn))[0]
            for fn in fns
            if os.path.splitext(os.path.basename(fn))[0] in self._res.custom_sprites
        ]
        overwrite = False
        if conflicts:
            reply = QMessageBox.question(
                self,
                'Sprite Exists',
                f'Replace existing custom sprite(s): {", ".join(conflicts)}?\nChoose No to import with a new name.',
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
            )
            if reply == QMessageBox.Cancel:
                return
            overwrite = reply == QMessageBox.Yes
        self.import_files(fns, overwrite=overwrite)

    def _on_replace_clicked(self) -> None:
        nid = self.selected_nid()
        if not nid:
            return
        fn, _ = QFileDialog.getOpenFileName(self, f'Replace {nid}.png', '', 'PNG Images (*.png)')
        if fn:
            self.replace_sprite(nid, fn)

    def _on_rename_clicked(self) -> None:
        old_nid = self.selected_nid()
        if not old_nid:
            return
        new_nid, ok = QInputDialog.getText(self, 'Rename UI Sprite', 'New sprite name (without .png):', text=old_nid)
        if not ok:
            return
        new_nid = new_nid.strip()
        if not new_nid:
            return
        if new_nid != old_nid and new_nid in self._res.custom_sprites:
            QMessageBox.warning(self, 'Rename UI Sprite', f"A custom sprite named '{new_nid}' already exists.")
            return
        self.rename_sprite(old_nid, new_nid)

    def _on_delete_clicked(self) -> None:
        nid = self.selected_nid()
        if nid:
            self.delete_sprite(nid)


def open_sprite_manager(parent: Optional[QWidget] = None, resources: Resources = RESOURCES) -> UISpriteManagerDialog:
    dlg = UISpriteManagerDialog(resources=resources, parent=parent)
    dlg.setAttribute(Qt.WA_DeleteOnClose, True)
    dlg.show()
    return dlg
