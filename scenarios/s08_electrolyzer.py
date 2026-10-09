"""
8. A PEM electrolyser stack, over eighty thousand hours.

Hydrogen from electrolysis is an economics problem wearing a chemistry problem's
clothes. The cell degrades - the catalyst dissolves, the membrane thins - and
the degradation is what sets the cost per kilogram, because it decides how long
the stack lasts and how much of the electricity ends up as heat instead of gas.

Everything in that chain is coupled. The current makes heat through the cell
resistance; the heat accelerates the dissolution; the dissolution raises the
resistance; and the whole loop runs for a decade. Run it at a constant
temperature and the answer is wrong in the optimistic direction.

The study is a map over current density, which is the design decision: run hard
and make more hydrogen per stack, or run gently and make it for longer.
"""

import common as c

HOUR = 3600.0


def build(current_density=15000.0, cooling=2500.0):
    """`current_density` in A/m2 - 1.5 A/cm2 is a hard-run modern stack."""
    spec = c.system([
        c.box("Stack", (20.0, 20.0, 30.0), material="G4_Ti",
              color="0.6 0.65 0.7 0.7"),
        c.box("Coolant", (25.0, 25.0, 35.0), material="G4_WATER",
              color="0.2 0.5 0.9 0.3"),
    ], world_half=80.0)

    spec.regions["Stack"].volume["mother"] = "Coolant"
    spec = c.system([
        c.box("Coolant", (25.0, 25.0, 35.0), material="G4_WATER",
              color="0.2 0.5 0.9 0.3"),
        c.box("Stack", (20.0, 20.0, 30.0), mother="Coolant",
              material="G4_Ti", color="0.6 0.65 0.7 0.7"),
    ], world_half=80.0)

    # The oxidant lives in the water, which is where the anode reaction
    # actually draws it from.
    c.fill(spec, "Coolant", mixture=c.mixture(
        {"Water": 0.999, "Dissolved oxygen": 0.001}),
        temperature=333.15, fixed=True)
    # The stack as its materials plus the oxidant the anode reaction consumes.
    c.fill(spec, "Stack", mixture=c.mixture({
        "Titanium": 0.6, "PTFE": 0.4}), temperature=333.15)

    years = 10.0
    s = c.study("Electrolyser stack life", kind="transient",
                t_end=years * 8760.0 * HOUR, dt=30.0 * 24.0 * HOUR)
    s.schedule["rtol"] = 1e-5

    c.goal(s, "How hot does the stack run?", "temperature", ["Stack"])
    c.goal(s, "How much catalyst is lost in ten years?", "wall_loss",
           ["Stack"], against="wall_thinned")
    c.goal(s, "Is the stack still in service?", "survival", ["Stack"],
           against="survival_target")

    c.use(s, "heat", "lumped", why="the loss is a heat source")
    c.use(s, "joule_heating", "resistive", ["Stack"],
          why="every volt above the reversible potential is heat",
          # The cell's own area-specific resistance, expressed as a bulk
          # resistivity over the stack's length. Rises with temperature, which
          # is the loop this scenario is about.
          resistivity=6.0e-3, alpha_resistivity=-0.004,
          reference_temperature=333.15, length=0.6, section_area=0.16)
    c.use(s, "convection", "correlation", ["Stack"],
          why="a stack is cooled, or it does not last a week",
          T_in=333.15, cp=4182.0, h=cooling, area=1.2)
    c.use(s, "corrosion", "electrochemical", ["Stack"],
          why="catalyst dissolution is what ends a stack",
          oxidant="Dissolved oxygen", oxidant_body="Coolant",
          i0=2.0e-9, overpotential=0.35,
          tafel_slope=0.12, Q=65e3, n=4.0, n_metal=4.0,
          molar_mass=0.1951,                  # iridium
          D=2.0e-9, boundary_layer=5.0e-5, area=1.2)
    c.use(s, "reliability", "degradation_linked", ["Stack"],
          why="the question is when it has to be replaced",
          failure_rate=2.0e-10, b_corrosion=20.0,
          corrosion_allowance=2.0e-5)

    c.apply_load(s, "current", current_density * 0.16, ["Stack"])
    c.apply_load(s, "mass_flow", 3.0, ["Stack"])
    return s, spec


def main():
    c.banner(8, "PEM electrolyser stack, ten years",
             "current -> heat -> dissolution -> resistance -> cost of hydrogen")
    check = c.Check()
    print()

    print("   j [A/cm2]   T [K]    loss [um]   R ratio    survival   "
          "H2 [t/y] ")
    rows = []
    for j_cm2 in (0.5, 1.0, 1.5, 2.5):
        s, spec = build(current_density=j_cm2 * 1e4)
        r = c.run(s, spec)
        T = c.final(r, "temperature", "Stack")
        loss = c.final(r, "wall_loss", "Stack")
        resistance = c.series(r, "resistance", "Stack")
        survival = c.final(r, "survival", "Stack")
        # Faraday: 2 electrons per H2, 2 g/mol.
        current = j_cm2 * 1e4 * 0.16
        tonnes = current / (2 * 96485.0) * 0.002 * 8760 * 3600 / 1000.0
        rise = (resistance[-1] / resistance[0]) if resistance else 0.0
        rows.append((j_cm2, T, loss, rise, survival, tonnes))
        print("   %7.1f   %6.1f   %9.3f   %6.3f    %7.3f   %7.2f"
              % (j_cm2, T or 0, (loss or 0) * 1e6, rise, survival or 0, tonnes))

    check.that("running harder runs hotter",
               all(a[1] < b[1] for a, b in zip(rows, rows[1:])),
               "%.1f K to %.1f K" % (rows[0][1], rows[-1][1]))
    check.that("running hotter dissolves more catalyst",
               all(a[2] < b[2] for a, b in zip(rows, rows[1:])),
               "%.3f um to %.3f um" % (rows[0][2] * 1e6, rows[-1][2] * 1e6))
    check.that("and the stack that runs hardest is least likely to survive",
               rows[-1][4] < rows[0][4],
               "%.3f against %.3f" % (rows[-1][4], rows[0][4]))
    # The window's top is the stack's own physics: it holds PTFE, the lowest
    # melting of its parts, and a running stack at PTFE's melting point would
    # be no stack. The library's measured value, not a number read off a run
    # (stage 7b, M0b; Gate's ruling). Until M0b the window's top was 420 K,
    # read off runs that took the coolant as endless - the stated 3 kg/s was
    # no load then, so the coolant held the stack at its inlet temperature.
    ptfe = c.g4molecule.Mixture([(c.g4molecule.lookup("PTFE"), 1.0)])
    melting = ptfe.property("melting_point", 300.0)
    print()
    print("   hardest duty, %.1f A/cm2, with the stated 3 kg/s coolant flow: %.1f K"
          % (rows[-1][0], rows[-1][1]))
    print("   the window's top: PTFE's melting point, %.0f K (%s, %s); before"
          % (melting.value, melting.tier, melting.source))
    print("   M0b it was 420 K, read off runs whose coolant was taken as endless")
    check.value("hottest stack", rows[-1][1], "K", low=333.0, high=float(melting.value))
    check.value("coating lost at the hardest duty", rows[-1][2], "m",
                low=1e-7, high=5e-4)

    print()
    print("   That is the whole trade in four lines: 2.5 A/cm2 makes five times")
    print("   the hydrogen of 0.5 and is %.2f times as likely to have failed by"
          % ((1 - rows[-1][4]) / max(1 - rows[0][4], 1e-9)))
    print("   year ten. Which of those wins is an economic question, and the")
    print("   model's job was to make the two numbers commensurable.")

    print()
    print("   Missing, and it matters: there is no membrane here. Thinning,")
    print("   gas crossover and the efficiency loss that follows are the other")
    print("   half of a real degradation model, and the electrochemistry is a")
    print("   Tafel line with no passivation - a real catalyst layer sits far")
    print("   below it until it does not.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
