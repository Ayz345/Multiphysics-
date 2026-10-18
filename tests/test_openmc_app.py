"""
Stage 8, M1b (Gate's ruling 3): an OpenMC model built from the app's own bodies - the CSG, the placement, the cut of a
child out of its mother, the vacuum-bounded void, the tallies - and what is refused by name. No transport runs here:
the model is built under .venv-engines (which has OpenMC's Python API) and read back. The k comparison is the solver
tier's `openmc_app` (tests/check_openmc_app.py).

    python tests/test_openmc_app.py
"""
import json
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

import g4native  # noqa: E402
import g4openmc_app  # noqa: E402

ENGINES = ROOT / ".venv-engines" / "Scripts" / "python.exe"
CORE = {"name": "Core", "shape": "sphere", "unit": "cm", "params": {"rmin": 0.0, "rmax": 8.7407}}
REGIONS = {"Core": {"material_id": 1, "nuclides": {"U234": 0.0102, "U235": 0.9371, "U238": 0.0527},
                    "tallies": {"neutron_flux": 1, "heat_source": 2, "power_density": 2}}}


def engines_have_openmc():
    if not ENGINES.exists():
        return False
    return subprocess.run([str(ENGINES), "-I", "-c", "import openmc"], capture_output=True).returncode == 0


HAVE = engines_have_openmc()

BUILD = """
import json, sys
sys.path.insert(0, sys.argv[1])
import openmc, g4openmc_app
geometry, options = json.loads(open(sys.argv[2]).read())
try:
    model = g4openmc_app.build_model(openmc, geometry, options)
except g4openmc_app.AppGeometryError as error:
    print(json.dumps({"refused": str(error)})); raise SystemExit
cells = model.geometry.get_all_cells()
out = {"cells": {}, "tallies": [], "source": list(model.settings.source[0].space.xyz)}
for cid, cell in sorted(cells.items()):
    surfaces = sorted({(type(s).__name__, s.boundary_type, tuple(round(float(c), 9) for c in s.coefficients.values()))
                       for s in cell.region.get_surfaces().values()}) if cell.region is not None else []
    out["cells"][cell.name] = {"id": cid, "fill": cell.fill.id if cell.fill is not None else None,
                               "surfaces": surfaces}
for t in model.tallies:
    out["tallies"].append([t.id, t.scores, [f.bins.tolist() for f in t.filters]])
print(json.dumps(out))
"""


def built(volumes, regions=REGIONS):
    folder = Path(tempfile.mkdtemp(prefix="test_openmc_app_"))
    job = folder / "job.json"
    job.write_text(json.dumps([{"volumes": volumes}, {"regions": regions, "where": [volumes[0]["name"]]}]))
    done = subprocess.run([str(ENGINES), "-I", "-c", BUILD, str(ROOT), str(job)], capture_output=True, text=True,
                          timeout=120)
    if done.returncode:
        raise AssertionError(done.stderr[-800:])
    return json.loads(done.stdout.strip().splitlines()[-1])


class TheBodiesAsCsg(unittest.TestCase):
    """g4openmc_app.bodies: the standard library alone, so tested in the app's own Python."""

    def test_a_sphere_in_cm_at_its_place(self):
        moved = dict(CORE, pos={"x": 1.0, "y": -2.0, "z": 3.0}, pos_unit="cm")
        ((name, shape, centre, dims, mother),) = g4openmc_app.bodies({"volumes": [moved]})
        self.assertEqual((name, shape, mother), ("Core", "sphere", None))
        self.assertEqual([round(c, 12) for c in centre], [1.0, -2.0, 3.0])
        self.assertEqual(dims, (8.7407, 0.0))

    def test_units_and_a_tube_and_a_box(self):
        tube = {"name": "Pin", "shape": "tube", "unit": "mm", "params": {"rmin": 1.0, "rmax": 5.0, "half_z": 20.0}}
        box = {"name": "Can", "shape": "box", "unit": "m", "params": {"half_x": 0.1, "half_y": 0.2, "half_z": 0.3}}
        found = {b[0]: b for b in g4openmc_app.bodies({"volumes": [tube, box]})}
        self.assertEqual(found["Pin"][3], (0.5, 0.1, 2.0))
        self.assertEqual([round(v, 12) for v in found["Can"][3]], [10.0, 20.0, 30.0])

    def test_a_turned_body_is_refused_by_name(self):
        turned = dict(CORE, rotation={"axis": [0, 0, 1], "angle": 30})
        with self.assertRaises(g4openmc_app.AppGeometryError) as caught:
            g4openmc_app.bodies({"volumes": [turned]})
        self.assertIn("Core is turned", str(caught.exception))

    def test_a_part_or_a_mesh_is_refused_by_name(self):
        for shape in ("cad", "mesh"):
            with self.assertRaises(g4openmc_app.AppGeometryError) as caught:
                g4openmc_app.bodies({"volumes": [{"name": "Part", "shape": shape, "params": {}}]})
            self.assertIn(f"Part is a {shape}", str(caught.exception))

    def test_a_nuclide_the_library_lacks_is_named(self):
        folder = Path(tempfile.mkdtemp(prefix="test_openmc_app_xs_"))
        xs = folder / "cross_sections.xml"
        xs.write_text('<?xml version="1.0"?><cross_sections>'
                      '<library materials="U235" path="U235.h5" type="neutron"/>'
                      '<library materials="U238" path="U238.h5" type="neutron"/></cross_sections>')
        self.assertEqual(g4openmc_app.lacking(["U235", "Mo92", "U238", "Be9"], str(xs)), ["Be9", "Mo92"])


class TheConnection(unittest.TestCase):

    def adapter(self, **options):
        folder = Path(tempfile.mkdtemp(prefix="test_openmc_app_conn_"))
        config = folder / "openmc.json"
        config.write_text(json.dumps(options))
        return g4native.OpenMCAdapter("openmc", {"config": str(config), "workdir": str(folder)})

    def test_an_app_geometry_names_no_model_and_is_no_reference_case(self):
        app = self.adapter(geometry="app", regions=REGIONS, source_rate=1e12, batches=10, inactive=2, particles=100)
        options = app.options()
        self.assertNotIn("model", app.required_keys(options))
        self.assertEqual(app.unstated(), [])
        self.assertFalse(app.is_reference_case(options))
        filed = self.adapter(model="godiva_model.xml", regions=REGIONS, source_rate=1e12)
        self.assertIn("model", filed.required_keys(filed.options()))
        self.assertTrue(filed.is_reference_case(filed.options()))

    def test_a_moved_body_is_followed_and_a_turned_one_refused(self):
        app = self.adapter(geometry="app", regions=REGIONS, source_rate=1e12, batches=10, inactive=2, particles=100)
        moved = dict(CORE, pos={"x": 4.0})
        self.assertEqual(app.refuses(["Core"], {"volumes": [moved]}), "")
        turned = dict(CORE, rotation={"axis": [0, 0, 1], "angle": 30})
        self.assertIn("Core is turned", app.refuses(["Core"], {"volumes": [turned]}))

    def test_a_model_file_under_a_placed_body_is_still_refused(self):
        filed = self.adapter(model="godiva_model.xml", regions=REGIONS, source_rate=1e12, fixed_geometry=True)
        said = filed.refuses(["Core"], {"volumes": [dict(CORE, pos={"x": 4.0})]})
        self.assertIn("Core", said)
        self.assertTrue(said)


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class TheModelBuilt(unittest.TestCase):

    def test_godiva_from_an_app_sphere(self):
        out = built([CORE])
        core = out["cells"]["Core"]
        self.assertEqual((core["id"], core["fill"]), (1, 1))
        self.assertEqual(core["surfaces"], [["Sphere", "transmission", [0.0, 0.0, 0.0, 8.7407]]])
        void = out["cells"]["void"]
        self.assertIsNone(void["fill"])
        self.assertEqual({s[1] for s in void["surfaces"] if s[0] != "Sphere"}, {"vacuum"})
        self.assertEqual(sorted((t[0], t[1]) for t in out["tallies"]), [(1, ["flux"]), (2, ["heating-local"])])
        self.assertEqual(out["source"], [0.0, 0.0, 0.0])

    def test_a_child_is_cut_out_of_its_mother(self):
        mother = {"name": "Can", "shape": "box", "unit": "cm", "params": {"half_x": 20, "half_y": 20, "half_z": 20}}
        child = dict(CORE, mother="Can", pos={"x": 2.0})
        regions = {"Can": {"material_id": 2, "nuclides": {"U238": 1.0}}, "Core": REGIONS["Core"]}
        out = built([mother, child], regions)
        can = out["cells"]["Can"]
        self.assertIn(["Sphere", "transmission", [2.0, 0.0, 0.0, 8.7407]], can["surfaces"])

    def test_a_body_without_a_material_is_refused(self):
        other = {"name": "Reflector", "shape": "sphere", "unit": "cm", "params": {"rmin": 9.0, "rmax": 12.0}}
        out = built([CORE, other])
        self.assertIn("Reflector: a body of the geometry the connection gives no material", out["refused"])


if __name__ == "__main__":
    print("AN OPENMC MODEL IS BUILT FROM THE APP'S OWN BODIES, OR REFUSED BY NAME")
    unittest.main(verbosity=1)
