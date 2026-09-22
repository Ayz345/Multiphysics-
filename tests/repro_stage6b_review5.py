"""
repro_stage6b_review5.py - probes for stage 6b, milestone 2 (one geometry, two
descriptions), round 1 (commit a9447d7; parent 2149458). Prints what the code
does; a refusal is an outcome; nothing asserts.

    python tests/repro_stage6b_review5.py W1           the matchers, on real runs
    python tests/repro_stage6b_review5.py W2 W3        ...

W1  which recorded signal answers a goal: `g4studytypes.series_for` (made
    delimited by this milestone, Gate's A3) against the app's own copy,
    `g4interview._series_for`, which the results page reads goals by - over
    every shipped study that runs here, every catalogue quantity on every
    body, and the study's own goals.
W2  a goal on mesh_deficit added and taken away again (`+-goal`), on a body
    one engine meshes, one none meshes, and one two mesh: is the study what
    it was, in memory and in its file.
W3  a meshing engine asked only after the clock: what the recorded
    mesh_deficit holds before its mesh exists, what a goal on it reports, and
    what the study snapshot says of it (needs the solvers: wall_study).
W4  the results page's field tint on 01 and 07, read by the page's own
    matcher against the study types'.
W5  the route of the volume measurement: the model.xml the transport is
    handed, with and without it, and on the parent (needs WSL's OpenMC and
    the solver tier's check_two_descriptions to have run in this tree; the
    parent's export named by REVIEW5_PARENT).
"""

import copy
import glob
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import time
import traceback
from collections import Counter, OrderedDict
from pathlib import Path


def _model_worker(argv):
    """W5's half inside WSL, in the bridge's own OpenMC Python:
    `W5-model <root> <request.json> <out.xml> <measure 0|1> <scratch>`. Builds
    the transport's model exactly as `openmc_run` does (`openmc_model`, then
    `export_to_model_xml`) from the code in <root>, after running
    `described_twice` in the same process when <measure> is 1, and writes
    the model's bytes to <out.xml>. Runs no transport."""
    root, request_path, out, measure, scratch = argv
    sys.path.insert(0, root)
    import g4native
    payload = json.loads(Path(request_path).read_text(encoding="utf-8"))
    request, options = payload["request"], payload["options"]
    scratch = Path(scratch)
    if measure == "1":
        described, twice = g4native.described_twice(request, options,
                                                     scratch / "measure")
        print("described:", json.dumps(described)[:300])
    folder = scratch / "transport"
    model = g4native.openmc_model(request, options, folder)
    model.export_to_model_xml(Path(out))
    print("model sha256", hashlib.sha256(Path(out).read_bytes()).hexdigest(),
          "from", g4native.__file__)


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "W5-model":
    _model_worker(sys.argv[2:])
    sys.exit(0)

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

g4catalog._ensure_registered()


def say(*parts):
    print(*parts, flush=True)


def short(text, width=160):
    text = " ".join(str(text).split())
    return text if len(text) <= width else text[:width - 3] + "..."


def files(engines=False):
    out = sorted(glob.glob(os.path.join(ROOT, "studies", "*.json")))
    if engines:
        out += sorted(glob.glob(os.path.join(ROOT, "examples", "engines",
                                             "*study*.json")))
    return out


def opened(path):
    study = g4study.Study.load(path)
    spec = study.spec()
    return study, spec, g4catalog.SystemView(spec)


def old_series_for(result, quantity, region):
    """`g4studytypes.series_for` as it was on 2149458, without `reduce`."""
    short_ = {"temperature": "T", "dpa": "dpa", "neutron_power": "n"}
    for name in (f"model:{region}:{short_.get(quantity, quantity)}",
                 f"model.{quantity}@{region}"):
        if name in result.data:
            return name
    for name in result.data:
        if name.endswith(f"{quantity}@{region}"):
            return name
    return None


def page_matcher():
    """How the results page finds a goal's signal: its own `_series_for` where
    it has one (this commit), or else what it calls instead - said, so a
    fixed commit is read as the page reads it and not as a crash."""
    import g4interview
    import g4studytypes
    own = getattr(g4interview, "_series_for", None)
    if own is not None:
        return own, "g4interview._series_for (the page's own)"
    return (lambda _plan, result, quantity, region, reduce="":
            g4studytypes.series_for(result, quantity, region, reduce)),         "g4studytypes.series_for (the page has no matcher of its own)"


# ---------------------------------------------------------------------------
def W1(engines=False):
    say("\nW1  which signal answers a goal: g4studytypes.series_for (the study "
        "types; delimited by this milestone) against g4interview._series_for "
        "(the app's results page, its goal lines and its field tint), over "
        "every study that runs here, every catalogue quantity on every body")
    import g4studytypes
    try:
        page, whose = page_matcher()
    except Exception as error:
        say(f"  g4interview does not import here: {type(error).__name__}: {error}")
        return
    say(f"  the page reads by {whose}")
    quantities = sorted(g4catalog.QUANTITIES)
    started = time.time()
    totals = Counter()
    rows = []
    goal_rows = []
    for path in files(engines):
        name = os.path.basename(path)
        try:
            study, spec, view = opened(path)
            result = g4compile.compile_study(study, spec).run()
        except Exception as error:
            say(f"  {name}: does not run here - {type(error).__name__}: "
                f"{short(error, 90)}")
            continue
        bodies = view.names()
        for quantity in quantities:
            for body in bodies:
                new = g4studytypes.series_for(result, quantity, body)
                app = page(None, result, quantity, body)
                old = old_series_for(result, quantity, body)
                totals["pairs"] += 1
                if new != app:
                    totals["page and study types differ"] += 1
                    rows.append((name, quantity, body, new, app))
                if new != old:
                    totals["moved"] += 1
        for goal in study.goals:
            for body in (goal.where or bodies):
                new = g4studytypes.series_for(result, goal.quantity, body,
                                              goal.reduce)
                app = page(None, result, goal.quantity, body, goal.reduce)
                totals["study goals (body)"] += 1
                if new != app:
                    goal_rows.append((name, goal.quantity, body, new, app))
    say(f"  {totals['pairs']} (quantity, body) pairs over the runs "
        f"({time.time() - started:.0f} s)")
    say(f"  this milestone moved the study types' pick in "
        f"{totals['moved']} of them")
    say(f"  the page and the study types pick differently in "
        f"{totals['page and study types differ']}:")
    for name, quantity, body, new, app in rows[:12]:
        say(f"    {name} {quantity}@{body}: study types {new!r}, page {app!r}")
    if len(rows) > 12:
        say(f"    ... and {len(rows) - 12} more; by quantity: "
            f"{dict(Counter(r[1] for r in rows).most_common(12))}")
    say(f"  the files' own goals ({totals['study goals (body)']} goal bodies): "
        f"{len(goal_rows)} picked differently")
    for row in goal_rows[:6]:
        say(f"    {row}")


# ---------------------------------------------------------------------------
def state_of(study):
    """What a study is, as its file would say it, and its resolver's claims."""
    data = study.to_dict()
    owners = sorted((str(k), str(v)) for k, v in
                    getattr(study, "_owners", {}).items())
    return json.dumps(data, sort_keys=True, default=str), owners


def W2():
    say("\nW2  a goal on mesh_deficit added, resolved, taken away and resolved "
        "again, as the app does: the study against the one never touched")
    cases = [("28_coupled_pin", "Fuel", "one engine meshes it"),
             ("wall_study", "Lower", "one engine meshes it"),
             ("01_msr", "Core", "nothing meshes it")]
    for name, body, what in cases:
        folder = "studies" if name[:2].isdigit() else os.path.join("examples",
                                                                   "engines")
        path = os.path.join(ROOT, folder, name + ".json")
        study, spec, view = opened(path)
        study.resolve(view)
        untouched, untouched_owners = state_of(study)
        goal = g4study.Goal(ask=f"mesh_deficit in {body}",
                            quantity="mesh_deficit", where=[body])
        study.goals.append(goal)
        study.resolve(view)
        during = [o for o in study.open if o.quantity == "mesh_deficit"]
        claimed = [k for k in getattr(study, "_owners", {})
                   if k[0] == "mesh_deficit"]
        study.goals.remove(goal)
        study.resolve(view)
        after, after_owners = state_of(study)
        left = [o for o in study.open if o.quantity == "mesh_deficit"]
        say(f"  {name} {body} ({what}): with the goal - questions "
            f"{[(o.where, o.blocking) for o in during]}, claims {claimed}; "
            f"taken away - the file {'the same' if after == untouched else 'DIFFERS'}, "
            f"claims {'the same' if after_owners == untouched_owners else 'DIFFER'}, "
            f"questions left {[(o.where, o.answered()) for o in left]}")
        if after != untouched:
            a, b = json.loads(untouched), json.loads(after)
            for key in sorted(set(a) | set(b)):
                if a.get(key) != b.get(key):
                    say(f"      {key}: {short(a.get(key), 150)} -> {short(b.get(key), 150)}")
        # And saved with the goal, reopened, the goal taken away.
        study.goals.append(g4study.Goal(ask=f"mesh_deficit in {body}",
                                        quantity="mesh_deficit", where=[body]))
        study.resolve(view)
        work = tempfile.mkdtemp(prefix="repro_review5_")
        saved = os.path.join(work, "with_goal.json")
        study.save(saved, spec)
        again, spec2, view2 = opened(saved)
        again.goals = [g for g in again.goals if g.quantity != "mesh_deficit"]
        again.resolve(view2)
        left = [o for o in again.open if o.quantity == "mesh_deficit"]
        said = [n for n in again.notes if "mesh_deficit" in n]
        say(f"      saved with it, reopened, taken away: questions left "
            f"{[(o.where, o.answered()) for o in left]}; notes {short(said, 150)}")


# ---------------------------------------------------------------------------
def W3():
    say("\nW3  wall_study's meshing engine asked before the clock (as shipped), "
        "per step, and only after the clock ('post'), with a goal on "
        "mesh_deficit@Lower: the recorded signal's samples, what the study "
        "type makes of the goal, and what the study snapshot names")
    import g4studytypes
    import study_snapshot
    path = os.path.join(ROOT, "examples", "engines", "wall_study.json")
    for usage in ("per_step", "precompute", "post"):
        study, spec, view = opened(path)
        for use in study.engine_uses:
            if use.engine == "meshfem":
                use.usage = usage
                if usage != "per_step":
                    use.produces = [q for q in use.produces
                                    if q != "temperature"] or ["energy_balance"]
        study.goals = []            # the file's own goals read its temperature
        study.goals.append(g4study.Goal(ask="mesh_deficit in Lower",
                                        quantity="mesh_deficit",
                                        where=["Lower"]))
        study.resolve(view)
        try:
            plan = g4compile.compile_study(study, spec)
            if not plan.ready():
                say(f"  {usage}: not ready - {short('; '.join(plan.problems + plan.unavailable), 200)}")
                continue
            result = plan.run()
        except Exception as error:
            say(f"  {usage}: raised {type(error).__name__}: {short(error, 200)}")
            continue
        name = g4studytypes.series_for(result, "mesh_deficit", "Lower")
        series = result.data.get(name, []) if name else []
        nan = sum(1 for v in series if not (isinstance(v, float) and math.isfinite(v)))
        say(f"  {usage}: signal {name!r}, {len(series)} samples, {nan} not a "
            f"number; first {series[:1]}, last {series[-1:]}; "
            f"invalid_signals names it: {name in getattr(result, 'invalid_signals', ())}")
        bad = study_snapshot.nonfinite(result)
        say(f"      the snapshot's not-a-number list: "
            f"{ {k: v for k, v in bad.items() if 'mesh_deficit' in k} or 'nothing of it'}")
        goal = study.goals[-1]
        say(f"      g4studytypes.goal_value: final {g4studytypes.goal_value(result, goal)!r}, "
            f"max {g4studytypes.goal_value(result, goal, how='max')!r}; "
            f"result.final {result.final(name) if name else None!r}")


# ---------------------------------------------------------------------------
def W4():
    say("\nW4  the results page's field tint: every quantity it offers "
        "(`_tintable`, read from the recorded names by `_quantity_of`), on "
        "every body, read by the page's `_series_for` - against the study "
        "types' delimited `series_for`. Runs 01 and 07 as shipped")
    import g4studytypes
    import g4interview
    page_reads, whose = page_matcher()
    say(f"  the page reads by {whose}")
    for name in ("01_msr", "07_solid_state"):
        study, spec, view = opened(os.path.join(ROOT, "studies", name + ".json"))
        result = g4compile.compile_study(study, spec).run()
        # What the page offers to tint by, asked of the page itself
        # (`SystemFlow._tintable`, with only the result it reads), on the
        # bodies it tints (`view.filled()`).
        from types import SimpleNamespace
        offered = g4interview.SystemFlow._tintable(SimpleNamespace(result=result))
        bodies = [r.name for r in view.filled()]
        wrong = []
        for quantity in sorted(offered):
            for body in bodies:
                page = page_reads(None, result, quantity, body)
                right = g4studytypes.series_for(result, quantity, body)
                if page != right:
                    wrong.append((quantity, body, page, right,
                                  result.final(page) if page else None))
        say(f"  {name}: {len(offered)} quantities offered to tint by, "
            f"{len(bodies)} bodies; the page reads another quantity in "
            f"{len(wrong)}:")
        for quantity, body, page, right, value in wrong:
            say(f"    tint by {quantity!r}: {body} is coloured by {page!r} "
                f"(final {value!r}); the study types read {right!r}")


# ---------------------------------------------------------------------------
def W5(parent_root=None):
    say("\nW5  the route, not the result: is the transport handed the same "
        "model with the volume measured before it as without? The model.xml "
        "each of check_two_descriptions' runs handed OpenMC, against the one "
        "built from the same request in WSL's OpenMC Python by this commit's "
        "bridge without the volume step, after it (a miss, then a hit), and by "
        "the parent's bridge, which has no volume step. Needs the solver "
        "tier's check_two_descriptions to have run in this tree.")
    import g4native
    work = Path(ROOT) / "tests" / "openmc_wsl" / "two_descriptions"
    runs = sorted((p for p in work.glob("openmc_*") if p.is_dir()),
                  key=lambda p: p.stat().st_mtime)
    if not runs:
        say(f"  no runs under {work}")
        return
    parent_root = parent_root or os.environ.get("REVIEW5_PARENT")
    say(f"  {len(runs)} runs of the check under {work}")
    handed = []
    for run in runs:
        try:
            response = json.loads((run / "response.json").read_text(encoding="utf-8"))
            line = (response.get("provenance") or {}).get("cells of Fuel", "")
        except Exception as error:
            line = f"(no response: {error})"
        model = run / "model.xml"
        digest = (hashlib.sha256(model.read_bytes()).hexdigest()[:16]
                  if model.is_file() else "none")
        handed.append((run, digest, line))
        say(f"    {run.name}: transport model {digest}; {short(line, 120)}")
    first = handed[0][0]
    payload = json.loads((first / "request.json").read_text(encoding="utf-8"))
    python = payload["options"].get("container_python", "python3")
    distribution = payload["options"].get("distribution", "Ubuntu-24.04")
    scratch = Path(tempfile.mkdtemp(prefix="review5_w5_", dir=work.parent))

    def build(root, measure, name, cache):
        out = scratch / f"{name}.xml"
        argv = ["wsl.exe", "-d", distribution, "--", python,
                g4native.wsl_path(Path(__file__).resolve()), "W5-model",
                g4native.wsl_path(Path(root).resolve()),
                g4native.wsl_path(first / "request.json"),
                g4native.wsl_path(out), "1" if measure else "0",
                g4native.wsl_path(cache)]
        done = subprocess.run(argv, capture_output=True, text=True, timeout=900)
        tail = (done.stdout + done.stderr).strip().splitlines()[-2:]
        if not out.is_file():
            say(f"    {name}: not built - {short(' | '.join(tail), 200)}")
            return None
        digest = hashlib.sha256(out.read_bytes()).hexdigest()[:16]
        say(f"    {name}: {digest}   ({short(' | '.join(tail), 150)})")
        return out.read_bytes()

    cache = scratch / "cache"
    built = OrderedDict()
    built["this commit, no volume step"] = build(ROOT, False, "a_novolume", scratch / "c0")
    built["this commit, after measuring (a miss)"] = build(ROOT, True, "b_miss", cache)
    built["this commit, after the cache (a hit)"] = build(ROOT, True, "c_hit", cache)
    if parent_root:
        built["the parent, no volume step exists"] = build(parent_root, False,
                                                           "d_parent", scratch / "c1")
    for run, _digest, _line in handed:
        model = run / "model.xml"
        if model.is_file():
            built[f"handed to OpenMC in {run.name}"] = model.read_bytes()
    reference = next(iter(built.values()))
    for label, data in built.items():
        same = data == reference if data is not None else None
        say(f"  {label:48s} {'the same bytes' if same else 'DIFFERENT' if same is False else 'not built'}")
        if same is False and reference is not None:
            a, b = reference.decode().splitlines(), data.decode().splitlines()
            for i, (x, y) in enumerate(zip(a, b)):
                if x != y:
                    say(f"      first difference, line {i + 1}: {short(x, 100)} | {short(y, 100)}")
                    break


PROBES = OrderedDict([("W1", W1), ("W2", W2), ("W3", W3), ("W4", W4),
                      ("W5", W5)])


def main(argv):
    say(f"repro_stage6b_review5 on {ROOT}")
    engines = "--engines" in argv
    for name in [a for a in argv if a in PROBES] or list(PROBES):
        try:
            PROBES[name](engines) if name == "W1" else PROBES[name]()
        except Exception:
            say(f"  {name} stopped:\n" + traceback.format_exc())


if __name__ == "__main__":
    main(sys.argv[1:])
