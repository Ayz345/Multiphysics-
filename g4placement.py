"""
g4placement.py - the bodies a geometry holds, as written and as placed.

Roadmap stage 6b. A study's geometry lists its volumes once, the way somebody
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
"""


def described(config):
    """The volume list as written: the list itself, or [] where there is none."""
    found = (config or {}).get("volumes")
    return [] if found is None else found


def volumes(config):
    """The bodies as placed. Until a body can be placed more than once, the
    volume list as written - the same list."""
    return described(config)


_UNIT_M = {"mm": 1e-3, "cm": 1e-2, "m": 1.0}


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


def turned(volume):
    """Whether a body carries a turn: a stated `rotation` whose angle is not a
    stated 0. One that cannot be read counts as turned - whoever cannot honour
    a turn refuses it, and `g4cad.placement` says what is wrong with it."""
    rotation = (volume or {}).get("rotation")
    if rotation is None:
        return False
    angle = rotation.get("angle") if isinstance(rotation, dict) else None
    return not (isinstance(angle, (int, float)) and angle == 0)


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
