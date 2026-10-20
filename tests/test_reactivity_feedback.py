"""
Stage 8, M3-2 (Gate's answer to M3-2's code piece line, 20 Oct 2026, 02:01): point kinetics reads route (C)'s feedback -
four sensitivities OpenMC computed on KRUSTY's h14 and Gate verified (m3/m3_2c, 01:55) - as one more term of its
reactivity:

    rho_fb = S_R (rmax - rmax0) + S_r (rmin - rmin0) + S_H (half_z - half_z0) + S_T (T_fuel - T0)

from a coefficient `reactivity_feedback` (examples/engines/krusty/reactivity_feedback.json, written by the reader from
the verified record, never typed) and the followed dimensions a following step hands as `followed_dimensions`.
- the start is its exact zero;
- outside the range it was computed on it is refused by name - no switch;
- with alpha_fuel in force too, or a reference_temperature STATED in the study (not the catalogue's 293.15 default,
  which every door writes in), it is refused by name: two feedbacks of one fuel would count it twice;
- with no followed dimensions ever handed it is refused, unless the study says "follow": false - then the Doppler
  term alone, said;
- a unit other than the followed body's is refused;
- the JSON's every S and sigma is the record's to its printed digit (two readers of one record).
Test 2 pins the block to the record's own check: at S4's 1093 K expansion (the range's top) and 1093 K the sum is the
record's rho_pred(1093) = -0.008860 - two computations of one formula, not a measurement.

    python tests/test_reactivity_feedback.py
"""
import json
import os
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import g4domain  # noqa: E402

FEEDBACK = ROOT / "examples/engines/krusty/reactivity_feedback.json"
RECORD = ROOT / "examples/engines/krusty/reactivity_feedback_record.txt"    # m3/m3_2c/m3_2c_result.txt, shipped as is
TERMS = ("rmax", "rmin", "half_z", "temperature")


def feedback():
    return json.loads(FEEDBACK.read_text(encoding="utf-8"))


class Region:
    def __init__(self, name):
        self.name = name


class Model:
    """What PointKinetics.reactivity reads of a model: its coefficients, a body's temperature, nothing else."""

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

    def body_position(self, name, t):
        return None


def followed(changes=None, unit="cm"):
    start = feedback()["start"]
    dims = {key: start[key] + (changes or {}).get(key, 0.0) for key in ("rmax", "rmin", "half_z")}
    return {"Fuel": dict(dims, unit=unit)}


def rho(params=None, coefficients=None, temperature=None, changes=None, with_dims=True, unit="cm"):
    fb = feedback()
    handed = {"reactivity_feedback": fb}
    if with_dims:
        handed["followed_dimensions"] = followed(changes, unit)
    handed.update(coefficients or {})
    kinetics = g4domain.PointKinetics(where=["Fuel"], params=dict({"reactivity_external": 0.0015}, **(params or {})))
    model = Model(handed, fb["start"]["temperature"] if temperature is None else temperature)
    return kinetics, model, kinetics.reactivity(model, [0.0], model.regions[0], 0.0)


class TheStartIsItsZero(unittest.TestCase):

    def test_at_the_start_state_the_reactivity_is_the_external_alone(self):
        _k, _m, value = rho()
        self.assertEqual(value, 0.0015)


class TheSumIsTheRecordsOwn(unittest.TestCase):

    def test_at_s4s_1093_k_expansion_the_block_is_the_records_rho_pred(self):
        fb = feedback()
        top = {key: fb["range"][key][1] for key in ("rmax", "rmin", "half_z")}
        _k, _m, value = rho(changes=top, temperature=1093.0)
        by_hand = sum(fb["sensitivities"][key][0] * top[key] for key in top) + \
            fb["sensitivities"]["temperature"][0] * (1093.0 - fb["start"]["temperature"])
        self.assertAlmostEqual(value - 0.0015, by_hand, delta=1e-15)
        printed = re.search(r"both_1093 \(1093\.0 K\): pred ([-+0-9.]+)", RECORD.read_text(encoding="utf-8"))
        self.assertIsNotNone(printed)
        self.assertLessEqual(abs(by_hand - float(printed.group(1))), 0.5e-6)


class OutsideItsRangeItIsRefusedByName(unittest.TestCase):

    def test_each_dimension_just_outside_is_refused_and_just_inside_is_not(self):
        fb = feedback()
        for key in ("rmax", "rmin", "half_z"):
            lo, hi = fb["range"][key]
            with self.assertRaisesRegex(Exception, key):
                rho(changes={key: hi * (1 + 1e-6)})
            with self.assertRaisesRegex(Exception, key):
                rho(changes={key: lo - hi * 1e-6})
            rho(changes={key: hi * (1 + 1e-10)})

    def test_a_fuel_temperature_outside_is_refused(self):
        lo, hi = feedback()["range"]["temperature"]
        with self.assertRaisesRegex(Exception, "temperature"):
            rho(temperature=hi + 1.0)
        with self.assertRaisesRegex(Exception, "temperature"):
            rho(temperature=lo - 1.0)


class OneFuelOneFeedback(unittest.TestCase):

    def test_alpha_fuel_beside_the_block_is_refused(self):
        with self.assertRaisesRegex(Exception, "alpha_fuel"):
            rho(coefficients={"alpha_fuel": -1e-5})

    def test_a_stated_reference_temperature_beside_the_block_is_refused(self):
        with self.assertRaisesRegex(Exception, "reference_temperature"):
            rho(params={"reference_temperature": 600.0})

    def test_the_catalogues_default_reference_temperature_is_not_a_statement(self):
        # 293.15 K STATED ON PURPOSE: every door writes the catalogue's default in, so a value equal to it is read as
        # UNSTATED BY VALUE (Gate, 08:43) - the block runs, nothing refused, its start still its zero.
        _k, _m, value = rho(params={"reference_temperature": 293.15})
        self.assertEqual(value, 0.0015)


class TheFollowedDimensionsAreAsked(unittest.TestCase):

    def test_none_ever_handed_is_refused(self):
        with self.assertRaisesRegex(Exception, "followed_dimensions"):
            rho(with_dims=False)

    def test_follow_false_is_the_doppler_term_alone_and_said(self):
        fb = feedback()
        kinetics, model, value = rho(params={"follow": False}, with_dims=False, temperature=500.0)
        expected = 0.0015 + fb["sensitivities"]["temperature"][0] * (500.0 - fb["start"]["temperature"])
        self.assertAlmostEqual(value, expected, delta=1e-15)
        said = kinetics.feedback_terms(model, [0.0], model.regions[0])
        self.assertIn("expansion not followed", said["said"])

    def test_a_unit_other_than_the_bodys_is_refused(self):
        with self.assertRaisesRegex(Exception, "unit"):
            rho(unit="m")


class TheTermsAreSaid(unittest.TestCase):

    def test_four_terms_in_pcm_and_a_quadrature_sigma(self):
        fb = feedback()
        top = {key: fb["range"][key][1] for key in ("rmax", "rmin", "half_z")}
        kinetics, model, value = rho(changes=top, temperature=1093.0)
        said = kinetics.feedback_terms(model, [0.0], model.regions[0])
        self.assertEqual(set(said["pcm"]), set(TERMS))
        self.assertAlmostEqual(sum(said["pcm"].values()) * 1e-5, value - 0.0015, delta=1e-15)
        self.assertGreater(said["sigma_pcm"], 0.0)
        self.assertIn("quadrature", said["said"])


class TheJsonIsTheRecords(unittest.TestCase):

    def test_every_s_and_sigma_to_the_records_printed_digit(self):
        fb = feedback()
        text = RECORD.read_text(encoding="utf-8")
        names = {"rmax": "m3_rmax", "rmin": "m3_rmin", "half_z": "m3_halfz", "temperature": "m3_xs"}
        for key, run in names.items():
            found = re.search(rf"  {run}: delta [0-9.]+; drho [-+0-9.]+ \+/- [0-9.]+ \([^)]*\)+; "
                              rf"S ([-+0-9.e]+) \+/- ([0-9.e+-]+) per", text)
            self.assertIsNotNone(found, run)
            s, sigma = (float(v) for v in found.groups())
            self.assertEqual(f"{fb['sensitivities'][key][0]:+.6e}", f"{s:+.6e}", key)
            self.assertEqual(f"{fb['sensitivities'][key][1]:.6e}", f"{sigma:.6e}", key)


if __name__ == "__main__":
    print("POINT KINETICS READS ROUTE (C)'S FEEDBACK, ITS START ITS ZERO, REFUSED OUTSIDE ITS RANGE")
    unittest.main(verbosity=1)
