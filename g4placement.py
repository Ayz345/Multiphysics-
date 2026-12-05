"""
g4placement.py - the bodies a geometry holds, as written and as placed.

Stage 6b. A study's geometry lists its volumes once, the way somebody
wrote them. Two kinds of reader want that list, and they want different things
of it:

    described(config)   the list as written - the list object itself, so an
                        editor's change (a body added, renamed, removed) is the
                        file's change. The Geometry page, the dialogs and the
                        drafts read this.
    volumes(config)     the bodies as placed - what is meshed, drawn, solved
                        and handed to a solver. Everything downstream of the
                        editors reads this.

Today the two are the same list: nothing yet describes a body once and places
it several times, so every body placed is a body written. They are kept apart
now, in their own commit, so that the day a volume can be repeated by a rule
the editors keep editing the one entry somebody wrote and everything else sees
every instance of it - and not one reader has to be found again then. A test
reads the source for any reader that goes around these two.

What is placed is read, never written into. Code that writes into the entries
- a copy's positions at a moment, the colours a preview draws, the materials a
transport run is given - reads `described`, of its own copy: once the placed
bodies are built from a rule, a write into one would be lost without a word.
A test reads the source for that too.

A geometry with no volume list reads as empty to both. An editor that adds the
first body makes the list (`config.setdefault("volumes", [])`), as it did.

Nothing here computes geometry. No imports beyond the standard library, so a
solver's worker, which runs without NumPy, can read a geometry the same way.
A repeat's own turn is handed on as `instance_turn` and composed with the
body's own where rotation matrices are made (`g4cad.placement`, SciPy): this
module says WHERE a body goes, never what a turn multiplies out to.
"""

import math


class _NoVolumeList(list):
    """What `described` hands back where a configuration has no volume list:
    empty to read, and refusing a change - a body put into it would belong to
    no configuration and be lost without a word (stage 7b's review 1, B3)."""

    def _refuse(self, *_args, **_kwargs):
        raise SystemError("this configuration has no volume list, so a body "
                          "put into what was read would be lost; add it "
                          "through g4placement.add_described")

    append = extend = insert = remove = pop = clear = sort = reverse = _refuse
    __setitem__ = __delitem__ = __iadd__ = __imul__ = _refuse


def described(config):
    """The volume list as written: the list itself, or an empty list that
    refuses a change where there is none."""
    found = (config or {}).get("volumes")
    return _NoVolumeList() if found is None else found


def add_described(config, volume):
    """Add a body to the volume list as written, starting the list where there
    is none - the door a writer uses, so that stage 6b's accessor rule sees a
    write as it sees a read (Gate, 5 October 2026)."""
    config.setdefault("volumes", []).append(volume)
    return volume


def replace_described(config, name, volume):
    """Put `volume` in the place of the written body named `name` - the door
    for an edit (stage 7b's review 1, B3). A name the list does not hold is
    refused by name, never added in its place."""
    written = described(config)
    for index, existing in enumerate(written):
        if existing.get("name") == name:
            written[index] = volume
            return volume
    raise SystemError(f"no body named {name!r} is written in this "
                      "configuration, so it cannot be replaced")


def volumes(config):
    """The bodies as placed: every body written, and every INSTANCE of a body
    that states a `repeat` rule.

    A geometry where nobody repeats reads exactly as it was written - the same
    list, the same entries, by identity. Where somebody does, the body that
    states the rule is the DESCRIPTION and does not appear; its instances do,
    each a derived body of its own with its own name and its own place. A
    derived body is not the file's: it is read, never written into (a write
    would be lost without a word), which a test reads the source for.

    Every name written is checked first, rule or none (`_written`)."""
    written = _written(config)
    if not any(_rule(v) for v in written):
        return written
    _refuse_a_repeated_mother(written)
    placed, rules, by_rules = [], [], 0
    for volume in written:
        rule = _rule(volume)
        if rule is None:
            placed.append(volume)
        else:
            made = _instances(volume, rule)
            rules.append(f"{volume.get('name')} {len(made)}")
            by_rules += len(made)
            placed.extend(made)
    if by_rules > MOST:
        raise PlacementError(
            f"this geometry's rules place {by_rules} bodies "
            f"({', '.join(rules)}), and {MOST} is the most the rules of one "
            f"study may place. Every one of them is meshed, recorded and "
            f"answered for by name, so the cost is the whole study's, not one "
            f"rule's - measured on a bank of tubes of 6,257 nodes each: 49 of "
            f"them ran in 84 s, where the coupled study, study 28, ran in "
            f"100 s; 100 took 328 s and 1.8 GB, most of it spent asking each "
            f"whether it touches any other. Place fewer.")
    return placed


def instance_table(config):
    """{instance name: (the description it came from, its number)} for every
    instance the geometry places, and nothing for a body written once.

    The one way back from an instance to what describes it. A name is LOOKED UP
    here, never taken apart: `MARK` is only ever written by this module, and a
    written name that holds it is refused (`refuse_a_written_name`, asked of
    every body written by `volumes` and here), so no reader has to know what an
    instance name is made of."""
    table = {}
    for volume in _written(config):
        rule = _rule(volume)
        if rule is None:
            continue
        for number, instance in enumerate(_instances(volume, rule), start=1):
            table[instance["name"]] = (volume, number)
    return table


MARK = "#"
"""What separates an instance's name from its number. Written only here.

It is neither `.` (which separates a block from its signal, `series_for`'s
delimiter) nor `@` (which names the body a signal belongs to,
`<block>.mesh_deficit@<body>`), so an instance's name can be read by both."""

MOST = 49
"""The most bodies the RULES of one study may place, all its rules together.

A rule is a line in a file and a hundred bodies is a hundred meshes, records
and refusals nobody meant to ask for. The cost is the study's, not one rule's -
two rules of fifty cost what one of a hundred costs - so the count is taken
over every rule of the geometry. Above it the geometry is refused, naming each
rule and what it places. What it bounds is what rules place: a body written
out by hand is its writer's own doing, one at a time, and sixty of them place
as they always did (stage 6b, review 8, B6 - it had counted them only where
some rule placed a body too, and its refusal offered writing them out, which
costs the same, as a way round).

MEASURED, not guessed (23 September 2026; stage 6b, M3c; Gate's Q4), with the
ceiling lifted: the tube bank - the tube part, 6,257 nodes a tube, repeated
n x n - opened, resolved, compiled and run as the app does, against study 28's
own run on the same machine (99.9 s, the app at 131 MB):

    tubes   run      the app    meshfem's worker   of it, the touch question
      9       9.9 s    236 MB     7.3 s,   345 MB      0.5 s
     49      84.3 s    925 MB    68.5 s, 1,050 MB     31.6 s
     64     137.9 s  1,183 MB   111.1 s, 1,311 MB     63.4 s
    100     328.3 s  1,802 MB   284.1 s, 1,928 MB    209.3 s

Set at 49, the most that still runs within study 28's own time. What grows
fastest is the touch question - each instance asks it of every body, building
all of them afresh - and it is what a lattice of hundreds (the SMR's, last on
the stage notes' list) lifts first, asking it once for all; stage 8's ring of 8 to 12
heat pipes sits far under this. Probe: stage6b_measurements/probe/
m3c_ceiling.py, its outputs beside it."""

_AXES = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}


class PlacementError(ValueError):
    """A rule that cannot be honoured, said by name."""


def refuse_a_written_name(name):
    """'' or the refusal, by name, of a name somebody wrote for a body that
    holds `MARK`.

    `MARK` separates an instance from its number, and only this module writes
    it. A written `Tube#2` beside a repeated `Tube` would be two bodies of one
    name, and every map keyed by name would keep one of them without a word
    (review 8, B2) - so it is refused in every name written, the repeated
    body's own among them, wherever the placed bodies are read (`_written`),
    and asked by every door that writes a name before it writes one (the
    volume dialog, the layered-shape dialog)."""
    if not isinstance(name, str) or MARK not in name:
        return ""
    stem = name.split(MARK)[0] or "Tube"
    return (f"{name}: a body's name may not hold {MARK!r} - it is what "
            f"separates a repeated body's instance from its number "
            f"({stem}{MARK}1), and only a rule writes it. Name it without "
            f"{MARK}.")


def _written(config):
    """The volume list as written, every name in it asked
    `refuse_a_written_name` first: the one place every reader of the placed
    bodies passes, rule or none."""
    written = described(config)
    for volume in written:
        said = refuse_a_written_name(
            volume.get("name") if isinstance(volume, dict) else None)
        if said:
            raise PlacementError(said)
    return written


def _refuse_a_repeated_mother(written):
    """A repeated body is nobody's mother in 6b, said from both sides.

    Nine mothers would need a naming rule for their children - whose child is
    whose, and what a grandchild of an instance is called - and nothing needs
    one before stage 8's flagship. So a body that repeats may not be named as a
    mother, and a body whose mother repeats is refused by the same rule."""
    repeated = {v.get("name") for v in written if _rule(v)}
    repeated.discard(None)
    children = {}
    for volume in written:
        if not isinstance(volume, dict):
            continue
        mother = volume.get("mother")
        if mother in repeated:
            children.setdefault(mother, []).append(str(volume.get("name")))
    if not children:
        return
    said = "; ".join(f"{mother} is the mother of "
                     f"{', '.join(sorted(names))}"
                     for mother, names in sorted(children.items()))
    raise PlacementError(
        f"{said}. A body that a rule repeats is nobody's mother: nine mothers "
        f"would need a naming rule for their children, and nothing needs one "
        f"yet. Take the repeat off, or put the child where the instances are "
        f"placed rather than inside one.")


def _rule(volume):
    """The `repeat` a body states, or None. Anything else is refused by name:
    a rule nobody can read must not read as a body placed once."""
    if not isinstance(volume, dict):
        return None
    rule = volume.get("repeat")
    if rule is None:
        return None
    if not isinstance(rule, dict):
        raise PlacementError(
            f"{volume.get('name')}: its repeat is {type(rule).__name__}, and a "
            f"repeat is a rule - {{\"kind\": \"grid\"|\"ring\"|\"list\", ...}}.")
    return rule


def _instances(volume, rule):
    """The bodies a rule places: derived, each with its own name and place.

    Each is the description's own entry copied shallowly, with its own name,
    its own `pos` (the description's, plus the rule's offset, in the same
    `pos_unit` the body states), the rule's own turn where it has one, and NO
    `repeat` - an instance is placed once, and nothing repeats a repeat. The
    name it is given has passed `refuse_a_written_name` (`_written`)."""
    kind = rule.get("kind")
    places = _PLACES.get(kind)
    if places is None:
        raise PlacementError(
            f"{volume.get('name')}: its repeat is a {kind!r}, and a repeat is "
            f"one of {', '.join(sorted(_PLACES))}.")
    name = volume.get("name")
    if not isinstance(name, str) or not name:
        raise PlacementError("a body with no name states a repeat; an instance "
                             "is named after the body it repeats.")
    try:
        offsets = places(volume, rule)
    except PlacementError as error:
        # a rule's readers say what is wrong with the rule; which body wrote
        # it is said here, once, for all of them (review 8, B5; Gate's C13)
        raise PlacementError(f"{name}: {error}") from None
    pos = volume.get("pos") or {}
    made = []
    for number, (offset, turn) in enumerate(offsets, start=1):
        instance = dict(volume)
        instance.pop("repeat", None)
        instance["name"] = f"{name}{MARK}{number}"
        instance["pos"] = {"x": pos.get("x", 0.0) + offset[0],
                           "y": pos.get("y", 0.0) + offset[1],
                           "z": pos.get("z", 0.0) + offset[2]}
        if turn is not None:
            instance["instance_turn"] = turn
        made.append(instance)
    return made


def _counted(rule, key):
    value = rule.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise PlacementError(f"its repeat's {key} is {value!r}, and a count is "
                             f"a whole number of bodies, 1 or more.")
    return value


def _three(rule, key, what=None):
    value = rule.get(key)
    if (not isinstance(value, (list, tuple)) or len(value) != 3
            or not all(isinstance(n, (int, float)) for n in value)):
        raise PlacementError(f"its repeat's {what or key} is {value!r}, and it "
                             f"is three numbers, x y z, in the body's own "
                             f"pos_unit.")
    return [float(n) for n in value]


def _principal(axis):
    """("x"|"y"|"z", +1 or -1) for an axis a ring may go about.

    Either the letter, or the three numbers a `rotation` states its axis with,
    so somebody who has written one form does not have to learn the other. It
    must lie ALONG a principal axis: a ring about any other needs a frame built
    in the plane across it, which is OpenCASCADE's work and not this module's,
    and is refused by name until something needs it.

    An axis nobody stated is refused like one nobody can read: which way a
    ring goes round is not a thing to assume (M1b)."""
    if axis is None:
        raise PlacementError(
            "its repeat is a ring and states no axis, and a ring in 6b goes "
            "about \"x\", \"y\" or \"z\" (or the same as three numbers, "
            "[0, 0, 1]). Nothing is assumed: say which.")
    if isinstance(axis, str):
        if axis in _AXES:
            return axis, 1
    elif (isinstance(axis, (list, tuple)) and len(axis) == 3
            and all(isinstance(n, (int, float)) and not isinstance(n, bool)
                    for n in axis)):
        along = [i for i, n in enumerate(axis) if n]
        if len(along) == 1:
            index = along[0]
            return "xyz"[index], (1 if axis[index] > 0 else -1)
    raise PlacementError(
        f"its repeat goes about {axis!r}, and a ring in 6b goes about \"x\", "
        f"\"y\" or \"z\" (or the same as three numbers, [0, 0, 1]). Nothing "
        f"needs any other axis yet - the flagship's own ring is about z - and "
        f"a rule with no consumer is a rule nobody has measured.")


def _grid(volume, rule):
    """counts [nx, ny, nz] and pitch [px, py, pz]: a box of bodies growing in
    +x, +y, +z from the one the description places. Numbered x fastest, then
    y, then z, so a row reads in the order somebody would say it."""
    counts = rule.get("counts")
    if (not isinstance(counts, (list, tuple)) or len(counts) != 3
            or not all(isinstance(n, int) and not isinstance(n, bool) and n >= 1
                       for n in counts)):
        raise PlacementError(f"its repeat's counts are {counts!r}, and they are "
                             f"three whole numbers, 1 or more: how many in x, "
                             f"in y and in z.")
    pitch = _three(rule, "pitch")
    flat = [axis for axis, count, step in zip("xyz", counts, pitch)
            if count > 1 and step == 0]
    if flat:
        raise PlacementError(
            f"its repeat places {' and '.join(str(counts['xyz'.index(a)]) for a in flat)} "
            f"bodies along {' and '.join(flat)} at a pitch of 0 - every one on "
            f"top of the last. A pitch is how far apart they stand.")
    nx, ny, nz = counts
    return [((i * pitch[0], j * pitch[1], k * pitch[2]), None)
            for k in range(nz) for j in range(ny) for i in range(nx)]


def _ring(volume, rule):
    """count bodies evenly round an axis at a radius. What a ring means, clause
    by clause (Gate, C13 - each clause has its own test):

    CENTRE  The ring goes round the point where the description itself stands:
            its own `pos`, in its own pos_unit, summed up the mother chain as
            `absolute_centre` reads every body. No instance stands there.
    PLANE   The instances lie in the plane through that centre normal to
            `axis`: an instance's offset has nothing along the axis. The axis
            is the mother's, not the body's - the body's own `rotation` turns
            the body, never the ring (and a turned mother is refused).
    ANGLE   Instance i, numbered from 1, stands at start_angle + 360 (i - 1) /
            count degrees - degrees like `rotation` - from the ring's ZERO
            RADIUS, which is +x for a ring about z, +y about x and +z about y
            (the next axis round, right-handed), and turns the right-handed way
            about the axis as stated: an axis stated negative, [0, 0, -1], goes
            the other way round. With no start_angle the first instance stands
            on the zero radius.
    FACING  With face_outward, each instance is turned by its own angle about
            the ring's axis, AFTER the body's own turn (Q1: R_rule R_body,
            composed by SciPy in `g4cad.placement`).
            So whatever of the body pointed along the zero radius - after its
            own rotation - points along its own radius, outward, at every
            instance. Without it no instance is turned: each faces the way the
            description does.
    REFUSED A count, radius or axis that is absent or zero, by name: a number
            nobody gave is not assumed (M1b). An axis not along x, y or z - a
            ring about any other needs a frame built in the plane across it,
            and nothing needs one yet."""
    count = _counted(rule, "count")
    radius = rule.get("radius")
    if (not isinstance(radius, (int, float)) or isinstance(radius, bool)
            or radius <= 0):
        raise PlacementError(f"its repeat's radius is {radius!r}, and a radius "
                             f"is a number, greater than 0, in the body's own "
                             f"pos_unit. A ring of no radius is a body placed "
                             f"on top of itself.")
    axis, sense = _principal(rule.get("axis"))
    start = rule.get("start_angle", 0.0)
    if not isinstance(start, (int, float)) or isinstance(start, bool):
        raise PlacementError(f"its repeat's start_angle is {start!r}, and an "
                             f"angle is a number of degrees.")
    outward = bool(rule.get("face_outward", False))
    first, second = {"x": (1, 2), "y": (2, 0), "z": (0, 1)}[axis]
    made = []
    for number in range(count):
        angle = sense * (start + number * 360.0 / count)
        radians = math.radians(angle)
        offset = [0.0, 0.0, 0.0]
        offset[first] = radius * math.cos(radians)
        offset[second] = radius * math.sin(radians)
        turn = ({"axis": list(_AXES[axis]), "angle": angle} if outward else None)
        made.append((tuple(offset), turn))
    return made


def _list(volume, rule):
    """places: each body's own offset, and its own turn where it has one.
    Everything a rule cannot say, said one body at a time."""
    places = rule.get("places")
    if not isinstance(places, (list, tuple)) or not places:
        raise PlacementError(f"its repeat's places are {places!r}, and they are "
                             f"a list of at least one place.")
    made = []
    for index, place in enumerate(places, start=1):
        if not isinstance(place, dict):
            raise PlacementError(f"its repeat's place {index} is "
                                 f"{type(place).__name__}, and a place is "
                                 f"{{\"pos\": [x, y, z]}} with an optional "
                                 f"\"rotation\".")
        made.append((tuple(_three(place, "pos", f"place {index}'s pos")),
                     place.get("rotation")))
    return made


_PLACES = {"grid": _grid, "ring": _ring, "list": _list}


_UNIT_M = {"mm": 1e-3, "cm": 1e-2, "m": 1.0}


def lens_area(r, R, d):
    """The area two circles of radii r and R, centres d apart, have in common - exact."""
    if d >= r + R:
        return 0.0
    if d <= abs(R - r):
        return math.pi * min(r, R) ** 2
    a = r * r * math.acos((d * d + r * r - R * R) / (2.0 * d * r))
    b = R * R * math.acos((d * d + R * R - r * r) / (2.0 * d * R))
    return a + b - 0.5 * math.sqrt((-d + r + R) * (d + r - R) * (d - r + R) * (d + r + R))


def tube_cut_volume(cutter, target):
    """
    The volume of a solid vertical tube that lies in a vertical tube's material (its annulus, the bore left out) -
    exact: the circle's common area with the outer circle less that with the bore, times the length the two share
    (stage 8, M2-6 (b): KRUSTY's heat pipes in their slots in the fuel). Each is (x, y, z, rmax, rmin, half_z) in one
    frame and one unit; the cutter's rmin must be 0.
    """
    x, y, z, r, rmin, hz = cutter
    X, Y, Z, R, Rmin, HZ = target
    if rmin:
        raise ValueError("a body that cuts another is a solid tube here")
    d = math.hypot(x - X, y - Y)
    area = lens_area(r, R, d) - (lens_area(r, Rmin, d) if Rmin else 0.0)
    length = max(min(z + hz, Z + HZ) - max(z - hz, Z - HZ), 0.0)
    return max(area, 0.0) * length


def cuts_of(volume):
    """The names of the bodies `volume` is cut out of, as it states them ("cuts")."""
    stated = volume.get("cuts") or []
    if isinstance(stated, str) or not all(isinstance(n, str) and n for n in stated):
        raise ValueError(f"{volume.get('name')}: cuts is a list of the bodies it is cut out of, by name")
    return list(stated)


def absolute_centre(volume, by_name):
    """Centre in metres, following the mother chain up to the World.

    The one reading of a body's `pos`: the preview draws a body there,
    find_interfaces looks there, and `g4cad.placement` places it there. Here,
    with the standard library alone, so a worker and a script read it the same
    way (it was g4regions', which still answers to the name)."""
    x = y = z = 0.0
    current = volume
    seen = set()
    while current is not None:
        s = _UNIT_M.get(current.get("pos_unit", "cm"), 1e-2)
        pos = current.get("pos", {})
        x += pos.get("x", 0.0) * s
        y += pos.get("y", 0.0) * s
        z += pos.get("z", 0.0) * s
        mother = current.get("mother", "World")
        if mother in seen or mother not in by_name:
            break
        seen.add(mother)
        current = by_name[mother]
    return x, y, z


NOTHING_STATED = "nothing stated"
A_STATED_ZERO = "a stated zero"
A_TURN = "a turn"

TURN_KEYS = ("rotation", "instance_turn")
"""The two keys a turn can be stated under: the body's own, and the one its
repeat gave it. Both are read the same way by the same reader."""


def reading_of(turn):
    """What a stated turn IS, in one answer for every reader.

    NOTHING_STATED - no turn is stated at all.
    A_STATED_ZERO  - a turn is stated and it is the identity: an angle of 0,
                     whatever its axis says, since nothing turns by 0 degrees
                     about any axis at all. It is KEPT as stated (M1b) and
                     means unturned everywhere.
    A_TURN         - anything else, INCLUDING a turn nobody can read: whoever
                     cannot honour a turn refuses it, and the one that makes
                     the matrix says what is wrong with it.

    This is the single answer to "is a turn stated, and is it the identity".
    It reads the stated words and multiplies nothing, so the module that must
    run without NumPy can ask it and so can the one that makes matrices - and
    they cannot drift apart. They had: a stated zero with a zero or a missing
    axis was unturned to the readers that refuse a turn and a refusal to the
    one that makes the matrix, so a body passed four readers and failed in the
    mesher (Reviewer, review 7, A1; Gate: Ruling 1's fault in miniature)."""
    if turn is None:
        return NOTHING_STATED
    angle = turn.get("angle") if isinstance(turn, dict) else None
    if (isinstance(angle, (int, float)) and not isinstance(angle, bool)
            and angle == 0):
        return A_STATED_ZERO
    return A_TURN


def turned(volume):
    """Whether a body carries a turn anybody has to honour: under either key,
    a stated turn that is not a stated zero."""
    return any(reading_of((volume or {}).get(key)) == A_TURN
               for key in TURN_KEYS)


def refuse_turned(volumes, who, why):
    """'' or the refusal, by name, of every body in `volumes` that is turned,
    for a reader - `who` - that cannot honour a turn (`why`)."""
    names = sorted(str(v.get("name")) for v in volumes if turned(v))
    if not names:
        return ""
    return (f"{', '.join(names)} {'is' if len(names) == 1 else 'are'} turned "
            f"(a stated rotation), and {who} {why}. Take the rotation off, or "
            f"leave {'it' if len(names) == 1 else 'them'} to a reader that "
            f"places a body turned.")


def names(config):
    """The names a stated thing may point at: every body the study PLACES.

    A repeated body's own name is not among them - its instances' are. This is
    the one list every name check reads, so that "is there a body called X"
    has one answer (Gate, C11)."""
    return [str(v.get("name")) for v in volumes(config)
            if isinstance(v, dict) and v.get("name") is not None]


def refuse_a_name_that_is_not_a_body(name, config, what="it"):
    """'' or the refusal, by name, of a stated name that is not a body.

    Three answers, and the middle one is the point: a name that IS a body
    passes; a name that is a REPEATED BODY'S OWN says so and points at the
    instances, because somebody who wrote `Tube` meant something and should be
    told what to write instead; anything else is simply not a body.

    Every stated thing that points at a body asks this - an interface, a held
    value, a goal, a criterion, a connection, a reduction - so that one rule
    answers for all of them and a repeated body cannot be named by one door
    and refused by another. `what` is the one thing that names it, or a list
    of every thing that does (`g4study.names_refused`)."""
    placed = names(config)
    if str(name) in placed:
        return ""
    if isinstance(what, (list, tuple)):
        whats = list(dict.fromkeys(str(w) for w in what)) or ["it"]
        what = (whats[0] if len(whats) == 1 else
                ", ".join(whats[:-1]) + " and " + whats[-1])
        verb = "names" if len(whats) == 1 else "name"
    else:
        verb = "names"
    for volume in described(config):
        if str(volume.get("name")) != str(name) or not _rule(volume):
            continue
        made = [n for n, (by, _number) in instance_table(config).items()
                if by is volume]
        shown = ", ".join(made[:3]) + (" .. " + made[-1] if len(made) > 3 else "")
        return (f"{what} {verb} {name}, which a rule repeats {len(made)} times. "
                f"{name} is the description, not a body: name one of the "
                f"bodies it places - {shown}.")
    return (f"{what} {verb} {name}, and there is no body called that. The "
            f"bodies this geometry places are: {', '.join(placed) or 'none'}.")


def refuse_repeated(volumes, who, why):
    """'' or the refusal, by name, of every body in `volumes` that states a
    repeat, for a reader - `who` - that writes each body once (`why`).

    Said of the DESCRIPTION, not of its instances: a reader that cannot place
    nine tubes should name the rule somebody wrote, once, and not nine bodies
    nobody wrote."""
    said = []
    for volume in volumes:
        try:
            rule = _rule(volume)
        except PlacementError:
            rule = {"kind": "?"}
        if rule is not None:
            said.append(f"{volume.get('name')} ({rule.get('kind')})")
    if not said:
        return ""
    return (f"{', '.join(sorted(said))} {'is' if len(said) == 1 else 'are'} "
            f"repeated by a rule, and {who} {why}. Write the bodies out one by "
            f"one, or leave {'it' if len(said) == 1 else 'them'} to a reader "
            f"that places every instance.")


def refuse_placed(volumes, by_name, who, why):
    """'' or the refusal, by name and place, of every body in `volumes` that
    stands anywhere but its own origin - moved (its pos, up the mother chain)
    or turned - for a reader that holds a body where its own description
    puts it."""
    said = []
    for volume in volumes:
        x, y, z = absolute_centre(volume, by_name)
        if turned(volume) or x or y or z:
            said.append(f"{volume.get('name')} (its origin at ({x:.6g}, {y:.6g}, "
                        f"{z:.6g}) m" + (", turned" if turned(volume) else "") + ")")
    if not said:
        return ""
    return (f"{'; '.join(said)} {'is' if len(said) == 1 else 'are'} placed away "
            f"from {'its' if len(said) == 1 else 'their'} own origin, and {who} "
            f"{why}. A placed body there waits for the transport geometry to be "
            f"described from the app's own (stage 8); stand it at its origin, or "
            f"describe the transport model where the body stands.")
