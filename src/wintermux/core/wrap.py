"""Word-wrap and selection helpers — framework-agnostic algorithms.

Extracted from ui/output_widget.py so these can be tested without importing
framework-specific code.
"""

from __future__ import annotations

from collections import OrderedDict

from wintermux.core.text import TextSpan

DEFAULT_MAX_CACHE = 10_000


class WrapCache:
    """LRU wrap cache, designed to be instantiated per-widget."""

    def __init__(self, maxsize: int = DEFAULT_MAX_CACHE) -> None:
        self._cache: OrderedDict[tuple, list[list[TextSpan]]] = OrderedDict()
        self._maxsize = maxsize

    def get(self, key: tuple) -> list[list[TextSpan]] | None:
        try:
            self._cache.move_to_end(key)
            return self._cache[key]
        except KeyError:
            return None

    def put(self, key: tuple, value: list[list[TextSpan]]) -> None:
        self._cache[key] = value
        if len(self._cache) > self._maxsize:
            self._cache.popitem(last=False)  # Evict oldest

    def clear(self) -> None:
        self._cache.clear()


def compute_wrap(
    spans: list[TextSpan], cols: int, cache: WrapCache | None = None
) -> list[list[TextSpan]]:
    """Word-wrap a line's spans to fit within `cols` columns.

    Returns a list of sub-lines, each a list of TextSpan.
    Uses optional LRU cache keyed on full span data to avoid recomputation.
    """
    if cols <= 0:
        return [spans]

    # Check cache — use actual span data as key for correctness
    span_key = tuple(
        (s.text, s.fg, s.bg, s.bold, s.italic, s.underline,
         s.strikethrough, s.reverse, s.link_url,
         s.fg_palette_index, s.bg_palette_index)
        for s in spans
    )
    cache_key = (span_key, cols)
    if cache is not None:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

    result: list[list[TextSpan]] = []
    current_row: list[TextSpan] = []
    col = 0

    for span in spans:
        text = span.text
        pos = 0

        while pos < len(text):
            remaining = cols - col
            if remaining <= 0:
                result.append(current_row)
                current_row = []
                col = 0
                remaining = cols

            chunk = text[pos : pos + remaining]
            # Try to break at word boundary if this chunk doesn't fit
            # and there's a space to break at
            if pos + remaining < len(text) and " " in chunk:
                last_space = chunk.rfind(" ")
                if last_space > 0:
                    chunk = text[pos : pos + last_space + 1]

            current_row.append(TextSpan(
                text=chunk,
                fg=span.fg,
                bg=span.bg,
                bold=span.bold,
                italic=span.italic,
                underline=span.underline,
                strikethrough=span.strikethrough,
                reverse=span.reverse,
                link_url=span.link_url,
                fg_palette_index=span.fg_palette_index,
                bg_palette_index=span.bg_palette_index,
            ))
            col += len(chunk)
            pos += len(chunk)

    if current_row:
        result.append(current_row)

    result = result if result else [[TextSpan(text="")]]

    # Store in cache
    if cache is not None:
        cache.put(cache_key, result)

    return result


def order_selection(
    start: tuple[int, int] | None, end: tuple[int, int] | None,
) -> tuple[tuple[int, int], tuple[int, int]] | None:
    """Normalize selection so start <= end. Returns None if no or empty selection."""
    if start is None or end is None:
        return None
    if start == end:
        return None
    if start > end:
        start, end = end, start
    return (start, end)
