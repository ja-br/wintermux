"""Tests for parsing.ansi module."""

from wintermux.core.text import DEFAULT_BG, DEFAULT_FG
from wintermux.parsing.ansi import ANSI_256_COLORS, ANSI_COLORS, AnsiParser, ParserState


class TestAnsiParserBasic:
    def test_plain_text(self):
        parser = AnsiParser()
        lines = parser.feed(b"Hello\n")
        assert len(lines) == 1
        assert lines[0].plain_text() == "Hello"

    def test_multiple_lines(self):
        parser = AnsiParser()
        lines = parser.feed(b"Line 1\nLine 2\n")
        assert len(lines) == 2
        assert lines[0].plain_text() == "Line 1"
        assert lines[1].plain_text() == "Line 2"

    def test_empty_line(self):
        parser = AnsiParser()
        lines = parser.feed(b"\n")
        assert len(lines) == 1
        assert lines[0].plain_text() == ""

    def test_cr_lf(self):
        parser = AnsiParser()
        lines = parser.feed(b"Hello\r\n")
        assert len(lines) == 1
        assert lines[0].plain_text() == "Hello"

    def test_partial_line_not_emitted(self):
        parser = AnsiParser()
        lines = parser.feed(b"partial")
        assert len(lines) == 0

    def test_partial_line_flushed_as_prompt(self):
        parser = AnsiParser()
        parser.feed(b"Enter name: ")
        prompt = parser.flush_prompt()
        assert prompt is not None
        assert prompt.plain_text() == "Enter name: "
        assert prompt.is_prompt

    def test_flush_prompt_empty(self):
        parser = AnsiParser()
        assert parser.flush_prompt() is None

    def test_source_is_server(self):
        parser = AnsiParser()
        lines = parser.feed(b"text\n")
        assert lines[0].source == "server"


class TestAnsiColors:
    def test_red_foreground(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[31mRed\n")
        assert len(lines) == 1
        assert len(lines[0].spans) == 1
        assert lines[0].spans[0].fg == ANSI_COLORS[1]  # Red
        assert lines[0].spans[0].text == "Red"

    def test_green_background(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[42mGreen BG\n")
        assert lines[0].spans[0].bg == ANSI_COLORS[2]  # Green

    def test_bright_foreground(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[91mBright Red\n")
        assert lines[0].spans[0].fg == ANSI_COLORS[9]  # Bright Red

    def test_bright_background(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[101mBright Red BG\n")
        assert lines[0].spans[0].bg == ANSI_COLORS[9]

    def test_default_foreground_reset(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[31mRed\x1b[39mDefault\n")
        assert len(lines[0].spans) == 2
        assert lines[0].spans[0].fg == ANSI_COLORS[1]
        assert lines[0].spans[1].fg == DEFAULT_FG

    def test_default_background_reset(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[42mGreen\x1b[49mDefault\n")
        assert lines[0].spans[1].bg == DEFAULT_BG

    def test_multiple_sgr_params(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[1;31mBold Red\n")
        span = lines[0].spans[0]
        assert span.bold
        assert span.fg == ANSI_COLORS[9]  # Bold makes red bright

    def test_bold_brightens_colors(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[1;32mBold Green\n")
        assert lines[0].spans[0].fg == ANSI_COLORS[10]  # Bright green


class TestAnsiAttributes:
    def test_bold(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[1mBold\n")
        assert lines[0].spans[0].bold

    def test_italic(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[3mItalic\n")
        assert lines[0].spans[0].italic

    def test_underline(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[4mUnderline\n")
        assert lines[0].spans[0].underline

    def test_reverse(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[7mReverse\n")
        assert lines[0].spans[0].reverse

    def test_strikethrough(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[9mStrike\n")
        assert lines[0].spans[0].strikethrough

    def test_reset(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[1;31mBold Red\x1b[0mNormal\n")
        assert lines[0].spans[1].bold is False
        assert lines[0].spans[1].fg == DEFAULT_FG

    def test_empty_sgr_is_reset(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[1mBold\x1b[mReset\n")
        assert lines[0].spans[1].bold is False


class TestAnsiSplitSequences:
    def test_split_escape_sequence(self):
        """Escape sequence split across two feed() calls."""
        parser = AnsiParser()
        lines1 = parser.feed(b"\x1b[1;3")
        assert len(lines1) == 0
        assert parser.state == ParserState.CSI_PARAM
        lines2 = parser.feed(b"1mRed\n")
        assert len(lines2) == 1
        assert lines2[0].spans[0].fg == ANSI_COLORS[9]  # Bold red

    def test_split_across_data_and_newline(self):
        parser = AnsiParser()
        lines1 = parser.feed(b"Hello ")
        assert len(lines1) == 0
        lines2 = parser.feed(b"World\n")
        assert len(lines2) == 1
        assert lines2[0].plain_text() == "Hello World"


class TestAnsiEdgeCases:
    def test_malformed_csi(self):
        """Malformed CSI should be consumed without crash."""
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[999999xText\n")
        assert len(lines) == 1
        assert lines[0].plain_text() == "Text"

    def test_csi_param_overflow(self):
        """CSI params exceeding 256 chars are truncated."""
        parser = AnsiParser()
        long_params = b"1;" * 200  # Way over 256 chars
        lines = parser.feed(b"\x1b[" + long_params + b"mText\n")
        assert len(lines) == 1

    def test_osc_consumed_and_ignored(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b]0;Window Title\x07Text\n")
        assert lines[0].plain_text() == "Text"

    def test_utf8_replacement(self):
        parser = AnsiParser()
        lines = parser.feed(b"\xc3\x28test\n")  # Invalid UTF-8
        text = lines[0].plain_text()
        assert "\ufffd" in text  # Replacement character
        assert "test" in text

    def test_line_force_split(self):
        """Lines exceeding 8KB are force-split."""
        parser = AnsiParser()
        long_text = b"A" * 9000 + b"\n"
        lines = parser.feed(long_text)
        assert len(lines) >= 2  # Force split + remainder

    def test_mixed_colors_and_text(self):
        parser = AnsiParser()
        lines = parser.feed(
            b"\x1b[31mRed \x1b[32mGreen \x1b[0mDefault\n"
        )
        spans = lines[0].spans
        assert len(spans) == 3
        assert spans[0].text == "Red "
        assert spans[0].fg == ANSI_COLORS[1]
        assert spans[1].text == "Green "
        assert spans[1].fg == ANSI_COLORS[2]
        assert spans[2].text == "Default"
        assert spans[2].fg == DEFAULT_FG


class TestAnsiExtendedColor:
    """256-color and 24-bit truecolor tests."""

    def test_256_table_size(self):
        assert len(ANSI_256_COLORS) == 256

    def test_256_first_16_match_ansi(self):
        for i in range(16):
            assert ANSI_256_COLORS[i] == ANSI_COLORS[i]

    def test_256_color_fg(self):
        parser = AnsiParser()
        # Color 196 is pure red in the cube (index 16 + 180)
        lines = parser.feed(b"\x1b[38;5;196mRed\n")
        assert lines[0].spans[0].fg == ANSI_256_COLORS[196]

    def test_256_color_bg(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[48;5;21mBlue BG\n")
        assert lines[0].spans[0].bg == ANSI_256_COLORS[21]

    def test_256_color_cube_value(self):
        # Color 16 = first cube entry (0, 0, 0)
        assert ANSI_256_COLORS[16] == (0, 0, 0)
        # Color 231 = last cube entry (255, 255, 255)
        assert ANSI_256_COLORS[231] == (255, 255, 255)
        # Color 196 = (255, 0, 0) — red in cube
        assert ANSI_256_COLORS[196] == (255, 0, 0)

    def test_256_greyscale_ramp(self):
        # 232 = first greyscale (8, 8, 8)
        assert ANSI_256_COLORS[232] == (8, 8, 8)
        # 255 = last greyscale (238, 238, 238)
        assert ANSI_256_COLORS[255] == (238, 238, 238)

    def test_256_out_of_range_high_fg(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[38;5;256mText\n")
        assert lines[0].spans[0].fg == DEFAULT_FG

    def test_256_out_of_range_negative_fg(self):
        parser = AnsiParser()
        # -1 parsed as negative won't happen in practice since params are unsigned,
        # but the code path handles 0 <= n <= 255 check
        lines = parser.feed(b"\x1b[38;5;999mText\n")
        assert lines[0].spans[0].fg == DEFAULT_FG

    def test_256_bold_does_not_brighten(self):
        """Bold should NOT brighten extended colors (only standard 0-7)."""
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[1;38;5;1mText\n")
        # Should be exactly ANSI_256_COLORS[1], not brightened
        assert lines[0].spans[0].fg == ANSI_256_COLORS[1]
        assert lines[0].spans[0].bold

    def test_truecolor_fg(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[38;2;100;150;200mTC\n")
        assert lines[0].spans[0].fg == (100, 150, 200)

    def test_truecolor_bg(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[48;2;10;20;30mTC BG\n")
        assert lines[0].spans[0].bg == (10, 20, 30)

    def test_truecolor_clamped_high(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[38;2;300;400;999mClamped\n")
        fg = lines[0].spans[0].fg
        assert fg == (255, 255, 255)

    def test_truncated_256_no_crash(self):
        """38;5 without third param should not crash."""
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[38;5mText\n")
        assert lines[0].plain_text() == "Text"

    def test_truncated_truecolor_no_crash(self):
        """38;2 without full RGB should not crash."""
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[38;2;100mText\n")
        assert lines[0].plain_text() == "Text"

    def test_256_out_of_range_bg(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[48;5;256mText\n")
        assert lines[0].spans[0].bg == DEFAULT_BG

    def test_unknown_subcommand_ignored(self):
        """38;3;N (unknown) should be ignored, text still appears."""
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[38;3;100mText\n")
        assert lines[0].plain_text() == "Text"

    def test_unknown_subcommand_no_side_effects(self):
        """38;3;N should not interpret sub-params as SGR codes (e.g. 3=italic)."""
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[38;3;100mText\n")
        assert not lines[0].spans[0].italic

    def test_256_then_reset(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[38;5;196mRed\x1b[0mDefault\n")
        assert lines[0].spans[0].fg == ANSI_256_COLORS[196]
        assert lines[0].spans[1].fg == DEFAULT_FG

    def test_truecolor_then_standard(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[38;2;100;150;200mTC\x1b[31mRed\n")
        assert lines[0].spans[0].fg == (100, 150, 200)
        assert lines[0].spans[1].fg == ANSI_COLORS[1]


class TestAnsiCustomPalette:
    """Tests for configurable 16-color palette."""

    def test_custom_red(self):
        """Custom palette replaces standard red."""
        custom = list(ANSI_COLORS)
        custom[1] = (255, 0, 0)  # Replace standard red
        parser = AnsiParser(colors=custom)
        lines = parser.feed(b"\x1b[31mRed\n")
        assert lines[0].spans[0].fg == (255, 0, 0)

    def test_default_palette_unchanged(self):
        """No custom colors means default ANSI palette."""
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[31mRed\n")
        assert lines[0].spans[0].fg == ANSI_COLORS[1]

    def test_custom_palette_bold_brightens(self):
        """Bold + standard color uses bright variant from custom palette."""
        custom = list(ANSI_COLORS)
        custom[9] = (255, 100, 100)  # Custom bright red
        parser = AnsiParser(colors=custom)
        lines = parser.feed(b"\x1b[1;31mBold Red\n")
        assert lines[0].spans[0].fg == (255, 100, 100)

    def test_custom_palette_bg(self):
        custom = list(ANSI_COLORS)
        custom[4] = (0, 0, 200)  # Custom blue
        parser = AnsiParser(colors=custom)
        lines = parser.feed(b"\x1b[44mBlue BG\n")
        assert lines[0].spans[0].bg == (0, 0, 200)

    def test_custom_bright_fg(self):
        custom = list(ANSI_COLORS)
        custom[10] = (100, 255, 100)  # Custom bright green
        parser = AnsiParser(colors=custom)
        lines = parser.feed(b"\x1b[92mBright Green\n")
        assert lines[0].spans[0].fg == (100, 255, 100)

    def test_custom_bright_bg(self):
        custom = list(ANSI_COLORS)
        custom[12] = (100, 100, 255)  # Custom bright blue
        parser = AnsiParser(colors=custom)
        lines = parser.feed(b"\x1b[104mBright Blue BG\n")
        assert lines[0].spans[0].bg == (100, 100, 255)

    def test_fewer_than_16_padded(self):
        """Partial palette padded with defaults."""
        partial = [(10, 20, 30)] * 5  # Only 5 entries
        parser = AnsiParser(colors=partial)
        # Entry 0 should be custom
        lines = parser.feed(b"\x1b[30mBlack\n")
        assert lines[0].spans[0].fg == (10, 20, 30)
        # Entry 5 should be padded from default
        lines2 = parser.feed(b"\x1b[35mMagenta\n")
        assert lines2[0].spans[0].fg == ANSI_COLORS[5]

    def test_more_than_16_truncated(self):
        """Extra entries beyond 16 are ignored."""
        extended = list(ANSI_COLORS) + [(1, 2, 3)] * 10
        parser = AnsiParser(colors=extended)
        assert len(parser._colors) == 16

    def test_custom_palette_does_not_affect_256_color(self):
        """256-color and truecolor bypass the 16-color palette."""
        custom = list(ANSI_COLORS)
        custom[1] = (255, 0, 0)  # Override standard red
        parser = AnsiParser(colors=custom)
        # 256-color index 1 should still be from the global 256 palette
        lines = parser.feed(b"\x1b[38;5;196mExtended\n")
        assert lines[0].spans[0].fg == ANSI_256_COLORS[196]

    def test_bold_unbold_with_custom_palette(self):
        """Bold then unbold reverts to non-bright custom color."""
        custom = list(ANSI_COLORS)
        custom[1] = (200, 50, 50)   # Custom red
        custom[9] = (255, 150, 150)  # Custom bright red
        parser = AnsiParser(colors=custom)
        lines = parser.feed(b"\x1b[31;1mBold\x1b[22mNormal\n")
        assert lines[0].spans[0].fg == (255, 150, 150)  # Bold red
        assert lines[0].spans[1].fg == (200, 50, 50)     # Unbold red


class TestAnsiPaletteIndex:
    """Tests for fg_palette_index / bg_palette_index on TextSpan."""

    def test_standard_fg_gets_palette_index(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[31mRed\n")
        span = lines[0].spans[0]
        assert span.fg_palette_index == 1

    def test_standard_bg_gets_palette_index(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[42mGreen BG\n")
        span = lines[0].spans[0]
        assert span.bg_palette_index == 2

    def test_bright_fg_gets_palette_index(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[91mBright Red\n")
        span = lines[0].spans[0]
        assert span.fg_palette_index == 9

    def test_bright_bg_gets_palette_index(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[101mBright Red BG\n")
        span = lines[0].spans[0]
        assert span.bg_palette_index == 9

    def test_bold_standard_fg_gets_bright_palette_index(self):
        """Bold + standard color (0-7) should yield bright palette index."""
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[1;32mBold Green\n")
        span = lines[0].spans[0]
        assert span.fg_palette_index == 10  # 2 + 8

    def test_bold_bright_fg_keeps_bright_palette_index(self):
        """Bold + already-bright color stays at same index."""
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[1;92mBold Bright Green\n")
        span = lines[0].spans[0]
        assert span.fg_palette_index == 10

    def test_default_fg_has_no_palette_index(self):
        parser = AnsiParser()
        lines = parser.feed(b"Plain text\n")
        span = lines[0].spans[0]
        assert span.fg_palette_index is None
        assert span.bg_palette_index is None

    def test_256_color_has_no_palette_index(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[38;5;196mExtended\n")
        span = lines[0].spans[0]
        assert span.fg_palette_index is None

    def test_truecolor_has_no_palette_index(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[38;2;100;150;200mTC\n")
        span = lines[0].spans[0]
        assert span.fg_palette_index is None

    def test_reset_clears_palette_index(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[31mRed\x1b[0mDefault\n")
        assert lines[0].spans[0].fg_palette_index == 1
        assert lines[0].spans[1].fg_palette_index is None

    def test_default_fg_reset_clears_palette_index(self):
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[31mRed\x1b[39mDefault\n")
        assert lines[0].spans[0].fg_palette_index == 1
        assert lines[0].spans[1].fg_palette_index is None

    def test_256_color_clears_fg_palette_index(self):
        """Switching from standard to 256-color clears palette index."""
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[31mRed\x1b[38;5;196mExtended\n")
        assert lines[0].spans[0].fg_palette_index == 1
        assert lines[0].spans[1].fg_palette_index is None

    def test_unbold_reverts_palette_index(self):
        """Bold→standard sets bright index; unbold reverts to standard index."""
        parser = AnsiParser()
        lines = parser.feed(b"\x1b[31;1mBold\x1b[22mNormal\n")
        assert lines[0].spans[0].fg_palette_index == 9   # bold+red → bright red
        assert lines[0].spans[1].fg_palette_index == 1    # unbold → red
