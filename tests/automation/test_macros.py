"""Tests for MacroMap."""

from wintermux.automation.macros import DEFAULT_NUMPAD, MacroMap
from wintermux.automation.models import MacroDef, MacroSendType


class TestMacroLookup:
    def test_lookup_bound_key(self):
        mm = MacroMap()
        mm.load([MacroDef(key="F2", command="look")])
        macro = mm.lookup("F2")
        assert macro is not None
        assert macro.command == "look"

    def test_lookup_unbound_returns_none(self):
        mm = MacroMap()
        assert mm.lookup("F2") is None

    def test_disabled_returns_none(self):
        mm = MacroMap()
        mm.load([MacroDef(key="F2", command="look", enabled=False)])
        assert mm.lookup("F2") is None

    def test_load_defaults_numpad(self):
        mm = MacroMap()
        mm.load_defaults()
        for key, expected_cmd in DEFAULT_NUMPAD.items():
            macro = mm.lookup(key)
            assert macro is not None, f"Missing default for {key}"
            assert macro.command == expected_cmd

    def test_load_defaults_no_overwrite(self):
        """Existing bindings are not overwritten by defaults."""
        mm = MacroMap()
        mm.load([MacroDef(key="Numpad8", command="custom")])
        mm.load_defaults()
        macro = mm.lookup("Numpad8")
        assert macro.command == "custom"

    def test_add_macro(self):
        mm = MacroMap()
        mm.add(MacroDef(key="F3", command="inventory"))
        assert mm.lookup("F3").command == "inventory"

    def test_add_replaces_existing(self):
        mm = MacroMap()
        mm.load([MacroDef(key="F2", command="look")])
        mm.add(MacroDef(key="F2", command="inventory"))
        assert mm.lookup("F2").command == "inventory"

    def test_remove_macro(self):
        mm = MacroMap()
        mm.load([MacroDef(key="F2", command="look")])
        assert mm.remove("F2") is True
        assert mm.lookup("F2") is None

    def test_remove_not_found(self):
        mm = MacroMap()
        assert mm.remove("F99") is False

    def test_macros_list(self):
        mm = MacroMap()
        mm.load([
            MacroDef(key="F2", command="look"),
            MacroDef(key="F3", command="inv"),
        ])
        assert len(mm.macros) == 2


class TestMacroMatchStats:
    def test_n_matched_increments(self):
        mm = MacroMap()
        mm.load([MacroDef(key="F2", command="look")])
        mm.lookup("F2")
        mm.lookup("F2")
        assert mm.macros[0].n_matched == 2

    def test_last_matched_set(self):
        mm = MacroMap()
        mm.load([MacroDef(key="F2", command="look")])
        assert mm.macros[0].last_matched == 0.0
        mm.lookup("F2")
        assert mm.macros[0].last_matched > 0.0

    def test_disabled_no_increment(self):
        mm = MacroMap()
        mm.load([MacroDef(key="F2", command="look", enabled=False)])
        mm.lookup("F2")
        assert mm.macros[0].n_matched == 0


class TestMacroSendType:
    def test_default_is_send_now(self):
        m = MacroDef(key="F2", command="look")
        assert m.send_type == MacroSendType.SEND_NOW

    def test_replace_command(self):
        m = MacroDef(key="F2", command="look", send_type=MacroSendType.REPLACE_COMMAND)
        assert m.send_type == MacroSendType.REPLACE_COMMAND

    def test_add_to_command(self):
        m = MacroDef(key="F2", command="look", send_type=MacroSendType.ADD_TO_COMMAND)
        assert m.send_type == MacroSendType.ADD_TO_COMMAND
