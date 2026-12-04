"""
Stage 7b, M0b: the shipped studies re-made on measured values, on the project owner's
word (8 October 2026) - what each item of M0B_TABLE.md makes true of the
shipped files and of the code that reads them.

    python tests/test_remade_studies.py

Runs 15, 02, 18 and 13/20 and the slab's plan (seconds each); 02 runs once.
"""
import glob
import json
import math
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4blocks  # noqa: E402,F401
import g4compile  # noqa: E402
import g4molecule  # noqa: E402
import g4props  # noqa: E402
import g4runfile  # noqa: E402
import g4study  # noqa: E402
import g4studytypes  # noqa: E402

STUDIES = os.path.join(ROOT, "studies")
EXAMPLES = os.path.join(ROOT, "examples", "engines")
RUNS = {}


def path_of(name):
    return os.path.join(EXAMPLES if name.startswith("slab") else STUDIES, name)


def compiled(name):
    study = g4study.Study.load(path_of(name))
    plan = g4compile.compile_study(study, study.spec())
    assert not plan.problems, (name, plan.problems)
    return study, plan


def ran(name):
    if name not in RUNS:
        study, plan = compiled(name)
        RUNS[name] = (study, plan, plan.run())
    return RUNS[name]


def goal_on(study, quantity, body):
    return next(g for g in study.goals if g.quantity == quantity and body in g.where)


class MassFlowIsALoad(unittest.TestCase):
    """08's and 15's stated coolant flow reaches the coolant's m_dot - and 15's
    survival verdict flips to FAIL, as its authors' numbers have it."""

    def test_the_load_is_wired_to_the_coolant(self):
        for name, body, value in (("08_electrolyzer.json", "Stack", 3.0),
                                  ("15_chip.json", "Heatsink", 0.02)):
            with self.subTest(study=name):
                _study, plan = compiled(name)
                self.assertEqual(plan.constants.get(f"mass_flow@{body}"), value,
                                 plan.constants)

    def test_15s_survival_fails(self):
        study, _plan, result = ran("15_chip.json")
        goal = goal_on(study, "survival", "Die")
        value = g4studytypes.goal_value(result, goal)
        criterion = g4studytypes.goal_criterion(goal)
        self.assertLess(value, criterion.value)
        self.assertAlmostEqual(value, 0.9138, places=3)

    def flow(self, value, where="Heatsink"):
        study = g4study.Study.load(path_of("15_chip.json"))
        for applied in study.loads:
            if applied.load == "mass_flow":
                applied.value, applied.where = value, [where]
        return g4compile.compile_study(study, study.spec())

    def test_a_flow_not_above_zero_is_refused_by_name(self):
        # Review 12, N1: 0 or below ran the coolant as endless - 15 passed.
        for value in (0.0, -0.02):
            with self.subTest(value=value):
                plan = self.flow(value)
                refused = [p for p in plan.problems if p.startswith("mass_flow ")]
                self.assertEqual(len(refused), 1, plan.problems)
                self.assertEqual(refused[0], f"mass_flow {value:g} kg/s on Heatsink is outside "
                                 f"what this model takes: above 0 - a stopped pump is not a "
                                 f"coolant held at its inlet.")
                self.assertFalse(plan.ready())

    def test_a_coolant_with_no_flow_stated_is_said_to_be_endless(self):
        # Gate's ruling on N1: the zero branch stays for a body with no flow
        # load, and says what it is. 02's Heatsink and 13's Broth run so.
        for name, body in (("02_fusion.json", "Heatsink"), ("13_bioreactor.json", "Broth")):
            with self.subTest(study=name):
                _study, plan = compiled(name)
                self.assertIn(f"convection.correlation in {body} runs with no coolant flow "
                              f"stated, so its coolant is taken as endless - held at its "
                              f"inlet temperature. State its flow (a mass_flow load) to run "
                              f"it as a stream.", plan.notes)
        for name in ("01_msr.json", "05_dry_cask.json", "08_electrolyzer.json", "15_chip.json"):
            with self.subTest(study=name):     # fed: by a load, or by a method
                self.assertFalse([n for n in compiled(name)[1].notes if "taken as endless" in n])

    def test_a_flow_on_a_body_no_coolant_reads_is_said(self):
        # Review 12, N5: on the Die it landed on a port nothing reads.
        plan = self.flow(0.02, "Die")
        self.assertIn("Coolant flow: 0.02 kg/s in Die - nothing in Die reads mass_flow, "
                      "so it has no effect there.", plan.notes)

    def test_19s_flux_on_its_array_is_said_to_be_read_by_nothing(self):
        # The same note, measured over the 51 files: it holds of one shipped
        # load - 19's neutron flux names the Array, where no method reads it
        # (removing it there moves nothing but the load's own signal).
        _study, plan = compiled("19_satellite.json")
        self.assertIn("Neutron flux: 2000 n/cm2/s in Avionics, Array - nothing in Array "
                      "reads neutron_flux, so it has no effect there.", plan.notes)

    def test_a_load_an_engine_is_fed_is_not_said_to_have_no_effect(self):
        # Review 13, T1: 28's heat load on Fuel lands on meshfem's
        # heat_source@Fuel, which the engine needs; N5's note asked the
        # coupled model's domains only and said "no effect there".
        study = g4study.Study.load(path_of("28_coupled_pin.json"))
        study.loads.append(g4study.Applied(load="heat_load", where=["Fuel"], value=5.0))
        plan = g4compile.compile_study(study, study.spec())
        fed = [block.name for block in plan.engines.values()
               if plan.model.connection_into(block.name, "heat_source@Fuel") is not None]
        self.assertEqual(fed, ["engine_meshfem_precompute"])
        self.assertFalse([n for n in plan.notes if "Heating power" in n], plan.notes)

    def test_a_load_no_method_reads_is_said_of_the_whole_model(self):
        # Three shipped loads land on a port no domain or engine reads; they
        # keep the older whole-model note, not N5's per-body one.
        for name, said in (
                ("02_fusion.json", "Neutron flux: 1e+14 n/cm2/s in Armour"),
                ("07_solid_state.json", "Electrical current: 0.032 A in Anode"),
                ("17_pressure_vessel.json", "Neutron flux: 6.33714e+10 n/cm2/s in Vessel")):
            with self.subTest(study=name):
                quantity = "current" if "current" in said else "neutron_flux"
                self.assertIn(f"{said} - nothing in this model reads {quantity}, so it has "
                              f"no effect on the answer.", compiled(name)[1].notes)

    def test_a_flow_stated_and_refused_is_not_said_to_be_endless(self):
        # Review 13, T2: beside the refusal, the coolant was also said to
        # run "with no coolant flow stated".
        for value in (0.0, float("nan")):
            with self.subTest(value=value):
                plan = self.flow(value)
                self.assertTrue([p for p in plan.problems if p.startswith("mass_flow ")])
                self.assertFalse([n for n in plan.notes if "taken as endless" in n], plan.notes)


class APhaseIsStated(unittest.TestCase):
    """01's Core, a fuel salt no ready-made material matches, states its
    phase; a word that is no phase is refused by name."""

    def test_the_core_reads_liquid_and_its_file_says_so(self):
        with open(os.path.join(STUDIES, "01_msr.json"), encoding="utf-8") as handle:
            core = json.load(handle)["model"]["regions"]["Core"]["mixture"]
        self.assertEqual(core["phase"]["value"], "liquid")
        mixture = g4molecule.Mixture.from_dict(core)
        self.assertEqual(mixture.dominant_phase(), "liquid")
        self.assertEqual(mixture.to_dict()["phase"], core["phase"])

    def test_a_stated_phase_beats_the_label_and_is_taken_back(self):
        water = g4molecule.material("Light water").mixture()
        water.state_phase("gas", "stated by you")
        self.assertEqual(water.dominant_phase(), "gas")
        water.state_phase(None)
        self.assertEqual(water.dominant_phase(), "liquid")

    def test_a_word_that_is_no_phase_is_refused(self):
        with self.assertRaises(g4props.PropertyError) as caught:
            g4molecule.Mixture().state_phase("plasma")
        self.assertIn("'plasma' is no phase", str(caught.exception))


class ALimitFollowsTheMaterial(unittest.TestCase):
    """melt_generic follows a body's measured melting point; where none is
    known the catalogue's 1700 K stands and is said."""

    def test_18s_structure_is_judged_against_925_k(self):
        study, plan = compiled("18_hypersonic.json")
        criterion = g4studytypes.goal_criterion(goal_on(study, "temperature", "Structure"))
        self.assertEqual(criterion.value, 925)
        self.assertIn("925 K", goal_on(study, "temperature", "Structure").describe())

    def test_a_melting_point_stated_for_the_body_is_its_limit(self):
        # Review 12, N2: a stated (YOURS) value beats the recipe's.
        study = g4study.Study.load(path_of("18_hypersonic.json"))
        spec = study.spec()
        spec.regions["Structure"].mixture.state("melting_point", 450.0)
        plan = g4compile.compile_study(study, spec)
        criterion = g4studytypes.goal_criterion(goal_on(study, "temperature", "Structure"))
        self.assertEqual(criterion.value, 450.0)
        self.assertIn("temperature in Structure is judged against Structure's stated melting "
                      "point, 450 K (stated), in place of 1700 K written for structural steel.",
                      plan.notes)
        # Structure peaks at about 481 K: by its own stated melting point the
        # goal fails (it passed against the recipe's 925 K).
        result = plan.run()
        goal = goal_on(study, "temperature", "Structure")
        peak = g4studytypes.goal_value(result, goal)
        self.assertGreater(peak, 450.0)
        self.assertGreater(peak, g4studytypes.goal_criterion(goal).value)

    def test_a_body_with_no_known_melting_point_keeps_1700_k(self):
        for name, body in (("13_bioreactor.json", "Broth"), ("20_ev_crash.json", "Cabin"),
                           ("slab_too_hot_study.json", "Slab")):
            with self.subTest(study=name):
                study, plan = compiled(name)
                self.assertEqual(g4studytypes.goal_criterion(
                    goal_on(study, "temperature", body)).value, 1700.0)
                self.assertTrue([n for n in plan.notes if "not known" in n and body in n])


class TheArrayIsBesideTheBus(unittest.TestCase):
    """19's Array, 80 cm wide in a 60 cm bus, stuck out of it: re-made beside
    the bus, against its +y face."""

    def test_no_child_sticks_out_and_the_array_is_the_worlds(self):
        study, plan = compiled("19_satellite.json")
        spec = study.spec()
        self.assertEqual(spec.crossing_children(), [])
        self.assertEqual(spec.regions["Array"].volume["mother"], "World")
        self.assertFalse([n for n in plan.notes if "sticks out" in n])

    def test_it_touches_the_bus_and_does_not_overlap_it(self):
        spec = g4study.Study.load(path_of("19_satellite.json")).spec()

        def extent(name):
            volume = spec.regions[name].volume
            half = volume["params"]
            pos = volume.get("pos") or {}
            return [(float(pos.get(a, 0.0)) - float(half[f"half_{a}"]),
                     float(pos.get(a, 0.0)) + float(half[f"half_{a}"])) for a in "xyz"]
        bus, array = extent("Bus"), extent("Array")
        self.assertAlmostEqual(array[1][0], bus[1][1], places=9)     # face to face in y
        self.assertTrue(array[1][0] >= bus[1][1])


class DisplacementDamageIsASolids(unittest.TestCase):
    """02's Breeder reads liquid: its dpa is withheld and said, never computed
    on a solid's threshold; a goal asking it is refused at compile."""

    def test_withheld_and_said(self):
        _study, _plan, result = ran("02_fusion.json")
        self.assertNotIn("model.dpa@Breeder", result.names)
        self.assertIn("model.dpa@Armour", result.names)
        words = result.withheld.get("model.dpa@Breeder", "")
        self.assertIn("liquid", words)
        self.assertIn("FLiBe (Li-7)", words)

    def test_a_goal_on_it_is_refused(self):
        study = g4study.Study.load(path_of("02_fusion.json"))
        study.goals.append(g4study.Goal(ask="dpa in the breeder?", quantity="dpa", where=["Breeder"]))
        plan = g4compile.compile_study(study, study.spec())
        self.assertTrue([p for p in plan.problems if "dpa in Breeder" in p and "liquid" in p],
                        plan.problems)


class EveryValueIsInsideTheRanges(unittest.TestCase):
    """H2's ranges hold every number the re-made files carry: stated, a
    mixture's own, and a ready-made material's measured `properties`."""

    def test_every_file(self):
        files = sorted(glob.glob(os.path.join(STUDIES, "*.json"))) + \
            sorted(glob.glob(os.path.join(EXAMPLES, "*study*.json")))
        seen = 0
        for path in files:
            with open(path, encoding="utf-8") as handle:
                regions = (json.load(handle).get("model") or {}).get("regions") or {}
            for body, region in (regions.items() if isinstance(regions, dict) else []):
                mixture = region.get("mixture") or {}
                values = [(q, e["value"]) for q, e in (mixture.get("properties") or {}).items()]
                values += [(q, e["value"]) for q, e in (mixture.get("stated") or {}).items()]
                values += [(q, mixture[k]) for q, k in (("conductivity", "conductivity"),
                                                        ("specific_heat", "specific_heat"))
                           if mixture.get(k) is not None]
                for quantity, value in values:
                    seen += 1
                    self.assertIsNone(g4props.range_refusal(quantity, value),
                                      (os.path.basename(path), body, quantity, value))
        self.assertGreater(seen, 100)


class NoShippedFileRunsOnEstimatesOfAMaterialItIs(unittest.TestCase):
    """M0a's note for an old file - a body that is a ready-made material by
    its parts and density, kept without its name - is said of no shipped
    file once they are re-made (M0b)."""

    def test_none_said(self):
        for path in sorted(glob.glob(os.path.join(STUDIES, "*.json"))):
            name = os.path.basename(path)
            with self.subTest(study=name):
                study = g4study.Study.load(path)
                plan = g4compile.compile_study(study, study.spec())
                self.assertEqual([n for n in plan.notes if "keeps no material's name" in n], [])


class ALibraryThatMovedIsSaidAsTheLibrarys(unittest.TestCase):
    """Reviewer's K1 on M1a, landing where it bites: a ready-made material's
    measured value that moved in the library after a run is said as the
    library's, the file unchanged - not as another study."""

    def test_said(self):
        study, plan = compiled("02_fusion.json")
        folder = tempfile.mkdtemp(prefix="remade_k1_")
        try:
            g4runfile.save(plan, plan.run(), os.path.join(folder, "run"))
            salt = g4molecule.material("FLiBe (Li-7)")
            before = salt.properties["conductivity"]
            salt.properties["conductivity"] = before + 1.0
            try:
                said = g4runfile.load(os.path.join(folder, "run"),
                                      study=g4study.Study.load(path_of("02_fusion.json"))).said
            finally:
                salt.properties["conductivity"] = before
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        self.assertEqual([s for s in said if "not the same study" in s], [], said)
        moved = [s for s in said if "conductivity" in s]
        self.assertTrue(moved and all("library" in s for s in moved), said)
        stored = [s for s in moved if "moved in the library since this run" in s]
        self.assertEqual(len(stored), 1, said)
        self.assertIn(f"Breeder's FLiBe (Li-7) conductivity moved in the library since this run: "
                      f"{before!r} W/m/K then, {before + 1.0!r} W/m/K now", stored[0])
        self.assertIn("this value is the library's, not the file's", stored[0])
        self.assertTrue("the run computed on the value it read then, " in stored[0]
                        or "no method of the run read it" in stored[0], stored[0])
        self.assertNotIn("file is unchanged", stored[0])     # review 12, N6


if __name__ == "__main__":
    print("THE SHIPPED STUDIES, RE-MADE ON MEASURED VALUES")
    unittest.main(verbosity=1)
