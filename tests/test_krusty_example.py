"""
Stage 8, M2-14 (section 5(h); C4(e)): the KRUSTY example - its connection, its study, and where they come from. The
study is the stage's frozen h14 model in the app's own geometry, built untuned from three open papers; this holds the
example to that: it opens and is wired, its bodies are the frozen files' bodies at their densities, its connection
gives matter to every body that holds some and says {"void": true} of the eight that hold none, and both the
connection and the folder's PROVENANCE.md name the three papers and the nineteen assumptions.

    python tests/test_krusty_example.py
"""
import json
import os
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

ENGINES = ROOT / "examples" / "engines"
FOLDER = ENGINES / "krusty"
STUDY = ENGINES / "krusty_study.json"
CONNECTION = ENGINES / "krusty.json"
DOIS = ("10.1080/00295450.2020.1725382", "10.1080/00295450.2020.1727287", "10.1080/00295450.2020.1712950")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class TheStudyOpensAndIsWired(unittest.TestCase):

    def test_it_opens_and_is_wired(self):
        import g4compile
        import g4study
        study = g4study.Study.load(STUDY)
        plan = g4compile.compile_study(study, study.spec())
        self.assertTrue(plan.wired(), "; ".join(plan.problems))
        self.assertEqual([(g.quantity, g.where) for g in study.goals], [("k_eff", ["Fuel"])])
        self.assertEqual([(u.engine, u.usage, u.params["config"]) for u in study.engine_uses],
                         [("openmc", "precompute", "examples/engines/krusty.json")])


class ItsBodiesAreTheFrozenModels(unittest.TestCase):

    def setUp(self):
        import g4study
        self.spec = g4study.Study.load(STUDY).spec()
        self.bodies = read(FOLDER / "krusty_bodies.json")

    def test_the_same_49_bodies_placed_and_cut_as_the_frozen_volumes(self):
        frozen = read(FOLDER / "krusty_volumes.json")["volumes"]
        placed = {v["name"]: v for v in read(STUDY)["model"]["geometry"]["volumes"]}
        self.assertEqual(len(frozen), 49)
        self.assertEqual(sorted(placed), sorted(v["name"] for v in frozen))
        for v in frozen:
            with self.subTest(body=v["name"]):
                self.assertEqual({k: placed[v["name"]].get(k) for k in v}, v)

    def test_each_body_at_its_density_and_temperature_and_the_fuel_at_its_stated_mass(self):
        for name, region in self.spec.regions.items():
            with self.subTest(body=name):
                b = self.bodies[name]
                self.assertEqual(region.temperature, b["temperature"])
                if b["density"] is None:
                    self.assertIsNone(region.mixture)
                else:
                    self.assertAlmostEqual(region.mixture.density, b["density"], places=12)
        # design 785-786: the three parts' total, 32.20 kg; the slots are set so the cut fuel keeps it
        self.assertAlmostEqual(self.spec.regions["Fuel"].mass_kg(), 32.20, places=3)


class TheConnectionGivesMatterAndSaysVoid(unittest.TestCase):

    def test_its_regions_are_the_frozen_regions_in_the_apps_geometry(self):
        connection = read(CONNECTION)
        self.assertEqual(connection["geometry"], "app")
        self.assertEqual(connection["regions"], read(FOLDER / "krusty_regions.json"))
        self.assertEqual(connection["where"], ["Fuel"])

    def test_a_void_entry_for_exactly_the_bodies_that_hold_nothing(self):
        regions, bodies = read(CONNECTION)["regions"], read(FOLDER / "krusty_bodies.json")
        void = sorted(name for name, entry in regions.items() if entry.get("void"))
        self.assertEqual(void, sorted(name for name, b in bodies.items() if b["density"] is None))
        self.assertEqual(void, [f"Vapour{i}" for i in range(8)])


class ItSaysWhereItComesFrom(unittest.TestCase):

    def test_the_connection_names_the_three_papers_and_the_provenance(self):
        said = " ".join(read(CONNECTION)["assumptions"])
        for doi in DOIS:
            self.assertIn(doi, said)
        self.assertIn("examples/engines/krusty/PROVENANCE.md", said)

    def test_the_provenance_names_the_papers_and_numbers_the_nineteen_assumptions(self):
        text = (FOLDER / "PROVENANCE.md").read_text(encoding="utf-8")
        for doi in DOIS:
            self.assertIn(doi, text)
        numbered = [int(n) for n in re.findall(r"^(\d+)\. ", text, flags=re.M)]
        self.assertEqual(numbered, list(range(1, 20)))
        self.assertEqual(sorted(int(n) for n in read(FOLDER / "krusty_record.json")["assumptions"]), numbered)


if __name__ == "__main__":
    print("THE KRUSTY EXAMPLE IS THE FROZEN MODEL, AND SAYS WHERE IT COMES FROM")
    unittest.main(verbosity=1)
