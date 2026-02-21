"""MudConnection — threaded-socket TCP connection lifecycle."""

from __future__ import annotations

import asyncio
import random
import socket
import threading
from enum import Enum, auto
from typing import Callable


# Upper bound on reconnect delay to prevent astronomical waits
MAX_RECONNECT_DELAY = 300.0  # 5 minutes


class ConnectionState(Enum):
    """Connection states per DESIGN.md.

    DISCONNECTED → CONNECTING → NEGOTIATING → CONNECTED → DISCONNECTED
                                                        → RECONNECTING → CONNECTING (retry)
    """

    DISCONNECTED = auto()
    CONNECTING = auto()
    NEGOTIATING = auto()  # TCP established, telnet option exchange in progress
    CONNECTED = auto()
    RECONNECTING = auto()  # Lost connection, will retry with backoff


class MudConnection:
    """Manages TCP connection lifecycle for a MUD session.

    Uses a threaded socket for TCP I/O with main-thread callbacks via
    loop.call_soon_threadsafe(). See ADR-003 for concurrency rationale.

    Note: on_connected fires when TCP is established (state=NEGOTIATING),
    NOT when negotiation completes (state=CONNECTED). Session manages the
    NEGOTIATING→CONNECTED transition via mark_negotiation_complete().
    """

    def __init__(
        self,
        on_data: Callable[[bytes], None] | None = None,
        on_connected: Callable[[], None] | None = None,
        on_disconnected: Callable[[str], None] | None = None,
        reconnect_enabled: bool = False,
        reconnect_delay: float = 5.0,
        max_reconnect_attempts: int = 10,
        backoff_multiplier: float = 1.5,
    ) -> None:
        self.on_data = on_data
        self.on_connected = on_connected
        self.on_disconnected = on_disconnected

        self._state = ConnectionState.DISCONNECTED
        self._socket: socket.socket | None = None
        self._reader_thread: threading.Thread | None = None
        self._shutdown_event = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._host: str = ""
        self._port: int = 0

        # Generation counter — prevents stale reader-thread callbacks from
        # tearing down a new connection after rapid disconnect/reconnect.
        self._connection_generation: int = 0

        # Reconnection config
        self._reconnect_enabled = reconnect_enabled
        self._reconnect_delay = reconnect_delay
        self._max_reconnect_attempts = max_reconnect_attempts
        self._backoff_multiplier = backoff_multiplier
        self._reconnect_attempts = 0
        self._reconnect_timer: asyncio.TimerHandle | None = None

    @property
    def state(self) -> ConnectionState:
        return self._state

    @property
    def host(self) -> str:
        return self._host

    @property
    def port(self) -> int:
        return self._port

    @property
    def reconnect_attempts(self) -> int:
        return self._reconnect_attempts

    @property
    def max_reconnect_attempts(self) -> int:
        return self._max_reconnect_attempts

    async def connect(self, host: str, port: int) -> None:
        """Open TCP connection to host:port."""
        if self._state == ConnectionState.RECONNECTING:
            # Cancel pending reconnect — user wants a new connection
            self._cancel_reconnect()
            self._state = ConnectionState.DISCONNECTED
            self._reconnect_attempts = 0
        elif self._state != ConnectionState.DISCONNECTED:
            return

        self._host = host
        self._port = port
        error = await self._establish_connection()
        if error:
            self._state = ConnectionState.DISCONNECTED
            if self.on_disconnected:
                self.on_disconnected(error)

    def mark_negotiation_complete(self) -> None:
        """Transition NEGOTIATING → CONNECTED (called by Session after negotiation settles)."""
        if self._state == ConnectionState.NEGOTIATING:
            self._state = ConnectionState.CONNECTED
            self._reconnect_attempts = 0

    async def disconnect(self) -> None:
        """Initiate clean user disconnect."""
        self._cancel_reconnect()
        self._close_socket("User disconnected", allow_reconnect=False)
        # Wait for reader thread to finish (non-blocking on main thread)
        if self._reader_thread is not None:
            await asyncio.to_thread(self._reader_thread.join, 2.0)
            self._reader_thread = None

    def send(self, data: bytes) -> None:
        """Send raw bytes to the server."""
        if (
            self._state not in (ConnectionState.CONNECTED, ConnectionState.NEGOTIATING)
            or self._socket is None
        ):
            return
        try:
            self._socket.sendall(data)
        except OSError:
            pass  # Reader thread will detect the broken connection

    def send_line(self, text: str, encoding: str = "utf-8") -> None:
        """Encode text, append CRLF, and send."""
        self.send(text.encode(encoding) + b"\r\n")

    # --- Internal ---

    async def _establish_connection(self) -> str | None:
        """Attempt TCP connection. Returns None on success, error string on failure.

        Does NOT transition to DISCONNECTED on failure — caller handles that.
        """
        self._state = ConnectionState.CONNECTING
        self._shutdown_event.clear()
        self._loop = asyncio.get_running_loop()
        self._connection_generation += 1

        try:
            sock = await asyncio.to_thread(
                socket.create_connection, (self._host, self._port), timeout=15
            )
        except socket.gaierror:
            return f"DNS lookup failed for {self._host}"
        except ConnectionRefusedError:
            return f"Connection refused by {self._host}:{self._port}"
        except socket.timeout:
            return f"Connection timed out to {self._host}:{self._port}"
        except OverflowError:
            return f"Invalid port: {self._port}"
        except OSError as exc:
            return f"Connection failed: {exc}"

        # Configure socket — clear the connect timeout so recv() blocks
        sock.settimeout(None)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        self._socket = sock

        self._state = ConnectionState.NEGOTIATING
        if self.on_connected:
            self.on_connected()

        # Start reader thread — capture generation for stale callback detection
        generation = self._connection_generation
        self._reader_thread = threading.Thread(
            target=self._reader_loop,
            args=(generation,),
            daemon=True,
            name="mud-reader",
        )
        self._reader_thread.start()
        return None

    def _reader_loop(self, generation: int) -> None:
        """Blocking recv loop running in a dedicated thread."""
        assert self._socket is not None
        assert self._loop is not None
        sock = self._socket
        loop = self._loop

        while not self._shutdown_event.is_set():
            try:
                data = sock.recv(32768)
            except OSError:
                if self._shutdown_event.is_set():
                    return  # Expected — we initiated disconnect
                loop.call_soon_threadsafe(
                    self._close_socket, "Connection lost", True, generation
                )
                return

            if not data:
                loop.call_soon_threadsafe(
                    self._close_socket, "Server closed connection", True, generation
                )
                return

            loop.call_soon_threadsafe(self._dispatch_data, data, generation)

    def _dispatch_data(self, data: bytes, generation: int | None = None) -> None:
        """Called on the main thread via call_soon_threadsafe."""
        if generation is not None and generation != self._connection_generation:
            return  # Stale callback from previous connection
        if self._state not in (ConnectionState.CONNECTED, ConnectionState.NEGOTIATING):
            return
        if self.on_data:
            self.on_data(data)

    def _close_socket(
        self,
        reason: str,
        allow_reconnect: bool = True,
        generation: int | None = None,
    ) -> None:
        """Shut down socket and transition state. Idempotent."""
        if generation is not None and generation != self._connection_generation:
            return  # Stale callback from previous connection

        if self._state == ConnectionState.DISCONNECTED:
            return

        if self._state == ConnectionState.RECONNECTING:
            if not allow_reconnect:
                # User disconnecting during reconnect wait
                self._cancel_reconnect()
                self._state = ConnectionState.DISCONNECTED
                self._reconnect_attempts = 0
                if self.on_disconnected:
                    self.on_disconnected(reason)
            return

        was_active = self._state in (
            ConnectionState.CONNECTED,
            ConnectionState.NEGOTIATING,
        )

        # Signal reader thread to stop
        self._shutdown_event.set()

        # Close socket to unblock recv()
        if self._socket is not None:
            try:
                self._socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self._socket.close()
            except OSError:
                pass
            self._socket = None

        # Decide next state
        should_reconnect = (
            allow_reconnect
            and was_active
            and self._reconnect_enabled
            and self._reconnect_attempts < self._max_reconnect_attempts
        )

        if should_reconnect:
            self._state = ConnectionState.RECONNECTING
            if self.on_disconnected:
                self.on_disconnected(reason)
            self._schedule_reconnect()
        else:
            self._state = ConnectionState.DISCONNECTED
            self._reconnect_attempts = 0
            if self.on_disconnected:
                self.on_disconnected(reason)

    def _schedule_reconnect(self) -> None:
        """Schedule next reconnect attempt with exponential backoff + jitter."""
        delay = self._reconnect_delay * (
            self._backoff_multiplier ** self._reconnect_attempts
        )
        delay = min(delay, MAX_RECONNECT_DELAY)
        delay *= 0.5 + random.random()  # 50-150% jitter
        self._reconnect_attempts += 1
        if self._loop:
            self._reconnect_timer = self._loop.call_later(
                delay, self._attempt_reconnect
            )

    def _attempt_reconnect(self) -> None:
        """Kick off a reconnect attempt (called by timer)."""
        self._reconnect_timer = None
        if self._state != ConnectionState.RECONNECTING:
            return
        task = asyncio.ensure_future(self._do_reconnect())
        task.add_done_callback(self._on_reconnect_task_done)

    def _on_reconnect_task_done(self, task: asyncio.Task) -> None:
        """Handle unexpected exceptions from reconnect task."""
        exc = task.exception()
        if exc is not None:
            self._state = ConnectionState.DISCONNECTED
            self._reconnect_attempts = 0
            if self.on_disconnected:
                self.on_disconnected(f"Reconnection error: {exc}")

    async def _do_reconnect(self) -> None:
        """Execute a single reconnect attempt."""
        error = await self._establish_connection()
        if error:
            # Failed — try again or give up
            if self._reconnect_attempts < self._max_reconnect_attempts:
                self._state = ConnectionState.RECONNECTING
                self._schedule_reconnect()
            else:
                self._state = ConnectionState.DISCONNECTED
                self._reconnect_attempts = 0
                if self.on_disconnected:
                    self.on_disconnected(
                        f"Reconnection failed after {self._max_reconnect_attempts} attempts"
                    )

    def _cancel_reconnect(self) -> None:
        """Cancel any pending reconnect timer."""
        if self._reconnect_timer is not None:
            self._reconnect_timer.cancel()
            self._reconnect_timer = None
