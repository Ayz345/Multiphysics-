"""
A CalculiX reference case with a known answer at every place in it.

    python examples/engines/make_tube_case.py

A thick-walled tube under internal pressure, with free ends. Lame's solution,

    sigma_r = A - B / r**2,   sigma_theta = A + B / r**2,   sigma_z = 0
    A = p a**2 / (b**2 - a**2),   B = p a**2 b**2 / (b**2 - a**2)

is exact in three dimensions and not only in plane stress: with no axial stress
and a uniform axial strain, u_r = C1 r + C2 / r and u_z = eps_z z satisfy
equilibrium and compatibility everywhere, so a finite tube with free ends has no
end effects to get wrong. A quarter of it is meshed, held normal to its two
planes of symmetry and to its base - which the exact solution satisfies too -
so nothing about how it is held is an approximation either.

That is what makes it the case for roadmap stage 4. Its von Mises stress,
sqrt(A**2 + 3 B**2 / r**4) with no axial stress, varies through the wall, so a
probe at a radius can be checked against a number; and the largest value, at
the bore, is a different number from the value anywhere else, so asking for
one is visibly not asking for the other.

Writes tube.inp - gmsh linear tetrahedra, SI units, the bore and the outer skin
named as surfaces, the pressure left as {{pressure:Tube}} for the study to
supply - and tube.json, the connection, beside this file.
"""

import json
import math
from pathlib import Path

import gmsh

HERE = Path(__file__).resolve().parent
INNER, OUTER, HEIGHT = 0.010, 0.020, 0.010      # m
SIZE = 0.0006                                   # m, the largest element edge
YOUNG, POISSON = 200e9, 0.3                     # Pa, -
# A linear tetrahedron's faces in the order CalculiX numbers them, as corner
# positions: face 1 is corners 1-2-3, face 2 is 1-4-2, 3 is 2-4-3, 4 is 3-4-1.
TET_FACES = {1: (0, 1, 2), 2: (0, 3, 1), 3: (1, 3, 2), 4: (2, 3, 0)}
# gmsh pads a bounding box by a small absolute amount, so "flat" is judged
# against a hundredth of a millimetre, far above the padding and far below any
# dimension of this tube.
TOLERANCE = 1e-5


def _flat(low, high):
    return abs(high - low) < TOLERANCE


def classify(gmsh):
    """Each boundary surface of the quarter, named from where it is."""
    named = {}
    for dim, tag in gmsh.model.getEntities(2):
        x0, y0, z0, x1, y1, z1 = gmsh.model.getBoundingBox(dim, tag)
        if _flat(x0, x1):
            name = "X0"
        elif _flat(y0, y1):
            name = "Y0"
        elif _flat(z0, z1):
            name = "BASE" if abs(z0) < TOLERANCE else "TOP"
        else:
            reach = max(abs(x1), abs(y1))
            name = "INNER" if abs(reach - INNER) < 1e-5 else "OUTER"
        if name in named:
            raise SystemExit(f"two surfaces both classify as {name}")
        named[name] = tag
    expected = {"X0", "Y0", "BASE", "TOP", "INNER", "OUTER"}
    if set(named) != expected:
        raise SystemExit(f"the quarter tube has surfaces {sorted(named)}, "
                         f"expected {sorted(expected)}")
    return named


def number(value):
    """A coordinate CalculiX can read: it takes at most twenty characters."""
    return f"{value:.13e}"


def lines_of(ids, per=12):
    ids = list(ids)
    return [", ".join(str(i) for i in ids[k:k + per]) for k in range(0, len(ids), per)]


def main(folder=HERE, size=SIZE, executable="../../tools/solvers/calculix/ccx_static.exe"):
    """Write tube.inp and tube.json into `folder`, meshed at `size` - by
    default the shipped case beside this file. A check that asks a question
    at two mesh sizes writes the second into a folder of its own (stage 7),
    naming the solver by an absolute path."""
    folder = Path(folder)
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("tube")
        occ = gmsh.model.occ
        outer = occ.addCylinder(0, 0, 0, 0, 0, HEIGHT, OUTER)
        inner = occ.addCylinder(0, 0, 0, 0, 0, HEIGHT, INNER)
        ring, _ = occ.cut([(3, outer)], [(3, inner)])
        box = occ.addBox(0, 0, 0, 2 * OUTER, 2 * OUTER, HEIGHT)
        quarter, _ = occ.intersect(ring, [(3, box)])
        occ.synchronize()
        if len(quarter) != 1:
            raise SystemExit(f"expected one solid, got {quarter}")
        surfaces = classify(gmsh)
        gmsh.option.setNumber("Mesh.MeshSizeMax", size)
        gmsh.option.setNumber("Mesh.MeshSizeMin", size / 2)
        gmsh.option.setNumber("Mesh.ElementOrder", 1)
        gmsh.model.mesh.generate(3)
        version = gmsh.__version__

        tags, coordinates, _ = gmsh.model.mesh.getNodes()
        nodes = {int(t): tuple(coordinates[3 * i:3 * i + 3]) for i, t in enumerate(tags)}
        kinds, _ids, connectivity = gmsh.model.mesh.getElements(3)
        tets = []
        for kind, corners in zip(kinds, connectivity):
            if int(kind) != 4:
                raise SystemExit(f"unexpected element type {kind}")
            tets.extend(tuple(int(n) for n in corners[4 * i:4 * i + 4])
                        for i in range(len(corners) // 4))
        faces_of = {}
        for number_, tet in enumerate(tets, start=1):
            for face, corners in TET_FACES.items():
                faces_of[frozenset(tet[c] for c in corners)] = (number_, face)

        def nodes_on(name):
            found, _c, _p = gmsh.model.mesh.getNodes(2, surfaces[name],
                                                     includeBoundary=True)
            return sorted({int(t) for t in found})

        def element_faces(name):
            kinds, _i, corners = gmsh.model.mesh.getElements(2, surfaces[name])
            out = []
            for kind, flat in zip(kinds, corners):
                for i in range(len(flat) // 3):
                    key = frozenset(int(n) for n in flat[3 * i:3 * i + 3])
                    if key not in faces_of:
                        raise SystemExit(f"a triangle of {name} is no face of "
                                         f"any tetrahedron")
                    out.append(faces_of[key])
            return sorted(out)

        held = {name: nodes_on(name) for name in ("X0", "Y0", "BASE")}
        loaded = {name: element_faces(name) for name in ("INNER", "OUTER")}
    finally:
        gmsh.finalize()

    deck = ["*HEADING",
            f"A quarter of a thick-walled tube under internal pressure, SI units. "
            f"make_tube_case.py, gmsh {version}"]
    deck.append("*NODE, NSET=NALL")
    deck.extend(f"{tag}, {number(x)}, {number(y)}, {number(z)}"
                for tag, (x, y, z) in sorted(nodes.items()))
    deck.append("*ELEMENT, TYPE=C3D4, ELSET=TUBE")
    deck.extend(f"{i}, {a}, {b}, {c}, {d}" for i, (a, b, c, d) in enumerate(tets, start=1))
    for name, ids in held.items():
        deck.append(f"*NSET, NSET={name}")
        deck.extend(lines_of(ids))
    for name, faces in loaded.items():
        deck.append(f"*SURFACE, NAME={name}, TYPE=ELEMENT")
        deck.extend(f"{element}, S{face}" for element, face in faces)
    deck += ["*MATERIAL, NAME=STEEL", "*ELASTIC", f"{YOUNG:.6e}, {POISSON}",
             "*SOLID SECTION, ELSET=TUBE, MATERIAL=STEEL",
             # Held only normal to the planes the exact solution is symmetric
             # about, and to the base it expands away from: rigid-body motion
             # is gone and nothing the tube does is resisted.
             "*BOUNDARY", "X0, 1, 1", "Y0, 2, 2", "BASE, 3, 3",
             "*STEP", "*STATIC",
             "*DSLOAD", "INNER, P, {{pressure:Tube}}",
             "*END STEP"]
    (folder / "tube.inp").write_text("\n".join(deck) + "\n", encoding="utf-8")

    connection = {
        "case": "tube.inp",
        "executable": executable,
        "fixed_geometry": True,
        "where": ["Tube"],
        "needs": ["pressure"],
        # The deck's axis is the tube's and its base is at z = 0; the body the
        # app describes is centred on its own middle.
        "origin": {"Tube": [0.0, 0.0, HEIGHT / 2]},
        "outputs": {
            quantity: {"Tube": {"set": "TUBE", "scale": 1}}
            for quantity in ("stress_vm", "stress", "strain", "displacement")},
        "note": (f"A quarter of a tube, bore {INNER * 2 * 1000:g} mm, outside "
                 f"{OUTER * 2 * 1000:g} mm, {HEIGHT * 1000:g} mm long, in "
                 f"{len(tets)} linear tetrahedra on {len(nodes)} nodes, held on "
                 f"its planes of symmetry. By symmetry its means are the whole "
                 f"tube's. Lame: E = {YOUNG:g} Pa, nu = {POISSON}."),
        "timeout": 900,
    }
    (folder / "tube.json").write_text(json.dumps(connection, indent=2) + "\n",
                                    encoding="utf-8")
    print(f"tube.inp: {len(nodes)} nodes, {len(tets)} tetrahedra, "
          f"{len(loaded['INNER'])} faces on the bore, "
          f"{sum(len(v) for v in held.values())} held node entries")


if __name__ == "__main__":
    main()
