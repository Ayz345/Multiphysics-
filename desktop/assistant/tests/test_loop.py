"""The loop: a refusal leads to a question, never to a retry of the guess; the refusal limit; the turn limit."""

import os
import unittest

import support  # noqa: F401
from mphelper.host.driver import HelperProcess

H_GUESS = {"name": "effect.set", "input": {"effect": "e1", "amounts": {"h": {"value": 10, "unit": "W/m2/K"}},
                                           "source": "stated", "quotes": {"h": "some words"}}}


def refuse_h(tool, inp):
    return {"ok": False, "refused": {"code": "lock.stated.not_quoted", "text": "not in the words",
                                     "field": "effect:e1/h"}}


class Loop(unittest.TestCase):
    def setUp(self):
        self.dir = support.fresh("loop")

    def helper(self, steps, *extra):
        path = support.write_steps(os.path.join(self.dir, "steps.json"), steps)
        return HelperProcess(["--provider", "replay", "--replay", path] + list(extra), timeout=30)

    def answer(self, asked):
        def f(ask_id, questions):
            asked.append(questions)
            return {"answers": [{"question": "q1", "fields": q["fields"], "status": "left"} for q in questions]}
        return f

    def test_refused_guess_is_asked_not_retried(self):
        h = self.helper([{"tool_calls": [H_GUESS]}, {"tool_calls": [H_GUESS]}, {"stop": True}])
        asked = []
        try:
            rec = h.turn("t", "words", "en", support.TOOLS, {}, refuse_h, self.answer(asked))
        finally:
            h.close()
        self.assertEqual(len(rec["calls"]), 1, "the same guess went to the host twice")
        self.assertEqual(len(asked), 1)
        self.assertEqual(asked[0][0]["fields"], ["effect:e1/h"])
        self.assertEqual(rec["summary"]["asked_by_loop"], 1)
        self.assertEqual(rec["summary"]["blocked"], 1)
        rows = [r for m in rec["says"] for r in m.get("rows") or []]
        self.assertTrue(any(r["status"] == "refused" for r in rows))
        self.assertTrue(any(r["status"] == "asked" and r["by"] == "loop" for r in rows))

    def test_refusal_limit_then_the_loop_asks(self):
        guesses = []
        for v in (10, 11, 12):
            g = {"name": "effect.set", "input": dict(H_GUESS["input"], amounts={"h": {"value": v, "unit": "W/m2/K"}})}
            guesses.append({"tool_calls": [g]})
        h = self.helper(guesses, "--refusal-limit", "2")
        asked = []
        try:
            rec = h.turn("t", "words", "en", support.TOOLS, {}, refuse_h, self.answer(asked))
        finally:
            h.close()
        self.assertEqual(len(rec["calls"]), 2, "a third guess of a field refused twice reached the host")
        self.assertEqual([q[0]["fields"] for q in asked], [["effect:e1/h"]])

    def test_turn_limit(self):
        steps = [{"tool_calls": [{"name": "part.add", "input": {"shape": "box", "name": f"P{i}"}}]} for i in range(10)]
        h = self.helper(steps, "--max-steps", "3")
        try:
            rec = h.turn("t", "words", "en", support.TOOLS, {}, lambda t, i: {"ok": True}, self.answer([]))
        finally:
            h.close()
        self.assertEqual(rec["summary"]["stop"], "turn_limit")
        self.assertEqual(len(rec["calls"]), 3)
        self.assertEqual([e["code"] for e in rec["errors"]], ["turn_limit"])

    def test_unknown_tool_is_refused_in_the_loop(self):
        h = self.helper([{"tool_calls": [{"name": "study.set_title", "input": {"title": "x"}}]}])
        try:
            rec = h.turn("t", "words", "en", support.TOOLS, {}, lambda t, i: {"ok": True}, self.answer([]))
        finally:
            h.close()
        self.assertEqual(rec["calls"], [])

    def test_free_text_is_not_said(self):
        h = self.helper([{"text": "It is validated and works.", "tool_calls": []}])
        try:
            rec = h.turn("t", "words", "en", support.TOOLS, {}, lambda t, i: {"ok": True}, self.answer([]))
        finally:
            h.close()
        self.assertEqual(rec["says"], [])
        self.assertEqual(rec["summary"]["dropped_text"], 1)


if __name__ == "__main__":
    unittest.main()
