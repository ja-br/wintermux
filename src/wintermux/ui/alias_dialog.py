"""AliasEditorDialog — list/edit alias definitions."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QLineEdit,
    QSpinBox,
    QWidget,
)

from wintermux.automation.models import AliasDef, AliasMatchScope, MatchType
from wintermux.ui.list_editor_base import ListEditorDialog


class AliasEditorDialog(ListEditorDialog[AliasDef]):
    """List + edit form for alias definitions."""

    def __init__(self, aliases: list[AliasDef], parent: QWidget | None = None) -> None:
        super().__init__(
            aliases,
            title="Aliases",
            min_size=(600, 400),
            list_width=200,
            parent=parent,
        )

    def _copy_item(self, item: AliasDef) -> AliasDef:
        return replace(item, _compiled=None)

    def _build_form(self, container: QWidget) -> None:
        form = QFormLayout(container)

        self._name_edit = QLineEdit()
        form.addRow("Name:", self._name_edit)

        self._pattern_edit = QLineEdit()
        form.addRow("Pattern:", self._pattern_edit)

        self._replacement_edit = QLineEdit()
        form.addRow("Replacement:", self._replacement_edit)

        self._match_type_combo = QComboBox()
        self._match_type_combo.addItems(["Wildcard", "Regex", "Exact"])
        form.addRow("Match Type:", self._match_type_combo)

        self._match_scope_combo = QComboBox()
        self._match_scope_combo.addItems(["Start", "Anywhere", "Exact"])
        form.addRow("Match Scope:", self._match_scope_combo)

        self._group_edit = QLineEdit()
        form.addRow("Group:", self._group_edit)

        self._sequence_spin = QSpinBox()
        self._sequence_spin.setRange(1, 10000)
        form.addRow("Sequence:", self._sequence_spin)

        self._enabled_check = QCheckBox("Enabled")
        form.addRow("", self._enabled_check)

        self._ignore_case_check = QCheckBox("Ignore Case")
        form.addRow("", self._ignore_case_check)

        self._keep_evaluating_check = QCheckBox("Keep Evaluating")
        form.addRow("", self._keep_evaluating_check)

        self._omit_output_check = QCheckBox("Omit from Output")
        form.addRow("", self._omit_output_check)

        self._omit_history_check = QCheckBox("Omit from Command History")
        form.addRow("", self._omit_history_check)

    def _item_label(self, item: AliasDef) -> str:
        return item.name or "(unnamed)"

    def _make_default(self) -> AliasDef:
        return AliasDef(name="New Alias", pattern="", replacement="")

    def _load_item(self, item: AliasDef) -> None:
        self._name_edit.setText(item.name)
        self._pattern_edit.setText(item.pattern)
        self._replacement_edit.setText(item.replacement)
        self._match_type_combo.setCurrentIndex(
            [MatchType.WILDCARD, MatchType.REGEX, MatchType.EXACT].index(item.match_type)
        )
        self._match_scope_combo.setCurrentIndex(
            [AliasMatchScope.START, AliasMatchScope.ANYWHERE, AliasMatchScope.EXACT].index(item.match_scope)
        )
        self._group_edit.setText(item.group)
        self._sequence_spin.setValue(item.sequence)
        self._enabled_check.setChecked(item.enabled)
        self._ignore_case_check.setChecked(item.ignore_case)
        self._keep_evaluating_check.setChecked(item.keep_evaluating)
        self._omit_output_check.setChecked(item.omit_from_output)
        self._omit_history_check.setChecked(item.omit_from_command_history)

    def _save_current(self) -> None:
        idx = self._current_index
        if idx < 0 or idx >= len(self._items):
            return
        a = self._items[idx]
        a.name = self._name_edit.text()
        a.pattern = self._pattern_edit.text()
        a.replacement = self._replacement_edit.text()
        a.match_type = [MatchType.WILDCARD, MatchType.REGEX, MatchType.EXACT][
            self._match_type_combo.currentIndex()
        ]
        a.match_scope = [AliasMatchScope.START, AliasMatchScope.ANYWHERE, AliasMatchScope.EXACT][
            self._match_scope_combo.currentIndex()
        ]
        a.group = self._group_edit.text()
        a.sequence = self._sequence_spin.value()
        a.enabled = self._enabled_check.isChecked()
        a.ignore_case = self._ignore_case_check.isChecked()
        a.keep_evaluating = self._keep_evaluating_check.isChecked()
        a.omit_from_output = self._omit_output_check.isChecked()
        a.omit_from_command_history = self._omit_history_check.isChecked()
        item = self._list.item(idx)
        if item:
            item.setText(self._item_label(a))

    def get_aliases(self) -> list[AliasDef]:
        return self._items
