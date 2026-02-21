"""ConfigManager — JSON config I/O with atomic writes and validation."""

from __future__ import annotations

import copy
import json
import logging
import os
import re
from pathlib import Path

import platformdirs

from wintermux.core.credentials import KEYRING_SENTINEL, migrate_plaintext_to_keyring

logger = logging.getLogger(__name__)

DEFAULT_WORLD_CONFIG = {
    "version": 1,
    "host": "",
    "port": 23,
    "auto_connect": False,
    "auto_login": False,
    "username": "",
    "password": "",
    "encoding": "utf-8",
    "command_separator": ";",
    "command_echo": False,
    "reconnect": {
        "enabled": False,
        "delay_seconds": 5,
        "max_attempts": 10,
        "backoff_multiplier": 1.5,
    },
    "log": {"enabled": False, "directory": "", "timestamps": True, "append": True},
    "display": {
        "font_family": "", "font_size": 12, "colors": {},
        "input_font_family": "", "input_font_size": 0,
    },
}

DEFAULT_SETTINGS = {
    "version": 1,
    "recent_worlds": [],
    "active_world": "",
}

# Names reserved on Windows (case-insensitive)
_RESERVED_NAMES = frozenset({
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
})

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")


def validate_world_name(name: str) -> str:
    """Validate and return a sanitized world name.

    Raises ValueError for invalid names.
    """
    if not name or not name.strip():
        raise ValueError("World name cannot be empty")

    name = name.strip()

    if ".." in name:
        raise ValueError("World name cannot contain '..'")

    if "/" in name or "\\" in name:
        raise ValueError("World name cannot contain path separators")

    if _CONTROL_CHARS_RE.search(name):
        raise ValueError("World name cannot contain control characters")

    if name.lower() in _RESERVED_NAMES:
        raise ValueError(f"World name '{name}' is reserved")

    return name


def _deep_merge(defaults: dict, overrides: dict) -> dict:
    """Recursively merge overrides into a deep copy of defaults.

    Keys present in overrides replace defaults; nested dicts are merged
    recursively so that new default keys are preserved even if the user's
    config was saved with an older schema version.
    """
    result = copy.deepcopy(defaults)
    for key, value in overrides.items():
        if (
            key in result
            and isinstance(result[key], dict)
            and isinstance(value, dict)
        ):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


class ConfigManager:
    """Handles all JSON config I/O with atomic writes."""

    def __init__(self, config_dir: Path | None = None) -> None:
        if config_dir is not None:
            self._config_dir = config_dir
        else:
            self._config_dir = Path(
                platformdirs.user_config_dir("wintermux")
            )

    def config_dir(self) -> Path:
        return self._config_dir

    def worlds_dir(self) -> Path:
        return self._config_dir / "worlds"

    def world_dir(self, name: str) -> Path:
        return self.worlds_dir() / name

    def load(self, path: Path, defaults: dict) -> dict:
        """Load JSON from path, deep-merged with defaults so new keys are present."""
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                logger.warning("Config %s is not a JSON object, using defaults", path)
                return copy.deepcopy(defaults)
            if "version" not in data:
                logger.warning("Config %s missing version field, using defaults", path)
                return copy.deepcopy(defaults)
            return _deep_merge(defaults, data)
        except FileNotFoundError:
            return copy.deepcopy(defaults)
        except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
            logger.warning("Failed to load config %s: %s, using defaults", path, exc)
            return copy.deepcopy(defaults)

    def save(self, path: Path, data: dict) -> None:
        """Atomically save data as JSON to path."""
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(".tmp")
        tmp_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        os.replace(tmp_path, path)

    def load_world_config(self, name: str) -> dict:
        path = self.world_dir(name) / "world.json"
        cfg = self.load(path, DEFAULT_WORLD_CONFIG)
        # Migrate plaintext password to keyring (ADR-010)
        password = cfg.get("password", "")
        if password and password != KEYRING_SENTINEL:
            sentinel = migrate_plaintext_to_keyring(name, password)
            if sentinel != password:
                cfg["password"] = sentinel
                self.save(path, cfg)
        return cfg

    def save_world_config(self, name: str, data: dict) -> None:
        path = self.world_dir(name) / "world.json"
        self.save(path, data)

    def delete_world(self, name: str) -> None:
        """Remove a world's config directory and all its contents."""
        import shutil
        d = self.world_dir(name)
        if d.is_dir():
            shutil.rmtree(d)

    def list_worlds(self) -> list[str]:
        """Return sorted list of world directory names."""
        worlds_dir = self.worlds_dir()
        if not worlds_dir.is_dir():
            return []
        return sorted(
            d.name for d in worlds_dir.iterdir() if d.is_dir()
        )

    def load_settings(self) -> dict:
        path = self._config_dir / "settings.json"
        return self.load(path, DEFAULT_SETTINGS)

    def save_settings(self, data: dict) -> None:
        path = self._config_dir / "settings.json"
        self.save(path, data)
