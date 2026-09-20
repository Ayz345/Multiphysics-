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

gmsh is imported only when a part is actually opened, as in `g4volmesh`.
"""

import hashlib
import math
import os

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
    place = os.path.normpath(os.path.abspath(written))
    if not os.path.isfile(place):
        raise CadError(
            f"{label}: its part file is not at {place}. A study refers to its "
            f"part where it is and does not carry a copy, so move the part "
            f"with the study, put it back, or import it again.")
    return place


def written_path(path, folder):
    """How a study saved in `folder` writes this part's path.

    Relative when the part is in that folder or below it, so the two move
    together; as it stands otherwise. Forward slashes, so a file written on
    one system reads on another.
    """
    path = os.path.abspath(path)
    try:
        relative = os.path.relpath(path, os.path.abspath(folder))
    except ValueError:              # another drive
        return path.replace("\\", "/")
    if relative.startswith(".."):
        return path.replace("\\", "/")
    return relative.replace("\\", "/")


def _parts_of(model):
    """The `cad` volumes of a model as a study file holds it."""
    geometry = (model or {}).get("geometry") or {}
    return [volume for volume in geometry.get("volumes") or []
            if isinstance(volume, dict) and volume.get("shape") in SHAPES
            and isinstance(volume.get("params"), dict)]


def resolved(model, folder):
    """Turn each part's path into the file it means, in place. Returns `model`.

    Called where a study or a model is read from `folder`: a path written
    relative is relative to the file that holds it, and to nothing else.
    """
    for volume in _parts_of(model):
        file = str(volume["params"].get("file") or "")
        if file and not os.path.isabs(file):
            volume["params"]["file"] = os.path.normpath(
                os.path.join(os.path.abspath(folder), file)).replace("\\", "/")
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
    for volume in model["geometry"]["volumes"]:
        if volume in _parts_of(model):
            volume = dict(volume, params=dict(volume["params"]))
            file = str(volume["params"].get("file") or "")
            if file:
                volume["params"]["file"] = written_path(file, folder)
        volumes.append(volume)
    return out


def changed(params, label="the part"):
    """Whether the file is no longer the one the record describes."""
    return digest(locate(params, label)) != params.get("digest")


# -- in an open gmsh session ---------------------------------------------------

def bring_in(gmsh, params, label="the part"):
    """
    Import the part into the current gmsh model, in metres. Its solids' tags.

    The target unit is set every time: OpenCASCADE keeps the last one for the
    life of the process, so "unset" means whatever ran before.
    """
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
        gmsh.model.occ.importShapes(scratch or path)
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
    solids = [tag for dim, tag in gmsh.model.getEntities(3)]
    if not solids:
        raise CadError(
            f"{label}: {os.path.basename(path)} holds no solid. A surface or a "
            f"wireframe has no interior to fill with elements.")
    return solids


_UNIT_TOKEN = {"mm": ".MILLI.", "cm": ".CENTI."}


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
        gmsh.write(scratch)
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


def size_of(gmsh, solid):
    """The solid's bounding-box diagonal: the length differences are judged by."""
    low_x, low_y, low_z, high_x, high_y, high_z = \
        gmsh.model.getBoundingBox(3, solid)
    return math.sqrt((high_x - low_x) ** 2 + (high_y - low_y) ** 2
                     + (high_z - low_z) ** 2)


def apart(first, second, size):
    """How far two signatures are from one face, as a fraction of `size`."""
    if first.get("type") != second.get("type"):
        return math.inf
    size = max(float(size), 1e-300)
    worst = abs(first["area"] - second["area"]) / size ** 2
    for key in ("centre", "box"):
        if len(first[key]) != len(second[key]):
            return math.inf
        worst = max(worst, max(abs(a - b) for a, b in
                               zip(first[key], second[key])) / size)
    return worst


def _said(sig):
    x, y, z = sig["centre"]
    return (f"a {sig['type'].lower()} of {sig['area']:.6g} m2 centred at "
            f"({x:.6g}, {y:.6g}, {z:.6g}) m")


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


def named_faces(gmsh, solid, stated, label="the part"):
    """
    {name: [face tags]} for every name the record states, found on this solid.

    Each stored face must match exactly one face of the solid, and a face
    answers to one name. Anything else is refused by name - nothing is bound to
    the nearest face, because a boundary condition on the wrong surface is an
    answer to a different problem with nothing to show for it.
    """
    if not isinstance(stated, dict):
        raise CadError(f"{label}: `faces` maps a name to the faces it covers")
    size = size_of(gmsh, solid)
    present = {tag: signature(gmsh, tag) for tag in faces_of(gmsh, solid)}
    named, owner = {}, {}
    for name in sorted(stated):
        members = stated[name]
        if not isinstance(name, str) or not name.strip():
            raise CadError(f"{label}: a face's name is a word, not {name!r}")
        if name in RESERVED:
            raise CadError(
                f"{label}: {name!r} is what a box, a tube or a sphere calls one "
                f"of its own faces, and which of those meet is told from the "
                f"name. Call a part's face something else - what it is for, "
                f"say.")
        if not isinstance(members, (list, tuple)) or not members:
            raise CadError(f"{label}: the name {name!r} covers no face")
        tags = []
        for sig in members:
            _well_formed(name, sig, label)
            ranked = sorted((apart(sig, theirs, size), tag)
                            for tag, theirs in present.items())
            close = [tag for distance, tag in ranked
                     if distance <= MATCH_TOLERANCE]
            if len(close) > 1:
                raise CadError(
                    f"{label}: the face named {name!r} - {_said(sig)} - is "
                    f"matched by {len(close)} faces of the part as it is now. "
                    f"Two coincident faces cannot be told apart by what they "
                    f"are, so the name is refused rather than given to one.")
            if not close:
                nearest = ""
                if ranked and math.isfinite(ranked[0][0]):
                    nearest = (f" The nearest is {_said(present[ranked[0][1]])}"
                               f", {ranked[0][0]:.2g} of the part's size away.")
                raise CadError(
                    f"{label}: the face named {name!r} - {_said(sig)} - is not "
                    f"in the part as it is now.{nearest} A face whose area or "
                    f"centre an edit has moved is a different face: name it "
                    f"again on the part as it stands.")
            tag = close[0]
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
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("part")
        solids = bring_in(gmsh, params, os.path.basename(path))
        if len(solids) != 1:
            raise CadError(
                f"{os.path.basename(path)} holds {len(solids)} solids. One "
                f"body is one solid here; an assembly is imported as several "
                f"bodies with their interfaces, which is not built yet.")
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
