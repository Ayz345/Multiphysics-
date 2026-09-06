"""
18. A reentry heat shield, and how it survives by leaving.

An ablator is the only structure that works by destroying itself. The incoming
heat goes into turning material into gas rather than into temperature, so the
surface sits near a plateau while the structure behind it stays cold - and the
mass that leaves thickens the boundary layer and reduces the heating that
caused it, which is why an ablator beats the same mass of heat sink.

The whole thing is one feedback loop: heating drives recession, recession
blocks heating, and the surface temperature sets both through re-radiation. It
cannot be worked out in pieces.

The trajectory is a heat flux that rises, peaks and falls, which is what the
schedule shapes are for.
"""

import common as c


def build(peak_flux=4.5e6, thickness_mm=45.0, ablate_at=1800.0,
          insulator_mm=20.0):
    """`peak_flux` in W/m2 at the stagnation point.

    Two layers, because one is not a heat shield. The ablator takes the heat
    and leaves; the insulator behind it is what keeps the structure cool, and
    a single lumped shield conducts straight through into the aluminium - the
    first version of this file did exactly that and cooked the structure at
    every thickness.
    """
    half = 0.05 * thickness_mm              # mm -> cm half-thickness
    insulator_half = 0.05 * insulator_mm
    spec = c.system([
        c.box("TPS", (40.0, 40.0, half), pos=(0, 0, 0.0),
              material="G4_GRAPHITE", color="0.25 0.2 0.2 0.9"),
        c.box("Insulator", (40.0, 40.0, insulator_half),
              pos=(0, 0, half + insulator_half),
              material="G4_SILICON_DIOXIDE", color="0.85 0.8 0.7 0.7"),
        c.box("Structure", (40.0, 40.0, 0.5),
              pos=(0, 0, half + 2 * insulator_half + 0.5),
              material="G4_Al", color="0.7 0.7 0.75 0.7"),
    ], world_half=120.0)

    c.fill(spec, "TPS", mixture=c.mixture({
        "Graphite": 0.72, "Silica": 0.18, "Epoxy": 0.10}),
        temperature=290.0, chemistry=False)
    # A silica felt: the point of it is that it conducts a hundred times worse
    # than the ablator in front of it.
    c.fill(spec, "Insulator", mixture=c.mixture({"Silica": 1.0}),
           temperature=290.0, chemistry=False)
    c.fill(spec, "Structure", "Aluminium 6061", temperature=290.0,
           chemistry=False)

    area = 0.64                     # m2 of front face
    s = c.study("Reentry", kind="transient", t_end=240.0, dt=1.0)
    s.schedule["rtol"] = 1e-5

    c.goal(s, "How hot does the surface get?", "temperature", ["TPS"])
    c.goal(s, "How much shield is left?", "remaining_thickness", ["TPS"])
    c.goal(s, "Does the structure behind it stay cool?", "temperature",
           ["Structure"], against="melt_generic")

    c.use(s, "heat", "lumped", why="the heat has to go somewhere")
    # The trajectory: aeroheating rises for a minute, holds through peak
    # heating, then falls away. A table, because a trajectory is a table.
    c.use(s, "heat_load", "profile", ["TPS"],
          why="reentry heating is a trajectory, not a constant",
          shape="table", points=[(0.0, 0.02 * peak_flux * area),
                                 (40.0, 0.35 * peak_flux * area),
                                 (70.0, 1.00 * peak_flux * area),
                                 (110.0, 0.85 * peak_flux * area),
                                 (160.0, 0.20 * peak_flux * area),
                                 (240.0, 0.02 * peak_flux * area)])
    c.use(s, "ablation", "surface_energy_balance", ["TPS"],
          why="the shield survives by leaving, and that is a heat sink",
          ablation_temperature=ablate_at, heat_of_ablation=2.4e7,
          emissivity=0.85, area=area, thickness=thickness_mm * 1e-3,
          blowing_coefficient=0.35)
    c.use(s, "radiative_exchange", "gray_ambient", ["TPS"],
          why="a surface at 2000 K radiates most of what arrives",
          ambient_temperature=250.0, mode="radiation", area=area,
          emissivity=0.85)
    return s, spec


def main():
    c.banner(18, "Reentry heat shield",
             "aeroheating, ablation and the structure behind it")
    check = c.Check()
    print()

    s, spec = build()
    result = c.run(s, spec)
    c.show(result)
    print()

    clock = c.times(result)
    surface = c.series(result, "temperature", "TPS")
    back = c.series(result, "temperature", "Structure")
    left = c.series(result, "remaining_thickness", "TPS")
    recession = c.series(result, "recession_rate", "TPS")
    flux = c.series(result, "heat_source", "TPS")

    if surface:
        hottest = max(range(len(surface)), key=lambda i: surface[i])
        print("   surface peaks at %.0f K, %.0f s in" %
              (surface[hottest], clock[hottest]))
    if flux:
        peak_flux_at = max(range(len(flux)), key=lambda i: flux[i])
        print("   heating peaks at %.1f MW/m2, %.0f s in"
              % (max(flux) / 0.64 / 1e6, clock[peak_flux_at]))
    if left:
        print("   shield %.1f mm -> %.1f mm  (%.1f mm receded)"
              % (left[0] * 1e3, left[-1] * 1e3, (left[0] - left[-1]) * 1e3))
    if back:
        print("   structure behind it reaches %.0f K" % max(back))

    check.value("peak surface temperature", max(surface) if surface else None,
                "K", low=1500.0, high=4000.0)
    check.value("shield left at the end", left[-1] if left else None, "m",
                low=0.0)
    check.that("some of the shield is gone", left and left[-1] < left[0],
               "%.1f mm receded" % ((left[0] - left[-1]) * 1e3))
    check.that("but not all of it", left and left[-1] > 0.0,
               "%.1f mm remaining" % (left[-1] * 1e3))
    check.that("the structure stays well below aluminium's melting point",
               back and max(back) < 850.0, "%.0f K" % (max(back) if back else 0))
    if recession:
        check.that("recession follows the heating rather than the clock",
                   recession[-1] < 0.05 * max(recession),
                   "%.2e m/s at peak, %.2e at the end"
                   % (max(recession), recession[-1]))

    print()
    print("   Sizing the shield:")
    for thickness in (15.0, 25.0, 45.0, 70.0):
        s, spec = build(thickness_mm=thickness)
        r = c.run(s, spec)
        remaining = c.final(r, "remaining_thickness", "TPS") or 0.0
        hot_back = c.peak(r, "temperature", "Structure") or 0.0
        print("      %4.1f mm ablator ->  %5.1f mm left, structure %4.0f K   %s"
              % (thickness, remaining * 1e3, hot_back,
                 "BURNED THROUGH" if remaining <= 1e-6 else
                 "structure too hot" if hot_back > 450.0 else "survives"))

    print()
    print("   Note what the insulator is doing. The ablator sits near 1950 K")
    print("   the whole way through peak heating; the aluminium behind two")
    print("   centimetres of silica reaches %.0f K. Take the insulator out and"
          % (max(back) if back else 0))
    print("   the structure cooks at every ablator thickness, because a lumped")
    print("   ablator conducts as well as it insulates.")
    print()
    print("   Two things a real TPS analysis has that this does not. There is")
    print("   still no in-depth gradient *within* a layer: a lumped body cannot")
    print("   have a char front, and the char front is where a real ablator")
    print("   does much of its work. And the heat of")
    print("   ablation is one number standing for pyrolysis, charring, surface")
    print("   oxidation and spallation together; it is a fit to arc-jet tests,")
    print("   not a property, and it is where the uncertainty lives.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
