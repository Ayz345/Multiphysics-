"""
Reviewer's repro, stage 7b review 20: M2, round 1 (d18701e).

    python tests/repro_stage7b_review20.py

Each test states what should hold; on d18701e each FAILS. No solver, no
window, and no group of run_all is run: its runner is replaced by one that
only records being called.

  Z1  run_all.py with --engines takes any other argument unread: "--engines
      --only x" runs every group, then hands "--only x" to the tier, which
      refuses it - the 11 October slip's shape, under --engines;
  Z2  a coupling window's row is converted, not checked: "converged": "false"
      or "no" reads as converged, a window 1.7 or true as window 1, a count
      "3" as 3 - a record that cannot be the run's is carried.
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

import g4engine       # noqa: E402


class Runner(unittest.TestCase):

    def test_z1_an_argument_beside_engines_is_refused_before_any_group(self):
        import run_all
        import run_engines
        called = []
        real_run, real_engines = run_all._run, run_engines.main
        run_all._run = lambda name, env: called.append(name)
        run_engines.main = lambda argv: called.append(("engines", tuple(argv))) or 0
        try:
            code = run_all.main(["--engines", "--only", "x"])
        finally:
            run_all._run, run_engines.main = real_run, real_engines
        print(f"Z1: exit {code}; groups run before a refusal: {len(called)} "
              f"(first {called[:2]}, last {called[-1:]})")
        self.assertEqual(called, [], "run_all --engines --only x runs every group before "
                                     "the tier refuses '--only'")


class Windows(unittest.TestCase):

    def test_z2_a_window_row_not_as_written_is_refused(self):
        base = {"window": 1, "t": 0.01, "iterations": 2, "converged": True,
                "residuals": [[1e-3]]}
        for label, change in (("converged 'false'", {"converged": "false"}),
                              ("converged 'no'", {"converged": "no"}),
                              ("window 1.7", {"window": 1.7}),
                              ("window true", {"window": True}),
                              ("iterations '3'", {"iterations": "3"})):
            with self.subTest(label):
                try:
                    got = g4engine._windows_from([dict(base, **change)])[0]
                except (TypeError, ValueError, KeyError) as error:
                    got = f"refused: {error}"
                print(f"Z2 {label}: {got}")
                self.assertIsInstance(got, str, f"{label} is carried as {got}")


if __name__ == "__main__":
    print("THE M2 ROUND-1 FINDINGS (review 20)")
    unittest.main(verbosity=1)
