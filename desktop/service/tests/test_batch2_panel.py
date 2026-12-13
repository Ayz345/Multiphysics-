"""Batch 2 (panel + cards, 2 Dec): where the live service did not match the
contract, as the assistant panel and the cards' engineers found it."""

import json
import os
import unittest

import support
from mpservice import core, results, thought

ENGINES = os.path.join(support.CORE, "examples", "engines")
SHIP = os.path.join(support.CORE, "studies")
STEEL = {"source": "library", "name": "316 stainless steel"}


def rows(reply, kind=None):
    return [r for r in reply["card"]["rows"] if kind is None or r["kind"] == kind]


def last_effect(reply, kind):
    return [r for r in reply["card"]["rows"] if (r.get("effect") or {}).get("kind") == kind][-1]["effect"]["id"]


def turn(c):
    """A turn the way the panel plays it: a placeholder part, a snapshot,
    proposed edits, a question."""
    c.call("study.new")
    c.call("part.add", shape="box", name="Box 1")
    sid = c.call("study.snapshot", label="turn")["id"]
    c.call("part.remove", part="Box 1", source="proposed")
    c.call("part.add", shape="box", name="A", size={"x": 10, "y": 10, "z": 10}, unit="cm", material=STEEL,
           source="proposed")
    c.call("part.add", shape="box", name="B", place={"against": "A", "face": "x+"}, material=STEEL,
           source="proposed")
    e1 = last_effect(c.call("effect.add", kind="heating", parts=["A"], source="proposed"), "heating")
    c.call("effect.set", effect=e1, amounts={"power": {"value": 100, "unit": "W"}}, source="proposed")
    e2 = last_effect(c.call("effect.add", kind="heat_loss", parts=["A", "B"], source="proposed"), "heat_loss")
    c.call("goal.add", quantity="temperature", source="proposed")
    return sid, e1, e2


class Panel(unittest.TestCase):
    def test_1_a_waiting_part_is_flagged_on_the_stage(self):
        c = support.Client()
        sid, e1, e2 = turn(c)
        c.call("assistant.ask", questions=[{"fields": ["part:B/size", "part:B/material"], "prompt": "B?"}])
        body = next(b for b in c.call("geometry.scene")["bodies"] if b["name"] == "B")
        self.assertTrue(body["waiting"])
        self.assertEqual(body["waiting_fields"], ["size", "material"])
        other = next(b for b in c.call("geometry.scene")["bodies"] if b["name"] == "A")
        self.assertFalse(other["waiting"])

    def test_2_the_placement_is_a_field_and_a_line(self):
        c = support.Client()
        turn(c)
        card = c.call("thought.card", card="system", open={"row": "part:B"})
        row = next(r for r in rows(card, "part") if r["id"] == "part:B")
        self.assertEqual(row["place"], {"against": "A", "face": "x+"})
        self.assertEqual(row["place_line"]["key"], "part.place.leans")
        place = next(s for s in row["form"]["sections"] if s["id"] == "place")
        field = next(f for f in place["fields"] if f["id"] == "place")
        self.assertEqual(field["value"], {"against": "A", "face": "x+"})
        self.assertEqual(field["display"]["args"]["against"], "A")

    def test_3_effect_fields_are_askable_and_answered_per_field(self):
        c = support.Client()
        sid, e1, e2 = turn(c)
        out = c.call("assistant.ask", questions=[
            {"fields": [f"effect:{e2}/h"], "prompt": "h?"},
            {"fields": [f"effect:{e1}/power", "part:B/nope"], "prompt": "power?"}])
        asked = [p for q in out["questions"] for p in q["fields"]]
        self.assertEqual(asked, [f"effect:{e2}/h", f"effect:{e1}/power"])
        self.assertEqual([r["field"] for r in out["refused"]], ["part:B/nope"])
        self.assertEqual(out["refused"][0]["text"]["key"], "assistant.ask.unknown_field")
        self.assertEqual(out["questions"][0]["unit"], "W/m2/K")
        self.assertEqual(c.service.session.sources[f"effect:{e2}/h"], "waiting")

    def test_4_a_proposed_value_is_said_with_its_unit_and_keyed_name(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="A", size={"x": 10, "y": 10, "z": 10}, unit="cm", material=STEEL)
        c.call("part.edit", part="A", changes={"temperature": {"value": 25, "unit": "C"}}, source="proposed")
        row = rows(c.call("thought.card", card="system"), "part")[0]
        mark = row["marks"]["text"]
        self.assertEqual(mark["key"], "assistant.mark.proposed.value")
        self.assertAlmostEqual(mark["args"]["value"], 25.0)
        self.assertEqual(mark["args"]["value_unit"], "C")
        self.assertEqual(mark["args"]["field_key"], "part.field.start")
        found = c.call("study.checkup")["findings"]
        proposal = next(f for f in found if f["id"].startswith("proposal:temperature"))
        self.assertEqual(proposal["text"]["args"]["field_key"], "part.field.start")
        self.assertNotIn("temperature", proposal["text"]["text"].split(" ")[0])

    def test_5_one_search_name_and_a_size_asked_by_its_dimension(self):
        c = support.Client()
        turn(c)
        card = c.call("thought.card", card="system", open={"row": "part:B"})
        row = next(r for r in rows(card, "part") if r["id"] == "part:B")
        material = next(f for s in row["form"]["sections"] for f in s["fields"] if f["id"] == "material")
        self.assertEqual((material["search"], material["search_kind"]), ("catalog.search", "material"))
        out = c.call("assistant.ask", questions=[{"fields": ["part:B/size.x"], "prompt": "thickness?"}])
        self.assertEqual(out["questions"][0]["dims"], ["x"])
        self.assertEqual(out["questions"][0]["kind"], "size")
        card = c.call("thought.card", card="system", open={"row": "part:B"})
        row = next(r for r in rows(card, "part") if r["id"] == "part:B")
        size = next(f for s in row["form"]["sections"] for f in s["fields"] if f["id"] == "size")
        self.assertEqual(size["waiting_dims"], ["x"])

    def test_6_the_turn_counts_what_a_person_would_name(self):
        c = support.Client()
        sid, e1, e2 = turn(c)
        summary = c.call("study.snapshot_summary", id=sid)
        # A and B added (Box 1, untouched, is no change), two effects, one goal
        self.assertEqual(summary["line"]["args"]["parts"], 2)
        self.assertEqual(summary["line"]["args"]["effects"], 2)
        self.assertEqual(summary["line"]["args"]["goals"], 1)
        self.assertTrue(summary["line"]["text"].startswith("2 parts, 2 effects, 1 goal"))
        self.assertEqual(summary["cards"]["system"]["placeholders"], ["part:Box 1"])
        self.assertNotIn("part:Box 1", [r for r in summary["cards"]["system"]["added"]])

    def test_7_one_finding_per_fact_with_names_sections_and_actions(self):
        c = support.Client()
        turn(c)
        c.call("assistant.ask", questions=[{"fields": ["part:B/material"], "prompt": "B?"}])
        found = c.call("study.checkup")["findings"]
        on_b = [f for f in found if f.get("row") == "part:B" and f["severity"] == "blocks"]
        self.assertEqual([f["id"] for f in on_b], ["waiting:part:B/material"])
        self.assertTrue(on_b[0]["text"]["text"].startswith("B: "))
        self.assertEqual(on_b[0]["section"], "material")
        for f in found:
            if f.get("row"):
                self.assertTrue(f.get("section"), f["id"])
                self.assertTrue(f.get("action"), f["id"])
            self.assertNotIn("part:", f["text"]["text"], f["id"])


class Cards(unittest.TestCase):
    def test_8_assumptions_agree_with_how_many_parts(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="A", size={"x": 10, "y": 10, "z": 10}, unit="cm", material=STEEL,
               position={"x": 0, "y": 0, "z": 0})
        e1 = last_effect(c.call("effect.add", kind="heating", parts=["A"]), "heating")
        c.call("effect.set", effect=e1, amounts={"power": {"value": 5, "unit": "W"}})
        said = c.call("thought.card", card="effects")["card"]["assumptions"]
        self.assertEqual(said[0]["text"]["key"], "effects.assume.insulated.one")
        self.assertIn(" is taken", said[0]["text"]["text"])
        c.call("part.add", shape="box", name="B", size={"x": 10, "y": 10, "z": 10}, unit="cm", material=STEEL,
               position={"x": 30, "y": 0, "z": 0})
        said = c.call("thought.card", card="effects")["card"]["assumptions"]
        self.assertEqual(said[0]["text"]["key"], "effects.assume.insulated.other")
        self.assertIn(" are taken", said[0]["text"]["text"])

    def test_9_the_form_pill_says_what_the_kind_gives(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="A", size={"x": 10, "y": 10, "z": 10}, unit="cm", material=STEEL)
        g = rows(c.call("goal.add", quantity="temperature"), "goal")[0]["goal"]["id"]
        c.call("goal.set", goal=g, forms=["number", "over_time"])
        c.call("study.set_kind", type="steady_state")
        card = c.call("thought.card", card="question", open={"row": f"goal:{g}"})
        goal = rows(card, "goal")[0]
        self.assertEqual(goal["pills"][1]["text"]["key"], "goal.form.pill.number")
        choices = {ch["id"]: ch for f in goal["form"]["sections"][0]["fields"] if f["id"] == "forms"
                   for ch in f["choices"]}
        self.assertFalse(choices["over_time"]["available"])
        self.assertEqual(choices["over_time"]["why_not"]["key"], "goal.form.no_clock")

    def test_10_trust_lines_only_where_they_mean_something(self):
        class Saved:
            balances, coupling, windows, noise = {}, [], {}, {}
            steps, rejected, t, wall_time, jacobian = 3, 0, [0, 1], 0.1, None
            stiff_warning = cancelled = False
            invalid_signals, withheld, messages, sweep_balances = set(), {}, [], []

            def coupling_effort(self):
                return 0, 0.0
        support.Client()            # the core on the path
        with core.core_call():
            items = {i["id"]: i for i in results.trust_strip(Saved())["items"]}
        self.assertFalse(items["coupling"]["shown"])
        self.assertFalse(items["noise"]["shown"])
        self.assertTrue(items["steps"]["shown"])

    def test_11_engine_settings_named_or_marked(self):
        c = support.Client()
        c.call("study.open", path=os.path.join(SHIP, "28_coupled_pin.json"), copy=True)
        card = c.call("thought.card", card="model")["card"]
        engine = next(r for r in rows({"card": card}, "solver") if r.get("engine") == "meshfem")
        card = c.call("thought.card", card="model", open={"row": engine["id"], "section": "solver"})["card"]
        engine = next(r for r in rows({"card": card}, "solver") if r["id"] == engine["id"])
        fields = {f["id"]: f for s in engine["form"]["sections"] for f in s["fields"]}
        self.assertEqual(fields["mesh_size"]["label"]["key"], "model.engine.setting.mesh_size")
        self.assertEqual(fields["mesh_size"]["unit"], "m")
        self.assertEqual(fields["workdir"]["label"]["key"], "model.engine.setting.workdir")
        for f in fields.values():
            if f["label"].get("key") is None:
                self.assertTrue(f.get("raw_id") or f["id"] in ("formulas", "needs", "path", "where"), f["id"])

    def test_12_words_not_ids(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="tube", name="Tube", size={"outer_diameter": 10, "inner_diameter": 8, "length": 50},
               unit="cm", material=STEEL)
        e = last_effect(c.call("effect.add", kind="held"), "held")
        reply = c.call("effect.set", effect=e, amounts={"temperature": {"value": 300, "unit": "C"}},
                       where={"part": "Tube", "face": "inner"}, open={"row": f"effect:{e}", "section": "where"})
        info = next(s for s in rows(reply, "effect")[0]["form"]["sections"] if s["id"] == "where")["info"]
        profile = next(t for t in info if t.get("key") == "effects.face.requires.profile")
        self.assertEqual(profile["args"]["axis_key"], "axis.radius")
        self.assertNotIn(" radius ", " " + profile["text"] + " ")
        self.assertIsNotNone(results.NODE.match("T1"))
        from mpservice import modelcard
        with core.core_call():
            offered = modelcard.phenomena_offered(c.service.session)
        for o in offered:
            if o["why_not"] and o["why_not"].get("key") == "model.add.nowhere":
                self.assertTrue(o["why_not"]["args"].get("rule_key", "").startswith("applies."), o["id"])

    def test_12_the_goal_line_under_the_number(self):
        support.Client()
        import g4study
        goal = g4study.Goal(quantity="temperature", where=["Hücre B"])
        line = results.goal_line_words(goal, 326.417904374, "K")
        self.assertEqual(line["key"], "result.goal.line")
        self.assertAlmostEqual(line["args"]["value"], 53.267904374, places=5)
        self.assertEqual(line["args"]["value_unit"], "C")
        self.assertTrue(line["text"].startswith("53.27 °C"))

    def test_12_vary_settings_in_the_cards_words(self):
        c = support.Client()
        c.call("study.open", path=os.path.join(SHIP, "06_battery_runaway.json"), copy=True)
        c.call("study.set_kind", type="map")
        with core.core_call():
            targets = thought.vary_targets(c.service.session)
        settings = [t["words"] for t in targets if t["words"].get("key") == "study.vary.setting"]
        self.assertTrue(settings)
        for words in settings:
            keyed = words["args"].get("setting_key") or words["args"].get("setting_args", {}).get("source") == "core"
            self.assertTrue(keyed, json.dumps(words)[:200])


class Starter(unittest.TestCase):
    """The Li-ion cell starter."""

    def test_found_by_the_words_a_person_uses_in_both_languages(self):
        c = support.Client()
        c.call("study.new")
        for q in ("cell", "battery", "Li-ion", "lithium-ion", "hücre", "batarya", "pil", "Li-iyon", "lityum iyon"):
            first = c.call("catalog.search", kind="material", query=q)["results"][0]
            self.assertEqual((first["id"], first["hint"]), ("starter:li_ion_cell_06", "starter"), q)
            self.assertEqual(first["note"]["key"], "starter.li_ion_cell.note")
        self.assertNotIn("starter:li_ion_cell_06",
                         [r["id"] for r in c.call("catalog.search", kind="material", query="steel")["results"]])

    def test_picked_it_is_the_recipe_of_study_06_with_no_numbers_and_density_waits(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="Cell", size={"x": 6, "y": 12, "z": 15}, unit="cm")
        reply = c.call("part.material", parts=["Cell"], choice={"source": "starter", "name": "starter:li_ion_cell_06"})
        self.assertNotIn("refused", reply)
        materials = c.call("study.get")["study"]["model"]["materials"]
        (name, entry), = materials.items()
        mix = entry["mixture"]
        # studies/06_battery_runaway.json l.262-297 (CellA): the same four, the same fractions, nothing stated
        with open(os.path.join(SHIP, "06_battery_runaway.json"), encoding="utf-8") as handle:
            cell = json.load(handle)["model"]["regions"]["CellA"]["mixture"]
        self.assertEqual([[n, round(v, 9)] for n, v in mix["components"]], cell["components"])
        self.assertEqual((mix["density"], mix["conductivity"], mix["specific_heat"]), (None, None, None))
        self.assertEqual(c.service.session.sources["part:Cell/density"], "waiting")
        found = {f["id"]: f for f in c.call("study.checkup")["findings"]}
        self.assertIn("waiting:part:Cell/density", found)
        self.assertEqual(found["waiting:part:Cell/density"]["section"], "material")
        self.assertTrue(any(k.startswith("estimate:") for k in found))
        # the density stated: it no longer waits; the estimate stays until k and cp are stated
        c.call("part.property", part="Cell", name="density", value=2.5)
        self.assertEqual(c.service.session.sources["part:Cell/density"], "stated")
        found = {f["id"] for f in c.call("study.checkup")["findings"]}
        self.assertNotIn("waiting:part:Cell/density", found)
        self.assertTrue(any(k.startswith("estimate:") for k in found))
        c.call("part.property", part="Cell", name="conductivity", value=1.0)
        c.call("part.property", part="Cell", name="specific_heat", value=1000.0)
        found = {f["id"] for f in c.call("study.checkup")["findings"]}
        self.assertFalse(any(k.startswith("estimate:") for k in found))

    def test_lityum_hucre_still_asks_with_the_starter_first(self):
        c = support.Client()
        out = c.call("assistant.check_material", text="Hücreler lityum hücre.", quote="lityum hücre")
        self.assertEqual(out["status"], "ask")
        self.assertEqual(out["candidates"][0], "starter:li_ion_cell_06")


class VaryWords(unittest.TestCase):
    def test_stories_and_shipped_scans_name_their_settings_in_keyed_words(self):
        import glob
        import sys
        sys.path.insert(0, os.path.join(support.SERVICE, "tools"))
        import thought_stories
        clients = []
        for story in (thought_stories.story_a, thought_stories.story_b):
            c = support.Client()
            list(story(c))
            c.call("study.set_kind", type="map")
            c.call("thought.card", card="model")
            clients.append(c)
        for path in glob.glob(os.path.join(SHIP, "*.json")) + glob.glob(os.path.join(ENGINES, "*_study.json")):
            with open(path, encoding="utf-8") as handle:
                if not json.load(handle).get("vary"):
                    continue
            c = support.Client()
            c.call("study.open", path=path, copy=True)
            clients.append(c)
        seen = 0
        for c in clients:
            with core.core_call():
                targets = thought.vary_targets(c.service.session)
            for t in targets:
                words = t["words"]
                if words.get("key") != "study.vary.setting":
                    continue
                seen += 1
                self.assertTrue(words["args"].get("setting_key"), t["target"])
                self.assertTrue(words["args"].get("value_key"), t["target"])
        self.assertGreater(seen, 20)


if __name__ == "__main__":
    unittest.main()
