"""
Stage 9, M1-3c (C:/dev/stage9_measurements/m1/m1_3/M1_3_READING.md (d)-(f); Gate's rulings GATE_M1_3_READING_WORD_MSG.txt
and of 07:4x, its RED): the k checks' rule, on stated numbers, no transport. Each k_i is OpenMC's answer for the state it
was HANDED, so the prediction is the sensitivities' block evaluated at that state - by ONE function, the one point
kinetics evaluates it with - and the comparison is rho_live = 1/k_0 - 1/k_i (the block's own definition) against it,
within n = 3 combined sigma; k_0 itself, the live call at t0 = 0, is judged first against S4's reference.

- R1: g4domain.feedback_at(block, state) equals PointKinetics._feedback's terms and sigma at the same state, to
  rounding: one function, two callers.
- R2: rho_live = 1/k_0 - 1/k_i, its sigma from the two k's sigmas (independent calls: seed_per_call), and the bound
  n sqrt(sigma_live^2 + sigma_pred^2) with n = 3 - on stated numbers, against the formulas written here.
- R3: a point whose bound exceeds |rho_pred| says "uninformative", and is never said to agree.
- R4: k_0 against S4's reference (1.025604 +/- 0.000223 at 294 K, S4_RECORD) at 3 sigma: the live start's 293.25 K
  moves the expected k by S_T (293.25 - 294) in rho, and S4's 1e-6 cm rounding of the dimensions bounds a term of its
  own (zero at the placed dimensions, where nothing was rounded - K6's 0.0 cm).
- R5: a handed state outside the block's range is refused by name.

    python tests/test_k_check_rule.py
"""
import hashlib
import json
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

BLOCK_PATH = "examples/engines/krusty/reactivity_feedback_free_run.json"
BLOCK = json.loads((ROOT / BLOCK_PATH).read_text(encoding="utf-8"))
HANDED = {"rmax": 5.52, "rmin": 2.005, "half_z": 12.55, "temperature": 450.0}
K_REF, S_REF, T_REF = 1.025604, 0.000223, 294.0                     # S4_RECORD: h14, the fuel at 294 K
N = 3.0


class Region:
    def __init__(self, name):
        self.name = name


class Model:
    """What PointKinetics reads of a model: its coefficients and the body's temperature (test_reactivity_feedback's)."""

    def __init__(self, coefficients, temperature):
        self.coefficients = dict(coefficients)
        self.regions = [Region("Fuel")]
        self._temperature = temperature

    def coefficient(self, name, default=0.0):
        try:
            return float(self.coefficients.get(name, default))
        except (TypeError, ValueError):
            return default

    def temperature(self, y, body):
        return self._temperature

    def find(self, what, region):
        return None

    def body_position(self, name, t):
        return None


def kinetics_at(state):
    """PointKinetics on the free run's block, its model at `state` (the followed dims handed, the fuel at T)."""
    stated = {"path": BLOCK_PATH, "sha256": hashlib.sha256((ROOT / BLOCK_PATH).read_bytes()).hexdigest()}
    kinetics = g4domain.PointKinetics(where=["Fuel"], params={"reactivity_external": 0.0010205,
                                                             "reactivity_feedback": stated})
    dims = {"Fuel": {key: state[key] for key in ("rmax", "rmin", "half_z")}}
    model = Model({"followed_dimensions": dims}, state["temperature"])
    kinetics.rebalance_start(model, [0.0])
    return kinetics, model


class OneFunctionTwoCallers(unittest.TestCase):

    def test_r1_feedback_at_is_point_kinetics_own(self):
        terms, sigma = g4domain.feedback_at(BLOCK, HANDED)
        kinetics, model = kinetics_at(HANDED)
        pk_terms, pk_sigma, _said = kinetics._feedback(model, [0.0], model.regions[0])
        self.assertEqual(set(terms), set(pk_terms))
        for key in terms:
            with self.subTest(term=key):
                self.assertLessEqual(abs(terms[key] - pk_terms[key]), 1e-15 * max(1e-12, abs(pk_terms[key])))
        self.assertLessEqual(abs(sigma - pk_sigma), 1e-15 * pk_sigma)

    def test_r1_its_terms_are_the_blocks_slopes_times_the_steps(self):
        terms, sigma = g4domain.feedback_at(BLOCK, HANDED)
        start, s = BLOCK["start"], BLOCK["sensitivities"]
        steps = {key: HANDED[key] - start[key] for key in ("rmax", "rmin", "half_z", "temperature")}
        for key, step in steps.items():
            self.assertEqual(terms[key], float(s[key][0]) * step)
        self.assertEqual(sigma, math.sqrt(math.fsum((float(s[key][1]) * step) ** 2 for key, step in steps.items())))


class TheRuleOnStatedNumbers(unittest.TestCase):

    K0, S0, KI, SI = 1.0241, 7.0e-5, 1.0181, 7.0e-5

    def test_r2_rho_live_its_sigma_and_the_bound(self):
        self.assertEqual(g4domain.rho_live(self.K0, self.KI), 1.0 / self.K0 - 1.0 / self.KI)
        want_sigma = math.sqrt((self.S0 / self.K0 ** 2) ** 2 + (self.SI / self.KI ** 2) ** 2)
        self.assertEqual(g4domain.rho_live_sigma(self.K0, self.S0, self.KI, self.SI), want_sigma)
        rho_pred, s_pred = -0.0057, 6.0e-5
        point = g4domain.k_check(self.K0, self.S0, self.KI, self.SI, rho_pred, s_pred, n=N)
        self.assertEqual(point["bound"], N * math.sqrt(want_sigma ** 2 + s_pred ** 2))
        self.assertEqual(point["miss"], (1.0 / self.K0 - 1.0 / self.KI) - rho_pred)
        self.assertEqual(point["within"], abs(point["miss"]) <= point["bound"])
        self.assertTrue(point["informative"])

    def test_r2_beyond_the_bound_is_said_beyond_never_adjusted(self):
        point = g4domain.k_check(self.K0, self.S0, self.KI, self.SI, -0.0010, 6.0e-5, n=N)
        self.assertFalse(point["within"])
        self.assertIn("beyond the bound", point["said"])
        self.assertEqual(point["rho_pred"], -0.0010)                    # the prediction is not moved

    def test_r3_a_bound_above_the_prediction_is_uninformative(self):
        point = g4domain.k_check(self.K0, self.S0, self.K0, self.S0, 1.0e-5, 6.0e-5, n=N)
        self.assertFalse(point["informative"])
        self.assertIn("uninformative", point["said"])
        self.assertNotIn("agrees", point["said"])


class KZeroAgainstS4(unittest.TestCase):

    S_T = float(BLOCK["sensitivities"]["temperature"][0])

    def expected(self, rounding_cm=0.0):
        rho_shift = self.S_T * (BLOCK["start"]["temperature"] - T_REF)
        k_expected = 1.0 / (1.0 / K_REF - rho_shift)
        slopes = sum(abs(float(BLOCK["sensitivities"][key][0])) for key in ("rmax", "rmin", "half_z"))
        return k_expected, K_REF ** 2 * slopes * rounding_cm

    def test_r4_k0_within_three_sigma_with_the_temperature_term(self):
        k_expected, _r = self.expected()
        check = g4domain.k0_check(k_expected + 0.0004, 7.0e-5, K_REF, S_REF, BLOCK["start"]["temperature"], T_REF,
                                  self.S_T, rounding_cm=0.0, slopes=BLOCK["sensitivities"], n=N)
        self.assertEqual(check["k_expected"], k_expected)
        self.assertEqual(check["bound"], N * math.sqrt(7.0e-5 ** 2 + S_REF ** 2))
        self.assertTrue(check["within"])
        self.assertIn("0.75 K", check["said"])

    def test_r4_k0_beyond_is_a_finding(self):
        k_expected, _r = self.expected()
        check = g4domain.k0_check(k_expected + 0.0009, 7.0e-5, K_REF, S_REF, BLOCK["start"]["temperature"], T_REF,
                                  self.S_T, rounding_cm=0.0, slopes=BLOCK["sensitivities"], n=N)
        self.assertFalse(check["within"])
        self.assertIn("FINDING", check["said"])

    def test_r4_the_rounding_term_widens_the_bound_by_its_own_size(self):
        _k, rounding_k = self.expected(rounding_cm=1e-6)
        check = g4domain.k0_check(K_REF, 7.0e-5, K_REF, S_REF, BLOCK["start"]["temperature"], T_REF, self.S_T,
                                  rounding_cm=1e-6, slopes=BLOCK["sensitivities"], n=N)
        self.assertEqual(check["bound"], N * math.sqrt(7.0e-5 ** 2 + S_REF ** 2) + rounding_k)


class OutsideTheRangeIsRefused(unittest.TestCase):

    def test_r5_a_handed_state_outside_the_block_is_refused_by_name(self):
        for key, value in (("temperature", 1200.0), ("half_z", 12.5 + 0.2), ("rmax", 5.4)):
            with self.subTest(term=key):
                state = dict(HANDED, **{key: value})
                with self.assertRaisesRegex(Exception, "outside the range"):
                    g4domain.feedback_at(BLOCK, state)


if __name__ == "__main__":
    print("THE K CHECK'S RULE: THE BLOCK AT THE HANDED STATE, RHO_LIVE AGAINST IT, K_0 AGAINST S4 FIRST")
    unittest.main(verbosity=1)
