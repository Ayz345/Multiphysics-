"""
The reopen sweep, enforced (stage 5d's done-when).

For every shipped study and every engine example: open, resolve, save gives
the same file; resolving twice equals resolving once; open, re-resolve,
compile gives the plan the file compiles to as saved - by the app's door and
by `Study.load`'s - and an edit made through the app's own handlers keeps what
it did not touch and names what went. `reopen_sweep.py` measures all of it and
says what each column means; this runs it as a judge.

And the judge is judged first: the sweep's self-test breaks the resolver and
the app's open a dozen ways, and each breakage has to turn a column that was
`same` into one that is not, on a named file - while a resolver that keeps the
rule stays `same`. A sweep that cannot fail proves nothing by passing: stage
5c's first version of it read 39 of 44 where the truth was 17.

No solver. About three minutes.
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import reopen_sweep         # noqa: E402

# Files in which every breakage of the self-test finds something to break: a
# study with whole-model domains and loads, one with stated inputs, the
# coupled pin with its engines' numbers and pin marks, and two examples with
# an engine beside a domain and with stated answers - and, since stage 6, a
# study of a CAD part, which is the one kind with a named face to drop; and,
# since stage 6b, 08, whose added fatigue makes the resolver pick a stress the
# go-back has to take back; and the rod the sweep builds, the one case in
# which the go-back splits a capability between bodies; and the wall it
# builds with two meshing engines, where a goal on mesh_deficit is refused;
# and ("wall" again) the wall placed from two files, the one body stated turned;
# and, since 3c, the tube bank, the one body stated repeated.
SELFTEST_ON = ["01_", "02_", "08_", "28_", "pellet", "fuelrod", "bracket",
               "wall", "rod_split", "two_meshes", "tube_bank"]


class TheSweepIsEnforced(unittest.TestCase):

    def test_1_the_sweep_can_fail(self):
        self.assertEqual(reopen_sweep.main(["--selftest"] + SELFTEST_ON), 0,
                         "the sweep did not see a breakage it has to see")

    def test_2_nothing_to_judge_is_not_a_pass(self):
        self.assertEqual(reopen_sweep.main(["--enforce", "no_such_study"]), 2)

    def test_3_every_shipped_file_comes_back_as_saved(self):
        self.assertEqual(reopen_sweep.main(["--enforce"]), 0,
                         "a shipped study or example does not reopen as saved")


if __name__ == "__main__":
    program = unittest.main(exit=False, verbosity=1)
    if program.result.wasSuccessful():
        print("\nEVERY FILE REOPENS AS SAVED, AND THE SWEEP CAN FAIL")
    sys.exit(0 if program.result.wasSuccessful() else 1)
