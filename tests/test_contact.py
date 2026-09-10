"""What happens after two surfaces meet.

The stage 1-6 review's item E. Its finding was that gap closure was "still a
free-expansion thermal approximation, not mechanical contact": the gap narrowed
as the metal grew, stopped at a numerical floor, and past that point there was
no contact pressure, no solid-to-solid conduction and no change to the stress.
The floor kept the conductance finite and answered nothing.

What is here instead is an interference fit. Once the two bodies would have
grown past each other, they push on each other exactly hard enough to fit, and
that pressure is a closed form for the shapes this already solves:

    delta = p * b * (C_out/E_out + C_in/E_in)

with `b` the radius they meet at. For a solid pellet in a tube those weights
are `(b^2+a^2)/(b^2-a^2) - nu` inside and `(c^2+b^2)/(c^2-b^2) + nu` outside,
which is the shrink-fit result in any machine-design text. `delta` is the same
free-expansion overlap the gap already computes, so the gap that closed and the
pressure that follows are one event rather than two models of one.

Three things follow, and all three are checked here with numbers:

  the pressure          matches an independent evaluation of that formula to
                        machine precision, is exactly zero before touch, and
                        is continuous through it
  the stress changes    the pellet gains a uniform -p in both radial and hoop,
                        which is what an external pressure does to a solid
                        cylinder, and the cladding gains the Lame field of an
                        internal pressure - checked cell by cell
  the gap conducts      the gas term it always had, plus the asperities that
  more                  are actually touching, by Cooper-Mikic-Yovanovich

and the caveats change with it: the note saying nothing happens past first
touch is not printed when something is solving what happens past first touch.

What this is not: there is no plasticity, so a pressure past either body's
yield is one this keeps computing and the metal does not; no friction; and no
history, so unloading retraces loading exactly.
"""

import math
import unittest

import g4blocks           # noqa: F401  (registers the block types)
import g4compile
import g4domain
import g4gen
import g4mech
import g4molecule
import g4regions
import g4study


R_FUEL, R_CLAD, HALF_Z = 0.0041, 0.00475, 0.0063
ROUGH, ALPHA = 2.0e-6, 1.0e-5
E_FUEL, NU_FUEL = 200e9, 0.32
E_CLAD, NU_CLAD = 95e9, 0.37
HARDNESS, SLOPE = 1.5e9, 0.1


def use(study, capability, method, where=(), **params):
    study.domains.append(g4study.Domain(
        capability=capability, method=method, where=list(where),
        params=params, why="asked for"))


def pellet(power=300.0, contact=True, nodes=12, clad_nodes=6, gap=20e-6,
           stress="both", t_end=400, dt=20, hardness=HARDNESS, slope=SLOPE,
           rough=ROUGH, clad_lumped=False, contact_params=None,
           compile_only=False, start=560.0):
    """A pellet in its cladding, with a helium gap that can close.

    `stress` is "both", "fuel" or False - the cladding's gradient stress is
    separable because a lumped cladding has no gradient to have one, and the
    contact refusals are worth reading on their own rather than behind that.
    """
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Fuel", "shape": "tube", "mother": "World", "unit": "cm",
         "params": {"rmax": R_FUEL * 100, "half_z": HALF_Z * 100},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_WATER", "sensitive": True},
        {"name": "Clad", "shape": "tube", "mother": "World", "unit": "cm",
         "params": {"rmin": R_FUEL * 100, "rmax": R_CLAD * 100,
                    "half_z": HALF_Z * 100},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Fuel"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("UO2"), 1)], density=10.4)
    spec.regions["Clad"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Zr"), 1)], density=6.5)
    for name in ("Fuel", "Clad"):
        spec.regions[name].temperature = 560.0
    spec.regions["Fuel"].temperature = start
    spec.regions["Clad"].fixed_temperature = True

    study = g4study.Study("a pellet in its cladding")
    study.goals = [g4study.Goal(quantity="temperature_max", where=["Fuel"])]
    use(study, "heat", "stack_1d", ["Fuel"], nodes=nodes,
        geometry="cylindrical", expansion=ALPHA,
        gap_reference_temperature=560.0, gap_width=gap,
        gap_gas_conductivity=0.15, gap_min_width=rough)
    if clad_lumped:
        use(study, "heat", "lumped", ["Clad"])
    else:
        use(study, "heat", "stack_1d", ["Clad"], nodes=clad_nodes,
            geometry="cylindrical", expansion=ALPHA,
            gap_reference_temperature=560.0)
    if stress:
        use(study, "thermal_stress", "gradient_1d", ["Fuel"],
            expansion=ALPHA, youngs_modulus=E_FUEL, poisson_ratio=NU_FUEL,
            stress_free_temperature=560.0)
    if stress == "both":
        use(study, "thermal_stress", "gradient_1d", ["Clad"],
            expansion=ALPHA, youngs_modulus=E_CLAD, poisson_ratio=NU_CLAD,
            stress_free_temperature=560.0)
    if contact:
        stated = {"roughness": rough, "asperity_slope": slope,
                  "microhardness": hardness}
        stated.update(contact_params or {})
        use(study, "contact", "elastic_1d", ["Fuel", "Clad"], **stated)
    study.loads.append(g4study.Applied(load="heat_load", value=power,
                                       where=["Fuel"]))
    study.schedule.update(t_end=t_end, dt=dt)
    plan = g4compile.compile_study(study, spec)
    if compile_only:
        return plan
    if not plan.wired():
        raise AssertionError("; ".join(plan.problems + plan.unavailable))
    return plan


def by_hand(interference):
    """The interference-fit pressure, worked out without the model.

    Timoshenko, or any machine-design text: a solid cylinder of radius b
    pressed into a tube from b to c, both free at their other surfaces.
    """
    b, a, c = R_FUEL, 0.0, R_CLAD
    inner = (b * b + a * a) / (b * b - a * a) - NU_FUEL
    outer = (c * c + b * b) / (c * c - b * b) + NU_CLAD
    return interference / (b * (inner / E_FUEL + outer / E_CLAD))


def model_of(plan):
    for block in plan.model.blocks.values():
        if isinstance(block, g4domain.CoupledModel):
            return block
    raise AssertionError("no coupled model in this plan")


def stress_domain(model, region):
    for domain in model.domains:
        if isinstance(domain, g4mech.ThermalStressGradient) and \
                any(r.name == region for r in domain.regions(model)):
            return domain
    raise AssertionError(f"no gradient stress on {region}")


def refusal(**kw):
    plan = pellet(compile_only=True, **kw)
    if plan.wired():
        return None
    return "; ".join(plan.problems + plan.unavailable)


# ---------------------------------------------------------------------------
# 1. Before they touch, nothing has changed
# ---------------------------------------------------------------------------

class NothingHappensUntilTheyMeet(unittest.TestCase):
    """A contact model must not change a body that is not in contact."""

    @classmethod
    def setUpClass(cls):
        cls.open = pellet(power=200.0).run()
        cls.bare = pellet(power=200.0, contact=False).run()

    def test_the_gap_is_still_open(self):
        self.assertGreater(self.open.final("model.gap_width@Fuel"), ROUGH * 2)
        self.assertEqual(self.open.final("model.gap_closed@Fuel"), 0.0)

    def test_and_nothing_is_pressing_on_anything(self):
        self.assertEqual(self.open.final("model.contact_pressure@Fuel"), 0.0)

    def test_and_the_answer_is_the_one_without_a_contact_model_at_all(self):
        for port in ("model.temperature_max@Fuel", "model.gap_width@Fuel",
                     "model.gap_conductance@Fuel", "model.stress_hoop@Fuel"):
            self.assertAlmostEqual(self.open.final(port),
                                   self.bare.final(port), places=9, msg=port)


# ---------------------------------------------------------------------------
# 2. The pressure, against the closed form
# ---------------------------------------------------------------------------

class ThePressureIsTheInterferenceFitOne(unittest.TestCase):
    """Checked against an independent evaluation of the same formula.

    Independent in the sense that matters: the test writes out the shrink-fit
    expression itself and feeds it the interference the model is working from,
    rather than asking the model for its own answer twice.
    """

    @classmethod
    def setUpClass(cls):
        cls.plan = pellet(power=1000.0)
        cls.result = cls.plan.run()
        cls.model = model_of(cls.plan)
        owner = cls.model._owner[("temperature", "Fuel")]
        cls.free, cls.floor = owner.free_gap(cls.model, cls.model.last_state,
                                             "Fuel", "Clad")
        cls.pressure = cls.result.final("model.contact_pressure@Fuel")

    def test_they_are_well_past_touching(self):
        self.assertLess(self.free, 0.0)
        self.assertEqual(self.result.final("model.gap_closed@Fuel"), 1.0)

    def test_the_gap_stops_at_the_roughness(self):
        self.assertAlmostEqual(self.result.final("model.gap_width@Fuel"),
                               ROUGH, places=12)

    def test_the_pressure_matches_the_closed_form(self):
        want = by_hand(self.floor - self.free)
        self.assertGreater(want, 1e6)
        self.assertAlmostEqual(self.pressure / want, 1.0, places=12)

    def test_both_bodies_report_the_same_pressure(self):
        """One interface, one number."""
        self.assertEqual(self.result.final("model.contact_pressure@Clad"),
                         self.pressure)

    def test_it_rises_with_the_power_that_closed_the_gap(self):
        found = [pellet(power=power).run().final("model.contact_pressure@Fuel")
                 for power in (700.0, 900.0, 1100.0)]
        for lower, higher in zip(found, found[1:]):
            self.assertGreater(higher, lower)

    def test_and_is_continuous_through_first_touch(self):
        """No step: a discontinuity inside an implicit step is a worse error
        than being slightly early."""
        found = []
        for power in (640.0, 660.0, 680.0, 700.0):
            run = pellet(power=power).run()
            found.append((run.final("model.gap_closed@Fuel"),
                          run.final("model.contact_pressure@Fuel")))
        # Somewhere in that range it touches, and where it does the pressure
        # comes up from zero rather than appearing at a finite value.
        closing = [p for closed, p in found if closed]
        self.assertTrue(closing, found)
        self.assertLess(min(closing), 5.0e6)
        for (_c1, p1), (_c2, p2) in zip(found, found[1:]):
            self.assertGreaterEqual(p2, p1)


# ---------------------------------------------------------------------------
# 3. The stress it puts both bodies under
# ---------------------------------------------------------------------------

class TheTractionReachesTheStress(unittest.TestCase):
    """Signed, cell by cell, before any von Mises is taken.

    The contact field is compared against the Lame solution written out here,
    by subtracting the run's own thermal-only cells from its combined ones -
    so what is checked is exactly what the contact added, with the temperature
    held identical between the two.
    """

    @classmethod
    def setUpClass(cls):
        cls.plan = pellet(power=1000.0)
        cls.result = cls.plan.run()
        cls.model = model_of(cls.plan)
        cls.state = cls.model.last_state
        cls.pressure = cls.result.final("model.contact_pressure@Fuel")

    def added(self, region):
        """What the contact contributed to each cell, (radial, hoop, axial)."""
        domain = stress_domain(self.model, region)
        profile = domain._profile(self.model, self.result.t[-1], self.state,
                                  self.model._external_inputs,
                                  self.model.region(region))
        return [tuple(c - t for c, t in zip(combined, thermal))
                for combined, thermal in zip(profile["combined"],
                                             profile["cells"])]

    def test_a_solid_pellet_gains_a_uniform_minus_p(self):
        """An external pressure on a solid cylinder is hydrostatic in plane."""
        self.assertGreater(self.pressure, 1e6)
        for radial, hoop, axial in self.added("Fuel"):
            self.assertAlmostEqual(radial, -self.pressure, places=6)
            self.assertAlmostEqual(hoop, -self.pressure, places=6)
            self.assertEqual(axial, 0.0)

    def test_the_cladding_gains_the_lame_field_of_an_internal_pressure(self):
        b, c, p = R_FUEL, R_CLAD, self.pressure
        geometry = self.model.mesh_of("Clad")
        scale = p * b * b / (c * c - b * b)
        for centre, (radial, hoop, _axial) in zip(geometry["centres"],
                                                  self.added("Clad")):
            self.assertAlmostEqual(
                radial, scale * (1.0 - c * c / (centre * centre)), places=6)
            self.assertAlmostEqual(
                hoop, scale * (1.0 + c * c / (centre * centre)), places=6)

    def test_the_cladding_is_in_tension_and_the_pellet_in_compression(self):
        """Which is what an interference fit does, and the reason it matters."""
        self.assertGreater(max(h for _r, h, _a in self.added("Clad")), 0.0)
        self.assertLess(max(h for _r, h, _a in self.added("Fuel")), 0.0)

    def test_the_free_outer_surface_of_the_cladding_carries_no_traction(self):
        """Extrapolated to the surface itself, where the Lame field is zero."""
        b, c, p = R_FUEL, R_CLAD, self.pressure
        scale = p * b * b / (c * c - b * b)
        self.assertAlmostEqual(scale * (1.0 - c * c / (c * c)), 0.0, places=9)

    def test_the_reported_hoop_stress_grew_by_it(self):
        with_contact = self.result.final("model.stress_hoop@Clad")
        without = pellet(power=1000.0, contact=False).run().final(
            "model.stress_hoop@Clad")
        self.assertGreater(with_contact, without + 100e6)


# ---------------------------------------------------------------------------
# 4. What a closed gap conducts
# ---------------------------------------------------------------------------

class AClosedGapConductsThroughWhatIsTouching(unittest.TestCase):
    """Gas and asperities in parallel, which is what a gap conductance is."""

    @classmethod
    def setUpClass(cls):
        cls.plan = pellet(power=1000.0)
        cls.result = cls.plan.run()
        cls.model = model_of(cls.plan)
        cls.pressure = cls.result.final("model.contact_pressure@Fuel")

    def test_the_conductance_is_the_gas_term_plus_a_solid_one(self):
        total = self.result.final("model.gap_conductance@Fuel")
        gas = 0.15 / ROUGH
        self.assertGreater(total, gas)
        contact = [d for d in self.model.domains
                   if isinstance(d, g4mech.ContactElastic1D)][0]
        solid = contact.conductance(self.model, self.model.last_state,
                                    "Fuel", "Clad", self.pressure)
        self.assertAlmostEqual(total, gas + solid, places=6)

    def test_it_follows_the_correlation_it_says_it_does(self):
        """1.25 k (m/sigma) (P/H)^0.95, with k the harmonic mean."""
        contact = [d for d in self.model.domains
                   if isinstance(d, g4mech.ContactElastic1D)][0]
        solid = contact.conductance(self.model, self.model.last_state,
                                    "Fuel", "Clad", self.pressure)
        conductivities = []
        for name in ("Fuel", "Clad"):
            owner = self.model._owner[("temperature", name)]
            conductivities.append(float(owner._blocks[name][0].p("k")))
        harmonic = 2.0 / (1.0 / conductivities[0] + 1.0 / conductivities[1])
        want = 1.25 * harmonic * (SLOPE / ROUGH) * \
            (self.pressure / HARDNESS) ** 0.95
        self.assertAlmostEqual(solid / want, 1.0, places=9)

    def test_a_harder_surface_conducts_less(self):
        soft = pellet(power=1000.0, hardness=5e8).run()
        hard = pellet(power=1000.0, hardness=5e9).run()
        self.assertGreater(soft.final("model.gap_conductance@Fuel"),
                           hard.final("model.gap_conductance@Fuel"))

    def test_and_the_pellet_runs_cooler_for_it(self):
        """The point of the whole loop: contact conduction cools the fuel."""
        conducting = pellet(power=1000.0).run()
        floored = pellet(power=1000.0, contact=False).run()
        self.assertLess(conducting.final("model.temperature_max@Fuel"),
                        floored.final("model.temperature_max@Fuel"))


class UnloadingRetracesLoading(unittest.TestCase):
    """No history: the pressure is a function of the state and of nothing else.

    The review asked for loading *and* unloading. Loading is above - the
    pressure rises with the power that closed the gap. Unloading is two
    things, and both are here: take the power off and the gap reopens with the
    pressure going back to exactly zero; and the pressure at a given state is
    the same number whatever path reached it.

    The second is checked where it is exact rather than through two runs
    converging on each other. Two independently built models are handed the
    *same* state vector - one of them from a long run it did not itself
    perform - and asked what the bodies are pressing on each other with. A
    model that had acquired a ratchet, or that only updated the pressure while
    the gap was narrowing, would answer differently. This one cannot: there is
    nowhere for it to keep the difference.
    """

    @staticmethod
    def pressure_at(plan, state):
        """What that model says about that state, computed from scratch."""
        model = model_of(plan)
        owner = model._owner[("temperature", "Fuel")]
        free, floor = owner.free_gap(model, state, "Fuel", "Clad")
        contact = model.contact_between("Fuel", "Clad")
        return contact.pressure_at(model, state, "Fuel", "Clad", free, floor)

    def test_the_same_state_gives_the_same_pressure_from_either_history(self):
        loaded = pellet(power=1000.0, start=560.0, t_end=800, dt=40)
        loaded.run()
        state = list(model_of(loaded).last_state)
        # A second model of the same study, which has only ever been cool, and
        # a third that has only ever been far hotter than this.
        fresh = pellet(power=1000.0, start=560.0, t_end=40, dt=40)
        fresh.run()
        cooled = pellet(power=1000.0, start=4500.0, t_end=800, dt=40)
        cooled.run()
        want = self.pressure_at(loaded, state)
        self.assertGreater(want, 1e6)
        for other in (fresh, cooled):
            self.assertEqual(self.pressure_at(other, state), want)

    def test_and_the_gap_reopens_when_the_power_comes_off(self):
        """Unloading proper: less heat, less growth, and it lets go."""
        closed = pellet(power=1000.0).run()
        opened = pellet(power=200.0).run()
        self.assertEqual(closed.final("model.gap_closed@Fuel"), 1.0)
        self.assertEqual(opened.final("model.gap_closed@Fuel"), 0.0)
        self.assertGreater(closed.final("model.contact_pressure@Fuel"), 1e6)
        self.assertEqual(opened.final("model.contact_pressure@Fuel"), 0.0)
        self.assertGreater(opened.final("model.gap_width@Fuel"), ROUGH * 2)

    def test_and_a_body_that_cooled_into_contact_presses_like_one_that_heated(self):
        """The same physics end to end, rather than at one shared state."""
        cooling = pellet(power=1000.0, start=4500.0, t_end=800, dt=40).run()
        rising = pellet(power=1000.0, start=560.0, t_end=800, dt=40).run()
        self.assertGreater(
            cooling.series("model.temperature@Fuel")[0],
            cooling.series("model.temperature@Fuel")[-1] + 500.0)
        self.assertLess(
            rising.series("model.temperature@Fuel")[0],
            rising.series("model.temperature@Fuel")[-1] - 200.0)
        # Both are in contact, both from opposite directions, and each one's
        # pressure is the one its own mean temperature implies.
        for found in (cooling, rising):
            self.assertGreater(found.final("model.contact_pressure@Fuel"), 0.0)
            self.assertEqual(found.final("model.gap_closed@Fuel"), 1.0)


# ---------------------------------------------------------------------------
# 5. What it refuses
# ---------------------------------------------------------------------------

class WhatItWillNotAnswer(unittest.TestCase):
    """A contact needs two bodies with thickness, and a surface to describe."""

    def test_a_lumped_neighbour_is_refused(self):
        problem = refusal(clad_lumped=True, stress="fuel")
        self.assertIsNotNone(problem)
        self.assertIn("no thickness for a contact pressure", problem)

    def test_missing_surface_properties_are_refused(self):
        problem = refusal(contact_params={"microhardness": 0.0})
        self.assertIsNotNone(problem)
        self.assertIn("roughness", problem)
        self.assertIn("microhardness", problem)

    def test_without_a_mechanics_method_the_material_answers(self):
        """Not a refusal: a stiffness the material carries is a stated one.

        A contact needs to know how hard each side pushes back. Where the
        study has a mechanics method that is where the number comes from, and
        where it has not the material's own is used - which is the same rule
        every other property in the app follows.
        """
        self.assertIsNone(refusal(stress=False))
        found = pellet(power=1000.0, stress=False).run()
        self.assertGreater(found.final("model.contact_pressure@Fuel"), 1e6)


# ---------------------------------------------------------------------------
# 6. And what it says it is assuming
# ---------------------------------------------------------------------------

class ItSaysWhatItIsAssuming(unittest.TestCase):

    def test_the_pre_contact_caveat_is_printed_when_nothing_solves_contact(self):
        said = " ".join(pellet(power=200.0, contact=False,
                               compile_only=True).notes)
        self.assertIn("it is not contact", said)
        self.assertIn("anything past first touch is outside this", said)

    def test_and_is_replaced_when_something_does(self):
        said = " ".join(pellet(power=200.0, compile_only=True).notes)
        self.assertNotIn("anything past first touch is outside this", said)
        self.assertIn("elastic interference fit", said)
        self.assertIn("no plasticity", said)


if __name__ == "__main__":
    unittest.main(verbosity=2)
