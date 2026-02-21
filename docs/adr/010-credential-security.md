# ADR-010: Credential Security via OS Keychain

**Status**: Accepted

## Context

ADR-007 specifies that per-world configuration — including connection credentials like passwords — is stored in plain JSON files under `worlds/{world_name}/world.json`. While this works well for non-sensitive settings, storing passwords in plain text on disk is a security gap.

This matters for two practical reasons:

1. **Config sharing**: Power users share world configs (triggers, aliases, connection settings) with other players. The "selective export/import" benefit described in ADR-007 is undermined if `world.json` contains passwords alongside connection settings — users must remember to scrub credentials before sharing.
2. **Disk exposure**: Plain-text passwords are visible to any process or user with read access to the config directory, and persist in backups, cloud sync, and version control.

The PRD references auto-login (CONN-5) with credentials "stored in world config" but doesn't specify a protection mechanism.

## Decision

Use the **`keyring`** library to store passwords in the OS keychain. The `keyring` library is cross-platform and delegates to the native secret store:

- **macOS**: Keychain Services
- **Linux**: Secret Service API (GNOME Keyring / KWallet)
- **Windows**: Windows Credential Locker

The integration works as follows:

**Storage convention**:
- Service name: `wintermux`
- Username key: `{world_name}` (matches the world directory name)
- `world.json` stores `"password": "keyring"` as a sentinel value indicating the real password lives in the OS keychain

**Reading a password**:
```python
password_field = world_config.get("password", "")
if password_field == "keyring":
    password = keyring.get_password("wintermux", world_name)
else:
    password = password_field  # plain-text fallback
```

**Writing a password** (from settings dialog or first-time setup):
```python
keyring.set_password("wintermux", world_name, password)
world_config["password"] = "keyring"  # write sentinel to JSON
```

**Fallback**: If the `keyring` backend is unavailable (headless Linux without a secret service, minimal container environments), fall back to plain-text storage in `world.json` and log a warning at startup:
```
WARNING: No keyring backend available. Passwords will be stored in plain text.
```

**Migration**: On first load, if `world.json` contains a plain-text password (any value other than `""`, `"keyring"`, or absent), automatically migrate it to the keychain and replace the JSON value with the `"keyring"` sentinel.

## Consequences

**Good**:
- **Credentials not on disk**: Passwords are protected by OS-level encryption and access control rather than sitting in a readable JSON file
- **Safe config sharing**: Users can freely share or version-control their world directories without worrying about credential leakage
- **OS-level protection**: Leverages platform-native security (Keychain Access prompts on macOS, D-Bus secret service on Linux) rather than rolling custom encryption
- **Transparent migration**: Existing users with plain-text passwords are migrated automatically on first load with no manual steps

**Bad**:
- **Adds `keyring` dependency**: One additional PyPI package. Mitigation: `keyring` is well-maintained, widely used, and has no compiled extensions on macOS/Windows (uses ctypes/cffi for native APIs).
- **Slightly more complex config load path**: Password retrieval is no longer a simple dict lookup. Mitigation: isolated behind a single helper function, not scattered across the codebase.

**Neutral**:
- Config portability is preserved — copy a world directory to a new machine and everything works except the password, which must be re-entered once. This is the expected behavior (you wouldn't expect keychain entries to follow a directory copy).
- The `"keyring"` sentinel is human-readable and self-documenting in the JSON file. Users who open `world.json` can immediately see that the password is stored securely elsewhere.
- World deletion should call `keyring.delete_password("wintermux", world_name)` to clean up the keychain entry.
