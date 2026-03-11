"""MainWindow — primary application window per ui-design.md Component 1."""

from __future__ import annotations

import asyncio
import logging

from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QLabel,
    QMenuBar,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from wintermux.core.config import ConfigManager
from wintermux.core.event_bus import EventBus
from wintermux.core.events import FreezeStateChanged, LoggingStateChanged
from wintermux.session import Session
from wintermux.ui.session_tab_widget import SessionTabWidget, WorldTabBar
from wintermux.ui.status_bar import StatusBar
from wintermux.ui import theme
from wintermux.ui.list_editor_base import _TitleBar, _do_manual_resize
from wintermux.ui.toolbar import create_toolbar
from wintermux.ui.world_dialog import (
    QuickConnectDialog,
    WorldOpenDialog,
    WorldPropertiesDialog,
)
from wintermux.automation import config_io as auto_config

logger = logging.getLogger(__name__)


class MainWindow(QWidget):
    """Primary application window with 9 menus, toolbar, session tabs, status bar."""

    def __init__(self, event_bus: EventBus, config_manager: ConfigManager, parent=None) -> None:
        self._title_bar: _TitleBar | None = None
        super().__init__(parent)
        self._event_bus = event_bus
        self._config_manager = config_manager

        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
        )
        self.resize(900, 650)
        self.setMouseTracking(True)

        # Manual resize state
        self._resize_active_edges: Qt.Edge | None = None
        self._resize_start_pos: QPoint | None = None
        self._resize_start_geom: QRect | None = None

        # Outer layout with resize margin
        m = self._resize_margin()
        self._outer_layout = QVBoxLayout(self)
        self._outer_layout.setContentsMargins(m, m, m, m)
        self._outer_layout.setSpacing(0)

        # Custom title bar
        self._title_bar = _TitleBar(
            self, show_minimize=True, show_maximize=True, close_callback=self.close,
        )
        self._outer_layout.addWidget(self._title_bar)
        self.setWindowTitle("winterMUX")

        # Menu bar
        self._menu_bar = QMenuBar()
        self._outer_layout.addWidget(self._menu_bar)

        # WorldTabBar + SessionTabWidget
        self._tab_bar = WorldTabBar()
        self._session_tabs = SessionTabWidget(self._tab_bar, event_bus)

        # Tab bar context menu
        self._tab_bar.set_context_menu_callback(self._on_tab_context_menu)

        # Toolbar
        _tb = create_toolbar(self, self._tab_bar)
        self._toolbar = _tb.toolbar
        self._toolbar_freeze_action = _tb.freeze_action
        self._toolbar_log_action = _tb.log_action
        self._outer_layout.addWidget(self._toolbar)

        # Central widget: placeholder or session tabs
        self._central = QWidget()
        self._central.setObjectName("central_area")
        central_layout = QVBoxLayout(self._central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        self._placeholder = QLabel("No world open. Use Connection > Quick Connect or File > Open World to begin.")
        self._placeholder.setObjectName("placeholder_label")
        self._placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        central_layout.addWidget(self._placeholder)
        central_layout.addWidget(self._session_tabs)
        self._session_tabs.hide()
        self._outer_layout.addWidget(self._central, 1)

        # Status bar
        self._status_bar = StatusBar(event_bus)
        self._outer_layout.addWidget(self._status_bar)

        # Menu bar
        self._build_menus()

        # Keyboard shortcuts (Ctrl+1-9, Ctrl+0)
        for i in range(1, 10):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{i}"), self)
            shortcut.activated.connect(lambda tab=i: self._session_tabs.switch_to_tab(tab))
        shortcut_0 = QShortcut(QKeySequence("Ctrl+0"), self)
        shortcut_0.activated.connect(lambda: self._session_tabs.switch_to_tab(0))

        # Subscribe to events for toolbar sync
        event_bus.subscribe(FreezeStateChanged, self._on_freeze_changed)
        event_bus.subscribe(LoggingStateChanged, self._on_logging_changed)

        # Tab-change signal (connect once here, not in showEvent)
        self._session_tabs.currentChanged.connect(self._on_current_tab_changed)

    def setWindowTitle(self, title: str) -> None:  # noqa: N802
        super().setWindowTitle(title)
        if self._title_bar is not None:
            self._title_bar.set_title(title)

    # === UI helpers ===

    def _show_placeholder_bg(self) -> None:
        """Restore the placeholder background via object name (styled by QSS)."""
        self._central.setObjectName("central_area")
        self._central.style().unpolish(self._central)
        self._central.style().polish(self._central)

    # === Async helper ===

    def _run_async(self, coro) -> None:
        """Run an async coroutine with error logging."""
        try:
            loop = asyncio.get_running_loop()
            task = loop.create_task(coro)
            task.add_done_callback(self._on_task_done)
        except RuntimeError:
            logger.warning("No running event loop – cannot schedule coroutine")

    @staticmethod
    def _on_task_done(task: asyncio.Task) -> None:
        """Log unhandled exceptions from async tasks."""
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            logger.error("Async task failed: %s", exc, exc_info=exc)

    # === Menu Construction ===

    def _build_menus(self) -> None:
        mb = self._menu_bar

        # --- File ---
        file_menu = mb.addMenu("&File")
        file_menu.addAction("New World...", self._show_new_world)
        file_menu.addAction("Open World...", self._show_open_world, QKeySequence("Ctrl+O"))
        file_menu.addAction("Close World", self._close_current_world, QKeySequence("Ctrl+W"))
        file_menu.addSeparator()
        file_menu.addAction("Save World Settings", self._save_world_settings)
        file_menu.addSeparator()
        self._log_menu_action = file_menu.addAction("Log Session", self._toggle_log_session)
        self._log_menu_action.setCheckable(True)
        file_menu.addSeparator()
        _p = file_menu.addAction("Plugins...")
        _p.setEnabled(False)
        _p = file_menu.addAction("Preferences...")
        _p.setEnabled(False)
        file_menu.addSeparator()
        file_menu.addAction("Exit", self.close, QKeySequence("Ctrl+Q"))

        # --- Edit ---
        edit_menu = mb.addMenu("&Edit")
        edit_menu.addAction("Copy", self._copy_selection, QKeySequence("Ctrl+C"))
        _p = edit_menu.addAction("Copy as HTML")
        _p.setEnabled(False)
        edit_menu.addAction("Paste", self._paste_to_input, QKeySequence("Ctrl+V"))
        edit_menu.addAction("Select All", self._select_all, QKeySequence("Ctrl+A"))
        edit_menu.addSeparator()
        _p = edit_menu.addAction("Colour Picker...")
        _p.setEnabled(False)
        _p = edit_menu.addAction("Spell Check")
        _p.setEnabled(False)
        edit_menu.addSeparator()
        _p = edit_menu.addAction("Notes...")
        _p.setEnabled(False)
        _p = edit_menu.addAction("Debug Packets")
        _p.setEnabled(False)

        # --- View ---
        view_menu = mb.addMenu("&View")
        self._show_toolbar_action = view_menu.addAction("Show Toolbar")
        self._show_toolbar_action.setCheckable(True)
        self._show_toolbar_action.setChecked(True)
        self._show_toolbar_action.triggered.connect(
            lambda checked: self._toolbar.setVisible(checked)
        )
        self._show_statusbar_action = view_menu.addAction("Show Status Bar")
        self._show_statusbar_action.setCheckable(True)
        self._show_statusbar_action.setChecked(True)
        self._show_statusbar_action.triggered.connect(
            lambda checked: self._status_bar.setVisible(checked)
        )
        view_menu.addSeparator()
        _p = view_menu.addAction("Always on Top")
        _p.setEnabled(False)
        _p = view_menu.addAction("Full Screen")
        _p.setShortcut(QKeySequence("F11"))
        _p.setEnabled(False)
        _p = view_menu.addAction("Reset Toolbars")
        _p.setEnabled(False)

        # --- Connection ---
        conn_menu = mb.addMenu("&Connection")
        conn_menu.addAction("Quick Connect...", self._show_quick_connect, QKeySequence("Ctrl+K"))
        conn_menu.addSeparator()
        conn_menu.addAction("Connect", self._connect_active)
        conn_menu.addAction("Disconnect", self._disconnect)
        conn_menu.addSeparator()
        self._autoconnect_action = conn_menu.addAction("Autoconnect")
        self._autoconnect_action.setCheckable(True)
        self._autoconnect_action.triggered.connect(self._toggle_autoconnect)
        self._reconnect_action = conn_menu.addAction("Reconnect on Disconnect")
        self._reconnect_action.setCheckable(True)
        self._reconnect_action.setEnabled(False)  # Display-only for M2
        conn_menu.addSeparator()
        _p = conn_menu.addAction("Connect to All Open Worlds")
        _p.setEnabled(False)

        # --- Input ---
        input_menu = mb.addMenu("&Input")
        _p = input_menu.addAction("Global Change...")
        _p.setEnabled(False)
        _p = input_menu.addAction("Discard Queued Commands")
        _p.setEnabled(False)

        # --- Display ---
        display_menu = mb.addMenu("&Display")
        display_menu.addAction("Activate Command Area", self._activate_command_area)
        display_menu.addSeparator()
        self._freeze_menu_action = display_menu.addAction(
            "Freeze Output", self._toggle_freeze, QKeySequence("Ctrl+P")
        )
        self._freeze_menu_action.setCheckable(True)
        display_menu.addAction("Clear Output", self._clear_output)
        display_menu.addAction("Clear Command History", self._clear_command_history)
        display_menu.addSeparator()
        _p = display_menu.addAction("Find...")
        _p.setShortcut(QKeySequence("Ctrl+F"))
        _p.setEnabled(False)
        _p = display_menu.addAction("Find Again")
        _p.setShortcut(QKeySequence("F3"))
        _p.setEnabled(False)
        _p = display_menu.addAction("Find Again Backwards")
        _p.setShortcut(QKeySequence("Shift+F3"))
        _p.setEnabled(False)
        display_menu.addSeparator()
        _p = display_menu.addAction("Goto Line...")
        _p.setEnabled(False)
        _p = display_menu.addAction("Goto Bookmark")
        _p.setEnabled(False)
        _p = display_menu.addAction("Bookmark Selection")
        _p.setEnabled(False)
        display_menu.addSeparator()
        self._echo_action = display_menu.addAction("Echo Commands")
        self._echo_action.setCheckable(True)
        self._echo_action.triggered.connect(self._toggle_echo)
        display_menu.addSeparator()
        _p = display_menu.addAction("Highlight Phrase...")
        _p.setEnabled(False)
        _p = display_menu.addAction("Recall Text...")
        _p.setEnabled(False)
        _p = display_menu.addAction("Text Attributes...")
        _p.setEnabled(False)

        # --- Game ---
        game_menu = mb.addMenu("&Game")
        configure_menu = game_menu.addMenu("Configure")
        configure_menu.addAction("World Properties...", self._show_world_properties)
        configure_menu.addSeparator()
        configure_menu.addAction("Triggers...", self._show_trigger_editor)
        configure_menu.addAction("Aliases...", self._show_alias_editor)
        configure_menu.addAction("Timers...", self._show_timer_editor)
        configure_menu.addAction("Macros...", self._show_macro_editor)
        configure_menu.addSeparator()
        _p = configure_menu.addAction("Variables...")
        _p.setEnabled(False)
        configure_menu.addSeparator()
        configure_menu.addAction("Logging...", self._show_world_properties_logging)
        configure_menu.addSeparator()
        _p = configure_menu.addAction("Scripting...")
        _p.setEnabled(False)
        _p = configure_menu.addAction("Plugins...")
        _p.setEnabled(False)
        game_menu.addSeparator()
        _p = game_menu.addAction("Command History...")
        _p.setEnabled(False)
        game_menu.addSeparator()
        _p = game_menu.addAction("Test Trigger...")
        _p.setEnabled(False)
        _p = game_menu.addAction("Test Alias...")
        _p.setEnabled(False)
        game_menu.addSeparator()
        _p = game_menu.addAction("Reload Script")
        _p.setEnabled(False)
        _p = game_menu.addAction("Edit Script...")
        _p.setEnabled(False)
        game_menu.addSeparator()
        _p = game_menu.addAction("Send to All Worlds")
        _p.setEnabled(False)
        game_menu.addAction("Reset All Timers", self._reset_all_timers)

        # --- Window ---
        window_menu = mb.addMenu("&Window")
        window_menu.addAction("Close All Worlds", self._close_all_worlds)
        window_menu.addSeparator()
        _p = window_menu.addAction("Notepad")
        _p.setEnabled(False)
        _p = window_menu.addAction("Close All Notepads")
        _p.setEnabled(False)

        # --- Help ---
        help_menu = mb.addMenu("&Help")
        help_menu.addAction("Help Contents", self._show_help, QKeySequence("Ctrl+F1"))
        help_menu.addSeparator()
        _p = help_menu.addAction("Documentation...")
        _p.setEnabled(False)
        _p = help_menu.addAction("Report Bug...")
        _p.setEnabled(False)
        help_menu.addSeparator()
        help_menu.addAction("About winterMUX", self._show_about)

    # === Session Management ===

    def _open_session(self, world_name: str, config: dict, host: str = "", port: int = 0) -> None:
        """Create a session and add it to the tab widget."""
        cfg_dir = self._config_manager.config_dir()
        session = Session(
            event_bus=self._event_bus,
            world_name=world_name,
            world_config=config,
            config_dir=cfg_dir,
        )

        display = config.get("display", {})
        font_family = display.get("font_family", "")
        font_size = display.get("font_size", 12)
        input_font_family = display.get("input_font_family", "")
        input_font_size = display.get("input_font_size", 0)

        palette = self._build_palette(display.get("colors", {}))
        default_fg = self._parse_rgb(display.get("default_fg"))
        default_bg = self._parse_rgb(display.get("default_bg"))

        slot = self._session_tabs.add_session(
            session,
            font_family=font_family,
            font_size=font_size,
            input_font_family=input_font_family,
            input_font_size=input_font_size,
            palette=palette,
            default_fg=default_fg,
            default_bg=default_bg,
        )
        if slot < 0:
            return

        # Show session tabs, hide placeholder
        self._placeholder.hide()
        self._central.setObjectName("")
        self._central.style().unpolish(self._central)
        self._central.style().polish(self._central)
        self._session_tabs.show()

        # Update status bar world name
        label = world_name or f"{host}:{port}"
        self._status_bar.set_world_name(session.session_id, label)

        # Sync menu checkboxes
        self._sync_session_ui(session)

        # Connect if host provided
        actual_host = host or config.get("host", "")
        actual_port = port or config.get("port", 23)
        if actual_host:
            self._run_async(session.connect(actual_host, actual_port))

    def _sync_session_ui(self, session: Session) -> None:
        """Sync menu/toolbar state to the active session."""
        self._echo_action.setChecked(session.command_echo)
        self._autoconnect_action.setChecked(session.auto_connect)
        self._log_menu_action.setChecked(session.is_logging)
        self._toolbar_log_action.setChecked(session.is_logging)

        ow = self._session_tabs.current_output_widget()
        frozen = ow.frozen if ow else False
        self._freeze_menu_action.setChecked(frozen)
        self._toolbar_freeze_action.setChecked(frozen)

    @staticmethod
    def _build_palette(color_overrides: dict) -> list[tuple[int, int, int]]:
        """Build a 16-color palette from ANSI defaults + config overrides."""
        from wintermux.parsing.ansi import ANSI_COLORS
        palette = list(ANSI_COLORS[:16])
        for key, rgb in color_overrides.items():
            try:
                idx = int(key)
                if (0 <= idx <= 15 and isinstance(rgb, list) and len(rgb) == 3
                        and all(isinstance(c, int) and 0 <= c <= 255 for c in rgb)):
                    palette[idx] = (rgb[0], rgb[1], rgb[2])
            except (ValueError, IndexError):
                pass
        return palette

    @staticmethod
    def _parse_rgb(value) -> tuple[int, int, int] | None:
        """Parse a [r, g, b] list from config into a tuple, or None."""
        if isinstance(value, list) and len(value) == 3:
            if all(isinstance(c, int) and 0 <= c <= 255 for c in value):
                return (value[0], value[1], value[2])
        return None

    def _apply_display_config(self, session: Session) -> None:
        """Reload display config from disk and apply to live widgets."""
        if not session.world_name:
            return
        config = self._config_manager.load_world_config(session.world_name)
        display = config.get("display", {})

        font_family = display.get("font_family", "")
        font_size = display.get("font_size", 12)
        input_font_family = display.get("input_font_family", "") or font_family
        input_font_size = display.get("input_font_size", 0)
        if input_font_size <= 0:
            input_font_size = font_size

        sid = session.session_id
        ow = self._session_tabs.output_widget_for_session(sid)
        if ow:
            ow.update_font(font_family, font_size)

        ci = self._session_tabs.command_input_for_session(sid)
        if ci:
            ci.update_font(input_font_family, input_font_size)

        # Update ANSI parser color palette for future lines
        color_overrides = display.get("colors", {})
        palette = self._build_palette(color_overrides)
        session.parser.update_colors(palette if color_overrides else None)

        # Update output widget palette and default colors for live recoloring
        if ow:
            ow.update_palette(palette)
            default_fg = self._parse_rgb(display.get("default_fg"))
            default_bg = self._parse_rgb(display.get("default_bg"))
            ow.update_default_colors(fg=default_fg, bg=default_bg)

    # === Menu Actions ===

    def _show_quick_connect(self) -> None:
        dlg = QuickConnectDialog(self._config_manager, self)
        if dlg.exec():
            host = dlg.get_host()
            port = dlg.get_port()
            world_name = dlg.get_world_name() or ""
            if world_name:
                config = self._config_manager.load_world_config(world_name)
            else:
                config = {"host": host, "port": port}
            self._open_session(world_name, config, host, port)

    def _show_new_world(self) -> None:
        dlg = WorldPropertiesDialog(self._config_manager, is_new=True, parent=self)
        if dlg.exec():
            name = dlg.get_world_name()
            config = dlg.get_config()
            self._open_session(name, config)

    def _show_open_world(self) -> None:
        dlg = WorldOpenDialog(self._config_manager, self)
        result = dlg.exec()
        if dlg.is_new_world_requested():
            self._show_new_world()
            return
        if result:
            name = dlg.get_selected_world()
            if name:
                config = self._config_manager.load_world_config(name)
                self._open_session(name, config)

    def _show_world_properties(self) -> None:
        session = self._session_tabs.current_session()
        if session is None:
            return
        config = self._config_manager.load_world_config(session.world_name) if session.world_name else {}
        dlg = WorldPropertiesDialog(
            self._config_manager,
            world_name=session.world_name,
            world_config=config,
            on_apply=lambda: self._apply_display_config(session),
            parent=self,
        )
        dlg.exec()
        self._apply_display_config(session)

    def _show_world_properties_logging(self) -> None:
        """Open World Properties with Logging tab selected."""
        session = self._session_tabs.current_session()
        if session is None:
            return
        config = self._config_manager.load_world_config(session.world_name) if session.world_name else {}
        dlg = WorldPropertiesDialog(
            self._config_manager,
            world_name=session.world_name,
            world_config=config,
            on_apply=lambda: self._apply_display_config(session),
            parent=self,
        )
        dlg.select_tab(1)  # Logging tab
        dlg.exec()
        self._apply_display_config(session)

    def _connect_active(self) -> None:
        session = self._session_tabs.current_session()
        if session is None:
            return
        host = session.host
        port = session.port
        if not host:
            # Try loading from config
            if session.world_name:
                cfg = self._config_manager.load_world_config(session.world_name)
                host = cfg.get("host", "")
                port = cfg.get("port", 23)
        if host:
            self._run_async(session.connect(host, port))

    def _disconnect(self) -> None:
        session = self._session_tabs.current_session()
        if session is None:
            return
        self._run_async(session.disconnect())

    def _close_current_world(self) -> None:
        session = self._session_tabs.current_session()
        if session is None:
            return
        self._run_async(session.disconnect())
        self._status_bar.remove_session(session.session_id)
        self._session_tabs.remove_session(session.session_id)
        if self._session_tabs.count() == 0:
            self._session_tabs.hide()
            self._placeholder.show()
            self._show_placeholder_bg()

    def _close_all_worlds(self) -> None:
        for slot in range(10):
            session = self._session_tabs.session_at_slot(slot)
            if session is not None:
                self._run_async(session.disconnect())
                self._status_bar.remove_session(session.session_id)
        self._session_tabs.cleanup_all()
        self._session_tabs.hide()
        self._placeholder.show()
        self._show_placeholder_bg()

    def _toggle_freeze(self) -> None:
        ow = self._session_tabs.current_output_widget()
        if ow is None:
            return
        ow.set_frozen(not ow.frozen)

    def _toggle_echo(self) -> None:
        session = self._session_tabs.current_session()
        if session is None:
            return
        session.command_echo = self._echo_action.isChecked()

    def _toggle_autoconnect(self) -> None:
        session = self._session_tabs.current_session()
        if session is None:
            return
        session.auto_connect = self._autoconnect_action.isChecked()

    def _toggle_log_session(self) -> None:
        session = self._session_tabs.current_session()
        if session is None:
            return
        session.toggle_logging()

    def _clear_output(self) -> None:
        ow = self._session_tabs.current_output_widget()
        if ow is not None:
            ow.clear_output()

    def _clear_command_history(self) -> None:
        session = self._session_tabs.current_session()
        if session is not None:
            session.history.clear()

    def _save_world_settings(self) -> None:
        session = self._session_tabs.current_session()
        if session is None or not session.world_name:
            return
        # Reload current config and save (preserves any runtime changes)
        config = self._config_manager.load_world_config(session.world_name)
        config["command_echo"] = session.command_echo
        config["auto_connect"] = session.auto_connect
        self._config_manager.save_world_config(session.world_name, config)

    def _activate_command_area(self) -> None:
        self._session_tabs.focus_input()

    def _copy_selection(self) -> None:
        ow = self._session_tabs.current_output_widget()
        if ow is not None:
            ow.copy_selection()

    def _paste_to_input(self) -> None:
        # QLineEdit handles Ctrl+V natively; this is a fallback
        self._session_tabs.focus_input()

    def _select_all(self) -> None:
        """Focus-aware Select All: input if focused, else output."""
        from wintermux.ui.command_input import CommandInput
        focused = self.focusWidget()
        if isinstance(focused, CommandInput):
            focused.selectAll()
        else:
            ow = self._session_tabs.current_output_widget()
            if ow is not None:
                ow.select_all()

    def _show_help(self) -> None:
        from wintermux.ui.help_dialog import HelpDialog
        dlg = HelpDialog(self)
        dlg.exec()

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            "About winterMUX",
            "winterMUX v0.1.0\n\n"
            "Cross-platform MUD client.\n"
            "Inspired by MUSHclient by Nick Gammon.\n\n"
            "Python 3.12+ / PySide6 (Qt 6)",
        )

    # === Automation Editors ===

    def _show_trigger_editor(self) -> None:
        session = self._session_tabs.current_session()
        if session is None:
            return
        from wintermux.ui.trigger_dialog import TriggerEditorDialog
        dlg = TriggerEditorDialog(session.trigger_engine.triggers, parent=self)
        if dlg.exec():
            triggers = dlg.get_triggers()
            session.trigger_engine.load(triggers)
            if session.world_name and self._config_manager:
                world_dir = self._config_manager.world_dir(session.world_name)
                auto_config.save_triggers(world_dir, session.trigger_engine.config_triggers())

    def _show_alias_editor(self) -> None:
        session = self._session_tabs.current_session()
        if session is None:
            return
        from wintermux.ui.alias_dialog import AliasEditorDialog
        dlg = AliasEditorDialog(session.alias_engine.aliases, parent=self)
        if dlg.exec():
            aliases = dlg.get_aliases()
            session.alias_engine.load(aliases)
            if session.world_name and self._config_manager:
                world_dir = self._config_manager.world_dir(session.world_name)
                auto_config.save_aliases(world_dir, session.alias_engine.config_aliases())

    def _show_timer_editor(self) -> None:
        session = self._session_tabs.current_session()
        if session is None:
            return
        from wintermux.ui.timer_dialog import TimerEditorDialog
        dlg = TimerEditorDialog(session.timer_scheduler.timers, parent=self)
        if dlg.exec():
            timers = dlg.get_timers()
            session.timer_scheduler.load(timers)
            session.timer_scheduler.start_all()
            if session.world_name and self._config_manager:
                world_dir = self._config_manager.world_dir(session.world_name)
                auto_config.save_timers(world_dir, session.timer_scheduler.config_timers())

    def _show_macro_editor(self) -> None:
        session = self._session_tabs.current_session()
        if session is None:
            return
        from wintermux.ui.macro_dialog import MacroEditorDialog
        dlg = MacroEditorDialog(session.macro_map.macros, parent=self)
        if dlg.exec():
            macros = dlg.get_macros()
            session.macro_map.load(macros)
            if session.world_name and self._config_manager:
                world_dir = self._config_manager.world_dir(session.world_name)
                auto_config.save_macros(world_dir, session.macro_map.macros)

    def _reset_all_timers(self) -> None:
        session = self._session_tabs.current_session()
        if session is not None:
            session.timer_scheduler.reset_all()

    # === Tab context menu ===

    def _on_tab_context_menu(self, slot: int, action: str) -> None:
        session = self._session_tabs.session_at_slot(slot)
        if session is None:
            return
        if action == "properties":
            config = self._config_manager.load_world_config(session.world_name) if session.world_name else {}
            dlg = WorldPropertiesDialog(
                self._config_manager,
                world_name=session.world_name,
                world_config=config,
                on_apply=lambda: self._apply_display_config(session),
                parent=self,
            )
            dlg.exec()
            self._apply_display_config(session)
        elif action == "disconnect":
            self._run_async(session.disconnect())
        elif action == "close":
            self._run_async(session.disconnect())
            self._status_bar.remove_session(session.session_id)
            self._session_tabs.remove_session(session.session_id)
            if self._session_tabs.count() == 0:
                self._session_tabs.hide()
                self._placeholder.show()
                self._show_placeholder_bg()

    # === Event handlers for toolbar/menu sync ===

    def _on_freeze_changed(self, event: FreezeStateChanged) -> None:
        session = self._session_tabs.current_session()
        if session and event.session_id == session.session_id:
            self._freeze_menu_action.setChecked(event.frozen)
            self._toolbar_freeze_action.setChecked(event.frozen)

    def _on_logging_changed(self, event: LoggingStateChanged) -> None:
        session = self._session_tabs.current_session()
        if session and event.session_id == session.session_id:
            self._log_menu_action.setChecked(event.active)
            self._toolbar_log_action.setChecked(event.active)

    # === Tab switch sync ===

    def _on_current_tab_changed(self, slot: int) -> None:
        session = self._session_tabs.current_session()
        if session:
            self._sync_session_ui(session)

    # === Window events ===

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # Update NAWS for active session
        session = self._session_tabs.current_session()
        ow = self._session_tabs.current_output_widget()
        if session and ow:
            cols = ow.viewport_cols()
            rows = ow.viewport_rows()
            session.update_window_size(cols, rows)

    def closeEvent(self, event) -> None:
        self._close_all_worlds()
        super().closeEvent(event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # Wire status bar freeze callback (idempotent)
        self._status_bar.set_freeze_callback(self._toggle_freeze)

    # === Frameless window support ===

    def _resize_margin(self) -> int:
        return max(5, int(5 * self.devicePixelRatioF()))

    def _hit_test_edge(self, pos) -> tuple[Qt.Edge | None, Qt.CursorShape | None]:
        """Return (edges, cursor) for resize hit-testing at *pos*."""
        x, y = pos.x(), pos.y()
        w, h = self.width(), self.height()
        m = self._resize_margin()
        left = x < m
        right = x >= w - m
        top = y < m
        bottom = y >= h - m
        if not (left or right or top or bottom):
            return None, None
        edges = None
        for flag, active in [
            (Qt.Edge.LeftEdge, left),
            (Qt.Edge.RightEdge, right),
            (Qt.Edge.TopEdge, top),
            (Qt.Edge.BottomEdge, bottom),
        ]:
            if active:
                edges = flag if edges is None else edges | flag
        if (left and top) or (right and bottom):
            cursor = Qt.CursorShape.SizeFDiagCursor
        elif (right and top) or (left and bottom):
            cursor = Qt.CursorShape.SizeBDiagCursor
        elif left or right:
            cursor = Qt.CursorShape.SizeHorCursor
        else:
            cursor = Qt.CursorShape.SizeVerCursor
        return edges, cursor

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.Type.WindowStateChange:
            if self.isMaximized():
                self._outer_layout.setContentsMargins(0, 0, 0, 0)
            else:
                m = self._resize_margin()
                self._outer_layout.setContentsMargins(m, m, m, m)
        super().changeEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            edges, _ = self._hit_test_edge(event.position())
            if edges is not None:
                wh = self.windowHandle()
                if wh and wh.startSystemResize(edges):
                    return
                # Fallback: manual resize
                self._resize_active_edges = edges
                self._resize_start_pos = event.globalPosition().toPoint()
                self._resize_start_geom = self.geometry()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._resize_active_edges is not None and self._resize_start_pos is not None:
            _do_manual_resize(
                self, event.globalPosition().toPoint(),
                self._resize_active_edges,
                self._resize_start_pos,
                self._resize_start_geom,
            )
            event.accept()
            return
        edges, cursor = self._hit_test_edge(event.position())
        if cursor is not None:
            self.setCursor(cursor)
            event.accept()
            return
        self.unsetCursor()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._resize_active_edges = None
            self._resize_start_pos = None
            self._resize_start_geom = None
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        try:
            p.fillRect(self.rect(), theme.BG.qcolor)
            p.setPen(QPen(theme.BORDER.qcolor, 1))
            p.drawRect(0, 0, self.width() - 1, self.height() - 1)
        finally:
            p.end()
