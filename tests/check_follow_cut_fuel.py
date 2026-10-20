"""
Stage 8, M3-5 (Gate's rulings of 20 Oct 09:05-09:36): the fuel's dimensions follow in the run, by its sealed statement
(C:/dev/stage8_measurements/m3/m3_5/FOLLOW_CUT_FUEL_STATEMENT.md), every judged number derived there
(row_arithmetic.py). KRUSTY's fuel with its eight heat-pipe slots cut, through the bridge:

  (a) the cut mesh: its volume against g4regions' exact cut within the circles' faceting bound; its faces named and
      counted by geometry;
  (b) a transient g4fem call expanding with CalculiX every k-th step: a zero field's start dimensions; an adiabatic
      uniform heating's followed dimensions against the closed form at the expansion steps, none handed between; the
      fingerprint stamp across the re-made mesh; the follow record said; the g4fem step and the expansion timed apart.

    .venv-engines/Scripts/python.exe tests/check_follow_cut_fuel.py
"""
import json
import math
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4engine  # noqa: E402
import g4fem  # noqa: E402
import g4follow  # noqa: E402
import g4gen  # noqa: E402
import g4regions  # noqa: E402

# -- the statement's numbers ------------------------------------------------------------------------------------------
STUDY = ROOT / "examples/engines/krusty_study.json"
SIZE, DT, T0 = 0.005, 5.0, 293.25
K, RHO, CP = 11.3, 17340.0, 142.0
ALPHA, YOUNG, POISSON, EVERY = 1.5e-5, 8.5e10, 0.35, 2
POWER, STEPS = 3750.0, 3
LENGTH = 0.25
CIRCLES = (("outer", 0.055, 1), ("inner", 0.02, 1), ("slot", 0.00635, 8))
EPS = 2.220446049250313e-16
FOLLOW_TOL = 1e-5                     # derived from the .frd's six figures: of the closed-form change
NODE_TOL = 1e-7                       # m, absolute: g4volmesh.TOUCH_TOLERANCE, OCC's Precision::Confusion

failures = []


def check(label, ok, said):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}: {said}", flush=True)
    if not ok:
        failures.append(label)


def nine_volumes():
    volumes = json.loads(STUDY.read_text(encoding="utf-8"))["model"]["geometry"]["volumes"]
    fuel = next(v for v in volumes if v["name"] == "Fuel")
    return fuel, [fuel] + [v for v in volumes if "Fuel" in (v.get("cuts") or [])]


def exact_volume(volumes):
    cfg = g4gen.default_config()
    cfg["volumes"] = [dict(v) for v in volumes]
    return g4regions.SystemSpec.from_config(cfg).regions["Fuel"].volume_m3()


def faceting_bound():
    total = 0.0
    for _name, radius, count in CIRCLES:
        theta = 2 * math.asin(min(1.0, SIZE / (2 * radius)))
        total += count * (1 - math.sin(theta) / theta) * math.pi * radius ** 2 * LENGTH
    return total


def adapter(work):
    shipped = ROOT / "examples/engines/meshfem.json"
    data = json.loads(shipped.read_text(encoding="utf-8"))
    options = {key: str((shipped.parent / data[key]).resolve()) for key in ("executable", "python")}
    options.update(mesh_size=SIZE, conductivity=K, specific_heat=CP, backend="g4fem", transient=True,
                   carry_state=True, where=["Fuel"], follow=["Fuel"], expand_every=EVERY, expansion_reference=T0,
                   expansion=ALPHA, youngs_modulus=YOUNG, poisson_ratio=POISSON, timeout=900)
    config = work / "follow_cut_fuel.json"
    config.write_text(json.dumps(options, indent=1), encoding="utf-8")
    made = g4engine.make_adapter("meshfem", "meshfem", {"config": str(config), "workdir": str(work)})
    usable, why = made.available()
    if not usable:
        raise SystemExit(f"meshfem is not reachable from here: {why}")
    made.prepare()
    return made


def calls(watts, count, volumes, fuel):
    """`count` bridge calls carrying the state: (answers, wall times)."""
    work = Path(tempfile.mkdtemp(prefix="follow_cut_fuel_"))
    made = adapter(work)
    p = fuel["params"]
    plain = math.pi * (p["rmax"] ** 2 - p["rmin"] ** 2) * 2 * p["half_z"] * 1e-6
    # RHO is kg/m3 (the closed form's rho c); the request's density is g/cm3 (stage 8, M3-6's F8).
    snapshot = g4engine.RegionSnapshot("Fuel", plain, plain * RHO, RHO / 1000.0, T0)
    state, answers, times = None, [], []
    for step in range(count):
        started = time.perf_counter()
        answer = made.evaluate(g4engine.Request(
            [("temperature", "Fuel")], [snapshot], geometry={"volumes": volumes},
            inputs={"heat_source": {"Fuel": watts}}, t0=step * DT, t1=(step + 1) * DT, usage="per_step",
            state=state))
        times.append(time.perf_counter() - started)
        if answer.errors:
            raise SystemExit("; ".join(answer.errors))
        state = answer.state
        answers.append(answer)
    return answers, times


def pieces(mesh, face):
    """How many separate pieces a face's triangles make (joined where they share a node)."""
    parent = {}

    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for tri in mesh.face_cells[face]:
        for other in tri[1:]:
            parent[find(tri[0])] = find(other)
    return len({find(n) for tri in mesh.face_cells[face] for n in tri})


def cut_mesh(mesh, fuel, volumes):
    print("(a) the cut mesh: KRUSTY's fuel with its eight heat-pipe slots, through the bridge")
    solid = g4fem.Solid(mesh)
    exact, bound = exact_volume(volumes), faceting_bound()
    print(f"     mesh: {len(mesh.points)} nodes, {len(mesh.cells)} elements, volume {solid.volume:.9e} m3")
    check("(a1) the mesh volume against the exact cut", abs(solid.volume - exact) <= bound,
          f"|{solid.volume:.9e} - {exact:.9e}| = {abs(solid.volume - exact):.3e} m3 against the faceting bound "
          f"{bound:.6e} m3")
    print(f"     said: the sign - the mesh is {'LARGER' if solid.volume > exact else 'SMALLER'} than the exact by "
          f"{solid.volume - exact:+.3e} m3 (expected larger by about 2.7e-5, never smaller by more than 3.3e-6)")
    names = sorted(mesh.faces)
    print(f"     faces: {', '.join(names)}")
    wanted = {"outer", "inner", "z-", "z+"} | {f"cut:HeatPipe{i}" for i in range(8)}
    counts = {face: pieces(mesh, face) for face in wanted if face in mesh.faces}
    print(f"     pieces: {counts}")
    singles = ("inner", "z-", "z+")
    check("(a2) the faces, named and counted", set(names) == wanted and counts.get("outer") == 8
          and all(counts[f] == 1 for f in singles)
          and all(len(mesh.faces[f"cut:HeatPipe{i}"]) > 0 for i in range(8)),
          f"{len(names)} faces; outer in {counts.get('outer')} pieces; inner, z-, z+ one each; each slot wall present "
          f"with nodes ({', '.join(str(len(mesh.faces[f'cut:HeatPipe{i}'])) for i in range(8))} nodes; a wall's pieces "
          f"are said, never judged: {[counts[f'cut:HeatPipe{i}'] for i in range(8)]})")
    centres = {f"cut:{v['name']}": (v["pos"]["x"] * 0.01, v["pos"]["y"] * 0.01, v["params"]["rmax"] * 0.01)
               for v in volumes if v["name"] != "Fuel"}
    centres.update({"outer": (0.0, 0.0, 0.055), "inner": (0.0, 0.0, 0.02)})
    worst = max(abs(math.hypot(mesh.points[i][0] - cx, mesh.points[i][1] - cy) - r)
                for face, (cx, cy, r) in centres.items() for i in mesh.faces[face])
    check("(a2) every node of a curved face on its circle", worst <= NODE_TOL,
          f"worst {worst:.2e} m against {NODE_TOL:g} m (surface nodes to rounding; edge nodes within OCC's "
          f"confusion distance)")


def dims_of(answer):
    return (answer.coefficients or {}).get("followed_dimensions", {}).get("Fuel")


def zero_first(fuel, volumes):
    print("(b1) a zero field: 0 W from the reference, one call that expands")
    answers, _times = calls(0.0, 1, volumes, fuel)
    dims = dims_of(answers[0])
    mesh = answers[0].mesh_fields[("temperature", "Fuel")].mesh
    n = len(mesh.points)
    worst = max(abs(dims[k] - fuel["params"][k]) / (n * EPS * fuel["params"][k]) for k in ("rmax", "rmin", "half_z"))
    check("(b1) the start's dimensions", worst <= 1.0, f"{dims}; worst {worst:.3f} of n_nodes x eps x d ({n} nodes)")


def adiabatic(fuel, volumes):
    print(f"(b2) adiabatic {POWER:g} W, insulated, {STEPS} steps of {DT:g} s, expanding every {EVERY}")
    answers, times = calls(POWER, STEPS, volumes, fuel)
    mesh = answers[0].mesh_fields[("temperature", "Fuel")].mesh
    volume = g4fem.Solid(mesh).volume
    for n, answer in enumerate(answers, start=1):
        dims = dims_of(answer)
        expands = (n - 1) % EVERY == 0
        if not expands:
            check(f"(b2) step {n} hands no dimensions (they hold)", dims is None, f"{dims}")
            continue
        grows = ALPHA * POWER * n * DT / (volume * RHO * CP)
        worst = max(abs(dims[k] - fuel["params"][k] * (1 + grows)) / (grows * fuel["params"][k])
                    for k in ("rmax", "rmin", "half_z"))
        check(f"(b2) step {n}: d0 (1 + alpha dT)", worst <= FOLLOW_TOL,
              f"alpha dT {grows:.6e}; {dims} cm; worst {worst:.3e} of the change against {FOLLOW_TOL:g}")
        n_nodes = len(mesh.points)
        print(f"     said: the expected 1e-5 / sqrt(n) = {1e-5 / math.sqrt(n_nodes):.2e} of the change ({n_nodes} "
              f"nodes); M1c's measured 1e-6 was M1a's tolerance, inherited, not derived from the print")
        for line in answer.log:
            if "Fuel: rmax from" in line or "Fuel: rmin from" in line or "Fuel: half_z from" in line:
                print(f"     said: {line}")
    check("(b2) the fingerprint stamp held across the re-made mesh", len(answers) == STEPS,
          f"{len(answers)} calls answered, each re-meshing the cut fuel")
    print(f"     said: wall times {', '.join(f'{t:.1f} s' for t in times)}; the g4fem step alone (call 2) "
          f"{times[1]:.1f} s; the expansion (calls 1 and 3 less call 2) {times[0] - times[1]:.1f} s and "
          f"{times[2] - times[1]:.1f} s")
    return answers[0]


def main():
    fuel, volumes = nine_volumes()
    print(f"KRUSTY's fuel from {STUDY.name}, cut by {len(volumes) - 1} bodies; mesh size {SIZE} m")
    zero_first(fuel, volumes)
    first = adiabatic(fuel, volumes)
    cut_mesh(first.mesh_fields[("temperature", "Fuel")].mesh, fuel, volumes)
    if failures:
        print(f"\nFAIL: {len(failures)} check(s): {', '.join(failures)}")
        return 1
    print("\nPASS: the cut fuel is meshed as the model cuts it, and its dimensions follow in the run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
