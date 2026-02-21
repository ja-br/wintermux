"""Tests for automation data models."""

from wintermux.automation.models import (
    AliasDef,
    AliasMatchScope,
    MacroDef,
    MatchType,
    TimerDef,
    TriggerAction,
    TriggerActionType,
    TriggerDef,
    TriggerMatch,
)


class TestEnums:
    def test_match_type_values(self):
        assert MatchType.WILDCARD.value == "wildcard"
        assert MatchType.REGEX.value == "regex"
        assert MatchType.EXACT.value == "exact"

    def test_alias_match_scope_values(self):
        assert AliasMatchScope.START.value == "start"
        assert AliasMatchScope.ANYWHERE.value == "anywhere"
        assert AliasMatchScope.EXACT.value == "exact"

    def test_trigger_action_type_values(self):
        assert TriggerActionType.SEND.value == "send"
        assert TriggerActionType.HIGHLIGHT.value == "highlight"
        assert TriggerActionType.HIGHLIGHT_WORD.value == "highlight_word"
        assert TriggerActionType.OMIT_FROM_OUTPUT.value == "omit_from_output"
        assert TriggerActionType.OMIT_FROM_LOG.value == "omit_from_log"
        assert TriggerActionType.SCRIPT.value == "script"
        assert TriggerActionType.SOUND.value == "sound"


class TestTriggerDef:
    def test_defaults(self):
        t = TriggerDef(name="test", pattern="hello *")
        assert t.match_type == MatchType.WILDCARD
        assert t.actions == []
        assert t.enabled is True
        assert t.group == ""
        assert t.sequence == 100
        assert t.stop_processing is False
        assert t.one_shot is False
        assert t.origin == "config"
        assert t._compiled is None

    def test_with_actions(self):
        action = TriggerAction(
            action_type=TriggerActionType.HIGHLIGHT,
            fg=(255, 0, 0),
            bold=True,
        )
        t = TriggerDef(name="red", pattern="danger", actions=[action])
        assert len(t.actions) == 1
        assert t.actions[0].fg == (255, 0, 0)
        assert t.actions[0].bold is True


class TestAliasDef:
    def test_defaults(self):
        a = AliasDef(name="test", pattern="go *", replacement="walk %1")
        assert a.match_type == MatchType.WILDCARD
        assert a.match_scope == AliasMatchScope.START
        assert a.enabled is True
        assert a.group == ""
        assert a.sequence == 100
        assert a.origin == "config"
        assert a._compiled is None


class TestTimerDef:
    def test_defaults(self):
        t = TimerDef(name="heal", interval_seconds=30.0)
        assert t.action == ""
        assert t.script_function == ""
        assert t.enabled is True
        assert t.one_shot is False
        assert t.group == ""
        assert t.origin == "config"


class TestMacroDef:
    def test_defaults(self):
        m = MacroDef(key="F2", command="look")
        assert m.script_function == ""
        assert m.enabled is True


class TestTriggerMatch:
    def test_defaults(self):
        t = TriggerDef(name="test", pattern="*")
        m = TriggerMatch(trigger=t, matched_text="hello")
        assert m.captures == []

    def test_with_captures(self):
        t = TriggerDef(name="test", pattern="* says *")
        m = TriggerMatch(trigger=t, matched_text="Bob says hi", captures=["Bob", "hi"])
        assert m.captures == ["Bob", "hi"]
