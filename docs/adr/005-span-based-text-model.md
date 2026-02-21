# ADR-005: Span-Based Text Model

**Status**: Accepted

## Context

Every line of MUD output must store both text and formatting (colors, bold, italic, etc.). There are two common approaches:

### Per-character model (Mudlet's approach)

Each character has its own formatting struct:

```
Line = [TChar('H', fg=red, bold=True), TChar('i', fg=red, bold=True), TChar('!', fg=white, bold=False)]
```

Memory: ~80-100 bytes per character. A typical 80-character line = ~7 KB. At 500K lines = ~3.5 GB. This is Mudlet's `TChar` approach and is a major contributor to Mudlet's high memory usage.

### Span-based model (run-length encoded)

Consecutive characters sharing the same formatting are grouped into a span:

```
Line = [TextSpan("Hi", fg=red, bold=True), TextSpan("!", fg=white, bold=False)]
```

Memory: ~100 bytes per span. A typical line with 5 spans = ~580 bytes. At 500K lines = ~290 MB.

## Decision

Use a **span-based text model**. Each `Line` contains a list of `TextSpan` objects, where each span holds a string and its formatting attributes.

```python
@dataclass(slots=True)
class TextSpan:
    text: str
    fg: tuple[int, int, int]       # RGB
    bg: tuple[int, int, int]       # RGB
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
    source: str = ""
    raw: bytes = b""
    omitted: bool = False
```

## Consequences

**Good**:
- ~10x less memory than per-character model (290 MB vs 3.5 GB at 500K lines)
- Rendering is natural: iterate spans, set pen color, draw text. No per-character overhead.
- Serialization for logging is straightforward: concatenate span text
- ANSI parser produces spans directly (each SGR change starts a new span)

**Bad**:
- Character-level operations require span splitting. For example, highlighting word "hello" within span "say hello there" requires splitting into three spans: "say ", "hello", " there". This adds complexity to trigger word-highlighting.
- Finding the character at column N requires iterating spans and summing lengths (though this is fast for typical span counts of 3-8).

**Neutral**:
- `slots=True` on the dataclasses reduces per-instance memory overhead by ~40% vs regular dataclasses
- The `raw` bytes field on Line can be cleared after logging to reclaim ~50 bytes/line
