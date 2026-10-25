"""
Stage 9, M1-2d-1 (C:/dev/stage9_measurements/m1/m1_2/m1_2d/M1_2D_READING.md; Gate's ruling GATE_M1_2D_WORD_MSG.txt): a
wire that says it is lagged. Two engines that feed each other are a cycle, which explicit coupling refuses ("Cyclic
external-engine coupling ... put an explicit physical state/lag between the engines"). A use stating `lag:
{"temperature": 1}` is handed that input one macro step late: the answer its producer last gave, taken once at the
step's start - and before the producer has answered at all, the body's stated start, never the 0.0 a held port
starts at.

Two analytic engines through the real compile, A answering heat_source from temperature, B temperature from
heat_source (and t), explicit coupling:

- L1: unlagged, the run refuses the cycle by its own words (a pin of what stands).
- L2: lagged, A is called before B in every step, and is handed at each call B's answer of the step before; at its
  first, B's stated start (the body's temperature), not 0.0. A lagged value is taken once a step: asked again within
  the step, after B has answered, it is the same.
- L3: A's log says, at each call, whose answer it was handed and of when - or that it was the start's.
- L4: refused by name - a lag on a quantity the use does not need, a lag that is not 1, a lag on a quantity whose
  body states no start.

    python tests/test_lagged_wire.py
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import g4catalog  # noqa: E402
import g4compile  # noqa: E402
import g4engine  # noqa: E402
import g4gen  # noqa: E402
import g4molecule  # noqa: E402
import g4regions  # noqa: E402
import g4study  # noqa: E402
import g4system  # noqa: E402

DT, T_END = 5.0, 20.0


def one_box():
    config = g4gen.default_config()
    config["volumes"] = [{"name": "Core", "shape": "box", "mother": "World", "unit": "cm",
                          "params": {"half_x": 1, "half_y": 1, "half_z": 1}, "pos": {"x": 0, "y": 0, "z": 0},
                          "pos_unit": "cm", "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Core"].mixture = g4molecule.Mixture([(g4molecule.lookup("Fe"), 1)], density=7.8)
    return spec


def a_study(lag=None):
    """A: heat_source from the temperature it is handed. B: temperature from A's heat_source and t, so every answer of
    B is its own."""
    a_params = {"formulas": {"heat_source": "10 + 0.01 * temperature_Core"}, "needs": ["temperature"],
                "where": ["Core"]}
    if lag is not None:
        a_params["lag"] = lag
    study = g4study.Study("lagged")
    study.goals = [g4study.Goal(quantity="temperature", where=["Core"])]
    study.engine_uses = [
        g4study.EngineUse("analytic", usage="per_step", produces=["heat_source"], params=a_params),
        g4study.EngineUse("analytic", usage="per_step", produces=["temperature"],
                          params={"formulas": {"temperature": "300 + 0.1 * heat_source_Core + t"},
                                  "needs": ["heat_source"], "where": ["Core"]})]
    for use in study.engine_uses:
        use.pinned = True
    study.schedule.update(t_end=T_END, dt=DT)
    return study


def ran(study):
    """The plan, its run, and every call in order: (the engine's use id, t0, its inputs, its answers, its fields)."""
    spec = one_box()
    plan = g4compile.compile_study(study, spec)
    calls = []
    evaluate = g4engine.AnalyticAdapter.evaluate

    def counted(self, request, ctx=None):
        response = evaluate(self, request, ctx)
        calls.append((self.name, float(request.t0), dict(request.inputs), dict(response.values),
                      dict(request.fields or {})))
        return response

    with mock.patch.object(g4engine.AnalyticAdapter, "evaluate", counted):
        result = plan.run()
    return plan, result, calls, spec


class UnlaggedTheCycleIsRefused(unittest.TestCase):

    def test_l1_the_run_refuses_the_cycle_by_its_own_words(self):
        spec = one_box()
        plan = g4compile.compile_study(a_study(), spec)
        self.assertEqual(plan.problems, [])
        with self.assertRaisesRegex(Exception, "Cyclic external-engine coupling"):
            plan.run()


class LaggedTheWireCarriesTheLastAnswer(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.plan, cls.result, cls.calls, cls.spec = ran(a_study(lag={"temperature": 1}))
        names = list(cls.plan.engines)
        cls.a, cls.b = (cls.plan.engines[n] for n in names)

    def by(self, block):
        return [c for c in self.calls if c[0] == block.adapter.name]

    def test_l2_a_is_called_before_b_in_every_step(self):
        order = [(t0, name) for name, t0, _i, _v, _f in self.calls]
        for t0 in sorted({t for t, _n in order}):
            step = [name for t, name in order if t == t0]
            self.assertEqual(step, [self.a.adapter.name, self.b.adapter.name], (t0, step))

    def test_l2_a_is_handed_bs_answer_of_the_step_before_and_first_its_start(self):
        a_calls, b_calls = self.by(self.a), self.by(self.b)
        handed = [c[2]["temperature"]["Core"] for c in a_calls]
        start = self.spec.regions["Core"].temperature
        self.assertEqual(handed[0], start)
        self.assertNotEqual(handed[0], 0.0)
        answered = [c[3][("temperature", "Core")] for c in b_calls]
        self.assertEqual(handed[1:], answered[:-1])

    def test_l2_a_lagged_value_is_taken_once_a_step(self):
        model = self.plan.model
        t_last = self.by(self.a)[-1][1]
        before = dict(model.lagged_inputs(t_last))
        self.b._held["temperature@Core"] = -1.0                        # B "answers" again within the step
        self.assertEqual(dict(model.lagged_inputs(t_last)), before)

    def test_l3_as_log_says_what_it_was_handed(self):
        said = [line for line in self.a.log_lines if "handed one macro step late" in line]
        self.assertEqual(len(said), len(self.by(self.a)), self.a.log_lines)
        self.assertIn("the start's, no answer yet", said[0])
        self.assertIn(f"answer of t0 = {self.by(self.b)[0][1]:g} s", said[1])


    def test_l5_a_lagged_shape_before_any_answer_is_no_shape_and_said(self):
        """Gate's added test: a shape has no start; before its source has answered the lagged shape wire carries None,
        which the consumer takes by its own rule for an absent shape (no field, `_incoming_fields`), and says."""
        first = self.by(self.a)[0]
        self.assertNotIn("temperature", first[4])
        said = [line for line in self.a.log_lines if "no shape yet" in line]
        self.assertEqual(len(said), 1, self.a.log_lines)
        self.assertTrue(said[0].startswith("t 0 s: temperature.profile@Core"), said[0])


class ABadLagIsRefusedByName(unittest.TestCase):

    def problems(self, lag):
        return " ".join(g4compile.compile_study(a_study(lag=lag), one_box()).problems)

    def test_l4_a_lag_on_a_quantity_the_use_does_not_need(self):
        self.assertIn("lag names heat_source", self.problems({"heat_source": 1}))

    def test_l4_a_lag_that_is_not_one(self):
        for steps in (0, 2, 1.5, "1"):
            with self.subTest(steps=steps):
                self.assertIn(f"lag {steps!r} on temperature", self.problems({"temperature": steps}))

    def test_l4_a_lag_on_a_quantity_whose_body_states_no_start(self):
        study = a_study()
        study.engine_uses[1].params["lag"] = {"heat_source": 1}         # B lagged on A's heat_source: no start
        said = " ".join(g4compile.compile_study(study, one_box()).problems)
        self.assertIn("no start", said)


if __name__ == "__main__":
    print("A LAGGED WIRE HANDS THE LAST ANSWER, ONE MACRO STEP LATE")
    unittest.main(verbosity=1)
