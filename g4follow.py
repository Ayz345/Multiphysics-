"""
g4follow.py - a body's dimensions following its displacement field (stage 8, M1c; Gate's ruling 3, M1-7).

The transport geometry follows the body: each dimension of a box, a tube or a sphere moves by the displacement field's
mean over the faces that bound it, read at the mesh's own nodes - arithmetic on given values, no interpolation between
meshes. The rule, whole:

  box     each half-length from its own face pair: (mean u_x on x+ - mean u_x on x-) / 2, and so for y and z
  tube    half_z from its z+ and z- faces the same way; rmax from its outer curved face (`side` for a solid tube,
          `outer` for a bored one) and rmin from `inner`, each by the mean RADIAL displacement there
  sphere  rmax from its outer face (`surface` solid, `outer` bored) and rmin from `inner`, by the mean radial displacement

A face pair's difference is blind to a rigid translation. A radial mean is not, so the radial change is fitted by least
squares together with the translation (u.n = dr + t.n over the face's nodes, n each node's direction from the centre of
the body's own nodes' box) - the translation the holding chose is fitted out, not assumed to be the body's mean
displacement, which a mesh whose nodes crowd to one side makes it not (M1c's first check run, 1.8e-3 short). The centre is NOT followed in M1: a free body's displacement holds a rigid
motion that only its holding sets (3-2-1 at a pole moves the centre of a sphere growing about that pole), so following
it would move the body by a choice nobody made physically; a dimension does not see it. The rule is exact for a uniform
dilatation and an approximation otherwise: the record says so, and M2 measures the approximation on KRUSTY's field (each
face's mean against its extremes, as a number - `follow`'s record carries both).

A shape it does not cover (a mesh, a CAD part) is refused by name. Standard library only, and g4placement (itself
standard library only) for the volume list.
"""

import copy
import math

import g4placement

UNIT_M = {"mm": 1e-3, "cm": 1e-2, "m": 1.0}
# The unit followed dimensions are handed in, as numbers only (stage 8, M3-2 and M3-5, Gate's ruling F1): one
# constant names it, the worker converts to it, and a feedback block in another unit is refused by name.
FOLLOWED_UNIT = "cm"


class FollowError(ValueError):
    """Why this body's dimensions cannot be followed, in words the person can act on."""


def _vectors(field):
    v = list(field.values)
    if field.components != 3 or field.location != "point":
        raise FollowError(f"a displacement to follow is three components at points, not {field.components} at "
                          f"{field.location}s")
    return [v[i:i + 3] for i in range(0, len(v), 3)]


def _face(mesh, name, label):
    nodes = sorted(set((mesh.faces or {}).get(name) or ()))
    if not nodes:
        raise FollowError(f"{label}: its mesh names no face {name!r} (it names {', '.join(sorted(mesh.faces or {}))})")
    return nodes


def _least_squares(rows, values):
    """The least-squares solution of rows . x = values, by the normal equations and Gaussian elimination with partial
    pivoting - a handful of unknowns, the standard library alone."""
    m = len(rows[0])
    a = [[math.fsum(r[i] * r[j] for r in rows) for j in range(m)] for i in range(m)]
    b = [math.fsum(r[i] * v for r, v in zip(rows, values)) for i in range(m)]
    for col in range(m):
        pivot = max(range(col, m), key=lambda k: abs(a[k][col]))
        if a[pivot][col] == 0.0:
            raise FollowError("the face's nodes do not fix its radius and its translation apart")
        a[col], a[pivot], b[col], b[pivot] = a[pivot], a[col], b[pivot], b[col]
        for k in range(col + 1, m):
            f = a[k][col] / a[col][col]
            a[k] = [x - f * y for x, y in zip(a[k], a[col])]
            b[k] -= f * b[col]
    x = [0.0] * m
    for i in reversed(range(m)):
        x[i] = (b[i] - math.fsum(a[i][j] * x[j] for j in range(i + 1, m))) / a[i][i]
    return x


def follow(volume, field):
    """(the volume with its dimensions followed, the record). `field` is the body's displacement_vector, in metres,
    on its own mesh in the body's own frame. The record gives, per dimension, the old and new value in the volume's
    unit, the change, the face(s) averaged, the nodes averaged, and the face's extremes beside its mean."""
    name, shape = volume.get("name"), volume.get("shape")
    if shape not in ("box", "tube", "sphere"):
        raise FollowError(f"{name} is a {shape}; a body's dimensions are followed for a box, a tube or a sphere, and a "
                          f"{shape} has none stated to move")
    scale = UNIT_M.get(volume.get("unit", "cm"))
    if scale is None:
        raise FollowError(f"{name}: unit {volume.get('unit')!r} is not mm, cm or m")
    mesh = field.mesh
    points = [tuple(p) for p in mesh.points]
    u = _vectors(field)
    if len(u) != len(points):
        raise FollowError(f"{name}: {len(u)} displacements on {len(points)} points")
    mean_u = [math.fsum(w[k] for w in u) / len(u) for k in range(3)]
    low = [min(p[k] for p in points) for k in range(3)]
    high = [max(p[k] for p in points) for k in range(3)]
    centre = [(low[k] + high[k]) / 2.0 for k in range(3)]
    params = dict(volume.get("params") or {})
    record = {}

    def pair(key, axis, minus, plus):
        lo, hi = _face(mesh, minus, name), _face(mesh, plus, name)
        a = [u[i][axis] for i in lo]
        b = [u[i][axis] for i in hi]
        change = (math.fsum(b) / len(b) - math.fsum(a) / len(a)) / 2.0
        record[key] = {"faces": [minus, plus], "nodes": [len(lo), len(hi)], "change_m": change,
                       "extremes_m": [[min(a), max(a)], [min(b), max(b)]]}
        return change

    def radial(key, face, axial):
        # The radial change and the rigid translation together, by least squares over the face's nodes:
        # u.n = dr + t.n, n the node's direction from the centre (in the plane across the axis, for a tube). Exact for a
        # uniform dilatation under any rigid motion, wherever the nodes crowd; a turn about the centre gives u.n = 0. Taking
        # the body's mean displacement out first instead was 1.8e-3 short on a gmsh sphere, whose nodes crowd to one side
        # (M1c's first check run).
        nodes = _face(mesh, face, name)
        rows, values = [], []
        for i in nodes:
            d = [points[i][k] - centre[k] for k in range(3)]
            w = list(u[i])
            if axial:
                d[2] = w[2] = 0.0
            r = math.sqrt(math.fsum(c * c for c in d))
            if r == 0.0:
                continue
            n = [c / r for c in d]
            rows.append([1.0] + (n[:2] if axial else n))
            values.append(math.fsum(w[k] * n[k] for k in range(3)))
        if len(rows) < len(rows[0]) if rows else True:
            raise FollowError(f"{name}: face {face!r} has too few nodes off its centre to fit")
        solved = _least_squares(rows, values)
        change = solved[0]
        residual = [v - math.fsum(a * x for a, x in zip(row, solved)) for row, v in zip(rows, values)]
        record[key] = {"faces": [face], "nodes": [len(values)], "change_m": change,
                       "translation_m": solved[1:], "extremes_m": [[min(values), max(values)]],
                       "fit_residual_m": [min(residual), max(residual)]}
        return change

    if shape == "box":
        for key, axis, minus, plus in (("half_x", 0, "x-", "x+"), ("half_y", 1, "y-", "y+"), ("half_z", 2, "z-", "z+")):
            params[key] = float(params[key]) + pair(key, axis, minus, plus) / scale
    elif shape == "tube":
        params["half_z"] = float(params["half_z"]) + pair("half_z", 2, "z-", "z+") / scale
        bored = float(params.get("rmin", 0.0)) > 0
        params["rmax"] = float(params["rmax"]) + radial("rmax", "outer" if bored else "side", axial=True) / scale
        if bored:
            params["rmin"] = float(params["rmin"]) + radial("rmin", "inner", axial=True) / scale
    else:
        bored = float(params.get("rmin", 0.0)) > 0
        params["rmax"] = float(params["rmax"]) + radial("rmax", "outer" if bored else "surface", axial=False) / scale
        if bored:
            params["rmin"] = float(params["rmin"]) + radial("rmin", "inner", axial=False) / scale
    for key, entry in record.items():
        entry["old"] = float((volume.get("params") or {})[key])
        entry["new"] = params[key]
    followed = copy.deepcopy(volume)
    followed["params"] = params
    record["centre"] = ("not followed in M1: a free body's mean displacement "
                        f"{[round(c, 12) for c in mean_u]} m is the rigid motion its holding chose")
    return followed, record


def small_strain(field):
    """
    The small-strain number of a displacement field with its rigid motion taken out (stage 8, M2-7; the M1 word's
    carry): the largest |u - u_rigid| over the smallest element edge, u_rigid = t + w x (x - c) fitted to the field by
    least squares (c the nodes' centroid; a small rotation). A free body's displacement holds a rigid motion its holding
    chose - M1c's 0.213 counted it - and only what is left strains the elements. The record keeps both numbers, the fitted
    translation and rotation, and the smallest edge.
    """
    u = _vectors(field)
    points = [tuple(p) for p in field.mesh.points]
    if len(u) != len(points):
        raise FollowError(f"{len(u)} displacements on {len(points)} points")
    c = [math.fsum(p[k] for p in points) / len(points) for k in range(3)]
    rows, values = [], []
    for p, w in zip(points, u):
        d = [p[k] - c[k] for k in range(3)]
        # u = t + w x d, component by component: unknowns (tx, ty, tz, wx, wy, wz)
        rows += [[1.0, 0.0, 0.0, 0.0, d[2], -d[1]], [0.0, 1.0, 0.0, -d[2], 0.0, d[0]],
                 [0.0, 0.0, 1.0, d[1], -d[0], 0.0]]
        values += list(w)
    fit = _least_squares(rows, values)
    t, w = fit[:3], fit[3:]
    largest = 0.0
    for p, v in zip(points, u):
        d = [p[k] - c[k] for k in range(3)]
        rigid = [t[0] + w[1] * d[2] - w[2] * d[1], t[1] + w[2] * d[0] - w[0] * d[2], t[2] + w[0] * d[1] - w[1] * d[0]]
        largest = max(largest, math.sqrt(math.fsum((v[k] - rigid[k]) ** 2 for k in range(3))))
    edge = min(math.dist(points[a], points[b]) for cell in field.mesh.cells
               for i, a in enumerate(cell) for b in cell[i + 1:])
    with_rigid = max(math.sqrt(math.fsum(x * x for x in v)) for v in u)
    return {"number": largest / edge, "largest_m": largest, "edge_m": edge, "translation_m": t, "rotation_rad": w,
            "number_with_rigid": with_rigid / edge, "largest_with_rigid_m": with_rigid}


def volume_of(volume):
    """A box's, a tube's or a sphere's volume in cubic metres, from its stated dimensions (g4regions.shape_volume's
    formulas, here with the standard library alone for a worker)."""
    p, s = volume.get("params") or {}, UNIT_M.get(volume.get("unit", "cm"), 1e-2)
    shape = volume.get("shape")
    if shape == "box":
        return 8.0 * float(p["half_x"]) * float(p["half_y"]) * float(p["half_z"]) * s ** 3
    if shape == "tube":
        return math.pi * (float(p["rmax"]) ** 2 - float(p.get("rmin", 0.0)) ** 2) * 2.0 * float(p["half_z"]) * s ** 3
    if shape == "sphere":
        return 4.0 / 3.0 * math.pi * (float(p["rmax"]) ** 3 - float(p.get("rmin", 0.0)) ** 3) * s ** 3
    raise FollowError(f"{volume.get('name')} is a {shape}; no volume formula here")


TUBE_FOLLOWED = ("rmax", "rmin", "half_z")


def followed_config(config, coefficients, follow):
    """(a copy of `config` with each body named in `follow` at the dimensions last handed for it, the words said) - the
    geometry an engine whose connection states `follow` is handed (stage 9, M1-2c: OpenMC's cells take the followed
    dimensions). `coefficients["followed_dimensions"]` holds, per body, {rmax, rmin, half_z} in FOLLOWED_UNIT, as an
    expanding call hands them (g4native.followed_coefficients); each is set on the body's params in the body's own
    unit. Nothing handed yet for a body: it is the placed body, and said. Only the followed bodies' dimensions move -
    their centres stay (M1c), and the bodies cut out of them stay placed, as meshfem's mesh keeps them (M3-5) - and
    `config` itself is not changed."""
    out = copy.deepcopy(config)
    handed = (coefficients or {}).get("followed_dimensions") or {}
    said = []
    # The list as written, through the one door (test_placement): these are its bodies, set in place.
    for volume in g4placement.described(out):
        name = volume.get("name")
        if name not in follow:
            continue
        dims = handed.get(name)
        if dims is None:
            said.append(f"{name} built as placed: no followed dimensions handed yet")
            continue
        unit = volume.get("unit", "cm")
        scale = UNIT_M[FOLLOWED_UNIT] / UNIT_M[unit]
        for key in TUBE_FOLLOWED:
            volume["params"][key] = float(dims[key]) * scale
        said.append(f"{name} built at the followed dimensions, in {unit}: "
                    + ", ".join(f"{key} {volume['params'][key]:.9g}" for key in TUBE_FOLLOWED))
    return out, said
