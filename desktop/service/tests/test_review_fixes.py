"""The outside review of the real-window walk against the mockups (S1-S12): keyed load notes and
typical values, a proposed first goal, number and curve for a study over
time, a one-solver line that recommends only what is offered, short row
names, assumptions only where they bear on the question, the instant cost
line, the short fenced sentence, CalculiX as an outside program, study kinds
by their id, the limit bar's start."""

import os
import sys
import unittest

import support

sys.path.insert(0, os.path.join(support.SERVICE, "tools"))
import thought_stories  # noqa: E402


def row(reply, rid):
    return [r for r in reply["card"]["rows"] if r["id"] == rid][0]


def box(c, effect=True):
    c.call("study.new")
    c.call("part.add", shape="box", name="Kutu 1", material={"source": "library", "name": "316 stainless steel"})
    if effect:
        e = c.call("effect.add", kind="heating")["card"]["open"]["row"].split(":", 1)[1]
        c.call("effect.set", effect=e, amounts={"power": {"value": 100, "unit": "W"}})
        return e
    return None


class S1LoadWords(unittest.TestCase):
    def test_note_and_typical_values_are_keyed(self):
        c = support.Client()
        box(c, effect=False)
        reply = c.call("effect.add", kind="heating")
        amount = row(reply, reply["card"]["open"]["row"])["form"]["sections"][0]["fields"][0]
        self.assertEqual(amount["hint"]["key"], "effect.note.heat_load")
        self.assertEqual([(t["label"]["key"], t["label"]["args"]["value"], t["label"]["args"]["value_unit"], t["value"])
                          for t in amount["typical"]],
                         [("effect.typical.heat_load.small", 100, "W", 100.0),
                          ("effect.typical.heat_load.kilowatt", 1, "kW", 1000.0)])
        current = c.call("effect.add", kind="current", parts=["Kutu 1"])
        field = row(current, current["card"]["open"]["row"])["form"]["sections"][0]["fields"][0]
        self.assertIsNone(field["hint"], "a kind with no keyed note sends none")
        self.assertNotIn("typical", field)


class S2S3ProposedGoal(unittest.TestCase):
    def test_a_new_studys_question_card_proposes_one_goal(self):
        c = support.Client()
        box(c)
        c.call("thought.stand", card="question")
        card = c.call("thought.card", card="question")["card"]
        goals = [r for r in card["rows"] if r["kind"] == "goal"]
        self.assertEqual(len(goals), 1)
        g = goals[0]
        self.assertTrue(g["assumed"])
        self.assertEqual(g["proposed"]["key"], "goal.proposed")
        self.assertEqual((g["goal"]["quantity"], g["goal"]["where"], g["goal"]["limit"]), ("temperature", ["Kutu 1"], None))
        self.assertEqual(g["goal"]["forms"], ["number", "over_time"], "a study over time: number and curve")
        changed = c.call("goal.set", goal=g["goal"]["id"], limit={"sense": "not_above", "value": 200, "unit": "C"})
        self.assertFalse(row(changed, g["id"]).get("assumed"))

    def test_removed_once_it_is_not_proposed_again_and_nothing_without_parts(self):
        c = support.Client()
        box(c)
        g = [r for r in c.call("thought.card", card="question")["card"]["rows"] if r["kind"] == "goal"][0]
        c.call("goal.drop", goal=g["goal"]["id"])
        again = c.call("thought.card", card="question")["card"]
        self.assertEqual([r for r in again["rows"] if r["kind"] == "goal"], [])
        empty = support.Client()
        empty.call("study.new")
        card = empty.call("thought.card", card="question")["card"]
        self.assertEqual([r for r in card["rows"] if r["kind"] == "goal"], [])
        self.assertIn("add_goal", [r["id"] for r in card["rows"]])

    def test_the_forms_follow_the_kind(self):
        c = support.Client()
        box(c)
        g = [r for r in c.call("thought.card", card="question")["card"]["rows"] if r["kind"] == "goal"][0]
        steady = c.call("study.set_kind", type="steady_state")
        self.assertEqual(row(steady, g["id"])["goal"]["forms"], ["number"])
        back = c.call("study.set_kind", type="transient")
        self.assertEqual(row(back, g["id"])["goal"]["forms"], ["number", "over_time"])
        held = c.call("study.get")["study"]["outputs"]
        self.assertEqual(held, [{"goal": g["goal"]["id"], "show": ["number", "over_time"]}], "the answer page reads these")


class S4S5S6S7ModelWords(unittest.TestCase):
    def model(self):
        c = support.Client()
        list(thought_stories.story_a(c))
        return c.call("thought.card", card="model")["card"]

    def test_the_one_solver_line_points_only_to_what_is_offered(self):
        card = self.model()
        heat = [r for r in card["rows"] if r["kind"] == "solver"][0]
        self.assertEqual(heat["limits"]["text"], "One number per part: it does not show differences inside the part.")
        self.assertEqual((heat["points_to"], heat["points_to_text"]["key"]), ("engine/meshfem", "model.points_to.mesh"))
        self.assertNotIn("model.limits.heat.lumped", [t.get("key") for t in card["contract"]["will_not_say"]])

    def test_short_row_names_with_the_sentence_as_summary(self):
        heat = [r for r in self.model()["rows"] if r["kind"] == "solver"][0]
        self.assertEqual((heat["name"]["text"], heat["summary"]["text"]), ("Heat", "How hot each part gets"))
        from mpservice import thought_texts
        for key, (en, tr) in thought_texts.T.items():
            if key.startswith("model.plain."):
                self.assertLessEqual(len(en.split()), 3, key)

    def test_rests_on_says_only_what_bears_on_the_question(self):
        card = self.model()
        keys = [t["key"] for t in card["contract"]["rests_on"]]
        self.assertNotIn("assumption.zero.dose_rate", keys)
        self.assertNotIn("model.assume.zero.dose_rate", keys)
        pressure = [t for t in card["contract"]["rests_on"] if t["key"] == "effects.assume.pressure"][0]
        self.assertEqual((pressure["args"]["pressure"], pressure["args"]["pressure_unit"]), (1, "atm"))
        self.assertNotIn("Ambient pressure", " ".join(t["text"] for t in card["contract"]["rests_on"]))

    def test_the_effects_card_folds_the_pressure_once_an_effect_exists(self):
        c = support.Client()
        box(c, effect=False)
        first = c.call("thought.card", card="effects")["card"]["assumptions"]
        self.assertEqual([a["id"] for a in first], ["nothing"])
        box(c)
        said = c.call("thought.card", card="effects")["card"]["assumptions"]
        self.assertNotIn("pressure", [a["id"] for a in said])

    def test_an_instant_run_finishes_at_once(self):
        cost = self.model()["contract"]["cost"]
        self.assertEqual((cost["key"], cost["text"]), ("C4.runs.instant.one", "One run; it finishes at once."))


class S9S10S11S12(unittest.TestCase):
    def test_levels_the_fenced_sentence_and_calculix(self):
        c = support.Client()
        list(thought_stories.story_a(c))
        card = c.call("thought.card", card="model")["card"]
        heat = [r for r in card["rows"] if r["kind"] == "solver"][0]["id"]
        opened = c.call("thought.card", card="model", open={"row": heat, "section": "level"})
        levels = {lv["id"]: lv for lv in row(opened, heat)["form"]["sections"][0]["levels"]}
        mesh = levels["engine/meshfem"]
        self.assertEqual(mesh["runs_here_why"]["text"], "On this machine: starting outside programs is turned off.")
        self.assertEqual(mesh["switch"]["label"]["text"], "Turn on")
        fem = levels["heat/fem"]
        self.assertEqual((fem["tier"], fem["cost"], fem["side"]["key"]), (None, None, "model.level.outside_program"))

    def test_study_kinds_by_their_id_and_the_limit_bars_start(self):
        c = support.Client()
        list(thought_stories.story_a(c))
        reply = c.call("thought.card", card="question", open={"row": "study", "section": "kind"})
        kinds = [t for f in row(reply, "study")["form"]["sections"][0]["families"] for t in f["types"]]
        self.assertTrue(all(t["real"] == t["id"] for t in kinds))
        g = [r for r in reply["card"]["rows"] if r["kind"] == "goal"][0]
        opened = c.call("thought.card", card="question", open={"row": g["id"]})
        fields = {f["id"]: f for f in row(opened, g["id"])["form"]["sections"][0]["fields"]}
        self.assertEqual(fields["limit"]["start"], {"value": 20, "unit": "C"})
        self.assertNotIn("suggestion_rule", fields["quantity"])


if __name__ == "__main__":
    unittest.main()
