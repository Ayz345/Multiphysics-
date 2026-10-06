"""
Stage 7b, M0a: a saved substance keeps what was measured, and a body inside
another is said where the other's mass counts its space.

    python tests/test_saved_substance.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4blocks  # noqa: E402,F401
import g4compile  # noqa: E402
import g4study  # noqa: E402


def plan_of(name):
    """The compiled plan of a shipped study - which must compile: a note
    missing from a plan that stopped early would pass for 'nothing said'."""
    study = g4study.Study.load(os.path.join(ROOT, "studies", name))
    plan = g4compile.compile_study(study, study.spec())
    assert not plan.problems, (name, plan.problems)
    return plan


class ANestedMotherIsSaid(unittest.TestCase):
    """The floor (Gate, 6 October): until a child's space is cut out of its
    mother, the run's account says, per mother, that its mass and heat
    capacity count the child's space too."""

    def test_the_coating_says_it_counts_the_blades_space(self):
        notes = plan_of("10_gas_turbine.json").notes
        said = [n for n in notes if n.startswith("Coating's mass and heat capacity")]
        self.assertEqual(len(said), 1, notes)
        self.assertIn("Blade's space too", said[0])
        self.assertIn("86.2 %", said[0])

    def test_a_mother_with_several_children_names_each_once(self):
        said = [n for n in plan_of("19_satellite.json").notes if n.startswith("Bus's mass")]
        self.assertEqual(len(said), 1)
        for child in ("Avionics", "Array", "Battery"):
            self.assertIn(child, said[0])

    def test_a_child_in_a_hollow_mothers_bore_is_not_said(self):
        for name, mother in (("13_bioreactor.json", "Jacket"), ("17_pressure_vessel.json", "Vessel")):
            with self.subTest(study=name):
                notes = plan_of(name).notes
                self.assertEqual([n for n in notes if n.startswith(f"{mother}'s mass")], [])

    def test_a_study_with_no_nesting_says_nothing_of_it(self):
        notes = plan_of("01_msr.json").notes
        self.assertEqual([n for n in notes if "space too" in n], [])


class AnOldFileSaysWhatItRunsOn(unittest.TestCase):
    """(b): a file written before stage 7b keeps no material's name, so a
    region built from a recipe reopens on mixing-rule estimates. Its numbers
    do not move; the run's account says, per region, which measured value it
    is not using."""

    def test_the_msr_vessel_says_inconel_718_and_its_measured_values(self):
        notes = plan_of("01_msr.json").notes
        said = [n for n in notes if n.startswith("Vessel has Inconel 718's")]
        self.assertEqual(len(said), 1, notes)
        for words in ("conductivity", "11.4", "estimated", "yield_strength", "1.03e+09"):
            self.assertIn(words, said[0])

    def test_a_region_whose_density_differs_from_the_recipes_is_not_that_recipe(self):
        # the fuel of study 28 has UO2's composition at 10.4 g/cm3, not 10.97
        notes = plan_of("28_coupled_pin.json").notes
        self.assertEqual([n for n in notes if n.startswith("Fuel has ")], [])

    def test_a_region_that_reads_the_same_either_way_is_not_said(self):
        # UO2 enriched keeps its measured values whatever the file holds
        notes = plan_of("05_dry_cask.json").notes
        self.assertEqual([n for n in notes if n.startswith("Fuel has ")], [])
        self.assertEqual(len([n for n in notes if n.startswith("Cladding has Zircaloy-4's")]), 1)


class AStoredLabelIsCheckedNotTrusted(unittest.TestCase):
    """Conditions (1) and (2): a file's material name holds only while its
    parts and density are that material's; a measured value the file stored
    that the app's library no longer holds is said, never used in silence."""

    def stored(self, name="Inconel 718", **change):
        import g4molecule
        data = g4molecule.material(name).mixture().to_dict()
        data["label"] = name
        data["properties"] = {q: {"value": v, "source": "measured for this material"}
                              for q, v in g4molecule.material(name).properties.items()}
        data.update(change)
        return data

    def test_a_label_over_its_own_recipe_runs_on_measured_values(self):
        import g4molecule
        import g4props
        mixture = g4molecule.Mixture.from_dict(self.stored())
        self.assertEqual(mixture.label, "Inconel 718")
        value = g4props.mixture_property("conductivity", mixture)
        self.assertEqual((value.value, value.tier), (11.4, "measured"))
        self.assertEqual(mixture.load_notes, [])

    def test_a_label_over_another_density_loads_as_estimates_and_says_why(self):
        import g4molecule
        import g4props
        mixture = g4molecule.Mixture.from_dict(self.stored(density=8.0))
        self.assertIsNone(mixture.label)
        self.assertEqual(g4props.mixture_property("conductivity", mixture).tier, "mixed")
        self.assertEqual(len(mixture.load_notes), 1)
        for words in ("Inconel 718", "density", "8", "8.19", "estimates"):
            self.assertIn(words, mixture.load_notes[0])

    def test_a_label_over_other_parts_loads_as_estimates_and_says_why(self):
        import g4molecule
        data = self.stored()
        data["components"] = [[name, x * (2.0 if i == 0 else 1.0)]
                              for i, (name, x) in enumerate(data["components"])]
        mixture = g4molecule.Mixture.from_dict(data)
        self.assertIsNone(mixture.label)
        self.assertIn("parts", mixture.load_notes[0])

    def test_a_label_the_app_no_longer_holds_is_said(self):
        import g4molecule
        data = self.stored()
        data["label"] = "Unobtainium 9"
        mixture = g4molecule.Mixture.from_dict(data)
        self.assertIsNone(mixture.label)
        self.assertIn("Unobtainium 9", mixture.load_notes[0])

    def test_a_stored_value_the_library_no_longer_holds_is_said_with_both(self):
        import g4molecule
        import g4props
        data = self.stored()
        data["properties"]["conductivity"] = {"value": 9.9, "source": "an older library"}
        mixture = g4molecule.Mixture.from_dict(data)
        self.assertEqual(g4props.mixture_property("conductivity", mixture).value, 11.4)
        said = [n for n in mixture.load_notes if "conductivity" in n]
        self.assertEqual(len(said), 1)
        for words in ("9.9", "11.4", "an older library"):
            self.assertIn(words, said[0])


class TheWindowsHandOver(unittest.TestCase):
    """(c): the one backend function the window calls when a material is
    picked and maybe edited (Frontend builds on it)."""

    def parts(self, name):
        import g4molecule
        recipe = g4molecule.material(name)
        return [(n, a) for n, a in recipe.components], recipe.density, recipe.basis

    def test_a_pick_left_as_it_is_keeps_the_name_and_measured_values(self):
        import g4molecule
        import g4props
        components, density, basis = self.parts("316 stainless steel")
        mixture, note = g4molecule.picked_mixture("316 stainless steel", components, density, basis)
        self.assertEqual(mixture.label, "316 stainless steel")
        self.assertIsNone(note)
        self.assertEqual(g4props.mixture_property("conductivity", mixture).value, 16.2)

    def test_an_edit_makes_them_estimates_and_says_so(self):
        import g4molecule
        import g4props
        components, density, basis = self.parts("316 stainless steel")
        for changed in ((components, 7.5), (components[:-1], density)):
            with self.subTest(changed=changed[1]):
                mixture, note = g4molecule.picked_mixture("316 stainless steel", *changed, basis)
                self.assertIsNone(mixture.label)
                self.assertEqual(g4props.mixture_property("conductivity", mixture).tier, "mixed")
                self.assertIn("316 stainless steel", note)
                self.assertIn("estimate", note)

    def test_no_pick_is_a_mixture_of_its_parts_with_nothing_to_say(self):
        import g4molecule
        mixture, note = g4molecule.picked_mixture(None, [("Water", 1.0)], 1.0)
        self.assertIsNone(mixture.label)
        self.assertIsNone(note)


class StoredCountsWin(unittest.TestCase):
    """(g): a custom molecule that stores the counts it was read as stops
    depending on the reader's grammar; where its formula reads otherwise
    now, that is said."""

    def entry(self, formula, counts=None):
        data = {"name": "mine", "formula": formula, "density": 2.0, "phase": "solid",
                "bond_energy": 0.0, "g_value": 0.0, "description": ""}
        if counts is not None:
            data["counts"] = counts
        return data

    def test_counts_that_agree_say_nothing(self):
        import g4molecule
        m = g4molecule.Molecule.from_dict(self.entry("CuSO4*5H2O", {"Cu": 1, "S": 1, "O": 9, "H": 10}))
        self.assertEqual(m.elements, {"Cu": 1.0, "S": 1.0, "O": 9.0, "H": 10.0})
        self.assertIsNone(m.read_note)

    def test_counts_win_over_a_formula_that_reads_otherwise_and_it_is_said(self):
        import g4molecule
        m = g4molecule.Molecule.from_dict(self.entry("CuSO4.5H2O", {"Cu": 1, "S": 1, "O": 5.5, "H": 2}))
        self.assertEqual(m.elements, {"Cu": 1.0, "S": 1.0, "O": 5.5, "H": 2.0})
        for words in ("'mine'", "stored counts", "CuSO5.5H2", "CuSO9H10"):
            self.assertIn(words, m.read_note)

    def test_counts_win_over_a_formula_that_no_longer_reads(self):
        import g4molecule
        m = g4molecule.Molecule.from_dict(self.entry("H2.O", {"H": 2, "O": 1}))
        self.assertEqual(m.elements, {"H": 2.0, "O": 1.0})
        self.assertIn("no longer reads", m.read_note)


class AnEstimateSaysHowFarSuchARuleHasMissed(unittest.TestCase):
    """(e): beside a mixed value of the five properties a mixing rule has
    missed by several times, the measured worst miss; nothing beside the rest."""

    def estimate(self, quantity, name="316 stainless steel"):
        import g4molecule
        import g4props
        unlabelled = g4molecule.Mixture.from_dict(
            g4molecule.material(name).mixture().to_dict(measured=False))
        return g4props.mixture_property(quantity, unlabelled)

    def test_conductivity_and_the_others_carry_their_worst_miss(self):
        for quantity, factor in (("conductivity", "x7.5"), ("resistivity", "x14"),
                                 ("yield_strength", "x7.9")):
            with self.subTest(quantity=quantity):
                value = self.estimate(quantity)
                self.assertEqual(value.tier, "mixed")
                self.assertIn(factor, value.note)
                self.assertIn("measured materials", value.note)

    def test_a_property_mixing_rules_get_close_on_says_nothing_of_it(self):
        self.assertNotIn("missed", self.estimate("specific_heat").note)


class ALimitWrittenForAnotherMaterialIsSaid(unittest.TestCase):
    """(h): a goal judged against a criterion that stands in for a material's
    property, on a body of another material, says so in its own line."""

    def test_the_hypersonic_structure_names_aluminiums_own_melting_point(self):
        said = [n for n in plan_of("18_hypersonic.json").notes if "written for structural steel" in n]
        self.assertEqual(len(said), 1, plan_of("18_hypersonic.json").notes)
        for words in ("Structure", "1700 K", "Aluminium 6061", "melting_point", "925"):
            self.assertIn(words, said[0])

    def test_a_body_whose_own_limit_is_not_known_says_that(self):
        said = [n for n in plan_of("20_ev_crash.json").notes if "written for structural steel" in n]
        self.assertEqual(len(said), 1)
        self.assertIn("not known", said[0])

    def test_a_goal_on_a_criterion_that_is_no_materials_property_says_nothing(self):
        self.assertEqual([n for n in plan_of("17_pressure_vessel.json").notes if "written for" in n], [])


class TheAppsSaveKeepsWhatWasMeasured(unittest.TestCase):
    """(a) and (g): the app's own save writes a region's material name and
    measured values, and a custom molecule's counts; the makers, by an
    explicit keyword, write exactly what they wrote before, until M0b."""

    def study_with_inconel(self):
        import g4molecule
        import g4regions
        study = g4study.Study.load(os.path.join(ROOT, "studies", "01_msr.json"))
        spec = study.spec()
        spec.regions["Vessel"].mixture = g4molecule.material("Inconel 718").mixture()
        spec.molecules["blue vitriol"] = g4molecule.Molecule("blue vitriol", "CuSO4*5H2O", 2.28)
        return study, spec, g4regions

    def test_a_recipe_region_saved_by_the_app_reopens_measured(self):
        import tempfile
        import g4props
        study, spec, _g4regions = self.study_with_inconel()
        path = os.path.join(tempfile.mkdtemp(prefix="m0a_"), "saved.json")
        study.save(path, spec)
        again = g4study.Study.load(path).spec()
        vessel = again.regions["Vessel"].mixture
        self.assertEqual(vessel.label, "Inconel 718")
        self.assertEqual(g4props.mixture_property("conductivity", vessel).value, 11.4)
        self.assertEqual([n for n in again.material_notes() if n.startswith("Vessel")], [])
        self.assertEqual(again.molecules["blue vitriol"].elements,
                         {"Cu": 1.0, "S": 1.0, "O": 9.0, "H": 10.0})
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn('"counts"', text)
        self.assertIn('"label": "Inconel 718"', text)

    def test_an_untouched_save_keeps_a_molecule_its_file_wrote_without_counts(self):
        # M0a's hard line: the reopen sweep's "kept" found cantera_study.json
        # rewritten - a save with nothing touched writes what was read
        import json
        study = g4study.Study.load(os.path.join(ROOT, "examples", "engines", "cantera_study.json"))
        written = study.spec().to_dict()
        self.assertTrue(written["molecules"])
        self.assertNotIn("counts", json.dumps(written["molecules"]))

    def test_the_makers_keyword_writes_todays_bytes(self):
        import json
        study, spec, _g4regions = self.study_with_inconel()
        written = spec.to_dict(measured=False)
        vessel = written["regions"]["Vessel"]["mixture"]
        self.assertEqual(sorted(vessel), ["components", "conductivity", "density", "specific_heat"])
        self.assertNotIn("counts", json.dumps(written["molecules"]))


if __name__ == "__main__":
    outcome = unittest.main(verbosity=1, exit=False)
    if not outcome.result.wasSuccessful():
        sys.exit(1)
    print("\nA SAVED SUBSTANCE KEEPS WHAT WAS MEASURED")
