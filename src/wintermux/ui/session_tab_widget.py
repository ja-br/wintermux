"""SessionTabWidget + WorldTabBar — tabbed session management.

WorldTabBar: 10 numbered QPushButtons with visual state management.
SessionTabWidget: QStackedWidget managing up to 10 session pages.
Per ui-design.md Components 2 and 7.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QHBoxLayout,
    QMenu,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from wintermux.automation.models import MacroSendType
from wintermux.core.event_bus import EventBus
from wintermux.core.events import LineReceived, WorldActivated
from wintermux.session import Session
from wintermux.ui import theme
from wintermux.ui.command_input import CommandInput
from wintermux.ui.output_widget import OutputWidget

MAX_SLOTS = 10


class WorldTabBar(QWidget):
    """10 numbered buttons [1]-[10] with 4 visual states."""

    tab_clicked = Signal(int)  # 0-based slot index

    # Style constants — sized to match 16px toolbar icons
    _STYLE_EMPTY = theme.TAB_STYLE_EMPTY
    _STYLE_OCCUPIED = theme.TAB_STYLE_OCCUPIED
    _STYLE_ACTIVE = theme.TAB_STYLE_ACTIVE
    _STYLE_UNREAD = theme.TAB_STYLE_UNREAD

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self._buttons: list[QPushButton] = []
        self._states: list[str] = ["empty"] * MAX_SLOTS  # empty/occupied/active/unread
        self._session_ids: list[str] = [""] * MAX_SLOTS

        for i in range(MAX_SLOTS):
            label = str(i + 1) if i < 9 else "10"
            btn = QPushButton(label)
            btn.setFixedSize(24, 20)
            btn.setStyleSheet(self._STYLE_EMPTY)
            btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            btn.customContextMenuRequested.connect(
                lambda pos, slot=i: self._show_context_menu(slot, pos)
            )
            btn.clicked.connect(lambda checked=False, slot=i: self.tab_clicked.emit(slot))
            layout.addWidget(btn)
            self._buttons.append(btn)

        layout.addStretch()

    # Context menu callback — set by MainWindow
    _context_menu_callback = None

    def set_context_menu_callback(self, callback) -> None:
        """Set callback(slot, action_name) for context menu actions."""
        self._context_menu_callback = callback

    def _show_context_menu(self, slot: int, pos) -> None:
        if self._states[slot] == "empty":
            return
        menu = QMenu(self)
        props_action = menu.addAction("World Properties...")
        disconnect_action = menu.addAction("Disconnect")
        close_action = menu.addAction("Close World")
        action = menu.exec(self._buttons[slot].mapToGlobal(pos))
        if action is None or self._context_menu_callback is None:
            return
        if action == props_action:
            self._context_menu_callback(slot, "properties")
        elif action == disconnect_action:
            self._context_menu_callback(slot, "disconnect")
        elif action == close_action:
            self._context_menu_callback(slot, "close")

    def assign_slot(self, slot: int, session_id: str, world_name: str) -> None:
        """Mark slot as occupied."""
        self._session_ids[slot] = session_id
        self._states[slot] = "occupied"
        self._buttons[slot].setStyleSheet(self._STYLE_OCCUPIED)
        self._buttons[slot].setToolTip(world_name)

    def clear_slot(self, slot: int) -> None:
        """Mark slot as empty."""
        self._session_ids[slot] = ""
        self._states[slot] = "empty"
        self._buttons[slot].setStyleSheet(self._STYLE_EMPTY)
        self._buttons[slot].setToolTip("")

    def set_active(self, slot: int) -> None:
        """Highlight active slot, un-highlight previous."""
        for i in range(MAX_SLOTS):
            if i == slot:
                self._states[i] = "active"
                self._buttons[i].setStyleSheet(self._STYLE_ACTIVE)
            elif self._states[i] == "active":
                self._states[i] = "occupied"
                self._buttons[i].setStyleSheet(self._STYLE_OCCUPIED)

    def set_unread(self, slot: int, unread: bool) -> None:
        """Toggle unread indicator for a slot."""
        if self._states[slot] == "active":
            return  # Don't mark active tab as unread
        if unread:
            self._states[slot] = "unread"
            self._buttons[slot].setStyleSheet(self._STYLE_UNREAD)
        else:
            self._states[slot] = "occupied"
            self._buttons[slot].setStyleSheet(self._STYLE_OCCUPIED)

    def next_free_slot(self) -> int | None:
        """Find lowest empty slot. Returns None if all full."""
        for i in range(MAX_SLOTS):
            if self._states[i] == "empty":
                return i
        return None

    def session_id_at(self, slot: int) -> str:
        """Get session_id at a slot."""
        return self._session_ids[slot]

    def slot_for_session(self, session_id: str) -> int | None:
        """Find slot index for a session_id."""
        for i in range(MAX_SLOTS):
            if self._session_ids[i] == session_id:
                return i
        return None


class _TabPage(QWidget):
    """Per-session container: OutputWidget + CommandInput with resizable splitter."""

    def __init__(
        self,
        session: Session,
        font_family: str = "",
        font_size: int = 12,
        input_font_family: str = "",
        input_font_size: int = 0,
        palette: list[tuple[int, int, int]] | None = None,
        default_fg: tuple[int, int, int] | None = None,
        default_bg: tuple[int, int, int] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.session = session

        # Use output font as fallback for input font
        effective_input_family = input_font_family or font_family
        effective_input_size = input_font_size if input_font_size > 0 else font_size

        self.output_widget = OutputWidget(
            buffer=session.buffer,
            event_bus=session.event_bus,
            session_id=session.session_id,
            font_family=font_family,
            font_size=font_size,
        )
        if palette is not None:
            self.output_widget.update_palette(palette)
        if default_fg is not None or default_bg is not None:
            self.output_widget.update_default_colors(fg=default_fg, bg=default_bg)
        self.command_input = CommandInput(
            history=session.history,
            font_family=effective_input_family,
            font_size=effective_input_size,
        )

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(self.output_widget)
        splitter.addWidget(self.command_input)
        splitter.setStretchFactor(0, 1)   # output gets all stretch
        splitter.setStretchFactor(1, 0)   # input stays small by default
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(1)
        # Style the handle so it's visible and shows resize cursor
        splitter.setStyleSheet(theme.SPLITTER_HANDLE_STYLE)
        handle = splitter.handle(1)
        if handle:
            handle.setCursor(Qt.CursorShape.SplitVCursor)
        # Output gets most space; input starts at ~1.5 lines tall
        splitter.setSizes([600, 30])

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(splitter)

        # Wire command submission
        self.command_input.command_submitted.connect(session.process_command)

        # Wire macro key requests
        self.command_input.macro_requested.connect(self._on_macro_requested)

        # Wire line reception to output widget update
        session.event_bus.subscribe(LineReceived, self._on_line_received)

    def _on_macro_requested(self, key_string: str) -> None:
        handled, send_type, command = self.session.handle_macro(key_string)
        if not handled:
            return
        if send_type == MacroSendType.REPLACE_COMMAND:
            self.command_input.setPlainText(command)
            self.command_input._move_cursor_to_end()
        elif send_type == MacroSendType.ADD_TO_COMMAND:
            current = self.command_input.toPlainText()
            self.command_input.setPlainText(current + command)
            self.command_input._move_cursor_to_end()
        # SEND_NOW is already handled inside session.handle_macro()

    def _on_line_received(self, event: LineReceived) -> None:
        if event.session_id == self.session.session_id:
            self.output_widget.on_line_appended()

    def cleanup(self) -> None:
        self.session.event_bus.unsubscribe(LineReceived, self._on_line_received)


class SessionTabWidget(QWidget):
    """Manages session lifecycle with QStackedWidget + WorldTabBar."""

    currentChanged = Signal(int)  # 0-based slot index

    def __init__(self, tab_bar: WorldTabBar, event_bus: EventBus, parent=None) -> None:
        super().__init__(parent)
        self._tab_bar = tab_bar
        self._event_bus = event_bus
        self._stacked = QStackedWidget()
        self._slots: list[_TabPage | None] = [None] * MAX_SLOTS
        self._active_slot: int = -1
        self._unread: set[str] = set()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._stacked)

        # Wire tab bar clicks
        tab_bar.tab_clicked.connect(self._on_tab_clicked)

        # Subscribe for unread tracking
        event_bus.subscribe(LineReceived, self._on_line_received_unread)

    def add_session(
        self,
        session: Session,
        font_family: str = "",
        font_size: int = 12,
        input_font_family: str = "",
        input_font_size: int = 0,
        palette: list[tuple[int, int, int]] | None = None,
        default_fg: tuple[int, int, int] | None = None,
        default_bg: tuple[int, int, int] | None = None,
    ) -> int:
        """Add session to lowest free slot. Returns 0-based slot index (-1 if full)."""
        slot = self._tab_bar.next_free_slot()
        if slot is None:
            return -1

        page = _TabPage(
            session,
            font_family=font_family,
            font_size=font_size,
            input_font_family=input_font_family,
            input_font_size=input_font_size,
            palette=palette,
            default_fg=default_fg,
            default_bg=default_bg,
        )
        self._slots[slot] = page
        self._stacked.addWidget(page)

        world_label = session.world_name or f"{session.host}:{session.port}"
        self._tab_bar.assign_slot(slot, session.session_id, world_label)

        # Activate this tab if it's the first one
        if self._active_slot < 0:
            self._switch_to_slot(slot)
        else:
            self._tab_bar.set_active(self._active_slot)

        return slot

    def remove_session(self, session_id: str) -> None:
        """Disconnect, cleanup, and free the slot."""
        for i in range(MAX_SLOTS):
            page = self._slots[i]
            if page is not None and page.session.session_id == session_id:
                page.cleanup()
                self._stacked.removeWidget(page)
                page.deleteLater()
                self._slots[i] = None
                self._tab_bar.clear_slot(i)
                self._unread.discard(session_id)

                # If this was the active slot, switch to another
                if self._active_slot == i:
                    self._active_slot = -1
                    for j in range(MAX_SLOTS):
                        if self._slots[j] is not None:
                            self._switch_to_slot(j)
                            break
                return

    def current_session(self) -> Session | None:
        """Return the active session."""
        if 0 <= self._active_slot < MAX_SLOTS:
            page = self._slots[self._active_slot]
            if page is not None:
                return page.session
        return None

    def current_output_widget(self) -> OutputWidget | None:
        """Return the active output widget."""
        if 0 <= self._active_slot < MAX_SLOTS:
            page = self._slots[self._active_slot]
            if page is not None:
                return page.output_widget
        return None

    def cleanup_all(self) -> None:
        """Remove all sessions."""
        for i in range(MAX_SLOTS):
            page = self._slots[i]
            if page is not None:
                page.cleanup()
                self._stacked.removeWidget(page)
                page.deleteLater()
                self._slots[i] = None
                self._tab_bar.clear_slot(i)
        self._active_slot = -1
        self._unread.clear()

    def focus_input(self) -> None:
        """Focus the active session's command input."""
        if 0 <= self._active_slot < MAX_SLOTS:
            page = self._slots[self._active_slot]
            if page is not None:
                page.command_input.setFocus()

    def switch_to_tab(self, tab_number: int) -> None:
        """Switch to tab by 1-based number. 1-9 map to slots 0-8, 0 maps to slot 9."""
        if tab_number == 0:
            slot = 9
        else:
            slot = tab_number - 1
        if 0 <= slot < MAX_SLOTS and self._slots[slot] is not None:
            self._switch_to_slot(slot)

    def count(self) -> int:
        """Number of occupied slots."""
        return sum(1 for p in self._slots if p is not None)

    def session_at_slot(self, slot: int) -> Session | None:
        """Get session at a specific slot."""
        if 0 <= slot < MAX_SLOTS:
            page = self._slots[slot]
            if page is not None:
                return page.session
        return None

    def current_command_input(self) -> CommandInput | None:
        """Return the active command input."""
        if 0 <= self._active_slot < MAX_SLOTS:
            page = self._slots[self._active_slot]
            if page is not None:
                return page.command_input
        return None

    def output_widget_for_session(self, session_id: str) -> OutputWidget | None:
        """Get output widget for a session by ID."""
        for page in self._slots:
            if page is not None and page.session.session_id == session_id:
                return page.output_widget
        return None

    def command_input_for_session(self, session_id: str) -> CommandInput | None:
        """Get command input for a session by ID."""
        for page in self._slots:
            if page is not None and page.session.session_id == session_id:
                return page.command_input
        return None

    def output_widget_at_slot(self, slot: int) -> OutputWidget | None:
        """Get output widget at a specific slot."""
        if 0 <= slot < MAX_SLOTS:
            page = self._slots[slot]
            if page is not None:
                return page.output_widget
        return None

    # --- Internal ---

    def _switch_to_slot(self, slot: int) -> None:
        if self._slots[slot] is None:
            return
        self._active_slot = slot
        self._stacked.setCurrentWidget(self._slots[slot])
        self._tab_bar.set_active(slot)

        # Clear unread
        page = self._slots[slot]
        if page is not None:
            self._unread.discard(page.session.session_id)
            self._tab_bar.set_unread(slot, False)

        # Publish world activated
        session = self._slots[slot].session
        self._event_bus.publish(WorldActivated(session_id=session.session_id))
        self.currentChanged.emit(slot)

    def _on_tab_clicked(self, slot: int) -> None:
        if self._slots[slot] is not None:
            self._switch_to_slot(slot)

    def _on_line_received_unread(self, event: LineReceived) -> None:
        """Mark non-active sessions as having unread output."""
        sid = event.session_id
        active = self.current_session()
        if active and active.session_id == sid:
            return
        # Find the slot and mark unread
        slot = self._tab_bar.slot_for_session(sid)
        if slot is not None:
            self._unread.add(sid)
            self._tab_bar.set_unread(slot, True)
