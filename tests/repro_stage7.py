"""
repro_stage7.py - probes for stage 7, milestone 1 (9f14f3b: a goal on a field
reaches what can answer it, or asks). Prints what the code does; a refusal is
an outcome; nothing asserts. Run from the repository (or a clean export).

    python tests/repro_stage7.py            every probe
    python tests/repro_stage7.py Q1 Q4      only those

Q1  the corpus of field goals, wider than the sweep's one per file: every
    shipped file, every body with matter, every quantity the file already
    answers there - a goal on its largest value, resolved, and put to the
    wiring step. What each came to; what a wired one is wired to (the model's
    profile, an engine's mesh port, an engine's profile port); whether the
    field refusal's record is the domain that owns the quantity there; and
    what a resolve with the goal costs.
Q2  the question's own advice, followed: 02_fusion's field question on
    Armour's temperature. Each method it offers, put in place in that body
    as the last page would, and resolved - is the question gone, named as
    gone, and is the goal wired?
Q3  the engines the question names: for each asked quantity, the engines the
    question lists against the engines whose shipped connections publish
    that quantity on a mesh (read from the engine blocks the wiring step
    builds for every shipped engine study).
Q4  a field question answered in the file by hand - with a method, and with
    a number - resolved and wired.
Q5  two goals on one quantity in one body, by two rules; the first goal's
    rule taken off; a save and a reopen.
Q6  goals the demonstration did not write: every body (`where` empty), two
    bodies, a global quantity, a misspelt rule.
Q7  a refusal at the model step elsewhere in the study: is the field
    question still asked?
Q8  "asking writes nothing into the study", over the whole corpus and with a
    field goal in place: the written study, and every domain's and engine
    use's params, before and after `g4compile.wiring`.
Q9  the position goals over the corpus: does each question name the goal's
    body; is any motion or PID adopted; the controller question after two
    bodies are given a feedback movement.
Q10 a goal wired to an engine's profile port that no call fills, RUN: the
    goal's number beside the engine's own number, and whether any shape was
    recorded - meshfem's energy balance, CALPHAD's melt fraction, and three
    of the sweep's own `+field` cells counted `wired` (cantera_study,
    decay_study, gradient_study). `Q10_ONLY=decay_study,...` picks cases.
Q11 the one `mended` cell, RUN for two steps: 03's largest neutron flux in
    Waste, answered after the go-back by the transport it adopted.

Needs gmsh for the files with a CAD part or a mesh (the base Python has it).
Q10 and Q11 need the solvers' Python (`.venv-engines\\Scripts\\python.exe`:
pycalphad, Cantera, the OpenMC API) and OpenMC in WSL; decay_study and 03 run
OpenMC. Each says what it lacks and goes on.
"""

import copy
import glob
import json
import os
import statistics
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
import g4study  # noqa: E402

HAS_WIRING = hasattr(g4compile, "wiring")


def say(*parts):
    print(*parts, flush=True)


def short(text, width=170):
    text = " ".join(str(text).split())
    return text if len(text) <= width else text[:width - 3] + "..."


def files():
    return (sorted(glob.glob(os.path.join(ROOT, "studies", "*.json")))
            + sorted(glob.glob(os.path.join(ROOT, "examples", "engines",
                                            "*study*.json"))))


def opened(path):
    study = g4study.Study.load(path)
    spec = study.spec()
    return study, spec, g4catalog.SystemView(spec)


def named(name):
    folder = "studies" if name[:2].isdigit() else os.path.join("examples", "engines")
    return os.path.join(ROOT, folder, name + ".json")


def owner_of(study, quantity, where, view):
    """The sweep's own rule (reopen_sweep.owner_of), repeated so this runs on
    the parent too."""
    if quantity in g4study.FROM_MIXTURE:
        return "system"
    for domain in study.domains:
        cap, method = domain.cap(), domain.spec()
        if cap is None:
            continue
        provided = list(method.provides if method and method.provides
                        else cap.provides)
        if quantity in provided and (not domain.where or where in domain.where):
            return domain.id
    for use in study.engine_uses:
        if quantity in use.produces and where in use.regions(view.names()):
            return use.id
    for applied in study.loads:
        if applied.quantity() == quantity and (not applied.where
                                               or where in applied.where):
            return applied.id
    return ""


def field_qs(study, quantity=None, where=None):
    return [o for o in study.open if o.kind == "field"
            and (quantity is None or o.quantity == quantity)
            and (where is None or o.where == where)]


def route(study, spec, quantity, body, how="max"):
    """What the wiring step wires the goal's number to, or its refusals."""
    if not HAS_WIRING:
        return "parent: no wiring step to ask"
    plan = g4compile.wiring(study, spec)
    key = (quantity, body, how)
    if key in plan.reductions:
        source = g4compile._field_source(plan, quantity, body)
        if source is None:
            return "wired, source not found"
        block, port, rank = source
        engine = next((u.engine for u in study.engine_uses
                       if plan.engines.get(u.id) is not None
                       and plan.engines[u.id].name == block), None)
        return f"wired to {rank} of {engine or block}"
    first = plan.refused[0] if plan.refused else None
    return ("refused: " + short(first.words, 110)) if first else "not wired, nothing refused"


def written(study):
    return json.dumps(study.to_dict(), sort_keys=True, default=str)


# ----------------------------------------------------------------------------

def q1():
    say("Q1 - every quantity a file answers in a body, asked for its largest value")
    outcomes, routes, times, plain = {}, {}, [], []
    misattributed, examples = [], {}
    for path in files():
        name = os.path.basename(path)[:-5]
        try:
            study, spec, view = opened(path)
            t0 = time.perf_counter()
            study.resolve(view)
            plain.append((time.perf_counter() - t0, name))
            bodies = [r.name for r in view.filled()] or view.names()
        except Exception as error:
            say(f"  {name}: not opened - {type(error).__name__}: {short(error, 120)}")
            continue
        for body in bodies:
            for quantity in sorted(g4catalog.QUANTITIES):
                entry = g4catalog.quantity(quantity)
                if (entry is None or entry.scope == "global"
                        or entry.kind == "source" or entry.extensive):
                    continue
                try:
                    study, spec, view = opened(path)
                    owner = owner_of(study, quantity, body, view)
                    if not owner or owner == "system":
                        continue
                    study.goals.append(g4study.Goal(
                        ask="q1", quantity=quantity, where=[body], reduce="max"))
                    t0 = time.perf_counter()
                    study.resolve(view)
                    times.append((time.perf_counter() - t0, name, body, quantity))
                    asked = field_qs(study, quantity, body)
                    went = any("set aside" in n and "as a field" in n
                               for n in study.notes)
                    if asked:
                        kind = "asked" + (" twice" if len(asked) > 1 else "")
                        where_to = ""
                    else:
                        where_to = route(study, spec, quantity, body)
                        kind = ("mended" if went and where_to.startswith("wired")
                                else "wired" if where_to.startswith("wired")
                                else "other")
                    outcomes[kind] = outcomes.get(kind, 0) + 1
                    examples.setdefault(kind, []).append(f"{name}:{quantity}@{body}")
                    if where_to.startswith("wired"):
                        routes[where_to] = routes.get(where_to, [])
                        routes[where_to].append(f"{name}:{quantity}@{body}")
                    if kind == "other":
                        say(f"  OTHER {name} {quantity}@{body}: {where_to}")
                    if HAS_WIRING and asked:
                        # The refusal's record against the domain that owns
                        # the quantity there, as the walk recorded it.
                        study._ask_fields  # noqa: B018 (exists)
                        plan = g4compile.wiring(study, spec)
                        for found in plan.refused:
                            if found.field is None or found.field[1:3] != (quantity, body):
                                continue
                            rec = found.record
                            by = getattr(study, "_owners", {}).get((quantity, body), "")
                            if rec is not None and by and rec.id != by:
                                misattributed.append(
                                    f"{name}:{quantity}@{body} record {rec.id} "
                                    f"({rec.capability}.{rec.method}), owner {by}")
                except Exception as error:
                    say(f"  {name} {quantity}@{body}: CRASH {type(error).__name__}: "
                        f"{short(error, 140)}")
    say(f"  outcomes: {outcomes}")
    for kind, where in sorted(examples.items()):
        say(f"    {kind}: e.g. {', '.join(where[:4])}")
    for where_to, cells in sorted(routes.items()):
        say(f"  {where_to}: {len(cells)} - e.g. {', '.join(cells[:5])}")
    say(f"  field refusals whose record is not the owner: {len(misattributed)}")
    for line in misattributed[:10]:
        say(f"    {line}")
    if times:
        ts = sorted(t for t, *_ in times)
        worst = max(times)
        say(f"  resolve with the field goal: {len(ts)} goals, median "
            f"{statistics.median(ts) * 1000:.1f} ms, 90th "
            f"{ts[int(0.9 * len(ts))] * 1000:.1f} ms, worst {worst[0] * 1000:.0f} ms "
            f"({worst[1]} {worst[3]}@{worst[2]})")
    if plain:
        total = sum(t for t, _ in plain)
        worst = max(plain)
        say(f"  plain resolve of each file: {len(plain)} files, total {total:.2f} s, "
            f"worst {worst[0] * 1000:.0f} ms ({worst[1]})")


def q2():
    say("Q2 - 02_fusion's field question on Armour, its advice followed")
    study, spec, view = opened(named("02_fusion"))
    study.goals.append(g4study.Goal(ask="q2", quantity="temperature",
                                    where=["Armour"], reduce="max"))
    study.resolve(view)
    asked = field_qs(study, "temperature", "Armour")
    if not asked:
        say("  no field question asked")
        return
    say(f"  options: {[o[:2] for o in asked[0].options]}")
    path = os.path.join(tempfile.mkdtemp(), "q2.json")
    study.save(path)
    for cap_id, method_id, _label in asked[0].options:
        for how in ("Armour only", "the whole domain"):
            again, spec2, view2 = opened(path)
            heat = [d for d in again.domains if d.capability == cap_id]
            if how == "the whole domain":
                for d in heat:
                    d.method = method_id
                    d.pinned = True
            else:
                for d in heat:
                    d.where = [w for w in (d.where or view2.names()) if w != "Armour"]
                again.domains.append(g4study.Domain(
                    capability=cap_id, method=method_id, where=["Armour"],
                    pinned=True))
            try:
                again.resolve(view2)
                left = field_qs(again, "temperature", "Armour")
                gone = [n for n in again.notes if "question went with it" in n]
                say(f"  {cap_id}.{method_id} in {how}: question left {len(left)}, "
                    f"named gone {len(gone)}; {route(again, spec2, 'temperature', 'Armour')}")
                problems = g4compile.compile_study(again, spec2).problems
                say(f"    compile: {'wired' if not problems else short(problems[0], 150)}")
            except Exception as error:
                say(f"  {cap_id}.{method_id} in {how}: CRASH {type(error).__name__}: "
                    f"{short(error, 150)}")


def q3():
    say("Q3 - the engines a field question names, against what shipped connections publish on a mesh")
    on_mesh, as_profile = {}, {}
    for path in files():
        study, spec, view = opened(path)
        if not study.engine_uses or not HAS_WIRING:
            continue
        plan = g4compile.wiring(study, spec)
        for use in study.engine_uses:
            block = plan.engines.get(use.id)
            if block is None:
                continue
            for port in block.output_specs():
                if port.rank == "mesh_field":
                    on_mesh.setdefault(use.engine, set()).add(port.quantity)
                elif port.rank == "profile":
                    as_profile.setdefault(use.engine, set()).add(port.quantity)
    for engine in g4catalog.ENGINES:
        listed = sorted({q for qs in engine.modes.values() for q in qs})
        say(f"  {engine.id:8s} catalogue lists {listed}")
        say(f"           a shipped connection declares on a mesh: "
            f"{sorted(on_mesh.get(engine.id, ())) or 'none shipped'}; as a profile port: "
            f"{sorted(as_profile.get(engine.id, ())) or 'none shipped'}")
    # And the question's words for one quantity whose engines publish nothing on a mesh.
    for name in ("calphad_study", "cantera_study"):
        path = named(name)
        if not os.path.exists(path):
            continue
        study, spec, view = opened(path)
        for body in view.names():
            for quantity in ("phase_fraction", "melt_fraction", "heat_source"):
                if not owner_of(study, quantity, body, view):
                    continue
                s2, sp2, v2 = opened(path)
                s2.goals.append(g4study.Goal(ask="q3", quantity=quantity,
                                             where=[body], reduce="max"))
                s2.resolve(v2)
                asked = field_qs(s2, quantity, body)
                say(f"  {name} max {quantity}@{body}: "
                    + (f"asked - {short(asked[0].question, 400)}" if asked
                       else route(s2, sp2, quantity, body)))


def q4():
    say("Q4 - a field question answered in the file by hand")
    study, spec, view = opened(named("02_fusion"))
    study.goals.append(g4study.Goal(ask="q4", quantity="temperature",
                                    where=["Armour"], reduce="max"))
    study.resolve(view)
    path = os.path.join(tempfile.mkdtemp(), "q4.json")
    study.save(path)
    for answer in ("heat/stack_1d", 1500.0, "none"):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        for o in data.get("open", []):
            if o.get("kind") == "field":
                o["answer"] = answer
        hand = os.path.join(os.path.dirname(path), "q4_hand.json")
        with open(hand, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=1)
        try:
            again, spec2, view2 = opened(hand)
            again.resolve(view2)
            opens = [(o.kind, o.quantity, o.where, o.answer, o.blocking)
                     for o in again.open if (o.quantity, o.where) == ("temperature", "Armour")]
            heat = [(d.capability, d.method, d.where) for d in again.domains
                    if d.capability == "heat"]
            once = written(again)
            again.resolve(view2)
            say(f"  answer {answer!r}: opens on temperature@Armour {opens}; heat {heat}; "
                f"resolve twice = once: {written(again) == once}")
            problems = g4compile.compile_study(again, spec2).problems
            say(f"    compile: {'wired' if not problems else short(problems[0], 160)}"
                f"{'' if len(problems) < 2 else f' (+{len(problems) - 1} more)'}")
        except Exception as error:
            say(f"  answer {answer!r}: CRASH {type(error).__name__}: {short(error, 160)}")


def q5():
    say("Q5 - two goals on one quantity in one body, by two rules")
    study, spec, view = opened(named("02_fusion"))
    study.goals.append(g4study.Goal(id="gA", ask="q5a", quantity="temperature",
                                    where=["Armour"], reduce="max"))
    study.goals.append(g4study.Goal(id="gB", ask="q5b", quantity="temperature",
                                    where=["Armour"], reduce="volume_mean"))
    study.resolve(view)
    asked = field_qs(study, "temperature", "Armour")
    say(f"  asked {len(asked)}: " + "; ".join(f"why={o.why!r} {short(o.question, 90)}"
                                              for o in asked))
    path = os.path.join(tempfile.mkdtemp(), "q5.json")
    study.save(path)
    again, spec2, view2 = opened(path)
    next(g for g in again.goals if g.id == "gA").reduce = ""
    again.resolve(view2)
    asked = field_qs(again, "temperature", "Armour")
    say(f"  gA's rule taken off: asked {len(asked)}: "
        + "; ".join(f"why={o.why!r} stated={o.stated}" for o in asked)
        + f"; notes on it: {[short(n, 100) for n in again.notes if 'Armour' in n and 'field' in n]}")
    once = written(again)
    again.resolve(view2)
    say(f"  resolve twice = once: {written(again) == once}")


def q6():
    say("Q6 - goals the demonstration did not write")
    cases = (("every body, where empty", "02_fusion", "temperature", [], "max"),
             ("two bodies", "02_fusion", "temperature", ["Armour", "Breeder"], "max"),
             ("a global quantity", "28_coupled_pin", "k_eff", [], "max"),
             ("a misspelt rule", "02_fusion", "temperature", ["Armour"], "maximum"),
             ("a probe on a lumped body", "02_fusion", "temperature", ["Armour"],
              "probe(0, 0, 0)"))
    for label, name, quantity, where, how in cases:
        try:
            study, spec, view = opened(named(name))
            study.goals.append(g4study.Goal(ask="q6", quantity=quantity,
                                            where=list(where), reduce=how))
            study.resolve(view)
            asked = [(o.where, o.blocking, short(o.question, 80)) for o in field_qs(study)]
            once = written(study)
            study.resolve(view)
            problems = g4compile.compile_study(study, spec).problems
            say(f"  {label}: field questions {asked}; twice=once {written(study) == once}")
            say(f"    compile: {'wired' if not problems else short(problems[0], 170)}")
        except Exception as error:
            say(f"  {label}: CRASH {type(error).__name__}: {short(error, 170)}")


def q7():
    say("Q7 - a refusal at the model step elsewhere: is the field question asked?")
    study, spec, view = opened(named("02_fusion"))
    study.goals.append(g4study.Goal(ask="q7", quantity="temperature",
                                    where=["Armour"], reduce="max"))
    study.goals.append(g4study.Goal(ask="q7p", quantity="position",
                                    where=["Heatsink"]))
    study.resolve(view)
    for o in study.open:
        if o.quantity == "position":
            o.answer = "motion/feedback"
    study.resolve(view)
    for o in study.open:
        if o.quantity == "control_signal":
            o.answer = "control_loop/pid"
    study.resolve(view)
    say(f"  opens: {[(o.kind, o.quantity, o.where, o.answer is not None) for o in study.open]}")
    if HAS_WIRING:
        refused = g4compile.wiring(study, spec).refused
        say(f"  wiring refused: {[(r.step, r.kind, short(r.words, 90)) for r in refused[:3]]}")
    problems = g4compile.compile_study(study, spec).problems
    say(f"  compile: {[short(p, 120) for p in problems[:3]]}")


def q8():
    say("Q8 - asking writes nothing into the study")
    moved = []
    for path in files():
        name = os.path.basename(path)[:-5]
        for with_goal in (False, True):
            try:
                study, spec, view = opened(path)
                if with_goal:
                    body = ([r.name for r in view.filled()] or view.names())[0]
                    study.goals.append(g4study.Goal(ask="q8", quantity="temperature",
                                                    where=[body], reduce="max"))
                    study.resolve(view)
                before = (written(study),
                          repr([(d.params, d.where) for d in study.domains]),
                          repr([(u.params, u.id) for u in study.engine_uses]))
                if HAS_WIRING:
                    g4compile.wiring(study, spec)
                g4compile.refusal(study, spec)
                after = (written(study),
                         repr([(d.params, d.where) for d in study.domains]),
                         repr([(u.params, u.id) for u in study.engine_uses]))
                if before != after:
                    which = [w for w, b, a in zip(("file", "domains", "engines"),
                                                  before, after) if b != a]
                    moved.append(f"{name}{' +goal' if with_goal else ''}: {which}")
            except Exception as error:
                moved.append(f"{name}: CRASH {type(error).__name__}: {short(error, 100)}")
    say(f"  {len(files()) * 2} studies asked; changed: {len(moved)}")
    for line in moved[:12]:
        say(f"    {line}")


def q9():
    say("Q9 - position goals over the corpus")
    counted, wrong_body, adopted = 0, [], []
    for path in files():
        name = os.path.basename(path)[:-5]
        try:
            study, spec, view = opened(path)
            bodies = view.names()
        except Exception:
            continue
        for body in bodies:
            for quantity in ("position", "position_demand"):
                try:
                    study, spec, view = opened(path)
                    kept = [(d.capability, d.method, tuple(d.where)) for d in study.domains]
                    study.goals.append(g4study.Goal(ask="q9", quantity=quantity,
                                                    where=[body]))
                    study.resolve(view)
                    new = [(d.capability, d.method, tuple(d.where)) for d in study.domains
                           if (d.capability, d.method, tuple(d.where)) not in kept
                           and d.capability in ("motion", "control_loop")]
                    if new:
                        adopted.append(f"{name} {quantity}@{body}: {new}")
                    asked = [o for o in study.open if o.quantity == quantity
                             and o.where == body and o.answer is None]
                    if asked:
                        counted += 1
                        if not asked[0].question.startswith(f"What moves {body}?"):
                            wrong_body.append(f"{name} {quantity}@{body}: "
                                              f"{short(asked[0].question, 90)}")
                except Exception as error:
                    say(f"  {name} {quantity}@{body}: CRASH {type(error).__name__}: "
                        f"{short(error, 120)}")
    say(f"  asked what moves the body: {counted}; naming another body: "
        f"{len(wrong_body)}; a motion or controller adopted: {len(adopted)}")
    for line in (wrong_body + adopted)[:10]:
        say(f"    {line}")
    # Two moved bodies, each given a feedback movement.
    study, spec, view = opened(named("02_fusion"))
    for body in ("Heatsink", "Breeder"):
        study.goals.append(g4study.Goal(ask="q9", quantity="position", where=[body]))
    study.resolve(view)
    for o in study.open:
        if o.quantity == "position":
            o.answer = "motion/feedback"
    study.resolve(view)
    ctrl = [(o.where, o.blocking, short(o.question, 110)) for o in study.open
            if o.quantity == "control_signal"]
    motion = [(d.method, d.where) for d in study.domains if d.capability == "motion"]
    say(f"  two feedback movements: motion {motion}; controller questions {ctrl}")
    for o in study.open:
        if o.quantity == "control_signal":
            o.answer = "control_loop/pid"
    study.resolve(view)
    pids = [(d.method, d.where) for d in study.domains if d.capability == "control_loop"]
    setpoint = [short(o.question, 110) for o in study.open if o.answer is None]
    once = written(study)
    study.resolve(view)
    say(f"  answered with a PID: {pids}; still asked: {setpoint}; twice=once "
        f"{written(study) == once}")


def q10():
    say("Q10 - a goal wired to an engine's profile port that no call fills, run")
    import g4reduce
    import g4studytypes
    cases = (("meshfem_fem_study", "energy_balance", "Fuel"),
             ("calphad_study", "melt_fraction", "Body"),
             # three of the sweep's own `+field` cells counted `wired`
             ("cantera_study", "temperature", "Gas"),
             ("decay_study", "activity", "Sample"),
             ("gradient_study", "temperature", "Fuel"))
    only = os.environ.get("Q10_ONLY")
    if only:
        cases = [c for c in cases if c[0] in only.split(",")]
    for name, quantity, body in cases:
        try:
            study = g4study.Study.load(named(name))
            study.goals.append(g4study.Goal(id="q10", ask="q10", quantity=quantity,
                                            where=[body], reduce="max"))
            spec = study.spec()
            study.resolve(g4catalog.SystemView(spec))
            asked = field_qs(study, quantity, body)
            plan = g4compile.compile_study(study, spec)
            if asked or not plan.wired():
                say(f"  {name} max {quantity}@{body}: not run - asked {len(asked)}, "
                    f"{short((plan.problems + plan.unavailable + [''])[0], 150)}")
                continue
            source = g4compile._field_source(plan, quantity, body)
            started = time.perf_counter()
            result = plan.run()
            wall = time.perf_counter() - started
            signal = g4reduce.signal_name(quantity, body, "max")
            own = {n: result.data[n][-1] for n in result.data
                   if n.endswith(f".{quantity}@{body}") and n != signal}
            recorded = [n for n in result.fields if quantity in n]
            say(f"  {name} max {quantity}@{body}: wired to {source[2]} {source[1]}; ran "
                f"in {wall:.1f} s")
            say(f"    the goal's number: {g4studytypes.goal_value(result, study.goals[-1])!r} "
                f"(its signal {result.data.get(signal)}); the engine's own number: {own}; "
                f"fields recorded for {quantity}: {recorded or 'none'}; invalid "
                f"signals: {sorted(result.invalid_signals) or 'none'}")
        except Exception as error:
            say(f"  {name} max {quantity}@{body}: {type(error).__name__}: {short(error, 200)}")


def q11():
    say("Q11 - the one mended goal, run: 03's largest neutron flux in Waste, two steps")
    import g4reduce
    import g4studytypes
    study = g4study.Study.load(named("03_repository"))
    study.goals.append(g4study.Goal(id="q11", ask="q11", quantity="neutron_flux",
                                    where=["Waste"], reduce="max"))
    spec = study.spec()
    study.resolve(g4catalog.SystemView(spec))
    adopted = [(u.engine, u.usage, u.params) for u in study.engine_uses]
    steps = study.schedule["t_end"] / study.schedule["dt"]
    say(f"  adopted {adopted}; the file's schedule is {steps:g} steps")
    study.schedule["t_end"] = 2 * study.schedule["dt"]
    try:
        plan = g4compile.compile_study(study, spec)
        if not plan.wired():
            say(f"  not run: {short((plan.problems + plan.unavailable)[0], 200)}")
            return
        started = time.perf_counter()
        result = plan.run()
        signal = g4reduce.signal_name("neutron_flux", "Waste", "max")
        own = {n: result.data[n] for n in result.data
               if n.endswith(".neutron_flux@Waste") and n != signal}
        shapes = {n: [(t, len(f.values)) for t, f in s] for n, s in result.fields.items()
                  if "neutron_flux" in n}
        say(f"  ran in {time.perf_counter() - started:.0f} s; the goal's number "
            f"{result.data.get(signal)}; the engine's own {own}; shapes recorded "
            f"{shapes or 'none'}")
        if shapes:
            name = next(iter(shapes))
            last = result.field_series(name)[-1][1]
            say(f"  the largest value of the last shape: {max(last.values)!r}; "
                f"goal_value {g4studytypes.goal_value(result, study.goals[-1])!r}")
    except Exception as error:
        say(f"  {type(error).__name__}: {short(error, 240)}")


PROBES = {"Q1": q1, "Q2": q2, "Q3": q3, "Q4": q4, "Q5": q5, "Q6": q6, "Q7": q7,
          "Q8": q8, "Q9": q9, "Q10": q10, "Q11": q11}

if __name__ == "__main__":
    wanted = [a.upper() for a in sys.argv[1:]] or list(PROBES)
    say(f"repro_stage7 on {ROOT} (wiring step: {HAS_WIRING})")
    for key in wanted:
        try:
            PROBES[key]()
        except Exception:
            say(f"{key}: the probe itself failed")
            traceback.print_exc()
        say("")
