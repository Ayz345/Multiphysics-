"""
repro_stage7_review2.py - probes for stage 7, milestone 1, round 2 (8a02a40:
review 1's resolution). Prints what the code does; a refusal is an outcome;
nothing asserts. Round 1's probes (`tests/repro_stage7.py`, Q1-Q11) are run
beside these, unchanged.

    python tests/repro_stage7_review2.py            every probe
    python tests/repro_stage7_review2.py R1 R3      only those

R1  the one mend left, RUN: 24's farm sized at screening ("sizing"), a goal on
    the largest temperature in T1 - what the go-back sets aside and adopts,
    whether the plan is ready, and the goal's number against the largest
    value of the shape the run recorded, at every sample.
R2  the same mend where the demonstration did not go: two bodies, every body;
    resolved twice; saved, reopened and resolved.
R3  an option offered "once it is given what it asks for", followed: 27's
    plate, the resistance in Wall - the method put in place as the user
    would, the input it asks for given, resolved and compiled.
R4  a set-aside waiting for its proof when the next try meets what the
    machine lacks: R1's mend with the heat method's library made unavailable
    - is the set-aside taken back, and does the resolve say why?
R5  a goal with no rule on a quantity an engine answers on a mesh in one body
    and not another (`_goal_names_no_number`, which still reads the port).
R6  F1 (b) with a real engine: `decay_study` with every engine port taken for
    a field (the sweep's "any port a field" breakage), RUN - does it stop
    naming the engine, or read 0.0?

R1 runs the app's own in-process solve (no external solver). R6 needs the
solvers' Python (`.venv-engines\\Scripts\\python.exe`) and OpenMC in WSL.
"""

import json
import os
import sys
import tempfile
import time
import traceback
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE, os.path.join(ROOT, "examples", "engines")):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4catalog  # noqa: E402
import g4compile  # noqa: E402
import g4study  # noqa: E402


def say(*parts):
    print(*parts, flush=True)


def short(text, width=170):
    text = " ".join(str(text).split())
    return text if len(text) <= width else text[:width - 3] + "..."


def sizing_path():
    with open(os.path.join(ROOT, "studies", "24_uncertainty_farm.json"),
              encoding="utf-8") as handle:
        data = json.load(handle)
    data.setdefault("study", {})["rigor"] = "sizing"
    path = os.path.join(tempfile.mkdtemp(), "sizing_study.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)
    return path


def opened(path):
    study = g4study.Study.load(path)
    spec = study.spec()
    return study, spec, g4catalog.SystemView(spec)


def with_goal(path, quantity, where, how="max"):
    study, spec, view = opened(path)
    study.goals.append(g4study.Goal(id="r", ask="r", quantity=quantity,
                                    where=list(where), reduce=how))
    study.resolve(view)
    return study, spec, view


def written(study):
    return json.dumps(study.to_dict(), sort_keys=True, default=str)


def summary(study, quantity):
    heat = [(d.capability, d.method, d.where, d.kept()) for d in study.domains
            if d.capability == "heat"]
    asked = [(o.where, len(o.options)) for o in study.open
             if o.kind == "field" and o.quantity == quantity]
    aside = [short(n, 110) for n in study.notes if "set aside" in n]
    return heat, asked, aside


def r1():
    say("R1 - the one mend left, run")
    import g4reduce
    path = sizing_path()
    study, spec, view = with_goal(path, "temperature", ["T1"])
    heat, asked, aside = summary(study, "temperature")
    say(f"  heat {heat}; field questions {asked}; set aside {aside}")
    plan = g4compile.compile_study(study, spec)
    say(f"  wired {plan.wired()}, ready {plan.ready()}; "
        f"{short((plan.problems + plan.unavailable + ['-'])[0], 140)}")
    if not plan.ready():
        return
    source = g4compile._field_source(plan, "temperature", "T1")
    say(f"  the goal's number comes from {source}")
    study.schedule["t_end"] = min(float(study.schedule.get("t_end", 0) or 0),
                                  20 * float(study.schedule.get("dt", 1) or 1))
    plan = g4compile.compile_study(study, spec)
    started = time.perf_counter()
    try:
        result = plan.run()
    except Exception as error:
        say(f"  run: {type(error).__name__}: {short(error, 200)}")
        return
    signal = g4reduce.signal_name("temperature", "T1", "max")
    goal_numbers = result.data.get(signal) or []
    name = f"{source[0]}.{source[1]}"
    shapes = result.fields.get(name) or []
    worst = 0.0
    for t, number in zip(result.t, goal_numbers):
        shape = min(shapes, key=lambda pair: abs(pair[0] - t))[1] if shapes else None
        if shape is not None:
            worst = max(worst, abs(number - max(shape.values)))
    lumped = [n for n in result.data if n.endswith(":T") and "T1" in n]
    say(f"  ran {len(result.t)} samples in {time.perf_counter() - started:.1f} s; "
        f"goal first/last {goal_numbers[:1]} / {goal_numbers[-1:]}; shapes "
        f"recorded {len(shapes)}; |goal - max(shape)| worst {worst:.3g} K; "
        f"the body's own temperature signals {lumped[:2]}")


def r2():
    say("R2 - the mend where the demonstration did not go")
    path = sizing_path()
    for where in (["T1", "T2"], []):
        study, spec, view = with_goal(path, "temperature", where)
        heat, asked, aside = summary(study, "temperature")
        once = written(study)
        study.resolve(view)
        twice = written(study) == once
        plan = g4compile.compile_study(study, spec)
        say(f"  where {where or 'every body'}: heat {heat}; asked {asked}; "
            f"set aside {len(aside)}; twice=once {twice}; ready {plan.ready()} "
            f"{short((plan.problems + plan.unavailable + [''])[0], 100)}")
        saved = os.path.join(tempfile.mkdtemp(), "mended.json")
        study.save(saved)
        again, spec2, view2 = opened(saved)
        before = written(again)
        again.resolve(view2)
        moved = written(again) != before
        heat2, asked2, aside2 = summary(again, "temperature")
        say(f"    saved, reopened, resolved: moved {moved}; heat {heat2}; asked "
            f"{asked2}; notes {[short(n, 90) for n in again.notes][:3]}")


def r3():
    say("R3 - an option offered once it is given what it asks for, followed")
    path = os.path.join(ROOT, "studies", "27_converge_plate.json")
    study, spec, view = with_goal(path, "resistance", ["Wall"])
    asked = [o for o in study.open if o.kind == "field"]
    say(f"  asked: {[(o.quantity, o.where, o.options) for o in asked]}")
    if not asked or not asked[0].options:
        return
    cap_id, method_id, _label = asked[0].options[0]
    saved = os.path.join(tempfile.mkdtemp(), "r3.json")
    study.save(saved)
    again, spec2, view2 = opened(saved)
    for d in again.domains:
        if d.capability == cap_id:
            d.where = [w for w in (d.where or view2.names()) if w != "Wall"]
    again.domains = [d for d in again.domains
                     if not (d.capability == cap_id and not d.where
                             and d.method != method_id)]
    again.domains.append(g4study.Domain(capability=cap_id, method=method_id,
                                        where=["Wall"], pinned=True))
    again.resolve(view2)
    first = g4compile.refusal(again, spec2)
    say(f"  {cap_id}.{method_id} put in Wall: the first refusal "
        f"{first and (first.step, first.kind, short(first.words, 150))}")
    domain = next(d for d in again.domains if (d.capability, d.method)
                  == (cap_id, method_id))
    method = domain.spec()
    params = [p.name for p in (getattr(method, "params", None) or [])]
    say(f"  its params: {params}; stated: {sorted(domain.params)}")
    # Give it what it asks for: every parameter its refusal names, from the
    # body's own length where one is stated.
    if first is not None and first.kind == "input":
        guess = {"length": 0.02, "path_length": 0.02, "distance": 0.02}
        for name in params:
            if name in first.words and name not in domain.params:
                domain.params[name] = guess.get(name, 0.02)
        again.resolve(view2)
        asked2 = [o for o in again.open if o.kind == "field"]
        refused = g4compile.refusal(again, spec2)
        plan = g4compile.compile_study(again, spec2)
        source = (g4compile._field_source(plan, "resistance", "Wall")
                  if plan.model is not None else None)
        say(f"  given {sorted(domain.params)}: field questions {len(asked2)}; "
            f"refusal {refused and short(refused.words, 120)}; wired "
            f"{plan.wired()}; the goal's field {source}; "
            f"{short((plan.problems + [''])[0], 120)}")


def r4():
    say("R4 - a set-aside waiting for its proof meets what the machine lacks")
    import g4system
    path = sizing_path()
    real = g4compile.wiring

    def lacking(study, spec):
        plan = real(study, spec)
        stack = [d for d in study.domains
                 if (d.capability, d.method) == ("heat", "stack_1d")]
        if stack and not plan.refused:
            plan.refused.append(g4compile.Refusal(
                "heat.stack_1d needs scikit-fem in the app Python environment "
                "(planted by the probe)", unavailable=True, step="wiring"))
            plan.goals_reached = False
        return plan
    with patch.object(g4compile, "wiring", lacking):
        study, spec, view = with_goal(path, "temperature", ["T1"])
    heat, asked, aside = summary(study, "temperature")
    machine = [short(n, 140) for n in study.notes
               if "machine" in n or "not asked past" in n or "scikit" in n]
    say(f"  heat {heat}; asked {asked}; set aside {aside}; notes naming the "
        f"machine: {machine or 'none'}")


def r5():
    say("R5 - a goal with no rule, where an engine answers on a mesh in one body only")
    import g4native
    path = os.path.join(ROOT, "studies", "28_coupled_pin.json")
    study, spec, view = opened(path)
    use = next((u for u in study.engine_uses if u.engine == "openmc"), None)
    if use is None:
        say("  no OpenMC use in study 28")
        return
    adapter = g4native.OpenMCAdapter("openmc", dict(use.params))
    try:
        options = adapter.options()
    except Exception as error:
        say(f"  its connection: {type(error).__name__}: {short(error, 120)}")
        return
    regions = options.get("regions") or {}
    say(f"  OpenMC regions in its connection: "
        f"{ {k: sorted((v or {}).get('meshes') or {}) for k, v in regions.items()} }; "
        f"bodies in the study: {view.names()}")
    others = [b for b in view.names() if b not in regions or
              not ((regions.get(b) or {}).get("meshes"))]
    if not others:
        say("  every body has a mesh tally - the case is not in study 28")
        return
    for body in others[:2]:
        s2, sp2, v2 = opened(path)
        s2.goals.append(g4study.Goal(ask="r5", quantity="heat_source",
                                     where=[body]))
        s2.resolve(v2)
        plan = g4compile.wiring(s2, sp2)
        said = [short(p, 160) for p in plan.problems if "values on a mesh" in p]
        say(f"  heat_source@{body}, no rule: {said or 'not refused as values on a mesh'}")


def r6():
    say("R6 - F1 (b) with a real engine: decay_study with every port taken for a field, run")
    import g4engine
    import g4reduce
    path = os.path.join(ROOT, "examples", "engines", "decay_study.json")
    with patch.object(g4engine.EngineBlock, "sends_field",
                      lambda self, quantity, region, rank: True):
        study, spec, view = with_goal(path, "activity", ["Sample"])
        plan = g4compile.compile_study(study, spec)
        say(f"  compile wired {plan.wired()}, ready {plan.ready()}; the goal's field "
            f"{g4compile._field_source(plan, 'activity', 'Sample')}")
        if not plan.ready():
            say(f"  not run: {short((plan.problems + plan.unavailable)[0], 160)}")
            return
        try:
            result = plan.run()
            signal = g4reduce.signal_name("activity", "Sample", "max")
            say(f"  RAN - the goal's number {result.data.get(signal)}")
        except Exception as error:
            say(f"  run stopped: {type(error).__name__}: {short(error, 260)}")


PROBES = {"R1": r1, "R2": r2, "R3": r3, "R4": r4, "R5": r5, "R6": r6}

if __name__ == "__main__":
    wanted = [a.upper() for a in sys.argv[1:]] or list(PROBES)
    say(f"repro_stage7_review2 on {ROOT}")
    for key in wanted:
        try:
            PROBES[key]()
        except Exception:
            say(f"{key}: the probe itself failed")
            traceback.print_exc()
        say("")
