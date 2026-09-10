"""
13. A fed-batch bioreactor.

Growth is autocatalytic - more cells make more cells - so the substrate goes
from apparently limitless to gone in about one doubling time, and the heat the
culture makes peaks at the same moment. That coincidence is the whole
engineering problem: the cooling has to be sized for a peak that lasts an hour
in a run that lasts a day.

Monod growth, the metabolic heat that comes with it, and a jacket that has to
take it away, on one clock. Nothing here needs a special case: biomass and
substrate are species in the same inventory the chemistry uses.
"""

import common as c

HOUR = 3600.0


def build(cooling=2000.0, starting_substrate=25.0):
    """`starting_substrate` in g/L, `cooling` as a heat transfer coefficient."""
    spec = c.system([
        c.tube("Jacket", 30.0, 34.0, 60.0, material="G4_WATER",
               color="0.2 0.5 0.9 0.3"),
        c.tube("Broth", 0.0, 30.0, 60.0, mother="Jacket",
               material="G4_WATER", color="0.8 0.75 0.5 0.6"),
    ], world_half=100.0)

    # 170 litres of broth. A sugar stands in as the substrate and a metal as
    # the biomass - both ordinary entries in the inventory, because to the
    # solver a growing population is a species with an autocatalytic term.
    #
    # Mole fractions against water at 55.5 mol/L: 25 g/L of a 180 g/mol sugar
    # is 0.139 mol/L, and the inoculum is 0.1 g/L of cells at about 25 g/mol.
    litres = spec.regions["Broth"].volume_litres()
    c.fill(spec, "Broth", mixture=c.mixture({
        "Water": 1.0,
        "Ethanol": (starting_substrate / 180.0) / 55.5,
        "Calcium": (0.1 / 25.0) / 55.5}), temperature=305.15)
    # Chilled water at 305 K, not at ambient: a jacket 20 K below the
    # setpoint would hold the broth down whatever the culture did, and
    # then the model answers a question nobody asked.
    c.fill(spec, "Jacket", "Light water", temperature=305.15, fixed=True,
           chemistry=False)

    s = c.study("Fed-batch fermentation", kind="transient",
                t_end=36.0 * HOUR, dt=120.0)
    s.schedule["rtol"] = 1e-6

    # Named, because a broth holds three species and a goal on bare `moles`
    # is one nothing can read - every study type that reduces a goal to a
    # figure produced silence for it. Calcium is what stands in for biomass
    # here, and it is what the checks below already read.
    c.goal(s, "How much biomass, and when?", "moles.Calcium", ["Broth"])
    c.goal(s, "How hot does the broth get?", "temperature", ["Broth"],
           against="melt_generic")

    c.use(s, "population_dynamics", "monod", ["Broth"],
          why="the growth is the process",
          biomass="Calcium",          # a species standing in for the cells
          substrate="Ethanol",
          mu_max=1.4e-4,              # about 0.5/h
          Ks=0.02, yield_coefficient=0.45, death_rate=2.0e-6,
          # Aerobic growth on a sugar releases roughly 2.8 MJ per mol of
          # substrate consumed. That is the number the jacket is sized on.
          heat_per_mol=2.8e6, Ea=0.0)
    c.use(s, "heat", "lumped", why="metabolic heat has to go somewhere")
    c.use(s, "convection", "correlation", ["Broth"],
          why="the jacket is what takes it away",
          T_in=305.15, cp=4182.0, h=cooling, area=1.13)
    return s, spec, litres


def main():
    c.banner(13, "Fed-batch bioreactor",
             "autocatalytic growth, and a cooling peak that lasts an hour")
    check = c.Check()
    print()

    s, spec, litres = build()
    result = c.run(s, spec)
    c.show(result)
    print()

    clock = c.times(result)
    biomass = c.series(result, "moles.Calcium", "Broth")
    substrate = c.series(result, "moles.Ethanol", "Broth")
    growth = c.series(result, "growth_rate", "Broth")
    T = c.series(result, "temperature", "Broth")

    if biomass and substrate:
        peak_growth = max(range(len(growth)), key=lambda i: growth[i] * biomass[i])
        exhausted = next((i for i, v in enumerate(substrate)
                          if v < 0.02 * substrate[0]), None)
        print("   biomass   %.4f -> %.4f mol  (x%.1f)"
              % (biomass[0], biomass[-1], biomass[-1] / max(biomass[0], 1e-12)))
        print("   substrate %.4f -> %.4f mol  (%.0f%% consumed)"
              % (substrate[0], substrate[-1],
                 100 * (1 - substrate[-1] / max(substrate[0], 1e-12))))
        if exhausted is not None:
            print("   substrate exhausted at %.1f h" % (clock[exhausted] / 3600))
        print("   volumetric growth peaks at %.1f h"
              % (clock[peak_growth] / 3600))
        check.that("the culture grows", biomass[-1] > 5.0 * biomass[0],
                   "x%.1f" % (biomass[-1] / max(biomass[0], 1e-12)))
        check.that("it eats what it grows on",
                   substrate[-1] < 0.1 * substrate[0])
        check.that("growth stops when the substrate does",
                   growth[-1] < 0.05 * max(growth),
                   "%.2e at the end against %.2e at the peak"
                   % (growth[-1], max(growth)))
        check.that("the growth rate peaks before the run ends, not at the "
                   "start - that is what autocatalysis looks like",
                   0 < peak_growth < len(growth) - 1,
                   "peak at %.1f h of %.0f h"
                   % (clock[peak_growth] / 3600, clock[-1] / 3600))

    if T:
        hottest = max(range(len(T)), key=lambda i: T[i])
        print("   broth peaks at %.2f K, %.1f h in, and comes back to %.2f K"
              % (T[hottest], clock[hottest] / 3600, T[-1]))
        check.value("peak broth temperature", T[hottest], "K",
                    low=305.0, high=330.0)
        check.that("the thermal peak lines up with the growth peak",
                   abs(clock[hottest] - clock[peak_growth]) < 4 * 3600,
                   "%.1f h against %.1f h"
                   % (clock[hottest] / 3600, clock[peak_growth] / 3600))

    duty = c.peak(result, "metabolic_heat", "Broth")
    if duty:
        print("   peak metabolic heat %.1f kW, which is what the jacket is "
              "sized on" % (duty / 1000.0))
        check.value("peak cooling duty", duty, "W", low=1e3, high=1e5)

    print()
    print("   Sizing the jacket against that peak:")
    for cooling in (250.0, 600.0, 1500.0, 4000.0):
        s, spec, _l = build(cooling=cooling)
        r = c.run(s, spec)
        peak = c.peak(r, "temperature", "Broth") or 0
        print("      h = %5.0f W/m2/K   UA %5.0f W/K   broth peaks at %.2f K"
              "   %s"
              % (cooling, cooling * 1.13, peak,
                 "runaway" if peak > 320.0 else "too hot" if peak > 313.0
                 else "within a degree" if peak > 306.5 else "comfortable"))

    print()
    print("   What a real reactor would need next: oxygen. This has no")
    print("   dissolved oxygen balance, and an aerobic culture at high cell")
    print("   density is oxygen limited long before it is substrate limited -")
    print("   so the peak here arrives earlier and sharper than a real one.")
    print("   No product inhibition, no lag phase, no maintenance metabolism,")
    print("   and no distinction between viable and total biomass.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
