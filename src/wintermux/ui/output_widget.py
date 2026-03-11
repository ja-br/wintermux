"""OutputWidget — custom QPainter-based MUD output display.

Virtual-scroll QAbstractScrollArea rendering only visible lines for O(visible)
paint performance at up to 500K lines. Supports ANSI colors, word-wrap,
mouse selection, freeze/pause, and context menu.

Uses a prefix-sum index for O(log N) scroll-to-line lookup and incremental
visual line tracking for O(1) scrollbar updates.
"""

from __future__ import annotations

import bisect

from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QClipboard,
    QColor,
    QFont,
    QFontMetricsF,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import QAbstractScrollArea, QApplication, QMenu, QScrollBar

from wintermux.core.buffer import OutputBuffer
from wintermux.core.event_bus import EventBus
from wintermux.core.events import FreezeStateChanged
from wintermux.core.text import DEFAULT_BG, DEFAULT_FG, Line, TextSpan
from wintermux.core.wrap import WrapCache, compute_wrap, order_selection
from wintermux.parsing.ansi import ANSI_COLORS
from wintermux.ui import theme

# Compact the prefix-sum array when this many stale entries accumulate.
_COMPACT_THRESHOLD = 50_000


class OutputWidget(QAbstractScrollArea):
    """Custom MUD output renderer with virtual scrolling."""

    def __init__(
        self,
        buffer: OutputBuffer,
        event_bus: EventBus | None = None,
        session_id: str = "",
        font_family: str = "",
        font_size: int = 12,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._buffer = buffer
        self._event_bus = event_bus
        self._session_id = session_id

        # Font setup
        if not font_family:
            import sys
            font_family = "Menlo" if sys.platform == "darwin" else "Monospace"
        self._font = QFont(font_family, font_size)
        self._font.setStyleHint(QFont.StyleHint.Monospace)
        fm = QFontMetricsF(self._font)
        self._char_width = fm.horizontalAdvance("M")
        self._char_height = fm.height()
        self._ascent = fm.ascent()

        # Font variant cache (avoid per-span QFont allocation in paint)
        self._font_cache: dict[tuple[bool, bool, bool, bool], QFont] = {}
        self._build_font_cache()

        # Per-widget wrap cache (LRU, not global)
        self._wrap_cache = WrapCache()

        # Scroll state
        self._frozen = False
        self._frozen_scroll_pos: int | None = None
        self._total_visual_lines = 0
        self._pending_update = False

        # Prefix-sum index for O(log N) visual→buffer mapping.
        # _prefix_sums[k] = total visual lines for the first k lines
        # tracked since the last rebuild.  _prefix_start marks the
        # offset corresponding to the current buffer front.
        self._prefix_sums: list[int] = [0]
        self._prefix_start: int = 0
        self._last_cols: int = 0

        # Selection state: (absolute_line_index, column)
        self._sel_start: tuple[int, int] | None = None
        self._sel_end: tuple[int, int] | None = None
        self._selecting = False

        # Live 16-color palette for palette-indexed spans
        self._palette: list[tuple[int, int, int]] = list(ANSI_COLORS[:16])

        # Customizable default fg/bg for non-palette-indexed spans
        self._default_fg: tuple[int, int, int] = DEFAULT_FG
        self._default_bg: tuple[int, int, int] = DEFAULT_BG
        # Viewport fill color — matches theme by default, tracks custom default_bg
        self._viewport_bg = theme.VIEWPORT_BG

        # Horizontal padding
        self._pad_left = 8
        self._pad_right = 8

        # Configure viewport
        self.viewport().setAutoFillBackground(False)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setCursor(Qt.CursorShape.IBeamCursor)

        # Scrollbar
        vbar = self.verticalScrollBar()
        vbar.valueChanged.connect(self._on_scrollbar_changed)

    # --- Font management ---

    def update_font(self, font_family: str, font_size: int) -> None:
        """Update the display font and recalculate all metrics."""
        if not font_family:
            import sys
            font_family = "Menlo" if sys.platform == "darwin" else "Monospace"
        self._font = QFont(font_family, font_size)
        self._font.setStyleHint(QFont.StyleHint.Monospace)
        fm = QFontMetricsF(self._font)
        self._char_width = fm.horizontalAdvance("M")
        self._char_height = fm.height()
        self._ascent = fm.ascent()
        self._build_font_cache()
        self._wrap_cache.clear()
        self._rebuild_visual_index()
        self._update_scrollbar()
        if not self._frozen:
            self._scroll_to_bottom()
        self.viewport().update()

    def update_palette(self, palette: list[tuple[int, int, int]]) -> None:
        """Update the 16-color palette for live recoloring of existing output."""
        self._palette = list(palette[:16])
        if len(self._palette) < 16:
            self._palette.extend(ANSI_COLORS[len(self._palette):16])
        self.viewport().update()

    def update_default_colors(
        self,
        fg: tuple[int, int, int] | None = None,
        bg: tuple[int, int, int] | None = None,
    ) -> None:
        """Update default fg/bg for non-palette-indexed text."""
        if fg is not None:
            self._default_fg = fg
        if bg is not None:
            self._default_bg = bg
            self._viewport_bg = QColor(*bg)
        self.viewport().update()

    def _build_font_cache(self) -> None:
        """Pre-build QFont for all bold/italic/underline/strikethrough combos."""
        self._font_cache.clear()
        for bold in (False, True):
            for italic in (False, True):
                for underline in (False, True):
                    for strike in (False, True):
                        f = QFont(self._font)
                        if bold:
                            f.setBold(True)
                        if italic:
                            f.setItalic(True)
                        if underline:
                            f.setUnderline(True)
                        if strike:
                            f.setStrikeOut(True)
                        self._font_cache[(bold, italic, underline, strike)] = f

    # --- Public API ---

    @property
    def frozen(self) -> bool:
        return self._frozen

    def set_frozen(self, frozen: bool) -> None:
        """Toggle output freeze state."""
        if frozen == self._frozen:
            return
        self._frozen = frozen
        if frozen:
            self._frozen_scroll_pos = self.verticalScrollBar().value()
        else:
            self._frozen_scroll_pos = None
            self._scroll_to_bottom()
        if self._event_bus:
            self._event_bus.publish(FreezeStateChanged(
                session_id=self._session_id, frozen=frozen,
            ))
        self.viewport().update()

    def viewport_cols(self) -> int:
        """Usable columns in the viewport."""
        if self._char_width <= 0:
            return 80
        usable = self.viewport().width() - self._pad_left - self._pad_right
        return max(1, int(usable / self._char_width))

    def viewport_rows(self) -> int:
        """Visible rows in the viewport."""
        if self._char_height <= 0:
            return 25
        return max(1, int(self.viewport().height() / self._char_height))

    def on_line_appended(self) -> None:
        """Called when a new line is added to the buffer. Incrementally
        updates the visual line index and batches repaints."""
        cols = self.viewport_cols()

        if cols != self._last_cols:
            # Column count changed (shouldn't happen outside resize, but be safe)
            self._rebuild_visual_index()
        else:
            new_line = self._buffer.get_absolute(self._buffer.total_appended - 1)
            if new_line is not None:
                count = len(compute_wrap(new_line.spans, cols, self._wrap_cache))
                self._prefix_sums.append(self._prefix_sums[-1] + count)

                # Advance _prefix_start to match any buffer evictions
                tracked = len(self._prefix_sums) - 1 - self._prefix_start
                actual = len(self._buffer)
                if tracked > actual:
                    self._prefix_start += tracked - actual

                self._total_visual_lines = (
                    self._prefix_sums[-1] - self._prefix_sums[self._prefix_start]
                )

                # Compact prefix array periodically
                if self._prefix_start > _COMPACT_THRESHOLD:
                    self._compact_prefix()

        if not self._pending_update:
            self._pending_update = True
            QTimer.singleShot(0, self._do_update)

    def clear_output(self) -> None:
        """Clear the output buffer and visual state."""
        self._buffer.clear()
        self._sel_start = None
        self._sel_end = None
        self._wrap_cache.clear()
        self._rebuild_visual_index()
        self._update_scrollbar()
        self.viewport().update()

    def select_all(self) -> None:
        """Select all text in the output buffer."""
        if len(self._buffer) == 0:
            return
        first = self._buffer.first_valid_index
        last = self._buffer.total_appended - 1
        last_line = self._buffer.get_absolute(last)
        if last_line is None:
            return
        last_col = len(last_line.plain_text())
        self._sel_start = (first, 0)
        self._sel_end = (last, last_col)
        self.viewport().update()

    def copy_selection(self) -> None:
        """Copy the current selection to clipboard."""
        text = self._get_selection_text()
        if text:
            QApplication.clipboard().setText(text)

    # --- Visual index ---

    def _rebuild_visual_index(self) -> None:
        """Rebuild the prefix-sum index from scratch (e.g. on resize)."""
        cols = self.viewport_cols()
        self._last_cols = cols
        self._wrap_cache.clear()
        self._prefix_sums = [0]
        self._prefix_start = 0
        total = 0
        first = self._buffer.first_valid_index
        count = len(self._buffer)
        for line in self._buffer.get_range_iter(first, count):
            vc = len(compute_wrap(line.spans, cols, self._wrap_cache))
            total += vc
            self._prefix_sums.append(total)
        self._total_visual_lines = total

    def _compact_prefix(self) -> None:
        """Trim stale entries from the prefix-sum array."""
        if self._prefix_start > 0:
            self._prefix_sums = self._prefix_sums[self._prefix_start:]
            self._prefix_start = 0

    def _find_line_at_visual(self, visual_row: int) -> tuple[int, int]:
        """Given a visual row, return (buffer_offset, sub_row).

        buffer_offset: 0-based index into the current buffer contents.
        sub_row: which wrapped sub-line within that buffer line.
        """
        if len(self._buffer) == 0 or self._total_visual_lines == 0:
            return (0, 0)

        base = self._prefix_sums[self._prefix_start]
        target_value = visual_row + base

        end = len(self._prefix_sums)
        idx = bisect.bisect_right(
            self._prefix_sums, target_value, self._prefix_start, end
        )

        # idx-1 is the last position where prefix_sums[pos] <= target_value
        pos = max(self._prefix_start, min(idx - 1, end - 1))

        buffer_offset = pos - self._prefix_start
        buffer_offset = max(0, min(buffer_offset, len(self._buffer) - 1))

        consumed = self._prefix_sums[pos] - base
        sub_row = max(0, visual_row - consumed)

        return (buffer_offset, sub_row)

    # --- Scrollbar ---

    def _do_update(self) -> None:
        self._pending_update = False
        self._update_scrollbar()
        if not self._frozen:
            self._scroll_to_bottom()
        self.viewport().update()

    def _update_scrollbar(self) -> None:
        vbar = self.verticalScrollBar()
        visible = self.viewport_rows()
        vbar.setRange(0, max(0, self._total_visual_lines - visible))
        vbar.setPageStep(visible)

    def _scroll_to_bottom(self) -> None:
        vbar = self.verticalScrollBar()
        vbar.setValue(vbar.maximum())

    def _on_scrollbar_changed(self, value: int) -> None:
        self.viewport().update()

    # --- Paint ---

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self.viewport())
        painter.setFont(self._font)

        vp = self.viewport().rect()
        painter.fillRect(vp, self._viewport_bg)

        cols = self.viewport_cols()
        scroll_pos = self.verticalScrollBar().value()

        if len(self._buffer) == 0:
            self._paint_frozen_badge(painter, vp)
            painter.end()
            return

        # O(log N) lookup for the starting buffer line
        buffer_offset, skip_sub = self._find_line_at_visual(scroll_pos)

        first = self._buffer.first_valid_index
        abs_idx = first + buffer_offset
        remaining = len(self._buffer) - buffer_offset

        sel = order_selection(self._sel_start, self._sel_end)

        y = 0.0
        for line in self._buffer.get_range_iter(abs_idx, remaining):
            wrapped = compute_wrap(line.spans, cols, self._wrap_cache)

            for wrap_idx, sub_spans in enumerate(wrapped):
                if skip_sub > 0:
                    skip_sub -= 1
                    continue

                if y >= vp.height():
                    break

                self._paint_line(
                    painter, sub_spans, y, vp.width(),
                    abs_idx, wrap_idx, cols, sel,
                )
                y += self._char_height

            if y >= vp.height():
                break
            abs_idx += 1

        self._paint_frozen_badge(painter, vp)
        painter.end()

    def _paint_frozen_badge(self, painter: QPainter, vp) -> None:
        """Draw the PAUSED indicator if frozen."""
        if not self._frozen:
            return
        painter.setPen(theme.PAUSED_TEXT_COLOR)
        badge_font = QFont(self._font)
        badge_font.setBold(True)
        badge_font.setPointSize(max(8, self._font.pointSize() - 1))
        painter.setFont(badge_font)
        text = "PAUSED"
        fm = QFontMetricsF(badge_font)
        tw = fm.horizontalAdvance(text)
        th = fm.height()
        margin = 6
        rx = vp.width() - tw - margin * 2
        ry = margin
        painter.fillRect(
            QRect(int(rx - margin), int(ry), int(tw + margin * 2), int(th + margin)),
            theme.PAUSED_BADGE_BG,
        )
        painter.drawText(int(rx), int(ry + fm.ascent()), text)
        painter.setFont(self._font)

    def _paint_line(
        self,
        painter: QPainter,
        spans: list[TextSpan],
        y: float,
        vp_width: int,
        abs_idx: int,
        wrap_idx: int,
        cols: int,
        sel: tuple[tuple[int, int], tuple[int, int]] | None,
    ) -> None:
        x = float(self._pad_left)
        col = wrap_idx * cols

        for span in spans:
            # Resolve palette-indexed colors against the live palette
            if span.fg_palette_index is not None:
                fg = self._palette[span.fg_palette_index]
            elif span.fg == DEFAULT_FG:
                fg = self._default_fg
            else:
                fg = span.fg
            if span.bg_palette_index is not None:
                bg = self._palette[span.bg_palette_index]
            elif span.bg == DEFAULT_BG:
                bg = self._default_bg
            else:
                bg = span.bg
            if span.reverse:
                fg, bg = bg, fg
            if span.bold and span.fg_palette_index is None and span.fg == DEFAULT_FG:
                fg = (255, 255, 255)

            text = span.text
            tw = len(text) * self._char_width

            # Background — skip if matches viewport fill color
            if bg != self._default_bg:
                painter.fillRect(
                    QRect(int(x), int(y), int(tw), int(self._char_height)),
                    QColor(*bg),
                )

            # Selection highlight
            if sel is not None:
                sel_start, sel_end = sel
                span_start_col = col
                span_end_col = col + len(text)
                line_sel_start = 0
                line_sel_end = 0
                if abs_idx == sel_start[0] and abs_idx == sel_end[0]:
                    line_sel_start = sel_start[1]
                    line_sel_end = sel_end[1]
                elif abs_idx == sel_start[0]:
                    line_sel_start = sel_start[1]
                    line_sel_end = span_end_col + cols
                elif abs_idx == sel_end[0]:
                    line_sel_start = 0
                    line_sel_end = sel_end[1]
                elif sel_start[0] < abs_idx < sel_end[0]:
                    line_sel_start = 0
                    line_sel_end = span_end_col + cols

                hl_start = max(span_start_col, line_sel_start)
                hl_end = min(span_end_col, line_sel_end)
                if hl_start < hl_end:
                    hx = x + (hl_start - span_start_col) * self._char_width
                    hw = (hl_end - hl_start) * self._char_width
                    painter.fillRect(
                        QRect(int(hx), int(y), int(hw), int(self._char_height)),
                        theme.SELECTION_HIGHLIGHT,
                    )

            # Text — use cached font variant
            font_key = (span.bold, span.italic, span.underline, span.strikethrough)
            painter.setFont(self._font_cache[font_key])
            painter.setPen(QColor(*fg))
            painter.drawText(int(x), int(y + self._ascent), text)

            col += len(text)
            x += tw

        # Restore base font
        painter.setFont(self._font)

    # --- Mouse selection ---

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = self._pixel_to_buffer_pos(event.position())
            if pos is not None:
                self._sel_start = pos
                self._sel_end = pos
                self._selecting = True
                self.viewport().update()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._selecting:
            pos = self._pixel_to_buffer_pos(event.position())
            if pos is not None:
                self._sel_end = pos
                self.viewport().update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._selecting = False
        super().mouseReleaseEvent(event)

    def _pixel_to_buffer_pos(self, point) -> tuple[int, int] | None:
        """Convert viewport pixel coords to (absolute_line_index, column)."""
        cols = self.viewport_cols()
        scroll_pos = self.verticalScrollBar().value()
        row_from_top = int(point.y() / self._char_height)
        col = max(0, int((point.x() - self._pad_left) / self._char_width))

        target_visual = scroll_pos + row_from_top

        if len(self._buffer) == 0:
            return None

        buffer_offset, sub_row = self._find_line_at_visual(target_visual)
        first = self._buffer.first_valid_index
        abs_idx = first + buffer_offset

        line = self._buffer.get_absolute(abs_idx)
        if line is None:
            # Past end of buffer
            last_idx = self._buffer.total_appended - 1
            last_line = self._buffer.get_absolute(last_idx)
            if last_line:
                return (last_idx, len(last_line.plain_text()))
            return None

        actual_col = sub_row * cols + col
        line_len = len(line.plain_text())
        actual_col = min(actual_col, line_len)
        return (abs_idx, actual_col)

    def _get_selection_text(self) -> str:
        """Get the selected text as a plain string."""
        sel = order_selection(self._sel_start, self._sel_end)
        if sel is None:
            return ""
        sel_start, sel_end = sel
        lines = []
        for abs_idx in range(sel_start[0], sel_end[0] + 1):
            line = self._buffer.get_absolute(abs_idx)
            if line is None:
                continue
            text = line.plain_text()
            start_col = sel_start[1] if abs_idx == sel_start[0] else 0
            end_col = sel_end[1] if abs_idx == sel_end[0] else len(text)
            lines.append(text[start_col:end_col])
        return "\n".join(lines)

    # --- Scroll ---

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        steps = -delta // 40 if delta else 0
        vbar = self.verticalScrollBar()
        vbar.setValue(vbar.value() + steps)
        event.accept()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._rebuild_visual_index()
        self._update_scrollbar()
        if not self._frozen:
            self._scroll_to_bottom()

    # --- Context menu ---

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)

        # Line timestamp
        pos = self._pixel_to_buffer_pos(event.pos())
        if pos is not None:
            line = self._buffer.get_absolute(pos[0])
            if line is not None:
                from datetime import datetime
                dt = datetime.fromtimestamp(line.timestamp)
                ts_action = menu.addAction(dt.strftime("%H:%M:%S"))
                ts_action.setEnabled(False)
                menu.addSeparator()

        copy_action = menu.addAction("Copy")
        copy_action.setShortcut("Ctrl+C")
        copy_action.triggered.connect(self.copy_selection)

        select_all_action = menu.addAction("Select All")
        select_all_action.triggered.connect(self.select_all)

        menu.addSeparator()

        freeze_action = menu.addAction("Freeze Output")
        freeze_action.setCheckable(True)
        freeze_action.setChecked(self._frozen)
        freeze_action.triggered.connect(lambda checked: self.set_frozen(checked))

        clear_action = menu.addAction("Clear Output")
        clear_action.triggered.connect(self.clear_output)

        menu.addSeparator()

        find_action = menu.addAction("Find...")
        find_action.setEnabled(False)

        highlight_action = menu.addAction("Highlight Phrase...")
        highlight_action.setEnabled(False)

        menu.exec(event.globalPos())
