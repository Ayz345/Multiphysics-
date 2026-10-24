"""
Stage 8, M3-1 (Gate's answer to M3-1's piece line, 20 Oct 2026, 00:20): point kinetics fed by the constants an engine
hands it - six delayed groups, their decay constants and the generation time - and balanced on THOSE at the start.

Until M3-1 the precursors were balanced at claim on the typed U-235 thermal set (g4domain PointKinetics.BETA/LAMBDA),
because a CoupledModel claims every domain at construction (g4domain 4858-4866) and an engine's coefficients arrive only
when it first responds (g4engine 2728-2731). The derivatives then ran on the engine's constants, so a reactor at zero
reactivity did not stand still. The state is six groups, claimed before any engine speaks; a set of another length,
or a beta and a lambda of different lengths, is refused by name rather than dropped for the typed six. With no engine
constants, the typed six balance as before (01_msr's numbers do not move).

The inhour check is two computations of one relation: PointKinetics' settled period after a step of 0.1 beta, against
the root of rho = Lambda w + sum beta_i w / (w + lambda_i) found here by bisection (1e-3 relative, sealed here).

    python tests/test_point_kinetics_groups.py
"""
import math
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import g4domain  # noqa: E402
import g4engine  # noqa: E402
import g4gen  # noqa: E402
import g4molecule  # noqa: E402
import g4regions  # noqa: E402
import g4system  # noqa: E402

# Handed constants, deliberately not the typed set: a fast-core-like mix (ENDF/B-VIII.0 U-235's decay constants as the
# KRUSTY library holds them, read by m3/delayed_groups.py; fractions summing to 0.0068).
BETA = [0.000222, 0.001146, 0.001095, 0.003135, 0.000955, 0.000247]
LAMBDA = [0.01334, 0.03274, 0.12078, 0.30278, 0.84949, 2.853]
GENERATION = 6.0e-6
INHOUR_TOLERANCE = 1e-3


class Constants(g4engine.AnalyticAdapter):
    """Stands in for a transport code that hands the kinetics constants once, before the run."""

    def __init__(self, coefficients):
        super().__init__("constants", produces=[], needs=[])
        self.handed = coefficients

    def evaluate(self, request, ctx=None):
        return g4engine.Response(values={}, coefficients=dict(self.handed), log=["constants handed"])


def run(coefficients=None, rho=0.0, t_end=20.0, dt=1.0):
    cfg = g4gen.default_config()
    cfg["volumes"] = [{"name": "Core", "shape": "tube", "params": {"rmin": 0.0, "rmax": 5.0, "half_z": 10.0},
                       "unit": "cm", "material": "G4_WATER", "mother": "World", "pos": {"x": 0, "y": 0, "z": 0},
                       "pos_unit": "cm", "color": "0.2 0.5 1 0.5", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(cfg)
    spec.regions["Core"].mixture = g4molecule.material("UO2, 4.95% enriched").mixture()
    model = g4system.System("kinetics")
    model.solver.update({"integrator": "ros2", "t_end": t_end, "dt": dt})
    kinetics = g4domain.PointKinetics(where=["Core"], params={"rated_power": 0.0, "reactivity_external": rho})
    coupled = g4domain.CoupledModel("model", spec, [g4domain.HeatLumped(), kinetics])
    coupled.use_temperature_curves = False
    model.add(coupled)
    coupled.configure()
    if coefficients is not None:
        block = g4engine.EngineBlock("constants", Constants(coefficients), "precompute", regions=["Core"], wants=[])
        block.coefficient_sink = coupled
        block.snapshot_at = lambda t, u: [g4engine.RegionSnapshot.from_region(r) for r in coupled.regions]
        block.geometry_at = lambda t: spec.config
        model.add(block)
    return model.run()


def handed(beta=BETA, lam=LAMBDA, generation=GENERATION):
    return {"beta_groups": list(beta), "lambda_groups": list(lam), "generation_time": generation}


def inhour_root(rho, beta, lam, generation):
    """The positive root of rho = Lambda w + sum beta_i w / (w + lambda_i), by bisection."""
    def f(w):
        return generation * w + sum(b * w / (w + l) for b, l in zip(beta, lam)) - rho
    lo, hi = 0.0, 1.0
    while f(hi) < 0:
        hi *= 2
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if f(mid) < 0 else (lo, mid)
    return 0.5 * (lo + hi)


class TheStartIsBalancedOnWhatIsHanded(unittest.TestCase):

    def test_at_zero_reactivity_the_power_stands_still_on_the_handed_constants(self):
        n = run(handed()).series("model:Core:n")
        self.assertLess(max(abs(v - 1.0) for v in n), 1e-12, f"n drifted: {min(n)} .. {max(n)}")

    def test_with_no_engine_constants_the_typed_six_balance_as_before(self):
        n = run(None).series("model:Core:n")
        self.assertLess(max(abs(v - 1.0) for v in n), 1e-12)


class ASetOfAnotherShapeIsRefusedByName(unittest.TestCase):

    def test_a_length_other_than_six_is_refused(self):
        eight = handed(beta=BETA + [0.0001, 0.0001], lam=LAMBDA + [5.0, 10.0])
        with self.assertRaisesRegex(Exception, r"beta_groups.*six|six.*beta_groups"):
            run(eight)

    def test_a_beta_and_a_lambda_of_different_lengths_are_refused(self):
        with self.assertRaisesRegex(Exception, r"lambda_groups"):
            run(handed(lam=LAMBDA[:5]))


class AConstantOutOfItsRangeIsRefusedByName(unittest.TestCase):
    """Review 37's AK5(1): the handed delayed constants were checked for their lengths alone - a decay constant of
    zero divided by zero, a negative beta or lambda started from a negative precursor, and a generation time of zero
    was clamped to 1e-9 s. Each is refused by name, as the lengths are."""

    def test_a_decay_constant_of_zero_is_refused(self):
        with self.assertRaisesRegex(Exception, "lambda_groups"):
            run(handed(lam=[0.0] + LAMBDA[1:]), t_end=2.0)

    def test_a_negative_decay_constant_is_refused(self):
        with self.assertRaisesRegex(Exception, "lambda_groups"):
            run(handed(lam=[-LAMBDA[0]] + LAMBDA[1:]), t_end=2.0)

    def test_a_negative_beta_is_refused(self):
        with self.assertRaisesRegex(Exception, "beta_groups"):
            run(handed(beta=[-BETA[0]] + BETA[1:]), t_end=2.0)

    def test_a_generation_time_of_zero_is_refused(self):
        with self.assertRaisesRegex(Exception, "generation_time"):
            run(handed(generation=0.0), t_end=2.0)


class TheSettledPeriodIsTheInhourRoot(unittest.TestCase):

    def test_a_step_of_a_tenth_of_beta(self):
        rho = 0.1 * sum(BETA)
        result = run(handed(), rho=rho, t_end=1000.0, dt=1.0)
        t, n = result.t, result.series("model:Core:n")
        i0 = min(range(len(t)), key=lambda i: abs(t[i] - 900.0))
        i1 = len(t) - 1
        omega = (math.log(n[i1]) - math.log(n[i0])) / (t[i1] - t[i0])
        root = inhour_root(rho, BETA, LAMBDA, GENERATION)
        self.assertLess(abs(omega - root) / root, INHOUR_TOLERANCE, f"settled {omega:.6e}/s against inhour {root:.6e}/s")


if __name__ == "__main__":
    print("POINT KINETICS RUNS ON THE CONSTANTS IT IS HANDED, BALANCED ON THEM")
    unittest.main(verbosity=1)
