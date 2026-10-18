"""
Stage 8, M1b (Gate's ruling 3): Godiva built from the app's own sphere against Godiva's hand-written model, by its
sealed statement (C:/dev/stage8_measurements/m1/m1b/M1B_STATEMENT.md) - k within n sigma, each sigma under its bound,
OpenMC's own volume of the built cell against the body's, and a nuclide the library lacks refused by name.

    .venv-engines/Scripts/python.exe tests/check_openmc_app.py
"""
import json
import math
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4engine  # noqa: E402

# -- the statement's numbers ------------------------------------------------------------------------------------------
RADIUS_CM, DENSITY, TEMPERATURE = 8.7407, 18.74, 293.6
SIGMA_BOUND, N_SIGMA = 0.0010, 3
CORE = {"name": "Core", "shape": "sphere", "unit": "cm", "params": {"rmin": 0.0, "rmax": RADIUS_CM}}
RECORD = Path("C:/dev/stage8_measurements/m1/m1b")

failures = []


def check(label, ok, said):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}: {said}")
    if not ok:
        failures.append(label)


def adapter(config, workdir):
    made = g4engine.make_adapter("openmc", "openmc_app", {"config": str(config), "workdir": str(workdir)})
    usable, why = made.available()
    if not usable:
        raise SystemExit(f"OpenMC is not reachable from here: {why}")
    made.prepare()
    return made


def run(config, geometry, label):
    work = Path(tempfile.mkdtemp(prefix=f"openmc_app_{label}_"))
    volume = 4.0 / 3.0 * math.pi * (RADIUS_CM / 100.0) ** 3
    body = g4engine.RegionSnapshot("Core", volume, volume * DENSITY * 1000.0, DENSITY, TEMPERATURE)
    answer = adapter(config, work).evaluate(g4engine.Request([("k_eff", None)], [body], geometry=geometry))
    return answer, work


def built_connection(folder, **entry):
    shipped = ROOT / "examples/engines/godiva.json"
    data = json.loads(shipped.read_text(encoding="utf-8"))
    data.pop("model")
    data["geometry"] = "app"
    data["regions"]["Core"]["cells"] = [1]
    data["regions"]["Core"].update(entry)
    for key in [k for k, v in entry.items() if v is None]:
        data["regions"]["Core"].pop(key)
    path = folder / "godiva_app.json"
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return path


def keep_model(work, name):
    found = sorted(Path(work).rglob("model.xml"))
    if found:
        RECORD.mkdir(parents=True, exist_ok=True)
        shutil.copy2(found[-1], RECORD / name)
    return bool(found)


def main():
    print("Godiva: the hand-written model against the one built from the app's sphere")
    hand, hand_work = run(ROOT / "examples/engines/godiva.json", {"volumes": [{"name": "Core"}]}, "hand")
    assert not hand.errors, hand.errors
    folder = Path(tempfile.mkdtemp(prefix="openmc_app_conn_"))
    built, built_work = run(built_connection(folder), {"volumes": [CORE]}, "built")
    assert not built.errors, built.errors
    k_h, s_h = hand.values[("k_eff", None)], hand.coefficients["monte_carlo_std_dev"]["k_eff"]
    k_b, s_b = built.values[("k_eff", None)], built.coefficients["monte_carlo_std_dev"]["k_eff"]
    print(f"     hand  k_eff = {k_h:.6f} +/- {s_h:.6f}")
    print(f"     built k_eff = {k_b:.6f} +/- {s_b:.6f}")
    check("each run's sigma under its bound", s_h <= SIGMA_BOUND and s_b <= SIGMA_BOUND,
          f"{s_h:.6f} and {s_b:.6f} against {SIGMA_BOUND:g}")
    combined = math.sqrt(s_h ** 2 + s_b ** 2)
    delta = abs(k_b - k_h)
    check("k from the app's sphere is k from the hand-written model", delta <= N_SIGMA * combined,
          f"|delta k| {delta:.6f} against {N_SIGMA} x {combined:.6f} = {N_SIGMA * combined:.6f} "
          f"({delta / combined:.2f} sigma)")
    volume_said = str((built.provenance or {}).get("cells of Core", ""))
    check("OpenMC's own volume of the built cell agrees with the body's", "they agree" in volume_said,
          volume_said[:400] or "no volume line")
    kept = keep_model(hand_work, "hand_model.xml") and keep_model(built_work, "built_model.xml")
    check("both models kept side by side", kept, f"{RECORD}/hand_model.xml, built_model.xml")
    refused, _w = run(built_connection(Path(tempfile.mkdtemp(prefix="openmc_app_mo_")), nuclides=None,
                                       elements={"Mo": 1.0}), {"volumes": [CORE]}, "refused")
    words = " ".join(refused.errors)
    check("a nuclide the library lacks is refused by name", "Mo92" in words and "does not hold" in words,
          words[:220] or "no refusal")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s): {', '.join(failures)}")
        return 1
    print(f"\nPASS: Godiva built from the app's sphere, k {k_b:.6f} +/- {s_b:.6f}, is the hand model's "
          f"{k_h:.6f} +/- {s_h:.6f} within {N_SIGMA} sigma")
    return 0


if __name__ == "__main__":
    sys.exit(main())
