"""SessionLogger — file-based session logging with timestamps.

Qt-free (stdlib only). Logs each received line as [HH:MM:SS] plain_text.
Writes session headers/footers on open/close. Uses append mode so multiple
sessions accumulate in the same daily log file.
"""

from __future__ import annotations

import atexit
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import TextIO

from wintermux.core.text import Line

logger = logging.getLogger(__name__)

# Flush interval in seconds (avoids per-line flush overhead)
FLUSH_INTERVAL = 2.0


class SessionLogger:
    """Logs session output to a file with timestamps."""

    def __init__(self, log_dir: Path) -> None:
        self._log_dir = log_dir
        self._file: TextIO | None = None
        self._registered_atexit = False
        self._last_flush: float = 0.0

    def open(self, world_name: str, host: str, port: int) -> None:
        """Open (or reopen) the log file and write a session header."""
        self._log_dir.mkdir(parents=True, exist_ok=True)
        date_str = datetime.now().strftime("%Y-%m-%d")
        log_path = self._log_dir / f"{date_str}.log"

        try:
            self._file = log_path.open("a", encoding="utf-8")
        except OSError:
            logger.warning("Failed to open log file %s", log_path)
            return

        # Session header
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        label = world_name or f"{host}:{port}"
        self._file.write(f"\n{'=' * 60}\n")
        self._file.write(f"Session started: {now} — {label} ({host}:{port})\n")
        self._file.write(f"{'=' * 60}\n")
        self._file.flush()
        self._last_flush = time.monotonic()

        if not self._registered_atexit:
            atexit.register(self.close)
            self._registered_atexit = True

    def log_line(self, line: Line) -> None:
        """Log a single line with [HH:MM:SS] timestamp."""
        if self._file is None:
            return
        now = datetime.now().strftime("%H:%M:%S")
        text = line.plain_text()
        try:
            self._file.write(f"[{now}] {text}\n")
            t = time.monotonic()
            if t - self._last_flush >= FLUSH_INTERVAL:
                self._file.flush()
                self._last_flush = t
        except OSError:
            logger.warning("Failed to write to log file")

    def close(self) -> None:
        """Write session footer and close the file."""
        if self._file is None:
            return
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            self._file.write(f"{'—' * 60}\n")
            self._file.write(f"Session ended: {now}\n\n")
            self._file.flush()
            self._file.close()
        except OSError:
            pass
        self._file = None
        if self._registered_atexit:
            atexit.unregister(self.close)
            self._registered_atexit = False

    @property
    def is_active(self) -> bool:
        """Whether the logger currently has an open file."""
        return self._file is not None

    def __del__(self) -> None:
        """Safety net — close file if still open."""
        if self._file is not None:
            try:
                self._file.close()
            except Exception:
                pass
            self._file = None
