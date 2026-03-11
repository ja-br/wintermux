"""ActionExecutor — executes trigger actions on matched lines."""

from __future__ import annotations

import logging
from typing import Callable

from wintermux.automation.models import TriggerActionType, TriggerMatch
from wintermux.automation.pattern import expand_variables, substitute_captures
from wintermux.core.text import Line, TextSpan

logger = logging.getLogger(__name__)


class ActionExecutor:
    """Executes trigger actions, modifying lines and sending commands."""

    def __init__(
        self,
        on_send: Callable[[str], None],
        on_script: Callable[[str, list], None] | None = None,
        variables: dict[str, str] | None = None,
    ) -> None:
        self._on_send = on_send
        self._on_script = on_script
        self._variables = variables if variables is not None else {}

    def execute(self, line: Line, matches: list[TriggerMatch]) -> Line:
        """Execute all actions for the given matches. Modifies line in place."""
        for match in matches:
            for action in match.trigger.actions:
                try:
                    self._execute_action(line, match, action)
                except Exception:
                    logger.exception(
                        "Action %s on trigger %r failed",
                        action.action_type.value,
                        match.trigger.name,
                    )
        return line

    def _execute_action(self, line, match, action):
        at = action.action_type

        if at == TriggerActionType.SEND:
            text = substitute_captures(action.value, match.captures)
            if match.trigger.expand_variables and self._variables:
                text = expand_variables(text, self._variables)
            self._on_send(text)

        elif at == TriggerActionType.HIGHLIGHT:
            self._apply_highlight(line, action)

        elif at == TriggerActionType.HIGHLIGHT_WORD:
            self._apply_highlight_word(line, match, action)

        elif at == TriggerActionType.OMIT_FROM_OUTPUT:
            line.omitted = True

        elif at == TriggerActionType.OMIT_FROM_LOG:
            line.log_omitted = True

        elif at == TriggerActionType.SCRIPT:
            if self._on_script is not None:
                self._on_script(action.value, match.captures)

        elif at == TriggerActionType.SOUND:
            pass  # Deferred to M4+

    @staticmethod
    def _apply_highlight(line: Line, action) -> None:
        """Apply highlight colors/bold to all spans in the line."""
        for span in line.spans:
            if action.fg is not None:
                span.fg = action.fg
                span.fg_palette_index = None
            if action.bg is not None:
                span.bg = action.bg
                span.bg_palette_index = None
            if action.bold is not None:
                span.bold = action.bold

    @staticmethod
    def _apply_highlight_word(line: Line, match: TriggerMatch, action) -> None:
        """Split spans to highlight only the matched text."""
        target = match.matched_text
        if not target:
            return

        new_spans: list[TextSpan] = []
        for span in line.spans:
            text = span.text
            if target not in text:
                new_spans.append(span)
                continue

            # Split this span around the target
            remaining = text
            while target in remaining:
                idx = remaining.index(target)
                if idx > 0:
                    new_spans.append(TextSpan(
                        text=remaining[:idx],
                        fg=span.fg, bg=span.bg,
                        bold=span.bold, italic=span.italic,
                        underline=span.underline, strikethrough=span.strikethrough,
                        reverse=span.reverse, link_url=span.link_url,
                        fg_palette_index=span.fg_palette_index,
                        bg_palette_index=span.bg_palette_index,
                    ))
                # The highlighted part — clear palette index where action overrides
                new_spans.append(TextSpan(
                    text=target,
                    fg=action.fg if action.fg is not None else span.fg,
                    bg=action.bg if action.bg is not None else span.bg,
                    bold=action.bold if action.bold is not None else span.bold,
                    italic=span.italic,
                    underline=span.underline, strikethrough=span.strikethrough,
                    reverse=span.reverse, link_url=span.link_url,
                    fg_palette_index=None if action.fg is not None else span.fg_palette_index,
                    bg_palette_index=None if action.bg is not None else span.bg_palette_index,
                ))
                remaining = remaining[idx + len(target):]
            if remaining:
                new_spans.append(TextSpan(
                    text=remaining,
                    fg=span.fg, bg=span.bg,
                    bold=span.bold, italic=span.italic,
                    underline=span.underline, strikethrough=span.strikethrough,
                    reverse=span.reverse, link_url=span.link_url,
                    fg_palette_index=span.fg_palette_index,
                    bg_palette_index=span.bg_palette_index,
                ))

        line.spans = new_spans
