"""World dialogs — WorldPropertiesDialog, QuickConnectDialog, WorldOpenDialog.

Per ui-design.md Components 8, 9, 10.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QResizeEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFontComboBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from wintermux.core.config import ConfigManager, DEFAULT_WORLD_CONFIG, validate_world_name


class _VScrollArea(QScrollArea):
    """QScrollArea that only scrolls vertically."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def resizeEvent(self, event: QResizeEvent) -> None:
        if self.widget():
            self.widget().setFixedWidth(self.viewport().width())
        super().resizeEvent(event)


from wintermux.core.credentials import get_password, set_password, KEYRING_SENTINEL
from wintermux.parsing.ansi import ANSI_COLORS
from wintermux.ui import theme
from wintermux.ui.list_editor_base import FramelessDialog, TitledListPanel

_COLOR_NAMES = [
    "Black", "Red", "Green", "Yellow", "Blue", "Magenta", "Cyan", "White",
    "Bright Black", "Bright Red", "Bright Green", "Bright Yellow",
    "Bright Blue", "Bright Magenta", "Bright Cyan", "Bright White",
]
_COLOR_ABBREVS = ["Blk", "Red", "Grn", "Yel", "Blu", "Mag", "Cyn", "Wht"]


class WorldPropertiesDialog(FramelessDialog):
    """Tabbed world configuration dialog with Connection, Logging, Display tabs."""

    def __init__(
        self,
        config_manager: ConfigManager,
        world_name: str = "",
        world_config: dict | None = None,
        is_new: bool = False,
        on_apply: "Callable[[], None] | None" = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._config_manager = config_manager
        self._world_name = world_name
        self._is_new = is_new
        self._on_apply_callback = on_apply
        self._config = world_config or dict(DEFAULT_WORLD_CONFIG)

        self.setWindowTitle("World Properties" if not is_new else "New World")
        self.setMinimumSize(480, 500)

        layout = self.card_layout()

        # Tab widget
        self._tabs = QTabWidget()
        layout.addWidget(self._tabs)

        self._build_connection_tab()
        self._build_logging_tab()
        self._build_display_tab()

        # Error label
        self._error_label = QLabel("")
        self._error_label.setStyleSheet(theme.ERROR_CSS)
        layout.addWidget(self._error_label)

        # Buttons
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Apply
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self._on_apply)
        layout.addWidget(buttons)

        self._load_values()

    def _build_connection_tab(self) -> None:
        scroll = _VScrollArea()
        tab = QWidget()
        form = QFormLayout(tab)
        form.setVerticalSpacing(12)

        self._name_edit = QLineEdit()
        if not self._is_new:
            self._name_edit.setReadOnly(True)
        form.addRow("World Name:", self._name_edit)

        self._host_edit = QLineEdit()
        form.addRow("Host:", self._host_edit)

        self._port_spin = QSpinBox()
        self._port_spin.setRange(1, 65535)
        form.addRow("Port:", self._port_spin)

        self._ssl_check = QCheckBox("SSL/TLS")
        self._ssl_check.setEnabled(False)  # Placeholder for M5
        form.addRow("", self._ssl_check)

        # Separator
        form.addRow(QLabel(""))

        self._auto_connect_check = QCheckBox("Auto-connect on open")
        form.addRow("", self._auto_connect_check)

        self._auto_login_check = QCheckBox("Auto-login")
        self._auto_login_check.toggled.connect(self._on_auto_login_toggled)
        form.addRow("", self._auto_login_check)

        self._username_edit = QLineEdit()
        self._username_edit.setEnabled(False)
        form.addRow("Username:", self._username_edit)

        self._password_edit = QLineEdit()
        self._password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._password_edit.setEnabled(False)
        form.addRow("Password:", self._password_edit)

        form.addRow(QLabel(""))

        self._encoding_combo = QComboBox()
        self._encoding_combo.addItems(["utf-8", "latin-1"])
        form.addRow("Encoding:", self._encoding_combo)

        self._separator_edit = QLineEdit()
        self._separator_edit.setMaximumWidth(60)
        form.addRow("Command separator:", self._separator_edit)

        self._echo_check = QCheckBox("Echo commands")
        form.addRow("", self._echo_check)

        form.addRow(QLabel(""))

        self._reconnect_check = QCheckBox("Reconnect on disconnect")
        form.addRow("", self._reconnect_check)

        self._reconnect_delay_spin = QSpinBox()
        self._reconnect_delay_spin.setRange(1, 300)
        form.addRow("Reconnect delay (sec):", self._reconnect_delay_spin)

        self._reconnect_max_spin = QSpinBox()
        self._reconnect_max_spin.setRange(0, 100)
        form.addRow("Max attempts (0=unlimited):", self._reconnect_max_spin)

        self._backoff_spin = QDoubleSpinBox()
        self._backoff_spin.setRange(1.0, 5.0)
        self._backoff_spin.setSingleStep(0.1)
        form.addRow("Backoff multiplier:", self._backoff_spin)

        scroll.setWidget(tab)
        self._tabs.addTab(scroll, "Connection")

    def _build_logging_tab(self) -> None:
        tab = QWidget()
        form = QFormLayout(tab)
        form.setVerticalSpacing(12)

        self._log_enabled_check = QCheckBox("Enable auto-log on connect")
        form.addRow("", self._log_enabled_check)

        log_dir_layout = QHBoxLayout()
        self._log_dir_edit = QLineEdit()
        self._log_dir_edit.setPlaceholderText("Default: $CONFIG/worlds/{name}/logs/")
        log_dir_browse = QPushButton("Browse...")
        log_dir_browse.clicked.connect(self._browse_log_dir)
        log_dir_layout.addWidget(self._log_dir_edit)
        log_dir_layout.addWidget(log_dir_browse)
        form.addRow("Log directory:", log_dir_layout)

        form.addRow(QLabel(""))

        self._log_timestamps_check = QCheckBox("Include timestamps")
        form.addRow("", self._log_timestamps_check)

        self._log_append_check = QCheckBox("Append to existing log")
        form.addRow("", self._log_append_check)

        self._tabs.addTab(tab, "Logging")

    def _build_display_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)

        # Output font
        output_group = QGroupBox("Output Font")
        output_form = QFormLayout(output_group)
        output_form.setVerticalSpacing(12)
        self._output_font_combo = QFontComboBox()
        self._output_font_combo.setFontFilters(QFontComboBox.FontFilter.MonospacedFonts)
        output_form.addRow("Family:", self._output_font_combo)
        self._output_font_size_spin = QSpinBox()
        self._output_font_size_spin.setRange(6, 72)
        output_form.addRow("Size:", self._output_font_size_spin)
        layout.addWidget(output_group)

        # Input font
        input_group = QGroupBox("Input Font")
        input_form = QFormLayout(input_group)
        input_form.setVerticalSpacing(12)
        self._input_font_combo = QFontComboBox()
        self._input_font_combo.setFontFilters(QFontComboBox.FontFilter.MonospacedFonts)
        input_form.addRow("Family:", self._input_font_combo)
        self._input_font_size_spin = QSpinBox()
        self._input_font_size_spin.setRange(0, 72)
        self._input_font_size_spin.setSpecialValueText("Same as output")
        input_form.addRow("Size (0 = same as output):", self._input_font_size_spin)
        layout.addWidget(input_group)

        # Color palette
        color_group = QGroupBox("Color Palette (16 ANSI colors)")
        color_grid = QGridLayout(color_group)
        color_grid.setSpacing(2)
        self._color_buttons: list[QPushButton] = []
        self._color_values: list[tuple[int, int, int]] = list(ANSI_COLORS[:16])

        # Row 0: standard color buttons (0-7)
        # Row 1: labels for standard
        # Row 2: bright color buttons (8-15)
        # Row 3: labels for bright
        for i in range(16):
            is_bright = i >= 8
            btn_row = 2 if is_bright else 0
            col = i % 8
            btn = QPushButton()
            btn.setFixedSize(24, 24)
            btn.setToolTip(f"{_COLOR_NAMES[i]} (right-click to reset)")
            btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            btn.customContextMenuRequested.connect(
                lambda pos, idx=i: self._reset_color(idx)
            )
            btn.clicked.connect(lambda checked=False, idx=i: self._pick_color(idx))
            color_grid.addWidget(btn, btn_row, col)
            self._color_buttons.append(btn)

        # Labels below each row of buttons
        for col, abbrev in enumerate(_COLOR_ABBREVS):
            for label_row in (1, 3):
                lbl = QLabel(abbrev)
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl.setStyleSheet(f"font-size: 9px; color: {theme.FG_DIM.hex}; border: none;")
                color_grid.addWidget(lbl, label_row, col)

        # Reset All button
        reset_all_btn = QPushButton("Reset All Colors")
        reset_all_btn.clicked.connect(self._reset_all_colors)
        color_grid.addWidget(reset_all_btn, 4, 0, 1, 8)

        layout.addWidget(color_group)

        # Default text / background colors
        from wintermux.core.palette import DEFAULT_FG, DEFAULT_BG
        defaults_group = QGroupBox("Default Colors")
        defaults_layout = QHBoxLayout(defaults_group)

        self._default_fg_value: tuple[int, int, int] = DEFAULT_FG
        self._default_bg_value: tuple[int, int, int] = DEFAULT_BG

        self._default_fg_btn = QPushButton()
        self._default_fg_btn.setFixedSize(24, 24)
        self._default_fg_btn.setToolTip("Default text color (right-click to reset)")
        self._default_fg_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._default_fg_btn.customContextMenuRequested.connect(self._reset_default_fg)
        self._default_fg_btn.clicked.connect(self._pick_default_fg)
        defaults_layout.addWidget(QLabel("Text:"))
        defaults_layout.addWidget(self._default_fg_btn)

        defaults_layout.addSpacing(16)

        self._default_bg_btn = QPushButton()
        self._default_bg_btn.setFixedSize(24, 24)
        self._default_bg_btn.setToolTip("Default background color (right-click to reset)")
        self._default_bg_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._default_bg_btn.customContextMenuRequested.connect(self._reset_default_bg)
        self._default_bg_btn.clicked.connect(self._pick_default_bg)
        defaults_layout.addWidget(QLabel("Background:"))
        defaults_layout.addWidget(self._default_bg_btn)

        defaults_layout.addStretch()
        layout.addWidget(defaults_group)

        layout.addStretch()
        self._tabs.addTab(tab, "Display")

    def _load_values(self) -> None:
        cfg = self._config
        self._name_edit.setText(self._world_name)
        self._host_edit.setText(cfg.get("host", ""))
        self._port_spin.setValue(cfg.get("port", 23))
        self._auto_connect_check.setChecked(cfg.get("auto_connect", False))
        self._auto_login_check.setChecked(cfg.get("auto_login", False))
        self._username_edit.setText(cfg.get("username", ""))

        # Password: show actual password if available
        pw = cfg.get("password", "")
        if pw == KEYRING_SENTINEL and self._world_name:
            pw = get_password(self._world_name, pw)
        self._password_edit.setText(pw)

        self._encoding_combo.setCurrentText(cfg.get("encoding", "utf-8"))
        self._separator_edit.setText(cfg.get("command_separator", ";"))
        self._echo_check.setChecked(cfg.get("command_echo", False))

        rc = cfg.get("reconnect", {})
        self._reconnect_check.setChecked(rc.get("enabled", False))
        self._reconnect_delay_spin.setValue(rc.get("delay_seconds", 5))
        self._reconnect_max_spin.setValue(rc.get("max_attempts", 10))
        self._backoff_spin.setValue(rc.get("backoff_multiplier", 1.5))

        lc = cfg.get("log", {})
        self._log_enabled_check.setChecked(lc.get("enabled", False))
        self._log_dir_edit.setText(lc.get("directory", ""))
        self._log_timestamps_check.setChecked(lc.get("timestamps", True))
        self._log_append_check.setChecked(lc.get("append", True))

        dc = cfg.get("display", {})
        if dc.get("font_family"):
            self._output_font_combo.setCurrentText(dc["font_family"])
        self._output_font_size_spin.setValue(dc.get("font_size", 12))
        if dc.get("input_font_family"):
            self._input_font_combo.setCurrentText(dc["input_font_family"])
        self._input_font_size_spin.setValue(dc.get("input_font_size", 0))

        # Load color overrides
        colors = dc.get("colors", {})
        for key, rgb in colors.items():
            try:
                idx = int(key)
                if 0 <= idx < 16 and isinstance(rgb, list) and len(rgb) == 3:
                    self._color_values[idx] = (rgb[0], rgb[1], rgb[2])
            except (ValueError, IndexError):
                pass
        self._update_color_buttons()

        # Load default fg/bg overrides
        from wintermux.core.palette import DEFAULT_FG, DEFAULT_BG
        dfg = dc.get("default_fg")
        if isinstance(dfg, list) and len(dfg) == 3:
            self._default_fg_value = (dfg[0], dfg[1], dfg[2])
        else:
            self._default_fg_value = DEFAULT_FG
        dbg = dc.get("default_bg")
        if isinstance(dbg, list) and len(dbg) == 3:
            self._default_bg_value = (dbg[0], dbg[1], dbg[2])
        else:
            self._default_bg_value = DEFAULT_BG
        self._update_default_color_buttons()

    def _update_default_color_buttons(self) -> None:
        r, g, b = self._default_fg_value
        self._default_fg_btn.setStyleSheet(
            f"background-color: rgb({r},{g},{b});"
            f" {theme.COLOR_BUTTON_BORDER_CSS}"
        )
        r, g, b = self._default_bg_value
        self._default_bg_btn.setStyleSheet(
            f"background-color: rgb({r},{g},{b});"
            f" {theme.COLOR_BUTTON_BORDER_CSS}"
        )

    def _update_color_buttons(self) -> None:
        for i, (r, g, b) in enumerate(self._color_values):
            self._color_buttons[i].setStyleSheet(
                f"background-color: rgb({r},{g},{b});"
                f" {theme.COLOR_BUTTON_BORDER_CSS}"
            )

    def _pick_color(self, idx: int) -> None:
        r, g, b = self._color_values[idx]
        color = QColorDialog.getColor(QColor(r, g, b), self, _COLOR_NAMES[idx])
        if color.isValid():
            self._color_values[idx] = (color.red(), color.green(), color.blue())
            self._update_color_buttons()

    def _reset_color(self, idx: int) -> None:
        """Reset a single color to its ANSI default."""
        self._color_values[idx] = ANSI_COLORS[idx]
        self._update_color_buttons()

    def _reset_all_colors(self) -> None:
        """Reset all 16 colors to ANSI defaults."""
        self._color_values = list(ANSI_COLORS[:16])
        self._update_color_buttons()

    def _pick_default_fg(self) -> None:
        r, g, b = self._default_fg_value
        color = QColorDialog.getColor(QColor(r, g, b), self, "Default Text Color")
        if color.isValid():
            self._default_fg_value = (color.red(), color.green(), color.blue())
            self._update_default_color_buttons()

    def _pick_default_bg(self) -> None:
        r, g, b = self._default_bg_value
        color = QColorDialog.getColor(QColor(r, g, b), self, "Default Background Color")
        if color.isValid():
            self._default_bg_value = (color.red(), color.green(), color.blue())
            self._update_default_color_buttons()

    def _reset_default_fg(self) -> None:
        from wintermux.core.palette import DEFAULT_FG
        self._default_fg_value = DEFAULT_FG
        self._update_default_color_buttons()

    def _reset_default_bg(self) -> None:
        from wintermux.core.palette import DEFAULT_BG
        self._default_bg_value = DEFAULT_BG
        self._update_default_color_buttons()

    def _on_auto_login_toggled(self, checked: bool) -> None:
        self._username_edit.setEnabled(checked)
        self._password_edit.setEnabled(checked)

    def _browse_log_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select Log Directory")
        if path:
            self._log_dir_edit.setText(path)

    def _collect_config(self) -> dict | None:
        """Collect form values into a config dict. Returns None on validation error."""
        name = self._name_edit.text().strip()
        if self._is_new:
            try:
                name = validate_world_name(name)
            except ValueError as e:
                self._error_label.setText(str(e))
                return None

        host = self._host_edit.text().strip()

        # Build color dict (only overrides)
        colors = {}
        for i in range(16):
            if self._color_values[i] != ANSI_COLORS[i]:
                colors[str(i)] = list(self._color_values[i])

        # Handle password via keyring
        password_value = self._password_edit.text()
        if password_value and self._world_name:
            password_value = set_password(self._world_name or name, password_value)
        elif password_value and not self._world_name:
            # New world — store via keyring after world name is known
            password_value = set_password(name, password_value)

        config = {
            "version": 1,
            "host": host,
            "port": self._port_spin.value(),
            "auto_connect": self._auto_connect_check.isChecked(),
            "auto_login": self._auto_login_check.isChecked(),
            "username": self._username_edit.text(),
            "password": password_value,
            "encoding": self._encoding_combo.currentText(),
            "command_separator": self._separator_edit.text(),
            "command_echo": self._echo_check.isChecked(),
            "reconnect": {
                "enabled": self._reconnect_check.isChecked(),
                "delay_seconds": self._reconnect_delay_spin.value(),
                "max_attempts": self._reconnect_max_spin.value(),
                "backoff_multiplier": self._backoff_spin.value(),
            },
            "log": {
                "enabled": self._log_enabled_check.isChecked(),
                "directory": self._log_dir_edit.text(),
                "timestamps": self._log_timestamps_check.isChecked(),
                "append": self._log_append_check.isChecked(),
            },
            "display": {
                "font_family": self._output_font_combo.currentText(),
                "font_size": self._output_font_size_spin.value(),
                "input_font_family": self._input_font_combo.currentText(),
                "input_font_size": self._input_font_size_spin.value(),
                "colors": colors,
                "default_fg": list(self._default_fg_value),
                "default_bg": list(self._default_bg_value),
            },
        }
        return config

    def _on_apply(self) -> None:
        config = self._collect_config()
        if config is None:
            return
        name = self._name_edit.text().strip()
        self._config_manager.save_world_config(name, config)
        self._config = config
        self._world_name = name
        self._error_label.setText("")
        if self._on_apply_callback is not None:
            self._on_apply_callback()

    def _on_accept(self) -> None:
        config = self._collect_config()
        if config is None:
            return
        name = self._name_edit.text().strip()
        self._config_manager.save_world_config(name, config)
        self._config = config
        self._world_name = name
        self.accept()

    def get_world_name(self) -> str:
        return self._name_edit.text().strip()

    def get_config(self) -> dict:
        return self._config

    def select_tab(self, index: int) -> None:
        """Select a tab by index (0=Connection, 1=Logging, 2=Display)."""
        self._tabs.setCurrentIndex(index)


class QuickConnectDialog(FramelessDialog):
    """Fast ad-hoc connection dialog."""

    def __init__(self, config_manager: ConfigManager, parent=None) -> None:
        super().__init__(parent)
        self._config_manager = config_manager
        self.setWindowTitle("Quick Connect")
        self.setMinimumWidth(320)

        layout = self.card_layout()
        form = QFormLayout()
        form.setVerticalSpacing(12)

        self._host_edit = QLineEdit()
        self._host_edit.setPlaceholderText("e.g. aardmud.org")
        form.addRow("Host:", self._host_edit)

        self._port_spin = QSpinBox()
        self._port_spin.setRange(1, 65535)
        self._port_spin.setValue(23)
        form.addRow("Port:", self._port_spin)

        self._save_check = QCheckBox("Save as World")
        form.addRow("", self._save_check)

        self._name_edit = QLineEdit()
        self._name_edit.setEnabled(False)
        self._save_check.toggled.connect(self._name_edit.setEnabled)
        form.addRow("World Name:", self._name_edit)

        layout.addLayout(form)

        self._error_label = QLabel("")
        self._error_label.setStyleSheet(theme.ERROR_CSS)
        layout.addWidget(self._error_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_accept(self) -> None:
        host = self._host_edit.text().strip()
        if not host:
            self._error_label.setText("Host is required")
            return

        if self._save_check.isChecked():
            name = self._name_edit.text().strip()
            try:
                name = validate_world_name(name)
            except ValueError as e:
                self._error_label.setText(str(e))
                return
            config = dict(DEFAULT_WORLD_CONFIG)
            config["host"] = host
            config["port"] = self._port_spin.value()
            self._config_manager.save_world_config(name, config)

        self.accept()

    def get_host(self) -> str:
        return self._host_edit.text().strip()

    def get_port(self) -> int:
        return self._port_spin.value()

    def get_world_name(self) -> str | None:
        if self._save_check.isChecked():
            return self._name_edit.text().strip()
        return None


class WorldOpenDialog(FramelessDialog):
    """Browse and open saved worlds."""

    def __init__(self, config_manager: ConfigManager, parent=None) -> None:
        super().__init__(parent)
        self._config_manager = config_manager
        self.setWindowTitle("Open World")
        self.setMinimumSize(350, 300)

        layout = self.card_layout()

        panel = TitledListPanel("Worlds")
        self._list = QListWidget()
        self._list.itemDoubleClicked.connect(lambda: self.accept())
        panel.content_layout().addWidget(self._list)

        footer = QWidget()
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(2, 0, 2, 0)
        footer_layout.setSpacing(4)
        new_btn = QPushButton("\u2795")
        new_btn.setToolTip("New World...")
        new_btn.clicked.connect(self._on_new_world)
        remove_btn = QPushButton("\u2796")
        remove_btn.setToolTip("Delete World")
        remove_btn.clicked.connect(self._remove_world)
        footer_layout.addWidget(new_btn)
        footer_layout.addWidget(remove_btn)
        panel.set_footer(footer)

        layout.addWidget(panel)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Open | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._new_world_requested = False
        self._populate()

    def _populate(self) -> None:
        self._list.clear()
        for name in self._config_manager.list_worlds():
            cfg = self._config_manager.load_world_config(name)
            host = cfg.get("host", "")
            port = cfg.get("port", 23)
            label = f"{name}  ({host}:{port})" if host else name
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, name)
            self._list.addItem(item)

    def _remove_world(self) -> None:
        item = self._list.currentItem()
        if item is None:
            return
        name = item.data(Qt.ItemDataRole.UserRole)
        from PySide6.QtWidgets import QMessageBox
        reply = QMessageBox.question(
            self, "Delete World",
            f"Delete world \"{name}\" and all its configuration?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._config_manager.delete_world(name)
            self._populate()

    def _on_new_world(self) -> None:
        self._new_world_requested = True
        self.reject()

    def is_new_world_requested(self) -> bool:
        return self._new_world_requested

    def get_selected_world(self) -> str | None:
        item = self._list.currentItem()
        if item is None:
            return None
        return item.data(Qt.ItemDataRole.UserRole)
