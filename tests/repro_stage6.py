"""
repro_stage6.py - probes for the review of stage 6, milestone 1 (commit 0791cfe).

Each probe prints what the code does and keeps going when the code refuses: a
refusal is an outcome. Nothing here asserts. Run from a clean export:

    python tests/repro_stage6.py            every probe, no solver
    python tests/repro_stage6.py F1 F3      only those
    python tests/repro_stage6.py F1 --ccx   F1, and hand its deck to CalculiX
    python tests/repro_stage6.py F1 --ccx=C:/path/to/ccx_static.exe
                                            (an export has no solver of its own)

Needs gmsh (the parts are made here, by OpenCASCADE, in a temp folder).
Findings are in problems_stage6.md under the same letters.
"""

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4cad            # noqa: E402
import g4regions        # noqa: E402
import g4volmesh        # noqa: E402

WORK = tempfile.mkdtemp(prefix="repro_stage6_")
CCX = next((word.split("=", 1)[1] for word in sys.argv
            if word.startswith("--ccx=")), "")


def say(*words):
    print(*words, flush=True)


def outcome(label, call):
    """Run `call`, print what came back or what it refused with; never raise."""
    try:
        value = call()
        say(f"    {label}: {value}")
        return value
    except Exception as error:                      # a refusal is an outcome
        say(f"    {label}: REFUSED {type(error).__name__}: "
            f"{str(error)[:300]}")
        return None


def make_block(path, x=0.030, y=0.020, z=0.010, hole=False, stray=None):
    """A block, in metres, written by OpenCASCADE. x- stays where it is."""
    import gmsh
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setString("Geometry.OCCTargetUnit", "M")
        gmsh.model.add("make")
        solid = gmsh.model.occ.addBox(0, 0, 0, x, y, z)
        if hole:
            tool = gmsh.model.occ.addCylinder(x * 0.75, y / 2, 0, 0, 0, z,
                                              y / 5)
            gmsh.model.occ.cut([(3, solid)], [(3, tool)])
        if stray == "point":
            gmsh.model.occ.addPoint(x * 3, 0, 0)
        if stray == "surface":
            gmsh.model.occ.addRectangle(x * 2, 0, 0, x / 2, y / 2)
        gmsh.model.occ.synchronize()
        gmsh.write(path)
    finally:
        gmsh.finalize()
    return path


def volume_of(path, names, unit=None):
    """A `cad` volume as a study holds it, `names` = {name: picker(sig)}."""
    record, faces = g4cad.describe(path, unit=unit)
    for name, pick in names.items():
        record["faces"][name] = [sig for _tag, sig in faces if pick(sig)]
    return {"name": "Part", "shape": "cad", "unit": "m", "params": record,
            "material": "G4_Ti"}, faces


def at(axis, value):
    return lambda sig: (sig["type"] == "Plane"
                        and abs(sig["centre"][axis] - value) < 1e-9)


# ---------------------------------------------------------------------------
def F1(ccx=False):
    say("\nF1  two names on a part, one node set in the CalculiX deck")
    part = make_block(os.path.join(WORK, "f1.step"))
    pairs = (("end-a", "endMa"), ("Hot", "hot"), ("hot face", "hotface"),
             ("in+", "inP"))
    for first, second in pairs:
        say(f"  names {first!r} on x- held at 300 K, {second!r} on x+ at 400 K")
        volume, _ = volume_of(part, {first: at(0, 0.0), second: at(0, 0.030)})
        body = g4volmesh.Body.from_volume(volume)
        if outcome("mesh", lambda: body.mesh(size=0.005).report()) is None:
            continue
        deck = outcome("deck written",
                       lambda: len(body.heat_deck(22.0, {first: 300.0,
                                                         second: 400.0})))
        if deck is None:
            continue
        text = body.heat_deck(22.0, {first: 300.0, second: 400.0},
                              reactions=True)
        lines = text.splitlines()
        sets = [line for line in lines if line.startswith("*NSET, NSET=F_")]
        start = lines.index("*BOUNDARY")
        held = lines[start + 1:start + 3]
        say(f"    node sets declared: {sets}")
        say(f"    *BOUNDARY lines:    {held}")
        distinct = {line.split("NSET=", 1)[1].replace(" ", "").upper()
                    for line in sets}
        say(f"    distinct set names as CalculiX reads them (blanks out, "
            f"upper case): {len(distinct)} for {len(sets)} faces")
        _fem(body, first, second)
        if ccx:
            _ccx(text, body, first, second)
    say("  a name CalculiX cannot read as one word:")
    for name in ("top, left", "a*b", "x" * 90, "yüz"):
        volume, _ = volume_of(part, {name: at(0, 0.0), "far": at(0, 0.030)})
        body = g4volmesh.Body.from_volume(volume)
        if outcome(f"mesh with {name[:12]!r}",
                   lambda: body.mesh(size=0.005).report()[:40]) is None:
            continue
        outcome("  its set line", lambda: [
            line for line in body.heat_deck(
                22.0, {name: 300.0, "far": 400.0}).splitlines()
            if line.startswith("*NSET, NSET=F_")
            and line != "*NSET, NSET=F_far"][0][:70])


def _fem(body, first, second):
    """The same body and the same two held faces, by meshfem's other backend."""
    def solve():
        import g4native
        field = g4native.fem_conduction(
            body, body.to_mesh(), {first: 300.0, second: 400.0}, None, 0.0,
            22.0, "Part", precedence=())[0]
        return "; ".join(
            f"face {name!r} at "
            f"{min(field[n] for n in body.face_nodes[name]):.4f} to "
            f"{max(field[n] for n in body.face_nodes[name]):.4f} K"
            for name in (first, second))
    outcome("g4fem backend", solve)


def _ccx(text, body, first, second):
    exe = CCX or os.path.join(ROOT, "tools", "solvers", "calculix",
                              "ccx_static.exe")
    if not os.path.isfile(exe):
        say(f"    --ccx: no solver at {exe}; not run")
        return
    folder = tempfile.mkdtemp(prefix="f1_ccx_", dir=WORK)
    with open(os.path.join(folder, "deck.inp"), "w") as handle:
        handle.write(text)
    done = subprocess.run([exe, "-i", "deck"], cwd=folder, capture_output=True,
                          text=True, timeout=300)
    say(f"    ccx exit {done.returncode}")
    dat = os.path.join(folder, "deck.dat")
    if not os.path.isfile(dat):
        say("    ccx wrote no .dat:", done.stdout[-400:])
        return
    temps = {}
    with open(dat) as handle:
        block = None
        for line in handle:
            if "temperatures" in line:
                block = "NT" if "NALL" in line.upper() else None
                continue
            parts = line.split()
            if block == "NT" and len(parts) == 2:
                try:
                    temps[int(parts[0])] = float(parts[1])
                except ValueError:
                    block = None
    for name in (first, second):
        values = [temps[n] for n in body.face_nodes[name] if n in temps]
        if values:
            say(f"    CalculiX: face {name!r} is at {min(values):.4f} to "
                f"{max(values):.4f} K")


# ---------------------------------------------------------------------------
def F2():
    say("\nF2  a part edited away from its named face: whose volume is it")
    path = os.path.join(WORK, "f2.step")
    make_block(path, x=0.030)
    volume, _ = volume_of(path, {"root": at(0, 0.0)})
    spec_volume = dict(volume)
    say(f"  named on a 30 mm block: record volume_m3 "
        f"{volume['params']['volume_m3']:.6g}, area_m2 "
        f"{volume['params']['area_m2']:.6g}, box_m x+ "
        f"{volume['params']['box_m'][3]:.6g}")
    make_block(path, x=0.060)                    # the designer lengthens it
    say("  the file is now a 60 mm block; the face named root (x-) is as it was")
    body = g4volmesh.Body.from_volume(volume)
    outcome("mesh", lambda: body.mesh(size=0.005).report())
    say(f"    what the mesher says: {body.notes}")
    outcome("g4regions.shape_volume (what the model's mass, capacity and any "
            "W/m3 stand on)", lambda: g4regions.shape_volume(spec_volume))
    outcome("g4regions.outer_area", lambda: g4regions.outer_area(spec_volume))
    say(f"    OpenCASCADE, of the part that was meshed: {body.volume_m3:.6g} m3")
    say(f"    record's box_m x+ still {volume['params']['box_m'][3]:.6g} m, "
        f"digest still {volume['params']['digest'][:12]}..., file's now "
        f"{g4cad.digest(path)[:12]}...")
    say("  and a record whose numbers were typed, the file untouched:")
    typed = json.loads(json.dumps(volume))
    typed["params"]["digest"] = g4cad.digest(path)
    typed["params"]["volume_m3"] = 1.0
    outcome("shape_volume", lambda: g4regions.shape_volume(typed))
    body = g4volmesh.Body.from_volume(typed)
    outcome("mesh", lambda: body.mesh(size=0.005).report())
    say(f"    notes: {body.notes}")


# ---------------------------------------------------------------------------
def F3():
    say("\nF3  the changed-part note, by the two ways meshfem gets a mesh")
    import g4native
    path = os.path.join(WORK, "f3.step")
    make_block(path, x=0.030)
    volume, _ = volume_of(path, {"root": at(0, 0.0), "flank": at(1, 0.0)})
    make_block(path, x=0.030, hole=True)   # a hole through z- and z+, unnamed
    body = g4volmesh.Body.from_volume(volume)
    outcome("Body.mesh (the worker's way)",
            lambda: body.mesh(size=0.005).report()[:50])
    say(f"    notes on the body: {len(body.notes)} -> {body.notes[:1]}")
    make_block(path, x=0.060)
    volume2, _ = volume_of(path, {"root": at(0, 0.0)})
    make_block(path, x=0.090)
    body = g4volmesh.Body.from_volume(volume2)
    outcome("Body.mesh", lambda: body.mesh(size=0.005).report()[:50])
    say(f"    notes on the body: {len(body.notes)}")
    adapter = None
    for name in dir(g4native):
        kind = getattr(g4native, name)
        if getattr(kind, "ID", None) == "meshfem":
            adapter = kind
    say(f"    adapter: {adapter.__name__ if adapter else None}")
    if adapter is None:
        return

    def through_mesh_for():
        one = adapter.__new__(adapter)
        one.options = lambda: {"mesh_size": 0.005, "min_quality": 0.05}
        mesh = one.mesh_for("Part", {"volumes": [volume2]})
        return (f"{type(mesh).__name__} of {len(mesh.points)} points; carries "
                f"notes: {getattr(mesh, 'notes', 'no such attribute')}")
    outcome("mesh_for (the app's way, for a mapped wire)", through_mesh_for)


# ---------------------------------------------------------------------------
def F4():
    say("\nF4  is a face's signature the same before and after a mesh exists")
    import gmsh
    path = os.path.join(ROOT, "examples", "engines", "bracket.step")
    if not os.path.isfile(path):
        say("    no bracket.step here")
        return
    params = {"file": path}
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("f4")
        solid = g4cad.bring_in(gmsh, params)[0]
        size = g4cad.size_of(gmsh, solid)
        before = {t: g4cad.signature(gmsh, t) for t in g4cad.faces_of(gmsh, solid)}
        for mesh_size in (0.004, 0.0015):
            gmsh.model.mesh.clear()
            gmsh.option.setNumber("Mesh.MeshSizeMax", mesh_size)
            gmsh.model.mesh.generate(2)
            after = {t: g4cad.signature(gmsh, t) for t in before}
            worst = max(g4cad.apart(before[t], after[t], size) for t in before)
            say(f"    surface mesh at {mesh_size}: worst signature movement "
                f"{worst:.3g} of the part's size (tolerance "
                f"{g4cad.MATCH_TOLERANCE:g})")
        for option in ("Geometry.OCCBoundsUseStl",):
            gmsh.option.setNumber(option, 1)
            after = {t: g4cad.signature(gmsh, t) for t in before}
            worst = max(g4cad.apart(before[t], after[t], size) for t in before)
            kinds = sorted({before[t]["type"] for t in before
                            if g4cad.apart(before[t], after[t], size)
                            > g4cad.MATCH_TOLERANCE})
            say(f"    with {option}=1 (a gmsh option, off by default, that "
                f"outlives nothing here?): worst {worst:.3g}; moved: {kinds}")
    finally:
        gmsh.finalize()
    say("  and whether that option, set by anyone in the process, reaches a "
        "later part:")
    gmsh.initialize()
    gmsh.option.setNumber("Geometry.OCCBoundsUseStl", 1)
    gmsh.finalize()
    study = os.path.join(ROOT, "examples", "engines", "bracket_study.json")
    with open(study, encoding="utf-8") as handle:
        model = json.load(handle)["model"]
    g4cad.resolved(model, os.path.dirname(study))
    volume = model["geometry"]["volumes"][0]
    outcome("bracket meshed afterwards",
            lambda: g4volmesh.Body.from_volume(volume).mesh(0.004).report()[:60])


# ---------------------------------------------------------------------------
def F5():
    say("\nF5  units and stray things in the file")
    source = os.path.join(ROOT, "examples", "engines", "tube_part.step")
    if os.path.isfile(source):
        with open(source, encoding="utf-8") as handle:
            text = handle.read()
        base, _ = g4cad.describe(source)
        say(f"    tube_part.step declares {base['declared_unit']!r}: "
            f"{base['volume_m3']:.6g} m3")
        for token, word, factor in ((".CENTI.", "centimetre", 1e3),
                                    (".MICRO.", "micrometre", 1e-9)):
            path = os.path.join(WORK, f"tube_{word}.step")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text.replace("SI_UNIT(.MILLI.,.METRE.)",
                                          f"SI_UNIT({token},.METRE.)"))
            record = outcome(f"same numbers declared {word}",
                             lambda: g4cad.describe(path)[0])
            if record:
                say(f"      declared_unit {record['declared_unit']!r}, volume "
                    f"{record['volume_m3']:.6g} m3, ratio to mm "
                    f"{record['volume_m3'] / base['volume_m3']:.6g} "
                    f"(expected {factor ** 1:.6g})")
    for unit, expected in (("mm", 6e-6 * 1e-3), ("cm", 6e-6), ("m", 6.0)):
        path = os.path.join(WORK, f"block_{unit}.brep")
        make_block(path, 3.0, 2.0, 1.0)             # numbers 3 x 2 x 1
        record = outcome(f"BREP 3x2x1 stated {unit}",
                         lambda: g4cad.describe(path, unit=unit)[0])
        if record:
            say(f"      volume {record['volume_m3']:.9g} m3 (expected "
                f"{6.0 * g4cad.UNIT_M[unit] ** 3:.9g})")
    outcome("BREP with no unit stated",
            lambda: g4cad.describe(os.path.join(WORK, "block_m.brep"))[0])
    for stray in ("point", "surface"):
        path = os.path.join(WORK, f"stray_{stray}.brep")
        make_block(path, stray=stray)
        volume = outcome(f"block with a stray {stray}: describe",
                         lambda: volume_of(path, {"root": at(0, 0.0)},
                                           unit="m")[0])
        if volume:
            body = g4volmesh.Body.from_volume(volume)
            outcome("  mesh", lambda: body.mesh(size=0.005).report())
            used = {n for _i, c in body.elements for n in c}
            say(f"      nodes {len(body.nodes)}, used by an element "
                f"{len(used)}, numbered 1..{max(body.nodes)}")


# ---------------------------------------------------------------------------
def F6():
    say("\nF6  the study and its part: what is written, by where it is saved")
    import g4study
    source = os.path.join(ROOT, "examples", "engines")
    home = os.path.join(WORK, "home")
    os.makedirs(os.path.join(home, "parts"), exist_ok=True)
    os.makedirs(os.path.join(home, "studies"), exist_ok=True)
    shutil.copy(os.path.join(source, "bracket.step"),
                os.path.join(home, "parts", "bracket.step"))
    with open(os.path.join(source, "bracket_study.json"),
              encoding="utf-8") as handle:
        document = json.load(handle)
    document["model"]["geometry"]["volumes"][0]["params"]["file"] = \
        "../parts/bracket.step"
    first = os.path.join(home, "studies", "study.json")
    with open(first, "w", encoding="utf-8") as handle:
        json.dump(document, handle)

    def written_file(path):
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)["model"]["geometry"]["volumes"][0][
                "params"]["file"]
    study = outcome("load a study whose part is ../parts/bracket.step",
                    lambda: g4study.Study.load(first))
    if study is None:
        return
    say(f"    in memory: {study.model['geometry']['volumes'][0]['params']['file']}")
    outcome("saved back where it was",
            lambda: (study.save(first), written_file(first))[1])
    say("      (a sibling folder is written absolute: the pair no longer moves "
        "together)")
    moved = os.path.join(WORK, "moved")
    shutil.copytree(home, moved)
    again = outcome("the whole folder copied elsewhere, study loaded there",
                    lambda: g4study.Study.load(
                        os.path.join(moved, "studies", "study.json")))
    if again:
        where = again.model["geometry"]["volumes"][0]["params"]["file"]
        say(f"      its part is read from: {where}")
        say(f"      which is the copy beside it: "
            f"{os.path.normcase(where).startswith(os.path.normcase(moved))}")
    say("  from_dict with a relative path, which no folder resolves:")
    with open(os.path.join(source, "bracket_study.json"),
              encoding="utf-8") as handle:
        raw = json.load(handle)
    loose = g4study.Study.from_dict(raw)
    params = loose.model["geometry"]["volumes"][0]["params"]
    here = os.getcwd()
    for folder in (ROOT, source):
        os.chdir(folder)
        outcome(f"locate() with the process in {os.path.basename(folder)}",
                lambda: g4cad.locate(params))
    os.chdir(here)


PROBES = {"F1": F1, "F2": F2, "F3": F3, "F4": F4, "F5": F5, "F6": F6}

if __name__ == "__main__":
    asked = [word for word in sys.argv[1:] if not word.startswith("--")]
    ccx = any(word.split("=")[0] == "--ccx" for word in sys.argv)
    say(f"repro_stage6: root {ROOT}\n  work folder {WORK}")
    for key in asked or list(PROBES):
        try:
            if key == "F1":
                F1(ccx=ccx)
            else:
                PROBES[key]()
        except Exception:
            say(f"  {key}: THE PROBE ITSELF BROKE")
            traceback.print_exc()
    shutil.rmtree(WORK, ignore_errors=True)
