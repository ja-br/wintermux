"""CommandInput — resizable command entry with history navigation.

Uses QPlainTextEdit from day one (per ui-design.md migration path note)
so it supports resizing via QSplitter. Enter submits; Shift+Enter inserts
a newline for multi-line commands.
"""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QFontMetricsF, QKeyEvent
from PySide6.QtWidgets import QPlainTextEdit

from wintermux.core.history import CommandHistory


class CommandInput(QPlainTextEdit):
    """White-background command input with Up/Down history navigation."""

    command_submitted = Signal(str)
    macro_requested = Signal(str)

    def __init__(
        self,
        history: CommandHistory,
        font_family: str = "",
        font_size: int = 12,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._history = history

        # Font
        if not font_family:
            font_family = "Menlo" if sys.platform == "darwin" else "Monospace"
        font = QFont(font_family, font_size)
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.setFont(font)

        # Minimal height — splitter controls actual size
        fm = QFontMetricsF(font)
        line_h = int(fm.height())
        self.setMinimumHeight(line_h + 8)

        self.setPlaceholderText("Enter command...")
        self.setTabChangesFocus(True)

    def update_font(self, font_family: str, font_size: int) -> None:
        """Update the display font."""
        if not font_family:
            font_family = "Menlo" if sys.platform == "darwin" else "Monospace"
        font = QFont(font_family, font_size)
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.setFont(font)
        fm = QFontMetricsF(font)
        self.setMinimumHeight(int(fm.height()) + 8)

    @staticmethod
    def _normalize_key(event: QKeyEvent) -> str | None:
        """Normalize a key event to a macro key string, or None if not macro-eligible."""
        key = event.key()
        mods = event.modifiers()

        name = None

        # F1-F12
        if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F12:
            name = f"F{key - Qt.Key.Key_F1 + 1}"
        # Numpad keys (only when KeypadModifier is set)
        elif mods & Qt.KeyboardModifier.KeypadModifier:
            numpad_map = {
                Qt.Key.Key_0: "Numpad0", Qt.Key.Key_1: "Numpad1",
                Qt.Key.Key_2: "Numpad2", Qt.Key.Key_3: "Numpad3",
                Qt.Key.Key_4: "Numpad4", Qt.Key.Key_5: "Numpad5",
                Qt.Key.Key_6: "Numpad6", Qt.Key.Key_7: "Numpad7",
                Qt.Key.Key_8: "Numpad8", Qt.Key.Key_9: "Numpad9",
                Qt.Key.Key_Period: "NumpadDecimal",
            }
            name = numpad_map.get(key)

        if name is None:
            return None

        # Add modifier prefixes
        prefix = ""
        if mods & Qt.KeyboardModifier.ShiftModifier:
            prefix += "Shift+"
        if mods & Qt.KeyboardModifier.ControlModifier:
            prefix += "Ctrl+"
        if mods & Qt.KeyboardModifier.AltModifier:
            prefix += "Alt+"
        return prefix + name

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        mods = event.modifiers()

        # Check for macro-eligible keys first
        macro_key = self._normalize_key(event)
        if macro_key is not None:
            self.macro_requested.emit(macro_key)
            event.accept()
            return

        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if mods & Qt.KeyboardModifier.ShiftModifier:
                # Shift+Enter: insert newline
                super().keyPressEvent(event)
            else:
                # Enter: submit
                text = self.toPlainText()
                self.clear()
                self.command_submitted.emit(text)
        elif key == Qt.Key.Key_Up and not (mods & Qt.KeyboardModifier.ShiftModifier):
            # Only navigate history if cursor is on the first line
            cursor = self.textCursor()
            if cursor.blockNumber() == 0:
                self.setPlainText(self._history.navigate_up(self.toPlainText()))
                self._move_cursor_to_end()
            else:
                super().keyPressEvent(event)
        elif key == Qt.Key.Key_Down and not (mods & Qt.KeyboardModifier.ShiftModifier):
            # Only navigate history if cursor is on the last line
            cursor = self.textCursor()
            if cursor.blockNumber() == self.document().blockCount() - 1:
                self.setPlainText(self._history.navigate_down(self.toPlainText()))
                self._move_cursor_to_end()
            else:
                super().keyPressEvent(event)
        else:
            super().keyPressEvent(event)

    def _move_cursor_to_end(self) -> None:
        cursor = self.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.setTextCursor(cursor)
