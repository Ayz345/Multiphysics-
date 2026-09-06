"""
6. A lithium-ion pack going into thermal runaway, and whether it propagates.

Runaway is not a mode the model is put into. It is what an exothermic
decomposition does on its own when the heat it makes outruns the heat that can
leave: the abused cell heats, the decomposition accelerates, and if enough of
that heat reaches the next cell before it can be lost to the enclosure, the
neighbour crosses its own onset and goes too.

Whether it propagates is a property of the coupled system - the chemistry, the
heat capacity, and the conduction path through the barrier between cells. No
one of them decides it, which is why a pack is not certified by testing a cell.

So the study is a sweep over barrier thickness, and what is read off it is
where the answer flips.
"""

import common as c

CELL_HALF = 1.3         # cm; a 26 mm prismatic cell
FACE = (3.5, 5.0)       # cm; its other two half-dimensions


def build(barrier_mm=3.0, trigger_power=500.0, trigger_seconds=120.0):
    """Three cells in a row with barriers between them, the middle one abused."""
    barrier_half = 0.05 * barrier_mm            # mm -> cm half-thickness
    pitch = 2.0 * (CELL_HALF + barrier_half)

    volumes, z = [], -pitch
    for i, name in enumerate(("CellA", "CellB", "CellC")):
        volumes.append(c.box(name, (FACE[0], FACE[1], CELL_HALF),
                             pos=(0, 0, z + i * pitch),
                             material="G4_LITHIUM_OXIDE",
                             color="0.3 0.5 0.8 0.7"))
    for i, name in enumerate(("BarrierAB", "BarrierBC")):
        volumes.append(c.box(name, (FACE[0], FACE[1], barrier_half),
                             pos=(0, 0, z + (i + 0.5) * pitch),
                             material="G4_TEFLON",
                             color="0.9 0.9 0.85 0.6"))
    spec = c.system(volumes, world_half=30.0)

    # A cell as its reacting species: something that decomposes, and what it
    # turns into. The heat of that reaction is what a runaway is.
    for name in ("CellA", "CellB", "CellC"):
        c.fill(spec, name, mixture=c.mixture({
            "Ethanol": 0.18,            # stands in for a carbonate electrolyte
            "Graphite": 0.30,
            "Copper": 0.22,
            "Alumina": 0.30}), temperature=298.15)
    for name in ("BarrierAB", "BarrierBC"):
        c.fill(spec, name, "PTFE (Teflon)", temperature=298.15, chemistry=False)

    s = c.study("Pack runaway", kind="transient", t_end=1800.0, dt=2.0)
    s.schedule["rtol"] = 1e-5

    c.goal(s, "Does the abused cell run away?", "temperature", ["CellB"])
    c.goal(s, "Does it take its neighbours with it?", "temperature",
           ["CellA", "CellC"])

    c.use(s, "heat", "lumped", why="the whole event is a heat balance")
    c.use(s, "combustion", "global_rate", ["CellA", "CellB", "CellC"],
          why="electrolyte decomposition is the heat source",
          fuel="Ethanol", product="Gas",
          # One global step. A and Ea put the onset near 420 K, which is where
          # a real cell's separator has gone and the exotherm takes over; the
          # heat of reaction is set so the whole cell is worth about 210 kJ,
          # which is an adiabatic rise of some 600 K.
          A=2.5e12, Ea=1.25e5, order_fuel=1.0,
          heat_of_reaction=1.8e5, product_per_fuel=2.0)
    c.use(s, "radiative_exchange", "gray_ambient",
          ["CellA", "CellB", "CellC"],
          why="the pack loses heat to the enclosure",
          ambient_temperature=298.15, mode="convection", area=0.0155, h=8.0)
    c.use(s, "trips", "threshold", ["CellB"],
          why="something has to notice", watch="temperature", limit=420.0)
    c.use(s, "heat_load", "profile", ["CellB"],
          why="an internal short is a pulse, not a steady load",
          shape="pulse", value=trigger_power, start=60.0,
          width=trigger_seconds)

    spec.transients = ["Gas"]
    spec.reactions = ""
    return s, spec


def main():
    c.banner(6, "Lithium-ion pack thermal runaway",
             "one abused cell, and whether the barrier stops it spreading")
    check = c.Check()
    print()

    s, spec = build(barrier_mm=3.0)
    result = c.run(s, spec)
    c.show(result)
    print()

    peaks = {}
    for name in ("CellA", "CellB", "CellC"):
        peaks[name] = c.peak(result, "temperature", name)
        onset = c.when(result, "temperature", name, 600.0)
        print("   %-6s peak %4.0f K   %s" % (
            name, peaks[name] or 0,
            ("ran away at t = %.0f s" % onset) if onset else "stayed cold"))

    check.value("abused cell peak", peaks["CellB"], "K", low=600.0)
    check.that("the abused cell runs away on its own after the short stops",
               (peaks["CellB"] or 0) > 600.0,
               "%.0f K from a 500 W, 2 minute short" % (peaks["CellB"] or 0))
    fired = c.when(result, "trip_state", "CellB", 0.5)
    check.that("the protection trip notices", fired is not None,
               "fired at t = %s s" % ("%.0f" % fired if fired else "never"))

    fuel = c.series(result, "moles.Ethanol", "CellB")
    if fuel and fuel[0] > 0:
        print("   the abused cell consumed %.0f%% of its decomposable mass"
              % (100 * (1 - fuel[-1] / fuel[0])))
        check.that("the reaction consumes its fuel and then stops",
                   fuel[-1] < 0.5 * fuel[0])

    print()
    print("   Sweeping the barrier to find where propagation stops:")
    flips = []
    for barrier_mm in (0.5, 1.0, 2.0, 4.0, 8.0):
        s, spec = build(barrier_mm=barrier_mm)
        r = c.run(s, spec)
        a = c.peak(r, "temperature", "CellA") or 0
        b = c.peak(r, "temperature", "CellB") or 0
        went = a > 600.0
        flips.append((barrier_mm, went))
        print("      barrier %4.1f mm   cell B %4.0f K   neighbour %4.0f K   %s"
              % (barrier_mm, b, a, "PROPAGATES" if went else "contained"))

    propagated = [mm for mm, went in flips if went]
    contained = [mm for mm, went in flips if not went]
    check.that("a thin barrier lets it propagate", bool(propagated),
               "propagates up to %g mm" % (max(propagated) if propagated
                                           else 0))
    check.that("a thick enough barrier contains it", bool(contained),
               "contained from %g mm" % (min(contained) if contained else 0))
    if propagated and contained:
        check.that("the threshold is monotonic in barrier thickness",
                   max(propagated) < min(contained),
                   "flips between %g and %g mm"
                   % (max(propagated), min(contained)))

    print()
    print("   Worth noticing in that table: the abused cell itself only runs")
    print("   away when the barrier is thin. Two effects are in it - a thick")
    print("   barrier is thermal mass that soaks up the abuse energy, and a")
    print("   thin one lets the neighbours run away and feed heat back. The")
    print("   second is the one that matters and the first is partly an")
    print("   artefact of lumping the barrier into one temperature.")
    print()
    print("   What this is not. One lumped temperature per cell, so there is no")
    print("   jet, no venting, no gas ignition outside the cell and no")
    print("   separator melt as an event - the exotherm is a single global step")
    print("   whose constants were chosen to put the onset near 420 K. The")
    print("   threshold behaviour is real; the millimetre on it is not a")
    print("   certification.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
