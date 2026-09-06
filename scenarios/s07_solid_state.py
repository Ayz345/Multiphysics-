"""
7. A solid-state cell, and the dendrite that decides whether it works.

Plating lithium onto an anode is corrosion run backwards, and it obeys the same
two-resistance law: an activation branch that says how fast the interface wants
to react, and a limiting branch that says how fast ions can arrive. Which one
is in charge decides the shape of what grows. Under activation control the
deposit is even; under transport control it grows fastest wherever it is
already thickest, and that is a dendrite.

The mechanical half is what makes it a solid-state problem rather than a liquid
one. A dendrite pushing into a ceramic electrolyte raises a stress, and the
electrolyte either resists it or cracks - so the question is a race between a
current density and a fracture toughness.
"""

import common as c


def build(current_density=5.0):
    """`current_density` in A/m2 at the plating interface."""
    spec = c.system([
        c.box("Anode", (2.0, 2.0, 0.002), pos=(0, 0, -0.052),
              material="G4_Li", color="0.8 0.8 0.9 0.8"),
        c.box("Electrolyte", (2.0, 2.0, 0.005), pos=(0, 0, -0.045),
              material="G4_CERIC_SULFATE", color="0.6 0.7 0.8 0.5"),
        c.box("Cathode", (2.0, 2.0, 0.005), pos=(0, 0, -0.035),
              material="G4_LITHIUM_OXIDE", color="0.4 0.3 0.5 0.8"),
    ], world_half=10.0)

    c.fill(spec, "Anode", "Lithium fluoride" if False else "Copper",
           temperature=298.15, chemistry=False)
    # A ceramic electrolyte, with the mobile species in it so the plating has
    # something to deplete.
    c.fill(spec, "Electrolyte", mixture=c.mixture({
        "Zirconia": 0.92, "Lithium": 0.08}), temperature=298.15)
    c.fill(spec, "Cathode", mixture=c.mixture({
        "Lithium": 0.1, "Alumina": 0.9}), temperature=298.15)

    hours = 3600.0
    s = c.study("Solid-state plating", kind="transient",
                t_end=200.0 * hours, dt=600.0)
    s.schedule["rtol"] = 1e-5

    c.goal(s, "How fast does lithium plate onto the anode?", "wall_loss",
           ["Anode"])
    c.goal(s, "What stress does that put into the electrolyte?", "stress_vm",
           ["Electrolyte"])
    c.goal(s, "Does the electrolyte crack?", "toughness_margin",
           ["Electrolyte"], against="crack_unstable")

    c.use(s, "heat", "lumped", why="plating is not isothermal")
    c.use(s, "corrosion", "electrochemical", ["Anode"],
          why="deposition is dissolution with the sign reversed",
          plating=True, oxidant="Lithium", oxidant_body="Electrolyte",
          i0=1.0e-2, overpotential=0.08, tafel_slope=0.10, Q=35e3,
          n=1.0, n_metal=1.0, molar_mass=6.94e-3,
          # The transport-limited branch. `boundary_layer` is the diffusion
          # length in the solid electrolyte, which is what makes this a
          # solid-state problem: it is microns, not the hundred microns of a
          # stirred liquid.
          D=1.0e-13, boundary_layer=2.0e-6, area=1.6e-3)
    c.use(s, "thermal_stress", "constrained_1d", ["Electrolyte"],
          why="the deposit pushes into a ceramic that will not move",
          stress_free_temperature=298.15, constraint=1.0, biaxial=True,
          section_area=1.6e-3)
    c.use(s, "crack_growth", "paris", ["Electrolyte"],
          why="a ceramic fails from a flaw, not by yielding",
          a0=2.0e-6, Y=1.12, C=1e-11, m=8.0, dK_threshold=1e5,
          cycles_per_second=1.0 / 3600.0,      # one charge cycle an hour
          fracture_toughness=1.0e6,            # about 1 MPa.m^0.5 for a garnet
          max_length=5e-5)

    # The stack pressure a solid-state cell is held at, plus the wedging stress
    # the deposit adds. Both act on the electrolyte.
    c.apply_load(s, "applied_stress", 5.0e6, ["Electrolyte"])
    c.apply_load(s, "current", current_density * 1.6e-3, ["Anode"])
    return s, spec


def main():
    c.banner(7, "Solid-state battery, plating and fracture",
             "which branch controls the deposit, and whether the ceramic holds")
    check = c.Check()
    print()

    print("   Current density   plated in 200 h   current density at the "
          "interface")
    rates = []
    for j in (0.5, 2.0, 5.0, 20.0, 100.0):
        s, spec = build(current_density=j)
        r = c.run(s, spec)
        plated = c.final(r, "wall_loss", "Anode")
        actual = c.final(r, "current_density", "Anode")
        rates.append((j, plated, actual))
        print("   %6.1f A/m2        %10.5f um        %10.4f A/m2"
              % (j, -(plated or 0) * 1e6, actual or 0))

    # Plating is a negative wall loss - metal arriving rather than leaving.
    plated = [-(p or 0) for _j, p, _a in rates]
    check.that("lithium plates rather than dissolves", all(v > 0 for v in plated),
               "%.3g um at the lowest rate" % (plated[0] * 1e6))
    limits = [abs(a or 0) for _j, _p, a in rates]
    check.that("the interface current saturates at the transport limit",
               abs(limits[-1] - limits[-2]) < 0.05 * max(limits),
               "%.4f then %.4f A/m2" % (limits[-2], limits[-1]))
    print()
    print("   The plating current stops responding to the applied current: "
          "above")
    print("   about %.2f A/m2 the deposit is limited by how fast lithium can "
          "reach" % max(limits))
    print("   the interface, not by how hard it is pushed. That is the "
          "transport-")
    print("   controlled regime, and it is the one that grows dendrites.")

    print()
    s, spec = build(current_density=20.0)
    result = c.run(s, spec)
    stress = c.peak(result, "stress_vm", "Electrolyte")
    crack = c.final(result, "crack_length", "Electrolyte")
    margin = c.trough(result, "toughness_margin", "Electrolyte")
    k = c.peak(result, "stress_intensity", "Electrolyte")
    check.value("stress in the electrolyte", stress, "Pa", low=1e5, high=1e9)
    check.value("crack after 200 hours", crack, "m", low=2e-6)
    check.value("stress intensity", k, "Pa.m0.5", low=0.0)
    check.value("margin to the toughness", margin, "", low=0.0)
    print("   at 20 A/m2: stress %.2f MPa, flaw %.2f um, K %.3f MPa.m^0.5, "
          "margin %.2f" % ((stress or 0) / 1e6, (crack or 0) * 1e6,
                           (k or 0) / 1e6, margin or 0))
    # The flaw does not grow, and that is the answer rather than a failure to
    # produce one: 5 MPa on a 2 um flaw gives 14 kPa.m^0.5, two orders below
    # the threshold. What the model can then say is how hard the deposit would
    # have to push, which is the number a designer wants.
    import math
    critical = 1.0e6 / (1.12 * math.sqrt(math.pi * 2.0e-6))
    print("   the flaw is stable here: it would take %.0f MPa of wedging stress"
          % (critical / 1e6))
    print("   to run a 2 um flaw in a 1 MPa.m^0.5 electrolyte.")
    check.that("the flaw is stable under the stack load alone",
               abs((crack or 0) - 2.0e-6) < 1e-9 and (margin or 0) > 1.0,
               "K/K_IC = %.3f" % (1.0 / max(margin or 1e9, 1e-9)))

    print()
    print("   The honest limits. Nothing here has a shape: a dendrite is a")
    print("   morphological instability and this model has one lumped")
    print("   thickness, so it can tell you the deposit is transport-limited -")
    print("   the condition dendrites need - and cannot tell you that one grew.")
    print("   The stress is also a stand-in: the wedging pressure of a real")
    print("   deposit in a crack tip is not the same as a uniform stack load.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
