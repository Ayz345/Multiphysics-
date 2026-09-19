"""Second review of stage 5: the probes behind problems_stage5_review2.md.

Each probe prints what the code does rather than asserting it, so the file
runs to the end on the defective code. F1 and F4 need gmsh, and F1 also needs
the CalculiX executable the solver checks use; either is skipped, and says so,
when it is absent. Everything else needs only scikit-fem.

    python tests/repro_stage5_review2.py
"""
import os
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import g4fem                                           # noqa: E402
from g4meshfield import Mesh                           # noqa: E402
from test_fem_backend import box                       # noqa: E402

CCX = ROOT / "tools" / "solvers" / "calculix" / "ccx_static.exe"


def has_gmsh():
    try:
        import gmsh                                    # noqa: F401
    except ImportError:
        return False
    return True


def gmsh_box(half, size):
    import g4volmesh
    body = g4volmesh.Body.from_volume(
        {"name": "Block", "shape": "box", "unit": "m",
         "params": {"half_x": half, "half_y": half, "half_z": half}})
    body.mesh(size=size)
    return body


def attempt(label, call):
    """Run a solve; say whether it raised, warned or returned, and what."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            u = np.asarray(call())
        except Exception as error:                     # noqa: BLE001
            print(f"  {label}: raised {type(error).__name__}: "
                  f"{str(error)[:90]}")
            return
    said = ", ".join(sorted({w.category.__name__ for w in caught})) or "none"
    if np.isfinite(u).all():
        shown = f"{u.min():.4g} to {u.max():.4g}"
    else:
        shown = f"{int((~np.isfinite(u)).sum())} of {u.size} values not finite"
    print(f"  {label}: returned {shown}; warnings: {said}")


def f1_backends_disagree_at_a_shared_edge():
    """meshfem's two backends, one saved boundary, two different contracts."""
    print("F1 - two held faces meeting at an edge, through both of meshfem's "
          "backends")
    if not has_gmsh():
        print("  skipped: gmsh is not installed here")
        return
    body = gmsh_box(0.05, 0.02)
    held = {"x-": 600.0, "y-": 300.0}
    try:
        g4fem.Solid(body.to_mesh()).operator(held=tuple(held)).solve(
            1.0, held=held)
        print("  g4fem: solved")
    except g4fem.FemError as error:
        print(f"  g4fem: refused - {str(error)[:80]}...")
    if not CCX.exists():
        print(f"  CalculiX half skipped: {CCX} is not here")
        return
    import g4volmesh
    shared = sorted(set(body.face_nodes["x-"]) & set(body.face_nodes["y-"]))
    centre = min(body.nodes, key=lambda n: sum(c * c for c in body.nodes[n]))

    def calculix(boundary, faces):
        body.face_nodes = faces
        deck = body.heat_deck(conductivity=10.0, boundary=boundary)
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "job.inp").write_text(deck)
            run = subprocess.run([str(CCX), "-i", "job"], cwd=folder,
                                 capture_output=True, text=True, timeout=600)
            field = g4volmesh.read_field(Path(folder, "job.dat").read_text(),
                                         body.nodes)
        refused = "*ERROR" in run.stdout.upper()
        return field, refused

    original = dict(body.face_nodes)
    field, refused = calculix(held, original)
    print(f"  CalculiX, faces x- 600 K and y- 300 K: "
          f"{'refused' if refused else 'ran'}; the {len(shared)} shared "
          f"nodes held at {sorted({round(field[n], 6) for n in shared})} K; "
          f"centre {field[centre]:.3f} K")
    # The same faces, the same values - only the name of the cold face
    # changed, so it sorts before the hot one in the deck.
    renamed = dict(original)
    renamed["a-cold"] = renamed.pop("y-")
    field, refused = calculix({"x-": 600.0, "a-cold": 300.0}, renamed)
    print(f"  CalculiX, the same two faces with y- renamed 'a-cold': "
          f"{'refused' if refused else 'ran'}; the shared nodes held at "
          f"{sorted({round(field[n], 6) for n in shared})} K; centre "
          f"{field[centre]:.3f} K")
    body.face_nodes = original


def f2_a_steady_problem_with_no_answer():
    """No held face and nothing that fixes the level: no steady state."""
    print("F2 - a steady solve that has no answer")
    for label, solid in (("27 nodes, dense", g4fem.Solid(box(2, 2, 2, 1, 1, 1))),
                         ("216 nodes, sparse",
                          g4fem.Solid(box(5, 5, 5, 1, 1, 1)))):
        op = solid.operator(exchanging=("x-",))
        attempt(f"{label}, 10 W/m2 in through x-, nothing held",
                lambda: op.solve(1.0, flux={"x-": 10.0}))
        attempt(f"{label}, a source and a film whose h is 0",
                lambda: op.solve(1.0, film={"x-": (0.0, 300.0)},
                                 source=np.full(op.states, 1.0)))
    stack = g4fem.Stack("planar", [0.0, 1.0, 2.0, 3.0], 1.0)
    op = stack.operator(exchanging=("right",), on="faces")
    attempt("a stack's potential with neither face held",
            lambda: op.solve(1.0, flux={"right": 1.0}))


def f3_a_point_no_element_uses():
    """Mesh.usable accepts it; the backend cannot."""
    print("F3 - a mesh carrying a point no tetrahedron uses")
    described = box(5, 5, 5, 1, 1, 1).to_dict()
    described.pop("identity", None)
    last = dict(described, points=described["points"] + [[5.0, 5.0, 5.0]])
    mesh = Mesh.from_dict(last)
    mesh.usable("probe")
    print(f"  Mesh.usable accepts it: {len(mesh.points)} points")
    attempt("the spare point last, x- and x+ held",
            lambda: g4fem.Solid(mesh).operator(held=("x-", "x+")).solve(
                1.0, held={"x-": 300.0, "x+": 400.0}))

    def shifted(ids):
        return [i + 1 for i in ids]

    first = dict(described,
                 points=[[5.0, 5.0, 5.0]] + described["points"],
                 cells=[shifted(c) for c in described["cells"]],
                 faces={k: shifted(v) for k, v in described["faces"].items()},
                 face_cells={k: [shifted(f) for f in v]
                             for k, v in described["face_cells"].items()})
    attempt("the spare point first, x- and x+ held",
            lambda: g4fem.Solid(Mesh.from_dict(first)).operator(
                held=("x-", "x+")).solve(1.0,
                                         held={"x-": 300.0, "x+": 400.0}))


def f4_what_a_shared_edge_reports():
    """Two faces held at the same value: who is credited with the edge."""
    print("F4 - each face's flow where two held faces share an edge")
    if not has_gmsh():
        print("  skipped: gmsh is not installed here")
        return
    body = gmsh_box(0.5, 0.25)
    solid = g4fem.Solid(body.to_mesh())
    held = {"x-": 300.0, "y-": 300.0}
    for order in (("x-", "y-"), ("y-", "x-")):
        op = solid.operator(held=order)
        places = np.array(op.places[:op.states])
        u = op.solve(1.0, held=held, source=solid.measures[places] * 1000.0)
        flows = op.face_flows(1.0, u[:op.states], held=held)
        print(f"  named {order[0]} first: x- {flows['x-']:.3f} W, "
              f"y- {flows['y-']:.3f} W, together {sum(flows.values()):.3f} W")
    print("  (the cube is symmetric about x = y, so the two faces carry the "
          "same heat; the order decides which is credited with the edge. The "
          "source is put on the free nodes only, as meshfem does, so the "
          "total is less than the 1000 W made)")


def f5_a_coefficient_that_is_not_one():
    print("F5 - a conductivity that is not finite and positive")
    solid = g4fem.Solid(box(3, 3, 3, 1, 1, 1))
    op = solid.operator(held=("x-",), exchanging=("x+",))
    source = solid.measures[np.array(op.places[:op.states])] * 1000.0
    for k in (1.0, -1.0, 0.0, float("nan")):
        attempt(f"k = {k}, heated, x- held at 300 K, x+ filmed to 300 K",
                lambda k=k: op.solve(k, held={"x-": 300.0},
                                     film={"x+": (10.0, 300.0)},
                                     source=source))


if __name__ == "__main__":
    f1_backends_disagree_at_a_shared_edge()
    f2_a_steady_problem_with_no_answer()
    f3_a_point_no_element_uses()
    f4_what_a_shared_edge_reports()
    f5_a_coefficient_that_is_not_one()
