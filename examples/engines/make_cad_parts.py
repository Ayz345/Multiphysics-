"""Write the CAD parts the stage 6 studies and checks import.

    python examples/engines/make_cad_parts.py

A real part is wanted - a STEP file, with faces nobody here can name from a
shape - and downloading one needs permission this repository does not assume.
So the parts are built with gmsh's OpenCASCADE kernel, by boolean operations,
and written out as STEP: what a CAD system would hand over, made where it can
be made again.

    bracket.step       a plate 60 x 40 x 10 mm with a 12 mm hole through it
                       and a boss 16 mm across standing 12 mm proud - nine
                       faces, none of which a box, a tube or a sphere has
    tube_part.step     a hollow cylinder, bore 10 mm, skin 20 mm, 40 mm long:
                       the one part here with a closed form, so that an import
                       is held to an answer nobody chose. Declares millimetres
    tube_part_m.step   the same cylinder in a file that declares METRES. The
                       two must arrive the same size (roadmap stage 6: a part a
                       thousand times too large must not run silently)
    wall.step          an assembly: two slabs 20 x 20 mm, one 5 mm thick and
                       one 10 mm, stacked so that they touch on z = 5 mm. Two
                       solids in one file, each named in it - `Lower`, `Upper` -
                       the way a CAD system names the parts of an assembly. A
                       wall of two layers has a closed form, so the face they
                       share is held to an answer nobody chose
    bar_part.step      a square-section bar 10 x 10 x 40 mm. Repeated at a
                       pitch equal to its width, its instances meet face to
                       face - which a cylinder's cannot: those meet along a
                       line and share no area at all (stage 6b, M3c)
    holed_plate.step   a plate 80 x 30 x 10 mm bored with three holes of the
                       tube's own outer radius at 25 mm centres, so a tube
                       placed into one shares a CYLINDRICAL face with it - the
                       flagship's pipes-in-a-core in miniature (stage 6b, M3c)

Two things gmsh's STEP writer does that a maker has to know (both measured):
it declares millimetres whatever the numbers meant, so parts are built here in
millimetre numbers and the file is true; and it stamps the time into the
header, so the stamp is fixed here - a study keeps its part's SHA-256, and a
part that changed every time it was made again would be a changed part every
time. The metre file is the millimetre text with its one unit token restated
and its numbers a thousandth: OpenCASCADE honours the declaration, which is the
point of the test.

Needs gmsh. Writes beside itself, and prints each file's digest.
"""
import hashlib
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

import g4cad                                              # noqa: E402
STAMP = "2026-09-20T00:00:00"


def bracket(occ, scale=1.0):
    s = scale
    plate = occ.addBox(0, 0, 0, 60 * s, 40 * s, 10 * s)
    hole = occ.addCylinder(15 * s, 20 * s, 0, 0, 0, 10 * s, 6 * s)
    boss = occ.addCylinder(45 * s, 20 * s, 10 * s, 0, 0, 12 * s, 8 * s)
    cut, _ = occ.cut([(3, plate)], [(3, hole)])
    occ.fuse(cut, [(3, boss)])


def tube(occ, scale=1.0):
    s = scale
    skin = occ.addCylinder(0, 0, -20 * s, 0, 0, 40 * s, 10 * s)
    bore = occ.addCylinder(0, 0, -20 * s, 0, 0, 40 * s, 5 * s)
    occ.cut([(3, skin)], [(3, bore)])


def wall(occ, scale=1.0):
    s = scale
    occ.addBox(0, 0, 0, 20 * s, 20 * s, 5 * s)
    occ.addBox(0, 0, 5 * s, 20 * s, 20 * s, 10 * s)


def wall_lower(occ, scale=1.0):
    """The wall's lower slab alone, where it stands in wall.step."""
    s = scale
    occ.addBox(0, 0, 0, 20 * s, 20 * s, 5 * s)


def wall_upper(occ, scale=1.0):
    """The wall's upper slab alone, in its OWN frame - its corner at the
    origin, not where wall.step puts it: an assembly of two files is made by
    placing each (stage 6b)."""
    s = scale
    occ.addBox(0, 0, 0, 20 * s, 20 * s, 10 * s)


def bar(occ, scale=1.0):
    """A square-section bar, 10 x 10 mm and 40 mm long (stage 6b, M3c).

    Repeated at a pitch equal to its width, its instances meet FACE TO FACE:
    two planes, sharing a real area the fragment can hand back as one face
    carrying both names. The tube cannot do that job - it is a cylinder, and
    cylinders at a pitch equal to their diameter meet along a LINE, sharing an
    edge of no area at all. That case is worth its own test and gets one; this
    part is for the case that has a face."""
    s = scale
    occ.addBox(0, 0, 0, 10 * s, 10 * s, 40 * s)


def holed_plate(occ, scale=1.0):
    """A plate 80 x 30 x 10 mm bored with three holes of the tube's own outer
    radius, 10 mm, at 25 mm centres (stage 6b, M3c).

    The flagship's shape in miniature: pipes standing IN a core, not on it. A
    tube placed into a hole shares a CYLINDRICAL face with the plate - the
    surface the fragment must find and hand to both bodies - and the three
    tubes, 20 mm across at 25 mm centres, do not touch one another, so each
    shared face belongs to exactly one pair."""
    s = scale
    plate = occ.addBox(0, 0, 0, 80 * s, 30 * s, 10 * s)
    holes = [occ.addCylinder(x * s, 15 * s, 0, 0, 0, 10 * s, 10 * s)
             for x in (15, 40, 65)]
    occ.cut([(3, plate)], [(3, tag) for tag in holes])


def written(build, name, scale=1.0, declare_metres=False, products=()):
    import gmsh
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        # Said every time: OpenCASCADE keeps the last unit for the life of the
        # process. Under "MM" the numbers are written as they were built.
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
        gmsh.model.add(name)
        build(gmsh.model.occ, scale)
        gmsh.model.occ.synchronize()
        path = HERE / name
        g4cad.write_part(gmsh, path)
    finally:
        gmsh.finalize()
    text = path.read_text(encoding="utf-8")
    text, stamped = re.subn(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", STAMP, text)
    if stamped != 1:
        raise SystemExit(f"{name}: expected one time stamp, found {stamped}")
    if declare_metres:
        if text.count("SI_UNIT(.MILLI.,.METRE.)") != 1:
            raise SystemExit(f"{name}: expected one millimetre declaration")
        text = text.replace("SI_UNIT(.MILLI.,.METRE.)", "SI_UNIT($,.METRE.)")
    # gmsh names every part of an assembly after its own STEP writer. A CAD
    # system writes the part's own name there, and that name survives the
    # import (measured), so the file says which solid is which.
    # (It numbers its writes within a process, so the fourth file's parts are
    # "... 7.8 4.1" and "... 4.2": matched by their place, not by that count.)
    for index, product in enumerate(products, start=1):
        default = re.compile(r"'Open CASCADE STEP translator [0-9.]+ [0-9]+\."
                             + str(index) + "'")
        if len(default.findall(text)) != 2:     # a PRODUCT's id and its name
            raise SystemExit(f"{name}: expected part {index} named twice, "
                             f"found {len(default.findall(text))}")
        text = default.sub(f"'{product}'", text)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def main():
    made = [written(bracket, "bracket.step"),
            written(tube, "tube_part.step"),
            written(tube, "tube_part_m.step", scale=1e-3, declare_metres=True),
            written(wall, "wall.step", products=("Lower", "Upper")),
            # made after the four above, so each of those is written as it was
            written(wall_lower, "wall_lower.step"),
            written(wall_upper, "wall_upper.step"),
            # and these after those six, for the same reason: gmsh's STEP
            # writer numbers its writes within a process, and a part written
            # in a different place in the order is a different file
            written(bar, "bar_part.step"),
            written(holed_plate, "holed_plate.step")]
    for path in made:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        print(f"{path.name:<20} {path.stat().st_size:>7} bytes  {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
