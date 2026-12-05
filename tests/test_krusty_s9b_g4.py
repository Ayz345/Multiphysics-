"""Stage 9b G-4 (GATE_S9B_G6_G4_ENGINE_WORD R-283; GATE_S9B_G6_RESULT_RECORD R-331): SC2_NODEBB_H4 - SC2_NODEBB (Form B'',
L_r 0, k 37.5, t_end 10910.0 s, the model of record) with ONE change, S-4b's mesh and shape: FIX_H4_KEYS (mesh_size
0.004 m and the 0.004 m heat shape stated by its sha256), everything else SC2_NODEBB's. No transport runs here, no mesh
is made, and no run record is read.

  G1 THE ENTRIES: SC2_NODEBB_H4 is SC2_NODEBB's entry with FIX_H4_KEYS, nothing else; FIX_H4_KEYS is the one change
     S-4b's SC2_A2_H4 made to SC2_A2; SC2_NODEBB_H4_SMOKE is SC2_NODEBB's entry with the keys SC2_A2_H4_SMOKE adds to
     SC2_A2 (FIX_H4_KEYS, t_end 60.0, switch 30.0, segments 30.0), nothing else; every old entry unchanged (3a32827);
     the three merges hold both names.
  G2 COMPOSED: SC2_NODEBB_H4's connection is SC2_NODEBB's but mesh_size (0.004 against 0.005) and heat_shape (the
     stated file's copy, sha256 62ce3a38..., against the shipped one), the same two keys that SC2_A2_H4's differs from
     SC2_A2's by; block, produced quantities, dt and t_end EQUAL; the adapter's check passes; a wrong stated hash STOPS
     compose.
  G3 THE SEGMENTS: SC2_NODEBB_H4's are SC2_NODEBB's (19, the last 10800-10910); the smoke's 2 of 30 s, 12 steps.

    .venv-engines/Scripts/python.exe -B tests/test_krusty_s9b_g4.py   (from the worktree)
"""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import g4engine  # noqa: E402
import test_krusty_s9b_g6 as g6  # noqa: E402

b25 = g6.b25
nb = g6.nb
BASE_REV = "3a32827"
NEW = ("SC2_NODEBB_H4", "SC2_NODEBB_H4_SMOKE")
MERGED = g6.MERGED + ("S9B_G4_RUNS",)
SHAPE_SHA = "62ce3a3857ca1a41d56fed9a1fc7f5026e2479d15ef15b6c6c3e2e3b045bf4b4"
H4_SHAPE = Path("C:/dev/stage9_measurements/m3/fix/shape/h0.004/heat_shape.json")  # the driver's FIX_SHAPE_H4 path


def added(run, base):
    """The keys of `run` that `base` lacks or holds otherwise, with run's values; and the keys base holds that run lacks."""
    more = {k: v for k, v in run.items() if k not in base or base[k] != v}
    return more, sorted(set(base) - set(run))


class G1_TheEntries(unittest.TestCase):

    def test_g1_the_run_is_its_base_with_the_h4_keys(self):
        d = nb.driver()
        self.assertEqual(sorted(d.S9B_G4_RUNS), sorted(NEW))
        base = d.S9B_NODEBB_RUNS["SC2_NODEBB"]
        run = d.S9B_G4_RUNS["SC2_NODEBB_H4"]
        self.assertEqual(run, dict(base, **d.FIX_H4_KEYS))
        self.assertEqual(added(run, base), (d.FIX_H4_KEYS, []))
        self.assertNotIn("mesh_size", base)
        self.assertNotIn("heat_shape", base)
        self.assertEqual(d.FIX_H4_KEYS, {"mesh_size": 0.004, "heat_shape": {
            "path": "C:/dev/stage9_measurements/m3/fix/shape/h0.004/heat_shape.json", "sha256": SHAPE_SHA}})
        self.assertEqual((run["t_end"], run["conductivity"], run["segments"]), (10910.0, 37.5, d.SEGMENT_SECONDS))
        self.assertEqual(run["node_b"], base["node_b"])
        self.assertEqual(run["coupled_capacity"], base["coupled_capacity"])

    def test_g1_the_h4_keys_are_s4b_change(self):
        d = nb.driver()
        self.assertEqual(added(d.FIX_M3_RUNS["SC2_A2_H4"], d.A2_RUNS["SC2_A2"]), (d.FIX_H4_KEYS, []))
        smoke_keys, gone = added(d.FIX_M3_RUNS["SC2_A2_H4_SMOKE"], d.A2_RUNS["SC2_A2"])
        self.assertEqual(gone, [])
        self.assertEqual(smoke_keys, dict(d.FIX_H4_KEYS, t_end=60.0, switch=30.0, segments=30.0))
        base = d.S9B_NODEBB_RUNS["SC2_NODEBB"]
        self.assertEqual(added(d.S9B_G4_RUNS["SC2_NODEBB_H4_SMOKE"], base), (smoke_keys, []))

    def test_g1_every_old_entry_unchanged(self):
        old = {}
        for name in g6.MERGED:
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
                self.assertEqual(runs[name], d.S9B_G4_RUNS[name], (fn, name))


@unittest.skipUnless(H4_SHAPE.is_file(), f"the record {H4_SHAPE} is not on this machine")
class G2_Composed(unittest.TestCase):

    def differ(self, a, b):
        return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))

    def test_g2_the_run(self):
        got = b25.composed(("SC2_NODEBB_H4", "SC2_NODEBB", "SC2_A2_H4", "SC2_A2"))
        new, old = got["SC2_NODEBB_H4"], got["SC2_NODEBB"]
        c_new, c_old = new["connection"], old["connection"]
        self.assertEqual(self.differ(c_new, c_old), ["heat_shape", "mesh_size"])
        self.assertEqual(self.differ(got["SC2_A2_H4"]["connection"], got["SC2_A2"]["connection"]),
                         ["heat_shape", "mesh_size"])
        self.assertEqual((c_new["mesh_size"], c_old["mesh_size"]), (0.004, 0.005))
        self.assertEqual(c_new["heat_shape"]["sha256"], SHAPE_SHA)
        self.assertEqual(c_new["heat_shape"], got["SC2_A2_H4"]["connection"]["heat_shape"])
        self.assertEqual(c_new["mesh_size"], got["SC2_A2_H4"]["connection"]["mesh_size"])
        for key in ("block", "produces", "dt", "t_end"):
            self.assertEqual(new[key], old[key], key)
        self.assertEqual(new["t_end"], 10910.0)
        ok, why = g4engine.make_adapter("meshfem", "probe", c_new).check(c_new, None)
        self.assertTrue(ok, why)
        print(f"G2 SC2_NODEBB_H4: the connection differs from SC2_NODEBB's in {self.differ(c_new, c_old)} only "
              f"(mesh_size {c_new['mesh_size']!r} against {c_old['mesh_size']!r}; heat_shape sha256 "
              f"{c_new['heat_shape']['sha256'][:8]}, against {c_old['heat_shape']!r}); block, produced, dt, t_end EQUAL")

    def test_g2_the_smoke(self):
        got = b25.composed(("SC2_NODEBB_H4_SMOKE", "SC2_NODEBB"))
        new, old = got["SC2_NODEBB_H4_SMOKE"], got["SC2_NODEBB"]
        self.assertEqual(new["t_end"], 60.0)
        self.assertEqual(new["dt"], old["dt"])
        self.assertEqual(new["connection"]["mesh_size"], 0.004)
        self.assertEqual(new["connection"]["heat_shape"]["sha256"], SHAPE_SHA)

    def test_g2_a_wrong_hash_stops(self):
        d = nb.driver()
        bad = dict(d.S9B_G4_RUNS["SC2_NODEBB_H4"], heat_shape=dict(d.FIX_SHAPE_H4, sha256="0" * 64))
        d.S9B_G4_RUNS["SC2_NODEBB_H4_BADHASH"] = bad
        try:
            with tempfile.TemporaryDirectory() as folder:
                printed = io.StringIO()
                with contextlib.redirect_stdout(printed):
                    made = d.compose("SC2_NODEBB_H4_BADHASH", Path(folder) / "x", kinetics=str(ROOT / nb.KINETICS))
            self.assertIsNone(made)
            self.assertIn("STOPPED: the stated heat_shape", printed.getvalue())
        finally:
            del d.S9B_G4_RUNS["SC2_NODEBB_H4_BADHASH"]


class G3_TheSegments(unittest.TestCase):

    def test_g3_the_run(self):
        d = nb.driver()
        ends, off = d.segment_ends([0.0, 10910.0], 5.0, d.S9B_G4_RUNS["SC2_NODEBB_H4"]["segments"])
        old, old_off = d.segment_ends([0.0, 10910.0], 5.0, d.S9B_NODEBB_RUNS["SC2_NODEBB"]["segments"])
        self.assertEqual((off, old_off), ([], []))
        self.assertEqual(ends, old)
        self.assertEqual(len(ends), 19)
        self.assertEqual((ends[17], ends[18]), (10800.0, 10910.0))

    def test_g3_the_smoke(self):
        d = nb.driver()
        run = d.S9B_G4_RUNS["SC2_NODEBB_H4_SMOKE"]
        ends, off = d.segment_ends([0.0, run["t_end"]], 5.0, run["segments"])
        self.assertEqual(off, [])
        self.assertEqual(ends, [30.0, 60.0])
        self.assertEqual(round(run["t_end"] / 5.0), 12)


if __name__ == "__main__":
    unittest.main(verbosity=2)
