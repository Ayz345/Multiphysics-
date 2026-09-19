"""
Every shape travels on a wire - roadmap stage 5b.

    python tests/test_explicit_shapes.py

A number and the distribution behind it are one measurement at two ranks, and
since stage 2 each has had a port of its own. The distribution still had a
second way to travel: a block could be handed a lookup (`field_in`) that
followed the number's wire back and read whatever shape the producer had
parked beside it (`field_out`), and the coupled model could ask an engine for
its shape directly when a surrogate had carried the number (`field_providers`).
None of that was declared, and none of it was checked. It is gone, and what it
carried arrives on declared profile ports:

1. **Nothing in production reads the side channel.** No module names it.
2. **The conduction bar takes its heating shape from a port** - `q_in.profile`
   beside `q_in` - and a lookup installed the old way is not read.
3. **A hand-built system gets a wire for the shape beside the number**, derived
   when it is checked, visible among its connections, and never written into a
   saved file - so a system saved before this change runs as it did, and the
   shape reaches the reader on a wire the rank checks see.
4. **A compiled study wires the shape from the engine whose surrogate carries
   the number** - one engine, for both. The lookup it replaces took the number
   from the first engine producing a quantity and the shape from the last.
5. **Between calls the shape follows the surrogate's number.** An engine
   answers at a macro boundary with a number and the shape behind it; between
   boundaries its surrogate moves the number. The shape handed on is the
   engine's last shape scaled to the surrogate's number, so the two reduce to
   the same watts at every evaluation, and at a boundary the factor is one.

Needs no solver.
"""

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4blocks  # noqa: F401  (registers the block types)
import g4engine
import g4system

REGION = "Core"


def port(quantity):
    return f"{quantity}@{REGION}"


def shape_port(quantity):
    return g4system.profile_port_name(quantity, REGION)


def engine(name, produces, needs=(), formulas=None, shapes=None, cells=0):
    adapter = g4engine.AnalyticAdapter(
        name + "_adapter", produces=produces, needs=list(needs),
        formulas=formulas or {}, shapes=shapes or {}, cells=cells)
    return g4engine.EngineBlock(name, adapter, "per_step", regions=[REGION],
                                wants=[(q, REGION) for q in produces])


def bar(cells=4, **params):
    settings = {"n_nodes": cells, "length": 0.01, "geometry": "planar",
                "area": 1e-4, "k": 3.0}
    settings.update(params)
    made = g4system.make_block("thermal_bar", "P", settings)
    made.configure()
    return made


# ---------------------------------------------------------------------------
# 1. Nothing in production reads it
# ---------------------------------------------------------------------------

class NothingReadsTheSideChannel(unittest.TestCase):

    NAMES = re.compile(r"\b(field_in|field_out|field_providers|field_for_port|"
                       r"_field_reader|_wire_fields|_relax_fields|_fields_of)\b")

    def test_no_module_of_the_app_names_it(self):
        """Read the source rather than trust a docstring that says so."""
        found = []
        for leaf in sorted(os.listdir(ROOT)):
            if not leaf.endswith(".py"):
                continue
            with open(os.path.join(ROOT, leaf), encoding="utf-8") as handle:
                for number, line in enumerate(handle, 1):
                    if self.NAMES.search(line):
                        found.append(f"{leaf}:{number}: {line.strip()}")
        self.assertEqual(found, [], "\n".join(found[:20]))


# ---------------------------------------------------------------------------
# 2. The bar takes its shape from a port
# ---------------------------------------------------------------------------

class TheBarTakesItsShapeFromAPort(unittest.TestCase):

    def test_it_declares_one_beside_the_number(self):
        spec = bar().input_spec("q_in.profile")
        self.assertIsNotNone(spec, "no profile input beside q_in")
        self.assertEqual((spec.rank, spec.support, spec.quantity, spec.unit),
                         ("profile", "body", "power", "W"))

    def test_a_shape_on_it_is_placed_cell_by_cell(self):
        shape = g4engine.Field.uniform([1.0, 2.0, 3.0, 4.0], "total")
        self.assertEqual(bar().heating({"q_in": 10.0, "q_in.profile": shape}),
                         [1.0, 2.0, 3.0, 4.0])

    def test_nothing_on_it_is_the_number_by_volume(self):
        shares = bar().heating({"q_in": 10.0, "q_in.profile": None})
        for share in shares:
            self.assertAlmostEqual(share, 2.5, places=12)

    def test_a_lookup_installed_the_old_way_is_not_read(self):
        """The old route, attempted: it must change nothing."""
        made = bar()
        shape = g4engine.Field.uniform([1.0, 2.0, 3.0, 4.0], "total")
        made.field_in = lambda name: shape if name == "q_in" else None
        for share in made.heating({"q_in": 10.0}):
            self.assertAlmostEqual(share, 2.5, places=12)


# ---------------------------------------------------------------------------
# 3. A hand-built system: a wire for the shape, beside the number
# ---------------------------------------------------------------------------

class AHandBuiltSystemGetsAWireForTheShape(unittest.TestCase):
    """What `System._wire_fields` did by lookup, done by connection."""

    def model(self, scale=1.0, offset=0.0):
        model = g4system.System("gradient")
        model.add(engine("source", ["heat_source"], cells=4,
                         shapes={"heat_source": ("1 + 3 * x", "total")}))
        model.add(engine("thermal", ["temperature"], needs=["heat_source"],
                         cells=4,
                         shapes={"temperature": ("300 + 20 * heat_source",
                                                 "local")}))
        model.connect("source", port("heat_source"), "thermal",
                      port("heat_source"), scale=scale, offset=offset)
        model.solver.update(dict(t_end=1.0, dt=1.0))
        return model

    def test_checking_it_derives_the_wire(self):
        model = self.model()
        self.assertEqual(model.validate(), [])
        wire = model.connection_into("thermal", shape_port("heat_source"))
        self.assertIsNotNone(wire, "the shape has no wire of its own")
        self.assertEqual((wire.src, wire.src_port),
                         ("source", shape_port("heat_source")))
        self.assertTrue(wire.derived)

    def test_the_shape_arrives_on_it(self):
        model = self.model()
        model.run()
        field = model.blocks["thermal"].field_for("temperature", REGION)
        self.assertEqual(len(field.values), 4)
        self.assertGreater(field.values[-1], field.values[0])

    def test_a_scaled_number_scales_its_shape(self):
        seen = {}
        model = self.model(scale=2.0)
        original = model.blocks["thermal"].adapter.evaluate

        def watching(request, ctx=None):
            seen["shape"] = request.fields.get("heat_source", {}).get(REGION)
            return original(request, ctx)

        model.blocks["thermal"].adapter.evaluate = watching
        model.run()
        sent = model.blocks["source"].field_for("heat_source", REGION)
        self.assertAlmostEqual(seen["shape"].reduce(), 2.0 * sent.reduce(),
                               places=12)

    def test_a_wire_with_an_offset_carries_the_number_only(self):
        """A constant added to every cell of a total is invented once per cell."""
        model = self.model(offset=1.0)
        model.validate()
        self.assertIsNone(model.connection_into("thermal",
                                                shape_port("heat_source")))

    def test_a_shape_wired_by_hand_is_left_as_it_is(self):
        model = self.model()
        model.connect("source", shape_port("heat_source"), "thermal",
                      shape_port("heat_source"))
        model.validate()
        wire = model.connection_into("thermal", shape_port("heat_source"))
        self.assertFalse(wire.derived)
        self.assertEqual(sum(1 for c in model.connections
                             if c.dst_port == shape_port("heat_source")), 1)

    def test_taking_the_number_away_takes_its_shape(self):
        model = self.model()
        model.validate()
        model.disconnect("thermal", port("heat_source"))
        model.validate()
        self.assertIsNone(model.connection_into("thermal",
                                                shape_port("heat_source")))

    def test_the_derived_wire_is_not_written_into_a_saved_file(self):
        """So a file saved today reads the same as one saved before."""
        model = self.model()
        model.validate()
        written = model.to_dict()["connections"]
        self.assertEqual([(c["src_port"], c["dst_port"]) for c in written],
                         [(port("heat_source"), port("heat_source"))])

    def test_into_a_conduction_bar_as_well(self):
        """The bar's own number and shape are `q_in` and `q_in.profile`."""
        model = g4system.System("into a bar")
        model.add(engine("source", ["heat_source"], cells=4,
                         shapes={"heat_source": ("1 + 3 * x", "total")}))
        model.add(g4system.make_block("thermal_bar", "wall", {
            "n_nodes": 4, "length": 0.01, "area": 1e-4, "k": 3.0}))
        model.connect("source", port("heat_source"), "wall", "q_in")
        model.validate()
        wire = model.connection_into("wall", "q_in.profile")
        self.assertIsNotNone(wire)
        self.assertEqual(wire.src_port, shape_port("heat_source"))


# ---------------------------------------------------------------------------
# 4 and 5. A compiled study: one engine for the number and the shape
# ---------------------------------------------------------------------------

def pellet_study(*uses, cells=8):
    """A heated block solved as a stack, fed by engines and no coupling wire."""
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
    spec.regions["Fuel"].temperature = 300.0
    study = g4study.Study("A shape behind a surrogate's number")
    study.domains.append(g4study.Domain(
        "heat", "stack_1d", where=["Fuel"],
        params={"right_temperature": 300.0, "nodes": cells}))
    study.goals = [g4study.Goal(quantity="temperature", where=["Fuel"])]
    study.engine_uses = [g4study.EngineUse(
        "openmc", usage="per_step", produces=["heat_source"],
        params=dict(params, needs=[])) for params in uses]
    study.schedule.update(t_end=20000.0, dt=2000.0, integrator="ros2")
    return study, spec


PEAKED = {"cells": 8, "shapes": {"heat_source": [
    "1000 * (1 + 6 * exp(-20 * x))", "total"]}}
FLAT = {"cells": 8, "shapes": {"heat_source": ["1000", "total"]}}
SHAPE = g4system.profile_port_name("heat_source", "Fuel")


def compiled(*uses):
    import g4compile
    study, spec = pellet_study(*uses)
    plan = g4compile.compile_study(study, spec)
    return plan


class TheSurrogatePathIsAWire(unittest.TestCase):

    def test_the_shape_behind_a_surrogate_has_a_wire(self):
        plan = compiled(PEAKED)
        self.assertTrue(plan.wired(), plan.problems)
        wire = plan.model.connection_into("model", SHAPE)
        self.assertIsNotNone(wire, "the model's shape input is fed by nothing")
        engine_block = next(iter(plan.engines.values()))
        self.assertEqual((wire.src, wire.src_port), (engine_block.name, SHAPE))

    def test_and_the_model_has_nowhere_else_to_look(self):
        plan = compiled(PEAKED)
        self.assertFalse(hasattr(plan.coupled, "field_providers"))

    def test_two_engines_heating_one_body_are_refused(self):
        """The number is the first engine's, so the shape is too - and the
        pair is refused, since nothing adds the second one's.

        With a second engine producing the same quantity in the same body,
        the model's number comes from the first one's surrogate. The lookup
        this replaced gave the shape to whichever engine was registered last,
        so the peaked engine's watts were placed by the flat one's cells. This
        test then pinned that the pair ran as the first engine alone; stage
        5c's third review (R3-F1) found the second engine's watts reached
        nothing, so the pair is now refused at compile time, naming both.
        """
        pair = compiled(PEAKED, FLAT)
        first = list(pair.engines.values())[0]
        self.assertEqual(pair.model.connection_into("model", SHAPE).src,
                         first.name)
        self.assertFalse(pair.ready())
        self.assertIn("nothing here adds two engines' heat_source together",
                      " ".join(pair.problems))


class BetweenCallsTheShapeFollowsTheNumber(unittest.TestCase):
    """How a surrogate's number and an engine's shape stay one answer."""

    def setUp(self):
        plan = compiled(PEAKED)
        self.assertTrue(plan.wired(), plan.problems)
        self.model = plan.coupled
        key = ("heat_source", "Fuel")
        warm = ("temperature", "Fuel")
        stand_in = g4engine.Surrogate("engine", produces=["heat_source"],
                                      needs=["temperature"], regions=["Fuel"])
        stand_in.values = {key: 100.0}
        stand_in.basis = {warm: 300.0}
        stand_in.slopes = {(key, warm): 2.0}
        stand_in.last_span = {key: 1e9}
        stand_in.samples = 2
        self.model.surrogates = [stand_in]
        self.shape = g4engine.Field([0, 0.25, 0.5, 0.75, 1.0],
                                    [10.0, 20.0, 30.0, 40.0], "total",
                                    axis="depth", body="Fuel")

    def handed_on(self, temperature):
        self.model._live_cache = {("temperature", "Fuel"): temperature}
        return self.model.shape_of({SHAPE: self.shape}, "heat_source", "Fuel")

    def test_at_the_call_it_is_what_the_engine_sent(self):
        self.assertIs(self.handed_on(300.0), self.shape)

    def test_between_calls_it_carries_the_surrogate_s_watts(self):
        moved = self.handed_on(310.0)                  # 100 + 2 * 10 = 120 W
        self.assertAlmostEqual(moved.reduce(), 120.0, places=12)

    def test_in_the_engine_s_proportions(self):
        moved = self.handed_on(310.0)
        for now, then in zip(moved.values, self.shape.values):
            self.assertAlmostEqual(now / then, 1.2, places=12)
        self.assertEqual((moved.axis, moved.body, moved.edges),
                         (self.shape.axis, self.shape.body, self.shape.edges))

    def test_a_shape_of_nothing_is_not_scaled_into_something(self):
        """An engine that sent no watts gave no proportions to keep."""
        self.model.surrogates[0].values = {("heat_source", "Fuel"): 0.0}
        empty = g4engine.Field.uniform([0.0, 0.0, 0.0, 0.0], "total")
        self.model._live_cache = {("temperature", "Fuel"): 310.0}
        self.assertIs(self.model.shape_of({SHAPE: empty}, "heat_source", "Fuel"),
                      empty)

    def test_no_shape_is_no_shape(self):
        self.model._live_cache = {("temperature", "Fuel"): 310.0}
        self.assertIsNone(self.model.shape_of({}, "heat_source", "Fuel"))


class AtACallTheShapeHandedOnIsTheShapeSent(unittest.TestCase):
    """Stage 5b's rule, in a relaxed loop (roadmap stage 5c).

    Between calls the model scales an engine's last shape by the surrogate's
    number over the number the engine sent with it. At a call that ratio has
    to be exactly one, so the shape handed on is the shape sent. In a relaxed
    loop it was not: the surrogate was fitted to the raw answer while the
    port and the record held the relaxed one (problems_stage5c.md, F1).
    """

    def compiled(self, usage, relax):
        import g4compile
        import g4gen
        import g4molecule
        import g4regions
        import g4study
        config = g4gen.default_config()
        config["volumes"] = [{
            "name": "Fuel", "shape": "tube", "mother": "World", "unit": "cm",
            "params": {"rmax": 0.41, "half_z": 0.63},
            "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
            "material": "G4_WATER", "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(config)
        spec.regions["Fuel"].mixture = g4molecule.Mixture(
            [(g4molecule.lookup("UO2"), 1)], density=10.4)
        study = g4study.Study("a relaxed loop of two engines")
        study.goals = [g4study.Goal(quantity="temperature", where=["Fuel"])]
        study.engine_uses = [
            g4study.EngineUse(
                "analytic", usage=usage, produces=["heat_source"],
                params={"shapes": {"heat_source": [
                    "(250.0 + 0.125*neutron_flux)*(0.5+x)", "total"]},
                    "cells": 4, "needs": ["neutron_flux"]}),
            g4study.EngineUse(
                "analytic", usage=usage, produces=["neutron_flux"],
                params={"formulas": {"neutron_flux": "200.0 + 0.8*heat_source_Fuel"},
                        "needs": ["heat_source"]}),
        ]
        study.schedule.update(t_end=2, dt=1)
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)
        plan.model.solver.update(coupling="picard", coupling_relax=relax,
                                 coupling_tol=1e-3, coupling_iters=200)
        result = plan.run()
        heat = next(n for n, b in plan.model.blocks.items()
                    if b.output_spec("heat_source@Fuel") is not None)
        coupled = plan.model.blocks["model"]
        sent = result.final(f"{heat}.heat_source@Fuel")
        shape = result.field_series(f"{heat}.heat_source.profile@Fuel")[-1][1]
        now = coupled.input({}, "heat_source", "Fuel")
        handed = coupled.shape_of({"heat_source.profile@Fuel": shape},
                                  "heat_source", "Fuel")
        return sent, now, shape, handed

    def test_the_ratio_is_exactly_one_in_a_relaxed_loop(self):
        for usage in ("precompute", "per_step"):
            sent, now, shape, handed = self.compiled(usage, 0.5)
            self.assertEqual(now / sent, 1.0, usage)
            self.assertEqual(list(handed.values), list(shape.values), usage)


if __name__ == "__main__":
    loaded = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(loaded)
    if outcome.wasSuccessful():
        print("\nEVERY SHAPE ON A WIRE")
    sys.exit(0 if outcome.wasSuccessful() else 1)
