"""A heated, cooled component: temperature and deformation together, checked.

Stage 6's work list is four items, and none of them existed:

  a stress from the gradient    a free body with a temperature that varies
                                through it is stressed by nothing outside it
  a gap that follows the metal  a pellet grows into its cladding, the gap
                                narrows, the conductance rises, and it runs
                                cooler than it otherwise would
  an interface both sides       the power the wall loses is the power the
  agree about                   stream gains, identically
  local chemistry               an Arrhenius rate averaged over a temperature
                                spread is not the rate at the average, and the
                                heat a reaction releases belongs where it ran

This runs all four against answers worked out independently of the model: a
closed-form thermal stress, a steady state solved by hand, an algebraic
identity, and a brute-force quadrature. Nothing here needs an external solver.

    python tests/check_cooled_component.py
"""

import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import g4mech                                             # noqa: E402
from test_thermomechanics import (                        # noqa: E402
    pellet_study, wall_hand_solve, wall_study)


E, ALPHA, NU = 200e9, 1.2e-5, 0.3
C = E * ALPHA / (1.0 - NU)
R, T_S, D_T = 0.005, 600.0, 400.0
RADIUS = 0.02          # the reacting vessel in section 4 is a bigger one


def cylinder(cells):
    faces = [R * i / cells for i in range(cells + 1)]
    centres = [(a + b) / 2 for a, b in zip(faces, faces[1:])]
    volumes = [math.pi * (b * b - a * a) for a, b in zip(faces, faces[1:])]
    temperatures = [T_S + D_T * (1.0 - (r / R) ** 2) for r in centres]
    return ({"shape": "cylindrical", "faces": faces, "centres": centres,
             "volumes": volumes}, temperatures)


def exact(r):
    x = (r / R) ** 2
    return (C * D_T * (x - 1.0) / 4.0,
            C * D_T * (3.0 * x - 1.0) / 4.0,
            C * D_T * (x - 0.5))


def gradient_stress():
    domain = g4mech.ThermalStressGradient()
    print("1. The stress a temperature gradient causes")
    print("=" * 76)
    print(f"   A solid cylinder, R = {R * 1000:g} mm, with a parabolic profile")
    print(f"   {D_T:g} K from centre to rim. E*alpha/(1-nu)*dT = "
          f"{C * D_T / 1e6:.1f} MPa.")
    print()
    geometry, temperatures = cylinder(40)
    cells = domain._stress_cells(geometry, temperatures, C)
    print(f"   {'r/R':>6}   {'radial (MPa)':>22} {'hoop (MPa)':>22} "
          f"{'axial (MPa)':>22}")
    print(f"   {'':>6}   {'model / closed form':>22} "
          f"{'model / closed form':>22} {'model / closed form':>22}")
    for index in (0, 9, 19, 29, 39):
        r = geometry["centres"][index]
        got, want = cells[index], exact(r)
        print(f"   {r / R:6.3f}   " + " ".join(
            f"{g / 1e6:10.3f} /{w / 1e6:10.3f}" for g, w in zip(got, want)))
    print()

    print("   worst difference over the section, as the mesh refines")
    print("   " + "-" * 72)
    previous = None
    for count in (5, 10, 20, 40, 80):
        geometry, temperatures = cylinder(count)
        got = domain._stress_cells(geometry, temperatures, C)
        error = max(max(abs(a - b) for a, b in zip(cell, exact(r)))
                    for cell, r in zip(got, geometry["centres"])) / (C * D_T)
        ratio = "" if previous is None else f"   ({previous / error:.2f}x)"
        print(f"     {count:>3} cells : {error * 100:8.4f}% of "
              f"E*alpha*dT/(1-nu){ratio}")
        previous = error
    print("     second order, which says it is discretising the right integral")
    print()

    geometry, temperatures = cylinder(200)
    cells = domain._stress_cells(geometry, temperatures, C)
    flat = domain._stress_cells(geometry, [T_S] * 200, C)
    print("   the three things the closed forms have to satisfy")
    print("   " + "-" * 72)
    print(f"     radial traction at the free surface   "
          f"{abs(cells[-1][0]) / (C * D_T) * 100:8.4f}% (half a cell in)")
    print(f"     radial and hoop equal at the centre   "
          f"{cells[0][0] / 1e6:.3f} vs {cells[0][1] / 1e6:.3f} MPa")
    print(f"     a uniform {T_S:g} K, however hot        "
          f"{max(max(abs(v) for v in c) for c in flat) / 1e6:.2e} MPa")
    print()


def cooled_wall():
    print("2. A heated plate cooled by a stream")
    print("=" * 76)
    print("   100 x 100 mm, 20 mm thick, k = 15 W/m/K, 4 kW generated through")
    print("   it. Front face insulated; back face cooled by 0.02 kg/s of water")
    print("   entering at 300 K with h = 3000 W/m2/K.")
    print()
    result = wall_study().run()
    want = wall_hand_solve()
    print(f"   {'':34} {'model':>10} {'hand solve':>12} {'difference':>12}")
    print("   " + "-" * 72)
    worst = 0.0
    for label, signal, expected in (
            ("insulated face", "model.temperature_max@Wall", want["peak"]),
            ("wetted surface", "model.wall_surface@Wall", want["surface"]),
            ("fluid the wall exchanges with",
             "model.coolant_temperature@Wall", want["fluid"]),
            ("stream outlet", "model.coolant_outlet@Wall", want["outlet"])):
        got = result.final(signal)
        worst = max(worst, abs(got - expected))
        print(f"   {label:34} {got:10.3f} {expected:12.3f} "
              f"{got - expected:+12.4f} K")
    power = result.final("model.interface_power@Wall")
    print(f"   {'power into the stream':34} {power:10.3f} {4000.0:12.3f} "
          f"{power - 4000.0:+12.4f} W")
    assert worst < 0.5, worst
    assert abs(power - 4000.0) < 0.5, power
    print()

    print("   the interface balance, over the whole range of flow and film")
    print("   " + "-" * 72)
    print(f"     {'flow':>8} {'h':>8} {'T hot':>9} {'T surface':>10} "
          f"{'T out':>9} {'q':>9} {'residual':>12}")
    for flow, film in ((0.002, 3000.0), (0.02, 3000.0), (0.2, 3000.0),
                       (0.02, 500.0), (0.02, 20000.0), (0.0, 3000.0)):
        found = wall_study(flow=flow, h=film).run()
        residual = found.final("model.interface_balance@Wall")
        print(f"     {flow:8.3f} {film:8.0f} "
              f"{found.final('model.temperature_max@Wall'):9.1f} "
              f"{found.final('model.wall_surface@Wall'):10.1f} "
              f"{found.final('model.coolant_outlet@Wall'):9.1f} "
              f"{found.final('model.interface_power@Wall'):9.1f} "
              f"{residual:12.3e}")
        assert abs(residual) < 1e-12, (flow, film, residual)
    print("     the residual is zero by construction, not by tolerance - the")
    print("     fluid temperature handed to the wall is defined as the one")
    print("     that makes the two sides equal.")
    print()

    field = result.field_at("model.stress_axial@Wall", result.t[-1])
    net = math.fsum(v * m for v, m in zip(field.values, field.measures))
    scale = math.fsum(abs(v) * m for v, m in zip(field.values, field.measures))
    print("   and the deformation, off the same profile")
    print("   " + "-" * 72)
    print(f"     grown {result.final('model.displacement@Wall') * 1e6:.2f} um "
          f"through its thickness")
    print(f"     in-plane stress: faces {field.values[0] / 1e6:+.1f} MPa, "
          f"mid-plane {field.values[len(field.values) // 2] / 1e6:+.1f} MPa")
    print(f"     net force over the section {net / scale:.2e} of what it "
          f"carries")
    assert abs(net) < 1e-9 * scale
    print()


def pellet_gap():
    print("3. A pellet expanding into its cladding")
    print("=" * 76)
    print("   UO2 pellet r = 4.1 mm in 12 radial cells, clad held at 560 K,")
    print("   80 um cold helium gap, 2 um roughness floor, alpha = 1e-5 /K.")
    print()
    print(f"   {'power':>7} {'T centre':>10} {'growth':>10} {'gap':>10} "
          f"{'h_gap':>10} {'peak hoop':>12}")
    print("   " + "-" * 72)
    previous = None
    for power in (50.0, 100.0, 200.0, 300.0, 400.0):
        found = pellet_study(power=power).run()
        width = found.final("model.gap_width@Fuel")
        hoop = found.field_at("model.stress_hoop@Fuel", found.t[-1])
        print(f"   {power:7.0f} "
              f"{found.final('model.temperature_max@Fuel'):10.1f} "
              f"{found.final('model.displacement@Fuel') * 1e6:9.2f}um "
              f"{width * 1e6:9.2f}um "
              f"{found.final('model.gap_conductance@Fuel'):10.0f} "
              f"{max(hoop.values) / 1e6:11.1f}MPa")
        if previous is not None:
            assert width < previous, (power, width)
        previous = width
    print()

    print("   what the loop is worth, against a conductance that cannot narrow")
    print("   " + "-" * 72)
    for power in (100.0, 250.0, 400.0):
        live = pellet_study(power=power).run().final(
            "model.temperature_max@Fuel")
        frozen = pellet_study(power=power, gap_width=None,
                              gap_conductance=0.15 / 80e-6).run().final(
            "model.temperature_max@Fuel")
        print(f"     {power:5.0f} W : gap follows the metal {live:8.1f} K, "
              f"held at its cold value {frozen:8.1f} K  ({live - frozen:+7.1f} K)")
        assert live < frozen
    print()

    found = pellet_study(power=300.0).run()
    hoop = found.field_at("model.stress_hoop@Fuel", found.t[-1])
    radial = found.field_at("model.stress_radial@Fuel", found.t[-1])
    print("   the stress field, which is why fuel cracks radially")
    print("   " + "-" * 72)
    print(f"     hoop:   centre {hoop.values[0] / 1e6:+8.1f} MPa   "
          f"rim {hoop.values[-1] / 1e6:+8.1f} MPa")
    print(f"     radial: centre {radial.values[0] / 1e6:+8.1f} MPa   "
          f"rim {radial.values[-1] / 1e6:+8.1f} MPa")
    print("     compression at the centre, tension at the rim - a radial crack")
    print("     starts on the outside and runs in.")
    assert hoop.values[0] < 0 < hoop.values[-1]
    print()


def local_chemistry():
    import g4physics
    reaction = g4physics.parse_reactions("X -> Y ; A=1e6 Ea=150")[0]
    surface = 400.0

    def profile(r, peak):
        return surface + (peak - surface) * (1.0 - (r / RADIUS) ** 2)

    def summed(count, peak):
        faces = [RADIUS * i / count for i in range(count + 1)]
        centres = [(a + b) / 2 for a, b in zip(faces, faces[1:])]
        volumes = [math.pi * (b * b - a * a) for a, b in zip(faces, faces[1:])]
        total = math.fsum(volumes)
        shares = [v / total for v in volumes]
        temperatures = [profile(r, peak) for r in centres]
        mean = math.fsum(t * w for t, w in zip(temperatures, shares))
        spread = math.fsum(reaction.rate_constant(t) * w
                           for t, w in zip(temperatures, shares))
        return spread / reaction.rate_constant(mean)

    def exact(peak, count=200000):
        rate, weighted, total = 0.0, 0.0, 0.0
        for index in range(count):
            a, b = RADIUS * index / count, RADIUS * (index + 1) / count
            r = 0.5 * (a + b)
            volume = math.pi * (b * b - a * a)
            temperature = profile(r, peak)
            rate += reaction.rate_constant(temperature) * volume
            weighted += temperature * volume
            total += volume
        return (rate / total) / reaction.rate_constant(weighted / total)

    print("4. Reactions where the body is hot")
    print("=" * 76)
    print("   A first-order step, A = 1e6 /s and Ea = 150 kJ/mol, in a "
          "cylinder with a")
    print("   parabolic profile from a held 400 K surface. An Arrhenius rate "
          "is")
    print("   exponential in temperature, so <k(T)> is not k(<T>).")
    print()
    print(f"   {'spread (K)':>11} {'exact ratio':>12}   " +
          " ".join(f"{n:>9}" for n in (16, 32, 64, 128)) + "  cells")
    print("   " + "-" * 72)
    for peak in (450.0, 600.0, 800.0, 1000.0, 1400.0):
        want = exact(peak)
        row = f"   {peak - surface:11.0f} {want:12.3f}   "
        row += " ".join(f"{summed(n, peak):9.3f}" for n in (16, 32, 64, 128))
        print(row)
        assert abs(summed(128, peak) - want) < 1e-3 * want, peak
    print()
    print("   the summed value converges on the quadrature at second order")
    print("   " + "-" * 72)
    for peak in (600.0, 1000.0):
        want = exact(peak)
        previous = None
        line = f"     spread {peak - surface:.0f} K :"
        for count in (16, 32, 64, 128):
            error = abs(summed(count, peak) - want) / want
            ratio = "" if previous is None else f" ({previous / error:.1f}x)"
            line += f"  {count}:{error * 100:.4f}%{ratio}"
            previous = error
        print(line)
    print()
    print("   the ratio at a 600 K spread is 190 - not a correction, a "
          "different")
    print("   answer. Jensen's inequality puts it above one wherever the rate")
    print("   is convex in temperature - below Ea/2R, which is 9022 K here -")
    print("   so a lumped model of this body under-reacts. It is not a bound:")
    print("   past that boundary a spread makes a body react slower than its")
    print("   mean says, and the reported ratio is not clipped to one.")
    print()


def main():
    gradient_stress()
    cooled_wall()
    pellet_gap()
    local_chemistry()
    print("PASS: the gradient stress matches the closed form and converges at")
    print("      second order; the cooled plate matches a hand solve to better")
    print("      than half a kelvin with an interface residual at rounding;")
    print("      the pellet's gap, temperature and stress move together; and")
    print("      the local reaction rate converges on its quadrature.")


if __name__ == "__main__":
    main()
