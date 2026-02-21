"""Tests for speed walk expansion."""

from wintermux.automation.speedwalk import expand_speedwalk


class TestExpandSpeedwalk:
    def test_3n2e(self):
        result = expand_speedwalk("3n2e")
        assert result == ["north", "north", "north", "east", "east"]

    def test_single_direction(self):
        assert expand_speedwalk("n") == ["north"]

    def test_all_default_directions_with_digits(self):
        assert expand_speedwalk("1n1s1e1w1u1d") == [
            "north", "south", "east", "west", "up", "down",
        ]

    def test_spaces_return_none(self):
        assert expand_speedwalk("3n 2e") is None

    def test_invalid_chars_return_none(self):
        assert expand_speedwalk("3x2y") is None

    def test_mixed_valid_invalid_return_none(self):
        assert expand_speedwalk("3n2x") is None

    def test_empty_string(self):
        assert expand_speedwalk("") is None

    def test_numbers_only(self):
        assert expand_speedwalk("123") is None

    def test_uppercase_not_matched(self):
        assert expand_speedwalk("3N") is None

    def test_hello_not_speedwalk(self):
        """'hello' contains non-direction letters → None."""
        assert expand_speedwalk("hello") is None

    def test_custom_directions(self):
        custom = {"n": "north", "s": "south", "l": "look"}
        assert expand_speedwalk("2nl", custom) == ["north", "north", "look"]

    def test_whitespace_stripped(self):
        assert expand_speedwalk("  3n  ") == ["north", "north", "north"]

    def test_large_count(self):
        result = expand_speedwalk("10n")
        assert result == ["north"] * 10

    def test_news_false_positive(self):
        """Multi-letter words without digits should NOT be treated as speedwalk."""
        assert expand_speedwalk("news") is None

    def test_nw_false_positive(self):
        """Ambiguous two-letter combos without digits should NOT match."""
        assert expand_speedwalk("nw") is None

    def test_nsewud_without_digits(self):
        """Multiple bare direction letters without digits → None."""
        assert expand_speedwalk("nsewud") is None

    def test_digit_then_trailing_letter(self):
        """3ne → 3 norths + 1 east."""
        assert expand_speedwalk("3ne") == ["north", "north", "north", "east"]
