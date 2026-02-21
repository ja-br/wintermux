"""Tests for core.history module."""

from pathlib import Path

from wintermux.core.history import CommandHistory


class TestCommandHistory:
    def test_add_and_len(self):
        h = CommandHistory()
        h.add("look")
        h.add("north")
        assert len(h) == 2

    def test_skip_empty(self):
        h = CommandHistory()
        h.add("")
        assert len(h) == 0

    def test_skip_consecutive_duplicates(self):
        h = CommandHistory()
        h.add("look")
        h.add("look")
        assert len(h) == 1

    def test_non_consecutive_duplicates_kept(self):
        h = CommandHistory()
        h.add("look")
        h.add("north")
        h.add("look")
        assert len(h) == 3

    def test_navigate_up_basic(self):
        h = CommandHistory()
        h.add("one")
        h.add("two")
        h.add("three")
        assert h.navigate_up("") == "three"
        assert h.navigate_up("") == "two"
        assert h.navigate_up("") == "one"
        # At oldest, stays there
        assert h.navigate_up("") == "one"

    def test_navigate_down_basic(self):
        h = CommandHistory()
        h.add("one")
        h.add("two")
        # Navigate up twice
        h.navigate_up("")
        h.navigate_up("")
        # Now navigate down
        assert h.navigate_down("") == "two"
        # Past end restores saved input
        assert h.navigate_down("") == ""

    def test_preserves_current_input(self):
        h = CommandHistory()
        h.add("old")
        result = h.navigate_up("partial")
        assert result == "old"
        # Navigate down should restore "partial"
        assert h.navigate_down("") == "partial"

    def test_navigate_empty_history(self):
        h = CommandHistory()
        assert h.navigate_up("typing") == "typing"
        assert h.navigate_down("typing") == "typing"

    def test_add_resets_navigation(self):
        h = CommandHistory()
        h.add("first")
        h.add("second")
        h.navigate_up("")  # at "second"
        h.navigate_up("")  # at "first"
        h.add("third")  # resets position
        assert h.navigate_up("") == "third"

    def test_maxlen(self):
        h = CommandHistory(maxlen=3)
        for i in range(5):
            h.add(str(i))
        assert len(h) == 3
        # Oldest should be gone
        assert h.navigate_up("") == "4"
        assert h.navigate_up("") == "3"
        assert h.navigate_up("") == "2"


class TestHistoryPersistence:
    def test_save_load_round_trip(self, tmp_path: Path):
        path = tmp_path / "history.json"
        h1 = CommandHistory()
        h1.add("look")
        h1.add("north")
        h1.add("inventory")
        h1.save(path)

        h2 = CommandHistory()
        h2.load(path)
        assert len(h2) == 3
        assert h2.navigate_up("") == "inventory"
        assert h2.navigate_up("") == "north"
        assert h2.navigate_up("") == "look"

    def test_load_missing_file(self, tmp_path: Path):
        path = tmp_path / "nonexistent.json"
        h = CommandHistory()
        h.load(path)
        assert len(h) == 0

    def test_load_corrupt_json(self, tmp_path: Path):
        path = tmp_path / "history.json"
        path.write_text("{broken json!!!", encoding="utf-8")
        h = CommandHistory()
        h.load(path)
        assert len(h) == 0

    def test_load_binary_garbage(self, tmp_path: Path):
        path = tmp_path / "history.json"
        path.write_bytes(b"\x00\xff\xfe\x80")
        h = CommandHistory()
        h.load(path)
        assert len(h) == 0

    def test_load_wrong_schema_no_entries(self, tmp_path: Path):
        path = tmp_path / "history.json"
        path.write_text('{"version": 1}', encoding="utf-8")
        h = CommandHistory()
        h.load(path)
        assert len(h) == 0

    def test_load_entries_not_list(self, tmp_path: Path):
        path = tmp_path / "history.json"
        path.write_text('{"version": 1, "entries": "not a list"}', encoding="utf-8")
        h = CommandHistory()
        h.load(path)
        assert len(h) == 0

    def test_load_filters_non_strings(self, tmp_path: Path):
        path = tmp_path / "history.json"
        path.write_text(
            '{"version": 1, "entries": ["look", 42, null, "", "north"]}',
            encoding="utf-8",
        )
        h = CommandHistory()
        h.load(path)
        assert len(h) == 2
        assert h.navigate_up("") == "north"
        assert h.navigate_up("") == "look"

    def test_load_honors_maxlen(self, tmp_path: Path):
        path = tmp_path / "history.json"
        h1 = CommandHistory()
        for i in range(100):
            h1.add(f"cmd{i}")
        h1.save(path)

        h2 = CommandHistory(maxlen=5)
        h2.load(path)
        assert len(h2) == 5
        assert h2.navigate_up("") == "cmd99"

    def test_save_creates_parent_dirs(self, tmp_path: Path):
        path = tmp_path / "deep" / "nested" / "history.json"
        h = CommandHistory()
        h.add("test")
        h.save(path)
        assert path.exists()

    def test_save_atomic_via_tmp(self, tmp_path: Path):
        path = tmp_path / "history.json"
        h = CommandHistory()
        h.add("test")
        h.save(path)
        # No .tmp file left behind
        assert not path.with_suffix(".tmp").exists()
        assert path.exists()

    def test_json_special_characters(self, tmp_path: Path):
        path = tmp_path / "history.json"
        h1 = CommandHistory()
        h1.add('say "hello"')
        h1.add("path\\to\\file")
        h1.add("slash/command")
        h1.save(path)

        h2 = CommandHistory()
        h2.load(path)
        assert len(h2) == 3
        assert h2.navigate_up("") == "slash/command"
        assert h2.navigate_up("") == "path\\to\\file"
        assert h2.navigate_up("") == 'say "hello"'

    def test_unicode_round_trip(self, tmp_path: Path):
        path = tmp_path / "history.json"
        h1 = CommandHistory()
        h1.add("say こんにちは")
        h1.add("emote 🎮")
        h1.save(path)

        h2 = CommandHistory()
        h2.load(path)
        assert len(h2) == 2
        assert h2.navigate_up("") == "emote 🎮"
        assert h2.navigate_up("") == "say こんにちは"

    def test_load_not_a_dict(self, tmp_path: Path):
        path = tmp_path / "history.json"
        path.write_text("[1, 2, 3]", encoding="utf-8")
        h = CommandHistory()
        h.load(path)
        assert len(h) == 0
