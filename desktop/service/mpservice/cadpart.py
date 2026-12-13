"""
A part from a STEP or BREP file, through the core's own doors (g4cad).

    look(path, unit=None)        what the file holds, before anything is added:
                                 each solid's size in mm, volume, faces; the unit
                                 the file declares (STEP) or the one stated (BREP);
                                 the faces its solids share
    add(session, path, ...)      the file's solids as bodies, written as the old
                                 app's import dialog writes them (g4cadui.py
                                 l.646-690): shape "cad", unit "m", params = the
                                 core's record, pos + pos_unit, empty; the faces
                                 two solids of one file share as stated interfaces
                                 (g4spatialpage.py l.3021-3025)
    surface(session, name)       the part's outside as triangles, for the 3D view
                                 only (g4cad.surface): never a solving mesh

Nothing here measures geometry: OpenCASCADE does, through gmsh, inside the
core's functions. The file is referenced where it is and never copied (g4cad's
rule); a study saved beside it writes the path relative to itself
(session.py, g4cad.written).
"""

import copy
import os
import threading

from . import units
from .geometry import (EMPTY, _fresh_problems, _name_problem, _position, _taken, core_text, grow_world,
                       refuse)
from .texts import app

READABLE = (".step", ".stp", ".brep", ".brp")
UNITLESS = (".brep", ".brp")
_SURFACES = {}          # (digest, unit or "", solid signature or "") -> surface, this process only
_SURFACE_KEEP = 16
# gmsh is one process-wide state that each g4cad call initialises and
# finalises, so one call at a time in the whole process; and the service never calls gmsh itself (a unit it set
# would outlive the call). Every g4cad door here runs under this lock.
_GMSH = threading.Lock()


class _gmsh_call:
    """One g4cad call: under the lock, and with this process's own PATH put back after it.

    Measured 2 Dec (scratchpad gmsh_path_probe.py): the first g4cad.describe_all in a process cut the
    process's PATH, the one CreateProcess searches, from 1312 characters to 316 (ending in a stray
    "C:\\Program Files\\d"); os.environ kept the old value, so shutil.which still found git while
    starting it failed. Every later start by name in the service (git, a solver) then failed."""

    def __enter__(self):
        _GMSH.acquire()
        self.saved = _process_path()
        return self

    def __exit__(self, *exc):
        try:
            if self.saved is not None and _process_path() != self.saved:
                _set_process_path(self.saved)
        finally:
            _GMSH.release()
        return False


def _process_path():
    if os.name != "nt":
        return None
    import ctypes
    size = ctypes.windll.kernel32.GetEnvironmentVariableW("PATH", None, 0)
    if not size:
        return None
    buf = ctypes.create_unicode_buffer(size)
    ctypes.windll.kernel32.GetEnvironmentVariableW("PATH", buf, size)
    return buf.value


def _set_process_path(value):
    import ctypes
    ctypes.windll.kernel32.SetEnvironmentVariableW("PATH", value)


def _g4cad():
    import g4cad
    return g4cad


def _file(path):
    path = os.path.abspath(str(path or "").strip() or ".")
    ext = os.path.splitext(path)[1].lower()
    if ext not in READABLE:
        refuse("bad_file", app("cad.file.not_readable", file=os.path.basename(path),
                               kinds=", ".join(READABLE)))
    if not os.path.isfile(path):
        refuse("bad_file", app("cad.file.missing", file=path))
    return path, ext in UNITLESS


def _unit(unitless, unit):
    if not unitless:
        # a STEP file declares its own length unit and OpenCASCADE applies it (g4cad.bring_in l.497-503)
        if unit not in (None, ""):
            refuse("bad_unit", app("cad.unit.step_declares"))
        return None
    if unit in (None, ""):
        return None
    if unit not in _g4cad().UNIT_M:
        refuse("bad_unit", app("unit.unknown", unit=unit, units=", ".join(_g4cad().UNIT_M)))
    return unit


def _described(path, unit):
    g4cad = _g4cad()
    try:
        with _gmsh_call():
            return g4cad.describe_all(path, unit=unit)
    except g4cad.CadError as error:
        refuse("cad_refused", core_text(str(error), "g4cad.describe_all"))


def _safe(name):
    """g4cadui._safe_name (l.834-840), as the core's import names a part: letters, digits and underscores, not
    starting on a digit - a given name too, so a part from a file is named the same way here as there."""
    cleaned = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in str(name or "")).strip("_")
    if cleaned and cleaned[0].isdigit():
        cleaned = "m" + cleaned
    return cleaned


def _names(stem, bodies):
    """g4cadui.CadImportDialog.names: the file's own name for a solid where it
    has one, else the given name and its place in the file."""
    stem = _safe(stem)
    if len(bodies) == 1:
        return [stem]
    return [_safe(said) or f"{stem}_{i}" for i, (said, _r, _f) in enumerate(bodies, start=1)]


def look(path, unit=None):
    path, unitless = _file(path)
    unit = _unit(unitless, unit)
    stem = os.path.splitext(os.path.basename(path))[0]
    if unitless and unit is None:
        # a BREP carries no unit: the person says it before anything is measured
        return {"file": path.replace("\\", "/"), "name": _safe(stem), "needs_unit": True,
                "units": list(_g4cad().UNIT_M), "solids": [], "shared": [],
                "unit": {"declared": None, "stated": None},
                "words": app("cad.unit.brep_needs")}
    bodies, shared = _described(path, unit)
    names = _names(stem, bodies)
    solids = []
    for name, (said, record, faces) in zip(names, bodies):
        box = record["box_m"]
        kinds = {}
        for _tag, sig in faces:
            kind = str(sig.get("type", "")).lower()
            kinds[kind] = kinds.get(kind, 0) + 1
        solids.append({"name": name, "name_in_file": said or None,
                       "size_mm": [(box[i + 3] - box[i]) * 1e3 for i in range(3)],
                       "box_m": list(box), "volume_cm3": record["volume_m3"] * 1e6,
                       "faces": len(faces), "face_kinds": kinds})
    first = bodies[0][1]
    return {"file": path.replace("\\", "/"), "name": _safe(stem), "needs_unit": False,
            "units": list(_g4cad().UNIT_M) if unitless else [],
            "unit": {"declared": first.get("declared_unit") or None, "stated": first.get("unit")},
            "solids": solids,
            "shared": [{"between": [names[i], names[j]],
                        "area_mm2": sum(sig["area"] for sig in entry["faces"]) * 1e6}
                       for entry in shared for i, j in [entry["between"]]],
            # a STEP carries its own unit; only a unit the person chose (a BREP's) is worth a second look
            "words": app("cad.look.check_size") if unitless else None}


def add(session, path, name=None, unit=None, position=None, pos_unit="cm", mother="World"):
    """The file's solids as bodies, empty, at `position` (where the file's
    origin goes). Several solids move together: one place, no turn (a turn is
    set afterwards on each, as for any part)."""
    import g4placement
    g4cad = _g4cad()
    spec = session.spec
    path, unitless = _file(path)
    unit = _unit(unitless, unit)
    if unitless and unit is None:
        refuse("bad_unit", app("cad.unit.brep_needs"))
    try:
        pos_unit = units.length_unit(pos_unit or "cm")
    except units.UnitError as error:
        refuse("bad_unit", app("unit.unknown", unit=error.unit, units=", ".join(error.units)))
    mother = mother or "World"
    if mother not in (["World"] + session.described_names()):
        refuse("bad_mother", app("error.not_a_body", name=mother))
    bodies, shared = _described(path, unit)
    stem = name if name not in (None, "") else os.path.splitext(os.path.basename(path))[0]
    names = _names(stem, bodies)
    taken = _taken(spec)
    for n in names:
        problem = _name_problem(spec, n)
        if problem:
            refuse("bad_name", problem)
    clashes = [n for n in names if n in taken]
    if clashes or len(set(names)) != len(names):
        refuse("bad_name", app("cad.name.taken", names=", ".join(clashes or names)))
    where = _position(position, pos_unit)
    volumes = [{"name": n, "shape": "cad", "unit": "m", "params": copy.deepcopy(record),
                "material": EMPTY, "mother": mother, "pos": dict(where), "pos_unit": pos_unit,
                "color": "0.55 0.60 0.66 0.55", "sensitive": False}
               for n, (_said, record, _faces) in zip(names, bodies)]
    interfaces = [{"name": g4cad.interface_name(names[i], names[j]),
                   "between": sorted((names[i], names[j])),
                   "faces": list(entry["faces"]), "conformal": True}
                  for entry in shared for i, j in [entry["between"]]]
    candidate = copy.deepcopy(spec.config)
    for volume in volumes:
        g4placement.add_described(candidate, volume)
    fresh = _fresh_problems(spec, candidate)
    if fresh:
        refuse("geometry_refused", core_text(fresh[0], "g4gen._validate"))
    for volume in volumes:
        g4placement.add_described(spec.config, volume)
    if interfaces:
        spec.config.setdefault("interfaces", []).extend(interfaces)
    spec.sync_regions()
    grow_world(spec)
    session.changed()
    return names


OPERATIONS = ("cut", "fuse", "common")
OPERAND_SHAPES = ("box", "tube", "sphere")


def _operand(given, index, label):
    """One piece of a recipe as the core keeps it (g4cadui.CombineDialog.operand): a volume of the app's own
    shapes, whole, with its pos in the made part's own frame and no mother."""
    from .geometry import params_from_size
    given = dict(given or {})
    shape = given.get("shape")
    if shape not in OPERAND_SHAPES:
        refuse("bad_shape", app("cad.operand.shape", n=index + 1, shapes=", ".join(OPERAND_SHAPES)))
    try:
        unit = units.length_unit(given.get("unit") or "cm")
        pos_unit = units.length_unit(given.get("pos_unit") or unit)
    except units.UnitError as error:
        refuse("bad_unit", app("unit.unknown", unit=error.unit, units=", ".join(error.units)))
    volume = {"name": f"{label}_{index + 1}", "shape": shape, "params": params_from_size(shape, given.get("size")),
              "unit": unit, "pos": _position(given.get("position"), pos_unit), "pos_unit": pos_unit}
    turn = given.get("rotation")
    if turn:
        g4cad = _g4cad()
        try:
            g4cad._turn(turn, volume["name"], "a rotation")
        except g4cad.CadError as error:
            refuse("bad_rotation", core_text(str(error), "g4cad._turn"))
        volume["rotation"] = {"axis": [float(a) for a in turn.get("axis") or []], "angle": float(turn.get("angle"))}
    return volume


def _free(spec, stem):
    taken = _taken(spec)
    if stem not in taken:
        return stem
    n = 2
    while f"{stem}_{n}" in taken:
        n += 1
    return f"{stem}_{n}"


FACES = {"x-": (0, -1), "x+": (0, 1), "y-": (1, -1), "y+": (1, 1), "z-": (2, -1), "z+": (2, 1)}
AXES = {"x": 0, "y": 1, "z": 2}
RULES = ("on", "spread", "centred_on", "through")


def _half_m(piece):
    """A piece's half extents in metres, about its centre, unturned: a tube's axis is z."""
    from .geometry import params_from_size
    scale = units.LENGTH[units.length_unit(piece.get("unit") or "cm")]
    p = params_from_size(piece.get("shape"), piece.get("size"))
    if piece.get("shape") == "box":
        return [p["half_x"] * scale, p["half_y"] * scale, p["half_z"] * scale]
    if piece.get("shape") == "tube":
        return [p["rmax"] * scale, p["rmax"] * scale, p["half_z"] * scale]
    return [p["rmax"] * scale] * 3


def _resolve(of, with_):
    """The pieces with their rules worked out: a position the person described, not gave, is
    computed here, never by the model, and marked so (source "rule").

        on: {piece: "of" | i, face}   rests on that piece's face, centred on it in the other two axes
        spread: {count, along}        with `on`: `count` copies spread along that axis of the face, the first
                                      and the last flush with its edges, equal gaps between
        centred_on: "of" | i          the same centre as that piece
        through: true                 with `centred_on`, a tube along z: as long as that piece is thick, and
                                      a tenth more each side, so a cut goes right through

    Returns (of, [with pieces], [{role, index, template, position, length}]) - `template` the index of the
    piece as given (spread makes several of one), `position`/`length` whether a rule computed them."""
    pieces = [dict(of or {})] + [dict(p or {}) for p in (with_ or [])]
    for i, piece in enumerate(pieces):
        if piece.get("rotation") and any(k in piece for k in RULES):
            refuse("bad_rule", app("cad.rule.turned", n=i + 1))
    centres = {}

    def centre_of(ref, asking):
        if ref == "of":
            index = 0
        elif isinstance(ref, int) and not isinstance(ref, bool):
            index = ref + 1                 # a "with" piece as given: 0 is the first of them
        else:
            refuse("bad_rule", app("cad.rule.no_target", n=asking + 1, ref=str(ref)))
        if index >= len(pieces) or index == asking or index not in centres or pieces[index].get("rotation"):
            refuse("bad_rule", app("cad.rule.no_target", n=asking + 1, ref=str(ref)))
        return index

    out, plan = [], []
    for i, piece in enumerate(pieces):
        scale = units.LENGTH[units.length_unit(piece.get("pos_unit") or piece.get("unit") or "cm")]
        computed = {"position": False, "length": False}
        if "spread" in piece and "on" not in piece:
            refuse("bad_rule", app("cad.rule.spread_needs_on", n=i + 1))
        if "on" in piece or "centred_on" in piece:
            ref = centre_of((piece.get("on") or {}).get("piece") if "on" in piece else piece.get("centred_on"), i)
            target, half_t = centres[ref], _half_m(pieces[ref])
            if piece.get("through"):
                if piece.get("shape") != "tube" or "centred_on" not in piece:
                    refuse("bad_rule", app("cad.rule.through", n=i + 1))
                size = dict(piece.get("size") or {})
                size["length"] = 2 * half_t[2] * 1.2 / units.LENGTH[units.length_unit(piece.get("unit") or "cm")]
                piece["size"] = size
                computed["length"] = True
            half = _half_m(piece)
            centre = list(target)
            places = [centre]
            if "on" in piece:
                face = (piece.get("on") or {}).get("face")
                if face not in FACES:
                    refuse("bad_rule", app("cad.rule.face", n=i + 1, face=str(face)))
                axis, sign = FACES[face]
                centre[axis] = target[axis] + sign * (half_t[axis] + half[axis])
                spread = piece.get("spread")
                if spread:
                    along = AXES.get(str(spread.get("along")))
                    count = spread.get("count")
                    if along is None or along == axis or not isinstance(count, int) or count < 2:
                        refuse("bad_rule", app("cad.rule.spread", n=i + 1))
                    room = 2 * half_t[along] - count * 2 * half[along]
                    if room < -1e-12:
                        refuse("bad_rule", app("cad.rule.no_room", n=i + 1, count=count))
                    first = target[along] - half_t[along] + half[along]
                    step = (2 * half_t[along] - 2 * half[along]) / (count - 1)
                    places = []
                    for k in range(count):
                        c = list(centre)
                        c[along] = first + k * step
                        places.append(c)
            computed["position"] = True
        else:
            pos = piece.get("position") or {}
            places = [[float(pos.get(a, 0.0)) * scale for a in "xyz"]]
        centres[i] = places[0]
        for c in places:
            copy_ = {k: v for k, v in piece.items() if k not in RULES}
            if computed["position"]:
                copy_["position"] = {a: round(c[n] / scale, 12) for n, a in enumerate("xyz")}
                copy_["pos_unit"] = units.length_unit(piece.get("pos_unit") or piece.get("unit") or "cm")
            out.append(copy_)
            plan.append({"template": i, "position": computed["position"], "length": computed["length"]})
    for n, entry in enumerate(plan):
        entry.update(role="of" if n == 0 else "with", index=n - 1 if n else None)
    return out[0], out[1:], plan


def add_combined(session, name=None, op="fuse", of=None, with_=None, position=None, pos_unit="cm",
                 mother="World"):
    """See _combine; the part's name."""
    return _combine(session, name, op, of, with_, position, pos_unit, mother)[0]


def _combine(session, name=None, op="fuse", of=None, with_=None, position=None, pos_unit="cm",
             mother="World"):
    """A part made of others: pieces of the app's own shapes, cut, fused or intersected by
    OpenCASCADE through the core's recipe (g4cad.describe_boolean), written as the old app's Combine writes it
    (g4cadui.py l.818-830): shape "cad", unit "m", params = the recipe's record, empty. The pieces' positions are
    in the part's own frame; `position` is where that frame's origin goes. The core judges the solid: a cut that
    leaves two pieces, or pieces that do not touch, is refused in its own words."""
    import g4placement
    g4cad = _g4cad()
    spec = session.spec
    if op not in OPERATIONS:
        refuse("bad_op", app("cad.combine.op", op=str(op), ops=", ".join(OPERATIONS)))
    pieces = list(with_ or [])
    if not of or not pieces:
        refuse("bad_recipe", app("cad.combine.two"))
    try:
        pos_unit = units.length_unit(pos_unit or "cm")
    except units.UnitError as error:
        refuse("bad_unit", app("unit.unknown", unit=error.unit, units=", ".join(error.units)))
    mother = mother or "World"
    if mother not in (["World"] + session.described_names()):
        refuse("bad_mother", app("error.not_a_body", name=mother))
    if name not in (None, ""):
        name = _safe(name)
        problem = _name_problem(spec, name)
        if problem:
            refuse("bad_name", problem)
        if name in _taken(spec):
            refuse("bad_name", app("cad.name.taken", names=name))
    else:
        name = _free(spec, "Combined")
    for i, piece in enumerate([of] + pieces):        # a shape and a size before any rule reads them
        if (piece or {}).get("shape") not in OPERAND_SHAPES:
            refuse("bad_shape", app("cad.operand.shape", n=i + 1, shapes=", ".join(OPERAND_SHAPES)))
    of, pieces, plan = _resolve(of, pieces)
    recipe = {"op": op, "of": _operand(of, 0, name),
              "with": [_operand(p, i + 1, name) for i, p in enumerate(pieces)]}
    try:
        with _gmsh_call():
            record, _faces = g4cad.describe_boolean(recipe, name)
    except g4cad.CadError as error:
        refuse("cad_refused", core_text(str(error), "g4cad.describe_boolean"))
    volume = {"name": name, "shape": "cad", "unit": "m", "params": record, "material": EMPTY, "mother": mother,
              "pos": _position(position, pos_unit), "pos_unit": pos_unit,
              "color": "0.55 0.60 0.66 0.55", "sensitive": False}
    candidate = copy.deepcopy(spec.config)
    g4placement.add_described(candidate, volume)
    fresh = _fresh_problems(spec, candidate)
    if fresh:
        refuse("geometry_refused", core_text(fresh[0], "g4gen._validate"))
    g4placement.add_described(spec.config, volume)
    spec.sync_regions()
    grow_world(spec)
    session.changed()
    return name, plan


def _box_size(piece):
    """A file's piece: its box as OpenCASCADE measured it, in the piece's own unit (m)."""
    box = (piece.get("params") or {}).get("box_m")
    return {a: float(box[i + 3]) - float(box[i]) for i, a in enumerate("xyz")} if box and len(box) == 6 else None


def recipe_of(volume):
    """The recipe of a part made of others as the card reads it: each piece's shape, full sizes, unit,
    position in the part's own frame and turn; None for a part from a file."""
    from .geometry import size_from_params
    from . import partsteps
    recipe = (volume.get("params") or {}).get("boolean")
    if not isinstance(recipe, dict):
        return None
    # steps nested from the left (partsteps) read as one list of pieces, each with its own operation
    pieces = partsteps.chain(recipe) or [(None, recipe.get("of"))] + [(recipe.get("op"), p)
                                                                       for p in recipe.get("with") or []]
    out = []
    for index, (op, piece) in enumerate(pieces):
        piece, role = piece or {}, "with" if index else "of"
        pos = piece.get("pos") or {}
        out.append({"index": index, "role": role, "op": op, "shape": piece.get("shape"),
                    "size": size_from_params(piece.get("shape"), piece.get("params") or {}) or _box_size(piece),
                    "file": os.path.basename(str((piece.get("params") or {}).get("file") or "")) or None,
                    "unit": piece.get("unit", "cm"),
                    "position": {"x": float(pos.get("x", 0.0)), "y": float(pos.get("y", 0.0)),
                                 "z": float(pos.get("z", 0.0)), "unit": piece.get("pos_unit", "cm")},
                    "rotation": copy.deepcopy(piece.get("rotation")) if piece.get("rotation") else None,
                    "sources": {}})
    ops = {p["op"] for p in out[1:]}
    return {"op": recipe.get("op") if len(ops) < 2 else "mixed", "operands": out}


def surface(session, name):
    """The part's outside as triangles, in metres, in the part's own frame
    (its file's origin at 0): the view puts that origin at the body's centre_m
    and turns it by its rotation, as every reader places a CAD part
    (g4cad.placement). Cached per file digest in this process."""
    import g4placement
    g4cad = _g4cad()
    spec = session.spec
    volume = next((v for v in g4placement.volumes(spec.config) if v.get("name") == name), None)
    if volume is None:
        refuse("not_a_body", app("error.not_a_body", name=name))
    if volume.get("shape") not in g4cad.SHAPES:
        refuse("not_a_part", app("cad.surface.not_a_part", name=name))
    params = volume.get("params") or {}
    solid = params.get("solid")
    key = (str(params.get("digest") or ""), str(params.get("unit") or ""),
           repr(sorted(solid.items())) if isinstance(solid, dict) else "")
    return {"name": name, **_triangles(params, name, key)}


def triangles(record, label):
    """A described part's outside as triangles, before it is in the study (partsteps.preview)."""
    return _triangles(record, label, (str(record.get("digest") or ""), "", ""))


def _triangles(params, name, key):
    g4cad = _g4cad()
    got = _SURFACES.get(key) if key[0] else None
    if got is None:
        try:
            with _gmsh_call():
                raw = g4cad.surface(params, name)
        except g4cad.CadError as error:
            refuse("cad_refused", core_text(str(error), "g4cad.surface"))
        got = {"points": [[round(c, 7) for c in p] for p in raw["points"]],
               "triangles": [list(t) for t in raw["triangles"]],
               # for drawing only: a face index is this call's; volume and area shown anywhere come
               # from the part's record (describe), never from these triangles, so neither is passed on here
               "face": list(raw["face"]), "outward": bool(raw["outward"]),
               # every edge for drawing and picking one (door E): its signature exactly as the core gave it
               # (it is how the core finds the edge again), its points in metres; a seam or a pole is not rounded
               "edges": [{"signature": e["signature"], "points": [[round(c, 7) for c in p] for p in e["points"]],
                          "seam": bool(e["seam"])} for e in raw.get("edges") or []]}
        if key[0]:
            if len(_SURFACES) >= _SURFACE_KEEP:
                _SURFACES.pop(next(iter(_SURFACES)))
            _SURFACES[key] = got
    return got
