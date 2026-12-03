from typing import Optional
from PyQt5.QtWidgets import QApplication, QDialog, QVBoxLayout, QLabel, QHBoxLayout, QTextEdit, QDialogButtonBox, QMessageBox
from PyQt5.QtGui import QFontDatabase
from PyQt5.QtCore import Qt

def show_info_message(title: str, text: str, detailed_text: Optional[str] = None, parent=None):
    show_custom_message_box(QMessageBox.Information, title, text, detailed_text, parent)

def show_warning_message(title: str, text: str, detailed_text: Optional[str] = None, parent=None):
    show_custom_message_box(QMessageBox.Warning, title, text, detailed_text, parent)

def show_error_message(title: str, text: str, detailed_text: Optional[str] = None, parent=None):
    show_custom_message_box(QMessageBox.Critical, title, text, detailed_text, parent)

class CustomMessageBox(QDialog):
    """A message box whose detailed text (a traceback, say) scrolls in a box the user
    can resize, so however long the text, the dialog fits on the screen"""
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        layout = QVBoxLayout()
        self.setLayout(layout)
        self.icon_label = QLabel(self)
        self.text_label = QLabel(self)
        self.text_label.setWordWrap(True)
        self.text_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        hlayout = QHBoxLayout()
        hlayout.addWidget(self.icon_label)
        hlayout.addWidget(self.text_label, 1)
        layout.addLayout(hlayout)

        self.detailed_text_label = QTextEdit(self)
        self.detailed_text_label.setLineWrapMode(QTextEdit.NoWrap)
        self.detailed_text_label.setReadOnly(True)
        self.detailed_text_label.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.detailed_text_label.hide()
        layout.addWidget(self.detailed_text_label, 1)

        self.buttonbox = QDialogButtonBox(QDialogButtonBox.Ok, Qt.Horizontal, self)
        self.buttonbox.accepted.connect(self.accept)
        layout.addWidget(self.buttonbox)

    def setDetailedText(self, text: str):
        self.detailed_text_label.setPlainText(text)
        self.detailed_text_label.show()
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1000, screen.width() * 3 // 4), min(600, screen.height() * 3 // 4))

    def setText(self, text: str):
        self.text_label.setText(text)

    def setIcon(self, icon: QMessageBox.Icon):
        self.icon_label.setPixmap(QMessageBox().standardIcon(icon))

def show_custom_message_box(alert_level: QMessageBox.Icon, title: str, text: str, detailed_text: Optional[str] = None, parent=None):
    msg_box = CustomMessageBox(title, parent)
    msg_box.setIcon(alert_level)
    msg_box.setText(text)
    if detailed_text:
        msg_box.setDetailedText(detailed_text)
    msg_box.exec_()
