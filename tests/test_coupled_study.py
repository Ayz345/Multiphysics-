"""
The first shipped coupled study, as far as it can be checked with no solver.

Stage 5c ships `studies/28_coupled_pin.json`: OpenMC's heating on a
mesh of its own, carried onto a finite-element mesh of the same pin, and the
temperature solved there carried back onto OpenMC's cells. Running it needs
the solvers, and `tests/check_coupled_study.py` does that. What this group
holds is everything around the run that needs none of them:

  the file survives the app   opening it lands on the page that runs it, with
                              the solvers it names kept - and re-resolving it,
                              which every later choice in the app does, keeps
                              them too, instead of swapping them for whatever
                              the catalogue would recommend for a temperature
  and so does every example   before this, 14 of the 16 engine examples lost
                              the engines they were saved with the first time
                              the app re-resolved them, and ran something else
  a machine without them      opened where OpenMC, gmsh or preCICE is missing,
                              it names what is missing before anything runs -
                              preCICE included, which used to be found only
                              at the first carry, minutes into a transport run
  an engine's own settings    `engines.<engine>.params.<name>` is a path every
                              study type can vary - the solid's mesh size, so
                              a refinement ladder can reach it - and a path
                              that names nothing is refused in words
  the sweep over it           the shipped-study sweep refines the solid's mesh
                              and not the time step, which nothing the goals
                              read is integrated over, and says so

    python tests/test_coupled_study.py
"""

import glob
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4catalog        # noqa: E402
import g4compile        # noqa: E402
import g4interview      # noqa: E402
import g4qualify        # noqa: E402
import g4mapping        # noqa: E402
import g4native         # noqa: E402
import g4study          # noqa: E402
import g4studytypes     # noqa: E402

STUDY = Path(ROOT) / "studies" / "28_coupled_pin.json"


def opened(path=STUDY):
    """The study, opened the way the app's Open study does it."""
    app = SimpleNamespace(fonts=None, config_data={}, _log_write=lambda *a: None)
    flow = g4interview.SystemFlow(app, SimpleNamespace(spec=None))
    flow._render = lambda: None
    with patch.object(g4interview.filedialog, "askopenfilename",
                      return_value=str(path)):
        flow._open_study()
    return flow


def wiring(plan):
    return sorted((c.src, c.src_port, c.dst, c.dst_port, c.map)
                  for c in plan.model.connections)


def writers_of_temperature(study):
    """Domains the resolver chose that would write a body's temperature."""
    out = []
    for domain in study.domains:
        cap, method = domain.cap(), domain.spec()
        provided = list(method.provides if method and method.provides
                        else (cap.provides if cap else []))
        if "temperature" in provided:
            out.append(domain.id)
    return out


class TheFileSurvivesTheApp(unittest.TestCase):
    """Opened, it runs as saved; re-resolved, it keeps its solvers."""

    def test_the_file_says_its_solvers_were_chosen(self):
        """Pinned in the file itself, so a script that resolves it keeps them."""
        study = g4study.Study.load(str(STUDY))
        self.assertTrue(all(e.pinned for e in study.engine_uses))
        study.resolve(g4interview.g4catalog.SystemView(study.spec()))
        self.assertEqual([e.engine for e in study.engine_uses],
                         ["openmc", "meshfem"])

    def test_opening_lands_on_the_page_that_runs_it(self):
        flow = opened()
        self.assertEqual(flow.current, "review")
        self.assertTrue(flow._resolved)
        self.assertEqual([e.engine for e in flow.study.engine_uses],
                         ["openmc", "meshfem"])
        self.assertTrue(all(e.pinned for e in flow.study.engine_uses))

    def test_re_resolving_keeps_the_solvers_and_their_settings(self):
        flow = opened()
        before = [e.to_dict() for e in flow.study.engine_uses]
        plan = g4compile.compile_study(flow.study, flow.spec())
        flow.study.resolve(flow.view())
        self.assertEqual([e.to_dict() for e in flow.study.engine_uses], before)
        again = g4compile.compile_study(flow.study, flow.spec())
        self.assertTrue(again.wired(), again.problems)
        self.assertEqual(wiring(again), wiring(plan))

    def test_nothing_else_is_made_to_write_the_fuel_s_temperature(self):
        """Invariant 2: meshfem owns it; the resolver adopts no second writer."""
        flow = opened()
        flow.study.resolve(flow.view())
        self.assertEqual(writers_of_temperature(flow.study), [])
        self.assertEqual([(o.quantity, o.where) for o in flow.study.open], [])

    def test_a_later_choice_in_the_app_keeps_them_too(self):
        """Picking another study type re-resolves; the solvers stay."""
        flow = opened()
        flow._advance_after_choice = lambda: None
        spec = next(s for s in g4interview.g4catalog.STUDY_TYPES
                    if s.id == "transient")
        flow._pick_type(spec)
        flow._resolve()
        self.assertEqual([e.engine for e in flow.study.engine_uses],
                         ["openmc", "meshfem"])
        self.assertEqual(writers_of_temperature(flow.study), [])

    def test_an_unpinned_engine_is_still_re_derived(self):
        """What the resolver chose itself, it may choose again.

        Stage 5d: a use read from a file is kept for that alone, whatever its
        pin mark says, so the resolver's own choice is made here as one - not
        pinned, and not stated by a file."""
        study = g4study.Study.load(str(STUDY))
        for use in study.engine_uses:
            use.pinned = use.stated = False
        saved = {e.id for e in study.engine_uses}
        spec = study.spec()
        study.resolve(g4interview.g4catalog.SystemView(spec))
        self.assertEqual(saved & {e.id for e in study.engine_uses}, set())

    def test_a_pin_is_saved_and_an_unpinned_use_writes_what_it_always_did(self):
        use = g4study.EngineUse("openmc", usage="precompute",
                                produces=["k_eff"], params={"config": "x.json"})
        self.assertNotIn("pinned", use.to_dict())
        use.pinned = True
        self.assertTrue(g4study.EngineUse.from_dict(use.to_dict()).pinned)
        self.assertFalse(g4study.EngineUse.from_dict(
            {"engine": "openmc", "usage": "precompute"}).pinned)

    def test_an_engine_claims_only_the_bodies_its_connection_names(self):
        with tempfile.TemporaryDirectory() as folder:
            connection = Path(folder) / "one_body.json"
            connection.write_text(json.dumps({"where": ["B"]}), encoding="utf-8")
            use = g4study.EngineUse("meshfem", params={"config": str(connection)})
            self.assertEqual(use.regions(["A", "B", "C"]), ["B"])
            use.params["where"] = ["A", "C"]
            self.assertEqual(use.regions(["A", "B", "C"]), ["A", "C"])
            unreadable = g4study.EngineUse(
                "meshfem", params={"config": str(Path(folder) / "none.json")})
            self.assertEqual(unreadable.regions(["A", "B"]), ["A", "B"])


class EveryEngineExampleKeepsItsSolvers(unittest.TestCase):
    """What the app opens is what runs, for every engine example too.

    Before stage 5c, opening one of these sent it back to the study-type page,
    and the review page's re-resolve then emptied its engine uses and rebuilt
    them from the catalogue: the saved precompute OpenMC of `godiva_study`
    came back as a per-step one beside a lumped heat stack, and
    `pellet_study`'s OpenMC heating as a stated profile. 14 of 16 ran a study
    other than the one in the file.
    """

    def test_each_keeps_what_it_was_saved_with(self):
        files = sorted(glob.glob(os.path.join(ROOT, "examples", "engines",
                                              "*study*.json")))
        # Sixteen when stage 5c measured them; stage 6 added the two studies
        # of a CAD part and the two-body wall, stage 6b's milestone 3b the
        # wall placed from two files, and its 3c the tube bank - all held to
        # the same rule; stage 7 the slab too hot and the pellet converged;
        # stage 7b's M2 the heated plate in a stream (two participants); its
        # M3 the natural loop (a network FMU); stage 8's M2-14 KRUSTY, and
        # its M3-6 KRUSTY's free run, krusty_free_run_study.json.
        self.assertEqual(len(files), 27)
        for path in files:
            with self.subTest(example=os.path.basename(path)):
                as_saved = g4study.Study.load(path)
                saved = [(e.id, json.dumps(e.params, sort_keys=True))
                         for e in as_saved.engine_uses]
                flow = opened(path)
                flow.study.resolve(flow.view())
                kept = [(e.id, json.dumps(e.params, sort_keys=True))
                        for e in flow.study.engine_uses]
                self.assertEqual(kept, saved)
                if saved:
                    self.assertEqual(flow.current, "review")
                    # And it compiles to what the file compiles to: every
                    # wire the file makes is still made, a stated input an
                    # engine reads included. The resolver may add a coupling
                    # the file left to a surrogate - pellet_study's heat, read
                    # by the model through OpenMC's surrogate either way.
                    before = g4compile.compile_study(as_saved, as_saved.spec())
                    after = g4compile.compile_study(flow.study, flow.spec())
                    self.assertEqual(after.wired(), before.wired(), after.problems)
                    self.assertLessEqual(set(wiring(before)), set(wiring(after)))


def absent(openmc=True, gmsh=True, precice=True):
    """Patches that make this machine lack whichever solvers are named."""
    patches = []
    if openmc:
        patches.append(patch.object(
            g4native.OpenMCAdapter, "available",
            lambda self: (False, "OpenMC is not installed here (a test says so)")))
    if gmsh:
        patches.append(patch.object(
            g4native.MeshedHeatAdapter, "available",
            lambda self: (False, "gmsh is not installed here (a test says so)")))
    if precice:
        patches.append(patch.object(
            g4mapping, "available",
            lambda: (False, "preCICE is not reachable here (a test says so)")))
    return patches


def nothing_may_run():
    """Patches that fail the test if any solver is asked anything."""
    def refuse(self, *args, **kwargs):
        raise AssertionError(f"{type(self).__name__} was run")
    return [patch.object(g4native.OpenMCAdapter, "evaluate", refuse),
            patch.object(g4native.MeshedHeatAdapter, "evaluate", refuse)]


def msr_with_monte_carlo():
    """01_msr with the user's choice of Monte Carlo for the core, saved."""
    study = g4study.Study.load(os.path.join(ROOT, "studies", "01_msr.json"))
    spec = study.spec()
    for domain in study.domains:
        if domain.capability == "neutronics":
            domain.method, domain.pinned = "monte_carlo", True
    study.resolve(g4catalog.SystemView(spec))
    path = os.path.join(tempfile.mkdtemp(), "mine.json")
    study.save(path, spec)
    return path


class WhatTheReviewOfMilestone1bFound(unittest.TestCase):
    """problems_stage5c_review2.md: F1 to F3, and a fourth found fixing them."""

    def test_f1_an_engine_a_method_brought_in_goes_with_the_method(self):
        flow = opened(msr_with_monte_carlo())
        self.assertEqual([(e.engine, e.pinned) for e in flow.study.engine_uses],
                         [("openmc", False)])
        for domain in flow.study.domains:
            if domain.capability == "neutronics":
                domain.method = "point_kinetics"
        flow.study.resolve(flow.view())
        self.assertEqual(flow.study.engine_uses, [])
        plan = g4compile.compile_study(flow.study, flow.spec())
        self.assertTrue(plan.wired(), plan.problems)

    def test_f2_two_writers_of_one_temperature_are_refused_by_name(self):
        data = json.loads(STUDY.read_text(encoding="utf-8"))
        data["model"]["regions"]["Fuel"]["fixed_temperature"] = False
        study = g4study.Study.from_dict(data)
        study.domains.append(g4study.Domain("heat", "lumped", where=["Fuel"],
                                            pinned=True))
        spec = study.spec()
        study.resolve(g4catalog.SystemView(spec))
        plan = g4compile.compile_study(study, spec)
        self.assertFalse(plan.wired())
        said = " ".join(plan.problems)
        self.assertIn(f"temperature in Fuel would be written by "
                      f"'{study.domain('heat').label()}' in the model and by "
                      f"'{label(study, 'meshfem')}'", said)

    def test_f2_an_engine_and_a_domain_on_different_quantities_still_compile(self):
        """Pins what must not change: pellet_study's heat stack and OpenMC."""
        path = os.path.join(ROOT, "examples", "engines", "pellet_study.json")
        study = g4study.Study.load(path)
        plan = g4compile.compile_study(study, study.spec())
        self.assertTrue(plan.wired(), plan.problems)

    def test_f3_an_engine_set_on_the_review_page_survives_the_next_resolve(self):
        flow = opened(msr_with_monte_carlo())
        target = flow.study.engine_uses[0]
        flow.domain_tree = SimpleNamespace(selection=lambda: ["row"],
                                           index=lambda row: 0)
        flow._run_targets = lambda: [target]
        flow._refresh_review = lambda: None
        flow.app.wait_window = lambda dialog: None
        answer = SimpleNamespace(result="precompute",
                                 params={"config": "examples/engines/godiva.json"})
        with patch.object(g4interview, "UsageDialog",
                          lambda *args, **kwargs: answer):
            flow._change_method()
        flow._resolve()
        kept = [(e.engine, e.usage, e.params) for e in flow.study.engine_uses]
        self.assertEqual(kept, [("openmc", "precompute",
                                 {"config": "examples/engines/godiva.json"})])

    def test_a_number_stated_for_a_chosen_engine_survives_a_resolve(self):
        """meshfem_fem_study's 250 W used to vanish, and it stopped compiling."""
        path = os.path.join(ROOT, "examples", "engines", "meshfem_fem_study.json")
        flow = opened(path)
        flow.study.resolve(flow.view())
        stated = [(o.quantity, o.where, o.answer) for o in flow.study.open]
        self.assertEqual(stated, [("heat_source", "Fuel", 250.0)])
        plan = g4compile.compile_study(flow.study, flow.spec())
        self.assertTrue(plan.wired(), plan.problems)


class WhatTheSecondRoundFound(unittest.TestCase):
    """problems_stage5c_review2.md, round 2: R2-F1 and R2-F2."""

    def test_r2_f1_a_method_at_another_usage_gets_its_own_engine(self):
        """Depletion by OpenMC after the clock, beside study 28's OpenMC
        before it: two uses, not the depletion folded into the transport."""
        study = g4study.Study.load(str(STUDY))
        study.domains.append(g4study.Domain("depletion", "mc_depletion",
                                            where=["Fuel"], pinned=True))
        study.resolve(g4catalog.SystemView(study.spec()))
        uses = {(e.engine, e.usage): e for e in study.engine_uses}
        self.assertEqual(uses[("openmc", "precompute")].produces,
                         ["heat_source", "k_eff"])
        self.assertEqual(uses[("openmc", "post")].produces, ["activity"])
        self.assertEqual(uses[("openmc", "post")].adopted_by, "domain:depletion")

    def test_r2_f1_the_method_s_own_engine_edited_is_still_kept(self):
        """Pins what the round-1 fix is for: probe 7's edit survives."""
        flow = opened(msr_with_monte_carlo())
        target = flow.study.engine_uses[0]
        self.assertEqual(target.adopted_by, "domain:neutronics")
        flow.domain_tree = SimpleNamespace(selection=lambda: ["row"],
                                           index=lambda row: 0)
        flow._run_targets = lambda: [target]
        flow._refresh_review = lambda: None
        flow.app.wait_window = lambda dialog: None
        answer = SimpleNamespace(result="precompute",
                                 params={"config": "examples/engines/godiva.json"})
        with patch.object(g4interview, "UsageDialog",
                          lambda *args, **kwargs: answer):
            flow._change_method()
        flow._resolve()
        self.assertEqual([(e.engine, e.usage) for e in flow.study.engine_uses],
                         [("openmc", "precompute")])

    def test_r2_f1_provenance_is_saved_and_old_files_read_as_before(self):
        use = g4study.EngineUse("openmc", adopted_by="domain:neutronics")
        self.assertEqual(g4study.EngineUse.from_dict(use.to_dict()).adopted_by,
                         "domain:neutronics")
        self.assertNotIn("adopted_by", g4study.EngineUse("openmc").to_dict())

    def test_r2_f2_two_engines_writing_one_temperature_are_refused(self):
        study = g4study.Study.load(str(STUDY))
        study.engine_uses.append(g4study.EngineUse(
            "analytic", usage="precompute", produces=["temperature"],
            params={"formulas": {"temperature": "950.0"}, "where": ["Fuel"]},
            pinned=True))
        plan = g4compile.compile_study(study, study.spec())
        self.assertFalse(plan.wired())
        said = " ".join(plan.problems)
        self.assertIn(f"temperature in Fuel would be written by "
                      f"'{label(study, 'meshfem')}' and by "
                      f"'{label(study, 'analytic')}'. It has one writer", said)


def label(study, engine):
    """An engine use's name on the review page."""
    return next(e for e in study.engine_uses if e.engine == engine).label()


def study_28_plus(domain):
    study = g4study.Study.load(str(STUDY))
    study.domains.append(domain)
    study.resolve(g4catalog.SystemView(study.spec()))
    return study, g4compile.compile_study(study, study.spec())


def edited(flow, usage, params, index=0):
    """The usage dialog on the review page, answered."""
    target = flow.study.engine_uses[index]
    flow.domain_tree = SimpleNamespace(selection=lambda: ["row"],
                                       index=lambda row: 0)
    flow._run_targets = lambda: [target]
    flow._refresh_review = lambda: None
    flow.app.wait_window = lambda dialog: None
    answer = SimpleNamespace(result=usage, params=params)
    with patch.object(g4interview, "UsageDialog",
                      lambda *args, **kwargs: answer):
        flow._change_method()
    return target


class WhatTheThirdRoundFound(unittest.TestCase):
    """problems_stage5c_review2.md, round 3: R3-F1 to R3-F5, and a fifth
    found fixing them."""

    def test_r3_f1_two_engines_heating_one_body_are_refused_by_name(self):
        """Probe 10: Geant4's heat beside OpenMC's on the fuel reached nothing."""
        study, plan = study_28_plus(g4study.Domain(
            "radiation_field", "geant4_live", where=["Fuel"], pinned=True))
        self.assertFalse(plan.wired())
        said = " ".join(plan.problems)
        self.assertIn(f"heat_source in Fuel would come from "
                      f"'{label(study, 'openmc')}' and from "
                      f"'{label(study, 'geant4')}', and nothing here adds two "
                      f"engines' heat_source together", said)

    def test_r3_f1_so_are_two_engines_a_study_names(self):
        study = g4study.Study.load(str(STUDY))
        study.engine_uses.append(g4study.EngineUse(
            "analytic", usage="precompute", produces=["heat_source"],
            params={"formulas": {"heat_source": "10.0"}, "where": ["Fuel"]},
            pinned=True))
        plan = g4compile.compile_study(study, study.spec())
        self.assertIn(f"heat_source in Fuel would come from "
                      f"'{label(study, 'openmc')}' and from "
                      f"'{label(study, 'analytic')}'", " ".join(plan.problems))

    def test_r3_f2_a_heat_load_an_engine_reads_beside_an_engine_is_refused(self):
        """Probe 11: meshfem took the load's number and OpenMC's shape."""
        study, plan = study_28_plus(g4study.Domain(
            "heat_load", "profile", where=["Fuel"], pinned=True,
            params={"shape": "constant", "value": 1000.0, "baseline": 1000.0}))
        self.assertFalse(plan.wired())
        self.assertIn(f"'{label(study, 'meshfem')}' would read heat_source in Fuel "
                      f"from '{study.domain('heat_load').label()}' in the model "
                      f"and from '{label(study, 'openmc')}'", " ".join(plan.problems))

    def test_r3_f2_one_the_model_alone_reads_still_compiles(self):
        """Study 15 with a Geant4 field and a heat load added: the load and
        Geant4's heat on the heatsink are summed by the model, the one reader
        that adds.

        Until stage 5d this test took both from a bare re-resolve of the file,
        which adopted them for reads the file had left unfed - the drift that
        stage removed (15 as saved has no engine, and comes back with none).
        They are added here the way a user adds them, and what is asserted of
        them is unchanged."""
        flow = opened(os.path.join(ROOT, "studies", "15_chip.json"))
        for capability, method, where in (
                ("radiation_field", "geant4_table", ["Die"]),
                ("heat_load", "profile", ["Heatsink"])):
            spec = g4catalog.capability(capability).method(method)
            flow.study.domains.append(g4study.Domain(
                capability=capability, method=method, where=where,
                params={p.name: p.default for p in spec.params},
                why="you asked for it", pinned=True))
        flow.study.resolve(flow.view())
        heating = [e.engine for e in flow.study.engine_uses
                   if "heat_source" in e.produces
                   and "Heatsink" in e.regions(flow.view().names())]
        self.assertEqual(heating, ["geant4"])
        self.assertIn("heat_load", [d.capability for d in flow.study.domains])
        plan = g4compile.compile_study(flow.study, flow.spec())
        self.assertTrue(plan.wired(), plan.problems)

    def test_r3_f3_ok_on_what_was_there_pins_nothing(self):
        flow = opened(msr_with_monte_carlo())
        before = flow.study.engine_uses[0]
        target = edited(flow, before.usage, dict(before.params))
        self.assertFalse(target.pinned)

    def test_r3_f3_an_edited_engine_goes_with_its_method(self):
        """Probe 13, with a real edit: the switch used to leave OpenMC running
        every step beside point kinetics."""
        flow = opened(msr_with_monte_carlo())
        edited(flow, "precompute", {"config": "examples/engines/godiva.json"})
        for domain in flow.study.domains:
            if domain.capability == "neutronics":
                domain.method = "point_kinetics"
        flow.study.resolve(flow.view())
        self.assertEqual(flow.study.engine_uses, [])
        self.assertTrue(any("went with it" in n for n in flow.study.notes),
                        flow.study.notes)

    def test_r3_f3_and_with_the_domain_that_is_no_longer_needed(self):
        study = g4study.Study.load(os.path.join(ROOT, "studies", "01_msr.json"))
        study.domains, study.goals = [], []
        study.engine_uses = [g4study.EngineUse(
            "openmc", usage="precompute", produces=["k_eff"], pinned=True,
            adopted_by="domain:neutronics")]
        study.resolve(g4catalog.SystemView(study.spec()))
        self.assertEqual(study.engine_uses, [])

    def test_r3_f3_an_engine_the_user_named_is_never_taken_away(self):
        """Study 28's two engines name no method, and stay."""
        study = g4study.Study.load(str(STUDY))
        study.resolve(g4catalog.SystemView(study.spec()))
        self.assertEqual(sorted(e.engine for e in study.engine_uses),
                         ["meshfem", "openmc"])

    def test_r3_f4_an_edited_usage_still_compiles(self):
        """Probe 12: the kept edit blamed the method and could never run."""
        flow = opened(msr_with_monte_carlo())
        edited(flow, "precompute", {"config": "examples/engines/godiva.json"})
        flow._resolve()
        plan = g4compile.compile_study(flow.study, flow.spec())
        self.assertFalse([p for p in plan.problems if "nothing implements" in p],
                         plan.problems)
        self.assertIn("engine:openmc:precompute", plan.engines)

    def test_a_stated_number_for_an_engine_survives_another_answer(self):
        """Found fixing R3-F3: an answer met on the walk took the name of the
        chosen engines, and the number stated for one of them was dropped."""
        path = os.path.join(ROOT, "examples", "engines", "meshfem_fem_study.json")
        flow = opened(path)
        flow.study.goals.append(g4study.Goal(quantity="pressure", where=["Fuel"],
                                             reduce="max"))
        flow.study.open.append(g4study.Open(quantity="pressure", where="Fuel",
                                            answer=2.0e5))
        flow.study.resolve(flow.view())
        # What is stated: the answers. Since stage 7 the goal's largest
        # pressure is also a question (a stated number is not a field), with
        # no answer beside the stated one.
        stated = sorted((o.quantity, o.where, o.answer) for o in flow.study.open
                        if o.answered())
        self.assertIn(("heat_source", "Fuel", 250.0), stated)
        self.assertIn(("pressure", "Fuel", 2.0e5), stated)


def what_runs(flow):
    """Everything a re-resolve could change in study 28, and its plan."""
    plan = g4compile.compile_study(flow.study, flow.spec())
    return {"wired": plan.wired(), "problems": plan.problems,
            "wiring": wiring(plan),
            # What runs inside the coupled model, which no wire shows.
            "physics": sorted(json.dumps(
                [type(d).__name__, sorted(getattr(d, "where", []) or []),
                 getattr(d, "params", {})], sort_keys=True, default=repr)
                for d in plan.coupled.domains),
            "blocks": sorted(f"{name}:{type(block).__name__}"
                             for name, block in plan.model.blocks.items()),
            "engines": [(e.id, e.usage, json.dumps(e.params, sort_keys=True),
                         list(e.produces), e.pinned, e.adopted_by)
                        for e in flow.study.engine_uses],
            "domains": [d.to_dict() for d in flow.study.domains],
            "stated": [(o.quantity, o.where, o.answer) for o in flow.study.open],
            "couplings": [c.to_dict() for c in flow.study.couplings]}


class Study28SurvivesTheReviewPage(unittest.TestCase):
    """What stage 5c owes stage 5d: the shipped coupled study comes back as
    it was opened from every path the review page takes - the same plan, the
    same engines, usages and settings, the same stated inputs and claims.
    Three older studies do not (`tests/reopen_sweep.py`); that is stage 5d's."""

    def setUp(self):
        self.flow = opened()
        self.before = what_runs(self.flow)
        self.assertTrue(self.before["wired"], self.before["problems"])

    def test_a_re_resolve_changes_nothing(self):
        self.flow._resolve()
        self.assertEqual(what_runs(self.flow), self.before)
        self.flow._resolve()
        self.assertEqual(what_runs(self.flow), self.before)

    def test_each_engine_s_usage_changed_and_changed_back(self):
        for engine in ("openmc", "meshfem"):
            index = next(i for i, e in enumerate(self.flow.study.engine_uses)
                         if e.engine == engine)
            use = self.flow.study.engine_uses[index]
            usage, params = use.usage, json.loads(json.dumps(use.params))
            edited(self.flow, "per_step", json.loads(json.dumps(params)), index)
            self.flow._resolve()
            self.assertEqual(
                [e.usage for e in self.flow.study.engine_uses
                 if e.engine == engine], ["per_step"])
            index = next(i for i, e in enumerate(self.flow.study.engine_uses)
                         if e.engine == engine)
            edited(self.flow, usage, params, index)
            self.flow._resolve()
            self.assertEqual(what_runs(self.flow), self.before, engine)

    def test_saved_after_a_re_resolve_it_is_the_file_it_was(self):
        self.flow._resolve()
        path = os.path.join(tempfile.mkdtemp(), STUDY.name)
        self.flow.study.save(path, self.flow.spec())
        self.assertEqual(json.loads(Path(path).read_text(encoding="utf-8")),
                         json.loads(STUDY.read_text(encoding="utf-8")))
        self.assertEqual(what_runs(opened(path)), self.before)


class AMachineWithoutTheSolvers(unittest.TestCase):
    """Stage 5c, C6: named before anything runs, and nothing runs."""

    def enter(self, patches):
        for each in patches:
            each.start()
            self.addCleanup(each.stop)

    def test_each_missing_solver_is_named_at_compile(self):
        self.enter(absent() + nothing_may_run())
        study = g4study.Study.load(str(STUDY))
        plan = g4compile.compile_study(study, study.spec())
        self.assertTrue(plan.wired(), plan.problems)
        self.assertFalse(plan.ready())
        said = " ".join(plan.unavailable)
        for name in ("OpenMC", "gmsh", "preCICE"):
            self.assertIn(name, said)

    def test_precice_alone_is_named_before_the_first_transport_run(self):
        """It used to surface at the first carry, after a transport run."""
        self.enter(absent(openmc=False, gmsh=False) + nothing_may_run())
        with patch.object(g4native.OpenMCAdapter, "available",
                          lambda self: (True, "")),                 patch.object(g4native.OpenMCAdapter, "prepare",
                             lambda self, ctx=None: None),                 patch.object(g4native.MeshedHeatAdapter, "available",
                             lambda self: (True, "")):
            study = g4study.Study.load(str(STUDY))
            plan = g4compile.compile_study(study, study.spec())
        self.assertFalse(plan.ready())
        self.assertIn("preCICE", " ".join(plan.unavailable))

    def test_the_run_button_says_so_and_runs_nothing(self):
        self.enter(absent() + nothing_may_run())
        flow = opened()
        with patch.object(g4interview.messagebox, "showerror") as shown,                 patch.object(g4interview, "RunDialog",
                             side_effect=AssertionError("a run started")):
            flow._run()
        title, text = shown.call_args[0][:2]
        self.assertEqual(title, "Not installed here")
        for name in ("OpenMC", "gmsh", "preCICE"):
            self.assertIn(name, text)

    def test_a_study_run_from_a_script_says_so_too(self):
        """A trial that cannot run says why, not an empty error."""
        self.enter(absent() + nothing_may_run())
        study = g4study.Study.load(str(STUDY))
        outcome = g4studytypes.run_study(study, study.spec())
        self.assertIsNone(outcome.best())
        error = outcome.runs[0].error
        for name in ("OpenMC", "gmsh", "preCICE"):
            self.assertIn(name, error)


class AnEngineSettingIsAPathAStudyCanVary(unittest.TestCase):
    """Stage 5c, C8: `engines.<engine>.params.<name>`."""

    def setUp(self):
        self.study = g4study.Study.load(str(STUDY))

    def test_it_sets_the_one_use_and_reads_back(self):
        path = "engines.meshfem.params.mesh_size"
        self.assertEqual(g4studytypes.read_assignment(self.study, path), 0.0015)
        self.assertTrue(g4studytypes.apply_assignment(self.study, path, 0.002))
        meshfem = next(e for e in self.study.engine_uses if e.engine == "meshfem")
        self.assertEqual(meshfem.params["mesh_size"], 0.002)
        self.assertEqual(g4studytypes.read_assignment(self.study, path), 0.002)

    def test_a_setting_only_the_connection_has_can_be_varied(self):
        path = "engines.meshfem.params.conductivity"
        self.assertEqual(g4studytypes.read_assignment(self.study, path), 3.0)
        self.assertTrue(g4studytypes.apply_assignment(self.study, path, 2.5))

    def test_an_engine_the_study_does_not_use_is_refused_by_name(self):
        with self.assertRaises(g4studytypes.AssignmentError) as said:
            g4studytypes.apply_assignment(self.study, "engines.cantera.params.x", 1)
        self.assertIn("no engine called 'cantera'", str(said.exception))
        self.assertIn("meshfem, openmc", str(said.exception))
        self.assertIsNone(g4studytypes.read_assignment(
            self.study, "engines.cantera.params.x"))

    def test_a_connection_that_cannot_be_read_is_said_not_its_content_blamed(self):
        """Stage B5's later item G-11 (a): the connection path is read against the
        working folder, and from another folder it is not found. That miss was
        silent, and the refusal that followed said the file does not set the
        setting. It now names the file it tried and the folder it read it against."""
        with tempfile.TemporaryDirectory() as elsewhere:
            try:
                os.chdir(elsewhere)
                with self.assertRaises(g4studytypes.AssignmentError) as said:
                    g4studytypes.apply_assignment(
                        self.study, "engines.meshfem.params.conductivity", 2.5)
                tried = os.path.abspath("examples/engines/pin_loop_meshfem.json")
            finally:
                os.chdir(ROOT)
        words = str(said.exception)
        self.assertIn(tried, words)
        self.assertIn("working folder " + elsewhere, words)
        self.assertIn("cannot be read", words)
        self.assertNotIn("neither this study nor", words)
        meshfem = next(e for e in self.study.engine_uses if e.engine == "meshfem")
        self.assertIsNone(meshfem.connection_unread())

    def test_a_setting_nothing_reads_is_refused_by_name(self):
        """The typo that would make every trial the same run."""
        with self.assertRaises(g4studytypes.AssignmentError) as said:
            g4studytypes.apply_assignment(
                self.study, "engines.meshfem.params.mesh_sise", 0.002)
        self.assertIn("'mesh_sise'", str(said.exception))

    def test_two_uses_of_one_engine_are_refused(self):
        second = g4study.EngineUse.from_dict(self.study.engine_uses[1].to_dict())
        second.usage = "per_step"
        self.study.engine_uses.append(second)
        with self.assertRaises(g4studytypes.AssignmentError) as said:
            g4studytypes.apply_assignment(
                self.study, "engines.meshfem.params.mesh_size", 0.002)
        self.assertIn("engine:meshfem:precompute", str(said.exception))
        self.assertIn("engine:meshfem:per_step", str(said.exception))

    def test_a_trial_says_why_it_did_not_run(self):
        runner = g4studytypes.Runner(self.study, self.study.spec())
        run = runner.trial("typo", {"engines.meshfem.params.mesh_sise": 0.002})
        self.assertFalse(run.ok())
        self.assertIn("'mesh_sise'", run.error)

    def test_the_path_survives_being_saved_and_the_setting_reaches_the_bridge(self):
        self.study.vary = [g4study.Vary(target="engines.meshfem.params.mesh_size",
                                        kind="list", values=[0.003, 0.002, 0.0015])]
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "varied.json")
            self.study.save(path, self.study.spec())
            again = g4study.Study.load(path)
        self.assertEqual(again.vary[0].target, "engines.meshfem.params.mesh_size")
        self.assertTrue(g4studytypes.apply_assignment(
            again, again.vary[0].target, 0.002))
        plan = g4compile.compile_study(again, again.spec())
        meshfem = next(b for b in plan.engines.values()
                       if b.adapter.ID == "meshfem")
        self.assertEqual(meshfem.adapter.options()["mesh_size"], 0.002)

    @unittest.skipUnless(
        all(__import__("importlib").util.find_spec(m) for m in ("gmsh", "skfem"))
        and os.path.isfile(os.path.join(ROOT, ".venv-engines", "Scripts",
                                        "python.exe")),
        "needs gmsh, scikit-fem and the worker Python meshfem's connection names")
    def test_another_study_type_varies_it_too(self):
        """A map over an engine's mesh size, on a pellet meshfem solves with
        the app's backend, in the worker its connection names."""
        example = os.path.join(ROOT, "examples", "engines",
                               "meshfem_fem_study.json")
        study = g4study.Study.load(example)
        study.study_type = "map"
        study.vary = [g4study.Vary(target="engines.meshfem.params.mesh_size",
                                   kind="list", values=[0.0009, 0.0007])]
        study.schedule["workers"] = 1
        outcome = g4studytypes.run_study(study, study.spec())
        done = [run for run in outcome.runs if run.ok()]
        self.assertEqual(len(done), 2, outcome.describe())
        hottest = [g4studytypes.goal_value(run.result, study.goals[0])
                   for run in done]
        self.assertNotEqual(hottest[0], hottest[1])
        nodes = [len(run.result.field_series(name)[-1][1].values)
                 for run in done for name in run.result.field_names()
                 if name.endswith("temperature.mesh@Fuel")]
        self.assertLess(nodes[0], nodes[1])


class TheSweepRefinesTheMeshNotTheClock(unittest.TestCase):
    """Stage 5c: a spatial knob, and no ladder flat by construction."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, HERE)
        import check_qualified_studies
        cls.sweep = check_qualified_studies

    def load(self, name):
        study = g4study.Study.load(os.path.join(ROOT, "studies", name))
        return study, study.spec()

    def test_study_28_gets_its_mesh_and_not_its_clock(self):
        study, spec = self.load("28_coupled_pin.json")
        self.assertFalse(self.sweep.advances_in_time(study, spec))
        entries = self.sweep.ladders(study, 4.0, in_time=False)
        self.assertEqual([e.target for e in entries],
                         ["engines.meshfem.params.mesh_size"])
        self.assertEqual([round(v, 9) for v in entries[0].values],
                         [0.003, round(0.0015 * 2 ** 0.5, 9), 0.0015])

    def test_study_29s_goal_with_no_reduce_is_followed_and_keeps_no_clock(self):
        """Stage B5's later item, NOTE A of R5_S10_P7_MEND (R-725): a goal
        with no reduce was taken as reaching state without being followed, so
        29 got a time ladder 28 does not (593.1 s against 397.6 s, R-710). Its
        heat_source on Fuel is followed from the block that publishes it."""
        study, spec = self.load("29_uncertainty_pin.json")
        self.assertIn(None, [g.reduce or None for g in study.goals])
        self.assertFalse(self.sweep.advances_in_time(study, spec))

    def test_the_pass_words_say_what_they_count(self):
        """R-725 (1): "N in space and time" counted the space-refined list
        only, so 28 read "in time" beside its own "not refined in time"."""
        def row(name, *targets):
            ladders = [SimpleNamespace(knob=SimpleNamespace(target=t)) for t in targets]
            return (name, SimpleNamespace(ladders=ladders), 0.0)
        refined = [row("28", "engines.meshfem.params.mesh_size"),
                   row("29", "engines.meshfem.params.mesh_size", "schedule.dt")]
        self.assertEqual(self.sweep.resolved_how(refined, []),
                         ["2 refined in space, 1 of them in time"])

    def test_the_mesh_knob_refines_space(self):
        knob = g4qualify.knob_for("engines.meshfem.params.mesh_size",
                                  [0.003, 0.002, 0.0015])
        self.assertTrue(knob.refines_space())
        self.assertEqual(knob.label, "meshfem mesh size")
        self.assertEqual(knob.formal_order, 2.0)

    def test_a_study_whose_goals_integrate_keeps_its_clock(self):
        """Pins what must not change: the other 27 keep a time-step ladder."""
        for name in ("27_converge_plate.json", "20_ev_crash.json",
                     "01_msr.json"):
            study, spec = self.load(name)
            self.assertTrue(self.sweep.advances_in_time(study, spec), name)
            self.assertIn("schedule.dt",
                          [e.target for e in self.sweep.ladders(study)])

    def test_an_engine_asked_every_step_keeps_the_clock_too(self):
        """Time refinement matters once anything is asked per step."""
        study, spec = self.load("28_coupled_pin.json")
        for use in study.engine_uses:
            use.usage = "per_step"
        self.assertTrue(self.sweep.advances_in_time(study, spec))

    def test_the_tiers_split_by_what_a_study_needs(self):
        files = sorted(f for f in os.listdir(os.path.join(ROOT, "studies"))
                       if f.endswith(".json"))
        with_solvers = [f for f in files if self.sweep.names_solvers(f)]
        # 29 since stage B5's P-7: the same pin sampled, an uncertainty study.
        self.assertEqual(with_solvers, ["28_coupled_pin.json",
                                        "29_uncertainty_pin.json"])


if __name__ == "__main__":
    loaded = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(loaded)
    if outcome.wasSuccessful():
        print("\nTHE COUPLED STUDY RUNS AS SAVED")
    sys.exit(0 if outcome.wasSuccessful() else 1)
