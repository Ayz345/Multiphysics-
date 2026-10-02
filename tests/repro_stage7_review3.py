"""
repro_stage7_review3.py - probes for stage 7, milestone 2, round 1 (e2936ed:
the questions a field is for). Prints what the code does; a refusal is an
outcome; nothing asserts.

    python tests/repro_stage7_review3.py            every probe
    python tests/repro_stage7_review3.py S1 S4      only those

S1  where, on answers known and asymmetric: T = 300 + 1e4 x + 3e3 y + 1e3 z on
    a 1 cm cube of tetrahedra - the largest value at one corner, the smallest
    at the opposite one - at points and on cells, through `g4reduce.reduce`
    (the goal's route) and `Result.hottest`; and a plateau (a whole face at the
    largest value).
S2  how much is over, against an exact share: T = 300 + 1e4 x, limit 320 K,
    exact 0.30, n = 2 .. 16 - the estimate, the bracket, whether the bracket
    holds 0.30; a limit equal to node values; a limit equal to a cell's mean.
S3  a field with a NaN at the first and at the last node, and an infinity -
    every question.
S4  time above, against exact answers: a ramp crossing inside a step; a peak
    between two samples; one sample; a limit equal to a sample; a minimum
    criterion; a step shorter than the time beyond.
S5  a limit's unit: fraction_above(320 K), (46.85 C), (0.32 kK), (320) with no
    unit, (320 Pa); a bare fraction_above with a criterion of the quantity, of
    another quantity, and a minimum criterion - compiled on the slab example.
S6  max(face): a named face, a face its mesh does not name, a field on cells,
    a field already on a face.
S7  converge's spatial knob: meshfem_converge_study's three mesh sizes, run -
    the requested h ratio against the mesh made (its nodes, and (V/cells)^(1/3)),
    the observed order on each, and which meshes the level's size counts.
S8  the saved study reopened: a goal with fraction_above(1700 K) and one with
    max(...) - saved, reopened, resolved twice; the rule's text kept.
S9  the bracket's premise on CalculiX's mesh: which element the tube's deck
    uses, and whether a field at its points stays between its cells' corner
    values.

S7 meshes with gmsh and solves with g4fem (base Python). S9 needs CalculiX.
"""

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

import g4catalog  # noqa: E402
import g4compile  # noqa: E402
import g4reduce  # noqa: E402
import g4study  # noqa: E402
import g4system  # noqa: E402
from g4meshfield import Mesh, MeshField  # noqa: E402

SIZE = 0.01
KUHN = ((0, 1, 3, 7), (0, 1, 5, 7), (0, 2, 3, 7),
        (0, 2, 6, 7), (0, 4, 5, 7), (0, 4, 6, 7))


def say(*parts):
    print(*parts, flush=True)


def short(text, width=170):
    text = " ".join(str(text).split())
    return text if len(text) <= width else text[:width - 3] + "..."


def cube(n, faces=True):
    step = SIZE / n
    index, points = {}, []
    for k in range(n + 1):
        for j in range(n + 1):
            for i in range(n + 1):
                index[(i, j, k)] = len(points)
                points.append((i * step - SIZE / 2, j * step - SIZE / 2,
                               k * step - SIZE / 2))
    cells = []
    for k in range(n):
        for j in range(n):
            for i in range(n):
                corner = [index[(i + (c & 1), j + (c >> 1 & 1), k + (c >> 2 & 1))]
                          for c in range(8)]
                cells.extend([corner[a] for a in tet] for tet in KUHN)
    named = {}
    if faces:
        named = {"xplus": [index[(n, j, k)] for j in range(n + 1) for k in range(n + 1)],
                 "xminus": [index[(0, j, k)] for j in range(n + 1) for k in range(n + 1)]}
    try:
        return Mesh("Box", "body", points, "tetra", cells, name=f"{n}^3", faces=named)
    except TypeError:
        return Mesh("Box", "body", points, "tetra", cells, name=f"{n}^3")


def field(mesh, f, location="point", kind="local"):
    if location == "point":
        values = [f(p) for p in mesh.points]
    else:
        values = [f(tuple(sum(mesh.points[i][k] for i in c) / 4 for k in range(3)))
                  for c in mesh.cells]
    return MeshField(mesh, values, kind, location, body="Box")


def ask(label, fn):
    try:
        say(f"  {label}: {fn()!r}")
    except Exception as error:
        say(f"  {label}: REFUSED {type(error).__name__}: {short(error, 200)}")


def s1():
    say("S1 - where, known and asymmetric")
    mesh = cube(4)
    lin = lambda p: 300 + 1e4 * p[0] + 3e3 * p[1] + 1e3 * p[2]
    for location in ("point", "cell"):
        f = field(mesh, lin, location)
        ask(f"max at {location}s (exact 370 K at (+5,+5,+5) mm for points)",
            lambda: g4reduce.reduce(f, "max", beside=True))
        ask(f"min at {location}s (exact 230 K at (-5,-5,-5) mm for points)",
            lambda: g4reduce.reduce(f, "min", beside=True))
    f = field(mesh, lin)
    r = g4system.Result([])
    r.record_fields(0.0, {"T": f})
    r.record_fields(1.0, {"T": f.with_values([v + 5 for v in f.values])})
    ask("Result.hottest over two samples (exact 375 K, t = 1)",
        lambda: (lambda h: (h[0], h[2], h[1].describe("K")))(r.hottest("T")))
    plateau = field(mesh, lambda p: 300 + 1e4 * p[0])
    ask("a plateau, the x+ face at 350 K", lambda: g4reduce.reduce(plateau, "max", beside=True))
    import g4meshfield
    ask("its Place", lambda: g4meshfield.extreme(plateau, "max").describe("K"))


def s2():
    say("S2 - how much is over, exact share 0.30")
    import g4meshfield
    for n in (2, 4, 8, 16):
        mesh = cube(n, faces=False)
        f = field(mesh, lambda p: 300 + 1e4 * p[0])
        number, beside = g4reduce.reduce(f, "fraction_above(320 K)", beside=True)
        held = beside["low"] <= 0.30 <= beside["high"]
        say(f"  n={n:2d}: share {number:.6f} (err {number - 0.3:+.4f}); bracket "
            f"[{beside['low']:.6f}, {beside['high']:.6f}] width "
            f"{beside['high'] - beside['low']:.4f}, holds 0.30: {held}")
    mesh = cube(4, faces=False)
    f = field(mesh, lambda p: 300 + 1e4 * p[0])
    ask("limit 300 K = the x=0 nodes (exact strictly-over share 0.5)",
        lambda: g4reduce.reduce(f, "fraction_above(300 K)", beside=True))
    means = g4meshfield.cell_values(f)
    m = sorted(set(round(v, 9) for v in means))[len(set(round(v, 9) for v in means)) // 2]
    exact = [v for v in means if abs(v - m) < 1e-9][0]
    ask(f"limit = a cell's mean ({exact!r} K)",
        lambda: g4reduce.reduce(f, f"fraction_above({exact!r} K)", beside=True))
    r = g4system.Result([])
    r.record_fields(0.0, {"T": f})
    ask("Result.fraction_above(320) (the same copy)", lambda: r.fraction_above("T", 320.0))
    import g4viz
    ask("g4viz.volume_above(320)/total (the same copy)",
        lambda: g4viz.volume_above(f, 320.0) / mesh.total_measure())


def s3():
    say("S3 - a NaN, an infinity")
    mesh = cube(4, faces=False)
    base = field(mesh, lambda p: 300 + 1e4 * p[0])
    for label, where, bad in (("NaN first", 0, float("nan")),
                              ("NaN last", len(base.values) - 1, float("nan")),
                              ("+inf mid", 60, float("inf"))):
        vals = list(base.values)
        vals[where] = bad
        f = base.with_values(vals)
        r = g4system.Result([])
        r.record_fields(0.0, {"T": f})
        r.record_fields(1.0, {"T": f})
        say(f" {label}:")
        for rule in ("max", "min", "fraction_above(320 K)", "volume_mean"):
            ask(f"reduce {rule}", lambda: g4reduce.reduce(f, rule))
        ask("Result.hottest", lambda: r.hottest("T")[2])
        ask("Result.fraction_above", lambda: r.fraction_above("T", 320.0))
        ask("Result.time_above", lambda: r.time_above("T", 320.0))


def s4():
    say("S4 - time above, exact answers")
    ta = g4system.time_above
    cases = (("ramp 300->400 over [0,10], limit 350 (exact 5)", [0, 10], [300, 400], 350),
             ("ramp in 3 samples 300,350,400 limit 325 (exact 7.5)", [0, 5, 10], [300, 350, 400], 325),
             ("peak between samples: 300, 300 (exact 0 seen; a peak unseen)", [0, 10], [300, 300], 350),
             ("one sample, hot", [0], [400], 350),
             ("limit equal to a sample: 300, 350, 400 limit 350 (exact 5)", [0, 5, 10], [300, 350, 400], 350),
             ("down-crossing 400->300 limit 375 (exact 2.5)", [0, 10], [400, 300], 375),
             ("hot throughout 400,410 limit 350 (exact 10)", [0, 10], [400, 410], 350))
    for label, t, v, limit in cases:
        ask(label, lambda: ta(t, v, limit))
    import g4studytypes
    crit = type("C", (), {"compare": "min", "value": 325.0})()
    r = g4system.Result(["x.out"])
    for t, v in ((0, 300), (5, 350), (10, 300)):
        r.record(t, {"x.out": v})
    ask("a minimum criterion 325 on 300,350,300 (exact below: 2.5 + 2.5 = 5)",
        lambda: g4studytypes.time_beyond(r, "x.out", crit))
    r.held["x.out"] = 5.0
    ask("the same with the last answer held from t = 5 (counted to 5: exact 2.5)",
        lambda: g4studytypes.time_beyond(r, "x.out", crit))


def _slab():
    path = os.path.join(ROOT, "examples", "engines", "slab_too_hot_study.json")
    return path if os.path.exists(path) else None


def s5():
    say("S5 - a limit's unit, and a bare share with a criterion")
    path = _slab()
    if path is None:
        say("  no slab example")
        return
    base = g4study.Study.load(path)
    goal0 = base.goals[0]
    say(f"  the example's goal: {goal0.quantity}@{goal0.where} reduce={goal0.reduce!r} "
        f"against={goal0.against!r}")
    face = goal0.where[0] if goal0.where else "Slab"
    rules = ["fraction_above(1700 K)", "fraction_above(1426.85 C)",
             "fraction_above(1.7 kK)", "fraction_above(1700)",
             "fraction_above(1700 Pa)", "volume_above(1700 K)"]
    for rule in rules:
        study = g4study.Study.load(path)
        study.goals = [g4study.Goal(id="s5", ask="s5", quantity="temperature",
                                    where=[face], reduce=rule)]
        spec = study.spec()
        study.resolve(g4catalog.SystemView(spec))
        plan = g4compile.wiring(study, spec)
        said = [r.words for r in plan.refused]
        say(f"  {rule}: {'wired' if (('temperature', face) and not said) else short(said[0], 150)}")
    crits = [c for c in getattr(g4catalog, "CRITERIA", {}).values()] if isinstance(
        getattr(g4catalog, "CRITERIA", None), dict) else list(getattr(g4catalog, "CRITERIA", []) or [])
    temp_max = next((c for c in crits if c.quantity == "temperature" and c.compare == "max"), None)
    other = next((c for c in crits if c.quantity != "temperature"), None)
    a_min = next((c for c in crits if c.compare == "min"), None)
    for label, crit in (("its own criterion (max)", temp_max), ("another quantity's", other),
                        ("a minimum criterion", a_min)):
        if crit is None:
            say(f"  bare fraction_above with {label}: no such criterion in the catalogue")
            continue
        study = g4study.Study.load(path)
        study.goals = [g4study.Goal(id="s5", ask="s5", quantity=crit.quantity if label == "a minimum criterion" else "temperature",
                                    where=[face], reduce="fraction_above", against=crit.id)]
        spec = study.spec()
        study.resolve(g4catalog.SystemView(spec))
        plan = g4compile.wiring(study, spec)
        said = [r.words for r in plan.refused] + [o.question for o in study.open if o.kind == "field"]
        say(f"  bare fraction_above, {label} ({crit.id}: {crit.quantity} {crit.compare} "
            f"{crit.value} {crit.unit}): of_goal -> {g4reduce.of_goal(study.goals[0])!r}; "
            f"{'wired' if not said else short(said[0], 140)}")


def s6():
    say("S6 - max(face)")
    mesh = cube(4)
    say(f"  the test mesh names faces: {sorted(getattr(mesh, 'faces', {}) or {})}")
    f = field(mesh, lambda p: 300 + 1e4 * p[0] + 3e3 * p[1])
    ask("max(xminus) (exact 265 K at y = +5 mm on x = -5 mm)",
        lambda: g4reduce.reduce(f, "max(xminus)", beside=True))
    ask("max(top), a face it does not name", lambda: g4reduce.reduce(f, "max(top)", beside=True))
    c = field(mesh, lambda p: 300 + 1e4 * p[0], "cell")
    ask("max(xminus) of a field on cells", lambda: g4reduce.reduce(c, "max(xminus)", beside=True))


def s7():
    say("S7 - converge's spatial knob: requested h against the mesh made")
    import g4qualify
    path = os.path.join(ROOT, "examples", "engines", "meshfem_converge_study.json")
    import g4studytypes
    rows = []
    for h in (0.0018, 0.0009, 0.00045):
        study = g4study.Study.load(path)
        study.study_type = getattr(study, "study_type", None)
        for use in study.engine_uses:
            if use.engine == "meshfem":
                use.params["mesh_size"] = h
        study.vary = []
        spec = study.spec()
        plan = g4compile.compile_study(study, spec)
        if not plan.ready():
            say(f"  h={h}: not ready - {short((plan.problems + plan.unavailable)[0], 140)}")
            return
        started = time.perf_counter()
        result = plan.run()
        meshes = {}
        for name, snaps in result.fields.items():
            m = getattr(snaps[-1][1], "mesh", None)
            if m is not None:
                meshes[m.fingerprint()] = (name, len(m.points), len(m.cells),
                                           m.total_measure())
        pellet = max(meshes.values(), key=lambda v: v[1])
        hot = g4studytypes.goal_value(result, study.goals[0])
        size = g4studytypes._size_of(result, g4qualify.knob_for(
            "engines.meshfem.params.mesh_size", [0.0018, 0.0009, 0.00045]))
        rows.append((h, pellet[1], pellet[2], (pellet[3] / pellet[2]) ** (1 / 3), hot, size,
                     len(meshes)))
        say(f"  h={h}: {pellet[1]} nodes, {pellet[2]} cells, (V/cells)^(1/3) "
            f"{(pellet[3] / pellet[2]) ** (1 / 3) * 1000:.4f} mm; largest T {hot!r}; "
            f"_size_of {size} over {len(meshes)} recorded mesh(es); {time.perf_counter() - started:.1f} s")
    if len(rows) == 3:
        exact = 1426.31
        actual = [rows[0][3] / rows[1][3], rows[1][3] / rows[2][3]]
        by_nodes = [(rows[1][1] / rows[0][1]) ** (1 / 3), (rows[2][1] / rows[1][1]) ** (1 / 3)]
        values = [r[4] for r in rows]
        say(f"  requested ratios [2, 2]; (V/cells)^(1/3) ratios "
            f"{[round(x, 3) for x in actual]}; nodes^(1/3) ratios {[round(x, 3) for x in by_nodes]}")
        for label, ratios in (("requested", [2.0, 2.0]), ("by cells", actual), ("by nodes", by_nodes)):
            try:
                p = g4qualify.observed_order(values, ratios)
            except Exception as error:
                p = f"{type(error).__name__}"
            say(f"  observed order on {label} ratios: {p}")
        say(f"  errors against 1426.31 K: {[round(v - exact, 4) for v in values]}")


def s8():
    say("S8 - the saved study reopened")
    path = _slab()
    if path is None:
        say("  no slab example")
        return
    study = g4study.Study.load(path)
    face = study.goals[0].where[0] if study.goals and study.goals[0].where else "Slab"
    study.goals.append(g4study.Goal(id="s8a", ask="s8a", quantity="temperature",
                                    where=[face], reduce="fraction_above(1700 K)"))
    study.goals.append(g4study.Goal(id="s8b", ask="s8b", quantity="temperature",
                                    where=[face], reduce="max"))
    spec = study.spec()
    study.resolve(g4catalog.SystemView(spec))
    saved = os.path.join(tempfile.mkdtemp(), "s8.json")
    study.save(saved)
    again = g4study.Study.load(saved)
    view = g4catalog.SystemView(again.spec())
    read = json.dumps(again.to_dict(), sort_keys=True)
    again.resolve(view)
    once = json.dumps(again.to_dict(), sort_keys=True)
    again.resolve(view)
    twice = json.dumps(again.to_dict(), sort_keys=True)
    say(f"  rules kept: {[g.reduce for g in again.goals]}; read=resolved {read == once}; "
        f"once=twice {once == twice}")


def s9():
    say("S9 - the bracket's premise on CalculiX's tube mesh")
    path = os.path.join(ROOT, "examples", "engines", "tube_study.json")
    study = g4study.Study.load(path)
    spec = study.spec()
    plan = g4compile.compile_study(study, spec)
    if not plan.ready():
        say(f"  not ready: {short((plan.problems + plan.unavailable)[0], 140)}")
        return
    result = plan.run()
    for name, snaps in result.fields.items():
        f = snaps[-1][1]
        if not hasattr(f, "mesh") or f.components != 1 or f.location != "point":
            continue
        mesh = f.mesh
        corners = len(mesh.cells[0])
        say(f"  {name}: {mesh.cell_type}, {corners} nodes a cell, {len(mesh.cells)} cells, "
            f"{len(mesh.points)} points")
        if corners > 4:
            out = 0
            for cell in mesh.cells:
                vertex = [f.values[i] for i in cell[:4]]
                if any(not (min(vertex) - 1e-9 <= f.values[i] <= max(vertex) + 1e-9)
                       for i in cell[4:]):
                    out += 1
            say(f"    cells with a mid-side value outside their corners' range: {out} "
                f"of {len(mesh.cells)}")


PROBES = {"S1": s1, "S2": s2, "S3": s3, "S4": s4, "S5": s5, "S6": s6, "S7": s7,
          "S8": s8, "S9": s9}

if __name__ == "__main__":
    wanted = [a.upper() for a in sys.argv[1:]] or list(PROBES)
    say(f"repro_stage7_review3 on {ROOT}")
    for key in wanted:
        try:
            PROBES[key]()
        except Exception:
            say(f"{key}: the probe itself failed")
            traceback.print_exc()
        say("")
