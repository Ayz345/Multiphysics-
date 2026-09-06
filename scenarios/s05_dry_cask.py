"""
5. A dry storage cask, over a hundred years.

Nobody is doing anything to this system. That is what makes it interesting: it
was designed for forty years, it will sit for a hundred and more, and every
mechanism in it is slow. Decay heat falls, so the fuel is hottest on the day it
is loaded; the cladding creeps hardest then too, and helium from alpha decay
keeps pressurising the rod for the whole century.

There is no forced cooling. The only thing moving air through the cask is the
heat itself, so the flow and the temperature it is removing are the same
feedback loop - and if the model got that loop wrong it would be wrong in the
direction that matters.
"""

import common as c


def build():
    spec = c.system([
        c.tube("Fuel", 0.0, 60.0, 200.0, material="G4_URANIUM_OXIDE",
               color="0.8 0.7 0.2 0.8"),
        c.tube("Cladding", 60.0, 61.0, 200.0, material="G4_Zr",
               color="0.7 0.75 0.8 0.7"),
        c.tube("Basket", 61.0, 90.0, 200.0, material="G4_He",
               color="0.6 0.8 0.9 0.25"),
        c.tube("Overpack", 90.0, 130.0, 200.0, material="G4_CONCRETE",
               color="0.6 0.6 0.55 0.5"),
    ], world_half=400.0)

    c.fill(spec, "Fuel", "UO2, 4.95% enriched", temperature=300.0,
           chemistry=False, damage=True)
    c.fill(spec, "Cladding", "Zircaloy-4", temperature=300.0, chemistry=False)
    c.fill(spec, "Basket", "Helium", temperature=300.0, chemistry=False)
    c.fill(spec, "Overpack", "Ordinary concrete", temperature=300.0,
           chemistry=False)

    year = 3.156e7
    s = c.study("Dry cask, 100 years", kind="transient",
                t_end=100.0 * year, dt=year / 4.0)
    s.schedule["rtol"] = 1e-5

    c.goal(s, "How hot is the cladding, and when is it worst?", "temperature",
           ["Cladding"])
    c.goal(s, "How much creep life does the cladding spend?",
           "creep_life_fraction", ["Cladding"], against="creep_spent")
    c.goal(s, "What pressure does the helium reach in the rod?", "gas_pressure",
           ["Fuel"])
    c.goal(s, "Does the cask ever need forced cooling?", "mass_flow",
           ["Overpack"])

    c.use(s, "heat", "lumped", why="the whole question is where the heat goes")
    c.use(s, "decay_heat", "standard_curve", ["Fuel"],
          why="there is no other heat source in a cask",
          rated_power=4.5e7, irradiation_time=1.4e8, cooling_time=1.6e8)
    c.use(s, "flow_network", "natural_circulation", ["Overpack"],
          why="the only cooling is the chimney the heat makes",
          hot="Overpack", cold_temperature=300.0, K=25.0, height=5.0,
          # Air is what circulates, not concrete. Stating the fluid density is
          # the difference between 0.2 kg/s and six hundred.
          flow_area=0.4, beta=3.3e-3, density=1.0)
    c.use(s, "convection", "correlation", ["Overpack"],
          why="that air has to carry the heat away",
          T_in=300.0, cp=1005.0, h=12.0, area=16.0)
    c.use(s, "thermal_stress", "constrained_1d", ["Cladding"],
          why="the rod is pressurised and restrained",
          stress_free_temperature=300.0, constraint=0.05)
    c.use(s, "creep", "larson_miller", ["Cladding"],
          why="creep is what limits a dry-store licence",
          lmp_a=21000.0, lmp_b=3000.0, C=20.0)
    c.use(s, "gas_release", "booth", ["Fuel"],
          why="helium keeps being made for the whole century",
          production_rate=2.2e-9, D0=1e-9, Q=220e3, grain_radius=5e-6,
          free_volume=2.5e-3)
    return s, spec


def main():
    c.banner(5, "Spent fuel dry cask, 100 years",
             "decay heat falling, cladding creeping, helium building")
    s, spec = build()
    result = c.run(s, spec)
    c.show(result)
    check = c.Check()
    print()

    clock = c.times(result)
    T = c.series(result, "temperature", "Cladding")
    heat = c.series(result, "decay_heat", "Fuel")
    flow = c.series(result, "mass_flow", "Overpack")
    if T:
        hottest = max(range(len(T)), key=lambda i: T[i])
        print("   cladding peaks at %.0f K after %.1f years, ends at %.0f K"
              % (T[hottest], clock[hottest] / 3.156e7, T[-1]))
        check.that("the cask is hottest early and cools for the rest of its life",
                   hottest < 0.35 * len(T) and T[-1] < T[hottest] - 5.0)
        check.value("peak cladding temperature", T[hottest], "K",
                    low=350.0, high=800.0)
    if heat:
        print("   decay heat %.0f W at loading, %.0f W after a century"
              % (heat[0], heat[-1]))
    if flow:
        print("   natural draught %.2f to %.2f kg/s, following the heat"
              % (min(flow), max(flow)))
        check.that("the draught falls as the heat falls",
                   flow[-1] < flow[max(range(len(flow)),
                                       key=lambda i: flow[i])],
                   "%.3f -> %.3f kg/s" % (max(flow), flow[-1]))

    life = c.final(result, "creep_life_fraction", "Cladding")
    pressure = c.final(result, "gas_pressure", "Fuel")
    made = c.final(result, "gas_produced", "Fuel")
    released = c.final(result, "release_fraction", "Fuel")
    print()
    check.value("creep life spent in 100 years", life, "", low=0.0, high=1.0)
    check.value("helium made in the fuel", made, "mol", low=0.0)
    # The answer here is that essentially none of it gets out. Helium diffusion
    # in UO2 is negligible below about 900 K, so a century at cask temperatures
    # leaves the alpha-decay helium sitting in the matrix - which is why the
    # rod pressure a licence argues about is fill gas plus the fission gas
    # released while the fuel was in the reactor, neither of which is here.
    print("   helium made: %.2f mol, of which %.2e released -> %.3g Pa"
          % (made or 0, released or 0, pressure or 0))
    check.that("helium stays in the matrix at storage temperatures",
               (released or 0) < 1e-3,
               "%.2e released" % (released or 0))

    # The interesting part is *when* the damage happens, not how much.
    creep = c.series(result, "creep_life_fraction", "Cladding")
    if creep and creep[-1] > 0:
        decade = next((i for i, t in enumerate(clock) if t > 10 * 3.156e7),
                      len(creep) - 1)
        share = creep[decade] / creep[-1]
        print("   %.0f%% of the creep damage happens in the first ten years"
              % (100 * share))
        check.that("the damage is front-loaded, as the decay heat is",
                   share > 0.5, "%.0f%% in the first decade" % (100 * share))

    print()
    print("   What is missing: hydride reorientation on cooling, which is the")
    print("   mechanism a dry-store licence actually argues about, and there is")
    print("   no criticality calculation here at all - a cask that floods is a")
    print("   different question and needs transport, not this.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
