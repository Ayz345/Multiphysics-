"""
Reviewer's repro, stage 7b review 11: M1a (the saved run), round 2 (f515556).

    python tests/repro_stage7b_review11.py

Each test states what should hold; on f515556 each FAILS. No window.

  K1  a library that moved is said as the study having changed: study 02
      with Heatsink filled with 316 stainless steel, saved as the window
      saves it, run, the run saved; the same file, unedited, reopened beside
      it after the steel's measured conductivity moves (16.2 -> 17.2 W/m/K,
      in this process only) - said only as "they are not the same study ...
      Heatsink's mixture.properties.conductivity.value: 16.2 in the run, 17.2
      in the study open now", with no word that it is the library that moved
      (and the run read 18.75 W/m/K, which did not move);
  K2  three sections of run.json of the wrong shape escape as bare errors,
      not refused by name: study_digest a number (TypeError), materials a
      list, fields a list (AttributeError).
"""

import copy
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
import g4molecule     # noqa: E402
import g4runfile      # noqa: E402
import g4study        # noqa: E402

STUDY = os.path.join(ROOT, "studies", "02_fusion.json")
MADE = {}


def steel_run():
    """(the study file, the saved run's folder): 02 with Heatsink filled with
    316 stainless steel through picked_mixture, saved as the window saves it,
    then run from that file and the run saved."""
    if not MADE:
        folder = tempfile.mkdtemp(prefix="review11_")
        study = g4study.Study.load(STUDY)
        spec = study.spec()
        steel = g4molecule.material("316 stainless steel")
        spec.regions["Heatsink"].mixture, _note = g4molecule.picked_mixture(
            steel.name, steel.components, steel.density, steel.basis)
        path = os.path.join(folder, "02_steel.json")
        copy.deepcopy(study).save(path, spec)
        opened = g4study.Study.load(path)
        plan = g4compile.compile_study(opened, opened.spec())
        assert not plan.problems, plan.problems
        run = os.path.join(folder, "run")
        g4runfile.save(plan, plan.run(), run)
        MADE.update(path=path, run=run, folder=folder)
    return MADE["path"], MADE["run"]


class LibraryMoved(unittest.TestCase):

    def test_k1_a_library_that_moved_is_said_as_the_library(self):
        path, run = steel_run()
        self.assertEqual(g4runfile.load(run, study=g4study.Study.load(path)).said, [])
        steel = g4molecule.material("316 stainless steel")
        before = steel.properties["conductivity"]
        steel.properties["conductivity"] = before + 1.0
        try:
            said = g4runfile.load(run, study=g4study.Study.load(path)).said
        finally:
            steel.properties["conductivity"] = before
        moved = [s for s in said if "conductivity" in s]
        self.assertTrue(moved, said)
        self.assertTrue(all("library" in s for s in moved),
                        f"the unedited file is said to be another study, and the library "
                        f"that moved is not named: {moved}")


class MalformedSections(unittest.TestCase):

    def broken(self, label, edit):
        _path, run = steel_run()
        folder = os.path.join(MADE["folder"], label)
        shutil.copytree(run, folder)
        name = os.path.join(folder, g4runfile.RUN_FILE)
        with open(name, encoding="utf-8") as f:
            record = json.load(f)
        edit(record)
        with open(name, "w", encoding="utf-8") as f:
            json.dump(record, f)
        return folder

    def test_k2_a_section_of_the_wrong_shape_is_refused_by_name(self):
        for label, edit in (("digest_a_number", lambda r: r.__setitem__("study_digest", 5)),
                            ("materials_a_list", lambda r: r.__setitem__("materials", [])),
                            ("fields_a_list", lambda r: r.__setitem__("fields", []))):
            with self.subTest(label=label):
                folder = self.broken(label, edit)
                try:
                    g4runfile.load(folder)
                except g4runfile.SavedRunError:
                    continue
                except Exception as e:
                    self.fail(f"{label}: a bare {type(e).__name__}: {e}")
                self.fail(f"{label}: loaded")


if __name__ == "__main__":
    unittest.main(verbosity=2)
