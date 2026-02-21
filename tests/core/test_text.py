"""Tests for core.text module."""

from wintermux.core.text import DEFAULT_BG, DEFAULT_FG, Line, TextSpan


class TestTextSpan:
    def test_defaults(self):
        span = TextSpan(text="hello")
        assert span.text == "hello"
        assert span.fg == DEFAULT_FG
        assert span.bg == DEFAULT_BG
        assert not span.bold
        assert not span.italic
        assert not span.underline
        assert not span.strikethrough
        assert not span.reverse
        assert span.link_url is None

    def test_custom_colors(self):
        span = TextSpan(text="x", fg=(255, 0, 0), bg=(0, 0, 255))
        assert span.fg == (255, 0, 0)
        assert span.bg == (0, 0, 255)

    def test_attributes(self):
        span = TextSpan(text="bold", bold=True, underline=True)
        assert span.bold
        assert span.underline

    def test_slots(self):
        span = TextSpan(text="test")
        assert not hasattr(span, "__dict__")


class TestLine:
    def test_plain_text(self):
        line = Line(spans=[
            TextSpan(text="Hello "),
            TextSpan(text="World", fg=(255, 0, 0)),
        ])
        assert line.plain_text() == "Hello World"

    def test_empty_line(self):
        line = Line(spans=[])
        assert line.plain_text() == ""

    def test_defaults(self):
        line = Line(spans=[])
        assert not line.is_prompt
        assert line.source == ""
        assert line.raw == b""
        assert not line.omitted

    def test_slots(self):
        line = Line(spans=[])
        assert not hasattr(line, "__dict__")

    def test_prompt_flag(self):
        line = Line(spans=[TextSpan(text="> ")], is_prompt=True, source="server")
        assert line.is_prompt
        assert line.source == "server"
