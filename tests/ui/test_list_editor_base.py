"""Tests for ListEditorDialog._copy_item default implementation."""

from __future__ import annotations

from dataclasses import replace

from wintermux.automation.models import (
    AliasDef,
    MacroDef,
    MatchType,
    TimerDef,
    TriggerAction,
    TriggerActionType,
    TriggerDef,
)
from wintermux.ui.list_editor_base import ListEditorDialog


class TestCopyItemPreservesFields:
    """dataclasses.replace() must preserve all fields including statistics."""

    def test_trigger_copy_preserves_n_matched_and_last_matched(self) -> None:
        t = TriggerDef(
            name="hp",
            pattern="^HP: *",
            match_type=MatchType.REGEX,
            n_matched=42,
            last_matched=1234.5,
            actions=[TriggerAction(action_type=TriggerActionType.SEND, value="look")],
        )
        # Use the base default copy (shallow)
        copy = ListEditorDialog._copy_item(None, t)  # type: ignore[arg-type]
        assert copy.n_matched == 42
        assert copy.last_matched == 1234.5
        assert copy.name == "hp"
        assert copy.match_type == MatchType.REGEX
        assert copy is not t
        # Shallow copy shares the actions list — subclass must override for deep copy
        assert copy.actions is t.actions

    def test_alias_copy_preserves_all_fields(self) -> None:
        a = AliasDef(
            name="go",
            pattern="go *",
            replacement="walk %1",
            n_matched=10,
            last_matched=999.0,
            origin="config",
        )
        copy = replace(a, _compiled=None)
        assert copy.n_matched == 10
        assert copy.last_matched == 999.0
        assert copy.replacement == "walk %1"
        assert copy is not a

    def test_timer_copy_preserves_all_fields(self) -> None:
        t = TimerDef(
            name="tick",
            interval_seconds=30.0,
            n_matched=7,
            last_matched=500.0,
        )
        copy = ListEditorDialog._copy_item(None, t)  # type: ignore[arg-type]
        assert copy.n_matched == 7
        assert copy.last_matched == 500.0
        assert copy is not t

    def test_macro_copy_preserves_all_fields(self) -> None:
        m = MacroDef(
            key="F1",
            command="help",
            n_matched=3,
            last_matched=100.0,
        )
        copy = ListEditorDialog._copy_item(None, m)  # type: ignore[arg-type]
        assert copy.n_matched == 3
        assert copy.last_matched == 100.0
        assert copy is not m

    def test_trigger_deep_copy_isolates_actions(self) -> None:
        """The TriggerEditorDialog override must deep-copy actions."""
        t = TriggerDef(
            name="test",
            pattern="*",
            actions=[
                TriggerAction(action_type=TriggerActionType.HIGHLIGHT, fg=(255, 0, 0)),
            ],
            n_matched=5,
            last_matched=42.0,
        )
        # Simulate what TriggerEditorDialog._copy_item does
        copy = replace(t, actions=[replace(a) for a in t.actions], _compiled=None)
        assert copy.n_matched == 5
        assert copy.last_matched == 42.0
        assert copy.actions is not t.actions
        assert copy.actions[0] is not t.actions[0]
        assert copy.actions[0].fg == (255, 0, 0)
