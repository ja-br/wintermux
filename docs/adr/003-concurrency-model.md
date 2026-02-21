# ADR-003: Single-Threaded Concurrency via QtAsyncio

**Status**: Accepted

## Context

A MUD client has several concurrent concerns:

- Network I/O: reading bytes from multiple TCP connections
- Timer firing: periodic and scheduled events
- UI responsiveness: painting, input handling, dialog interaction
- Script execution: Lua/Python callbacks triggered by events

The traditional approach is to put networking on a background thread and marshal data to the UI thread via signals. This introduces synchronization complexity: the output buffer, trigger engine, and script state must all be thread-safe.

Alternatives considered:

- **Threaded networking + Qt signals**: Network thread reads data, emits Qt signals to main thread for processing. Requires thread-safe buffer access, careful signal/slot connection types, potential for race conditions in trigger state.
- **QThread + moveToThread**: Qt's threading model. Same synchronization concerns, plus Qt threading has subtle footguns (can't move widgets to other threads, signal connection types matter).
- **qasync (third-party)**: Third-party library bridging asyncio and Qt. Works but is not officially maintained and has had compatibility issues with newer PySide6 versions.

## Decision

Use **`PySide6.QtAsyncio`** (available since PySide6 6.6) to run a single event loop that handles both Qt events and asyncio coroutines on the main thread.

All processing — network reads, telnet parsing, ANSI parsing, trigger evaluation, timer callbacks, script execution, and UI updates — happens on the main thread.

## Consequences

**Good**:
- Zero threading synchronization: no mutexes, no locks, no race conditions
- The `OutputBuffer`, trigger engine, alias engine, and script state are all safely accessed from one thread
- `asyncio.StreamReader`/`StreamWriter` provide clean, readable async networking code
- Timers use `asyncio.call_later`, integrating naturally with the same event loop
- No thread pool management, no worker lifecycle concerns

**Bad**:
- A slow script callback (e.g., a Lua function that takes 2 seconds) will freeze the UI for that duration. Mitigation: configurable script timeout (default 500ms) with warning log. Documentation will strongly recommend keeping callbacks fast.
- CPU-intensive work (e.g., regex matching across thousands of triggers on a fast-scrolling MUD) could theoretically cause frame drops. Mitigation: trigger evaluation is very fast in practice (<1ms for 100 triggers). If this becomes an issue, we can use `asyncio.to_thread()` for specific hot paths.

**Neutral**:
- Python's GIL would make true parallelism difficult anyway, so single-threaded design loses nothing.
- If we ever need to offload heavy work, `asyncio.to_thread()` is available as an escape hatch.
