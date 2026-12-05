"""Stage 9b G-7 (GATE_S9B_G7_WORD R-239, R-241): SC2_NODEBB25 - SC2_NODEBB (Form B'') at the other end of the rings'
axial length, L_r 25 cm, with t_end 14510.0 s (10910 s + one model hour). No transport runs here and no run record is
read but the two surrogate outs' line the entry's literals come from.

  B1 THE ENTRIES: C_A and C_B by repr from s9b/plan5/s9b_surrogate_3_out.txt l.92 (sealed), EQUAL
     s9b_gaps/s9b_surrogate_5_out.txt l.92; C_A re-made from its line (4.869862675597089 kg x 595.0 J/kg-C); C_A + C_B =
     9000; SC2_NODEBB25 is SC2_NODEBB with the two capacities and t_end 14510.0, nothing else; SC2_NODEBB25_SMOKE is
     SC2_NODEBB_SMOKE with the two capacities, nothing else (SC2_SMOKE's own t_end); every old entry unchanged
     (a80973b); the three merges hold both names.
  B2 COMPOSED: SC2_NODEBB25's connection is SC2_NODEBB's but the two capacities; the block the same; node B's G and
     T_B(0) the same; the study's t_end 14510.0 (SC2_NODEBB's 10910.0); the segments on [0, 14510] at SEGMENT_SECONDS,
     every end a whole number of dt, the last 14510.0 exactly; the smoke likewise against SC2_NODEBB_SMOKE.

    .venv-engines/Scripts/python.exe -B tests/test_krusty_s9b_nodebb25.py   (from the worktree)
"""
import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import g4engine  # noqa: E402
import test_krusty_s9b_nodebb as bb  # noqa: E402

nb = bb.nb
OUTS = (Path("C:/dev/stage9_measurements/s9b/plan5/s9b_surrogate_3_out.txt"),
        Path("C:/dev/stage9_measurements/s9b_gaps/s9b_surrogate_5_out.txt"))
BASE_REV = "a80973b"
NEW = ("SC2_NODEBB25", "SC2_NODEBB25_SMOKE")
MERGED = bb.MERGED + ("S9B_NODEBB25_RUNS",)
T_END = 14510.0


def surrogate_line(out):
    line = out.read_bytes().decode("utf-8").replace("\r", "").splitlines()[91]
    m = re.fullmatch(r"   L_r 25 cm: M (\S+) kg; C_A (\S+) J/K at T_f; C_B (\S+) J/K; G (\S+) W/K; T_B\(0\) (\S+) K; .*", line)
    assert m, line
    return {k: float(v) for k, v in zip(("M", "C_A", "C_B", "G", "T_B0"), m.groups())}


def composed(runs):
    """{run: connection, block, produces, t_end} from the driver's compose, each in its own folder."""
    d = nb.driver()
    got = {}
    with tempfile.TemporaryDirectory() as folder:
        for run in runs:
            out = Path(folder) / run
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                made = d.compose(run, out, kinetics=str(ROOT / nb.KINETICS))
            assert made is not None, printed.getvalue()[-2000:]
            block = json.loads((out / "inputs" / "reactivity_feedback.json").read_text(encoding="utf-8"))
            block.pop("said")
            meshfem = [u for u in made[0].engine_uses if u.engine == "meshfem"]
            assert len(meshfem) == 1, meshfem
            got[run] = {"connection": nb.own_folder_named(json.loads(
                            (out / "inputs" / "meshfem_connection.json").read_text(encoding="utf-8")), str(out)),
                        "block": block, "produces": list(meshfem[0].produces),
                        "t_end": float(made[0].schedule["t_end"]), "dt": float(made[0].schedule["dt"])}
    return got


class B1_TheEntries(unittest.TestCase):

    @unittest.skipUnless(all(p.is_file() for p in OUTS), f"the records {OUTS[0]} and {OUTS[1]} are not both on this machine")
    def test_b1_the_literals_from_their_lines(self):
        sealed, five = (surrogate_line(o) for o in OUTS)
        self.assertEqual(sealed, five)
        d = nb.driver()
        ca = d.S9B_NODEBB25_CA["J_per_K"]
        cb = d.S9B_NODEBB25_RUNS["SC2_NODEBB25"]["node_b"]["J_per_K"]
        self.assertEqual((ca, cb), (sealed["C_A"], sealed["C_B"]))
        self.assertEqual(d.S9B_NODEBB25_RUNS["SC2_NODEBB25_SMOKE"]["node_b"]["J_per_K"], cb)
        self.assertEqual(sealed["M"], 4.869862675597089)
        self.assertEqual(ca, 4.869862675597089 * 595.0)
        self.assertLess(abs(ca + cb - 9000.0) / 9000.0, 1e-15)
        self.assertNotEqual(ca, d.S9B_NODEBB_CA["J_per_K"])

    @unittest.skipUnless(all(p.is_file() for p in OUTS), f"the records {OUTS[0]} and {OUTS[1]} are not both on this machine")
    def test_b1_each_is_its_base_with_the_keys(self):
        d = nb.driver()
        s = surrogate_line(OUTS[0])
        self.assertEqual(sorted(d.S9B_NODEBB25_RUNS), sorted(NEW))
        split = {"node_b": {"dT": 190.0, "loss_at_node_b": True, "J_per_K": s["C_B"]},
                 "coupled_capacity": {"J_per_K": s["C_A"], "weight": "capacity"}}
        self.assertEqual(d.S9B_NODEBB25_RUNS["SC2_NODEBB25"],
                         dict(d.S9B_NODEBB_RUNS["SC2_NODEBB"], **split, t_end=T_END))
        self.assertEqual(d.S9B_NODEBB25_RUNS["SC2_NODEBB25_SMOKE"], dict(d.S9B_NODEBB_RUNS["SC2_NODEBB_SMOKE"], **split))
        self.assertEqual(T_END, d.SC2["t_end"] + 3600.0)
        self.assertEqual(d.S9B_NODEBB25_RUNS["SC2_NODEBB25_SMOKE"]["t_end"], d.RECORD_RUNS["SC2_SMOKE"]["t_end"])
        for new in NEW:
            self.assertNotIn("fuel_capacity_J_per_K", d.S9B_NODEBB25_RUNS[new])

    def test_b1_every_old_entry_unchanged(self):
        old = {}
        for name in bb.MERGED:
            old.update(getattr(nb.driver_at(BASE_REV), name, {}))
        new = {}
        d = nb.driver()
        for name in MERGED:
            new.update(getattr(d, name, {}))
        self.assertEqual(sorted(set(new) - set(old)), sorted(NEW))
        self.assertEqual(set(old) - set(new), set())
        for k in old:
            self.assertEqual(new[k], old[k], k)

    def test_b1_each_merge_holds_both_names(self):
        import ast
        d = nb.driver()
        found = nb.merges_in_source()
        self.assertEqual(sorted(found), sorted(nb.MERGE_FUNCTIONS))
        for fn, node in found.items():
            runs = eval(compile(ast.Expression(node), str(nb.DRIVER_SOURCE), "eval"), dict(d.__dict__))
            for name in NEW:
                self.assertIn(name, runs, fn)
                self.assertEqual(runs[name], d.S9B_NODEBB25_RUNS[name], (fn, name))


@unittest.skipUnless(all(p.is_file() for p in OUTS), f"the records {OUTS[0]} and {OUTS[1]} are not both on this machine")
class B2_Composed(unittest.TestCase):

    def check(self, new, old, t_end):
        got = composed((new, old))
        c_new, c_old = got[new]["connection"], got[old]["connection"]
        s = surrogate_line(OUTS[0])
        self.assertEqual(got[new]["block"], got[old]["block"])
        self.assertEqual({k: v for k, v in c_new.items() if k not in ("node_b", "coupled_capacity")},
                         {k: v for k, v in c_old.items() if k not in ("node_b", "coupled_capacity")})
        self.assertEqual(c_new["coupled_capacity"], {"J_per_K": s["C_A"], "weight": "capacity"})
        self.assertEqual({k: v for k, v in c_new["node_b"].items() if k != "J_per_K"},
                         {k: v for k, v in c_old["node_b"].items() if k != "J_per_K"})
        self.assertEqual(c_new["node_b"]["J_per_K"], s["C_B"])
        self.assertEqual(c_new["node_b"]["G_W_per_K"], s["G"])
        self.assertEqual(c_new["node_b"]["T_start_K"], s["T_B0"])
        self.assertNotIn("fuel_capacity_J_per_K", c_new)
        self.assertEqual(got[new]["produces"], got[old]["produces"])
        self.assertEqual(got[new]["t_end"], t_end)
        ok, why = g4engine.make_adapter("meshfem", "probe", c_new).check(c_new, None)
        self.assertTrue(ok, why)
        return got

    def test_b2_the_run(self):
        got = self.check("SC2_NODEBB25", "SC2_NODEBB", T_END)
        self.assertEqual(got["SC2_NODEBB"]["t_end"], 10910.0)
        d = nb.driver()
        ends, off = d.segment_ends([0.0, T_END], got["SC2_NODEBB25"]["dt"])
        self.assertEqual(off, [])
        self.assertEqual(ends[-1], T_END)
        self.assertEqual(len(ends), 25)
        self.assertEqual(ends[:19], d.segment_ends([0.0, 10910.0], got["SC2_NODEBB"]["dt"])[0][:18] + [11400.0])
        print(f"B2 SC2_NODEBB25: t_end {got['SC2_NODEBB25']['t_end']!r}; {len(ends)} segments, the last {ends[-2]!r}-"
              f"{ends[-1]!r}")

    def test_b2_the_smoke(self):
        d = nb.driver()
        self.check("SC2_NODEBB25_SMOKE", "SC2_NODEBB_SMOKE", float(d.RECORD_RUNS["SC2_SMOKE"]["t_end"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
