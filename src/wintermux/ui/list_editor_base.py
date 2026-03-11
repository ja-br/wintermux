"""Dialog base classes and shared widgets for winterMUX dialogs."""

from __future__ import annotations

import dataclasses
from abc import abstractmethod
from collections.abc import Callable
from typing import Generic, TypeVar

from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from wintermux.ui import theme

T = TypeVar("T")


# ------------------------------------------------------------------
# _TitleBar — shared custom title bar for frameless windows/dialogs
# ------------------------------------------------------------------


class _TitleBar(QWidget):
    """Custom title bar for frameless windows and dialogs.

    Parameters
    ----------
    window:
        The parent window this title bar controls.
    show_minimize:
        Show a minimize button (main window).
    show_maximize:
        Show a maximize button (main window).
    close_callback:
        Called when the close button is clicked.  Defaults to ``window.close``.
    """

    def __init__(
        self,
        window: QWidget,
        *,
        show_minimize: bool = False,
        show_maximize: bool = False,
        close_callback: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(window)
        self._window = window
        self._drag_pos: QPoint | None = None
        self.setMouseTracking(True)

        fm = self.fontMetrics()
        self.setFixedHeight(max(32, fm.height() + 16))

        # Title label spans full width as overlay, centered independently of buttons
        self._title_label = QLabel(self)
        self._title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._title_label.setStyleSheet(
            f"color: {theme.FG.hex}; font-weight: bold;"
            " border: none; background: transparent;"
        )

        # Buttons float on top via layout
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)

        btn_style = (
            f"QPushButton {{ color: {theme.SUBTEXT1.hex}; background: transparent;"
            " border: none; font-size: 14px; padding: 0; }}"
            f" QPushButton:hover {{ color: {theme.FG.hex}; }}"
        )
        btn_size = max(24, fm.height() + 8)

        layout.addStretch(1)

        if show_minimize:
            min_btn = QPushButton("\u2212")
            min_btn.setFixedSize(btn_size, btn_size)
            min_btn.clicked.connect(window.showMinimized)
            min_btn.setStyleSheet(btn_style)
            layout.addWidget(min_btn)
        if show_maximize:
            max_btn = QPushButton("\u25A1")
            max_btn.setFixedSize(btn_size, btn_size)
            max_btn.clicked.connect(self._toggle_maximize)
            max_btn.setStyleSheet(btn_style)
            layout.addWidget(max_btn)
        close_btn = QPushButton("\u2715")
        close_btn.setFixedSize(btn_size, btn_size)
        close_btn.clicked.connect(close_callback or window.close)
        close_btn.setStyleSheet(btn_style)
        layout.addWidget(close_btn)

    def set_title(self, title: str) -> None:
        self._title_label.setText(title)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._title_label.setGeometry(0, 0, self.width(), self.height())

    def _toggle_maximize(self) -> None:
        if self._window.isMaximized():
            self._window.showNormal()
        else:
            self._window.showMaximized()

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle_maximize()
        else:
            super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self._window.isMaximized():
                event.accept()
                return
            self._drag_pos = (
                event.globalPosition().toPoint()
                - self._window.frameGeometry().topLeft()
            )
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if (
            self._drag_pos is not None
            and event.buttons() & Qt.MouseButton.LeftButton
        ):
            self._window.move(
                event.globalPosition().toPoint() - self._drag_pos
            )
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = None
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        try:
            p.fillRect(self.rect(), theme.SURFACE2.qcolor)
            p.setPen(QPen(theme.BORDER.qcolor, 1))
            p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        finally:
            p.end()


class FramelessDialog(QDialog):
    """Frameless dialog styled as a terminal.css card.

    Subclasses should add their content to ``card_layout()`` instead of
    creating a new ``QVBoxLayout(self)``.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Dialog
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setMouseTracking(True)

        # Manual resize state
        self._resize_active_edges: Qt.Edge | None = None
        self._resize_start_pos: QPoint | None = None
        self._resize_start_geom: QRect | None = None

        self._outer_layout = QVBoxLayout(self)
        self._outer_layout.setContentsMargins(0, 0, 0, 0)
        self._outer_layout.setSpacing(0)

        self._title_bar = _TitleBar(self, close_callback=self.reject)
        self._outer_layout.addWidget(self._title_bar)

        self._card_layout = QVBoxLayout()
        self._card_layout.setContentsMargins(8, 8, 8, 8)
        self._outer_layout.addLayout(self._card_layout, 1)

    def setWindowTitle(self, title: str) -> None:
        super().setWindowTitle(title)
        self._title_bar.set_title(title)

    def card_layout(self) -> QVBoxLayout:
        """Layout for dialog content — use instead of QVBoxLayout(self)."""
        return self._card_layout

    # --- Resize support ---

    def _resize_margin(self) -> int:
        return max(5, int(5 * self.devicePixelRatioF()))

    def _hit_test_edge(self, pos) -> tuple[Qt.Edge | None, Qt.CursorShape | None]:
        x, y = pos.x(), pos.y()
        w, h = self.width(), self.height()
        m = self._resize_margin()
        left = x < m
        right = x >= w - m
        top = y < m
        bottom = y >= h - m
        if not (left or right or top or bottom):
            return None, None
        edges = None
        for flag, active in [
            (Qt.Edge.LeftEdge, left),
            (Qt.Edge.RightEdge, right),
            (Qt.Edge.TopEdge, top),
            (Qt.Edge.BottomEdge, bottom),
        ]:
            if active:
                edges = flag if edges is None else edges | flag
        if (left and top) or (right and bottom):
            cursor = Qt.CursorShape.SizeFDiagCursor
        elif (right and top) or (left and bottom):
            cursor = Qt.CursorShape.SizeBDiagCursor
        elif left or right:
            cursor = Qt.CursorShape.SizeHorCursor
        else:
            cursor = Qt.CursorShape.SizeVerCursor
        return edges, cursor

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            edges, _ = self._hit_test_edge(event.position())
            if edges is not None:
                wh = self.windowHandle()
                if wh and wh.startSystemResize(edges):
                    return
                # Fallback: manual resize
                self._resize_active_edges = edges
                self._resize_start_pos = event.globalPosition().toPoint()
                self._resize_start_geom = self.geometry()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._resize_active_edges is not None and self._resize_start_pos is not None:
            _do_manual_resize(
                self, event.globalPosition().toPoint(),
                self._resize_active_edges,
                self._resize_start_pos,
                self._resize_start_geom,
            )
            event.accept()
            return
        edges, cursor = self._hit_test_edge(event.position())
        if cursor is not None:
            self.setCursor(cursor)
            event.accept()
            return
        self.unsetCursor()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._resize_active_edges = None
            self._resize_start_pos = None
            self._resize_start_geom = None
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        try:
            p.fillRect(self.rect(), theme.BG.qcolor)
            p.setPen(QPen(theme.BORDER.qcolor, 1))
            p.drawRect(0, 0, self.width() - 1, self.height() - 1)
        finally:
            p.end()


# ------------------------------------------------------------------
# Manual resize helper (shared by FramelessDialog and MainWindow)
# ------------------------------------------------------------------


def _do_manual_resize(
    widget: QWidget,
    global_pos: QPoint,
    edges: Qt.Edge,
    start_pos: QPoint,
    start_geom: QRect | None,
) -> None:
    """Move/resize *widget* based on mouse delta from *start_pos*."""
    if start_geom is None:
        return
    dx = global_pos.x() - start_pos.x()
    dy = global_pos.y() - start_pos.y()
    g = QRect(start_geom)
    min_w = max(widget.minimumWidth(), 100)
    min_h = max(widget.minimumHeight(), 50)
    if edges & Qt.Edge.LeftEdge:
        new_left = g.left() + dx
        if g.right() - new_left + 1 >= min_w:
            g.setLeft(new_left)
    if edges & Qt.Edge.RightEdge:
        new_right = g.right() + dx
        if new_right - g.left() + 1 >= min_w:
            g.setRight(new_right)
    if edges & Qt.Edge.TopEdge:
        new_top = g.top() + dy
        if g.bottom() - new_top + 1 >= min_h:
            g.setTop(new_top)
    if edges & Qt.Edge.BottomEdge:
        new_bottom = g.bottom() + dy
        if new_bottom - g.top() + 1 >= min_h:
            g.setBottom(new_bottom)
    widget.setGeometry(g)


# ------------------------------------------------------------------
# TitledListPanel — border with title at top, footer at bottom
# ------------------------------------------------------------------


class TitledListPanel(QWidget):
    """Widget with a custom-painted border.

    The *title* text interrupts the top edge (like QGroupBox).
    An optional footer widget interrupts the bottom edge
    (like the ``← . →`` in Bagels' Period panel).
    """

    _TITLE_PAD = 4  # extra gap each side of title text in border
    _FOOTER_PAD = 4  # extra gap each side of footer widget in border
    _INSET = 4  # content inset from border

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._title = title
        self._footer: QWidget | None = None
        self._border_bottom_inset: int = 0  # extra space below border for footer

        # Content layout — top margin clears the title area
        fm = self.fontMetrics()
        self._title_height = fm.height()
        top = self._title_height + self._INSET
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(
            self._INSET + 2, top, self._INSET + 2, self._INSET + 2,
        )

    def content_layout(self) -> QVBoxLayout:
        return self._layout

    def set_footer(self, widget: QWidget) -> None:
        """Place *widget* centered on the bottom border edge."""
        widget.setParent(self)
        # Give the footer an opaque background so it covers the border line
        widget.setStyleSheet(f"background-color: {theme.BG.hex}; border: none;")
        self._footer = widget
        # Reserve space so the footer isn't clipped below the widget
        fh = widget.sizeHint().height()
        self._border_bottom_inset = fh // 2 + 1
        m = self._layout.contentsMargins()
        self._layout.setContentsMargins(
            m.left(), m.top(), m.right(),
            self._INSET + 2 + self._border_bottom_inset,
        )
        self._position_footer()

    def _position_footer(self) -> None:
        if not self._footer:
            return
        sz = self._footer.sizeHint()
        # Bottom border is inset from widget bottom edge
        border_bottom_y = self.height() - 1 - self._border_bottom_inset
        # Center the footer vertically on the border line
        x = self.width() - sz.width() - 8
        y = border_bottom_y - sz.height() // 2
        self._footer.setGeometry(x, y, sz.width(), sz.height())

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange:
            self._recalculate_margins()

    def _recalculate_margins(self) -> None:
        fm = self.fontMetrics()
        self._title_height = fm.height()
        top = self._title_height + self._INSET
        m = self._layout.contentsMargins()
        self._layout.setContentsMargins(m.left(), top, m.right(), m.bottom())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._position_footer()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        try:
            border_color = theme.BORDER.qcolor
            title_color = theme.MAUVE.qcolor

            fm = self.fontMetrics()
            half_title = fm.height() // 2

            # Border rectangle — starts half-title from top so title sits on edge,
            # ends _border_bottom_inset up from widget bottom so footer fits
            bx = 0
            by = half_title
            bw = self.width() - 1
            bh = self.height() - half_title - 1 - self._border_bottom_inset

            pen = QPen(border_color, 1)
            p.setPen(pen)

            # --- Top border with title gap ---
            title_x = 8
            title_text_w = fm.horizontalAdvance(self._title)
            gap_l = title_x - self._TITLE_PAD
            gap_r = title_x + title_text_w + self._TITLE_PAD

            if gap_l > bx:
                p.drawLine(bx, by, gap_l, by)
            p.drawLine(min(gap_r, bx + bw), by, bx + bw, by)

            # Title text in accent color
            p.setPen(title_color)
            p.drawText(title_x, fm.ascent(), self._title)
            p.setPen(pen)

            # --- Bottom border with footer gap ---
            bottom_y = by + bh
            if self._footer and self._footer.isVisible():
                fl = self._footer.x() - self._FOOTER_PAD
                fr = self._footer.x() + self._footer.width() + self._FOOTER_PAD
                p.drawLine(bx, bottom_y, max(bx, fl), bottom_y)
                if fr < bx + bw:
                    p.drawLine(fr, bottom_y, bx + bw, bottom_y)
            else:
                p.drawLine(bx, bottom_y, bx + bw, bottom_y)

            # --- Left and right borders ---
            p.drawLine(bx, by, bx, bottom_y)
            p.drawLine(bx + bw, by, bx + bw, bottom_y)
        finally:
            p.end()


# ------------------------------------------------------------------
# ListEditorDialog — base class
# ------------------------------------------------------------------


class ListEditorDialog(FramelessDialog, Generic[T]):
    """Template Method base for list/edit dialogs.

    Subclasses implement five hooks:
      _build_form, _load_item, _save_current, _item_label, _make_default
    """

    def __init__(
        self,
        items: list[T],
        *,
        title: str = "",
        min_size: tuple[int, int] = (600, 400),
        list_width: int = 200,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if title:
            self.setWindowTitle(title)
        self.setMinimumSize(*min_size)
        self._items: list[T] = [self._copy_item(item) for item in items]
        self._current_index: int = -1

        layout = self.card_layout()

        body = QHBoxLayout()
        layout.addLayout(body)

        # Left panel — titled border with list + add/remove in footer
        left = TitledListPanel(title)
        left.setFixedWidth(list_width)
        self._list = QListWidget()
        self._list.currentRowChanged.connect(self._on_row_changed)
        left.content_layout().addWidget(self._list)

        footer = QWidget()
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(2, 0, 2, 0)
        footer_layout.setSpacing(4)
        add_btn = QPushButton("\u2795")
        add_btn.clicked.connect(self._add_item)
        remove_btn = QPushButton("\u2796")
        remove_btn.clicked.connect(self._remove_item)
        footer_layout.addWidget(add_btn)
        footer_layout.addWidget(remove_btn)
        left.set_footer(footer)

        body.addWidget(left)

        # Right panel — subclass builds form inside this widget
        self._right_panel = QWidget()
        self._build_form(self._right_panel)
        # Ensure consistent vertical spacing across all editor dialogs
        _layout = self._right_panel.layout()
        if isinstance(_layout, QFormLayout):
            _layout.setVerticalSpacing(12)
        body.addWidget(self._right_panel, 1)  # stretch factor 1 — takes remaining space

        self._right_opacity = QGraphicsOpacityEffect(self._right_panel)
        self._right_panel.setGraphicsEffect(self._right_opacity)
        self._set_right_panel_active(False)

        # OK / Cancel
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._populate_list()

    # ------------------------------------------------------------------
    # Hooks — subclasses MUST override
    # ------------------------------------------------------------------

    @abstractmethod
    def _build_form(self, container: QWidget) -> None:
        """Create form widgets inside *container*."""

    @abstractmethod
    def _load_item(self, item: T) -> None:
        """Populate form widgets from *item*."""

    @abstractmethod
    def _save_current(self) -> None:
        """Write form values back to ``self._items[self._current_index]``.

        Implementations MUST start with the bounds guard::

            idx = self._current_index
            if idx < 0 or idx >= len(self._items):
                return
        """

    @abstractmethod
    def _item_label(self, item: T) -> str:
        """Return display text for *item* in the list widget."""

    @abstractmethod
    def _make_default(self) -> T:
        """Return a new blank item."""

    # ------------------------------------------------------------------
    # Overridable copy — safe default via dataclasses.replace
    # ------------------------------------------------------------------

    def _copy_item(self, item: T) -> T:
        """Shallow copy via ``dataclasses.replace()``.

        Override for items with mutable fields or private compiled caches.
        """
        return dataclasses.replace(item)  # type: ignore[type-var]

    # ------------------------------------------------------------------
    # Shared machinery
    # ------------------------------------------------------------------

    def _set_right_panel_active(self, active: bool) -> None:
        self._right_panel.setEnabled(active)
        self._right_opacity.setOpacity(1.0 if active else 0.3)

    def _populate_list(self) -> None:
        self._list.clear()
        for item in self._items:
            self._list.addItem(self._item_label(item))
        if self._items:
            self._list.setCurrentRow(0)

    def _on_row_changed(self, row: int) -> None:
        self._save_current()
        self._current_index = row
        if 0 <= row < len(self._items):
            self._set_right_panel_active(True)
            self._load_item(self._items[row])
        else:
            self._set_right_panel_active(False)

    def _add_item(self) -> None:
        item = self._make_default()
        self._items.append(item)
        self._list.addItem(self._item_label(item))
        self._list.setCurrentRow(len(self._items) - 1)

    def _remove_item(self) -> None:
        row = self._list.currentRow()
        if 0 <= row < len(self._items):
            self._current_index = -1
            self._items.pop(row)
            self._list.blockSignals(True)
            self._list.takeItem(row)
            self._list.blockSignals(False)
            if self._items:
                new_row = min(row, len(self._items) - 1)
                self._list.setCurrentRow(new_row)
            else:
                self._set_right_panel_active(False)

    def _on_accept(self) -> None:
        self._save_current()
        self.accept()

    def get_items(self) -> list[T]:
        return self._items
