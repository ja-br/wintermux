"""Tests for AliasEngine."""

from wintermux.automation.aliases import AliasEngine
from wintermux.automation.models import AliasDef, AliasMatchScope, MatchType


class TestAliasExpand:
    def test_wildcard_expand(self):
        engine = AliasEngine()
        engine.load([AliasDef(name="go", pattern="go *", replacement="walk %1")])
        result = engine.expand("go north")
        assert result.matched is True
        assert result.text == "walk north"

    def test_regex_expand(self):
        engine = AliasEngine()
        engine.load([AliasDef(
            name="shout", pattern=r"^shout (.+)",
            replacement="say loudly %1", match_type=MatchType.REGEX,
        )])
        result = engine.expand("shout hello")
        assert result.matched is True
        assert result.text == "say loudly hello"

    def test_exact_expand(self):
        engine = AliasEngine()
        engine.load([AliasDef(
            name="l", pattern="l", replacement="look",
            match_type=MatchType.EXACT,
        )])
        result = engine.expand("l")
        assert result.matched is True
        assert result.text == "look"

    def test_match_scope_start(self):
        engine = AliasEngine()
        engine.load([AliasDef(
            name="go", pattern="go *", replacement="walk %1",
            match_scope=AliasMatchScope.START,
        )])
        result = engine.expand("go north")
        assert result.matched is True
        # Should NOT match if not at start
        result2 = engine.expand("let's go north")
        assert result2.matched is False

    def test_match_scope_anywhere(self):
        engine = AliasEngine()
        engine.load([AliasDef(
            name="go", pattern="go *", replacement="walk %1",
            match_scope=AliasMatchScope.ANYWHERE,
        )])
        result = engine.expand("let's go north")
        assert result.matched is True
        assert result.text == "walk north"

    def test_match_scope_exact(self):
        engine = AliasEngine()
        engine.load([AliasDef(
            name="l", pattern="l", replacement="look",
            match_scope=AliasMatchScope.EXACT,
        )])
        result = engine.expand("l")
        assert result.matched is True
        result2 = engine.expand("look")
        assert result2.matched is False

    def test_variable_expansion(self):
        engine = AliasEngine()
        engine.load([AliasDef(
            name="attack", pattern="attack", replacement="kill @target",
        )])
        result = engine.expand("attack", variables={"target": "dragon"})
        assert result.matched is True
        assert result.text == "kill dragon"

    def test_no_match_returns_original(self):
        engine = AliasEngine()
        engine.load([AliasDef(name="go", pattern="go *", replacement="walk %1")])
        result = engine.expand("look")
        assert result.matched is False
        assert result.text == "look"

    def test_disabled_skipped(self):
        engine = AliasEngine()
        engine.load([AliasDef(
            name="go", pattern="go *", replacement="walk %1", enabled=False,
        )])
        result = engine.expand("go north")
        assert result.matched is False
        assert result.text == "go north"

    def test_first_match_wins(self):
        engine = AliasEngine()
        engine.load([
            AliasDef(name="a", pattern="go *", replacement="walk %1", sequence=50),
            AliasDef(name="b", pattern="go *", replacement="run %1", sequence=100),
        ])
        result = engine.expand("go north")
        assert result.matched is True
        assert result.text == "walk north"


class TestAliasIgnoreCase:
    def test_ignore_case_match(self):
        engine = AliasEngine()
        engine.load([AliasDef(
            name="go", pattern="go *", replacement="walk %1",
            ignore_case=True,
        )])
        result = engine.expand("GO NORTH")
        assert result.matched is True
        assert result.text == "walk NORTH"

    def test_case_sensitive_by_default(self):
        engine = AliasEngine()
        engine.load([AliasDef(name="go", pattern="go *", replacement="walk %1")])
        result = engine.expand("GO NORTH")
        assert result.matched is False


class TestAliasKeepEvaluating:
    def test_keep_evaluating_chains_aliases(self):
        engine = AliasEngine()
        engine.load([
            AliasDef(
                name="first", pattern="attack", replacement="kill @target",
                sequence=50, keep_evaluating=True,
            ),
            AliasDef(
                name="second", pattern="kill *", replacement="cast fireball %1",
                sequence=100,
            ),
        ])
        result = engine.expand("attack", variables={"target": "dragon"})
        assert result.matched is True
        assert result.text == "cast fireball dragon"

    def test_no_keep_evaluating_stops_at_first(self):
        engine = AliasEngine()
        engine.load([
            AliasDef(
                name="first", pattern="attack", replacement="kill dragon",
                sequence=50,
            ),
            AliasDef(
                name="second", pattern="kill *", replacement="cast fireball %1",
                sequence=100,
            ),
        ])
        result = engine.expand("attack")
        assert result.text == "kill dragon"


class TestAliasOmitFlags:
    def test_omit_from_output(self):
        engine = AliasEngine()
        engine.load([AliasDef(
            name="secret", pattern="secret", replacement="hidden",
            omit_from_output=True,
        )])
        result = engine.expand("secret")
        assert result.matched is True
        assert result.omit_from_output is True

    def test_omit_from_command_history(self):
        engine = AliasEngine()
        engine.load([AliasDef(
            name="pw", pattern="pw", replacement="password123",
            omit_from_command_history=True,
        )])
        result = engine.expand("pw")
        assert result.matched is True
        assert result.omit_from_command_history is True

    def test_no_omit_by_default(self):
        engine = AliasEngine()
        engine.load([AliasDef(name="go", pattern="go *", replacement="walk %1")])
        result = engine.expand("go north")
        assert result.omit_from_output is False
        assert result.omit_from_command_history is False


class TestAliasMatchStats:
    def test_n_matched_increments(self):
        engine = AliasEngine()
        engine.load([AliasDef(name="go", pattern="go *", replacement="walk %1")])
        engine.expand("go north")
        engine.expand("go south")
        assert engine.aliases[0].n_matched == 2

    def test_last_matched_set(self):
        engine = AliasEngine()
        engine.load([AliasDef(name="go", pattern="go *", replacement="walk %1")])
        assert engine.aliases[0].last_matched == 0.0
        engine.expand("go north")
        assert engine.aliases[0].last_matched > 0.0

    def test_no_match_no_increment(self):
        engine = AliasEngine()
        engine.load([AliasDef(name="go", pattern="go *", replacement="walk %1")])
        engine.expand("look")
        assert engine.aliases[0].n_matched == 0


class TestAliasManagement:
    def test_add_alias(self):
        engine = AliasEngine()
        engine.add(AliasDef(name="new", pattern="x", replacement="y"))
        assert len(engine.aliases) == 1

    def test_remove_alias(self):
        engine = AliasEngine()
        engine.load([AliasDef(name="x", pattern="x", replacement="y")])
        assert engine.remove("x") is True
        assert len(engine.aliases) == 0

    def test_remove_not_found(self):
        engine = AliasEngine()
        assert engine.remove("nope") is False

    def test_enable_alias(self):
        engine = AliasEngine()
        engine.load([AliasDef(name="x", pattern="x", replacement="y", enabled=False)])
        assert engine.enable("x", True) is True
        assert engine.aliases[0].enabled is True

    def test_group_disable(self):
        engine = AliasEngine()
        engine.load([
            AliasDef(name="a", pattern="a", replacement="b", group="nav"),
            AliasDef(name="c", pattern="c", replacement="d", group="nav"),
            AliasDef(name="e", pattern="e", replacement="f", group="other"),
        ])
        engine.enable_group("nav", False)
        result = engine.expand("a")
        assert result.matched is False
        result = engine.expand("e")
        assert result.matched is True

    def test_config_aliases_filters_origin(self):
        engine = AliasEngine()
        engine.load([
            AliasDef(name="cfg", pattern="x", replacement="y", origin="config"),
            AliasDef(name="scr", pattern="a", replacement="b", origin="script"),
        ])
        assert len(engine.config_aliases()) == 1
        assert engine.config_aliases()[0].name == "cfg"
