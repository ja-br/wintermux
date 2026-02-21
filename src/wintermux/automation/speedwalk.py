"""Speed walk expansion — e.g. '3n2e' → ['north', 'north', 'north', 'east', 'east']."""

from __future__ import annotations

import re

DEFAULT_DIRECTIONS: dict[str, str] = {
    "n": "north",
    "s": "south",
    "e": "east",
    "w": "west",
    "u": "up",
    "d": "down",
}

_SPEEDWALK_RE = re.compile(r"^(\d+[a-z])+([a-z])?$|^[a-z]$")
_STEP_RE = re.compile(r"(\d*)([a-z])")


def expand_speedwalk(
    command: str,
    directions: dict[str, str] | None = None,
) -> list[str] | None:
    """Expand a speed walk string into a list of direction commands.

    Returns None if the command is not a valid speed walk.
    """
    command = command.strip()
    if not command or " " in command:
        return None
    if not _SPEEDWALK_RE.match(command):
        return None

    dirs = directions or DEFAULT_DIRECTIONS

    result: list[str] = []
    for m in _STEP_RE.finditer(command):
        count_str, letter = m.groups()
        if letter not in dirs:
            return None  # not a valid direction char
        count = int(count_str) if count_str else 1
        direction = dirs[letter]
        result.extend([direction] * count)

    return result if result else None
