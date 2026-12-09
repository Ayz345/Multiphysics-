"""
Stage 9, M1-2c (stage9_measurements/m1/m1_2/m1_2c/M1_2C_READING.md; Gate's ruling GATE_M1_2C_WORD_MSG.txt):
OpenMC's cells take the followed dimensions. An OpenMC connection stating `follow` is handed - its block alone - the
geometry with each followed body at the dimensions the expansion last handed (the coupled model's followed_dimensions,
in g4follow.FOLLOWED_UNIT), and its snapshots from that geometry: the density the mass over the followed volume, the
mass kept (M1c). meshfem and PointKinetics keep the coupled model's own geometry; the slots stay placed (M3-5's rule).

- F1: g4follow.followed_config sets a followed body's rmax, rmin and half_z from the handed dimensions, in its own unit;
  every other body, the slots' pipes among them, is untouched; the config handed in is not changed.
- F2: OpenMC's Fuel cell, built on the followed config, is bounded at the followed radii and half-height; each slot's
  cylinder is its pipe's, placed (built with OpenMC's Python in .venv-engines; no transport).
- F3: with nothing handed yet, the followed config is the placed one, and says so.
- F4: the OpenMC block's Fuel snapshot is at the followed volume, its mass the stated one, its density mass / volume.
- F5: through the real compile, the OpenMC block's geometry follows the handed dimensions; the coupled model's own
  geometry - meshfem's and PointKinetics' - stays placed.
- F6: refused by name - follow naming a body that is not a tube, on a connection whose geometry is not the app's, or a
  body the connection gives no matter.

    python tests/test_openmc_followed.py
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

import g4compile  # noqa: E402
import g4follow  # noqa: E402
import g4gen  # noqa: E402
import g4molecule  # noqa: E402
import g4regions  # noqa: E402
import g4study  # noqa: E402

ENGINES = ROOT / ".venv-engines" / "Scripts" / "python.exe"
PLACED = {"rmax": 5.5, "rmin": 2.0, "half_z": 12.5}            # the free run's Fuel, cm
HANDED = {"rmax": 5.507, "rmin": 2.003, "half_z": 12.515}      # a followed state, in FOLLOWED_UNIT (cm)
PIPE = {"rmin": 0.0, "rmax": 0.635, "half_z": 30.3054}


def fuel_and_pipe(unit="cm", fuel_shape="tube", cut=True):
    """Fuel, a tube at the origin as the free run's, and one heat pipe cut out of it across its outer surface - or,
    cut=False, placed apart and cutting nothing."""
    scale = {"cm": 1.0, "mm": 10.0}[unit]
    fuel_params = ({k: v * scale for k, v in PLACED.items()} if fuel_shape == "tube"
                   else {"half_x": 5.5 * scale, "half_y": 5.5 * scale, "half_z": 12.5 * scale})
    return {"volumes": [
        {"name": "Fuel", "shape": fuel_shape, "unit": unit, "mother": "World", "params": fuel_params,
         "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm", "material": "G4_WATER", "sensitive": True},
        {"name": "HeatPipe0", "shape": "tube", "unit": "cm", "mother": "World", "params": dict(PIPE),
         "pos": {"x": 5.169258 if cut else 30.0, "y": 0.0, "z": 10.1854}, "pos_unit": "cm",
         "material": "G4_WATER", "sensitive": True, **({"cuts": ["Fuel"]} if cut else {})}]}


def by_name(config):
    return {v["name"]: v for v in config["volumes"]}


class TheFollowedConfig(unittest.TestCase):

    def test_f1_a_followed_body_takes_the_handed_dimensions_in_its_own_unit(self):
        for unit, scale in (("cm", 1.0), ("mm", 10.0)):
            with self.subTest(unit=unit):
                placed = fuel_and_pipe(unit)
                before = json.dumps(placed, sort_keys=True)
                followed, said = g4follow.followed_config(placed, {"followed_dimensions": {"Fuel": HANDED}}, ["Fuel"])
                fuel = by_name(followed)["Fuel"]
                for key, value in HANDED.items():
                    self.assertAlmostEqual(fuel["params"][key], value * scale, places=12)
                self.assertEqual(by_name(followed)["HeatPipe0"], by_name(placed)["HeatPipe0"])
                self.assertEqual(json.dumps(placed, sort_keys=True), before)       # the config handed in, unchanged
                self.assertTrue(any("followed dimensions" in s and "Fuel" in s for s in said), said)

    def test_f3_nothing_handed_yet_is_the_placed_body_and_said(self):
        placed = fuel_and_pipe()
        followed, said = g4follow.followed_config(placed, {}, ["Fuel"])
        self.assertEqual(by_name(followed)["Fuel"]["params"], PLACED)
        self.assertTrue(any("as placed" in s for s in said), said)


def engines_have_openmc():
    if not ENGINES.exists():
        return False
    return subprocess.run([str(ENGINES), "-I", "-B", "-c", "import openmc"], capture_output=True).returncode == 0


HAVE = engines_have_openmc()

BUILD = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import openmc, g4follow, g4openmc_app
geometry, coefficients, options = json.loads(open(sys.argv[2]).read())
followed, _said = g4follow.followed_config(geometry, coefficients, ["Fuel"])
model = g4openmc_app.build_model(openmc, followed, options)
out = {}
for cell in model.geometry.get_all_cells().values():
    if cell.region is None:
        continue
    out[cell.name] = sorted({(type(s).__name__, round(float(s.coefficients.get("r", s.coefficients.get("z0", 0.0))), 9))
                             for s in cell.region.get_surfaces().values()
                             if type(s).__name__ in ("ZCylinder", "ZPlane")})
print(json.dumps(out))
"""


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class OpenMCsFuelCellIsBuiltFollowed(unittest.TestCase):

    def test_f2_the_fuel_cell_at_the_followed_dimensions_the_slot_placed(self):
        folder = Path(tempfile.mkdtemp(prefix="test_openmc_followed_"))
        job = folder / "job.json"
        options = {"regions": {"Fuel": {"material_id": 1, "nuclides": {"U235": 1.0}},
                               "HeatPipe0": {"material_id": 2, "nuclides": {"Fe56": 1.0}}}, "where": ["Fuel"]}
        job.write_text(json.dumps([fuel_and_pipe(), {"followed_dimensions": {"Fuel": HANDED}}, options]))
        done = subprocess.run([str(ENGINES), "-I", "-B", "-c", BUILD, str(ROOT), str(job)], capture_output=True, text=True,
                              timeout=300)
        if done.returncode:
            raise AssertionError(done.stderr[-1500:])
        cells = json.loads(done.stdout.strip().splitlines()[-1])
        fuel = {tuple(s) for s in cells["Fuel"]}
        for surface in (("ZCylinder", HANDED["rmax"]), ("ZCylinder", HANDED["rmin"]),
                        ("ZPlane", -HANDED["half_z"]), ("ZPlane", HANDED["half_z"])):
            self.assertIn((surface[0], round(surface[1], 9)), fuel, cells["Fuel"])
        self.assertIn(("ZCylinder", PIPE["rmax"]), fuel)              # the slot: the pipe's placed cylinder
        self.assertNotIn(("ZCylinder", PLACED["rmax"]), fuel)


def two_body_spec():
    spec = g4regions.SystemSpec.from_config(dict(g4gen.default_config(), volumes=fuel_and_pipe()["volumes"]))
    spec.regions["Fuel"].mixture = g4molecule.Mixture([(g4molecule.lookup("U"), 1)], density=17.5)
    spec.regions["HeatPipe0"].mixture = g4molecule.Mixture([(g4molecule.lookup("Fe"), 1)], density=7.8)
    return spec


def connection(**changes):
    folder = Path(tempfile.mkdtemp(prefix="test_openmc_followed_conn_"))
    path = folder / "openmc_followed.json"
    stated = {"geometry": "app", "where": ["Fuel"], "source_rate": 1.0, "batches": 60, "inactive": 20,
              "particles": 1000, "follow": ["Fuel"],
              "regions": {"Fuel": {"material_id": 1, "nuclides": {"U235": 1.0}},
                          "HeatPipe0": {"material_id": 2, "nuclides": {"Fe56": 1.0}}}}
    stated.update(changes)
    path.write_text(json.dumps({k: v for k, v in stated.items() if v is not None}))
    return path


def compiled(spec, **changes):
    study = g4study.Study("followed")
    study.engine_uses = [g4study.EngineUse("openmc", usage="per_step", produces=["k_eff"],
                                           params={"config": str(connection(**changes))})]
    study.engine_uses[0].pinned = True
    return g4compile.compile_study(study, spec)


class TheOpenMCBlockAloneFollows(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.spec = two_body_spec()
        cls.plan = compiled(cls.spec)
        cls.block = next(iter(cls.plan.engines.values()), None)
        cls.coupled = cls.plan.model.blocks["model"]

    def handed(self):
        self.coupled.coefficients["followed_dimensions"] = {"Fuel": dict(HANDED)}

    def tearDown(self):
        self.coupled.coefficients.pop("followed_dimensions", None)

    def test_f5_the_openmc_blocks_geometry_follows_and_the_models_own_stays_placed(self):
        self.assertIsNotNone(self.block, self.plan.problems)
        self.handed()
        followed = by_name(self.block.geometry_at(0.0))["Fuel"]["params"]
        self.assertEqual({k: followed[k] for k in HANDED}, HANDED)
        self.assertEqual(by_name(self.coupled.geometry_at(0.0))["Fuel"]["params"], PLACED)

    def test_f4_its_fuel_snapshot_is_at_the_followed_volume_its_mass_kept(self):
        self.assertIsNotNone(self.block, self.plan.problems)
        placed = {s.name: s for s in self.block.snapshot_at(0.0, {})}["Fuel"]
        self.handed()
        fuel = {s.name: s for s in self.block.snapshot_at(0.0, {})}["Fuel"]
        self.assertGreater(fuel.volume_m3, placed.volume_m3)
        self.assertEqual(fuel.mass_kg, placed.mass_kg)                                 # the mass kept (M1c)
        self.assertTrue(math.isclose(fuel.density, fuel.mass_kg / fuel.volume_m3 / 1000.0, rel_tol=1e-15))
        self.assertLess(fuel.density, placed.density)


class AFollowThatCannotBeIsRefusedByName(unittest.TestCase):

    def test_f6_a_body_that_is_not_a_tube(self):
        spec = g4regions.SystemSpec.from_config(dict(g4gen.default_config(),
                                                     volumes=fuel_and_pipe(fuel_shape="box", cut=False)["volumes"]))
        for name in ("Fuel", "HeatPipe0"):
            spec.regions[name].mixture = g4molecule.Mixture([(g4molecule.lookup("Fe"), 1)], density=7.8)
        said = " ".join(compiled(spec).problems)
        self.assertIn("follow", said)
        self.assertIn("Fuel is a box", said)

    def test_f6_a_connection_whose_geometry_is_not_the_apps(self):
        said = " ".join(compiled(two_body_spec(), geometry=None, model="examples/engines/openmc_model.xml").problems)
        self.assertIn("follow", said)
        self.assertIn("the app's", said)

    def test_f6_a_body_the_connection_gives_no_matter(self):
        said = " ".join(compiled(two_body_spec(), follow=["Shield"]).problems)
        self.assertIn("follow", said)
        self.assertIn("Shield", said)


if __name__ == "__main__":
    print("OPENMC'S CELLS TAKE THE FOLLOWED DIMENSIONS, ITS BLOCK ALONE")
    unittest.main(verbosity=1)
