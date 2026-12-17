"""The Model station's gaps: changing the model (18), couplings and reasons
of a file as it states them (19), the runs an executor makes (20), the
preview of a `have` file (21)."""

import json
import os
import unittest

import support


def _simple(client):
    client.call("geometry.add_body", shape="box", size={"x": 10, "y": 10, "z": 10})
    client.call("flow.answer", card="A3.matter:Body 1", value={"source": "library", "name": "316 stainless steel"})
    client.call("flow.answer", card="B2.quantity:new", value="temperature")
    client.call("flow.answer", card="B5.loads", value=[{"load": "heat_load", "value": 100.0}])
    return client.call("model.resolve")["flow"]


class ChangingTheModel(unittest.TestCase):
    def setUp(self):
        self.client = support.Client()
        _simple(self.client)

    def _heat(self):
        return next(d for d in self.client.call("study.get")["study"]["domains"] if d["capability"] == "heat")

    def test_methods_and_a_setting(self):
        listed = self.client.call("model.methods", domain="heat")
        ids = [m["id"] for m in listed["methods"]]
        self.assertIn("stack_1d", ids)
        current = next(m for m in listed["methods"] if m["current"])
        nodes = next(p for p in current["params"] if p["name"] == "nodes")
        self.assertEqual(nodes["from"], "library")
        flow = self.client.call("model.set_params", domain="heat", params={"nodes": 30})["flow"]
        heat = self._heat()
        self.assertEqual(heat["params"]["nodes"], 30)
        self.assertTrue(heat["pinned"])
        constants = self.client.call("model.constants")
        row = next(r for r in constants["constants"] if r["name"] == "nodes")
        self.assertEqual((row["value"], row["from"]), (30, "stated"))
        self.assertIn("C4.contract", support.cards(flow))

    def test_a_setting_refused_in_the_params_words(self):
        refused = self.client.raw("model.set_params", domain="heat", params={"geometry": "triangle"})
        text = refused["error"]["data"]["text"]
        self.assertEqual(text["from"], "g4system.Param.coerce")
        self.assertIn("is not one of", text["text"])
        self.assertNotEqual(self._heat()["params"]["geometry"], "triangle")

    def test_change_the_method(self):
        self.client.request("model.set_method", {"domain": "heat", "method": "lumped"})
        heat = self._heat()
        self.assertEqual((heat["method"], heat["pinned"]), ("lumped", True))
        self.assertIn("nodes", heat["params"], "settings are merged, never dropped")

    def test_add_a_phenomenon(self):
        fields = self.client.call("catalog.phenomena")["fields"]
        caps = {c["id"]: c for f in fields for c in f["capabilities"]}
        self.assertEqual(caps["radiative_exchange"]["applies_to"], ["Body 1"])
        self.client.call("model.add_phenomenon", capability="radiative_exchange")
        added = [d for d in self.client.call("study.get")["study"]["domains"]
                 if d["capability"] == "radiative_exchange"]
        self.assertEqual(added[0]["why"], "you asked for it")
        self.assertTrue(added[0]["pinned"])


class AFileAsItStatesIt(unittest.TestCase):
    def test_couplings_derived_on_a_copy(self):
        client = support.Client()
        client.call("study.open", path=os.path.join(support.CORE, "studies", "17_pressure_vessel.json"))
        before = json.dumps(client.call("study.get")["study"], sort_keys=True)
        summary = client.call("model.summary")
        self.assertEqual(summary["couplings_stated"], 0)
        self.assertEqual(summary["couplings"], [])
        self.assertTrue(summary["couplings_derived"]["couplings"])
        self.assertEqual(json.dumps(client.call("study.get")["study"], sort_keys=True), before,
                         "opening does not resolve; deriving on a copy changes nothing")

    def test_an_absent_reason_is_said(self):
        client = support.Client()
        client.call("study.open", path=os.path.join(support.CORE, "examples", "engines", "fuelrod_study.json"))
        domains = client.call("model.summary")["domains"]
        self.assertTrue(domains)
        for domain in domains:
            self.assertIsNone(domain["why"])
            self.assertEqual(domain["why_absent"]["key"], "model.why_absent")


class RunCounts(unittest.TestCase):
    def test_compare_runs_two_per_entry(self):
        client = support.Client()
        _simple(client)
        client.call("flow.answer", card="B1.type", value="compare")
        client.call("model.resolve")
        client.call("flow.answer", card="C2.vary", value=[
            {"target": "loads.heat_load", "kind": "range", "low": 50, "high": 150, "steps": 5}])
        counted = client.call("model.executor_runs")
        self.assertEqual((counted["core_run_count"], counted["trials"]), (5, 2))
        self.assertTrue(counted["differs_from_core"])

    def test_converge_runs_one_ladder_at_a_time(self):
        client = support.Client()
        client.call("study.open", path=os.path.join(support.CORE, "studies", "27_converge_plate.json"))
        counted = client.call("model.executor_runs")
        self.assertEqual(counted["core_run_count"], 12, "the product of 4 and 3 levels")
        self.assertEqual(counted["trials"], 7, "4 levels, then 3, from the study's own baseline")
        self.assertEqual(counted["ladders_refused"], [])


class HavePreview(unittest.TestCase):
    def test_the_cores_reader(self):
        client = support.Client()
        folder = support.fresh_dir("have_preview")
        good = os.path.join(folder, "m.csv")
        with open(good, "w", encoding="utf-8") as handle:
            handle.write("time,temperature\n0,300\n60,310\n120,320\n")
        seen = client.call("have.preview", path=good)
        self.assertTrue(seen["ok"])
        self.assertEqual((seen["t"], seen["v"]), ([0.0, 60.0, 120.0], [300.0, 310.0, 320.0]))
        empty = os.path.join(folder, "e.csv")
        open(empty, "w").close()
        refused = client.call("have.preview", path=empty)
        # keyed, the core's own sentence beside it
        self.assertEqual((refused["refusal"]["key"], refused["refusal"]["args"]["file"]), ("have.measurement_unreadable", "e.csv"))
        self.assertEqual(refused["refusal"]["core"]["text"], "Could not read measurements from e.csv.")
        other = client.call("have.preview", path=good, kind="property")
        self.assertEqual(other["refusal"]["key"], "have.no_reader")


if __name__ == "__main__":
    unittest.main()
