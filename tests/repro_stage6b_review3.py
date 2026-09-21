"""
repro_stage6b_review3.py - probes for stage 6b, milestone M1b, round 1
(commits d36f2a3, ff9a0fd, 2149458; parent b7cc4f6). Prints what the code
does; a refusal is an outcome; nothing asserts. No solver, no display.

    python tests/repro_stage6b_review3.py            every probe
    python tests/repro_stage6b_review3.py S1         only that
    python tests/repro_stage6b_review3.py S1 --json=<file>

S1 is M1b's claim measured by what the code does rather than by what its
source says: every method the resolver adopts somewhere in the shipped files,
run twice from the same study - once as every door makes it (the catalogue's
defaults written in), once stated with no numbers - and every signal
compared. It runs on the parent too, which has the defects M1b mends. Runs
are cut to 20 steps of each study's own dt, alike for both (about 7 minutes).
S2 is round 2's Q1 with the re-resolve the app makes after an edit; S3 round
2's Q3; S4 the doors of the block-wrapped methods, read where BlockDomain
reads them, and how often the resolver adopts a PID; S5 a trip, a PID and an
on-off switch as Add phenomenon makes them. Findings:
problems_stage6b_review3.md (T1, T2).
"""

import json
import math
import os
import sys
import time
import traceback
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4catalog            # noqa: E402
import g4compile            # noqa: E402
import g4study              # noqa: E402
import repro_stage6b as r1  # noqa: E402

say, short, opened, goal = r1.say, r1.short, r1.opened, r1.goal
STEPS = 20


def shortened(study):
    schedule = dict(study.schedule or {})
    start = float(schedule.get("t_start", 0.0) or 0.0)
    dt = float(schedule.get("dt", 60.0) or 60.0)
    schedule["t_end"] = start + STEPS * dt
    schedule["phases"] = []
    study.schedule = schedule
    return study


def ran(study):
    """{signal: (last, sum of |values|)} of a short run, or the refusal."""
    try:
        plan = g4compile.compile_study(study, study.spec())
    except Exception as error:
        return f"compile raised {type(error).__name__}: {short(error, 120)}"
    if not plan.ready():
        return "not ready: " + short("; ".join(plan.problems + plan.unavailable), 120)
    try:
        result = plan.run()
    except Exception as error:
        return f"run raised {type(error).__name__}: {short(error, 120)}"
    out = {}
    for name in result.names:
        series = [v for v in result.data.get(name, [])
                  if isinstance(v, (int, float))]
        if series:
            out[name] = (series[-1], math.fsum(abs(v) for v in series
                                               if math.isfinite(v)))
    return out


def differ(a, b):
    """The signals that differ, largest relative difference first."""
    if isinstance(a, str) or isinstance(b, str):
        return [("the compile or run", a if isinstance(a, str) else "ran",
                 b if isinstance(b, str) else "ran")] if a != b else []
    rows = []
    for name in sorted(set(a) | set(b)):
        if name not in a or name not in b:
            rows.append((name, "absent" if name not in a else a[name][0],
                         "absent" if name not in b else b[name][0]))
            continue
        (la, sa), (lb, sb) = a[name], b[name]
        both_nan = isinstance(la, float) and isinstance(lb, float) and \
            math.isnan(la) and math.isnan(lb)
        if both_nan:
            continue
        scale = max(abs(la), abs(lb), abs(sa), abs(sb), 1e-300)
        gap = max(abs(la - lb), abs(sa - sb)) / scale
        if not (gap <= 1e-9):
            rows.append((name, la, lb))
    return rows


def candidates():
    """{cap.method: (path, quantity, body)} - the first goal in the corpus
    whose resolve adopts that method, in the corpus's own order."""
    found = OrderedDict()
    for path in r1.every_file():
        probe, _spec, probe_view = opened(path)
        kept = {(d.capability, d.method) for d in probe.domains}
        for body in probe_view.names():
            for quantity in r1.producible(probe, probe_view, body):
                study, spec, view = opened(path)
                goal(study, quantity, body)
                study.resolve(view)
                for domain in study.domains:
                    key = f"{domain.capability}.{domain.method}"
                    if (domain.kept() or (domain.capability, domain.method)
                            in kept):
                        continue
                    found.setdefault(key, []).append((path, quantity, body))
    return found


def S1(out_path=None):
    say(f"\nS1  every method the resolver adopts in the shipped files: the "
        f"same study run {STEPS} steps as every door makes it (the "
        f"catalogue's defaults written in) and stated with no numbers; every "
        f"signal compared")
    started = time.time()
    found = candidates()
    say(f"  {len(found)} methods adopted somewhere ({time.time() - started:.0f} s)")
    rows = {}
    for key, goals in found.items():
        capability, method = key.split(".", 1)
        verdict = None
        for path, quantity, body in goals[:6]:
            study, spec, view = opened(path)
            goal(study, quantity, body)
            study.resolve(view)
            target = next((d for d in study.domains
                           if (d.capability, d.method) == (capability, method)
                           and not d.kept()), None)
            if target is None:
                continue
            seeded_params = dict(target.params)
            shortened(study)
            seeded = ran(study)
            if isinstance(seeded, str) and seeded.startswith("not ready"):
                verdict = verdict or ("not run here", path, quantity, body,
                                      seeded, None, seeded_params)
                continue
            target.params = {}
            nothing = ran(study)
            verdict = ("compared", path, quantity, body, seeded, nothing,
                       seeded_params)
            break
        if verdict is None:
            rows[key] = {"state": "no goal kept it"}
            continue
        state, path, quantity, body, seeded, nothing, params = verdict
        where = f"{os.path.basename(path)} {quantity}@{body}"
        if state != "compared":
            rows[key] = {"state": "not run here", "where": where,
                         "why": seeded}
            continue
        gaps = differ(seeded, nothing)
        rows[key] = {"state": "differ" if gaps else "same", "where": where,
                     "params": {k: v for k, v in params.items()},
                     "gaps": [(n, str(a), str(b)) for n, a, b in gaps[:6]],
                     "count": len(gaps)}
    same = [k for k, r in rows.items() if r["state"] == "same"]
    differs = [k for k, r in rows.items() if r["state"] == "differ"]
    unrun = [k for k, r in rows.items() if r["state"] not in ("same", "differ")]
    say(f"  same by both doors: {len(same)}; different: {len(differs)}; "
        f"not compared here: {len(unrun)} ({time.time() - started:.0f} s)")
    for key in differs:
        row = rows[key]
        say(f"  DIFFER  {key}  ({row['where']}; {row['count']} signals)")
        say(f"      seeded: {short(row['params'], 200)}")
        for name, a, b in row["gaps"][:4]:
            say(f"      {name}: seeded {short(a, 40)}  stated-with-nothing {short(b, 40)}")
    for key in unrun:
        say(f"  not compared: {key} - {short(rows[key].get('why', rows[key]['state']), 110)}")
    say(f"  same: {', '.join(same)}")
    if out_path:
        with open(out_path, "w", encoding="utf-8") as handle:
            json.dump(rows, handle, indent=1, sort_keys=True, default=str)
        say(f"  written to {out_path}")


def S2():
    say("\nS2  round 2's Q1 as the app does it: every input the model step "
        "asks of the resolver's own choice, over every goal a person could "
        "add; the input given as a person gives it (an edit, so theirs), then "
        "the one re-resolve the app makes after an edit, then the step")
    import repro_stage6b_review2 as r2
    counted = {}
    shown = {}
    contact = {"passes the step after the resolve": 0, "asks an input": 0,
               "other": 0}
    started = time.time()
    for path in r1.every_file():
        name = os.path.basename(path)
        probe, _spec, probe_view = opened(path)
        for body in probe_view.names():
            for quantity in r1.producible(probe, probe_view, body):
                study, spec, view = opened(path)
                goal(study, quantity, body)
                study.resolve(view)
                first = r2.step(study, spec)
                if quantity == "contact_pressure":
                    kind = ("passes the step after the resolve" if first is None
                            else "asks an input" if first[0] == "NeedsInput"
                            else "other")
                    contact[kind] += 1
                if (first is None or first[0] != "NeedsInput"
                        or first[2] is None or first[2].kept()):
                    continue
                before = r2.said(first)
                given = r2.give(study, view, body, first[1])
                if given is None:
                    key = ("input not given by this probe", "")
                    counted[key] = counted.get(key, 0) + 1
                    continue
                study.resolve(view)
                then = r2.step(study, spec)
                what = given.split(" (")[0]
                key = (what, then[0] if then else "takes it")
                counted[key] = counted.get(key, 0) + 1
                if shown.get(key, 0) < 2:
                    shown[key] = shown.get(key, 0) + 1
                    say(f"  {name} {quantity}@{body}:")
                    say(f"      first: {before}")
                    say(f"      {given}, resolved: {r2.said(then)}")
    say(f"  contact_pressure goals after their resolve: {contact}")
    say(f"  {time.time() - started:.0f} s; (the input given, what the step "
        f"says after the re-resolve): count")
    for (what, outcome), count in sorted(counted.items(), key=lambda kv: -kv[1]):
        say(f"    {count:5d}  {what} -> {outcome}")


def S3():
    say("\nS3  round 2's Q3 and a criterion: a goal on yield_margin where the "
        "material has no yield strength, and the same body's stress with a "
        "yield margin nobody asked for")
    for quantity in ("yield_margin", "stress_vm"):
        study, spec, view = opened(r1.path_of("07_solid_state"))
        goal(study, quantity, "Electrolyte")
        study.resolve(view)
        say(f"  07 {quantity}@Electrolyte: {r1.compiled(study, spec)}")
        got = ran(shortened(study))
        if isinstance(got, str):
            say(f"      run: {got}")
            continue
        margin = {n: v[0] for n, v in got.items()
                  if "yield_margin" in n or ("stress_vm" in n
                                             and "Electrolyte" in n)}
        say(f"      after {STEPS} steps: {margin}")


def S4():
    say("\nS4  the methods a block domain wraps: the catalogue's default for "
        "each parameter against what the domain uses when the key is absent "
        "- the block's own Param default for what `_block_params` passes on, "
        "0.0 for a `PARAM_INPUTS` constant (`BlockDomain._inputs`), and a "
        "quantity literally named '$watch' for `watch`. `seeded_defaults.scan` "
        "reads the domain classes' source; these reads are in BlockDomain")
    import g4blocks     # noqa: F401  (registers the blocks)
    import g4domain
    import g4system
    g4catalog._ensure_registered()
    found = 0
    for ident, cls in sorted(g4domain.DOMAINS.items()):
        if not (isinstance(cls, type) and issubclass(cls, g4domain.BlockDomain)):
            continue
        if issubclass(cls, getattr(g4domain, "MaterialBlockDomain", ())):
            continue                # fills its block from the body first
        cap_id, _, method_id = ident.partition(".")
        cap = g4catalog.capability(cap_id)
        method = cap.method(method_id) if cap else None
        if method is None or not method.ready():
            continue
        block = g4system._REGISTRY.get(getattr(cls, "BLOCK", None))
        own = {p.name: p.default for p in getattr(block, "PARAMS", ())}
        feeds = set(getattr(cls, "PARAM_INPUTS", {}).values())
        for p in method.params:
            if p.name == "watch":
                absent = "no quantity ('$watch')"
            elif p.name in feeds:
                absent = 0.0
            elif p.name in own:
                absent = own[p.name]
            else:
                continue
            if absent != p.default:
                found += 1
                say(f"  {ident:34s} {p.name:20s} every door: {p.default!r:12}"
                    f" stated with nothing: {short(repr(absent), 60)}")
    say(f"  {found} parameters where the two doors differ")
    say("  and how often the resolver adopts a PID, over every goal a person "
        "could add (with its seeded setpoint and what it watches):")
    count, example = 0, None
    for path in r1.every_file():
        probe, _spec, probe_view = opened(path)
        for body in probe_view.names():
            for quantity in r1.producible(probe, probe_view, body):
                study, spec, view = opened(path)
                goal(study, quantity, body)
                study.resolve(view)
                pid = next((d for d in study.domains
                            if (d.capability, d.method) ==
                            ("control_loop", "pid") and not d.kept()), None)
                if pid is not None:
                    count += 1
                    example = example or (os.path.basename(path), quantity,
                                          body, pid.params.get("watch"),
                                          pid.params.get("setpoint"))
    say(f"    {count} goals; e.g. {example}")


def S5():
    say("\nS5  a trip, a PID and an on-off switch added to study 27's wall "
        "(636 K) the way Add phenomenon adds them - every catalogue default "
        "written in, pinned - and run 20 steps")
    import g4study as study_module
    g4catalog._ensure_registered()
    for cap_id, method_id in (("trips", "threshold"), ("control_loop", "pid"),
                              ("control_loop", "on_off")):
        study, spec, view = opened(r1.path_of("27_converge_plate"))
        method = g4catalog.capability(cap_id).method(method_id)
        params = {p.name: p.default for p in method.params}
        study.domains.append(study_module.Domain(
            capability=cap_id, method=method_id, where=["Wall"],
            params=params, why="you asked for it", pinned=True))
        study.resolve(view)
        got = ran(shortened(study))
        say(f"  {cap_id}.{method_id} seeded {params}")
        if isinstance(got, str):
            say(f"      {got}")
            continue
        for name, (last, _total) in sorted(got.items()):
            if "trip" in name or "control" in name:
                say(f"      {name}: {last:.6g}")


PROBES = {"S1": S1, "S2": S2, "S3": S3, "S4": S4, "S5": S5}


def main(argv):
    say(f"repro_stage6b_review3 on {ROOT}")
    out = next((a.split("=", 1)[1] for a in argv if a.startswith("--json=")),
               None)
    for name in [a for a in argv if a in PROBES] or list(PROBES):
        try:
            PROBES[name](out) if name == "S1" else PROBES[name]()
        except Exception:
            say(f"  {name} stopped:\n" + traceback.format_exc())


if __name__ == "__main__":
    main(sys.argv[1:])
