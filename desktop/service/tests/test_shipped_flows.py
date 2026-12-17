"""For every shipped study: the flow builds, every answered card holds what
the file holds, and the contract is produced - or the core's refusal comes
back by name."""

import os
import unittest

import support

DEFAULT_T = 293.15          # g4regions.Region's start temperature


class ShippedFlows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = support.Client()

    def _check(self, path):
        data = support.load_json(path)
        result = self.client.call("study.open", path=path)
        flow = result["flow"]
        cards = support.cards(flow)
        goals = data.get("goals", [])
        model = data.get("model") or {}
        regions = model.get("regions") or {}
        scene = cards["A2.parts"]["scene"]
        names = [b["name"] for b in scene["bodies"]]

        def answered(card_id):
            card = cards.get(card_id)
            return card if card is not None and card["answered"] else None

        if answered("A1.sentence") and goals:
            self.assertEqual(cards["A1.sentence"]["value"], goals[0].get("ask", ""))
        self.assertEqual(cards["A2.parts"]["value"], names)
        written = [v["name"] for v in (model.get("geometry") or {}).get("volumes", [])]
        for name in written:
            # every written body is placed, or is the description a rule repeats
            self.assertTrue(name in names or any(n.startswith(name + "#") for n in names), name)
        for body in names:
            card = answered(f"A3.matter:{body}")
            entry = regions.get(body) or {}
            mixture = entry.get("mixture") if isinstance(entry, dict) else None
            if card is None or not mixture:
                continue
            value = card["value"]
            if "material" in mixture:
                self.assertEqual(value, {"source": "mine", "name": mixture["material"]})
            elif mixture.get("label") and value["source"] == "library":
                self.assertEqual(value["name"], mixture["label"])
        temps = {b["name"]: b["temperature_K"] for b in scene["bodies"]}
        for body, t in temps.items():
            entry = regions.get(body)
            if isinstance(entry, dict) and "temperature" in entry:
                self.assertAlmostEqual(t, float(entry["temperature"]), places=9)
        a4 = cards.get("A4.start_temperature")
        if a4 is not None and "per_body" not in a4["value"]:
            self.assertEqual(len(set(temps.values())), 1)
            self.assertAlmostEqual(a4["value"]["value"], next(iter(temps.values())), places=9)
        fixed = cards.get("A4.fixed")
        if fixed is not None:
            held = sorted(n for n in names if isinstance(regions.get(n), dict)
                          and regions[n].get("fixed_temperature"))
            if held or all(isinstance(regions.get(n), dict) for n in names):
                self.assertEqual(sorted(fixed["value"]), held)
        self.assertEqual(cards["B1.type"]["value"], data["study"]["type"])
        ids = [g.get("id") for g in goals]
        for index, goal in enumerate(goals):
            gid = goal["id"] if goal.get("id") and ids.count(goal["id"]) == 1 else f"#{index}"
            self.assertEqual(cards[f"B2.quantity:{gid}"]["value"], goal["quantity"])
            if f"B2.where:{gid}" in cards:
                self.assertEqual(cards[f"B2.where:{gid}"]["value"], goal.get("where", []))
            if f"B2.reduce:{gid}" in cards:
                self.assertEqual(cards[f"B2.reduce:{gid}"]["value"], goal.get("reduce", ""))
            if f"B2.at:{gid}" in cards:
                self.assertEqual(cards[f"B2.at:{gid}"]["value"], goal.get("at"))
            limit = cards[f"B3.limit:{gid}"]["value"]
            self.assertEqual(limit["limit"], goal.get("limit"))
            self.assertEqual(limit["against"], goal.get("against", ""))
        if "B4.duration" in cards:
            self.assertAlmostEqual(cards["B4.duration"]["value"]["seconds"],
                                   float(data.get("schedule", {}).get("t_end", 3600.0)))
        self.assertEqual(cards["B5.loads"]["value"], data.get("loads", []))
        self.assertEqual(cards["B6.have"]["value"], data.get("have", []))
        self.assertEqual(cards["B7.rigor"]["value"], data["study"]["rigor"])
        # every open question of the file is a card, answered as the file states
        holes = data.get("open", [])
        listed = {}
        for card in flow["cards"]:
            if card["id"].startswith("C1.open:"):
                listed[card["id"]] = card
            if card["id"] == "C1.zeros":
                for item in card["value"]:
                    listed[item["card"]] = item["item"]
        for hole in holes:
            key = f"C1.open:{hole.get('kind', 'state')}:{hole['quantity']}@{hole.get('where') or '-'}"
            self.assertIn(key, listed, key)
            self.assertEqual(listed[key]["value"], hole.get("answer"))
        if "C2.vary" in cards:
            self.assertEqual(cards["C2.vary"]["value"], data.get("vary", []))
        # the contract, or the core's refusal by name
        contract = cards.get("C4.contract")
        self.assertIsNotNone(contract, "a shipped study is resolved as saved: C4 is there")
        can_run = contract["value"]["can_run"]
        self.assertIn(can_run["state"], ("ready", "sound_but_machine_missing", "not_yet", "not_exercised"))
        if can_run["state"] == "not_exercised":
            self.assertTrue(can_run["not_exercised"] or can_run["blocked_here"],
                            "the start the service refused, or the piece it would not start, is named")
        if can_run["state"] == "not_yet":
            self.assertTrue(can_run["problems"] or can_run["blocked_here"], "a refusal is said by name")
        if can_run["state"] == "ready":
            self.assertEqual(can_run["blocked_here"], [], "ready means nothing stands in the way here")
            for problem in can_run["problems"]:
                self.assertEqual(problem["source"], "core")
        if can_run["state"] == "sound_but_machine_missing":
            self.assertTrue(can_run["unavailable"])
        self.assertIn("will_answer", contract["value"])
        self.assertIn("will_not_tell", contract["value"])
        self.assertIn("cost", contract["value"])
        return can_run["state"]

    def test_every_shipped_study(self):
        studies, examples = support.shipped()
        states = {}
        for path in studies + examples:
            with self.subTest(study=os.path.basename(path)):
                states[os.path.basename(path)] = self._check(path)
        print("\ncontract states:", {s: sorted(n for n, v in states.items() if v == s)
                                     for s in set(states.values())})


if __name__ == "__main__":
    unittest.main()
