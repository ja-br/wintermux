"""Toolbar — single QToolBar with text action buttons + WorldTabBar.

Per ui-design.md Component 3. Non-movable. Text-only buttons (no icons)
for TUI aesthetic matching Bagels reference. Session tabs on the right.
"""

from __future__ import annotations

from typing import NamedTuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMainWindow, QToolBar, QWidget

from wintermux.ui.session_tab_widget import WorldTabBar


class ToolbarResult(NamedTuple):
    """Return value from create_toolbar — no private attribute mutation."""

    toolbar: QToolBar
    freeze_action: QAction
    log_action: QAction


def create_toolbar(main_window: QMainWindow, tab_bar: WorldTabBar) -> ToolbarResult:
    """Create and populate the main toolbar. Returns ToolbarResult."""
    toolbar = QToolBar("Main")
    toolbar.setMovable(False)
    toolbar.setFloatable(False)
    toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
    main_window.addToolBar(toolbar)

    # File group
    new_action = toolbar.addAction("New World")
    new_action.setToolTip("New World...")
    new_action.triggered.connect(main_window._show_new_world)

    open_action = toolbar.addAction("Open World")
    open_action.setToolTip("Open World...")
    open_action.triggered.connect(main_window._show_open_world)

    toolbar.addSeparator()

    # Connection group
    qc_action = toolbar.addAction("Quick Connect")
    qc_action.setToolTip("Quick Connect...")
    qc_action.triggered.connect(main_window._show_quick_connect)

    conn_action = toolbar.addAction("Connect")
    conn_action.setToolTip("Connect")
    conn_action.triggered.connect(main_window._connect_active)

    disc_action = toolbar.addAction("Disconnect")
    disc_action.setToolTip("Disconnect")
    disc_action.triggered.connect(main_window._disconnect)

    toolbar.addSeparator()

    # Configure group
    props_action = toolbar.addAction("Properties")
    props_action.setToolTip("World Properties...")
    props_action.triggered.connect(main_window._show_world_properties)

    toolbar.addSeparator()

    # Automation group
    trig_action = toolbar.addAction("Triggers")
    trig_action.setToolTip("Triggers...")
    trig_action.triggered.connect(main_window._show_trigger_editor)

    alias_action = toolbar.addAction("Aliases")
    alias_action.setToolTip("Aliases...")
    alias_action.triggered.connect(main_window._show_alias_editor)

    timer_action = toolbar.addAction("Timers")
    timer_action.setToolTip("Timers...")
    timer_action.triggered.connect(main_window._show_timer_editor)

    macro_action = toolbar.addAction("Macros")
    macro_action.setToolTip("Macros...")
    macro_action.triggered.connect(main_window._show_macro_editor)

    toolbar.addSeparator()

    # Display group
    freeze_action = toolbar.addAction("Freeze")
    freeze_action.setToolTip("Freeze Output")
    freeze_action.setCheckable(True)
    freeze_action.triggered.connect(main_window._toggle_freeze)

    copy_action = toolbar.addAction("Copy")
    copy_action.setToolTip("Copy Selection")
    copy_action.triggered.connect(main_window._copy_selection)

    toolbar.addSeparator()

    # Logging group
    log_action = toolbar.addAction("Log")
    log_action.setToolTip("Log Session")
    log_action.setCheckable(True)
    log_action.triggered.connect(main_window._toggle_log_session)

    toolbar.addSeparator()

    # Help (M5 placeholder)
    help_action = toolbar.addAction("Help")
    help_action.setToolTip("Help")
    help_action.setEnabled(False)

    # Spacer pushes WorldTabBar to the right
    spacer = QWidget()
    from PySide6.QtWidgets import QSizePolicy
    spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    toolbar.addWidget(spacer)

    # WorldTabBar on the right
    toolbar.addWidget(tab_bar)

    return ToolbarResult(toolbar=toolbar, freeze_action=freeze_action, log_action=log_action)
