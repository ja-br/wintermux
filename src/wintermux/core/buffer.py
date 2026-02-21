"""OutputBuffer — deque-backed line storage with monotonic indexing."""

from __future__ import annotations

from collections import deque

from wintermux.core.text import Line

DEFAULT_MAX_LINES = 500_000


class OutputBuffer:
    """Bounded line buffer with stable absolute indexing for scroll mapping."""

    def __init__(self, maxlen: int = DEFAULT_MAX_LINES) -> None:
        self._lines: deque[Line] = deque(maxlen=maxlen)
        self._total_appended: int = 0
        self._maxlen = maxlen

    def __len__(self) -> int:
        return len(self._lines)

    @property
    def total_appended(self) -> int:
        """Total lines ever appended (monotonic, never reset)."""
        return self._total_appended

    @property
    def first_valid_index(self) -> int:
        """Earliest absolute index still in the buffer."""
        return self._total_appended - len(self._lines)

    @property
    def maxlen(self) -> int:
        """Maximum buffer capacity."""
        return self._maxlen

    def append(self, line: Line) -> None:
        """Append a line. Oldest lines are evicted when maxlen is reached."""
        self._lines.append(line)
        self._total_appended += 1

    def clear(self) -> None:
        """Clear all lines. Preserves monotonic total_appended counter."""
        self._lines.clear()

    def get_absolute(self, index: int) -> Line | None:
        """Get a line by absolute index. Returns None if out of range."""
        offset = index - self.first_valid_index
        if offset < 0 or offset >= len(self._lines):
            return None
        return self._lines[offset]

    def get_range(self, start: int, count: int) -> list[Line]:
        """Get up to `count` lines starting at absolute index `start`.

        Clamps stale offsets to the valid window (P19).
        """
        first = self.first_valid_index
        last = self._total_appended

        # Clamp start into valid range
        clamped_start = max(start, first)
        clamped_start = min(clamped_start, last)

        # Clamp end
        end = min(clamped_start + count, last)

        offset = clamped_start - first
        length = end - clamped_start
        if length <= 0:
            return []

        return [self._lines[offset + i] for i in range(length)]

    def get_range_iter(self, start: int, count: int):
        """Iterate over lines in range without copying the full deque."""
        first = self.first_valid_index
        last = self._total_appended

        clamped_start = max(start, first)
        clamped_start = min(clamped_start, last)
        end = min(clamped_start + count, last)

        offset = clamped_start - first
        length = end - clamped_start

        for i in range(length):
            yield self._lines[offset + i]
