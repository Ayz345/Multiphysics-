"""Answers change questions; refusals come back on the card that caused them,
in the core's own words; units go in as typed and come out as the file keeps
them."""

import unittest

import support
from mpservice import core


def _all_cards(flow):
    """Every card the flow holds, the zeros card's items included."""
    out = {}
    for card in flow["cards"]:
        out[card["id"]] = card
        if card["id"] == "C1.zeros":
            for item in card["value"]:
                out[item["card"]] = item["item"]
    return out


class AnswersChangeQuestions(unittest.TestCase):
    def _wall_loss_study(self):
        client = support.Client()
        client.call("geometry.add_body", shape="box", size={"x": 10, "y": 10, "z": 10})
        client.call("flow.answer", card="A3.matter:Body 1", value={"source": "library", "name": "316 stainless steel"})
        client.call("flow.answer", card="B2.quantity:new", value="wall_loss")
        flow = client.call("model.resolve")["flow"]
        return client, flow

    def test_answer_removes_the_cards_it_brought(self):
        client, flow = self._wall_loss_study()
        cards = _all_cards(flow)
        wall = "C1.open:choice:wall_loss@Body 1"
        heat = "C1.open:choice:heat_source@Body 1"
        self.assertIn(wall, cards, "wall_loss has two phenomena: asked, nothing adopted")
        self.assertNotIn(heat, cards)
        # choosing corrosion brings temperature in, and with it what heats the body
        flow = client.call("flow.answer", card=wall, value="corrosion/parabolic")["flow"]
        cards = _all_cards(flow)
        self.assertIn(heat, cards)
        self.assertEqual(cards[wall]["value"], "corrosion/parabolic")
        # taking it back takes away the question that existed only to support it
        flow = client.call("flow.answer", card=wall, value="none")["flow"]
        cards = _all_cards(flow)
        self.assertNotIn(heat, cards)
        self.assertEqual(cards[wall]["value"], "none")

    def test_a_change_to_the_question_makes_the_model_stale(self):
        client, flow = self._wall_loss_study()
        self.assertTrue(flow["resolved"])
        flow = client.call("flow.answer", card="B1.type", value="steady_state")["flow"]
        cards = support.cards(flow)
        self.assertFalse(flow["resolved"])
        self.assertIn("C0.resolve", cards)
        self.assertFalse([c for c in cards if c.split(".")[0] == "C1" or c in ("C3.model", "C4.contract")])
        self.assertNotIn("B4.duration", cards, "a study with no clock is asked no duration")
        self.assertNotIn("B2.at:g1", cards)
        flow = client.call("flow.answer", card="C0.resolve", value=True)["flow"]
        self.assertTrue(flow["resolved"])
        self.assertIn("C4.contract", support.cards(flow))

    def test_a_limit_is_required_where_the_type_needs_one(self):
        client, flow = self._wall_loss_study()
        for kind in ("event", "lifetime", "design_point", "optimise"):
            flow = client.call("flow.answer", card="B1.type", value=kind)["flow"]
            card = support.cards(flow)["B3.limit:g1"]
            self.assertTrue(card["required"], kind)
            self.assertNotIn("none", [o["id"] for o in card["options"]], kind)
            refused = client.call("flow.answer", card="B3.limit:g1", value={"choice": "none"})
            self.assertEqual(refused["refused"]["card"], "B3.limit:g1")
        flow = client.call("flow.answer", card="B1.type", value="transient")["flow"]
        self.assertFalse(support.cards(flow)["B3.limit:g1"]["required"])

    def test_vary_only_where_the_type_varies(self):
        client, flow = self._wall_loss_study()
        self.assertNotIn("C2.vary", support.cards(flow))
        client.call("flow.answer", card="B1.type", value="map")
        flow = client.call("model.resolve")["flow"]
        card = support.cards(flow)["C2.vary"]
        self.assertTrue(card["required"])
        targets = [t["target"] for t in card["options"]["targets"]]
        self.assertIn("schedule.t_end", targets)
        flow = client.call("flow.answer", card="C2.vary",
                           value=[{"target": "schedule.t_end", "kind": "range", "low": 600, "high": 3600, "steps": 3}])["flow"]
        card = support.cards(flow)["C2.vary"]
        self.assertTrue(card["answered"])
        self.assertEqual(card["value"][0]["steps"], 3)
        self.assertEqual(support.cards(flow)["C4.contract"]["value"]["cost"]["runs"], 3)


class Refusals(unittest.TestCase):
    def setUp(self):
        self.client = support.Client()
        self.client.call("geometry.add_body", shape="box", size={"x": 10, "y": 10, "z": 10})
        self.client.call("flow.answer", card="A3.matter:Body 1", value={"source": "library", "name": "Light water"})
        self.client.call("flow.answer", card="B2.quantity:new", value="temperature")

    def test_limit_refused_in_the_cores_words(self):
        import g4study
        result = self.client.call("flow.answer", card="B3.limit:g1", value={"choice": "yours", "value": 900.0})
        refusal = result["refused"]["text"]
        self.assertEqual(refusal["source"], "core")
        with core.core_call():
            goal = g4study.Goal(quantity="temperature", id="g1", limit={"value": 900.0})
            self.assertEqual(refusal["text"], "; ".join(g4study.limit_problems(goal)))
        card = support.cards(result["flow"])["B3.limit:g1"]
        self.assertEqual(card["refusal"], refusal, "said on the card that caused it")
        self.assertIsNone(card["value"]["limit"], "and the study is unchanged")
        ok = self.client.call("flow.answer", card="B3.limit:g1",
                              value={"choice": "yours", "sense": "not_above", "value": 373.15})
        card = support.cards(ok["flow"])["B3.limit:g1"]
        self.assertIsNone(card["refusal"])
        self.assertEqual(card["value"]["limit"], {"sense": "not_above", "value": 373.15})
        self.assertEqual(card["account"]["source"], "yours")

    def test_a_stopped_pump_refused_where_it_is_entered(self):
        result = self.client.call("flow.answer", card="B5.loads", value=[{"load": "mass_flow", "value": 0.0}])
        refusal = result["refused"]["text"]
        self.assertIn("a stopped pump is not a coolant held at its inlet", refusal["text"])
        self.assertEqual(refusal["source"], "core")
        self.assertEqual(support.cards(result["flow"])["B5.loads"]["value"], [])

    def test_reduction_refused_by_its_parser(self):
        result = self.client.call("flow.answer", card="B2.reduce:g1", value="loudest")
        self.assertEqual(result["refused"]["text"]["from"], "g4reduce.parse")
        self.assertIn("'loudest' is not a reduction", result["refused"]["text"]["text"])
        result = self.client.call("flow.answer", card="B2.reduce:g1", value="max")
        self.assertNotIn("refused", result)

    def test_geometry_refusals(self):
        response = self.client.raw("geometry.add_body", shape="box", name="Body 1",
                                   size={"x": 1, "y": 1, "z": 1})
        self.assertEqual(response["error"]["data"]["code"], "bad_name")
        response = self.client.raw("geometry.add_body", shape="tube",
                                   size={"outer_diameter": 2, "inner_diameter": 3, "length": 1})
        self.assertEqual(response["error"]["data"]["code"], "bad_size")
        response = self.client.raw("geometry.add_body", shape="box", name="Tube#2",
                                   size={"x": 1, "y": 1, "z": 1})
        self.assertEqual(response["error"]["data"]["text"]["from"], "g4placement.refuse_a_written_name")
        response = self.client.raw("flow.answer", card="Z9.nothing", value=1)
        self.assertEqual(response["error"]["data"]["code"], "no_such_card")


class Units(unittest.TestCase):
    def test_celsius_in_kelvin_stored(self):
        client = support.Client()
        client.call("geometry.add_body", shape="box", size={"x": 10, "y": 10, "z": 10})
        flow = client.call("flow.answer", card="A4.start_temperature", value={"value": 800, "unit": "°C"})["flow"]
        self.assertAlmostEqual(support.cards(flow)["A4.start_temperature"]["value"]["value"], 1073.15, places=9)
        study = client.call("study.get")["study"]
        self.assertEqual(study["model"]["regions"]["Body 1"]["temperature"], 1073.15)
        flow = client.call("flow.answer", card="A4.start_temperature", value={"value": 20, "unit": "C"})["flow"]
        study = client.call("study.get")["study"]
        self.assertEqual(study["model"]["regions"]["Body 1"]["temperature"], 293.15)
        flow = client.call("flow.answer", card="A4.start_temperature", value={"value": 500, "unit": "K"})["flow"]
        self.assertEqual(client.call("study.get")["study"]["model"]["regions"]["Body 1"]["temperature"], 500.0)
        refused = client.call("flow.answer", card="A4.start_temperature", value={"value": -300, "unit": "C"})
        self.assertEqual(refused["refused"]["code"], "bad_value")

    def test_full_sizes_in_half_sizes_stored(self):
        client = support.Client()
        client.call("geometry.add_body", shape="box", name="Plate", size={"x": 10, "y": 20, "z": 30}, unit="mm")
        client.call("geometry.add_body", shape="tube", name="Pipe",
                    size={"outer_diameter": 50, "inner_diameter": 40, "length": 200}, unit="mm",
                    position={"x": 100}, pos_unit="mm")
        client.call("geometry.add_body", shape="sphere", name="Ball", size={"outer_diameter": 0.2}, unit="m",
                    position={"z": 1}, pos_unit="m")
        study = client.call("study.get")["study"]
        volumes = {v["name"]: v for v in study["model"]["geometry"]["volumes"]}
        self.assertEqual(volumes["Plate"]["params"], {"half_x": 5.0, "half_y": 10.0, "half_z": 15.0})
        self.assertEqual(volumes["Plate"]["unit"], "mm")
        self.assertEqual(volumes["Pipe"]["params"], {"rmax": 25.0, "rmin": 20.0, "half_z": 100.0})
        self.assertEqual(volumes["Ball"]["params"], {"rmax": 0.1, "rmin": 0.0})
        scene = client.call("geometry.scene")
        bodies = {b["name"]: b for b in scene["bodies"]}
        self.assertEqual(bodies["Plate"]["size"], {"x": 10.0, "y": 20.0, "z": 30.0})
        self.assertAlmostEqual(bodies["Plate"]["size_m"]["x"], 0.01)
        self.assertAlmostEqual(bodies["Pipe"]["centre_m"][0], 0.1)
        self.assertAlmostEqual(bodies["Ball"]["size_m"]["outer_diameter"], 0.2)
        # the world grows to hold them (never shrinks)
        world = scene["world"]
        self.assertGreaterEqual(world["half_z"], 1.1)
        # an edit is asked in full sizes too
        client.call("geometry.edit_body", name="Plate", changes={"size": {"z": 4}, "name": "Slab"})
        volumes = {v["name"]: v for v in client.call("study.get")["study"]["model"]["geometry"]["volumes"]}
        self.assertEqual(volumes["Slab"]["params"]["half_z"], 2.0)

    def test_duration_units(self):
        client = support.Client()
        flow = client.call("flow.answer", card="B4.duration", value={"value": 3, "unit": "day"})["flow"]
        self.assertEqual(client.call("study.get")["study"]["schedule"]["t_end"], 3 * 86400.0)
        self.assertEqual(support.cards(flow)["B4.duration"]["value"]["unit"], "day")


class Bodies(unittest.TestCase):
    def test_layered_rename_and_remove(self):
        client = support.Client()
        names = client.call("geometry.add_layered", name="Core", shape="tube", thicknesses=[1, 0.5],
                            length=20, unit="cm")["names"]
        self.assertEqual(names, ["Core_L1", "Core_L2"])
        client.call("flow.answer", card="A3.matter:Core_L1", value={"source": "library", "name": "UO2, natural"})
        client.call("geometry.add_body", shape="box", name="Inner", size={"x": 0.5, "y": 0.5, "z": 1},
                    mother="Core_L1")
        flow = client.call("geometry.edit_body", name="Core_L1", changes={"name": "Fuel"})["flow"]
        study = client.call("study.get")["study"]
        volumes = {v["name"]: v for v in study["model"]["geometry"]["volumes"]}
        self.assertEqual(volumes["Inner"]["mother"], "Fuel", "a rename carries the child's mother")
        self.assertEqual(study["model"]["regions"]["Fuel"]["mixture"]["label"], "UO2, natural",
                         "and the body's matter")
        refused = client.raw("geometry.remove_body", name="Fuel")
        self.assertEqual(refused["error"]["data"]["code"], "has_children")
        client.call("geometry.remove_body", name="Inner")
        client.call("geometry.remove_body", name="Fuel")
        self.assertEqual(client.call("study.get")["study"]["model"]["geometry"]["volumes"][0]["name"], "Core_L2")

    def test_custom_mix_and_named_material(self):
        client = support.Client()
        client.call("geometry.add_body", shape="box", size={"x": 1, "y": 1, "z": 1})
        refused = client.call("flow.answer", card="A3.matter:Body 1",
                              value={"source": "custom", "components": [["Water", 60], ["Iron", 30]]})
        self.assertIn("not 100%", refused["refused"]["text"]["text"])
        client.call("flow.answer", card="A3.matter:Body 1",
                    value={"source": "custom", "components": [["Water", 60], ["Iron", 40]],
                           "name": "Wet iron", "density": 4.2})
        study = client.call("study.get")["study"]
        self.assertEqual(study["model"]["regions"]["Body 1"]["mixture"], {"material": "Wet iron"})
        self.assertIn("Wet iron", study["model"]["materials"])
        mats = client.call("catalog.materials", query="wet")
        self.assertEqual([m["name"] for m in mats["mine"]], ["Wet iron"])
        self.assertEqual(mats["mine"][0]["where"], "study")


if __name__ == "__main__":
    unittest.main()
