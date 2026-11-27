import sys
import unittest

from app.tests import qt_headless  # noqa: F401 -- before any QApplication

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QTextCursor
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QWidget

from app.editor.event_editor.event_text_editor import EventTextEditor
from app.events.event_version import EventVersion


class FakeProperties(QWidget):
    version = EventVersion.EVENT


class EventTextEditorIndentTests(unittest.TestCase):
    '''
    Tab and Shift+Tab over a selection spanning several lines indent and
    dedent each of those lines, as one undo step
    '''

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def setUp(self) -> None:
        self.parent = FakeProperties()
        self.addCleanup(self.parent.deleteLater)
        self.editor = EventTextEditor(self.parent)
        # The autocompleter is not what is under test, and would look up the event's level
        self.editor.completer = None

    def set_text(self, text: str) -> None:
        self.editor.setPlainText(text)

    def text(self) -> str:
        return self.editor.toPlainText()

    def select(self, anchor: int, position: int) -> None:
        cur = self.editor.textCursor()
        cur.setPosition(anchor)
        cur.setPosition(position, QTextCursor.KeepAnchor)
        self.editor.setTextCursor(cur)

    def offset(self, line: int, column: int = 0) -> int:
        return self.editor.document().findBlockByNumber(line).position() + column

    def test_tab_indents_selected_lines(self):
        self.set_text('if;x\nspeak;a\n\nspeak;b\nend')
        self.select(self.offset(0, 2), self.offset(3, 3))
        QTest.keyClick(self.editor, Qt.Key_Tab)
        # The empty line stays empty
        self.assertEqual(self.text(), '    if;x\n    speak;a\n\n    speak;b\nend')
        # The selection holds the lines it touched whole
        cur = self.editor.textCursor()
        self.assertEqual(cur.selectionStart(), self.offset(0))
        self.assertEqual(cur.selectionEnd(), self.offset(3, len('    speak;b')))

    def test_selection_ending_at_line_start_leaves_that_line_out(self):
        self.set_text('a\nb\nc')
        self.select(self.offset(0), self.offset(2))
        QTest.keyClick(self.editor, Qt.Key_Tab)
        self.assertEqual(self.text(), '    a\n    b\nc')

    def test_tab_twice_keeps_indenting(self):
        self.set_text('a\nb')
        self.select(self.offset(1, 1), self.offset(0))
        QTest.keyClick(self.editor, Qt.Key_Tab)
        QTest.keyClick(self.editor, Qt.Key_Tab)
        self.assertEqual(self.text(), '        a\n        b')
        # The selection kept its direction
        cur = self.editor.textCursor()
        self.assertLess(cur.position(), cur.anchor())

    def test_tab_in_one_line_inserts_spaces(self):
        self.set_text('ab')
        self.select(1, 1)
        QTest.keyClick(self.editor, Qt.Key_Tab)
        self.assertEqual(self.text(), 'a   b')

    def test_shift_tab_dedents_selected_lines(self):
        self.set_text('        a\n  b\nc\n      d\n\tE')
        self.select(self.offset(0, 3), self.offset(4, 1))
        QTest.keyClick(self.editor, Qt.Key_Backtab)
        # Each line goes down to the indent level below its own
        self.assertEqual(self.text(), '    a\nb\nc\n    d\nE')

    def test_shift_tab_without_selection_dedents_line(self):
        self.set_text('x\n        speak;a')
        self.select(self.offset(1, 12), self.offset(1, 12))
        QTest.keyClick(self.editor, Qt.Key_Backtab)
        self.assertEqual(self.text(), 'x\n    speak;a')
        self.assertEqual(self.editor.textCursor().position(), self.offset(1, 8))

    def test_one_undo_step(self):
        self.set_text('a\nb\nc')
        self.editor.document().clearUndoRedoStacks()
        self.select(self.offset(0), self.offset(2, 1))
        QTest.keyClick(self.editor, Qt.Key_Tab)
        self.editor.undo()
        self.assertEqual(self.text(), 'a\nb\nc')


if __name__ == '__main__':
    unittest.main()
