"""
22. A cooled plate, and how much of its answer is the mesh

    python scenarios/s22_converge_plate.py

Every other scenario here asks what a system does. This one asks what the
answer is worth, which is a different question and the one stage 7 is about.

A square steel plate carries 4 kW, is insulated on one face and cooled on the
other by a stream of water. The peak temperature sits at the insulated face.
That number can be worked out without the model at all: everything generated
ends up in the stream, so its rise is fixed; the wetted surface sits above the
effective fluid temperature by q/(hA); and the insulated face of a slab with
uniform generation sits above the surface by qL/2kA, which is the peak of the
parabola. So there is a closed form to be right about, and it shares no code
with the solver.

Solved with twenty cells the app lands 0.13 K below that closed form, and
nothing in the answer says so - it reads as 725.209216 K, seven figures of
which perhaps four are the physics. A `converge` study runs the same model at
five, ten, twenty and forty cells, measures the order the differences are
actually shrinking at, extrapolates to zero cell size and quotes a band around
what is left. The extrapolation closes nine tenths of that gap, and the band
it quotes contains the rest.

The second ladder is there because a flat answer is a real answer. The plate is
steady long before 4000 s, so refining the macro step moves nothing at all -
and "this knob is not what is costing you accuracy" is exactly what a user
needs to be told before spending an afternoon on it.

One number in here is worth understanding rather than trusting. The observed
order comes out near 1 on a scheme that is second order in space, and that is
correct: `temperature_max` is the hottest cell *centre*, and a cell centre is
half a cell away from the face where the peak actually is. The field is second
order; this way of reading it cannot be. An order below formal is a property of
the observable and is kept. An order *above* formal would be noise, and is not.
"""

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for path in (HERE, os.path.dirname(HERE)):
    if path not in sys.path:
        sys.path.insert(0, path)

import common as c
import g4study

SIDE = 0.10             # m, square face
HALF = 0.01             # m, half thickness
POWER = 4000.0          # W, uniform through the plate
K = 15.0                # W/m/K, stainless steel
T_IN = 300.0            # K, coolant inlet
FLOW = 0.02             # kg/s
CP = 4182.0             # J/kg/K
H = 3000.0              # W/m2/K, film coefficient
AREA = SIDE * SIDE

CELLS = [5, 10, 20, 40]
STEPS = [400.0, 200.0, 100.0]
BASELINE_CELLS = 20
BASELINE_DT = 100.0


def hand_solve():
    """The steady peak, without the model.

    Effectiveness-NTU for a single stream against a wall it is in contact
    with, then the film, then the parabola of a slab generating uniformly with
    one face insulated.
    """
    ntu = H * AREA / (FLOW * CP)
    effectiveness = 1.0 - math.exp(-ntu)
    surface = T_IN + POWER / (FLOW * CP * effectiveness)
    return surface + POWER * 2 * HALF / (2 * K * AREA)


def build(cells=BASELINE_CELLS, dt=BASELINE_DT):
    """The plate, as a study that asks whether its own answer is resolved."""
    spec = c.system([c.box("Wall", (SIDE * 50, SIDE * 50, HALF * 100),
                           material="G4_STAINLESS-STEEL", sensitive=True)])
    steel = c.mixture({"Fe": 1.0})
    steel.density = 7.9
    c.fill(spec, "Wall", mixture=steel, temperature=T_IN)

    s = c.study("Cooled plate: physics answer or mesh answer?",
                kind="converge", t_end=4000.0, dt=dt)
    c.goal(s, "How hot does the insulated face get, and how much of that "
              "is the mesh?", "temperature_max", ["Wall"])
    c.use(s, "heat", "stack_1d", ["Wall"],
          why="the peak is inside the plate, and a lumped body has no inside",
          nodes=cells, geometry="planar", k=K, cooled_face="back",
          length=2 * HALF, area=AREA)
    c.use(s, "convection", "wall_film", ["Wall"],
          why="the cooled face is a wetted surface, not a held temperature",
          T_in=T_IN, mass_flow=FLOW, cp=CP, h=H, area=AREA)
    c.apply_load(s, "heat_load", POWER, ["Wall"])

    # Coarse to fine, and each ladder contains the level the study itself runs
    # at - the corrections are measured from the answer the study gives, so a
    # ladder that stepped around it would be reporting for a different model.
    c.vary(s, "domains.heat.params.nodes", kind="list", values=list(CELLS),
           source="the study runs at %d; the ladder brackets it" % BASELINE_CELLS)
    c.vary(s, "schedule.dt", kind="list", values=list(STEPS),
           source="steady well before 4000 s, so this should come back flat")
    return s, spec


def for_export(*_args):
    """The file the app opens: the study as written, ladders included."""
    return build()


def main():
    c.banner(22, "A cooled plate, and how much of its answer is the mesh",
             "an answer that cannot say what it is worth is not finished")
    check = c.Check()
    print()

    exact = hand_solve()
    s, spec = build()
    result = c.run(s, spec)
    if not result.estimates:
        print("   " + "\n   ".join(result.describe()))
        return 1
    estimate = result.estimates[0]
    mesh = [l for l in estimate.ladders if "cells" in l.knob.label][0]
    step = [l for l in estimate.ladders if "step" in l.knob.label][0]

    print("   what the same model says at four resolutions")
    print("   " + "-" * 68)
    print("      cells      peak (K)      against the closed form (K)")
    for level, value in zip(mesh.knob.ordered(), mesh.values):
        print("      %-10g %-13.4f %+.4f" % (level, value, value - exact))
    print()

    written = dict(zip(mesh.knob.ordered(), mesh.values))[float(BASELINE_CELLS)]
    print("   closed form                  %.6f K" % exact)
    print("   the study as written         %.6f K   (%+.4f)"
          % (written, written - exact))
    print("   extrapolated                 %.6f K   (%+.4f)"
          % (estimate.value, estimate.value - exact))
    print("   the band it quotes          +/-%.6f K" % estimate.discretisation)
    print()
    print("   observed order %.3f, on a scheme that is second order in space."
          % mesh.order)
    print("   `temperature_max` is the hottest cell *centre*, half a cell from")
    print("   the face where the peak is, so this observable is first order")
    print("   however good the field underneath it is.")
    print()

    before, after = abs(written - exact), abs(estimate.value - exact)
    check.that("refining moved the answer onto the closed form", after < before,
               "%.4f K -> %.4f K" % (before, after))
    check.that("the quoted band contains what is left",
               after < estimate.discretisation,
               "%.4f K inside +/-%.4f K" % (after, estimate.discretisation))
    check.that("the mesh ladder is in its asymptotic range", mesh.asymptotic(),
               "order %.3f, converging monotonically" % mesh.order)
    check.that("the timestep ladder comes back flat, and says so", step.flat(),
               "steady long before the clock ends")
    check.that("and the mesh is named as what costs the accuracy",
               estimate.dominant() == "discretisation")
    check.that("the assumptions travel with the number",
               bool(estimate.omitted),
               "%d stated" % len(estimate.omitted))
    print()
    bad = check.report()
    print()
    print("   An answer that cannot say what it is worth is not finished. This")
    print("   one says: 725.35 K, plus or minus a tenth of a kelvin that is")
    print("   the mesh, and here is what it assumed while doing it.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
