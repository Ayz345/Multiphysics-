"""
Reviewer's repro, stage 7b review 24: M1d's merge, round 2 (b06fff2).

    python tests/repro_stage7b_review24.py

Both tests FAIL on b06fff2. No window: a map study (22) run in this process,
its first run saved as the run window saves it, the record then edited.

  AC1  a 400-digit integer among the record's `within.assignments` (new in
       version 4) raises a bare OverflowError out of g4runfile.load - not a
       SavedRunError, so SavedRunDialog.compare_with (which catches only
       that) would raise in a Tk callback. `_check_within` checks the
       assignments are a dict, not what they hold.
  AC2  a 400-digit integer as the result's first time is read as it is, a
       401-digit int (so are wall_time, steps, a data value and a recorded
       limit's value). Older than M1d - f142121 reads the same.
"""

import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4compile      # noqa: E402
import g4runfile      # noqa: E402
import g4study        # noqa: E402
import g4studytypes   # noqa: E402

MAP = os.path.join(ROOT, "studies", "22_map_wind.json")
BIG = "1" + "0" * 400
SAVED = {}


def saved_folder():
    if "folder" not in SAVED:
        study = g4study.Study.load(MAP)
        study.schedule["workers"] = 1
        plan = g4compile.compile_study(study, study.spec())
        best = g4studytypes.run_study(plan.study, plan.spec,
                                      runtime=plan.runtime_config).best()
        folder = os.path.join(tempfile.mkdtemp(prefix="r24_"), "saved")
        g4runfile.save(best.plan, best.result, folder,
                       g4runfile.within_of(best.label, best.assignments, plan))
        SAVED["folder"] = folder
    return SAVED["folder"]


def edited(change):
    source = saved_folder()
    folder = tempfile.mkdtemp(prefix="r24e_")
    shutil.rmtree(folder)
    shutil.copytree(source, folder)
    path = os.path.join(folder, g4runfile.RUN_FILE)
    with open(path, encoding="utf-8") as f:
        record = json.load(f)
    change(record)
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(record, indent=1).replace('"__BIG__"', BIG))
    return folder


class AsWritten(unittest.TestCase):

    @classmethod
    def tearDownClass(cls):
        if "folder" in SAVED:
            shutil.rmtree(os.path.dirname(SAVED["folder"]), True)

    def test_ac1_an_assignment_too_large_is_refused_by_name(self):
        def change(record):
            target = next(iter(record["within"]["assignments"]))
            record["within"]["assignments"][target] = "__BIG__"
        folder = edited(change)
        self.addCleanup(shutil.rmtree, folder, True)
        with self.assertRaises(g4runfile.SavedRunError):
            g4runfile.load(folder)

    def test_ac2_a_time_too_large_is_refused_by_name(self):
        def change(record):
            record["result"]["t"][0] = "__BIG__"
        folder = edited(change)
        self.addCleanup(shutil.rmtree, folder, True)
        with self.assertRaises(g4runfile.SavedRunError):
            saved = g4runfile.load(folder)
            print(f"AC2: t[0] read as a {len(str(saved.t[0]))}-digit {type(saved.t[0]).__name__}")


if __name__ == "__main__":
    print("THE M1d MERGE ROUND-2 OBSERVATIONS (review 24)")
    unittest.main(verbosity=1)
