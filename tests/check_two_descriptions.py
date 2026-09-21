"""One body, two descriptions, measured by OpenMC itself (roadmap stage 6b).

The transport tracks the constructive-solid cells a model file holds; the app
holds the body's geometry. Every OpenMC run now measures the one against the
other, through the bridge's own worker in WSL: OpenMC's stochastic volume of
the cells the connection names, against the body's volume - in a separate
`openmc --volume` run before the transport, kept in a cache beside the
engine's folders. Checked here, against a real OpenMC:

  agreement     the segmented pin's eight slices against the app's cylinder
                agree, with sigma well under the 0.3 % a comparison needs
  the cache     asked again, the volume is read back, not measured again; and
                a model file changed by one byte is measured again
  a difference  a body 3 % larger is said to differ, with a note; with a
                `volume_tolerance` of 1 % stated, the run is refused, naming
                both volumes
  the transport the eigenvalue of a run that measured the volume and of one that
                read it from the cache agree to OpenMC's own rounding between
                two runs of one input (1e-15 measured; OpenMC does not repeat
                its last bit) - where a different random stream would move k by
                its sigma: the volume calculation touches none of the
                transport's random numbers
  unresolved    at a deliberately small number of samples the record says the
                comparison was not resolved, and never that the two agree

The transport settings are cut down from the connection's own - what is
checked is the volume and the record, not a converged tally.

Needs OpenMC (examples/engines/segmented.json).

    .venv-engines/Scripts/python.exe tests/check_two_descriptions.py
"""
import json
import math
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4engine                                           # noqa: E402
import g4gen                                              # noqa: E402
import g4molecule                                         # noqa: E402
import g4regions                                          # noqa: E402

QUICK = {"batches": 20, "inactive": 5, "particles": 4000}
RADIUS_CM, HALF_CM = 0.41, 20.0
WORK = ROOT / "tests" / "openmc_wsl" / "two_descriptions"


def spec(radius_cm=RADIUS_CM):
    config = g4gen.default_config()
    config["volumes"] = [{
        "name": "Fuel", "shape": "tube", "mother": "World", "unit": "cm",
        "params": {"rmin": 0.0, "rmax": radius_cm, "half_z": HALF_CM},
        "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
        "material": "G4_WATER", "sensitive": True}]
    built = g4regions.SystemSpec.from_config(config)
    built.regions["Fuel"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("UO2"), 1)], density=10.4)
    built.regions["Fuel"].temperature = 900.0
    return built


def adapter(config, **more):
    made = g4engine.make_adapter("openmc", "segmented", dict(
        config=str(config), workdir=str(WORK), **QUICK, **more))
    usable, why = made.available()
    if not usable:
        raise SystemExit(f"not runnable here: OpenMC is not reachable: {why}")
    made.prepare()
    return made


def ask(made, radius_cm=RADIUS_CM):
    built = spec(radius_cm)
    request = g4engine.Request(
        wants=[("heat_source", "Fuel"), ("k_eff", None)],
        regions=[g4engine.RegionSnapshot.from_region(built.regions["Fuel"])],
        geometry=built.config_at(0.0), t0=0.0, t1=1.0)
    return made.evaluate(request)


def record(answer):
    line = answer.provenance.get("cells of Fuel")
    if line is None:
        raise SystemExit("FAIL: the run recorded nothing of Fuel's cells: "
                         + "; ".join(answer.errors or answer.log[-3:]))
    return line


def main():
    shutil.rmtree(WORK / "volume_cache", ignore_errors=True)
    connection = ROOT / "examples" / "engines" / "segmented.json"

    first = ask(adapter(connection))
    line = record(first)
    assert "they agree" in line and "as measured before" not in line, line
    assert "1,000,000 samples" in line, line
    print(f"PASS: {line}")

    again = ask(adapter(connection))
    kept = record(again)
    assert "as measured before" in kept, kept
    assert kept.replace(", as measured before", "") == line, (kept, line)
    print("PASS: asked again, the volume was read back from the cache - the "
          "same numbers, said to be as measured before")

    # OpenMC does not reproduce its own k to the last bit on this machine: the
    # same input run three times gave three different last digits (1e-15, its
    # tallies summed across threads in whatever order they finish). A
    # different random stream would move k by about its sigma, 1e-3 here.
    k_measured = first.values[("k_eff", None)]
    k_cached = again.values[("k_eff", None)]
    moved = abs(k_measured - k_cached) / k_measured
    assert moved < 1e-12, (k_measured, k_cached)
    print(f"PASS: the transport after measuring the volume and the one after "
          f"reading it back give k = {k_measured!r} and {k_cached!r} - "
          f"{moved:.1e} apart, OpenMC's own rounding between two runs of one "
          f"input, where another random stream would move it by its sigma: the "
          f"volume calculation touches none of the transport's random numbers")

    folder = Path(tempfile.mkdtemp(prefix="g4twice_"))
    try:
        settings = json.loads(connection.read_text(encoding="utf-8"))
        model = folder / "segmented_model.xml"
        model.write_text((connection.parent / settings["model"]).read_text(
            encoding="utf-8") + "<!-- one edit -->\n", encoding="utf-8")
        settings["model"] = model.name
        edited = folder / "segmented.json"
        edited.write_text(json.dumps(settings), encoding="utf-8")
        fresh = record(ask(adapter(edited)))
        assert "as measured before" not in fresh, fresh
        print("PASS: the model file changed by one comment is measured again - "
              "the cache is keyed on the file's bytes, not its name")
    finally:
        shutil.rmtree(folder, ignore_errors=True)

    larger = RADIUS_CM * math.sqrt(1.03)
    wide = ask(adapter(connection), radius_cm=larger)
    differs = record(wide)
    assert "they differ by -2.9" in differs, differs
    assert any("more than 1 %, and no volume_tolerance is stated" in line
               for line in wide.log), wide.log
    print(f"PASS: a body 3 % larger than the cells is said to differ - "
          f"{differs.split(': ', 1)[1]} - and the run's log says so")

    refused = ask(adapter(connection, volume_tolerance=0.01), radius_cm=larger)
    said = "; ".join(refused.errors)
    assert "volume_tolerance of 1.000%" in said, said
    print("PASS: with a volume_tolerance of 1 % stated, the same run is refused, "
          "naming both volumes")

    few = record(ask(adapter(connection, volume_samples=1000)))
    assert "not resolved at 1,000 samples" in few and "agree" not in few, few
    print(f"PASS: at 1,000 samples the record says so and claims nothing - "
          f"{few.split(': ', 1)[1]}")


if __name__ == "__main__":
    main()
