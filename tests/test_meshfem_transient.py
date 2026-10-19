"""
Stage 8, M3-3 (Gate's answer to M3-3's piece line, 20 Oct 2026, 00:43): heat through a meshed body over time, with the
clock the app's. g4fem's operator takes ONE implicit (backward Euler) step when it is asked, with the capacity on its
diagonal; meshfem asks it once per macro step and hands the nodal temperatures back as the state the app carries
(`carry_state`), so nothing inside g4fem holds anything between calls.

What this holds, none of it running CalculiX:
- the step is exact for a uniform source in an insulated body: T0 + P t / (m c) at every node;
- a capacity or a step that is not positive is refused by name;
- a transient body with a capacity needs no held face; a steady body without one is refused as before;
- a transient asked without carry_state is refused by name: it would start over every call;
- a stated property - specific heat, conductivity - is one number or a table of (K, value) pairs, linear between them,
  refused outside them;
- the CalculiX deck writes a film face (it accepted `film=` and wrote nothing until M3-3); the steady film balance is
  pinned by g4fem's own solve, which has always done films;
- g4volmesh.extremes is folded into g4meshfield.extreme (C5 (e)).

    python tests/test_meshfem_transient.py
"""
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.chdir(ROOT)

import numpy as np  # noqa: E402

import g4engine  # noqa: E402
import g4fem  # noqa: E402
import g4native  # noqa: E402
import g4volmesh  # noqa: E402
from test_fem_backend import box  # noqa: E402

RHO_C = 17340.0 * 142.0          # J/m3/K, KRUSTY's fuel at 100 C (INL Table 1 x the design's density)
K = 11.3                         # W/m/K, INL Table 4 at 20 C
SLAB = {"name": "Slab", "shape": "box", "unit": "m", "params": {"half_x": 0.02, "half_y": 0.02, "half_z": 0.005}}
SLAB_VOLUME = 0.04 * 0.04 * 0.01


class OneStepIsTheClosedForm(unittest.TestCase):

    def test_a_uniform_source_in_an_insulated_body(self):
        solid = g4fem.Solid(box(3, 3, 3, 0.03, 0.03, 0.03))
        op = solid.operator()
        q, dt, t0 = 2.0e6, 5.0, 293.25                       # W/m3
        values = np.full(op.states, t0)
        for _ in range(4):
            values = op.step(K, RHO_C, values, dt, source=q * op.measures)[:op.states]
        expected = t0 + q * 4 * dt / RHO_C
        self.assertLess(float(np.max(np.abs(values - expected))) / expected, 1e-9)

    def test_a_capacity_or_a_step_that_is_not_positive_is_refused(self):
        op = g4fem.Solid(box(2, 2, 2, 0.02, 0.02, 0.02)).operator()
        values = np.full(op.states, 300.0)
        with self.assertRaisesRegex(g4fem.FemError, "capacity"):
            op.step(K, 0.0, values, 5.0)
        with self.assertRaisesRegex(g4fem.FemError, "step"):
            op.step(K, RHO_C, values, 0.0)


class AStatedPropertyIsANumberOrATable(unittest.TestCase):

    def test_a_number_and_a_table(self):
        self.assertEqual(g4native.stated_property(142.0, 500.0, "specific_heat"), 142.0)
        table = [[373.15, 142.0], [473.15, 147.0]]
        self.assertAlmostEqual(g4native.stated_property(table, 423.15, "specific_heat"), 144.5, places=12)

    def test_outside_the_table_is_refused_by_name(self):
        table = [[373.15, 142.0], [473.15, 147.0]]
        with self.assertRaisesRegex(ValueError, "specific_heat"):
            g4native.stated_property(table, 600.0, "specific_heat")


def transient_options(**extra):
    return dict({"mesh_size": 0.005, "conductivity": K, "backend": "g4fem", "transient": True,
                 "carry_state": True, "specific_heat": 142.0}, **extra)


def request(t0, t1, watts, state=None):
    mass = 17340.0 * SLAB_VOLUME
    req = g4engine.Request([("temperature", "Slab")], [g4engine.RegionSnapshot("Slab", SLAB_VOLUME, mass, 17340.0,
                                                                               293.25)],
                           geometry={"volumes": [dict(SLAB)]}).to_dict()
    req.update({"t0": t0, "t1": t1, "state": state, "inputs": {"heat_source": {"Slab": watts}}})
    return req


class AHeldFaceIsAskedOnlyOfASteadyBody(unittest.TestCase):

    def test_a_steady_body_without_a_held_face_is_refused_as_before(self):
        options = {"mesh_size": 0.005, "conductivity": K, "backend": "g4fem", "boundary": {}}
        adapter = g4engine.make_adapter("meshfem", "probe", options)
        ok, why = adapter.check(options, None)
        self.assertFalse(ok)
        self.assertIn("held at a temperature", why)

    def test_a_transient_body_with_a_capacity_is_admitted_without_one(self):
        options = transient_options()
        adapter = g4engine.make_adapter("meshfem", "probe", options)
        ok, why = adapter.check(options, None)
        self.assertTrue(ok, why)

    def test_a_transient_without_carry_state_is_refused(self):
        options = transient_options(carry_state=False)
        adapter = g4engine.make_adapter("meshfem", "probe", options)
        ok, why = adapter.check(options, None)
        self.assertFalse(ok)
        self.assertIn("carry_state", why)


class TheStepCarriesItsTemperatures(unittest.TestCase):
    """Two macro steps through the bridge in process: the second starts where the first left off."""

    def test_two_steps_of_an_insulated_slab(self):
        watts, dt = 500.0, 5.0
        rise = watts * dt / (RHO_C * SLAB_VOLUME)
        with tempfile.TemporaryDirectory() as folder:
            first = g4native.solve_meshfem(request(0.0, dt, watts), transient_options(), Path(folder))
        nodes = first["state"]["regions"]["Slab"]
        self.assertLess(max(abs(v - (293.25 + rise)) for v in nodes) / (293.25 + rise), 1e-9)
        with tempfile.TemporaryDirectory() as folder:
            second = g4native.solve_meshfem(request(dt, 2 * dt, watts, first["state"]), transient_options(),
                                            Path(folder))
        nodes = second["state"]["regions"]["Slab"]
        self.assertLess(max(abs(v - (293.25 + 2 * rise)) for v in nodes) / (293.25 + 2 * rise), 1e-9)
        self.assertAlmostEqual(second["state"]["at"], 2 * dt, places=12)


class AFilmIsWrittenAndBalanced(unittest.TestCase):

    def body(self):
        body = g4volmesh.meshed_alone(dict(SLAB), [dict(SLAB)], [])
        body.mesh(size=0.005, min_quality=0.05)
        return body

    def test_the_deck_writes_a_film_face(self):
        deck = self.body().heat_deck(conductivity=K, boundary={"z-": 300.0}, film={"z+": (5.0, 293.25)})
        self.assertIn("*FILM", deck.upper())

    def test_the_steady_film_balance_by_g4fem(self):
        # A pin: g4fem's steady solve has always done films. With one face under a film and every other insulated,
        # what the source puts in leaves through the film, so the film face's area-weighted mean temperature is
        # T_out + P / (h A) exactly.
        solid = g4fem.Solid(box(3, 3, 3, 0.03, 0.03, 0.03))
        op = solid.operator(exchanging=("z+",))
        h, outside, q = 50.0, 293.25, 1.0e5
        u = op.solve(K, film={"z+": (h, outside)}, source=q * op.measures)
        nodes, areas, _ = solid.face("z+")
        mean = float(np.sum(u[nodes] * areas[nodes]) / np.sum(areas[nodes]))
        power = q * 0.03 ** 3
        self.assertAlmostEqual(mean, outside + power / (h * 0.03 ** 2), places=9)


class TheExtremesAreFolded(unittest.TestCase):

    def test_g4volmesh_keeps_no_extremes_of_its_own(self):
        self.assertFalse(hasattr(g4volmesh, "extremes"))


if __name__ == "__main__":
    print("A MESHED BODY HEATS OVER TIME ON THE APP'S CLOCK")
    unittest.main(verbosity=1)
