"""
M5 P-9 (GATE_M5_P9_CODE_WORD; m5/p9/M5_P9_CODE_PLAN.md, R-22 to R-26): the fuel's expansion as a TABLE of mean
coefficients from ZERO - CalculiX's *EXPANSION read as total coefficients from ZERO (ccx manual, eq. 168:
eps = alpha(T) (T - ZERO) - alpha(T0) (T0 - ZERO), T0 the initial temperature).

  a. THE DECK: a table writes "*EXPANSION, ZERO=<zero>" and its rows "<alpha>, <K>" in order at 12 digits; a single
     number's deck is byte-equal to dbdf07c's mechanical_deck (that function loaded from git show dbdf07c).
  b. CALCULIX ITSELF: a small sphere at a uniform temperature, freely expanding: the strain CalculiX solves (the least-
     squares ratio of each node's displacement to its offset from hold node A) against eq. 168 with alpha linear
     between the table's rows, at 473.15 K (a row) and 623.15 K (between two rows); way A (ZERO 293.15 K, the initial
     293.25 K) against way B (ZERO = the initial) at 623.15 K. Each difference printed; the tolerance 1e-6 of the
     strain (the solver tier's closed-form bound, tests/check_free_expansion.py CLOSED_TOL).
  c. THE REFUSALS: a node or the initial temperature outside the table (below 293.15 K, above 1073.15 K) refused by
     name before CalculiX runs; _mechanics_for / expansion_table: a table passes as pairs, one for all or by body;
     not pairs, not rising, one row, a K at 0: refused; expansion_zero beside one number: refused.
  d. THE CONNECTION AND THE DRIVER: meshfem_free_run_alpha_table.json is the old connection with "expansion" the
     table and "expansion_zero" 293.15 and nothing else changed; R60_ALPHA is R60_PATH's entry with that connection,
     R60_ALPHA_SMOKE R60_PATH_SMOKE's; composed, R60_PATH's keeps 1.207e-05 and no zero, and R60_ALPHA's is it with
     the table and the zero (parsed values compared, not bytes).

    python tests/test_krusty_m5_p9_expansion.py
"""
import json
import os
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

import g4native  # noqa: E402
import g4volmesh  # noqa: E402

CCX = ROOT / "tools" / "solvers" / "calculix" / "ccx_static.exe"
TABLE = ((293.15, 1.17e-05), (373.15, 1.17e-05), (473.15, 1.24e-05), (573.15, 1.37e-05), (673.15, 1.52e-05),
         (773.15, 1.56e-05), (873.15, 1.58e-05), (973.15, 1.67e-05), (1073.15, 1.72e-05))
ZERO, INITIAL = 293.15, 293.25
E, NU = 85000000000.0, 0.35
BALL = {"name": "Ball", "shape": "sphere", "unit": "m", "params": {"rmin": 0.0, "rmax": 0.05}}
TOL = 1e-6
OLD = ROOT / "examples" / "engines" / "krusty" / "meshfem_free_run.json"
NEW = ROOT / "examples" / "engines" / "krusty" / "meshfem_free_run_alpha_table.json"


def alpha_at(t):
    for (k0, a0), (k1, a1) in zip(TABLE, TABLE[1:]):
        if k0 <= t <= k1:
            return a0 + (a1 - a0) * (t - k0) / (k1 - k0)
    raise ValueError(t)


def eq168(t, zero, initial):
    return alpha_at(t) * (t - zero) - alpha_at(initial) * (initial - zero)


def old_volmesh():
    """dbdf07c's g4volmesh, from git show, as its own module (the number case's deck against it)."""
    text = subprocess.run(["git", "-C", str(ROOT), "--no-optional-locks", "show", "dbdf07c:g4volmesh.py"],
                          capture_output=True, check=True).stdout.decode("utf-8")
    module = types.ModuleType("g4volmesh_dbdf07c")
    module.__file__ = str(ROOT / "g4volmesh.py")
    exec(compile(text, "g4volmesh_dbdf07c", "exec"), module.__dict__)
    return module


class Body:
    body = None

    @classmethod
    def get(cls):
        if cls.body is None:
            cls.body = g4volmesh.Body.from_volume(BALL)
            cls.body.mesh(size=0.012)
        return cls.body


def solve(deck):
    """CalculiX on one deck in a temporary folder: (the strain it solved, the solver's printed text)."""
    body = Body.get()
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "job.inp").write_text(deck, encoding="utf-8")
        said = g4native.run_command([str(CCX), "-i", "job"], folder, 300)
        assert "*ERROR" not in said.upper(), said[-2000:]
        disp = g4native.read_frd((Path(folder) / "job.frd").read_text()).get("DISP")
    a, _b, _c = body.rigid_holds()
    xa = body.nodes[a]
    num = den = 0.0
    for n, (x, y, z) in body.nodes.items():
        d = (x - xa[0], y - xa[1], z - xa[2])
        u = disp[n][:3]
        num += sum(ui * di for ui, di in zip(u, d))
        den += sum(di * di for di in d)
    return float(num / den), said


class A_TheDeck(unittest.TestCase):

    def test_a_table_writes_zero_and_its_rows_in_order(self):
        body = Body.get()
        field = {n: 473.15 for n in body.nodes}
        deck = body.mechanical_deck(field, TABLE, E, NU, INITIAL, zero=ZERO)
        block = deck.split("*EXPANSION, ZERO=293.15\n", 1)[1].split("*SOLID SECTION", 1)[0].strip().splitlines()
        self.assertEqual(block, [f"{a:.12g}, {k:.12g}" for k, a in TABLE])
        self.assertIn("*INITIAL CONDITIONS, TYPE=TEMPERATURE\nNALL, 293.25\n", deck)

    def test_a_single_number_deck_is_byte_equal_to_dbdf07c(self):
        body = Body.get()
        old = old_volmesh()
        for alpha in (1.207e-05, 1.23456789012e-05):    # the second has 12 significant digits, so a format shows
            for t in (293.25, 473.15, 899.389):
                field = {n: t for n in body.nodes}
                new = body.mechanical_deck(field, alpha, E, NU, INITIAL)
                then = old.Body.mechanical_deck(body, field, alpha, E, NU, INITIAL)
                self.assertEqual(new.encode("utf-8"), then.encode("utf-8"))


@unittest.skipUnless(CCX.is_file(), f"CalculiX's static solver is not at {CCX} on this machine")
class B_CalculixItself(unittest.TestCase):

    def test_the_strain_is_eq_168_at_a_row_and_between_rows(self):
        body = Body.get()
        for t in (473.15, 623.15):
            deck = body.mechanical_deck({n: t for n in body.nodes}, TABLE, E, NU, INITIAL, zero=ZERO)
            measured, said = solve(deck)
            expected = eq168(t, ZERO, INITIAL)
            print(f"\n  b. T {t} K, way A (ZERO {ZERO}, initial {INITIAL}): CalculiX {measured!r}, eq. 168 {expected!r},"
                  f" difference {measured - expected!r} ({(measured - expected) / expected:+.3e} relative; tolerance "
                  f"{TOL}); warnings in its text: {said.upper().count('WARNING')}")
            self.assertLessEqual(abs(measured - expected), TOL * abs(expected))

    def test_way_a_against_way_b_at_623_15_k(self):
        body = Body.get()
        t = 623.15
        field = {n: t for n in body.nodes}
        a_meas, _ = solve(body.mechanical_deck(field, TABLE, E, NU, INITIAL, zero=ZERO))
        b_meas, _ = solve(body.mechanical_deck(field, TABLE, E, NU, INITIAL))
        a_exp, b_exp = eq168(t, ZERO, INITIAL), eq168(t, INITIAL, INITIAL)
        print(f"\n  b. A against B at {t} K: A CalculiX {a_meas!r} (eq. 168 {a_exp!r}); B CalculiX {b_meas!r} (eq. 168 "
              f"{b_exp!r}); A - B CalculiX {a_meas - b_meas!r}, eq. 168 {a_exp - b_exp!r}")
        self.assertLessEqual(abs(a_meas - a_exp), TOL * abs(a_exp))
        self.assertLessEqual(abs(b_meas - b_exp), TOL * abs(b_exp))
        self.assertNotEqual(a_exp, b_exp)


class C_Refusals(unittest.TestCase):

    def test_outside_the_table_is_refused_before_calculix(self):
        body = Body.get()
        for t in (290.0, 1100.0):
            with self.assertRaises(g4volmesh.MeshError) as caught:
                body.mechanical_deck({n: t for n in body.nodes}, TABLE, E, NU, INITIAL, zero=ZERO)
            self.assertIn("refused outside it", str(caught.exception))
        one = dict({n: 473.15 for n in body.nodes})
        one[min(one)] = 1073.16
        with self.assertRaises(g4volmesh.MeshError) as caught:
            body.mechanical_deck(one, TABLE, E, NU, INITIAL, zero=ZERO)
        self.assertIn("1 node(s) outside", str(caught.exception))
        with self.assertRaises(g4volmesh.MeshError):
            body.mechanical_deck({n: 473.15 for n in body.nodes}, TABLE, E, NU, 290.0, zero=ZERO)

    def test_the_bounds_themselves_pass(self):
        body = Body.get()
        for t in (293.15, 1073.15):
            body.mechanical_deck({n: t for n in body.nodes}, TABLE, E, NU, INITIAL, zero=ZERO)

    def test_a_zero_beside_one_number_is_refused(self):
        body = Body.get()
        with self.assertRaises(g4volmesh.MeshError):
            body.mechanical_deck({n: 473.15 for n in body.nodes}, 1.2e-05, E, NU, INITIAL, zero=ZERO)
        with self.assertRaises(ValueError):
            g4native.expansion_zero_for({"expansion_zero": ZERO}, "Fuel", 1.2e-05)

    def test_mechanics_for_takes_a_table_as_pairs(self):
        options = {"expansion": [list(r) for r in TABLE], "youngs_modulus": E, "poisson_ratio": NU,
                   "expansion_reference": INITIAL, "expansion_zero": ZERO}
        constants = g4native._mechanics_for(options, "Fuel")
        self.assertEqual(constants, (TABLE, E, NU, INITIAL))
        self.assertEqual(g4native.expansion_zero_for(options, "Fuel", constants[0]), ZERO)
        by_body = dict(options, expansion={"Fuel": [list(r) for r in TABLE]}, expansion_zero={"Fuel": ZERO})
        self.assertEqual(g4native._mechanics_for(by_body, "Fuel")[0], TABLE)
        self.assertEqual(g4native.expansion_zero_for(by_body, "Fuel", TABLE), ZERO)
        self.assertIsNone(g4native.expansion_zero_for(dict(options, expansion_zero=None), "Fuel", TABLE))

    def test_a_bad_table_is_refused(self):
        for bad in ([[293.15, 1e-5]], [[373.15, 1e-5], [293.15, 1e-5]], [[0.0, 1e-5], [10.0, 1e-5]],
                    [1e-5, 2e-5], [[293.15, "x"], [373.15, 1e-5]], [[293.15, float("nan")], [373.15, 1e-5]]):
            with self.assertRaises(ValueError):
                g4native.expansion_table(bad)


class D_TheConnectionAndTheDriver(unittest.TestCase):

    def test_the_new_connection_is_the_old_with_the_table_and_zero(self):
        old, new = (json.loads(p.read_text(encoding="utf-8")) for p in (OLD, NEW))
        self.assertEqual(new["expansion"], [list(r) for r in TABLE])
        self.assertEqual(new["expansion_zero"], ZERO)
        self.assertEqual({k: v for k, v in new.items() if k not in ("expansion", "expansion_zero")},
                         {k: v for k, v in old.items() if k != "expansion"})
        self.assertEqual(old["expansion"], 1.207e-05)
        self.assertEqual(list(new), [k for k in old] [:list(old).index("expansion") + 1] + ["expansion_zero"]
                         + [k for k in old][list(old).index("expansion") + 1:])

    def test_the_driver_entries(self):
        import run_krusty_free_run as driver
        self.assertEqual(driver.M5_P9_RUNS["R60_ALPHA"],
                         dict(driver.M5_P6_RUNS["R60_PATH"], connection_file=driver.M5_P9_CONNECTION))
        self.assertEqual(driver.M5_P9_RUNS["R60_ALPHA_SMOKE"],
                         dict(driver.M5_P6_RUNS["R60_PATH_SMOKE"], connection_file=driver.M5_P9_CONNECTION))
        self.assertEqual(driver.M5_P9_CONNECTION, "examples/engines/krusty/meshfem_free_run_alpha_table.json")
        self.assertEqual(driver.CONNECTION, "examples/engines/krusty/meshfem_free_run.json")

    def test_r60_path_composes_its_old_connection_and_r60_alpha_the_table(self):
        import run_krusty_free_run as driver
        with tempfile.TemporaryDirectory() as folder:
            got = {}
            for run in ("R60_PATH", "R60_ALPHA"):
                out = Path(folder) / run
                composed = driver.compose(run, out, kinetics=str(ROOT / "examples/engines/krusty/kinetics_groups.json"))
                self.assertIsNotNone(composed)
                got[run] = json.loads((out / "inputs" / "meshfem_connection.json").read_text(encoding="utf-8"))
        self.assertEqual(got["R60_PATH"]["expansion"], 1.207e-05)
        self.assertNotIn("expansion_zero", got["R60_PATH"])
        self.assertEqual(got["R60_ALPHA"]["expansion"], [list(r) for r in TABLE])
        self.assertEqual(got["R60_ALPHA"]["expansion_zero"], ZERO)
        self.assertEqual({k: v for k, v in got["R60_ALPHA"].items() if k not in ("expansion", "expansion_zero")},
                         {k: v for k, v in got["R60_PATH"].items() if k != "expansion"})


if __name__ == "__main__":
    print("M5 P-9: THE FUEL'S EXPANSION AS A TABLE OF MEAN COEFFICIENTS FROM ZERO (the modules: g4native "
          f"{g4native.__file__}; g4volmesh {g4volmesh.__file__}; CalculiX {CCX})")
    os.chdir(ROOT)
    unittest.main(verbosity=2)
