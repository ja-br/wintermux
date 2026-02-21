"""AliasEngine — expands user commands via alias pattern matching."""

from __future__ import annotations

import logging
import time

from wintermux.automation.models import AliasDef, AliasResult
from wintermux.automation.pattern import (
    compile_pattern,
    expand_variables,
    substitute_captures,
)

logger = logging.getLogger(__name__)


class AliasEngine:
    """Manages alias definitions and expands commands."""

    def __init__(self) -> None:
        self._aliases: list[AliasDef] = []

    def load(self, aliases: list[AliasDef]) -> None:
        """Replace all aliases, compile patterns, sort by sequence."""
        self._aliases = list(aliases)
        for a in self._aliases:
            a._compiled = compile_pattern(
                a.pattern, a.match_type, a.match_scope,
                ignore_case=a.ignore_case,
            )
        self._aliases.sort(key=lambda a: a.sequence)

    def add(self, alias: AliasDef) -> None:
        """Add an alias and re-sort."""
        alias._compiled = compile_pattern(
            alias.pattern, alias.match_type, alias.match_scope,
            ignore_case=alias.ignore_case,
        )
        self._aliases.append(alias)
        self._aliases.sort(key=lambda a: a.sequence)

    def remove(self, name: str) -> bool:
        """Remove an alias by name. Returns True if found."""
        for i, a in enumerate(self._aliases):
            if a.name == name:
                self._aliases.pop(i)
                return True
        return False

    def enable(self, name: str, enabled: bool) -> bool:
        """Enable/disable an alias by name. Returns True if found."""
        for a in self._aliases:
            if a.name == name:
                a.enabled = enabled
                return True
        return False

    def enable_group(self, group: str, enabled: bool) -> None:
        """Enable/disable all aliases in a group."""
        for a in self._aliases:
            if a.group == group:
                a.enabled = enabled

    def expand(
        self,
        command: str,
        variables: dict[str, str] | None = None,
    ) -> AliasResult:
        """Expand a command through matching aliases.

        Returns AliasResult with expansion details.
        """
        text = command
        matched = False
        omit_from_output = False
        omit_from_command_history = False

        for alias in self._aliases:
            if not alias.enabled:
                continue
            if alias._compiled is None:
                continue

            m = alias._compiled.search(text)
            if m is None:
                continue

            matched = True
            alias.n_matched += 1
            alias.last_matched = time.time()

            captures = list(m.groups())
            text = substitute_captures(alias.replacement, captures)
            if variables:
                text = expand_variables(text, variables)

            if alias.omit_from_output:
                omit_from_output = True
            if alias.omit_from_command_history:
                omit_from_command_history = True

            if not alias.keep_evaluating:
                break

        return AliasResult(
            text=text,
            matched=matched,
            omit_from_output=omit_from_output,
            omit_from_command_history=omit_from_command_history,
        )

    @property
    def aliases(self) -> list[AliasDef]:
        """All aliases."""
        return list(self._aliases)

    def config_aliases(self) -> list[AliasDef]:
        """Only aliases with origin='config'."""
        return [a for a in self._aliases if a.origin == "config"]
