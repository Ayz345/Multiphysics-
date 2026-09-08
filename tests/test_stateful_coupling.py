"""Engines that carry state, inside a step that may be attempted more than once.

Everything else in this app is built so an engine can be asked twice: a bridge
makes a fresh directory, copies the reference case in, writes the request over
it and solves from time zero. Ask it again and it answers again. That is what
makes an implicit coupling possible at all.

A depletion cannot work that way, and neither can a solver that restarts from
its own last written time, or a surrogate fitted to the calls it has seen. An
inventory *is* the answer to everything before it. Asking such an engine twice
used to be refused outright, which left the engines that most want implicit
coupling as the ones that could not have it.

Stage 5 replaces the refusal with a lifecycle:

    checkpoint()        before the first attempt at a step
    restore(snapshot)   before every attempt after the first, and if the step
                        is abandoned
    commit(t0, t1)      once, after the step is accepted

and one rule underneath it - no advance a block makes is kept unless the
step is committed. A sweep that is thrown away leaves no trace: not in the
inventory, not in the shared composition, not in the step counter that decides
when an engine next fires, not in the surrogate fitted between calls.

Three things follow, and this file is those three:

  a rejected sweep      an iterated step calls the engine once per sweep and
  advances nothing      burns the interval exactly once
  a restart is the      stopping at t and continuing from a saved record gives
  same run continued    the same numbers as never stopping
  a clock disagreeing   an engine that advanced twice and reported once is
  is an error           caught by name, not absorbed

Plus the thing that makes an inventory worth carrying at all: it stops being
private. A burned composition is published where the transport, the property
lookups and the chemistry read it, with one owner per body, so nobody is left
reading the study's fresh fuel while the fuel burns.
"""

import json
import unittest

import g4engine
import g4system


REGION = "Core"


def port(quantity):
    return f"{quantity}@{REGION}"


class Burner(g4engine.Adapter):
    """An engine that burns the interval it is given and remembers the total.

    Everything about it is visible in numbers rather than hidden in a solver:
    `calls` is how many times it was asked, `seconds` in its state is how much
    it actually burned, and `at` is where it believes it has got to. A sweep
    counted as a step shows up as the second and third disagreeing.
    """

    ID = "burner"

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

    def burn(self, request):
        """The one place seconds move, so a test can break exactly this."""
        return (request.state or {}).get("seconds", 0.0) + \
            (request.t1 - request.t0)

    def evaluate(self, request, ctx=None):
        self.calls += 1
        was = request.state or {}
        seconds = float(self.burn(request))
        since = float(was.get("since", request.t0))
        temperature = (request.inputs.get("temperature") or {}).get(REGION, 300.0)
        # Fuel left, going slightly faster where it is hotter - enough of a
        # feedback that the loop has something to converge.
        left = max(0.0, 100.0 - seconds) * (1.0 + 1e-4 * (temperature - 300.0))
        return g4engine.Response(
            {(quantity, region): left for quantity, region in request.wants},
            state={"seconds": seconds, "since": since, "at": since + seconds,
                   "regions": {REGION: {"atom_densities": {"U235": left}}}})


def burner_block(adapter, usage="per_step"):
    return g4engine.EngineBlock("burner", adapter, usage, regions=[REGION],
                                wants=[("heat_source", REGION)])


def reader_block(name="reader"):
    """A formula engine that reads the burner and feeds it back a temperature."""
    adapter = g4engine.AnalyticAdapter(
        name, produces=["temperature"], needs=["heat_source"],
        formulas={"temperature": "300 + heat_source"})
    return g4engine.EngineBlock(name, adapter, "per_step", regions=[REGION],
                                wants=[("temperature", REGION)])


def coupled(adapter=None, **solver):
    """The burner and the reader, each needing the other's answer."""
    adapter = adapter if adapter is not None else Burner("burner")
    model = g4system.System("burning against a temperature")
    model.add(burner_block(adapter))
    model.add(reader_block())
    model.connect("burner", port("heat_source"), "reader", port("heat_source"))
    model.connect("reader", port("temperature"), "burner", port("temperature"))
    model.solver.update(dict(t_start=0.0, t_end=4.0, dt=1.0, coupling="picard"))
    model.solver.update(solver)
    return model, adapter


def alone(adapter=None, **solver):
    """The burner by itself, so an implicit step has one block to iterate."""
    adapter = adapter if adapter is not None else Burner("burner")
    model = g4system.System("burning alone")
    model.add(burner_block(adapter))
    model.solver.update(dict(t_start=0.0, t_end=4.0, dt=1.0))
    model.solver.update(solver)
    return model, adapter


def burned(model):
    return model.blocks["burner"].carried["seconds"]


def cancel_after_two_steps(model):
    """A cancel that trips part way through the third step, not between steps.

    Between steps would prove nothing: there would be no attempt in flight to
    abandon. This waits until the third step has already called the engine.
    """
    stop = {"now": False}

    def asked():
        if stop["now"]:
            return True
        block = model.blocks["burner"]
        if block.carried.get("seconds", 0.0) >= 2.0 and block.adapter.calls > 6:
            stop["now"] = True
        return stop["now"]

    return asked


class ARejectedSweepAdvancesNothing(unittest.TestCase):
    """The heart of it: sweeps are attempts, and only one of them happened."""

    def test_a_coupling_loop_asks_many_times_and_burns_once(self):
        model, adapter = coupled()
        model.run()
        # Four macro steps, several sweeps each: the calls prove the loop
        # really iterated, and the seconds prove it did not accumulate.
        self.assertGreater(adapter.calls, 4,
                           "the loop did not iterate, so this proves nothing")
        self.assertAlmostEqual(burned(model), 4.0, places=12)

    def test_an_implicit_macro_step_asks_many_times_and_burns_once(self):
        model, adapter = coupled(coupling_time="end")
        model.run()
        self.assertGreater(adapter.calls, 4)
        self.assertAlmostEqual(burned(model), 4.0, places=12)

    def test_an_implicit_step_iterates_a_lone_engine_too(self):
        """`coupling_time = 'end'` re-solves the interval for every engine."""
        model, _adapter = alone(coupling_time="end")
        model.run()
        self.assertAlmostEqual(burned(model), 4.0, places=12)

    def test_how_hard_the_loop_worked_does_not_change_what_it_burned(self):
        loose, _ = coupled(coupling_tol=1e-3)
        tight, _ = coupled(coupling_tol=1e-12)
        loose.run()
        tight.run()
        self.assertAlmostEqual(burned(loose), 4.0, places=12)
        self.assertAlmostEqual(burned(tight), 4.0, places=12)

    def test_without_the_rewind_it_would_have_been_wrong(self):
        """What this file defends against, made to happen on purpose.

        A block that reports itself as carrying nothing is never checkpointed,
        so its inventory survives the sweeps that were thrown away. Each sweep
        then burns another interval and answers about a fuel the last sweep
        already spent, and the loop chases an answer that moves every time it
        is asked - so it does not converge at all.

        Worth writing down, because it is the good case. The same defect in a
        slower-burning engine converges perfectly well onto a number that is
        wrong by however many sweeps it took, and nothing says so.
        """
        model, adapter = coupled()
        model.blocks["burner"].carries_state = lambda: False
        with self.assertRaises(g4system.ConvergenceError) as caught:
            model.run()
        self.assertIn("burner", str(caught.exception))
        # One macro step of one second, and the inventory is many seconds in.
        self.assertGreater(burned(model), 8.0)
        self.assertAlmostEqual(burned(model), float(adapter.calls), places=12)

    def test_the_shared_composition_is_the_accepted_sweep_not_the_last(self):
        model, _ = coupled()
        model.run()
        composition = model.materials.composition(REGION)
        left = composition["atom_densities"]["U235"]
        # 4 s burned out of 100, warmed a little by its own feedback. A
        # composition left behind by a rejected sweep would sit far below
        # this, near 100 minus the number of calls.
        self.assertGreater(left, 95.0)
        self.assertLess(left, 97.0)
        self.assertAlmostEqual(model.materials.as_of(REGION), 4.0, places=12)

    def test_a_step_counter_is_not_advanced_by_sweeps(self):
        """`every N steps` must not quietly become `every N sweeps`."""
        model, _ = coupled()
        model.run()
        self.assertEqual(model.blocks["burner"]._step, 4)

    def test_an_abandoned_step_puts_the_engine_back(self):
        model, _ = coupled()
        result = model.run(cancel=cancel_after_two_steps(model))
        self.assertTrue(result.cancelled)
        # Two steps accepted; the third was abandoned mid-sweep and left
        # nothing behind it.
        self.assertAlmostEqual(burned(model), 2.0, places=12)


class ATriggeredEngineCanBeInALoop(unittest.TestCase):
    """`on_trigger` was refused from an iterated step, and no longer is.

    Not because of an inventory - the adapter behind it rebuilds from its
    request like any other. Because the *block* keeps bookkeeping: how many
    steps have passed, what the inputs were at the last real call, and the
    surrogate fitted to them. `_fires` reads all three, so a sweep that left
    them advanced would change which later steps run the solver at all -
    `every N steps` quietly becoming `every N sweeps`.

    Checkpointing that bookkeeping is what makes the combination usable, and
    it is worth its own tests because nothing about it is physics and it would
    be easy to leave out.
    """

    def setUp(self):
        self.fired = []

    def slow_adapter(self):
        fired = self.fired

        class Slow(g4engine.Adapter):
            ID = "slow"

            def produces(self):
                return ["heat_source"]

            def needs(self):
                return ["temperature"]

            def repeatable(self):
                return True

            def evaluate(self, request, ctx=None):
                fired.append(round(request.t0, 6))
                warmth = (request.inputs.get("temperature") or {}).get(
                    REGION, 300.0)
                return g4engine.Response(
                    {key: 1000.0 + 0.5 * (warmth - 300.0)
                     for key in request.wants})

        return Slow("slow")

    def model(self, every=2):
        model = g4system.System("triggered inside a loop")
        slow = g4engine.EngineBlock("slow", self.slow_adapter(), "on_trigger",
                                    regions=[REGION],
                                    wants=[("heat_source", REGION)])
        slow.every = every
        model.add(slow)
        warm = g4engine.AnalyticAdapter(
            "warm", produces=["temperature"], needs=["heat_source"],
            formulas={"temperature": "300 + 0.1 * heat_source"})
        model.add(g4engine.EngineBlock("warm", warm, "per_step",
                                       regions=[REGION],
                                       wants=[("temperature", REGION)]))
        model.connect("slow", port("heat_source"), "warm", port("heat_source"))
        model.connect("warm", port("temperature"), "slow", port("temperature"))
        model.solver.update(dict(t_start=0.0, t_end=6.0, dt=1.0,
                                 coupling="picard"))
        return model

    def test_the_bookkeeping_is_what_makes_it_carry_state(self):
        model = self.model()
        self.assertTrue(model.blocks["slow"].carries_state())
        self.assertTrue(model.blocks["slow"].recoverable())

    def test_it_runs_at_all(self):
        self.model().run()                       # refused before stage 5

    def test_the_counter_counts_steps_and_not_sweeps(self):
        model = self.model()
        model.run()
        self.assertEqual(model.blocks["slow"]._step, 6)

    def test_the_cadence_is_the_one_that_was_asked_for(self):
        model = self.model(every=2)
        model.run()
        # Six steps, every second one: the solver runs at t = 0, 2 and 4 and
        # the steps between hold its last answer. A sweep-advanced counter
        # would scatter these across the run instead.
        self.assertEqual(sorted(set(self.fired)), [0.0, 2.0, 4.0])


class ARestartIsTheSameRunContinued(unittest.TestCase):
    """Stopping and carrying on is not an approximation of not stopping."""

    def whole(self):
        model, _ = coupled()
        return model, model.run()

    def split(self, at=2.0):
        first, _ = coupled()
        first.solver["t_end"] = at
        record = first.run().restart
        # Through a file, because that is what a restart record is for.
        record = json.loads(json.dumps(record))
        second, _ = coupled()
        return second, second.run(resume=record)

    def test_the_numbers_are_the_same_to_the_last_bit(self):
        whole, from_whole = self.whole()
        split, from_split = self.split()
        self.assertEqual(from_whole.final("burner." + port("heat_source")),
                         from_split.final("burner." + port("heat_source")))
        self.assertEqual(burned(whole), burned(split))

    def test_the_continued_run_starts_where_the_first_stopped(self):
        _split, result = self.split(at=2.0)
        self.assertEqual(result.t[0], 2.0)
        self.assertEqual(result.t[-1], 4.0)

    def test_it_survives_being_written_to_a_file_exactly(self):
        model, _ = coupled()
        record = model.run().restart
        again = json.loads(json.dumps(record))
        self.assertEqual(json.dumps(again, sort_keys=True),
                         json.dumps(record, sort_keys=True))

    def test_the_inventory_comes_back_and_not_only_the_state_vector(self):
        first, _ = coupled()
        first.solver["t_end"] = 2.0
        record = json.loads(json.dumps(first.run().restart))
        second, _ = coupled()
        second.run(resume=record)
        # Had only the ODE state been restored, the burner would have started
        # over and burned 2 s across the second run rather than reaching 4.
        self.assertAlmostEqual(burned(second), 4.0, places=12)

    def test_the_shared_composition_comes_back_too(self):
        first, _ = coupled()
        first.solver["t_end"] = 2.0
        record = json.loads(json.dumps(first.run().restart))
        second, _ = coupled()
        second.validate()
        second._layout_state()
        held = {}
        _t, _y = second._apply_restart(record, held)
        self.assertIsNotNone(second.materials.composition(REGION))
        self.assertAlmostEqual(second.materials.as_of(REGION), 2.0, places=12)

    def test_a_cancelled_run_still_leaves_something_to_continue_from(self):
        model, _ = coupled()
        result = model.run(cancel=cancel_after_two_steps(model))
        self.assertTrue(result.cancelled)
        self.assertIsNotNone(result.restart)
        self.assertAlmostEqual(result.restart["t"], 2.0, places=12)

    def test_a_record_from_a_different_model_is_refused(self):
        model, _ = coupled()
        record = model.run().restart
        other = g4system.System("something else")
        other.add(reader_block("reader"))
        other.solver.update(dict(t_start=0.0, t_end=4.0, dt=1.0))
        with self.assertRaises(g4system.SystemError) as caught:
            other.run(resume=record)
        self.assertIn("different model", str(caught.exception))

    def test_something_that_is_not_a_record_is_refused(self):
        model, _ = coupled()
        with self.assertRaises(g4system.SystemError) as caught:
            model.run(resume={"t": 2.0})
        self.assertIn("not a restart record", str(caught.exception))

    def test_a_record_already_past_the_end_says_so(self):
        model, _ = coupled()
        record = model.run().restart
        again, _ = coupled()
        with self.assertRaises(g4system.SystemError) as caught:
            again.run(resume=record)
        self.assertIn("already reached", str(caught.exception))


class AnEngineAndTheClockMustAgree(unittest.TestCase):
    """The check that catches the failure this whole file exists to prevent."""

    def double_burner(self):
        adapter = Burner("burner")
        adapter.burn = lambda request: (
            (request.state or {}).get("seconds", 0.0)
            + 2 * (request.t1 - request.t0))
        return adapter

    def test_an_engine_that_burns_twice_and_reports_once_is_caught(self):
        model, _ = alone(self.double_burner())
        with self.assertRaises(g4system.SystemError) as caught:
            model.run()
        message = str(caught.exception)
        self.assertIn("burner", message)
        self.assertIn("come apart", message)

    def test_the_message_says_which_way_and_by_how_much(self):
        model, _ = alone(self.double_burner())
        with self.assertRaises(g4system.SystemError) as caught:
            model.run()
        self.assertIn("+1", str(caught.exception))

    def test_an_engine_keeping_its_own_time_correctly_is_not_accused(self):
        model, _ = alone()
        model.run()                              # no complaint
        self.assertAlmostEqual(
            model.blocks["burner"].state_time(), 4.0, places=12)

    def test_a_state_with_no_clock_is_not_falsely_accused(self):
        """Most carried state has no clock, and silence is not a failure."""
        adapter = Burner("burner")
        plain = adapter.evaluate

        def without_a_clock(request, ctx=None):
            answer = plain(request, ctx)
            answer.state.pop("at")
            return answer

        adapter.evaluate = without_a_clock
        model, _ = alone(adapter)
        model.run()
        # Falls back to what the last commit wrote, which is honest rather
        # than a check that passes by construction.
        self.assertAlmostEqual(
            model.blocks["burner"].state_time(), 4.0, places=12)

    def test_a_precompute_engine_is_not_accused_of_the_step_length(self):
        """`initialize` is asked at a moment, not across the first step.

        It would otherwise be told to be at t1 while its own state honestly
        said t0, and every run with a state-carrying precompute would stop on
        its first step for a drift that was only the length of that step.
        """
        adapter = Burner("burner")
        model = g4system.System("precomputed")
        model.add(burner_block(adapter, usage="precompute"))
        model.solver.update(dict(t_start=0.0, t_end=4.0, dt=1.0))
        model.run()                              # no complaint
        self.assertAlmostEqual(
            model.blocks["burner"].state_time(), 0.0, places=12)

    def test_only_a_commit_moves_the_clock(self):
        block = burner_block(Burner("burner"))
        self.assertIsNone(block.state_time())
        block.commit(0.0, 7.0)
        self.assertAlmostEqual(block.state_time(), 7.0, places=12)


class OneBodyHasOneOwner(unittest.TestCase):
    """Two engines burning the same fuel is a study that counts a burn twice."""

    def two_burners(self):
        model = g4system.System("two owners")
        model.add(burner_block(Burner("burner")))
        model.add(g4engine.EngineBlock("other", Burner("other"), "per_step",
                                       regions=[REGION],
                                       wants=[("heat_source", REGION)]))
        model.solver.update(dict(t_start=0.0, t_end=2.0, dt=1.0))
        return model

    def test_two_engines_burning_one_body_are_refused_before_the_run(self):
        with self.assertRaises(g4system.SystemError) as caught:
            self.two_burners().run()
        message = str(caught.exception)
        self.assertIn(REGION, message)
        self.assertIn("burner", message)
        self.assertIn("other", message)

    def test_one_owner_is_fine(self):
        model, _ = alone()
        model.run()
        self.assertEqual(model.materials.owner_of(REGION), "burner")

    def test_the_composition_carries_its_time_and_its_author(self):
        model, _ = alone()
        model.run()
        self.assertIn("U235",
                      model.materials.composition(REGION)["atom_densities"])
        self.assertAlmostEqual(model.materials.as_of(REGION), 4.0, places=12)
        self.assertEqual(model.materials.published_by(REGION), "burner")

    def test_a_body_nobody_burned_is_unknown_rather_than_unchanged(self):
        """Silence must not be read as 'still what the study said'."""
        model, _ = alone()
        model.run()
        self.assertIsNone(model.materials.composition("Clad"))
        self.assertIsNone(model.materials.as_of("Clad"))

    def test_a_second_run_does_not_inherit_the_first_run_composition(self):
        model, _ = alone()
        model.run()
        first = model.materials.composition(REGION)["atom_densities"]["U235"]
        model.run()
        second = model.materials.composition(REGION)["atom_densities"]["U235"]
        self.assertAlmostEqual(first, second, places=12)

    def test_the_result_says_what_the_matter_ended_as(self):
        model, _ = alone()
        result = model.run()
        said = " ".join(result.messages)
        self.assertIn("Shared composition", said)
        self.assertIn(REGION, said)


class WhatCannotBePutBackIsStillRefused(unittest.TestCase):
    """The escape hatch, and the control that shows the rule still bites."""

    def test_an_engine_holding_something_outside_this_process_is_refused(self):
        adapter = Burner("burner")
        adapter.recoverable = lambda: False
        model, _ = coupled(adapter)
        with self.assertRaises(g4system.SystemError) as caught:
            model.run()
        message = str(caught.exception)
        self.assertIn("burner", message)
        self.assertIn("cannot be put back", message)

    def test_the_default_is_that_it_can_be(self):
        self.assertTrue(g4engine.Adapter("plain").recoverable())
        self.assertTrue(Burner("burner").recoverable())

    def test_a_block_carrying_nothing_needs_no_checkpoint(self):
        block = g4system.Block("plain")
        self.assertFalse(block.carries_state())
        self.assertTrue(block.recoverable())
        self.assertIsNone(block.checkpoint())


class ACheckpointSurvivesAFileExactly(unittest.TestCase):
    """The packing under a restart record, tested on the shapes it exists for.

    A checkpoint never leaves memory between sweeps, so none of this matters
    there. A restart record is written to a file, and the shapes JSON cannot
    hold are exactly the ones a checkpoint is full of: `(quantity, region)`
    keys, the nested pairs a surrogate keys its slopes by, and `Field`
    objects. Flattened to strings they would come back as text that looks
    like a key and matches nothing, and a surrogate would quietly refit
    itself around inputs it no longer recognised.
    """

    def round_trip(self, value):
        packed = g4system._packed(value)
        json.dumps(packed)                       # it has to be writable at all
        return g4system._unpacked(json.loads(json.dumps(packed)))

    def test_a_tuple_key_comes_back_a_tuple_key(self):
        original = {("temperature", "Core"): 900.0, ("k_eff", None): 1.01}
        self.assertEqual(self.round_trip(original), original)

    def test_a_surrogate_keyed_by_pairs_of_pairs_comes_back_whole(self):
        surrogate = g4engine.Surrogate("s", produces=["heat_source"],
                                       needs=["temperature"], regions=[REGION])
        surrogate.update({("temperature", REGION): 300.0},
                         {("heat_source", REGION): 1000.0})
        surrogate.update({("temperature", REGION): 400.0},
                         {("heat_source", REGION): 1100.0})
        self.assertTrue(surrogate.slopes, "nothing was fitted, so this proves nothing")
        snapshot = surrogate.checkpoint()
        restored = g4engine.Surrogate("s", produces=["heat_source"],
                                      needs=["temperature"], regions=[REGION])
        restored.restore(self.round_trip(snapshot))
        self.assertEqual(restored.slopes, surrogate.slopes)
        self.assertEqual(restored.basis, surrogate.basis)
        self.assertEqual(restored.values, surrogate.values)
        self.assertEqual(restored.history, surrogate.history)
        self.assertEqual(restored.samples, surrogate.samples)
        # And it answers the same afterwards, which is the point of keeping it.
        current = {("temperature", REGION): 500.0}
        self.assertEqual(restored.value("heat_source", REGION, current),
                         surrogate.value("heat_source", REGION, current))

    def test_a_field_comes_back_a_field_and_not_a_dictionary(self):
        field = g4engine.Field([0, 0.5, 1.0], [300.0, 500.0], "local",
                               measures=[1.0, 3.0], axis="r", body="Fuel")
        back = self.round_trip({"t": field})["t"]
        self.assertIsInstance(back, g4engine.Field)
        self.assertEqual((back.edges, back.values, back.kind),
                         (field.edges, field.values, field.kind))
        self.assertEqual((back.measures, back.axis, back.body),
                         ([1.0, 3.0], "r", "Fuel"))

    def test_a_record_may_not_name_an_arbitrary_class_to_build(self):
        """A record is a file, and a file can have been edited."""
        with self.assertRaises(g4system.SystemError) as caught:
            g4system._unpacked({"~kind": "os.system", "~value": "calc"})
        self.assertIn("not something a record may contain",
                      str(caught.exception))

    def test_plain_json_is_left_plain(self):
        """Nothing is wrapped that did not need wrapping."""
        original = {"seconds": 4.0, "regions": {"Core": {"U235": 1.0}},
                    "names": ["a", "b"], "at": None}
        self.assertEqual(g4system._packed(original), original)
        self.assertEqual(self.round_trip(original), original)


class ThroughAStudy(unittest.TestCase):
    """A restart has to be reachable from a study, not only from a script."""

    def plan(self, t_end):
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
        study = g4study.Study("resumable")
        study.goals = [g4study.Goal(quantity="temperature", where=["Fuel"])]
        study.engine_uses = [g4study.EngineUse(
            "analytic", usage="per_step", produces=["heat_source"],
            params={"formulas": {"heat_source": "1000.0"}})]
        study.schedule.update(t_end=t_end, dt=1)
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)
        return plan

    def test_a_study_run_carries_a_restart_record_out(self):
        plan = self.plan(10)
        result = plan.run()
        self.assertIsNotNone(result.restart)
        self.assertAlmostEqual(result.restart["t"], 10.0, places=12)
        self.assertEqual(plan.restart()["t"], result.restart["t"])

    def test_a_study_can_be_continued_from_one(self):
        record = json.loads(json.dumps(self.plan(5).run().restart))
        plan = self.plan(10)
        result = plan.run(resume=record)
        self.assertAlmostEqual(result.t[0], 5.0, places=12)
        self.assertAlmostEqual(result.t[-1], 10.0, places=12)

    def test_the_continued_run_says_it_is_one(self):
        record = json.loads(json.dumps(self.plan(5).run().restart))
        result = self.plan(10).run(resume=record)
        self.assertIn("Continued from a restart record",
                      " ".join(result.messages))

    def test_a_plan_that_has_not_run_has_nothing_to_continue(self):
        self.assertIsNone(self.plan(10).restart())


if __name__ == "__main__":
    unittest.main(verbosity=2)
