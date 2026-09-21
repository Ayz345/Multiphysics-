"""
What the resolver adopts, the compiler takes (roadmap stage 6b, milestone 1).

The recommender picks a method before the study is finished, and whether the
method compiles depends on the finished study: a gradient stress needs its
body solved as a profile, which nothing halfway through the walk can know.
Stage 5d measured the result - after one ordinary edit, a goal added to a
reopened study, the resolver's own pick was refused by the compiler, in
fifteen measured cases - and could not mend it by asking a method's own check
mid-walk, which refuses what the finished resolve compiles.

So the resolver walks a copy, asks the compiler's own model step of what it
adopted - `g4compile.refusal`, the same `_model_step` every compile runs
first: every domain claimed and asked its own check, no engine built, nothing
meshed - and goes back on a refusal of a domain it chose, setting that method
aside in those bodies and walking again. Then it walks the study itself once.
What the file or the user chose is never set aside, and what the machine
lacks is never gone back from. Every test here fails on the resolver before
this stage unless it says otherwise; `reopen_sweep.py` asks the same of every
shipped file.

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
import g4mech               # noqa: E402
import g4study              # noqa: E402
import g4volmesh            # noqa: E402
from g4system import SystemError, Unavailable  # noqa: E402

GRADIENT = ("thermal_stress", "gradient_1d")
STRESS_METHODS = (g4mech.ThermalStressFree, g4mech.ThermalStressConstrained,
                  g4mech.ThermalStressGradient)


def study_file(name):
    folder = "studies" if name[:2].isdigit() else os.path.join("examples", "engines")
    return os.path.join(ROOT, folder, name + ".json")


def loaded(name):
    study = g4study.Study.load(study_file(name))
    spec = study.spec()
    return study, spec, g4catalog.SystemView(spec)


def with_goal(name, quantity, where):
    """A shipped study with a goal added the way the app adds one, resolved."""
    study, spec, view = loaded(name)
    study.goals.append(g4study.Goal(ask=f"{quantity} in {where}",
                                    quantity=quantity, where=[where]))
    study.resolve(view)
    return study, spec, view


def stress(study):
    return [(d.capability, d.method, list(d.where)) for d in study.domains
            if d.capability == "thermal_stress"]


def set_aside(study):
    return [note for note in study.notes if "was set aside" in note]


def refused_everywhere(message=None):
    """Every thermal-stress method refuses, in its own check."""
    def check(self, model):
        raise SystemError(message or f"{self.ID}: refused by this test")
    return [patch.object(cls, "check", check) for cls in STRESS_METHODS]


class TheFifteenGoBack(unittest.TestCase):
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

    def test_a_fresh_study_names_both_of_the_resolvers_choices(self):
        # Built from its goals, 08's heat is the resolver's pick as well: a
        # stack first, gone back from (nothing says which face its contact
        # takes), then one temperature - under which the gradient stress is
        # refused. That note names both choices (Gate, G1.5).
        study, spec, view = loaded("08_electrolyzer")
        for key in ("domains", "engine_uses", "couplings", "open"):
            setattr(study, key, [])
        study.goals.append(g4study.Goal(ask="stress_vm in Stack",
                                        quantity="stress_vm", where=["Stack"]))
        study.resolve(view)
        self.assertEqual(stress(study),
                         [("thermal_stress", "constrained_1d", ["Stack"])])
        self.assertEqual(study.domain("heat").method, "lumped")
        notes = set_aside(study)
        self.assertEqual([n.split(" was set aside")[0] for n in notes],
                         ["heat.stack_1d", "thermal_stress.gradient_1d"])
        self.assertIn("which the resolver chose too", notes[1])
        self.assertIsNone(g4compile.refusal(study, spec))


class WhatTheUserChoseStaysRefused(unittest.TestCase):
    """A choice the file states, the user pinned or the user answered is
    theirs: refused, it stays refused, and the compile says so."""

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


class OnlyAMethodThatCannotFitIsSetAside(unittest.TestCase):
    """The go-back acts on a method's own check - whether it can mean anything
    in this study - and on the model's check of it, never on configuring it:
    an input nobody gave is the user's to give, and its refusal says which."""

    def fresh(self, name):
        study, spec, view = loaded(name)
        for key in ("domains", "engine_uses", "couplings", "open"):
            setattr(study, key, [])
        study.resolve(view)
        return study, spec

    def test_a_stack_between_bodies_nothing_says_how_they_touch(self):
        # Built from its goals, 08's stack had no face to take its contact
        # on, which the model's check refuses: the stack's, so gone back from.
        study, spec = self.fresh("08_electrolyzer")
        self.assertTrue(any(n.startswith("heat.stack_1d was set aside")
                            for n in study.notes), study.notes)
        self.assertEqual(study.domain("heat").method, "lumped")
        self.assertTrue(g4compile.compile_study(study, spec).wired())

    def test_a_decay_chain_with_no_nuclide_listed_is_the_users_to_list(self):
        study, spec = self.fresh("decay_study")
        self.assertEqual(study.domain("depletion").method, "bateman")
        self.assertEqual(set_aside(study), [])
        plan = g4compile.compile_study(study, spec)
        self.assertIn("list at least one nuclide", " ".join(plan.problems))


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
        self.assertTrue(all("so it is asked instead" in n for n in notes))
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
    """Whose refusal it was is carried on the error by the domain that raised
    it, never read back out of the words (the lesson of stage 6's F1 and K2)."""

    def test_words_that_name_another_method_do_not_move_the_blame(self):
        def check(self, model):
            raise SystemError("thermal_stress.constrained_1d in CellA: words "
                              "that name the wrong method")
        with patch.object(g4mech.ThermalStressGradient, "check", check):
            study, spec, _view = with_goal("06_battery_runaway", "stress_vm",
                                           "CellA")
        self.assertEqual(stress(study),
                         [("thermal_stress", "constrained_1d", ["CellA"])])
        (note,) = set_aside(study)
        self.assertTrue(note.startswith("thermal_stress.gradient_1d was set aside"))

    def test_the_compiler_names_the_record_and_the_domain(self):
        study, spec, _view = loaded("06_battery_runaway")
        record = g4study.Domain(capability="thermal_stress", method="gradient_1d",
                                where=["CellA"], pinned=True)
        study.domains.append(record)
        found = g4compile.refusal(study, spec)
        self.assertIs(found.record, record)
        self.assertIsInstance(found.domain, g4mech.ThermalStressGradient)
        self.assertFalse(found.unavailable)


class TheMachineIsNotTheStudy(unittest.TestCase):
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
        self.assertEqual(len(got["here"]), 47)
        for label, resolved in got.items():
            self.assertEqual(self._domains(resolved), self._domains(got["here"]),
                             f"with {label} a file resolved otherwise")

    def test_without_a_library_the_model_step_needs_a_difference_is_said(self):
        # scikit-fem is the model's own: without it a stack cannot be built,
        # the model step stops there (`Unavailable`), and what a check after
        # it would have refused is not asked. A resolve that comes out
        # otherwise for that says so; one that does not say so is the same.
        here = self._resolved(sys.executable, "")
        hidden = self._resolved(sys.executable, "skfem")
        said = 0
        for path, resolves in here.items():
            for which, (domains, _asked) in zip(("as saved", "fresh"), resolves):
                other, not_asked = hidden[path][("as saved", "fresh").index(which)]
                if other != domains:
                    self.assertTrue(not_asked, f"{path} {which}: resolved "
                                    f"otherwise without scikit-fem, silently")
                    said += 1
        self.assertGreater(said, 0, "no file reached a check past a stack: the "
                                    "test shows nothing")

    def _resolved(self, python, hidden):
        done = subprocess.run([python, "-c", RESOLVE_EVERY_FILE, ROOT, hidden],
                              capture_output=True, text=True, cwd=ROOT,
                              timeout=900)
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


class ResolvingTwiceIsOnce(unittest.TestCase):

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
    here and nothing was changed."""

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
    A Python without NumPy still imports the study module, and a resolve
    there says the go-back is unavailable rather than passing it over."""

    def test_the_study_module_imports_and_resolves_without_numpy(self):
        code = (
            "import sys, os\n"
            "sys.modules['numpy'] = None\n"
            f"sys.path.insert(0, {ROOT!r}); os.chdir({ROOT!r})\n"
            "import g4study, g4catalog\n"
            "study = g4study.Study()\n"
            "study.goals.append(g4study.Goal(ask='t', quantity='temperature'))\n"
            "study.resolve(g4catalog.SystemView(None))\n"
            "print('imported')\n")
        done = subprocess.run([sys.executable, "-c", code], capture_output=True,
                              text=True, cwd=ROOT, timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        self.assertIn("imported", done.stdout)


if __name__ == "__main__":
    program = unittest.main(exit=False, verbosity=1)
    if program.result.wasSuccessful():
        print("\nTHE RESOLVER GOES BACK ON WHAT THE COMPILER REFUSES")
    sys.exit(0 if program.result.wasSuccessful() else 1)
