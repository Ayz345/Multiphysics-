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
file are refused there; a go-back reaching that step seemed to mend 10 - and
review 1 found all ten were one mend that answers nothing (a transport
adopted with no model, F2). The rest are the study's own choice, or nothing
the resolver may adopt answers them as a field. So:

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
import glob
import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4blocks             # noqa: E402
import g4catalog            # noqa: E402
import g4compile            # noqa: E402
import g4engine             # noqa: E402
import g4native             # noqa: E402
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


def sizing_with_goal(body="T1"):
    """24's farm, which answers no temperature, asked for sizing, and a goal
    on the largest temperature in `body`: heat is the resolver's own there,
    adopted in this resolve (the sweep's built/sizing_study.json)."""
    with open(study_file("24_uncertainty_farm"), encoding="utf-8") as handle:
        data = json.load(handle)
    data.setdefault("study", {})["rigor"] = "sizing"
    path = os.path.join(tempfile.mkdtemp(), "sizing_study.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle)
    study = g4study.Study.load(path)
    spec = study.spec()
    view = g4catalog.SystemView(spec)
    study.goals.append(g4study.Goal(ask=f"max temperature in {body}",
                                    quantity="temperature", where=[body],
                                    reduce="max"))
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
        # A study sized at screening answers T1's temperature, which nothing
        # else in 24's farm asks for, with one temperature a body. A goal on
        # its largest value sets that aside there for the profile of the
        # next method - and the study is ready to run, not only sound.
        study, spec, _view = sizing_with_goal()
        heat = [(d.method, d.where) for d in study.domains
                if d.capability == "heat"]
        self.assertIn(("stack_1d", ["T1"]), heat)
        self.assertTrue(any("heat.lumped was set aside in T1" in n
                            and "as a field" in n for n in study.notes))
        self.assertEqual(field_questions(study), [])
        self.assertTrue(g4compile.compile_study(study, spec).ready())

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
        self.assertIn("it comes from Temperature - One temperature per body, "
                      "conduction across contacts as one number",
                      asked[0].question)
        problems = g4compile.compile_study(study, spec).problems
        self.assertTrue(any("which is an open question of this study" in p
                            for p in problems), problems[:1])
        self.assertFalse(any("nothing in this study publishes temperature" in p
                             for p in problems))

    def test_nothing_adoptable_names_the_engine(self):
        # The tube built from its goal alone: the three stress methods the
        # catalogue has are one number each; what answers it as a field is
        # CalculiX, which a study states with a connection. Nothing takes
        # the resolver's pick's place, so it stays and is named as such -
        # not set aside for another that answers no better (review 1, F2).
        study, _spec, _view = with_field_goal("tube_study", "stress_vm", "Tube",
                                              fresh=True)
        asked = field_questions(study, "stress_vm", "Tube")
        self.assertEqual(len(asked), 1)
        self.assertEqual(asked[0].options, [])
        self.assertIn("CalculiX - stress and heat on a reference mesh, with a "
                      "connection whose deck and outputs name the body's "
                      "element set", asked[0].question)
        self.assertIn("Stress from the temperature profile itself as one "
                      "number", asked[0].question)
        self.assertFalse([n for n in study.notes if "was set aside" in n])
        self.assertIn(("thermal_stress", "gradient_1d", ["Tube"]),
                      [(d.capability, d.method, d.where) for d in study.domains])
        problems = g4compile.compile_study(study, study.spec()).problems
        self.assertTrue(any("the largest value of stress_vm in Tube, which is "
                            "an open question of this study" in p
                            for p in problems), problems)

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


class WhatReviewOneFound(unittest.TestCase):
    """
    Review 1 of milestone 1 (problems_stage7.md, F1-F6): what "wired" and
    "mended" came to when they were run, and the words around them. Each
    fails on 9f14f3b; none needs a solver.
    """

    # F1 - an engine's port that no call fills is no field.

    def test_an_engine_answering_one_number_is_asked_not_wired(self):
        # coupled_study's two engines are formulas, one number a body each.
        # On 9f14f3b a goal on the largest of either was wired to the
        # engine's profile port, which no call fills, and read 0.0.
        for quantity in ("heat_source", "temperature"):
            study, spec, _view = with_field_goal("coupled_study", quantity,
                                                 "Fuel")
            self.assertEqual(len(field_questions(study, quantity, "Fuel")), 1,
                             quantity)
            plan = g4compile.wiring(study, spec)
            self.assertNotIn((quantity, "Fuel", "max"), plan.reductions)

    def test_the_solvers_that_answer_one_number_are_asked(self):
        # The review's three 0.0s, and pincell's activity by the same port -
        # asked of the compile's wiring step, which starts no solver.
        for name, quantity, body in (
                ("decay_study", "activity", "Sample"),
                ("pincell_burn_study", "activity", "Fuel"),
                ("calphad_study", "melt_fraction", "Body"),
                ("meshfem_fem_study", "energy_balance", "Fuel")):
            study, spec, _view = with_field_goal(name, quantity, body)
            self.assertEqual(len(field_questions(study, quantity, body)), 1,
                             name)
            plan = g4compile.wiring(study, spec)
            self.assertNotIn((quantity, body, "max"), plan.reductions, name)

    def test_a_shape_that_is_sent_is_a_field(self):
        # The control: gradient_study's engines write shapes, and the goal
        # reads the one standing in for OpenFOAM's.
        study, spec, _view = with_field_goal("gradient_study", "temperature",
                                             "Fuel")
        self.assertEqual(field_questions(study), [])
        plan = g4compile.wiring(study, spec)
        self.assertEqual(g4compile._field_source(plan, "temperature", "Fuel"),
                         ("engine_cfd_per_step", "temperature.profile@Fuel",
                          "profile"))

    def test_a_bridge_says_what_a_call_sends_by_its_connection(self):
        meshfem = g4native.MeshedHeatAdapter("meshfem")
        self.assertTrue(meshfem.sends_profile("temperature", "Fuel"))
        self.assertFalse(meshfem.sends_profile("energy_balance", "Fuel"))

        def openmc(name):
            return g4native.OpenMCAdapter("openmc", {"config": os.path.join(
                ROOT, "examples", "engines", name + ".json")})
        loop = openmc("pin_loop")
        self.assertTrue(loop.sends_profile("neutron_flux", "Fuel"))
        self.assertFalse(loop.sends_profile("neutron_flux", "Clad"))
        self.assertTrue(loop.sends_mesh("heat_source", "Fuel"))
        self.assertFalse(loop.sends_mesh("neutron_flux", "Fuel"))
        # A depletion answers one number a body, however it is connected.
        self.assertEqual(openmc("decay").profile_outputs(), ())
        self.assertFalse(openmc("openmc").sends_profile("neutron_flux", "Body"))

    def test_a_field_missing_after_an_answer_is_refused_by_name(self):
        block = g4blocks.Reduction("r", {"how": "max", "rank": "profile",
                                         "quantity": "temperature",
                                         "region": "Fuel", "unit": "K"})
        block.configure()
        block.producer = SimpleNamespace(name="engine_x", answered=lambda: False)
        self.assertEqual(block.outputs(0.0, [], {"in": None}), {"out": 0.0})
        block.producer = SimpleNamespace(name="engine_x", answered=lambda: True)
        with self.assertRaises(g4system.SystemError) as caught:
            block.outputs(0.0, [], {"in": None})
        self.assertIn("engine_x has answered and sent no profile of "
                      "temperature in Fuel", str(caught.exception))

    def test_a_run_through_an_empty_port_stops_with_the_engines_name(self):
        # The compile of before, every engine port taken for a field: the
        # run stops at the engine's first answer, by name - it read 0.0.
        study, spec, view = opened("coupled_study")
        study.goals.append(g4study.Goal(ask="x", quantity="temperature",
                                        where=["Fuel"], reduce="max"))
        with patch.object(g4engine.EngineBlock, "sends_field",
                          lambda self, quantity, region, rank: True):
            study.resolve(view)
            plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.ready(), plan.problems + plan.unavailable)
        with self.assertRaises(g4system.SystemError) as caught:
            plan.run()
        self.assertIn("engine_cfd_per_step has answered and sent no profile "
                      "of temperature in Fuel", str(caught.exception))

    # F2 - the go-back mends only to what answers, and runs.

    def test_no_mend_to_a_transport_with_no_connection(self):
        # 03's neutron flux in Waste: on 9f14f3b the flux schedule was set
        # aside for a Monte Carlo transport brought with no model, "wired"
        # and unable to run. The schedule stays, and the question names the
        # transport with what its connection must name.
        study, spec, _view = with_field_goal("03_repository", "neutron_flux",
                                             "Waste")
        self.assertIn(("flux_schedule", "profile"),
                      [(d.capability, d.method) for d in study.domains])
        self.assertNotIn("neutronics", [d.capability for d in study.domains])
        self.assertEqual([u.engine for u in study.engine_uses
                          if u.engine == "openmc"], [])
        self.assertFalse([n for n in study.notes if "was set aside" in n])
        asked = field_questions(study, "neutron_flux", "Waste")
        self.assertEqual(len(asked), 1)
        self.assertEqual(asked[0].options, [])
        self.assertIn("OpenMC - reference-model neutron transport, with a "
                      "connection that names a profile tally or a mesh tally "
                      "of neutron_flux for the body", asked[0].question)
        self.assertTrue(any(r.field is not None and r.field[1:3]
                            == ("neutron_flux", "Waste")
                            for r in g4compile.wiring(study, spec).refused))

    def test_an_engine_nobody_connected_is_no_mend_whatever_it_declares(self):
        # With every port taken for a field, the transport would answer 03's
        # goal as the compile sees it; it is still not adopted, because its
        # connection names no model, and no method brings one.
        taken = patch.object(g4engine.EngineBlock, "sends_field",
                             lambda self, quantity, region, rank: True)
        with taken:
            study, _spec, _view = with_field_goal("03_repository",
                                                  "neutron_flux", "Waste")
        self.assertNotIn("neutronics", [d.capability for d in study.domains])
        # And the case is live: with the connection taken as complete too, it
        # is the mend of 9f14f3b.
        with taken, patch.object(g4native.NativeAdapter, "unstated",
                                 lambda self: []):
            study, _spec, _view = with_field_goal("03_repository",
                                                  "neutron_flux", "Waste")
        self.assertIn("neutronics", [d.capability for d in study.domains])

    def test_a_method_that_asks_an_input_first_is_named_not_offered(self):
        # 27's plate: its resistance in Wall is one number, and the method
        # that solves Wall along the current asks first how far it runs. On
        # 9f14f3b the go-back set the resistance aside for it all the same,
        # and the compile refused the input. Nothing is set aside now - and,
        # since the second review of milestone 1 (G1), it is not offered
        # either: given its input it answers the resistance as one number
        # too, so an option would lead back to the same question. It is said
        # beside them, as a method that asks first.
        study, _spec, _view = with_field_goal("27_converge_plate", "resistance",
                                              "Wall")
        self.assertFalse([n for n in study.notes if "was set aside" in n])
        asked = field_questions(study, "resistance", "Wall")
        self.assertEqual(len(asked), 1)
        self.assertEqual(asked[0].options, [])
        # The trial held the catalogue's own default for the input - 0 m,
        # which the method refuses - and no other value is invented: named,
        # with what it asks.
        self.assertIn("asks first: joule_heating.spatial_1d in Wall: a current "
                      "running along the body needs to know how far it runs. "
                      "State conductor_length. - whether it answers as a field "
                      "is asked once that is given", asked[0].question)

    def test_what_the_machine_lacks_is_said_when_a_set_aside_is_taken_back(self):
        # Milestone 1's second review, G2: the screening study's mend, with
        # every try holding heat.stack_1d answered as what this machine lacks
        # (planted, as Reviewer's R4). The set-aside is unproved and taken
        # back - and the resolve says what stopped it.
        real = g4compile.wiring

        def lacking(study, spec):
            plan = real(study, spec)
            if (any((d.capability, d.method) == ("heat", "stack_1d")
                    for d in study.domains) and not plan.refused):
                plan.refused.append(g4compile.Refusal(
                    "heat.stack_1d needs scikit-fem in the app Python "
                    "environment (planted)", unavailable=True, step="wiring"))
                plan.goals_reached = False
            return plan
        with patch.object(g4compile, "wiring", lacking):
            study, _spec, _view = sizing_with_goal()
        self.assertIn(("lumped", ["T1"]),
                      [(d.method, d.where) for d in study.domains
                       if d.capability == "heat"])
        self.assertTrue(any(n.startswith("The go-back was not asked past this: "
                                         "heat.stack_1d needs scikit-fem")
                            for n in study.notes), study.notes)
        self.assertFalse([n for n in study.notes if "was set aside" in n])
        # and the question says it too (Gate's placement)
        asked = field_questions(study, "temperature", "T1")
        self.assertEqual(len(asked), 1)
        self.assertIn("could not be tried here: heat.stack_1d needs scikit-fem",
                      asked[0].question)

    def test_a_key_the_use_states_is_not_missing(self):
        # Gate on placement 2 (6b's B1): tube_bank's connection file names no
        # `boundary`, and its study's engine use states it - the use is read,
        # not the file alone.
        path = os.path.join(ROOT, "examples", "engines", "tube_bank_meshfem.json")
        self.assertEqual(g4native.MeshedHeatAdapter(
            "meshfem", {"config": path}).unstated(), ["boundary"])
        study, spec, _view = opened("tube_bank_study")
        plan = g4compile.wiring(study, spec)
        blocks = [b for b in plan.engines.values()
                  if isinstance(b.adapter, g4native.MeshedHeatAdapter)]
        self.assertTrue(blocks)
        self.assertEqual([b.adapter.unstated() for b in blocks],
                         [[] for _b in blocks])

    def test_a_connection_lacking_what_it_must_name_is_the_studys_input(self):
        # Gate's placement into milestone 2: what a connection must name and
        # does not is refused at the wiring step as the study's input - by
        # kind, traced to the method that brought the engine - and not filed
        # among what this machine lacks. Before, "openmc connection is missing
        # model" was an Unavailable, and the plan "wired".
        study, spec, view = opened("03_repository")
        study.open.append(g4study.Open(quantity="neutron_flux", where="Waste",
                                       blocking=False, kind="choice",
                                       answer="neutronics/monte_carlo"))
        study.resolve(view)
        self.assertIn("openmc", [u.engine for u in study.engine_uses])
        plan = g4compile.wiring(study, spec)
        asked = [r for r in plan.refused if r.kind == "input"
                 and "its connection names no model, regions, source_rate"
                 in r.words]
        self.assertEqual(len(asked), 1, [r.words for r in plan.refused])
        self.assertEqual(asked[0].step, "wiring")
        self.assertEqual((asked[0].record.capability, asked[0].record.method),
                         ("neutronics", "monte_carlo"))
        full = g4compile.compile_study(study, spec)
        self.assertFalse(full.wired())
        self.assertEqual(sum(p == asked[0].words for p in full.problems), 1)
        self.assertFalse([u for u in full.unavailable if "missing model" in u])

    def test_what_a_connection_lacks_is_read_off_it(self):
        self.assertEqual(g4native.OpenMCAdapter("openmc", {}).unstated(),
                         ["model", "regions", "source_rate"])
        connected = g4native.OpenMCAdapter("openmc", {"config": os.path.join(
            ROOT, "examples", "engines", "openmc.json")})
        self.assertEqual(connected.unstated(), [])
        self.assertEqual(g4engine.AnalyticAdapter("formula").unstated(), [])

    # F3 - an engine is named only where it can answer as a field.

    def test_the_question_names_no_engine_for_a_number_only(self):
        study, _spec, _view = with_field_goal("03_repository", "activity",
                                              "Waste")
        asked = field_questions(study, "activity", "Waste")
        self.assertEqual(len(asked), 1)
        self.assertNotIn("OpenMC", asked[0].question)
        self.assertIn("no engine the catalogue has answers it as a field",
                      asked[0].question)

    def test_each_bridge_answers_as_a_field_only_what_it_declares(self):
        for key, bridge in g4native.NATIVE.items():
            self.assertLessEqual(set(bridge.FIELD_WHEN), set(bridge.PRODUCES),
                                 key)
        # And every shipped connection's fields - on a mesh, or as shapes -
        # are among what its bridge declares it can answer as one.
        looked = 0
        paths = (sorted(glob.glob(os.path.join(ROOT, "examples", "engines",
                                               "*study*.json")))
                 + sorted(glob.glob(os.path.join(ROOT, "studies", "*.json"))))
        for path in paths:
            study = g4study.Study.load(path)
            plan = g4compile.wiring(study, study.spec())
            for block in plan.engines.values():
                adapter = block.adapter
                if not isinstance(adapter, g4native.NativeAdapter):
                    continue
                looked += 1
                sent = set(adapter.mesh_outputs()) | set(adapter.profile_outputs())
                self.assertLessEqual(sent, set(type(adapter).FIELD_WHEN),
                                     os.path.basename(path))
        self.assertGreater(looked, 10)

    # F4 - a rule on one number for the model is refused at the goal.

    def test_a_rule_on_one_number_for_the_model_is_refused_at_the_goal(self):
        study, spec, view = opened("28_coupled_pin")
        study.goals.append(g4study.Goal(ask="x", quantity="k_eff", where=[],
                                        reduce="max"))
        study.resolve(view)
        self.assertEqual(field_questions(study), [])
        refused = g4compile.wiring(study, spec).refused
        self.assertTrue(any("k_eff is one number for the whole model" in r.words
                            for r in refused), [r.words for r in refused])
        self.assertTrue(all(r.field is None for r in refused))

    # F6 - a refusal before the goals says the field question waits.

    def test_a_refusal_before_the_goals_says_the_field_waits(self):
        study, _spec, view = opened("02_fusion")
        study.goals.append(g4study.Goal(ask="x", quantity="temperature",
                                        where=["Armour"], reduce="max"))
        study.goals.append(g4study.Goal(ask="y", quantity="position",
                                        where=["Heatsink"]))
        study.resolve(view)
        for quantity, answer in (("position", "motion/feedback"),
                                 ("control_signal", "control_loop/pid")):
            next(o for o in study.open if o.quantity == quantity).answer = answer
            study.resolve(view)
        waiting = [n for n in study.notes if "is not asked yet" in n]
        self.assertEqual(len(waiting), 1)
        self.assertIn("goals' numbers of temperature", waiting[0])
        self.assertIn("state setpoint", waiting[0])
        self.assertEqual(field_questions(study), [])
        # Given, the question is asked and the note goes.
        for domain in study.domains:
            if domain.capability == "control_loop":
                domain.params["setpoint"] = 1000.0
                domain.pinned = True
        study.resolve(view)
        self.assertFalse([n for n in study.notes if "is not asked yet" in n])
        self.assertEqual(len(field_questions(study, "temperature", "Armour")), 1)

class AnAnswerOnAFieldQuestionStaysOnIt(unittest.TestCase):
    """N2, found from outside the review rounds by the LLM session at abb8cd5,
    with no autofill involved (stage 7, milestone 3). An answer stated on a
    field question - a file or a script can store one; the interview's page
    offers none - was matched by (quantity, where) without its kind. The
    walk honoured the field question's "none" as the choice "nothing
    produces temperature in Slab": a new choice question appeared holding it,
    and every method that computed the temperature went. An answer on a field
    question answers nothing; it is kept on the question it was stated on,
    and said."""

    def slab(self):
        shipped = g4study.Study.load(study_file("slab_too_hot_study"))
        view = g4catalog.SystemView(shipped.spec())
        study = g4study.Study("n2")
        study.goals = [g4study.Goal("hottest on x+", "temperature", ["Slab"],
                                    reduce="max(x+)", id="g1")]
        study.resolve(view)
        return study, view

    def test_a_none_on_a_field_question_removes_nothing_and_moves_nowhere(self):
        study, view = self.slab()
        before = [(d.capability, d.method, d.where) for d in study.domains]
        question = next(o for o in study.open if o.kind == "field")
        question.answer = "none"
        study.resolve(view)
        self.assertEqual([(d.capability, d.method, d.where) for d in study.domains],
                         before)
        self.assertEqual([o.kind for o in study.open
                          if (o.quantity, o.where) == ("temperature", "Slab")],
                         ["field"])
        field = next(o for o in study.open if o.kind == "field")
        self.assertTrue(field.blocking)
        self.assertEqual(field.answer, "none")
        self.assertFalse(field.answered())
        self.assertTrue(any("the answer 'none' stated on its field question is "
                            "kept as stated and answers nothing" in n
                            for n in study.notes), study.notes)

    def test_a_saved_file_with_it_reads_as_it_resolves_twice(self):
        study, view = self.slab()
        next(o for o in study.open if o.kind == "field").answer = "none"
        study.resolve(view)
        saved = json.loads(json.dumps(study.to_dict()))
        reopened = g4study.Study.from_dict(saved)
        read = reopened.to_dict()
        reopened.resolve(view)
        once = reopened.to_dict()
        reopened.resolve(view)
        self.assertEqual(read, saved)
        self.assertEqual(once, read)
        self.assertEqual(reopened.to_dict(), once)
        # and what it reads as is the study it was: its methods, and the
        # answer on the field question it was stated on
        self.assertEqual([(d["capability"], d["method"]) for d in saved["domains"]],
                         [("heat", "stack_1d"), ("heat_load", "profile")])
        self.assertEqual([(o["kind"], o["answer"]) for o in saved["open"]
                          if (o["quantity"], o["where"]) == ("temperature", "Slab")],
                         [("field", "none")])

    def test_a_number_on_a_field_question_feeds_no_port(self):
        # A number on a field question is no stated value: it does not take
        # the temperature from the methods that compute it, and the compiler
        # wires no constant from it - the goal is still asked.
        study, view = self.slab()
        before = [(d.capability, d.method, d.where) for d in study.domains]
        next(o for o in study.open if o.kind == "field").answer = 1200.0
        study.resolve(view)
        self.assertEqual([(d.capability, d.method, d.where) for d in study.domains],
                         before)
        self.assertEqual([(o.kind, o.answer) for o in study.open
                          if (o.quantity, o.where) == ("temperature", "Slab")],
                         [("field", 1200.0)])
        plan = g4compile.compile_study(study, study.spec())
        self.assertFalse(plan.ready())
        self.assertTrue(any("temperature" in p and "Slab" in p for p in plan.problems),
                        plan.problems[:3])
        # g4compile's stated values: no constant wired from it into the port
        self.assertNotIn("stated_temperature_Slab", plan.model.blocks)

    def test_missing_still_lists_it_and_it_blocks(self):
        study, view = self.slab()
        next(o for o in study.open if o.kind == "field").answer = "none"
        study.resolve(view)
        field = next(o for o in study.open if o.kind == "field")
        listed = [m for m in study.missing() if m["text"] == field.question]
        self.assertEqual(len(listed), 1)
        self.assertTrue(listed[0]["blocking"])

    def test_a_choice_of_none_beside_a_field_goal_on_the_same_key_both_stand(self):
        # The other direction, two of a thing: a choice "none" for what sets
        # the temperature in Slab - which a choice answers - and a goal on its
        # field. The choice is honoured (nothing computes the temperature
        # there), and the field question stands beside it, blocking. (It holds
        # on abb8cd5 too: there a choice was always answered by its value.)
        study, view = self.slab()
        study.open.append(g4study.Open(question="What sets the temperature in Slab?",
                                       quantity="temperature", where="Slab",
                                       blocking=False, kind="choice", answer="none"))
        study.resolve(view)
        on_key = [(o.kind, o.answer, o.blocking) for o in study.open
                  if (o.quantity, o.where) == ("temperature", "Slab")]
        self.assertIn(("choice", "none", False), on_key)
        self.assertIn(("field", None, True), on_key)
        self.assertFalse([d for d in study.domains if d.capability == "heat"])

    def test_where_the_kept_answer_goes_is_said(self):
        # (i) asked again for the same goal: kept on it, and the note says so
        # at every resolve, the same note - and no other study has it.
        study, view = self.slab()
        next(o for o in study.open if o.kind == "field").answer = "none"
        study.resolve(view)
        first = list(study.notes)
        study.resolve(view)
        self.assertEqual(study.notes, first)
        kept = [n for n in first if "kept as stated and answers nothing" in n]
        self.assertEqual(len(kept), 1)
        fresh, _view = self.slab()
        self.assertFalse([n for n in fresh.notes if "answers nothing" in n])
        # (iii) the same key asked for another goal: carried by its key, and
        # said to have been stated when another goal asked it
        study.goals = [g4study.Goal("coolest on x+", "temperature", ["Slab"],
                                    reduce="min(x+)", id="g2")]
        study.resolve(view)
        field = next(o for o in study.open if o.kind == "field")
        self.assertEqual(field.answer, "none")
        self.assertTrue(any("stated when another goal asked the question" in n
                            for n in study.notes), study.notes)
        # (ii) not asked any more: below, both ways it can stop being asked.

    def gone(self, edit):
        """A saved file holding "none" on its field question, reopened, and
        `edit` made so that nothing asks the question - beside the same edit
        on the study that never held the answer."""
        study, view = self.slab()
        never = g4study.Study.from_dict(json.loads(json.dumps(study.to_dict())))
        next(o for o in study.open if o.kind == "field").answer = "none"
        study.resolve(view)
        held = g4study.Study.from_dict(json.loads(json.dumps(study.to_dict())))
        for each in (held, never):
            edit(each)
            each.resolve(view)
        return held, never, view

    def assert_it_went_named(self, held, never, view):
        # the question went, and the note names it and its answer
        self.assertFalse([o for o in held.open if o.kind == "field"])
        going = [n for n in held.notes if n.startswith("temperature in Slab")
                 and "with the answer 'none' stated on it" in n]
        self.assertEqual(len(going), 1, held.notes)
        # the answer is on no other question afterwards
        self.assertFalse([o for o in held.open if o.answer == "none"])
        # its going changed nothing else: the study is the one that never held it
        self.assertEqual([d.to_dict() for d in held.domains],
                         [d.to_dict() for d in never.domains])
        self.assertEqual([o.to_dict() for o in held.open],
                         [o.to_dict() for o in never.open])
        # and a second resolve says nothing more and changes nothing
        once = held.to_dict()
        held.resolve(view)
        self.assertEqual(held.to_dict(), once)
        self.assertFalse([n for n in held.notes if "'none'" in n], held.notes)

    def test_when_the_goal_goes_the_answer_goes_with_its_question_named(self):
        def without_the_goal(study):
            study.goals = []
        self.assert_it_went_named(*self.gone(without_the_goal))

    def test_when_something_publishes_the_field_it_goes_named(self):
        # the shipped slab study's own engine, which meshes the slab and
        # publishes its temperature as a field: the question is answered by a
        # method, so nothing asks it, and the answer stated on it goes
        shipped = g4study.Study.load(study_file("slab_too_hot_study"))

        def with_the_engine(study):
            # the shipped study's own methods in place of the resolver's
            saved = json.loads(json.dumps(shipped.to_dict()))
            study.domains = [g4study.Domain.from_dict(d) for d in saved["domains"]]
            study.engine_uses = [g4study.EngineUse.from_dict(d)
                                 for d in saved["engines"]]
        self.assert_it_went_named(*self.gone(with_the_engine))


class NoShippedFileHoldsAnAnswerOnAFieldQuestion(unittest.TestCase):
    """Gate's C-b, a standing check: a file holding an answer on a field
    question nothing asks does not reopen as saved - the answer goes, named,
    at its first resolve - and the sweep has no row that says so. So no study
    or example shipped holds one; the day one does, this fails until someone
    has read it (stage 7, milestone 3; N2)."""

    @staticmethod
    def answered_fields(document):
        return [(o.get("quantity"), o.get("where"), o.get("answer"))
                for o in document.get("open") or []
                if o.get("kind") == "field" and o.get("answer") is not None]

    def test_no_shipped_study_or_example_holds_one(self):
        found, read = [], 0
        for path in sorted(glob.glob(os.path.join(ROOT, "studies", "*.json"))
                           + glob.glob(os.path.join(ROOT, "examples", "*.json"))
                           + glob.glob(os.path.join(ROOT, "examples", "*", "*.json"))):
            with open(path, encoding="utf-8") as handle:
                document = json.load(handle)
            if not isinstance(document, dict) or document.get("format") != "g4study":
                continue
            read += 1
            found += [(os.path.relpath(path, ROOT),) + hit
                      for hit in self.answered_fields(document)]
        self.assertGreaterEqual(read, 51)
        self.assertEqual(found, [])

    def test_a_planted_one_is_found(self):
        planted = {"format": "g4study", "open": [
            {"kind": "choice", "quantity": "heat_source", "where": "Slab", "answer": "none"},
            {"kind": "field", "quantity": "temperature", "where": "Slab", "answer": "none"}]}
        self.assertEqual(self.answered_fields(planted), [("temperature", "Slab", "none")])


class AValueByItsKeyReachesOnlyAQuestionAValueAnswers(unittest.TestCase):
    """Milestone 3's review, K2: two readers N2 left matching an answer by
    (quantity, where) without its kind. Vary's `open.<quantity>.<where>`
    wrote a number onto a field question, said it had set something, and read
    it back as the study's own level; the sweep's `owner_of` credited a number
    on a field question as a stated quantity. Both now go through N2's one
    rule, `Open.ANSWERED_BY_A_VALUE`."""

    def slab(self):
        return AnAnswerOnAFieldQuestionStaysOnIt.slab(self)

    def test_vary_refuses_a_key_held_only_by_a_field_question_by_name(self):
        import g4studytypes
        study, _view = self.slab()
        self.assertEqual([o.kind for o in study.open
                          if (o.quantity, o.where) == ("temperature", "Slab")],
                         ["field"])
        with self.assertRaises(g4studytypes.AssignmentError) as said:
            g4studytypes.apply_assignment(study, "open.temperature.Slab", 300.0)
        self.assertIn("open.temperature.Slab", str(said.exception))
        self.assertIn("'field'", str(said.exception))
        self.assertEqual([o.answer for o in study.open if o.kind == "field"], [None])
        self.assertIsNone(g4studytypes.read_assignment(study, "open.temperature.Slab"))

    def test_read_assignment_does_not_read_a_number_on_a_field_question(self):
        import g4studytypes
        study, _view = self.slab()
        next(o for o in study.open if o.kind == "field").answer = 300.0
        self.assertIsNone(g4studytypes.read_assignment(study, "open.temperature.Slab"))

    def test_a_choice_beside_a_field_question_on_one_key_takes_it_either_order(self):
        import g4studytypes
        for choice_first in (False, True):
            study, _view = self.slab()
            choice = g4study.Open(question="What sets the temperature in Slab?",
                                  quantity="temperature", where="Slab",
                                  blocking=False, kind="choice")
            if choice_first:
                study.open.insert(0, choice)
            else:
                study.open.append(choice)
            self.assertTrue(g4studytypes.apply_assignment(
                study, "open.temperature.Slab", "none"))
            self.assertEqual(choice.answer, "none")
            self.assertEqual([o.answer for o in study.open if o.kind == "field"], [None])
            self.assertEqual(g4studytypes.read_assignment(
                study, "open.temperature.Slab"), "none")

    def test_a_state_question_still_takes_its_number(self):
        import g4studytypes
        study = g4study.Study("k2")
        study.open = [g4study.Open(question="What is the temperature in Slab?",
                                   quantity="temperature", where="Slab")]
        self.assertTrue(g4studytypes.apply_assignment(study, "open.temperature.Slab", 300.0))
        self.assertEqual(g4studytypes.read_assignment(study, "open.temperature.Slab"), 300.0)

    def test_the_sweep_credits_no_number_on_a_field_question(self):
        import reopen_sweep
        study, view = self.slab()
        next(o for o in study.open if o.kind == "field").answer = 300.0
        study.domains = []
        self.assertEqual(reopen_sweep.owner_of(study, "temperature", "Slab", view), "")
        # and on a state question the same number is the quantity's owner
        study.open = [g4study.Open(question="What is the temperature in Slab?",
                                   quantity="temperature", where="Slab", answer=300.0)]
        self.assertEqual(reopen_sweep.owner_of(study, "temperature", "Slab", view),
                         "stated:temperature")


class EveryKindOfQuestionIsClassed(unittest.TestCase):
    """Gate's C-a: the kinds a stated value answers are named in one place on
    `Open`, and a kind in the source that neither of its tuples names is
    found - a new kind is not answered by a value until someone classes it."""

    @staticmethod
    def kinds_in(source):
        """Every literal kind an `Open` is made with, or set to, in `source`."""
        found = set()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
                if name == "Open":
                    found |= {k.value.value for k in node.keywords
                              if k.arg == "kind" and isinstance(k.value, ast.Constant)}
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if (isinstance(target, ast.Attribute) and target.attr == "kind"
                            and isinstance(getattr(target, "value", None), ast.Name)
                            and target.value.id in ("hole", "record", "question")
                            and isinstance(node.value, ast.Constant)):
                        found.add(node.value.value)
        return found

    def test_every_kind_in_the_source_is_classed(self):
        classed = set(g4study.Open.ANSWERED_BY_A_VALUE) | set(g4study.Open.NOT_ANSWERED_BY_A_VALUE)
        seen = set()
        for path in glob.glob(os.path.join(ROOT, "g4*.py")):
            with open(path, encoding="utf-8") as handle:
                seen |= self.kinds_in(handle.read())
        # and the kind a question is made with when none is said
        import inspect
        seen.add(inspect.signature(g4study.Open).parameters["kind"].default)
        self.assertTrue({"state", "choice", "field"} <= seen, seen)
        self.assertEqual(seen - classed, set())

    def test_a_planted_kind_is_found(self):
        planted = 'g4study.Open(question="q", kind="decision")\nhole.kind = "verdict"\n'
        found = self.kinds_in(planted)
        classed = set(g4study.Open.ANSWERED_BY_A_VALUE) | set(g4study.Open.NOT_ANSWERED_BY_A_VALUE)
        self.assertEqual(found - classed, {"decision", "verdict"})
        self.assertFalse(g4study.Open(kind="decision", answer="x").answered())


if __name__ == "__main__":
    program = unittest.main(exit=False, verbosity=1)
    if program.result.wasSuccessful():
        print("\nA GOAL ON A FIELD REACHES WHAT CAN ANSWER IT, OR ASKS")
    sys.exit(0 if program.result.wasSuccessful() else 1)
