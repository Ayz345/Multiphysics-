"""
Stage 8, M0 (Gate's ruling 25, decided at stage 7b's close): a study's source is its engine use's. The model's beam
(`SystemSpec.beam`) acts only inside `SystemSpec.build`, the spatial page's model, which the compile never calls - so a
study whose beam is on would run without it, and say nothing. The compile refuses it by name instead.

    python tests/test_model_beam.py
"""
import glob
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "examples", "engines"))
os.chdir(ROOT)

import g4compile  # noqa: E402
import g4study  # noqa: E402
from g4system import SystemError  # noqa: E402

REFUSED = "the model's beam is on"
UNKNOWN = "the model's beam mode is"


def every_json():
    """Every JSON file under studies/ and examples/ - the count Gate's ruling names."""
    return (sorted(glob.glob(os.path.join(ROOT, "studies", "*.json")))
            + sorted(glob.glob(os.path.join(ROOT, "examples", "**", "*.json"), recursive=True)))


def beam_of(study_file):
    with open(study_file, encoding="utf-8") as handle:
        data = json.load(handle)
    model = data.get("model") if isinstance(data, dict) else None
    return (model or {}).get("beam") if isinstance(model, dict) else None


def with_beam(name, mode):
    """A shipped study saved again with its model's beam in `mode`, reopened from the file."""
    return saved(name, lambda model: model["beam"].update(mode=mode))


def saved(name, change):
    """A shipped study saved again with `change` made to its model, reopened from the file."""
    source = os.path.join(ROOT, "studies", name)
    with open(source, encoding="utf-8") as handle:
        data = json.load(handle)
    change(data["model"])
    folder = tempfile.mkdtemp(prefix="test_model_beam_")
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)
    return g4study.Study.load(path)


class NoShippedFileTurnsTheBeamOn(unittest.TestCase):
    """Gate counts 98 JSON files under studies/ and examples/; stage 7b's E counted 53 studies, stage 8's M2-14 added
    KRUSTY's and its M3-6 KRUSTY's free run. Both are true: 98 files, of which 55 are studies (Study.load reads them) and
    43 are files Study.load refuses - 33 engine connection files, since M2-14 KRUSTY's connection and the four frozen
    model files beside it, since M3-2 KRUSTY's reactivity feedback block, and since M3-7 the free run's connection,
    shape, block and kinetics table - none of which has a model or a beam (the count's history in the test). Since
    stage 9 and M5, 101 files and 46 refused: SC-2's feedback block and the fuel's two expansion tables. Since stage B5's
    P-7, 102 files and 56 studies: study 29."""

    def test_the_count_and_every_beam_off(self):
        files = every_json()
        studies, connections, on = [], [], []
        for path in files:
            try:
                g4study.Study.load(path)
            except ValueError:
                connections.append(path)
                continue
            studies.append(path)
            beam = beam_of(path)
            if beam is not None and str(beam.get("mode", "off") or "off") != "off":
                on.append(os.path.relpath(path, ROOT))
        # 92, 54 and 38 since stage 8's M2-14: KRUSTY's study, its connection, and the four frozen model files of
        # examples/engines/krusty, which Study.load refuses as it does a connection - no model and no beam either;
        # 93, 54 and 39 since M3-2: the feedback block examples/engines/krusty/reactivity_feedback.json, refused by
        # Study.load as a connection is (the record .txt beside it is not JSON and is not counted); 94, 55 and 39
        # since M3-6: examples/engines/krusty_free_run_study.json, a study Study.load reads; 97, 55 and 42 since
        # M3-7: heat_shape.json, meshfem_free_run.json and reactivity_feedback_free_run.json beside it in
        # examples/engines/krusty, each refused by Study.load as a connection is; 98, 55 and 43 since M3-7's run 0:
        # kinetics_groups.json, the table of OpenMC's kinetics the free run reads; 99, 55 and 44 since stage 9 M3
        # HP-4 piece 1 (2edb1f2): reactivity_feedback_sc2.json, SC-2's feedback block; 100, 55 and 45 since M5 P-9
        # (a2fcd4f): meshfem_free_run_alpha_table.json, the fuel's expansion as a mean-coefficient table; 101, 55 and 46
        # since M5 P-12 (7454908): meshfem_free_run_u8mo_table.json - each in examples/engines/krusty, refused by
        # Study.load as a connection is; 102, 56 and 46 since stage B5's P-7 (82f9143): studies/29_uncertainty_pin.json,
        # a study Study.load reads
        self.assertEqual((len(files), len(studies), len(connections)), (102, 56, 46))
        # the five M2-14 added beyond its study, M3-2's one, M3-7's four, and stage 9's and M5's three, by name, so
        # no file can swap for another under the count
        added = sorted(os.path.relpath(path, ROOT).replace(os.sep, "/") for path in connections
                       if "krusty" in os.path.relpath(path, ROOT).replace(os.sep, "/"))
        self.assertEqual(added, ["examples/engines/krusty.json", "examples/engines/krusty/heat_shape.json",
                                 "examples/engines/krusty/kinetics_groups.json",
                                 "examples/engines/krusty/krusty_bodies.json",
                                 "examples/engines/krusty/krusty_record.json",
                                 "examples/engines/krusty/krusty_regions.json",
                                 "examples/engines/krusty/krusty_volumes.json",
                                 "examples/engines/krusty/meshfem_free_run.json",
                                 "examples/engines/krusty/meshfem_free_run_alpha_table.json",
                                 "examples/engines/krusty/meshfem_free_run_u8mo_table.json",
                                 "examples/engines/krusty/reactivity_feedback.json",
                                 "examples/engines/krusty/reactivity_feedback_free_run.json",
                                 "examples/engines/krusty/reactivity_feedback_sc2.json"])
        self.assertEqual(on, [], f"a shipped file turns the model's beam on: {on}")


class ABeamThatIsOnIsRefused(unittest.TestCase):

    def test_constant_is_refused_by_name(self):
        study = with_beam("01_msr.json", "constant")
        plan = g4compile.compile_study(study, study.spec())
        said = [p for p in plan.problems if p.startswith(REFUSED)]
        self.assertEqual(len(said), 1, plan.problems)
        self.assertIn("(constant)", said[0])
        self.assertIn("a study's source is its engine use's", said[0])
        self.assertFalse(plan.ready())

    def test_geant4_is_refused_by_name(self):
        study = with_beam("01_msr.json", "geant4")
        plan = g4compile.compile_study(study, study.spec())
        said = [p for p in plan.problems if p.startswith(REFUSED)]
        self.assertEqual(len(said), 1, plan.problems)
        self.assertIn("(geant4)", said[0])

    def test_off_compiles_as_before(self):
        study = with_beam("01_msr.json", "off")
        plan = g4compile.compile_study(study, study.spec())
        self.assertEqual([p for p in plan.problems if p.startswith(REFUSED)], [])
        self.assertTrue(plan.ready(), plan.problems)


class WhatReview31Found(unittest.TestCase):
    """The Reviewer's round 1 on M0 (problems_stage8_review31.md): AH1 and AH2 are the refusal's words, AH3 is older."""

    def test_ah1_the_beam_is_said_beside_a_material_refused(self):
        def both(model):
            model["regions"][next(iter(model["regions"]))]["mixture"] = {"material": "Not in the table"}
            model["beam"]["mode"] = "constant"
        study = saved("01_msr.json", both)
        plan = g4compile.compile_study(study, study.spec())
        self.assertTrue(any("Not in the table" in p for p in plan.problems), plan.problems)
        self.assertEqual(len([p for p in plan.problems if p.startswith(REFUSED)]), 1, plan.problems)

    def test_ah2_a_mode_the_app_does_not_know_is_refused_as_that_not_as_on(self):
        for mode in ("OFF", "Off", "none", "Constant", "on"):
            with self.subTest(mode=mode):
                study = with_beam("01_msr.json", mode)
                plan = g4compile.compile_study(study, study.spec())
                self.assertEqual([p for p in plan.problems if p.startswith(REFUSED)], [], plan.problems)
                said = [p for p in plan.problems if p.startswith(UNKNOWN)]
                self.assertEqual(len(said), 1, plan.problems)
                self.assertIn(repr(mode), said[0])
                self.assertIn("off, constant or geant4", said[0])
                self.assertFalse(plan.ready())

    def test_ah2_off_by_absence_still_compiles(self):
        for mode in (None, "", 0, False):
            with self.subTest(mode=mode):
                study = with_beam("01_msr.json", mode)
                plan = g4compile.compile_study(study, study.spec())
                self.assertTrue(plan.ready(), plan.problems)

    def test_ah3_a_beam_of_another_shape_is_refused_by_name(self):
        for value, shown in ((None, "null"), ("constant", '"constant"'), (["constant"], '["constant"]'), (3, "3")):
            with self.subTest(beam=value):
                study = saved("01_msr.json", lambda model, value=value: model.update(beam=value))
                with self.assertRaises(SystemError) as caught:
                    study.spec()
                self.assertIn(f"the model's beam is {shown}, not its settings", str(caught.exception))


if __name__ == "__main__":
    print("A MODEL'S BEAM THAT IS ON IS REFUSED: A STUDY'S SOURCE IS ITS ENGINE USE'S")
    unittest.main(verbosity=1)
