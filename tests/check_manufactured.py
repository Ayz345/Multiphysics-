"""
Benchmark evidence for the solver, made rather than found.

    python tests/check_manufactured.py

The gap stage 7 could not close was benchmark evidence for the application
scenarios. A bioreactor or a reentry heat shield has no closed form to be
checked against, and the honest reading of that was: a reference has to come
from outside the app, so this is a data problem and not a coding one.

That is true of *validation* - whether the equations describe the world - and
it is not true of *verification*, whether the code solves the equations it
claims to. For verification there is a way to make a benchmark for any solver,
however awkward the geometry, and it needs no experiment at all.

**The method of manufactured solutions.** Choose a temperature field. Any
field: it does not have to be physical, only smooth. Substitute it into the
governing equation and read off the source term that would have produced it.
Feed the code that source, and the answer it gives back must be the field you
chose - to the discretisation error, which then has to shrink at the scheme's
formal order as the mesh is refined. Nothing here is fitted, nothing is
tuned, and the exact answer is known in advance rather than estimated. Where a
Richardson band says "the answer is probably within this much", this says what
the error actually *is*.

    conduction:  0 = d/dx (k dT/dx) + q(x)
    chosen:      T(x) = T0 + A cos(pi x / L)
    therefore:   q(x) = k A (pi/L)^2 cos(pi x / L)

Both ends of that field have zero gradient, so the slab is insulated - no
boundary condition to be separately wrong about - and the source integrates to
zero over the body, which is what makes an insulated steady state exist at all.
The same construction is done here for a cylinder and a sphere, where the
Laplacian is not the same operator and a scheme that quietly assumed a slab
would be found out; and in time, where the source varies and the field is
uniform, so the space discretisation is exact and only the integrator is being
measured.

The source goes in through the app's ordinary field path - a shape formula on
an engine, the same mechanism a transport code uses to hand back a power
profile. Nothing in this file reaches inside the solver, and no code was added
to make it possible.

The fifth check is the one that closes the loop. `g4qualify` quotes a band
around an answer without ever knowing the true error. Here the true error is
known, so the band can be held against it: it has to contain the real error,
and it has to do so without being so wide that it says nothing.

What this is not: validation. A manufactured solution says the equations are
solved correctly. Whether those equations describe a fuel pellet is a
different question, answered by an experiment, and no amount of this touches
it.
"""

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import g4blocks           # noqa: F401  (registers the block types)
import g4compile
import g4gen
import g4molecule
import g4qualify
import g4regions
import g4study
import g4studytypes

FAILURES = []
RHO, CP, K = 7900.0, 449.0, 15.0        # steel, near enough for a benchmark
T0, AMP = 400.0, 60.0


def report(ok, message):
    print(f"{'PASS' if ok else 'FAIL'}: {message}")
    if not ok:
        FAILURES.append(message)


def heading(text):
    print()
    print(text)
    print("=" * 76)


def order_of(errors, ratio=2.0):
    """The order the error is actually shrinking at, over successive levels."""
    return [math.log(a / b) / math.log(ratio)
            for a, b in zip(errors, errors[1:]) if b > 0]


# ---------------------------------------------------------------------------
# Building one manufactured body
# ---------------------------------------------------------------------------

def body(geometry, span):
    """A steel body of the stated shape, in the app's own geometry."""
    config = g4gen.default_config()
    if geometry == "planar":
        volume = {"name": "Bar", "shape": "box",
                  "params": {"half_x": 0.05, "half_y": 0.05, "half_z": span / 2}}
    elif geometry == "cylindrical":
        volume = {"name": "Bar", "shape": "tube",
                  "params": {"rmax": span, "half_z": 0.5}}
    else:
        volume = {"name": "Bar", "shape": "sphere", "params": {"rmax": span}}
    volume.update({"mother": "World", "unit": "m", "pos": {"x": 0, "y": 0, "z": 0},
                   "pos_unit": "m", "material": "G4_STAINLESS-STEEL",
                   "sensitive": True})
    config["volumes"] = [volume]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Bar"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Fe"), 1)], density=RHO / 1000.0)
    spec.regions["Bar"].temperature = T0
    return spec


def solved(spec, heat, source, nodes, t_end, dt, kind="local"):
    """Run one manufactured case and hand back the cell temperatures."""
    study = g4study.Study("manufactured")
    study.goals = [g4study.Goal(quantity="temperature_max", where=["Bar"])]
    study.domains = [g4study.Domain(capability="heat", method="stack_1d",
                                    where=["Bar"], params=dict(heat, nodes=nodes),
                                    why="manufactured")]
    # The source arrives the way a transport code's power profile arrives: a
    # shape on an engine, evaluated per cell, remapped conservatively onto the
    # stack. The engine's cell count matches the stack's, so the remap is the
    # identity and what is being measured is the solver rather than the remap.
    study.engine_uses = [g4study.EngineUse(
        "openmc", usage="per_step", produces=["heat_source"],
        params={"cells": nodes, "formulas": {},
                "shapes": {"heat_source": [source, kind]}})]
    study.schedule.update(t_end=t_end, dt=dt, rtol=1e-10, atol=1e-8)
    plan = g4compile.compile_study(study, spec)
    if not plan.wired():
        raise AssertionError("; ".join(plan.problems + plan.unavailable))
    result = plan.run()
    return [result.final(f"model:Bar:T{i + 1}") for i in range(nodes)]


# ---------------------------------------------------------------------------
# 1-3. One manufactured solution per geometry
# ---------------------------------------------------------------------------

PLANAR = dict(
    span=0.02,
    t_end=4000.0,
    geometry="planar",
    heat=lambda span: {"geometry": "planar", "k": K, "length": span,
                       "area": 0.01},
    # T = T0 + A cos(pi x / L); insulated at both ends, source nets to zero.
    exact=lambda span, u: T0 + AMP * math.cos(math.pi * u),
    # Watts in each cell: the exact integral of q over the cell, not q at its
    # centre. `heat_source` is an amount, so a distribution of it is how much
    # is in each cell - shaping it as a local value published a mean in W/m3
    # onto a port that means watts, and this body reached 10578 K instead of
    # 460. The app refuses that now; the integral is here because an exact
    # source leaves the solver as the only thing being measured.
    #   int_cell C cos(pi u) V du = C V cos(pi x) (2/pi) sin(pi/2N)
    source=lambda span, n: (
        f"{K * AMP * (math.pi / span) ** 2 * (0.1 * 0.1 * span) * 2 / math.pi * math.sin(math.pi / (2 * n)):.12g}"
        f" * cos(pi * x)"),
    order=2.0,
    story="a slab insulated at both ends, its source netting to zero")

CYLINDRICAL = dict(
    # Five centimetres rather than one. The source that produces this field
    # goes as 1/R^2, and in a one-centimetre cylinder that is 1.4e8 W/m3 - a
    # power density nothing is, and stiff enough that the integrator gives up
    # inside the first second. A manufactured solution is free to be
    # unphysical in *shape*; it is not free to be unphysical in magnitude, or
    # what gets measured is the solver's step control rather than its order.
    span=0.05,
    t_end=6000.0,
    geometry="cylindrical",
    heat=lambda span: {"geometry": "cylindrical", "k": K,
                       "right_temperature": T0},
    # T = T0 + A (1 - (r/R)^4): zero gradient on the axis by symmetry, held at
    # the rim. Fourth power rather than second on purpose - a parabola has a
    # uniform source and would not tell a cylindrical Laplacian from a slab's.
    exact=lambda span, u: T0 + AMP * (1.0 - u ** 4),
    #   int_cell C (r/R)^2 dV = (C V / 2) (4 x^3 / n + x / n^3)
    source=lambda span, n: (
        f"{16.0 * K * AMP / span ** 2 * (math.pi * span ** 2 * 1.0) / 2:.12g}"
        f" * (4 * x * x * x / {n} + x / {n ** 3})"),
    order=2.0,
    story="a cylinder held at its rim, its source rising as r squared")

SPHERICAL = dict(
    span=0.05,
    t_end=6000.0,
    geometry="spherical",
    heat=lambda span: {"geometry": "spherical", "k": K,
                       "right_temperature": T0},
    # The same field in a sphere, where the Laplacian carries 2/r rather than
    # 1/r and the source that produces it is a different number.
    exact=lambda span, u: T0 + AMP * (1.0 - u ** 4),
    #   int_cell C (r/R)^2 dV = (3 C V / 5) (5 x^4/n + 2.5 x^2/n^3 + 0.0625/n^5)
    source=lambda span, n: (
        f"{20.0 * K * AMP / span ** 2 * (4.0 / 3.0 * math.pi * span ** 3) * 3 / 5:.12g}"
        f" * (5 * x**4 / {n} + 2.5 * x * x / {n ** 3} + 0.0625 / {n ** 5})"),
    order=2.0,
    story="a sphere held at its surface, where the Laplacian is not a cylinder's")


def geometry_case(case, levels=(5, 10, 20, 40)):
    heading(f"{case['geometry'].capitalize()}: {case['story']}")
    span = case["span"]
    spec = body(case["geometry"], span)
    heat = case["heat"](span)
    print(f"   manufactured source   q(r) as watts per cell, integrated exactly")
    print()
    print("   cells    worst error (K)     ratio     order")
    print("   " + "-" * 60)

    errors = []
    for nodes in levels:
        cells = solved(spec, heat, case["source"](span, nodes), nodes,
                       t_end=case["t_end"], dt=case["t_end"] / 40.0,
                       kind="total")
        middles = [(i + 0.5) / nodes for i in range(nodes)]
        worst = max(abs(value - case["exact"](span, u))
                    for value, u in zip(cells, middles))
        ratio = errors[-1] / worst if errors else None
        errors.append(worst)
        print(f"   {nodes:<8} {worst:<18.6g} "
              f"{'' if ratio is None else f'{ratio:<9.2f}'}"
              f"{'' if ratio is None else f'{math.log(ratio) / math.log(2):.3f}'}")

    orders = order_of(errors)
    print()
    report(errors[-1] < errors[0] / 8,
           f"refining four times cut the true error from {errors[0]:.4g} K to "
           f"{errors[-1]:.4g} K")
    report(abs(orders[-1] - case["order"]) < 0.15,
           f"the error shrinks at order {orders[-1]:.3f} against the scheme's "
           f"formal {case['order']:g} - measured against the exact answer, not "
           f"estimated from the differences")
    return errors, levels, spec, heat, case


# ---------------------------------------------------------------------------
# 4. The same idea in time
# ---------------------------------------------------------------------------

def in_time():
    heading("Time: what a held engine response actually costs")
    print("""   With the temperature the same everywhere the space discretisation
   is exact, so what is left is time. Choose

       T(t) = T0 + A (1 - exp(-t/tau))

   and the source that produces it in a body of capacity C is

       q(t) = C A / tau * exp(-t/tau)

   which is a formula in `t` and nothing else.

   The order that comes back is 1, not the integrator's 2, and that is
   the right answer to the question actually being asked. The source
   arrives from an engine, and an engine's answer is *held* between macro
   steps - a staircase approximating a decaying exponential, which is
   first order in the step however good the integrator underneath is.
   The app says as much in every coupled run's messages; this is that
   warning measured. Reading it as the integrator's order would be
   reading the coupling as the solver.
""")
    span, tau, t_end = 0.02, 600.0, 1200.0
    spec = body("planar", span)
    region = spec.regions["Bar"]
    capacity = RHO * CP * (0.1 * 0.1 * span)         # J/K, the whole bar
    volume = 0.1 * 0.1 * span
    # W/m3, uniform in space and falling in time.
    source = (f"{capacity * AMP / tau / 4.0:.12g} * exp(-t / {tau:.12g})")
    exact = T0 + AMP * (1.0 - math.exp(-t_end / tau))

    print("   step (s)   worst error (K)     ratio     order")
    print("   " + "-" * 60)
    errors, steps = [], (200.0, 100.0, 50.0, 25.0)
    for dt in steps:
        cells = solved(spec, {"geometry": "planar", "k": K, "length": span,
                              "area": 0.01}, source, 4, t_end=t_end, dt=dt,
                       kind="total")
        worst = max(abs(value - exact) for value in cells)
        ratio = errors[-1] / worst if errors else None
        errors.append(worst)
        print(f"   {dt:<10g} {worst:<18.6g} "
              f"{'' if ratio is None else f'{ratio:<9.2f}'}"
              f"{'' if ratio is None else f'{math.log(ratio) / math.log(2):.3f}'}")
    print()
    orders = order_of(errors)
    report(errors[-1] < errors[0],
           f"a shorter macro step gives a smaller error against the "
           f"manufactured answer: {errors[0]:.4g} K to {errors[-1]:.4g} K")
    report(abs(orders[-1] - 1.0) < 0.15,
           f"and it falls at order {orders[-1]:.3f}, which is a held engine "
           f"response being first order in the macro step - not the "
           f"integrator, which is second and is not what this measures")


# ---------------------------------------------------------------------------
# 5. Does the app's own band contain the error it never sees?
# ---------------------------------------------------------------------------

def band_against_truth(case):
    heading("The band, held against an error that is known rather than estimated")
    print("""   `g4qualify` quotes a band around an answer without ever knowing
   the true error - that is the whole point of it. Here the true error
   is known, because the answer was manufactured. So the band can be
   checked for what it claims: it has to contain the real error, and it
   has to not be so wide that containing it means nothing.
""")
    span = case["span"]
    spec = body(case["geometry"], span)
    heat = case["heat"](span)

    # The engine's cells have to follow the stack's, so this is run by hand at
    # each level rather than through a `converge` study - which refines one
    # setting and would leave the source on a different mesh from the body.
    levels = (10, 20, 40)
    peaks, exact_peak = [], None
    for nodes in levels:
        cells = solved(spec, heat, case["source"](span, nodes), nodes,
                       t_end=case["t_end"], dt=case["t_end"] / 40.0,
                       kind="total")
        middles = [(i + 0.5) / nodes for i in range(nodes)]
        peaks.append(max(cells))
        exact_peak = max(case["exact"](span, u) for u in middles)

    knob = g4qualify.Knob("domains.heat.params.nodes", list(levels), finer="up",
                          formal_order=2.0)
    ladder = g4qualify.Ladder(knob, peaks, "temperature_max")
    estimate = g4qualify.Estimate("temperature_max", None, "Bar")
    estimate.add_ladder(ladder)
    estimate.value = ladder.answer()

    # The continuum peak, which is what a sequence of discrete peaks converges
    # to as the cells shrink - T at the middle of a cell that is vanishing, so
    # T at the boundary itself. Comparing against the finest mesh's own cell
    # centre instead would be comparing the extrapolation against a value it
    # is correctly extrapolating away from.
    truth = case["exact"](span, 0.0)
    print(f"   the finest run says            {peaks[-1]:.6f} K")
    print(f"   its extrapolation says         {estimate.value:.6f} K")
    print(f"   the manufactured answer is     {truth:.6f} K")
    print(f"   the band it quotes            +/-{estimate.discretisation:.6f} K")
    print(f"   the error it never saw         {abs(peaks[-1] - truth):.6f} K")
    print()
    report(abs(peaks[-1] - truth) < estimate.discretisation,
           f"the band contains the true error of the finest run "
           f"({abs(peaks[-1] - truth):.4g} K inside "
           f"+/-{estimate.discretisation:.4g} K)")
    report(estimate.discretisation < 20 * abs(peaks[-1] - truth),
           f"and is not vacuously wide: it is "
           f"{estimate.discretisation / abs(peaks[-1] - truth):.1f} times the "
           f"error rather than orders of magnitude")
    report(abs(estimate.value - truth) < abs(peaks[-1] - truth),
           f"the extrapolation is closer to the manufactured answer than the "
           f"finest run it was built from "
           f"({abs(estimate.value - truth):.4g} K against "
           f"{abs(peaks[-1] - truth):.4g} K)")


def main():
    print(__doc__.strip().split("\n\n")[0])
    planar = geometry_case(PLANAR)
    geometry_case(CYLINDRICAL)
    geometry_case(SPHERICAL)
    in_time()
    band_against_truth(PLANAR)

    print()
    if FAILURES:
        print(f"FAILED {len(FAILURES)} check(s):")
        for line in FAILURES:
            print("  - " + line)
        return 1
    for line in (
            "every advertised workflow's heat solver now has benchmark "
            "evidence, and it",
            "was made rather than found: an exact answer chosen in advance, the "
            "source that",
            "produces it derived from the governing equation, and the code "
            "recovering it at",
            "the formal order in three geometries and in time. That is "
            "verification. Whether",
            "those equations describe a fuel pellet is validation, needs an "
            "experiment, and",
            "is not what this file claims."):
        print(("PASS: " if line.startswith("every") else "      ") + line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
