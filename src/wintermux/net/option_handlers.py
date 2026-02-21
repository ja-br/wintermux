"""Telnet option handler protocol and M1 implementations."""

from __future__ import annotations

import json
import struct
import zlib
from typing import TYPE_CHECKING, Any, Callable, Protocol

if TYPE_CHECKING:
    from wintermux.net.telnet import TelnetProtocol

from wintermux.net.telnet_constants import DO, OPT_GMCP, OPT_MCCP2, OPT_NAWS, OPT_TTYPE, WILL


class OptionHandler(Protocol):
    """Protocol for telnet option negotiation handlers."""

    option_code: int

    def handle_will(self, protocol: TelnetProtocol) -> None: ...
    def handle_do(self, protocol: TelnetProtocol) -> None: ...
    def handle_wont(self, protocol: TelnetProtocol) -> None: ...
    def handle_dont(self, protocol: TelnetProtocol) -> None: ...
    def handle_sb(self, protocol: TelnetProtocol, data: bytes) -> None: ...


_TTYPE_IS = 0
_TTYPE_SEND = 1


class TtypeHandler:
    """Terminal Type (RFC 1091).

    Cycles through terminal type names on each SB SEND request:
    MUDCLIENT → ANSI → MTTS 137 (repeats last).
    """

    option_code: int = OPT_TTYPE

    def __init__(self) -> None:
        self._cycle = ["MUDCLIENT", "ANSI", "MTTS 137"]
        self._index = 0

    def handle_will(self, protocol: TelnetProtocol) -> None:
        pass

    def handle_do(self, protocol: TelnetProtocol) -> None:
        protocol.send_command(WILL, OPT_TTYPE)

    def handle_wont(self, protocol: TelnetProtocol) -> None:
        pass

    def handle_dont(self, protocol: TelnetProtocol) -> None:
        pass

    def handle_sb(self, protocol: TelnetProtocol, data: bytes) -> None:
        if data and data[0] == _TTYPE_SEND:
            name = self._cycle[self._index]
            payload = bytes([_TTYPE_IS]) + name.encode("ascii")
            protocol.send_subnegotiation(OPT_TTYPE, payload)
            if self._index < len(self._cycle) - 1:
                self._index += 1

    def reset(self) -> None:
        """Reset cycle index for reconnection."""
        self._index = 0


class GmcpHandler:
    """Generic MUD Communication Protocol (GMCP).

    Receives and sends structured data between client and server.
    """

    option_code: int = OPT_GMCP

    def __init__(self, on_gmcp: Callable[[str, Any], None] | None = None) -> None:
        self._on_gmcp = on_gmcp

    def handle_will(self, protocol: TelnetProtocol) -> None:
        protocol.send_command(DO, OPT_GMCP)

    def handle_do(self, protocol: TelnetProtocol) -> None:
        pass

    def handle_wont(self, protocol: TelnetProtocol) -> None:
        pass

    def handle_dont(self, protocol: TelnetProtocol) -> None:
        pass

    def handle_sb(self, protocol: TelnetProtocol, data: bytes) -> None:
        text = data.decode("utf-8", errors="replace")
        space = text.find(" ")
        if space == -1:
            package = text
            payload = None
        else:
            package = text[:space]
            try:
                payload = json.loads(text[space + 1:])
            except (json.JSONDecodeError, ValueError):
                # Per spec: retain previous value on parse failure
                return
        if self._on_gmcp:
            self._on_gmcp(package, payload)

    def send_gmcp(self, protocol: TelnetProtocol, package: str, data: Any = None) -> None:
        """Send a GMCP message to the server."""
        if data is not None:
            text = f"{package} {json.dumps(data)}"
        else:
            text = package
        protocol.send_subnegotiation(OPT_GMCP, text.encode("utf-8"))


class NawsHandler:
    """Negotiate About Window Size (RFC 1073).

    Sends terminal dimensions to the server when requested.
    """

    option_code: int = OPT_NAWS

    def __init__(self) -> None:
        self.width: int = 80
        self.height: int = 24

    def handle_will(self, protocol: TelnetProtocol) -> None:
        pass

    def handle_do(self, protocol: TelnetProtocol) -> None:
        # Server asked us to send NAWS — respond with WILL and current size
        protocol.send_command(WILL, OPT_NAWS)
        self._send_size(protocol)

    def handle_wont(self, protocol: TelnetProtocol) -> None:
        pass

    def handle_dont(self, protocol: TelnetProtocol) -> None:
        pass

    def handle_sb(self, protocol: TelnetProtocol, data: bytes) -> None:
        pass

    def update_size(self, width: int, height: int, protocol: TelnetProtocol) -> None:
        """Update stored dimensions and send to server if connected."""
        self.width = width
        self.height = height
        self._send_size(protocol)

    def _send_size(self, protocol: TelnetProtocol) -> None:
        payload = struct.pack("!HH", self.width, self.height)
        # Escape any 0xFF bytes in the payload (telnet IAC doubling)
        escaped = payload.replace(b"\xff", b"\xff\xff")
        protocol.send_subnegotiation(OPT_NAWS, escaped)


class Mccp2Handler:
    """MUD Client Compression Protocol v2 (MCCP2).

    Activates zlib decompression on the incoming stream when the server
    signals compression start via IAC SB MCCP2 IAC SE.
    """

    option_code: int = OPT_MCCP2

    def handle_will(self, protocol: TelnetProtocol) -> None:
        protocol.send_command(DO, OPT_MCCP2)

    def handle_do(self, protocol: TelnetProtocol) -> None:
        pass

    def handle_wont(self, protocol: TelnetProtocol) -> None:
        protocol.deactivate_compression()

    def handle_dont(self, protocol: TelnetProtocol) -> None:
        protocol.deactivate_compression()

    def handle_sb(self, protocol: TelnetProtocol, data: bytes) -> None:
        # Deactivate any existing compression before reactivation
        protocol.deactivate_compression()
        decompressor = zlib.decompressobj()
        protocol.activate_compression(decompressor.decompress)
