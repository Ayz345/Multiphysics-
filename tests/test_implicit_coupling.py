"""Two engines that each need the other's answer, solved rather than sequenced.

Until now a feedback loop between two external engines was refused outright.
That refusal was honest - calling each one once in some order and describing
the result as coupled would be a fiction - but it also meant the app could not
represent the case multiphysics is mostly *about*: neutronics against thermal
hydraulics, a solver's heat against the flow that carries it away, anything
where each side's answer changes the other's question.

What is checked here is not that the loop runs. It is that the loop lands on
the right number. Every case below has a closed-form fixed point, so the
converged answer can be compared against arithmetic rather than against
another run of the same code.

The last case is the one that says why this matters: the same model solved
explicitly - one sweep, the way the app worked before - is wrong by ten per
cent, and nothing about that answer looks wrong.
"""

import math
import unittest

import g4engine
import g4system


REGION = "Core"


def port(quantity):
    """The port name an engine gives a per-body quantity."""
    return f"{quantity}@{REGION}"


def engine(name, produces, needs, formulas, repeatable=True):
    """One formula-backed engine, wired as a per-step macro block."""
    adapter = g4engine.AnalyticAdapter(
        name + "_adapter", produces=produces, needs=needs, formulas=formulas)
    if not repeatable:
        adapter.repeatable = lambda: False
    return g4engine.EngineBlock(name, adapter, "per_step", regions=[REGION],
                                wants=[(q, REGION) for q in produces])


def two_engine_loop(a, b, c, d, **solver):
    """x = a*y + b and y = c*x + d, each computed by its own engine.

    The fixed point is x = (a*d + b) / (1 - a*c), which is what the iteration
    has to find without being told.
    """
    model = g4system.System("loop")
    model.add(engine("ex", ["heat_source"], ["temperature"],
                     {"heat_source": f"{a} * temperature + {b}"}))
    model.add(engine("why", ["temperature"], ["heat_source"],
                     {"temperature": f"{c} * heat_source + {d}"}))
    model.connect("why", port("temperature"), "ex", port("temperature"))
    model.connect("ex", port("heat_source"), "why", port("heat_source"))
    # A loop contracting at 0.81 a sweep needs far more than the default 20 to
    # reach 1e-12. Convergence *rate* is the physics; the budget is not.
    model.solver.update(dict(t_start=0.0, t_end=1.0, dt=1.0, integrator="rk45",
                             coupling="picard", coupling_iters=200))
    model.solver.update(solver)
    return model


def fixed_point(a, b, c, d):
    x = (a * d + b) / (1 - a * c)
    return x, c * x + d


class ACycleIsNotAnOrder(unittest.TestCase):
    """Explicit coupling must keep refusing what it cannot do."""

    def test_explicit_coupling_still_refuses_a_loop(self):
        model = two_engine_loop(0.5, 1.0, 0.5, 1.0, coupling="explicit")
        with self.assertRaises(g4system.ConvergenceError) as caught:
            model.run()
        message = str(caught.exception)
        self.assertIn("Cyclic external-engine coupling", message)
        # The refusal has to say what to do about it, or it is just a wall.
        self.assertIn("picard", message)

    def test_the_loop_is_found_whichever_way_round_it_is_named(self):
        model = two_engine_loop(0.5, 1.0, 0.5, 1.0)
        groups = model._exchange_groups(["ex", "why"])
        self.assertEqual(groups, [["ex", "why"]])

    def test_an_engine_outside_the_loop_is_not_dragged_into_it(self):
        """A reader of a loop's answer costs one call, not one per sweep."""
        model = two_engine_loop(0.5, 1.0, 0.5, 1.0)
        model.add(engine("after", ["dose_rate"], ["heat_source"],
                         {"dose_rate": "3 * heat_source"}))
        model.connect("ex", port("heat_source"), "after", port("heat_source"))
        groups = model._exchange_groups(["ex", "why", "after"])
        self.assertEqual(groups, [["ex", "why"], ["after"]])


class ItFindsTheFixedPoint(unittest.TestCase):

    def converged(self, a, b, c, d, **solver):
        model = two_engine_loop(a, b, c, d, **solver)
        result = model.run()
        return (result, result.final("ex." + port("heat_source")),
                result.final("why." + port("temperature")))

    def test_a_contracting_loop_lands_on_the_arithmetic(self):
        for a, c in ((0.5, 0.5), (0.9, -0.4), (-0.25, 0.8)):
            with self.subTest(a=a, c=c):
                b, d = 1.0, 0.25
                _result, x, y = self.converged(a, b, c, d, coupling_tol=1e-12)
                want_x, want_y = fixed_point(a, b, c, d)
                self.assertAlmostEqual(x, want_x, places=10)
                self.assertAlmostEqual(y, want_y, places=10)

    def test_the_residual_is_reported_and_is_under_the_tolerance(self):
        result, _x, _y = self.converged(0.5, 1.0, 0.5, 0.25, coupling_tol=1e-9)
        sweeps, residual = result.coupling_effort()
        self.assertGreater(sweeps, 1)
        self.assertLess(residual, 1e-9)
        self.assertTrue(any("Coupling converged" in m for m in result.messages),
                        result.messages)

    def test_a_tighter_tolerance_costs_more_sweeps(self):
        loose, _x, _y = self.converged(0.9, 1.0, 0.9, 0.25, coupling_tol=1e-3)
        tight, _x, _y = self.converged(0.9, 1.0, 0.9, 0.25, coupling_tol=1e-12)
        self.assertGreater(tight.coupling_effort()[0], loose.coupling_effort()[0])


class ItFailsRatherThanSettles(unittest.TestCase):

    def test_a_divergent_loop_says_so(self):
        # |a*c| > 1: every sweep is further out than the last. There is a fixed
        # point in the arithmetic and the iteration cannot reach it.
        model = two_engine_loop(2.0, 1.0, 1.5, 0.25)
        with self.assertRaises(g4system.ConvergenceError) as caught:
            model.run()
        message = str(caught.exception)
        self.assertIn("would not converge", message)
        self.assertIn("ex", message)
        self.assertIn("coupling_relax", message)   # says what to try

    def test_relaxation_rescues_a_loop_that_oscillates(self):
        """Damping is not cosmetic: it changes divergent into convergent."""
        a, b, c, d = -1.4, 1.0, 1.1, 0.25
        with self.assertRaises(g4system.ConvergenceError):
            two_engine_loop(a, b, c, d).run()
        model = two_engine_loop(a, b, c, d, coupling_relax=0.35,
                                coupling_tol=1e-12, coupling_iters=400)
        result = model.run()
        want_x, want_y = fixed_point(a, b, c, d)
        # Relaxation changes how it gets there, never where it arrives.
        self.assertAlmostEqual(result.final("ex." + port("heat_source")),
                               want_x, places=9)
        self.assertAlmostEqual(result.final("why." + port("temperature")),
                               want_y, places=9)

    def test_running_out_of_sweeps_is_a_failure_not_a_result(self):
        model = two_engine_loop(0.99, 1.0, 0.99, 0.25, coupling_iters=3,
                                coupling_tol=1e-14)
        with self.assertRaises(g4system.ConvergenceError):
            model.run()


class OnlyWhatCanBeAskedTwice(unittest.TestCase):

    def test_a_stateful_engine_is_refused_before_anything_runs(self):
        model = two_engine_loop(0.5, 1.0, 0.5, 0.25)
        model.blocks["why"].adapter.repeatable = lambda: False
        with self.assertRaises(g4system.SystemError) as caught:
            model.run()
        message = str(caught.exception)
        self.assertIn("why", message)
        self.assertIn("carries state forward", message)

    def test_a_stateful_engine_outside_a_loop_is_left_alone(self):
        """Only the iterated blocks have to answer twice."""
        model = g4system.System("chain")
        model.add(engine("first", ["heat_source"], [], {"heat_source": "1.05"}))
        model.add(engine("second", ["temperature"], ["heat_source"],
                         {"temperature": "300 * heat_source"}, repeatable=False))
        model.connect("first", port("heat_source"), "second", port("heat_source"))
        model.solver.update(dict(t_end=1.0, dt=1.0, coupling="picard"))
        result = model.run()
        self.assertAlmostEqual(result.final("second." + port("temperature")), 315.0)

    def test_native_bridges_can_be_iterated_and_a_bare_adapter_cannot(self):
        import g4native
        self.assertTrue(g4native.OpenMCAdapter("omc").repeatable())
        self.assertTrue(g4native.OpenFOAMAdapter("foam").repeatable())
        self.assertFalse(g4engine.Adapter("plain").repeatable())
        # An arbitrary program is the connection's call, and defaults to no.
        self.assertFalse(g4engine.CommandAdapter("cmd").repeatable())
        self.assertTrue(g4engine.CommandAdapter(
            "cmd", params={"repeatable": True}).repeatable())

    def test_a_sweep_is_not_a_step(self):
        """`every N steps` must count macro steps, not coupling iterations."""
        block = engine("trigger", ["heat_source"], [], {"heat_source": "1.0"})
        block.usage = "on_trigger"
        block.adapter.prepare()
        block.configure()
        ctx = g4system.RunContext()
        for _sweep in range(5):
            block.advance(0.0, 1.0, {}, ctx)
        self.assertEqual(block._step, 1)
        block.advance(1.0, 2.0, {}, ctx)
        self.assertEqual(block._step, 2)


class NeutronicsAgainstHeat(unittest.TestCase):
    """The case the whole feature exists for, with a closed-form answer.

    Power falls as the fuel heats (a negative temperature coefficient) and the
    fuel heats in proportion to the power. Neither engine can answer without
    the other:

        P = P0 * (1 + alpha * (T - T0))        the neutronics engine
        T = T_in + R * P                       the thermal engine

    Substituting one into the other gives the steady state exactly:

        P = P0 * (1 + alpha * (T_in - T0)) / (1 - P0 * alpha * R)
    """

    P0, ALPHA, T0, T_IN, R = 100.0, -0.002, 300.0, 300.0, 0.5

    def model(self, **solver):
        model = g4system.System("neutronics and heat")
        model.add(engine("neutronics", ["heat_source"], ["temperature"],
                         {"heat_source": f"{self.P0} * (1 + {self.ALPHA} "
                                         f"* (temperature - {self.T0}))"}))
        model.add(engine("thermal", ["temperature"], ["heat_source"],
                         {"temperature": f"{self.T_IN} + {self.R} * heat_source"}))
        model.connect("thermal", port("temperature"),
                      "neutronics", port("temperature"))
        model.connect("neutronics", port("heat_source"),
                      "thermal", port("heat_source"))
        model.solver.update(dict(t_end=1.0, dt=1.0, coupling="picard",
                                 coupling_tol=1e-12))
        model.solver.update(solver)
        return model

    def exact(self):
        power = (self.P0 * (1 + self.ALPHA * (self.T_IN - self.T0)) /
                 (1 - self.P0 * self.ALPHA * self.R))
        return power, self.T_IN + self.R * power

    def test_the_coupled_steady_state_is_the_analytical_one(self):
        result = self.model().run()
        power, temperature = self.exact()
        self.assertAlmostEqual(result.final("neutronics." + port("heat_source")),
                               power, places=9)
        self.assertAlmostEqual(result.final("thermal." + port("temperature")),
                               temperature, places=9)

    def test_one_sweep_would_have_been_wrong_by_ten_per_cent(self):
        """What the app used to do, measured against what it now does.

        This is the argument for the feature. A single pass starts from the
        inlet temperature, so the neutronics never sees the heating its own
        power causes, and reports full power. The error is not subtle and it
        is not visible in the answer.
        """
        power, temperature = self.exact()
        one_sweep_power = self.P0 * (1 + self.ALPHA * (self.T_IN - self.T0))
        one_sweep_temperature = self.T_IN + self.R * one_sweep_power
        self.assertAlmostEqual(one_sweep_power, 100.0)
        self.assertAlmostEqual(power, 100.0 / 1.1, places=9)
        self.assertGreater(abs(one_sweep_power - power) / power, 0.09)
        self.assertGreater(abs(one_sweep_temperature - temperature), 4.0)

    def test_it_converges_from_either_starting_guess(self):
        """A fixed point does not depend on where the sweep began."""
        power, temperature = self.exact()
        for relax in (1.0, 0.5, 0.25):
            with self.subTest(relax=relax):
                result = self.model(coupling_relax=relax,
                                    coupling_iters=500).run()
                self.assertAlmostEqual(result.final("thermal." + port("temperature")),
                                       temperature, places=8)
                self.assertLess(result.coupling_effort()[1], 1e-11)


class AGlobalAnswerFromPerBodyInputs(unittest.TestCase):
    """Found by running a real controller around OpenFOAM, not by reading.

    An engine producing a global quantity - a controller signal, a total - out
    of a per-body input used to read that input as `0.0`, because the lookup
    was keyed by the output's region and a global output has none. The loop
    converged, reported a residual of zero, and settled on the wrong number
    with nothing anywhere looking wrong. One body is now resolved
    unambiguously; several leave the bare name undefined so the formula fails
    by name.
    """

    def adapter(self, formula):
        return g4engine.AnalyticAdapter(
            "controller", produces=["control_signal"], needs=["mass_flow"],
            formulas={"control_signal": formula})

    def ask(self, adapter, inputs):
        adapter.prepare()
        request = g4engine.Request(wants=[("control_signal", None)],
                                   regions=[], inputs=inputs)
        return adapter.evaluate(request)

    def test_one_body_reaches_a_global_formula(self):
        response = self.ask(self.adapter("2 * mass_flow"),
                            {"mass_flow": {"Body": 0.009}})
        self.assertEqual(response.errors, [])
        self.assertAlmostEqual(response.values[("control_signal", None)], 0.018)

    def test_several_bodies_fail_by_name_rather_than_reading_zero(self):
        response = self.ask(self.adapter("2 * mass_flow"),
                            {"mass_flow": {"In": 0.009, "Out": 0.004}})
        self.assertTrue(response.errors)
        self.assertIn("mass_flow", " ".join(response.errors))
        self.assertNotIn(("control_signal", None), response.values)

    def test_and_the_per_body_form_is_how_you_say_which(self):
        response = self.ask(self.adapter("mass_flow_In - mass_flow_Out"),
                            {"mass_flow": {"In": 0.009, "Out": 0.004}})
        self.assertEqual(response.errors, [])
        self.assertAlmostEqual(response.values[("control_signal", None)], 0.005)


class TheStepItselfCanBeImplicit(unittest.TestCase):
    """Converging the exchange is not the same as converging the step.

    A per-step engine is asked at the start of a macro step and its answer is
    held across it. That is a lag, and with strong feedback it is not merely
    inaccurate - it is unstable, in the ordinary forward-Euler way.

    The model here is the simplest one that shows it. An engine reports a
    cooling power proportional to temperature and an integrator accumulates
    it, so the whole system is

        dT/dt = -a T,     T(t) = T0 exp(-a t)

    Holding the engine's answer across a step of length h makes it
    T <- T (1 - a h), which flies apart once a h > 2. Asking the engine about
    the temperature the step actually reaches makes it T <- T / (1 + a h),
    which is stable for any h. Both are first order; only one of them is
    usable at this step size, and that is the point.
    """

    A, DT, T0 = 10.0, 0.5, 1.0

    def model(self, coupling_time, t_end=2.0, **solver):
        model = g4system.System("cooling with feedback")
        model.add(engine("cooling", ["heat_source"], ["temperature"],
                         {"heat_source": f"{-self.A} * temperature"}))
        model.add(g4system.make_block("integrator", "T",
                                      {"initial": self.T0}))
        model.connect("cooling", port("heat_source"), "T", "in")
        model.connect("T", "out", "cooling", port("temperature"))
        model.solver.update(dict(t_start=0.0, t_end=t_end, dt=self.DT,
                                 integrator="rk45", rtol=1e-10, atol=1e-12,
                                 coupling_time=coupling_time,
                                 coupling_tol=1e-12, coupling_iters=500,
                                 coupling_relax=0.2))
        model.solver.update(solver)
        return model

    def steps(self):
        return int(round(2.0 / self.DT))

    def test_holding_the_answer_across_the_step_goes_unstable(self):
        """a*h = 5, so the explicit factor is (1 - 5) = -4 per step."""
        result = self.model("start").run()
        final = result.final("T:value")
        self.assertAlmostEqual(final, self.T0 * (1 - self.A * self.DT) ** self.steps())
        self.assertGreater(abs(final), 100)        # it has flown apart
        series = result.series("T:value")
        flips = sum(1 for a, b in zip(series, series[1:]) if a * b < 0)
        self.assertGreater(flips, 1)               # alternating, not decaying

    def test_closing_the_step_on_itself_is_stable(self):
        result = self.model("end").run()
        final = result.final("T:value")
        backward = self.T0 / (1 + self.A * self.DT) ** self.steps()
        self.assertAlmostEqual(final, backward, places=9)
        self.assertGreater(final, 0)               # decays, never overshoots
        self.assertLess(final, self.T0)

    def test_and_it_is_the_one_nearer_the_true_answer(self):
        exact = self.T0 * math.exp(-self.A * 2.0)
        explicit = self.model("start").run().final("T:value")
        implicit = self.model("end").run().final("T:value")
        self.assertLess(abs(implicit - exact), abs(explicit - exact))

    def test_the_error_halves_when_the_step_halves(self):
        """Consistency, and the order of it: first order in dt, as claimed."""
        span = 0.2
        exact = self.T0 * math.exp(-self.A * span)
        errors = []
        for dt in (0.01, 0.005, 0.0025):
            self.DT = dt
            final = self.model("end", t_end=span).run().final("T:value")
            errors.append(abs(final - exact))
        self.DT = 0.5
        self.assertTrue(all(b < a for a, b in zip(errors, errors[1:])), errors)
        for coarse, fine in zip(errors, errors[1:]):
            self.assertAlmostEqual(coarse / fine, 2.0, delta=0.2)

    def test_a_step_that_will_not_close_stops_the_run(self):
        # Undamped, the fixed-point map here has slope -5 and diverges.
        model = self.model("end", coupling_relax=1.0, coupling_iters=25)
        with self.assertRaises(g4system.ConvergenceError) as caught:
            model.run()
        self.assertIn("would not close on itself", str(caught.exception))

    def test_every_engine_must_be_repeatable_not_only_looped_ones(self):
        model = self.model("end")
        model.blocks["cooling"].adapter.repeatable = lambda: False
        with self.assertRaises(g4system.SystemError) as caught:
            model.run()
        self.assertIn("cooling", str(caught.exception))
        self.assertIn("coupling_time", str(caught.exception))

    def test_the_sweeps_it_took_are_reported(self):
        result = self.model("end").run()
        sweeps, residual = result.coupling_effort()
        self.assertGreater(sweeps, 1)
        self.assertLess(residual, 1e-12)


class SettingsAreChecked(unittest.TestCase):

    def bad(self, **solver):
        model = two_engine_loop(0.5, 1.0, 0.5, 0.25, **solver)
        with self.assertRaises(g4system.SystemError):
            model.run()

    def test_an_unknown_coupling_is_refused(self):
        self.bad(coupling="handwave")

    def test_relaxation_must_be_positive_and_not_absurd(self):
        for value in (0.0, -0.5, 2.5, float("nan")):
            with self.subTest(value=value):
                self.bad(coupling_relax=value)

    def test_tolerance_and_iterations_must_be_usable(self):
        self.bad(coupling_tol=0.0)
        self.bad(coupling_iters=0)

    def test_the_defaults_leave_existing_models_exactly_as_they_were(self):
        model = g4system.System("plain")
        self.assertEqual(model.solver["coupling"], "explicit")
        self.assertEqual(model.solver["coupling_relax"], 1.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
