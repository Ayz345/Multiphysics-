"""
Stage 9, M5 P-3 (GATE_M5_P2_P3_WORD, item 3): the KRUSTY driver's M5_P3_RUNS - R01 at the start power P0_exp, and
the same at the text's 15.5 cents on BETA_PAPER, each 1200 s long - composed, never run.

- T1: M5_P3_RUNS held WHOLE: R01_P0 is R01's entry with rated_power = E_TABLE.json's "P0_exp" (its sha256 checked)
  and t_end 1200.0; R155_P0 is R01_P0 with reactivity_external = 15.5 / 100 x BETA_PAPER, the literal 0.0010075 by
  repr; M4_T5_RUNS is unchanged; the other tables keep their names and hold no P-3 name.
- T2: each entry is R01's but its keys (no mesh_size, no heat_shape: R01's mesh and shipped shape).
- T3: composed, the run's constants line prints that rated_power, the reactivity (R01's own for R01_P0, 0.0010075 for
  R155_P0), t_end 1200.0, the 0.005 m mesh; the composed connection is R01's, key for key; R01 and R01_RHO_P0 still
  compose with t_end 3600.0 (the study's).
- T4: the three run tables the driver merges (compose, main_segmented, main) each take M5_P3_RUNS, nested after
  M4_T5_RUNS.

    .venv-engines/Scripts/python.exe -B tests/test_krusty_m5_p3_runs.py
"""
import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.chdir(ROOT)

import run_krusty_free_run as driver  # noqa: E402

KINETICS = ROOT / "examples/engines/krusty/kinetics_groups.json"
E_TABLE = Path("C:/dev/stage9_measurements/m2/krusty_warm_r2/etable_in/E_TABLE.json")
E_TABLE_SHA256 = "22db24854fa40bd0dce7c489091d41a26ac234c94783079c2ad7065af67823b6"
NAMES = ["R01_P0", "R155_P0"]


def p0_exp():
    raw = E_TABLE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == E_TABLE_SHA256
    return json.loads(raw.decode("utf-8"))["P0_exp"]


def composed(run_id):
    out = Path(tempfile.mkdtemp(prefix=f"test_krusty_m5_p3_runs_{run_id}_")) / "run"
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        made = driver.compose(run_id, out, KINETICS)
    lines = [x for x in printed.getvalue().split("\n") if x.startswith("   the run's constants: ")]
    assert len(lines) == 1, lines
    return made, lines[0]


class T1TheTableWhole(unittest.TestCase):

    @unittest.skipUnless(E_TABLE.is_file(), f"the record {E_TABLE} is not on this machine")
    def test_m5_p3_runs_whole(self):
        r01_p0 = dict(driver.VARIANTS["R01"], rated_power=p0_exp(), t_end=1200.0)
        self.assertEqual(driver.M5_P3_RUNS,
                         {"R01_P0": r01_p0, "R155_P0": dict(r01_p0, reactivity_external=0.0010075)})
        for name in NAMES:
            self.assertEqual(repr(driver.M5_P3_RUNS[name]["rated_power"]), repr(p0_exp()))
        self.assertEqual(repr(15.5 / 100 * driver.BETA_PAPER), "0.0010075")
        self.assertEqual(repr(driver.M5_P3_RUNS["R155_P0"]["reactivity_external"]),
                         repr(15.5 / 100 * driver.BETA_PAPER))

    @unittest.skipUnless(E_TABLE.is_file(), f"the record {E_TABLE} is not on this machine")
    def test_the_other_tables_keep_their_names_and_hold_no_p3_name(self):
        self.assertEqual(driver.M4_T5_RUNS, {"R01_RHO_P0": dict(driver.M4_T6_RUNS["R01_RHO"], rated_power=p0_exp())})
        self.assertEqual(sorted(driver.M4_T6_RUNS), ["R01_RHO"])
        self.assertEqual(sorted(driver.FIX_M4_RUNS), ["R01_H4"])
        for table in (driver.VARIANTS, driver.RECORD_RUNS, driver.A2_RUNS, driver.FIX_M3_RUNS, driver.FIX_M4_RUNS,
                      driver.M4_T6_RUNS, driver.M4_T5_RUNS):
            for name in NAMES:
                self.assertNotIn(name, table)


class T2TheEntriesAreR01AndTheirKeys(unittest.TestCase):

    @unittest.skipUnless(E_TABLE.is_file(), f"the record {E_TABLE} is not on this machine")
    def test_r01_p0_is_r01_but_rated_power_and_t_end(self):
        entry = dict(driver.M5_P3_RUNS["R01_P0"])
        self.assertEqual(entry.pop("rated_power"), p0_exp())
        self.assertEqual(entry.pop("t_end"), 1200.0)
        self.assertEqual(entry, driver.VARIANTS["R01"])

    def test_r155_p0_is_r01_p0_but_the_insertion(self):
        entry = dict(driver.M5_P3_RUNS["R155_P0"])
        self.assertEqual(entry.pop("reactivity_external"), 0.0010075)
        self.assertEqual(entry, driver.M5_P3_RUNS["R01_P0"])
        for name in NAMES:
            self.assertNotIn("mesh_size", driver.M5_P3_RUNS[name])
            self.assertNotIn("heat_shape", driver.M5_P3_RUNS[name])


class T3Composed(unittest.TestCase):

    @unittest.skipUnless(E_TABLE.is_file(), f"the record {E_TABLE} is not on this machine")
    def test_the_constants_lines_and_the_connection(self):
        base, base_line = composed("R01")
        self.assertIn("; t_end 3600.0 s;", base_line)
        r01_rho = base[2]["params"]["reactivity_external"]
        base_connection = json.loads(Path(base[2]["connection"]).read_text(encoding="utf-8"))
        for name, rho in (("R01_P0", r01_rho), ("R155_P0", 0.0010075)):
            made, line = composed(name)
            self.assertIsNotNone(made)
            self.assertIn(f"rated_power {p0_exp()!r} W; reactivity_external {rho!r} ({rho * 1e5:.4f} pcm)", line)
            self.assertIn("; t_end 1200.0 s;", line)
            self.assertTrue(line.endswith("mesh_size 0.005"), line[-40:])
            self.assertEqual(made[2]["params"]["rated_power"], p0_exp())
            self.assertEqual(made[2]["params"]["reactivity_external"], rho)
            connection = json.loads(Path(made[2]["connection"]).read_text(encoding="utf-8"))
            self.assertEqual(sorted(connection), sorted(base_connection))
            for key in connection:
                self.assertEqual(connection[key], base_connection[key], key)
        _, t5_line = composed("R01_RHO_P0")
        self.assertIn("; t_end 3600.0 s;", t5_line)


class T4TheMerges(unittest.TestCase):

    def test_three_merges_take_m5_p3_runs(self):
        source = (HERE / "run_krusty_free_run.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("**M4_T5_RUNS), **M5_P3_RUNS)"), 3)
        self.assertEqual(source.count("**M5_P3_RUNS)"), 3)


if __name__ == "__main__":
    unittest.main()
