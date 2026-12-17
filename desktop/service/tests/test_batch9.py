"""The ninth batch: "Does it lose heat to its surroundings?" through the
study's own fields, with a real run that levels off; and which kind of
not-ready a shipped example is (an engine to switch on, or one missing).

Everything is written below the system temp folder (mpservice_tests)."""

import os
import unittest

import support
import test_runs

ROOT = os.path.join(support.TMP, "runs_batch9")


class HeatLoss(unittest.TestCase):
    def test_card_and_insulated_default(self):
        c = support.Client()
        flow = test_runs.simplest(c)
        card = next(x for x in flow["cards"] if x["id"] == "B5.heat_loss")
        self.assertEqual(card["kind"], "choice")
        self.assertEqual([o["id"] for o in card["options"]], ["insulated", "own"])
        self.assertEqual((card["default"], card["value"]["choice"], card["answered"]),
                         ({"choice": "insulated"}, "insulated", False))
        self.assertEqual(card["no_still_air"]["key"], "B5.heat_loss.no_still_air")
        ids = [x["id"] for x in flow["cards"]]
        self.assertEqual(ids.index("B5.heat_loss"), ids.index("B5.loads") + 1)
        refused = c.call("flow.answer", card="B5.heat_loss", value={"choice": "own"})["refused"]
        self.assertEqual(refused["text"]["key"], "B5.heat_loss.refusal.numbers")

    def test_it_levels_off_and_the_assumption_changes(self):
        os.makedirs(ROOT, exist_ok=True)
        c = support.Client()
        test_runs.simplest(c)
        c.call("flow.answer", card="B4.duration", value={"value": 5, "unit": "day"})
        c.call("model.resolve")
        before = [a["key"] for a in c.call("model.contract")["assumptions"][0]["assumptions"]]
        self.assertIn("assumption.insulated", before)
        flow = c.call("flow.answer", card="B5.heat_loss", value={
            "choice": "own", "surroundings": {"value": 20, "unit": "C"}, "h": {"value": 10, "unit": "W/m2/K"}})["flow"]
        card = next(x for x in flow["cards"] if x["id"] == "B5.heat_loss")
        body = card["value"]["per_body"]["Body 1"]
        self.assertEqual((body["choice"], body["surroundings_K"], body["h"]), ("own", 293.15, 10.0))
        self.assertAlmostEqual(body["area_m2"], 0.06)
        domains = c.call("study.get")["study"]["domains"]
        loss = [d for d in domains if d["capability"] == "convection"]
        self.assertEqual([(d["method"], d["where"], d["params"]["h"]) for d in loss],
                         [("correlation", ["Body 1"], 10.0)])
        chip = next(s for s in flow["sentence"] if s["card"] == "B5.heat_loss")
        self.assertEqual(chip["label"]["key"], "sentence.heat_loss.own")
        c.call("model.resolve")
        after = [a["key"] for a in c.call("model.contract")["assumptions"][0]["assumptions"]]
        self.assertNotIn("assumption.insulated", after)
        started = c.call("run.start", root=ROOT)
        state = test_runs.wait(c, started["folder"], 300)
        self.assertEqual(state["state"], "done", state.get("error"))
        values = c.call("result.series", folder=started["folder"], signals=["model.temperature@Body 1"],
                        max_points=50)["series"][0]["v"]
        steady = 293.15 + 100.0 / (10.0 * 0.06)      # q = h A (T - T_surroundings)
        self.assertAlmostEqual(values[-1], steady, places=2)
        self.assertAlmostEqual(values[len(values) // 2], values[-1], places=2, msg="levelled off")
        goal = c.call("result.open", folder=started["folder"])["goals"][0]
        self.assertNotIn("assumption.insulated", [a["key"] for a in goal["assumptions"]])
        # and back
        c.call("flow.answer", card="B5.heat_loss", value={"choice": "insulated"})
        self.assertFalse([d for d in c.call("study.get")["study"]["domains"] if d["capability"] == "convection"])


class ExampleKinds(unittest.TestCase):
    def test_switch_on_versus_missing(self):
        import test_engine_native
        if test_engine_native.measurement_run_live():
            self.skipTest("a measurement run (run_krusty_free_run) is live")
        c = support.Client()
        calculix = c.call("catalog.example_check",
                          path=os.path.join(support.CORE, "examples", "engines", "calculix_study.json"))
        self.assertEqual((calculix["state"], calculix["kind"]), ("not_exercised", "switch_on"))
        self.assertEqual(calculix["switch"], {"method": "service.set_settings", "params": {"fence": "native"}})
        self.assertEqual(calculix["kind_words"]["key"], "examples.kind.switch_on")
        godiva = c.call("catalog.example_check",
                        path=os.path.join(support.CORE, "examples", "engines", "godiva_study.json"))
        self.assertEqual(godiva["kind"], "missing")
        self.assertIsNone(godiva["switch"])
        self.assertEqual(c.call("service.settings")["settings"]["fence_mode"], "all", "the fence is back")
        ready = c.call("catalog.example_check", path=os.path.join(support.CORE, "studies", "17_pressure_vessel.json"))
        self.assertEqual(ready["kind"], "ready")


if __name__ == "__main__":
    unittest.main()
