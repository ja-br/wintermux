"""Tests for ActionExecutor."""

from wintermux.automation.actions import ActionExecutor
from wintermux.automation.models import (
    TriggerAction,
    TriggerActionType,
    TriggerDef,
    TriggerMatch,
)
from wintermux.core.text import Line, TextSpan


def _line(text: str) -> Line:
    return Line(spans=[TextSpan(text=text)])


def _match(trigger: TriggerDef, text: str, captures: list[str] | None = None) -> TriggerMatch:
    return TriggerMatch(trigger=trigger, matched_text=text, captures=captures or [])


class TestSendAction:
    def test_send_calls_on_send(self):
        sent = []
        executor = ActionExecutor(on_send=lambda t: sent.append(t))
        trigger = TriggerDef(
            name="reply", pattern="*",
            actions=[TriggerAction(action_type=TriggerActionType.SEND, value="hello")],
        )
        match = _match(trigger, "test")
        executor.execute(_line("test"), [match])
        assert sent == ["hello"]

    def test_send_substitutes_captures(self):
        sent = []
        executor = ActionExecutor(on_send=lambda t: sent.append(t))
        trigger = TriggerDef(
            name="reply", pattern="* says *",
            actions=[TriggerAction(action_type=TriggerActionType.SEND, value="say hi to %1")],
        )
        match = _match(trigger, "Bob says hello", ["Bob", "hello"])
        executor.execute(_line("Bob says hello"), [match])
        assert sent == ["say hi to Bob"]


class TestSendWithExpandVariables:
    def test_send_expands_variables(self):
        sent = []
        executor = ActionExecutor(
            on_send=lambda t: sent.append(t),
            variables={"target": "dragon"},
        )
        trigger = TriggerDef(
            name="reply", pattern="*", expand_variables=True,
            actions=[TriggerAction(action_type=TriggerActionType.SEND, value="kill @target")],
        )
        match = _match(trigger, "test")
        executor.execute(_line("test"), [match])
        assert sent == ["kill dragon"]

    def test_send_no_expand_without_flag(self):
        sent = []
        executor = ActionExecutor(
            on_send=lambda t: sent.append(t),
            variables={"target": "dragon"},
        )
        trigger = TriggerDef(
            name="reply", pattern="*",
            actions=[TriggerAction(action_type=TriggerActionType.SEND, value="kill @target")],
        )
        match = _match(trigger, "test")
        executor.execute(_line("test"), [match])
        assert sent == ["kill @target"]


class TestHighlightAction:
    def test_highlight_changes_span_colors(self):
        executor = ActionExecutor(on_send=lambda t: None)
        trigger = TriggerDef(
            name="danger", pattern="*",
            actions=[TriggerAction(
                action_type=TriggerActionType.HIGHLIGHT,
                fg=(255, 0, 0), bg=(0, 0, 0), bold=True,
            )],
        )
        line = _line("danger zone")
        match = _match(trigger, "danger zone")
        executor.execute(line, [match])
        assert line.spans[0].fg == (255, 0, 0)
        assert line.spans[0].bg == (0, 0, 0)
        assert line.spans[0].bold is True

    def test_highlight_partial_attributes(self):
        """Only specified attributes are changed."""
        executor = ActionExecutor(on_send=lambda t: None)
        trigger = TriggerDef(
            name="x", pattern="*",
            actions=[TriggerAction(
                action_type=TriggerActionType.HIGHLIGHT,
                fg=(0, 255, 0),
            )],
        )
        line = Line(spans=[TextSpan(text="test", fg=(100, 100, 100), bold=True)])
        match = _match(trigger, "test")
        executor.execute(line, [match])
        assert line.spans[0].fg == (0, 255, 0)
        assert line.spans[0].bold is True  # unchanged


class TestHighlightWordAction:
    def test_splits_spans(self):
        executor = ActionExecutor(on_send=lambda t: None)
        trigger = TriggerDef(
            name="word", pattern="danger",
            actions=[TriggerAction(
                action_type=TriggerActionType.HIGHLIGHT_WORD,
                fg=(255, 0, 0),
            )],
        )
        line = Line(spans=[TextSpan(text="There is danger ahead")])
        match = _match(trigger, "danger")
        executor.execute(line, [match])
        # Should have 3 spans: "There is ", "danger", " ahead"
        assert len(line.spans) == 3
        assert line.spans[0].text == "There is "
        assert line.spans[1].text == "danger"
        assert line.spans[1].fg == (255, 0, 0)
        assert line.spans[2].text == " ahead"

    def test_highlight_word_at_start(self):
        executor = ActionExecutor(on_send=lambda t: None)
        trigger = TriggerDef(
            name="word", pattern="Hello",
            actions=[TriggerAction(
                action_type=TriggerActionType.HIGHLIGHT_WORD,
                fg=(0, 255, 0),
            )],
        )
        line = Line(spans=[TextSpan(text="Hello world")])
        match = _match(trigger, "Hello")
        executor.execute(line, [match])
        assert len(line.spans) == 2
        assert line.spans[0].text == "Hello"
        assert line.spans[0].fg == (0, 255, 0)

    def test_highlight_word_at_end(self):
        executor = ActionExecutor(on_send=lambda t: None)
        trigger = TriggerDef(
            name="word", pattern="world",
            actions=[TriggerAction(
                action_type=TriggerActionType.HIGHLIGHT_WORD,
                fg=(0, 0, 255),
            )],
        )
        line = Line(spans=[TextSpan(text="Hello world")])
        match = _match(trigger, "world")
        executor.execute(line, [match])
        assert len(line.spans) == 2
        assert line.spans[1].text == "world"
        assert line.spans[1].fg == (0, 0, 255)


class TestOmitActions:
    def test_omit_from_output(self):
        executor = ActionExecutor(on_send=lambda t: None)
        trigger = TriggerDef(
            name="omit", pattern="*",
            actions=[TriggerAction(action_type=TriggerActionType.OMIT_FROM_OUTPUT)],
        )
        line = _line("secret")
        match = _match(trigger, "secret")
        executor.execute(line, [match])
        assert line.omitted is True

    def test_omit_from_log(self):
        executor = ActionExecutor(on_send=lambda t: None)
        trigger = TriggerDef(
            name="omit_log", pattern="*",
            actions=[TriggerAction(action_type=TriggerActionType.OMIT_FROM_LOG)],
        )
        line = _line("private")
        match = _match(trigger, "private")
        executor.execute(line, [match])
        assert line.log_omitted is True


class TestScriptAction:
    def test_script_calls_on_script(self):
        calls = []
        executor = ActionExecutor(
            on_send=lambda t: None,
            on_script=lambda fn, caps: calls.append((fn, caps)),
        )
        trigger = TriggerDef(
            name="script", pattern="*",
            actions=[TriggerAction(action_type=TriggerActionType.SCRIPT, value="on_trigger")],
        )
        match = _match(trigger, "test", ["cap1"])
        executor.execute(_line("test"), [match])
        assert calls == [("on_trigger", ["cap1"])]

    def test_script_no_callback_is_noop(self):
        executor = ActionExecutor(on_send=lambda t: None, on_script=None)
        trigger = TriggerDef(
            name="script", pattern="*",
            actions=[TriggerAction(action_type=TriggerActionType.SCRIPT, value="fn")],
        )
        match = _match(trigger, "test")
        # Should not raise
        executor.execute(_line("test"), [match])


class TestHighlightPaletteIndex:
    """Tests for palette index clearing in highlight actions."""

    def test_highlight_clears_fg_palette_index(self):
        executor = ActionExecutor(on_send=lambda t: None)
        trigger = TriggerDef(
            name="hl", pattern="*",
            actions=[TriggerAction(
                action_type=TriggerActionType.HIGHLIGHT,
                fg=(255, 0, 0),
            )],
        )
        line = Line(spans=[TextSpan(text="test", fg=(187, 0, 0), fg_palette_index=1)])
        match = _match(trigger, "test")
        executor.execute(line, [match])
        assert line.spans[0].fg == (255, 0, 0)
        assert line.spans[0].fg_palette_index is None

    def test_highlight_clears_bg_palette_index(self):
        executor = ActionExecutor(on_send=lambda t: None)
        trigger = TriggerDef(
            name="hl", pattern="*",
            actions=[TriggerAction(
                action_type=TriggerActionType.HIGHLIGHT,
                bg=(0, 0, 255),
            )],
        )
        line = Line(spans=[TextSpan(text="test", bg=(0, 0, 187), bg_palette_index=4)])
        match = _match(trigger, "test")
        executor.execute(line, [match])
        assert line.spans[0].bg == (0, 0, 255)
        assert line.spans[0].bg_palette_index is None

    def test_highlight_preserves_palette_index_when_not_overridden(self):
        executor = ActionExecutor(on_send=lambda t: None)
        trigger = TriggerDef(
            name="hl", pattern="*",
            actions=[TriggerAction(
                action_type=TriggerActionType.HIGHLIGHT,
                bold=True,
            )],
        )
        line = Line(spans=[TextSpan(text="test", fg=(187, 0, 0), fg_palette_index=1)])
        match = _match(trigger, "test")
        executor.execute(line, [match])
        assert line.spans[0].fg_palette_index == 1  # Not cleared

    def test_highlight_word_clears_palette_index_on_match(self):
        executor = ActionExecutor(on_send=lambda t: None)
        trigger = TriggerDef(
            name="word", pattern="danger",
            actions=[TriggerAction(
                action_type=TriggerActionType.HIGHLIGHT_WORD,
                fg=(255, 0, 0),
            )],
        )
        line = Line(spans=[TextSpan(
            text="There is danger ahead",
            fg=(0, 187, 0), fg_palette_index=2,
        )])
        match = _match(trigger, "danger")
        executor.execute(line, [match])
        # Non-highlighted parts keep palette index
        assert line.spans[0].fg_palette_index == 2
        assert line.spans[2].fg_palette_index == 2
        # Highlighted part has cleared palette index
        assert line.spans[1].fg_palette_index is None
        assert line.spans[1].fg == (255, 0, 0)

    def test_highlight_word_preserves_palette_index_when_no_fg_override(self):
        executor = ActionExecutor(on_send=lambda t: None)
        trigger = TriggerDef(
            name="word", pattern="danger",
            actions=[TriggerAction(
                action_type=TriggerActionType.HIGHLIGHT_WORD,
                bold=True,
            )],
        )
        line = Line(spans=[TextSpan(
            text="There is danger ahead",
            fg=(187, 0, 0), fg_palette_index=1,
        )])
        match = _match(trigger, "danger")
        executor.execute(line, [match])
        # All parts should keep palette index since fg wasn't overridden
        for span in line.spans:
            assert span.fg_palette_index == 1


class TestFailedAction:
    def test_failed_action_doesnt_prevent_remaining(self):
        sent = []
        executor = ActionExecutor(on_send=lambda t: sent.append(t))
        trigger = TriggerDef(
            name="multi", pattern="*",
            actions=[
                TriggerAction(action_type=TriggerActionType.SCRIPT, value="bad_fn"),
                TriggerAction(action_type=TriggerActionType.SEND, value="hello"),
            ],
        )
        # Script with None callback won't fail, but let's test with a bad highlight
        # Actually, use on_script that raises
        executor2 = ActionExecutor(
            on_send=lambda t: sent.append(t),
            on_script=lambda fn, caps: (_ for _ in ()).throw(RuntimeError("boom")),
        )
        match = _match(trigger, "test")
        executor2.execute(_line("test"), [match])
        assert sent == ["hello"]
