"""The wire between the helper and its host: one JSON object per line.

Every message is an object with a `type`. The host is the app's shell (later)
or the evaluation runner (now); the helper is this package. assistant/PROTOCOL.md
is the written contract; this module holds the same shapes as data so both
sides check every line the same way.
"""

import json

VERSION = "mphelper/1"

# type -> (required keys, optional keys)
HOST_TO_HELPER = {
    "turn.start": ({"turn", "text"}, {"language", "digests", "tools", "history"}),
    "tool.result": ({"id", "ok"}, {"digest", "refused", "result", "opened", "marks"}),
    "person.answer": ({"id", "answers"}, {"digests"}),
    "turn.cancel": (set(), {"turn"}),
    "bye": (set(), set()),
}
HELPER_TO_HOST = {
    "ready": ({"version", "provider"}, set()),
    "tool.call": ({"id", "tool", "input"}, set()),
    "ask": ({"id", "fields", "questions"}, set()),
    "say": ({"kind"}, {"key", "text", "rows"}),
    "turn.end": ({"turn", "summary"}, set()),
    "error": ({"code"}, {"turn", "detail"}),
}
SAY_KINDS = ("mapping", "refusal", "note")
# error codes the helper sends; `detail` is never the person's words
ERRORS = ("bad_line", "bad_message", "no_turn", "busy", "provider", "turn_limit", "cancelled", "internal")


class WireError(Exception):
    def __init__(self, code, detail=""):
        super().__init__(code)
        self.code = code
        self.detail = detail


def encode(message):
    """One message as one line (no newline inside: JSON escapes them)."""
    return json.dumps(message, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"


def decode(line, table):
    """A line into a checked message, or WireError(bad_line | bad_message)."""
    line = line.strip()
    if not line:
        raise WireError("bad_line", "empty")
    try:
        message = json.loads(line)
    except ValueError:
        raise WireError("bad_line", "not json") from None
    check(message, table)
    return message


def check(message, table):
    if not isinstance(message, dict) or not isinstance(message.get("type"), str):
        raise WireError("bad_message", "no type")
    spec = table.get(message["type"])
    if spec is None:
        raise WireError("bad_message", f"unknown type {message['type']}")
    required, optional = spec
    keys = set(message) - {"type"}
    missing = required - keys
    if missing:
        raise WireError("bad_message", f"{message['type']} lacks {sorted(missing)}")
    extra = keys - required - optional
    if extra:
        raise WireError("bad_message", f"{message['type']} has unknown {sorted(extra)}")
    t = message["type"]
    if t == "turn.start" and not isinstance(message["text"], str):
        raise WireError("bad_message", "turn.start text is not a string")
    if t == "turn.start" and "history" in message and not (
            isinstance(message["history"], list) and all(isinstance(h, dict) for h in message["history"])):
        raise WireError("bad_message", "turn.start history is not a list of objects")
    if t == "tool.result" and not isinstance(message["ok"], bool):
        raise WireError("bad_message", "tool.result ok is not a bool")
    if t == "person.answer" and not isinstance(message["answers"], list):
        raise WireError("bad_message", "person.answer answers is not a list")
    if t == "say" and message["kind"] not in SAY_KINDS:
        raise WireError("bad_message", f"say kind {message['kind']}")
    return message


class Channel:
    """Line-delimited JSON over two text streams; `table` checks what comes in."""

    def __init__(self, reader, writer, incoming):
        self.reader = reader
        self.writer = writer
        self.incoming = incoming

    def send(self, message):
        self.writer.write(encode(message))
        self.writer.flush()

    def receive(self):
        """The next message, None at the end of the stream; WireError for a bad line."""
        line = self.reader.readline()
        if line == "":
            return None
        return decode(line, self.incoming)
