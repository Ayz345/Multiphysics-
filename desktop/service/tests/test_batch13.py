"""The thirteenth batch: where a study stopped, kept in its interview state
and read by study.peek; which end of its axis a profile starts at.

Everything is written below the system temp folder (mpservice_tests)."""

import os
import unittest

import support
import test_runs


class Reached(unittest.TestCase):
    def test_peek_reads_where_the_person_stood(self):
        c = support.Client()
        test_runs.simplest(c)
        c.call("model.resolve")
        got = c.call("flow.stand", card="C4.contract")["reached"]
        self.assertEqual((got["station"], got["card"]), ("model", "C4.contract"))
        folder = support.fresh_dir("batch13")
        path = os.path.join(folder, "stopped.study.json")
        c.call("study.save", path=path)
        self.assertEqual(c.call("study.get")["interview_state"]["reached"]["card"], "C4.contract")
        peeked = c.call("study.peek", paths=[path])["studies"][0]
        self.assertEqual((peeked["station"], peeked["card"], peeked["station_from"]),
                         ("model", "C4.contract", "reached"))
        # an answer records it too
        c.call("flow.answer", card="B7.rigor", value="design")
        self.assertEqual(c.call("study.get")["interview_state"]["reached"]["card"], "B7.rigor")
        # a file without it keeps today's answer, said so
        shipped = c.call("study.peek", paths=[os.path.join(support.CORE, "studies", "17_pressure_vessel.json")])
        self.assertEqual(shipped["studies"][0]["station_from"], "cards")
        refused = c.raw("flow.stand", card="Z9.nothing")
        self.assertEqual(refused["error"]["data"]["code"], "no_such_card")


class FromEnd(unittest.TestCase):
    def test_slab_end_not_fixed_radius_from_low(self):
        os.makedirs(os.path.join(support.TMP, "runs_batch13"), exist_ok=True)
        c = support.Client()
        test_runs.simplest(c)
        started = c.call("run.start", root=os.path.join(support.TMP, "runs_batch13"))
        test_runs.wait(c, started["folder"])
        profile = c.call("result.scene", folder=started["folder"], quantity="temperature")[
            "scene"]["bodies"][0]["tint"]["profile"]
        self.assertIsNone(profile["from_end"], "the model does not know which way round a box sits")
        support.Client()
        from types import SimpleNamespace
        from mpservice import results
        field = SimpleNamespace(edges=[0.0, 0.5, 1.0], values=[2.0, 1.0], kind="local", axis="r",
                                widths=lambda: [0.5, 0.5])
        saved = SimpleNamespace(field_names=lambda: ["m.temperature.profile@Rod"],
                                fields={"m.temperature.profile@Rod": [(0.0, field)]},
                                field_at=lambda name, t: field)
        got = results._profile_tint(saved, None, "temperature", "Rod", 0.0)
        self.assertEqual((got["along"], got["from"], got["from_end"]), ("radial_cyl", "centre", "low"))


if __name__ == "__main__":
    unittest.main()
