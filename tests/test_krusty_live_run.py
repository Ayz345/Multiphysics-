"""
Stage 9, M1-4a (C:/dev/stage9_measurements/m1/m1_4/M1_4_STATEMENT_DRAFT.md; Gate's rulings GATE_M1_4_READING_WORD_MSG.txt
and GATE_M1_4A_READING_WORD_MSG.txt): R01's driver gains the run of record's variant, "LIVE" - R01 with OpenMC's heating
shape live every 12 steps and the k checks at the seven named times - and its reader the lines that judge it. R01's own
variant and reader are untouched. No transport runs here: the study is composed and compiled, never run.

- L1: compose("LIVE") - a run of record of its own (RECORD_RUNS), never one of R01's bounds (VARIANTS, M3-7's set,
  untouched; Gate's route (b) at 15:24) - gives R01's study plus the two live uses of the statement's section 1: the
  shape use every 12 (100,000 particles, 50 + 150, restarted 5 + 150) and the k-check use at [0, 400, 460, 540, 620,
  900, 3300] (100,000 particles, 30 + 1798, restarted 20 + 1798, seed 1729 per call, the smoke's entropy mesh) -
  meshfem's shape "live" through its map, the kinetics table on the precompute alone, and a compile with no problem.
- L2 (R01's pin, the composition): compose("R01") writes the meshfem connection main() wrote for R01 - the shipped one
  with its executable and python made absolute, expansion_reference and the loss's surroundings at T0 - and R01's two
  engine uses with no live key. (The pin against R01's ACTUAL inputs and its reader's record is a greens row.)
- L3: the reader's new arithmetic, on stated numbers: C6 (b)'s door sum within B6; K9's word - an informative point
  JUDGED (within, ok; beyond, a FINDING), an uninformative one SAID, every K9 line marked after a k_0 finding; the
  false-alarm figures the record says (six points at 3 sigma, the entropy rule over seven calls); and K9's second
  reader of the prediction, rho_pred and s_pred by the reader's own arithmetic, against feedback_at to 1e-15 (the
  Reviewer's F5).

    python tests/test_krusty_live_run.py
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

import g4compile  # noqa: E402
import g4domain  # noqa: E402
import g4native  # noqa: E402
import read_krusty_free_run as reader  # noqa: E402
import run_krusty_free_run as driver  # noqa: E402

KINETICS = ROOT / "examples/engines/krusty/kinetics_groups.json"
SHIPPED = ROOT / "examples/engines/krusty/meshfem_free_run.json"
BLOCK = ROOT / "examples/engines/krusty/reactivity_feedback_free_run.json"
AT = [0.0, 400.0, 460.0, 540.0, 620.0, 900.0, 3300.0]
MESH = {"lower_left": [-5.7, -5.7, -12.6], "upper_right": [5.7, 5.7, 12.95], "dimension": [10, 10, 10]}
CARRIES = ["UpperMLI", "UpperReflector", "Plug1", "Plug2", "Plug3"]
STRETCHES = ["RadialMLI"] + [f"HeatPipe{i}" for i in range(8)] + [f"Vapour{i}" for i in range(8)]
RULE = {"Fuel": {"held": "z-", "carries": CARRIES, "stretches": STRETCHES}}
MAP = "conservative:linear-cell-interpolation"
EPS = 2.220446049250313e-16


def composed(run_id):
    out = Path(tempfile.mkdtemp(prefix=f"test_krusty_live_run_{run_id}_")) / "run"
    study, spec, facts = driver.compose(run_id, out, KINETICS)
    return out, study, spec, facts


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class TheLiveVariantComposes(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.out, cls.study, cls.spec, cls.facts = composed("LIVE")
        uses = cls.study.engine_uses
        cls.meshfem = [u for u in uses if u.engine == "meshfem"]
        cls.openmc = [u for u in uses if u.engine == "openmc"]
        cls.precompute = [u for u in cls.openmc if u.usage == "precompute"]
        cls.shape = [u for u in cls.openmc if u.usage == "per_step" and "every" in u.params]
        cls.k_check = [u for u in cls.openmc if u.usage == "per_step" and "at" in u.params]

    def test_l1_four_engine_uses_the_kinetics_on_the_precompute_alone(self):
        self.assertIn("LIVE", driver.RECORD_RUNS)
        self.assertNotIn("LIVE", driver.VARIANTS)           # M3-7's run set, R01's bounds, stays its own (route (b))
        self.assertEqual((len(self.meshfem), len(self.precompute), len(self.shape), len(self.k_check)), (1, 1, 1, 1))
        self.assertEqual(len(self.study.engine_uses), 4)
        self.assertEqual(self.precompute[0].params.get("path"), str(KINETICS))
        for use in self.shape + self.k_check:
            self.assertNotIn("path", use.params)

    def test_l1_the_shape_use(self):
        use = self.shape[0]
        self.assertEqual(use.produces, ["heat_source"])
        self.assertEqual((use.params["every"], use.params["where"], use.params["lag"]), (12, ["Fuel"], {"temperature": 1}))
        self.assertEqual(Path(use.params["workdir"]).resolve(), (self.out / "work").resolve())
        omc = read_json(use.params["config"])
        self.assertEqual((omc["particles"], omc["batches"], omc["inactive"], omc["restart"]),
                         (100000, 200, 50, {"inactive": 5}))
        self.assertEqual((omc["follow"], omc["carry_state"], omc["temperature_method"]), (RULE, True, "interpolation"))
        self.assertEqual(omc["regions"]["Fuel"]["tallies"], {"heat_source": 2})
        self.assertEqual(omc["regions"]["Fuel"]["meshes"]["heat_source"],
                         {"cylindrical": {"r_bins": 7, "phi_bins": 64, "z_bins": 25}, "coverage": 0.999})
        self.assertEqual(omc["seed"], 1729)
        self.assertNotIn("seed_per_call", omc)
        self.assertNotIn("entropy_mesh", omc)

    def test_l1_the_k_check_use(self):
        use = self.k_check[0]
        self.assertEqual(use.produces, ["k_live", "k_live_sigma"])
        self.assertEqual((use.params["at"], use.params["where"], use.params["lag"]), (AT, ["Fuel"], {"temperature": 1}))
        self.assertEqual(Path(use.params["workdir"]).resolve(), (self.out / "work" / "kcheck").resolve())
        omc = read_json(use.params["config"])
        self.assertEqual((omc["particles"], omc["batches"], omc["inactive"], omc["restart"]),
                         (100000, 1828, 30, {"inactive": 20}))
        self.assertEqual((omc["follow"], omc["carry_state"], omc["temperature_method"]), (RULE, True, "interpolation"))
        self.assertEqual((omc["seed"], omc["seed_per_call"], omc["entropy_mesh"]), (1729, True, MESH))
        self.assertNotIn("tallies", omc["regions"]["Fuel"])
        self.assertNotIn("meshes", omc["regions"]["Fuel"])

    def test_l1_meshfem_takes_the_shape_live_through_its_map(self):
        connection = read_json(self.facts["connection"])
        self.assertEqual(connection["heat_shape"], "live")
        self.assertEqual(self.meshfem[0].params.get("map"), {"heat_source": MAP})

    def test_l1_the_live_facts_said(self):
        live = self.facts.get("live") or {}
        self.assertEqual(live.get("at"), AT)
        for name in ("shape", "k_check"):
            with self.subTest(use=name):
                self.assertTrue(Path(live[name]["config"]).is_file())
                self.assertEqual(len(live[name]["sha256"]), 64)

    def test_l1_it_compiles_with_no_problem(self):
        plan = g4compile.compile_study(self.study, self.spec)
        self.assertEqual(plan.problems, [])


class R01IsAsItWas(unittest.TestCase):

    def test_l2_r01s_connection_and_uses(self):
        out, study, _spec, facts = composed("R01")
        shipped = read_json(SHIPPED)
        expected = dict(shipped)
        for key in ("executable", "python"):
            expected[key] = str((SHIPPED.parent / shipped[key]).resolve())
        expected["expansion_reference"] = 293.25
        expected["loss"] = dict(shipped["loss"], surroundings=293.25, watts=float(shipped["loss"]["watts"]))
        self.assertEqual(read_json(facts["connection"]), expected)
        uses = study.engine_uses
        self.assertEqual(sorted((u.engine, u.usage) for u in uses), [("meshfem", "per_step"), ("openmc", "precompute")])
        meshfem = next(u for u in uses if u.engine == "meshfem")
        self.assertNotIn("map", meshfem.params)
        self.assertEqual(Path(meshfem.params["workdir"]).resolve(), (out / "work").resolve())
        self.assertEqual(next(u for u in uses if u.engine == "openmc").params.get("path"), str(KINETICS))
        self.assertIsNone(facts.get("live"))


class TheReadersNewArithmetic(unittest.TestCase):

    def test_l3_the_door_sum_within_b6(self):
        values = [0.0, 1.0, 2.5, 3.25, 0.125]
        power = 1.449433192739215
        out = reader.live_door_sum(values, power)
        total = math.fsum(f * power for f in g4native.normalised_shape(values))
        self.assertEqual(out["total"], total)
        self.assertEqual(out["bound"], 2 * EPS * power * (1 + 4 * EPS))
        self.assertIs(out["within"], abs(total - power) <= out["bound"])

    def test_l3_k9_an_informative_point_judged_an_uninformative_one_said(self):
        cases = (((-0.00180, 0.000086, -0.00198, 0.000066), "agrees", True, True),
                 ((-0.00100, 0.000086, -0.00198, 0.000066), "beyond the bound", True, False),
                 ((0.00001, 0.000086, -0.00007, 0.000002), "uninformative", False, True))
        for (live, s_live, pred, s_pred), word, judged, ok in cases:
            with self.subTest(word=word):
                out = reader.k9_verdict(live, s_live, pred, s_pred, k0_finding=False)
                self.assertTrue(out["word"].startswith(word), out)
                self.assertEqual((out["judged"], out["ok"], out["mark"]), (judged, ok, ""))
                self.assertEqual(out["bound"], 3.0 * math.sqrt(s_live ** 2 + s_pred ** 2))

    def test_l3_k9_marked_after_a_k0_finding(self):
        out = reader.k9_verdict(-0.00180, 0.000086, -0.00198, 0.000066, k0_finding=True)
        self.assertEqual(out["mark"], " - read after a k_0 FINDING")

    def test_l3_the_false_alarm_figures(self):
        inside = math.erf(3.0 / math.sqrt(2.0))
        said = reader.false_alarms(informative=6, entropy_calls=7, window=5)
        self.assertAlmostEqual(said["k9"], 1.0 - inside ** 6, places=15)
        self.assertAlmostEqual(said["entropy"], 1.0 - (inside ** 5) ** 7, places=15)
        self.assertIn("1.6 %", said["words"])
        self.assertIn("9.0 %", said["words"])
        self.assertIn("an approximation", said["words"])

    def test_l3_k9_the_readers_own_prediction_on_stated_numbers(self):
        block = {"start": {"rmax": 5.0, "rmin": 2.0, "half_z": 12.0, "temperature": 300.0},
                 "sensitivities": {"rmax": [1.0, 3.0], "rmin": [0.5, 0.0], "half_z": [0.25, 0.0],
                                   "temperature": [0.125, 1.0]}}
        rho, sigma = reader.k9_own_prediction(block, {"rmax": 6.0, "rmin": 4.0, "half_z": 15.0}, 304.0)
        self.assertEqual((rho, sigma), (3.25, 5.0))   # steps 1, 2, 3, 4: 1 + 1 + 0.75 + 0.5; sqrt(3^2 + 4^2)

    def test_l3_k9_the_readers_own_prediction_against_feedback_at(self):
        block = read_json(BLOCK)
        states = ({"rmax": 5.52, "rmin": 2.005, "half_z": 12.55, "temperature": 450.0},     # test_k_check_rule's
                  {"rmax": 5.515379749793208, "rmin": 2.0055949619754765, "half_z": 12.534963583549638,
                   "temperature": 524.45})        # the smoke's k call 7 dimensions; R01's T_mean at 3300 s
        for state in states:
            with self.subTest(state=state):
                terms, s_pred = g4domain.feedback_at(block, state)
                rho_pred = math.fsum(terms.values())
                rho, sigma = reader.k9_own_prediction(block, state, state["temperature"])
                for app, own in ((rho_pred, rho), (s_pred, sigma)):
                    self.assertLessEqual(abs(app - own), 1e-15 * max(abs(app), abs(own)), (app, own))


if __name__ == "__main__":
    print("THE LIVE RUN: R01 WITH THE SHAPE LIVE AND THE K CHECKS, ITS READER; R01 UNTOUCHED")
    unittest.main(verbosity=1)
