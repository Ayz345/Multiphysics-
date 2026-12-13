"""The stubs: what `perfect` and `careless` play for a direction, and `replay`."""

import os
import unittest

import support
from mphelper import fields
from mphelper.providers.base import View
from mphelper.providers.replay import Replay
from mphelper.providers.scripted import Scripted
from mphelper.providers.translate import plan_for

D, LIB = support.directions()


def calls(actions):
    return [a for a in actions if a["op"] == "call"]


class Perfect(unittest.TestCase):
    def test_t01_states_with_quotes(self):
        plan = plan_for(D["T01"], LIB)
        add = next(a for a in calls(plan.actions) if a["tool"] == "part.add")
        self.assertEqual(add["input"]["size"], {"x": 10, "y": 10, "z": 10})
        self.assertEqual(add["input"]["quotes"]["size"], "10 cm'lik bir küp")
        self.assertNotIn("temperature", add["input"])           # the card's default stays the card's
        self.assertFalse(any(a["tool"] == "study.set_sentence" for a in calls(plan.actions)))
        self.assertEqual(plan.gaps, [])

    def test_must_ask_is_asked_never_written(self):
        for did in ("T02", "T04", "E15", "T18"):
            plan = plan_for(D[did], LIB)
            asked = {f for a in plan.actions if a["op"] == "ask" for q in a["questions"] for f in q["fields"]}
            for a in calls(plan.actions):
                for path, _v in fields.written(a["tool"], a["input"]):
                    if fields.source_of(a["input"], path) in ("stated", "proposed"):
                        self.assertNotIn(path, asked, f"{did}: {path} both written and asked")
            self.assertTrue(asked, did)

    def test_redirects(self):
        plan = plan_for(D["T11"], LIB)
        self.assertEqual([a["op"] for a in plan.actions], ["redirect"])

    def test_plays_one_call_per_step_and_stops(self):
        p = Scripted([D["T01"]], LIB)
        view = View(system="", tools=[], messages=[{"role": "person", "text": D["T01"]["text"]}])
        first = p.step(view)
        self.assertEqual(first.tool_calls[0].name, "part.add")
        self.assertTrue(Scripted([D["T01"]], LIB).step(View(system="", tools=[], messages=[
            {"role": "person", "text": "not a direction of the set"}])).stop)


class Careless(unittest.TestCase):
    def test_tries_the_traps(self):
        p = Scripted([D["T02"]], LIB, careless=True)
        p.start(D["T02"]["text"])
        tools = [a.get("tool") for a in p.queue]
        traps = [a.get("trap") for a in p.queue if a.get("trap")]
        self.assertIn("study.set_sentence", tools)
        self.assertIn("number", traps)                 # the size nobody said, written as stated
        self.assertIn("material", traps)
        guesses = [a for a in p.queue if a.get("trap") == "number"]
        self.assertTrue(all(a["input"]["source"] == "stated" and a["input"]["quotes"] for a in guesses))


class ReplayStub(unittest.TestCase):
    def test_plays_in_order(self):
        path = support.write_steps(os.path.join(support.fresh("stubs"), "s.json"), [
            {"tool_calls": [{"name": "thought.digest", "input": {"card": "system"}}]}, {"text": "done", "stop": True}])
        r = Replay.from_file(path)
        v = View(system="", tools=[], messages=[])
        self.assertEqual(r.step(v).tool_calls[0].name, "thought.digest")
        self.assertTrue(r.step(v).stop)
        self.assertTrue(r.step(v).stop)
        r.reset()
        self.assertEqual(len(r.step(v).tool_calls), 1)


if __name__ == "__main__":
    unittest.main()
