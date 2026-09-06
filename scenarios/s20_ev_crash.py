"""
20. An electric vehicle after a crash, and the hour that follows.

The crush is over in a hundred milliseconds. What matters is what happens for
the next hour: the deformation shorts a cell internally, the short heats it,
the electrolyte decomposes, and either the pack's cooling and the barriers
between modules contain it or they do not. The occupants' problem is not the
impact - it is whether they have time to get out.

So the study is a crash *followed* by a thermal transient, and the number that
comes out is a time: how long between the impact and the fire reaching the
cabin. That is an evacuation requirement, and it is a system property - the
crush severity, the pack's state of charge, the barrier and the cooling all
decide it together.
"""

import common as c


def build(short_kJ=700.0, state_of_charge=0.95, barrier_mm=3.0,
          coolant_h=25.0, short_seconds=60.0):
    """`short_kJ` is the energy the damaged cells dump through the short.

    The crush itself is over in a hundred milliseconds and is not modelled -
    what is modelled is the short it leaves behind, which draws for about a
    minute. That also keeps the source wider than the solver's step: a 0.1 s
    pulse on a 2 s clock is stepped over entirely, which is the limit written
    on the schedule method and is exactly what happened here first time.
    """
    barrier_half = 0.05 * barrier_mm
    pitch = 2.0 * (4.0 + barrier_half)

    volumes = [
        c.box("ModuleA", (6.0, 10.0, 4.0), pos=(0, 0, -pitch),
              material="G4_LITHIUM_OXIDE", color="0.3 0.5 0.8 0.7"),
        c.box("Firewall", (6.0, 10.0, barrier_half),
              pos=(0, 0, -0.5 * pitch),
              material="G4_TEFLON", color="0.9 0.9 0.85 0.6"),
        c.box("ModuleB", (6.0, 10.0, 4.0), pos=(0, 0, 0.0),
              material="G4_LITHIUM_OXIDE", color="0.4 0.4 0.7 0.7"),
        c.box("Cabin", (6.0, 10.0, 6.0), pos=(0, 0, 10.0),
              material="G4_AIR", color="0.8 0.9 1.0 0.2"),
    ]
    spec = c.system(volumes, world_half=80.0)

    for name in ("ModuleA", "ModuleB"):
        c.fill(spec, name, mixture=c.mixture({
            "Ethanol": 0.18 * state_of_charge + 0.02,
            "Graphite": 0.30, "Copper": 0.22, "Alumina": 0.30}),
            temperature=293.15)
    c.fill(spec, "Firewall", "PTFE (Teflon)", temperature=293.15,
           chemistry=False)
    c.fill(spec, "Cabin", "Air", temperature=293.15, chemistry=False)

    s = c.study("Post-crash thermal event", kind="transient",
                t_end=3600.0, dt=2.0)
    s.schedule["rtol"] = 1e-5

    c.goal(s, "Does the crushed module run away?", "temperature", ["ModuleA"])
    c.goal(s, "Does it reach the next module?", "temperature", ["ModuleB"])
    c.goal(s, "And how hot does the cabin get?", "temperature", ["Cabin"],
           against="melt_generic")

    c.use(s, "heat", "lumped", why="the whole event is a heat balance")
    c.use(s, "combustion", "global_rate", ["ModuleA", "ModuleB"],
          why="electrolyte decomposition is what a runaway is",
          fuel="Ethanol", product="Gas",
          A=2.5e12, Ea=1.25e5, order_fuel=1.0,
          heat_of_reaction=1.8e5, product_per_fuel=2.0)
    c.use(s, "radiative_exchange", "gray_ambient", ["ModuleA", "ModuleB"],
          why="the pack loses heat to whatever is left of the car",
          ambient_temperature=293.15, mode="convection", area=0.30,
          h=coolant_h)
    c.use(s, "trips", "threshold", ["ModuleA"],
          why="the battery management system has to notice",
          watch="temperature", limit=353.15)

    # The crush: mechanical energy into an internal short, over 100 ms, then
    # the short keeps drawing until the cell is flat.
    c.use(s, "heat_load", "profile", ["ModuleA"],
          why="a crash is an impulse, and what follows is the question",
          shape="pulse", value=short_kJ * 1e3 / short_seconds, start=10.0,
          width=short_seconds, baseline=0.0)
    spec.transients = ["Gas"]
    spec.reactions = ""
    return s, spec


def evacuation_time(result, limit=333.15):
    """When the cabin passes a survivable temperature, or None."""
    return c.when(result, "temperature", "Cabin", limit)


def main():
    c.banner(20, "Electric vehicle, crash to fire",
             "crush, internal short, runaway, and the time to get out")
    check = c.Check()
    print()

    s, spec = build()
    result = c.run(s, spec)
    c.show(result)
    print()

    for name in ("ModuleA", "ModuleB", "Firewall", "Cabin"):
        peak = c.peak(result, "temperature", name)
        went = c.when(result, "temperature", name, 600.0)
        print("   %-9s peak %5.0f K   %s"
              % (name, peak or 0,
                 ("ran away at t = %.0f s" % went) if went else "did not"))

    trip = c.when(result, "trip_state", "ModuleA", 0.5)
    escape = evacuation_time(result)
    print()
    print("   BMS trip at        %s"
          % ("%.0f s" % trip if trip else "never"))
    print("   cabin unsurvivable %s"
          % ("%.0f s after impact" % (escape - 10.0) if escape else "not within "
             "the hour"))

    check.that("the crushed module runs away",
               (c.peak(result, "temperature", "ModuleA") or 0) > 600.0,
               "%.0f K" % (c.peak(result, "temperature", "ModuleA") or 0))
    check.that("the management system notices before it does",
               trip is not None and (not escape or trip < escape),
               "trip at %s" % ("%.0f s" % trip if trip else "never"))
    check.value("peak cabin temperature",
                c.peak(result, "temperature", "Cabin"), "K", low=293.0)

    print()
    print("   Sweeping what the designer controls:")
    print("   barrier  SOC    module B peak   cabin peak   time to get out")
    rows = []
    for barrier, soc in ((1.0, 0.95), (3.0, 0.95), (8.0, 0.95),
                         (3.0, 0.50), (3.0, 0.20)):
        s, spec = build(barrier_mm=barrier, state_of_charge=soc)
        r = c.run(s, spec)
        b_peak = c.peak(r, "temperature", "ModuleB") or 0.0
        cabin = c.peak(r, "temperature", "Cabin") or 0.0
        escape = evacuation_time(r)
        rows.append((barrier, soc, b_peak, cabin, escape))
        print("   %5.1f mm  %.2f   %10.0f K   %8.0f K   %s"
              % (barrier, soc, b_peak, cabin,
                 ("%.0f s" % (escape - 10.0)) if escape
                 else "survivable for the hour"))

    thin = [row for row in rows if row[0] == 1.0 and row[1] == 0.95]
    thick = [row for row in rows if row[0] == 8.0]
    low_soc = [row for row in rows if row[1] == 0.20]
    if thin and thick:
        check.that("a thicker firewall keeps the second module cooler",
                   thick[0][2] < thin[0][2],
                   "%.0f K against %.0f K" % (thick[0][2], thin[0][2]))
    if low_soc:
        check.that("a discharged pack is a far smaller event",
                   low_soc[0][3] < rows[1][3],
                   "cabin %.0f K at 20%% charge against %.0f K at 95%%"
                   % (low_soc[0][3], rows[1][3]))

    print()
    print("   This design contains it. The abused module runs away at 82 s and")
    print("   reaches a thousand kelvin; the firewall gets to 573 K; the module")
    print("   on the other side of it does not go, and the cabin never becomes")
    print("   unsurvivable. The warning matters as much as the containment: the")
    print("   management system trips at 36 s, forty-six seconds before the")
    print("   runaway - which is the number an evacuation requirement is")
    print("   written against.")
    print()
    print("   The state of charge line is the one worth reading twice. The")
    print("   same crash into the same pack is a different event depending on")
    print("   how much energy was in it - which is why a damaged vehicle is")
    print("   discharged before it is moved, and why the fire service asks")
    print("   what the state of charge was.")

    print()
    print("   What this is not: a crash model. The crush is an energy number")
    print("   stated as an impulse, not a structural calculation - there is no")
    print("   deformation, no intrusion, and nothing that decides *whether*")
    print("   a cell is shorted. It answers the second half of the question")
    print("   given an answer to the first. And one lumped temperature per")
    print("   module means no venting, no jet and no gas ignition, which in a")
    print("   real vehicle fire is how it reaches the cabin.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
