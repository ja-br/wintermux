"""TimerScheduler — periodic command execution via asyncio timers."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Callable

from wintermux.automation.models import TimerDef

logger = logging.getLogger(__name__)


class TimerScheduler:
    """Manages timer definitions and schedules them via asyncio.call_later."""

    def __init__(self, on_fire: Callable[[TimerDef], None]) -> None:
        self._on_fire = on_fire
        self._timers: list[TimerDef] = []
        self._handles: dict[str, asyncio.TimerHandle] = {}  # keyed by timer name

    def load(self, timers: list[TimerDef]) -> None:
        """Replace all timers. Does not start them."""
        self.stop_all()
        self._timers = list(timers)

    def add(self, timer: TimerDef) -> None:
        """Add a timer."""
        self._timers.append(timer)

    def remove(self, name: str) -> bool:
        """Remove a timer by name. Returns True if found."""
        # Cancel handle if running
        if name in self._handles:
            self._handles[name].cancel()
            del self._handles[name]
        for i, t in enumerate(self._timers):
            if t.name == name:
                self._timers.pop(i)
                return True
        return False

    def enable(self, name: str, enabled: bool) -> bool:
        """Enable/disable a timer by name. Returns True if found."""
        for t in self._timers:
            if t.name == name:
                t.enabled = enabled
                if not enabled and name in self._handles:
                    self._handles[name].cancel()
                    del self._handles[name]
                return True
        return False

    def enable_group(self, group: str, enabled: bool) -> None:
        """Enable/disable all timers in a group."""
        for t in self._timers:
            if t.group == group:
                t.enabled = enabled
                if not enabled and t.name in self._handles:
                    self._handles[t.name].cancel()
                    del self._handles[t.name]

    def start_all(self) -> None:
        """Schedule all enabled timers."""
        for t in self._timers:
            if t.enabled and t.name not in self._handles:
                self._schedule(t)

    def stop_all(self, disconnecting: bool = False) -> None:
        """Cancel running timer handles.

        If disconnecting=True, only stop timers where
        active_when_disconnected=False.
        """
        if not disconnecting:
            for handle in self._handles.values():
                handle.cancel()
            self._handles.clear()
            return

        # Selective stop: keep timers with active_when_disconnected=True
        keep_names: set[str] = set()
        for t in self._timers:
            if t.active_when_disconnected:
                keep_names.add(t.name)

        to_remove = [name for name in self._handles if name not in keep_names]
        for name in to_remove:
            self._handles[name].cancel()
            del self._handles[name]

    def reset_all(self) -> None:
        """Stop and restart all enabled timers."""
        self.stop_all()
        self.start_all()

    def _schedule(self, timer: TimerDef) -> None:
        """Schedule a single timer via asyncio.call_later."""
        try:
            loop = asyncio.get_running_loop()
            handle = loop.call_later(
                timer.interval_seconds,
                self._fire,
                timer,
            )
            self._handles[timer.name] = handle
        except RuntimeError:
            pass  # No running loop (e.g., in tests without async)

    def _fire(self, timer: TimerDef) -> None:
        """Timer fired — invoke callback, reschedule unless one-shot."""
        self._handles.pop(timer.name, None)
        timer.n_matched += 1
        timer.last_matched = time.time()
        try:
            self._on_fire(timer)
        except Exception:
            logger.exception("Timer %r callback failed", timer.name)
        if timer.one_shot:
            timer.enabled = False
        elif timer.enabled:
            self._schedule(timer)

    @property
    def timers(self) -> list[TimerDef]:
        """All timers."""
        return list(self._timers)

    def config_timers(self) -> list[TimerDef]:
        """Only timers with origin='config'."""
        return [t for t in self._timers if t.origin == "config"]
