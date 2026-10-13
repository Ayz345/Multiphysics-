"""
The runner for the solver checks, checked without running a solver.

    python tests/test_engine_runner.py

`tests/run_engines.py` decides, for every check that drives a real solver,
whether it is skipped, passed or failed. The rule it has to keep is the whole
point of it: a check is skipped only when what it needs is not here, and a check
whose solver is here and which then fails is a failure. A runner that skipped a
broken check would be worse than no runner, because it would say the bridge was
fine. These use tiny stand-in check scripts, so they prove the rule without
needing any solver installed.
"""

import os
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_engines


def script(body):
    folder = tempfile.mkdtemp(prefix="engine_runner_")
    path = os.path.join(folder, "check_standin.py")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(textwrap.dedent(body))
    return path


def run(body, needs=()):
    return run_engines.run_script("standin", "Bridge", sys.executable,
                                  script(body), list(needs), [], 1)


class EveryCheckIsKnown(unittest.TestCase):

    def test_every_check_file_is_listed_exactly_once(self):
        listed = [entry[0] for entry in run_engines.CHECKS]
        present = sorted(name[len("check_"):-len(".py")]
                         for name in os.listdir(HERE)
                         if name.startswith("check_") and name.endswith(".py"))
        self.assertEqual(len(listed), len(set(listed)))
        self.assertEqual(sorted(listed), present,
                         "a check file nothing runs is how a bridge breaks unseen")


class SkippedOnlyWhenSomethingIsMissing(unittest.TestCase):

    def test_a_missing_need_skips_without_running_the_check(self):
        outcome = run('raise SystemExit("FAIL: this should never have run")',
                      needs=[("module", "no_such_module_anywhere_here")])
        self.assertEqual(outcome.status, "SKIP")
        self.assertIn("no_such_module_anywhere_here", outcome.why)

    def test_a_check_that_says_it_cannot_run_here_is_skipped(self):
        outcome = run('raise SystemExit("not runnable here: no solver on this machine")')
        self.assertEqual(outcome.status, "SKIP")
        self.assertIn("not runnable here", outcome.why)

    def test_no_solver_interpreter_skips_what_needs_one(self):
        entry = ("standin", "Bridge", "engines", [], [], 1)
        outcome = run_engines.run_entry(entry, {"app": sys.executable,
                                                "engines": None})
        self.assertEqual(outcome.status, "SKIP")


class FailedWhenTheSolverIsHereAndTheCheckFails(unittest.TestCase):

    def test_a_present_need_and_a_failing_check_is_a_failure(self):
        outcome = run('print("PASS: the first thing")\n'
                      'raise SystemExit("FAIL: the second thing")',
                      needs=[("module", "json")])
        self.assertEqual(outcome.status, "FAIL")
        self.assertIn("the second thing", outcome.why)

    def test_a_crash_is_a_failure_with_its_traceback(self):
        outcome = run('import math\nmath.sqrt(-1)')
        self.assertEqual(outcome.status, "FAIL")
        self.assertIn("ValueError", outcome.why)

    def test_a_passing_check_passes_and_says_what_it_found(self):
        outcome = run('print("PASS: agreed to 1e-12")')
        self.assertEqual(outcome.status, "PASS")
        self.assertIn("agreed to 1e-12", outcome.why)


class TheBridgeSummary(unittest.TestCase):

    def test_one_failure_fails_the_bridge_and_a_mix_is_partial(self):
        Outcome = run_engines.Outcome
        states = run_engines.by_bridge([
            Outcome("a", "OpenMC", "PASS"), Outcome("b", "OpenMC", "FAIL"),
            Outcome("c", "Cantera", "PASS"), Outcome("d", "Cantera", "SKIP"),
            Outcome("e", "Geant4", "SKIP"), Outcome("f", "CalculiX", "PASS")])
        self.assertEqual(
            {bridge: state for bridge, (state, _tally) in states.items()},
            {"OpenMC": "FAIL", "Cantera": "PARTIAL", "Geant4": "SKIP",
             "CalculiX": "PASS"})

    def test_quick_leaves_out_only_the_long_ones(self):
        long_ones = {entry[0] for entry in run_engines.CHECKS
                     if entry[5] > run_engines.QUICK_MINUTES}
        self.assertIn("qualified", long_ones)
        self.assertNotIn("cantera_integration", long_ones)


class AnArgumentNotTakenIsRefused(unittest.TestCase):
    """Stage 7b, M2 (Gate's ruling of 11 October 2026): run_all.py ignored
    "--only example_studies" and ran every group, beside a hard line. Both
    runners refuse what they do not take, by name, and run nothing."""

    def test_the_regression_tier(self):
        import contextlib
        import io
        import run_all
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            self.assertEqual(run_all.main(["--only", "example_studies"]), 2)
        self.assertIn("takes --jobs=N and --engines, and not '--only', 'example_studies'",
                      said.getvalue())
        self.assertNotIn("passed", said.getvalue())

    def test_what_engines_would_be_handed_is_asked_first(self):
        # M2's review 1, Z1: "--engines --only x" ran all 91 groups, then the
        # tier refused "--only". Nothing runs now - the runners stubbed.
        import contextlib
        import io
        import run_all
        called = []
        real_run, real_main = run_all._run, run_engines.main
        run_all._run = lambda name, env: called.append(name)
        run_engines.main = lambda argv: called.append(("engines", tuple(argv))) or 0
        said = io.StringIO()
        try:
            with contextlib.redirect_stdout(said):
                self.assertEqual(run_all.main(["--engines", "--only", "x"]), 2)
                self.assertEqual(run_all.main(["--engines", "no_such_check"]), 2)
        finally:
            run_all._run, run_engines.main = real_run, real_main
        self.assertEqual(called, [])
        self.assertIn("which it refuses: run_engines.py takes --quick and --list, and not "
                      "--only", said.getvalue())
        self.assertIn("no such check: no_such_check", said.getvalue())
        self.assertEqual(run_engines.refused(["--quick", "cantera_integration"]), "")

    def test_the_solver_tier(self):
        import contextlib
        import io
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            self.assertEqual(run_engines.main(["--only", "cantera_integration"]), 2)
        self.assertIn("takes --quick and --list, and not --only", said.getvalue())


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nTHE RUNNER SKIPS ONLY WHAT IS NOT HERE")
    sys.exit(0 if outcome.wasSuccessful() else 1)
