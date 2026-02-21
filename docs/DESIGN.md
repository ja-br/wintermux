# winterMUX — High-Level Design Document

> Architectural reference for implementors of winterMUX, a cross-platform MUD

**Version:** 1.1
**Status:** Draft
**Audience:** Contributors and implementors

---

## Table of Contents

1. [Introduction and Overview](#1-introduction-and-overview)
2. [System Architecture](#2-system-architecture)
3. [Data Design](#3-data-design)
4. [Interface Design](#4-interface-design)
5. [Component Design](#5-component-design)
6. [User Interface Design](#6-user-interface-design)
7. [Assumptions and Dependencies](#7-assumptions-and-dependencies)
8. [Glossary of Terms](#8-glossary-of-terms)

---

## 1. Introduction and Overview

### Purpose

This document is the single architectural reference for winterMUX. It describes the system's layered architecture, data model, component responsibilities, interface contracts, and UI structure. Implementors should read this document first, then consult the referenced ADRs and Design Guide for rationale and detailed constraints.

### Product Summary

winterMUX is a cross-platform MUD client

### Tech Stack

| Component | Technology | Minimum Version |
|---|---|---|
| Language | Python | 3.12+ |
| GUI Framework | PySide6 (Qt 6) | 6.6+ |
| Async I/O | PySide6.QtAsyncio | built-in |
| Lua Scripting | lupa | 2.6+ |
| Config Paths | platformdirs | 4.0+ |
| Credential Storage | keyring | 25.0+ |
| Telnet / ANSI | Custom implementations | — |

See [ADR-001](adr/001-tech-stack.md) for the selection rationale.

### Scope

- **v1 targets:** macOS 13+ (Ventura) and Linux (X11/Wayland).
- **Out of scope for v1:** Windows (Qt provides it, but it is untested), mobile, web, VBScript/JScript/PerlScript, built-in MUD server browser, voice/audio chat, auto-mapper (P3), MCCP v3 (P3), CHARSET negotiation (P3).
- **Packaging (M7):** macOS `.app` bundle and Linux AppImage. 

### Related Documents

| Document | Purpose |
|---|---|
| [PRD](../PRD.md) | Full requirements and feature priorities (P0–P3) |
| [Design Guide](DESIGN_GUIDE.md) | 25 design principles with violation costs |
| [ADR index](adr/README.md) | Decision rationale for each major technical choice |

---

## 2. System Architecture

### Layered Architecture

The system is organized into six layers with strict unidirectional dependencies. No layer may import from a layer above it. Modules within the same layer may import from each other, but no cross-layer lateral imports are permitted.

```
┌──────────────────────────────────────────────────┐
│                      UI                          │  PySide6 widgets, dialogs, main window
│                   (ui/)                           │
├──────────────────────────────────────────────────┤
│                  Scripting                        │  Lua/Python hosts, ScriptAPI,
│               (scripting/)                        │  plugin loader
├──────────────────────────────────────────────────┤
│                 Automation                        │  Triggers, aliases, timers,
│              (automation/)                        │  macros
├──────────────────────────────────────────────────┤
│                  Parsing                          │  ANSI parser
│                (parsing/)                         │
├──────────────────────────────────────────────────┤
│                Networking                         │  TCP connection, telnet
│                  (net/)                           │  state machine, option handlers
├──────────────────────────────────────────────────┤
│                   Core                            │  Data structures, config,
│                  (core/)                          │  event bus
└──────────────────────────────────────────────────┘
```

**Qt-Free constraint:** All layers except `ui/` have zero PySide6 imports. This enables fast testing without a display server and headless CI. See [Design Guide, Principle 1](DESIGN_GUIDE.md).

An additional `logfile/` module handles file logging and has no Qt dependency. It sits alongside the layer hierarchy (accessible from any layer) rather than at a specific level, since both the Session (which orchestrates the pipeline) and individual components may need to write logs.

### Module Boundaries

| Directory | Layer | Contents |
|---|---|---|
| `core/` | Core | TextSpan, Line, OutputBuffer, EventBus, ConfigManager, data structures |
| `net/` | Networking | MudConnection (asyncio TCP + optional TLS), TelnetProtocol, option handlers (MCCP, GMCP, NAWS, TTYPE, MSSP, MXP) |
| `parsing/` | Parsing | AnsiParser |
| `automation/` | Automation | TriggerEngine, ActionExecutor, AliasEngine, TimerScheduler, MacroMap, SpeedWalkExpander |
| `scripting/` | Scripting | ScriptEngine (Lua + Python runtimes), ScriptAPI, PluginLoader |
| `logfile/` | Logging | File logger (plain text, timestamped, with session headers) |
| `ui/` | UI | MainWindow, OutputWidget, CommandInput, dialogs, StatusBar (PySide6) |

### Processing Pipelines

Two canonical data paths define how information flows through the system. The **Session** orchestrates each pipeline by calling engines in sequence — there are no separate "stage" wrapper classes. Each engine transforms input to output without external side effects. Stateful engines (TelnetProtocol, AnsiParser) maintain internal parsing state but do not perform I/O; the Session chains the calls and handles side effects between them.

**Server-to-display pipeline:**

```
TCP bytes
  → [MCCP decompress, if active]          # zlib filter, activated by TelnetProtocol subneg
  → TelnetProtocol  (bytes → bytes)       # strips IAC sequences, dispatches option handlers
  → AnsiParser      (bytes → Line)        # escape sequences → TextSpan sequences
  → TriggerEngine   (Line → Line + list[TriggerMatch])  # pattern match, collect actions
  → ActionExecutor  (TriggerMatch[])      # execute actions (send, highlight, script, etc.)
  → Logger          (Line → Line)         # write to log file (side effect)
  → OutputBuffer    (Line → ∅)            # deque append (side effect)
  → EventBus        (LineReceived)        # notify subscribers
  → OutputWidget    (paint on next frame) # Qt viewport update
```

**MCCP note:** MCCP v2 (option 86) is negotiated via telnet subnegotiation within TelnetProtocol. Once the server activates compression, TelnetProtocol's MCCP handler inserts a zlib decompressor that wraps the incoming TCP byte stream. All subsequent bytes are decompressed *before* re-entering the telnet state machine for IAC parsing. MCCP is a mode of the byte stream, not a discrete pipeline stage. See [ADR-004](adr/004-custom-telnet.md).

**MCCP v3 (option 70)** shares its option code with MSSP. MCCP v3 is P3 (out of scope for v1); the option 70 collision will be resolved if/when v3 support is added.

**User-to-server pipeline:**

```
Enter key pressed
  → CommandHistory   (record entry, navigate)
  → Command Stacking (split on ";" separator → multiple commands)
  → SpeedWalkExpander (expand shorthand, e.g. "3n2e" → "n;n;n;e;e"; default direction abbreviations: n/s/e/w/u/d, configurable per world in world.json)
  → AliasEngine      (command → expanded command)
  → Echo to OutputBuffer (local display, if configured)
  → MudConnection.send() (TCP write)
```

No stage may bypass downstream stages. If a trigger needs to send a command, it goes through `Session.process_command()` (entering the user-to-server pipeline), not directly to `MudConnection.send()`. See [Design Guide, Principle 14](DESIGN_GUIDE.md).

### Concurrency Model

wintermux is **single-threaded**. `PySide6.QtAsyncio` runs a unified event loop that drives both Qt events and asyncio coroutines. There are no background threads, no mutexes, and no locks.

All work happens on the main thread: network reads, telnet parsing, ANSI parsing, trigger evaluation, timer callbacks, script execution, and UI updates. The GIL is irrelevant by design.

This model eliminates entire classes of concurrency bugs at the cost of one constraint: no synchronous operation on the main thread may exceed 16ms (the 60fps frame budget). Long operations must be chunked via `QTimer.singleShot(0, next_chunk)` or offloaded via `asyncio.to_thread()`.

See [ADR-003](adr/003-concurrency-model.md) for the full rationale.

### Event Bus

Cross-layer communication uses a typed publish/subscribe EventBus. Events are `@dataclass` instances. The EventBus is instantiated once at startup and passed to all subsystems via constructor injection. There are no module-level globals.

Most events carry a `session_id` field. Handlers filter on this field to avoid cross-world interference. See the [Event Types](#event-types) table for exceptions.

**Decision:** The system uses a single shared EventBus with `session_id` filtering. Every handler that processes session-scoped events must check `event.session_id` and ignore events for other sessions. This is simpler than per-Session EventBus instances (no lifecycle management, no cross-session event routing complexity) at the cost of O(subscribers) dispatch for every event. This is acceptable because the subscriber count is small (tens, not thousands) and handler filtering is a single integer comparison.

See [ADR-009](adr/009-event-bus.md) for the reference implementation and event type catalog.

### Session as Orchestrator

Each world connection is managed by a **Session** object. See [Component Design: Session](#session) for the full list of owned subsystems.

Subsystems do not call each other directly. They express intent by returning results (e.g., `TriggerEngine.evaluate()` returns `list[TriggerMatch]`), and the Session orchestrates side effects. See [Design Guide, Principles 16 and 24](DESIGN_GUIDE.md).

### State Machines

The following are explicit state machines with named states and documented transitions. Invalid transitions must raise, not silently no-op. See [Design Guide, Principle 4](DESIGN_GUIDE.md).

| State Machine | States | Location |
|---|---|---|
| Telnet protocol | `DATA` → `IAC` → `SB` → `SB_DATA` → `SB_IAC` | TelnetProtocol |
| ANSI parser | `NORMAL` → `ESCAPE` → `CSI_PARAM` → `OSC` | AnsiParser |
| Connection lifecycle | `DISCONNECTED` → `CONNECTING` → `NEGOTIATING` → `CONNECTED` → `RECONNECTING` | MudConnection |
| Plugin lifecycle | `NOT_INSTALLED` → `INSTALLED_DISABLED` → `ENABLED_RUNNING` | PluginLoader |
| Split-screen | `SINGLE_PANE` → `SPLIT_ACTIVE` | OutputWidget |

### Encoding

MUD servers may send UTF-8 or Latin-1 encoded text (PRD COMPAT-4). Encoding is configurable per world in `world.json`. UTF-8 decoding uses `errors='replace'` — malformed bytes become U+FFFD, never crash the parser. Latin-1 is a byte-transparent encoding (every byte is valid), so it serves as a safe fallback.

---

## 3. Data Design

### Text Model

The text model uses span-based run-length encoding. Each line of MUD output is a `Line` containing a list of `TextSpan` objects. Each span holds a run of text with uniform formatting attributes.

```python
@dataclass(slots=True)
class TextSpan:
    text: str
    fg: tuple[int, int, int]        # RGB
    bg: tuple[int, int, int]        # RGB
    bold: bool = False
    italic: bool = False
    underline: bool = False
    strikethrough: bool = False
    reverse: bool = False
    link_url: str | None = None

@dataclass(slots=True)
class Line:
    spans: list[TextSpan]
    timestamp: float
    is_prompt: bool = False
    source: str = ""                # "server", "user", "script", "plugin", or "system"
    raw: bytes = b""
    omitted: bool = False
```

The `is_prompt` field is set by TelnetProtocol when it detects a partial line (data received without a trailing newline, followed by a telnet GA or EOR command). If a server sends neither GA nor EOR, prompts are not detected — partial lines are held in the AnsiParser's accumulator until the next newline arrives or a configurable idle timeout (default 500ms, per world) flushes the partial line as a prompt. This enables the UI to display prompts on the input line or handle them differently from full lines.

The `source` field identifies who created the line: `"server"` for lines from the MUD server pipeline, `"user"` for echoed user commands, `"script"` for `world.Note()`/`world.ColourNote()` output, `"plugin"` for plugin-generated notes, or `"system"` for client-generated messages (errors, connection status). The field is set at Line creation time and is immutable. It is used by the Logger (to optionally filter echoed commands) and by trigger evaluation (triggers can be configured to match only server lines).

A typical line has 3–8 spans. At ~100 bytes per span, the average line costs ~580 bytes. At 500,000 lines, this is ~290 MB — well within the 400 MB memory budget.

`slots=True` saves ~40% per-instance overhead. The `raw` field can be cleared after logging to reclaim ~50 bytes/line.

See [ADR-005](adr/005-span-based-text-model.md) for the comparison with per-character models.

### OutputBuffer

```python
OutputBuffer:
    _lines: collections.deque(maxlen=500_000)
    _total_appended: int  # monotonic counter, never reset
```

- **O(1) append** and **O(1) random access** via deque indexing.
- The `_total_appended` counter provides stable scroll mapping: widget scroll positions reference absolute line numbers, and `get_range()` clamps stale offsets to the valid window.
- The `maxlen` cap ensures bounded memory. When lines are evicted from the front, the counter continues incrementing — the valid range is `[_total_appended - len(_lines), _total_appended)`.
- Scrollbar total (wrapped line count) is maintained as a running counter: incremented on append, decremented on eviction — amortized O(1) per line operation. A full O(n) recomputation occurs on window resize (because wrap points change), chunked across event loop iterations per [Design Guide, Principle 7](DESIGN_GUIDE.md) to stay within the 16ms frame budget.

### CommandHistory

Per-world command history, capped at 5,000 entries. Persisted to `history.json` within the world directory. Supports Up/Down arrow navigation with prefix search.

### Configuration Data Model

Configuration uses JSON files organized by concern within per-world directories. See [ADR-007](adr/007-configuration-format.md).

```
$CONFIG_DIR/                              # platformdirs.user_config_dir("wintermux")
├── settings.json                         # Global preferences
├── toolbar_layout.json                   # Toolbar button order (drag-and-drop)
├── plugins/
│   └── {plugin_id}/                      # Global plugin definitions
│       ├── manifest.json                 # Plugin manifest (id, name, version, scripts, etc.)
│       └── *.lua / *.py                  # Plugin scripts
└── worlds/
    └── {world_name}/
        ├── world.json                    # Connection, display, colors, protocols
        ├── triggers.json                 # Trigger definitions
        ├── aliases.json                  # Alias definitions
        ├── timers.json                   # Timer definitions
        ├── macros.json                   # Key bindings
        ├── variables.json                # Script variables
        ├── history.json                  # Command history (5,000 entries)
        └── plugins/
            └── {plugin_id}.json          # Per-world plugin state
```

**Platform paths** (via `platformdirs`):

| Platform | Path |
|---|---|
| macOS | `~/Library/Application Support/wintermux/` |
| Linux | `~/.config/wintermux/` |

**Schema versioning:** Every JSON file includes `"version": 1`. This field enables forward-compatible schema migration without breaking existing configs.

**Atomic writes:** All config saves write to a `.tmp` file first, then call `os.replace()` to atomically swap the file. This prevents corruption from interrupted writes. If a config file is corrupt at startup, the system falls back to defaults and logs a warning (PRD REL-4).

### Credential Storage

Passwords are stored in the OS keychain via the `keyring` library. In `world.json`, the sentinel value `"password": "keyring"` indicates that the real password is in the keychain under service `wintermux`, username `{world_name}`.

If no keychain backend is available (headless Linux, containers), passwords fall back to plain text in `world.json` with a warning logged. On first load, plain-text passwords are auto-migrated to the keychain.

See [ADR-010](adr/010-credential-security.md).

### Plugin State

- **Global definitions:** `$CONFIG_DIR/plugins/{plugin_id}/` (manifest + scripts)
- **Per-world state:** `$CONFIG_DIR/worlds/{world_name}/plugins/{plugin_id}.json`

### Script Variables

Per-world `variables.json`, isolated per Session. Variables are accessible via `world.GetVariable()` / `world.SetVariable()` from scripts.

---

## 4. Interface Design

### External Interfaces

| Interface | Protocol / Mechanism | Details |
|---|---|---|
| MUD servers | TCP/Telnet | Custom state machine ([ADR-004](adr/004-custom-telnet.md)) with pluggable option handlers for MCCP, GMCP, NAWS, TTYPE, MSSP, MXP |
| MUD servers (secure) | TCP/TLS (P2) | SSL/TLS wrapping via Python `ssl` module, configurable per world |
| OS keychain | keyring library | macOS Keychain Services, Linux Secret Service API (GNOME Keyring / KWallet) |
| Filesystem | stdlib `json` | Config read/write with atomic saves |
| OS clipboard | Qt clipboard API | Copy/paste for text selection |

### Internal Interfaces (Layer Boundaries)

#### EventBus Protocol

```python
class EventBus:
    def subscribe(self, event_type: type, handler: Callable) -> None: ...
    def publish(self, event: Any) -> None: ...
    def unsubscribe(self, event_type: type, handler: Callable) -> None: ...
```

`subscribe()` must deduplicate handlers (check-before-append or use an ordered set) to prevent double-firing. The [ADR-009](adr/009-event-bus.md) reference implementation uses a plain `list.append()` which does **not** deduplicate — the implementation must add deduplication per [Design Guide, Principle 12](DESIGN_GUIDE.md).

`publish()` is synchronous — handlers must be fast. Slow handlers block subsequent handlers and the event loop.

#### Event Types

Events are `@dataclass` instances. Most carry a `session_id: str` field for world filtering. `ConfigChanged` is an exception — it uses `world_name` because config changes can occur outside an active session context.

| Event | Fields | Published When |
|---|---|---|
| `Connected` | `session_id` | TCP connection established |
| `Disconnected` | `session_id`, `reason: str` | Connection lost or closed |
| `LineReceived` | `session_id`, `line: Line` | Parsed line added to buffer |
| `CommandSent` | `session_id`, `text: str` | User command sent to server |
| `GMCPReceived` | `session_id`, `package: str`, `data: Any` | GMCP message decoded |
| `TriggerFired` | `session_id`, `trigger_name: str`, `match_text: str` | Trigger pattern matched |
| `WorldActivated` | `session_id` | Tab switched to this world |
| `ConfigChanged` | `world_name: str`, `section: str` | Config file saved (no session_id) |
| `NotepadAppend` | `session_id`, `text: str` | Trigger action sends text to notepad window |

#### ScriptContext Protocol

The abstraction that ScriptAPI depends on, decoupling it from the concrete Session class. Session implements this protocol; tests provide a stub.

```python
class ScriptContext(Protocol):
    def send(self, text: str) -> None: ...
    def append_line(self, line: Line) -> None: ...
    def get_variable(self, name: str) -> str | None: ...
    def set_variable(self, name: str, value: str) -> None: ...
    def execute_command(self, text: str) -> None: ...
```

See [Design Guide, Principle 10](DESIGN_GUIDE.md) (Dependency Inversion at Layer Boundaries).

#### OptionHandler Protocol

Telnet option handlers register by option code. Each handler implements negotiation and subnegotiation for its option.

```python
class OptionHandler(Protocol):
    option_code: int                          # e.g., 86 for MCCP, 201 for GMCP

    def handle_will(self, protocol: TelnetProtocol) -> None: ...
    def handle_do(self, protocol: TelnetProtocol) -> None: ...
    def handle_wont(self, protocol: TelnetProtocol) -> None: ...
    def handle_dont(self, protocol: TelnetProtocol) -> None: ...
    def handle_sb(self, protocol: TelnetProtocol, data: bytes) -> None: ...
```

Registered handlers: MCCP v2 (option 86), GMCP (option 201), NAWS (option 31), TTYPE (option 24), MSSP (option 70), MXP (option 91).

### ScriptAPI Surface

The ScriptAPI presents function names, shared across Lua and Python runtimes. Signatures are frozen once published.

| Function | Purpose |
|---|---|
| `world.Send(text)` | Send command to MUD server |
| `world.Note(text)` | Append note to output |
| `world.ColourNote(fg, bg, text, ...)` | Append colored note |
| `world.GetVariable(name)` | Read script variable |
| `world.SetVariable(name, value)` | Write script variable |
| `world.AddTrigger(...)` | Create trigger at runtime |
| `world.DeleteTrigger(name)` | Remove trigger |
| `world.EnableTrigger(name, enabled)` | Toggle trigger |
| `world.AddAlias(...)` | Create alias at runtime |
| `world.AddTimer(...)` | Create timer at runtime |
| `world.GetInfo(type)` | Query world/connection info |
| `world.Execute(command)` | Execute as if typed by user |
| `world.Simulate(text)` | Process as if received from server |

**Script-created automation rules** carry `origin: "script"` and are **ephemeral** — they exist only for the lifetime of the Session and are not persisted to JSON config files. Plugins that need persistent triggers must recreate them in their `OnEnable` callback. Config-loaded rules carry `origin: "config"` and are persisted normally. The UI dialog displays both origins but only saves `origin: "config"` items to JSON files. See [Design Guide, Principle 17](DESIGN_GUIDE.md).

### Plugin Manifest Schema

```json
{
    "id": "com.example.chat-capture",
    "name": "Chat Capture",
    "version": "1.0.0",
    "api_version": "1.0",
    "author": "Author Name",
    "description": "Captures chat messages to a separate window",
    "scripts": {
        "lua": "init.lua",
        "python": null
    },
    "on_install": "OnInstall",
    "on_enable": "OnEnable",
    "on_disable": "OnDisable",
    "on_close": "OnClose",
    "triggers": [],
    "aliases": [],
    "timers": [],
    "variables": {}
}
```

Plugin IDs use reverse-domain naming to prevent collisions. The `api_version` field enables API evolution with deprecation cycles.

---

## 5. Component Design

### MudConnection

Manages the TCP connection lifecycle and wraps TelnetProtocol. Owns the connection lifecycle state machine.

**States:** `DISCONNECTED` → `CONNECTING` → `NEGOTIATING` → `CONNECTED` → `RECONNECTING`

**State transitions:**
- `DISCONNECTED` → `CONNECTING`: user or auto-connect initiates connection
- `CONNECTING` → `NEGOTIATING`: TCP socket connected, begin telnet option negotiation (TTYPE, NAWS, etc.)
- `NEGOTIATING` → `CONNECTED`: initial option negotiation complete (all WILL/DO/WONT/DONT exchanges settled or timed out)
- `CONNECTED` → `RECONNECTING`: unexpected disconnect while auto-reconnect is enabled
- `CONNECTED` → `DISCONNECTED`: user-initiated disconnect or server closes cleanly
- `RECONNECTING` → `CONNECTING`: retry after configurable delay
- `RECONNECTING` → `DISCONNECTED`: max retry attempts exhausted

**Key behaviors:**
- Asyncio-based TCP transport via `asyncio.open_connection()`.
- Optional TLS wrapping (P2) via Python `ssl` module, configured per world.
- **Auto-connect (P1):** When a world is opened with auto-connect enabled, MudConnection transitions to `CONNECTING` automatically.
- **Auto-login (P1):** On `CONNECTED`, if credentials are configured, sends username/password sequence. Passwords retrieved from keyring (see [Credential Storage](#credential-storage)).
- **Reconnection (P1):** On unexpected disconnect, transitions to `RECONNECTING`. Retries with configurable delay and maximum attempt count. Gives up after max attempts and transitions to `DISCONNECTED`.
- The read loop yields to the event loop periodically (after N lines or M milliseconds per batch) to maintain UI responsiveness. See [Design Guide, Principle 6](DESIGN_GUIDE.md).

### TelnetProtocol

A ~300-line state machine implementing the telnet protocol ([ADR-004](adr/004-custom-telnet.md)).

**States:** `DATA` → `IAC` → `SB` → `SB_DATA` → `SB_IAC`

**Key behaviors:**
- Pluggable option handlers registered by option code via the [OptionHandler protocol](#optionhandler-protocol).
- Subnegotiation buffer capped at 64KB. Exceeding the cap resets to `DATA` state.
- Malformed sequences reset to `DATA` state (defensive parsing, [Design Guide, Principle 5](DESIGN_GUIDE.md)).
- Operates on raw bytes; output is unescaped data bytes.
- **MCCP integration:** When the MCCP v2 handler (option 86) receives the activation subnegotiation, it inserts a zlib decompressor on the byte stream. All subsequent TCP bytes are decompressed before re-entering the telnet state machine. See [Processing Pipelines](#processing-pipelines).

### AnsiParser

A state machine that converts ANSI escape sequences into `TextSpan` sequences.

**States:** `NORMAL` → `ESCAPE` → `CSI_PARAM` → `OSC`

**Key behaviors:**
- CSI parameter accumulation capped at 256 bytes. Excess discarded.
- Lines without a newline are force-split at 8KB.
- UTF-8 decoding uses `errors='replace'` — malformed bytes become U+FFFD, never crash the parser. Latin-1 decoding is byte-transparent (always valid).
- Color support: 16 standard ANSI colors (P0), 256-color palette (P1), 24-bit truecolor (P2).
- Text attributes: bold, italic, underline, strikethrough, inverse (P1).
- The parser is a pure function: given input bytes and current state, it produces deterministic output. No clock reads, no side effects. See [Design Guide, Principle 15](DESIGN_GUIDE.md).

### TriggerEngine

Evaluates patterns against Lines and returns match results. Operates as a pure function of input + state.

**Pattern types:** wildcard (`* says *`), regex (full Python `re`), exact string match, color-based matching (P2, matches text by its ANSI color attributes).

**Output:** `list[TriggerMatch]`, where each match includes the trigger definition, captured groups (backreferences via `%1`/`%2` or `\1`/`\2`), and the list of actions to execute.

**Ordering:** Triggers are evaluated in sequence/priority order (lower sequence number fires first, P1). Evaluation continues through all triggers unless a match sets `stop_processing`.

**Groups (P1):** Triggers belong to named groups. Groups can be enabled/disabled as a unit. Disabling a group disables all triggers in it without changing their individual enable flags.

**One-shot triggers (P2):** A trigger with `one_shot: true` auto-disables after its first match.

### ActionExecutor

Runs the actions collected by TriggerEngine. Each action is wrapped in its own `try/except` so that a failing action does not prevent remaining triggers from executing. See [Design Guide, Principle 20](DESIGN_GUIDE.md).

**Actions:** send command, change color/highlight, highlight individual words, play sound, omit line from display, omit line from log, invoke script function, send to notepad.

**Layer note:** ActionExecutor lives in `automation/` but some actions (e.g., "invoke script function") need to call into the scripting layer. To avoid an upward import violation, ActionExecutor does not import `scripting/` directly. Instead, the Session injects action handler callables at construction time — e.g., `on_script_action: Callable[[str, list], None]` — which the Session wires to `ScriptEngine.call()`. ActionExecutor calls these injected handlers without knowing their concrete implementation. This follows [Design Guide, Principle 10](DESIGN_GUIDE.md) (Dependency Inversion).

### AliasEngine

Expands user commands via pattern matching. Supports wildcard and regex patterns with backreference substitution and `@variable` expansion. Returns the expanded command string (or the original if no alias matches).

**Match modes:** start of command, anywhere in command, exact match.

**Ordering:** Aliases are evaluated in sequence/priority order (P1). Groups and enable/disable work identically to triggers.

### TimerScheduler

Manages interval and time-of-day timers via `asyncio.call_later`.

**Key behaviors:**
- Idempotent `start()`: calling start on a running timer cancels the existing handle before scheduling a new one ([Design Guide, Principle 12](DESIGN_GUIDE.md)).
- One-shot timer support (fires once, then auto-disables).
- Time-of-day mode (P2): fires at a specific wall-clock time.
- Groups and enable/disable work identically to triggers.
- All timer callbacks execute on the main thread via the asyncio event loop.

### MacroMap

Synchronous key-event lookup table. Maps key combinations to commands or script invocations.

**Supported bindings:** F2–F12, Ctrl+F2–F12, Alt+letter (A–Z), numpad keys (8=N, 2=S, 4=W, 6=E default), Ctrl+numpad.

Results from macro lookup are fed through the alias/script pipeline before sending.

### SpeedWalkExpander

A stateless utility in `automation/` that expands speed walk shorthand into individual direction commands.

**Input:** A single command string. **Output:** A list of expanded command strings, or the original command unchanged if it does not match the speed walk pattern.

**Pattern:** A sequence of optional repeat counts followed by direction abbreviations, e.g., `3n2e` → `["n", "n", "n", "e", "e"]`. The default direction set is `n`, `s`, `e`, `w`, `u`, `d` (north, south, east, west, up, down). Custom direction abbreviations are configurable per world in `world.json`.

A command is treated as a speed walk only if every character is either a digit or a recognized direction abbreviation. Mixed commands (e.g., `3n look`) are not expanded.

### ScriptEngine

Per-Session Lua and Python runtimes. Implements the [ScriptContext protocol](#scriptcontext-protocol). See [ADR-006](adr/006-scripting-languages.md).

**Lua runtime** (via `lupa.LuaRuntime`):
- `unpack_returned_tuples=True` for multi-return values.
- Restricted: `os.execute`, `os.remove`, `os.rename`, `io.*`, `loadfile`, `dofile` removed from the Lua globals.
- Safe stdlib retained: `os.time`, `os.clock`, `os.date`, `string.*`, `table.*`, `math.*`, `pairs`, `ipairs`, `type`, `tostring`, `tonumber`, `pcall`, `xpcall`.

**Python runtime:**
- Restricted `exec()` with a controlled namespace.
- Dangerous builtins (`open`, `exec`, `eval`, `__import__`, `compile`) are removed from the namespace. Note: CPython's `exec()` cannot provide a true sandbox — a determined user can escape via introspection. This is a convenience guard, not a security boundary. Users run scripts at their own permission level.

**Shared:** Both runtimes expose the same ScriptAPI surface. Script execution has a configurable timeout (default 500ms). **Timeout enforcement:** Lua uses `lua_sethook` (via lupa's instruction count hook) to interrupt long-running scripts after the deadline. Python uses `sys.settrace` with a periodic check against `time.monotonic()`. In both cases, a timeout raises an exception within the script runtime, which ScriptEngine catches and reports as an error. A slow script triggers a warning but does not crash the application. Script errors are caught at the ScriptEngine level — callers receive error codes, not exceptions (PRD REL-3).

### PluginLoader

Reads `manifest.json` from plugin directories, validates the schema, and manages the plugin lifecycle.

**Lifecycle states:** `NOT_INSTALLED` → `INSTALLED_DISABLED` → `ENABLED_RUNNING`

**Lifecycle operations:**
- `install()`: Copies plugin to global directory, transitions to `INSTALLED_DISABLED`.
- `enable()`: Loads scripts into Session's ScriptEngine, calls `OnEnable` callback, transitions to `ENABLED_RUNNING`. No-op if already enabled.
- `disable()`: Calls `OnDisable` callback, unloads scripts, transitions to `INSTALLED_DISABLED`. No-op if already disabled.
- `uninstall()`: Calls `OnClose`, removes plugin directory, transitions to `NOT_INSTALLED`.

**Key behaviors:**
- Plugins are globally installed but enabled per-world.
- Zip files are extracted transparently on install.

See [ADR-008](adr/008-plugin-system.md).

### OutputBuffer

Deque-backed line storage. See [Data Design: OutputBuffer](#outputbuffer) for the data model and scrollbar counter details.

**Additional behaviors:**
- `get_range(start, count)` clamps stale offsets to the valid window. This prevents crashes when eviction has shifted the buffer while a widget holds old scroll positions ([Design Guide, Principle 19](DESIGN_GUIDE.md)).

### OutputWidget

Custom `QAbstractScrollArea` subclass with `QPainter` rendering. See [ADR-002](adr/002-output-widget-rendering.md).

**Key behaviors:**
- **Virtual scrolling:** Only renders visible lines (~50–80 per paint event). Rendering time is O(visible), never O(total). Paint time target: <16ms at 500K lines.
- **Word-wrap cache:** LRU cache (~10K entries) for computed wrap points. Monospace font assumption: `chars_per_row = viewport_width // char_width`.
- **Text selection:** Mouse-driven selection with clipboard copy via `QGuiApplication.clipboard()`.
- **Split-screen mode:** State machine `SINGLE_PANE` ↔ `SPLIT_ACTIVE`. Two OutputWidget instances sharing one OutputBuffer — frozen top pane for scrollback review, live bottom pane for incoming text. The split is resizable.
- **Render coalescing:** Multiple `LineReceived` events between frames produce a single `viewport().update()` call via `QTimer.singleShot(0, ...)`.
- **Scrollbar management:** Uses the running counter from OutputBuffer (see [Data Design](#outputbuffer)).

### Session

The orchestrator. Each Session owns and composes:

- `MudConnection` (TCP + TelnetProtocol)
- `AnsiParser`
- `TriggerEngine` + `ActionExecutor`
- `AliasEngine`
- `TimerScheduler`
- `MacroMap`
- `ScriptEngine` (implements `ScriptContext` protocol)
- `OutputBuffer`
- `CommandHistory`
- Script variables (`dict`)
- GMCP state (`dict[str, Any]`) — a nested dict keyed by GMCP package name (e.g., `"Char.Vitals"`, `"Room.Info"`). Each key maps to the most recently received JSON payload for that package. On `GMCPReceived`, the Session's handler replaces the entire value for the given package key (full replacement, not merge). If JSON parsing fails, the previous value is retained and the error is logged. Scripts access GMCP state via `world.GetInfo()` or a dedicated `world.GetGMCP(package)` call.

The Session wires pipeline calls together at construction, coordinates async I/O, and mediates between subsystems. Subsystems do not reference each other directly. See [Design Guide, Principles 13, 16, and 24](DESIGN_GUIDE.md).

### Logger

Per-world file logger in the `logfile/` module.

**Key behaviors:**
- Writes plain text log files, one per world (P1).
- **Auto-log (P2):** Optionally begins logging automatically on connect.
- **Append mode (P1):** New sessions append to existing log files.
- **Line timestamps (P1):** Each line prefixed with timestamp.
- **Session headers (P2):** Start/end markers with date, time, and world name.
- **Filtered logging (P2):** Lines with `omitted: True` (set by triggers) are excluded from the log.
- **HTML format (P3):** Optional HTML log output preserving colors.

### ConfigManager

Reads and writes JSON config files per the [ADR-007](adr/007-configuration-format.md) schema.

**Key behaviors:**
- Atomic writes via `.tmp` + `os.replace()`.
- Schema migration via the `version` field.
- Tracks modification state to skip unnecessary saves.
- Config files are small enough to load in <10ms total.
- Corrupt config files fall back to defaults with a warning (PRD REL-4).

---

## 6. User Interface Design


### Main Window Layout

```
┌─────────────────────────────────────────────────────────────┐
│ Title Bar                                                   │
├─────────────────────────────────────────────────────────────┤
│ Menu Bar: File  Edit  View  Connection  Input  Display      │
│           Game  Window  Help                                │
├─────────────────────────────────────────────────────────────┤
│ World Tabs:  [1] [2] [3] ... [10]                           │
├─────────────────────────────────────────────────────────────┤
│ Toolbar (rearrangeable, drag-and-drop, persisted)           │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│                                                             │
│                    Output Area                              │
│              (OutputWidget — black bg,                      │
│               monospace font, ANSI colors)                  │
│                                                             │
│                                                             │
├─────────────────────────────────────────────────────────────┤
│ Command Input (single-line, expandable to multi-line)       │
├─────────────────────────────────────────────────────────────┤
│ Status Bar: Ready | World Name | Duration | Line Count      │
└─────────────────────────────────────────────────────────────┘
```

**World tabs:** Numbered 1–10. Tab color indicates state: active, connected-background, or disconnected. An **activity indicator (P2)** highlights tabs for background worlds that have received new output since last viewed. The activity indicator is driven by the `LineReceived` event: when a Session that is not the active tab receives a `LineReceived` event, the tab bar marks that tab as having unread activity. The flag is cleared when the user switches to that tab (`WorldActivated` event).

**Toolbar:** Icon-based, rearrangeable via drag-and-drop. Layout persisted to `toolbar_layout.json`.

**Command input:** Single-line by default, expandable to multi-line via drag handle (P2). Supports tab completion from output buffer (P2). Standard text editing (copy/cut/paste, Home/End, arrow keys). Optional spell checking via enchant/hunspell (P3).

**Status bar segments:** Ready state indicator, world name, connection duration, total line count.

**Error display:** Script errors, trigger action failures, and connection errors are surfaced to the user via `world.Note()` calls that append colored error messages (red text) to the output window. Critical errors (e.g., config corruption) additionally display a modal dialog on startup.

### Key Dialogs

| Dialog | Purpose |
|---|---|
| World Properties | Connection settings, display options, color palette, protocol toggles, encoding selection |
| Trigger/Alias/Timer/Macro Editor | List view + edit form for automation rules (group management, priority ordering) |
| Plugin Manager (P2) | Install, enable, disable, uninstall plugins |
| Quick Connect (P1) | Host/port fields for ad-hoc connections |
| Command History Browser (P2) | Searchable list of past commands |
| Scrollback Search (P2) | Ctrl+F — supports regex and plain text |
| Notepad (P2) | Per-world scratchpad/editor window. Subscribes to `NotepadAppend` events and appends the text to its buffer. If the notepad window is not open, it is created on the first `NotepadAppend` event for that session |

### Split-Screen Mode

Activated via menu or keyboard shortcut. Divides the output area into two panes:

- **Top pane:** Frozen at a scroll position for reviewing scrollback.
- **Bottom pane:** Live feed of incoming text.

Both panes are OutputWidget instances sharing the same OutputBuffer. The split is resizable.

### Theming

- Dark and light themes (P2).
- Per-world configurable color palette: 16 ANSI colors + 16 custom trigger highlight colors.
- Monospace fonts only (required for ASCII art and column alignment).

---

## 7. Assumptions and Dependencies

### Platform Requirements

| Requirement | Detail |
|---|---|
| macOS | 13+ (Ventura and later), any terminal emulator with 256-color support |
| Linux | Any terminal emulator with 256-color support (e.g., gnome-terminal, kitty, alacritty) |
| Windows | Terminal with VT100 support (Windows Terminal); not a v1 target |
| Python | 3.12+ |

### Runtime Dependencies

| Package | Version | Purpose |
|---|---|---|
| PySide6 | 6.6+ | Qt 6 GUI framework (widgets, dialogs, event loop via QtAsyncio) |
| lupa | 2.6+ | Lua scripting runtime (LuaJIT via C extension) |
| platformdirs | 4.0+ | OS-appropriate config/data directory paths |
| keyring | 25.0+ | OS keychain integration for credential storage |

### Optional Dependencies

| Package | Purpose | Priority |
|---|---|---|
| enchant / hunspell | Spell checking in command input | P3 |

### Design Assumptions

- **Monospace fonts only** for output display. Required for ASCII art rendering and column alignment.
- **MUD servers speak standard telnet** (RFC 854) with MUD-specific extensions. The telnet protocol is stable and unchanging — no spec evolution risk.
- **Single user per machine.** No multi-user credential isolation needed beyond the OS keychain.
- **Config files are small** enough to load in <10ms total at startup.
- **Typical trigger count per world is <100.** Performance budget: <1ms per line across all triggers.
- **GIL is irrelevant** — single-threaded by design, no contention possible.
- **Encoding is per-world**, defaulting to UTF-8. Each world can be configured as UTF-8 or Latin-1 in `world.json`. No auto-detection.

### Reliability Requirements

The system must handle failures gracefully without crashing (PRD REL-1 through REL-4):

- **Server disconnect:** `CONNECTED` → `RECONNECTING` or `DISCONNECTED`, no crash.
- **Malformed data:** Parsers return to safe state on invalid input (see [Design Guide, Principle 5](DESIGN_GUIDE.md)).
- **Script errors:** Caught at ScriptEngine boundary, reported to user, do not propagate.
- **Config corruption:** Fall back to defaults, log warning, allow startup to proceed.

### Performance Targets

| ID | Metric | Target |
|---|---|---|
| PERF-1 | Output widget paint time | < 16ms per frame (60fps capable) at 500K lines |
| PERF-2 | Line append latency | < 1ms (telnet receive → display) |
| PERF-3 | Startup time | < 2 seconds to window visible |
| PERF-4 | Memory at 500K lines | < 400 MB |
| PERF-5 | Trigger evaluation | < 1ms per line across 100 triggers |
| PERF-6 | Scrolling | Smooth at any buffer size |

See [PRD, Section 3.1](../PRD.md) for the full performance requirements.

---

## 8. Glossary of Terms

| Term | Definition |
|---|---|
| **MUD** | Multi-User Dungeon — a text-based multiplayer game accessed via telnet |
| **MUSH / MUCK / MOO** | Variants of MUD with different server software and gameplay models |
| **World** | A single MUD server connection with its associated configuration |
| **Session** | Runtime instance managing a world's connection and all its subsystems |
| **Telnet** | Network protocol (RFC 854) used by MUD servers for communication |
| **IAC** | Interpret As Command — telnet escape byte (0xFF) that begins protocol sequences |
| **ANSI** | Terminal escape codes for colors and text formatting (SGR sequences) |
| **SGR** | Select Graphic Rendition — the ANSI escape sequence category for colors/attributes |
| **MCCP** | MUD Client Compression Protocol — zlib compression over telnet (v2 = option 86, v3 = option 70) |
| **GMCP** | Generic MUD Communication Protocol — structured JSON data exchange (option 201) |
| **NAWS** | Negotiate About Window Size — telnet option for reporting terminal dimensions (RFC 1073) |
| **TTYPE** | Terminal Type negotiation — telnet option for reporting client identity (RFC 1091) |
| **MSSP** | MUD Server Status Protocol — server metadata exchange (option 70, shared with MCCP v3) |
| **MXP** | MUD eXtension Protocol — markup for clickable links and styled text (option 91) |
| **TLS** | Transport Layer Security — encryption layer for TCP connections |
| **Trigger** | Pattern-matched rule that fires actions when MUD output matches |
| **Alias** | Command substitution rule that transforms user input before sending to server |
| **Timer** | Periodic or scheduled command/callback execution |
| **Macro** | Key binding that sends a command or invokes a script on keypress |
| **Speed walking** | Shorthand notation for movement commands (e.g., `3n2e` = north north north east east) |
| **Command stacking** | Splitting a single input into multiple commands via separator (default `;`) |
| **Span** | A run of text sharing identical formatting attributes (color, bold, etc.) |
| **TextSpan** | The `@dataclass` representing a single span of formatted text |
| **Line** | A `@dataclass` containing a list of TextSpans plus metadata (timestamp, source, etc.) |
| **EventBus** | Typed publish/subscribe system for decoupled cross-layer communication |
| **Pipeline** | Chain of processing calls that data flows through sequentially, orchestrated by Session |
| **ADR** | Architecture Decision Record — a document capturing a specific technical decision and its rationale |
| **ScriptAPI** | The set of functions exposed to Lua and Python scripts |
| **ScriptContext** | Protocol/interface that ScriptAPI depends on, abstracting the concrete Session |
| **Origin** | Field on automation rules: `"config"` (persisted JSON) or `"script"` (ephemeral, runtime-created) |