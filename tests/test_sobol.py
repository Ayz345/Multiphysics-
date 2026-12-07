"""Variance-based sensitivity: first-order and total Sobol' indices.

Stage 10, P-4. The study type `sobol` runs the A, B and AB designs of
Saltelli et al. (2010) through the study's own Runner and hands the answers to
scipy.stats.sobol_indices. Checked here on the Ishigami function (a = 7,
b = 0.1, three inputs uniform on [-pi, pi]), whose indices are known in closed
form (OpenTURNS 1.28's Ishigami use case gives the formulas; the values below
are their arithmetic), through a synthetic runner: no model and no solver run.
"""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import g4catalog
import g4study
import g4studytypes
import g4system

A, B = 7.0, 0.1
VARIANCE = 0.5 + A * A / 8 + B * B * math.pi ** 8 / 18 + B * math.pi ** 4 / 5
V1 = 0.5 * (1 + B * math.pi ** 4 / 5) ** 2
V2 = A * A / 8
V13 = B * B * math.pi ** 8 * 8 / 225
FIRST = [V1 / VARIANCE, V2 / VARIANCE, 0.0]
TOTAL = [(V1 + V13) / VARIANCE, V2 / VARIANCE, V13 / VARIANCE]
NAMES = ["x1", "x2", "x3"]


def ishigami(values):
    x1, x2, x3 = (values[f"loads.{n}"] for n in NAMES)
    return math.sin(x1) + A * math.sin(x2) ** 2 + B * x3 ** 4 * math.sin(x1)


def result_for(value):
    result = g4system.Result(["model:A:T"])
    result.t = [0.0, 1.0]
    result.data = {"model:A:T": [0.0, value]}
    result.cancelled = False
    return result


class FunctionRunner:
    """The parts of a Runner the executor uses, answering with a function."""

    def __init__(self, function=ishigami, count=1024, seed=None, correlated=False):
        self.study = g4study.Study("Ishigami")
        self.study.study_type = "sobol"
        self.study.samples = count
        self.study.schedule.update({"t_end": 1.0, "workers": 1})
        if seed is not None:
            self.study.schedule["uncertainty_seed"] = seed
        self.study.goals = [g4study.Goal(quantity="temperature", where=["A"],
                                         id="temperature")]
        self.study.vary = [g4study.Vary(target=f"loads.{n}", kind="uniform",
                                        low=-math.pi, high=math.pi) for n in NAMES]
        if correlated:
            self.study.vary[0].correlated_with = "loads.x2"
            self.study.vary[0].correlation = 0.5
        self.function = function
        self.runs = []

    def say(self, message):
        pass

    def regions(self):
        return ["A"]

    def trials(self, jobs):
        for label, assignments in jobs:
            self.runs.append(g4studytypes.Run(
                label, assignments, result=result_for(self.function(assignments))))
        return self.runs


class SobolTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.runner = FunctionRunner(count=2 ** 12)
        cls.answer = g4studytypes.EXECUTORS["sobol"](cls.runner)

    def test_the_analytic_values_sit_inside_the_intervals(self):
        rows = self.answer.answer["goals"][0]["indices"]
        self.assertEqual([r["input"] for r in rows], [f"loads.{n}" for n in NAMES])
        for row, first, total in zip(rows, FIRST, TOTAL):
            print(row["input"], "first", round(row["first_order"], 4),
                  row["first_order_interval"], "analytic", round(first, 4),
                  "| total", round(row["total_order"], 4),
                  row["total_order_interval"], "analytic", round(total, 4))
            low, high = row["first_order_interval"]
            self.assertLessEqual(low, first, row["input"])
            self.assertGreaterEqual(high, first, row["input"])
            low, high = row["total_order_interval"]
            self.assertLessEqual(low, total, row["input"])
            self.assertGreaterEqual(high, total, row["input"])

    def test_it_runs_count_times_inputs_plus_two(self):
        self.assertEqual(len(self.runner.runs), 2 ** 12 * 5)
        self.assertEqual(self.answer.answer["status"], "complete")
        self.assertEqual(self.answer.answer["requested"], 2 ** 12 * 5)

    def test_the_same_seed_gives_the_same_indices_and_intervals(self):
        again = g4studytypes.EXECUTORS["sobol"](FunctionRunner(count=2 ** 12))
        self.assertEqual(again.answer, self.answer.answer)

    def test_the_global_random_stream_is_left_as_it_was(self):
        import numpy as np
        np.random.seed(12345)
        expected = np.random.random()
        np.random.seed(12345)
        g4studytypes.EXECUTORS["sobol"](FunctionRunner(count=2 ** 4))
        self.assertEqual(np.random.random(), expected)

    def test_a_count_that_is_not_a_power_of_two_is_refused_before_any_run(self):
        for count in (100, 3, 1):
            runner = FunctionRunner(count=count)
            answer = g4studytypes.EXECUTORS["sobol"](runner)
            self.assertEqual(answer.answer["status"], "invalid")
            self.assertEqual(runner.runs, [])
            self.assertIn("power of two", " ".join(answer.summary))

    def test_a_stated_correlation_is_refused_by_name(self):
        runner = FunctionRunner(count=2 ** 4, correlated=True)
        answer = g4studytypes.EXECUTORS["sobol"](runner)
        self.assertEqual(answer.answer["status"], "invalid")
        self.assertEqual(runner.runs, [])
        self.assertIn("loads.x1 with loads.x2", " ".join(answer.summary))

    def test_a_failed_run_withholds_the_indices(self):
        runner = FunctionRunner(count=2 ** 4)
        runner.function = lambda v: float("nan") if v["loads.x1"] > 0.0 else ishigami(v)
        answer = g4studytypes.EXECUTORS["sobol"](runner)
        self.assertEqual(answer.answer["status"], "incomplete")
        self.assertIsNone(answer.answer["goals"][0]["indices"])
        self.assertIn("withheld", " ".join(answer.summary))

    def test_a_constant_answer_has_no_index(self):
        runner = FunctionRunner(function=lambda v: 4.0, count=2 ** 4)
        answer = g4studytypes.EXECUTORS["sobol"](runner)
        self.assertEqual(answer.answer["goals"][0]["indices"], [])
        self.assertIn("no variance to share out", " ".join(answer.summary))

    def test_the_answer_survives_json(self):
        import json
        json.loads(json.dumps(self.answer.answer))

    def test_it_is_a_study_type_the_app_offers_and_counts(self):
        self.assertIn("sobol", g4studytypes.implemented())
        spec = g4catalog.study_type("sobol")
        self.assertIsNotNone(spec)
        self.assertTrue(spec.implemented)
        study = FunctionRunner(count=2 ** 5).study
        self.assertEqual(study.run_count(), 2 ** 5 * 5)

    def test_the_old_sensitivity_type_is_untouched(self):
        self.assertIs(g4studytypes.EXECUTORS["sensitivity"],
                      g4studytypes._sensitivity)
        self.assertEqual(g4catalog.study_type("sensitivity").produces, "A ranking")


if __name__ == "__main__":
    unittest.main()
