"""
Stage 10, piece 5: c1's slit plate, no solver (S10B_PLAN_11 and its ERRATUM_1).

The engine check's self-test as a run_all group: the quarter at 1.5, 0.75 and 0.5 mm with the planned brick
counts, the cross cut by doubled nodes (one fragment by shared nodes, no brick face shared across an arm's inside, the
faces past its ends shared: the review's NOTE C), a planted cut not made and a planted detaching cut each
caught, the load table on Eq. (1)'s closed form, and the 1.5 mm deck's cards with /ANIM/MASS; and the engine's thread
count, the connection's threads and the check's --threads, with no solver started. The runs are the
engine check's, check_opencourant_slit_plate.py, one size a record script, not a run_engines row.

    python tests/test_opencourant_slit_plate.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for folder in (str(ROOT), str(ROOT / "tests")):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import check_opencourant_slit_plate as plate  # noqa: E402
import g4native  # noqa: E402


class SlitPlate(unittest.TestCase):

    def test_the_engine_checks_self_test(self):
        self.assertEqual(plate.self_test(), 0)

    def test_a_size_that_does_not_divide_is_refused(self):
        saved = dict(plate.SIZES)
        try:
            plate.SIZES["0.7"] = 0.7e-3
            with self.assertRaisesRegex(ValueError, "does not divide"):
                plate.plate_model("0.7")
        finally:
            plate.SIZES.clear()
            plate.SIZES.update(saved)

    def test_the_brick_formulation_option(self):
        # S10B_PLAN_12's method E: the plate's bricks at Isolid 24 by default, 1 or 18 as asked; nothing else moves
        base, grid = plate.plate_model("1.5")
        for isolid in (1, 18):
            with self.subTest(isolid=isolid):
                model, other = plate.plate_model("1.5", isolid=isolid)
                self.assertEqual(model["parts"][0]["property"], {"Isolid": isolid, "Ismstr": 0})
                model["parts"][0]["property"] = base["parts"][0]["property"]
                self.assertEqual((model, other), (base, grid))
        self.assertEqual(base["parts"][0]["property"], {"Isolid": 24, "Ismstr": 0})

    def test_the_nonlocal_option(self):
        # S10B_PLAN_12's method C: the plate's material gains the nonlocal key as asked; nothing else moves
        base, grid = plate.plate_model("1.5")
        model, other = plate.plate_model("1.5", le_max=0.0015)
        self.assertEqual(model["material"].pop("nonlocal"), {"LE_MAX": 0.0015})
        self.assertEqual((model, other), (base, grid))
        self.assertNotIn("nonlocal", base["material"])

    def test_the_variant_timeout(self):
        # Isolid 18 at 0.5 mm alone takes its own solver timeout; every other size and variant keeps RUN_SECONDS
        self.assertEqual(plate.run_seconds("0.5", 18), 50000)
        self.assertEqual(plate.RUN_SECONDS, {"1.5": 7200, "0.75": 3600, "0.5": 14400})
        for size in plate.SIZES:
            for isolid in (24, 1, 18):
                if (size, isolid) != ("0.5", 18):
                    with self.subTest(size=size, isolid=isolid):
                        self.assertEqual(plate.run_seconds(size, isolid), plate.RUN_SECONDS[size])
        self.assertEqual(plate.run_seconds("0.75"), 3600)


class EngineThreads(unittest.TestCase):
    """The engine's thread count: the connection's threads, 1 unless stated, to the engine's -nt alone; the check's
    --threads. os.cpu_count() is held at 16 so the bounds do not move with the machine."""

    def setUp(self):
        held = mock.patch("os.cpu_count", return_value=16)
        held.start()
        self.addCleanup(held.stop)

    def test_no_threads_gives_the_command_as_before(self):
        before = [os.path.join("build", *g4native.OPENCOURANT_ENGINE.split("/")), "-i", "plate_0003.rad", "-nt", "1"]
        self.assertEqual(g4native.opencourant_engine_command("build", "plate", 3), before)
        threads = g4native.opencourant_threads({"model": "m", "build": "b", "timeout": 600})
        self.assertEqual(threads, 1)
        self.assertEqual(g4native.opencourant_engine_command("build", "plate", 3, threads), before)
        self.assertEqual(g4native.opencourant_engine_command("build", "plate", 3, 8), before[:-1] + ["8"])

    def test_the_threads_a_connection_may_state(self):
        for value, threads in ((1, 1), (8, 8), (8.0, 8), (16, 16)):
            with self.subTest(value=value):
                self.assertEqual(g4native.opencourant_threads({"threads": value}), threads)
        for value in (0, -1, 17, 1.5, "8", True, None):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "^threads is "):
                    g4native.opencourant_threads({"threads": value})

    def test_the_solver_takes_the_threads_and_refuses_before_any_program(self):
        model, grid = plate.plate_model("1.5")
        calls = []

        class Stop(Exception):
            pass

        def program(argv, cwd, timeout, env=None):
            calls.append(list(argv))
            if argv[0].endswith(os.path.basename(g4native.OPENCOURANT_STARTER)):
                Path(cwd, argv[2][:-len("_0000.rad")] + "_0000_0001.rst").write_bytes(b"")
                return None
            raise Stop()

        with tempfile.TemporaryDirectory() as build, tempfile.TemporaryDirectory() as folder:
            for part in (g4native.OPENCOURANT_STARTER, g4native.OPENCOURANT_ENGINE, g4native.OPENCOURANT_TH_TO_CSV):
                os.makedirs(os.path.dirname(os.path.join(build, *part.split("/"))), exist_ok=True)
                Path(build, *part.split("/")).write_bytes(b"")
            path = os.path.join(folder, "model.json")
            with open(path, "x", encoding="utf-8") as handle:
                json.dump(model, handle)
            with mock.patch.object(g4native, "run_command", program):
                with self.assertRaisesRegex(ValueError, "^threads is 0"):
                    g4native.solve_opencourant(None, {"model": path, "build": build, "threads": 0}, folder)
                self.assertEqual(calls, [])
                for threads, said in ((None, "1"), (8, "8")):
                    with self.subTest(threads=threads):
                        calls.clear()
                        options = {"model": path, "build": build}
                        if threads is not None:
                            options["threads"] = threads
                        with self.assertRaises(Stop):
                            g4native.solve_opencourant(None, options, folder)
                        self.assertEqual([c[-2:] for c in calls], [["-np", "1"], ["-nt", said]])

    def test_the_checks_threads_option(self):
        self.assertEqual(plate.threads_option(["0.75"]), (1, ["0.75"]))
        self.assertEqual(plate.threads_option(["0.75", "--threads", "8", "x"]), (8, ["0.75", "x"]))
        self.assertEqual(plate.threads_option(["--threads", "16"]), (16, []))
        for bad in (["--threads"], ["--threads", "0"], ["--threads", "17"], ["--threads", "08"],
                    ["--threads", "1.5"], ["--threads=8"], ["--threadsx", "8"],
                    ["--threads", "8", "--threads", "4"]):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, "^--threads takes"):
                    plate.threads_option(bad)

    def test_the_check_passes_its_threads_to_the_run(self):
        seen = []
        with tempfile.TemporaryDirectory() as build, mock.patch.object(plate, "run",
                                                                      lambda *a: seen.append(a) or 0):
            self.assertEqual(plate.main(["0.75", build, "--isolid", "1", "--threads", "8"]), 0)
            self.assertEqual(plate.main(["0.75", build]), 0)
            self.assertEqual(plate.main(["0.75", build, "--threads=8"]), 1)
        self.assertEqual(seen, [("0.75", os.path.abspath(build), 1, None, 8),
                                ("0.75", os.path.abspath(build), 24, None, 1)])


if __name__ == "__main__":
    print("C1'S SLIT PLATE IS MESHED, CUT AND LOADED AS PLANNED, AT EACH SIZE")
    unittest.main(verbosity=1)
