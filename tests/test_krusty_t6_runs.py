"""
Stage 9, M4 T-6 (GATE_M4_T1_T6_WORD; m4/M4_PLAN_v2.md Q-5's T-6 row): the KRUSTY driver's M4_T6_RUNS - R01 with the
external reactivity at the insertion read from D's period - composed, never run.

- T1: M4_T6_RUNS held WHOLE: R01_RHO's one key is rho_D_pcm of m4/must6/E_TABLE_ADDENDUM_2.json (its sha256 checked)
  times 1e-5; VARIANTS, RECORD_RUNS, A2_RUNS and the FIX tables keep their names and hold no T-6 name.
- T2: R01_RHO is R01's entry but the one key (no mesh_size, no heat_shape: R01's mesh and shipped shape).
- T3: composed, the run's constants line prints that reactivity_external, the 0.005 m mesh; its params carry it;
  the composed connection is R01's, key for key.
- T4: the three run tables the driver merges (compose, main_segmented, main) each take M4_T6_RUNS.

    .venv-engines/Scripts/python.exe -B tests/test_krusty_t6_runs.py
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
ADDENDUM_2 = Path("C:/dev/stage9_measurements/m4/must6/E_TABLE_ADDENDUM_2.json")
ADDENDUM_2_SHA256 = "302ac1e4729e7f80c48bd5f8b4ba10461c3af58161d7953330c33cd17916a663"


def rho_d():
    raw = ADDENDUM_2.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == ADDENDUM_2_SHA256
    return json.loads(raw.decode("utf-8"))["rho_D_pcm"] * 1e-5


def composed(run_id):
    out = Path(tempfile.mkdtemp(prefix=f"test_krusty_t6_runs_{run_id}_")) / "run"
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        made = driver.compose(run_id, out, KINETICS)
    return made, printed.getvalue()


class T1TheTableWhole(unittest.TestCase):

    @unittest.skipUnless(ADDENDUM_2.is_file(), f"the record {ADDENDUM_2} is not on this machine")
    def test_m4_t6_runs_whole(self):
        self.assertEqual(driver.M4_T6_RUNS, {"R01_RHO": {"reactivity_external": rho_d()}})
        self.assertEqual(repr(driver.M4_T6_RUNS["R01_RHO"]["reactivity_external"]), repr(rho_d()))

    def test_the_other_tables_keep_their_names_and_hold_no_t6_name(self):
        self.assertEqual(sorted(driver.VARIANTS), sorted([f"R{i:02d}" for i in range(1, 18)] + ["SMOKE"]))
        self.assertEqual(sorted(driver.RECORD_RUNS), sorted(["LIVE", "SC2", "SC2_FP", "SC2_FM", "SC2_SR", "SC2_SMOKE"]))
        self.assertEqual(sorted(driver.A2_RUNS), ["SC2_A2", "SC2_A2_SMOKE"])
        self.assertEqual(sorted(driver.FIX_M3_RUNS), ["SC2_A2_H4", "SC2_A2_H4_SMOKE"])
        self.assertEqual(sorted(driver.FIX_M4_RUNS), ["R01_H4"])
        for table in (driver.VARIANTS, driver.RECORD_RUNS, driver.A2_RUNS, driver.FIX_M3_RUNS, driver.FIX_M4_RUNS):
            self.assertNotIn("R01_RHO", table)


class T2TheEntryIsR01AndTheOneKey(unittest.TestCase):

    @unittest.skipUnless(ADDENDUM_2.is_file(), f"the record {ADDENDUM_2} is not on this machine")
    def test_r01_rho_is_r01_but_reactivity_external(self):
        entry = dict(driver.M4_T6_RUNS["R01_RHO"])
        self.assertEqual(entry.pop("reactivity_external"), rho_d())
        self.assertEqual(entry, driver.VARIANTS["R01"])
        self.assertEqual(driver.VARIANTS["R01"], {})


class T3Composed(unittest.TestCase):

    @unittest.skipUnless(ADDENDUM_2.is_file(), f"the record {ADDENDUM_2} is not on this machine")
    def test_the_constants_line_and_the_connection(self):
        made, printed = composed("R01_RHO")
        self.assertIsNotNone(made)
        rho = rho_d()
        lines = [x for x in printed.split("\n") if x.startswith("   the run's constants: ")]
        self.assertEqual(len(lines), 1)
        self.assertIn(f"reactivity_external {rho!r} ({rho * 1e5:.4f} pcm)", lines[0])
        self.assertTrue(lines[0].endswith("mesh_size 0.005"), lines[0][-40:])
        self.assertEqual(made[2]["params"]["reactivity_external"], rho)
        base, base_printed = composed("R01")
        self.assertIn("reactivity_external 0.0010205 (102.0500 pcm)", base_printed)
        connection = json.loads(Path(made[2]["connection"]).read_text(encoding="utf-8"))
        base_connection = json.loads(Path(base[2]["connection"]).read_text(encoding="utf-8"))
        self.assertEqual(sorted(connection), sorted(base_connection))
        for key in connection:
            self.assertEqual(connection[key], base_connection[key], key)


class T4TheMerges(unittest.TestCase):

    def test_three_merges_take_m4_t6_runs(self):
        source = (HERE / "run_krusty_free_run.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("**FIX_M3_RUNS, **FIX_M4_RUNS, **M4_T6_RUNS)"), 3)
        self.assertEqual(source.count("**FIX_M4_RUNS)"), 0)


if __name__ == "__main__":
    unittest.main()
