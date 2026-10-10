"""
Reviewer's repro, stage 7b review 16: M1c, round 1 (b1c5bd3).

    python tests/repro_stage7b_review16.py

The test states what should hold; on b1c5bd3 it FAILS. No solver, no window.

  W1  a version-1 saved run's bare share goal loses its NUMBER, not only its
      judgment: `g4reduce.of_goal(goal, run)` for a run that recorded no
      limits (`recorded_limits` None) gives the bare "fraction_above", so
      `goal_signal` / `goal_account` cannot name the share's signal the run
      recorded under its level. Measured on the slab (its goal made a bare
      share): saved by 7b41c2b (v1), read by 7b41c2b -> 0.7206 at the end;
      read by b1c5bd3 -> goal_signal None, goal_account [] - the signal
      `reduce_temperature_fraction_above_Slab_....out` is in the record.
"""

import json
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4reduce       # noqa: E402
import g4study        # noqa: E402

SLAB = os.path.join(ROOT, "examples", "engines", "slab_too_hot_study.json")


class SavedShare(unittest.TestCase):

    def test_w1_a_v1_runs_share_is_named_at_the_level_it_was_wired(self):
        with open(SLAB, encoding="utf-8") as f:
            data = json.load(f)
        goal_data = dict(next(g for g in data["goals"] if g.get("against")))
        goal_data["reduce"] = "fraction_above"
        goal = g4study.Goal.from_dict(goal_data)
        live = g4reduce.of_goal(goal)
        v1 = g4reduce.of_goal(goal, types.SimpleNamespace(recorded_limits=None))
        print(f"W1: live/compile {live!r}; a v1 saved run {v1!r}")
        self.assertNotEqual(live, "fraction_above", "the probe's premise: the compile "
                                                    "names a level")
        self.assertEqual(v1, live, "a version-1 saved run's bare share is read without "
                                   "the level it was wired at, so its number is not found")


if __name__ == "__main__":
    print("THE M1c ROUND-1 FINDING (review 16)")
    unittest.main(verbosity=1)
