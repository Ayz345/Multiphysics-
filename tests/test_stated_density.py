"""
Stage 8, M2-14e (Gate's ruling of 01:49): an engine is handed the density the user stated, as a double, when nothing
moved it. g4compile._live_snapshots had taken the body's mass (its stated density times its stated volume) and
divided it back by the volume - a round trip that does not give the density back to the last bit. On ea92bff the
KRUSTY study's route handed 8.969999999999999 where the study states 8.97, 1.89 where it states 1.8900000000000001,
in seventeen of its forty-one bodies, and OpenMC's random walk moved with them. A body whose volume moved (M1c: the
mass kept, the density the mass over the new volume) and a body with an inventory (its summed mass over its volume)
are handed mass over volume, as before.

    python tests/test_stated_density.py
"""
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
import g4motion  # noqa: E402
import g4study  # noqa: E402
from test_domain_accuracy import coupled, specimen  # noqa: E402


class AStatedDensityIsHandedAsStated(unittest.TestCase):

    def test_every_krusty_body_is_handed_the_density_its_study_states(self):
        # the app's own run (g4studytypes.run_study), OpenMC's evaluate replaced by one that records what it is handed
        import g4engine
        import g4native
        import g4studytypes
        from unittest.mock import patch
        seen = []

        def evaluate(adapter, request, ctx=None):
            seen.append(list(request.regions))
            return g4engine.Response({("k_eff", None): 1.0},
                                     coefficients={"monte_carlo_std_dev": {"k_eff": 0.001}})

        study = g4study.Study.load(str(ROOT / "examples" / "engines" / "krusty_study.json"))
        spec = study.spec()
        with patch.object(g4native.OpenMCAdapter, "evaluate", evaluate), \
                patch.object(g4native.OpenMCAdapter, "available", lambda adapter: (True, "")), \
                patch.object(g4native.OpenMCAdapter, "prepare", lambda adapter, ctx=None: None):
            g4studytypes.run_study(study, spec)
        (handed,) = seen
        self.assertEqual(len(handed), 41)
        # as doubles: no round, no isclose
        changed = [s.name for s in handed if s.density != spec.regions[s.name].mixture.density]
        self.assertEqual(changed, [])

    def test_a_body_nothing_moved_is_handed_its_mixtures_density(self):
        spec = specimen()
        model = coupled([g4domain.HeatLumped()], spec)
        (snapshot,) = g4compile._live_snapshots(model, 0, {})
        self.assertEqual(snapshot.density, spec.regions["Body"].mixture.density)


class WhatMovedIsHandedMassOverVolume(unittest.TestCase):
    """Kept as it was: the exact path is taken only when neither the mass nor the volume moved."""

    def test_a_body_whose_volume_moved_keeps_its_mass_over_the_new_volume(self):
        spec = specimen()
        spec.regions["Body"].motions = [g4motion.Motion("params.half_z", "5 * (1 + t)")]
        model = coupled([g4domain.HeatLumped()], spec)
        (snapshot,) = g4compile._live_snapshots(model, 1, {})
        self.assertNotEqual(snapshot.volume_m3, spec.regions["Body"].volume_m3())
        self.assertEqual(snapshot.mass_kg, spec.regions["Body"].mass_kg())
        self.assertEqual(snapshot.density, snapshot.mass_kg / snapshot.volume_m3 / 1000.0)

    def test_a_body_with_an_inventory_is_handed_its_summed_mass_over_its_volume(self):
        spec = specimen()
        spec.transients = ["Hydrogen", "Dissolved oxygen"]
        model = coupled([g4domain.SpeciesInventory(), g4domain.HeatLumped()], spec)
        y = model.initial_state()
        base = model.find("moles", "Body")
        water = y[base]
        y[base] = 0.0
        y[base + model.species.index("Hydrogen")] = water
        y[base + model.species.index("Dissolved oxygen")] = water / 2
        model.outputs(1, y, {})
        (snapshot,) = g4compile._live_snapshots(model, 1, {})
        self.assertEqual(snapshot.density, snapshot.mass_kg / snapshot.volume_m3 / 1000.0)


if __name__ == "__main__":
    print("A STATED DENSITY IS HANDED AS STATED; WHAT MOVED IS HANDED MASS OVER VOLUME")
    unittest.main(verbosity=1)
