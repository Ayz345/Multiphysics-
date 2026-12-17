"""The helper's own log: types, tool names, counts and timings only.

Nothing the person wrote and nothing a tool returned is ever written: an
event takes only keys from ALLOWED, each value an int, a float, a bool, or a
string from a closed set (a message type, a tool name the tools list gave, an
error code, a provider name). Anything else is dropped before it is written,
so a careless caller cannot leak words into the file.
"""

import json
import os
import re
import time

from . import fields, wire

ALLOWED = {"event", "type", "tool", "code", "provider", "steps", "calls", "refused", "accepted", "asked",
           "proposed", "redirects", "ms", "n", "ok", "stop", "limit", "fields", "turn_n"}
CLOSED = (set(wire.HOST_TO_HELPER) | set(wire.HELPER_TO_HOST) | set(wire.ERRORS) | set(fields.EDIT_TOOLS)
          | set(fields.READ_TOOLS) | set(fields.HELPER_TOOLS)
          | {"start", "turn", "step", "call", "result", "end", "cancel", "ask", "answer", "say", "ready", "error",
             "done", "limit", "send", "cancelled", "no_calls", "turn_limit", "stopped", "perfect", "careless", "replay",
             "unknown_tool", "same_guess", "asked_instead", "lock", "service", "true", "false"})
CODE = re.compile(r"(lock|loop|thought|assistant|part|parts|effects|effect|goal|study|contact|time|model|"
                  r"phenomenon|solver|internal)(\.[a-z0-9_]{1,32}){1,4}")


def _clean(value):
    if isinstance(value, bool) or isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        if value in CLOSED:
            return value
        # a refusal code: dotted ASCII words under a known head (`lock.stated.not_quoted`)
        if CODE.fullmatch(value):
            return value
        return "?"
    return None


class Log:
    def __init__(self, path=None):
        self.path = path
        self.t0 = time.monotonic()
        self.turn_n = 0
        if path:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)

    def event(self, event, **values):
        if not self.path:
            return
        entry = {"event": _clean(event) or "?", "ms": int((time.monotonic() - self.t0) * 1000)}
        for key, value in values.items():
            if key in ALLOWED:
                v = _clean(value)
                if v is not None:
                    entry[key] = v
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, separators=(",", ":")) + "\n")
