"""Roadmap stage 6b, DAGMC measured against CSG - step 1: the pin's surface as the finite-element solve sees it.

    python pin_surface.py <tree> <out_dir>

Meshes study 28's `Fuel` body (a solid cylinder, r = 0.41 cm, 40 cm long) with
the app's own mesher (`g4volmesh`, gmsh) at the study's 1.5 mm and at 0.75 mm,
and writes the boundary of each mesh - every tetrahedron face that belongs to
one tetrahedron only, turned to face outward - as vertices in cm and
triangles, for `vertices_to_h5m` to make a DAGMC surface of. So the DAGMC
transport would track on the very surface the FE solve's elements have.
Also writes each mesh's enclosed volume against the cylinder's.
Read-only on the tree.
"""
import json
import math
import os
import sys

TREE = os.path.abspath(sys.argv[1])
OUT = os.path.abspath(sys.argv[2])
sys.path.insert(0, TREE)
os.chdir(TREE)

import g4volmesh  # noqa: E402

with open(os.path.join(TREE, "studies", "28_coupled_pin.json"),
          encoding="utf-8") as handle:
    study = json.load(handle)
volume = next(v for v in study["model"]["geometry"]["volumes"]
              if v["name"] == "Fuel")
import g4placement  # noqa: E402
refused = g4placement.refuse_repeated(
    [volume], "this DAGMC surface", "is written for the one pin")
if refused:
    raise SystemExit(refused)
refused = g4placement.refuse_placed(
    [volume], {v["name"]: v for v in study["model"]["geometry"]["volumes"]},
    "this DAGMC surface",
    "is written in the pin's own frame, where the CSG it is measured against is")
if refused:
    raise SystemExit(refused)
R, H = 0.41e-2, 40.0e-2                 # m
EXACT = math.pi * R * R * H


def signed(a, b, c, d):
    """Six times the signed volume of tetrahedron a b c d."""
    ab = [b[i] - a[i] for i in range(3)]
    ac = [c[i] - a[i] for i in range(3)]
    ad = [d[i] - a[i] for i in range(3)]
    return (ab[0] * (ac[1] * ad[2] - ac[2] * ad[1])
            - ab[1] * (ac[0] * ad[2] - ac[2] * ad[0])
            + ab[2] * (ac[0] * ad[1] - ac[1] * ad[0]))


def surface(size):
    body = g4volmesh.Body.from_volume(volume)
    body.mesh(size=size)
    nodes = body.nodes                      # id -> (x, y, z) in m
    count, owner = {}, {}
    for _ident, corners in body.elements:
        tet = list(corners[:4])
        if signed(*(nodes[n] for n in tet)) < 0:
            tet[1], tet[2] = tet[2], tet[1]
        a, b, c, d = tet
        # Faces of a positively oriented tet, each wound outward.
        for face in ((a, c, b), (a, b, d), (a, d, c), (b, c, d)):
            key = tuple(sorted(face))
            count[key] = count.get(key, 0) + 1
            owner[key] = face
    outer = [owner[k] for k, n in count.items() if n == 1]
    used = sorted({n for tri in outer for n in tri})
    index = {n: i for i, n in enumerate(used)}
    vertices = [[c * 100.0 for c in nodes[n]] for n in used]      # cm
    triangles = [[index[n] for n in tri] for tri in outer]
    enclosed = sum(signed(*(nodes[n] for n in corners[:4])) / 6.0
                   for _i, corners in body.elements)
    enclosed = abs(enclosed)
    # The same volume from the surface alone (divergence theorem), as a
    # check that the triangles close and face outward.
    from_surface = sum(signed([0.0, 0.0, 0.0], vertices[t[0]], vertices[t[1]],
                              vertices[t[2]]) / 6.0 for t in triangles) * 1e-6
    return {"size_m": size, "nodes": len(nodes), "tets": len(body.elements),
            "triangles_n": len(triangles), "vertices_n": len(vertices),
            "meshed_m3": enclosed, "surface_m3": from_surface,
            "exact_m3": EXACT, "deficit": (EXACT - enclosed) / EXACT,
            "vertices_cm": vertices, "triangles": triangles}


def main():
    os.makedirs(OUT, exist_ok=True)
    for size in (0.0015, 0.00075):
        got = surface(size)
        name = f"pin_surface_{size * 1e3:g}mm.json".replace(".", "p", 1)
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as handle:
            json.dump(got, handle)
        print(f"{size * 1e3:g} mm: {got['nodes']} nodes, {got['tets']} tets, "
              f"{got["triangles_n"]} boundary triangles; encloses "
              f"{got['meshed_m3']:.6e} m3 (surface says {got['surface_m3']:.6e})"
              f" of {EXACT:.6e}: deficit {100 * got['deficit']:.3f} %  -> {name}")


if __name__ == "__main__":
    main()
