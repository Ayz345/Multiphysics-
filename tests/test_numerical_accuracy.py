"""Independent analytical references and regression tests for the solver clock."""
import math
import unittest

import g4blocks as blocks
import g4engine as engines
import g4system as s


class Equation(s.Block):
    def __init__(self, name="ode", rhs=None, initial=(1.0,)):
        super().__init__(name)
        self.rhs = rhs or (lambda t, y: [-y[0]])
        self.initial = list(initial)

    def state_names(self):
        return ["y" + str(i) for i in range(len(self.initial))]

    def initial_state(self):
        return self.initial[:]

    def derivatives(self, t, y, u):
        return self.rhs(t, y)


class IntegrateInput(Equation):
    INPUTS = (s.Port("u"),)

    def __init__(self, name="ode"):
        super().__init__(name, initial=(0,))

    def derivatives(self, t, y, u):
        return [u["u"]]


class Recorder(engines.Adapter):
    PRODUCES = ("k_eff",)
    NEEDS = ("k_eff",)

    def __init__(self, name, value=None):
        super().__init__(name)
        self.value = value
        self.calls = []

    def needs(self):
        return [] if self.value is not None else super().needs()

    def evaluate(self, request, ctx=None):
        value = self.value if self.value is not None else request.inputs["k_eff"]
        self.calls.append((request.t0, value))
        return engines.Response({("k_eff", None): value})


def engine(name, adapter, usage="per_step"):
    return engines.EngineBlock(name, adapter, usage, wants=[("k_eff", None)])


class NumericalAccuracy(unittest.TestCase):
    def test_exponential_decay(self):
        for integrator, tolerance in [("rk45", 2e-6), ("ros2", 2e-5), ("rk4", 2e-5)]:
            with self.subTest(integrator=integrator):
                model = s.System()
                model.add(Equation())
                model.solver.update(integrator=integrator, max_step=.05)
                result = model.run(t_end=3, dt=.7)
                self.assertAlmostEqual(result.final("ode:y0"), math.exp(-3), delta=tolerance)
                self.assertEqual(result.t[-1], 3)

    def test_stiff_transfer_preserves_inventory(self):
        model = s.System()
        model.add(Equation(rhs=lambda t, y: [-1000*y[0], 1000*y[0]], initial=(1, 0)))
        model.solver.update(integrator="ros2")
        result = model.run(t_end=1, dt=.2)
        for a, b in zip(result.series("ode:y0"), result.series("ode:y1")):
            self.assertAlmostEqual(a + b, 1, delta=2e-12)
        self.assertAlmostEqual(result.final("ode:y1"), 1, delta=1e-8)

    def test_time_dependent_quadratic(self):
        for integrator in ("rk45", "ros2", "rk4"):
            model = s.System()
            model.add(Equation(rhs=lambda t, y: [2*t], initial=(0,)))
            model.solver["integrator"] = integrator
            result = model.run(t_end=2, dt=.7)
            self.assertAlmostEqual(result.final("ode:y0"), 4, delta=1e-8)

    def test_subunit_times_are_not_skipped(self):
        model = s.System()
        model.add(Equation(rhs=lambda t, y: [1e16], initial=(0,)))
        result = model.run(t_end=1e-16, dt=1e-16)
        self.assertAlmostEqual(result.final("ode:y0"), 1)

    def test_periodic_pulses_conserve_delivered_energy(self):
        for integrator in ("rk45", "ros2", "rk4"):
            model = s.System()
            model.add(blocks.Pulse("pulse", {"t_start": .101, "width": .01,
                                             "period": .2, "n_pulses": 4, "amplitude": 100}))
            model.add(IntegrateInput())
            model.connect("pulse", "out", "ode", "u")
            model.solver["integrator"] = integrator
            result = model.run(t_end=1, dt=1)
            self.assertAlmostEqual(result.final("ode:y0"), 4, delta=1e-7)

    def test_nonfinite_rhs_and_initial_state_fail(self):
        for value in (float("nan"), float("inf")):
            for integrator in ("rk45", "ros2", "rk4"):
                model = s.System()
                model.add(Equation(rhs=lambda t, y: [value]))
                model.solver["integrator"] = integrator
                with self.assertRaisesRegex(s.SystemError, "non-finite"):
                    model.run(t_end=1)
            model = s.System()
            model.add(Equation(initial=(value,)))
            with self.assertRaisesRegex(s.SystemError, "initial state"):
                model.run(t_end=1)

    def test_tolerance_floor_fails_instead_of_accepting_error(self):
        for integrator in ("rk45", "ros2"):
            model = s.System()
            model.add(Equation(rhs=lambda t, y: [-100*y[0]]))
            model.solver.update(integrator=integrator, min_step=.1, rtol=1e-10, atol=1e-12)
            with self.assertRaisesRegex(s.ConvergenceError, "No inaccurate step"):
                model.run(t_end=1)

    def test_per_state_absolute_tolerance_resolves_trace_amount(self):
        model = s.System()
        model.add(Equation(rhs=lambda t, y: [-y[0], -y[1]], initial=(1, 1e-12)))
        model.solver.update(atol_by_state={"ode:y1": 1e-20})
        result = model.run(t_end=3, dt=1)
        self.assertAlmostEqual(result.final("ode:y1")/1e-12, math.exp(-3), delta=1e-7)
        model.solver["atol_by_state"] = {"wrong": 1e-12}
        with self.assertRaisesRegex(s.SystemError, "Unknown atol_by_state"):
            model.run()

    def test_invalid_solver_settings_fail(self):
        for key, value in [("rtol", 0), ("atol", float("nan")), ("dt", float("inf")),
                           ("max_step", -1), ("integrator", "typo")]:
            model = s.System()
            model.add(Equation())
            model.solver[key] = value
            with self.assertRaises(s.SystemError):
                model.run()

    def test_trace_quadratic_recombination(self):
        # n'=-k*n^2 has n(t)=n0/(1+k*n0*t), even at molecular scales.
        model = s.System()
        model.add(Equation(rhs=lambda t, y: [-1e18*y[0]**2], initial=(1e-16,)))
        model.solver.update(integrator="ros2", rtol=1e-6,
                            atol_by_state={"ode:y0": 1e-24})
        result = model.run(t_end=.1, dt=.025)
        for t, value in zip(result.t, result.series("ode:y0")):
            expected = 1e-16/(1+100*t)
            self.assertAlmostEqual(value/expected, 1, delta=2e-5)


class ExchangeAccuracy(unittest.TestCase):
    def test_chain_uses_fresh_values_independent_of_names(self):
        model = s.System()
        source, sink = Recorder("source", 2), Recorder("sink")
        model.add(engine("z_source", source))
        model.add(engine("a_sink", sink))
        model.connect("z_source", "k_eff", "a_sink", "k_eff")
        result = model.run(t_end=2, dt=1)
        self.assertEqual(sink.calls, [(0, 2), (1, 2)])
        self.assertEqual(result.series("a_sink.k_eff"), [2, 2, 2])

    def test_chain_through_algebraic_gain(self):
        model = s.System()
        source, sink = Recorder("source", 2), Recorder("sink")
        model.add(engine("z_source", source))
        model.add(blocks.Gain("gain", {"gain": 3}))
        model.add(engine("a_sink", sink))
        model.connect("z_source", "k_eff", "gain", "in")
        model.connect("gain", "out", "a_sink", "k_eff")
        model.run(t_end=1)
        self.assertEqual(sink.calls, [(0, 6)])

    def test_precompute_runs_once_with_inputs_not_during_validation(self):
        model = s.System()
        source, sink = Recorder("source", 2), Recorder("sink")
        model.add(engine("z_source", source, "precompute"))
        model.add(engine("a_sink", sink, "precompute"))
        model.connect("z_source", "k_eff", "a_sink", "k_eff")
        self.assertEqual(model.errors(), [])
        self.assertEqual(source.calls, [])
        result = model.run(t_start=3, t_end=5, dt=1)
        self.assertEqual(sink.calls, [(3, 2)])
        self.assertEqual(result.final("a_sink.k_eff"), 2)

    def test_postprocess_runs_once_at_final_time(self):
        model = s.System()
        source, sink = Recorder("source", 7), Recorder("sink")
        model.add(engine("source", source))
        model.add(engine("post", sink, "post"))
        model.connect("source", "k_eff", "post", "k_eff")
        result = model.run(t_end=2)
        self.assertEqual(sink.calls, [(2, 7)])
        self.assertEqual(result.final("post.k_eff"), 7)

    def test_direct_external_cycle_rejected(self):
        model = s.System()
        for name in ("a", "b"):
            model.add(engine(name, Recorder(name)))
        model.connect("a", "k_eff", "b", "k_eff")
        model.connect("b", "k_eff", "a", "k_eff")
        with self.assertRaisesRegex(s.ConvergenceError, "Cyclic external"):
            model.run(t_end=1)


if __name__ == "__main__":
    unittest.main()
