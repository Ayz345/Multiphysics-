"""
repro_stage6b_review4.py - probes for stage 6b, milestone M1b, round 2 of 2
(commit 2a82afb, the resolution of round 1; parent a9447d7). Prints what the
code does; a refusal is an outcome; nothing asserts. No solver, no display.

    python tests/repro_stage6b_review4.py            every probe
    python tests/repro_stage6b_review4.py U2 U3      only those

Round 1's S1 (tests/repro_stage6b_review3.py S1) is run again beside these,
on the commit and its parent. These add what S1 cannot reach now that the
PID and both motion methods stop at "state setpoint" by either door:

U1  each block-wrapped method asked what it hands its block - the settings,
    the quantity `watch` names, each constant - made by three doors: every
    catalogue default written in (Add phenomenon), nothing stated, and every
    key blank; asked of the domain object itself, not modelled.
U2  each block-wrapped method, and the two filled from the body, added to
    bodies of the shipped files by those three doors, the inputs nobody may
    assume (setpoint, limit) stated alike on every side; run 20 steps of the
    study's own dt; every signal compared.
U3  a PID, a trip and an on-off switch on study 27's wall (725 K at the
    20th step): the setpoint or limit absent, blank, None, zero, "0", and
    numbers either side of the wall - what the model step says, by object,
    and what runs.
U4  every goal a person could add, one at a time, on every body: where the
    resolver brings a PID, what refuses it (by object), and then the
    setpoint given as a person gives it (an edit, so theirs), the one
    re-resolve the app makes, and the compile.
U5  study_snapshot.compare on made-up snapshots: a lost or new signal or
    field, and a study that failed alike in both.
U6  a PID made by Add phenomenon, saved and reopened: what the file holds,
    what the reopened study says, and resolve twice against once.
U7  the withheld-margin note: said once, and only where a margin is withheld.
"""

import copy
import json
import math
import os
import sys
import tempfile
import time
import traceback
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4catalog            # noqa: E402
import g4compile            # noqa: E402
import g4domain             # noqa: E402
import g4study              # noqa: E402
import g4system             # noqa: E402
import repro_stage6b as r1  # noqa: E402
import repro_stage6b_review2 as r2  # noqa: E402
import repro_stage6b_review3 as r3  # noqa: E402

say, short, opened, goal = r1.say, r1.short, r1.opened, r1.goal
GIVEN_VALUE = {"setpoint": 400.0, "limit": 400.0}
NEEDS_GIVING = {"control_loop.pid": ("setpoint",),
                "control_loop.on_off": ("limit",),
                "trips.threshold": ("limit",)}


def wrapped():
    """{ident: class} of every block-wrapped domain whose method is ready."""
    import g4blocks     # noqa: F401  (registers the blocks)
    g4catalog._ensure_registered()
    out = OrderedDict()
    for ident, cls in sorted(g4domain.DOMAINS.items()):
        if not (isinstance(cls, type) and issubclass(cls, g4domain.BlockDomain)):
            continue
        cap_id, _, method_id = ident.partition(".")
        cap = g4catalog.capability(cap_id)
        method = cap.method(method_id) if cap else None
        if method is not None and method.ready():
            out[ident] = cls
    return out


def method_of(ident):
    cap_id, _, method_id = ident.partition(".")
    return g4catalog.capability(cap_id).method(method_id)


def doors(ident):
    """{door: params} - the three ways a domain's settings arrive, with the
    inputs nobody may assume stated alike on each."""
    method = method_of(ident)
    given = {k: GIVEN_VALUE[k] for k in NEEDS_GIVING.get(ident, ())}
    seeded = {p.name: p.default for p in method.params}
    seeded.update(given)
    blank = {p.name: "" for p in method.params}
    blank.update(given)
    return OrderedDict([("seeded", seeded), ("nothing", dict(given)),
                        ("blank", blank)])


def handed(cls, params):
    """What the domain object hands its block: (settings, watched quantity,
    constants), or the refusal - asked of the object, as it now answers."""
    domain = cls(where=["Body"], params=copy.deepcopy(params))
    try:
        settings = domain._block_params()
        watched = None
        for port, quantity in cls.INPUTS.items():
            if quantity == "$watch":
                setting = getattr(domain, "_setting", None)
                watched = (setting("watch", quantity) if setting
                           else domain.p("watch", quantity))
        constants = {}
        for port, param in cls.PARAM_INPUTS.items():
            setting = getattr(domain, "_setting", None)
            constants[port] = float((setting(param, 0.0) if setting
                                     else domain.p(param, 0.0)) or 0.0)
        return settings, watched, constants
    except Exception as error:
        return f"{type(error).__name__}: {short(error, 100)}"


def U1():
    say("\nU1  each block-wrapped method asked what it hands its block, by "
        "three doors (the inputs nobody may assume stated alike)")
    for ident, cls in wrapped().items():
        by = OrderedDict((door, handed(cls, params))
                         for door, params in doors(ident).items())
        material = issubclass(cls, getattr(g4domain, "MaterialBlockDomain", ()))
        ref = by["seeded"]
        rows = []
        for door in ("nothing", "blank"):
            got = by[door]
            if isinstance(ref, str) or isinstance(got, str):
                if ref != got:
                    rows.append(f"{door}: {got} (seeded: {ref})")
                continue
            (s_set, s_watch, s_const), (d_set, d_watch, d_const) = ref, got
            for key in sorted(set(s_set) | set(d_set)):
                if s_set.get(key, "<absent>") != d_set.get(key, "<absent>"):
                    rows.append(f"{door}: setting {key}: seeded "
                                f"{short(repr(s_set.get(key, '<absent>')), 40)} "
                                f"{door} {short(repr(d_set.get(key, '<absent>')), 40)}")
            if s_watch != d_watch:
                rows.append(f"{door}: watches {d_watch!r}, seeded {s_watch!r}")
            if s_const != d_const:
                rows.append(f"{door}: constants {d_const}, seeded {s_const}")
        tag = " (fills from the body: its _make adds the body's own first)" \
            if material else ""
        say(f"  {ident:38s} {'same by all three' if not rows else 'DIFFERS'}{tag}")
        for row in rows[:8]:
            say(f"      {row}")


# ---------------------------------------------------------------------------
def added(path, ident, body, params):
    """A study with `ident` added on `body` the way Add phenomenon adds it -
    pinned, the user's - resolved as the app does after."""
    study, spec, view = opened(path)
    cap_id, _, method_id = ident.partition(".")
    study.domains.append(g4study.Domain(
        capability=cap_id, method=method_id, where=[body],
        params=copy.deepcopy(params), why="you asked for it", pinned=True))
    study.resolve(view)
    return study


def U2(per_method=3):
    say(f"\nU2  each block-wrapped method added to bodies of the shipped files "
        f"by three doors (setpoint/limit stated alike: {GIVEN_VALUE}), run "
        f"{r3.STEPS} steps, every signal compared (up to {per_method} bodies "
        f"that run, per method)")
    files = [p for p in r1.every_file()
             if not os.path.basename(p).startswith("28_")]
    started = time.time()
    for ident, cls in wrapped().items():
        cap_id = ident.partition(".")[0]
        compared, refused, rows = 0, Counter(), []
        for path in files:
            if compared >= per_method:
                break
            probe, _spec, probe_view = opened(path)
            if probe.domain(cap_id) is not None:
                continue            # Add phenomenon would extend that one
            for body in probe_view.names():
                if compared >= per_method:
                    break
                runs = OrderedDict()
                for door, params in doors(ident).items():
                    try:
                        study = added(path, ident, body, params)
                        runs[door] = r3.ran(r3.shortened(study))
                    except Exception as error:
                        runs[door] = f"raised {type(error).__name__}: {short(error, 80)}"
                seeded = runs["seeded"]
                if isinstance(seeded, str):
                    refused[seeded[:60]] += 1
                    if len(set(map(str, runs.values()))) > 1:
                        rows.append((os.path.basename(path), body,
                                     "refusals differ",
                                     {d: short(v, 90) for d, v in runs.items()}))
                    continue
                compared += 1
                for door in ("nothing", "blank"):
                    gaps = r3.differ(seeded, runs[door])
                    if gaps:
                        rows.append((os.path.basename(path), body, door,
                                     gaps[:3]))
                    else:
                        rows.append((os.path.basename(path), body, door,
                                     "same"))
        same = sum(1 for r in rows if r[3] == "same")
        other = [r for r in rows if r[3] != "same"]
        say(f"  {ident:38s} bodies run: {compared}; door comparisons the same: "
            f"{same}; different: {len(other)}")
        for name, body, door, what in other[:4]:
            say(f"      {name} {body} [{door}]: {short(what, 230)}")
        if not compared:
            say(f"      none ran; seeded refusals seen: "
                f"{short(dict(refused.most_common(3)), 230)}")
    say(f"  ({time.time() - started:.0f} s)")


# ---------------------------------------------------------------------------
def outcome(study, spec):
    """The model step by object, then the run's last control/trip values."""
    first = r2.step(study, spec)
    if first is not None:
        kind, words, record = first
        whose = ("" if record is None else
                 f"{record.capability}.{record.method}{list(record.where)}")
        return f"step: {kind} [{whose}] {short(words, 170)}"
    got = r3.ran(r3.shortened(study))
    if isinstance(got, str):
        return f"step takes it; {got}"
    shown = {n: round(v[0], 4) for n, v in sorted(got.items())
             if "trip" in n or "control" in n}
    return f"step takes it; ran: {shown}"


def U3():
    say("\nU3  on study 27's wall (725 K at the 20th step), Add phenomenon's "
        "door, the one "
        "input varied: what the model step says (by object) and what runs")
    key_of = {"control_loop.pid": "setpoint", "control_loop.on_off": "limit",
              "trips.threshold": "limit"}
    variants = [("absent", "<absent>"), ("None", None), ("blank", ""),
                ("zero", 0.0), ("'0'", "0"), ("500", 500.0), ("700", 700.0),
                ("1000", 1000.0)]
    for ident, key in key_of.items():
        say(f"  {ident} ({key}):")
        for label, value in variants:
            params = {p.name: p.default for p in method_of(ident).params}
            if value == "<absent>":
                params.pop(key, None)
            else:
                params[key] = value
            try:
                study, spec, view = opened(r1.path_of("27_converge_plate"))
                cap_id, _, method_id = ident.partition(".")
                study.domains.append(g4study.Domain(
                    capability=cap_id, method=method_id, where=["Wall"],
                    params=params, why="you asked for it", pinned=True))
                study.resolve(view)
                say(f"    {label:7s} {outcome(study, spec)}")
            except Exception as error:
                say(f"    {label:7s} raised {type(error).__name__}: {short(error, 150)}")
    # The refusal as the compile gives it, and the object on the error.
    study, spec, view = opened(r1.path_of("27_converge_plate"))
    params = {p.name: p.default for p in method_of("control_loop.pid").params}
    study.domains.append(g4study.Domain(
        capability="control_loop", method="pid", where=["Wall"], params=params,
        why="you asked for it", pinned=True))
    study.resolve(view)
    try:
        built, _ = g4compile._domains_for(study)
        system = g4system.System("probe")
        coupled = g4domain.CoupledModel("model", spec, built)
        system.add(coupled)
        coupled.configure()
        say("  the object: no refusal")
    except Exception as error:
        say(f"  the object: {type(error).__name__}, NeedsInput="
            f"{isinstance(error, g4system.NeedsInput)}, Unfit="
            f"{isinstance(error, g4system.Unfit)}, region="
            f"{getattr(error, 'region', None)!r}, domain="
            f"{type(getattr(error, 'domain', None)).__name__}")
    plan = g4compile.compile_study(study, spec)
    say(f"  the compile: ready={plan.ready()}; problems: "
        f"{short('; '.join(plan.problems), 260)}")
    refusal = getattr(g4compile, "refusal", None)
    if refusal is not None:
        try:
            said = refusal(study, spec)
            say(f"  g4compile.refusal: {type(said).__name__} "
                f"{short(said, 200)}")
        except Exception as error:
            say(f"  g4compile.refusal raised {type(error).__name__}: {short(error, 150)}")


# ---------------------------------------------------------------------------
def U4():
    say("\nU4  every goal a person could add, one at a time: where the "
        "resolver brings a PID, what the step says; then its setpoint given "
        "(an edit, so the user's), one re-resolve, the step and the compile")
    started = time.time()
    by_quantity, first_kind, after_kind = Counter(), Counter(), Counter()
    stable, examples, placed = Counter(), [], Counter()
    total = 0
    for path in r1.every_file():
        name = os.path.basename(path)
        probe, _spec, probe_view = opened(path)
        for body in probe_view.names():
            for quantity in r1.producible(probe, probe_view, body):
                total += 1
                study, spec, view = opened(path)
                goal(study, quantity, body)
                study.resolve(view)
                pid = next((d for d in study.domains
                            if (d.capability, d.method) == ("control_loop", "pid")
                            and not d.kept()), None)
                if pid is None:
                    continue
                by_quantity[quantity] += 1
                first = r2.step(study, spec)
                first_said = r2.said(first)     # before anything is edited
                if first is None:
                    first_kind["the step takes it"] += 1
                else:
                    kind, words, record = first
                    mine = record is pid
                    first_kind[(kind, "the PID" if mine else
                                f"{record.capability}.{record.method}"
                                if record is not None else "no record",
                                "names setpoint" if "setpoint" in words else
                                short(words, 50))] += 1
                    if mine:
                        # Which body the question names, against the goal's.
                        named = words.split(" in ", 1)[1].split(":", 1)[0] \
                            if " in " in words else "?"
                        placed[("PID where " + (str(list(pid.where))
                                                if pid.where else "[] (every body)"),
                                "names the goal's body" if named == body
                                else "names another body")] += 1
                # The setpoint given, as the method dialog gives it.
                pid.params["setpoint"] = 400.0
                pid.pinned = True
                study.resolve(view)
                before = [(d.capability, d.method, tuple(d.where),
                           json.dumps(d.params, sort_keys=True, default=str))
                          for d in study.domains]
                then = r2.step(study, spec)
                if then is None:
                    plan = g4compile.compile_study(study, spec)
                    key = ("the step takes it",
                           "ready" if plan.ready() else
                           "wired, not on this machine" if plan.wired() else
                           "refused: " + short("; ".join(plan.problems), 60))
                else:
                    key = (then[0], short(then[1], 70))
                after_kind[key] += 1
                if len(examples) < 3:
                    examples.append((name, quantity, body, first_said, key))
                study.resolve(view)
                again = [(d.capability, d.method, tuple(d.where),
                          json.dumps(d.params, sort_keys=True, default=str))
                         for d in study.domains]
                stable["resolve twice = once" if again == before
                       else "a second resolve moved it"] += 1
    say(f"  {total} goals; the resolver brings a PID in "
        f"{sum(by_quantity.values())}, by quantity: {dict(by_quantity)} "
        f"({time.time() - started:.0f} s)")
    say("  the step before the setpoint is given:")
    for key, count in first_kind.most_common():
        say(f"    {count:4d}  {key}")
    say("  where the resolver puts its PID, and which body the question names:")
    for key, count in placed.most_common():
        say(f"    {count:4d}  {key}")
    say("  given (400, pinned), resolved again, then the step / the compile:")
    for key, count in after_kind.most_common():
        say(f"    {count:4d}  {key}")
    say(f"  and a second resolve after that: {dict(stable)}")
    for example in examples:
        say(f"    e.g. {example[0]} {example[1]}@{example[2]}: {example[3]}")


# ---------------------------------------------------------------------------
def U5():
    say("\nU5  study_snapshot.compare, made-up snapshots")
    import study_snapshot
    base = {"finals": {"a": 1.0, "b": 2.0}, "fields": {"f": [1.0, 2.0]},
            "samples": 10, "steps": 5, "rejected": 0}

    def with_(change):
        taken = copy.deepcopy(base)
        change(taken)
        return taken

    cases = OrderedDict([
        ("identical", base),
        ("a signal lost", with_(lambda t: t["finals"].pop("b"))),
        ("a signal new", with_(lambda t: t["finals"].update(c=3.0))),
        ("a field lost", with_(lambda t: t["fields"].pop("f"))),
        ("a field new", with_(lambda t: t["fields"].update(g=[0.0]))),
        ("a signal NaN in 3 of 10", with_(lambda t: t.update(
            nonfinite={"b": [3, 10]}))),
    ])
    for label, after in cases.items():
        lines = study_snapshot.compare({"s.json": base}, {"s.json": after})
        say(f"  {label:26s} {lines[0][:12]}  {short(' | '.join(lines[1:]), 120)}")
    failed = {"error": "RuntimeError: nothing to run it with"}
    lines = study_snapshot.compare({"s.json": failed, "t.json": base},
                                   {"s.json": failed, "t.json": base})
    say(f"  {'failed alike in both':26s} {lines[0][:12]}  "
        f"{short(' | '.join(lines[1:]) or '(no line names it)', 120)}")
    lines = study_snapshot.compare({"s.json": base}, {})
    say(f"  {'gone from the second':26s} {lines[0][:12]}  {short(' | '.join(lines[1:]), 120)}")


# ---------------------------------------------------------------------------
def U6():
    say("\nU6  a PID added by Add phenomenon to study 27's wall, saved and "
        "reopened")
    work = tempfile.mkdtemp(prefix="repro_stage6b_review4_")
    study, spec, view = opened(r1.path_of("27_converge_plate"))
    params = {p.name: p.default for p in method_of("control_loop.pid").params}
    study.domains.append(g4study.Domain(
        capability="control_loop", method="pid", where=["Wall"], params=params,
        why="you asked for it", pinned=True))
    study.resolve(view)
    path = os.path.join(work, "pid.json")
    study.save(path, spec)
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    held = [d.get("params", {}) for d in data.get("domains", [])
            if d.get("capability") == "control_loop"]
    say(f"  the file holds: {short(held, 200)}")
    again, spec2, view2 = opened(path)
    say(f"  reopened, as it stands: {outcome(again, spec2)}")
    first = [(d.capability, d.method, tuple(d.where),
              json.dumps(d.params, sort_keys=True, default=str))
             for d in again.domains]
    again.resolve(view2)
    second = [(d.capability, d.method, tuple(d.where),
               json.dumps(d.params, sort_keys=True, default=str))
              for d in again.domains]
    say(f"  resolved once more: {'the same' if first == second else 'moved'}")
    # A file saved before this commit: the door wrote 0.0.
    for entry in data.get("domains", []):
        if entry.get("capability") == "control_loop":
            entry.setdefault("params", {})["setpoint"] = 0.0
    old = os.path.join(work, "pid_before.json")
    with open(old, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    before, spec3, _view3 = opened(old)
    say(f"  a file saved before it (setpoint 0.0 written): "
        f"{outcome(before, spec3)}")


def U7():
    say("\nU7  the withheld-margin note")
    for name, quantity, body in (("07_solid_state", None, None),
                                 ("07_solid_state", "stress_vm", "Electrolyte"),
                                 ("27_converge_plate", None, None)):
        study, spec, view = opened(r1.path_of(name))
        if quantity:
            goal(study, quantity, body)
            study.resolve(view)
        try:
            plan = g4compile.compile_study(study, spec)
            notes = [n for n in plan.notes if "yield margin" in n.lower()]
            say(f"  {name}{' +' + quantity + '@' + body if quantity else ''}: "
                f"{len(notes)} note(s): {short(notes, 200)}")
        except Exception as error:
            say(f"  {name}: raised {type(error).__name__}: {short(error, 120)}")


PROBES = OrderedDict([("U1", U1), ("U2", U2), ("U3", U3), ("U4", U4),
                      ("U5", U5), ("U6", U6), ("U7", U7)])


def main(argv):
    say(f"repro_stage6b_review4 on {ROOT}")
    for name in [a for a in argv if a in PROBES] or list(PROBES):
        try:
            PROBES[name]()
        except Exception:
            say(f"  {name} stopped:\n" + traceback.format_exc())


if __name__ == "__main__":
    main(sys.argv[1:])
