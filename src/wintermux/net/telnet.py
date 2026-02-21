"""TelnetProtocol — state machine for telnet byte processing (ADR-004)."""

from __future__ import annotations

from enum import Enum, auto
from typing import TYPE_CHECKING, Callable

from wintermux.net.telnet_constants import (
    DO,
    DONT,
    EOR,
    GA,
    IAC,
    NOP,
    SB,
    SE,
    WILL,
    WONT,
)

if TYPE_CHECKING:
    from wintermux.net.option_handlers import OptionHandler

# Maximum subnegotiation buffer size (64KB)
MAX_SB_SIZE = 65536


class TelnetState(Enum):
    DATA = auto()
    IAC = auto()
    WILL = auto()
    WONT = auto()
    DO = auto()
    DONT = auto()
    SB = auto()
    SB_DATA = auto()
    SB_IAC = auto()


class TelnetProtocol:
    """Telnet protocol state machine.

    Processes raw TCP bytes, strips IAC sequences, dispatches to
    option handlers, and emits clean data via callbacks.
    """

    def __init__(
        self,
        on_data: Callable[[bytes], None] | None = None,
        on_prompt: Callable[[], None] | None = None,
        on_send: Callable[[bytes], None] | None = None,
    ) -> None:
        self.on_data = on_data
        self.on_prompt = on_prompt
        self.on_send = on_send

        self._state = TelnetState.DATA
        self._data_buffer = bytearray()
        self._sb_option: int = 0
        self._sb_buffer = bytearray()

        # Registered option handlers keyed by option code
        self._handlers: dict[int, OptionHandler] = {}

        # MCCP compression state
        self._decompressor: Callable[[bytes], bytes] | None = None
        self._mccp_just_activated: bool = False

    @property
    def state(self) -> TelnetState:
        return self._state

    def register_handler(self, handler: OptionHandler) -> None:
        """Register an option handler by its option_code attribute."""
        self._handlers[handler.option_code] = handler

    def activate_compression(self, decompressor: Callable[[bytes], bytes]) -> None:
        """Activate stream decompression (called by MCCP handler during SB)."""
        self._decompressor = decompressor
        self._mccp_just_activated = True

    def deactivate_compression(self) -> None:
        """Deactivate stream decompression."""
        self._decompressor = None
        self._mccp_just_activated = False

    def feed(self, data: bytes) -> None:
        """Process incoming TCP bytes through the telnet state machine."""
        # Decompress if MCCP was already active before this call
        if self._decompressor is not None and not self._mccp_just_activated:
            try:
                data = self._decompressor(data)
            except Exception:
                self._decompressor = None
                return  # Don't feed compressed garbage into state machine

        i = 0
        while i < len(data):
            self._process_byte(data[i])
            i += 1
            # MCCP was just activated during _handle_sb — remaining bytes are compressed
            if self._mccp_just_activated:
                self._mccp_just_activated = False
                remaining = data[i:]
                if remaining and self._decompressor:
                    try:
                        data = self._decompressor(remaining)
                        i = 0
                    except Exception:
                        self._decompressor = None
                        return  # Don't feed remaining compressed garbage
        self._flush_data()

    def reset(self) -> None:
        """Reset state machine to initial state (for reconnection).

        Preserves registered handlers and callbacks.
        """
        self._state = TelnetState.DATA
        self._data_buffer.clear()
        self._sb_option = 0
        self._sb_buffer.clear()
        self._decompressor = None
        self._mccp_just_activated = False

    def _process_byte(self, byte: int) -> None:
        state = self._state

        if state == TelnetState.DATA:
            if byte == IAC:
                self._flush_data()
                self._state = TelnetState.IAC
            else:
                self._data_buffer.append(byte)

        elif state == TelnetState.IAC:
            if byte == IAC:
                # Escaped 0xFF -> literal 0xFF in data
                self._data_buffer.append(IAC)
                self._state = TelnetState.DATA
            elif byte == WILL:
                self._state = TelnetState.WILL
            elif byte == WONT:
                self._state = TelnetState.WONT
            elif byte == DO:
                self._state = TelnetState.DO
            elif byte == DONT:
                self._state = TelnetState.DONT
            elif byte == SB:
                self._state = TelnetState.SB
            elif byte == GA:
                self._state = TelnetState.DATA
                if self.on_prompt:
                    self.on_prompt()
            elif byte == EOR:
                self._state = TelnetState.DATA
                if self.on_prompt:
                    self.on_prompt()
            elif byte == NOP:
                self._state = TelnetState.DATA
            else:
                # Unknown command, ignore and return to DATA
                self._state = TelnetState.DATA

        elif state == TelnetState.WILL:
            self._handle_will(byte)
            self._state = TelnetState.DATA

        elif state == TelnetState.WONT:
            self._handle_wont(byte)
            self._state = TelnetState.DATA

        elif state == TelnetState.DO:
            self._handle_do(byte)
            self._state = TelnetState.DATA

        elif state == TelnetState.DONT:
            self._handle_dont(byte)
            self._state = TelnetState.DATA

        elif state == TelnetState.SB:
            # First byte after SB is the option code
            self._sb_option = byte
            self._sb_buffer.clear()
            self._state = TelnetState.SB_DATA

        elif state == TelnetState.SB_DATA:
            if byte == IAC:
                self._state = TelnetState.SB_IAC
            else:
                if len(self._sb_buffer) < MAX_SB_SIZE:
                    self._sb_buffer.append(byte)
                else:
                    # Overflow: reset to DATA (defensive parsing P5)
                    self._sb_buffer.clear()
                    self._state = TelnetState.DATA

        elif state == TelnetState.SB_IAC:
            if byte == SE:
                # End of subnegotiation
                self._handle_sb(self._sb_option, bytes(self._sb_buffer))
                self._sb_buffer.clear()
                self._state = TelnetState.DATA
            elif byte == IAC:
                # Escaped 0xFF within subnegotiation
                if len(self._sb_buffer) < MAX_SB_SIZE:
                    self._sb_buffer.append(IAC)
                self._state = TelnetState.SB_DATA
            else:
                # Malformed: expected SE after IAC in SB, reset
                self._sb_buffer.clear()
                self._state = TelnetState.DATA

    def _flush_data(self) -> None:
        if self._data_buffer and self.on_data:
            self.on_data(bytes(self._data_buffer))
            self._data_buffer.clear()

    def _handle_will(self, option: int) -> None:
        handler = self._handlers.get(option)
        if handler:
            handler.handle_will(self)
        else:
            # Refuse unknown options
            self.send_command(DONT, option)

    def _handle_wont(self, option: int) -> None:
        handler = self._handlers.get(option)
        if handler:
            handler.handle_wont(self)

    def _handle_do(self, option: int) -> None:
        handler = self._handlers.get(option)
        if handler:
            handler.handle_do(self)
        else:
            # Refuse unknown options
            self.send_command(WONT, option)

    def _handle_dont(self, option: int) -> None:
        handler = self._handlers.get(option)
        if handler:
            handler.handle_dont(self)

    def _handle_sb(self, option: int, data: bytes) -> None:
        handler = self._handlers.get(option)
        if handler:
            handler.handle_sb(self, data)

    def send_command(self, command: int, option: int) -> None:
        """Send a telnet command (IAC <cmd> <opt>) to the remote end."""
        data = bytes([IAC, command, option])
        if self.on_send:
            self.on_send(data)

    def send_subnegotiation(self, option: int, payload: bytes) -> None:
        """Send IAC SB <opt> <payload> IAC SE."""
        data = bytes([IAC, SB, option]) + payload + bytes([IAC, SE])
        if self.on_send:
            self.on_send(data)
