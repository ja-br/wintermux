# Architecture Decision Records

ADRs capture significant architectural decisions made during development. Each record is immutable once accepted -- if a decision is reversed, a new ADR supersedes it rather than editing the original.

## Format

Each ADR follows the [Michael Nygard format](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions):

- **Status**: Proposed | Accepted | Deprecated | Superseded by ADR-XXXX
- **Context**: The forces at play, why this decision needs to be made
- **Decision**: What we chose to do
- **Consequences**: What follows from this decision (good, bad, and neutral)

## Index

| ADR | Title | Status |
|-----|-------|--------|
| [001](001-tech-stack.md) | Tech stack: Python + PySide6 | Accepted |
| [002](002-output-widget-rendering.md) | Custom QPainter output widget | Accepted |
| [003](003-concurrency-model.md) | Single-threaded QtAsyncio | Accepted |
| [004](004-custom-telnet.md) | Custom telnet implementation | Accepted |
| [005](005-span-based-text-model.md) | Span-based text model | Accepted |
| [006](006-scripting-languages.md) | Lua + Python scripting | Accepted |
| [007](007-configuration-format.md) | JSON file-per-concern configuration | Accepted |
| [008](008-plugin-system.md) | Directory-based plugin format | Accepted |
| [009](009-event-bus.md) | Typed event bus for layer decoupling | Accepted |
| [010](010-credential-security.md) | Credential security via OS keychain | Accepted |