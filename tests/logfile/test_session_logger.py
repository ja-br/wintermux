"""Tests for SessionLogger — file-based session logging."""

import re
from pathlib import Path

from wintermux.core.text import Line, TextSpan
from wintermux.logfile.session_logger import SessionLogger


class TestSessionLoggerBasic:
    def test_open_creates_log_file(self, tmp_path: Path):
        logger = SessionLogger(tmp_path)
        logger.open("testmud", "mud.example.com", 4000)

        log_files = list(tmp_path.glob("*.log"))
        assert len(log_files) == 1
        assert log_files[0].name.endswith(".log")
        logger.close()

    def test_open_creates_log_dir(self, tmp_path: Path):
        log_dir = tmp_path / "deep" / "nested" / "logs"
        logger = SessionLogger(log_dir)
        logger.open("testmud", "host", 23)
        assert log_dir.is_dir()
        logger.close()

    def test_session_header_written(self, tmp_path: Path):
        logger = SessionLogger(tmp_path)
        logger.open("testmud", "mud.example.com", 4000)
        logger.close()

        log_file = list(tmp_path.glob("*.log"))[0]
        content = log_file.read_text(encoding="utf-8")
        assert "Session started:" in content
        assert "testmud" in content
        assert "mud.example.com:4000" in content
        assert "=" * 60 in content

    def test_session_footer_written(self, tmp_path: Path):
        logger = SessionLogger(tmp_path)
        logger.open("testmud", "host", 23)
        logger.close()

        log_file = list(tmp_path.glob("*.log"))[0]
        content = log_file.read_text(encoding="utf-8")
        assert "Session ended:" in content

    def test_log_line_with_timestamp(self, tmp_path: Path):
        logger = SessionLogger(tmp_path)
        logger.open("testmud", "host", 23)

        line = Line(spans=[TextSpan(text="Hello World")])
        logger.log_line(line)
        logger.close()

        log_file = list(tmp_path.glob("*.log"))[0]
        content = log_file.read_text(encoding="utf-8")
        # Check [HH:MM:SS] format
        assert re.search(r"\[\d{2}:\d{2}:\d{2}\] Hello World", content)

    def test_log_line_always_logs(self, tmp_path: Path):
        """Logger itself logs all lines; filtering is handled by Session._deliver_line."""
        logger = SessionLogger(tmp_path)
        logger.open("testmud", "host", 23)

        line = Line(spans=[TextSpan(text="logged")])
        logger.log_line(line)
        logger.close()

        log_file = list(tmp_path.glob("*.log"))[0]
        content = log_file.read_text(encoding="utf-8")
        assert "logged" in content

    def test_log_line_before_open_is_noop(self, tmp_path: Path):
        logger = SessionLogger(tmp_path)
        line = Line(spans=[TextSpan(text="orphan")])
        # Should not raise
        logger.log_line(line)

    def test_close_without_open_is_noop(self, tmp_path: Path):
        logger = SessionLogger(tmp_path)
        # Should not raise
        logger.close()

    def test_close_idempotent(self, tmp_path: Path):
        logger = SessionLogger(tmp_path)
        logger.open("testmud", "host", 23)
        logger.close()
        logger.close()  # Should not raise

    def test_header_without_world_name(self, tmp_path: Path):
        logger = SessionLogger(tmp_path)
        logger.open("", "mud.example.com", 4000)
        logger.close()

        log_file = list(tmp_path.glob("*.log"))[0]
        content = log_file.read_text(encoding="utf-8")
        # Should fall back to host:port as label
        assert "mud.example.com:4000" in content


class TestSessionLoggerAppendMode:
    def test_append_does_not_truncate(self, tmp_path: Path):
        logger = SessionLogger(tmp_path)

        # First session
        logger.open("testmud", "host", 23)
        line1 = Line(spans=[TextSpan(text="First session line")])
        logger.log_line(line1)
        logger.close()

        # Second session (same day, same file)
        logger.open("testmud", "host", 23)
        line2 = Line(spans=[TextSpan(text="Second session line")])
        logger.log_line(line2)
        logger.close()

        log_file = list(tmp_path.glob("*.log"))[0]
        content = log_file.read_text(encoding="utf-8")
        assert "First session line" in content
        assert "Second session line" in content
        assert content.count("Session started:") == 2
        assert content.count("Session ended:") == 2

    def test_multiple_lines_logged_in_order(self, tmp_path: Path):
        logger = SessionLogger(tmp_path)
        logger.open("testmud", "host", 23)

        for i in range(5):
            line = Line(spans=[TextSpan(text=f"Line {i}")])
            logger.log_line(line)
        logger.close()

        log_file = list(tmp_path.glob("*.log"))[0]
        content = log_file.read_text(encoding="utf-8")
        for i in range(5):
            assert f"Line {i}" in content

        # Verify order
        positions = [content.index(f"Line {i}") for i in range(5)]
        assert positions == sorted(positions)


class TestSessionLoggerPlainText:
    def test_multi_span_line_logged_as_plain_text(self, tmp_path: Path):
        logger = SessionLogger(tmp_path)
        logger.open("testmud", "host", 23)

        line = Line(spans=[
            TextSpan(text="Red ", fg=(255, 0, 0)),
            TextSpan(text="Blue", fg=(0, 0, 255)),
        ])
        logger.log_line(line)
        logger.close()

        log_file = list(tmp_path.glob("*.log"))[0]
        content = log_file.read_text(encoding="utf-8")
        assert "Red Blue" in content

    def test_prompt_line_logged(self, tmp_path: Path):
        logger = SessionLogger(tmp_path)
        logger.open("testmud", "host", 23)

        line = Line(spans=[TextSpan(text="HP:100> ")], is_prompt=True)
        logger.log_line(line)
        logger.close()

        log_file = list(tmp_path.glob("*.log"))[0]
        content = log_file.read_text(encoding="utf-8")
        assert "HP:100> " in content


class TestSessionLoggerSafetyNet:
    def test_del_closes_file_when_atexit_not_registered(self, tmp_path: Path):
        """__del__ safety net closes file if atexit didn't register (or was unregistered)."""
        logger = SessionLogger(tmp_path)
        logger.open("testmud", "host", 23)
        file_obj = logger._file
        assert not file_obj.closed
        # Simulate what happens if atexit ref is cleared but close() wasn't called
        import atexit
        atexit.unregister(logger.close)
        logger._registered_atexit = False
        del logger
        assert file_obj.closed
