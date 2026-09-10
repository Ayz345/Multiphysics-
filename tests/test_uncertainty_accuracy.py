"""Quantitative checks for ensemble reporting, using controlled synthetic runs.

These verify sampling and reporting semantics, not the underlying physics.
"""
import math
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import g4study
import g4studytypes
import g4system


def result_for(values, times=(0.0, 1.0), cancelled=False):
    result = g4system.Result([f"model:{region}:T" for region in values])
    result.t = list(times)
    result.data = {f"model:{region}:T": list(history)
                   for region, history in values.items()}
    result.cancelled = cancelled
    return result


class SyntheticRunner:
    def __init__(self, outputs=None, count=4, regions=("A",)):
        self.study = g4study.Study("Controlled ensemble")
        self.study.study_type = "uncertainty"
        self.study.samples = count
        self.study.schedule.update({"t_end": 1.0, "workers": 1})
        self.study.goals = [g4study.Goal(quantity="temperature", where=list(regions),
                                       id="temperature")]
        self.study.vary = [g4study.Vary(target="loads.heat_load", kind="uniform",
                                       low=0.0, high=1.0)]
        self.runs = []
        self.outputs = outputs

    def say(self, message):
        pass

    def regions(self):
        return ["A", "B"]

    def trials(self, jobs):
        for i, (label, assignments) in enumerate(jobs):
            output = (self.outputs[i] if self.outputs is not None
                      else result_for({"A": [0.0, assignments["loads.heat_load"]]}))
            if isinstance(output, str):
                run = g4studytypes.Run(label, assignments, error=output)
            else:
                run = g4studytypes.Run(label, assignments, result=output)
            self.runs.append(run)
        return self.runs


class UncertaintyAccuracyTests(unittest.TestCase):
    def test_goal_assessment_requires_every_body_and_finite_history(self):
        goal = g4study.Goal(quantity="temperature", where=["A", "B"])
        for result in (result_for({"A": [0, 10]}),
                       result_for({"A": [0, 10], "B": [float("nan"), 2]}),
                       result_for({"A": [0, 10], "B": [2]})):
            self.assertEqual(g4studytypes.goal_parts(result, goal), [])
            with self.assertRaisesRegex(ValueError, "complete finite histories"):
                g4studytypes.crossing(result, goal, None)

    def report(self, runner):
        answer = g4studytypes._uncertainty(runner)
        return answer, answer.answer["goals"][0]

    def assert_withheld(self, runner, expected_valid):
        answer, report = self.report(runner)
        self.assertEqual(answer.answer["status"], "incomplete")
        self.assertEqual(report["valid"], expected_valid)
        self.assertIsNone(report["statistics"])
        self.assertIn("withheld", " ".join(answer.summary))
        self.assertNotIn("sample standard deviation", " ".join(answer.summary))
        return answer, report

    def test_complete_ensemble_has_quantitative_statistics_and_coverage(self):
        runner = SyntheticRunner([result_for({"A": [0.0, v]}) for v in (0, 10, 20, 30)])
        answer, report = self.report(runner)
        self.assertEqual(answer.answer["status"], "complete")
        self.assertEqual((report["valid"], report["requested"]), (4, 4))
        stats = report["statistics"]
        self.assertAlmostEqual(stats["mean"], 15.0)
        self.assertAlmostEqual(stats["sample_sd"], math.sqrt(500.0 / 3.0))
        self.assertAlmostEqual(stats["empirical_q05"], 1.5)
        self.assertAlmostEqual(stats["empirical_q95"], 28.5)
        text = " ".join(answer.summary)
        self.assertIn("not confidence intervals", text)
        # These inputs state no correlation, so they are sampled apart - and
        # the summary now says that is a *choice* rather than a limit, because
        # an entry that states one is sampled with it. The old wording,
        # "correlations are not modelled", stopped being true when
        # `induce_correlation` arrived and would have gone on being asserted.
        self.assertIn("sampled independently", text)
        self.assertIn("understates the spread", text)
        self.assertIn("model discrepancy", text)
        self.assertNotIn("good to about", text)

    def test_small_sample_percentiles_do_not_collapse_to_minimum(self):
        mean, sd, low, high = g4studytypes._stats([0.0, 100.0])
        self.assertEqual(mean, 50.0)
        self.assertAlmostEqual(low, 5.0)
        self.assertAlmostEqual(high, 95.0)
        self.assertGreater(sd, 0.0)

    def test_failed_high_tail_cannot_be_dropped(self):
        outputs = [result_for({"A": [0.0, 1.0]}) for _ in range(3)] + ["solver diverged"]
        answer, report = self.assert_withheld(SyntheticRunner(outputs), 3)
        self.assertEqual(len(answer.failures()), 1)
        self.assertEqual(report["invalid"][0]["reason"], "solver diverged")

    def test_missing_body_does_not_reduce_multibody_goal_to_available_body(self):
        outputs = [result_for({"A": [0.0, 1.0], "B": [0.0, 100.0]}) for _ in range(3)]
        outputs.append(result_for({"A": [0.0, 1.0]}))
        _, report = self.assert_withheld(SyntheticRunner(outputs, regions=("A", "B")), 3)
        self.assertIn("missing temperature for B", report["invalid"][0]["reason"])

    def test_nonfinite_history_is_invalid_even_with_finite_final_value(self):
        for bad in (math.nan, math.inf, -math.inf):
            with self.subTest(bad=bad):
                outputs = [result_for({"A": [0.0, 1.0]}) for _ in range(3)]
                outputs.append(result_for({"A": [bad, 1.0]}))
                self.assert_withheld(SyntheticRunner(outputs), 3)

    def test_cancelled_run_is_a_failure_not_a_complete_trial(self):
        outputs = [result_for({"A": [0.0, 1.0]}) for _ in range(3)]
        outputs.append(result_for({"A": [0.0, 1.0]}, cancelled=True))
        answer, _ = self.assert_withheld(SyntheticRunner(outputs), 3)
        self.assertEqual(len(answer.failures()), 1)
        self.assertIn("cancelled", answer.failures()[0].error)

    def test_truncated_run_without_cancellation_flag_is_detected(self):
        outputs = [result_for({"A": [0.0, 1.0]}) for _ in range(3)]
        outputs.append(result_for({"A": [0.0, 1.0]}, times=(0.0, 0.5)))
        self.assert_withheld(SyntheticRunner(outputs), 3)

    def test_nonmonotone_or_misaligned_history_is_detected(self):
        for output in (result_for({"A": [1, 2, 3]}, times=(0, 0, 1)),
                       result_for({"A": [1]}, times=(0, 1))):
            outputs = [result_for({"A": [0, 1]}) for _ in range(3)] + [output]
            self.assert_withheld(SyntheticRunner(outputs), 3)

    def test_all_failed_trials_still_report_goal_coverage(self):
        answer, report = self.assert_withheld(SyntheticRunner(["failed"] * 4), 0)
        self.assertEqual(len(report["invalid"]), 4)

    def test_no_returned_trials_are_counted_as_missing(self):
        runner = SyntheticRunner()
        runner.trials = lambda jobs: []
        _, report = self.assert_withheld(runner, 0)
        self.assertEqual(report["not_returned"], 4)

    def test_goal_specific_coverage_does_not_hide_a_second_goal_failure(self):
        runner = SyntheticRunner([result_for({"A": [0, 1]}) for _ in range(4)])
        runner.study.goals.append(g4study.Goal(quantity="dpa", where=["A"], id="damage"))
        answer = g4studytypes._uncertainty(runner)
        self.assertEqual(answer.answer["status"], "incomplete")
        self.assertEqual(answer.answer["goals"][0]["status"], "complete")
        self.assertIsNone(answer.answer["goals"][1]["statistics"])

    def test_seed_is_reproducible_and_explicitly_changeable(self):
        runners = [SyntheticRunner(count=20) for _ in range(3)]
        runners[2].study.schedule["uncertainty_seed"] = 77
        for runner in runners:
            g4studytypes._uncertainty(runner)
            bins = {int(run.assignments["loads.heat_load"] * 20) for run in runner.runs}
            self.assertEqual(bins, set(range(20)))
        draws = [[run.assignments for run in runner.runs] for runner in runners]
        self.assertEqual(draws[0], draws[1])
        self.assertNotEqual(draws[0], draws[2])

    def test_malformed_distribution_fails_before_any_trials(self):
        malformed = [g4study.Vary(target="x", kind="normal", sd=-1),
                     g4study.Vary(target="x", kind="normal", mean=math.inf),
                     g4study.Vary(target="x", kind="uniform", low=3, high=2),
                     g4study.Vary(target="x", kind="list", values=[math.nan]),
                     g4study.Vary(target="x", kind="list", values=[])]
        for entry in malformed:
            with self.subTest(entry=entry.to_dict()):
                runner = SyntheticRunner()
                runner.study.vary = [entry]
                answer = g4studytypes._uncertainty(runner)
                self.assertEqual(answer.answer["status"], "invalid")
                self.assertEqual(runner.runs, [])

    def test_duplicate_targets_and_invalid_sample_count_are_rejected(self):
        runner = SyntheticRunner()
        runner.study.vary *= 2
        self.assertEqual(g4studytypes._uncertainty(runner).answer["status"], "invalid")
        for count in (1, 2.5, math.nan, math.inf):
            runner = SyntheticRunner(count=count)
            self.assertEqual(g4studytypes._uncertainty(runner).answer["status"], "invalid")

    def test_nonfinite_statistics_cannot_escape_as_a_result(self):
        for values in ([0.0, math.nan], [0.0, math.inf]):
            with self.assertRaises(ValueError):
                g4studytypes._stats(values)

    def test_serial_compilation_exception_is_recorded_as_failed_trial(self):
        runner = g4studytypes.Runner(g4study.Study("Compilation failure"), None)
        with patch.object(g4studytypes.g4compile, "compile_study",
                          side_effect=ValueError("invalid sampled coefficient")):
            run = runner.trial("bad sample")
        self.assertFalse(run.ok())
        self.assertIn("invalid sampled coefficient", run.error)
        self.assertEqual(runner.runs, [run])


if __name__ == "__main__":
    unittest.main()
