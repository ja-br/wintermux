"""Tests for net.telnet module."""

from wintermux.net.telnet import TelnetProtocol, TelnetState
from wintermux.net.telnet_constants import (
    DO,
    DONT,
    EOR,
    GA,
    IAC,
    NOP,
    OPT_ECHO,
    OPT_NAWS,
    OPT_SGA,
    SB,
    SE,
    WILL,
    WONT,
)


class FakeHandler:
    """Minimal test handler that records calls."""

    def __init__(self, option_code: int):
        self.option_code = option_code
        self.calls: list[tuple[str, ...]] = []

    def handle_will(self, protocol):
        self.calls.append(("will",))

    def handle_do(self, protocol):
        self.calls.append(("do",))

    def handle_wont(self, protocol):
        self.calls.append(("wont",))

    def handle_dont(self, protocol):
        self.calls.append(("dont",))

    def handle_sb(self, protocol, data):
        self.calls.append(("sb", data))


class TestTelnetProtocol:
    def test_plain_data(self):
        received = []
        proto = TelnetProtocol(on_data=lambda d: received.append(d))
        proto.feed(b"Hello World")
        assert b"Hello World" in received

    def test_iac_escaping(self):
        """IAC IAC should produce a single 0xFF byte."""
        received = []
        proto = TelnetProtocol(on_data=lambda d: received.append(d))
        proto.feed(bytes([IAC, IAC]))
        assert received == [bytes([0xFF])]

    def test_will_with_handler(self):
        handler = FakeHandler(OPT_SGA)
        proto = TelnetProtocol()
        proto.register_handler(handler)
        proto.feed(bytes([IAC, WILL, OPT_SGA]))
        assert ("will",) in handler.calls

    def test_will_unknown_option_sends_dont(self):
        sent = []
        proto = TelnetProtocol(on_send=lambda d: sent.append(d))
        proto.feed(bytes([IAC, WILL, OPT_ECHO]))
        assert sent == [bytes([IAC, DONT, OPT_ECHO])]

    def test_do_with_handler(self):
        handler = FakeHandler(OPT_NAWS)
        proto = TelnetProtocol()
        proto.register_handler(handler)
        proto.feed(bytes([IAC, DO, OPT_NAWS]))
        assert ("do",) in handler.calls

    def test_do_unknown_option_sends_wont(self):
        sent = []
        proto = TelnetProtocol(on_send=lambda d: sent.append(d))
        proto.feed(bytes([IAC, DO, 99]))
        assert sent == [bytes([IAC, WONT, 99])]

    def test_wont(self):
        handler = FakeHandler(OPT_SGA)
        proto = TelnetProtocol()
        proto.register_handler(handler)
        proto.feed(bytes([IAC, WONT, OPT_SGA]))
        assert ("wont",) in handler.calls

    def test_dont(self):
        handler = FakeHandler(OPT_SGA)
        proto = TelnetProtocol()
        proto.register_handler(handler)
        proto.feed(bytes([IAC, DONT, OPT_SGA]))
        assert ("dont",) in handler.calls

    def test_subnegotiation(self):
        handler = FakeHandler(OPT_NAWS)
        proto = TelnetProtocol()
        proto.register_handler(handler)
        proto.feed(bytes([IAC, SB, OPT_NAWS, 1, 2, 3, IAC, SE]))
        assert len(handler.calls) == 1
        assert handler.calls[0] == ("sb", bytes([1, 2, 3]))

    def test_subnegotiation_iac_escaping(self):
        """IAC IAC within subneg produces a single 0xFF data byte."""
        handler = FakeHandler(OPT_NAWS)
        proto = TelnetProtocol()
        proto.register_handler(handler)
        # IAC SB NAWS <IAC IAC=escaped 0xFF> <0x00> IAC SE
        proto.feed(bytes([IAC, SB, OPT_NAWS, IAC, IAC, 0x00, IAC, SE]))
        assert len(handler.calls) == 1
        assert handler.calls[0] == ("sb", bytes([0xFF, 0x00]))

    def test_ga_triggers_prompt(self):
        prompted = []
        proto = TelnetProtocol(on_prompt=lambda: prompted.append(True))
        proto.feed(bytes([IAC, GA]))
        assert len(prompted) == 1

    def test_eor_triggers_prompt(self):
        prompted = []
        proto = TelnetProtocol(on_prompt=lambda: prompted.append(True))
        proto.feed(bytes([IAC, EOR]))
        assert len(prompted) == 1

    def test_nop_ignored(self):
        received = []
        proto = TelnetProtocol(on_data=lambda d: received.append(d))
        proto.feed(bytes([ord("A"), IAC, NOP, ord("B")]))
        assert b"A" in received
        assert b"B" in received

    def test_data_mixed_with_iac(self):
        received = []
        proto = TelnetProtocol(on_data=lambda d: received.append(d))
        proto.feed(b"Hi" + bytes([IAC, GA]) + b"There")
        assert b"Hi" in received
        assert b"There" in received

    def test_split_across_feeds(self):
        """IAC sequence split across two feed() calls."""
        handler = FakeHandler(OPT_SGA)
        proto = TelnetProtocol()
        proto.register_handler(handler)
        proto.feed(bytes([IAC]))
        assert proto.state == TelnetState.IAC
        proto.feed(bytes([WILL, OPT_SGA]))
        assert ("will",) in handler.calls

    def test_subneg_overflow_resets(self):
        """Subnegotiation buffer overflow resets to DATA state."""
        received = []
        proto = TelnetProtocol(on_data=lambda d: received.append(d))
        # Start subneg then send 65537 bytes
        proto.feed(bytes([IAC, SB, OPT_NAWS]))
        proto.feed(b"\x00" * 65537)
        assert proto.state == TelnetState.DATA

    def test_returns_to_data_on_malformed(self):
        """Malformed SB_IAC (not SE or IAC) resets to DATA."""
        proto = TelnetProtocol()
        proto.feed(bytes([IAC, SB, OPT_NAWS, IAC, 0x01]))
        assert proto.state == TelnetState.DATA

    def test_send_command(self):
        sent = []
        proto = TelnetProtocol(on_send=lambda d: sent.append(d))
        proto.send_command(WILL, OPT_NAWS)
        assert sent == [bytes([IAC, WILL, OPT_NAWS])]

    def test_send_subnegotiation(self):
        sent = []
        proto = TelnetProtocol(on_send=lambda d: sent.append(d))
        proto.send_subnegotiation(OPT_NAWS, bytes([0, 80, 0, 24]))
        expected = bytes([IAC, SB, OPT_NAWS, 0, 80, 0, 24, IAC, SE])
        assert sent == [expected]
