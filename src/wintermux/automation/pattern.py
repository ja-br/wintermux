"""Pattern compilation and substitution utilities for automation."""

from __future__ import annotations

import logging
import re

from wintermux.automation.models import AliasMatchScope, MatchType

logger = logging.getLogger(__name__)


def compile_pattern(
    pattern: str,
    match_type: MatchType,
    match_scope: AliasMatchScope = AliasMatchScope.START,
    ignore_case: bool = False,
) -> re.Pattern | None:
    """Compile a pattern string into a regex.

    Returns None if the pattern is invalid.
    """
    flags = re.IGNORECASE if ignore_case else 0
    try:
        if match_type == MatchType.EXACT:
            escaped = re.escape(pattern)
            if match_scope == AliasMatchScope.ANYWHERE:
                return re.compile(escaped, flags)
            # START and EXACT both anchor at start; EXACT also anchors at end
            if match_scope == AliasMatchScope.EXACT:
                return re.compile(f"^{escaped}$", flags)
            return re.compile(f"^{escaped}", flags)

        if match_type == MatchType.REGEX:
            if match_scope == AliasMatchScope.ANYWHERE:
                return re.compile(pattern, flags)
            if match_scope == AliasMatchScope.EXACT:
                # Ensure full-line match
                p = pattern
                if not p.startswith("^"):
                    p = "^" + p
                if not p.endswith("$"):
                    p = p + "$"
                return re.compile(p, flags)
            # START — anchor at beginning
            p = pattern
            if not p.startswith("^"):
                p = "^" + p
            return re.compile(p, flags)

        # WILDCARD: convert * to capture groups
        # Split on *, escape everything else
        parts = pattern.split("*")
        escaped_parts = [re.escape(p) for p in parts]
        # All wildcards are non-greedy except the last
        n_wildcards = len(parts) - 1
        regex_parts = [escaped_parts[0]]
        for i in range(1, len(escaped_parts)):
            if i < n_wildcards:
                regex_parts.append("(.*?)")  # non-greedy
            else:
                regex_parts.append("(.*)")  # last wildcard is greedy
            regex_parts.append(escaped_parts[i])
        regex = "".join(regex_parts)
        if match_scope == AliasMatchScope.ANYWHERE:
            return re.compile(regex, flags)
        if match_scope == AliasMatchScope.EXACT:
            return re.compile(f"^{regex}$", flags)
        return re.compile(f"^{regex}", flags)

    except re.error as exc:
        logger.warning("Invalid pattern %r: %s", pattern, exc)
        return None


def substitute_captures(template: str, captures: list[str]) -> str:
    """Replace %1, %2, ... in template with captured groups."""
    result = template
    for i, cap in enumerate(captures, 1):
        result = result.replace(f"%{i}", cap)
    return result


def expand_variables(text: str, variables: dict[str, str]) -> str:
    """Replace @name tokens with variable values."""
    if "@" not in text:
        return text
    result = text
    # Sort by length descending so @longer_name is replaced before @long
    for name in sorted(variables, key=len, reverse=True):
        result = result.replace(f"@{name}", variables[name])
    return result
