"""
One geometry, two descriptions (roadmap stage 6b, milestone 2).

The transport codes here track constructive-solid cells, written in a model
file by whoever set the case up; the finite-element solve tracks a mesh the
app makes of the body's geometry. Nothing made the two describe one part but
care. So each is now measured against the geometry, every run, where it is
made: OpenMC's own stochastic volume of the cells a connection names against
the body's volume (`g4native.described_twice`), and a mesh's volume against
the geometry it is a mesh of (`g4native.mesh_against_geometry`). Beyond a
`volume_tolerance` the connection states, refused, with both numbers; with
none stated, past 1 %, said. And "agrees" is said only of a measurement that
can tell: a comparison within three sigma passes anything when sigma is large
(Gate, G3), so sigma has to be under 0.3 % of the volume or the record says
the comparison was not resolved.

What OpenMC itself measures is `check_two_descriptions.py`'s, in the engine
tier. These need no solver; the meshing ones need gmsh.
"""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4engine             # noqa: E402
import g4native             # noqa: E402
import g4volmesh            # noqa: E402


def has_gmsh():
    try:
        import gmsh         # noqa: F401
        return True
    except ImportError:
        return False


PIN_CM3 = 21.124069         # study 28's fuel, pi (0.41 cm)^2 40 cm


class TheOpenMCVerdict(unittest.TestCase):
    """`volume_verdict`: OpenMC's volume of a body's cells, +- sigma, against
    the app's volume of the body."""

    def verdict(self, volume, sigma, app=PIN_CM3, tolerance=None, samples=10 ** 6):
        return g4native.volume_verdict("Fuel", [100, 101], volume, sigma,
                                       samples, False, app, tolerance)

    def test_agreement_is_said_of_a_resolved_measurement_within_three_sigma(self):
        line, note = self.verdict(21.1101, 0.011)
        self.assertIn("they agree", line)
        self.assertIn("1,000,000 samples", line)
        self.assertIsNone(note)

    def test_a_large_sigma_is_not_resolved_and_never_agreement(self):
        # 4 % apart and sigma 5 % of the volume: within one sigma, which a
        # three-sigma test would pass.
        line, note = self.verdict(PIN_CM3 * 1.04, PIN_CM3 * 0.05, samples=400)
        self.assertNotIn("agree", line)
        self.assertIn("not resolved at 400 samples", line)
        self.assertIn("raise volume_samples", line)
        self.assertIsNone(note)

    def test_past_three_sigma_and_one_per_cent_is_said(self):
        line, note = self.verdict(PIN_CM3 * 0.97, 0.011)
        self.assertIn("they differ by -3.000%", line)
        self.assertIn("more than 1 %, and no volume_tolerance is stated", note)

    def test_under_one_per_cent_is_recorded_and_not_said(self):
        line, note = self.verdict(PIN_CM3 * 0.995, 0.011)
        self.assertIn("they differ by -0.500%", line)
        self.assertIsNone(note)

    def test_a_stated_tolerance_refuses_beyond_it_with_both_numbers(self):
        with self.assertRaises(ValueError) as caught:
            self.verdict(PIN_CM3 * 0.97, 0.011, tolerance=0.01)
        said = str(caught.exception)
        self.assertIn(f"{PIN_CM3 * 0.97:.6g} cm3", said)
        self.assertIn(f"{PIN_CM3:.6g} cm3", said)
        self.assertIn("volume_tolerance of 1.000%", said)

    def test_a_stated_tolerance_does_not_refuse_on_noise(self):
        # Beyond a tolerance smaller than the measurement can see, but within
        # three sigma of agreement: that is scatter, not a second part.
        line, note = self.verdict(PIN_CM3 * 0.9995, PIN_CM3 * 0.0006,
                                  tolerance=0.0001)
        self.assertIn("they agree", line)
        self.assertIsNone(note)

    def test_an_unresolved_measurement_cannot_check_a_stated_tolerance(self):
        line, note = self.verdict(PIN_CM3 * 0.9, PIN_CM3 * 0.05, tolerance=0.01,
                                  samples=400)
        self.assertIn("not resolved", line)
        self.assertIn("could not be checked", note)

    def test_the_three_verdicts_word_for_word(self):
        # Gate, B3: the strings a person reads, exactly.
        def said(volume, sigma, samples=10 ** 6):
            return g4native.volume_verdict(
                "Fuel", [100, 101], volume, sigma, samples, False, PIN_CM3,
                None, whose="its tube's formula")[0]
        head = ("the app's Fuel 21.1241 cm3 (its tube's formula, which the "
                "flux is divided by): ")
        self.assertEqual(
            said(21.1101, 0.011),
            "OpenMC's cells [100, 101] hold 21.1101 cm3 +/- 0.011 (1,000,000 "
            "samples); " + head + "they agree (-0.066%, 1.3 sigma)")
        self.assertEqual(
            said(20.4904, 0.011),
            "OpenMC's cells [100, 101] hold 20.4904 cm3 +/- 0.011 (1,000,000 "
            "samples); " + head + "they differ by -3.000% (57.6 sigma)")
        self.assertEqual(
            said(21.0, 1.05, samples=400),
            "OpenMC's cells [100, 101] hold 21 cm3 +/- 1.1 (400 samples); " + head
            + "not resolved at 400 samples - sigma is 5.00% of the volume, over "
              "the 0.3% a comparison needs; raise volume_samples")

    def test_the_record_names_which_volume_the_app_gave(self):
        # Gate, B1: the flux is divided by it, so which it is matters. It is
        # `g4regions.shape_volume`'s - never a finite-element mesh's.
        source = g4native.volume_source
        self.assertEqual(source({"shape": "tube"}), "its tube's formula")
        self.assertEqual(source({"shape": "cad"}),
                         "its part's volume as OpenCASCADE measured it")
        self.assertEqual(source({"shape": "mesh"}), "its surface mesh's")
        import g4regions
        pin = {"name": "Fuel", "shape": "tube", "unit": "cm",
               "params": {"rmin": 0.0, "rmax": 0.41, "half_z": 20.0}}
        self.assertAlmostEqual(g4regions.shape_volume(pin) * 1e6, PIN_CM3, places=5)


class AGoalReadsItsOwnSignal(unittest.TestCase):
    """Gate, A3: `series_for` finds a goal's signal by the end of its name.
    Matched from the block's dot, so a quantity whose name ends another's is
    not an answer to it; a body whose name ends another's never was, since
    the `@` stands between. Measured before the change: over the 47 files'
    132 goal bodies the delimited match picks what the old one did."""

    def result(self, *names):
        import g4system
        return g4system.Result(list(names))

    def test_a_longer_quantity_ending_in_it_is_not_its_answer(self):
        import g4studytypes
        found = self.result("x.some_mesh_deficit@Fuel")
        self.assertIsNone(g4studytypes.series_for(found, "mesh_deficit", "Fuel"))
        found = self.result("x.some_mesh_deficit@Fuel",
                            "engine:meshfem:precompute.mesh_deficit@Fuel")
        self.assertEqual(g4studytypes.series_for(found, "mesh_deficit", "Fuel"),
                         "engine:meshfem:precompute.mesh_deficit@Fuel")

    def test_a_body_whose_name_ends_another_is_not_it(self):
        import g4studytypes
        found = self.result("engine:meshfem:precompute.mesh_deficit@control_rod")
        self.assertIsNone(g4studytypes.series_for(found, "mesh_deficit", "rod"))
        found = self.result("engine:meshfem:precompute.mesh_deficit@control_rod",
                            "engine:meshfem:precompute.mesh_deficit@rod")
        self.assertEqual(g4studytypes.series_for(found, "mesh_deficit", "rod"),
                         "engine:meshfem:precompute.mesh_deficit@rod")


class TheMeshesFlagIsWhatTheBridgeDoes(unittest.TestCase):
    """Gate, A1: the catalogue's `meshes` flag states a fact - the bridge
    solves on a mesh the app makes of the body's geometry - and is held to
    what each bridge does, so the two cannot drift."""

    def test_every_engine_s_flag_is_its_bridge_s(self):
        import g4catalog
        native = g4engine.native_adapters()
        for entry in g4catalog.ENGINES:
            cls = native.get(entry.id) or g4engine.ADAPTERS.get(entry.id)
            self.assertIsNotNone(cls, entry.id)
            makes = cls.mesh_for is not g4engine.Adapter.mesh_for
            self.assertEqual(entry.meshes, makes, entry.id)
        self.assertEqual([e.id for e in g4catalog.ENGINES if e.meshes],
                         ["meshfem"])

    def test_calculix_runs_the_mesh_of_a_deck_somebody_wrote(self):
        # CalculiX solved stage 6's wall on the app's mesh through meshfem's
        # bridge, which is flagged; its own bridge runs a supplied deck on
        # the deck's own mesh, which the app has no geometry to measure.
        native = g4engine.native_adapters()
        self.assertTrue(native["fem"].REFERENCE_CASE)
        self.assertFalse(native["fem"].mesh_for is not g4engine.Adapter.mesh_for)


def _study(name):
    import g4study
    folder = "studies" if name[:2].isdigit() else os.path.join("examples", "engines")
    return g4study.Study.load(os.path.join(ROOT, folder, name + ".json"))


def _with_deficit_goal(study, body):
    import g4catalog
    import g4study
    spec = study.spec()
    study.goals.append(g4study.Goal(ask=f"mesh_deficit in {body}",
                                    quantity="mesh_deficit", where=[body]))
    study.resolve(g4catalog.SystemView(spec))
    return study, spec


class AGoalOnTheDeficit(unittest.TestCase):
    """Gate, A2: the resolver claims a body's mesh_deficit for the engine that
    meshes it only when a goal asks, and the three outcomes are asserted:
    owned where one engine meshes the body, refused naming both where two
    do, a gap question where none does."""

    def compiled(self, study, spec):
        import g4blocks         # noqa: F401  (registers the block types)
        import g4compile
        return g4compile.compile_study(study, spec)

    def test_owned_where_one_engine_meshes_the_body(self):
        for name, body in (("28_coupled_pin", "Fuel"), ("wall_study", "Lower")):
            study, spec = _with_deficit_goal(_study(name), body)
            self.assertEqual([o for o in study.open
                              if o.quantity == "mesh_deficit"], [], name)
            plan = self.compiled(study, spec)
            self.assertEqual([p for p in plan.problems if "mesh_deficit" in p],
                             [], name)
            # And not written into what the engine produces: no file changes.
            self.assertTrue(all("mesh_deficit" not in u.produces
                                for u in study.engine_uses), name)

    def test_refused_naming_both_where_two_engines_mesh_it(self):
        import copy
        import g4study
        study = _study("28_coupled_pin")
        first = next(u for u in study.engine_uses if u.engine == "meshfem")
        study.engine_uses.append(g4study.EngineUse(
            engine="meshfem", usage="per_step", produces=["energy_balance"],
            params=copy.deepcopy(first.params), why="a second mesh",
            pinned=True))
        study, spec = _with_deficit_goal(study, "Fuel")
        (said,) = [p for p in self.compiled(study, spec).problems
                   if "mesh_deficit" in p]
        self.assertIn("engine:meshfem:per_step and engine:meshfem:precompute "
                      "each mesh Fuel on a mesh of its own", said)

    def test_a_gap_question_where_none_does(self):
        study, spec = _with_deficit_goal(_study("01_msr"), "Core")
        (asked,) = [o for o in study.open if o.quantity == "mesh_deficit"]
        self.assertEqual(asked.where, "Core")
        self.assertTrue(asked.blocking)
        self.assertIn("the goal asks for mesh_deficit in Core, and nothing in "
                      "this study solves Core on a mesh of its geometry",
                      " ".join(self.compiled(study, spec).problems))

    def test_with_no_goal_on_it_nothing_is_claimed(self):
        study = _study("28_coupled_pin")
        study.resolve(__import__("g4catalog").SystemView(study.spec()))
        self.assertFalse(any(q == "mesh_deficit" for q, _w in study._owners))


class TheDeficitIsRecordedPerMesh(unittest.TestCase):
    """Gate, A4 and G2: one number per mesh an engine solves on, keyed by the
    body and the mesh, recorded beside the engine's ports - and a re-mesh,
    as `converge` makes at another mesh size, records the new mesh's."""

    PIN = {"name": "Fuel", "shape": "tube", "unit": "cm", "material": "UO2",
           "params": {"rmin": 0.0, "rmax": 0.41, "half_z": 20.0}}

    def block(self, size):
        adapter = g4engine.make_adapter("meshfem", "probe", {
            "backend": "g4fem", "mesh_size": size, "conductivity": 3.0,
            "where": ["Fuel"], "boundary": {"Fuel": {"side": 900.0}},
            "axis": "z", "cells": 4})
        block = g4engine.EngineBlock("engine:meshfem:precompute", adapter,
                                     "precompute", regions=["Fuel"],
                                     wants=[("temperature", "Fuel")])
        block.geometry_at = lambda t: {"volumes": [self.PIN]}
        return block

    def test_a_meshing_engine_names_one_signal_per_body_before_the_run(self):
        block = self.block(0.0015)
        self.assertEqual(block.recorded_names(),
                         ["engine:meshfem:precompute.mesh_deficit@Fuel"])
        self.assertEqual(block.recorded_values(), {})     # no mesh made yet

    def test_a_bridge_that_meshes_nothing_names_none(self):
        adapter = g4engine.make_adapter("fem", "probe", {
            "case": "examples/engines/tube.inp", "outputs": {}})
        self.assertEqual(g4engine.EngineBlock("fem", adapter, regions=["Pipe"])
                         .recorded_names(), [])

    @unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
    def test_the_mesh_made_here_is_recorded_and_a_re_mesh_records_its_own(self):
        fine, coarse = self.block(0.0015), self.block(0.003)
        fine._mesh_of("Fuel")
        coarse._mesh_of("Fuel")
        (fine_mesh, fine_deficit), = fine.mesh_deficits.values()
        (coarse_mesh, coarse_deficit), = coarse.mesh_deficits.values()
        self.assertAlmostEqual(fine_deficit, 0.0164169, places=6)
        self.assertNotEqual(fine_mesh, coarse_mesh)
        self.assertGreater(coarse_deficit, fine_deficit)    # as h squared
        self.assertEqual(fine.recorded_values(),
                         {"engine:meshfem:precompute.mesh_deficit@Fuel":
                          fine_deficit})

    def test_a_mesh_the_worker_made_arrives_on_the_response(self):
        answer = g4engine.Response.from_dict({
            "values": {"temperature": {"Fuel": 900.0}},
            "mesh_deficits": {"Fuel": {"mesh": "abc123", "deficit": 0.0164}}})
        self.assertEqual(answer.errors, [])
        self.assertEqual(answer.mesh_deficits, {"Fuel": ("abc123", 0.0164)})
        broken = g4engine.Response.from_dict({
            "values": {"temperature": {"Fuel": 900.0}},
            "mesh_deficits": {"Fuel": {"mesh": "abc", "deficit": "nan"}}})
        self.assertTrue(broken.errors)


class TheMeasuredVolumeIsKeptByTheModelsBytes(unittest.TestCase):
    """Gate, G3: the cache lives outside the studies and git, and a changed
    model is a miss - kept under the model file's digest, never its name."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="g4volume_")
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.model = os.path.join(self.folder, "model.xml")
        with open(self.model, "w", encoding="utf-8") as handle:
            handle.write("<model><geometry/></model>\n")

    def key(self, cells=(100, 101), samples=10 ** 6,
            low=(-0.41, -0.41, -20.0), high=(0.41, 0.41, 20.0)):
        return g4native.volume_key(self.model, cells, samples, low, high)

    def test_the_same_model_is_the_same_key_whatever_the_cells_order(self):
        self.assertEqual(self.key(), self.key(cells=(101, 100)))

    def test_a_changed_model_is_a_miss(self):
        before = self.key()
        with open(self.model, "a", encoding="utf-8") as handle:
            handle.write("<!-- one edit -->\n")
        self.assertNotEqual(self.key(), before)

    def test_the_cells_the_samples_and_the_box_are_part_of_it(self):
        base = self.key()
        self.assertNotEqual(self.key(cells=(100,)), base)
        self.assertNotEqual(self.key(samples=10 ** 5), base)
        self.assertNotEqual(self.key(high=(0.41, 0.41, 21.0)), base)

    def test_the_cache_is_beside_the_engine_s_folders_not_in_a_study(self):
        # Where `cells_volume` puts it: the parent of a run's own folder,
        # which for every engine is under its workdir (engine_runs/, ignored).
        with open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as handle:
            self.assertIn("engine_runs/", handle.read().split())


class AMeshAgainstItsGeometry(unittest.TestCase):
    """`mesh_against_geometry` on a record as `Body.record()` makes it."""

    def record(self, deficit):
        volume = 2.1124069e-05
        return {"deficit": deficit, "volume_m3": volume,
                "meshed_m3": volume * (1 - deficit)}

    def test_past_one_per_cent_with_no_tolerance_is_said(self):
        note = g4native.mesh_against_geometry(self.record(0.0164169), {}, "Fuel")
        self.assertIn("Fuel: its mesh encloses 1.642 % less than the geometry it is a mesh of", note)
        self.assertIn("more than 1 %, and no volume_tolerance is stated", note)

    def test_under_one_per_cent_is_not_said(self):
        self.assertIsNone(g4native.mesh_against_geometry(self.record(0.00412), {},
                                                         "Fuel"))

    def test_a_stated_tolerance_refuses_beyond_it(self):
        with self.assertRaises(ValueError) as caught:
            g4native.mesh_against_geometry(self.record(0.0164169),
                                           {"volume_tolerance": 0.01}, "Fuel")
        self.assertIn("beyond the volume_tolerance of 1.000%", str(caught.exception))
        self.assertIsNone(g4native.mesh_against_geometry(
            self.record(0.0164169), {"volume_tolerance": 0.02}, "Fuel"))

    def test_a_mesh_nothing_measured_says_nothing(self):
        self.assertIsNone(g4native.mesh_against_geometry(
            {"deficit": None}, {"volume_tolerance": 0.001}, "Fuel"))


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class TheShortfallIsSaidWhereTheMeshIsMade(unittest.TestCase):
    """In the app for a mesh the app sends - in the record that travels with
    it, since the worker has no geometry to measure - and in the worker for a
    mesh the worker makes. Study 28's pin is meshed at run time, at its first
    carry, so a note made at compile would never see it."""

    # Study 28's own Fuel, 0.41 cm across and 40 cm long, as its file states
    # it - in centimetres. The same cylinder typed in metres meshes to 8,046
    # nodes and -1.621 %: 0.41 x 0.01 is not 0.0041 to the last bit, and gmsh's
    # mesh follows the last bit.
    import json as _json
    with open(os.path.join(ROOT, "studies", "28_coupled_pin.json"),
              encoding="utf-8") as _handle:
        PIN = next(v for v in _json.load(_handle)["model"]["geometry"]["volumes"]
                   if v["name"] == "Fuel")

    def adapter(self, **more):
        options = {"backend": "g4fem", "mesh_size": 0.0015, "conductivity": 3.0,
                   "where": ["Fuel"], "boundary": {"Fuel": {"side": 900.0}},
                   "axis": "z", "cells": 4}
        options.update(more)
        return g4engine.make_adapter("meshfem", "probe", options)

    def test_study_28s_pin_falls_short_by_1_642_per_cent(self):
        # The number stage 6's records gave as -1.634 % was a pin a tenth as
        # long, in a review's probe; this is the study's own, at its 1.5 mm.
        record = g4volmesh.Body.from_volume(self.PIN).mesh(size=0.0015).record()
        self.assertEqual(record["nodes"], 7975)
        self.assertAlmostEqual(record["deficit"], 0.0164169, places=6)

    def test_the_volume_the_flux_is_divided_by_is_the_formula_s_not_the_mesh_s(self):
        # Gate, B1 - measured, not assumed: what study 28's compiled engines
        # are handed for the pin is its tube's formula to the last bit, and
        # the mesh the finite-element solve runs on encloses 1.642 % less. So
        # OpenMC's heating per m3 carries none of the faceting.
        import g4blocks         # noqa: F401  (registers the block types)
        import g4compile
        import g4regions
        import g4study
        study = g4study.Study.load(os.path.join(ROOT, "studies",
                                                "28_coupled_pin.json"))
        plan = g4compile.compile_study(study, study.spec())
        handed = {name: next(s.volume_m3 for s in block.snapshot_at(0.0, {})
                             if s.name == "Fuel")
                  for name, block in plan.engines.items()}
        formula = g4regions.shape_volume(self.PIN)
        self.assertEqual(sorted(handed), ["engine:meshfem:precompute",
                                          "engine:openmc:precompute"])
        self.assertTrue(all(v == formula for v in handed.values()), handed)
        record = g4volmesh.Body.from_volume(self.PIN).mesh(size=0.0015).record()
        self.assertAlmostEqual((formula - record["meshed_m3"]) / formula,
                               0.0164169, places=6)

    def test_the_app_puts_it_in_the_record_that_travels_with_the_mesh(self):
        adapter = self.adapter()
        adapter.mesh_for("Fuel", {"volumes": [self.PIN]})
        said = adapter.mesh_record("Fuel")[g4native.against_key("Fuel")]
        self.assertIn("Fuel: its mesh encloses 1.642 % less than the geometry it is a mesh of", said)

    def test_a_stated_tolerance_refuses_the_mesh_in_the_app(self):
        with self.assertRaises(ValueError) as caught:
            self.adapter(volume_tolerance=0.01).mesh_for(
                "Fuel", {"volumes": [self.PIN]})
        self.assertIn("volume_tolerance of 1.000%", str(caught.exception))
        adapter = self.adapter(volume_tolerance=0.02)
        adapter.mesh_for("Fuel", {"volumes": [self.PIN]})
        self.assertNotIn(g4native.against_key("Fuel"), adapter.mesh_record("Fuel"))

    def test_the_worker_says_it_of_a_mesh_it_makes(self):
        adapter = self.adapter()
        request = g4engine.Request([("temperature", "Fuel")], [],
                                   geometry={"volumes": [self.PIN]}).to_dict()
        request["inputs"] = {"heat_source": {"Fuel": 10.0}}
        folder = tempfile.mkdtemp(prefix="g4mesh_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        answer = g4native.solve_meshfem(request, adapter.options(), Path(folder))
        said = answer["provenance"][g4native.against_key("Fuel")]
        self.assertIn("Fuel: its mesh encloses 1.642 % less than the geometry it is a mesh of", said)
        self.assertIn(said, answer["log"])


if __name__ == "__main__":
    program = unittest.main(exit=False, verbosity=1)
    if program.result.wasSuccessful():
        print("\nONE BODY, TWO DESCRIPTIONS, MEASURED AGAINST EACH OTHER")
    sys.exit(0 if program.result.wasSuccessful() else 1)
