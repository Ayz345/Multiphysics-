"""
Stage 9, M4 T-5 (GATE_M4_T5_WORD): the KRUSTY driver's M4_T5_RUNS - R01_RHO with the start power at P0_exp -
composed, never run.

- T1: M4_T5_RUNS held WHOLE: R01_RHO_P0 is M4_T6_RUNS' R01_RHO and rated_power = E_TABLE.json's "P0_exp" (its sha256
  checked); the other tables keep their names and hold no T-5 name.
- T2: R01_RHO_P0 is R01_RHO's entry but the one key (no mesh_size, no heat_shape: R01's mesh and shipped shape).
- T3: composed, the run's constants line prints that rated_power and R01_RHO's reactivity_external, the 0.005 m mesh;
  the composed connection is R01's, key for key.
- T4: the three run tables the driver merges (compose, main_segmented, main) each take M4_T5_RUNS.

    .venv-engines/Scripts/python.exe -B tests/test_krusty_t5_runs.py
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


def p0_exp():
    raw = E_TABLE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == E_TABLE_SHA256
    return json.loads(raw.decode("utf-8"))["P0_exp"]


def composed(run_id):
    out = Path(tempfile.mkdtemp(prefix=f"test_krusty_t5_runs_{run_id}_")) / "run"
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        made = driver.compose(run_id, out, KINETICS)
    return made, printed.getvalue()


class T1TheTableWhole(unittest.TestCase):

    @unittest.skipUnless(E_TABLE.is_file(), f"the record {E_TABLE} is not on this machine")
    def test_m4_t5_runs_whole(self):
        self.assertEqual(driver.M4_T5_RUNS, {"R01_RHO_P0": dict(driver.M4_T6_RUNS["R01_RHO"], rated_power=p0_exp())})
        self.assertEqual(repr(driver.M4_T5_RUNS["R01_RHO_P0"]["rated_power"]), repr(p0_exp()))

    def test_the_other_tables_keep_their_names_and_hold_no_t5_name(self):
        self.assertEqual(sorted(driver.M4_T6_RUNS), ["R01_RHO"])
        self.assertEqual(sorted(driver.FIX_M4_RUNS), ["R01_H4"])
        for table in (driver.VARIANTS, driver.RECORD_RUNS, driver.A2_RUNS, driver.FIX_M3_RUNS, driver.FIX_M4_RUNS,
                      driver.M4_T6_RUNS):
            self.assertNotIn("R01_RHO_P0", table)


class T2TheEntryIsR01RhoAndTheOneKey(unittest.TestCase):

    @unittest.skipUnless(E_TABLE.is_file(), f"the record {E_TABLE} is not on this machine")
    def test_r01_rho_p0_is_r01_rho_but_rated_power(self):
        entry = dict(driver.M4_T5_RUNS["R01_RHO_P0"])
        self.assertEqual(entry.pop("rated_power"), p0_exp())
        self.assertEqual(entry, driver.M4_T6_RUNS["R01_RHO"])
        self.assertNotIn("mesh_size", entry)
        self.assertNotIn("heat_shape", entry)


class T3Composed(unittest.TestCase):

    @unittest.skipUnless(E_TABLE.is_file(), f"the record {E_TABLE} is not on this machine")
    def test_the_constants_line_and_the_connection(self):
        made, printed = composed("R01_RHO_P0")
        self.assertIsNotNone(made)
        lines = [x for x in printed.split("\n") if x.startswith("   the run's constants: ")]
        self.assertEqual(len(lines), 1)
        rho = driver.M4_T6_RUNS["R01_RHO"]["reactivity_external"]
        self.assertIn(f"rated_power {p0_exp()!r} W; reactivity_external {rho!r} ({rho * 1e5:.4f} pcm)", lines[0])
        self.assertTrue(lines[0].endswith("mesh_size 0.005"), lines[0][-40:])
        self.assertEqual(made[2]["params"]["rated_power"], p0_exp())
        base, _ = composed("R01")
        connection = json.loads(Path(made[2]["connection"]).read_text(encoding="utf-8"))
        base_connection = json.loads(Path(base[2]["connection"]).read_text(encoding="utf-8"))
        self.assertEqual(sorted(connection), sorted(base_connection))
        for key in connection:
            self.assertEqual(connection[key], base_connection[key], key)


class T4TheMerges(unittest.TestCase):

    def test_three_merges_take_m4_t5_runs(self):
        source = (HERE / "run_krusty_free_run.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("**M4_T5_RUNS)"), 3)
        self.assertEqual(source.count("**FIX_M3_RUNS, **FIX_M4_RUNS, **M4_T6_RUNS)"), 3)


if __name__ == "__main__":
    unittest.main()
