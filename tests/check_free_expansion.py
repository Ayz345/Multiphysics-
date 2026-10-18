"""
Stage 8, M1a (Gate's ruling 3): CalculiX's displacement as three components, checked two ways, by its sealed statement
(C:/dev/stage8_measurements/m1/m1a/M1A_STATEMENT.md).

  1. Two readers of one answer: the shipped cube deck asked `displacement` and `displacement_vector` in one solve; the
     vector's length equals the magnitude at every node.
  2. A free thermal expansion of a body the app meshes itself (meshfem, CalculiX backend), held against rigid motion
     only, against its closed form u = alpha dT (x - x_A) at every node; the small-strain number beside it.

    python tests/check_free_expansion.py
"""
import json
import math
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4engine  # noqa: E402

# -- the statement's numbers ------------------------------------------------------------------------------------------
CUBE_T = 393.15
READERS_TOL = 1e-15
BALL = {"name": "Ball", "shape": "sphere", "unit": "m", "params": {"rmin": 0.0, "rmax": 0.05}}
MESH_SIZE, CONDUCTIVITY, HELD = 0.008, 50.0, 400.0
ALPHA, E, NU, REFERENCE = 1.0e-5, 2.0e11, 0.3, 300.0
CLOSED_TOL, STRAIN_BOUND, TEMPERATURE_TOL = 1e-6, 0.1, 1e-9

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


def vectors(field):
    v = list(field.values)
    return [v[i:i + 3] for i in range(0, len(v), 3)]


def two_readers():
    print("1. two readers of one CalculiX answer (examples/engines/calculix.json)")
    work = Path(tempfile.mkdtemp(prefix="free_expansion_cube_"))
    # A copy of the shipped connection whose only change is an output for the vector, the same node set as the
    # magnitude's; the deck is the shipped one, by its absolute path.
    shipped = ROOT / "examples/engines/calculix.json"
    data = json.loads(shipped.read_text(encoding="utf-8"))
    data["outputs"]["displacement_vector"] = dict(data["outputs"]["displacement"])
    for key in ("case", "executable", "python"):
        if isinstance(data.get(key), str) and not Path(data[key]).is_absolute():
            data[key] = str((shipped.parent / data[key]).resolve())
    copy = work / "calculix_vector.json"
    copy.write_text(json.dumps(data, indent=1), encoding="utf-8")
    fem = adapter("fem", copy, work)
    body = g4engine.RegionSnapshot("Body", 1e-6, 7.85e-3, 7850.0, CUBE_T)
    answer = fem.evaluate(g4engine.Request([("displacement", "Body"), ("displacement_vector", "Body")], [body],
                                           geometry={"volumes": [{"name": "Body"}]},
                                           inputs={"temperature": {"Body": CUBE_T}}, usage="per_step"))
    assert not answer.errors, answer.errors
    magnitude = list(answer.mesh_fields[("displacement", "Body")].values)
    vector = vectors(answer.mesh_fields[("displacement_vector", "Body")])
    lengths = [math.sqrt(math.fsum(c * c for c in u)) for u in vector]
    worst = max(abs(a - b) for a, b in zip(lengths, magnitude))
    scale = max(magnitude)
    check("the vector's length is the magnitude at every node",
          len(lengths) == len(magnitude) and worst <= READERS_TOL * scale,
          f"{len(lengths)} nodes, worst |difference| {worst:.3e} m against {READERS_TOL:g} x {scale:.6e} m")


def connection(folder, **drop):
    data = {"mesh_size": MESH_SIZE, "conductivity": CONDUCTIVITY, "where": ["Ball"],
            "boundary": {"Ball": {"surface": HELD}}, "backend": "calculix",
            "expansion": ALPHA, "youngs_modulus": E, "poisson_ratio": NU, "expansion_reference": REFERENCE,
            "executable": str(ROOT / "tools/solvers/calculix/ccx_static.exe"),
            "python": str(ROOT / ".venv-engines/Scripts/python.exe"), "timeout": 900}
    for key in drop:
        data.pop(key)
    path = folder / "ball_meshfem.json"
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return path


def ask(config, work):
    mesh = adapter("meshfem", config, work)
    volume = 4.0 / 3.0 * math.pi * 0.05 ** 3
    body = g4engine.RegionSnapshot("Ball", volume, volume * 7850.0, 7850.0, REFERENCE)
    return mesh.evaluate(g4engine.Request([("temperature", "Ball"), ("displacement_vector", "Ball")], [body],
                                          geometry={"volumes": [BALL]}, usage="precompute"))


def free_expansion():
    print("2. a free thermal expansion of the app's sphere, against u = alpha dT (x - x_A)")
    work = Path(tempfile.mkdtemp(prefix="free_expansion_ball_"))
    answer = ask(connection(work), work)
    assert not answer.errors, answer.errors
    field = answer.mesh_fields[("displacement_vector", "Ball")]
    points = [tuple(p) for p in field.mesh.points]
    u = vectors(field)
    temperature = list(answer.mesh_fields[("temperature", "Ball")].values)
    held = [i for i, w in enumerate(u) if w == [0.0, 0.0, 0.0]]
    check("one node held in all three", len(held) == 1, f"nodes with u = 0: {len(held)}")
    a = points[held[0]]
    d_t = HELD - REFERENCE
    closed = [[ALPHA * d_t * (p[k] - a[k]) for k in range(3)] for p in points]
    largest = max(math.sqrt(math.fsum(c * c for c in w)) for w in closed)
    worst = max(math.sqrt(math.fsum((x - y) ** 2 for x, y in zip(w, c))) for w, c in zip(u, closed))
    check("the displacement is the closed form at every node", worst <= CLOSED_TOL * largest,
          f"{len(points)} nodes, worst |u - alpha dT (x - x_A)| {worst:.3e} m against {CLOSED_TOL:g} x "
          f"{largest:.6e} m ({worst / largest:.3e} of the largest)")
    edges = set()
    for cell in field.mesh.cells:
        for i in range(len(cell)):
            for j in range(i + 1, len(cell)):
                edges.add((min(cell[i], cell[j]), max(cell[i], cell[j])))
    smallest = min(math.dist(points[p], points[q]) for p, q in edges)
    biggest = max(math.sqrt(math.fsum(c * c for c in w)) for w in u)
    ratio = biggest / smallest
    check("the small-strain number (M1-2)", ratio <= STRAIN_BOUND,
          f"largest |u| {biggest:.6e} m / smallest element edge {smallest:.6e} m = {ratio:.4e} (bound {STRAIN_BOUND:g})")
    off = max(abs(t - HELD) for t in temperature)
    check("the solved temperature is the held one everywhere", off <= TEMPERATURE_TOL,
          f"worst |T - {HELD:g} K| {off:.3e} K over {len(temperature)} nodes")
    for note in answer.log:
        if "free thermal expansion" in note:
            print(f"     {note}")
    refused = ask(connection(work, expansion=True), Path(tempfile.mkdtemp(prefix="free_expansion_refused_")))
    words = " ".join(refused.errors)
    check("a body asked without its expansion is refused by name",
          "displacement_vector for Ball" in words and "expansion" in words, words[:160] or "no refusal")


def main():
    two_readers()
    free_expansion()
    if failures:
        print(f"\nFAIL: {len(failures)} check(s): {', '.join(failures)}")
        return 1
    print("\nPASS: a free thermal expansion on the app's own mesh is its closed form at every node, held against rigid "
          "motion only")
    return 0


if __name__ == "__main__":
    sys.exit(main())
