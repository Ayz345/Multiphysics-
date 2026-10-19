"""
Stage 8, M2-6 (d) (Gate's ruling 5): beta_eff and the generation time computed by OpenMC for the core it transports,
by its sealed statement (C:/dev/stage8_measurements/m2/m26d/M26D_STATEMENT.md). Godiva built from the app's sphere:
beta_eff by the iterated fission probability method against the prompt method, 1 - k_prompt / k, from a second run
without delayed neutrons - two of OpenMC's own methods, with no reference value typed.

    .venv-engines/Scripts/python.exe tests/check_openmc_kinetics.py
"""
import json
import math
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4engine  # noqa: E402
import g4regions  # noqa: E402

# -- the statement's numbers ------------------------------------------------------------------------------------------
R0, RHO0, T = 8.7407, 18.74, 293.6
CORE = {"name": "Core", "shape": "sphere", "unit": "cm", "params": {"rmin": 0.0, "rmax": R0}}
BATCHES, INACTIVE, PARTICLES, SEED, GENERATIONS = 200, 50, 300000, 1729, 10
SIGMA_BOUND, N_SIGMA = 0.00025, 3

failures = []


def check(label, ok, said):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}: {said}", flush=True)
    if not ok:
        failures.append(label)


def run(wants, label, **stated):
    work = Path(tempfile.mkdtemp(prefix=f"kinetics_{label}_"))
    data = json.loads((ROOT / "examples/engines/godiva.json").read_text(encoding="utf-8"))
    data.pop("model")
    data.update(geometry="app", batches=BATCHES, inactive=INACTIVE, particles=PARTICLES, seed=SEED,
                ifp_generations=GENERATIONS, solver_timeout=3600, timeout=3600, **stated)
    config = work / "godiva_kinetics.json"
    config.write_text(json.dumps(data, indent=1), encoding="utf-8")
    adapter = g4engine.make_adapter("openmc", "openmc", {"config": str(config), "workdir": str(work)})
    usable, why = adapter.available()
    if not usable:
        raise SystemExit(f"OpenMC is not reachable from here: {why}")
    adapter.prepare()
    volume = g4regions.shape_volume(CORE)
    body = g4engine.RegionSnapshot("Core", volume, volume * RHO0 * 1000.0, RHO0, T)
    answer = adapter.evaluate(g4engine.Request([(q, None) for q in wants], [body], geometry={"volumes": [CORE]}))
    assert not answer.errors, answer.errors
    sigma = answer.coefficients["monte_carlo_std_dev"]
    return {q: (answer.values[(q, None)], sigma[q]) for q in wants}, answer.log


def main():
    print(f"Godiva from the app's sphere, {BATCHES} batches ({INACTIVE} inactive) x {PARTICLES} particles, seed {SEED}")
    full, notes = run(["k_eff", "beta_eff", "generation_time"], "full")
    prompt, prompt_notes = run(["k_eff"], "prompt", delayed_neutrons=False)
    print("  the full run's notes:", [n for n in notes if "iterated fission" in n])
    print("  the prompt run's notes:", [n for n in prompt_notes if "delayed neutrons" in n])
    (k, s_k), (beta, s_beta), (lam, s_lam) = full["k_eff"], full["beta_eff"], full["generation_time"]
    k_p, s_kp = prompt["k_eff"]
    print(f"     k_eff = {k:.6f} +/- {s_k:.6f}; k_prompt = {k_p:.6f} +/- {s_kp:.6f}")
    print(f"     IFP: beta_eff = {beta:.6f} +/- {s_beta:.6f}; generation time = {lam:.6e} +/- {s_lam:.2e} s")
    b_p = 1.0 - k_p / k
    s_bp = math.sqrt((s_kp / k) ** 2 + (k_p * s_k / k ** 2) ** 2)
    print(f"     prompt method: beta_eff = 1 - k_prompt / k = {b_p:.6f} +/- {s_bp:.6f}")
    check("each beta_eff's sigma under its bound", max(s_beta, s_bp) <= SIGMA_BOUND,
          f"IFP {s_beta:.6f}, prompt {s_bp:.6f} against {SIGMA_BOUND:g}")
    combined = math.sqrt(s_beta ** 2 + s_bp ** 2)
    check("IFP's beta_eff is the prompt method's", abs(beta - b_p) <= N_SIGMA * combined,
          f"|delta| {abs(beta - b_p):.6f} against {N_SIGMA} x {combined:.6f} ({abs(beta - b_p) / combined:.2f} sigma)")
    check("the generation time is positive and resolved", lam > 0 and s_lam < lam,
          f"{lam:.6e} +/- {s_lam:.2e} s (recorded; not compared to any value)")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s): {', '.join(failures)}")
        return 1
    print(f"\nPASS: OpenMC's beta_eff for Godiva by IFP {beta:.6f} +/- {s_beta:.6f} is the prompt method's "
          f"{b_p:.6f} +/- {s_bp:.6f}; the generation time {lam:.4e} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
