"""Small corrections: what the study types read of `have`, the
contract's cost parts, and C2 for compare and optimise as the core runs them."""

import unittest

import support


class Corrections(unittest.TestCase):
    def setUp(self):
        self.client = support.Client()
        self.client.call("geometry.add_body", shape="box", size={"x": 10, "y": 10, "z": 10})
        self.client.call("flow.answer", card="A3.matter:Body 1", value={"source": "library", "name": "Copper"})
        self.client.call("flow.answer", card="B2.quantity:new", value="temperature")
        self.client.call("flow.answer", card="B5.loads", value=[{"load": "heat_load", "value": 10.0}])

    def test_have_kinds_say_what_is_read(self):
        kinds = {k["id"]: k for k in self.client.call("catalog.have_kinds")["kinds"]}
        self.assertEqual({k for k, v in kinds.items() if v["read_by_model"]}, {"measurement", "baseline"})
        self.assertEqual(kinds["measurement"]["read_by_study_types"], ["calibrate"])
        self.assertEqual(kinds["baseline"]["read_by_study_types"], ["regression"])
        for kind in ("property", "history", "benchmark"):
            self.assertEqual(kinds[kind]["status"]["key"], "have.not_read")

    def test_contract_cost_parts(self):
        self.client.call("flow.answer", card="B1.type", value="map")
        self.client.call("model.resolve")
        flow = self.client.call("flow.answer", card="C2.vary", value=[
            {"target": "loads.heat_load", "kind": "list", "values": [1.0, 2.0, 3.0]}])["flow"]
        cost = support.cards(flow)["C4.contract"]["value"]["cost"]
        self.assertEqual(cost["runs"], 3)
        self.assertEqual(cost["runs_kind"], "many")
        self.assertTrue(cost["pieces"])
        for piece in cost["pieces"]:
            self.assertIn(piece["cost"], ("free", "seconds", "minutes", "hours"))
        self.assertEqual(cost["time_and_disk"]["key"], "C4.cost.estimate")

    def test_compare_in_a_and_b(self):
        self.client.call("flow.answer", card="B1.type", value="compare")
        self.client.call("model.resolve")
        flow = self.client.call("flow.answer", card="C2.vary", value=[
            {"target": "loads.heat_load", "kind": "range", "low": 5.0, "high": 20.0, "steps": 2}])["flow"]
        card = support.cards(flow)["C2.vary"]
        self.assertEqual(card["prompt"]["key"], "C2.prompt.compare")
        self.assertEqual(card["ab"]["pairs"], [{"target": "loads.heat_load", "A": 5.0, "B": 20.0}])

    def test_optimise_states_its_objective(self):
        self.client.call("flow.answer", card="B1.type", value="optimise")
        flow = self.client.call("model.resolve")["flow"]
        card = support.cards(flow)["C2.vary"]
        self.assertEqual(card["objective"]["goal"], "g1")
        self.assertEqual((card["objective"]["sense"], card["objective"]["of"]), ("minimise", "max"))
        self.assertEqual(card["prompt"]["key"], "C2.prompt.optimise")


if __name__ == "__main__":
    unittest.main()
