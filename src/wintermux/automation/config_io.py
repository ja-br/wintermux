"""Config I/O for automation — JSON serialization of triggers, aliases, timers, macros, variables."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from wintermux.automation.models import (
    AliasDef,
    AliasMatchScope,
    MacroDef,
    MacroSendType,
    MatchType,
    TimerDef,
    TriggerAction,
    TriggerActionType,
    TriggerDef,
)

logger = logging.getLogger(__name__)


def _load_json(path: Path) -> dict | None:
    """Load and validate a JSON file. Returns None on error."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or "version" not in data:
            logger.warning("Invalid config format in %s", path)
            return None
        return data
    except FileNotFoundError:
        return None
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
        logger.warning("Failed to load %s: %s", path, exc)
        return None


def _save_json(path: Path, data: dict) -> None:
    """Atomically save JSON data."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp, path)


def _rgb_to_list(rgb: tuple[int, int, int] | None) -> list[int] | None:
    if rgb is None:
        return None
    return list(rgb)


def _list_to_rgb(lst) -> tuple[int, int, int] | None:
    if lst is None or not isinstance(lst, list) or len(lst) != 3:
        return None
    try:
        return (int(lst[0]), int(lst[1]), int(lst[2]))
    except (ValueError, TypeError):
        return None


# --- Triggers ---

def _trigger_action_to_dict(action: TriggerAction) -> dict:
    d: dict = {"action_type": action.action_type.value}
    if action.value:
        d["value"] = action.value
    if action.fg is not None:
        d["fg"] = _rgb_to_list(action.fg)
    if action.bg is not None:
        d["bg"] = _rgb_to_list(action.bg)
    if action.bold is not None:
        d["bold"] = action.bold
    return d


def _dict_to_trigger_action(d: dict) -> TriggerAction | None:
    try:
        return TriggerAction(
            action_type=TriggerActionType(d["action_type"]),
            value=d.get("value", ""),
            fg=_list_to_rgb(d.get("fg")),
            bg=_list_to_rgb(d.get("bg")),
            bold=d.get("bold"),
        )
    except (KeyError, ValueError):
        return None


def _trigger_to_dict(t: TriggerDef) -> dict:
    d: dict = {
        "name": t.name,
        "pattern": t.pattern,
        "match_type": t.match_type.value,
        "ignore_case": t.ignore_case,
        "enabled": t.enabled,
        "group": t.group,
        "sequence": t.sequence,
        "stop_processing": t.stop_processing,
        "one_shot": t.one_shot,
        "expand_variables": t.expand_variables,
    }
    if t.actions:
        d["actions"] = [_trigger_action_to_dict(a) for a in t.actions]
    return d


def _dict_to_trigger(d: dict) -> TriggerDef | None:
    try:
        actions = []
        for ad in d.get("actions", []):
            action = _dict_to_trigger_action(ad)
            if action is not None:
                actions.append(action)
        return TriggerDef(
            name=d["name"],
            pattern=d["pattern"],
            match_type=MatchType(d.get("match_type", "wildcard")),
            ignore_case=d.get("ignore_case", False),
            actions=actions,
            enabled=d.get("enabled", True),
            group=d.get("group", ""),
            sequence=d.get("sequence", 100),
            stop_processing=d.get("stop_processing", False),
            one_shot=d.get("one_shot", False),
            expand_variables=d.get("expand_variables", False),
            origin="config",
        )
    except (KeyError, ValueError) as exc:
        logger.warning("Skipping invalid trigger entry: %s", exc)
        return None


def load_triggers(world_dir: Path) -> list[TriggerDef]:
    data = _load_json(world_dir / "triggers.json")
    if data is None:
        return []
    result = []
    for entry in data.get("triggers", []):
        t = _dict_to_trigger(entry)
        if t is not None:
            result.append(t)
    return result


def save_triggers(world_dir: Path, triggers: list[TriggerDef]) -> None:
    data = {
        "version": 1,
        "triggers": [_trigger_to_dict(t) for t in triggers if t.origin == "config"],
    }
    _save_json(world_dir / "triggers.json", data)


# --- Aliases ---

def _alias_to_dict(a: AliasDef) -> dict:
    return {
        "name": a.name,
        "pattern": a.pattern,
        "replacement": a.replacement,
        "match_type": a.match_type.value,
        "match_scope": a.match_scope.value,
        "ignore_case": a.ignore_case,
        "enabled": a.enabled,
        "group": a.group,
        "sequence": a.sequence,
        "keep_evaluating": a.keep_evaluating,
        "omit_from_output": a.omit_from_output,
        "omit_from_command_history": a.omit_from_command_history,
    }


def _dict_to_alias(d: dict) -> AliasDef | None:
    try:
        return AliasDef(
            name=d["name"],
            pattern=d["pattern"],
            replacement=d["replacement"],
            match_type=MatchType(d.get("match_type", "wildcard")),
            match_scope=AliasMatchScope(d.get("match_scope", "start")),
            ignore_case=d.get("ignore_case", False),
            enabled=d.get("enabled", True),
            group=d.get("group", ""),
            sequence=d.get("sequence", 100),
            keep_evaluating=d.get("keep_evaluating", False),
            omit_from_output=d.get("omit_from_output", False),
            omit_from_command_history=d.get("omit_from_command_history", False),
            origin="config",
        )
    except (KeyError, ValueError) as exc:
        logger.warning("Skipping invalid alias entry: %s", exc)
        return None


def load_aliases(world_dir: Path) -> list[AliasDef]:
    data = _load_json(world_dir / "aliases.json")
    if data is None:
        return []
    result = []
    for entry in data.get("aliases", []):
        a = _dict_to_alias(entry)
        if a is not None:
            result.append(a)
    return result


def save_aliases(world_dir: Path, aliases: list[AliasDef]) -> None:
    data = {
        "version": 1,
        "aliases": [_alias_to_dict(a) for a in aliases if a.origin == "config"],
    }
    _save_json(world_dir / "aliases.json", data)


# --- Timers ---

def _timer_to_dict(t: TimerDef) -> dict:
    return {
        "name": t.name,
        "interval_seconds": t.interval_seconds,
        "action": t.action,
        "script_function": t.script_function,
        "enabled": t.enabled,
        "one_shot": t.one_shot,
        "active_when_disconnected": t.active_when_disconnected,
        "group": t.group,
    }


def _dict_to_timer(d: dict) -> TimerDef | None:
    try:
        return TimerDef(
            name=d["name"],
            interval_seconds=float(d["interval_seconds"]),
            action=d.get("action", ""),
            script_function=d.get("script_function", ""),
            enabled=d.get("enabled", True),
            one_shot=d.get("one_shot", False),
            active_when_disconnected=d.get("active_when_disconnected", False),
            group=d.get("group", ""),
            origin="config",
        )
    except (KeyError, ValueError, TypeError) as exc:
        logger.warning("Skipping invalid timer entry: %s", exc)
        return None


def load_timers(world_dir: Path) -> list[TimerDef]:
    data = _load_json(world_dir / "timers.json")
    if data is None:
        return []
    result = []
    for entry in data.get("timers", []):
        t = _dict_to_timer(entry)
        if t is not None:
            result.append(t)
    return result


def save_timers(world_dir: Path, timers: list[TimerDef]) -> None:
    data = {
        "version": 1,
        "timers": [_timer_to_dict(t) for t in timers if t.origin == "config"],
    }
    _save_json(world_dir / "timers.json", data)


# --- Macros ---

def _macro_to_dict(m: MacroDef) -> dict:
    d: dict = {
        "key": m.key,
        "command": m.command,
        "script_function": m.script_function,
        "enabled": m.enabled,
    }
    if m.send_type != MacroSendType.SEND_NOW:
        d["send_type"] = m.send_type.value
    return d


def _dict_to_macro(d: dict) -> MacroDef | None:
    try:
        send_type = MacroSendType.SEND_NOW
        if "send_type" in d:
            send_type = MacroSendType(d["send_type"])
        return MacroDef(
            key=d["key"],
            command=d.get("command", ""),
            script_function=d.get("script_function", ""),
            enabled=d.get("enabled", True),
            send_type=send_type,
        )
    except (KeyError, ValueError) as exc:
        logger.warning("Skipping invalid macro entry: %s", exc)
        return None


def load_macros(world_dir: Path) -> list[MacroDef]:
    data = _load_json(world_dir / "macros.json")
    if data is None:
        return []
    result = []
    for entry in data.get("macros", []):
        m = _dict_to_macro(entry)
        if m is not None:
            result.append(m)
    return result


def save_macros(world_dir: Path, macros: list[MacroDef]) -> None:
    data = {
        "version": 1,
        "macros": [_macro_to_dict(m) for m in macros],
    }
    _save_json(world_dir / "macros.json", data)


# --- Variables ---

def load_variables(world_dir: Path) -> dict[str, str]:
    data = _load_json(world_dir / "variables.json")
    if data is None:
        return {}
    variables = data.get("variables", {})
    if not isinstance(variables, dict):
        return {}
    return {str(k): str(v) for k, v in variables.items()}


def save_variables(world_dir: Path, variables: dict[str, str]) -> None:
    data = {
        "version": 1,
        "variables": variables,
    }
    _save_json(world_dir / "variables.json", data)
