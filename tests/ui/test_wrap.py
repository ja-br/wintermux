"""Tests for compute_wrap — pure function, no UI dependency."""

from wintermux.core.text import TextSpan
from wintermux.core.wrap import WrapCache, compute_wrap as _compute_wrap


class TestComputeWrap:
    def setup_method(self):
        self._cache = WrapCache()

    def test_short_line_no_wrap(self):
        spans = [TextSpan(text="hello")]
        result = _compute_wrap(spans, 80)
        assert len(result) == 1
        assert result[0][0].text == "hello"

    def test_exact_fit_no_wrap(self):
        spans = [TextSpan(text="abcde")]
        result = _compute_wrap(spans, 5)
        assert len(result) == 1
        assert result[0][0].text == "abcde"

    def test_long_line_wraps(self):
        spans = [TextSpan(text="abcdefghij")]
        result = _compute_wrap(spans, 5)
        assert len(result) == 2
        assert "".join(s.text for row in result for s in row) == "abcdefghij"

    def test_word_wrap_breaks_at_space(self):
        spans = [TextSpan(text="hello world")]
        result = _compute_wrap(spans, 8)
        # Should break at space: "hello " + "world"
        assert len(result) == 2
        first_text = "".join(s.text for s in result[0])
        assert "hello" in first_text

    def test_empty_line_returns_empty_span(self):
        spans = [TextSpan(text="")]
        result = _compute_wrap(spans, 80)
        assert len(result) == 1
        assert result[0][0].text == ""

    def test_empty_spans_list(self):
        result = _compute_wrap([], 80)
        assert len(result) == 1
        assert result[0][0].text == ""

    def test_single_char_columns(self):
        spans = [TextSpan(text="abc")]
        result = _compute_wrap(spans, 1)
        assert len(result) == 3
        assert result[0][0].text == "a"
        assert result[1][0].text == "b"
        assert result[2][0].text == "c"

    def test_zero_cols_returns_original(self):
        spans = [TextSpan(text="hello")]
        result = _compute_wrap(spans, 0)
        assert len(result) == 1
        assert result[0][0].text == "hello"

    def test_negative_cols_returns_original(self):
        spans = [TextSpan(text="hello")]
        result = _compute_wrap(spans, -5)
        assert len(result) == 1

    def test_multiple_spans_wrap(self):
        spans = [
            TextSpan(text="aaa", fg=(255, 0, 0)),
            TextSpan(text="bbb", fg=(0, 255, 0)),
        ]
        result = _compute_wrap(spans, 4)
        # Total 6 chars, cols=4: should produce 2 rows
        assert len(result) == 2
        total_text = "".join(s.text for row in result for s in row)
        assert total_text == "aaabbb"

    def test_preserves_span_attributes(self):
        spans = [TextSpan(text="red", fg=(255, 0, 0), bold=True)]
        result = _compute_wrap(spans, 80)
        assert result[0][0].fg == (255, 0, 0)
        assert result[0][0].bold is True

    def test_very_long_line(self):
        text = "x" * 1000
        spans = [TextSpan(text=text)]
        result = _compute_wrap(spans, 80)
        assert len(result) == 13  # ceil(1000/80)
        total = "".join(s.text for row in result for s in row)
        assert total == text

    def test_cache_returns_same_result(self):
        spans = [TextSpan(text="cached")]
        r1 = _compute_wrap(spans, 80, self._cache)
        r2 = _compute_wrap(spans, 80, self._cache)
        assert r1 == r2

    def test_different_cols_different_result(self):
        spans = [TextSpan(text="abcdef")]
        r1 = _compute_wrap(spans, 3)
        r2 = _compute_wrap(spans, 6)
        assert len(r1) == 2
        assert len(r2) == 1

    def test_preserves_palette_index(self):
        """Wrapped spans should keep fg/bg palette indices."""
        spans = [TextSpan(
            text="abcdefghij", fg=(187, 0, 0),
            fg_palette_index=1, bg_palette_index=4,
        )]
        result = _compute_wrap(spans, 5)
        assert len(result) == 2
        for row in result:
            for span in row:
                assert span.fg_palette_index == 1
                assert span.bg_palette_index == 4

    def test_none_palette_index_preserved(self):
        """Spans without palette indices keep None after wrapping."""
        spans = [TextSpan(text="abcdefghij")]
        result = _compute_wrap(spans, 5)
        for row in result:
            for span in row:
                assert span.fg_palette_index is None
                assert span.bg_palette_index is None
