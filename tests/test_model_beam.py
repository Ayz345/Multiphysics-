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

REFUSED = "the model's beam is on"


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
    source = os.path.join(ROOT, "studies", name)
    with open(source, encoding="utf-8") as handle:
        data = json.load(handle)
    data["model"]["beam"]["mode"] = mode
    folder = tempfile.mkdtemp(prefix="test_model_beam_")
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)
    return g4study.Study.load(path)


class NoShippedFileTurnsTheBeamOn(unittest.TestCase):
    """Gate counts 86 JSON files under studies/ and examples/; stage 7b's E counted 53. Both are true: 86 files, of which
    53 are studies (Study.load reads them) and 33 are engine connection files, which have no model and no beam."""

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
        self.assertEqual((len(files), len(studies), len(connections)), (86, 53, 33))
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


if __name__ == "__main__":
    print("A MODEL'S BEAM THAT IS ON IS REFUSED: A STUDY'S SOURCE IS ITS ENGINE USE'S")
    unittest.main(verbosity=1)
