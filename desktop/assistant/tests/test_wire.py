"""The wire: line shapes, malformed lines, cancel mid-turn (helper as a subprocess, replay provider)."""

import os
import unittest

import support  # noqa: F401
from mphelper import wire
from mphelper.host.driver import HelperProcess


class Shapes(unittest.TestCase):
    def test_round_trip(self):
        m = {"type": "tool.call", "id": "c1", "tool": "part.add", "input": {"name": "Kutu\n1"}}
        line = wire.encode(m)
        self.assertEqual(line.count("\n"), 1)
        self.assertEqual(wire.decode(line, wire.HELPER_TO_HOST), m)

    def test_malformed(self):
        for line, code in (("", "bad_line"), ("{not json", "bad_line"), ("[1, 2]", "bad_message"),
                           ('{"type": "nope"}', "bad_message"), ('{"type": "turn.start", "turn": "t"}', "bad_message"),
                           ('{"type": "tool.result", "id": "c1", "ok": "yes"}', "bad_message"),
                           ('{"type": "turn.cancel", "extra": 1}', "bad_message")):
            with self.assertRaises(wire.WireError) as caught:
                wire.decode(line, wire.HOST_TO_HELPER)
            self.assertEqual(caught.exception.code, code, line)


class Process(unittest.TestCase):
    def setUp(self):
        self.dir = support.fresh("wire")

    def helper(self, steps, *extra):
        path = support.write_steps(os.path.join(self.dir, "steps.json"), steps)
        return HelperProcess(["--provider", "replay", "--replay", path] + list(extra), timeout=30)

    def test_bad_lines_are_answered_and_skipped(self):
        h = self.helper([])
        try:
            h.send_line("this is not json\n")
            self.assertEqual(h.receive(), {"type": "error", "code": "bad_line", "detail": "not json"})
            h.send_line('{"type": "tool.result", "id": "x", "ok": true}\n')       # outside a turn
            self.assertEqual(h.receive()["code"], "no_turn")
            rec = h.turn("t1", "words", "en", support.TOOLS, {}, lambda t, i: {"ok": True}, lambda i, q: {})
            self.assertEqual(rec["summary"]["stop"], "no_calls")
        finally:
            h.close()

    def test_cancel_mid_turn(self):
        steps = [{"tool_calls": [{"name": "part.add", "input": {"shape": "box", "name": f"P{i}"}}]} for i in range(5)]
        h = self.helper(steps)
        try:
            rec = h.turn("t1", "words", "en", support.TOOLS, {}, lambda t, i: {"ok": True}, lambda i, q: {},
                         cancel_after=2)
            self.assertEqual(rec["summary"]["stop"], "cancelled")
            self.assertEqual(len(rec["calls"]), 3)        # two answered, the third cancelled unanswered
            # the helper still serves the next turn
            rec = h.turn("t2", "words", "en", support.TOOLS, {}, lambda t, i: {"ok": True}, lambda i, q: {})
            self.assertIn(rec["summary"]["stop"], ("stopped", "no_calls"))
        finally:
            h.close()


if __name__ == "__main__":
    unittest.main()
