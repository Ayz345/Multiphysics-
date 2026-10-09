"""
A saved study reopens as the study that was saved (stage 5d).

The rule: resolving a study that is already resolved changes nothing. What a
file states is kept - through the app, a script or a test alike, because
reading the file is what keeps it - unless the user changes what it depends
on, and then what changed is said.

Three resolver defects, all in the first commit, broke it for 26 of the 27
shipped studies the first time anything re-resolved them
(`problems_stage5d_start.md`): an empty `where`, which means every body, was
read as one place and the domain narrowed to the bodies a question named;
what a file's domain reads and the file left unfed was filled from the
catalogue's defaults; and nothing a script loaded was kept at all. Every test
here fails on that resolver unless it says otherwise. `reopen_sweep.py` asks
the same of every shipped file; these are the cases, one at a time.

No solver, no display.
"""

import json
import os
import random
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4catalog            # noqa: E402
import g4compile            # noqa: E402
import g4study              # noqa: E402
import reopen_sweep         # noqa: E402


def study_file(name):
    folder = "studies" if name[:2].isdigit() else os.path.join("examples", "engines")
    return os.path.join(ROOT, folder, name + ".json")


def loaded(name):
    study = g4study.Study.load(study_file(name))
    spec = study.spec()
    return study, spec, g4catalog.SystemView(spec)


def stated(study):
    return [(d.capability, d.method, list(d.where), dict(d.params))
            for d in study.domains]


def fingerprint(study, spec):
    got = reopen_sweep.compiled(study, spec)
    return {key: got.get(key) for key in ("error", "wired", "domains", "blocks",
                                          "wiring")}


class ResolvingAResolvedStudyChangesNothing(unittest.TestCase):

    def test_the_three_that_were_refused_compile_as_they_were_saved(self):
        for name in ("05_dry_cask", "08_electrolyzer", "11_heart"):
            with self.subTest(study=name):
                study, spec, view = loaded(name)
                before = fingerprint(study, spec)
                self.assertTrue(before["wired"])
                study.resolve(view)
                self.assertEqual(fingerprint(study, spec), before)

    def test_every_domain_is_the_one_the_file_stated(self):
        for name in ("05_dry_cask", "08_electrolyzer", "10_gas_turbine",
                     "11_heart", "15_chip", "18_hypersonic", "19_satellite",
                     "20_ev_crash"):
            with self.subTest(study=name):
                study, _spec, view = loaded(name)
                before = stated(study)
                study.resolve(view)
                self.assertEqual(stated(study), before)

    def test_a_whole_model_domain_is_not_narrowed_to_the_bodies_asked_about(self):
        # 11's membrane model is on every cell; its goals name the first and
        # the last, and the resolver used to leave it on those two - cells 2
        # to 5 then never fired.
        study, _spec, view = loaded("11_heart")
        study.resolve(view)
        self.assertEqual(study.domain("electrophysiology").where, [])
        study, _spec, view = loaded("05_dry_cask")
        study.resolve(view)
        self.assertEqual(study.domain("heat").where, [])

    def test_a_driver_default_does_not_displace_the_loads_a_file_states(self):
        # 19: a 0 W heat load adopted on every body took the place of the
        # stated 120, 40 and 6 W, and the avionics ran at 18.9 K, not 200.3.
        study, spec, view = loaded("19_satellite")
        study.resolve(view)
        self.assertIsNone(study.domain("heat_load"))
        plan = g4compile.compile_study(study, spec)
        loads = sorted(c.src for c in plan.model.connections
                       if c.src.startswith("load_heat_load"))
        self.assertEqual(len(loads), 3, loads)
        self.assertFalse([n for n in plan.notes if "reads heat_source" in n])

    def test_twice_is_once_and_says_the_same(self):
        for name in ("08_electrolyzer", "09_wind_farm", "19_satellite"):
            with self.subTest(study=name):
                study, _spec, view = loaded(name)
                for domain in study.domains:
                    domain.pinned = True    # as the app's Open study used to
                study.resolve(view)
                once = (study.to_dict(), list(study.notes))
                study.resolve(view)
                self.assertEqual((study.to_dict(), list(study.notes)), once)

    def test_the_damage_does_not_come_back_through_a_save(self):
        for name in ("05_dry_cask", "08_electrolyzer", "11_heart"):
            with self.subTest(study=name):
                study, spec, view = loaded(name)
                before = fingerprint(study, spec)
                study.resolve(view)
                path = os.path.join(tempfile.mkdtemp(), name + ".json")
                study.save(path, spec)
                again = g4study.Study.load(path)
                self.assertEqual(fingerprint(again, again.spec()), before)
                again.resolve(g4catalog.SystemView(again.spec()))
                self.assertEqual(fingerprint(again, again.spec()), before)


class ReadingAFileIsWhatKeepsIt(unittest.TestCase):

    def test_a_script_gets_the_study_the_app_gets(self):
        # Study.load pinned nothing, so load-then-resolve rebuilt every study
        # from its goals: 1 of the 44 shipped files came back.
        study, spec, view = loaded("15_chip")
        before = fingerprint(study, spec)
        study.resolve(view)
        self.assertEqual(fingerprint(study, spec), before)
        self.assertFalse(study.engine_uses)     # no Geant4 run the file never had

    def test_the_pin_mark_is_written_back_as_it_was_read(self):
        # A pin mark decides what the next resolve does, so a save that turns
        # one on is a file that changed. Reading keeps; the mark is the user's.
        data = reopen_sweep.read(study_file("08_electrolyzer"))
        study = g4study.Study.from_dict(data)
        study.resolve(g4catalog.SystemView(study.spec()))
        self.assertEqual(study.to_dict()["domains"], data["domains"])
        data = reopen_sweep.read(study_file("pellet_study"))
        study = g4study.Study.from_dict(data)
        study.resolve(g4catalog.SystemView(study.spec()))
        self.assertEqual(study.to_dict()["engines"], data["engines"])

    def test_the_file_format_did_not_change(self):
        # Both directions: a file from before this stage reads as it did, and
        # one written now holds nothing the old reader does not know. A guard:
        # it passes on the old code too.
        data = reopen_sweep.read(study_file("08_electrolyzer"))
        written = g4study.Study.from_dict(data).to_dict()
        self.assertEqual(sorted(written), sorted(data))
        self.assertEqual(sorted(written["domains"][0]), sorted(data["domains"][0]))

    def test_a_domain_made_in_this_session_is_still_worked_out_again(self):
        # Passes on the old resolver: what the resolver adopts stays its own.
        self.assertFalse(g4study.Domain("heat", "lumped").kept())
        self.assertTrue(g4study.Domain("heat", "lumped", pinned=True).kept())
        self.assertTrue(g4study.Domain.from_dict(
            {"capability": "heat", "method": "lumped"}).kept())

    def test_a_stated_answer_comes_back_as_the_record_it_was_given_in(self):
        data = reopen_sweep.read(study_file("fuelrod_study"))
        study = g4study.Study.from_dict(data)
        study.resolve(g4catalog.SystemView(study.spec()))
        self.assertEqual([o.to_dict() for o in study.open if o.answered()],
                         [o for o in data["open"] if o["answer"] is not None])

    def test_two_domains_of_one_capability_each_keep_their_bodies(self):
        study, _spec, view = loaded("fuelrod_study")
        before = stated(study)
        self.assertEqual([d[0] for d in before].count("heat"), 2)
        study.resolve(view)
        self.assertEqual(stated(study), before)


class WhatAFileLeftUnfedStaysUnfedAndIsSaid(unittest.TestCase):

    def test_it_is_named_once_and_without_resolving(self):
        study, _spec, view = loaded("08_electrolyzer")
        rows = [(d.capability, q, places) for d, q, places in study.left_unfed(view)]
        self.assertIn(("reliability", "fatigue_usage", ["Stack"]), rows)
        self.assertEqual(len(rows), len(set((c, q) for c, q, _p in rows)))
        study.resolve(view)
        study.resolve(view)
        said = [n for n in study.notes if "fatigue_usage" in n]
        self.assertEqual(len(said), 1, study.notes)
        plan = g4compile.compile_study(study, study.spec())
        self.assertEqual(len([n for n in plan.notes
                              if "fatigue_usage in Stack" in n]), 1, plan.notes)
        # Its mass_flow is fed by the file's load since M0b, so it is not said
        # as unfed (it was, once, by either name).
        self.assertEqual([n for n in plan.notes if "mass_flow in Stack" in n], [])
        self.assertFalse([n for n in plan.notes if "reading moles" in n])
        self.assertIn("Stack", said[0])
        self.assertIn(study.domain("reliability").label(), said[0])
        self.assertIsNone(study.domain("fatigue"))

    def test_a_goal_on_the_same_quantity_is_another_asker(self):
        # The three scratch designs of this hold keyed it on the quantity and
        # the body, and a goal added later on the same pair was swallowed: no
        # owner, no question, and a study that still read as wired.
        for name, quantity, where in (("09_wind_farm", "temperature", "T1"),
                                      ("05_dry_cask", "dpa", "Fuel"),
                                      ("03_repository", "neutron_flux", "Waste")):
            with self.subTest(study=name):
                study, _spec, view = loaded(name)
                before = stated(study)
                study.goals.append(g4study.Goal(quantity=quantity, where=[where],
                                                id=study.next_goal_id()))
                study.resolve(view)
                owner = reopen_sweep.owner_of(study, quantity, where, view)
                asked = [o for o in study.open
                         if (o.quantity, o.where) == (quantity, where)]
                self.assertTrue(owner or asked, f"{quantity}@{where} was swallowed")
                self.assertEqual(stated(study)[:len(before)], before)

    def test_changing_the_method_works_out_what_it_reads_and_says_so(self):
        study, _spec, view = loaded("09_wind_farm")
        stress = study.domain("thermal_stress")
        self.assertTrue([r for r in study.left_unfed(view) if r[0] is stress])
        was = stress.method
        stress.method, stress.pinned = "gradient_1d", True
        study.resolve(view)
        self.assertIsNotNone(study.domain("heat"))      # its temperature, now
        self.assertTrue([n for n in study.notes
                         if stress.label() in n and "method has been changed" in n])
        stress.method = was                             # and back: held again
        study.resolve(view)
        self.assertIsNone(study.domain("heat"))

    def test_a_goal_extends_a_stated_domain_and_is_said_every_time(self):
        # On the Rod, a solid: since M0b 01's Core states it is a liquid, and
        # a stress goal on it is asked, not extended to (the next test).
        study, _spec, view = loaded("01_msr")
        stress = study.domain("thermal_stress")
        was = list(stress.where)
        self.assertNotIn("Rod", was)
        others = [d for d in stated(study) if d[0] != "thermal_stress"]
        study.goals.append(g4study.Goal(quantity="stress_vm", where=["Rod"],
                                        id=study.next_goal_id()))
        study.resolve(view)
        self.assertEqual(stress.where, was + ["Rod"])
        once = (study.to_dict(), list(study.notes))
        self.assertTrue([n for n in study.notes
                         if stress.label() in n and "Rod" in n])
        study.resolve(view)
        self.assertEqual((study.to_dict(), list(study.notes)), once)
        self.assertEqual([d for d in stated(study)[:len(others) + 1]
                          if d[0] != "thermal_stress"], others)

    def test_a_stress_goal_on_a_liquid_is_asked_not_extended_to(self):
        # 01's Core states it is a liquid (M0b): a solid's stress method is not
        # stretched over it; the goal is an open question.
        study, _spec, view = loaded("01_msr")
        stress = study.domain("thermal_stress")
        was = list(stress.where)
        study.goals.append(g4study.Goal(quantity="stress_vm", where=["Core"],
                                        id=study.next_goal_id()))
        study.resolve(view)
        self.assertEqual(stress.where, was)
        self.assertTrue([o for o in study.open if not o.answered()
                         and (o.quantity, o.where) == ("stress_vm", "Core")])

    def test_what_is_held_does_not_depend_on_the_order_things_are_listed_in(self):
        study, spec, view = loaded("08_electrolyzer")
        held = sorted((d.capability, q, tuple(p)) for d, q, p in study.left_unfed(view))
        before = fingerprint(study, spec)
        for seed in range(4):
            shuffled, spec, view = loaded("08_electrolyzer")
            random.Random(seed).shuffle(shuffled.domains)
            random.Random(seed).shuffle(shuffled.goals)
            self.assertEqual(sorted((d.capability, q, tuple(p)) for d, q, p
                                    in shuffled.left_unfed(view)), held)
            shuffled.resolve(view)
            self.assertEqual(fingerprint(shuffled, spec), before)


class AnEditUndoneIsUndone(unittest.TestCase):
    """What is held is decided by the study as it stands, never by the path
    taken to it (the second review, G1 to G3)."""

    def test_a_method_changed_and_changed_back_is_the_study_it_was(self):
        # The question recorded while the method was changed counted as "on
        # record", so the read was no longer held, so it was asked again: a
        # heat load adopted for good, and the hold's line gone without a word.
        for name in ("19_satellite", "05_dry_cask"):
            with self.subTest(study=name):
                study, _spec, view = loaded(name)
                heat = study.domain("heat")
                before = [d[:3] for d in stated(study)]
                held = [(d.capability, q, p) for d, q, p in study.left_unfed(view)]
                self.assertTrue([h for h in held if h[0] == "heat"])
                heat.method, heat.pinned = "stack_1d", True
                study.resolve(view)
                self.assertNotEqual([d[:3] for d in stated(study)], before)
                heat.method = "lumped"
                study.resolve(view)
                study.resolve(view)
                self.assertEqual([d[:3] for d in stated(study)], before)
                self.assertEqual([(d.capability, q, p)
                                  for d, q, p in study.left_unfed(view)], held)
                self.assertTrue([n for n in study.notes
                                 if n.startswith(heat.label()) and "heat_source" in n])
                self.assertFalse([o for o in study.open if not o.answered()
                                  and o.quantity == "heat_source"])

    def test_a_question_the_file_holds_is_still_asked(self):
        # The other half of the same test: a read the file has a question on
        # was never left unfed, and stays a question through any number of
        # resolves - it does not turn into a hold once the session rewrote it.
        study, _spec, view = loaded("08_electrolyzer")
        reliability = study.domain("reliability")
        study.open.append(g4study.Open.from_dict({
            "quantity": "fatigue_usage", "where": "Stack", "blocking": False,
            "why": g4study.Study._needs_it(reliability), "kind": "choice"}))
        for _ in range(3):
            study.resolve(view)
            self.assertFalse([r for r in study.left_unfed(view)
                              if r[1] == "fatigue_usage"])
            # Walked like any read: here the catalogue can answer it.
            self.assertTrue(
                [o for o in study.open if o.quantity == "fatigue_usage"]
                or reopen_sweep.owner_of(study, "fatigue_usage", "Stack", view))

    def test_a_goal_added_and_removed_leaves_the_domain_where_it_was(self):
        study, _spec, view = loaded("01_msr")
        stress = study.domain("thermal_stress")
        was = list(stress.where)
        goal = g4study.Goal(quantity="stress_vm", where=["Rod"],
                            id=study.next_goal_id())
        study.goals.append(goal)
        study.resolve(view)
        self.assertEqual(stress.where, was + ["Rod"])
        study.goals.remove(goal)
        study.resolve(view)
        self.assertEqual(stress.where, was)
        self.assertFalse([n for n in study.notes if n.startswith(stress.label())])

    def test_neither_of_two_domains_of_one_capability_is_extended(self):
        # 02 sets gas release up twice, on Armour and on Breeder, each with
        # its own constants. A goal in Heatsink extended whichever was listed
        # first. Now neither: it is asked, and said.
        for order in (0, 1):
            study, _spec, view = loaded("02_fusion")
            if order:
                study.domains.reverse()
            before = stated(study)
            study.goals.append(g4study.Goal(quantity="gas_produced",
                                            where=["Heatsink"], id="g99"))
            study.resolve(view)
            self.assertEqual(stated(study)[:len(before)], before)
            self.assertTrue([o for o in study.open if not o.answered()
                             and (o.quantity, o.where) == ("gas_produced", "Heatsink")])
            self.assertTrue([n for n in study.notes if "neither was extended" in n])


class WhatTheUserSaidStaysSaid(unittest.TestCase):
    """The third review: H1 and H2."""

    def test_a_body_named_by_hand_is_not_taken_back_with_the_goal(self):
        # Three clicks: a goal extends the stress domain to the Rod (Core
        # until M0b made it a liquid); the user confirms [Vessel, Rod] in "Add
        # a phenomenon"; the goal is removed. The Rod went with the goal,
        # unnamed: `extended` still listed it.
        study, _spec, view = loaded("01_msr")
        stress = study.domain("thermal_stress")
        goal = g4study.Goal(quantity="stress_vm", where=["Rod"], id="g99")
        study.goals.append(goal)
        study.resolve(view)
        self.assertEqual(stress.extended, ["Rod"])
        stress.where, stress.pinned = ["Vessel", "Rod"], True   # the dialog
        self.assertEqual(stress.extended, [])
        study.resolve(view)
        study.goals.remove(goal)
        study.resolve(view)
        self.assertEqual(stress.where, ["Vessel", "Rod"])
        self.assertTrue([n for n in study.notes if n.startswith(stress.label())
                         and "Vessel, Rod" in n])

    def test_after_a_save_the_session_is_the_study_the_file_is(self):
        # A goal added, saved, removed: the file states the domain on both
        # bodies, and the session that wrote it used to take one back.
        study, spec, view = loaded("01_msr")
        goal = g4study.Goal(quantity="stress_vm", where=["Rod"], id="g99")
        study.goals.append(goal)
        study.resolve(view)
        self.assertIn("Rod", study.domain("thermal_stress").where)
        path = os.path.join(tempfile.mkdtemp(), "saved.json")
        study.save(path, spec)
        again = g4study.Study.load(path)
        for one in (study, again):
            one.goals = [g for g in one.goals if g.id != "g99"]
            one.resolve(view)
        self.assertEqual(study.to_dict(), again.to_dict())
        self.assertEqual(study.notes, again.notes)
        # and a method changed, saved, changed back
        study, spec, view = loaded("19_satellite")
        heat = study.domain("heat")
        heat.method, heat.pinned = "stack_1d", True
        study.resolve(view)
        study.save(path, spec)
        again = g4study.Study.load(path)
        for one in (study, again):
            one.domain("heat").method = "lumped"
            one.resolve(view)
        self.assertEqual(stated(study), stated(again))
        self.assertEqual(study.notes, again.notes)


class AQuestionTheFileRecordsIsItsAuthors(unittest.TestCase):
    """The fourth review, J1: every study made in the app lost these."""

    def made_and_saved(self, name):
        made = reopen_sweep.stripped(study_file(name))
        spec = made.spec()
        made.resolve(g4catalog.SystemView(spec))
        path = os.path.join(tempfile.mkdtemp(), name + ".json")
        made.save(path, spec)
        return made, path

    def test_a_driver_question_outlives_the_default_becoming_a_statement(self):
        for name in ("01_msr", "04_proton_therapy", "05_dry_cask"):
            with self.subTest(study=name):
                made, path = self.made_and_saved(name)
                asked = [o.to_dict() for o in made.open if not o.answered()]
                self.assertTrue(asked)
                back = g4study.Study.load(path)
                back.resolve(g4catalog.SystemView(back.spec()))
                self.assertEqual([o.to_dict() for o in back.open
                                  if not o.answered()], asked)
                again = os.path.join(tempfile.mkdtemp(), name + ".json")
                back.save(again, back.spec())
                with open(path, "rb") as a, open(again, "rb") as b:
                    self.assertEqual(a.read(), b.read())
                made.resolve(g4catalog.SystemView(made.spec()))   # the session too
                self.assertEqual([o.to_dict() for o in made.open
                                  if not o.answered()], asked)

    def test_a_question_something_else_now_answers_goes_and_is_named(self):
        made, path = self.made_and_saved("01_msr")
        back = g4study.Study.load(path)
        view = g4catalog.SystemView(back.spec())
        hole = next(o for o in back.open if not o.answered() and o.provisional
                    and o.quantity == "heat_source")
        chosen = hole.provisional.split("/")[0]
        back.domains = [d for d in back.domains if d.capability != chosen]
        other = next(c for c, m in back._candidates("heat_source", hole.where, view)
                     if c.id != chosen and m.ready())
        method = next(m for m in other.methods if m.ready())
        back.domains.append(g4study.Domain(
            other.id, method.id, [hole.where],
            {p.name: p.default for p in method.params}, pinned=True))
        back.resolve(view)
        self.assertFalse([o for o in back.open if not o.answered() and
                          (o.quantity, o.where) == ("heat_source", hole.where)])
        said = [n for n in back.notes
                if n.startswith(f"heat_source in {hole.where}") and "went with it" in n]
        self.assertEqual(len(said), 1, back.notes)

    def test_a_kept_question_says_the_method_now_in_force(self):
        # The fifth review, K1: the page marks `provisional` as the standing
        # choice, and it went on saying "profile" over a load switched to
        # "stated".
        made, path = self.made_and_saved("01_msr")
        back = g4study.Study.load(path)
        load = back.domain("heat_load")
        self.assertEqual(load.method, "profile")
        load.method, load.pinned = "stated", True
        back.resolve(g4catalog.SystemView(back.spec()))
        hole = next(o for o in back.open if o.quantity == "heat_source"
                    and not o.answered())
        self.assertEqual(hole.provisional, "heat_load/stated")

    def test_the_account_names_a_domain_that_makes_what_a_mixture_would(self):
        # K2: `system` is the fallback, not the first answer.
        study, _spec, view = loaded("17_pressure_vessel")
        method = g4catalog.capability("material_state").method("local_mixture")
        study.domains.append(g4study.Domain(
            "material_state", "local_mixture", ["Vessel"],
            {p.name: p.default for p in method.params}, pinned=True))
        study.resolve(view)
        sources = {c.source for c in study.couplings
                   if (c.quantity, c.where) == ("conductivity", "Vessel")}
        self.assertEqual(sources, {"domain:material_state"})

    def test_a_made_study_gives_one_account_whichever_way_it_arrived(self):
        # godiva: a whole-model heat domain adopted for a question about the
        # model listed no coupling from the mixture; read back, it listed two.
        made, path = self.made_and_saved("godiva_study")
        back = g4study.Study.load(path)
        back.resolve(g4catalog.SystemView(back.spec()))
        self.assertEqual([c.to_dict() for c in back.couplings],
                         [c.to_dict() for c in made.couplings])


class HowTheKeepTravels(unittest.TestCase):
    """`stated` is read from a file, never written, and ignored by `to_dict`.
    A clone that lost it would re-create stage 5c's drift inside a sweep."""

    def test_it_is_set_by_reading_kept_by_copying_and_never_written(self):
        import copy
        study, _spec, _view = loaded("08_electrolyzer")
        document = study.to_dict()
        self.assertNotIn("stated", json.dumps(document))
        for clone in (copy.copy(study.domains[0]), copy.deepcopy(study).domains[0],
                      g4study.Study.from_dict(document).domains[0]):
            self.assertEqual(clone.stated, study.domains[0].stated)
            self.assertTrue(clone.kept())
        self.assertTrue(copy.deepcopy(study).open == [] or
                        all(o.stated for o in copy.deepcopy(study).open))

    def test_every_clone_the_app_makes_resolves_like_its_original(self):
        # The two places a study is cloned: the study types' `_copy`, which
        # every sweep, ladder and sample goes through, and autofill's deepcopy.
        import copy
        import g4studytypes
        for name in ("08_electrolyzer", "19_satellite", "pellet_study"):
            with self.subTest(study=name):
                study, spec, view = loaded(name)
                before = fingerprint(study, spec)
                for clone in (g4studytypes._copy(study), copy.deepcopy(study)):
                    clone.resolve(view)
                    self.assertEqual(fingerprint(clone, spec), before)

    def test_a_clone_of_a_study_made_in_this_session_resolves_like_it_too(self):
        import g4studytypes
        study = reopen_sweep.stripped(study_file("09_wind_farm"))
        spec = study.spec()
        view = g4catalog.SystemView(spec)
        study.resolve(view)
        before = fingerprint(study, spec)
        clone = g4studytypes._copy(study)
        clone.resolve(view)
        self.assertEqual(fingerprint(clone, spec), before)

    def test_a_study_built_in_code_and_never_saved_is_still_worked_out_again(self):
        # The one asymmetry left, and a decision: domains written by hand
        # without a pin, in a study no file ever held, are the resolver's to
        # re-derive, as they always were. Passes on the old resolver.
        study, _spec, view = loaded("09_wind_farm")
        mine = g4study.Domain("heat", "lumped", ["T1"])
        study.domains = [mine]
        study.resolve(view)
        self.assertNotIn(mine, study.domains)


class AnAnswerIsKeptOrItsGoingIsSaid(unittest.TestCase):

    def test_an_answer_something_now_produces_goes_and_is_named(self):
        # fuelrod's pellet is stated at 250 W. Adding a heat load to it took
        # the 250 W away without a word, and the run used the load's default.
        study, _spec, view = loaded("fuelrod_study")
        method = g4catalog.capability("heat_load").method("profile")
        study.domains.append(g4study.Domain(
            "heat_load", "profile", ["Fuel"],
            {p.name: p.default for p in method.params}, pinned=True))
        study.resolve(view)
        self.assertFalse([o for o in study.open
                          if (o.quantity, o.where) == ("heat_source", "Fuel")])
        said = [n for n in study.notes if n.startswith("heat_source in Fuel")]
        self.assertEqual(len(said), 1, study.notes)
        self.assertIn("250.0", said[0])
        self.assertIn("went with it", said[0])
        self.assertTrue([o for o in study.open        # the cladding's stays
                         if (o.quantity, o.where) == ("heat_source", "Clad")])

    def test_an_answer_nothing_asks_about_is_still_the_authors(self):
        # Passes on the old resolver only where an engine read the answer.
        study, _spec, view = loaded("fuelrod_study")
        study.open.append(g4study.Open(quantity="dose_rate", where="Clad",
                                       answer=2.5, why="measured"))
        study.resolve(view)
        study.resolve(view)
        kept = [o for o in study.open if o.quantity == "dose_rate"]
        self.assertEqual([(o.where, o.answer, o.why) for o in kept],
                         [("Clad", 2.5, "measured")])


class TheRuleDoesNotDependOnWhatWasImportedFirst(unittest.TestCase):

    def test_a_bare_process_holds_what_this_one_holds(self):
        # What a method provides is merged in as its backend registers. Who
        # owns what is read before the walk asks the catalogue anything, so
        # in a process that had imported only the catalogue and the study the
        # first version of this rule held a read this process did not
        # (the review's probe P5, on 01_msr).
        import subprocess
        script = (
            "import json, sys; sys.path.insert(0, %r)\n"
            "import g4catalog, g4study\n"
            "s = g4study.Study.load(%r)\n"
            "v = g4catalog.SystemView(s.spec())\n"
            "held = [[d.capability, q, p] for d, q, p in s.left_unfed(v)]\n"
            "s.resolve(v)\n"
            "print(json.dumps([held, s.notes, s.to_dict()['domains']]))\n"
            % (ROOT, study_file("01_msr")))
        bare = json.loads(subprocess.run(
            [sys.executable, "-c", script], capture_output=True, text=True,
            check=True, cwd=ROOT).stdout)
        study, _spec, view = loaded("01_msr")
        held = [[d.capability, q, p] for d, q, p in study.left_unfed(view)]
        study.resolve(view)
        self.assertEqual(bare, [held, study.notes, study.to_dict()["domains"]])


class ASaveWritesTheFileItRead(unittest.TestCase):

    def test_a_mixture_is_written_with_the_fractions_it_was_read_with(self):
        # Reading normalises, and fractions that sum to one only to rounding
        # came back a unit in the last place away: six studies changed on
        # every save, and 11 took two saves to settle.
        import g4molecule
        for name in ("01_msr", "11_heart", "13_bioreactor"):
            data = reopen_sweep.read(study_file(name))
            for region, body in data["model"]["regions"].items():
                written = body.get("mixture")
                if not written:
                    continue
                with self.subTest(study=name, body=region):
                    mixture = g4molecule.Mixture.from_dict(written)
                    self.assertEqual(mixture.to_dict(), written)
                    again = g4molecule.Mixture.from_dict(mixture.to_dict())
                    self.assertEqual(again.to_dict(), written)
                    # What is computed with is what it always was.
                    total = sum(x for _n, x in written["components"])
                    self.assertEqual([x for _m, x in mixture.components],
                                     [x / total for _n, x in written["components"]])

    def test_a_mixture_that_was_changed_is_written_as_it_now_is(self):
        import g4molecule
        written = reopen_sweep.read(study_file("11_heart"))["model"]["regions"]
        written = next(b["mixture"] for b in written.values() if b.get("mixture"))
        mixture = g4molecule.Mixture.from_dict(written)
        first = mixture.components[0][0]
        mixture.set_components([(first, 1.0)])
        self.assertEqual(mixture.to_dict()["components"], [[first.name, 1.0]])

    def test_open_resolve_save_gives_the_file(self):
        for name in ("11_heart", "19_satellite", "fuelrod_study"):
            with self.subTest(study=name):
                original = reopen_sweep.read(study_file(name))
                study, spec, view = loaded(name)
                study.resolve(view)
                path = os.path.join(tempfile.mkdtemp(), name + ".json")
                study.save(path, spec)
                self.assertEqual(reopen_sweep.kept(original, reopen_sweep.read(path)), [])
                again = g4study.Study.load(path)
                again.resolve(g4catalog.SystemView(again.spec()))
                second = os.path.join(tempfile.mkdtemp(), name + ".json")
                again.save(second, again.spec())
                with open(path, "rb") as a, open(second, "rb") as b:
                    self.assertEqual(a.read(), b.read())


class AnEngineReachesTheModelByOneRoute(unittest.TestCase):

    def test_a_re_resolved_pellet_draws_no_second_wire(self):
        # The surrogate carries an engine's number into the model. Once the
        # study had been re-resolved a wire was drawn beside it, which carried
        # nothing and made the compile a different one.
        study, spec, view = loaded("pellet_study")
        before = fingerprint(study, spec)
        study.resolve(view)
        self.assertTrue([c for c in study.couplings
                         if c.quantity == "heat_source" and c.where == "Fuel"])
        self.assertEqual(fingerprint(study, spec), before)


if __name__ == "__main__":
    program = unittest.main(exit=False, verbosity=1)
    if program.result.wasSuccessful():
        print("\nA SAVED STUDY REOPENS AS SAVED")
    sys.exit(0 if program.result.wasSuccessful() else 1)
