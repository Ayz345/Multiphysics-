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


if __name__ == "__main__":
    print("C1'S SLIT PLATE IS MESHED, CUT AND LOADED AS PLANNED, AT EACH SIZE")
    unittest.main(verbosity=1)
