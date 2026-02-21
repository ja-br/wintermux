# ADR-007: JSON File-Per-Concern Configuration

**Status**: Accepted

## Context

The client needs to persist a significant amount of configuration:

- Global preferences (theme, font defaults, behavior)
- Per-world connection settings (host, port, SSL, auto-connect)
- Per-world display settings (colors, fonts, scrollback size)
- Per-world triggers, aliases, timers, macros (potentially hundreds each)
- Per-world script variables
- Per-world command history
- Plugin manifests and per-world plugin state
- Toolbar layout

This configuration must be:
- Human-readable and editable (power users will want to hand-edit)
- Portable (copy a world's config to a new machine)
- Resilient (corruption in one file shouldn't break the whole app)
- Versioned (support future schema migrations)

Alternatives considered:

- **Single JSON/YAML file**: Simple but brittle. One parse error breaks everything. File grows unwieldy with many worlds and hundreds of triggers.
- **SQLite database**: Excellent for querying but not human-readable. Overkill for config that's read once at startup. Adds a binary dependency.
- **YAML files**: Human-friendly but has well-known gotchas (`no` → `False`, `3.0` → `float`). Requires `pyyaml` dependency.
- **TOML files**: Good for flat config but awkward for deeply nested structures (trigger definitions with nested action lists). Requires `tomli`/`tomllib`.
- **XML**: Verbose, hard to hand-edit, no advantage over JSON for our use case.

## Decision

Use **JSON files** organized in a **file-per-concern** structure within **per-world directories**.

```
$CONFIG_DIR/                          # platformdirs.user_config_dir("wintermux")
├── settings.json                     # Global preferences
├── toolbar_layout.json               # Toolbar button order
└── worlds/
    └── {world_name}/
        ├── world.json                # Connection, display, colors, protocols
        ├── triggers.json             # Trigger definitions
        ├── aliases.json              # Alias definitions
        ├── timers.json               # Timer definitions
        ├── macros.json               # Key bindings
        ├── variables.json            # Script variables
        ├── history.json              # Command history
        └── plugins/
            └── {plugin_id}.json      # Per-world plugin state
```

All files include a `"version": 1` field for schema migration.

Config directory is resolved via `platformdirs`:
- macOS: `~/Library/Application Support/wintermux/`
- Linux: `~/.config/wintermux/`

## Consequences

**Good**:
- **Isolation**: corrupt `triggers.json` doesn't affect `aliases.json` or `world.json`. Each file loads independently with fallback to defaults.
- **Portability**: copy `worlds/discworld/` to a new machine and it just works
- **Human-readable**: users can hand-edit triggers, aliases, etc. with any text editor
- **No extra dependencies**: Python stdlib `json` module is sufficient
- **Diffable**: JSON files in a git repo show meaningful diffs
- **Selective export/import**: share just your triggers or just your aliases. Credentials are stored in the OS keychain rather than in JSON files (see [ADR-010](010-credential-security.md)), so world directories are safe to share or version-control without scrubbing secrets

**Bad**:
- Multiple file reads at startup (one per concern per world). Mitigation: these are small files, total I/O is <10ms.
- JSON doesn't support comments. Mitigation: we can use a `"notes"` or `"description"` field in each definition.
- JSON requires escaping in regex patterns (backslashes). Mitigation: document this clearly and provide editor dialogs that handle escaping automatically.

**Neutral**:
- Atomic writes (write to `.tmp`, then `os.replace()`) prevent corruption on crash
- The version field enables future schema migration without breaking existing configs
