"""A second walk through the cards: each
service finding held by a test that fails on the code it was found on.
Physics findings check a number against a hand calculation in a comment."""

import os
import unittest

import support
from mpservice import core, model, results, thought, thoughtedit

ROOT = os.path.join(support.TMP, "runs_qa2")
SHIP = os.path.join(support.CORE, "studies")
ENGINES = os.path.join(support.CORE, "examples", "engines")
STORY = [("Hücre A", 6.2), ("Bariyer AB", 0.3), ("Hücre B", 6.2), ("Bariyer BC", 0.3), ("Hücre C", 6.2)]
CELLS = {"source": "custom", "name": "Li-ion cell mix",
         "components": [["Ethanol", 18.0], ["Graphite", 30.0], ["Copper", 22.0], ["Alumina", 30.0]], "basis": "mole"}


def rows(reply, kind=None):
    return [r for r in reply["card"]["rows"] if kind is None or r["kind"] == kind]


def last_effect(reply, kind):
    return [r for r in reply["card"]["rows"] if (r.get("effect") or {}).get("kind") == kind][-1]["effect"]["id"]


def keys(texts):
    return [t.get("key") for t in texts]


def steel_box(c, name="Blok", x=0.0):
    c.call("part.add", shape="box", name=name, size={"x": 10, "y": 10, "z": 10}, unit="cm",
           position={"x": x, "y": 0, "z": 0}, pos_unit="cm",
           material={"source": "library", "name": "316 stainless steel"})


def two_heaters(c):
    """One steel box: 100 W as a pulse 60-180 s, and 50 W constant."""
    c.call("study.new")
    steel_box(c)
    e1 = last_effect(c.call("effect.add", kind="heating"), "heating")
    c.call("effect.set", effect=e1, amounts={"power": {"value": 100, "unit": "W"}},
           time={"shape": "pulse", "start": {"value": 60, "unit": "s"}, "lasts": {"value": 120, "unit": "s"}})
    e2 = last_effect(c.call("effect.add", kind="heating"), "heating")
    c.call("effect.set", effect=e2, amounts={"power": {"value": 50, "unit": "W"}})
    return e1, e2


def story_b_parts(c):
    c.call("study.new")
    x = 0.0
    for name, w in STORY:
        c.call("part.add", shape="box", name=name, size={"x": w, "y": 12.5, "z": 15}, unit="cm",
               position={"x": round(x + w / 2, 6), "y": 0, "z": 0}, pos_unit="cm")
        x += w
    c.call("part.material", parts=["Hücre A", "Hücre B", "Hücre C"], choice=CELLS)
    c.call("part.material", parts=["Bariyer AB", "Bariyer BC"], choice={"source": "library", "name": "PTFE (Teflon)"})


def tube(c):
    c.call("study.new")
    c.call("part.add", shape="tube", name="Tube", size={"outer_diameter": 10, "inner_diameter": 8, "length": 50},
           unit="cm", material={"source": "library", "name": "316 stainless steel"})


class B1RestsOnTheEffects(unittest.TestCase):
    def test_every_effect_named_and_no_absence_beside_it(self):
        c = support.Client()
        e1, e2 = two_heaters(c)
        c.call("goal.add", quantity="temperature")
        rests = c.call("thought.card", card="model")["card"]["contract"]["rests_on"]
        said = [r["args"].get("effect_id") for r in rests if r.get("key", "").startswith("model.rests.effect")]
        self.assertEqual(sorted(said), sorted([e1, e2]))
        # the two heaters reach the core as one table whose `value` is 0: it heats
        self.assertNotIn("assumption.zero.heat_source", keys(rests))
        with core.core_call():
            plan = model.compile_plan(c.service.session)
            zeros = model.zero_lines(c.service.session.study, plan)
        # the answer's assumptions are written from these same lines (worker._write_assumptions)
        self.assertFalse([z for z in zeros if z["args"].get("quantity_id") == "heat_source"])

    def test_a_loss_and_a_held_face_are_named_too(self):
        c = support.Client()
        tube(c)
        e1 = last_effect(c.call("effect.add", kind="held"), "held")
        c.call("effect.set", effect=e1, amounts={"temperature": {"value": 300, "unit": "C"}},
               where={"part": "Tube", "face": "inner"})
        c.call("goal.add", quantity="temperature")
        rests = c.call("thought.card", card="model")["card"]["contract"]["rests_on"]
        held = [r for r in rests if r["args"].get("effect_kind") == "held"]
        self.assertEqual(len(held), 1)
        self.assertIn("300", held[0]["text"])
        # a held face takes heat out: the part is not said insulated
        self.assertNotIn("assumption.insulated", keys(rests))

    def test_an_absence_is_said_where_true_and_asked(self):
        c = support.Client()
        c.call("study.new")
        steel_box(c, "A", 0)
        steel_box(c, "B", 10)
        e1 = last_effect(c.call("effect.add", kind="heating", parts=["A"]), "heating")
        c.call("effect.set", effect=e1, amounts={"power": {"value": 100, "unit": "W"}})
        reply = c.call("goal.add", quantity="temperature")
        g = rows(reply, "goal")[-1]["goal"]["id"]
        c.call("goal.set", goal=g, where=["B"])
        rests = c.call("thought.card", card="model")["card"]["contract"]["rests_on"]
        zero = [r for r in rests if r.get("key") == "assumption.zero.heat_source"]
        self.assertEqual([r["args"]["body"] for r in zero], ["B"])
        self.assertTrue(any(r["args"].get("effect_id") == e1 for r in rests))

    def test_a_table_that_heats_gives_something(self):
        self.assertFalse(model.profile_gives_nothing({"shape": "table", "value": 0.0, "baseline": 0.0,
                                                      "points": [[0, 50], [60, 50], [60.000001, 150]]}))
        self.assertTrue(model.profile_gives_nothing({"shape": "table", "value": 5.0, "points": [[0, 0], [9, 0]]}))
        self.assertTrue(model.profile_gives_nothing({"shape": "pulse", "value": 0.0, "baseline": 0.0}))


class B2AScanVariesSomething(unittest.TestCase):
    def test_two_heaters_on_one_part_are_not_offered_and_told_apart(self):
        c = support.Client()
        e1, e2 = two_heaters(c)
        c.call("study.set_kind", type="map")
        with core.core_call():
            targets = {t["effect"]: t for t in thought.vary_targets(c.service.session) if t["effect"]}
        self.assertFalse(targets[e1]["available"])
        self.assertEqual(targets[e1]["why_not"]["key"], "study.vary.shared")
        self.assertNotEqual(targets[e1]["words"]["text"], targets[e2]["words"]["text"])
        self.assertIn("100", targets[e1]["words"]["text"])
        self.assertIn("50", targets[e2]["words"]["text"])
        reply = c.call("study.set_kind", vary=[{"effect": f"{e1}/power", "kind": "range", "low": 0, "high": 1000,
                                                "steps": 2}])
        self.assertEqual(reply["refused"]["text"]["key"], "study.vary.shared")

    def test_a_scan_of_identical_runs_is_refused_before_it_starts(self):
        import g4study
        c = support.Client()
        two_heaters(c)
        c.call("goal.add", quantity="temperature")
        c.call("study.set_kind", type="map")
        c.call("thought.card", card="model")
        session = c.service.session
        # what the old cards (or an old file) could still write: the scan
        # aimed at `value`, which the summed table does not read
        session.study.vary = [g4study.Vary(target="domains.heat_load.params.value", kind="range", low=0.0,
                                           high=1000.0, steps=2)]
        with core.core_call():
            said = thoughtedit.scan_refusal(session)
        self.assertEqual(said["key"], "study.vary.identical")
        before = set(os.listdir(ROOT)) if os.path.isdir(ROOT) else set()
        out = c.raw("run.start", root=ROOT)
        self.assertEqual(out["error"]["data"]["code"], "identical_runs")
        self.assertEqual(out["error"]["data"]["text"]["key"], "study.vary.identical")
        after = set(os.listdir(ROOT)) if os.path.isdir(ROOT) else set()
        self.assertEqual(after, before)            # no run folder was made

    def test_one_heater_scan_is_not_refused(self):
        c = support.Client()
        c.call("study.new")
        steel_box(c)
        e1 = last_effect(c.call("effect.add", kind="heating"), "heating")
        c.call("effect.set", effect=e1, amounts={"power": {"value": 100, "unit": "W"}})
        c.call("goal.add", quantity="temperature")
        c.call("study.set_kind", type="map")
        reply = c.call("study.set_kind", vary=[{"effect": f"{e1}/power", "kind": "range", "low": 0, "high": 1000,
                                                "steps": 2}])
        self.assertNotIn("refused", reply)
        # 0 W and 1000 W over the hour: 0 J and 3.6 MJ in; the runs read different curves
        with core.core_call():
            self.assertIsNone(thoughtedit.scan_refusal(c.service.session))

    def test_the_answer_names_the_varied_heating_by_a_key(self):
        info = results.target_info("domains.heat_load.params.value", 1000.0)
        self.assertEqual(info["label"]["key"], "effect.kind.heating")
        self.assertEqual(info["unit"], "W")


class B3AHeldFaceKeepsTheStart(unittest.TestCase):
    def test_start_stays_and_the_run_starts_there(self):
        c = support.Client()
        tube(c)
        e1 = last_effect(c.call("effect.add", kind="held"), "held")
        c.call("effect.set", effect=e1, amounts={"temperature": {"value": 300, "unit": "C"}})
        line = rows(c.call("thought.card", card="system"), "part")[0]["line"]
        self.assertEqual(line["key"], "part.line.tube.hollow.held")      # the WHOLE part: "held at"
        c.call("effect.set", effect=e1, where={"part": "Tube", "face": "inner"})
        region = c.service.session.spec.regions["Tube"]
        self.assertAlmostEqual(float(region.temperature), 293.15, places=9)
        self.assertFalse(region.fixed_temperature)
        line = rows(c.call("thought.card", card="system"), "part")[0]["line"]
        self.assertEqual(line["key"], "part.line.tube.hollow")
        self.assertAlmostEqual(line["args"]["temperature"], 20.0)
        c.call("goal.add", quantity="temperature")
        c.call("study.set_kind", duration={"value": 60, "unit": "s"})
        c.call("thought.card", card="model")
        os.makedirs(ROOT, exist_ok=True)
        from test_runs import wait
        started = c.call("run.start", root=ROOT)
        state = wait(c, started["folder"], 300)
        self.assertEqual(state["state"], "done", state.get("error"))
        names = [s["name"] for s in c.call("result.signals", folder=started["folder"])["signals"]]
        signal = next(n for n in names if n == "model.temperature@Tube")
        series = c.call("result.series", folder=started["folder"], signals=[signal], max_points=50)["series"][0]
        # the first sample is the start, 20 C = 293.15 K (it was 573 K when the face rewrote the start)
        self.assertAlmostEqual(series["v"][0], 293.15, delta=0.5)


class B6TheProposalIsSaved(unittest.TestCase):
    def test_standing_past_the_question_writes_the_proposal_into_the_draft(self):
        c = support.Client()
        c.call("study.new")
        steel_box(c)
        e1 = last_effect(c.call("effect.add", kind="heating"), "heating")
        c.call("effect.set", effect=e1, amounts={"power": {"value": 100, "unit": "W"}})
        path = os.path.join(support.fresh_dir("qa2_draft"), "draft.json")
        c.call("study.save", path=path)
        self.assertEqual(support.load_json(path).get("goals") or [], [])
        c.call("thought.stand", card="question")
        out = c.call("thought.stand", card="model")
        self.assertEqual(out.get("saved"), os.path.abspath(path))
        data = support.load_json(path)
        self.assertEqual([g["where"] for g in data["goals"]], [["Blok"]])
        c2 = support.Client()
        c2.call("study.open", path=path)
        goal = rows(c2.call("thought.card", card="question"), "goal")[0]
        self.assertTrue(goal["assumed"])


class B7AReactionAsksForItsFuel(unittest.TestCase):
    def test_the_offer_carries_the_fuel_and_a_missing_fuel_is_said(self):
        c = support.Client()
        story_b_parts(c)
        e1 = last_effect(c.call("effect.add", kind="heating", parts=["Hücre B"]), "heating")
        c.call("effect.set", effect=e1, amounts={"power": {"value": 500, "unit": "W"}})
        c.call("goal.add", quantity="temperature")
        card = c.call("thought.card", card="model")["card"]
        offer = next(o for o in next(a for a in card["add"] if a["id"] == "phenomenon")["offered"]
                     if o["id"] == "combustion")
        self.assertTrue(offer["available"])
        fields = {f["id"]: f for f in offer["form"]["sections"][0]["fields"]}
        self.assertTrue(fields["fuel"]["required"])
        ethanol = next(ch for ch in fields["fuel"]["choices"] if ch["id"] == "Ethanol")
        self.assertEqual(ethanol["parts"], ["Hücre A", "Hücre B", "Hücre C"])
        self.assertIn("Ea", fields)
        reply = c.call("phenomenon.add", capability="combustion", parts=["Hücre A"])
        self.assertEqual(reply["refused"]["text"]["key"], "model.add.fuel.missing")
        reply = c.call("phenomenon.add", capability="combustion", parts=["Hücre A"], params={"fuel": "Ethanol"})
        self.assertNotIn("refused", reply)

    def test_the_fuel_choices_and_no_species_no_offer(self):
        c = support.Client()
        c.call("study.new")
        steel_box(c)
        c.call("goal.add", quantity="temperature")
        card = c.call("thought.card", card="model")["card"]
        offer = next(o for o in next(a for a in card["add"] if a["id"] == "phenomenon")["offered"]
                     if o["id"] == "combustion")
        # steel's own species are offered as the fuel, each with the parts that hold it
        self.assertTrue(offer["available"])
        fuel = next(f for f in offer["form"]["sections"][0]["fields"] if f["id"] == "fuel")
        self.assertTrue(fuel["choices"])
        self.assertTrue(all(ch["parts"] == ["Blok"] for ch in fuel["choices"]))
        # with no part that holds a species, nothing is offered: said so
        session = c.service.session
        with core.core_call():
            from mpservice import modelcard
            real = modelcard.species_of
            modelcard.species_of = lambda s, parts: []
            try:
                offered = {o["id"]: o for o in modelcard.phenomena_offered(session)}
            finally:
                modelcard.species_of = real
        self.assertFalse(offered["combustion"]["available"])
        self.assertEqual(offered["combustion"]["why_not"]["key"], "model.add.combustion.no_species")


class B8ContactsSayWhatActs(unittest.TestCase):
    def test_every_contact_shows_the_resistance_on_it(self):
        c = support.Client()
        story_b_parts(c)
        c.call("contact.set", between=["Hücre A", "Bariyer AB"], resistance={"value": 1e-4, "unit": "m2K/W"})
        reply = c.call("contact.set", between=["Bariyer AB", "Hücre B"], resistance={"value": 2e-4, "unit": "m2K/W"})
        # Hücre A has one contact, Bariyer AB two: Hücre A carries 1e-4. Then
        # Bariyer AB cannot carry 2e-4 (its other contact says 1e-4): Hücre B
        # carries it, and a part's one value acts on every contact it has, so
        # Hücre B / Bariyer BC takes 2e-4 too (g4domain l.3699-3736)
        acting = {tuple(sorted(e["between"])): e for e in rows(reply, "contacts")[0]["contacts"]}
        self.assertEqual(acting[("Bariyer AB", "Hücre A")]["carried_by"], "Hücre A")
        self.assertEqual(acting[("Bariyer AB", "Hücre B")]["carried_by"], "Hücre B")
        follows = acting[("Bariyer BC", "Hücre B")]
        self.assertAlmostEqual(follows["resistance"]["value"], 2e-4)
        self.assertEqual(follows["line"]["key"], "contact.line.follows")
        self.assertIsNone(acting[("Bariyer BC", "Hücre C")]["resistance"])
        self.assertEqual([n["key"] for n in reply.get("notes", [])], ["contact.resistance.also"])
        heat = {tuple(d.where): d.params.get("gap_conductance") for d in c.service.session.study.domains
                if d.capability == "heat"}
        self.assertAlmostEqual(heat[("Hücre A",)], 1e4)          # 1 / 1e-4 m2K/W
        self.assertAlmostEqual(heat[("Hücre B",)], 5e3)          # 1 / 2e-4 m2K/W
        # the same statement made in the other order gives the same carriers
        c2 = support.Client()
        story_b_parts(c2)
        c2.call("contact.set", between=["Bariyer AB", "Hücre B"], resistance={"value": 2e-4, "unit": "m2K/W"})
        c2.call("contact.set", between=["Hücre A", "Bariyer AB"], resistance={"value": 1e-4, "unit": "m2K/W"})
        heat2 = {tuple(d.where): d.params.get("gap_conductance") for d in c2.service.session.study.domains
                 if d.capability == "heat"}
        self.assertEqual(heat, heat2)

    def test_two_values_one_part_cannot_take_are_refused_and_per_part_offered(self):
        c = support.Client()
        story_b_parts(c)
        c.call("contact.set", between=["Hücre A", "Bariyer AB"], resistance={"value": 1e-4, "unit": "m2K/W"})
        c.call("contact.set", between=["Bariyer AB", "Hücre B"], resistance={"value": 2e-4, "unit": "m2K/W"})
        c.call("contact.set", between=["Bariyer BC", "Hücre C"], resistance={"value": 4e-4, "unit": "m2K/W"})
        reply = c.call("contact.set", between=["Hücre B", "Bariyer BC"], resistance={"value": 5e-4, "unit": "m2K/W"})
        self.assertEqual(reply["refused"]["text"]["key"], "contact.resistance.cannot_differ")
        card = c.call("thought.card", card="system", open={"row": "contacts"})["card"]
        sections = rows({"card": card}, "contacts")[0]["form"]["sections"]
        per_part = next(s for s in sections if s["id"] == "per_part")
        self.assertIn("part:Hücre B", [f["id"] for f in per_part["fields"]])
        reply = c.call("contact.set", part="Bariyer AB", resistance={"value": 3e-4, "unit": "m2K/W"})
        self.assertNotIn("refused", reply)
        acting = {tuple(sorted(e["between"])): e for e in rows(reply, "contacts")[0]["contacts"]}
        self.assertAlmostEqual(acting[("Bariyer AB", "Hücre A")]["resistance"]["value"], 3e-4)
        self.assertAlmostEqual(acting[("Bariyer AB", "Hücre B")]["resistance"]["value"], 3e-4)


class S1OffersAreTruthful(unittest.TestCase):
    def test_a_heat_loss_beside_a_held_face_is_not_offered(self):
        c = support.Client()
        tube(c)
        e1 = last_effect(c.call("effect.add", kind="held"), "held")
        c.call("effect.set", effect=e1, amounts={"temperature": {"value": 300, "unit": "C"}},
               where={"part": "Tube", "face": "inner"})
        add = {a["id"]: a for a in c.call("thought.card", card="effects")["card"]["add"]}
        self.assertFalse(add["effect:heat_loss"]["available"])
        self.assertEqual(add["effect:heat_loss"]["why_not"]["key"], "effects.loss.not_on_profile.offer")
        self.assertFalse(add["effect:held"]["available"])             # one per part, already there
        self.assertTrue(add["effect:fluid_cooling"]["available"])     # the way the core computes a face loss

    def test_a_heat_loss_beside_a_contact_resistance_is_not_offered(self):
        c = support.Client()
        story_b_parts(c)
        c.call("contact.set", between=["Hücre A", "Bariyer AB"], resistance={"value": 1e-4, "unit": "m2K/W"})
        add = {a["id"]: a for a in c.call("thought.card", card="effects")["card"]["add"]}
        self.assertFalse(add["effect:heat_loss"]["available"])


class S3TheProposalLooksWhereTheEffectsAct(unittest.TestCase):
    def test_proposed_on_the_heated_cell(self):
        c = support.Client()
        story_b_parts(c)
        e1 = last_effect(c.call("effect.add", kind="heating", parts=["Hücre B"]), "heating")
        c.call("effect.set", effect=e1, amounts={"power": {"value": 500, "unit": "W"}})
        goals = rows(c.call("thought.card", card="question"), "goal")
        self.assertEqual([g["goal"]["where"] for g in goals], [["Hücre B"]])


class S5NewPartsLeanOnTheLast(unittest.TestCase):
    def test_a_second_box_rests_on_the_first_and_overlap_is_said(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="A", size={"x": 10, "y": 10, "z": 10}, unit="cm")
        reply = c.call("part.add", shape="box", name="B", size={"x": 4, "y": 10, "z": 10}, unit="cm")
        self.assertIn("part.place.default", [n["key"] for n in reply.get("notes", [])])
        body = next(b for b in c.call("geometry.scene")["bodies"] if b["name"] == "B")
        # A spans x -5..5 cm; B (4 cm) on A's +x face: centre 5 + 2 = 7 cm
        self.assertAlmostEqual(body["centre_m"][0], 0.07)
        c.call("part.edit", part="B", changes={"position": {"x": 0, "y": 0, "z": 0}})
        card = c.call("thought.card", card="system")["card"]
        self.assertEqual([f["id"] for f in card["findings"]], ["overlap:A|B"])
        self.assertEqual(rows({"card": card}, "part")[0]["overlaps"], ["B"])
        found = [f["id"] for f in c.call("study.checkup")["findings"]]
        self.assertIn("overlap:A|B", found)


class S7S8S10ModelCardSaysWhatIsTrue(unittest.TestCase):
    def test_no_heating_row_without_a_heating(self):
        c = support.Client()
        tube(c)
        e1 = last_effect(c.call("effect.add", kind="held"), "held")
        c.call("effect.set", effect=e1, amounts={"temperature": {"value": 300, "unit": "C"}},
               where={"part": "Tube", "face": "inner"})
        e2 = last_effect(c.call("effect.add", kind="fluid_cooling"), "fluid_cooling")
        c.call("effect.set", effect=e2, amounts={"inlet": {"value": 20, "unit": "C"}, "flow": {"value": 0.05, "unit": "kg/s"},
                                                 "h": {"value": 10, "unit": "W/m2/K"}},
               where={"part": "Tube", "face": "outer"})
        c.call("goal.add", quantity="temperature")
        card = c.call("thought.card", card="model")["card"]
        self.assertEqual([r.get("capability") for r in rows({"card": card}, "solver")], ["heat"])
        self.assertIsNone(card["chain"])
        self.assertNotIn("model.limits.heat_load.profile", keys(card["contract"]["will_not_say"]))

    def test_the_mesh_level_over_many_parts_says_what_is_true(self):
        c = support.Client()
        story_b_parts(c)
        e1 = last_effect(c.call("effect.add", kind="heating", parts=["Hücre B"]), "heating")
        c.call("effect.set", effect=e1, amounts={"power": {"value": 500, "unit": "W"}})
        c.call("goal.add", quantity="temperature")
        card = c.call("thought.card", card="model")["card"]
        heat = rows({"card": card}, "solver")[0]["id"]
        card = c.call("thought.card", card="model", open={"row": heat, "section": "level"})["card"]
        level = next(lv for s in rows({"card": card}, "solver")[0]["form"]["sections"] if s["id"] == "level"
                     for lv in s["levels"] if lv["id"] == "engine/meshfem")
        self.assertFalse(level["available"])
        self.assertNotIn("open the row of one part", level["why_not"]["text"])

    def test_krusty_verdict_count_and_the_kinetics_sentence(self):
        c = support.Client()
        c.call("study.open", path=os.path.join(ENGINES, "krusty_free_run_study.json"))
        card = c.call("thought.card", card="model")["card"]
        solvers = rows({"card": card}, "solver")
        meshfem = [r for r in solvers if r.get("engine") == "meshfem"]
        if meshfem and not meshfem[0]["runs_here"]:
            self.assertNotIn("model.verdict.goal_zero", keys([x["text"] for x in card["verdict"]["reasons"]]))
        if card.get("loops") and len(solvers) > len(card["loops"][0]["members"]):
            self.assertEqual(card["note"]["key"], "model.note.loop.of")
            self.assertEqual(card["note"]["args"]["count"], len(solvers))
        kinetics = [r for r in solvers if r.get("real") == "neutronics.point_kinetics"]
        self.assertEqual(kinetics[0]["note"]["key"], "model.row.note.kinetics_table")


class S11S12ShippedStudies(unittest.TestCase):
    def test_a_solved_fuel_is_no_editable_held_effect(self):
        c = support.Client()
        c.call("study.open", path=os.path.join(SHIP, "28_coupled_pin.json"))
        effects = c.call("thought.card", card="effects")["card"]
        held = [r for r in rows({"card": effects}, "effect") if r["effect"]["kind"] == "held"]
        for r in held:
            if "Fuel" in r["highlight"]["parts"]:
                self.assertFalse(r["can_remove"])
                self.assertFalse(r["editable"])
                self.assertEqual(r["line"]["key"], "effects.held.for_solver")
                refused = c.call("effect.remove", effect=r["effect"]["id"])
                self.assertEqual(refused["refused"]["text"]["key"], "effects.read_only")
        system = {r["id"]: r for r in rows(c.call("thought.card", card="system"), "part")}
        if "part:Fuel" in system and held:
            self.assertFalse(system["part:Fuel"]["line"]["key"].endswith(".held"))

    def test_a_reactor_is_not_said_unheated(self):
        c = support.Client()
        c.call("study.open", path=os.path.join(ENGINES, "krusty_free_run_study.json"))
        card = c.call("thought.card", card="effects")["card"]
        said = keys([a["text"] for a in card["assumptions"]])
        heated = rows({"card": card}, "from_model")
        if heated:
            self.assertNotIn("effects.assume.nothing", said)
            self.assertFalse(heated[0]["can_remove"])

    def test_stand_ins_cost_nothing_and_a_found_value_is_not_untouched(self):
        c = support.Client()
        c.call("study.open", path=os.path.join(ENGINES, "coupled_study.json"))
        card = c.call("thought.card", card="model")["card"]
        self.assertEqual(card["contract"]["cost"]["args"]["slowest_id"], "free")
        import g4study
        study = c.service.session.study
        goal = study.goals[0]
        answer = {"bodies": [{"body": "x", "max": 90.9091, "min": 90.9091, "final": 90.9091}]}
        with core.core_call():
            flat = results._flat(goal, answer, None, study)
        self.assertEqual(flat["flat_words"]["key"], "result.flat.settled")
        self.assertIsInstance(study, g4study.Study)


class S13S14Goals(unittest.TestCase):
    def test_a_goal_over_two_one_value_parts_is_split_and_its_limit_said(self):
        c = support.Client()
        story_b_parts(c)
        e1 = last_effect(c.call("effect.add", kind="heating", parts=["Hücre B"]), "heating")
        c.call("effect.set", effect=e1, amounts={"power": {"value": 500, "unit": "W"}})
        reply = c.call("goal.add", quantity="temperature")
        g = rows(reply, "goal")[-1]["goal"]["id"]
        reply = c.call("goal.set", goal=g, where=["Hücre A", "Hücre C"],
                       limit={"sense": "not_above", "value": 80, "unit": "C"})
        self.assertIn("goal.split", [n["key"] for n in reply.get("notes", [])])
        goals = rows(reply, "goal")
        self.assertEqual([x["goal"]["where"] for x in goals][-2:], [["Hücre A"], ["Hücre C"]])
        self.assertEqual(goals[-1]["said"]["key"], "goal.split")
        limit = goals[-1]["pills"][0]["text"]
        self.assertEqual(limit["key"], "goal.limit.not_above")
        self.assertTrue(limit["text"].startswith("at most 80"))


class S15S16S17Effects(unittest.TestCase):
    def test_will_not_say_only_what_is_used(self):
        c = support.Client()
        story_b_parts(c)
        e2 = last_effect(c.call("effect.add", kind="heat_loss", parts=["Hücre A", "Hücre B", "Hücre C"]), "heat_loss")
        c.call("effect.set", effect=e2, amounts={"surroundings": {"value": 25, "unit": "C"},
                                                 "h": {"value": 12, "unit": "W/m2/K"}})
        c.call("goal.add", quantity="temperature")
        said = keys(c.call("thought.card", card="model")["card"]["contract"]["will_not_say"])
        self.assertNotIn("model.limits.radiative_exchange.gray_ambient", said)
        self.assertIn("model.limits.heat_loss.convection", said)

    def test_a_loss_and_a_whole_part_fluid_are_not_counted_twice(self):
        c = support.Client()
        c.call("study.new")
        steel_box(c)
        e1 = last_effect(c.call("effect.add", kind="heat_loss"), "heat_loss")
        c.call("effect.set", effect=e1, amounts={"surroundings": {"value": 25, "unit": "C"},
                                                 "h": {"value": 12, "unit": "W/m2/K"}})
        add = {a["id"]: a for a in c.call("thought.card", card="effects")["card"]["add"]}
        self.assertFalse(add["effect:fluid_cooling"]["available"])
        self.assertEqual(add["effect:fluid_cooling"]["why_not"]["key"], "effects.refusal.loss_and_fluid")
        # the loss on one face (100 cm2) instead: the fluid takes the other five, 600 - 100 = 500 cm2
        c.call("effect.set", effect=e1, where={"part": "Blok", "face": "z+"})
        e2 = last_effect(c.call("effect.add", kind="fluid_cooling"), "fluid_cooling")
        c.call("effect.set", effect=e2, amounts={"inlet": {"value": 20, "unit": "C"}, "flow": {"value": 0.02, "unit": "kg/s"},
                                                 "h": {"value": 500, "unit": "W/m2/K"}})
        areas = {d.method: d.params.get("area") for d in c.service.session.study.domains
                 if d.capability in ("convection", "radiative_exchange")}
        self.assertAlmostEqual(areas["gray_ambient"], 0.01)
        self.assertAlmostEqual(areas["correlation"], 0.05)

    def test_two_heaters_show_what_the_part_receives(self):
        c = support.Client()
        two_heaters(c)
        c.call("study.set_kind", duration={"value": 30, "unit": "min"})
        card = c.call("thought.card", card="effects")["card"]
        combined = card["combined"]
        self.assertEqual(len(combined), 1)
        # 100 W for 120 s + 50 W for 1800 s = 12 kJ + 90 kJ = 102 kJ; at most 150 W
        self.assertAlmostEqual(combined[0]["total"]["value"], 102000.0, delta=1.0)
        self.assertAlmostEqual(combined[0]["peak"]["value"], 150.0)
        self.assertEqual(combined[0]["line"]["key"], "effects.combined.line")


class S18S19Materials(unittest.TestCase):
    def test_a_substance_by_its_name_and_a_mix_said_as_an_estimate(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="Cell", size={"x": 6, "y": 12, "z": 15}, unit="cm")
        reply = c.call("part.material", parts=["Cell"], choice={
            "source": "custom", "components": [["graphite", 50], ["LiCoO2", 50]], "basis": "mass", "density": 2.5})
        self.assertNotIn("refused", reply)
        reply = c.call("part.material", parts=["Cell"], choice={
            "source": "custom", "components": [["grafit", 50], ["LiCoO2", 50]], "basis": "mass", "density": 2.5})
        self.assertEqual(reply["refused"]["text"]["key"], "matter.mix.unknown_substance")
        card = c.call("thought.card", card="system", open={"row": "part:Cell"})["card"]
        material = next(s for s in rows({"card": card}, "part")[0]["form"]["sections"] if s["id"] == "material")
        k = next(p for p in material["properties"] if p["name"] == "conductivity")
        self.assertTrue(k["estimate"])
        self.assertFalse(k["back_to_catalogue"])
        self.assertEqual(k["shown"]["value"], float(f"{k['value']:.3g}"))
        self.assertEqual(material["info"][0]["key"], "part.properties.line.estimate")

    def test_the_one_temperature_row_shows_how_heat_passes(self):
        c = support.Client()
        c.call("study.new")
        steel_box(c, "A", 0)
        steel_box(c, "B", 10)
        e1 = last_effect(c.call("effect.add", kind="heating", parts=["A"]), "heating")
        c.call("effect.set", effect=e1, amounts={"power": {"value": 100, "unit": "W"}})
        c.call("goal.add", quantity="temperature")
        card = c.call("thought.card", card="model")["card"]
        heat = rows({"card": card}, "solver")[0]
        lead = next(l for l in heat["lead_inputs"] if l["name"] == "contact_conductance")
        k = next(p["value"] for p in c.call("matter.properties", body="A")["properties"]
                 if p["name"] == "conductivity")
        # two 10 cm cubes face to face: A = 0.01 m2; each cube's volume over
        # outer area 0.001 / 0.06 = 1/60 m, so the conduction length d = 1/60 m;
        # G = A / (d/2/k + d/2/k) = 0.01 k * 60 = 0.6 k W/K (9.72 W/K for k 16.2)
        self.assertAlmostEqual(lead["per_contact"][0]["value"], 0.6 * k, places=9)
        self.assertFalse(lead["editable"])


if __name__ == "__main__":
    unittest.main()
