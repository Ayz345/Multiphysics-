"""
g4meshfield.py - a quantity on a mesh, which is roadmap stage 3's new rank.

A `Field` is cells along one line through a body. That is the right model for
a pin, a wall or a burnup gradient, and it stays. What it cannot be is the
answer a finite-element or finite-volume solver actually computed: values at
real places in three dimensions, on elements with real volumes, in a frame
somebody can name. Until now every such answer was cut down to a line on the
way out (`g4volmesh.to_field`), and everything downstream only ever saw the
line.

    mesh  = Mesh(geometry="Fuel", frame="body", support="body",
                 points=[...], cell_type="tetra", cells=[[0, 1, 2, 3], ...])
    field = MeshField(mesh, values, kind="total", location="point")

Two objects, because they change at different rates. A `Mesh` is one
discretisation of one piece of geometry, and it is the same object for every
value computed on it for the whole run; a `MeshField` is one set of values on
it at one instant. A mesh says:

    geometry   which object this discretises. Two meshes of the same body
               share it, and that is what makes mapping between them meaningful
    frame      which coordinates its points are in - "body" for a body's own
               frame with its origin at the body's centre, which is how
               g4volmesh builds, or "world". A point in one is not a point in
               the other, so the two are never mapped into each other
    support    whether it fills a volume ("body") or covers a surface ("face")
    points     coordinates, in metres
    cells      connectivity, one cell type per mesh
    measures   how much body each cell is: m3 for a volume cell, m2 for a face.
               Computed from the coordinates for tetrahedra and triangles and
               checked against them when stated; required for anything else,
               because a hexahedron's volume is not something to approximate
               behind the caller's back
    faces      named sets of points on the boundary, with their areas
    face_cells where given, the triangles that cover each named face - which
               is what says how much of the face's area each of its points
               stands for, and so what a mean over a face is weighted by

A `vertex` mesh is a cloud: each cell is one point with a stated measure. It is
the honest description of a Monte Carlo mesh tally's bins - where each one is
and how much body it covers - when the curved shape of each bin is not worth
shipping.

A mesh field inherits the one contract that has already cost a 10578 K body
once: `kind` is `total` (each value is the amount there, and they sum) or
`local` (each value is the value there, and they average by measure), and there
is no default. It also says where its values live - at the `cell`s or at the
`point`s - and how many components each has: 1 for a scalar, 3 for a vector,
6 for a symmetric tensor in the order xx, yy, zz, xy, yz, xz.

**Both are values, and are made to be.** A mesh's points, cells, measures and
faces are tuples and read-only mappings, a field's values are a tuple, and
neither accepts an attribute being set once it exists. The first version said
"treat it as immutable" and gave out lists: a producer could change a field's
numbers under the same object, and a cached mapping keyed on that object went
on answering for numbers that were no longer there (stage 3 review, F2). A
changed field is a new field - `with_values`.

**Two meshes are the same mesh when everything a value on them depends on is
the same:** geometry, frame, support, cell type, points, cells, every measure
that was stated rather than computed from corners, and the named faces with
their areas. Only `name`, a label, is left out. Stated measures are in it
because a cloud's measures cannot be recovered from its coordinates: two clouds
at the same places holding different amounts of body are two discretisations,
and the first version called them one, so a reader holding the second was
handed values weighted for the first without any mapping (stage 3 review, F1).

This module is standard library only. A solver worker imports the core under
the solver runtime's own Python, and Ubuntu's has no NumPy; a mesh field has to
survive being unpacked there. Mapping one mesh's values onto another is not
done here - see `g4mapping`.
"""

from array import array
import hashlib
from itertools import chain
import math
from types import MappingProxyType

# Cell types, with how many points each has and whether it fills a volume.
CELL_TYPES = {
    "vertex": (1, None),
    "triangle": (3, "face"),
    "quad": (4, "face"),
    "tetra": (4, "body"),
    "wedge": (6, "body"),
    "hexahedron": (8, "body"),
}
SUPPORTS = ("body", "face")
FRAMES_NOTE = ("a frame names the coordinates the points are in, such as "
               "'body' or 'world'")
TENSOR_ORDER = ("xx", "yy", "zz", "xy", "yz", "xz")
VECTOR_ORDER = ("x", "y", "z")
COMPONENTS = {1: 0, 3: 1, 6: 2}          # components -> tensor rank

# How far a stated tetrahedron or triangle measure may sit from the one its
# coordinates give. Rounding in a solver's output file is well inside this; a
# volume from a different mesh, or a cell whose corners were reordered, is not.
MEASURE_TOLERANCE = 1e-6


class MeshFieldError(ValueError):
    """A mesh or a field on one that cannot be used as stated."""


# What a wire may name to carry a mesh field onto another mesh of the same
# body: `constraint:method`. The constraint is what is promised - see
# `g4mapping` - and the method is how the values are placed.
MAP_CONSTRAINTS = ("conservative", "consistent", "scaled-consistent")
MAP_METHODS = ("nearest-neighbor", "linear-cell-interpolation", "rbf")


def parse_map(spec):
    """(constraint, method) from a wire's `map`, or MeshFieldError."""
    if not isinstance(spec, str) or spec.count(":") != 1:
        raise MeshFieldError(
            f"a map is 'constraint:method' - one of "
            f"{', '.join(MAP_CONSTRAINTS)}, then one of "
            f"{', '.join(MAP_METHODS)} - not {spec!r}")
    constraint, method = spec.split(":")
    if constraint not in MAP_CONSTRAINTS:
        raise MeshFieldError(f"{constraint!r} is not a constraint; one of "
                             f"{', '.join(MAP_CONSTRAINTS)}")
    if method not in MAP_METHODS:
        raise MeshFieldError(f"{method!r} is not a mapping method; one of "
                             f"{', '.join(MAP_METHODS)}")
    return constraint, method


def component_name(index, components):
    """What the index-th component of a value is called, for a message."""
    if components == 3:
        return VECTOR_ORDER[index]
    if components == 6:
        return TENSOR_ORDER[index]
    return str(index)


def _tetra_volume(a, b, c, d):
    (ax, ay, az), (bx, by, bz), (cx, cy, cz), (dx, dy, dz) = a, b, c, d
    return abs((bx - ax) * ((cy - ay) * (dz - az) - (cz - az) * (dy - ay))
               - (by - ay) * ((cx - ax) * (dz - az) - (cz - az) * (dx - ax))
               + (bz - az) * ((cx - ax) * (dy - ay) - (cy - ay) * (dx - ax))) / 6.0


def _triangle_area(a, b, c):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    return 0.5 * math.sqrt((uy * vz - uz * vy) ** 2 + (uz * vx - ux * vz) ** 2
                           + (ux * vy - uy * vx) ** 2)


def _unchangeable(owner, name):
    raise AttributeError(
        f"a {owner} is a value and does not change, so {name!r} cannot be "
        f"set. Make a new one"
        + (" - with_values() for new numbers on the same mesh."
           if owner == "mesh field" else "."))


def _frozen(value):
    """A read-only copy of a plain JSON-like structure."""
    if isinstance(value, dict):
        return MappingProxyType({k: _frozen(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_frozen(v) for v in value)
    return value


def _thawed(value):
    if isinstance(value, MappingProxyType) or isinstance(value, dict):
        return {k: _thawed(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thawed(v) for v in value]
    return value


class Mesh:
    """One discretisation of one piece of geometry. A value: it does not change."""

    __slots__ = ("geometry", "frame", "support", "cell_type", "points", "cells",
                 "faces", "face_areas", "face_cells", "name",
                 "_stated", "_measures", "_problems", "_fingerprint")

    def __init__(self, geometry, frame, points, cell_type="tetra", cells=None,
                 measures=None, support="body", faces=None, face_areas=None,
                 name=None, face_cells=None):
        points = tuple(tuple(float(c) for c in p) for p in points)
        if cells is None and cell_type == "vertex":
            cells = [[i] for i in range(len(points))]
        state = {
            "geometry": geometry, "frame": frame, "support": support,
            "cell_type": cell_type, "points": points,
            "cells": tuple(tuple(int(i) for i in cell) for cell in (cells or ())),
            "faces": MappingProxyType({str(k): tuple(int(i) for i in v)
                                       for k, v in (faces or {}).items()}),
            "face_areas": MappingProxyType({str(k): float(v)
                                            for k, v in (face_areas or {}).items()}),
            "face_cells": MappingProxyType({
                str(k): tuple(tuple(int(i) for i in facet) for facet in v)
                for k, v in (face_cells or {}).items()}),
            "name": name,
            "_stated": None if measures is None else tuple(float(m) for m in measures),
            "_measures": None, "_problems": None, "_fingerprint": None,
        }
        for key, value in state.items():
            object.__setattr__(self, key, value)

    def __setattr__(self, name, value):
        _unchangeable("mesh", name)

    def _remember(self, name, value):
        object.__setattr__(self, name, value)
        return value

    # -- what it is ----------------------------------------------------------
    def problems(self, label="mesh"):
        """Everything wrong with this mesh, named, worked out once."""
        if self._problems is None:
            self._remember("_problems", tuple(self._find_problems()))
        return [f"{label}: {p}" for p in self._problems]

    def _find_problems(self):
        if not isinstance(self.geometry, str) or not self.geometry:
            return ["a mesh must name the geometry it discretises; two meshes "
                    "are only two views of one body if they say so"]
        if not isinstance(self.frame, str) or not self.frame:
            return [f"a mesh must name its frame - {FRAMES_NOTE}"]
        if self.support not in SUPPORTS:
            return [f"support must be one of {', '.join(SUPPORTS)}, not "
                    f"{self.support!r}"]
        if self.cell_type not in CELL_TYPES:
            return [f"unknown cell type {self.cell_type!r}; one of "
                    f"{', '.join(CELL_TYPES)}"]
        arity, fills = CELL_TYPES[self.cell_type]
        if fills is not None and fills != self.support:
            return [f"{self.cell_type} cells {'fill a volume' if fills == 'body' else 'cover a surface'}, "
                    f"and this mesh says its support is {self.support!r}"]
        if not self.points:
            return ["a mesh needs at least one point"]
        if any(len(p) != 3 or not all(math.isfinite(c) for c in p)
               for p in self.points):
            return ["every point needs three finite coordinates, in metres"]
        if not self.cells:
            return ["a mesh needs at least one cell"]
        count = len(self.points)
        for index, cell in enumerate(self.cells):
            if len(cell) != arity:
                return [f"cell {index} has {len(cell)} points, and a "
                        f"{self.cell_type} has {arity}"]
            if any(i < 0 or i >= count for i in cell):
                return [f"cell {index} names a point that is not in the mesh"]
        computed = self._computed_measures()
        stated = self._stated
        if stated is None and computed is None:
            return [f"a {self.cell_type} mesh must state each cell's measure; "
                    f"it is not something to approximate for the caller"]
        if stated is not None:
            if len(stated) != len(self.cells):
                return [f"{len(stated)} measures for {len(self.cells)} cells"]
            if any(not math.isfinite(m) or m <= 0 for m in stated):
                return ["every cell must hold a finite, positive amount of "
                        "body; a cell holding nothing cannot be averaged over "
                        "or mapped through"]
            if computed is not None:
                for index, (s, c) in enumerate(zip(stated, computed)):
                    if abs(s - c) > MEASURE_TOLERANCE * max(abs(s), abs(c)):
                        return [f"cell {index} is stated to hold {s:.9g} and "
                                f"its corners enclose {c:.9g}; the measure and "
                                f"the coordinates describe different cells"]
        measures = stated if stated is not None else computed
        if any(m <= 0 for m in measures):
            flat = next(i for i, m in enumerate(measures) if m <= 0)
            return [f"cell {flat} encloses nothing - its corners are flat or "
                    f"coincide - so it cannot carry a share of anything"]
        for face, ids in self.faces.items():
            if any(i < 0 or i >= count for i in ids):
                return [f"face {face!r} names a point that is not in the mesh"]
        for face, facets in self.face_cells.items():
            if face not in self.faces:
                return [f"triangles are given for face {face!r}, which the mesh "
                        f"does not name"]
            members = set(self.faces[face])
            for facet in facets:
                if len(facet) != 3:
                    return [f"a facet of face {face!r} has {len(facet)} points; "
                            f"a face is covered in triangles"]
                if any(i not in members for i in facet):
                    return [f"a facet of face {face!r} uses a point that is not "
                            f"on that face"]
                if _triangle_area(*(self.points[i] for i in facet)) <= 0:
                    return [f"a facet of face {face!r} is flat - its corners "
                            f"coincide or are in a line - so it has no area to "
                            f"share"]
        # A point no cell uses is a place nothing describes: no cell gives it a
        # share of anything, a value there is held against nothing, and a
        # finite-element solve numbers its unknowns without it - so the first
        # thing it does is index past its own end, or leave a value it cannot
        # determine that turns every value into NaN. A mesher hands one over
        # for an embedded or stray point of an imported part.
        used = set(i for cell in self.cells for i in cell)
        if len(used) < count:
            spare = next(i for i in range(count) if i not in used)
            x, y, z = self.points[spare]
            return [f"point {spare} at ({x:.6g}, {y:.6g}, {z:.6g}) m belongs "
                    f"to no cell, and {count - len(used)} point"
                    f"{'s' if count - len(used) > 1 else ''} in all. A place no "
                    f"cell covers has no share of the body and no value to "
                    f"solve for; drop it from the mesh"]
        self._remember("_measures", tuple(measures))
        return []

    def _computed_measures(self):
        pts = self.points
        if self.cell_type == "tetra":
            return [_tetra_volume(*(pts[i] for i in c)) for c in self.cells]
        if self.cell_type == "triangle":
            return [_triangle_area(*(pts[i] for i in c)) for c in self.cells]
        return None

    def usable(self, label="mesh"):
        trouble = self.problems(label)
        if trouble:
            raise MeshFieldError("; ".join(trouble))
        return self

    @property
    def measures(self):
        """How much body each cell holds, once the mesh is known to be sound."""
        self.usable()
        return self._measures

    def point_measures(self):
        """Each point's share of the cells around it: an equal part of each.

        This is the lumping a finite-element code uses to turn a nodal amount
        into a density, and it is exact in one sense only - the shares sum to
        the mesh's measure. It is what a value at a point is weighted by when
        a point field is averaged, and it is stated here as a convention
        rather than hidden as a quadrature.
        """
        share = [0.0] * len(self.points)
        for cell, measure in zip(self.cells, self.measures):
            part = measure / len(cell)
            for i in cell:
                share[i] += part
        return share

    def total_measure(self):
        return math.fsum(self.measures)

    def facet_weights(self, face):
        """
        How much of a named face's area each of its points stands for.

        A third of each triangle touching the point - the same lumping
        `point_measures` states for a volume, on the surface - so the shares
        sum to the area of the triangles. That is the faceted area, which on a
        curved face is a little less than the geometry's. None where the mesh
        names no triangles for the face: the area around a point is then not
        something to guess.
        """
        facets = self.face_cells.get(face)
        if not facets:
            return None
        self.usable()
        shares = {}
        for facet in facets:
            part = _triangle_area(*(self.points[i] for i in facet)) / 3.0
            for i in facet:
                shares[i] = shares.get(i, 0.0) + part
        return shares

    def fingerprint(self):
        """
        Identity of this discretisation: everything a value on it depends on.

        Geometry, frame, support, cell type, points and cells; every measure
        that was stated, because a stated measure cannot always be recovered
        from the coordinates and a computed one always can; and the named faces
        with their areas, as sets. Not `name`, which is a label.
        """
        if self._fingerprint is None:
            digest = hashlib.sha256()
            digest.update(f"{self.geometry}|{self.frame}|{self.support}|"
                          f"{self.cell_type}|{len(self.points)}|"
                          f"{[len(p) for p in self.points[:1]]}|"
                          f"{len(self.cells)}".encode())
            digest.update(array("d", chain.from_iterable(self.points)).tobytes())
            digest.update(b"|cells|")
            for cell in self.cells:
                digest.update(len(cell).to_bytes(2, "little", signed=False))
                digest.update(array("q", cell).tobytes())
            if self._stated is None:
                digest.update(b"|measures computed|")
            else:
                digest.update(f"|measures stated {len(self._stated)}|".encode())
                digest.update(array("d", self._stated).tobytes())
            for face in sorted(self.faces):
                ids = sorted(set(self.faces[face]))
                digest.update(f"|face {face} {len(ids)}|".encode())
                digest.update(array("q", ids).tobytes())
            for face in sorted(self.face_areas):
                digest.update(f"|area {face}|".encode())
                digest.update(array("d", [self.face_areas[face]]).tobytes())
            # The triangles of a face, as a set of sets: what weighs a mean
            # over it, and so part of what a value on the mesh depends on.
            for face in sorted(self.face_cells):
                facets = sorted(tuple(sorted(f)) for f in self.face_cells[face])
                digest.update(f"|facets {face} {len(facets)}|".encode())
                digest.update(array("q", chain.from_iterable(facets)).tobytes())
            self._remember("_fingerprint", digest.hexdigest()[:24])
        return self._fingerprint

    def same(self, other):
        """Whether `other` is this discretisation - see `fingerprint`."""
        return isinstance(other, Mesh) and self.fingerprint() == other.fingerprint()

    def locations(self, location):
        return len(self.cells) if location == "cell" else len(self.points)

    # -- as data -------------------------------------------------------------
    def to_dict(self):
        out = {"geometry": self.geometry, "frame": self.frame,
               "support": self.support, "cell_type": self.cell_type,
               "points": [list(p) for p in self.points]}
        if (self.cell_type != "vertex"
                or any(c != (i,) for i, c in enumerate(self.cells))):
            out["cells"] = [list(c) for c in self.cells]
        if self._stated is not None:
            out["measures"] = list(self._stated)
        if self.faces:
            out["faces"] = {k: list(v) for k, v in self.faces.items()}
        if self.face_areas:
            out["face_areas"] = dict(self.face_areas)
        if self.face_cells:
            out["face_cells"] = {k: [list(f) for f in v]
                                 for k, v in self.face_cells.items()}
        if self.name is not None:
            out["name"] = self.name
        return out

    @classmethod
    def from_dict(cls, data):
        if isinstance(data, Mesh):
            return data
        if not isinstance(data, dict):
            raise MeshFieldError("a mesh must be a JSON object")
        return cls(data.get("geometry"), data.get("frame"),
                   data.get("points") or [], data.get("cell_type", "tetra"),
                   data.get("cells"), data.get("measures"),
                   data.get("support", "body"), data.get("faces"),
                   data.get("face_areas"), data.get("name"),
                   data.get("face_cells"))

    # A value copies as itself, and pickles as what it is.
    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self

    def __reduce__(self):
        return (_mesh_from, (self.to_dict(),))

    def __repr__(self):
        return (f"<Mesh {self.geometry} in {self.frame}: {len(self.points)} "
                f"points, {len(self.cells)} {self.cell_type}, "
                f"#{self.fingerprint()[:8]}>")


def _mesh_from(data):
    return Mesh.from_dict(data)


class MeshField:
    """One quantity's values on a mesh at one instant. A value: it does not change."""

    KINDS = ("total", "local")
    LOCATIONS = ("cell", "point")

    __slots__ = ("mesh", "values", "kind", "location", "components", "body",
                 "transfer")

    def __init__(self, mesh, values, kind, location="cell", components=1,
                 body=None, transfer=None):
        state = {
            "mesh": mesh, "values": tuple(float(v) for v in values),
            "kind": str(kind), "location": location, "components": components,
            "body": body,
            # Set by `g4mapping` on a field it carried from another mesh: what
            # left, what arrived, and how. Read-only like the rest, and not
            # part of what the field *is*, so a new field does not inherit it.
            "transfer": None if transfer is None else _frozen(dict(transfer)),
        }
        for key, value in state.items():
            object.__setattr__(self, key, value)

    def __setattr__(self, name, value):
        _unchangeable("mesh field", name)

    @property
    def tensor_rank(self):
        return COMPONENTS.get(self.components)

    def problems(self, label="a mesh field"):
        """Everything wrong with this field and its mesh. Empty means usable."""
        where = f"{label}: "
        if not isinstance(self.mesh, Mesh):
            return [f"{where}a mesh field needs a Mesh, not "
                    f"{type(self.mesh).__name__}"]
        if self.kind not in self.KINDS:
            return [f"{where}a field must say whether it is 'total' or "
                    f"'local', not {self.kind!r}"]
        if self.location not in self.LOCATIONS:
            return [f"{where}values live at the 'cell's or the 'point's, not "
                    f"{self.location!r}"]
        if self.components not in COMPONENTS:
            return [f"{where}a value has 1 component (scalar), 3 (vector) or "
                    f"6 (symmetric tensor, {' '.join(TENSOR_ORDER)}), not "
                    f"{self.components!r}"]
        trouble = self.mesh.problems(f"{label}'s mesh")
        if trouble:
            return trouble
        expected = self.mesh.locations(self.location) * self.components
        if len(self.values) != expected:
            return [f"{where}{len(self.values)} values do not fit "
                    f"{self.mesh.locations(self.location)} {self.location}s of "
                    f"{self.components} component(s)"]
        if not all(math.isfinite(v) for v in self.values):
            return [f"{where}every value must be finite"]
        return []

    def usable(self, label="a mesh field"):
        trouble = self.problems(label)
        if trouble:
            raise MeshFieldError("; ".join(trouble))
        return self

    def digest(self):
        """
        Identity of this value: its mesh, what it is, and every number in it.

        Computed from the contents each time rather than remembered, so that
        nothing keyed on it can outlive the numbers it was computed from - not
        even numbers changed behind the class's back.
        """
        digest = hashlib.sha256()
        digest.update(f"{self.mesh.fingerprint()}|{self.kind}|{self.location}|"
                      f"{self.components}|{self.body}|{len(self.values)}".encode())
        digest.update(array("d", self.values).tobytes())
        return digest.hexdigest()[:32]

    def weights(self):
        """What each location counts for: its cell's measure, or its share."""
        if self.location == "cell":
            return list(self.mesh.measures)
        return self.mesh.point_measures()

    def compatible(self, other, label=""):
        """Whether two fields describe the same thing on the same object.

        Not whether they are on the same mesh - two solvers' meshes of one
        body are compatible and different, which is the case mapping exists
        for. What has to agree is everything that says what the numbers mean.
        """
        where = f"{label}: " if label else ""
        for name, mine, theirs in (
                ("kind", self.kind, other.kind),
                ("location", self.location, other.location),
                ("components", self.components, other.components),
                ("body", self.body, other.body),
                ("geometry", self.mesh.geometry, other.mesh.geometry),
                ("frame", self.mesh.frame, other.mesh.frame),
                ("support", self.mesh.support, other.mesh.support)):
            if name == "body" and (mine is None or theirs is None):
                continue
            if mine != theirs:
                return [f"{where}one has {name} {mine!r} and the other "
                        f"{theirs!r}"]
        return []

    def _scalar(self, what):
        if self.components != 1:
            raise MeshFieldError(
                f"a {self.components}-component value has no single {what}; "
                f"name the component, or a norm, before reducing it")

    def reduce(self):
        """The one number this field stands behind: a sum, or a mean by measure."""
        self._scalar("number")
        if self.kind == "total":
            return math.fsum(self.values)
        weights = self.weights()
        total = math.fsum(weights)
        return math.fsum(v * w for v, w in zip(self.values, weights)) / total

    def reduced(self, how):
        """One number, by a rule somebody named. The same rules as a profile."""
        self._scalar("number")
        if how == "sum":
            if self.kind != "total":
                raise MeshFieldError(
                    "the sum of values at places is not a quantity of "
                    "anything; reduce it by 'mean', 'max' or 'min'")
            return math.fsum(self.values)
        if how not in ("mean", "max", "min"):
            raise MeshFieldError(f"unknown reduction {how!r}")
        if self.kind != "local":
            raise MeshFieldError(
                f"the {how} of amounts per location depends on how finely the "
                f"body was cut, so it is not a property of the body; reduce "
                f"it by 'sum'")
        if how == "mean":
            return self.reduce()
        return max(self.values) if how == "max" else min(self.values)

    def scaled(self, factor):
        return MeshField(self.mesh, [v * factor for v in self.values], self.kind,
                         self.location, self.components, self.body)

    def with_values(self, values):
        return MeshField(self.mesh, values, self.kind, self.location,
                         self.components, self.body)

    def to_dict(self):
        out = {"mesh": self.mesh.to_dict(), "values": list(self.values),
               "kind": self.kind, "location": self.location}
        if self.components != 1:
            out["components"] = self.components
        if self.body is not None:
            out["body"] = self.body
        return out

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise MeshFieldError("a mesh field must be a JSON object")
        return cls(Mesh.from_dict(data.get("mesh")), data.get("values") or [],
                   data.get("kind", ""), data.get("location", "cell"),
                   data.get("components", 1), data.get("body"))

    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self

    def __reduce__(self):
        return (_field_from, (self.to_dict(),
                              None if self.transfer is None
                              else _thawed(self.transfer)))

    def __repr__(self):
        return (f"<MeshField {self.kind} at {len(self.values) // max(self.components, 1)} "
                f"{self.location}s of {self.mesh.geometry} ({self.mesh.cell_type})>")


def _field_from(data, transfer):
    field = MeshField.from_dict(data)
    if transfer is None:
        return field
    return MeshField(field.mesh, field.values, field.kind, field.location,
                     field.components, field.body, transfer=transfer)
