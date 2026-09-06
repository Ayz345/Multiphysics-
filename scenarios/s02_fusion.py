"""
2. A fusion divertor and the breeding blanket behind it.

Four things happen to the same piece of tungsten at once. Ten megawatts a
square metre arrive on the front face. Fourteen MeV neutrons go straight
through it and knock atoms off their lattice sites. Those same neutrons make
helium inside the metal, which collects and pushes. And behind it lithium
breeds tritium, which then has to be got out - and getting it out and keeping
it in are the same diffusion problem seen from two sides.

The question is tritium self-sufficiency and where the tritium actually goes,
which is a materials question rather than a plasma one.
"""

import common as c


def build():
    spec = c.system([
        c.box("Armour", (30.0, 0.5, 30.0), material="G4_W",
              pos=(0, 0, 0), color="0.5 0.5 0.55 0.9"),
        c.box("Heatsink", (30.0, 1.0, 30.0), material="G4_Cu",
              pos=(0, 1.5, 0), color="0.8 0.45 0.2 0.7"),
        c.box("Breeder", (30.0, 20.0, 30.0), material="G4_Li",
              pos=(0, 22.5, 0), color="0.4 0.7 0.4 0.5"),
    ], world_half=120.0)

    c.fill(spec, "Armour", "Tungsten", temperature=800.0, damage=True,
           defects=True, chemistry=False)
    c.fill(spec, "Heatsink", "Copper", temperature=500.0, chemistry=False)
    # Li-7 enriched fluoride stands in for a breeder: the app already knows the
    # isotopes, and the isotopic composition is what a breeding ratio is about.
    c.fill(spec, "Breeder", "FLiBe (Li-7)", temperature=800.0, damage=True,
           chemistry=False)

    day = 86400.0
    s = c.study("Divertor and blanket", kind="transient",
                t_end=30.0 * day, dt=3600.0)
    s.schedule["rtol"] = 1e-5

    c.goal(s, "How hot does the armour front face get?", "temperature",
           ["Armour"])
    c.goal(s, "How much displacement damage in a month?", "dpa", ["Armour"])
    c.goal(s, "Does the helium raise a pressure that matters?", "gas_pressure",
           ["Armour"])
    c.goal(s, "How much tritium escapes the breeder?", "release_fraction",
           ["Breeder"])
    c.goal(s, "Is the armour still inside its stress allowable?", "stress_vm",
           ["Armour"])

    c.use(s, "heat", "lumped", why="the heat has to get out through the stack")
    c.use(s, "convection", "correlation", ["Heatsink"],
          why="water cooling behind the copper",
          T_in=400.0, cp=4182.0, h=40000.0, area=0.36)
    c.use(s, "lattice_damage", "niel_dpa", ["Armour", "Breeder"],
          why="14 MeV neutrons displace atoms")
    c.use(s, "defect_kinetics", "rate_theory", ["Armour"],
          why="what the displacements leave behind")
    c.use(s, "embrittlement", "hardening", ["Armour"],
          why="swelling and hardening follow the defects")
    c.use(s, "gas_release", "booth", ["Armour"],
          why="helium made in the metal has to go somewhere",
          appm_per_dpa=12.0, D0=1e-9, Q=250e3, grain_radius=2e-6,
          free_volume=1e-6)
    c.use(s, "gas_release", "booth", ["Breeder"],
          why="the tritium is the product, and it has to come out",
          production_rate=4.0e-5, D0=1e-7, Q=110e3, grain_radius=1e-5,
          free_volume=1e-3)
    c.use(s, "thermal_stress", "constrained_1d", ["Armour"],
          why="the armour is brazed to a heatsink that will not move",
          stress_free_temperature=300.0, constraint=0.55)

    # 10 MW/m2 on a 0.36 m2 face, and the neutron environment behind it.
    c.apply_load(s, "heat_load", 3.6e6, ["Armour"])
    c.apply_load(s, "niel_rate", 20.0, ["Armour"])
    c.apply_load(s, "niel_rate", 3.0, ["Breeder"])
    c.apply_load(s, "neutron_flux", 1.0e14, ["Armour"])
    return s, spec


def main():
    c.banner(2, "Fusion divertor and breeding blanket",
             "heat flux, displacement damage, helium and tritium in one stack")
    s, spec = build()
    result = c.run(s, spec)
    c.show(result)
    check = c.Check()
    print()

    for name in ("Armour", "Heatsink", "Breeder"):
        T = c.final(result, "temperature", name)
        if T is not None:
            print("   %-9s %.0f K" % (name, T))

    dpa = c.final(result, "dpa", "Armour")
    swelling = c.final(result, "swelling", "Armour")
    helium = c.final(result, "gas_produced", "Armour")
    pressure = c.final(result, "gas_pressure", "Armour")
    tritium = c.final(result, "release_fraction", "Breeder")
    stress = c.peak(result, "stress_vm", "Armour")

    print()
    check.value("armour damage in 30 days", dpa, "dpa", low=1e-4, high=50.0)
    check.value("swelling that follows it", swelling, "", low=0.0, high=0.2)
    check.value("helium made in the armour", helium, "mol", low=0.0)
    check.value("helium pressure in the free volume", pressure, "Pa", low=0.0)
    check.value("tritium released from the breeder", tritium, "", low=0.0,
                high=1.0)
    check.value("peak armour stress", stress, "Pa", low=1e7, high=1e10)

    T_armour = c.final(result, "temperature", "Armour")
    T_sink = c.final(result, "temperature", "Heatsink")
    check.that("heat flows from the armour to the heatsink",
               (T_armour or 0) > (T_sink or 0),
               "%.0f K -> %.0f K" % (T_armour or 0, T_sink or 0))
    # Swelling has an incubation dose of tens of dpa, so zero here is the
    # right answer rather than a missing one - and saying which of those it is
    # is the whole point of asking.
    check.that("swelling has not started, because the dose has not reached "
               "incubation", (swelling or 0.0) == 0.0 and (dpa or 0) < 20.0,
               "%.2f dpa of the 20 dpa incubation" % (dpa or 0))
    check.value("irradiated yield strength", c.final(result, "yield_strength",
                                                     "Armour"),
                "Pa", low=1e8, high=5e9)

    print()
    print("   Two things this cannot tell you. The armour is one lumped body,")
    print("   so the front-to-back gradient that actually cracks a monoblock")
    print("   is not in it - use heat.stack_1d for that. And there is no")
    print("   transport calculation here: the damage rate and the tritium")
    print("   production are stated, so the breeding ratio is an input, not an")
    print("   answer. That is what an engine is for.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
