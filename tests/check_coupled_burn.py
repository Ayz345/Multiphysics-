"""
A pin that burns at the power the study is running at, rather than a constant.

    .venv-engines/Scripts/python.exe tests/check_coupled_burn.py

Stage 8's second pairing, and the stage notes' own words for what was missing:
depletion "power/source settings also need an explicit connection to the
evolving coupled study, rather than remaining connection constants." A burn
stated its power in the engine's configuration file. That is right for a study
at constant power and wrong for everything else - a load-follow, a startup,
a transient whose power the thermal model or a control rod is deciding. A
depletion burning at a constant while the heat balance beside it runs at a
different power is two answers about how much fuel was fissioned, and the
inventory it hands the next transport is the wrong one without anything
saying so.

`power_from` on the connection names a quantity the study is running at, and
the burn follows it step by step through `carry_state`. The claim this file
checks is then a strong one and it does not depend on the shape of the power
history at all:

    uranium-235 destroyed  is proportional to  the integral of P dt

however the power got there. Three studies burn the same pin for three days:
at a constant power, at twice it, and following a load schedule that runs at
twice for two days and then shuts down. Their destroyed atoms per joule have to
be the same number - and the load-follow's has to be the number for *its*
energy, which a stated constant could not have produced whatever it was set to.

Each is also held against the first-principles balance the burnup check
already uses: every joule came from a fission and every fission consumed an
atom, so the U-235 destroyed has to sit a little above the fissions the energy
requires - capture takes the rest.

Every number is measured step by step against the solver's *own* count at the
step boundary. The first version subtracted from a starting count worked out by
arithmetic - the pin's mass and enrichment - and got a 9% spread in atoms per
joule between cases. One constant offset explained all three to four figures:
the arithmetic count is 0.051% below OpenMC's, which is nothing against the
fuel and a sixth of a three-day burn. Subtracting from a number the solver did
not use made its answer look power-dependent when it was not.

Two defects were found getting this far, and they were real ones. A carried
burn had never survived its second step with a transport: the fuel after one
step holds every fission product the chain made - about a thousand nuclides -
and the transport library on this machine has data for five, so the second
transport stopped on hydrogen-2. OpenMC's own depletion leaves chain-only
nuclides out of its transport; the app wrote them into `model.xml`, which OpenMC
reads in preference to its own filtered files. The same was true of any
transport building its material from a burned inventory in the shared registry.
Both now keep to OpenMC's rule through `g4native.transportable`.

Needs OpenMC, nuclear data and the depletion chain, in the Linux runtime
ENGINE_INTEGRATIONS.md describes. Nine transport solves.
"""

import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4compile                                          # noqa: E402
import g4gen                                              # noqa: E402
import g4molecule                                         # noqa: E402
import g4regions                                          # noqa: E402
import g4study                                            # noqa: E402

DAY = 86400.0
PIN_RADIUS_CM, PIN_HEIGHT_CM = 0.41, 1.26
FUEL_DENSITY = 10.4
MEV_PER_FISSION = 200.0
JOULES_PER_MEV = 1.602176634e-13
CAPTURE_TO_FISSION = (1.0, 1.5)
CONNECTION = "examples/engines/pincell_burn_coupled.json"
FAILURES = []


def report(ok, message):
    print(f"{'PASS' if ok else 'FAIL'}: {message}")
    if not ok:
        FAILURES.append(message)


def spec():
    config = g4gen.default_config()
    config["volumes"] = [{
        "name": "Fuel", "shape": "tube", "mother": "World", "unit": "cm",
        "params": {"rmax": PIN_RADIUS_CM, "half_z": PIN_HEIGHT_CM / 2},
        "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
        "material": "G4_WATER", "sensitive": True}]
    built = g4regions.SystemSpec.from_config(config)
    built.regions["Fuel"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("UO2"), 1)], density=FUEL_DENSITY)
    built.regions["Fuel"].temperature = 900.0
    # Held by its coolant, as a pin in a lattice is. What is being checked is
    # what the burn does with the power, not what the pin's temperature does.
    built.regions["Fuel"].fixed_temperature = True
    return built


def burn(schedule, days=3):
    """One pin, burned for `days` at the power `schedule` gives in watts.

    `schedule` is a list of (time in days, watts). The engine reads the power
    at the start of each macro step and holds it across the step - which is
    exactly what a table of step values means when the steps are a day.
    """
    study = g4study.Study("a pin burning at the study's own power")
    study.goals = [g4study.Goal(quantity="activity", where=["Fuel"])]
    study.domains = [
        g4study.Domain(capability="heat", method="lumped", where=["Fuel"],
                       params={}, why="the pin"),
        g4study.Domain(
            capability="heat_load", method="profile", where=["Fuel"],
            params={"shape": "table",
                    "points": [[t * DAY, w] for t, w in schedule]},
            why="the power the reactor is running at")]
    study.engine_uses = [g4study.EngineUse(
        "openmc", usage="per_step", produces=["activity", "decay_heat"],
        params={"config": CONNECTION, "workdir": "tests/openmc_wsl",
                "carry_state": True})]
    study.schedule.update(t_start=0.0, t_end=days * DAY, dt=DAY)
    plan = g4compile.compile_study(study, spec())
    if not plan.wired():
        raise SystemExit("did not wire: " + "; ".join(plan.problems))
    if plan.unavailable:
        raise SystemExit("not runnable here: " + "; ".join(plan.unavailable))
    block = next(iter(plan.engines.values()))
    steps = []
    # Every call reports the U-235 it started and finished with, and the
    # coefficients are overwritten by the next call - so they are caught as
    # they arrive rather than read once at the end. That is the solver's own
    # count at each step boundary, which is the only starting count worth
    # subtracting from: the arithmetic one differs from it by 0.05%, which is
    # nothing against the fuel and a sixth of a three-day burn.
    original = block._invoke

    def recording(t0, t1, u, ctx):
        original(t0, t1, u, ctx)
        sink = block.coefficient_sink
        atoms = (getattr(sink, "coefficients", {}) or {}).get(
            "burnup_atoms", {}).get("Fuel", {}).get("U235")
        power = u.get(f"heat_source@Fuel", 0.0)
        if atoms:
            steps.append((t0, t1, power, float(atoms[0]), float(atoms[-1])))

    block._invoke = recording
    plan.run()
    return block, steps


def main():
    cases = {
        "constant 250 W": [(0, 250.0), (1, 250.0), (2, 250.0), (3, 250.0)],
        "constant 500 W": [(0, 500.0), (1, 500.0), (2, 500.0), (3, 500.0)],
        "500, 500, then shut down": [(0, 500.0), (1, 500.0), (2, 0.0),
                                     (3, 0.0)],
    }
    results = {}
    for name, schedule in cases.items():
        _block, steps = burn(schedule)
        results[name] = steps

    print("   each step, as the burn itself reported it")
    print(f"   {'case':<26} {'day':>4} {'power (W)':>10} "
          f"{'U-235 destroyed':>17} {'per joule':>12}")
    print("   " + "-" * 74)
    per_step = []
    for name, steps in results.items():
        for t0, t1, power, before, after in steps:
            destroyed = before - after
            energy = power * (t1 - t0)
            rate = destroyed / energy if energy > 0 else None
            per_step.append((name, power, destroyed, rate))
            shown = f"{rate:.5g}" if rate is not None else "-"
            print(f"   {name:<26} {t0 / DAY:>4.0f} {power:>10.1f} "
                  f"{destroyed:>17.5g} {shown:>12}")
    print()

    # The power each step was told to burn at is the power the study was
    # running at - checked off the request the engine was actually handed.
    for name, schedule in cases.items():
        told = [power for _t0, _t1, power, _b, _a in results[name]]
        wanted = [w for _t, w in schedule[:3]]
        report(told == wanted,
               f"{name}: the burn was handed {told} W, which is the study's "
               f"own power history")

    # A shut-down step fissions nothing: its U-235 does not move.
    shutdown = [d for n, p, d, _r in per_step if p == 0.0]
    report(bool(shutdown) and all(abs(d) < 1e12 for d in shutdown),
           f"the shut-down day destroyed {shutdown[0]:.3g} U-235 atoms - it "
           f"decayed and fissioned nothing, which a power stated in the "
           f"connection file would have gone on burning through")

    rates = [r for _n, p, _d, r in per_step if p > 0]
    mean = sum(rates) / len(rates)
    spread = max(abs(r / mean - 1.0) for r in rates)
    report(spread < 0.03,
           f"every burning step destroyed {mean:.5g} U-235 atoms per joule to "
           f"within {100 * spread:.2f}%, at 250 W and at 500 W, early and "
           f"late - the same fuel for the same energy, whatever the history")

    joules_per_fission = MEV_PER_FISSION * JOULES_PER_MEV
    per_fission = mean * joules_per_fission
    low, high = CAPTURE_TO_FISSION
    report(low < per_fission < high,
           f"that is {per_fission:.3f} atoms destroyed per fission the energy "
           f"requires - a capture-to-fission ratio of {per_fission - 1:.2f}, "
           f"inside the {low}-{high} a thermal U-235 spectrum gives")

    totals = {name: sum(b - a for _t0, _t1, _p, b, a in steps)
              for name, steps in results.items()}
    energies = {name: sum(p * (t1 - t0) for t0, t1, p, _b, _a in steps)
                for name, steps in results.items()}
    base = "constant 250 W"
    follow = "500, 500, then shut down"
    report(abs(totals[follow] / totals[base]
               - energies[follow] / energies[base]) < 0.04,
           f"the load-follow burned {totals[follow] / totals[base]:.3f} times "
           f"the constant burn's uranium for {energies[follow] / energies[base]:.3f} "
           f"times its energy")

    print()
    if FAILURES:
        print(f"FAILED {len(FAILURES)} check(s)")
        return 1
    print("One power, stated once: every step fissioned the fuel the "
          "study's own power said it should, including a shut-down no "
          "constant could have described.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
