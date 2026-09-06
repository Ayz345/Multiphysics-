"""
12. A hip implant over fifteen years.

Two mechanisms, each slow, each harmless alone. The stem flexes a few million
times a year and accumulates fatigue. The taper frets and corrodes in a
chloride environment, losing metal and releasing ions. Neither ends the implant
on its own in fifteen years.

Together they do, because the hazard is not the sum of two independent hazards:
a stem that has lost section is a stem at higher stress, and a stem at higher
stress fatigues faster. This is the case `reliability.degradation_linked` exists
for - the failure rate is a function of the damage the model is computing, not
a constant from a table.
"""

import common as c

YEAR = 3.156e7


def build(activity_cycles_per_year=1.5e6, chloride_mM=100.0,
          section_mm2=400.0, bending=1.0):
    """`bending` is the stress concentration a loose stem sees in cantilever."""
    spec = c.system([
        c.box("Bone", (4.0, 4.0, 12.0), material="G4_BONE_CORTICAL_ICRP",
              color="0.9 0.85 0.7 0.4"),
        c.box("Stem", (1.0, 1.0, 9.0), mother="Bone",
              material="G4_Ti", color="0.65 0.65 0.7 0.9"),
    ], world_half=40.0)

    # The periprosthetic fluid, with the chloride that does the corroding.
    c.fill(spec, "Bone", mixture=c.mixture({
        "Water": 1.0 - chloride_mM * 1e-3 / 55.5,
        "Chloride": chloride_mM * 1e-3 / 55.5,
        "Calcium carbonate": 0.6}), temperature=310.15, fixed=True)
    c.fill(spec, "Stem", "Titanium", temperature=310.15, chemistry=False)

    s = c.study("Implant, 15 years", kind="transient",
                t_end=15.0 * YEAR, dt=YEAR / 12.0)
    s.schedule["rtol"] = 1e-5

    c.goal(s, "How much fatigue does the stem take?", "fatigue_usage",
           ["Stem"], against="fatigue_spent")
    c.goal(s, "How much metal is released?", "wall_loss", ["Stem"],
           against="wall_thinned")
    c.goal(s, "Is it still in service at fifteen years?", "survival", ["Stem"],
           against="survival_target")

    c.use(s, "heat", "lumped", why="a body has a temperature, even a boring one")
    c.use(s, "thermal_stress", "free_expansion", ["Stem"],
          why="gait load has to become a stress",
          # And the section is not constant: what corrosion takes off the
          # taper, the remaining metal has to carry.
          section_area=section_mm2 * 1e-6, wall_thickness=2.0e-3)
    c.use(s, "fatigue", "miner", ["Stem"],
          why="a stem is a fatigue design",
          cycles_per_second=activity_cycles_per_year / YEAR,
          amplitude_fraction=0.45, sigma_f=1.4e9, b=-0.09,
          ultimate_strength=9.5e8)
    c.use(s, "corrosion", "electrochemical", ["Stem"],
          why="fretting in chloride is what releases the ions",
          oxidant="Chloride", oxidant_body="Bone",
          i0=4.0e-6, overpotential=0.25, tafel_slope=0.12, Q=30e3,
          n=1.0, n_metal=4.0, molar_mass=0.0479,
          D=1.3e-9, boundary_layer=2.0e-4, area=7.2e-4)
    c.use(s, "reliability", "degradation_linked", ["Stem"],
          why="the two damages together are the question",
          failure_rate=1.0e-10, a_fatigue=300.0, b_corrosion=200.0,
          corrosion_allowance=5.0e-5)

    # Gait: peak load about three times body weight through a 4 cm2 section.
    # Gait: about 2.2 kN peak through whatever section the stem has. A
    # slimmer stem is the design variable, and it raises the stress it has to
    # live with.
    c.apply_load(s, "applied_stress",
                 bending * 2200.0 / (section_mm2 * 1e-6), ["Stem"])
    return s, spec


def main():
    c.banner(12, "Hip implant, fifteen years",
             "fatigue and fretting corrosion, and a hazard that depends on both")
    check = c.Check()
    print()

    s, spec = build()
    result = c.run(s, spec)
    c.show(result)
    print()

    usage = c.final(result, "fatigue_usage", "Stem")
    loss = c.final(result, "wall_loss", "Stem")
    survival = c.final(result, "survival", "Stem")
    hazard = c.series(result, "failure_rate", "Stem")
    print("   fatigue usage at 15 years   %.4f" % (usage or 0))
    print("   metal lost                  %.2f um" % ((loss or 0) * 1e6))
    print("   still in service            %.3f" % (survival or 0))
    if hazard:
        print("   hazard rate rose from %.3e to %.3e per second"
              % (hazard[0], hazard[-1]))
        check.that("the hazard rises as the damage accumulates",
                   hazard[-1] > 2.0 * hazard[0],
                   "x%.1f over fifteen years" % (hazard[-1] / max(hazard[0],
                                                                  1e-30)))
    check.value("fatigue usage", usage, "", low=0.0, high=1.0)
    check.value("metal released", loss, "m", low=1e-9, high=1e-3)
    check.value("survival at fifteen years", survival, "", low=0.0, high=1.0)

    # A well-fixed stem is supported along its length. A loose one is a
    # cantilever, and the bending stress at the neck is an order of magnitude
    # higher for the same body weight. That is the difference between the two
    # halves of the revision literature.
    print()
    print("   Case                  stress   fatigue usage   metal lost   "
          "failed by 15 y")
    rows = []
    for label, section, bending in (("well fixed", 400.0, 1.0),
                                    ("slim, well fixed", 150.0, 1.0),
                                    ("loose, cantilever", 400.0, 40.0),
                                    ("slim and loose", 150.0, 40.0)):
        s, spec = build(section_mm2=section, bending=bending)
        r = c.run(s, spec)
        usage = c.final(r, "fatigue_usage", "Stem") or 0.0
        lost = c.final(r, "wall_loss", "Stem") or 0.0
        failed = 1.0 - (c.final(r, "survival", "Stem") or 1.0)
        stress = c.peak(r, "stress_vm", "Stem") or 0.0
        rows.append((label, stress, usage, lost, failed))
        print("   %-20s %5.0f MPa   %13.3g   %7.2f um   %10.4f"
              % (label, stress / 1e6, usage, lost * 1e6, failed))

    fixed, loose = rows[0], rows[-1]
    check.that("a well-fixed stem is not fatigue-limited at all",
               fixed[2] < 1e-6,
               "usage %.2g after fifteen years" % fixed[2])
    check.that("and is limited by metal release instead",
               fixed[4] > 0.1 and fixed[3] > 1e-6,
               "%.2f um lost, %.0f%% failure probability"
               % (fixed[3] * 1e6, 100 * fixed[4]))
    check.that("a loose stem is fatigue-limited and spends its life",
               loose[2] > 1.0,
               "usage %.2f - it fractures" % loose[2])
    check.that("which is a change of mechanism, not a change of degree",
               loose[2] / max(fixed[2], 1e-30) > 1e6,
               "fatigue usage differs by %.0e" % (loose[2] / max(fixed[2],
                                                                 1e-30)))

    print()
    print("   Two different implants, in the model's terms. Well fixed, the")
    print("   stem never approaches its fatigue limit and what ends it is")
    print("   metal ion release from the taper - which is what the revision")
    print("   registries actually report. Loose, the same stem in cantilever")
    print("   bending spends its whole fatigue life inside fifteen years.")
    print("   Nothing about the stem changed; the boundary condition did.")

    print()
    print("   The multipliers are the weak point and they are not derivable.")
    print("   How much a unit of fatigue usage multiplies the hazard comes from")
    print("   registry data on that implant in that population, or it is an")
    print("   opinion. The model's contribution is to make the two mechanisms")
    print("   act on the same hazard rather than being added afterwards.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
