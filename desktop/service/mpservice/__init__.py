"""mpservice - the Multiphysics desktop service.

A headless Python process that speaks JSON-RPC 2.0 over stdin/stdout and
turns the physics core (g4study, g4catalog, g4compile, g4regions) into a
question flow of cards. See protocol/PROTOCOL.md.
"""

import sys

sys.dont_write_bytecode = True
