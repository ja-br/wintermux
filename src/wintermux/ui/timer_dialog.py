"""TimerEditorDialog — list/edit timer definitions."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QFormLayout,
    QLineEdit,
    QWidget,
)

from wintermux.automation.models import TimerDef
from wintermux.ui.list_editor_base import ListEditorDialog


class TimerEditorDialog(ListEditorDialog[TimerDef]):
    """List + edit form for timer definitions."""

    def __init__(self, timers: list[TimerDef], parent: QWidget | None = None) -> None:
        super().__init__(
            timers,
            title="Timers",
            min_size=(550, 380),
            list_width=180,
            parent=parent,
        )

    # Default _copy_item works — no _compiled, no mutable fields.

    def _build_form(self, container: QWidget) -> None:
        form = QFormLayout(container)

        self._name_edit = QLineEdit()
        form.addRow("Name:", self._name_edit)

        self._interval_spin = QDoubleSpinBox()
        self._interval_spin.setRange(0.1, 86400.0)
        self._interval_spin.setSingleStep(1.0)
        self._interval_spin.setSuffix(" sec")
        form.addRow("Interval:", self._interval_spin)

        self._command_edit = QLineEdit()
        form.addRow("Command:", self._command_edit)

        self._group_edit = QLineEdit()
        form.addRow("Group:", self._group_edit)

        self._enabled_check = QCheckBox("Enabled")
        form.addRow("", self._enabled_check)

        self._one_shot_check = QCheckBox("One-Shot")
        form.addRow("", self._one_shot_check)

        self._active_disconnected_check = QCheckBox("Active When Disconnected")
        form.addRow("", self._active_disconnected_check)

    def _item_label(self, item: TimerDef) -> str:
        return item.name or "(unnamed)"

    def _make_default(self) -> TimerDef:
        return TimerDef(name="New Timer", interval_seconds=60.0)

    def _load_item(self, item: TimerDef) -> None:
        self._name_edit.setText(item.name)
        self._interval_spin.setValue(item.interval_seconds)
        self._command_edit.setText(item.action)
        self._group_edit.setText(item.group)
        self._enabled_check.setChecked(item.enabled)
        self._one_shot_check.setChecked(item.one_shot)
        self._active_disconnected_check.setChecked(item.active_when_disconnected)

    def _save_current(self) -> None:
        idx = self._current_index
        if idx < 0 or idx >= len(self._items):
            return
        t = self._items[idx]
        t.name = self._name_edit.text()
        t.interval_seconds = self._interval_spin.value()
        t.action = self._command_edit.text()
        t.group = self._group_edit.text()
        t.enabled = self._enabled_check.isChecked()
        t.one_shot = self._one_shot_check.isChecked()
        t.active_when_disconnected = self._active_disconnected_check.isChecked()
        item = self._list.item(idx)
        if item:
            item.setText(self._item_label(t))

    def get_timers(self) -> list[TimerDef]:
        return self._items
