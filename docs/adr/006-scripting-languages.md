# ADR-006: Lua + Python Scripting

**Status**: Accepted

## Context

The MUD community has standardized on Lua — Mudlet uses Lua exclusively, and most shared MUD scripts/plugins are written in Lua.

We need to choose which scripting languages to support for user automation (trigger callbacks, plugin development, interactive scripting).

Options:

- **Lua only**: Simplest. Covers 95%+ of the MUD scripting ecosystem. Implemented via `lupa`, which embeds LuaJIT into Python.
- **Lua + Python**: Lua for MUD community compatibility, Python for power users who want access to Python's ecosystem (data analysis, web APIs, etc.). Natural fit since the host application is Python.
- **Lua + JavaScript**: Broader developer appeal, but no precedent in the MUD community and adds a heavyweight dependency (V8 or QuickJS embedding).

## Decision

Support **Lua as the primary scripting language** and **Python as the secondary scripting language**.

- **Lua** via `lupa` (LuaJIT-backed): used for triggers, aliases, timers, and plugins. This is the recommended language for users.
- **Python** via restricted `exec()`: available for power users who need Python-specific capabilities. Dangerous builtins removed from the namespace as a convenience guard (not a security boundary — see Consequences below).

Both languages share the same `ScriptAPI` surface, with MUSHclient-compatible function names (e.g., `world.Send()`, `world.Note()`, `world.GetVariable()`).

## Consequences

**Good**:
- `lupa` is mature (v2.6, actively maintained), embeds LuaJIT for fast execution, and provides clean Python-Lua interop
- Python scripting requires no extra dependency since the host is Python
- The shared ScriptAPI means both languages have identical capabilities
- Per-world isolated runtimes: a script crash in one world can't affect another

**Bad**:
- Two scripting languages means two sets of documentation, two restriction approaches, and more surface area for bugs
- Python restriction via `exec()` with removed builtins is not bulletproof. A determined user could escape via introspection. Mitigation: document that Python scripts run with user-level permissions and should be treated like any code you run on your machine. The restriction prevents accidental damage, not malicious exploitation.
- `lupa` requires a C extension build (LuaJIT is compiled C). This complicates pure-Python distribution but is handled by wheel packages on common platforms.

**Neutral**:
- VBScript, JScript, and PerlScript from MUSHclient are not supported. These are Windows-specific (VBS/JS via Windows Script Host) and essentially unused in modern MUD scripting.
- Each world gets its own Lua runtime (`lupa.LuaRuntime` instance) and Python namespace. No shared state between worlds.

### lupa Integration Notes

Key gotchas that implementors must handle:

1. **Tuple unpacking**: Use `LuaRuntime(unpack_returned_tuples=True)` so Lua multi-return values work naturally
2. **None vs nil**: Use `lupa.none` when the distinction between Python `None` and Lua `nil` matters (especially in iteration)
3. **Attribute vs item access**: Use `lupa.as_attrgetter(obj)` when exposing Python objects with methods to Lua
4. **Restrict globals**: Remove dangerous Lua stdlib functions before exposing runtime to user scripts:
   - Remove: `os.execute`, `os.remove`, `os.rename`, `io.*`, `loadfile`, `dofile`
   - Keep: `os.time`, `os.clock`, `os.date`, `string.*`, `table.*`, `math.*`, `pairs`, `ipairs`, `type`, `tostring`, `tonumber`, `pcall`, `xpcall`
