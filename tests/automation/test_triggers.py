"""Tests for TriggerEngine."""

from wintermux.automation.models import (
    MatchType,
    TriggerAction,
    TriggerActionType,
    TriggerDef,
)
from wintermux.automation.triggers import TriggerEngine
from wintermux.core.text import Line, TextSpan


def _line(text: str) -> Line:
    return Line(spans=[TextSpan(text=text)])


class TestTriggerEvaluate:
    def test_wildcard_match_with_captures(self):
        engine = TriggerEngine()
        engine.load([TriggerDef(name="greet", pattern="* says *")])
        matches = engine.evaluate(_line("Bob says hello"))
        assert len(matches) == 1
        assert matches[0].captures == ["Bob", "hello"]
        assert matches[0].matched_text == "Bob says hello"

    def test_regex_match(self):
        engine = TriggerEngine()
        engine.load([TriggerDef(
            name="exp", pattern=r"You gain (\d+) exp", match_type=MatchType.REGEX,
        )])
        matches = engine.evaluate(_line("You gain 100 experience"))
        assert len(matches) == 1
        assert matches[0].captures == ["100"]

    def test_exact_match(self):
        engine = TriggerEngine()
        engine.load([TriggerDef(
            name="quit", pattern="You have been disconnected.",
            match_type=MatchType.EXACT,
        )])
        matches = engine.evaluate(_line("You have been disconnected."))
        assert len(matches) == 1
        assert engine.evaluate(_line("Some other text")) == []

    def test_sequence_ordering(self):
        engine = TriggerEngine()
        engine.load([
            TriggerDef(name="second", pattern="*", sequence=200),
            TriggerDef(name="first", pattern="*", sequence=50),
        ])
        matches = engine.evaluate(_line("anything"))
        assert len(matches) == 2
        assert matches[0].trigger.name == "first"
        assert matches[1].trigger.name == "second"

    def test_stop_processing(self):
        engine = TriggerEngine()
        engine.load([
            TriggerDef(name="first", pattern="*", sequence=50, stop_processing=True),
            TriggerDef(name="second", pattern="*", sequence=100),
        ])
        matches = engine.evaluate(_line("test"))
        assert len(matches) == 1
        assert matches[0].trigger.name == "first"

    def test_disabled_skipped(self):
        engine = TriggerEngine()
        engine.load([
            TriggerDef(name="off", pattern="*", enabled=False),
            TriggerDef(name="on", pattern="*"),
        ])
        matches = engine.evaluate(_line("test"))
        assert len(matches) == 1
        assert matches[0].trigger.name == "on"

    def test_group_disable(self):
        engine = TriggerEngine()
        engine.load([
            TriggerDef(name="a", pattern="*", group="combat"),
            TriggerDef(name="b", pattern="*", group="combat"),
            TriggerDef(name="c", pattern="*", group="social"),
        ])
        engine.enable_group("combat", False)
        matches = engine.evaluate(_line("test"))
        assert len(matches) == 1
        assert matches[0].trigger.name == "c"

    def test_one_shot_auto_disable(self):
        engine = TriggerEngine()
        engine.load([TriggerDef(name="once", pattern="*", one_shot=True)])
        matches = engine.evaluate(_line("first"))
        assert len(matches) == 1
        # Now disabled
        matches = engine.evaluate(_line("second"))
        assert len(matches) == 0

    def test_invalid_pattern_skipped(self):
        engine = TriggerEngine()
        engine.load([
            TriggerDef(name="bad", pattern="[invalid", match_type=MatchType.REGEX),
            TriggerDef(name="good", pattern="hello"),
        ])
        matches = engine.evaluate(_line("hello"))
        assert len(matches) == 1
        assert matches[0].trigger.name == "good"

    def test_multiple_matches(self):
        engine = TriggerEngine()
        engine.load([
            TriggerDef(name="a", pattern="*"),
            TriggerDef(name="b", pattern="test*"),
        ])
        matches = engine.evaluate(_line("test line"))
        assert len(matches) == 2

    def test_no_match(self):
        engine = TriggerEngine()
        engine.load([TriggerDef(name="x", pattern="xyz*")])
        assert engine.evaluate(_line("abc")) == []


class TestTriggerIgnoreCase:
    def test_ignore_case_wildcard(self):
        engine = TriggerEngine()
        engine.load([TriggerDef(
            name="greet", pattern="* says *", ignore_case=True,
        )])
        matches = engine.evaluate(_line("BOB SAYS HELLO"))
        assert len(matches) == 1
        assert matches[0].captures == ["BOB", "HELLO"]

    def test_ignore_case_exact(self):
        engine = TriggerEngine()
        engine.load([TriggerDef(
            name="quit", pattern="quit",
            match_type=MatchType.EXACT, ignore_case=True,
        )])
        assert len(engine.evaluate(_line("QUIT"))) == 1
        assert len(engine.evaluate(_line("Quit"))) == 1

    def test_case_sensitive_by_default(self):
        engine = TriggerEngine()
        engine.load([TriggerDef(name="x", pattern="hello")])
        assert engine.evaluate(_line("HELLO")) == []


class TestTriggerMatchStats:
    def test_n_matched_increments(self):
        engine = TriggerEngine()
        engine.load([TriggerDef(name="x", pattern="*")])
        engine.evaluate(_line("first"))
        engine.evaluate(_line("second"))
        assert engine.triggers[0].n_matched == 2

    def test_last_matched_set(self):
        engine = TriggerEngine()
        engine.load([TriggerDef(name="x", pattern="*")])
        assert engine.triggers[0].last_matched == 0.0
        engine.evaluate(_line("test"))
        assert engine.triggers[0].last_matched > 0.0

    def test_no_match_no_increment(self):
        engine = TriggerEngine()
        engine.load([TriggerDef(name="x", pattern="xyz*")])
        engine.evaluate(_line("abc"))
        assert engine.triggers[0].n_matched == 0


class TestTriggerManagement:
    def test_add_trigger(self):
        engine = TriggerEngine()
        engine.add(TriggerDef(name="new", pattern="hello"))
        assert len(engine.triggers) == 1

    def test_remove_trigger(self):
        engine = TriggerEngine()
        engine.load([TriggerDef(name="x", pattern="hello")])
        assert engine.remove("x") is True
        assert len(engine.triggers) == 0

    def test_remove_not_found(self):
        engine = TriggerEngine()
        assert engine.remove("nope") is False

    def test_enable_trigger(self):
        engine = TriggerEngine()
        engine.load([TriggerDef(name="x", pattern="hello", enabled=False)])
        assert engine.enable("x", True) is True
        assert engine.triggers[0].enabled is True

    def test_enable_not_found(self):
        engine = TriggerEngine()
        assert engine.enable("nope", True) is False

    def test_config_triggers_filters_origin(self):
        engine = TriggerEngine()
        engine.load([
            TriggerDef(name="cfg", pattern="*", origin="config"),
            TriggerDef(name="scr", pattern="*", origin="script"),
        ])
        assert len(engine.config_triggers()) == 1
        assert engine.config_triggers()[0].name == "cfg"
