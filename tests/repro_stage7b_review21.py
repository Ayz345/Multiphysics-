"""
Reviewer's repro, stage 7b review 21: M1d's merge, round 1 (f142121).

    python tests/repro_stage7b_review21.py

Each test states what should hold; on f142121 both FAIL. No window: the run
window's save is called on a stand-in for its `self`.

  AA1  A study of several runs saves the run the window reports - its fields -
       with the BASE study's record. 22_map_wind (map, wind_speed 7..12, the
       study at 9): the run saved is "wind_speed=7", its record's study and
       study_digest are the study at 9 m/s, and reopened against the open
       study nothing is said to differ (keep/m1d_sev_22.txt).
  AA2  X1's mend misses a run's own goal that writes its level in its
       reduction: the run's "fraction_above(1500 K)" read by an edited goal
       is said "over a level this run did not record" - the record holds
       1500 K in that goal (keep/m1dr1_x1_edges.txt, case a).
"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4compile      # noqa: E402
import g4reduce       # noqa: E402
import g4runfile      # noqa: E402
import g4study        # noqa: E402
import g4studytypes   # noqa: E402
import g4interview    # noqa: E402

MAP = os.path.join(ROOT, "studies", "22_map_wind.json")
SLAB = os.path.join(ROOT, "examples", "engines", "slab_too_hot_study.json")


class SavedRun:
    """What goal_account reads of a saved run (repro17's stand-in)."""

    def __init__(self, data, recorded_limits):
        self.data = data
        self.t = [0.0, 1.0]
        self.recorded_limits = recorded_limits

    def series(self, name):
        return self.data[name]


class SeveralRuns(unittest.TestCase):

    def test_aa1_the_run_saved_is_recorded_with_the_study_it_ran(self):
        study = g4study.Study.load(MAP)
        study.schedule["workers"] = 1
        plan = g4compile.compile_study(study, study.spec())
        outcome = g4studytypes.run_study(plan.study, plan.spec, runtime=plan.runtime_config)
        best = outcome.best()
        self.assertTrue(best is not None and best.assignments, "the premise: a varied run")
        folder = tempfile.mkdtemp(prefix="r21_")
        self.addCleanup(shutil.rmtree, folder, True)
        said = []
        stand_in = SimpleNamespace(plan=plan, result=best.result, _saved_label=best.label,
                                   _say=lambda text, tag="dim": said.append(text))
        target = os.path.join(folder, "saved")
        self.assertTrue(g4interview.RunDialog._save_to(stand_in, target))
        with open(os.path.join(target, g4runfile.RUN_FILE), encoding="utf-8") as f:
            record = json.load(f)
        trial = g4studytypes._copy(plan.study)
        for path, value in best.assignments.items():
            g4studytypes.apply_assignment(trial, path, value)
        ran = g4compile.compile_study(trial, plan.spec, plan.runtime_config)
        print(f"AA1: saved {best.label}; record digest {record['study_digest'][:12]}, base "
              f"{g4runfile.study_digest(plan.study, plan.spec)[:12]}, the run's "
              f"{g4runfile.study_digest(ran.study, ran.spec)[:12]}")
        self.assertEqual(record["study_digest"], g4runfile.study_digest(ran.study, ran.spec),
                         f"the run saved ran {best.assignments}; its record is the study "
                         f"before that change")


class WrittenLevel(unittest.TestCase):

    def test_aa2_a_level_written_in_the_runs_own_goal_is_not_said_unrecorded(self):
        with open(SLAB, encoding="utf-8") as f:
            data = json.load(f)
        goal = dict(next(g for g in data["goals"] if g.get("against")))
        own = g4study.Goal.from_dict(dict(goal, reduce="fraction_above(1500 K)"))
        name = g4reduce.signal_name(own.quantity, "Slab", g4reduce.parse(g4reduce.of_goal(own)))
        stem = name[:-len(".out")] if name.endswith(".out") else name
        run = SavedRun({f"{stem}.out": [0.5, 0.7206], f"{stem}.low": [0.4, 0.6571],
                        f"{stem}.high": [0.6, 0.7756]},
                       g4runfile.limits_of(type("S", (), {"goals": [own]})()))
        edited = g4study.Goal.from_dict(dict(goal, reduce="fraction_above",
                                             limit={"sense": "not_above", "value": 400.0}))
        mine = g4studytypes.goal_account(run, own, "Slab")
        theirs = g4studytypes.goal_account(run, edited, "Slab")
        print(f"AA2: the run's own goal {mine[0][0]!r}; the goal edited {theirs[0][0]!r}")
        self.assertIn("1500", mine[0][0], "the premise: the run's own goal reads its level")
        self.assertNotIn("did not record", theirs[0][0],
                         "the run's own goal wrote its level, 1500 K, and the record holds it")


if __name__ == "__main__":
    print("THE M1d MERGE ROUND-1 FINDINGS (review 21)")
    unittest.main(verbosity=1)
