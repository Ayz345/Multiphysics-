"""
Stage 9, M5 P-6 (GATE_M5_P6_STATEMENT_WORD, ASKS Coder item 1; FLAG-1 of R5_M5_P4_CODE): the reader's main() on a
small run folder with a stated reactivity path - J5's dispatch read end to end, not only its helpers.

The folder is the P-4 SMOKE's (stage9_measurements/m5/p4/smoke_R60_PATH, a rehearsal under R60_PATH_SMOKE, 25 samples,
the path [[0, 0.0010075], [30, 0.0010075], [90, 0.0039], [120, 0.0039]]): READ, never written. Its driver.json is held
by sha256 before and after. A changed case copies ONLY driver.json into a new temporary folder (tempfile.mkdtemp; the
call folders and saved/ are named there by absolute path, so they are read from the smoke's folder); the folder is
left in place, not removed.

- M1 (PASS): main() on the smoke's folder: exit 0, "PASS R60_PATH_SMOKE"; J5's path line ok at 25 samples, naming the
  path; the scalar line not printed.
- M2 (FAIL when a sample is moved off the path): the copy's published reactivity at sample 12 (t 60 s, inside the
  ramp) moved by +0.01 pcm: exit 1, "FAIL R60_PATH_SMOKE"; the one FAIL line is J5's path line and it names sample 12
  alone; every other line as in M1.
- M3 (the scalar dispatch when no path): the copy without reactivity_external_path: J5 reads the scalar label and not
  the path's; its FAIL list starts at sample 7 (t 35 s, the first sample after the path leaves 0.0010075 at 30 s),
  so samples 0-6, where the path equals the scalar, are within eps under the scalar rule.

    .venv-engines/Scripts/python.exe -B tests/test_krusty_m5_p6_j5_main.py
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
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.chdir(ROOT)

import read_krusty_free_run as reader  # noqa: E402

SMOKE = Path("C:/dev/stage9_measurements/m5/p4/smoke_R60_PATH")
SMOKE_DRIVER_SHA256 = "6b08b5bc51828d6398cce4193d66f3f1997ce3e9690d051b427ff0a6b07ca20b"
PATH = [[0.0, 0.0010075], [30.0, 0.0010075], [90.0, 0.0039], [120.0, 0.0039]]
RHO = "model.reactivity@Fuel"
PATH_LABEL = ("(J5) every sample's published reactivity is the stated path at its t + the block's terms, within eps "
              "(10 sum|t| + 4|ext|) x 1e5: ")
SCALAR_LABEL = ("(J5) every sample's published reactivity is ext + the block's terms, within eps (10 sum|t| + "
                "4|ext|) x 1e5: ")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(folder):
    """The reader's main() on one folder, its module tallies emptied first: (exit, printed lines)."""
    reader.failures.clear()
    reader.verdicts.clear()
    printed = io.StringIO()
    with mock.patch.object(sys, "argv", ["read_krusty_free_run.py", str(folder)]), \
            contextlib.redirect_stdout(printed):
        code = reader.main()
    return code, printed.getvalue().split("\n")


def copy_with(change):
    """A new temporary folder holding the smoke's driver.json alone, changed by change(driven)."""
    driven = json.loads((SMOKE / "driver.json").read_text(encoding="utf-8"))
    change(driven)
    folder = Path(tempfile.mkdtemp(prefix="test_krusty_m5_p6_j5_main_"))
    (folder / "driver.json").write_text(json.dumps(driven), encoding="utf-8")
    return folder


def judged(lines):
    return [x for x in lines if x.startswith("  ok    (") or x.startswith("  FAIL  (")]


@unittest.skipUnless(SMOKE.is_dir(), f"the record {SMOKE} is not on this machine")
class J5DispatchInMain(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.before = sha256(SMOKE / "driver.json")
        driven = json.loads((SMOKE / "driver.json").read_text(encoding="utf-8"))
        cls.t, cls.rho = driven["t"], driven["series"][RHO]
        cls.base_code, cls.base = read(SMOKE)

    @classmethod
    def tearDownClass(cls):
        assert sha256(SMOKE / "driver.json") == SMOKE_DRIVER_SHA256, "the smoke's driver.json changed"

    def test_m0_the_folder_is_the_smokes(self):
        self.assertEqual(self.before, SMOKE_DRIVER_SHA256)
        driven = json.loads((SMOKE / "driver.json").read_text(encoding="utf-8"))
        self.assertEqual(driven["run"], "R60_PATH_SMOKE")
        self.assertEqual(driven["reactivity_external_path"], PATH)
        self.assertEqual(driven["reactivity_external"], 0.0010075)
        self.assertEqual(len(self.t), 25)
        self.assertEqual((self.t[6], self.t[7], self.t[12]), (30.0, 35.0, 60.0))

    def test_m1_main_passes_on_the_path(self):
        self.assertEqual(self.base_code, 0)
        self.assertEqual([x for x in self.base if x][-1], "PASS R60_PATH_SMOKE")
        line = [x for x in self.base if PATH_LABEL in x]
        self.assertEqual(line, [f"  ok    {PATH_LABEL}25 samples; the path {PATH!r}"])
        self.assertFalse([x for x in self.base if SCALAR_LABEL in x])
        self.assertIn("  J5: PASS (2 ok, 0 FAIL)", self.base)
        self.assertFalse([x for x in judged(self.base) if x.startswith("  FAIL")])

    def test_m2_a_sample_moved_off_the_path_fails(self):
        moved = self.rho[12] + 0.01

        def move(driven):
            driven["series"][RHO][12] = moved
        code, lines = read(copy_with(move))
        self.assertEqual(code, 1)
        self.assertEqual([x for x in lines if x][-1], "FAIL R60_PATH_SMOKE")
        fails = [x for x in judged(lines) if x.startswith("  FAIL")]
        self.assertEqual(len(fails), 1, fails)
        self.assertTrue(fails[0].startswith(f"  FAIL  {PATH_LABEL}[(12, {moved!r}, "), fails[0][:240])
        self.assertEqual(fails[0].count("(12, "), 1)
        self.assertEqual(fails[0].count("), ("), 0, fails[0][:240])
        self.assertIn("  J5: FAIL (1 ok, 1 FAIL)", lines)
        self.assertFalse([x for x in lines if SCALAR_LABEL in x])
        others = [x for x in judged(lines) if PATH_LABEL not in x]
        self.assertEqual(others, [x for x in judged(self.base) if PATH_LABEL not in x])

    def test_m3_no_path_reads_the_scalar(self):
        def drop(driven):
            del driven["reactivity_external_path"]
        code, lines = read(copy_with(drop))
        self.assertEqual(code, 1)
        self.assertFalse([x for x in lines if PATH_LABEL in x])
        scalar = [x for x in lines if SCALAR_LABEL in x]
        self.assertEqual(len(scalar), 1)
        self.assertTrue(scalar[0].startswith(f"  FAIL  {SCALAR_LABEL}[(7, {self.rho[7]!r}, "), scalar[0][:240])
        fails = [x for x in judged(lines) if x.startswith("  FAIL")]
        self.assertEqual(fails, scalar)
        self.assertIn("  J5: FAIL (1 ok, 1 FAIL)", lines)


if __name__ == "__main__":
    unittest.main()
