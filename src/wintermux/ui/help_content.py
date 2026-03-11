"""Help topic definitions for the built-in help system."""

from __future__ import annotations

from typing import NamedTuple

from wintermux.ui import theme


class HelpTopic(NamedTuple):
    title: str
    content: str  # HTML


def _h2(text: str) -> str:
    return f'<h2 style="color: {theme.MAUVE.hex}; margin-top: 12px;">{text}</h2>'


def _h3(text: str) -> str:
    return f'<h3 style="color: {theme.LAVENDER.hex}; margin-top: 10px;">{text}</h3>'


def _code(text: str) -> str:
    return (
        f'<code style="background: {theme.SURFACE0.hex}; color: {theme.LAVENDER.hex};'
        f' padding: 1px 4px;">{text}</code>'
    )


def _kbd(text: str) -> str:
    return (
        f'<kbd style="background: {theme.SURFACE1.hex}; color: {theme.FG.hex};'
        f' padding: 1px 5px; border: 1px solid {theme.BORDER.hex};">{text}</kbd>'
    )


def _table(headers: list[str], rows: list[list[str]]) -> str:
    hdr = "".join(
        f'<th style="text-align: left; padding: 4px 10px;'
        f' border-bottom: 1px solid {theme.BORDER.hex}; color: {theme.MAUVE.hex};">{h}</th>'
        for h in headers
    )
    body = ""
    for row in rows:
        cells = "".join(
            f'<td style="padding: 4px 10px; border-bottom: 1px solid {theme.SURFACE0.hex};">{c}</td>'
            for c in row
        )
        body += f"<tr>{cells}</tr>"
    return f'<table style="border-collapse: collapse; width: 100%;"><tr>{hdr}</tr>{body}</table>'


TOPICS: list[HelpTopic] = [
    # 1. Getting Started
    HelpTopic(
        title="Getting Started",
        content="".join([
            _h2("Getting Started"),
            "<p>Welcome to <b>winterMUX</b>, a cross-platform MUD/MUSH/MUCK/MOO client.</p>",
            _h3("Quick Start"),
            "<p>The fastest way to connect:</p>",
            '<ol style="border: none;">',
            f"<li>Use {_kbd('Ctrl+K')} or <b>Connection &gt; Quick Connect</b> to open the Quick Connect dialog.</li>",
            "<li>Enter the server hostname and port number.</li>",
            "<li>Click <b>OK</b> to connect.</li>",
            "</ol>",
            _h3("Opening a Saved World"),
            "<p>If you have previously saved world configurations:</p>",
            "<ol>",
            f"<li>Use {_kbd('Ctrl+O')} or <b>File &gt; Open World</b>.</li>",
            "<li>Select a world from the list and click <b>Open</b>.</li>",
            "</ol>",
            _h3("Creating a New World"),
            "<p>Use <b>File &gt; New World</b> to create a world configuration with "
            "connection details, display settings, and automation rules that persist between sessions.</p>",
        ]),
    ),
    # 2. Connecting
    HelpTopic(
        title="Connecting",
        content="".join([
            _h2("Connecting"),
            _h3("Quick Connect"),
            f"<p>{_kbd('Ctrl+K')} opens the Quick Connect dialog. Enter a hostname and port, "
            "then click OK. You can optionally save the connection as a named world.</p>",
            _h3("World Properties"),
            "<p>For saved worlds, connection settings (host, port) are stored in the "
            "<b>Connection</b> tab of World Properties. Open it via "
            "<b>Game &gt; Configure &gt; World Properties</b> or the toolbar <b>Properties</b> button.</p>",
            _h3("Auto-Connect"),
            "<p>Enable <b>Connection &gt; Autoconnect</b> to automatically connect when opening a world. "
            "This setting is saved per world.</p>",
            _h3("Auto-Login"),
            "<p>World Properties can store login credentials. Passwords are stored securely in "
            "your operating system's keychain \u2014 never in plain text config files.</p>",
            _h3("Reconnection"),
            "<p>If you get disconnected, use <b>Connection &gt; Connect</b> or the toolbar "
            "<b>Connect</b> button to reconnect to the same server.</p>",
        ]),
    ),
    # 3. World Properties
    HelpTopic(
        title="World Properties",
        content="".join([
            _h2("World Properties"),
            "<p>World Properties stores per-world configuration. Open it from "
            "<b>Game &gt; Configure &gt; World Properties</b>, the toolbar <b>Properties</b> button, "
            "or right-click a tab and choose <b>Properties</b>.</p>",
            _h3("Connection Tab"),
            "<p>Configure the server hostname, port, character name, and password. "
            "Passwords are stored in your OS keychain for security.</p>",
            _h3("Logging Tab"),
            "<p>Set the log file directory, enable timestamps in logs, "
            "and choose whether to append to or overwrite existing log files.</p>",
            _h3("Display Tab"),
            "<p>Configure the output font family and size, input font, "
            "default foreground/background colors, and ANSI color palette overrides.</p>",
            _h3("Applying Changes"),
            "<p>Click <b>Apply</b> to apply display changes immediately without closing the dialog. "
            "Click <b>OK</b> to save and close.</p>",
        ]),
    ),
    # 4. Output Display
    HelpTopic(
        title="Output Display",
        content="".join([
            _h2("Output Display"),
            "<p>The output area shows text received from the server with full ANSI color support.</p>",
            _h3("ANSI Colors"),
            "<p>winterMUX supports the standard 16-color ANSI palette, 256-color extended palette, "
            "and 24-bit true color (RGB). Colors can be customized per-world in World Properties.</p>",
            _h3("Text Attributes"),
            "<p>Supported attributes: <b>bold</b>, <i>italic</i>, <u>underline</u>, "
            "<s>strikethrough</s>, and reverse video.</p>",
            _h3("Scrolling"),
            "<p>Use the mouse wheel or scrollbar to scroll through output history. "
            "The output buffer holds up to 500,000 lines.</p>",
            _h3("Font Configuration"),
            "<p>Set the output font family and size in World Properties &gt; Display tab. "
            "A monospace font is recommended for proper alignment of MUD output.</p>",
        ]),
    ),
    # 5. Command Input
    HelpTopic(
        title="Command Input",
        content="".join([
            _h2("Command Input"),
            "<p>The command input area is at the bottom of each session tab.</p>",
            _h3("Sending Commands"),
            f"<p>Type a command and press {_kbd('Enter')} to send it to the server.</p>",
            _h3("Multi-line Input"),
            f"<p>Press {_kbd('Shift+Enter')} to insert a newline without sending. "
            "Each line will be sent as a separate command when you press Enter.</p>",
            _h3("Command Stacking"),
            f"<p>Use a semicolon ({_code(';')}) to send multiple commands on one line. "
            f"For example: {_code('north;look;inventory')} sends three separate commands.</p>",
            _h3("Focus"),
            "<p>Use <b>Display &gt; Activate Command Area</b> to focus the input field, "
            "or simply click in it.</p>",
        ]),
    ),
    # 6. Command History
    HelpTopic(
        title="Command History",
        content="".join([
            _h2("Command History"),
            _h3("Navigation"),
            f"<p>Press {_kbd('Up')} and {_kbd('Down')} arrow keys in the command input "
            "to cycle through previously sent commands.</p>",
            _h3("History Size"),
            "<p>Each world stores up to <b>5,000</b> commands in its history.</p>",
            _h3("Persistence"),
            "<p>Command history is saved per-world and persists between sessions. "
            "It is stored alongside the world configuration.</p>",
            _h3("Duplicate Handling"),
            "<p>Consecutive duplicate commands are not added to history. "
            "Sending the same command twice in a row only creates one history entry.</p>",
            _h3("Clearing History"),
            "<p>Use <b>Display &gt; Clear Command History</b> to erase the history for the active world.</p>",
        ]),
    ),
    # 7. Triggers
    HelpTopic(
        title="Triggers",
        content="".join([
            _h2("Triggers"),
            "<p>Triggers automatically respond to text received from the server. "
            "Open the editor from <b>Game &gt; Configure &gt; Triggers</b> or the toolbar.</p>",
            _h3("Fields"),
            _table(
                ["Field", "Description"],
                [
                    ["Pattern", "Text pattern to match against incoming lines"],
                    ["Match Type", "Wildcard, Regex, or Exact match"],
                    ["Sequence", "Execution order (lower = earlier, default 100)"],
                    ["Group", "Optional group name for organizing triggers"],
                    ["Enabled", "Whether the trigger is active"],
                ],
            ),
            _h3("Action Types"),
            _table(
                ["Action", "Description"],
                [
                    ["Send", "Send a command to the server"],
                    ["Highlight", "Change the color of the matched line"],
                    ["Omit", "Hide the line from the output display"],
                    ["Omit from Log", "Exclude the line from the session log"],
                ],
            ),
            _h3("Capture Groups"),
            f"<p>In Send actions, use {_code('%1')}, {_code('%2')}, etc. to reference "
            "text captured by wildcard (*) or regex groups in the pattern.</p>",
        ]),
    ),
    # 8. Aliases
    HelpTopic(
        title="Aliases",
        content="".join([
            _h2("Aliases"),
            "<p>Aliases transform commands before they are sent to the server. "
            "Open the editor from <b>Game &gt; Configure &gt; Aliases</b> or the toolbar.</p>",
            _h3("Fields"),
            _table(
                ["Field", "Description"],
                [
                    ["Pattern", "Text pattern to match against typed commands"],
                    ["Replacement", "The command(s) to send instead"],
                    ["Match Scope", "Match the full line or just the first word"],
                    ["Match Type", "Wildcard, Regex, or Exact match"],
                    ["Keep Evaluating", "Continue checking subsequent aliases after this one matches"],
                ],
            ),
            _h3("Example"),
            f"<p>Pattern: {_code('kl *')} &rarr; Replacement: {_code('kill %1')}<br>"
            f"Typing {_code('kl dragon')} sends {_code('kill dragon')} to the server.</p>",
        ]),
    ),
    # 9. Timers
    HelpTopic(
        title="Timers",
        content="".join([
            _h2("Timers"),
            "<p>Timers send commands at regular intervals. "
            "Open the editor from <b>Game &gt; Configure &gt; Timers</b> or the toolbar.</p>",
            _h3("Fields"),
            _table(
                ["Field", "Description"],
                [
                    ["Name", "A descriptive name for the timer"],
                    ["Interval", "Time between firings (seconds)"],
                    ["Command", "The command to send when the timer fires"],
                    ["One-shot", "Fire once then disable automatically"],
                    ["Active When Disconnected", "Keep running even when not connected"],
                    ["Enabled", "Whether the timer is currently active"],
                ],
            ),
            _h3("Reset All Timers"),
            "<p>Use <b>Game &gt; Reset All Timers</b> to restart all timer intervals from zero.</p>",
        ]),
    ),
    # 10. Macros
    HelpTopic(
        title="Macros",
        content="".join([
            _h2("Macros"),
            "<p>Macros bind keyboard keys to commands. "
            "Open the editor from <b>Game &gt; Configure &gt; Macros</b> or the toolbar.</p>",
            _h3("Key Bindings"),
            "<p>You can bind function keys (F1\u2013F12) and numpad keys to macros.</p>",
            _h3("Send Types"),
            _table(
                ["Type", "Description"],
                [
                    ["Send", "Send the command directly to the server"],
                    ["Insert", "Insert the text into the command input without sending"],
                ],
            ),
            _h3("Default Numpad Directions"),
            "<p>A common MUD setup maps the numpad to movement directions:</p>",
            _table(
                ["Key", "Direction"],
                [
                    ["Numpad 8", "north"],
                    ["Numpad 2", "south"],
                    ["Numpad 4", "west"],
                    ["Numpad 6", "east"],
                    ["Numpad 7", "northwest"],
                    ["Numpad 9", "northeast"],
                    ["Numpad 1", "southwest"],
                    ["Numpad 3", "southeast"],
                    ["Numpad 5", "look"],
                ],
            ),
        ]),
    ),
    # 11. Session Logging
    HelpTopic(
        title="Session Logging",
        content="".join([
            _h2("Session Logging"),
            "<p>winterMUX can log session output to text files.</p>",
            _h3("Enable/Disable"),
            "<p>Toggle logging from <b>File &gt; Log Session</b> or the toolbar <b>Log</b> button. "
            "The status bar shows a logging indicator when active.</p>",
            _h3("Configuration"),
            "<p>Configure log settings in <b>Game &gt; Configure &gt; Logging</b> "
            "(or the Logging tab in World Properties):</p>",
            "<ul>",
            "<li><b>Log directory</b> \u2014 where log files are saved</li>",
            "<li><b>Timestamps</b> \u2014 prepend timestamps to each line</li>",
            "<li><b>Append mode</b> \u2014 append to existing log files instead of overwriting</li>",
            "</ul>",
            _h3("Omit from Log"),
            "<p>Triggers with the <b>Omit from Log</b> action will exclude matched lines from "
            "the log file while still showing them in the output display.</p>",
        ]),
    ),
    # 12. Freeze & Scroll
    HelpTopic(
        title="Freeze & Scroll",
        content="".join([
            _h2("Freeze &amp; Scroll"),
            _h3("Freezing Output"),
            f"<p>Press {_kbd('Ctrl+P')} or use <b>Display &gt; Freeze Output</b> or the toolbar "
            "<b>Freeze</b> button to freeze the output display.</p>",
            _h3("What Freeze Does"),
            "<p>When frozen, new text from the server continues to be received and buffered, "
            "but the display stops auto-scrolling. This lets you read through previous output "
            "without being interrupted by new text.</p>",
            _h3("Status Bar Indicator"),
            "<p>The status bar shows a <b>PAUSED</b> indicator when output is frozen. "
            "Click the indicator to unfreeze.</p>",
            _h3("Unfreezing"),
            f"<p>Unfreeze by pressing {_kbd('Ctrl+P')} again, clicking the toolbar button, "
            "or clicking the status bar indicator. The display immediately scrolls to the latest output.</p>",
        ]),
    ),
    # 13. Multiple Worlds
    HelpTopic(
        title="Multiple Worlds",
        content="".join([
            _h2("Multiple Worlds"),
            "<p>winterMUX supports up to 10 simultaneous world connections, shown as tabs in the toolbar.</p>",
            _h3("Tab Switching"),
            f"<p>Use {_kbd('Ctrl+1')} through {_kbd('Ctrl+9')} to switch between tabs. "
            f"{_kbd('Ctrl+0')} switches to tab 10.</p>",
            _h3("Closing Worlds"),
            f"<p>Close the active world with <b>File &gt; Close World</b> ({_kbd('Ctrl+W')}) "
            "or right-click a tab and choose <b>Close</b>.</p>",
            _h3("Close All"),
            "<p>Use <b>Window &gt; Close All Worlds</b> to disconnect and close every open session.</p>",
            _h3("Tab Context Menu"),
            "<p>Right-click any tab for options: <b>Properties</b>, <b>Disconnect</b>, or <b>Close</b>.</p>",
        ]),
    ),
    # 14. Keyboard Shortcuts
    HelpTopic(
        title="Keyboard Shortcuts",
        content="".join([
            _h2("Keyboard Shortcuts"),
            _table(
                ["Shortcut", "Action"],
                [
                    [_kbd("Ctrl+K"), "Quick Connect"],
                    [_kbd("Ctrl+O"), "Open World"],
                    [_kbd("Ctrl+W"), "Close World"],
                    [_kbd("Ctrl+Q"), "Exit"],
                    [_kbd("Ctrl+C"), "Copy selection"],
                    [_kbd("Ctrl+V"), "Paste"],
                    [_kbd("Ctrl+A"), "Select All"],
                    [_kbd("Ctrl+P"), "Freeze/Unfreeze Output"],
                    [_kbd("Ctrl+F1"), "Help Contents"],
                    [_kbd("Ctrl+1") + " \u2013 " + _kbd("Ctrl+9"), "Switch to tab 1\u20139"],
                    [_kbd("Ctrl+0"), "Switch to tab 10"],
                    [_kbd("Enter"), "Send command"],
                    [_kbd("Shift+Enter"), "Insert newline in command input"],
                    [_kbd("Up") + " / " + _kbd("Down"), "Navigate command history"],
                ],
            ),
        ]),
    ),
    # 15. About & Credits
    HelpTopic(
        title="About & Credits",
        content="".join([
            _h2("About &amp; Credits"),
            _h3("winterMUX"),
            "<p><b>winterMUX</b> is a cross-platform MUD/MUSH/MUCK/MOO client "
            "built for modern systems.</p>",
            _h3("Technology"),
            "<ul>",
            "<li>Python 3.12+</li>",
            "<li>PySide6 (Qt 6) for the user interface</li>",
            "<li>Single-threaded async via PySide6.QtAsyncio</li>",
            "<li>Custom telnet protocol implementation with NAWS, TTYPE, GMCP, MCCP2 support</li>",
            "<li>Span-based text model with full ANSI color support</li>",
            "</ul>"
        ]),
    ),
]
