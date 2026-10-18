"""
Reviewer's repro, stage 8 review 31: M0, round 1 (d447b09).

    python tests/repro_stage8_review31.py

All three FAIL on d447b09. No window, no solver run: studies/01_msr.json saved
again with its model changed, reopened, compiled.

  AH1  a study whose material is refused AND whose beam is on is told the
       material refusal alone: _build returns at the material refusals, before
       the beam is asked, so "the whole list of problems is still said" holds
       only for what comes after.
  AH2  a beam written "OFF", "Off" or "none" is refused as "the model's beam
       is on (OFF)" - refusing it is safe (the build fires only "constant" and
       "geant4"), but the sentence says it is on.
  AH3  (older than M0) a file whose beam is null, a string or a list raises a
       bare TypeError / ValueError out of Study.spec() (SystemSpec.from_dict's
       `spec.beam.update(...)`), not a refusal by name.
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

import g4compile    # noqa: E402
import g4study      # noqa: E402
from g4system import SystemError    # noqa: E402

MSR = os.path.join(ROOT, "studies", "01_msr.json")


class Base(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="repro31_")
        self.addCleanup(shutil.rmtree, self.folder, True)

    def study(self, change):
        with open(MSR, encoding="utf-8") as handle:
            data = json.load(handle)
        change(data["model"])
        path = os.path.join(self.folder, f"s{len(os.listdir(self.folder))}.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=1)
        return g4study.Study.load(path)


class AH1TheBeamIsSaidBesideAMaterialRefused(Base):

    def test_both_are_said(self):
        def both(model):
            first = next(iter(model["regions"]))
            model["regions"][first]["mixture"] = {"material": "Not in the table"}
            model["beam"]["mode"] = "constant"
        study = self.study(both)
        plan = g4compile.compile_study(study, study.spec())
        self.assertTrue(any("Not in the table" in p for p in plan.problems), plan.problems)
        self.assertTrue(any("the model's beam is on" in p for p in plan.problems),
                        f"the beam is not said beside the material refusal: {plan.problems}")


class AH2ABeamWrittenOffIsNotSaidToBeOn(Base):

    def test_off_in_another_spelling(self):
        for mode in ("OFF", "Off", "none"):
            with self.subTest(mode=mode):
                def change(model, mode=mode):
                    model["beam"]["mode"] = mode
                study = self.study(change)
                plan = g4compile.compile_study(study, study.spec())
                self.assertFalse(any(p.startswith(f"the model's beam is on ({mode})") for p in plan.problems),
                                 plan.problems)


class AH3ABeamOfAnotherShapeIsRefusedByName(Base):

    def test_null_string_list(self):
        for value in (None, "constant", ["constant"]):
            with self.subTest(beam=value):
                def change(model, value=value):
                    model["beam"] = value
                study = self.study(change)
                try:
                    spec = study.spec()
                except SystemError:
                    continue                        # refused by name
                except (TypeError, ValueError) as error:
                    self.fail(f"a bare {type(error).__name__} out of spec(): {error}")
                plan = g4compile.compile_study(study, spec)
                self.assertTrue(any("beam" in p for p in plan.problems), plan.problems)


if __name__ == "__main__":
    print("STAGE 8 M0 ROUND-1 OBSERVATIONS (review 31)")
    unittest.main(verbosity=1)
