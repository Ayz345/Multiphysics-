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
  main judges the worker's code against main's own tree. The worker's g4native.py lies IN that tree by
  Path.is_relative_to, so a sibling whose name extends the tree's is not in it (the Reviewer's F4), without case.
- The driver's stop is printed whole on whatever stream it has (stage 9, M1-1d): M1-1a's stop held the
  worker's Turkish "file not found" (U+0131), a cp1252 file raised on printing it, and the cause was lost.

    python tests/test_krusty_free_run_parts.py
"""
import math
import os
import sys
import io
import tempfile
import unittest
from unittest import mock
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

    def test_j7_a_sibling_whose_name_extends_the_trees_is_not_in_it(self):
        # the Reviewer's F4 (Gate's 1bc6f0eb): the string-prefix test passed <tree>_old and <tree>2 as the tree
        base = Path(tempfile.mkdtemp(prefix="test_j7_"))
        tree = base / "export_a8ba6e7"
        for folder in ("export_a8ba6e7", "export_a8ba6e7_old", "export_a8ba6e72"):
            (base / folder).mkdir()
            (base / folder / "g4native.py").write_text("", encoding="utf-8")
        self.assertTrue(reader.worker_in_tree(tree / "g4native.py", tree / "g4native.py", tree))
        for folder in ("export_a8ba6e7_old", "export_a8ba6e72"):
            with self.subTest(folder=folder):
                g4native = base / folder / "g4native.py"
                self.assertFalse(reader.worker_in_tree(g4native, g4native, tree), "a sibling passed as the tree")

    def test_j7_without_case_and_only_the_drivers_own_g4native(self):
        base = Path(tempfile.mkdtemp(prefix="test_j7_"))
        g4native = base / "nosuch" / "export_a8ba6e7" / "g4native.py"   # not on disk: resolve() keeps its case
        self.assertTrue(reader.worker_in_tree(g4native, g4native, base / "NoSuch" / "Export_A8BA6E7"),
                        "a Windows path judged with its case")
        self.assertFalse(reader.worker_in_tree(base / "nosuch" / "g4native.py", g4native, base / "nosuch"),
                         "the worker's argv[1] is not the driver's g4native.py")

    def test_j7_reads_the_script_past_an_option_in_both_record_forms(self):
        # Gate's F-1 ruling (piece 8 put -B after the interpreter): the script is the first argv item after the
        # interpreter that is not an option; the old record form and the new both read it, a wrong script is False in
        # both, and a record with no script item is False
        base = Path(tempfile.mkdtemp(prefix="test_j7_"))
        tree = base / "tree"
        (tree / "elsewhere").mkdir(parents=True)
        for path in (tree / "g4native.py", tree / "elsewhere" / "g4native.py"):
            path.write_text("", encoding="utf-8")
        python, right, wrong = "C:/x/python.exe", str(tree / "g4native.py"), str(tree / "elsewhere" / "g4native.py")
        cases = (([python, right], True), ([python, "-B", right], True),
                 ([python, wrong], False), ([python, "-B", wrong], False),
                 ([python, "-B"], False), ([python], False))
        for argv, expected in cases:
            with self.subTest(argv=argv):
                self.assertIs(reader.worker_ran_the_tree({"argv": argv, "g4native": right}, tree), expected)
        self.assertEqual([reader.worker_script(argv) for argv, _ in cases], [right, right, wrong, wrong, None, None])


class AStopIsPrintedWhole(unittest.TestCase):
    """M1-1d (Gate's ruling on M1-1a's stop): the driver's said() prints a stop holding the OS's own words whole on a
    cp1252 file - every character of the record's words, none replaced - where it raised and lost the stop's cause."""

    # M1-1a attempt 1's worker error, as its response.json holds it (m1/m1_1/attempt1/out/smoke/work/meshfem_2zn4j3p9)
    STOP = ("STOPPED: SMOKE did not run: meshfem: FileNotFoundError: [WinError 2] "
            "Sistem belirtilen dosyay\u0131 bulam\u0131yor")

    def printed(self, *lines):
        console = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", newline="\n")
        with mock.patch.object(sys, "stdout", console):
            for line in lines:
                driver.said(line)
            console.flush()
        return console.buffer.getvalue().decode("utf-8")

    def test_a_stop_holding_u0131_is_printed_whole_on_a_cp1252_file(self):
        self.assertIn(self.STOP + "\n", self.printed("== M3-7 SMOKE: the lines before it", self.STOP))

    def test_the_lines_before_it_are_kept(self):
        text = self.printed("== M3-7 SMOKE: the lines before it", self.STOP, "   the line after it")
        self.assertTrue(text.startswith("== M3-7 SMOKE: the lines before it\n"), text)
        self.assertTrue(text.endswith("   the line after it\n"), text)

    def test_a_line_the_stream_can_write_is_written_as_it_was(self):
        self.assertEqual(self.printed("   inputs by sha256: plain ASCII"), "   inputs by sha256: plain ASCII\n")

    def test_a_stream_with_no_reconfigure_gets_the_line_whole_on_its_buffer(self):
        """Gate's addition: a wrapper set in for sys.stdout (as M1-1a's tracer could set one) has no reconfigure."""
        stream = NoReconfigure(with_buffer=True)
        with mock.patch.object(sys, "stdout", stream):
            driver.said("== the line before it")
            driver.said(self.STOP)
        text = stream.written().decode("utf-8")
        self.assertTrue(text.startswith("== the line before it\n"), text)
        self.assertIn("UTF-8", text)
        self.assertTrue(text.endswith(self.STOP + "\n"), text)

    def test_a_stream_with_neither_gets_the_line_escaped_and_says_so(self):
        stream = NoReconfigure(with_buffer=False)
        with mock.patch.object(sys, "stdout", stream):
            driver.said(self.STOP)
        text = stream.written().decode("cp1252")
        self.assertIn("escaped", text)
        self.assertTrue(text.endswith(self.STOP.encode("cp1252", "backslashreplace").decode("cp1252") + "\n"), text)
        self.assertIn("dosyay\\u0131", text)


class NoReconfigure:
    """A stream set in for sys.stdout that writes through a cp1252 text stream but has no reconfigure - with or
    without that text stream's .buffer."""

    encoding = "cp1252"

    def __init__(self, with_buffer):
        self._text = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", newline="\n")
        if with_buffer:
            self.buffer = self._text.buffer

    def write(self, text):
        return self._text.write(text)

    def flush(self):
        self._text.flush()

    def written(self):
        self._text.flush()
        return self._text.buffer.getvalue()


if __name__ == "__main__":
    print("THE FREE RUN'S DRIVER AND READER: THEIR PURE PARTS")
    unittest.main(verbosity=1)
