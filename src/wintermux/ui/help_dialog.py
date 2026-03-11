"""HelpDialog — built-in help system with topic list and content viewer."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialogButtonBox,
    QHBoxLayout,
    QListWidget,
    QTextBrowser,
    QWidget,
)

from wintermux.ui import theme
from wintermux.ui.help_content import TOPICS
from wintermux.ui.list_editor_base import FramelessDialog, TitledListPanel


class HelpDialog(FramelessDialog):
    """Read-only help dialog with topic list on the left, content on the right."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Help Contents")
        self.setMinimumSize(700, 500)

        layout = self.card_layout()

        body = QHBoxLayout()
        layout.addLayout(body, 1)

        # Left panel — topic list
        left = TitledListPanel("Topics")
        left.setFixedWidth(200)
        self._topic_list = QListWidget()
        left.content_layout().addWidget(self._topic_list)
        body.addWidget(left)

        # Right panel — content browser
        self._browser = QTextBrowser()
        self._browser.setStyleSheet(theme.TEXT_BROWSER_CSS)
        body.addWidget(self._browser, 1)

        # Populate topics
        for topic in TOPICS:
            self._topic_list.addItem(topic.title)

        self._topic_list.currentRowChanged.connect(self._on_topic_changed)

        # Close button
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        # Select first topic
        if TOPICS:
            self._topic_list.setCurrentRow(0)

    def _on_topic_changed(self, row: int) -> None:
        if 0 <= row < len(TOPICS):
            self._browser.setHtml(TOPICS[row].content)
