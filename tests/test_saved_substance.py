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


def spec_of(name):
    return g4study.Study.load(os.path.join(ROOT, "studies", name)).spec()


def old_plan_of(name):
    """The compiled plan of a shipped study as its file was written before
    M0b's re-make - no material's name, no measured values - so what an old
    file says keeps a test now that the shipped files carry their names."""
    import tempfile
    study = g4study.Study.load(os.path.join(ROOT, "studies", name))
    folder = tempfile.mkdtemp(prefix="old_file_")
    try:
        path = os.path.join(folder, name)
        study.save(path, study.spec(), measured=False)
        old = g4study.Study.load(path)
        plan = g4compile.compile_study(old, old.spec())
    finally:
        import shutil
        shutil.rmtree(folder, ignore_errors=True)
    assert not plan.problems, (name, plan.problems)
    return plan


def crossing_19():
    """Study 19 with its Array where it was until M0b's re-make: in the Bus,
    80 cm wide in a 60 cm mother, a quarter of it sticking out - the one
    crossing child the 51 shipped files had (Gate's ruling (c)), now built
    here so the cut's handling of one keeps its test."""
    study = g4study.Study.load(os.path.join(ROOT, "studies", "19_satellite.json"))
    spec = study.spec()
    volume = spec.regions["Array"].volume
    volume["mother"], volume["pos"] = "Bus", {"x": 0, "y": 20.0, "z": 0}
    spec.sync_regions()
    return study, spec


class AChildDisplacesItsMother(unittest.TestCase):
    """The cut (Gate, 6 October): a placed child displaces its mother's
    material, as Geant4 has it. A region's volume, mass, heat capacity and
    moles are its shape less its children's space; a child in a hollow
    mother's bore takes none; a child crossing its mother, two overlapping
    children, a turned child and a part of a shape not cut yet are refused by
    name; the run's account says, per mother, what was cut and from whom."""

    def test_the_coatings_volume_is_its_shape_less_the_blade(self):
        import g4regions
        spec = spec_of("10_gas_turbine.json")
        shape = g4regions.shape_volume(spec.regions["Coating"].volume)
        blade = g4regions.shape_volume(spec.regions["Blade"].volume)
        coating = spec.regions["Coating"]
        self.assertAlmostEqual(coating.volume_m3(), shape - blade, delta=1e-18)
        self.assertAlmostEqual(coating.mass_kg(), coating.density() * 1000 * (shape - blade), delta=1e-15)
        self.assertEqual(spec.regions["Blade"].volume_m3(), blade)

    def test_the_account_says_what_was_cut_and_from_whom(self):
        notes = plan_of("10_gas_turbine.json").notes
        said = [n for n in notes if n.startswith("Coating's mass and heat capacity")]
        self.assertEqual(len(said), 1, notes)
        for words in ("Blade's space", "86.2 %", "cut out"):
            self.assertIn(words, said[0])
        study, spec = crossing_19()
        said = [n for n in g4compile.compile_study(study, spec).notes if n.startswith("Bus's mass")]
        self.assertEqual(len(said), 1)
        for child in ("Avionics", "Array", "Battery"):
            self.assertIn(child, said[0])

    def test_a_child_in_a_hollow_mothers_bore_takes_none_of_it(self):
        import g4regions
        for name, mother in (("13_bioreactor.json", "Jacket"), ("17_pressure_vessel.json", "Vessel")):
            with self.subTest(study=name):
                spec = spec_of(name)
                self.assertEqual(spec.regions[mother].volume_m3(),
                                 g4regions.shape_volume(spec.regions[mother].volume))
                self.assertEqual([n for n in plan_of(name).notes
                                  if n.startswith(f"{mother}'s mass")], [])

    def test_an_empty_child_is_a_cavity(self):
        import g4regions
        spec = spec_of("10_gas_turbine.json")
        spec.regions["Blade"].mixture = None
        spec.sync_regions()
        self.assertLess(spec.regions["Coating"].volume_m3(),
                        g4regions.shape_volume(spec.regions["Coating"].volume))

    def refused(self, spec):
        return spec.nesting_refusals()

    def test_a_box_crossing_a_box_is_cut_by_its_part_inside_and_said(self):
        # Gate's ruling (c): study 19's Array stuck out of its Bus until M0b
        study, spec = crossing_19()
        self.assertEqual(self.refused(spec), [])
        cut = dict(spec.regions["Bus"].cut)
        self.assertAlmostEqual(cut["Array"], 0.6 * 0.004 * 0.4, delta=1e-12)
        said = [n for n in g4compile.compile_study(study, spec).notes
                if n.startswith("Array sticks out")]
        self.assertEqual(len(said), 1)
        for words in ("75 %", "ill-formed for Geant4", "protrudes"):
            self.assertIn(words, said[0])

    def test_a_geant4_engine_refuses_a_daughter_that_sticks_out(self):
        study, spec = crossing_19()
        study.engine_uses.append(g4study.EngineUse("geant4", "per_step", params={}))
        plan = g4compile.compile_study(study, spec)
        said = [p for p in plan.problems if "sticks out" in p]
        self.assertEqual(len(said), 1)
        self.assertIn("Array", said[0])
        self.assertIn("Geant4", said[0])

    def test_a_child_crossing_its_mother_otherwise_is_refused_by_name(self):
        spec = spec_of("17_pressure_vessel.json")
        coolant = spec.regions["Coolant"].volume
        coolant["shape"], coolant["params"] = "box", {"half_x": 500.0, "half_y": 1.0, "half_z": 1.0}
        spec.sync_regions()
        said = self.refused(spec)
        self.assertEqual(len(said), 1)
        for words in ("Coolant", "Vessel", "crosses"):
            self.assertIn(words, said[0])

    def test_two_children_that_overlap_are_refused_by_name(self):
        spec = spec_of("19_satellite.json")
        spec.regions["Battery"].volume["pos"] = dict(spec.regions["Avionics"].volume["pos"])
        spec.regions["Battery"].volume["pos_unit"] = spec.regions["Avionics"].volume.get("pos_unit", "cm")
        spec.sync_regions()
        said = [s for s in self.refused(spec) if "overlap" in s]
        self.assertEqual(len(said), 1)
        self.assertIn("Battery", said[0])
        self.assertIn("Avionics", said[0])

    def test_a_turned_child_is_refused_by_name(self):
        spec = spec_of("10_gas_turbine.json")
        spec.regions["Blade"].volume["rotation"] = {"z": 30.0}
        spec.sync_regions()
        said = self.refused(spec)
        self.assertEqual(len(said), 1)
        self.assertIn("turned", said[0])

    def test_the_compile_refuses_what_it_cannot_cut(self):
        study = g4study.Study.load(os.path.join(ROOT, "studies", "17_pressure_vessel.json"))
        spec = study.spec()
        coolant = spec.regions["Coolant"].volume
        coolant["shape"], coolant["params"] = "box", {"half_x": 500.0, "half_y": 1.0, "half_z": 1.0}
        spec.sync_regions()
        plan = g4compile.compile_study(study, spec)
        self.assertTrue([p for p in plan.problems if "crosses" in p], plan.problems)

    def test_meshfem_refuses_a_mother_whose_child_it_would_not_cut(self):
        import g4placement
        import g4volmesh
        spec = spec_of("10_gas_turbine.json")
        volumes = g4placement.volumes(spec.config)
        coating = next(v for v in volumes if v["name"] == "Coating")
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.meshed_alone(coating, volumes, [])
        self.assertIn("Blade", str(caught.exception))
        self.assertIn("not cut", str(caught.exception))

    def test_a_study_with_no_nesting_says_nothing_of_it(self):
        notes = plan_of("01_msr.json").notes
        self.assertEqual([n for n in notes if "cut out" in n], [])


def vol(name, shape, params, mother="World", pos=(0, 0, 0), **more):
    out = {"name": name, "shape": shape, "params": params, "unit": "cm",
           "material": "G4_Fe", "mother": mother,
           "pos": dict(zip("xyz", map(float, pos))), "pos_unit": "cm"}
    out.update(more)
    return out


def built(volumes):
    import g4gen
    import g4regions
    config = g4gen.default_config()
    config["world"] = {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0, "unit": "m",
                       "material": "G4_AIR"}
    config["volumes"] = volumes
    return g4regions.SystemSpec.from_config(config)


SPHERE = lambda r, rmin=0.0: {"rmin": rmin, "rmax": r}            # noqa: E731
TUBE = lambda r, h, rmin=0.0: {"rmin": rmin, "rmax": r, "half_z": h}  # noqa: E731
BOX = lambda x, y, z: {"half_x": x, "half_y": y, "half_z": z}     # noqa: E731


class ContainmentIsExactByShapePair(unittest.TestCase):
    """The cut's review 1, D1 (Gate's ruling): a round child is judged by its
    own shape, not its bounding box - each pair with an exact rule, inside and
    just outside; where no exact rule exists the refusal says it cannot tell."""

    CASES = (   # (label, mother, child, inside?)
        ("sphere r7 in sphere r10", ("sphere", SPHERE(10)), ("sphere", SPHERE(7), (0, 0, 0)), True),
        ("sphere r7 at 3.5 in sphere r10", ("sphere", SPHERE(10)), ("sphere", SPHERE(7), (3.5, 0, 0)), False),
        ("tube r8 in tube r10", ("tube", TUBE(10, 20)), ("tube", TUBE(8, 10), (0, 0, 0)), True),
        ("tube r8 at 2.5 off axis in tube r10", ("tube", TUBE(10, 20)), ("tube", TUBE(8, 10), (2.5, 0, 0)), False),
        ("sphere r9 in tube r10", ("tube", TUBE(10, 20)), ("sphere", SPHERE(9), (0, 0, 0)), True),
        ("sphere r9 near the tube's end", ("tube", TUBE(10, 20)), ("sphere", SPHERE(9), (0, 0, 12)), False),
        ("box in sphere, corners inside", ("sphere", SPHERE(10)), ("box", BOX(5, 5, 5), (0, 0, 0)), True),
        ("box in sphere, a corner out", ("sphere", SPHERE(10)), ("box", BOX(6, 6, 6), (0, 0, 0)), False),
        ("tube in sphere, rim inside", ("sphere", SPHERE(10)), ("tube", TUBE(6, 7), (0, 0, 0)), True),
        ("tube in sphere, rim out", ("sphere", SPHERE(10)), ("tube", TUBE(8, 7), (0, 0, 0)), False),
        ("sphere in box", ("box", BOX(10, 10, 10)), ("sphere", SPHERE(9), (1, 0, 0)), True),
        ("sphere out of a box", ("box", BOX(10, 10, 10)), ("sphere", SPHERE(9), (1.5, 0, 0)), False),
        ("tube in box", ("box", BOX(10, 10, 10)), ("tube", TUBE(9, 9), (1, 0, 0)), True),
        ("box in tube, corners inside", ("tube", TUBE(10, 20)), ("box", BOX(7, 7, 5), (0, 0, 0)), True),
        ("box in tube, a corner out", ("tube", TUBE(10, 20)), ("box", BOX(7.2, 7.2, 5), (0, 0, 0)), False),
        ("sphere in the wall of a hollow sphere", ("sphere", SPHERE(10, 4)), ("sphere", SPHERE(2), (7, 0, 0)), True),
        ("sphere across a hollow sphere's inner face", ("sphere", SPHERE(10, 4)), ("sphere", SPHERE(2), (5, 0, 0)), False),
    )

    def test_each_pair_inside_is_cut_by_its_exact_volume_and_outside_is_refused(self):
        import g4regions
        for label, (mshape, mparams), (cshape, cparams, pos), inside in self.CASES:
            with self.subTest(case=label):
                child = vol("C", cshape, cparams, "M", pos)
                spec = built([vol("M", mshape, mparams), child])
                refused = spec.nesting_refusals()
                if inside:
                    self.assertEqual(refused, [], label)
                    self.assertEqual(spec.regions["M"].cut,
                                     [("C", g4regions.shape_volume(child))])
                else:
                    self.assertEqual(len(refused), 1, label)
                    self.assertIn("crosses", refused[0])

    def test_two_spheres_that_do_not_touch_are_not_an_overlap(self):
        a = vol("A", "sphere", SPHERE(3), "M", (-3, -3, 0))
        b = vol("B", "sphere", SPHERE(3), "M", (1.6, 1.6, 0))      # 6.505 apart, r 3 + 3
        self.assertEqual(built([vol("M", "box", BOX(20, 20, 20)), a, b]).nesting_refusals(), [])
        b["pos"] = {"x": 1.2, "y": 1.2, "z": 0.0}                  # 5.94 apart: they meet
        said = built([vol("M", "box", BOX(20, 20, 20)), a, b]).nesting_refusals()
        self.assertEqual(len(said), 1)
        self.assertIn("overlap", said[0])

    def test_sibling_pairs_overlap_exactly(self):
        for label, a, b, meet in (
                ("coaxial tubes apart", vol("A", "tube", TUBE(3, 3), "M", (0, 0, -4)),
                 vol("B", "tube", TUBE(3, 3), "M", (0, 0, 4)), False),
                ("parallel tubes side by side", vol("A", "tube", TUBE(3, 3), "M", (-3.1, 0, 0)),
                 vol("B", "tube", TUBE(3, 3), "M", (3.1, 0, 0)), False),
                ("parallel tubes that meet", vol("A", "tube", TUBE(3, 3), "M", (-2.9, 0, 0)),
                 vol("B", "tube", TUBE(3, 3), "M", (2.9, 0, 0)), True),
                ("a sphere off a box's corner", vol("A", "box", BOX(3, 3, 3), "M", (0, 0, 0)),
                 vol("B", "sphere", SPHERE(2), "M", (4.5, 4.5, 0)), False),
                ("a tube off a box's corner", vol("A", "box", BOX(3, 3, 3), "M", (0, 0, 0)),
                 vol("B", "tube", TUBE(2, 3), "M", (4.5, 4.5, 0)), False),
                # boxes around them overlap; the sphere is 2.12 from the rim
                ("a sphere off a tube's rim", vol("A", "tube", TUBE(3, 3), "M", (0, 0, 0)),
                 vol("B", "sphere", SPHERE(2), "M", (4.5, 0, 4.5)), False),
                ("a sphere on a tube's rim", vol("A", "tube", TUBE(3, 3), "M", (0, 0, 0)),
                 vol("B", "sphere", SPHERE(2), "M", (4.2, 0, 4.2)), True)):
            with self.subTest(case=label):
                said = built([vol("M", "box", BOX(30, 30, 30)), a, b]).nesting_refusals()
                self.assertEqual(bool(said), meet, (label, said))

    def test_where_no_exact_rule_exists_the_refusal_says_it_cannot_tell(self):
        child = vol("C", "sphere", SPHERE(2), "M", (0, 0, 0), rotation={"x": 30.0})
        said = built([vol("M", "box", BOX(10, 10, 10)), child]).nesting_refusals()
        self.assertEqual(len(said), 1)
        self.assertIn("cannot tell whether C is inside M", said[0])
        self.assertNotIn("crosses", said[0])
        self.assertNotIn("overlap", said[0])


class AHollowIsReadByItsOwnShape(unittest.TestCase):
    """The cut's review 2: E1 - a hollow mother's bore is read from its own
    centre or axis and length, not from the z axis alone; E2 - a hollow child
    or sibling is its shell, not its envelope."""

    HOLLOW_SPHERE = ("sphere", SPHERE(10, 5))
    HOLLOW_TUBE = ("tube", TUBE(10, 10, 5))
    # Reviewer's six E1 cases first, in its order, then the hollows' others
    CASES = (   # (label, mother, child, what: "bore" / "inside" / "refused")
        ("a sphere in a hollow sphere's shell", HOLLOW_SPHERE, ("sphere", SPHERE(1), (0, 0, 7)), "inside"),
        ("a box in a hollow sphere's shell", HOLLOW_SPHERE, ("box", BOX(1, 1, 1), (0, 0, 8)), "inside"),
        ("a sphere across a hollow sphere's inner face", HOLLOW_SPHERE, ("sphere", SPHERE(1), (0, 0, 5)), "refused"),
        ("a sphere outside a hollow sphere", HOLLOW_SPHERE, ("sphere", SPHERE(1), (0, 0, 20)), "refused"),
        ("a sphere in a hollow sphere's hollow", HOLLOW_SPHERE, ("sphere", SPHERE(1), (0, 0, 0)), "bore"),
        ("a tube on a hollow tube's axis past its end", HOLLOW_TUBE, ("tube", TUBE(1, 2), (0, 0, 15)), "refused"),
        ("a sphere in the hollow, off the axis", HOLLOW_SPHERE, ("sphere", SPHERE(1), (2, 2, 2)), "bore"),
        ("a tube in a hollow tube's bore", HOLLOW_TUBE, ("tube", TUBE(1, 2), (0, 0, 7)), "bore"),
        ("a tube across a hollow tube's end, in line with its bore", HOLLOW_TUBE,
         ("tube", TUBE(1, 2), (0, 0, 9)), "refused"),
        ("a hollow tube in a hollow tube's wall", ("tube", TUBE(10, 20, 2)),
         ("tube", TUBE(4, 10, 3), (0, 0, 0)), "inside"),
        ("a hollow tube across a hollow tube's bore", ("tube", TUBE(10, 20, 2)),
         ("tube", TUBE(4, 10, 1.5), (0, 0, 0)), "refused"),
        ("a hollow sphere in a hollow sphere's shell", ("sphere", SPHERE(10, 2)),
         ("sphere", SPHERE(9, 3), (0, 0, 0)), "inside"),
        ("a hollow tube in a sphere", ("sphere", SPHERE(10)),
         ("tube", TUBE(6, 7, 5), (0, 0, 0)), "inside"),
    )

    def test_each_child_of_a_hollow_or_hollow_child_reads_as_it_is(self):
        import g4regions
        for label, (mshape, mparams), (cshape, cparams, pos), what in self.CASES:
            with self.subTest(case=label):
                child = vol("C", cshape, cparams, "M", pos)
                spec = built([vol("M", mshape, mparams), child])
                refused = spec.nesting_refusals()
                if what == "refused":
                    self.assertEqual(len(refused), 1, label)
                    self.assertIn("crosses", refused[0])
                    continue
                self.assertEqual(refused, [], label)
                cut = 0.0 if what == "bore" else g4regions.shape_volume(child)
                self.assertEqual(spec.regions["M"].cut, [("C", cut)] if cut else [],
                                 label)

    def test_the_bore_of_a_hollow_sphere_is_read_from_its_centre(self):
        import g4regions
        # Reviewer's first case: in the shell, which the z axis alone read
        # as the bore - cut 0 and nothing said
        child = vol("C", "sphere", SPHERE(1), "M", (0, 0, 7))
        mother = vol("M", "sphere", SPHERE(10, 5))
        self.assertEqual(g4regions._child_space(child, mother),
                         ("inside", g4regions.shape_volume(child)))

    def test_a_hollow_sibling_is_its_shell(self):
        box = vol("M", "box", BOX(20, 20, 20))
        for label, a, b, meet in (
                ("a sphere in a sibling tube's hollow", vol("T", "tube", TUBE(6, 10, 4), "M"),
                 vol("P", "sphere", SPHERE(2), "M"), False),
                ("a sphere through a sibling tube's wall", vol("T", "tube", TUBE(6, 10, 4), "M"),
                 vol("P", "sphere", SPHERE(2), "M", (3, 0, 0)), True),
                ("a tube in a sibling tube's hollow", vol("T", "tube", TUBE(6, 10, 4), "M"),
                 vol("P", "tube", TUBE(3, 10), "M", (0.5, 0, 0)), False),
                ("a tube through a sibling tube's wall", vol("T", "tube", TUBE(6, 10, 4), "M"),
                 vol("P", "tube", TUBE(3, 10), "M", (1.5, 0, 0)), True),
                ("a box in a sibling tube's hollow", vol("T", "tube", TUBE(6, 10, 4), "M"),
                 vol("P", "box", BOX(2, 2, 5), "M"), False),
                ("a box through a sibling tube's wall", vol("T", "tube", TUBE(6, 10, 4), "M"),
                 vol("P", "box", BOX(3, 3, 5), "M"), True),
                ("a box in a sibling sphere's hollow", vol("S", "sphere", SPHERE(8, 5), "M"),
                 vol("P", "box", BOX(2, 2, 2), "M"), False),
                ("a sphere through a sibling sphere's shell", vol("S", "sphere", SPHERE(8, 5), "M"),
                 vol("P", "sphere", SPHERE(2), "M", (4, 0, 0)), True)):
            with self.subTest(case=label):
                said = built([box, a, b]).nesting_refusals()
                self.assertEqual(bool(said), meet, (label, said))


class TheInterfaceDistanceUsesTheCutVolume(unittest.TestCase):
    """The cut's review 1, D2: two readers of a body's slab thickness agree."""

    def test_a_mother_with_a_child_has_the_cut_thickness_at_its_interface(self):
        import g4regions
        mother = vol("M", "box", BOX(10, 10, 10))
        core = vol("C", "box", BOX(8, 8, 8), "M")
        side = vol("S", "box", BOX(2, 10, 10), "World", (12, 0, 0))
        import g4molecule
        spec = built([mother, core, side])
        for region in spec.regions.values():
            region.mixture = g4molecule.material("Carbon steel").mixture()
        found = {tuple(sorted((a, b))): d for a, b, _area, d in spec.interfaces()}
        m_thick = (g4regions.shape_volume(mother) - g4regions.shape_volume(core)) / g4regions.outer_area(mother)
        s_thick = g4regions.shape_volume(side) / g4regions.outer_area(side)
        self.assertAlmostEqual(found[("M", "S")], 0.5 * (m_thick + s_thick), delta=1e-12)

    def test_study_10s_creep_does_not_move_by_it(self):
        import g4studytypes
        study = g4study.Study.load(os.path.join(ROOT, "studies", "10_gas_turbine.json"))
        result = g4compile.compile_study(study, study.spec()).run()
        creep = [g for g in study.goals if g.quantity == "creep_life_fraction"][0]
        # 0.8966980469661315 until M0b's re-make put Inconel 718's measured
        # values in the file; 0.881 is the table's "measured, cut" row.
        self.assertAlmostEqual(g4studytypes.goal_value(result, creep), 0.881183099858115, delta=1e-9)


class AnOldFileSaysWhatItRunsOn(unittest.TestCase):
    """(b): a file written before stage 7b keeps no material's name, so a
    region built from a recipe reopens on mixing-rule estimates. Its numbers
    do not move; the run's account says, per region, which measured value it
    is not using."""

    def test_the_msr_vessel_says_inconel_718_and_its_measured_values(self):
        notes = old_plan_of("01_msr.json").notes
        said = [n for n in notes if n.startswith("Vessel has Inconel 718's")]
        self.assertEqual(len(said), 1, notes)
        for words in ("conductivity", "11.4", "estimated", "yield_strength", "1.03e+09"):
            self.assertIn(words, said[0])

    def test_two_numbers_said_to_differ_are_printed_differently(self):
        # review 2 (M0a r1), C3: "0.026 where 0.026 was measured" read as no gap
        import re
        for name in ("20_ev_crash.json", "18_hypersonic.json"):
            for note in old_plan_of(name).notes:
                for a, b in re.findall(r" ([-0-9.e+]+) [^;]*? where ([-0-9.e+]+) was measured", note):
                    with self.subTest(study=name, pair=(a, b)):
                        self.assertNotEqual(a, b, note)

    def test_a_region_whose_density_differs_from_the_recipes_is_not_that_recipe(self):
        # the fuel of study 28 has UO2's composition at 10.4 g/cm3, not 10.97
        notes = plan_of("28_coupled_pin.json").notes
        self.assertEqual([n for n in notes if n.startswith("Fuel has ")], [])

    def test_a_region_that_reads_the_same_either_way_is_not_said(self):
        # UO2 enriched keeps its measured values whatever the file holds
        notes = old_plan_of("05_dry_cask.json").notes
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

    def test_the_density_refusal_reads_once(self):
        # stage 7b review 2 (M0a r1), C2: "is not" said once
        import g4molecule
        note = g4molecule.Mixture.from_dict(self.stored(density=8.0)).load_notes[0]
        self.assertEqual(note.count(" not "), 2, note)      # "not Inconel 718's", "not on"
        self.assertNotIn("is not Inconel 718's density", note.replace("its density", ""))
        self.assertIn("density 8 g/cm3", note)
        self.assertIn("8.19", note)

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

    def test_the_hypersonic_structure_is_judged_against_aluminiums_own_melting_point(self):
        # M0b, on the project owner's word: the limit follows the body's material.
        said = [n for n in plan_of("18_hypersonic.json").notes if "written for structural steel" in n]
        self.assertEqual(len(said), 1, plan_of("18_hypersonic.json").notes)
        for words in ("Structure", "judged against Aluminium 6061's melting point", "925 K",
                      "(measured)", "in place of 1700 K"):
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
