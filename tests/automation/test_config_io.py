"""Tests for automation config I/O — JSON serialization round-trips."""

import json
from pathlib import Path

from wintermux.automation.config_io import (
    load_aliases,
    load_macros,
    load_timers,
    load_triggers,
    load_variables,
    save_aliases,
    save_macros,
    save_timers,
    save_triggers,
    save_variables,
)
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


class TestTriggersRoundTrip:
    def test_save_and_load(self, tmp_path: Path):
        triggers = [
            TriggerDef(
                name="greet", pattern="* says *",
                match_type=MatchType.WILDCARD,
                actions=[
                    TriggerAction(
                        action_type=TriggerActionType.HIGHLIGHT,
                        fg=(255, 0, 0), bg=(0, 0, 0), bold=True,
                    ),
                    TriggerAction(
                        action_type=TriggerActionType.SEND, value="wave %1",
                    ),
                ],
                group="social", sequence=50,
                stop_processing=True, one_shot=True,
            ),
        ]
        save_triggers(tmp_path, triggers)
        loaded = load_triggers(tmp_path)
        assert len(loaded) == 1
        t = loaded[0]
        assert t.name == "greet"
        assert t.pattern == "* says *"
        assert t.match_type == MatchType.WILDCARD
        assert t.group == "social"
        assert t.sequence == 50
        assert t.stop_processing is True
        assert t.one_shot is True
        assert t.origin == "config"
        assert len(t.actions) == 2
        assert t.actions[0].fg == (255, 0, 0)
        assert t.actions[0].bg == (0, 0, 0)
        assert t.actions[0].bold is True
        assert t.actions[1].value == "wave %1"

    def test_only_config_origin_saved(self, tmp_path: Path):
        triggers = [
            TriggerDef(name="cfg", pattern="*", origin="config"),
            TriggerDef(name="scr", pattern="*", origin="script"),
        ]
        save_triggers(tmp_path, triggers)
        loaded = load_triggers(tmp_path)
        assert len(loaded) == 1
        assert loaded[0].name == "cfg"

    def test_missing_file_returns_empty(self, tmp_path: Path):
        assert load_triggers(tmp_path) == []

    def test_corrupt_json_returns_empty(self, tmp_path: Path):
        (tmp_path / "triggers.json").write_text("{bad json", encoding="utf-8")
        assert load_triggers(tmp_path) == []

    def test_invalid_entries_skipped(self, tmp_path: Path):
        data = {
            "version": 1,
            "triggers": [
                {"name": "good", "pattern": "*"},
                {"bad": "entry"},  # missing name
            ],
        }
        (tmp_path / "triggers.json").write_text(
            json.dumps(data), encoding="utf-8",
        )
        loaded = load_triggers(tmp_path)
        assert len(loaded) == 1
        assert loaded[0].name == "good"

    def test_rgb_tuples_survive(self, tmp_path: Path):
        triggers = [TriggerDef(
            name="color", pattern="*",
            actions=[TriggerAction(
                action_type=TriggerActionType.HIGHLIGHT,
                fg=(128, 64, 32), bg=(10, 20, 30),
            )],
        )]
        save_triggers(tmp_path, triggers)
        loaded = load_triggers(tmp_path)
        assert loaded[0].actions[0].fg == (128, 64, 32)
        assert loaded[0].actions[0].bg == (10, 20, 30)

    def test_ignore_case_round_trip(self, tmp_path: Path):
        triggers = [TriggerDef(name="ic", pattern="*", ignore_case=True)]
        save_triggers(tmp_path, triggers)
        loaded = load_triggers(tmp_path)
        assert loaded[0].ignore_case is True

    def test_expand_variables_round_trip(self, tmp_path: Path):
        triggers = [TriggerDef(name="ev", pattern="*", expand_variables=True)]
        save_triggers(tmp_path, triggers)
        loaded = load_triggers(tmp_path)
        assert loaded[0].expand_variables is True


class TestAliasesRoundTrip:
    def test_save_and_load(self, tmp_path: Path):
        aliases = [AliasDef(
            name="go", pattern="go *", replacement="walk %1",
            match_type=MatchType.WILDCARD,
            match_scope=AliasMatchScope.START,
            group="nav", sequence=50,
        )]
        save_aliases(tmp_path, aliases)
        loaded = load_aliases(tmp_path)
        assert len(loaded) == 1
        a = loaded[0]
        assert a.name == "go"
        assert a.replacement == "walk %1"
        assert a.match_scope == AliasMatchScope.START
        assert a.origin == "config"

    def test_missing_file(self, tmp_path: Path):
        assert load_aliases(tmp_path) == []

    def test_only_config_saved(self, tmp_path: Path):
        aliases = [
            AliasDef(name="cfg", pattern="x", replacement="y", origin="config"),
            AliasDef(name="scr", pattern="a", replacement="b", origin="script"),
        ]
        save_aliases(tmp_path, aliases)
        loaded = load_aliases(tmp_path)
        assert len(loaded) == 1

    def test_ignore_case_round_trip(self, tmp_path: Path):
        aliases = [AliasDef(
            name="ic", pattern="x", replacement="y", ignore_case=True,
        )]
        save_aliases(tmp_path, aliases)
        loaded = load_aliases(tmp_path)
        assert loaded[0].ignore_case is True

    def test_keep_evaluating_round_trip(self, tmp_path: Path):
        aliases = [AliasDef(
            name="ke", pattern="x", replacement="y", keep_evaluating=True,
        )]
        save_aliases(tmp_path, aliases)
        loaded = load_aliases(tmp_path)
        assert loaded[0].keep_evaluating is True

    def test_omit_flags_round_trip(self, tmp_path: Path):
        aliases = [AliasDef(
            name="omit", pattern="x", replacement="y",
            omit_from_output=True,
            omit_from_command_history=True,
        )]
        save_aliases(tmp_path, aliases)
        loaded = load_aliases(tmp_path)
        assert loaded[0].omit_from_output is True
        assert loaded[0].omit_from_command_history is True


class TestTimersRoundTrip:
    def test_save_and_load(self, tmp_path: Path):
        timers = [TimerDef(
            name="heal", interval_seconds=30.5,
            action="cast heal", group="combat",
            one_shot=True,
        )]
        save_timers(tmp_path, timers)
        loaded = load_timers(tmp_path)
        assert len(loaded) == 1
        t = loaded[0]
        assert t.name == "heal"
        assert t.interval_seconds == 30.5
        assert t.action == "cast heal"
        assert t.one_shot is True
        assert t.origin == "config"

    def test_missing_file(self, tmp_path: Path):
        assert load_timers(tmp_path) == []

    def test_active_when_disconnected_round_trip(self, tmp_path: Path):
        timers = [TimerDef(
            name="tick", interval_seconds=60.0,
            active_when_disconnected=True,
        )]
        save_timers(tmp_path, timers)
        loaded = load_timers(tmp_path)
        assert loaded[0].active_when_disconnected is True


class TestMacrosRoundTrip:
    def test_save_and_load(self, tmp_path: Path):
        macros = [MacroDef(key="F2", command="look", enabled=True)]
        save_macros(tmp_path, macros)
        loaded = load_macros(tmp_path)
        assert len(loaded) == 1
        m = loaded[0]
        assert m.key == "F2"
        assert m.command == "look"
        assert m.enabled is True

    def test_missing_file(self, tmp_path: Path):
        assert load_macros(tmp_path) == []

    def test_send_type_round_trip(self, tmp_path: Path):
        macros = [MacroDef(
            key="F3", command="look",
            send_type=MacroSendType.REPLACE_COMMAND,
        )]
        save_macros(tmp_path, macros)
        loaded = load_macros(tmp_path)
        assert loaded[0].send_type == MacroSendType.REPLACE_COMMAND

    def test_default_send_type_not_in_json(self, tmp_path: Path):
        """SEND_NOW (default) should not be written to JSON for compactness."""
        macros = [MacroDef(key="F2", command="look")]
        save_macros(tmp_path, macros)
        data = json.loads((tmp_path / "macros.json").read_text())
        assert "send_type" not in data["macros"][0]


class TestVariablesRoundTrip:
    def test_save_and_load(self, tmp_path: Path):
        variables = {"target": "dragon", "hp": "100"}
        save_variables(tmp_path, variables)
        loaded = load_variables(tmp_path)
        assert loaded == {"target": "dragon", "hp": "100"}

    def test_missing_file(self, tmp_path: Path):
        assert load_variables(tmp_path) == {}

    def test_corrupt_json(self, tmp_path: Path):
        (tmp_path / "variables.json").write_text("not json", encoding="utf-8")
        assert load_variables(tmp_path) == {}
