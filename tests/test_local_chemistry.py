"""Reactions that happen where the body is hot, and heat that lands there.

The last item on stage 6's work list. A body solved as a temperature profile
is not one temperature, and an Arrhenius rate is exponential in it, so

    <k(T)>  is not  k(<T>)

and by Jensen's inequality the real rate is always the larger. How much larger
is not a correction factor: it depends on the activation energy and on how wide
the spread is, and over a 600 K spread with Ea = 150 kJ/mol it is a factor of
190. A body reacting a hundred and ninety times faster than its own mean
temperature says is not a body whose answer needs refining - it is a different
answer.

`chemistry.local_kinetics` evaluates the same rate law cell by cell and sums
it. Two things follow, and both are here:

  the rate is integrated    over the profile the heat method is already
                            solving, converging on the exact integral at
                            second order
  the heat lands where      an exothermic step run mostly in the hot middle
  it was released           of a body heats the hot middle further, which is
                            the runaway a lumped model cannot see

Reaction enthalpy did not exist at all before this - no reaction in the app
released or absorbed anything. `dH=` on a step states it, in the sign
convention chemistry uses: negative is exothermic. The lumped method releases
it too, by volume, which is right for a body that really is well mixed.

What stays uniform is the composition. Species are held per body, so this is
the regime where the reacting species mixes faster than heat spreads. It is a
named approximation, not a resolved one.

`rate_ratio` measures the temperature spread and nothing else. It says whether
solving the chemistry locally changed the answer; it says nothing about
whether the uniform composition is safe, because multiplying `A` by a million
makes the reaction a million times faster and leaves the ratio untouched. Nor
is it bounded below by one: Jensen applies where the rate is convex, and
`A exp(-Ea/RT)` is convex only below `T = Ea/2R`.
"""

import math
import unittest

import g4blocks           # noqa: F401  (registers the block types)
import g4catalog
import g4compile
import g4domain
import g4gen
import g4molecule
import g4physics
import g4regions
import g4study
import g4system


GAS_CONSTANT = 8.314462618
RADIUS = 0.02
HALF_Z = 0.05
A_FACTOR = 1.0e6
EA_KJ = 150.0


def use(study, capability, method, where=(), **params):
    study.domains.append(g4study.Domain(
        capability=capability, method=method, where=list(where),
        params=params, why="asked for"))


def vessel_study(power=1200.0, local=True, nodes=16, dh=0.0, reactant=0.01):
    """A water cylinder with a held surface, decomposing something slowly.

    The chemistry is invented - a first-order decomposition of ethanol into a
    transient - because what is being checked is the integration, not the
    reaction. The Arrhenius numbers are in the range a real condensed-phase
    step lives in.
    """
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Vessel", "shape": "tube", "mother": "World", "unit": "cm",
         "params": {"rmax": RADIUS * 100, "half_z": HALF_Z * 100},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Vessel"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Water"), 1.0 - reactant),
         (g4molecule.lookup("Ethanol"), reactant)], density=1.0)
    spec.regions["Vessel"].temperature = 400.0
    spec.reactions = (f"Ethanol -> P ; A={A_FACTOR:g} Ea={EA_KJ:g} "
                      f"dH={dh:g}")
    spec.transients = ["P"]

    study = g4study.Study("a reacting vessel with a gradient")
    study.goals = [g4study.Goal(quantity="temperature_max", where=["Vessel"])]
    use(study, "heat", "stack_1d", ["Vessel"], nodes=nodes,
        geometry="cylindrical", right_temperature=400.0, length_z=2 * HALF_Z)
    use(study, "chemistry", "local_kinetics" if local else "kinetics",
        ["Vessel"])
    study.loads.append(g4study.Applied(load="heat_load", value=power,
                                       where=["Vessel"]))
    study.schedule.update(t_end=200, dt=10)
    plan = g4compile.compile_study(study, spec)
    if not plan.wired():
        raise AssertionError("; ".join(plan.problems + plan.unavailable))
    return plan


# ---------------------------------------------------------------------------
# 1. The integral, against a quadrature of the same profile
# ---------------------------------------------------------------------------

class TheRateIsIntegratedOverTheProfile(unittest.TestCase):
    """`<k(T)>` by summing over cells, checked against brute force."""

    def setUp(self):
        self.reaction = g4physics.parse_reactions(
            f"X -> Y ; A={A_FACTOR:g} Ea={EA_KJ:g}")[0]

    def profile(self, r, peak, surface=400.0):
        return surface + (peak - surface) * (1 - (r / RADIUS) ** 2)

    def cells(self, count, peak):
        faces = [RADIUS * i / count for i in range(count + 1)]
        centres = [(a + b) / 2 for a, b in zip(faces, faces[1:])]
        volumes = [math.pi * (b * b - a * a) for a, b in zip(faces, faces[1:])]
        return volumes, [self.profile(r, peak) for r in centres]

    def exact(self, peak, count=200000):
        """The Jensen ratio over the analytic parabola, by brute force."""
        rate, weighted, total = 0.0, 0.0, 0.0
        for index in range(count):
            a, b = RADIUS * index / count, RADIUS * (index + 1) / count
            r = 0.5 * (a + b)
            volume = math.pi * (b * b - a * a)
            temperature = self.profile(r, peak)
            rate += self.reaction.rate_constant(temperature) * volume
            weighted += temperature * volume
            total += volume
        return (rate / total) / self.reaction.rate_constant(weighted / total)

    def summed(self, count, peak):
        """The same ratio the domain forms, over `count` cells."""
        volumes, temperatures = self.cells(count, peak)
        total = math.fsum(volumes)
        shares = [v / total for v in volumes]
        mean = math.fsum(t * s for t, s in zip(temperatures, shares))
        spread = math.fsum(self.reaction.rate_constant(t) * s
                           for t, s in zip(temperatures, shares))
        return spread / self.reaction.rate_constant(mean)

    def test_it_converges_on_the_quadrature_at_second_order(self):
        for peak in (600.0, 1000.0, 1400.0):
            want = self.exact(peak)
            errors = [abs(self.summed(n, peak) - want) / want
                      for n in (16, 32, 64, 128)]
            for coarse, fine in zip(errors, errors[1:]):
                self.assertGreater(coarse / fine, 3.5, peak)
                self.assertLess(coarse / fine, 4.5, peak)
            self.assertLess(errors[-1], 1e-3, peak)

    def test_a_uniform_body_reacts_at_its_own_temperature(self):
        """No spread, no correction - the ratio is exactly one."""
        self.assertAlmostEqual(self.summed(32, 400.0), 1.0, places=12)

    def test_the_spread_helps_only_where_the_rate_is_convex(self):
        """Jensen applies where the rate is convex, and it is not always.

        `A exp(-Ea/RT)` has `k'' = k*a*(a - 2T)/T^4` with `a = Ea/R`, so it is
        convex below `T = Ea/2R` and concave above. With Ea = 150 kJ/mol that
        boundary is 9020 K, far above anything here, so every spread speeds
        this reaction up. With a small activation energy it does the opposite,
        and the ratio drops below one - which the code used to clamp away.
        """
        self.assertGreater(EA_KJ * 1000 / (2 * GAS_CONSTANT), 1500.0)
        for peak in (405.0, 500.0, 700.0, 1000.0, 1500.0):
            self.assertGreaterEqual(self.summed(64, peak), 1.0, peak)

        # And the other side of the boundary, where it is not.
        gentle = g4physics.parse_reactions("X -> Y ; A=1e6 Ea=1")[0]
        self.assertLess(1.0 * 1000 / (2 * GAS_CONSTANT), 400.0)
        volumes, temperatures = self.cells(64, 1200.0)
        total = math.fsum(volumes)
        shares = [v / total for v in volumes]
        mean = math.fsum(t * s for t, s in zip(temperatures, shares))
        spread = math.fsum(gentle.rate_constant(t) * s
                           for t, s in zip(temperatures, shares))
        self.assertLess(spread / gentle.rate_constant(mean), 1.0)

    def test_and_it_grows_with_the_spread(self):
        ratios = [self.summed(64, peak)
                  for peak in (450.0, 500.0, 600.0, 700.0)]
        for small, large in zip(ratios, ratios[1:]):
            self.assertGreater(large, small)

    def test_the_size_of_it_is_the_point(self):
        """Not a few per cent - factors."""
        self.assertGreater(self.summed(64, 600.0), 30.0)
        self.assertGreater(self.summed(64, 1000.0), 150.0)


class TheModelReportsThatRatio(unittest.TestCase):

    def recompute(self, result):
        """The ratio worked out again from the model's own published field."""
        reaction = g4physics.parse_reactions(
            f"X -> Y ; A={A_FACTOR:g} Ea={EA_KJ:g}")[0]
        field = result.field_at("model.temperature@Vessel", result.t[-1])
        total = math.fsum(field.measures)
        shares = [m / total for m in field.measures]
        mean = math.fsum(v * s for v, s in zip(field.values, shares))
        spread = math.fsum(reaction.rate_constant(v) * s
                           for v, s in zip(field.values, shares))
        return spread / reaction.rate_constant(mean)

    def test_what_it_publishes_is_what_its_own_profile_gives(self):
        for power in (200.0, 600.0, 1200.0):
            result = vessel_study(power=power).run()
            self.assertAlmostEqual(
                result.final("model.rate_ratio@Vessel") /
                self.recompute(result), 1.0, places=6, msg=str(power))

    def test_a_flat_body_reports_one(self):
        result = vessel_study(power=0.0).run()
        self.assertAlmostEqual(result.final("model.rate_ratio@Vessel"), 1.0,
                               places=9)

    def test_it_rises_with_the_power(self):
        ratios = [vessel_study(power=p).run().final("model.rate_ratio@Vessel")
                  for p in (0.0, 200.0, 600.0, 1200.0)]
        for small, large in zip(ratios, ratios[1:]):
            self.assertGreater(large, small)
        self.assertGreater(ratios[-1], 10.0)

    def test_it_is_defined_before_anything_has_reacted(self):
        """The concentration cancels out of it, so it is a fact about the
        profile rather than about how far the reaction has run."""
        result = vessel_study(power=1200.0, reactant=1e-12).run()
        self.assertGreater(result.final("model.rate_ratio@Vessel"), 10.0)


class LocalAndLumpedAreNotTheSameAnswer(unittest.TestCase):

    def left(self, power, local):
        return vessel_study(power=power, local=local).run().final(
            "model.moles.Ethanol@Vessel")

    def test_the_local_one_consumes_more(self):
        for power in (1200.0, 2000.0):
            self.assertLess(self.left(power, True), self.left(power, False),
                            str(power))

    def test_and_they_agree_when_there_is_no_gradient(self):
        self.assertAlmostEqual(self.left(0.0, True), self.left(0.0, False),
                               places=12)

    def test_the_gap_widens_with_the_gradient(self):
        gaps = []
        for power in (600.0, 1200.0, 2000.0):
            gaps.append(self.left(power, False) - self.left(power, True))
        for small, large in zip(gaps, gaps[1:]):
            self.assertGreater(large, small)


# ---------------------------------------------------------------------------
# 2. Reaction heat
# ---------------------------------------------------------------------------

class AStepCanReleaseOrAbsorbHeat(unittest.TestCase):
    """`dH=` in the sign convention chemistry uses: negative is exothermic."""

    def test_the_sign_convention_is_the_chemical_one(self):
        exo, endo = g4physics.parse_reactions(
            "A -> B ; k=1 dH=-285\nC -> D ; k=1 dH=+90")
        self.assertGreater(exo.heat_release(), 0.0)
        self.assertLess(endo.heat_release(), 0.0)
        self.assertAlmostEqual(exo.heat_release(), 285000.0)

    def test_a_step_that_says_nothing_releases_nothing(self):
        plain = g4physics.parse_reactions("A -> B ; k=1")[0]
        self.assertEqual(plain.dh, 0.0)
        self.assertEqual(plain.heat_release(), 0.0)

    def test_a_reversible_pair_absorbs_what_it_released(self):
        """Otherwise an equilibrium sitting still would make heat."""
        forward, reverse = g4physics.parse_reactions(
            "A <=> B ; kf=2 kr=1 dH=-50")
        self.assertAlmostEqual(forward.heat_release(), -reverse.heat_release())
        self.assertGreater(forward.heat_release(), 0.0)

    def test_it_reaches_a_lumped_body_as_an_ordinary_heat_source(self):
        result = vessel_study(power=0.0, local=False, dh=-200.0).run()
        self.assertGreater(result.final("model.reaction_heat@Vessel"), 0.0)

    def test_and_a_profiled_one_cell_by_cell(self):
        result = vessel_study(power=1200.0, local=True, dh=-200.0).run()
        self.assertGreater(result.final("model.reaction_heat@Vessel"), 0.0)

    def test_an_endothermic_step_cools_rather_than_warms(self):
        warm = vessel_study(power=600.0, dh=-200.0).run()
        cool = vessel_study(power=600.0, dh=+200.0).run()
        self.assertGreater(warm.final("model.reaction_heat@Vessel"), 0.0)
        self.assertLess(cool.final("model.reaction_heat@Vessel"), 0.0)
        self.assertGreater(warm.final("model.temperature_max@Vessel"),
                           cool.final("model.temperature_max@Vessel"))

    def test_the_heat_is_what_the_moles_consumed_paid_for(self):
        """Energy in, energy out: the release rate is the reaction rate times
        the enthalpy, and nothing else."""
        plan = vessel_study(power=1200.0, dh=-200.0)
        result = plan.run()
        model = plan.model.blocks["model"]
        domain = next(d for d in model.domains
                      if getattr(d, "ID", "") == "chemistry.local_kinetics")
        region = next(r for r in model.regions if r.name == "Vessel")
        found = domain._work(model, model.last_state, region)
        moles_per_second = found["flows"][0]
        self.assertAlmostEqual(
            math.fsum(found["heat"]) / (moles_per_second * 200000.0), 1.0,
            places=9)

    def test_the_ports_exist_only_where_a_step_says_what_it_releases(self):
        silent = vessel_study(power=600.0, dh=0.0).run()
        self.assertNotIn("model.reaction_heat@Vessel", silent.data)
        stated = vessel_study(power=600.0, dh=-200.0).run()
        self.assertIn("model.reaction_heat@Vessel", stated.data)


class TheHeatLandsWhereItWasReleased(unittest.TestCase):
    """A step running mostly in the hot middle heats the hot middle."""

    def peaks(self, dh):
        result = vessel_study(power=1200.0, dh=dh, reactant=0.3).run()
        field = result.field_at("model.temperature@Vessel", result.t[-1])
        total = math.fsum(field.measures)
        mean = math.fsum(v * m for v, m in zip(field.values,
                                               field.measures)) / total
        return field.values[0], mean

    def test_an_exothermic_step_sharpens_the_profile(self):
        """By volume it would flatten it; where it happens, it steepens it.

        The rate is exponential in temperature, so far more of the heat is
        made in the middle than at the rim - and putting it back in the middle
        raises the peak more than it raises the mean.
        """
        cold_peak, cold_mean = self.peaks(0.0)
        hot_peak, hot_mean = self.peaks(-200.0)
        self.assertGreater(hot_peak, cold_peak)
        self.assertGreater(hot_peak - cold_peak, hot_mean - cold_mean)

    def test_the_cells_that_get_the_heat_are_the_hot_ones(self):
        plan = vessel_study(power=1200.0, dh=-200.0, reactant=0.3)
        plan.run()
        model = plan.model.blocks["model"]
        domain = next(d for d in model.domains
                      if getattr(d, "ID", "") == "chemistry.local_kinetics")
        region = next(r for r in model.regions if r.name == "Vessel")
        # The state the run *ended* at has no reactant left, so the rate there
        # is zero and says nothing about where the heat goes. What is being
        # checked is the placement, so take the profile the run reached and
        # put the starting inventory back against it.
        state = list(model.last_state)
        base = model.find("moles", "Vessel")
        for index, name in enumerate(model.species):
            state[base + index] = model.initial_state()[base + index]
        found = domain._work(model, state, region)
        self.assertGreater(found["flows"][0], 0.0)
        heat = found["heat"]
        # Per unit volume the innermost cell must be releasing far more than
        # the outermost, which is the whole reason this is not spread evenly.
        geometry = model._owner[("temperature", "Vessel")].stack_geometry(
            "Vessel")
        density = [h / v for h, v in zip(heat, geometry["volumes"])]
        self.assertGreater(density[0], 10.0 * density[-1])


# ---------------------------------------------------------------------------
# 3. Said, not guessed
# ---------------------------------------------------------------------------

class ItNeedsCellsToBeLocalIn(unittest.TestCase):

    def test_a_lumped_body_is_refused_with_somewhere_to_go(self):
        config = g4gen.default_config()
        config["volumes"] = [
            {"name": "Pot", "shape": "tube", "mother": "World", "unit": "cm",
             "params": {"rmax": 2.0, "half_z": 5.0},
             "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
             "material": "G4_WATER", "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(config)
        spec.regions["Pot"].mixture = g4molecule.Mixture(
            [(g4molecule.lookup("Water"), 0.99),
             (g4molecule.lookup("Ethanol"), 0.01)], density=1.0)
        spec.reactions = f"Ethanol -> P ; A={A_FACTOR:g} Ea={EA_KJ:g}"
        spec.transients = ["P"]
        study = g4study.Study("a lumped pot")
        study.goals = [g4study.Goal(quantity="temperature", where=["Pot"])]
        use(study, "heat", "lumped", ["Pot"])
        use(study, "chemistry", "local_kinetics", ["Pot"])
        study.schedule.update(t_end=10, dt=1)
        plan = g4compile.compile_study(study, spec)
        with self.assertRaises(g4system.SystemError) as caught:
            plan.run()
        message = str(caught.exception)
        self.assertIn("one temperature", message)
        self.assertIn("chemistry.kinetics", message)

    def test_both_methods_integrate_the_same_amount_of_matter(self):
        """The stack is an equivalent geometry, so its shells need not sum to
        the body's stated volume - and a chemistry using a different volume
        from the heat balance beside it would be the worst kind of quiet
        disagreement."""
        plan = vessel_study(power=600.0)
        plan.run()
        model = plan.model.blocks["model"]
        domain = next(d for d in model.domains
                      if getattr(d, "ID", "") == "chemistry.local_kinetics")
        region = next(r for r in model.regions if r.name == "Vessel")
        geometry = model._owner[("temperature", "Vessel")].stack_geometry(
            "Vessel")
        shares = domain._shares(geometry, region.volume_litres())
        self.assertAlmostEqual(math.fsum(shares), region.volume_litres(),
                               places=9)


class TheCatalogOffersIt(unittest.TestCase):

    def setUp(self):
        g4catalog._ensure_registered()

    def test_the_method_is_buildable(self):
        found = g4catalog.CAPABILITY_BY_ID["chemistry"].method("local_kinetics")
        self.assertIsNotNone(found)
        self.assertTrue(found.ready())

    def test_everything_chemistry_advertises_has_a_method_behind_it(self):
        cap = g4catalog.CAPABILITY_BY_ID["chemistry"]
        produced = set()
        for method in cap.methods:
            produced.update(method.provides)
        self.assertEqual(sorted(set(cap.provides) - produced), [])

    def test_the_new_quantities_are_defined(self):
        for quantity, unit in (("reaction_heat", "W"), ("rate_ratio", "")):
            spec = g4catalog.quantity(quantity)
            self.assertIsNotNone(spec, quantity)
            self.assertEqual(spec.unit, unit, quantity)

    def test_the_lumped_method_says_where_the_other_one_is(self):
        found = g4catalog.CAPABILITY_BY_ID["chemistry"].method("kinetics")
        self.assertIn("local_kinetics", found.limits)


if __name__ == "__main__":
    unittest.main(verbosity=2)
