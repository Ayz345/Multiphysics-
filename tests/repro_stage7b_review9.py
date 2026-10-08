"""
Reviewer's repro, stage 7b review 9: M1a (e8f206d), round 1.

    python tests/repro_stage7b_review9.py

Each test states what should hold; on e8f206d each FAILS. Study 02 runs
once (about 4 s); nothing is drawn.

  I1  the saved record's study (and the digest condition 3 compares) is the
      study as loaded, not as run: an edit to what fills a body, a stated
      value or a starting temperature made before the run is not in it, and
      reopening beside the unedited file says nothing;
  I2  two runs saved to the app's runs folder in the same second: the
      second is refused;
  I4  a record a hand or another writer left is refused by name, not with a
      bare TypeError / ValueError.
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

import g4compile   # noqa: E402
import g4runfile   # noqa: E402
import g4study     # noqa: E402

STUDY = os.path.join(ROOT, "studies", "02_fusion.json")


class Saved(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="repro_review9_")
        study = g4study.Study.load(STUDY)
        spec = study.spec()
        spec.regions["Armour"].mixture.state("conductivity", 30.0)    # as the panel's Set does
        cls.plan = g4compile.compile_study(study, spec)
        cls.result = cls.plan.run()
        cls.folder = g4runfile.save(cls.plan, cls.result,
                                    os.path.join(cls.tmp, "stated")).folder

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_i1_the_record_holds_the_study_as_it_ran(self):
        with open(os.path.join(self.folder, "run.json"), encoding="utf-8") as fh:
            record = json.load(fh)
        regions = record["study"]["model"]["regions"]
        armour = (next(r for r in regions if r["name"] == "Armour")
                  if isinstance(regions, list) else regions["Armour"])
        self.assertIn("conductivity", (armour.get("mixture") or {}).get("stated") or {},
                      "the run ran on a stated conductivity of 30 W/m/K (Armour ends at "
                      "1929 K, not 950 K); the record's study does not hold it")
        said = g4runfile.load(self.folder, study=g4study.Study.load(STUDY)).said
        self.assertTrue(said, "reopened beside the unedited study, nothing is said")

    def test_i2_two_runs_saved_in_one_second_are_both_kept(self):
        old = os.environ.get(g4runfile.RUNS_VARIABLE)
        os.environ[g4runfile.RUNS_VARIABLE] = os.path.join(self.tmp, "runs")
        try:
            first = g4runfile.save(self.plan, self.result)
            second = g4runfile.save(self.plan, self.result)
            self.assertNotEqual(first.folder, second.folder)
        finally:
            if old is None:
                os.environ.pop(g4runfile.RUNS_VARIABLE, None)
            else:
                os.environ[g4runfile.RUNS_VARIABLE] = old

    def test_i4_a_malformed_record_is_refused_by_name(self):
        with open(os.path.join(self.folder, "run.json"), encoding="utf-8") as fh:
            base = json.load(fh)
        for label, key, value in (("a set of lists", "invalid_signals", {"$set": [[1, 2]]}),
                                  ("a dict's pair of three", "held", {"$dict": [[1, 2, 3]]})):
            with self.subTest(label=label):
                folder = os.path.join(self.tmp, "bad_" + key)
                os.makedirs(folder, exist_ok=True)
                record = json.loads(json.dumps(base))
                record["result"][key] = value
                with open(os.path.join(folder, "run.json"), "w", encoding="utf-8") as fh:
                    json.dump(record, fh)
                with self.assertRaises(g4runfile.SavedRunError) as caught:
                    try:
                        g4runfile.load(folder)
                    except g4runfile.SavedRunError:
                        raise
                    except Exception as error:      # noqa: BLE001
                        self.fail(f"{label}: {type(error).__name__}: {error}")
                self.assertIn(key, str(caught.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
