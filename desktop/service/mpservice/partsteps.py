"""
A part built step by step: an ordered list of steps, each a shape of
the app's own, joined to, cut out of or kept in common with what the steps
before it made. The core's recipe holds one operation, and an operand may be a
recipe itself (g4cad.bring_in), so a list of steps is that recipe nested from
the left. OpenCASCADE builds and measures it, inside g4cad.describe_boolean.

    a step    {id, name, shape, op, size, unit, position, rotation, through, pattern, file}
        shape     box | tube | sphere, or file: the one solid of a STEP file (file: {path, unit}), which stands
                  where its file's origin goes; its size is read, never given
        op        None for the first step (what the part starts from), else fuse | cut | common
        position  the step's centre in the part's own frame, in `unit`
        through   a cut tube: as long as it needs to be to go right through the steps before it
        pattern   None, or its copies:
                  {kind: "row", along, count, pitch}   pitch None: spread evenly over the first step's length
                                                       (a joined shape flush with both ends; a cut with half a
                                                       gap left at each end); else copies `pitch` apart, the
                                                       first where the step stands
                  {kind: "ring", count}                turned about the first step's centre, around z
                  {kind: "mirror", x, y}               across the first step's middle

Two more kinds of step, through the core's doors P and E (g4cad):

    a sketch  {..., shape: "sketch", op, sketch: {plane, shapes, make}}
        plane     {origin: [x, y, z], u: [..], v: [..]} in the part's frame, in `unit`; u and v square to each other,
                  the drawing's own x and y; its normal is u x v
        shapes    {kind: "path", points: [[u, v]], arcs: {"i": [u, v]}, closed}   piece i from points[i] to the next,
                                                                                  an arc through arcs[i] where given
                  {kind: "rect", x, y, w, h}   its centre and its full sides
                  {kind: "circle", x, y, r}
                  the loop of the largest area is the outline, the others its holes (the core judges them: holes
                  inside, nothing crossing)
        make      {kind: "pull", length, side}   side 1 along the normal, -1 against it (into the part: a cut's)
                  {kind: "turn", axis, angle}    axis "u", "v" (the drawing's own axes through its origin) or
                                                 {shape, piece}: a straight piece of the drawing; angle in degrees
        through   a cut pulled against the normal: as long as it needs to be to go right through the steps before it
    an edge step  {..., shape: "round" | "bevel", op: None, size: {r}, edges: [signature]}
        edges     each as the core's surface() gave it for the solid the steps before it make: {type, length,
                  centre, box} in metres in the part's frame; the core finds each again exactly once or refuses

The steps are kept with the study (session.part_steps), because a rule worked
out into places cannot be read back from the recipe. A part whose recipe is
not the one its kept steps make (it was edited elsewhere) is read from its
recipe, each piece a step, without rules.
"""

import copy
import json
import math
import re

from . import cadpart, core, units
from .geometry import (EMPTY, _apply_volume, _description_of, _fresh_problems, _interfaces_follow, _name_problem,
                       _position, _taken, core_text, grow_world, params_from_size, refuse, size_from_params)
from .session import ServiceError
from .texts import app

SHAPES = cadpart.OPERAND_SHAPES
OPS = cadpart.OPERATIONS
FILE = "file"
SKETCH = "sketch"
EDGE_SHAPES = ("round", "bevel")
KINDS = ("row", "ring", "mirror")
MOST = 200            # copies a step may make: each is a piece OpenCASCADE joins or cuts
KEYS = ("id", "name", "shape", "op", "size", "unit", "position", "rotation", "through", "pattern", "file", "sketch",
        "edges")
_FILES = {}           # (path, unit, modified, bytes) -> the core's record of the file's one solid, this process only


# ---------------------------------------------------------------------------
# a step as it is kept
# ---------------------------------------------------------------------------

def clean(steps):
    """The steps as they are kept: known keys, numbers as numbers; refused in words, by step."""
    if not isinstance(steps, list) or not steps:
        refuse("no_steps", app("steps.none"))
    out, seen = [], set()
    for n, given in enumerate(steps):
        if not isinstance(given, dict):
            refuse("bad_step", app("steps.bad", n=n + 1))
        sid = str(given.get("id") or f"s{n + 1}")
        if sid in seen:
            refuse("bad_step", app("steps.bad", n=n + 1))
        seen.add(sid)
        shape = given.get("shape")
        if shape not in SHAPES + (FILE, SKETCH) + EDGE_SHAPES:
            refuse("bad_shape", app("cad.operand.shape", n=n + 1, shapes=", ".join(SHAPES)), step=sid)
        try:
            unit = units.length_unit(given.get("unit") or "mm")
        except units.UnitError as error:
            refuse("bad_unit", app("unit.unknown", unit=error.unit, units=", ".join(error.units)), step=sid)
        if shape in EDGE_SHAPES:
            out.append(_edge_step(given, sid, n, unit))
            continue
        op = given.get("op") if n else None
        if n and op not in OPS:
            refuse("bad_op", app("cad.combine.op", op=str(op), ops=", ".join(OPS)), step=sid)
        if shape == SKETCH:
            sketch = _sketch(given.get("sketch"), sid, op)
            out.append({"id": sid, "name": str(given.get("name") or "").strip() or sid, "shape": shape, "op": op,
                        "size": {}, "unit": unit,
                        "position": dict(zip("xyz", sketch["plane"]["origin"])), "rotation": None,
                        "through": bool(given.get("through")) and op == "cut" and sketch["make"]["kind"] == "pull"
                        and sketch["make"]["side"] < 0,
                        "pattern": None, "file": None, "sketch": sketch, "edges": None})
            continue
        size = dict(given.get("size") or {})
        if given.get("through") and shape == "tube":
            size.setdefault("length", 1.0)         # worked out (_through)
        file = None
        try:
            if shape == FILE:
                given_file = given.get("file") or {}
                path, unitless = cadpart._file(given_file.get("path"))
                file = {"path": path.replace("\\", "/"), "unit": cadpart._unit(unitless, given_file.get("unit"))}
                box = _record(file)["box_m"]
                params, read = {}, {k: round((box[i + 3] - box[i]) / units.LENGTH[unit], 6)
                                    for i, k in enumerate("xyz")}
            else:
                params = params_from_size(shape, size)
                read = size_from_params(shape, params)
            position = _position(given.get("position"), unit)
        except ServiceError as error:
            raise ServiceError(error.code, error.text, dict(error.data, step=sid))
        step = {"id": sid, "name": str(given.get("name") or "").strip() or sid, "shape": shape, "op": op,
                "size": read, "unit": unit, "position": position, "rotation": None,
                "through": bool(given.get("through")) and op == "cut" and shape == "tube", "pattern": None, "file": file,
                "sketch": None, "edges": None}
        turn = given.get("rotation")
        if turn and n and float(turn.get("angle") or 0.0):
            try:
                cadpart._g4cad()._turn(turn, step["name"], "a rotation")
            except cadpart._g4cad().CadError as error:
                refuse("bad_rotation", core_text(str(error), "g4cad._turn"), step=sid)
            step["rotation"] = {"axis": [float(a) for a in turn["axis"]], "angle": float(turn["angle"])}
        if given.get("pattern") and n:
            step["pattern"] = _pattern(given["pattern"], sid, n)
            if shape == FILE and step["pattern"]["kind"] == "mirror":
                # a file's solid is not its own mirror image, and a recipe's piece is only moved and turned
                refuse("bad_pattern", app("steps.file.mirror", name=step["name"]), step=sid)
        out.append(step)
    return out


def _record(file):
    """The core's record of a file's one solid (g4cad.describe_all), kept while the file does not change."""
    import os
    stat = os.stat(file["path"])
    key = (file["path"], file["unit"], stat.st_mtime_ns, stat.st_size)
    if key not in _FILES:
        bodies, _shared = cadpart._described(file["path"], file["unit"])
        if len(bodies) != 1:
            refuse("bad_file", app("steps.file.one", file=os.path.basename(file["path"]), count=len(bodies)))
        _FILES[key] = bodies[0][1]
    return copy.deepcopy(_FILES[key])


def _pattern(given, sid, n):
    bad = app("steps.pattern.bad", n=n + 1)
    kind = given.get("kind")
    if kind not in KINDS:
        refuse("bad_pattern", bad, step=sid)
    if kind == "mirror":
        x, y = bool(given.get("x")), bool(given.get("y"))
        if not (x or y):
            refuse("bad_pattern", bad, step=sid)
        return {"kind": kind, "x": x, "y": y}
    count = given.get("count")
    if isinstance(count, bool) or not isinstance(count, int) or not 2 <= count <= MOST:
        refuse("bad_pattern", app("steps.pattern.count", most=MOST), step=sid)
    if kind == "ring":
        return {"kind": kind, "count": count}
    along = given.get("along") or "x"
    pitch = given.get("pitch")
    if along not in cadpart.AXES:
        refuse("bad_pattern", bad, step=sid)
    if pitch is not None:
        try:
            pitch = units.number(pitch)
        except (TypeError, ValueError):
            refuse("bad_pattern", bad, step=sid)
        if not pitch:
            refuse("bad_pattern", bad, step=sid)
    return {"kind": kind, "along": along, "count": count, "pitch": pitch}


# ---------------------------------------------------------------------------
# a sketch, and an edge step
# ---------------------------------------------------------------------------

def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _vec(given, size):
    if not isinstance(given, (list, tuple)) or len(given) != size:
        return None
    try:
        out = [float(units.number(c)) for c in given]
    except (TypeError, ValueError):
        return None
    return out if all(math.isfinite(c) for c in out) else None


def _sketch(given, sid, op):
    """A sketch as it is kept: its plane, its shapes and how it is made, every number a number. What is drawn is
    judged by the core; only what cannot be read as a drawing is refused here."""
    bad = lambda: refuse("bad_sketch", app("steps.sketch.bad"), step=sid)      # noqa: E731
    if not isinstance(given, dict):
        bad()
    plane = given.get("plane") or {}
    origin, u, v = _vec(plane.get("origin"), 3), _vec(plane.get("u"), 3), _vec(plane.get("v"), 3)
    if None in (origin, u, v):
        bad()
    lu, lv = math.sqrt(sum(c * c for c in u)), math.sqrt(sum(c * c for c in v))
    if lu < 1e-12 or lv < 1e-12:
        bad()
    u, v = [c / lu for c in u], [c / lv for c in v]
    if abs(sum(a * b for a, b in zip(u, v))) > 1e-9:
        bad()
    shapes = []
    for s in given.get("shapes") or []:
        kind = (s or {}).get("kind")
        if kind == "rect":
            x, y, w, h = (s.get(k) for k in ("x", "y", "w", "h"))
            if not all(_finite(c) for c in (x, y, w, h)) or w <= 0 or h <= 0:
                bad()
            shapes.append({"kind": kind, "x": float(x), "y": float(y), "w": float(w), "h": float(h)})
        elif kind == "circle":
            x, y, r = (s.get(k) for k in ("x", "y", "r"))
            if not all(_finite(c) for c in (x, y, r)) or r <= 0:
                bad()
            shapes.append({"kind": kind, "x": float(x), "y": float(y), "r": float(r)})
        elif kind == "path":
            points = [_vec(p, 2) for p in s.get("points") or []]
            arcs = {}
            for k, p in (s.get("arcs") or {}).items():
                if not str(k).isdigit() or _vec(p, 2) is None:
                    bad()
                arcs[str(int(k))] = _vec(p, 2)
            if len(points) < 2 or None in points or any(int(k) >= len(points) for k in arcs):
                bad()
            if not s.get("closed"):
                refuse("sketch_open", app("steps.sketch.open"), step=sid)
            shapes.append({"kind": kind, "points": points, "arcs": arcs, "closed": True})
        else:
            bad()
    if not shapes:
        refuse("sketch_empty", app("steps.sketch.empty"), step=sid)
    make = given.get("make") or {}
    if make.get("kind") == "pull":
        length = make.get("length")
        if not _finite(length) or length <= 0:
            bad()
        side = -1 if (make.get("side") if make.get("side") is not None else (-1 if op == "cut" else 1)) < 0 else 1
        make = {"kind": "pull", "length": float(length), "side": side}
    elif make.get("kind") == "turn":
        angle, axis = make.get("angle"), make.get("axis")
        if not _finite(angle) or not 0 < angle <= 360:
            bad()
        if isinstance(axis, dict):
            axis = {"shape": axis.get("shape"), "piece": axis.get("piece")}
            if not all(isinstance(axis[k], int) and not isinstance(axis[k], bool) for k in axis):
                bad()
        elif axis not in ("u", "v"):
            bad()
        make = {"kind": "turn", "axis": axis, "angle": float(angle)}
    else:
        bad()
    out = {"plane": {"origin": origin, "u": u, "v": v}, "shapes": shapes, "make": make}
    if make["kind"] == "turn" and isinstance(make["axis"], dict):
        _axis_line(out, sid)            # a piece that is no straight line is refused now
    return out


def _edge_step(given, sid, n, unit):
    shape = given.get("shape")
    if not n:
        refuse("edges_first", app("steps.edges.first"), step=sid)
    size = dict(given.get("size") or {})
    try:
        r = float(units.number(size.get("r")))
    except (TypeError, ValueError):
        r = float("nan")
    if not math.isfinite(r) or r <= 0:
        refuse("bad_size", app("steps.edges.size"), step=sid)
    edges = given.get("edges")
    if not isinstance(edges, list) or not edges:
        refuse("edges_none", app("steps.edges.none"), step=sid)
    kept = []
    for e in edges:
        if not isinstance(e, dict) or not isinstance(e.get("type"), str) or not _finite(e.get("length")) \
                or _vec(e.get("centre"), 3) is None or _vec(e.get("box"), 6) is None:
            refuse("bad_edge", app("steps.edges.bad"), step=sid)
        kept.append({"type": e["type"], "length": float(e["length"]), "centre": _vec(e["centre"], 3),
                     "box": _vec(e["box"], 6)})
    return {"id": sid, "name": str(given.get("name") or "").strip() or sid, "shape": shape, "op": None,
            "size": {"r": r}, "unit": unit, "position": {"x": 0.0, "y": 0.0, "z": 0.0}, "rotation": None,
            "through": False, "pattern": None, "file": None, "sketch": None, "edges": kept}


def _circumcentre(a, m, b):
    d = 2 * (a[0] * (m[1] - b[1]) + m[0] * (b[1] - a[1]) + b[0] * (a[1] - m[1]))
    if abs(d) < 1e-12:
        return None
    k = lambda p: p[0] ** 2 + p[1] ** 2       # noqa: E731
    return [(k(a) * (m[1] - b[1]) + k(m) * (b[1] - a[1]) + k(b) * (a[1] - m[1])) / d,
            (k(a) * (b[0] - m[0]) + k(m) * (a[0] - b[0]) + k(b) * (m[0] - a[0])) / d]


def _arc_through(a, m, b):
    """(centre, signed sweep in radians from a to b passing m) or None for three points on a line."""
    c = _circumcentre(a, m, b)
    if c is None:
        return None
    f = lambda p: math.atan2(p[1] - c[1], p[0] - c[0])      # noqa: E731
    turn = 2 * math.pi
    at_m, at_b = (f(m) - f(a)) % turn, (f(b) - f(a)) % turn
    return c, (at_b if at_m <= at_b else at_b - turn)


def _pieces(shape):
    """A shape's pieces in drawing order, in its unit: ("line", p, q), ("arc", p, centre, q, sweep) or
    ("circle", centre, r)."""
    if shape["kind"] == "circle":
        return [("circle", [shape["x"], shape["y"]], shape["r"])]
    if shape["kind"] == "rect":
        a, b, x, y = shape["w"] / 2, shape["h"] / 2, shape["x"], shape["y"]
        p = [[x - a, y - b], [x + a, y - b], [x + a, y + b], [x - a, y + b]]
        return [("line", p[i], p[(i + 1) % 4]) for i in range(4)]
    points, out = shape["points"], []
    for i, a in enumerate(points):
        b = points[(i + 1) % len(points)]
        through = shape["arcs"].get(str(i))
        arc = _arc_through(a, through, b) if through else None
        out.append(("line", a, b) if arc is None else ("arc", a, arc[0], b, arc[1]))
    return out


def _samples(piece, n=24):
    if piece[0] == "line":
        return [piece[1], piece[2]]
    if piece[0] == "circle":
        (cx, cy), r = piece[1], piece[2]
        return [[cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)] for i in range(n)]
    _k, a, c, _b, sweep = piece
    r, start = math.dist(a, c), math.atan2(a[1] - c[1], a[0] - c[0])
    return [[c[0] + r * math.cos(start + sweep * i / n), c[1] + r * math.sin(start + sweep * i / n)]
            for i in range(n + 1)]


def _area(points):
    return 0.5 * sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(points, points[1:] + points[:1]))


def _loops(sketch):
    """[(pieces, |area|)] with the outline first: the loop of the largest area."""
    loops = []
    for shape in sketch["shapes"]:
        pieces = _pieces(shape)
        ring = [p for piece in pieces for p in _samples(piece)[:-1 if piece[0] != "circle" else None]]
        loops.append((pieces, abs(_area(ring))))
    first = max(range(len(loops)), key=lambda i: loops[i][1])
    return [loops[first]] + [loop for i, loop in enumerate(loops) if i != first]


def _axis_line(sketch, sid):
    """The turn's axis in the drawing: (point, unit direction), in its unit."""
    axis = sketch["make"]["axis"]
    if axis == "u":
        return [0.0, 0.0], [1.0, 0.0]
    if axis == "v":
        return [0.0, 0.0], [0.0, 1.0]
    shapes = sketch["shapes"]
    if not 0 <= axis["shape"] < len(shapes):
        refuse("bad_sketch", app("steps.sketch.axis"), step=sid)
    pieces = _pieces(shapes[axis["shape"]])
    if not 0 <= axis["piece"] < len(pieces) or pieces[axis["piece"]][0] != "line":
        refuse("bad_sketch", app("steps.sketch.axis"), step=sid)
    _k, p, q = pieces[axis["piece"]]
    length = math.dist(p, q)
    if length < 1e-12:
        refuse("bad_sketch", app("steps.sketch.axis"), step=sid)
    return list(p), [(q[0] - p[0]) / length, (q[1] - p[1]) / length]


def _normal(plane):
    u, v = plane["u"], plane["v"]
    return [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]


def _flipped(sketch):
    """A pull against the normal is a pull along it in a frame turned half round the drawing's x: its y and its
    normal change sign, and the profile's y with them."""
    make = sketch["make"]
    return make["kind"] == "pull" and make["side"] < 0


def _frame(sketch):
    """The rotation of the profile's own frame into the part's: columns u, +-v, +-n (SciPy)."""
    import numpy
    from scipy.spatial.transform import Rotation
    plane, s = sketch["plane"], -1.0 if _flipped(sketch) else 1.0
    m = numpy.array([plane["u"], [s * c for c in plane["v"]], [s * c for c in _normal(plane)]], dtype=float).T
    return Rotation.from_matrix(m)


def profile(sketch, scale, length=None):
    """The core's profile (door P) of a sketch, in metres in the profile's own frame (`scale`: metres per unit).
    An arc of 120 degrees or more is given as two: the core takes an arc under 180 degrees only."""
    s = -1.0 if _flipped(sketch) else 1.0
    pt = lambda p: [p[0] * scale, s * p[1] * scale]      # noqa: E731
    loops = []
    for pieces, _area_ in _loops(sketch):
        curves = []
        for piece in pieces:
            if piece[0] == "circle":
                curves.append({"circle": [pt(piece[1]), piece[2] * scale]})
            elif piece[0] == "line":
                curves.append({"line": [pt(piece[1]), pt(piece[2])]})
            else:
                _k, a, c, b, sweep = piece
                if abs(sweep) >= math.radians(120):
                    r, start = math.dist(a, c), math.atan2(a[1] - c[1], a[0] - c[0])
                    mid = [c[0] + r * math.cos(start + sweep / 2), c[1] + r * math.sin(start + sweep / 2)]
                    curves += [{"arc": [pt(a), pt(c), pt(mid)]}, {"arc": [pt(mid), pt(c), pt(b)]}]
                else:
                    curves.append({"arc": [pt(a), pt(c), pt(b)]})
        loops.append(curves)
    out = {"outline": loops[0], "holes": loops[1:]}
    make = sketch["make"]
    if make["kind"] == "pull":
        out["pull"] = {"length": (length if length is not None else make["length"]) * scale}
    else:
        point, direction = _axis_line(sketch, None)
        out["turn"] = {"axis": {"point": [point[0] * scale, point[1] * scale], "direction": direction},
                       "angle": make["angle"]}
    return out


def _sketch_points(sketch, length):
    """Points of the solid a sketch makes, in its unit, in the part's frame: enough to hold its box."""
    plane = sketch["plane"]
    o, u, v, n = plane["origin"], plane["u"], plane["v"], _normal(plane)
    flat = [p for pieces, _a in _loops(sketch) for piece in pieces for p in _samples(piece)]
    at = lambda a, b, w: [o[i] + a * u[i] + b * v[i] + w * n[i] for i in range(3)]      # noqa: E731
    make = sketch["make"]
    if make["kind"] == "pull":
        w = make["side"] * length
        return [at(a, b, 0.0) for a, b in flat] + [at(a, b, w) for a, b in flat]
    point, d = _axis_line(sketch, None)
    out = []
    steps = max(2, int(math.ceil(make["angle"] / 15.0)))
    for a, b in flat:
        along = (a - point[0]) * d[0] + (b - point[1]) * d[1]
        foot = [point[0] + along * d[0], point[1] + along * d[1]]
        r = [a - foot[0], b - foot[1]]
        for k in range(steps + 1):
            f = math.radians(make["angle"]) * k / steps
            # turned about the axis: the in-plane part shrinks by cos, the rest goes along the normal
            out.append(at(foot[0] + r[0] * math.cos(f), foot[1] + r[1] * math.cos(f),
                          math.hypot(*r) * math.sin(f) * (1 if d[0] * r[1] - d[1] * r[0] >= 0 else -1)))
    return out


def _sketch_box(step, length):
    scale = _scale(step)
    pts = _sketch_points(step["sketch"], length)
    return ([min(p[i] for p in pts) * scale for i in range(3)], [max(p[i] for p in pts) * scale for i in range(3)])


def _sketch_through(step, done):
    """A through cut's length in its unit: from its plane against the normal, past the far side of the boxes of
    the steps before it, a tenth more."""
    plane, scale = step["sketch"]["plane"], _scale(step)
    o, n = [c * scale for c in plane["origin"]], _normal(plane)
    low = [min(b[0][i] for b in done) for i in range(3)]
    high = [max(b[1][i] for b in done) for i in range(3)]
    far = max(sum((o[i] - c[i]) * n[i] for i in range(3)) for c in
              ([x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])))
    span = max(h - lo for h, lo in zip(high, low))
    if far <= 0:
        refuse("cut_misses", app("steps.cut.misses", name=step["name"]), step=step["id"])
    return (far + 0.1 * span) / scale


# ---------------------------------------------------------------------------
# where the copies stand
# ---------------------------------------------------------------------------

def _scale(step):
    return units.LENGTH[step["unit"]]


def _half(step):
    """Half extents in metres of the unturned shape: a tube's axis is z."""
    if step["shape"] == FILE:
        box = _record(step["file"])["box_m"]
        return [(box[i + 3] - box[i]) / 2 for i in range(3)]
    if step["shape"] == SKETCH:
        low, high = _sketch_box(step, step["sketch"]["make"].get("length"))
        return [(h - lo) / 2 for lo, h in zip(low, high)]
    return cadpart._half_m({"shape": step["shape"], "size": step["size"], "unit": step["unit"]})


def _centre(step):
    return [step["position"][a] * _scale(step) for a in "xyz"]


def _offset(step):
    """From where a step stands to the middle of its box: none for the app's own shapes; a file's origin is
    where its file puts it."""
    if step["shape"] == SKETCH:
        low, high = _sketch_box(step, step["sketch"]["make"].get("length"))
        return [(lo + h) / 2 - c for lo, h, c in zip(low, high, _centre(step))]
    if step["shape"] != FILE:
        return [0.0, 0.0, 0.0]
    box = _record(step["file"])["box_m"]
    return [(box[i + 3] + box[i]) / 2 for i in range(3)]


def _middle(step):
    return [c + o for c, o in zip(_centre(step), _offset(step))]


def _turned(turn):
    from scipy.spatial.transform import Rotation
    if not turn:
        return None
    axis = turn["axis"]
    norm = math.sqrt(sum(a * a for a in axis))
    return Rotation.from_rotvec([a / norm * math.radians(turn["angle"]) for a in axis])


def _stated(rotation):
    """A SciPy rotation as the recipe states one: an axis and degrees; None for no turn."""
    vector = rotation.as_rotvec()
    angle = math.sqrt(sum(float(v) * float(v) for v in vector))
    if angle < 1e-12:
        return None
    return {"axis": [float(v) / angle for v in vector], "angle": math.degrees(angle)}


def _box(step, centre, turn):
    """The box that holds one copy, in metres: (low, high)."""
    half, off = _half(step), _offset(step)
    if turn is not None:
        m = turn.as_matrix()
        half = [sum(abs(float(m[i][j])) * half[j] for j in range(3)) for i in range(3)]
        off = [float(v) for v in turn.apply(off)]
    centre = [c + o for c, o in zip(centre, off)]
    return [c - h for c, h in zip(centre, half)], [c + h for c, h in zip(centre, half)]


def copies(step, first):
    """[(centre in metres, SciPy rotation or None)] - the step and its copies; `first` the part's first step."""
    from scipy.spatial.transform import Rotation
    centre, turn, pattern = _centre(step), _turned(step["rotation"]), step["pattern"]
    if not pattern:
        return [(centre, turn)]
    origin = _middle(first)
    if pattern["kind"] == "row":
        axis, count = cadpart.AXES[pattern["along"]], pattern["count"]
        if pattern["pitch"] is not None:
            places = [centre[axis] + i * pattern["pitch"] * _scale(step) for i in range(count)]
        else:
            low, high = _box(step, centre, turn)
            size, room = high[axis] - low[axis], 2 * _half(first)[axis]
            if count * size > room + 1e-12:
                refuse("no_room", app("steps.pattern.no_room", name=step["name"], count=count), step=step["id"])
            # a place is where the step stands: for a file's solid, not the middle of its box
            start = origin[axis] - room / 2 - ((low[axis] + high[axis]) / 2 - centre[axis])
            if step["op"] == "cut":
                places = [start + room * (i + 0.5) / count for i in range(count)]
            else:
                places = [start + size / 2 + (room - size) * i / (count - 1) for i in range(count)]
        return [([p if k == axis else c for k, c in enumerate(centre)], turn) for p in places]
    if pattern["kind"] == "ring":
        out = []
        for i in range(pattern["count"]):
            about = Rotation.from_rotvec([0.0, 0.0, 2 * math.pi * i / pattern["count"]])
            moved = about.apply([c - o for c, o in zip(centre, origin)])
            own = about if turn is None else about * turn
            out.append(([float(m) + o for m, o in zip(moved, origin)], own if i or turn is not None else None))
        return out
    out = []
    for sx in ((1, -1) if pattern["x"] else (1,)):
        for sy in ((1, -1) if pattern["y"] else (1,)):
            sign = (sx, sy, 1)
            own = turn
            if turn is not None and (sx, sy) != (1, 1):
                # M R M: a box, a tube and a sphere are their own mirror images, so the mirrored copy is turned
                import numpy
                m = numpy.diag(sign).astype(float)
                own = Rotation.from_matrix(m @ turn.as_matrix() @ m)
            out.append(([o + s * (c - o) for c, o, s in zip(centre, origin, sign)], own))
    return out


def _through(step, done):
    """A through cut's length and, for one along z, the z of its centre, in metres: past the boxes of the steps
    before it, a tenth more on each side."""
    low = [min(b[0][i] for b in done) for i in range(3)]
    high = [max(b[1][i] for b in done) for i in range(3)]
    if not step["rotation"]:
        return 1.2 * (high[2] - low[2]), (low[2] + high[2]) / 2
    centre = _centre(step)
    reach = max(math.dist(centre, (x, y, z)) for x in (low[0], high[0]) for y in (low[1], high[1])
                for z in (low[2], high[2]))
    return 2.2 * reach, None


def expand(steps):
    """Every step with its copies worked out: [{step, pieces: [{size, position (in the step's unit), rotation}],
    made: {length, position}}] - `made` what a rule worked out. Refused where a cut meets nothing."""
    out, solid, done = [], [], []       # boxes of what is joined, and of everything before a step
    first = steps[0]
    for step in steps:
        step = copy.deepcopy(step)
        scale = _scale(step)
        if step["shape"] in EDGE_SHAPES:
            out.append({"step": step, "boxes": [], "pieces": [], "made": {"length": False, "position": False}})
            continue
        if step["shape"] == SKETCH:
            make = step["sketch"]["make"]
            length = _sketch_through(step, done) if step["through"] else make.get("length")
            if step["through"]:
                make["length"] = round(length, 9)
            boxes = [_sketch_box(step, length)]
            if step["op"] == "cut" and not any(_meet(boxes[0], s) for s in solid):
                refuse("cut_misses", app("steps.cut.misses", name=step["name"]), step=step["id"])
            out.append({"step": step, "boxes": boxes,
                        "pieces": [{"size": {}, "position": dict(step["position"]),
                                    "rotation": _stated(_frame(step["sketch"]))}],
                        "made": {"length": step["through"], "position": False}})
            if step["op"] in (None, "fuse"):
                solid += boxes
                done += boxes
            continue
        if step["through"]:
            length, middle = _through(step, done)
            step["size"]["length"] = round(length / scale, 9)
            if middle is not None:
                step["position"]["z"] = round(middle / scale, 9)
        places = copies(step, first)
        boxes = [_box(step, c, r) for c, r in places]
        if step["op"] == "cut" and not all(any(_meet(b, s) for s in solid) for b in boxes):
            refuse("cut_misses", app("steps.cut.misses", name=step["name"]), step=step["id"])
        out.append({"step": step, "boxes": boxes,
                    "pieces": [{"size": dict(step["size"]),
                                "position": {a: round(c[i] / scale, 9) for i, a in enumerate("xyz")},
                                "rotation": None if r is None else _stated(r)} for c, r in places],
                    "made": {"length": step["through"], "position": bool(step["pattern"]) or step["through"]}})
        if step["op"] in (None, "fuse"):
            solid += boxes
            done += boxes
    return out


def _meet(a, b):
    return all(a[0][i] < b[1][i] - 1e-12 and b[0][i] < a[1][i] - 1e-12 for i in range(3))


# ---------------------------------------------------------------------------
# the recipe
# ---------------------------------------------------------------------------

ORIGIN = {"x": 0.0, "y": 0.0, "z": 0.0}
DOORS = {"boolean": "describe_boolean", "profile": "describe_profile", "edges": "describe_edges"}


def _operand(entry, piece, name):
    """One piece of a step as a recipe holds it, placed in the part's frame."""
    step = entry["step"]
    if step["shape"] == FILE:
        own = {"shape": "cad", "params": _record(step["file"]), "unit": "m"}
    elif step["shape"] == SKETCH:
        own = {"shape": "cad", "params": {"profile": profile(step["sketch"], _scale(step))}, "unit": "m"}
    else:
        own = {"shape": step["shape"], "params": params_from_size(step["shape"], piece["size"]), "unit": step["unit"]}
    return {"name": name, **own, "pos": dict(piece["position"]), "pos_unit": step["unit"],
            **({"rotation": piece["rotation"]} if piece["rotation"] else {})}


def recipe(expanded, label):
    """(kind, recipe) the core makes the expanded steps by - "boolean", "edges" or "profile" (a lone sketch, in
    its own frame: where it stands is `lone_place`) - or None for one plain step. Steps of one operation in a row
    are one level (what they share is not: `common` with several keeps a level each), the levels nested from the
    left; an edge step takes what the steps before it make as its `of`."""
    number = [0]

    def name():
        number[0] += 1
        return f"{label}_{number[0]}"

    def wrap(kind, value):
        return {"name": name(), "shape": "cad", "params": {kind: value}, "unit": "m", "pos": dict(ORIGIN),
                "pos_unit": "m"}

    first = expanded[0]
    acc, made, last = _operand(first, first["pieces"][0], name()), None, None
    for entry in expanded[1:]:
        step = entry["step"]
        if step["shape"] in EDGE_SHAPES:
            of = wrap("boolean", made) if made is not None else acc
            last = {"op": "round" if step["shape"] == "round" else "bevel", "of": of,
                    "which": copy.deepcopy(step["edges"]), "size": step["size"]["r"] * _scale(step)}
            acc, made = wrap("edges", last), None
            continue
        op = step["op"]
        pieces = [_operand(entry, p, name()) for p in entry["pieces"]]
        if made is not None and made["op"] == op and op != "common":
            made["with"] += pieces
            continue
        if made is not None:
            acc = wrap("boolean", made)
        if op == "common" and len(pieces) > 1:
            # what the part shares with any of the copies: the copies joined first
            pieces = [wrap("boolean", {"op": "fuse", "of": pieces[0], "with": pieces[1:]})]
        made, last = {"op": op, "of": acc, "with": pieces}, None
    if made is not None:
        return "boolean", made
    if last is not None:
        return "edges", last
    if first["step"]["shape"] == SKETCH:
        return "profile", acc["params"]["profile"]
    return None


def lone_place(expanded):
    """Where a lone sketch's own frame stands in the part's: (origin in metres, SciPy rotation)."""
    step = expanded[0]["step"]
    return _centre(step), _frame(step["sketch"])


def _door(kind, value, label):
    g4cad = cadpart._g4cad()
    with cadpart._gmsh_call():
        return getattr(g4cad, DOORS[kind])(value, label)[0]


def describe(steps, label):
    """(expanded, record): the solid OpenCASCADE makes of the steps; record None for one step (a plain shape).
    A refusal names the first step after which there is no one solid."""
    g4cad = cadpart._g4cad()
    expanded = expand(steps)
    made = recipe(expanded, label)
    if made is None:
        only = expanded[0]["step"]
        return expanded, _record(only["file"]) if only["shape"] == FILE else None
    try:
        return expanded, _door(*made, label)
    except g4cad.CadError as error:
        at, said = expanded[-1], error
    for n in range(1, len(expanded)):
        some = recipe(expanded[:n], label)
        if some is None:
            continue
        try:
            _door(*some, label)
        except g4cad.CadError as error:
            at, said = expanded[n - 1], error
            break
    refuse("cad_refused", app("steps.refused", name=at["step"]["name"]), step=at["step"]["id"],
           core=core_text(str(said), f"g4cad.{DOORS[made[0]]}"))


def placed_recipe(expanded, label):
    """(kind, value): the steps' solid where it stands in the part's frame, as a recipe the core reads. A lone
    step's solid (a plain shape, a file's, a sketch's) is seen through `common` with a box around it - the same
    solid, placed. Never written to the study: drawn, picked on, or written out as a file of its own."""
    if len(expanded) > 1:
        return recipe(expanded, label)
    entry = expanded[0]
    low, high = entry["boxes"][0] if entry["boxes"] else _box(entry["step"], _centre(entry["step"]), None)
    pad = 0.1 * max(h - lo for lo, h in zip(low, high)) + 1e-3
    around = {"name": f"{label}_around", "shape": "box", "unit": "m",
              "params": params_from_size("box", {a: high[i] - low[i] + 2 * pad for i, a in enumerate("xyz")}),
              "pos": {a: (low[i] + high[i]) / 2 for i, a in enumerate("xyz")}, "pos_unit": "m"}
    return "boolean", {"op": "common", "of": _operand(entry, entry["pieces"][0], f"{label}_1"), "with": [around]}


def placed_record(expanded, label):
    """The record of the steps' solid where it stands in the part's frame, for drawing and for picking its edges."""
    return _door(*placed_recipe(expanded, label), label)


def _bare(value):
    if isinstance(value, dict):
        return {k: _bare(v) for k, v in value.items() if k != "name"}
    return [_bare(v) for v in value] if isinstance(value, (list, tuple)) else value


def _same(a, b):
    return json.dumps(_bare(a), sort_keys=True) == json.dumps(_bare(b), sort_keys=True)


def chain(made):
    """A nested recipe as its pieces in order: [(op or None, operand)]; None where a piece other than the first
    is a recipe or a file itself (a part this screen did not make and cannot show as steps)."""
    first = made.get("of") or {}

    def piece(p):
        p = p or {}
        return p.get("shape") in SHAPES or (p.get("shape") == "cad" and bool((p.get("params") or {}).get("file"))
                                            and not (p.get("params") or {}).get("solid"))
    if first.get("shape") == "cad" and not piece(first):
        inner = (first.get("params") or {}).get("boolean")
        at = first.get("pos") or {}
        if not isinstance(inner, dict) or first.get("rotation") or any(float(at.get(a) or 0.0) for a in "xyz"):
            return None
        out = chain(inner)
    else:
        out = [(None, first)] if piece(first) else None
    if out is None or any(not piece(p) for p in made.get("with") or []):
        return None
    return out + [(made.get("op"), p) for p in made.get("with") or []]


NAMES = {"box": "steps.name.box", "tube": "steps.name.tube", "sphere": "steps.name.sphere"}


def _read(op, piece, n):
    """One piece of a recipe as a step, in mm."""
    shape = piece.get("shape")
    file, params = None, piece.get("params") or {}
    if shape == "cad":
        shape, file = FILE, {"path": str(params["file"]).replace("\\", "/"), "unit": params.get("unit")}
    k = units.LENGTH[units.length_unit(piece.get("unit") or "cm")] * 1e3
    kp = units.LENGTH[units.length_unit(piece.get("pos_unit") or piece.get("unit") or "cm")] * 1e3
    pos = piece.get("pos") or {}
    turn = piece.get("rotation")
    if file:
        import os
        box = params.get("box_m") or [0.0] * 6
        name = os.path.splitext(os.path.basename(file["path"]))[0]
        size = {a: round((box[i + 3] - box[i]) * 1e3, 6) for i, a in enumerate("xyz")}
    else:
        name = ""               # a piece of a recipe has no name of its own: the window names it in its language
        size = {s: round(v * k, 9) for s, v in size_from_params(shape, params).items()}
    return {"id": f"s{n + 1}", "name": name, "shape": shape, "op": op, "size": size, "file": file,
            "unit": "mm", "position": {a: round(float(pos.get(a) or 0.0) * kp, 9) for a in "xyz"},
            "rotation": copy.deepcopy(turn) if turn and float(turn.get("angle") or 0.0) else None,
            "through": False, "pattern": None}


def of_volume(session, volume):
    """The steps of a written part: the kept ones where they still make its recipe, else read from it; None for
    a part that cannot be shown as steps (a file's, a shape of another kind)."""
    shape = volume.get("shape")
    if shape in SHAPES:
        return [_read(None, dict(volume, pos=None, rotation=None), 0)]
    params = volume.get("params") or {}
    made = params.get("boolean")
    if shape == "cad" and params.get("file") and not params.get("solid"):
        # a file's one solid is a first step to build on; one solid of several is its file's
        return [_read(None, dict(volume, pos=None, rotation=None), 0)]
    kind = next((k for k in DOORS if isinstance(params.get(k), dict)), None)
    if shape != "cad" or kind is None:
        return None
    kept = (session.part_steps or {}).get(volume.get("name"))
    if kept:
        try:
            if _same(recipe(expand(clean(kept)), "p"), (kind, params[kind])):
                return copy.deepcopy(kept)
        except ServiceError:
            pass
    if kind != "boolean":
        return None             # a drawn part, or one with rounded edges, is read from its kept steps only
    pieces = chain(made)
    return None if pieces is None else [_read(op, p, n) for n, (op, p) in enumerate(pieces)]


# ---------------------------------------------------------------------------
# the calls
# ---------------------------------------------------------------------------

def get(session, part):
    _index, volume = _description_of(session.spec, part)
    steps = of_volume(session, volume)
    if steps is None:
        refuse("not_steps", app("steps.not_here", name=volume["name"]))
    return {"part": volume["name"], "steps": steps}


def _volume_m3(volume):
    import g4regions
    return g4regions.shape_volume(volume)


def preview(session, steps, solid=True, edges=False):
    """What the steps make, with nothing written: each step's copies as worked out, and the solid's triangles,
    volume and size. A refusal is said on its step, with the steps before it as they are. `edges`: the solid's
    triangles and its edges (for picking them) even where the window would draw it itself (one plain step)."""
    out = {"ok": True, "refused": None, "steps": [], "surface": None, "volume_cm3": None, "size_mm": None,
           "single": len(steps or ()) == 1}
    try:
        steps = clean(steps)
        expanded = expand(steps)
        out["steps"] = [_shown(e) for e in expanded]
        lone = len(steps) == 1
        if solid and lone and steps[0]["shape"] in SHAPES and not edges:
            entry = expanded[0]
            out["volume_cm3"] = _volume_m3(_plain("p", entry)) * 1e6
            out["size_mm"] = [2e3 * h for h in _half(entry["step"])]
        elif solid and lone and (edges or steps[0]["shape"] == SKETCH):
            if steps[0]["shape"] == SKETCH:
                describe(steps, "Part")        # the door's own judgement, named on the step
            record = _placed_or_refused(expanded, steps[0])
            box = record["box_m"]
            out["volume_cm3"] = record["volume_m3"] * 1e6
            out["size_mm"] = [(box[i + 3] - box[i]) * 1e3 for i in range(3)]
            out["surface"] = cadpart.triangles(record, "Part")
        elif solid:
            _e, record = describe(steps, "Part")
            box = record["box_m"]
            out["volume_cm3"] = record["volume_m3"] * 1e6
            out["size_mm"] = [(box[i + 3] - box[i]) * 1e3 for i in range(3)]
            out["surface"] = _moved(cadpart.triangles(record, "Part"), steps)
    except ServiceError as error:
        if "step" not in (error.data or {}):
            raise
        out.update(ok=False, refused={"code": error.code, "step": error.data["step"], "text": error.text,
                                      "core": error.data.get("core")})
    return out


def _placed_or_refused(expanded, step):
    g4cad = cadpart._g4cad()
    try:
        return placed_record(expanded, "Part")
    except g4cad.CadError as error:
        refuse("cad_refused", app("steps.refused", name=step["name"]), step=step["id"],
               core=core_text(str(error), "g4cad.describe_boolean"))


# -- the part as a file of its own: nothing goes into the study ----------------------------------------

EXPORTS = {".step": "step", ".stp": "step", ".stl": "stl"}
# g4cad.write_part writes the numbers as they stand and declares millimetres; ours are metres, so the declaration
# is restated as metres, as g4cad._restated restates one (l.1480-1489), and the file is read back to prove it
STEP_MM, STEP_M = "SI_UNIT(.MILLI.,.METRE.)", "SI_UNIT($,.METRE.)"
STL_FINENESS = 80.0       # the part's diagonal over this, finer where it curves (g4cad.surface)
CAD_CHILD = core.SERVICE_ROOT.replace("\\", "/") + "/mpcad_main.py"
CAD_CHILD_SECONDS = 300


def export_job(session, steps, path):
    """What a part.export writes (under the core's call): the format, the file, the recipe of the steps' solid
    where it stands, and a scratch file beside the target and a scratch folder for the child's job. A refusal of
    a step is said on its step, as the preview says it."""
    import os
    import tempfile
    given = str(path or "").strip()
    kind = EXPORTS.get(os.path.splitext(given)[1].lower()) if given else None
    if kind is None:
        refuse("bad_export", app("steps.export.kind"))
    path = os.path.abspath(given)
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        refuse("bad_export", app("steps.export.folder", folder=folder))
    steps = clean(steps)
    if not steps:
        refuse("bad_export", app("steps.export.empty"))
    expanded = expand(steps)
    if len(steps) > 1 or steps[0]["shape"] == SKETCH:
        describe(steps, "Part")
    kind_value = placed_recipe(expanded, "Part")
    handle, scratch = tempfile.mkstemp(prefix=".mp_export_", suffix=os.path.splitext(path)[1].lower(), dir=folder)
    os.close(handle)
    return {"format": kind, "path": path, "params": {kind_value[0]: kind_value[1]}, "scratch": scratch,
            "work": tempfile.mkdtemp(prefix="mp_export_"), "made": None}


def export_step_child(job):
    """The STEP file written by g4cad.write_part in a process of its own (mpcad_main.py), its stdout nowhere:
    OpenCASCADE's STEP writer prints its transfer statistics on the process's stdout, which in the service is the
    protocol, through a C runtime of gmsh's own that a redirect of fd 1 here does not reach (seen 3 Dec). Run
    outside the core's call, as run.start starts its worker: this is the service's own child, not the core's."""
    import os
    import subprocess
    import sys
    order =os.path.join(job["work"], "job.json")
    said = os.path.join(job["work"], "result.json")
    with open(order, "w", encoding="utf-8") as stream:
        json.dump({"core": core.CORE or core.core_path(), "params": job["params"], "out": job["scratch"],
                   "result": said}, stream)
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        done = subprocess.run([sys.executable, "-I", "-B", CAD_CHILD, order], cwd=job["work"], env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                              timeout=CAD_CHILD_SECONDS,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        refuse("cad_refused", app("steps.export.failed"),
               core=core_text(f"writing the STEP file took over {CAD_CHILD_SECONDS} s", "mpcad_main"))
    result = None
    if os.path.isfile(said):
        with open(said, encoding="utf-8") as stream:
            result = json.load(stream)
    if not result or "error" in result:
        why = (result or {}).get("error") or done.stderr.decode("utf-8", "replace").strip()[-600:] or \
            f"the writer ended with code {done.returncode}"
        refuse("cad_refused", app("steps.export.failed"), core=core_text(why, "g4cad.write_part"))
    job["made"] = result["made"]


def export_done(job):
    """The written file checked and put in place (under the core's call). STEP: the writer declared millimetres
    for numbers in metres, so the declaration is restated as metres (once, or refused), and the file read back
    through the core's own import must hold the volume and box OpenCASCADE measured before writing. STL: the
    core's surface of the part, wound outward (the core checks it), in millimetres."""
    import os
    g4cad = cadpart._g4cad()
    try:
        made = _step_checked(g4cad, job) if job["format"] == "step" else _write_stl(g4cad, job["params"], job["scratch"])
    except g4cad.CadError as error:
        refuse("cad_refused", app("steps.export.failed"), core=core_text(str(error), "g4cad"))
    os.replace(job["scratch"], job["path"])
    box = made["box_m"]
    return {"path": job["path"].replace("\\", "/"), "format": job["format"], "bytes": os.path.getsize(job["path"]),
            "volume_cm3": made["volume_m3"] * 1e6, "size_mm": [(box[i + 3] - box[i]) * 1e3 for i in range(3)],
            **({"triangles": made["triangles"]} if "triangles" in made else {})}


def export_clean(job):
    import os
    import shutil
    if os.path.exists(job["scratch"]):
        os.remove(job["scratch"])
    shutil.rmtree(job["work"], ignore_errors=True)


def _step_checked(g4cad, job):
    made, scratch = job["made"], job["scratch"]
    with open(scratch, encoding="utf-8", newline="") as stream:
        text = stream.read()
    if text.count(STEP_MM) != 1:
        raise g4cad.CadError(f"Part: the written STEP file declares its unit {text.count(STEP_MM)} times, not once")
    with open(scratch, "w", encoding="utf-8", newline="") as stream:
        stream.write(text.replace(STEP_MM, STEP_M))
    with cadpart._gmsh_call():
        back, _faces = g4cad.describe(scratch)
    size = max(made["box_m"][i + 3] - made["box_m"][i] for i in range(3))
    # the box carries OpenCASCADE's own padding (about 1e-7 m): held to a millionth of the part, plus that
    if abs(back["volume_m3"] - made["volume_m3"]) > 1e-6 * made["volume_m3"] or \
            max(abs(a - b) for a, b in zip(back["box_m"], made["box_m"])) > 1e-6 * size + 1e-6:
        raise g4cad.CadError(f"Part: read back, the STEP file is {back['volume_m3']:.9g} m3 in "
                             f"{back['box_m']}, not {made['volume_m3']:.9g} m3 in {made['box_m']}")
    return made


def _write_stl(g4cad, params, scratch):
    import struct
    with cadpart._gmsh_call():
        raw = g4cad.surface(params, "Part", fineness=STL_FINENESS)
    if not raw["outward"]:
        raise g4cad.CadError("Part: its surface triangles are not wound outward, so an STL of them would be inside out")
    points = [[c * 1e3 for c in p] for p in raw["points"]]
    with open(scratch, "wb") as stream:
        stream.write(b"Multiphysics part, millimetres".ljust(80, b" "))
        stream.write(struct.pack("<I", len(raw["triangles"])))
        for a, b, c in raw["triangles"]:
            p, q, r = points[a], points[b], points[c]
            u = [q[i] - p[i] for i in range(3)]
            v = [r[i] - p[i] for i in range(3)]
            n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
            length = math.sqrt(sum(x * x for x in n)) or 1.0
            stream.write(struct.pack("<12fH", *(x / length for x in n), *p, *q, *r, 0))
    lows = [min(p[i] for p in raw["points"]) for i in range(3)]
    highs = [max(p[i] for p in raw["points"]) for i in range(3)]
    return {"volume_m3": raw["volume_m3"], "box_m": lows + highs, "triangles": len(raw["triangles"])}


def _moved(surface, steps):
    """The triangles where the steps stand: a lone file's solid is drawn where its step puts it."""
    if len(steps) > 1 or steps[0]["shape"] != FILE:
        return surface
    at = _centre(steps[0])
    return dict(surface, points=[[round(p[i] + at[i], 7) for i in range(3)] for p in surface["points"]],
                edges=None)


def _shown(entry):
    step, scale = entry["step"], _scale(entry["step"]) * 1e3
    count = len(step["edges"]) if step["shape"] in EDGE_SHAPES else len(entry["pieces"])
    shown = {"id": step["id"], "count": count, "pieces": entry["pieces"], "made": entry["made"],
             "size": step["size"], "position": step["position"], "offset": [o * 1e3 for o in _offset(step)]}
    if step["shape"] == SKETCH:
        shown["length_mm"] = step["sketch"]["make"].get("length", 0.0) * scale if step["through"] else None
    pattern = step["pattern"]
    if pattern and pattern["kind"] == "row":
        axis = cadpart.AXES[pattern["along"]]
        a, b = entry["pieces"][0]["position"], entry["pieces"][1]["position"]
        key = "xyz"[axis]
        low, high = entry["boxes"][0]
        shown["pitch_mm"] = (b[key] - a[key]) * scale
        shown["gap_mm"] = abs(shown["pitch_mm"]) - (high[axis] - low[axis]) * 1e3
    return shown


def _plain(name, entry):
    """A part of one step: the shape itself, as geometry.add_body writes it."""
    step = entry["step"]
    return {"name": name, "shape": step["shape"], "params": params_from_size(step["shape"], step["size"]),
            "unit": step["unit"], "material": EMPTY, "mother": "World",
            "pos": dict(step["position"]), "pos_unit": step["unit"], "color": "0.5 0.5 0.5 0.5", "sensitive": False}


def _lone_sketch(kept):
    """(origin in metres, SciPy rotation) of a part kept as one sketch, or None."""
    if not kept or len(kept) != 1 or kept[0].get("shape") != SKETCH:
        return None
    try:
        return lone_place(expand(clean(kept)))
    except ServiceError:
        return None


def _user_place(old, before):
    """Where the person put a part (SciPy rotation or None, origin in metres): its body's place less the frame
    of the lone sketch it was, if it was one. A body = user turn x (sketch frame), at user origin + user turn x
    (sketch origin)."""
    unit = units.LENGTH[old.get("pos_unit", "cm")]
    body = _turned(old.get("rotation")) if old.get("rotation") and float(old["rotation"].get("angle") or 0) else None
    at = [float((old.get("pos") or {}).get(a) or 0.0) * unit for a in "xyz"]
    if before is None:
        return body, at
    origin, frame = before
    user = frame.inv() if body is None else body * frame.inv()
    moved = user.apply(origin)
    return user, [a - float(m) for a, m in zip(at, moved)]


def _put(user, at, frame, unit):
    """(pos in `unit`, stated rotation or None) of a body: the person's place, with a lone sketch's frame."""
    scale = units.LENGTH[unit]
    if frame is None:
        return {a: at[i] / scale for i, a in enumerate("xyz")}, None if user is None else _stated(user)
    origin, turn = frame
    whole = turn if user is None else user * turn
    moved = origin if user is None else [float(c) for c in user.apply(origin)]
    return {a: (at[i] + moved[i]) / scale for i, a in enumerate("xyz")}, _stated(whole)


def write(session, part, name, steps, position=None, pos_unit="mm"):
    """The steps as a part of the study: a new one, or `part` made again from them, which keeps its material,
    its place and its turn. Returns (name, expanded)."""
    import g4placement
    spec = session.spec
    steps = clean(steps)
    old = None
    if part not in (None, ""):
        index, old = _description_of(spec, part)
        if of_volume(session, old) is None:
            refuse("not_steps", app("steps.not_here", name=old["name"]))
    wanted = str(name or "").strip()
    if old is not None and wanted in ("", old["name"]):
        wanted = old["name"]
    elif not wanted:
        wanted = cadpart._free(spec, app("steps.part.name")["text"])
    else:
        problem = _name_problem(spec, wanted, current=old["name"] if old else None)
        if problem:
            refuse("bad_name", problem)
        if wanted in _taken(spec) and not (old and wanted == old["name"]):
            refuse("bad_name", app("cad.name.taken", names=wanted))
    expanded, record = describe(steps, wanted)
    if record is None:
        volume = _plain(wanted, expanded[0])
        shift = expanded[0]["step"]["position"]
        scale = _scale(expanded[0]["step"])
    else:
        volume = {"name": wanted, "shape": "cad", "unit": "m", "params": record, "material": EMPTY,
                  "mother": "World", "pos": {}, "pos_unit": units.length_unit(pos_unit or "mm"),
                  "color": "0.55 0.60 0.66 0.55", "sensitive": False}
        # a lone file's solid is the file's part, standing where its step does
        lone = len(expanded) == 1
        shift = expanded[0]["step"]["position"] if lone else {"x": 0.0, "y": 0.0, "z": 0.0}
        scale = _scale(expanded[0]["step"]) if lone else 1.0
    # a lone sketch's solid is in its own frame: the body stands where its plane does, turned as its plane is
    frame = lone_place(expanded) if record is not None and len(expanded) == 1 and \
        expanded[0]["step"]["shape"] == SKETCH else None
    before = _lone_sketch(session.part_steps.get(old["name"])) if old is not None else None
    if old is not None and (frame or before):
        new = {**copy.deepcopy(old), "name": wanted, "shape": volume["shape"], "unit": volume["unit"],
               "params": volume["params"]}
        new.pop("rotation", None)
        unit = new.get("pos_unit", "cm")
        user_turn, user_at = _user_place(old, before)
        new["pos"], turn = _put(user_turn, user_at, frame, unit)
        if turn is not None:
            new["rotation"] = turn
    elif old is not None:
        # made again: the body, its matter, its place and turn are the old one's; only the solid is new
        new = {**copy.deepcopy(old), "name": wanted, "shape": volume["shape"], "unit": volume["unit"],
               "params": volume["params"]}
        k = scale / units.LENGTH[new.get("pos_unit", "cm")]
        new["pos"] = {a: float((old.get("pos") or {}).get(a) or 0.0) + shift[a] * k for a in "xyz"}
    elif frame:
        unit = volume["pos_unit"]
        at = _position(position, unit)
        new = dict(volume)
        new["pos"], turn = _put(None, [at[a] * units.LENGTH[unit] for a in "xyz"], frame, unit)
        if turn is not None:
            new["rotation"] = turn
    else:
        unit = volume["pos_unit"]
        at = _position(position, unit)
        k = scale / units.LENGTH[unit]
        new = dict(volume, pos={a: at[a] + shift[a] * k for a in "xyz"})
    candidate = copy.deepcopy(spec.config)
    if old is None:
        g4placement.add_described(candidate, new)
    else:
        g4placement.replace_described(candidate, old["name"], new)
        for other in g4placement.described(candidate):
            if other.get("mother") == old["name"]:
                other["mother"] = wanted
    fresh = _fresh_problems(spec, candidate)
    if fresh:
        refuse("geometry_refused", core_text(fresh[0], "g4gen._validate"))
    if old is None:
        g4placement.add_described(spec.config, new)
        spec.sync_regions()
    else:
        if old.get("shape") == "cad" and not _same(old.get("params"), new["params"]):
            # a face stated as shared with another part was a face of the solid it was
            _interfaces_follow(spec, old["name"], None)
        _apply_volume(session, index, new)
        if wanted != old["name"]:
            session.part_steps.pop(old["name"], None)
    if record is None:
        session.part_steps.pop(wanted, None)
    else:
        session.part_steps[wanted] = steps
    grow_world(spec)
    session.changed()
    return wanted, expanded


# ---------------------------------------------------------------------------
# the part screen's draft, while the assistant works on it
# ---------------------------------------------------------------------------
#
# The screen keeps its steps itself and hands them here for one turn (draft_set); the assistant's part.step_*
# edits change this draft, never the study; the screen takes what the turn made as a proposal (draft_get) and
# the person applies it or lets it go. Only the open draft gives those tools (assistant.tools).

def draft_set(session, steps, part=None):
    session.part_draft = {"part": part, "steps": clean(steps) if steps else [], "sources": {}}
    return draft_get(session)


def draft_get(session):
    draft = session.part_draft
    return {"draft": None if draft is None else copy.deepcopy(draft)}


def draft_end(session):
    out = draft_get(session)
    session.part_draft = None
    return out


def _draft(session):
    if session.part_draft is None:
        refuse("no_draft", app("steps.draft.none"))
    return session.part_draft


def _find(steps, ref):
    for step in steps:
        if step["id"] == ref:
            return step
    refuse("no_such_step", app("steps.place.target", ref=str(ref)))


EDGES = {"x-": (0, -1), "x+": (0, 1), "y-": (1, -1), "y+": (1, 1), "z-": (2, -1), "z+": (2, 1)}


def _placed(step, place, before):
    """A step's centre from where the person said it stands (its own unit); the numbers they gave are distances
    from the first step's edges, everything else is worked out here."""
    first = before[0]
    centre = _middle(first)
    if place.get("centred_on") is not None:
        centre = _middle(_find(before, place["centred_on"]))
    if place.get("on") is not None:
        target = _find(before, (place["on"] or {}).get("step"))
        axis, sign = EDGES[(place["on"] or {}).get("face")]
        if target["rotation"] or step["rotation"]:
            refuse("bad_rule", app("steps.place.turned", name=step["name"]))
        centre = _middle(target)
        centre[axis] += sign * (_half(target)[axis] + _half(step)[axis])
    for edge, distance in (place.get("from_edges") or {}).items():
        axis, sign = EDGES[edge]
        try:
            gap = units.number(distance.get("value")) * units.LENGTH[units.length_unit(distance.get("unit"))]
        except (TypeError, ValueError, units.UnitError):
            refuse("bad_rule", app("steps.place.distance"))
        centre[axis] = _middle(first)[axis] + sign * (_half(first)[axis] - gap)
    return {a: round(c / _scale(step), 9) for a, c in zip("xyz", centre)}


def _pattern_given(given, unit):
    if not given or given.get("kind") == "none":
        return None
    out = dict(given)
    pitch = out.get("pitch")
    if isinstance(pitch, dict):
        out["pitch"] = (units.number(pitch.get("value")) * units.LENGTH[units.length_unit(pitch.get("unit"))]
                        / units.LENGTH[unit])
    if out["kind"] == "row":
        out.setdefault("pitch", None)
    return out


def _checked(session, steps):
    """The draft's new steps, kept only when they make one solid."""
    steps = clean(steps)
    describe(steps, "Part")
    session.part_draft["steps"] = steps
    return steps


def _fresh(steps):
    n = 1
    while any(s["id"] == f"a{n}" for s in steps):
        n += 1
    return f"a{n}"


def step_add(session, edit, shape, size=None, name=None, op=None, unit=None, place=None, position=None, through=None,
             pattern=None):
    draft = _draft(session)
    steps = copy.deepcopy(draft["steps"])
    unit = units.length_unit(unit or "mm")
    step = {"id": _fresh(steps), "name": str(name or "").strip() or app(NAMES.get(shape, NAMES["box"]))["text"],
            "shape": shape, "op": (op or "fuse") if steps else None, "size": dict(size or {}), "unit": unit,
            "position": dict(position or {}), "rotation": None, "through": bool(through),
            "pattern": _pattern_given(pattern, unit)}
    if shape in ("tube", "sphere"):
        step["size"].setdefault("inner_diameter", 0.0)
    first = clean([dict(step, op=None, through=step["through"], pattern=None)])[0]
    if steps and position is None:
        if not place:
            refuse("bad_rule", app("steps.place.needed", name=step["name"]))
        step["position"] = _placed(dict(first, through=step["through"]), place, steps)
    _checked(session, steps + [step])
    source = edit.get("source") or "stated"
    given = edit.get("sources") or {}
    draft["sources"][step["id"]] = {"size": given.get("size") or source,
                                    "position": "rule" if position is None else given.get("position") or source}
    return step["id"]


def step_set(session, edit, step, size=None, name=None, op=None, unit=None, place=None, position=None, through=None,
             pattern=None):
    draft = _draft(session)
    steps = copy.deepcopy(draft["steps"])
    now = _find(steps, step)
    index = steps.index(now)
    marks = dict(draft["sources"].get(step) or {})
    source = edit.get("source") or "stated"
    given = edit.get("sources") or {}
    if unit and units.length_unit(unit) != now["unit"]:
        k = _scale(now) / units.LENGTH[units.length_unit(unit)]
        now["size"] = {n: v * k for n, v in now["size"].items()}
        now["position"] = {n: v * k for n, v in now["position"].items()}
        if now["pattern"] and now["pattern"].get("pitch"):
            now["pattern"]["pitch"] *= k
        now["unit"] = units.length_unit(unit)
    if size:
        now["size"].update(size)
        marks["size"] = given.get("size") or source
    if name:
        now["name"] = str(name).strip()
    if op and index:
        now["op"] = op
    if through is not None:
        now["through"] = bool(through)
    if pattern is not None:
        now["pattern"] = _pattern_given(pattern, now["unit"])
        marks["pattern"] = source
    if position is not None:
        now["position"].update(position)
        marks["position"] = given.get("position") or source
    elif place and index:
        now["position"] = _placed(now, place, steps[:index])
        marks["position"] = "rule"
    _checked(session, steps)
    draft["sources"][step] = marks
    return step


def step_remove(session, step):
    draft = _draft(session)
    steps = copy.deepcopy(draft["steps"])
    gone = _find(steps, step)
    if gone is steps[0] and len(steps) > 1:
        refuse("first_step", app("steps.draft.first"))
    steps.remove(gone)
    if steps:
        _checked(session, steps)
    else:
        draft["steps"] = []
    draft["sources"].pop(step, None)


# the assistant draws on a face or a plane and rounds edges by words; every number is the person's
# ({value, unit}, quoted), where things stand and which edges are meant are worked out here.

def _mm(given, what):
    """A length the person said ({value, unit}, or a bare number in mm) in mm."""
    try:
        if isinstance(given, dict):
            value = units.number(given.get("value")) * units.LENGTH[units.length_unit(given.get("unit"))] * 1e3
        else:
            value = float(units.number(given))
    except (TypeError, ValueError, units.UnitError):
        refuse("bad_rule", app("steps.draw.number", what=what))
    if not math.isfinite(value) or value <= 0:
        refuse("bad_rule", app("steps.draw.number", what=what))
    return value


def _solid_box(steps):
    """The box of what the steps join, in mm: (low, high)."""
    boxes = [b for e in expand(clean(steps)) if e["step"]["op"] in (None, "fuse") for b in e["boxes"]]
    low = [min(b[0][i] for b in boxes) * 1e3 for i in range(3)]
    high = [max(b[1][i] for b in boxes) * 1e3 for i in range(3)]
    return low, high


PLANES = {"xy": ([1.0, 0.0, 0.0], [0.0, 1.0, 0.0]), "xz": ([1.0, 0.0, 0.0], [0.0, 0.0, 1.0]),
          "yz": ([0.0, 1.0, 0.0], [0.0, 0.0, 1.0])}


def _plane_on(on, steps):
    """A plane through the part's origin (xy, xz, yz) or a face of the box of what the steps join (x-, x+, ...):
    its centre the origin, u and v so that u x v looks out of the face, upright faces drawn with v up."""
    if on in PLANES:
        u, v = PLANES[on]
        return {"origin": [0.0, 0.0, 0.0], "u": u, "v": v}
    if on not in EDGES:
        refuse("bad_rule", app("steps.draw.where"))
    if not steps:
        refuse("bad_rule", app("steps.draw.no_face"))
    axis, sign = EDGES[on]
    low, high = _solid_box(steps)
    origin = [(lo + h) / 2 for lo, h in zip(low, high)]
    origin[axis] = high[axis] if sign > 0 else low[axis]
    if axis == 2:
        u, v = [float(sign), 0.0, 0.0], [0.0, 1.0, 0.0]
    elif axis == 1:
        u, v = [-float(sign), 0.0, 0.0], [0.0, 0.0, 1.0]
    else:
        u, v = [0.0, float(sign), 0.0], [0.0, 0.0, 1.0]
    return {"origin": [round(c, 9) for c in origin], "u": u, "v": v}


def _drawn(given, what):
    """One shape the person described: a rectangle (w, h), a circle (d), a slot (length end to end, width); its
    centre `at` {x, y} in the drawing, else the drawing's origin."""
    if not isinstance(given, dict):
        refuse("bad_rule", app("steps.draw.shape"))
    at = given.get("at") or {}
    x = _at_mm(at.get("x"), what)
    y = _at_mm(at.get("y"), what)
    kind = given.get("kind")
    if kind == "rect":
        return {"kind": "rect", "x": x, "y": y, "w": _mm(given.get("w"), what), "h": _mm(given.get("h"), what)}
    if kind == "circle":
        return {"kind": "circle", "x": x, "y": y, "r": _mm(given.get("d"), what) / 2}
    if kind == "slot":
        length, width = _mm(given.get("length"), what), _mm(given.get("width"), what)
        if length <= width:
            refuse("bad_rule", app("steps.draw.slot"))
        a, b = (length - width) / 2, width / 2
        return {"kind": "path", "closed": True,
                "points": [[x - a, y - b], [x + a, y - b], [x + a, y + b], [x - a, y + b]],
                "arcs": {"1": [x + a + b, y], "3": [x - a - b, y]}}
    refuse("bad_rule", app("steps.draw.shape"))


def _at_mm(given, what):
    """Where a shape's centre is in the drawing, in mm: the person's number with its unit, else 0."""
    if given is None:
        return 0.0
    try:
        if isinstance(given, dict):
            return units.number(given.get("value")) * units.LENGTH[units.length_unit(given.get("unit"))] * 1e3
        return float(units.number(given))
    except (TypeError, ValueError, units.UnitError):
        refuse("bad_rule", app("steps.draw.number", what=what))


def step_draw(session, edit, on, outline, holes=None, length=None, angle=None, axis=None, op=None, through=None,
              name=None):
    """A drawing on a face or a plane, pulled or turned, as one more step of the draft."""
    draft = _draft(session)
    steps = copy.deepcopy(draft["steps"])
    plane = _plane_on(on, steps)
    shapes = [_drawn(outline, "outline")] + [_drawn(h, f"hole {i + 1}") for i, h in enumerate(holes or [])]
    op = (op or "fuse") if steps else None
    if angle is not None:
        try:
            angle = float(units.number(angle.get("value") if isinstance(angle, dict) else angle))
        except (TypeError, ValueError):
            refuse("bad_rule", app("steps.draw.number", what="angle"))
        make = {"kind": "turn", "axis": axis if axis in ("u", "v") else "v", "angle": angle}
    else:
        cut_through = bool(through) and op == "cut"
        if length is None and not cut_through:
            refuse("bad_rule", app("steps.draw.length"))
        make = {"kind": "pull", "length": _mm(length, "length") if length is not None else 1.0,
                "side": -1 if op == "cut" else 1}
    kind = "revolve" if make["kind"] == "turn" else "extrude"
    step = {"id": _fresh(steps), "name": str(name or "").strip() or app(f"steps.name.{kind}")["text"],
            "shape": SKETCH, "op": op, "unit": "mm", "size": {}, "position": dict(zip("xyz", plane["origin"])),
            "rotation": None, "through": make["kind"] == "pull" and bool(through) and op == "cut", "pattern": None,
            "sketch": {"plane": plane, "shapes": shapes, "make": make}}
    _checked(session, steps + [step])
    source = edit.get("source") or "stated"
    draft["sources"][step["id"]] = {"size": (edit.get("sources") or {}).get("outline") or source, "position": "rule"}
    return step["id"]


EDGE_WORDS = ("upright", "top", "bottom", "all")
SMOOTH = re.compile(r"meet smoothly at a [\w ]+ of [-+.\deE]+ mm centred at \(([-+.\deE]+), ([-+.\deE]+), ([-+.\deE]+)\) mm")


def _smooth_edge(error, edges):
    """The edge of `edges` a core refusal names as one whose faces meet smoothly, or None."""
    m = SMOOTH.search(str(((error.data or {}).get("core") or {}).get("text") or ""))
    if not m:
        return None
    at = [float(c) / 1e3 for c in m.groups()]
    near = [e for e in edges if max(abs(a - b) for a, b in zip(e["centre"], at)) < 1e-6]
    return near[0] if len(near) == 1 else None


def step_edges(session, edit, kind, r, edges, name=None):
    """Edges of what the draft makes, picked by words (upright, top, bottom, all), rounded or bevelled."""
    draft = _draft(session)
    steps = copy.deepcopy(draft["steps"])
    if not steps:
        refuse("edges_first", app("steps.edges.first"))
    if kind not in EDGE_SHAPES or edges not in EDGE_WORDS:
        refuse("bad_rule", app("steps.edges.which"))
    record = placed_record(expand(clean(steps)), "Part")
    box = record["box_m"]
    tol = 1e-6 * max(box[i + 3] - box[i] for i in range(3))
    found = []
    for e in cadpart.triangles(record, "Part").get("edges") or []:
        sig = e["signature"]
        if e["seam"]:
            continue
        b = sig["box"]
        if edges == "upright" and not (sig["type"] == "Line" and abs((b[5] - b[2]) - sig["length"]) <= 1e-6 + tol
                                       and sig["length"] > 2 * tol):
            continue
        if edges == "top" and abs(sig["centre"][2] - box[5]) > tol or edges == "bottom" and \
                abs(sig["centre"][2] - box[2]) > tol:
            continue
        found.append(sig)
    if not found:
        refuse("edges_none", app("steps.edges.missing"))
    step = {"id": _fresh(steps), "name": str(name or "").strip() or app(f"steps.name.{kind}")["text"],
            "shape": kind, "op": None, "unit": "mm", "size": {"r": _mm(r, "size")}, "edges": found,
            "position": {"x": 0.0, "y": 0.0, "z": 0.0}, "rotation": None, "through": False, "pattern": None}
    # the words pick by where an edge lies; one whose two faces meet smoothly (where a slot's flat side runs into
    # its round end) has nothing to round, and the core says which: it is left out, and the rest asked again
    while True:
        try:
            _checked(session, steps + [step])
            break
        except ServiceError as error:
            gone = _smooth_edge(error, step["edges"])
            if gone is None or len(step["edges"]) == 1:
                raise
            step["edges"] = [e for e in step["edges"] if e is not gone]
    source = edit.get("source") or "stated"
    draft["sources"][step["id"]] = {"size": (edit.get("sources") or {}).get("r") or source}
    return step["id"]


def draft_digest(session):
    """The draft as the assistant reads it: its steps in mm, and the solid's size and volume."""
    draft = session.part_draft
    out = {"part": draft["part"], "steps": [], "solid": None}
    for step in draft["steps"]:
        k = _scale(step) * 1e3
        out["steps"].append({"id": step["id"], "name": step["name"], "shape": step["shape"], "op": step["op"],
                             "size_mm": {n: round(v * k, 6) for n, v in step["size"].items()},
                             "centre_mm": {n: round(v * k, 6) for n, v in step["position"].items()},
                             "through": step["through"], "pattern": step["pattern"],
                             **({"drawing": {"plane": step["sketch"]["plane"], "shapes": len(step["sketch"]["shapes"]),
                                             "make": step["sketch"]["make"]}} if step["shape"] == SKETCH else {}),
                             **({"edges": len(step["edges"])} if step["shape"] in EDGE_SHAPES else {})})
    if draft["steps"]:
        seen = preview(session, draft["steps"], solid=True)
        out["solid"] = ({"size_mm": [round(v, 3) for v in seen["size_mm"]], "volume_cm3": round(seen["volume_cm3"], 4)}
                        if seen["ok"] else {"refused": seen["refused"]["text"]["text"]})
    return out
