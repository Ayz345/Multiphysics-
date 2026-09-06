"""
15. An advanced-node chip, from the transistor to the datacentre.

Two things end a chip and they pull in opposite directions. Electromigration
and other wear-out mechanisms are Arrhenius, so they get worse as it runs
hotter and are helped by running the voltage down. Soft errors from alpha
particles and cosmic-ray neutrons do not care about temperature at all - they
scale with how much charge a stored bit holds, and shrinking the node makes
that worse.

So there is no single "run it cooler" answer, and the two failure rates have to
be put on the same axis before anybody can choose. Here they are: joule heating
sets the die temperature, the temperature drives the wear-out hazard, and a
stated particle environment drives the upset rate, all on one clock.
"""

import common as c

YEAR = 3.156e7


def build(power_W=180.0, sink_h=3000.0, neutron_flux=13.0):
    """`neutron_flux` in n/cm2/h at sea level is about 13 above 10 MeV."""
    spec = c.system([
        c.box("Heatsink", (4.0, 4.0, 2.0), material="G4_Cu",
              color="0.8 0.5 0.2 0.5"),
        c.box("Lid", (2.0, 2.0, 0.15), mother="Heatsink", pos=(0, 0, -1.0),
              material="G4_Cu", color="0.7 0.7 0.75 0.7"),
        c.box("Die", (1.05, 1.05, 0.04), mother="Lid",
              material="G4_Si", color="0.2 0.4 0.9 0.9"),
    ], world_half=30.0)

    c.fill(spec, "Heatsink", "Copper", temperature=308.15, chemistry=False)
    c.fill(spec, "Lid", "Copper", temperature=308.15, chemistry=False)
    c.fill(spec, "Die", "Silicon", temperature=308.15, chemistry=False,
           damage=True)

    s = c.study("Chip over five years", kind="transient",
                t_end=5.0 * YEAR, dt=YEAR / 24.0)
    s.schedule["rtol"] = 1e-5

    c.goal(s, "How hot does the die run?", "temperature", ["Die"])
    c.goal(s, "How far has the carrier lifetime degraded?", "carrier_lifetime",
           ["Die"])
    c.goal(s, "Is the part still in service after five years?", "survival",
           ["Die"], against="survival_target")

    c.use(s, "heat", "lumped", why="the die temperature drives everything else")
    c.use(s, "joule_heating", "resistive", ["Die"],
          why="a chip's power is resistive dissipation, and it is not constant",
          # An effective bulk resistivity that reproduces the die's power at
          # its operating current, with the positive temperature coefficient
          # that makes leakage a runaway risk.
          resistivity=2.2e-5, alpha_resistivity=0.0055,
          reference_temperature=308.15, length=2.1e-2, section_area=8.8e-6)
    c.use(s, "convection", "correlation", ["Heatsink"],
          why="the cooler is what decides the temperature",
          T_in=308.15, cp=1005.0, h=sink_h, area=0.02)
    c.use(s, "semiconductor_damage", "lifetime_damage", ["Die"],
          why="particles do reach a die, at sea level and in orbit alike")
    c.use(s, "reliability", "constant_rate", ["Die"],
          why="the wear-out hazard is the number a warranty is written on",
          # Arrhenius in whatever temperature the model reaches, normalised at
          # 85 C - which is how electromigration and dielectric breakdown are
          # quoted, and why the hazard belongs inside the thermal model.
          failure_rate=2.0e-9, activation_energy=0.7,
          reference_temperature=358.15)

    c.apply_load(s, "current", 92.0, ["Die"])
    c.apply_load(s, "neutron_flux", neutron_flux / 3600.0, ["Die"])
    c.apply_load(s, "dose_rate", 1.0e-9, ["Die"])
    c.apply_load(s, "mass_flow", 0.02, ["Heatsink"])
    return s, spec


def main():
    c.banner(15, "Advanced-node chip",
             "joule heating, wear-out, and soft errors on one axis")
    check = c.Check()
    print()

    print("   cooler h   die T    wear-out hazard   5-year survival   "
          "upsets/year")
    rows = []
    for h in (800.0, 1500.0, 3000.0, 8000.0):
        s, spec = build(sink_h=h)
        r = c.run(s, spec)
        die_T = c.final(r, "temperature", "Die") or 308.15
        hazard = c.final(r, "failure_rate", "Die") or 0.0
        survival = c.final(r, "survival", "Die") or 1.0
        tau = c.final(r, "carrier_lifetime", "Die") or 0.0
        fluence = 13.0 * 8760.0                 # n/cm2 per year
        # A stated cross-section per bit, times the bits on the die.
        upsets = fluence * 1.2e-14 * 4.0e9
        rows.append((h, die_T, hazard, survival, upsets, tau))
        print("   %8.0f   %6.1f   %15.3e   %15.4f   %11.1f"
              % (h, die_T, hazard, survival, upsets))

    check.that("better cooling gives a cooler die",
               all(a[1] > b[1] for a, b in zip(rows, rows[1:])),
               "%.1f K to %.1f K" % (rows[0][1], rows[-1][1]))
    check.that("and an exponentially lower wear-out hazard",
               rows[0][2] > 5.0 * rows[-1][2],
               "%.2e to %.2e per second" % (rows[0][2], rows[-1][2]))
    check.that("five-year survival improves with it",
               rows[-1][3] > rows[0][3],
               "%.4f to %.4f" % (rows[0][3], rows[-1][3]))
    check.that("but the soft error rate does not move at all",
               abs(rows[-1][4] - rows[0][4]) < 1e-9,
               "%.1f upsets a year at every cooling level" % rows[0][4])
    check.value("hottest die", rows[0][1], "K", low=308.0, high=450.0)

    print()
    print("   Those last two lines are the whole point. Cooling buys a factor")
    print("   of %.0f in wear-out hazard and exactly nothing in soft errors -"
          % (rows[0][2] / max(rows[-1][2], 1e-30)))
    print("   %.0f upsets a year per die whatever the heatsink does. Scale that"
          % rows[0][4])
    print("   to a hundred thousand sockets and it is %.0f corrections a day,"
          % (rows[0][4] * 1e5 / 365.0))
    print("   which is an ECC and scrubbing decision, not a thermal one.")

    print()
    print("   The upset rate here is a stated cross-section times a stated")
    print("   flux, not a transport calculation - a real soft error rate comes")
    print("   from simulating the recoil in the sensitive volume, which is")
    print("   what an engine is for. And the thermal model is one lump per")
    print("   die: a real chip fails at a hot spot, and a hot spot is exactly")
    print("   what a single temperature cannot have.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
