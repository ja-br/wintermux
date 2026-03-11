"""StatusBar — 7-segment status bar per ui-design.md Component 4."""

from __future__ import annotations

import time
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtGui import QFontMetrics, QPalette
from PySide6.QtWidgets import QLabel, QStatusBar

from wintermux.core.event_bus import EventBus
from wintermux.ui import theme
from wintermux.core.events import (
    Connected,
    Connecting,
    Disconnected,
    FreezeStateChanged,
    LineReceived,
    LoggingStateChanged,
    Reconnecting,
    WorldActivated,
)


@dataclass
class _SessionData:
    """Per-session state tracked by the status bar."""

    connect_time: float | None = None
    line_count: int = 0
    world_name: str = ""
    log_active: bool = False
    frozen: bool = False
    connection_state: str = "Disconnected"


class StatusBar(QStatusBar):
    """7-segment status bar: State | FRZ | World | Duration | Lines | LOG."""

    def __init__(self, event_bus: EventBus, parent=None) -> None:
        super().__init__(parent)
        self._event_bus = event_bus
        self._active_session_id: str = ""

        # Per-session tracking
        self._sessions: dict[str, _SessionData] = {}

        # Segments
        self._state_label = QLabel("Disconnected")
        self._state_label.setMinimumWidth(100)
        self.addWidget(self._state_label, 1)

        self._add_pipe()
        self._frz_label = QLabel("")
        self._frz_label.setMinimumWidth(30)
        self.addPermanentWidget(self._frz_label)

        self._add_pipe()
        self._world_label = QLabel("")
        self._world_label.setMinimumWidth(80)
        self.addPermanentWidget(self._world_label)

        self._add_pipe()
        self._duration_label = QLabel("")
        self._duration_label.setMinimumWidth(100)
        self.addPermanentWidget(self._duration_label)

        self._add_pipe()
        self._lines_label = QLabel("0")
        self._lines_label.setMinimumWidth(50)
        self.addPermanentWidget(self._lines_label)

        self._add_pipe()
        self._log_label = QLabel("")
        self._log_label.setMinimumWidth(30)
        self.addPermanentWidget(self._log_label)

        # Ellipsis animation timer (500ms cycle)
        self._ellipsis_count = 0
        self._ellipsis_timer = QTimer(self)
        self._ellipsis_timer.timeout.connect(self._tick_ellipsis)

        # Duration timer (updates every second)
        self._duration_timer = QTimer(self)
        self._duration_timer.timeout.connect(self._update_duration)
        self._duration_timer.start(1000)

        # FRZ double-click via event filter (not monkey-patching)
        self._frz_label.installEventFilter(self)

        # Compact height — derived from font metrics
        self.setContentsMargins(4, 0, 4, 0)
        fm = QFontMetrics(self._state_label.font())
        self.setFixedHeight(fm.height() + 4)
        self.setSizeGripEnabled(False)

        # Force background on macOS (native rendering ignores QSS)
        self.setAutoFillBackground(True)
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Window, theme.STATUSBAR_BG.qcolor)
        self.setPalette(pal)

        # Subscribe to events
        event_bus.subscribe(Connecting, self._on_connecting)
        event_bus.subscribe(Connected, self._on_connected)
        event_bus.subscribe(Disconnected, self._on_disconnected)
        event_bus.subscribe(Reconnecting, self._on_reconnecting)
        event_bus.subscribe(LineReceived, self._on_line_received)
        event_bus.subscribe(WorldActivated, self._on_world_activated)
        event_bus.subscribe(LoggingStateChanged, self._on_logging_changed)
        event_bus.subscribe(FreezeStateChanged, self._on_freeze_changed)

    # Callback for MainWindow to wire FRZ double-click
    _freeze_callback = None

    def set_freeze_callback(self, callback) -> None:
        self._freeze_callback = callback

    def eventFilter(self, obj, event) -> bool:
        if obj is self._frz_label and event.type() == QEvent.Type.MouseButtonDblClick:
            if self._freeze_callback:
                self._freeze_callback()
            return True
        return super().eventFilter(obj, event)

    def _add_pipe(self) -> None:
        pipe = QLabel("|")
        pipe.setStyleSheet(theme.PIPE_CSS)
        self.addPermanentWidget(pipe)

    # --- Helpers ---

    def _get_session(self, session_id: str) -> _SessionData:
        return self._sessions.setdefault(session_id, _SessionData())

    def _start_ellipsis(self, base_text: str) -> None:
        """Start the animated ellipsis for a connecting/reconnecting state."""
        self._ellipsis_base = base_text
        self._ellipsis_count = 0
        self._state_label.setText(base_text)
        self._ellipsis_timer.start(500)

    def _stop_ellipsis(self) -> None:
        """Stop the animated ellipsis."""
        self._ellipsis_timer.stop()

    def _tick_ellipsis(self) -> None:
        """Advance the ellipsis: 0 dots → 1 → 2 → 3 → 0 ..."""
        self._ellipsis_count = (self._ellipsis_count + 1) % 4
        self._state_label.setText(
            self._ellipsis_base + "." * self._ellipsis_count
        )

    # --- Event handlers ---

    def _on_connecting(self, event: Connecting) -> None:
        sd = self._get_session(event.session_id)
        sd.connection_state = "Connecting"
        if event.session_id == self._active_session_id:
            self._start_ellipsis("Connecting")

    def _on_connected(self, event: Connected) -> None:
        sd = self._get_session(event.session_id)
        sd.connect_time = time.time()
        sd.connection_state = "Ready"
        if event.session_id == self._active_session_id:
            self._stop_ellipsis()
            self._state_label.setText("Ready")

    def _on_disconnected(self, event: Disconnected) -> None:
        sd = self._get_session(event.session_id)
        sd.connect_time = None
        sd.connection_state = "Disconnected"
        if event.session_id == self._active_session_id:
            self._stop_ellipsis()
            self._state_label.setText("Disconnected")
            self._duration_label.setText("")

    def _on_reconnecting(self, event: Reconnecting) -> None:
        sd = self._get_session(event.session_id)
        sd.connection_state = "Reconnecting"
        if event.session_id == self._active_session_id:
            self._start_ellipsis("Reconnecting")

    def _on_line_received(self, event: LineReceived) -> None:
        sd = self._get_session(event.session_id)
        sd.line_count += 1
        if event.session_id == self._active_session_id:
            self._lines_label.setText(str(sd.line_count))

    def _on_world_activated(self, event: WorldActivated) -> None:
        self._active_session_id = event.session_id
        self._refresh_display()

    def _on_logging_changed(self, event: LoggingStateChanged) -> None:
        self._get_session(event.session_id).log_active = event.active
        if event.session_id == self._active_session_id:
            self._log_label.setText("LOG" if event.active else "")

    def _on_freeze_changed(self, event: FreezeStateChanged) -> None:
        self._get_session(event.session_id).frozen = event.frozen
        if event.session_id == self._active_session_id:
            self._frz_label.setText("FRZ" if event.frozen else "")

    # --- Display ---

    def _refresh_display(self) -> None:
        """Swap all displayed values to the active session."""
        sd = self._get_session(self._active_session_id)
        if sd.connection_state in ("Connecting", "Reconnecting"):
            self._start_ellipsis(sd.connection_state)
        else:
            self._stop_ellipsis()
            self._state_label.setText(sd.connection_state)
        self._world_label.setText(sd.world_name)
        self._lines_label.setText(str(sd.line_count))
        self._log_label.setText("LOG" if sd.log_active else "")
        self._frz_label.setText("FRZ" if sd.frozen else "")
        self._update_duration()

    def _update_duration(self) -> None:
        sd = self._sessions.get(self._active_session_id)
        if sd is None or sd.connect_time is None:
            self._duration_label.setText("")
            return
        elapsed = int(time.time() - sd.connect_time)
        days = elapsed // 86400
        hours = (elapsed % 86400) // 3600
        minutes = (elapsed % 3600) // 60
        seconds = elapsed % 60
        if days > 0:
            self._duration_label.setText(f"{days}d {hours:02d}h {minutes:02d}m {seconds:02d}s")
        else:
            self._duration_label.setText(f"{hours:02d}h {minutes:02d}m {seconds:02d}s")

    def set_world_name(self, session_id: str, name: str) -> None:
        """Set the world name for a session."""
        self._get_session(session_id).world_name = name
        if session_id == self._active_session_id:
            self._world_label.setText(name)

    def remove_session(self, session_id: str) -> None:
        """Clean up tracking data for a removed session."""
        self._sessions.pop(session_id, None)
        if session_id == self._active_session_id:
            self._active_session_id = ""
            self._state_label.setText("Ready")
            self._world_label.setText("")
            self._duration_label.setText("")
            self._lines_label.setText("0")
            self._log_label.setText("")
            self._frz_label.setText("")
