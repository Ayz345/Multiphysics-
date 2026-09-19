"""
Probes for the review of stage 5d, milestone 2 (commits 19b51b5 and 16a5d10):
the resolver that keeps what a file states and holds what it left unfed.

The sweep drives four edits on one pick per file. These go where it does not:
every held read asked for as a goal, a question answered, a method changed and
changed back, a goal added and taken away, a study made in the session and
then saved and reopened, the phenomenon dialog on a capability already there.

Each probe prints what the code does and keeps running when something
refuses. Nothing asserts. No solver is needed.

    python tests/repro_stage5d_review2.py            every probe
    python tests/repro_stage5d_review2.py Q2 Q4      only those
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

import reopen_sweep as sweep        # noqa: E402  (chdirs to ROOT)
import g4catalog                    # noqa: E402
import g4compile                    # noqa: E402
import g4interview                  # noqa: E402
import g4study                      # noqa: E402

FILES = []


def say(*parts):
    print(*parts, flush=True)


def base(path):
    return os.path.basename(path)


def document(study):
    return sweep.plain(dict(study.to_dict(), notes=list(study.notes)))


def physics(study):
    """Domains and engine uses, without the resolver's commentary."""
    data = study.to_dict()
    return sweep.plain({"domains": data.get("domains"), "engines": data.get("engines")})


def plan_of(study, spec):
    got = sweep.compiled(study, spec)
    if "error" in got:
        return "refused: " + sweep.short(got["error"])
    if not got["wired"]:
        return "refused: " + sweep.short((got["problems"] or ["not wired"])[0])
    return got


def plans_differ(a, b):
    if isinstance(a, str) or isinstance(b, str):
        return [] if a == b else [f"{a if isinstance(a, str) else 'wired'} -> "
                                  f"{b if isinstance(b, str) else 'wired'}"]
    return sweep.differences(sweep.plain(a), sweep.plain(b))


def resolve(flow):
    errors = []
    with patch.object(g4interview.messagebox, "showerror",
                      lambda title, text, **k: errors.append(text)):
        flow._resolve()
    return errors


def owner_or_question(study, quantity, where, view):
    owner = sweep.owner_of(study, quantity, where, view)
    asked = any(o.quantity == quantity and o.where in (where, g4study.GLOBAL)
                and not o.answered() for o in study.open)
    return owner, asked


# ---------------------------------------------------------------------------
# Q1  A study made in this session, saved, and reopened
# ---------------------------------------------------------------------------
def q1_fresh_then_saved():
    """Coder's question 4. A study resolved from its goals in the session, then
    saved; the file opened and re-resolved. In the session nothing is `stated`;
    from the file everything is. Are they one study?"""
    say("Q1  made in the session -> saved -> opened -> re-resolved: is it the study that was saved?")
    same = differ = 0
    for path in FILES:
        try:
            bare = sweep.stripped(path)
            view = g4catalog.SystemView(bare.spec())
            bare.resolve(view)
            in_session = plan_of(bare, bare.spec())
            in_doc = physics(bare)
            target = os.path.join(tempfile.mkdtemp(), base(path))
            bare.save(target, bare.spec())
            flow = sweep.opened(target)
            as_opened = plan_of(flow.study, flow.spec())
            errors = resolve(flow)
            after = plan_of(flow.study, flow.spec())
            diffs = plans_differ(in_session, after)
            doc_diffs = sweep.differences(in_doc, physics(flow.study))
            if diffs or doc_diffs or errors:
                differ += 1
                say(f"  {base(path):28s} in session: {'wired' if not isinstance(in_session, str) else in_session[:50]}"
                    f" | opened: {'wired' if not isinstance(as_opened, str) else as_opened[:50]}"
                    f" | re-resolved: {'wired' if not isinstance(after, str) else after[:50]}")
                for line in (errors + doc_diffs + diffs)[:3]:
                    say(f"      {sweep.short(line)}")
            else:
                same += 1
        except Exception as error:
            differ += 1
            say(f"  {base(path):28s} raised {type(error).__name__}: {error}")
    say(f"  one study: {same} of {same + differ}")


# ---------------------------------------------------------------------------
# Q2  Every held read, asked for as a goal
# ---------------------------------------------------------------------------
def q2_goal_on_every_hold():
    """The three hold designs all swallowed a goal added later. The sweep asks
    three named goals and one picked by rule per file. Here: every (quantity,
    place) the study holds, asked for through SystemFlow._add_goal."""
    say("\nQ2  a goal on every read a file's study holds as left unfed")
    total = served = 0
    for path in FILES:
        try:
            flow = sweep.opened(path)
            rows = flow.study.left_unfed(flow.view())
        except Exception as error:
            say(f"  {base(path):28s} left_unfed raised {type(error).__name__}: {error}")
            continue
        asks = []
        for _domain, quantity, places in rows:
            for where in places:
                if (quantity, where) not in asks:
                    asks.append((quantity, where))
        for quantity, where in asks:
            total += 1
            try:
                flow = sweep.opened(path)
                spec = g4catalog.quantity(quantity)
                place = [] if where == g4study.GLOBAL else [where]
                goal = g4study.Goal(ask=f"{quantity} in {where}", quantity=quantity, where=place)
                with patch.object(g4interview, "GoalDialog",
                                  lambda *a, **k: SimpleNamespace(result=goal)):
                    flow._add_goal()
                errors = resolve(flow)
                owner, asked = owner_or_question(flow.study, quantity, where, flow.view())
                still_held = any(q == quantity and where in p
                                 for _d, q, p in flow.study.left_unfed(flow.view()))
                if errors:
                    say(f"  {base(path):24s} {quantity}@{where}: the resolver raised: {sweep.short(errors[0])}")
                elif not owner and not asked:
                    say(f"  {base(path):24s} {quantity}@{where}: NO owner and NO open question"
                        f" (still held: {still_held}; kind {getattr(spec, 'kind', '?')})")
                else:
                    served += 1
                    if still_held:
                        say(f"  {base(path):24s} {quantity}@{where}: served by {owner or 'a question'}"
                            f" and STILL listed as left unfed")
            except Exception as error:
                say(f"  {base(path):24s} {quantity}@{where}: raised {type(error).__name__}: {error}")
    say(f"  goals that got an owner or an open question: {served} of {total}")


# ---------------------------------------------------------------------------
# Q3  A method changed, and changed back
# ---------------------------------------------------------------------------
def change_method(flow, index, method_id):
    flow.domain_tree = SimpleNamespace(selection=lambda: ["row"], index=lambda row: index)
    errors = []
    with patch.object(g4interview, "MethodDialog",
                      lambda *a, **k: SimpleNamespace(result=method_id, params={})), \
            patch.object(g4interview.messagebox, "showerror",
                         lambda title, text, **k: errors.append(text)):
        flow._change_method()
    return errors


def q3_method_and_back():
    say("\nQ3  a domain's method changed to another built one, then back")
    same = differ = 0
    for path in FILES:
        try:
            flow = sweep.opened(path)
            pick = None
            for index, domain in enumerate(flow.study.domains):
                cap = domain.cap()
                others = [m for m in (cap.methods if cap else [])
                          if m.id != domain.method and m.ready()]
                if others:
                    pick = (index, domain.method, others[0].id, dict(domain.params))
                    break
            if pick is None:
                continue
            index, first, other, params = pick
            resolve(flow)
            before_doc, before_plan = physics(flow.study), plan_of(flow.study, flow.spec())
            change_method(flow, index, other)
            mid = [d.label() for d in flow.study.domains]
            # the domain may have moved: find it by capability
            capability = before_doc["domains"][index]["capability"]
            now = next(i for i, d in enumerate(flow.study.domains) if d.capability == capability)
            change_method(flow, now, first)
            resolve(flow)
            # The dialog seeds the new method's constants and marks the domain
            # chosen; both are the user's edit. Everything else is compared.
            was = {(d["capability"], d["method"], tuple(d["where"])) for d in before_doc["domains"]}
            now_is = {(d.capability, d.method, tuple(d.where)) for d in flow.study.domains}
            new = sorted(now_is - was)
            gone = sorted(was - now_is)
            questions = [(o.quantity, o.where) for o in flow.study.open if not o.answered()]
            held_again = [q for d, q, _p in flow.study.left_unfed(flow.view())
                          if d.capability == capability]
            if new or gone:
                differ += 1
                say(f"  {base(path):24s} {capability}: {first} -> {other} -> {first}: new {new} gone {gone}")
                say(f"      questions now open: {questions[:3]}; held again for it: {held_again};"
                    f" notes saying why: {[n[:60] for n in flow.study.notes if 'heat_load' in n or 'adopt' in n]}")
            else:
                same += 1
        except Exception as error:
            differ += 1
            say(f"  {base(path):28s} raised {type(error).__name__}: {error}")
    say(f"  back to the study it was: {same} of {same + differ}"
        f"   (a difference only in seeded params is the dialog's, not the resolver's)")


# ---------------------------------------------------------------------------
# Q4  A question answered: the door the sweep does not drive
# ---------------------------------------------------------------------------
def q4_answers():
    say("\nQ4  SystemFlow._answer on the first open question: twice, saved, reopened")
    with_questions = held = 0
    for path in FILES:
        try:
            flow = sweep.opened(path)
            resolve(flow)
            holes = [o for o in flow.study.open if not o.answered()]
            if not holes:
                continue
            with_questions += 1
            hole = holes[0]
            value = "none"
            if hole.kind == "choice" and hole.options:
                cap_id, method_id, _label = hole.options[0]
                value = f"{cap_id}/{method_id}"
            with patch.object(g4interview.messagebox, "showerror", lambda *a, **k: None):
                flow._answer(hole, value) if hole.kind == "choice" else None
                if hole.kind != "choice":
                    hole.answer = 1.0
                    flow._resolve()
            once, once_plan = document(flow.study), plan_of(flow.study, flow.spec())
            resolve(flow)
            twice = sweep.differences(once, document(flow.study))
            target = os.path.join(tempfile.mkdtemp(), base(path))
            flow.study.save(target, flow.spec())
            back = sweep.opened(target)
            reopened = plans_differ(once_plan, plan_of(back.study, back.spec()))
            resolve(back)
            reresolved = plans_differ(once_plan, plan_of(back.study, back.spec()))
            ok = not (twice or reopened or reresolved)
            held += ok
            if not ok:
                say(f"  {base(path):28s} {hole.quantity}@{hole.where} <- {value}")
                for label, diffs in (("twice", twice), ("reopened", reopened),
                                     ("reopened+resolved", reresolved)):
                    if diffs:
                        say(f"      {label}: {sweep.short('; '.join(diffs[:2]))}")
        except Exception as error:
            say(f"  {base(path):28s} raised {type(error).__name__}: {error}")
    say(f"  files with a question still open after a resolve: {with_questions}; "
        f"answered and held through twice/save/reopen: {held}")


# ---------------------------------------------------------------------------
# Q5  A goal added, then taken away
# ---------------------------------------------------------------------------
def q5_goal_and_back():
    say("\nQ5  the sweep's own +goal, then that goal removed: what stays behind")
    clean = left = 0
    for path in FILES:
        try:
            flow = sweep.opened(path)
            picked = sweep.goal_to_add(flow, base(path))
            if picked is None:
                continue
            quantity, where = picked
            resolve(flow)
            before = physics(flow.study)
            goal = g4study.Goal(ask=f"{quantity} in {where}", quantity=quantity, where=[where])
            with patch.object(g4interview, "GoalDialog",
                              lambda *a, **k: SimpleNamespace(result=goal)):
                flow._add_goal()
            resolve(flow)
            added = flow.study.goals[-1]
            flow._selected_goal = lambda: added
            flow._remove_goal()
            resolve(flow)
            diffs = sweep.differences(before, physics(flow.study))
            if diffs:
                left += 1
                named = [n for n in flow.study.notes if "was stated for" in n]
                say(f"  {base(path):28s} {quantity}@{where}: {sweep.short('; '.join(diffs[:2]))}")
                say(f"      notes about it after the goal is gone: {len(named)}"
                    + (f" | {sweep.short(named[0])}" if named else ""))
            else:
                clean += 1
        except Exception as error:
            say(f"  {base(path):28s} raised {type(error).__name__}: {error}")
    say(f"  back to the study it was: {clean} of {clean + left}")


# ---------------------------------------------------------------------------
# Q6  The phenomenon dialog on a capability the file already has
# ---------------------------------------------------------------------------
def q6_phenomenon_replaces_where():
    """Coder's question 1: _add_phenomenon on an existing capability REPLACES
    its `where`. Take a whole-model domain (where == []) that holds reads, and
    put it on the first body only, as the dialog would."""
    say("\nQ6  'Add a phenomenon' on a capability already there: its bodies replaced")
    shown = 0
    for path in FILES:
        try:
            flow = sweep.opened(path)
            view = flow.view()
            bodies = [r.name for r in view.filled()] or view.names()
            target = next((d for d in flow.study.domains
                           if not d.where and len(bodies) > 1), None)
            if target is None:
                continue
            cap = target.cap()
            resolve(flow)
            before = plan_of(flow.study, flow.spec())
            held_before = sum(len(p) for d, _q, p in flow.study.left_unfed(view) if d is target)
            with patch.object(g4interview, "PhenomenonDialog",
                              lambda *a, **k: SimpleNamespace(result=(cap, bodies[:1]))), \
                    patch.object(g4interview.messagebox, "showerror", lambda *a, **k: None):
                flow._add_phenomenon()
            after = plan_of(flow.study, flow.spec())
            notes = [n for n in flow.study.notes if n.startswith(target.label())]
            new = [d.label() for d in flow.study.domains if d.stated is None]
            say(f"  {base(path):24s} {cap.id}: every body -> {bodies[:1]}; held reads before {held_before};"
                f" plan {'refused' if isinstance(after, str) else 'wired'};"
                f" adopted now: {len(new)}; notes naming it: {len(notes)}")
            if isinstance(after, str):
                say(f"      {after}")
            for note in notes[:1]:
                say(f"      | {sweep.short(note)}")
            shown += 1
            if shown >= 6:
                break
        except Exception as error:
            say(f"  {base(path):24s} raised {type(error).__name__}: {error}")


# ---------------------------------------------------------------------------
# Q7  Two domains of one capability
# ---------------------------------------------------------------------------
def q7_two_of_a_capability():
    say("\nQ7  files with two domains of one capability: a goal in a body neither is on")
    for path in FILES:
        try:
            flow = sweep.opened(path)
            ids = [d.id for d in flow.study.domains]
            twins = sorted({i for i in ids if ids.count(i) > 1})
            if not twins:
                continue
            view = flow.view()
            bodies = [r.name for r in view.filled()] or view.names()
            for twin in twins:
                pair = [d for d in flow.study.domains if d.id == twin]
                on = {w for d in pair for w in d.where}
                free = [b for b in bodies if b not in on]
                method = pair[0].spec()
                provides = list(method.provides or pair[0].cap().provides)
                say(f"  {base(path)}: {twin} x{len(pair)} on {[d.where for d in pair]}; bodies without it: {free}")
                if not free or not provides or any(not d.where for d in pair):
                    continue
                quantity, where = provides[0], free[0]
                before = [(d.method, list(d.where)) for d in pair]
                goal = g4study.Goal(ask=f"{quantity} in {where}", quantity=quantity, where=[where])
                with patch.object(g4interview, "GoalDialog",
                                  lambda *a, **k: SimpleNamespace(result=goal)):
                    flow._add_goal()
                resolve(flow)
                after = [(d.method, list(d.where)) for d in flow.study.domains if d.id == twin]
                say(f"      goal {quantity}@{where}: {before} -> {after}")
                got = plan_of(flow.study, flow.spec())
                say(f"      plan: {'wired' if not isinstance(got, str) else got}")
        except Exception as error:
            say(f"  {base(path)}: raised {type(error).__name__}: {error}")


def main(argv):
    studies = os.path.join(ROOT, "studies")
    engines = os.path.join(ROOT, "examples", "engines")
    FILES[:] = ([os.path.join(studies, n) for n in sorted(os.listdir(studies)) if n.endswith(".json")]
                + [os.path.join(engines, n) for n in sorted(os.listdir(engines))
                   if "study" in n and n.endswith(".json")])
    probes = {"Q1": q1_fresh_then_saved, "Q2": q2_goal_on_every_hold, "Q3": q3_method_and_back,
              "Q4": q4_answers, "Q5": q5_goal_and_back, "Q6": q6_phenomenon_replaces_where,
              "Q7": q7_two_of_a_capability}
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
