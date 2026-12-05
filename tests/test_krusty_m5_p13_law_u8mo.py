"""M5 P-13 (GATE_M5_P13_WORD R-61, GATE_M5_P13_MERGES_RULING R-65): LOSS LAW b WITH THE U8Mo EXPANSION, ONE RUN.

  a. THE ENTRIES: R60_LAW_U8MO and R60_LAW_U8MO_SMOKE are R60_U8MO's and R60_U8MO_SMOKE's entries with loss_law
     M5_P8_LAW added, and R60_LAW's and R60_LAW_SMOKE's with connection_file M5_P12_CONNECTION added; M5_P13_RUNS
     holds only those two names; M5_P8_LAW's A and B are P-8's, read from m5/p8/p8_ab_out.txt l.31 (CALIBRATION,
     R-16, made on loss law b's two text states, not re-made with the U8Mo table).
  b. THE OLD ENTRIES: every entry of the driver at 5c6b0d2 is in the new merged runs and equal to it; the new names
     are the two only.
  c. THE MERGES: each of the three run merges (compose, main_segmented, main), read from the driver's source and
     evaluated in the driver's namespace, holds both new names, each equal to its M5_P13_RUNS entry (R-65).
  d. COMPOSED: R60_LAW_U8MO's composed connection is R60_U8MO's but "loss", and its "loss" is R60_LAW's: the law with
     P-8's A and B on the shipped loss faces; its "expansion" is P-12's 20 rows with ZERO 293.15. The same for the
     smokes. Each run's own folder (a smoke's shape file lies in it) is written as <OUT> before the compare.

    .venv-engines/Scripts/python.exe -B tests/test_krusty_m5_p13_law_u8mo.py   (from the worktree)
"""
import ast
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

AB = Path("C:/dev/stage9_measurements/m5/p8/p8_ab_out.txt")
ROWS = Path("C:/dev/stage9_measurements/m5/p12/p12_rows_out.txt")
DRIVER_SOURCE = HERE / "run_krusty_free_run.py"
KINETICS = "examples/engines/krusty/kinetics_groups.json"
ZERO = 293.15
NEW = ("R60_LAW_U8MO", "R60_LAW_U8MO_SMOKE")
MERGED = ("VARIANTS", "RECORD_RUNS", "A2_RUNS", "FIX_M3_RUNS", "FIX_M4_RUNS", "M4_T6_RUNS", "M4_T5_RUNS", "M5_P3_RUNS",
          "M5_P6_RUNS", "M5_P8_RUNS", "M5_P9_RUNS", "M5_P12_RUNS", "M5_P13_RUNS")
MERGE_FUNCTIONS = ("compose", "main_segmented", "main")


def p8_ab():
    lines = AB.read_text(encoding="utf-8").splitlines()
    m = re.fullmatch(r"   A = (\S+) W/K\^4; B = (\S+) W/K; .*", lines[30])
    assert m, lines[30]
    return {"A": float(m.group(1)), "B": float(m.group(2))}


def p12_rows():
    rows = [ln.split()[1:3] for ln in ROWS.read_text(encoding="ascii").splitlines() if ln.startswith("ROW ")]
    assert len(rows) == 19, rows
    return [[293.15, float(rows[0][1] + "e-6")]] + [[float(k), float(v + "e-6")] for k, v in rows]


def driver():
    import run_krusty_free_run
    return run_krusty_free_run


def merged(module):
    out = {}
    for name in MERGED:
        out.update(getattr(module, name, {}))
    return out


def driver_at(rev):
    text = subprocess.run(["git", "-C", str(ROOT), "--no-optional-locks", "show", f"{rev}:tests/run_krusty_free_run.py"],
                          capture_output=True, check=True, stdin=subprocess.DEVNULL).stdout.decode("utf-8")
    module = types.ModuleType(f"run_krusty_free_run_{rev}")
    module.__file__ = str(HERE / "run_krusty_free_run.py")
    exec(compile(text, module.__name__, "exec"), module.__dict__)
    return module


def merges_in_source():
    """{function: the merge's dict(...) call node} for each of MERGE_FUNCTIONS: the one call to dict in the function
    whose ** arguments name M5_P12_RUNS."""
    tree = ast.parse(DRIVER_SOURCE.read_text(encoding="utf-8"))
    found = {}
    for fn in tree.body:
        if isinstance(fn, ast.FunctionDef) and fn.name in MERGE_FUNCTIONS:
            calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                     and n.func.id == "dict" and any(k.arg is None and isinstance(k.value, ast.Name)
                                                     and k.value.id == "M5_P12_RUNS" for k in n.keywords)]
            assert len(calls) == 1, (fn.name, len(calls))
            found[fn.name] = calls[0]
    return found


def own_folder_named(value, out):
    """The composed connection with the run's own folder (a smoke's shape file lies in it) written as <OUT>, so two
    runs' connections compare on what they state, not on where each was composed."""
    if isinstance(value, dict):
        return {k: own_folder_named(v, out) for k, v in value.items()}
    if isinstance(value, list):
        return [own_folder_named(v, out) for v in value]
    if isinstance(value, str) and value.startswith(out):
        return "<OUT>" + value[len(out):]
    return value


class A_TheEntries(unittest.TestCase):

    def test_a_the_new_entries_are_u8mos_with_the_law(self):
        d = driver()
        self.assertEqual(d.M5_P13_RUNS["R60_LAW_U8MO"], dict(d.M5_P12_RUNS["R60_U8MO"], loss_law=d.M5_P8_LAW))
        self.assertEqual(d.M5_P13_RUNS["R60_LAW_U8MO_SMOKE"],
                         dict(d.M5_P12_RUNS["R60_U8MO_SMOKE"], loss_law=d.M5_P8_LAW))

    def test_a_the_new_entries_are_laws_with_the_u8mo_connection(self):
        d = driver()
        self.assertEqual(d.M5_P12_CONNECTION, "examples/engines/krusty/meshfem_free_run_u8mo_table.json")
        self.assertEqual(d.M5_P13_RUNS["R60_LAW_U8MO"],
                         dict(d.M5_P8_RUNS["R60_LAW"], connection_file=d.M5_P12_CONNECTION))
        self.assertEqual(d.M5_P13_RUNS["R60_LAW_U8MO_SMOKE"],
                         dict(d.M5_P8_RUNS["R60_LAW_SMOKE"], connection_file=d.M5_P12_CONNECTION))

    def test_a_only_the_two_names(self):
        self.assertEqual(sorted(driver().M5_P13_RUNS), sorted(NEW))

    @unittest.skipUnless(AB.is_file(), f"the record {AB} is not on this machine")
    def test_a_the_law_is_p8s_a_and_b(self):
        d = driver()
        self.assertEqual(d.M5_P8_LAW, p8_ab())
        for name in NEW:
            self.assertEqual(d.M5_P13_RUNS[name]["loss_law"], p8_ab(), name)


class B_TheOldEntries(unittest.TestCase):

    def test_b_every_old_entry_unchanged(self):
        old, new = merged(driver_at("5c6b0d2")), merged(driver())
        self.assertEqual(sorted(set(new) - set(old)), sorted(NEW))
        self.assertEqual(set(old) - set(new), set())
        for k in old:
            self.assertEqual(new[k], old[k], k)


class C_TheMerges(unittest.TestCase):

    def test_c_each_merge_holds_both_names(self):
        d = driver()
        found = merges_in_source()
        self.assertEqual(sorted(found), sorted(MERGE_FUNCTIONS))
        for fn, node in found.items():
            runs = eval(compile(ast.Expression(node), str(DRIVER_SOURCE), "eval"), dict(d.__dict__))
            for name in NEW:
                self.assertIn(name, runs, fn)
                self.assertEqual(runs[name], d.M5_P13_RUNS[name], (fn, name))


@unittest.skipUnless(AB.is_file() and ROWS.is_file(), f"the records {AB} and {ROWS} are not both on this machine")
class D_Composed(unittest.TestCase):

    def composed(self, runs):
        d = driver()
        got = {}
        with tempfile.TemporaryDirectory() as folder:
            for run in runs:
                out = Path(folder) / run
                printed = io.StringIO()
                with contextlib.redirect_stdout(printed):
                    made = d.compose(run, out, kinetics=str(ROOT / KINETICS))
                self.assertIsNotNone(made, printed.getvalue()[-2000:])
                got[run] = own_folder_named(
                    json.loads((out / "inputs" / "meshfem_connection.json").read_text(encoding="utf-8")), str(out))
        return got

    def check(self, both, table, law):
        got = self.composed((both, table, law))
        self.assertEqual({k: v for k, v in got[both].items() if k != "loss"},
                         {k: v for k, v in got[table].items() if k != "loss"})
        self.assertEqual(got[both]["loss"], got[law]["loss"])
        self.assertEqual(got[both]["loss"]["law"], p8_ab())
        self.assertNotEqual(got[both]["loss"], got[table]["loss"])
        self.assertEqual(got[both]["expansion"], p12_rows())
        self.assertEqual(got[both]["expansion_zero"], ZERO)

    def test_d_the_run(self):
        self.check("R60_LAW_U8MO", "R60_U8MO", "R60_LAW")

    def test_d_the_smoke(self):
        self.check("R60_LAW_U8MO_SMOKE", "R60_U8MO_SMOKE", "R60_LAW_SMOKE")


if __name__ == "__main__":
    print(f"M5 P-13: LOSS LAW b WITH THE U8Mo EXPANSION (A and B {AB} l.31; the rows {ROWS})")
    os.chdir(ROOT)
    unittest.main(verbosity=2)
