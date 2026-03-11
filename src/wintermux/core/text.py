"""Text model: TextSpan and Line dataclasses (ADR-005)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from wintermux.core.palette import DEFAULT_BG, DEFAULT_FG  # noqa: F401 — re-export


@dataclass(slots=True)
class TextSpan:
    """A run of text with uniform formatting attributes."""

    text: str
    fg: tuple[int, int, int] = DEFAULT_FG
    bg: tuple[int, int, int] = DEFAULT_BG
    bold: bool = False
    italic: bool = False
    underline: bool = False
    strikethrough: bool = False
    reverse: bool = False
    link_url: str | None = None
    fg_palette_index: int | None = None
    bg_palette_index: int | None = None


@dataclass(slots=True)
class Line:
    """A complete line of MUD output: list of styled spans plus metadata."""

    spans: list[TextSpan]
    timestamp: float = field(default_factory=time.time)
    is_prompt: bool = False
    source: str = ""  # "server", "user", "script", "plugin", "system"
    raw: bytes = b""
    omitted: bool = False
    log_omitted: bool = False

    def plain_text(self) -> str:
        """Concatenate span text into a single plain string."""
        return "".join(span.text for span in self.spans)
