"""
A port that says what shape it carries, and a wire that will not guess.

    python tests/test_typed_ports.py

Roadmap stage 2. Until now every port carried one number, and a distribution
travelled beside it on a side channel nothing declared: a consumer that knew
to ask could find the shape behind a number, and one that did not got the
number and never knew there had been more. Nothing could refuse a profile
arriving where a number was expected, because nothing could tell the two apart.

A port now has a rank. What is pinned here:

1. **A profile travels whole, between everything that has one.** The
   coupled model publishes a stack's temperature cells on a port of their own;
   an engine publishes whatever shape it answered with; the model takes a heat
   profile where a domain can place one. Each consumer receives the cells - the
   same numbers, their measures, their direction - with nothing reduced on the
   way, and each case is checked with the old side channel shut, so a shape
   that arrives can only have come down its own wire.
2. **A wire that would have to invent a rule is refused.** A profile into a
   number needs its reduction named on the wire; a number into a profile has no
   rule at all; an offset, two quantities or two directions are refused.
3. **The machinery that moves values treats a profile as a value.** It crosses
   an algebraic loop, converges inside an iterated coupling, is written into a
   restart record and read back from one, and is recorded as a field rather
   than as a series of numbers it does not have.
4. **What the stage 2 review found** (`problems.md`, 15 September 2026). A
   field is held to the direction its ports declare, not only the ports to
   each other; a required profile that its producer was asked for and did not
   send stops the run; an iterate that changes its body, direction, kind or
   cell measures is not reported as settled; and a reduction checks the field
   it reduces.
"""

import json
import math
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4blocks  # noqa: F401  (registers the block types)
import g4compile
import g4engine
import g4regions
import g4study
import g4system
from g4system import Block, Port, profile_port_name

Field = g4engine.Field
PROFILE = profile_port_name("temperature", "Wall")


def plate(nodes=20):
    """The shipped cooled plate, whose wall is solved as a stack of cells."""
    with open(os.path.join(ROOT, "studies", "27_converge_plate.json"),
              encoding="utf-8") as handle:
        data = json.load(handle)
    for domain in data["domains"]:
        if domain["capability"] == "heat":
            domain["params"]["nodes"] = nodes
    plan = g4compile.compile_study(g4study.Study.from_dict(data),
                                   g4regions.SystemSpec.from_dict(data["model"]))
    if not plan.wired():
        raise AssertionError("; ".join(plan.problems))
    return plan, data["schedule"]["dt"]


# ---------------------------------------------------------------------------
# Small blocks
# ---------------------------------------------------------------------------

class Hottest(Block):
    """Reads a profile whole, and makes its own reduction of it: the peak."""
    TYPE = "test_hottest"
    FEEDTHROUGH = "all"
    INPUTS = (Port("cells", "temperature", "K", rank="profile", frame="depth"),)
    OUTPUTS = (Port("peak", "temperature", "K"), Port("cell", "signal", ""))
    received = None

    def outputs(self, t, y, u):
        self.received = u["cells"]
        if self.received is None:
            return {"peak": 0.0, "cell": -1.0}
        peak = max(self.received.values)
        return {"peak": peak, "cell": float(self.received.values.index(peak))}


class Recorder(g4engine.Adapter):
    """An engine that needs a temperature, and keeps exactly what it was sent."""
    ID = "test_recorder"
    NEEDS = ("temperature",)
    PRODUCES = ()

    def __init__(self):
        super().__init__("recorder")
        self.seen = []

    def evaluate(self, request, ctx=None):
        self.seen.append((request.t0, dict(request.inputs), dict(request.fields)))
        return g4engine.Response({})


class Cells(Block):
    """A temperature profile out of nowhere: three uneven cells along depth."""
    TYPE = "test_cells"
    FEEDTHROUGH = "none"
    OUTPUTS = (Port("out", "temperature", "K", rank="profile", frame="depth"),)

    def outputs(self, t, y, u):
        return {"out": Field.uniform([300.0, 500.0, 400.0], "local",
                                     measures=[1.0, 1.0, 2.0], axis="depth")}


class Amounts(Block):
    """Watts in each of three cells."""
    TYPE = "test_amounts"
    FEEDTHROUGH = "none"
    OUTPUTS = (Port("out", "heat_source", "W", rank="profile"),)

    def outputs(self, t, y, u):
        return {"out": Field.uniform([10.0, 20.0, 30.0], "total")}


def number(quantity="temperature", unit="K"):
    class Number(Block):
        TYPE = "test_number"
        FEEDTHROUGH = "all"
        INPUTS = (Port("x", quantity, unit),)
        OUTPUTS = (Port("y", quantity, unit),)

        def outputs(self, t, y, u):
            return {"y": u["x"]}
    return Number("number")


def reader(frame="depth", quantity="temperature"):
    class Reader(Block):
        TYPE = "test_reader"
        FEEDTHROUGH = "all"
        INPUTS = (Port("p", quantity, "K", rank="profile", frame=frame),)
        OUTPUTS = (Port("n", "signal", ""),)
        received = None

        def outputs(self, t, y, u):
            self.received = u["p"]
            return {"n": 0.0 if u["p"] is None else float(len(u["p"].values))}
    return Reader("reader")


def wired(source, src_port, target, dst_port, **wire):
    system = g4system.System("wire")
    system.add(source)
    system.add(target)
    system.connect(source.name, src_port, target.name, dst_port, **wire)
    system.solver.update(t_end=1.0, dt=1.0)
    return system


class Spread(Block):
    """One number in, a profile out, at the same instant."""
    TYPE = "test_spread"
    FEEDTHROUGH = "all"
    INPUTS = (Port("level", "temperature", "K"),)
    OUTPUTS = (Port("cells", "temperature", "K", rank="profile", frame="depth"),)

    def outputs(self, t, y, u):
        level = u["level"]
        return {"cells": Field.uniform([level, 2.0 * level, 3.0 * level],
                                       "local", axis="depth")}


class Settle(Block):
    """A profile in, one number out: a quarter of its mean, plus fifty.

    Against Spread the fixed point is a level of 100 K, since the mean of
    (L, 2L, 3L) is 2L and a quarter of that plus fifty is L only there.
    """
    TYPE = "test_settle"
    FEEDTHROUGH = "all"
    INPUTS = (Port("cells", "temperature", "K", rank="profile", frame="depth"),)
    OUTPUTS = (Port("level", "temperature", "K"),)

    def outputs(self, t, y, u):
        cells = u["cells"]
        return {"level": 100.0 if cells is None else 0.25 * cells.reduce() + 50.0}


class MacroSpread(Spread):
    TYPE = "test_macro_spread"
    FEEDTHROUGH = "none"

    def is_macro(self):
        return True

    def repeatable(self):
        return True

    def advance(self, t0, t1, u, ctx):
        return self.outputs(t0, [], u)


class MacroSettle(Settle):
    TYPE = "test_macro_settle"
    FEEDTHROUGH = "none"

    def is_macro(self):
        return True

    def repeatable(self):
        return True

    def advance(self, t0, t1, u, ctx):
        return self.outputs(t0, [], u)


# ---------------------------------------------------------------------------
# 1. A profile travels whole
# ---------------------------------------------------------------------------

class AProfileTravelsWhole(unittest.TestCase):

    def test_the_model_declares_its_cells_as_a_profile_port(self):
        plan, _dt = plate()
        cells = plan.coupled.output_spec(PROFILE)
        self.assertIsNotNone(cells, "a stack publishes its cells on a port")
        self.assertEqual((cells.rank, cells.quantity, cells.unit, cells.frame,
                          cells.support),
                         ("profile", "temperature", "K", "depth", "body"))
        # The number beside it is still a number, and still where it was.
        self.assertEqual(plan.coupled.output_spec("temperature@Wall").rank,
                         "scalar")

    def test_a_block_reads_them_whole_and_finds_the_stacks_own_peak(self):
        plan, dt = plate()
        model = plan.model
        model.add(Hottest("hottest"))
        model.connect("model", PROFILE, "hottest", "cells")
        self.assertEqual(model.errors(), [])
        result = model.run(t_end=400.0, dt=dt)
        received = model.blocks["hottest"].received
        self.assertIsInstance(received, Field, "a profile, not a number")
        self.assertEqual(len(received.values), 20)
        self.assertEqual(received.axis, "depth")
        self.assertIsNotNone(received.measures)
        # The cells it read are the wall's own cells, to the last bit...
        self.assertEqual(received.values,
                         [result.final(f"model:Wall:T{i + 1}") for i in range(20)])
        # ...so the peak it found is the peak the stack reports about itself.
        self.assertEqual(result.final("hottest.peak"),
                         result.final("model.temperature_max@Wall"))

    def test_an_engine_is_sent_the_cells_and_not_their_average(self):
        plan, dt = plate()
        model, adapter = plan.model, Recorder()
        block = g4engine.EngineBlock("recorder", adapter, "per_step",
                                     regions=["Wall"], wants=[])
        model.add(block)
        plan.engines["recorder"] = block
        g4compile._wire_engine_inputs(plan)
        profile_wire = model.connection_into("recorder", PROFILE)
        self.assertIsNotNone(profile_wire, "the compiler wires the profile")
        self.assertEqual((profile_wire.src, profile_wire.src_port), ("model", PROFILE))
        self.assertIsNotNone(model.connection_into("recorder", "temperature@Wall"))
        # Take the number away. Whatever shape still arrives came down the
        # profile's own wire, not the side channel behind the number.
        model.disconnect("recorder", "temperature@Wall")
        self.assertEqual(model.errors(), [])
        result = model.run(t_end=400.0, dt=dt)
        self.assertGreaterEqual(len(adapter.seen), 4)
        history = dict(result.field_series(f"model.{PROFILE}"))
        for t0, _inputs, fields in adapter.seen:
            sent = fields["temperature"]["Wall"]
            self.assertIsInstance(sent, Field)
            self.assertEqual(len(sent.values), 20)
            if t0 in history:
                self.assertEqual(sent.values, history[t0].values, f"t = {t0}")

    def test_an_unwired_profile_input_reads_as_nothing(self):
        system = g4system.System("alone")
        system.add(Hottest("hottest"))
        system.solver.update(t_end=1.0, dt=1.0)
        result = system.run()
        self.assertIsNone(system.blocks["hottest"].received)
        self.assertEqual(result.final("hottest.cell"), -1.0)


# ---------------------------------------------------------------------------
# 2. A wire that would have to invent a rule is refused
# ---------------------------------------------------------------------------

class AWireThatWouldHaveToGuessIsRefused(unittest.TestCase):

    def refused(self, system, words):
        errors = system.errors()
        self.assertTrue(any(words in e for e in errors),
                        f"expected {words!r} among {errors}")

    def test_a_profile_into_a_number_needs_a_named_reduction(self):
        self.refused(wired(Cells("cells"), "out", number(), "x"),
                     "Say on the wire how it becomes one")

    def test_with_one_named_it_is_that_reduction(self):
        # Measures 1, 1, 2: the mean is weighted by how much body each cell is.
        for how, expected in (("mean", 400.0), ("max", 500.0), ("min", 300.0)):
            system = wired(Cells("cells"), "out", number(), "x", reduce=how)
            self.assertEqual(system.errors(), [], how)
            self.assertEqual(system.run().final("number.y"), expected, how)

    def test_and_the_wire_scales_the_number_it_made(self):
        system = wired(Cells("cells"), "out", number(), "x", reduce="max",
                       scale=2.0, offset=-1.0)
        self.assertEqual(system.run().final("number.y"), 999.0)

    def test_a_sum_of_temperatures_is_refused_when_it_is_asked_for(self):
        system = wired(Cells("cells"), "out", number(), "x", reduce="sum")
        with self.assertRaises(g4system.SystemError) as raised:
            system.run()
        self.assertIn("sum of a distribution of values", str(raised.exception))

    def test_an_amount_sums_and_its_mean_is_refused(self):
        adds = wired(Amounts("watts"), "out", number("heat_source", "W"), "x",
                     reduce="sum")
        self.assertEqual(adds.run().final("number.y"), 60.0)
        averaged = wired(Amounts("watts"), "out", number("heat_source", "W"), "x",
                         reduce="mean")
        with self.assertRaises(g4system.SystemError) as raised:
            averaged.run()
        self.assertIn("how many cells", str(raised.exception))

    def test_a_number_into_a_profile_is_refused(self):
        self.refused(wired(g4blocks.Constant("level", {"value": 300.0}), "out",
                           reader(), "p"),
                     "One number says nothing about where")

    def test_a_reduction_of_a_number_is_refused(self):
        self.refused(wired(g4blocks.Constant("level", {"value": 300.0}), "out",
                           number(), "x", reduce="mean"),
                     "already one number")

    def test_a_reduction_into_a_profile_is_refused(self):
        self.refused(wired(Cells("cells"), "out", reader(), "p", reduce="mean"),
                     "A reduction makes one number")

    def test_an_offset_on_a_profile_is_refused(self):
        self.refused(wired(Cells("cells"), "out", reader(), "p", offset=5.0),
                     "cannot cross a wire with an offset")

    def test_a_scale_on_a_profile_scales_every_cell(self):
        system = wired(Cells("cells"), "out", reader(), "p", scale=2.0)
        self.assertEqual(system.errors(), [])
        system.run()
        self.assertEqual(system.blocks["reader"].received.values,
                         [600.0, 1000.0, 800.0])

    def test_two_quantities_are_refused(self):
        self.refused(wired(Amounts("watts"), "out", reader(), "p"),
                     "cannot feed one of temperature")

    def test_two_directions_are_refused(self):
        self.refused(wired(Cells("cells"), "out", reader(frame="r"), "p"),
                     "has frame 'depth'")

    def test_an_unknown_reduction_is_refused_at_the_wire(self):
        system = g4system.System("wire")
        system.add(Cells("cells"))
        system.add(number())
        with self.assertRaises(g4system.SystemError):
            system.connect("cells", "out", "number", "x", reduce="median")

    def test_a_port_says_what_it_is(self):
        with self.assertRaises(ValueError):
            Port("x", "temperature", "K", rank="tensor")
        profile = Port("x", "temperature", "K", rank="profile", default=7.0)
        self.assertIsNone(profile.default, "a profile has no neutral value")
        self.assertIn("(profile)", profile.label())
        self.assertEqual(profile.to_dict()["rank"], "profile")
        self.assertNotIn("rank", Port("y", "temperature", "K").to_dict(),
                         "a scalar port is the same JSON it always was")

    def test_a_wire_saves_its_reduction(self):
        wire = g4system.Connection("a", "out", "b", "x", reduce="mean")
        self.assertEqual(wire.to_dict()["reduce"], "mean")
        self.assertNotIn("reduce", g4system.Connection("a", "out", "b", "x").to_dict())


# ---------------------------------------------------------------------------
# 3. The machinery treats a profile as a value
# ---------------------------------------------------------------------------

class AProfileMovesThroughTheMachinery(unittest.TestCase):

    def test_it_crosses_an_algebraic_loop(self):
        system = g4system.System("loop")
        system.add(Spread("spread"))
        system.add(Settle("settle"))
        system.connect("spread", "cells", "settle", "cells")
        system.connect("settle", "level", "spread", "level")
        system.solver.update(t_end=1.0, dt=1.0)
        result = system.run()
        self.assertTrue(any("Algebraic loop" in m for m in result.messages))
        self.assertAlmostEqual(result.final("settle.level"), 100.0, delta=1e-6)
        cells = result.field_series("spread.cells")[-1][1]
        for got, expected in zip(cells.values, (100.0, 200.0, 300.0)):
            self.assertAlmostEqual(got, expected, delta=1e-5)
        # Recorded as the field it is, and not as a series of numbers.
        self.assertNotIn("spread.cells", result.data)
        self.assertFalse(result.invalid_signals)

    def coupled(self, relax=1.0):
        system = g4system.System("coupled")
        system.add(MacroSpread("spread"))
        system.add(MacroSettle("settle"))
        system.connect("spread", "cells", "settle", "cells")
        system.connect("settle", "level", "spread", "level")
        system.solver.update(t_end=2.0, dt=1.0, coupling="picard",
                             coupling_tol=1e-10, coupling_iters=200,
                             coupling_relax=relax)
        return system

    def test_it_converges_inside_an_iterated_coupling(self):
        for relax in (1.0, 0.5):
            result = self.coupled(relax).run()
            self.assertAlmostEqual(result.final("settle.level"), 100.0,
                                   delta=1e-7, msg=f"relax {relax}")
            worst = max(residual for _t, _sweeps, residual in result.coupling)
            self.assertLess(worst, 1e-10)

    def test_its_restart_record_carries_the_profile_and_resumes(self):
        first = self.coupled().run()
        record = json.loads(json.dumps(first.restart))
        saved = record["held"]["spread.cells"]
        self.assertEqual(saved.get("~kind"), "g4engine.Field",
                         "a held profile is written as a field")
        second = self.coupled()
        resumed = second.run(t_end=3.0, dt=1.0, resume=record)
        self.assertTrue(any("restart record" in m for m in resumed.messages))
        self.assertAlmostEqual(resumed.final("settle.level"), 100.0, delta=1e-7)


class Shaped(g4engine.Adapter):
    """An engine that answers each quantity with where in the body it is.

    Four cells, the first carrying seven tenths of it, so a shape that arrived
    cannot be mistaken for one that did not.
    """
    ID = "test_shaped"
    NEEDS = ()
    WEIGHTS = (7.0, 1.0, 1.0, 1.0)

    def __init__(self, quantity, amount, kind):
        super().__init__("shaped")
        self.PRODUCES = (quantity,)
        self.amount, self.kind = amount, kind

    def evaluate(self, request, ctx=None):
        values, fields = {}, {}
        total = sum(self.WEIGHTS)
        for quantity, region in request.wants:
            cells = [self.amount * w / total for w in self.WEIGHTS]
            if self.kind == "local":
                cells = [c * len(cells) for c in cells]
            field = Field.uniform(cells, self.kind, axis="depth", body=region)
            fields[(quantity, region)] = field
            values[(quantity, region)] = field.reduce()
        return g4engine.Response(values, fields=fields)


class AnEngineTakesAnotherEnginesProfile(unittest.TestCase):

    def system(self, profile_wire=True):
        system = g4system.System("engines")
        system.add(g4engine.EngineBlock(
            "source", Shaped("temperature", 600.0, "local"), "per_step",
            regions=["Wall"], wants=[("temperature", "Wall")]))
        adapter = Recorder()
        system.add(g4engine.EngineBlock("sink", adapter, "per_step",
                                        regions=["Wall"], wants=[]))
        # An offset on the number's wire shuts the old side channel, which will
        # not carry a shape across one. Whatever shape still arrives came down
        # the profile's own wire.
        system.connect("source", "temperature@Wall", "sink", "temperature@Wall",
                       offset=1e-12)
        if profile_wire:
            system.connect("source", PROFILE, "sink", PROFILE)
        system.solver.update(t_end=2.0, dt=1.0)
        return system, adapter

    def test_the_source_declares_its_shape_as_a_profile_port(self):
        system, _adapter = self.system()
        spec = system.blocks["source"].output_spec(PROFILE)
        self.assertEqual((spec.rank, spec.quantity), ("profile", "temperature"))

    def test_the_shape_arrives_down_its_own_wire(self):
        system, adapter = self.system()
        self.assertEqual(system.errors(), [])
        system.run()
        sent = adapter.seen[-1][2]["temperature"]["Wall"]
        self.assertEqual(sent.values, [1680.0, 240.0, 240.0, 240.0])

    def test_and_without_that_wire_nothing_arrives(self):
        system, adapter = self.system(profile_wire=False)
        system.run()
        self.assertEqual(adapter.seen[-1][2], {})

    def test_the_compiler_wires_it_from_the_engine_that_has_it(self):
        system, _adapter = self.system(profile_wire=False)
        system.disconnect("sink", "temperature@Wall")
        # A plan has a study (RunPlan): one with no engine uses, so no lags,
        # as test_mesh_fields' stand-in carries one (stage 9, M1-F2).
        plan = types.SimpleNamespace(
            model=system, problems=[], constants={},
            study=types.SimpleNamespace(engine_uses=[]),
            engines={"source": system.blocks["source"],
                     "sink": system.blocks["sink"]},
            coupled=types.SimpleNamespace(output_specs=lambda: [],
                                          region=lambda name: None))
        g4compile._wire_engine_inputs(plan)
        wire = system.connection_into("sink", PROFILE)
        self.assertIsNotNone(wire)
        self.assertEqual((wire.src, wire.src_port), ("source", PROFILE))
        self.assertEqual(plan.problems, [])


class TheModelTakesAProfileWhereItCanPlaceOne(unittest.TestCase):

    HEAT = profile_port_name("heat_source", "Wall")

    def fed(self, profile_wire):
        plan, dt = plate()
        model = plan.model
        model.add(g4engine.EngineBlock(
            "deposit", Shaped("heat_source", 4000.0, "total"), "per_step",
            regions=["Wall"], wants=[("heat_source", "Wall")]))
        model.disconnect("model", "heat_source@Wall")
        # The same offset as above, for the same reason.
        model.connect("deposit", "heat_source@Wall", "model", "heat_source@Wall",
                      offset=1e-12)
        if profile_wire:
            model.connect("deposit", self.HEAT, "model", self.HEAT)
        return model, dt

    def test_a_stack_offers_a_profile_input_for_its_heat(self):
        plan, _dt = plate()
        spec = plan.coupled.input_spec(self.HEAT)
        self.assertIsNotNone(spec, "a body solved as cells can place a heat profile")
        self.assertEqual((spec.rank, spec.quantity), ("profile", "heat_source"))
        # And nothing is offered where no domain could use it.
        self.assertIsNone(plan.coupled.input_spec(
            profile_port_name("dose_rate", "Wall")))

    def test_the_heat_lands_where_the_profile_put_it(self):
        shaped, dt = self.fed(profile_wire=True)
        flat, _dt = self.fed(profile_wire=False)
        self.assertEqual(shaped.errors(), [])
        with_shape = shaped.run(t_end=400.0, dt=dt)
        without = flat.run(t_end=400.0, dt=dt)
        # Seven tenths of 4 kW in the front quarter of an insulated front face:
        # far hotter there than the same 4 kW spread evenly.
        self.assertGreater(with_shape.final("model:Wall:T1"),
                           without.final("model:Wall:T1") + 5.0)


class NoShapeWhereThereAreNoCells(unittest.TestCase):
    """Several numbers in one group are not a distribution through a body.

    Defect kinetics keeps a vacancy and an interstitial concentration in one
    group. The model used to publish that pair as a profile along a depth, on
    the side channel and into the recorded fields, where it looked like any
    other shape and described nothing. Stage 2 kept it off the declared ports;
    this pins it off the side channel too.
    """

    def test_a_defect_pair_is_not_recorded_as_a_shape(self):
        study = g4study.Study.load(
            os.path.join(ROOT, "studies", "17_pressure_vessel.json"))
        spec = study.spec()
        study.schedule["t_end"] = (study.schedule.get("t_start", 0.0)
                                   + 3 * study.schedule["dt"])
        plan = g4compile.compile_study(study, spec)
        result = plan.run()
        span = plan.coupled.span("defect_conc", "Vessel")
        self.assertIsNotNone(span)
        self.assertGreater(span[1], 1, "the group really does hold several slots")
        self.assertNotIn("model.defect_conc@Vessel", result.fields)
        self.assertNotIn("defect_conc@Vessel", plan.coupled.recorded_fields)
        self.assertIsNone(plan.coupled.output_spec(
            profile_port_name("defect_conc", "Vessel")))

    def test_while_a_body_solved_as_cells_still_has_its_shape(self):
        plan, dt = plate()
        result = plan.model.run(t_end=200.0, dt=dt)
        self.assertIn("model.temperature@Wall", result.fields)
        self.assertIn(f"model.{PROFILE}", result.fields)


# ---------------------------------------------------------------------------
# 4. What the stage 2 review found (problems.md, 15 September 2026)
# ---------------------------------------------------------------------------

RADIAL = Field([0.0, 0.5, 1.0], [300.0, 600.0], "local", axis="r")


def source(value=None, omit=False, frame="depth", macro=False):
    """Publishes `value` as a temperature profile - or, with `omit`, nothing."""
    class Source(Block):
        TYPE = "test_source"
        FEEDTHROUGH = "none"
        OUTPUTS = (Port("out", "temperature", "K", rank="profile", frame=frame),)

        def outputs(self, t, y, u):
            return {} if omit else {"out": value}

        def is_macro(self):
            return macro

        def repeatable(self):
            return True

        def advance(self, t0, t1, u, ctx):
            return self.outputs(t0, [], u)
    return Source("source")


def needing(required=True, frame="depth"):
    """Reads a temperature profile, and keeps what it read."""
    class Needs(Block):
        TYPE = "test_needs"
        FEEDTHROUGH = "all"
        INPUTS = (Port("cells", "temperature", "K", rank="profile", frame=frame,
                       required=required),)
        OUTPUTS = (Port("n", "signal", ""),)
        received = "never read"

        def outputs(self, t, y, u):
            self.received = u["cells"]
            return {"n": -1.0 if u["cells"] is None
                    else float(len(u["cells"].values))}
    return Needs("sink")


class AFieldIsWhatItsPortSaysItIs(unittest.TestCase):
    """F1. Both ends of a wire said depth, and a radial field crossed it and
    was read. Two declarations agreeing proved nothing about the value."""

    def test_a_field_along_r_on_a_depth_wire_is_refused(self):
        sink = needing(required=False)
        system = wired(source(RADIAL), "out", sink, "cells")
        self.assertEqual(system.errors(), [], "the declarations do agree")
        with self.assertRaisesRegex(g4system.SystemError,
                                    "along 'depth'.*along 'r'"):
            system.run()
        self.assertEqual(sink.received, "never read",
                         "refused before the reader saw it")

    def test_the_producer_is_held_to_its_own_declaration(self):
        system = wired(source(RADIAL), "out",
                       needing(required=False, frame=None), "cells")
        with self.assertRaisesRegex(g4system.SystemError, "output source.out"):
            system.run()

    def test_and_the_reader_to_its_own(self):
        system = wired(source(RADIAL, frame=None), "out",
                       needing(required=False), "cells")
        with self.assertRaisesRegex(g4system.SystemError, "input sink.cells"):
            system.run()

    def test_an_engines_answer_is_held_to_the_reader_the_same_way(self):
        class Radial(Shaped):
            def evaluate(self, request, ctx=None):
                response = super().evaluate(request, ctx)
                for field in response.fields.values():
                    field.axis = "r"
                return response
        system = g4system.System("engine")
        system.add(g4engine.EngineBlock(
            "source", Radial("temperature", 600.0, "local"), "per_step",
            regions=["Wall"], wants=[("temperature", "Wall")]))
        reader = Hottest("hottest")
        system.add(reader)
        system.connect("source", PROFILE, "hottest", "cells")
        system.solver.update(t_end=2.0, dt=1.0)
        self.assertEqual(system.errors(), [])
        with self.assertRaisesRegex(g4system.SystemError,
                                    "hottest.cells.*along 'depth'.*along 'r'"):
            system.run()

    def test_a_field_nobody_reads_is_still_checked_when_it_is_recorded(self):
        system = g4system.System("alone")
        system.add(source(RADIAL))
        system.solver.update(t_end=1.0, dt=1.0)
        with self.assertRaisesRegex(g4system.SystemError, "output source.out"):
            system.run()

    def test_a_direction_stated_on_one_side_only_is_not_checked(self):
        for frame, axis in ((None, "r"), ("depth", None)):
            with self.subTest(frame=frame, axis=axis):
                field = Field([0.0, 0.5, 1.0], [300.0, 600.0], "local", axis=axis)
                sink = needing(required=False, frame=frame)
                wired(source(field, frame=frame), "out", sink, "cells").run()
                self.assertIs(sink.received, field)


class ARequiredProfileHasToArrive(unittest.TestCase):
    """F2. `required` checked only that a wire existed. A producer that sent
    nothing down it left the reader running on nothing, exactly as though
    nothing had been wired - which for a required input is the one thing it
    cannot mean."""

    def test_a_producer_that_sends_none_is_refused(self):
        for macro in (False, True):
            with self.subTest(macro=macro):
                system = wired(source(None, macro=macro), "out", needing(),
                               "cells")
                self.assertEqual(system.errors(), [])
                with self.assertRaisesRegex(g4system.SystemError,
                                            "required.*sent nothing"):
                    system.run()

    def test_so_is_one_that_leaves_the_port_out(self):
        for macro in (False, True):
            with self.subTest(macro=macro):
                system = wired(source(omit=True, macro=macro), "out", needing(),
                               "cells")
                with self.assertRaisesRegex(g4system.SystemError,
                                            "required.*sent nothing"):
                    system.run()

    def test_an_optional_profile_may_still_arrive_empty(self):
        for macro in (False, True):
            with self.subTest(macro=macro):
                sink = needing(required=False)
                wired(source(None, macro=macro), "out", sink, "cells").run()
                self.assertIsNone(sink.received)

    def test_a_required_profile_that_arrives_is_read(self):
        """Including from an engine, which its reader meets before it has been
        asked anything - and that is not an empty answer."""
        field = Field.uniform([300.0, 500.0], "local", axis="depth")
        for macro in (False, True):
            with self.subTest(macro=macro):
                sink = needing()
                wired(source(field, macro=macro), "out", sink, "cells").run()
                self.assertIs(sink.received, field)

    def test_a_loop_seed_is_not_taken_for_an_answer(self):
        class NeedySettle(Settle):
            TYPE = "test_needy_settle"
            INPUTS = (Port("cells", "temperature", "K", rank="profile",
                           frame="depth", required=True),)
        system = g4system.System("loop")
        system.add(Spread("spread"))
        system.add(NeedySettle("settle"))
        system.connect("spread", "cells", "settle", "cells")
        system.connect("settle", "level", "spread", "level")
        system.solver.update(t_end=1.0, dt=1.0)
        result = system.run()
        self.assertAlmostEqual(result.final("settle.level"), 100.0, delta=1e-6)

    def test_but_a_loop_member_that_answers_nothing_is_refused(self):
        class NeedySettle(Settle):
            TYPE = "test_needy_settle"
            INPUTS = (Port("cells", "temperature", "K", rank="profile",
                           frame="depth", required=True),)

        class Empty(Spread):
            TYPE = "test_empty_spread"

            def outputs(self, t, y, u):
                return {"cells": None}
        system = g4system.System("loop")
        system.add(Empty("spread"))
        system.add(NeedySettle("settle"))
        system.connect("spread", "cells", "settle", "cells")
        system.connect("settle", "level", "spread", "level")
        system.solver.update(t_end=1.0, dt=1.0)
        with self.assertRaisesRegex(g4system.SystemError, "sent nothing"):
            system.run()


class ConvergenceSeesWhatTheCellsMean(unittest.TestCase):
    """F3. Two iterates with the same values over cells holding different
    amounts of body have different means - 450 against 570 here - and the
    residual said zero. So did an iterate that changed its direction and its
    body. The loops that trust that residual would have declared convergence
    while the field changed its meaning."""

    RANK = g4system.RANKS["profile"]

    def wall(self, values=(300.0, 600.0), measures=(1.0, 1.0), axis="depth",
             body="Wall", kind="local"):
        return Field([0.0, 0.5, 1.0], list(values), kind,
                     measures=None if measures is None else list(measures),
                     axis=axis, body=body)

    def test_cells_that_come_to_hold_more_body_have_changed(self):
        old, new = self.wall(), self.wall(measures=(1.0, 9.0))
        self.assertEqual((old.reduce(), new.reduce()), (450.0, 570.0))
        self.assertGreater(self.RANK.change(old, new), 0.5)

    def test_and_are_blended_by_what_they_hold(self):
        old, new = self.wall(), self.wall(measures=(1.0, 9.0))
        half = self.RANK.relax(old, new, 0.5)
        self.assertEqual(half.measures, [1.0, 5.0])
        # Half of each cell's body and half of its content: the mean of the
        # blend is the blended content over the blended body.
        content = 0.5 * (300.0 + 600.0) + 0.5 * (300.0 + 5400.0)
        body = 0.5 * 2.0 + 0.5 * 10.0
        self.assertAlmostEqual(half.reduce(), content / body, places=12)

    def test_where_no_measure_moves_the_blend_is_the_plain_one(self):
        old, new = self.wall(), self.wall(values=(400.0, 800.0))
        half = self.RANK.relax(old, new, 0.5)
        self.assertEqual(half.values, [350.0, 700.0])
        self.assertEqual(half.measures, [1.0, 1.0])
        self.assertAlmostEqual(self.RANK.change(old, new), 0.25, places=12)

    def test_an_iterate_that_turns_moves_or_changes_kind_is_refused(self):
        old = self.wall()
        for what, changed in (("axis", self.wall(axis="r")),
                              ("body", self.wall(body="Other")),
                              ("kind", self.wall(kind="total"))):
            with self.subTest(what):
                with self.assertRaisesRegex(g4system.SystemError, "iterations"):
                    self.RANK.change(old, changed)
                with self.assertRaisesRegex(g4system.SystemError, "iterations"):
                    self.RANK.relax(old, changed, 0.5)

    def test_as_is_one_whose_cells_stop_saying_what_they_hold(self):
        with self.assertRaisesRegex(g4system.SystemError, "measure"):
            self.RANK.change(self.wall(), self.wall(measures=None))

    def test_new_cells_for_the_same_field_are_still_compared_by_remapping(self):
        old = self.wall(measures=None)
        new = Field([0.0, 0.25, 0.5, 1.0], [300.0, 300.0, 600.0], "local",
                    axis="depth", body="Wall")
        self.assertEqual(self.RANK.change(old, new), 0.0)
        self.assertEqual(self.RANK.relax(old, new, 0.5).edges, new.edges)

    def test_inside_a_loop_a_field_that_turns_stops_the_run(self):
        class Turning(Block):
            TYPE = "test_turning"
            FEEDTHROUGH = "all"
            INPUTS = (Port("level", "temperature", "K"),)
            OUTPUTS = (Port("cells", "temperature", "K", rank="profile"),)
            calls = 0

            def outputs(self, t, y, u):
                self.calls += 1
                level = u["level"]
                return {"cells": Field.uniform(
                    [level, 2.0 * level, 3.0 * level], "local",
                    axis="depth" if self.calls % 2 else "r")}

        class Level(Settle):
            TYPE = "test_level"
            INPUTS = (Port("cells", "temperature", "K", rank="profile"),)
        system = g4system.System("turning")
        system.add(Turning("spread"))
        system.add(Level("settle"))
        system.connect("spread", "cells", "settle", "cells")
        system.connect("settle", "level", "spread", "level")
        system.solver.update(t_end=1.0, dt=1.0)
        with self.assertRaisesRegex(g4system.SystemError, "axis"):
            system.run()


class AReductionChecksTheFieldItReduces(unittest.TestCase):
    """F4. The profile branch checked a field; the scalar branch checked only
    the number a reduction made of it. So naming a reduction on a wire was a
    way to stop a malformed field being noticed at all."""

    def reduced(self, field, how="max", frame="depth"):
        return wired(source(field, frame=frame), "out", number(), "x",
                     reduce=how)

    def test_a_malformed_field_is_refused_before_it_is_reduced(self):
        cases = {
            "cell edges must increase":
                Field([0.0, 1.0, 0.5], [300.0, 600.0], "local", axis="depth"),
            "values do not fit":
                Field([0.0, 0.5, 1.0], [300.0, 600.0, 900.0], "local"),
            "cell measures for":
                Field([0.0, 0.5, 1.0], [300.0, 600.0], "local", measures=[1.0]),
            "finite positive measure":
                Field([0.0, 0.5, 1.0], [300.0, 600.0], "local",
                      measures=[1.0, 0.0]),
            "must all be finite":
                Field([0.0, 0.5, 1.0], [300.0, float("nan")], "local"),
        }
        for words, field in cases.items():
            for how in ("max", "mean"):
                with self.subTest(words, how=how):
                    system = self.reduced(field, how)
                    self.assertEqual(system.errors(), [])
                    with self.assertRaisesRegex(g4system.SystemError, words):
                        system.run()

    def test_and_against_the_direction_its_producer_declared(self):
        with self.assertRaisesRegex(g4system.SystemError, "along 'depth'"):
            self.reduced(RADIAL, "mean").run()

    def test_the_reduction_itself_checks_what_it_is_given(self):
        wire = g4system.Connection("a", "out", "b", "x", reduce="max")
        bad = Field([0.0, 1.0, 0.5], [300.0, 600.0], "local")
        with self.assertRaisesRegex(g4system.SystemError, "will not reduce"):
            g4system._reduced(bad, wire)

    def test_a_sound_field_is_still_reduced_as_asked(self):
        field = Field([0.0, 0.5, 1.0], [300.0, 600.0], "local", axis="depth")
        result = self.reduced(field, "max").run()
        self.assertEqual(result.final("number.y"), 600.0)


class AReductionSaysWhatItMeans(unittest.TestCase):

    def test_each_rule_on_what_it_fits(self):
        local = Field.uniform([300.0, 500.0, 400.0], "local", measures=[1, 1, 2])
        total = Field.uniform([10.0, 20.0, 30.0], "total")
        self.assertEqual(local.reduced("mean"), local.reduce())
        self.assertEqual((local.reduced("max"), local.reduced("min")), (500.0, 300.0))
        self.assertEqual(total.reduced("sum"), 60.0)
        for field, how in ((local, "sum"), (total, "mean"), (total, "max"),
                           (total, "min"), (local, "median")):
            with self.assertRaises(g4system.SystemError, msg=f"{field.kind} {how}"):
                field.reduced(how)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nPROFILES TRAVEL WHOLE")
    sys.exit(0 if outcome.wasSuccessful() else 1)
