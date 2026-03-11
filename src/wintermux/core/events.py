"""Event definitions for cross-layer communication (ADR-009)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from wintermux.core.text import Line


@dataclass(slots=True, frozen=True)
class Connecting:
    session_id: str


@dataclass(slots=True, frozen=True)
class Connected:
    session_id: str


@dataclass(slots=True, frozen=True)
class Disconnected:
    session_id: str
    reason: str


@dataclass(slots=True, frozen=True)
class LineReceived:
    session_id: str
    line: Line


@dataclass(slots=True, frozen=True)
class CommandSent:
    session_id: str
    text: str


@dataclass(slots=True, frozen=True)
class GMCPReceived:
    session_id: str
    package: str
    data: Any


@dataclass(slots=True, frozen=True)
class WorldActivated:
    session_id: str


@dataclass(slots=True, frozen=True)
class LoggingStateChanged:
    session_id: str
    active: bool


@dataclass(slots=True, frozen=True)
class FreezeStateChanged:
    session_id: str
    frozen: bool


@dataclass(slots=True, frozen=True)
class Reconnecting:
    session_id: str
    attempt: int
    max_attempts: int


@dataclass(slots=True, frozen=True)
class TriggerFired:
    session_id: str
    trigger_name: str
    match_text: str
