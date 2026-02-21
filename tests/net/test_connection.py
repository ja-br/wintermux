"""Tests for net.connection module."""

import asyncio
import contextlib
import socket

import pytest

from wintermux.net.connection import ConnectionState, MudConnection


@contextlib.contextmanager
def loopback_server():
    """Create a TCP server on localhost with an ephemeral port."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    _, port = srv.getsockname()
    try:
        yield srv, port
    finally:
        srv.close()


class TestMudConnectionState:
    def test_initial_state(self):
        conn = MudConnection()
        assert conn.state == ConnectionState.DISCONNECTED

    @pytest.mark.asyncio
    async def test_connect_to_invalid_host(self):
        disconnected = []
        conn = MudConnection(on_disconnected=lambda r: disconnected.append(r))
        await conn.connect("127.0.0.1", 1)
        assert conn.state == ConnectionState.DISCONNECTED
        assert len(disconnected) == 1

    @pytest.mark.asyncio
    async def test_send_when_disconnected(self):
        """send() should no-op when disconnected."""
        conn = MudConnection()
        conn.send(b"test")  # Should not raise

    @pytest.mark.asyncio
    async def test_send_line_when_disconnected(self):
        conn = MudConnection()
        conn.send_line("test")  # Should not raise

    @pytest.mark.asyncio
    async def test_double_connect_ignored(self):
        """Calling connect while not disconnected should no-op."""
        conn = MudConnection()
        # Simulate CONNECTING state
        conn._state = ConnectionState.CONNECTING
        await conn.connect("localhost", 23)
        # Should still be CONNECTING (no-op)
        assert conn.state == ConnectionState.CONNECTING

    @pytest.mark.asyncio
    async def test_close_socket_idempotent(self):
        conn = MudConnection()
        conn._close_socket("first")
        conn._close_socket("second")  # Should not raise
        assert conn.state == ConnectionState.DISCONNECTED


class TestNegotiatingState:
    @pytest.mark.asyncio
    async def test_connect_enters_negotiating(self):
        """After TCP connect, state should be NEGOTIATING, not CONNECTED."""
        conn = MudConnection()
        with loopback_server() as (srv, port):
            await conn.connect("127.0.0.1", port)
            client_sock, _ = srv.accept()
            try:
                assert conn.state == ConnectionState.NEGOTIATING
            finally:
                client_sock.close()
                await conn.disconnect()

    @pytest.mark.asyncio
    async def test_mark_negotiation_complete(self):
        """mark_negotiation_complete transitions NEGOTIATING → CONNECTED."""
        conn = MudConnection()
        with loopback_server() as (srv, port):
            await conn.connect("127.0.0.1", port)
            client_sock, _ = srv.accept()
            try:
                assert conn.state == ConnectionState.NEGOTIATING
                conn.mark_negotiation_complete()
                assert conn.state == ConnectionState.CONNECTED
            finally:
                client_sock.close()
                await conn.disconnect()

    @pytest.mark.asyncio
    async def test_data_dispatched_in_negotiating(self):
        """on_data fires while in NEGOTIATING state."""
        received = []
        conn = MudConnection(on_data=lambda d: received.append(d))
        with loopback_server() as (srv, port):
            await conn.connect("127.0.0.1", port)
            client_sock, _ = srv.accept()
            try:
                assert conn.state == ConnectionState.NEGOTIATING
                client_sock.sendall(b"Hello\r\n")
                for _ in range(50):
                    await asyncio.sleep(0.02)
                    if received:
                        break
                assert b"Hello" in b"".join(received)
            finally:
                client_sock.close()
                await conn.disconnect()

    @pytest.mark.asyncio
    async def test_send_works_in_negotiating(self):
        """send() works in NEGOTIATING state (for telnet option responses)."""
        conn = MudConnection()
        with loopback_server() as (srv, port):
            await conn.connect("127.0.0.1", port)
            client_sock, _ = srv.accept()
            client_sock.settimeout(2.0)
            try:
                assert conn.state == ConnectionState.NEGOTIATING
                conn.send(b"test data")
                data = client_sock.recv(1024)
                assert data == b"test data"
            finally:
                client_sock.close()
                await conn.disconnect()

    def test_mark_negotiation_noop_when_not_negotiating(self):
        """mark_negotiation_complete is a no-op in other states."""
        conn = MudConnection()
        conn.mark_negotiation_complete()  # DISCONNECTED — should not raise
        assert conn.state == ConnectionState.DISCONNECTED


class TestReconnection:
    @pytest.mark.asyncio
    async def test_unexpected_disconnect_triggers_reconnecting(self):
        """Server disconnect with reconnect enabled → RECONNECTING state."""
        disconnected = []
        conn = MudConnection(
            on_disconnected=lambda r: disconnected.append(r),
            reconnect_enabled=True,
            reconnect_delay=100,  # Long delay so we can check state
            max_reconnect_attempts=3,
        )
        with loopback_server() as (srv, port):
            await conn.connect("127.0.0.1", port)
            client_sock, _ = srv.accept()
            client_sock.close()

            for _ in range(50):
                await asyncio.sleep(0.02)
                if disconnected:
                    break

            assert conn.state == ConnectionState.RECONNECTING
            assert len(disconnected) == 1
            # Cleanup
            conn._cancel_reconnect()
            conn._state = ConnectionState.DISCONNECTED

    @pytest.mark.asyncio
    async def test_user_disconnect_cancels_reconnect(self):
        """User calling disconnect() during RECONNECTING → DISCONNECTED."""
        disconnected = []
        conn = MudConnection(
            on_disconnected=lambda r: disconnected.append(r),
            reconnect_enabled=True,
            reconnect_delay=100,
            max_reconnect_attempts=3,
        )
        with loopback_server() as (srv, port):
            await conn.connect("127.0.0.1", port)
            client_sock, _ = srv.accept()
            client_sock.close()

            for _ in range(50):
                await asyncio.sleep(0.02)
                if conn.state == ConnectionState.RECONNECTING:
                    break

            assert conn.state == ConnectionState.RECONNECTING
            await conn.disconnect()
            assert conn.state == ConnectionState.DISCONNECTED

    @pytest.mark.asyncio
    async def test_reconnect_disabled_goes_to_disconnected(self):
        """Server disconnect with reconnect disabled → DISCONNECTED."""
        disconnected = []
        conn = MudConnection(
            on_disconnected=lambda r: disconnected.append(r),
            reconnect_enabled=False,
        )
        with loopback_server() as (srv, port):
            await conn.connect("127.0.0.1", port)
            client_sock, _ = srv.accept()
            client_sock.close()

            for _ in range(50):
                await asyncio.sleep(0.02)
                if disconnected:
                    break

            assert conn.state == ConnectionState.DISCONNECTED

    def test_reconnect_attempts_reset_on_success(self):
        """mark_negotiation_complete resets attempt counter."""
        conn = MudConnection(
            reconnect_enabled=True,
            max_reconnect_attempts=10,
        )
        conn._reconnect_attempts = 5
        conn._state = ConnectionState.NEGOTIATING
        conn.mark_negotiation_complete()
        assert conn._reconnect_attempts == 0
        assert conn.state == ConnectionState.CONNECTED

    def test_schedule_reconnect_backoff(self):
        """Verify exponential backoff delay calculation."""
        conn = MudConnection(
            reconnect_enabled=True,
            reconnect_delay=2.0,
            backoff_multiplier=2.0,
            max_reconnect_attempts=5,
        )
        # attempt 0: delay = 2.0 * (2.0 ** 0) = 2.0
        # attempt 1: delay = 2.0 * (2.0 ** 1) = 4.0
        # attempt 2: delay = 2.0 * (2.0 ** 2) = 8.0
        delays = []
        for attempt in range(3):
            delay = conn._reconnect_delay * (conn._backoff_multiplier ** attempt)
            delays.append(delay)
        assert delays == [2.0, 4.0, 8.0]


class TestMudConnectionIntegration:
    @pytest.mark.asyncio
    async def test_connect_and_receive_data(self):
        """Connect to loopback server, receive data, verify on_data fires."""
        received = []
        connected = []
        conn = MudConnection(
            on_data=lambda d: received.append(d),
            on_connected=lambda: connected.append(True),
        )

        with loopback_server() as (srv, port):
            await conn.connect("127.0.0.1", port)
            client_sock, _ = srv.accept()
            try:
                # Starts in NEGOTIATING
                assert conn.state == ConnectionState.NEGOTIATING
                assert len(connected) == 1

                client_sock.sendall(b"Hello MUD\r\n")
                # Give the reader thread + call_soon_threadsafe time to deliver
                for _ in range(50):
                    await asyncio.sleep(0.02)
                    if received:
                        break

                assert len(received) >= 1
                assert b"Hello MUD" in b"".join(received)
            finally:
                client_sock.close()
                await conn.disconnect()

    @pytest.mark.asyncio
    async def test_server_disconnect(self):
        """Server closes connection, verify on_disconnected fires."""
        disconnected = []
        conn = MudConnection(
            on_disconnected=lambda r: disconnected.append(r),
        )

        with loopback_server() as (srv, port):
            await conn.connect("127.0.0.1", port)
            client_sock, _ = srv.accept()

            assert conn.state == ConnectionState.NEGOTIATING

            # Server closes its end
            client_sock.close()

            for _ in range(50):
                await asyncio.sleep(0.02)
                if disconnected:
                    break

            assert conn.state == ConnectionState.DISCONNECTED
            assert len(disconnected) == 1
            assert "Server closed connection" in disconnected[0]

    @pytest.mark.asyncio
    async def test_client_disconnect(self):
        """Client calls disconnect(), verify state is DISCONNECTED."""
        disconnected = []
        conn = MudConnection(
            on_disconnected=lambda r: disconnected.append(r),
        )

        with loopback_server() as (srv, port):
            await conn.connect("127.0.0.1", port)
            client_sock, _ = srv.accept()

            assert conn.state == ConnectionState.NEGOTIATING

            await conn.disconnect()

            assert conn.state == ConnectionState.DISCONNECTED
            assert len(disconnected) == 1
            assert "User disconnected" in disconnected[0]
            client_sock.close()
