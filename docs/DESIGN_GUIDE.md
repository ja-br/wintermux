# Design Guide

Principles governing implementation of winterMUX. Each principle is stated as an invariant with the concrete cost of violation in this codebase.

---

## 1. Qt-Free Core

All layers below UI (core, networking, parsing, automation, scripting) have zero PySide6 imports.

**Violation cost**: Tests require a `QApplication` instance, adding startup overhead per test run, making TDD impractical. Mocking Qt widgets is fragile and version-dependent. The entire automation and scripting layer becomes untestable in CI without a display server.

**Constraint**: No `from PySide6` import in any module outside `ui/`. The event bus bridges core logic to the GUI — UI subscribes to events and calls `self.update()`. If you need a Qt type in core (e.g., `QColor`), use a plain Python equivalent (RGB tuple, attribute flags) and convert at the UI boundary.

---

## 2. Strict Layer Dependency

```
UI → Scripting → Automation → Parsing → Networking → Core
```

Each layer may only import from layers below it. No lateral imports, no upward imports.

**Violation cost**: A circular import between `automation` and `scripting` means you cannot load triggers without initializing the Lua runtime. A reference from `parsing` to `automation` means you cannot test the ANSI parser without constructing a TriggerEngine. These couplings compound: eventually nothing is testable in isolation and every change requires full-stack integration.

**Constraint**: If layer N needs to notify layer N+1, publish an event on the EventBus. If layer N+1 needs to call into layer N, pass a callback or protocol at construction time. Never import a higher layer's module.

---

## 3. Event-Driven Decoupling

Systems communicate through typed dataclass events on the EventBus.

**Violation cost**: Direct method calls between systems (e.g., `OutputWidget` calling `TriggerEngine.evaluate()`) create hidden dependencies. When you refactor one system, the caller breaks. When you want to add a second listener (logging, metrics), you must modify the publisher.

**Constraint**: Events are dataclasses with typed fields. Publishers know nothing about subscribers. The EventBus instance is passed via constructor injection — not imported as a module global. Because EventBus is a single shared instance across Sessions, every handler must filter on `event.session_id` to avoid cross-world interference. A single shared EventBus is simpler than per-Session instances (no lifecycle management, no cross-session routing) and the filtering cost is negligible (single integer comparison, tens of subscribers).

---

## 4. Explicit State Machines

All temporal or conditional logic with more than two states must be expressed as a named state machine with documented transitions.

**Violation cost**: Implicit state (boolean flags, nested if/else chains) creates states that are unreachable, untestable, or produce undefined behavior. A telnet parser with implicit state will silently corrupt output on malformed input. A connection manager with implicit state will attempt to send data while disconnected.

**Constraint**: The following are explicit state machines: telnet protocol (DATA/IAC/SB/SB_DATA/SB_IAC), ANSI parser (NORMAL/ESCAPE/CSI_PARAM/OSC), connection lifecycle (DISCONNECTED/CONNECTING/NEGOTIATING/CONNECTED/RECONNECTING), plugin lifecycle (not_installed/installed_disabled/enabled_running), and split-screen activation (single_pane/split_active). Each must be implemented as an enum state with a transition function, not as scattered boolean checks. Invalid transitions must raise, not silently no-op.

---

## 5. Defensive Parsing

All parsers receive untrusted bytes from the network and must be robust against adversarial or malformed input.

**Violation cost**: A MUD server (or MITM) sends a telnet subnegotiation that never terminates — the SB_DATA state accumulates bytes until the process runs out of memory and crashes. A line with no newline for 10MB of continuous text fills the ANSI parser's span accumulator until the client freezes. An invalid UTF-8 sequence in the middle of a line causes a decode exception that kills the read loop, disconnecting the user silently.

**Constraint**: Subnegotiation buffer is capped (e.g., 64KB) — excess bytes discard the subnegotiation and return to DATA state. ANSI CSI parameter accumulation is capped (e.g., 256 bytes). Lines without a newline are forcibly split at a configurable maximum (e.g., 8KB). UTF-8 decoding uses `errors='replace'`. No parser state machine may accumulate unbounded data. Every parser must handle truncated sequences at TCP read boundaries — a CSI sequence split across two `read()` calls must resume correctly, not corrupt state.

---

## 6. Resource Bounding and Backpressure

Pipeline throughput is bounded. When input rate exceeds processing capacity, the system sheds load gracefully rather than queuing unboundedly.

**Violation cost**: A MUD server floods 10,000 lines/second. The synchronous pipeline (Telnet → ANSI → Triggers → Log → Buffer) runs on the main thread. The asyncio read buffer grows without bound because `_read_loop` processes data faster than paint events can drain it. The event loop never returns to processing Qt events. The UI freezes. The user cannot even click Disconnect.

**Constraint**: The read loop must yield to the event loop periodically (e.g., after processing N lines or M milliseconds per batch). Paint events coalesce — multiple `LineReceived` events between frames result in a single `viewport().update()`. If trigger evaluation becomes the bottleneck (100 triggers × 10K lines/sec), lines that have scrolled past the viewport skip full trigger evaluation or triggers are evaluated in priority-ordered batches. The OutputBuffer's `deque(maxlen=500_000)` is the backstop, but UI responsiveness is the real constraint.

---

## 7. UI Responsiveness as a Hard Constraint

No synchronous operation on the main thread may exceed 16ms (one frame at 60fps).

**Violation cost**: A trigger regex compilation on a complex pattern blocks the event loop for 50ms — visible jank. Word-wrap cache invalidation on window resize recomputes all 500K lines synchronously — multi-second freeze. Scrollback search with a complex regex scans the entire buffer — the UI is unresponsive until it completes. Loading `triggers.json` for a world with 5,000 triggers blocks startup.

**Constraint**: Operations that may exceed 16ms must be chunked across event loop iterations (`asyncio.get_event_loop().call_soon(next_chunk)` or `await asyncio.sleep(0)`) or offloaded via `asyncio.to_thread()`. Word-wrap recomputation on resize processes lines in batches, rendering visible lines first. Scrollback search runs incrementally, yielding after each batch. Regex patterns are compiled lazily or in a background task. Profile render cycles — if `paintEvent()` exceeds 16ms, the OutputWidget's rendering algorithm must be optimized before adding features.

---

## 8. Rendering Performance: O(visible), Never O(total)

OutputWidget rendering time is proportional to visible lines (~50-80), never to total buffer size (up to 500K).

**Violation cost**: A naive scrollbar range calculation that iterates all lines to sum wrapped row counts takes O(500K) per resize — seconds of freeze. A render pass that searches backward from the scroll position through all lines to find the first visible one is O(N). A selection highlight that recomputes the entire selection region every frame is O(selected_lines) which could be the full buffer.

**Constraint**: Scrollbar total is maintained as a running counter: incremented on line append (`+= wrapped_count(new_line)`), decremented on eviction (`-= wrapped_count(old_line)`), fully recomputed only on resize (amortized via chunking per principle 7). Word-wrap results are cached in an LRU (~10K entries). The `paintEvent()` method walks forward from `first_visible_line` and stops when `y > viewport_height`. The monotonic `_total_appended` counter enables O(1) scroll position mapping. Any new OutputWidget feature must prove it does not introduce O(total_lines) in its hot path.

---

## 9. Composition Over Inheritance

Behavior is assembled from smaller parts rather than built through class hierarchies.

**Violation cost**: TriggerEngine, AliasEngine, TimerScheduler, and MacroMap have superficially similar CRUD operations (add, delete, enable, group management). The temptation to DRY them into a shared `AutomationEngine` base class creates a God hierarchy where changes to trigger evaluation semantics require understanding alias expansion. Timer scheduling (async, interval-based) has nothing in common with macro lookup (sync, key-event-based) beyond "has a name and an enabled flag."

**Constraint**: No shared base class for automation engines. If group management or enable/disable logic is genuinely duplicated, extract it as a standalone utility or mixin, not a parent class. Use inheritance only where Qt requires it (widget subclassing). Session composes its subsystems via constructor — it does not inherit from any of them.

---

## 10. Dependency Inversion at Layer Boundaries

High-level layers depend on abstractions (protocols/ABCs), not on concrete implementations of lower layers.

**Violation cost**: `ScriptAPI.__init__` takes a concrete `Session` and reaches into `self._session.connection.send()`, `self._session.output_buffer.append()`, `self._session.world.variables`. Testing ScriptAPI requires constructing a full Session with a real MudConnection, OutputBuffer, World, and EventBus. Mocking Session means mocking a deep object graph with nested attribute access. Every internal refactor of Session breaks ScriptAPI.

**Constraint**: ScriptAPI depends on a `ScriptContext` protocol that exposes `send(text)`, `append_line(line)`, `get_variable(name)`, `set_variable(name, value)`, `execute_command(text)`. Session implements this protocol. Tests provide a stub. Similarly, pipeline stages depend on abstract stage interfaces, not on concrete engine classes. Telnet option handlers conform to an `OptionHandler` protocol (registered by option code), not to a base class.

---

## 11. Separation of Concerns

Each module has one reason to change.

**Violation cost**: If `TriggerEngine.evaluate()` both matches patterns and executes actions (sending commands, calling scripts, modifying line colors), a bug in script execution can halt trigger evaluation for subsequent triggers. Changing how highlights work requires touching the matching code. Adding a new action type requires modifying the evaluation loop.

**Constraint**: `TriggerEngine` evaluates patterns and returns matches. A separate `ActionExecutor` processes the actions for each match. This means trigger evaluation completes fully even if an action fails. New action types are added to the executor, not the engine.

---

## 12. Idempotent Internal Operations

State transitions and side-effecting operations are safe under re-entry.

**Violation cost**: `TimerScheduler.start()` called twice schedules every timer twice — two `asyncio.TimerHandle` instances per timer, both firing. The `_handles` dict overwrites the old handle reference, leaking the first with no way to cancel it. `EventBus.subscribe()` called twice with the same handler fires the handler twice per event — if `OutputWidget.__init__` runs twice (tab recreation, widget re-parenting), every line is processed twice. Double-clicking "Enable" on a plugin calls `OnEnable` while the first enable is still running. `_save_state()` called on disconnect AND application exit may overwrite the first save with stale data.

**Constraint**: `subscribe()` deduplicates handlers (use a set, or check before appending). `TimerScheduler.start()` cancels existing handles before scheduling. Plugin `enable()` is a no-op if already enabled — guard with state check. Config save operations are gated: `_save_state()` tracks whether it has already saved since last modification and skips if clean. All state transitions verify the current state before acting.

---

## 13. State Isolation

Each Session owns its state. No cross-world mutation.

**Violation cost**: A Lua script in World A calls `SetVariable("hp", "100")`. If variables are shared or if the ScriptAPI accidentally references the wrong Session, World B's variables are corrupted. A trigger in World A that calls `Send("quit")` through a stale Session reference sends the command to World B's connection.

**Constraint**: Each Session owns its own TriggerEngine, AliasEngine, TimerScheduler, ScriptEngine, OutputBuffer, CommandHistory, and variables dict. Script runtimes (LuaHost, PythonHost) are instantiated per Session with their own globals. No shared mutable state between Sessions except the EventBus (which uses session_id filtering) and global config (read-only after load).

---

## 14. Explicit Data Flow

All data flow between systems is explicit, documented, and predictable.

**Violation cost**: If the processing pipeline has undocumented side channels (e.g., the TriggerEngine directly modifying the OutputBuffer instead of returning results to the Session), adding a new processing step between them misses the write. Debugging data corruption requires tracing implicit paths instead of following the documented pipeline.

**Constraint**: The server→display pipeline is the canonical data path: `TCP bytes → TelnetProtocol → AnsiParser → TriggerEngine → ActionExecutor → Logger → OutputBuffer → EventBus(LineReceived) → OutputWidget`. The Session calls each engine in sequence; engines return results without performing I/O (stateful engines like TelnetProtocol and AnsiParser maintain internal parsing state), and the Session performs side effects (logging, buffer append, event publishing) between calls. The user→server pipeline is: `Enter → History → Command Stacking → Speed Walk → Alias Engine → Echo → MudConnection.send()`. No stage may bypass stages downstream of it. If a trigger needs to send a command, it goes through `Session.process_command()` (entering the user→server pipeline), not directly to `MudConnection.send()`.

---

## 15. Deterministic Engines

Pipeline processing and automation engines produce the same output given the same input state.

**Violation cost**: A trigger that behaves differently depending on wall-clock time or event ordering is impossible to test deterministically. A flaky test for alias expansion that depends on timer state wastes debugging time.

**Constraint**: `TriggerEngine.evaluate(line)`, `AliasEngine.expand(command)`, and `AnsiParser.feed(data)` are pure functions of their input and their internal state. They do not read clocks, random sources, or network state. Non-determinism is confined to I/O boundaries: network read timing, user input timing, `asyncio.call_later` scheduling (which is best-effort, not precise — a 400ms script callback delays all pending timers).

---

## 16. Asynchronous Isolation

Engines express intent. The Session orchestrates async I/O.

**Violation cost**: If `TriggerEngine` directly calls `await connection.send()`, it becomes an async function. Every caller must await it. The pipeline becomes async end-to-end, complicating error handling and making evaluation order depend on the event loop. A trigger that sends a command and then checks a variable may see the variable in an unexpected state because the send yielded control.

**Constraint**: Automation engines return results (matches, expanded commands, actions to execute). The Session/pipeline interprets those results and performs async operations. `TriggerEngine.evaluate()` returns `list[TriggerMatch]`, each containing actions. The pipeline executor calls `asyncio.ensure_future(connection.send())` for send actions. Engines remain synchronous and testable.

---

## 17. Declarative Automation, Imperative Scripts

Automation rules are declarative data loaded from JSON. Scripts can create rules imperatively at runtime.

**Violation cost**: If the two paths are not reconciled, a user edits triggers in the dialog (which reads `triggers.json`), while a plugin has added triggers via `AddTrigger()` at runtime. The user clicks Save. The dialog serializes its in-memory list back to `triggers.json`, silently erasing the plugin-added triggers. The user restarts the client and their plugin triggers are gone.

**Constraint**: Triggers, aliases, and timers have an `origin` field: `"config"` (loaded from JSON, persisted on save) or `"script"` (added at runtime by ScriptAPI, persisted separately or treated as ephemeral). The UI dialog displays both but only persists `origin="config"` items to the JSON files. Script-added items are ephemeral — they exist only for the lifetime of the Session. Plugins that need persistent triggers must recreate them in their `OnEnable` callback.

---

## 18. Stable External Contracts

ScriptAPI function signatures, plugin manifest schema, and config file schema are external contracts that users and plugin authors depend on.

**Violation cost**: Renaming `ColourNote` to `color_note` in ScriptAPI breaks every Lua script in the MUD community that uses the MUSHclient convention. Changing `triggers.json` schema without a migration path corrupts every user's trigger definitions on upgrade. Removing a field from `manifest.json` breaks installed plugins silently.

**Constraint**: ScriptAPI function names follow MUSHclient conventions and are frozen once published. Adding new functions is always safe. Removing or renaming requires a deprecation cycle: the old name works but logs a warning for at least one major version. All JSON files include `"version": 1` for schema migration. Config loading must handle all previous versions — migrate on read, write current version. Plugin manifest `api_version` gates which ScriptAPI features are available.

---

## 19. Consistency Across Viewpoints

State observed from different viewpoints may be temporarily inconsistent. The system degrades gracefully rather than corrupting.

**Violation cost**: Split-screen mode: the frozen upper pane holds a scroll offset pointing to line N. The buffer evicts line N (deque overflow). The upper pane's `paintEvent` requests line N from `OutputBuffer.get_range()` — crash or garbage. In-memory config vs. on-disk config: the user has the trigger editor dialog open, a script calls `AddTrigger()`, the in-memory trigger list and the dialog's copy diverge. GMCP: the server sends a partial `Char.Vitals` update (handler parses package name, then crashes before parsing JSON). The UI reads the vitals dict and sees stale data for that package.

**Constraint**: `OutputBuffer.get_range()` clamps requests to the valid range — if a pane's offset refers to an evicted line, it snaps to the oldest available line rather than crashing. The frozen pane's offset is validated against `_total_appended - len(_lines)` before each paint. Config dialogs reload from the canonical in-memory state when brought to focus, or subscribe to `ConfigChanged` events. GMCP updates are atomic: the handler parses the full payload before publishing the event. If parsing fails, no event is published and the previous state is retained.

---

## 20. Explicit Error Boundaries

Each system defines its failure domain. Failures do not propagate unpredictably.

**Violation cost**: `TriggerEngine.evaluate()` calls `_execute_actions()` inside its loop. An action calls a Lua function that raises. If the exception propagates, the remaining triggers are never evaluated — a user's highlight trigger doesn't fire because an unrelated sound trigger's script has a typo. The line may never reach the OutputBuffer, silently dropping MUD output. In the ANSI parser: a truncated CSI sequence split across TCP reads leaves the parser in `CSI_PARAM` state. The next read delivers normal text, which is accumulated as CSI parameters instead of displayed — corrupting all subsequent output until the next ESC resets state.

**Constraint**: `_execute_actions()` wraps each action in try/except. Failures are logged with trigger name, action type, and error message. The trigger loop continues. Script callback errors are caught at the ScriptEngine level — the caller receives an error code, not an exception. The ANSI parser treats any byte that is invalid for the current state as a signal to abort the current sequence and return to NORMAL state, emitting accumulated data as literal text. The telnet parser similarly returns to DATA state on any protocol violation, logging the malformed sequence.

---

## 21. Side Effect Containment

Side effects occur at defined boundaries, not within core logic.

**Violation cost**: If `AnsiParser.feed()` directly writes to a log file as it parses, you cannot test the parser without filesystem access. If `TriggerEngine.evaluate()` directly sends network data, you cannot evaluate triggers without a live connection. These hidden side effects make unit testing impossible and make the pipeline's behavior depend on external state.

**Constraint**: Parsers and engines are side-effect-free — they transform input to output. Side effects are confined to specific steps in the Session's pipeline orchestration: the Logger writes files, the OutputBuffer append adds lines, and the ActionExecutor sends commands. Config persistence happens only at explicit save points (user action, disconnect, application exit), with atomic writes (`.tmp` + `os.replace()`).

---

## 22. No Implicit Globals

All dependencies are passed explicitly via constructors.

**Violation cost**: A module-level `event_bus = EventBus()` singleton means tests cannot isolate EventBus instances — subscribing in one test leaks into another. A global `config` object means tests cannot run with different configurations in parallel. Import-time side effects mean importing a module changes program state.

**Constraint**: `EventBus`, `Config`, and all shared resources are instantiated by the application entry point and passed down via constructors. No module-level mutable state. No import-time side effects. Tests construct their own instances of every dependency.

---

## 23. Testability by Design

Every function, class, and module is independently testable without framework machinery.

**Violation cost**: If testing `TriggerEngine` requires constructing a `Session` (which requires `MudConnection`, `OutputBuffer`, `EventBus`, `World`, `ScriptEngine`...), writing a test for "does this regex trigger match this line" requires 50 lines of setup. Developers skip writing tests. Bugs ship.

**Constraint**: Core data structures (`TextSpan`, `Line`, `OutputBuffer`, `CommandHistory`) are plain Python with no dependencies. Engines accept their configuration (trigger list, alias list) directly, not via Session. Parsers accept bytes/strings and return structured results. The Qt-free constraint (principle 1) is the enabling mechanism, but testability also requires minimal constructor signatures and no deep dependency chains.

---

## 24. Inversion of Control

Systems do not call each other for orchestration. The Session coordinates.

**Violation cost**: If `TriggerEngine` calls `ScriptEngine.call()` directly, trigger evaluation now depends on the scripting layer. If `MudConnection` calls `AnsiParser.feed()` directly, the networking layer depends on the parsing layer. These direct calls create a web of cross-cutting dependencies that makes it impossible to replace, mock, or evolve any single system.

**Constraint**: `Session` is the orchestrator. It calls engines in sequence: `MudConnection` → `TelnetProtocol` → `AnsiParser` → `TriggerEngine` → `ActionExecutor` → `Logger` → `OutputBuffer`. Each engine returns results without performing I/O; stateful engines (TelnetProtocol, AnsiParser) maintain internal parsing state but have no external side effects. The Session handles side effects between calls. Engines do not import or call each other. Adding a new processing step (e.g., rate-limiting) means adding a call in the Session's pipeline method, not modifying existing engines.

---

## 25. Data-Driven Configuration

Automation rules, color palettes, and behavioral configuration are data, not code.

**Violation cost**: If trigger patterns are hard-coded, users cannot customize them without modifying source. If the color palette is compiled in, theme support requires code changes. If timer intervals are constants, adjustment requires redeployment.

**Constraint**: Triggers, aliases, timers, macros, color palettes, and display settings are defined in JSON files loaded at runtime. The engines interpret this data. Adding a new trigger type (e.g., "color match") means adding a case to the engine's evaluator and a field to the JSON schema — not creating a new class. The default numpad navigation mapping, command separator character, and speed walk pattern are all configurable data, not code constants.