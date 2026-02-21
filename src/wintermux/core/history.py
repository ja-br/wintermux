"""CommandHistory — in-memory command history with navigation and persistence."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

MAX_HISTORY = 5_000


class CommandHistory:
    """Navigable command history with duplicate skipping."""

    def __init__(self, maxlen: int = MAX_HISTORY) -> None:
        self._entries: list[str] = []
        self._maxlen = maxlen
        self._position: int = -1
        self._saved_input: str = ""

    def __len__(self) -> int:
        return len(self._entries)

    def add(self, command: str) -> None:
        """Add a command. Skips empty strings and consecutive duplicates."""
        if not command:
            return
        if self._entries and self._entries[-1] == command:
            return
        self._entries.append(command)
        if len(self._entries) > self._maxlen:
            self._entries.pop(0)
        self._reset_navigation()

    def navigate_up(self, current_input: str) -> str:
        """Move up in history. Saves current input on first navigation."""
        if not self._entries:
            return current_input

        if self._position == -1:
            # First press: save what user has typed, go to end of history
            self._saved_input = current_input
            self._position = len(self._entries) - 1
        elif self._position > 0:
            self._position -= 1
        else:
            # Already at oldest entry
            return self._entries[0]

        return self._entries[self._position]

    def navigate_down(self, current_input: str) -> str:
        """Move down in history. Restores saved input at bottom."""
        if self._position == -1:
            return current_input

        if self._position < len(self._entries) - 1:
            self._position += 1
            return self._entries[self._position]
        else:
            # Past end of history: restore saved input
            saved = self._saved_input
            self._reset_navigation()
            return saved

    def save(self, path: Path) -> None:
        """Atomically persist history to JSON file."""
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"version": 1, "entries": self._entries}
        tmp_path = path.with_suffix(".tmp")
        try:
            tmp_path.write_text(
                json.dumps(data, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            os.replace(tmp_path, path)
        except OSError:
            logger.warning("Failed to save history to %s", path)

    def load(self, path: Path) -> None:
        """Load history from JSON file. Gracefully handles missing/corrupt files."""
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (json.JSONDecodeError, UnicodeDecodeError, OSError):
            logger.warning("Failed to load history from %s, starting fresh", path)
            return

        if not isinstance(data, dict) or "entries" not in data:
            return

        entries = data["entries"]
        if not isinstance(entries, list):
            return

        # Clear existing entries before loading, then apply maxlen cap
        self._entries.clear()
        for entry in entries[-self._maxlen:]:
            if isinstance(entry, str) and entry:
                self._entries.append(entry)
        self._reset_navigation()

    def clear(self) -> None:
        """Remove all entries and reset navigation."""
        self._entries.clear()
        self._reset_navigation()

    def _reset_navigation(self) -> None:
        self._position = -1
        self._saved_input = ""
