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
from unittest.mock import patch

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
# and, since 3c, the tube bank, the one body stated repeated; and, since stage
# 7's review 1, the study the sweep builds sized at screening, the one case
# the go-back at the wiring step mends, and decay_study, whose activity no
# call sends whole; and, since milestone 3, the field question holding an
# answer its file states (N2), refused by design.
# 10_: since M0b 01's Core reads liquid, and "stays extended" is caught on 10's
# Coating where it was caught on 01's Core.
SELFTEST_ON = ["01_", "02_", "03_", "08_", "10_", "28_", "pellet", "fuelrod", "bracket",
               "wall", "rod_split", "two_meshes", "tube_bank", "sizing",
               "decay_study", "field_answer",
               # stage 7b, M1c: the one row stating a goal's own limit, which
               # the limit's two breakages need
               "your_limit"]


class AFieldAnswerIsTheFilesAndOnlyIts(unittest.TestCase):
    """N2 (stage 7, milestone 3; Gate's conditions 1 and 4): what a file
    states on a field question is its answer, not the resolver's wording of
    the question; and a row refused by design is judged by its own words."""

    def study(self, answer, question):
        import g4study
        study = g4study.Study("n2")
        study.open = [g4study.Open(question=question, quantity="temperature",
                                   where="Slab", kind="field", answer=answer)]
        return study

    def test_a_reworded_question_leaves_the_record_the_same(self):
        before = reopen_sweep.stated(self.study("none", "the wording of one resolve"))
        after = reopen_sweep.stated(self.study("none", "and of another"))
        self.assertEqual(before, after)
        self.assertEqual(list(before), ["field answer temperature@Slab #1"])

    def test_a_changed_answer_does_not(self):
        self.assertNotEqual(reopen_sweep.stated(self.study("none", "q")),
                            reopen_sweep.stated(self.study(1200.0, "q")))

    def test_a_row_refused_by_design_is_same_only_by_its_own_words(self):
        name = "built/field_answer_study.json"
        words = reopen_sweep.REFUSED_BY_DESIGN["field_answer_study.json"][1]
        judged = reopen_sweep.by_design(
            {"open": ("refused", [words + ", ..."]),
             "resolve": ("refused", ["temperature in Slab would be written twice"]),
             "api": ("same", []), "twice": ("same", [])}, name)
        self.assertEqual(judged["open"][0], "same")
        self.assertEqual(judged["resolve"][0], "different")     # another refusal
        self.assertEqual(judged["api"][0], "different")         # the refusal went
        self.assertEqual(judged["twice"], ("same", []))         # not a compiling column
        untouched = {"open": ("refused", ["x"])}
        self.assertEqual(reopen_sweep.by_design(dict(untouched), "studies/01_msr.json"),
                         untouched)


class ARefusalOnOpenIsAnOutcome(unittest.TestCase):
    """Stage 6b, review 9, D6: where the app refuses to open a file, the sweep
    reports the refusal in the app's words - it had crashed on the refusal's
    dialog, which its stand-in app cannot show, and a breakage was then caught
    by the crash rather than by the difference it was written to find."""

    BANK = os.path.join(ROOT, "examples", "engines", "tube_bank_study.json")

    def test_a_file_the_app_refuses_is_refused_on_open(self):
        import json
        import tempfile
        import g4placement
        with open(self.BANK, encoding="utf-8") as handle:
            data = json.load(handle)
        geometry = data["model"]["geometry"]
        geometry["volumes"] = [dict(v) for v in g4placement.volumes(geometry)]
        folder = tempfile.mkdtemp(prefix="refused_")
        path = os.path.join(folder, "expanded_study.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        with self.assertRaises(reopen_sweep.RefusedOnOpen) as caught:
            reopen_sweep.opened(path)
        self.assertTrue(str(caught.exception).startswith(
            "Tube#1: a body's name may not hold '#'"), caught.exception)

    def test_a_save_that_writes_the_rule_out_is_kept_different(self):
        from unittest.mock import patch
        import g4study
        did = []
        with patch.object(g4study.Study, "to_dict",
                          reopen_sweep._expands_a_repeat(did, "repeat expanded")):
            row = reopen_sweep.measure(self.BANK, app_only=True)
        self.assertTrue(did)
        self.assertEqual(row["kept"][0], "different")
        self.assertIn("/model/geometry/volumes: 1 items -> 9", row["kept"][1])
        self.assertEqual(row["reopen"][0], "refused on open")
        self.assertIn("may not hold '#'", row["reopen"][1])


class MatterStatedOnceIsKeptOnce(unittest.TestCase):
    """Stage 6b, review 9, D1: a repeat's matter stated once, on the
    description, is written back once - a save had written it out per
    instance, and the sweep called the file `kept: different`."""

    BANK = ARefusalOnOpenIsAnOutcome.BANK

    def test_a_file_stating_its_matter_once_is_kept_as_stated(self):
        import json
        with open(self.BANK, encoding="utf-8") as handle:
            regions = json.load(handle)["model"]["regions"]
        # the shipped bank is such a file (review 9, D1): its matter once, on
        # `Tube`, and each tube stating only where it starts
        self.assertTrue(regions["Tube"]["mixture"])
        self.assertEqual({name: sorted(entry) for name, entry in regions.items()
                          if name != "Tube"},
                         {f"Tube#{k}": ["temperature"] for k in range(1, 10)})
        row = reopen_sweep.measure(self.BANK, app_only=True)
        self.assertEqual(row["kept"][0], "same", row["kept"])
        self.assertEqual(row["fixed"][0], "same", row["fixed"])


class TheSweepIsEnforced(unittest.TestCase):

    def test_1_the_sweep_can_fail(self):
        self.assertEqual(reopen_sweep.main(["--selftest"] + SELFTEST_ON), 0,
                         "the sweep did not see a breakage it has to see")

    def test_2_nothing_to_judge_is_not_a_pass(self):
        self.assertEqual(reopen_sweep.main(["--enforce", "no_such_study"]), 2)

    def test_3_every_shipped_file_comes_back_as_saved(self):
        self.assertEqual(reopen_sweep.main(["--enforce"]), 0,
                         "a shipped study or example does not reopen as saved")


class TheFieldColumnJudgesWhatRuns(unittest.TestCase):
    """Stage 7, review 1, F5: `+field` says wired or mended only of a study
    ready to run here - what the machine lacks is said where it is not - and
    the outcomes named in advance come as due."""

    def test_wired_and_not_ready_is_unavailable_and_says_why(self):
        path = os.path.join(ROOT, "examples", "engines", "gradient_study.json")
        real = reopen_sweep.g4compile.compile_study

        def lacking(study, spec, runtime_config=None):
            plan = real(study, spec, runtime_config)
            plan.unavailable.append("planted: no solver on this machine")
            return plan
        with patch.object(reopen_sweep.g4compile, "compile_study", lacking):
            state, said = reopen_sweep.edit_add_field_goal(
                path, "gradient_study.json")
        self.assertEqual(state, "same", said)
        self.assertIn("-> unavailable", said)
        self.assertIn("planted: no solver on this machine", said)

    def test_the_named_outcomes_come_as_due(self):
        sizing = next(path for path in reopen_sweep.built_cases()
                      if "sizing" in path)
        engines = os.path.join(ROOT, "examples", "engines")
        for path, name, due in (
                (sizing, "sizing_study.json", "mended"),
                (os.path.join(engines, "decay_study.json"),
                 "decay_study.json", "asked"),
                (os.path.join(ROOT, "studies", "03_repository.json"),
                 "03_repository.json", "asked")):
            state, said = reopen_sweep.edit_add_field_goal(path, name)
            self.assertEqual(state, "same", f"{name}: {said}")
            self.assertIn(f"-> {due}", said, name)

if __name__ == "__main__":
    program = unittest.main(exit=False, verbosity=1)
    if program.result.wasSuccessful():
        print("\nEVERY FILE REOPENS AS SAVED, AND THE SWEEP CAN FAIL")
    sys.exit(0 if program.result.wasSuccessful() else 1)
