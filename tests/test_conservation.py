"""
Whether every accepted step accounted for what it was given.

Every other check in this app is local. An interface reports what its two
sides disagree by. A thermal stack conserves energy across its own faces. A
reaction network balances its own stoichiometry. Each of those is an identity
of one piece, and a model can satisfy all of them and still be wrong about
where the heat went, because the thing none of them can see is the
*integration* - steps that were rejected and retried, sweeps that were rewound,
a restart that had to put the state back.

`conservation.ledger` is the piece that can. It owns one state per body, the
net power crossing into it, integrated by the same solver over the same
accepted steps; and it compares that against what the body is actually holding,
computed from the state. The comparison is the whole design:

    energy_balance = (stored(y) - stored(y0) - E_in) / scale

Computing the left side from the *derivative* instead would make it an
identity - `sum(C dT/dt)` is exactly what the heat block divides by to get that
derivative - and it would report zero however badly the run integrated. Read
off the state it is a measurement, and these tests are what say it measures
the right thing:

  * On a body with no reactions the residual sits at rounding.
  * On the coupled body - heated, cooled, reacting cell by cell, transporting
    material, changing its own conductivity - it also sits at rounding, which
    it does not do unless every source is accounted for. Reaction heat goes in
    through `add_cell_heat` rather than the `heat_source` port, and a ledger
    that missed it reported a reacting body as having made energy from nowhere.
  * Loosen the integrator by eight decades and the residual grows by three,
    while the answer does not move at all. That is the sentence this exists to
    be able to say.

Two defects were found by running this rather than reading it, and both are
pinned below. The Simpson quadrature behind `stored` was written with an odd
number of *intervals* - Simpson is derived on pairs of them - and was 0.8%
wrong on a capacity it should have integrated exactly. And `_atoms` caught a
`NameError` from a missing import in a bare `except` and reported it as "this
species has no elements", which reads as a statement about the chemistry and
was a statement about the source file.
"""

import math
import unittest

import g4blocks           # noqa: F401  (registers the block types)
import g4catalog
import g4compile
import g4domain
import g4gen
import g4molecule
import g4regions
import g4study

from test_thermomechanics import use
from test_qualify import cooled_wall


def ledger(study, where=("Wall",)):
    study.domains.append(g4study.Domain(
        capability="conservation", method="ledger", where=list(where),
        params={}, why="qualify"))
    return study


def wall(rtol=None, **kwargs):
    """The cooled plate, with a ledger on it, compiled and ready."""
    study, spec = cooled_wall(levels=(), steps=(), **kwargs)
    study.study_type = "transient"
    if rtol is not None:
        study.schedule["rtol"] = rtol
    ledger(study)
    plan = g4compile.compile_study(study, spec)
    if not plan.wired():
        raise AssertionError("; ".join(plan.problems + plan.unavailable))
    return plan


# ---------------------------------------------------------------------------
# 1. The quadrature the whole thing rests on
# ---------------------------------------------------------------------------

class StoredEnergyIsIntegratedExactly(unittest.TestCase):
    """`int C(T) dT`, where C is what the body's own cells report.

    Simpson is exact for anything up to a cubic, so a constant or linear heat
    capacity has to come back to the last bit. It did not: written with an odd
    interval count it was low by `1/(n+1)`, which is 0.8% at forty and looks
    exactly like a small physical effect nobody has explained.
    """

    def test_a_constant_capacity_integrates_exactly(self):
        got = g4domain.integrate_capacity(lambda T: 35.471, 300.0, 725.21)
        self.assertAlmostEqual(got, 35.471 * (725.21 - 300.0), places=9)

    def test_and_so_does_one_that_varies_with_temperature(self):
        got = g4domain.integrate_capacity(lambda T: 100.0 + 0.5 * T,
                                          300.0, 800.0)
        want = 100.0 * 500.0 + 0.25 * (800.0 ** 2 - 300.0 ** 2)
        self.assertAlmostEqual(got, want, places=6)

    def test_an_odd_interval_count_is_corrected_rather_than_used(self):
        """Simpson is derived on pairs, so the count is forced even."""
        for asked in (39, 40, 41):
            with self.subTest(intervals=asked):
                got = g4domain.integrate_capacity(lambda T: 7.0, 0.0, 10.0,
                                                  intervals=asked)
                self.assertAlmostEqual(got, 70.0, places=12)

    def test_no_span_is_no_heat(self):
        self.assertEqual(
            g4domain.integrate_capacity(lambda T: 7.0, 300.0, 300.0), 0.0)


# ---------------------------------------------------------------------------
# 2. A body that is only heated and cooled
# ---------------------------------------------------------------------------

class WhatCrossedInIsWhatIsHeld(unittest.TestCase):
    """The simplest case, and the one every other rests on."""

    @classmethod
    def setUpClass(cls):
        cls.result = wall().run()

    def test_the_residual_sits_at_rounding(self):
        worst = self.result.balances["model.energy_balance@Wall"]
        self.assertLess(worst, 1e-12)

    def test_and_what_crossed_is_reported_as_a_number_too(self):
        """Not only the residual: the joules themselves, so a reader can see
        what the balance was struck against rather than trusting a ratio."""
        crossed = self.result.final("model.energy_in@Wall")
        self.assertGreater(crossed, 0.0)
        self.assertTrue(math.isfinite(crossed))

    def test_it_reaches_the_run_result_as_a_declared_balance(self):
        """The catalog says which quantities are residuals; the run collects
        them without anything having to know their names."""
        self.assertTrue(g4catalog.QUANTITIES["energy_balance"].balance)
        self.assertIn("model.energy_balance@Wall", self.result.balances)

    def test_and_the_run_says_so_in_words(self):
        self.assertTrue(any("Conservation residuals reported" in message
                            for message in self.result.messages))


class ItMeasuresTheIntegrationAndNotAnIdentity(unittest.TestCase):
    """The claim that separates this from every local check in the app.

    If `stored` were computed from the derivative the residual would be zero
    by construction at every tolerance. It is computed from the state, so
    loosening the integrator has to show up - and the answer not moving while
    it does is the point: the peak temperature is right either way, and the
    accounting drifted by three orders of magnitude.
    """

    @classmethod
    def setUpClass(cls):
        cls.runs = {rtol: wall(rtol=rtol).run() for rtol in (1e-9, 1e-3, 1e-1)}

    def residual(self, rtol):
        return self.runs[rtol].balances["model.energy_balance@Wall"]

    def test_a_looser_integrator_leaves_a_larger_residual(self):
        self.assertLess(self.residual(1e-9), self.residual(1e-3))
        self.assertLess(self.residual(1e-3), self.residual(1e-1))

    def test_by_orders_of_magnitude_rather_than_a_little(self):
        self.assertGreater(self.residual(1e-1) / self.residual(1e-9), 100.0)

    def test_while_the_answer_itself_does_not_move(self):
        """Which is why a residual is worth having: nothing in the answer
        would have told you the accounting had drifted."""
        peaks = [r.final("model.temperature_max@Wall")
                 for r in self.runs.values()]
        self.assertLess(max(peaks) - min(peaks), 1e-3)


# ---------------------------------------------------------------------------
# 3. A body with everything running at once
# ---------------------------------------------------------------------------

class HeatReleasedInsideIsAccountedForToo(unittest.TestCase):
    """Reaction heat never crosses the boundary, and still has to balance.

    It goes in cell by cell through `add_cell_heat`, straight into the
    temperature derivative, rather than arriving on the `heat_source` port the
    heat method reads. A ledger that summed only what crossed the boundary
    reported this body as having produced energy from nowhere - a residual of
    1.06, which is to say the whole of it.
    """

    @classmethod
    def setUpClass(cls):
        import test_local_composition as lc
        study, spec = lc.combined_study(t_end=150.0, dt=50.0)
        ledger(study)
        plan = g4compile.compile_study(study, spec)
        if not plan.wired():
            raise AssertionError("; ".join(plan.problems + plan.unavailable))
        cls.plan = plan
        cls.result = plan.run()

    def test_the_coupled_body_still_closes(self):
        worst = self.result.balances["model.energy_balance@Wall"]
        self.assertLess(worst, 1e-10)

    def test_and_the_reaction_really_was_releasing_heat(self):
        """Otherwise the test above would pass by the term being zero."""
        released = self.result.final("model.reaction_heat@Wall")
        self.assertGreater(abs(released), 1.0)

    def test_every_other_residual_closes_beside_it(self):
        for signal, worst in self.result.balances.items():
            with self.subTest(signal=signal):
                self.assertLess(worst, 1e-10)


# ---------------------------------------------------------------------------
# 4. Atoms
# ---------------------------------------------------------------------------

def reacting_body(reaction, closed=True, t_end=200.0):
    """A small closed body running one stated reaction, cell by cell."""
    side, half = 0.05, 0.005
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Pot", "shape": "box", "mother": "World", "unit": "cm",
         "params": {"half_x": side * 50, "half_y": side * 50,
                    "half_z": half * 100},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Pot"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Water"), 0.9),
         (g4molecule.lookup("OH"), 0.1)], density=1.0)
    spec.regions["Pot"].temperature = 350.0
    spec.reactions = reaction
    spec.transients = ["H2O2"]

    study = g4study.Study("a pot with something happening in it")
    use(study, "heat", "stack_1d", ["Pot"], nodes=6, geometry="planar",
        length=2 * half, area=side * side, k=0.6)
    use(study, "species_field", "cell_inventory", ["Pot"])
    use(study, "chemistry", "cell_kinetics", ["Pot"])
    transport = {"diffusivity": 1e-9}
    if not closed:
        transport["right_boundary"] = "concentration"
        transport["right_concentration"] = "OH: 0.0"
    use(study, "species_field", "transport_1d", ["Pot"], **transport)
    study.loads.append(g4study.Applied(load="heat_load", value=20.0,
                                       where=["Pot"]))
    study.schedule.update(t_end=t_end, dt=20.0)
    ledger(study, where=["Pot"])
    plan = g4compile.compile_study(study, spec)
    if not plan.wired():
        raise AssertionError("; ".join(plan.problems + plan.unavailable))
    return plan


BALANCED = "OH + OH -> H2O2 ; k=5.5e3 dH=-210"


class AtomsAreNotCreatedOrDestroyed(unittest.TestCase):
    """The strongest invariant in the app, because it holds exactly.

    Reactions move atoms between molecules and never make them, so for each
    element the total in a closed body is invariant whatever the network does.
    Any drift at all is the integrator, the positivity handling, or a
    stoichiometry that does not balance - and the three are worth telling
    apart, which is what the class below is for.
    """

    @classmethod
    def setUpClass(cls):
        cls.plan = reacting_body(BALANCED)
        cls.result = cls.plan.run()

    def test_the_element_residual_is_at_rounding(self):
        worst = self.result.balances["model.species_balance@Pot"]
        self.assertLess(worst, 1e-12)

    def test_and_the_reaction_really_ran(self):
        """Otherwise a body where nothing happened would pass this."""
        left = self.result.final("model.moles.OH@Pot")
        started = self.result.series("model.moles.OH@Pot")[0]
        self.assertLess(left, 0.99 * started)

    def test_it_is_a_declared_residual_like_the_others(self):
        self.assertTrue(g4catalog.QUANTITIES["species_balance"].balance)


class WhenTheAtomsCannotBeCheckedItSaysWhy(unittest.TestCase):
    """A residual is only worth reporting where the invariant holds.

    Where the network itself does not balance, the number would be measuring
    the reaction as typed rather than the run that integrated it - two
    different findings that must not arrive as one number. So the species half
    is declined, and the reason is named precisely enough to act on.
    """

    def notes(self, plan):
        return [n for n in plan.notes if "conservation residual" in n]

    def test_a_body_with_nothing_in_it_says_that_and_not_the_others(self):
        """Three reasons, and the one that applies - a reader offered all
        three reads none of them."""
        study, spec = cooled_wall(levels=(), steps=())
        study.study_type = "transient"
        ledger(study)
        said = " ".join(self.notes(g4compile.compile_study(study, spec)))
        self.assertIn("nothing in it evolves", said)
        self.assertNotIn("surfaces is open", said)

    def test_an_unbalanced_network_is_named_element_by_element(self):
        import test_local_composition as lc
        study, spec = lc.combined_study(t_end=100.0, dt=50.0)
        ledger(study)
        plan = g4compile.compile_study(study, spec)
        said = " ".join(self.notes(plan))
        self.assertIn("does not balance", said)
        self.assertIn("C by -2 per event", said)
        self.assertIn("no residual on its atoms", said)

    def test_and_no_species_balance_is_published_for_it(self):
        import test_local_composition as lc
        study, spec = lc.combined_study(t_end=100.0, dt=50.0)
        ledger(study)
        result = g4compile.compile_study(study, spec).run()
        self.assertNotIn("model.species_balance@Wall", result.balances)
        self.assertIn("model.energy_balance@Wall", result.balances)

    def test_an_open_surface_declines_it_too(self):
        """Material really does cross, this has no term for it, and reporting
        the drift would be an alarm about the model doing what it was told."""
        plan = reacting_body(BALANCED, closed=False)
        said = " ".join(self.notes(plan))
        self.assertIn("one of its surfaces is open", said)
        self.assertIn("species_field.transport_1d", said)
        result = plan.run()
        self.assertNotIn("model.species_balance@Pot", result.balances)
        self.assertIn("model.energy_balance@Pot", result.balances)

    def test_a_species_with_no_elements_is_not_guessed_at(self):
        model = g4compile.compile_study(*self._abstract()).model
        coupled = [b for b in model.blocks.values()
                   if isinstance(b, g4domain.CoupledModel)][0]
        entry = [d for d in coupled.domains
                 if isinstance(d, g4domain.ConservationLedger)][0]
        self.assertIsNone(entry._elements(coupled, "Wall"))

    def _abstract(self):
        import test_local_composition as lc
        study, spec = lc.combined_study(t_end=100.0, dt=50.0)
        ledger(study)
        return study, spec


class ALedgerNeedsSomethingToAccountFor(unittest.TestCase):
    """A body with no heat method stored nothing, so there is nothing to
    balance against - refused when the study is compiled rather than
    publishing a residual of zero over zero."""

    def test_a_body_with_no_heat_method_is_refused(self):
        study, spec = cooled_wall(levels=(), steps=())
        study.study_type = "transient"
        study.domains = [d for d in study.domains if d.capability != "heat"]
        ledger(study)
        plan = g4compile.compile_study(study, spec)
        self.assertFalse(plan.wired())
        self.assertTrue(any("no heat method" in p
                            for p in plan.problems + plan.unavailable),
                        plan.problems + plan.unavailable)


class TheCatalogOffersIt(unittest.TestCase):
    """A capability the app cannot execute must not appear ready."""

    def test_it_is_declared_and_built(self):
        capability = g4catalog.capability("conservation")
        self.assertIsNotNone(capability)
        self.assertTrue(any(m.ready() for m in capability.methods))

    def test_and_its_outputs_are_the_ones_it_produces(self):
        capability = g4catalog.capability("conservation")
        produced = set()
        for method in capability.methods:
            produced.update(method.provides)
        self.assertLessEqual(set(capability.provides), produced)


if __name__ == "__main__":
    unittest.main(verbosity=2)
