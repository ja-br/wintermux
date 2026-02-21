"""Tests for core.config module."""

import json

import pytest

from wintermux.core.config import (
    DEFAULT_SETTINGS,
    DEFAULT_WORLD_CONFIG,
    ConfigManager,
    validate_world_name,
)


class TestValidateWorldName:
    def test_valid_name(self):
        assert validate_world_name("my-mud") == "my-mud"

    def test_strips_whitespace(self):
        assert validate_world_name("  hello  ") == "hello"

    def test_empty_raises(self):
        with pytest.raises(ValueError, match="empty"):
            validate_world_name("")

    def test_whitespace_only_raises(self):
        with pytest.raises(ValueError, match="empty"):
            validate_world_name("   ")

    def test_dotdot_raises(self):
        with pytest.raises(ValueError, match="\\.\\."):
            validate_world_name("../etc")

    def test_forward_slash_raises(self):
        with pytest.raises(ValueError, match="path separator"):
            validate_world_name("foo/bar")

    def test_backslash_raises(self):
        with pytest.raises(ValueError, match="path separator"):
            validate_world_name("foo\\bar")

    def test_control_chars_raises(self):
        with pytest.raises(ValueError, match="control"):
            validate_world_name("foo\x00bar")

    def test_tab_raises(self):
        with pytest.raises(ValueError, match="control"):
            validate_world_name("foo\tbar")

    def test_reserved_name_raises(self):
        with pytest.raises(ValueError, match="reserved"):
            validate_world_name("CON")

    def test_reserved_name_case_insensitive(self):
        with pytest.raises(ValueError, match="reserved"):
            validate_world_name("nul")

    def test_reserved_com_port(self):
        with pytest.raises(ValueError, match="reserved"):
            validate_world_name("COM1")


class TestConfigManagerRoundTrip:
    def test_save_load_round_trip(self, tmp_path):
        mgr = ConfigManager(config_dir=tmp_path)
        data = {"version": 1, "host": "example.com", "port": 4000}
        path = tmp_path / "test.json"
        mgr.save(path, data)
        loaded = mgr.load(path, {})
        assert loaded == data

    def test_atomic_write_uses_tmp(self, tmp_path):
        mgr = ConfigManager(config_dir=tmp_path)
        path = tmp_path / "test.json"
        mgr.save(path, {"version": 1})
        # .tmp should not exist after save
        assert not path.with_suffix(".tmp").exists()
        assert path.exists()

    def test_creates_parent_dirs(self, tmp_path):
        mgr = ConfigManager(config_dir=tmp_path)
        path = tmp_path / "deep" / "nested" / "config.json"
        mgr.save(path, {"version": 1})
        assert path.exists()


class TestConfigManagerDefaults:
    def test_missing_file_returns_defaults(self, tmp_path):
        mgr = ConfigManager(config_dir=tmp_path)
        path = tmp_path / "nonexistent.json"
        defaults = {"version": 1, "key": "value"}
        result = mgr.load(path, defaults)
        assert result == defaults

    def test_corrupt_json_returns_defaults(self, tmp_path):
        mgr = ConfigManager(config_dir=tmp_path)
        path = tmp_path / "corrupt.json"
        path.write_text("{truncated", encoding="utf-8")
        defaults = {"version": 1, "fallback": True}
        result = mgr.load(path, defaults)
        assert result == defaults

    def test_binary_garbage_returns_defaults(self, tmp_path):
        mgr = ConfigManager(config_dir=tmp_path)
        path = tmp_path / "garbage.json"
        path.write_bytes(b"\x00\xff\xfe\x80")
        defaults = {"version": 1}
        result = mgr.load(path, defaults)
        assert result == defaults

    def test_non_object_returns_defaults(self, tmp_path):
        mgr = ConfigManager(config_dir=tmp_path)
        path = tmp_path / "array.json"
        path.write_text("[1, 2, 3]", encoding="utf-8")
        defaults = {"version": 1}
        result = mgr.load(path, defaults)
        assert result == defaults

    def test_missing_version_returns_defaults(self, tmp_path):
        mgr = ConfigManager(config_dir=tmp_path)
        path = tmp_path / "noversion.json"
        path.write_text('{"host": "example.com"}', encoding="utf-8")
        defaults = {"version": 1}
        result = mgr.load(path, defaults)
        assert result == defaults


class TestConfigManagerWorlds:
    def test_world_config_round_trip(self, tmp_path):
        mgr = ConfigManager(config_dir=tmp_path)
        config = dict(DEFAULT_WORLD_CONFIG)
        config["host"] = "test.mud.com"
        config["port"] = 4000
        mgr.save_world_config("testworld", config)
        loaded = mgr.load_world_config("testworld")
        assert loaded["host"] == "test.mud.com"
        assert loaded["port"] == 4000

    def test_missing_world_returns_defaults(self, tmp_path):
        mgr = ConfigManager(config_dir=tmp_path)
        loaded = mgr.load_world_config("nonexistent")
        assert loaded == DEFAULT_WORLD_CONFIG

    def test_list_worlds_empty(self, tmp_path):
        mgr = ConfigManager(config_dir=tmp_path)
        assert mgr.list_worlds() == []

    def test_list_worlds(self, tmp_path):
        mgr = ConfigManager(config_dir=tmp_path)
        (tmp_path / "worlds" / "beta").mkdir(parents=True)
        (tmp_path / "worlds" / "alpha").mkdir(parents=True)
        # File should not be listed
        (tmp_path / "worlds" / "not_a_dir.txt").write_text("")
        assert mgr.list_worlds() == ["alpha", "beta"]


class TestConfigManagerSettings:
    def test_settings_round_trip(self, tmp_path):
        mgr = ConfigManager(config_dir=tmp_path)
        settings = dict(DEFAULT_SETTINGS)
        settings["active_world"] = "mymud"
        mgr.save_settings(settings)
        loaded = mgr.load_settings()
        assert loaded["active_world"] == "mymud"

    def test_missing_settings_returns_defaults(self, tmp_path):
        mgr = ConfigManager(config_dir=tmp_path)
        loaded = mgr.load_settings()
        assert loaded == DEFAULT_SETTINGS
