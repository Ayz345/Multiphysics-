"""An inventory carried along the study's own clock, checked against arithmetic.

Every other depletion here runs a whole schedule inside one invocation and
reports where it ended. That is safe and it is limiting: the burn cannot see
anything else in the model change while it happens, so burnup coupled to an
evolving state was not something these bridges could do.

`carry_state` on the connection changes that. Each macro step burns the
interval it is given, starting from the composition the last step left, so the
schedule is the study's clock rather than a list inside the connection file.

What makes it checkable is that decay has a closed form. A caesium-137 sample
left alone follows exp(-lambda t) exactly, so:

  five carried steps of two years must land where one ten-year schedule lands,
  and both must land on A0 * exp(-lambda * 10 years).

If the carry drops a nuclide, restarts from the fresh composition, double
counts an interval or loses the density normalisation, those three numbers
stop agreeing. Nothing about the physics is being validated here - the decay
constant is the chain file's - only that carrying the inventory forward
neither creates nor destroys any of it.

Needs OpenMC and the depletion chain named in examples/engines/decay_carry.json.

    .venv-engines/Scripts/python.exe tests/check_openmc_carry.py
"""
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

YEAR = 365.25 * 24 * 3600.0
STEPS = 5
SPAN = 2.0 * YEAR                  # per macro step
HALF_LIFE = 30.08 * YEAR           # Cs-137, for the closed form


def spec():
    config = g4gen.default_config()
    config["volumes"] = [{
        "name": "Sample", "shape": "box", "mother": "World", "unit": "cm",
        "params": {"half_x": 1, "half_y": 1, "half_z": 1},
        "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
        "material": "G4_WATER", "sensitive": True}]
    built = g4regions.SystemSpec.from_config(config)
    built.regions["Sample"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Cs"), 1)], density=1.93)
    built.regions["Sample"].temperature = 293.15
    return built


def run(connection, usage, t_end, dt, carry):
    study = g4study.Study("Caesium-137, " + ("carried" if carry else "in one go"))
    study.goals = [g4study.Goal(quantity="activity", where=["Sample"])]
    params = {"config": f"examples/engines/{connection}",
              "workdir": "tests/openmc_wsl"}
    if carry:
        params["carry_state"] = True
    study.engine_uses = [g4study.EngineUse(
        "openmc", usage=usage, produces=["activity", "decay_heat"],
        params=params)]
    study.schedule.update(t_start=0.0, t_end=t_end, dt=dt)
    plan = g4compile.compile_study(study, spec())
    assert plan.wired(), plan.problems
    if plan.unavailable:
        raise SystemExit("not runnable here: " + "; ".join(plan.unavailable))
    result = plan.run()
    block = next(iter(plan.engines.values()))
    return result, block


def main():
    # Five macro steps, each burning the two years it is handed.
    carried, block = run("decay_carry.json", "per_step",
                         STEPS * SPAN, SPAN, carry=True)
    # Each record is taken after that step's exchange, so entry i is the
    # activity at the *end* of step i+1. The last is the closing record, which
    # republishes the held value and is the same number again.
    series = carried.series(block.name + ".activity@Sample")[:STEPS]
    final = series[-1]
    print(f"PASS: {STEPS} carried steps ran; activity in Bq after each:")
    print("      " + "  ".join(f"{v:.6g}" for v in series))
    assert all(b < a for a, b in zip(series, series[1:])), series
    print("PASS: it falls at every step, as a decaying inventory must")

    # The sharpest test of the mechanism, and it needs no half-life at all:
    # every step burned the same two years, so every ratio must be the same
    # number. A step that restarted, doubled or dropped an interval would
    # show up here as one ratio out of line with the rest.
    ratios = [b / a for a, b in zip(series, series[1:])]
    spread = (max(ratios) - min(ratios)) / min(ratios)
    print(f"      step-to-step ratios: " + "  ".join(f"{r:.9f}" for r in ratios))
    assert spread < 1e-6, ratios
    print(f"PASS: every carried step advanced the same interval; the ratios "
          f"agree to {spread:.3g}")

    decay_per_step = math.exp(-math.log(2.0) * SPAN / HALF_LIFE)
    drift = abs(ratios[0] - decay_per_step) / decay_per_step
    print(f"      and match exp(-lambda t) for a 30.08 y half life "
          f"({decay_per_step:.9f}) to {drift:.3g}")
    assert drift < 1e-3, (ratios[0], decay_per_step)

    # The same ten years as one schedule inside a single invocation.
    at_once, other = run("decay.json", "post", 1.0, 1.0, carry=False)
    once = at_once.final(other.name + ".activity@Sample")
    difference = abs(final - once) / once
    print(f"PASS: one ten-year schedule gives {once:.9g} Bq; five carried "
          f"two-year steps give {final:.9g} Bq")
    assert difference < 2e-6, (final, once, difference)
    print(f"      they agree to {difference:.3g} relative")

    # And against the closed form over the whole ten years. The starting
    # activity is series[0] scaled back by one step, since nothing recorded
    # t=0 itself.
    start = series[0] / decay_per_step
    expected = start * math.exp(-math.log(2.0) * STEPS * SPAN / HALF_LIFE)
    error = abs(final - expected) / expected
    print(f"PASS: exp(-lambda t) over ten years predicts {expected:.9g} Bq "
          f"against {final:.9g}; relative error {error:.3g}")
    assert error < 5e-3, (final, expected, error)

    print("\nAn inventory crossed five macro steps of the study's own clock "
          "and arrived\nwhere both a single schedule and the closed form say "
          "it should.")


if __name__ == "__main__":
    main()
