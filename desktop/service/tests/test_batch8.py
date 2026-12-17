"""The eighth batch (the first user's review): the contract says no before
a run that cannot run here; the zeros an answer stands on; a flat answer;
a many-run answer's points, range and chosen run; C2's order; trust
reasons; B3's two numbers; C3's lines; a repeated goal; run phases.

Everything is written below the system temp folder (mpservice_tests)."""

import os
import unittest

import support
import test_runs

ROOT = os.path.join(support.TMP, "runs_batch8")
KRUSTY = os.path.join(support.CORE, "examples", "engines", "krusty_free_run_study.json")


def run(client):
    os.makedirs(ROOT, exist_ok=True)
    started = client.call("run.start", root=ROOT)
    return started, test_runs.wait(client, started["folder"])


def no_heat(client):
    test_runs.simplest(client)
    client.call("flow.answer", card="B5.loads", value=[{"load": "ambient_pressure", "value": 101325.0}])
    client.call("model.resolve")


class RunsHere(unittest.TestCase):
    def test_krusty_is_not_ready_and_says_why(self):
        c = support.Client()
        c.call("study.open_copy", path=KRUSTY)
        can = c.call("model.contract")["can_run"]
        self.assertFalse(can["ready"])
        self.assertEqual(can["state"], "not_exercised")
        keys = {r["key"] for r in can["blocked_here"]}
        self.assertIn("C4.blocked.engine", keys)
        # meshfem works out the fuel's temperature and is blocked by the fence: its
        # own reason stands; "nothing works it out" is not said
        self.assertNotIn("C4.blocked.goal_zero", keys)
        engines = {r["args"]["engine_id"] for r in can["blocked_here"] if r["key"] == "C4.blocked.engine"}
        # KRUSTY's OpenMC use reads a stored table (`path`): a TableAdapter that
        # starts nothing, so only meshfem is kept off by the fence (bug B1, 1 Dec;
        # g4engine.adapter_class l.1753-1754)
        self.assertEqual(engines, {"meshfem"})
        checked = c.call("catalog.example_check", path=KRUSTY)
        self.assertEqual((checked["runs_here"], checked["state"]), (False, "not_exercised"))
        row = next(r for r in c.call("catalog.examples", scenes=False)["examples"] if r["path"] == checked.get("path", KRUSTY)
                   or r["file"] == "krusty_free_run_study.json")
        self.assertIs(row["runs_here"], False, "cached by file time")

    def test_simplest_is_ready(self):
        c = support.Client()
        test_runs.simplest(c)
        c.call("model.resolve")
        can = c.call("model.contract")["can_run"]
        self.assertEqual((can["state"], can["blocked_here"]), ("ready", []))

    def test_failed_run_is_said_plainly_first(self):
        c = support.Client()
        c.call("study.open_copy", path=os.path.join(support.CORE, "examples", "engines", "godiva_study.json"))
        _started, state = run(c)
        self.assertEqual(state["state"], "failed")
        self.assertEqual(state["error_plain"]["source"], "app")
        self.assertEqual(state["phase"]["id"], "failed")


class Assumptions(unittest.TestCase):
    def test_insulated_block_is_said(self):
        c = support.Client()
        test_runs.simplest(c)
        c.call("model.resolve")
        got = c.call("model.contract")["assumptions"][0]
        self.assertEqual(got["goal"], "g1")
        keys = [a["key"] for a in got["assumptions"]]
        self.assertIn("assumption.insulated", keys)
        self.assertNotIn("assumption.zero.htc", keys, "a face that is not cooled ignores htc")
        self.assertNotIn("assumption.zero.coolant_temperature", keys, "nor the coolant's temperature")
        _started, state = run(c)
        goal = c.call("result.open", folder=_started["folder"])["goals"][0]
        self.assertEqual([a["key"] for a in goal["assumptions"]], keys)
        self.assertFalse(goal["flat"])

    def test_nothing_heats_it_is_one_story(self):
        c = support.Client()
        no_heat(c)
        contract = c.call("model.contract")
        self.assertEqual([w["key"] for w in contract["warnings"]], ["C4.warning.nothing_drives"])
        heating = [m for m in contract["missing_lines"] if m["line"]["args"]["quantity_id"] == "heat_source"]
        self.assertEqual(heating[0]["line"]["key"], "C4.missing.assumed")
        keys = [a["key"] for a in contract["assumptions"][0]["assumptions"]]
        self.assertIn("assumption.zero.heat_source", keys)
        started, _state = run(c)
        opened = c.call("result.open", folder=started["folder"])
        goal = opened["goals"][0]
        self.assertTrue(goal["flat"])
        self.assertEqual(goal["flat_words"]["key"], "result.flat.shown")
        self.assertEqual([w["key"] for w in opened["warnings"]], ["C4.warning.nothing_drives"])


class ManyRuns(unittest.TestCase):
    def test_map_points_range_and_scene_run(self):
        c = support.Client()
        test_runs.simplest(c)
        c.call("flow.answer", card="B1.type", value="map")
        c.call("model.resolve")
        card = next(x for x in c.call("flow.get")["cards"] if x["id"] == "C2.vary")
        self.assertIsNone(card["refusal"], "not before the person has answered C2")
        self.assertIsNotNone(card["still_needed"])
        targets = card["options"]["targets"]
        firsts = [t for t in targets if not t["internal"]]
        self.assertEqual(targets[:len(firsts)], firsts, "what the person set comes first")
        self.assertEqual(targets[0]["target"].split(".")[0], "loads")
        c.call("flow.answer", card="C2.vary",
               value=[{"target": "loads.heat_load", "kind": "list", "values": [50.0, 150.0]}])
        started, state = run(c)
        self.assertEqual(state["headline_rule"], "highest")
        self.assertEqual(state["saved_label"], "heat_load=150")
        self.assertEqual(len(state["saved_runs"]), 2)
        figure = c.call("result.open", folder=started["folder"])["study_result"]["figure"]
        varied = figure["points"][0]["varied"][0]
        self.assertEqual((varied["id"], varied["unit"], varied["value"]), ("heat_load", "W", 50.0))
        self.assertEqual(figure["range"]["high"]["set"], [{"id": "heat_load", "value": 150.0, "unit": "W"}])
        self.assertEqual(figure["range"]["words"]["key"], "result.range.other")
        shown = c.call("result.scene", folder=started["folder"], quantity="temperature")
        self.assertTrue(shown["run"]["headline"])
        self.assertEqual(shown["run"]["label"], "heat_load=150")
        first = c.call("result.scene", folder=started["folder"], quantity="temperature", run=0)
        self.assertEqual(first["run"]["label"], "heat_load=50")
        self.assertLess(first["scene"]["bodies"][0]["tint"]["value"], shown["scene"]["bodies"][0]["tint"]["value"])
        refused = c.raw("result.scene", folder=started["folder"], quantity="temperature", run=9)
        self.assertEqual(refused["error"]["data"]["code"], "no_such_run")


class TrustLimitsLines(unittest.TestCase):
    def test_trust_reason_and_depth(self):
        c = support.Client()
        test_runs.simplest(c)
        started, _state = run(c)
        trust = c.call("result.trust", folder=started["folder"])
        balance = next(i for i in trust["items"] if i["id"] == "balances")
        self.assertEqual(balance["state"], "look", "the core's verdict is kept")
        self.assertEqual(balance["reason"], "not_reported")
        self.assertEqual(trust["state_measured"], "fine")
        steps = next(i for i in trust["items"] if i["id"] == "steps")
        self.assertIn("value.wall_time_s", steps["expert_fields"])
        self.assertEqual(next(i for i in trust["items"] if i["id"] == "coupling")["depth"], "expert")
        phase_by = c.call("result.provenance", folder=started["folder"])["phase_by"]["Body 1"]
        self.assertEqual(phase_by["id"], "label")

    def test_b3_names_the_two_numbers(self):
        c = support.Client()
        flow = test_runs.simplest(c)
        cand = next(x for x in flow["cards"] if x["id"] == "B3.limit:g1")["candidates"]
        material = cand["material"][0]
        catalogue = cand["catalogue"][0]
        self.assertEqual(material["name"]["key"], "B3.name.material")
        self.assertEqual(material["name"]["args"]["property_id"], "melting_point")
        self.assertEqual(catalogue["name"]["key"], "B3.name.catalogue")
        self.assertTrue(catalogue["placeholder"])
        self.assertNotEqual(material["value"], catalogue["value"])

    def test_repeated_goal_refused_and_c3_lines(self):
        c = support.Client()
        test_runs.simplest(c)
        c.call("flow.answer", card="B2.more", value="add")
        refused = c.call("flow.answer", card="B2.quantity:new", value="temperature")["refused"]
        self.assertEqual(refused["code"], "duplicate_goal")
        self.assertEqual(refused["text"]["args"]["goal"], "g1")
        c.call("model.resolve")
        c2 = support.Client()
        c2.call("study.open_copy", path=os.path.join(support.CORE, "studies", "17_pressure_vessel.json"))
        summary = c2.call("model.summary")
        couplings = summary["couplings"] or summary["couplings_derived"]["couplings"]
        self.assertTrue(couplings)
        for entry in couplings:
            line = entry["line"]
            self.assertEqual(line["key"], "C3.takes.material" if entry["cadence"] == "material" else "C3.takes")
            self.assertIn("quantity_id", line["args"])
            self.assertIn("cadence_id", line["args"])


if __name__ == "__main__":
    unittest.main()
