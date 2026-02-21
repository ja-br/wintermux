"""Tests for selection helpers — pure functions, no UI dependency."""

from wintermux.core.text import TextSpan
from wintermux.core.wrap import compute_wrap as _compute_wrap
from wintermux.core.wrap import order_selection as _order_selection


class TestSubLineCharOffset:
    """Verify character offset sums for wrapped sub-lines."""

    def test_single_wrap_offset_80(self):
        """80-col wrap: sub-line 1 starts at char offset 80."""
        spans = [TextSpan(text="x" * 160)]
        wrapped = _compute_wrap(spans, 80)
        assert len(wrapped) == 2
        offset = sum(len(sp.text) for sp in wrapped[0])
        assert offset == 80

    def test_multi_wrap_offsets(self):
        """Three sub-lines of 10 chars each."""
        spans = [TextSpan(text="a" * 30)]
        wrapped = _compute_wrap(spans, 10)
        assert len(wrapped) == 3
        # Sub-line 0 offset: 0
        # Sub-line 1 offset: 10
        # Sub-line 2 offset: 20
        offset_1 = sum(len(sp.text) for sp in wrapped[0])
        assert offset_1 == 10
        offset_2 = offset_1 + sum(len(sp.text) for sp in wrapped[1])
        assert offset_2 == 20

    def test_no_wrap_offset_zero(self):
        """Short line: only one sub-line, offset is 0."""
        spans = [TextSpan(text="hello")]
        wrapped = _compute_wrap(spans, 80)
        assert len(wrapped) == 1
        # No previous sub-lines, offset is 0

    def test_multi_span_wrap_offset(self):
        """Multiple spans wrapping preserves correct char offset."""
        spans = [
            TextSpan(text="a" * 6, fg=(255, 0, 0)),
            TextSpan(text="b" * 6, fg=(0, 255, 0)),
        ]
        wrapped = _compute_wrap(spans, 8)
        # 12 total chars, 8 cols -> 2 sub-lines
        assert len(wrapped) == 2
        offset = sum(len(sp.text) for sp in wrapped[0])
        assert offset == 8


class TestOrderSelection:
    def test_forward(self):
        """Forward selection stays as-is."""
        result = _order_selection((5, 0), (10, 5))
        assert result == ((5, 0), (10, 5))

    def test_backward(self):
        """Backward selection swaps to forward."""
        result = _order_selection((10, 5), (5, 0))
        assert result == ((5, 0), (10, 5))

    def test_empty(self):
        """Same start and end returns None (click without drag)."""
        result = _order_selection((5, 3), (5, 3))
        assert result is None

    def test_none_start(self):
        """None start returns None."""
        result = _order_selection(None, (5, 0))
        assert result is None

    def test_none_end(self):
        """None end returns None."""
        result = _order_selection((5, 0), None)
        assert result is None

    def test_both_none(self):
        """Both None returns None."""
        result = _order_selection(None, None)
        assert result is None

    def test_same_line_forward(self):
        """Same line, forward columns."""
        result = _order_selection((3, 5), (3, 10))
        assert result == ((3, 5), (3, 10))

    def test_same_line_backward(self):
        """Same line, backward columns swaps."""
        result = _order_selection((3, 10), (3, 5))
        assert result == ((3, 5), (3, 10))
