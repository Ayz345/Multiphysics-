"""
Current on a body's own cells, and the heat it leaves where it went.

Stage 8's first pairing, and the one the stage notes marked Next: electrical
conduction coupled to heat. `joule_heating.resistive` gives a body one
resistance and so one current density, and its own limits say what that
cannot see - a hot spot, which is where nearly every Joule heating failure
starts. The part of a conductor that got hotter than the rest became more
resistive because it was hotter, and so got hotter still. That loop needs
temperature to vary inside the body, and a body with one temperature has
nowhere for it to happen.

`joule_heating.spatial_1d` solves the current on the heat method's own cells,
each at its own temperature. The checks here are closed forms wherever one
exists, because the feedback is the whole point and a feedback checked only
against itself is a feedback nobody has checked:

  * With a constant resistivity a busbar's heating is uniform and its
    temperature is a parabola. This scheme puts the cell values *exactly* on
    that parabola - summing the face fluxes gives the insulated-face
    temperature identically - so the electrical accounting is checked to the
    last bit rather than to a tolerance.

  * A metal under a stated current has a critical current. In a body thin
    enough to be one temperature the balance is `h A theta = I^2 R0 (1 +
    alpha theta)`, so `theta = I^2 R0 / (h A - alpha I^2 R0)`, and at
    `I^2 = h A / (alpha R0)` the denominator reaches zero and there is no
    steady state. The spatial model has to land on that to within the Biot
    number, and past it has to run away.

  * Under a stated voltage the same metal dissipates *less* as it warms, the
    balance is a quadratic with one positive root, and it always settles.

  * And then what one resistance cannot do: in a thick body with a real
    gradient, a current running along the conductor avoids the hot core, and
    a current crossing it concentrates its heat there.

One defect was found by running this. Past the critical current the
integrator followed the runaway faithfully to 4e30 K, which is not an answer
about copper. The run stops now with the sentence that is true - thermal
runaway, past where the linear law describes a metal - rather than a number.
"""

import math
import unittest

import g4blocks           # noqa: F401  (registers the block types)
import g4catalog
import g4compile
import g4domain
import g4elec             # noqa: F401  (registers the electrical domains)
import g4gen
import g4molecule
import g4regions
import g4study
import g4system

T_F = 300.0


def strap(thick, width, length, material="Cu", density=8.96):
    """A rectangular conductor, in the app's own geometry."""
    config = g4gen.default_config()
    config["volumes"] = [{"name": "Strap", "shape": "box", "mother": "World",
                          "unit": "m",
                          "params": {"half_x": width / 2, "half_y": length / 2,
                                     "half_z": thick / 2},
                          "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
                          "material": "G4_Cu", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Strap"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup(material), 1)], density=density)
    spec.regions["Strap"].temperature = T_F
    return spec


def study(spec, thick, area, conductor, nodes=6, k=390.0, rho0=1.7e-8,
          alpha=0.0, direction="along", drive="current", current=0.0,
          voltage=0.0, h=None, held=None, t_end=20000.0, method="spatial_1d",
          ledger=False):
    """One conductor, its heat method and its Joule method, ready to run."""
    heat = {"nodes": nodes, "geometry": "planar", "k": k, "length": thick,
            "area": area}
    if h is not None:
        heat["cooled_face"] = "back"
    if held is not None:
        heat["right_temperature"] = held
    s = g4study.Study("a conductor carrying current")
    s.goals = [g4study.Goal(quantity="temperature_max", where=["Strap"])]
    joule = {"resistivity": rho0, "alpha_resistivity": alpha,
             "reference_temperature": T_F}
    if method == "spatial_1d":
        joule.update(direction=direction, drive=drive, voltage=voltage,
                     conductor_length=conductor)
    else:
        joule.update(length=conductor, section_area=area * thick / conductor
                     if direction == "along" else area)
    s.domains = [
        g4study.Domain(capability="heat", method="stack_1d", where=["Strap"],
                       params=heat, why="the body"),
        g4study.Domain(capability="joule_heating", method=method,
                       where=["Strap"], params=joule, why="the current")]
    if ledger:
        s.domains.append(g4study.Domain(capability="conservation",
                                        method="ledger", where=["Strap"],
                                        params={}, why="the accounting"))
    s.open.append(g4study.Open(quantity="current", where="Strap", answer=current))
    if h is not None:
        s.open += [g4study.Open(quantity="htc", where="Strap", answer=h),
                   g4study.Open(quantity="coolant_temperature", where="Strap",
                                answer=T_F)]
    s.schedule.update(t_end=t_end, dt=t_end / 100, rtol=1e-8, atol=1e-6)
    return s


def run(spec, s):
    plan = g4compile.compile_study(s, spec)
    if not plan.wired():
        raise AssertionError("; ".join(plan.problems + plan.unavailable))
    return plan.run()


def cells(result, nodes):
    return [result.final(f"model:Strap:T{i + 1}") for i in range(nodes)]


# ---------------------------------------------------------------------------
# 1. The accounting, where it can be checked exactly
# ---------------------------------------------------------------------------

class TheElectricalAccountingIsExact(unittest.TestCase):
    """A copper busbar at constant resistivity, held at one face.

    Uniform heating, insulated on one side: a parabola whose peak is
    `T_held + q L^2 / 2k`. For a uniform source this finite-volume scheme puts
    the first cell on that value identically, so the check is to rounding.
    """

    THICK, WIDTH, LENGTH, CURRENT = 0.01, 0.05, 1.0, 3000.0

    @classmethod
    def setUpClass(cls):
        spec = strap(cls.THICK, cls.WIDTH, cls.LENGTH)
        s = study(spec, cls.THICK, cls.WIDTH * cls.LENGTH, cls.LENGTH,
                  nodes=5, current=cls.CURRENT, held=T_F, t_end=4000.0)
        cls.result = run(spec, s)
        section = cls.THICK * cls.WIDTH
        cls.resistance = 1.7e-8 * cls.LENGTH / section
        q = cls.CURRENT ** 2 * cls.resistance / (section * cls.LENGTH)
        cls.peak = T_F + q * cls.THICK ** 2 / (2 * 390.0)

    def test_the_heat_is_i_squared_r_exactly(self):
        dissipated = self.result.final("model.joule_heat@Strap")
        self.assertAlmostEqual(dissipated,
                               self.CURRENT ** 2 * self.resistance, places=9)

    def test_the_resistance_it_reports_is_the_conductor(self):
        self.assertAlmostEqual(self.result.final("model.resistance@Strap"),
                               self.resistance, places=15)

    def test_and_the_peak_is_the_parabola_to_rounding(self):
        self.assertAlmostEqual(max(cells(self.result, 5)), self.peak, places=9)

    def test_with_no_gradient_in_resistivity_the_current_is_shared_evenly(self):
        self.assertAlmostEqual(
            self.result.final("model.current_crowding@Strap"), 1.0, places=12)


# ---------------------------------------------------------------------------
# 2. The feedback, against its closed forms
# ---------------------------------------------------------------------------

THIN, WIDE, LONG = 0.002, 0.05, 0.5
H, ALPHA, RHO0 = 50.0, 0.0039, 1.7e-8
FACE = WIDE * LONG
R0 = RHO0 * LONG / (THIN * WIDE)
I_CRIT = math.sqrt(H * FACE / (ALPHA * R0))
BIOT = H * THIN / 390.0


def thin_strap(**kwargs):
    spec = strap(THIN, WIDE, LONG)
    return run(spec, study(spec, THIN, FACE, LONG, alpha=ALPHA, h=H, **kwargs))


class ACurrentDriveHasACriticalCurrent(unittest.TestCase):
    """`theta = I^2 R0 / (h A - alpha I^2 R0)`, and nothing past `I_c`.

    The strap is thin enough (Biot about 3e-4) to be one temperature to that
    order, so the lumped balance is the right reference and the difference
    from it is the body's own internal gradient - which is why the tolerance
    is written in Biot numbers rather than guessed.
    """

    def rise(self, fraction):
        current = fraction * I_CRIT
        result = thin_strap(current=current)
        return (result.final("model.temperature_max@Strap") - T_F,
                current * current * R0 / (H * FACE - ALPHA * current * current * R0))

    def test_at_half_the_critical_current(self):
        got, want = self.rise(0.5)
        self.assertLess(abs(got - want) / want, 10 * BIOT)

    def test_and_at_four_fifths_where_the_feedback_is_most_of_the_answer(self):
        """The rise is five times what it would be without the feedback."""
        got, want = self.rise(0.8)
        self.assertLess(abs(got - want) / want, 10 * BIOT)
        without = (0.8 * I_CRIT) ** 2 * R0 / (H * FACE)
        self.assertGreater(got, 2.5 * without)

    def test_past_it_there_is_no_steady_state_and_it_says_so(self):
        """Rather than following the runaway to a number like 4e30 K."""
        with self.assertRaises(g4system.SystemError) as caught:
            thin_strap(current=1.2 * I_CRIT)
        self.assertIn("thermal runaway", str(caught.exception))
        self.assertIn("voltage", str(caught.exception))


class AVoltageDriveAlwaysSettles(unittest.TestCase):
    """`alpha theta^2 + theta - V^2 / (R0 h A) = 0`, one positive root.

    The same metal, driven the other way. Under a stated voltage a warmer
    conductor draws less current and dissipates less, so the feedback is
    negative and there is no critical voltage at all.
    """

    def check(self, voltage):
        result = thin_strap(drive="voltage", voltage=voltage)
        got = result.final("model.temperature_max@Strap") - T_F
        b = voltage * voltage / (R0 * H * FACE)
        want = (-1.0 + math.sqrt(1.0 + 4.0 * ALPHA * b)) / (2.0 * ALPHA)
        self.assertLess(abs(got - want) / want, 10 * BIOT)
        return got

    def test_a_small_voltage(self):
        self.check(0.05)

    def test_and_one_that_would_be_past_critical_as_a_current(self):
        """0.2 V puts more power in cold than the critical current does, and
        still settles - which a current drive at the same power would not."""
        rise = self.check(0.2)
        self.assertGreater(0.2 ** 2 / R0, I_CRIT ** 2 * R0)
        self.assertTrue(math.isfinite(rise))


# ---------------------------------------------------------------------------
# 3. What one resistance cannot see
# ---------------------------------------------------------------------------

class WhatOneResistanceCannotSee(unittest.TestCase):
    """A thick, poorly conducting strap, with a real gradient through it.

    Low conductivity so the core runs well above the cooled face, and a
    strong temperature coefficient so the cells disagree about their
    resistivity. The two orientations then do opposite things, and neither is
    something a body with one temperature can do at all.
    """

    THICK, K, RHO, A = 0.02, 5.0, 1e-6, 0.004
    NODES = 10

    def run_with(self, direction, alpha, current):
        spec = strap(self.THICK, 0.05, 0.5)
        return run(spec, study(spec, self.THICK, 0.05 * 0.5, 0.5,
                               nodes=self.NODES, k=self.K, rho0=self.RHO,
                               alpha=alpha, direction=direction,
                               current=current, h=200.0, t_end=40000.0))

    def test_along_the_conductor_the_current_avoids_the_hot_core(self):
        """In parallel the current goes where the conductance is, which is
        where it is cold - so some cells carry more than their share."""
        hot = self.run_with("along", self.A, 600.0)
        even = self.run_with("along", 0.0, 600.0)
        self.assertGreater(hot.final("model.current_crowding@Strap"), 1.01)
        self.assertAlmostEqual(even.final("model.current_crowding@Strap"), 1.0,
                               places=9)

    def test_across_it_the_heat_goes_where_it_is_already_hot(self):
        """In series every cell carries the same current and the heat goes
        where the resistance is - where it is hot.

        Checked against `joule_heating.resistive` on the same body, same
        current, same temperature coefficient: that method evaluates one
        resistivity at the body's mean temperature and spreads the heat
        evenly, so it cannot see the hot side heating itself. A resistive
        ceramic, because a through-conducting heater is one - a metal slab
        that fat and that short has almost no resistance to cross.
        """
        def peak(method, alpha):
            spec = strap(0.02, 0.05, 0.5)
            return run(spec, study(spec, 0.02, 0.05 * 0.5, 0.02, nodes=10,
                                   k=1.0, rho0=1.0, alpha=alpha,
                                   direction="through", current=17.0,
                                   h=200.0, t_end=40000.0, method=method)
                       ).final("model.temperature_max@Strap") - T_F

        # With no temperature coefficient the two are the same physics.
        self.assertAlmostEqual(peak("spatial_1d", 0.0),
                               peak("resistive", 0.0), places=2)
        # With one, the spatial answer is hotter - the hot spot.
        spatial, lumped = peak("spatial_1d", 0.004), peak("resistive", 0.004)
        self.assertGreater(spatial, lumped + 10.0)


class InTheLumpedLimitItIsTheLumpedModel(unittest.TestCase):
    """With a uniform resistivity the two methods are the same physics.

    A model that could not reproduce the old one in the old one's own regime
    would be a different model rather than a more general one.
    """

    def test_the_same_current_dissipates_the_same_watts(self):
        spec = strap(0.01, 0.05, 1.0)
        spatial = run(spec, study(spec, 0.01, 0.05 * 1.0, 1.0, nodes=5,
                                  current=2000.0, held=T_F, t_end=4000.0))
        lumped_resistance = 1.7e-8 * 1.0 / (0.01 * 0.05)
        self.assertAlmostEqual(spatial.final("model.joule_heat@Strap"),
                               2000.0 ** 2 * lumped_resistance, places=9)


class TheLedgerCountsIt(unittest.TestCase):
    """Joule heat never crosses the boundary, and still has to balance.

    It goes into each cell through `add_cell_heat`, like reaction heat, and
    answers `released_power` so the conservation ledger can see it. A ledger
    that summed only the boundary would report the conductor as having made
    its own energy.
    """

    def test_a_heated_cooled_conductor_closes_its_energy(self):
        spec = strap(THIN, WIDE, LONG)
        result = run(spec, study(spec, THIN, FACE, LONG, alpha=ALPHA, h=H,
                                 current=0.6 * I_CRIT, ledger=True))
        self.assertLess(result.balances["model.energy_balance@Strap"], 1e-10)
        self.assertGreater(result.final("model.joule_heat@Strap"), 1.0)


# ---------------------------------------------------------------------------
# 4. What it refuses
# ---------------------------------------------------------------------------

class WhatItRefuses(unittest.TestCase):
    """Refused when the study is compiled, with what to do instead."""

    def problems(self, spec, s):
        plan = g4compile.compile_study(s, spec)
        return " ".join(plan.problems + plan.unavailable)

    def test_a_body_with_no_cells_to_put_the_heat_in(self):
        spec = strap(0.01, 0.05, 1.0)
        s = study(spec, 0.01, 0.05, 1.0, current=100.0, held=T_F)
        s.domains[0] = g4study.Domain(capability="heat", method="lumped",
                                      where=["Strap"], params={}, why="x")
        self.assertIn("solved as cells", self.problems(spec, s))

    def test_a_voltage_drive_with_no_voltage(self):
        spec = strap(0.01, 0.05, 1.0)
        s = study(spec, 0.01, 0.05, 1.0, drive="voltage", voltage=0.0,
                  held=T_F)
        self.assertIn("needs a voltage", self.problems(spec, s))

    def test_a_radial_current_from_the_axis_of_a_solid_rod(self):
        """Infinite current density on the axis, which is not a solvable
        circuit - it needs a bore for the current to enter through."""
        config = g4gen.default_config()
        config["volumes"] = [{"name": "Strap", "shape": "tube",
                              "mother": "World", "unit": "m",
                              "params": {"rmax": 0.01, "half_z": 0.5},
                              "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
                              "material": "G4_Cu", "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(config)
        spec.regions["Strap"].mixture = g4molecule.Mixture(
            [(g4molecule.lookup("Cu"), 1)], density=8.96)
        spec.regions["Strap"].temperature = T_F
        s = g4study.Study("rod")
        s.goals = [g4study.Goal(quantity="temperature_max", where=["Strap"])]
        s.domains = [
            g4study.Domain(capability="heat", method="stack_1d", where=["Strap"],
                           params={"nodes": 5, "geometry": "cylindrical",
                                   "k": 390.0, "right_temperature": T_F},
                           why="x"),
            g4study.Domain(capability="joule_heating", method="spatial_1d",
                           where=["Strap"],
                           params={"direction": "through",
                                   "resistivity": 1.7e-8}, why="x")]
        s.open.append(g4study.Open(quantity="current", where="Strap",
                                   answer=10.0))
        self.assertIn("bore", self.problems(spec, s))

    def test_a_direction_that_is_not_one(self):
        spec = strap(0.01, 0.05, 1.0)
        s = study(spec, 0.01, 0.05, 1.0, direction="sideways", held=T_F)
        self.assertIn("direction is", self.problems(spec, s))


class TheCatalogOffersIt(unittest.TestCase):

    def test_it_is_built_beside_the_lumped_method(self):
        capability = g4catalog.capability("joule_heating")
        methods = {m.id: m for m in capability.methods}
        self.assertTrue(methods["spatial_1d"].ready())
        self.assertTrue(methods["resistive"].ready())

    def test_its_new_quantities_know_what_they_are(self):
        self.assertTrue(g4catalog.QUANTITIES["joule_heat"].extensive)


if __name__ == "__main__":
    unittest.main(verbosity=2)
