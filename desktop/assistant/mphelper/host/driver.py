"""HOST side: start the helper as a subprocess and drive one turn over the wire.

    helper = HelperProcess(["--provider", "perfect", "--set", path], log=...)
    record = helper.turn(turn_id, text, language, tools, digests, execute, answer)
    helper.close()

`execute(tool, input) -> tool.result fields`, `answer(id, questions) ->
person.answer fields`: the host's own (the runner's service and scripted
person; the app's cards and panel later).
"""

import os
import queue
import subprocess
import sys
import threading

from .. import wire

HELPER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "helper_main.py")


class HelperError(Exception):
    pass


class HelperProcess:
    def __init__(self, args, timeout=120):
        self.proc = subprocess.Popen([sys.executable, "-I", "-B", HELPER] + list(args),
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.lines = queue.Queue()
        self.timeout = timeout
        threading.Thread(target=self._pump, daemon=True).start()
        # the helper's stderr is read but never kept as text (a traceback can hold the person's words):
        # only how many lines came and the exception type names they end with
        self.stderr_lines = 0
        self.stderr_types = []
        threading.Thread(target=self._pump_err, daemon=True).start()
        self.forget()
        ready = self.receive()
        if ready.get("type") != "ready":
            raise HelperError(f"helper did not start: {ready.get('type')} {ready.get('code') or ''}".strip())
        self.provider = ready["provider"]

    def forget(self):
        """A new study (study.new / study.open): the conversation held in memory goes."""
        self.person = []        # everything the person wrote: each turn's text, every answer given in words
        self.history = []       # [{text, rows}] of the earlier turns, for turn.start

    def said(self):
        """The person's words of this conversation, for the guarded entry's quote checks (memory only)."""
        return "\n".join(self.person)

    def _pump(self):
        for line in self.proc.stdout:
            self.lines.put(line.decode("utf-8"))
        self.lines.put(None)

    def _pump_err(self):
        for line in self.proc.stderr:
            self.stderr_lines += 1
            text = line.decode("utf-8", "replace").strip()
            head = text.split(":", 1)[0]
            if head.isidentifier() and head.endswith(("Error", "Exception", "Exit", "Interrupt")):
                self.stderr_types.append(head)

    def send(self, message):
        self.proc.stdin.write(wire.encode(message).encode("utf-8"))
        self.proc.stdin.flush()

    def send_line(self, line):
        """A raw line (the tests' malformed ones)."""
        self.proc.stdin.write(line.encode("utf-8"))
        self.proc.stdin.flush()

    def receive(self):
        try:
            line = self.lines.get(timeout=self.timeout)
        except queue.Empty:
            raise HelperError("helper silent past the timeout") from None
        if line is None:
            raise HelperError(f"helper ended ({self.stderr_lines} stderr lines; "
                              f"{', '.join(self.stderr_types[-3:]) or 'no exception type'})")
        return wire.decode(line, wire.HELPER_TO_HOST)

    def turn(self, turn_id, text, language, tools, digests, execute, answer, cancel_after=None):
        """One turn; returns {summary, says, calls, asks, errors}. `cancel_after`: send turn.cancel
        instead of answering the n-th tool call (the tests' cancel mid-turn). The person's text and every
        answer they give in words are added to `self.person` (memory only); the earlier turns go as `history`."""
        self.person.append(text)
        start = {"type": "turn.start", "turn": turn_id, "text": text, "language": language,
                 "tools": tools, "digests": digests}
        if self.history:
            start["history"] = list(self.history)
        self.send(start)
        record = {"says": [], "calls": [], "asks": [], "errors": [], "summary": None}
        while True:
            m = self.receive()
            t = m["type"]
            if t == "tool.call":
                if cancel_after is not None and len(record["calls"]) >= cancel_after:
                    self.send({"type": "turn.cancel", "turn": turn_id})
                    record["calls"].append({"tool": m["tool"], "input": m["input"], "result": None})
                    continue
                result = execute(m["tool"], m["input"])
                record["calls"].append({"tool": m["tool"], "input": m["input"], "result": result})
                msg = {"type": "tool.result", "id": m["id"], "ok": bool(result.get("ok"))}
                for k in ("digest", "refused", "result", "opened", "marks"):
                    if result.get(k) is not None:
                        msg[k] = result[k]
                self.send(msg)
            elif t == "ask":
                got = answer(m["id"], m["questions"])
                for a in got.get("answers") or []:
                    if isinstance(a, dict) and a.get("status") == "given" and isinstance(a.get("value"), str):
                        self.person.append(a["value"])
                record["asks"].append({"questions": m["questions"], "answers": got.get("answers"),
                                       "service": got.get("service")})
                self.send({"type": "person.answer", "id": m["id"], "answers": got.get("answers") or [],
                           "digests": got.get("digests") or {}})
            elif t == "say":
                record["says"].append(m)
            elif t == "error":
                record["errors"].append(m)
            elif t == "turn.end":
                record["summary"] = m["summary"]
                rows = [r for s in record["says"] if s.get("kind") == "mapping" for r in s.get("rows") or []]
                self.history.append({"text": text, "rows": rows})
                return record

    def close(self):
        try:
            self.send({"type": "bye"})
            self.proc.stdin.close()
            self.proc.wait(timeout=20)
        except Exception:
            self.proc.kill()
            self.proc.wait(timeout=20)
        for stream in (self.proc.stdout, self.proc.stderr):
            try:
                stream.close()
            except Exception:
                pass
