"""
Probes for the review of stage 5c, milestone 1a (commits f606bab, 685d406,
bd905aa): the three repairs to the coupling loop in `g4system`.

Each probe prints what the code does and keeps going when the code refuses; a
refusal is an outcome, not a crash. Nothing here asserts. Run it against any
tree - the working copy, or a clean export of a commit - to compare:

    python tests/repro_stage5c.py                 # this repository
    python tests/repro_stage5c.py <exported tree> # another commit

No solver is needed. The engines are stand-ins: the `analytic` adapter inside
a compiled study, and a linear stand-in like the one in
tests/test_coupling_loop.py for the hand-built systems.

  1. An engine in a relaxed loop reaches the model by its surrogate, which is
     fitted to the raw answer, while its port, its record and its shape hold
     the relaxed one (F1).
  2. `coupling_time = "end"`: what `sweep_balances` keeps (F2).
  3. A resumed run with an engine asked before the clock (observation).
  4. A step that is abandoned leaves its sweeps in `sweep_balances`
     (observation).
  5. An amount on a mesh: several components, a kind that changes, and a
     small hot bin (observations).
  6. A carried field's transfer balance when its reader is asked after the
     clock (F3).
"""

import os
import sys
import traceback

ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else \
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.chdir(ROOT)

import g4blocks           # noqa: F401,E402  (registers the block types)
import g4catalog          # noqa: E402
import g4engine           # noqa: E402
import g4system           # noqa: E402

REGION = "Core"
print(f"tree: {ROOT}")
print(f"g4system has _answers_are_held: {hasattr(g4system, '_answers_are_held')}; "
      f"_is_residual: {hasattr(g4system, '_is_residual')}")


def attempt(label, fn):
    print(f"\n--- {label}")
    try:
        fn()
    except Exception as e:                         # a refusal is an outcome
        print(f"    REFUSED/RAISED: {type(e).__name__}: {e}")
        if os.environ.get("TRACE"):
            traceback.print_exc()


def port(quantity):
    return f"{quantity}@{REGION}"


class Linear(g4engine.Adapter):
    """Answers `a + b * what it reads`, and keeps every value it was handed."""

    ID = "linear_standin"

    def __init__(self, name, makes, reads, a, b, extra=None):
        super().__init__(name, {})
        self.makes, self.reads, self.a, self.b = makes, reads, a, b
        self.extra = dict(extra or {})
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
    model.solver.update(solver)
    return model, a, b


def flipping(n):
    return 1e-9 * (-1) ** n


# ---------------------------------------------------------------------------
# 1. The surrogate route: what the model reads against what the port holds
# ---------------------------------------------------------------------------

def compiled_loop(usage, relax):
    """A compiled study: engine 1's heat feeds engine 2's flux and back, and
    the model's heat domain reads engine 1's heat as every compiled study
    does - its number by the surrogate, its shape on the profile wire."""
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
    if not plan.wired():
        print(f"    not wired: {plan.problems}")
        return
    model = plan.model
    model.solver.update(coupling="picard", coupling_relax=relax,
                        coupling_tol=1e-3, coupling_iters=200)
    result = plan.run()
    heat = next(n for n, b in model.blocks.items()
                if b.output_spec("heat_source@Fuel") is not None)
    coupled = model.blocks["model"]
    number = result.final(f"{heat}.heat_source@Fuel")
    shape = result.field_series(f"{heat}.heat_source.profile@Fuel")[-1][1]
    read = coupled.input({}, "heat_source", "Fuel")
    shaped = coupled.shape_of({"heat_source.profile@Fuel": shape},
                              "heat_source", "Fuel")
    print(f"    sweeps at t=0: {result.coupling[0][1]}, residual "
          f"{result.coupling[0][2]:.3g} (tol 1e-3)")
    print(f"    recorded on the port        {number!r}")
    print(f"    recorded shape, summed      {sum(shape.values)!r}")
    print(f"    the model reads (surrogate) {read!r}")
    print(f"    the model's shape, summed   {sum(shaped.values)!r}")
    print(f"    model number - port number  {read - number:+.6g} "
          f"({(read - number) / number:+.3g} relative)")
    print(f"    model number - model shape  {read - sum(shaped.values):+.6g}")


for usage in ("precompute", "per_step"):
    for relax in (0.5, 1.0):
        attempt(f"1. compiled loop, {usage}, relax {relax}",
                lambda u=usage, r=relax: compiled_loop(u, r))


# ---------------------------------------------------------------------------
# 2. coupling_time = "end": a residual in the loop, and what is kept per sweep
# ---------------------------------------------------------------------------

def end_mode_group():
    MADE = {"standin_balance": g4catalog.Quantity(
        "standin_balance", "1", kind="residual", balance=True)}
    from unittest.mock import patch
    with patch.dict(g4catalog.QUANTITIES, MADE):
        plain, _a, _b = loop("per_step", relax=1.0, tol=1e-9,
                             coupling_time="end")
        with_res, _a, b = loop("per_step", relax=1.0, tol=1e-9,
                               coupling_time="end",
                               extra={"standin_balance": flipping})
        r0 = plain.run()
        r1 = with_res.run()
    print(f"    sweeps per step without a residual: {[c[1] for c in r0.coupling]}")
    print(f"    sweeps per step with one:           {[c[1] for c in r1.coupling]}")
    kept = r1.sweep_balances
    keys = [(t, sweep, signal) for t, sweep, signal, _v in kept]
    print(f"    sweep_balances entries: {len(kept)}; distinct (t, sweep, "
          f"signal): {len(set(keys))}; engine B was asked {len(b.handed)} times")
    print(f"    (t, sweep) in order: {[(t, s) for t, s, _n, _v in kept]}")


attempt("2a. coupling_time end, two engines in a loop", end_mode_group)


def end_mode_single():
    """One engine, no loop between engines: the end-mode sweeps are still a
    coupling loop (engine answer against the state it is asked about)."""
    MADE = {"standin_balance": g4catalog.Quantity(
        "standin_balance", "1", kind="residual", balance=True)}
    from unittest.mock import patch
    with patch.dict(g4catalog.QUANTITIES, MADE):
        model = g4system.System("one engine, end mode")
        eng = Linear("e", "heat_source", "temperature", 10.0, -0.1,
                     extra={"standin_balance": flipping})
        model.add(g4engine.EngineBlock(
            "E", eng, "per_step", regions=[REGION],
            wants=[("heat_source", REGION), ("standin_balance", REGION)]))
        model.add(g4blocks.Integrator("T"))
        model.connect("E", port("heat_source"), "T", "in")
        model.connect("T", "out", "E", port("temperature"))
        model.solver.update(dict(t_start=0.0, t_end=3.0, dt=1.0,
                                 coupling="picard", coupling_time="end",
                                 coupling_tol=1e-8, coupling_iters=100))
        result = model.run()
    print(f"    sweeps per step: {[c[1] for c in result.coupling]}; engine "
          f"asked {len(eng.handed)} times")
    print(f"    sweep_balances entries: {len(result.sweep_balances)}")
    print(f"    balances: {result.balances}")


attempt("2b. coupling_time end, one engine and the state", end_mode_single)


# ---------------------------------------------------------------------------
# 3. A resumed run with an engine asked before the clock
# ---------------------------------------------------------------------------

def resumed_precompute():
    import json

    def build(t_end):
        model = g4system.System("a precompute engine and an integrator")
        source = Linear("src", "temperature", "heat_source", 500.0, 0.0)
        model.add(g4engine.EngineBlock("S", source, "precompute",
                                       regions=[REGION],
                                       wants=[("temperature", REGION)]))
        model.add(g4blocks.Constant("q", {"value": 7.0}))
        model.connect("q", "out", "S", port("heat_source"))
        model.add(g4blocks.Integrator("acc"))
        model.connect("S", port("temperature"), "acc", "in")
        model.solver.update(dict(t_start=0.0, t_end=t_end, dt=1.0))
        return model, source

    whole, _s = build(4.0)
    r_whole = whole.run()
    first, _s = build(2.0)
    record = json.loads(json.dumps(first.run().restart))
    second, s2 = build(4.0)
    r_tail = second.run(resume=record)
    print(f"    held in the record: {record['held']}")
    print(f"    one run 0-4:  S.temperature {r_whole.series('S.' + port('temperature'))}"
          f", acc at 4 = {r_whole.final('acc.out')!r}")
    print(f"    resumed 2-4:  S.temperature {r_tail.series('S.' + port('temperature'))}"
          f", acc at 4 = {r_tail.final('acc.out')!r}; engine re-asked "
          f"{len(s2.handed)} times")


attempt("3. resume with a precompute engine", resumed_precompute)


# ---------------------------------------------------------------------------
# 4. An abandoned step and sweep_balances
# ---------------------------------------------------------------------------

def abandoned_step():
    MADE = {"standin_balance": g4catalog.Quantity(
        "standin_balance", "1", kind="residual", balance=True)}
    from unittest.mock import patch
    with patch.dict(g4catalog.QUANTITIES, MADE):
        # Cancelled at the first check after B's first answer: the start of
        # the second sweep of the first step, which is then abandoned.
        model, _a, b = loop("per_step", relax=1.0, tol=1e-9, t_end=4.0,
                            extra={"standin_balance": flipping})
        result = model.run(cancel=lambda: len(b.handed) >= 1)
    times = sorted({t for t, *_ in result.sweep_balances})
    print(f"    cancelled: {result.cancelled}; recorded times: {result.t}")
    print(f"    restart record at t = {result.restart and result.restart['t']}")
    print(f"    sweep_balances times: {times}; entries {len(result.sweep_balances)}")
    print(f"    balances: {result.balances}")


attempt("4. a step abandoned part way", abandoned_step)


# ---------------------------------------------------------------------------
# 5. An amount on a mesh
# ---------------------------------------------------------------------------

def mesh_cases():
    from g4meshfield import Mesh, MeshField
    change = g4system.RANKS["mesh_field"].change

    def bins(n):
        return Mesh(REGION, "body", [(float(i), 0.0, 0.0) for i in range(n)],
                    "vertex", measures=[1.0] * n, support="body",
                    name="stand-in bins")
    mesh = bins(4)
    three = lambda values: MeshField(mesh, values, "total", "cell",
                                     components=3, body=REGION)
    for label, old, new in [
        ("3 components, one component of one bin doubles",
         three([1.0, 0.0, 0.0] * 4), three([2.0, 0.0, 0.0] + [1.0, 0.0, 0.0] * 3)),
        ("3 components, a vector turns 90 degrees in one bin",
         three([1.0, 0.0, 0.0] * 4), three([0.0, 1.0, 0.0] + [1.0, 0.0, 0.0] * 3)),
    ]:
        try:
            print(f"    {label}: {change(old, new)!r}")
        except Exception as e:
            print(f"    {label}: REFUSED {type(e).__name__}: {e}")
    local = MeshField(mesh, [1.0] * 4, "local", "cell", body=REGION)
    total = MeshField(mesh, [1.0] * 4, "total", "cell", body=REGION)
    try:
        print(f"    local then total: {change(local, total)!r}")
    except Exception as e:
        print(f"    local then total: REFUSED {type(e).__name__}: "
              f"{str(e)[:110]}...")
    many = bins(200)
    before = MeshField(many, [0.5] + [99.5 / 199] * 199, "total", "cell",
                       body=REGION)
    after = MeshField(many, [1.5] + [99.5 / 199] * 199, "total", "cell",
                      body=REGION)
    print(f"    one bin of 200 holding 0.5% of the watts triples: "
          f"change {change(before, after):.4g} (a local field on the same "
          f"values would read {1.0 / 1.5:.3g})")


attempt("5. an amount on a mesh", mesh_cases)


# ---------------------------------------------------------------------------
# 6. A carried field's transfer balance, when its reader is asked after the
#    clock: `_evaluate` no longer gathers such a reader's inputs
# ---------------------------------------------------------------------------

def carried_to_a_reader(reader_usage):
    """E answers every step with an amount on bins; R reads it on a mesh
    wire that names a mapping. The two meshes are one, so no mapping service
    is needed: the field arrives as it was sent, carrying the transfer record
    a mapping would have left (a residual of 1e-13)."""
    from g4meshfield import Mesh, MeshField

    def bins():
        return Mesh(REGION, "body", [(float(i), 0.0, 0.0) for i in range(4)],
                    "vertex", measures=[1.0] * 4, support="body",
                    name="stand-in bins")

    class Emitter(Linear):
        def mesh_outputs(self):
            return (self.makes,)

        def mesh_kind(self, quantity):
            return "total"

        def evaluate(self, request, ctx=None):
            response = super().evaluate(request, ctx)
            total = response.values[(self.makes, REGION)]
            response.mesh_fields[(self.makes, REGION)] = MeshField(
                bins(), [total / 4] * 4, "total", "cell", body=REGION,
                transfer={"residual": 1e-13})
            return response

    class Reader(Linear):
        def mesh_inputs(self):
            return (self.reads,)

        def mesh_for(self, region, geometry):
            return bins()

    model = g4system.System(f"a field carried to a {reader_usage} reader")
    emitter = Emitter("e", "heat_source", "temperature", 100.0, 0.0)
    reader = Reader("r", "temperature", "heat_source", 300.0, 0.1)
    model.add(g4blocks.Constant("T0", {"value": 300.0}))
    model.add(g4engine.EngineBlock("E", emitter, "per_step", regions=[REGION],
                                   wants=[("heat_source", REGION)]))
    model.add(g4engine.EngineBlock("R", reader, reader_usage, regions=[REGION],
                                   wants=[("temperature", REGION)]))
    model.connect("T0", "out", "E", port("temperature"))
    model.connect("E", port("heat_source"), "R", port("heat_source"))
    try:
        model.connect("E", f"heat_source.mesh@{REGION}", "R",
                      f"heat_source.mesh@{REGION}", map="conservative:nearest-neighbor")
    except Exception as e:
        print(f"    the mapped wire was refused: {type(e).__name__}: {e}")
        return
    model.solver.update(dict(t_start=0.0, t_end=3.0, dt=1.0))
    result = model.run()
    signal = f"R.heat_source.mesh@{REGION}.transfer_balance"
    print(f"    recorded at t = {result.t}")
    print(f"    {signal}: {result.series(signal)}")
    print(f"    in invalid_signals: {signal in result.invalid_signals}")
    print(f"    balances: {result.balances}")
    print(f"    messages naming it: "
          f"{[m[:100] for m in result.messages if 'transfer_balance' in m]}")
    print(f"    the reader was asked {len(reader.handed)} time(s)")


for usage in ("post", "precompute", "per_step"):
    attempt(f"6. a carried field read by a {usage} engine",
            lambda u=usage: carried_to_a_reader(u))

print("\nDONE")
