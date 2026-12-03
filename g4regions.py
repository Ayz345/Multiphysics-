"""
g4regions.py - the spatial system: geometry volumes as regions of matter that
evolve together.

The Geant4 pages already describe a geometry. This module reads that same
geometry and treats every volume as a region holding real matter: a mixture of
molecules, a temperature, an accumulated radiation damage state. Then it evolves
all of them at once, with the couplings that physically exist between touching
bodies worked out from the geometry rather than wired by hand.

    spec = SystemSpec.from_config(config)      # the Geant4 project geometry
    spec.regions["Target"].mixture = water
    model = spec.build()                       # a g4system.System
    result = model.run(t_end=3600, dt=10)

What happens simultaneously, inside one time integration:

    transport     Geant4 deposits energy region by region  (macro steps)
    chemistry     mass-action kinetics on the molecules in each region
    radiolysis    dose breaks molecules into radicals at their G values
    heat          conduction between touching regions, plus deposited power
    diffusion     species crossing the interfaces between regions
    solid state   displacement damage and defect kinetics where matter is solid

Every one of those reads the state the others are in at that instant, because
they share one state vector and one integrator. The chemistry sees the
temperature the heat equation has just reached; the damage model sees the dose
Geant4 measured; the next Geant4 step sees whatever the material became.


What this is not
----------------
Each region is one well-mixed box. There is no gradient inside a region and no
transport within it - splitting a body into layers is how you resolve a
gradient, and the layered-shape tool on the Geometry page exists for exactly
that. Interface areas and conduction lengths are derived from the shapes, which
is exact for concentric shells and nested bodies and approximate for anything
else. Diffusion is between region centres, not through a resolved profile.

No GUI dependencies. Nothing is written on import.
"""

import copy
import json
import math
import os

import g4cad
import g4mesh
import g4molecule
import g4motion
import g4physics
import g4placement
import g4system
from g4system import Block, Port, SystemError

MODULE_VERSION = 3

UNIT_M = {"mm": 1e-3, "cm": 1e-2, "m": 1.0}

AVOGADRO = 6.02214076e23
EV_JOULE = 1.602176634e-19
G_TO_MOL_PER_J = 1.0 / (100.0 * EV_JOULE * AVOGADRO)
BOLTZMANN_EV = 8.617333262e-5
MEV_JOULE = 1.602176634e-13


# ===========================================================================
# Geometry
# ===========================================================================

def _scale(volume):
    return UNIT_M.get(volume.get("unit", "cm"), 1e-2)


def _measured(volume, key):
    """What OpenCASCADE measured of a CAD part when it was described.

    Kept in the part's record (`g4cad.describe`), so a model with a part in it
    knows how much there is of it on a machine with no mesher - and in metres
    already, whatever the volume's own unit says about where it stands.
    """
    value = (volume.get("params") or {}).get(key)
    if not isinstance(value, (int, float)) or not value > 0:
        raise SystemError(
            f"{volume.get('name')}: its part's record holds no {key}. It is "
            f"written when the part is imported; import it again.")
    return float(value)


def _in_the_bore(child, mother):
    """Whether `child` sits wholly in the hollow of a tube or a sphere with an
    inner radius - where it takes none of the mother's material: every point
    of it within the inner radius of a sphere's centre, or of a tube's axis
    and within the tube's length (stage 7b, the cut's review 2, E1). Read by
    `_reach`, exact for each unturned primitive; a body with no exact rule
    here is not in the bore, and `_child_space` says it cannot tell."""
    if mother.get("shape") not in ("tube", "sphere"):
        return False
    m, c = _solid(mother), _solid(child)
    if m is None or c is None or m[2][1] <= 0:
        return False
    eps = 1e-12
    if m[0] == "sphere":
        return _reach(c, "centre")[1] <= m[2][1] + eps
    _near, far, zext = _reach(c, "axis")
    return far <= m[2][1] + eps and zext <= m[2][2] + eps


def _turned(volume):
    """Whether a volume states a rotation that is not none."""
    rotation = volume.get("rotation")
    if not rotation:
        return False
    values = rotation.values() if isinstance(rotation, dict) else rotation
    try:
        return any(abs(float(v)) > 0.0 for v in values)
    except (TypeError, ValueError):
        return True


def _solid(volume):
    """(shape, centre, dims) in metres for an unturned primitive in its
    mother's frame - box: (hx, hy, hz); tube: (r, rmin, h), axis z; sphere:
    (r, rmin) - or None for what has no exact rule here (a turned body, a part,
    a mesh)."""
    if _turned(volume) or volume.get("shape") not in ("box", "tube", "sphere"):
        return None
    p, s = volume["params"], _scale(volume)
    pos = volume.get("pos") or {}
    unit = UNIT_M.get(volume.get("pos_unit", "cm"), 1e-2)
    centre = tuple(float(pos.get(k, 0.0)) * unit for k in "xyz")
    if volume["shape"] == "box":
        return "box", centre, (float(p["half_x"]) * s, float(p["half_y"]) * s, float(p["half_z"]) * s)
    if volume["shape"] == "tube":
        return "tube", centre, (float(p["rmax"]) * s, float(p.get("rmin", 0.0)) * s, float(p["half_z"]) * s)
    return "sphere", centre, (float(p["rmax"]) * s, float(p.get("rmin", 0.0)) * s)


def _ring(off, r, rmin):
    """(nearest, farthest) distance from a point of the points of a ring
    (rmin..r) whose centre is `off` from it - the hollow in the middle
    counted, so a point inside the hole is rmin - off from the nearest."""
    return max(off - r, rmin - off, 0.0), off + r


def _reach(child, about):
    """(nearest, farthest) distance of a child solid's points from the mother's
    z axis (`about` "axis") or centre ("centre"), and its half-extent in z -
    exact for each primitive: a box's corners and faces, a tube's rim, bore
    and axis offset, a sphere's centre distance, radius and bore (a hollow
    child is its shell, not its envelope; the cut's review 2, E2)."""
    shape, (cx, cy, cz), d = child
    if shape == "box":
        hx, hy, hz = d
        if about == "axis":
            return (math.hypot(max(abs(cx) - hx, 0.0), max(abs(cy) - hy, 0.0)),
                    math.hypot(abs(cx) + hx, abs(cy) + hy), abs(cz) + hz)
        return (math.sqrt(max(abs(cx) - hx, 0.0) ** 2 + max(abs(cy) - hy, 0.0) ** 2
                          + max(abs(cz) - hz, 0.0) ** 2),
                math.sqrt((abs(cx) + hx) ** 2 + (abs(cy) + hy) ** 2 + (abs(cz) + hz) ** 2), None)
    if shape == "tube":
        r, rmin, h = d
        near, far = _ring(math.hypot(cx, cy), r, rmin)
        if about == "axis":
            return near, far, abs(cz) + h
        return math.hypot(near, max(abs(cz) - h, 0.0)), math.hypot(far, abs(cz) + h), None
    r, rmin = d
    if about == "axis":
        # a shell covers every line through its outer ball, so its bore
        # brings no point of it nearer the axis than its envelope's
        off = math.hypot(cx, cy)
        return max(off - r, 0.0), off + r, abs(cz) + r
    near, far = _ring(math.sqrt(cx * cx + cy * cy + cz * cz), r, rmin)
    return near, far, None


def _extent(solid):
    """Half-extents of a solid along x, y, z (exact for every primitive)."""
    shape, _c, d = solid
    if shape == "box":
        return d
    if shape == "tube":
        return d[0], d[0], d[2]
    return (d[0],) * 3


# Which pairs this decides exactly - child in mother, and two children - with
# the rule each uses (stage 7b, the cut's review 1, D1; Gate's ruling):
#   box mother:    any primitive child - its half-extents along each axis
#   tube mother:   any primitive child - nearest and farthest from the axis
#                  (corners, rim, sphere), and its z extent
#   sphere mother: any primitive child - nearest and farthest from the centre
#   hollow mother: in its bore where every point of the child is within its
#                  rmin - of a sphere's centre, or of a tube's axis and within
#                  its half_z (the cut's review 2, E1); otherwise as above,
#                  the child's nearest point no nearer than rmin
#   hollow child:  its shell - nearest and farthest of a ring or a shell
#                  (`_ring`), not of its envelope (review 2, E2)
#   siblings:      box-box (intervals); sphere-any (the other's nearest point
#                  from the sphere's centre within its radius, its farthest
#                  beyond its rmin); tube-tube and tube-box, axes parallel (the
#                  same against the tube's axis in x-y; the z intervals) - a
#                  hollow sibling by its shell, exact: each solid is connected
# A turned body, a part or a mesh has no exact rule here: "cannot tell".
def _child_space(child, mother):
    """
    What a placed child takes of its mother's material (stage 7b; Gate's
    rulings of 6 October - a placed child displaces its mother's material, as
    Geant4 has it): ("bore", 0.0) for a child in a hollow mother's bore,
    ("inside", its volume) for a child wholly inside the mother's material,
    ("crosses", the exact part inside) for a box sticking out of a box,
    ("refused", why) for a child crossing otherwise - decided exactly - and
    ("cannot", why) where no exact rule exists for the pair.
    """
    if _in_the_bore(child, mother):
        return "bore", 0.0
    c, m = _solid(child), _solid(mother)
    if c is None or m is None:
        return "cannot", (f"cannot tell whether {child.get('name')} is inside "
                          f"{mother.get('name')}: a turned body, a part or a mesh has "
                          "no exact rule here yet")
    eps = 1e-12
    shape, _mc, md = m
    if shape == "box":
        (cx, cy, cz), half = c[1], _extent(c)
        inside = all(abs(x) + h <= big + eps for x, h, big in zip((cx, cy, cz), half, md))
    elif shape == "tube":
        rmax, rmin, hz = md
        near, far, zext = _reach(c, "axis")
        inside = far <= rmax + eps and near + eps >= rmin and zext <= hz + eps
    else:
        rmax, rmin = md
        near, far, _z = _reach(c, "centre")
        inside = far <= rmax + eps and near + eps >= rmin
    if inside:
        return "inside", shape_volume(child)
    if shape == "box" and c[0] == "box":
        # two unturned boxes: the part inside is exact arithmetic, the overlap
        # of each axis (Gate's ruling (c), 6 October)
        share = 1.0
        for x, h, big in zip(c[1], c[2], md):
            share *= max(min(x + h, big) - max(x - h, -big), 0.0)
        return "crosses", share
    return "refused", "it crosses its mother's boundary"


def _cut_space(cutter, target, vols):
    """(space in m3, None) a body takes of another it names as cut out of, or (0, why) - by name."""
    if target is None:
        return 0.0, "there is no such body"
    shapes = (cutter.get("shape"), target.get("shape"))
    if shapes != ("tube", "tube") or _turned(cutter) or _turned(target):
        return 0.0, ("a cut has an exact rule here only for an unturned tube out of an unturned tube "
                     f"(this is a {shapes[0]} and a {shapes[1]})")
    if float((cutter.get("params") or {}).get("rmin", 0.0)):
        return 0.0, "a body that cuts another is a solid tube here (its rmin is not 0)"
    def described(volume):
        p, s = volume["params"], _scale(volume)
        x, y, z = g4placement.absolute_centre(volume, vols)
        return (x, y, z, float(p["rmax"]) * s, float(p.get("rmin", 0.0)) * s, float(p["half_z"]) * s)
    space = g4placement.tube_cut_volume(described(cutter), described(target))
    if space <= 0.0:
        return 0.0, "it does not touch it"
    return space, None


def _moved(solid, origin):
    """A solid as seen from `origin`: its centre less that point."""
    shape, centre, d = solid
    return shape, tuple(c - o for c, o in zip(centre, origin)), d


def _overlap(a, b):
    """Whether two children share space: True, False, or None where no exact
    rule exists for the pair (the table above `_child_space`). A hollow one
    is its shell (the cut's review 2, E2): each solid is connected, so it
    meets a shell or a ring exactly when its nearest point from the other's
    centre or axis is within the outer radius and its farthest beyond the
    inner one."""
    sa, sb = _solid(a), _solid(b)
    if sa is None or sb is None:
        return None
    eps = 1e-12
    if sa[0] == "sphere" or sb[0] == "sphere":
        sphere, other = (sa, sb) if sa[0] == "sphere" else (sb, sa)
        near, far, _z = _reach(_moved(other, sphere[1]), "centre")
        return near < sphere[2][0] - eps and far > sphere[2][1] + eps
    za, zb = _extent(sa)[2], _extent(sb)[2]
    if abs(sa[1][2] - sb[1][2]) >= za + zb - eps:
        return False
    if sa[0] == "box" and sb[0] == "box":
        return all(abs(sa[1][i] - sb[1][i]) < sa[2][i] + sb[2][i] - eps for i in range(2))
    # a tube and a tube or a box, axes parallel: the ring in x-y, the z
    # intervals already overlapping
    tube, other = (sa, sb) if sa[0] == "tube" else (sb, sa)
    near, far, _z = _reach(_moved(other, tube[1]), "axis")
    return near < tube[2][0] - eps and far > tube[2][1] + eps


def _apart(a, b):
    """Two numbers printed with the fewest digits (3 to 8) that tell them
    apart, so a gap said is a gap seen (stage 7b, review 2, C3)."""
    for digits in range(3, 9):
        x, y = f"{a:.{digits}g}", f"{b:.{digits}g}"
        if x != y:
            return x, y
    return f"{a!r}", f"{b!r}"


def shape_volume(volume):
    """Volume in cubic metres, hollow shells included."""
    shape, p, s = volume["shape"], volume["params"], _scale(volume)
    if shape == "cad":
        return _measured(volume, "volume_m3")
    if shape == "mesh":
        # A mesh is held in millimetres, whatever the volume's own length unit
        # says - the export unit was applied when it was read.
        return g4mesh.cached_for_volume(volume).volume_mm3() * 1e-9
    if shape == "box":
        return 8.0 * p["half_x"] * p["half_y"] * p["half_z"] * s ** 3
    if shape == "sphere":
        rmax, rmin = p["rmax"] * s, p.get("rmin", 0.0) * s
        return 4.0 / 3.0 * math.pi * (rmax ** 3 - rmin ** 3)
    if shape == "tube":
        rmax, rmin = p["rmax"] * s, p.get("rmin", 0.0) * s
        return math.pi * (rmax ** 2 - rmin ** 2) * 2.0 * p["half_z"] * s
    raise SystemError(f"cannot compute the volume of a {shape!r}")


def outer_area(volume):
    """Outer surface area in square metres."""
    shape, p, s = volume["shape"], volume["params"], _scale(volume)
    if shape == "cad":
        return _measured(volume, "area_m2")
    if shape == "mesh":
        return g4mesh.cached_for_volume(volume).area_mm2() * 1e-6
    if shape == "box":
        hx, hy, hz = p["half_x"] * s, p["half_y"] * s, p["half_z"] * s
        return 8.0 * (hx * hy + hy * hz + hx * hz)
    if shape == "sphere":
        return 4.0 * math.pi * (p["rmax"] * s) ** 2
    if shape == "tube":
        rmax, rmin = p["rmax"] * s, p.get("rmin", 0.0) * s
        hz = p["half_z"] * s
        return (2.0 * math.pi * rmax * 2.0 * hz +
                2.0 * math.pi * (rmax ** 2 - rmin ** 2))
    raise SystemError(f"cannot compute the area of a {shape!r}")


def inner_area(volume):
    """Area of the inner face of a shell; zero for a solid body."""
    shape, p, s = volume["shape"], volume["params"], _scale(volume)
    rmin = p.get("rmin", 0.0) * s
    if rmin <= 0:
        return 0.0
    if shape == "sphere":
        return 4.0 * math.pi * rmin ** 2
    if shape == "tube":
        return 2.0 * math.pi * rmin * 2.0 * p["half_z"] * s
    return 0.0


# Centre in metres, following the mother chain up to the World: g4placement's,
# the one reading of a body's pos (stage 6b moved it there, unchanged, so a
# worker reads it with the standard library alone).
absolute_centre = g4placement.absolute_centre


def _radii(volume):
    s = _scale(volume)
    p = volume["params"]
    return p.get("rmin", 0.0) * s, p["rmax"] * s


def _box_extent(volume, by_name):
    cx, cy, cz = absolute_centre(volume, by_name)
    s = _scale(volume)
    p = volume["params"]
    hx, hy, hz = p["half_x"] * s, p["half_y"] * s, p["half_z"] * s
    return ((cx - hx, cx + hx), (cy - hy, cy + hy), (cz - hz, cz + hz))


def find_interfaces(volumes, tolerance=1e-9, cut=None, unmeasured=None):
    """
    Work out which regions touch, and across how much area.

    Three cases are recognised, which between them cover everything the geometry
    pages can build:

      containment   a body inside another shares its whole outer surface with it
      shells        concentric spheres or tubes whose radii meet, which is how
                    the layered-shape tool builds a stack
      boxes         two boxes meeting face to face, sharing their overlap

    Returns [(name_a, name_b, area_m2, distance_m)]. The distance is between the
    two bodies' characteristic mid-planes: a slab-equivalent thickness of V/A for
    each, halved and added, which is the length a conduction calculation wants.

    A pair whose share cannot be measured here (a CAD part where OpenCASCADE
    cannot be asked) gets no area, as any pair it cannot measure, and is
    appended to `unmeasured` as (name_a, name_b, why) where a list is given:
    the model step refuses it by name where a contact reader holds both
    (core finding F-7, R-213).
    """
    by_name = {v["name"]: v for v in volumes}
    interfaces = []

    def thickness(volume):
        # the material's own V over its outer A - less the space its children
        # take (`cut`, by name), as `characteristic_length` reads it (stage 7b,
        # the cut's review 1, D2)
        area = outer_area(volume)
        own = shape_volume(volume) - (cut or {}).get(volume["name"], 0.0)
        return own / area if area > 0 else 1e-6

    for i, a in enumerate(volumes):
        for b in volumes[i + 1:]:
            area = 0.0
            if b.get("mother") == a["name"]:
                area = outer_area(b)
            elif a.get("mother") == b["name"]:
                area = outer_area(a)
            elif a.get("mother") == b.get("mother"):
                try:
                    area = _sibling_contact(a, b, by_name, tolerance)
                except Unmeasured as error:
                    if unmeasured is not None:
                        unmeasured.append((a["name"], b["name"], str(error)))
            if area > tolerance:
                distance = 0.5 * (thickness(a) + thickness(b))
                interfaces.append((a["name"], b["name"], area, max(distance, 1e-9)))
    return interfaces


def _sibling_contact(a, b, by_name, tolerance):
    """
    Contact area between two volumes sharing a mother.

    The app's own shapes, unturned, by closed forms from their stated params
    (core finding F-7, R-203), each checked against OpenCASCADE's shared area:

      spheres    concentric shells meeting radius to radius; a sphere meets
                 anything else at a point, which is no area
      tubes      shells on one axis meeting radius to radius - the shell's
                 area over the overlap of their axial spans; two tubes
                 meeting end to end - the overlap of their end annuli, for any
                 offset of their (parallel) axes; side by side, a line
      boxes      two boxes face to face, the overlap of the faces
      box, tube  a tube's end on a box face, or a box face on a tube's end -
                 the annulus inside the face's rectangle; a tube's side on a
                 box face is a line

    The forms are worked along the axes the bodies are built on, so a turned
    box or tube is refused by name in every pair a form serves (R-204; stage
    6b, Gate's C3) - a spin about a tube's own axis too, though it changes
    nothing: letting one through is not this rule's.

    A CAD part beside anything is asked of OpenCASCADE, where the two may
    touch (R-205, `_occ_contact`): the shared faces of the two as built,
    placed and fragmented, summed.

    Meshes are left out here: what a mesh shares with a sibling cannot be
    measured, and a model that would conduct or diffuse across one refuses
    it by name instead (R-206, g4domain's _check_mesh_contacts).
    """
    shape_a, shape_b = a["shape"], b["shape"]
    if shape_a == "mesh" or shape_b == "mesh":
        return 0.0
    if shape_a == "cad" or shape_b == "cad":
        return _occ_contact(a, b, by_name)

    if shape_a == shape_b == "sphere":
        ca, cb = absolute_centre(a, by_name), absolute_centre(b, by_name)
        if _distance(ca, cb) > tolerance:
            return 0.0
        amin, amax = _radii(a)
        bmin, bmax = _radii(b)
        # They meet where one's outer radius is the other's inner radius.
        if abs(amax - bmin) < 1e-9:
            return 4.0 * math.pi * amax ** 2
        if abs(bmax - amin) < 1e-9:
            return 4.0 * math.pi * bmax ** 2
        return 0.0

    if not {shape_a, shape_b} <= {"box", "tube"}:
        return 0.0           # a sphere beside anything else: a point at most
    # Worked out along the axes the two are built on: a turned one would get
    # an area for a contact it does not have (stage 6b, Gate's C3; F-7 R-204).
    refused = g4placement.refuse_turned(
        (a, b), "the contact between two of the app's own shapes",
        "is worked out along the axes they are built on")
    if refused:
        raise SystemError(refused)

    if shape_a == shape_b == "tube":
        return _tube_contact(a, b, by_name, tolerance)

    if shape_a == shape_b == "box":
        ea, eb = _box_extent(a, by_name), _box_extent(b, by_name)
        for axis in range(3):
            touching = (abs(ea[axis][1] - eb[axis][0]) < 1e-9 or
                        abs(eb[axis][1] - ea[axis][0]) < 1e-9)
            if not touching:
                continue
            overlap = 1.0
            for other in range(3):
                if other == axis:
                    continue
                span = (min(ea[other][1], eb[other][1]) -
                        max(ea[other][0], eb[other][0]))
                if span <= 0:
                    overlap = 0.0
                    break
                overlap *= span
            if overlap > 0:
                return overlap
        return 0.0

    tube, box = (a, b) if shape_a == "tube" else (b, a)
    return _tube_end_on_box(tube, box, by_name)


def _tube_span(volume, by_name):
    """A tube's centre, its radii and its span along its own (z) axis, in metres."""
    centre = absolute_centre(volume, by_name)
    half = volume["params"]["half_z"] * _scale(volume)
    return centre, _radii(volume), (centre[2] - half, centre[2] + half)


def _tube_contact(a, b, by_name, tolerance):
    """Two unturned tubes: shells radius to radius, or end to end (R-203)."""
    ca, (amin, amax), za = _tube_span(a, by_name)
    cb, (bmin, bmax), zb = _tube_span(b, by_name)
    if _distance(ca, cb) <= tolerance:
        # One centre: the shells' area over the shorter length, as it was.
        half_z = min(a["params"]["half_z"] * _scale(a),
                     b["params"]["half_z"] * _scale(b))
        if abs(amax - bmin) < 1e-9:
            return 2.0 * math.pi * amax * 2.0 * half_z
        if abs(bmax - amin) < 1e-9:
            return 2.0 * math.pi * bmax * 2.0 * half_z
        return 0.0
    apart = math.hypot(ca[0] - cb[0], ca[1] - cb[1])
    if abs(za[1] - zb[0]) < 1e-9 or abs(zb[1] - za[0]) < 1e-9:
        return _annuli(amin, amax, bmin, bmax, apart)
    if apart <= tolerance:
        span = min(za[1], zb[1]) - max(za[0], zb[0])
        if span > 0:
            if abs(amax - bmin) < 1e-9:
                return 2.0 * math.pi * amax * span
            if abs(bmax - amin) < 1e-9:
                return 2.0 * math.pi * bmax * span
    return 0.0


def places_met(tube, other, by_name):
    """
    Where `other` meets tube `tube`, in the tube's own frame: a set of "end",
    "outer" (its outer cylinder), "bore" (its inner one) and "unplaced" (a
    face it cannot place, or OpenCASCADE not asked), empty where it meets it
    nowhere these say (F-7 R-216, R-220). A tube or a box, unturned: "end" on
    the planes of R-203's end-to-end and tube/box forms (shells radius to
    radius are the stack's own radii, `HeatStack1D._radial_face`). A CAD part:
    where the faces OpenCASCADE says the two share lie (`_faces_on_tube`).
    """
    if tube.get("shape") != "tube":
        return set()
    if other.get("shape") == "cad":
        faces = _occ_faces(tube, other, by_name)
        return {"unplaced"} if faces is None else _faces_on_tube(tube, faces, by_name)
    if other.get("shape") not in ("tube", "box"):
        return set()
    _centre, _radii_m, span = _tube_span(tube, by_name)
    if other.get("shape") == "tube":
        _c, _r, ends = _tube_span(other, by_name)
    else:
        ends = _box_extent(other, by_name)[2]
    return {"end"} if abs(span[1] - ends[0]) < 1e-9 or abs(ends[1] - span[0]) < 1e-9 else set()


def meets_a_tube_end(tube, other, by_name):
    """Whether `other` meets tube `tube` where its radial profile has no one
    cell to take it (F-7 R-207, R-220): across its END, or on more than one of
    its places, or where a face cannot be placed. A BORE or an OUTER contact
    alone is radial - the profile's front or back - and is not counted."""
    places = places_met(tube, other, by_name)
    return bool(places) and places not in ({"bore"}, {"outer"})


def radial_place(tube, other, by_name):
    """"bore" or "outer" where a CAD part meets tube `tube` on that one
    cylinder alone (R-220, R-221), else None."""
    if tube.get("shape") != "tube" or other.get("shape") != "cad":
        return None
    places = places_met(tube, other, by_name)
    return next(iter(places)) if places in ({"bore"}, {"outer"}) else None


def how_met(tube, other, by_name):
    """The words for where `other` meets tube `tube`, for a refusal: "across
    T's end", "at T's bore and across T's end", "on faces T's frame cannot
    place" (R-220)."""
    name = tube.get("name")
    places = places_met(tube, other, by_name)
    said = [f"at {name}'s bore" for p in ("bore",) if p in places]
    said += [f"at {name}'s outer side" for p in ("outer",) if p in places]
    said += [f"across {name}'s end" for p in ("end",) if p in places]
    said += [f"on faces {name}'s frame cannot place" for p in ("unplaced",) if p in places]
    return " and ".join(said) or f"across {name}'s end"


def ends_met(volumes, interfaces):
    """
    The tubes a found contact meets across an END, each with the bodies that
    meet it there: {tube: [body, ...]} (F-7 R-207, R-212). Siblings only, by
    R-203's end-to-end and tube/box forms, and a CAD partner by where its
    shared faces lie (R-216): at its end, on more than one place, or on a face
    that cannot be placed - a bore or an outer contact alone is radial and not
    counted (R-220, `meets_a_tube_end`); a contact with area, as found.

    A tube's radial profile has no cell at its end, so this one answer is what
    heat.stack_1d's compile refuses, what the catalog does not offer
    heat.stack_1d or contact.elastic_1d for, and what contact.elastic_1d
    refuses: the offer and the refusals cannot drift apart.
    """
    by_name = {v.get("name"): v for v in volumes}
    found = {}
    for a, b, area, _distance in interfaces:
        if area <= 0 or a not in by_name or b not in by_name:
            continue
        if by_name[a].get("mother") != by_name[b].get("mother"):
            continue
        for near, far in ((a, b), (b, a)):
            if meets_a_tube_end(by_name[near], by_name[far], by_name):
                found.setdefault(near, []).append(far)
    return found


def _tube_end_on_box(tube, box, by_name):
    """An unturned tube's end on an unturned box's z face, either way up: the
    annulus inside the face's rectangle (R-203). A side on a face is a line."""
    centre, (rmin, rmax), span = _tube_span(tube, by_name)
    extent = _box_extent(box, by_name)
    if abs(span[1] - extent[2][0]) < 1e-9 or abs(extent[2][1] - span[0]) < 1e-9:
        rect = (extent[0][0] - centre[0], extent[0][1] - centre[0],
                extent[1][0] - centre[1], extent[1][1] - centre[1])
        return max(_disc_in_rect(rmax, *rect) - _disc_in_rect(rmin, *rect), 0.0)
    return 0.0


def _lens(r1, r2, d):
    """The area two discs of radii r1 and r2, centres d apart, share."""
    if r1 <= 0 or r2 <= 0 or d >= r1 + r2:
        return 0.0
    if d <= abs(r1 - r2):
        return math.pi * min(r1, r2) ** 2
    a1 = r1 * r1 * math.acos((d * d + r1 * r1 - r2 * r2) / (2 * d * r1))
    a2 = r2 * r2 * math.acos((d * d + r2 * r2 - r1 * r1) / (2 * d * r2))
    kite = 0.5 * math.sqrt((-d + r1 + r2) * (d + r1 - r2) * (d - r1 + r2) * (d + r1 + r2))
    return a1 + a2 - kite


def _annuli(a_in, a_out, b_in, b_out, d):
    """The overlap of two annuli whose centres are d apart: each disc's lens
    with the other's, the bores taken out (inclusion-exclusion)."""
    found = (_lens(a_out, b_out, d) - _lens(a_out, b_in, d)
             - _lens(a_in, b_out, d) + _lens(a_in, b_in, d))
    return max(found, 0.0)


def _disc_strip(x, r):
    """The integral of sqrt(r^2 - x^2) from 0 to x, x clamped to the disc."""
    x = max(-r, min(r, x))
    return 0.5 * (x * math.sqrt(max(r * r - x * x, 0.0)) + r * r * math.asin(x / r))


def _disc_below(x, y, r):
    """The area of the disc of radius r at the origin with X <= x and Y <= y."""
    if r <= 0 or x <= -r or y <= -r:
        return 0.0
    x = min(x, r)
    if y >= r:
        return 2.0 * (_disc_strip(x, r) - _disc_strip(-r, r))
    w = math.sqrt(r * r - y * y)
    high = min(w, x)
    if y >= 0:
        full = 2.0 * (_disc_strip(x, r) - _disc_strip(-r, r))
        if high > -w:
            full -= (_disc_strip(high, r) - _disc_strip(-w, r)) - y * (high + w)
        return full
    if high <= -w:
        return 0.0
    return (_disc_strip(high, r) - _disc_strip(-w, r)) + y * (high + w)


def _disc_in_rect(r, x0, x1, y0, y1):
    """The disc of radius r at the origin inside [x0, x1] x [y0, y1]."""
    return (_disc_below(x1, y1, r) - _disc_below(x0, y1, r)
            - _disc_below(x1, y0, r) + _disc_below(x0, y0, r))


class Unmeasured(SystemError):
    """A pair whose shared area cannot be measured here; `find_interfaces`
    gives it no area and marks it (F-7 R-213)."""


# One OpenCASCADE answer per pair as placed, kept for the life of the process
# and written to no record (F-7 R-205): a geometry that moves is asked again
# only where it has moved. The area, and the shared faces as points sampled on
# each face's own surface (R-216), under one key for the pair either way round.
_OCC_CONTACTS = {}
_OCC_FACES = {}


def _occ_key(a, b, by_name):
    """The pair as placed, the same key either way round."""
    return json.dumps(sorted(json.dumps([v, _chain(v, by_name)], sort_keys=True, default=str)
                             for v in (a, b)))


def _local_box(volume):
    """A body's box in its own frame, metres: (low, high)."""
    shape, p = volume.get("shape"), volume.get("params") or {}
    if shape == "cad":
        box = [float(c) for c in p["box_m"]]
        return box[:3], box[3:]
    if shape == "mesh":
        low, high = g4mesh.cached_for_volume(volume).bounds_mm()
        return [c * 1e-3 for c in low], [c * 1e-3 for c in high]
    s = _scale(volume)
    if shape == "box":
        half = [p["half_x"] * s, p["half_y"] * s, p["half_z"] * s]
    elif shape == "tube":
        half = [p["rmax"] * s, p["rmax"] * s, p["half_z"] * s]
    elif shape == "sphere":
        half = [p["rmax"] * s] * 3
    else:
        raise SystemError(f"no box for a {shape!r}")
    return [-h for h in half], half


def may_touch(a, b, by_name):
    """
    Whether two bodies' boxes, each placed and turned where it stands, touch
    or overlap within 1e-9 of the larger box's largest side, on all three axes
    (F-7, D-7f's test). A body whose box cannot be read may touch: it is
    measured or refused by name, never taken as apart.
    """
    boxes = []
    for volume in (a, b):
        try:
            low, high = _local_box(volume)
            rotation, origin = g4cad.placement(volume, by_name, volume.get("name"))
        except Exception:
            return True
        corners = [(x, y, z) for x in (low[0], high[0]) for y in (low[1], high[1])
                   for z in (low[2], high[2])]
        placed = [[sum(rotation[i][j] * c[j] for j in range(3)) + origin[i]
                   for i in range(3)] for c in corners]
        boxes.append(([min(p[i] for p in placed) for i in range(3)],
                      [max(p[i] for p in placed) for i in range(3)]))
    (alo, ahi), (blo, bhi) = boxes
    size = max(max(h - l for l, h in zip(alo, ahi)), max(h - l for l, h in zip(blo, bhi)))
    slack = 1e-9 * size
    return all(alo[k] <= bhi[k] + slack and blo[k] <= ahi[k] + slack for k in range(3))


def _chain(volume, by_name):
    """A body's mothers up to the World, as stated: what places it."""
    found, mother = [], volume.get("mother")
    while mother in by_name and len(found) < 64:
        found.append(by_name[mother])
        mother = by_name[mother].get("mother")
    return found


def _occ_contact(a, b, by_name):
    """
    The area a CAD part shares with a sibling, by OpenCASCADE (F-7 R-205):
    `g4volmesh.what_they_share` - both built and placed as the mesher would,
    fragmented, the faces both own summed. Asked only where the two may touch
    (`may_touch`), and once per pair as placed. Two that overlap share a
    volume, not a face: 0.0, as before (core finding F-10's, not this one's).
    Where OpenCASCADE cannot be asked - gmsh absent, the part's file gone -
    this raises `Unmeasured` with the cause: `find_interfaces` gives the pair
    no area and marks it, and the model step refuses it by name only where a
    contact reader holds both (R-213).
    """
    if not may_touch(a, b, by_name):
        return 0.0
    key = _occ_key(a, b, by_name)
    if key in _OCC_CONTACTS:
        return _OCC_CONTACTS[key]
    import g4volmesh
    faces = []
    try:
        kind, value = g4volmesh.what_they_share(copy.deepcopy(a), copy.deepcopy(b),
                                                by_name, faces=faces)
    except Exception as error:
        raise Unmeasured(
            f"how much a CAD part shares with a sibling is measured by "
            f"OpenCASCADE (gmsh), which could not be asked here: {error}") from error
    area = float(value) if kind == "face" else 0.0
    _OCC_CONTACTS[key] = area
    _OCC_FACES[key] = faces if kind == "face" else []
    return area


def _occ_faces(a, b, by_name):
    """The faces a CAD part shares with a sibling, each as points sampled on
    its own surface in metres, as OpenCASCADE gave them with the area
    (`_occ_contact`, the same one answer); [] where the two share none, None
    where OpenCASCADE cannot be asked (F-7 R-216)."""
    key = _occ_key(a, b, by_name)
    if key not in _OCC_CONTACTS:
        try:
            _occ_contact(a, b, by_name)
        except Unmeasured:
            return None
    return _OCC_FACES.get(key, [])


def _faces_on_tube(tube, faces, by_name):
    """
    Where each of `faces` - what a CAD part shares with tube `tube`, each as
    points sampled on the face's own surface, in metres - lies, read in the
    tube's own frame (F-7 R-216, R-220): "end" on one end plane, "outer" on
    its outer cylinder, "bore" on its inner one; "unplaced" where it is on
    none of these alone (or has no points, or the tube cannot be placed) -
    refused, never guessed. Returns the set of places found.
    """
    try:
        rotation, origin = g4cad.placement(tube, by_name, tube.get("name"))
    except Exception:
        return {"unplaced"}
    half = tube["params"]["half_z"] * _scale(tube)
    rmin, rmax = _radii(tube)
    slack = 1e-6 * max(rmax, half)
    found = set()
    for points in faces:
        local = [[sum(float(rotation[j][i]) * (float(p[j]) - float(origin[j])) for j in range(3))
                  for i in range(3)] for p in points]
        if not local:
            found.add("unplaced")
            continue
        radii = [math.hypot(q[0], q[1]) for q in local]
        on = []
        if any(all(abs(q[2] - plane) <= slack for q in local) for plane in (half, -half)):
            on.append("end")
        if all(abs(r - rmax) <= slack for r in radii):
            on.append("outer")
        if rmin > 0 and all(abs(r - rmin) <= slack for r in radii):
            on.append("bore")
        found.add(on[0] if len(on) == 1 else "unplaced")
    return found


def touching_faces(a, b, by_name, tolerance=1e-9):
    """
    Which face of box `a` touches which face of box `b`: ('z+', 'z-'), or None.

    The interface between two of the app's own boxes, as `_sibling_contact`
    finds it - face to face along one axis, overlapping in the other two - but
    saying *which* faces, in the names `g4volmesh` gives them. Derived from the
    geometry each time and never written: a file's re-save must not grow a
    record nobody stated. None for anything that is not two boxes meeting that
    way.
    """
    if a.get("shape") != "box" or b.get("shape") != "box" \
            or a.get("mother") != b.get("mother"):
        return None
    refused = g4placement.refuse_turned(
        (a, b), "which faces of two boxes meet", "is told along their own axes")
    if refused:
        raise SystemError(refused)
    ea, eb = _box_extent(a, by_name), _box_extent(b, by_name)
    for axis in range(3):
        others = [k for k in range(3) if k != axis]
        if any(min(ea[k][1], eb[k][1]) - max(ea[k][0], eb[k][0]) <= 0
               for k in others):
            continue
        if abs(ea[axis][1] - eb[axis][0]) < tolerance:
            return f"{'xyz'[axis]}+", f"{'xyz'[axis]}-"
        if abs(eb[axis][1] - ea[axis][0]) < tolerance:
            return f"{'xyz'[axis]}-", f"{'xyz'[axis]}+"
    return None


def _distance(a, b):
    return math.dist(a, b)


# ===========================================================================
# Regions
# ===========================================================================

class Region:
    """
    One volume, with matter in it.

    `mixture` is what it is made of. `fixed_temperature` marks a region that is
    held at its starting temperature rather than solved for - a coolant channel,
    a body standing for its surroundings. (The World is no region: only Geant4
    reads it; a heat method reads its own ambient settings.) Chemistry and
    damage can be switched off per
    region, because running a full reaction network inside a lead shield is a
    waste of every timestep it costs.
    """

    def __init__(self, name, volume, mixture=None, temperature=293.15):
        self.name = name
        self.volume = volume            # the geometry dict from the config
        self.mixture = mixture
        self.temperature = float(temperature)
        self.fixed_temperature = False
        self.chemistry = True
        self.damage = False
        # Solid-state parameters, used when damage is on.
        self.displacement_energy = 40.0     # eV
        self.cascade_efficiency = 0.3
        self.defect_kinetics = False
        self.sink_strength = 1e14           # 1/m2
        # Where this body goes while the run happens. Kept on the region rather
        # than in the geometry because a moving rod is a system-model idea: the
        # Geant4 pages describe where a body starts, and this describes what
        # happens to it afterwards.
        self.motions = []
        self.notes = ""
        # Read from a file, never saved (as `g4study.Domain.stated`): for a
        # body a repeat's rule places, the description whose matter it takes,
        # and the keys its own entry stated - None where it had no entry - so
        # a save writes back what was stated, and what changed since (stage
        # 6b, review 9, D1).
        self.inherits_from = None
        self.cut = []                   # [(child, m3)] its children take of it
        self.stated_keys = None
        # The material of the study's table its matter is (stage 7b, M5a):
        # its mixture IS that entry's, resolved at load; None where the body
        # holds a mixture of its own. `_material_as_read` is that mixture as
        # read, so a save sees an edit made beside the name.
        self.material_name = None
        self._material_as_read = None
        # A mixture naming a material that was refused on reading, kept as
        # the file states it so a save writes it back unchanged, and the
        # sentence that refused it (at compile) - until a door names the body
        # or gives it a mixture of its own.
        self._mixture_refused = None
        self._material_refusal = None

    @staticmethod
    def mixture_from(data, library=None):
        """A mixture as a file writes it, read with `library`; None for none."""
        return g4molecule.Mixture.from_dict(data, library) if data else None

    def named_as(self, name):
        """This body's matter, just resolved from the study's material `name`,
        kept as that material's: the name, the matter as read, and nothing
        refused about it. Called by loading and by `SystemSpec.name_material`."""
        self.material_name = name
        self._material_as_read = self.mixture.to_dict(True) if self.mixture else None
        self._mixture_refused = None
        self._material_refusal = None

    def set_matter(self, mixture):
        """
        The one door that gives this body a mixture of its own - `mixture`, or
        None for a body emptied: the material it named, or the name refused on
        reading, is no longer its matter, and a save writes what was set here
        (M5a's review 1, AD4; Gate's ruling 8). The body panel's fill and
        Empty and the drafter's edit of a body's contents come through it; a
        mixture assigned beside a name by any other path is refused at save.
        """
        self.mixture = mixture
        self.material_name = None
        self._material_as_read = None
        self._mixture_refused = None
        self._material_refusal = None

    # -- derived from the geometry and the mixture --------------------------
    def volume_m3(self):
        """Its shape's volume less the space the bodies placed inside it take
        (`SystemSpec.sync_regions` sets `cut`; stage 7b): a child displaces
        its mother's material, as Geant4 has it."""
        return shape_volume(self.volume) - sum(space for _name, space in getattr(self, "cut", ()))

    def volume_litres(self):
        return self.volume_m3() * 1000.0

    def density(self):
        return self.mixture.effective_density() if self.mixture else 1.0

    def mass_kg(self):
        return self.density() * 1000.0 * self.volume_m3()

    def heat_capacity(self, temperature=None):
        """J/K for the whole region, at a temperature if one is given."""
        cp = self.mixture.heat_capacity(temperature) if self.mixture else 900.0
        return max(self.mass_kg() * cp, 1e-12)

    def conductivity(self, temperature=None):
        return (self.mixture.thermal_conductivity(temperature)
                if self.mixture else 1.0)

    def material_property(self, name, temperature=None):
        """One property of what fills this body, with its provenance."""
        if not self.mixture:
            return None
        return self.mixture.property(name, temperature)

    def mean_molar_mass(self):
        return self.mixture.mean_molar_mass() if self.mixture else 55.85

    def describe(self):
        bits = [f"{self.volume['shape']}",
                f"{self.volume_m3() * 1e6:.4g} cm3",
                f"{self.mass_kg() * 1000:.4g} g"]
        if self.mixture:
            bits.append(self.mixture.describe())
        return "   ".join(bits)

    def to_dict(self, measured=True):
        return {
            "name": self.name,
            "mixture": self._mixture_written(measured),
            "temperature": self.temperature,
            "fixed_temperature": self.fixed_temperature,
            "chemistry": self.chemistry,
            "damage": self.damage,
            "displacement_energy": self.displacement_energy,
            "cascade_efficiency": self.cascade_efficiency,
            "defect_kinetics": self.defect_kinetics,
            "sink_strength": self.sink_strength,
            "motions": [m.to_dict() for m in self.motions],
            "notes": self.notes,
        }

    def _mixture_written(self, measured):
        """The mixture as a file holds it: {"material": name} for a body whose
        matter is a material of the study's table - never a mixture of its own
        beside the name. An edit of that matter made here is refused by name:
        a named material is defined once, in the table (stage 7b, M5a; Gate's
        condition 3). A body given a mixture of its own came through
        `set_matter`, which clears the name.

        A body whose name was refused on reading is written back as the file
        stated it while it holds no matter; a mixture put in it by any path
        but `set_matter` is refused, never dropped for the refused name (M5a's
        review 1, AD4: the fill was gone, with no word)."""
        door = (f"give {self.name} a mixture of its own (Region.set_matter: the body "
                f"panel's fill or Empty)")
        if self._mixture_refused is not None:
            if self.mixture is None:
                return self._mixture_refused
            raise SystemError(
                f"{self.name} was given matter here beside the material "
                f"{self._mixture_refused.get('material')!r} its file names, which was "
                f"refused on reading: {door}")
        if not self.material_name:
            return self.mixture.to_dict(measured) if self.mixture else None
        now = self.mixture.to_dict(True) if self.mixture else None
        if now != self._material_as_read:
            raise SystemError(
                f"{self.name}'s matter was changed here, and it is the material "
                f"{self.material_name!r} of the study's table: change that material, "
                f"which every body naming it shares, or {door}")
        return {"material": self.material_name}

    def load_dict(self, data, library=None):
        self.mixture = self.mixture_from(data.get("mixture"), library)
        self.temperature = data.get("temperature", 293.15)
        self.fixed_temperature = data.get("fixed_temperature", False)
        self.chemistry = data.get("chemistry", True)
        self.damage = data.get("damage", False)
        self.displacement_energy = data.get("displacement_energy", 40.0)
        self.cascade_efficiency = data.get("cascade_efficiency", 0.3)
        self.defect_kinetics = data.get("defect_kinetics", False)
        self.sink_strength = data.get("sink_strength", 1e14)
        self.motions = [g4motion.Motion.from_dict(d)
                        for d in data.get("motions", [])]
        self.notes = data.get("notes", "")
        return self

    def __repr__(self):
        return f"<Region {self.name}: {self.describe()}>"


# ===========================================================================
# The evolving system, as one block
# ===========================================================================

class RegionField(Block):
    """
    Every region's state, integrated as one coupled system.

    The state vector runs region by region:

        [T, moles of each species..., (dpa, Cv, Ci if damage is on)]

    Species are global - the union of everything in every mixture, everything
    named in the reactions, and every radiolysis product. A region that has none
    of a species simply carries zero, which costs a little arithmetic and buys a
    great deal of simplicity: diffusion between regions is then a subtraction on
    matching indices rather than a mapping problem.

    Amounts are moles rather than concentrations, so that matter crossing an
    interface between regions of different sizes is conserved exactly. Rate laws
    still see concentrations - moles divided by the region's volume - because
    that is the unit every rate constant in the literature is quoted in.
    """

    TYPE = "region_field"
    LABEL = "Region field"
    CATEGORY = "System"
    DESCRIPTION = "All regions, evolving together."
    FEEDTHROUGH = "none"

    def __init__(self, name, spec):
        super().__init__(name)
        self.spec = spec
        self._prepared = False

    # -- preparation ---------------------------------------------------------
    def configure(self):
        spec = self.spec
        regions = [r for r in spec.region_list() if r.mixture]
        if not regions:
            raise SystemError(
                "no region has a mixture yet. Give at least one volume some "
                "matter on the Regions page.")
        self.regions = regions
        self.index = {r.name: i for i, r in enumerate(regions)}

        self.reactions = g4physics.parse_reactions(spec.reactions)
        self.species = spec.species_list()
        self.n_species = len(self.species)
        self.species_index = {s: i for i, s in enumerate(self.species)}

        for reaction in self.reactions:
            for _, name in list(reaction.reactants) + list(reaction.products):
                if name not in self.species_index:
                    raise SystemError(
                        f"the reaction set uses {name!r}, which is not in any "
                        "region's mixture and is not a listed product. Add it to "
                        "a mixture, or list it under transient species.")

        # Stoichiometry, precomputed once: the integrator walks this on every
        # substep and a stiff run makes a great many substeps.
        self._stoich = []
        for reaction in self.reactions:
            delta = {}
            for count, name in reaction.reactants:
                i = self.species_index[name]
                delta[i] = delta.get(i, 0.0) - count
            for count, name in reaction.products:
                i = self.species_index[name]
                delta[i] = delta.get(i, 0.0) + count
            orders = [(self.species_index[n], c) for c, n in reaction.reactants]
            self._stoich.append((orders, [(i, d) for i, d in delta.items() if d]))

        self._g = [(self.species_index[n], g * G_TO_MOL_PER_J)
                   for n, g in spec.g_values.items() if n in self.species_index]
        self._diffusivity = [spec.diffusivity.get(s, 0.0) for s in self.species]

        self.interfaces = [
            (self.index[a], self.index[b], area, distance)
            for a, b, area, distance in spec.interfaces()
            if a in self.index and b in self.index]

        # State layout.
        self._slots = []
        offset = 0
        for region in regions:
            entry = {"T": offset, "moles": offset + 1}
            offset += 1 + self.n_species
            if region.damage:
                entry["dpa"] = offset
                offset += 1
                if region.defect_kinetics:
                    entry["Cv"] = offset
                    entry["Ci"] = offset + 1
                    offset += 2
            self._slots.append(entry)
        self._n_state = offset
        self._prepared = True

    # -- declaration ---------------------------------------------------------
    def input_specs(self):
        ports = []
        for region in getattr(self, "regions", []) or self._safe_regions():
            ports.append(Port(f"dose_{region.name}", "dose_rate", "Gy/s",
                              default=0.0))
            ports.append(Port(f"niel_{region.name}", "dose_rate", "Gy/s",
                              default=0.0))
        return ports

    def _safe_regions(self):
        return [r for r in self.spec.region_list() if r.mixture]

    def output_specs(self):
        ports = []
        for region in self._safe_regions():
            ports.append(Port(f"{region.name}.T", "temperature", "K"))
            for species in self.spec.species_list():
                ports.append(Port(f"{region.name}.{species}", "concentration",
                                  "mol/L"))
            if region.damage:
                ports.append(Port(f"{region.name}.dpa", "dpa", "dpa"))
                if region.defect_kinetics:
                    ports.append(Port(f"{region.name}.Cv", "fraction", "at.frac"))
        return ports

    def state_names(self):
        if not getattr(self, "_prepared", False):
            try:
                self.configure()
            except SystemError:
                return []
        names = []
        for region in self.regions:
            names.append(f"{region.name}:T")
            names += [f"{region.name}:n_{s}" for s in self.species]
            if region.damage:
                names.append(f"{region.name}:dpa")
                if region.defect_kinetics:
                    names += [f"{region.name}:Cv", f"{region.name}:Ci"]
        return names

    def initial_state(self):
        y = [0.0] * self._n_state
        for i, region in enumerate(self.regions):
            slot = self._slots[i]
            y[slot["T"]] = region.temperature
            moles = region.mixture.initial_moles(region.volume_litres())
            for name, amount in moles.items():
                if name in self.species_index:
                    y[slot["moles"] + self.species_index[name]] = amount
        return y

    # -- physics -------------------------------------------------------------
    def derivatives(self, t, y, u):
        dy = [0.0] * self._n_state
        spec = self.spec
        n_species = self.n_species

        temperatures = [y[s["T"]] for s in self._slots]
        volumes_l = [r.volume_litres() for r in self.regions]

        for i, region in enumerate(self.regions):
            slot = self._slots[i]
            base = slot["moles"]
            volume_l = volumes_l[i]
            temperature = max(temperatures[i], 1.0)
            mass_kg = region.mass_kg()
            dose_rate = max(u.get(f"dose_{region.name}", 0.0), 0.0)
            niel_rate = max(u.get(f"niel_{region.name}", 0.0), 0.0)

            # ---- chemistry, on concentrations ----
            if region.chemistry and self.reactions:
                conc = [max(y[base + k], 0.0) / volume_l for k in range(n_species)]
                for reaction, (orders, delta) in zip(self.reactions, self._stoich):
                    rate = reaction.rate_constant(temperature)
                    if rate == 0.0:
                        continue
                    for idx, order in orders:
                        c = conc[idx]
                        if order == 1.0:
                            rate *= c
                        elif order == 2.0:
                            rate *= c * c
                        else:
                            rate = rate * (c ** order) if c > 0 else 0.0
                        if rate == 0.0:
                            break
                    if rate == 0.0:
                        continue
                    # mol/L/s -> mol/s for this region
                    flow = rate * volume_l
                    for idx, d in delta:
                        dy[base + idx] += d * flow

            # ---- radiolysis: dose breaks molecules ----
            if dose_rate and self._g and region.chemistry:
                # G [mol/J] * dose [J/kg/s] * mass [kg] = mol/s
                factor = dose_rate * mass_kg
                for idx, g_mol in self._g:
                    dy[base + idx] += g_mol * factor

            # ---- heat ----
            # Effectively all of the deposited energy ends up as heat. The part
            # that goes into breaking bonds is accounted separately above and is
            # a small fraction of a percent of the total, so counting the full
            # deposition here is not double counting to any accuracy that
            # matters.
            if not region.fixed_temperature:
                power = dose_rate * mass_kg                # Gy/s * kg = W
                dy[slot["T"]] += power / region.heat_capacity()

            # ---- displacement damage ----
            if region.damage:
                atoms_per_kg = 1000.0 * AVOGADRO / region.mean_molar_mass()
                ev_per_atom = niel_rate / (atoms_per_kg * EV_JOULE)
                dpa_rate = 0.8 * ev_per_atom / (2.0 * region.displacement_energy)
                dy[slot["dpa"]] += dpa_rate
                if region.defect_kinetics:
                    dy_cv, dy_ci = self._defects(region, y, slot, temperature,
                                                 dpa_rate)
                    dy[slot["Cv"]] += dy_cv
                    dy[slot["Ci"]] += dy_ci

        # ---- conduction and diffusion across interfaces ----
        for i, j, area, distance in self.interfaces:
            a, b = self.regions[i], self.regions[j]
            slot_a, slot_b = self._slots[i], self._slots[j]

            if spec.conduction:
                # Series resistance of the two halves, which is what makes an
                # insulating layer beside a conductor behave like an insulator.
                ka, kb = a.conductivity(), b.conductivity()
                if ka > 0 and kb > 0:
                    conductance = area / (0.5 * distance / ka + 0.5 * distance / kb)
                    flow = conductance * (temperatures[i] - temperatures[j])
                    if not a.fixed_temperature:
                        dy[slot_a["T"]] -= flow / a.heat_capacity()
                    if not b.fixed_temperature:
                        dy[slot_b["T"]] += flow / b.heat_capacity()

            if spec.diffusion:
                for k in range(n_species):
                    d = self._diffusivity[k]
                    if d <= 0:
                        continue
                    # mol/L -> mol/m3 is a factor of 1000.
                    ca = max(y[slot_a["moles"] + k], 0.0) / volumes_l[i] * 1000.0
                    cb = max(y[slot_b["moles"] + k], 0.0) / volumes_l[j] * 1000.0
                    flow = d * area / distance * (ca - cb)      # mol/s
                    dy[slot_a["moles"] + k] -= flow
                    dy[slot_b["moles"] + k] += flow

        # Nothing may go negative through solver error alone.
        for i in range(len(self.regions)):
            base = self._slots[i]["moles"]
            for k in range(n_species):
                if y[base + k] <= 0.0 and dy[base + k] < 0.0:
                    dy[base + k] = 0.0
        return dy

    def _defects(self, region, y, slot, temperature, dpa_rate):
        """Vacancy and interstitial rate theory - see g4physics.DefectKinetics."""
        cv = max(y[slot["Cv"]], 0.0)
        ci = max(y[slot["Ci"]], 0.0)
        kt = BOLTZMANN_EV * temperature
        dv = 1e-5 * math.exp(-1.3 / kt)
        di = 1e-7 * math.exp(-0.3 / kt)
        k_iv = 4.0 * math.pi * 5e-10 * (dv + di) / 1.18e-29
        production = dpa_rate * region.cascade_efficiency
        recombination = k_iv * cv * ci
        sink_v = region.sink_strength * dv * cv
        sink_i = region.sink_strength * 1.05 * di * ci
        return (production - recombination - sink_v,
                production - recombination - sink_i)

    # -- reporting -----------------------------------------------------------
    def outputs(self, t, y, u):
        out = {}
        for i, region in enumerate(self.regions):
            slot = self._slots[i]
            volume_l = region.volume_litres()
            out[f"{region.name}.T"] = y[slot["T"]]
            base = slot["moles"]
            for k, species in enumerate(self.species):
                out[f"{region.name}.{species}"] = max(y[base + k], 0.0) / volume_l
            if region.damage:
                out[f"{region.name}.dpa"] = y[slot["dpa"]]
                if region.defect_kinetics:
                    out[f"{region.name}.Cv"] = max(y[slot["Cv"]], 0.0)
        return out


# ===========================================================================
# The specification a workspace edits
# ===========================================================================

INHERITED = ("mixture", "temperature", "chemistry", "damage",
             "displacement_energy", "cascade_efficiency", "defect_kinetics",
             "sink_strength")
"""What an instance of a repeated body takes from its description's own entry
in a study's `regions`, where the file states none for the instance by name.

The principle (Gate's, approving this list): WHAT DESCRIBES THE MATTER
INHERITS - what fills the body and the state it starts in, which of its own
processes run in it, and the parameters of its matter those processes read.
WHAT IS DONE TO A BODY NEVER DOES - a held value, a motion, a load, an answer,
a goal - and neither does what is that body's own, its name and the notes
about it (`NOT_INHERITED`). Reading the description's own words, not assuming
(M1b; stage 6b, review 8, B10). A statement for the instance by name wins key
by key: what its own entry states is its own, and the rest of its matter is
still the description's - a body that states only where it starts is not left
with no matter (review 9, D2). A save writes the description's entry back as
the file stated it, and an instance's only as far as its own entry stated or
it has changed since (review 9, D1).

A description's entry that states a held temperature (`fixed_temperature`, a
held value, C4) or a motion (a body a rule places does not move on its own,
C12) is refused by name, pointing at the instances (`never_inherited`, asked
by `g4study.Study.stated_bodies`), rather than dropped. A load, an answer or a
goal is the study's, keyed by a body's name, and never reaches an instance
from its description at all. Every key a region entry holds is in one list or
the other, and a test holds every key the shipped files and `Region.to_dict`
write to that, so a new key cannot fall through either way silently."""

NOT_INHERITED = ("name", "fixed_temperature", "motions", "notes")
"""The keys of a region's entry an instance never takes from its
description's: its own name; what is done to it - a held temperature, a
motion; and the notes about that one body (see `INHERITED`)."""


def never_inherited(entry):
    """[what] a description's own `regions` entry states that no instance
    takes - a held temperature, a motion - so it is said, not dropped."""
    said = []
    if isinstance(entry, dict):
        if entry.get("fixed_temperature"):
            said.append("a held temperature")
        if entry.get("motions"):
            said.append("a motion")
    return said


DEFAULT_REACTIONS = """\
# Reactions between the molecules in your regions, one elementary step per line.
# Species must appear in some region's mixture, or be listed as transient below.
#
#   OH + OH -> H2O2          ; k=5.5e9
#   H2O2 -> 2 OH             ; A=1e14 Ea=200
"""


class SystemSpec:
    """
    Everything the spatial model needs, on top of the Geant4 geometry.

    Held separately from the geometry so that editing shapes on the Geometry
    page does not throw away the matter assigned to them: regions are matched by
    name, and a volume that appears later simply arrives without a mixture.
    """

    def __init__(self, config=None):
        self.config = config or {}
        self.regions = {}
        self.reactions = DEFAULT_REACTIONS
        self.g_values = {}            # species -> molecules per 100 eV
        self.diffusivity = {}         # species -> m2/s
        self.transients = []          # species that exist only in reactions
        self.conduction = True
        self.diffusion = True
        self.molecules = {}           # custom molecules, by name
        # A repeated body's own entry in the file's `regions`, as the file
        # states it: its instances take their matter from it, and a save
        # writes it back as read (stage 6b, review 9, D1).
        self.described = {}
        # The study's own copy of each material its bodies name, {name: entry}
        # as g4materials writes an entry (stage 7b, M5a), and what reading
        # the table or a body's name refused - each refused at compile, by name
        # (`material_refusals`): the table's kept here by name, a body's on the
        # body, so a door that names or fills it clears its own (M5a's review
        # 1, Gate's ruling 8).
        self.materials = {}
        self._table_refusals = {}
        self._materials_as_read = None      # the table as the file held it
        self.beam = {
            "mode": "off",            # off | constant | geant4
            "dose_rate": 0.0,         # Gy/s, applied to every region
            "region_doses": {},       # region -> Gy/s, for the constant mode
            "niel_fraction": 0.0,
            "events_per_step": 1000,
            "rate": 1e9,
            "energy_MeV": 6.0,
            "particle": "",
            "geant4_dir": "",
            "workdir": "",
        }
        self.solver = {"integrator": "ros2", "t_start": 0.0, "t_end": 3600.0,
                       "dt": 60.0, "rtol": 1e-6, "atol": 1e-15}
        if config:
            self.sync_regions()

    # -- regions -------------------------------------------------------------
    def volumes(self):
        return list(g4placement.volumes(self.config))

    def sync_regions(self):
        """
        Match regions to the geometry as it stands now.

        Volumes that have appeared get an empty region; volumes that have gone
        take their region with them. Everything else keeps what it had, which is
        the point of keying on the name. An instance that appears where its
        description held matter takes that matter (`INHERITED`) before the
        description's region goes: a repeat put on a body that has matter
        leaves every instance with it, not with none (stage 6b, review 8, B10).
        """
        names, table = set(), None
        for volume in self.volumes():
            name = volume["name"]
            names.add(name)
            if name in self.regions:
                self.regions[name].volume = volume
                continue
            region = Region(name, volume)
            if table is None:
                table = g4placement.instance_table(self.config)
            described = (self.regions.get(table[name][0].get("name"))
                         if name in table else None)
            if described is not None:
                for key in INHERITED:
                    setattr(region, key, copy.deepcopy(getattr(described, key)))
                self._name_as_described(region, described)
            self.regions[name] = region
        for name in list(self.regions):
            if name not in names:
                del self.regions[name]
        self._cut_children()
        return self.regions

    def _name_as_described(self, region, described):
        """An instance's matter named as its description's was: the material
        it names and its matter as read, or the name refused on reading, kept
        as the file states it, with the refusal said of the instance - so a
        repeat put on a body neither turns its material into a mixture of
        each instance's own nor drops a refused name (M5a's review 2, AE1)."""
        region.material_name = described.material_name
        region._material_as_read = copy.deepcopy(described._material_as_read)
        if described._mixture_refused is not None:
            stated = copy.deepcopy(described._mixture_refused)
            refused = self._named_material(
                region.name, {"mixture": stated}, self._library())[3]
            if refused:
                region._mixture_refused = stated
                region._material_refusal = refused
            else:
                # the table holds the name now: the instance is named by the
                # one resolver, never left with its description's old words
                # (Gate's ruling 10, extended)
                self.name_material(region, stated["material"])

    def _cut_children(self):
        """Each region's `cut`: the space the bodies placed inside it take of
        its material (stage 7b, Gate's ruling of 6 October), and
        `_nesting_refused`, what cannot be cut, by name - a child crossing its
        mother, two children that overlap, a turned body, a part or a mesh."""
        cuts, self._cutting, self._nesting_refused, self._crossing = self._cuts(self.volumes())
        for name, region in self.regions.items():
            region.cut = cuts[name]

    def cuts_at(self, config):
        """(each region's `cut` {name: [(child, m3)]}, what cannot be cut [sentence]) at the geometry `config`, by the
        one rule `_cut_children` cuts the written geometry by. An engine handed a moved geometry is handed the volume
        of that geometry: the start's cut, kept, left KRUSTY's fuel grown into its heat-pipe holes 0.23 % light in its
        cell at 900 s (stage 9, M1-5)."""
        cuts, _cutting, refused, _crossing = self._cuts(list(g4placement.volumes(config)))
        return cuts, refused

    def _cuts(self, volumes):
        """(cuts {name: [(child, m3)]}, cutting, refused, crossing) of the regions at `volumes` - see `_cut_children`."""
        vols = {v["name"]: v for v in volumes}
        refused, inside, crossing = [], {}, []
        cuts = {name: [] for name in self.regions}
        for name, volume in vols.items():
            mother = volume.get("mother")
            if mother not in self.regions or mother not in vols:
                continue
            kind, what = _child_space(volume, vols[mother])
            if kind == "cannot":
                refused.append(f"{what}, so {mother}'s mass and heat capacity "
                               "cannot take its space out.")
            elif kind == "refused":
                refused.append(f"{name} inside {mother}: {what}, so {mother}'s "
                               "mass and heat capacity cannot take its space out.")
            elif kind in ("inside", "crosses"):
                inside.setdefault(mother, []).append(name)
                cuts[mother].append((name, what))
                if kind == "crosses":
                    crossing.append((name, mother, what / shape_volume(volume)))
        # A body that names the bodies it is cut out of (stage 8, M2-6 (b)): its
        # space in each is taken out of that body's material, exactly - a solid
        # vertical tube out of a vertical tube - or the cut is refused by name.
        cutting, pairs = [], set()
        for name, volume in vols.items():
            try:
                targets = g4placement.cuts_of(volume)
            except ValueError as error:
                refused.append(str(error) + ".")
                continue
            for target in targets:
                space, why = _cut_space(volume, vols.get(target), vols)
                if why:
                    refused.append(f"{name} names {target} as a body it is cut out of, and {why}.")
                    continue
                pairs.add((name, target))
                cutting.append((name, target, space))
                if target in self.regions:
                    cuts[target].append((name, space))
                # Where both lie in one mother, the mother has given the target's
                # whole shape: the part the cutter takes of it is the cutter's
                # already, and is not taken twice.
                mother = volume.get("mother")
                if mother == vols[target].get("mother") and mother in self.regions:
                    held = cuts[mother]
                    for i, (child, given) in enumerate(held):
                        if child == target:
                            held[i] = (child, given - space)
        for mother, children in inside.items():
            for i, a in enumerate(children):
                for b in children[i + 1:]:
                    if (a, b) in pairs or (b, a) in pairs:
                        continue
                    met = _overlap(vols[a], vols[b])
                    if met:
                        refused.append(f"{a} and {b} inside {mother} overlap, so "
                                       f"the space they take of {mother} cannot "
                                       "be told.")
                    elif met is None:
                        refused.append(f"cannot tell whether {a} and {b} inside "
                                       f"{mother} overlap: no exact rule for the "
                                       "pair here yet.")
        return cuts, cutting, refused, crossing

    def cutting_bodies(self):
        """[(cutter, target, space)] for each body cut out of another it names (stage 8, M2-6 (b))."""
        if not hasattr(self, "_cutting"):
            self._cut_children()
        return list(self._cutting)

    def crossing_children(self):
        """[(child, mother, share inside)] for each child that sticks out of
        its mother - ill-formed for Geant4, cut by its exact part inside."""
        if not hasattr(self, "_crossing"):
            self._cut_children()
        return list(self._crossing)

    def nesting_refusals(self):
        """What `_cut_children` could not cut, each by name - a compile problem."""
        if not hasattr(self, "_nesting_refused"):
            self._cut_children()
        return list(self._nesting_refused)

    def region_list(self):
        order = [v["name"] for v in self.volumes()]
        return [self.regions[n] for n in order if n in self.regions]

    def active_regions(self):
        return [r for r in self.region_list() if r.mixture]

    def interfaces(self):
        volumes = [r.volume for r in self.active_regions()]
        cut = {r.name: sum(v for _n, v in getattr(r, "cut", ())) for r in self.active_regions()}
        return find_interfaces(volumes, cut=cut)

    def nested_notes(self):
        """
        One sentence per body whose children's space is cut out of it: what
        was cut and from whom (stage 7b, the cut; Gate's ruling of 6 October).
        A child in a hollow mother's bore takes none, and is not said.
        """
        out = []
        for name, region in self.regions.items():
            cut = getattr(region, "cut", None)
            if not cut:
                continue
            share = 100.0 * sum(v for _n, v in cut) / shape_volume(region.volume)
            names = ", ".join(f"{n}'s" for n, _v in cut)
            out.append(f"{name}'s mass and heat capacity are its own material: "
                       f"{names} space, {share:.3g} % of its shape, is cut out "
                       "of it, as Geant4 has it.")
        for child, mother, share in self.crossing_children():
            out.append(f"{child} sticks out of {mother}: {100 * share:.3g} % of it "
                       f"lies inside {mother} and only that part is cut out. The "
                       "geometry is ill-formed for Geant4 - a daughter that "
                       "protrudes from its mother - and a Geant4 engine refuses it.")
        return out

    def material_notes(self):
        """
        For a region whose mixture keeps no material's name but IS a ready-made
        material that holds measured properties: one sentence naming each
        measured value it is not running on, beside the estimate it is (stage
        7b, M0, (b)). Nothing is attached and no number moves.
        """
        import g4props
        out = []
        for name, region in self.regions.items():
            mixture = region.mixture
            # what loading its material's name said (a name checked, a stored
            # value the library no longer holds)
            out.extend(f"{name}'s material {note}"
                       for note in getattr(mixture, "load_notes", None) or [])
            if mixture is None or getattr(mixture, "label", None):
                continue
            recipe = g4molecule.recipe_matching(mixture)
            if recipe is None or not recipe.properties:
                continue
            measured = recipe.mixture()
            gaps = []
            for quantity in recipe.properties:
                estimate = g4props.mixture_property(quantity, mixture)
                known = g4props.mixture_property(quantity, measured)
                if (estimate.tier != known.tier or estimate.value != known.value) \
                        and estimate.value != known.value:
                    a, b = _apart(estimate.value, known.value)
                    gaps.append(f"{quantity} {a} {estimate.unit} "
                                f"({'estimated' if estimate.tier == 'mixed' else estimate.tier})"
                                f" where {b} was measured")
            if gaps:
                out.append(f"{name} has {recipe.name}'s composition and density, "
                           "but its file keeps no material's name, so it runs on "
                           f"estimates: {'; '.join(gaps)}.")
        return out

    def read_notes(self):
        """What the one reader for stored formulas said about this model's
        molecules - its own and its regions' - each once, in the order met:
        a formula that reads differently since stage 7b (g4molecule.read_stored)."""
        found = []
        molecules = list(self.molecules.values())
        for region in self.region_list():
            if region.mixture:
                molecules += region.mixture.molecules()
        for molecule in molecules:
            note = getattr(molecule, "read_note", None)
            if note and note not in found:
                found.append(note)
        return found

    # -- motion --------------------------------------------------------------
    def motions(self):
        """{body name: [Motion]} for every body that moves."""
        return {r.name: list(r.motions) for r in self.region_list() if r.motions}

    def moves(self):
        return bool(self.motions())

    def config_at(self, time=0.0, result=None):
        """
        The geometry as it stands at one moment.

        Everything that reads geometry - the preview, and eventually the Geant4
        regeneration - goes through here rather than through `config`, so that a
        body which moves is in the right place for all of them or for none.
        """
        laws = self.motions()
        if not laws:
            return self.config
        env = g4motion.signal_values(self, result=result, time=time)
        return g4motion.moved_config(self.config, laws, env)

    def motion_refusals(self, regions=None):
        """
        A motion stated on a body a repeat's rule places, refused by name.

        What moves is the body somebody wrote - `config_at` and the model's
        `geometry_at` move the written entries - so a motion on Tube#3 would
        move nothing while the reactivity read where it says Tube#3 is: a
        stated word two readers read and one ignores. Not built in 6b (stage
        6b, M3c; Gate's C12). The way out it says is a body of the person's
        own, under a name of their own: an instance's name is the rule's, and
        a body written under it is refused (review 8, B2).
        """
        table = g4placement.instance_table(self.config)
        out = []
        for region in (self.region_list() if regions is None else regions):
            if region.name in table and (region.motions or regions is not None):
                description = table[region.name][0].get("name")
                out.append(
                    f"{region.name} is one of the bodies {description}'s rule "
                    f"places, and a body a rule places does not move on its "
                    f"own: what moves is the body somebody wrote. To move one, "
                    f"write it out as a body of its own, under a name without "
                    f"{g4placement.MARK}.")
        return out

    def motion_problems(self):
        """Readable complaints about every motion, for the contract page."""
        allowed = set(g4motion.available_signals(self))
        out = []
        for region in self.region_list():
            for motion in region.motions:
                for problem in motion.problems(region.volume, allowed):
                    out.append(f"{region.name}: {problem}")
        return out

    # -- species -------------------------------------------------------------
    def species_list(self):
        """
        Every species the model carries, in a stable order.

        Molecules that regions are made of come first, then anything that only
        ever exists as a reaction intermediate.
        """
        names = []
        for region in self.active_regions():
            for molecule in region.mixture.molecules():
                if molecule.name not in names:
                    names.append(molecule.name)
        for extra in self.transients:
            if extra and extra not in names:
                names.append(extra)
        for extra in self.g_values:
            if extra not in names:
                names.append(extra)
        return names

    # -- building ------------------------------------------------------------
    def build(self, runtime_config=None):
        """
        Assemble a runnable g4system.System: the region field, plus whatever is
        driving it.
        """
        model = g4system.System(self.config.get("project_name", "System"))
        model.solver.update(self.solver)

        field = RegionField("regions", self)
        model.add(field)
        field.configure()

        mode = self.beam.get("mode", "off")
        if mode == "constant":
            self._add_constant_beam(model, field)
        elif mode == "geant4":
            self._add_geant4(model, field, runtime_config)
        return model

    def _add_constant_beam(self, model, field):
        """A dose rate you state, rather than one that is transported."""
        import g4blocks
        niel = float(self.beam.get("niel_fraction", 0.0))
        for region in field.regions:
            rate = float(self.beam["region_doses"].get(
                region.name, self.beam.get("dose_rate", 0.0)))
            if rate <= 0:
                continue
            source = g4blocks.Constant(f"dose_{region.name}", {"value": rate})
            model.add(source)
            model.connect(source.name, "out", "regions", f"dose_{region.name}")
            if niel > 0:
                model.connect(source.name, "out", "regions",
                              f"niel_{region.name}", scale=niel)

    def _add_geant4(self, model, field, runtime_config):
        import g4field
        block = g4field.Geant4Field("geant4", {
            "events_per_step": self.beam.get("events_per_step", 1000),
            "rate": self.beam.get("rate", 1e9),
            "energy_MeV": self.beam.get("energy_MeV", 6.0),
            "particle": self.beam.get("particle", ""),
            "niel_fraction": self.beam.get("niel_fraction", 0.0),
            "geant4_dir": self.beam.get("geant4_dir", ""),
            "workdir": self.beam.get("workdir", ""),
        })
        block.spec = self
        block.runtime_config = runtime_config or self.config
        model.add(block)
        for region in field.regions:
            model.connect("geant4", f"dose_{region.name}", "regions",
                          f"dose_{region.name}")
            model.connect("geant4", f"niel_{region.name}", "regions",
                          f"niel_{region.name}")

    # -- persistence ---------------------------------------------------------
    def _library(self):
        library = dict(g4molecule.MOLECULES)
        library.update(self.molecules)
        return library

    def _regions_as_stated(self, measured=True):
        """{name: entry} to write: every region's, and a repeated body's own
        entry as the file stated it (`described`) - an instance that takes
        its matter from it writing only what its own entry stated and what has
        changed since, so a file that states the matter once says it once
        after a save, and the next edit of the rule still reads it (stage 6b,
        review 9, D1)."""
        table = g4placement.instance_table(self.config)
        current = {by.get("name") for by, _number in table.values()}
        # the description's entry first, as a person writes it: the matter,
        # then what each instance says of itself
        written = {name: copy.deepcopy(self.described[name])
                   for name in sorted(current) if name in self.described}
        bases = {}
        for name, region in self.regions.items():
            full = region.to_dict(measured)
            source = region.inherits_from
            if source not in current or source not in self.described:
                written[name] = full
                continue
            if source not in bases:
                # the description's matter read as loading reads it: a name
                # it states resolved by the one resolver, or kept as refused,
                # so an instance naming it as its description does writes
                # nothing of its own (M5a's review 2, AE1)
                base = Region(name, region.volume)
                stated = {key: value for key, value
                          in self.described[source].items() if key in INHERITED}
                entry, named, own, refused = self._named_material(
                    name, stated, self._library())
                base.load_dict(entry, own)
                if refused:
                    base._mixture_refused = copy.deepcopy(stated["mixture"])
                if named:
                    base.named_as(named)
                bases[source] = base.to_dict(measured)
            stated = region.stated_keys or set()
            own = {key: value for key, value in full.items()
                   if key in stated
                   or (key != "name" and value != bases[source].get(key))}
            if own or region.stated_keys is not None:
                written[name] = own
        return written

    def to_dict(self, measured=True):
        """The model as a file holds it. `measured=False` writes it as before
        stage 7b's M0a - no material name, no measured values, no molecule's
        counts: the shipped files' makers, until M0b's re-make."""
        return {
            "format": "g4system-spatial",
            "version": MODULE_VERSION,
            "geometry": self.config,
            "regions": self._regions_as_stated(measured),
            "reactions": self.reactions,
            "g_values": dict(self.g_values),
            "diffusivity": dict(self.diffusivity),
            "transients": list(self.transients),
            "conduction": self.conduction,
            "diffusion": self.diffusion,
            "beam": dict(self.beam),
            "solver": dict(self.solver),
            "molecules": {n: m.to_dict(counts=measured) for n, m in self.molecules.items()},
            **self._materials_written(),
        }

    def save(self, path):
        # A part's path is written relative to the file that holds it, where
        # the part is beside it or below, so the two move together.
        folder = os.path.dirname(os.path.abspath(path))
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(g4cad.written(self.to_dict(), folder), fh, indent=2)
        return path

    def _materials_written(self):
        """{"materials": table} where the study has one: each entry read as
        the table's, and one refused on reading as the file held it - nothing
        the app could not read is dropped by a save."""
        raw = self._materials_as_read
        if raw is not None and not isinstance(raw, dict):
            return {"materials": raw}
        # An entry the file held is written back as read (or as refused); one
        # put here is written only while some body names it (Gate's ruling 8).
        named_now = {region.material_name for region in self.regions.values()}
        names = list(raw or {}) + [n for n in self.materials
                                   if n not in (raw or {}) and n in named_now]
        if not names:
            return {}
        return {"materials": {name: self.materials[name] if name in self.materials
                              else raw[name] for name in names}}

    @property
    def material_refusals(self):
        """What reading the table or a body's name refused, each a sentence -
        the table's first, then each body's - refused at compile, by name."""
        return list(self._table_refusals.values()) + [
            region._material_refusal for region in self.regions.values()
            if getattr(region, "_material_refusal", None)]

    def _read_materials(self, table):
        """The study's materials table, each entry of the shape g4materials
        writes and its digest its definition's; one that is not is refused by
        name (at compile) and not used."""
        self.materials = {}
        self._materials_as_read = copy.deepcopy(table)
        self._table_refused_again()

    def _table_refused_again(self):
        """What reading the table refuses, derived from what the file held
        and what the table holds now: an entry the file held that the table
        does not hold is checked as reading checks it - taken if it holds,
        refused by name if not. Reading and Undo's restore both come here."""
        import g4materials
        self._table_refusals = {}
        table = self._materials_as_read
        if table is None:
            return
        if not isinstance(table, dict):
            self._table_refusals[None] = (
                f"the study's materials table is of kind {type(table).__name__}, and "
                f"it is a table of materials by name")
            return
        for name, entry in table.items():
            if name in self.materials:
                continue
            try:
                self._checked_material(name, entry, "the study's material")
            except g4materials.CatalogError as error:
                self._table_refusals[name] = str(error)
                continue
            self.materials[name] = entry

    def restore_matter(self, regions, materials):
        """
        The door Undo takes a step back through (Gate's ruling 10, extended):
        the bodies and the study's table put back as a step took them, then
        what reading refuses derived again from the table restored, and every
        body's name resolved again by the one resolver - a name refused for
        want of an entry the restored table holds is cured, a name whose entry
        it no longer holds is refused by name. Nothing the window keeps is
        trusted for what was refused.
        """
        self.regions = regions
        self.materials = materials
        self._table_refused_again()
        for region in self.regions.values():
            refused = region._mixture_refused
            if region.material_name and region.material_name not in self.materials:
                stated = {"material": region.material_name}
                region.set_matter(None)
                region._mixture_refused = stated
                region._material_refusal = self._named_material(
                    region.name, {"mixture": stated}, self._library())[3]
            elif isinstance(refused, dict) and set(refused) == {"material"} \
                    and refused["material"] in self.materials:
                self.name_material(region, refused["material"])
        return self.regions

    @staticmethod
    def _checked_material(name, entry, what):
        """`entry` as the study's table holds one under `name` - of an entry's
        shape, its digest its definition's, kept under its own name - else a
        CatalogError by name."""
        import g4materials
        g4materials.check_entry(entry, f"{what} {name!r}")
        if entry["name"] != name:
            raise g4materials.CatalogError(
                f"{what} {name!r} is named {entry['name']!r} inside: a material is "
                f"kept under its own name")
        return entry

    def _library(self):
        """The molecules a mixture is read with: the shipped ones and the
        study's own."""
        library = dict(g4molecule.MOLECULES)
        library.update(self.molecules)
        return library

    def _named_material(self, body, entry, library):
        """`entry` with a named material's mixture in place of its name, the
        name, the molecule library to read it with, and what was refused. A
        body holding both a name and a mixture of its own, or naming a
        material the table does not hold, is refused by name (at compile) and
        holds no matter. The one resolver: loading and `name_material` both
        come through it."""
        mixture = entry.get("mixture") if isinstance(entry, dict) else None
        if not isinstance(mixture, dict) or "material" not in mixture:
            return entry, None, library, None
        named = mixture["material"]
        if set(mixture) != {"material"}:
            return dict(entry, mixture=None), None, library, (
                f"{body} names the material {named!r} and holds a mixture of its own "
                f"beside it ({', '.join(sorted(set(mixture) - {'material'}))}): a body "
                f"takes its matter from one place")
        if named not in self.materials:
            return dict(entry, mixture=None), None, library, (
                f"{body} names the material {named!r}, which the study's materials "
                f"table does not hold")
        material = self.materials[named]
        own = dict(library)
        for key, data in material["molecules"].items():
            own[key] = g4molecule.Molecule.from_dict(data)
        return dict(entry, mixture=material["mixture"]), named, own, None

    def name_material(self, region, name):
        """
        The door that makes a body's matter the study's material `name`
        (Gate's ruling 8): resolved by the one resolver loading uses, the
        name kept, anything refused on reading about the body gone; a save
        writes {"material": name}. A name the study's table does not hold is
        refused by name, the body unchanged. `region` is a Region or a body's
        name.
        """
        import g4materials
        region = self.regions[region] if isinstance(region, str) else region
        entry, named, own, refused = self._named_material(
            region.name, {"mixture": {"material": name}}, self._library())
        if refused:
            raise g4materials.CatalogError(refused)
        region.mixture = Region.mixture_from(entry["mixture"], own)
        region.named_as(named)
        return region

    def put_material(self, name, entry):
        """
        The door that puts a material in the study's table (Gate's ruling 8):
        `entry` checked first - refused by name as the catalog's `keep` and
        the table's reading refuse, nothing changed - then kept under `name`,
        and every body naming it, or whose reading was refused for want of
        it, resolved again from it: defined once, the table wins.
        """
        self._checked_material(name, entry, "the material")
        self.materials[name] = entry
        self._table_refusals.pop(name, None)
        for region in self.regions.values():
            if region.material_name == name or \
                    region._mixture_refused == {"material": name}:
                self.name_material(region, name)
        return entry

    @classmethod
    def from_dict(cls, data):
        if data.get("format") != "g4system-spatial":
            raise SystemError("that file is not a spatial system model.")
        spec = cls(data.get("geometry", {}))
        spec.molecules = {}
        for name, entry in (data.get("molecules") or {}).items():
            spec.molecules[name] = g4molecule.Molecule.from_dict(entry)
        library = spec._library()
        spec.sync_regions()
        spec._read_materials(data.get("materials"))
        saved = data.get("regions") or {}
        table = g4placement.instance_table(spec.config)
        spec.described = {
            name: copy.deepcopy(saved[name])
            for name in {by.get("name") for by, _number in table.values()}
            if isinstance(saved.get(name), dict)}
        for name, region in spec.regions.items():
            entry = saved.get(name)
            source = table[name][0].get("name") if name in table else None
            if source in spec.described:
                # the matter its description states, beneath what its own
                # entry states - which wins key by key (stage 6b, review 8,
                # B10; review 9, D2: a whole own entry had dropped the rest,
                # and a body that stated only its start was left with none)
                region.inherits_from = source
                region.stated_keys = (set(entry) if isinstance(entry, dict)
                                      else None)
                inherited = {key: value for key, value
                             in spec.described[source].items()
                             if key in INHERITED}
                entry = dict(inherited, **(entry if isinstance(entry, dict)
                                           else {}))
            if entry is not None:
                stated, (entry, named, own, refused) = entry, spec._named_material(
                    name, entry, library)
                region.load_dict(entry, own)
                if refused:
                    region._mixture_refused = copy.deepcopy(stated["mixture"])
                    region._material_refusal = refused
                if named:
                    region.named_as(named)
        spec.reactions = data.get("reactions", DEFAULT_REACTIONS)
        spec.g_values = dict(data.get("g_values", {}))
        spec.diffusivity = dict(data.get("diffusivity", {}))
        spec.transients = list(data.get("transients", []))
        spec.conduction = data.get("conduction", True)
        spec.diffusion = data.get("diffusion", True)
        beam = data.get("beam", {})
        if not isinstance(beam, dict):
            # A beam of another shape was a bare TypeError or ValueError out of
            # update (stage 8, M0's review 31, AH3).
            raise SystemError(
                f"the model's beam is {json.dumps(beam)[:60]}, not its settings: "
                f'write it as an object - {{"mode": "off"}} - or leave it out.')
        spec.beam.update(beam)
        spec.solver.update(data.get("solver", {}))
        return spec

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return cls.from_dict(
            g4cad.resolved(data, os.path.dirname(os.path.abspath(path))))

    @classmethod
    def from_config(cls, config):
        return cls(config)

    # -- checking ------------------------------------------------------------
    def problems(self):
        """Human-readable reasons this model cannot run yet."""
        issues = []
        active = self.active_regions()
        if not active:
            issues.append("No region has any matter in it. Give at least one "
                          "volume a mixture on the Regions page.")
        for region in active:
            if region.volume_m3() <= 0:
                issues.append(f"{region.name} has zero volume.")
            if region.mixture and not region.mixture.components:
                issues.append(f"{region.name} has an empty mixture.")
        try:
            reactions = g4physics.parse_reactions(self.reactions)
        except SystemError as e:
            issues.append(f"Reactions: {e}")
            reactions = []
        known = set(self.species_list())
        for reaction in reactions:
            for _, name in list(reaction.reactants) + list(reaction.products):
                if name not in known:
                    issues.append(
                        f"The reaction set uses {name!r}, which is in no "
                        "mixture. Add it to a region, or list it as a transient "
                        "species.")
                    break
        return issues

    def describe(self):
        active = self.active_regions()
        interfaces = self.interfaces()
        return (f"{len(active)} region(s) with matter, "
                f"{len(interfaces)} interface(s), "
                f"{len(self.species_list())} species")
