"""What a review of stages 1 to 5 found still open, each pinned so it stays shut.

The stage-5 lifecycle - checkpoint, rewind, commit - was built and then not
carried through to everything it touches. That is the same shape of mistake
the earlier review found, and it produced the same kind of result: numbers
that are finite, runs that converge, and answers that are wrong.

  the inventory was published   `System.materials` received every burned
  and never read                composition and nothing consumed one, so the
                                transport went on seeing fresh fuel
  the rewind rewound too much   putting a block's last *answer* back between
                                sweeps made every sweep compare against the
                                start of the step, so a field never converged
                                past one macro step
  a restart re-initialised      precompute engines were asked again at the
                                restart time, so a time-sensitive one gave a
                                different answer than it had given
  a restart forgot history      `Delay`'s buffer, `Noise`'s generator and
                                `Probe`'s extremes lived in private attributes
                                that no checkpoint reached
  a profile was remapped        a radial temperature was accepted onto axial
  without being checked         cells: eight numbers onto eight cells, summing
                                correctly and meaning nothing
  cooling was refused           the guard against a profile claiming more than
                                its source could not tell an overstated
                                profile from a body losing heat, and refused
                                the second to catch the first
  the catalog advertised what   two capabilities offered quantities no method
  nothing produced              of theirs computed

Two of these - the over-wide rewind, and `Delay` and `Noise` becoming usable
in a loop that used to refuse them - were introduced by the stage-5 work
itself. They are worth naming as that rather than as findings: a lifecycle
that is added to a system and not pushed all the way through it leaves
exactly this kind of debris.
"""

import json
import math
import unittest

import g4blocks           # noqa: F401  (registers the block types)
import g4engine
import g4system


REGION = "Core"


def port(quantity):
    return f"{quantity}@{REGION}"


# ---------------------------------------------------------------------------
# 1. A published inventory has to arrive somewhere
# ---------------------------------------------------------------------------

class Burner(g4engine.Adapter):
    """Burns the interval it is given and publishes what is left."""

    ID = "burner"

    def produces(self):
        return ["heat_source"]

    def needs(self):
        return []

    def carries_state(self):
        return True

    def repeatable(self):
        return False

    def evaluate(self, request, ctx=None):
        was = request.state or {}
        left = float(was.get("left", 100.0)) - (request.t1 - request.t0)
        return g4engine.Response(
            {key: left for key in request.wants},
            state={"left": left,
                   "regions": {REGION: {"atom_densities": {"U235": left}}}})


class Reader(g4engine.Adapter):
    """Records what it was told the body is made of, every time it is asked."""

    ID = "reader"

    def __init__(self, name, params=None):
        super().__init__(name, params)
        self.seen = []

    def produces(self):
        return ["temperature"]

    def needs(self):
        return ["heat_source"]

    def repeatable(self):
        return True

    def evaluate(self, request, ctx=None):
        body = next((r for r in request.regions if r.name == REGION), None)
        self.seen.append({
            "t": request.t0,
            "nuclides": dict(getattr(body, "nuclides", {}) or {}),
            "as_of": getattr(body, "nuclides_as_of", None),
            "from": getattr(body, "nuclides_from", None),
            "request": json.loads(json.dumps(request.materials)),
        })
        return g4engine.Response({key: 300.0 for key in request.wants})


class ASharedInventoryReachesTheNextEngine(unittest.TestCase):
    """Publishing a composition is half a contract; reading one is the half
    that makes a difference to an answer."""

    def build(self, t_end=3.0, **solver):
        model = g4system.System("burn, then read what is left")
        model.add(g4engine.EngineBlock("burner", Burner("burner"), "per_step",
                                       regions=[REGION],
                                       wants=[("heat_source", REGION)]))
        reader = g4engine.EngineBlock("reader", Reader("reader"), "per_step",
                                      regions=[REGION],
                                      wants=[("temperature", REGION)])
        reader.snapshot_at = lambda t, u: [
            g4engine.RegionSnapshot(REGION, volume_m3=1.0, mass_kg=10.0)]
        model.add(reader)
        model.connect("burner", port("heat_source"),
                      "reader", port("heat_source"))
        model.solver.update(dict(t_start=0.0, t_end=t_end, dt=1.0))
        model.solver.update(solver)
        return model, reader.adapter

    def test_the_snapshot_says_what_the_body_is_made_of_now(self):
        model, reader = self.build()
        model.run()
        self.assertEqual([row["nuclides"]["U235"] for row in reader.seen],
                         [99.0, 98.0, 97.0])

    def test_it_says_when_and_who(self):
        model, reader = self.build()
        model.run()
        self.assertEqual(reader.seen[0]["as_of"], 1.0)
        self.assertEqual(reader.seen[0]["from"], "burner")

    def test_the_request_carries_it_too_for_an_engine_with_no_snapshots(self):
        """A bridge in a subprocess sees JSON, not objects."""
        model, reader = self.build()
        model.run()
        entry = reader.seen[-1]["request"][REGION]
        self.assertAlmostEqual(entry["atom_densities"]["U235"], 97.0)
        self.assertEqual(entry["by"], "burner")

    def test_an_engine_is_not_handed_its_own_inventory_back(self):
        """It already has that in its own carried state; twice is once too many."""
        model, _ = self.build()
        model.run()
        self.assertIsNotNone(model.materials.composition(REGION))
        self.assertEqual(
            model.blocks["burner"]._shared_compositions(_FakeContext(model)), {})
        # And the reader, which owns nothing, is told about it.
        self.assertIn(
            REGION, model.blocks["reader"]._shared_compositions(_FakeContext(model)))

    def test_a_body_nobody_burned_is_absent_rather_than_fresh(self):
        model, reader = self.build()
        model.run()
        self.assertNotIn("Clad", reader.seen[0]["request"])

    def test_a_rejected_sweep_does_not_leave_its_composition_behind(self):
        """The reader must see the sweep that was kept, not the one before it."""
        model, reader = self.build(coupling_time="end", coupling="picard")
        model.run()
        # However many sweeps each step took, the composition the reader was
        # told about on the last call of each step is the accepted one.
        self.assertAlmostEqual(
            model.materials.composition(REGION)["atom_densities"]["U235"], 97.0)
        self.assertAlmostEqual(reader.seen[-1]["nuclides"]["U235"], 97.0)

    def test_it_survives_a_restart(self):
        first, _ = self.build(t_end=2.0)
        record = json.loads(json.dumps(first.run().restart))
        second, reader = self.build(t_end=3.0)
        second.run(resume=record)
        # Continuing from 98 left, not starting over from 100.
        self.assertEqual([row["nuclides"]["U235"] for row in reader.seen],
                         [97.0])


class _FakeContext:
    """Just enough of a run context to ask a block what it would be told."""

    def __init__(self, model):
        self.materials = model.materials


# ---------------------------------------------------------------------------
# 2. A rewind must not rewind the answer being converged
# ---------------------------------------------------------------------------

class FieldBurner(g4engine.Adapter):
    """A carrying engine whose answer is a shape, with a closed-form fixed point.

    The value it reports is `(100 - burned) * (1 + 1e-4 * (T - 300))`, and its
    partner returns `T = 300 + value`. Substituting one into the other:

        v = (100 - s) / (1 - 1e-4 * (100 - s))

    so the converged answer is known exactly, and a loop that stops early or
    converges on the wrong thing is visible rather than merely plausible.
    """

    ID = "field_burner"

    def __init__(self, name, params=None):
        super().__init__(name, params)
        self.calls = 0

    def produces(self):
        return ["heat_source"]

    def needs(self):
        return ["temperature"]

    def carries_state(self):
        return True

    def repeatable(self):
        return False

    @staticmethod
    def exact(burned):
        left = 100.0 - burned
        return left / (1.0 - 1e-4 * left)

    def evaluate(self, request, ctx=None):
        self.calls += 1
        was = request.state or {}
        seconds = float(was.get("seconds", 0.0)) + (request.t1 - request.t0)
        since = float(was.get("since", request.t0))
        warmth = (request.inputs.get("temperature") or {}).get(REGION, 300.0)
        value = max(0.0, 100.0 - seconds) * (1.0 + 1e-4 * (warmth - 300.0))
        shape = g4engine.Field.uniform([0.4 * value, 0.6 * value], "total")
        return g4engine.Response(
            {key: value for key in request.wants},
            fields={key: shape for key in request.wants},
            state={"seconds": seconds, "since": since, "at": since + seconds})


class ARewindKeepsTheAnswerItIsConverging(unittest.TestCase):
    """A sweep starts from the step's physical state and the last sweep's answer.

    Rewinding both made every sweep compare against the beginning of the step
    rather than against the sweep before it, so the residual never fell: a
    one-step run converged and a two-step run did not, which is the sort of
    difference that looks like a tolerance needing loosening.
    """

    def build(self, t_end, **solver):
        model = g4system.System("a shape from a carrying engine")
        adapter = FieldBurner("burner")
        model.add(g4engine.EngineBlock("burner", adapter, "per_step",
                                       regions=[REGION],
                                       wants=[("heat_source", REGION)]))
        warm = g4engine.AnalyticAdapter(
            "warm", produces=["temperature"], needs=["heat_source"],
            formulas={"temperature": "300 + heat_source"})
        model.add(g4engine.EngineBlock("warm", warm, "per_step",
                                       regions=[REGION],
                                       wants=[("temperature", REGION)]))
        model.connect("burner", port("heat_source"), "warm", port("heat_source"))
        model.connect("warm", port("temperature"), "burner", port("temperature"))
        model.solver.update(dict(t_start=0.0, t_end=t_end, dt=1.0,
                                 coupling="picard", coupling_tol=1e-12,
                                 coupling_iters=200))
        model.solver.update(solver)
        return model, adapter

    def test_it_converges_over_more_than_one_step(self):
        for t_end in (1.0, 2.0, 4.0, 8.0):
            model, _ = self.build(t_end)
            model.run()                          # the two-step case raised
            self.assertAlmostEqual(
                model.blocks["burner"].carried["seconds"], t_end, places=12)

    def test_it_lands_on_the_closed_form_fixed_point(self):
        model, _ = self.build(4.0)
        result = model.run()
        self.assertAlmostEqual(result.final("burner." + port("heat_source")),
                               FieldBurner.exact(4.0), places=6)

    def test_the_shape_is_the_one_that_belongs_to_that_answer(self):
        model, _ = self.build(4.0)
        model.run()
        shape = model.blocks["burner"].field_for("heat_source", REGION)
        self.assertAlmostEqual(math.fsum(shape.values),
                               FieldBurner.exact(4.0), places=6)
        self.assertAlmostEqual(shape.values[0] / math.fsum(shape.values), 0.4,
                               places=9)

    def test_an_implicit_step_reaches_the_same_place(self):
        model, _ = self.build(4.0, coupling_time="end")
        result = model.run()
        self.assertAlmostEqual(result.final("burner." + port("heat_source")),
                               FieldBurner.exact(4.0), places=6)
        self.assertAlmostEqual(
            model.blocks["burner"].carried["seconds"], 4.0, places=12)

    def test_the_inventory_still_advances_once_per_step(self):
        """The other half of the rule, which the fix must not have undone."""
        model, adapter = self.build(4.0)
        model.run()
        self.assertGreater(adapter.calls, 4)
        self.assertAlmostEqual(
            model.blocks["burner"].carried["seconds"], 4.0, places=12)


# ---------------------------------------------------------------------------
# 3. A restart continues a run; it does not begin one
# ---------------------------------------------------------------------------

class TimedSource(g4engine.Adapter):
    """Answers with the time it was asked, so re-asking it is visible.

    It answers with a shape as well as a number, because a precompute's field
    is as much part of "what it was asked once at the beginning" as its
    scalar, and a record that carries one without the other resumes into a
    model holding two answers from two different moments.
    """

    ID = "timed_source"

    def produces(self):
        return ["heat_source"]

    def needs(self):
        return []

    def evaluate(self, request, ctx=None):
        value = 1.0 + request.t0
        shape = g4engine.Field.uniform([0.25 * value, 0.75 * value], "total")
        return g4engine.Response({key: value for key in request.wants},
                                 fields={key: shape for key in request.wants})


class ARestartDoesNotReInitialise(unittest.TestCase):

    def build(self, t_end):
        model = g4system.System("a precomputed source into an integrator")
        model.add(g4engine.EngineBlock("src", TimedSource("src"), "precompute",
                                       regions=[REGION],
                                       wants=[("heat_source", REGION)]))
        model.add(g4blocks.Integrator("acc"))
        model.connect("src", port("heat_source"), "acc", "in")
        model.solver.update(dict(t_start=0.0, t_end=t_end, dt=1.0))
        return model

    def split(self, at=2.0, t_end=4.0):
        first = self.build(at)
        record = json.loads(json.dumps(first.run().restart))
        second = self.build(t_end)
        return second.run(resume=record)

    def test_a_split_run_matches_an_uninterrupted_one(self):
        whole = self.build(4.0).run().final("acc.out")
        self.assertEqual(whole, 4.0)
        self.assertEqual(self.split().final("acc.out"), whole)

    def test_it_holds_wherever_the_split_falls(self):
        for at in (1.0, 2.0, 3.0):
            self.assertEqual(self.split(at=at).final("acc.out"), 4.0)

    def test_the_precomputed_answer_itself_comes_back(self):
        record = json.loads(json.dumps(self.build(2.0).run().restart))
        model = self.build(4.0)
        model.run(resume=record)
        self.assertAlmostEqual(model.blocks["src"]._held[port("heat_source")],
                               1.0, places=12)

    def test_the_precomputed_field_comes_back_as_well_as_the_number(self):
        record = json.loads(json.dumps(self.build(2.0).run().restart))
        model = self.build(4.0)
        model.run(resume=record)
        shape = model.blocks["src"].field_for("heat_source", REGION)
        self.assertIsInstance(shape, g4engine.Field)
        self.assertAlmostEqual(math.fsum(shape.values), 1.0, places=12)
        self.assertAlmostEqual(shape.values[0], 0.25, places=12)

    def test_a_fresh_run_still_initialises(self):
        """The skip must be about resuming, not about the first step."""
        model = self.build(4.0)
        model.run()
        self.assertAlmostEqual(model.blocks["src"]._held[port("heat_source")],
                               1.0, places=12)


# ---------------------------------------------------------------------------
# 4. Built-in blocks keep history too
# ---------------------------------------------------------------------------

class BuiltInHistorySurvives(unittest.TestCase):
    """`Delay`, `Noise` and `Probe` hold run history in private attributes.

    Two failures, not one. A restart without them replays from nothing. And a
    coupling sweep without them advances them per sweep - a delay that shifts
    its buffer once per iteration delivers a signal early by however many
    times the loop went round, and a re-drawn noise sample is a target that
    moves whenever it is looked at.
    """

    def delay_chain(self, t_end, **solver):
        model = g4system.System("clock through a delay")
        model.add(g4blocks.Clock("clk"))
        delay = g4blocks.Delay("d")
        delay.params["steps"] = 2
        model.add(delay)
        model.add(g4blocks.Integrator("acc"))
        model.connect("clk", "t", "d", "in")
        model.connect("d", "out", "acc", "in")
        model.solver.update(dict(t_start=0.0, t_end=t_end, dt=1.0))
        model.solver.update(solver)
        return model

    def noise_chain(self, t_end, **solver):
        model = g4system.System("seeded noise into an integrator")
        noise = g4blocks.Noise("n")
        noise.params.update(seed=7, mean=1.0, sigma=0.5)
        model.add(noise)
        model.add(g4blocks.Integrator("acc"))
        model.connect("n", "out", "acc", "in")
        model.solver.update(dict(t_start=0.0, t_end=t_end, dt=1.0))
        model.solver.update(solver)
        return model

    def split(self, build, at, t_end):
        record = json.loads(json.dumps(build(at).run().restart))
        return build(t_end).run(resume=record)

    def test_a_delay_buffer_survives_a_restart(self):
        whole = self.delay_chain(6.0).run().final("acc.out")
        self.assertEqual(whole, 6.0)
        self.assertEqual(
            self.split(self.delay_chain, 3.0, 6.0).final("acc.out"), whole)

    def test_at_several_split_times_including_before_the_buffer_fills(self):
        whole = self.delay_chain(6.0).run().final("acc.out")
        for at in (1.0, 2.0, 3.0, 4.0, 5.0):
            self.assertEqual(
                self.split(self.delay_chain, at, 6.0).final("acc.out"), whole,
                f"a split at t = {at} did not match")

    def test_a_delay_in_an_iterated_step_shifts_once_per_step(self):
        """Not once per sweep, which is what it did.

        Explicit and implicit coupling legitimately give different answers
        here - they read a time-varying input at opposite ends of the step -
        so the thing to check is the buffer itself. Four steps of an implicit
        run leave the last two inputs in it. Shifting per sweep left the same
        value repeated, because every sweep pushed the same number again.
        """
        model = self.delay_chain(4.0, coupling_time="end", coupling="picard")
        model.run()
        self.assertEqual(model.blocks["d"]._buffer, [3.0, 4.0])

    def test_and_the_same_is_true_of_a_coupling_loop(self):
        model = self.delay_chain(4.0, coupling="picard")
        model.run()
        self.assertEqual(len(model.blocks["d"]._buffer), 2)
        self.assertEqual(model.blocks["d"]._buffer[-1], 3.0)

    def test_a_seeded_sequence_survives_a_restart(self):
        whole = self.noise_chain(6.0).run().final("acc.out")
        self.assertEqual(
            self.split(self.noise_chain, 3.0, 6.0).final("acc.out"), whole)

    def test_an_iterated_step_is_handed_the_same_draw_every_sweep(self):
        loose = self.noise_chain(4.0).run().final("acc.out")
        tight = self.noise_chain(4.0, coupling_time="end",
                                 coupling="picard").run().final("acc.out")
        self.assertEqual(tight, loose)

    def test_a_probe_keeps_the_extremes_of_the_whole_run(self):
        def build(t_end):
            model = g4system.System("clock through a probe")
            model.add(g4blocks.Clock("clk"))
            model.add(g4blocks.Probe("p"))
            model.connect("clk", "t", "p", "in")
            model.solver.update(dict(t_start=0.0, t_end=t_end, dt=1.0))
            return model

        whole = build(6.0).run().final("p.max")
        split = self.split(build, 3.0, 6.0).final("p.max")
        self.assertAlmostEqual(whole, split, places=9)

    def test_the_ones_that_hold_history_say_so(self):
        self.assertTrue(g4blocks.Delay("d").carries_state())
        self.assertTrue(g4blocks.Noise("n").carries_state())
        self.assertTrue(g4blocks.Probe("p").carries_state())
        # And can be put back, which is what lets them sit in a loop at all.
        self.assertTrue(g4blocks.Delay("d").recoverable())
        self.assertTrue(g4blocks.Noise("n").recoverable())

    def test_and_nothing_else_in_the_catalog_quietly_holds_history(self):
        """The audit, kept runnable rather than written down once.

        Every attribute a block assigns to itself outside `configure` is
        either derived from its parameters - which a restart rebuilds anyway -
        or is history, which has to be checkpointed. This walks the source for
        private attributes written during a run and checks the ones that hold
        history are exactly the three that say so.
        """
        import ast
        import pathlib
        source = pathlib.Path(g4blocks.__file__).read_text(encoding="utf-8")
        during_a_run = {"advance", "outputs", "derivatives", "postprocess",
                        "initialize"}
        holders = set()
        for node in ast.parse(source).body:
            if not isinstance(node, ast.ClassDef):
                continue
            for method in node.body:
                if not isinstance(method, ast.FunctionDef) or                         method.name not in during_a_run:
                    continue
                for sub in ast.walk(method):
                    if isinstance(sub, ast.Attribute) and                             isinstance(sub.ctx, ast.Store) and                             isinstance(sub.value, ast.Name) and                             sub.value.id == "self" and                             sub.attr.startswith("_"):
                        holders.add(node.name)
                # A buffer mutated in place never appears as a store, so the
                # method that pushes and pops one has to be caught by name.
                for sub in ast.walk(method):
                    if isinstance(sub, ast.Attribute) and                             sub.attr in ("append", "pop", "extend") and                             isinstance(sub.value, ast.Attribute) and                             isinstance(sub.value.value, ast.Name) and                             sub.value.value.id == "self":
                        holders.add(node.name)
        self.assertEqual(holders, {"Noise", "Delay", "Probe"},
                         "a block gained run-time history without a "
                         "checkpoint, or one of these lost its history")


# ---------------------------------------------------------------------------
# 5. A profile is a line through a body, and lines can differ
# ---------------------------------------------------------------------------

class AProfileIsCheckedBeforeItIsRemapped(unittest.TestCase):
    """Eight numbers fit eight cells whatever direction either one runs."""

    def request(self, axis, body=REGION, cells=8):
        field = g4engine.Field.uniform(
            [600.0 + 100.0 * i for i in range(cells)], "local",
            axis=axis, body=body)
        return {"fields": {"temperature": {REGION: field.to_dict()}}}

    def read(self, axis, body=REGION, want="z"):
        import g4native
        return g4native.incoming_field(self.request(axis, body), "temperature",
                                       REGION, axis=want)

    def test_a_matching_profile_is_used(self):
        self.assertAlmostEqual(self.read("z").values[0], 600.0)

    def test_a_radial_profile_onto_axial_cells_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            self.read("r")
        message = str(caught.exception)
        self.assertIn("'r'", message)
        self.assertIn("'z'", message)

    def test_another_body_s_profile_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            self.read("z", body="Clad")
        self.assertIn("Clad", str(caught.exception))

    def test_a_profile_that_does_not_say_is_still_accepted(self):
        """Saying nothing is not the same as saying something wrong."""
        self.assertAlmostEqual(self.read(None).values[0], 600.0)

    def test_no_axis_asked_for_means_no_axis_check(self):
        self.assertAlmostEqual(self.read("r", want=None).values[0], 600.0)


# ---------------------------------------------------------------------------
# 6. Heating and cooling are the same port with opposite signs
# ---------------------------------------------------------------------------

class HeatingCombinesWithCooling(unittest.TestCase):

    def bar(self, **params):
        settings = {"n_nodes": 2, "length": 0.01, "geometry": "planar",
                    "area": 1e-4}
        settings.update(params)
        made = g4system.make_block("thermal_bar", "P", settings)
        made.configure()
        return made

    @staticmethod
    def given(q_in, shape=None):
        """`q_in`, with the shape behind it on the bar's own port."""
        return {"q_in": q_in,
                "q_in.profile": shape or g4engine.Field.uniform([3.0, 7.0],
                                                                 "total")}

    def test_ten_watts_of_profile_against_eight_watts_net(self):
        """The case the old guard refused: 10 W generated, 2 W lost."""
        shares = self.bar().heating(self.given(8.0))
        self.assertAlmostEqual(math.fsum(shares), 8.0, places=9)
        self.assertAlmostEqual(shares[0], 2.0, places=9)
        self.assertAlmostEqual(shares[1], 6.0, places=9)

    def test_where_the_difference_goes_is_a_stated_choice(self):
        shares = self.bar(heat_remainder="surface").heating(self.given(8.0))
        self.assertAlmostEqual(math.fsum(shares), 8.0, places=9)
        self.assertAlmostEqual(shares[0], 3.0, places=9)
        self.assertAlmostEqual(shares[1], 5.0, places=9)

    def test_a_positive_remainder_is_unchanged_by_any_of_this(self):
        shares = self.bar().heating(self.given(30.0))
        self.assertAlmostEqual(math.fsum(shares), 30.0, places=9)
        self.assertAlmostEqual(shares[0], 13.0, places=9)
        self.assertAlmostEqual(shares[1], 17.0, places=9)

    def test_a_body_cooled_harder_than_it_is_heated_ends_up_cooling(self):
        shares = self.bar().heating(self.given(-4.0))
        self.assertAlmostEqual(math.fsum(shares), -4.0, places=9)
        self.assertLess(shares[0], 0.0)

    def test_the_axis_check_still_refuses_a_shape_from_another_direction(self):
        """What was dropped is the magnitude rule, not the geometry one."""
        bar = self.bar()
        sideways = g4engine.Field.uniform([3.0, 7.0], "total", axis="z")
        with self.assertRaises(g4system.SystemError) as caught:
            bar.heating(self.given(10.0, sideways))
        self.assertIn("different directions", str(caught.exception))

    def test_it_reaches_the_block_from_a_study_and_not_only_a_script(self):
        import g4catalog
        page = [spec.name for spec in g4catalog.METHOD_PARAMS["heat.stack_1d"]]
        self.assertIn("heat_remainder", page)


# ---------------------------------------------------------------------------
# 7. What a capability advertises, one of its methods has to produce
# ---------------------------------------------------------------------------

class WhatIsAdvertisedIsProduced(unittest.TestCase):

    def setUp(self):
        import g4catalog
        import g4domain               # noqa: F401  (registers the wrappers)
        g4catalog._ensure_registered()
        self.catalog = g4catalog

    def producers(self, quantity):
        return [(cap.id, method.id) for cap in self.catalog.CAPABILITIES
                for method in cap.methods if quantity in (method.provides or [])]

    def test_every_advertised_quantity_has_a_method_behind_it(self):
        stale = {}
        for cap in self.catalog.CAPABILITIES:
            if not any(method.provides for method in cap.methods):
                continue
            produced = set()
            for method in cap.methods:
                produced.update(method.provides)
            missing = sorted(set(cap.provides) - produced)
            if missing:
                stale[cap.id] = missing
        self.assertEqual(stale, {})

    def test_a_transition_shift_resolves_to_something_that_computes_one(self):
        self.assertEqual(self.producers("dbtt_shift"),
                         [("embrittlement", "hardening")])

    def test_swelling_resolves_to_the_backend_that_computes_it(self):
        self.assertEqual(self.producers("swelling"),
                         [("embrittlement", "hardening")])

    def test_defect_kinetics_no_longer_claims_swelling(self):
        capability = self.catalog.CAPABILITY_BY_ID["defect_kinetics"]
        self.assertNotIn("swelling", capability.provides)
        self.assertIn("defect_conc", capability.provides)

    def test_the_transition_shift_follows_the_hardening(self):
        """It is a correlation, and it has to behave like one."""
        block = g4system.make_block("swelling", "S", {"dbtt_per_mpa": 0.45})
        block.configure()
        cold = block.outputs(0.0, [], {"dpa": 0.0, "defect_density": 0.0})
        self.assertAlmostEqual(cold["dbtt_shift"], 0.0, places=12)
        hot = block.outputs(0.0, [], {"dpa": 30.0, "defect_density": 1e22})
        self.assertGreater(hot["hardening"], 0.0)
        self.assertAlmostEqual(hot["dbtt_shift"], 0.45 * hot["hardening"],
                               places=9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
