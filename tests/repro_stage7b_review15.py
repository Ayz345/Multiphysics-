"""
Reviewer's repro, stage 7b review 15: M1b, round 2 (7b41c2b).

    python tests/repro_stage7b_review15.py

The test states what should hold; on 7b41c2b it FAILS. No solver, no window.

  V1  a hit does not become the entry's owner: mesh A (checked whole) owns
      the entry, mesh B of the same content hits and holds the same
      measures, A is collected - and a third read C misses ("owner gone")
      and checks whole, while B still holds the content's measures. Seen on
      study 28's real run: OpenMC's 1,280-point mesh, its last read.
"""

import gc
import os
import sys
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import numpy as np    # noqa: E402
import g4meshfield    # noqa: E402

PTS = [[0.0, 0, 0], [1.0, 0, 0], [0.0, 1, 0], [0.0, 0, 1], [1.0, 1, 1]]
CELLS = [[0, 1, 2, 3], [1, 2, 3, 4]]


def keyed():
    mesh = g4meshfield.Mesh("g", "f", PTS, "tetra", CELLS)
    key = g4meshfield.verdict_key(("g", "f", "body", "tetra"), np.asarray(PTS, np.float64),
                                  np.asarray(CELLS, np.int64), None, [], [])
    object.__setattr__(mesh, "_key", key)
    return mesh


class Owner(unittest.TestCase):

    def test_v1_a_live_mesh_that_hit_keeps_the_verdict(self):
        g4meshfield._verdicts.clear()
        whole = []
        real = g4meshfield.Mesh._find_problems

        def counted(self):
            whole.append(len(self.points))
            return real(self)

        with patch.object(g4meshfield.Mesh, "_find_problems", counted):
            a = keyed()
            a.problems()                    # checked whole; owns the entry
            b = keyed()
            b.problems()                    # a hit: holds a's measures
            self.assertIs(b._measures, a._measures)
            del a
            gc.collect()
            c = keyed()
            c.problems()
        print(f"V1: whole checks {len(whole)} (A, then C?); B alive holding the measures: "
              f"{b._measures is not None}")
        self.assertEqual(len(whole), 1, "a read of content a live mesh (B) holds checks "
                                        "whole, because the entry's owner (A) was collected")


if __name__ == "__main__":
    print("THE M1b ROUND-2 FINDING (review 15)")
    unittest.main(verbosity=1)
