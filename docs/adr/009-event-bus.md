# ADR-009: Typed Event Bus for Layer Decoupling

**Status**: Accepted

## Context

The client has a clear layered architecture (see ADR-001): core, networking, parsing, automation, scripting, and UI. A key design goal is that layers below UI have **zero Qt/PySide6 imports**, making them independently testable.

This creates a communication problem: the networking layer needs to tell the UI that a new line arrived. The trigger engine needs to tell the UI to highlight a line. The connection layer needs to tell the status bar it disconnected.

Options for cross-layer communication:

- **Direct function calls**: Networking layer calls output widget methods directly. This creates a dependency from networking → UI, violating the layering constraint.
- **Qt signals/slots**: Natural for Qt apps, but requires the emitting object to inherit from QObject. This would force QObject into the core/networking layers, creating a Qt dependency everywhere.
- **Callback registration**: Each component accepts callback functions. Works but gets messy with many callbacks and no type safety.
- **Event bus (pub/sub)**: A central broker where publishers emit typed events and subscribers register handlers. Decouples publishers from subscribers entirely.

## Decision

Implement a **simple typed event bus** in the core layer. Events are Python dataclasses. Publishers call `publish(event)`. Subscribers call `subscribe(EventType, handler)`.

```python
class EventBus:
    _handlers: dict[type, list[Callable]]

    def subscribe(self, event_type: type, handler: Callable) -> None:
        handlers = self._handlers.setdefault(event_type, [])
        if handler not in handlers:          # deduplicate (Design Guide P12)
            handlers.append(handler)

    def unsubscribe(self, event_type: type, handler: Callable) -> None:
        self._handlers[event_type].remove(handler)

    def publish(self, event: Any) -> None:
        for handler in self._handlers.get(type(event), []):
            handler(event)
```

Event types:

```python
@dataclass
class Connected:        session_id: str
@dataclass
class Disconnected:     session_id: str; reason: str
@dataclass
class LineReceived:     session_id: str; line: Line
@dataclass
class CommandSent:      session_id: str; text: str
@dataclass
class GMCPReceived:     session_id: str; package: str; data: Any
@dataclass
class TriggerFired:     session_id: str; trigger_name: str; match_text: str
@dataclass
class WorldActivated:   session_id: str
@dataclass
class ConfigChanged:    world_name: str; section: str
```

## Consequences

**Good**:
- **Zero Qt dependency** in core, networking, parsing, automation, and scripting layers. They publish events via the bus without knowing who subscribes.
- **Testability**: unit tests can subscribe to events and assert they fire correctly, without any UI or Qt setup
- **Loose coupling**: adding a new subscriber (e.g., an activity indicator widget) requires zero changes to publishers
- **Typed events**: dataclass events are self-documenting and IDE-friendly (autocomplete, type checking)
- **Simple**: ~20 lines of code for the entire event bus. No framework, no dependency.

**Bad**:
- **No ordering guarantees**: subscribers are called in registration order, which may not be deterministic across runs. Mitigation: if ordering matters, use explicit sequencing (subscribe with priority) — but this hasn't been needed so far.
- **No async support**: `publish()` calls handlers synchronously. A slow handler blocks subsequent handlers. Mitigation: handlers should be fast (update a widget, append to a buffer). Heavy work should be scheduled as an asyncio task.
- **Debugging indirection**: "who published this event?" and "who's subscribed?" aren't obvious from reading code. Mitigation: events are grep-able dataclass names. Adding debug logging to `publish()` is trivial.

**Neutral**:
- Since we're single-threaded (ADR-003), `publish()` is inherently thread-safe with no synchronization needed.
- The event bus is a single shared instance across the application, passed via dependency injection (constructor parameter), not as a module-level global.
- The UI layer subscribes to events in widget `__init__` and unsubscribes in `closeEvent` / `deleteLater` to prevent stale handler references.
