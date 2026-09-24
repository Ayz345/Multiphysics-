"""
repro_stage6b_review9.py - probes for stage 6b, milestone 3c's second round
(8365fa8, review 8's resolution). Prints what the code does; a refusal is an
outcome; nothing asserts. Review 8's own probes (`repro_stage6b_review8.py`,
V1-V11) are run beside these, unchanged.

    python tests/repro_stage6b_review9.py            every probe
    python tests/repro_stage6b_review9.py W1 W3      only those

W1  B3 on a body WITH a source whose held face meets a shared face (what the
    resolution's bars and plate do not have): three bars in a row, touching,
    20 W released in Bar#1, the end bars' bottoms held. The published own
    account against the definition rebuilt from the body's own elements - K T
    less the source's nodal share, at its held nodes and at its shared faces'
    - and the gradient's flow; both backends.
W2  B10 (ii) and the app's save: the tube bank's matter stated once, on the
    description `Tube`, and no instance entry - opened, compiled, saved by the
    app's own `Study.save`, reopened. What the file states before and after.
W3  B10 (ii), "a statement for the instance by name wins, whole": `Tube#3`'s
    entry stating only a starting temperature - what Tube#3 is, and what the
    run answers for, with and without a goal on Tube#3.
W4  C3's list of readers that cannot honour a repeat, one more: the Combine
    door (`g4cadui.CombineDialog`), driven - a plate cut by a repeated body.
W5  the results page's field tint on the tube bank: what
    `g4interview.SystemFlow._show_moment` hands its preview, driven with a
    stand-in page around a real run.
W6  the sweep's own open (`reopen_sweep.opened`) on the tube bank written out
    as its instances - the file the self-test's "repeat expanded" makes.

W1, W3 and W5 need gmsh, scikit-fem and the solvers' Python the connections
name (an export with `.venv-engines`); W1 needs CalculiX for its second
backend; W4 needs Tk and gmsh. Each says what it lacks and goes on.
"""

import copy
import json
import math
import os
import sys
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


# ----------------------------------------------------------------------------

def _consistent(field, shared_names, held_names, conductivity, density):
    """A body's own heat, from its own linear tetrahedra: for every node
    b = K T - f, the heat INTO the body there (f the source's nodal share,
    a quarter of each tetrahedron's release). Returns the gradient's flow into
    it across its shared faces, the consistent flow there (b summed over the
    shared faces' nodes, edges included), K T summed over its held faces'
    nodes that are on no shared face, and the source's share on those nodes."""
    import numpy
    mesh = field.mesh
    points = numpy.asarray(mesh.points)
    values = numpy.asarray(field.values)
    cells = numpy.asarray(mesh.cells)
    kt = numpy.zeros(len(points))
    f = numpy.zeros(len(points))
    gradient = {}
    for number, tet in enumerate(cells):
        x = points[tet]
        volume = abs(numpy.linalg.det((x[1:] - x[0]).T)) / 6.0
        grads = numpy.linalg.inv(numpy.vstack([numpy.ones(4), x.T]))[:, 1:]
        g = grads.T @ values[tet]
        gradient[number] = g
        kt[tet] += conductivity * volume * (grads @ g)
        f[tet] += density * volume / 4.0
    by_facet = {}
    for number, tet in enumerate(cells):
        for skip in range(4):
            face = tuple(sorted(int(i) for k, i in enumerate(tet) if k != skip))
            by_facet.setdefault(face, []).append((number, int(tet[skip])))
    # per shared face, as the account counts them: a face's gradient flow over
    # its facets, and its consistent flow over its nodes - a node two shared
    # faces have in common counted once, with the first
    shared, by_gradient, consistent = set(), [], []
    b = kt - f
    for name in shared_names:
        nodes = set(mesh.faces[name]) - shared
        shared |= set(mesh.faces[name])
        flow = 0.0
        for facet in mesh.face_cells.get(name) or ():
            number, apex = by_facet[tuple(sorted(facet))][0]
            p, q, r = (points[i] for i in facet)
            normal = numpy.cross(q - p, r - p)
            area = 0.5 * numpy.linalg.norm(normal)
            normal /= numpy.linalg.norm(normal)
            if numpy.dot(normal, points[apex] - p) > 0:
                normal = -normal
            flow += conductivity * float(gradient[number] @ normal) * area
        by_gradient.append(flow)
        consistent.append(float(sum(b[i] for i in nodes)))
    held = set()
    for name in held_names:
        held |= set(mesh.faces[name])
    held -= shared
    return (by_gradient, consistent,
            float(sum(kt[i] for i in held)), float(sum(f[i] for i in held)),
            float(f.sum()))


def W1(size=0.002, source=20.0):
    say(f"\nW1  B3 with a source: three touching bars, {source:g} W in Bar#1, the end "
        f"bars' bottoms held 400 / 300 K, {size * 1e3:g} mm")
    if not _needs("gmsh", "skfem"):
        return
    import g4compile
    import g4engine
    import g4native
    import repro_stage6b_review8 as review8
    from g4system import mesh_port_name
    record, _faces = review8._bar_record()
    answers = {}
    for backend in ("g4fem", "calculix"):
        study, spec = review8._bar_study(
            record, {"Bar#1": {"bottom": 400.0}, "Bar#2": {},
                     "Bar#3": {"bottom": 300.0}}, backend, size)
        for hole in study.open:
            if hole.where == "Bar#1":
                hole.answer = source
        usable, why = g4engine.make_adapter(
            "meshfem", "probe", dict(study.engine_uses[0].params)).available()
        if not usable:
            say(f"  {backend}: not here - {why}")
            continue
        plan = g4compile.compile_study(study, spec)
        if not plan.wired():
            say(f"  {backend}: not wired - {[short(p, 120) for p in plan.problems + plan.unavailable]}")
            continue
        result = plan.run()
        engine = next(b for b in plan.model.blocks.values() if hasattr(b, "log_lines"))
        fields = {b: result.field_series(
            f"{engine.name}.{mesh_port_name('temperature', b)}")[-1][1]
            for b in sorted(spec.regions)}
        answers[backend] = fields
        published = {n.split("@")[1]: s[-1] for n, s in result.data.items()
                     if ".energy_balance@" in n}
        whole = [line for line in engine.log_lines if "by construction" in line]
        say(f"  {backend}: published own accounts "
            + ", ".join(f"{b} {v:+.4f}" for b, v in sorted(published.items()))
            + (f"; the whole {short(whole[0].split('a balance of ')[1], 12)}"
               if whole else ""))
        for bar, shared, held, power in (("Bar#1", ["Bar#1|Bar#2"], ["bottom"], source),
                                         ("Bar#2", ["Bar#1|Bar#2", "Bar#2|Bar#3"], [], 0.0),
                                         ("Bar#3", ["Bar#2|Bar#3"], ["bottom"], 0.0)):
            field = fields[bar]
            # the body's own mesh volume, as the worker divides its power by
            import numpy
            points = numpy.asarray(field.mesh.points)
            meshed = sum(abs(numpy.linalg.det((points[t][1:] - points[t][0]).T)) / 6.0
                         for t in numpy.asarray(field.mesh.cells))
            density = power / meshed if meshed else 0.0
            grads, consistent, kt_held, f_held, f_all = _consistent(
                field, shared, held, 15.0, density)
            held_flow = [kt_held] if held else []
            rebuilt, _scale = g4native.energy_balance(
                power, held_flow + grads, f_held)
            exact, _s = g4native.energy_balance(power, held_flow + consistent,
                                                f_held)
            say(f"    {bar}: {power:g} W in (the source's nodal shares sum to {f_all:.6f}); "
                f"into it across each shared face - gradient "
                f"{', '.join(f'{g:+.4f}' for g in grads)} W, consistent "
                f"{', '.join(f'{c:+.4f}' for c in consistent)} W; K T at its held "
                f"nodes off the shared faces {kt_held:+.4f} W, the source's share "
                f"there {f_held:.4f} W")
            say(f"        the definition rebuilt from its own elements {rebuilt:+.4f} "
                f"(published {published.get(bar, float('nan')):+.4f}); with the "
                f"consistent flow in place of the gradient's {exact:+.1e}")
    if len(answers) == 2:
        gap = max(abs(a - b) for body in answers["g4fem"]
                  for a, b in zip(answers["g4fem"][body].values,
                                  answers["calculix"][body].values))
        say(f"  the two backends, node by node: {gap:.1e} K")


def _bank_with_regions(regions, goals_without=()):
    """The tube bank's file with its `regions` replaced, written beside its
    part (a part is found relative to the study that names it)."""
    path = os.path.join(ROOT, "examples", "engines", "tube_bank_study.json")
    data = json.load(open(path, encoding="utf-8"))
    data["model"]["regions"] = regions
    if goals_without:
        data["goals"] = [g for g in data["goals"]
                         if not set(g.get("where") or ()) & set(goals_without)]
    return data


def _write_beside_the_part(data, name):
    path = os.path.join(ROOT, "examples", "engines", name)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)
    return path


def _matter(spec):
    return {n: ((r.mixture.describe()[:20] if r.mixture else None), r.temperature)
            for n, r in sorted(spec.regions.items())}


def W2():
    say("\nW2  B10 (ii) and the save: the bank's matter stated once, on the "
        "description, then saved by the app's own Study.save")
    import g4compile
    import g4study
    shipped = json.load(open(os.path.join(ROOT, "examples/engines/tube_bank_study.json"),
                             encoding="utf-8"))
    one = copy.deepcopy(shipped["model"]["regions"]["Tube#1"])
    path = _write_beside_the_part(_bank_with_regions({"Tube": one}),
                                  "review9_W2_described_once.json")
    saved_path = path.replace(".json", "_saved.json")
    try:
        study = g4study.Study.load(path)
        spec = study.spec()
        matter = _matter(spec)
        say(f"  opened: {len(matter)} instances, every one with the matter: "
            f"{all(v[0] for v in matter.values())} (e.g. Tube#5 {matter['Tube#5']})")
        plan = g4compile.compile_study(study, spec)
        say(f"  compiled: wired {plan.wired()} {[short(p, 100) for p in plan.problems][:2]}")
        study.save(saved_path, spec)
        saved = json.load(open(saved_path, encoding="utf-8"))["model"]["regions"]
        say(f"  the file said regions {sorted(json.load(open(path, encoding='utf-8'))['model']['regions'])}, "
            f"{os.path.getsize(path):,} bytes; saved, it says {len(saved)} entries "
            f"({', '.join(sorted(saved)[:3])} ..), the description's kept: "
            f"{'Tube' in saved}; {os.path.getsize(saved_path):,} bytes")
        again = _matter(g4study.Study.load(saved_path).spec())
        say(f"  reopened: the same matter in every instance: {again == matter}")
        # what the save's form means for the next edit of the rule
        for label, file in (("as written", path), ("as saved", saved_path)):
            data = json.load(open(file, encoding="utf-8"))
            data["model"]["geometry"]["volumes"][0]["repeat"]["counts"] = [4, 3, 1]
            grown = _write_beside_the_part(data, "review9_W2_grown.json")
            spec4 = g4study.Study.load(grown).spec()
            empty = [n for n, (m, _t) in _matter(spec4).items() if not m]
            say(f"  the rule edited to 4 x 3 in the file {label}: instances with no "
                f"matter {empty or 'none'}")
            os.remove(grown)
    finally:
        for file in (path, saved_path):
            if os.path.exists(file):
                os.remove(file)


def W3():
    say("\nW3  B10 (ii), 'wins, whole': Tube#3's entry states only a starting "
        "temperature")
    if not _needs("gmsh", "skfem"):
        return
    import g4compile
    import g4study
    from g4system import mesh_port_name
    shipped = json.load(open(os.path.join(ROOT, "examples/engines/tube_bank_study.json"),
                             encoding="utf-8"))
    one = copy.deepcopy(shipped["model"]["regions"]["Tube#1"])
    for label, without in (("its goal kept", ()), ("no goal names Tube#3", ("Tube#3",))):
        data = _bank_with_regions({"Tube": one, "Tube#3": {"temperature": 450.0}},
                                  goals_without=without)
        path = _write_beside_the_part(data, "review9_W3_partial.json")
        try:
            study = g4study.Study.load(path)
            spec = study.spec()
            say(f"  {label}: Tube#3 is {_matter(spec)['Tube#3']} (matter, starting K); "
                f"Tube#4 {_matter(spec)['Tube#4']}")
            plan = g4compile.compile_study(study, spec)
            if not plan.wired():
                say(f"      compiled: refused - {short((plan.problems + plan.unavailable)[0], 160)}")
                continue
            result = plan.run()
            engine = next(b for b in plan.model.blocks.values()
                          if hasattr(b, "log_lines"))
            answered = sorted(n.split("@")[1] for n in result.data
                              if ".energy_balance@" in n)
            say(f"      compiled wired and ran; the engine answered for {len(answered)} "
                f"tubes: {', '.join(answered)}")
            try:
                result.field_series(f"{engine.name}.{mesh_port_name('temperature', 'Tube#3')}")
                say("      Tube#3 has a field")
            except KeyError:
                say("      Tube#3 has no field - it is not in the solve, and nothing said so")
        finally:
            os.remove(path)


def W4():
    say("\nW4  the Combine door and a repeated body: a plate cut by Cell, which "
        "a rule places three times")
    try:
        import tkinter as tk
        import g4cadui
    except Exception as error:
        say(f"  not run: {error}")
        return
    import g4placement
    import g4regions

    def box(name, pos, half, repeat=None):
        volume = {"name": name, "shape": "box", "mother": "World", "unit": "m",
                  "params": dict(zip(("half_x", "half_y", "half_z"), half)),
                  "pos": dict(zip("xyz", pos)), "pos_unit": "m",
                  "material": "G4_Fe"}
        if repeat:
            volume["repeat"] = repeat
        return volume

    config = {"volumes": [
        box("Plate", (0.05, 0.0, 0.0), (0.06, 0.02, 0.005)),
        box("Cell", (0.0, 0.0, 0.0), (0.005, 0.005, 0.01),
            {"kind": "grid", "counts": [3, 1, 1], "pitch": [0.05, 0.0, 0.0]})]}
    say(f"  placed: {[v['name'] for v in g4placement.volumes(config)]} - the "
        f"preview draws three cells through the plate")
    volumes = g4placement.described(config)
    by_name = {v["name"]: v for v in volumes}
    centres = {v["name"]: g4regions.absolute_centre(v, by_name) for v in volumes}
    root = tk.Tk()
    root.withdraw()
    try:
        dialog = g4cadui.CombineDialog(root, volumes, centres)
        dialog.first_var.set("Plate")
        dialog.second_var.set("Cell")
        dialog.op_var.set("cut")
        dialog.name_var.set("Holed")
        dialog._changed()
        dialog._work_out()
        say(f"  the door says: {short(dialog.report.cget('text'), 150)}")
        record = dialog.record or {}
        volume = record.get("volume_m3") or (record.get("solid") or {}).get("volume_m3")
        plate = 0.12 * 0.04 * 0.01
        hole = 0.01 * 0.01 * 0.01
        if volume:
            say(f"  the cut body: {volume * 1e6:.1f} cm3 - the plate {plate * 1e6:.1f}, "
                f"less one cell {(plate - hole) * 1e6:.1f}, less three "
                f"{(plate - 3 * hole) * 1e6:.1f}")
        say(f"  the recipe's second operand carries 'repeat': "
            f"{'repeat' in dialog.recipe()['with'][0]}")
    except Exception as error:
        say(f"  the door raised {type(error).__name__}: {short(error)}")
    finally:
        root.destroy()


def W5():
    say("\nW5  the results page's field tint on the tube bank: what the page "
        "hands its preview (g4interview.SystemFlow._show_moment, driven with a "
        "stand-in page around a real run)")
    if not _needs("gmsh", "skfem"):
        return
    from types import SimpleNamespace
    import g4catalog
    import g4compile
    import g4interview
    import g4placement
    import g4study
    study = g4study.Study.load(os.path.join(ROOT, "examples/engines/tube_bank_study.json"))
    spec = study.spec()
    plan = g4compile.compile_study(study, spec)
    if not plan.wired():
        say(f"  not wired here: {[short(p, 100) for p in plan.problems + plan.unavailable]}")
        return
    result = plan.run()
    shown = []
    for quantity in ("temperature", "(nothing)"):
        page = SimpleNamespace(
            result=result, _result_time=1.0,
            result_time_label=SimpleNamespace(configure=lambda **k: None),
            result_plot=SimpleNamespace(set_marker=lambda t: None),
            spec=lambda: spec, view=lambda: g4catalog.SystemView(spec),
            field_var=SimpleNamespace(get=lambda q=quantity: q),
            result_preview=SimpleNamespace(show=shown.append),
            field_scale=SimpleNamespace(configure=lambda **k: None),
            _move_fields=lambda: None)
        try:
            g4interview.SystemFlow._show_moment(page, 1.0)
        except Exception as error:
            say(f"  tint by {quantity}: the page raised {type(error).__name__}: {short(error)}")
            continue
        config = shown[-1]
        colours = {v["name"]: v.get("color") for v in g4placement.volumes(config)}
        grey = sorted(n for n, c in colours.items() if c == "0.30 0.34 0.40 0.18")
        say(f"  tint by {quantity}: {len(colours)} bodies drawn; ghosted grey: "
            f"{len(grey)} ({', '.join(grey[:3])} ..)" if grey else
            f"  tint by {quantity}: {len(colours)} bodies drawn, none ghosted; "
            f"colours {sorted(set(map(str, colours.values())))[:3]}")


def W6():
    say("\nW6  the sweep's own open (reopen_sweep.opened) on the tube bank written "
        "out as its instances - the self-test's 'repeat expanded' file")
    import g4placement
    import reopen_sweep
    path = os.path.join(ROOT, "examples", "engines", "tube_bank_study.json")
    data = json.load(open(path, encoding="utf-8"))
    geometry = data["model"]["geometry"]
    geometry["volumes"] = [dict(v) for v in g4placement.volumes(geometry)]
    out = _write_beside_the_part(data, "review9_W6_expanded_study.json")
    try:
        reopen_sweep.opened(out)
        say("  opened")
    except Exception as error:
        frames = traceback.extract_tb(sys.exc_info()[2])
        say(f"  {type(error).__name__}: {error}")
        say("    at " + " <- ".join(f"{os.path.basename(f.filename)}:{f.lineno} {f.name}"
                                    for f in frames[-4:][::-1]))
    finally:
        os.remove(out)


PROBES = {name: globals()[name] for name in ("W1", "W2", "W3", "W4", "W5", "W6")}


def main(names):
    say(f"repro_stage6b_review9 on {ROOT}")
    for name in names or PROBES:
        try:
            PROBES[name]()
        except Exception:                                # an outcome, printed
            say(f"  {name} raised:")
            say("    " + "\n    ".join(traceback.format_exc().splitlines()[-6:]))


if __name__ == "__main__":
    main(sys.argv[1:])
