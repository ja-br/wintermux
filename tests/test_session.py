"""Tests for session module — pipeline integration."""

from pathlib import Path

from wintermux.core import palette
from wintermux.core.event_bus import EventBus
from wintermux.core.events import (
    CommandSent, Connected, Disconnected, GMCPReceived, LineReceived, TriggerFired,
)
from wintermux.automation.models import (
    AliasDef, MacroDef, MacroSendType, MatchType, TimerDef,
    TriggerAction, TriggerActionType, TriggerDef,
)
from wintermux.net.connection import ConnectionState
from wintermux.session import Session


class TestSessionPipeline:
    def test_telnet_data_to_buffer(self):
        """Data fed through telnet protocol arrives in buffer as parsed lines."""
        bus = EventBus()
        session = Session(bus)
        received_events = []
        bus.subscribe(LineReceived, lambda e: received_events.append(e))

        # Simulate telnet clean data arriving
        session._on_telnet_data(b"Hello World\n")

        assert len(session.buffer) == 1
        assert session.buffer.get_absolute(0).plain_text() == "Hello World"
        assert len(received_events) == 1

    def test_ansi_colors_through_pipeline(self):
        bus = EventBus()
        session = Session(bus)

        session._on_telnet_data(b"\x1b[31mRed Text\x1b[0m\n")

        line = session.buffer.get_absolute(0)
        assert line is not None
        assert "Red Text" in line.plain_text()
        assert line.spans[0].fg == (187, 0, 0)  # ANSI red

    def test_prompt_signal_flushes_partial_line(self):
        bus = EventBus()
        session = Session(bus)

        session._on_telnet_data(b"Enter name: ")
        assert len(session.buffer) == 0  # Not yet flushed

        session._on_prompt_signal()
        assert len(session.buffer) == 1
        line = session.buffer.get_absolute(0)
        assert line.is_prompt
        assert line.plain_text() == "Enter name: "

    def test_process_command(self):
        bus = EventBus()
        session = Session(bus)
        sent_events = []
        bus.subscribe(CommandSent, lambda e: sent_events.append(e))

        # Mock the connection send
        sent_bytes = []
        session.connection._state = ConnectionState.CONNECTED

        class FakeSocket:
            def sendall(self, data):
                sent_bytes.append(data)

        session.connection._socket = FakeSocket()
        session.process_command("look")

        assert len(sent_events) == 1
        assert sent_events[0].text == "look"
        assert sent_bytes == [b"look\r\n"]
        assert len(session.history) == 1

    def test_connected_adds_system_message(self):
        bus = EventBus()
        session = Session(bus)
        session._host = "mud.example.com"
        session._port = 23

        connected_events = []
        bus.subscribe(Connected, lambda e: connected_events.append(e))

        session._on_connected()

        assert len(connected_events) == 1
        # System message should be in buffer
        assert len(session.buffer) == 1
        line = session.buffer.get_absolute(0)
        assert line.source == "system"
        assert "Connected" in line.plain_text()

    def test_disconnected_adds_system_message(self):
        bus = EventBus()
        session = Session(bus)
        disconnected_events = []
        bus.subscribe(Disconnected, lambda e: disconnected_events.append(e))

        session._on_disconnected("Server closed connection")

        assert len(disconnected_events) == 1
        assert len(session.buffer) >= 1
        last_line = session.buffer.get_absolute(session.buffer.total_appended - 1)
        assert last_line.source == "system"

    def test_disconnected_flushes_partial_line(self):
        bus = EventBus()
        session = Session(bus)

        # Feed partial line
        session._on_telnet_data(b"partial data")
        assert len(session.buffer) == 0

        # Disconnect should flush it
        session._on_disconnected("closed")
        # Should have the flushed prompt + system message
        assert len(session.buffer) == 2

    def test_tcp_data_goes_through_telnet(self):
        """TCP data is processed through telnet protocol first."""
        bus = EventBus()
        session = Session(bus)

        # Feed raw TCP data with a telnet GA sequence
        from wintermux.net.telnet_constants import GA, IAC

        session._on_tcp_data(b"prompt> " + bytes([IAC, GA]))

        # GA should have triggered prompt flush
        line = session.buffer.get_absolute(0)
        assert line is not None
        assert line.is_prompt
        assert line.plain_text() == "prompt> "

    def test_session_id_is_unique(self):
        bus = EventBus()
        s1 = Session(bus)
        s2 = Session(bus)
        assert s1.session_id != s2.session_id


class TestAddSystemMessage:
    def test_add_system_message_publishes_event(self):
        """_add_system_message creates a yellow system line and fires LineReceived."""
        bus = EventBus()
        session = Session(bus)
        received_events = []
        bus.subscribe(LineReceived, lambda e: received_events.append(e))

        session._add_system_message("test message")

        assert len(received_events) == 1
        line = received_events[0].line
        assert line.source == "system"
        assert line.plain_text() == "test message"
        assert line.spans[0].fg == palette.SYSTEM_MSG_FG


class TestCommandStacking:
    def _make_session_with_fake_socket(self):
        bus = EventBus()
        session = Session(bus)
        sent_bytes = []
        sent_events = []
        session.connection._state = ConnectionState.CONNECTED

        class FakeSocket:
            def sendall(self, data):
                sent_bytes.append(data)

        session.connection._socket = FakeSocket()
        bus.subscribe(CommandSent, lambda e: sent_events.append(e))
        return session, sent_bytes, sent_events

    def test_split_on_semicolon(self):
        session, sent_bytes, sent_events = self._make_session_with_fake_socket()
        session.process_command("look;inventory")
        assert sent_bytes == [b"look\r\n", b"inventory\r\n"]
        assert len(sent_events) == 2
        assert sent_events[0].text == "look"
        assert sent_events[1].text == "inventory"

    def test_empty_segments_skipped(self):
        session, sent_bytes, sent_events = self._make_session_with_fake_socket()
        session.process_command("look;;inventory")
        assert sent_bytes == [b"look\r\n", b"inventory\r\n"]

    def test_whitespace_stripped(self):
        session, sent_bytes, _ = self._make_session_with_fake_socket()
        session.process_command("look ; inventory")
        assert sent_bytes == [b"look\r\n", b"inventory\r\n"]

    def test_original_text_in_history(self):
        session, _, _ = self._make_session_with_fake_socket()
        session.process_command("look;inventory")
        assert len(session.history) == 1
        assert session.history.navigate_up("") == "look;inventory"

    def test_empty_separator_no_split(self):
        session, sent_bytes, _ = self._make_session_with_fake_socket()
        session._command_separator = ""
        session.process_command("look;inventory")
        assert sent_bytes == [b"look;inventory\r\n"]

    def test_single_command_no_separator(self):
        session, sent_bytes, sent_events = self._make_session_with_fake_socket()
        session.process_command("look")
        assert sent_bytes == [b"look\r\n"]
        assert len(sent_events) == 1


class TestSessionGmcp:
    def test_gmcp_populates_state(self):
        """GMCP message through telnet pipeline populates gmcp_state."""
        bus = EventBus()
        session = Session(bus)
        gmcp_events = []
        bus.subscribe(GMCPReceived, lambda e: gmcp_events.append(e))

        from wintermux.net.telnet_constants import IAC, SB, SE, OPT_GMCP, WILL
        # Server says WILL GMCP
        session._on_tcp_data(bytes([IAC, WILL, OPT_GMCP]))
        # Server sends GMCP data
        payload = b'Char.Vitals {"hp":100,"mp":50}'
        session._on_tcp_data(bytes([IAC, SB, OPT_GMCP]) + payload + bytes([IAC, SE]))

        assert session.gmcp_state["Char.Vitals"] == {"hp": 100, "mp": 50}
        assert len(gmcp_events) == 1
        assert gmcp_events[0].package == "Char.Vitals"

    def test_gmcp_bad_json_retains_previous(self):
        """Bad JSON doesn't overwrite previous gmcp_state entry."""
        bus = EventBus()
        session = Session(bus)

        from wintermux.net.telnet_constants import IAC, SB, SE, OPT_GMCP, WILL
        session._on_tcp_data(bytes([IAC, WILL, OPT_GMCP]))

        # Good message
        good = b'Char.Vitals {"hp":100}'
        session._on_tcp_data(bytes([IAC, SB, OPT_GMCP]) + good + bytes([IAC, SE]))
        assert session.gmcp_state["Char.Vitals"] == {"hp": 100}

        # Bad JSON — state should be unchanged
        bad = b"Char.Vitals {broken"
        session._on_tcp_data(bytes([IAC, SB, OPT_GMCP]) + bad + bytes([IAC, SE]))
        assert session.gmcp_state["Char.Vitals"] == {"hp": 100}


class TestSessionConfig:
    def _make_session_with_config(self, config):
        bus = EventBus()
        session = Session(bus, world_config=config)
        sent_bytes = []
        session.connection._state = ConnectionState.CONNECTED

        class FakeSocket:
            def sendall(self, data):
                sent_bytes.append(data)

        session.connection._socket = FakeSocket()
        return session, sent_bytes

    def test_custom_separator(self):
        session, sent = self._make_session_with_config({"command_separator": "|"})
        session.process_command("look|inv")
        assert sent == [b"look\r\n", b"inv\r\n"]

    def test_echo_enabled(self):
        session, _ = self._make_session_with_config({"command_echo": True})
        session.process_command("look")
        # Echo line should appear in buffer before any server response
        assert len(session.buffer) == 1
        line = session.buffer.get_absolute(0)
        assert line.source == "user"
        assert line.plain_text() == "look"

    def test_echo_per_stacked_command(self):
        session, _ = self._make_session_with_config({"command_echo": True})
        session.process_command("look;inv")
        assert len(session.buffer) == 2
        assert session.buffer.get_absolute(0).plain_text() == "look"
        assert session.buffer.get_absolute(1).plain_text() == "inv"

    def test_world_name_stored(self):
        bus = EventBus()
        session = Session(bus, world_name="testmud")
        assert session.world_name == "testmud"

    def test_encoding_passed_to_parser(self):
        bus = EventBus()
        session = Session(bus, world_config={"encoding": "latin-1"})
        assert session.parser._encoding == "latin-1"

    def test_custom_color_palette(self):
        bus = EventBus()
        session = Session(bus, world_config={
            "display": {"colors": {"1": [255, 0, 0]}}
        })
        assert session.parser._colors[1] == (255, 0, 0)

    def test_no_color_overrides_uses_default(self):
        bus = EventBus()
        session = Session(bus)
        from wintermux.parsing.ansi import ANSI_COLORS
        assert session.parser._colors == list(ANSI_COLORS)


class TestSessionReconnection:
    def test_reconnect_config_wired(self):
        """Reconnection config from world_config reaches MudConnection."""
        bus = EventBus()
        session = Session(bus, world_config={
            "reconnect": {
                "enabled": True,
                "delay_seconds": 3,
                "max_attempts": 5,
                "backoff_multiplier": 2.0,
            }
        })
        assert session.connection._reconnect_enabled is True
        assert session.connection._reconnect_delay == 3
        assert session.connection._max_reconnect_attempts == 5
        assert session.connection._backoff_multiplier == 2.0

    def test_on_connected_resets_parser_and_telnet(self):
        """_on_connected always resets parser and telnet (idempotent on first, necessary on reconnect)."""
        bus = EventBus()
        session = Session(bus)

        # Feed partial data to dirty the parser state
        session._on_telnet_data(b"partial")
        assert session.parser._current_text != ""

        # Connect resets parser
        session._on_connected()
        assert session.parser._current_text == ""

        # Feed more partial data
        session._on_telnet_data(b"more partial")
        assert session.parser._current_text != ""

        # Second connect (reconnection) also resets
        session._on_connected()
        assert session.parser._current_text == ""

    def test_on_connected_resets_ttype_handler(self):
        """_on_connected resets TtypeHandler cycle index."""
        bus = EventBus()
        session = Session(bus)
        # Advance ttype index
        session.ttype_handler._index = 2
        session._on_connected()
        assert session.ttype_handler._index == 0

    def test_on_connected_clears_gmcp_state(self):
        """_on_connected clears stale gmcp_state from previous connection."""
        bus = EventBus()
        session = Session(bus)
        session.gmcp_state["Char.Vitals"] = {"hp": 100}
        session._on_connected()
        assert session.gmcp_state == {}

    def test_disconnected_shows_reconnecting_message(self):
        """Disconnected while reconnecting shows 'reconnecting...' message."""
        bus = EventBus()
        session = Session(bus)

        # Simulate reconnecting state
        session.connection._state = ConnectionState.RECONNECTING
        session._on_disconnected("Connection lost")

        last_line = session.buffer.get_absolute(session.buffer.total_appended - 1)
        assert "reconnecting" in last_line.plain_text().lower()

    def test_negotiation_complete_via_on_connected(self):
        """_on_connected starts negotiation timer; calling mark complete transitions state."""
        bus = EventBus()
        session = Session(bus)
        session.connection._state = ConnectionState.NEGOTIATING

        # Simulate what happens after negotiation timer fires
        session._on_negotiation_complete()
        assert session.connection.state == ConnectionState.CONNECTED


class TestSessionAutoLogin:
    def test_auto_login_config_stored(self):
        bus = EventBus()
        session = Session(bus, world_config={
            "auto_login": True,
            "username": "player",
            "password": "secret",
        })
        assert session._auto_login is True
        assert session._username == "player"
        assert session._password == "secret"

    def test_do_auto_login_sends_username(self):
        bus = EventBus()
        session = Session(bus, world_config={
            "auto_login": True,
            "username": "player",
            "password": "",
        })
        sent_bytes = []
        session.connection._state = ConnectionState.CONNECTED

        class FakeSocket:
            def sendall(self, data):
                sent_bytes.append(data)

        session.connection._socket = FakeSocket()
        session._do_auto_login()
        assert b"player\r\n" in sent_bytes

    def test_auto_login_fires_only_once(self):
        """Auto-login should not re-fire on reconnection."""
        bus = EventBus()
        session = Session(bus, world_config={
            "auto_login": True,
            "username": "player",
            "password": "",
        })
        sent_bytes = []
        session.connection._state = ConnectionState.NEGOTIATING

        class FakeSocket:
            def sendall(self, data):
                sent_bytes.append(data)

        session.connection._socket = FakeSocket()

        # First negotiation complete — auto-login fires
        session._on_negotiation_complete()
        assert b"player\r\n" in sent_bytes
        assert session._has_auto_logged_in is True

        # Simulate reconnection — negotiation complete again
        sent_bytes.clear()
        session.connection._state = ConnectionState.NEGOTIATING
        session._on_negotiation_complete()
        # Should NOT send username again
        assert b"player\r\n" not in sent_bytes


class TestSessionLogging:
    def test_logger_created_when_enabled(self, tmp_path: Path):
        bus = EventBus()
        session = Session(
            bus,
            world_name="testmud",
            world_config={"log": {"enabled": True}},
            config_dir=tmp_path,
        )
        assert session._logger is not None

    def test_logger_not_created_when_disabled(self):
        bus = EventBus()
        session = Session(bus, world_config={"log": {"enabled": False}})
        assert session._logger is None

    def test_logger_not_created_without_world_name(self, tmp_path: Path):
        bus = EventBus()
        session = Session(
            bus,
            world_config={"log": {"enabled": True}},
            config_dir=tmp_path,
        )
        assert session._logger is None

    def test_logger_not_created_without_config_dir(self):
        bus = EventBus()
        session = Session(
            bus,
            world_name="testmud",
            world_config={"log": {"enabled": True}},
        )
        assert session._logger is None

    def test_logger_uses_custom_directory(self, tmp_path: Path):
        custom_dir = tmp_path / "custom_logs"
        bus = EventBus()
        session = Session(
            bus,
            world_name="testmud",
            world_config={"log": {"enabled": True, "directory": str(custom_dir)}},
            config_dir=tmp_path,
        )
        assert session._logger is not None
        assert session._logger._log_dir == custom_dir

    def test_logger_default_directory(self, tmp_path: Path):
        bus = EventBus()
        session = Session(
            bus,
            world_name="testmud",
            world_config={"log": {"enabled": True}},
            config_dir=tmp_path,
        )
        expected = tmp_path / "worlds" / "testmud" / "logs"
        assert session._logger._log_dir == expected

    def test_connected_opens_logger(self, tmp_path: Path):
        bus = EventBus()
        session = Session(
            bus,
            world_name="testmud",
            world_config={"log": {"enabled": True}},
            config_dir=tmp_path,
        )
        session._host = "mud.example.com"
        session._port = 4000
        session._on_connected()
        # Logger should have opened a file
        assert session._logger._file is not None

    def test_disconnected_closes_logger(self, tmp_path: Path):
        bus = EventBus()
        session = Session(
            bus,
            world_name="testmud",
            world_config={"log": {"enabled": True}},
            config_dir=tmp_path,
        )
        session._host = "host"
        session._port = 23
        session._on_connected()
        assert session._logger._file is not None
        session._on_disconnected("closed")
        assert session._logger._file is None

    def test_lines_logged_to_file(self, tmp_path: Path):
        bus = EventBus()
        session = Session(
            bus,
            world_name="testmud",
            world_config={"log": {"enabled": True}},
            config_dir=tmp_path,
        )
        session._host = "host"
        session._port = 23
        session._on_connected()
        session._on_telnet_data(b"Hello World\n")
        session._on_disconnected("closed")

        log_dir = tmp_path / "worlds" / "testmud" / "logs"
        log_files = list(log_dir.glob("*.log"))
        assert len(log_files) == 1
        content = log_files[0].read_text(encoding="utf-8")
        assert "Hello World" in content

    def test_reconnect_closes_and_reopens_logger(self, tmp_path: Path):
        bus = EventBus()
        session = Session(
            bus,
            world_name="testmud",
            world_config={"log": {"enabled": True}},
            config_dir=tmp_path,
        )
        session._host = "host"
        session._port = 23

        # First connect
        session._on_connected()
        session._on_telnet_data(b"First session\n")

        # Second connect (reconnect) — should close + reopen
        session._on_connected()
        session._on_telnet_data(b"Second session\n")
        session._on_disconnected("closed")

        log_dir = tmp_path / "worlds" / "testmud" / "logs"
        log_files = list(log_dir.glob("*.log"))
        content = log_files[0].read_text(encoding="utf-8")
        assert "First session" in content
        assert "Second session" in content
        assert content.count("Session started:") == 2


class TestSessionHistoryPersistence:
    def test_history_loaded_on_init(self, tmp_path: Path):
        # Pre-populate history file
        history_path = tmp_path / "worlds" / "testmud" / "history.json"
        history_path.parent.mkdir(parents=True)
        history_path.write_text(
            '{"version": 1, "entries": ["look", "north"]}',
            encoding="utf-8",
        )

        bus = EventBus()
        session = Session(
            bus,
            world_name="testmud",
            config_dir=tmp_path,
        )
        assert len(session.history) == 2
        assert session.history.navigate_up("") == "north"

    def test_history_not_loaded_without_config_dir(self):
        bus = EventBus()
        session = Session(bus, world_name="testmud")
        assert session._history_path is None

    def test_history_not_loaded_without_world_name(self, tmp_path: Path):
        bus = EventBus()
        session = Session(bus, config_dir=tmp_path)
        assert session._history_path is None

    def test_history_saved_on_disconnect(self, tmp_path: Path):
        bus = EventBus()
        session = Session(
            bus,
            world_name="testmud",
            config_dir=tmp_path,
        )
        sent_bytes = []
        session.connection._state = ConnectionState.CONNECTED

        class FakeSocket:
            def sendall(self, data):
                sent_bytes.append(data)

        session.connection._socket = FakeSocket()
        session.process_command("look")
        session.process_command("north")

        session._on_disconnected("closed")

        # Verify history was saved
        history_path = tmp_path / "worlds" / "testmud" / "history.json"
        assert history_path.exists()

        # Load in fresh history and verify
        from wintermux.core.history import CommandHistory
        h = CommandHistory()
        h.load(history_path)
        assert len(h) == 2
        assert h.navigate_up("") == "north"
        assert h.navigate_up("") == "look"

    def test_history_persists_across_sessions(self, tmp_path: Path):
        bus = EventBus()
        s1 = Session(bus, world_name="testmud", config_dir=tmp_path)
        s1.connection._state = ConnectionState.CONNECTED

        class FakeSocket:
            def sendall(self, data):
                pass

        s1.connection._socket = FakeSocket()
        s1.process_command("look")
        s1.process_command("north")
        s1._on_disconnected("closed")

        # New session should restore history
        s2 = Session(EventBus(), world_name="testmud", config_dir=tmp_path)
        assert len(s2.history) == 2
        assert s2.history.navigate_up("") == "north"


class TestMultiSessionIsolation:
    def test_line_events_have_correct_session_id(self):
        bus = EventBus()
        s1 = Session(bus)
        s2 = Session(bus)
        events = []
        bus.subscribe(LineReceived, lambda e: events.append(e))

        s1._on_telnet_data(b"Hello from s1\n")
        s2._on_telnet_data(b"Hello from s2\n")

        assert len(events) == 2
        assert events[0].session_id == s1.session_id
        assert events[1].session_id == s2.session_id

    def test_buffers_are_independent(self):
        bus = EventBus()
        s1 = Session(bus)
        s2 = Session(bus)

        s1._on_telnet_data(b"S1 line\n")
        s2._on_telnet_data(b"S2 line\n")

        assert len(s1.buffer) == 1
        assert len(s2.buffer) == 1
        assert s1.buffer.get_absolute(0).plain_text() == "S1 line"
        assert s2.buffer.get_absolute(0).plain_text() == "S2 line"


class TestSessionTriggers:
    def test_trigger_fires_on_server_line(self):
        bus = EventBus()
        session = Session(bus)
        session.trigger_engine.load([
            TriggerDef(name="greet", pattern="* says *"),
        ])
        trigger_events = []
        bus.subscribe(TriggerFired, lambda e: trigger_events.append(e))

        session._on_telnet_data(b"Bob says hello\n")

        assert len(trigger_events) == 1
        assert trigger_events[0].trigger_name == "greet"
        assert trigger_events[0].match_text == "Bob says hello"

    def test_highlight_modifies_buffer_line(self):
        bus = EventBus()
        session = Session(bus)
        session.trigger_engine.load([
            TriggerDef(name="red", pattern="danger*", actions=[
                TriggerAction(action_type=TriggerActionType.HIGHLIGHT, fg=(255, 0, 0)),
            ]),
        ])

        session._on_telnet_data(b"danger ahead\n")
        line = session.buffer.get_absolute(0)
        assert line.spans[0].fg == (255, 0, 0)

    def test_send_action_sends_to_server(self):
        bus = EventBus()
        session = Session(bus)
        sent_bytes = []
        session.connection._state = ConnectionState.CONNECTED

        class FakeSocket:
            def sendall(self, data):
                sent_bytes.append(data)

        session.connection._socket = FakeSocket()
        session.trigger_engine.load([
            TriggerDef(name="reply", pattern="* says *", actions=[
                TriggerAction(action_type=TriggerActionType.SEND, value="wave %1"),
            ]),
        ])

        session._on_telnet_data(b"Bob says hi\n")
        assert b"wave Bob\r\n" in sent_bytes

    def test_omit_sets_flags(self):
        bus = EventBus()
        session = Session(bus)
        session.trigger_engine.load([
            TriggerDef(name="omit", pattern="secret*", actions=[
                TriggerAction(action_type=TriggerActionType.OMIT_FROM_OUTPUT),
                TriggerAction(action_type=TriggerActionType.OMIT_FROM_LOG),
            ]),
        ])

        session._on_telnet_data(b"secret data\n")
        line = session.buffer.get_absolute(0)
        assert line.omitted is True
        assert line.log_omitted is True

    def test_system_messages_bypass_triggers(self):
        bus = EventBus()
        session = Session(bus)
        session.trigger_engine.load([
            TriggerDef(name="catch_all", pattern="*"),
        ])
        trigger_events = []
        bus.subscribe(TriggerFired, lambda e: trigger_events.append(e))

        session._add_system_message("System notice")
        assert len(trigger_events) == 0

    def test_log_omitted_not_logged(self, tmp_path: Path):
        """Lines with log_omitted=True are not written to log."""
        bus = EventBus()
        session = Session(
            bus, world_name="testmud",
            world_config={"log": {"enabled": True}},
            config_dir=tmp_path,
        )
        session._host = "host"
        session._port = 23
        session._on_connected()

        session.trigger_engine.load([
            TriggerDef(name="omit_log", pattern="private*", actions=[
                TriggerAction(action_type=TriggerActionType.OMIT_FROM_LOG),
            ]),
        ])

        session._on_telnet_data(b"private stuff\n")
        session._on_telnet_data(b"public stuff\n")
        session._on_disconnected("closed")

        log_dir = tmp_path / "worlds" / "testmud" / "logs"
        log_files = list(log_dir.glob("*.log"))
        content = log_files[0].read_text(encoding="utf-8")
        assert "private stuff" not in content
        assert "public stuff" in content


class TestSessionAliases:
    def _make_session(self):
        bus = EventBus()
        session = Session(bus)
        sent_bytes = []
        session.connection._state = ConnectionState.CONNECTED

        class FakeSocket:
            def sendall(self, data):
                sent_bytes.append(data)

        session.connection._socket = FakeSocket()
        return session, sent_bytes

    def test_alias_expands_before_send(self):
        session, sent = self._make_session()
        session.alias_engine.load([
            AliasDef(name="go", pattern="go *", replacement="walk %1"),
        ])
        session.process_command("go north")
        assert b"walk north\r\n" in sent

    def test_captures_substituted(self):
        session, sent = self._make_session()
        session.alias_engine.load([
            AliasDef(name="greet", pattern="hi *", replacement="say Hello, %1!"),
        ])
        session.process_command("hi Bob")
        assert b"say Hello, Bob!\r\n" in sent

    def test_no_match_sends_original(self):
        session, sent = self._make_session()
        session.alias_engine.load([
            AliasDef(name="go", pattern="go *", replacement="walk %1"),
        ])
        session.process_command("look")
        assert b"look\r\n" in sent


class TestSessionSpeedWalk:
    def test_speedwalk_sends_directions(self):
        bus = EventBus()
        session = Session(bus)
        sent_bytes = []
        session.connection._state = ConnectionState.CONNECTED

        class FakeSocket:
            def sendall(self, data):
                sent_bytes.append(data)

        session.connection._socket = FakeSocket()
        session.process_command("3n2e")
        assert sent_bytes == [
            b"north\r\n", b"north\r\n", b"north\r\n",
            b"east\r\n", b"east\r\n",
        ]


class TestSessionMacros:
    def test_handle_macro_sends_command(self):
        bus = EventBus()
        session = Session(bus)
        sent_bytes = []
        session.connection._state = ConnectionState.CONNECTED

        class FakeSocket:
            def sendall(self, data):
                sent_bytes.append(data)

        session.connection._socket = FakeSocket()
        session.macro_map.add(MacroDef(key="F2", command="look"))
        handled, send_type, command = session.handle_macro("F2")
        assert handled is True
        assert send_type == MacroSendType.SEND_NOW
        assert b"look\r\n" in sent_bytes

    def test_unbound_returns_false(self):
        bus = EventBus()
        session = Session(bus)
        handled, _, _ = session.handle_macro("F99")
        assert handled is False

    def test_disabled_returns_false(self):
        bus = EventBus()
        session = Session(bus)
        session.macro_map.add(MacroDef(key="F2", command="look", enabled=False))
        handled, _, _ = session.handle_macro("F2")
        assert handled is False

    def test_replace_command_type(self):
        bus = EventBus()
        session = Session(bus)
        session.macro_map.add(MacroDef(
            key="F3", command="look",
            send_type=MacroSendType.REPLACE_COMMAND,
        ))
        handled, send_type, command = session.handle_macro("F3")
        assert handled is True
        assert send_type == MacroSendType.REPLACE_COMMAND
        assert command == "look"

    def test_append_command_type(self):
        bus = EventBus()
        session = Session(bus)
        session.macro_map.add(MacroDef(
            key="F4", command=" north",
            send_type=MacroSendType.ADD_TO_COMMAND,
        ))
        handled, send_type, command = session.handle_macro("F4")
        assert handled is True
        assert send_type == MacroSendType.ADD_TO_COMMAND
        assert command == " north"


class TestSessionTimers:
    def test_timer_not_started_without_connect(self):
        """Timers only start on connect, not on load."""
        bus = EventBus()
        session = Session(bus)
        session.timer_scheduler.load([
            TimerDef(name="x", interval_seconds=0.01, action="look"),
        ])
        # Timer handles should be empty since start_all wasn't called
        assert len(session.timer_scheduler._handles) == 0

    def test_timers_stop_on_disconnect(self):
        bus = EventBus()
        session = Session(bus)
        session.timer_scheduler.load([
            TimerDef(name="x", interval_seconds=100.0, action="look"),
        ])
        # Simulate connect (starts timers via asyncio — in tests without loop, no handles)
        session._on_connected()
        # Simulate disconnect
        session._on_disconnected("closed")
        assert len(session.timer_scheduler._handles) == 0


class TestSessionAliasOmitFlags:
    def _make_session(self):
        bus = EventBus()
        session = Session(bus)
        sent_bytes = []
        session.connection._state = ConnectionState.CONNECTED

        class FakeSocket:
            def sendall(self, data):
                sent_bytes.append(data)

        session.connection._socket = FakeSocket()
        return session, sent_bytes

    def test_omit_from_output_suppresses_echo(self):
        session, _ = self._make_session()
        session._command_echo = True
        session.alias_engine.load([
            AliasDef(name="pw", pattern="pw", replacement="secret123",
                     omit_from_output=True),
        ])
        session.process_command("pw")
        # No echo in buffer (would have 1 line if echo was on)
        assert len(session.buffer) == 0

    def test_omit_from_command_history_skips_history(self):
        session, _ = self._make_session()
        session.alias_engine.load([
            AliasDef(name="pw", pattern="pw", replacement="secret123",
                     omit_from_command_history=True),
        ])
        session.process_command("pw")
        assert len(session.history) == 0

    def test_normal_alias_adds_to_history(self):
        session, _ = self._make_session()
        session.alias_engine.load([
            AliasDef(name="go", pattern="go *", replacement="walk %1"),
        ])
        session.process_command("go north")
        assert len(session.history) == 1


class TestVariablesSyncWithActionExecutor:
    def test_loaded_variables_reach_action_executor(self, tmp_path: Path):
        """Variables loaded from disk are visible to ActionExecutor (Bug 1 regression)."""
        # Pre-populate variables file
        world_dir = tmp_path / "worlds" / "testmud"
        world_dir.mkdir(parents=True)
        import json
        (world_dir / "variables.json").write_text(
            json.dumps({"version": 1, "variables": {"target": "goblin"}}),
            encoding="utf-8",
        )
        # Create trigger/alias/timer/macro files so load doesn't error
        for fname in ("triggers.json", "aliases.json", "timers.json", "macros.json"):
            (world_dir / fname).write_text(
                json.dumps({"version": 1, "entries": []}), encoding="utf-8",
            )

        bus = EventBus()
        session = Session(bus, world_name="testmud", config_dir=tmp_path)

        # ActionExecutor should see the loaded variables via shared dict reference
        assert session.variables.get("target") == "goblin"
        assert session.action_executor._variables is session.variables

    def test_trigger_send_expands_variables(self):
        """Trigger SEND action with expand_variables uses session variables."""
        bus = EventBus()
        session = Session(bus)
        sent_bytes = []
        session.connection._state = ConnectionState.CONNECTED

        class FakeSocket:
            def sendall(self, data):
                sent_bytes.append(data)

        session.connection._socket = FakeSocket()
        session.variables["target"] = "dragon"
        session.trigger_engine.load([
            TriggerDef(
                name="auto_attack", pattern="* appears!",
                expand_variables=True,
                actions=[TriggerAction(
                    action_type=TriggerActionType.SEND, value="attack @target",
                )],
            ),
        ])

        session._on_telnet_data(b"A monster appears!\n")
        assert b"attack dragon\r\n" in sent_bytes


class TestActionAndTimerBypassHistory:
    def _make_session(self):
        bus = EventBus()
        session = Session(bus)
        sent_bytes = []
        session.connection._state = ConnectionState.CONNECTED

        class FakeSocket:
            def sendall(self, data):
                sent_bytes.append(data)

        session.connection._socket = FakeSocket()
        return session, sent_bytes

    def test_trigger_send_does_not_pollute_history(self):
        """SEND action from trigger should not appear in command history."""
        session, sent_bytes = self._make_session()
        session.trigger_engine.load([
            TriggerDef(name="reply", pattern="* says *", actions=[
                TriggerAction(action_type=TriggerActionType.SEND, value="wave %1"),
            ]),
        ])

        session._on_telnet_data(b"Bob says hi\n")
        assert b"wave Bob\r\n" in sent_bytes
        assert len(session.history) == 0

    def test_timer_fire_does_not_pollute_history(self):
        """Timer fire should send directly without adding to history."""
        session, sent_bytes = self._make_session()
        timer = TimerDef(name="keepalive", interval_seconds=60.0, action="idle")
        session._on_timer_fire(timer)
        assert b"idle\r\n" in sent_bytes
        assert len(session.history) == 0
