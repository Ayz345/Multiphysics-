"""
Reviewer's repro, stage 7b review 22: M2, round 2 (6c8052a).

    python tests/repro_stage7b_review22.py

Both tests FAIL on 6c8052a and on its parent f142121: what Z2's mend says
("read as written, never converted ... refused by name") misses two rows.
No solver, no window.

  AB1  a window's number written as an integer too large for a float (t,
       balance, a residual) raises a bare OverflowError - out of
       Response.from_dict (which catches TypeError/ValueError/AttributeError)
       and out of g4runfile.load (TypeError/ValueError/KeyError).
  AB2  residuals written as false, {}, 0 or "" are read as no residuals.
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4engine       # noqa: E402

GOOD = {"window": 1, "iterations": 2, "converged": True, "t": 1.0,
        "residuals": [[1e-3, 1e-5]]}


class AsWritten(unittest.TestCase):

    def test_ab1_a_number_too_large_is_refused_by_name(self):
        for name, change in (("t", {"t": 10 ** 400}), ("balance", {"balance": 10 ** 400}),
                             ("residuals", {"residuals": [[10 ** 400]]})):
            with self.subTest(name):
                with self.assertRaises(ValueError) as caught:
                    g4engine._windows_from([dict(GOOD, **change)])
                self.assertIn(name, str(caught.exception))
        response = g4engine.Response.from_dict({"values": {},
                                                "windows": [dict(GOOD, t=10 ** 400)]})
        self.assertTrue(response.errors, "the response is refused, not raised")

    def test_ab2_residuals_that_are_no_list_are_refused(self):
        for written in (False, {}, 0, ""):
            with self.subTest(written=written):
                with self.assertRaises(ValueError):
                    g4engine._windows_from([dict(GOOD, residuals=written)])


if __name__ == "__main__":
    print("THE M2 ROUND-2 OBSERVATIONS (review 22)")
    unittest.main(verbosity=1)
