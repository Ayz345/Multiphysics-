"""
Stage 9, M1-2a (C:/dev/stage9_measurements/m1/m1_2/m1_2a/M1_2A_READING.md; Gate's ruling GATE_M1_2A_WORD_MSG.txt): a
per_step engine called every N steps, as its use states - read exactly, through the real compile.

A use's `every` was parsed for every usage (g4compile) and acted on by on_trigger alone, so a per_step use stating
every 12 was called every step, and nothing said so. Here an analytic per_step use stating every 12, on a 25-step run:

- T1: it is called at t0 = 0, 60 and 120 s alone - 3 calls, not 25.
- T2: between calls it holds its last answer, on its port; and a domain reads that held answer - the block has no
  surrogate to extrapolate it, and a wire carries the port (Gate's (b)).
- T3: the saved run says, at every sample, when the answer it holds was made (`answered_at`), reopened as written.
- T4: every 1 is as it was: called each step, with its surrogate.
- T5: refused by name - an every that is not a whole number of steps of at least 1; an every on a use that is not
  called by step; and every > 1 on an engine that answers its state at its step's end (Gate's (e): AK1's note would
  be wrong for it).

    python tests/test_engine_every.py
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

DT, STEPS, EVERY = 5.0, 25, 12
CALLED_AT = [0.0, 60.0, 120.0]


def one_box():
    config = g4gen.default_config()
    config["volumes"] = [{"name": "Core", "shape": "box", "mother": "World", "unit": "cm",
                          "params": {"half_x": 1, "half_y": 1, "half_z": 1}, "pos": {"x": 0, "y": 0, "z": 0},
                          "pos_unit": "cm", "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Core"].mixture = g4molecule.Mixture([(g4molecule.lookup("Fe"), 1)], density=7.8)
    return spec


def a_study(every=EVERY, usage="per_step"):
    """A box heated by an analytic use whose answer is 7 W + 1 W/s x its call's t0, so each call's answer is its own."""
    study = g4study.Study("every")
    study.goals = [g4study.Goal(quantity="temperature", where=["Core"])]
    params = {"formulas": {"heat_source": "7.0 + t"}, "where": ["Core"]}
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
    return max((c for c in calls if c[0] <= time), key=lambda c: c[0])


def problems_of(study):
    spec = one_box()
    return g4compile.compile_study(study, spec).problems


class APerStepEngineIsCalledEveryNSteps(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.done, cls.calls = ran(a_study())
        cls.block = next(iter(cls.done.plan.engines.values()))
        cls.port = f"{cls.block.name}.heat_source@Core"

    def test_t1_it_is_called_at_0_60_and_120_s_alone(self):
        self.assertEqual([t0 for t0, _answer in self.calls], CALLED_AT)

    def test_t2_its_port_holds_the_last_answer_between_calls(self):
        t, q = self.done.result.t, self.done.result.series(self.port)
        self.assertEqual(list(q), [held(self.calls, time)[1] for time in t])
        self.assertEqual(len(set(answer for _t0, answer in self.calls)), len(self.calls))   # each call its own

    def test_t2_a_domain_reads_the_held_answer_through_a_wire_not_a_surrogate(self):
        self.assertIsNone(self.block.surrogate)
        model = self.done.plan.model
        self.assertIsNotNone(model.connection_into("model", "heat_source@Core"))

    def test_t3_the_saved_run_says_when_each_answer_was_made(self):
        name = f"{self.block.name}.answered_at"
        t = self.done.result.t
        expected = [held(self.calls, time)[0] for time in t]
        self.assertEqual(list(self.done.result.series(name)), expected)
        with tempfile.TemporaryDirectory() as folder:
            g4runfile.save(self.done.plan, self.done.result, folder=folder)
            back = g4runfile.load(folder)
            self.assertEqual(list(back.result.series(name)), expected)


class EveryOneIsAsItWas(unittest.TestCase):

    def test_t4_called_each_step_with_its_surrogate(self):
        run, calls = ran(a_study(every=None))
        self.assertEqual([t0 for t0, _answer in calls], [DT * n for n in range(STEPS)])
        self.assertIsNotNone(next(iter(run.plan.engines.values())).surrogate)


class ABadEveryIsRefusedByName(unittest.TestCase):

    def test_t5_an_every_that_is_not_a_whole_number_of_at_least_one(self):
        for every in (0, -3, 2.5, "x", True):
            with self.subTest(every=every):
                said = " ".join(problems_of(a_study(every=every)))
                self.assertIn(f"every {every!r} is not a whole number of steps of at least 1", said)

    def test_t5_an_every_on_a_use_not_called_by_step(self):
        for usage in ("precompute", "post"):
            with self.subTest(usage=usage):
                said = " ".join(problems_of(a_study(every=2, usage=usage)))
                self.assertIn(f"a {usage} use is not called by step", said)

    def test_t5_every_above_one_on_an_engine_answering_at_its_steps_end(self):
        with mock.patch.object(g4engine.AnalyticAdapter, "answers_at_step_end", lambda self: True, create=True):
            said = " ".join(problems_of(a_study()))
        self.assertIn("answers its state at its step's end", said)

    def test_t5_every_stays_legal_on_on_trigger(self):
        self.assertFalse([p for p in problems_of(a_study(every=3, usage="on_trigger")) if "every" in p])


if __name__ == "__main__":
    print("A PER_STEP ENGINE IS CALLED EVERY N STEPS, AS ITS USE STATES")
    unittest.main(verbosity=1)
