"""
Reviewer's repro, stage 8 review 33: M1, round 1 (2bc1df3; main 03d5da4).

    python tests/repro_stage8_review33.py

Both tests FAIL on 03d5da4. No window. It needs OpenMC: run from Windows it
runs itself again in WSL (Ubuntu-24.04, /opt/conda/envs/omc/bin/python - the
interpreter examples/engines/openmc_wsl.json names); in a Python that has
OpenMC it runs here. Nothing is transported: it asks the built cells which of
them hold a point.

  AI1  g4openmc_app.build_model cuts a child out of its mother's region, and
       the void out of the TOP-LEVEL bodies only. A child in its hollow
       mother's bore (the bore is not the mother's region) is therefore in the
       void too - two cells hold the rod's points. OpenMC's own geometry_debug
       stops on it ("Overlapping cells detected"), and in transport an HEU rod
       in a can's bore gave k 0.90094 +/- 0.00147 as the can's child against
       0.92027 +/- 0.00161 with the World as its mother: 1933 pcm, ~9 sigma,
       nothing said (keep/s8_m1_r1_csg_transport.txt).
  AI2  a box child sticking out of its box mother, which the compile allows
       (cut by its part inside, and said; the Geant4 engine refuses it), is
       built whole: its part outside the mother is in its cell AND the void.
"""

import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

DISTRIBUTION = "Ubuntu-24.04"
WSL_PYTHON = "/opt/conda/envs/omc/bin/python"

try:
    import openmc  # noqa: F401
    HAVE_OPENMC = True
except ImportError:
    HAVE_OPENMC = False


def body(name, shape, params, mother="World", pos=(0.0, 0.0, 0.0)):
    return {"name": name, "shape": shape, "mother": mother, "unit": "cm", "params": params,
            "pos": {"x": pos[0], "y": pos[1], "z": pos[2]}, "pos_unit": "cm", "material": "G4_WATER"}


def holders(volumes, point):
    import openmc
    import g4openmc_app
    geometry = {"world": {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0, "unit": "m", "material": "G4_AIR"},
                "volumes": volumes}
    mapping = {v["name"]: {"material_id": i + 1, "cell_id": i + 1, "nuclides": {"U235": 1.0}}
               for i, v in enumerate(volumes)}
    model = g4openmc_app.build_model(openmc, geometry, {"regions": mapping})
    return sorted(c.name for c in model.geometry.get_all_cells().values() if point in c.region)


@unittest.skipUnless(HAVE_OPENMC, "needs OpenMC - run from Windows, it runs itself in WSL")
class AI1AChildInItsMothersBore(unittest.TestCase):

    def test_one_cell_holds_the_rod(self):
        cells = holders([body("Fuel", "tube", {"rmin": 1.0, "rmax": 5.0, "half_z": 10.0}),
                          body("Rod", "tube", {"rmin": 0.0, "rmax": 0.8, "half_z": 10.0}, mother="Fuel")],
                         (0.0, 0.0, 0.0))
        self.assertEqual(cells, ["Rod"], f"the rod's centre is held by {cells}")


@unittest.skipUnless(HAVE_OPENMC, "needs OpenMC - run from Windows, it runs itself in WSL")
class AI2AChildStickingOutOfItsMother(unittest.TestCase):

    def test_its_part_outside_is_one_cell_or_refused(self):
        import g4openmc_app
        try:
            cells = holders([body("Mother", "box", {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0}),
                             body("Sticks", "box", {"half_x": 2.0, "half_y": 2.0, "half_z": 2.0},
                                  mother="Mother", pos=(4.0, 0.0, 0.0))],
                            (5.5, 0.0, 0.0))
        except g4openmc_app.AppGeometryError:
            return                                      # refused by name
        self.assertLessEqual(len(cells), 1, f"a point of the child outside its mother is held by {cells}")


if __name__ == "__main__":
    if not HAVE_OPENMC and os.name == "nt":
        import g4native
        here = g4native.wsl_path(os.path.abspath(__file__))
        print(f"no OpenMC here: running in WSL ({DISTRIBUTION}, {WSL_PYTHON})", flush=True)
        done = subprocess.run(["wsl.exe", "-d", DISTRIBUTION, "--", WSL_PYTHON, "-W", "ignore", here])
        sys.exit(done.returncode)
    print("STAGE 8 M1 ROUND-1 FINDINGS (review 33)")
    unittest.main(verbosity=1)
