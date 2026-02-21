"""TriggerEditorDialog — list/edit triggers with actions."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFormLayout,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QPushButton,
    QSpinBox,
    QWidget,
)

from wintermux.automation.models import (
    MatchType,
    TriggerAction,
    TriggerActionType,
    TriggerDef,
)
from wintermux.ui.list_editor_base import ListEditorDialog, TitledListPanel


class TriggerEditorDialog(ListEditorDialog[TriggerDef]):
    """List + edit form for trigger definitions."""

    def __init__(self, triggers: list[TriggerDef], parent: QWidget | None = None) -> None:
        super().__init__(
            triggers,
            title="Triggers",
            min_size=(650, 450),
            list_width=200,
            parent=parent,
        )

    # ------------------------------------------------------------------
    # Copy — deep-copy mutable actions list, clear compiled cache
    # ------------------------------------------------------------------

    def _copy_item(self, item: TriggerDef) -> TriggerDef:
        return replace(
            item,
            actions=[replace(a) for a in item.actions],
            _compiled=None,
        )

    # ------------------------------------------------------------------
    # Hooks
    # ------------------------------------------------------------------

    def _build_form(self, container: QWidget) -> None:
        form = QFormLayout(container)

        self._name_edit = QLineEdit()
        form.addRow("Name:", self._name_edit)

        self._pattern_edit = QLineEdit()
        form.addRow("Pattern:", self._pattern_edit)

        self._match_type_combo = QComboBox()
        self._match_type_combo.addItems(["Wildcard", "Regex", "Exact"])
        form.addRow("Match Type:", self._match_type_combo)

        self._group_edit = QLineEdit()
        form.addRow("Group:", self._group_edit)

        self._sequence_spin = QSpinBox()
        self._sequence_spin.setRange(1, 10000)
        form.addRow("Sequence:", self._sequence_spin)

        self._enabled_check = QCheckBox("Enabled")
        form.addRow("", self._enabled_check)

        self._stop_check = QCheckBox("Stop Processing")
        form.addRow("", self._stop_check)

        self._one_shot_check = QCheckBox("One-Shot")
        form.addRow("", self._one_shot_check)

        self._ignore_case_check = QCheckBox("Ignore Case")
        form.addRow("", self._ignore_case_check)

        self._expand_vars_check = QCheckBox("Expand Variables")
        form.addRow("", self._expand_vars_check)

        # Actions sub-list — titled border panel with ➕/➖ footer
        action_panel = TitledListPanel("Actions")
        action_panel.setMaximumHeight(130)
        self._action_list = QListWidget()
        action_panel.content_layout().addWidget(self._action_list)

        action_footer = QWidget()
        action_footer_layout = QHBoxLayout(action_footer)
        action_footer_layout.setContentsMargins(2, 0, 2, 0)
        action_footer_layout.setSpacing(4)
        add_action_btn = QPushButton("\u2795")
        add_action_btn.clicked.connect(self._add_action)
        remove_action_btn = QPushButton("\u2796")
        remove_action_btn.clicked.connect(self._remove_action)
        action_footer_layout.addWidget(add_action_btn)
        action_footer_layout.addWidget(remove_action_btn)
        action_panel.set_footer(action_footer)

        form.addRow("", action_panel)

        # Action detail fields
        self._action_detail_container = QWidget()
        detail_form = QFormLayout(self._action_detail_container)
        detail_form.setContentsMargins(0, 0, 0, 0)

        self._action_type_combo = QComboBox()
        self._action_type_combo.addItems([
            "Send", "Highlight", "Highlight Word",
            "Omit from Output", "Omit from Log", "Script", "Sound",
        ])
        detail_form.addRow("Action Type:", self._action_type_combo)

        self._action_value_edit = QLineEdit()
        detail_form.addRow("Value:", self._action_value_edit)

        color_row = QHBoxLayout()
        self._fg_btn = QPushButton("FG Color")
        self._fg_btn.clicked.connect(self._pick_fg)
        self._bg_btn = QPushButton("BG Color")
        self._bg_btn.clicked.connect(self._pick_bg)
        self._bold_check = QCheckBox("Bold")
        color_row.addWidget(self._fg_btn)
        color_row.addWidget(self._bg_btn)
        color_row.addWidget(self._bold_check)
        detail_form.addRow("", color_row)

        form.addRow(self._action_detail_container)
        self._action_detail_opacity = QGraphicsOpacityEffect(self._action_detail_container)
        self._action_detail_container.setGraphicsEffect(self._action_detail_opacity)
        self._show_action_details(False)

        # Current action state
        self._current_fg: tuple[int, int, int] | None = None
        self._current_bg: tuple[int, int, int] | None = None
        self._current_action_row: int = -1

        # Wire action list selection
        self._action_list.currentRowChanged.connect(self._on_action_row_changed)

    def _item_label(self, item: TriggerDef) -> str:
        return item.name or "(unnamed)"

    def _make_default(self) -> TriggerDef:
        return TriggerDef(name="New Trigger", pattern="")

    def _load_item(self, item: TriggerDef) -> None:
        self._name_edit.setText(item.name)
        self._pattern_edit.setText(item.pattern)
        self._match_type_combo.setCurrentIndex(
            [MatchType.WILDCARD, MatchType.REGEX, MatchType.EXACT].index(item.match_type)
        )
        self._group_edit.setText(item.group)
        self._sequence_spin.setValue(item.sequence)
        self._enabled_check.setChecked(item.enabled)
        self._stop_check.setChecked(item.stop_processing)
        self._one_shot_check.setChecked(item.one_shot)
        self._ignore_case_check.setChecked(item.ignore_case)
        self._expand_vars_check.setChecked(item.expand_variables)
        self._populate_actions(item)

    def _save_current(self) -> None:
        idx = self._current_index
        if idx < 0 or idx >= len(self._items):
            return
        t = self._items[idx]
        t.name = self._name_edit.text()
        t.pattern = self._pattern_edit.text()
        t.match_type = [MatchType.WILDCARD, MatchType.REGEX, MatchType.EXACT][
            self._match_type_combo.currentIndex()
        ]
        t.group = self._group_edit.text()
        t.sequence = self._sequence_spin.value()
        t.enabled = self._enabled_check.isChecked()
        t.stop_processing = self._stop_check.isChecked()
        t.one_shot = self._one_shot_check.isChecked()
        t.ignore_case = self._ignore_case_check.isChecked()
        t.expand_variables = self._expand_vars_check.isChecked()

        # Save current action
        action_row = self._current_action_row
        if 0 <= action_row < len(t.actions) and self._action_detail_container.isEnabled():
            self._save_current_action(t.actions[action_row])

        # Update list item text
        item = self._list.item(idx)
        if item:
            item.setText(self._item_label(t))

    # ------------------------------------------------------------------
    # Trigger-specific: action sub-list
    # ------------------------------------------------------------------

    def _show_action_details(self, active: bool) -> None:
        self._action_detail_opacity.setOpacity(1.0 if active else 0.3)
        self._action_detail_container.setEnabled(active)
        if not active:
            self._current_fg = None
            self._current_bg = None

    def _populate_actions(self, t: TriggerDef) -> None:
        self._current_action_row = -1
        self._action_list.clear()
        for a in t.actions:
            self._action_list.addItem(a.action_type.value)
        if t.actions:
            self._action_list.setCurrentRow(0)
        else:
            self._show_action_details(False)

    def _on_action_row_changed(self, row: int) -> None:
        if self._current_index < 0 or self._current_index >= len(self._items):
            self._show_action_details(False)
            self._current_action_row = -1
            return
        t = self._items[self._current_index]
        # Save previous action before loading the new one
        prev = self._current_action_row
        if 0 <= prev < len(t.actions) and self._action_detail_container.isEnabled():
            self._save_current_action(t.actions[prev])
        self._current_action_row = row
        if 0 <= row < len(t.actions):
            self._show_action_details(True)
            a = t.actions[row]
            type_map = {
                TriggerActionType.SEND: 0, TriggerActionType.HIGHLIGHT: 1,
                TriggerActionType.HIGHLIGHT_WORD: 2, TriggerActionType.OMIT_FROM_OUTPUT: 3,
                TriggerActionType.OMIT_FROM_LOG: 4, TriggerActionType.SCRIPT: 5,
                TriggerActionType.SOUND: 6,
            }
            self._action_type_combo.setCurrentIndex(type_map.get(a.action_type, 0))
            self._action_value_edit.setText(a.value)
            self._current_fg = a.fg
            self._current_bg = a.bg
            self._bold_check.setChecked(a.bold or False)
            self._update_color_buttons()
        else:
            self._show_action_details(False)

    def _update_color_buttons(self) -> None:
        if self._current_fg:
            r, g, b = self._current_fg
            self._fg_btn.setStyleSheet(f"background-color: rgb({r},{g},{b});")
        else:
            self._fg_btn.setStyleSheet("")
        if self._current_bg:
            r, g, b = self._current_bg
            self._bg_btn.setStyleSheet(f"background-color: rgb({r},{g},{b});")
        else:
            self._bg_btn.setStyleSheet("")

    def _pick_fg(self) -> None:
        initial = QColor(*self._current_fg) if self._current_fg else QColor(255, 255, 255)
        color = QColorDialog.getColor(initial, self, "Foreground Color")
        if color.isValid():
            self._current_fg = (color.red(), color.green(), color.blue())
            self._update_color_buttons()

    def _pick_bg(self) -> None:
        initial = QColor(*self._current_bg) if self._current_bg else QColor(0, 0, 0)
        color = QColorDialog.getColor(initial, self, "Background Color")
        if color.isValid():
            self._current_bg = (color.red(), color.green(), color.blue())
            self._update_color_buttons()

    def _save_current_action(self, action: TriggerAction) -> None:
        type_list = [
            TriggerActionType.SEND, TriggerActionType.HIGHLIGHT,
            TriggerActionType.HIGHLIGHT_WORD, TriggerActionType.OMIT_FROM_OUTPUT,
            TriggerActionType.OMIT_FROM_LOG, TriggerActionType.SCRIPT,
            TriggerActionType.SOUND,
        ]
        action.action_type = type_list[self._action_type_combo.currentIndex()]
        action.value = self._action_value_edit.text()
        action.fg = self._current_fg
        action.bg = self._current_bg
        action.bold = True if self._bold_check.isChecked() else None

    def _add_action(self) -> None:
        idx = self._current_index
        if idx < 0 or idx >= len(self._items):
            return
        t = self._items[idx]
        a = TriggerAction(action_type=TriggerActionType.SEND)
        t.actions.append(a)
        self._action_list.addItem(a.action_type.value)
        self._action_list.setCurrentRow(len(t.actions) - 1)

    def _remove_action(self) -> None:
        idx = self._current_index
        if idx < 0 or idx >= len(self._items):
            return
        t = self._items[idx]
        row = self._action_list.currentRow()
        if 0 <= row < len(t.actions):
            t.actions.pop(row)
            self._action_list.takeItem(row)
            if not t.actions:
                self._show_action_details(False)

    # ------------------------------------------------------------------
    # Public API (kept for caller compatibility)
    # ------------------------------------------------------------------

    def get_triggers(self) -> list[TriggerDef]:
        return self._items
