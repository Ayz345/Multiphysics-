"""
Probes for the review of stage 5d, milestone 3 (f7414b3, 315fe74, c421df6):
the save fixed point in g4molecule.Mixture, and the two pieces of state the
second review's resolution added - Domain.extended and Study._file_asked.

Each probe prints what the code does and keeps running when something
refuses. Nothing asserts. No solver is needed.

    python tests/repro_stage5d_review3.py            every probe
    python tests/repro_stage5d_review3.py R1 R3      only those
    python tests/repro_stage5d_review3.py --mixtures out.json
        every mixture of every file as it is held after reading, with repr,
        to compare between two trees (what is computed with must not move)
"""

import json
import os
import sys
import tempfile
import traceback
from types import SimpleNamespace
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for folder in (ROOT, os.path.join(ROOT, "tests")):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import g4study                      # noqa: E402

FILES = []


def say(*parts):
    print(*parts, flush=True)


def base(path):
    return os.path.basename(path)


def mixtures_of(spec):
    out = {}
    if spec is None:
        return out
    for name, region in (getattr(spec, "regions", {}) or {}).items():
        mixture = getattr(region, "mixture", None)
        if mixture is not None and hasattr(mixture, "components"):
            out[name] = mixture
    return out


def dump_mixtures(target):
    out = {}
    for path in FILES:
        try:
            spec = g4study.Study.load(path).spec()
            out[base(path)] = {name: [[m.name, repr(x)] for m, x in mix.components]
                               for name, mix in mixtures_of(spec).items()}
        except Exception as error:
            out[base(path)] = {"error": f"{type(error).__name__}: {error}"}
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(out, handle, indent=1, sort_keys=True)
    say(f"wrote {sum(len(v) for v in out.values())} mixtures of {len(out)} files to {target}")


def lazy():
    import reopen_sweep as sweep
    import g4interview
    return sweep, g4interview


def resolve(flow, g4interview):
    errors = []
    with patch.object(g4interview.messagebox, "showerror",
                      lambda title, text, **k: errors.append(text)):
        flow._resolve()
    return errors


def add_goal(flow, g4interview, quantity, where):
    goal = g4study.Goal(ask=f"{quantity} in {where}", quantity=quantity, where=[where])
    with patch.object(g4interview, "GoalDialog",
                      lambda *a, **k: SimpleNamespace(result=goal)):
        flow._add_goal()
    resolve(flow, g4interview)
    return flow.study.goals[-1]


def remove_goal(flow, g4interview, goal):
    flow._selected_goal = lambda: goal
    flow._remove_goal()
    resolve(flow, g4interview)


# ---------------------------------------------------------------------------
# R1  A mixture the user edits after opening
# ---------------------------------------------------------------------------
def r1_mixture_edits():
    say("R1  Mixture: what a save writes once the composition is changed")
    import g4molecule
    shown = 0
    for path in FILES:
        try:
            study = g4study.Study.load(path)
            spec = study.spec()
            for name, mixture in mixtures_of(spec).items():
                if len(mixture.components) < 2:
                    continue
                read = mixture.to_dict()["components"]
                held = [[m.name, x] for m, x in mixture.components]
                # a) swap two fractions in place: same sum, other composition
                (m0, x0), (m1, x1) = mixture.components[0], mixture.components[1]
                if x0 == x1:
                    continue
                mixture.components[0], mixture.components[1] = (m0, x1), (m1, x0)
                swapped = mixture.to_dict()["components"]
                wrote_new = swapped[0][1] == x1 and swapped[1][1] == x0
                # b) a copy made through the dict keeps both
                again = g4molecule.Mixture.from_dict(mixture.to_dict())
                round_trip = [[m.name, x] for m, x in again.components] == \
                    [[m.name, x] for m, x in mixture.components]
                say(f"  {base(path):24s} {name:12s} as read == held: {read == held};"
                    f" after swapping two fractions the save writes the new ones: {wrote_new};"
                    f" and reads back as held: {round_trip}")
                shown += 1
                break
            if shown >= 6:
                break
        except Exception as error:
            say(f"  {base(path):24s} raised {type(error).__name__}: {error}")


# ---------------------------------------------------------------------------
# R2  Domain.extended against the user's own choice of bodies
# ---------------------------------------------------------------------------
def r2_extended_then_chosen():
    """A goal extends a stated domain to a body (Domain.extended). The user
    then sets that domain's bodies by hand, the extended one among them -
    'Add a phenomenon' on a capability already there replaces `where`. The
    goal is then removed. Is the body the user chose still there?"""
    sweep, g4interview = lazy()
    say("\nR2  a goal extends a stated domain; the user then names those bodies; the goal goes")
    for prefix, quantity, where in (("01_", "stress_vm", "Core"), ("10_", "stress_vm", "Coating")):
        path = next((p for p in FILES if base(p).startswith(prefix)), None)
        if path is None:
            continue
        try:
            flow = sweep.opened(path)
            resolve(flow, g4interview)
            goal = add_goal(flow, g4interview, quantity, where)
            target = next((d for d in flow.study.domains if where in d.extended), None)
            if target is None:
                say(f"  {base(path)}: the goal extended nothing: "
                    f"{[(d.capability, d.where, d.extended) for d in flow.study.domains if where in d.where]}")
                continue
            chosen = list(target.where)
            say(f"  {base(path)}: {target.capability} stated {list(target.stated[1])}, "
                f"extended to {chosen} (extended={target.extended})")
            cap = target.cap()
            with patch.object(g4interview, "PhenomenonDialog",
                              lambda *a, **k: SimpleNamespace(result=(cap, list(chosen)))), \
                    patch.object(g4interview.messagebox, "showerror", lambda *a, **k: None):
                flow._add_phenomenon()
            say(f"      the user names {chosen} in the dialog -> where {target.where}, "
                f"pinned {target.pinned}, extended {target.extended}")
            remove_goal(flow, g4interview, goal)
            now = next(d for d in flow.study.domains if d.capability == target.capability)
            said = [n for n in flow.study.notes if n.startswith(now.label())]
            say(f"      the goal removed -> where {now.where}   "
                f"({'the chosen body is GONE' if where not in now.where else 'kept'}); "
                f"notes naming it: {len(said)}")
        except Exception as error:
            say(f"  {base(path)}: raised {type(error).__name__}: {error}")
            traceback.print_exc()


# ---------------------------------------------------------------------------
# R3  The session after a save, against the file it wrote
# ---------------------------------------------------------------------------
def r3_session_after_save():
    """Domain.extended and Open.stated are memory only. After a save the file
    states the extension and holds the session's questions; the session that
    wrote it does not know that. Same edit next, in both: same study?"""
    sweep, g4interview = lazy()
    say("\nR3  one more edit after a save: the session that saved, against the file reopened")

    def physics(study):
        return sorted((d.capability, d.method, tuple(d.where)) for d in study.domains)

    # a) an extension saved, then the goal removed
    for prefix, quantity, where in (("01_", "stress_vm", "Core"), ("10_", "stress_vm", "Coating")):
        path = next((p for p in FILES if base(p).startswith(prefix)), None)
        if path is None:
            continue
        try:
            flow = sweep.opened(path)
            resolve(flow, g4interview)
            goal = add_goal(flow, g4interview, quantity, where)
            target = os.path.join(tempfile.mkdtemp(), base(path))
            flow.study.save(target, flow.spec())
            back = sweep.opened(target)
            resolve(back, g4interview)
            theirs = next(g for g in back.study.goals if g.quantity == quantity and where in g.where)
            remove_goal(flow, g4interview, goal)
            remove_goal(back, g4interview, theirs)
            a, b = physics(flow.study), physics(back.study)
            say(f"  {base(path):22s} +goal, save, -goal: session == reopened file: {a == b}")
            for item in sorted(set(a) ^ set(b))[:3]:
                say(f"      {'session ' if item in a else 'reopened'} has {item}")
        except Exception as error:
            say(f"  {base(path)}: raised {type(error).__name__}: {error}")

    # b) a method changed, saved, and changed back
    import repro_stage5d_review2 as q
    for prefix in ("19_", "05_", "02_"):
        path = next((p for p in FILES if base(p).startswith(prefix)), None)
        if path is None:
            continue
        try:
            flow = sweep.opened(path)
            resolve(flow, g4interview)
            index = next(i for i, d in enumerate(flow.study.domains) if d.capability == "heat")
            first = flow.study.domains[index].method
            other = "stack_1d" if first == "lumped" else "lumped"
            q.change_method(flow, index, other)
            target = os.path.join(tempfile.mkdtemp(), base(path))
            flow.study.save(target, flow.spec())
            back = sweep.opened(target)
            resolve(back, g4interview)
            for each in (flow, back):
                i = next(i for i, d in enumerate(each.study.domains) if d.capability == "heat")
                q.change_method(each, i, first)
                resolve(each, g4interview)
            a, b = physics(flow.study), physics(back.study)
            say(f"  {base(path):22s} method changed, save, changed back: session == reopened file: {a == b}")
            for item in sorted(set(a) ^ set(b))[:3]:
                say(f"      {'session ' if item in a else 'reopened'} has {item}")
        except Exception as error:
            say(f"  {base(path)}: raised {type(error).__name__}: {error}")


def main(argv):
    studies = os.path.join(ROOT, "studies")
    engines = os.path.join(ROOT, "examples", "engines")
    FILES[:] = ([os.path.join(studies, n) for n in sorted(os.listdir(studies)) if n.endswith(".json")]
                + [os.path.join(engines, n) for n in sorted(os.listdir(engines))
                   if "study" in n and n.endswith(".json")])
    if "--mixtures" in argv:
        dump_mixtures(argv[argv.index("--mixtures") + 1])
        return 0
    probes = {"R1": r1_mixture_edits, "R2": r2_extended_then_chosen, "R3": r3_session_after_save}
    for key, probe in probes.items():
        if argv and key not in argv:
            continue
        try:
            probe()
        except Exception as error:          # a probe keeps the others running
            say(f"{key} stopped: {type(error).__name__}: {error}")
            traceback.print_exc()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
