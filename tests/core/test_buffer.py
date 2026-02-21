"""Tests for core.buffer module."""

from wintermux.core.buffer import OutputBuffer
from wintermux.core.text import Line, TextSpan


def _make_line(text: str = "test") -> Line:
    return Line(spans=[TextSpan(text=text)], source="server")


class TestOutputBuffer:
    def test_empty(self):
        buf = OutputBuffer()
        assert len(buf) == 0
        assert buf.total_appended == 0
        assert buf.first_valid_index == 0

    def test_append_and_len(self):
        buf = OutputBuffer()
        buf.append(_make_line("a"))
        buf.append(_make_line("b"))
        assert len(buf) == 2
        assert buf.total_appended == 2

    def test_get_absolute(self):
        buf = OutputBuffer()
        buf.append(_make_line("first"))
        buf.append(_make_line("second"))
        line = buf.get_absolute(0)
        assert line is not None
        assert line.plain_text() == "first"
        line = buf.get_absolute(1)
        assert line is not None
        assert line.plain_text() == "second"

    def test_get_absolute_out_of_range(self):
        buf = OutputBuffer()
        buf.append(_make_line("x"))
        assert buf.get_absolute(-1) is None
        assert buf.get_absolute(1) is None
        assert buf.get_absolute(999) is None

    def test_eviction(self):
        buf = OutputBuffer(maxlen=3)
        for i in range(5):
            buf.append(_make_line(str(i)))
        assert len(buf) == 3
        assert buf.total_appended == 5
        assert buf.first_valid_index == 2
        # Line 0 and 1 evicted
        assert buf.get_absolute(0) is None
        assert buf.get_absolute(1) is None
        assert buf.get_absolute(2) is not None
        assert buf.get_absolute(2).plain_text() == "2"

    def test_get_range(self):
        buf = OutputBuffer()
        for i in range(10):
            buf.append(_make_line(str(i)))
        lines = buf.get_range(3, 4)
        assert len(lines) == 4
        assert [l.plain_text() for l in lines] == ["3", "4", "5", "6"]

    def test_get_range_clamps_stale_start(self):
        buf = OutputBuffer(maxlen=5)
        for i in range(10):
            buf.append(_make_line(str(i)))
        # first_valid_index = 5, asking for start=0 should clamp to 5
        lines = buf.get_range(0, 3)
        assert len(lines) == 3
        assert [l.plain_text() for l in lines] == ["5", "6", "7"]

    def test_get_range_clamps_past_end(self):
        buf = OutputBuffer()
        for i in range(3):
            buf.append(_make_line(str(i)))
        lines = buf.get_range(1, 100)
        assert len(lines) == 2
        assert [l.plain_text() for l in lines] == ["1", "2"]

    def test_get_range_empty(self):
        buf = OutputBuffer()
        assert buf.get_range(0, 10) == []

    def test_first_valid_index_after_eviction(self):
        buf = OutputBuffer(maxlen=2)
        buf.append(_make_line("a"))
        buf.append(_make_line("b"))
        buf.append(_make_line("c"))
        assert buf.first_valid_index == 1
        assert buf.total_appended == 3
