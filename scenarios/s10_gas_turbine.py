"""
10. A gas turbine hot section, and what firing temperature costs.

Every mechanism that ends a turbine blade is exponential in temperature. Creep
rupture life falls by a factor of two for every ten or fifteen kelvin; oxidation
of the bond coat goes as an Arrhenius; grain growth in the substrate is another.
Thermal fatigue from start-stop cycling is the one that is not, and it is the
one that usually gets the blade.

Running the four together is the point. A design decision - fire twenty kelvin
hotter for a point of efficiency - does not have four separate costs; it has one
cost with four terms, and which term dominates changes over the range.

The study is a map over firing temperature, and what comes out is the
maintenance interval.
"""

import common as c

HOUR = 3600.0


def build(gas_temperature=1750.0, cooling_effectiveness=0.62):
    spec = c.system([
        c.box("Blade", (2.0, 8.0, 0.4), material="G4_Ni",
              color="0.7 0.7 0.75 0.8"),
        c.box("Coating", (2.05, 8.05, 0.45), material="G4_Al2O3",
              color="0.9 0.9 0.85 0.5"),
    ], world_half=40.0)
    spec.regions["Blade"].volume["mother"] = "Coating"
    spec = c.system([
        c.box("Coating", (2.05, 8.05, 0.45), material="G4_Al2O3",
              color="0.9 0.9 0.85 0.5"),
        c.box("Blade", (2.0, 8.0, 0.4), mother="Coating", material="G4_Ni",
              color="0.7 0.7 0.75 0.8"),
    ], world_half=40.0)

    # What the metal actually sits at, after film and internal cooling.
    metal = gas_temperature - cooling_effectiveness * (gas_temperature - 900.0)
    c.fill(spec, "Coating", mixture=c.mixture({"Alumina": 1.0}),
           temperature=metal + 60.0, chemistry=False)
    c.fill(spec, "Blade", "Inconel 718", temperature=metal, chemistry=False)

    s = c.study("Turbine hot section", kind="transient",
                t_end=25000.0 * HOUR, dt=100.0 * HOUR)
    s.schedule["rtol"] = 1e-5

    c.goal(s, "How much creep life does the blade spend?",
           "creep_life_fraction", ["Blade"], against="creep_spent")
    c.goal(s, "How far has the coating oxidised?", "oxide_thickness",
           ["Coating"], against="oxide_limit")
    c.goal(s, "How much thermal fatigue from starts?", "fatigue_usage",
           ["Blade"], against="fatigue_spent")
    c.goal(s, "Have the grains coarsened?", "grain_size", ["Blade"])

    c.use(s, "heat", "lumped", why="everything downstream is a temperature")
    c.use(s, "heat_load", "profile", ["Blade"],
          why="the gas path holds the metal where the cooling leaves it",
          shape="constant", value=0.0)
    c.use(s, "thermal_stress", "constrained_1d", ["Blade"],
          why="a blade root is restrained and spinning",
          stress_free_temperature=metal, constraint=0.2)
    c.use(s, "creep", "larson_miller", ["Blade"],
          why="creep rupture is the primary life limit",
          # A cast nickel superalloy, fitted so that 200 MPa at 1200 K gives
          # about 100 000 hours - which is what "LMP = 30 000" means for this
          # class of alloy.
          lmp_a=40400.0, lmp_b=4500.0, C=20.0)
    c.use(s, "corrosion", "parabolic", ["Coating"],
          why="the bond coat grows an oxide until it spalls",
          kp0=4.0e-5, Q=230e3, k_linear=1e-4, Q_linear=230e3,
          pilling_bedworth=1.28)
    c.use(s, "grain_growth", "power_law", ["Blade"],
          why="coarsening is what makes a repaired blade weaker",
          d0=50e-6, k0=2.0e-3, Q=320e3, n=2.0, d_limit=5e-4)
    c.use(s, "fatigue", "miner", ["Blade"],
          why="starts and stops, not steady running",
          # One start-stop a day, and the amplitude is the whole thermal swing
          # from cold to fired.
          cycles_per_second=1.0 / 86400.0,
          stress_amplitude=0.2 * 200e9 * 1.3e-5 * (metal - 300.0) / 0.7,
          sigma_f=2.5e9, b=-0.12)

    # The centrifugal load, which is what creep is actually acting on.
    c.apply_load(s, "applied_stress", 200e6, ["Blade"])
    return s, spec, metal


def main():
    c.banner(10, "Gas turbine hot section",
             "creep, oxidation, coarsening and thermal fatigue against firing "
             "temperature")
    check = c.Check()
    print()

    print("   T_gas   T_metal   creep life   oxide      grains    fatigue  "
          " creep/fatigue")
    rows = []
    for gas in (1650.0, 1700.0, 1750.0, 1800.0):
        s, spec, metal = build(gas_temperature=gas)
        r = c.run(s, spec)
        life = c.final(r, "creep_life_fraction", "Blade") or 0.0
        oxide = c.final(r, "oxide_thickness", "Coating") or 0.0
        grain = c.final(r, "grain_size", "Blade") or 0.0
        usage = c.final(r, "fatigue_usage", "Blade") or 0.0
        # How far ahead creep is of the mechanism that is not Arrhenius.
        ratio = life / max(usage, 1e-12)
        rows.append((gas, metal, life, oxide, grain, usage, ratio))
        print("   %5.0f   %7.0f   %10.4f   %6.2f um  %6.1f um  %7.4f   %8.1fx"
              % (gas, metal, life, oxide * 1e6, grain * 1e6, usage, ratio))

    print()
    check.that("creep life is exponential in temperature",
               rows[-1][2] > 4.0 * rows[0][2],
               "%.4f at 1650 K, %.4f at 1800 K" % (rows[0][2], rows[-1][2]))
    check.that("so is the oxide",
               rows[-1][3] > 2.0 * rows[0][3],
               "%.1f um to %.1f um" % (rows[0][3] * 1e6, rows[-1][3] * 1e6))
    check.that("fatigue rises far more slowly, because it is not Arrhenius",
               rows[-1][5] / max(rows[0][5], 1e-12) <
               rows[-1][2] / max(rows[0][2], 1e-12),
               "fatigue x%.2f against creep x%.2f"
               % (rows[-1][5] / max(rows[0][5], 1e-12),
                  rows[-1][2] / max(rows[0][2], 1e-12)))
    check.value("grain size after 25 000 hours at the hottest",
                rows[-1][4], "m", low=50e-6, high=5e-4)
    check.that("creep pulls further ahead of fatigue as it gets hotter",
               rows[-1][6] > 3.0 * rows[0][6],
               "creep is %.0fx fatigue at 1650 K and %.0fx at 1800 K"
               % (rows[0][6], rows[-1][6]))
    check.that("the blade survives at the coolest firing temperature and not "
               "at the hottest",
               rows[0][2] < 1.0 < rows[-1][2],
               "%.3f then %.3f of creep life in 25 000 h"
               % (rows[0][2], rows[-1][2]))

    print()
    hot, cold = rows[-1], rows[0]
    if hot[2] > 0 and cold[2] > 0:
        print("   A hundred and fifty kelvin of firing temperature costs a factor of %.1f"
              % (hot[2] / cold[2]))
        print("   in creep life. That is the argument for cooling technology,")
        print("   and the reason a blade is inspected on hours-at-temperature")
        print("   rather than on hours.")

    print()
    print("   Not here: coating spallation, which is what actually ends a TBC")
    print("   and is a fracture-mechanics event this parabolic law cannot see;")
    print("   and hot corrosion, which needs sulphur and salt in the gas path.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
