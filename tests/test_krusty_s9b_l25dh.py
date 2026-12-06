"""Stage 9b L25DH (GATE_S9B_L25DH_PLAN_WORD R-515 to R-517): the rings' length bracket on the model of record (R-506).
SC2_NODEBB25_DH_R4LO is SC2_NODEBB25's entry (L_r 25: node B's C_B 6102.4317080197325 J/K and C_A 2897.568291980268 J/K)
with P-I's R4LO decay heat (S9B_PI_R4LO) and t_end 10910.0 s, the model of record's (not SC2_NODEBB25's 14510.0); so it
differs from SC2_NODEBB_DH_R4LO by the L_r split alone. No constant is new. No transport runs here, no mesh is made,
and no run record is read.

  L1 THE ENTRIES: SC2_NODEBB25_DH_R4LO is SC2_NODEBB25's entry with decay_heat S9B_PI_R4LO and t_end 10910.0, nothing
     else; SC2_NODEBB25_DH_R4LO_SMOKE is SC2_NODEBB25_SMOKE's with decay_heat only; the constants by repr; every old
     entry unchanged (f38505d); the three merges hold both names.
  L2 COMPOSED: the run's connection is SC2_NODEBB25's plus decay_heat only (from_t 7200.0, the switch), and
     SC2_NODEBB_DH_R4LO's but node_b and coupled_capacity (the L_r split); block, produced quantities and dt EQUAL to
     both; t_end 10910.0 (SC2_NODEBB_DH_R4LO's); the adapter's check passes. The smoke's: SC2_NODEBB25_SMOKE's plus
     decay_heat only, from_t 30.0.
  L3 THE SEGMENTS: the run's are SC2_NODEBB_DH_R4LO's (19, the last 10800-10910); the smoke's 6 of 10 s, 12 steps.

    .venv-engines/Scripts/python.exe -B tests/test_krusty_s9b_l25dh.py   (from the worktree)
"""
import ast
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import g4engine  # noqa: E402
import test_krusty_s9b_pi as pit  # noqa: E402

g4t = pit.g4t
b25 = pit.b25
nb = pit.nb
BASE_REV = "f38505d"
NEW = ("SC2_NODEBB25_DH_R4LO", "SC2_NODEBB25_DH_R4LO_SMOKE")
MERGED = pit.MERGED + ("S9B_L25DH_RUNS",)
R4LO = {"form": "R4lo", "f_dep": 0.94, "T_op": 97092.0,
        "points": [[60.0, 0.03], [300.0, 0.04], [1800.0, 0.05], [86400.0, 0.06]]}
C_B = 6102.4317080197325
C_A = {"J_per_K": 2897.568291980268, "weight": "capacity"}
T_END = 10910.0


class L1_TheEntries(unittest.TestCase):

    def test_l1_each_entry_is_its_base_with_decay_heat_and_the_record_t_end(self):
        d = nb.driver()
        self.assertEqual(sorted(d.S9B_L25DH_RUNS), sorted(NEW))
        self.assertEqual(d.S9B_PI_R4LO, R4LO)
        base, smoke = d.S9B_NODEBB25_RUNS["SC2_NODEBB25"], d.S9B_NODEBB25_RUNS["SC2_NODEBB25_SMOKE"]
        run, run_smoke = d.S9B_L25DH_RUNS["SC2_NODEBB25_DH_R4LO"], d.S9B_L25DH_RUNS["SC2_NODEBB25_DH_R4LO_SMOKE"]
        self.assertEqual(g4t.added(run, base), ({"decay_heat": R4LO, "t_end": T_END}, []))
        self.assertEqual(g4t.added(run_smoke, smoke), ({"decay_heat": R4LO}, []))
        self.assertEqual(base["t_end"], 14510.0)
        self.assertEqual(repr(run["t_end"]), repr(T_END))
        for r in (run, run_smoke):
            self.assertEqual(repr(r["node_b"]["J_per_K"]), repr(C_B))
            self.assertEqual(r["coupled_capacity"], C_A)
            self.assertEqual(repr(r["coupled_capacity"]["J_per_K"]), repr(C_A["J_per_K"]))
            self.assertEqual(r["decay_heat"], R4LO)
        self.assertEqual((run["switch"], run_smoke["switch"]), (7200.0, 30.0))
        self.assertNotIn("decay_heat", base)
        self.assertNotIn("decay_heat", smoke)

    def test_l1_the_run_is_the_model_of_records_but_the_l_r_split(self):
        d = nb.driver()
        run, dh = d.S9B_L25DH_RUNS["SC2_NODEBB25_DH_R4LO"], d.S9B_PI_RUNS["SC2_NODEBB_DH_R4LO"]
        self.assertEqual(sorted(g4t.added(run, dh)[0]), ["coupled_capacity", "node_b"])
        self.assertEqual(g4t.added(run, dh)[1], [])

    def test_l1_every_old_entry_unchanged(self):
        old = {}
        for name in pit.MERGED:
            old.update(getattr(nb.driver_at(BASE_REV), name, {}))
        new = {}
        d = nb.driver()
        for name in MERGED:
            new.update(getattr(d, name, {}))
        self.assertEqual(sorted(set(new) - set(old)), sorted(NEW))
        self.assertEqual(set(old) - set(new), set())
        for k in old:
            self.assertEqual(new[k], old[k], k)

    def test_l1_each_merge_holds_both_names(self):
        d = nb.driver()
        found = nb.merges_in_source()
        self.assertEqual(sorted(found), sorted(nb.MERGE_FUNCTIONS))
        for fn, node in found.items():
            runs = eval(compile(ast.Expression(node), str(nb.DRIVER_SOURCE), "eval"), dict(d.__dict__))
            for name in NEW:
                self.assertIn(name, runs, fn)
                self.assertEqual(runs[name], d.S9B_L25DH_RUNS[name], (fn, name))


class L2_Composed(unittest.TestCase):

    @staticmethod
    def differ(a, b):
        return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))

    def test_l2_the_run(self):
        got = b25.composed(("SC2_NODEBB25_DH_R4LO", "SC2_NODEBB25", "SC2_NODEBB_DH_R4LO"))
        new, l25, dh = got["SC2_NODEBB25_DH_R4LO"], got["SC2_NODEBB25"], got["SC2_NODEBB_DH_R4LO"]
        self.assertEqual(self.differ(new["connection"], l25["connection"]), ["decay_heat"])
        self.assertEqual(new["connection"]["decay_heat"], dict(R4LO, from_t=7200.0))
        self.assertEqual(new["connection"]["after"]["t"], 7200.0)
        self.assertEqual(self.differ(new["connection"], dh["connection"]), ["coupled_capacity", "node_b"])
        for k in ("block", "produces", "dt"):
            self.assertEqual(new[k], l25[k], k)
            self.assertEqual(new[k], dh[k], k)
        self.assertEqual((new["t_end"], l25["t_end"], dh["t_end"]), (T_END, 14510.0, T_END))
        ok, why = g4engine.make_adapter("meshfem", "probe", new["connection"]).check(new["connection"], None)
        self.assertTrue(ok, why)
        print("L2: the run's connection is SC2_NODEBB25's plus decay_heat (from_t 7200.0), SC2_NODEBB_DH_R4LO's but "
              "node_b and coupled_capacity; t_end 10910.0")

    def test_l2_the_smoke(self):
        got = b25.composed(("SC2_NODEBB25_DH_R4LO_SMOKE", "SC2_NODEBB25_SMOKE"))
        new, old = got["SC2_NODEBB25_DH_R4LO_SMOKE"], got["SC2_NODEBB25_SMOKE"]
        self.assertEqual(self.differ(new["connection"], old["connection"]), ["decay_heat"])
        self.assertEqual(new["connection"]["decay_heat"], dict(R4LO, from_t=30.0))
        for k in ("block", "produces", "dt", "t_end"):
            self.assertEqual(new[k], old[k], k)
        ok, why = g4engine.make_adapter("meshfem", "probe", new["connection"]).check(new["connection"], None)
        self.assertTrue(ok, why)


class L3_TheSegments(unittest.TestCase):

    def test_l3_the_run(self):
        d = nb.driver()
        run = d.S9B_L25DH_RUNS["SC2_NODEBB25_DH_R4LO"]
        ends, off = d.segment_ends([0.0, run["t_end"]], 5.0, run["segments"])
        old, old_off = d.segment_ends([0.0, T_END], 5.0, d.S9B_PI_RUNS["SC2_NODEBB_DH_R4LO"]["segments"])
        self.assertEqual((off, old_off), ([], []))
        self.assertEqual(ends, old)
        self.assertEqual(len(ends), 19)
        self.assertEqual((ends[17], ends[18]), (10800.0, 10910.0))

    def test_l3_the_smoke(self):
        d = nb.driver()
        run = d.S9B_L25DH_RUNS["SC2_NODEBB25_DH_R4LO_SMOKE"]
        ends, off = d.segment_ends([0.0, run["t_end"]], 5.0, run["segments"])
        self.assertEqual(off, [])
        self.assertEqual(ends, [10.0, 20.0, 30.0, 40.0, 50.0, 60.0])
        self.assertEqual(round(run["t_end"] / 5.0), 12)


if __name__ == "__main__":
    unittest.main(verbosity=2)
