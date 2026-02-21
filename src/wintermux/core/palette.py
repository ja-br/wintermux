"""Catppuccin Mocha palette — Qt-free RGB tuples (single source of truth).

All colors are (R, G, B) tuples. No PySide6 imports allowed in core/.
Reference: https://github.com/catppuccin/catppuccin
"""

from __future__ import annotations

# --- Catppuccin Mocha base colors ---

ROSEWATER: tuple[int, int, int] = (245, 224, 220)
FLAMINGO: tuple[int, int, int] = (242, 205, 205)
PINK: tuple[int, int, int] = (245, 194, 231)
MAUVE: tuple[int, int, int] = (203, 166, 247)
RED: tuple[int, int, int] = (243, 139, 168)
MAROON: tuple[int, int, int] = (235, 160, 172)
PEACH: tuple[int, int, int] = (250, 179, 135)
YELLOW: tuple[int, int, int] = (249, 226, 175)
GREEN: tuple[int, int, int] = (166, 227, 161)
TEAL: tuple[int, int, int] = (148, 226, 213)
SKY: tuple[int, int, int] = (137, 220, 235)
SAPPHIRE: tuple[int, int, int] = (116, 199, 236)
BLUE: tuple[int, int, int] = (137, 180, 250)
LAVENDER: tuple[int, int, int] = (180, 190, 254)

# Grays (dark to light)
CRUST: tuple[int, int, int] = (17, 17, 27)
MANTLE: tuple[int, int, int] = (24, 24, 37)
BASE: tuple[int, int, int] = (30, 30, 46)
SURFACE0: tuple[int, int, int] = (49, 50, 68)
SURFACE1: tuple[int, int, int] = (69, 71, 90)
SURFACE2: tuple[int, int, int] = (88, 91, 112)
OVERLAY0: tuple[int, int, int] = (108, 112, 134)
OVERLAY1: tuple[int, int, int] = (127, 132, 156)
OVERLAY2: tuple[int, int, int] = (147, 153, 178)
SUBTEXT0: tuple[int, int, int] = (166, 173, 200)
SUBTEXT1: tuple[int, int, int] = (186, 194, 222)
TEXT: tuple[int, int, int] = (205, 214, 244)

# --- Semantic aliases ---

DEFAULT_FG: tuple[int, int, int] = TEXT
DEFAULT_BG: tuple[int, int, int] = BASE
SYSTEM_MSG_FG: tuple[int, int, int] = YELLOW
ECHO_CMD_FG: tuple[int, int, int] = OVERLAY1
ERROR_FG: tuple[int, int, int] = RED
