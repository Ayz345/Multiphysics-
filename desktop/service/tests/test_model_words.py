"""The model card in the card's own words:
every line it prints is a keyed app text or a proper name or an id, the
core's English only under `core`; short names for the chain strip; keyed
lead inputs, limits, verdict reasons and note; the other settings as a
section; "+ Connect a solver" as a form; the folder's free space; a question
the model leaves open; a title cut at a word."""

import os
import sys
import unittest

import support

sys.path.insert(0, os.path.join(support.SERVICE, "tools"))
import thought_stories  # noqa: E402


from mpservice.modelcard import LIMIT_KEYS as KEYED_LIMITS  # noqa: E402


def model_cards():
    for build in (thought_stories.story_a, thought_stories.story_b, thought_stories.story_shipped,
                  thought_stories.story_question):
        for name, _story, _state, _request, reply in build(support.Client()):
            if "_4_" in name:
                yield name, reply["card"]


def printed(card):
    """Every Text the model card prints, with where it is."""
    yield "note", card["note"]
    for r in card["rows"] + card.get("pending", []):
        for key in ("name", "line", "refusal", "short", "limits"):
            if r.get(key):
                yield f"{r['id']}.{key}", r[key]
        for p in r.get("pills") or []:
            yield f"{r['id']}.pill", p["text"]
        for lead in r.get("lead_inputs") or []:
            yield f"{r['id']}.lead.{lead['name']}", lead["label"]
        for section in ((r.get("form") or {}).get("sections") or []):
            for level in section.get("levels") or []:
                for key in ("plain", "limits", "why_not"):
                    if key == "limits" and tuple(level["real"].split(".", 1)) not in KEYED_LIMITS:
                        continue        # another method keeps the catalogue's limits as fallback
                    if level.get(key):
                        yield f"{r['id']}.level.{level['id']}.{key}", level[key]
    contract = card.get("contract") or {}
    for key in ("answers", "rests_on", "will_not_say"):
        for i, text in enumerate(contract.get(key) or []):
            yield f"contract.{key}.{i}", text
    verdict = card.get("verdict") or {}
    if verdict:
        yield "verdict", verdict["text"]
        for reason in verdict["reasons"]:
            yield "verdict.reason", reason["text"]


class Keyed(unittest.TestCase):
    def test_everything_the_model_card_prints_is_keyed(self):
        seen = 0
        for name, card in model_cards():
            for where, text in printed(card):
                self.assertEqual(text.get("source"), "app", f"{name} {where}: {text.get('text')!r}")
                self.assertTrue(text.get("key"), f"{name} {where}")
                seen += 1
            for r in card["rows"]:
                if r["kind"] == "solver":
                    self.assertIsInstance(r["real"], str, name)
                    self.assertNotIn(" ", r["real"], f"{name}: real is an id or a proper name")
        self.assertGreater(seen, 100)

    def test_short_names_and_real_names(self):
        cards = dict(model_cards())
        krusty = {r["real"]: r for r in cards["thought_K_4_model_krusty.json"]["rows"] if r["kind"] == "solver"}
        self.assertEqual(krusty["neutronics.point_kinetics"]["short"]["key"], "model.short.neutronics.point_kinetics")
        self.assertEqual(krusty["neutronics.point_kinetics"]["core"]["label"]["source"], "core")
        self.assertEqual(krusty["OpenMC"]["short"]["text"], "OpenMC")
        self.assertEqual(krusty["meshfem"]["short"]["key"], "model.engine.meshfem")
        heat = [r for r in cards["thought_A_4_model.json"]["rows"] if r["kind"] == "solver"][0]
        self.assertEqual((heat["real"], heat["short"]["key"]), ("heat.lumped", "model.short.heat"))
        self.assertEqual(heat["limits"]["key"], "model.limits.heat.lumped")
        self.assertEqual(heat["points_to"], "engine/meshfem", "a lone box has no axis: the 3-D level is next")

    def test_lead_inputs_are_keyed(self):
        cards = dict(model_cards())
        reaction = [r for r in cards["thought_B_4_model_open_phenomenon.json"]["rows"]
                    if r.get("capability") == "combustion"][0]
        keys = [lead["label"]["key"] for lead in reaction["lead_inputs"]]
        self.assertEqual(keys, ["model.lead.combustion.global_rate.Ea", "model.lead.combustion.global_rate.heat_of_reaction",
                                "model.lead.combustion.global_rate.A", "model.lead.combustion.global_rate.fuel"])
        self.assertTrue(all(lead["core"]["label"]["source"] == "core" for lead in reaction["lead_inputs"]))

    def test_the_note_says_what_is_on_the_card(self):
        cards = dict(model_cards())
        self.assertEqual(cards["thought_A_4_model.json"]["note"]["key"], "model.note.one")
        self.assertEqual(cards["thought_P_4_model_pin.json"]["note"]["key"], "model.note.loop.other")
        self.assertEqual(cards["thought_P_4_model_pin.json"]["note"]["args"]["count"], 2)

    def test_the_verdict_reasons_and_the_contract(self):
        cards = dict(model_cards())
        pin = cards["thought_P_4_model_pin.json"]
        self.assertEqual([r["text"]["key"] for r in pin["verdict"]["reasons"]],
                         ["model.verdict.wsl", "model.verdict.fenced"])
        self.assertEqual(pin["verdict"]["reasons"][0]["text"]["args"]["solver"], "OpenMC")
        answers = pin["contract"]["answers"]
        self.assertEqual([a["args"]["how_key"] for a in answers],
                         ["model.reduce.volume_mean", "model.reduce.max", "model.reduce.probe"])
        self.assertEqual(answers[2]["args"]["how_args"]["x_unit"], "m")
        self.assertEqual(answers[0]["args"]["forms_keys"], ["model.contract.form.number"])
        a = cards["thought_A_4_model.json"]["contract"]
        # the effect named in the Effects card's words
        heating = [r for r in a["rests_on"] if r["key"].startswith("model.rests.effect")]
        self.assertEqual([r["args"]["effect_key"] for r in heating], ["effect.kind.heating"])
        # one solver: its limit is on its row, not again in "will not say" (review S4)
        self.assertNotIn("model.limits.heat.lumped", [t["key"] for t in a["will_not_say"]])

    def test_a_question_the_model_leaves_open(self):
        cards = dict(model_cards())
        q = cards["thought_Q_4_model_question.json"]
        self.assertEqual([p["id"] for p in q["pending"]], ["question:field:stress@Kutu"])
        self.assertEqual(q["open"]["row"], "question:field:stress@Kutu")
        self.assertEqual(q["needs"]["key"], "model.needs.question")
        self.assertEqual(q["verdict"]["reasons"][0]["text"]["key"], "model.needs.question")
        self.assertFalse(q["verdict"]["can_run"])


class Pieces(unittest.TestCase):
    def a(self):
        c = support.Client()
        list(thought_stories.story_a(c))
        return c

    def test_the_folder_chip_says_the_free_space(self):
        c = self.a()
        run = c.call("thought.card", card="model")["card"]["run"]
        self.assertEqual(run["folder"]["key"], "run.folder.chip")
        self.assertEqual(run["free"]["key"], "run.folder.free")
        self.assertEqual(run["free"]["args"]["free_unit"], "GB")
        self.assertGreater(run["disk"]["free_bytes"], 0)

    def test_the_other_settings_open_as_a_section(self):
        c = support.Client()
        list(thought_stories.story_b(c))
        card = c.call("thought.card", card="model")["card"]
        reaction = [r for r in card["rows"] if r.get("capability") == "combustion"][0]
        opened = c.call("thought.card", card="model", open={"row": reaction["id"], "section": "other"})["card"]
        row = [r for r in opened["rows"] if r["id"] == reaction["id"]][0]
        other = [s for s in row["form"]["sections"] if s["id"] == "other"][0]
        names = [f["id"] for f in other["fields"]]
        self.assertIn("oxidiser", names)
        self.assertNotIn("Ea", names, "a lead input is not among the others")
        self.assertEqual(len(names), reaction["other_settings"]["args"]["count"])
        self.assertEqual(opened["open"], {"row": reaction["id"], "section": "other"})

    def test_connect_a_solver_is_a_form_and_the_row_says_it_is_yours(self):
        c = self.a()
        card = c.call("thought.card", card="model")["card"]
        formula = [o for o in card["add"][1]["offered"] if o["id"] == "formula"][0]
        self.assertEqual(formula["method"], "solver.add")
        form = formula["form"]
        self.assertEqual([f["id"] for f in form["sections"][0]["fields"]],
                         ["engine", "usage", "produces", "needs", "formulas", "parts"])
        self.assertNotIn("geant4", [e["id"] for e in form["engines"]])
        openmc = [e for e in form["engines"] if e["id"] == "openmc"][0]
        mode = [m for m in openmc["modes"] if m["id"] == "per_step"][0]
        self.assertIn("heat_source", [q["id"] for q in mode["produces"]])
        table = [o for o in card["add"][1]["offered"] if o["id"] == "table"][0]
        self.assertIn("path", [f["id"] for f in table["form"]["sections"][0]["fields"]])
        reply = c.call("solver.add", kind="formula", engine="openmc", usage="per_step", produces=["heat_source"],
                       needs=["temperature"], formulas={"heat_source": "100.0"}, parts=["Kutu 1"])
        row = [r for r in reply["card"]["rows"] if r.get("engine") == "openmc"][0]
        self.assertEqual(row["stand_in"]["key"], "solver.stand_in.formula.yours")
        self.assertEqual(reply["card"]["open"]["row"], row["id"])


class Title(unittest.TestCase):
    def test_a_long_sentence_is_cut_at_a_word(self):
        from mpservice import flow
        self.assertEqual(flow.short_title("How hot?"), "How hot?")
        cut = flow.short_title("Does cell B run away, and does it drag its neighbours with it?")
        self.assertEqual(cut, "Does cell B run away, and does it drag its neighbours with…")
        self.assertLessEqual(len(cut), 60)
        c = support.Client()
        c.call("study.new")
        c.call("study.set_sentence", text="Does cell B run away, and does it drag its neighbours with it?")
        self.assertTrue(c.call("thought.flow")["title"]["text"].endswith("with…"))


if __name__ == "__main__":
    unittest.main()
