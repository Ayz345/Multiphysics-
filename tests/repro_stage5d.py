"""
Probes for the review of stage 5d, milestone 1 (commit 9c052d5):
tests/reopen_sweep.py as an instrument. Can a column read `same` when it
should not, and can it read `different` when the rule was kept?

Each probe prints what the sweep says and keeps running when something
refuses. Nothing here asserts. No solver is needed.

    python tests/repro_stage5d.py            every probe
    python tests/repro_stage5d.py P1 P4      only those
"""

import json
import os
import subprocess
import sys
import traceback
from types import SimpleNamespace
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for folder in (ROOT, os.path.join(ROOT, "tests")):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import reopen_sweep as sweep        # noqa: E402  (chdirs to ROOT)
import g4study                      # noqa: E402
import g4interview                  # noqa: E402

STUDY = lambda name: os.path.join(ROOT, "studies", name)
EXAMPLE = lambda name: os.path.join(ROOT, "examples", "engines", name)


def say(*parts):
    print(*parts, flush=True)


# ---------------------------------------------------------------------------
# P1  The plan fingerprint: what can change in a study and still read `same`
# ---------------------------------------------------------------------------
def p1_fingerprint():
    """Open a file, change one stated thing by hand, compile, and ask the
    sweep's own outcome() whether the plan is the saved file's."""
    def case(path, what, change):
        try:
            study = g4study.Study.load(path)
            reference = sweep.compiled(study, study.spec())
            flow = sweep.opened(path)
            said = change(flow.study)
            got = sweep.compiled(flow.study, flow.spec())
            state, why = sweep.outcome(reference, got)
            say(f"  {os.path.basename(path):28s} {what:34s} {said:44s} -> {state} {sweep.short(why)}")
        except Exception as error:
            say(f"  {os.path.basename(path):28s} {what:34s} raised {type(error).__name__}: {error}")

    def engine_param(study):
        for use in study.engine_uses:
            for key in sorted(use.params):
                value = use.params[key]
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    use.params[key] = value * 3 + 1
                    return f"{use.engine}.{key}: {value} -> {use.params[key]}"
        return "no numeric engine parameter"

    def engine_params_all(study):
        for use in study.engine_uses:
            if use.params:
                n = len(use.params)
                use.params = {}
                return f"{use.engine}: all {n} stated params dropped"
        return "no engine parameters"

    def load_value(study):
        for load in study.loads:
            data = load.to_dict()
            for key, value in data.items():
                if key in ("value", "amount", "level") and isinstance(value, (int, float)):
                    setattr(load, key, value * 10 + 1)
                    return f"load {load.id}.{key}: {value} -> {getattr(load, key)}"
            for key, value in (getattr(load, "params", None) or {}).items():
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    load.params[key] = value * 10 + 1
                    return f"load {load.id}.{key}: {value} -> {load.params[key]}"
        return "no numeric load value found"

    def load_dropped(study):
        if study.loads:
            gone = study.loads.pop()
            return f"load {gone.id} removed"
        return "no loads"

    def have_value(study):
        for have in getattr(study, "have", []):
            for key, value in vars(have).items():
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    setattr(have, key, value * 10 + 1)
                    return f"stated input {getattr(have, 'quantity', '?')}.{key}: {value} -> {getattr(have, key)}"
        return "no numeric stated input"

    def schedule(study):
        sched = study.schedule
        for key, value in (sched.items() if isinstance(sched, dict) else vars(sched).items()):
            if isinstance(value, (int, float)) and not isinstance(value, bool) and value:
                if isinstance(sched, dict):
                    sched[key] = value / 7
                else:
                    setattr(sched, key, value / 7)
                return f"schedule.{key}: {value} -> {value / 7:.4g}"
        return "no numeric schedule entry"

    def domain_param(study):
        for domain in study.domains:
            for key in sorted(domain.params):
                value = domain.params[key]
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    domain.params[key] = value * 3 + 1
                    return f"{domain.capability}.{key}: {value} -> {domain.params[key]}"
        return "no numeric domain parameter"

    def goal_dropped(study):
        if study.goals:
            gone = study.goals.pop()
            return f"goal {gone.quantity}@{gone.where} removed"
        return "no goals"

    say("P1  one stated thing changed by hand after open; does the plan still read `same`?")
    for path in (EXAMPLE("pellet_study.json"), STUDY("28_coupled_pin.json")):
        if os.path.exists(path):
            case(path, "an engine's stated number", engine_param)
            case(path, "every number stated for an engine", engine_params_all)
    for name in ("19_satellite.json", "04_rad_hard.json", "05_dry_cask.json"):
        path = STUDY(name)
        if not os.path.exists(path):
            continue
        case(path, "a domain's stated number (control)", domain_param)
        case(path, "a load's value", load_value)
        case(path, "a load removed", load_dropped)
        case(path, "a stated input's value", have_value)
        case(path, "the schedule", schedule)
        case(path, "a goal removed", goal_dropped)


# ---------------------------------------------------------------------------
# P2  +goal: a hold that swallows the goal, recorded as an answered question
# ---------------------------------------------------------------------------
def p2_swallowed_by_answered_open():
    """problems_stage5d_start F2, serialized variant: what a file left unfed is
    held as Open(answer='none'). If that hold swallows a goal the user adds,
    the study has the goal, no owner, and an *answered* question on the
    quantity. Does +goal say `same`?"""
    real = g4study.Study.resolve

    def resolve(self, view):
        result = real(self, view)
        goal = self.goals[-1] if self.goals else None
        if goal is not None and goal.ask.endswith(tuple(goal.where or ["\0"])):
            where = goal.where[0]
            self.domains = [d for d in self.domains if d.pinned]
            self.open = [o for o in self.open if o.quantity != goal.quantity]
            self.open.append(g4study.Open(
                question=f"{goal.quantity} in {where}: left as the file had it",
                quantity=goal.quantity, where=where, blocking=False,
                why="held - the file left it unfed", answer="none"))
        return result

    say("\nP2  +goal under a hold that swallows it and leaves an ANSWERED question behind")
    say("    (files whose +goal is `same` with the resolver as it is; the first six)")
    shown = 0
    for path in ALL_FILES:
        base = os.path.basename(path)
        try:
            clean = sweep.edit_add_goal(path, base)
            if clean[0] != "same":
                continue
            with patch.object(g4study.Study, "resolve", resolve):
                broken = sweep.edit_add_goal(path, base)
            say(f"  {base:26s} unbroken: {clean[0]} [{clean[1].split(';')[0]}]"
                f"   swallowed: {broken[0]} [{broken[1].split(';')[0]}]")
            shown += 1
            if shown >= 6:
                break
        except Exception as error:
            say(f"  {base:26s} raised {type(error).__name__}: {error}")


# ---------------------------------------------------------------------------
# P3  method and +phen: how many resolves, and whose notes are read
# ---------------------------------------------------------------------------
def p3_which_notes():
    """The handlers _change_method and _add_phenomenon resolve by themselves;
    after_edit() resolves again. Study.resolve starts its notes afresh. So the
    notes untouched() reads are the second resolve's. Print both."""
    real = g4study.Study.resolve
    say("\nP3  resolves per edit, and the notes of each")
    for column, base in (("method", "09_"), ("+phen", "08_"), ("+goal", "09_"), ("-goal", "09_"),
                         ("method", "19_"), ("+phen", "19_")):
        names = [p for p in sorted(os.listdir(os.path.join(ROOT, "studies"))) if p.startswith(base)]
        if not names:
            continue
        seen = []

        def resolve(self, view):
            result = real(self, view)
            seen.append(list(self.notes))
            return result
        try:
            with patch.object(g4study.Study, "resolve", resolve):
                got = sweep.EDIT[column](STUDY(names[0]), names[0])
            say(f"  {names[0]:22s} {column:7s} resolves: {len(seen)}  -> {got[0]}")
            for index, notes in enumerate(seen, 1):
                went = [n for n in notes if "went" in n or "dropped" in n or "no longer" in n or "removed" in n]
                say(f"      resolve {index}: {len(notes)} note(s); naming something gone: {len(went)}")
                for note in went[:3]:
                    say(f"        | {sweep.short(note)}")
            if got[0] != "same":
                say(f"      said: {sweep.short(got[1])}")
        except Exception as error:
            say(f"  {names[0]:22s} {column:7s} raised {type(error).__name__}: {error}")

    say("  A resolver that keeps the rule: it drops one domain the edit did not touch,")
    say("  once, and names it by its label in the notes of the resolve that dropped it.")
    say("  (files whose column is `same` unbroken; the victim's id is unique in the study)")
    for column in ("+goal", "-goal", "method", "+phen"):
        shown = 0
        for path in ALL_FILES:
            base = os.path.basename(path)
            try:
                if sweep.EDIT[column](path, base)[0] != "same":
                    continue
                dropped, count = [], [0]

                def naming(self, view):
                    result = real(self, view)
                    count[0] += 1
                    if dropped:
                        return result
                    ids = [d.id for d in self.domains]
                    for victim in reversed(self.domains):
                        if (ids.count(victim.id) == 1 and victim.pinned
                                and victim.why != "you asked for it"
                                and victim is not self.domains[0]):
                            self.domains.remove(victim)
                            self.notes.append(f"{victim.label()} went: named, as the rule asks")
                            dropped.append(victim.label())
                            break
                    return result
                with patch.object(g4study.Study, "resolve", naming):
                    got = sweep.EDIT[column](path, base)
                if not dropped:
                    continue
                say(f"    {column:6s} {base:26s} resolves {count[0]}  dropped and named: {dropped[0][:44]!r}")
                say(f"           -> {got[0]}: {sweep.short(got[1])}")
                shown += 1
                if shown >= 2:
                    break
            except Exception as error:
                say(f"    {column:6s} {base}: raised {type(error).__name__}: {error}")


# ---------------------------------------------------------------------------
# P4  untouched(): by content, by label, by prefix
# ---------------------------------------------------------------------------
def p4_untouched():
    say("\nP4  untouched() on hand-made before/after")
    heat = {"capability": "heat", "method": "lumped", "where": ["A"], "params": {"h": 1}}
    twin = dict(heat)
    other = {"capability": "creep", "method": "norton", "where": ["A"], "params": {}}

    before = {"domain:heat#0": ("Heat - lumped", heat), "domain:heat#1": ("Heat - lumped", twin)}
    after = {"domain:heat#0": ("Heat - lumped", heat)}
    say("  two identical domains, one goes, no note:          ",
        sweep.untouched(before, after, []) or "nothing said")

    before = {"domain:heat#0": ("Heat - lumped", heat), "domain:creep#1": ("Creep - Norton", other)}
    after = {"domain:heat#0": ("Heat - lumped", heat)}
    say("  a domain goes; a note that only MENTIONS its label: ",
        sweep.untouched(before, after, ["Creep - Norton reads temperature from Heat - lumped"])
        or "nothing said")

    far = {"capability": "heat", "method": "stack_1d", "where": ["B"], "params": {"k": 40.0}}
    before = {"domain:heat#0": ("Heat - lumped", heat), "domain:heat#1": ("Heat - 1-D stack", far)}
    after = {"domain:heat#0": ("Heat - lumped", dict(heat, method="stack_1d"))}
    say("  method edit on heat#0; the OTHER heat domain goes:  ",
        sweep.untouched(before, after, [], but=("domain:heat#",)) or "nothing said")

    say("  what stated() holds of a study (so what an edit may lose unseen):")
    try:
        flow = sweep.opened(STUDY("19_satellite.json"))
        study = flow.study
        held = sweep.stated(study)
        say(f"    19_satellite: {len(study.domains)} domains, {len(study.engine_uses)} engine uses in it;",
            f"not in it: {len(study.loads)} loads, {len(getattr(study, 'have', []))} stated inputs,",
            f"{len(study.goals)} goals, {sum(1 for o in study.open if o.answered())} answered questions, pins")
        before = held
        study.loads.clear()
        say("    every load cleared, then untouched():", sweep.untouched(before, sweep.stated(study), []) or "nothing said")
        for domain in study.domains:
            domain.pinned = False
        say("    every pin cleared, then untouched(): ", sweep.untouched(before, sweep.stated(study), []) or "nothing said")
    except Exception as error:
        say(f"    raised {type(error).__name__}: {error}")


# ---------------------------------------------------------------------------
# P5  Import order: the api column runs with the whole app imported
# ---------------------------------------------------------------------------
BARE = r"""
import json, sys, os
sys.path.insert(0, sys.argv[1])
os.chdir(sys.argv[1])
import g4catalog, g4study
out = {}
for path in sys.argv[2:]:
    try:
        study = g4study.Study.load(path)
        study.resolve(g4catalog.SystemView(study.spec()))
        out[path] = {"study": study.to_dict(), "notes": list(study.notes)}
    except Exception as error:
        out[path] = {"error": f"{type(error).__name__}: {error}"}
out["__modules__"] = sorted(m for m in sys.modules if m.startswith("g4"))
print(json.dumps(out, default=repr))
"""


def p5_import_order(files):
    say("\nP5  Study.load + resolve: in a process that imported only g4catalog and g4study,")
    say("    against this one (g4interview and everything behind it imported)")
    try:
        done = subprocess.run([sys.executable, "-c", BARE, ROOT] + files,
                              capture_output=True, text=True, timeout=600)
        bare = json.loads(done.stdout.strip().splitlines()[-1])
    except Exception as error:
        say(f"  the bare process did not answer: {type(error).__name__}: {error}")
        return
    say(f"  bare process ended with: {bare.pop('__modules__')}")
    same = 0
    for path in files:
        name = os.path.basename(path)
        try:
            study = g4study.Study.load(path)
            study.resolve(sweep.g4catalog.SystemView(study.spec()))
            here = json.loads(json.dumps({"study": study.to_dict(), "notes": list(study.notes)}, default=repr))
        except Exception as error:
            here = {"error": f"{type(error).__name__}: {error}"}
        there = bare.get(path, {"error": "no answer"})
        diffs = sweep.differences(sweep.plain(here), sweep.plain(there))
        if diffs:
            say(f"  {name:30s} DIFFERS by import order: {sweep.short('; '.join(diffs[:2]))}")
        else:
            same += 1
    say(f"  the same either way: {same} of {len(files)}")
    say("  (the sweep has one process and imports g4interview first, so whichever way")
    say("   this comes out, no column of it can see a difference of this kind)")


# ---------------------------------------------------------------------------
# P6  --enforce with nothing to judge, and set against multiset
# ---------------------------------------------------------------------------
def p6_enforce_and_sets():
    say("\nP6  --enforce on a filter that matches no file")
    try:
        done = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "reopen_sweep.py"),
                               "--enforce", "no_such_study"], capture_output=True, text=True, timeout=300)
        last = [l for l in done.stdout.splitlines() if l.strip()][-1:]
        say(f"  exit code {done.returncode}; last line: {last}")
    except Exception as error:
        say(f"  raised {type(error).__name__}: {error}")

    say("    outcome() when one of two identical domains is gone:")
    one = json.dumps(["HeatLumped", ["A"], {}])
    reference = {"wired": True, "domains": [one, one], "blocks": ["m:CoupledModel"], "wiring": []}
    got = {"wired": True, "problems": [], "domains": [one], "blocks": ["m:CoupledModel"], "wiring": []}
    say("   ", sweep.outcome(reference, got))


# ---------------------------------------------------------------------------
# P7  The self-test's own coverage
# ---------------------------------------------------------------------------
def p7_selftest_reach():
    """A breakage of the class stage 5c actually had - an engine's stated
    numbers lost at re-resolve - put in the way the self-test puts its own
    in. Which app columns see it?"""
    real = g4study.Study.resolve

    def resolve(self, view):
        result = real(self, view)
        for use in self.engine_uses:
            for key in sorted(use.params):
                value = use.params[key]
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    use.params[key] = value * 3 + 1
                    return result
        return result

    say("\nP7  an engine's stated number changed by every re-resolve; the app columns")
    for path in (EXAMPLE("pellet_study.json"), STUDY("28_coupled_pin.json")):
        if not os.path.exists(path):
            continue
        try:
            clean = sweep.measure(path, app_only=True)
            with patch.object(g4study.Study, "resolve", resolve):
                broken = sweep.measure(path, app_only=True)
            for column in ("open", "resolve", "twice", "kept", "fixed", "reopen"):
                say(f"  {os.path.basename(path):24s} {column:8s} {clean[column][0]:10s} -> {broken[column][0]}")
        except Exception as error:
            say(f"  {os.path.basename(path)} raised {type(error).__name__}: {error}")
            traceback.print_exc()
    say("  columns the self-test never breaks: api, fresh (app_only), reopen, method, +phen, -goal")
    say("  SELFTEST =", sweep.SELFTEST)


ALL_FILES = []


def main(argv):
    files = ([STUDY(n) for n in sorted(os.listdir(os.path.join(ROOT, "studies"))) if n.endswith(".json")]
             + [EXAMPLE(n) for n in sorted(os.listdir(os.path.join(ROOT, "examples", "engines")))
                if "study" in n and n.endswith(".json")])
    ALL_FILES[:] = files
    probes = {"P1": p1_fingerprint, "P2": p2_swallowed_by_answered_open, "P3": p3_which_notes,
              "P4": p4_untouched, "P5": lambda: p5_import_order(files),
              "P6": p6_enforce_and_sets, "P7": p7_selftest_reach}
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
