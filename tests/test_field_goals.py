"""
A goal on a field reaches what can answer it (roadmap stage 7, milestone 1).

A goal may name a number of a field - its largest value, its mean by volume,
the value at a place (`Goal.reduce`, stage 4's grammar) - and only a field
has those numbers: a quantity a body holds as one value has no largest value
anywhere in it. Stage 6b's resolver asked the compiler's model step of what
it adopted, and a goal on a field is refused after that step, where the
compile wires the goal's number to its field (`_wire_goal_reductions`). So a
resolve could keep a method that answered the quantity as one number, and
the compile then said "nothing in this study publishes it there as a field".

Measured at the stage's start (C:/dev/stage7_measurements/probe): put as
field questions, 8,911 of the 10,551 goals a person could add to a shipped
file are refused there; a go-back reaching that step mends 10 - the rest are
the study's own choice, or nothing the resolver may adopt answers them as a
field. So:

  - The compile's second step - everything before the machine is asked,
    `validate` - is one function, `g4compile._wiring_step`, which the compile
    and `g4compile.refusal` both call; the go-back reaches it (1.6 ms a try,
    the corpus median) and never `validate`.
  - Its refusal of a goal's field is made by object: `Unfit`, traced to the
    domain that answers the quantity as one number. The go-back sets that
    aside where it is the resolver's own choice.
  - What is left - the study's own choice, or nothing adoptable - is an open
    question on the goal, kind "field", naming the methods that would answer
    it as a field there (each asked of the same step) and the engines that
    answer it; it blocks, the compile's refusal names it, and a save, a
    reopen and a second resolve give it back as it was.
  - And a goal on where a body is, and the controller a movement is driven
    by, are the user's decisions: asked, naming the body, never assumed
    (Gate's ruling on stage 6b's hand-over: no PID nobody asked for).

No solver, no display.
"""

import ast
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4catalog            # noqa: E402
import g4compile            # noqa: E402
import g4study              # noqa: E402
import g4system             # noqa: E402


def study_file(name):
    folder = "studies" if name[:2].isdigit() else os.path.join("examples", "engines")
    return os.path.join(ROOT, folder, name + ".json")


def opened(name):
    study = g4study.Study.load(study_file(name))
    spec = study.spec()
    return study, spec, g4catalog.SystemView(spec)


def with_field_goal(name, quantity, body, how="max", fresh=False):
    study, spec, view = opened(name)
    if fresh:
        study.domains, study.engine_uses, study.couplings, study.open = [], [], [], []
        study.goals = []
    study.goals.append(g4study.Goal(ask=f"{how} {quantity} in {body}",
                                    quantity=quantity, where=[body],
                                    reduce=how))
    study.resolve(view)
    return study, spec, view


def written(study):
    return json.dumps(study.to_dict(), sort_keys=True)


def field_questions(study, quantity=None, body=None):
    return [o for o in study.open if o.kind == "field"
            and (quantity is None or o.quantity == quantity)
            and (body is None or o.where == body)]


class OneWiringStep(unittest.TestCase):
    """The compile and the go-back ask one wiring step (Gate's C5)."""

    @staticmethod
    def callers(source, name):
        """Functions of `source` that call `name` - read as Python reads it."""
        tree = ast.parse(source)
        found = []
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                for inner in ast.walk(node):
                    if (isinstance(inner, ast.Call)
                            and isinstance(inner.func, ast.Name)
                            and inner.func.id == name):
                        found.append(node.name)
        return found

    def source(self):
        with open(g4compile.__file__, encoding="utf-8") as handle:
            return handle.read()

    def test_the_wiring_is_called_by_the_step_alone(self):
        # Every wire and check the step makes is called from `_wiring_step`
        # and from nowhere else: a second path around it would let the
        # compile and the resolver disagree.
        source = self.source()
        for name in ("_engine_block", "_applied_sources", "_stated_sources",
                     "_check_one_writer", "_check_one_mesh_answers", "_wire",
                     "_wire_engine_inputs", "_wire_engine_fields",
                     "_mark_deposited_heat", "_wire_goal_reductions"):
            self.assertEqual(self.callers(source, name), ["_wiring_step"], name)

    def test_the_step_is_called_by_the_compile_and_the_resolvers_question(self):
        self.assertEqual(sorted(self.callers(self.source(), "_wiring_step")),
                         ["_build", "wiring"])
        self.assertEqual(self.callers(self.source(), "wiring"), ["refusal"])

    def test_the_scan_finds_a_planted_second_path(self):
        # Read the way it reads the module: a planted function that wires a
        # goal's field around the step is found.
        planted = self.source() + (
            "\n\ndef _planted(plan):\n    _wire_goal_reductions(plan)\n")
        self.assertEqual(sorted(self.callers(planted, "_wire_goal_reductions")),
                         ["_planted", "_wiring_step"])

    def test_the_resolvers_question_never_asks_the_machine(self):
        # `validate` asks each engine for its solver; the go-back never goes
        # back on what a machine lacks, so the step it asks never calls it.
        study, spec, _view = opened("28_coupled_pin")

        def asked(self):
            raise AssertionError("the resolver's question asked the machine")
        with patch.object(g4system.System, "validate", asked):
            self.assertIsNone(g4compile.refusal(study, spec))

    def test_asking_writes_nothing_into_the_study(self):
        for name in ("02_fusion", "28_coupled_pin", "tube_bank_study",
                     "calculix_study", "wall_placed_study"):
            study, spec, _view = opened(name)
            before = written(study)
            g4compile.refusal(study, spec)
            g4compile.wiring(study, spec)
            self.assertEqual(written(study), before, name)


class TheGoBackReachesTheWiring(unittest.TestCase):

    def test_a_field_refusal_is_made_by_object(self):
        # 03's neutron flux in Waste, answered by a flux schedule as one
        # number: the step's refusal names that domain, unfit, in Waste.
        study, spec, view = opened("03_repository")
        study.goals.append(g4study.Goal(ask="x", quantity="neutron_flux",
                                        where=["Waste"], reduce="max"))
        with patch.object(g4study.Study, "_go_back", lambda self, view: ([], [])):
            study.resolve(view)
        found = g4compile.refusal(study, spec)
        self.assertEqual((found.kind, found.step, found.region),
                         ("unfit", "wiring", "Waste"))
        self.assertEqual((found.record.capability, found.record.method),
                         ("flux_schedule", "profile"))
        self.assertEqual(found.field[1:], ("neutron_flux", "Waste", "max"))

    def test_the_resolvers_own_producer_is_set_aside(self):
        study, spec, _view = with_field_goal("03_repository", "neutron_flux",
                                             "Waste")
        adopted = [(d.capability, d.method) for d in study.domains
                   if "Waste" in d.where and not d.kept()]
        self.assertIn(("neutronics", "monte_carlo"), adopted)
        self.assertNotIn(("flux_schedule", "profile"), adopted)
        self.assertTrue(any("flux_schedule.profile was set aside in Waste" in n
                            and "as a field" in n for n in study.notes))
        self.assertTrue(g4compile.compile_study(study, spec).wired())
        self.assertEqual(field_questions(study), [])

    def test_resolving_twice_is_resolving_once(self):
        for name, quantity, body in (("03_repository", "neutron_flux", "Waste"),
                                     ("02_fusion", "temperature", "Armour")):
            study, _spec, view = with_field_goal(name, quantity, body)
            once = written(study)
            study.resolve(view)
            self.assertEqual(written(study), once, name)


class WhatIsLeftIsAQuestion(unittest.TestCase):

    def test_the_studys_own_choice_is_asked_about(self):
        # 02's temperature is the file's lumped heat: kept, and asked about,
        # naming the method that solves Armour through its thickness.
        study, spec, _view = with_field_goal("02_fusion", "temperature", "Armour")
        heat = [d for d in study.domains if d.capability == "heat"]
        self.assertEqual([(d.method, d.where) for d in heat], [("lumped", [])])
        asked = field_questions(study, "temperature", "Armour")
        self.assertEqual(len(asked), 1)
        self.assertTrue(asked[0].blocking)
        self.assertIn(("heat", "stack_1d"), [o[:2] for o in asked[0].options])
        self.assertIn("the study's own choice", asked[0].question)
        problems = g4compile.compile_study(study, spec).problems
        self.assertTrue(any("which is an open question of this study" in p
                            for p in problems), problems[:1])
        self.assertFalse(any("nothing in this study publishes temperature" in p
                             for p in problems))

    def test_nothing_adoptable_names_the_engine(self):
        # The tube built from its goal alone: the three stress methods the
        # catalogue has are one number each; what answers it as a field is
        # CalculiX, which a study states.
        study, _spec, _view = with_field_goal("tube_study", "stress_vm", "Tube",
                                              fresh=True)
        asked = field_questions(study, "stress_vm", "Tube")
        self.assertEqual(len(asked), 1)
        self.assertEqual(asked[0].options, [])
        self.assertIn("CalculiX", asked[0].question)
        others = [o for o in study.open if (o.quantity, o.where)
                  == ("stress_vm", "Tube") and o.kind != "field"]
        self.assertEqual(others, [], "the set-aside methods offered as answers")
        # Every method went: nothing is left to compute, and the refusal
        # names the question rather than "only described in the catalog".
        problems = g4compile.compile_study(study, study.spec()).problems
        self.assertTrue(any("stress_vm in Tube as a field, which is an open "
                            "question of this study" in p for p in problems),
                        problems)

    def test_a_save_and_a_reopen_give_it_back(self):
        study, _spec, view = with_field_goal("02_fusion", "temperature", "Armour")
        path = os.path.join(tempfile.mkdtemp(), "field.json")
        study.save(path)
        again = g4study.Study.load(path)
        read = [o.to_dict() for o in again.open]
        again.resolve(g4catalog.SystemView(again.spec()))
        self.assertEqual([o.to_dict() for o in again.open], read)
        self.assertTrue(field_questions(again, "temperature", "Armour")[0].stated)
        self.assertFalse(any("question went with it" in n for n in again.notes))

    def test_one_no_goal_asks_is_named_as_gone(self):
        study, _spec, _view = with_field_goal("02_fusion", "temperature", "Armour")
        path = os.path.join(tempfile.mkdtemp(), "field.json")
        study.save(path)
        again = g4study.Study.load(path)
        again.goals[-1].reduce = ""
        again.resolve(g4catalog.SystemView(again.spec()))
        self.assertEqual(field_questions(again), [])
        self.assertTrue(any(n.startswith("temperature in Armour was a question "
                                         "the file held, on a goal's number")
                            for n in again.notes))

    def test_a_field_already_there_asks_nothing(self):
        study, spec, _view = opened("28_coupled_pin")
        before = written(study)
        study.resolve(g4catalog.SystemView(spec))
        self.assertEqual(field_questions(study), [])
        self.assertEqual(written(study), before)


class MovementIsDecided(unittest.TestCase):
    """Gate's ruling on 6b's hand-over (6c): a goal on where a body is asks
    what moves it; the controller a movement needs is asked in turn."""

    def test_a_position_goal_asks_what_moves_the_body(self):
        study, _spec, view = opened("02_fusion")
        study.goals.append(g4study.Goal(ask="x", quantity="position",
                                        where=["Heatsink"]))
        study.resolve(view)
        adopted = [(d.capability, d.method) for d in study.domains if not d.kept()]
        self.assertEqual(adopted, [])
        asked = [o for o in study.open if o.quantity == "position"]
        self.assertEqual(len(asked), 1)
        self.assertEqual((asked[0].kind, asked[0].where, asked[0].blocking,
                          asked[0].provisional), ("choice", "Heatsink", True, ""))
        self.assertTrue(asked[0].question.startswith("What moves Heatsink?"))
        self.assertIn(("motion", "scheduled"), [o[:2] for o in asked[0].options])
        self.assertIsNone(g4compile.refusal(study, study.spec()))

    def test_the_controller_is_asked_naming_the_moved_body(self):
        study, _spec, view = opened("02_fusion")
        study.goals.append(g4study.Goal(ask="x", quantity="position",
                                        where=["Heatsink"]))
        study.resolve(view)
        next(o for o in study.open if o.quantity == "position").answer = \
            "motion/feedback"
        study.resolve(view)
        self.assertNotIn("control_loop", [d.capability for d in study.domains])
        asked = [o for o in study.open if o.quantity == "control_signal"]
        self.assertEqual(len(asked), 1)
        self.assertTrue(asked[0].blocking)
        self.assertIn("the movement of Heatsink", asked[0].question)
        asked[0].answer = "control_loop/pid"
        study.resolve(view)
        self.assertIn(("control_loop", "pid"),
                      [(d.capability, d.method) for d in study.domains])

    def test_a_stated_movement_is_kept(self):
        # 01's rod moves on a schedule the file states: nothing is asked.
        study, spec, view = opened("01_msr")
        study.resolve(view)
        once = written(study)
        study.resolve(view)
        self.assertEqual(written(study), once)
        self.assertIn(("motion", "scheduled", ["Rod"]),
                      [(d.capability, d.method, d.where) for d in study.domains])
        self.assertFalse(any(o.quantity in ("position", "control_signal")
                             for o in study.open))

    # Two defects older than the stage, among the goals a person could add
    # (Gate's placement on M1): neither brought a PID, so M1b's count missed
    # them.

    def test_a_stated_schedule_is_not_stretched_onto_another_body(self):
        # On 22a420b a position goal on 01's Core was answered by extending
        # the Rod's stated schedule to Core - a stated thing read for another
        # body, with only a note. Now Core's movement is asked, and the Rod's
        # schedule stays the Rod's.
        for body in ("Core", "Vessel", "Jacket"):
            study, _spec, view = opened("01_msr")
            study.goals.append(g4study.Goal(ask="x", quantity="position",
                                            where=[body]))
            study.resolve(view)
            scheduled = [d for d in study.domains if d.capability == "motion"]
            self.assertEqual([(d.method, d.where) for d in scheduled],
                             [("scheduled", ["Rod"])], body)
            asked = [o for o in study.open if (o.quantity, o.where) == ("position", body)]
            self.assertEqual(len(asked), 1, body)
            self.assertTrue(asked[0].question.startswith(f"What moves {body}?"), body)

    def test_a_movement_does_not_arrive_without_its_controller(self):
        # On 22a420b couette's position goal adopted a movement driven by a
        # controller and no controller at all. Now nothing is adopted until
        # the movement is chosen.
        for quantity in ("position", "position_demand"):
            study, _spec, view = opened("couette_study")
            study.goals.append(g4study.Goal(ask="x", quantity=quantity,
                                            where=["Body"]))
            study.resolve(view)
            self.assertFalse([d for d in study.domains if not d.kept()
                              and d.capability in ("motion", "control_loop")],
                             quantity)
            asked = [o for o in study.open if (o.quantity, o.where) == (quantity, "Body")]
            self.assertEqual(len(asked), 1, quantity)
            self.assertTrue(asked[0].blocking, quantity)


if __name__ == "__main__":
    program = unittest.main(exit=False, verbosity=1)
    if program.result.wasSuccessful():
        print("\nA GOAL ON A FIELD REACHES WHAT CAN ANSWER IT, OR ASKS")
    sys.exit(0 if program.result.wasSuccessful() else 1)
