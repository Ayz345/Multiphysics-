"""
Stage 8, M2 (Gate's ruling of 19 October 2026, 08:45): every tests/test_*.py is a run_all group. M2-14's three test
files - test_krusty_example, test_engine_where and test_stated_density - were not, so the whole line on a3b5d17 ran them
only by hand, and hardline_select, which reads run_all.CHECKS, could not see them in its "whole" either. This names each
test file no group names and each group whose file is missing, and holds itself to the same rule.

    python tests/test_run_all_groups.py
"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import run_all  # noqa: E402

GROUPS = [check[0] for check in run_all.CHECKS]
FILES = sorted(path.stem[len("test_"):] for path in HERE.glob("test_*.py"))


class EveryTestFileIsAGroup(unittest.TestCase):

    def test_every_test_file_is_a_group(self):
        self.assertEqual([f"tests/test_{name}.py" for name in FILES if name not in GROUPS], [],
                         "these test files are no run_all group, so no line runs them")

    def test_every_group_has_its_file(self):
        self.assertEqual([name for name in GROUPS if name not in FILES], [])

    def test_no_group_is_named_twice(self):
        self.assertEqual(sorted({name for name in GROUPS if GROUPS.count(name) > 1}), [])

    def test_this_check_is_a_group(self):
        self.assertIn("run_all_groups", GROUPS)


class TheComparerMasksItsListOnly(unittest.TestCase):
    """compare_run_all.py reads a serial run beside a parallel one, masking a
    stated list and nothing else. Its self-test (moves it must see, clock
    lines and names it must not) runs in every line, not only by hand."""

    def test_its_self_test(self):
        import contextlib
        import io
        import compare_run_all
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            self.assertEqual(compare_run_all.selftest(), 0, said.getvalue())
        self.assertIn("SELF-TEST PASSED", said.getvalue())

    def test_the_list(self):
        import compare_run_all
        self.assertEqual([what for what, _pattern, _put in compare_run_all.MASKS],
                         ["the runner's started and ended line", "unittest's time on its Ran line",
                          "a temporary folder's name",
                          "a stand-in server's report of a dropped connection"])


if __name__ == "__main__":
    print("EVERY TEST FILE IS A RUN_ALL GROUP")
    print(f"{len(FILES)} test files, {len(GROUPS)} groups")
    unittest.main(verbosity=1)
