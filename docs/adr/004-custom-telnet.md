# ADR-004: Custom Telnet Protocol Implementation

**Status**: Accepted

## Context

MUD connections use the telnet protocol with several MUD-specific extensions:

- **MCCP v2/v3** (option 86/70): zlib compression of server output
- **GMCP** (option 201): structured JSON data exchange
- **NAWS** (option 31): window size negotiation
- **TTYPE** (option 24): terminal type reporting
- **MSSP** (option 70): server status metadata
- **MXP** (option 91): MUD eXtension Protocol markup

Existing Python telnet libraries:

- **telnetlib3** (v2.6.0): Comprehensive RFC implementation, async. But designed as a full client/server framework with its own connection management. Integrating it means adapting to its API rather than ours. It handles many RFCs we don't need (linemode, remote flow control, etc.) and doesn't natively handle MCCP/GMCP/MXP.
- **mudtelnet / aiomudtelnet**: MUD-focused, handles MCCP/GMCP/MSSP. But lightly maintained (sparse commits), focused on server-side use, and explicitly excludes MXP. Coupling to an under-maintained dependency is risky for a long-lived project.
- **Python stdlib telnetlib**: Deprecated since Python 3.11, removed in 3.13. Not an option.

The telnet state machine itself is well-documented (RFC 854) and straightforward: approximately 6 states, ~300 lines of code.

## Decision

Build a **custom telnet protocol state machine** from scratch. Each MUD-specific option (MCCP, GMCP, NAWS, TTYPE, MSSP, MXP) is implemented as a pluggable handler that registers for its option code.

## Consequences

**Good**:
- Zero dependency risk: no external library to go unmaintained or introduce breaking changes
- Full control over edge cases (MCCP mid-stream deactivation, malformed subnegotiations, etc.)
- Tight integration with our processing pipeline — telnet events feed directly into our AnsiParser
- MCCP decompression integrates cleanly: TelnetProtocol negotiates the option, then its MCCP handler inserts a zlib decompressor on the byte stream so all subsequent bytes are decompressed before re-entering the telnet state machine
- Easy to add new option handlers without modifying the core state machine
- The ~300 lines of telnet code are straightforward to test and debug

**Bad**:
- Must implement and test the state machine ourselves rather than reusing proven code
- Must handle telnet edge cases that a mature library has already solved (though the protocol is simple enough that edge cases are few)
- Must implement each option handler (NAWS, TTYPE, MCCP, GMCP, MSSP, MXP) ourselves

**Neutral**:
- Telnet is a stable, well-documented protocol that hasn't changed in decades. There's no risk of the spec evolving underneath us.
- The test surface is well-defined: feed known byte sequences, assert known event outputs.
