"""
repro_stage6b_review7.py - probes for stage 6b, milestone 3, round 1 of 2:
M3a (c7f28de), the VolumeDialog mend (d26e26f) and M3b (41133c3). Prints what
the code does; a refusal is an outcome; nothing asserts.

    python tests/repro_stage6b_review7.py            every probe
    python tests/repro_stage6b_review7.py Z1 Z4      only those

Z1  every spelling of a turn, read by `g4placement.turned` and by
    `g4cad.placement`, and then on the real meshing path.
Z2  the files the placement scan walks, against the production files there are.
Z3  two boxes that touch face to face, edge to edge, corner to corner, within
    the tolerance and outside it.
Z4  a part meshed in its own frame and placed: node count, volume, deficit and
    every node against R x + t, at 10 m, 1000 m, 89.999 deg and 1e-6 deg.
Z5  Ruling 3's lineage: a neighbour that covers a named face whole, one that
    overhangs it, two that cover it between them, one that takes half, and one
    that leaves a sliver.
Z6  the transport refusal: study 28 as shipped, its Fuel moved, turned, turned
    a stated zero, and inside a mother whose offset it cancels.
Z7  the mended volume dialog, driven: saved untouched, a field cleared, a turn
    typed, the shape changed.

Z3, Z4, Z5 and Z7 need gmsh (and Tk for Z7); each says so and goes on.
"""

import copy
import json
import math
import os
import sys
import tempfile
import traceback
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)


def say(*parts):
    print(*parts, flush=True)


def short(text, width=150):
    text = " ".join(str(text).split())
    return text if len(text) <= width else text[:width - 3] + "..."


SPELLINGS = OrderedDict([
    ("no rotation key", None),
    ("axis z, angle 0", {"axis": [0, 0, 1], "angle": 0}),
    ("axis [0,0,0], angle 0", {"axis": [0, 0, 0], "angle": 0}),
    ("angle 0, no axis", {"angle": 0}),
    ("axis z, angle 90", {"axis": [0, 0, 1], "angle": 90}),
    ("axis [0,0,0], angle 90", {"axis": [0, 0, 0], "angle": 90}),
    ("rotation = 'none'", "none"),
    ("angle as a string", {"axis": [0, 0, 1], "angle": "0"}),
])


def a_box(name="Slab", pos=(0, 0, 0), rotation=None, half=(0.02, 0.02, 0.01)):
    volume = {"name": name, "shape": "box", "mother": "World", "unit": "m",
              "params": dict(zip(("half_x", "half_y", "half_z"), half)),
              "pos": dict(zip("xyz", pos)), "pos_unit": "m",
              "material": "G4_Al"}
    if rotation is not None:
        volume["rotation"] = rotation
    return volume


def Z1():
    say("\nZ1  a turn, read twice: g4placement.turned (whoever cannot honour a "
        "turn asks it) against g4cad.placement (whoever places the body)")
    import g4cad
    import g4placement
    say(f"  {'spelling':24s} {'turned':8s} placement")
    for label, rotation in SPELLINGS.items():
        volume = a_box(rotation=rotation)
        try:
            R, _t = g4cad.placement(volume, {"Slab": volume})
            got = ("identity" if all(abs(R[i][i] - 1) < 1e-15 for i in range(3))
                   else "a turn")
        except Exception as error:
            got = f"{type(error).__name__}: {short(error, 90)}"
        say(f"  {label:24s} {str(g4placement.turned(volume)):8s} {got}")
    say("  and on the real meshing path (g4volmesh.meshed_alone, a slab at "
        "z = 3 cm, meshed at 10 mm):")
    try:
        import g4volmesh
    except Exception as error:
        say(f"    gmsh is not here: {error}")
        return
    for label in ("no rotation key", "axis z, angle 0", "axis [0,0,0], angle 0",
                  "angle 0, no axis"):
        volume = a_box(pos=(0, 0, 0.03), rotation=SPELLINGS[label])
        try:
            body = g4volmesh.meshed_alone(volume, [volume], [])
            body.mesh(size=0.01)
            say(f"    {label:24s} meshed {body.record()['nodes']} nodes; "
                f"{getattr(body, 'placed_said', '')}")
        except Exception as error:
            say(f"    {label:24s} {type(error).__name__}: {short(error, 110)}")


def Z2():
    say("\nZ2  the files the placement scan walks, against the production "
        "files there are")
    import glob
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    import test_placement
    walked = {os.path.relpath(p, ROOT) for p in test_placement.production_files()}
    every = {os.path.relpath(p, ROOT)
             for pattern in ("*.py", "*.pyw", "scenarios/*.py",
                             "examples/engines/*.py")
             for p in glob.glob(os.path.join(ROOT, pattern))}
    say(f"  the scan walks {len(walked)} files")
    missed = sorted(every - walked)
    say(f"  production files it does not walk: {missed or 'none'}")
    for name in missed:
        with open(os.path.join(ROOT, name), encoding="utf-8",
                  errors="replace") as handle:
            source = handle.read()
        reads = [line for line in source.splitlines()
                 if '"volumes"' in line or "'volumes'" in line]
        say(f"    {name}: {len(reads)} line(s) mentioning the key"
            + (f" - {short(reads[0], 90)}" if reads else ""))


def Z3():
    say("\nZ3  two boxes, 20 mm each, meshed alone: what OCC calls touching")
    try:
        import g4volmesh
    except Exception as error:
        say(f"  gmsh is not here: {error}")
        return
    say(f"  TOUCH_TOLERANCE = {g4volmesh.TOUCH_TOLERANCE:g} m")
    A = a_box("A", (0, 0, 0), half=(0.01, 0.01, 0.01))
    cases = OrderedDict([
        ("face to face", (0.02, 0, 0)),
        ("edge to edge", (0.02, 0.02, 0)),
        ("corner to corner", (0.02, 0.02, 0.02)),
        ("a gap of 1e-8 m", (0.02 + 1e-8, 0, 0)),
        ("a gap of 1e-6 m", (0.02 + 1e-6, 0, 0)),
        ("overlapping", (0.015, 0, 0)),
    ])
    for label, pos in cases.items():
        B = a_box("B", pos, half=(0.01, 0.01, 0.01))
        try:
            g4volmesh.meshed_alone(A, [A, B], [])
            found = g4volmesh.touching(A, [A, B], {"A": A, "B": B})
            say(f"  {label:18s} meshed alone (touching says {found})")
        except Exception as error:
            say(f"  {label:18s} {type(error).__name__}: {short(error, 120)}")


def _placed_wall_body(name="Lower"):
    import g4placement
    import g4study
    study = g4study.Study.load(os.path.join(
        ROOT, "examples", "engines", "wall_placed_study.json"))
    config = study.spec().config_at(0.0)
    for volume in g4placement.described(config):
        if volume.get("name") == name:
            return copy.deepcopy(volume)
    raise LookupError(name)


def Z4():
    say("\nZ4  a part meshed in its own frame and its mesh placed (Addendum 4), "
        "against the same part unplaced - the placed wall's Lower at 1.5 mm")
    try:
        import numpy
        import g4volmesh
        from scipy.spatial.transform import Rotation
    except Exception as error:
        say(f"  not here: {error}")
        return
    lower = _placed_wall_body()

    def run(label, pos, rotation=None):
        volume = copy.deepcopy(lower)
        volume["pos"] = dict(zip("xyz", pos))
        volume.pop("rotation", None)
        if rotation:
            volume["rotation"] = rotation
        body = g4volmesh.meshed_alone(volume, [volume], [])
        body.mesh(size=0.0015)
        record = body.record()
        points = numpy.array([body.nodes[t] for t in sorted(body.nodes)])
        say(f"  {label:22s} {record['nodes']:5d} nodes  volume "
            f"{record['meshed_m3']:.12g}  deficit {record['deficit']:+.9f}")
        return record, points

    base, first = run("own frame (pos 0)", (0, 0, 0))
    for label, pos, rotation in (
            ("moved 10 m", (10, 0, 0), None),
            ("moved 1000 m", (1000, 0, 0), None),
            ("turned 89.999 deg", (0, 0, 0), {"axis": [0, 0, 1], "angle": 89.999}),
            ("turned 1e-6 deg", (0, 0, 0), {"axis": [0, 0, 1], "angle": 1e-6}),
            ("turned 90, moved 10 m", (10, 0, 0), {"axis": [0, 0, 1], "angle": 90})):
        try:
            record, points = run(label, pos, rotation)
            R = (numpy.eye(3) if not rotation else Rotation.from_rotvec(
                numpy.array(rotation["axis"], float)
                / numpy.linalg.norm(rotation["axis"])
                * math.radians(rotation["angle"])).as_matrix())
            expect = first @ R.T + numpy.array(pos, dtype=float)
            say(f"      nodes {'same' if record['nodes'] == base['nodes'] else 'DIFFER'}"
                f"; volume {abs(record['meshed_m3'] - base['meshed_m3']) / base['meshed_m3']:.1e} rel"
                f"; deficit {abs(record['deficit'] - base['deficit']):.1e}"
                f"; every node against R x + t {numpy.abs(points - expect).max():.1e} m")
        except Exception as error:
            say(f"  {label:22s} {type(error).__name__}: {short(error, 110)}")


def Z5():
    say("\nZ5  Ruling 3's lineage: what a neighbour does to a named face")
    try:
        import g4volmesh
        sys.path.insert(0, os.path.join(ROOT, "tests"))
        import test_placement as T
    except Exception as error:
        say(f"  gmsh is not here: {error}")
        return
    folder = tempfile.mkdtemp(prefix="review7_lineage_")
    lower_f = T.slab_file(folder, "lower.step", 20, 20, 5)
    files = {"cover": T.slab_file(folder, "cover.step", 20, 20, 10),
             "over": T.slab_file(folder, "over.step", 30, 30, 10),
             "half": T.slab_file(folder, "half.step", 10, 20, 10),
             "strip": T.slab_file(folder, "strip.step", 10, 20, 10),
             "almost": T.slab_file(folder, "almost.step", 19.999, 20, 10)}

    def run(label, others):
        lower = T.part("Lower", lower_f, {"under": 0.0, "lower_top": 0.005},
                       (0, 0, 0))
        volumes = [lower] + others
        try:
            bodies = g4volmesh.mesh_together(volumes, T.stated(volumes), 0.003)
            area = bodies["Lower"].face_area.get("lower_top")
            say(f"  {label:34s} lower_top "
                f"{'gone' if area is None else str(round(area * 1e6, 4)) + ' mm2'}")
            for note in bodies["Lower"].notes:
                if "lower_top" in note:
                    say(f"      {short(note, 130)}")
        except Exception as error:
            say(f"  {label:34s} {type(error).__name__}: {short(error, 120)}")

    run("a neighbour covers it whole",
        [T.part("Cover", files["cover"], {"top": 0.010}, (0, 0, 5))])
    run("a neighbour overhangs it",
        [T.part("Over", files["over"], {"top": 0.010}, (-5, -5, 5))])
    run("two neighbours, half each",
        [T.part("Half", files["half"], {"top": 0.010}, (0, 0, 5)),
         T.part("Strip", files["strip"], {"top": 0.010}, (10, 0, 5))])
    run("one neighbour takes half",
        [T.part("Half", files["half"], {"top": 0.010}, (0, 0, 5))])
    run("a neighbour leaves a 1 um strip",
        [T.part("Almost", files["almost"], {"top": 0.010}, (0, 0, 5))])


def Z6():
    say("\nZ6  the transport refusal (Gate's Q2): study 28, its Fuel placed")
    import g4blocks           # noqa: F401
    import g4catalog
    import g4compile
    import g4placement
    import g4study
    g4catalog._ensure_registered()

    def compiled(label, edit=None):
        study = g4study.Study.load(os.path.join(ROOT, "studies",
                                                "28_coupled_pin.json"))
        if edit:
            edit(study)
        plan = g4compile.compile_study(study, study.spec())
        said = [p for p in plan.problems if "Fuel" in p]
        say(f"  {label:34s} {'wired' if plan.wired() else 'refused'}: "
            f"{short(said[0], 130) if said else 'nothing names Fuel'}")

    def place(pos=None, rotation=None, mother=None):
        def edit(study):
            volumes = study.model["geometry"]["volumes"]
            if mother:
                volumes.append(mother)
            for volume in volumes:
                if volume.get("name") == "Fuel":
                    if pos is not None:
                        volume["pos"] = pos
                    if rotation is not None:
                        volume["rotation"] = rotation
                    if mother:
                        volume["mother"] = mother["name"]
        return edit

    compiled("as shipped")
    compiled("Fuel moved 1 cm in z", place(pos={"x": 0, "y": 0, "z": 1}))
    compiled("Fuel turned 90 about z",
             place(rotation={"axis": [0, 0, 1], "angle": 90}))
    compiled("Fuel turned a stated 0",
             place(rotation={"axis": [0, 0, 1], "angle": 0}))
    holder = {"name": "Holder", "shape": "tube", "mother": "World",
              "unit": "cm", "params": {"rmin": 0.0, "rmax": 2.0, "half_z": 25.0},
              "pos": {"x": 0, "y": 0, "z": 1}, "pos_unit": "cm",
              "material": "G4_AIR"}
    compiled("Fuel inside a mother it cancels",
             place(pos={"x": 0, "y": 0, "z": -1}, mother=holder))


def Z7():
    say("\nZ7  the mended volume dialog, driven on the placed wall's Lower "
        "(a part with its record)")
    try:
        import tkinter as tk
        import app as application
    except Exception as error:
        say(f"  no Tk here: {error}")
        return
    lower = _placed_wall_body()
    root = tk.Tk()
    root.withdraw()
    try:
        def drive(label, change):
            dialog = application.VolumeDialog(root, ["World"],
                                              ["G4_Fe", "G4_Cu"],
                                              copy.deepcopy(lower))
            change(dialog)
            dialog._on_save()
            out = dialog.result
            if out is None:
                say(f"  {label:28s} refused, nothing saved")
                return
            added = sorted(set(out) - set(lower))
            lost = sorted(set(lower) - set(out))
            moved = {k: (short(lower.get(k), 26), short(out.get(k), 26))
                     for k in set(out) | set(lower) if out.get(k) != lower.get(k)}
            say(f"  {label:28s} added {added} lost {lost}; changed {moved}")

        drive("saved with nothing touched", lambda d: None)
        drive("material cleared", lambda d: d.material_var.set(""))
        drive("colour cleared", lambda d: d.color_var.set(""))
        drive("pos z changed", lambda d: d.pos_z.set(7.0))
        drive("a turn typed", lambda d: (d.turn_angle.set(45.0),
                                         d.turn_axis[2].set(1.0)))
        drive("shape changed to box", lambda d: (d.shape_var.set("box"),
                                                 d._refresh_shape_fields()))
    finally:
        root.destroy()


PROBES = OrderedDict([("Z1", Z1), ("Z2", Z2), ("Z3", Z3), ("Z4", Z4),
                      ("Z5", Z5), ("Z6", Z6), ("Z7", Z7)])


def main(argv):
    say(f"repro_stage6b_review7 on {ROOT}")
    for name in [a for a in argv if a in PROBES] or list(PROBES):
        try:
            PROBES[name]()
        except Exception:
            say(f"  {name} stopped:\n" + traceback.format_exc())


if __name__ == "__main__":
    main(sys.argv[1:])
