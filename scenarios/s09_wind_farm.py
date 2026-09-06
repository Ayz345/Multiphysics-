"""
9. An offshore wind farm, and why spacing is an economic decision.

The turbine at the back of a row sees the wind the ones in front left behind.
Power goes as the cube of the wind speed, so a ten per cent velocity deficit is
a twenty-seven per cent energy loss - and the same wake that costs the energy
also drives the thrust that fatigues the blade root.

Both effects come from one number, the deficit, which is why this belongs in a
coupled model rather than two spreadsheets: the machine in the wake makes less
money and wears out sooner, and the spacing that fixes one costs the other.

The study is a sweep over spacing, in rotor diameters.
"""

import common as c

D = 120.0                       # rotor diameter, m
YEAR = 3.156e7


def build(spacing_D=7.0, rows=5):
    """A row of turbines, `spacing_D` rotor diameters apart, wind along +x."""
    spacing_cm = spacing_D * D * 100.0
    volumes = []
    for i in range(rows):
        volumes.append(c.box("T%d" % (i + 1), (200.0, 200.0, 200.0),
                             pos=(i * spacing_cm, 0, 0),
                             material="G4_Fe", color="0.7 0.75 0.8 0.6"))
    spec = c.system(volumes, world_half=spacing_cm * rows + 2000.0)
    for i in range(rows):
        c.fill(spec, "T%d" % (i + 1), "316 stainless steel",
               temperature=283.15, chemistry=False)

    s = c.study("Wind farm, %g D spacing" % spacing_D, kind="transient",
                t_end=20.0 * YEAR, dt=YEAR / 12.0)
    s.schedule["rtol"] = 1e-5

    c.goal(s, "What does each machine make?", "power_output",
           ["T%d" % (i + 1) for i in range(rows)])
    c.goal(s, "How much fatigue does each blade root take?", "fatigue_usage",
           ["T%d" % (i + 1) for i in range(rows)], against="fatigue_spent")

    c.use(s, "wake_field", "jensen",
          why="one machine standing in another's wake is the whole question",
          wind_speed=9.0, rotor_diameter=D, Ct=0.75, Cp=0.45,
          wake_decay=0.04, air_density=1.225, rated_power=6.0e6,
          wind_axis="x", turbulence_intensity=0.08)
    c.use(s, "thermal_stress", "free_expansion",
          why="the thrust has to become a stress before it can fatigue anything",
          # The blade root, as a bending problem: the thrust on one blade
          # acting through the rotor radius over the root's section modulus.
          # 0.004 m2 is a stand-in for M/(Z*T) - a stated conversion, and the
          # weakest number in the chain. It puts the root at about 100 MPa
          # mean, which is where a real blade root sits.
          section_area=0.004)
    c.use(s, "fatigue", "miner",
          why="a blade is a fatigue design, not a strength design",
          # 3P at 12 rpm is about 0.6 Hz. The amplitude is not a fixed
          # fraction of the mean: it is the turbulence the wake model computed,
          # which is what makes the waked machine the damaged one.
          cycles_per_second=0.6, amplitude_from="turbulence", gust_factor=3.0,
          sigma_f=3.0e8, b=-0.10)
    return s, spec, rows


def main():
    c.banner(9, "Offshore wind farm",
             "wakes, the energy they cost, and the fatigue they add")
    check = c.Check()
    print()

    summary = []
    for spacing in (4.0, 7.0, 10.0):
        s, spec, rows = build(spacing_D=spacing)
        r = c.run(s, spec)
        powers, usage = [], []
        for i in range(rows):
            name = "T%d" % (i + 1)
            powers.append(c.final(r, "power_output", name) or 0.0)
            usage.append(c.final(r, "fatigue_usage", name) or 0.0)
        total = sum(powers)
        ideal = powers[0] * rows
        summary.append((spacing, powers, usage, total, ideal))
        print("   %g D spacing" % spacing)
        print("      power  " + "  ".join("%5.2f" % (p / 1e6) for p in powers)
              + " MW      array loss %.1f%%"
              % (100 * (1 - total / ideal) if ideal else 0))
        print("      usage  " + "  ".join("%5.4f" % v for v in usage)
              + "     worst %.4f in 20 years" % max(usage))

    front = [row[1][0] for row in summary]
    losses = [1 - row[3] / row[4] for row in summary]
    print()
    check.that("the front machine is unaffected by spacing",
               max(front) - min(front) < 1.0,
               "%.3f MW at every spacing" % (front[0] / 1e6))
    check.that("closer spacing costs more energy",
               losses[0] > losses[1] > losses[2],
               "%.1f%% at 4D, %.1f%% at 10D"
               % (100 * losses[0], 100 * losses[2]))

    tight, wide = summary[0], summary[-1]
    print("   Going from 4 D to 10 D recovers %.1f%% of the array's energy."
          % (100 * (losses[0] - losses[2])))
    worst_at = tight[2].index(max(tight[2]))
    check.that("the worst-loaded machine is not the front one",
               worst_at != 0, "T%d carries the damage" % (worst_at + 1))
    check.that("and it is the one immediately behind it, not the one at the "
               "back", worst_at == 1,
               "T2 %.4f, T5 %.4f" % (tight[2][1], tight[2][-1]))
    check.that("wider spacing lowers the worst blade's damage",
               max(wide[2]) < max(tight[2]),
               "%.4f at 10 D against %.4f at 4 D"
               % (max(wide[2]), max(tight[2])))
    check.value("worst blade usage in 20 years", max(wide[2]), "", low=0.0,
                high=2.0)

    print()
    print("   The fatigue column does not follow the power column, and the")
    print("   shape of it is the answer. The worst-loaded machine is the")
    print("   *second*, not the last: it sits in the strongest added")
    print("   turbulence while the wind it sees is still nearly free-stream.")
    print("   Further back the mean thrust has fallen faster than the")
    print("   turbulence rises, and the damage comes down again. At 4 D the")
    print("   second machine takes eight times the front one's damage.")
    print()
    print("   A first version of this model had no turbulence at all. It")
    print("   reported the waked machines as making less power *and* taking")
    print("   less damage - monotonic, plausible, and wrong in sign.")
    print()
    print("   Standing caveats: one wind speed, one direction, an aligned row.")
    print("   That is the worst case for wakes, not the annual average, and a")
    print("   real yield assessment integrates over a wind rose.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
