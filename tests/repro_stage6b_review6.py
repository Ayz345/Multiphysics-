"""
repro_stage6b_review6.py - probes for stage 6b, milestone 2, round 2 of 2
(commit 1b2ad85, the resolution of round 1; parent c7f28de). Prints what the
code does; a refusal is an outcome; nothing asserts. No solver needed.

    python tests/repro_stage6b_review6.py            every probe
    python tests/repro_stage6b_review6.py Y1         only that

Y1  what the results page offers to colour a body by (`SystemFlow._tintable`,
    which reads every recorded name through `_quantity_of`), study by study,
    and what each offer reads on each body - asked of the page itself, on
    this commit and on its parent.
Y2  a goal or a criterion on `mesh_deficit` where the engine that meshes the
    body is asked before the clock, after it, or on a trigger.
Y3  `study_snapshot.compare` where a study failed: alike in both, differently,
    in one only - the head count and the line.
"""

import copy
import glob
import json
import math
import os
import sys
import time
import traceback
from collections import OrderedDict
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4blocks             # noqa: E402,F401
import g4catalog            # noqa: E402
import g4compile            # noqa: E402
import g4study              # noqa: E402
import g4studytypes         # noqa: E402

g4catalog._ensure_registered()


def say(*parts):
    print(*parts, flush=True)


def short(text, width=160):
    text = " ".join(str(text).split())
    return text if len(text) <= width else text[:width - 3] + "..."


def opened(path):
    study = g4study.Study.load(path)
    spec = study.spec()
    return study, spec, g4catalog.SystemView(spec)


def studies():
    return sorted(glob.glob(os.path.join(ROOT, "studies", "*.json")))


# ---------------------------------------------------------------------------
def Y1(out_path=None):
    say("\nY1  what the page offers to tint by, and what each offer reads: "
        "`SystemFlow._tintable` and the matcher the page reads with, asked of "
        "the page itself, on every study that runs here")
    import g4interview
    page = getattr(g4interview, "_series_for", None)
    reads = ((lambda result, q, r: page(None, result, q, r)) if page else
             (lambda result, q, r: g4studytypes.series_for(result, q, r)))
    say(f"  the page reads by {'its own _series_for' if page else 'g4studytypes.series_for'}")
    rows = {}
    for path in studies():
        name = os.path.basename(path)
        try:
            study, spec, view = opened(path)
            result = g4compile.compile_study(study, spec).run()
        except Exception as error:
            say(f"  {name}: does not run here - {type(error).__name__}: "
                f"{short(error, 80)}")
            continue
        offered = g4interview.SystemFlow._tintable(SimpleNamespace(result=result))
        bodies = [r.name for r in view.filled()]
        picked = {}
        for quantity in offered:
            for body in bodies:
                found = reads(result, quantity, body)
                if found is not None:
                    picked[f"{quantity}@{body}"] = found
        rows[name] = {"offered": sorted(offered), "bodies": bodies,
                      "reads": picked,
                      "states": sorted({n for n in result.data
                                        if ":" in n and "@" not in n})}
        say(f"  {name}: {len(offered)} offered, {len(picked)} (offer, body) "
            f"pairs read something")
    if out_path:
        with open(out_path, "w", encoding="utf-8") as handle:
            json.dump(rows, handle, indent=1, sort_keys=True)
        say(f"  written to {out_path}")


def compare_tints(before_path, after_path):
    """Y1's two runs, side by side: what an offer was and what it is now."""
    with open(before_path, encoding="utf-8") as handle:
        before = json.load(handle)
    with open(after_path, encoding="utf-8") as handle:
        after = json.load(handle)
    say(f"\nY1b  the tint offers of {os.path.basename(before_path)} against "
        f"{os.path.basename(after_path)}")
    lost_all, gained_all, moved_all = {}, {}, {}
    for name in sorted(set(before) | set(after)):
        a, b = before.get(name), after.get(name)
        if not a or not b:
            say(f"  {name}: only in one run")
            continue
        lost = [q for q in a["offered"] if q not in b["offered"]]
        gained = [q for q in b["offered"] if q not in a["offered"]]
        moved = {k: (v, b["reads"].get(k)) for k, v in a["reads"].items()
                 if b["reads"].get(k) != v}
        if lost:
            lost_all[name] = lost
        if gained:
            gained_all[name] = gained
        if moved:
            moved_all[name] = moved
    say(f"  studies that lost an offer: {len(lost_all)} of {len(before)}; "
        f"gained: {len(gained_all)}; (offer, body) pairs that now read "
        f"something else: {sum(len(v) for v in moved_all.values())}")
    for name, lost in sorted(lost_all.items()):
        kept_right = {q: before[name]["reads"].get(f"{q}@{body}")
                      for q in lost for body in before[name]["bodies"]
                      if before[name]["reads"].get(f"{q}@{body}", "").startswith(
                          f"model:{body}:")}
        say(f"    {name} lost {lost}")
        if kept_right:
            say(f"       of these, read from the body's own state before: "
                f"{sorted(kept_right)}")
    for name, moved in sorted(moved_all.items()):
        for key, (was, now) in sorted(moved.items())[:6]:
            say(f"    {name} {key}: was {was!r}, now {now!r}")


# ---------------------------------------------------------------------------
def Y2():
    say("\nY2  a goal, and a criterion, on mesh_deficit where the engine that "
        "meshes the body is asked before the clock, after it, or on a trigger")
    path = os.path.join(ROOT, "examples", "engines", "wall_study.json")
    criteria = [c.id for c in g4catalog.CRITERIA
                if getattr(c, "quantity", None) == "mesh_deficit"]
    say(f"  criteria on mesh_deficit in the catalogue: {criteria or 'none'}")
    for usage in ("precompute", "per_step", "post", "on_trigger"):
        for how in ("a goal", "a goal with a criterion"):
            study, spec, view = opened(path)
            study.goals = []
            for use in study.engine_uses:
                if use.engine == "meshfem":
                    use.usage = usage
            goal = g4study.Goal(ask="mesh_deficit in Lower",
                                quantity="mesh_deficit", where=["Lower"])
            if how != "a goal":
                goal.quantity = "mesh_deficit"
                goal.against = criteria[0] if criteria else ""
            study.goals.append(goal)
            study.resolve(view)
            try:
                plan = g4compile.compile_study(study, spec)
                said = [p for p in plan.problems if "mesh_deficit" in p]
                say(f"  {usage:11s} {how:24s} -> "
                    f"{'refused: ' + short(said[0], 150) if said else ('wired' if plan.wired() else 'not wired: ' + short('; '.join(plan.problems), 90))}")
            except Exception as error:
                say(f"  {usage:11s} {how:24s} -> raised "
                    f"{type(error).__name__}: {short(error, 120)}")
            if how == "a goal" and not criteria:
                break       # nothing to hang a criterion on


# ---------------------------------------------------------------------------
def Y3():
    say("\nY3  study_snapshot.compare where a study failed")
    import study_snapshot
    good = {"finals": {"a": 1.0}, "fields": {}, "samples": 2, "steps": 1,
            "rejected": 0}
    failed = {"error": "RuntimeError: nothing to run it with"}
    other = {"error": "RuntimeError: something else"}
    cases = OrderedDict([
        ("both failed alike", ({"s": failed, "t": good}, {"s": failed, "t": good})),
        ("failed differently", ({"s": failed, "t": good}, {"s": other, "t": good})),
        ("failed only after", ({"s": good, "t": good}, {"s": failed, "t": good})),
        ("failed only before", ({"s": failed, "t": good}, {"s": good, "t": good})),
        ("both ran, identical", ({"s": good, "t": good}, {"s": good, "t": good})),
    ])
    for label, (before, after) in cases.items():
        lines = study_snapshot.compare(before, after)
        say(f"  {label:22s} {lines[0]}")
        for line in lines[1:]:
            say(f"      {line}")


PROBES = OrderedDict([("Y1", Y1), ("Y2", Y2), ("Y3", Y3)])


def main(argv):
    say(f"repro_stage6b_review6 on {ROOT}")
    out = next((a.split("=", 1)[1] for a in argv if a.startswith("--json=")),
               None)
    compare = [a.split("=", 1)[1] for a in argv if a.startswith("--compare=")]
    if len(compare) == 2:
        compare_tints(compare[0], compare[1])
        return
    for name in [a for a in argv if a in PROBES] or list(PROBES):
        try:
            PROBES[name](out) if name == "Y1" else PROBES[name]()
        except Exception:
            say(f"  {name} stopped:\n" + traceback.format_exc())


if __name__ == "__main__":
    main(sys.argv[1:])
