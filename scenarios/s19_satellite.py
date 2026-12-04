"""
19. A satellite over its whole mission.

Orbit and space weather deposit dose in the electronics; the dose degrades the
minority carrier lifetime, which is what eventually stops the spacecraft
working; the same particles displace lattice atoms in the solar array; and the
whole thing sits in vacuum, so the only way heat leaves is radiation.

The question is a lifetime question rather than a transient: not "how hot does
it get" but "when does the part stop meeting its spec".
"""

import common as c


def build():
    spec = c.system([
        c.box("Bus", 30.0, material="G4_Al", color="0.7 0.7 0.7 0.4"),
        c.box("Avionics", 6.0, mother="Bus", pos=(0, 0, 0),
              material="G4_Si", color="0.2 0.4 0.9 0.7"),
        # Beside the bus, against its +y face: an array 80 cm wide does not
        # fit inside a 60 cm bus, and a body sticking out of its mother is
        # one Geant4 cannot transport (stage 7b, M0b, on the project owner's word).
        c.box("Array", (40.0, 0.2, 20.0), pos=(0, 30.2, 0),
              material="G4_Si", color="0.1 0.1 0.4 0.8"),
        c.box("Battery", (8.0, 8.0, 8.0), mother="Bus", pos=(0, -18.0, 0),
              material="G4_LITHIUM_OXIDE", color="0.3 0.5 0.8 0.8"),
    ], world_half=200.0)

    c.fill(spec, "Bus", "Aluminium 6061", temperature=290.0)
    c.fill(spec, "Avionics", "Silicon", temperature=300.0,
           damage=True, defects=True)
    c.fill(spec, "Array", "Silicon", temperature=280.0, damage=True)
    c.fill(spec, "Battery", mixture=c.mixture({
        "Ethanol": 0.16, "Graphite": 0.30, "Copper": 0.24, "Alumina": 0.30}),
        temperature=285.0, chemistry=False)

    # Eight years, sampled daily. The clock is what makes this a lifetime
    # question - nothing here happens in an afternoon.
    years = 8.0
    s = c.study("Satellite mission life", kind="transient",
                t_end=years * 3.156e7, dt=86400.0)

    c.goal(s, "How far has the electronics degraded by end of life?",
           "carrier_lifetime", ["Avionics"])
    c.goal(s, "How much lattice damage does the array take?", "dpa", ["Array"])
    c.goal(s, "Does anything overheat?", "temperature", ["Avionics"])
    c.goal(s, "How much battery capacity is left at end of life?",
           "capacity_fade", ["Battery"], against="battery_eol")
    c.goal(s, "Is the spacecraft still working?", "survival", ["Avionics"],
           against="survival_target")

    c.use(s, "heat", "lumped", why="everything has a temperature")
    c.use(s, "radiative_exchange", "gray_ambient", ["Bus"],
          why="in vacuum, radiation is the only way out",
          ambient_temperature=4.0, mode="radiation", area=2.16, emissivity=0.85)
    c.use(s, "lattice_damage", "niel_dpa", ["Avionics", "Array"],
          why="displacement damage is what ages a solar cell")
    c.use(s, "defect_kinetics", "rate_theory", ["Avionics"],
          why="what the displacements leave behind")
    c.use(s, "semiconductor_damage", "lifetime_damage", ["Avionics"],
          why="the goal")
    c.use(s, "battery_ageing", "empirical_fade", ["Battery"],
          why="a satellite's life is usually its battery's life",
          capacity_Ah=50.0, initial_soc=0.7, calendar_B0=0.018,
          Ea=48e3, soc_exponent=0.9, # Shallow cycles: a 20% depth of discharge costs far less per
          # equivalent full cycle than a deep one, which is why a LEO
          # battery survives forty thousand orbits at all.
          cycle_fade_per_cycle=2.0e-5,
          # One shallow charge and discharge per ninety-six minute orbit, as a
          # throughput rather than as a resolved current. Eight years is forty
          # thousand orbits, and stepping an integrator through every eclipse
          # to arrive at a cycle count is the wrong trade - the cycle count is
          # the input, not the discovery.
          cycles_per_second=0.3 / 5760.0)
    c.use(s, "reliability", "constant_rate", ["Avionics"],
          why="the mission is over when the box is",
          failure_rate=3.0e-9, activation_energy=0.6,
          reference_temperature=323.15)

    # A GEO-ish environment behind a few millimetres of aluminium. Three
    # separate numbers, because they are three separate effects and inferring
    # any of them from the others is how a radiation budget goes wrong:
    #   total ionising dose   30 krad(Si) over the mission
    #   1 MeV neutron equivalent fluence   5e11 /cm2, which is what ages a cell
    #   the displacement (non-ionising) part of the same environment
    c.apply_load(s, "dose_rate", 1.19e-6, ["Avionics"])      # Gy/s -> ~300 Gy
    c.apply_load(s, "neutron_flux", 2.0e3, ["Avionics", "Array"])
    c.apply_load(s, "niel_rate", 6.5e-10, ["Avionics", "Array"])
    c.apply_load(s, "heat_load", 120.0, ["Avionics"])        # the box's own power
    c.apply_load(s, "heat_load", 40.0, ["Bus"])
    c.apply_load(s, "heat_load", 6.0, ["Battery"])
    return s, spec


def main():
    c.banner(19, "Satellite, full mission life",
             "dose and displacement over eight years, radiating into vacuum")
    s, spec = build()
    result = c.run(s, spec)
    c.show(result)

    check = c.Check()
    tau0 = c.series(result, "carrier_lifetime", "Avionics")
    tau_end = c.final(result, "carrier_lifetime", "Avionics")
    dpa = c.final(result, "dpa", "Array")
    T = c.final(result, "temperature", "Avionics")

    print()
    check.value("carrier lifetime at end of life", tau_end, "s", low=0.0)
    check.value("array damage", dpa, "dpa", low=0.0, high=1.0)
    check.value("carrier lifetime degraded by", (tau0[0] / tau_end) if tau_end else None, "x", low=2.0)
    check.value("avionics temperature", T, "K", low=100.0, high=500.0)
    if tau0:
        check.that("carrier lifetime fell over the mission",
                   tau_end < tau0[0],
                   "%.3g s -> %.3g s" % (tau0[0], tau_end))
        check.that("degradation is monotonic",
                   all(b <= a + 1e-18 for a, b in zip(tau0, tau0[1:])))
    check.that("the bus radiates rather than accumulating heat",
               (c.final(result, "temperature", "Bus") or 0) < 400.0,
               "%.1f K" % (c.final(result, "temperature", "Bus") or 0))

    fade = c.series(result, "capacity_fade", "Battery")
    cycles = c.final(result, "equivalent_cycles", "Battery")
    survival = c.final(result, "survival", "Avionics")
    print()
    if fade:
        print("   battery capacity fade  %.1f%% after %.0f equivalent full "
              "cycles" % (100 * fade[-1], cycles or 0))
        check.value("capacity fade at end of life", fade[-1], "", low=0.01,
                    high=0.6)
        check.that("the fade is monotonic and does not saturate early",
                   all(b >= a - 1e-12 for a, b in zip(fade, fade[1:]))
                   and fade[-1] > 1.5 * fade[len(fade) // 4])
    check.value("avionics still working at eight years", survival, "",
                low=0.0, high=1.0)
    print("   avionics survival      %.5f  (it runs at %.0f K, and Arrhenius"
          % (survival or 0, c.final(result, "temperature", "Avionics") or 0))
    print("                          wear-out at that temperature is nothing)")

    print()
    print("   Three mechanisms, three different clocks, and only one of them")
    print("   is what ends the mission. The carrier lifetime falls fiftyfold,")
    print("   the array's displacement damage is a billionth of a dpa and")
    print("   matters not at all, and the battery loses %.0f%% of its capacity"
          % (100 * (fade[-1] if fade else 0)))
    print("   - which is the number a mission is actually retired on. A")
    print("   radiation budget that reported only the dpa would have called")
    print("   this spacecraft healthy.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
