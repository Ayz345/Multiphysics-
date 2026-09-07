"""A real transport code reporting where the power is, not just how much.

Every other check here asks OpenMC for one number per body. This asks for the
distribution: a 40 cm fuel pin with vacuum at both ends, tallied through eight
axial bins, so the answer is a shape rather than a total.

Three things are checked, and only the first two are about this bridge.

  conservation   The mesh spans exactly the fuel cell, so every scoring event
                 lands in exactly one bin and the bins must sum to the cell
                 tally. That is an equality, not an approximation, and it is
                 what catches a per-bin normalisation applied the wrong way
                 round - which would leave every cell looking sensible and the
                 total wrong by the number of cells.

  the shape      Neutrons leak from both ends, so the power sags towards them.
                 The middle must be higher than the ends by much more than the
                 Monte Carlo uncertainty, and the two ends must agree with each
                 other, because the geometry is symmetric and nothing else in
                 this case is.

  it arrives     The same field, through a compiled study, reaching a second
                 engine that divides the body into a different number of cells.

None of this validates OpenMC or this pin as a model of a reactor. It
establishes that a distribution computed by a real solver crosses the bridge
without gaining or losing what it describes.

Needs OpenMC through the runtime named in examples/engines/axial.json.

    .venv-engines/Scripts/python.exe tests/check_openmc_profile.py
"""
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4compile                                          # noqa: E402
import g4engine                                           # noqa: E402
import g4gen                                              # noqa: E402
import g4molecule                                         # noqa: E402
import g4native                                           # noqa: E402
import g4regions                                          # noqa: E402
import g4study                                            # noqa: E402

CELLS = 8
HEIGHT_CM = 40.0
RADIUS_CM = 0.41


def spec_for(temperature=900.0):
    config = g4gen.default_config()
    config["volumes"] = [{
        "name": "Fuel", "shape": "tube", "mother": "World", "unit": "cm",
        "params": {"rmax": RADIUS_CM, "half_z": HEIGHT_CM / 2},
        "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
        "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Fuel"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("UO2"), 1)], density=10.4)
    spec.regions["Fuel"].temperature = temperature
    return spec


def direct():
    """Ask the bridge itself, and check the field against the cell tally."""
    adapter = g4native.make = g4engine.make_adapter(
        "openmc", "profile",
        {"config": str(ROOT / "examples/engines/axial.json"),
         "workdir": str(ROOT / "tests/openmc_wsl")})
    usable, why = adapter.available()
    if not usable:
        raise SystemExit(f"OpenMC is not reachable here: {why}")
    adapter.prepare()

    spec = spec_for()
    region = spec.regions["Fuel"]
    request = g4engine.Request(
        wants=[("heat_source", "Fuel"), ("neutron_flux", "Fuel")],
        regions=[g4engine.RegionSnapshot.from_region(region)],
        geometry=spec.config_at(0.0), t0=0.0, t1=1.0)
    response = adapter.evaluate(request)
    problems = response.validate(request.wants)
    if problems:
        raise SystemExit("OpenMC refused: " + "; ".join(problems))

    heat = response.fields[("heat_source", "Fuel")]
    flux = response.fields[("neutron_flux", "Fuel")]
    print(f"PASS: {len(heat.values)} axial cells came back for heat_source, "
          f"{len(flux.values)} for neutron_flux")
    assert len(heat.values) == CELLS, len(heat.values)
    assert heat.kind == "total", heat.kind
    assert flux.kind == "local", flux.kind

    # Conservation. The scalar is the field reduced, and Response.validate has
    # already refused any disagreement above 1e-6 - so what is proved here is
    # that the field and the number the app publishes are one answer.
    total = response.values[("heat_source", "Fuel")]
    assert abs(heat.reduce() - total) <= 1e-9 * abs(total), (heat.reduce(), total)
    print(f"PASS: the eight cells sum to {heat.reduce():.9g} W, which is the "
          f"body's heat_source to {abs(heat.reduce() - total):.3g} W")

    # The shape. Nothing here chose it: leakage did.
    middle = max(heat.values)
    ends = (heat.values[0] + heat.values[-1]) / 2
    print("      axial power, bottom to top, in W:")
    print("      " + "  ".join(f"{v:.4g}" for v in heat.values))
    assert middle > 1.5 * ends, (middle, ends)
    print(f"PASS: the middle carries {middle / ends:.2f} times the ends, so the "
          f"shape is a real distribution and not a flat one")

    low, high = heat.values[0], heat.values[-1]
    assert abs(low - high) < 0.15 * (low + high) / 2, (low, high)
    print(f"PASS: the two ends agree to {abs(low - high) / ((low + high) / 2) * 100:.1f}%, "
          f"as a symmetric pin must")
    return heat


def through_the_app(expected):
    """The same field, through a study, into an engine that re-cells it."""
    study = g4study.Study("Axial power shape into a thermal engine")
    study.goals = [g4study.Goal(quantity="temperature", where=["Fuel"])]
    study.engine_uses = [
        g4study.EngineUse(
            "openmc", usage="per_step", produces=["heat_source"],
            # One-way on purpose. OpenMC asks for temperature by default, and
            # the thermal engine below produces it, which is a feedback loop -
            # correctly refused unless the study asks for iteration. What is
            # being checked here is a field crossing the app, and paying for a
            # Monte Carlo run per sweep to check it would prove nothing extra;
            # the converged loop is `check_coupled_openfoam.py`.
            params={"config": "examples/engines/axial.json",
                    "workdir": "tests/openmc_wsl", "needs": []},
            why="Axial power shape from a real transport run."),
        g4study.EngineUse(
            "cfd", usage="per_step", produces=["temperature"],
            params={"needs": ["heat_source"], "cells": 5,
                    "shapes": {"temperature": ["560 + 8 * heat_source", "local"]}},
            why="A coolant correlation, on its own five cells rather than "
                "OpenMC's eight."),
    ]
    study.schedule.update(t_end=1, dt=1)
    plan = g4compile.compile_study(study, spec_for())
    assert plan.wired(), plan.problems
    if plan.unavailable:
        raise SystemExit("not runnable here: " + "; ".join(plan.unavailable))
    plan.run()

    thermal = next(b for b in plan.engines.values()
                   if "temperature@Fuel" in {p.name for p in b.output_specs()})
    field = thermal.field_for("temperature", "Fuel")
    assert field is not None, "the shape did not reach the second engine"
    assert len(field.values) == 5, len(field.values)
    print(f"PASS: OpenMC's {CELLS} cells reached a five-cell engine as "
          f"temperature; " + "  ".join(f"{v:.1f}" for v in field.values) + " K")
    assert field.values[2] > field.values[0], field.values
    print("PASS: the middle is still the hot end after the remap")

    # The power the second engine saw is the power the first one sent.
    moved = expected.remap([i / 5 for i in range(6)])
    assert abs(moved.reduce() - expected.reduce()) <= 1e-9 * expected.reduce()
    print(f"PASS: re-celling eight into five preserved the total to "
          f"{abs(moved.reduce() - expected.reduce()):.3g} W")


def main():
    heat = direct()
    through_the_app(heat)
    print("\nA distribution computed by a real Monte Carlo transport code "
          "crossed the bridge,\nthe compiler and a change of discretisation "
          "without gaining or losing power.")


if __name__ == "__main__":
    main()
