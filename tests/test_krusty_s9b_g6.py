"""Stage 9b G-6 at L_r 0 (GATE_S9B_G6_G4_ENGINE_WORD R-281): SC2_NODEBB_T21000 - SC2_NODEBB (Form B'', L_r 0, k 37.5, the
model of record) with ONE change, a later t_end, 21000.0 s (Gate's choice of the length), everything else SC2_NODEBB's.
No transport runs here and no run record is read.

  G1 THE ENTRIES: SC2_NODEBB_T21000 is SC2_NODEBB's entry with t_end 21000.0, nothing else (its node_b,
     coupled_capacity, conductivity 37.5 and segments SC2_NODEBB's); SC2_NODEBB_T21000_SMOKE is SC2_NODEBB_SMOKE with
     t_end 120.0, nothing else; every old entry unchanged (6540e22); the three merges hold both names.
  G2 COMPOSED: SC2_NODEBB_T21000's connection, block and produced quantities are SC2_NODEBB's, whole; only the study's
     t_end differs, 21000.0 against 10910.0; the smoke likewise against SC2_NODEBB_SMOKE (120.0 against 60.0).
  G3 THE SEGMENTS (R-282's control, the driver's part): [0, 21000] is 35 segments of 600 s, every end a whole number
     of dt; its first 18 ends are SC2_NODEBB's first 18 (to 10800 s), and its 19th runs 10800-11400 where SC2_NODEBB's
     runs 10800-10910; the smoke's 12 segments of 10 s hold SC2_NODEBB_SMOKE's first 5 ends (to 50 s), its 6th runs
     50-60 s in both.

    C:/dev/Geant4app/.venv-engines/Scripts/python.exe -B tests/test_krusty_s9b_g6.py   (from the worktree)
"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import g4engine  # noqa: E402
import test_krusty_s9b_k385 as k385  # noqa: E402

b25 = k385.b25
nb = k385.nb
BASE_REV = "6540e22"
NEW = ("SC2_NODEBB_T21000", "SC2_NODEBB_T21000_SMOKE")
MERGED = k385.MERGED + ("S9B_G6_RUNS",)
T_END = 21000.0
T_END_SMOKE = 120.0


class G1_TheEntries(unittest.TestCase):

    def test_g1_each_is_its_base_with_t_end(self):
        d = nb.driver()
        self.assertEqual(sorted(d.S9B_G6_RUNS), sorted(NEW))
        self.assertEqual(d.S9B_G6_RUNS["SC2_NODEBB_T21000"], dict(d.S9B_NODEBB_RUNS["SC2_NODEBB"], t_end=T_END))
        self.assertEqual(d.S9B_G6_RUNS["SC2_NODEBB_T21000_SMOKE"],
                         dict(d.S9B_NODEBB_RUNS["SC2_NODEBB_SMOKE"], t_end=T_END_SMOKE))
        run, base = d.S9B_G6_RUNS["SC2_NODEBB_T21000"], d.S9B_NODEBB_RUNS["SC2_NODEBB"]
        self.assertEqual({k: v for k, v in run.items() if k != "t_end"}, {k: v for k, v in base.items() if k != "t_end"})
        self.assertEqual(base["t_end"], 10910.0)
        self.assertEqual(run["conductivity"], 37.5)
        self.assertEqual(run["segments"], d.SEGMENT_SECONDS)
        self.assertIsInstance(run["t_end"], float)
        smoke, sbase = d.S9B_G6_RUNS["SC2_NODEBB_T21000_SMOKE"], d.S9B_NODEBB_RUNS["SC2_NODEBB_SMOKE"]
        self.assertEqual(sbase["t_end"], 60.0)
        self.assertEqual(smoke["t_end"], 2 * sbase["t_end"])

    def test_g1_every_old_entry_unchanged(self):
        old = {}
        for name in k385.MERGED:
            old.update(getattr(nb.driver_at(BASE_REV), name, {}))
        new = {}
        d = nb.driver()
        for name in MERGED:
            new.update(getattr(d, name, {}))
        self.assertEqual(sorted(set(new) - set(old)), sorted(NEW))
        self.assertEqual(set(old) - set(new), set())
        for k in old:
            self.assertEqual(new[k], old[k], k)

    def test_g1_each_merge_holds_both_names(self):
        import ast
        d = nb.driver()
        found = nb.merges_in_source()
        self.assertEqual(sorted(found), sorted(nb.MERGE_FUNCTIONS))
        for fn, node in found.items():
            runs = eval(compile(ast.Expression(node), str(nb.DRIVER_SOURCE), "eval"), dict(d.__dict__))
            for name in NEW:
                self.assertIn(name, runs, fn)
                self.assertEqual(runs[name], d.S9B_G6_RUNS[name], (fn, name))


class G2_Composed(unittest.TestCase):

    def check(self, new, old, t_new, t_old):
        got = b25.composed((new, old))
        c_new, c_old = got[new]["connection"], got[old]["connection"]
        self.assertEqual(c_new, c_old)
        self.assertEqual(got[new]["block"], got[old]["block"])
        self.assertEqual(got[new]["produces"], got[old]["produces"])
        self.assertEqual(got[new]["dt"], got[old]["dt"])
        self.assertEqual(got[new]["t_end"], t_new)
        self.assertEqual(got[old]["t_end"], t_old)
        ok, why = g4engine.make_adapter("meshfem", "probe", c_new).check(c_new, None)
        self.assertTrue(ok, why)
        return got

    def test_g2_the_run(self):
        got = self.check("SC2_NODEBB_T21000", "SC2_NODEBB", T_END, 10910.0)
        print(f"G2 SC2_NODEBB_T21000: t_end {got['SC2_NODEBB_T21000']['t_end']!r} against SC2_NODEBB's "
              f"{got['SC2_NODEBB']['t_end']!r}; dt {got['SC2_NODEBB_T21000']['dt']!r}; the connection, block and "
              f"produced quantities EQUAL")

    def test_g2_the_smoke(self):
        self.check("SC2_NODEBB_T21000_SMOKE", "SC2_NODEBB_SMOKE", T_END_SMOKE, 60.0)


class G3_TheSegments(unittest.TestCase):

    def test_g3_the_run(self):
        d = nb.driver()
        dt = 5.0
        ends, off = d.segment_ends([0.0, T_END], dt, d.SEGMENT_SECONDS)
        old, old_off = d.segment_ends([0.0, 10910.0], dt, d.SEGMENT_SECONDS)
        self.assertEqual((off, old_off), ([], []))
        self.assertEqual(len(ends), 35)
        self.assertEqual(ends, [600.0 * k for k in range(1, 36)])
        self.assertEqual(len(old), 19)
        self.assertEqual(ends[:18], old[:18])
        self.assertEqual((ends[17], ends[18]), (10800.0, 11400.0))
        self.assertEqual((old[17], old[18]), (10800.0, 10910.0))
        self.assertEqual(round(T_END / dt), 4200)
        print(f"G3 SC2_NODEBB_T21000: {len(ends)} segments, the last {ends[-2]!r}-{ends[-1]!r}; the first 18 ends "
              f"SC2_NODEBB's (to {old[17]!r} s); the 19th {ends[17]!r}-{ends[18]!r} against {old[17]!r}-{old[18]!r}; "
              f"{round(T_END / dt)} steps against {round(10910.0 / dt)}")

    def test_g3_the_smoke(self):
        d = nb.driver()
        seg = d.S9B_G6_RUNS["SC2_NODEBB_T21000_SMOKE"]["segments"]
        self.assertEqual(seg, d.S9B_NODEBB_RUNS["SC2_NODEBB_SMOKE"]["segments"])
        ends, off = d.segment_ends([0.0, T_END_SMOKE], 5.0, seg)
        old, old_off = d.segment_ends([0.0, 60.0], 5.0, seg)
        self.assertEqual((off, old_off), ([], []))
        self.assertEqual(len(ends), 12)
        self.assertEqual(ends[:6], old)


if __name__ == "__main__":
    unittest.main(verbosity=2)
