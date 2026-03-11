"""UI color palette — Qt-free RGB tuples (single source of truth).

All colors are (R, G, B) tuples. No PySide6 imports allowed in core/.
"""

from __future__ import annotations

# --- Grays (dark to light) ---

CRUST: tuple[int, int, int] = (17, 17, 27)
SURFACE0: tuple[int, int, int] = (49, 50, 68)
SURFACE1: tuple[int, int, int] = (69, 71, 90)
SURFACE2: tuple[int, int, int] = (88, 91, 112)
OVERLAY0: tuple[int, int, int] = (108, 112, 134)
OVERLAY1: tuple[int, int, int] = (127, 132, 156)
SUBTEXT0: tuple[int, int, int] = (166, 173, 200)
SUBTEXT1: tuple[int, int, int] = (186, 194, 222)

# --- Accent / highlight colors ---

MAUVE: tuple[int, int, int] = (203, 166, 247)
LAVENDER: tuple[int, int, int] = (180, 190, 254)
RED: tuple[int, int, int] = (243, 139, 168)
BLUE: tuple[int, int, int] = (137, 180, 250)
YELLOW: tuple[int, int, int] = (249, 226, 175)

# --- Semantic aliases ---

DEFAULT_FG: tuple[int, int, int] = (224, 224, 224)     # #e0e0e0 — matches theme FG
DEFAULT_BG: tuple[int, int, int] = (15, 15, 15)        # #0f0f0f — matches theme viewport BG
SYSTEM_MSG_FG: tuple[int, int, int] = YELLOW
ECHO_CMD_FG: tuple[int, int, int] = OVERLAY1
ERROR_FG: tuple[int, int, int] = RED