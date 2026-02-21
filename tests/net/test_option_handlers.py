"""Tests for telnet option handlers: TTYPE, GMCP, MCCP2."""

import zlib

from wintermux.net.option_handlers import GmcpHandler, Mccp2Handler, TtypeHandler
from wintermux.net.telnet import TelnetProtocol
from wintermux.net.telnet_constants import (
    DO,
    IAC,
    OPT_GMCP,
    OPT_MCCP2,
    OPT_TTYPE,
    SB,
    SE,
    WILL,
    WONT,
)


def _make_protocol_with_handler(handler):
    """Create a TelnetProtocol with a handler, capturing sent bytes and data output."""
    sent = []
    data_out = []
    proto = TelnetProtocol(
        on_data=lambda d: data_out.append(d),
        on_send=lambda d: sent.append(d),
    )
    proto.register_handler(handler)
    return proto, sent, data_out


class TestTtypeHandler:
    def test_do_responds_will(self):
        handler = TtypeHandler()
        proto, sent, _ = _make_protocol_with_handler(handler)
        # Simulate IAC DO TTYPE
        proto.feed(bytes([IAC, DO, OPT_TTYPE]))
        assert bytes([IAC, WILL, OPT_TTYPE]) in sent

    def test_sb_send_first_is_mudclient(self):
        handler = TtypeHandler()
        proto, sent, _ = _make_protocol_with_handler(handler)
        # SB TTYPE SEND(1) SE
        proto.feed(bytes([IAC, SB, OPT_TTYPE, 1, IAC, SE]))
        # Response: SB TTYPE IS(0) "MUDCLIENT" SE
        assert any(b"\x00MUDCLIENT" in s for s in sent)

    def test_sb_send_cycle(self):
        handler = TtypeHandler()
        proto, sent, _ = _make_protocol_with_handler(handler)
        sb_send = bytes([IAC, SB, OPT_TTYPE, 1, IAC, SE])

        # First: MUDCLIENT
        proto.feed(sb_send)
        assert any(b"\x00MUDCLIENT" in s for s in sent)

        # Second: ANSI
        sent.clear()
        proto.feed(sb_send)
        assert any(b"\x00ANSI" in s for s in sent)

        # Third: MTTS 137
        sent.clear()
        proto.feed(sb_send)
        assert any(b"\x00MTTS 137" in s for s in sent)

        # Fourth: still MTTS 137 (repeats last)
        sent.clear()
        proto.feed(sb_send)
        assert any(b"\x00MTTS 137" in s for s in sent)


class TestGmcpHandler:
    def test_will_triggers_do(self):
        handler = GmcpHandler()
        proto, sent, _ = _make_protocol_with_handler(handler)
        proto.feed(bytes([IAC, WILL, OPT_GMCP]))
        assert bytes([IAC, DO, OPT_GMCP]) in sent

    def test_sb_parses_json(self):
        received = []
        handler = GmcpHandler(on_gmcp=lambda pkg, data: received.append((pkg, data)))
        proto, _, _ = _make_protocol_with_handler(handler)
        # SB GMCP "Char.Vitals {"hp":100}" SE
        payload = b'Char.Vitals {"hp":100}'
        proto.feed(bytes([IAC, SB, OPT_GMCP]) + payload + bytes([IAC, SE]))
        assert len(received) == 1
        assert received[0][0] == "Char.Vitals"
        assert received[0][1] == {"hp": 100}

    def test_sb_bad_json_retains_previous(self):
        received = []
        handler = GmcpHandler(on_gmcp=lambda pkg, data: received.append((pkg, data)))
        proto, _, _ = _make_protocol_with_handler(handler)
        # Good message first
        good = b'Char.Vitals {"hp":100}'
        proto.feed(bytes([IAC, SB, OPT_GMCP]) + good + bytes([IAC, SE]))
        assert len(received) == 1
        # Bad JSON — callback should NOT fire (previous value retained)
        bad = b"Char.Vitals {bad json"
        proto.feed(bytes([IAC, SB, OPT_GMCP]) + bad + bytes([IAC, SE]))
        assert len(received) == 1  # Still 1, bad JSON was dropped

    def test_sb_package_only_no_space(self):
        received = []
        handler = GmcpHandler(on_gmcp=lambda pkg, data: received.append((pkg, data)))
        proto, _, _ = _make_protocol_with_handler(handler)
        payload = b"Core.Ping"
        proto.feed(bytes([IAC, SB, OPT_GMCP]) + payload + bytes([IAC, SE]))
        assert received[0] == ("Core.Ping", None)

    def test_send_gmcp(self):
        handler = GmcpHandler()
        proto, sent, _ = _make_protocol_with_handler(handler)
        handler.send_gmcp(proto, "Core.Hello", {"client": "wintermux"})
        assert len(sent) == 1
        # Should contain SB GMCP ... SE
        raw = sent[0]
        assert raw[:3] == bytes([IAC, SB, OPT_GMCP])
        assert raw[-2:] == bytes([IAC, SE])
        text = raw[3:-2].decode("utf-8")
        assert text.startswith("Core.Hello ")
        assert '"client"' in text

    def test_send_gmcp_no_data(self):
        handler = GmcpHandler()
        proto, sent, _ = _make_protocol_with_handler(handler)
        handler.send_gmcp(proto, "Core.Ping")
        raw = sent[0]
        text = raw[3:-2].decode("utf-8")
        assert text == "Core.Ping"


class TestMccp2Handler:
    def test_will_triggers_do(self):
        handler = Mccp2Handler()
        proto, sent, _ = _make_protocol_with_handler(handler)
        proto.feed(bytes([IAC, WILL, OPT_MCCP2]))
        assert bytes([IAC, DO, OPT_MCCP2]) in sent

    def test_sb_activates_compression(self):
        handler = Mccp2Handler()
        proto, _, _ = _make_protocol_with_handler(handler)
        proto.feed(bytes([IAC, SB, OPT_MCCP2, IAC, SE]))
        assert proto._decompressor is not None

    def test_wont_deactivates(self):
        handler = Mccp2Handler()
        proto, _, _ = _make_protocol_with_handler(handler)
        # Activate first
        proto.feed(bytes([IAC, SB, OPT_MCCP2, IAC, SE]))
        assert proto._decompressor is not None
        # WONT deactivates
        proto.feed(bytes([IAC, WONT, OPT_MCCP2]))
        assert proto._decompressor is None

    def test_mid_stream_activation(self):
        """Compressed data immediately after SE in the same feed() call."""
        handler = Mccp2Handler()
        proto, _, data_out = _make_protocol_with_handler(handler)

        # Prepare compressed data
        plain = b"Hello compressed world\n"
        compressor = zlib.compressobj()
        compressed = compressor.compress(plain) + compressor.flush()

        # Build packet: IAC SB MCCP2 IAC SE + compressed_data
        packet = bytes([IAC, SB, OPT_MCCP2, IAC, SE]) + compressed
        proto.feed(packet)

        # The decompressed data should arrive
        result = b"".join(data_out)
        assert result == plain

    def test_cross_call_activation(self):
        """Activation SB at end of one feed(), compressed data in next feed()."""
        handler = Mccp2Handler()
        proto, _, data_out = _make_protocol_with_handler(handler)

        # First feed: activate MCCP
        proto.feed(bytes([IAC, SB, OPT_MCCP2, IAC, SE]))

        # Second feed: compressed data
        plain = b"Hello from next call\n"
        compressor = zlib.compressobj()
        compressed = compressor.compress(plain) + compressor.flush()
        proto.feed(compressed)

        result = b"".join(data_out)
        assert result == plain

    def test_decompression_error_disables_gracefully(self):
        """Corrupt zlib data disables decompressor without crash."""
        handler = Mccp2Handler()
        proto, _, data_out = _make_protocol_with_handler(handler)

        # Activate MCCP
        proto.feed(bytes([IAC, SB, OPT_MCCP2, IAC, SE]))
        assert proto._decompressor is not None

        # Feed garbage — should disable decompressor
        proto.feed(b"\x00\x01\x02\x03\x04")
        assert proto._decompressor is None

    def test_uncompressed_before_activation(self):
        """Data before MCCP SB in the same packet is not decompressed."""
        handler = Mccp2Handler()
        proto, _, data_out = _make_protocol_with_handler(handler)

        plain_before = b"Before compression"
        plain_after = b"After compression\n"
        compressor = zlib.compressobj()
        compressed_after = compressor.compress(plain_after) + compressor.flush()

        packet = plain_before + bytes([IAC, SB, OPT_MCCP2, IAC, SE]) + compressed_after
        proto.feed(packet)

        result = b"".join(data_out)
        assert result == plain_before + plain_after


class TestTelnetProtocolReset:
    def test_reset_clears_state(self):
        proto = TelnetProtocol()
        from wintermux.net.telnet import TelnetState
        proto._state = TelnetState.SB_DATA
        proto._data_buffer.extend(b"leftover")
        proto._decompressor = lambda x: x
        proto._mccp_just_activated = True

        proto.reset()

        from wintermux.net.telnet import TelnetState
        assert proto._state == TelnetState.DATA
        assert len(proto._data_buffer) == 0
        assert proto._decompressor is None
        assert proto._mccp_just_activated is False

    def test_reset_preserves_handlers(self):
        handler = TtypeHandler()
        proto = TelnetProtocol()
        proto.register_handler(handler)
        proto.reset()
        assert OPT_TTYPE in proto._handlers
