"""
Reviewer's repro, stage 7b review 18: track L's C3 merged on main (8db1366).

    python tests/repro_stage7b_review18.py

Each test states what should hold; on 8db1366 each FAILS. No model (a
scripted one, the shape tests/test_autofill_checks.py uses), no solver, no
window.

  Y1  a "not", "never" or "n't" anywhere earlier in the clause turns the
      comparison round: "The part that is not insulated must stay below
      400 K" is read and DRAFTED as not_below 400 K - the review quotes
      "must stay below 400 K" -> "not below 400 K" - and a wall at 500 K
      would pass it;
  Y2  the second-sentence rule takes another body's requirement: "The
      coolant next to the wall must stay above 300 K." drafts not_below 300 K
      onto the Wall's temperature goal.
"""

import copy
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4autofill     # noqa: E402
import g4gen          # noqa: E402
import g4molecule     # noqa: E402
import g4regions      # noqa: E402


def vessel():
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Coolant", "shape": "tube",
         "params": {"rmax": 150.0, "rmin": 0.0, "half_z": 200.0}, "unit": "cm",
         "material": "G4_WATER", "mother": "World",
         "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm"},
        {"name": "Wall", "shape": "tube",
         "params": {"rmax": 170.0, "rmin": 150.0, "half_z": 200.0},
         "unit": "cm", "material": "G4_STAINLESS-STEEL", "mother": "World",
         "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm"},
    ]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Coolant"].mixture = g4molecule.Mixture([("Water", 1.0)])
    spec.regions["Wall"].mixture = g4molecule.Mixture(
        [("Iron", 0.70), ("Chromium", 0.18), ("Nickel", 0.12)], basis="mass")
    return spec


class Scripted:
    def __init__(self, question):
        self.question = question

    def chat_json(self, messages, schema=None, cancel=None, log=None):
        prompt = messages[-1]["content"]
        if "THE CURRENT MODEL" in prompt and "operations" in prompt:
            return {"operations": []}
        if prompt.startswith("Work out what this request is actually asking"):
            return copy.deepcopy(self.question)
        if prompt.startswith("Work out what is being done"):
            return {"loads": [], "t_end_seconds": 3600, "t_end_note": ""}
        if "raised these questions" in prompt:
            return {"answers": []}
        return {"methods": []}


def drafted(text, evidence):
    goal = {"ask": evidence, "evidence": evidence, "quantity": "temperature",
            "where": ["Wall"]}
    model = Scripted({"title": "t", "study_type": "transient", "rigor": "design",
                      "goals": [goal]})
    draft = g4autofill.Planner(model, vessel()).run(text)
    return next((g for g in draft.goals if g.quantity == "temperature"), None)


class Sense(unittest.TestCase):

    def test_y1_a_not_elsewhere_in_the_clause_does_not_turn_below_round(self):
        for sentence in ("The part that is not insulated must stay below 400 K.",
                         "The wall must not only stay below 400 K but also stay dry.",
                         "A wall that has never been tested must stay below 400 K.",
                         "If the pump does not run the wall must stay below 400 K.",
                         "The wall that can't be cooled must stay below 400 K."):
            with self.subTest(sentence):
                read = g4autofill.own_limit(sentence, sentence, "temperature")
                print(f"Y1 own_limit {sentence!r}: {read and read.get('sense')}")
                self.assertNotEqual(read and read.get("sense"), "not_below",
                                    "'must stay below 400 K' read as a floor")
        text = "The part of the wall that is not insulated must stay below 400 K."
        goal = drafted(text, text.rstrip("."))
        print(f"Y1 drafted: {goal and goal.limit}")
        self.assertNotEqual((goal.limit or {}).get("sense"), "not_below",
                            "the inverted limit is drafted onto the goal")


class Body(unittest.TestCase):

    def test_y2_another_bodys_requirement_is_not_this_goals(self):
        for text in ("The coolant next to the wall must stay above 300 K. "
                     "How hot does the wall get?",
                     "Keep the coolant under 360 K so the wall survives. "
                     "How hot does the wall get?"):
            with self.subTest(text):
                goal = drafted(text, "How hot does the wall get")
                print(f"Y2 {text!r}: {goal and goal.limit}")
                self.assertIsNone(goal.limit, "the coolant's requirement is drafted "
                                              "onto the wall's goal")


if __name__ == "__main__":
    print("THE C3 MERGE'S ROUND-1 FINDINGS (review 18)")
    unittest.main(verbosity=1)
