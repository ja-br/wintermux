"""MacroEditorDialog — list/edit macro key bindings."""

from __future__ import annotations

from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QLineEdit,
    QWidget,
)

from wintermux.automation.models import MacroDef, MacroSendType
from wintermux.ui.command_input import CommandInput
from wintermux.ui.list_editor_base import ListEditorDialog


class _KeyCaptureEdit(QLineEdit):
    """QLineEdit that captures a key press and displays the normalized key string."""

    def keyPressEvent(self, event: QKeyEvent) -> None:
        normalized = CommandInput._normalize_key(event)
        if normalized:
            self.setText(normalized)
            event.accept()
        else:
            super().keyPressEvent(event)


class MacroEditorDialog(ListEditorDialog[MacroDef]):
    """List + edit form for macro definitions."""

    _SEND_TYPE_LIST = [
        MacroSendType.SEND_NOW,
        MacroSendType.REPLACE_COMMAND,
        MacroSendType.ADD_TO_COMMAND,
    ]

    def __init__(self, macros: list[MacroDef], parent: QWidget | None = None) -> None:
        super().__init__(
            macros,
            title="Macros",
            min_size=(500, 350),
            list_width=180,
            parent=parent,
        )

    # Default _copy_item works — no _compiled, no mutable fields.

    def _build_form(self, container: QWidget) -> None:
        form = QFormLayout(container)

        self._key_edit = _KeyCaptureEdit()
        self._key_edit.setPlaceholderText("Press a key (F1-F12, Numpad)...")
        form.addRow("Key Binding:", self._key_edit)

        self._command_edit = QLineEdit()
        form.addRow("Command:", self._command_edit)

        self._send_type_combo = QComboBox()
        self._send_type_combo.addItems(["Send Now", "Replace Command", "Add to Command"])
        form.addRow("Send Type:", self._send_type_combo)

        self._enabled_check = QCheckBox("Enabled")
        form.addRow("", self._enabled_check)

    def _item_label(self, item: MacroDef) -> str:
        if item.command:
            return f"{item.key}: {item.command}"
        return item.key or "(unbound)"

    def _make_default(self) -> MacroDef:
        return MacroDef(key="", command="")

    def _load_item(self, item: MacroDef) -> None:
        self._key_edit.setText(item.key)
        self._command_edit.setText(item.command)
        self._send_type_combo.setCurrentIndex(
            self._SEND_TYPE_LIST.index(item.send_type)
        )
        self._enabled_check.setChecked(item.enabled)

    def _save_current(self) -> None:
        idx = self._current_index
        if idx < 0 or idx >= len(self._items):
            return
        m = self._items[idx]
        m.key = self._key_edit.text()
        m.command = self._command_edit.text()
        m.send_type = self._SEND_TYPE_LIST[self._send_type_combo.currentIndex()]
        m.enabled = self._enabled_check.isChecked()
        item = self._list.item(idx)
        if item:
            item.setText(self._item_label(m))

    def get_macros(self) -> list[MacroDef]:
        return self._items
