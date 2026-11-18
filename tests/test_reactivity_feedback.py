"""
Stage 8, M3-2 (Gate's answer to M3-2's code piece line, 20 Oct 2026, 02:01): point kinetics reads route (C)'s feedback -
four sensitivities OpenMC computed on KRUSTY's h14 and Gate verified (m3/m3_2c, 01:55) - as one more term of its
reactivity:

    rho_fb = S_R (rmax - rmax0) + S_r (rmin - rmin0) + S_H (half_z - half_z0) + S_T (T_fuel - T0)

from the kinetics domain's STATED input `reactivity_feedback` - a path and its sha256, read once
(examples/engines/krusty/reactivity_feedback.json, written by the reader from the verified record, never typed; a
missing file or another sha256 refused by name) - and the followed dimensions a following step hands as the
coefficient `followed_dimensions`, numbers only, in g4follow.FOLLOWED_UNIT (Gate's ruling F1, 09:05: an engine's
coefficient is a number - Response.validate - so the block, which has words in it, cannot be one).
- the start is its exact zero;
- outside the range it was computed on it is refused by name - no switch;
- with alpha_fuel in force too, or a reference_temperature STATED in the study (not the catalogue's 293.15 default,
  which every door writes in), it is refused by name: two feedbacks of one fuel would count it twice;
- with no followed dimensions ever handed it is refused, unless the study says "follow": false - then the Doppler
  term alone, said;
- a block in a unit other than the followed dimensions' (g4follow.FOLLOWED_UNIT) is refused;
- what an engine hands, followed_dimensions, passes the real Response.validate; the block would not;
- the JSON's every S and sigma is the record's to its printed digit (two readers of one record).
Test 2 pins the block to the record's own check: at S4's 1093 K expansion (the range's top) and 1093 K the sum is the
record's rho_pred(1093) = -0.008860 - two computations of one formula, not a measurement.

    python tests/test_reactivity_feedback.py
"""
import hashlib
import json
import math
import os
import re
import sys
import shutil
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import g4domain  # noqa: E402
import g4engine  # noqa: E402

FEEDBACK_PATH = "examples/engines/krusty/reactivity_feedback.json"
FEEDBACK = ROOT / FEEDBACK_PATH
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

    def find(self, what, region):
        return None

    def body_position(self, name, t):
        return None


def stated(path=FEEDBACK_PATH, sha256=None):
    """The study's words for the block: where it is and what it must hash to."""
    if sha256 is None:
        sha256 = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
    return {"path": str(path), "sha256": sha256}


def followed(changes=None):
    """What a following step hands: numbers only, in the followed dimensions' unit."""
    start = feedback()["start"]
    return {"Fuel": {key: start[key] + (changes or {}).get(key, 0.0) for key in ("rmax", "rmin", "half_z")}}


def rho(params=None, coefficients=None, temperature=None, changes=None, with_dims=True, block=None):
    fb = feedback()
    handed = {}
    if with_dims:
        handed["followed_dimensions"] = followed(changes)
    handed.update(coefficients or {})
    given = dict({"reactivity_external": 0.0015, "reactivity_feedback": block or stated()}, **(params or {}))
    kinetics = g4domain.PointKinetics(where=["Fuel"], params=given)
    model = Model(handed, fb["start"]["temperature"] if temperature is None else temperature)
    # After the first exchange, where a study's block is read (M3-5, Gate 09:18): before rebalance_start the block
    # is the start's own zero; these tests are of the block in force.
    kinetics.rebalance_start(model, [0.0])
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

    def test_a_block_in_another_unit_is_refused(self):
        other = dict(feedback(), unit="m")
        folder = Path(tempfile.mkdtemp(prefix="feedback_unit_"))
        self.addCleanup(shutil.rmtree, folder)
        path = folder / "reactivity_feedback_m.json"
        path.write_text(json.dumps(other), encoding="utf-8")
        with self.assertRaisesRegex(Exception, "unit"):
            rho(block=stated(path))

    def test_a_block_naming_no_body_of_the_model_is_refused_by_name(self):
        """Review 37's AK2: a block written for one model and named in another, whose fuel has another name, would
        read its Doppler term at the catalogue's 293.15 K fallback (CoupledModel.temperature), a wrong number with
        no error. Refused, naming the body and the file."""
        folder = Path(tempfile.mkdtemp(prefix="feedback_body_"))
        self.addCleanup(shutil.rmtree, folder)
        path = folder / "reactivity_feedback_clad.json"
        path.write_text(json.dumps(dict(feedback(), body="Clad")), encoding="utf-8")
        with self.assertRaisesRegex(Exception, "Clad"):
            rho(params={"follow": False}, block=stated(path), with_dims=False, temperature=400.0)


class TheBlockIsStatedByPathAndHash(unittest.TestCase):

    def test_another_sha256_is_refused_by_name(self):
        with self.assertRaisesRegex(Exception, "sha256"):
            rho(block=stated(sha256="0" * 64))

    def test_a_missing_file_is_refused_by_name(self):
        with self.assertRaisesRegex(Exception, "no_such_feedback"):
            rho(block=stated("examples/engines/krusty/no_such_feedback.json", sha256="0" * 64))

    def test_a_block_handed_as_a_coefficient_is_not_read(self):
        # the old door: the block among the model's coefficients, nothing stated - no feedback, the external alone
        kinetics = g4domain.PointKinetics(where=["Fuel"], params={"reactivity_external": 0.0015})
        model = Model({"reactivity_feedback": feedback(), "followed_dimensions": followed({"rmax": 0.05})}, 900.0)
        self.assertEqual(kinetics.reactivity(model, [0.0], model.regions[0], 0.0), 0.0015)


class WhatAnEngineHandsPassesTheRealDoor(unittest.TestCase):

    def test_followed_dimensions_pass_response_validate(self):
        answer = g4engine.Response(coefficients={"followed_dimensions": followed({"rmax": 0.01})})
        self.assertEqual(answer.validate(), [])

    def test_the_block_as_a_coefficient_would_not(self):
        answer = g4engine.Response(coefficients={"reactivity_feedback": feedback()})
        self.assertTrue(any("non-numeric coefficient" in p for p in answer.validate()))

    def test_the_followed_unit_is_one_constant(self):
        import g4follow
        self.assertEqual(g4follow.FOLLOWED_UNIT, feedback()["unit"])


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


# Stage 9, M3, piece 1 (GATE_M3_CODE_GO_PIECE1_WORD): SC-2's block, read by the same reader. Its ranges are +/- each
# step (Gate's A-2 (ii)), so a change below zero is taken; its temperature range is [1000, 1200] K.
SC2_PATH = "examples/engines/krusty/reactivity_feedback_sc2.json"
DIMENSIONS = ("rmax", "rmin", "half_z")


def sc2():
    return json.loads((ROOT / SC2_PATH).read_text(encoding="utf-8"))


def rho_sc2(changes=None, temperature=None, sha256=None):
    """SC-2's block in force on a model at its start dimensions plus `changes` and at `temperature`; no external."""
    fb = sc2()
    start = fb["start"]
    handed = {"followed_dimensions": {"Fuel": {key: start[key] + (changes or {}).get(key, 0.0) for key in DIMENSIONS}}}
    params = {"reactivity_external": 0.0, "reactivity_feedback": stated(SC2_PATH, sha256)}
    kinetics = g4domain.PointKinetics(where=["Fuel"], params=params)
    model = Model(handed, start["temperature"] if temperature is None else temperature)
    kinetics.rebalance_start(model, [0.0])
    return kinetics, model, kinetics.reactivity(model, [0.0], model.regions[0], 0.0)


class SC2sBlockIsReadByItsPathAndHash(unittest.TestCase):

    def test_the_reader_returns_the_file_by_its_sha256(self):
        kinetics, _model, _value = rho_sc2()
        self.assertEqual(kinetics._stated_feedback(), sc2())

    def test_another_sha256_is_refused_by_name(self):
        with self.assertRaisesRegex(Exception, "sha256"):
            rho_sc2(sha256="0" * 64)


class SC2sStartIsItsZero(unittest.TestCase):

    def test_at_the_start_every_term_is_zero(self):
        kinetics, model, value = rho_sc2()
        self.assertEqual(value, 0.0)
        said = kinetics.feedback_terms(model, [0.0], model.regions[0])
        self.assertEqual(said["pcm"], {key: 0.0 for key in TERMS})
        self.assertEqual(said["sigma_pcm"], 0.0)


class SC2sTermsAreSlopeTimesStep(unittest.TestCase):

    def test_inside_each_range_each_term_and_the_quadrature_sigma(self):
        fb = sc2()
        steps = {"rmax": 0.5 * fb["range"]["rmax"][1], "rmin": -0.5 * fb["range"]["rmin"][1],
                 "half_z": 0.25 * fb["range"]["half_z"][1], "temperature": 150.0}
        kinetics, model, value = rho_sc2(changes=steps, temperature=fb["start"]["temperature"] + steps["temperature"])
        said = kinetics.feedback_terms(model, [0.0], model.regions[0])
        for key in TERMS:
            self.assertAlmostEqual(said["pcm"][key], fb["sensitivities"][key][0] * steps[key] * 1e5, delta=1e-9, msg=key)
        sigma = math.sqrt(math.fsum((fb["sensitivities"][key][1] * steps[key]) ** 2 for key in TERMS))
        self.assertAlmostEqual(said["sigma_pcm"], sigma * 1e5, delta=1e-9)
        self.assertAlmostEqual(value, math.fsum(fb["sensitivities"][key][0] * steps[key] for key in TERMS), delta=1e-15)


class SC2OutsideItsRangeIsRefused(unittest.TestCase):

    def test_a_fuel_temperature_of_999_9_and_1200_1_k_is_refused(self):
        for kelvin in (999.9, 1200.1):
            with self.assertRaisesRegex(Exception, "temperature"):
                rho_sc2(temperature=kelvin)

    def test_minus_step_is_taken_and_beyond_either_step_is_refused(self):
        fb = sc2()
        for key in DIMENSIONS:
            low, high = fb["range"][key]
            self.assertEqual(low, -high, key)
            _k, _m, value = rho_sc2(changes={key: low})
            self.assertAlmostEqual(value, fb["sensitivities"][key][0] * low, delta=1e-15, msg=key)
            with self.assertRaisesRegex(Exception, key):
                rho_sc2(changes={key: low - abs(low) * 1e-6})
            with self.assertRaisesRegex(Exception, key):
                rho_sc2(changes={key: high + abs(high) * 1e-6})


if __name__ == "__main__":
    print("POINT KINETICS READS ROUTE (C)'S FEEDBACK, ITS START ITS ZERO, REFUSED OUTSIDE ITS RANGE")
    unittest.main(verbosity=1)
