"""The thought cards (PROTOCOL.md "Thought cards"): Cards 1-3 read
and edited live for the mockups' two stories, pinned to
protocol/fixtures/thought_*.json, and the rules the core sets for them."""

import json
import os
import sys
import unittest

import support
from mpservice import effects as fx  # noqa: E402

sys.path.insert(0, os.path.join(support.SERVICE, "tools"))
import thought_stories  # noqa: E402
from capture import neutral_paths  # noqa: E402

FIXTURES = os.path.join(os.path.dirname(support.SERVICE), "protocol", "fixtures")


def rows(reply, kind=None):
    return [r for r in reply["card"]["rows"] if kind is None or r["kind"] == kind]


def domains(client):
    return client.call("study.get")["study"]["domains"]


def plain(value):
    return json.loads(json.dumps(value, allow_nan=False))


def as_written(value):
    """A live answer as capture_thought.py writes it: plain JSON, the folders in their
    neutral form (capture.neutral_paths), so the pin holds on any machine."""
    return json.loads(neutral_paths(json.dumps(plain(value), ensure_ascii=False)))


class Pinned(unittest.TestCase):
    """Each fixture is what the service answers now, byte for byte as JSON."""

    def test_the_fixtures_are_the_service(self):
        seen = 0
        for build in thought_stories.STORIES:
            for name, _story, _state, request, reply in build(support.Client()):
                with open(os.path.join(FIXTURES, name), encoding="utf-8") as handle:
                    held = json.load(handle)
                self.assertEqual(held["request"], as_written(request), name)
                self.assertEqual(held["result"], as_written(reply), f"{name}: run tools/capture_thought.py")
                seen += 1
        self.assertEqual(seen, 26)

    def test_the_key_table_is_the_texts(self):
        from mpservice import texts, thought_texts
        with open(os.path.join(FIXTURES, "thought_keys.json"), encoding="utf-8") as handle:
            held = json.load(handle)["keys"]
        self.assertEqual(sorted(held), sorted(thought_texts.T))
        table = texts.table()
        for key, both in held.items():
            self.assertEqual(table[key], both["en"], key)
            self.assertNotIn("—", both["en"] + both["tr"], key)


class Words(unittest.TestCase):
    """Numbers in args are raw with their unit beside them; words carry the
    key or id the app names them by (PROTOCOL: Numbers and words in args)."""

    def test_every_line_in_the_fixtures_sends_raw_numbers(self):
        import glob
        import re
        seen = 0
        for path in glob.glob(os.path.join(FIXTURES, "thought_*.json")):
            with open(path, encoding="utf-8") as handle:
                doc = json.load(handle)
            if doc.get("_illustrative") or "result" not in doc:
                continue

            def walk(node):
                nonlocal seen
                if isinstance(node, dict):
                    if node.get("source") == "app" and isinstance(node.get("args"), dict):
                        args = node["args"]
                        for name, value in args.items():
                            if name.endswith("_unit"):
                                base = args.get(name[:-5])
                                self.assertTrue(base is None or isinstance(base, (int, float)),
                                                f"{os.path.basename(path)} {node['key']} {name[:-5]}={base!r}")
                                seen += 1
                            elif isinstance(value, str):
                                self.assertIsNone(re.match(r"^-?[0-9][0-9 .,]*( ?[A-Za-z°²³/·]+)?$", value),
                                                  f"{os.path.basename(path)} {node['key']} {name}={value!r}: a written number")
                    for v in node.values():
                        walk(v)
                elif isinstance(node, list):
                    for v in node:
                        walk(v)
            walk(doc["result"])
        self.assertGreater(seen, 50)


class Parts(unittest.TestCase):
    def setUp(self):
        self.c = support.Client()
        self.c.call("study.new")

    def test_a_part_added_with_no_size_takes_the_default(self):
        reply = self.c.call("part.add", shape="tube")
        line = rows(reply, "part")[0]["line"]
        self.assertEqual(line["key"], "part.line.tube")
        self.assertEqual((line["args"]["outer"], line["args"]["length"], line["args"]["length_unit"]), (5, 10, "cm"))
        self.assertNotIn("contacts", [r["id"] for r in reply["card"]["rows"]], "nothing touches: no contacts row")

    def test_hollow_is_a_number_and_a_unit(self):
        name = rows(self.c.call("part.add", shape="tube"), "part")[0]["id"].split(":", 1)[1]
        reply = self.c.call("part.edit", part=name, changes={"inner": {"value": 20, "unit": "mm"}})
        line = rows(reply, "part")[0]["line"]
        self.assertEqual(line["key"], "part.line.tube.hollow")
        self.assertEqual(line["args"]["inner"], 2)

    def test_removing_a_part_says_first_what_else_goes(self):
        for name, x in (("A", 0.5), ("B", 1.5)):
            self.c.call("part.add", shape="box", name=name, size={"x": 1, "y": 1, "z": 1}, unit="cm",
                        position={"x": x, "y": 0, "z": 0}, pos_unit="cm",
                        material={"source": "library", "name": "316 stainless steel"})
        e = rows(self.c.call("effect.add", kind="heating", parts=["B"]), "effect")[0]["effect"]["id"]
        self.c.call("effect.set", effect=e, amounts={"power": {"value": 5, "unit": "W"}})
        g = rows(self.c.call("goal.add", quantity="temperature"), "goal")[0]["goal"]["id"]
        self.c.call("goal.set", goal=g, where=["A", "B"])
        before = self.c.call("study.get")["study"]
        reply = self.c.call("part.remove", part="B", dry_run=True)
        keys = [t["key"] for t in reply["consequences"]["items"]]
        # the goal over A and B (one temperature each) was split per part on write:
        # removing B takes B's goal away
        self.assertEqual(keys, ["part.remove.effect_goes", "part.remove.goal_goes", "part.remove.contact_goes"])
        self.assertEqual(self.c.call("study.get")["study"], before, "a dry run writes nothing")
        self.c.call("part.remove", part="B")
        study = self.c.call("study.get")["study"]
        self.assertEqual(study["goals"][0]["where"], ["A"])
        self.assertFalse(any(a["load"] == "heat_load" for a in study["loads"]))


class StoryA(unittest.TestCase):
    def setUp(self):
        self.c = support.Client()
        self.c.call("study.new")

    def test_a_new_study_starts_on_the_system_card(self):
        flow = self.c.call("thought.flow")
        self.assertEqual([c["id"] for c in flow["cards"]], ["system", "effects", "question", "model"])
        self.assertEqual(flow["current"], "system")
        self.assertEqual([r["id"] for r in flow["rail"]], ["system", "effects", "question", "model", "answer"])

    def test_heating_writes_one_load_and_every_part_carries_a_temperature(self):
        self.c.call("part.add", shape="box", name="Kutu 1", size={"x": 10, "y": 10, "z": 10}, unit="cm",
                    material={"source": "library", "name": "316 stainless steel"})
        reply = self.c.call("effect.add", kind="heating")
        effect = rows(reply, "effect")[0]
        self.assertEqual(effect["status"], "needs", "no amount yet")
        e1 = effect["effect"]["id"]
        reply = self.c.call("effect.set", effect=e1, amounts={"power": {"value": 100, "unit": "W"}})
        study = self.c.call("study.get")["study"]
        self.assertIn({"load": "heat_load", "where": ["Kutu 1"], "value": 100.0, "note": ""}, study["loads"])
        heat = [d for d in study["domains"] if d["capability"] == "heat"]
        self.assertEqual([(d["method"], d["where"]) for d in heat], [("lumped", [])],
                         "one temperature per part, never a silent stack_1d")
        open_ = self.c.call("thought.card", card="effects", open={"row": f"effect:{e1}", "section": "time"})
        self.c.call("study.set_kind", duration={"value": 1, "unit": "day"})
        open_ = self.c.call("thought.card", card="effects", open={"row": f"effect:{e1}", "section": "time"})
        time = next(s for s in rows(open_, "effect")[0]["form"]["sections"] if s["id"] == "time")
        self.assertAlmostEqual(time["totals"]["total"]["value"], 100 * 86400, places=3)
        self.assertEqual(time["totals"]["line"]["text"], "Total 8.64 MJ in 1 day.")

    def test_a_limit_is_optional_and_said(self):
        self.c.call("part.add", shape="box", name="Kutu 1", size={"x": 10, "y": 10, "z": 10}, unit="cm",
                    material={"source": "library", "name": "316 stainless steel"})
        reply = self.c.call("goal.add", quantity="temperature")
        goal = rows(reply, "goal")[0]
        self.assertEqual(goal["status"], "ok", "no limit is no need")
        self.assertEqual(goal["pills"][0]["text"]["key"], "goal.limit.none")
        self.assertEqual(goal["goal"]["which"], None, "lumped: the part has one value")
        refused = self.c.call("goal.set", goal=goal["goal"]["id"], which="max")
        self.assertEqual(refused["refused"]["text"]["key"], "goal.which.one_value")

    def test_a_refused_edit_leaves_the_study_as_it_was(self):
        self.c.call("part.add", shape="box", name="Kutu 1", size={"x": 10, "y": 10, "z": 10}, unit="cm",
                    material={"source": "library", "name": "316 stainless steel"})
        e1 = rows(self.c.call("effect.add", kind="heating"), "effect")[0]["effect"]["id"]
        self.c.call("effect.set", effect=e1, amounts={"power": {"value": 100, "unit": "W"}})
        before = self.c.call("study.get")["study"]
        reply = self.c.call("effect.set", effect=e1, time={"shape": "pulse", "start": {"value": 0, "unit": "s"},
                                                           "lasts": {"value": 1, "unit": "s"}},
                            where={"part": "Kutu 1", "face": "x+"})
        self.assertIn("refused", reply)
        self.assertEqual(self.c.call("study.get")["study"], before)


class StoryB(unittest.TestCase):
    def setUp(self):
        self.c = support.Client()
        self.c.call("study.new")
        x = 0.0
        for name, w in thought_stories.PARTS_B:
            self.c.call("part.add", shape="box", name=name, size={"x": w, "y": 12.5, "z": 15}, unit="cm",
                        position={"x": round(x + w / 2, 6), "y": 0, "z": 0}, pos_unit="cm")
            x += w
        self.c.call("part.material", parts=["Hücre A", "Hücre B", "Hücre C"], choice=thought_stories.CELL_RECIPE)
        self.c.call("part.material", parts=["Bariyer AB", "Bariyer BC"],
                    choice={"source": "library", "name": "PTFE (Teflon)"})
        reply = self.c.call("effect.add", kind="heating", parts=["Hücre B"])
        self.e1 = rows(reply, "effect")[0]["effect"]["id"]
        self.c.call("effect.set", effect=self.e1, amounts={"power": {"value": 500, "unit": "W"}},
                    time={"shape": "pulse", "start": {"value": 60, "unit": "s"}, "lasts": {"value": 120, "unit": "s"},
                          "outside": {"value": 0, "unit": "W"}})

    def test_a_pulse_is_one_profile_and_the_barriers_carry_a_temperature(self):
        found = domains(self.c)
        profile = [d for d in found if d["capability"] == "heat_load"]
        self.assertEqual(len(profile), 1)
        self.assertEqual(profile[0]["where"], ["Hücre B"])
        self.assertEqual({k: profile[0]["params"][k] for k in ("shape", "value", "start", "width")},
                         {"shape": "pulse", "value": 500.0, "start": 60.0, "width": 120.0})
        self.assertEqual([(d["method"], d["where"]) for d in found if d["capability"] == "heat"], [("lumped", [])])

    def test_a_constant_heater_beside_the_pulse_is_folded_into_one_table(self):
        e3 = rows(self.c.call("effect.add", kind="heating", parts=["Hücre B"]), "effect")[-1]["effect"]["id"]
        self.c.call("effect.set", effect=e3, amounts={"power": {"value": 50, "unit": "W"}})
        found = domains(self.c)
        profile = [d for d in found if d["capability"] == "heat_load"]
        self.assertEqual(len(profile), 1, "one heat_load/profile per part")
        self.assertEqual(profile[0]["params"]["shape"], "table")
        points = profile[0]["params"]["points"]
        self.assertEqual(points[0], [0.0, 50.0])
        self.assertIn([60.0, 50.0], points)
        self.assertIn([180.0, 550.0], points)
        self.assertFalse(any(a["load"] == "heat_load" for a in self.c.call("study.get")["study"]["loads"]),
                         "no constant load beside a profile on one part")
        # two rows stay two rows
        effects = [r for r in rows(self.c.call("thought.card", card="effects"), "effect")
                   if r["effect"]["kind"] == "heating"]
        self.assertEqual(len(effects), 2)
        self.c.call("effect.remove", effect=e3)
        profile = [d for d in domains(self.c) if d["capability"] == "heat_load"]
        self.assertEqual(profile[0]["params"]["shape"], "pulse")

    def test_two_constant_heaters_on_one_part_are_summed(self):
        e3 = rows(self.c.call("effect.add", kind="heating", parts=["Hücre A"]), "effect")[-1]["effect"]["id"]
        self.c.call("effect.set", effect=e3, amounts={"power": {"value": 6, "unit": "W"}})
        e4 = rows(self.c.call("effect.add", kind="heating", parts=["Hücre A"]), "effect")[-1]["effect"]["id"]
        self.c.call("effect.set", effect=e4, amounts={"power": {"value": 40, "unit": "W"}})
        loads = [a for a in self.c.call("study.get")["study"]["loads"] if a["load"] == "heat_load"]
        self.assertEqual(loads, [{"load": "heat_load", "where": ["Hücre A"], "value": 46.0, "note": ""}])

    def test_heat_loss_is_gray_ambient_over_the_free_faces(self):
        e2 = rows(self.c.call("effect.add", kind="heat_loss", parts=["Hücre A", "Hücre B", "Hücre C"]),
                  "effect")[-1]["effect"]["id"]
        self.c.call("effect.set", effect=e2, amounts={"surroundings": {"value": 25, "unit": "C"},
                                                      "h": {"value": 12, "unit": "W/m2/K"}})
        losses = {d["where"][0]: d["params"] for d in domains(self.c) if d["capability"] == "radiative_exchange"}
        self.assertEqual(sorted(losses), ["Hücre A", "Hücre B", "Hücre C"])
        for params in losses.values():
            self.assertEqual(params["mode"], "convection")
            self.assertAlmostEqual(params["ambient_temperature"], 298.15)
        outer = 2 * (0.062 * 0.125 + 0.125 * 0.15 + 0.062 * 0.15)
        face = 0.125 * 0.15
        self.assertAlmostEqual(losses["Hücre A"]["area"], outer - face, places=9, msg="one face touches AB")
        self.assertAlmostEqual(losses["Hücre B"]["area"], outer - 2 * face, places=9)
        # a fluid over the whole of a part that loses heat on its free faces would
        # take the same faces: refused, and not offered there first
        refused = self.c.call("effect.add", kind="fluid_cooling", parts=["Hücre C"])
        self.assertEqual(refused["refused"]["text"]["key"], "effects.refusal.loss_and_fluid")
        offer = {a["id"]: a for a in refused["card"]["add"]}["effect:fluid_cooling"]
        self.assertNotIn("Hücre C", offer["applies_to"])
        # and a face condition would need every part through the thickness, where the loss is not offered
        faces = {f["id"]: f for f in fx.face_choices(self.c.service.session, "Hücre C", "fluid_cooling")}
        self.assertEqual(faces["x+"]["why_not"]["key"], "effects.face.loss_not_on_profile")

    def test_a_held_face_puts_every_part_through_the_thickness(self):
        e5 = rows(self.c.call("effect.add", kind="held", parts=["Hücre C"]), "effect")[-1]["effect"]["id"]
        reply = self.c.call("effect.set", effect=e5, amounts={"temperature": {"value": 20, "unit": "C"}},
                            where={"part": "Hücre C", "face": "x+"})
        self.assertNotIn("refused", reply)
        heat = [d for d in domains(self.c) if d["capability"] == "heat"]
        self.assertEqual({d["method"] for d in heat}, {"stack_1d"}, "no lumped beside stack_1d")
        own = [d for d in heat if d["where"] == ["Hücre C"]]
        self.assertAlmostEqual(own[0]["params"]["right_temperature"], 293.15)
        refused = self.c.call("effect.add", kind="heat_loss", parts=["Hücre A"])
        self.assertEqual(refused["refused"]["text"]["key"], "effects.loss.not_on_profile")

    def test_a_vary_reaches_the_effect_it_names(self):
        e3 = rows(self.c.call("effect.add", kind="heating", parts=["Hücre A"]), "effect")[-1]["effect"]["id"]
        self.c.call("effect.set", effect=e3, amounts={"power": {"value": 5, "unit": "W"}},
                    time={"shape": "step", "start": {"value": 10, "unit": "s"}, "outside": {"value": 0, "unit": "W"}})
        self.c.call("goal.add", quantity="temperature")
        reply = self.c.call("study.set_kind", type="map",
                            vary=[{"effect": f"{e3}/power", "kind": "range", "low": 1, "high": 9, "steps": 3}])
        self.assertNotIn("refused", reply)
        study = self.c.call("study.get")["study"]
        first = next(d for d in study["domains"] if d["capability"] == "heat_load")
        self.assertEqual(first["where"], ["Hücre A"], "the varied effect's domain is the first of its kind")
        self.assertEqual(study["vary"][0]["target"], "domains.heat_load.params.value")

    def test_saved_and_opened_three_heaters_stay_three_rows(self):
        for value in (6, 40, 120):
            e = rows(self.c.call("effect.add", kind="heating", parts=["Hücre C"]), "effect")[-1]["effect"]["id"]
            self.c.call("effect.set", effect=e, amounts={"power": {"value": value, "unit": "W"}})
        folder = support.fresh_dir("thought_save")
        path = os.path.join(folder, "pack.json")
        self.c.call("study.save", path=path)
        other = support.Client()
        other.call("study.open", path=path)
        heaters = [r for r in rows(other.call("thought.card", card="effects"), "effect")
                   if r["effect"]["kind"] == "heating"]
        self.assertEqual(len(heaters), 4)
        loads = [a for a in other.call("study.get")["study"]["loads"] if a["load"] == "heat_load"]
        self.assertEqual(loads, [{"load": "heat_load", "where": ["Hücre C"], "value": 166.0, "note": ""}])


class ModelCard(unittest.TestCase):
    def a(self):
        c = support.Client()
        list(thought_stories.story_a(c))
        return c

    def test_one_solver_no_chain_and_the_levels(self):
        c = self.a()
        card = c.call("thought.card", card="model")["card"]
        solvers = [r for r in card["rows"] if r["kind"] == "solver"]
        self.assertEqual([(r["capability"], r["method"]) for r in solvers], [("heat", "lumped")])
        self.assertIsNone(card["chain"])
        opened = c.call("thought.card", card="model", open={"row": solvers[0]["id"]})["card"]
        levels = {lv["id"]: lv for lv in opened["rows"][0]["form"]["sections"][0]["levels"]}
        self.assertTrue(levels["heat/lumped"]["chosen"])
        self.assertFalse(levels["heat/stack_1d"]["available"], "a lone box has no axis")
        self.assertTrue(levels["engine/meshfem"]["available"])
        self.assertFalse(levels["engine/meshfem"]["runs_here"], "the fence keeps it off")
        self.assertEqual(levels["engine/meshfem"]["switch"]["params"], {"fence": "native"})
        self.assertFalse(levels["heat/fem"]["available"])

    def test_the_mesh_level_writes_a_meshfem_use_and_comes_back(self):
        c = self.a()
        card = c.call("thought.card", card="model")["card"]
        heat = [r for r in card["rows"] if r["kind"] == "solver"][0]["id"]
        reply = c.call("phenomenon.set", row=heat, level="engine/meshfem")
        study = c.call("study.get")["study"]
        self.assertEqual([(u["engine"], u["params"]["transient"], u["params"]["carry_state"],
                           u["params"]["where"]) for u in study["engines"]], [("meshfem", True, True, ["Kutu 1"])])
        self.assertFalse([d for d in study["domains"] if d["capability"] == "heat"])
        self.assertEqual(study["goals"][0]["reduce"], "max", "a mesh answer needs which value")
        for key in ("path", "command", "formulas", "shapes"):
            self.assertNotIn(key, study["engines"][0]["params"], "never a stand-in by accident")
        mesh = [r for r in reply["card"]["rows"] if r["kind"] == "solver"][0]
        self.assertFalse(mesh["runs_here"])
        self.assertEqual(reply["card"]["verdict"]["switch"]["params"], {"fence": "native"})
        back = c.call("phenomenon.set", row=mesh["id"], level="heat/lumped")
        self.assertNotIn("refused", back)
        study = c.call("study.get")["study"]
        self.assertEqual(study["engines"], [])
        self.assertEqual([d["method"] for d in study["domains"] if d["capability"] == "heat"], ["lumped"])

    def test_a_formula_in_place_of_a_solver_is_said_as_one(self):
        c = self.a()
        reply = c.call("solver.add", kind="formula", engine="openmc", usage="per_step", produces=["heat_source"],
                       needs=["temperature"], formulas={"heat_source": "100.0"}, parts=["Kutu 1"])
        self.assertNotIn("refused", reply)
        row = [r for r in reply["card"]["rows"] if r.get("engine") == "openmc"][0]
        self.assertEqual(row["adapter"], "formula")
        self.assertEqual(row["stand_in"]["key"], "solver.stand_in.formula.yours", "the person stated it")
        self.assertTrue(row["runs_here"])
        refused = c.call("solver.add", kind="formula", engine="openmc", usage="on_trigger",
                         produces=["heat_source"], formulas={"heat_source": "1"})
        self.assertEqual(refused["refused"]["text"]["key"], "model.connect.usage")

    def test_shipped_stand_ins_run_here_and_their_loop_is_set(self):
        c = support.Client()
        c.call("study.open", path=os.path.join(support.CORE, "examples", "engines", "coupled_study.json"), copy=True)
        card = c.call("thought.card", card="model")["card"]
        self.assertTrue(card["verdict"]["can_run"], "bug B1: formulas start nothing")
        self.assertEqual(len(card["loops"]), 1)
        self.assertEqual(card["loops"][0]["settings"]["coupling"], "picard")
        self.assertTrue(all(link["proven"] for link in card["links"]))
        reply = c.call("link.set", iters=50, open={"row": "links"})
        self.assertNotIn("refused", reply)
        self.assertEqual(c.call("study.get")["study"]["schedule"]["coupling_iters"], 50)
        refused = c.call("link.set", relax=5)
        self.assertIn("refused", refused)

    def test_a_reaction_needs_its_fuel_among_the_parts_species(self):
        c = support.Client()
        stories = thought_stories.story_b(c)
        for _state in stories:
            pass
        study = c.call("study.get")["study"]
        self.assertTrue(any(d["capability"] == "combustion" for d in study["domains"]))
        refused = c.call("phenomenon.add", capability="combustion", parts=["Hücre A"], params={"fuel": "Hydrogen"})
        self.assertEqual(refused["refused"]["text"]["key"], "model.add.fuel")


class Files(unittest.TestCase):
    def test_an_old_draft_opens_on_the_four_cards(self):
        c = support.Client()
        c.call("study.new")
        c.call("flow.answer", card="A1.sentence", value="How hot does it get?")
        c.call("geometry.add_body", shape="box", size={"x": 10, "y": 10, "z": 10}, unit="cm")
        c.call("flow.answer", card="A3.matter:Body 1", value={"source": "library", "name": "316 stainless steel"})
        c.call("flow.answer", card="B2.quantity:new", value="temperature")
        c.call("flow.answer", card="B5.loads", value=[{"load": "heat_load", "value": 10.0}])
        folder = support.fresh_dir("thought_old_draft")
        path = os.path.join(folder, "draft.json")
        c.call("study.save", path=path)
        other = support.Client()
        other.call("study.open", path=path)
        flow = other.call("thought.flow")
        reached = {h["id"] for h in flow["cards"] if h["reached"]}
        self.assertTrue({"system", "question", "effects"} <= reached, reached)
        heaters = [r for r in rows(other.call("thought.card", card="effects"), "effect")
                   if r["effect"]["kind"] == "heating"]
        self.assertEqual(len(heaters), 1)

    def test_a_shipped_file_opens_on_the_model_card_and_keeps_what_it_states(self):
        c = support.Client()
        c.call("study.open", path=os.path.join(support.CORE, "studies", "06_battery_runaway.json"), copy=True)
        before = c.call("study.get")["study"]
        flow = c.call("thought.flow")
        self.assertEqual(flow["current"], "model")
        effects = c.call("thought.card", card="effects")
        kinds = sorted(r["effect"]["kind"] for r in rows(effects, "effect"))
        self.assertIn("heating", kinds)
        self.assertIn("heat_loss", kinds)
        self.assertEqual(c.call("study.get")["study"], before, "reading never writes")


if __name__ == "__main__":
    unittest.main()
