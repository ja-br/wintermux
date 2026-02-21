"""Application entry point — create QApplication and show MainWindow."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication
import PySide6.QtAsyncio as QtAsyncio

from wintermux.core.config import ConfigManager
from wintermux.core.event_bus import EventBus
from wintermux.ui.main_window import MainWindow
from wintermux.ui.theme import GLOBAL_QSS


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyleSheet(GLOBAL_QSS)
    event_bus = EventBus()
    config_manager = ConfigManager()
    window = MainWindow(event_bus, config_manager)
    window.show()
    QtAsyncio.run(handle_sigint=True)


if __name__ == "__main__":
    main()
