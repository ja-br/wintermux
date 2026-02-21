"""TriggerEngine — evaluates incoming lines against trigger patterns."""

from __future__ import annotations

import logging
import time

from wintermux.automation.models import TriggerDef, TriggerMatch
from wintermux.automation.pattern import compile_pattern
from wintermux.core.text import Line

logger = logging.getLogger(__name__)


class TriggerEngine:
    """Manages trigger definitions and evaluates lines against them."""

    def __init__(self) -> None:
        self._triggers: list[TriggerDef] = []

    def load(self, triggers: list[TriggerDef]) -> None:
        """Replace all triggers, compile patterns, sort by sequence."""
        self._triggers = list(triggers)
        for t in self._triggers:
            t._compiled = compile_pattern(
                t.pattern, t.match_type, ignore_case=t.ignore_case,
            )
        self._triggers.sort(key=lambda t: t.sequence)

    def add(self, trigger: TriggerDef) -> None:
        """Add a trigger and re-sort."""
        trigger._compiled = compile_pattern(
            trigger.pattern, trigger.match_type, ignore_case=trigger.ignore_case,
        )
        self._triggers.append(trigger)
        self._triggers.sort(key=lambda t: t.sequence)

    def remove(self, name: str) -> bool:
        """Remove a trigger by name. Returns True if found."""
        for i, t in enumerate(self._triggers):
            if t.name == name:
                self._triggers.pop(i)
                return True
        return False

    def enable(self, name: str, enabled: bool) -> bool:
        """Enable/disable a trigger by name. Returns True if found."""
        for t in self._triggers:
            if t.name == name:
                t.enabled = enabled
                return True
        return False

    def enable_group(self, group: str, enabled: bool) -> None:
        """Enable/disable all triggers in a group."""
        for t in self._triggers:
            if t.group == group:
                t.enabled = enabled

    def evaluate(self, line: Line) -> list[TriggerMatch]:
        """Evaluate a line against all enabled triggers. Pure, no side effects."""
        text = line.plain_text()
        matches: list[TriggerMatch] = []

        for trigger in self._triggers:
            if not trigger.enabled:
                continue
            if trigger._compiled is None:
                continue

            m = trigger._compiled.search(text)
            if m is None:
                continue

            captures = list(m.groups())
            matches.append(TriggerMatch(
                trigger=trigger,
                matched_text=m.group(0),
                captures=captures,
            ))

            trigger.n_matched += 1
            trigger.last_matched = time.time()

            if trigger.one_shot:
                trigger.enabled = False

            if trigger.stop_processing:
                break

        return matches

    @property
    def triggers(self) -> list[TriggerDef]:
        """All triggers."""
        return list(self._triggers)

    def config_triggers(self) -> list[TriggerDef]:
        """Only triggers with origin='config'."""
        return [t for t in self._triggers if t.origin == "config"]
