"""
Stage 9, M1-2e-2 (C:/dev/stage9_measurements/m1/m1_2/m1_2e/M1_2E_READING.md (a), F1, F2; Gate's (h),
GATE_M1_2E_WORD_MSG.txt): the live OpenMC's heating on a mesh, for a geometry the app describes. The connection states
regions.<body>.meshes.heat_source = {"cylindrical": {"r_bins", "phi_bins", "z_bins"}, "coverage": <least fraction>};
the bridge BUILDS the tally - a CylindricalMesh over the body's OWN cell as built this call (the followed dimensions,
M1-2c), centred on it, with a MeshFilter and a CellFilter of that cell, so it is the heat IN the body (the shape of
record's quantity, make_heat_shape.py's "shape fuel") - and the meshes door reads it back by its name. Each call says
the fraction of the cell's heating the mesh holds, and below the stated fraction refuses it by name. Built with
OpenMC's Python (.venv-engines), no transport.

- B1: at the placed dimensions the built grid is the shape of record's (r 2.0-5.5 cm in 7, phi in 64, z -12.5..12.5 cm
  in 25, about the fuel's centre): a MeshFilter and the Fuel cell's CellFilter, scored heating-local.
- B2 (h): under followed dimensions the grid follows the cell - r from the followed rmin to rmax, z +/- the followed
  half_z, the same bin counts, centred on the body as placed.
- B3: refused by name - a tally id with a grid; an origin with a grid (the body's centre is the origin); a grid on a
  body that is not a tube; a bin count that is not a positive whole number; no coverage stated, or one outside (0, 1].
- B4: the door reads the built tally back (a stood-in statepoint over the built tally): the bins' cloud, 11,200
  points in the body's own frame inside its tube, their measures the tube's volume, the values the bins' watts.
- B5 (h): the coverage is said - the mesh's watts over the cell tally's - and below the stated fraction refused.

    python tests/test_openmc_mesh_built.py
"""
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from test_openmc_app import ENGINES, HAVE  # noqa: E402

R_RECORD = [2.0 + 0.5 * i for i in range(8)]               # make_heat_shape.py's R_GRID_CM
Z_RECORD = [-12.5 + 1.0 * i for i in range(26)]            # its Z_GRID_CM, about the fuel's centre
GRID = {"r_bins": 7, "phi_bins": 64, "z_bins": 25}
EV = 1.602176634e-19

BUILT = r"""
import json, math, sys
sys.path.insert(0, sys.argv[1])
import numpy, openmc, g4native, g4openmc_app
geometry, options, cell_watts = json.loads(open(sys.argv[2]).read())
try:
    model = g4openmc_app.build_model(openmc, geometry, options)
except g4openmc_app.AppGeometryError as error:
    print(json.dumps({"refused": str(error)})); raise SystemExit
out = {"tallies": []}
fuel = next(c for c in model.geometry.get_all_cells().values() if c.name == "Fuel")
for t in model.tallies:
    meshed = [f for f in t.filters if isinstance(f, openmc.MeshFilter)]
    entry = {"id": t.id, "name": t.name, "scores": list(t.scores), "filters": [type(f).__name__ for f in t.filters],
             "cells": [int(b) for f in t.filters if isinstance(f, openmc.CellFilter) for b in f.bins]}
    if meshed:
        m = meshed[0].mesh
        entry.update({"mesh": type(m).__name__, "r": [float(v) for v in m.r_grid], "z": [float(v) for v in m.z_grid],
                      "phi": [float(v) for v in m.phi_grid], "origin": [float(v) for v in m.origin]})
    out["tallies"].append(entry)
out["fuel_cell"] = fuel.id
stated = options["regions"]["Fuel"]["meshes"]["heat_source"]
mesh_tally = next((t for t in model.tallies if any(isinstance(f, openmc.MeshFilter) for f in t.filters)), None)
if mesh_tally is not None:
    m = next(f for f in mesh_tally.filters if isinstance(f, openmc.MeshFilter)).mesh
    means = numpy.asarray(m.volumes, dtype=float).flatten(order="F")      # a stand-in: each bin's score its cm3
    mesh_tally.get_values = lambda scores, value: means.copy()

    class StandIn:
        def get_tally(self, id=None, name=None):
            if (id is not None and id == mesh_tally.id) or (name is not None and name == mesh_tally.name):
                return mesh_tally
            raise LookupError(f"no tally id={id} name={name}")
    try:
        field = g4native.openmc_mesh_field(StandIn(), openmc, "heat_source", "Fuel", stated, "heating-local", 1.0)
        out["field"] = {"n": len(field["values"]), "total": math.fsum(field["values"]),
                        "points": field["mesh"]["points"], "measures": math.fsum(field["mesh"]["measures"])}
        try:
            out["said"] = g4native.mesh_coverage(field, cell_watts, stated, "Fuel")
        except ValueError as error:
            out["coverage_refused"] = str(error)
    except Exception as error:
        out["door"] = f"{type(error).__name__}: {error}"
print(json.dumps(out))
"""


def fuel(rmin=2.0, rmax=5.5, half_z=12.5, shape="tube", z=0.0):
    params = {"rmin": rmin, "rmax": rmax, "half_z": half_z} if shape == "tube" else {"rmin": 0.0, "rmax": rmax}
    return {"name": "Fuel", "shape": shape, "unit": "cm", "mother": "World", "params": params,
            "pos": {"x": 0.0, "y": 0.0, "z": z}, "pos_unit": "cm"}


def built(body=None, cell_watts=None, **stated):
    body = body or fuel()
    meshed = dict({"cylindrical": dict(GRID), "coverage": 0.999}, **stated)
    meshed = {k: v for k, v in meshed.items() if v is not None}
    options = {"geometry": "app", "where": ["Fuel"],
               "regions": {"Fuel": {"material_id": 1, "nuclides": {"U235": 0.93, "U238": 0.07},
                                    "tallies": {"heat_source": 2}, "meshes": {"heat_source": meshed}}}}
    folder = Path(tempfile.mkdtemp(prefix="test_openmc_mesh_built_"))
    job = folder / "job.json"
    job.write_text(json.dumps([{"volumes": [body]}, options, cell_watts]))
    done = subprocess.run([str(ENGINES), "-I", "-c", BUILT, str(ROOT), str(job)], capture_output=True, text=True,
                          timeout=300)
    if done.returncode:
        raise AssertionError(done.stderr[-1500:])
    return json.loads(done.stdout.strip().splitlines()[-1])


def mesh_tally(out):
    found = [t for t in out["tallies"] if "MeshFilter" in t["filters"]]
    if len(found) != 1:
        raise AssertionError(f"one mesh tally is built, not {len(found)}: {out}")
    return found[0]


def close(a, b):
    return len(a) == len(b) and all(abs(x - y) <= 1e-12 * max(1.0, abs(y)) for x, y in zip(a, b))


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class TheMeshTallyIsBuiltOverTheCell(unittest.TestCase):

    def test_b1_at_the_placed_dimensions_it_is_the_shape_of_records_grid(self):
        out = built()
        self.assertNotIn("refused", out, out)
        tally = mesh_tally(out)
        self.assertEqual(tally["mesh"], "CylindricalMesh")
        self.assertEqual(tally["filters"], ["MeshFilter", "CellFilter"])
        self.assertEqual(tally["cells"], [out["fuel_cell"]])
        self.assertEqual(tally["scores"], ["heating-local"])
        self.assertTrue(close(tally["r"], R_RECORD), tally["r"])
        self.assertTrue(close(tally["z"], Z_RECORD), tally["z"])
        self.assertTrue(close(tally["phi"], [2 * math.pi * k / 64 for k in range(65)]), tally["phi"])
        self.assertEqual(tally["origin"], [0.0, 0.0, 0.0])

    def test_b2_under_followed_dimensions_the_grid_follows_the_cell(self):
        out = built(fuel(rmin=2.013, rmax=5.537, half_z=12.584, z=3.0))
        tally = mesh_tally(out)
        self.assertTrue(close(tally["r"], [2.013 + (5.537 - 2.013) * i / 7 for i in range(8)]), tally["r"])
        self.assertTrue(close(tally["z"], [-12.584 + 2 * 12.584 * i / 25 for i in range(26)]), tally["z"])
        self.assertEqual(tally["origin"], [0.0, 0.0, 3.0])


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class WhatIsNotABuiltMeshIsRefused(unittest.TestCase):

    def test_b3_refused_by_name(self):
        cases = [("a tally id with a grid", {"tally": 7}, None, "tally"),
                 ("an origin with a grid", {"origin": [0.0, 0.0, 0.0]}, None, "origin"),
                 ("a grid on a sphere", {}, fuel(shape="sphere", rmax=5.5), "tube"),
                 ("a bin count of 0", {"cylindrical": dict(GRID, r_bins=0)}, None, "r_bins"),
                 ("a bin count of 2.5", {"cylindrical": dict(GRID, z_bins=2.5)}, None, "z_bins"),
                 ("no coverage", {"coverage": None}, None, "coverage"),
                 ("a coverage above 1", {"coverage": 1.5}, None, "coverage")]
        for what, stated, body, word in cases:
            with self.subTest(what):
                out = built(body, **stated)
                self.assertIn("refused", out, out)
                self.assertIn("Fuel", out["refused"])
                self.assertIn(word, out["refused"])


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class TheDoorReadsTheBuiltTallyBack(unittest.TestCase):

    def test_b4_the_bins_cloud_in_the_bodys_frame(self):
        rmin, rmax, hz = 2.013, 5.537, 12.584
        out = built(fuel(rmin=rmin, rmax=rmax, half_z=hz, z=3.0), cell_watts=1.0)
        self.assertNotIn("door", out, out.get("door"))
        self.assertIn("field", out, out)                         # read back through the door, as the bins' cloud
        field = out["field"]
        self.assertEqual(field["n"], 7 * 64 * 25)
        radii = [math.hypot(p[0], p[1]) for p in field["points"]]
        self.assertTrue(rmin / 100 < min(radii) and max(radii) < rmax / 100, (min(radii), max(radii)))
        self.assertLess(max(abs(p[2]) for p in field["points"]), hz / 100)          # the body's frame, not the model's
        volume = math.pi * (rmax ** 2 - rmin ** 2) * 2 * hz
        self.assertAlmostEqual(field["measures"] / (volume * 1e-6), 1.0, places=9)
        self.assertAlmostEqual(field["total"] / (volume * EV), 1.0, places=9)


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class TheCoverageIsSaid(unittest.TestCase):

    def test_b5_said_and_below_the_stated_fraction_refused(self):
        volume = math.pi * (5.5 ** 2 - 2.0 ** 2) * 25.0
        whole = volume * EV
        out = built(cell_watts=whole / 0.9995)                  # the mesh holds 0.9995 of the cell's heating
        self.assertIn("said", out, out)
        self.assertIn("0.9995", out["said"])
        self.assertIn("Fuel", out["said"])
        out = built(cell_watts=whole / 0.95)
        self.assertIn("coverage_refused", out, out)
        self.assertIn("0.95", out["coverage_refused"])
        self.assertIn("0.999", out["coverage_refused"])


if __name__ == "__main__":
    print("THE LIVE OPENMC'S HEATING MESH IS BUILT OVER THE BODY'S OWN CELL, AND ITS COVERAGE SAID")
    unittest.main(verbosity=1)
