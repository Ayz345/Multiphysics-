"""
Reviewer's repro, stage 7b review 19: track L's C3, round 2 (9f4ba89).

    python tests/repro_stage7b_review19.py

Each test states what should hold; on 9f4ba89 each FAILS. No model, no
solver, no window: g4autofill.own_limit on sentences a person writes.

  Y5  a negation by "no", "nothing", "none", "neither" ("No part of the wall
      should exceed 400 K", "Under no circumstances should ...") is no
      negation to the rule: the sentence reads as a plain requirement and
      its sense is turned round - not_below 400 K for a cap, not_above for
      "At no point should the wall drop below 300 K";
  Y6  a sentence opening with a conditional "When ..., " or "Where ..., "
      is refused as "a question, not a requirement".
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4autofill     # noqa: E402

CAPS = ("No part of the wall should exceed 400 K.",
        "Nothing in the wall should go above 400 K.",
        "None of the wall should exceed 400 K.",
        "Under no circumstances should the wall exceed 400 K.",
        "Neither face should exceed 400 K.")
FLOOR = "At no point should the wall drop below 300 K."
CONDITIONALS = ("When the pump stops, the wall must stay below 400 K.",
                "Where the coolant enters, the wall must stay below 400 K.")


def read(sentence):
    return g4autofill.own_limit(sentence, sentence, "temperature") or {}


class Negations(unittest.TestCase):

    def test_y5_a_no_or_nothing_does_not_turn_the_limit_round(self):
        for sentence in CAPS:
            with self.subTest(sentence):
                got = read(sentence)
                print(f"Y5 {sentence!r}: {got.get('sense')!r} {got.get('why')!r}")
                self.assertNotEqual(got.get("sense"), "not_below",
                                    "a cap read as a floor: the limit is turned round")
        got = read(FLOOR)
        print(f"Y5 {FLOOR!r}: {got.get('sense')!r} {got.get('why')!r}")
        self.assertNotEqual(got.get("sense"), "not_above",
                            "a floor read as a cap: the limit is turned round")


class Conditionals(unittest.TestCase):

    def test_y6_a_conditional_opening_is_no_question(self):
        for sentence in CONDITIONALS:
            with self.subTest(sentence):
                got = read(sentence)
                print(f"Y6 {sentence!r}: {got.get('sense')!r} {got.get('why')!r}")
                self.assertNotIn("a question", got.get("why") or "",
                                 "a requirement under a condition is called a question")


if __name__ == "__main__":
    print("THE C3 ROUND-2 FINDINGS (review 19)")
    unittest.main(verbosity=1)
