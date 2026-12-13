"""The tenth batch: what C4 shows of the core's shortfalls (the heat-loss
method's unfed flow, an engine that runs here), a flat answer in the shown
unit, two goals on one quantity told apart, the fence's words, and the
person's Documents folder.

Everything is written below the system temp folder (mpservice_tests)."""

import os
import unittest

import support
import test_runs

ROOT = os.path.join(support.TMP, "runs_batch10")
LOSS = {"choice": "own", "surroundings": {"value": 20, "unit": "C"}, "h": {"value": 10, "unit": "W/m2/K"}}


class Contract(unittest.TestCase):
    def test_heat_loss_input_is_not_a_shortfall(self):
        c = support.Client()
        test_runs.simplest(c)
        c.call("flow.answer", card="B5.heat_loss", value=LOSS)
        c.call("model.resolve")
        got = c.call("model.contract")
        shown = [m["text"]["text"] for m in got["will_not_tell"]["missing"]]
        self.assertFalse([t for t in shown if "below the rigor" in t], shown)
        kept = [m for m in got["will_not_tell"]["missing_all"] if not m["card"]]
        self.assertTrue(kept)
        self.assertTrue(all(m["detail_reason"]["key"] == "C4.detail.loss_input" for m in kept))
        self.assertFalse([m for m in got["missing_lines"] if m["card"] and
                          m["line"]["args"].get("quantity_id") == "mass_flow"])
        keys = [a["key"] for a in got["assumptions"][0]["assumptions"]]
        self.assertIn("assumption.loss_by_volume", keys)
        self.assertNotIn("assumption.insulated", keys)

    def test_engine_line_follows_the_fence_in_force(self):
        import test_engine_native
        if test_engine_native.measurement_run_live():
            self.skipTest("a measurement run (run_krusty_free_run) is live")
        c = support.Client()
        c.call("study.open_copy", path=os.path.join(support.CORE, "examples", "engines", "calculix_study.json"))
        before = c.call("model.contract")
        self.assertFalse(before["can_run"]["ready"])
        try:
            c.call("service.set_settings", fence="native")
            after = c.call("model.contract")
        finally:
            c.call("service.set_settings", fence="all")
        self.assertTrue(after["can_run"]["ready"], after["can_run"])
        shown = [m["text"]["text"] for m in after["will_not_tell"]["missing"]]
        self.assertFalse([t for t in shown if t.endswith("is not wired in yet")], shown)
        self.assertTrue([m for m in after["will_not_tell"]["missing_all"]
                         if m["detail_reason"] and m["detail_reason"]["key"] == "C4.detail.engine_runs_here"])
        again = c.call("model.contract")
        self.assertFalse(again["can_run"]["ready"], "worked out again when the fence is back")


class Lines(unittest.TestCase):
    def test_flat_in_the_shown_unit(self):
        os.makedirs(ROOT, exist_ok=True)
        c = support.Client()
        test_runs.simplest(c)
        c.call("flow.answer", card="B5.loads", value=[{"load": "ambient_pressure", "value": 101325.0}])
        c.call("flow.answer", card="B3.limit:g1", value={"choice": "yours", "sense": "not_above",
                                                         "value": 100, "unit": "°C"})
        c.call("model.resolve")
        started = c.call("run.start", root=ROOT)
        test_runs.wait(c, started["folder"])
        words = c.call("result.open", folder=started["folder"])["goals"][0]["flat_words"]
        self.assertEqual(words["key"], "result.flat.shown")
        self.assertAlmostEqual(words["args"]["value"], 293.15, places=9)
        self.assertEqual(words["args"]["unit"], "K")
        self.assertEqual(words["args"]["shown_unit"], "°C")
        self.assertAlmostEqual(words["args"]["shown_number"], 20.0, places=6)

    def test_two_goals_on_one_quantity(self):
        c = support.Client()
        test_runs.simplest(c)
        c.call("flow.answer", card="B2.reduce:g1", value="max")
        c.call("flow.answer", card="B2.more", value="add")
        c.call("flow.answer", card="B2.quantity:new", value="temperature")
        flow = c.call("flow.answer", card="B2.reduce:g2", value="volume_mean")["flow"]
        chips = {s["card"]: s["label"] for s in flow["sentence"] if s["card"].startswith("B2.quantity:")}
        self.assertEqual(chips["B2.quantity:g1"]["key"], "sentence.goal.reduce")
        self.assertEqual((chips["B2.quantity:g1"]["args"]["reduce_id"], chips["B2.quantity:g2"]["args"]["reduce_id"]),
                         ("max", "volume_mean"))
        self.assertNotEqual(chips["B2.quantity:g1"]["text"], chips["B2.quantity:g2"]["text"])
        c.call("model.resolve")
        lines = [g["line"]["text"] for g in c.call("model.contract")["will_answer"]["goals"]]
        self.assertEqual(len(set(lines)), 2)


class Settings(unittest.TestCase):
    def test_fence_words_and_documents(self):
        c = support.Client()
        fence = c.call("machine.engines")["fence"]
        self.assertEqual((fence["policy"], fence["mode"], fence["words"]["key"]), ("all", "all", "machine.fence.all"))
        got = c.call("service.settings")
        self.assertEqual(got["settings"]["fence_mode"], fence["mode"])
        documents = got["documents"]
        self.assertIn("syncs", documents)
        if documents["path"]:
            self.assertTrue(os.path.isdir(documents["path"]))
        note = got["runs_root_note"]
        self.assertIn(note["key"], ("settings.runs_root_note", "settings.runs_root_note.syncs"))
        self.assertEqual(note["runs_root"], got["settings"]["runs_root"])
        self.assertTrue(got["runs_root_proposal"]["applied"], "the local default is applied (batch 11)")
        self.assertFalse(got["runs_root_proposal"]["syncs"])


if __name__ == "__main__":
    unittest.main()
