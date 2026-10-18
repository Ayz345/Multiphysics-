"""
Stage 8, M1c (Gate's ruling 3): the transport geometry follows a displacement field, by its sealed statement
(C:/dev/stage8_measurements/m1/m1c/M1C_STATEMENT.md). Godiva as an app sphere expands freely under CalculiX (meshfem);
g4follow moves its radius by the displacement and its density by the mass kept; OpenMC builds the followed sphere from
the app's geometry, and its k is the k of the sphere written out at the closed-form expanded dimensions, while that
sphere's k differs from the unexpanded one's (the negative control).

    .venv-engines/Scripts/python.exe tests/check_follow.py
"""
import json
import math
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4engine  # noqa: E402
import g4follow  # noqa: E402
import g4regions  # noqa: E402

# -- the statement's numbers ------------------------------------------------------------------------------------------
R0, RHO0, T_TRANSPORT = 8.7407, 18.74, 293.6
CORE = {"name": "Core", "shape": "sphere", "unit": "cm", "params": {"rmin": 0.0, "rmax": R0}}
MESH_SIZE, CONDUCTIVITY, HELD = 0.015, 50.0, 400.0
ALPHA, E, NU, REFERENCE = 1.0e-4, 2.0e11, 0.3, 300.0
RMAX_HAND, RHO_HAND = 8.828107, 18.188859372164053
MASS_TOL, RADIUS_TOL, DENSITY_TOL = 1e-12, 1e-6, 3e-8
SIGMA_BOUND, N_SIGMA = 0.0010, 3

failures = []


def check(label, ok, said):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}: {said}")
    if not ok:
        failures.append(label)


def adapter(kind, config, workdir):
    made = g4engine.make_adapter(kind, kind, {"config": str(config), "workdir": str(workdir)})
    usable, why = made.available()
    if not usable:
        raise SystemExit(f"{kind} is not reachable from here: {why}")
    made.prepare()
    return made


def expand():
    work = Path(tempfile.mkdtemp(prefix="follow_mech_"))
    config = work / "core_meshfem.json"
    config.write_text(json.dumps({
        "mesh_size": MESH_SIZE, "conductivity": CONDUCTIVITY, "where": ["Core"], "boundary": {"Core": {"surface": HELD}},
        "backend": "calculix", "expansion": ALPHA, "youngs_modulus": E, "poisson_ratio": NU,
        "expansion_reference": REFERENCE, "executable": str(ROOT / "tools/solvers/calculix/ccx_static.exe"),
        "python": str(ROOT / ".venv-engines/Scripts/python.exe"), "timeout": 900}, indent=1), encoding="utf-8")
    volume = g4regions.shape_volume(CORE)
    body = g4engine.RegionSnapshot("Core", volume, volume * RHO0 * 1000.0, RHO0, REFERENCE)
    answer = adapter("meshfem", config, work).evaluate(g4engine.Request(
        [("temperature", "Core"), ("displacement_vector", "Core")], [body], geometry={"volumes": [CORE]},
        usage="precompute"))
    assert not answer.errors, answer.errors
    return answer.mesh_fields[("displacement_vector", "Core")]


def k_of(volume, density, label):
    work = Path(tempfile.mkdtemp(prefix=f"follow_{label}_"))
    data = json.loads((ROOT / "examples/engines/godiva.json").read_text(encoding="utf-8"))
    data.pop("model")
    data["geometry"] = "app"
    config = work / "godiva_app.json"
    config.write_text(json.dumps(data, indent=1), encoding="utf-8")
    v = g4regions.shape_volume(volume)
    body = g4engine.RegionSnapshot("Core", v, v * density * 1000.0, density, T_TRANSPORT)
    answer = adapter("openmc", config, work).evaluate(g4engine.Request([("k_eff", None)], [body],
                                                                       geometry={"volumes": [volume]}))
    assert not answer.errors, answer.errors
    k, s = answer.values[("k_eff", None)], answer.coefficients["monte_carlo_std_dev"]["k_eff"]
    print(f"     {label:10s} rmax {volume['params']['rmax']:.9f} cm, {density:.9f} g/cm3: k_eff = {k:.6f} +/- {s:.6f}")
    return k, s


def main():
    print("1. CalculiX expands the app's sphere; g4follow moves its radius and keeps its mass")
    field = expand()
    followed, record = g4follow.follow(CORE, field)
    r1 = followed["params"]["rmax"]
    entry = record["rmax"]
    print(f"     rmax {entry['old']} -> {r1:.12f} cm over {entry['nodes'][0]} nodes of {entry['faces'][0]}; the face's "
          f"radial displacement {entry['extremes_m'][0][0]:.6e} to {entry['extremes_m'][0][1]:.6e} m, mean "
          f"{entry['change_m']:.6e} m; {record['centre']}")
    e = ALPHA * (HELD - REFERENCE)
    closed = R0 * (1.0 + e)
    check("the followed radius is the closed form", abs(r1 - closed) <= RADIUS_TOL * e * R0,
          f"|{r1:.12f} - {closed:.12f}| = {abs(r1 - closed):.3e} cm against {RADIUS_TOL:g} x {e * R0:.6e} cm")
    v0, v1 = g4regions.shape_volume(CORE), g4regions.shape_volume(followed)
    rho1 = RHO0 * v0 / v1
    mass = rho1 * v1 / (RHO0 * v0) - 1.0
    check("the mass is kept", abs(mass) <= MASS_TOL, f"rho1 V1 / (rho0 V0) - 1 = {mass:.3e} (tolerance {MASS_TOL:g})")
    against = rho1 / (RHO0 / (1.0 + e) ** 3) - 1.0
    check("the followed density is rho0 / (1 + alpha dT)^3", abs(against) <= DENSITY_TOL,
          f"{rho1:.12f} g/cm3, relative {against:+.3e} (tolerance {DENSITY_TOL:g})")
    points = [tuple(p) for p in field.mesh.points]
    u = list(field.values)
    edges = set()
    for cell in field.mesh.cells:
        for i in range(len(cell)):
            for j in range(i + 1, len(cell)):
                edges.add((min(cell[i], cell[j]), max(cell[i], cell[j])))
    smallest = min(math.dist(points[p], points[q]) for p, q in edges)
    biggest = max(math.sqrt(u[3 * i] ** 2 + u[3 * i + 1] ** 2 + u[3 * i + 2] ** 2) for i in range(len(points)))
    print(f"     small-strain number (recorded, not judged here): {biggest:.6e} m / {smallest:.6e} m = "
          f"{biggest / smallest:.4e}")

    print("2-3. OpenMC on the app's sphere: unexpanded, written out expanded, followed")
    hand = dict(CORE, params={"rmin": 0.0, "rmax": RMAX_HAND})
    k_u, s_u = k_of(CORE, RHO0, "unexpanded")
    k_h, s_h = k_of(hand, RHO_HAND, "hand")
    k_f, s_f = k_of(followed, rho1, "followed")
    check("each run's sigma under its bound", max(s_u, s_h, s_f) <= SIGMA_BOUND,
          f"{s_u:.6f}, {s_h:.6f}, {s_f:.6f} against {SIGMA_BOUND:g}")
    c_hf = math.sqrt(s_h ** 2 + s_f ** 2)
    check("the followed sphere's k is the hand-built expanded sphere's", abs(k_f - k_h) <= N_SIGMA * c_hf,
          f"|delta k| {abs(k_f - k_h):.6f} against {N_SIGMA} x {c_hf:.6f} ({abs(k_f - k_h) / c_hf:.2f} sigma)")
    c_hu = math.sqrt(s_h ** 2 + s_u ** 2)
    check("the negative control: the expanded sphere's k differs from the unexpanded one's",
          abs(k_h - k_u) > N_SIGMA * c_hu,
          f"|delta k| {abs(k_h - k_u):.6f} against {N_SIGMA} x {c_hu:.6f} ({abs(k_h - k_u) / c_hu:.1f} sigma)")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s): {', '.join(failures)}")
        return 1
    print(f"\nPASS: the transport geometry followed the displacement - k {k_f:.6f} against the closed form's {k_h:.6f}, "
          f"the unexpanded {k_u:.6f} apart, the mass kept")
    return 0


if __name__ == "__main__":
    sys.exit(main())
