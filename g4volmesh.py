"""
g4volmesh.py - a volume mesh, and named faces, from the app's own geometry.

Stage 3 of the roadmap begins here. Until now a spatial solve meant a case
somebody wrote by hand beside the app: the app had a body, the solver had a
mesh, and nothing checked that the two described the same object. Any drift
between them was invisible, because neither half could see the other.

This closes that. A body already described in the geometry - its shape, its
dimensions, its units - is meshed directly, and the mesh's boundary surfaces
are given names derived from the geometry rather than from the mesher's
internal numbering:

    box       x-  x+  y-  y+  z-  z+
    tube      side (or inner and outer, hollow), z- and z+ for the ends
    sphere    surface (or inner and outer, hollow)
    cad       the names somebody gave its faces, kept by `g4cad`

Those names are what a boundary condition attaches to, and they are stable:
re-meshing at a different resolution, or on another machine, produces the same
names for the same faces, because each one is classified by where it is and
which way it faces rather than by the tag it happened to get.

    body = Body.from_volume(geometry["volumes"][0])
    body.mesh(size=0.001)
    body.faces()                      # {"side": [...], "z-": [...], ...}
    deck = body.heat_deck(conductivity=3.0, ...)

Gmsh does the meshing and is an optional dependency, imported only when a mesh
is actually wanted - the rest of the app runs without it, as it did before.
CalculiX solves the result, which is the bridge that already exists rather than
a new one: it is installed, it is verified, and it does conduction.

Three primitive shapes are handled because those are the three the geometry
can describe exactly, and their faces are named from where they are. A part
from a CAD file (roadmap stage 6) is the fourth: OpenCASCADE reads the STEP or
BREP file, and its faces carry the names somebody gave them, each found again
by what the face is - see `g4cad`. From the named faces on, a part takes the
path a box takes. An imported STL is a surface mesh and stays `g4mesh`'s
business until something can fill one with tetrahedra.
"""

import math
import pathlib
import re

import g4regions

# Every face name this can produce. A boundary condition names one of these,
# so the set is written down rather than left to be discovered from output.
BOX_FACES = ("x-", "x+", "y-", "y+", "z-", "z+")
CURVED_FACES = ("inner", "outer", "side", "surface", "z-", "z+")


def face_names(volume):
    """The faces a body will have, worked out from its shape alone.

    Known before anything is meshed, and without gmsh installed, because the
    shape already determines them: a solid cylinder has a side and two ends
    whatever resolution it is cut at. That is what lets the app offer a
    boundary condition per face on a machine with no mesher, and what lets a
    meshed body check that the surfaces it actually got are the ones its shape
    said it would have.

    Returns () for a shape this cannot mesh, which is not an error here - it
    is the honest answer to "which faces would it have".
    """
    shape = volume.get("shape")
    params = volume.get("params") or {}
    if shape == "box":
        return BOX_FACES
    if shape == "cad":
        # The names somebody gave the part's faces, which its record holds:
        # known, like a box's, before anything is opened or meshed.
        named = params.get("faces")
        return tuple(sorted(named)) if isinstance(named, dict) else ()
    try:
        hollow = float(params.get("rmin", 0.0)) > 0
    except (TypeError, ValueError):
        return ()
    if shape == "tube":
        return (("inner", "outer") if hollow else ("side",)) + ("z-", "z+")
    if shape == "sphere":
        return ("inner", "outer") if hollow else ("surface",)
    return ()


# Faces of one primitive body that never touch: the two ends of an axis, and
# the bore and the skin of a shell. Every other pair of its faces shares an
# edge - a box's x- meets its y-, a tube's side meets both its ends - so which
# held faces meet is known from their names, before anything is meshed.
APART = (frozenset(("x-", "x+")), frozenset(("y-", "y+")),
         frozenset(("z-", "z+")), frozenset(("inner", "outer")))


def faces_meet(first, second):
    """Whether two faces of one body share an edge: True, False, or None.

    None for a name this module did not give - a face painted on an imported
    part, say - whose neighbours only the mesh can tell. A mesh settles it for
    any face; this is what can be said without one.
    """
    names = set(BOX_FACES) | set(CURVED_FACES)
    if first not in names or second not in names:
        return None
    if first == second:
        return False
    return frozenset((first, second)) not in APART


def resolve_held(face_nodes, held, precedence=(), label="a body"):
    """
    {node: value} for every node a held face holds - one value each.

    Two held faces that meet share the nodes along their edge, and a node has
    one temperature. Where they agree there is nothing to decide. Where they
    do not, `precedence` says which face keeps the edge - the first of its
    faces that holds the node - and a pair that differs with neither face in
    it is refused, naming both, a node they share and both values. Nothing
    depends on the order the faces were stated in or on how their names sort,
    which is what CalculiX's last-line-wins made of a deck with one
    `*BOUNDARY` line per face.

    The same rule as `g4fem.Operator`, so both of meshfem's backends keep one
    contract: the bridge asks this before either of them runs.
    """
    precedence = tuple(precedence or ())
    stray = [face for face in precedence if face not in held]
    if stray:
        raise MeshError(
            f"{label}: the precedence names {', '.join(stray)}, which "
            f"{'is' if len(stray) == 1 else 'are'} not held. It says which "
            f"held face keeps an edge two of them share.")
    rank = {face: i for i, face in enumerate(precedence)}
    holders = {}
    for face, value in held.items():
        if face not in face_nodes:
            raise MeshError(f"{label}: no face called {face!r}. It has "
                            f"{', '.join(sorted(face_nodes))}.")
        for node in face_nodes[face]:
            holders.setdefault(node, []).append((face, float(value)))

    def same(a, b):
        return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))

    clashes = {}
    values = {}
    for node, faces in holders.items():
        ranked = [f for f in faces if f[0] in rank]
        for i, (face, value) in enumerate(faces):
            for other, theirs in faces[i + 1:]:
                if (not same(value, theirs) and face not in rank
                        and other not in rank):
                    key = tuple(sorted((face, other)))
                    if key not in clashes or node < clashes[key][0]:
                        clashes[key] = (node, dict(faces))
        if ranked:
            values[node] = min(ranked, key=lambda f: rank[f[0]])[1]
        else:
            # Faces that agree, to rounding: the value of the one whose name
            # sorts first, so not even the last bit depends on stated order.
            values[node] = min(faces)[1]
    if clashes:
        (first, second), (node, stated) = sorted(clashes.items())[0]
        raise MeshError(
            f"{label}: the {first} and {second} faces meet - node {node} among "
            f"others - and hold {stated[first]:g} and {stated[second]:g} "
            f"there. One place has one value: hold them at the same one, leave "
            f"one of the two to exchange rather than hold, or say which face "
            f"keeps the edge with `edge_precedence`, a list of faces in the "
            f"order they keep an edge they share.")
    return values


class MeshError(Exception):
    """Raised when a body cannot be meshed, or is meshed into nonsense."""


def _gmsh():
    """Import gmsh, and say what to do about it if it is not there."""
    try:
        import gmsh
    except ImportError as error:
        raise MeshError(
            "meshing a body needs gmsh, which is not installed in this "
            "interpreter. `pip install gmsh` brings its own binaries; see "
            "ENGINE_INTEGRATIONS.md. Nothing else in the app needs it."
        ) from error
    return gmsh


def gmsh_version():
    """Which gmsh built the mesh, for the record a result carries out.

    A mesh is part of how an answer was produced, so which mesher made it
    belongs with the solver that read it. Returns a string either way: a
    provenance record saying gmsh was absent is information, and one that
    raises instead is a run that fell over while writing down what it did.
    """
    try:
        return _gmsh().__version__
    except (MeshError, AttributeError):
        try:
            import gmsh
            return ".".join(str(n) for n in gmsh.GMSH_API_VERSION.split("."))
        except Exception:
            return "not installed"


def _degenerate(low, high, tolerance):
    return abs(high - low) <= tolerance


def _filled(gmsh, names):
    """gmsh.model.mesh.generate(3) for bodies meshed in one session, its
    failure a MeshError that names them with gmsh's own words (core finding
    F-9, R-194): gmsh's exception says what it could not do and nothing of
    which body, and every caller here catches MeshError. As Body.mesh does it
    for one body (F-8)."""
    try:
        gmsh.model.mesh.generate(3)
    except Exception as error:
        raise MeshError(
            f"{', '.join(names)}: gmsh could not fill them with tetrahedra - "
            f"{error}") from None


def _tags(found):
    """The surfaces behind one face name: one for a primitive, any for a part."""
    return list(found) if isinstance(found, (list, tuple)) else [found]


class Body:
    """One body from the geometry, ready to be meshed and named."""

    def __init__(self, name, shape, params, scale):
        self.name = name
        self.shape = shape
        self.params = dict(params)
        self.scale = float(scale)
        self.nodes = {}          # id -> (x, y, z) in metres
        self.elements = []       # (id, [node ids]) tetrahedra
        self.face_nodes = {}     # face name -> sorted node ids
        self.face_facets = {}    # face name -> [(node, node, node)] triangles
        self.face_area = {}      # face name -> m2
        self.volume_m3 = 0.0
        self.quality = None      # worst element shape, signed; 1 is perfect
        self.quality_report = None   # gmsh's measure of every element, summed up
        self.size = None         # the element size that was asked for, metres
        self.notes = []          # what whoever solves on this should be told
        self.measured = True     # its geometry's own volume and areas are known
        self.alone = True        # the only solid in its gmsh session
        self.mesher_tags = {}    # node id -> gmsh's own tag, where they differ
        self.element_sets = {}   # a union's: body name -> [element ids]
        # Where the mesh goes once made in the body's own frame: (rotation,
        # origin) from `g4cad.placement`, or None where that is where it is.
        self.placed = None
        self.placed_how = None   # "placed mesh", or "meshed with <neighbours>"
        self.placed_said = None  # the stated place, as the record gives it
        # The siblings that name this body in their `cuts`, in its own frame
        # and in metres: (name, x, y, z, radius, half_z) - solid unturned
        # tubes, cut out of it as g4regions cuts them (stage 8, M3-5).
        self.cutters = []

    # -- construction --------------------------------------------------------
    @classmethod
    def from_volume(cls, volume):
        """Read one entry from the geometry's volume list."""
        shape = volume.get("shape")
        if shape == "cad":
            # A part is in metres once OpenCASCADE has read its file, whatever
            # the volume's own unit says about where it is placed.
            return cls(volume.get("name", "body"), shape,
                       volume.get("params") or {}, 1.0)
        if shape not in ("box", "tube", "sphere"):
            raise MeshError(
                f"{volume.get('name')}: {shape!r} cannot be meshed here. Only "
                f"a box, a tube or a sphere is described exactly enough by the "
                f"geometry to build without guessing, and a part from a STEP "
                f"or BREP file is read as it is; an imported mesh is a "
                f"surface and has no interior to fill.")
        return cls(volume.get("name", "body"), shape, volume.get("params") or {},
                   g4regions._scale(volume))

    @classmethod
    def from_mesh(cls, mesh, name=None):
        """
        A body to write a deck for, from a mesh that already exists.

        Point i of the mesh is node i + 1 and cell j is element j + 1, so a
        value the mesh holds at its i-th point is the value at node i + 1 -
        which is how a nodal load carried onto this mesh finds its node. The
        mesh is used as given: nothing is re-meshed and nothing is renamed.
        """
        from g4meshfield import Mesh, MeshFieldError
        if not isinstance(mesh, Mesh):
            mesh = Mesh.from_dict(mesh)
        label = name or mesh.geometry
        try:
            mesh.usable(f"the mesh of {label}")
        except MeshFieldError as error:
            raise MeshError(str(error)) from None
        if mesh.cell_type != "tetra" or mesh.support != "body":
            raise MeshError(
                f"{label}: a heat deck is written for linear tetrahedra that "
                f"fill a body, not {mesh.cell_type} cells on a {mesh.support}")
        body = cls(label, "mesh", {}, 1.0)
        # Nothing here measured the geometry this is a mesh of: a record of it
        # says so, and gives no percentage of a volume it does not know.
        body.measured = False
        body.nodes = {index + 1: tuple(point)
                      for index, point in enumerate(mesh.points)}
        body.elements = [(index + 1, [i + 1 for i in cell])
                         for index, cell in enumerate(mesh.cells)]
        body.face_nodes = {face: sorted(i + 1 for i in ids)
                           for face, ids in mesh.faces.items()}
        body.face_facets = {face: [tuple(i + 1 for i in facet) for facet in facets]
                            for face, facets in mesh.face_cells.items()}
        body.face_area = dict(mesh.face_areas)
        body.volume_m3 = mesh.total_measure()
        return body

    def to_mesh(self):
        """This body's mesh as the bus carries meshes: points in node order."""
        from g4meshfield import Mesh
        if not self.elements:
            raise MeshError(f"{self.name} has not been meshed")
        order = sorted(self.nodes)
        index = {tag: i for i, tag in enumerate(order)}
        return Mesh(
            self.name, "body", [self.nodes[tag] for tag in order], "tetra",
            [[index[n] for n in connectivity[:4]]
             for _i, connectivity in self.elements],
            support="body",
            faces={face: [index[n] for n in ids]
                   for face, ids in self.face_nodes.items()},
            face_areas=dict(self.face_area),
            face_cells={face: [[index[n] for n in facet] for facet in facets]
                        for face, facets in self.face_facets.items()},
            # A label, outside the mesh's identity: who made it, and how good
            # its worst element is, for whoever is sent it and cannot ask gmsh.
            name=(f"gmsh {gmsh_version()}, {len(self.elements)} linear "
                  f"tetrahedra"
                  + ("" if self.quality is None
                     else f", worst element {self.quality:.3f}")))

    def _dimensions(self):
        """This body's defining lengths, in metres."""
        p, s = self.params, self.scale
        if self.shape == "box":
            return {axis: float(p[f"half_{axis}"]) * s for axis in "xyz"}
        inner = float(p.get("rmin", 0.0)) * s
        outer = float(p["rmax"]) * s
        if not outer > inner >= 0:
            raise MeshError(f"{self.name}: rmax must exceed rmin")
        sizes = {"inner": inner, "outer": outer}
        if self.shape == "tube":
            sizes["half_z"] = float(p["half_z"]) * s
        return sizes

    def _build(self, gmsh):
        """Put the solid into gmsh's kernel and return its 3D tag."""
        if self.shape == "cad":
            return self._bring_in(gmsh)
        d = self._dimensions()
        if self.shape == "box":
            return gmsh.model.occ.addBox(-d["x"], -d["y"], -d["z"],
                                         2 * d["x"], 2 * d["y"], 2 * d["z"])
        if self.shape == "tube":
            height, half = 2 * d["half_z"], d["half_z"]
            outer = gmsh.model.occ.addCylinder(0, 0, -half, 0, 0, height,
                                               d["outer"])
            if d["inner"] > 0:
                inner = gmsh.model.occ.addCylinder(0, 0, -half, 0, 0, height,
                                                   d["inner"])
                cut, _ = gmsh.model.occ.cut([(3, outer)], [(3, inner)])
                outer = cut[0][1]
            return self._cut_by_siblings(gmsh, outer)
        outer = gmsh.model.occ.addSphere(0, 0, 0, d["outer"])
        if d["inner"] <= 0:
            return outer
        inner = gmsh.model.occ.addSphere(0, 0, 0, d["inner"])
        cut, _ = gmsh.model.occ.cut([(3, outer)], [(3, inner)])
        return cut[0][1]

    def _cut_by_siblings(self, gmsh, solid):
        """The solid with every sibling that names it in its `cuts` taken out -
        the same solids g4regions takes out of its material (stage 8, M3-5).
        With none, the solid as it was."""
        for name, x, y, z, radius, half in self.cutters:
            tool = gmsh.model.occ.addCylinder(x, y, z - half, 0, 0, 2 * half,
                                              radius)
            made, _ = gmsh.model.occ.cut([(3, solid)], [(3, tool)])
            solids = [tag for dim, tag in made if dim == 3]
            if len(solids) != 1:
                raise MeshError(
                    f"{self.name}: cutting {name} out of it leaves {len(solids)} "
                    f"solids, and a body is one solid - the cut is refused")
            solid = solids[0]
        return solid

    def _curved_by_geometry(self, gmsh, tag, d):
        """Which circle a curved surface lies on, by where its points are: at
        the body's own radius about its axis (outer or side, inner) or at a
        cutter's radius about the cutter's axis (cut:<cutter>) - never by the
        tag gmsh gave it (stage 8, M3-5). Points of the underlying surface,
        within OpenCASCADE's own confusion distance."""
        low, high = gmsh.model.getParametrizationBounds(2, tag)
        points = [gmsh.model.getValue(2, tag, [low[0] + a * (high[0] - low[0]),
                                               low[1] + b * (high[1] - low[1])])
                  for a in (0.25, 0.5, 0.75) for b in (0.25, 0.5, 0.75)]
        circles = [("outer" if d["inner"] > 0 else "side", 0.0, 0.0, d["outer"])]
        if d["inner"] > 0:
            circles.append(("inner", 0.0, 0.0, d["inner"]))
        circles += [(f"cut:{name}", x, y, radius)
                    for name, x, y, _z, radius, _half in self.cutters]
        for name, cx, cy, radius in circles:
            if all(abs(math.hypot(p[0] - cx, p[1] - cy) - radius) <= TOUCH_TOLERANCE
                   for p in points):
                return name
        raise MeshError(
            f"{self.name}: a curved surface lies on none of its circles - the "
            f"body's own or a cutter's - so it cannot be named")

    def _bring_in(self, gmsh):
        """The part's one solid, read from its file by OpenCASCADE."""
        import g4cad
        try:
            solids = g4cad.bring_in(gmsh, self.params, self.name)
        except g4cad.CadError as error:
            raise MeshError(str(error)) from None
        if len(solids) != 1:
            raise MeshError(
                f"{self.name}: its part file holds {len(solids)} solids. One "
                f"body is one solid here; an assembly is several bodies and "
                f"the faces they share, which this does not build.")
        return solids[0]

    # -- naming --------------------------------------------------------------
    def _name_part(self, gmsh, solid):
        """
        {name: [surface tags]} for a part: the names its record states, each
        found again on the solid by what the face is (`g4cad.named_faces`).

        Tags are this session's and go no further than the physical groups
        made from them. A face nobody named gets no group: it is insulated,
        and it cannot be held.
        """
        import g4cad
        try:
            named = g4cad.named_faces(gmsh, solid,
                                      self.params.get("faces") or {}, self.name)
            changed = g4cad.changed(self.params, self.name)
            differing = g4cad.stale(self.params, g4cad.measured(gmsh, solid))
        except g4cad.CadError as error:
            raise MeshError(str(error)) from None
        if differing:
            # The model weighs the part by its record and this meshes it from
            # its file. Names that still fit do not make those one part.
            raise MeshError(
                f"{self.name}: the part that was opened is not the part its "
                f"record describes - {differing}. "
                + ("Its file has changed since it was described. "
                   if changed else
                   "Its file has not changed, so the record was altered. ")
                + "Open Name faces on it, or import it again: the record is "
                  "measured again from the file, and every name that still "
                  "fits a face is kept.")
        if changed:
            self.notes.append(
                f"{self.name}: its part file is not the one its faces were "
                f"named on - the digest differs - but it is the same part: "
                f"OpenCASCADE measures the volume, area and box its record "
                f"holds, and every name still matches one face"
                + (": " + ", ".join(sorted(named)) if named else "") + ".")
        for name, tags in named.items():
            self.face_area[name] = math.fsum(
                float(gmsh.model.occ.getMass(2, tag)) for tag in tags)
        return named

    def _name_faces(self, gmsh):
        """
        A stable name for every boundary surface, from where it is.

        Classified by its own extent and position, never by the tag gmsh gave
        it: tags depend on the order operations happened in, so a name taken
        from one would move when the build changed and a boundary condition
        would silently land on a different face.
        """
        d = self._dimensions()
        span = max([d[k] for k in d] + [1e-9])
        # gmsh pads a bounding box by a small absolute amount - a flat face on
        # a 6 mm body came back 0.2 micron thick - so "flat" is judged against
        # the body's own size rather than against zero. A thousandth of the
        # largest dimension is far above that padding and far below any real
        # thickness, but only while the body is not extreme, so say when it is
        # rather than misclassify a face on a foil.
        tolerance = 1e-3 * span
        thin = [k for k, v in d.items() if 0 < v < 10 * tolerance]
        if thin:
            raise MeshError(
                f"{self.name}: {', '.join(sorted(thin))} is under a hundredth "
                f"of the body's largest dimension. Face naming works by "
                f"telling a flat surface from a curved one, and at that "
                f"aspect ratio the two are not distinguishable here.")
        named = {}
        for dim, tag in gmsh.model.getEntities(2):
            low_x, low_y, low_z, high_x, high_y, high_z = \
                gmsh.model.getBoundingBox(dim, tag)
            flat = [_degenerate(low_x, high_x, tolerance),
                    _degenerate(low_y, high_y, tolerance),
                    _degenerate(low_z, high_z, tolerance)]
            if sum(flat) == 1:
                axis = "xyz"[flat.index(True)]
                middle = (low_x, low_y, low_z)["xyz".index(axis)]
                name = f"{axis}{'-' if middle < 0 else '+'}"
            elif self.cutters:
                # A body cut by its siblings: which circle, by geometry
                # (stage 8, M3-5). The outer skin may now be several pieces.
                name = self._curved_by_geometry(gmsh, tag, d)
                if name in named:
                    named[name] = _tags(named[name]) + [tag]
                    self.face_area[name] += float(gmsh.model.occ.getMass(dim, tag))
                    continue
            else:
                # A curved surface. Which one it is follows from its radius:
                # the outer skin of a shell reaches further from the axis than
                # its bore does, and a solid body has only the one.
                reach = max(abs(low_x), abs(high_x), abs(low_y), abs(high_y))
                name = ("outer" if d["inner"] > 0 and
                        reach > 0.5 * (d["inner"] + d["outer"]) else
                        "inner" if d["inner"] > 0 else
                        "side" if self.shape == "tube" else "surface")
            if name in named:
                raise MeshError(
                    f"{self.name}: two surfaces both classify as {name!r}. "
                    f"The naming rule does not describe this body, so a "
                    f"boundary condition on it would be ambiguous.")
            named[name] = tag
            self.face_area[name] = float(gmsh.model.occ.getMass(dim, tag))
        # The shape said which faces it would have before anything was built.
        # If the mesher produced a different set, the naming rule and the
        # geometry disagree, and a boundary condition written against either
        # would be written against the wrong thing.
        expected = set(face_names({"shape": self.shape, "params": self.params}))
        if expected and self.cutters:
            expected |= {f"cut:{cutter[0]}" for cutter in self.cutters}
        if expected and set(named) != expected:
            raise MeshError(
                f"{self.name}: its shape says the faces are "
                f"{', '.join(sorted(expected))}, but meshing produced "
                f"{', '.join(sorted(named))}.")
        return named

    # -- meshing -------------------------------------------------------------
    def mesh(self, size, order=1, min_quality=0.05):
        """Fill the body with tetrahedra no larger than `size` metres.

        Linear tetrahedra only. Second-order ones were tried and refused:
        gmsh's ten-node ordering is not CalculiX's, and the elements it wrote
        came back as `nonpositive jacobian determinant` from the solver rather
        than as a better answer. Reordering them is a real piece of work and
        an unverified reordering is worse than none, so the door is shut
        rather than left ajar.

        `min_quality` is the worst element shape tolerated, as gmsh's signed
        inverse condition number: 1 is perfect, 0 is flat, and negative is
        inside out. A mesh below it is refused here rather than at the
        solver, where a sliver surfaces as an arithmetic error naming an
        element number and nothing else.
        """
        import g4cad
        gmsh = _gmsh()
        if size <= 0:
            raise MeshError(f"{self.name}: a mesh size must be positive")
        if int(order) != 1:
            raise MeshError(
                f"{self.name}: only linear tetrahedra are written. gmsh's "
                f"second-order node ordering differs from CalculiX's, and the "
                f"deck that results is rejected by the solver as having "
                f"inverted elements. Refine the mesh instead.")
        g4cad.start_gmsh(gmsh)
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.model.add(self.name)
            solid = self._build(gmsh)
            gmsh.model.occ.synchronize()
            named = (self._name_part(gmsh, solid) if self.shape == "cad"
                     else self._name_faces(gmsh))
            # Physical groups are what survive into the written mesh as named
            # sets, which is how a boundary condition finds its face again.
            for face, found in named.items():
                group = gmsh.model.addPhysicalGroup(2, _tags(found))
                gmsh.model.setPhysicalName(2, group, face)
            group = gmsh.model.addPhysicalGroup(3, [solid])
            gmsh.model.setPhysicalName(3, group, "body")
            gmsh.option.setNumber("Mesh.MeshSizeMax", size)
            gmsh.option.setNumber("Mesh.MeshSizeMin", size / 4.0)
            gmsh.option.setNumber("Mesh.ElementOrder", 1)
            try:
                gmsh.model.mesh.generate(3)
            except Exception as error:
                # gmsh's own exception says what it could not do and nothing
                # of which body; a caller that catches MeshError is told both
                # (core finding F-8: a cone turned on its axis made a solid
                # whose apex the mesher could not fill, and the raw error
                # passed every handler that names a body).
                raise MeshError(
                    f"{self.name}: gmsh could not fill it with tetrahedra - "
                    f"{error}") from None
            self.size = float(size)
            self._check_quality(gmsh, solid, min_quality)
            if self.placed is not None:
                # Made in the body's own frame and then moved - gmsh's own
                # affine transform of the nodes, nothing of ours - so a body
                # has the same mesh wherever it stands: gmsh meshes a solid
                # OpenCASCADE has moved differently (stage 6b, measured: 3,491
                # nodes, 3,500 moved, 3,481 turned), and its answer and its
                # mesh_deficit would move with it.
                rotation, origin = self.placed
                gmsh.model.mesh.affineTransform(_rows(rotation, origin))
                self.placed_how = "placed mesh"
            self._read(gmsh, named, solid)
            self._place_worst()
        finally:
            gmsh.finalize()
        return self

    def _read(self, gmsh, named, solid):
        tags, coordinates, _ = gmsh.model.mesh.getNodes()
        self.nodes = {int(tag): tuple(coordinates[3 * i:3 * i + 3])
                      for i, tag in enumerate(tags)}
        self.elements = []
        # Every element of the session, which is this body's while it is the
        # only solid there; its own solid's where several were meshed as one.
        kinds, element_tags, node_tags = (
            gmsh.model.mesh.getElements(3) if self.alone
            else gmsh.model.mesh.getElements(3, solid))
        for kind, ids, connectivity in zip(kinds, element_tags, node_tags):
            per = {4: 4, 11: 10}.get(int(kind))
            if per is None:
                raise MeshError(f"{self.name}: unexpected element type {kind}")
            for index, ident in enumerate(ids):
                self.elements.append(
                    (int(ident), [int(n) for n in
                                  connectivity[per * index:per * (index + 1)]]))
        if not self.elements:
            raise MeshError(f"{self.name}: meshing produced no elements")
        # Only the nodes a tetrahedron uses. gmsh hands back every node of
        # every entity, and a part with a stray point - a vertex of an imported
        # model that no volume uses - brings one that no element touches: a
        # place with no share of the body that a solver cannot determine.
        # Numbered again from 1 where any were dropped, because a deck's node
        # set is written as a run from the first to the last.
        used = sorted({n for _i, connectivity in self.elements
                       for n in connectivity})
        renumber = None
        self.mesher_tags = {tag: tag for tag in used}
        if len(used) != len(self.nodes):
            renumber = {old: new for new, old in enumerate(used, start=1)}
            self.mesher_tags = {new: old for old, new in renumber.items()}
            self.nodes = {renumber[old]: self.nodes[old] for old in used}
            self.elements = [(ident, [renumber[n] for n in connectivity])
                             for ident, connectivity in self.elements]
        self.face_nodes = {}
        self.face_facets = {}
        for face, found in named.items():
            # One surface for a primitive's face; a name on a part may cover
            # several, and its nodes and triangles are all of theirs.
            ids, facets = set(), []
            for tag in _tags(found):
                face_tags, _c, _p = gmsh.model.mesh.getNodes(
                    2, tag, includeBoundary=True)
                ids.update(int(t) for t in face_tags)
                # The triangles covering the face, so a mean over it can weigh
                # each node by the area around it rather than count nodes.
                kinds, _ids, corners = gmsh.model.mesh.getElements(2, tag)
                facets += [
                    tuple(int(n) for n in connectivity[3 * i:3 * i + 3])
                    for kind, connectivity in zip(kinds, corners)
                    if int(kind) == 2
                    for i in range(len(connectivity) // 3)]
            if renumber is not None:
                ids = {renumber[t] for t in ids if t in renumber}
            self.face_nodes[face] = sorted(ids)
            if renumber is not None:
                facets = [tuple(renumber[n] for n in facet) for facet in facets]
            self.face_facets[face] = facets
        self.volume_m3 = float(gmsh.model.occ.getMass(3, solid))

    def _check_quality(self, gmsh, solid, floor):
        """Refuse a mesh with elements too misshapen to solve on."""
        kinds, tags, _n = (gmsh.model.mesh.getElements(3) if self.alone
                           else gmsh.model.mesh.getElements(3, solid))
        worst, where, every = 1.0, None, []
        for ids in tags:
            if not len(ids):
                continue
            quality = gmsh.model.mesh.getElementQualities(
                [int(t) for t in ids], "minSICN")
            for tag, value in zip(ids, quality):
                every.append(float(value))
                if value < worst:
                    worst, where = float(value), int(tag)
        self.quality = worst
        # The whole distribution, not only its worst member: one sliver in a
        # good mesh and a mesh of slivers have the same minimum. gmsh measured
        # every element; this only counts them into tenths.
        every.sort()
        tenths = [0] * 10
        for value in every:
            tenths[min(9, max(0, int(value * 10)))] += 1
        self.quality_report = {
            "measure": "minSICN", "by": f"gmsh {gmsh_version()}",
            "elements": len(every), "worst": worst, "worst_element": where,
            "median": every[len(every) // 2] if every else None,
            "lowest_tenth": every[len(every) // 10] if every else None,
            "under_floor": sum(1 for value in every if value < floor),
            "floor": float(floor), "tenths": tenths, "worst_at": None}
        if where is not None and worst < floor:
            raise MeshError(
                f"{self.name}: element {where} has a shape quality of "
                f"{worst:.4g}, under the {floor:g} floor. "
                + ("It is inside out." if worst <= 0 else "It is a sliver.")
                + " Solving on it would give an answer whose error is the "
                  "mesh rather than the physics; change the size and remesh.")

    def _place_worst(self):
        """Where the worst element is: the mean of its corners, in metres."""
        report = self.quality_report
        if not report or report.get("worst_element") is None:
            return
        for ident, connectivity in self.elements:
            if ident == report["worst_element"]:
                corners = [self.nodes[n] for n in connectivity[:4]]
                report["worst_at"] = [sum(p[k] for p in corners) / len(corners)
                                      for k in (0, 1, 2)]
                return

    def record(self):
        """
        This mesh, against the geometry it is a mesh of.

        One body may be meshed several times - once for each engine that
        solves on it, at that engine's own size - and each of those is one of
        these, under the same `geometry` and `part`. What relates them is what
        each says about the one geometry: how much of its volume the elements
        enclose, how much of each named face their triangles cover, against
        what OpenCASCADE measured of the solid itself. `mesh` is the mesh's own
        identity (`g4meshfield.Mesh.fingerprint`), the same one a field on it
        is held to.
        """
        from g4meshfield import _triangle_area
        mesh = self.to_mesh()
        enclosed = mesh.total_measure()
        faces = {}
        for face in sorted(self.face_nodes):
            covered = math.fsum(
                _triangle_area(*(self.nodes[n] for n in facet))
                for facet in self.face_facets.get(face, ()))
            faces[face] = {"nodes": len(self.face_nodes[face]),
                           "area_m2": self.face_area.get(face),
                           "meshed_m2": covered}
        record = {
            "geometry": self.name, "shape": self.shape,
            "part": self.params.get("digest") if self.shape == "cad" else None,
            "mesh": mesh.fingerprint(), "mesher": f"gmsh {gmsh_version()}",
            "size_m": self.size, "nodes": len(self.nodes),
            "elements": len(self.elements),
            "volume_m3": self.volume_m3 if self.measured else None,
            "meshed_m3": enclosed,
            "deficit": ((self.volume_m3 - enclosed) / self.volume_m3
                        if self.measured and self.volume_m3 else None),
            "faces": faces, "quality": self.quality_report}
        if self.placed_how:
            # Which path put it where it stands (stage 6b, Gate): its own
            # frame's mesh moved there, or meshed there with its neighbours.
            # The fingerprint above is of the mesh as placed.
            record["placed"] = {"how": self.placed_how, "said": self.placed_said}
        return record

    def record_lines(self):
        """The record as `{what: which}` strings, for a run's provenance."""
        record = self.record()
        label = self.name
        size = (f" at {record['size_m'] * 1e3:g} mm" if record["size_m"] else "")
        part = (f"; part {record['part'][:12]}" if record["part"] else "")
        lines = {f"mesh of {label}": (
            f"{record['mesher']}, {record['nodes']} nodes, "
            f"{record['elements']} linear tetrahedra{size}{part}; "
            f"mesh {str(record['mesh'])[:12]}; encloses "
            f"{record['meshed_m3']:.6g} m3"
            + (f" of the geometry's {record['volume_m3']:.6g} ("
               f"{-100 * record['deficit']:+.3f} %)"
               if record["deficit"] is not None else
               "; the geometry it is a mesh of was not measured where this "
               "was written, so nothing is said of how much of it that is"))}
        if record["faces"] and self.measured:
            lines[f"faces of {label}"] = "; ".join(
                f"{face} {entry['area_m2'] * 1e6:.6g} mm2, its triangles "
                f"{entry['meshed_m2'] * 1e6:.6g}"
                for face, entry in record["faces"].items()
                if entry["area_m2"])
        quality = record["quality"]
        if quality:
            where = quality.get("worst_at")
            lines[f"mesh quality of {label}"] = (
                f"{quality['measure']} by {quality['by']}, 1 is a regular "
                f"tetrahedron: worst {quality['worst']:.3f}"
                + (f" at ({where[0] * 1e3:.4g}, {where[1] * 1e3:.4g}, "
                   f"{where[2] * 1e3:.4g}) mm" if where else "")
                + f", a tenth of the elements under "
                  f"{quality['lowest_tenth']:.3f}, median "
                  f"{quality['median']:.3f}; {quality['under_floor']} of "
                  f"{quality['elements']} under the {quality['floor']:g} "
                  f"floor; by tenths "
                + " ".join(str(count) for count in quality["tenths"]))
        if record.get("placed"):
            lines[f"place of {label}"] = (f"{record['placed']['how']}: "
                                          f"{record['placed']['said']}")
        return lines

    def face_mesh(self, face, geometry=None):
        """
        One named face as a mesh of its own: its triangles, on a surface.

        `geometry` is what it is a mesh *of*. For the face two bodies share
        that is the interface's one name, given by both - which is what makes
        the two bodies' meshes of it, each cut at its own body's size, two
        meshes of one object, and a value carried between them a mapping the
        wire can name like any other. Nothing here places one side's values at
        the other's points: that is the mapper's.
        """
        from g4meshfield import Mesh
        facets = self.face_facets.get(face)
        if not facets:
            raise MeshError(
                f"{self.name}: no triangles are known for a face called "
                f"{face!r}; it has {', '.join(sorted(self.face_facets))}.")
        order = sorted({node for facet in facets for node in facet})
        index = {node: i for i, node in enumerate(order)}
        return Mesh(geometry or face, "body",
                    [self.nodes[node] for node in order], "triangle",
                    [[index[node] for node in facet] for facet in facets],
                    support="face",
                    name=f"{face} of {self.name}, {len(facets)} triangles")

    def face_sets(self):
        """
        {face: the node set it is in a deck}. Never made from a person's word.

        The ten names this module gives keep their spelling - `F_side`,
        `F_xM` - which is known to stay ten names however a solver folds them.
        A part's faces are called whatever somebody typed, and a set name made
        from that is a name made safe, which is a name made ambiguous: `end-a`
        and `endMa` were one set, and so, to CalculiX, which reads upper case
        and drops blanks, were `Hot` and `hot`. Both held values were written
        against one set, CalculiX ran, and neither face came out at its own
        (stage 6, first review, F1 - stage 4's F1 again). So a part's faces are
        numbered, in the order their names sort, and the name stays here.
        """
        given = set(BOX_FACES) | set(CURVED_FACES)
        sets, count = {}, 0
        for face in sorted(self.face_nodes):
            if face in given:
                sets[face] = f"F_{_set(face)}"
            else:
                count += 1
                sets[face] = f"F_{count}"
        return sets

    def faces(self):
        return dict(self.face_nodes)

    def report(self):
        return (f"{self.name}: {len(self.nodes)} nodes, "
                f"{len(self.elements)} elements, {self.volume_m3:.6g} m3, "
                f"worst element {self.quality:.3f}, "
                f"faces " + ", ".join(sorted(self.face_nodes)))

    # -- writing -------------------------------------------------------------
    def rigid_holds(self, tolerance=1e-9):
        """
        Three nodes that hold a free body against rigid motion and nothing else
        (stage 8, M1a): A in x, y and z; B in x and y; C in y. B shares A's x
        and y, and C shares A's y, each to `tolerance` of the body's size - so
        a uniform dilatation about A meets every hold exactly, and the six
        rigid motions are gone. B is the node farthest from A along z among
        those, and C the one farthest from the line through A and B. A body
        whose mesh has no such nodes is refused by name: a hold that bends it
        would be a load.
        """
        nodes = self.nodes
        order = sorted(nodes)
        span = max(max(nodes[n][k] for n in order) - min(nodes[n][k] for n in order)
                   for k in range(3))
        if not span > 0:
            raise MeshError(f"{self.name}: a mesh of no extent has nothing to hold")
        q = tolerance * span
        best = None
        by_xy = {}
        for n in order:
            x, y, _z = nodes[n]
            by_xy.setdefault((round(x / q), round(y / q)), []).append(n)
        for members in by_xy.values():
            if len(members) < 2:
                continue
            low = min(members, key=lambda n: (nodes[n][2], n))
            high = max(members, key=lambda n: (nodes[n][2], -n))
            gap = nodes[high][2] - nodes[low][2]
            if gap > 0 and (best is None or gap > best[0]):
                best = (gap, low, high)
        if best is None:
            raise MeshError(
                f"{self.name}: no two nodes of its mesh share an x and a y, so "
                f"no three nodes hold it against rigid motion without bending it")
        _gap, a, b = best
        ax, ay, az = nodes[a]
        c, reach = None, 0.0
        for n in order:
            x, y, z = nodes[n]
            if abs(y - ay) <= q:
                d = math.hypot(x - ax, 0.0)
                if d > reach:
                    c, reach = n, d
        if c is None or not reach > q:
            raise MeshError(
                f"{self.name}: no node shares A's y away from the line through A "
                f"and B, so its rotation about that line is not held")
        return a, b, c

    # A linear tetrahedron's faces as CalculiX numbers them, by the element's
    # own corner positions: F1 = 1-2-3, F2 = 1-4-2, F3 = 2-4-3, F4 = 3-4-1.
    _TETRA_FACES = ((0, 1, 2), (0, 3, 1), (1, 3, 2), (2, 3, 0))

    def _film_lines(self, film):
        """*FILM lines - element, face label, surrounding temperature, coefficient - for every element face that lies
        on a named face under a film."""
        owner = {}
        for ident, connectivity in self.elements:
            corners = connectivity[:4]
            for number, local in enumerate(self._TETRA_FACES, start=1):
                owner[frozenset(corners[i] for i in local)] = (ident, number)
        lines = []
        for face, (h, outside) in sorted(film.items()):
            h, outside = float(h), float(outside)
            if not h > 0:
                raise MeshError(f"{self.name}: the film on {face} has a coefficient of {h!r}")
            facets = self.face_facets.get(face) or ()
            if not facets:
                raise MeshError(f"{self.name}: the film's face {face!r} has no triangles to write it on")
            for facet in facets:
                found = owner.get(frozenset(facet))
                if found is None:
                    raise MeshError(f"{self.name}: a triangle of {face} belongs to no element's face")
                lines.append(f"{found[0]}, F{found[1]}, {outside:.10g}, {h:.10g}")
        return lines

    def mechanical_deck(self, temperature, expansion, youngs_modulus,
                        poisson_ratio, reference, zero=None):
        """
        A self-contained CalculiX deck for a free thermal expansion of this one
        body (stage 8, M1a; Gate's ruling 3, M1-3): linear elasticity, the
        thermal strain alpha (T - reference), held only against rigid motion by
        `rigid_holds`, loaded by `temperature` ({node: K}, the solved field) and
        nothing else. Both the initial temperature and *EXPANSION's ZERO are
        `reference`, so the strain is zero where T equals it. Its displacement
        comes back in the .frd (*NODE FILE, U).

        M5 P-9 (R-23, R-25): `expansion` may be a table of (K, mean coefficient)
        pairs - CalculiX's total coefficients from *EXPANSION's ZERO, its eq. 168
        - written one row each; `zero` is then that ZERO (None: `reference`, as a
        single number always has), the initial temperature still `reference`.
        Every node's temperature and `reference` lie inside the table, or it is
        refused here: CalculiX would extrapolate it, with only a warning.
        """
        if self.element_sets:
            raise MeshError(f"{self.name}: a thermal expansion is solved for one "
                            f"body at a time here, not for {len(self.element_sets)} "
                            f"joined")
        table = isinstance(expansion, (list, tuple))
        for label, value in ((() if table else (("expansion", expansion),))
                             + (("youngs_modulus", youngs_modulus),
                                ("poisson_ratio", poisson_ratio),
                                ("expansion_reference", reference))
                             + (() if zero is None else (("expansion_zero", zero),))):
            if not isinstance(value, (int, float)) or not math.isfinite(value):
                raise MeshError(f"{self.name}: {label} must be a number, not {value!r}")
        if not youngs_modulus > 0 or not -1.0 < poisson_ratio < 0.5 or not reference > 0:
            raise MeshError(f"{self.name}: Young's modulus above zero, a Poisson "
                            f"ratio between -1 and 0.5 and a reference above 0 K")
        missing = sorted(set(self.nodes) - set(temperature))
        if missing:
            raise MeshError(f"{self.name}: no temperature at {len(missing)} nodes "
                            f"of its mesh")
        if table:
            rows = [(float(k), float(alpha)) for k, alpha in expansion]
            if (len(rows) < 2 or not all(math.isfinite(k) and math.isfinite(alpha) for k, alpha in rows)
                    or any(q[0] <= p[0] for p, q in zip(rows, rows[1:])) or not rows[0][0] > 0):
                raise MeshError(f"{self.name}: an expansion table is [K, mean coefficient] pairs in rising "
                                f"temperature, at least two, finite, every K above 0")
            low, high = rows[0][0], rows[-1][0]
            outside = [ident for ident in sorted(self.nodes) if not low <= float(temperature[ident]) <= high]
            if outside or not low <= float(reference) <= high:
                first = (f"; the first at node {outside[0]}, {float(temperature[outside[0]]):.12g} K"
                         if outside else "")
                raise MeshError(f"{self.name}: the expansion table holds {low:.12g} to {high:.12g} K and is "
                                f"refused outside it (CalculiX would extrapolate): the initial "
                                f"{float(reference):.12g} K, {len(outside)} node(s) outside{first}")
        elif zero is not None:
            raise MeshError(f"{self.name}: expansion_zero is the ZERO of an expansion table, not of one number")
        a, b, c = self.rigid_holds()
        kind = "C3D4" if len(self.elements[0][1]) == 4 else "C3D10"
        # Numbers at 12 significant digits: CalculiX reads a field of at most 20
        # characters, and a coordinate of -7.49830360911069e-34 at 15 digits is
        # 21 - read short, it moved its node and inverted the elements around it
        # (measured, stage 8 M1a's first check run).
        out = [f"** {self.name!r}", "*HEADING",
               " a free thermal expansion of a body meshed from the app geometry",
               "*NODE"]
        for ident in sorted(self.nodes):
            x, y, z = self.nodes[ident]
            out.append(f"{ident}, {x:.12g}, {y:.12g}, {z:.12g}")
        out.append(f"*ELEMENT, TYPE={kind}, ELSET=EALL")
        for ident, connectivity in self.elements:
            out.append(f"{ident}, " + ", ".join(str(n) for n in connectivity))
        out.append("*NSET, NSET=NALL, GENERATE")
        out.append(f"{min(self.nodes)}, {max(self.nodes)}, 1")
        out += ["*MATERIAL, NAME=BODY", "*ELASTIC",
                f"{float(youngs_modulus):.12g}, {float(poisson_ratio):.12g}",
                f"*EXPANSION, ZERO={float(reference if zero is None else zero):.12g}"]
        out += ([f"{alpha:.12g}, {k:.12g}" for k, alpha in rows] if table
                else [f"{float(expansion):.12g}"])
        out += ["*SOLID SECTION, ELSET=EALL, MATERIAL=BODY",
                "*INITIAL CONDITIONS, TYPE=TEMPERATURE",
                f"NALL, {float(reference):.12g}",
                "** held against rigid motion only: A in x y z, B in x y, C in y",
                "*BOUNDARY", f"{a}, 1, 3", f"{b}, 1, 2", f"{c}, 2, 2",
                "*STEP", "*STATIC", "*TEMPERATURE"]
        for ident in sorted(self.nodes):
            out.append(f"{ident}, {float(temperature[ident]):.12g}")
        out += ["*NODE FILE", "U", "*END STEP"]
        return "\n".join(out) + "\n"

    def heat_deck(self, conductivity, boundary, source=0.0, initial=293.15,
                  film=None, loads=None, reactions=False, precedence=(),
                  transient=None):
        """
        A self-contained CalculiX deck for conduction in this body: steady, or
        one transient step when `transient` is given (stage 8, M3-3, the
        cross-check of g4fem's step) - {"dt": s, "density": kg/m3,
        "specific_heat": J/kg/K, "start": {node: K}}: *DENSITY and *SPECIFIC
        HEAT on the material, each node's start temperature as its initial
        condition, and *HEAT TRANSFER, DIRECT over the one step.

        `boundary` maps a face name to a held temperature, `film` maps one to
        (coefficient, surrounding temperature), written as *FILM on the face's
        element faces - until stage 8, M3-3 a film was checked by its face's
        name and then not written at all. A face named in neither is
        adiabatic, which is CalculiX's own default and is stated here so that
        nobody has to infer it.

        Where two held faces meet at different values the deck is refused,
        unless `precedence` says which keeps the edge - and then each held
        node is written once, with the one value `resolve_held` gives it. It
        used to be one `*BOUNDARY` line per face whatever they said, in the
        order the names sort, and CalculiX lets the last line win at a node
        two lines name: renaming a face moved the edge's temperature, and every
        temperature near it. Where every face agrees with its neighbours there
        is no last line to win, and the deck keeps one line per face.

        Self-contained on purpose: the bridge refuses a deck with *INCLUDE,
        because a deck that reads a file the bridge did not write is a deck
        whose contents nobody checked.
        """
        for face in list(boundary) + list(film or {}):
            if face not in self.face_nodes:
                raise MeshError(
                    f"{self.name}: no face called {face!r}. It has "
                    f"{', '.join(sorted(self.face_nodes))}.")
        # Several bodies joined in one mesh (`joined`) have a conductivity and
        # a source each, by body; one body has one of each.
        parts = sorted(self.element_sets)
        if parts:
            if not isinstance(conductivity, dict) or sorted(conductivity) != parts:
                raise MeshError(
                    f"{self.name}: state a conductivity for each of "
                    f"{', '.join(parts)}")
            if source and (not isinstance(source, dict)
                           or not set(source) <= set(parts)):
                raise MeshError(f"{self.name}: a source is stated by body")
        elif isinstance(conductivity, dict) or isinstance(source, dict):
            raise MeshError(f"{self.name}: one body has one conductivity and "
                            f"one source, not one by name")
        for value in (conductivity.values() if parts else [conductivity]):
            if not value > 0:
                raise MeshError(f"{self.name}: conductivity must be positive")
        kind = "C3D4" if len(self.elements[0][1]) == 4 else "C3D10"
        # The body's name is somebody's word, so it goes in a comment: a name
        # beginning with an asterisk on the heading's line would be a keyword.
        out = [f"** {self.name!r}", "*HEADING",
               " a body meshed from the app geometry", "*NODE"]
        for ident in sorted(self.nodes):
            x, y, z = self.nodes[ident]
            out.append(f"{ident}, {x:.10g}, {y:.10g}, {z:.10g}")
        out.append(f"*ELEMENT, TYPE={kind}, ELSET=EALL")
        for ident, connectivity in self.elements:
            out.append(f"{ident}, " + ", ".join(str(n) for n in connectivity))
        out.append("*NSET, NSET=NALL, GENERATE")
        out.append(f"{min(self.nodes)}, {max(self.nodes)}, 1")
        sets = self.face_sets()
        for face in sorted(self.face_nodes):
            if sets[face] != f"F_{_set(face)}":
                # A comment, for whoever reads the deck: CalculiX does not.
                out.append(f"** {sets[face]} is the face named {face!r}")
            out.append(f"*NSET, NSET={sets[face]}")
            ids = self.face_nodes[face]
            for start in range(0, len(ids), 8):
                out.append(", ".join(str(n) for n in ids[start:start + 8]))
        if parts:
            # Numbered, like a part's faces: a body's name is somebody's word.
            for index, part in enumerate(parts, start=1):
                out.append(f"** B_{index} is the body named {part!r}")
                out.append(f"*ELSET, ELSET=B_{index}")
                ids = self.element_sets[part]
                for start in range(0, len(ids), 8):
                    out.append(", ".join(str(i) for i in ids[start:start + 8]))
            for index, part in enumerate(parts, start=1):
                out += [f"*MATERIAL, NAME=BODY_{index}", "*CONDUCTIVITY",
                        f"{float(conductivity[part]):.10g}",
                        f"*SOLID SECTION, ELSET=B_{index}, "
                        f"MATERIAL=BODY_{index}"]
        else:
            out += ["*MATERIAL, NAME=BODY", "*CONDUCTIVITY",
                    f"{conductivity:.10g}"]
            if transient:
                out += ["*DENSITY", f"{float(transient['density']):.10g}",
                        "*SPECIFIC HEAT",
                        f"{float(transient['specific_heat']):.10g}"]
            out += ["*SOLID SECTION, ELSET=EALL, MATERIAL=BODY"]
        if transient and parts:
            raise MeshError(f"{self.name}: a transient deck is written for one body")
        if transient:
            start = transient["start"]
            missing = [node for node in self.nodes if node not in start]
            if missing:
                raise MeshError(f"{self.name}: no start temperature for {len(missing)} nodes")
            dt = float(transient["dt"])
            if not dt > 0:
                raise MeshError(f"{self.name}: a transient step of {dt!r} s")
            out += ["*INITIAL CONDITIONS, TYPE=TEMPERATURE"]
            out += [f"{node}, {float(start[node]):.10g}" for node in sorted(self.nodes)]
            # One increment over the step: the same backward-Euler step g4fem
            # takes, so the two answer the same question.
            out += ["*STEP, INC=1", "*HEAT TRANSFER, DIRECT", f"{dt:.10g}, {dt:.10g}"]
        else:
            out += ["*INITIAL CONDITIONS, TYPE=TEMPERATURE", f"NALL, {initial:.10g}",
                    "*STEP", "*HEAT TRANSFER, STEADY STATE"]
        if boundary:
            held = resolve_held(self.face_nodes, boundary, precedence,
                                label=self.name)
            out.append("*BOUNDARY")
            settled = any(
                abs(held[node] - float(value))
                > 1e-9 * max(1.0, abs(held[node]), abs(float(value)))
                for face, value in boundary.items()
                for node in self.face_nodes[face])
            if settled:
                for node in sorted(held):
                    out.append(f"{node}, 11, 11, {held[node]:.10g}")
            else:
                for face, value in sorted(boundary.items()):
                    out.append(f"{sets[face]}, 11, 11, {float(value):.10g}")
        if source and parts:
            lines = [f"B_{index}, BF, {float(source[part]):.10g}"
                     for index, part in enumerate(parts, start=1)
                     if source.get(part)]
            if lines:
                out += ["*DFLUX"] + lines
        elif source:
            out += ["*DFLUX", f"EALL, BF, {float(source):.10g}"]
        if film:
            out += ["*FILM"] + self._film_lines(film)
        if loads:
            # Watts at nodes, the way a mapped heat source arrives: a
            # concentrated flux on degree of freedom 11. CalculiX reads a
            # number from at most twenty characters and stops the run on
            # anything longer - `6.9945002552076547e-05` was refused - so each
            # load is written to fourteen figures, which fits with its sign and
            # keeps the sum the deck carries to about 1e-13 of what arrived.
            # Below 1e-99 W a load is nothing, and its three-digit exponent
            # would not fit.
            lines = [f"{node}, 11, {float(watts):.13e}"
                     for node, watts in sorted(loads.items())
                     if abs(watts) >= 1e-99]
            if lines:
                out += ["*CFLUX"] + lines
        out += ["*NODE PRINT, NSET=NALL", "NT"]
        if reactions:
            # What conduction took out through each held face, for a balance.
            for face in sorted(boundary):
                out += [f"*NODE PRINT, NSET={sets[face]}", "RFL"]
        out += ["*END STEP", ""]
        return "\n".join(out)


def _set(face):
    return face.replace("-", "M").replace("+", "P")


def interfaces_of(name, interfaces):
    """{interface name: [signatures]} for the faces body `name` shares."""
    found = {}
    for entry in interfaces or ():
        if name in (entry.get("between") or ()):
            if str(entry.get("name")) in found:
                raise MeshError(
                    f"{name} shares two faces that are both called "
                    f"{entry.get('name')}. One name is one face: rename one "
                    f"of the interfaces.")
            found[str(entry.get("name"))] = list(entry.get("faces") or ())
    return found


# Within this of each other, in metres, two placed bodies touch: OpenCASCADE's
# own Precision::Confusion, the 1e-7 m it pads every bounding box by. The
# distance is OpenCASCADE's (occ.getDistance); this only reads it.
TOUCH_TOLERANCE = 1e-7


def _said_place(volume, origin):
    """Where a placed mesh stands, for its record: its origin, and each turn
    it carries - its own, and the one its repeat gave it - as stated. A stated
    zero is no turn and is not said as one (Reviewer, review 7, A1)."""
    import g4placement
    where = ", ".join(f"{c:.6g}" for c in origin)
    turns = [(key, volume.get(key)) for key in g4placement.TURN_KEYS
             if g4placement.reading_of(volume.get(key)) == g4placement.A_TURN]
    return (f"its origin at ({where}) m"
            + "".join(f", turned {turn.get('angle')} degrees about "
                      f"{list(turn.get('axis') or [])}"
                      + (" by its repeat" if key == "instance_turn" else "")
                      for key, turn in turns))


def _family(name, by_name):
    """A body's mothers up to the World and every body inside it: where it
    lies inside another it is contained, which the geometry states, not
    touching."""
    up, mother = set(), (by_name.get(name) or {}).get("mother")
    while mother in by_name and mother not in up:
        up.add(mother)
        mother = by_name[mother].get("mother")
    down, grew = set(), True
    while grew:
        grew = False
        for other, volume in by_name.items():
            if other not in down and (volume.get("mother") == name
                                      or volume.get("mother") in down):
                down.add(other)
                grew = True
    return up | down


def touching(volume, volumes, by_name=None):
    """
    [(name, metres)] for every other body OpenCASCADE says touches `volume`
    where each is placed - within TOUCH_TOLERANCE - its mothers and what is
    inside it apart (contained, as the geometry states).

    Every body is built and placed as the mesher would (`g4cad.place`) and
    asked `occ.getDistance`. A body OpenCASCADE cannot build - an imported
    surface mesh - cannot be asked, and is refused by name rather than taken
    as apart (stage 6b, Gate's C7).
    """
    import g4cad
    gmsh = _gmsh()
    volumes = list(volumes)
    by_name = by_name or {v.get("name"): v for v in volumes}
    name = volume.get("name")
    family = _family(name, by_name)
    others = [v for v in volumes if v.get("name") != name
              and v.get("name") not in family]
    if not others:
        return []
    found = []
    g4cad.start_gmsh(gmsh)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("touching")
        own = _placed_solids(gmsh, volume, by_name, name)
        for other in others:
            tags = _placed_solids(gmsh, other, by_name, name)
            distance = min(gmsh.model.occ.getDistance(3, a, 3, b)[0]
                           for a in own for b in tags)
            if 0 <= distance <= TOUCH_TOLERANCE:
                found.append((str(other.get("name")), float(distance)))
    finally:
        gmsh.finalize()
    return found


def _placed_solids(gmsh, entry, by_name, asking):
    """The solids `entry` is, built in the current gmsh model and placed where
    the mesher would place it (`g4cad.place`). `asking` is the body the
    question is about, named if `entry` cannot be built."""
    import g4cad
    label = str(entry.get("name"))
    if entry.get("shape") == "mesh":
        raise MeshError(
            f"{asking}: whether it touches {label} cannot be asked of "
            f"OpenCASCADE - {label} is an imported surface mesh - and a "
            f"body meshed alone is never taken to touch nothing unasked.")
    try:
        if entry.get("shape") in g4cad.SHAPES:
            before = {t for _d, t in gmsh.model.getEntities(3)}
            tags = [t for t in g4cad.bring_in(gmsh, entry.get("params") or {},
                                              label) if t not in before]
        else:
            tags = [Body.from_volume(entry)._build(gmsh)]
        gmsh.model.occ.synchronize()
        rotation, origin = g4cad.placement(entry, by_name, label)
        g4cad.place(gmsh, [(3, t) for t in tags], rotation, origin, label)
    except g4cad.CadError as error:
        raise MeshError(str(error)) from None
    return tags


def what_they_share(volume, other, by_name=None, faces=None):
    """
    What two bodies that touch have in common where they stand, as
    OpenCASCADE's fragment of the two says it: ("face", m2) where they share
    a face - its area, the faces both solids own after the fragment, summed;
    ("line or point", 0.0) where they meet along a line or at a point and own
    no face together; ("overlap", solids) where they share volume.

    Where `faces` is a list, each shared face is appended to it as nine points
    sampled on the face's own surface over its parameter range, in metres
    where they stand: where the face lies, for a reader that asks which side
    of a body it is on (core finding F-7, R-216).

    Asked only of a pair that touches, to say which of the three it is: a
    refusal that asks a person to state a face two bodies do not have sends
    them after nothing (stage 6b; Reviewer's A3).
    """
    import g4cad
    gmsh = _gmsh()
    by_name = by_name or {}
    g4cad.start_gmsh(gmsh)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("shared")
        first = _placed_solids(gmsh, volume, by_name, volume.get("name"))
        second = _placed_solids(gmsh, other, by_name, volume.get("name"))
        _made, lineage = gmsh.model.occ.fragment(
            [(3, t) for t in first], [(3, t) for t in second])
        gmsh.model.occ.synchronize()
        mine = {t for i in range(len(first)) for d, t in lineage[i] if d == 3}
        theirs = {t for i in range(len(first), len(first) + len(second))
                  for d, t in lineage[i] if d == 3}
        if len(mine) != len(first) or len(theirs) != len(second) or mine & theirs:
            return "overlap", len(mine | theirs)
        shared = [tag for pair, tags in g4cad.shared_faces(gmsh, sorted(mine | theirs)).items()
                  if (pair[0] in mine) != (pair[1] in mine) for tag in tags]
        area = math.fsum(float(gmsh.model.occ.getMass(2, tag)) for tag in shared)
        if faces is not None:
            faces.extend(_face_points(gmsh, tag) for tag in shared)
        return ("face", area) if area > 0 else ("line or point", 0.0)
    finally:
        gmsh.finalize()


def _face_points(gmsh, tag):
    """Nine points on face `tag`'s own surface, over its parameter range: a
    plane's points lie on its plane, a cylinder's on its cylinder."""
    low, high = gmsh.model.getParametrizationBounds(2, tag)
    uv = []
    for i in range(3):
        for j in range(3):
            uv += [float(low[0]) + (float(high[0]) - float(low[0])) * i / 2,
                   float(low[1]) + (float(high[1]) - float(low[1])) * j / 2]
    xyz = [float(x) for x in gmsh.model.getValue(2, tag, uv)]
    return [tuple(xyz[k:k + 3]) for k in range(0, len(xyz), 3)]


def _refuse_touching_unstated(volume, volumes, interfaces, by_name, related=()):
    """
    The bodies `volume` shares a stated interface with - or MeshError, by
    name, where OpenCASCADE says it touches one that no stated interface names.

    The one wording, for a body meshed alone and for each instance of a
    repeated one alike: meshed alone it would be insulated there without
    anybody having said so. And it says, of each pair, what OpenCASCADE says
    they share (`what_they_share`): a face - state it, or move one; a line or
    a point - tangent tubes, an edge, a corner - which is no face, so there is
    nothing to state and only moving one will do; or volume, which bodies do
    not share. Advice to state a face two bodies do not have sent a person
    after nothing (Reviewer's A3).
    """
    name = volume.get("name")
    by_name = by_name or {v.get("name"): v for v in volumes}
    stated = {other for entry in interfaces or ()
              if name in (entry.get("between") or ())
              for other in entry.get("between") if other != name}
    # A body related to this one by `cuts` takes its space out of it, so the
    # two touch by construction and share no volume once cut (stage 8, M3-5).
    # A stated interface is a FACE: it says how two bodies meet across one,
    # and never makes an overlap of their volumes into a meeting - so the kind
    # is looked at before an interface silences a pair (Gate's re-read of
    # 1279-1281, measured 20 Oct 09:20).
    touched, overlapping = [], []
    for other, distance in touching(volume, volumes, by_name):
        if other in related:
            continue
        if other not in stated:
            touched.append((other, distance))
            continue
        kind, amount = what_they_share(volume, by_name[other], by_name)
        if kind == "overlap":
            overlapping.append(f"{other} (they overlap: the fragment makes {amount} solids of the two)")
    if overlapping:
        raise MeshError(
            f"{name}: an interface is stated with {', '.join(overlapping)}. An "
            f"interface names a face two bodies share, and bodies do not share "
            f"volume: move one apart, or name the one in the other's cuts.")
    if not touched:
        return stated
    said, kinds = [], set()
    for other, distance in touched:
        kind, amount = what_they_share(volume, by_name[other], by_name)
        kinds.add(kind)
        near = f"{distance:.3g} m apart, within {TOUCH_TOLERANCE:g} m"
        said.append(
            f"{other} ({near}, across a face of {amount * 1e6:.6g} mm2)"
            if kind == "face" else
            f"{other} ({near}, along a line or at a point: no face)"
            if kind == "line or point" else
            f"{other} (they overlap: the fragment makes {amount} solids of the two)")
    words = [f"{name}: where it is placed it touches {', '.join(said)}, and no "
             f"interface between them is stated."]
    if "face" in kinds:
        words.append("Meshed alone it would be insulated across that face "
                     "without anybody having said so: state the face they "
                     "share - g4cad.describe_placed finds it - or move one apart.")
    if "line or point" in kinds:
        words.append("Bodies that meet along a line or at a point share no "
                     "face: there is nothing to state and nothing to find, so "
                     "move one apart.")
    if "overlap" in kinds:
        words.append("Bodies do not share volume: move one apart.")
    raise MeshError(" ".join(words))


def _refuse_shared_when_placed(name, stated,
                               how="is placed away from its own origin"):
    """MeshError, by name, for a placed body meshed by itself that shares a
    stated face: the face is stated where the two stand, and a body meshed by
    itself has its faces named in its own frame. The two are meshed as one
    (`mesh_together`) when they are solved together."""
    if stated:
        raise MeshError(
            f"{name}: it shares a face with {', '.join(sorted(stated))} and "
            f"{how}; meshed alone, the shared "
            f"face - stated where the two stand - would be looked for in "
            f"its own frame. Solve {', '.join(sorted(stated))} with it, "
            f"and the two are meshed as one.")


def _cutters_of(volume, by_name):
    """(this body's cutters in its own frame, metres; every body the cut
    relation joins it to, either way). A sibling that names it in its `cuts`
    is cut out of it exactly where g4regions takes its space out of the
    material - a solid unturned tube out of an unturned tube - or refused
    naming the cutter and the cut (stage 8, M3-5)."""
    import g4cad
    import g4placement
    name = volume.get("name")
    cutters, related = [], set()
    try:
        mine = set(g4placement.cuts_of(volume))
    except ValueError as error:
        raise MeshError(str(error)) from None
    for other_name, other in by_name.items():
        if other_name == name:
            continue
        if other_name in mine:
            related.add(other_name)
        try:
            theirs = g4placement.cuts_of(other)
        except ValueError as error:
            raise MeshError(str(error)) from None
        if name not in theirs:
            continue
        _space, why = g4regions._cut_space(other, volume, by_name)
        if why:
            raise MeshError(
                f"{name}: {other_name} names it in its cuts, and the mesher cuts "
                f"out only what the model cuts out of its material - {why}; "
                f"the cut is refused, never meshed whole")
        try:
            _r, mine_at = g4cad.placement(volume, by_name, str(name))
            _r, at = g4cad.placement(other, by_name, str(other_name))
        except g4cad.CadError as error:
            raise MeshError(str(error)) from None
        scale = g4regions._scale(other)
        params = other.get("params") or {}
        cutters.append((str(other_name), float(at[0] - mine_at[0]),
                        float(at[1] - mine_at[1]), float(at[2] - mine_at[2]),
                        float(params["rmax"]) * scale,
                        float(params["half_z"]) * scale))
        related.add(other_name)
        # What lies inside a cutter lies in the space the cut removes, so it
        # meets this body only as the cutter does (stage 8, M3-6: KRUSTY's
        # pools and vapours inside the pipes that cut the fuel were refused as
        # overlapping the UNCUT body the touching rule places - Gate's finding
        # of 20 Oct 17:45). A child reaching outside its cutter is refused where
        # the model is built (g4regions' nesting refusal), never here.
        related.update(_inside(other_name, by_name))
    return cutters, related


def _inside(name, by_name):
    """Every body inside `name`, at any depth - _family's downward half."""
    down, grew = set(), True
    while grew:
        grew = False
        for other, volume in by_name.items():
            if other not in down and (volume.get("mother") == name
                                      or volume.get("mother") in down):
                down.add(other)
                grew = True
    return down


def meshed_alone(volume, volumes, interfaces):
    """
    The Body for one body meshed by itself, ready to mesh (stage 6b).

    Named with every face it shares (`with_interfaces`); placed where its pos
    and rotation say - meshed in its own frame and the mesh then moved, so it
    has the same mesh and the same answer wherever it stands - and refused by
    name where OpenCASCADE says it touches a body no stated interface names:
    meshed alone it would be insulated there without anybody having said so.
    A placed body that shares a stated face with one solved elsewhere is not
    built in 6b: the face is stated where the two stand, and this names faces
    in the body's own frame.
    """
    import g4cad
    import numpy
    volumes = list(volumes)
    by_name = {v.get("name"): v for v in volumes}
    name = volume.get("name")
    # A body is meshed as its whole solid: one with a body placed inside it
    # (not in its bore) would mesh the child's space as its own, where the
    # system model now cuts it out - refused until the mesh is cut too
    # (stage 7b, Gate's ruling of 6 October).
    inside = [v.get("name") for v in volumes if v.get("mother") == name
              and g4regions._child_space(v, volume)[0] != "bore"]
    if inside:
        raise MeshError(
            f"{name} has {', '.join(inside)} placed inside it; meshfem meshes "
            f"{name} as its whole solid and does not cut {'them' if len(inside) > 1 else 'it'} "
            "out yet, so it is not cut - refused until the mesh is cut too.")
    cutters, related = _cutters_of(volume, by_name)
    stated = _refuse_touching_unstated(volume, volumes, interfaces, by_name,
                                       related)
    body = Body.from_volume(with_interfaces(volume, interfaces))
    body.cutters = cutters
    try:
        rotation, origin = g4cad.placement(volume, by_name, str(name))
    except g4cad.CadError as error:
        raise MeshError(str(error)) from None
    if any(origin) or not numpy.array_equal(rotation, numpy.eye(3)):
        _refuse_shared_when_placed(name, stated)
        body.placed = (rotation, origin)
        body.placed_said = _said_place(volume, origin)
    return body


def meshed_family(instances, volumes, interfaces, size, order=1,
                  min_quality=0.05, by_name=None, label=None):
    """The Bodies for every instance of ONE repeated description: one mesh,
    moved to each place (stage 6b, M3c; Gate's C5 and C16).

    Nine instances of a tube are nine bodies with nine names, nine records and
    nine answers - and ONE mesh. The description is built and filled once, in
    its own frame; then, inside that same gmsh session, each instance's
    placement is applied by gmsh's own affine transform, the moved nodes are
    read into that instance's Body, and the transform is undone before the
    next. Nothing of ours moves a node (Addendum 4), and the undo is measured:
    nine apply-and-undo pairs drift 1e-16 m.

    So every instance has the same mesh under its own rigid motion - the same
    node count, the same worst element, the same volume, the same
    `mesh_deficit` - which is what makes it honest to publish one deficit per
    instance rather than one for the description.

    Each instance is still asked, on its own, whether it touches a body no
    stated interface names: they stand in different places and a rule cannot
    know what it was placed next to.

    `label` is the description's own name, which says what is found once for
    all of them - a part file changed since its faces were named, say - on the
    first instance's body, once. Each body has its own record: the areas of
    its named faces (a rigid motion keeps them) and its own worst element.
    """
    import copy
    import g4cad
    import numpy
    from scipy.spatial.transform import Rotation
    instances = list(instances)
    if not instances:
        raise MeshError("a repeated body placed nowhere")
    volumes = list(volumes)
    by_name = by_name or {v.get("name"): v for v in volumes}

    places = []
    for volume in instances:
        name = str(volume.get("name"))
        _refuse_shared_when_placed(
            name, _refuse_touching_unstated(volume, volumes, interfaces, by_name),
            "is one of the bodies a rule places, meshed once for all of them")
        try:
            places.append(g4cad.placement(volume, by_name, name))
        except g4cad.CadError as error:
            raise MeshError(str(error)) from None

    first = Body.from_volume(with_interfaces(instances[0], interfaces))
    if label:
        first.name = str(label)
    gmsh = _gmsh()
    if size <= 0:
        raise MeshError(f"{first.name}: a mesh size must be positive")
    if int(order) != 1:
        raise MeshError(f"{first.name}: only linear tetrahedra are written.")
    made = []
    g4cad.start_gmsh(gmsh)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add(first.name)
        solid = first._build(gmsh)
        gmsh.model.occ.synchronize()
        named = (first._name_part(gmsh, solid) if first.shape == "cad"
                 else first._name_faces(gmsh))
        for face, found in named.items():
            group = gmsh.model.addPhysicalGroup(2, _tags(found))
            gmsh.model.setPhysicalName(2, group, face)
        group = gmsh.model.addPhysicalGroup(3, [solid])
        gmsh.model.setPhysicalName(3, group, "body")
        gmsh.option.setNumber("Mesh.MeshSizeMax", size)
        gmsh.option.setNumber("Mesh.MeshSizeMin", size / 4.0)
        gmsh.option.setNumber("Mesh.ElementOrder", 1)
        _filled(gmsh, [first.name] + [str(v.get("name")) for v in instances
                                      if str(v.get("name")) != first.name])  # ONCE
        first._check_quality(gmsh, solid, min_quality)   # a rigid motion keeps it
        for volume, (rotation, origin) in zip(instances, places):
            body = Body.from_volume(with_interfaces(volume, interfaces))
            body.size = float(size)
            moved = not (numpy.array_equal(rotation, numpy.eye(3))
                         and not any(origin))
            if moved:
                gmsh.model.mesh.affineTransform(_rows(rotation, origin))
                body.placed = (rotation, origin)
                body.placed_how = "placed mesh"
                body.placed_said = _said_place(volume, origin)
            body.quality = first.quality
            body.quality_report = copy.deepcopy(first.quality_report)
            body.face_area = dict(first.face_area)
            if not made:
                body.notes.extend(first.notes)
                names = [str(v.get("name")) for v in instances]
                body.notes.append(
                    f"{first.name}: meshed once, and that mesh moved to each of "
                    f"the {len(names)} places its rule gives - "
                    + (", ".join(names) if len(names) <= 3
                       else f"{names[0]}, {names[1]} .. {names[-1]}")
                    + " - by gmsh's own affine transform.")
            body._read(gmsh, named, solid)
            body._place_worst()
            made.append(body)
            if moved:
                # undone by SciPy's own inverse of the turn (Gate's G5(3) and
                # C18): R^T and -R^T t differ from it by 5.6e-16 at most
                inverse = Rotation.from_matrix(numpy.asarray(rotation,
                                                             dtype=float)).inv()
                gmsh.model.mesh.affineTransform(_rows(
                    inverse.as_matrix(),
                    -inverse.apply(numpy.asarray(origin, dtype=float))))
    finally:
        gmsh.finalize()
    return made


def _rows(rotation, origin):
    """gmsh's affine transform as the twelve numbers it takes."""
    rows = []
    for i in range(3):
        rows += [float(rotation[i][j]) for j in range(3)]
        rows.append(float(origin[i]))
    return rows


def with_interfaces(volume, interfaces):
    """
    The body with every face it shares named on it, under the interface's name.

    An interface is stated once, in the geometry, and a body's own record does
    not hold it. A body meshed alone still has that face: named here, it can be
    held when its neighbour is not solved with it, it is said to be insulated
    when it is not, and its triangles can be given as a mesh of the interface
    (`Body.face_mesh`). A body that shares nothing comes back as it was given.
    """
    shared = interfaces_of(volume.get("name"), interfaces)
    if not shared:
        return volume
    stated = dict((volume.get("params") or {}).get("faces") or {})
    both = sorted(set(stated) & set(shared))
    if both:
        raise MeshError(
            f"{volume.get('name')}: {', '.join(both)} is the name of a face it "
            f"shares with another body and of a face named on it. One name is "
            f"one face: rename one.")
    return dict(volume, params=dict(volume.get("params") or {},
                                    faces={**stated, **shared}))


def mesh_together(volumes, interfaces, size, min_quality=0.05, by_name=None):
    """
    {body name: Body} for CAD parts that touch, meshed as ONE conformal mesh.

    Roadmap stage 6: several bodies that touch. OpenCASCADE's fragment makes
    the face two solids share one face that both own (`g4cad.bring_in` does it
    for any file of several solids), so gmsh meshes it once and the nodes on it
    belong to both bodies' tetrahedra - the mesh is conformal by construction,
    and nothing here matches nodes by where they are. Each body comes back a
    `Body` of its own - its nodes, its elements, the faces somebody named on
    it, and every interface it has under that interface's one name - with
    `mesher_tags` saying which of gmsh's nodes each of its nodes is, which is
    how `joined` puts them back together.

    Stage 6b: the parts may come from separate files, each placed where its
    pos and rotation say (`g4cad.placement`, by_name for the mother chain) and
    then fragmented with the others (`_mesh_placed`). The solids of one file
    move together - one placement for all of them - since the file's own
    fragment, which their names were given on, is where the file puts them.
    """
    import g4cad
    gmsh = _gmsh()
    volumes = list(volumes)
    if len(volumes) < 2:
        raise MeshError("meshing bodies together takes at least two")
    files = {(str((v.get("params") or {}).get("file")),
              (v.get("params") or {}).get("digest")) for v in volumes}
    if any(v.get("shape") != "cad" for v in volumes):
        raise MeshError(
            f"{', '.join(str(v.get('name')) for v in volumes)}: bodies are "
            f"meshed as one where they are CAD parts, whose fragment makes the "
            f"face between them one face. The app's own shapes are each "
            f"meshed alone.")
    if size <= 0:
        raise MeshError("a mesh size must be positive")
    one_solid_each = not any((v.get("params") or {}).get("solid")
                             for v in volumes)
    if one_solid_each:
        # Parts that are one solid each, each placed where it stands: from
        # separate files, or one file placed more than once - the instances a
        # repeat places, which touch each other where the rule puts them
        # (stage 6b, M3c, Gate's C14). Either way each is brought in by itself
        # and they are fragmented where they stand.
        return _mesh_placed(volumes, interfaces, size, min_quality, by_name)
    if len(files) > 1:
        raise MeshError(
            f"{', '.join(str(v.get('name')) for v in volumes)}: solids of "
            f"one file meshed with parts of another are not built yet. "
            f"Mesh a file's solids together, or parts that are one solid "
            f"each.")
    if any(not (v.get("params") or {}).get("solid") for v in volumes):
        raise MeshError(
            f"{', '.join(str(v.get('name')) for v in volumes)}: bodies are "
            f"meshed as one where they are solids of one CAD file, or parts "
            f"placed so that they touch - not one file's one solid twice.")
    try:
        places = [g4cad.placement(v, by_name, str(v.get("name"))) for v in volumes]
    except g4cad.CadError as error:
        raise MeshError(str(error)) from None
    if any((r != places[0][0]).any() or o != places[0][1] for r, o in places[1:]):
        raise MeshError(
            f"{', '.join(str(v.get('name')) for v in volumes)}: they are solids "
            f"of one file, fragmented where the file puts them, and so placed "
            f"together - give them one pos and one rotation, or import them "
            f"as separate files and place each.")
    rotation, origin = places[0]
    moved = bool(any(origin)) or bool((rotation != _identity()).any())
    bodies = {}
    g4cad.start_gmsh(gmsh)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("together")
        whole = dict(volumes[0]["params"])
        whole.pop("solid", None)
        label = " and ".join(str(v.get("name")) for v in volumes)
        try:
            solids = g4cad.bring_in(gmsh, whole, label)
            chosen = {v["name"]: g4cad.picked(gmsh, solids, v["params"]["solid"],
                                              v["name"]) for v in volumes}
        except g4cad.CadError as error:
            raise MeshError(str(error)) from None
        others = [(3, tag) for tag in solids if tag not in chosen.values()]
        if others:
            gmsh.model.occ.remove(others, recursive=True)
            gmsh.model.occ.synchronize()
        named = {}
        # Inside the union only where both sides are here. A face shared with
        # a body that is left out of this group is on the outside of the mesh:
        # still named, so it can be held, and not something `crossing` can be
        # asked of (stage 6, fourth review, L2a - two of a chain's three).
        here = {str(v.get("name")) for v in volumes}
        inside = {str(entry.get("name")) for entry in interfaces or ()
                  if len(entry.get("between") or ()) == 2
                  and set(map(str, entry.get("between"))) <= here}
        for volume in volumes:
            body = Body.from_volume(volume)
            body.alone = False
            stated = dict(body.params.get("faces") or {})
            shared = interfaces_of(body.name, interfaces)
            both = sorted(set(stated) & set(shared))
            if both:
                raise MeshError(
                    f"{body.name}: {', '.join(both)} is the name of a face it "
                    f"shares with another body and of a face named on it. One "
                    f"name is one face: rename one.")
            body.params = dict(body.params, faces={**stated, **shared})
            named[body.name] = body._name_part(gmsh, chosen[body.name])
            body.params = dict(body.params, faces=stated)
            body.shared_names = tuple(sorted(n for n in shared if n in inside))
            bodies[body.name] = body
        if moved:
            # Named where the file puts them, then placed together: tags - and
            # so every name - survive the move (stage 6b, measured).
            try:
                g4cad.place(gmsh, [(3, tag) for tag in chosen.values()],
                            rotation, origin, label)
            except g4cad.CadError as error:
                raise MeshError(str(error)) from None
            for volume in volumes:
                body = bodies[volume["name"]]
                body.placed_how = "meshed with " + ", ".join(
                    sorted(str(v.get("name")) for v in volumes if v is not volume))
                body.placed_said = _said_place(volume, origin)
        gmsh.option.setNumber("Mesh.MeshSizeMax", size)
        gmsh.option.setNumber("Mesh.MeshSizeMin", size / 4.0)
        gmsh.option.setNumber("Mesh.ElementOrder", 1)
        _filled(gmsh, sorted(bodies))
        for name, body in bodies.items():
            body.size = float(size)
            body._check_quality(gmsh, chosen[name], min_quality)
            body._read(gmsh, named[name], chosen[name])
            body._place_worst()
    finally:
        gmsh.finalize()
    return bodies


def _identity():
    import numpy
    return numpy.eye(3)


def _mesh_placed(volumes, interfaces, size, min_quality, by_name):
    """
    `mesh_together` for parts of separate files (stage 6b, milestone 3b).

    Each part is brought in by itself and its names found on it alone, in its
    own frame - which is also where its record is checked against its file.
    Then it is placed (`g4cad.place`: OpenCASCADE turns it, then moves it),
    and every named face's signature is taken as OpenCASCADE gives it placed.
    All of them are fragmented together, the named faces passed in beside the
    solids so the fragment's out-map says what each became; each name is found
    again by `g4cad.after_fragment`, and each stated interface by its
    signature, among the faces its bodies now share. A part that overlaps
    another, rather than touching it, comes back from the fragment as more
    than one solid, and is refused by name.
    """
    import g4cad
    gmsh = _gmsh()
    here = {str(v.get("name")) for v in volumes}
    inside = {str(entry.get("name")) for entry in interfaces or ()
              if len(entry.get("between") or ()) == 2
              and set(map(str, entry.get("between"))) <= here}
    order, bodies, solids, placed, shared_of, inputs = [], {}, {}, {}, {}, []
    g4cad.start_gmsh(gmsh)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("placed")
        for volume in volumes:
            body = Body.from_volume(volume)
            body.alone = False
            stated = dict(body.params.get("faces") or {})
            shared = interfaces_of(body.name, interfaces)
            both = sorted(set(stated) & set(shared))
            if both:
                raise MeshError(
                    f"{body.name}: {', '.join(both)} is the name of a face it "
                    f"shares with another body and of a face named on it. One "
                    f"name is one face: rename one.")
            solid = body._bring_in(gmsh)
            own = body._name_part(gmsh, solid)
            try:
                rotation, origin = g4cad.placement(volume, by_name, body.name)
                g4cad.place(gmsh, [(3, solid)], rotation, origin, body.name)
            except g4cad.CadError as error:
                raise MeshError(str(error)) from None
            placed[body.name] = {name: [g4cad.signature(gmsh, tag) for tag in tags]
                                 for name, tags in own.items()}
            body.placed_how = "meshed with " + ", ".join(
                sorted(str(v.get("name")) for v in volumes if v is not volume))
            body.placed_said = _said_place(volume, origin)
            inputs += [(body.name, name, index, tag)
                       for name, tags in sorted(own.items())
                       for index, tag in enumerate(tags)]
            body.shared_names = tuple(sorted(n for n in shared if n in inside))
            order.append(body.name)
            bodies[body.name], solids[body.name] = body, solid
            shared_of[body.name] = shared
        _made, lineage_of = gmsh.model.occ.fragment(
            [(3, solids[name]) for name in order]
            + [(2, tag) for _b, _n, _i, tag in inputs], [])
        gmsh.model.occ.synchronize()
        after = {}
        for index, name in enumerate(order):
            pieces = [tag for dim, tag in lineage_of[index] if dim == 3]
            if len(pieces) != 1:
                raise MeshError(
                    f"{name}: where it is placed it overlaps another body - the "
                    f"fragment makes {len(pieces)} solids of it. Bodies meshed "
                    f"as one touch; they do not share volume.")
            same = [other for other, tag in after.items() if tag == pieces[0]]
            if same:
                # Two bodies standing in exactly one place fragment into ONE
                # solid, one piece each - which the count above cannot see.
                raise MeshError(
                    f"{name}: where it is placed it fills the very space "
                    f"{same[0]} fills - the fragment makes one solid of the "
                    f"two. Bodies meshed as one touch; they do not share "
                    f"volume.")
            after[name] = pieces[0]
        lineage = {}
        for index, (name, face, which, _tag) in enumerate(inputs):
            lineage.setdefault(name, {})[(face, which)] = [
                tag for dim, tag in lineage_of[len(order) + index] if dim == 2]
        owners = {tag: name for name, tag in after.items()}
        named = {}
        for name in order:
            body = bodies[name]
            try:
                kept, said = g4cad.after_fragment(
                    gmsh, after[name], placed[name], lineage.get(name, {}),
                    owners, name)
                faces = g4cad.named_faces(gmsh, after[name], shared_of[name],
                                          name) if shared_of[name] else {}
            except g4cad.CadError as error:
                raise MeshError(str(error)) from None
            body.notes.extend(said)
            named[name] = {**kept, **faces}
            body.face_area = {face: math.fsum(float(gmsh.model.occ.getMass(2, tag))
                                              for tag in tags)
                              for face, tags in named[name].items()}
        gmsh.option.setNumber("Mesh.MeshSizeMax", size)
        gmsh.option.setNumber("Mesh.MeshSizeMin", size / 4.0)
        gmsh.option.setNumber("Mesh.ElementOrder", 1)
        _filled(gmsh, order)
        for name in order:
            body = bodies[name]
            body.size = float(size)
            body._check_quality(gmsh, after[name], min_quality)
            body._read(gmsh, named[name], after[name])
            body._place_worst()
    finally:
        gmsh.finalize()
    return bodies


def joined(bodies):
    """
    One body out of several that were meshed together, for one solve.

    Its nodes are gmsh's, each once - a node two bodies share is one node - and
    its elements are all of theirs, in the bodies' order, with `element_sets`
    saying whose are whose. Two bodies may both have a `hot`, so a body's own
    face has a key of the union's - `key_of[(body, face)]`, which reads
    `<body>:<face>` - and the face two bodies share keeps its one name
    (`shared`) and is inside the union, where nothing can be held on it.

    A face is shared because the geometry stated an interface, which
    `mesh_together` put on the body as `shared_names` - never because two
    bodies happened to call a face of their own the same thing, which made one
    body's `outside` vanish into the other's, and never because its key has no
    colon in it, which a colon in anybody's word undid (stage 6, third review,
    K1 and K2). A key is looked up in `key_of` and never taken apart; where
    two would read the same - `Lower`'s `a:b` and `Lower:a`'s `b` - the later
    one is numbered.
    """
    union = Body(" + ".join(bodies), "union", {}, 1.0)
    union.key_of, union.shared = {}, []
    for body in bodies.values():
        for face in getattr(body, "shared_names", ()):
            if face not in union.shared:
                union.shared.append(face)
    number = {}
    for body in bodies.values():
        for node in sorted(body.nodes):
            tag = body.mesher_tags.get(node, node)
            if tag not in number:
                number[tag] = len(number) + 1
                union.nodes[number[tag]] = body.nodes[node]
    seen, count = {}, 0
    for name, body in bodies.items():
        local = {node: number[body.mesher_tags.get(node, node)]
                 for node in body.nodes}
        ids = []
        for _ident, connectivity in body.elements:
            count += 1
            union.elements.append((count, [local[n] for n in connectivity]))
            ids.append(count)
        union.element_sets[name] = ids
        for face, nodes in body.face_nodes.items():
            if face in getattr(body, "shared_names", ()):
                key = face
                if key in seen:
                    continue            # the other side's, already here
            else:
                key, again = f"{name}:{face}", 1
                while key in seen or key in union.shared:
                    again += 1
                    key = f"{name}:{face} ({again})"
                union.key_of[(name, face)] = key
            seen[key] = True
            union.face_nodes[key] = sorted({local[n] for n in nodes})
            union.face_facets[key] = [tuple(local[n] for n in facet)
                                      for facet in body.face_facets.get(face, ())]
            union.face_area[key] = body.face_area.get(face)
        union.volume_m3 += body.volume_m3
    # Which of the union's nodes each of gmsh's is: how a body's own node
    # finds its value in an answer on the union.
    union.number_of = number
    return union


# How a point's position along each supported direction is measured. The
# Cartesian ones are signed: folding a body onto |x| maps its two halves onto
# the same coordinate, which averages an asymmetric gradient away and leaves
# a flat profile that looks entirely plausible. `r` is the cylindrical radius
# about the z axis and `radius` the spherical one about the origin - the same
# word for both would silently give a sphere a cylinder's binning.
AXES = ("x", "y", "z", "r", "radius")


def to_field(body, field, axis="r", cells=12, kind="local"):
    """A meshed field reduced onto cells along one direction of the body.

    A tetrahedral field is a cloud of nodes; a `Field` is cells along a line.
    Reducing one to the other is a modelling choice and not a conversion, so
    the direction is stated rather than inferred - the same mesh binned along
    `r` and along `z` gives two different, both correct, answers.

    Each cell carries its real measure: the volume of the body between the two
    positions it spans, computed from the elements themselves rather than
    assumed equal. That is what lets the reduction be a genuine volume
    average, and what makes a remap onto another discretisation conserve.

    Elements rather than nodes carry the values, because an element has a
    volume and a node does not. Each tetrahedron contributes its own volume at
    the mean of its corners.
    """
    if axis not in AXES:
        raise MeshError(f"axis must be one of {', '.join(AXES)}, not {axis!r}")
    if cells < 1:
        raise MeshError("a field needs at least one cell")

    def position(point):
        if axis == "r":
            return math.hypot(point[0], point[1])
        if axis == "radius":
            return math.sqrt(point[0] ** 2 + point[1] ** 2 + point[2] ** 2)
        return point["xyz".index(axis)]

    weighted, volumes = [0.0] * cells, [0.0] * cells
    low = min(position(p) for p in body.nodes.values())
    high = max(position(p) for p in body.nodes.values())
    if not high > low:
        raise MeshError(f"{body.name}: the mesh has no extent along {axis}")
    for _ident, connectivity in body.elements:
        corners = [body.nodes[n] for n in connectivity[:4]]
        volume = _tetra_volume(corners)
        if volume <= 0:
            continue
        middle = sum(position(p) for p in corners) / len(corners)
        slot = min(int((middle - low) / (high - low) * cells), cells - 1)
        volumes[slot] += volume
        weighted[slot] += volume * sum(field[n] for n in connectivity[:4]) / 4.0
    empty = [i for i, v in enumerate(volumes) if v <= 0]
    if empty:
        raise MeshError(
            f"{body.name}: {len(empty)} of {cells} cells along {axis} caught no "
            f"element. Ask for fewer cells, or a finer mesh: a cell with "
            f"nothing in it has no value and no measure, and inventing either "
            f"would put a number where the mesh has none.")
    from g4engine import Field
    edges = [i / cells for i in range(cells + 1)]
    values = [w / v for w, v in zip(weighted, volumes)]
    if kind == "total":
        values = [w / v * vol for w, v, vol in zip(weighted, volumes, volumes)]
    return Field(edges, values, kind, measures=volumes, axis=axis,
                 body=body.name)


def _tetra_volume(corners):
    (ax, ay, az), (bx, by, bz), (cx, cy, cz), (dx, dy, dz) = corners
    return abs((bx - ax) * ((cy - ay) * (dz - az) - (cz - az) * (dy - ay))
               - (by - ay) * ((cx - ax) * (dz - az) - (cz - az) * (dx - ax))
               + (bz - az) * ((cx - ax) * (dy - ay) - (cy - ay) * (dx - ax))) / 6.0


def read_field(dat_text, nodes):
    """Nodal temperatures out of a CalculiX .dat, as {node id: kelvin}."""
    field, reading = {}, False
    for line in dat_text.splitlines():
        if re.search(r"temperatures.*for set", line, re.I):
            reading = True
            continue
        parts = line.split()
        if not parts:
            continue
        if reading and re.fullmatch(r"\d+", parts[0]) and len(parts) >= 2:
            field[int(parts[0])] = float(parts[1].replace("D", "E"))
        elif reading and not re.fullmatch(r"\d+", parts[0]):
            reading = False
    missing = set(nodes) - set(field)
    if missing:
        raise MeshError(
            f"CalculiX reported no temperature for {len(missing)} of "
            f"{len(nodes)} nodes. A partial field cannot be reduced or "
            f"compared, so it is refused rather than averaged over what "
            f"happens to be there.")
    return field


def read_reactions(dat_text):
    """
    Heat each held node gave up to its boundary, as {node id: W}.

    From `*NODE PRINT ... RFL`, which CalculiX headlines "heat generation".
    What it reports is what conduction brought to the node: a load placed on a
    held node itself leaves through the boundary without appearing here. A
    node on two held faces is printed twice with the same value and kept once.
    """
    reactions, reading = {}, False
    for line in dat_text.splitlines():
        if re.search(r"heat generation.*for set", line, re.I):
            reading = True
            continue
        parts = line.split()
        if not parts:
            continue
        if reading and re.fullmatch(r"\d+", parts[0]) and len(parts) >= 2:
            reactions[int(parts[0])] = float(parts[1].replace("D", "E"))
        elif reading:
            reading = False
    return reactions


def write_vtk(body, field, path, name="temperature"):
    """The mesh and its nodal values, as a legacy ASCII VTK file.

    The reduced profile a solve answers with is a summary, and a summary is
    what the coupling needs. It is not the whole of what was computed: a
    temperature at every node of the mesh is, and reducing it to eight cells
    along one direction and then discarding the rest leaves the run unable to
    answer where in the body the peak actually was.

    So the nodal field is written out beside the deck, in the oldest and
    least demanding format that holds an unstructured mesh, readable by
    ParaView and VisIt without a library on this side. A node the solver did
    not report - which happens where a set does not cover the whole body -
    is written as NaN rather than as a plausible zero.
    """
    order = sorted(body.nodes)
    index = {tag: i for i, tag in enumerate(order)}
    tets = [c[:4] for _i, c in body.elements]
    out = ["# vtk DataFile Version 2.0",
           f"{body.name} {name} from CalculiX on a gmsh mesh",
           "ASCII", "DATASET UNSTRUCTURED_GRID",
           f"POINTS {len(order)} double"]
    for tag in order:
        x, y, z = body.nodes[tag]
        out.append(f"{x:.9g} {y:.9g} {z:.9g}")
    out.append(f"CELLS {len(tets)} {5 * len(tets)}")
    for corners in tets:
        out.append("4 " + " ".join(str(index[c]) for c in corners))
    out.append(f"CELL_TYPES {len(tets)}")
    out.extend(["10"] * len(tets))          # 10 is VTK_TETRA
    out.append(f"POINT_DATA {len(order)}")
    out.append(f"SCALARS {name} double 1")
    out.append("LOOKUP_TABLE default")
    for tag in order:
        value = field.get(tag)
        out.append("nan" if value is None else f"{float(value):.9g}")
    path = pathlib.Path(path)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return path
