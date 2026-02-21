# ADR-001: Tech Stack — Python + PySide6

**Status**: Accepted

## Context

A cross-platform MUD client targeting macOS and Linux We need to choose a language and GUI framework that balances:

- Cross-platform native feel (macOS + Linux)
- Development speed (this is a solo/small-team project)
- Performance (500K-line scrollback, real-time network I/O)
- Scripting integration (must embed Lua; Python as a second scripting language is natural if the host is Python)
- GUI richness (custom widgets, drag-and-drop toolbars, multiple windows)

Alternatives considered:

- **Rust + Tauri**: Best raw performance, but web-based UI makes custom text rendering harder. Tauri's webview has no equivalent of QPainter for custom scrollback widgets.
- **C++ + Qt**: Maximum performance but significantly slower development for UI dialogs, config management, and scripting integration.
- **Electron/TypeScript**: Fastest UI development but heavy memory footprint. Custom high-performance text rendering in a browser is fighting the platform.

## Decision

Use **Python 3.12+** with **PySide6 (Qt 6.6+)** as the GUI framework.

## Consequences

**Good**:
- Rapid development of dialogs, config screens, and UI chrome
- Python is one of the two target scripting languages, so the host language and script language share an ecosystem
- PySide6 provides mature, native-feeling widgets on all platforms
- Qt's QPainter gives us the low-level rendering control needed for the custom output widget
- PySide6.QtAsyncio provides asyncio integration out of the box (no third-party deps for async)
- `lupa` provides excellent Lua embedding in Python
- Minimal dependency footprint: PySide6, lupa, platformdirs

**Bad**:
- Python is slower than C++/Rust for CPU-bound work. Mitigation: the hot path (rendering) is O(visible_lines) not O(total_lines), and Qt's C++ QPainter does the actual pixel work.
- Application packaging for distribution is more complex than compiled languages (PyInstaller/briefcase needed)
- PySide6 binary is ~100MB, making the final package larger than a C++ equivalent

**Neutral**:
- Windows support comes for free via Qt, but is not a testing target for v1
- Python's GIL is irrelevant since we're single-threaded by design (see ADR-003)
