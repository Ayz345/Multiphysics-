"""An engine that continues from where it left off, and what that costs.

Every bridge in this app rebuilds from its request: a fresh directory, the
reference case copied in, the solve started from time zero. That is what makes
"previous run files are never reused as new results" enforceable, and it is
what lets an implicit coupling re-ask the same engine as often as it needs.

A depletion cannot work that way. An inventory is the answer to everything
that came before it, so burning along a study's own clock means one call
handing the next its composition. This is the mechanism for that, and it is
deliberately narrow:

  it is declared          `carry_state` on the connection. Never inferred, and
                          an engine returning state without saying so is an
                          error rather than a convenience.
  it gives up repeating   a carrying engine cannot be asked twice for one
                          interval and simply answer again. It can still take
                          part in one, by being put back to where the step
                          found it between sweeps - see `test_stateful_coupling`.
                          A bridge that keeps something this process cannot put
                          back says so, and is refused by name as before.
  it cannot go quiet      a carrying engine that answers without state would
                          silently restart from the beginning next call, so
                          that is refused too.
  it does not outlive     the carried state is emptied at every configure,
  the run                 which is once per run. A second run inheriting the
                          first one's inventory would be wrong in the worst
                          way available: reproducible until somebody ran the
                          study twice.
"""

import unittest

import g4compile
import g4engine
import g4system


REGION = "Core"


def port(quantity):
    return f"{quantity}@{REGION}"


class Counter(g4engine.Adapter):
    """An engine whose whole answer is how much it has been asked to do.

    Its state is a running total, so a lost or duplicated call is visible in
    the number rather than hidden inside a solver.
    """

    ID = "counter"

    def __init__(self, name, params=None, carry=True):
        super().__init__(name, params)
        self.carry = carry
        self.calls = 0
        self.seen = []

    def produces(self):
        return ["heat_source"]

    def needs(self):
        return []

    def carries_state(self):
        return self.carry

    def repeatable(self):
        return not self.carry

    def evaluate(self, request, ctx=None):
        self.calls += 1
        self.seen.append(dict(request.state))
        total = float(request.state.get("total", 0.0)) + (request.t1 - request.t0)
        values = {(q, r): total for q, r in request.wants}
        return g4engine.Response(values,
                                 state={"total": total} if self.carry else None)


def block(adapter, usage="per_step"):
    return g4engine.EngineBlock("counter", adapter, usage, regions=[REGION],
                                wants=[("heat_source", REGION)])


def model_with(adapter, **solver):
    model = g4system.System("carrying")
    model.add(block(adapter))
    model.solver.update(dict(t_start=0.0, t_end=4.0, dt=1.0))
    model.solver.update(solver)
    return model


class ItIsDeclaredNotInferred(unittest.TestCase):

    def test_an_ordinary_adapter_carries_nothing(self):
        self.assertFalse(g4engine.Adapter("plain").carries_state())
        self.assertFalse(g4engine.AnalyticAdapter("f").carries_state())

    def test_a_command_engine_says_so_in_its_connection(self):
        self.assertFalse(g4engine.CommandAdapter("c").carries_state())
        carrying = g4engine.CommandAdapter("c", params={"carry_state": True})
        self.assertTrue(carrying.carries_state())
        # And it gives up being repeatable by doing so, whatever else it says.
        self.assertFalse(g4engine.CommandAdapter(
            "c", params={"carry_state": True, "repeatable": True}).repeatable())

    def test_state_returned_without_declaring_it_is_an_error(self):
        adapter = Counter("counter", carry=False)
        adapter.carry = False
        adapter.evaluate = lambda request, ctx=None: g4engine.Response(
            {(q, r): 1.0 for q, r in request.wants}, state={"total": 1.0})
        with self.assertRaises(g4system.SystemError) as caught:
            model_with(adapter).run()
        self.assertIn("does not say it carries any", str(caught.exception))

    def test_declaring_it_and_answering_without_it_is_an_error(self):
        adapter = Counter("counter")
        adapter.evaluate = lambda request, ctx=None: g4engine.Response(
            {(q, r): 1.0 for q, r in request.wants})
        with self.assertRaises(g4system.SystemError) as caught:
            model_with(adapter).run()
        self.assertIn("silently start over", str(caught.exception))

    def test_state_must_be_numbers_that_survive_json(self):
        answer = g4engine.Response.from_dict(
            {"protocol": "g4exchange/1",
             "values": {"heat_source": {"Core": 1.0}},
             "state": {"total": float("inf")}})
        self.assertTrue(answer.errors)
        self.assertIn("state", " ".join(answer.errors))

    def test_it_travels_as_json_both_ways(self):
        request = g4engine.Request(wants=[("heat_source", "Core")], regions=[],
                                   state={"total": 3.0})
        self.assertEqual(request.to_dict()["state"], {"total": 3.0})
        answer = g4engine.Response.from_dict(
            {"protocol": "g4exchange/1",
             "values": {"heat_source": {"Core": 1.0}},
             "state": {"total": 3.0}})
        self.assertEqual(answer.errors, [])
        self.assertEqual(answer.state, {"total": 3.0})


class EachCallContinuesTheLast(unittest.TestCase):

    def test_the_inventory_accumulates_across_macro_steps(self):
        adapter = Counter("counter")
        result = model_with(adapter).run()
        self.assertEqual(adapter.calls, 4)
        # Four one-second steps, each adding its own length.
        self.assertAlmostEqual(result.final("counter." + port("heat_source")), 4.0)
        self.assertEqual(adapter.seen[0], {})
        self.assertEqual(adapter.seen[1], {"total": 1.0})
        self.assertEqual(adapter.seen[3], {"total": 3.0})

    def test_a_second_run_does_not_inherit_the_first(self):
        """The failure that would only appear the second time anyone ran it."""
        adapter = Counter("counter")
        model = model_with(adapter)
        first = model.run().final("counter." + port("heat_source"))
        second = model.run().final("counter." + port("heat_source"))
        self.assertAlmostEqual(first, 4.0)
        self.assertAlmostEqual(second, 4.0)
        self.assertEqual(adapter.seen[4], {}, "the second run began part-burned")


class ItCannotBeAskedTwice(unittest.TestCase):
    """Not repeatable, which is a different thing from not usable.

    Stage 5 split the two. Being asked twice and answering the same is one way
    to survive a sweep; being put back to the start of the step and asked
    again is the other. What is refused now is a bridge that can do neither.
    """

    def test_a_carrying_engine_is_not_repeatable(self):
        self.assertFalse(Counter("counter").repeatable())
        self.assertTrue(Counter("counter", carry=False).repeatable())

    def loop(self):
        """The carrying engine and a formula engine, each needing the other."""
        adapter = Counter("counter")
        adapter.needs = lambda: ["temperature"]
        model = g4system.System("loop with an inventory")
        model.add(block(adapter))
        reader = g4engine.AnalyticAdapter(
            "reader", produces=["temperature"], needs=["heat_source"],
            formulas={"temperature": "300 + heat_source"})
        model.add(g4engine.EngineBlock("reader", reader, "per_step",
                                       regions=[REGION],
                                       wants=[("temperature", REGION)]))
        model.connect("counter", port("heat_source"), "reader", port("heat_source"))
        model.connect("reader", port("temperature"), "counter", port("temperature"))
        model.solver.update(dict(t_end=1.0, dt=1.0, coupling="picard"))
        return model

    def test_the_loop_is_a_loop(self):
        self.assertEqual(self.loop()._exchange_groups(["counter", "reader"]),
                         [["counter", "reader"]])

    def test_a_loop_is_refused_when_the_engine_cannot_be_put_back(self):
        model = self.loop()
        model.blocks["counter"].adapter.recoverable = lambda: False
        with self.assertRaises(g4system.SystemError) as caught:
            model.run()
        message = str(caught.exception)
        self.assertIn("counter", message)
        self.assertIn("carries state forward", message)
        self.assertIn("cannot be put back", message)

    def test_the_same_loop_runs_when_it_can_be(self):
        """Which is the default, and is what stage 5 was for."""
        model = self.loop()
        self.assertTrue(model.blocks["counter"].recoverable())
        model.run()          # no refusal

    def test_the_same_loop_runs_once_the_carry_is_off(self):
        model = self.loop()
        model.blocks["counter"].adapter.carry = False
        model.blocks["counter"].adapter.evaluate = (
            lambda request, ctx=None: g4engine.Response(
                {(q, r): 1.0 for q, r in request.wants}))
        model.run()          # no refusal

    def test_an_implicit_step_is_refused_when_it_cannot_be_put_back(self):
        adapter = Counter("counter")
        adapter.recoverable = lambda: False
        model = model_with(adapter, coupling_time="end")
        with self.assertRaises(g4system.SystemError) as caught:
            model.run()
        message = str(caught.exception)
        self.assertIn("counter", message)
        self.assertIn("carries state forward", message)
        self.assertIn("coupling_time", message)

    def test_turning_the_carry_off_makes_it_usable_again(self):
        model = model_with(Counter("counter", carry=False), coupling_time="end")
        model.run()          # no refusal


class ThroughTheCompiler(unittest.TestCase):
    """Depletion is the reason this exists, so the rule that gated it moves."""

    def study(self, usage, carry):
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
        study = g4study.Study("Burning along the clock")
        study.goals = [g4study.Goal(quantity="activity", where=["Fuel"])]
        params = {"config": "examples/engines/pincell_burn.json",
                  "workdir": "tests/openmc_wsl"}
        if carry:
            params["carry_state"] = True
        study.engine_uses = [g4study.EngineUse(
            "openmc", usage=usage, produces=["activity"], params=params)]
        study.schedule.update(t_end=1, dt=1)
        return study, spec

    def test_per_step_depletion_without_a_carry_is_refused_with_a_way_out(self):
        study, spec = self.study("per_step", carry=False)
        plan = g4compile.compile_study(study, spec)
        self.assertFalse(plan.wired())
        message = " ".join(plan.problems)
        self.assertIn("post mode", message)
        self.assertIn("carry_state", message)

    def test_per_step_depletion_with_a_carry_is_allowed(self):
        study, spec = self.study("per_step", carry=True)
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)

    def test_post_depletion_is_unchanged(self):
        study, spec = self.study("post", carry=False)
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
