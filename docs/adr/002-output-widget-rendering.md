# ADR-002: Custom QPainter Output Widget

**Status**: Accepted

## Context

The output window is the most important and performance-sensitive component in the client. It must:

- Hold up to 500,000 lines in its backing buffer
- Scroll smoothly at any buffer size
- Render ANSI-colored text with bold, italic, underline, reverse, and truecolor
- Support mouse text selection and copy
- Word-wrap correctly for monospace text
- Support freeze/unfreeze (pause scrolling)
- Support split-screen scrollback (two views into the same buffer)

Qt provides several built-in text display widgets:

- **QTextEdit**: Uses QTextDocument internally, a rich DOM-like structure. At 500K lines it becomes unusable — multi-second pauses on append, sluggish scrolling, high memory overhead.
- **QPlainTextEdit**: Uses QPlainTextDocumentLayout, significantly better than QTextEdit. Handles ~100K lines reasonably. But still stores all text in a QTextDocument, and appending/scrolling degrades as line count grows beyond ~200K. Also doesn't natively support per-character coloring without inserting QTextCharFormat objects (slow at scale).
- **QScintilla**: Designed for code editing, has good performance. But it's an extra C++ dependency, designed for editors not terminal output, and styling ANSI colors requires fighting its syntax highlighting system.

## Decision

Build a **custom widget subclassing `QAbstractScrollArea`** that renders text directly with `QPainter.drawText()`.

The widget:
- Reads only the visible line range from `OutputBuffer` (virtual scrolling)
- Computes word-wrap on the fly using monospace character width
- Caches wrap points per line in an LRU cache (~10K entries)
- Uses `QPainter` to draw each `TextSpan` with the correct color and font variant
- Manages its own scrollbar range based on total visual (wrapped) line count
- Implements mouse selection tracking and clipboard copy

## Consequences

**Good**:
- O(visible_lines) per paint event regardless of buffer size. Rendering 50-80 lines takes <5ms.
- Memory usage is the `OutputBuffer` (deque of Line objects) only — no duplicate QTextDocument storage
- Full control over rendering: colors, fonts, selection highlighting, link underlining, split-screen
- The scrollbar can reflect either logical lines or visual (wrapped) lines, our choice
- Two OutputWidget instances can share one OutputBuffer with different scroll offsets (enables split-screen, see ADR design for split scroll)

**Bad**:
- Significant implementation effort for text selection, copy/paste, and mouse interaction — ~300-500 lines of code that QTextEdit gives for free
- Must implement word-wrap logic ourselves (though monospace makes this trivial: `chars_per_row = viewport_width // char_width`)
- Must implement search-in-scrollback ourselves (highlight matches during paint)
- No built-in undo/redo, find/replace — but these aren't needed for a read-only output display

**Neutral**:
- The monospace font assumption is non-negotiable for MUD output (ASCII art, room descriptions, tables). This simplifies all column math to integer arithmetic.
- Double buffering is handled automatically by Qt's `QAbstractScrollArea` viewport.
