"""
repro_stage6b_review8.py - probes for stage 6b, milestone 3c (54388b6), round 1,
with milestone 3's round 2 (review 7's A1-A3). Prints what the code does; a
refusal is an outcome; nothing asserts.

    python tests/repro_stage6b_review8.py            every probe
    python tests/repro_stage6b_review8.py V1 V3      only those

V1  the one rule for a name, and a boundary keyed by FACES - the form
    `g4native._boundary_for` takes for a connection covering one body, and the
    one ENGINE_INTEGRATIONS shows ("From a study, the meshfem engine does all
    of that itself"): compiled, on this tree.
V2  '#' in a name somebody wrote: a plain body `Tube#2` beside a repeat of
    `Tube`, what the geometry places, what the compile says; a plain `A#1`.
V3  a stated zero turn on a MOTHER: `turned` against `g4cad.placement` of its
    child, and the child on the meshing path (review 7's A1, one reader left).
V4  a rule nobody can use, in a study with two rules: does the refusal say
    which body?
V5  the ceiling and bodies nobody repeats.
V6  per-body maps a connection states - `conductivity`, `edge_precedence` -
    keyed by a repeated body's own name.
V7  the "describe it in words" door (g4modeldraft) on a geometry that holds a
    repeat: an edit of a plain body, and an edit of an instance.
V8  the tube bank through the app: each instance's nodes against Tube#1's
    under its own (R, t), the records, the path said once (C5, C16).
V9  three bars at their own width, instances touching face to face, stated
    and solved through the app under both backends (C14 past the mesher).
V10 a body's own account among several, taken apart, at 2 mm and 1 mm: the
    plate run with the tubes' ends held apart (check_tube_bank's second case)
    and V9's bars - each body's heat across its shared faces by its own
    elements' gradient (what the published account uses) against the
    consistent flow of the same elements (K T at the faces' nodes), and what
    its held faces are credited with: the whole operator's reactions (what the
    published account uses) against its own elements' K T there. The
    gradient's miss banded by distance from the singular edge. Is Tube#2's
    0.44 the corner, and is every such number?
V11 (only when named - it runs OpenMC) the ceiling measured again: the tube
    bank at 3 x 3 and 7 x 7 with the ceiling lifted for the run, compiled and
    run as the app runs it, and study 28's own run on the same machine.

V1-V7 need nothing but the tree (V3 needs gmsh for the meshing line); V8-V11
need gmsh and scikit-fem, the solvers' Python the connections name, V9
CalculiX for its second backend and V11 OpenMC - each says what it lacks and
goes on.
"""

import copy
import json
import math
import os
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE, os.path.join(ROOT, "examples", "engines")):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)


def say(*parts):
    print(*parts, flush=True)


def short(text, width=170):
    text = " ".join(str(text).split())
    return text if len(text) <= width else text[:width - 3] + "..."


def box(name, pos=(0.0, 0.0, 0.0), mother="World", rotation=None, repeat=None,
        half=(0.01, 0.01, 0.01), unit="m"):
    volume = {"name": name, "shape": "box", "mother": mother, "unit": unit,
              "params": dict(zip(("half_x", "half_y", "half_z"), half)),
              "pos": dict(zip("xyz", pos)), "pos_unit": unit,
              "material": "G4_Al"}
    if rotation is not None:
        volume["rotation"] = rotation
    if repeat is not None:
        volume["repeat"] = repeat
    return volume


def compiled(study, spec=None):
    """(wired, problems, unavailable) of the app's own compile, or the raise."""
    import g4compile
    try:
        plan = g4compile.compile_study(study, spec or study.spec())
        return plan.wired(), list(plan.problems), list(plan.unavailable)
    except Exception as error:                           # an outcome, printed
        return None, [f"RAISED {type(error).__name__}: {error}"], []


def with_connection(study_file, connection):
    """The study at `study_file` with its one engine's connection replaced by
    `connection`, written outside the tree; the study's own boundary dropped
    so the connection's is the one read."""
    import g4study
    connection = dict(connection)
    for key in ("python", "executable"):          # as the shipped file reads them
        if isinstance(connection.get(key), str) and not os.path.isabs(connection[key]):
            connection[key] = os.path.normpath(os.path.join(
                ROOT, "examples", "engines", connection[key]))
    folder = tempfile.mkdtemp(prefix="review8_")
    path = os.path.join(folder, "connection.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(connection, handle)
    study = g4study.Study.load(os.path.join(ROOT, study_file))
    for use in study.engine_uses:
        use.params["config"] = path
        use.params.pop("boundary", None)
    return study


# ----------------------------------------------------------------------------

def V1():
    say("\nV1  a boundary keyed by faces, the form a connection covering one body "
        "states, compiled")
    documented = {"mesh_size": 0.0009, "conductivity": 3.0, "where": ["Fuel"],
                  "boundary": {"side": 900.0}, "axis": "r", "cells": 8}
    nested = copy.deepcopy(documented)
    nested["boundary"] = {"Fuel": {"side": 900.0}}
    for label, connection in (
            ("ENGINE_INTEGRATIONS' own example, faces", documented),
            ("the same, keyed by the body", nested)):
        study = with_connection("examples/engines/meshfem_study.json", connection)
        wired, problems, unavailable = compiled(study)
        say(f"  meshfem_study + {label:40s} wired={wired}")
        for problem in problems:
            say(f"      problem: {short(problem)}")
        for line in unavailable:
            say(f"      unavailable (the machine): {short(line, 110)}")
    tube = json.load(open(os.path.join(ROOT, "examples/engines/tube_part_meshfem.json"),
                          encoding="utf-8"))
    as_shipped = copy.deepcopy(tube)
    tube["boundary"] = {"bore": 600.0, "skin": 400.0}
    wired, problems, _u = compiled(with_connection(
        "examples/engines/tube_part_study.json", tube))
    say(f"  tube_part_study, its connection's boundary as faces   wired={wired}")
    for problem in problems:
        say(f"      problem: {short(problem)}")
    import g4native
    say(f"  and what the worker reads of the faces form, for Tube: "
        f"{g4native._boundary_for({'bore': 600.0, 'skin': 400.0}, 'Tube')}")
    # the study's own entry overrides its connection file (ENGINE_INTEGRATIONS:
    # "What is chosen is written into the study, which overrides the
    # connection file") - and the engine page writes the body-keyed form there
    study = with_connection("examples/engines/meshfem_study.json", documented)
    study.engine_uses[0].params["boundary"] = {"Fuel": {"side": 900.0}}
    over, problems, _u = compiled(study)
    say(f"  the faces-form connection, the study entry keyed by the body over it "
        f"(what the engine page writes): wired={over}")
    for problem in problems:
        say(f"      problem: {short(problem)}")
    wall = json.load(open(os.path.join(ROOT, "examples/engines/wall_meshfem.json"),
                          encoding="utf-8"))
    other = json.load(open(os.path.join(ROOT, "examples/engines/meshfem.json"),
                           encoding="utf-8"))
    study = with_connection("examples/engines/wall_study.json", other)
    study.engine_uses[0].params.update(
        where=wall["where"], boundary=wall["boundary"],
        conductivity=wall["conductivity"], mesh_size=wall["mesh_size"],
        backend=wall["backend"])
    over, problems, _u = compiled(study)
    say(f"  the wall, its entry stating where, boundary and conductivity over a "
        f"connection written for Fuel: wired={over}")
    for problem in problems:
        say(f"      problem: {short(problem)}")
    if not wired:
        return
    try:
        import gmsh             # noqa: F401
        import skfem            # noqa: F401
    except ImportError:
        return
    # where it is accepted, the faces form solves what the body-keyed form does
    import g4compile
    from g4system import mesh_port_name
    answers = {}
    for label, connection in (("keyed by the body", as_shipped),
                              ("keyed by faces", tube)):
        study = with_connection("examples/engines/tube_part_study.json", connection)
        plan = g4compile.compile_study(study, study.spec())
        result = plan.run()
        engine = next(b for b in plan.model.blocks.values() if hasattr(b, "log_lines"))
        answers[label] = result.field_series(
            f"{engine.name}.{mesh_port_name('temperature', 'Tube')}")[-1][1]
    a, b = answers.values()
    say(f"  run both ways on the g4fem backend: {len(a.values)} nodes each, largest "
        f"difference {max(abs(x - y) for x, y in zip(a.values, b.values)):.1e} K, "
        f"T from {min(b.values):.2f} to {max(b.values):.2f} K")


def V2():
    say("\nV2  '#' in a name somebody wrote")
    import g4placement
    import g4study
    import g4compile
    tube = box("Tube", repeat={"kind": "grid", "counts": [3, 1, 1],
                               "pitch": [0.05, 0.0, 0.0]})
    config = {"volumes": [tube, box("Tube#2", pos=(0.0, 0.2, 0.0))]}
    try:
        names = [v["name"] for v in g4placement.volumes(config)]
        say(f"  a repeat of Tube (3) and a plain body Tube#2: placed {names}")
        say(f"      two bodies of one name: "
            f"{sorted({n for n in names if names.count(n) > 1}) or 'none'}")
    except Exception as error:
        say(f"  a repeat of Tube and a plain Tube#2: refused - {short(error)}")
    try:
        names = [v["name"] for v in g4placement.volumes({"volumes": [box("A#1")]})]
        say(f"  a plain body A#1, no repeat anywhere: placed {names}")
    except Exception as error:
        say(f"  a plain A#1: refused - {short(error)}")
    # the tube bank with a tube of its own written as Tube#2, as the motion
    # refusal advises ("Write Tube#2 out as a body of its own to move it")
    study = g4study.Study.load(os.path.join(ROOT, "examples/engines/tube_bank_study.json"))
    spec = study.spec()
    (written,) = g4placement.described(spec.config)
    extra = copy.deepcopy(written)
    extra.pop("repeat")
    extra["name"] = "Tube#2"
    extra["pos"] = {"x": 0.0, "y": 0.3, "z": 0.0}
    g4placement.described(spec.config).append(extra)
    spec.sync_regions()
    say(f"  the tube bank and a written Tube#2: regions {len(spec.regions)}, "
        f"the region list {len(spec.region_list())} long, "
        f"Tube#2's region stands at {spec.regions['Tube#2'].volume.get('pos')}")
    wired, problems, _u = compiled(study, spec)
    say(f"      compiled: wired={wired}")
    for problem in problems[:3]:
        say(f"      problem: {short(problem)}")
    import g4regions
    for region in spec.region_list():
        if region.name == "Tube#2":
            break
    said = spec.motion_refusals([spec.regions["Tube#3"]])
    say(f"  what the page tells a person who wants Tube#3 to move: {short(said[0] if said else said)}")
    # and the Add Volume dialog, driven, doing what that says
    try:
        import tkinter as tk
        import app as application
    except Exception as error:
        say(f"  (no Tk here for the dialog: {error})")
        return
    root = tk.Tk()
    root.withdraw()
    try:
        names = [v["name"] for v in g4placement.described(spec.config)]
        dialog = application.VolumeDialog(root, names, ["G4_Fe", "G4_Cu"])
        dialog.name_var.set("Tube#3")
        dialog._on_save()
        result = dialog.result
        say(f"  the Add Volume dialog, named Tube#3 beside {names}: "
            + (f"saved a body named {result['name']!r}" if result else "refused"))
        if result:
            config = {"volumes": [copy.deepcopy(written), result]}
            placed = [v["name"] for v in g4placement.volumes(config)]
            say(f"      then placed: {placed}")
    finally:
        root.destroy()


def V3():
    say("\nV3  a stated zero turn on a MOTHER: turned(M) against placement(its child)")
    import g4cad
    import g4placement
    spellings = (("no rotation", None),
                 ("axis z, angle 0", {"axis": [0, 0, 1], "angle": 0}),
                 ("axis [0,0,0], angle 0", {"axis": [0, 0, 0], "angle": 0}),
                 ("angle 0 alone", {"angle": 0}),
                 ("axis z, angle 90", {"axis": [0, 0, 1], "angle": 90}))
    for label, turn in spellings:
        mother = box("M", rotation=turn, half=(0.1, 0.1, 0.1))
        child = box("C", pos=(0.02, 0.0, 0.0), mother="M")
        by_name = {"M": mother, "C": child}
        try:
            _r, origin = g4cad.placement(child, by_name)
            placed = f"placed, origin {tuple(round(c, 6) for c in origin)}"
        except Exception as error:
            placed = f"{type(error).__name__}: {short(error, 110)}"
        say(f"  M {label:22s} turned(M)={str(g4placement.turned(mother)):5s} "
            f"placement(C): {placed}")
    try:
        import g4volmesh
    except ImportError as error:
        say(f"  (the meshing line needs gmsh: {error})")
        return
    mother = box("M", rotation={"axis": [0, 0, 0], "angle": 0}, half=(0.1, 0.1, 0.1))
    child = box("C", pos=(0.02, 0.0, 0.0), mother="M")
    try:
        body = g4volmesh.meshed_alone(child, [mother, child], [])
        body.mesh(size=0.01)
        say(f"  meshing C in M (M's rotation {{'axis':[0,0,0],'angle':0}}): meshed "
            f"{len(body.nodes)} nodes")
    except Exception as error:
        say(f"  meshing C in M (M's rotation {{'axis':[0,0,0],'angle':0}}): "
            f"{type(error).__name__}: {short(error)}")


def V4():
    say("\nV4  a rule nobody can use, beside a second rule: which body does the "
        "refusal name?")
    import g4placement
    good = box("Rod", pos=(0.5, 0.0, 0.0),
               repeat={"kind": "grid", "counts": [2, 1, 1], "pitch": [0.1, 0.0, 0.0]})
    bad_rules = (("a ring with no axis", {"kind": "ring", "count": 4, "radius": 0.1}),
                 ("a ring of radius 0", {"kind": "ring", "count": 4, "radius": 0, "axis": "z"}),
                 ("a ring of count 0", {"kind": "ring", "count": 0, "radius": 0.1, "axis": "z"}),
                 ("a grid at a pitch of 0", {"kind": "grid", "counts": [3, 1, 1], "pitch": [0.0, 0.0, 0.0]}),
                 ("a grid of counts [3, 3]", {"kind": "grid", "counts": [3, 3], "pitch": [0.1, 0.1, 0.1]}),
                 ("a list of no places", {"kind": "list", "places": []}),
                 ("a kind nobody places", {"kind": "spiral"}))
    for label, rule in bad_rules:
        pipe = box("Pipe", repeat=rule)
        try:
            g4placement.volumes({"volumes": [good, pipe]})
            say(f"  {label:26s} placed")
        except Exception as error:
            said = str(error)
            say(f"  {label:26s} names Pipe: {str('Pipe' in said):5s} | {short(said, 120)}")


def V5():
    say("\nV5  the ceiling, and bodies nobody repeats")
    import g4placement
    plain = [box(f"B{i}", pos=(0.1 * i, 0.0, 0.0)) for i in range(60)]
    one = box("R", pos=(0.0, 1.0, 0.0),
              repeat={"kind": "grid", "counts": [1, 1, 1], "pitch": [0.0, 0.0, 0.0]})
    two = box("R", pos=(0.0, 1.0, 0.0),
              repeat={"kind": "grid", "counts": [2, 1, 1], "pitch": [0.1, 0.0, 0.0]})
    for label, volumes in (("60 bodies written, no rule", plain),
                           ("the 60 and a rule placing 1", plain + [one]),
                           ("48 written and a rule placing 2", plain[:48] + [two]),
                           ("47 written and a rule placing 2", plain[:47] + [two])):
        try:
            placed = g4placement.volumes({"volumes": volumes})
            say(f"  {label:34s} placed {len(placed)}")
        except Exception as error:
            say(f"  {label:34s} refused: {short(error, 120)}")


def V6():
    say("\nV6  per-body maps a connection states, keyed by a repeated body's own name")
    import g4native
    import g4study
    import g4placement
    options = {"conductivity": {"Plate": 50.0, "Tube": 15.0},
               "edge_precedence": {"Tube": ["bore", "skin"]}}
    say(f"  edge_precedence {{'Tube': [...]}}, asked for Tube#1: "
        f"{g4native._precedence_for(options, 'Tube#1')!r}")
    try:
        g4native._conductivity_for(options, "Tube#1")
    except Exception as error:
        say(f"  conductivity {{'Tube': 15}}, asked for Tube#1 (the worker, at run "
            f"time): {short(error)}")
    study = g4study.Study.load(os.path.join(ROOT, "examples/engines/tube_bank_study.json"))
    study.engine_uses[0].params["conductivity"] = {"Tube": 16.0}
    study.engine_uses[0].params["edge_precedence"] = {"Tube": ["bore", "skin"]}
    refused = g4study.names_refused(study, study.spec().config)
    say(f"  the one rule (g4study.names_refused) on the bank with both maps keyed "
        f"'Tube': {short(refused) or 'nothing refused'}")
    wired, problems, _u = compiled(study)
    say(f"  and the compile: wired={wired} problems={[short(p, 100) for p in problems]}")


def V7():
    say("\nV7  the 'describe it in words' door on a geometry that holds a repeat")
    import g4gen
    import g4modeldraft
    import g4regions
    for label, volumes in (
            ("no rule", [box("Plate", pos=(0, 0, 0.2)), box("Cell")]),
            ("Cell repeated 3", [box("Plate", pos=(0, 0, 0.2)),
                                 box("Cell", repeat={"kind": "grid", "counts": [3, 1, 1],
                                                     "pitch": [0.05, 0.0, 0.0]})])):
        config = g4gen.default_config()
        config["volumes"] = volumes
        spec = g4regions.SystemSpec.from_config(config)
        text = "make the plate 3 cm thick"
        for target in ("Plate", "Cell#2"):
            if target == "Cell#2" and label == "no rule":
                continue
            draft = g4modeldraft.ModelDraft()
            operations = [{"op": "edit", "target": target, "evidence": text,
                           "volume": {"params": {"half_z": 0.015}}}]
            g4modeldraft._apply_operations(spec, operations, text, draft)
            say(f"  {label:16s} an edit of {target:7s}: operations kept "
                f"{len(draft.operations)}")
            for line in draft.repairs + [w for w in draft.warnings
                                         if w.startswith("Proposed geometry")]:
                say(f"      {short(line, 150)}")


def _needs(*modules):
    missing = []
    for module in modules:
        try:
            __import__(module)
        except ImportError:
            missing.append(module)
    if missing:
        say(f"  not run: {', '.join(missing)} not installed in {sys.executable}")
    return not missing


def V8():
    say("\nV8  the tube bank through the app: nine instances, one mesh moved (C5, C16)")
    if not _needs("gmsh", "skfem"):
        return
    import numpy
    import g4cad
    import g4compile
    import g4placement
    import g4study
    from g4system import mesh_port_name
    study = g4study.Study.load(os.path.join(ROOT, "examples/engines/tube_bank_study.json"))
    spec = study.spec()
    plan = g4compile.compile_study(study, spec)
    if not plan.wired():
        say(f"  not wired: {plan.problems + plan.unavailable}")
        return
    result = plan.run()
    engine = next(b for b in plan.model.blocks.values() if hasattr(b, "log_lines"))
    written = {v["name"]: v for v in g4placement.described(spec.config)}
    placed = {v["name"]: v for v in g4placement.volumes(spec.config)}
    fields = {name: result.field_series(
        f"{engine.name}.{mesh_port_name('temperature', name)}")[-1][1]
        for name in placed}
    rotation, origin = g4cad.placement(placed["Tube#1"], written)
    first = numpy.asarray(fields["Tube#1"].mesh.points)
    own = (first - numpy.asarray(origin)) @ numpy.asarray(rotation)
    worst = 0.0
    for name, volume in placed.items():
        rotation, origin = g4cad.placement(volume, written)
        points = numpy.asarray(fields[name].mesh.points)
        want = own @ numpy.asarray(rotation).T + numpy.asarray(origin)
        worst = max(worst, float(numpy.abs(points - want).max()))
        same_cells = fields[name].mesh.cells == fields["Tube#1"].mesh.cells
        if not same_cells:
            say(f"  {name}: its cells are not Tube#1's")
    say(f"  every instance's nodes against Tube#1's own-frame nodes under its own "
        f"(R, t): worst {worst:.1e} m, over {len(placed)} instances of "
        f"{len(first)} nodes")
    deficits = {name: result.data[f"{engine.name}.mesh_deficit@{name}"][-1]
                for name in placed}
    say(f"  mesh_deficit, nine: min {min(deficits.values()):+.9f} max "
        f"{max(deficits.values()):+.9f}")
    said = [line for line in engine.log_lines if "meshed once" in line]
    say(f"  the path said {len(said)} time(s): {short(said[0], 120) if said else '-'}")


def V9():
    say("\nV9  three bars at their own width, touching face to face, stated and "
        "solved through the app (C14 past the mesher)")
    if not _needs("gmsh", "skfem"):
        return
    import g4compile
    import g4engine
    from g4system import mesh_port_name
    record, faces = _bar_record()
    along = {"low_x": [s for _t, s in faces if s["type"] == "Plane"
                       and abs(s["centre"][0]) < 1e-12],
             "high_x": [s for _t, s in faces if s["type"] == "Plane"
                        and abs(s["centre"][0] - 0.010) < 1e-12]}
    for label, named, boundary in (
            ("the row's two ends named on the description (low_x, high_x)",
             along, {"Bar#1": {"low_x": 400.0}, "Bar#2": {},
                     "Bar#3": {"high_x": 300.0}}),
            ("a face no neighbour touches named (bottom), held on the end bars",
             record["faces"], {"Bar#1": {"bottom": 400.0}, "Bar#2": {},
                               "Bar#3": {"bottom": 300.0}})):
        say(f"  -- {label}")
        answers = {}
        for backend in ("g4fem", "calculix"):
            study, spec = _bar_study(dict(record, faces=named), boundary, backend,
                                     0.002)
            if backend == "g4fem":
                say(f"  OCC finds {[i['name'] for i in spec.config['interfaces']]}")
            probe = g4engine.make_adapter("meshfem", "probe",
                                          dict(study.engine_uses[0].params))
            usable, why = probe.available()
            if not usable:
                say(f"  {backend}: not here - {why}")
                continue
            plan = g4compile.compile_study(study, spec)
            if not plan.wired():
                say(f"  {backend}: not wired - "
                    f"{[short(p, 120) for p in plan.problems + plan.unavailable]}")
                continue
            try:
                result = plan.run()
            except Exception as error:
                say(f"  {backend}: the run raised {type(error).__name__}: {short(error)}")
                continue
            engine = next(b for b in plan.model.blocks.values()
                          if hasattr(b, "log_lines"))
            fields = {b: result.field_series(
                f"{engine.name}.{mesh_port_name('temperature', b)}")[-1][1]
                for b in sorted(spec.regions)}
            answers[backend] = fields
            balances = {n.split("@")[1]: s[-1] for n, s in result.data.items()
                        if ".energy_balance@" in n}
            whole = [line for line in engine.log_lines if "by construction" in line]
            means = {b: sum(f.values) / len(f.values) for b, f in fields.items()}
            say(f"  {backend}: mean T " + ", ".join(
                f"{b} {m:.2f} K" for b, m in sorted(means.items()))
                + "; own accounts " + ", ".join(
                    f"{b} {v:+.1e}" for b, v in sorted(balances.items()))
                + (f"; the whole: {short(whole[0].split('a balance of ')[1], 40)}"
                   if whole else ""))
        if len(answers) == 2:
            gap = max(abs(a - b) for body in answers["g4fem"]
                      for a, b in zip(answers["g4fem"][body].values,
                                      answers["calculix"][body].values))
            say(f"  the two backends, node by node: {gap:.1e} K")


def _own_accounts(field, shared_names, conductivity, distance):
    """A body's heat across the faces it shares, by its OWN elements, two ways:
    the gradient of the element behind each facet (what the worker's own
    account uses) and the consistent flow - K T of the body's own linear
    tetrahedra at the faces' nodes. Also K T of its own elements summed over
    every other node: what its own elements take in at its held nodes (zero
    at a free node). The gradient's miss is banded by `distance(point)`."""
    import numpy
    mesh = field.mesh
    points = numpy.asarray(mesh.points)
    values = numpy.asarray(field.values)
    cells = numpy.asarray(mesh.cells)
    residual = numpy.zeros(len(points))
    gradient = {}
    for number, tet in enumerate(cells):
        x = points[tet]
        volume = abs(numpy.linalg.det((x[1:] - x[0]).T)) / 6.0
        grads = numpy.linalg.inv(numpy.vstack([numpy.ones(4), x.T]))[:, 1:]
        g = grads.T @ values[tet]
        gradient[number] = g
        residual[tet] += conductivity * volume * (grads @ g)
    by_facet = {}
    for number, tet in enumerate(cells):
        for skip in range(4):
            face = tuple(sorted(int(i) for k, i in enumerate(tet) if k != skip))
            by_facet.setdefault(face, []).append((number, int(tet[skip])))
    shared, bands, by_gradient = set(), {}, 0.0
    for name in shared_names:
        shared |= set(mesh.faces[name])
        for facet in mesh.face_cells.get(name) or ():
            number, apex = by_facet[tuple(sorted(facet))][0]
            a, b, c = (points[i] for i in facet)
            normal = numpy.cross(b - a, c - a)
            area = 0.5 * numpy.linalg.norm(normal)
            normal /= numpy.linalg.norm(normal)
            if numpy.dot(normal, points[apex] - a) > 0:
                normal = -normal                          # outward
            into = conductivity * float(gradient[number] @ normal) * area
            by_gradient += into
            d = distance((a + b + c) / 3.0)
            bands.setdefault(d, [0.0, 0.0])[0] += into
    consistent = float(sum(residual[i] for i in shared))
    for i in shared:
        bands.setdefault(distance(points[i]), [0.0, 0.0])[1] += float(residual[i])
    own_held = float(residual.sum() - consistent)
    # the gross flow of the consistent account, Gate's scale: every node's own
    # K T is heat in (positive) or out (negative) at that node
    gross = max(float(residual[residual > 0].sum()), float(-residual[residual < 0].sum()))
    return by_gradient, consistent, own_held, bands, gross


def _held_by_the_whole(engine, body):
    """What the published account took in at `body`'s held faces - the whole
    operator's reactions, as the note gives them (W out, so negated)."""
    for line in engine.log_lines:
        if line.startswith(f"{body}:") and "out through its held faces" in line:
            said = line.split("out through its held faces ")[1].split(";")[0]
            if said.strip() == "none":
                return 0.0
            return -math.fsum(float(part.split()[-2]) for part in said.split(", "))
    return None


def _explain(fields, engine, body, shared_names, conductivity, distance, size):
    by_gradient, consistent, own_held, bands, gross = _own_accounts(
        fields[body], shared_names, conductivity, distance)
    whole_held = _held_by_the_whole(engine, body)
    gross = gross or 1.0
    say(f"    {body}: across its shared faces, into it - its elements' gradient "
        f"{by_gradient:+.4f} W, consistent {consistent:+.4f} W | at its held "
        f"nodes - the whole's reactions {whole_held if whole_held is None else round(whole_held, 4):+} W, "
        f"its own elements' {own_held:+.4f} W | its own account done consistently "
        f"{(consistent + own_held) / gross:+.1e}")
    near = sorted(bands.items())
    parts = [sum(g - c for d, (g, c) in near if d <= lim * size) for lim in (0.5, 1, 2)]
    say(f"        the gradient's miss {by_gradient - consistent:+.4f} W, of it within "
        f"0.5 h / 1 h / 2 h of the singular edge: "
        + " / ".join(f"{p:+.4f}" for p in parts))


def _solved(study, spec):
    import g4compile
    from g4system import mesh_port_name
    plan = g4compile.compile_study(study, spec)
    if not plan.wired():
        say(f"    not wired - {plan.problems + plan.unavailable}")
        return None, None, None
    result = plan.run()
    engine = next(b for b in plan.model.blocks.values() if hasattr(b, "log_lines"))
    fields = {b: result.field_series(
        f"{engine.name}.{mesh_port_name('temperature', b)}")[-1][1]
        for b in sorted(spec.regions)}
    published = {n.split("@")[1]: s[-1] for n, s in result.data.items()
                 if ".energy_balance@" in n}
    return fields, engine, published


def V10(sizes=(0.002, 0.001)):
    say("\nV10 a body's own account among several, taken apart: the gradient's "
        "flow against the consistent one, and whose reactions its held faces take")
    if not _needs("gmsh", "skfem"):
        return
    import check_tube_bank
    ends = {"Tube#1": (check_tube_bank.line(-0.015), check_tube_bank.line(0.025)),
            "Tube#2": (check_tube_bank.line(-0.015) + 40.0,
                       check_tube_bank.line(0.025) + 40.0),
            "Tube#3": (check_tube_bank.line(-0.015) - 30.0,
                       check_tube_bank.line(0.025) + 10.0)}
    for size in sizes:
        say(f"  the plate, the tubes' ends held apart, {size * 1e3:g} mm "
            f"(the singular edge: where a tube leaves the plate, z = 0 and 10 mm)")
        study, spec = check_tube_bank.plate_and_tubes(ends, plate_held="ends")
        study.engine_uses[0].params["mesh_size"] = size
        study.engine_uses[0].params["backend"] = "g4fem"
        fields, engine, published = _solved(study, spec)
        if fields is None:
            continue
        say("    published: " + ", ".join(f"{b} {v:+.3f}"
                                          for b, v in sorted(published.items())))
        for tube in ("Tube#1", "Tube#2", "Tube#3"):
            _explain(fields, engine, tube, [f"Plate|{tube}"], 15.0,
                     lambda p: min(abs(p[2]), abs(p[2] - 0.010)), size)
    record, faces = _bar_record()
    for size in sizes:
        say(f"  three bars in a row, touching, held at the two end bars' bottoms, "
            f"{size * 1e3:g} mm (the singular edge: where a held bottom meets a "
            f"shared face, z = 0)")
        study, spec = _bar_study(record, {"Bar#1": {"bottom": 400.0}, "Bar#2": {},
                                          "Bar#3": {"bottom": 300.0}}, "g4fem", size)
        fields, engine, published = _solved(study, spec)
        if fields is None:
            continue
        say("    published: " + ", ".join(f"{b} {v:+.3f}"
                                          for b, v in sorted(published.items())))
        for bar, names in (("Bar#1", ["Bar#1|Bar#2"]),
                           ("Bar#2", ["Bar#1|Bar#2", "Bar#2|Bar#3"]),
                           ("Bar#3", ["Bar#2|Bar#3"])):
            _explain(fields, engine, bar, names, 15.0, lambda p: abs(p[2]), size)


def _bar_record():
    import g4cad
    record, faces = g4cad.describe(os.path.join(ROOT, "examples/engines/bar_part.step"))
    record["faces"] = {"bottom": [s for _t, s in faces if s["type"] == "Plane"
                                  and abs(s["centre"][2]) < 1e-12]}
    return record, faces


def _bar_study(record, boundary, backend, size):
    import g4cad
    import g4gen
    import g4molecule
    import g4placement
    import g4regions
    import g4study
    config = g4gen.default_config()
    config["volumes"] = [{"name": "Bar", "shape": "cad", "mother": "World",
                          "unit": "m", "params": record,
                          "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "m",
                          "material": "G4_Fe",
                          "repeat": {"kind": "grid", "counts": [3, 1, 1],
                                     "pitch": [0.010, 0.0, 0.0]}}]
    placed = g4placement.volumes(config)
    config["interfaces"] = [
        {"name": g4cad.interface_name(*entry["between"]),
         "between": list(entry["between"]), "faces": entry["faces"],
         "conformal": True} for entry in g4cad.describe_placed(placed)]
    spec = g4regions.SystemSpec.from_config(config)
    steel = g4molecule.material("316 stainless steel").mixture()
    for region in spec.regions.values():
        region.mixture = steel
        region.temperature = 300.0
    study = g4study.Study("Three bars, placed by a rule, face to face")
    study.goals = [g4study.Goal(quantity="temperature", where=[b], reduce="max")
                   for b in sorted(spec.regions)]
    study.open = [g4study.Open(quantity="heat_source", where=b, answer=0.0)
                  for b in sorted(spec.regions)]
    study.engine_uses = [g4study.EngineUse(
        "meshfem", usage="per_step", produces=["temperature", "energy_balance"],
        params={"config": "examples/engines/tube_bank_meshfem.json",
                "workdir": "tests/meshfem_runs", "mesh_size": size,
                "boundary": boundary, "backend": backend})]
    study.schedule.update(t_end=1, dt=1)
    return study, spec


def _peak_mb():
    """This process's peak working set, MB (Windows), or None elsewhere."""
    try:
        import ctypes
        import ctypes.wintypes as w

        class Counters(ctypes.Structure):
            _fields_ = [("cb", w.DWORD), ("PageFaultCount", w.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t)] + [
                (f"f{i}", ctypes.c_size_t) for i in range(6)]
        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        handle = ctypes.windll.kernel32.GetCurrentProcess()
        ctypes.windll.psapi.GetProcessMemoryInfo(
            ctypes.c_void_p(handle), ctypes.byref(counters), counters.cb)
        return counters.PeakWorkingSetSize / 2 ** 20
    except Exception:
        return None


def V11(sides=(3, 7), with_study_28=True):
    say("\nV11 the ceiling, measured again here: the tube bank at n x n (the "
        "ceiling lifted for the run only), compiled and run as the app runs it; "
        "and study 28's own run")
    if not _needs("gmsh", "skfem"):
        return
    import g4compile
    import g4placement
    import g4study
    import make_studies
    most = g4placement.MOST
    for side in sides:
        g4placement.MOST = 10 ** 6
        make_studies.TUBE_BANK = (side, side)
        try:
            started = time.perf_counter()
            _name, study, spec = make_studies.cad_tube_bank()
            built = time.perf_counter() - started
            started = time.perf_counter()
            plan = g4compile.compile_study(study, spec)
            if not plan.wired():
                say(f"  {side} x {side}: not wired - {plan.problems + plan.unavailable}")
                continue
            compiled_in = time.perf_counter() - started
            started = time.perf_counter()
            plan.run()
            ran = time.perf_counter() - started
            say(f"  {side} x {side} = {side * side} tubes: built {built:.1f} s, "
                f"compiled {compiled_in:.1f} s, run {ran:.1f} s; this process's "
                f"peak so far {_peak_mb() or 0:.0f} MB (the worker is its own)")
        finally:
            g4placement.MOST = most
            make_studies.TUBE_BANK = (3, 3)
    if with_study_28:
        study = g4study.Study.load(os.path.join(ROOT, "studies", "28_coupled_pin.json"))
        started = time.perf_counter()
        plan = g4compile.compile_study(study, study.spec())
        if not plan.wired():
            say(f"  study 28: not wired here - {[short(p, 100) for p in plan.problems + plan.unavailable]}")
            return
        compiled_in = time.perf_counter() - started
        started = time.perf_counter()
        plan.run()
        say(f"  study 28: compiled {compiled_in:.1f} s, run "
            f"{time.perf_counter() - started:.1f} s")


PROBES = {name: globals()[name] for name in
          ("V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8", "V9", "V10", "V11")}


def main(names):
    say(f"repro_stage6b_review8 on {ROOT}")
    # V11 runs OpenMC (study 28) and minutes of meshing: only when named
    for name in names or [n for n in PROBES if n != "V11"]:
        try:
            PROBES[name]()
        except Exception:                                # an outcome, printed
            say(f"  {name} raised:")
            say("    " + "\n    ".join(traceback.format_exc().splitlines()[-6:]))


if __name__ == "__main__":
    main(sys.argv[1:])
