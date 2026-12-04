"""Stage 9b k run (GATE_S9B_K_READ_RECORD R-260; GATE_S9B_NODEBB25_RESULT_RECORD R-262, R-263): SC2_NODEBB_K385 -
SC2_NODEBB (Form B'', L_r 0, the model of record) with the fuel's conductivity stated as ONE number, 38.5 W/m-K, in SC2's
one-number form, everything else SC2_NODEBB's. No transport runs here and no run record is read.

  K1 THE ENTRIES: SC2_NODEBB_K385 is SC2_NODEBB's entry with conductivity 38.5 (SC2's 37.5 + 1.0), nothing else (its
     node_b, coupled_capacity and t_end 10910.0 SC2_NODEBB's); SC2_NODEBB_K385_SMOKE is SC2_NODEBB_SMOKE with the same
     conductivity, nothing else; every old entry unchanged (b7e2f7b); the three merges hold both names.
  K2 COMPOSED: SC2_NODEBB_K385's connection is SC2_NODEBB's but its conductivity, 38.5 (one number) against 37.5; the
     block the same; node B and C_A the same; t_end 10910.0 both, the segments the same; the smoke likewise against
     SC2_NODEBB_SMOKE.

    C:/dev/Geant4app/.venv-engines/Scripts/python.exe -B tests/test_krusty_s9b_k385.py   (from the worktree)
"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import g4engine  # noqa: E402
import test_krusty_s9b_nodebb25 as b25  # noqa: E402

nb = b25.nb
BASE_REV = "b7e2f7b"
NEW = ("SC2_NODEBB_K385", "SC2_NODEBB_K385_SMOKE")
MERGED = b25.MERGED + ("S9B_K385_RUNS",)
K = 38.5


class K1_TheEntries(unittest.TestCase):

    def test_k1_each_is_its_base_with_k(self):
        d = nb.driver()
        self.assertEqual(sorted(d.S9B_K385_RUNS), sorted(NEW))
        self.assertEqual(d.S9B_K385_RUNS["SC2_NODEBB_K385"], dict(d.S9B_NODEBB_RUNS["SC2_NODEBB"], conductivity=K))
        self.assertEqual(d.S9B_K385_RUNS["SC2_NODEBB_K385_SMOKE"],
                         dict(d.S9B_NODEBB_RUNS["SC2_NODEBB_SMOKE"], conductivity=K))
        self.assertEqual(K, d.SC2["conductivity"] + 1.0)
        self.assertEqual(d.S9B_NODEBB_RUNS["SC2_NODEBB"]["conductivity"], 37.5)
        run = d.S9B_K385_RUNS["SC2_NODEBB_K385"]
        self.assertEqual(run["t_end"], 10910.0)
        self.assertEqual(run["node_b"], d.S9B_NODEBB_RUNS["SC2_NODEBB"]["node_b"])
        self.assertEqual(run["coupled_capacity"], d.S9B_NODEBB_CA)
        self.assertIsInstance(run["conductivity"], float)

    def test_k1_every_old_entry_unchanged(self):
        old = {}
        for name in b25.MERGED:
            old.update(getattr(nb.driver_at(BASE_REV), name, {}))
        new = {}
        d = nb.driver()
        for name in MERGED:
            new.update(getattr(d, name, {}))
        self.assertEqual(sorted(set(new) - set(old)), sorted(NEW))
        self.assertEqual(set(old) - set(new), set())
        for k in old:
            self.assertEqual(new[k], old[k], k)

    def test_k1_each_merge_holds_both_names(self):
        import ast
        d = nb.driver()
        found = nb.merges_in_source()
        self.assertEqual(sorted(found), sorted(nb.MERGE_FUNCTIONS))
        for fn, node in found.items():
            runs = eval(compile(ast.Expression(node), str(nb.DRIVER_SOURCE), "eval"), dict(d.__dict__))
            for name in NEW:
                self.assertIn(name, runs, fn)
                self.assertEqual(runs[name], d.S9B_K385_RUNS[name], (fn, name))


class K2_Composed(unittest.TestCase):

    def check(self, new, old, t_end):
        got = b25.composed((new, old))
        c_new, c_old = got[new]["connection"], got[old]["connection"]
        self.assertEqual(got[new]["block"], got[old]["block"])
        self.assertEqual({k: v for k, v in c_new.items() if k != "conductivity"},
                         {k: v for k, v in c_old.items() if k != "conductivity"})
        self.assertEqual(c_new["conductivity"], K)
        self.assertEqual(c_old["conductivity"], 37.5)
        self.assertEqual(got[new]["produces"], got[old]["produces"])
        self.assertEqual(got[new]["t_end"], t_end)
        self.assertEqual(got[old]["t_end"], t_end)
        ok, why = g4engine.make_adapter("meshfem", "probe", c_new).check(c_new, None)
        self.assertTrue(ok, why)
        return got

    def test_k2_the_run(self):
        got = self.check("SC2_NODEBB_K385", "SC2_NODEBB", 10910.0)
        d = nb.driver()
        ends, off = d.segment_ends([0.0, 10910.0], got["SC2_NODEBB_K385"]["dt"])
        self.assertEqual(off, [])
        self.assertEqual(ends[-1], 10910.0)
        self.assertEqual(len(ends), 19)
        print(f"K2 SC2_NODEBB_K385: conductivity {got['SC2_NODEBB_K385']['connection']['conductivity']!r}; t_end "
              f"{got['SC2_NODEBB_K385']['t_end']!r}; {len(ends)} segments, the last {ends[-2]!r}-{ends[-1]!r}")

    def test_k2_the_smoke(self):
        d = nb.driver()
        self.check("SC2_NODEBB_K385_SMOKE", "SC2_NODEBB_SMOKE", float(d.RECORD_RUNS["SC2_SMOKE"]["t_end"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
