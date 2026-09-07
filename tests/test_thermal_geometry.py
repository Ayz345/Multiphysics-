"""Stage 2 of the roadmap: a stack that knows what shape the body is.

`heat.stack_1d` solved an equivalent planar slab whatever the body was. A
pellet is not a slab: its outer cells hold hundreds of times the material of
its centre and conduct across a much larger face, so spreading power equally
per node and conducting equally between nodes gets both the profile and the
peak wrong. Preserving the body's total volume does not rescue that.

Each case below is checked against the closed-form steady solution for uniform
volumetric generation, which is a reference nobody in this project chose:

    slab       T(x) = T_s + q'''(L^2 - x^2) / 2k     insulated at x = 0
    cylinder   T(r) = T_s + q'''(R^2 - r^2) / 4k     solid, surface at T_s
    sphere     T(r) = T_s + q'''(R^2 - r^2) / 6k

and two things are asked of every one of them: that the power leaving the
surface equals the power put in, exactly, at any mesh; and that refining the
mesh converges on the analytical profile at second order. Conservation is
what the discretisation guarantees; convergence is what says it is
discretising the right equation.

Temperature-dependent conductivity has its own reference. Under the Kirchhoff
transform the steady slab satisfies

    integral of k(T) dT from T_s to T_centre = q''' L^2 / 2

which for k = a + bT is a quadratic that can be solved outright.
"""

import math
import unittest

import g4blocks           # noqa: F401  (registers the block types)
import g4system


def steady(bar_params, power, surface, settle=6.0):
    """Run one stack to steady state and hand back its nodes and the block.

    The steady profile does not depend on rho or cp - they set how long it
    takes to get there and nothing else - so the clock is a fixed multiple of
    the body's own diffusion time rather than a number written in by hand.
    The properties themselves stay physical: driving them to one makes the
    fastest cell mode a nanosecond while the run is still milliseconds long,
    and the integrator spends its whole substep budget on a profile that
    settled almost immediately.
    """
    model = g4system.System("stack")
    params = dict(bar_params)
    params.setdefault("T0", surface)
    params.setdefault("left_bc", "insulated")
    params.setdefault("right_bc", "fixed")
    params.setdefault("distribute_heat", True)
    params.setdefault("rho", 10400.0)
    params.setdefault("cp", 300.0)
    bar = g4system.make_block("thermal_bar", "P", params)
    model.add(bar)
    model.add(g4system.make_block("const", "P_in", {"value": power}))
    model.add(g4system.make_block("const", "T_s", {"value": surface}))
    model.connect("P_in", "out", "P", "q_in")
    model.connect("T_s", "out", "P", "T_right")
    diffusivity = params["k"] / (params["rho"] * params["cp"])
    t_end = settle * params["length"] ** 2 / diffusivity
    # Three orders below the discretisation error being measured, which runs
    # from about 10 K on the coarsest mesh to 0.05 K on the finest. Tighter
    # than that only buys substeps: at atol 1e-6 the slab took 58 000 of them
    # to resolve the seventh decimal of a 3000 K rise.
    model.solver.update(dict(t_end=t_end, dt=t_end / 4, integrator="ros2",
                             rtol=1e-9, atol=1e-4))
    result = model.run()
    nodes = [result.final(f"P:T{i + 1}")
             for i in range(int(params["n_nodes"]))]
    return nodes, bar, result


class UniformGenerationHasAKnownProfile(unittest.TestCase):
    """Each shape against its own closed form, and against refinement."""

    K = 3.0
    SURFACE = 600.0
    POWER = 100.0

    def case(self, shape, size, nodes):
        params = {"n_nodes": nodes, "length": size, "geometry": shape,
                  "r_inner": 0.0, "k": self.K}
        if shape == "cylindrical":
            params["length_z"] = 0.01
        if shape == "planar":
            params["area"] = 1e-4
        return params

    def volume(self, shape, size):
        if shape == "planar":
            return 1e-4 * size
        if shape == "cylindrical":
            return math.pi * size * size * 0.01
        return 4.0 / 3.0 * math.pi * size ** 3

    def exact(self, shape, size, depth):
        """The analytical temperature at a depth, for uniform generation."""
        divisor = {"planar": 2.0, "cylindrical": 4.0, "spherical": 6.0}[shape]
        density = self.POWER / self.volume(shape, size)
        return self.SURFACE + density * (size * size - depth * depth) / (
            divisor * self.K)

    def errors(self, shape, size, counts):
        found = []
        for count in counts:
            nodes, bar, result = steady(self.case(shape, size, count),
                                        self.POWER, self.SURFACE)
            want = [self.exact(shape, size, c) for c in bar._centres]
            found.append((max(abs(a - b) for a, b in zip(nodes, want)),
                          result.final("P.q_right")))
        return found

    def test_every_shape_lands_on_its_analytical_profile(self):
        for shape, size in (("planar", 0.01), ("cylindrical", 0.005),
                            ("spherical", 0.005)):
            with self.subTest(shape=shape):
                nodes, bar, _r = steady(self.case(shape, size, 60),
                                        self.POWER, self.SURFACE)
                want = [self.exact(shape, size, c) for c in bar._centres]
                rise = want[0] - self.SURFACE
                worst = max(abs(a - b) for a, b in zip(nodes, want))
                self.assertGreater(rise, 50.0, "the case must have a gradient")
                self.assertLess(worst / rise, 5e-3)

    def test_the_power_leaving_approaches_the_power_going_in(self):
        """At steady state the surface must carry all of it, at any mesh.

        Approached rather than exact, and the difference is physics: the run
        stops after six diffusion times, so a little power is still going into
        storage. The exactly-conserved statement is the balance below, which
        holds at every instant and needs no integrator at all.
        """
        for shape, size in (("planar", 0.01), ("cylindrical", 0.005),
                            ("spherical", 0.005)):
            for count in (3, 7, 40):
                with self.subTest(shape=shape, nodes=count):
                    _n, _b, result = steady(self.case(shape, size, count),
                                            self.POWER, self.SURFACE)
                    leaving = result.final("P.q_right")
                    self.assertLess(abs(leaving - self.POWER) / self.POWER, 1e-5)

    def test_stored_energy_rises_at_exactly_what_is_left_over(self):
        """The conservation statement that is exact, at any state and mesh.

        Sum the heat capacity of every cell times how fast it is changing, and
        it must equal the power going in minus the power coming out - not
        approximately, and not only at steady state. Checked on a deliberately
        lopsided profile so no symmetry can make it true by accident.
        """
        for shape, size in (("planar", 0.01), ("cylindrical", 0.005),
                            ("spherical", 0.005)):
            for count in (3, 12, 41):
                with self.subTest(shape=shape, nodes=count):
                    params = dict(self.case(shape, size, count),
                                  rho=10400.0, cp=300.0, left_bc="insulated",
                                  right_bc="fixed", distribute_heat=True)
                    bar = g4system.make_block("thermal_bar", "P", params)
                    bar.configure()
                    state = [self.SURFACE + 40.0 * i + 7.0 * (i % 3)
                             for i in range(count)]
                    inputs = {"q_in": self.POWER, "T_left": self.SURFACE,
                              "T_right": self.SURFACE}
                    rates = bar.derivatives(0.0, state, inputs)
                    stored = math.fsum(c * d for c, d in
                                       zip(bar._cell_c, rates))
                    out = bar.outputs(0.0, state, inputs)
                    net = self.POWER - out["q_right"] - out["q_left"]
                    self.assertLess(abs(stored - net) / max(abs(net), 1.0), 1e-12)

    def test_halving_the_cell_quarters_the_error(self):
        """Second order, which says it is discretising the right equation."""
        for shape, size in (("planar", 0.01), ("cylindrical", 0.005),
                            ("spherical", 0.005)):
            with self.subTest(shape=shape):
                found = self.errors(shape, size, (10, 20, 40))
                worst = [e for e, _q in found]
                for coarse, fine in zip(worst, worst[1:]):
                    self.assertGreater(coarse / fine, 3.4)
                    self.assertLess(coarse / fine, 4.6)

    def test_a_pellet_is_not_a_slab(self):
        """The whole reason for the shape: the same body, two answers."""
        size, count = 0.005, 30
        curved, bar, _r = steady(self.case("cylindrical", size, count),
                                 self.POWER, self.SURFACE)
        # A planar stack of the same thickness and the same total volume.
        flat_params = self.case("planar", size, count)
        flat_params["area"] = self.volume("cylindrical", size) / size
        flat, _b, _r2 = steady(flat_params, self.POWER, self.SURFACE)
        # Same material, same power, same thickness - and the centre of the
        # pellet is far cooler, because most of its heat is generated near the
        # rim where it has a short path out.
        self.assertGreater(flat[0] - self.SURFACE,
                           1.9 * (curved[0] - self.SURFACE))


class PowerIsSpreadByVolume(unittest.TestCase):

    def test_a_pellet_heats_its_outer_cells_hardest(self):
        """Equal shares per node would cook the centreline cell."""
        bar = g4system.make_block("thermal_bar", "P", {
            "n_nodes": 4, "length": 0.005, "geometry": "cylindrical",
            "length_z": 0.01, "k": 3.0})
        bar.configure()
        share = bar.heating({"q_in": 100.0})
        self.assertAlmostEqual(math.fsum(share), 100.0, places=9)
        self.assertLess(share[0], share[-1] / 5.0)
        # Each cell's share is its share of the volume, which is what a
        # uniform volumetric source means.
        total = math.fsum(bar._volumes)
        for got, volume in zip(share, bar._volumes):
            self.assertAlmostEqual(got, 100.0 * volume / total, places=9)

    def test_a_slab_still_shares_equally(self):
        bar = g4system.make_block("thermal_bar", "P", {
            "n_nodes": 5, "length": 0.02, "geometry": "planar", "area": 1e-4})
        bar.configure()
        self.assertEqual([round(v, 9) for v in bar.heating({"q_in": 100.0})],
                         [20.0] * 5)

    def test_undistributed_heat_still_lands_on_the_first_cell(self):
        bar = g4system.make_block("thermal_bar", "P", {
            "n_nodes": 4, "length": 0.02, "geometry": "planar",
            "distribute_heat": False})
        bar.configure()
        self.assertEqual(bar.heating({"q_in": 8.0}), [8.0, 0.0, 0.0, 0.0])


class ConductivityThatFollowsTemperature(unittest.TestCase):
    """Checked by the Kirchhoff transform, which turns it back into arithmetic."""

    A, B = 2.0, 0.004          # k(T) = A + B*T
    SURFACE, POWER, LENGTH, AREA = 600.0, 100.0, 0.01, 1e-4

    def centre_from_kirchhoff(self):
        """Solve a*(T-Ts) + b*(T^2-Ts^2)/2 = q'''L^2/2 for the centre."""
        density = self.POWER / (self.AREA * self.LENGTH)
        target = density * self.LENGTH ** 2 / 2.0
        # (b/2)T^2 + aT - (a*Ts + b*Ts^2/2 + target) = 0
        c = -(self.A * self.SURFACE + self.B * self.SURFACE ** 2 / 2.0 + target)
        a2, b2 = self.B / 2.0, self.A
        return (-b2 + math.sqrt(b2 * b2 - 4 * a2 * c)) / (2 * a2)

    def slab(self, expression, nodes=200, k=None):
        params = {"n_nodes": nodes, "length": self.LENGTH, "geometry": "planar",
                  "area": self.AREA, "k": k if k is not None else self.A,
                  "k_of_T": expression}
        return steady(params, self.POWER, self.SURFACE, settle=25.0)

    def test_the_centre_matches_the_kirchhoff_solution(self):
        nodes, _bar, result = self.slab(f"{self.A} + {self.B} * T", nodes=80)
        want = self.centre_from_kirchhoff()
        self.assertGreater(want - self.SURFACE, 50.0)
        self.assertLess(abs(nodes[0] - want) / (want - self.SURFACE), 2e-3)
        self.assertAlmostEqual(result.final("P.q_right"), self.POWER, places=6)

    def test_a_constant_expression_reproduces_the_constant(self):
        """The new path must not move an answer that has not changed."""
        varying, _b, _r = self.slab("7.0", nodes=30, k=7.0)
        constant, _b2, _r2 = self.slab("", nodes=30, k=7.0)
        for a, b in zip(varying, constant):
            self.assertAlmostEqual(a, b, places=9)

    def test_conductivity_rising_with_temperature_flattens_the_profile(self):
        hotter, _b, _r = self.slab(f"{self.A} + {self.B} * T", nodes=60)
        fixed, _b2, _r2 = self.slab("", nodes=60, k=self.A)
        self.assertLess(hotter[0], fixed[0])

    def test_a_conductivity_that_goes_nonpositive_is_refused(self):
        with self.assertRaises(g4system.SystemError) as caught:
            self.slab("10.0 - 0.02 * T", nodes=10)
        self.assertIn("finite and positive", str(caught.exception))


class ATubeIsNotAPellet(unittest.TestCase):
    """A hollow shell, where the inner radius is the thing that differs."""

    def test_a_thin_shell_approaches_the_slab_it_almost_is(self):
        thickness, k, power, surface = 0.001, 3.0, 100.0, 600.0
        height = 0.01
        for inner in (0.05, 0.5):
            with self.subTest(inner=inner):
                shell = {"n_nodes": 60, "length": thickness,
                         "geometry": "cylindrical", "r_inner": inner,
                         "length_z": height, "k": k}
                nodes, bar, result = steady(shell, power, surface)
                volume = math.pi * ((inner + thickness) ** 2 - inner ** 2) * height
                density = power / volume
                flat = surface + density * thickness ** 2 / (2 * k)
                self.assertLess(abs(result.final("P.q_right") - power) / power,
                                1e-5)
                # The thicker the shell is relative to its radius, the further
                # from a slab it sits; at 1 mm on 500 mm they nearly coincide.
                gap = abs(nodes[0] - flat) / (flat - surface)
                self.assertLess(gap, 0.02 if inner > 0.4 else 0.2)

    def test_a_curved_stack_needs_a_radius(self):
        """A zero thickness is refused by the parameter, before configure."""
        with self.assertRaises(ValueError):
            g4system.make_block("thermal_bar", "P", {
                "n_nodes": 4, "length": 0.0, "geometry": "spherical"})


class AProfileHasAHistory(unittest.TestCase):
    """Computing a field and storing only its average loses the question.

    "Where did the maximum occur", "how much of it was over the limit", "how
    long was it too hot" are the three things a profile exists to answer, and
    none of them survives being reduced to one number per step.
    """

    def heated(self, nodes=12):
        params = {"n_nodes": nodes, "length": 0.01, "geometry": "planar",
                  "area": 1e-4, "k": 3.0}
        return steady(params, 100.0, 600.0)

    def model_with_a_stack(self):
        import g4compile
        import g4gen
        import g4molecule
        import g4regions
        import g4study
        config = g4gen.default_config()
        config["volumes"] = [{
            "name": "Wall", "shape": "box", "mother": "World", "unit": "m",
            "params": {"half_x": 0.05, "half_y": 0.25, "half_z": 0.25},
            "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
            "material": "G4_Fe", "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(config)
        spec.regions["Wall"].mixture = g4molecule.Mixture(
            [(g4molecule.lookup("Fe"), 1)], density=7.85)
        spec.regions["Wall"].temperature = 300.0
        study = g4study.Study("Heated wall")
        study.domains.append(g4study.Domain(
            "heat", "stack_1d", where=["Wall"],
            params={"right_temperature": 300.0, "nodes": 12}))
        study.goals = [g4study.Goal(quantity="temperature", where=["Wall"])]
        study.open.append(g4study.Open(quantity="heat_source", where="Wall",
                                       answer=8000.0))
        study.schedule.update(t_end=20000.0, dt=1000.0, integrator="ros2")
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)
        return plan.run()

    def test_the_whole_profile_is_kept_at_every_step(self):
        result = self.model_with_a_stack()
        series = result.field_series("model.temperature@Wall")
        self.assertEqual(len(series), len(result.t))
        self.assertEqual(len(series[0][1].values), 12)

    def test_it_says_where_and_when_the_maximum_was(self):
        result = self.model_with_a_stack()
        when, where, value = result.hottest("model.temperature@Wall")
        series = result.field_series("model.temperature@Wall")
        # Heated throughout and cooled at the far face, so the hot end is the
        # insulated one.
        self.assertLess(where, 0.1)
        self.assertAlmostEqual(value, max(max(f.values) for _t, f in series),
                               places=12)
        # This one settles onto a plateau and sits there, so the answer is the
        # first time it got that hot rather than the last time it still was.
        self.assertIn(when, [t for t, _f in series])
        self.assertGreater(when, series[0][0])

    def test_it_says_how_much_of_the_body_is_over_a_limit(self):
        result = self.model_with_a_stack()
        final = result.field_series("model.temperature@Wall")[-1][1]
        low, high = min(final.values), max(final.values)
        self.assertEqual(result.fraction_above("model.temperature@Wall", high + 1), 0.0)
        self.assertEqual(result.fraction_above("model.temperature@Wall", low - 1), 1.0)
        middle = result.fraction_above("model.temperature@Wall", (low + high) / 2)
        self.assertGreater(middle, 0.0)
        self.assertLess(middle, 1.0)

    def test_it_says_how_long_it_stood_over_a_limit(self):
        result = self.model_with_a_stack()
        final = result.field_series("model.temperature@Wall")[-1][1]
        never = result.time_above("model.temperature@Wall", max(final.values) + 100)
        always = result.time_above("model.temperature@Wall", 0.0)
        self.assertEqual(never, 0.0)
        self.assertAlmostEqual(always, result.t[-1] - result.t[0], places=6)
        part = result.time_above("model.temperature@Wall",
                                 (min(final.values) + max(final.values)) / 2)
        self.assertGreater(part, 0.0)
        self.assertLessEqual(part, always)

    def test_asking_for_a_field_nothing_recorded_says_what_there_is(self):
        result = self.model_with_a_stack()
        with self.assertRaises(KeyError) as caught:
            result.field_series("model.temperature@Nowhere")
        self.assertIn("temperature@Wall", str(caught.exception))


class SpatialDepositionReachesTheCells(unittest.TestCase):
    """The roadmap's first-priority pairing: deposition to local temperature.

    An engine that knows where its power landed used to have that averaged
    away on the way into the thermal model, because all a body could be told
    was one number. The stack now reads the distribution behind that number
    and heats each cell with its own share.

    Both cases below carry exactly the same total power, so the only thing
    that differs is where it went.
    """

    CELLS, POWER, SURFACE = 8, 8000.0, 300.0

    def midpoints(self):
        return [(i + 0.5) / self.CELLS for i in range(self.CELLS)]

    def peaked(self):
        """A shape summing to exactly POWER, concentrated at the near face."""
        raw = [1.0 + 6.0 * math.exp(-20.0 * x) for x in self.midpoints()]
        scale = self.POWER / math.fsum(raw)
        return f"{scale} * (1 + 6 * exp(-20 * x))"

    def heated(self, params):
        import g4compile
        import g4gen
        import g4molecule
        import g4regions
        import g4study
        config = g4gen.default_config()
        config["volumes"] = [{
            "name": "Fuel", "shape": "box", "mother": "World", "unit": "m",
            "params": {"half_x": 0.05, "half_y": 0.25, "half_z": 0.25},
            "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
            "material": "G4_Fe", "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(config)
        spec.regions["Fuel"].mixture = g4molecule.Mixture(
            [(g4molecule.lookup("Fe"), 1)], density=7.85)
        spec.regions["Fuel"].temperature = self.SURFACE
        study = g4study.Study("Spatial deposition into a stack")
        study.domains.append(g4study.Domain(
            "heat", "stack_1d", where=["Fuel"],
            params={"right_temperature": self.SURFACE, "nodes": self.CELLS}))
        study.goals = [g4study.Goal(quantity="temperature", where=["Fuel"])]
        study.engine_uses = [g4study.EngineUse(
            "openmc", usage="per_step", produces=["heat_source"],
            params=dict(params, needs=[]))]
        study.schedule.update(t_end=20000.0, dt=2000.0, integrator="ros2")
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)
        result = plan.run()
        block = next(iter(plan.engines.values()))
        nodes = [result.final(f"model:Fuel:T{i + 1}")
                 for i in range(self.CELLS)]
        return nodes, result.final(block.name + ".heat_source@Fuel")

    def test_where_the_power_landed_changes_the_profile(self):
        flat, flat_power = self.heated(
            {"formulas": {"heat_source": str(self.POWER)}})
        peak, peak_power = self.heated(
            {"cells": self.CELLS,
             "shapes": {"heat_source": [self.peaked(), "total"]}})
        # Same watts, so nothing below is a power difference in disguise.
        self.assertAlmostEqual(flat_power, self.POWER, places=6)
        self.assertAlmostEqual(peak_power, self.POWER, places=6)
        # Heat dumped near the insulated face has further to travel, so that
        # face runs hotter and the gradient across the body is steeper.
        self.assertGreater(peak[0], flat[0] + 1.0)
        self.assertGreater(peak[0] - peak[-1], flat[0] - flat[-1] + 1.0)

    def test_a_uniform_shape_is_the_same_answer_as_no_shape(self):
        """The field path must not move an answer that has not changed."""
        flat, _p = self.heated({"formulas": {"heat_source": str(self.POWER)}})
        spread, _q = self.heated(
            {"cells": self.CELLS,
             "shapes": {"heat_source": [f"{self.POWER / self.CELLS}", "total"]}})
        for a, b in zip(flat, spread):
            self.assertAlmostEqual(a, b, places=6)

    def test_a_coarser_engine_mesh_still_delivers_every_watt(self):
        """Three engine cells into eight stack cells, conservatively."""
        raw = [1.0 + 6.0 * math.exp(-20.0 * ((i + 0.5) / 3)) for i in range(3)]
        scale = self.POWER / math.fsum(raw)
        nodes, power = self.heated(
            {"cells": 3,
             "shapes": {"heat_source": [f"{scale} * (1 + 6 * exp(-20 * x))",
                                        "total"]}})
        self.assertAlmostEqual(power, self.POWER, places=6)
        self.assertGreater(nodes[0], nodes[-1])


class AFuelRodIsThreeResistancesInSeries(unittest.TestCase):
    """Contacts, checked against the formula every fuel-rod textbook prints.

    A pellet, a gas gap and a cladding tube. Each resistance has its own
    closed form and they add:

        T_centre = T_surface + Q/(4*pi*k_f*H)          the pellet
                             + Q/(h*2*pi*R1*H)         the gap
                             + Q*ln(R2/R1)/(2*pi*k_c*H)  the clad

    Nothing states which face of either body the contact touches: the two are
    nested, so the geometry settles it - the pellet's outer surface is the
    clad's inner one. That is the whole point of the automatic case.

    Conductivity is pinned with `k_of_T` rather than left to the material
    table, because the block otherwise evaluates it once at the body's initial
    temperature and the comparison would be against a k neither side agreed
    on. Pinning it is what makes this a test of the contact rather than of the
    property data.
    """

    R1, R2, H = 0.0041, 0.0048, 0.0126        # m
    POWER, SURFACE = 250.0, 600.0
    K_FUEL, K_CLAD = 3.0, 20.0

    def rod(self, nodes=20, gap=6000.0, other_gap=0.0):
        import g4compile
        import g4gen
        import g4molecule
        import g4regions
        import g4study
        config = g4gen.default_config()
        config["volumes"] = [
            {"name": "Fuel", "shape": "tube", "mother": "World", "unit": "m",
             "params": {"rmin": 0.0, "rmax": self.R1, "half_z": self.H / 2},
             "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
             "material": "G4_WATER", "sensitive": True},
            {"name": "Clad", "shape": "tube", "mother": "World", "unit": "m",
             "params": {"rmin": self.R1, "rmax": self.R2, "half_z": self.H / 2},
             "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
             "material": "G4_WATER", "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(config)
        spec.regions["Fuel"].mixture = g4molecule.Mixture(
            [(g4molecule.lookup("UO2"), 1)], density=10.4)
        spec.regions["Clad"].mixture = g4molecule.Mixture(
            [(g4molecule.lookup("Zr"), 1)], density=6.5)
        for region in spec.regions.values():
            region.temperature = self.SURFACE
        study = g4study.Study("Fuel rod")
        study.domains = [
            g4study.Domain("heat", "stack_1d", where=["Fuel"],
                           params={"nodes": nodes, "gap_conductance": gap,
                                   "k_of_T": str(self.K_FUEL)}),
            g4study.Domain("heat", "stack_1d", where=["Clad"],
                           params={"nodes": nodes, "right_temperature": self.SURFACE,
                                   "gap_conductance": other_gap,
                                   "k_of_T": str(self.K_CLAD)})]
        study.goals = [g4study.Goal(quantity="temperature", where=["Fuel"])]
        study.open.append(g4study.Open(quantity="heat_source", where="Fuel",
                                       answer=self.POWER))
        study.open.append(g4study.Open(quantity="heat_source", where="Clad",
                                       answer=0.0))
        study.schedule.update(t_end=600.0, dt=60.0, integrator="ros2",
                              rtol=1e-9, atol=1e-5)
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)
        result = plan.run()
        fuel = [result.final(f"model:Fuel:T{i + 1}") for i in range(nodes)]
        clad = [result.final(f"model:Clad:T{i + 1}") for i in range(nodes)]
        return fuel, clad, result

    def expected_centre(self, gap=6000.0):
        pellet = self.POWER / (4 * math.pi * self.K_FUEL * self.H)
        across = (self.POWER / (gap * 2 * math.pi * self.R1 * self.H)
                  if gap > 0 else 0.0)
        clad = (self.POWER * math.log(self.R2 / self.R1) /
                (2 * math.pi * self.K_CLAD * self.H))
        return self.SURFACE + pellet + across + clad

    def test_the_centreline_matches_the_series_resistance(self):
        fuel, _clad, _r = self.rod()
        want = self.expected_centre()
        rise = want - self.SURFACE
        self.assertGreater(rise, 500.0)
        self.assertLess(abs(fuel[0] - want) / rise, 5e-3)

    def test_refining_both_bodies_closes_on_it(self):
        want = self.expected_centre()
        errors = []
        for nodes in (10, 20, 40):
            fuel, _c, _r = self.rod(nodes=nodes)
            errors.append(abs(fuel[0] - want))
        self.assertTrue(all(b < a for a, b in zip(errors, errors[1:])), errors)

    def test_nothing_had_to_say_which_faces_touch(self):
        """Nested bodies: the shared radius names both faces at once."""
        fuel, clad, _r = self.rod()
        # Heat flows outward, so the pellet is hotter than the clad throughout
        # and each body is hottest at the face nearer the centreline.
        self.assertGreater(fuel[0], fuel[-1])
        self.assertGreater(clad[0], clad[-1])
        self.assertGreater(fuel[-1], clad[0])

    def test_the_gap_is_the_step_it_is_supposed_to_be(self):
        """Halving the conductance doubles the temperature step across it."""
        loose, _c1, _r1 = self.rod(gap=3000.0)
        tight, _c2, _r2 = self.rod(gap=12000.0)
        self.assertAlmostEqual(
            (loose[0] - self.expected_centre(3000.0)) -
            (tight[0] - self.expected_centre(12000.0)), 0.0, delta=1.0)
        # And the raw centres differ by exactly the gap terms.
        predicted = (self.POWER / (3000.0 * 2 * math.pi * self.R1 * self.H) -
                     self.POWER / (12000.0 * 2 * math.pi * self.R1 * self.H))
        self.assertAlmostEqual(loose[0] - tight[0], predicted, delta=1.0)

    def test_a_perfect_contact_has_no_step(self):
        perfect, clad, _r = self.rod(gap=0.0)
        self.assertLess(abs(perfect[0] - self.expected_centre(0.0)) /
                        (self.expected_centre(0.0) - self.SURFACE), 5e-3)
        # Without a gap the two faces are as close as the meshes allow. What
        # is left between the nodes is the half cell either side of the
        # interface, which is real conduction and not a contact step - so it
        # is compared against the gapped case rather than against zero.
        gapped, gapped_clad, _r2 = self.rod(gap=6000.0)
        self.assertLess(perfect[-1] - clad[0],
                        0.4 * (gapped[-1] - gapped_clad[0]))

    def test_two_bodies_disagreeing_about_the_gap_is_refused(self):
        """One interface has one conductance; there is no way to pick."""
        import g4compile
        import g4study
        with self.assertRaises(Exception) as caught:
            self.rod(gap=6000.0, other_gap=9000.0)
        message = str(caught.exception)
        self.assertIn("one conductance", message)
        self.assertIn("6000", message)
        self.assertIn("9000", message)

    def test_the_same_value_on_both_sides_is_fine(self):
        fuel, _c, _r = self.rod(gap=6000.0, other_gap=6000.0)
        self.assertLess(abs(fuel[0] - self.expected_centre(6000.0)) /
                        (self.expected_centre(6000.0) - self.SURFACE), 5e-3)

    def test_all_the_power_still_leaves_the_outer_surface(self):
        _f, _c, result = self.rod()
        self.assertLess(
            abs(result.final("model.face_power@Clad") - self.POWER) / self.POWER,
            2e-3)


class SpecificHeatVariesWithTemperature(unittest.TestCase):
    """The last property that was still one number for the whole body.

    Conductivity has been cell-local for a while. Heat capacity was not, and
    a constant one chosen somewhere in the range gets the pace of a transient
    wrong even where it gets the steady answer right - a solid's specific heat
    commonly rises by a third between room and operating temperature, so the
    body takes about a third longer to get there than the constant says.

    The reference is the enthalpy integral, which needs no discretisation to
    state: an insulated body absorbing q for a time t satisfies

        rho * V * integral(cp(T) dT, T0 to T) = q * t

    and for cp = a + b*(T - T0) that inverts in closed form.
    """

    RHO, CP, AREA, LENGTH = 8000.0, 500.0, 1e-4, 0.02
    POWER, SECONDS = 50.0, 20.0

    def bar(self, **extra):
        settings = {"n_nodes": 6, "length": self.LENGTH, "geometry": "planar",
                    "area": self.AREA, "k": 20.0, "rho": self.RHO,
                    "cp": self.CP, "T0": 300.0,
                    "left_bc": "insulated", "right_bc": "insulated"}
        settings.update(extra)
        made = g4system.make_block("thermal_bar", "B", settings)
        made.configure()
        return made

    def heat(self, bar, step=0.002):
        u = {"q_in": self.POWER, "T_left": 0.0, "T_right": 0.0,
             "q_left": 0.0, "q_right": 0.0}
        y = bar.initial_state()
        for _ in range(int(self.SECONDS / step)):
            rates = bar.derivatives(0.0, y, u)
            y = [v + step * r for v, r in zip(y, rates)]
        return math.fsum(y) / len(y)

    def mass(self):
        return self.RHO * self.AREA * self.LENGTH

    def test_a_constant_specific_heat_is_unchanged(self):
        expected = 300.0 + self.POWER * self.SECONDS / (self.mass() * self.CP)
        self.assertAlmostEqual(self.heat(self.bar()), expected, places=6)

    def test_a_rising_specific_heat_matches_the_enthalpy_integral(self):
        slope = 0.5
        rise = self.POWER * self.SECONDS / self.mass()
        # a*dT + b/2*dT^2 = q*t/(rho*V), solved for dT.
        expected = 300.0 + ((-self.CP + math.sqrt(self.CP ** 2 + 2 * slope * rise))
                            / slope)
        got = self.heat(self.bar(
            cp_of_T=f"{self.CP} + {slope} * (T - 300.0)"))
        self.assertLess(abs(got - expected), 1e-3,
                        f"{got} against {expected}")
        # And it is slower than the constant, which is the point of having it.
        self.assertLess(got, self.heat(self.bar()) - 5.0)

    def test_the_capacity_is_each_cell_s_own(self):
        bar = self.bar(cp_of_T="500.0 + 0.5 * (T - 300.0)")
        capacities = bar.capacity_at([300.0, 500.0, 700.0, 900.0, 1100.0, 1300.0])
        for held, capacity in zip([300.0, 500.0, 700.0, 900.0, 1100.0, 1300.0],
                                  capacities):
            want = self.RHO * (500.0 + 0.5 * (held - 300.0)) *                 self.AREA * self.LENGTH / 6.0
            self.assertAlmostEqual(capacity, want, places=9)

    def test_a_specific_heat_that_goes_negative_is_refused(self):
        bar = self.bar(cp_of_T="500.0 - 1.0 * (T - 300.0)")
        with self.assertRaises(g4system.SystemError) as caught:
            bar.capacity_at([300.0, 900.0, 900.0, 900.0, 900.0, 900.0])
        self.assertIn("specific heat", str(caught.exception))

    def test_an_empty_expression_means_the_constant(self):
        self.assertEqual(self.bar(cp_of_T="   ").capacity_at([300.0] * 6),
                         self.bar().capacity_at([300.0] * 6))

    def test_it_arrives_from_a_study_and_not_only_from_a_script(self):
        """Settable on the method page, and it reaches the block that uses it."""
        import g4catalog
        self.assertIn("cp_of_T",
                      [p.name for p in g4catalog.METHOD_PARAMS["heat.stack_1d"]])
        bars = self.bars(self.wall_plan(cp_of_T="500.0 + 0.5 * (T - 300.0)"))
        self.assertTrue(bars, "no thermal bar was built")
        self.assertTrue(all(b._cp_code is not None for b in bars))
        self.assertAlmostEqual(
            bars[0].capacity_of(0, 700.0) / bars[0].capacity_of(0, 300.0),
            700.0 / 500.0, places=9)
        # And an empty one is dropped rather than handed on as an expression.
        self.assertTrue(all(b._cp_code is None
                            for b in self.bars(self.wall_plan())))

    def bars(self, plan):
        """Every thermal bar the plan built, whichever domain owns it."""
        import g4domain
        found = []
        for domain in plan.coupled.domains:
            for entry in getattr(domain, "_blocks", {}).values():
                found.append(entry[0])
        return found

    def wall_plan(self, **params):
        import g4compile
        import g4gen
        import g4molecule
        import g4regions
        import g4study
        config = g4gen.default_config()
        config["volumes"] = [{
            "name": "Wall", "shape": "box", "mother": "World", "unit": "m",
            "params": {"half_x": 0.05, "half_y": 0.25, "half_z": 0.25},
            "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
            "material": "G4_Fe", "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(config)
        spec.regions["Wall"].mixture = g4molecule.Mixture(
            [(g4molecule.lookup("Fe"), 1)], density=7.85)
        spec.regions["Wall"].temperature = 300.0
        study = g4study.Study("Heated wall")
        study.domains.append(g4study.Domain(
            "heat", "stack_1d", where=["Wall"],
            params=dict({"right_temperature": 300.0, "nodes": 6}, **params)))
        study.goals = [g4study.Goal(quantity="temperature", where=["Wall"])]
        study.open.append(g4study.Open(quantity="heat_source", where="Wall",
                                       answer=8000.0))
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)
        return plan


if __name__ == "__main__":
    unittest.main(verbosity=2)
