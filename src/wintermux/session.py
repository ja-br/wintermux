"""Session — pipeline orchestrator composing all subsystems."""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

from pathlib import Path

from wintermux.core.buffer import OutputBuffer
from wintermux.core.credentials import get_password
from wintermux.core.event_bus import EventBus
from wintermux.core.events import (
    CommandSent, Connected, Disconnected, GMCPReceived, LineReceived,
    LoggingStateChanged, Reconnecting, TriggerFired,
)
from wintermux.core.history import CommandHistory
from wintermux.core import palette
from wintermux.core.text import Line, TextSpan
from wintermux.logfile.session_logger import SessionLogger
from wintermux.net.connection import ConnectionState, MudConnection
from wintermux.net.option_handlers import GmcpHandler, Mccp2Handler, NawsHandler, TtypeHandler
from wintermux.net.telnet import TelnetProtocol
from wintermux.parsing.ansi import AnsiParser
from wintermux.automation.actions import ActionExecutor
from wintermux.automation.aliases import AliasEngine
from wintermux.automation import config_io as auto_config
from wintermux.automation.macros import MacroMap
from wintermux.automation.models import MacroSendType
from wintermux.automation.speedwalk import expand_speedwalk
from wintermux.automation.timers import TimerScheduler
from wintermux.automation.triggers import TriggerEngine

# Idle timeout for prompt flushing (seconds)
PROMPT_TIMEOUT = 0.5
# Telnet negotiation timeout (seconds)
NEGOTIATION_TIMEOUT = 2.0
# Delay between username and password for auto-login (seconds)
AUTO_LOGIN_DELAY = 0.5


class Session:
    """Orchestrates the server-to-display and user-to-server pipelines.

    Composes: MudConnection, TelnetProtocol, AnsiParser, OutputBuffer,
    CommandHistory, NawsHandler.
    """

    def __init__(
        self,
        event_bus: EventBus,
        world_name: str = "",
        world_config: dict | None = None,
        config_dir: Path | None = None,
    ) -> None:
        self.session_id = str(uuid.uuid4())
        self.event_bus = event_bus
        self.world_name = world_name
        self._config_dir = config_dir

        cfg = world_config or {}

        # Subsystems
        self.buffer = OutputBuffer()
        self.history = CommandHistory()

        # Build custom color palette from display.colors config
        display_cfg = cfg.get("display", {})
        color_overrides = display_cfg.get("colors", {})
        custom_colors: list[tuple[int, int, int]] | None = None
        if color_overrides:
            from wintermux.parsing.ansi import ANSI_COLORS
            palette = list(ANSI_COLORS)
            for key, rgb in color_overrides.items():
                try:
                    idx = int(key)
                    if (0 <= idx <= 15 and isinstance(rgb, list) and len(rgb) == 3
                            and all(isinstance(c, int) and 0 <= c <= 255 for c in rgb)):
                        palette[idx] = (rgb[0], rgb[1], rgb[2])
                except (ValueError, IndexError):
                    pass
            custom_colors = palette

        self.parser = AnsiParser(
            encoding=cfg.get("encoding", "utf-8"),
            colors=custom_colors,
        )
        self.naws_handler = NawsHandler()

        self.telnet = TelnetProtocol(
            on_data=self._on_telnet_data,
            on_prompt=self._on_prompt_signal,
            on_send=self._on_telnet_send,
        )
        self.ttype_handler = TtypeHandler()
        self.gmcp_handler = GmcpHandler(on_gmcp=self._on_gmcp_message)
        self.gmcp_state: dict[str, Any] = {}
        self.mccp_handler = Mccp2Handler()
        self.telnet.register_handler(self.naws_handler)
        self.telnet.register_handler(self.ttype_handler)
        self.telnet.register_handler(self.gmcp_handler)
        self.telnet.register_handler(self.mccp_handler)

        # Reconnection config
        reconnect_cfg = cfg.get("reconnect", {})
        self.connection = MudConnection(
            on_data=self._on_tcp_data,
            on_connected=self._on_connected,
            on_disconnected=self._on_disconnected,
            reconnect_enabled=reconnect_cfg.get("enabled", False),
            reconnect_delay=reconnect_cfg.get("delay_seconds", 5),
            max_reconnect_attempts=reconnect_cfg.get("max_attempts", 10),
            backoff_multiplier=reconnect_cfg.get("backoff_multiplier", 1.5),
        )

        self._prompt_timer: asyncio.TimerHandle | None = None
        self._negotiation_timer: asyncio.TimerHandle | None = None
        self._auto_login_timer: asyncio.TimerHandle | None = None
        self._history_save_timer: asyncio.TimerHandle | None = None
        self._host: str = ""
        self._port: int = 0
        self._connect_time: float | None = None
        self._encoding: str = cfg.get("encoding", "utf-8")
        self._command_separator: str = cfg.get("command_separator", ";")
        self._command_echo: bool = cfg.get("command_echo", False)

        # Auto-connect / auto-login config
        self._auto_connect: bool = cfg.get("auto_connect", False)
        self._auto_login: bool = cfg.get("auto_login", False)
        self._username: str = cfg.get("username", "")
        self._password: str = cfg.get("password", "")
        self._has_auto_logged_in: bool = False

        # Session logging
        log_cfg = cfg.get("log", {})
        self._logger: SessionLogger | None = None
        if log_cfg.get("enabled", False) and config_dir and world_name:
            log_dir_str = log_cfg.get("directory", "")
            if log_dir_str:
                log_dir = Path(log_dir_str)
            else:
                log_dir = config_dir / "worlds" / world_name / "logs"
            self._logger = SessionLogger(log_dir)

        # History persistence
        self._history_path: Path | None = None
        if config_dir and world_name:
            self._history_path = config_dir / "worlds" / world_name / "history.json"
            self.history.load(self._history_path)

        # Automation subsystems (M3)
        self.variables: dict[str, str] = {}
        self.trigger_engine = TriggerEngine()
        self.action_executor = ActionExecutor(
            on_send=self._send_from_action, on_script=None,
            variables=self.variables,
        )
        self.alias_engine = AliasEngine()
        self.timer_scheduler = TimerScheduler(on_fire=self._on_timer_fire)
        self.macro_map = MacroMap()

        # Load automation config from disk
        if config_dir and world_name:
            world_dir = config_dir / "worlds" / world_name
            self.trigger_engine.load(auto_config.load_triggers(world_dir))
            self.alias_engine.load(auto_config.load_aliases(world_dir))
            self.timer_scheduler.load(auto_config.load_timers(world_dir))
            self.macro_map.load(auto_config.load_macros(world_dir))
            self.variables.update(auto_config.load_variables(world_dir))
            self.macro_map.load_defaults()

    @property
    def host(self) -> str:
        return self._host

    @property
    def port(self) -> int:
        return self._port

    @property
    def connect_time(self) -> float | None:
        return self._connect_time

    @property
    def is_logging(self) -> bool:
        """Whether session logging is currently active."""
        return self._logger is not None and self._logger.is_active

    @property
    def command_echo(self) -> bool:
        return self._command_echo

    @command_echo.setter
    def command_echo(self, value: bool) -> None:
        self._command_echo = value

    @property
    def auto_connect(self) -> bool:
        return self._auto_connect

    @auto_connect.setter
    def auto_connect(self, value: bool) -> None:
        self._auto_connect = value

    def toggle_logging(self) -> None:
        """Toggle session logging on/off. Creates SessionLogger lazily."""
        if self._logger is not None and self._logger.is_active:
            self._logger.close()
            self.event_bus.publish(LoggingStateChanged(
                session_id=self.session_id, active=False,
            ))
        else:
            if self._logger is None:
                log_cfg = {}
                if self._config_dir and self.world_name:
                    log_dir = self._config_dir / "worlds" / self.world_name / "logs"
                else:
                    log_dir = Path("logs")
                self._logger = SessionLogger(log_dir)
            if self.connection.state in (ConnectionState.CONNECTED, ConnectionState.NEGOTIATING):
                self._logger.open(self.world_name, self._host, self._port)
            self.event_bus.publish(LoggingStateChanged(
                session_id=self.session_id, active=True,
            ))

    async def connect(self, host: str, port: int) -> None:
        """Initiate connection to a MUD server."""
        self._host = host
        self._port = port
        await self.connection.connect(host, port)

    async def disconnect(self) -> None:
        """Disconnect from the server."""
        await self.connection.disconnect()

    def process_command(self, text: str) -> None:
        """Process a user command: add to history, split on separator, expand, send."""
        separator = self._command_separator
        commands = text.split(separator) if separator else [text]
        omit_history = False
        for cmd in commands:
            cmd = cmd.strip()
            if not cmd and len(commands) > 1:
                continue
            if self._execute_single_command(cmd):
                omit_history = True
        if not omit_history:
            self.history.add(text)
            self._schedule_history_save()

    def _execute_single_command(self, cmd: str) -> bool:
        """Speed walk expansion, then alias expansion, then send.

        Returns True if any alias set omit_from_command_history.
        """
        expanded = expand_speedwalk(cmd)
        if expanded is not None:
            for direction in expanded:
                self._send_after_alias(direction)
            return False
        return self._send_after_alias(cmd)

    def _send_after_alias(self, cmd: str) -> bool:
        """Alias expansion → echo → send.

        Returns True if alias set omit_from_command_history.
        """
        alias_result = self.alias_engine.expand(cmd, self.variables)
        if self._command_echo and not alias_result.omit_from_output:
            self._echo_command(alias_result.text)
        self.connection.send_line(alias_result.text, encoding=self._encoding)
        self.event_bus.publish(CommandSent(
            session_id=self.session_id,
            text=alias_result.text,
        ))
        return alias_result.omit_from_command_history

    def handle_macro(self, key_string: str) -> tuple[bool, MacroSendType, str]:
        """Look up a macro. Returns (handled, send_type, command)."""
        macro = self.macro_map.lookup(key_string)
        if macro is None:
            return False, MacroSendType.SEND_NOW, ""
        if macro.command and macro.send_type == MacroSendType.SEND_NOW:
            self.process_command(macro.command)
        return True, macro.send_type, macro.command

    def update_window_size(self, cols: int, rows: int) -> None:
        """Update NAWS dimensions and notify server."""
        self.naws_handler.update_size(cols, rows, self.telnet)

    # --- Pipeline callbacks ---

    def _on_tcp_data(self, data: bytes) -> None:
        """TCP bytes → TelnetProtocol."""
        self.telnet.feed(data)
        self._reset_prompt_timer()

    def _on_telnet_data(self, data: bytes) -> None:
        """Clean data bytes from telnet → AnsiParser → Triggers → Buffer."""
        lines = self.parser.feed(data)
        for line in lines:
            self._process_and_deliver(line)

    def _on_telnet_send(self, data: bytes) -> None:
        """Telnet protocol needs to send bytes (IAC commands)."""
        self.connection.send(data)

    def _on_prompt_signal(self) -> None:
        """GA/EOR received — flush partial line as prompt."""
        self._cancel_prompt_timer()
        prompt = self.parser.flush_prompt()
        if prompt:
            self._process_and_deliver(prompt)

    def _process_and_deliver(self, line: Line) -> None:
        """Trigger evaluation → action execution → deliver."""
        matches = self.trigger_engine.evaluate(line)
        if matches:
            self.action_executor.execute(line, matches)
            for match in matches:
                self.event_bus.publish(TriggerFired(
                    session_id=self.session_id,
                    trigger_name=match.trigger.name,
                    match_text=match.matched_text,
                ))
        self._deliver_line(line)

    def _on_connected(self) -> None:
        """TCP connection established — enter NEGOTIATING state."""
        self._connect_time = time.time()
        # Always reset subsystems — idempotent on first connect, necessary on reconnect
        self.parser.reset()
        self.telnet.reset()
        self.ttype_handler.reset()
        self.gmcp_state.clear()
        # Open session log (closes previous on reconnect)
        if self._logger:
            self._logger.close()
            self._logger.open(self.world_name, self._host, self._port)
        self._add_system_message(f"Connected to {self._host}:{self._port}")
        self.event_bus.publish(Connected(session_id=self.session_id))
        # Start timers
        self.timer_scheduler.start_all()
        # Start negotiation timer — after timeout, mark connection fully established
        self._start_negotiation_timer()

    def _on_disconnected(self, reason: str) -> None:
        """Connection lost or closed."""
        self._connect_time = None
        self._cancel_prompt_timer()
        self._cancel_negotiation_timer()
        self._cancel_auto_login_timer()
        self._cancel_history_save_timer()
        # Flush any remaining partial line
        prompt = self.parser.flush_prompt()
        if prompt:
            self._deliver_line(prompt)
        # Show reason BEFORE closing logger so it gets logged
        if self.connection.state == ConnectionState.RECONNECTING:
            self._add_system_message(f"{reason} — reconnecting...")
            self.event_bus.publish(Reconnecting(
                session_id=self.session_id,
                attempt=self.connection.reconnect_attempts,
                max_attempts=self.connection.max_reconnect_attempts,
            ))
        else:
            self._add_system_message(reason)
        # Stop timers (keep active_when_disconnected ones running)
        self.timer_scheduler.stop_all(disconnecting=True)
        # Close session log (after system message is logged)
        if self._logger:
            self._logger.close()
        # Save command history and automation config
        if self._history_path:
            self.history.save(self._history_path)
        self._save_automation()
        self.event_bus.publish(Disconnected(
            session_id=self.session_id,
            reason=reason,
        ))

    # --- Negotiation ---

    def _start_negotiation_timer(self) -> None:
        """After NEGOTIATION_TIMEOUT, mark negotiation complete and trigger auto-login."""
        try:
            loop = asyncio.get_running_loop()
            self._negotiation_timer = loop.call_later(
                NEGOTIATION_TIMEOUT, self._on_negotiation_complete
            )
        except RuntimeError:
            # No running loop (e.g., in tests) — complete immediately
            self._on_negotiation_complete()

    def _on_negotiation_complete(self) -> None:
        """Telnet negotiation period has elapsed."""
        self._negotiation_timer = None
        self.connection.mark_negotiation_complete()
        # Auto-login only on first connection, not on reconnections.
        # Known limitation: fixed-delay auto-login is naive. Some MUDs need
        # pattern-matching login (wait for "Username:" prompt). M3's trigger
        # system will enable robust pattern-based login.
        if self._auto_login and self._username and not self._has_auto_logged_in:
            self._has_auto_logged_in = True
            self._do_auto_login()

    def _cancel_negotiation_timer(self) -> None:
        if self._negotiation_timer is not None:
            self._negotiation_timer.cancel()
            self._negotiation_timer = None

    # --- Auto-login ---

    def _do_auto_login(self) -> None:
        """Send username and password for auto-login."""
        username = self._username
        password = get_password(self.world_name, self._password)

        self.connection.send_line(username, encoding=self._encoding)
        if password:
            try:
                loop = asyncio.get_running_loop()
                self._auto_login_timer = loop.call_later(
                    AUTO_LOGIN_DELAY,
                    self._send_auto_login_password,
                    password,
                )
            except RuntimeError:
                self.connection.send_line(password, encoding=self._encoding)

    def _send_auto_login_password(self, password: str) -> None:
        """Timer callback — send password after delay."""
        self._auto_login_timer = None
        self.connection.send_line(password, encoding=self._encoding)

    def _cancel_auto_login_timer(self) -> None:
        if self._auto_login_timer is not None:
            self._auto_login_timer.cancel()
            self._auto_login_timer = None

    # --- Helpers ---

    def _deliver_line(self, line: Line) -> None:
        """Append line to buffer, log, and publish event."""
        self.buffer.append(line)
        if self._logger and not line.log_omitted:
            self._logger.log_line(line)
        self.event_bus.publish(LineReceived(
            session_id=self.session_id,
            line=line,
        ))

    def _echo_command(self, text: str) -> None:
        """Echo a command to the output buffer."""
        line = Line(spans=[TextSpan(text=text, fg=palette.ECHO_CMD_FG)], source="user")
        self._deliver_line(line)

    def _on_gmcp_message(self, package: str, data: Any) -> None:
        """GMCP message received — store and publish."""
        self.gmcp_state[package] = data
        self.event_bus.publish(GMCPReceived(
            session_id=self.session_id,
            package=package,
            data=data,
        ))

    def _add_system_message(self, text: str) -> None:
        """Insert a yellow system message into the buffer."""
        line = Line(
            spans=[TextSpan(
                text=text,
                fg=palette.SYSTEM_MSG_FG,
            )],
            source="system",
        )
        self._deliver_line(line)

    def _reset_prompt_timer(self) -> None:
        """Reset the idle prompt flush timer."""
        self._cancel_prompt_timer()
        try:
            loop = asyncio.get_running_loop()
            self._prompt_timer = loop.call_later(
                PROMPT_TIMEOUT, self._flush_prompt_timeout
            )
        except RuntimeError:
            pass  # No running loop (e.g., in tests)

    def _cancel_prompt_timer(self) -> None:
        if self._prompt_timer is not None:
            self._prompt_timer.cancel()
            self._prompt_timer = None

    def _flush_prompt_timeout(self) -> None:
        """Timer expired — flush partial line as prompt."""
        prompt = self.parser.flush_prompt()
        if prompt:
            self._deliver_line(prompt)

    def _schedule_history_save(self) -> None:
        """Schedule a debounced history save (60s after last command)."""
        self._cancel_history_save_timer()
        try:
            loop = asyncio.get_running_loop()
            self._history_save_timer = loop.call_later(60.0, self._do_history_save)
        except RuntimeError:
            pass

    def _do_history_save(self) -> None:
        """Timer callback — persist history to disk."""
        self._history_save_timer = None
        if self._history_path:
            self.history.save(self._history_path)

    def _cancel_history_save_timer(self) -> None:
        if self._history_save_timer is not None:
            self._history_save_timer.cancel()
            self._history_save_timer = None

    def _send_from_action(self, text: str) -> None:
        """Callback for ActionExecutor — send directly, bypass history."""
        self.connection.send_line(text, encoding=self._encoding)

    def _on_timer_fire(self, timer) -> None:
        """Callback for TimerScheduler — send directly, bypass history."""
        if timer.action:
            self.connection.send_line(timer.action, encoding=self._encoding)

    def _save_automation(self) -> None:
        """Persist automation config to disk."""
        if not self._config_dir or not self.world_name:
            return
        world_dir = self._config_dir / "worlds" / self.world_name
        auto_config.save_triggers(world_dir, self.trigger_engine.config_triggers())
        auto_config.save_aliases(world_dir, self.alias_engine.config_aliases())
        auto_config.save_timers(world_dir, self.timer_scheduler.config_timers())
        auto_config.save_macros(world_dir, self.macro_map.macros)
        auto_config.save_variables(world_dir, self.variables)
