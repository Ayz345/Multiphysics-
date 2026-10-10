"""
g4reduce.py - one number from a field, by a rule somebody named.

Roadmap stage 4. A solver computes a field and a study usually wants a number
from it, and there is more than one number in a field: the largest von Mises
stress in a part and the stress at the bolt hole are both "the stress", and
answer different questions. Until this stage each bridge chose on the way out -
CalculiX took the largest value it printed, OpenFOAM the last row of a function
object - and everything downstream saw only that number, with nothing to say
which rule had made it or that there had been a choice.

Now a bridge hands back the field, the number beside it is the one the field
stands behind whatever the mesh (an amount's sum, a value's mean by measure),
and any other number is an operator the study names:

    sum                  an amount's total                                (total)
    mean                 the mean by measure over whatever the field covers (local)
    volume_mean          the same, of a field that fills a body            (local)
    surface_mean         the mean by area of a field on a surface          (local)
    surface_mean(face)   the mean by area over a named face of a body mesh,
                         for values at its points                          (local)
    max, min             the extreme value at any location, and where it is:
                         a point or a cell of the field's own, never between
                         them, with how many hold it exactly (stage 7) (local)
    max(face), min(face) the same over a named face's points              (local)
    fraction_above(v u)  the share of the body strictly over v, in the
                         quantity's own unit u - each cell counted whole by
                         its value, the bracket [cells wholly over, cells
                         partly over] beside it (stage 7)                  (local)
    volume_above(v u)    the same as a volume, in the mesh's measure       (local)
                         Written bare, either takes its limit from the goal's
                         criterion (`of_goal`).
    probe(x, y, z)       the value at a place: metres, where the body is
                         placed - a mesh the app makes stands where the body's
                         pos and rotation put it (stage 6b); a solver's own
                         mesh, where its case does. Interpolated by preCICE,
                         linearly inside the
                         cell the place is in unless the probe names another
                         method - probe(x, y, z):rbf, :nearest-neighbor

Each is held to the field's kind, the way a mapping is. The largest, the mean
or the value at a place of an amount per location depends on how finely the
body was cut, so none of them is a property of the body; and the sum of values
at places is not a quantity of anything. Those are refused, never computed.

A probe is a consistent carry onto a mesh of one point, so the interpolation is
preCICE's - the same adopted mapper stage 3 measured - and not a shape function
written here, which the roadmap's tripwire names. A place further from every
point of the mesh than its largest cell is across cannot be inside the body,
and is refused. A place just outside a surface, within one cell of it, is
answered the way preCICE answers it: from the nearest cell.

The grammar is shared by the two places a study names a number: a goal
(`Goal.reduce`, which the compiler turns into a `Reduction` block after the
field) and a wire (`Connection.reduce`). `sum`, `mean`, `max` and `min` keep
the words stage 2 gave them on a profile; the rest are for fields that have
places.

Standard library only. A reduction may be asked for inside a solver worker.
"""

import hashlib
import json
import math
import re

# The operators, in the order they are offered to a person.
OPERATORS = ("max", "min", "volume_mean", "surface_mean", "probe", "mean", "sum",
             "fraction_above", "volume_above")
STAGE_TWO = ("sum", "mean", "max", "min")     # what a profile wire always meant
OVER = ("fraction_above", "volume_above")     # a limit, and how much is over it
DEFAULT_PROBE = "linear-cell-interpolation"
# What a reduction publishes beside its number, by operator (stage 7): where
# an extreme is, and the bracket around a share. (port, unit); a unit of None
# is the quantity's own.
BESIDE = {"max": (("at_x", "m"), ("at_y", "m"), ("at_z", "m"), ("ties", "")),
          "min": (("at_x", "m"), ("at_y", "m"), ("at_z", "m"), ("ties", "")),
          "fraction_above": (("low", ""), ("high", "")),
          "volume_above": (("low", "m3"), ("high", "m3"))}
UNIT_OF = {"fraction_above": "", "volume_above": "m3"}

_SPEC = re.compile(r"^\s*([a-z_]+)\s*(?:\((.*)\))?\s*(?::\s*([a-z-]+))?\s*$")


class ReductionError(ValueError):
    """A reduction that cannot be made as it was named."""


class Reduction:
    """A parsed reduction: which operator, and on what."""

    __slots__ = ("operator", "face", "point", "method", "limit", "unit")

    def __init__(self, operator, face=None, point=None, method=None,
                 limit=None, unit=""):
        self.operator = operator
        self.face = face
        self.point = point
        self.method = method
        self.limit = limit
        self.unit = unit

    def text(self):
        """The one way of writing this reduction, whatever way it was typed."""
        if self.operator == "probe":
            where = ", ".join(_number(c) for c in self.point)
            return f"probe({where}):{self.method}"
        if self.operator in OVER:
            if self.limit is None:
                return self.operator
            unit = f" {self.unit}" if self.unit else ""
            return f"{self.operator}({_number(self.limit)}{unit})"
        if self.face is not None:
            return f"{self.operator}({self.face})"
        return self.operator

    def describe(self):
        """In words, for a goal's answer."""
        if self.operator == "probe":
            where = ", ".join(_number(c) for c in self.point)
            return f"the value at ({where}) m, by {self.method}"
        if self.operator in OVER:
            limit = ("the limit of its criterion" if self.limit is None else
                     f"{_number(self.limit)}{' ' + self.unit if self.unit else ''}")
            return (f"the share of the body over {limit}"
                    if self.operator == "fraction_above" else
                    f"the volume of the body over {limit}")
        if self.operator in ("max", "min") and self.face is not None:
            which = "largest" if self.operator == "max" else "smallest"
            return f"the {which} value on face {self.face}"
        if self.operator == "surface_mean" and self.face is not None:
            return f"the mean by area over face {self.face}"
        return {"sum": "the total", "mean": "the mean by measure",
                "volume_mean": "the mean by volume",
                "surface_mean": "the mean by area",
                "max": "the largest value", "min": "the smallest value"}[self.operator]

    def __eq__(self, other):
        return isinstance(other, Reduction) and self.text() == other.text()

    def __hash__(self):
        return hash(self.text())

    def __repr__(self):
        return f"<Reduction {self.text()}>"


def _number(value):
    return f"{value:.12g}"


def parse(spec):
    """A `Reduction` from what a study wrote, or ReductionError naming why."""
    if isinstance(spec, Reduction):
        return spec
    if not isinstance(spec, str) or not spec.strip():
        raise ReductionError(
            f"a reduction is named in words - one of {', '.join(OPERATORS)} - "
            f"not {spec!r}")
    match = _SPEC.match(spec)
    if not match:
        raise ReductionError(f"{spec!r} is not a reduction: write one of "
                             f"{', '.join(OPERATORS)}, surface_mean(face) or "
                             f"probe(x, y, z)")
    operator, inside, method = match.group(1), match.group(2), match.group(3)
    if operator not in OPERATORS:
        raise ReductionError(f"{operator!r} is not a reduction; one of "
                             f"{', '.join(OPERATORS)}")
    if method is not None and operator != "probe":
        raise ReductionError(
            f"{spec!r}: only a probe names an interpolation method, because "
            f"only a probe asks for a value somewhere nothing was computed")
    if operator == "probe":
        from g4meshfield import MAP_METHODS
        parts = [] if inside is None else [p.strip() for p in inside.split(",")]
        try:
            point = tuple(float(p) for p in parts)
        except ValueError:
            point = ()
        if len(point) != 3 or not all(math.isfinite(c) for c in point):
            raise ReductionError(
                f"{spec!r}: a probe is at a place - probe(x, y, z), three "
                f"finite coordinates in metres in the field's own frame")
        method = method or DEFAULT_PROBE
        if method not in MAP_METHODS:
            raise ReductionError(f"{method!r} is not an interpolation method; "
                                 f"one of {', '.join(MAP_METHODS)}")
        return Reduction("probe", point=point, method=method)
    if operator in OVER:
        if inside is None or not inside.strip():
            return Reduction(operator)          # its limit is the criterion's
        parts = inside.split()
        try:
            limit = float(parts[0])
        except ValueError:
            limit = None
        if limit is None or not math.isfinite(limit) or len(parts) > 2:
            raise ReductionError(
                f"{spec!r}: {operator} takes a limit - a number and the "
                f"quantity's unit, as {operator}(1700 K) - or nothing, when the "
                f"goal's criterion gives it")
        return Reduction(operator, limit=limit,
                         unit=parts[1] if len(parts) == 2 else "")
    if inside is not None:
        if operator not in ("surface_mean", "max", "min"):
            raise ReductionError(
                f"{spec!r}: {operator} takes nothing in brackets; only "
                f"surface_mean(face), max(face), min(face), "
                f"fraction_above(limit), volume_above(limit) and "
                f"probe(x, y, z) do")
        face = inside.strip()
        if not face or "," in face:
            raise ReductionError(f"{spec!r}: {operator} names one face, as "
                                 f"{operator}(inner)")
        return Reduction(operator, face=face)
    return Reduction(operator)


def of_goal(goal, result=None):
    """
    The rule a goal's number is made by: its `reduce` as written, with a bare
    `fraction_above` or `volume_above` given the level of the limit that
    judges the goal (`g4study.goal_limit`: yours, else the body's material's,
    else the criterion's - roadmap stage 7, and stage 7b's M1c, Gate's Q2) -
    the one place that is done, so the compiler that makes the number and a
    reader of the run's record name it alike; a saved run's reader passes the
    run (`result`), whose recorded limit is the one. A bare one with no limit
    on its quantity is returned as written, and the compiler refuses it by
    name.

    Where the run recorded no limit for the goal - a record of version 1, or
    a goal that is not one of the run's as saved - the level that names the
    share is the one the compile wires with no record (`goal_limit` of the
    goal alone: the catalogue's for a goal with no limit of its own, as every
    run before M1c was wired), and nothing is judged by it: the level is a
    fact of the run's record, the judgment is not (M1c's review 1, W1 - a
    version-1 run's share read as a bare rule named a signal the record does
    not hold, and its number was lost). `recorded_share` finds the signal
    where even that name misses.
    """
    text = getattr(goal, "reduce", "") or ""
    try:
        how = parse(text) if text else None
    except ReductionError:
        return text
    if how is None or how.operator not in OVER or how.limit is not None:
        return text
    import g4study
    found = g4study.goal_limit(goal, result)
    crit = found.judged
    if crit is None and found.source == "not recorded":
        crit = g4study.goal_limit(goal).judged
    if crit is None or crit.quantity != goal.quantity:
        return text
    if crit.compare != "max":
        # The share over a minimum is the share that meets it, not the share
        # that breaks it: no limit is taken from one, and the compiler refuses
        # the bare rule by name (stage 7, milestone 2's review, H2).
        return text
    return Reduction(how.operator, limit=crit.value, unit=crit.unit).text()


def recorded_share(names, goal, region):
    """
    The one signal among `names` (a run's recorded signals) that holds
    `goal`'s bare share in `region`, whatever level it was wired at -
    `reduce_<quantity>_<operator>_<body>_<digest>.out` with the digest unread
    - or None where there is none, or more than one (two shares of one
    quantity on one body, or two bodies whose names spell alike once
    punctuation is stripped: neither is guessed). For a saved run whose
    record names no level for the goal, where `of_goal`'s name misses (M1c's
    review 1, W1); the level itself stays unknown, and the account says so.
    """
    text = getattr(goal, "reduce", "") or ""
    try:
        how = parse(text) if text else None
    except ReductionError:
        return None
    if how is None or how.operator not in OVER or how.limit is not None:
        return None
    prefix = f"reduce_{_ident(goal.quantity)}_{how.operator}_{_ident(region)}_"
    found = [name for name in names
             if name.startswith(prefix) and name.endswith(".out")
             and len(name) == len(prefix) + 16 + len(".out")]
    return found[0] if len(found) == 1 else None


def _ident(text):
    out = "".join(c if (c.isalnum() or c == "_") else "_" for c in str(text))
    return out.strip("_") or "x"


def identity(quantity, region, spec):
    """
    What makes two named numbers the same number: the quantity, the body and
    the rule, as written - not as made safe for a name.

    Encoded so that no two different triples encode alike, whatever their
    names contain. The first version hashed only the rule and kept the body in
    the name after punctuation was stripped from it, so `Body-A` and `Body_A`
    shared one block and the second body's goal read the first body's answer
    (stage 4 review, F1).
    """
    return json.dumps([str(quantity), str(region), parse(spec).text()],
                      separators=(",", ":"), ensure_ascii=False)


def block_name(quantity, region, spec):
    """
    The name of the block that makes this number, and so of its signal.

    Readable where it can be and unique where it has to be. The readable part
    has punctuation stripped from it and is only a label; what makes the name
    unique is a digest of `identity`, so two bodies whose names spell alike are
    two blocks, two probes at different places are two blocks however their
    coordinates spell, and two ways of typing one number share a block.
    """
    how = parse(spec)
    digest = hashlib.sha256(identity(quantity, region, how).encode("utf-8")).hexdigest()[:16]
    return f"reduce_{_ident(quantity)}_{how.operator}_{_ident(region)}_{digest}"


def signal_name(quantity, region, spec):
    """The recorded signal that holds a goal's named number."""
    return block_name(quantity, region, spec) + ".out"


# ---------------------------------------------------------------------------
# Applying one
# ---------------------------------------------------------------------------

_numbers = {}               # (field digest, rule) -> (number, what beside it)


def reduce(value, spec, label="a field", beside=False):
    """
    One number from `value` - a profile or a mesh field - by `spec`; with
    `beside`, (number, {port: value}) - where an extreme is, the bracket
    around a share (`BESIDE`, stage 7), {} where the rule has nothing beside.

    A reduction is asked at every evaluation of a graph, and a mesh field can
    hold tens of thousands of values. So a number made from a mesh field is
    remembered against the field's digest - its mesh and every value, computed
    from the contents - and the rule, never against the object or on the block
    that asked. A probe is not remembered here: its value is whatever mapper
    carried it, and `g4mapping` keeps that carry by content already.
    """
    how = parse(spec)
    on_a_mesh = hasattr(value, "mesh")
    if not on_a_mesh and not hasattr(value, "edges"):
        raise ReductionError(
            f"{label} reduces by {how.text()!r}, which needs a profile or a "
            f"mesh field, and a {type(value).__name__} arrived")
    if not on_a_mesh or how.operator == "probe":
        if on_a_mesh:
            _asked(value, how, label, "numbers_only")
        answer = (_reduce(value, how, label, on_a_mesh), {})
        return answer if beside else answer[0]
    key = (value.digest(), how.text())
    answer = _numbers.get(key)
    if answer is None:
        answer = _on_a_mesh(value, how, label)
        if len(_numbers) >= 256:
            _numbers.clear()
        _numbers[key] = answer
    return answer if beside else answer[0]


def _asked(field, how, label, question, *args):
    """A `g4meshfield` question of `field`, its refusal in this label's words."""
    import g4meshfield
    try:
        return getattr(g4meshfield, question)(field, *args) if args else \
            getattr(g4meshfield, question)(field, how.describe())
    except g4meshfield.MeshFieldError as error:
        raise ReductionError(f"{label}: {error}") from None


def _on_a_mesh(field, how, label):
    """(number, beside) of a mesh field, which holds only numbers (stage 7)."""
    _asked(field, how, label, "numbers_only")
    if how.operator in ("max", "min"):
        if how.face is None and (field.components != 1 or field.kind != "local"):
            # A tensor, or an amount per location, is refused in the words it
            # always was.
            return _reduce(field, how, label, True), {}
        place = _asked(field, how, label, "extreme", how.operator, how.face)
        at = tuple(place.at) + (0.0,) * (3 - len(place.at))
        return place.value, {"at_x": at[0], "at_y": at[1], "at_z": at[2],
                             "ties": float(place.ties)}
    if how.operator in OVER:
        if how.limit is None:
            raise ReductionError(
                f"{label}: {how.operator} names no limit - write it, as "
                f"{how.operator}(1700 K), or give the goal a criterion on "
                f"this quantity")
        measure, low, high, whole = _asked(field, how, label, "over", how.limit)
        if how.operator == "fraction_above":
            return measure / whole, {"low": low / whole, "high": high / whole}
        return measure, {"low": low, "high": high}
    return _reduce(field, how, label, True), {}


def _reduce(value, how, label, on_a_mesh):
    """The arithmetic, once the rule is parsed and the value is known a field."""
    if not on_a_mesh and (how.face is not None or how.operator in OVER):
        raise ReductionError(
            f"{label} is a profile - cells along one line through a body - and "
            f"{how.describe()} needs "
            + ("a named face" if how.face is not None else "cells with a volume")
            + " of a mesh, which a profile does not have. Publish the field on a mesh.")
    if how.operator in STAGE_TWO:
        # The rules a profile wire has had since stage 2, in the words the
        # field itself uses to refuse.
        return value.reduced(how.operator)
    if not on_a_mesh:
        return _on_a_profile(value, how, label)
    if value.components != 1:
        raise ReductionError(
            f"{label} has {value.components} components at each place, and "
            f"{how.text()} makes one number of one component. Reduce a scalar "
            f"field made from it - a von Mises stress rather than the tensor.")
    if value.kind != "local":
        raise ReductionError(
            f"{label} holds amounts per location ('total'). {how.describe().capitalize()} "
            f"of those depends on how finely the body was cut, so it is not a "
            f"property of the body; reduce it by 'sum'.")
    if how.operator == "volume_mean":
        if value.mesh.support != "body":
            raise ReductionError(
                f"{label} is on a {value.mesh.support}, which has no volume; "
                f"use surface_mean")
        return value.reduce()
    if how.operator == "surface_mean":
        return _surface_mean(value, how, label)
    return _probe(value, how, label)


def _on_a_profile(field, how, label):
    if how.operator == "volume_mean":
        if field.measures is None:
            raise ReductionError(
                f"{label} is a profile whose cells do not say how much body "
                f"each holds, so a mean by volume cannot be taken from it; "
                f"'mean' weighs them by their share of the line, which is the "
                f"volume mean only where every cell is the same size")
        return field.reduced("mean")
    raise ReductionError(
        f"{label} is a profile - cells along one line through a body - and "
        f"{how.describe()} needs "
        + ("a surface" if how.operator == "surface_mean" else
           "a place in three dimensions")
        + ", which a profile does not have. Publish the field on a mesh.")


def _surface_mean(field, how, label):
    mesh = field.mesh
    if how.face is None:
        if mesh.support != "face":
            named = ", ".join(sorted(mesh.faces)) or "none"
            raise ReductionError(
                f"{label} fills a body. Say which of its faces to average "
                f"over - surface_mean(face); its mesh names {named}")
        return field.reduce()
    if mesh.support != "body":
        raise ReductionError(
            f"{label} is already on a surface; surface_mean, without a face, "
            f"is its mean by area")
    if field.location != "point":
        raise ReductionError(
            f"{label} holds its values inside its cells, not on their faces, "
            f"so none of them is on face {how.face}")
    weights = mesh.facet_weights(how.face)
    if weights is None:
        named = ", ".join(sorted(mesh.face_cells)) or "none"
        raise ReductionError(
            f"{label}: its mesh does not give the facets of face "
            f"{how.face!r}, so the area around each of its points is not "
            f"known; it gives facets for {named}")
    total = math.fsum(weights.values())
    return math.fsum(field.values[i] * w for i, w in weights.items()) / total


_reach = {}                 # mesh fingerprint -> how far a cell reaches
_nearest = {}               # (mesh fingerprint, place) -> distance to its nearest point


def _probe(field, how, label):
    import g4mapping
    from g4meshfield import Mesh
    mesh = field.mesh
    point = how.point
    place = (mesh.fingerprint(), point)
    nearest = _nearest.get(place)
    if nearest is None:
        nearest = math.sqrt(min(_d2(point, p) for p in mesh.points))
        if len(_nearest) >= 256:
            _nearest.clear()
        _nearest[place] = nearest
    reach = _reach_of(mesh)
    if nearest > reach:
        raise ReductionError(
            f"{label}: ({', '.join(_number(c) for c in point)}) m is "
            f"{nearest:.4g} m from the nearest place on {mesh.geometry}'s mesh, "
            f"further than its largest cell is across ({reach:.4g} m), so it is "
            f"not in the body. A probe reads the field where it was computed. "
            f"Coordinates are in the {mesh.frame!r} frame, in metres.")
    target = Mesh(mesh.geometry, mesh.frame, [point], "vertex",
                  # A probe stands for no body; one is only what a cloud of one
                  # point has to state to be a valid mesh.
                  measures=[1.0], support=mesh.support,
                  name=f"probe at {how.text()}")
    carried = g4mapping.map_field(field, target, f"consistent:{how.method}",
                                  label=f"{label} {how.text()}")
    return carried.values[0]


def _d2(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2


def _reach_of(mesh):
    key = mesh.fingerprint()
    held = _reach.get(key)
    if held is not None:
        return held
    points = mesh.points
    if mesh.cell_type == "vertex":
        power = 1.0 / 3.0 if mesh.support == "body" else 0.5
        reach = max(m ** power for m in mesh.measures)
    else:
        reach = 0.0
        for cell in mesh.cells:
            for a in range(len(cell)):
                for b in range(a + 1, len(cell)):
                    reach = max(reach, _d2(points[cell[a]], points[cell[b]]))
        reach = math.sqrt(reach)
    if len(_reach) > 64:
        _reach.clear()
    _reach[key] = reach
    return reach
