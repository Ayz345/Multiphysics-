"""
Stage 8, M3-7 (M3_7_STATEMENT.md; Gate's rulings of 22 Oct 01:40 and 01:54): the free run's driver and reader, their
pure parts - no solver, no run.

- The driver's runs: R01 and the sixteen bounds, each R01 but the ONE thing it names; the smoke's scratch kinetics
  table differs from PointKinetics' typed six in EVERY entry, so the reader's J6 tells handed from typed by value
  (Gate's F2).
- The reader's J4 bound reads a table's largest value over the field's range by its stated points, never "the table
  rises": C_HIGH falls from 50 to 100 C.
- The reader's inhour root is the unit test's, and its probe reproduces a linear field exactly by g4fem's linear basis
  inside the mesh, and projects onto the nearest outer triangle beyond it.
- The reader's J7 root is the tree that holds the reader, never a named worktree (Gate's SF5): a reader shipped to
  main judges the worker's code against main's own tree.

    python tests/test_krusty_free_run_parts.py
"""
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.chdir(ROOT)

import g4domain  # noqa: E402
import read_krusty_free_run as reader  # noqa: E402
import run_krusty_free_run as driver  # noqa: E402
import test_point_kinetics_groups as pk  # noqa: E402
from test_fem_backend import box  # noqa: E402


class TheRunsAreOneChangeEach(unittest.TestCase):

    def test_the_seventeen_and_the_smoke(self):
        self.assertEqual(sorted(driver.VARIANTS), sorted([f"R{i:02d}" for i in range(1, 18)] + ["SMOKE"]))
        self.assertEqual(driver.VARIANTS["R01"], {})
        for name, change in driver.VARIANTS.items():
            if name not in ("R01", "SMOKE"):
                self.assertEqual(len(change), 1, name)

    def test_the_bounds_are_the_statements(self):
        v = driver.VARIANTS
        self.assertEqual((v["R03"], v["R04"]), ({"rated_power": 0.1}, {"rated_power": 10.0}))
        self.assertEqual((v["R05"], v["R06"]), ({"t0": 288.25}, {"t0": 298.25}))
        self.assertEqual((v["R07"], v["R08"]), ({"watts": 0.0}, {"watts": 60.0}))
        self.assertEqual((v["R11"], v["R12"]), ({"dt": 2.5}, {"expand_every": 1}))
        self.assertEqual((v["R16"], v["R17"]), ({"expansion": 11.7e-6}, {"expansion": 13.05e-6}))
        self.assertEqual(v["R13"], {"shape": "uniform"})
        self.assertEqual(v["R02"], {"insertion": "ours"})
        for low, high in ((driver.C_LOW, driver.C_HIGH), (driver.K_LOW, driver.K_HIGH)):
            self.assertEqual([k for k, _v in low], [k for k, _v in high])
            self.assertEqual(low[0][0], 288.15)

    def test_the_smokes_table_differs_from_the_typed_six_in_every_entry(self):
        folder = Path(tempfile.mkdtemp(prefix="krusty_free_run_parts_"))
        import json
        table = json.loads(driver.scratch_kinetics(folder).read_text(encoding="utf-8"))["coefficients"]
        for handed, typed in ((table["beta_groups"], g4domain.PointKinetics.BETA),
                              (table["lambda_groups"], g4domain.PointKinetics.LAMBDA)):
            self.assertEqual(len(handed), 6)
            self.assertTrue(all(a != b for a, b in zip(handed, typed)), (handed, typed))
        self.assertLessEqual(abs(math.fsum(table["beta_groups"]) - 0.006835), 8 * 2.220446049250313e-16 * 0.006835)
        self.assertNotEqual(table["generation_time"], 2.0e-5)


class TheReadersBoundReadsTheTable(unittest.TestCase):

    def test_a_falling_piece_is_read_at_its_stated_point(self):
        # C_HIGH: 143.657 at 50 C, 143.0 at 100 C - its largest over [50 C, 100 C] is the 50 C point, not the end
        self.assertEqual(reader.table_max(driver.C_HIGH, 323.15, 373.15), 143.657)
        self.assertEqual(reader.table_max(driver.C_HIGH, 330.0, 373.15), reader.table(driver.C_HIGH, 330.0))
        with self.assertRaises(ValueError):
            reader.table(driver.C_HIGH, 288.0)


class TheReadersOwnSaidParts(unittest.TestCase):

    def test_its_inhour_root_is_the_unit_tests(self):
        beta, lam, generation = list(pk.BETA), list(pk.LAMBDA), 5.0e-6
        for rho in (0.1 * sum(beta), 1.0205e-3):
            ours, theirs = reader.inhour_root(rho, beta, lam, generation), pk.inhour_root(rho, beta, lam, generation)
            self.assertLessEqual(abs(ours - theirs), 1e-9 * theirs, (rho, ours, theirs))

    def test_its_probe_is_the_linear_basis(self):
        mesh = box(3, 3, 3, 0.03, 0.03, 0.03)
        points = np.asarray(mesh.points, dtype=float)
        field = 300.0 + 1000.0 * points[:, 0] - 500.0 * points[:, 1] + 250.0 * points[:, 2]
        nodes, weights, distance = reader.probe_weights(mesh, (0.011, 0.017, 0.023))
        self.assertEqual(distance, 0.0)
        self.assertAlmostEqual(float(np.dot(field[nodes], weights)), 300.0 + 11.0 - 8.5 + 5.75, places=9)
        nodes, weights, distance = reader.probe_weights(mesh, (0.0305, 0.01, 0.02), face="x+")
        self.assertAlmostEqual(distance, 0.0005, places=12)
        self.assertAlmostEqual(float(np.dot(field[nodes], weights)), 300.0 + 30.0 - 5.0 + 5.0, places=9)


class TheReadersRootIsItsOwnTree(unittest.TestCase):

    def test_j7_judges_the_worker_against_the_tree_holding_the_reader(self):
        self.assertEqual(Path(reader.WORKTREE).resolve(), Path(reader.__file__).resolve().parents[1],
                         "the reader names a tree that is not its own")


if __name__ == "__main__":
    print("THE FREE RUN'S DRIVER AND READER: THEIR PURE PARTS")
    unittest.main(verbosity=1)
