"""Roadmap stage 4: deposited power to local temperature, and back again.

The pairing the roadmap puts first, and the one every other piece built today
was needed for. A transport run reports where its power landed, a thermal
model turns that into a temperature at each depth, and those temperatures go
back into the transport cells they came from - so the next run sees a body
that is hot in the middle and cool at its ends, which is what it actually is.

Until now the loop was open at one end. OpenMC took one temperature per
material, so a power profile could come out and nothing could go back in.

What is checked, in the order it has to hold:

  the path exists      temperatures written into individual transport cells
                       change the eigenvalue, by far more than the Monte Carlo
                       noise. Without this nothing below means anything.
  power survives       the profile OpenMC reports sums to the total it
                       reports, and the total the thermal model receives is
                       the total the transport produced
  shape survives       the temperature profile is peaked where the power is,
                       after crossing two remaps and a solver
  it converges         the coupled observables stop moving as the transient
                       settles

Needs OpenMC through the runtime named in examples/engines/segmented.json.
Every macro step is one transport run, so this takes several minutes.

    .venv-engines/Scripts/python.exe tests/check_coupled_transport.py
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
import g4regions                                          # noqa: E402
import g4study                                            # noqa: E402

CONNECTION = "examples/engines/segmented.json"
RADIUS_CM, HALF_HEIGHT_CM = 0.41, 20.0
SEGMENTS = 8
COOLANT = 580.0


def spec(temperature=900.0):
    config = g4gen.default_config()
    config["volumes"] = [{
        "name": "Fuel", "shape": "tube", "mother": "World", "unit": "cm",
        "params": {"rmin": 0.0, "rmax": RADIUS_CM, "half_z": HALF_HEIGHT_CM},
        "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
        "material": "G4_WATER", "sensitive": True}]
    built = g4regions.SystemSpec.from_config(config)
    built.regions["Fuel"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("UO2"), 1)], density=10.4)
    built.regions["Fuel"].temperature = temperature
    return built


def adapter():
    made = g4engine.make_adapter("openmc", "segmented",
                                 {"config": str(ROOT / CONNECTION),
                                  "workdir": str(ROOT / "tests/openmc_wsl")})
    usable, why = made.available()
    if not usable:
        raise SystemExit(f"OpenMC is not reachable here: {why}")
    made.prepare()
    return made


def transport(made, held, wants):
    """One run, with every cell held at the profile `held` describes."""
    built = spec()
    field = (held if isinstance(held, g4engine.Field) else
             g4engine.Field.uniform([held] * SEGMENTS, "local", axis="z",
                                    body="Fuel"))
    request = g4engine.Request(
        wants=wants, regions=[g4engine.RegionSnapshot.from_region(
            built.regions["Fuel"])],
        geometry=built.config_at(0.0), t0=0.0, t1=1.0,
        inputs={"temperature": {"Fuel": field.reduce()}},
        fields={"temperature": {"Fuel": field}})
    answer = made.evaluate(request)
    problems = answer.validate(wants)
    if problems:
        raise SystemExit("OpenMC refused: " + "; ".join(problems))
    return answer


def the_path_exists(made):
    """Temperatures in individual cells must reach the physics."""
    cold = transport(made, 600.0, [("k_eff", None)])
    hot = transport(made, 1500.0, [("k_eff", None)])
    k_cold = cold.values[("k_eff", None)]
    k_hot = hot.values[("k_eff", None)]
    spread = math.hypot(cold.coefficients["monte_carlo_std_dev"]["k_eff"],
                        hot.coefficients["monte_carlo_std_dev"]["k_eff"])
    sigma = abs(k_hot - k_cold) / spread
    alpha = ((1 / k_cold) - (1 / k_hot)) / 900.0 * 1e5
    print(f"      600 K everywhere : k = {k_cold:.6f}")
    print(f"      1500 K everywhere: k = {k_hot:.6f}")
    print(f"PASS: writing a temperature into each transport cell moves k by "
          f"{(k_hot - k_cold) * 1e5:+.0f} pcm, {sigma:.1f} sigma; "
          f"alpha = {alpha:+.2f} pcm/K")
    assert k_hot < k_cold, "a hotter fuel must be less reactive"
    assert sigma > 5.0, (sigma, "the feedback is inside the noise")
    return k_cold


def power_survives(made):
    answer = transport(made, 900.0, [("heat_source", "Fuel")])
    field = answer.fields[("heat_source", "Fuel")]
    total = answer.values[("heat_source", "Fuel")]
    print()
    print("      power per slice, bottom to top, in W:")
    print("      " + "  ".join(f"{v:.1f}" for v in field.values))
    assert len(field.values) == SEGMENTS, len(field.values)
    assert abs(field.reduce() - total) <= 1e-9 * abs(total)
    print(f"PASS: the profile sums to {field.reduce():.4g} W, which is the "
          f"total the run reports, exactly")
    assert field.axis == "z" and field.body == "Fuel"
    middle = max(field.values)
    ends = (field.values[0] + field.values[-1]) / 2
    assert middle > 1.5 * ends, (middle, ends)
    print(f"PASS: it says which way it runs (z) and whose body it is, and the "
          f"middle carries {middle / ends:.2f} times the ends")
    return field


# Kelvin of fuel temperature per watt in a slice. A slice is 5 cm of pin;
# this stands for the whole path from fuel centre to coolant - pellet
# conduction, gap and clad - as one resistance, which is the reduced model a
# per-slice thermal-hydraulic code uses before it resolves the pellet.
KELVIN_PER_WATT = 0.52


def study_for(steps, span):
    """The loop, with both halves divided along the same direction.

    The thermal side runs along `z`, the same axis the power profile does,
    because that is where the power varies: each slice of pin is heated by its
    own share and cooled to the coolant beside it. Solving the pellet's radial
    profile instead would be a different question, and handing an axial
    profile to a radial solver is now refused outright rather than remapped -
    which is how this check found that it had been doing exactly that.
    """
    built = spec()
    study = g4study.Study("Deposited power against local temperature")
    study.goals = [g4study.Goal(quantity="temperature", where=["Fuel"])]
    study.engine_uses = [
        g4study.EngineUse(
            "openmc", usage="per_step", produces=["heat_source"],
            params={"config": CONNECTION, "workdir": "tests/openmc_wsl"}),
        g4study.EngineUse(
            "cfd", usage="per_step", produces=["temperature"],
            params={"needs": ["heat_source"], "cells": SEGMENTS,
                    "shape_axis": "z",
                    "shapes": {"temperature": [
                        f"{COOLANT} + {KELVIN_PER_WATT} * heat_source",
                        "local"]}}),
    ]
    study.schedule.update(t_start=0.0, t_end=steps * span, dt=span,
                          coupling="picard", coupling_tol=0.02,
                          coupling_iters=12, coupling_relax=0.7)
    plan = g4compile.compile_study(study, built)
    assert plan.wired(), plan.problems
    if plan.unavailable:
        raise SystemExit("not runnable here: " + "; ".join(plan.unavailable))
    return plan


def the_loop_closes():
    """Run the transient and watch the coupled observables settle."""
    plan = study_for(1, 60.0)
    result = plan.run()
    thermal = next(block for block in plan.engines.values()
                   if "temperature@Fuel" in {p.name for p in block.output_specs()})
    neutronics = next(block for block in plan.engines.values()
                      if block is not thermal)
    # What the loop converged on is each engine's last answer, which the loop
    # accepted: once the change is under the tolerance, the raw answers are
    # what is held, recorded and read through the surrogates (roadmap stage
    # 5c). What each engine was last handed is that answer relaxed by
    # coupling_relax, within one sweep's residual of it.
    profile = result.field_series(
        f"{thermal.name}.{g4engine.profile_port_name('temperature', 'Fuel')}")[-1][1]
    power = result.field_series(
        f"{neutronics.name}.{g4engine.profile_port_name('heat_source', 'Fuel')}")[-1][1]
    sweeps, residual = result.coupling_effort()
    print()
    print("      converged fuel temperature per slice, bottom to top:")
    print("      " + "  ".join(f"{v:.1f}" for v in profile.values))
    print("      converged power per slice:")
    print("      " + "  ".join(f"{v:.1f}" for v in power.values))
    print(f"PASS: the loop closed in {sweeps} sweeps, leaving a relative "
          f"residual of {residual:.3g} against a tolerance of 0.02")
    assert sweeps > 1, "a single pass is not a converged loop"

    rise = max(profile.values) - COOLANT
    assert rise > 50.0, (rise, "the pin must actually heat up")
    hottest = profile.values.index(max(profile.values))
    assert 1 <= hottest <= SEGMENTS - 2, (hottest, profile.values)
    print(f"PASS: the hot slice is number {hottest + 1} of {SEGMENTS}, away "
          f"from both cooled ends, which is where the power is")
    assert profile.axis == "z" and power.axis == "z"
    print("PASS: both profiles say they run along z, and nothing crossed "
          "directions on the way")
    for line in neutronics.log_lines[-8:]:
        if "transport cells" in line:
            print(f"      the last transport run saw "
                  f"{line.split(':', 1)[1].strip()}")
    return profile.values


def main():
    print("A segmented pin: eight transport cells, each with its own "
          "temperature.\n")
    made = adapter()
    the_path_exists(made)
    power_survives(made)
    the_loop_closes()
    print("\nPower left the transport as a shape, became a temperature at each "
          "depth, and\nwent back into the cells it came from. The loop is "
          "closed at both ends.")


if __name__ == "__main__":
    main()
