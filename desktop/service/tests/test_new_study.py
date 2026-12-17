"""The simplest new study - one part, "how hot does it
get?" - answered card by card through the protocol, to the contract; and the
file it saves opens with the core's own Study.load."""

import os
import unittest

import support
from mpservice import core


class SimplestStudy(unittest.TestCase):
    def test_card_by_card(self):
        client = support.Client()
        flow = client.call("study.new")["flow"]
        cards = support.cards(flow)
        # a new study: the system station asks for parts before anything else
        self.assertEqual(flow["current"], "A2.parts")
        self.assertNotIn("A3.matter", " ".join(cards))
        self.assertNotIn("C0.resolve", cards)

        # seven real answers ...
        client.call("flow.answer", card="A1.sentence", value="How hot does it get?")
        client.call("geometry.add_body", shape="box", size={"x": 10, "y": 10, "z": 10}, unit="cm")
        flow = client.call("flow.answer", card="A3.matter:Body 1",
                           value={"source": "library", "name": "316 stainless steel"})["flow"]
        cards = support.cards(flow)
        self.assertTrue(cards["A3.matter:Body 1"]["answered"])
        flow = client.call("flow.answer", card="B2.quantity:new", value="temperature")["flow"]
        cards = support.cards(flow)
        self.assertIn("B2.quantity:g1", cards)
        self.assertEqual(cards["B2.where:g1"]["value"], ["Body 1"], "one part: it is the where")
        self.assertEqual(cards["A1.sentence"]["value"], "How hot does it get?")
        client.call("flow.answer", card="B4.duration", value={"value": 2, "unit": "h"})
        loads = support.cards(flow)["B5.loads"]
        offered = {o["id"] for o in loads["options"]}
        self.assertIn("heat_load", offered)
        self.assertIn("ambient_pressure", offered)
        self.assertEqual(loads["default"], [{"load": "ambient_pressure", "where": [], "value": 101325.0, "note": ""}])
        client.call("flow.answer", card="B5.loads",
                    value=loads["default"] + [{"load": "heat_load", "value": 100.0}])

        # ... and eight defaults accepted with Enter
        for card_id in ("A4.start_temperature", "A4.fixed", "B1.type", "B2.reduce:g1",
                        "B2.at:g1", "B3.limit:g1", "B6.have"):
            result = client.call("flow.answer", card=card_id, accept=True)
            self.assertNotIn("refused", result, card_id)
        flow = client.call("flow.answer", card="B7.rigor", accept=True)["flow"]

        # the resolver ran on leaving the last question card
        self.assertTrue(flow["resolved"])
        cards = support.cards(flow)
        self.assertNotIn("C0.resolve", cards)
        blocking = [c for c in flow["cards"] if c["id"].startswith("C1.open:") and c["required"]]
        self.assertEqual(blocking, [], "the heater owns the heat: nothing blocks")
        self.assertIn("C3.model", cards)
        contract = cards["C4.contract"]["value"]
        self.assertEqual(contract["can_run"]["state"], "ready")
        goals = contract["will_answer"]["goals"]
        self.assertEqual(goals[0]["quantity"], "temperature")
        self.assertTrue(contract["will_not_tell"]["method_limits"])
        for item in contract["will_not_tell"]["method_limits"]:
            self.assertEqual(item["limit"]["source"], "core")
        model = cards["C3.model"]["value"]
        self.assertEqual(model["bodies"][0]["body"], "Body 1")
        self.assertTrue(model["domains"])

        # the sentence carries the answered parts, each pointing at its card
        chips = {chip["card"] for chip in flow["sentence"]}
        for card_id in ("A1.sentence", "A2.parts", "A3.matter:Body 1", "B2.quantity:g1", "B4.duration", "B5.loads"):
            self.assertIn(card_id, chips)

        folder = support.fresh_dir("new_study")
        path = os.path.join(folder, "simplest.json")
        client.call("study.save", path=path)
        import g4catalog
        import g4compile
        import g4study
        with core.core_call():
            study = g4study.Study.load(path)
            spec = study.spec()
            self.assertEqual(study.title, "How hot does it get?")
            self.assertEqual(study.goals[0].ask, "How hot does it get?")
            self.assertEqual(study.goals[0].quantity, "temperature")
            self.assertEqual(study.schedule["t_end"], 7200.0)
            self.assertEqual([a.load for a in study.loads], ["ambient_pressure", "heat_load"])
            self.assertEqual(list(spec.regions), ["Body 1"])
            region = spec.regions["Body 1"]
            self.assertEqual(region.mixture.label, "316 stainless steel")
            self.assertEqual(region.volume["params"], {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0})
            self.assertTrue(study.domains, "the resolved model is in the file")
            # the old app opens it straight to its review: recorded physics
            self.assertTrue(bool(study.domains or study.engine_uses))
            plan = g4compile.compile_study(study, spec, spec.config)
            self.assertTrue(plan.ready(), plan.problems + plan.unavailable)
            view = g4catalog.SystemView(spec)
            self.assertEqual([r.name for r in view.filled()], ["Body 1"])

    def test_sentence_before_a_goal(self):
        """A1's sentence waits in the title until a goal can carry it."""
        client = support.Client()
        long = "Does the fuel in the second ring go over eight hundred degrees in the transient?"
        flow = client.call("flow.answer", card="A1.sentence", value=long)["flow"]
        # cut at a word, with an ellipsis, never mid-word
        self.assertEqual(flow["title"], "Does the fuel in the second ring go over eight hundred…")
        self.assertEqual(support.cards(flow)["A1.sentence"]["value"], long)
        client.call("geometry.add_body", shape="sphere", size={"outer_diameter": 2}, unit="cm")
        client.call("flow.answer", card="A3.matter:Body 1", value={"source": "library", "name": "Copper"})
        flow = client.call("flow.answer", card="B2.quantity:new", value="temperature")["flow"]
        study = client.call("study.get")["study"]
        self.assertEqual(study["goals"][0]["ask"], long)


if __name__ == "__main__":
    unittest.main()
