"""AnsiParser — state machine converting ANSI escape sequences to styled Lines."""

from __future__ import annotations

from enum import Enum, auto

from wintermux.core.text import DEFAULT_BG, DEFAULT_FG, Line, TextSpan

# 16-color ANSI palette (standard + bright) — immutable tuple
ANSI_COLORS: tuple[tuple[int, int, int], ...] = (
    # Standard (0-7)
    (0, 0, 0),        # Black
    (187, 0, 0),      # Red
    (0, 187, 0),      # Green
    (187, 187, 0),    # Yellow
    (0, 0, 187),      # Blue
    (187, 0, 187),    # Magenta
    (0, 187, 187),    # Cyan
    (187, 187, 187),  # White
    # Bright (8-15)
    (85, 85, 85),     # Bright Black
    (255, 85, 85),    # Bright Red
    (85, 255, 85),    # Bright Green
    (255, 255, 85),   # Bright Yellow
    (85, 85, 255),    # Bright Blue
    (255, 85, 255),   # Bright Magenta
    (85, 255, 255),   # Bright Cyan
    (255, 255, 255),  # Bright White
)

# 256-color ANSI palette (computed once)
def _build_256_palette() -> list[tuple[int, int, int]]:
    palette: list[tuple[int, int, int]] = list(ANSI_COLORS)  # 0-15
    # 16-231: 6x6x6 color cube
    cube = [0, 95, 135, 175, 215, 255]
    for r in cube:
        for g in cube:
            for b in cube:
                palette.append((r, g, b))
    # 232-255: greyscale ramp
    for i in range(24):
        v = 8 + i * 10
        palette.append((v, v, v))
    return palette

ANSI_256_COLORS: list[tuple[int, int, int]] = _build_256_palette()

# Maximum CSI parameter length
MAX_CSI_PARAMS = 256
# Force-split line at 8KB
MAX_LINE_LENGTH = 8192


class ParserState(Enum):
    NORMAL = auto()
    ESCAPE = auto()
    CSI_PARAM = auto()
    OSC = auto()
    OSC_ESC = auto()  # Seen ESC inside OSC, waiting for backslash (ST)


class AnsiParser:
    """ANSI escape sequence parser producing styled Lines.

    State persists across feed() calls to handle split escape sequences.
    """

    def __init__(
        self,
        encoding: str = "utf-8",
        colors: list[tuple[int, int, int]] | None = None,
    ) -> None:
        self._state = ParserState.NORMAL
        self._encoding = encoding

        # Build per-instance 16-color palette (pad/truncate to exactly 16)
        if colors is not None:
            base = list(colors)
            if len(base) < 16:
                base.extend(ANSI_COLORS[len(base):])
            self._colors = base[:16]
        else:
            self._colors = list(ANSI_COLORS)

        # Current style attributes
        self._fg = DEFAULT_FG
        self._bg = DEFAULT_BG
        self._fg_index: int | None = None  # ANSI palette index (0-15), None for default/RGB
        self._bg_index: int | None = None
        self._bold = False
        self._italic = False
        self._underline = False
        self._strikethrough = False
        self._reverse = False

        # Accumulation buffers
        self._current_text = ""
        self._current_spans: list[TextSpan] = []
        self._csi_params = ""
        self._completed_lines: list[Line] = []

        # Raw bytes for the current line
        self._raw_bytes = bytearray()

    @property
    def state(self) -> ParserState:
        return self._state

    def feed(self, data: bytes) -> list[Line]:
        """Process bytes and return completed Lines.

        State persists across calls for handling split escape sequences.
        """
        self._raw_bytes.extend(data)
        text = data.decode(self._encoding, errors="replace")
        self._completed_lines = []

        for char in text:
            self._process_char(char)

        return self._completed_lines

    def flush_prompt(self) -> Line | None:
        """Flush partial line as a prompt. Returns None if nothing pending."""
        self._finalize_current_span()
        if not self._current_spans:
            return None
        line = Line(
            spans=self._current_spans,
            is_prompt=True,
            source="server",
            raw=bytes(self._raw_bytes),
        )
        self._current_spans = []
        self._raw_bytes.clear()
        return line

    def _process_char(self, char: str) -> None:
        state = self._state

        if state == ParserState.NORMAL:
            if char == "\x1b":  # ESC
                self._state = ParserState.ESCAPE
            elif char == "\n":
                self._finalize_line()
            elif char == "\r":
                pass  # Ignore CR (handled with LF)
            else:
                self._current_text += char
                # Force-split at max line length
                if len(self._current_text) + sum(
                    len(s.text) for s in self._current_spans
                ) >= MAX_LINE_LENGTH:
                    self._finalize_line()

        elif state == ParserState.ESCAPE:
            if char == "[":
                self._csi_params = ""
                self._state = ParserState.CSI_PARAM
            elif char == "]":
                self._state = ParserState.OSC
            else:
                # Unknown escape sequence, ignore and return to NORMAL
                self._state = ParserState.NORMAL

        elif state == ParserState.CSI_PARAM:
            if char.isdigit() or char == ";":
                if len(self._csi_params) < MAX_CSI_PARAMS:
                    self._csi_params += char
            elif char == "m":
                # SGR — Select Graphic Rendition
                self._handle_sgr(self._csi_params)
                self._state = ParserState.NORMAL
            elif 0x40 <= ord(char) <= 0x7E:
                # Other CSI final byte — consume and ignore
                self._state = ParserState.NORMAL
            else:
                # Unexpected character, back to normal
                self._state = ParserState.NORMAL

        elif state == ParserState.OSC:
            if char == "\x07":  # BEL terminates OSC
                self._state = ParserState.NORMAL
            elif char == "\x1b":  # ESC might start ST (ESC \)
                self._state = ParserState.OSC_ESC

        elif state == ParserState.OSC_ESC:
            if char == "\\":  # ST complete — consume backslash
                self._state = ParserState.NORMAL
            else:
                # Not ST; return to NORMAL and reprocess this char
                self._state = ParserState.NORMAL
                self._process_char(char)

    def _finalize_current_span(self) -> None:
        """Save current text as a span if non-empty."""
        if self._current_text:
            # Compute effective palette index for live palette resolution.
            # Bold + standard (0-7) → bright (index + 8); otherwise use raw index.
            fg_pi: int | None = None
            if self._fg_index is not None:
                if self._bold and self._fg_index < 8:
                    fg_pi = self._fg_index + 8
                else:
                    fg_pi = self._fg_index

            self._current_spans.append(TextSpan(
                text=self._current_text,
                fg=self._fg,
                bg=self._bg,
                bold=self._bold,
                italic=self._italic,
                underline=self._underline,
                strikethrough=self._strikethrough,
                reverse=self._reverse,
                fg_palette_index=fg_pi,
                bg_palette_index=self._bg_index,
            ))
            self._current_text = ""

    def _finalize_line(self) -> None:
        """Complete the current line and start a new one."""
        self._finalize_current_span()
        line = Line(
            spans=self._current_spans if self._current_spans else [TextSpan(text="")],
            is_prompt=False,
            source="server",
            raw=bytes(self._raw_bytes),
        )
        self._completed_lines.append(line)
        self._current_spans = []
        self._raw_bytes.clear()

    def _handle_sgr(self, params_str: str) -> None:
        """Process SGR (Select Graphic Rendition) codes."""
        # Finalize current span before changing style
        self._finalize_current_span()

        if not params_str:
            params = [0]  # Empty CSI m = reset
        else:
            try:
                params = [int(p) if p else 0 for p in params_str.split(";")]
            except ValueError:
                return  # Malformed, ignore

        i = 0
        while i < len(params):
            code = params[i]

            if code == 0:
                # Reset all
                self._fg = DEFAULT_FG
                self._bg = DEFAULT_BG
                self._fg_index = None
                self._bg_index = None
                self._bold = False
                self._italic = False
                self._underline = False
                self._strikethrough = False
                self._reverse = False
            elif code == 1:
                self._bold = True
                # Recompute fg from index if using a standard color
                if self._fg_index is not None and self._fg_index < 8:
                    self._fg = self._colors[self._fg_index + 8]
            elif code == 3:
                self._italic = True
            elif code == 4:
                self._underline = True
            elif code == 7:
                self._reverse = True
            elif code == 9:
                self._strikethrough = True
            elif code == 22:
                self._bold = False
                # Recompute fg from index: revert to non-bright
                if self._fg_index is not None and self._fg_index < 8:
                    self._fg = self._colors[self._fg_index]
            elif code == 23:
                self._italic = False
            elif code == 24:
                self._underline = False
            elif code == 27:
                self._reverse = False
            elif code == 29:
                self._strikethrough = False
            elif 30 <= code <= 37:
                # Standard foreground — store index for bold interaction
                idx = code - 30
                self._fg_index = idx
                if self._bold:
                    self._fg = self._colors[idx + 8]
                else:
                    self._fg = self._colors[idx]
            elif code == 39:
                self._fg = DEFAULT_FG
                self._fg_index = None
            elif 40 <= code <= 47:
                self._bg_index = code - 40
                self._bg = self._colors[code - 40]
            elif code == 49:
                self._bg = DEFAULT_BG
                self._bg_index = None
            elif 90 <= code <= 97:
                # Bright foreground — already bright, no bold interaction
                self._fg_index = code - 90 + 8
                self._fg = self._colors[code - 90 + 8]
            elif 100 <= code <= 107:
                # Bright background
                self._bg_index = code - 100 + 8
                self._bg = self._colors[code - 100 + 8]
            elif code == 38:
                # Extended foreground color
                if i + 2 < len(params) and params[i + 1] == 5:
                    # 256-color: ESC[38;5;Nm
                    n = params[i + 2]
                    self._fg = ANSI_256_COLORS[n] if 0 <= n <= 255 else DEFAULT_FG
                    self._fg_index = None
                    i += 2
                elif i + 4 < len(params) and params[i + 1] == 2:
                    # 24-bit truecolor: ESC[38;2;R;G;Bm
                    r = max(0, min(255, params[i + 2]))
                    g = max(0, min(255, params[i + 3]))
                    b = max(0, min(255, params[i + 4]))
                    self._fg = (r, g, b)
                    self._fg_index = None
                    i += 4
                elif i + 1 < len(params):
                    # Unknown sub-command (e.g. 38;3;N) — skip sub-command id
                    i += 1
            elif code == 48:
                # Extended background color
                if i + 2 < len(params) and params[i + 1] == 5:
                    # 256-color: ESC[48;5;Nm
                    n = params[i + 2]
                    self._bg = ANSI_256_COLORS[n] if 0 <= n <= 255 else DEFAULT_BG
                    self._bg_index = None
                    i += 2
                elif i + 4 < len(params) and params[i + 1] == 2:
                    # 24-bit truecolor: ESC[48;2;R;G;Bm
                    r = max(0, min(255, params[i + 2]))
                    g = max(0, min(255, params[i + 3]))
                    b = max(0, min(255, params[i + 4]))
                    self._bg = (r, g, b)
                    self._bg_index = None
                    i += 4
                elif i + 1 < len(params):
                    # Unknown sub-command — skip sub-command id
                    i += 1

            i += 1

    def update_colors(self, colors: list[tuple[int, int, int]] | None) -> None:
        """Update the 16-color palette for future output."""
        if colors is not None:
            base = list(colors)
            if len(base) < 16:
                base.extend(ANSI_COLORS[len(base):])
            self._colors = base[:16]
        else:
            self._colors = list(ANSI_COLORS)

    def reset(self) -> None:
        """Reset parser to initial state."""
        self._state = ParserState.NORMAL
        self._fg = DEFAULT_FG
        self._bg = DEFAULT_BG
        self._fg_index = None
        self._bg_index = None
        self._bold = False
        self._italic = False
        self._underline = False
        self._strikethrough = False
        self._reverse = False
        self._current_text = ""
        self._current_spans = []
        self._csi_params = ""
        self._raw_bytes.clear()
