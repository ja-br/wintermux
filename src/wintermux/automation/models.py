"""Automation data models — triggers, aliases, timers, macros."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass, field


class MatchType(enum.Enum):
    WILDCARD = "wildcard"
    REGEX = "regex"
    EXACT = "exact"


class AliasMatchScope(enum.Enum):
    START = "start"
    ANYWHERE = "anywhere"
    EXACT = "exact"


class TriggerActionType(enum.Enum):
    SEND = "send"
    HIGHLIGHT = "highlight"
    HIGHLIGHT_WORD = "highlight_word"
    OMIT_FROM_OUTPUT = "omit_from_output"
    OMIT_FROM_LOG = "omit_from_log"
    SCRIPT = "script"
    SOUND = "sound"


class MacroSendType(enum.Enum):
    SEND_NOW = "send_now"
    REPLACE_COMMAND = "replace"
    ADD_TO_COMMAND = "append"


@dataclass(slots=True)
class TriggerAction:
    action_type: TriggerActionType
    value: str = ""
    fg: tuple[int, int, int] | None = None
    bg: tuple[int, int, int] | None = None
    bold: bool | None = None


@dataclass(slots=True)
class TriggerDef:
    name: str
    pattern: str
    match_type: MatchType = MatchType.WILDCARD
    ignore_case: bool = False
    actions: list[TriggerAction] = field(default_factory=list)
    enabled: bool = True
    group: str = ""
    sequence: int = 100
    stop_processing: bool = False
    one_shot: bool = False
    expand_variables: bool = False
    origin: str = "config"
    n_matched: int = 0
    last_matched: float = 0.0
    _compiled: re.Pattern | None = field(default=None, repr=False, compare=False)


@dataclass(slots=True)
class AliasDef:
    name: str
    pattern: str
    replacement: str
    match_type: MatchType = MatchType.WILDCARD
    match_scope: AliasMatchScope = AliasMatchScope.START
    ignore_case: bool = False
    enabled: bool = True
    group: str = ""
    sequence: int = 100
    keep_evaluating: bool = False
    omit_from_output: bool = False
    omit_from_command_history: bool = False
    origin: str = "config"
    n_matched: int = 0
    last_matched: float = 0.0
    _compiled: re.Pattern | None = field(default=None, repr=False, compare=False)


@dataclass(slots=True)
class AliasResult:
    text: str
    matched: bool
    omit_from_output: bool = False
    omit_from_command_history: bool = False


@dataclass(slots=True)
class TimerDef:
    name: str
    interval_seconds: float
    action: str = ""
    script_function: str = ""
    enabled: bool = True
    one_shot: bool = False
    active_when_disconnected: bool = False
    group: str = ""
    origin: str = "config"
    n_matched: int = 0
    last_matched: float = 0.0


@dataclass(slots=True)
class MacroDef:
    key: str
    command: str = ""
    script_function: str = ""
    enabled: bool = True
    send_type: MacroSendType = MacroSendType.SEND_NOW
    n_matched: int = 0
    last_matched: float = 0.0


@dataclass(slots=True)
class TriggerMatch:
    trigger: TriggerDef
    matched_text: str
    captures: list[str] = field(default_factory=list)
