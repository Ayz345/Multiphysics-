"""Stage 9b (GATE_S9B_FIG20_RECORD_REFL_WORD R-93, its ERRATUM E-3): SC2_REFL, A BOUNDING REFLECTOR TERM, ONE RUN.

  a. THE ENTRIES: SC2_REFL and SC2_REFL_SMOKE are SC2's and SC2_SMOKE's entries with ONE key added,
     reactivity_external_path; S9B_REFL_RUNS holds only those two names. Each path is RE-MADE here from its lines:
     zero to the entry's switch, then linear to its t_end at RATE x COEF in rho on BETA, RATE 11.6883 K per hour read
     from s9b/fig20/fig20_result_out.txt l.27 (the radial BeO's S-2 rate bound), COEF 4/30 cents per K (the text's
     upper; R-93), BETA 0.00688 read from s9b/source/work_ref2/ref2.txt l.836; the products in refl_literals.py's
     order, so the entry's literals are compared EXACTLY. The path's values at t 7200, 7880 and 10910 s.
  b. THE OLD ENTRIES: every entry of the driver at d8ec200 is in the new merged runs and equal to it; the new names
     are the two only.
  c. THE MERGES: each of the three run merges (compose, main_segmented, main), read from the driver's source and
     evaluated in the driver's namespace, holds both new names, each equal to its S9B_REFL_RUNS entry.
  d. COMPOSED: SC2_REFL's composed connection and block are SC2's (the block's "said" aside, which names the run), and
     its domain carries the path; SC2's carries none. The same for the smokes.

    .venv-engines/Scripts/python.exe -B tests/test_krusty_s9b_refl.py   (from the worktree)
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

RATE_OUT = Path("C:/dev/stage9_measurements/s9b/fig20/fig20_result_out.txt")
REF2 = Path("C:/dev/stage9_measurements/s9b/source/work_ref2/ref2.txt")
DRIVER_SOURCE = HERE / "run_krusty_free_run.py"
KINETICS = "examples/engines/krusty/kinetics_groups.json"
BASE_REV = "d8ec200"
COEF = 4.0 / 30.0
NEW = ("SC2_REFL", "SC2_REFL_SMOKE")
MERGED = ("VARIANTS", "RECORD_RUNS", "A2_RUNS", "FIX_M3_RUNS", "FIX_M4_RUNS", "M4_T6_RUNS", "M4_T5_RUNS", "M5_P3_RUNS",
          "M5_P6_RUNS", "M5_P8_RUNS", "M5_P9_RUNS", "M5_P12_RUNS", "M5_P13_RUNS", "S9B_REFL_RUNS")
MERGE_FUNCTIONS = ("compose", "main_segmented", "main")


def rate():
    line = RATE_OUT.read_bytes().decode("utf-8").replace("\r", "").splitlines()[26]
    m = re.fullmatch(r"     RATE BOUND, REPORTED: \|mean rate\| <= (\S+) K per hour", line)
    assert m, line
    return float(m.group(1))


def beta():
    line = REF2.read_bytes().split(b"\n")[835].decode("ascii")  # not UTF-8 elsewhere; this line is ASCII
    m = re.fullmatch(r"of (0\.\d+), as calculated by MCNP\.\s*", line)
    assert m, line
    return float(m.group(1))


def path_from_lines(switch, t_end):
    """refl_literals.py's order: K = RATE x hours; cents = K x COEF; rho = cents x BETA / 100."""
    hours = (t_end - switch) / 3600.0
    kelvin = rate() * hours
    cents = kelvin * COEF
    return [[0.0, 0.0], [switch, 0.0], [t_end, cents * beta() / 100.0]]


def at(path, t):
    """The path's piecewise-linear value at t, held at its first and last rho outside the span."""
    if t <= path[0][0]:
        return path[0][1]
    for (t0, r0), (t1, r1) in zip(path, path[1:]):
        if t <= t1:
            return r0 + (r1 - r0) * (t - t0) / (t1 - t0)
    return path[-1][1]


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
    whose ** arguments name M5_P13_RUNS."""
    tree = ast.parse(DRIVER_SOURCE.read_text(encoding="utf-8"))
    found = {}
    for fn in tree.body:
        if isinstance(fn, ast.FunctionDef) and fn.name in MERGE_FUNCTIONS:
            calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                     and n.func.id == "dict" and any(k.arg is None and isinstance(k.value, ast.Name)
                                                     and k.value.id == "M5_P13_RUNS" for k in n.keywords)]
            assert len(calls) == 1, (fn.name, len(calls))
            found[fn.name] = calls[0]
    return found


def own_folder_named(value, out):
    if isinstance(value, dict):
        return {k: own_folder_named(v, out) for k, v in value.items()}
    if isinstance(value, list):
        return [own_folder_named(v, out) for v in value]
    if isinstance(value, str) and value.startswith(out):
        return "<OUT>" + value[len(out):]
    return value


class A_TheEntries(unittest.TestCase):

    @unittest.skipUnless(RATE_OUT.is_file() and REF2.is_file(), f"the records {RATE_OUT} and {REF2} are not both on this machine")
    def test_a_the_lines(self):
        self.assertEqual(rate(), 11.6883)
        self.assertEqual(beta(), 0.00688)

    @unittest.skipUnless(RATE_OUT.is_file() and REF2.is_file(), f"the records {RATE_OUT} and {REF2} are not both on this machine")
    def test_a_the_run_is_sc2_with_the_path(self):
        d = driver()
        self.assertEqual(d.S9B_REFL_RUNS["SC2_REFL"],
                         dict(d.SC2, reactivity_external_path=path_from_lines(d.SC2_SWITCH, d.SC2["t_end"])))

    @unittest.skipUnless(RATE_OUT.is_file() and REF2.is_file(), f"the records {RATE_OUT} and {REF2} are not both on this machine")
    def test_a_the_smoke_is_sc2_smoke_with_the_path(self):
        d = driver()
        smoke = d.RECORD_RUNS["SC2_SMOKE"]
        self.assertEqual(d.S9B_REFL_RUNS["SC2_REFL_SMOKE"],
                         dict(smoke, reactivity_external_path=path_from_lines(smoke["switch"], smoke["t_end"])))

    def test_a_only_the_two_names_and_one_key_each(self):
        d = driver()
        self.assertEqual(sorted(d.S9B_REFL_RUNS), sorted(NEW))
        for new, old in (("SC2_REFL", d.SC2), ("SC2_REFL_SMOKE", d.RECORD_RUNS["SC2_SMOKE"])):
            self.assertEqual(set(d.S9B_REFL_RUNS[new]) - set(old), {"reactivity_external_path"}, new)
            self.assertEqual({k: v for k, v in d.S9B_REFL_RUNS[new].items() if k != "reactivity_external_path"}, old)

    @unittest.skipUnless(RATE_OUT.is_file() and REF2.is_file(), f"the records {RATE_OUT} and {REF2} are not both on this machine")
    def test_a_the_paths_values(self):
        p = driver().S9B_REFL_RUNS["SC2_REFL"]["reactivity_external_path"]
        slope = rate() / 3600.0 * COEF * beta() / 100.0
        self.assertEqual(at(p, 0.0), 0.0)
        self.assertEqual(at(p, 7200.0), 0.0)
        self.assertAlmostEqual(at(p, 7880.0) / (slope * 680.0), 1.0, places=12)
        self.assertAlmostEqual(at(p, 10910.0) / (slope * 3710.0), 1.0, places=12)
        self.assertAlmostEqual(at(p, 10910.0), 1.10497e-4, delta=0.5e-9)       # ERRATUM E-3's six digits
        for t in (0.0, 3600.0, 7199.0, 7200.0):
            self.assertEqual(at(p, t), 0.0, t)                                  # nothing before the switch
        self.assertGreater(at(p, 7201.0), 0.0)


class B_TheOldEntries(unittest.TestCase):

    def test_b_every_old_entry_unchanged(self):
        old, new = merged(driver_at(BASE_REV)), merged(driver())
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
                self.assertEqual(runs[name], d.S9B_REFL_RUNS[name], (fn, name))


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
                study = made[0]
                block = json.loads((out / "inputs" / "reactivity_feedback.json").read_text(encoding="utf-8"))
                block.pop("said")
                got[run] = {"connection": own_folder_named(json.loads(
                                (out / "inputs" / "meshfem_connection.json").read_text(encoding="utf-8")), str(out)),
                            "block": block,
                            "path": study.domains[0].params.get("reactivity_external_path")}
        return got

    def check(self, new, old):
        got = self.composed((new, old))
        self.assertEqual(got[new]["connection"], got[old]["connection"])
        self.assertEqual(got[new]["block"], got[old]["block"])
        self.assertIsNone(got[old]["path"])
        self.assertEqual(got[new]["path"], driver().S9B_REFL_RUNS[new]["reactivity_external_path"])

    def test_d_the_run(self):
        self.check("SC2_REFL", "SC2")

    def test_d_the_smoke(self):
        self.check("SC2_REFL_SMOKE", "SC2_SMOKE")


if __name__ == "__main__":
    print(f"Stage 9b SC2_REFL: A BOUNDING REFLECTOR TERM (rate {RATE_OUT} l.27; beta {REF2} l.836)")
    os.chdir(ROOT)
    unittest.main(verbosity=2)
