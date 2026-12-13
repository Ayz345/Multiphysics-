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
        self.assertIn("takes --jobs=N, --alone=<group>,<group> and --engines, and not "
                      "'--only', 'example_studies'",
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


class MoreGroupsRunAlone(unittest.TestCase):
    """Stage 10: --alone=a,b keeps the groups it names out of the pool for
    that run only, after it, one at a time; ALONE, and a run that does not
    name it, are as before. Nothing runs: the runner's _run is stubbed and
    says which thread ran each group, and in what order."""

    def ran(self, argv):
        import contextlib
        import io
        import threading
        import types
        import run_all
        order, main = [], set()

        def stub(name, env):
            order.append(name)
            if threading.current_thread() is threading.main_thread():
                main.add(name)
            return types.SimpleNamespace(stdout="", stderr="", returncode=0)

        handed = []
        real_run, real_engines = run_all._run, run_engines.main
        run_all._run = stub
        run_engines.main = lambda given: handed.append(list(given)) or 0
        said = io.StringIO()
        try:
            with contextlib.redirect_stdout(said):
                code = run_all.main(argv)
        finally:
            run_all._run, run_engines.main = real_run, real_engines
        return code, order, main, handed, said.getvalue()

    def test_without_it_every_group_is_pooled(self):
        import run_all
        _code, order, main, _handed, _said = self.ran(["--jobs=4"])
        self.assertEqual(sorted(order), sorted(name for name, _w, _e in run_all.CHECKS))
        self.assertEqual(main, set(run_all.ALONE))
        self.assertEqual(run_all.ALONE, ())

    def test_the_named_groups_run_after_the_pool_one_at_a_time(self):
        import run_all
        _code, order, main, _handed, said = self.ran(["--jobs=4", "--alone=fmu,autofill_checks"])
        self.assertEqual(main, {"fmu", "autofill_checks"})
        self.assertEqual(set(order[-2:]), {"fmu", "autofill_checks"})
        self.assertEqual(len(order), len(run_all.CHECKS))
        # what is printed keeps the groups' order either way
        lines = said.splitlines()
        heads = [lines[i].split(" - ")[0] for i in range(1, len(lines) - 1)
                 if lines[i - 1] == lines[i + 1] == "=" * 72]
        self.assertEqual(heads, [name for name, _w, _e in run_all.CHECKS])

    def test_refused_before_anything_runs(self):
        for argv, why in ((["--alone=no_such_group"], "names no such group: no_such_group"),
                          (["--alone="], "has an empty name"),
                          (["--alone=fmu,"], "has an empty name"),
                          (["--alone=fmu", "--alone=fmu"], "takes --alone= once, not 2 times"),
                          (["--alone"], "and not '--alone'")):
            with self.subTest(argv=argv):
                code, order, _main, _handed, said = self.ran(["--jobs=4"] + argv)
                self.assertEqual(code, 2)
                self.assertEqual(order, [])
                self.assertIn(why, said)
                self.assertNotIn("passed", said)

    def test_it_is_not_handed_to_the_solver_tier(self):
        _code, _order, _main, handed, _said = self.ran(["--engines", "--jobs=4", "--alone=fmu"])
        self.assertEqual(handed, [[]])


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nTHE RUNNER SKIPS ONLY WHAT IS NOT HERE")
    sys.exit(0 if outcome.wasSuccessful() else 1)
