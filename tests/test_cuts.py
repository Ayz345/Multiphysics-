"""
Stage 8, M2-6 (b) (Gate's ruling 5): a body names the further bodies it is cut out of ("cuts") - KRUSTY's heat pipes in
their slots in the fuel. Exact for a solid unturned tube out of an unturned tube; refused by name otherwise. The app's
volumes (and so its masses and heat capacities) and the OpenMC cells follow it; a Geant4 engine use refuses it.

    python tests/test_cuts.py
"""
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import g4placement  # noqa: E402

ENGINES = ROOT / ".venv-engines" / "Scripts" / "python.exe"


def tube(name, rmax, half_z, rmin=0.0, pos=(0.0, 0.0, 0.0), mother="World", cuts=None, unit="cm"):
    v = {"name": name, "shape": "tube", "unit": unit, "mother": mother,
         "params": {"rmin": rmin, "rmax": rmax, "half_z": half_z},
         "pos": {"x": pos[0], "y": pos[1], "z": pos[2]}, "pos_unit": unit}
    if cuts is not None:
        v["cuts"] = cuts
    return v


def numerical_cut(cutter, target, n=1200):
    """The same volume by a midpoint grid over the cutter's square - an independent count, not the formula."""
    x, y, z, r, _rmin, hz = cutter
    X, Y, Z, R, Rmin, HZ = target
    step, inside = 2.0 * r / n, 0
    for i in range(n):
        px = x - r + (i + 0.5) * step
        for j in range(n):
            py = y - r + (j + 0.5) * step
            if (px - x) ** 2 + (py - y) ** 2 <= r * r and Rmin ** 2 <= (px - X) ** 2 + (py - Y) ** 2 <= R * R:
                inside += 1
    length = max(min(z + hz, Z + HZ) - max(z - hz, Z - HZ), 0.0)
    return inside * step * step * length


class TheCutIsExact(unittest.TestCase):

    def test_the_lens_of_two_circles(self):
        self.assertAlmostEqual(g4placement.lens_area(1.0, 1.0, 0.0), math.pi, places=12)
        self.assertEqual(g4placement.lens_area(1.0, 1.0, 2.0), 0.0)
        # two unit circles one radius apart: 2 pi / 3 - sqrt(3) / 2
        self.assertAlmostEqual(g4placement.lens_area(1.0, 1.0, 1.0), 2 * math.pi / 3 - math.sqrt(3) / 2, places=12)

    def test_a_pipe_in_its_slot_against_a_grid_count(self):
        # KRUSTY's shape: a 0.635 cm pipe whose centre is 5.135 cm out, in a fuel annulus 2 - 5.5 cm.
        cutter = (5.135, 0.0, 0.0, 0.635, 0.0, 12.5)
        fuel = (0.0, 0.0, 0.0, 5.5, 2.0, 12.5)
        exact = g4placement.tube_cut_volume(cutter, fuel)
        self.assertAlmostEqual(exact / numerical_cut(cutter, fuel), 1.0, places=4)
        # across the bore as well
        cutter = (2.2, 0.0, 1.0, 0.5, 0.0, 3.0)
        self.assertAlmostEqual(g4placement.tube_cut_volume(cutter, fuel) / numerical_cut(cutter, fuel), 1.0, places=4)

    def test_a_bored_cutter_is_refused(self):
        with self.assertRaises(ValueError):
            g4placement.tube_cut_volume((0, 0, 0, 1.0, 0.5, 1.0), (0, 0, 0, 2.0, 0.0, 1.0))


GODIVA = ROOT / "examples" / "engines" / "godiva_study.json"


def study_with(volumes):
    """The shipped Godiva study with its bodies replaced by `volumes`, each of the core's matter."""
    data = json.loads(GODIVA.read_text(encoding="utf-8"))
    template = data["model"]["regions"]["Core"]
    data["model"]["geometry"]["volumes"] = volumes
    data["model"]["regions"] = {v["name"]: dict(template, name=v["name"]) for v in volumes}
    return data


def spec_of(volumes):
    import g4regions
    return g4regions.SystemSpec.from_dict(study_with(volumes)["model"])


class TheAppsVolumesFollowTheCut(unittest.TestCase):

    def test_the_fuel_loses_the_pipes_share_and_the_pipe_keeps_its_own(self):
        fuel = tube("Fuel", 5.5, 12.5, rmin=2.0)
        pipes = [tube(f"Pipe{i}", 0.635, 12.5, pos=(5.135 * math.cos(i * math.pi / 4), 5.135 * math.sin(i * math.pi / 4),
                                                    0.0), cuts=["Fuel"]) for i in range(8)]
        spec = spec_of([fuel] + pipes)
        self.assertEqual(spec.nesting_refusals(), [])
        one = g4placement.tube_cut_volume((0.05135, 0.0, 0.0, 0.00635, 0.0, 0.125), (0.0, 0.0, 0.0, 0.055, 0.02, 0.125))
        whole = math.pi * (0.055 ** 2 - 0.02 ** 2) * 0.25
        self.assertAlmostEqual(spec.regions["Fuel"].volume_m3(), whole - 8 * one, places=15)
        self.assertAlmostEqual(spec.regions["Pipe0"].volume_m3(), math.pi * 0.00635 ** 2 * 0.25, places=15)
        self.assertEqual(len(spec.cutting_bodies()), 8)

    def test_in_one_mother_the_mother_gives_the_overlap_once(self):
        can = tube("Can", 6.0, 13.0)
        fuel = tube("Fuel", 5.5, 12.5, rmin=2.0, mother="Can")
        pipe = tube("Pipe", 0.635, 12.5, pos=(5.135, 0.0, 0.0), mother="Can", cuts=["Fuel"])
        spec = spec_of([can, fuel, pipe])
        self.assertEqual(spec.nesting_refusals(), [])
        total = sum(spec.regions[n].volume_m3() for n in ("Can", "Fuel", "Pipe"))
        self.assertAlmostEqual(total, math.pi * 0.06 ** 2 * 0.26, places=15)

    def test_a_cut_without_an_exact_rule_or_touching_nothing_is_refused_by_name(self):
        fuel = tube("Fuel", 5.5, 12.5, rmin=2.0)
        box = {"name": "Block", "shape": "box", "unit": "cm", "params": {"half_x": 1, "half_y": 1, "half_z": 1},
               "pos": {"x": 5.0}, "pos_unit": "cm", "cuts": ["Fuel"]}
        far = tube("Far", 0.5, 1.0, pos=(20.0, 0.0, 0.0), cuts=["Fuel"])
        bored = tube("Bored", 0.6, 1.0, rmin=0.2, pos=(5.2, 0.0, 0.0), cuts=["Fuel"])
        ghost = tube("Ghost", 0.5, 1.0, pos=(5.2, 0.0, 0.0), cuts=["Nobody"])
        said = " ".join(spec_of([fuel, box, far, bored, ghost]).nesting_refusals())
        self.assertIn("Block names Fuel", said)
        self.assertIn("Far names Fuel as a body it is cut out of, and it does not touch it", said)
        self.assertIn("Bored names Fuel", said)
        self.assertIn("Ghost names Nobody as a body it is cut out of, and there is no such body", said)


BUILT = """
import json, sys
sys.path.insert(0, sys.argv[1])
import openmc, g4openmc_app
volumes, points = json.loads(open(sys.argv[2]).read())
regions = {v["name"]: {"material_id": i + 1, "cell_id": i + 1, "nuclides": {"U238": 1.0}} for i, v in enumerate(volumes)}
try:
    model = g4openmc_app.build_model(openmc, {"volumes": volumes}, {"regions": regions, "where": [volumes[0]["name"]]})
except g4openmc_app.AppGeometryError as error:
    print(json.dumps({"refused": str(error)})); raise SystemExit
cells = list(model.geometry.get_all_cells().values())
print(json.dumps({"held": [sorted(c.name for c in cells if tuple(p) in c.region) for p in points]}))
"""


def built(volumes, points=()):
    folder = Path(tempfile.mkdtemp(prefix="test_cuts_"))
    job = folder / "job.json"
    job.write_text(json.dumps([volumes, list(points)]))
    done = subprocess.run([str(ENGINES), "-I", "-B", "-c", BUILT, str(ROOT), str(job)], capture_output=True, text=True,
                          timeout=120)
    if done.returncode:
        raise AssertionError(done.stderr[-800:])
    return json.loads(done.stdout.strip().splitlines()[-1])


@unittest.skipUnless(ENGINES.exists(), f"no {ENGINES}")
class TheCellsFollowTheCut(unittest.TestCase):

    def test_each_point_is_one_cells(self):
        can = tube("Can", 6.0, 13.0)
        fuel = tube("Fuel", 5.5, 12.5, rmin=2.0, mother="Can")
        pipe = tube("Pipe", 0.635, 12.5, pos=(5.135, 0.0, 0.0), mother="Can", cuts=["Fuel"])
        out = built([can, fuel, pipe], [(5.135, 0, 0), (4.6, 0, 0), (4.4, 0, 0), (5.7, 0, 0), (0, 5.7, 0), (1, 0, 0)])
        self.assertEqual(out["held"], [["Pipe"], ["Pipe"], ["Fuel"], ["Pipe"], ["Can"], ["Can"]])

    def test_a_cut_the_builder_cannot_make_is_refused_by_name(self):
        fuel = tube("Fuel", 5.5, 12.5, rmin=2.0)
        far = tube("Far", 0.5, 1.0, pos=(20.0, 0.0, 0.0), cuts=["Fuel"])
        self.assertIn("Far names Fuel as a body it is cut out of, and it does not touch it", built([fuel, far])["refused"])


class GeantFourRefusesIt(unittest.TestCase):

    def test_a_geant4_use_is_refused_by_name(self):
        import g4compile
        import g4study
        # The fuel keeps the Godiva connection's body name, so the compile reaches the cut.
        fuel = tube("Core", 5.5, 12.5, rmin=2.0)
        pipe = tube("Pipe", 0.635, 12.5, pos=(5.135, 0.0, 0.0), cuts=["Core"])
        data = study_with([fuel, pipe])
        data["engines"].append({"engine": "geant4", "usage": "per_step", "produces": [], "params": {}})
        folder = Path(tempfile.mkdtemp(prefix="test_cuts_study_"))
        path = folder / "godiva_cut.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        study = g4study.Study.load(str(path))
        self.assertTrue(any(u.engine == "geant4" for u in study.engine_uses))
        plan = g4compile.compile_study(study, study.spec())
        self.assertTrue(any(p.startswith("Pipe is cut out of Core, which Geant4 cannot transport") for p in plan.problems),
                        plan.problems)


if __name__ == "__main__":
    print("A BODY IS CUT OUT OF THE BODIES IT NAMES, EXACTLY, OR REFUSED BY NAME")
    unittest.main(verbosity=1)
