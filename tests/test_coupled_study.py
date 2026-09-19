"""
The first shipped coupled study, as far as it can be checked with no solver.

Roadmap stage 5c ships `studies/28_coupled_pin.json`: OpenMC's heating on a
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

import g4compile        # noqa: E402
import g4interview      # noqa: E402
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
        """What the resolver chose itself, it may choose again."""
        study = g4study.Study.load(str(STUDY))
        for use in study.engine_uses:
            use.pinned = False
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
        self.assertEqual(len(files), 16)
        for path in files:
            with self.subTest(example=os.path.basename(path)):
                saved = [(e.id, json.dumps(e.params, sort_keys=True))
                         for e in g4study.Study.load(path).engine_uses]
                flow = opened(path)
                flow.study.resolve(flow.view())
                kept = [(e.id, json.dumps(e.params, sort_keys=True))
                        for e in flow.study.engine_uses]
                self.assertEqual(kept[:len(saved)], saved)
                if saved:
                    self.assertEqual(flow.current, "review")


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


class AMachineWithoutTheSolvers(unittest.TestCase):
    """Roadmap stage 5c, C6: named before anything runs, and nothing runs."""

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


if __name__ == "__main__":
    loaded = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(loaded)
    if outcome.wasSuccessful():
        print("\nTHE COUPLED STUDY RUNS AS SAVED")
    sys.exit(0 if outcome.wasSuccessful() else 1)
