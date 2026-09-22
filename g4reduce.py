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
    max, min             the extreme value at any location                 (local)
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
OPERATORS = ("max", "min", "volume_mean", "surface_mean", "probe", "mean", "sum")
STAGE_TWO = ("sum", "mean", "max", "min")     # what a profile wire always meant
DEFAULT_PROBE = "linear-cell-interpolation"

_SPEC = re.compile(r"^\s*([a-z_]+)\s*(?:\((.*)\))?\s*(?::\s*([a-z-]+))?\s*$")


class ReductionError(ValueError):
    """A reduction that cannot be made as it was named."""


class Reduction:
    """A parsed reduction: which operator, and on what."""

    __slots__ = ("operator", "face", "point", "method")

    def __init__(self, operator, face=None, point=None, method=None):
        self.operator = operator
        self.face = face
        self.point = point
        self.method = method

    def text(self):
        """The one way of writing this reduction, whatever way it was typed."""
        if self.operator == "probe":
            where = ", ".join(_number(c) for c in self.point)
            return f"probe({where}):{self.method}"
        if self.face is not None:
            return f"{self.operator}({self.face})"
        return self.operator

    def describe(self):
        """In words, for a goal's answer."""
        if self.operator == "probe":
            where = ", ".join(_number(c) for c in self.point)
            return f"the value at ({where}) m, by {self.method}"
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
    if inside is not None:
        if operator != "surface_mean":
            raise ReductionError(
                f"{spec!r}: {operator} takes nothing in brackets; only "
                f"surface_mean(face) and probe(x, y, z) do")
        face = inside.strip()
        if not face or "," in face:
            raise ReductionError(f"{spec!r}: surface_mean names one face, as "
                                 f"surface_mean(inner)")
        return Reduction("surface_mean", face=face)
    return Reduction(operator)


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

_numbers = {}               # (field digest, rule) -> the number it gave


def reduce(value, spec, label="a field"):
    """
    One number from `value` - a profile or a mesh field - by `spec`.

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
        return _reduce(value, how, label, on_a_mesh)
    key = (value.digest(), how.text())
    if key in _numbers:
        return _numbers[key]
    number = _reduce(value, how, label, on_a_mesh)
    if len(_numbers) >= 256:
        _numbers.clear()
    _numbers[key] = number
    return number


def _reduce(value, how, label, on_a_mesh):
    """The arithmetic, once the rule is parsed and the value is known a field."""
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
