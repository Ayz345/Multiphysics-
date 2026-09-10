"""What a review of stages 1 to 6 found still open, each pinned so it stays shut.

Stage 6 built three couplings and a local chemistry, and every one of them had
a place where the answer looked finished and was not. The shape repeats: a
quantity computed twice inside one participant and called an agreement, a
default that could not tell absence from zero, a closed-form solution applied
outside the geometry it was derived for, magnitudes added where signs were
needed, and a diagnostic clamped to the side of one it was expected to be on.

  a wetted area nobody owned    the stream exchanged over its own area and the
                               wall over its face; the residual reconstructed
                               both sides from the stream and reported zero
                               while 6257 W left one and 3575 W reached the
                               other
  a stopped pump kept cooling   a supplied zero read as "nothing supplied", so
                               the stated fallback carried on
  a lumped body was cooled on   the film reported 7563 W carried away and the
  paper only                    body's derivative was exactly zero
  a tube treated as a rod       the solid-cylinder integral leaves a traction
                               on the bore that refinement converges *to*
                               rather than away from - 55 MPa at 2000 cells
  loads added as magnitudes     +100 MPa and -100 MPa gave the same answer,
                               and the field disagreed with the scalar
  profiles that would not say   every profile was labelled "depth", so a
  which way they ran            pellet's radial temperature could not be given
                               to a consumer that correctly required `r`
  a ratio clamped at one        `A exp(-Ea/RT)` is convex only below Ea/2R, so
                               a spread can slow a reaction down - and every
                               such case was reported as exactly 1.0

Three of these were fixed by generalising rather than by restricting: the
hollow-body stress solutions, the signed load combination, and the real
physical axis. Two were fixed by refusing something that cannot be
represented - a wetted area the boundary cannot exchange over, and reverse
flow.
"""

import math
import unittest

import g4blocks           # noqa: F401  (registers the block types)
import g4catalog
import g4compile
import g4domain
import g4gen
import g4mech
import g4molecule
import g4native
import g4physics
import g4regions
import g4study
import g4system

from test_thermomechanics import pellet_study, use, wall_study
from test_local_chemistry import vessel_study


GAS_CONSTANT = 8.314462618


def film_of(plan):
    model = plan.model.blocks["model"]
    film = next(d for d in model.domains
                if getattr(d, "ID", "") == "convection.wall_film")
    region = next(r for r in model.regions if r.name == "Wall")
    return model, film, region


def hot_state(model, temperature=600.0):
    """The wall's state vector with every cell at one temperature."""
    y = list(model.initial_state())
    owner = model._owner[("temperature", "Wall")]
    entry = getattr(owner, "_blocks", {}).get("Wall")
    if entry is None:
        y[model.find("temperature", "Wall")] = temperature
        return y
    _block, base, width = entry
    for index in range(width):
        y[base + index] = temperature
    return y


# ---------------------------------------------------------------------------
# 1. One interface owns one area
# ---------------------------------------------------------------------------

class AnInterfaceHasOneWettedArea(unittest.TestCase):
    """The stream and the wall have to be exchanging over the same surface.

    Only a coefficient and a fluid temperature cross between them, so an area
    stated on the stream never reached the wall's boundary term - the stream
    gained one power and the wall lost another, and the residual, built twice
    over from the stream's own numbers, reported zero either way.
    """

    def test_an_area_the_boundary_cannot_represent_is_refused(self):
        plan = wall_study(nodes=6, stress=False)
        for entry in plan.study.domains:
            if entry.capability == "convection":
                entry.params["area"] = 0.005
        again = g4compile.compile_study(plan.study, plan.spec)
        with self.assertRaises(g4system.SystemError) as caught:
            again.run()
        message = str(caught.exception)
        self.assertIn("wets", message)
        self.assertIn("Partial wetting is not modelled", message)

    def test_the_face_area_is_used_when_none_is_stated(self):
        plan = wall_study(nodes=6, stress=False)
        for entry in plan.study.domains:
            if entry.capability == "convection":
                entry.params.pop("area", None)
        again = g4compile.compile_study(plan.study, plan.spec)
        result = again.run()
        self.assertLess(abs(result.final("model.interface_balance@Wall")),
                        1e-12)

    def test_a_matching_area_is_accepted(self):
        result = wall_study(nodes=6, stress=False).run()
        self.assertLess(abs(result.final("model.interface_balance@Wall")),
                        1e-12)

    def test_the_residual_is_measured_on_the_wall_not_reconstructed(self):
        """Force the mismatch past the check and the residual must show it.

        This is the property that matters: the diagnostic has to be capable of
        being nonzero. Reconstructing the wall side from the stream's own
        resistance made it zero by construction, which is what let the area
        mismatch through in the first place.
        """
        plan = wall_study(nodes=6, stress=False)
        model, film, region = film_of(plan)
        model.configure()
        film.params["area"] = 0.005          # after the check, on purpose
        y = hot_state(model)
        out = {}
        film.publish(model, 0.0, y, {}, out)
        self.assertGreater(abs(out["interface_balance@Wall"]), 0.1)


# ---------------------------------------------------------------------------
# 2. A supplied zero is a zero
# ---------------------------------------------------------------------------

class ASuppliedZeroIsNotAMissingValue(unittest.TestCase):

    def with_flow(self, flow):
        plan = wall_study(nodes=6, stress=False)
        use(plan.study, "flow_schedule", "profile", ["Wall"],
            shape="constant", value=flow, baseline=flow)
        again = g4compile.compile_study(plan.study, plan.spec)
        if not again.wired():
            raise AssertionError("; ".join(again.problems + again.unavailable))
        return again.run()

    def test_a_stopped_pump_stops_the_cooling(self):
        self.assertEqual(
            self.with_flow(0.0).final("model.interface_power@Wall"), 0.0)

    def test_a_running_one_does_not(self):
        self.assertGreater(
            self.with_flow(0.02).final("model.interface_power@Wall"), 0.0)

    def test_the_stated_value_is_still_used_when_nothing_supplies_one(self):
        result = wall_study(nodes=6, stress=False).run()
        self.assertGreater(result.final("model.interface_power@Wall"), 0.0)

    def test_reverse_flow_is_refused_rather_than_turned_around(self):
        plan = wall_study(nodes=6, stress=False)
        model, film, region = film_of(plan)
        model.configure()
        model.connected_inputs = frozenset({"mass_flow@Wall"})
        with self.assertRaises(g4system.SystemError) as caught:
            film._state(model, 0.0, hot_state(model), {"mass_flow@Wall": -0.02},
                        region)
        self.assertIn("Reverse flow", str(caught.exception))

    def test_the_model_can_tell_supplied_from_absent(self):
        plan = wall_study(nodes=6, stress=False)
        model, _film, _region = film_of(plan)
        model.configure()
        self.assertFalse(model.supplies("mass_flow", "Wall"))
        model.connected_inputs = frozenset({"mass_flow@Wall"})
        self.assertTrue(model.supplies("mass_flow", "Wall"))


# ---------------------------------------------------------------------------
# 3. A lumped body loses what the stream gains
# ---------------------------------------------------------------------------

class ALumpedBodyReallyLosesTheHeat(unittest.TestCase):

    def plan(self):
        config = g4gen.default_config()
        config["volumes"] = [
            {"name": "Wall", "shape": "box", "mother": "World", "unit": "cm",
             "params": {"half_x": 5, "half_y": 5, "half_z": 1},
             "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
             "material": "G4_STAINLESS-STEEL", "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(config)
        spec.regions["Wall"].mixture = g4molecule.Mixture(
            [(g4molecule.lookup("Iron"), 1)], density=7.9)
        spec.regions["Wall"].temperature = 300.0
        study = g4study.Study("a lumped cooled wall")
        study.goals = [g4study.Goal(quantity="temperature", where=["Wall"])]
        use(study, "heat", "lumped", ["Wall"])
        use(study, "convection", "wall_film", ["Wall"], T_in=300.0,
            mass_flow=0.02, cp=4182.0, h=3000.0, area=0.01)
        study.schedule.update(t_end=200, dt=10)
        plan = g4compile.compile_study(study, spec)
        if not plan.wired():
            raise AssertionError("; ".join(plan.problems + plan.unavailable))
        return plan

    def test_the_body_cools_rather_than_sitting_still(self):
        plan = self.plan()
        model, film, region = film_of(plan)
        model.configure()
        y = hot_state(model)
        slot = model.find("temperature", "Wall")
        found = film._state(model, 0.0, y, {}, region)
        rates = model.derivatives(0.0, y, {})
        self.assertGreater(found["power"], 0.0)
        self.assertLess(rates[slot], 0.0)

    def test_what_it_loses_is_what_the_stream_gains(self):
        plan = self.plan()
        model, film, region = film_of(plan)
        model.configure()
        y = hot_state(model)
        slot = model.find("temperature", "Wall")
        found = film._state(model, 0.0, y, {}, region)
        rates = model.derivatives(0.0, y, {})
        capacity = region.heat_capacity(y[slot])
        self.assertAlmostEqual(-rates[slot] * capacity / found["power"], 1.0,
                               places=6)

    def test_and_it_actually_comes_down_over_a_run(self):
        result = self.plan().run()
        self.assertLess(result.final("model.temperature@Wall"), 300.5)


# ---------------------------------------------------------------------------
# 4. A tube is not a rod
# ---------------------------------------------------------------------------

class AHollowBodyHasTwoFreeSurfaces(unittest.TestCase):
    """The solid integral leaves a traction on the bore that refining keeps."""

    C = 1.0e6
    A, B = 0.01, 0.02

    def setUp(self):
        self.domain = g4mech.ThermalStressGradient()

    def build(self, count, shape="cylindrical", bore=None):
        bore = self.A if bore is None else bore
        faces = [bore + (self.B - bore) * i / count for i in range(count + 1)]
        centres = [(a + b) / 2 for a, b in zip(faces, faces[1:])]
        if shape == "cylindrical":
            volumes = [math.pi * (b * b - a * a)
                       for a, b in zip(faces, faces[1:])]
        else:
            volumes = [(4.0 / 3.0) * math.pi * (b ** 3 - a ** 3)
                       for a, b in zip(faces, faces[1:])]
        span = self.B - bore
        temperatures = [600.0 - 200.0 * (r - bore) / span for r in centres]
        return ({"shape": shape, "faces": faces, "centres": centres,
                 "volumes": volumes}, temperatures)

    def bore_traction(self, count, shape):
        geometry, temperatures = self.build(count, shape)
        cells = self.domain._stress_cells(geometry, temperatures, self.C)
        return abs(cells[0][0])

    def test_the_bore_is_released_as_the_mesh_refines(self):
        for shape in ("cylindrical", "spherical"):
            values = [self.bore_traction(n, shape)
                      for n in (20, 200, 2000)]
            for coarse, fine in zip(values, values[1:]):
                self.assertGreater(coarse / fine, 5.0, shape)
            self.assertLess(values[-1], 1e5, shape)

    def test_the_rim_is_released_too(self):
        for shape in ("cylindrical", "spherical"):
            geometry, temperatures = self.build(2000, shape)
            cells = self.domain._stress_cells(geometry, temperatures, self.C)
            self.assertLess(abs(cells[-1][0]), 1e5, shape)

    def test_a_uniform_hollow_body_is_unstressed(self):
        for shape in ("cylindrical", "spherical"):
            geometry, _ = self.build(200, shape)
            cells = self.domain._stress_cells(geometry, [500.0] * 200, self.C)
            worst = max(max(abs(v) for v in cell) for cell in cells)
            self.assertLess(worst, 1e-6, shape)

    def test_the_solid_forms_are_what_a_zero_bore_gives(self):
        """The bore terms have to vanish, not merely become small."""
        for shape in ("cylindrical", "spherical"):
            geometry, temperatures = self.build(50, shape, bore=0.0)
            cells = self.domain._stress_cells(geometry, temperatures, self.C)
            # Radial and hoop equal at the centre is the solid-body signature.
            self.assertAlmostEqual(cells[0][0] / self.C, cells[0][1] / self.C,
                                   places=3, msg=shape)

    def test_a_free_ended_tube_carries_no_net_axial_force(self):
        geometry, temperatures = self.build(2000, "cylindrical")
        cells = self.domain._stress_cells(geometry, temperatures, self.C)
        net = math.fsum(c[2] * v for c, v in zip(cells, geometry["volumes"]))
        scale = math.fsum(abs(c[2]) * v
                          for c, v in zip(cells, geometry["volumes"]))
        self.assertLess(abs(net), 1e-9 * scale)


# ---------------------------------------------------------------------------
# 5. Loads are combined with their signs
# ---------------------------------------------------------------------------

class ALoadIsAddedWithItsSign(unittest.TestCase):

    def loaded(self, applied, direction="axial"):
        plan = wall_study(nodes=6)
        for entry in plan.study.domains:
            if entry.capability == "thermal_stress":
                entry.params["applied_direction"] = direction
        plan.study.loads.append(g4study.Applied(
            load="applied_stress", value=applied, where=["Wall"]))
        again = g4compile.compile_study(plan.study, plan.spec)
        result = again.run()
        field = result.field_at("model.stress_vm@Wall", result.t[-1])
        return result.final("model.stress_vm@Wall"), max(field.values)

    def test_the_scalar_and_the_field_are_the_same_number(self):
        for applied in (0.0, 100e6, -100e6):
            scalar, peak = self.loaded(applied)
            self.assertAlmostEqual(scalar / peak, 1.0, places=9, msg=applied)

    def test_a_tension_and_a_compression_do_different_things(self):
        _s, tension = self.loaded(+100e6)
        _s, compression = self.loaded(-100e6)
        self.assertNotAlmostEqual(tension / compression, 1.0, places=3)

    def test_a_hydrostatic_load_changes_no_von_mises(self):
        """Which is what von Mises means, and a magnitude sum cannot show."""
        _s, none = self.loaded(0.0, "all")
        _s, pushed = self.loaded(100e6, "all")
        _s, pulled = self.loaded(-100e6, "all")
        self.assertAlmostEqual(pushed / none, 1.0, places=9)
        self.assertAlmostEqual(pulled / none, 1.0, places=9)

    def test_biaxial_carries_more_than_uniaxial(self):
        _s, uniaxial = self.loaded(100e6, "axial")
        _s, biaxial = self.loaded(100e6, "biaxial")
        self.assertGreater(biaxial, uniaxial)

    def test_the_load_reaches_the_component_it_was_aimed_at(self):
        plan = wall_study(nodes=6)
        for entry in plan.study.domains:
            if entry.capability == "thermal_stress":
                entry.params["applied_direction"] = "axial"
        plan.study.loads.append(g4study.Applied(
            load="applied_stress", value=100e6, where=["Wall"]))
        result = g4compile.compile_study(plan.study, plan.spec).run()
        axial = result.field_at("model.stress_axial@Wall", result.t[-1])
        radial = result.field_at("model.stress_radial@Wall", result.t[-1])
        # A slab carries nothing through its thickness, load or no load.
        self.assertEqual(max(abs(v) for v in radial.values), 0.0)
        self.assertGreater(max(axial.values), 100e6)

    def test_an_unknown_direction_says_what_the_choices_are(self):
        plan = wall_study(nodes=6)
        for entry in plan.study.domains:
            if entry.capability == "thermal_stress":
                entry.params["applied_direction"] = "sideways"
        again = g4compile.compile_study(plan.study, plan.spec)
        with self.assertRaises(g4system.SystemError) as caught:
            again.run()
        self.assertIn("applied_direction must be one of",
                      str(caught.exception))


# ---------------------------------------------------------------------------
# 6. A profile says which way it runs
# ---------------------------------------------------------------------------

class AProfileCarriesItsPhysicalDirection(unittest.TestCase):

    def axis_of(self, plan, body):
        result = plan.run()
        return result.field_at(f"model.temperature@{body}", result.t[-1])

    def test_a_curved_body_publishes_its_radius(self):
        for plan, body in ((pellet_study(power=200.0), "Fuel"),
                           (vessel_study(power=600.0), "Vessel")):
            self.assertEqual(self.axis_of(plan, body).axis, "r")

    def test_a_slab_says_depth_until_it_is_told_otherwise(self):
        self.assertEqual(self.axis_of(wall_study(nodes=6, stress=False),
                                      "Wall").axis, "depth")

    def test_and_takes_an_orientation_when_one_is_stated(self):
        plan = wall_study(nodes=6, stress=False)
        for entry in plan.study.domains:
            if entry.capability == "heat":
                entry.params["orientation"] = "z"
        again = g4compile.compile_study(plan.study, plan.spec)
        self.assertEqual(self.axis_of(again, "Wall").axis, "z")

    def test_a_radial_profile_reaches_a_radial_consumer(self):
        field = self.axis_of(pellet_study(power=200.0), "Fuel")
        request = {"fields": {"temperature": {"Fuel": field.to_dict()}}}
        got = g4native.incoming_field(request, "temperature", "Fuel", axis="r")
        self.assertEqual(got.axis, "r")

    def test_and_is_still_refused_by_an_axial_one(self):
        field = self.axis_of(pellet_study(power=200.0), "Fuel")
        request = {"fields": {"temperature": {"Fuel": field.to_dict()}}}
        with self.assertRaises(ValueError) as caught:
            g4native.incoming_field(request, "temperature", "Fuel", axis="z")
        self.assertIn("'r'", str(caught.exception))

    def test_the_stack_still_refuses_a_heating_shape_from_another_direction(self):
        made = g4system.make_block("thermal_bar", "P", {
            "n_nodes": 2, "length": 0.01, "geometry": "cylindrical",
            "r_inner": 0.0, "area": 1e-4})
        made.configure()
        self.assertEqual(made.axis(), "r")
        import g4engine
        sideways = g4engine.Field.uniform([3.0, 7.0], "total", axis="z")
        made.field_in = lambda port: sideways if port == "q_in" else None
        with self.assertRaises(g4system.SystemError) as caught:
            made.heating({"q_in": 10.0})
        self.assertIn("different directions", str(caught.exception))


# ---------------------------------------------------------------------------
# 7. A ratio that is allowed to be below one
# ---------------------------------------------------------------------------

class TheRateRatioIsNotClamped(unittest.TestCase):
    """`A exp(-Ea/RT)` is convex only below `T = Ea/2R`.

    `k'' = k*a*(a - 2T)/T^4` with `a = Ea/R`, so the curvature changes sign at
    `T = a/2`. Above it a temperature spread makes a body react *slower* than
    its mean says, and taking a maximum against 1.0 reported every such case
    as exactly one.
    """

    def ratio(self, reaction, temperatures, volumes):
        total = math.fsum(volumes)
        shares = [v / total for v in volumes]
        mean = math.fsum(t * s for t, s in zip(temperatures, shares))
        spread = math.fsum(reaction.rate_constant(t) * s
                           for t, s in zip(temperatures, shares))
        return spread / reaction.rate_constant(mean)

    def two_cells(self):
        faces = [0.01, 0.01 * 2 ** 0.5, 0.02]
        return [math.pi * (b * b - a * a) for a, b in zip(faces, faces[1:])]

    def test_a_gentle_activation_energy_gives_a_ratio_below_one(self):
        reaction = g4physics.parse_reactions("X -> Y ; A=1e6 Ea=1")[0]
        found = self.ratio(reaction, [400.0, 800.0], self.two_cells())
        self.assertLess(found, 1.0)
        self.assertGreater(found, 0.9)

    def test_the_boundary_is_where_the_algebra_says(self):
        for ea, temperature, convex in ((1.0, 400.0, False),
                                        (150.0, 400.0, True),
                                        (150.0, 12000.0, False)):
            self.assertEqual(temperature < ea * 1000 / (2 * GAS_CONSTANT),
                             convex, (ea, temperature))

    def test_the_domain_reports_it_rather_than_clamping(self):
        plan = vessel_study(power=600.0)
        plan.run()
        model = plan.model.blocks["model"]
        domain = next(d for d in model.domains
                      if getattr(d, "ID", "") == "chemistry.local_kinetics")
        region = next(r for r in model.regions if r.name == "Vessel")
        # Swap in a gentle step so the ratio is genuinely below one, and
        # check the domain hands that back instead of 1.0.
        model.reactions = g4physics.parse_reactions("Ethanol -> P ; A=1e6 Ea=1")
        if hasattr(model, "_stoich"):
            del model._stoich
        found = domain._work(model, model.last_state, region)
        self.assertLess(found["ratio"], 1.0)

    def test_and_still_reports_a_large_one_the_other_way(self):
        result = vessel_study(power=1200.0).run()
        self.assertGreater(result.final("model.rate_ratio@Vessel"), 10.0)

    def test_a_flat_body_is_exactly_one(self):
        result = vessel_study(power=0.0).run()
        self.assertAlmostEqual(result.final("model.rate_ratio@Vessel"), 1.0,
                               places=9)

    def test_it_does_not_claim_to_assess_the_mixing_assumption(self):
        """Multiplying A leaves it untouched, which is the point of the note.

        A million times faster reaction is a million times more likely to be
        transport-limited, and this number cannot see that at all.
        """
        slow = g4physics.parse_reactions("X -> Y ; A=1e6 Ea=150")[0]
        fast = g4physics.parse_reactions("X -> Y ; A=1e12 Ea=150")[0]
        volumes = self.two_cells()
        self.assertAlmostEqual(self.ratio(slow, [500.0, 900.0], volumes),
                               self.ratio(fast, [500.0, 900.0], volumes),
                               places=9)
        self.assertIn("not a test of whether",
                      g4catalog.quantity("rate_ratio").help)


# ---------------------------------------------------------------------------
# 8-11. The boundaries, said where the answer is read
# ---------------------------------------------------------------------------

class WhatIsAssumedIsSaidOutLoud(unittest.TestCase):
    """A limit in a docstring is read by whoever edits the code.

    These decide whether an answer means anything, so they are collected onto
    the study and shown with it. Asked of each domain rather than listed once,
    so a caveat appears when the study leans on it and not otherwise - a wall
    of every possible warning is how a real one gets missed.
    """

    def test_local_chemistry_names_its_mixing_assumption(self):
        notes = " ".join(vessel_study(power=600.0).notes)
        self.assertIn("well-mixed approximation", notes)
        self.assertIn("rate_ratio measures the temperature spread only", notes)

    def test_and_the_lumped_method_does_not(self):
        """It assumes one temperature, which is a different claim entirely."""
        plan = vessel_study(power=600.0, local=False)
        self.assertNotIn("well-mixed approximation", " ".join(plan.notes))

    def test_a_modelled_gap_says_a_floor_is_not_contact(self):
        notes = " ".join(pellet_study(power=300.0).notes)
        self.assertIn("it is not contact", notes)
        self.assertIn("no contact pressure", notes)

    def test_a_fixed_conductance_says_nothing_about_contact(self):
        plan = pellet_study(power=300.0, gap_width=None,
                            gap_conductance=1875.0)
        self.assertNotIn("it is not contact", " ".join(plan.notes))


class AClosedGapSaysSo(unittest.TestCase):

    def test_it_reads_zero_while_the_gap_is_open(self):
        result = pellet_study(power=100.0).run()
        self.assertEqual(result.final("model.gap_closed@Fuel"), 0.0)
        self.assertGreater(result.final("model.gap_width@Fuel"), 2e-6)

    def test_and_one_once_the_surfaces_have_met(self):
        result = pellet_study(power=3000.0).run()
        self.assertEqual(result.final("model.gap_closed@Fuel"), 1.0)
        self.assertAlmostEqual(result.final("model.gap_width@Fuel"), 2e-6,
                               places=9)

    def test_the_port_exists_only_where_a_gap_is_modelled(self):
        without = pellet_study(power=300.0, gap_width=None,
                               gap_conductance=1875.0).run()
        self.assertNotIn("model.gap_closed@Fuel", without.data)


class OneBodyGrowsByOneAmount(unittest.TestCase):
    """The gap and the mechanics share `face_movement` and are still two
    callers, each with its own coefficient and reference."""

    def split(self, **overrides):
        plan = pellet_study(power=300.0)
        for entry in plan.study.domains:
            if entry.capability == "thermal_stress":
                entry.params.update(overrides)
        return g4compile.compile_study(plan.study, plan.spec)

    def test_a_different_expansion_on_each_side_is_refused(self):
        with self.assertRaises(g4system.SystemError) as caught:
            self.split(expansion=2.0e-5).run()
        message = str(caught.exception)
        self.assertIn("same metal growing", message)
        self.assertIn("expansion", message)

    def test_a_different_reference_temperature_is_too(self):
        with self.assertRaises(g4system.SystemError) as caught:
            self.split(stress_free_temperature=300.0).run()
        self.assertIn("reference temperature", str(caught.exception))

    def test_matching_values_are_fine(self):
        self.split().run()               # the helper already sets both to match

    def test_and_leaving_one_unset_is_fine(self):
        plan = pellet_study(power=300.0)
        for entry in plan.study.domains:
            if entry.capability == "thermal_stress":
                entry.params.pop("expansion", None)
        g4compile.compile_study(plan.study, plan.spec).run()


if __name__ == "__main__":
    unittest.main(verbosity=2)
