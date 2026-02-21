"""MacroMap — key binding to command lookup."""

from __future__ import annotations

import time

from wintermux.automation.models import MacroDef

DEFAULT_NUMPAD: dict[str, str] = {
    "Numpad8": "north",
    "Numpad2": "south",
    "Numpad6": "east",
    "Numpad4": "west",
    "Numpad9": "northeast",
    "Numpad3": "southeast",
    "Numpad7": "northwest",
    "Numpad1": "southwest",
    "Numpad5": "look",
    "Numpad0": "up",
    "NumpadDecimal": "down",
}


class MacroMap:
    """Manages key-to-command bindings with O(1) lookup."""

    def __init__(self) -> None:
        self._macros: dict[str, MacroDef] = {}

    def load(self, macros: list[MacroDef]) -> None:
        """Replace all macros."""
        self._macros.clear()
        for m in macros:
            self._macros[m.key] = m

    def load_defaults(self) -> None:
        """Fill unbound numpad keys with default directions."""
        for key, command in DEFAULT_NUMPAD.items():
            if key not in self._macros:
                self._macros[key] = MacroDef(key=key, command=command)

    def add(self, macro: MacroDef) -> None:
        """Add or replace a macro."""
        self._macros[macro.key] = macro

    def remove(self, key: str) -> bool:
        """Remove a macro by key. Returns True if found."""
        if key in self._macros:
            del self._macros[key]
            return True
        return False

    def lookup(self, key: str) -> MacroDef | None:
        """Look up a macro by key. Returns None if not found or disabled."""
        macro = self._macros.get(key)
        if macro is not None and macro.enabled:
            macro.n_matched += 1
            macro.last_matched = time.time()
            return macro
        return None

    @property
    def macros(self) -> list[MacroDef]:
        """All macros."""
        return list(self._macros.values())
