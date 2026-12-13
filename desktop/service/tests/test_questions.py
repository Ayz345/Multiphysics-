"""The Question screens' gaps: a save is not an answer (12), no false
default for a part's matter (13), every limit that could judge a goal before
one is picked (14), the clock's Detail settings (15), display units and
plain labels (16)."""

import unittest

import support


class MatterHasNoFalseDefault(unittest.TestCase):
    def test_accept_is_refused_and_the_card_says_so(self):
        client = support.Client()
        flow = client.call("geometry.add_body", shape="box", size={"x": 1, "y": 1, "z": 1})["flow"]
        card = support.cards(flow)["A3.matter:Body 1"]
        self.assertIsNone(card["default"])
        self.assertTrue(card["required"])
        self.assertEqual(card["default_source"], "library")
        refused = client.call("flow.answer", card="A3.matter:Body 1", accept=True)
        self.assertEqual(refused["refused"]["text"]["key"], "A3.no_default")
        flow = client.call("flow.answer", card="A3.matter:Body 1", value={"source": "empty"})["flow"]
        card = support.cards(flow)["A3.matter:Body 1"]
        self.assertTrue(card["answered"])
        self.assertFalse(card["required"])


class LimitCandidates(unittest.TestCase):
    def setUp(self):
        self.client = support.Client()
        self.client.call("geometry.add_body", shape="box", size={"x": 10, "y": 10, "z": 10})
        self.client.call("flow.answer", card="A3.matter:Body 1",
                         value={"source": "library", "name": "316 stainless steel"})
        self.flow = self.client.call("flow.answer", card="B2.quantity:new", value="temperature")["flow"]

    def test_the_materials_limit_is_shown_up_front(self):
        candidates = support.cards(self.flow)["B3.limit:g1"]["candidates"]
        self.assertEqual(candidates["precedence"], ["yours", "material", "catalogue"])
        material = candidates["material"][0]
        self.assertEqual((material["body"], material["criterion"], material["property"]),
                         ("Body 1", "melt_generic", "melting_point"))
        self.assertEqual((material["value"], material["unit"], material["tier"]), (1673.0, "K", "measured"))
        self.assertTrue(material["follows"])
        melt = next(c for c in candidates["catalogue"] if c["id"] == "melt_generic")
        self.assertTrue(melt["placeholder"])
        self.assertEqual((melt["value"], melt["sense"]), (1700.0, "not_above"))
        choice = next(c for c in candidates["choices"] if c["choice"] == "catalogue:melt_generic")
        self.assertEqual(choice["source"], "material")
        self.assertTrue(choice["outranked"])
        self.assertEqual(choice["judged"]["value"], 1673.0)

    def test_picking_an_outranked_criterion_is_said(self):
        reply = self.client.call("flow.answer", card="B3.limit:g1",
                                 value={"choice": "catalogue", "against": "melt_generic"})
        self.assertEqual(reply["notes"][0]["key"], "B3.outranked")

    def test_your_limit_in_celsius(self):
        flow = self.client.call("flow.answer", card="B3.limit:g1",
                                value={"choice": "yours", "sense": "not_above", "value": 800, "unit": "°C"})["flow"]
        card = support.cards(flow)["B3.limit:g1"]
        self.assertEqual(card["value"]["limit"], {"sense": "not_above", "value": 1073.15})
        self.assertIn("°C", [u["unit"] for u in card["candidates"]["display_units"]])
        yours = next(c for c in card["candidates"]["choices"] if c["choice"] == "yours")
        self.assertEqual(yours["source"], "yours")


class ClockDetail(unittest.TestCase):
    def test_detail_settings_on_the_duration_card(self):
        client = support.Client()
        flow = client.call("flow.get")
        detail = support.cards(flow)["B4.duration"]["detail"]
        self.assertEqual((detail["dt"]["default"], detail["integrator"]["default"]), (60.0, "ros2"))
        self.assertEqual(detail["rtol"]["default"], 1e-6)
        self.assertIsNone(detail["output_every"]["read_by"])
        flow = client.call("flow.answer", card="B4.duration", value={
            "value": 1, "unit": "d", "dt": {"value": 5, "unit": "min"}, "integrator": "rk45",
            "rtol": 1e-8, "output_every": 600})["flow"]
        schedule = client.call("study.get")["study"]["schedule"]
        self.assertEqual((schedule["t_end"], schedule["dt"], schedule["integrator"], schedule["rtol"],
                          schedule["output_every"]), (86400.0, 300.0, "rk45", 1e-8, 600.0))
        refused = client.call("flow.answer", card="B4.duration", value={"value": 1, "unit": "d",
                                                                         "integrator": "euler"})
        self.assertEqual(refused["refused"]["text"], {"key": None, "text": "Unknown integrator: euler",
                                                      "source": "core", "from": "g4system.System._validate_solver"})
        self.assertEqual(client.call("study.get")["study"]["schedule"]["integrator"], "rk45")
        bad = client.raw("schedule.set", rtol=-1)
        self.assertEqual(bad["error"]["data"]["text"]["text"], "solver rtol must be finite and greater than zero")
        client.call("schedule.set", clear=["rtol"])
        self.assertNotIn("rtol", client.call("study.get")["study"]["schedule"])


class DisplayUnits(unittest.TestCase):
    def test_labels_and_units_of_quantities(self):
        client = support.Client()
        client.call("geometry.add_body", shape="box", size={"x": 10, "y": 10, "z": 10})
        client.call("flow.answer", card="A3.matter:Body 1", value={"source": "library", "name": "316 stainless steel"})
        found = client.call("catalog.goal_quantities")
        every = {q["name"]: q for g in found["groups"] for q in g["quantities"]}
        self.assertEqual(every["stress_vm"]["label"]["text"], "Von Mises equivalent stress")
        self.assertEqual([u["unit"] for u in every["stress_vm"]["display_units"]][:3], ["Pa", "kPa", "MPa"])
        self.assertIn("°C", [u["unit"] for u in every["temperature"]["display_units"]])

    def test_loads_and_stated_values_in_display_units(self):
        client = support.Client()
        client.call("geometry.add_body", shape="box", size={"x": 10, "y": 10, "z": 10})
        client.call("flow.answer", card="A3.matter:Body 1", value={"source": "library", "name": "316 stainless steel"})
        client.call("flow.answer", card="B2.quantity:new", value="temperature")
        flow = client.call("flow.answer", card="B5.loads", value=[
            {"load": "ambient_pressure", "value": 2, "unit": "bar"}, {"load": "heat_load", "value": 1.5, "unit": "kW"}])["flow"]
        loads = support.cards(flow)["B5.loads"]
        self.assertEqual([(a["load"], a["value"]) for a in loads["value"]],
                         [("ambient_pressure", 200000.0), ("heat_load", 1500.0)])
        self.assertIn("atm", [u["unit"] for u in loads["options"][0]["display_units"]])
        refused = client.call("flow.answer", card="B5.loads", value=[{"load": "heat_load", "value": 1, "unit": "bar"}])
        self.assertEqual(refused["refused"]["text"]["key"], "unit.unknown")


if __name__ == "__main__":
    unittest.main()
