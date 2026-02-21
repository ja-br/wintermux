"""Telnet protocol constants (RFC 854 + MUD extensions)."""

# Telnet commands
IAC = 255   # Interpret As Command
DONT = 254
DO = 253
WONT = 252
WILL = 251
SB = 250    # Subnegotiation Begin
GA = 249    # Go Ahead
EL = 248    # Erase Line
EC = 247    # Erase Character
AYT = 246   # Are You There
AO = 245    # Abort Output
IP = 244    # Interrupt Process
BRK = 243   # Break
DM = 242    # Data Mark
NOP = 241   # No Operation
SE = 240    # Subnegotiation End
EOR = 239   # End of Record

# Telnet option codes
OPT_ECHO = 1
OPT_SGA = 3        # Suppress Go Ahead
OPT_TTYPE = 24     # Terminal Type
OPT_EOR = 25       # End of Record
OPT_NAWS = 31      # Negotiate About Window Size
OPT_LINEMODE = 34
OPT_MCCP2 = 86     # MUD Client Compression Protocol v2
OPT_MSSP = 70      # MUD Server Status Protocol
OPT_MXP = 91       # MUD eXtension Protocol
OPT_GMCP = 201     # Generic MUD Communication Protocol
