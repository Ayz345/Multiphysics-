"""
17. A welded pressure vessel, and why it cracks on the way down.

A weld cools while the plate around it does not. The weld metal wants to
contract, the plate will not let it, and what is left when everything is at
room temperature is a tensile residual stress at the weld toe of order the
yield strength. Add a flaw the inspection could have missed, thirty years of
pressure cycles, and neutron embrittlement raising the transition temperature,
and the question is whether the crack reaches the toughness before the next
inspection does.

Every part of that is a rate except the last, and the last is a comparison. The
model integrates the rates and reports the comparison.
"""

import common as c

YEAR = 3.156e7


def build(cycles_per_year=250.0, flaw_mm=3.0, fluence_per_year=2.0e18,
          years=40.0, start_dpa=0.0, shock_at=None, shock_kW=0.0):
    spec = c.system([
        c.tube("Vessel", 200.0, 220.0, 500.0, material="G4_STAINLESS-STEEL",
               color="0.6 0.6 0.65 0.7"),
        c.tube("Coolant", 0.0, 200.0, 500.0, mother="Vessel",
               material="G4_WATER", color="0.2 0.5 0.9 0.3"),
    ], world_half=800.0)

    c.fill(spec, "Vessel", "Carbon steel", temperature=563.15,
           chemistry=False, damage=True, defects=True)
    c.fill(spec, "Coolant", "Light water", temperature=563.15, fixed=True,
           chemistry=False)

    s = c.study("Vessel, %g years" % years, kind="transient",
                t_end=years * YEAR, dt=YEAR / 12.0)
    s.schedule["rtol"] = 1e-5

    c.goal(s, "How big is the flaw at end of life?", "crack_length",
           ["Vessel"])
    c.goal(s, "How close is it to running?", "toughness_margin", ["Vessel"],
           against="crack_unstable")
    c.goal(s, "How far has the steel embrittled?", "dpa", ["Vessel"])

    c.use(s, "heat", "lumped", why="everything is at the operating temperature")
    c.use(s, "thermal_stress", "constrained_1d", ["Vessel"],
          why="a weld is a body that cooled while its neighbour did not",
          # Stress-free at the weld's solidification temperature and restrained
          # by the plate: what is left at 563 K is the residual field.
          stress_free_temperature=1750.0, constraint=0.20, biaxial=True)
    c.use(s, "crack_growth", "paris", ["Vessel"],
          why="a damage tolerance case is a crack growth calculation",
          a0=flaw_mm * 1e-3, Y=1.12, C=2.0e-12, m=3.0,
          dK_threshold=5.0e6, cycles_per_second=cycles_per_year / YEAR,
          # For the forty-year run the driving range is the pressure swing, a
          # stated 90 MPa. For a shock it is whatever stress the model reaches,
          # because the shock *is* the load - pinning it to a stated number
          # would have made the shock invisible to the crack, which is exactly
          # what the first version of this file did.
          **({"range_fraction": 1.0} if shock_at is not None
             else {"stress_range": 90e6}),
          fracture_toughness=2.2e8,
          # And the toughness does not stay where it started. Roughly a third
          # of it goes in the first 0.05 dpa for this class of steel, which is
          # what a surveillance programme is watching for.
          toughness_per_dpa=7.0, toughness_floor=0.20,
          max_length=0.15)
    c.use(s, "lattice_damage", "niel_dpa", ["Vessel"],
          why="the belt line gets a fluence, and steel remembers it",
          initial_dpa=start_dpa)
    c.use(s, "defect_kinetics", "rate_theory", ["Vessel"],
          why="the defects are what harden it")
    c.use(s, "embrittlement", "hardening", ["Vessel"],
          why="hardening is the mechanism behind the transition shift",
          rate=0.4, incubation=0.02, yield0=450.0)

    c.apply_load(s, "applied_stress", 120e6, ["Vessel"])
    if shock_at is not None:
        # Emergency injection: cold water into a hot vessel. Modelled as the
        # heat it takes out, because that is what makes the wall contract
        # against a plate that has not cooled yet.
        c.use(s, "heat_load", "profile", ["Vessel"],
              why="a pressurised thermal shock is the case that decides a "
                  "vessel's life",
              shape="pulse", value=-shock_kW * 1e3, baseline=0.0,
              start=shock_at, width=150.0)
    # A belt-line fluence, expressed as the non-ionising dose behind it.
    # A belt-line fluence of about 5e19 n/cm2 over forty years, which
    # is roughly 0.08 dpa in the steel.
    c.apply_load(s, "niel_rate", 1.1e-2, ["Vessel"])
    c.apply_load(s, "neutron_flux", fluence_per_year / YEAR, ["Vessel"])
    return s, spec


def main():
    c.banner(17, "Welded pressure vessel, forty years",
             "residual stress, a missed flaw, cyclic growth and embrittlement")
    check = c.Check()
    print()

    s, spec = build()
    result = c.run(s, spec)
    c.show(result)
    print()

    clock = c.times(result)
    crack = c.series(result, "crack_length", "Vessel")
    margin = c.series(result, "toughness_margin", "Vessel")
    k = c.series(result, "stress_intensity", "Vessel")
    stress = c.final(result, "stress_vm", "Vessel")
    dpa = c.final(result, "dpa", "Vessel")
    yield_strength = c.final(result, "yield_strength", "Vessel")

    print("   residual plus pressure stress   %.0f MPa" % ((stress or 0) / 1e6))
    if crack:
        print("   flaw   %.2f mm -> %.2f mm in forty years"
              % (crack[0] * 1e3, crack[-1] * 1e3))
        print("   K      %.1f -> %.1f MPa.m^0.5"
              % (k[0] / 1e6, k[-1] / 1e6))
        print("   margin %.2f -> %.2f" % (margin[0], margin[-1]))
    print("   fluence damage %.4f dpa, yield %.0f MPa"
          % (dpa or 0, (yield_strength or 0) / 1e6))

    check.value("stress at the weld", stress, "Pa", low=1e8, high=1.5e9)
    check.value("flaw at end of life", crack[-1] if crack else None, "m",
                low=3e-3, high=0.2)
    check.that("the flaw grows", crack and crack[-1] > crack[0],
               "%.2f mm to %.2f mm" % (crack[0] * 1e3, crack[-1] * 1e3))
    check.that("the margin closes as it grows",
               margin and margin[-1] < margin[0],
               "%.2f to %.2f" % (margin[0], margin[-1]))
    check.value("damage at the belt line", dpa, "dpa", low=1e-4, high=1.0)

    # When does the inspection have to happen? Find the first crossing.
    breach = None
    for t, m in zip(clock, margin or []):
        if m <= 1.0:
            breach = t
            break
    print()
    if breach is not None:
        print("   K reaches the toughness at %.1f years." % (breach / YEAR))
        check.that("there is a life, and it is inside the design life",
                   0 < breach < 40 * YEAR)
    else:
        print("   K never reaches the toughness in forty years - margin ends "
              "at %.2f." % margin[-1])
        check.that("it survives forty years with margin to spare",
                   margin[-1] > 1.0, "margin %.2f" % margin[-1])

    print()
    print("   Sweeping the flaw the inspection could have missed:")
    for flaw in (1.0, 3.0, 6.0, 12.0, 20.0):
        s, spec = build(flaw_mm=flaw)
        r = c.run(s, spec)
        end = c.final(r, "crack_length", "Vessel") or 0.0
        m = c.trough(r, "toughness_margin", "Vessel") or 0.0
        print("      a0 = %4.1f mm   ->  %6.2f mm at 40 years   margin %5.2f"
              "   %s" % (flaw, end * 1e3, m,
                         "FAILS" if m <= 1.0 else "acceptable"))

    # The case a vessel is actually assessed against. Not forty years of
    # pressure cycles - the flaw barely moves - but one cold-water injection
    # into a hot vessel, at the end of life, when the toughness has gone.
    print()
    print("   Pressurised thermal shock, new steel against end-of-life steel:")
    shocks = []
    for label, start_dpa in (("new", 0.0), ("40 years of fluence", dpa or 0.0)):
        s, spec = build(start_dpa=start_dpa, years=1.0 / 3156.0,
                        shock_at=100.0, shock_kW=9.5e4)
        s.schedule.update({"t_end": 600.0, "dt": 2.0})
        r = c.run(s, spec)
        cold = c.trough(r, "temperature", "Vessel") or 0.0
        peak_k = c.peak(r, "stress_intensity", "Vessel") or 0.0
        tough = c.final(r, "toughness", "Vessel") or 0.0
        m = c.trough(r, "toughness_margin", "Vessel") or 0.0
        shocks.append((label, cold, peak_k, tough, m))
        print("      %-20s wall to %5.0f K   K %5.1f   toughness %5.1f"
              "   margin %5.2f   %s"
              % (label, cold, peak_k / 1e6, tough / 1e6, m,
                 "FAILS" if m <= 1.0 else "holds"))

    fresh, aged = shocks
    check.that("irradiation takes the toughness down",
               aged[3] < 0.8 * fresh[3],
               "%.0f MPa.m^0.5 to %.0f" % (fresh[3] / 1e6, aged[3] / 1e6))
    check.that("the shock loads the same flaw the same way in both",
               abs(aged[2] - fresh[2]) < 0.05 * fresh[2],
               "K %.1f against %.1f" % (fresh[2] / 1e6, aged[2] / 1e6))
    check.that("so the margin closes through the material, not the load",
               aged[4] < fresh[4],
               "margin %.2f falls to %.2f" % (fresh[4], aged[4]))

    print()
    print("   That is the whole vessel argument in two lines. Forty years of")
    print("   pressure cycling moved the flaw by %.2f mm and mattered very"
          % ((crack[-1] - crack[0]) * 1e3 if crack else 0))
    print("   little. What changed is the steel: the same shock on the same")
    print("   flaw sees a toughness %.0f%% lower at end of life, and the margin"
          % (100 * (1 - aged[3] / max(fresh[3], 1e-9))))
    print("   falls with it. A model that held the toughness constant would")
    print("   have reported a vessel in the same condition it started in.")

    print()
    print("   The number that decides this is the one nothing here computes:")
    print("   Y, the geometry factor, is a stated 1.12 for an edge crack in a")
    print("   wide plate, and it goes to several for a crack at a nozzle")
    print("   corner. It is the largest source of error in the answer, which")
    print("   is why a real case runs a finite element solve for it - and why")
    print("   `thermal_stress.fem` is in the catalog with an engine behind it.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
