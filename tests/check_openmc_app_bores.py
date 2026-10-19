"""
Stage 8, M1's review 33 (AI1): a body in its hollow mother's bore is built so that one cell alone holds each of its
points - by OpenMC's own overlap check on three built models, and by transport: an HEU rod in a uranium can's bore, the
rod's mother the can, against the same rod with the World as its mother (no nesting at all). By its sealed statement,
C:/dev/stage8_measurements/m1/r33/M1_R33_STATEMENT_r2.md.

    .venv-engines/Scripts/python.exe tests/check_openmc_app_bores.py

OpenMC transports in WSL: from Windows this check runs itself again there (Ubuntu-24.04, the interpreter
examples/engines/openmc_wsl.json names), with the five-nuclide library (M1-9).
"""
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DISTRIBUTION = "Ubuntu-24.04"
WSL_PYTHON = "/opt/conda/envs/omc/bin/python"
LIBRARY = "/opt/nucdata/hdf5/cross_sections.xml"

# -- the statement's numbers ------------------------------------------------------------------------------------------
BATCHES, INACTIVE, PARTICLES, SEED = 60, 20, 4000, 1729
SIGMA_BOUND, N_SIGMA = 0.0020, 3
DEBUG_BATCHES, DEBUG_PARTICLES = 3, 1000


def body(name, shape, params, mother="World", pos=(0.0, 0.0, 0.0)):
    return {"name": name, "shape": shape, "mother": mother, "unit": "cm", "params": params,
            "pos": {"x": pos[0], "y": pos[1], "z": pos[2]}, "pos_unit": "cm"}


def model_of(openmc, g4openmc_app, volumes, materials):
    geometry = {"volumes": volumes}
    mapping = {v["name"]: {"material_id": i + 1, "cell_id": i + 1, "nuclides": materials[v["name"]]}
               for i, v in enumerate(volumes)}
    model = g4openmc_app.build_model(openmc, geometry, {"regions": mapping, "where": [volumes[-1]["name"]],
                                                        "cross_sections": LIBRARY})
    for m in model.materials:
        m.set_density("g/cm3", 18.7)
    return model


HEU = {"U235": 0.94, "U238": 0.06}
DEPLETED = {"U238": 1.0}
DEBUG_CASES = {
    "a rod in a tube's bore": [body("Fuel", "tube", {"rmin": 1.0, "rmax": 5.0, "half_z": 10.0}),
                               body("Rod", "tube", {"rmin": 0.0, "rmax": 0.8, "half_z": 10.0}, mother="Fuel")],
    "a ball in a hollow sphere": [body("Shell", "sphere", {"rmin": 4.0, "rmax": 6.0}),
                                  body("Ball", "sphere", {"rmin": 0.0, "rmax": 3.0}, mother="Shell")],
    "a rod in the bore of a tube inside a box": [
        body("Block", "box", {"half_x": 8.0, "half_y": 8.0, "half_z": 12.0}),
        body("Pipe", "tube", {"rmin": 2.0, "rmax": 4.0, "half_z": 10.0}, mother="Block"),
        body("Rod", "tube", {"rmin": 0.0, "rmax": 1.0, "half_z": 10.0}, mother="Pipe")],
}


def in_wsl(work):
    import openmc
    import g4openmc_app
    failures = []

    def check(label, ok, said):
        print(f"  {'ok  ' if ok else 'FAIL'}  {label}: {said}", flush=True)
        if not ok:
            failures.append(label)

    print("1. OpenMC's own overlap check on three built models (geometry_debug)", flush=True)
    for label, volumes in DEBUG_CASES.items():
        materials = {v["name"]: (HEU if i == len(volumes) - 1 else DEPLETED) for i, v in enumerate(volumes)}
        model = model_of(openmc, g4openmc_app, volumes, materials)
        model.settings.batches, model.settings.inactive, model.settings.particles = DEBUG_BATCHES, 0, DEBUG_PARTICLES
        model.settings.seed = SEED
        folder = os.path.join(work, "debug_" + label.replace(" ", "_").replace("'", ""))
        os.makedirs(folder, exist_ok=True)
        try:
            # OpenMC's own output goes to the record (ruling 5a, M2-0 (d)), its sample count beside it.
            model.run(cwd=folder, output=True, geometry_debug=True, threads=1)
            check(label, True, f"no overlap reported in {DEBUG_BATCHES} x {DEBUG_PARTICLES} histories")
        except Exception as error:  # noqa: BLE001 - OpenMC's own words are the finding
            tail = " | ".join(str(error).strip().splitlines()[-2:])
            check(label, False, f"OpenMC stops: {tail}")

    print("2. An HEU rod in a uranium can's bore: the can its mother, against the World its mother", flush=True)
    ks = {}
    for mother in ("World", "Can"):
        volumes = [body("Can", "tube", {"rmin": 7.0, "rmax": 7.5, "half_z": 12.0}),
                   body("Rod", "tube", {"rmin": 0.0, "rmax": 6.0, "half_z": 12.0}, mother=mother)]
        model = model_of(openmc, g4openmc_app, volumes, {"Can": DEPLETED, "Rod": HEU})
        s = model.settings
        s.batches, s.inactive, s.particles, s.seed = BATCHES, INACTIVE, PARTICLES, SEED
        folder = os.path.join(work, "k_" + mother)
        os.makedirs(folder, exist_ok=True)
        statepoint = model.run(cwd=folder, output=False, threads=4)
        with openmc.StatePoint(statepoint) as sp:
            ks[mother] = (sp.keff.nominal_value, sp.keff.std_dev)
        print(f"     the rod's mother the {mother}: k_eff = {ks[mother][0]:.5f} +/- {ks[mother][1]:.5f}", flush=True)
    (k_w, s_w), (k_c, s_c) = ks["World"], ks["Can"]
    check("each run's sigma under its bound", max(s_w, s_c) <= SIGMA_BOUND,
          f"{s_w:.5f} and {s_c:.5f} against {SIGMA_BOUND:g}")
    combined = math.sqrt(s_w ** 2 + s_c ** 2)
    check("the nested rod's k is the unnested rod's", abs(k_c - k_w) <= N_SIGMA * combined,
          f"|delta k| {abs(k_c - k_w):.5f} against {N_SIGMA} x {combined:.5f} ({abs(k_c - k_w) / combined:.2f} sigma)")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s): {', '.join(failures)}")
        return 1
    print(f"\nPASS: a body in its mother's bore is one cell's alone - no overlap in OpenMC's own check, and the nested "
          f"rod's k {k_c:.5f} is the unnested rod's {k_w:.5f}")
    return 0


def main():
    if os.name == "nt":
        import g4native
        print(f"OpenMC transports in WSL: running this check there ({DISTRIBUTION}, {WSL_PYTHON}, {LIBRARY})",
              flush=True)
        # The conda environment's bin holds the openmc executable the Python API runs; it is not on WSL's own PATH.
        done = subprocess.run(["wsl.exe", "-d", DISTRIBUTION, "--", "env", f"OPENMC_CROSS_SECTIONS={LIBRARY}",
                               f"PATH={os.path.dirname(WSL_PYTHON)}:/usr/local/bin:/usr/bin:/bin", WSL_PYTHON, "-W", "ignore", g4native.wsl_path(os.path.abspath(__file__)),
                               g4native.wsl_path(str(ROOT))])
        return done.returncode
    sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else str(ROOT))
    os.makedirs("/root/m8_bores", exist_ok=True)
    return in_wsl(tempfile.mkdtemp(prefix="bores_", dir="/root/m8_bores"))


if __name__ == "__main__":
    sys.exit(main())
