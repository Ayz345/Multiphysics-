"""
Probes for round 2 of the review of stage 5d, milestone 3 (commit 531f51b):
`Domain.where` as a property, and `Study.save` ending in `_now_stated()`.

Coder's own question: a save now changes what the SAME session does next for
a study made in the session - what the resolver adopted becomes stated. Is the
session then the study its file is, and does saving change what would run?

Prints, never asserts, keeps running when something refuses. No solver.

    python tests/repro_stage5d_review4.py
"""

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

import reopen_sweep as sweep        # noqa: E402
import g4catalog                    # noqa: E402
import g4interview                  # noqa: E402
import g4study                      # noqa: E402


def say(*parts):
    print(*parts, flush=True)


def base(path):
    return os.path.basename(path)


def physics(study):
    return sorted((d.capability, d.method, tuple(d.where)) for d in study.domains) + \
        sorted(("engine", e.engine, e.usage) for e in study.engine_uses)


def questions(study):
    return sorted((o.quantity, o.where, o.answered()) for o in study.open)


def plan(study, spec):
    got = sweep.compiled(study, spec)
    if "error" in got:
        return "refused: " + sweep.short(got["error"])
    if not got["wired"]:
        return "refused: " + sweep.short((got["problems"] or ["not wired"])[0])
    return sweep.plain(got)


def s1_saving_changes_nothing_that_runs(files):
    """A study made in the session: resolve; then save; then resolve again.
    The plan before the save, after it, and after the next resolve."""
    say("S1  made in the session: does saving, or the resolve after it, change what would run?")
    same = differ = 0
    for path in files:
        try:
            study = sweep.stripped(path)
            spec = study.spec()
            view = g4catalog.SystemView(spec)
            study.resolve(view)
            before, doc = plan(study, spec), (physics(study), questions(study))
            study.save(os.path.join(tempfile.mkdtemp(), base(path)), spec)
            after_save = plan(study, spec)
            study.resolve(view)
            after_resolve, doc2 = plan(study, spec), (physics(study), questions(study))
            if before == after_save == after_resolve and doc == doc2:
                same += 1
            else:
                differ += 1
                say(f"  {base(path):28s} plan same after save: {before == after_save}; "
                    f"after the next resolve: {before == after_resolve}; study same: {doc == doc2}")
                for item in sorted(set(map(str, doc[0])) ^ set(map(str, doc2[0])))[:3]:
                    say(f"      {item}")
                for item in sorted(set(map(str, doc[1])) ^ set(map(str, doc2[1])))[:3]:
                    say(f"      question {item}")
        except Exception as error:
            differ += 1
            say(f"  {base(path):28s} raised {type(error).__name__}: {error}")
    say(f"  saving and resolving again changed nothing: {same} of {same + differ}")


def s2_session_made_then_edited(files):
    """The same, then one edit through the app in both: the session that saved
    and the file reopened. +goal by the sweep's rule, then that goal removed."""
    say("\nS2  made in the session, saved, then +goal and -goal: session against the file reopened")
    same = differ = none = 0
    for path in files:
        try:
            made = sweep.stripped(path)
            made.resolve(g4catalog.SystemView(made.spec()))
            first = os.path.join(tempfile.mkdtemp(), base(path))
            made.save(first, made.spec())
            # the session: an app flow holding the very study that saved
            session = sweep.opened(first)
            session.study = made
            reopened = sweep.opened(first)
            results = []
            for flow in (session, reopened):
                picked = sweep.goal_to_add(flow, base(path))
                if picked is None:
                    results.append(None)
                    continue
                quantity, where = picked
                goal = g4study.Goal(ask=f"{quantity} in {where}", quantity=quantity, where=[where])
                with patch.object(g4interview, "GoalDialog",
                                  lambda *a, **k: SimpleNamespace(result=goal)), \
                        patch.object(g4interview.messagebox, "showerror", lambda *a, **k: None):
                    flow._add_goal()
                    flow._resolve()
                    mid = physics(flow.study)
                    added = flow.study.goals[-1]
                    flow._selected_goal = lambda: added
                    flow._remove_goal()
                    flow._resolve()
                results.append((picked, mid, physics(flow.study)))
            if results[0] is None or results[1] is None:
                none += 1
            elif results[0] == results[1]:
                same += 1
            else:
                differ += 1
                say(f"  {base(path):28s} picked {results[0][0]} / {results[1][0]}")
                for index, label in ((1, "with the goal"), (2, "goal removed")):
                    a, b = results[0][index], results[1][index]
                    for item in sorted(set(map(str, a)) ^ set(map(str, b)))[:2]:
                        say(f"      {label}: {'session ' if item in set(map(str, a)) else 'reopened'} has {item}")
        except Exception as error:
            differ += 1
            say(f"  {base(path):28s} raised {type(error).__name__}: {error}")
            traceback.print_exc()
    say(f"  one study: {same}; differ: {differ}; nothing to add: {none}")


def s3_where_property():
    say("\nS3  Domain.where as a property")
    import copy
    domain = g4study.Domain(capability="heat", method="lumped", where=["A"])
    domain.where.append("B")
    domain.extended.append("B")
    twin, shallow = copy.deepcopy(domain), copy.copy(domain)
    say(f"  deepcopy keeps where {twin.where} and extended {twin.extended}; "
        f"copy.copy shares the list: {shallow.where is domain.where}")
    say(f"  to_dict where: {domain.to_dict()['where']}; from_dict(to_dict) stated: "
        f"{g4study.Domain.from_dict(domain.to_dict()).stated}")
    domain.where = ["A", "B"]
    say(f"  after assigning where by hand: where {domain.where}, extended {domain.extended}")
    given = ["X"]
    other = g4study.Domain(capability="heat", method="lumped", where=given)
    other.where.append("Y")
    say(f"  the caller's list is not shared: {given == ['X']}")


def s4_app_made_file_reopened(files):
    """The done-when's first clause, asked of a file the app itself would
    write: made from the goals, saved; then Study.load, resolve, save."""
    say("\nS4  a file made here and saved; then load, resolve, save again: the same file?")
    same = differ = 0
    for path in files:
        try:
            made = sweep.stripped(path)
            spec = made.spec()
            made.resolve(g4catalog.SystemView(spec))
            asked = [(o.quantity, o.where, o.why) for o in made.open if not o.answered()]
            first = os.path.join(tempfile.mkdtemp(), base(path))
            made.save(first, spec)
            back = g4study.Study.load(first)
            back.resolve(g4catalog.SystemView(back.spec()))
            still = [(o.quantity, o.where, o.why) for o in back.open if not o.answered()]
            second = os.path.join(tempfile.mkdtemp(), base(path))
            back.save(second, back.spec())
            with open(first, "rb") as a, open(second, "rb") as b:
                identical = a.read() == b.read()
            if identical:
                same += 1
            else:
                differ += 1
                gone = [q for q in asked if q not in still]
                named = [n for n in back.notes if any(q[0] in n for q in gone)]
                if differ <= 5:
                    say(f"  {base(path):26s} questions gone: {gone[:2]}{' ...' if len(gone) > 2 else ''}; "
                        f"notes about them: {len(named)}; "
                        f"plan the same: {plan(made, spec) == plan(back, back.spec())}")
        except Exception as error:
            differ += 1
            say(f"  {base(path):26s} raised {type(error).__name__}: {error}")
    say(f"  the same file: {same} of {same + differ}")


def main(argv):
    studies = os.path.join(ROOT, "studies")
    engines = os.path.join(ROOT, "examples", "engines")
    files = ([os.path.join(studies, n) for n in sorted(os.listdir(studies)) if n.endswith(".json")]
             + [os.path.join(engines, n) for n in sorted(os.listdir(engines))
                if "study" in n and n.endswith(".json")])
    for probe in (lambda: s1_saving_changes_nothing_that_runs(files),
                  lambda: s2_session_made_then_edited(files), s3_where_property,
                  lambda: s4_app_made_file_reopened(files)):
        try:
            probe()
        except Exception as error:
            say(f"stopped: {type(error).__name__}: {error}")
            traceback.print_exc()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
