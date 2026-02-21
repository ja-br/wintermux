"""Tests for pattern compilation and substitution."""

from wintermux.automation.models import AliasMatchScope, MatchType
from wintermux.automation.pattern import (
    compile_pattern,
    expand_variables,
    substitute_captures,
)


class TestCompileWildcard:
    def test_single_wildcard(self):
        pat = compile_pattern("hello *", MatchType.WILDCARD)
        assert pat is not None
        m = pat.match("hello world")
        assert m is not None
        assert m.group(1) == "world"

    def test_no_wildcard(self):
        pat = compile_pattern("hello", MatchType.WILDCARD)
        assert pat is not None
        assert pat.match("hello") is not None
        assert pat.match("goodbye") is None

    def test_two_wildcards_non_greedy_first(self):
        pat = compile_pattern("* says *", MatchType.WILDCARD)
        assert pat is not None
        m = pat.match("Bob says hello world")
        assert m is not None
        assert m.group(1) == "Bob"
        assert m.group(2) == "hello world"

    def test_three_wildcards(self):
        pat = compile_pattern("* gives * to *", MatchType.WILDCARD)
        assert pat is not None
        m = pat.match("Alice gives sword to Bob")
        assert m is not None
        assert m.group(1) == "Alice"
        assert m.group(2) == "sword"
        assert m.group(3) == "Bob"

    def test_wildcard_anchored_at_start(self):
        pat = compile_pattern("hello *", MatchType.WILDCARD)
        assert pat is not None
        assert pat.match("hello world") is not None
        assert pat.match("say hello world") is None

    def test_wildcard_not_anchored_at_end(self):
        """Wildcard with START scope matches prefix."""
        pat = compile_pattern("hello", MatchType.WILDCARD)
        assert pat is not None
        assert pat.match("hello world") is not None


class TestCompileRegex:
    def test_simple_regex(self):
        pat = compile_pattern(r"^You gain (\d+) exp", MatchType.REGEX)
        assert pat is not None
        m = pat.match("You gain 100 experience")
        assert m is not None
        assert m.group(1) == "100"

    def test_invalid_regex(self):
        pat = compile_pattern(r"[invalid", MatchType.REGEX)
        assert pat is None

    def test_regex_start_scope_anchored(self):
        pat = compile_pattern(r"hello", MatchType.REGEX, AliasMatchScope.START)
        assert pat is not None
        assert pat.match("hello world") is not None
        assert pat.match("say hello") is None

    def test_regex_anywhere_scope(self):
        pat = compile_pattern(r"hello", MatchType.REGEX, AliasMatchScope.ANYWHERE)
        assert pat is not None
        assert pat.search("say hello world") is not None

    def test_regex_exact_scope(self):
        pat = compile_pattern(r"hello", MatchType.REGEX, AliasMatchScope.EXACT)
        assert pat is not None
        assert pat.match("hello") is not None
        assert pat.match("hello world") is None


class TestCompileExact:
    def test_exact_match(self):
        pat = compile_pattern("hello", MatchType.EXACT)
        assert pat is not None
        assert pat.match("hello") is not None
        assert pat.match("Hello") is None

    def test_exact_escapes_special_chars(self):
        pat = compile_pattern("cost: $5.00", MatchType.EXACT)
        assert pat is not None
        assert pat.match("cost: $5.00") is not None
        assert pat.match("cost: X5X00") is None  # dots not treated as wildcards

    def test_exact_start_scope(self):
        pat = compile_pattern("hello", MatchType.EXACT, AliasMatchScope.START)
        assert pat is not None
        assert pat.match("hello world") is not None
        assert pat.match("say hello") is None

    def test_exact_anywhere_scope(self):
        pat = compile_pattern("hello", MatchType.EXACT, AliasMatchScope.ANYWHERE)
        assert pat is not None
        assert pat.search("say hello world") is not None

    def test_exact_exact_scope(self):
        pat = compile_pattern("hello", MatchType.EXACT, AliasMatchScope.EXACT)
        assert pat is not None
        assert pat.match("hello") is not None
        assert pat.match("hello world") is None


class TestWildcardMatchScope:
    def test_wildcard_start_scope(self):
        pat = compile_pattern("go *", MatchType.WILDCARD, AliasMatchScope.START)
        assert pat is not None
        assert pat.match("go north") is not None
        assert pat.match("let's go north") is None

    def test_wildcard_anywhere_scope(self):
        pat = compile_pattern("go *", MatchType.WILDCARD, AliasMatchScope.ANYWHERE)
        assert pat is not None
        m = pat.search("let's go north")
        assert m is not None
        assert m.group(1) == "north"

    def test_wildcard_exact_scope(self):
        pat = compile_pattern("go *", MatchType.WILDCARD, AliasMatchScope.EXACT)
        assert pat is not None
        assert pat.match("go north") is not None
        # With EXACT scope, should match entire string
        m = pat.match("go north")
        assert m is not None


class TestIgnoreCase:
    def test_wildcard_ignore_case(self):
        pat = compile_pattern("hello *", MatchType.WILDCARD, ignore_case=True)
        assert pat is not None
        m = pat.match("HELLO world")
        assert m is not None
        assert m.group(1) == "world"

    def test_regex_ignore_case(self):
        pat = compile_pattern(r"^You gain (\d+) exp", MatchType.REGEX, ignore_case=True)
        assert pat is not None
        m = pat.match("YOU GAIN 100 EXPERIENCE")
        assert m is not None
        assert m.group(1) == "100"

    def test_exact_ignore_case(self):
        pat = compile_pattern("hello", MatchType.EXACT, ignore_case=True)
        assert pat is not None
        assert pat.match("HELLO") is not None
        assert pat.match("Hello") is not None

    def test_case_sensitive_by_default(self):
        pat = compile_pattern("hello", MatchType.EXACT)
        assert pat is not None
        assert pat.match("HELLO") is None


class TestSubstituteCaptures:
    def test_basic_substitution(self):
        assert substitute_captures("say %1 to %2", ["hello", "Bob"]) == "say hello to Bob"

    def test_no_captures(self):
        assert substitute_captures("hello", []) == "hello"

    def test_repeated_capture(self):
        assert substitute_captures("%1 and %1", ["foo"]) == "foo and foo"

    def test_missing_capture_unchanged(self):
        assert substitute_captures("say %1 to %2", ["hello"]) == "say hello to %2"


class TestExpandVariables:
    def test_basic_expansion(self):
        result = expand_variables("go @direction", {"direction": "north"})
        assert result == "go north"

    def test_no_variables(self):
        result = expand_variables("go north", {})
        assert result == "go north"

    def test_no_at_sign_skips_processing(self):
        result = expand_variables("hello", {"name": "world"})
        assert result == "hello"

    def test_multiple_variables(self):
        result = expand_variables("@cmd @target", {"cmd": "look", "target": "dragon"})
        assert result == "look dragon"

    def test_longer_name_replaced_first(self):
        result = expand_variables("@hp_max and @hp", {"hp": "50", "hp_max": "100"})
        assert result == "100 and 50"
