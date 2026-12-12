"""
Stage 10, piece 5: c1's slit plate, no solver (S10B_PLAN_11 and its ERRATUM_1).

The engine check's self-test as a run_all group: the quarter at 1.5, 0.75 and 0.5 mm with the planned brick
counts, the cross cut by doubled nodes (one fragment by shared nodes, no brick face shared across an arm's inside, the
faces past its ends shared: the review's NOTE C), a planted cut not made and a planted detaching cut each
caught, the load table on Eq. (1)'s closed form, and the 1.5 mm deck's cards with /ANIM/MASS. The runs are the
engine check's, check_opencourant_slit_plate.py, one size a record script, not a run_engines row.

    python tests/test_opencourant_slit_plate.py
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for folder in (str(ROOT), str(ROOT / "tests")):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import check_opencourant_slit_plate as plate  # noqa: E402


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


if __name__ == "__main__":
    print("C1'S SLIT PLATE IS MESHED, CUT AND LOADED AS PLANNED, AT EACH SIZE")
    unittest.main(verbosity=1)
