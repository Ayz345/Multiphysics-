"""
What shipping the first coupled study found in the coupling loop itself.

Roadmap stage 5c put two real solvers in a loop in a saved study for the
first time - OpenMC and a finite-element solve, both asked once before the
clock starts - and measuring that loop found three things in the loop's own
code that no study or check had reached. Each section is one of them, and
each test here fails on the code before it was repaired, except where it says
it pins what must not change.

  1. An engine asked before the clock, or after it, published its own raw
     answer rather than its held one - so `coupling_relax` reached no partner,
     and the residual was measured against a relaxed value nobody was handed.

The engines are stand-ins: x = a + b y and y = c + d x, whose fixed point is
known, and whose every request is kept so what each was handed can be read.

    python tests/test_coupling_loop.py
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4blocks           # noqa: F401  (registers the block types)
import g4engine
import g4system

REGION = "Core"


def port(quantity):
    return f"{quantity}@{REGION}"


class Linear(g4engine.Adapter):
    """Answers `a + b * what it reads`, and keeps every value it was handed."""

    ID = "linear_standin"

    def __init__(self, name, makes, reads, a, b, extra=None):
        super().__init__(name, {})
        self.makes, self.reads, self.a, self.b = makes, reads, a, b
        self.extra = dict(extra or {})     # quantity -> callable(call number)
        self.handed = []

    def produces(self):
        return [self.makes] + sorted(self.extra)

    def needs(self):
        return [self.reads]

    def repeatable(self):
        return True

    def evaluate(self, request, ctx=None):
        read = request.inputs[self.reads][REGION]
        self.handed.append(read)
        values = {(self.makes, REGION): self.a + self.b * read}
        for quantity, answer in self.extra.items():
            values[(quantity, REGION)] = answer(len(self.handed))
        return g4engine.Response(values)


def loop(usage, relax, tol=1e-10, iters=400, extra=None):
    """Two stand-ins feeding each other, asked the way `usage` says."""
    model = g4system.System(f"two {usage} engines in a loop")
    a = Linear("a", "temperature", "heat_source", 300.0, 0.5)
    b = Linear("b", "heat_source", "temperature", 100.0, 0.8, extra=extra)
    model.add(g4engine.EngineBlock("A", a, usage, regions=[REGION],
                                   wants=[("temperature", REGION)]))
    model.add(g4engine.EngineBlock(
        "B", b, usage, regions=[REGION],
        wants=[("heat_source", REGION)] + [(q, REGION) for q in (extra or {})]))
    model.connect("A", port("temperature"), "B", port("temperature"))
    model.connect("B", port("heat_source"), "A", port("heat_source"))
    model.solver.update(dict(t_start=0.0, t_end=2.0, dt=1.0, coupling="picard",
                             coupling_tol=tol, coupling_iters=iters,
                             coupling_relax=relax))
    return model, a, b


def by_hand(relax, sweeps):
    """The same Gauss-Seidel, written out: what each engine is handed.

    A is asked first (the group runs in name order), reading B's held answer;
    each raw answer is blended into the held value with `relax`, from the
    default of zero before the first.
    """
    held_x = held_y = 0.0
    handed_a, handed_b = [], []
    for _ in range(sweeps):
        handed_a.append(held_y)
        x = 300.0 + 0.5 * held_y
        held_x = held_x + relax * (x - held_x)
        handed_b.append(held_x)
        y = 100.0 + 0.8 * held_x
        held_y = held_y + relax * (y - held_y)
    return handed_a, handed_b, held_x, held_y


FIXED_X = (300.0 + 0.5 * 100.0) / (1.0 - 0.5 * 0.8)      # 583.33...
FIXED_Y = 100.0 + 0.8 * FIXED_X


# ---------------------------------------------------------------------------
# 1. An engine asked before or after the clock publishes its held answer
# ---------------------------------------------------------------------------

class DampingReachesThePartner(unittest.TestCase):
    """What each engine is handed is the relaxed value, whatever its usage."""

    def check(self, usage):
        model, a, b = loop(usage, relax=0.5)
        result = model.run()
        self.assertGreater(len(b.handed), 5)
        handed_a, handed_b, _x, _y = by_hand(0.5, len(b.handed))
        for got, want in zip(b.handed, handed_b):
            self.assertAlmostEqual(got, want, places=9)
        for got, want in zip(a.handed, handed_a):
            self.assertAlmostEqual(got, want, places=9)
        return model, result

    def test_before_the_clock(self):
        """A precompute engine's partner is handed the blend, not the raw."""
        _model, result = self.check("precompute")
        self.assertAlmostEqual(result.final(f"A.{port('temperature')}"),
                               FIXED_X, places=6)

    def test_after_the_clock(self):
        self.check("post")

    def test_every_step_was_already_right(self):
        """Pins what must not change: a per_step loop always relaxed this way."""
        self.check("per_step")

    def test_the_first_partner_sees_half_the_first_answer(self):
        """The plainest case: A answers 300, B is handed 0 + 0.5 * 300."""
        _model, _a, b = loop("precompute", relax=0.5)
        _model.run()
        self.assertAlmostEqual(b.handed[0], 150.0, places=12)

    def test_undamped_the_answers_are_what_they_always_were(self):
        """At relax 1 held and raw are one value: every run that used these."""
        for usage in ("precompute", "post", "per_step"):
            model, a, b = loop(usage, relax=1.0)
            result = model.run()
            handed_a, handed_b, _x, _y = by_hand(1.0, len(b.handed))
            self.assertEqual([round(v, 9) for v in b.handed],
                             [round(v, 9) for v in handed_b])
            self.assertAlmostEqual(result.final(f"B.{port('heat_source')}"),
                                   FIXED_Y, places=6)


class TheResidualIsOnWhatWasHanded(unittest.TestCase):
    """The loop's residual compares a raw answer with what its reader got."""

    def test_the_sweep_count_is_the_hand_count(self):
        tol = 1e-6
        model, _a, b = loop("precompute", relax=0.5, tol=tol)
        result = model.run()
        sweeps, residual = result.coupling_effort()
        # Count the sweeps the hand iteration needs under the same test: the
        # raw answer against the held value the partner was handed.
        held_x = held_y = 0.0
        for count in range(1, 200):
            x = 300.0 + 0.5 * held_y
            change_x = abs(x - held_x) / max(abs(x), abs(held_x), 1e-12)
            held_x += 0.5 * (x - held_x)
            y = 100.0 + 0.8 * held_x
            change_y = abs(y - held_y) / max(abs(y), abs(held_y), 1e-12)
            held_y += 0.5 * (y - held_y)
            if max(change_x, change_y) < tol:
                break
        self.assertEqual(sweeps, count)
        self.assertLess(residual, tol)
        self.assertEqual(len(b.handed), count)

    def test_what_is_recorded_is_what_was_handed(self):
        """The record and the partner see one value: the held one.

        Pins what must not change: before the repair both saw the raw answer,
        so they agreed then too - wrongly, together.
        """
        model, _a, b = loop("precompute", relax=0.5, tol=1e-3, iters=60)
        result = model.run()
        recorded = result.series(f"A.{port('temperature')}")[0]
        self.assertAlmostEqual(recorded, b.handed[-1], places=12)


class ARejectedStepPutsTheHeldAnswerBack(unittest.TestCase):
    """Invariant 1, for an answer that is published from `held`.

    A precompute engine answers in the first step. The second step is
    abandoned part way - cancelled here - and everything is put back to where
    it began, `held` included. What the run records and what its restart
    record carries is the precompute's accepted answer, not anything of the
    abandoned attempt.

    Pins what must not change. It held before the repair as well, because
    the engine's own copy of its answer and the held one agreed; after it, the
    held one is the only one anything reads, and this is what says that copy
    is still put back.
    """

    def test_the_accepted_answer_survives_an_abandoned_step(self):
        model = g4system.System("a precompute beside a step that is abandoned")
        source = Linear("src", "temperature", "heat_source", 500.0, 0.0)
        model.add(g4engine.EngineBlock("S", source, "precompute",
                                       regions=[REGION],
                                       wants=[("temperature", REGION)]))
        model.add(g4blocks.Constant("q", {"value": 7.0}))
        model.connect("q", "out", "S", port("heat_source"))
        model.add(g4blocks.Integrator("acc"))
        model.connect("S", port("temperature"), "acc", "in")
        model.solver.update(dict(t_start=0.0, t_end=4.0, dt=1.0))
        calls = {"n": 0}

        def cancel():
            calls["n"] += 1
            return calls["n"] > 3         # somewhere inside the second step

        result = model.run(cancel=cancel)
        self.assertTrue(result.cancelled)
        self.assertEqual(result.restart["held"][f"S.{port('temperature')}"], 500.0)
        self.assertTrue(all(v == 500.0 for v in
                            result.series(f"S.{port('temperature')}")))
        self.assertEqual(source.handed, [7.0])


if __name__ == "__main__":
    loaded = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(loaded)
    if outcome.wasSuccessful():
        print("\nTHE LOOP ITERATES WHAT IT HANDS ON")
    sys.exit(0 if outcome.wasSuccessful() else 1)
