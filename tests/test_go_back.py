"""
What the resolver adopts, the compiler takes (stage 6b, milestone 1).

The recommender picks a method before the study is finished, and whether the
method can mean anything depends on the finished study: a gradient stress
needs its body solved as a profile, which nothing halfway through the walk can
know. Stage 5d measured the result - after one ordinary edit, a goal added to
a reopened study, the resolver's own pick was refused by the compiler, in
fifteen measured cases - and could not mend it by asking a method's own check
mid-walk, which refuses what the finished resolve compiles.

So the resolver walks a copy, asks the compiler's own model step of what it
adopted - `g4compile.refusal`, the same `_model_step` every compile runs
first: every domain claimed and asked its own check, no engine built, nothing
meshed - and goes back on a method of its own choosing that the step refuses
as unfit for a body (`g4system.Unfit`), setting it aside in that body alone
and walking again. Then it walks the study itself once. What a refusal is, is
said where it is raised, never read from its words: one that asks for an
input nobody gave (`g4system.NeedsInput`) is the user's to answer; so is one
of what the file or the user chose, in the bodies they chose it for; and what
the machine lacks is never gone back from. The first review of this milestone
(problems_stage6b.md, N2 to N5) found the line drawn by phase instead, and set
aside in every body of a domain; the tests that say so fail on 8029392.
`reopen_sweep.py` asks the same of every shipped file.

No solver, no display.
"""

import builtins
import json
import os
import subprocess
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
import g4domain             # noqa: E402
import g4mech               # noqa: E402
import g4study              # noqa: E402
import g4volmesh            # noqa: E402
from g4system import SystemError, Unavailable, Unfit  # noqa: E402

GRADIENT = ("thermal_stress", "gradient_1d")
STRESS_METHODS = (g4mech.ThermalStressFree, g4mech.ThermalStressConstrained,
                  g4mech.ThermalStressGradient)


def study_file(name):
    folder = "studies" if name[:2].isdigit() else os.path.join("examples", "engines")
    return os.path.join(ROOT, folder, name + ".json")


def loaded(name):
    path = name if os.path.isabs(name) else study_file(name)
    study = g4study.Study.load(path)
    spec = study.spec()
    return study, spec, g4catalog.SystemView(spec)


def add_goal(study, quantity, where):
    study.goals.append(g4study.Goal(ask=f"{quantity} in {where}",
                                    quantity=quantity, where=[where]))


def with_goal(name, quantity, where):
    """A shipped study with a goal added the way the app adds one, resolved."""
    study, spec, view = loaded(name)
    add_goal(study, quantity, where)
    study.resolve(view)
    return study, spec, view


def cleared(study):
    for key in ("domains", "engine_uses", "couplings", "open"):
        setattr(study, key, [])
    return study


def stress(study):
    return [(d.capability, d.method, list(d.where)) for d in study.domains
            if d.capability == "thermal_stress"]


def set_aside(study):
    return [note for note in study.notes if "was set aside" in note]


def refused_everywhere(message=None):
    """Every thermal-stress method refuses as unfit, in its own check."""
    def check(self, model):
        region = next(iter(self.regions(model)), None)
        raise Unfit(message or f"{self.ID}: refused by this test",
                    region=region.name if region is not None else None)
    return [patch.object(cls, "check", check) for cls in STRESS_METHODS]


def rod(folder, stress=()):
    """The fuel rod example with its cladding solved as one temperature
    (heat.lumped) and the fuel still a profile, and `stress` - [(method,
    bodies)] - stated as the file's own: Reviewer's probe N2's rod
    (tests/repro_stage6b.py). A structure to resolve and compile; its heat
    has nowhere to leave, so nothing here runs it."""
    with open(study_file("fuelrod_study"), encoding="utf-8") as handle:
        data = json.load(handle)
    for entry in data["domains"]:
        if entry.get("capability") == "heat" and entry.get("where") == ["Clad"]:
            entry["method"], entry["params"] = "lumped", {}
    for method, bodies in stress:
        data["domains"].append({
            "capability": "thermal_stress", "method": method,
            "where": list(bodies), "params": {}, "why": "stated by the test",
            "pinned": False})
    path = os.path.join(folder, f"rod_{len(os.listdir(folder))}.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)
    return path


class RodCase(unittest.TestCase):

    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.folder = self._folder.name

    def tearDown(self):
        self._folder.cleanup()


class TheFifteenGoBack(RodCase):
    """The measured cases: a gradient stress recommended beside a body solved
    as one temperature - by a lumped heat model, by an engine, by a CAD part's
    mesh - and under a fatigue the user adds."""

    def test_a_stress_asked_of_a_lumped_body(self):
        study, spec, _view = with_goal("06_battery_runaway", "stress_vm", "CellA")
        self.assertEqual(stress(study),
                         [("thermal_stress", "constrained_1d", ["CellA"])])
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)
        notes = set_aside(study)
        self.assertEqual(len(notes), 1, study.notes)
        note = notes[0]
        self.assertTrue(note.startswith(
            "thermal_stress.gradient_1d was set aside in CellA, because the "
            "compiler refuses it: thermal_stress.gradient_1d in CellA:"), note)
        # The check's own words, and the other half of the refusal, named.
        self.assertIn("is solved as one temperature, which has no gradient", note)
        self.assertIn("Its temperature in CellA comes from", note)
        self.assertIn("In its place: thermal_stress.constrained_1d.", note)

    def test_a_stress_asked_of_a_body_an_engine_heats(self):
        study, spec, _view = with_goal("28_coupled_pin", "stress_vm", "Fuel")
        self.assertEqual(stress(study),
                         [("thermal_stress", "constrained_1d", ["Fuel"])])
        self.assertIsNone(g4compile.refusal(study, spec))
        (note,) = set_aside(study)
        self.assertIn("an engine's answer", note)

    def test_a_stress_asked_of_a_cad_part(self):
        study, spec, _view = with_goal("bracket_study", "stress_vm", "Bracket")
        self.assertEqual(stress(study),
                         [("thermal_stress", "constrained_1d", ["Bracket"])])
        self.assertIsNone(g4compile.refusal(study, spec))

    def test_the_stress_under_a_fatigue_the_user_adds(self):
        # 08's +phen: the user's fatigue is kept; the stress it needs is the
        # resolver's pick, and that is what goes back.
        study, spec, view = loaded("08_electrolyzer")
        cap = g4catalog.capability("fatigue")
        method = next(m for m in cap.methods if m.ready())
        study.domains.append(g4study.Domain(
            capability=cap.id, method=method.id, where=["Stack"],
            params={p.name: p.default for p in method.params},
            why="you asked for it", pinned=True))
        study.resolve(view)
        self.assertEqual(stress(study),
                         [("thermal_stress", "constrained_1d", ["Stack"])])
        self.assertIsNone(g4compile.refusal(study, spec))
        self.assertEqual(study.domain("fatigue").method, method.id)

    def test_a_refusal_whose_other_half_is_the_resolvers_names_both(self):
        # Gate, G1.5. Built from its goals, the rod's heat is the resolver's
        # too. No real check of a stack says it cannot fit a body, so this one
        # is told to, in the cladding: the stack goes back there, one
        # temperature takes its place, and under it the gradient stress goes
        # back too - its note naming the heat model as the resolver's other
        # choice. The fuel keeps both of its own.
        real = g4domain.HeatStack1D.check

        def check(self, model):
            real(self, model)
            if any(r.name == "Clad" for r in self.regions(model)):
                raise Unfit(f"{self.ID} in Clad: refused by this test",
                            region="Clad")
        study, spec, view = loaded(rod(self.folder))
        cleared(study)
        add_goal(study, "stress_vm", "Fuel")
        add_goal(study, "stress_vm", "Clad")
        with patch.object(g4domain.HeatStack1D, "check", check):
            study.resolve(view)
            self.assertIsNone(g4compile.refusal(study, spec))
        heat = sorted((d.method, d.where) for d in study.domains
                      if d.capability == "heat")
        self.assertEqual(heat, [("lumped", ["Clad"]), ("stack_1d", ["Fuel"])])
        self.assertEqual(sorted(stress(study)),
                         [("thermal_stress", "constrained_1d", ["Clad"]),
                          ("thermal_stress", "gradient_1d", ["Fuel"])])
        notes = set_aside(study)
        self.assertEqual([n.split(" was set aside")[0] for n in notes],
                         ["heat.stack_1d", "thermal_stress.gradient_1d"])
        self.assertIn("In its place: heat.lumped.", notes[0])
        self.assertIn("Its temperature in Clad comes from Temperature - One "
                      "temperature per body", notes[1])
        self.assertIn("which the resolver chose too", notes[1])


class WhatTheUserChoseStaysRefused(RodCase):
    """A choice the file states, the user pinned or the user answered is
    theirs, in the bodies they chose it for: refused there, it stays refused,
    and the compile says so."""

    def _with_stated_gradient(self, **marks):
        study, spec, view = loaded("06_battery_runaway")
        domain = g4study.Domain(capability="thermal_stress", method="gradient_1d",
                                where=["CellA"], **marks)
        if not marks:
            domain.stated = (domain.method, tuple(domain.where))
        study.domains.append(domain)
        study.resolve(view)
        return study, spec, domain

    def test_a_stated_gradient_stress_is_not_set_aside(self):
        study, spec, domain = self._with_stated_gradient()
        self.assertIn(domain, study.domains)
        self.assertEqual(domain.method, "gradient_1d")
        self.assertEqual(set_aside(study), [])
        found = g4compile.refusal(study, spec)
        self.assertIs(found.record, domain)
        self.assertIn("thermal_stress.gradient_1d in CellA", found.words)
        self.assertFalse(g4compile.compile_study(study, spec).wired())

    def test_a_pinned_one_neither(self):
        study, spec, domain = self._with_stated_gradient(pinned=True)
        self.assertEqual(stress(study),
                         [("thermal_stress", "gradient_1d", ["CellA"])])
        self.assertEqual(set_aside(study), [])
        self.assertIs(g4compile.refusal(study, spec).record, domain)

    def test_an_answered_choice_is_honoured_and_stays_refused(self):
        study, spec, view = loaded("06_battery_runaway")
        study.goals.append(g4study.Goal(ask="stress_vm in CellA",
                                        quantity="stress_vm", where=["CellA"]))
        study.open.append(g4study.Open(
            question="What produces stress_vm in CellA?", quantity="stress_vm",
            where="CellA", blocking=False, why="goal g9", kind="choice",
            answer="thermal_stress/gradient_1d"))
        study.resolve(view)
        self.assertEqual(stress(study),
                         [("thermal_stress", "gradient_1d", ["CellA"])])
        self.assertEqual(set_aside(study), [])
        self.assertIsNotNone(g4compile.refusal(study, spec))

    def test_a_gradient_the_file_states_on_both_bodies_stays_refused(self):
        study, spec, view = loaded(rod(self.folder,
                                       stress=[("gradient_1d", ["Fuel", "Clad"])]))
        add_goal(study, "stress_vm", "Clad")
        study.resolve(view)
        self.assertEqual(stress(study),
                         [("thermal_stress", "gradient_1d", ["Fuel", "Clad"])])
        self.assertEqual(set_aside(study), [])
        found = g4compile.refusal(study, spec)
        self.assertEqual((found.kind, found.region), ("unfit", "Clad"))
        self.assertTrue(found.record.kept())


def nested_mother(spec, body, others):
    """The mother where `body` and its only partner are a body and its own child, as the geometry places them (each
    volume's `mother`); None for any other pair."""
    if len(others) != 1:
        return None
    mothers = {v["name"]: v.get("mother") for v in (getattr(spec, "config", None) or {}).get("volumes", [])}
    other = others[0]
    if mothers.get(other) == body:
        return body
    if mothers.get(body) == other:
        return other
    return None


def partners(view, body):
    """The bodies `body` shares a face with, as the system states them -
    read as `ContactElastic1D.pairs` reads the model's: a face of some area."""
    out = set()
    for a, b, area, _distance in getattr(view, "interfaces", None) or []:
        if area > 0 and body in (a, b):
            out.add(b if a == body else a)
    return sorted(out)


class AContactAsksWhetherItFitsFirst(unittest.TestCase):
    """M1's second review, R1. A contact asked of a body it cannot press
    through - one solved as one temperature - asked first for the body's
    partner, an input nobody gave; a person who gave it then owned a method
    that could not fit, which the go-back rightly left theirs (Reviewer's Q1:
    56 of the 58 contact goals). It now asks each body it was asked for
    whether it can take a pressure at all before it asks for a partner - the
    gradient's order - so the resolver's own contact there is gone back from
    before anyone is asked anything. What a person states stays theirs: with
    its partner named or without, it is refused as unfit, and the refusal is
    their record's.

    Stage 6b's rule - ask the contact first - stands with one exception, in
    words (core finding F-7, GATE_CORE_F7_NOTES_RULING R-217): a partner the
    contact cannot fit, one the study as resolved solves as one temperature,
    is refused UNFIT by name, not asked. Read from the study, not listed."""

    # The goals that still ask for a partner, by name: bodies that can take a
    # pressure. 11_heart states only its electrophysiology; the heat a contact
    # needs is the resolver's, brought to the cell asked - and to the partner
    # too, once one is named and the study resolved again, as the app does
    # after an edit. The rod's fuel and cladding are stacks the file states.
    STILL_ASKED = {
        "11_heart.json": ["Cell1", "Cell2", "Cell3", "Cell4", "Cell5", "Cell6"],
        "fuelrod_study.json": ["Clad", "Fuel"],
        # stage 8, M2-14: each heat pipe and its own sodium pool
        "krusty_study.json": [f"HeatPipe{i}" for i in range(8)] + [f"Pool{i}" for i in range(8)],
        # stage 8, M3-6: the free run's study is KRUSTY's with the fuel's two MLI contacts stated - the same sixteen
        "krusty_free_run_study.json": [f"HeatPipe{i}" for i in range(8)] + [f"Pool{i}" for i in range(8)],
    }
    # Core finding F-7 (R-203): each of the six clamps meets the radial MLI radius to radius with their centres apart
    # along the axis, a contact found since; so a goal on a clamp asks for its partner, as any other does. The fuel and
    # the two MLI discs are tubes met across their ends, where contact.elastic_1d is not offered (R-212): asked nothing.
    for _krusty in ("krusty_study.json", "krusty_free_run_study.json"):
        STILL_ASKED[_krusty] = [f"Clamp{i}" for i in range(6)] + STILL_ASKED[_krusty]
    del _krusty
    # A clamp's partner, once a person names it, is the radial MLI, which the two MLI discs meet across its ends: it is
    # one temperature (heat.stack_1d is neither offered for it nor widened onto it, R-212), so it falls under the rule's
    # one exception (R-217) - the twelve rows the test below finds so, by the study, not by a list.

    @staticmethod
    def heat_method(study, body):
        """The heat method the study as resolved solves `body` with, as the compiler takes it: the first heat domain
        that holds it (one with no bodies named holds them all); None where none does."""
        for domain in study.domains:
            if domain.capability == "heat" and (not domain.where or body in domain.where):
                return domain.method
        return None

    def test_the_resolvers_contact_on_a_lumped_body_goes_back_unasked(self):
        study, spec, _view = with_goal("01_msr", "contact_pressure", "Core")
        self.assertEqual([d for d in study.domains if d.capability == "contact"],
                         [])
        (note,) = [n for n in study.notes if n.startswith("contact.")]
        self.assertTrue(note.startswith(
            "contact.elastic_1d was set aside in Core, because the compiler "
            "refuses it: contact.elastic_1d: Core is solved as one temperature, "
            "so it has no thickness"), note)
        self.assertIn("which the file states or the user chose", note)
        self.assertTrue(note.endswith("The catalogue offers nothing else for it "
                                      "here, so it is asked instead."), note)
        (asked,) = [o for o in study.open
                    if (o.quantity, o.where) == ("contact_pressure", "Core")]
        self.assertFalse(asked.answered())
        self.assertIsNone(g4compile.refusal(study, spec))

    def stated(self, bodies):
        study, spec, view = loaded("01_msr")
        domain = g4study.Domain(capability="contact", method="elastic_1d",
                                where=list(bodies), pinned=True)
        study.domains.append(domain)
        study.resolve(view)
        return study, spec, domain

    def test_a_partner_the_user_names_leaves_the_refusal_theirs(self):
        study, spec, domain = self.stated(["Core", "Vessel"])
        self.assertIn(domain, study.domains)
        self.assertEqual(domain.where, ["Core", "Vessel"])
        self.assertEqual([n for n in study.notes if n.startswith("contact.")], [])
        found = g4compile.refusal(study, spec)
        self.assertEqual((found.kind, found.region), ("unfit", "Core"))
        self.assertIs(found.record, domain)
        self.assertIn("Core is solved as one temperature, so it has no "
                      "thickness for a contact pressure to act through",
                      found.words)
        self.assertFalse(g4compile.compile_study(study, spec).wired())

    def test_without_a_partner_it_is_unfit_before_it_is_asked_for_one(self):
        study, spec, domain = self.stated(["Core"])
        found = g4compile.refusal(study, spec)
        self.assertEqual((found.kind, found.region), ("unfit", "Core"))
        self.assertIs(found.record, domain)
        self.assertNotIn("have no interface between them", found.words)

    def test_every_contact_goal_goes_back_or_asks_only_what_is_missing(self):
        # Round 1's N4 corpus (tests/repro_stage6b.py `producible`): every
        # shipped file and engine example, every body a contact_pressure goal
        # could be added to.
        import glob
        import reopen_sweep
        files = sorted(glob.glob(os.path.join(ROOT, "studies", "*.json"))) + \
            sorted(glob.glob(os.path.join(ROOT, "examples", "engines",
                                          "*study*.json")))
        gone, asked, unfit_rows = 0, {}, []
        for path in files:
            name = os.path.basename(path)
            probe, _spec, view = loaded(path)
            if any(g.quantity == "contact_pressure" for g in probe.goals):
                continue
            for body in view.names():
                if (reopen_sweep.owner_of(probe, "contact_pressure", body, view)
                        or not probe._candidates("contact_pressure", body, view)):
                    continue
                study, spec, view = loaded(path)
                add_goal(study, "contact_pressure", body)
                study.resolve(view)
                found = g4compile.refusal(study, spec)
                if found is None:
                    self.assertTrue(any(n.startswith(
                        f"contact.elastic_1d was set aside in {body}, because")
                        for n in study.notes), (name, body, study.notes))
                    gone += 1
                    continue
                self.assertEqual(
                    (found.kind, found.record.capability, found.record.kept()),
                    ("input", "contact", False), (name, body, found.words))
                self.assertIn("have no interface between them", found.words)
                asked.setdefault(name, []).append(body)
                # Given as a person gives it - the partners named on the
                # method, which makes it theirs - and resolved again as the
                # app does after an edit: what the step asks next is another
                # input, never a method that cannot fit.
                contact = study.domain("contact")
                contact.where = [body] + partners(view, body)
                contact.pinned = True
                study.resolve(view)
                then = g4compile.refusal(study, spec)
                # The rule's one exception (R-217), read from the study as resolved: a body the contact names that no
                # profile holds cannot take a pressure, so the person's contact is refused unfit by name.
                unfit = [b for b in contact.where if self.heat_method(study, b) != "stack_1d"]
                if unfit:
                    self.assertEqual((then.kind, then.record), ("unfit", contact), (name, body, then.words))
                    self.assertTrue(any(f"{b} is solved as one temperature" in then.words for b in unfit),
                                    (name, body, unfit, then.words))
                    unfit_rows.append((name, body))
                    continue
                self.assertEqual(then.kind, "input", (name, body, then.words))
                # A body and its own child (stage 8, M2-14: a heat pipe and its
                # sodium pool) - read from the geometry, by the child's mother:
                # nothing says which of the mother's faces the child touches,
                # and that is asked before the asperities. Every other pair
                # asks for the asperities, as stage 6b's review held.
                mother = nested_mother(spec, body, partners(view, body))
                if mother is None:
                    self.assertIn("asperities", then.words)
                else:
                    self.assertIn(f"nothing says which face of {mother}", then.words)
                    self.assertIn("State contact_face on", then.words)
        self.assertEqual({k: sorted(v) for k, v in asked.items()},
                         self.STILL_ASKED)
        # 50 until stage 7b's M2 added the heated plate's two bodies; 52
        # until core finding F-7 (R-205): wall's and wall_placed's Lower and
        # Upper touch by OpenCASCADE's face, and a goal on each goes back
        self.assertEqual(gone, 56)
        # The exception, as the study gives it: each krusty study's six clamps, their partner the radial MLI (R-217).
        print("\n  partner unfit by the rule: %d rows %s" % (len(unfit_rows), sorted(unfit_rows)))
        self.assertEqual(sorted(unfit_rows), sorted((k, f"Clamp{i}") for k in ("krusty_free_run_study.json",
                                                                               "krusty_study.json") for i in range(6)))


class WhatTheResolverExtendsIsItsOwn(RodCase):
    """Review N2: a domain the file states, or one adopted on the user's
    answer, that the resolver extends to a body nobody chose it for is the
    resolver's in that body - taken back there, and the body given a domain of
    its own - while it stays exactly as chosen where it was chosen."""

    def test_a_stated_gradient_extended_to_a_lumped_body_is_taken_back_there(self):
        study, spec, view = loaded(rod(self.folder,
                                       stress=[("gradient_1d", ["Fuel"])]))
        self.assertIsNone(g4compile.refusal(study, spec))
        stated = study.domain("thermal_stress")
        add_goal(study, "stress_vm", "Clad")
        study.resolve(view)
        self.assertEqual(stress(study),
                         [("thermal_stress", "gradient_1d", ["Fuel"]),
                          ("thermal_stress", "constrained_1d", ["Clad"])])
        self.assertIs(study.domains[[d.capability for d in study.domains]
                                    .index("thermal_stress")], stated)
        self.assertTrue(stated.kept())
        self.assertEqual((stated.where, stated.extended), (["Fuel"], []))
        self.assertIsNone(g4compile.refusal(study, spec))
        (note,) = set_aside(study)
        self.assertTrue(note.startswith(
            "thermal_stress.gradient_1d was set aside in Clad, because"), note)
        # The body's own heat model, not the first heat domain listed.
        self.assertIn("Its temperature in Clad comes from Temperature - One "
                      "temperature per body", note)
        self.assertIn("which the file states or the user chose", note)
        self.assertIn("In its place: thermal_stress.constrained_1d.", note)

    def test_an_answered_gradient_keeps_its_body_in_either_order(self):
        got = []
        for order in (("Fuel", "Clad"), ("Clad", "Fuel")):
            study, spec, view = loaded(rod(self.folder))
            study.open.append(g4study.Open(
                question="What produces stress_vm in Fuel?",
                quantity="stress_vm", where="Fuel", blocking=False,
                why="goal", kind="choice", answer="thermal_stress/gradient_1d"))
            for body in order:
                add_goal(study, "stress_vm", body)
            study.resolve(view)
            self.assertIsNone(g4compile.refusal(study, spec), order)
            got.append(sorted(stress(study)))
            (note,) = set_aside(study)
            self.assertIn("set aside in Clad,", note)
        self.assertEqual(got[0], got[1])
        self.assertEqual(got[0], [("thermal_stress", "constrained_1d", ["Clad"]),
                                  ("thermal_stress", "gradient_1d", ["Fuel"])])


class ASplitIsSaid(RodCase):
    """Gate's condition on N2 and N3: splitting one capability into two
    domains happens only on the go-back's path, and is said - the body is
    now computed separately - because one domain can couple what it holds.
    Heat is the capability that does, through the contacts between bodies:
    split, the interface between them has to be carried still, by whichever
    domain answers for it."""

    def test_a_body_given_a_domain_of_its_own_is_said_to_be_computed_separately(self):
        study, spec, view = loaded(rod(self.folder,
                                       stress=[("gradient_1d", ["Fuel"])]))
        add_goal(study, "stress_vm", "Clad")
        study.resolve(view)
        self.assertIn("Clad is now computed separately from Fuel: "
                      "thermal_stress.constrained_1d, a domain of its own, "
                      "answers for it beside thermal_stress.gradient_1d.",
                      study.notes)

    def test_heat_split_between_two_bodies_still_carries_their_interface(self):
        real = g4domain.HeatStack1D.check

        def check(self, model):
            real(self, model)
            if any(r.name == "Clad" for r in self.regions(model)):
                raise Unfit(f"{self.ID} in Clad: refused by this test",
                            region="Clad")
        study, spec, view = loaded(rod(self.folder))
        cleared(study)
        add_goal(study, "temperature", "Fuel")
        add_goal(study, "temperature", "Clad")
        with patch.object(g4domain.HeatStack1D, "check", check):
            study.resolve(view)
        heat = sorted((d.method, d.where) for d in study.domains
                      if d.capability == "heat")
        self.assertEqual(heat, [("lumped", ["Clad"]), ("stack_1d", ["Fuel"])])
        self.assertIn("Clad is now computed separately from Fuel: heat.lumped, "
                      "a domain of its own, answers for it beside heat.stack_1d.",
                      study.notes)
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)
        coupled = plan.coupled
        touching = [(a, b) for a, b, area, _d in coupled.interfaces
                    if {a, b} == {"Fuel", "Clad"} and area > 0]
        self.assertTrue(touching, "the two bodies no longer touch in the model")
        # The fuel's stack answers for the interface, from its own face.
        self.assertIsNotNone(coupled.face_of("Fuel", "Clad"))

    def test_without_a_set_aside_a_capability_is_never_split(self):
        # _adopt's default is the one before stage 6b: the rod's stated
        # gradient in the fuel, asked of the fuel alone and then of both
        # bodies with the cladding a profile too, is one domain.
        study, spec, view = loaded(study_file("fuelrod_study"))
        study.domains.append(g4study.Domain(
            capability="thermal_stress", method="gradient_1d", where=["Fuel"],
            pinned=True))
        add_goal(study, "stress_vm", "Clad")
        study.resolve(view)
        self.assertEqual(stress(study),
                         [("thermal_stress", "gradient_1d", ["Fuel", "Clad"])])
        self.assertFalse(any("computed separately" in n for n in study.notes))


class SetAsideInTheBodyThatRefused(RodCase):
    """Review N3: a method is set aside in the body its refusal names, not in
    every body its domain happened to cover."""

    def test_the_fuel_keeps_its_gradient_whichever_body_is_asked_first(self):
        for order in (("Fuel", "Clad"), ("Clad", "Fuel")):
            study, spec, view = loaded(rod(self.folder))
            for body in order:
                add_goal(study, "stress_vm", body)
            study.resolve(view)
            self.assertEqual(sorted(stress(study)),
                             [("thermal_stress", "constrained_1d", ["Clad"]),
                              ("thermal_stress", "gradient_1d", ["Fuel"])], order)
            self.assertIsNone(g4compile.refusal(study, spec), order)
            (note,) = set_aside(study)
            self.assertIn("thermal_stress.gradient_1d was set aside in Clad, "
                          "because", note)
            self.assertNotIn("Fuel", note.split(" because")[0])

    def test_asked_of_the_fuel_alone_the_gradient_is_not_touched(self):
        study, spec, view = loaded(rod(self.folder))
        add_goal(study, "stress_vm", "Fuel")
        study.resolve(view)
        self.assertEqual(stress(study),
                         [("thermal_stress", "gradient_1d", ["Fuel"])])
        self.assertEqual(set_aside(study), [])


class OnlyWhatCannotFitIsGoneBackFrom(unittest.TestCase):
    """Review N4: the go-back acts on what a refusal is, said where it is
    raised - a method that cannot mean anything in a body (`Unfit`), in
    whichever step that is found, claims included - and never on one that
    asks for an input nobody gave (`NeedsInput`), nor on any refusal that
    does not say which it is."""

    def fresh(self, name):
        study, spec, view = loaded(name)
        cleared(study)
        study.resolve(view)
        return study, spec

    def test_a_stack_between_bodies_nothing_says_how_they_touch_is_asked(self):
        # Built from its goals, 08's stack has no face stated for its
        # contact: an input, so the stack stays and the compile asks for it.
        # (On 8029392 it was gone back from, to one temperature.)
        study, spec = self.fresh("08_electrolyzer")
        self.assertEqual(study.domain("heat").method, "stack_1d")
        self.assertFalse(any(n.startswith("heat.stack_1d was set aside")
                             for n in study.notes), study.notes)
        found = g4compile.refusal(study, spec)
        self.assertEqual(found.kind, "input")
        self.assertIn("set contact_face on", found.words)
        self.assertIs(found.record, study.domain("heat"))

    def test_a_decay_chain_with_no_nuclide_listed_is_the_users_to_list(self):
        study, spec = self.fresh("decay_study")
        self.assertEqual(study.domain("depletion").method, "bateman")
        self.assertEqual(set_aside(study), [])
        found = g4compile.refusal(study, spec)
        self.assertEqual(found.kind, "input")
        self.assertIn("list at least one nuclide", found.words)
        plan = g4compile.compile_study(study, spec)
        self.assertIn("list at least one nuclide", " ".join(plan.problems))

    def test_a_stream_over_a_profile_asks_which_face(self):
        # 330 goals went back from this on 8029392, 275 of them to a question
        # whose only option was the method refused (review N4).
        study, spec, _view = with_goal("04_proton_therapy", "coolant_outlet",
                                       "Tumour")
        self.assertFalse(any(n.startswith("convection.wall_film was set aside")
                             for n in study.notes), study.notes)
        found = g4compile.refusal(study, spec)
        self.assertEqual((found.kind, found.region), ("input", "Tumour"))
        self.assertEqual(found.record.capability, "convection")
        self.assertIn("Set cooled_face", found.words)

    def test_an_inventory_per_cell_is_gone_back_from_where_it_is_claimed(self):
        # Refused while claiming (`claim_late`): unfit all the same, and the
        # resolver's; on 8029392 the claim was never gone back from.
        study, spec, _view = with_goal("01_msr", "composition_spread", "Core")
        self.assertTrue(any(n.startswith(
            "species_field.cell_inventory was set aside in Core, because")
            for n in study.notes), study.notes)
        self.assertIsNone(g4compile.refusal(study, spec))

    def test_a_second_writer_the_resolver_brought_is_gone_back_from(self):
        # Ablation beside the file's corrosion: two owners of the vessel's
        # wall loss, refused where the second claims it.
        study, spec, _view = with_goal("01_msr", "recession_rate", "Vessel")
        self.assertTrue(any(n.startswith(
            "ablation.surface_energy_balance was set aside in Vessel, because "
            "the compiler refuses it: two domains both want to own wall_loss "
            "in Vessel") for n in study.notes), study.notes)
        self.assertIsNone(g4compile.refusal(study, spec))

    def test_a_refusal_that_does_not_say_what_it_is_is_not_gone_back_from(self):
        def check(self, model):
            raise SystemError("thermal_stress.gradient_1d in CellA: refused, "
                              "and not said as unfit")
        with patch.object(g4mech.ThermalStressGradient, "check", check):
            study, spec, _view = with_goal("06_battery_runaway", "stress_vm",
                                           "CellA")
            self.assertEqual(stress(study),
                             [("thermal_stress", "gradient_1d", ["CellA"])])
            self.assertEqual(set_aside(study), [])
            found = g4compile.refusal(study, spec)
            self.assertIsNone(found.kind)
            self.assertIs(found.record, study.domain("thermal_stress"))

    def test_a_file_domain_the_resolvers_choice_makes_unfit_stays_refused(self):
        # Known, and named (probe n4_by_object, stage6b_measurements): six
        # goals on 11_heart's cells, composition_spread@Cell1 to Cell6. The
        # resolver's inventory per cell makes the file's electrophysiology,
        # which reads one composition per body, unfit there. The refusal is
        # the file's domain's, so it is not gone back from; its words say to
        # take the cell inventory off the body. Stage 7 inherits it.
        study, spec, _view = with_goal("11_heart", "composition_spread", "Cell1")
        found = g4compile.refusal(study, spec)
        self.assertEqual((found.kind, found.region), ("unfit", "Cell1"))
        self.assertEqual(found.record.capability, "electrophysiology")
        self.assertTrue(found.record.kept())
        self.assertIn("take the cell inventory off Cell1", found.words)
        self.assertEqual(set_aside(study), [])

    def test_a_method_offered_alone_is_said_to_be_alone(self):
        # Review N4: "nothing else ... compiles here" where nothing else was
        # offered at all. current_crowding has one method in the catalogue.
        study, _spec, _view = with_goal("01_msr", "current_crowding", "Core")
        (note,) = set_aside(study)
        self.assertTrue(note.endswith("The catalogue offers nothing else for it "
                                      "here, so it is asked instead."), note)


class TheFreshRefusalsAreNamed(unittest.TestCase):
    """Gate's audit of milestone 1: built from their goals alone (the
    sweep's `fresh`), the shipped files the compiler refuses are named, each
    with what it asks - the same twelve as before stage 6b. On 8029392 the
    five contact faces were gone back from, to one temperature; a face is an
    input, and review N4 put them back to the user. Two ask the most of a
    field no domain publishes, which was stage 7's: since
    review 1 of its milestone 1 the resolver's stress method stays - nothing
    that could take its place answers it as a field - and the goal is an open
    question naming CalculiX with the connection it needs, which the refusal
    names (`tests/test_field_goals.py`). Thirteen
    since 3c's tube bank: built from its goals alone it has no meshing engine,
    and its goal on Tube#5's mesh_deficit is refused as milestone 2 refuses a
    deficit nothing meshes. Twenty-one in all since stage 8's M3-6: KRUSTY's
    free-run study is refused in the words KRUSTY's study is. Twenty since its
    M3-7: the free run is the run of record, its domains and engines pinned,
    and compiles wired. Twenty-one since core finding F-7 (R-203, R-212): the
    fuel meets its two MLI discs across its ends, so heat.stack_1d is not
    offered for it; built from its goals alone the free run's fuel is one
    temperature, and its goal on the fuel's largest temperature is a field
    question no method here answers."""

    REFUSED = {
        "03_repository.json": "list at least one nuclide",
        "08_electrolyzer.json": "nothing says which face of",
        "10_gas_turbine.json": "nothing says which face of",
        "12_implant.json": "nothing says which face of",
        "15_chip.json": "nothing says which face of",
        "16_quantum.json": "nothing in this study can be computed yet",
        "19_satellite.json": "nothing says which face of",
        "calculix_study.json": "the largest value of stress_vm in Body, which "
                               "is an open question of this study",
        "cantera_study.json": "nothing in this study can be computed yet",
        "decay_study.json": "list at least one nuclide",
        "pincell_burn_study.json": "list at least one nuclide",
        # stage 7: the slab asks the largest temperature on a face of a mesh, which only a
        # meshing engine answers - built from its goal alone, a field question
        "slab_too_hot_study.json": "the largest value on face x+ of temperature "
                                   "in Slab, which is an open question of this "
                                   "study",
        # and the two walls: a mean over the face the slabs share, which a
        # profile has no face for. On 22a420b this compiled and failed only
        # in the run; since stage 7 it was refused as the goal is wired, and
        # asked (a defect older than the stage). Since core finding F-3
        # (R-162, R-165) the resolver's own profiles were refused first: the
        # stated face they share carried no heat in a profile. Since core
        # finding F-7 (R-205, R-210) the shapes find that face, OpenCASCADE's
        # 4e-4 m2, and the profiles ask which face of each it is
        "wall_study.json": "nothing says which face of Lower it touches",
        "wall_placed_study.json": "nothing says which face of Lower it "
                                  "touches",
        "tube_study.json": "the largest value of stress_vm in Tube, which is "
                           "an open question of this study",
        "tube_bank_study.json": "nothing in this study solves Tube#5 on a mesh",
        # and, since Gate's placement on stage 7's review 1, the two whose
        # k_eff goal brings a transport the resolver can give no model: the
        # study's input at the wiring step, where it was filed among what the
        # machine lacks and the plan "wired"
        "godiva_study.json": "its connection names no model, regions, "
                             "source_rate, which it must",
        "pincell_study.json": "its connection names no model, regions, "
                              "source_rate, which it must",
        # stage 7b, M2: the heated plate, its two participants cleared - the
        # resolver's own convection over the plate asks which face it is
        "cht_study.json": "a stream flowing over it has to be told which face "
                          "it flows over",
        # stage 8, M2-14: KRUSTY, its engine cleared - the resolver's own heat
        # method asked which face of a heat pipe its own child, the sodium
        # pool, touches. Since core finding F-7 (R-203, R-212) the fuel meets
        # its two MLI discs across its ends, so the resolver's heat for every
        # body is heat.lumped, not heat.stack_1d, and what is refused is the
        # transport's connection, as godiva's and the pincell's are
        "krusty_study.json": "its connection names no model, regions, "
                             "source_rate, which it must",
        # and KRUSTY's free run, built from its goals alone: the fuel one
        # temperature, its goal on the fuel's largest temperature a field
        # question (F-7, R-212 (iii))
        "krusty_free_run_study.json": "the largest value of temperature in "
                                      "Fuel, which is an open question of "
                                      "this study",
    }

    def test_thirteen_are_refused_each_for_what_it_asks(self):
        import glob
        refused = {}
        files = sorted(glob.glob(os.path.join(ROOT, "studies", "*.json"))) + \
            sorted(glob.glob(os.path.join(ROOT, "examples", "engines",
                                          "*_study.json")))
        # 47 until stage 6b's milestone 3b added the wall placed from two
        # files; 49 since its 3c added the tube bank; 51 since stage 7 added
        # the slab too hot and the pellet converged; 52 since stage 7b's M2
        # added the heated plate in a stream (two participants); 53 since its
        # M3 added the natural loop (a network FMU); 54 since stage 8's M2-14
        # added KRUSTY; 55 since its M3-6 added KRUSTY's free run; 56 since
        # stage B5's P-7 (82f9143) added study 29, the fuel pin sampled
        self.assertEqual(len(files), 56)
        for path in files:
            study, spec, view = loaded(path)
            cleared(study).resolve(view)
            plan = g4compile.compile_study(study, spec)
            if not plan.wired():
                refused[os.path.basename(path)] = " ".join(plan.problems)
            found = g4compile.refusal(study, spec)
            if found is not None and found.kind == "unfit":
                # Nothing unfit of the resolver's own is left to the compile -
                # but a goal's field that nothing taking its place would
                # answer, which is asked instead (stage 7, review 1, F2).
                asked = found.field is not None and any(
                    o.kind == "field" and (o.quantity, o.where)
                    == tuple(found.field[1:3]) for o in study.open)
                self.assertTrue(found.record is None or found.record.kept()
                                or asked, (path, found))
        self.assertEqual(sorted(refused), sorted(self.REFUSED))
        for name, words in self.REFUSED.items():
            self.assertIn(words, refused[name], name)


class EveryRefusalOnTheModelStepSaysWhatItIs(unittest.TestCase):
    """Gate's condition on review N4: the go-back acts on what a refusal says
    it is, so every refusal the model step can raise is listed here with its
    class, and one that arrives unlisted - or changes class - fails. Found
    from the source (`refusal_paths.scan`): from the coupled model's
    `configure` through every call, to every `raise`.

    `Unfit` is gone back from; `NeedsInput` is the user's to give;
    `Unavailable` is what the machine lacks. `SystemError` is unclassified on
    purpose, read and left so: a statement that is wrong or contradicts
    another (a bad expression, a face named two ways, two conductances for
    one gap), a structure no one domain chose (no body holds matter, a source
    cycle), and Cantera's own refusals, which stand past a library some
    machines lack - going back on them would make a resolve depend on the
    machine it ran on. One of Cantera's is not its own: a domain that reads
    or writes a gas's inventory or temperature beside it is that domain's
    `Unfit` in that gas, decided before the library is imported, so every
    machine refuses it the same way (stage B5). `BlockDomain.claim` passes
    its block's kind through."""

    def test_each_raise_on_the_path_is_listed_with_its_class(self):
        import refusal_paths
        found = refusal_paths.scan()
        new = sorted(set(found) - set(ON_THE_MODEL_STEP))
        gone = sorted(set(ON_THE_MODEL_STEP) - set(found))
        self.assertEqual((new, gone), ([], []),
                         "a raise on the model step's path is not in the "
                         "checked list with its class (new), or the list "
                         "names one the source no longer raises (gone): say "
                         "what the new one is where it is raised, and list it")
        self.assertEqual(len(found), len(ON_THE_MODEL_STEP))

    def test_the_kinds_are_the_ones_the_go_back_reads(self):
        kinds = {cls for _m, _w, cls, _x in ON_THE_MODEL_STEP}
        self.assertEqual(kinds, {"Unfit", "NeedsInput", "Unavailable",
                                 "NeedsInput or Unfit", "SystemError"})


class NothingLeftIsAQuestion(unittest.TestCase):
    """Every candidate refused: asked, not adopted, and not a refused study."""

    def setUp(self):
        self.patches = refused_everywhere()
        for each in self.patches:
            each.start()

    def tearDown(self):
        for each in self.patches:
            each.stop()

    def test_it_is_asked_with_every_candidate_and_why_each_went(self):
        study, spec, _view = with_goal("06_battery_runaway", "stress_vm", "CellA")
        self.assertEqual(stress(study), [])
        asked = [o for o in study.open
                 if (o.quantity, o.where) == ("stress_vm", "CellA")]
        self.assertEqual(len(asked), 1)
        self.assertEqual(asked[0].kind, "choice")
        self.assertFalse(asked[0].answered())
        # A goal asked for it and nothing here gives it: the study waits for
        # an answer rather than running with a stress of zero.
        self.assertTrue(asked[0].blocking)
        offered = {(c, m) for c, m, _label in asked[0].options}
        self.assertTrue({("thermal_stress", "gradient_1d"),
                         ("thermal_stress", "constrained_1d"),
                         ("thermal_stress", "free_expansion")} <= offered)
        notes = set_aside(study)
        self.assertEqual(len(notes), 3, study.notes)
        self.assertTrue(all("refused by this test" in n for n in notes))
        self.assertTrue(all(n.endswith("Nothing else the catalogue offers for "
                                       "it compiles here, so it is asked "
                                       "instead.") for n in notes))
        # Not the driver's words: something produces it; nothing compiles.
        self.assertFalse(any("nothing simple produces it" in n for n in study.notes))
        self.assertIsNone(g4compile.refusal(study, spec))

    def test_the_question_is_kept_through_a_save_and_a_reopen(self):
        # Gate, G1.4: kept like any question a file records (stage 5d).
        study, spec, _view = with_goal("06_battery_runaway", "stress_vm", "CellA")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "asked.json")
            study.save(path, spec)
            with open(path, encoding="utf-8") as handle:
                saved = json.load(handle)
            again = g4study.Study.load(path)
            again.resolve(g4catalog.SystemView(again.spec()))
            again.save(path, spec)
            with open(path, encoding="utf-8") as handle:
                self.assertEqual(json.load(handle), saved)
        self.assertTrue(any((o.quantity, o.where) == ("stress_vm", "CellA")
                            and not o.answered() for o in again.open))


class WhoRefusedIsTheObject(unittest.TestCase):
    """Whose refusal it was, and what kind, is carried on the error by the
    domain that raised it, never read back out of the words (the lesson of
    stage 6's F1 and K2)."""

    def test_words_that_name_another_method_do_not_move_the_blame(self):
        def check(self, model):
            raise Unfit("thermal_stress.constrained_1d in CellA: words that "
                        "name the wrong method", region="CellA")
        with patch.object(g4mech.ThermalStressGradient, "check", check):
            study, spec, _view = with_goal("06_battery_runaway", "stress_vm",
                                           "CellA")
        self.assertEqual(stress(study),
                         [("thermal_stress", "constrained_1d", ["CellA"])])
        (note,) = set_aside(study)
        self.assertTrue(note.startswith("thermal_stress.gradient_1d was set aside"))

    def test_the_compiler_names_the_record_the_domain_the_kind_and_the_body(self):
        study, spec, _view = loaded("06_battery_runaway")
        record = g4study.Domain(capability="thermal_stress", method="gradient_1d",
                                where=["CellA"], pinned=True)
        study.domains.append(record)
        found = g4compile.refusal(study, spec)
        self.assertIs(found.record, record)
        self.assertIsInstance(found.domain, g4mech.ThermalStressGradient)
        self.assertFalse(found.unavailable)
        self.assertEqual((found.kind, found.region), ("unfit", "CellA"))


class TheMachineIsNotTheStudy(RodCase):
    """What a machine lacks is nobody's choice: never gone back from, and
    never silent (Gate's answer to the addendum)."""

    def test_what_a_machine_lacks_is_never_gone_back_from(self):
        def check(self, model):
            raise Unavailable("the gradient needs a library this machine lacks")
        with patch.object(g4mech.ThermalStressGradient, "check", check):
            study, spec, _view = with_goal("06_battery_runaway", "stress_vm",
                                           "CellA")
            self.assertEqual(stress(study),
                             [("thermal_stress", "gradient_1d", ["CellA"])])
            self.assertEqual(set_aside(study), [])
            self.assertTrue(any(
                n.startswith("The go-back was not asked past this: the "
                             "gradient needs a library this machine lacks")
                for n in study.notes), study.notes)
            plan = g4compile.compile_study(study, spec)
            self.assertIn("the gradient needs a library this machine lacks",
                          " ".join(plan.unavailable))

    def test_a_resolver_that_cannot_ask_says_so(self):
        # Gate, G1.2: two environments silently resolving two studies is what
        # stage 5d removed.
        real = builtins.__import__

        def importing(name, *args, **kwargs):
            if name == "g4compile":
                raise ImportError("no g4compile in this test")
            return real(name, *args, **kwargs)
        study, _spec, view = loaded("06_battery_runaway")
        with patch.object(builtins, "__import__", importing):
            study.resolve(view)
        self.assertTrue(any(n.startswith("The go-back is unavailable here")
                            for n in study.notes), study.notes)

    def test_every_file_resolves_the_same_whatever_engines_the_machine_has(self):
        # Both ways (Gate's addendum, 3a): with Cantera, gmsh and OpenMC
        # hidden and as this machine has them - and under the engines' Python,
        # which has Cantera, when it is here. The model step builds no engine
        # and meshes nothing, so none of them can move a resolve.
        runs = {"here": [sys.executable, ""],
                "engines hidden": [sys.executable, "cantera,gmsh,openmc"]}
        engines = os.path.join(ROOT, ".venv-engines", "Scripts", "python.exe")
        if os.path.exists(engines):
            runs["engines' Python"] = [engines, ""]
        got = {label: self._resolved(*run) for label, run in runs.items()}
        self.assertEqual(len(got["here"]), 56)      # + stage 7's two, 7b's M2's one, M3's one, 8's M2-14's one, M3-6's one, B5's P-7's one
        for label, resolved in got.items():
            self.assertEqual(self._domains(resolved), self._domains(got["here"]),
                             f"with {label} a file resolved otherwise")

    def test_without_a_library_the_model_step_needs_a_difference_is_said(self):
        # scikit-fem is the model's own: without it a stack cannot be built,
        # the model step stops there (`Unavailable`), and what a check after
        # it would have refused is not asked. A resolve that comes out
        # otherwise for that says so; one that does not say so is the same.
        # No shipped file, as saved or built fresh, now reaches an unfit
        # choice past a stack, so the rod is the case that does: its fuel is
        # a stack, and the gradient asked of its cladding goes back.
        here = self._resolved(sys.executable, "")
        hidden = self._resolved(sys.executable, "skfem")
        for path, resolves in here.items():
            for which, (domains, _asked) in zip(("as saved", "fresh"), resolves):
                other, not_asked = hidden[path][("as saved", "fresh").index(which)]
                if other != domains:
                    self.assertTrue(not_asked, f"{path} {which}: resolved "
                                    f"otherwise without scikit-fem, silently")
        path = rod(self.folder)
        with_it, with_notes = self._rod(sys.executable, "", path)
        without, without_notes = self._rod(sys.executable, "skfem", path)
        self.assertIn(["thermal_stress", "constrained_1d", ["Clad"]], with_it)
        self.assertNotEqual(without, with_it)
        self.assertTrue(any(n.startswith("The go-back was not asked past this")
                            for n in without_notes), without_notes)
        self.assertFalse(any(n.startswith("The go-back was not asked")
                             for n in with_notes), with_notes)

    def _resolved(self, python, hidden):
        done = subprocess.run([python, "-c", RESOLVE_EVERY_FILE, ROOT, hidden],
                              capture_output=True, text=True, cwd=ROOT,
                              timeout=900)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        return json.loads(done.stdout.strip().splitlines()[-1])

    def _rod(self, python, hidden, path):
        done = subprocess.run([python, "-c", RESOLVE_THE_ROD, ROOT, hidden, path],
                              capture_output=True, text=True, cwd=ROOT,
                              timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        return json.loads(done.stdout.strip().splitlines()[-1])

    @staticmethod
    def _domains(resolved):
        return {path: [domains for domains, _asked in resolves]
                for path, resolves in resolved.items()}


# Every shipped study and example, resolved as saved and from its goals alone,
# with the named modules hidden: which domains each gets, and whether the
# resolve said its go-back was not asked, as one JSON line.
RESOLVE_EVERY_FILE = r'''
import glob, json, os, sys
root, hidden = sys.argv[1], [m for m in sys.argv[2].split(",") if m]
for name in hidden:
    sys.modules[name] = None
sys.path.insert(0, root)
os.chdir(root)
import g4catalog, g4study
out = {}
for path in sorted(glob.glob("studies/*.json")) + sorted(
        glob.glob("examples/engines/*_study.json")):
    study = g4study.Study.load(path)
    study.resolve(g4catalog.SystemView(study.spec()))
    fresh = g4study.Study.load(path)
    for key in ("domains", "engine_uses", "couplings", "open"):
        setattr(fresh, key, [])
    fresh.resolve(g4catalog.SystemView(fresh.spec()))
    out[path.replace(os.sep, "/")] = [
        [[[d.capability, d.method, list(d.where)] for d in s.domains],
         any(n.startswith("The go-back was not asked") for n in s.notes)]
        for s in (study, fresh)]
print(json.dumps(out, sort_keys=True))
'''

# The rod, with a stress goal on its cladding, resolved with the named modules
# hidden: its domains and its notes, as one JSON line.
RESOLVE_THE_ROD = r'''
import json, os, sys
root, hidden, path = sys.argv[1], [m for m in sys.argv[2].split(",") if m], sys.argv[3]
for name in hidden:
    sys.modules[name] = None
sys.path.insert(0, root)
os.chdir(root)
import g4catalog, g4study
study = g4study.Study.load(path)
study.goals.append(g4study.Goal(ask="stress_vm in Clad", quantity="stress_vm",
                                where=["Clad"]))
study.resolve(g4catalog.SystemView(study.spec()))
print(json.dumps([[[d.capability, d.method, list(d.where)] for d in study.domains],
                  study.notes]))
'''


class ResolvingTwiceIsOnce(RodCase):

    def test_a_second_resolve_takes_the_same_path_and_says_the_same(self):
        study, _spec, view = with_goal("15_chip", "stress_vm", "Heatsink")
        first = (study.to_dict(), list(study.notes))
        study.resolve(view)
        self.assertEqual((study.to_dict(), list(study.notes)), first)

    def test_saved_and_reopened_it_is_what_was_saved(self):
        study, spec, _view = with_goal("06_battery_runaway", "stress_vm", "CellA")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "went_back.json")
            study.save(path, spec)
            with open(path, encoding="utf-8") as handle:
                saved = json.load(handle)
            again = g4study.Study.load(path)
            again.resolve(g4catalog.SystemView(again.spec()))
            again.save(path, spec)
            with open(path, encoding="utf-8") as handle:
                self.assertEqual(json.load(handle), saved)
        # Saved, the resolver's pick is a statement: nothing to go back on.
        self.assertEqual(stress(again),
                         [("thermal_stress", "constrained_1d", ["CellA"])])
        self.assertEqual(set_aside(again), [])

    def test_a_capability_split_between_bodies_is_once_and_saves_as_it_is(self):
        # The rod's stated gradient in the fuel, and the domain the cladding
        # was given of its own: twice is once, and saved, reopened, resolved
        # and saved again is the same file.
        study, spec, view = loaded(rod(self.folder,
                                       stress=[("gradient_1d", ["Fuel"])]))
        add_goal(study, "stress_vm", "Clad")
        study.resolve(view)
        first = (study.to_dict(), list(study.notes))
        study.resolve(view)
        self.assertEqual((study.to_dict(), list(study.notes)), first)
        path = os.path.join(self.folder, "split.json")
        study.save(path, spec)
        with open(path, encoding="utf-8") as handle:
            saved = json.load(handle)
        again = g4study.Study.load(path)
        again.resolve(g4catalog.SystemView(again.spec()))
        again.save(path, spec)
        with open(path, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), saved)
        self.assertEqual(sorted(stress(again)),
                         [("thermal_stress", "constrained_1d", ["Clad"]),
                          ("thermal_stress", "gradient_1d", ["Fuel"])])

    def test_the_tries_are_walked_on_copies(self):
        # The objects the app holds are only ever touched by the one real
        # walk: a kept domain is the same object after a resolve that went
        # back, as before one.
        study, _spec, view = loaded("06_battery_runaway")
        kept = list(study.domains)
        study.goals.append(g4study.Goal(ask="stress_vm in CellA",
                                        quantity="stress_vm", where=["CellA"]))
        study.resolve(view)
        self.assertTrue(set_aside(study))
        for domain in kept:
            self.assertTrue(any(domain is now for now in study.domains))


class OnlyTheModelStepIsAsked(unittest.TestCase):
    """The go-back asks what every compile asks first, and nothing more: no
    engine is built and nothing is meshed at resolve time."""

    def test_no_engine_is_built_and_nothing_meshed(self):
        def forbidden(*args, **kwargs):
            raise AssertionError("a resolve built an engine or meshed a body")
        with patch.object(g4compile, "_engine_block", forbidden), \
                patch.object(g4volmesh.Body, "mesh", forbidden):
            study, spec, _view = with_goal("28_coupled_pin", "stress_vm", "Fuel")
        self.assertEqual(stress(study),
                         [("thermal_stress", "constrained_1d", ["Fuel"])])

    def test_the_compile_and_the_resolver_ask_one_step(self):
        calls = []
        real = g4compile._model_step

        def counted(plan, made=None):
            calls.append(plan.study)
            return real(plan, made)
        study, spec, _view = loaded("06_battery_runaway")
        with patch.object(g4compile, "_model_step", counted):
            g4compile.compile_study(study, spec)
            self.assertEqual(len(calls), 1)
            g4compile.refusal(study, spec)
            self.assertEqual(len(calls), 2)

    def test_asking_writes_nothing_into_the_study(self):
        study, spec, _view = loaded("08_electrolyzer")
        before = json.dumps(study.to_dict(), sort_keys=True, default=repr)
        g4compile.refusal(study, spec)
        self.assertEqual(json.dumps(study.to_dict(), sort_keys=True, default=repr),
                         before)


class TheCandidateOrderIsFixed(unittest.TestCase):
    """Gate's C6: which method is recommended cannot depend on which module
    happened to be imported first. Measured before this stage and found
    already fixed - ties fall to the catalogue's own order - so it is pinned
    here and nothing was changed. It passes on the parent too."""

    ORDERS = ("g4catalog", "g4mech,g4elec,g4native,g4domain,g4compile,g4catalog")

    def test_two_import_orders_offer_every_quantity_the_same_candidates(self):
        got = []
        for order in self.ORDERS:
            done = subprocess.run([sys.executable, "-c", CANDIDATES, ROOT, order],
                                  capture_output=True, text=True, cwd=ROOT,
                                  timeout=300)
            self.assertEqual(done.returncode, 0, done.stderr[-2000:])
            got.append(json.loads(done.stdout.strip().splitlines()[-1]))
        self.assertGreater(len(got[0]), 100)
        self.assertEqual(got[0], got[1])


CANDIDATES = r'''
import importlib, json, os, sys
root, order = sys.argv[1], sys.argv[2].split(",")
sys.path.insert(0, root)
os.chdir(root)
for name in order:
    importlib.import_module(name)
import g4catalog, g4study
out = {}
for quantity in sorted(g4catalog.QUANTITIES):
    pairs = g4catalog.providers_of(quantity)
    picked = g4study.Study()._recommend(pairs) if pairs else None
    out[quantity] = [[c.id, m.id] for c, m in pairs] + (
        [["picked", f"{picked[0].id}/{picked[1].id}"]] if picked else [])
print(json.dumps(out, sort_keys=True))
'''


class NoNumPyForTheStudy(unittest.TestCase):
    """Gate's C6: the go-back puts no import of the compiler into `g4study`.
    A Python without NumPy still imports the study module and, handed a view
    with the study's own system, still goes back; handed one with no system,
    it says the go-back was not asked (review N5)."""

    def _without_numpy(self, body):
        code = ("import sys, os\n"
                "sys.modules['numpy'] = None\n"
                f"sys.path.insert(0, {ROOT!r}); os.chdir({ROOT!r})\n"
                "import g4study, g4catalog\n" + body)
        done = subprocess.run([sys.executable, "-c", code], capture_output=True,
                              text=True, cwd=ROOT, timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        return json.loads(done.stdout.strip().splitlines()[-1])

    def test_a_view_with_no_system_says_the_go_back_was_not_asked(self):
        notes = self._without_numpy(
            "import json\n"
            "study = g4study.Study()\n"
            "study.goals.append(g4study.Goal(ask='t', quantity='temperature'))\n"
            "study.resolve(g4catalog.SystemView(None))\n"
            "print(json.dumps(study.notes))\n")
        self.assertIn("The go-back was not asked: there is no system to ask "
                      "about, so whether the methods the resolver picked "
                      "compile is decided once there is one.", notes)

    def test_with_the_studys_own_system_it_still_goes_back(self):
        path = study_file("06_battery_runaway")
        got = self._without_numpy(
            "import json\n"
            f"study = g4study.Study.load({path!r})\n"
            "study.goals.append(g4study.Goal(ask='s', quantity='stress_vm', "
            "where=['CellA']))\n"
            "study.resolve(g4catalog.SystemView(study.spec()))\n"
            "print(json.dumps([[[d.capability, d.method, d.where] "
            "for d in study.domains if d.capability == 'thermal_stress'], "
            "study.notes]))\n")
        self.assertEqual(got[0], [["thermal_stress", "constrained_1d", ["CellA"]]])
        self.assertTrue(any(n.startswith("thermal_stress.gradient_1d was set "
                                         "aside in CellA") for n in got[1]), got[1])


class WhatCanteraOwnsIsTheOthersUnfitness(unittest.TestCase):
    """Cantera owns a gas's inventory and temperature. A domain the resolver
    adopted beside it there - electrophysiology for a goal on activation, say
    - cannot run in that gas: the refusal is that domain's, as unfit, in that
    body, so the go-back sets it aside. It is decided before the library is
    imported, so a machine without Cantera resolves the same (stage B5, the
    sweep's cantera +goal row)."""

    def _with_electrophysiology(self):
        study, spec, _view = loaded("cantera_study")
        record = g4study.Domain(capability="electrophysiology",
                                method="mitchell_schaeffer", where=["Gas"])
        study.domains.append(record)
        return study, spec, record

    def test_the_refusal_is_the_other_domains_unfitness_in_the_gas(self):
        study, spec, record = self._with_electrophysiology()
        found = g4compile.refusal(study, spec)
        self.assertIs(found.record, record)
        self.assertEqual(found.domain.ID, "electrophysiology.mitchell_schaeffer")
        self.assertFalse(found.unavailable)
        self.assertEqual((found.kind, found.region), ("unfit", "Gas"))
        # The words say the way out, in the register of g4domain.py's cell
        # inventory refusal (NOTE A of R5_S10_FIX, a later item of stage B5).
        self.assertTrue(found.words.endswith(
            "Take electrophysiology.mitchell_schaeffer off Gas, or "
            "chemistry.cantera off it."), found.words)

    def test_the_go_back_sets_the_resolvers_electrophysiology_aside(self):
        study, _spec, _view = with_goal("cantera_study", "activation", "Gas")
        adopted = [(d.capability, d.method, list(d.where)) for d in study.domains
                   if d.capability == "electrophysiology"]
        self.assertEqual(adopted, [])
        self.assertTrue(any(n.startswith("electrophysiology.mitchell_schaeffer "
                                         "was set aside in Gas")
                            for n in set_aside(study)), study.notes)

    def test_the_choice_left_open_stops_the_compile(self):
        """With every candidate set aside, what produces activation in Gas is
        an open choice no default answers; the compile names it, so the plan
        is not wired and nothing runs it (stage B5's later item G-10, R-639,
        R-737: it ran "compile: wired")."""
        study, spec, _view = with_goal("cantera_study", "activation", "Gas")
        asked = [o for o in study.open if o.kind == "choice" and o.blocking
                 and not o.answered() and (o.quantity, o.where) == ("activation", "Gas")]
        self.assertEqual(len(asked), 1, [o.to_dict() for o in study.open])
        plan = g4compile.compile_study(study, spec)
        self.assertFalse(plan.wired())
        self.assertTrue(any(asked[0].question in p for p in plan.problems), plan.problems)

    def test_a_machine_without_cantera_is_refused_the_same(self):
        real = builtins.__import__

        def importing(name, *args, **kwargs):
            if name == "cantera" or name.startswith("cantera."):
                raise ImportError("no cantera in this test")
            return real(name, *args, **kwargs)
        study, spec, record = self._with_electrophysiology()
        with patch.object(builtins, "__import__", importing):
            found = g4compile.refusal(study, spec)
        self.assertIs(found.record, record)
        self.assertFalse(found.unavailable)
        self.assertEqual((found.kind, found.region), ("unfit", "Gas"))


# Every raise on the model step's path, with the class it raises: (module,
# where, class, the message's literal words with fields as {}). Measured with
# `refusal_paths.scan` on 21 September 2026 and read, one by one.
ON_THE_MODEL_STEP = [
    ('g4blocks', 'CustomODE.configure', 'NeedsInput',
     'list at least one state variable'),
    ('g4blocks', 'CustomODE.configure', 'NeedsInput',
     'no derivative given for {}'),
    ('g4blocks', 'CustomODE.configure', 'NeedsInput',
     'no initial value for {}'),
    ('g4blocks', 'CustomODE.configure', 'SystemError',
     "line {}: expected 'state = formula'"),
    ('g4blocks', 'CustomODE.configure', 'SystemError',
     'line {}: {} is not one of the states ({})'),
    ('g4blocks', 'CustomODE.configure', 'SystemError',
     '{} is both a state and an input - give one of them another n'),
    ('g4blocks', 'Lookup.configure', 'NeedsInput',
     'the table is empty'),
    ('g4blocks', 'Lookup.configure', 'SystemError',
     '{} is not a time'),
    ('g4blocks', 'Reduction.configure', 'SystemError',
     '{}: {}'),
    ('g4blocks', 'Reduction.configure', 'Unavailable',
     '{} reads {}, a one-point carry that preCICE does, and preCIC'),
    ('g4blocks', 'Saturation.configure', 'SystemError',
     'the upper limit is below the lower limit'),
    ('g4blocks', 'StateSpace._matrix', 'SystemError',
     '{} has rows of different lengths'),
    ('g4blocks', 'StateSpace._matrix', 'SystemError',
     '{} is empty'),
    ('g4blocks', 'StateSpace._matrix', 'SystemError',
     '{} line {}: {} is not a row of numbers'),
    ('g4blocks', 'StateSpace.configure', 'SystemError',
     'A must be square; it is {}x{}'),
    ('g4blocks', 'StateSpace.configure', 'SystemError',
     'B must have {} rows to match A; it has {}'),
    ('g4blocks', 'StateSpace.configure', 'SystemError',
     'C must have {} columns to match A; it has {}'),
    ('g4blocks', 'StateSpace.configure', 'SystemError',
     'D must be {}x{} to match C and B'),
    ('g4blocks', 'StateSpace.configure', 'SystemError',
     'x0 needs {} values, got {}'),
    ('g4blocks', 'Sum.configure', 'SystemError',
     '{} is not a sign - use + or -'),
    ('g4blocks', 'ThermalBar._k_at', 'SystemError',
     '{}: conductivity came out {} at {} K. A conductivity must be'),
    ('g4blocks', 'ThermalBar._scaled', 'SystemError',
     '{}: the local composition put the {} of cell {} at {} times '),
    ('g4blocks', 'ThermalBar.configure', 'SystemError',
     'a curved stack needs a positive outer radius'),
    ('g4blocks', 'ThermalBar.configure', 'SystemError',
     '{}'),
    ('g4blocks', 'ThermalBar.configure', 'Unavailable',
     '{}: the conduction bar is solved by the finite-element backe'),
    ('g4blocks', 'ThermalBar.configure', 'Unavailable',
     '{}: the conduction bar needs NumPy, and this Python has not '),
    ('g4blocks', 'compile_expr', 'SystemError',
     'the {} is empty'),
    ('g4blocks', 'compile_expr', 'SystemError',
     '{}: keyword arguments are not allowed'),
    ('g4blocks', 'compile_expr', 'SystemError',
     '{}: only plain function calls are allowed'),
    ('g4blocks', 'compile_expr', 'SystemError',
     '{}: unknown function {}. Available: {}'),
    ('g4blocks', 'compile_expr', 'SystemError',
     '{}: unknown name {}. Available: {}'),
    ('g4blocks', 'compile_expr', 'SystemError',
     '{}: {} (at column {})'),
    ('g4blocks', 'compile_expr', 'SystemError',
     '{}: {} is not allowed here. This field takes arithmetic only'),
    ('g4blocks', 'parse_pairs', 'SystemError',
     "line {}: expected '{} value', got {}"),
    ('g4blocks', 'parse_pairs', 'SystemError',
     'line {}: {} is not a number'),
    ('g4blocks', 'split_names', 'SystemError',
     '{} is listed twice'),
    ('g4blocks', 'split_names', 'SystemError',
     '{} is not a usable name - letters, digits and underscores on'),
    ('g4cantera', 'CanteraKinetics.claim', 'SystemError',
     'Add all Cantera species to model transients: {}'),
    ('g4cantera', 'CanteraKinetics.claim', 'SystemError',
     'Cantera and another chemistry model cannot own the same regi'),
    ('g4cantera', 'CanteraKinetics.claim', 'SystemError',
     'Cantera closed constant-volume regions require conduction=fa'),
    ('g4cantera', 'CanteraKinetics.claim', 'SystemError',
     'Cantera kinetics currently requires a homogeneous gas region'),
    ('g4cantera', 'CanteraKinetics.claim', 'Unavailable',
     'chemistry.cantera needs Cantera in the app Python environmen'),
    ('g4cantera', 'CanteraKinetics.claim', 'Unfit',
     "{} cannot run in {}: Cantera owns that gas's inventory and t"),
    ('g4domain', 'BlockDomain._given', 'NeedsInput',
     '{} in {}: nothing says {} - state {}, in the unit of {}. A n'),
    ('g4domain', 'BlockDomain.claim', 'NeedsInput or Unfit',
     '{} in {}: cannot configure {}: {}'),
    ('g4domain', 'BlockDomain.claim', 'SystemError',
     '{} in {}: cannot configure {}: {}'),
    ('g4domain', 'BlockDomain.claim', 'Unavailable',
     '{} in {}: cannot configure {}: {}'),
    ('g4domain', 'ChemistryCells.check', 'Unfit',
     '{} in {}: the reaction heat has to go into the cell that rel'),
    ('g4domain', 'ChemistryCells.check', 'Unfit',
     '{} in {}: this consumes the material in each cell, and {} ho'),
    ('g4domain', 'ChemistryLocal.check', 'Unfit',
     "{} in {}: this evaluates reaction rates at each cell's own t"),
    ('g4domain', 'ConservationLedger.check', 'Unfit',
     "{} in {}: a ledger accounts for what crossed a body's bounda"),
    ('g4domain', 'ConvectionWallFilm.check', 'NeedsInput',
     '{} in {}: {} is solved as a profile, so a stream flowing ove'),
    ('g4domain', 'ConvectionWallFilm.check', 'SystemError',
     '{} in {}: the stream says it wets {} m2 and the face it flow'),
    ('g4domain', 'CoupledModel._check_cell_inventories', 'Unfit',
     '{} in {}: this reads one composition for the whole body, and'),
    ('g4domain', 'CoupledModel._check_reaction_species', 'SystemError',
     "the reaction set uses {}, which is in no body's mixture and "),
    ('g4domain', 'CoupledModel._check_mesh_contacts', 'SystemError',
     'Contact {} / {}: {} is an imported surface mesh, and what it'),
    ('g4domain', 'CoupledModel._check_stack_contacts', 'NeedsInput',
     'Contact {} / {}: nothing says which face of {} it touches. I'),
    ('g4domain', 'CoupledModel._check_stack_contacts', 'SystemError',
     'Contact {} / {}: {} meets {} {}, and {} solves {} as a profi'),
    ('g4domain', 'CoupledModel._check_stated_interfaces', 'SystemError',
     'Interface {}: the geometry states that {} and {} share this '),
    ('g4domain', 'CoupledModel._check_unmeasured_contacts', 'SystemError',
     'Contact {} / {}: the two may touch, and {} would carry nothi'),
    ('g4domain', 'CoupledModel._contacts_at', 'SystemError',
     'Cannot resolve contact geometry at t={}: {}'),
    ('g4domain', 'CoupledModel._order_sources', 'SystemError',
     'Algebraic domain source cycle: {}'),
    ('g4domain', 'CoupledModel.claim', 'Unfit',
     'two domains both want to own {} in {}: {} and {}. Only one m'),
    ('g4domain', 'CoupledModel.configure', 'SystemError',
     'no body has any matter in it, so there is nothing to evolve.'),
    ('g4domain', 'CoupledModel.temperature', 'SystemError',
     'invalid external temperature for {}'),
    ('g4domain', 'CoupledModel.temperature', 'SystemError',
     '{}: unknown temperature reduction {}. Choose one of {}.'),
    ('g4domain', 'Domain.check_reads', 'NeedsInput',
     '{} in {}: {}'),
    ('g4domain', 'Domain.check_reads', 'NeedsInput',
     '{} in {}: nothing gives {} a {} - the method states none and'),
    ('g4domain', 'HeatStack1D._face_condition', 'SystemError',
     '{}: the {} face is both cooled by a stream and held at {}_te'),
    ('g4domain', 'HeatStack1D._fixed_face', 'SystemError',
     '{} must be finite and nonnegative; zero means insulated'),
    ('g4domain', 'HeatStack1D.claim', 'SystemError',
     '{}: unknown temperature reduction {}. Choose one of {}.'),
    ('g4domain', 'HeatStack1D.contact_face', 'SystemError',
     "Contact {} / {}: {} meets {} {}, which is the {} of {}'s pro"),
    ('g4domain', 'HeatStack1D.contact_face', 'SystemError',
     "{} in {}: contact_face must be 'auto', 'front' or 'back', no"),
    ('g4domain', 'HeatStack1D.cooled_face', 'SystemError',
     "{}: cooled_face must be 'none', 'front' or 'back', not {}"),
    ('g4domain', 'MaterialLocal._law', 'SystemError',
     "{}: mixture_law must be 'parallel' (a mole-fraction average,"),
    ('g4domain', 'MaterialLocal.check', 'NeedsInput',
     '{}: every species needs a positive {}. A zero would make a c'),
    ('g4domain', 'MaterialLocal.check', 'Unfit',
     '{}: this reads what each cell is made of, and {} holds one c'),
    ('g4domain', 'PointKinetics._generation', 'SystemError',
     'point kinetics: generation_time {} s - the prompt neutron ge'),
    ('g4domain', 'PointKinetics._groups', 'SystemError',
     'point kinetics holds six delayed groups, claimed before any '),
    ('g4domain', 'PointKinetics._groups', 'SystemError',
     'point kinetics was handed beta_groups ({}) and lambda_groups'),
    ('g4domain', 'PointKinetics._groups', 'SystemError',
     'point kinetics was handed beta_groups {}: each beta_i is zer'),
    ('g4domain', 'PointKinetics._groups', 'SystemError',
     'point kinetics was handed lambda_groups {}: each decay const'),
    ('g4domain', 'SpeciesCellTransport._boundary', 'SystemError',
     '{}: {}_boundary must be one of {}, not {}.'),
    ('g4domain', 'SpeciesCellTransport._diffusivities', 'SystemError',
     '{}: a diffusivity cannot be negative. A negative one would m'),
    ('g4domain', 'SpeciesCellTransport.check', 'SystemError',
     '{} in {}: the flow enters through the {} face at {} m/s, and'),
    ('g4domain', 'SpeciesCellTransport.check', 'SystemError',
     '{}: inlet_temperature must be finite and nonnegative.'),
    ('g4domain', 'SpeciesCellTransport.check', 'Unfit',
     '{} in {}: this moves material from one cell to the next, and'),
    ('g4domain', 'SpeciesCells._volumes', 'Unfit',
     '{} in {}: an inventory per cell needs cells to hold it, and '),
    ('g4domain', 'SpeciesCells._weights', 'SystemError',
     '{} in {}: initial_profile came out {} at x={}. A concentrati'),
    ('g4domain', 'SpeciesCells._weights', 'SystemError',
     '{} in {}: initial_profile is zero in every cell, which would'),
    ('g4domain', 'SpeciesCells.check', 'SystemError',
     '{} in {}: the body has no volume to hold anything in ({} m3)'),
    ('g4domain', 'SpeciesCells.check', 'SystemError',
     '{} in {}: the mesh the temperature is solved on holds {} m3 '),
    ('g4domain', '_by_species', 'NeedsInput',
     '{}: {} is missing {}. Every species in the study needs one, '),
    ('g4domain', '_by_species', 'SystemError',
     '{}: {} - {}'),
    ('g4domain', '_by_species', 'SystemError',
     '{}: {} names {}, which is not a species in this study. It ha'),
    ('g4elec', 'JouleSpatial.check', 'NeedsInput',
     '{} in {}: a current running along the body needs to know how'),
    ('g4elec', 'JouleSpatial.check', 'NeedsInput',
     '{} in {}: a voltage drive needs a voltage. State it, or driv'),
    ('g4elec', 'JouleSpatial.check', 'SystemError',
     '{} in {}: a current running radially through a solid {} body'),
    ('g4elec', 'JouleSpatial.check', 'SystemError',
     '{}: direction is {}, not {}.'),
    ('g4elec', 'JouleSpatial.check', 'SystemError',
     '{}: drive is {}, not {}.'),
    ('g4elec', 'JouleSpatial.check', 'Unfit',
     '{} in {}: a sphere has no length for a current to run along.'),
    ('g4elec', 'JouleSpatial.check', 'Unfit',
     "{} in {}: this puts each cell's heat into that cell, so {} h"),
    ('g4matter', 'GasReleaseBooth.check', 'NeedsInput',
     '{} in {}: it makes its gas per displacement (appm_per_dpa), '),
    ('g4mech', 'ContactElastic1D._sides', 'NeedsInput',
     '{}: nothing says which face of {} touches {}, so there is no'),
    ('g4mech', 'ContactElastic1D._sides', 'SystemError',
     '{}: {} and {} both touch through the same kind of face, so n'),
    ('g4mech', 'ContactElastic1D._surface', 'NeedsInput',
     '{} on {} / {}: a contact conducts through the asperities tha'),
    ('g4mech', 'ContactElastic1D._thickness', 'Unfit',
     '{}: {} is solved as one temperature, so it has no thickness '),
    ('g4mech', 'ContactElastic1D.check', 'NeedsInput',
     '{}: contact is between two bodies that touch, and the bodies'),
    ('g4mech', 'ContactElastic1D.check', 'SystemError',
     '{}: {} meets {} {}, and the thickness a contact pressure act'),
    ('g4mech', 'ThermalStressFree._constants_known', 'NeedsInput',
     '{} in {}: nothing gives {} a {} - the method states none and'),
    ('g4mech', 'ThermalStressGradient._one_expansion', 'SystemError',
     '{} in {}: the mechanics uses a {} of {} and the gap on this '),
    ('g4mech', 'ThermalStressGradient.check', 'Unfit',
     '{} in {}: this is the stress a temperature gradient through '),
    ('g4physics', 'DecayChain._half_life', 'SystemError',
     "line {}: {} is not a half-life. Write '6.007 h', '30 s' or '"),
    ('g4physics', 'DecayChain._half_life', 'SystemError',
     'line {}: {} is not a number'),
    ('g4physics', 'DecayChain.configure', 'NeedsInput',
     'list at least one nuclide'),
    ('g4physics', 'DecayChain.configure', 'SystemError',
     "line {}: expected 'name = half-life'"),
    ('g4physics', 'DecayChain.configure', 'SystemError',
     "line {}: expected 'parent -> daughter : ratio'"),
    ('g4physics', 'DecayChain.configure', 'SystemError',
     'line {}: {} is not a branching ratio'),
    ('g4physics', 'DecayChain.configure', 'SystemError',
     'line {}: {} is not in the nuclide list'),
    ('g4physics', 'DecayChain.configure', 'SystemError',
     'the branching ratios out of {} add up to {}, not 1. Add the '),
    ('g4physics', 'DecayChain.configure', 'SystemError',
     '{} has a starting inventory but is not in the nuclide list'),
    ('g4physics', 'DecayChain.configure', 'SystemError',
     '{} is listed twice'),
    ('g4physics', 'Radiolysis.configure', 'NeedsInput',
     'give at least one G value'),
    ('g4physics', 'ReactionNetwork.configure', 'NeedsInput',
     'list at least one species'),
    ('g4physics', 'ReactionNetwork.configure', 'SystemError',
     'a G value is given for {}, which is not in the species list'),
    ('g4physics', 'ReactionNetwork.configure', 'SystemError',
     'listed twice: {}'),
    ('g4physics', 'ReactionNetwork.configure', 'SystemError',
     '{} appears in a reaction but is not in the species list. Kno'),
    ('g4physics', 'ReactionNetwork.configure', 'SystemError',
     '{} is listed as driven but is not in the species list'),
    ('g4physics', '_parse_options', 'SystemError',
     'line {}: {} is not a number'),
    ('g4physics', '_parse_options', 'SystemError',
     "line {}: {} should look like 'k=1e3'"),
    ('g4physics', '_parse_side', 'SystemError',
     'line {}: empty term in {}'),
    ('g4physics', '_parse_side', 'SystemError',
     "line {}: {} is not a species term. Write them like 'OH', '2 "),
    ('g4physics', 'parse_reactions', 'SystemError',
     "line {}: a reversible step needs 'kf=' and 'kr='"),
    ('g4physics', 'parse_reactions', 'SystemError',
     "line {}: missing 'kr=' for the reverse direction"),
    ('g4physics', 'parse_reactions', 'SystemError',
     "line {}: no arrow. A reaction looks like 'A + B -> C ; k=1e3"),
    ('g4physics', 'parse_reactions', 'SystemError',
     'line {}: the reaction has no species'),
]


if __name__ == "__main__":
    program = unittest.main(exit=False, verbosity=1)
    if program.result.wasSuccessful():
        print("\nTHE RESOLVER GOES BACK ON WHAT THE COMPILER REFUSES")
    sys.exit(0 if program.result.wasSuccessful() else 1)
