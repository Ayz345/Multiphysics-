"""
Stage 8, M3-3 and M3-4 (Gate's rulings of 00:43, 01:07, 01:14 and 01:22): heat through a meshed body over time on the
app's clock, checked by its sealed statement (C:/dev/stage8_measurements/m3/m3_3/MESHFEM_TRANSIENT_STATEMENT.md), every
judged number derived there (statement_arithmetic.py).

  (i)   adiabatic exactness on KRUSTY's fuel mesh, through the bridge: T0 + P t / (m c) at every node;
  (ii)  a slab against its series at dt and dt/2: the first-order ratio, and the error within its a-priori bound;
  (iii) g4fem against CalculiX's own transient on the same mesh: CalculiX's capacity formulation identified first, by
        one step; then the KRUSTY fuel with its 30 W loss, a cooling box against its discrete closed form, and a
        single regular tetrahedron - a body that IS lumped - against the same to 1e-9;
  and M3-4's line: the stated loss carries exactly its watts at a uniform 473.15 K on the KRUSTY mesh.

    python tests/check_meshfem_transient.py
"""
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import g4engine  # noqa: E402
import g4fem  # noqa: E402
import g4native  # noqa: E402
from g4meshfield import Mesh  # noqa: E402
from test_fem_backend import box  # noqa: E402

# -- the statement's numbers ------------------------------------------------------------------------------------------
DT, STEPS, T0 = 5.0, 12, 293.25
K1, RHO1, CP1 = 11.3, 17340.0, 142.0                          # KRUSTY's fuel: INL Tables 4 and 1, the design's density
FUEL = {"name": "Fuel", "shape": "tube", "unit": "cm", "params": {"rmin": 2.0, "rmax": 5.5, "half_z": 12.5}}
FUEL_MESH = 0.005
ADIABATIC_P, ADIABATIC_TOL = 3750.0, 1e-9
SLAB_L, SLAB_SIDE, SLAB_N, SLAB_HELD = 0.04, 0.02, 10, 393.25
SLAB_TIMES = (20.0, 30.0, 40.0, 50.0, 60.0)
RATIO_LOW, RATIO_HIGH = 1.6, 2.4
CASE1_P = 1000.0
LOSS = {"watts": 30.0, "at": 473.15, "surroundings": T0, "faces": ["outer", "z-", "z+"]}
BOX = {"name": "Box", "shape": "box", "unit": "m", "params": {"half_x": 0.005, "half_y": 0.005, "half_z": 0.005}}
BOX_MESH, BOX_H, BOX_RHO, BOX_CP, BOX_K, BOX_T0 = 0.002, 50.0, 1000.0, 1000.0, 10.0, 400.0
BOX_FACES = ("x-", "x+", "y-", "y+", "z-", "z+")
IDENTIFY_TOL = 0.5e-6 * 400.0
CASE1_TOL = STEPS * 0.5e-6 * (T0 + CASE1_P * STEPS * DT / (RHO1 * CP1 * math.pi * (0.055 ** 2 - 0.02 ** 2) * 0.25))
CASE2_TOL = STEPS * 0.5e-6 * 400.0
BIOT_SHARE = 0.005
TET_TOL = 1e-9
LOSS_TOL = 1e-9

failures = []


def check(label, ok, said):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}: {said}")
    if not ok:
        failures.append(label)


def connection(folder, name, **options):
    shipped = ROOT / "examples/engines/meshfem.json"
    data = json.loads(shipped.read_text(encoding="utf-8"))
    base = {key: str((shipped.parent / data[key]).resolve()) for key in ("executable", "python")}
    data = dict(base, timeout=900, transient=True, carry_state=True, **options)
    path = folder / f"{name}.json"
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return path


def adapter(config, work):
    made = g4engine.make_adapter("meshfem", "meshfem", {"config": str(config), "workdir": str(work)})
    usable, why = made.available()
    if not usable:
        raise SystemExit(f"meshfem is not reachable from here: {why}")
    made.prepare()
    return made


def run_steps(made, body, snapshot, watts):
    """STEPS calls through the bridge, each carrying the last one's state: the nodal temperatures after each, and the
    mesh it solved on."""
    state, out, mesh = None, [], None
    for step in range(STEPS):
        answer = made.evaluate(g4engine.Request(
            [("temperature", body["name"])], [snapshot], geometry={"volumes": [body]},
            inputs={"heat_source": {body["name"]: watts}}, t0=step * DT, t1=(step + 1) * DT, usage="per_step",
            state=state))
        if answer.errors:
            raise SystemExit("; ".join(answer.errors))
        state = answer.state
        out.append(np.array(state["regions"][body["name"]], dtype=float))
        mesh = answer.mesh_fields[("temperature", body["name"])].mesh
    return out, mesh


def fingerprint(mesh):
    solid = g4fem.Solid(mesh)
    return f"{len(mesh.points)} nodes, {len(mesh.cells)} elements, volume {solid.volume:.9g} m3"


def g4fem_steps(mesh, conductivity, capacity, start, mass, steps, dt=DT, held=None, film=None, watts=0.0):
    """The same steps by g4fem directly on `mesh`: the values at the mesh's points after each step."""
    solid = g4fem.Solid(mesh)
    op = solid.operator(held=tuple(held or ()), exchanging=tuple(film or ()))
    places = np.array(op.places[:op.states], dtype=int)
    source = watts / solid.volume * op.measures if watts else None
    values = np.full(op.states, float(start))
    out = []
    for _ in range(steps):
        u = op.step(conductivity, capacity, values, dt, held=held, film=film, source=source, mass=mass)
        values = u[:op.states]
        point = np.empty(len(mesh.points))
        point[np.array(op.places, dtype=int)] = u
        out.append(point)
    return out, solid, op, places


def snapshot_of(body, rho, temperature):
    p = body["params"]
    scale = {"cm": 1e-2, "m": 1.0}[body["unit"]]
    if body["shape"] == "tube":
        volume = math.pi * (p["rmax"] ** 2 - p["rmin"] ** 2) * 2 * p["half_z"] * scale ** 3
    else:
        volume = 8 * p["half_x"] * p["half_y"] * p["half_z"] * scale ** 3
    return g4engine.RegionSnapshot(body["name"], volume, volume * rho, rho, temperature)


def adiabatic():
    print("(i) adiabatic exactness on KRUSTY's fuel mesh, through the bridge (g4fem, lumped)")
    work = Path(tempfile.mkdtemp(prefix="meshfem_transient_i_"))
    made = adapter(connection(work, "fuel_i", mesh_size=FUEL_MESH, conductivity=K1, backend="g4fem",
                              specific_heat=CP1, where=["Fuel"]), work)
    steps, mesh = run_steps(made, FUEL, snapshot_of(FUEL, RHO1, T0), ADIABATIC_P)
    print(f"     mesh: {fingerprint(mesh)}")
    volume = g4fem.Solid(mesh).volume
    worst = 0.0
    for n, values in enumerate(steps, start=1):
        expected = T0 + ADIABATIC_P * n * DT / (volume * RHO1 * CP1)
        worst = max(worst, float(np.max(np.abs(values - expected))) / expected)
    check("every node at T0 + P t / (m c) after every step", worst <= ADIABATIC_TOL,
          f"{STEPS} steps, worst relative {worst:.3e} against {ADIABATIC_TOL:g}")


def series(z, t, alpha):
    return SLAB_HELD + (T0 - SLAB_HELD) * math.fsum(
        4.0 / (n * math.pi) * math.sin(n * math.pi * z / SLAB_L) * math.exp(-(n * math.pi / SLAB_L) ** 2 * alpha * t)
        for n in range(1, 100, 2))


def bound(t, alpha):
    half = DT / 2
    total = 0.0
    for n in (1, 3, 5, 7, 9):
        lam = (n * math.pi / SLAB_L) ** 2 * alpha
        total += 4.0 / (n * math.pi) * abs(SLAB_HELD - T0) * abs(math.exp(-lam * t) - (1 + lam * half) ** (-t / half))
    return 1.5 * total


def slab():
    print("(ii) a slab against its series, at dt and dt/2 (g4fem directly, a structured mesh, 11 nodes across L)")
    alpha = K1 / (RHO1 * CP1)
    mesh = box(5, 5, SLAB_N, SLAB_SIDE, SLAB_SIDE, SLAB_L)
    print(f"     mesh: {fingerprint(mesh)}")
    mid = [i for i, p in enumerate(mesh.points) if abs(p[2] - SLAB_L / 2) < 1e-12]
    held = {"z-": SLAB_HELD, "z+": SLAB_HELD}
    runs = {}
    for label, dt, mass in (("dt", DT, "lumped"), ("dt/2", DT / 2, "lumped"), ("dt consistent", DT, "consistent")):
        steps = int(round(SLAB_TIMES[-1] / dt))
        out, *_ = g4fem_steps(mesh, K1, RHO1 * CP1, T0, mass, steps, dt=dt, held=held)
        runs[label] = {round((i + 1) * dt, 9): float(np.mean(v[mid])) for i, v in enumerate(out)}
    for t in SLAB_TIMES:
        exact = series(SLAB_L / 2, t, alpha)
        e1, e2 = abs(runs["dt"][t] - exact), abs(runs["dt/2"][t] - exact)
        ratio = e1 / e2 if e2 else math.inf
        check(f"t = {t:g} s: the first-order ratio", RATIO_LOW <= ratio <= RATIO_HIGH,
              f"e(dt) {e1:.5f} K / e(dt/2) {e2:.5f} K = {ratio:.3f}, in [{RATIO_LOW}, {RATIO_HIGH}]")
        b = bound(t, alpha)
        check(f"t = {t:g} s: e(dt/2) within its a-priori bound", e2 <= b, f"{e2:.5f} K against {b:.5f} K")
        print(f"     said: at t = {t:g} s lumped {runs['dt'][t]:.5f} K, consistent {runs['dt consistent'][t]:.5f} K, "
              f"difference {runs['dt'][t] - runs['dt consistent'][t]:+.5f} K; the series {exact:.5f} K")


def calculix_steps(name, body, rho, cp, k, start, watts, **options):
    work = Path(tempfile.mkdtemp(prefix=f"meshfem_transient_{name}_"))
    made = adapter(connection(work, name, conductivity=k, backend="calculix", specific_heat=cp, where=[body["name"]],
                              **options), work)
    return run_steps(made, body, snapshot_of(body, rho, start), watts)


def box_film():
    return {face: [BOX_H, T0] for face in BOX_FACES}


def identify():
    print("(iii) CalculiX's capacity formulation, identified by one step of the cooling box (the manual is silent)")
    ccx, mesh = calculix_steps("identify", BOX, BOX_RHO, BOX_CP, BOX_K, BOX_T0, 0.0, mesh_size=BOX_MESH,
                               film={"Box": box_film()})
    print(f"     mesh: {fingerprint(mesh)}")
    films = {face: (BOX_H, T0) for face in BOX_FACES}
    found = {}
    for mass in ("lumped", "consistent"):
        out, *_ = g4fem_steps(mesh, BOX_K, BOX_RHO * BOX_CP, BOX_T0, mass, 1, film=films)
        found[mass] = float(np.max(np.abs(out[0] - ccx[0])))
        print(f"     one step: g4fem {mass} against CalculiX, largest nodal difference {found[mass]:.3e} K")
    within = [mass for mass, d in found.items() if d <= IDENTIFY_TOL]
    check("CalculiX matches one formulation within the .dat's one-step bound", len(within) >= 1,
          f"within {IDENTIFY_TOL:.1e} K: {', '.join(within) or 'neither - the row stops here (sealed)'}")
    return (min(within, key=lambda m: found[m]) if within else None), ccx, mesh


def fuel_case(mass):
    print(f"(iii) case (1): the KRUSTY fuel with {CASE1_P:g} W and M3-4's stated loss, CalculiX against g4fem {mass}")
    options = {"mesh_size": FUEL_MESH, "loss": dict(LOSS)}
    ccx, mesh = calculix_steps("fuel", FUEL, RHO1, CP1, K1, T0, CASE1_P, **options)
    print(f"     mesh: {fingerprint(mesh)}")
    solid = g4fem.Solid(mesh)
    films, said = g4native.films_for(options, "Fuel", solid)
    for line in said:
        print(f"     {line}")
    out, _solid, op, _places = g4fem_steps(mesh, K1, RHO1 * CP1, T0, mass, STEPS, film=films, watts=CASE1_P)
    worst = max(float(np.max(np.abs(a - b))) for a, b in zip(out, ccx))
    check("g4fem against CalculiX at every node over the steps", worst <= CASE1_TOL,
          f"largest {worst:.3e} K against {CASE1_TOL:.6f} K")
    flows = op.face_flows(K1, np.full(op.states, LOSS["at"]), film=films)
    h, _around = films["outer"]
    area = sum(float(np.sum(solid.face(f)[1][solid.face(f)[0]])) for f in LOSS["faces"])
    arithmetic = h * area * (LOSS["at"] - LOSS["surroundings"])
    check("M3-4: the loss at a uniform 473.15 K is its 30 W, two ways",
          abs(-sum(flows.values()) - LOSS["watts"]) <= LOSS_TOL and abs(arithmetic - LOSS["watts"]) <= LOSS_TOL,
          f"face_flows {-sum(flows.values()):.12f} W, h A dT {arithmetic:.12f} W, against {LOSS['watts']:g} W")


def box_case(mass, ccx, mesh):
    print(f"(iii) case (2): the cooling box, against its discrete closed form and CalculiX (g4fem {mass})")
    films = {face: (BOX_H, T0) for face in BOX_FACES}
    out, solid, op, places = g4fem_steps(mesh, BOX_K, BOX_RHO * BOX_CP, BOX_T0, "lumped", STEPS, film=films)
    area = 6 * 0.01 ** 2
    lam = BOX_H * area / (BOX_RHO * BOX_CP * solid.volume)
    worst = 0.0
    for n, values in enumerate(out, start=1):
        mean = float(np.sum(op.measures * values[places]) / np.sum(op.measures))
        discrete = T0 + (BOX_T0 - T0) * (1 + lam * DT) ** -n
        worst = max(worst, abs(mean - discrete) / (BOX_T0 - T0))
    check("(a) g4fem lumped's mean against T_out + (T0 - T_out)(1 + lambda dt)^-N", worst <= BIOT_SHARE,
          f"worst {100 * worst:.3f} % of (T0 - T_out) against {100 * BIOT_SHARE:g} % (Biot / 3, derived)")
    print(f"     said: after {STEPS} steps the continuous form gives {math.exp(-lam * STEPS * DT):.4f} of the start "
          f"against backward Euler's {(1 + lam * DT) ** -STEPS:.4f}")
    same, *_ = g4fem_steps(mesh, BOX_K, BOX_RHO * BOX_CP, BOX_T0, mass, STEPS, film=films)
    worst = max(float(np.max(np.abs(a - b))) for a, b in zip(same, ccx))
    check("(b) g4fem against CalculiX at every node over the steps", worst <= CASE2_TOL,
          f"largest {worst:.3e} K against {CASE2_TOL:.6f} K")


def tetrahedron():
    print("(iii) case (2c): a single regular tetrahedron, all four faces under the film - a body that is lumped")
    s = 0.005
    points = [[s, s, s], [s, -s, -s], [-s, s, -s], [-s, -s, s]]
    faces = {"f1": [0, 1, 2], "f2": [0, 3, 1], "f3": [1, 3, 2], "f4": [2, 3, 0]}
    mesh = Mesh("Tet", "body", points, "tetra", [[0, 1, 2, 3]],
                faces={name: sorted(tri) for name, tri in faces.items()},
                face_cells={name: [tuple(tri)] for name, tri in faces.items()})
    films = {name: (BOX_H, T0) for name in faces}
    out, solid, op, _places = g4fem_steps(mesh, BOX_K, BOX_RHO * BOX_CP, BOX_T0, "lumped", STEPS, film=films)
    edge = 2 * math.sqrt(2) * s
    area = 4 * math.sqrt(3) / 4 * edge ** 2
    lam = BOX_H * area / (BOX_RHO * BOX_CP * solid.volume)
    worst = 0.0
    for n, values in enumerate(out, start=1):
        discrete = T0 + (BOX_T0 - T0) * (1 + lam * DT) ** -n
        worst = max(worst, float(np.max(np.abs(values - discrete))) / discrete)
    check("every node at T_out + (T0 - T_out)(1 + lambda dt)^-N", worst <= TET_TOL,
          f"lambda {lam:.6f} /s, worst relative {worst:.3e} against {TET_TOL:g}")


def main():
    adiabatic()
    slab()
    mass, ccx, mesh = identify()
    if mass is None:
        print(f"\nFAIL: CalculiX matches neither formulation; the row stops here (sealed). {len(failures)} check(s)")
        return 1
    fuel_case(mass)
    box_case(mass, ccx, mesh)
    tetrahedron()
    if failures:
        print(f"\nFAIL: {len(failures)} check(s): {', '.join(failures)}")
        return 1
    print(f"\nPASS: a meshed body heats over time on the app's clock - exact where it can be, first order where it "
          f"must be, and CalculiX's own transient ({mass}) agrees node for node")
    return 0


if __name__ == "__main__":
    sys.exit(main())
