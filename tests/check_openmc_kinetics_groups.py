"""
Stage 8, M3-1: the kinetics constants by delayed group computed by OpenMC for the core it transports, by the sealed
statement (C:/dev/stage8_measurements/m3/m3_1/OPENMC_KINETICS_GROUPS_STATEMENT.md). Godiva built from the app's sphere,
as check_openmc_kinetics builds it, asked twice: (1) with "kinetics": "groups", (2) without. (a) the six beta_i of (1)
summed against (2)'s beta_eff, within n sigma; (b) each decay constant of (1) between U-235's and U-238's own constant of
its group, read from the library at run time - a convex combination of the two, so inside its interval up to rounding;
(c) PointKinetics fed by (1)'s constants, its settled period after a step of 0.1 beta against the inhour root, the unit
test's pin. No reference value typed.

    .venv-engines/Scripts/python.exe tests/check_openmc_kinetics_groups.py
"""
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import g4engine  # noqa: E402
import g4regions  # noqa: E402
import test_point_kinetics_groups as pk  # noqa: E402  (the unit test's run and inhour root, unchanged)

# -- the statement's numbers ------------------------------------------------------------------------------------------
R0, RHO0, T = 8.7407, 18.74, 293.6
CORE = {"name": "Core", "shape": "sphere", "unit": "cm", "params": {"rmin": 0.0, "rmax": R0}}
BATCHES, INACTIVE, PARTICLES, SEED, GENERATIONS = 200, 50, 300000, 1729, 10
GROUPS = 6
N_SIGMA = 2                         # (a): |sum beta_i(1) - beta_eff(2)| <= 2 sqrt(sigma_1^2 + sigma_2^2)
ROUNDING = 1e-12                    # (b): the slack for double rounding over the tally sums (~10^4 x 2.2e-16), said
STEP, INHOUR_TOLERANCE = 0.1, 1e-3  # (c): a step of 0.1 x sum beta_i; the unit test's 1e-3 relative
CARRIERS = ("U235", "U238")         # (b): the statement's fact - in Godiva only these carry delayed groups
FIVE_FIGURES = {"U235": [0.01334, 0.03274, 0.12078, 0.30278, 0.84949, 2.853],     # delayed_groups.py's printed values,
                "U238": [0.01363, 0.03133, 0.12334, 0.32373, 0.90597, 3.0487]}  # printed beside, never judged

# Read in the distribution OpenMC runs in: each fuel nuclide's delayed-neutron decay constants from the library's own
# file, as the library's cross_sections.xml finds it (the path rule of g4openmc_app.delayed_groups), every double whole.
LIBRARY_READER = r"""
import json, os, sys
import xml.etree.ElementTree as ET
import openmc.data
library, nuclides = sys.argv[1], sys.argv[2:]
root = ET.parse(library).getroot()
stated = root.findtext("directory")
base = stated if stated and os.path.isabs(stated) else os.path.join(os.path.dirname(library), stated or "")
paths = {}
for entry in root.iter("library"):
    if entry.get("type") == "neutron":
        for name in (entry.get("materials") or "").split():
            path = entry.get("path")
            paths[name] = path if os.path.isabs(path) else os.path.join(base, path)
out = {}
for nuclide in nuclides:
    data = openmc.data.IncidentNeutron.from_hdf5(paths[nuclide])
    delayed = ([p for p in data.reactions[18].products if p.particle == "neutron" and p.emission_mode == "delayed"]
               if 18 in data.reactions else [])
    out[nuclide] = {"path": paths[nuclide], "decay_rates": [p.decay_rate for p in delayed]}
print(json.dumps(out))
"""

failures = []


def check(label, ok, said):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}: {said}", flush=True)
    if not ok:
        failures.append(label)


def connection():
    return json.loads((ROOT / "examples/engines/godiva.json").read_text(encoding="utf-8"))


def run(wants, label, **stated):
    work = Path(tempfile.mkdtemp(prefix=f"kinetics_groups_{label}_"))
    data = connection()
    data.pop("model")
    data.update(geometry="app", batches=BATCHES, inactive=INACTIVE, particles=PARTICLES, seed=SEED,
                ifp_generations=GENERATIONS, solver_timeout=3600, timeout=3600, **stated)
    config = work / "godiva_kinetics_groups.json"
    config.write_text(json.dumps(data, indent=1), encoding="utf-8")
    adapter = g4engine.make_adapter("openmc", "openmc", {"config": str(config), "workdir": str(work)})
    usable, why = adapter.available()
    if not usable:
        raise SystemExit(f"OpenMC is not reachable from here: {why}")
    adapter.prepare()
    volume = g4regions.shape_volume(CORE)
    body = g4engine.RegionSnapshot("Core", volume, volume * RHO0 * 1000.0, RHO0, T)
    answer = adapter.evaluate(g4engine.Request([(q, None) for q in wants], [body], geometry={"volumes": [CORE]}))
    if answer.errors:
        # The fallback is not built: a refusal of the grouped tally stops the row, its text in the record (Gate's Q2).
        print(f"  the {label} run was refused; its errors, whole:")
        for line in answer.errors:
            print(f"    {line}")
        raise SystemExit(f"STOPPED: the {label} run was refused (the statement: the row stops and comes to Gate)")
    sigma = answer.coefficients["monte_carlo_std_dev"]
    return {q: (answer.values[(q, None)], sigma[q]) for q in wants}, answer.coefficients, answer.log


def library_constants():
    data = connection()
    library, nuclides = data["cross_sections"], sorted(data["regions"]["Core"]["nuclides"])
    argv = [shutil.which("wsl") or "wsl.exe", "-d", data["distribution"], "--", data["container_python"], "-I", "-",
            library] + nuclides
    done = subprocess.run(argv, input=LIBRARY_READER, capture_output=True, text=True, timeout=300)
    if done.returncode:
        raise SystemExit(f"the library's constants could not be read: {done.stderr[-1200:]}")
    read = json.loads(done.stdout.strip().splitlines()[-1])
    print(f"  the library {library}, read in {data['distribution']} at run time:")
    for nuclide in nuclides:
        rates = read[nuclide]["decay_rates"]
        print(f"    {nuclide}: {len(rates)} delayed groups ({read[nuclide]['path']})"
              + (f": {', '.join(repr(r) for r in rates)}" if rates else ""))
        if nuclide in FIVE_FIGURES:
            print(f"      delayed_groups.py's five figures: {', '.join(f'{v:g}' for v in FIVE_FIGURES[nuclide])}")
    carriers = tuple(n for n in nuclides if read[n]["decay_rates"])
    if carriers != CARRIERS or any(len(read[n]["decay_rates"]) != GROUPS for n in carriers):
        raise SystemExit(f"STOPPED: the statement's fact does not hold - the nuclides carrying delayed groups are "
                         f"{carriers} with {[len(read[n]['decay_rates']) for n in carriers]} groups, "
                         f"not {CARRIERS} with {GROUPS} each")
    return [[read[n]["decay_rates"][i] for n in CARRIERS] for i in range(GROUPS)]


def main():
    print(f"Godiva from the app's sphere, {BATCHES} batches ({INACTIVE} inactive) x {PARTICLES} particles, seed {SEED}, "
          f"IFP over {GENERATIONS} generations")
    wants = ["k_eff", "beta_eff", "generation_time"]
    grouped, coefficients, notes = run(wants, "grouped", kinetics="groups")
    whole, _, whole_notes = run(wants, "ungrouped")
    print("  the grouped run's notes:", [n for n in notes if "delayed" in n or "iterated fission" in n])
    print("  the ungrouped run's notes:", [n for n in whole_notes if "iterated fission" in n])
    beta, s_beta = coefficients["beta_groups"], coefficients["beta_groups_std_dev"]
    lam, s_lam = coefficients["lambda_groups"], coefficients["lambda_groups_std_dev"]
    generation, s_generation = coefficients["generation_time"], coefficients["generation_time_std_dev"]
    if len(beta) != GROUPS or len(lam) != GROUPS:
        raise SystemExit(f"STOPPED: the grouped run handed {len(beta)} beta and {len(lam)} lambda, not {GROUPS}")
    (k1, s_k1), (b1, s_b1), (g1, s_g1) = grouped["k_eff"], grouped["beta_eff"], grouped["generation_time"]
    (k2, s_k2), (b2, s_b2), (g2, s_g2) = whole["k_eff"], whole["beta_eff"], whole["generation_time"]
    print(f"     (1) grouped:   k_eff = {k1:.6f} +/- {s_k1:.6f}; beta_eff = {b1:.6f} +/- {s_b1:.6f}; "
          f"generation time = {g1:.6e} +/- {s_g1:.2e} s")
    print(f"     (2) ungrouped: k_eff = {k2:.6f} +/- {s_k2:.6f}; beta_eff = {b2:.6f} +/- {s_b2:.6f}; "
          f"generation time = {g2:.6e} +/- {s_g2:.2e} s")
    for i in range(GROUPS):
        print(f"     group {i + 1}: beta = {beta[i]:.6e} +/- {s_beta[i]:.2e}; lambda = {lam[i]!r} +/- {s_lam[i]:.2e} /s")
    print(f"     the handed generation time {generation:.6e} +/- {s_generation:.2e} s (the ungrouped run's "
          f"{g2:.6e} +/- {s_g2:.2e} s, said)")

    # (a) the grouped sum against the ungrouped total
    total = sum(beta)
    s_total = math.sqrt(sum(s * s for s in s_beta))
    combined = math.sqrt(s_total ** 2 + s_b2 ** 2)
    delta = abs(total - b2)
    check("(a) the six beta_i of (1) sum to (2)'s beta_eff", delta <= N_SIGMA * combined,
          f"sum {total:.6f} +/- {s_total:.6f} against {b2:.6f} +/- {s_b2:.6f}: |delta| {delta:.3e} against "
          f"{N_SIGMA} x {combined:.6f} ({delta / combined:.3f} sigma)")
    print(f"        SAID: the closeness by its number - |delta| = {delta!r} ({delta / b2:.3e} relative); "
          f"(1)'s own beta_eff {b1!r}, (2)'s {b2!r}; no 'equal as doubles' is sealed (M2-14f)")

    # (b) each decay constant between the library's own two
    bounds = library_constants()
    for i in range(GROUPS):
        lo, hi = min(bounds[i]), max(bounds[i])
        slack = ROUNDING * hi
        where = (lam[i] - lo) / (hi - lo) if hi > lo else float("nan")
        check(f"(b) lambda_{i + 1} between U-235's and U-238's", lo - slack <= lam[i] <= hi + slack,
              f"{lam[i]!r} in [{lo!r}, {hi!r}] +/- {slack:.1e}; SAID: at {where:.4f} of the way from "
              f"{CARRIERS[bounds[i].index(lo)]}'s to {CARRIERS[bounds[i].index(hi)]}'s")

    # (c) the inhour pin on (1)'s constants
    rho = STEP * total
    result = pk.run(pk.handed(beta, lam, generation), rho=rho, t_end=1000.0, dt=1.0)
    t, n = result.t, result.series("model:Core:n")
    i0 = min(range(len(t)), key=lambda i: abs(t[i] - 900.0))
    i1 = len(t) - 1
    omega = (math.log(n[i1]) - math.log(n[i0])) / (t[i1] - t[i0])
    root = pk.inhour_root(rho, beta, lam, generation)
    check("(c) the settled period is the inhour root", abs(omega - root) / root < INHOUR_TOLERANCE,
          f"step {rho:.6e} ({STEP} x sum beta_i): settled {omega:.6e}/s against inhour {root:.6e}/s "
          f"({abs(omega - root) / root:.2e} relative, against {INHOUR_TOLERANCE:g}); a pin")

    if failures:
        print(f"\nFAIL: {len(failures)} check(s): {', '.join(failures)}")
        return 1
    print(f"\nPASS: OpenMC's beta for Godiva by six delayed groups sums to {total:.6f} +/- {s_total:.6f} against the "
          f"ungrouped {b2:.6f} +/- {s_b2:.6f}; each decay constant between U-235's and U-238's; the inhour pin holds")
    return 0


if __name__ == "__main__":
    sys.exit(main())
