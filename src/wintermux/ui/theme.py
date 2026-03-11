"""winterMUX theme — TUI-inspired dark theme.
"""

from __future__ import annotations

from PySide6.QtGui import QColor

from wintermux.core import palette


# --- ThemeColor abstraction ---


class ThemeColor:
    """Single color value usable in QSS, inline CSS, and QPainter contexts."""

    __slots__ = ("_r", "_g", "_b", "_a", "_qcolor")

    def __init__(self, r: int, g: int, b: int, a: int = 255) -> None:
        self._r = r
        self._g = g
        self._b = b
        self._a = a
        self._qcolor: QColor | None = None

    @classmethod
    def from_tuple(cls, rgb: tuple[int, int, int], a: int = 255) -> ThemeColor:
        return cls(rgb[0], rgb[1], rgb[2], a)

    @property
    def hex(self) -> str:
        """Hex string for QSS interpolation (e.g. '#cba6f7')."""
        return f"#{self._r:02x}{self._g:02x}{self._b:02x}"

    @property
    def css(self) -> str:
        """Inline CSS color value (rgb/rgba)."""
        if self._a == 255:
            return f"rgb({self._r}, {self._g}, {self._b})"
        return f"rgba({self._r}, {self._g}, {self._b}, {self._a})"

    @property
    def qcolor(self) -> QColor:
        """Lazy QColor for QPainter use."""
        if self._qcolor is None:
            self._qcolor = QColor(self._r, self._g, self._b, self._a)
        return self._qcolor


# --- Public ThemeColor instances ---

BG = ThemeColor(0x0F, 0x0F, 0x0F)
BORDER = ThemeColor(0x33, 0x33, 0x33)
FG = ThemeColor(0xE0, 0xE0, 0xE0)
FG_DIM = ThemeColor(0x88, 0x88, 0x88)
STATUSBAR_BG = ThemeColor(0x28, 0x28, 0x26)

SURFACE0 = ThemeColor.from_tuple(palette.SURFACE0)
SURFACE1 = ThemeColor.from_tuple(palette.SURFACE1)
SURFACE2 = ThemeColor.from_tuple(palette.SURFACE2)
OVERLAY0 = ThemeColor.from_tuple(palette.OVERLAY0)
OVERLAY1 = ThemeColor.from_tuple(palette.OVERLAY1)
SUBTEXT0 = ThemeColor.from_tuple(palette.SUBTEXT0)
SUBTEXT1 = ThemeColor.from_tuple(palette.SUBTEXT1)
MAUVE = ThemeColor.from_tuple(palette.MAUVE)
LAVENDER = ThemeColor.from_tuple(palette.LAVENDER)
RED = ThemeColor.from_tuple(palette.RED)
BLUE = ThemeColor.from_tuple(palette.BLUE)
CRUST = ThemeColor.from_tuple(palette.CRUST)

# --- QColor constants for QPainter (hot path — pre-materialized) ---

VIEWPORT_BG = BG.qcolor
SELECTION_HIGHLIGHT = ThemeColor.from_tuple(palette.MAUVE, a=102).qcolor
PAUSED_TEXT_COLOR = RED.qcolor
PAUSED_BADGE_BG = ThemeColor.from_tuple(palette.RED, a=50).qcolor

# --- CSS snippet constants for palette bypasses ---

PIPE_CSS = f"color: {OVERLAY0.css}; margin: 0px 2px; border: none;"
PLACEHOLDER_BG = ThemeColor(0x1E, 0x1E, 0x2E)
ERROR_CSS = f"color: {RED.css};"
COLOR_BUTTON_BORDER_CSS = f"border: 1px solid {FG_DIM.css};"
TITLEBAR_LABEL_CSS = f"color: {FG.hex}; font-weight: bold; border: none; background: transparent;"
FOOTER_BG_CSS = f"background-color: {BG.hex}; border: none;"
TEXT_BROWSER_CSS = (
    f"QTextBrowser {{"
    f" background-color: {BG.hex};"
    f" color: {FG.hex};"
    f" border: none;"
    f" padding: 8px;"
    f"}}"
)
COLOR_LABEL_CSS = f"font-size: 9px; color: {FG_DIM.hex}; border: none;"


def titlebar_btn_css(font_size_px: int) -> str:
    """Title-bar button stylesheet with caller-specified font size."""
    return (
        f"QPushButton {{ color: {SUBTEXT1.hex}; background: transparent;"
        f" border: none; font-size: {font_size_px}px; padding: 0; }}"
        f" QPushButton:hover {{ color: {FG.hex}; }}"
    )


# --- Tab button styles ---
# Like Bagels header tabs: text-only, no borders.
# Active = reverse (accent bg, dark text). Unread = accent text + bold.

TAB_STYLE_EMPTY = (
    f"QPushButton {{ color: {FG_DIM.hex}; background: {BG.hex};"
    f" border: 1px solid {BORDER.hex}; font-size: 10pt; padding: 0px 2px; }}"
)
TAB_STYLE_OCCUPIED = (
    f"QPushButton {{ color: {FG.hex}; background: {BG.hex};"
    f" border: 1px solid {BORDER.hex}; font-size: 10pt; padding: 0px 2px; }}"
)
TAB_STYLE_ACTIVE = (
    f"QPushButton {{ color: {CRUST.hex}; background: {MAUVE.hex};"
    f" border: 1px solid {MAUVE.hex}; font-size: 10pt; font-weight: bold;"
    " padding: 0px 2px; }"
)
TAB_STYLE_UNREAD = (
    f"QPushButton {{ color: {LAVENDER.hex}; background: {BG.hex};"
    f" border: 1px solid {LAVENDER.hex}; font-size: 10pt; font-weight: bold;"
    " padding: 0px 2px; }"
)

# --- Splitter handle style ---

SPLITTER_HANDLE_STYLE = (
    f"QSplitter {{ background: {BG.hex}; }}"
    f" QSplitter::handle:vertical {{ border-top: 1px dashed {BORDER.hex};"
    " background: none; height: 1px; }"
)

# --- Composable Global QSS ---

_DEFAULT_COLORS: dict[str, ThemeColor] = {
    "bg": BG,
    "border": BORDER,
    "fg": FG,
    "fg_dim": FG_DIM,
    "statusbar_bg": STATUSBAR_BG,
    "surface0": SURFACE0,
    "surface1": SURFACE1,
    "surface2": SURFACE2,
    "mauve": MAUVE,
    "crust": CRUST,
    "overlay1": OVERLAY1,
    "placeholder_bg": PLACEHOLDER_BG,
}

_QSS_TEMPLATE = """\
/* === Base — reset all widgets, then selectively add borders === */
* {{
    background-color: {bg};
    color: {fg};
    border: none;
    font-family: "Menlo", "Consolas", "DejaVu Sans Mono", monospace;
}}

QLabel, QCheckBox, QRadioButton {{
    background-color: transparent;
}}

/* === Menu bar === */
QMenuBar {{
    background-color: {bg};
    border-bottom: 1px dashed {border};
}}
QMenuBar::item {{
    padding: 4px 8px;
}}
QMenuBar::item:selected {{
    background-color: {surface0};
}}

/* === Menus (floating popups need containment) === */
QMenu {{
    background-color: {bg};
    border: 1px solid {border};
}}
QMenu::item {{
    padding: 4px 16px;
}}
QMenu::item:selected {{
    background-color: {mauve};
    color: {crust};
}}
QMenu::separator {{
    height: 0px;
    background: none;
    border-bottom: 1px dashed {border};
    margin: 4px 8px;
}}
QMenu::item:disabled {{
    color: {fg_dim};
}}

/* === Toolbar === */
QToolBar {{
    background-color: {bg};
    border-bottom: 1px dashed {border};
    spacing: 2px;
    padding: 0px;
    margin: 0px;
}}
QToolButton {{
    background-color: transparent;
    border: 1px solid transparent;
}}
QToolButton:hover {{
    border-color: {border};
}}
QToolButton:checked {{
    background-color: {surface0};
    border-color: {border};
}}

/* === Placeholder (no worlds open) === */
#central_area {{
    background-color: {placeholder_bg};
}}
#placeholder_label {{
    color: {overlay1};
    font-size: 14px;
}}

/* === Status bar === */
QStatusBar, QStatusBar * {{
    background-color: {statusbar_bg};
}}
QStatusBar {{
    border-top: 1px solid {border};
}}
QStatusBar QLabel {{
    color: {fg};
    background-color: {statusbar_bg};
}}

/* ==========================================================
   Content panels — the .module-container equivalent from Bagels.
   ONLY these widget types get borders.
   Muted when unfocused, accent on focus.
   ========================================================== */
QAbstractScrollArea {{
    background-color: {bg};
    border: none;
}}

QPlainTextEdit {{
    background-color: {bg};
    border: 1px solid {border};
    padding: 4px 8px;
    selection-background-color: {mauve};
    selection-color: {crust};
}}
QPlainTextEdit:focus {{
    border: 1px solid {fg};
}}

/* === Scroll bars — ultra-thin === */
QScrollBar:vertical {{
    background: {bg};
    width: 6px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {surface2};
    min-height: 20px;
}}
QScrollBar::handle:vertical:hover {{
    background: {mauve};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
}}

/* === Dialog inputs — terminal.css: same bg as page, solid border === */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background-color: {bg};
    border: 1px solid {border};
    padding: 4px 8px;
    min-height: 20px;
    selection-background-color: {mauve};
    selection-color: {crust};
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border: 1px solid {fg};
}}
QComboBox::drop-down {{
    border-left: 1px solid {border};
    background: transparent;
}}
QComboBox QAbstractItemView {{
    background-color: {bg};
    selection-background-color: {mauve};
    selection-color: {crust};
}}

/* === Buttons — ghost style: transparent bg, solid border === */
QPushButton {{
    background-color: transparent;
    border: 1px solid {border};
    padding: 4px 12px;
}}
QPushButton:hover {{
    border-color: {fg};
    color: {fg};
}}
QPushButton:pressed {{
    background-color: {surface1};
}}

/* === Check boxes === */
QCheckBox {{
    spacing: 6px;
}}
QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    background: {surface0};
    border: 1px solid {border};
}}
QCheckBox::indicator:checked {{
    background: {mauve};
}}

/* === Group boxes === */
QGroupBox {{
    background-color: transparent;
    border: 1px solid {border};
    margin-top: 8px;
    padding-top: 8px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 4px;
    color: {mauve};
}}

/* === Tab widget (dialogs) === */
QTabWidget::pane {{
    background: {bg};
    border: 1px solid {border};
}}
QTabBar::tab {{
    background: {bg};
    color: {fg_dim};
    border: 1px solid {border};
    padding: 4px 12px;
    margin-right: 1px;
}}
QTabBar::tab:selected {{
    color: {fg};
    border-bottom: 2px solid {mauve};
}}
QTabBar::tab:hover {{
    color: {fg};
}}

/* === List widget === */
QListWidget {{
    background-color: {bg};
    border: none;
}}
QListWidget::item:selected {{
    background-color: {mauve};
    color: {crust};
}}
QListWidget::item:hover {{
    background-color: {surface0};
}}

/* === Tooltips (floating, need containment) === */
QToolTip {{
    background-color: {bg};
    border: 1px solid {border};
    padding: 2px 4px;
}}

/* === Dialog buttons — flat === */
QDialogButtonBox QPushButton {{
    min-width: 70px;
}}

/* === Font combo box === */
QFontComboBox {{
    background-color: {bg};
}}
"""


def build_qss(**overrides: ThemeColor) -> str:
    """Build the global QSS string, optionally overriding semantic colors."""
    colors = dict(_DEFAULT_COLORS)
    colors.update(overrides)
    return _QSS_TEMPLATE.format(**{k: v.hex for k, v in colors.items()})


GLOBAL_QSS = build_qss()
