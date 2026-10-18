"""
Stage 8, M1a (Gate's ruling 3): CalculiX's displacement as three components, and the free thermal expansion of a body
the app meshes itself - the deck, its holds against rigid motion, and the refusals. The solve itself, against its
closed form, is the solver tier's `free_expansion` (tests/check_free_expansion.py).

    python tests/test_displacement_vector.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4catalog  # noqa: E402
import g4native  # noqa: E402

try:
    import g4volmesh
    import gmsh  # noqa: F401
    HAVE_GMSH = True
except ImportError:
    HAVE_GMSH = False

BALL = {"name": "Ball", "shape": "sphere", "unit": "m", "params": {"rmin": 0.0, "rmax": 0.05}}
CONSTANTS = dict(expansion=1.0e-5, youngs_modulus=2.0e11, poisson_ratio=0.3, reference=300.0)


class TheQuantity(unittest.TestCase):

    def test_three_components_in_metres_beside_the_magnitude(self):
        vector = g4catalog.QUANTITIES["displacement_vector"]
        self.assertEqual((vector.unit, vector.components), ("m", 3))
        magnitude = g4catalog.QUANTITIES["displacement"]
        self.assertEqual((magnitude.unit, magnitude.components), ("m", 1))

    def test_offered_by_calculix_and_meshfem(self):
        engines = {e.id: e for e in g4catalog.ENGINES}
        self.assertIn("displacement_vector", engines["fem"].modes["per_step"])
        self.assertIn("displacement_vector", engines["fem"].modes["post"])
        self.assertIn("displacement_vector", engines["meshfem"].modes["precompute"])
        self.assertIn("displacement_vector", g4native.CalculixAdapter.PRODUCES)
        self.assertIn("displacement_vector", g4native.MeshedHeatAdapter.PRODUCES)


class TwoReadersOfOneRow(unittest.TestCase):

    def test_the_vector_is_the_row_and_its_length_the_magnitude(self):
        row = [3.0e-4, -4.0e-4, 1.2e-3, 7.0, 8.0]
        vector = g4native._ccx_values("displacement_vector", row, "here")
        self.assertEqual(vector, row[:3])
        (magnitude,) = g4native._ccx_values("displacement", row, "here")
        self.assertEqual(magnitude, (sum(v * v for v in vector)) ** 0.5)

    def test_a_short_row_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            g4native._ccx_values("displacement_vector", [1.0, 2.0], "at node 7")
        self.assertIn("three", str(caught.exception))


class TheConstantsAreStated(unittest.TestCase):

    def test_meshfem_states_them_as_it_states_conductivity(self):
        states = g4native.MeshedHeatAdapter.STATES
        for key in ("conductivity", "expansion", "youngs_modulus", "poisson_ratio"):
            self.assertEqual(states[key], key)
        for key in ("expansion", "youngs_modulus", "poisson_ratio", "expansion_reference"):
            self.assertIn(key, g4native.MeshedHeatAdapter.BY_BODY)

    def test_a_saved_run_says_them_stated_only_where_the_connection_states_them(self):
        # The scratch run_all before M1's line (test_saved_run's slab): a heat solve that states no expansion was
        # recorded as having stated all three, from STATES alone.
        adapter = g4native.MeshedHeatAdapter.__new__(g4native.MeshedHeatAdapter)
        self.assertEqual(adapter.states({"conductivity": 1.5, "where": ["Slab"]}), {"conductivity": "conductivity"})
        stated = adapter.states({"conductivity": 50.0, "expansion": 1e-5, "youngs_modulus": 2e11,
                                 "poisson_ratio": 0.3, "expansion_reference": 300.0})
        self.assertEqual(stated, g4native.MeshedHeatAdapter.STATES)
        self.assertEqual(adapter.states(None), {"conductivity": "conductivity"})

    def test_every_other_bridge_states_its_table(self):
        adapter = g4native.OpenMCAdapter.__new__(g4native.OpenMCAdapter)
        self.assertEqual(adapter.states({}), g4native.OpenMCAdapter.STATES)

    def test_one_for_all_or_by_body(self):
        options = {"expansion": 1e-5, "youngs_modulus": {"Ball": 2e11}, "poisson_ratio": 0.3,
                   "expansion_reference": 300.0}
        self.assertEqual(g4native._mechanics_for(options, "Ball"), (1e-5, 2e11, 0.3, 300.0))

    def test_a_body_without_them_is_refused_by_name(self):
        with self.assertRaises(ValueError) as caught:
            g4native._mechanics_for({"expansion": 1e-5}, "Ball")
        words = str(caught.exception)
        self.assertIn("displacement_vector for Ball", words)
        self.assertIn("youngs_modulus", words)


class TheRefusalsBeforeAnySolve(unittest.TestCase):

    def request(self, *wanted):
        return {"wants": [{"quantity": q, "region": r} for q, r in wanted],
                "geometry": {"volumes": [BALL]}}

    def test_g4fem_solves_conduction_only(self):
        with self.assertRaises(ValueError) as caught:
            g4native.solve_meshfem(self.request(("displacement_vector", "Ball")),
                                   {"backend": "g4fem", "mesh_size": 0.01, "conductivity": 1.0,
                                    "boundary": {"surface": 400.0}}, None)
        self.assertIn("the g4fem backend solves conduction only", str(caught.exception))

    def test_another_quantity_is_still_refused(self):
        with self.assertRaises(ValueError) as caught:
            g4native.solve_meshfem(self.request(("stress", "Ball")), {}, None)
        self.assertIn("not stress", str(caught.exception))


@unittest.skipUnless(HAVE_GMSH, "gmsh is not in this Python")
class TheDeck(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.body = g4volmesh.Body.from_volume(BALL)
        cls.body.mesh(size=0.012)
        cls.field = {n: 400.0 for n in cls.body.nodes}

    def test_the_holds_take_out_rigid_motion_only(self):
        a, b, c = self.body.rigid_holds()
        nodes, span = self.body.nodes, 0.1
        self.assertEqual(len({a, b, c}), 3)
        self.assertLessEqual(abs(nodes[a][0] - nodes[b][0]), 1e-9 * span)
        self.assertLessEqual(abs(nodes[a][1] - nodes[b][1]), 1e-9 * span)
        self.assertGreater(abs(nodes[a][2] - nodes[b][2]), 0.0)
        self.assertLessEqual(abs(nodes[a][1] - nodes[c][1]), 1e-9 * span)
        self.assertGreater(abs(nodes[a][0] - nodes[c][0]), 1e-9 * span)

    def test_the_deck_says_what_it_solves(self):
        deck = self.body.mechanical_deck(self.field, *CONSTANTS.values())
        a, b, c = self.body.rigid_holds()
        for card in ("*ELASTIC", "*EXPANSION, ZERO=300", "*STATIC", "*TEMPERATURE", "*NODE FILE"):
            self.assertIn(card, deck)
        self.assertIn(f"\n{a}, 1, 3\n{b}, 1, 2\n{c}, 2, 2\n", deck)
        self.assertIn("*INITIAL CONDITIONS, TYPE=TEMPERATURE\nNALL, 300\n", deck)
        self.assertNotIn("*INCLUDE", deck)
        temperatures = deck.split("*TEMPERATURE\n", 1)[1].split("*NODE FILE", 1)[0].strip().splitlines()
        self.assertEqual(len(temperatures), len(self.body.nodes))

    def test_a_missing_temperature_is_refused(self):
        partial = dict(self.field)
        partial.pop(min(partial))
        with self.assertRaises(g4volmesh.MeshError) as caught:
            self.body.mechanical_deck(partial, *CONSTANTS.values())
        self.assertIn("no temperature at 1 nodes", str(caught.exception))

    def test_constants_out_of_range_are_refused(self):
        for bad in (dict(CONSTANTS, youngs_modulus=0.0), dict(CONSTANTS, poisson_ratio=0.5),
                    dict(CONSTANTS, reference=0.0), dict(CONSTANTS, expansion=float("nan"))):
            with self.assertRaises(g4volmesh.MeshError):
                self.body.mechanical_deck(self.field, *bad.values())


if __name__ == "__main__":
    print("A DISPLACEMENT HAS THREE COMPONENTS, AND A FREE EXPANSION IS HELD AGAINST RIGID MOTION ONLY")
    unittest.main(verbosity=1)
