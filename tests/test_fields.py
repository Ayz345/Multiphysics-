"""A body that is not one number.

Everything two engines exchanged used to be a single value per body. That is
enough for a great deal and it cannot say the things a coupled model is often
built to find out: which end of the pin is hottest, where the power peaks, how
steep the gradient across a wall is. A body with one temperature has no hot
spot, and averaging one away is not a modelling choice anybody made
deliberately.

A `Field` is one direction through one body, in the body's own coordinate from
0 to 1, divided into cells that need not be equal. It is deliberately not a
mesh, and the checks below are about the one property that makes exchanging
one safe: a field handed from an engine that divides a body four ways to one
that divides it three ways must not gain or lose what it describes.

The distinction that carries the weight is `kind`. The app's own quantities
disagree about it - `heat_source` is a total in watts, `temperature` is a
temperature - so a field says which it is and there is no default. Guessing
would produce a plausible number.
"""

import math
import unittest

import g4compile
import g4engine
import g4system


REGION = "Core"


def port(quantity):
    return f"{quantity}@{REGION}"


def engine(name, produces, needs=(), formulas=None, shapes=None, cells=0):
    adapter = g4engine.AnalyticAdapter(
        name + "_adapter", produces=produces, needs=list(needs),
        formulas=formulas or {}, shapes=shapes or {}, cells=cells)
    return g4engine.EngineBlock(name, adapter, "per_step", regions=[REGION],
                                wants=[(q, REGION) for q in produces])


class WhatAFieldMustBe(unittest.TestCase):

    def field(self, edges, values, kind="local"):
        return g4engine.Field(edges, values, kind)

    def test_a_field_that_does_not_say_what_it_is_is_refused(self):
        for kind in ("", "density", "Total", None):
            with self.subTest(kind=kind):
                trouble = self.field([0, 1], [1.0], kind).problems()
                self.assertTrue(trouble)
                self.assertIn("total", trouble[0])

    def test_edges_must_increase_and_span_the_body(self):
        self.assertTrue(self.field([0, 0.5, 0.4, 1], [1, 2, 3]).problems())
        self.assertTrue(self.field([0, 0.5, 0.5, 1], [1, 2, 3]).problems())
        self.assertTrue(self.field([0.1, 1.0], [1]).problems())
        self.assertTrue(self.field([0.0, 0.9], [1]).problems())
        self.assertEqual(self.field([0, 0.25, 1.0], [1, 2]).problems(), [])

    def test_values_must_fit_the_cells_and_be_finite(self):
        self.assertTrue(self.field([0, 0.5, 1], [1.0]).problems())
        self.assertTrue(self.field([0, 1], [float("nan")]).problems())
        self.assertTrue(self.field([0, 1], [float("inf")]).problems())

    def test_a_total_sums_and_a_local_averages(self):
        self.assertAlmostEqual(
            g4engine.Field.uniform([1, 2, 3, 4], "total").reduce(), 10.0)
        self.assertAlmostEqual(
            g4engine.Field.uniform([1, 2, 3, 4], "local").reduce(), 2.5)
        # Unequal cells: a local value is weighted by how much body it covers.
        self.assertAlmostEqual(
            self.field([0, 0.9, 1.0], [0.0, 10.0]).reduce(), 1.0)


class RemappingKeepsWhatItDescribes(unittest.TestCase):
    """The property that makes handing a field to another engine safe."""

    def test_a_total_survives_being_divided_differently(self):
        source = g4engine.Field.uniform([1.0, 2.0, 3.0, 4.0], "total")
        for edges in ([0, 0.5, 1.0], [0, 1.0], [0, 0.1, 0.3, 0.7, 0.9, 1.0],
                      [i / 7 for i in range(8)]):
            with self.subTest(edges=edges):
                moved = source.remap(edges)
                self.assertEqual(moved.problems(), [])
                self.assertAlmostEqual(moved.reduce(), 10.0, places=12)

    def test_a_local_value_keeps_its_mean(self):
        source = g4engine.Field.uniform([10.0, 20.0, 30.0], "local")
        for edges in ([0, 0.5, 1.0], [0, 1.0], [i / 11 for i in range(12)]):
            with self.subTest(edges=edges):
                moved = source.remap(edges)
                self.assertAlmostEqual(moved.reduce(), 20.0, places=12)

    def test_the_arithmetic_is_the_obvious_one(self):
        source = g4engine.Field.uniform([1.0, 2.0, 3.0, 4.0], "total")
        self.assertEqual(source.remap([0, 0.5, 1.0]).values, [3.0, 7.0])
        local = g4engine.Field.uniform([10.0, 20.0], "local")
        self.assertEqual(local.remap([0, 0.25, 0.75, 1.0]).values,
                         [10.0, 15.0, 20.0])

    def test_a_round_trip_through_coarser_cells_loses_shape_not_substance(self):
        """Honest about what a remap costs: detail, never the total."""
        source = g4engine.Field.uniform([1.0, 5.0, 2.0, 8.0], "total")
        back = source.remap([0, 0.5, 1.0]).remap(source.edges)
        self.assertAlmostEqual(back.reduce(), source.reduce(), places=12)
        self.assertNotEqual(back.values, source.values)

    def test_remapping_onto_nonsense_cells_raises(self):
        source = g4engine.Field.uniform([1.0, 2.0], "total")
        with self.assertRaises(g4system.SystemError):
            source.remap([0, 0.5, 0.4, 1.0])


class CellsThatKnowHowMuchBodyTheyAre(unittest.TestCase):
    """A field's average is over substance, not over depth.

    Cells that are equal steps through a body are not equal amounts of it. A
    pellet divided into four equal radial steps has an outer cell holding
    seven times the material of its centre, and averaging those four numbers
    without saying so answers a question nobody asked.
    """

    def radial(self, values, radius=1.0):
        count = len(values)
        edges = [i / count for i in range(count + 1)]
        measures = [math.pi * ((edges[i + 1] * radius) ** 2 -
                               (edges[i] * radius) ** 2) for i in range(count)]
        return g4engine.Field(edges, values, "local", measures=measures,
                              axis="r", body="Fuel")

    def test_the_measures_are_what_it_averages_over(self):
        field = self.radial([400.0, 300.0, 200.0, 100.0])
        self.assertAlmostEqual(sum(field.values) / 4, 250.0)
        self.assertAlmostEqual(field.reduce(), 187.5)

    def test_without_measures_it_is_the_length_average_as_before(self):
        plain = g4engine.Field.uniform([400.0, 300.0, 200.0, 100.0], "local")
        self.assertAlmostEqual(plain.reduce(), 250.0)

    def test_a_remap_preserves_the_measure_weighted_average(self):
        field = self.radial([400.0, 300.0, 200.0, 100.0])
        for edges in ([0, 1 / 3, 2 / 3, 1.0], [0, 0.5, 1.0], [0, 1.0],
                      [i / 7 for i in range(8)]):
            with self.subTest(edges=edges):
                moved = field.remap(edges)
                self.assertAlmostEqual(moved.reduce(), 187.5, places=10)
                self.assertAlmostEqual(sum(moved.measures), math.pi, places=12)

    def test_a_total_still_survives_a_remap_across_uneven_cells(self):
        count = 4
        edges = [i / count for i in range(count + 1)]
        measures = [math.pi * (edges[i + 1] ** 2 - edges[i] ** 2)
                    for i in range(count)]
        field = g4engine.Field(edges, [1.0, 2.0, 3.0, 4.0], "total",
                              measures=measures)
        for target in ([0, 0.5, 1.0], [0, 1.0], [i / 5 for i in range(6)]):
            with self.subTest(edges=target):
                self.assertAlmostEqual(field.remap(target).reduce(), 10.0,
                                       places=12)

    def test_a_cell_holding_nothing_is_refused(self):
        trouble = g4engine.Field([0, 0.5, 1.0], [1.0, 2.0], "local",
                                 measures=[1.0, 0.0]).problems()
        self.assertTrue(trouble)
        self.assertIn("holding nothing", trouble[0])

    def test_measures_must_fit_the_cells(self):
        trouble = g4engine.Field([0, 0.5, 1.0], [1.0, 2.0], "local",
                                 measures=[1.0]).problems()
        self.assertIn("cell measures", trouble[0])


class AFieldKnowsWhichWayItRuns(unittest.TestCase):
    """The same list of numbers read in two directions is two answers."""

    def field(self, axis=None, body=None, kind="local"):
        return g4engine.Field.uniform([1.0, 2.0], kind, axis=axis, body=body)

    def test_two_fields_along_different_axes_are_refused(self):
        trouble = self.field(axis="r").compatible(self.field(axis="z"))
        self.assertTrue(trouble)
        self.assertIn("two different answers", trouble[0])

    def test_two_fields_on_different_bodies_are_refused(self):
        trouble = self.field(body="Fuel").compatible(self.field(body="Clad"))
        self.assertTrue(trouble)

    def test_a_field_that_does_not_say_agrees_with_anything(self):
        self.assertEqual(self.field().compatible(self.field(axis="r")), [])
        self.assertEqual(self.field(axis="r").compatible(self.field()), [])

    def test_a_total_and_a_local_are_never_compatible(self):
        trouble = self.field(kind="total").compatible(self.field(kind="local"))
        self.assertTrue(trouble)

    def test_the_axis_and_body_survive_a_remap_and_a_scale(self):
        field = g4engine.Field.uniform([1.0, 2.0], "local", axis="r",
                                       body="Fuel")
        for moved in (field.remap([0, 0.25, 1.0]), field.scaled(3.0)):
            self.assertEqual(moved.axis, "r")
            self.assertEqual(moved.body, "Fuel")


class AProfileMustRunTheWayTheReaderExpects(unittest.TestCase):
    """Found by coupling a real transport run to a real thermal model.

    An axial power profile was handed to a stack solving radial shells. Both
    had eight cells, so the remap succeeded and the answer looked entirely
    reasonable: the power ended up at the wrong depths and nothing said so.
    A field says which way it runs; the reader now checks.
    """

    def stack(self, **params):
        settings = {"n_nodes": 4, "length": 0.01, "geometry": "planar",
                    "area": 1e-4, "k": 3.0}
        settings.update(params)
        bar = g4system.make_block("thermal_bar", "P", settings)
        bar.configure()
        return bar

    def test_a_stack_refuses_a_profile_from_another_direction(self):
        bar = self.stack()
        axial = g4engine.Field.uniform([1.0, 2.0, 3.0, 4.0], "total", axis="z")
        bar.field_in = lambda port: axial if port == "q_in" else None
        with self.assertRaises(g4system.SystemError) as caught:
            bar.heating({"q_in": 10.0})
        message = str(caught.exception)
        self.assertIn("'z'", message)
        self.assertIn("depth", message)

    def test_a_profile_along_its_own_direction_is_used(self):
        bar = self.stack()
        through = g4engine.Field.uniform([1.0, 2.0, 3.0, 4.0], "total",
                                         axis="depth")
        bar.field_in = lambda port: through if port == "q_in" else None
        self.assertEqual(bar.heating({"q_in": 10.0}), [1.0, 2.0, 3.0, 4.0])

    def test_a_profile_that_does_not_say_is_taken_as_given(self):
        """The normalised line stays usable; only a stated clash is refused."""
        bar = self.stack()
        quiet = g4engine.Field.uniform([1.0, 2.0, 3.0, 4.0], "total")
        bar.field_in = lambda port: quiet if port == "q_in" else None
        self.assertEqual(bar.heating({"q_in": 10.0}), [1.0, 2.0, 3.0, 4.0])

    def test_a_shape_engine_refuses_an_input_from_another_direction(self):
        adapter = g4engine.AnalyticAdapter(
            "thermal", produces=["temperature"], needs=["heat_source"],
            shapes={"temperature": ("300 + heat_source", "local")}, cells=4,
            shape_axis="z")
        adapter.prepare()
        wrong = g4engine.Field.uniform([1.0, 2.0, 3.0, 4.0], "total",
                                       axis="depth")
        answer = adapter.evaluate(g4engine.Request(
            wants=[("temperature", REGION)], regions=[],
            fields={"heat_source": {REGION: wrong}}))
        self.assertTrue(answer.errors)
        self.assertIn("two different bodies", " ".join(answer.errors))

    def test_and_declares_the_direction_of_what_it_produces(self):
        adapter = g4engine.AnalyticAdapter(
            "thermal", produces=["temperature"], needs=[],
            shapes={"temperature": ("300 + 10 * x", "local")}, cells=4,
            shape_axis="z")
        adapter.prepare()
        answer = adapter.evaluate(g4engine.Request(
            wants=[("temperature", REGION)], regions=[]))
        field = answer.fields[("temperature", REGION)]
        self.assertEqual(field.axis, "z")
        self.assertEqual(field.body, REGION)


class RelaxingAFieldKeepsWhatItIs(unittest.TestCase):
    """Also found by that run: damping rebuilt the field and lost its identity.

    A coupling sweep relaxes a field towards its previous value. Rebuilding it
    from the numbers alone dropped the cell measures and the direction, so a
    volume average quietly became a length one and a profile stopped saying
    which way it ran - both only after the first sweep, which is the hardest
    kind of change to notice.
    """

    def looped(self):
        model = g4system.System("relaxed")
        source = engine("source", ["heat_source"],
                        shapes={"heat_source": ("1 + 3 * x", "total")}, cells=4)
        source.adapter.shape_axis = "z"
        source.adapter._needs = ["temperature"]
        source.adapter.shapes = {
            "heat_source": ("1 + 3 * x + 0 * temperature", "total")}
        model.add(source)
        thermal = engine("thermal", ["temperature"], needs=["heat_source"],
                         shapes={"temperature": ("560 + 8 * heat_source",
                                                 "local")}, cells=4)
        thermal.adapter.shape_axis = "z"
        model.add(thermal)
        model.connect("source", port("heat_source"), "thermal",
                      port("heat_source"))
        model.connect("thermal", port("temperature"), "source",
                      port("temperature"))
        model.solver.update(dict(t_end=1.0, dt=1.0, coupling="picard",
                                 coupling_tol=1e-10, coupling_iters=200,
                                 coupling_relax=0.4))
        return model

    def test_the_direction_survives_every_sweep(self):
        model = self.looped()
        result = model.run()
        self.assertGreater(result.coupling_effort()[0], 1)
        for name in ("source", "thermal"):
            for field in model.blocks[name].field_out.values():
                self.assertEqual(field.axis, "z")
                self.assertEqual(field.body, REGION)

    def test_and_so_do_the_cell_measures(self):
        model = self.looped()
        # Give the source real measures, as a curved body's cells would have.
        original = model.blocks["source"].adapter.evaluate

        def measured(request, ctx=None):
            answer = original(request, ctx)
            for key, field in answer.fields.items():
                answer.fields[key] = g4engine.Field(
                    field.edges, field.values, field.kind,
                    measures=[1.0, 3.0, 5.0, 7.0], axis=field.axis,
                    body=field.body)
            return answer

        model.blocks["source"].adapter.evaluate = measured
        model.run()
        carried = model.blocks["source"].field_out[port("heat_source")]
        self.assertEqual(carried.measures, [1.0, 3.0, 5.0, 7.0])


class TheProtocolCarriesThem(unittest.TestCase):

    def response(self, payload):
        return g4engine.Response.from_dict(dict(payload, protocol="g4exchange/1"))

    def test_a_field_arrives_and_brings_its_own_scalar(self):
        answer = self.response({"fields": {"heat_source": {"Core": {
            "edges": [0, 0.5, 1.0], "values": [3.0, 7.0], "kind": "total"}}}})
        self.assertEqual(answer.errors, [])
        self.assertAlmostEqual(answer.values[("heat_source", "Core")], 10.0)
        self.assertEqual(answer.fields[("heat_source", "Core")].values, [3.0, 7.0])

    def test_a_field_and_a_value_that_disagree_are_refused(self):
        """The unit mistake this is really guarding against."""
        answer = self.response({
            "values": {"heat_source": {"Core": 10.0}},
            "fields": {"heat_source": {"Core": {
                # watts per cell reported as if it were a local density
                "edges": [0, 0.5, 1.0], "values": [3.0, 7.0], "kind": "local"}}}})
        self.assertTrue(answer.errors)
        self.assertIn("wrong units", " ".join(answer.errors))

    def test_a_field_and_a_value_that_agree_are_kept(self):
        answer = self.response({
            "values": {"heat_source": {"Core": 10.0}},
            "fields": {"heat_source": {"Core": {
                "edges": [0, 0.5, 1.0], "values": [3.0, 7.0], "kind": "total"}}}})
        self.assertEqual(answer.errors, [])

    def test_a_malformed_field_is_named_not_ignored(self):
        answer = self.response({"fields": {"heat_source": {"Core": {
            "edges": [0, 1.0], "values": [1.0, 2.0], "kind": "total"}}}})
        self.assertTrue(answer.errors)
        self.assertIn("heat_source@Core", " ".join(answer.errors))

    def test_measures_and_direction_survive_the_journey(self):
        field = g4engine.Field([0, 0.5, 1.0], [1.0, 3.0], "local",
                               measures=[0.25, 0.75], axis="r", body="Fuel")
        again = g4engine.Field.from_dict(field.to_dict())
        self.assertEqual(again.measures, [0.25, 0.75])
        self.assertEqual(again.axis, "r")
        self.assertEqual(again.body, "Fuel")
        self.assertAlmostEqual(again.reduce(), field.reduce())

    def test_a_field_with_nothing_to_add_travels_as_it_always_did(self):
        """The normalised line stays a supported special case."""
        payload = g4engine.Field.uniform([1.0, 2.0], "total").to_dict()
        self.assertEqual(sorted(payload), ["edges", "kind", "values"])

    def test_a_request_carries_fields_through_json(self):
        field = g4engine.Field.uniform([1.0, 3.0], "total")
        request = g4engine.Request(wants=[("temperature", "Core")], regions=[],
                                   fields={"heat_source": {"Core": field}})
        payload = request.to_dict()
        self.assertEqual(payload["fields"]["heat_source"]["Core"]["kind"], "total")
        self.assertEqual(payload["fields"]["heat_source"]["Core"]["values"],
                         [1.0, 3.0])


class AFormulaCanHaveAShape(unittest.TestCase):

    def test_a_shape_defines_its_quantity_and_its_total(self):
        block = engine("source", ["heat_source"], cells=4,
                       shapes={"heat_source": ("1 + 3 * x", "total")})
        block.adapter.prepare()
        block.configure()
        block.advance(0.0, 1.0, {}, g4system.RunContext())
        field = block.field_for("heat_source", REGION)
        self.assertEqual(len(field.values), 4)
        # 1 + 3x at cell middles 0.125, 0.375, 0.625, 0.875
        self.assertAlmostEqual(field.values[0], 1.375)
        self.assertAlmostEqual(field.values[-1], 3.625)
        self.assertAlmostEqual(block._held[port("heat_source")], field.reduce())

    def test_declaring_a_value_and_a_shape_for_one_quantity_is_refused(self):
        block = engine("both", ["heat_source"], cells=4,
                       formulas={"heat_source": "10"},
                       shapes={"heat_source": ("1 + x", "total")})
        with self.assertRaises(g4system.SystemError) as caught:
            block.adapter.prepare()
        self.assertIn("Declare one", str(caught.exception))

    def test_a_shape_with_no_cells_is_refused(self):
        block = engine("nocells", ["heat_source"],
                       shapes={"heat_source": ("1 + x", "total")})
        with self.assertRaises(g4system.SystemError):
            block.adapter.prepare()


class TwoEnginesExchangingAShape(unittest.TestCase):
    """The point of all of it: a gradient that survives the journey.

    A source engine reports a power that is four times higher at one end than
    the other. A thermal engine turns power into temperature cell by cell. The
    answer that matters is not the body's average temperature - which the old
    scalar exchange would have given correctly - but that the far end comes
    out hotter than the near end at all.
    """

    def model(self, cells_out=4, cells_in=4):
        model = g4system.System("gradient")
        model.add(engine("source", ["heat_source"], cells=cells_out,
                         shapes={"heat_source": ("1 + 3 * x", "total")}))
        model.add(engine("thermal", ["temperature"], needs=["heat_source"],
                         cells=cells_in,
                         shapes={"temperature": ("300 + 20 * heat_source",
                                                 "local")}))
        model.connect("source", port("heat_source"),
                      "thermal", port("heat_source"))
        model.solver.update(dict(t_end=1.0, dt=1.0))
        return model

    def compiled(self, model):
        """Install the field wiring the compiler would install."""
        for block in model.blocks.values():
            if isinstance(block, g4engine.EngineBlock):
                block.field_in = (lambda p, _b=block: self._source_field(model, _b, p))
        return model

    @staticmethod
    def _source_field(model, block, port_name):
        connection = model.connection_into(block.name, port_name)
        if connection is None:
            return None
        source = model.blocks.get(connection.src)
        return getattr(source, "field_out", {}).get(connection.src_port)

    def test_the_far_end_comes_out_hotter(self):
        model = self.compiled(self.model())
        model.run()
        field = model.blocks["thermal"].field_for("temperature", REGION)
        self.assertEqual(len(field.values), 4)
        self.assertGreater(field.values[-1], field.values[0])
        # 1 + 3x summed over four cells is 10; each cell carries its own share.
        source = model.blocks["source"].field_for("heat_source", REGION)
        self.assertAlmostEqual(source.reduce(), 10.0)
        for expected, got in zip(source.values, field.values):
            self.assertAlmostEqual(got, 300 + 20 * expected)

    def test_the_shape_survives_a_change_of_cell_count(self):
        """Different discretisations, same total, same hot end."""
        coarse = self.compiled(self.model(cells_out=4, cells_in=3))
        coarse.run()
        source = coarse.blocks["source"].field_for("heat_source", REGION)
        thermal = coarse.blocks["thermal"].field_for("temperature", REGION)
        self.assertAlmostEqual(source.reduce(), 10.0)
        self.assertEqual(len(thermal.values), 3)
        self.assertGreater(thermal.values[-1], thermal.values[0])
        # The power the thermal engine saw is the power that was sent.
        moved = source.remap([0, 1 / 3, 2 / 3, 1.0])
        self.assertAlmostEqual(moved.reduce(), 10.0, places=12)
        for expected, got in zip(moved.values, thermal.values):
            self.assertAlmostEqual(got, 300 + 20 * expected)

    def test_the_scalar_port_still_carries_the_body_average(self):
        """An engine that knows nothing of fields loses nothing."""
        model = self.compiled(self.model())
        result = model.run()
        field = model.blocks["thermal"].field_for("temperature", REGION)
        self.assertAlmostEqual(result.final("thermal." + port("temperature")),
                               field.reduce())

    def test_without_a_shape_the_lumped_answer_is_what_arrives(self):
        """No producer field: every cell sees the body's one number."""
        model = g4system.System("lumped source")
        model.add(engine("source", ["heat_source"],
                         formulas={"heat_source": "10"}))
        model.add(engine("thermal", ["temperature"], needs=["heat_source"],
                         cells=4,
                         shapes={"temperature": ("300 + 20 * heat_source",
                                                 "local")}))
        model.connect("source", port("heat_source"),
                      "thermal", port("heat_source"))
        model.solver.update(dict(t_end=1.0, dt=1.0))
        self.compiled(model).run()
        field = model.blocks["thermal"].field_for("temperature", REGION)
        self.assertEqual(field.values, [500.0] * 4)


class ThroughTheCompiler(unittest.TestCase):
    """The wiring is the compiler's job, and it must follow the scalar edges."""

    def study(self):
        import g4gen
        import g4molecule
        import g4regions
        import g4study
        config = g4gen.default_config()
        config["volumes"] = [{
            "name": "Core", "shape": "box", "mother": "World", "unit": "m",
            "params": {"half_x": .5, "half_y": .5, "half_z": .5},
            "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
            "material": "G4_WATER", "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(config)
        spec.regions["Core"].mixture = g4molecule.material("Light water").mixture()
        study = g4study.Study("Field exchange")
        study.schedule.update(t_end=1, dt=1)
        study.engine_uses = [
            g4study.EngineUse("openmc", usage="per_step",
                              produces=["heat_source"],
                              params={"cells": 4,
                                      "shapes": {"heat_source": ["1 + 3 * x", "total"]},
                                      "formulas": {}}),
            g4study.EngineUse("cfd", usage="per_step", produces=["temperature"],
                              params={"needs": ["heat_source"], "cells": 4,
                                      "shapes": {"temperature": ["300 + 20 * heat_source", "local"]},
                                      "formulas": {}}),
        ]
        return study, spec

    def test_a_field_reaches_the_next_engine_through_a_compiled_study(self):
        study, spec = self.study()
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)
        plan.run()
        thermal = next(b for b in plan.engines.values()
                       if b.adapter.produces() == ["temperature"])
        field = thermal.field_for("temperature", "Core")
        self.assertIsNotNone(field, "the shape did not cross the compiler")
        self.assertEqual(len(field.values), 4)
        self.assertGreater(field.values[-1], field.values[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
