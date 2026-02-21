# Product Requirements Document: winterMUX

## 1. Overview

### 1.1 Problem Statement


### 1.2 Product Vision

A cross-platform MUD/MUSH/MUCK/MOO client running natively on macOS and Linux. The client should feel fast, configurable, and scriptable -- a tool that experienced MUD players want to use every day.

### 1.3 Target Users

- MUD players on macOS/Linux who are dissatisfied with existing clients
- Power users who rely on triggers, aliases, scripting, and plugins for gameplay

### 1.4 Tech Stack

| Component | Technology | Version |
|-----------|-----------|---------|
| Language | Python | 3.12+ |
| GUI Framework | PySide6 (Qt 6) | 6.6+ |
| Async I/O | PySide6.QtAsyncio | built-in |
| Lua Scripting | lupa | 2.6+ |
| Config Paths | platformdirs | 4.0+ |
| Telnet/ANSI | Custom implementations | -- |

---

## 2. Functional Requirements

### 2.1 Connection & World Management

| ID | Requirement | Priority | Notes |
|----|------------|----------|-------|
| CONN-1 | Connect to MUD servers via TCP/Telnet | P0 | Raw telnet with IAC negotiation |
| CONN-2 | Multiple simultaneous world connections | P0 | Up to 10 worlds open at once |
| CONN-3 | Numbered world tabs (1-10) | P0 | |
| CONN-4 | Auto-connect on world open | P1 | Configurable per world |
| CONN-5 | Auto-login (send username/password) | P1 | Stored in world config |
| CONN-6 | Reconnect on disconnect | P1 | Configurable delay and max attempts |
| CONN-7 | SSL/TLS support | P2 | Some modern MUDs support this |
| CONN-8 | Proxy server support (SOCKS5) | P3 | Low priority |
| CONN-9 | Quick-connect dialog (host/port) | P1 | For ad-hoc connections |

#### Telnet Protocol Support

| ID | Requirement | Priority | Notes |
|----|------------|----------|-------|
| TEL-1 | Full telnet protocol (IAC negotiation) | P0 | Custom state machine |
| TEL-2 | NAWS (window size negotiation) | P0 | RFC 1073 |
| TEL-3 | TTYPE (terminal type) | P1 | RFC 1091 |
| TEL-4 | MCCP v2 (compression) | P1 | zlib decompression |
| TEL-5 | GMCP (structured data protocol) | P1 | JSON over telnet |
| TEL-6 | MSSP (server status) | P2 | Mud Server Status Protocol |
| TEL-7 | MXP (MUD eXtension Protocol) | P2 | Clickable links, styled text |
| TEL-8 | CHARSET negotiation | P3 | RFC 2066 |
| TEL-9 | MCCP v3 | P3 | Newer compression standard |

### 2.2 Output Window

| ID | Requirement | Priority | Notes |
|----|------------|----------|-------|
| OUT-1 | Display MUD output with ANSI colors | P0 | 16 standard colors minimum |
| OUT-2 | 256-color ANSI support | P1 | ESC[38;5;n / ESC[48;5;n |
| OUT-3 | 24-bit truecolor support | P2 | ESC[38;2;r;g;b |
| OUT-4 | Scrollback buffer up to 500,000 lines | P0 | Ring buffer with configurable cap |
| OUT-5 | Fast keyboard/mouse scrolling | P0 | Must not lag at high line counts |
| OUT-6 | Copy text from output window | P0 | Mouse selection + Ctrl+C |
| OUT-7 | Freeze/pause scrolling | P1 | Review output without it scrolling away |
| OUT-8 | Split-screen scrollback | P1 | Mudlet-style: frozen top pane + live bottom pane |
| OUT-9 | Configurable monospace font | P1 | Per-world font family and size |
| OUT-10 | Configurable color palette (16 colors) | P1 | Per-world palette |
| OUT-11 | Additional 16 custom colors for triggers | P2 | Beyond standard ANSI palette |
| OUT-12 | Automatic word wrap | P0 | Preserves words at line boundaries |
| OUT-13 | Search in scrollback (Ctrl+F) | P2 | Regex and plain text search |
| OUT-14 | Bold, italic, underline, strikethrough, inverse rendering | P1 | ANSI SGR attributes |
| OUT-15 | Highlight individual words via triggers | P1 | Not just whole lines |

#### Output Widget Technical Requirements

The output widget must be a custom `QAbstractScrollArea` subclass with `QPainter` rendering to achieve acceptable performance at 500K lines. Requirements:

- Virtual scrolling: only render visible lines (~50-80 per paint event)
- Monospace font assumption for column calculation: `chars_per_row = viewport_width // char_width`
- Word-wrap computed on-the-fly with LRU cache
- Render coalescing via `QTimer.singleShot(0, ...)` to batch multiple line appends
- Mouse selection tracking for copy/paste
- Scrollbar range reflects wrapped (visual) line count

### 2.3 Command Input

| ID | Requirement | Priority | Notes |
|----|------------|----------|-------|
| INP-1 | Single-line command input at bottom of window | P0 | |
| INP-2 | Send command on Enter | P0 | |
| INP-3 | Command history (Up/Down arrows) | P0 | 5,000 entries |
| INP-4 | Command history persistence across sessions | P1 | Saved per world |
| INP-5 | Command history browser dialog | P2 | Searchable list for selection |
| INP-6 | Resizable input area (multi-line) | P2 | Drag handle to expand |
| INP-7 | Copy/cut/paste, Home/End, arrow keys | P0 | Standard text editing |
| INP-8 | Tab completion from output buffer | P2 | Match partial words against recent output |
| INP-9 | Optional command echo in output | P1 | Configurable per world |
| INP-10 | Spell checking | P3 | Via enchant/hunspell (optional dep) |

### 2.4 Triggers

| ID | Requirement | Priority | Notes |
|----|------------|----------|-------|
| TRIG-1 | Unlimited triggers per world | P0 | |
| TRIG-2 | Wildcard pattern matching | P0 | `* says *` style |
| TRIG-3 | Regular expression matching | P0 | Full Python regex |
| TRIG-4 | Exact string matching | P0 | |
| TRIG-5 | Wildcard captures usable in response | P0 | Backreferences: `%1`, `%2` or `\1`, `\2` |
| TRIG-6 | Action: send command to MUD | P0 | |
| TRIG-7 | Action: change line color / highlight | P0 | Foreground, background, bold |
| TRIG-8 | Action: highlight individual words | P1 | |
| TRIG-9 | Action: play sound file | P2 | WAV/MP3 playback |
| TRIG-10 | Action: omit line from output | P1 | Line still in buffer but not displayed |
| TRIG-11 | Action: omit line from log file | P1 | |
| TRIG-12 | Action: send to status bar | P2 | Update status bar text |
| TRIG-13 | Action: copy to input buffer | P2 | |
| TRIG-14 | Action: send to notepad window | P2 | |
| TRIG-15 | Action: invoke script function | P1 | Lua or Python callback |
| TRIG-16 | Color-based trigger matching | P2 | Match text by its ANSI color |
| TRIG-17 | Enable/disable individual triggers | P0 | |
| TRIG-18 | Trigger groups | P1 | Enable/disable by group |
| TRIG-19 | Sequence/priority ordering | P1 | Lower sequence fires first |
| TRIG-20 | One-shot triggers (auto-disable after match) | P2 | |
| TRIG-21 | Trigger editor dialog (list + edit form) | P0 | |

### 2.5 Aliases

| ID | Requirement | Priority | Notes |
|----|------------|----------|-------|
| ALIAS-1 | Unlimited aliases per world | P0 | |
| ALIAS-2 | Match start, anywhere, or exact | P0 | |
| ALIAS-3 | Wildcard and regex matching | P0 | |
| ALIAS-4 | Backreference substitution in replacement | P0 | |
| ALIAS-5 | Variable expansion in replacement | P1 | `@variable` syntax |
| ALIAS-6 | Script function callback | P1 | |
| ALIAS-7 | Enable/disable, groups, sequence | P1 | Same as triggers |
| ALIAS-8 | Alias editor dialog | P0 | |

### 2.6 Timers

| ID | Requirement | Priority | Notes |
|----|------------|----------|-------|
| TIMER-1 | Unlimited timers per world | P0 | |
| TIMER-2 | Interval mode (every N seconds) | P0 | |
| TIMER-3 | Time-of-day mode (fire at specific time) | P2 | |
| TIMER-4 | Send command on fire | P0 | |
| TIMER-5 | Script function callback on fire | P1 | |
| TIMER-6 | One-shot timers | P1 | |
| TIMER-7 | Enable/disable, groups | P1 | |
| TIMER-8 | Timer editor dialog | P0 | |

### 2.7 Macros & Key Bindings

| ID | Requirement | Priority | Notes |
|----|------------|----------|-------|
| MACRO-1 | Function key macros (F2-F12) | P0 | |
| MACRO-2 | Ctrl+Function key macros (Ctrl+F2-F12) | P1 | |
| MACRO-3 | Alt+letter macros (Alt+A, Alt+B, etc.) | P1 | |
| MACRO-4 | Numpad navigation | P0 | 8=N, 2=S, 4=W, 6=E, etc. |
| MACRO-5 | Ctrl+Numpad alternate set | P1 | Second set of numpad actions |
| MACRO-6 | Customizable numpad commands | P0 | |
| MACRO-7 | Macro commands go through alias/script pipeline | P1 | |
| MACRO-8 | Macro/key binding editor dialog | P1 | |

### 2.8 Speed Walking & Command Stacking

| ID | Requirement | Priority | Notes |
|----|------------|----------|-------|
| SPEED-1 | Speed walk notation: `3n2e` = nnn ee | P1 | |
| SPEED-2 | Configurable direction abbreviations | P2 | |
| STACK-1 | Command stacking with separator | P0 | Default `;` |
| STACK-2 | Configurable separator character | P1 | |

### 2.9 Scripting

| ID | Requirement | Priority | Notes |
|----|------------|----------|-------|
| SCRIPT-1 | Lua scripting via lupa | P0 | Primary scripting language |
| SCRIPT-2 | Python scripting | P1 | Secondary scripting language |
| SCRIPT-3 | Per-world script state (isolated runtimes) | P0 | |
| SCRIPT-4 | Script API: world.Send(text) | P0 | Send command to MUD |
| SCRIPT-5 | Script API: world.Note(text) | P0 | Print to output window |
| SCRIPT-6 | Script API: world.ColourNote(...) | P1 | Print colored text |
| SCRIPT-7 | Script API: world.GetVariable / SetVariable | P0 | Per-world variables |
| SCRIPT-8 | Script API: world.AddTrigger/DeleteTrigger | P1 | Dynamic trigger management |
| SCRIPT-9 | Script API: world.EnableTrigger | P1 | |
| SCRIPT-10 | Script API: world.AddAlias/AddTimer | P1 | |
| SCRIPT-11 | Script API: world.GetInfo(type) | P2 | Query client state |
| SCRIPT-12 | Script API: world.Execute(cmd) | P1 | Execute through alias pipeline |
| SCRIPT-13 | Script API: world.Simulate(text) | P2 | Inject text as if from server |
| SCRIPT-14 | Restricted execution | P0 | Dangerous builtins removed (Lua: `os.execute`, `io.*`, etc.; Python: `open`, `exec`, `eval`, `__import__`). Convenience guard, not a security boundary — users run scripts at their own permission level |
| SCRIPT-15 | Configurable script timeout (default 500ms) | P1 | Prevent UI freezing |

### 2.10 Plugins

| ID | Requirement | Priority | Notes |
|----|------------|----------|-------|
| PLUG-1 | Plugin = directory or zip with manifest.json + scripts | P1 | |
| PLUG-2 | Plugin manifest declares triggers/aliases/timers | P1 | |
| PLUG-3 | Plugin lifecycle: load/install/enable/disable/uninstall | P1 | |
| PLUG-4 | Plugins shared across worlds | P1 | Install once, enable per world |
| PLUG-5 | Per-world plugin state/variables | P2 | |
| PLUG-6 | Plugin manager dialog | P2 | |
| PLUG-7 | Bundled example plugins | P3 | |

### 2.11 Logging

| ID | Requirement | Priority | Notes |
|----|------------|----------|-------|
| LOG-1 | Per-world log file output | P1 | |
| LOG-2 | Auto-log on connect | P2 | |
| LOG-3 | Append to existing log file | P1 | |
| LOG-4 | Line timestamps in log | P1 | |
| LOG-5 | Session header/footer (date, time) | P2 | |
| LOG-6 | Filtered logging via triggers (omit lines) | P2 | |
| LOG-7 | Plain text and HTML log formats | P3 | |

### 2.12 UI Layout & Chrome

| ID | Requirement | Priority | Notes |
|----|------------|----------|-------|
| UI-1 | Menu bar: File, Edit, View, Connection, Input, Display, Game, Window, Help | P0 |  |
| UI-2 | Numbered world tab bar (1-10) | P0 | |
| UI-3 | Rearrangeable icon toolbar | P1 | Drag-and-drop reorder, persisted |
| UI-4 | Status bar: ready state, world name, connection duration, line count | P0 | |
| UI-5 | Activity indicator for background worlds | P2 | Show when non-active world has output |
| UI-6 | Notepad/editor window | P2 | Per-world scratchpad |
| UI-7 | Multiple windows per world | P3 | Detachable output panes |
| UI-8 | Context-sensitive help | P3 | |
| UI-9 | Dark and light themes | P2 | |

### 2.13 Mapping

| ID | Requirement | Priority | Notes |
|----|------------|----------|-------|
| MAP-1 | Auto-map as user walks | P3 | Graph model: rooms + exits |
| MAP-2 | Visual map display widget | P3 | |
| MAP-3 | Map persistence (save/load) | P3 | JSON or SQLite |
| MAP-4 | Click-to-walk on map | P3 | |

---

## 3. Non-Functional Requirements

### 3.1 Performance

| ID | Requirement | Target |
|----|------------|--------|
| PERF-1 | Output widget paint time | < 16ms per frame (60 fps capable) at 500K lines |
| PERF-2 | Line append latency | < 1ms per line (telnet → display) |
| PERF-3 | Startup time | < 2 seconds to window visible |
| PERF-4 | Memory at 500K lines | < 400 MB |
| PERF-5 | Trigger evaluation | < 1ms per line across 100 triggers |
| PERF-6 | Scrolling | Smooth at any buffer size |

### 3.2 Compatibility

| ID | Requirement |
|----|------------|
| COMPAT-1 | macOS 13+ (Ventura and later) |
| COMPAT-2 | Linux (X11 and Wayland via Qt) |
| COMPAT-3 | Python 3.12+ |
| COMPAT-4 | UTF-8 and Latin-1 encoding support |

### 3.3 Reliability

| ID | Requirement |
|----|------------|
| REL-1 | Graceful handling of server disconnect (no crash) |
| REL-2 | Malformed ANSI/telnet data must not crash the client |
| REL-3 | Script errors must be caught and reported, not crash the client |
| REL-4 | Config file corruption must not prevent startup (fall back to defaults) |

### 3.4 Data & Configuration

| ID | Requirement |
|----|------------|
| DATA-1 | All config stored as JSON files |
| DATA-2 | Config directory follows OS conventions (XDG on Linux, ~/Library on macOS) |
| DATA-3 | Per-world isolation: each world has its own config directory |
| DATA-4 | World configs are portable (copy directory to move between machines) |
| DATA-5 | No database dependency |

---

## 4. Architecture Summary

### 4.1 Core Data Model

- **Line**: A list of `TextSpan` objects (text + fg/bg/bold/italic/underline). Span-based, not per-character. ~580 bytes/line average.
- **OutputBuffer**: `collections.deque(maxlen=500_000)`. O(1) append, O(1) access, automatic eviction.
- **EventBus**: Typed pub/sub decoupling core from UI.

### 4.2 Processing Pipeline

```
TCP bytes → (MCCP decompress) → TelnetProtocol → AnsiParser → TriggerEngine → ActionExecutor → Logger → OutputBuffer → EventBus → OutputWidget
```

### 4.3 Threading Model

Single-threaded via `PySide6.QtAsyncio`. Qt events and asyncio coroutines share one thread. No mutexes needed. Network I/O, parsing, triggers, and UI all on the main thread.

### 4.4 Module Boundaries

```
core/      - Data structures, config, event bus (no Qt dependency)
net/       - Telnet, TCP, protocol handlers (no Qt)
parsing/   - ANSI parser, processing pipeline (no Qt)
automation/ - Triggers, aliases, timers, macros (no Qt)
scripting/ - Lua/Python hosts, API, plugins (no Qt)
logging/   - File logging (no Qt)
ui/        - All PySide6 widgets, dialogs, and main window
```

Core through scripting have zero PySide6 imports. This makes them independently testable and keeps the UI a thin layer on top of the engine.

---

## 5. Milestones

### M1: Proof of Concept (P0 features)
Connect to a MUD, display ANSI-colored output, send commands, basic scrollback.

### M2: Daily Driver (P0 + key P1 features)
Multiple worlds, command history, MCCP/GMCP, word wrap, copy/paste, freeze, color palette, status bar, basic session logging (P1).

### M3: Power User (Automation)
Triggers, aliases, timers, macros, numpad, speed walking, command stacking, editor dialogs.

### M4: Scriptable (Scripting + Plugins)
Lua and Python scripting, script API, plugin system, plugin manager.

### M5: Polished (Advanced UI)
Split-screen scrollback, rearrangeable toolbar, notepad, search, tab completion, MXP.

### M6: Complete (Advanced Logging + Mapping)
Auto-log, filtered logging, HTML log format, auto-mapper, map widget.

### M7: Release
Packaging (macOS .app, Linux AppImage), documentation.

---

## 6. Out of Scope (for v1)

- Windows support (Qt handles it, but not a target for testing)
- Built-in MUD server browser / directory
- Voice/audio chat
- Mobile platforms
- Web-based interface