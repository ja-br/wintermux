# ADR-008: Directory-Based Plugin Format

**Status**: Accepted

## Context

Plugins are bundles of related triggers, aliases, timers, variables, and scripts that can be shared between worlds and distributed to other users. MUSHclient uses a single XML file per plugin containing everything. Mudlet uses a zip-based format (.mpackage) containing XML and Lua files.

We need a plugin format that is:
- Easy for developers to create and debug
- Distributable (share one file or directory)
- Inspectable (users should be able to read what a plugin does before installing)
- Able to contain both Lua and Python scripts
- Versionable (git-friendly during development)

Alternatives considered:

- **Single XML file**: Embedding scripts in XML is painful to write and debug. XML CDATA sections obscure the code. Not git-friendly.
- **Python package (pip-installable)**: Familiar to Python devs but overly complex for MUD plugins. Requires understanding setuptools, pyproject.toml, etc. Overkill.
- **Zip archive with manifest**: Distributable as a single file but opaque during development. Must unzip to edit.

## Decision

A plugin is a **directory** containing a `manifest.json` and script files. For distribution, the directory can be zipped.

```
com.example.chat-capture/
├── manifest.json
├── init.lua          # Main Lua script (optional)
├── helpers.lua       # Additional Lua modules (optional)
└── init.py           # Main Python script (optional)
```

**manifest.json**:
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
    "triggers": [...],
    "aliases": [...],
    "timers": [],
    "variables": {}
}
```

**Installation locations**:
- Global plugins: `$CONFIG_DIR/plugins/{plugin_id}/`
- Per-world state: `$CONFIG_DIR/worlds/{world}/plugins/{plugin_id}.json`

**Lifecycle**: `load()` → `install()` → `enable()` → running → `disable()` → `uninstall()`

## Consequences

**Good**:
- **Developer experience**: edit scripts in any editor/IDE, no build step, git-friendly
- **Inspectable**: manifest.json clearly declares what triggers/aliases/scripts the plugin contains. Users can read the code before enabling.
- **Distributable**: zip the directory for sharing. Unzip to install.
- **Flexible**: scripts can define additional triggers/aliases dynamically at runtime via the ScriptAPI, beyond what's declared in the manifest
- **Separable state**: plugin definitions (code) are global, plugin state (variables) is per-world. Installing a plugin doesn't leak state between worlds.

**Bad**:
- Must implement a plugin loader that reads manifests, validates schemas, and manages lifecycle
- Must implement a plugin manager UI for install/enable/disable/uninstall
- Zip distribution is slightly less polished than a dedicated format (e.g., .mpackage). Mitigation: the client can accept either a directory or a .zip file and handle both transparently.

**Neutral**:
- The `api_version` field in the manifest enables future API evolution without breaking old plugins
- Reverse-domain-name IDs (`com.example.chat-capture`) prevent naming collisions
- Triggers/aliases/timers declared in the manifest use the same JSON schema as the per-world config files (defined in ADR-007), so there's one format to learn
