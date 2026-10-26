"""
Stage 9, M1-3a (C:/dev/stage9_measurements/m1/m1_3/M1_3_READING.md (b); Gate's ruling GATE_M1_3_READING_WORD_MSG.txt):
a per_step engine called at NAMED times, as its use states - the k checks' cadence. M1-2a gave a per_step use `every`
N steps; the k checks fall at stated model times (0, 300, 900, ... s), so a use may state `at`: [t0, ...] in place of
`every`, and is called at exactly the steps whose t0 it lists, holding its answer between (M1-2a's held ports and
answered_at). Here an analytic per_step use stating at [0, 15, 30] on a 10-step run at dt 5 s:

- A1: it is called at t0 = 0, 15 and 30 s alone - 3 calls, not 10.
- A2: between calls its port holds its last answer, and answered_at says at every sample which call it holds (the
  latest at or before the sample's t), reopened as written by the saved run.
- A3: like every > 1, it has no surrogate: a domain reads the held answer through a wire.
- A4: refused by name - a time off the clock's dt grid; a time outside the clock (before its start, at or after its
  end); at together with every; times not in order, or one repeated; an at that is not a list of numbers; at on a use
  that is not per_step.
- A5 (a pin): a use stating neither is called each step, as before.
- A6 (a pin, a guard of the mend's new refusal; Gate's ruling GATE_M1_3A_WORD_MSG.txt): at on an engine that answers
  its state at its step's end is refused, as every > 1 is (M1-2a's (e)).

    python tests/test_engine_at.py
"""
import os
import sys
import tempfile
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
import g4runfile  # noqa: E402
import g4study  # noqa: E402
import g4studytypes  # noqa: E402

DT, STEPS = 5.0, 10
AT = [0.0, 15.0, 30.0]


def one_box():
    config = g4gen.default_config()
    config["volumes"] = [{"name": "Core", "shape": "box", "mother": "World", "unit": "cm",
                          "params": {"half_x": 1, "half_y": 1, "half_z": 1}, "pos": {"x": 0, "y": 0, "z": 0},
                          "pos_unit": "cm", "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Core"].mixture = g4molecule.Mixture([(g4molecule.lookup("Fe"), 1)], density=7.8)
    return spec


def a_study(at=AT, usage="per_step", every=None):
    """A box heated by an analytic use whose answer is 7 W + 1 W/s x its call's t0, so each call's answer is its own."""
    study = g4study.Study("at")
    study.goals = [g4study.Goal(quantity="temperature", where=["Core"])]
    params = {"formulas": {"heat_source": "7.0 + t"}, "where": ["Core"]}
    if at is not None:
        params["at"] = at
    if every is not None:
        params["every"] = every
    study.engine_uses = [g4study.EngineUse("analytic", usage=usage, produces=["heat_source"], params=params)]
    study.engine_uses[0].pinned = True
    study.schedule.update(t_end=DT * STEPS, dt=DT)
    return study


def ran(study):
    """The study run through the real doors, and (t0, its answer) for every call its engine was asked."""
    spec = one_box()
    study.resolve(g4catalog.SystemView(spec))
    calls = []
    evaluate = g4engine.AnalyticAdapter.evaluate

    def counted(self, request, ctx=None):
        response = evaluate(self, request, ctx)
        calls.append((float(request.t0), float(response.values[("heat_source", "Core")])))
        return response

    with mock.patch.object(g4engine.AnalyticAdapter, "evaluate", counted):
        outcome = g4studytypes.run_study(study, spec)
    best = outcome.best()
    assert best is not None, outcome.describe()
    return best, calls


def held(calls, time):
    """The call a sample at `time` holds: the latest made at or before it."""
    return max((c for c in calls if c[0] <= time + 1e-9), key=lambda c: c[0])


def problems_of(study):
    return g4compile.compile_study(study, one_box()).problems


class APerStepEngineIsCalledAtNamedTimes(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.done, cls.calls = ran(a_study())
        cls.block = next(iter(cls.done.plan.engines.values()))
        cls.port = f"{cls.block.name}.heat_source@Core"

    def test_a1_it_is_called_at_the_named_times_alone(self):
        self.assertEqual([t0 for t0, _answer in self.calls], AT)

    def test_a2_its_port_holds_the_last_answer_and_answered_at_says_which(self):
        t = self.done.result.t
        self.assertEqual(list(self.done.result.series(self.port)), [held(self.calls, time)[1] for time in t])
        name = f"{self.block.name}.answered_at"
        expected = [held(self.calls, time)[0] for time in t]
        self.assertEqual(list(self.done.result.series(name)), expected)
        with tempfile.TemporaryDirectory() as folder:
            g4runfile.save(self.done.plan, self.done.result, folder=folder)
            self.assertEqual(list(g4runfile.load(folder).series(name)), expected)

    def test_a3_no_surrogate_a_domain_reads_the_held_answer_through_a_wire(self):
        self.assertIsNone(self.block.surrogate)
        self.assertIsNotNone(self.done.plan.model.connection_into("model", "heat_source@Core"))


class ABadAtIsRefusedByName(unittest.TestCase):

    def said(self, **kw):
        return " ".join(problems_of(a_study(**kw)))

    def test_a4_a_time_off_the_dt_grid(self):
        self.assertIn("not on the clock's dt grid", self.said(at=[0.0, 7.0]))

    def test_a4_a_time_outside_the_clock(self):
        for at in ([-5.0, 0.0], [0.0, DT * STEPS], [0.0, DT * STEPS + DT]):
            with self.subTest(at=at):
                self.assertIn("outside the clock", self.said(at=at))

    def test_a4_at_together_with_every(self):
        self.assertIn("at and every together", self.said(at=AT, every=2))

    def test_a4_times_not_in_order_or_repeated(self):
        for at in ([15.0, 0.0], [0.0, 15.0, 15.0]):
            with self.subTest(at=at):
                self.assertIn("in order, each once", self.said(at=at))

    def test_a4_an_at_that_is_not_a_list_of_numbers(self):
        for at in (15.0, "0, 15", [0.0, "x"], [], [True]):
            with self.subTest(at=at):
                self.assertIn("a list of the model times", self.said(at=at))

    def test_a6_at_on_an_engine_answering_at_its_steps_end(self):
        with mock.patch.object(g4engine.AnalyticAdapter, "answers_at_step_end", lambda self: True, create=True):
            self.assertIn("answers its state at its step's end", self.said())

    def test_a4_at_on_a_use_that_is_not_per_step(self):
        for usage in ("precompute", "on_trigger"):
            with self.subTest(usage=usage):
                self.assertIn(f"a {usage} use is not called at named steps", self.said(usage=usage))


class NeitherIsAsItWas(unittest.TestCase):

    def test_a5_called_each_step_with_its_surrogate(self):
        run, calls = ran(a_study(at=None))
        self.assertEqual([t0 for t0, _answer in calls], [DT * n for n in range(STEPS)])
        self.assertIsNotNone(next(iter(run.plan.engines.values())).surrogate)


if __name__ == "__main__":
    print("A PER_STEP ENGINE IS CALLED AT THE NAMED TIMES ITS USE STATES")
    unittest.main(verbosity=1)
