"""Stage 1 of the multiphysics roadmap: things that were quietly ambiguous.

Two defects, both of the same kind. Neither produced an error, an exception or
an implausible number; each produced a believable answer that was wrong, which
is the only kind worth building a test around.

  a flux that was a power    `ThermalBar.q_right` is the power leaving a face,
                             in watts. It was published straight into
                             `heat_flux`, which the catalog defines in W/m2.
                             Correct for a face of exactly one square metre
                             and wrong by the area everywhere else, while
                             still looking entirely like a heat flux.

  a shape that could move    Picard convergence measured the scalar ports.
                             A field was replaced wholesale each sweep and
                             never entered the residual, so a profile could
                             reverse end to end while the loop reported
                             itself converged on the unchanged mean.

The second is the sharper of the two: resolving a profile is the whole reason
for having one, and the residual was blind to precisely the thing it resolved.
"""

import unittest

import g4compile
import g4domain
import g4engine
import g4gen
import g4molecule
import g4regions
import g4study
import g4system


# ---------------------------------------------------------------------------
# A flux is not a power
# ---------------------------------------------------------------------------

class HeatFluxIsPerUnitArea(unittest.TestCase):
    """Checked on a slab whose face is deliberately not one square metre."""

    def wall(self, half_y=0.25):
        config = g4gen.default_config()
        config["volumes"] = [{
            "name": "Wall", "shape": "box", "mother": "World", "unit": "m",
            "params": {"half_x": 0.01, "half_y": half_y, "half_z": 0.25},
            "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
            "material": "G4_Fe", "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(config)
        spec.regions["Wall"].mixture = g4molecule.Mixture(
            [(g4molecule.lookup("Fe"), 1)], density=7.85)
        spec.regions["Wall"].temperature = 300.0
        return spec

    def run_wall(self, spec, watts=1000.0):
        study = g4study.Study("Heated wall")
        study.domains.append(g4study.Domain(
            "heat", "stack_1d", where=["Wall"],
            params={"right_temperature": 300.0}))
        study.goals = [g4study.Goal(quantity="temperature", where=["Wall"])]
        study.open.append(g4study.Open(quantity="heat_source", where="Wall",
                                       answer=watts))
        study.schedule.update(t_end=20000.0, dt=500.0, integrator="ros2")
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)
        return plan.run()

    @staticmethod
    def face_area(spec):
        """The cross-section the stack is built with: volume over thickness."""
        region = spec.regions["Wall"]
        thickness = max(2.0 * g4domain.characteristic_length(region), 1e-6)
        return region.volume_m3() / thickness

    def test_all_the_power_leaves_through_the_face(self):
        """Steady state, so what goes in must come out. That fixes the watts."""
        spec = self.wall()
        result = self.run_wall(spec)
        self.assertAlmostEqual(result.final("model.face_power@Wall"),
                               1000.0, places=4)

    def test_the_flux_is_that_power_divided_by_the_area(self):
        spec = self.wall()
        area = self.face_area(spec)
        self.assertNotAlmostEqual(area, 1.0, msg="the area must not be 1 m2, "
                                                 "or this proves nothing")
        result = self.run_wall(spec)
        power = result.final("model.face_power@Wall")
        flux = result.final("model.heat_flux@Wall")
        self.assertAlmostEqual(flux, power / area, places=6)
        # And the two are genuinely different numbers, which is the bug.
        self.assertGreater(abs(flux - power) / abs(power), 2.0)

    def test_a_narrower_face_carries_the_same_power_at_a_higher_flux(self):
        """The property the old code could not have: a flux that knows its area.

        The two areas are not in a round ratio - the stack's equivalent slab
        thickness moves with the shape of the body, so narrowing the wall
        changes both. That is fine and it is the point: the flux must track
        whatever the area actually is, not a number assumed here.
        """
        wide, narrow = self.wall(0.25), self.wall(0.125)
        ratio = self.face_area(wide) / self.face_area(narrow)
        self.assertGreater(ratio, 1.5)
        broad, thin = self.run_wall(wide), self.run_wall(narrow)
        # The same watts leave either way; only the area they cross differs.
        self.assertAlmostEqual(broad.final("model.face_power@Wall"), 1000.0, places=4)
        self.assertAlmostEqual(thin.final("model.face_power@Wall"), 1000.0, places=4)
        self.assertAlmostEqual(
            thin.final("model.heat_flux@Wall") /
            broad.final("model.heat_flux@Wall"), ratio, places=6)

    def test_the_catalog_still_disagrees_with_nobody(self):
        import g4catalog
        self.assertEqual(g4catalog.quantity("heat_flux").unit, "W/m2")
        self.assertEqual(g4catalog.quantity("face_power").unit, "W")
        self.assertEqual(g4catalog.quantity("face_power").scope, "interface")

    def test_a_stack_with_no_face_area_refuses_rather_than_dividing(self):
        spec = self.wall()
        study = g4study.Study("Heated wall")
        study.domains.append(g4study.Domain("heat", "stack_1d", where=["Wall"]))
        study.goals = [g4study.Goal(quantity="temperature", where=["Wall"])]
        plan = g4compile.compile_study(study, spec)
        domain = next(d for d in plan.coupled.domains if d.ID == "heat.stack_1d")
        # A face with no area cannot be configured - the backend refuses a
        # stack without extent - so the block is told it has one. Setting its
        # `area` parameter after configuring, as this once did, reaches nothing
        # since stage 5: the bar's faces are the backend's, built once.
        domain._blocks["Wall"][0].surface_area = lambda which: 0.0
        with self.assertRaises(g4system.SystemError) as caught:
            domain.convert_output("q_right", "heat_flux", 5.0,
                                  spec.regions["Wall"])
        self.assertIn("face area", str(caught.exception))


class OneTemperatureForABodyThatHasSeveral(unittest.TestCase):
    """Which node a lumped consumer gets, and that it is a stated choice.

    A body solved as a profile has ten temperatures. Every consumer wanting a
    number - a reaction rate, a material property, a creep law - has to be
    given one of them, and that used to be decided here, silently, and always
    the same way: the first node, which is one face. For a wall heated on that
    face it is the hottest point, so every rate computed from it was the rate
    at the hot face reported as the rate of the body.
    """

    def wall(self, reduction=None, watts=5000.0):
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
        params = {"right_temperature": 300.0}
        if reduction is not None:
            params["reduction"] = reduction
        study = g4study.Study("Heated wall")
        study.domains.append(g4study.Domain("heat", "stack_1d", where=["Wall"],
                                            params=params))
        study.goals = [g4study.Goal(quantity="temperature", where=["Wall"])]
        study.open.append(g4study.Open(quantity="heat_source", where="Wall",
                                       answer=watts))
        study.schedule.update(t_end=20000.0, dt=500.0, integrator="ros2")
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)
        result = plan.run()
        nodes = [result.final(f"model:Wall:T{i}") for i in range(1, 11)]
        return result.final("model.temperature@Wall"), nodes, plan

    def test_there_really_is_a_gradient_to_disagree_about(self):
        _value, nodes, _plan = self.wall()
        self.assertGreater(nodes[0] - nodes[-1], 5.0)

    def test_each_reduction_returns_the_node_it_names(self):
        _v, nodes, _p = self.wall()
        mean = sum(nodes) / len(nodes)
        for how, expected in (("front", nodes[0]), ("back", nodes[-1]),
                              ("max", max(nodes)), ("min", min(nodes)),
                              ("mean", mean)):
            with self.subTest(reduction=how):
                value, _n, _p = self.wall(how)
                self.assertAlmostEqual(value, expected, places=6)

    def test_the_default_is_the_average_not_a_face(self):
        """The change: 'the temperature of this body' now means its average."""
        value, nodes, _plan = self.wall()
        self.assertAlmostEqual(value, sum(nodes) / len(nodes), places=9)
        self.assertNotAlmostEqual(value, nodes[0], places=3)

    def test_the_published_port_is_what_the_physics_reads(self):
        """Two answers to one question in front of the user would be worse."""
        for how in ("front", "back", "max", "mean"):
            with self.subTest(reduction=how):
                value, _nodes, plan = self.wall(how)
                internal = plan.coupled.temperature(
                    plan.model.blocks["model"].last_state, "Wall")
                self.assertAlmostEqual(value, internal, places=9)

    def test_the_whole_profile_leaves_as_a_field(self):
        _value, nodes, plan = self.wall()
        field = plan.coupled.recorded_fields.get("temperature@Wall")
        self.assertIsNotNone(field, "the stack published no profile")
        self.assertEqual(len(field.values), len(nodes))
        self.assertAlmostEqual(field.reduce(), sum(nodes) / len(nodes), places=9)
        self.assertGreater(field.values[0], field.values[-1])

    def test_a_lumped_body_has_nothing_to_reduce(self):
        """One temperature is one temperature; no choice is being hidden."""
        config = g4gen.default_config()
        config["volumes"] = [{
            "name": "Blob", "shape": "box", "mother": "World", "unit": "m",
            "params": {"half_x": 0.05, "half_y": 0.05, "half_z": 0.05},
            "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
            "material": "G4_Fe", "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(config)
        spec.regions["Blob"].mixture = g4molecule.Mixture(
            [(g4molecule.lookup("Fe"), 1)], density=7.85)
        study = g4study.Study("Lumped")
        study.domains.append(g4study.Domain("heat", "lumped", where=["Blob"]))
        study.goals = [g4study.Goal(quantity="temperature", where=["Blob"])]
        study.schedule.update(t_end=10.0, dt=5.0)
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)
        plan.run()
        self.assertEqual(plan.coupled.span("temperature", "Blob")[1], 1)
        self.assertEqual(plan.coupled.recorded_fields.get("temperature@Blob"), None)

    def test_an_unknown_reduction_is_refused_by_name(self):
        with self.assertRaises(Exception) as caught:
            self.wall("whichever")
        self.assertIn("reduction", str(caught.exception))


# ---------------------------------------------------------------------------
# A shape has to converge too
# ---------------------------------------------------------------------------

REGION = "Core"


def port(quantity):
    return f"{quantity}@{REGION}"


def shaped(name, produces, needs, shapes, cells, formulas=None):
    adapter = g4engine.AnalyticAdapter(
        name + "_adapter", produces=produces, needs=list(needs),
        formulas=formulas or {}, shapes=shapes, cells=cells)
    return g4engine.EngineBlock(name, adapter, "per_step", regions=[REGION],
                                wants=[(q, REGION) for q in produces])


class Flipper(g4engine.Adapter):
    """An engine whose profile reverses every call, at a constant total.

    The pathological case named in the roadmap: `[300, 500]` and `[500, 300]`
    have the same mean, so a residual computed on the body's single number
    sees a loop that has already converged. It never will.
    """

    ID = "flipper"

    def __init__(self, name, params=None):
        super().__init__(name, params)
        self.calls = 0

    def produces(self):
        return ["temperature"]

    def needs(self):
        return ["heat_source"]

    def repeatable(self):
        return True

    def evaluate(self, request, ctx=None):
        self.calls += 1
        cells = [300.0, 500.0] if self.calls % 2 else [500.0, 300.0]
        field = g4engine.Field.uniform(cells, "local")
        return g4engine.Response(
            {(q, r): field.reduce() for q, r in request.wants},
            fields={(q, r): field for q, r in request.wants})


class AReversingProfileIsNotConverged(unittest.TestCase):

    def model(self, **solver):
        model = g4system.System("a shape that will not settle")
        # The source reads the temperature back, so the flipper sits in a
        # genuine loop and is iterated rather than called once. `0 *
        # temperature` keeps the dependency without changing the shape, which
        # is what isolates the residual as the thing under test.
        model.add(shaped("source", ["heat_source"], ["temperature"],
                         {"heat_source": ("1 + 3 * x + 0 * temperature",
                                          "total")}, cells=2))
        flipper = Flipper("flipper")
        model.add(g4engine.EngineBlock("flipper", flipper, "per_step",
                                       regions=[REGION],
                                       wants=[("temperature", REGION)]))
        model.connect("source", port("heat_source"),
                      "flipper", port("heat_source"))
        model.solver.update(dict(t_end=1.0, dt=1.0, coupling="picard",
                                 coupling_tol=1e-9, coupling_iters=12))
        model.solver.update(solver)
        return model

    def settling(self, **solver):
        """The same loop shape, but with a shape that does reach a fixed point."""
        model = g4system.System("a shape that does settle")
        model.add(shaped("source", ["heat_source"], ["temperature"],
                         {"heat_source": ("1 + 3 * x + 0 * temperature",
                                          "total")}, cells=4))
        model.add(shaped("thermal", ["temperature"], ["heat_source"],
                         {"temperature": ("560 + 8 * heat_source", "local")},
                         cells=4))
        model.connect("source", port("heat_source"),
                      "thermal", port("heat_source"))
        model.connect("thermal", port("temperature"),
                      "source", port("temperature"))
        model.solver.update(dict(t_end=1.0, dt=1.0, coupling="picard"))
        model.solver.update(solver)
        return model

    def test_the_mean_alone_would_have_called_it_converged(self):
        """Establishes that the scalar really is unchanging, so the test bites."""
        first = g4engine.Field.uniform([300.0, 500.0], "local")
        second = g4engine.Field.uniform([500.0, 300.0], "local")
        self.assertAlmostEqual(first.reduce(), second.reduce())

    def test_the_loop_refuses_to_settle_on_a_moving_shape(self):
        model = self.model()
        model.connect("flipper", port("temperature"),
                      "source", port("temperature"))
        with self.assertRaises(g4system.ConvergenceError) as caught:
            model.run()
        message = str(caught.exception)
        self.assertIn("would not converge", message)
        self.assertIn("cell values", message)

    def test_a_settling_shape_still_converges(self):
        """The residual must not have become impossible to satisfy."""
        model = self.settling(coupling_tol=1e-9, coupling_iters=50)
        result = model.run()
        sweeps, residual = result.coupling_effort()
        self.assertLess(residual, 1e-9)
        field = model.blocks["thermal"].field_for("temperature", REGION)
        self.assertGreater(field.values[-1], field.values[0])

    def test_relaxation_reaches_the_cells_as_well_as_the_scalar(self):
        """A field and its own scalar must not be damped differently."""
        model = self.settling(coupling_tol=1e-10, coupling_iters=200,
                              coupling_relax=0.4)
        result = model.run()
        block = model.blocks["thermal"]
        field = block.field_for("temperature", REGION)
        scalar = result.final("thermal." + port("temperature"))
        # Relaxing the cells by w and the total by w must land on the same
        # place, because a reduction is linear. If they were damped
        # differently the two would drift apart. Compared relative to the
        # value itself: 640 K to nine decimal places is a tolerance on the
        # eleventh significant figure, which is tighter than the loop was
        # asked to converge to.
        self.assertLess(abs(field.reduce() - scalar) / abs(scalar), 1e-9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
