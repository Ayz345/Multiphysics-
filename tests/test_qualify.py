"""
Whether an answer is the physics or the mesh, and how the app says which.

This is stage 7's first piece: the app could always produce a number, and
could not say what the number was worth. A ten-cell wall and a forty-cell wall
both report a peak temperature to seven figures, and until something runs both
and reads the *difference*, there is no way to know which of those figures
belongs to the model.

The arithmetic is Richardson extrapolation and Roache's Grid Convergence
Index, so most of what is checked here is checked against sequences whose
answer is known by construction - `f = 1 + h^2` has an exact order of 2 and an
exact limit of 1, and a module that cannot recover those two numbers from
three samples cannot be trusted with a wall. Manufactured sequences also cover
the cases a real study rarely reaches on purpose and would be wrecked by:
ratios that are not 2, a flat ladder, a diverging one, and one that oscillates
onto its answer instead of walking onto it.

Then the whole thing end to end, on the one model in this repository that has
an independent closed-form answer to be right about.

Two failures are pinned here because they were found by running this, not by
reading it:

  * The implicit order equation was being solved by the fixed-point iteration
    it is usually written as. That iteration is contractive only when the two
    refinement ratios are close, and on 4, 2, 1.5 - which is what an integer
    node count actually gives you - it crept in at 0.93 per pass and stopped
    on the iteration limit. It returned 1.997 for a sequence whose order is
    exactly 2, which reads as discretisation noise and was entirely the solver.

  * A knob the answer does not depend on was overwriting the answer. Refining
    the timestep of a steady conduction problem correctly reports "nothing
    moved"; the executor was then taking that ladder's value as the study's
    result, throwing away the mesh ladder's extrapolation.
"""

import copy
import math
import random
import unittest

import g4blocks           # noqa: F401  (registers the block types)
import g4catalog
import g4engine
import g4gen
import g4molecule
import g4qualify
import g4regions
import g4study
import g4studytypes
import g4system

from test_thermomechanics import use, wall_hand_solve


# ---------------------------------------------------------------------------
# Sequences whose answer is known by construction
# ---------------------------------------------------------------------------

def ladder(levels, finer, f, formal=None):
    """A ladder over `levels`, with values sampled from `f(h)`."""
    knob = g4qualify.Knob("x", levels, finer=finer, formal_order=formal)
    return g4qualify.Ladder(knob, [f(knob.size(v)) for v in knob.ordered()])


class TheOrderIsMeasured(unittest.TestCase):
    """Three samples of `f_exact + a*h^p` have to give back p, and only p.

    Every band this module reports rests on the order, so an order that is
    approximately right produces a band that is approximately meaningless.
    These are checked to eight figures rather than to a tolerance, because the
    sequences are exact and anything less means the solver is stopping early.
    """

    def test_a_doubling_ladder_gives_its_own_order(self):
        for order in (1.0, 1.5, 2.0, 3.0, 4.0):
            with self.subTest(order=order):
                rung = ladder([4.0, 2.0, 1.0], "down",
                              lambda h, p=order: 1 + h ** p)
                self.assertAlmostEqual(rung.order, order, places=8)

    def test_and_so_does_a_ladder_that_does_not_double(self):
        """4, 2, 1.5 - what an integer node count or a divisible step gives."""
        rung = ladder([4.0, 2.0, 1.5], "down", lambda h: 1 + h * h)
        self.assertAlmostEqual(rung.order, 2.0, places=8)

    def test_including_one_whose_two_ratios_are_wildly_different(self):
        """100, 10, 9: a tenfold refinement then a tenth of one.

        This is the case that made the fixed-point solver visibly wrong. With
        the absolute value the usual form carries, the residual only *touches*
        zero at the answer instead of crossing it, so a bracketing search
        walks straight past a root that is exactly right.
        """
        rung = ladder([100.0, 10.0, 9.0], "down", lambda h: 1 + h * h)
        self.assertAlmostEqual(rung.order, 2.0, places=8)

    def test_a_node_count_runs_the_other_way(self):
        """More cells is finer, so h is 1/n and the order still comes out."""
        rung = ladder([10, 20, 40], "up", lambda h: 300 + 7 * h * h)
        self.assertAlmostEqual(rung.order, 2.0, places=8)

    def test_the_sign_of_the_error_does_not_matter(self):
        rung = ladder([8.0, 4.0, 2.0], "down", lambda h: 500 - 3 * h * h)
        self.assertAlmostEqual(rung.order, 2.0, places=8)

    def test_and_the_limit_comes_back_with_it(self):
        rung = ladder([4.0, 2.0, 1.0], "down", lambda h: 1 + h * h,
                      formal=2.0)
        self.assertAlmostEqual(rung.extrapolated, 1.0, places=8)
        self.assertAlmostEqual(rung.answer(), 1.0, places=8)


class WhatThreeNumbersCannotSay(unittest.TestCase):
    """The cases where an order is not a fact about anything.

    Each of these produces a number if you do the arithmetic anyway, and each
    of those numbers would be read as evidence. So each is refused by name.
    """

    def test_a_flat_ladder_is_resolved_rather_than_unmeasurable(self):
        """A knob the answer does not depend on is the normal result.

        Refining the timestep of a steady conduction problem moves nothing,
        and reporting that as "order could not be measured" reads as a defect
        in the model rather than as the answer being resolved.
        """
        rung = ladder([4.0, 2.0, 1.0], "down", lambda h: 7.0, formal=2.0)
        self.assertTrue(rung.flat())
        self.assertTrue(rung.asymptotic())
        self.assertEqual(rung.answer(), 7.0)
        self.assertIn("did not move", rung.describe())

    def test_a_diverging_ladder_claims_nothing(self):
        knob = g4qualify.Knob("x", [10, 20, 40], finer="up", formal_order=2.0)
        rung = g4qualify.Ladder(knob, [1.0, 2.0, 5.0])
        self.assertTrue(rung.diverging())
        self.assertFalse(rung.asymptotic())
        self.assertIn("not converging", rung.describe())

    def test_an_oscillating_ladder_widens_its_band_to_the_swing(self):
        """Bracketed, not approached - so the last step understates the error."""
        knob = g4qualify.Knob("x", [4.0, 2.0, 1.0], finer="down",
                              formal_order=2.0)
        rung = g4qualify.Ladder(knob, [1.0, 3.0, 1.5])
        self.assertTrue(rung.oscillating())
        self.assertTrue(rung.converging())
        swing = abs(1.5 - 3.0) / abs(1.5)
        self.assertGreaterEqual(rung.band, swing)

    def test_two_identical_answers_give_no_order(self):
        knob = g4qualify.Knob("x", [4.0, 2.0, 1.0], finer="down")
        self.assertIsNone(g4qualify.Ladder(knob, [5.0, 5.0, 6.0]).order)

    def test_an_order_above_the_scheme_is_noise_and_is_treated_as_such(self):
        """No scheme beats its own order, so a p of 5.8 on a second-order
        method is the differences misbehaving. The band then uses the formal
        order with the wider safety factor rather than the flattering one."""
        knob = g4qualify.Knob("x", [4.0, 2.0, 1.0], finer="down",
                              formal_order=2.0)
        rung = g4qualify.Ladder(knob, [1.0, 1.5, 1.5 + 0.5 / 2 ** 5.8])
        self.assertGreater(rung.order, 5.0)
        self.assertFalse(rung.asymptotic())
        self.assertTrue(rung.assumed_order)
        self.assertEqual(rung.used_order, 2.0)

    def test_but_an_order_below_the_scheme_is_a_real_property(self):
        """A maximum read off cell centres converges at first order however
        good the field is, because the cell centre is half a cell from the
        face. That is this observable's asymptotic behaviour, not a failure."""
        knob = g4qualify.Knob("x", [10, 20, 40], finer="up", formal_order=2.0)
        rung = g4qualify.Ladder(knob, [1 + 1 / 10.0, 1 + 1 / 20.0, 1 + 1 / 40.0])
        self.assertAlmostEqual(rung.order, 1.0, places=8)
        self.assertTrue(rung.asymptotic())
        self.assertTrue(rung.short_of_formal())
        self.assertFalse(rung.assumed_order)

    def test_a_ladder_needs_levels_that_differ(self):
        with self.assertRaises(ValueError):
            g4qualify.Knob("x", [10, 10, 20], finer="up")
        with self.assertRaises(ValueError):
            g4qualify.Knob("x", [10], finer="up")
        with self.assertRaises(ValueError):
            g4qualify.Knob("x", [0, 10, 20], finer="up")
        with self.assertRaises(ValueError):
            g4qualify.Knob("x", [1, 2, 3], finer="sideways")


class ADifferenceBelowTheSolverIsNotADifference(unittest.TestCase):
    """A ladder whose levels agree to inside the integrator's own tolerance.

    Found by running the coupled workflow rather than by reading the code. A
    steady body refined in *time* gives three answers that agree to nine
    figures and disagree in the tenth, and an order taken from those
    differences is arithmetic on the solver's rounding. It came out as
    `refining moved it further, not less - this is not converging`, which is a
    serious-sounding accusation about a knob that had simply finished.

    So a ladder carries a floor, and below it the answers are the same answer.
    """

    KNOB = g4qualify.Knob("dt", [240.0, 120.0, 60.0], finer="down",
                          formal_order=2.0)
    # Agreeing at 1e-7 absolute on ~932: far below any solver tolerance, far
    # above the 1e-12 relative that machine rounding would need.
    VALUES = [931.90412345, 931.90412352, 931.90412340]

    def test_without_a_floor_the_rounding_reads_as_divergence(self):
        """Pinned so the fix cannot be quietly removed."""
        rung = g4qualify.Ladder(self.KNOB, self.VALUES)
        self.assertTrue(rung.diverging())
        self.assertIn("not converging", rung.describe())

    def test_with_one_the_knob_is_simply_resolved(self):
        rung = g4qualify.Ladder(self.KNOB, self.VALUES, floor=1e-6 * 932.0)
        self.assertTrue(rung.flat())
        self.assertTrue(rung.asymptotic())
        self.assertIn("did not move", rung.describe())

    def test_and_no_order_is_offered_for_it_at_all(self):
        """Not a wrong order - none. Nothing downstream can read what is not
        there, and an order measured on noise is worse than a missing one."""
        rung = g4qualify.Ladder(self.KNOB, self.VALUES, floor=1e-6 * 932.0)
        self.assertIsNone(rung.order)
        self.assertIsNone(rung.ratio)

    def test_a_real_difference_still_gets_through_the_floor(self):
        """The floor must not swallow a knob that is genuinely moving."""
        rung = g4qualify.Ladder(self.KNOB, [940.0, 932.0, 930.0],
                                floor=1e-6 * 932.0)
        self.assertFalse(rung.flat())
        self.assertIsNotNone(rung.order)

    def test_the_floor_comes_from_the_study_own_tolerance(self):
        """Not a constant here: a study solved loosely has a wider floor, and
        it is the same number the solver was told to hit."""
        study, spec = cooled_wall(levels=(5, 10, 20), steps=())
        study.schedule["rtol"] = 1e-2       # far looser than the mesh effect
        out = g4studytypes.run_study(study, spec)
        self.assertTrue(out.estimates[0].ladders[0].flat())


class AKnobKnowsWhichWayItRuns(unittest.TestCase):
    """Cells and steps run opposite ways, and getting that backwards inverts
    every ratio silently - convergence would be reported as divergence with
    nothing failing."""

    def test_more_cells_is_finer_and_less_time_is_finer(self):
        self.assertEqual(g4qualify.knob_for("schedule.dt", [4, 2, 1]).finer,
                         "down")
        self.assertEqual(
            g4qualify.knob_for("domains.heat.params.nodes", [5, 10, 20]).finer,
            "up")

    def test_the_ordering_is_coarse_to_fine_whichever_way_it_was_written(self):
        for written in ([40, 10, 20], [10, 20, 40], [20, 40, 10]):
            knob = g4qualify.knob_for("domains.heat.params.nodes", written)
            self.assertEqual(knob.ordered(), [10.0, 20.0, 40.0])

    def test_a_setting_that_is_not_a_discretisation_is_not_a_knob(self):
        """Refining a power is a parameter sweep wearing a convergence
        study's clothes, and its "observed order" would be a number with no
        meaning that a reader would nonetheless read."""
        self.assertIsNone(g4qualify.knob_for("loads.heat_load", [1e3, 2e3, 4e3]))

    def test_a_tolerance_is_refined_but_has_no_formal_order(self):
        """Tightening `rtol` removes a solver error that was never a
        truncation term, so there is no order to judge the result against."""
        knob = g4qualify.knob_for("schedule.rtol", [1e-4, 1e-5, 1e-6])
        self.assertEqual(knob.finer, "down")
        self.assertIsNone(knob.formal_order)

    def test_cells_divide_space_and_a_step_or_a_tolerance_does_not(self):
        for target in ("domains.heat.params.nodes",
                       "domains.species_field.params.cells",
                       "engines.fem.params.mesh_size"):
            self.assertTrue(g4qualify.knob_for(target, [1, 2, 4]).refines_space(),
                            target)
        for target in ("schedule.dt", "schedule.rtol", "schedule.coupling_tol",
                       "domains.transport.params.particles"):
            self.assertFalse(g4qualify.knob_for(target, [1, 2, 4]).refines_space(),
                             target)


class TheBandIsOneKindOfError(unittest.TestCase):
    """Discretisation, Monte Carlo noise and uncertain inputs are three
    different things a user fixes three different ways, and a report that adds
    them into one number destroys the only information that says which one to
    go and fix."""

    def test_the_gci_is_roaches_arithmetic(self):
        values, ratio, order = [1.0, 1.1, 1.15], 2.0, 2.0
        expected = 1.25 * abs((1.15 - 1.1) / 1.15) / (2.0 ** 2.0 - 1.0)
        self.assertAlmostEqual(g4qualify.band(values, ratio, order), expected,
                               places=12)

    def test_knobs_refined_separately_combine_in_quadrature(self):
        estimate = g4qualify.Estimate("temperature", 500.0)
        first = ladder([4.0, 2.0, 1.0], "down", lambda h: 1 + h * h, formal=2.0)
        second = ladder([8.0, 4.0, 2.0], "down", lambda h: 1 + 0.5 * h * h,
                        formal=2.0)
        estimate.add_ladder(first)
        estimate.add_ladder(second)
        want = math.sqrt(first.absolute_band() ** 2 + second.absolute_band() ** 2)
        self.assertAlmostEqual(estimate.discretisation, want, places=12)

    def test_the_dominant_source_is_named_not_summed(self):
        estimate = g4qualify.Estimate("k_eff", 1.0)
        estimate.discretisation = 0.0001
        estimate.statistical = 0.0005
        estimate.parametric = 0.02
        self.assertEqual(estimate.dominant(), "parametric")
        self.assertIn("parametric dominates", estimate.describe())

    def test_and_the_single_number_has_to_be_asked_for_by_name(self):
        estimate = g4qualify.Estimate("k_eff", 1.0)
        estimate.discretisation, estimate.statistical = 3.0, 4.0
        estimate.parametric = 0.0           # stated, not left out (P-3)
        self.assertAlmostEqual(g4qualify.combine(estimate), 5.0, places=12)

    def test_an_unmeasured_term_is_not_added_as_zero(self):
        """Stage 10, P-3 (FUTURE_PLANS sec. 3 step 8: unknown contributions
        not taken as zero). Two terms measured and one not is not a combined
        uncertainty, and the term that is missing is named."""
        estimate = g4qualify.Estimate("k_eff", 1.0)
        estimate.discretisation, estimate.statistical = 3.0, 4.0
        self.assertIsNone(g4qualify.combine(estimate))
        self.assertEqual(g4qualify.unmeasured(estimate), ["parametric"])
        estimate.parametric = 0.0
        self.assertEqual(g4qualify.unmeasured(estimate), [])
        self.assertAlmostEqual(g4qualify.combine(estimate), 5.0, places=12)

    def test_omitted_physics_is_not_given_a_magnitude(self):
        """A list of assumptions has no size, and inventing one for it would
        be the exact failure this module exists to avoid."""
        estimate = g4qualify.Estimate("temperature", 500.0)
        estimate.omitted = ["radiation from the surface is not modelled"]
        self.assertIsNone(g4qualify.combine(estimate))
        self.assertIsNone(estimate.dominant())


# ---------------------------------------------------------------------------
# The whole thing, on a model with an independent answer
# ---------------------------------------------------------------------------

def cooled_wall(nodes=20, dt=100.0, levels=(5, 10, 20, 40),
                steps=(400.0, 200.0, 100.0)):
    """The cooled plate from the thermomechanics suite, as a converge study.

    Chosen because `wall_hand_solve` computes its steady peak from the stream
    balance and the parabola of a slab with uniform generation - arithmetic
    that shares no code with the solver. So the extrapolation has something to
    be right about that is not itself.
    """
    side, half, t_in, k, power = 0.10, 0.01, 300.0, 15.0, 4000.0
    area = side * side
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Wall", "shape": "box", "mother": "World", "unit": "cm",
         "params": {"half_x": side * 50, "half_y": side * 50,
                    "half_z": half * 100},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_STAINLESS-STEEL", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Wall"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Fe"), 1)], density=7.9)
    spec.regions["Wall"].temperature = t_in

    study = g4study.Study("a cooled wall, refined")
    study.study_type = "converge"
    study.goals = [g4study.Goal(quantity="temperature_max", where=["Wall"])]
    use(study, "heat", "stack_1d", ["Wall"], nodes=nodes, geometry="planar",
        k=k, cooled_face="back", length=2 * half, area=area)
    use(study, "convection", "wall_film", ["Wall"], T_in=t_in, mass_flow=0.02,
        cp=4182.0, h=3000.0, area=area)
    study.loads.append(g4study.Applied(load="heat_load", value=power,
                                       where=["Wall"]))
    study.schedule.update(t_end=4000, dt=dt)
    study.vary = []
    if levels:
        study.vary.append(g4study.Vary(target="domains.heat.params.nodes",
                                       kind="list", values=list(levels)))
    if steps:
        study.vary.append(g4study.Vary(target="schedule.dt", kind="list",
                                       values=list(steps)))
    return study, spec


class ACooledWallSaysWhatItsAnswerIsWorth(unittest.TestCase):
    """One study, refined two ways, against a closed form it never sees."""

    @classmethod
    def setUpClass(cls):
        study, spec = cooled_wall()
        cls.result = g4studytypes.run_study(study, spec)
        cls.estimate = cls.result.estimates[0]
        cls.exact = wall_hand_solve()["peak"]

    def test_it_ran_one_trial_per_level_and_no_more(self):
        """Two ladders of four and three, refined one at a time from the same
        baseline - seven runs, not the twelve a combined grid would cost."""
        self.assertEqual(len(self.result.runs), 7)
        self.assertTrue(all(run.ok() for run in self.result.runs))

    def test_the_extrapolation_lands_on_the_hand_solve(self):
        """The study's own settings are 0.13 K off the closed form. The
        extrapolation is what closes that, and it is the whole point."""
        self.assertLess(abs(self.estimate.value - self.exact), 0.05)

    def test_and_the_band_it_quotes_actually_contains_it(self):
        """A band that did not contain the right answer would be worse than
        no band, because it would be believed."""
        self.assertIsNotNone(self.estimate.discretisation)
        self.assertLess(abs(self.estimate.value - self.exact),
                        self.estimate.discretisation)

    def test_the_mesh_is_what_costs_the_accuracy_here_and_it_says_so(self):
        mesh = [l for l in self.estimate.ladders
                if "cells" in l.knob.label][0]
        step = [l for l in self.estimate.ladders
                if "step" in l.knob.label][0]
        self.assertFalse(mesh.flat())
        self.assertTrue(step.flat())
        self.assertEqual(self.estimate.dominant(), "discretisation")

    def test_a_step_that_changes_nothing_does_not_change_the_answer(self):
        """The bug this pins: a flat ladder was overwriting the extrapolation
        with the baseline run, so adding a timestep ladder to a steady problem
        silently threw the mesh correction away."""
        study, spec = cooled_wall(steps=())
        alone = g4studytypes.run_study(study, spec)
        self.assertAlmostEqual(alone.estimates[0].value, self.estimate.value,
                               places=6)

    def test_the_peak_converges_at_first_order_and_that_is_reported(self):
        """`temperature_max` is the hottest cell *centre*, half a cell from
        the insulated face where the peak is. The field is second order; this
        observable cannot be, and the report says which."""
        mesh = [l for l in self.estimate.ladders
                if "cells" in l.knob.label][0]
        self.assertLess(mesh.order, 1.3)
        self.assertGreater(mesh.order, 0.6)
        self.assertTrue(mesh.short_of_formal())
        self.assertTrue(mesh.asymptotic())

    def test_the_assumptions_travel_with_the_number(self):
        """What refinement cannot touch has to arrive beside what it can."""
        self.assertTrue(self.estimate.omitted)
        self.assertTrue(any("nothing feeding it" in note
                            for note in self.estimate.omitted))


class WhatTheStudyRefuses(unittest.TestCase):
    """Refusals with a reason, rather than a number that means nothing."""

    def refuse(self, **kwargs):
        study, spec = cooled_wall(**kwargs)
        return g4studytypes.run_study(study, spec)

    def test_two_levels_cannot_measure_an_order(self):
        out = self.refuse(levels=(10, 20), steps=())
        self.assertTrue(any("three levels" in line for line in out.summary))

    def test_a_ladder_that_misses_the_study_own_setting_is_refused(self):
        """Every correction is measured from the answer the study itself
        gives, so that value has to be in the ladder or the knobs are each
        reporting for a different model."""
        out = self.refuse(nodes=12, levels=(10, 20, 40), steps=())
        self.assertTrue(any("not one of the levels" in line
                            for line in out.summary), out.summary)

    def test_refining_something_that_is_not_a_discretisation_is_refused(self):
        study, spec = cooled_wall(steps=())
        study.vary.append(g4study.Vary(target="loads.heat_load", kind="list",
                                       values=[1e3, 2e3, 4e3]))
        out = g4studytypes.run_study(study, spec)
        self.assertTrue(any("use a map for that" in line
                            for line in out.summary), out.summary)

    def test_with_nothing_to_refine_it_says_so_rather_than_running(self):
        out = self.refuse(levels=(), steps=())
        self.assertEqual(len(out.runs), 0)
        self.assertTrue(any("Nothing to refine" in line
                            for line in out.summary))


class FourThingsAnAnswerIsWorth(unittest.TestCase):
    """Discretisation, noise, uncertain inputs, and what nobody accounted for.

    The mesh band is the one this app can shrink by working harder, and it is
    routinely the smallest of them. On this plate a ten per cent uncertainty in
    a film coefficient - which is what a convection correlation actually is -
    moves the peak by a hundred times what the mesh does. A report that added
    them would say the answer is uncertain; keeping them apart says *go and
    measure the film coefficient*, which is the sentence worth having.
    """

    @classmethod
    def setUpClass(cls):
        study, spec = cooled_wall(levels=(5, 10, 20, 40), steps=())
        study.samples = 3
        study.schedule["workers"] = 1
        study.vary.append(g4study.Vary(
            target="domains.convection.params.h",
            kind="normal", mean=3000.0, sd=300.0))
        cls.result = g4studytypes.run_study(study, spec)
        cls.estimate = cls.result.estimates[0]

    def test_the_uncertain_input_is_sampled_not_refined(self):
        """A distribution is not a ladder, and refining a mesh does nothing
        about a film coefficient nobody measured."""
        self.assertIsNotNone(self.estimate.parametric)
        self.assertEqual(len(self.estimate.ladders), 1)

    def test_and_it_is_what_actually_costs_the_accuracy_here(self):
        self.assertGreater(self.estimate.parametric,
                           10 * self.estimate.discretisation)
        self.assertEqual(self.estimate.dominant(), "parametric")

    def test_the_conservation_residual_travels_with_the_bands(self):
        """Converged is not the same claim as balanced, so both are made."""
        self.assertTrue(self.estimate.balances)
        self.assertTrue(self.estimate.balanced())

    def test_an_open_balance_disqualifies_a_converged_answer(self):
        """Converged onto the wrong thing is still the wrong thing.

        Checked on a copy: the shared estimate is what every other test here
        reads, and a test that leaves a residual open behind it would fail
        whichever of its neighbours ran next.
        """
        self.assertTrue(self.estimate.qualified())
        spoiled = copy.copy(self.estimate)
        spoiled.balances = {"model.interface_balance@Wall": 0.02}
        self.assertFalse(spoiled.balanced())
        self.assertFalse(spoiled.qualified())

    def test_a_balance_nobody_reported_is_not_a_balance_that_closed(self):
        blank = g4qualify.Estimate("temperature", 1.0)
        self.assertIsNone(blank.balanced())
        self.assertFalse(blank.qualified())


class TwoInputsThatMoveTogether(unittest.TestCase):
    """Sampling correlated inputs apart is not neutral, and it was the default.

    Two properties out of one fit, a flow and the pressure driving it, a
    conductivity and a density from the same alloy - drawing them
    independently understates the spread where they reinforce and overstates
    it where they oppose, and the answer looks just as confident either way.
    An entry says a rank correlation now, and Iman-Conover induces it by
    reordering the draws rather than changing them: every marginal comes out
    *exactly* as declared and only the pairing moves.
    """

    def entries(self, correlation=0.8):
        first = g4study.Vary(target="a", kind="normal", mean=1.0, sd=0.1,
                             correlated_with="b", correlation=correlation)
        second = g4study.Vary(target="b", kind="uniform", low=0.0, high=10.0)
        return [first, second]

    def drawn(self, correlation=0.8, count=200, seed=7):
        rng = random.Random(seed)
        entries = self.entries(correlation)
        draws = g4studytypes.latin_hypercube(entries, count, rng)
        out, refused = g4studytypes.induce_correlation(draws, entries, rng)
        return draws, out, refused

    def test_the_stated_correlation_comes_out(self):
        _before, after, refused = self.drawn(0.8)
        self.assertIsNone(refused)
        got = g4studytypes.spearman([d["a"] for d in after],
                                    [d["b"] for d in after])
        self.assertAlmostEqual(got, 0.8, delta=0.05)

    def test_including_a_negative_one(self):
        _before, after, _ = self.drawn(-0.6)
        got = g4studytypes.spearman([d["a"] for d in after],
                                    [d["b"] for d in after])
        self.assertAlmostEqual(got, -0.6, delta=0.05)

    def test_and_every_marginal_is_untouched(self):
        """The point of reordering rather than resampling: the hypercube's
        coverage of each range survives exactly."""
        before, after, _ = self.drawn()
        for target in ("a", "b"):
            self.assertEqual(sorted(d[target] for d in before),
                             sorted(d[target] for d in after))

    def test_stating_nothing_leaves_them_independent(self):
        rng = random.Random(3)
        entries = [g4study.Vary(target="a", kind="normal", mean=1.0, sd=0.1),
                   g4study.Vary(target="b", kind="uniform", low=0.0, high=10.0)]
        draws = g4studytypes.latin_hypercube(entries, 50, rng)
        out, refused = g4studytypes.induce_correlation(draws, entries, rng)
        self.assertIsNone(refused)
        self.assertIs(out, draws)

    def test_a_partner_that_is_not_sampled_is_refused(self):
        entry = g4study.Vary(target="a", kind="normal", mean=1.0, sd=0.1,
                             correlated_with="nowhere", correlation=0.5)
        with self.assertRaises(ValueError):
            g4studytypes.correlation_matrix([entry])

    def test_and_so_is_a_pair_given_two_different_numbers(self):
        first = g4study.Vary(target="a", kind="normal", mean=1.0, sd=0.1,
                             correlated_with="b", correlation=0.5)
        second = g4study.Vary(target="b", kind="normal", mean=1.0, sd=0.1,
                              correlated_with="a", correlation=0.9)
        with self.assertRaises(ValueError):
            g4studytypes.correlation_matrix([first, second])

    def test_correlations_that_cannot_all_hold_are_named_not_ignored(self):
        """Three inputs each 0.95 tied to the next is not a set of
        correlations anything can have, and quietly sampling them apart would
        answer a question nobody asked."""
        entries = [
            g4study.Vary(target="a", kind="normal", mean=1.0, sd=0.1,
                         correlated_with="b", correlation=0.95),
            g4study.Vary(target="b", kind="normal", mean=1.0, sd=0.1,
                         correlated_with="c", correlation=0.95),
            g4study.Vary(target="c", kind="normal", mean=1.0, sd=0.1,
                         correlated_with="a", correlation=-0.95)]
        rng = random.Random(1)
        draws = g4studytypes.latin_hypercube(entries, 40, rng)
        _out, refused = g4studytypes.induce_correlation(draws, entries, rng)
        self.assertIsNotNone(refused)
        self.assertIn("positive definite", refused)

    def test_it_changes_the_parametric_spread_it_reports(self):
        """The whole reason to model them: correlated inputs give a different
        answer from independent ones, and it is not a small one."""
        spreads = {}
        for correlation in (0.0, 0.9):
            study, spec = cooled_wall(levels=(5, 10, 20), steps=())
            study.samples = 12
            study.schedule["workers"] = 1
            study.vary.append(g4study.Vary(
                target="domains.convection.params.h", kind="normal",
                mean=3000.0, sd=300.0,
                correlated_with="domains.convection.params.mass_flow",
                correlation=correlation))
            study.vary.append(g4study.Vary(
                target="domains.convection.params.mass_flow", kind="normal",
                mean=0.02, sd=0.004))
            out = g4studytypes.run_study(study, spec)
            spreads[correlation] = out.estimates[0].parametric
        self.assertIsNotNone(spreads[0.0])
        self.assertIsNotNone(spreads[0.9])
        self.assertNotAlmostEqual(spreads[0.0], spreads[0.9], places=6)


class StoppingHalfwayChangesNothing(unittest.TestCase):
    """The reproducibility half of qualification, measured rather than hoped.

    What it catches is state living somewhere the restart record does not
    reach - a buffer, a counter, a seed an engine advances itself. Each of
    those gives an answer that is right every time you run it start to finish
    and wrong the first time somebody does not.
    """

    def test_it_is_not_claimed_unless_it_was_checked(self):
        """`None`, not True. A claim nobody measured is not a weak claim."""
        study, spec = cooled_wall(levels=(5, 10, 20), steps=())
        out = g4studytypes.run_study(study, spec)
        self.assertIsNone(out.estimates[0].restart_difference)
        self.assertIsNone(out.estimates[0].reproducible())
        self.assertTrue(out.estimates[0].qualified())

    def test_and_when_it_is_the_two_runs_agree_exactly(self):
        study, spec = cooled_wall(levels=(5, 10, 20), steps=())
        study.schedule["check_restart"] = True
        out = g4studytypes.run_study(study, spec)
        estimate = out.estimates[0]
        self.assertIsNotNone(estimate.restart_difference)
        self.assertLess(estimate.restart_difference, 1e-9)
        self.assertTrue(estimate.reproducible())
        self.assertTrue(any("continued" in line for line in out.summary))


class RefiningHasAPrice(unittest.TestCase):
    """A band of 0.01% that would take four hours to halve is a different
    answer from one that would take four seconds, and a convergence table says
    nothing about which."""

    def test_the_exponent_is_fitted_through_the_levels(self):
        knob = g4qualify.Knob("n", [10, 20, 40], finer="up", formal_order=2.0)
        linear = g4qualify.Ladder(knob, [1.0, 1.02, 1.03],
                                  costs=[1.0, 2.0, 4.0])
        square = g4qualify.Ladder(knob, [1.0, 1.02, 1.03],
                                  costs=[1.0, 4.0, 16.0])
        self.assertAlmostEqual(linear.cost_exponent(), 1.0, places=9)
        self.assertAlmostEqual(square.cost_exponent(), 2.0, places=9)

    def test_and_it_says_what_one_more_halving_would_cost(self):
        knob = g4qualify.Knob("n", [10, 20, 40], finer="up")
        rung = g4qualify.Ladder(knob, [1.0, 1.02, 1.03], costs=[1.0, 2.0, 4.0])
        self.assertAlmostEqual(rung.next_level_cost(), 8.0, places=6)

    def test_a_ladder_that_was_not_timed_predicts_nothing(self):
        knob = g4qualify.Knob("n", [10, 20, 40], finer="up")
        rung = g4qualify.Ladder(knob, [1.0, 1.02, 1.03])
        self.assertIsNone(rung.cost_exponent())
        self.assertIsNone(rung.next_level_cost())

    def test_a_real_run_is_timed(self):
        study, spec = cooled_wall(levels=(5, 10, 20), steps=())
        out = g4studytypes.run_study(study, spec)
        rung = out.estimates[0].ladders[0]
        self.assertEqual(len(rung.costs), 3)
        self.assertTrue(all(c >= 0 for c in rung.costs))
        self.assertEqual(rung.sizes, sorted(rung.sizes))


class WhatMadeThisNumber(unittest.TestCase):
    """A number without the version of the code that made it is not a
    reproducible result, whatever else it is.

    The version and the data library are what a result has to carry to be
    comparable with the next one - and the data library matters as much as the
    code, because the same OpenMC model against ENDF/B-VII.1 and ENDF/B-VIII.0
    gives two different eigenvalues, both correct for what they read, with
    nothing in the answer to say which."""

    class Stamped(g4engine.Adapter):
        """An adapter that says which build answered, and can change it."""

        ID = "stamped"

        def __init__(self, name, versions=("1.0",)):
            super().__init__(name)
            self.versions = list(versions)
            self.calls = 0

        def produces(self):
            return ["heat_source"]

        def needs(self):
            return []

        def evaluate(self, request, ctx=None):
            version = self.versions[min(self.calls, len(self.versions) - 1)]
            self.calls += 1
            return g4engine.Response(
                {key: 1.0 for key in request.wants},
                provenance={"solver": f"Pretend {version}",
                            "nuclear data": "ENDF/B-VIII.0"})

    def system(self, versions=("1.0",), t_end=3.0):
        model = g4system.System("who made this")
        model.add(g4engine.EngineBlock(
            "source", self.Stamped("source", versions), "per_step",
            regions=["Body"], wants=[("heat_source", "Body")]))
        model.solver.update(dict(t_start=0.0, t_end=t_end, dt=1.0))
        return model

    def test_it_travels_from_the_engine_to_the_result(self):
        result = self.system().run()
        self.assertEqual(result.provenance["source"]["solver"], "Pretend 1.0")
        self.assertEqual(result.provenance["source"]["nuclear data"],
                         "ENDF/B-VIII.0")

    def test_and_the_result_says_it_in_words_as_well(self):
        result = self.system().run()
        self.assertTrue(any("Produced by:" in m and "Pretend 1.0" in m
                            for m in result.messages), result.messages)

    def test_a_version_that_changed_mid_run_is_recorded_not_replaced(self):
        """Last-write-wins would hide exactly the case worth seeing: one run
        that somehow saw two builds of one solver."""
        result = self.system(versions=("1.0", "1.0", "2.0")).run()
        recorded = result.provenance["source"]["solver"]
        self.assertIn("Pretend 1.0", recorded)
        self.assertIn("Pretend 2.0", recorded)

    def test_a_bridge_that_sees_only_json_can_send_it(self):
        response = g4engine.Response.from_dict({
            "values": {"heat_source": {"Body": 1.0}},
            "provenance": {"solver": "OpenMC 0.16.0", "seed": 1}})
        self.assertFalse(response.errors)
        self.assertEqual(response.provenance,
                         {"solver": "OpenMC 0.16.0", "seed": "1"})

    def test_and_one_that_sends_nonsense_is_refused(self):
        response = g4engine.Response.from_dict({
            "values": {"heat_source": {"Body": 1.0}},
            "provenance": ["OpenMC"]})
        self.assertTrue(response.errors)

    def test_an_engine_that_says_nothing_adds_nothing(self):
        """Silence is recorded as silence rather than as an invented version."""
        model = g4system.System("quiet")
        model.add(g4engine.EngineBlock(
            "quiet", _Quiet("quiet"), "per_step", regions=["Body"],
            wants=[("heat_source", "Body")]))
        model.solver.update(dict(t_start=0.0, t_end=2.0, dt=1.0))
        result = model.run()
        self.assertEqual(result.provenance, {})
        self.assertFalse(any("Produced by:" in m for m in result.messages))


class _Quiet(g4engine.Adapter):
    """An adapter that reports no provenance at all."""

    ID = "quiet"

    def produces(self):
        return ["heat_source"]

    def needs(self):
        return []

    def evaluate(self, request, ctx=None):
        return g4engine.Response({key: 1.0 for key in request.wants})


class TheCatalogOffersIt(unittest.TestCase):
    """A study type the app cannot execute must not appear ready on the page
    that offers it - the same lesson as `Method.ready()`."""

    def test_it_is_declared_and_implemented(self):
        entry = g4catalog.study_type("converge")
        self.assertIsNotNone(entry)
        self.assertTrue(entry.implemented)
        self.assertIn("converge", g4studytypes.implemented())

    def test_it_says_it_needs_something_to_refine(self):
        self.assertIn("vary", g4catalog.study_type("converge").needs)



class QualificationFailuresStayVisible(unittest.TestCase):
    def small_study(self, levels=(1, 2, 4)):
        study, spec = cooled_wall(nodes=4, dt=1, levels=levels, steps=(4, 2, 1))
        study.schedule.update(t_end=4, workers=1)
        return study, spec

    def test_failed_mesh_level_cannot_be_hidden_by_resolved_time_steps(self):
        study, spec = self.small_study()
        result = g4studytypes.run_study(study, spec)
        self.assertTrue(any('N nodes' in run.error for run in result.runs))
        estimate = result.estimates[0]
        self.assertTrue(estimate.incomplete_ladders)
        self.assertFalse(estimate.resolved())
        self.assertFalse(estimate.qualified())
        self.assertIn('incomplete', estimate.describe())

    def test_refused_refinement_also_prevents_qualification(self):
        study, spec = self.small_study(levels=())
        study.vary.append(g4study.Vary(target='domains.heat.params.nodes',
                                      kind='list', values=[2, 4]))
        estimate = g4studytypes.run_study(study, spec).estimates[0]
        self.assertTrue(estimate.incomplete_ladders)
        self.assertFalse(estimate.qualified())

    def test_requested_but_failed_restart_is_not_optional(self):
        from unittest.mock import patch
        study, spec = self.small_study(levels=())
        study.schedule['check_restart'] = True
        with patch.object(g4studytypes, '_reproducible',
                          return_value=(None, {}, ['split run failed'])):
            result = g4studytypes.run_study(study, spec)
        estimate = result.estimates[0]
        self.assertTrue(estimate.resolved())
        self.assertTrue(estimate.balanced())
        self.assertFalse(estimate.qualified())
        self.assertIn('requested restart', estimate.describe())

    def test_successful_time_refinement_still_qualifies(self):
        study, spec = self.small_study(levels=())
        estimate = g4studytypes.run_study(study, spec).estimates[0]
        self.assertTrue(estimate.resolved())
        self.assertTrue(estimate.qualified())


class NothingToRefineIsNotAResolvedMesh(unittest.TestCase):
    """A time-step band on a lumped model can be 1e-11 % and true, and it is
    still not what a mesh band of 0.03 % says. Twenty-six of the twenty-seven
    shipped studies divide no body into cells, and their bands were printed in
    one column with the plate's as though they said the same thing."""

    def time_only(self, cells):
        estimate = g4qualify.Estimate("temperature", 600.0)
        estimate.add_ladder(ladder([4, 2, 1], "down", lambda h: 600.0 + h * h,
                                   formal=2))
        estimate.bodies_in_cells = cells
        return estimate

    def test_a_lumped_model_says_there_was_nothing_in_space_to_refine(self):
        estimate = self.time_only([])
        self.assertEqual(estimate.space(), "lumped")
        self.assertIn("lumped-body assumption", estimate.describe())

    def test_cells_that_no_ladder_refined_are_named(self):
        estimate = self.time_only([("temperature", "Wall", 20)])
        self.assertEqual(estimate.space(), "unrefined")
        self.assertIn("temperature@Wall (20 cells) is solved on cells that no "
                      "ladder refined", estimate.describe())

    def test_not_knowing_is_not_reported_as_lumped(self):
        estimate = self.time_only(None)
        self.assertIsNone(estimate.space())
        self.assertIn("says nothing about space either way", estimate.describe())

    def test_a_mesh_ladder_is_what_makes_it_refined(self):
        estimate = self.time_only([("temperature", "Wall", 20)])
        knob = g4qualify.knob_for("domains.heat.params.nodes", [5, 10, 20])
        estimate.add_ladder(g4qualify.Ladder(
            knob, [600.0 + 1.0 / n ** 2 for n in knob.ordered()]))
        self.assertEqual(estimate.space(), "refined")
        self.assertNotIn("no ladder refined", estimate.describe())
        self.assertNotIn("lumped-body", estimate.describe())

    def test_the_study_reads_the_cells_off_the_model_it_ran(self):
        study, spec = cooled_wall(nodes=4, dt=1, levels=(), steps=(4, 2, 1))
        study.schedule.update(t_end=4, workers=1)
        estimate = g4studytypes.run_study(study, spec).estimates[0]
        self.assertEqual(estimate.bodies_in_cells, [("temperature", "Wall", 4)])
        self.assertEqual(estimate.space(), "unrefined")

    def test_and_reads_a_lumped_body_as_lumped(self):
        study, spec = cooled_wall(nodes=4, dt=1, levels=(), steps=(4, 2, 1))
        study.schedule.update(t_end=4, workers=1)
        study.goals = [g4study.Goal(quantity="temperature", where=["Wall"])]
        heat = next(d for d in study.domains if d.capability == "heat")
        heat.method, heat.params = "lumped", {}
        estimate = g4studytypes.run_study(study, spec).estimates[0]
        self.assertEqual(estimate.bodies_in_cells, [])
        self.assertEqual(estimate.space(), "lumped")


class ShippedStudySweepRequiresEveryCheck(unittest.TestCase):
    def run_sweep(self, resolved=True, skipped=False, selected=False, cells=()):
        import contextlib
        import io
        from unittest.mock import patch
        import check_qualified_studies as sweep
        estimate = g4qualify.Estimate('temperature', 600.0)
        estimate.add_ladder(ladder([4, 2, 1], 'down',
                                  (lambda h: 600.0) if resolved else
                                  (lambda h: 600.0 + 1.0 / h), formal=2))
        estimate.omitted = ['stated assumptions']
        estimate.balances = {'energy_balance': 0.0}
        estimate.restart_difference = 0.0
        estimate.bodies_in_cells = None if cells is None else list(cells)
        names = [f'{i:02d}_study.json' for i in range(1, 28)]
        requested = names[:1] if selected else names
        rows = [(name, estimate, 0.0) for name in requested]
        omissions = []
        if skipped:
            omissions = [(rows.pop()[0], 'cannot refine')]
        output = io.StringIO()
        with patch.object(sweep, 'sweep', return_value=(rows, omissions, [])), \
             patch.object(sweep.os, 'listdir', return_value=names), \
             contextlib.redirect_stdout(output):
            code = sweep.main((1,) if selected else ())
        return code, " ".join(output.getvalue().split())

    def test_divergent_files_cannot_return_pass(self):
        code, output = self.run_sweep(resolved=False)
        self.assertEqual(code, 1)
        self.assertNotIn('PASS:', output)

    def test_skipping_a_file_cannot_pass_a_full_sweep(self):
        code, output = self.run_sweep(skipped=True)
        self.assertEqual(code, 1)
        self.assertIn('skipped', output)

    def test_a_complete_resolved_sweep_passes(self):
        self.assertEqual(self.run_sweep()[0], 0)

    def test_explicit_single_file_selection_does_not_require_twenty_files(self):
        self.assertEqual(self.run_sweep(selected=True)[0], 0)

    def test_a_lumped_sweep_passes_and_names_what_it_rests_on(self):
        code, output = self.run_sweep()
        self.assertEqual(code, 0)
        self.assertIn("in time alone", output)
        self.assertIn("lumped-body assumption", output)

    def test_a_mesh_that_no_ladder_refined_cannot_pass(self):
        code, output = self.run_sweep(cells=[("temperature", "Wall", 20)])
        self.assertEqual(code, 1)
        self.assertIn("no ladder refined", output)
        self.assertNotIn("PASS:", output)

    def test_not_knowing_about_space_cannot_pass(self):
        code, output = self.run_sweep(cells=None)
        self.assertEqual(code, 1)
        self.assertNotIn("PASS:", output)


class ProvenanceSurvivesRestart(unittest.TestCase):
    def model(self, end, versions=('1.0',), usage='precompute'):
        model = WhatMadeThisNumber().system(versions=versions, t_end=end)
        model.blocks['source'].usage = usage
        return model

    def test_precomputed_provenance_survives_a_json_restart_without_rerunning(self):
        import json
        whole = self.model(4).run()
        first = self.model(2).run()
        resumed = self.model(4)
        result = resumed.run(resume=json.loads(json.dumps(first.restart)))
        self.assertEqual(result.provenance, whole.provenance)
        self.assertEqual(resumed.blocks['source'].adapter.calls, 0)
        self.assertTrue(any('Produced by:' in text for text in result.messages))

    def test_new_version_after_restart_keeps_the_original_version(self):
        import json
        first = self.model(2, usage='per_step').run()
        result = self.model(4, versions=('2.0',), usage='per_step').run(
            resume=json.loads(json.dumps(first.restart)))
        recorded = result.provenance['source']['solver']
        self.assertIn('Pretend 1.0', recorded)
        self.assertIn('Pretend 2.0', recorded)

    def test_restore_rejects_trial_provenance_but_rewind_keeps_iteration_metadata(self):
        block = self.model(2).blocks['source']
        block.provenance = {'solver': 'accepted'}
        snapshot = block.checkpoint()
        block.provenance['solver'] = 'trial'
        block.rewind(snapshot)
        self.assertEqual(block.provenance['solver'], 'trial')
        block.restore(snapshot)
        self.assertEqual(block.provenance['solver'], 'accepted')
        block.provenance['solver'] = 'changed again'
        self.assertEqual(snapshot['provenance']['solver'], 'accepted')

    def test_old_checkpoint_without_provenance_remains_readable(self):
        block = self.model(2).blocks['source']
        snapshot = block.checkpoint()
        snapshot.pop('provenance')
        block.restore(snapshot)
        self.assertEqual(block.provenance, {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
