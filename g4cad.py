"""
g4cad.py - a part from a CAD file, and names on its faces that outlive a mesh.

Roadmap stage 6. `g4volmesh` meshes a box, a tube or a sphere, because those
are what the geometry can describe exactly, and names their faces from where
they are. A real part is none of those: it arrives as a STEP or BREP file, its
surfaces have no names the mesher can be asked for, and the numbers gmsh gives
them - its tags - follow the order operations happened in, so they move when
the part is edited and mean nothing to the person who drew it.

So a name on a part is kept by what the face *is*, as OpenCASCADE reports it:

    {"type": "Plane", "area": 2.01e-4, "centre": [0.045, 0.02, 0.022],
     "box": [...]}

(the box is OpenCASCADE's own, of the face's surface, not of any triangulation
of it: with gmsh's `Geometry.OCCBoundsUseStl` on it moves by 1.3e-6 of the
part's size, over the tolerance below. Nothing here sets that option, and it
does not outlive a gmsh session - the first review of stage 6 measured both.)

in metres, in the part's own frame. A name is a set of such faces - a fillet
is several patches and one boundary condition - and every time the part is
opened each stored face must be found again, once, among the faces of the
body's own solid. Measured before this was written (roadmap, stage 6): a
signature survives a STEP or BREP round trip to 7e-15 of the part's size, and
the nearest *other* face of the test part sits 0.13 away, so the tolerance
below has five orders of margin on one side and eight on the other. An edit
elsewhere in the part renumbers the tags and moves no name. An edit *of a named
face* - a hole put through it moves its area and its centre - is a different
face, and the name is refused, saying what was named and what is nearest now.
That is the safe side, and it has a cost: the person names it again.

Names exist before any mesh. They become gmsh physical groups, the mesh's face
sets follow them, and re-meshing at another size cannot move one.

Who computes it: OpenCASCADE, through gmsh - the import, the unit conversion,
every face's type, area, centre and bounding box, and the solid's volume.
Nothing here evaluates geometry; this module calls, compares and records.

**Units.** A STEP file declares its length unit and OpenCASCADE converts on
import - to whatever `Geometry.OCCTargetUnit` was last set to *in this
process*: the setting outlives a gmsh session (measured). So it is set to
metres before every import here and never left to a default. A BREP file has no
unit, so the record states one, and it is applied by OpenCASCADE's own STEP
translator rather than by scaling the shape (`_restated` says why). Either way the
record keeps the part's bounding box in metres as OpenCASCADE reported it,
which is what a person checks a unit against - a part a thousand times too
large is a number on the import page, not a surprise in a result.

**The file.** A study refers to its part by path and by the SHA-256 of its
bytes. The part is referenced where it is, never copied: a second copy is the
one that goes stale. A study saved beside its part, or above it, writes the
path relative to itself, so the two move together (`written`); reading the
study turns it back into the file it means, against the study's own folder and
no other (`resolved`) - so in memory a part's path is always absolute, and two
studies that each keep a `bracket.step` beside them cannot find each other's.
The digest is the identity: a file that differs is a changed part, its names
are matched again, the ones that still fit are kept and the change is said; a
file that is not there is named, with where it was looked for.

**A body made of others.** A `cad` body may be a recipe where another is a
file: `"boolean": {"op": "cut", "of": <body>, "with": [<body>, ...]}`, each
operand one of the app's own shapes or a CAD part, described as the geometry
describes a body and placed where its `pos` says. OpenCASCADE cuts, fuses or
intersects them (`cut`, `fuse`, `common`), and the result is a part like any
other: faces named on it, kept by what they are. Its `digest` is of the recipe
- with each operand's file as that file's own digest - so a changed operand is
a changed part. The recipe holds its operands whole and refers to no other
body by name: a body it was made from can be edited or removed afterwards
without this one quietly becoming something else.

**A drawn profile.** A `cad` body may also be a profile drawn in its own XY
plane, in metres, pulled along its own +z or turned about an axis in that
plane: `"profile": {"outline": [curves], "holes": [[curves], ...],
"pull": {"length": m}}` or `"turn": {"axis": {"point": [x, y], "direction":
[dx, dy]}, "angle": degrees}`, a curve `{"line": [p, q]}`, `{"arc": [p,
centre, q]}` (the arc under 180 degrees from p to q) or `{"circle": [centre,
r]}` (alone in its loop). Placed by its `pos` and rotation as any part. What
OpenCASCADE would make of a profile that crosses or touches itself is not
asked of it: a loop not joined end to start, a curve of no length, an arc of
180 degrees, a turn across its axis or onto it at a point is refused by name
first; then the profile's curves are fragmented against each other and its
outline cut by its holes, in a model of their own, and anything that splits,
merges or loses area is refused; then the one solid made is held to the
closed form of the profile (line and arc integrals; Pappus for a turn).
Every loop is wound counter-clockwise by the door, holes as the outline: a
hole wound the other way is added by OpenCASCADE, not cut. Its `digest` is
of the profile, as a recipe's is.

**Rounded or bevelled edges.** A `cad` body may also be chosen edges of one
body rounded or bevelled: `"edges": {"op": "round" | "bevel", "of":
<operand>, "which": [edge signatures], "size": m}`, `of` one operand as a
boolean's are, placed by its own pos and rotation; the signatures, {type,
length, centre, box}, are in that frame and found as a face's are (one rule,
`apart` by the measure's key), each exactly once. A seam, a pole and an edge
whose faces meet smoothly are refused by name before OpenCASCADE is asked;
outer and inner edges are told apart by a measured test and not mixed; and
the made solid must lie inside `of` (outer edges) or hold it (inner),
asked of copies in a model of their own. Placed by its own `pos` and
rotation as any part; its `digest` is of the recipe, `of`'s files digested.

gmsh is imported only when a part is actually opened, as in `g4volmesh`.
"""

import hashlib
import json
import math
import os

import g4placement

SHAPES = ("cad",)
READABLE = (".step", ".stp", ".brep", ".brp")
UNITLESS = (".brep", ".brp")
UNIT_M = {"mm": 1e-3, "cm": 1e-2, "m": 1.0}

# How far a face may sit from its stored signature and still be that face, as
# a fraction of the part's bounding-box diagonal (areas against its square).
MATCH_TOLERANCE = 1e-9

# The names `g4volmesh` gives the faces of a box, a tube and a sphere. Which of
# those meet is known from the names alone, and is asked of names alone - so a
# part's face called `x-` would be judged as a box's. A part's names stay out
# of that set, and `faces_meet` stays truthful: for a part it says it cannot
# tell, and the mesh settles it.
RESERVED = ("x-", "x+", "y-", "y+", "z-", "z+",
            "inner", "outer", "side", "surface")


class CadError(Exception):
    """A part that cannot be found, read, or matched to the names it carries."""


def _gmsh():
    try:
        import gmsh
    except ImportError as error:
        raise CadError(
            "opening a CAD part needs gmsh, whose OpenCASCADE kernel reads it, "
            "and gmsh is not installed in this interpreter. `pip install gmsh` "
            "brings its own binaries; see ENGINE_INTEGRATIONS.md.") from error
    return gmsh


def start_gmsh(gmsh):
    """gmsh.initialize, with this process's PATH put back after it.

    On Windows gmsh.initialize replaces the process's own PATH by a string it
    made at its first call - that PATH's first 259 characters and a folder -
    and does so again at every later call, os.environ untouched (core finding
    F-4, gmsh 4.15.2). A child started without env= and a program named bare
    are found through the cut one. Setting os.environ's current PATH to itself
    writes it back; a PATH saved earlier could undo one the app has set since.
    Every gmsh.initialize of the app goes through here.
    """
    try:
        gmsh.initialize()
    finally:
        if "PATH" in os.environ:
            os.environ["PATH"] = os.environ["PATH"]


# -- the file ------------------------------------------------------------------

_DIGESTS = {}          # (path, size, mtime) -> sha256, so a run hashes it once


def digest(path):
    """SHA-256 of the file's bytes: which part this is, whatever it is called."""
    stat = os.stat(path)
    key = (os.path.abspath(path), stat.st_size, stat.st_mtime_ns)
    if key not in _DIGESTS:
        with open(path, "rb") as handle:
            _DIGESTS[key] = hashlib.sha256(handle.read()).hexdigest()
    return _DIGESTS[key]


def locate(params, label="the part"):
    """The part's file on this machine, or CadError saying where it was sought."""
    written = str(params.get("file") or "")
    if not written:
        raise CadError(f"{label}: the record names no file")
    if not os.path.isabs(written):
        # Not tried against the working directory: whether a study finds its
        # part must not depend on where the process was started from.
        raise CadError(
            f"{label}: its part file is written as {written!r}, relative, and "
            f"nothing has said relative to what. A path in a study means "
            f"beside that study: read the file with Study.load or "
            f"SystemSpec.load, which resolve it, or state the whole path.")
    place = os.path.normpath(written)
    if not os.path.isfile(place):
        raise CadError(
            f"{label}: its part file is not at {place}. A study refers to its "
            f"part where it is and does not carry a copy, so move the part "
            f"with the study, put it back, or import it again.")
    return place


def written_path(path, folder):
    """How a study saved in `folder` writes this part's path.

    Relative where the two plainly belong to one project: the part in the
    study's folder or anywhere below it, or in a folder beside the study's -
    one step up and at most one down, which is `../parts/bracket.step` beside
    `studies/`. Then the project moves as one, and a study that stated such a
    path still states it after being opened and saved. As it stands otherwise.
    The first rule here counted only the steps up, so a study in
    `Documents/studies` wrote a part in `Downloads` as `../../Downloads/x.step`
    and one at `C:/work` wrote every part on the drive relative (stage 6,
    second review, H7): a part in somebody's downloads is not part of the
    project, and a climb to it breaks on the first move where the whole path
    would not. Forward slashes, so a file written on one system reads on
    another.
    """
    path = os.path.abspath(path)
    try:
        relative = os.path.relpath(path, os.path.abspath(folder))
    except ValueError:              # another drive
        return path.replace("\\", "/")
    parts = relative.replace("\\", "/").split("/")
    up = sum(1 for part in parts if part == "..")
    if up > 1 or (up == 1 and len(parts) - up > 2):
        return path.replace("\\", "/")
    return "/".join(parts)


def _parts_of(model):
    """The `cad` volumes of a model as a study file holds it."""
    geometry = (model or {}).get("geometry") or {}
    return [volume for volume in g4placement.described(geometry)
            if isinstance(volume, dict) and volume.get("shape") in SHAPES
            and isinstance(volume.get("params"), dict)]


def resolved(model, folder):
    """Turn each part's path into the file it means, in place. Returns `model`.

    Called where a study or a model is read from `folder`: a path written
    relative is relative to the file that holds it, and to nothing else.
    """
    for volume in _parts_of(model):
        for params in files_of(volume["params"]):
            file = str(params.get("file") or "")
            if file and not os.path.isabs(file):
                params["file"] = os.path.normpath(os.path.join(
                    os.path.abspath(folder), file)).replace("\\", "/")
    return model


def written(model, folder):
    """A copy of `model` as a file saved in `folder` holds it.

    Only the parts' volumes are copied; the live model keeps its absolute
    paths, since it may be saved somewhere else next.
    """
    if not _parts_of(model):
        return model
    out = dict(model)
    out["geometry"] = dict(model["geometry"])
    out["geometry"]["volumes"] = volumes = []
    for volume in g4placement.described(model["geometry"]):
        if volume in _parts_of(model):
            # Copied all the way down where a recipe has operands with files
            # of their own, so the live model keeps its whole paths.
            volume = json.loads(json.dumps(volume))
            for params in files_of(volume["params"]):
                params["file"] = written_path(str(params["file"]), folder)
        volumes.append(volume)
    return out


OPERATIONS = ("cut", "fuse", "common")
RECIPES = ("file", "boolean", "profile", "edges")


def recipe_kind(params, label="the part"):
    """Which part a `cad` body's params describe: "file", "boolean" (a body
    made of others), "profile" (a drawn profile, pulled or turned) or "edges"
    (chosen edges of one body rounded or bevelled). One that holds two of them
    is refused by name; one that holds none is a file's, which `locate`
    refuses for naming none."""
    held = [key for key in RECIPES if params.get(key)]
    if len(held) > 1:
        raise CadError(
            f"{label}: its record holds {' and '.join(repr(k) for k in held)}. "
            f"A part is one of a file, a body made of others, a drawn "
            f"profile or a body whose edges are rounded or bevelled: keep the "
            f"one it is.")
    return held[0] if held else "file"


def _operands(recipe):
    return [recipe.get("of")] + list(recipe.get("with") or [])


def files_of(params):
    """Every params dict, this one and any operand's, that names a file."""
    found = [params] if params.get("file") else []
    for key in ("boolean", "edges"):    # an edges body's `of` as an operand
        recipe = params.get(key)
        for operand in _operands(recipe if isinstance(recipe, dict) else {}):
            if isinstance(operand, dict) \
                    and isinstance(operand.get("params"), dict):
                found += files_of(operand["params"])
    return found


def source_digest(params, label="the part"):
    """Which part this is: its file's digest, or its recipe's.

    A recipe's is the SHA-256 of the recipe as JSON with keys sorted, each
    operand's file replaced by that file's digest - so it does not move when
    the study does, and does when an operand's file changes.
    """
    kind = recipe_kind(params, label)
    if kind == "file":
        return digest(locate(params, label))
    recipe = params[kind]

    def plain(value):
        if isinstance(value, dict):
            out = {key: plain(item) for key, item in sorted(value.items())
                   if key not in ("digest", "faces", "box_m", "volume_m3",
                                  "area_m2", "declared_unit")}
            if value.get("file"):
                out["file"] = digest(locate(value, label))
            return out
        if isinstance(value, (list, tuple)):
            return [plain(item) for item in value]
        return value

    # A boolean's text is what it always was, so no record's digest moves; a
    # profile's and an edges body's are marked as theirs, so no two kinds of
    # recipe share one.
    text = json.dumps(plain(recipe) if kind == "boolean"
                      else {kind: plain(recipe)}, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def changed(params, label="the part"):
    """Whether the part is no longer the one the record describes."""
    return source_digest(params, label) != params.get("digest")


# How far a rotation may be from one before it is not taken as one: R R^T
# against the identity, element by element. SciPy's own rotations sit at 4e-16
# (stage 6b, measured on nine turns); a hand-typed matrix that is not a turn
# misses by orders more.
ROTATION_TOLERANCE = 1e-12


def placement(volume, by_name=None, label=None):
    """
    Where a body is: (R, t) - R a 3 x 3 rotation, t its origin in metres.

    t is the body's `pos` summed up its mother chain, as `g4placement.
    absolute_centre` reads it everywhere else (the preview draws it there,
    find_interfaces looks there). R is its stated `rotation`,
    {"axis": [x, y, z], "angle": degrees}, turned into a matrix by SciPy
    (`Rotation.from_rotvec`, which also makes the axis a unit one); none stated
    is no turn, and an angle of 0 is a stated zero, kept. A turn about no axis
    is refused by name, and so is a turned mother: nothing here composes one
    body's turn into another's place.

    An INSTANCE of a repeated body carries a second turn, `instance_turn`, the
    one its rule gave it (a ring turns each body with the ring). Both are
    stated on that one body's own frame, so they DO compose, in a written
    order: the body's own turn first, then the rule's - R = R_rule R_body,
    composed by SciPy as two rotations (`rule * body`). `g4placement` hands the
    rule's turn on as stated data and never multiplies anything; the
    composition is made here, where rotations are made, and is held to the
    same orthonormal, det = +1 test as any other rotation.
    """
    import numpy
    by_name = by_name or {}
    name = label or str(volume.get("name") or "the body")
    mother, seen = volume.get("mother"), set()
    while mother in by_name and mother not in seen:
        seen.add(mother)
        # the one reading of a stated turn every other reader asks: a stated
        # zero is no turn, on a mother as on the body (review 8, B4)
        if g4placement.turned(by_name[mother]):
            raise CadError(
                f"{name}: its mother {mother} is turned, and a body inside a "
                f"turned one would have to be turned with it. Nothing here "
                f"composes one body's turn into another's place: turn {name} "
                f"itself, in the World.")
        mother = by_name[mother].get("mother")
    t = tuple(float(c) for c in g4placement.absolute_centre(volume, by_name))
    body = _turn(volume.get("rotation"), name, "a rotation")
    rule = _turn(volume.get("instance_turn"), name,
                 "the turn its repeat gave it")
    if body is None and rule is None:
        return numpy.eye(3), t
    if body is None:
        return rule.as_matrix(), t
    if rule is None:
        return body.as_matrix(), t
    # The rule's turn after the body's own, composed by SciPy as rotations -
    # nothing of ours multiplies them (Gate's C18; the matrices' own product
    # differs by 6.7e-16 at most, measured over 4,900 pairs of turns).
    turned = (rule * body).as_matrix()
    _refuse_unless_a_rotation(turned, name, "its own turn composed with its "
                                            "repeat's")
    return turned, t


def _turn(turn, name, what):
    """The rotation a stated turn means - SciPy's `Rotation` - or None where
    none is stated.

    A turn about no axis is refused by name, and so is anything that is not
    {"axis": [x, y, z], "angle": degrees}.

    A STATED ANGLE OF 0 IS NO TURN, whatever its axis says - the identity, kept
    rather than read as "no turn stated". It is read that way because
    `g4placement.turned` reads it that way, and one stated key must have one
    reading: everything that refuses a turn it cannot honour (the contact
    finder, the Geant4 generator, the OpenMC refusal, the preview) asks
    `turned`, and this makes the matrix. Before, {"angle": 0} with a zero or a
    missing axis was no turn to `turned` and a refusal here, so a body sailed
    past four readers and then failed in the mesher (Reviewer, review 7, A1).
    An axis nobody can read still turns nothing when the angle is 0; it is a
    turn of any other angle that has to say which way it points."""
    import numpy
    from scipy.spatial.transform import Rotation
    reading = g4placement.reading_of(turn)
    if reading == g4placement.NOTHING_STATED:
        return None
    if reading == g4placement.A_STATED_ZERO:
        return Rotation.identity()
    axis = turn.get("axis") if isinstance(turn, dict) else None
    angle = turn.get("angle") if isinstance(turn, dict) else None
    ok = (isinstance(axis, (list, tuple)) and len(axis) == 3
          and all(isinstance(c, (int, float)) and math.isfinite(c) for c in axis)
          and isinstance(angle, (int, float)) and math.isfinite(angle))
    if not ok:
        raise CadError(
            f"{name}: {what} is {{\"axis\": [x, y, z], \"angle\": degrees}}, "
            f"not {turn!r}")
    if not any(axis):
        raise CadError(f"{name}: {what} about the axis [0, 0, 0] turns "
                       f"about nothing. Say which way the axis points.")
    unit = numpy.asarray(axis, dtype=float)
    unit = unit / numpy.linalg.norm(unit)
    return Rotation.from_rotvec(unit * math.radians(angle))


def _refuse_unless_a_rotation(matrix, label, what="its placement"):
    """'' or the refusal of a matrix that is not a rotation, by name.

    The one wording: `place` holds the matrix it is handed to this, and
    `placement` holds the product of a body's own turn with its rule's to the
    same. A second wording for the same fault is a second thing to keep true."""
    import numpy
    off = float(numpy.abs(matrix @ matrix.T - numpy.eye(3)).max())
    determinant = float(numpy.linalg.det(matrix))
    if off <= ROTATION_TOLERANCE and determinant > 0:
        return
    raise CadError(
        f"{label}: {what} is not a rotation - "
        + (f"the determinant is {determinant:.6g}, a mirror image"
           if determinant <= 0 else
           f"R R^T misses the identity by {off:.3g}")
        + ". A body is turned and moved, never reflected or stretched.")


def place(gmsh, dimtags, rotation, origin, label="the body"):
    """
    Put `dimtags` where (rotation, origin) says: OpenCASCADE turns them about
    their own origin, then moves that origin to `origin`, in metres.

    The one placement path: an imported part, an operand of a body made of
    others and a repeated instance all go through here. Only a rotation is
    taken - orthonormal with determinant +1 - and a reflection or any other
    matrix is refused by name: a mirror image of a part is another part. The
    turn OpenCASCADE is given is SciPy's reading of the matrix, as an axis and
    an angle; face and solid tags survive both moves (measured, stage 6b).
    """
    import numpy
    from scipy.spatial.transform import Rotation
    matrix = numpy.asarray(rotation, dtype=float)
    if matrix.shape != (3, 3) or not numpy.all(numpy.isfinite(matrix)):
        raise CadError(f"{label}: a placement's turn is a 3 x 3 matrix, not "
                       f"{rotation!r}")
    _refuse_unless_a_rotation(matrix, label)
    turn = Rotation.from_matrix(matrix).as_rotvec()
    angle = float(numpy.linalg.norm(turn))
    if angle > 0:
        gmsh.model.occ.rotate(dimtags, 0.0, 0.0, 0.0,
                              *(float(c) for c in turn / angle), angle)
    if any(origin):
        gmsh.model.occ.translate(dimtags, *(float(c) for c in origin))
    gmsh.model.occ.synchronize()


def _operand(gmsh, operand, label):
    """One operand of a recipe - a boolean's, or an edges body's `of` - built
    and placed where its own pos and rotation put it: its one solid's tag."""
    import g4volmesh
    name = str(operand.get("name") or "an operand")
    params = operand.get("params") or {}
    if operand.get("shape") in SHAPES:
        tags = bring_in(gmsh, params, f"{label}'s {name}")
    else:
        try:
            tags = [g4volmesh.Body.from_volume(operand)._build(gmsh)]
        except g4volmesh.MeshError as error:
            raise CadError(f"{label}: {error}") from None
    if len(tags) != 1:
        raise CadError(f"{label}: {name} is {len(tags)} solids, and an "
                       f"operand is one")
    # An operand is where its own pos and rotation put it: the recipe holds
    # it whole, with no mother to be placed inside.
    rotation, origin = placement(operand, {}, f"{label}'s {name}")
    place(gmsh, [(3, tags[0])], rotation, origin, f"{label}'s {name}")
    return tags[0]


def _combined(gmsh, recipe, label):
    """The solids a recipe makes, in the current gmsh model."""
    op = recipe.get("op")
    if op not in OPERATIONS or not isinstance(recipe.get("of"), dict) \
            or not recipe.get("with"):
        raise CadError(
            f"{label}: a body made of others says `op`, one of "
            f"{', '.join(OPERATIONS)}, `of` one body and `with` at least one "
            f"more - not {recipe!r}")
    # A recipe places each operand once, where its own pos puts it; one that a
    # rule repeats is refused by the rule's name, as every reader that cannot
    # honour a repeat refuses it (Gate's C3; review 9, D3 - a plate cut by a
    # cell three times over had lost one cell and said nothing)
    repeated = g4placement.refuse_repeated(
        _operands(recipe), "a body made of others",
        "takes each operand once, where its own pos puts it")
    if repeated:
        raise CadError(f"{label}: {repeated}")
    built = [(3, _operand(gmsh, operand, label))
             for operand in _operands(recipe)]
    act = {"cut": gmsh.model.occ.cut, "fuse": gmsh.model.occ.fuse,
           "common": gmsh.model.occ.intersect}[op]
    try:
        made, _lineage = act(built[:1], built[1:])
    except Exception as error:
        raise CadError(f"{label}: OpenCASCADE could not {op} them: "
                       f"{error}") from error
    gmsh.model.occ.synchronize()
    # What this operation made - not every solid in the model, which may hold
    # another body's operands where a recipe is itself an operand.
    solids = sorted(tag for dim, tag in made if dim == 3)
    if len(solids) != 1:
        raise CadError(
            f"{label}: to {op} those leaves {len(solids)} solids, and a body "
            f"is one - "
            + ("nothing is left of it" if not solids else
               "they do not touch, or the cut went right through"))
    return solids


# -- a drawn profile, pulled or turned (door P) --------------------------------

# Lengths a profile is judged by, as a fraction of its size: the diagonal of
# its curves' box. Ends that meet, a line's length, an arc's two radii, a point
# on a turn's axis (GATE_CORE_P_CODE_WORD, R-173).
PROFILE_TOLERANCE = 1e-9
# An arc within this of 180 degrees, in radians, is one OpenCASCADE cannot
# place: which half is not determined (P-0: a slot came out 4.389381 cm3 for
# 8.410619).
HALF_TURN_TOLERANCE = 1e-9
# A curve leaving a turn's axis at a right angle: |cos| of its angle to the
# axis at most this (R-176).
RIGHT_ANGLE_TOLERANCE = 1e-9
# The solid against the profile's closed form, relative (R-178). P-0g: twelve
# bodies agreed to 2.01e-16, sixteen of the Reviewer's to 1.9e-16.
VOLUME_TOLERANCE = 1e-12
PROFILE_KEYS = ("outline", "holes", "pull", "turn")


def _finite(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _xy(value):
    if isinstance(value, (list, tuple)) and len(value) == 2 \
            and all(_finite(v) for v in value):
        return (float(value[0]), float(value[1]))
    return None


def _curve(curve, where):
    """("line", p, q), ("arc", p, centre, q) or ("circle", centre, r)."""
    if isinstance(curve, dict) and len(curve) == 1:
        (kind, value), = curve.items()
        if isinstance(value, (list, tuple)):
            if kind == "line" and len(value) == 2:
                p, q = _xy(value[0]), _xy(value[1])
                if p is not None and q is not None:
                    return ("line", p, q)
            elif kind == "arc" and len(value) == 3:
                p, c, q = (_xy(v) for v in value)
                if None not in (p, c, q):
                    return ("arc", p, c, q)
            elif kind == "circle" and len(value) == 2:
                c = _xy(value[0])
                if c is not None and _finite(value[1]):
                    return ("circle", c, float(value[1]))
    raise CadError(
        f"{where} is {curve!r}. A curve is {{'line': [p, q]}}, {{'arc': [p, "
        f"centre, q]}} or {{'circle': [centre, r]}}, each point [x, y] in "
        f"metres in the body's own XY plane.")


def _sweep(p, c, q):
    """An arc's radius at p, its start angle and its signed sweep, the one
    under 180 degrees from p to q."""
    start = math.atan2(p[1] - c[1], p[0] - c[0])
    end = math.atan2(q[1] - c[1], q[0] - c[0])
    sweep = (end - start + math.pi) % (2 * math.pi) - math.pi
    return math.dist(p, c), start, sweep


def _on_arc(angle, start, sweep):
    """Whether the direction `angle` from the centre lies on the arc."""
    if sweep >= 0:
        return (angle - start) % (2 * math.pi) <= sweep
    return (start - angle) % (2 * math.pi) <= -sweep


def _points_of(curve, directions=()):
    """The curve's ends, and its points farthest along each unit direction
    where they lie on it (a circle's both ways)."""
    if curve[0] == "line":
        return [curve[1], curve[2]]
    if curve[0] == "circle":
        (cx, cy), r = curve[1], curve[2]
        return [(cx + s * r * dx, cy + s * r * dy)
                for dx, dy in directions for s in (1, -1)]
    _kind, p, c, q = curve
    r, start, sweep = _sweep(p, c, q)
    found = [p, q]
    for dx, dy in directions:
        for s in (1, -1):
            angle = math.atan2(s * dy, s * dx)
            if _on_arc(angle, start, sweep):
                found.append((c[0] + r * math.cos(angle),
                              c[1] + r * math.sin(angle)))
    return found


def _ends(curve):
    return (curve[1], curve[-1]) if curve[0] == "line" else (curve[1], curve[3])


def _terms(curve):
    """(area, first moment in x, first moment in y) of one curve by Green's
    theorem, signed as the curve runs: 1/2 closed integral (x dy - y dx),
    integral x dA = 1/2 closed integral x^2 dy, integral y dA = -1/2 closed
    integral y^2 dx. A circle as OpenCASCADE winds it, counter-clockwise."""
    if curve[0] == "line":
        (x0, y0), (x1, y1) = curve[1], curve[2]
        dx, dy = x1 - x0, y1 - y0
        return (0.5 * (x0 * dy - y0 * dx),
                0.5 * dy * (x0 * x0 + x0 * dx + dx * dx / 3.0),
                -0.5 * dx * (y0 * y0 + y0 * dy + dy * dy / 3.0))
    if curve[0] == "circle":
        (cx, cy), r = curve[1], curve[2]
        area = math.pi * r * r
        return area, area * cx, area * cy
    _kind, p, (cx, cy), q = curve
    r, a, sweep = _sweep(p, (cx, cy), q)
    b = a + sweep
    sa, sb, ca, cb = math.sin(a), math.sin(b), math.cos(a), math.cos(b)
    area = 0.5 * (r * r * sweep + r * (cx * (sb - sa) - cy * (cb - ca)))
    cos1, sin1 = sb - sa, -(cb - ca)
    cos2 = 0.5 * sweep + 0.25 * (math.sin(2 * b) - math.sin(2 * a))
    sin2 = 0.5 * sweep - 0.25 * (math.sin(2 * b) - math.sin(2 * a))
    cos3 = (sb - sb ** 3 / 3.0) - (sa - sa ** 3 / 3.0)
    sin3 = (-cb + cb ** 3 / 3.0) - (-ca + ca ** 3 / 3.0)
    mx = 0.5 * r * (cx * cx * cos1 + 2 * cx * r * cos2 + r * r * cos3)
    my = 0.5 * r * (cy * cy * sin1 + 2 * cy * r * sin2 + r * r * sin3)
    return area, mx, my


def _profile(profile, label):
    """The profile read and checked before OpenCASCADE is asked anything
    (R-172, R-173, R-176). Returns its loops [(name, curves, wound)] - wound
    is +1 where the loop runs counter-clockwise as given, -1 where the door
    turns it round - its size, and how it is made: ("pull", length) or
    ("turn", point, unit direction, angle in degrees)."""
    if not isinstance(profile, dict):
        raise CadError(
            f"{label}: a drawn profile is {{'outline': [curves], 'holes': "
            f"[[curves], ...], and 'pull' or 'turn'}}, not {profile!r}")
    stray = sorted(str(k) for k in profile if k not in PROFILE_KEYS)
    if stray:
        raise CadError(f"{label}: a drawn profile holds {', '.join(PROFILE_KEYS)}"
                       f" and nothing else, not {', '.join(stray)}")
    holes = profile.get("holes")
    if holes is None:
        holes = []
    if not isinstance(holes, list):
        raise CadError(f"{label}: its holes are a list of loops, not {holes!r}")
    named = [("its outline", profile.get("outline"))] + \
        [(f"its hole {i}", hole) for i, hole in enumerate(holes, 1)]
    loops = []
    for name, loop in named:
        if not isinstance(loop, list) or not loop:
            raise CadError(f"{label}: {name} is a list of curves in order round "
                           f"the loop, not {loop!r}")
        loops.append((name, [_curve(c, f"{label}: {name}, curve {n}")
                             for n, c in enumerate(loop, 1)]))
    how = [key for key in ("pull", "turn") if key in profile]
    if len(how) != 1:
        raise CadError(f"{label}: a drawn profile is pulled or turned - exactly "
                       f"one of 'pull' and 'turn', not {len(how)}")
    if how[0] == "pull":
        pull = profile["pull"]
        length = pull.get("length") if isinstance(pull, dict) else None
        if not _finite(length) or length <= 0:
            raise CadError(f"{label}: a pull is {{'length': metres}}, more than "
                           f"0, not {pull!r}")
        made = ("pull", float(length))
    else:
        turn = profile["turn"]
        axis = turn.get("axis") if isinstance(turn, dict) else None
        point = _xy(axis.get("point")) if isinstance(axis, dict) else None
        direction = _xy(axis.get("direction")) if isinstance(axis, dict) else None
        angle = turn.get("angle") if isinstance(turn, dict) else None
        if point is None or direction is None or math.hypot(*direction) == 0 \
                or not _finite(angle) or not 0 < angle <= 360:
            raise CadError(
                f"{label}: a turn is {{'axis': {{'point': [x, y], 'direction': "
                f"[dx, dy]}}, 'angle': degrees}}, the direction not zero and "
                f"the angle more than 0 and at most 360, not {turn!r}")
        norm = math.hypot(*direction)
        made = ("turn", point, (direction[0] / norm, direction[1] / norm),
                float(angle))
    # a circle first, so the size is read of a real one
    for name, curves in loops:
        for n, curve in enumerate(curves, 1):
            if curve[0] == "circle" and (curve[2] <= 0 or len(curves) != 1):
                raise CadError(
                    f"{label}: {name}, curve {n} is a circle of radius "
                    f"{curve[2]!r} m "
                    + ("in a loop of its own " if len(curves) == 1 else
                       f"in a loop of {len(curves)} curves ")
                    + "- a circle has a radius more than 0 and is a loop "
                      "alone: draw what it meets as arcs.")
    axes = ((1.0, 0.0), (0.0, 1.0))
    points = [p for _n, curves in loops for c in curves for p in _points_of(c, axes)]
    size = math.dist((min(p[0] for p in points), min(p[1] for p in points)),
                     (max(p[0] for p in points), max(p[1] for p in points)))
    if not size > 0:
        raise CadError(f"{label}: its profile has no extent")
    near = PROFILE_TOLERANCE * size
    for name, curves in loops:
        for n, curve in enumerate(curves, 1):
            where = f"{label}: {name}, curve {n}"
            if curve[0] == "line" and math.dist(curve[1], curve[2]) <= near:
                raise CadError(f"{where} is a line of no length, from "
                               f"{curve[1]} to {curve[2]}: take it out.")
            if curve[0] == "arc":
                _kind, p, c, q = curve
                r, _a, sweep = _sweep(p, c, q)
                if abs(math.dist(q, c) - r) > near:
                    raise CadError(
                        f"{where}: its ends are {r:.9g} and "
                        f"{math.dist(q, c):.9g} m from its centre {c}. An arc's "
                        f"ends are on one circle: move the centre or an end.")
                if r * abs(sweep) <= near:
                    raise CadError(f"{where} is an arc of no length: take it out.")
                if abs(sweep) >= math.pi - HALF_TURN_TOLERANCE:
                    raise CadError(
                        f"{where} is an arc of 180 degrees, and which half of "
                        f"its circle is meant cannot be told from its ends and "
                        f"centre: draw it as two arcs.")
        if curves[0][0] != "circle":
            for n, curve in enumerate(curves, 1):
                after = curves[n % len(curves)]
                if math.dist(_ends(curve)[1], _ends(after)[0]) > near:
                    raise CadError(
                        f"{label}: {name}, curve {n} ends at {_ends(curve)[1]} "
                        f"and curve {n % len(curves) + 1} begins at "
                        f"{_ends(after)[0]}. The curves of a loop are given in "
                        f"order round it, each beginning where the one before "
                        f"it ends and the last ending where the first begins; "
                        f"a curve given backwards is not turned round.")
    if made[0] == "turn":
        _check_axis(loops, made[1], made[2], near, label)
    wound = []
    for name, curves in loops:
        area = math.fsum(_terms(c)[0] for c in curves)
        wound.append((name, curves, 1 if area >= 0 else -1))
    return wound, size, made


def _check_axis(loops, point, unit, near, label):
    """A turn's profile on one side of its axis (R-173), touching it only
    along whole lines whose neighbours leave it at a right angle (R-176)."""
    normal = (-unit[1], unit[0])
    side = lambda p: (p[0] - point[0]) * normal[0] + (p[1] - point[1]) * normal[1]
    sides = [side(p) for _n, curves in loops for c in curves
             for p in _points_of(c, (normal,))]
    if min(sides) < -near and max(sides) > near:
        raise CadError(
            f"{label}: its profile lies on both sides of the axis it is turned "
            f"about, and a turn sweeps each side through the other. Draw it on "
            f"one side.")
    for name, curves in loops:
        for n, curve in enumerate(curves, 1):
            where = f"{label}: {name}, curve {n}"
            touching = [p for p in _points_of(curve, (normal,))
                        if abs(side(p)) <= near]
            if not touching:
                continue
            if curve[0] == "line" and len(touching) == 2:
                for end, other in ((0, curves[n - 2]), (1, curves[n % len(curves)])):
                    joint = _ends(curve)[end]
                    tangent = _tangent(other, joint)
                    cos = abs(tangent[0] * unit[0] + tangent[1] * unit[1])
                    if cos > RIGHT_ANGLE_TOLERANCE:
                        raise CadError(
                            f"{where} lies on the axis, and the curve meeting "
                            f"it at {joint} leaves the axis at an angle, not a "
                            f"right angle: the turn would make a point there "
                            f"the mesher cannot fill.")
                continue
            if curve[0] == "line":
                ends_on = [e for e in _ends(curve) if abs(side(e)) <= near]
                if ends_on and all(any(math.dist(e, _ends(c)[k]) <= near
                                       and c[0] == "line"
                                       and all(abs(side(x)) <= near for x in _ends(c))
                                       for c in curves for k in (0, 1))
                                   for e in ends_on) and len(ends_on) == len(touching):
                    continue        # it ends where a line on the axis does
            if curve[0] == "arc" and all(
                    any(math.dist(t, e) <= near for e in _ends(curve))
                    for t in touching) and all(
                    any(math.dist(t, _ends(c)[k]) <= near and c[0] == "line"
                        and all(abs(side(x)) <= near for x in _ends(c))
                        for c in curves for k in (0, 1)) for t in touching):
                continue            # it ends where a line on the axis does
            raise CadError(
                f"{where} touches the axis at "
                f"{', '.join(str(tuple(round(c, 12) for c in t)) for t in touching)}"
                f" and no line of the profile lies on the axis there: the turn "
                f"would make a point the mesher cannot fill. A profile touches "
                f"its axis only along a whole line, its neighbours leaving it at "
                f"a right angle.")


def _tangent(curve, joint):
    """The unit direction of a curve at one of its ends."""
    if curve[0] == "line":
        p, q = curve[1], curve[2]
        d = (q[0] - p[0], q[1] - p[1])
    else:
        c = curve[2]
        d = (-(joint[1] - c[1]), joint[0] - c[0])
    length = math.hypot(*d) or 1.0
    return (d[0] / length, d[1] / length)


def _closed_form(wound, made):
    """The solid's volume by the profile's own integrals: outline less holes,
    each loop's area taken positive, times the length; Pappus for a turn, the
    area's centroid's distance from the axis (R-178)."""
    area = mx = my = 0.0
    for index, (_name, curves, sign) in enumerate(wound):
        terms = [_terms(c) for c in curves]
        a = sign * math.fsum(t[0] for t in terms)
        x = sign * math.fsum(t[1] for t in terms)
        y = sign * math.fsum(t[2] for t in terms)
        weight = 1 if index == 0 else -1
        area, mx, my = area + weight * a, mx + weight * x, my + weight * y
    if made[0] == "pull":
        return area * made[1]
    _how, point, unit, angle = made
    if area <= 0:
        return area
    centroid = (mx / area, my / area)
    distance = abs((centroid[0] - point[0]) * -unit[1]
                   + (centroid[1] - point[1]) * unit[0])
    return area * 2 * math.pi * distance * angle / 360.0


def _drawn(gmsh, wound):
    """The loops in the current model, each counter-clockwise, one point for
    each joint. [[curve tags] per loop]."""
    occ = gmsh.model.occ
    made = []
    for _name, curves, sign in wound:
        if curves[0][0] == "circle":
            (cx, cy), r = curves[0][1], curves[0][2]
            made.append([occ.addCircle(cx, cy, 0, r)])
            continue
        if sign < 0:
            curves = [("line", c[2], c[1]) if c[0] == "line" else
                      ("arc", c[3], c[2], c[1]) for c in reversed(curves)]
        corners = [occ.addPoint(_ends(c)[0][0], _ends(c)[0][1], 0)
                   for c in curves]
        tags = []
        for n, c in enumerate(curves):
            start, end = corners[n], corners[(n + 1) % len(curves)]
            if c[0] == "line":
                tags.append(occ.addLine(start, end))
            else:
                centre = occ.addPoint(c[2][0], c[2][1], 0)
                tags.append(occ.addCircleArc(start, centre, end))
        made.append(tags)
    return made


def _two_questions(gmsh, wound, label):
    """R-174, in a model of their own: (1) the profile's curves fragmented
    against each other come back as given, one for one, and no corner meets
    another or a curve; (2) the outline's face cut by the holes' faces leaves
    the outline less the holes."""
    before = gmsh.model.getCurrent()
    gmsh.model.add("profile questions")
    occ = gmsh.model.occ
    try:
        loops = _drawn(gmsh, wound)
        curves = [t for loop in loops for t in loop]
        occ.synchronize()
        ends = {abs(t) for c in curves for _d, t in
                gmsh.model.getBoundary([(1, c)], combined=False, oriented=False)}
        if len(curves) > 1:
            out, lineage = occ.fragment([(1, c) for c in curves[:1]],
                                        [(1, c) for c in curves[1:]])
            occ.synchronize()
            given = [[t for d, t in pieces if d == 1] for pieces in lineage]
            split = [n for n, pieces in enumerate(given, 1) if len(pieces) != 1]
            back = [t for d, t in out if d == 1]
            after = {abs(t) for c in back for _d, t in
                     gmsh.model.getBoundary([(1, c)], combined=False,
                                            oriented=False)}
            if split or len(back) != len(curves) or \
                    len({p[0] for p in given if p}) != len(curves):
                raise CadError(
                    f"{label}: its profile's curves cross, overlap or run along "
                    f"one another - fragmented against each other, "
                    f"{len(curves)} curves come back as {len(back)}"
                    + (f", curve {split[0]} of them in "
                       f"{len(given[split[0] - 1])} pieces" if split else "")
                    + ". A profile's loops meet nothing but their own ends.")
            if len(after) != len(ends):
                raise CadError(
                    f"{label}: its profile touches itself - fragmented, its "
                    f"curves' {len(ends)} ends come back as {len(after)} "
                    f"points: a corner lies on another corner or on a curve. A "
                    f"profile's loops meet nothing but their own ends.")
        if len(loops) > 1:
            faces = [occ.addPlaneSurface([occ.addCurveLoop(loop)]) for loop in loops]
            occ.synchronize()
            areas = [occ.getMass(2, f) for f in faces]
            out, _ = occ.cut([(2, faces[0])], [(2, f) for f in faces[1:]])
            occ.synchronize()
            left = math.fsum(occ.getMass(2, t) for d, t in out if d == 2)
            want = areas[0] - math.fsum(areas[1:])
            if abs(left - want) > PROFILE_TOLERANCE * areas[0]:
                raise CadError(
                    f"{label}: its holes do not all lie inside its outline, "
                    f"apart: the outline cut by them leaves {left * 1e6:.9g} mm2"
                    f", and the outline less the holes is {want * 1e6:.9g} mm2."
                    f" A hole lies inside the outline and inside no other hole.")
    except CadError:
        raise
    except Exception as error:
        raise CadError(f"{label}: OpenCASCADE could not read its profile: "
                       f"{error}") from None
    finally:
        gmsh.model.remove()
        gmsh.model.setCurrent(before)


def _entities(gmsh):
    return {dim: {t for _d, t in gmsh.model.getEntities(dim)} for dim in range(4)}


def _profiled(gmsh, profile, label):
    """The one solid a drawn profile makes, in the current model (R-172 to
    R-178): checked, asked of OpenCASCADE in a model of its own, then drawn
    counter-clockwise, pulled or turned, the solid read from the model, what
    else the door made taken away, and the solid held to its closed form."""
    wound, _size, made = _profile(profile, label)
    _two_questions(gmsh, wound, label)
    occ = gmsh.model.occ
    occ.synchronize()
    before = _entities(gmsh)
    try:
        loops = [occ.addCurveLoop(tags) for tags in _drawn(gmsh, wound)]
        face = occ.addPlaneSurface(loops)
        if made[0] == "pull":
            occ.extrude([(2, face)], 0, 0, made[1])
        else:
            _how, (x, y), (dx, dy), angle = made
            occ.revolve([(2, face)], x, y, 0, dx, dy, 0, math.radians(angle))
        occ.synchronize()
    except Exception as error:
        raise CadError(f"{label}: OpenCASCADE could not make its profile into "
                       f"a solid: {error}") from None
    after = _entities(gmsh)
    solids = sorted(after[3] - before[3])
    if len(solids) != 1:
        raise CadError(f"{label}: its profile made {len(solids)} solids, and a "
                       f"body is one")
    solid = solids[0]
    keep = {2: set(faces_of(gmsh, solid))}
    keep[1] = {abs(t) for _d, t in gmsh.model.getBoundary(
        [(2, f) for f in keep[2]], combined=False, oriented=False)}
    keep[0] = {abs(t) for _d, t in gmsh.model.getBoundary(
        [(1, c) for c in keep[1]], combined=False, oriented=False)}
    for dim in (2, 1, 0):
        # what the door made that is not the solid's: the profile's own face
        # a whole turn leaves beside it (P-0c), the arcs' centres
        stray = sorted((after[dim] - before[dim]) - keep[dim])
        if stray:
            occ.remove([(dim, t) for t in stray])
    occ.synchronize()
    volume = float(occ.getMass(3, solid))
    want = _closed_form(wound, made)
    if not (want > 0 and volume > 0
            and abs(volume - want) <= VOLUME_TOLERANCE * want):
        raise CadError(
            f"{label}: its profile made a solid of {volume * 1e6:.9g} cm3 where "
            f"its own lines and arcs say {want * 1e6:.9g} cm3. A profile that "
            f"makes something other than it draws is refused, not guessed at.")
    return [solid]


# -- chosen edges of one body, rounded or bevelled (door E) ---------------------

EDGE_OPS = ("round", "bevel")
EDGE_KEYS = ("op", "of", "which", "size")
# Two faces whose unit normals at an edge's middle are parallel to this - the
# length of their cross product - meet smoothly there, and there is nothing to
# round (R-189; P-0e: a round's tangent edge, "no suitable edges").
SMOOTH_TOLERANCE = 1e-9
# How far the part of the made solid inside `of` may be from all of it (an
# outer edge's), or the part of `of` inside the made solid from all of `of`
# (an inner edge's), as a fraction of `of`'s volume (R-196 b).
CONTAINMENT_TOLERANCE = 1e-9
# How far from an edge's middle the four points that tell an outer edge from
# an inner one stand, as a fraction of the solid's size (R-196 a).
SIDE_STEP = 1e-4


def _edges_form(recipe, label):
    """(op, size) of an edges recipe, its form checked (R-187)."""
    if not isinstance(recipe, dict):
        raise CadError(f"{label}: a body whose edges are rounded or bevelled "
                       f"says op, of, which and size - not {recipe!r}")
    stray = sorted((key for key in recipe if key not in EDGE_KEYS), key=str)
    if stray:
        raise CadError(f"{label}: its edges recipe holds "
                       f"{', '.join(repr(key) for key in stray)}, which "
                       f"nothing reads. It says op, of, which and size.")
    op = recipe.get("op")
    if op not in EDGE_OPS:
        raise CadError(f"{label}: an edges body's op is "
                       f"{' or '.join(EDGE_OPS)}, not {op!r}")
    if not isinstance(recipe.get("of"), dict):
        raise CadError(f"{label}: an edges body's `of` is the one body whose "
                       f"edges it acts on - not {recipe.get('of')!r}")
    size = recipe.get("size")
    if isinstance(size, bool) or not isinstance(size, (int, float)) \
            or not math.isfinite(size) or size <= 0:
        raise CadError(f"{label}: the size of a {op} is a length in metres, "
                       f"more than 0 - not {size!r}")
    which = recipe.get("which")
    if not isinstance(which, (list, tuple)) or not which:
        raise CadError(f"{label}: `which` lists the edges it acts on, each as "
                       f"its signature - not {which!r}")
    repeated = g4placement.refuse_repeated(
        [recipe["of"]], "a body whose edges are rounded or bevelled",
        "acts on one body, where its own pos puts it")
    if repeated:
        raise CadError(f"{label}: {repeated}")
    return op, float(size)


def _edge_kind(gmsh, solid, tag, size, op, label):
    """
    "convex" or "concave": whether a picked edge of `solid` is an outer one (a
    round there takes material away) or an inner one (it adds material: a
    fin's foot, an L's inner edge) - or CadError, before OpenCASCADE is asked
    to round it (R-189, R-196 a).

    Refused by name: an edge of no length (a sphere's pole); a seam, the same
    face on both sides of it (a cylinder's, a sphere's, a whole turn's); an
    edge whose two faces meet smoothly there, their unit normals at its middle
    parallel within SMOOTH_TOLERANCE.

    Told apart by a measured test: from the edge's middle, the four points
    SIDE_STEP of the size away along +-u1 +-u2, u the direction in each face
    square to the edge. The two faces' planes there cut the plane square to the
    edge into four sectors and each point lies in one; the body fills one
    sector at an outer edge and three at an inner one. gmsh's isInside counts
    the points inside the body: 1 is convex, 3 concave, any other count is
    refused rather than guessed.
    """
    import numpy
    sig = edge_signature(gmsh, tag)
    if sig["length"] <= MATCH_TOLERANCE * size:
        raise CadError(f"{label}: {_said(sig)} is a point - an edge of no "
                       f"length, such as a sphere's pole. There is nothing to "
                       f"{op} there.")
    up, _down = gmsh.model.getAdjacencies(1, tag)
    sides = sorted({int(face) for face in up} & set(faces_of(gmsh, solid)))
    if len(sides) == 1:
        raise CadError(f"{label}: {_said(sig)} is a seam - one face on both "
                       f"sides of it, where OpenCASCADE closes a curved face "
                       f"on itself. There is nothing to {op} there.")
    if len(sides) != 2:
        raise CadError(f"{label}: {_said(sig)} has {len(sides)} faces of the "
                       f"body beside it, and an edge that is rounded or "
                       f"bevelled has two.")
    low, high = gmsh.model.getParametrizationBounds(1, tag)
    t = 0.5 * (float(low[0]) + float(high[0]))
    middle = numpy.array(gmsh.model.getValue(1, tag, [t]), dtype=float)
    along = numpy.array(gmsh.model.getDerivative(1, tag, [t]), dtype=float)
    along /= numpy.linalg.norm(along)
    normals = []
    for face in sides:
        uv = gmsh.model.getParametrization(2, face, [float(c) for c in middle])
        normal = numpy.array(gmsh.model.getNormal(face, uv), dtype=float)
        normals.append(normal / numpy.linalg.norm(normal))
    meeting = float(numpy.linalg.norm(numpy.cross(normals[0], normals[1])))
    if meeting <= SMOOTH_TOLERANCE:
        raise CadError(f"{label}: its two faces meet smoothly at {_said(sig)} "
                       f"- their normals at its middle are parallel to "
                       f"{meeting:.2g}. There is nothing to {op} there.")
    across = [numpy.cross(normal, along) for normal in normals]
    across = [u / numpy.linalg.norm(u) for u in across]
    inside = 0
    for a in (1.0, -1.0):
        for b in (1.0, -1.0):
            way = a * across[0] + b * across[1]
            point = middle + SIDE_STEP * size * way / numpy.linalg.norm(way)
            inside += int(gmsh.model.isInside(
                3, solid, [float(c) for c in point]) > 0)
    if inside == 1:
        return "convex"
    if inside == 3:
        return "concave"
    raise CadError(f"{label}: whether {_said(sig)} is an outer edge or an "
                   f"inner one cannot be told from beside it ({inside} of the "
                   f"4 points by its middle lie inside the body). It is not "
                   f"{op}ed on a guess.")


def _picked(gmsh, recipe, op, label):
    """(solid, [edge tags], kind): `of` built and placed, the edges `which`
    states found on its solid by the one matching rule (R-188), each checked
    and classified (R-189, R-196 a), outer and inner never mixed."""
    solid = _operand(gmsh, recipe["of"], label)
    size = size_of(gmsh, solid)
    present = {tag: edge_signature(gmsh, tag)
               for tag in edges_of(gmsh, solid)}
    tags = matched_edges(present, recipe["which"], size, label)
    kinds = [_edge_kind(gmsh, solid, tag, size, op, label) for tag in tags]
    if len(set(kinds)) > 1:
        raise CadError(
            f"{label}: {kinds.count('convex')} of the edges picked are outer "
            f"edges, where a {op} takes material away, and "
            f"{kinds.count('concave')} inner ones, where it adds material. "
            f"{op.capitalize()} the outer and the inner edges in two steps.")
    return solid, tags, kinds[0]


def _made(gmsh, solid, tags, op, size, label, keep):
    """The one solid OpenCASCADE's round (fillet) or bevel (chamfer, the same
    distance on both faces) of `tags` makes; `solid` kept or removed."""
    occ = gmsh.model.occ
    try:
        if op == "round":
            out = occ.fillet([solid], tags, [size], removeVolume=not keep)
        else:
            mine = set(faces_of(gmsh, solid))
            faces = [min({int(face) for face in gmsh.model.getAdjacencies(
                1, tag)[0]} & mine) for tag in tags]
            out = occ.chamfer([solid], tags, faces, [size],
                              removeVolume=not keep)
        occ.synchronize()
    except Exception as error:
        raise CadError(f"{label}: OpenCASCADE could not {op} those edges at "
                       f"{size * 1e3:.6g} mm: {error}") from None
    solids = sorted(tag for dim, tag in out if dim == 3)
    if len(solids) != 1:
        raise CadError(f"{label}: to {op} those edges made {len(solids)} "
                       f"solids, and a body is one")
    return solids[0]


def _contained(gmsh, recipe, op, size, label):
    """
    R-196 (b), asked in a model of its own as R-174's questions are: the round
    or bevel made on a copy of `of`, then intersected with it. At outer edges
    the made solid lies inside `of` - the part of it inside `of` is all of it,
    within CONTAINMENT_TOLERANCE of `of`'s volume - and is smaller; at inner
    edges `of` lies inside the made solid, and it is larger. Otherwise, or
    where OpenCASCADE cannot intersect the two (R-196a), refused by name: at
    this size the result is not a round or bevel of those edges.
    """
    occ = gmsh.model.occ
    current = gmsh.model.getCurrent()
    gmsh.model.add("edges question")
    try:
        solid, tags, kind = _picked(gmsh, recipe, op, label)
        whole = float(occ.getMass(3, solid))
        made = _made(gmsh, solid, tags, op, size, label, keep=True)
        volume = float(occ.getMass(3, made))
        try:
            common, _lineage = occ.intersect([(3, made)], [(3, solid)],
                                             removeObject=False,
                                             removeTool=False)
            occ.synchronize()
        except Exception as error:
            raise CadError(
                f"{label}: at this size ({size * 1e3:.6g} mm) OpenCASCADE "
                f"cannot tell whether the result lies inside the body (its "
                f"words: {error}), so it is not taken as a {op} of those "
                f"edges.") from None
        shared = math.fsum(float(occ.getMass(3, tag))
                           for dim, tag in common if dim == 3)
    finally:
        gmsh.model.remove()
        gmsh.model.setCurrent(current)
    if kind == "convex":
        ok = (abs(shared - volume) <= CONTAINMENT_TOLERANCE * whole
              and volume < whole)
        rule = (f"a {op} of outer edges takes material away, so what it makes "
                f"lies inside the body and is smaller")
    else:
        ok = (abs(shared - whole) <= CONTAINMENT_TOLERANCE * whole
              and volume > whole)
        rule = (f"a {op} of inner edges adds material, so the body lies "
                f"inside what it makes and that is larger")
    if not ok:
        raise CadError(
            f"{label}: a {op} of {size * 1e3:.6g} mm of those edges makes a "
            f"solid of {volume * 1e6:.9g} cm3, {shared * 1e6:.9g} cm3 of it "
            f"inside the body of {whole * 1e6:.9g} cm3 it is made from; {rule}"
            f". At this size the result is not a {op} of those edges.")


def _edged(gmsh, recipe, label):
    """The one solid an edges recipe makes, in the current model (R-187 to
    R-191, R-196): its form checked, the question asked in a model of its own,
    then `of` built and placed, its picked edges found again and rounded or
    bevelled, the solid the operation made kept and what else it made taken
    away."""
    op, size = _edges_form(recipe, label)
    _contained(gmsh, recipe, op, size, label)
    occ = gmsh.model.occ
    solid, tags, _kind = _picked(gmsh, recipe, op, label)
    before = _entities(gmsh)
    made = _made(gmsh, solid, tags, op, size, label, keep=False)
    after = _entities(gmsh)
    keep = {2: set(faces_of(gmsh, made))}
    keep[1] = {abs(t) for _d, t in gmsh.model.getBoundary(
        [(2, f) for f in keep[2]], combined=False, oriented=False)}
    keep[0] = {abs(t) for _d, t in gmsh.model.getBoundary(
        [(1, c) for c in keep[1]], combined=False, oriented=False)}
    keep[3] = {made}
    for dim in (3, 2, 1, 0):
        stray = sorted((after[dim] - before[dim]) - keep[dim])
        if stray:
            occ.remove([(dim, t) for t in stray])
    occ.synchronize()
    volume = float(occ.getMass(3, made))
    if not (math.isfinite(volume) and volume > 0):
        raise CadError(f"{label}: to {op} those edges made a solid of "
                       f"{volume!r} m3, which is no body")
    return [made]


# -- in an open gmsh session ---------------------------------------------------

def bring_in(gmsh, params, label="the part"):
    """
    Import the part into the current gmsh model, in metres. Its solids' tags.

    The target unit is set every time: OpenCASCADE keeps the last one for the
    life of the process, so "unset" means whatever ran before.
    """
    kind = recipe_kind(params, label)
    if kind == "boolean":
        return _combined(gmsh, params["boolean"], label)
    if kind == "profile":
        return _profiled(gmsh, params["profile"], label)
    if kind == "edges":
        return _edged(gmsh, params["edges"], label)
    path = locate(params, label)
    extension = os.path.splitext(path)[1].lower()
    if extension not in READABLE:
        raise CadError(f"{label}: {extension or 'that file'} is not a part this "
                       f"reads. It reads {', '.join(READABLE)}.")
    if extension not in UNITLESS and params.get("unit") is not None:
        raise CadError(
            f"{label}: a STEP file declares its own length unit and "
            f"OpenCASCADE applies it, so the record's `unit` "
            f"({params['unit']!r}) would be a second opinion nothing reads. "
            f"Take it out; the box the record keeps is in metres either way.")
    scratch = None
    if extension in UNITLESS:
        unit = params.get("unit")
        if unit not in UNIT_M:
            raise CadError(
                f"{label}: a BREP file carries no length unit, so the record "
                f"has to state one of {', '.join(UNIT_M)}, not {unit!r}")
        if unit != "m":
            scratch = _restated(gmsh, path, unit, label)
    gmsh.option.setString("Geometry.OCCTargetUnit", "M")
    try:
        brought = gmsh.model.occ.importShapes(scratch or path)
    except Exception as error:
        raise CadError(f"{label}: OpenCASCADE could not read "
                       f"{os.path.basename(path)}: {error}") from error
    finally:
        if scratch is not None:
            try:
                os.remove(scratch)
            except OSError:
                pass
    gmsh.model.occ.synchronize()
    # The file's own solids, as OpenCASCADE's import names them - never every
    # solid in the model: a body made of others brings each operand into one
    # model, and a second file brought in beside a first is not the first
    # (stage 6b, milestone 3b: a box cut by a CAD part answered "Tube is 3
    # solids", the box fragmented against the part). In tag order, which is
    # what a model holding only this file listed.
    solids = sorted(tag for dim, tag in brought if dim == 3)
    if not solids:
        raise CadError(
            f"{label}: {os.path.basename(path)} holds no solid. A surface or a "
            f"wireframe has no interior to fill with elements.")
    if len(solids) > 1:
        # Several solids in one file are seen fragmented, always: where two
        # touch, OpenCASCADE makes the two coincident faces one face that both
        # own - which splits a face a smaller neighbour sits on, and gmsh hands
        # back no lineage for faces. So a name is given, kept and found on the
        # assembly as it will be meshed, and a body meshed alone has the faces
        # it has when meshed with its neighbour, the shared one among them.
        # Only this file's solids are fragmented, with each other.
        made, _lineage = gmsh.model.occ.fragment(
            [(3, tag) for tag in solids], [])
        gmsh.model.occ.synchronize()
        solids = sorted(tag for dim, tag in made if dim == 3)
    wanted = params.get("solid")
    if wanted is None:
        return solids
    solid = picked(gmsh, solids, wanted, label)
    others = [(3, tag) for tag in solids if tag != solid]
    if others:
        # Its neighbours go, and what they alone owned; a face they shared
        # with this body is this body's still.
        gmsh.model.occ.remove(others, recursive=True)
        gmsh.model.occ.synchronize()
    return [solid]


def solid_signature(gmsh, solid):
    """What OpenCASCADE says solid `solid` is: which body of a file it is."""
    return {"volume_m3": float(gmsh.model.occ.getMass(3, solid)),
            "centre": [float(c) for c in
                       gmsh.model.occ.getCenterOfMass(3, solid)],
            "box_m": [float(c) for c in gmsh.model.getBoundingBox(3, solid)]}


def picked(gmsh, solids, wanted, label="the part"):
    """The one of `solids` a record's `solid` describes, or CadError.

    A body of a file of several is kept the way a face is: by what it is -
    its volume, its centre of mass, its box - never by the order the file
    lists it in or the tag gmsh gave it.
    """
    low = [min(gmsh.model.getBoundingBox(3, tag)[k] for tag in solids)
           for k in (0, 1, 2)]
    high = [max(gmsh.model.getBoundingBox(3, tag)[k + 3] for tag in solids)
            for k in (0, 1, 2)]
    size = math.dist(low, high) or 1.0
    ok = (isinstance(wanted, dict)
          and isinstance(wanted.get("volume_m3"), (int, float))
          and all(isinstance(wanted.get(key), (list, tuple))
                  and len(wanted[key]) == count
                  for key, count in (("centre", 3), ("box_m", 6))))
    if not ok:
        raise CadError(f"{label}: which solid of its file it is, is recorded as "
                       f"{wanted!r}: a solid is kept as its volume, its centre "
                       f"and its box, in metres")
    close = []
    for tag in solids:
        now = solid_signature(gmsh, tag)
        off = max(abs(now["volume_m3"] - wanted["volume_m3"]) / size ** 3,
                  max(abs(a - b) for a, b in
                      zip(now["centre"], wanted["centre"])) / size,
                  max(abs(a - b) for a, b in
                      zip(now["box_m"], wanted["box_m"])) / size)
        if off <= MATCH_TOLERANCE:
            close.append(tag)
    if len(close) != 1:
        x, y, z = (c * 1e3 for c in wanted["centre"])
        raise CadError(
            f"{label}: its file holds {len(solids)} solids and "
            f"{'none' if not close else len(close)} of them "
            f"{'is' if len(close) < 2 else 'are'} the one it was imported as - "
            f"{wanted['volume_m3'] * 1e6:.6g} cm3 centred at ({x:.6g}, {y:.6g}, "
            f"{z:.6g}) mm. The assembly has been edited: import it again.")
    return close[0]


def shared_faces(gmsh, solids):
    """{(solid, solid): [face tags]} for every face two of `solids` both own.

    Asked of OpenCASCADE's topology after a fragment - a face whose upward
    adjacency is two volumes - and never by comparing coordinates here.
    """
    found = {}
    for tag in sorted({face for solid in solids
                       for face in faces_of(gmsh, solid)}):
        up, _down = gmsh.model.getAdjacencies(2, tag)
        owners = sorted(int(u) for u in up if int(u) in solids)
        if len(owners) == 2:
            found.setdefault(tuple(owners), []).append(tag)
    return found


_UNIT_TOKEN = {"mm": ".MILLI.", "cm": ".CENTI."}


def write_part(gmsh, path):
    """
    Write the current model as a CAD file, its numbers as they stand.

    The only way a STEP or BREP file is written here. OpenCASCADE's target
    unit is a static that outlives `gmsh.finalize()`: after any import in this
    process - every import here sets "M" - a plain `gmsh.write` declares
    metres, and a 30 mm block built in millimetre numbers becomes a 30 m one
    (Gate's audit of stage 6, part A, ran into exactly that). "MM" writes the
    numbers as they were built and declares millimetres. A test scans the
    source for a CAD file written any other way.
    """
    gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
    gmsh.write(str(path))


def _restated(gmsh, path, unit, label):
    """
    A unit-less part as a STEP file that declares `unit`, for the import proper.

    Scaling a shape inside the kernel was measured and refused: gmsh's `dilate`
    is a general transformation, which turned every plane and cylinder of the
    test bracket into a B-spline surface and moved its volume by 1.6e-4.
    OpenCASCADE's STEP translator converts units analytically - a plane stays
    a plane - so the numbers are written out as they are, under a declaration
    of what they mean, and read back in metres like any other STEP file.
    """
    import tempfile
    current = gmsh.model.getCurrent()
    gmsh.model.add("g4cad-unit")
    try:
        # "MM" writes the numbers as they stand (and declares millimetres).
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
        try:
            gmsh.model.occ.importShapes(path)
        except Exception as error:
            raise CadError(f"{label}: OpenCASCADE could not read "
                           f"{os.path.basename(path)}: {error}") from error
        gmsh.model.occ.synchronize()
        handle, scratch = tempfile.mkstemp(prefix="g4cad_", suffix=".step")
        os.close(handle)
        write_part(gmsh, scratch)
    finally:
        gmsh.model.remove()
        gmsh.model.setCurrent(current)
    if unit != "mm":
        with open(scratch, encoding="utf-8") as stream:
            text = stream.read()
        if text.count("SI_UNIT(.MILLI.,.METRE.)") != 1:
            os.remove(scratch)
            raise CadError(f"{label}: could not restate the unit of "
                           f"{os.path.basename(path)} as {unit}")
        with open(scratch, "w", encoding="utf-8") as stream:
            stream.write(text.replace("SI_UNIT(.MILLI.,.METRE.)",
                                      f"SI_UNIT({_UNIT_TOKEN[unit]},.METRE.)"))
    return scratch


def measured(gmsh, solid):
    """What a record keeps of a solid's size, as OpenCASCADE has it now."""
    return {"box_m": [float(c) for c in gmsh.model.getBoundingBox(3, solid)],
            "volume_m3": float(gmsh.model.occ.getMass(3, solid)),
            "area_m2": math.fsum(float(gmsh.model.occ.getMass(2, tag))
                                 for tag in faces_of(gmsh, solid))}


def stale(params, now):
    """
    How the part that was opened differs from what its record says, in words;
    '' where it does not.

    A model takes a part's volume and area from its record, so that it needs
    no mesher to know how much there is of it; the mesh is made from the file.
    Where the two have come apart they describe two parts - a block lengthened
    from 30 to 60 mm kept its one name, was meshed at 12 cm3 and weighed at 6
    (stage 6, first review, F2). Compared as the faces are: to
    `MATCH_TOLERANCE` of the part's size.
    """
    box = now["box_m"]
    size = math.sqrt(sum((box[i + 3] - box[i]) ** 2 for i in range(3))) or 1.0
    said = []
    for key, unit, power in (("volume_m3", "m3", 3), ("area_m2", "m2", 2)):
        recorded = params.get(key)
        if not isinstance(recorded, (int, float)) or \
                abs(recorded - now[key]) > MATCH_TOLERANCE * size ** power:
            said.append(f"its {key.split('_')[0]} is {now[key]:.9g} {unit} and "
                        f"the record says {recorded!r}")
    recorded = params.get("box_m")
    if not isinstance(recorded, (list, tuple)) or len(recorded) != 6 or any(
            abs(a - b) > MATCH_TOLERANCE * size for a, b in zip(recorded, box)):
        said.append("its box is "
                    + " x ".join(f"{(box[i + 3] - box[i]) * 1e3:.6g}"
                                 for i in range(3))
                    + " mm and the record's is "
                    + (" x ".join(f"{(recorded[i + 3] - recorded[i]) * 1e3:.6g}"
                                  for i in range(3)) + " mm"
                       if isinstance(recorded, (list, tuple))
                       and len(recorded) == 6 else repr(recorded)))
    return "; ".join(said)


def refreshed(params, faces=None):
    """
    The record measured again from the file as it is now, the names kept.

    What the app does when somebody has looked at a changed part and said
    which names stand (`FacePainter`): the digest, the box, the volume and the
    area are the file's again, and `faces` are the ones given - or the
    record's own, where none are.
    """
    kind = recipe_kind(params)
    if kind in ("boolean", "profile", "edges"):
        record, _found = {"boolean": describe_boolean,
                          "profile": describe_profile,
                          "edges": describe_edges}[kind](params[kind])
        record["faces"] = dict(params.get("faces") or {}) if faces is None \
            else dict(faces)
        return record
    bodies, _shared = describe_all(locate(params), unit=params.get("unit"))
    if params.get("solid") is None and len(bodies) == 1:
        record = bodies[0][1]
    else:
        # A body of a file of several: the one its record says it is, by the
        # same measure `picked` uses. One that is no longer there is not
        # guessed at - the assembly was edited, and is imported again.
        wanted = params.get("solid") or {}
        low = [min(r["box_m"][k] for _n, r, _f in bodies) for k in range(3)]
        high = [max(r["box_m"][k + 3] for _n, r, _f in bodies) for k in range(3)]
        size = math.dist(low, high) or 1.0
        fits = [r for _n, r, _f in bodies
                if isinstance(r.get("solid"), dict) and isinstance(wanted, dict)
                and isinstance(wanted.get("volume_m3"), (int, float))
                and abs(r["solid"]["volume_m3"] - wanted["volume_m3"])
                <= MATCH_TOLERANCE * size ** 3
                and len(wanted.get("centre") or ()) == 3
                and max(abs(a - b) for a, b in zip(r["solid"]["centre"],
                                                   wanted["centre"]))
                <= MATCH_TOLERANCE * size]
        if len(fits) != 1:
            raise CadError(
                f"its file holds {len(bodies)} solids and "
                f"{'none' if not fits else len(fits)} of them is the one this "
                f"body was imported as. The assembly has been edited: import "
                f"it again.")
        record = fits[0]
    record["faces"] = dict(params.get("faces") or {}) if faces is None \
        else dict(faces)
    return record


def faces_of(gmsh, solid):
    """The faces bounding one solid - the only ones a name of its is sought in."""
    boundary = gmsh.model.getBoundary([(3, solid)], combined=False,
                                      oriented=False)
    return sorted({tag for dim, tag in boundary if dim == 2})


def signature(gmsh, tag):
    """What OpenCASCADE says face `tag` is, in metres."""
    return {"type": str(gmsh.model.getType(2, tag)),
            "area": float(gmsh.model.occ.getMass(2, tag)),
            "centre": [float(c) for c in
                       gmsh.model.occ.getCenterOfMass(2, tag)],
            "box": [float(c) for c in gmsh.model.getBoundingBox(2, tag)]}


def edges_of(gmsh, solid):
    """The edges bounding one solid's faces - the only ones an edge of its is
    sought in. A seam (one face on both sides) and a pole (no length) are
    among them, as OpenCASCADE lists them."""
    return sorted({abs(tag) for dim, tag in gmsh.model.getBoundary(
        [(2, face) for face in faces_of(gmsh, solid)], combined=False,
        oriented=False) if dim == 1})


def edge_signature(gmsh, tag):
    """What OpenCASCADE says edge `tag` is, in metres: an edge's measure is its
    length where a face's is its area (R-188)."""
    return {"type": str(gmsh.model.getType(1, tag)),
            "length": float(gmsh.model.occ.getMass(1, tag)),
            "centre": [float(c) for c in
                       gmsh.model.occ.getCenterOfMass(1, tag)],
            "box": [float(c) for c in gmsh.model.getBoundingBox(1, tag)]}


def size_of(gmsh, solid):
    """The solid's bounding-box diagonal: the length differences are judged by."""
    low_x, low_y, low_z, high_x, high_y, high_z = \
        gmsh.model.getBoundingBox(3, solid)
    return math.sqrt((high_x - low_x) ** 2 + (high_y - low_y) ** 2
                     + (high_z - low_z) ** 2)


# The measure a signature is judged by, and the power of the size its
# difference is judged against: a face's area, an edge's length (R-188).
MEASURES = {"area": 2, "length": 1}


def apart(first, second, size, measure="area"):
    """How far two signatures are from one face - or one edge, `measure`
    "length" - as a fraction of `size`. One rule for both (R-188): the same
    type, then the measure, the centre and the box."""
    if first.get("type") != second.get("type"):
        return math.inf
    size = max(float(size), 1e-300)
    worst = abs(first[measure] - second[measure]) / size ** MEASURES[measure]
    for key in ("centre", "box"):
        if len(first[key]) != len(second[key]):
            return math.inf
        worst = max(worst, max(abs(a - b) for a, b in
                               zip(first[key], second[key])) / size)
    return worst


def _said(sig):
    """A face - or an edge - in words, in the millimetres a drawing is read
    in."""
    x, y, z = (c * 1e3 for c in sig["centre"])
    measure = (f"{sig['length'] * 1e3:.6g} mm" if "length" in sig else
               f"{sig['area'] * 1e6:.6g} mm2")
    return (f"a {sig['type'].lower()} of {measure} centred "
            f"at ({x:.6g}, {y:.6g}, {z:.6g}) mm")


def _well_formed(name, sig, label):
    ok = (isinstance(sig, dict) and isinstance(sig.get("type"), str)
          and isinstance(sig.get("area"), (int, float))
          and all(isinstance(sig.get(key), (list, tuple))
                  and len(sig[key]) == count
                  and all(isinstance(c, (int, float)) and math.isfinite(c)
                          for c in sig[key])
                  for key, count in (("centre", 3), ("box", 6))))
    if not ok or not math.isfinite(sig["area"]) or sig["area"] <= 0:
        raise CadError(
            f"{label}: the face named {name!r} is recorded as {sig!r}. A face "
            f"is kept as its type, its area, its centre and its box, in "
            f"metres, as OpenCASCADE reported them when it was named.")


def usable_name(name, label="the part"):
    """The name, or CadError saying why a face cannot be called that."""
    if not isinstance(name, str) or not name.strip():
        raise CadError(f"{label}: a face's name is a word, not {name!r}")
    if name in RESERVED:
        raise CadError(
            f"{label}: {name!r} is what a box, a tube or a sphere calls one "
            f"of its own faces, and which of those meet is told from the "
            f"name. Call a part's face something else - what it is for, "
            f"say.")
    return name


def named_faces(gmsh, solid, stated, label="the part"):
    """
    {name: [face tags]} for every name the record states, found on this solid.

    The faces looked among are the solid's own and no others: in an assembly
    the two sides of a contact are one face or two coincident ones, and a match
    across bodies is an ambiguity refused for the wrong reason.
    """
    return matched({tag: signature(gmsh, tag) for tag in faces_of(gmsh, solid)},
                   stated, size_of(gmsh, solid), label)


# What each kind says where a signature finds several, or none.
_REFUSED = {
    "area": ("face", "the name is refused rather than given to one",
             "A face whose area or centre an edit has moved is a different "
             "face: name it again on the part as it stands."),
    "length": ("edge", "it is refused rather than one of them taken",
               "An edge whose length or centre an edit has moved is a "
               "different edge: pick it again on the body as it stands."),
}


def _the_one(sig, present, size, measure, label, called):
    """The one key of `present` whose signature `sig` is, or CadError.

    THE matching rule, for faces and edges alike (R-188): `apart` by the
    measure's key, within `MATCH_TOLERANCE` of `size`; exactly one, never the
    nearest. `called` is how the refusal names what was sought."""
    noun, several, edited = _REFUSED[measure]
    ranked = sorted((apart(sig, theirs, size, measure), key)
                    for key, theirs in present.items())
    close = [key for distance, key in ranked if distance <= MATCH_TOLERANCE]
    if len(close) > 1:
        raise CadError(
            f"{label}: {called} - {_said(sig)} - is "
            f"matched by {len(close)} {noun}s of the part as it is now. "
            f"Two coincident {noun}s cannot be told apart by what they "
            f"are, so {several}.")
    if not close:
        nearest = ""
        if ranked and math.isfinite(ranked[0][0]):
            nearest = (f" The nearest is {_said(present[ranked[0][1]])}"
                       f", {ranked[0][0]:.2g} of the part's size away.")
        raise CadError(
            f"{label}: {called} - {_said(sig)} - is not "
            f"in the part as it is now.{nearest} {edited}")
    return close[0]


def matched(present, stated, size, label="the part"):
    """
    {name: [keys of `present`]} for every name `stated`, each face found again.

    `present` is {key: signature} for the faces a name may be found among, and
    `size` the length differences are judged against. Each stored face must
    match exactly one of them, and a face answers to one name. Anything else is
    refused by name - nothing is bound to the nearest face, because a boundary
    condition on the wrong surface is an answer to a different problem with
    nothing to show for it. One rule, asked by the mesher of a part it has just
    opened and by the dialog somebody names faces in.
    """
    if not isinstance(stated, dict):
        raise CadError(f"{label}: `faces` maps a name to the faces it covers")
    named, owner = {}, {}
    for name in sorted(stated, key=str):
        members = stated[name]
        usable_name(name, label)
        if not isinstance(members, (list, tuple)) or not members:
            raise CadError(f"{label}: the name {name!r} covers no face")
        tags = []
        for sig in members:
            _well_formed(name, sig, label)
            tag = _the_one(sig, present, size, "area", label,
                           f"the face named {name!r}")
            if tag in owner and owner[tag] != name:
                raise CadError(
                    f"{label}: one face - {_said(present[tag])} - is named "
                    f"both {owner[tag]!r} and {name!r}. A face answers to one "
                    f"name, since a condition is stated per name.")
            if tag not in tags:
                tags.append(tag)
            owner[tag] = name
        named[name] = sorted(tags)
    return named


def matched_edges(present, which, size, label="the part"):
    """
    [keys of `present`], one for each edge signature in `which`, in its order.

    The rule `matched` holds faces to, by the same core (R-188): each stated
    edge matches exactly one edge of the solid - none or several is refused by
    name, the nearest said - and one edge stated twice is refused.
    """
    if not isinstance(which, (list, tuple)) or not which:
        raise CadError(f"{label}: `which` lists the edges it acts on, each as "
                       f"its signature - not {which!r}")
    found = []
    for number, sig in enumerate(which, start=1):
        ok = (isinstance(sig, dict) and isinstance(sig.get("type"), str)
              and isinstance(sig.get("length"), (int, float))
              and not isinstance(sig.get("length"), bool)
              and math.isfinite(sig["length"]) and sig["length"] >= 0
              and all(isinstance(sig.get(key), (list, tuple))
                      and len(sig[key]) == count
                      and all(isinstance(c, (int, float)) and math.isfinite(c)
                              for c in sig[key])
                      for key, count in (("centre", 3), ("box", 6))))
        if not ok:
            raise CadError(
                f"{label}: edge {number} of `which` is {sig!r}. An edge is "
                f"kept as its type, its length, its centre and its box, in "
                f"metres, as OpenCASCADE reported them when it was picked.")
        tag = _the_one(sig, present, size, "length", label,
                       f"edge {number} of `which`")
        if tag in found:
            raise CadError(
                f"{label}: one edge - {_said(present[tag])} - is stated twice "
                f"in `which` (edge {found.index(tag) + 1} and edge {number}). "
                f"State each edge once.")
        found.append(tag)
    return found


def after_fragment(gmsh, solid, placed, lineage, owners, label="the part"):
    """
    ({name: [face tags]}, [lines]) - the names of a placed part found again on
    `solid` after it was fragmented with its neighbours (stage 6b, Gate's
    ruling 3).

    A neighbour's fragment is not an edit of the part: a name stated on the
    part alone still means that face, and the fragment only says which pieces
    of it are now shared. `placed` is {name: [signature]} - each named face as
    OpenCASCADE gave it once the part was placed, before the fragment;
    `lineage` {(name, index): [face tags]}, what the fragment's own out-map
    says each became; `owners` {solid tag: body name}.

    A face the placed signature still finds, once, was not split. One it finds
    nowhere was: its pieces are the out-map's, taken only if every piece is a
    face of this solid and together they are the face's whole area - measured,
    because the out-map of a face the fragment did NOT touch is empty or names
    some other face (stage 6b, measured). A piece another body also owns is
    the interface; the rest keep the name, and a line says how much went. A
    name whose whole face became shared is refused by name: nothing is held on
    a face two bodies share. Anything else is refused, never guessed.
    """
    present = {tag: signature(gmsh, tag) for tag in faces_of(gmsh, solid)}
    size = size_of(gmsh, solid)
    named, said = {}, []
    for name in sorted(placed):
        kept, kept_area, shared_area, whole, sharers = [], 0.0, 0.0, 0.0, set()
        for index, sig in enumerate(placed[name]):
            whole += sig["area"]
            close = [tag for tag, theirs in present.items()
                     if apart(sig, theirs, size) <= MATCH_TOLERANCE]
            if len(close) > 1:
                raise CadError(
                    f"{label}: the face named {name!r} - {_said(sig)} - is "
                    f"matched by {len(close)} faces of the part among its "
                    f"neighbours. Two coincident faces cannot be told apart by "
                    f"what they are, so the name is refused rather than given "
                    f"to one.")
            pieces = close or list(lineage.get((name, index)) or ())
            if not close:
                stray = [tag for tag in pieces if tag not in present]
                total = math.fsum(present[tag]["area"] for tag in pieces
                                  if tag in present)
                if not pieces or stray or \
                        abs(total - sig["area"]) > MATCH_TOLERANCE * size ** 2:
                    raise CadError(
                        f"{label}: the face named {name!r} - {_said(sig)} - is "
                        f"not in the part as it stands among its neighbours, "
                        f"and what OpenCASCADE says it became is not all of it"
                        f" ({total * 1e6:.6g} mm2 of {sig['area'] * 1e6:.6g}). "
                        f"The name is refused rather than given to part of a "
                        f"face.")
            for tag in pieces:
                up, _down = gmsh.model.getAdjacencies(2, tag)
                others = {owners.get(int(u)) for u in up if int(u) != solid}
                area = present[tag]["area"]
                if others:
                    shared_area += area
                    sharers |= {str(o) for o in others if o}
                else:
                    kept.append(tag)
                    kept_area += area
        if not kept:
            raise CadError(
                f"{label}: the face named {name!r} is, all of it, the face it "
                f"shares with {', '.join(sorted(sharers)) or 'a neighbour'} "
                f"where they are placed. Nothing is held on a face two bodies "
                f"share - it is inside the solve. Take the name off, or place "
                f"the two apart.")
        named[name] = sorted(kept)
        if shared_area > 0:
            said.append(
                f"{label}: {name}: {kept_area * 1e6:.6g} of {whole * 1e6:.6g} "
                f"mm2 kept; {shared_area * 1e6:.6g} mm2 is the interface with "
                f"{', '.join(sorted(sharers))}.")
    return named, said


_MEETING = {}          # (digest, names) -> pairs, so a dialog asks once


def meeting_names(params, label="the part"):
    """
    [(name, name)] for every two of a part's names with faces that meet - along
    an edge, or at a corner.

    What `g4volmesh.faces_meet` tells of a box from its names, asked here of
    OpenCASCADE's topology, because a part's names say nothing about where
    they are. No mesh is made. It lets two held faces that meet at two
    temperatures be refused while they are being typed; the mesh's own nodes
    stay the judge when it is solved, as they are for a box.
    """
    key = (source_digest(params, label),
           json.dumps(params.get("faces") or {}, sort_keys=True))
    if key not in _MEETING:
        gmsh = _gmsh()
        start_gmsh(gmsh)
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.model.add("meeting")
            solids = bring_in(gmsh, params, label)
            if len(solids) != 1:
                raise CadError(f"{label}: its part file holds {len(solids)} "
                               f"solids; one body is one solid here")
            named = named_faces(gmsh, solids[0], params.get("faces") or {},
                                label)
            # Down to the points: two faces that share a corner and no edge
            # share a node of any mesh, and a node has one value. Asked of
            # curves alone, two opposite flanks of a pyramid passed the typed
            # check and were refused at the solve (second review, H2).
            around = {}
            for name, tags in named.items():
                for tag in tags:
                    for dim, part in gmsh.model.getBoundary(
                            [(2, tag)], combined=False, oriented=False,
                            recursive=True):
                        around.setdefault((dim, abs(part)), set()).add(name)
            _MEETING[key] = sorted({tuple(sorted((a, b)))
                                    for names in around.values()
                                    for a in names for b in names if a < b})
        finally:
            gmsh.finalize()
    return list(_MEETING[key])


# -- a part to look at, and names given by pointing -------------------------------

def surface(params, label="the part", fineness=40.0):
    """
    The part's outside as triangles, each knowing which face it is a piece of.

        {"points": [(x, y, z)], "triangles": [(i, j, k)], "face": [index],
         "faces": [signature], "meets": {frozenset((a, b))}, "size": metres,
         "volume_m3": ..., "outward": True,
         "edges": [{"signature": ..., "points": [[x, y, z]], "seam": bool}]}

    For drawing a part and pointing at it, nothing else: gmsh's own surface
    mesh, at a size of the part's diagonal over `fineness` and finer where it
    curves. `face` indexes `faces`, which is in gmsh's tag order for this call -
    an index is this call's, like a tag, and is never stored. `meets` is which
    faces share an edge, asked of OpenCASCADE's topology.

    `outward` says whether the triangles are wound outward, which is what lets
    a view drop the far side of the part without a volume mesh. Measured on
    gmsh 4.15.2: they are - the divergence theorem over them gives the part's
    volume to the faceting. It is checked again here each time, against
    OpenCASCADE's volume, and said rather than assumed.

    `edges` is every edge of the solid as it stands, for drawing and picking
    one (door E, R-193): its signature, the points it is drawn through, and
    `seam` - True for a seam (one face on both sides) and for a pole (no
    length), which nothing rounds, so a view can grey them. Display only.
    """
    gmsh = _gmsh()
    start_gmsh(gmsh)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("surface")
        solids = bring_in(gmsh, params, label)
        if len(solids) != 1:
            raise CadError(f"{label}: its part file holds {len(solids)} solids; "
                           f"one body is one solid here")
        solid = solids[0]
        size = size_of(gmsh, solid)
        tags = faces_of(gmsh, solid)
        index = {tag: i for i, tag in enumerate(tags)}
        edges = {}
        for tag in tags:
            # to the points: faces that share only a corner share a node
            for dim, part in gmsh.model.getBoundary(
                    [(2, tag)], combined=False, oriented=False, recursive=True):
                edges.setdefault((dim, abs(part)), set()).add(index[tag])
        meets = {frozenset((a, b)) for around in edges.values()
                 for a in around for b in around if a < b}
        lines = []
        for edge in edges_of(gmsh, solid):
            sig = edge_signature(gmsh, edge)
            up, _down = gmsh.model.getAdjacencies(1, edge)
            pole = sig["length"] <= MATCH_TOLERANCE * size
            lines.append({"signature": sig,
                          "points": _edge_points(gmsh, edge, sig, size,
                                                 fineness, pole),
                          "seam": pole or len({int(f) for f in up}
                                              & set(tags)) == 1})
        gmsh.option.setNumber("Mesh.MeshSizeMax", size / float(fineness))
        gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 16)
        try:
            gmsh.model.mesh.generate(2)
        except Exception as error:
            # gmsh's words, with the body's name (core finding F-9, R-194)
            raise CadError(f"{label}: gmsh could not mesh its surface to draw "
                           f"it - {error}") from None
        node_tags, coordinates, _ = gmsh.model.mesh.getNodes()
        place = {int(tag): i for i, tag in enumerate(node_tags)}
        points = [tuple(float(c) for c in coordinates[3 * i:3 * i + 3])
                  for i in range(len(node_tags))]
        triangles, face = [], []
        for tag in tags:
            kinds, _ids, corners = gmsh.model.mesh.getElements(2, tag)
            for kind, connectivity in zip(kinds, corners):
                if int(kind) != 2:
                    continue
                for i in range(len(connectivity) // 3):
                    triangles.append(tuple(place[int(node)] for node in
                                           connectivity[3 * i:3 * i + 3]))
                    face.append(index[tag])
        volume = float(gmsh.model.occ.getMass(3, solid))
        enclosed = math.fsum(_signed(points[a], points[b], points[c])
                             for a, b, c in triangles)
        return {"points": points, "triangles": triangles, "face": face,
                "faces": [signature(gmsh, tag) for tag in tags],
                "meets": meets, "size": size, "volume_m3": volume,
                "outward": abs(enclosed - volume) <= 0.05 * volume,
                "edges": lines}
    finally:
        gmsh.finalize()


def _edge_points(gmsh, tag, sig, size, fineness, pole):
    """The points an edge is drawn through: a line's two ends; a curve at
    equal steps of its parameter, four steps to a drawing mesh size (the
    diagonal over `fineness`) of its length and never fewer than 8; a pole
    the one point it is."""
    if pole:
        return [[float(c) for c in sig["centre"]]]
    low, high = gmsh.model.getParametrizationBounds(1, tag)
    low, high = float(low[0]), float(high[0])
    steps = 1 if sig["type"] == "Line" else max(
        8, math.ceil(4.0 * float(fineness) * sig["length"] / size))
    flat = gmsh.model.getValue(1, tag, [low + (high - low) * i / steps
                                        for i in range(steps + 1)])
    return [[float(c) for c in flat[3 * i:3 * i + 3]]
            for i in range(steps + 1)]


def _signed(a, b, c):
    """A sixth of a . (b x c): this triangle's share of the enclosed volume."""
    return (a[0] * (b[1] * c[2] - b[2] * c[1])
            - a[1] * (b[0] * c[2] - b[2] * c[0])
            + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0


class Naming:
    """
    The names on one part's faces while somebody is giving them.

    No window and no mesher in it: faces are this session's indexes into
    `faces` (as `surface` hands them over), and what comes out is the record a
    `cad` volume keeps - each name as the signatures of its faces. A dialog
    drives it by index; so does a test.

    A record read in is matched by the one rule (`matched`). A name that no
    longer fits the part is not dropped and not re-bound: it is set aside in
    `refused` with the reason, for the person to give again or let go.
    """

    def __init__(self, faces, stated=None, size=1.0, label="the part"):
        self.faces = list(faces)
        self.size = float(size)
        self.label = label
        self.names = {}             # name -> [face index], in the order given
        self.refused = {}           # name -> why it was set aside on reading
        self.renamed = {}           # name as it was read -> what it is now
        present = dict(enumerate(self.faces))
        for name in sorted(stated or {}, key=str):
            try:
                found = matched(present, {name: stated[name]}, self.size, label)
            except CadError as error:
                self.refused[str(name)] = str(error)
                continue
            taken = [i for i in found[name] if self.owner(i) is not None]
            if taken:
                # Both are set aside, which is the mesher's rule. Keeping
                # whichever name sorts first would be a choice made by how
                # names sort, and this codebase has been bitten by that twice.
                other = self.owner(taken[0])
                why = (f"{label}: one face - {_said(self.faces[taken[0]])} - "
                       f"is named both {other!r} and {name!r}, and a face "
                       f"answers to one name. Both are set aside: give the "
                       f"face to the one that is meant.")
                self.refused[other] = why
                self.refused[name] = why
                del self.names[other]
                continue
            self.names[name] = list(found[name])

    def owner(self, face):
        """The name this face answers to, or None."""
        for name, members in self.names.items():
            if face in members:
                return name
        return None

    def add(self, name):
        name = usable_name((name or "").strip(), self.label)
        if name in self.names:
            raise CadError(f"{self.label}: there is already a name {name!r}")
        self.names[name] = []
        self.refused.pop(name, None)
        return name

    def rename(self, old, new):
        new = usable_name((new or "").strip(), self.label)
        if old not in self.names:
            raise CadError(f"{self.label}: there is no name {old!r}")
        if new != old and new in self.names:
            raise CadError(f"{self.label}: there is already a name {new!r}")
        # What it was called when this began, for whoever holds a condition
        # on the old word: {name as read: name now}.
        first = next((was for was, now in self.renamed.items() if now == old),
                     old)
        self.renamed[first] = new
        self.names = {(new if name == old else name): members
                      for name, members in self.names.items()}
        return new

    def remove(self, name):
        self.names.pop(name, None)
        self.refused.pop(name, None)

    def give(self, face, name):
        """Put a face under a name. Says what happened, for the dialog to show.

        A face that answers to another name is *moved*, and said to be: a
        person who points at a face and says what it is means it, and leaving
        it under both would be the one state a record refuses.
        """
        if name not in self.names:
            raise CadError(f"{self.label}: there is no name {name!r}")
        if not 0 <= face < len(self.faces):
            raise CadError(f"{self.label}: there is no face {face}")
        before = self.owner(face)
        if before == name:
            return f"{_said(self.faces[face])} is already {name!r}"
        if before is not None:
            self.names[before].remove(face)
        self.names[name].append(face)
        if before is not None:
            left = ("" if self.names[before] else
                    f", which leaves {before!r} with no face")
            return (f"moved from {before!r} to {name!r}: "
                    f"{_said(self.faces[face])}{left}")
        return f"{name!r} now covers {_said(self.faces[face])}"

    def take(self, face):
        """Take a face out of whatever name it answers to."""
        before = self.owner(face)
        if before is None:
            return "that face has no name"
        self.names[before].remove(face)
        return f"taken out of {before!r}: {_said(self.faces[face])}"

    def toggle(self, face, name):
        """What a click on a face does: in if it was out, out if it was in."""
        return (self.take(face) if self.owner(face) == name
                else self.give(face, name))

    def meeting(self, meets):
        """Pairs of names with faces that share an edge, from `surface`'s."""
        pairs = set()
        for pair in meets:
            a, b = tuple(pair)
            first, second = self.owner(a), self.owner(b)
            if first and second and first != second:
                pairs.add(tuple(sorted((first, second))))
        return sorted(pairs)

    def record(self):
        """{name: [signatures]} as a `cad` volume keeps it, or CadError."""
        empty = [name for name, members in self.names.items() if not members]
        if empty:
            raise CadError(
                f"{self.label}: {', '.join(repr(n) for n in empty)} "
                f"cover{'s' if len(empty) == 1 else ''} no face. Give "
                f"{'it' if len(empty) == 1 else 'each'} a face or remove "
                f"{'it' if len(empty) == 1 else 'them'}: a name with nothing "
                f"under it is a boundary condition on nowhere.")
        return {name: [dict(self.faces[i]) for i in sorted(members)]
                for name, members in self.names.items()}


# -- on its own ------------------------------------------------------------------

def declared_unit(path):
    """The length unit a STEP file says it is in, read from its text.

    For the person, beside the box in metres: OpenCASCADE applies it, and this
    only says which it found. '' for a file that is not STEP or says nothing
    this recognises.
    """
    if os.path.splitext(path)[1].lower() not in (".step", ".stp"):
        return ""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError:
        return ""
    compact = "".join(text.split()).upper()
    at = compact.find("LENGTH_UNIT()")
    if at < 0:
        return ""
    # The entity the unit sits in: from the '(' before it to the ';' after.
    start, end = compact.rfind("=", 0, at), compact.find(";", at)
    entity = compact[start:end if end > 0 else None]
    if "CONVERSION_BASED_UNIT" in entity:
        quoted = entity.split("CONVERSION_BASED_UNIT('")[1].split("'")[0]
        return quoted.lower()
    for prefix, name in ((".MILLI.", "millimetre"), (".CENTI.", "centimetre"),
                         (".MICRO.", "micrometre"), ("$", "metre")):
        if f"SI_UNIT({prefix},.METRE.)" in entity:
            return name
    return ""


def describe(path, unit=None):
    """
    The record of a part as it is now: what a `cad` volume's params hold, and
    beside it every face's signature for whoever is about to name some.

        record, faces = g4cad.describe("bracket.step")

    `record` has no names yet. `faces` is [(tag, signature)] in tag order - the
    tags are for this call's caller to point at, and are never stored.
    """
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise CadError(f"there is no file at {path}")
    params = {"file": path, "digest": digest(path)}
    if unit is not None:
        params["unit"] = unit
    gmsh = _gmsh()
    start_gmsh(gmsh)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("part")
        solids = bring_in(gmsh, params, os.path.basename(path))
        if len(solids) != 1:
            raise CadError(
                f"{os.path.basename(path)} holds {len(solids)} solids. One "
                f"body is one solid; `describe_all` brings an assembly in as "
                f"several bodies and the faces they share.")
        solid = solids[0]
        faces = [(tag, signature(gmsh, tag)) for tag in faces_of(gmsh, solid)]
        record = {
            "file": path.replace("\\", "/"),
            "digest": params["digest"],
            # `unit` is one this module applied, so only a BREP has it. What a
            # STEP declares OpenCASCADE applied, and it is kept as read, for
            # the person: the box beside it is what either comes to in metres.
            **({"unit": unit} if unit is not None else
               {"declared_unit": declared_unit(path)}),
            "box_m": [float(c) for c in gmsh.model.getBoundingBox(3, solid)],
            "volume_m3": float(gmsh.model.occ.getMass(3, solid)),
            "area_m2": math.fsum(sig["area"] for _tag, sig in faces),
            "faces": {},
        }
    finally:
        gmsh.finalize()
    return record, faces


def interface_name(first, second):
    """What the face two bodies share is called until somebody calls it
    something else: their two names, in the order they sort. Not the order the
    bodies were imported in, listed in, or tagged in - a boundary condition
    that refers to it has to find the same face in a file written before and
    after any of those changed."""
    return "|".join(sorted((str(first), str(second))))


def describe_all(path, unit=None):
    """
    Every solid of a file, as bodies, and the faces they share.

        bodies, interfaces = g4cad.describe_all("wall.step")

    `bodies` is [(name, record, faces)] - `record` as `describe` makes one,
    with `solid` saying which solid of the file it is; `name` from the CAD where
    the file names its parts (a STEP PRODUCT's name survives gmsh's import, a
    face's does not), else ''. `interfaces` is [{"between": (i, j), "faces":
    [signature]}], `i` and `j` indexing `bodies`. A file of one solid gives one
    body whose record has no `solid`, exactly as `describe` does.
    """
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise CadError(f"there is no file at {path}")
    params = {"file": path, "digest": digest(path)}
    if unit is not None:
        params["unit"] = unit
    gmsh = _gmsh()
    start_gmsh(gmsh)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("assembly")
        solids = bring_in(gmsh, params, os.path.basename(path))
        bodies = []
        for solid in solids:
            faces = [(tag, signature(gmsh, tag)) for tag in faces_of(gmsh, solid)]
            record = {
                "file": path.replace("\\", "/"), "digest": params["digest"],
                **({"unit": unit} if unit is not None else
                   {"declared_unit": declared_unit(path)}),
                **measured(gmsh, solid), "faces": {}}
            if len(solids) > 1:
                record["solid"] = solid_signature(gmsh, solid)
            said = str(gmsh.model.getEntityName(3, solid) or "").split("/")[-1]
            if said.startswith("Open CASCADE STEP translator"):
                said = ""           # the writer's default, not somebody's name
            bodies.append((said, record, faces))
        interfaces = [
            {"between": (solids.index(a), solids.index(b)),
             "faces": [signature(gmsh, tag) for tag in tags]}
            for (a, b), tags in sorted(shared_faces(gmsh, solids).items())]
    finally:
        gmsh.finalize()
    return bodies, interfaces


def describe_placed(volumes, by_name=None):
    """
    The faces parts of separate files share where they are placed:
    [{"between": (name, name), "faces": [signature]}], in metres, placed.

    Each part is brought in by itself, placed (`placement`, `place`), and all
    are fragmented together - what `g4volmesh.mesh_together` does before it
    meshes - so an interface stated from this is the face the mesh will share.
    A part that overlaps another rather than touching it is refused by name.
    The interface is where the parts stand: move one and it is a different
    face, found again from here (stage 6b).
    """
    gmsh = _gmsh()
    volumes = list(volumes)
    start_gmsh(gmsh)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("placed")
        solids = {}
        for volume in volumes:
            name = str(volume.get("name"))
            brought = bring_in(gmsh, volume.get("params") or {}, name)
            if len(brought) != 1:
                raise CadError(
                    f"{name}: its file holds {len(brought)} solids. Parts "
                    f"placed one by one are one solid each; a file of several "
                    f"is described with `describe_all`, where it puts them.")
            (solid,) = brought
            rotation, origin = placement(volume, by_name, name)
            place(gmsh, [(3, solid)], rotation, origin, name)
            solids[name] = solid
        order = list(solids)
        _made, lineage = gmsh.model.occ.fragment(
            [(3, solids[name]) for name in order], [])
        gmsh.model.occ.synchronize()
        after = {}
        for index, name in enumerate(order):
            pieces = [tag for dim, tag in lineage[index] if dim == 3]
            if len(pieces) != 1:
                raise CadError(
                    f"{name}: where it is placed it overlaps another body - the "
                    f"fragment makes {len(pieces)} solids of it. Parts that "
                    f"share a face touch; they do not share volume.")
            same = [other for other, tag in after.items() if tag == pieces[0]]
            if same:
                # Two parts standing in exactly one place fragment into ONE
                # solid, one piece each - which the count above cannot see.
                raise CadError(
                    f"{name}: where it is placed it fills the very space "
                    f"{same[0]} fills - the fragment makes one solid of the "
                    f"two. Parts that share a face touch; they do not share "
                    f"volume.")
            after[name] = pieces[0]
        names = {tag: name for name, tag in after.items()}
        return [{"between": tuple(sorted((names[a], names[b]))),
                 "faces": [signature(gmsh, tag) for tag in tags]}
                for (a, b), tags in sorted(shared_faces(gmsh, list(after.values())).items())]
    finally:
        gmsh.finalize()


def describe_boolean(recipe, label="the body"):
    """
    The record of a body made of others, and its faces for naming.

        record, faces = g4cad.describe_boolean(
            {"op": "cut", "of": plate, "with": [hole]})

    As `describe` makes one for a file, with the recipe where the file would
    be. No face has a name: the faces of what was cut, fused or intersected
    are new faces, and whoever made the body says what they are for.
    """
    params = {"boolean": recipe}
    gmsh = _gmsh()
    start_gmsh(gmsh)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("made")
        solid = bring_in(gmsh, params, label)[0]
        faces = [(tag, signature(gmsh, tag)) for tag in faces_of(gmsh, solid)]
        record = {"boolean": json.loads(json.dumps(recipe)),
                  "digest": source_digest(params, label),
                  **measured(gmsh, solid), "faces": {}}
    finally:
        gmsh.finalize()
    return record, faces


def describe_profile(profile, label="the body"):
    """
    The record of a body drawn as a profile, and its faces for naming.

        record, faces = g4cad.describe_profile(
            {"outline": [...], "pull": {"length": 0.01}})

    As `describe_boolean` makes one for a recipe. No face has a name: whoever
    drew the body says what its faces are for.
    """
    params = {"profile": profile}
    gmsh = _gmsh()
    start_gmsh(gmsh)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("drawn")
        solid = bring_in(gmsh, params, label)[0]
        faces = [(tag, signature(gmsh, tag)) for tag in faces_of(gmsh, solid)]
        record = {"profile": json.loads(json.dumps(profile)),
                  "digest": source_digest(params, label),
                  **measured(gmsh, solid), "faces": {}}
    finally:
        gmsh.finalize()
    return record, faces


def describe_edges(recipe, label="the body"):
    """
    The record of a body whose chosen edges are rounded or bevelled, and its
    faces for naming (door E, R-192).

        record, faces = g4cad.describe_edges(
            {"op": "round", "of": block, "which": [edge], "size": 0.002})

    As `describe_boolean` makes one for a recipe. No face has a name: the
    faces of a round or a bevel are new faces, and whoever made the body says
    what they are for.
    """
    params = {"edges": recipe}
    gmsh = _gmsh()
    start_gmsh(gmsh)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("rounded")
        solid = bring_in(gmsh, params, label)[0]
        faces = [(tag, signature(gmsh, tag)) for tag in faces_of(gmsh, solid)]
        record = {"edges": json.loads(json.dumps(recipe)),
                  "digest": source_digest(params, label),
                  **measured(gmsh, solid), "faces": {}}
    finally:
        gmsh.finalize()
    return record, faces

