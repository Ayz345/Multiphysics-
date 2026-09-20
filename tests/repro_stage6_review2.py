"""
repro_stage6_review2.py - probes for the review of stage 6, milestone 2
(commit 20cefcd). Prints what the code does; a refusal is an outcome; nothing
asserts. No solver. Needs gmsh, and a display for H1 (it says so without one).

    python tests/repro_stage6_review2.py          every probe
    python tests/repro_stage6_review2.py H1 H3    only those

Findings are in problems_stage6_review2.md under the same letters.
"""

import copy
import json
import os
import shutil
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4cad            # noqa: E402
import g4study          # noqa: E402
import g4volmesh        # noqa: E402

PARTS = os.path.join(ROOT, "examples", "engines")
WORK = tempfile.mkdtemp(prefix="repro_stage6_r2_")


def say(*words):
    print(*words, flush=True)


def outcome(label, call):
    try:
        value = call()
        say(f"    {label}: {value}")
        return value
    except Exception as error:
        say(f"    {label}: REFUSED {type(error).__name__}: {str(error)[:330]}")
        return None


def quiet_gmsh():
    import gmsh
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.option.setString("Geometry.OCCTargetUnit", "M")
    return gmsh


# ---------------------------------------------------------------------------
def H1():
    say("\nH1  a held face is renamed in Name faces: what the engine page and "
        "the study make of the value it held")
    study = g4study.Study.load(os.path.join(PARTS, "bracket_study.json"))
    spec = study.spec()
    volume = spec.config["volumes"][0]
    use = study.engine_uses[0]
    say(f"    as shipped: names {sorted(volume['params']['faces'])}; the "
        f"connection file holds hot 310, cold 300")
    # What FacePainter + SpatialWorkspace._name_faces do on "Use these names",
    # through the same two calls: Naming.rename/record, then g4cad.refreshed.
    seen = g4cad.surface(volume["params"], "Bracket")
    naming = g4cad.Naming(seen["faces"], volume["params"]["faces"],
                          seen["size"], "Bracket")
    naming.rename("hot", "heated")
    volume["params"] = g4cad.refreshed(volume["params"], naming.record())
    say(f"    after the rename: names {sorted(volume['params']['faces'])}")
    try:
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
    except Exception as error:
        say(f"    no display ({error}); the engine page not opened")
        root = None
    if root is not None:
        import g4interview
        dialog = g4interview.UsageDialog(root, use, spec)
        dialog.withdraw()
        say(f"    rows the page offers: {sorted(dialog.boundary_vars)}")
        say("    what each box shows: "
            + str({key: var.get() for key, var in dialog.boundary_vars.items()}))
        outcome("what the page would save as `boundary`",
                dialog._read_boundaries)
        outcome("its connection report", dialog.connection_report)
        outcome("what would run (effective boundaries)",
                lambda: dialog._effective_boundaries(use))
        dialog.destroy()
        root.destroy()
    import g4compile
    study.model = spec.to_dict()

    def compiled():
        plan = g4compile.compile_study(study, spec)
        lines = [note for note in plan.notes if "hot" in note or "heated" in note
                 or "face" in note]
        return (f"refused: {getattr(plan, 'refused', None) or getattr(plan, 'problems', None)}; "
                f"notes about faces: {lines}")
    outcome("compile", compiled)
    import g4native
    options = dict(json.load(open(os.path.join(PARTS, "bracket_meshfem.json"))))
    outcome("the adapter's own check of the stated boundary (no mesh)",
            lambda: g4native._stated_edges_agree(options))
    body = g4volmesh.Body.from_volume(volume)
    body.mesh(size=0.004)
    outcome("and at the solve: resolve_held",
            lambda: len(g4volmesh.resolve_held(
                body.face_nodes, {"hot": 310.0, "cold": 300.0}, (), "Bracket")))


# ---------------------------------------------------------------------------
def pyramid(path):
    """A square pyramid: opposite flanks share the apex and no edge."""
    gmsh = quiet_gmsh()
    try:
        gmsh.model.add("pyramid")
        occ = gmsh.model.occ
        base = [occ.addPoint(x, y, 0) for x, y in
                ((0, 0), (0.02, 0), (0.02, 0.02), (0, 0.02))]
        apex = occ.addPoint(0.01, 0.01, 0.015)
        around = [occ.addLine(base[i], base[(i + 1) % 4]) for i in range(4)]
        up = [occ.addLine(base[i], apex) for i in range(4)]
        surfaces = [occ.addPlaneSurface([occ.addCurveLoop(around)])]
        for i in range(4):
            loop = occ.addCurveLoop([around[i], up[(i + 1) % 4], up[i]])
            surfaces.append(occ.addPlaneSurface([loop]))
        occ.addVolume([occ.addSurfaceLoop(surfaces)])
        occ.synchronize()
        gmsh.write(path)
    finally:
        gmsh.finalize()
    return path


def H2():
    say("\nH2  two names whose faces share a corner and no edge")
    path = outcome("a square pyramid written", lambda: pyramid(
        os.path.join(WORK, "pyramid.brep")))
    if path is None:
        return
    record, faces = g4cad.describe(path, unit="m")
    flanks = sorted((sig for _t, sig in faces if abs(sig["centre"][2]) > 1e-9),
                    key=lambda sig: (sig["centre"][1], sig["centre"][0]))
    # The two flanks facing -y and +y: opposite, they meet at the apex alone.
    south = min(flanks, key=lambda sig: sig["centre"][1])
    north = max(flanks, key=lambda sig: sig["centre"][1])
    record["faces"] = {"south": [south], "north": [north]}
    outcome("g4cad.meeting_names (what the engine page asks while typing)",
            lambda: g4cad.meeting_names(record, "Pyramid"))
    import g4interview

    class Spec:
        config = {"volumes": [{"name": "Pyramid", "shape": "cad",
                               "params": record}]}
    outcome("_part_edges_clash with south 300, north 400",
            lambda: repr(g4interview._part_edges_clash(
                Spec, {"Pyramid": {"south": 300.0, "north": 400.0}}, {})))
    body = g4volmesh.Body.from_volume(Spec.config["volumes"][0])
    if outcome("mesh", lambda: body.mesh(size=0.004).report()[:60]) is None:
        return
    shared = set(body.face_nodes["south"]) & set(body.face_nodes["north"])
    say(f"    nodes the two faces share on the mesh: {len(shared)}")
    outcome("the solve's own rule (resolve_held)",
            lambda: len(g4volmesh.resolve_held(
                body.face_nodes, {"south": 300.0, "north": 400.0}, (),
                "Pyramid")))


# ---------------------------------------------------------------------------
def H3():
    say("\nH3  a record in which two names claim one face: the dialog's "
        "reading against the mesher's")
    with open(os.path.join(PARTS, "bracket_study.json"), encoding="utf-8") as f:
        model = json.load(f)["model"]
    g4cad.resolved(model, PARTS)
    params = copy.deepcopy(model["geometry"]["volumes"][0]["params"])
    hot = params["faces"]["hot"]
    for other in ("also", "zz-later"):
        record = copy.deepcopy(params)
        record["faces"][other] = copy.deepcopy(hot)
        say(f"  names {sorted(record['faces'])}, {other!r} on the face 'hot' is on")
        volume = {"name": "Bracket", "shape": "cad", "params": record}
        outcome("the mesher", lambda: g4volmesh.Body.from_volume(volume)
                .mesh(size=0.004).report()[:50])
        seen = g4cad.surface(record, "Bracket")
        naming = g4cad.Naming(seen["faces"], record["faces"], seen["size"],
                              "Bracket")
        say(f"    the dialog keeps {sorted(naming.names)}, sets aside "
            f"{sorted(naming.refused)}")
        say(f"    which of the two it kept follows: "
            f"{'the order the names sort in' if sorted(naming.names)[0] < sorted(naming.refused)[0] else 'something else'}")


# ---------------------------------------------------------------------------
def H4():
    say("\nH4  the mesh record: one geometry, several meshes")
    for name in ("tube_part_study.json", "bracket_study.json"):
        with open(os.path.join(PARTS, name), encoding="utf-8") as f:
            model = json.load(f)["model"]
        g4cad.resolved(model, PARTS)
        volume = model["geometry"]["volumes"][0]
        for size in (0.004, 0.002, 0.001):
            body = g4volmesh.Body.from_volume(volume)
            if outcome(f"{volume['name']} at {size}",
                       lambda: body.mesh(size=size).report()[:45]) is None:
                continue
            record = body.record()
            say(f"      part {str(record['part'])[:10]} mesh "
                f"{str(record['mesh'])[:10]} deficit {record['deficit']:+.5f} "
                f"(volume {record['volume_m3']:.6g}, meshed "
                f"{record['meshed_m3']:.6g})")
            for face, entry in record["faces"].items():
                say(f"      face {face}: OCC {entry['area_m2']:.6g} m2, "
                    f"triangles {entry['meshed_m2']:.6g} "
                    f"({(entry['meshed_m2'] / entry['area_m2'] - 1) * 100:+.3f} %)")
            quality = record["quality"]
            say(f"      quality: worst {quality['worst']:.3f} at "
                f"{quality['worst_at']}, tenths sum "
                f"{sum(quality['tenths'])} of {quality['elements']}")
            if size == 0.002:
                say("      its provenance lines:")
                for key, line in body.record_lines().items():
                    say(f"        {key}: {line[:200]}")


# ---------------------------------------------------------------------------
def H6():
    say("\nH6  the record of a mesh the app made and sent (mesh_for -> "
        "Body.from_mesh): the mapped path, study 28's and M3's")
    for volume in (
            {"name": "Pin", "shape": "tube", "unit": "mm",
             "params": {"rmin": 0.0, "rmax": 4.1, "half_z": 20.0}},):
        made = g4volmesh.Body.from_volume(volume).mesh(size=0.0015)
        say(f"    meshed where OpenCASCADE is: {made.record_lines()['mesh of Pin']}")
        sent = g4volmesh.Body.from_mesh(made.to_mesh(), "Pin")
        say(f"    the same mesh, as the worker records it: "
            f"{sent.record_lines()['mesh of Pin']}")
        record = sent.record()
        say(f"      volume_m3 {record['volume_m3']:.6g}, meshed_m3 "
            f"{record['meshed_m3']:.6g}, deficit {record['deficit']!r}, "
            f"quality {record['quality']!r}")


# ---------------------------------------------------------------------------
def H5():
    say("\nH5  refreshed() on a BREP, whose unit the record carries")
    import repro_stage6
    path = os.path.join(WORK, "block.brep")
    repro_stage6.make_block(path, 30.0, 20.0, 10.0)        # numbers in mm
    volume, _ = repro_stage6.volume_of(path, {"root": repro_stage6.at(0, 0.0)},
                                       unit="mm")
    say(f"    described: unit {volume['params'].get('unit')!r}, volume "
        f"{volume['params']['volume_m3']:.6g} m3")
    repro_stage6.make_block(path, 60.0, 20.0, 10.0)
    again = outcome("refreshed after the block is lengthened",
                    lambda: g4cad.refreshed(volume["params"]))
    if again:
        say(f"      unit {again.get('unit')!r}, volume {again['volume_m3']:.6g} "
            f"m3 (expected 1.2e-05), names {sorted(again['faces'])}")
        outcome("and meshed", lambda: g4volmesh.Body.from_volume(
            dict(volume, params=again)).mesh(size=0.005).report()[:60])


PROBES = {"H1": H1, "H2": H2, "H3": H3, "H4": H4, "H5": H5, "H6": H6}

if __name__ == "__main__":
    asked = [word for word in sys.argv[1:] if not word.startswith("--")]
    say(f"repro_stage6_review2: root {ROOT}")
    for key in asked or list(PROBES):
        try:
            PROBES[key]()
        except Exception:
            say(f"  {key}: THE PROBE ITSELF BROKE")
            traceback.print_exc()
    shutil.rmtree(WORK, ignore_errors=True)
