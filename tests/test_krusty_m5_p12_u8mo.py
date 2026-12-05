"""M5 P-12 (GATE_M5_P12_TABLE_RULING R-33 to R-35): THE FUEL'S EXPANSION FROM POSTON p.196 (U8Mo, MRPLOW).

  a. THE ROWS: examples/engines/krusty/meshfem_free_run_u8mo_table.json's "expansion" is [293.15, a(300)] (p.196's
     300-K value held below 300 K, a choice) and then p.196's 19 printed rows as m5/p12/p12_rows_out.txt copies them,
     each value its printed digits x 1e-6 (float(digits + "e-6")), K rising; "expansion_zero" 293.15.
  b. THE REST: every other key equal to meshfem_free_run_alpha_table.json's, in its order.
  c. THE DRIVER: R60_U8MO and R60_U8MO_SMOKE are R60_ALPHA's and R60_ALPHA_SMOKE's entries with the new connection,
     nothing else; every entry of the driver at 5b8472b is in the new merged runs and equal to it.
  d. THE DECK: mechanical_deck writes "*EXPANSION, ZERO=293.15" and the 20 rows "<alpha>, <K>" at 12 digits.
  e. COMPOSED: R60_U8MO's composed connection is R60_ALPHA's but "expansion".

    .venv-engines/Scripts/python.exe -B tests/test_krusty_m5_p12_u8mo.py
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

import g4volmesh  # noqa: E402

ROWS = Path("C:/dev/stage9_measurements/m5/p12/p12_rows_out.txt")
ALPHA = ROOT / "examples" / "engines" / "krusty" / "meshfem_free_run_alpha_table.json"
NEW = ROOT / "examples" / "engines" / "krusty" / "meshfem_free_run_u8mo_table.json"
ZERO, INITIAL = 293.15, 293.25
E, NU = 85000000000.0, 0.35
BALL = {"name": "Ball", "shape": "sphere", "unit": "m", "params": {"rmin": 0.0, "rmax": 0.05}}
MERGED = ("VARIANTS", "RECORD_RUNS", "A2_RUNS", "FIX_M3_RUNS", "FIX_M4_RUNS", "M4_T6_RUNS", "M4_T5_RUNS", "M5_P3_RUNS",
          "M5_P6_RUNS", "M5_P8_RUNS", "M5_P9_RUNS", "M5_P12_RUNS")


def expected():
    rows = [ln.split()[1:3] for ln in ROWS.read_text(encoding="ascii").splitlines() if ln.startswith("ROW ")]
    assert len(rows) == 19, rows
    return [[293.15, float(rows[0][1] + "e-6")]] + [[float(k), float(v + "e-6")] for k, v in rows]


def connection():
    return json.loads(NEW.read_text(encoding="utf-8"))


def merged(module):
    out = {}
    for name in MERGED:
        out.update(getattr(module, name, {}))
    return out


def driver_at(rev):
    text = subprocess.run(["git", "-C", str(ROOT), "--no-optional-locks", "show", f"{rev}:tests/run_krusty_free_run.py"],
                          capture_output=True, check=True).stdout.decode("utf-8")
    module = types.ModuleType(f"run_krusty_free_run_{rev}")
    module.__file__ = str(HERE / "run_krusty_free_run.py")
    exec(compile(text, module.__name__, "exec"), module.__dict__)
    return module


class A_TheConnection(unittest.TestCase):

    @unittest.skipUnless(ROWS.is_file(), f"the record {ROWS} is not on this machine")
    def test_a_the_rows_are_p196s_with_the_first_row(self):
        self.assertEqual(connection()["expansion"], expected())
        self.assertEqual(len(connection()["expansion"]), 20)

    def test_a_the_rows_rise(self):
        ks = [k for k, _ in connection()["expansion"]]
        self.assertEqual(ks, sorted(set(ks)))
        self.assertEqual((ks[0], ks[1], ks[-1]), (293.15, 300.0, 1200.0))

    def test_a_zero(self):
        self.assertEqual(connection()["expansion_zero"], ZERO)

    def test_b_the_rest_is_alpha_tables(self):
        old, new = json.loads(ALPHA.read_text(encoding="utf-8")), connection()
        self.assertEqual({k: v for k, v in new.items() if k != "expansion"},
                         {k: v for k, v in old.items() if k != "expansion"})
        self.assertEqual(list(new), list(old))


class C_TheDriver(unittest.TestCase):

    def test_c_the_new_entries(self):
        import run_krusty_free_run as driver
        self.assertEqual(driver.M5_P12_CONNECTION, "examples/engines/krusty/meshfem_free_run_u8mo_table.json")
        self.assertEqual(driver.M5_P12_RUNS["R60_U8MO"],
                         dict(driver.M5_P9_RUNS["R60_ALPHA"], connection_file=driver.M5_P12_CONNECTION))
        self.assertEqual(driver.M5_P12_RUNS["R60_U8MO_SMOKE"],
                         dict(driver.M5_P9_RUNS["R60_ALPHA_SMOKE"], connection_file=driver.M5_P12_CONNECTION))
        self.assertEqual(sorted(driver.M5_P12_RUNS), ["R60_U8MO", "R60_U8MO_SMOKE"])

    def test_c_every_old_entry_unchanged(self):
        import run_krusty_free_run as driver
        old, new = merged(driver_at("5b8472b")), merged(driver)
        self.assertEqual(sorted(set(new) - set(old)), ["R60_U8MO", "R60_U8MO_SMOKE"])
        self.assertEqual(set(old) - set(new), set())
        for k in old:
            self.assertEqual(new[k], old[k], k)


class D_TheDeck(unittest.TestCase):

    @unittest.skipUnless(ROWS.is_file(), f"the record {ROWS} is not on this machine")
    def test_d_the_expansion_rows_at_12_digits(self):
        body = g4volmesh.Body.from_volume(BALL)
        body.mesh(size=0.012)
        table = [tuple(r) for r in connection()["expansion"]]
        deck = body.mechanical_deck({n: 473.15 for n in body.nodes}, table, E, NU, INITIAL,
                                    zero=connection()["expansion_zero"])
        block = deck.split("*EXPANSION, ZERO=293.15\n", 1)[1].split("*SOLID SECTION", 1)[0].strip().splitlines()
        self.assertEqual(block, [f"{a:.12g}, {k:.12g}" for k, a in expected()])
        self.assertIn("*INITIAL CONDITIONS, TYPE=TEMPERATURE\nNALL, 293.25\n", deck)


class E_Composed(unittest.TestCase):

    @unittest.skipUnless(ROWS.is_file(), f"the record {ROWS} is not on this machine")
    def test_e_r60_u8mo_is_r60_alpha_but_the_table(self):
        import run_krusty_free_run as driver
        with tempfile.TemporaryDirectory() as folder:
            got = {}
            for run in ("R60_ALPHA", "R60_U8MO"):
                out = Path(folder) / run
                self.assertIsNotNone(driver.compose(run, out,
                                                    kinetics=str(ROOT / "examples/engines/krusty/kinetics_groups.json")))
                got[run] = json.loads((out / "inputs" / "meshfem_connection.json").read_text(encoding="utf-8"))
        self.assertEqual(got["R60_U8MO"]["expansion"], expected())
        self.assertEqual(got["R60_U8MO"]["expansion_zero"], ZERO)
        self.assertEqual({k: v for k, v in got["R60_U8MO"].items() if k != "expansion"},
                         {k: v for k, v in got["R60_ALPHA"].items() if k != "expansion"})


if __name__ == "__main__":
    print(f"M5 P-12: THE FUEL'S EXPANSION FROM POSTON p.196 (the connection {NEW}; the rows {ROWS})")
    os.chdir(ROOT)
    unittest.main(verbosity=2)
