"""Typed publish/subscribe EventBus (ADR-009)."""

from __future__ import annotations

import logging
from collections import defaultdict
from typing import Any, Callable

logger = logging.getLogger(__name__)


class EventBus:
    """Synchronous event bus with handler deduplication."""

    def __init__(self) -> None:
        self._handlers: dict[type, list[Callable]] = defaultdict(list)

    def subscribe(self, event_type: type, handler: Callable) -> None:
        """Register a handler. Duplicate handlers are ignored (P12)."""
        handlers = self._handlers[event_type]
        if handler not in handlers:
            handlers.append(handler)

    def publish(self, event: Any) -> None:
        """Dispatch event to all registered handlers for its type."""
        for handler in self._handlers.get(type(event), []):
            try:
                handler(event)
            except Exception:
                logger.exception(
                    "Handler %s failed for %s", handler, type(event).__name__
                )

    def unsubscribe(self, event_type: type, handler: Callable) -> None:
        """Remove a handler. Cleans up empty handler lists."""
        handlers = self._handlers.get(event_type)
        if handlers is None:
            return
        try:
            handlers.remove(handler)
        except ValueError:
            return
        if not handlers:
            del self._handlers[event_type]
