"""
Stage 9, M1-5 (Gate's word 838c1fcf): an engine is handed a body's volume at the geometry it is handed - the space its
cutters and its children take cut out there, not at the start. g4compile._live_snapshots copied each region shallowly,
so the volume it divided the mass by was the shape at geometry_at(t) less the START's `cut` (set once by
g4regions._cut_children from the written geometry). On 4228c1d KRUSTY's Fuel, grown into its eight heat-pipe holes,
was handed its mass over a volume 0.23 % larger than its cell at 900 s, and OpenMC's k read the whole K9 miss of
M1-4 from that (M1-5 step 2, branch 1). Here the transport cell's volume is said by hand, from the shapes, and the
mass the engine is handed in that cell is the body's. A handed geometry the rule cannot cut, where the written one
could be, is refused by name (R1).

    python tests/test_live_cut.py
"""
import copy
import math
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.chdir(ROOT)

import g4compile  # noqa: E402
import g4domain  # noqa: E402
import g4gen  # noqa: E402
import g4molecule  # noqa: E402
import g4motion  # noqa: E402
import g4regions  # noqa: E402
from test_domain_accuracy import coupled  # noqa: E402

CM = 0.01
# A fuel annulus, a solid pin cut out of it (wholly inside it, so the space it takes is a cylinder over the fuel's
# height), and in the pin a vapour core, its child.
FUEL = {"name": "Fuel", "shape": "tube", "unit": "cm", "mother": "World",
        "params": {"rmin": 2.0, "rmax": 5.5, "half_z": 12.5},
        "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm", "material": "G4_WATER", "sensitive": False}
PIN = {"name": "Pin", "shape": "tube", "unit": "cm", "mother": "World",
       "params": {"rmin": 0.0, "rmax": 0.5, "half_z": 30.0},
       "pos": {"x": 3.75, "y": 0.0, "z": 0.0}, "pos_unit": "cm", "cuts": ["Fuel"],
       "material": "G4_WATER", "sensitive": False}
VAPOUR = {"name": "Vapour", "shape": "tube", "unit": "cm", "mother": "Pin",
          "params": {"rmin": 0.0, "rmax": 0.4, "half_z": 20.0},
          "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm", "material": "G4_WATER", "sensitive": False}
# a second child of the pin, beyond the vapour's end as written
WICK = {"name": "Wick", "shape": "tube", "unit": "cm", "mother": "Pin",
        "params": {"rmin": 0.0, "rmax": 0.4, "half_z": 4.0},
        "pos": {"x": 0.0, "y": 0.0, "z": 25.0}, "pos_unit": "cm", "material": "G4_WATER", "sensitive": False}


def fuel_cell(half_z):
    """The fuel's cell: its annulus less the pin's cylinder, over its height (m3)."""
    return (math.pi * (5.5 ** 2 - 2.0 ** 2) - math.pi * 0.5 ** 2) * 2 * half_z * CM ** 3


def pin_cell(vapour_half_z):
    """The pin's cell: its cylinder less the vapour core (m3)."""
    return (math.pi * 0.5 ** 2 * 2 * 30.0 - math.pi * 0.4 ** 2 * 2 * vapour_half_z) * CM ** 3


def study(*more):
    config = g4gen.default_config()
    config["volumes"] = copy.deepcopy([FUEL, PIN, VAPOUR, *more])
    spec = g4regions.SystemSpec.from_config(config)
    for name in spec.regions:
        spec.regions[name].mixture = g4molecule.Mixture(
            [(g4molecule.lookup("Water"), 1)], density=1.0, specific_heat=1000.0)
    spec.conduction = False
    return spec


def handed(model, t, geometry_at=None):
    return {s.name: s for s in g4compile._live_snapshots(model, t, {}, geometry_at=geometry_at)}


class TheStartIsTheCell(unittest.TestCase):

    def test_the_written_geometry_is_cut_as_the_cell(self):
        spec = study()
        self.assertAlmostEqual(spec.regions["Fuel"].volume_m3() / fuel_cell(12.5), 1.0, places=13)
        self.assertAlmostEqual(spec.regions["Pin"].volume_m3() / pin_cell(20.0), 1.0, places=13)


class AMovedBodyIsHandedItsCellsVolume(unittest.TestCase):

    def test_a_body_grown_into_its_cutter_is_handed_its_cut_volume(self):
        spec = study()
        spec.regions["Fuel"].motions = [g4motion.Motion("params.half_z", "12.5 * (1 + 0.01 * t)")]
        model = coupled([g4domain.HeatLumped()], spec)
        snapshot = handed(model, 1)["Fuel"]
        self.assertAlmostEqual(snapshot.volume_m3 / fuel_cell(12.5 * 1.01), 1.0, places=13)
        # its mass, in that cell, is the body's
        self.assertAlmostEqual(snapshot.density * 1000.0 * fuel_cell(12.5 * 1.01) / spec.regions["Fuel"].mass_kg(),
                               1.0, places=13)

    def test_a_body_whose_child_is_stretched_is_handed_its_cut_volume(self):
        spec = study()
        spec.regions["Vapour"].motions = [g4motion.Motion("params.half_z", "20 * (1 + 0.01 * t)")]
        model = coupled([g4domain.HeatLumped()], spec)
        snapshot = handed(model, 1)["Pin"]
        self.assertAlmostEqual(snapshot.volume_m3 / pin_cell(20.0 * 1.01), 1.0, places=13)
        self.assertAlmostEqual(snapshot.density * 1000.0 * pin_cell(20.0 * 1.01) / spec.regions["Pin"].mass_kg(),
                               1.0, places=13)

    def test_the_geometry_an_engine_is_handed_is_the_one_cut(self):
        # an OpenMC connection's followed geometry (stage 9 M1-2c), handed as `geometry_at`
        spec = study()
        model = coupled([g4domain.HeatLumped()], spec)

        def followed(t):
            config = copy.deepcopy(spec.config)
            for volume in config["volumes"]:
                if volume["name"] == "Fuel":
                    volume["params"]["half_z"] = 12.5 * 1.02
                if volume["name"] == "Vapour":
                    volume["params"]["half_z"] = 20.0 * 1.03
            return config

        snapshots = handed(model, 1, followed)
        self.assertAlmostEqual(snapshots["Fuel"].volume_m3 / fuel_cell(12.5 * 1.02), 1.0, places=13)
        self.assertAlmostEqual(snapshots["Pin"].volume_m3 / pin_cell(20.0 * 1.03), 1.0, places=13)
        # the study itself is not moved: its regions keep the start's cut
        self.assertAlmostEqual(spec.regions["Fuel"].volume_m3() / fuel_cell(12.5), 1.0, places=13)
        self.assertAlmostEqual(spec.regions["Pin"].volume_m3() / pin_cell(20.0), 1.0, places=13)

    def test_a_body_nothing_moved_is_handed_its_mixtures_density(self):
        spec = study()
        model = coupled([g4domain.HeatLumped()], spec)
        for name, snapshot in handed(model, 1).items():
            self.assertEqual(snapshot.volume_m3, spec.regions[name].volume_m3())
            self.assertEqual(snapshot.density, spec.regions[name].mixture.density)

    def test_a_handed_geometry_the_rule_cannot_cut_is_refused(self):
        # R1 (Gate's word a8aba127): two children of the pin that meet only in the geometry an engine is handed - the
        # space they take of it cannot be told there, so no mass over a volume is handed
        spec = study(WICK)
        self.assertEqual(spec.nesting_refusals(), [])
        model = coupled([g4domain.HeatLumped()], spec)

        def met(t):
            config = copy.deepcopy(spec.config)
            for volume in config["volumes"]:
                if volume["name"] == "Wick":
                    volume["pos"]["z"] = 22.0
            return config

        with self.assertRaisesRegex(g4compile.SystemError, "cannot be cut: Vapour and Wick inside Pin overlap"):
            handed(model, 1, met)


if __name__ == "__main__":
    print("A MOVED BODY IS HANDED ITS CELL'S VOLUME")
    unittest.main(verbosity=1)
