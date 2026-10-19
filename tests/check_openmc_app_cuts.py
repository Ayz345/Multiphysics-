"""
Stage 8, M2-6 (b) (Gate's ruling 5): a body cut out of the bodies it names, by its sealed statement
(C:/dev/stage8_measurements/m2/m26b/M26B_STATEMENT.md). KRUSTY's shape: eight heat pipes in slots of a bored fuel
cylinder, inside a can. OpenMC's own overlap check on the built model, and OpenMC's own stochastic volume of the fuel's
cell against the app's exact cut volume (the annulus less eight lens volumes) - with the uncut annulus as the negative
control.

    .venv-engines/Scripts/python.exe tests/check_openmc_app_cuts.py

OpenMC runs in WSL: from Windows this check runs itself again there (Ubuntu-24.04, the interpreter
examples/engines/openmc_wsl.json names), with the five-nuclide library (its own; nothing here reads a cross section
beyond the overlap check's three batches).
"""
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

# -- the statement's numbers (cm) ---------------------------------------------------------------------------------------
FUEL = (2.0, 5.5, 12.5)            # rmin, rmax, half_z
PIPE_R, PIPE_AT, PIPES = 0.635, 5.135, 8
CAN = (6.0, 13.0)                  # rmax, half_z
DEBUG_BATCHES, DEBUG_PARTICLES, SEED = 3, 1000, 1729
SAMPLES, N_SIGMA, REL_SIGMA_BOUND = 10_000_000, 3, 0.001


def body(name, rmax, half_z, rmin=0.0, pos=(0.0, 0.0, 0.0), mother="World", cuts=None):
    v = {"name": name, "shape": "tube", "unit": "cm", "mother": mother,
         "params": {"rmin": rmin, "rmax": rmax, "half_z": half_z},
         "pos": {"x": pos[0], "y": pos[1], "z": pos[2]}, "pos_unit": "cm"}
    if cuts:
        v["cuts"] = cuts
    return v


def volumes():
    out = [body("Can", CAN[0], CAN[1]), body("Fuel", FUEL[1], FUEL[2], rmin=FUEL[0], mother="Can")]
    for i in range(PIPES):
        a = 2.0 * math.pi * i / PIPES
        out.append(body(f"Pipe{i}", PIPE_R, FUEL[2], pos=(PIPE_AT * math.cos(a), PIPE_AT * math.sin(a), 0.0),
                        mother="Can", cuts=["Fuel"]))
    return out


def in_wsl(work):
    import openmc
    import g4openmc_app
    import g4placement
    failures = []

    def check(label, ok, said):
        print(f"  {'ok  ' if ok else 'FAIL'}  {label}: {said}", flush=True)
        if not ok:
            failures.append(label)

    vols = volumes()
    mapping = {v["name"]: {"material_id": i + 1, "cell_id": i + 1,
                           "nuclides": {"U235": 0.94, "U238": 0.06} if v["name"] == "Fuel" else {"U238": 1.0}}
               for i, v in enumerate(vols)}
    model = g4openmc_app.build_model(openmc, {"volumes": vols}, {"regions": mapping, "where": ["Fuel"],
                                                                 "cross_sections": LIBRARY})
    for m in model.materials:
        m.set_density("g/cm3", 18.7)
    model.settings.source = openmc.IndependentSource(space=openmc.stats.Point((3.5, 0.0, 0.0)))

    print("1. OpenMC's own overlap check on the built model (geometry_debug)", flush=True)
    model.settings.batches, model.settings.inactive, model.settings.particles = DEBUG_BATCHES, 0, DEBUG_PARTICLES
    model.settings.seed = SEED
    folder = os.path.join(work, "debug")
    os.makedirs(folder, exist_ok=True)
    try:
        model.run(cwd=folder, output=True, geometry_debug=True, threads=1)
        check("eight pipes cut out of the fuel, in a can", True,
              f"no overlap reported in {DEBUG_BATCHES} x {DEBUG_PARTICLES} histories")
    except Exception as error:  # noqa: BLE001 - OpenMC's own words are the finding
        check("eight pipes cut out of the fuel, in a can", False,
              "OpenMC stops: " + " | ".join(str(error).strip().splitlines()[-2:]))

    print("2. OpenMC's own volume of the fuel's cell against the app's exact cut", flush=True)
    cells = {c.name: c for c in model.geometry.get_all_cells().values()}
    calc = openmc.VolumeCalculation([cells["Fuel"], cells["Pipe0"]], SAMPLES,
                                    (-CAN[0], -CAN[0], -CAN[1]), (CAN[0], CAN[0], CAN[1]))
    model.settings.volume_calculations = [calc]
    folder = os.path.join(work, "volume")
    os.makedirs(folder, exist_ok=True)
    model.calculate_volumes(cwd=folder, output=False, threads=4, apply_volumes=False)
    result = openmc.VolumeCalculation.from_hdf5(os.path.join(folder, "volume_1.h5"))
    fuel = result.volumes[cells["Fuel"].id]
    pipe = result.volumes[cells["Pipe0"].id]
    annulus = math.pi * (FUEL[1] ** 2 - FUEL[0] ** 2) * 2.0 * FUEL[2]
    one = g4placement.tube_cut_volume((PIPE_AT, 0.0, 0.0, PIPE_R, 0.0, FUEL[2]), (0.0, 0.0, 0.0, FUEL[1], FUEL[0], FUEL[2]))
    exact = annulus - PIPES * one
    whole_pipe = math.pi * PIPE_R ** 2 * 2.0 * FUEL[2]
    print(f"     OpenMC: the fuel's cell {fuel.nominal_value:.3f} +/- {fuel.std_dev:.3f} cm3, a pipe's "
          f"{pipe.nominal_value:.3f} +/- {pipe.std_dev:.3f} cm3 ({SAMPLES:,} samples)", flush=True)
    print(f"     the app: the annulus {annulus:.3f} cm3 less {PIPES} x {one:.4f} cm3 = {exact:.3f} cm3; a pipe "
          f"{whole_pipe:.4f} cm3", flush=True)
    check("the control: the fuel's relative sigma under its bound", fuel.std_dev / fuel.nominal_value <= REL_SIGMA_BOUND,
          f"{fuel.std_dev / fuel.nominal_value:.2e} against {REL_SIGMA_BOUND:g}")
    check("the fuel's cell is the app's cut volume", abs(fuel.nominal_value - exact) <= N_SIGMA * fuel.std_dev,
          f"|{fuel.nominal_value:.3f} - {exact:.3f}| = {abs(fuel.nominal_value - exact):.3f} against {N_SIGMA} x "
          f"{fuel.std_dev:.3f} ({abs(fuel.nominal_value - exact) / fuel.std_dev:.2f} sigma)")
    check("a pipe's cell is its whole tube", abs(pipe.nominal_value - whole_pipe) <= N_SIGMA * pipe.std_dev,
          f"|{pipe.nominal_value:.3f} - {whole_pipe:.3f}| = {abs(pipe.nominal_value - whole_pipe):.3f} against "
          f"{N_SIGMA} x {pipe.std_dev:.3f}")
    check("the negative control: the fuel's cell is not the uncut annulus",
          abs(fuel.nominal_value - annulus) > N_SIGMA * fuel.std_dev,
          f"|{fuel.nominal_value:.3f} - {annulus:.3f}| = {abs(fuel.nominal_value - annulus):.3f} against {N_SIGMA} x "
          f"{fuel.std_dev:.3f} ({abs(fuel.nominal_value - annulus) / fuel.std_dev:.0f} sigma)")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s): {', '.join(failures)}")
        return 1
    print(f"\nPASS: eight pipes cut out of the fuel - no overlap in OpenMC's own check, and OpenMC's fuel cell "
          f"{fuel.nominal_value:.2f} cm3 is the app's exact {exact:.2f} cm3")
    return 0


def main():
    if os.name == "nt":
        import g4native
        print(f"OpenMC runs in WSL: running this check there ({DISTRIBUTION}, {WSL_PYTHON}, {LIBRARY})", flush=True)
        # The conda environment's bin holds the openmc executable the Python API runs; it is not on WSL's own PATH.
        done = subprocess.run(["wsl.exe", "-d", DISTRIBUTION, "--", "env", f"OPENMC_CROSS_SECTIONS={LIBRARY}",
                               f"PATH={os.path.dirname(WSL_PYTHON)}:/usr/local/bin:/usr/bin:/bin", WSL_PYTHON, "-W",
                               "ignore", g4native.wsl_path(os.path.abspath(__file__)), g4native.wsl_path(str(ROOT))])
        return done.returncode
    sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else str(ROOT))
    os.makedirs("/root/m8_cuts", exist_ok=True)
    return in_wsl(tempfile.mkdtemp(prefix="cuts_", dir="/root/m8_cuts"))


if __name__ == "__main__":
    sys.exit(main())
