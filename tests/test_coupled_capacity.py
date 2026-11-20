"""
Stage 9, M3, route A step 3: a2's piece, F-i (plan m3/M3_A2_PLAN_v2.md 0158afcf, R-1..R-4; GATE_M3_A2_CODE_WORD), its
check K-1 and the refusals. No transport runs here and no run record is read.

- K-1: on a small body, insulated, with a uniform source P, every backward-Euler step raises every node by
  P dt / (C_body + C_m), C_m the coupled capacity at the body's capacity-weighted mean. Agreement 1e-12 relative to the
  expected node value (the form of test_meshfem_transient's closed-form step), on the dense solve (64 states) and the
  sparse one (125 and 216), lumped and consistent.
- With no source and an uneven start, an insulated body keeps sum(C_i u_i) + C_m (w . u): the coupled capacity takes
  what the body gives. 1e-12 relative to the start's.
- coupled None steps as before, value for value; a coupled capacity not a number above zero is refused by name.
- The worker (g4native.solve_meshfem) on an insulated slab: fuel_capacity_J_per_K makes the body's one c_p from the
  request's density and the call's own measures, its lumped capacity printed beside the stated within 1e-12;
  energy_stored is the body's, energy_stored_coupled the coupled capacity's, apart; the call's note and provenance say
  both; the carried state steps on.
- The connection's keys refused when mis-stated (check()), and the worker's quantities refused when they would leave
  the ledger short.

    .venv-engines/Scripts/python.exe -B tests/test_coupled_capacity.py
"""
import json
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
from test_fem_backend import box  # noqa: E402
from test_meshfem_transient import SLAB, SLAB_VOLUME, transient_options  # noqa: E402

RHO_C = 17340.0 * 142.0          # J/m3/K, as test_meshfem_transient
K = 11.3                         # W/m/K
AGREEMENT = 1e-12                # K-1 (plan v2 sec. 4), a CHOICE said before the check


def body(cells):
    return g4fem.Solid(box(cells, cells, cells, 0.03, 0.03, 0.03)).operator()


class K1TheStepIsTheClosedForm(unittest.TestCase):

    def check(self, cells, mass):
        op = body(cells)
        c_body = RHO_C * math.fsum(op.measures[:op.states])
        c_m = 1.5 * c_body                       # the 9.0 against the 6.0 kJ/C
        q, dt, t0 = 2.0e6, 5.0, 1093.15
        power = q * math.fsum(op.measures[:op.states])
        values = np.full(op.states, t0)
        worst, worst_rise = 0.0, 0.0
        for k in range(1, 7):
            values = op.step(K, RHO_C, values, dt, source=q * op.measures, mass=mass, coupled=c_m)[:op.states]
            expected = t0 + k * power * dt / (c_body + c_m)
            worst = max(worst, float(np.max(np.abs(values - expected))) / expected)
            worst_rise = max(worst_rise, float(np.max(np.abs(values - expected))) / (k * power * dt / (c_body + c_m)))
        print(f"K-1 {cells}^3 cells, {op.states} states ({'dense' if op.states <= g4fem.DENSE_LIMIT else 'sparse'}), "
              f"{mass}: the largest |u - expected| / expected over 6 steps {worst!r}; over the rise {worst_rise!r}")
        self.assertLess(worst, AGREEMENT)

    def test_dense_lumped(self):
        self.check(3, "lumped")

    def test_dense_consistent(self):
        self.check(3, "consistent")

    def test_sparse_lumped(self):
        self.check(4, "lumped")
        self.check(5, "lumped")

    def test_sparse_consistent(self):
        self.check(4, "consistent")


class TheCoupledCapacityTakesWhatTheBodyGives(unittest.TestCase):

    def test_an_insulated_body_keeps_its_heat_and_the_mass_follows_the_mean(self):
        op = body(4)
        c_m = 9000.0 / 6000.0 * RHO_C * math.fsum(op.measures[:op.states])
        start = 1093.15 + 40.0 * np.sin(np.arange(op.states))           # an uneven start
        weights = op.capacity_weights(RHO_C)
        lumped = RHO_C * op.measures[:op.states]
        before = math.fsum(lumped * start) + c_m * float(weights @ start)
        after_values = op.step(K, RHO_C, start, 5.0, coupled=c_m)[:op.states]
        after = math.fsum(lumped * after_values) + c_m * float(weights @ after_values)
        print(f"heat kept: before {before!r} J, after {after!r} J, relative {(after - before) / before!r}; the mean "
              f"{float(weights @ start)!r} -> {float(weights @ after_values)!r} K")
        self.assertLess(abs(after - before) / before, AGREEMENT)
        self.assertAlmostEqual(math.fsum(weights), 1.0, places=14)

    def test_the_weights_are_the_capacity_shares(self):
        op = body(3)
        weights = op.capacity_weights(RHO_C)
        self.assertTrue(np.allclose(weights, op.measures[:op.states] / math.fsum(op.measures[:op.states]),
                                    rtol=1e-14, atol=0.0))


class WithoutItTheStepIsAsBefore(unittest.TestCase):

    def test_coupled_none_is_the_old_step_value_for_value(self):
        for cells in (3, 4):
            op = body(cells)
            start = 1093.15 + 10.0 * np.cos(np.arange(op.states))
            old = op.step(K, RHO_C, start, 5.0, source=1e5 * op.measures)
            new = op.step(K, RHO_C, start, 5.0, source=1e5 * op.measures, coupled=None)
            self.assertEqual(old.tolist(), new.tolist())

    def test_a_coupled_capacity_not_a_number_above_zero_is_refused(self):
        op = body(3)
        values = np.full(op.states, 300.0)
        for bad in (0.0, -1.0, float("nan"), float("inf"), True, "9000"):
            with self.assertRaisesRegex(g4fem.FemError, "coupled capacity"):
                op.step(K, RHO_C, values, 5.0, coupled=bad)


def a2_options(**extra):
    options = transient_options(fuel_capacity_J_per_K=400.0, coupled_capacity={"J_per_K": 600.0, "weight": "capacity"})
    del options["specific_heat"]
    options.update(extra)
    return options


def request(t0, t1, watts, state=None, wants=("temperature", "energy_stored", "energy_lost", "energy_stored_coupled")):
    mass = 17340.0 * SLAB_VOLUME
    req = g4engine.Request([(q, "Slab") for q in wants],
                           [g4engine.RegionSnapshot("Slab", SLAB_VOLUME, mass, 17.34, 293.25)],
                           geometry={"volumes": [dict(SLAB)]}).to_dict()
    req.update({"t0": t0, "t1": t1, "state": state, "inputs": {"heat_source": {"Slab": watts}}})
    return req


class TheWorkerStepsTheSlab(unittest.TestCase):
    """An insulated slab, 500 W for 5 s, its capacity stated 400 J/K and 600 J/K coupled: each call raises it by
    500 x 5 / 1000 = 2.5 K; the body stores 400 x 2.5 / 5 = 200 W and the coupled capacity 300 W, apart."""

    def solve(self, t0, t1, state=None, **extra):
        with tempfile.TemporaryDirectory() as folder:
            return g4native.solve_meshfem(request(t0, t1, 500.0, state), a2_options(**extra), Path(folder))

    def test_two_calls(self):
        first = self.solve(0.0, 5.0)
        second = self.solve(5.0, 10.0, first["state"])
        for k, answer in enumerate((first, second), 1):
            nodes = answer["state"]["regions"]["Slab"]
            self.assertLess(max(abs(v - (293.25 + 2.5 * k)) for v in nodes) / (293.25 + 2.5 * k), AGREEMENT)
            self.assertLess(abs(answer["values"]["energy_stored"]["Slab"] - 200.0) / 200.0, 1e-9)
            self.assertLess(abs(answer["values"]["energy_stored_coupled"]["Slab"] - 300.0) / 300.0, 1e-9)
            self.assertLess(abs(answer["values"]["energy_lost"]["Slab"]), 1e-9)
            stated = json.loads(answer["provenance"]["capacity_stated"])["Slab"]
            self.assertEqual(stated["stated_J_per_K"], 400.0)
            self.assertLessEqual(abs(stated["agreement"]), AGREEMENT)
            self.assertEqual(stated["agreement"], (stated["lumped_J_per_K"] - 400.0) / 400.0)
            # c_p from the request's density (17.34 g/cm3 read as kg/m3) and the call's own measures
            self.assertLess(abs(stated["mass_kg"] - 17340.0 * SLAB_VOLUME) / (17340.0 * SLAB_VOLUME), 1e-9)
            self.assertEqual(stated["specific_heat_J_per_kg_K"], 400.0 / stated["mass_kg"])
            self.assertEqual(stated["rate_W"], 600.0 * (stated["mean_after_K"] - stated["mean_before_K"]) / 5.0)
            self.assertLess(abs(stated["put_in_W"] - stated["lost_W"] - stated["stored_W"] - stated["rate_W"])
                            / stated["put_in_W"], 1e-9)
            log = "\n".join(answer["log"])
            self.assertIn("Slab: the body's capacity stated, 400.0 J/K", log)
            self.assertIn("Slab: 600.0 J/K coupled at the body's capacity-weighted mean, no lag", log)
            print(f"the worker, call {k}: {stated}")

    def test_without_the_keys_no_capacity_is_said(self):
        with tempfile.TemporaryDirectory() as folder:
            answer = g4native.solve_meshfem(request(0.0, 5.0, 500.0, wants=("temperature", "energy_stored")),
                                            transient_options(), Path(folder))
        self.assertNotIn("capacity_stated", answer["provenance"])
        self.assertNotIn("energy_stored_coupled", answer["values"])
        self.assertFalse(any("coupled" in line for line in answer["log"]))


class TheKeysAreRefusedWhenMisStated(unittest.TestCase):

    def check(self, options):
        return g4engine.make_adapter("meshfem", "probe", options).check(options, None)

    def test_the_a2_connection_is_admitted(self):
        ok, why = self.check(a2_options())
        self.assertTrue(ok, why)

    def test_mis_stated_keys(self):
        cases = [
            (a2_options(coupled_capacity={"J_per_K": 600.0, "weight": "volume"}), "weight is 'capacity'"),
            (a2_options(coupled_capacity={"J_per_K": 600.0}), "coupled_capacity is"),
            (a2_options(coupled_capacity={"J_per_K": 600.0, "weight": "capacity", "lag": 0}), "coupled_capacity is"),
            (a2_options(coupled_capacity=600.0), "coupled_capacity is"),
            (a2_options(coupled_capacity={"J_per_K": 0.0, "weight": "capacity"}), "above zero"),
            (a2_options(fuel_capacity_J_per_K=-400.0), "above zero"),
            (a2_options(fuel_capacity_J_per_K={"Slab": 400.0}), "above zero"),
            (a2_options(specific_heat=142.0), "state one"),
            (a2_options(backend="calculix"), "transient g4fem step's"),
            (dict(a2_options(), transient=False), "transient g4fem step's"),
        ]
        for options, said in cases:
            ok, why = self.check(options)
            self.assertFalse(ok, options)
            self.assertIn(said, why)

    def test_a_transient_with_neither_capacity_is_refused_as_before(self):
        options = transient_options()
        del options["specific_heat"]
        ok, why = self.check(options)
        self.assertFalse(ok)
        self.assertIn("needs specific_heat", why)


class TheLedgerIsNotLeftShort(unittest.TestCase):

    def test_the_coupled_rate_asked_without_a_coupled_capacity(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "energy_stored_coupled is a coupled capacity's rate"):
                g4native.solve_meshfem(request(0.0, 5.0, 500.0), transient_options(), Path(folder))

    def test_a_coupled_capacity_with_energy_stored_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "ask energy_stored_coupled beside it"):
                g4native.solve_meshfem(request(0.0, 5.0, 500.0, wants=("temperature", "energy_stored")),
                                       a2_options(), Path(folder))


if __name__ == "__main__":
    unittest.main(verbosity=2)
