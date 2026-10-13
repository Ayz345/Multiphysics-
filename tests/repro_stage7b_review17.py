"""
Reviewer's repro, stage 7b review 17: M1c, round 2 (65ef474).

    python tests/repro_stage7b_review17.py

The test states what should hold; on 65ef474 it FAILS. No solver, no window:
a stand-in for a version-2 saved run (its record's limits and its signals).

  X1  a version-2 saved run read against a goal that is not the run's (the
      open goal given a limit of yours) answers with the run's own share and
      calls its level "a level this run did not record" - the record holds
      it (the run's own goal of that share, 1700 K, catalogue). Measured on
      the slab saved by b1c5bd3 (keep/m1c2_not_the_runs.txt): the run's own
      goal reads "over 1700 K: 0.7206"; the goal with yours 400 K reads
      "over a level this run did not record: 0.7206".
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4reduce       # noqa: E402
import g4runfile      # noqa: E402
import g4study        # noqa: E402
import g4studytypes   # noqa: E402

SLAB = os.path.join(ROOT, "examples", "engines", "slab_too_hot_study.json")


class SavedRun:
    """What goal_signal / goal_account read of a saved run."""

    def __init__(self, data, recorded_limits):
        self.data = data
        self.t = [0.0, 1.0]
        self.recorded_limits = recorded_limits

    def series(self, name):
        return self.data[name]


class NotTheRuns(unittest.TestCase):

    def test_x1_a_recorded_level_is_not_said_unrecorded(self):
        with open(SLAB, encoding="utf-8") as f:
            data = json.load(f)
        own_data = dict(next(g for g in data["goals"] if g.get("against")))
        own_data["reduce"] = "fraction_above"
        own = g4study.Goal.from_dict(own_data)
        base = g4reduce.signal_name(own.quantity, "Slab",
                                    g4reduce.parse(g4reduce.of_goal(own)))
        base = base[:-len(".out")] if base.endswith(".out") else base
        signals = {f"{base}.out": [0.5, 0.7206], f"{base}.low": [0.4, 0.6571],
                   f"{base}.high": [0.6, 0.7756]}
        run = SavedRun(signals, g4runfile.limits_of(type("S", (), {"goals": [own]})()))
        edited = g4study.Goal.from_dict(dict(own_data, limit={"sense": "not_above",
                                                               "value": 400.0}))
        mine = g4studytypes.goal_account(run, own, "Slab")
        theirs = g4studytypes.goal_account(run, edited, "Slab")
        print(f"X1: the run's own goal {mine}; the goal edited {theirs}; recorded "
              f"{[(e['source'], e['judged'] and e['judged']['value']) for e in run.recorded_limits]}")
        self.assertTrue(mine and "1700" in mine[0][0], "the probe's premise: the run's own goal "
                                                       "reads its level")
        self.assertFalse(theirs and "did not record" in theirs[0][0],
                         "the run recorded the level of its own share (1700 K), and a goal not "
                         "the run's is told the run did not record it")


if __name__ == "__main__":
    print("THE M1c ROUND-2 FINDING (review 17)")
    unittest.main(verbosity=1)
