"""
Reviewer's repro, stage 7b review 14: M1b, round 1 (66f0168).

    python tests/repro_stage7b_review14.py

Each test states what should hold; on 66f0168 each FAILS. No solver, no
window.

  U1  the verdict table is not safe across threads: four threads reading 20
      keyed meshes (table bounded at 8), at a forced switch interval, raise
      RuntimeError / KeyError out of Mesh.problems();
  U2  the wire's dedup folds a second mesh into the first's block where
      they differ - measures stated empty, cells of another shape, faces in
      another order - and the second comes back as the first.
"""

import os
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import numpy as np    # noqa: E402
import g4meshfield    # noqa: E402
import g4wire         # noqa: E402

PTS = [[0.0, 0, 0], [1.0, 0, 0], [0.0, 1, 0], [0.0, 0, 1], [1.0, 1, 1]]


def mesh(**kw):
    m = {"geometry": "g", "frame": "f", "support": "body", "cell_type": "tetra",
         "points": [list(p) for p in PTS], "cells": [[0, 1, 2, 3], [1, 2, 3, 4]]}
    m.update(kw)
    return m


class Table(unittest.TestCase):

    def test_u1_the_table_is_safe_across_threads(self):
        keyed = []
        for i in range(20):
            d = mesh(geometry=f"g{i}")
            keyed.append((d, g4meshfield.verdict_key(
                (f"g{i}", "f", "body", "tetra"), np.asarray(d["points"], np.float64),
                np.asarray(d["cells"], np.int64), None, [], [])))
        errors = []

        def work(seed):
            for r in range(4000):
                d, key = keyed[(r * 7 + seed) % len(keyed)]
                m = g4meshfield.Mesh.from_dict(dict(d))
                object.__setattr__(m, "_key", key)
                try:
                    m.problems()
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{type(e).__name__}: {e}")

        before = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)
        try:
            threads = [threading.Thread(target=work, args=(s,)) for s in (0, 3, 5, 11)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        finally:
            sys.setswitchinterval(before)
        print(f"U1: {len(errors)} errors in 16000 reads; first {errors[:2]}")
        self.assertEqual(errors, [], "two threads at the verdict table at once raise out of "
                                     "Mesh.problems()")


class Wire(unittest.TestCase):

    def test_u2_a_mesh_folded_by_the_dedup_reads_back_as_sent(self):
        cases = {
            "measures stated empty": (mesh(), mesh(measures=[])),
            "cells of another shape": (mesh(), mesh(cells=[[0, 1], [2, 3], [1, 2], [3, 4]])),
            "faces in another order": (mesh(faces={"a": [0, 1, 9], "b": [0, 1, 8]}),
                                       mesh(faces={"b": [0, 1, 8], "a": [0, 1, 9]})),
        }
        for label, (a, b) in cases.items():
            with self.subTest(label):
                folder = tempfile.mkdtemp(prefix="review14_")
                wired = g4wire.dehydrate({"meshes": {"A": a, "B": b}},
                                         os.path.join(folder, "x.vtkhdf"))
                back = g4wire.hydrate(wired, folder, "repro")["meshes"]["B"]
                sent = g4meshfield.Mesh.from_dict(dict(b)).problems()
                read = g4meshfield.Mesh.from_dict(dict(back)).problems()
                print(f"U2 {label}: sent {sent} / read {read} / faces sent "
                      f"{list(b.get('faces', {}))} read {list(back.get('faces', {}))}")
                self.assertEqual(dict(back), b, f"{label}: B comes back as A")
                self.assertEqual(list(back.get("faces", {})), list(b.get("faces", {})),
                                 f"{label}: B's faces come back in A's order")
                self.assertEqual(read, sent, f"{label}: B's verdict changed on the wire")


if __name__ == "__main__":
    print("THE M1b ROUND-1 FINDINGS (review 14)")
    unittest.main(verbosity=1)
