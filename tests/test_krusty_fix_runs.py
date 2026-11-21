"""
Stage 9, M3, route A step 4 (m3/M3_FIX_PLAN.md a490de76; GATE_M3_FIX_S4_CODE_WORD, F-4; GATE_M3_FIX_SHAPE_TOL_RULING
ST-2): the KRUSTY driver's fix tables - FIX_M3_RUNS (S-4b: SC2_A2 on the 0.004 m mesh, and its rehearsal) and
FIX_M4_RUNS (S-4a: R01's form on the 0.004 m mesh) - composed, never run.

- F1: each new table held WHOLE; VARIANTS, RECORD_RUNS and A2_RUNS keep their names and no fix name is in them.
- F2: SC2_A2_H4 is A2_RUNS' SC2_A2 (the change its driver.json c6a1f4d1 ran) and the two fix keys, nothing else; the
  rehearsal is that with 60 s, the switch at 30 s and segments of 30 s; R01_H4 is R01 and the two fix keys.
- F3: a stated heat_shape is copied into the run's inputs, its sha256 checked, the connection naming the copy; the
  composed connection is SC2_A2's (R01's) but for mesh_size and heat_shape.
- F4: a stated heat_shape whose sha256 is not the entry's, or no file, is refused: compose returns None.
- F5: the rehearsal's segments end on whole steps, 30 s among them.

    .venv-engines/Scripts/python.exe -B tests/test_krusty_fix_runs.py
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

import run_krusty_free_run as driver  # noqa: E402

KINETICS = ROOT / "examples/engines/krusty/kinetics_groups.json"
SHAPE_H4 = {"path": "C:/dev/stage9_measurements/m3/fix/shape/h0.004/heat_shape.json",
            "sha256": "62ce3a3857ca1a41d56fed9a1fc7f5026e2479d15ef15b6c6c3e2e3b045bf4b4"}
# SC2_A2's change as its driver.json (c6a1f4d1) recorded it
SC2_A2_RAN = {"sc2": True, "t0": 1093.15, "rated_power": 2750.0, "reactivity_external": 0.0, "conductivity": 37.5,
              "t_end": 10910.0, "switch": 7200.0, "segments": 600.0, "fuel_capacity_J_per_K": 6000.0,
              "coupled_capacity": {"J_per_K": 9000.0, "weight": "capacity"}}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def a_shape():
    """A stand-in shape file (compose only hashes and copies it) and its stated form."""
    folder = Path(tempfile.mkdtemp(prefix="test_krusty_fix_runs_shape_"))
    path = folder / "heat_shape.json"
    path.write_bytes(b'{"fractions": [1.0], "fingerprint": [1, 2, 3], "said": "a stand-in"}')
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def composed(run_id, table=None, entry=None):
    out = Path(tempfile.mkdtemp(prefix=f"test_krusty_fix_runs_{run_id}_")) / "run"
    patch = mock.patch.dict(table, {run_id: entry}) if table is not None else contextlib.nullcontext()
    with patch, contextlib.redirect_stdout(io.StringIO()):
        made = driver.compose(run_id, out, KINETICS)
    return out, made


class F1TheTablesWhole(unittest.TestCase):

    def test_fix_m3_runs_whole(self):
        h4 = {"mesh_size": 0.004, "heat_shape": SHAPE_H4}
        self.assertEqual(driver.FIX_M3_RUNS, {
            "SC2_A2_H4": dict(SC2_A2_RAN, **h4),
            "SC2_A2_H4_SMOKE": dict(SC2_A2_RAN, **h4, t_end=60.0, switch=30.0, segments=30.0)})

    def test_fix_m4_runs_whole(self):
        self.assertEqual(driver.FIX_M4_RUNS, {"R01_H4": {"mesh_size": 0.004, "heat_shape": SHAPE_H4}})

    def test_the_old_tables_keep_their_names_and_hold_no_fix_name(self):
        self.assertEqual(sorted(driver.VARIANTS), sorted([f"R{i:02d}" for i in range(1, 18)] + ["SMOKE"]))
        self.assertEqual(sorted(driver.RECORD_RUNS), sorted(["LIVE", "SC2", "SC2_FP", "SC2_FM", "SC2_SR", "SC2_SMOKE"]))
        self.assertEqual(sorted(driver.A2_RUNS), ["SC2_A2", "SC2_A2_SMOKE"])
        fix = set(driver.FIX_M3_RUNS) | set(driver.FIX_M4_RUNS)
        for table in (driver.VARIANTS, driver.RECORD_RUNS, driver.A2_RUNS):
            self.assertFalse(fix & set(table))


class F2EachEntryIsItsBaseAndTheTwoKeys(unittest.TestCase):

    def test_sc2_a2_h4_is_the_change_sc2_a2_ran(self):
        self.assertEqual(driver.A2_RUNS["SC2_A2"], SC2_A2_RAN)
        entry = dict(driver.FIX_M3_RUNS["SC2_A2_H4"])
        self.assertEqual((entry.pop("mesh_size"), entry.pop("heat_shape")), (0.004, SHAPE_H4))
        self.assertEqual(entry, SC2_A2_RAN)

    def test_r01_h4_is_r01_and_the_two_keys(self):
        self.assertEqual(driver.VARIANTS["R01"], {})
        self.assertEqual(driver.FIX_M4_RUNS["R01_H4"], dict(driver.VARIANTS["R01"], mesh_size=0.004,
                                                            heat_shape=SHAPE_H4))


class F3TheStatedShapeComposed(unittest.TestCase):

    def check(self, run_id, table, base_id):
        stated = a_shape()
        entry = dict(table[run_id], heat_shape=stated)
        out, made = composed(run_id, table, entry)
        self.assertIsNotNone(made)
        facts = made[2]
        connection = read_json(facts["connection"])
        copy = out / "inputs" / "heat_shape.json"
        self.assertEqual(copy.read_bytes(), Path(stated["path"]).read_bytes())
        self.assertEqual(connection["heat_shape"], {"path": str(copy), "sha256": stated["sha256"]})
        self.assertEqual(connection["mesh_size"], 0.004)
        _out, base = composed(base_id)
        base_connection = read_json(base[2]["connection"])
        for key in set(connection) | set(base_connection):
            if key in ("mesh_size", "heat_shape"):
                continue
            self.assertEqual(connection.get(key), base_connection.get(key), key)
        return connection

    def test_sc2_a2_h4(self):
        connection = self.check("SC2_A2_H4", driver.FIX_M3_RUNS, "SC2_A2")
        self.assertEqual(connection["fuel_capacity_J_per_K"], 6000.0)
        self.assertNotIn("specific_heat", connection)

    def test_r01_h4(self):
        self.check("R01_H4", driver.FIX_M4_RUNS, "R01")


class F4AStatedShapeNotTheEntrysIsRefused(unittest.TestCase):

    def test_another_sha256(self):
        stated = dict(a_shape(), sha256="0" * 64)
        _out, made = composed("SC2_A2_H4", driver.FIX_M3_RUNS, dict(driver.FIX_M3_RUNS["SC2_A2_H4"], heat_shape=stated))
        self.assertIsNone(made)

    def test_no_file(self):
        stated = {"path": str(Path(tempfile.mkdtemp()) / "absent.json"), "sha256": "0" * 64}
        _out, made = composed("R01_H4", driver.FIX_M4_RUNS, dict(driver.FIX_M4_RUNS["R01_H4"], heat_shape=stated))
        self.assertIsNone(made)


class F5TheRehearsalsSegments(unittest.TestCase):

    def test_the_rehearsals_segments_30_among_them(self):
        smoke = driver.FIX_M3_RUNS["SC2_A2_H4_SMOKE"]
        ends, off = driver.segment_ends([0.0, smoke["t_end"]], 5.0, smoke["segments"])
        self.assertEqual(off, [])
        self.assertEqual(ends, [30.0, 60.0])
        self.assertIn(smoke["switch"], ends)


if __name__ == "__main__":
    unittest.main()
