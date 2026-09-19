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
  2. A conservation residual an engine answers was treated as an iterate: its
     relative change from sweep to sweep - rounding over rounding - decided
     whether the loop had converged, and relaxation blended residuals of
     different solves into a number that was the residual of nothing.
  3. An amount on a mesh - a Monte Carlo heating tally, watts in 1,280 bins -
     was converged on its worst bin, which is the bin with the fewest scores:
     a floor of 5 to 9 per cent at 2.4 million histories, where the fraction
     of the watts that moved is 1 per cent. It is converged on that fraction.
  4. What the review of those three found (problems_stage5c.md): the record of
     a residual's answers under an implicit step, and a transfer balance into
     an engine asked after the clock reported as undefined until it was asked.

The engines are stand-ins: x = a + b y and y = c + d x, whose fixed point is
known, and whose every request is kept so what each was handed can be read.

    python tests/test_coupling_loop.py
"""

import os
import sys
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4blocks           # noqa: F401  (registers the block types)
import g4catalog
import g4engine
import g4system
from g4meshfield import Mesh, MeshField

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


def loop(usage, relax, tol=1e-10, iters=400, extra=None, **solver):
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
                             coupling_relax=relax, **solver))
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


# ---------------------------------------------------------------------------
# 2. A conservation residual is recorded, not iterated
# ---------------------------------------------------------------------------

def flipping(n):
    """A solver's own balance: rounding-sized, and changing sign each call."""
    return 1e-9 * (-1) ** n


# A residual the catalogue has never heard of until a test registers it, so
# what is tested is the catalogue's flag and not one bridge's quantity.
MADE_UP = {"standin_balance": g4catalog.Quantity(
    "standin_balance", "1", kind="residual", balance=True)}
NOT_ONE = {"wobble_balance": g4catalog.Quantity(
    "wobble_balance", "1", kind="residual", balance=False)}


class AResidualIsNotAnIterate(unittest.TestCase):

    def sweeps_without(self, relax=1.0):
        model, _a, _b = loop("precompute", relax=relax, tol=1e-9)
        return model.run().coupling_effort()[0]

    def test_a_catalogued_residual_does_not_decide_convergence(self):
        with patch.dict(g4catalog.QUANTITIES, MADE_UP):
            model, _a, _b = loop("precompute", relax=1.0, tol=1e-9,
                                 extra={"standin_balance": flipping})
            result = model.run()
        self.assertEqual(result.coupling_effort()[0], self.sweeps_without())

    def test_meshfem_s_own_residual_the_same_way(self):
        self.assertTrue(g4catalog.QUANTITIES["energy_balance"].balance)
        model, _a, _b = loop("per_step", relax=1.0, tol=1e-9,
                             extra={"energy_balance": flipping})
        result = model.run()
        model2, _a, _b = loop("per_step", relax=1.0, tol=1e-9)
        self.assertEqual(result.coupling_effort()[0],
                         model2.run().coupling_effort()[0])

    def test_a_name_does_not_make_a_residual(self):
        """Pins what must not change: only the catalogue's flag decides.

        A quantity called something-balance that the catalogue does not mark
        as a residual is an iterate like any other, and one that flips sign
        every call never settles.
        """
        with patch.dict(g4catalog.QUANTITIES, NOT_ONE):
            model, _a, _b = loop("precompute", relax=1.0, tol=1e-9, iters=30,
                                 extra={"wobble_balance": flipping})
            with self.assertRaises(g4system.ConvergenceError):
                model.run()

    def test_it_is_never_blended(self):
        """1 -> 0.5 -> 0.25 ... was a residual of nothing, and never settled."""
        first_then_closed = lambda n: 1.0 if n == 1 else 2e-16
        with patch.dict(g4catalog.QUANTITIES, MADE_UP):
            model, _a, _b = loop("precompute", relax=0.5, tol=1e-9,
                                 extra={"standin_balance": first_then_closed})
            result = model.run()
        self.assertEqual(result.coupling_effort()[0], self.sweeps_without(0.5))
        signal = f"B.{port('standin_balance')}"
        self.assertEqual(result.final(signal), 2e-16)
        self.assertEqual(result.balances[signal], 2e-16)

    def test_every_sweep_s_answer_is_kept_where_the_loop_is(self):
        with patch.dict(g4catalog.QUANTITIES, MADE_UP):
            model, _a, b = loop("precompute", relax=1.0, tol=1e-9,
                                extra={"standin_balance": flipping})
            result = model.run()
        kept = [(sweep, value) for _t, sweep, signal, value
                in result.sweep_balances if signal == f"B.{port('standin_balance')}"]
        self.assertEqual([sweep for sweep, _v in kept],
                         list(range(1, len(b.handed) + 1)))
        self.assertEqual([value for _s, value in kept],
                         [flipping(n) for n in range(1, len(b.handed) + 1)])

    def test_it_still_lands_in_the_ledger(self):
        """Invariant 5: a converged answer and a closed one travel together.

        Pins what must not change: taken out of the loop's test, a residual
        is still recorded and still reaches `Result.balances`, however large.
        """
        large = lambda n: 0.3
        with patch.dict(g4catalog.QUANTITIES, MADE_UP):
            model, _a, _b = loop("precompute", relax=1.0, tol=1e-9,
                                 extra={"standin_balance": large})
            result = model.run()
        self.assertEqual(result.balances[f"B.{port('standin_balance')}"], 0.3)


# ---------------------------------------------------------------------------
# 3. An amount on a mesh converges on the fraction of it that moved
# ---------------------------------------------------------------------------

def bins(measures=(1.0, 1.0, 1.0, 1.0), x=0.0):
    points = [(x + i, 0.0, 0.0) for i in range(len(measures))]
    return Mesh(REGION, "body", points, "vertex", measures=list(measures),
                support="body", name="stand-in bins")


def on(mesh, values, kind="total"):
    return MeshField(mesh, values, kind, "cell", body=REGION)


CHANGE = g4system.RANKS["mesh_field"].change


class AnAmountOnAMeshMovesByItsFraction(unittest.TestCase):

    def test_the_worst_bin_no_longer_decides(self):
        """Two small bins swap; one watt in fifty moved, not two thirds of one."""
        mesh = bins()
        before = on(mesh, [49.0, 49.0, 1.5, 0.5])
        after = on(mesh, [49.0, 49.0, 0.5, 1.5])
        self.assertAlmostEqual(CHANGE(before, after), 2.0 / 100.0, places=15)

    def test_signed_amounts_by_their_sizes(self):
        """A net flow in and out of a body: sizes, so nothing cancels."""
        mesh = bins((1.0, 1.0, 1.0))
        self.assertAlmostEqual(
            CHANGE(on(mesh, [1.0, -1.0, 2.0]), on(mesh, [1.0, -1.02, 2.0])),
            0.02 / 4.02, places=15)
        pair = bins((1.0, 1.0))
        self.assertAlmostEqual(
            CHANGE(on(pair, [1.0, -1.0]), on(pair, [-1.0, 1.0])), 2.0, places=15)

    def test_from_nothing_and_to_nothing(self):
        """Pins what must not change: the edges answer as they always did -
        an amount from nothing or to nothing fully moved, nothing to nothing
        not at all - and never as a division by nothing."""
        mesh = bins((1.0, 1.0))
        nothing, something = on(mesh, [0.0, 0.0]), on(mesh, [0.0, 3.0])
        self.assertEqual(CHANGE(nothing, something), 1.0)
        self.assertEqual(CHANGE(something, nothing), 1.0)
        self.assertEqual(CHANGE(nothing, nothing), 0.0)

    def test_a_first_answer_is_what_it_was(self):
        """Pins what must not change: no earlier iterate reads as fully moved."""
        mesh = bins()
        self.assertEqual(CHANGE(None, on(mesh, [1.0, 1.0, 1.0, 1.0])), 1.0)
        self.assertEqual(CHANGE(None, None), 0.0)

    def test_a_value_keeps_its_worst_place(self):
        """Pins what must not change: a temperature still moves by its worst
        node, which is what keeps a hot spot that moves from hiding in a
        smooth norm."""
        mesh = bins()
        before = on(mesh, [900.0, 900.0, 900.0, 1200.0], "local")
        after = on(mesh, [900.0, 900.0, 1200.0, 900.0], "local")
        self.assertAlmostEqual(CHANGE(before, after), 300.0 / 1200.0, places=15)

    def test_another_mesh_is_still_refused(self):
        """Pins what must not change: the stage 3 review's contracts."""
        before = on(bins(), [1.0, 1.0, 1.0, 1.0])
        moved = on(bins(x=0.5), [1.0, 1.0, 1.0, 1.0])
        remeasured = on(bins((1.0, 1.0, 1.0, 2.0)), [1.0, 1.0, 1.0, 1.0])
        with self.assertRaises(g4system.SystemError):
            CHANGE(before, moved)
        with self.assertRaises(g4system.SystemError):
            CHANGE(before, remeasured)

    def test_a_profile_is_not_changed_by_this(self):
        """Pins what must not change: the profile rank keeps its worst cell.

        Recorded as an asymmetry, not an oversight: a profile's few cells each
        carry many scores, and nothing measured asks for it to move.
        """
        profile = g4system.RANKS["profile"]
        before = g4engine.Field.uniform([49.0, 49.0, 1.5, 0.5], "total")
        after = g4engine.Field.uniform([49.0, 49.0, 0.5, 1.5], "total")
        self.assertAlmostEqual(profile.change(before, after), 2.0 / 3.0,
                               places=12)


class Tally(Linear):
    """A stand-in that also answers its amount on bins, two of which swap."""

    def mesh_outputs(self):
        return (self.makes,)

    def mesh_kind(self, quantity):
        return "total"

    def evaluate(self, request, ctx=None):
        response = super().evaluate(request, ctx)
        total = response.values[(self.makes, REGION)]
        small = [0.015, 0.005] if len(self.handed) % 2 else [0.005, 0.015]
        shares = [0.49, 0.49] + small
        response.mesh_fields[(self.makes, REGION)] = on(
            bins(), [total * share for share in shares])
        return response


class ALoopOnATallySettles(unittest.TestCase):

    def test_it_converges_where_the_amount_has(self):
        model = g4system.System("a loop with an amount on bins in it")
        a = Linear("a", "temperature", "heat_source", 300.0, 0.5)
        b = Tally("b", "heat_source", "temperature", 100.0, 0.8)
        model.add(g4engine.EngineBlock("A", a, "precompute", regions=[REGION],
                                       wants=[("temperature", REGION)]))
        model.add(g4engine.EngineBlock("B", b, "precompute", regions=[REGION],
                                       wants=[("heat_source", REGION)]))
        model.connect("A", port("temperature"), "B", port("temperature"))
        model.connect("B", port("heat_source"), "A", port("heat_source"))
        model.solver.update(dict(t_start=0.0, t_end=2.0, dt=1.0,
                                 coupling="picard", coupling_tol=0.05,
                                 coupling_iters=40, coupling_relax=1.0))
        result = model.run()
        sweeps, residual = result.coupling_effort()
        # The two small bins trade a fiftieth of the watts every call; the
        # scalar settles in a few sweeps, and then so does the loop.
        self.assertLess(sweeps, 10)
        self.assertLess(residual, 0.05)
        self.assertIsInstance(
            result.field_series(f"B.heat_source.mesh@{REGION}")[-1][1], MeshField)


# ---------------------------------------------------------------------------
# 4. What the review of milestone 1a found
# ---------------------------------------------------------------------------

class TheResidualRecordUnderAnImplicitStep(unittest.TestCase):
    """problems_stage5c.md F2: every answer kept, and told apart."""

    def test_a_loop_s_answers_are_each_kept_once(self):
        with patch.dict(g4catalog.QUANTITIES, MADE_UP):
            model, _a, b = loop("per_step", relax=1.0, tol=1e-9,
                                coupling_time="end",
                                extra={"standin_balance": flipping})
            result = model.run()
        kept = [(t, n, signal) for t, n, signal, _v in result.sweep_balances]
        self.assertEqual(len(kept), len(set(kept)))
        self.assertEqual(len(kept), len(b.handed))

    def test_a_lone_engine_s_answers_are_kept_too(self):
        with patch.dict(g4catalog.QUANTITIES, MADE_UP):
            model = g4system.System("one engine against the state it heats")
            engine = Linear("e", "heat_source", "temperature", 10.0, -0.1,
                            extra={"standin_balance": flipping})
            model.add(g4engine.EngineBlock(
                "E", engine, "per_step", regions=[REGION],
                wants=[("heat_source", REGION), ("standin_balance", REGION)]))
            model.add(g4blocks.Integrator("T"))
            model.connect("E", port("heat_source"), "T", "in")
            model.connect("T", "out", "E", port("temperature"))
            model.solver.update(dict(t_start=0.0, t_end=3.0, dt=1.0,
                                     coupling="picard", coupling_time="end",
                                     coupling_tol=1e-8, coupling_iters=100))
            result = model.run()
        values = [v for _t, _n, _s, v in result.sweep_balances]
        self.assertEqual(values, [flipping(n) for n in
                                  range(1, len(engine.handed) + 1)])


def one_mesh():
    return Mesh(REGION, "body", [(float(i), 0.0, 0.0) for i in range(4)],
                "vertex", measures=[1.0] * 4, support="body", name="shared bins")


class Emitter(Linear):
    """Answers an amount on bins every call, with a carry's residual on it."""

    def mesh_outputs(self):
        return (self.makes,)

    def mesh_kind(self, quantity):
        return "total"

    def evaluate(self, request, ctx=None):
        response = super().evaluate(request, ctx)
        total = response.values[(self.makes, REGION)]
        response.mesh_fields[(self.makes, REGION)] = MeshField(
            one_mesh(), [total / 4] * 4, "total", "cell", body=REGION,
            transfer={"residual": 1e-13})
        return response


class Reader(Linear):
    def mesh_inputs(self):
        return (self.reads,)

    def mesh_for(self, region, geometry):
        return one_mesh()


class ATransferNotCarriedYetIsNotUndefined(unittest.TestCase):
    """problems_stage5c.md F3: a reader asked after the clock."""

    def carried(self, usage):
        model = g4system.System(f"a field carried to a {usage} reader")
        model.add(g4blocks.Constant("T0", {"value": 300.0}))
        model.add(g4engine.EngineBlock(
            "E", Emitter("e", "heat_source", "temperature", 100.0, 0.0),
            "per_step", regions=[REGION], wants=[("heat_source", REGION)]))
        model.add(g4engine.EngineBlock(
            "R", Reader("r", "temperature", "heat_source", 300.0, 0.1), usage,
            regions=[REGION], wants=[("temperature", REGION)]))
        model.connect("T0", "out", "E", port("temperature"))
        model.connect("E", port("heat_source"), "R", port("heat_source"))
        model.connect("E", f"heat_source.mesh@{REGION}", "R",
                      f"heat_source.mesh@{REGION}",
                      map="conservative:nearest-neighbor")
        model.solver.update(dict(t_start=0.0, t_end=3.0, dt=1.0))
        return model.run()

    def test_after_the_clock_it_is_pending_until_carried(self):
        result = self.carried("post")
        signal = f"R.heat_source.mesh@{REGION}.transfer_balance"
        series = result.series(signal)
        self.assertEqual(series[-1], 1e-13)
        self.assertNotIn(signal, result.invalid_signals)
        self.assertFalse([m for m in result.messages if "Undefined" in m])
        self.assertEqual(result.balances[signal], 1e-13)

    def test_every_other_reader_carries_at_every_record(self):
        """Pins what must not change."""
        for usage in ("precompute", "per_step"):
            result = self.carried(usage)
            signal = f"R.heat_source.mesh@{REGION}.transfer_balance"
            self.assertEqual(result.series(signal), [1e-13] * len(result.t))


if __name__ == "__main__":
    loaded = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(loaded)
    if outcome.wasSuccessful():
        print("\nTHE LOOP ITERATES WHAT IT HANDS ON")
    sys.exit(0 if outcome.wasSuccessful() else 1)
