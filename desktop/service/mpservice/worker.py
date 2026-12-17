"""
The run worker: one detached process per run folder.

    python -I -B desktop/service/mpworker_main.py <run folder>

What the old app's RunDialog does around a run (g4interview.py l.3730-3939),
without a window:

    plan  = g4compile.compile_study(study, spec, runtime)      (SystemFlow.plan)
    refused unless plan.ready(): "sound but this machine is missing", or the
          problems, as SystemFlow._run says them (l.1657-1673)
    outcome = g4studytypes.run_study(study, spec, runtime=plan.runtime_config,
                                     log=..., cancel=...)        (RunDialog._work)
    best  = outcome.best(); its result; a stopped run is saved with
          `cancelled` kept                                        (_finished)
    g4runfile.save(run's own plan, result, folder, within)       (_save_to)

The run's study is the snapshot in <run>/study.json, read with Study.load.
The core runs from its own folder, as it does for the old app and its own
tests (relative engine connections), with the service's process fence on
while the fence setting is on: no solver, worker, WSL, Docker or git is
started. Then the record's commit is read from the core's .git files instead
of `git rev-parse` / `git status` (g4runfile.app_commit), and whether the
tracked files differ is said as not known.
"""

import json
import os
import sys
import threading
import traceback

from . import core, runs
from .texts import app


class Worker:
    def __init__(self, folder):
        self.folder = os.path.abspath(folder)
        self.lock = threading.Lock()
        self.status = runs.read_json(os.path.join(self.folder, runs.STATUS)) or {}
        self.status.update({"schema": runs.SCHEMA, "version": runs.VERSION,
                            "pid": os.getpid(), "heartbeat": runs.now()})
        self.status.setdefault("started", runs.now())
        self.lines = 0
        self.done_runs = 0
        self.stop_beat = threading.Event()

    # -- what is written as it goes ------------------------------------------
    def write(self, **changes):
        with self.lock:
            self.status.update(changes)
            self.status["heartbeat"] = runs.now()
            runs.write_json(os.path.join(self.folder, runs.STATUS), self.status)

    def beat(self):
        while not self.stop_beat.wait(2.0):
            try:
                self.write()
            except OSError:
                pass

    def log(self, text, source="core"):
        entry = {"line": self.lines, "time": runs.now(), "text": str(text), "source": source}
        self.lines += 1
        with self.lock:
            with open(os.path.join(self.folder, runs.LOG), "a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def cancelled(self):
        return os.path.exists(os.path.join(self.folder, runs.CANCEL))

    # -- the run -------------------------------------------------------------
    def run(self):
        threading.Thread(target=self.beat, daemon=True).start()
        try:
            self.write(state="starting")
            core.boot()
            with core.core_call():
                self._run()
        except Exception as error:
            self.log(f"{type(error).__name__}: {error}", "worker")
            self.write(state="failed", finished=runs.now(),
                       error={"key": None, "text": f"{type(error).__name__}: {error}",
                              "source": "core", "from": "the worker"},
                       trace=traceback.format_exc())
        finally:
            self.stop_beat.set()

    def _run(self):
        import g4compile
        import g4runfile
        import g4study
        import g4studytypes
        mark = len(core.PROBES)
        study = g4study.Study.load(os.path.join(self.folder, runs.STUDY))
        spec = study.spec()
        from . import model
        expected = model.executor_runs(study)
        # Every engine works inside this run's folder: <run>/work, as the
        # core's own long-run driver directs it (tests/run_krusty_free_run.py
        # l.333, 452: use.params["workdir"] = <out>/work). A bridge's default
        # is "engine_runs" relative to the working folder, and a shipped
        # study may name one relative to it ("tests/calculix_validation") -
        # both would be inside the core's folder.
        work = os.path.join(self.folder, "work")
        os.makedirs(work, exist_ok=True)
        os.environ["MPSERVICE_WORKDIR"] = work
        overrides = []
        for use in study.engine_uses:
            overrides.append({"engine_use": use.id, "was": use.params.get("workdir"), "now": work})
            use.params["workdir"] = work
        self.write(title=study.title, study_type=study.study_type, ask=_ask_of(study),
                   runs_total=expected["total"], runs_total_is=expected["total_is"],
                   runs_expected=expected, runs_counted_by_core=study.run_count(),
                   fence=core.fence_enabled(), fence_mode=core.fence_mode(),
                   workdir=work, workdir_overrides=overrides)
        if study.study_type == "regression" and not any(
                h.kind == "baseline" and h.path for h in study.have):
            # g4studytypes._regression writes baseline.json into the working
            # folder when none is given (l.2282-2287); here that is the core's.
            self.write(state="failed", finished=runs.now(),
                       error=app("run.regression_needs_baseline"))
            return
        self.write(state="compiling")
        plan = g4compile.compile_study(study, spec, spec.config if spec else None)
        refused = [p for p in core.probes_since(mark) if not p["allowed"]]
        if not plan.ready():
            fenced = bool(refused)
            wired = plan.wired()
            if wired and plan.unavailable:
                head = app("C4.sound_but_missing")
            else:
                head = app("C4.not_yet")
            lines = [{"key": None, "text": p, "source": "core", "from": "g4compile.RunPlan"}
                     for p in plan.problems + plan.unavailable]
            for line in lines:
                self.log(line["text"])
            self.write(state="failed", finished=runs.now(), error=head, reasons=lines,
                       fenced=fenced, refused_starts=refused,
                       fenced_says=app("run.fenced") if fenced else None)
            return
        # what is known before the clock starts, said as it is
        for line in plan.describe():
            self.log(f"compiled: {line}", "core")
        s = study.schedule
        self.log(f"clock: {s.get('t_start', 0.0):g} s to {s.get('t_end', 3600.0):g} s, macro step "
                 f"{s.get('dt', 60.0):g} s, integrator {s.get('integrator', 'ros2')}", "worker")
        self.log(f"runs: {expected['total']} ({expected['total_is'].replace('_', ' ')}), "
                 f"by {expected['from']}", "worker")
        self.write(state="running", runs_done=0)
        self._count_trials(g4studytypes)
        outcome = g4studytypes.run_study(study, spec, runtime=plan.runtime_config,
                                         log=lambda line: self.log(line),
                                         cancel=self.cancelled)
        self.write(state="saving", runs_done=self.done_runs)
        best = outcome.best()
        self._write_study_result(outcome, study, spec)
        stopped = self.cancelled()
        if best is None:
            self.log("No run produced an answer.", "worker")
            self.write(state="cancelled" if stopped else "failed", finished=runs.now(),
                       error=app("run.no_answer"),
                       reasons=[{"key": None, "text": line, "source": "core",
                                 "from": "g4studytypes.StudyResult.describe"}
                                for line in outcome.describe()])
            return
        # The run a many-run answer speaks of (its headline): the one whose
        # first goal's value is the worst against its limit - the largest,
        # or the smallest where the limit is a floor - not merely the first
        # that finished (StudyResult.best). Saved as the run; the others of
        # a study of at most SAVE_EACH runs are saved beside it.
        best, rule = _headline_run(outcome, study, spec, best)
        ran = best.plan          # the run's own plan, as RunDialog._save_to hands it
        within = (g4runfile.within_of(best.label, best.assignments, plan)
                  if len(outcome.runs) > 1 else None)
        if core.fence_enabled():
            # git is never started by the service, in either fence mode
            g4runfile.app_commit = read_only_commit
        saved = g4runfile.save(ran, best.result, os.path.join(self.folder, runs.SAVED), within)
        self.log(saved.said, "core")
        others = []
        good = [r for r in outcome.runs if r.ok()]
        if 1 < len(good) <= SAVE_EACH:
            for index, other in enumerate(outcome.runs):
                if not other.ok():
                    continue
                folder = os.path.join(self.folder, runs.SAVED_RUNS, f"{index:03d}")
                g4runfile.save(other.plan, other.result, folder,
                               g4runfile.within_of(other.label, other.assignments, plan))
                others.append({"index": index, "label": other.label, "folder": folder,
                               "headline": other is best})
        _write_assumptions(self.folder, study, spec, plan)
        cancelled = bool(best.result.cancelled) or stopped
        self.write(state="cancelled" if cancelled else "done", finished=runs.now(),
                   saved=saved.folder, saved_label=best.label if len(outcome.runs) > 1 else None,
                   saved_runs=others, headline_rule=rule if len(outcome.runs) > 1 else None,
                   runs_done=self.done_runs, summary=list(outcome.describe()),
                   headline=_headline(study, spec, best.result),
                   spark=_spark(study, spec, best.result))

    def _count_trials(self, g4studytypes):
        """Runs done: each trial as it returns, and each model run an
        executor makes outside a trial (the converge restart check's two
        halves call RunPlan.run themselves) - the executors log a count only
        for trials run side by side. Each trial's start and end is logged
        with its label. And one trial at a time (the trial_workers setting):
        Runner.workers would use every core."""
        import g4compile
        worker = self
        original = g4studytypes.Runner.trial
        limit = int(os.environ.get("MPSERVICE_TRIAL_WORKERS", "1") or 1)
        inside = [0]

        def trial(runner, label, *args, **kwargs):
            worker.log(f"trial {label}: started", "worker")
            inside[0] += 1
            try:
                run = original(runner, label, *args, **kwargs)
            finally:
                inside[0] -= 1
            worker.done_runs += 1
            worker.log(f"trial {label}: " + ("finished" if run.ok() else f"did not finish - {run.error}"),
                       "worker")
            worker.write(runs_done=worker.done_runs, last_run=run.label,
                         last_run_ok=run.ok())
            return run
        g4studytypes.Runner.trial = trial
        model_run = g4compile.RunPlan.run

        def run(plan, *args, **kwargs):
            result = model_run(plan, *args, **kwargs)
            if not inside[0]:
                worker.done_runs += 1
                worker.log("a model run outside a trial: finished", "worker")
                worker.write(runs_done=worker.done_runs)
            return result
        g4compile.RunPlan.run = run
        workers = g4studytypes.Runner.workers
        g4studytypes.Runner.workers = lambda runner, jobs: min(workers(runner, jobs), limit)

    def _write_study_result(self, outcome, study, spec):
        """What the study made of its runs - kept by the core in memory only."""
        import g4studytypes
        regions = [r.name for r in spec.region_list() if r.mixture] if spec else []
        rows = []
        for index, run in enumerate(outcome.runs):
            goals = []
            for number, goal in enumerate(study.goals):
                entry = {"goal": goal.id or f"#{number}", "quantity": goal.quantity}
                if run.ok():
                    for how in ("final", "max", "min"):
                        try:
                            entry[how] = g4studytypes.goal_value(run.result, goal, regions, how=how)
                        except Exception:
                            entry[how] = None
                    try:
                        entry["body"] = g4studytypes.goal_body(run.result, goal, regions)
                    except Exception:
                        entry["body"] = None
                goals.append(entry)
            rows.append({"index": index, "label": run.label, "assignments": run.assignments,
                         "ok": run.ok(), "error": run.error,
                         "cancelled": bool(getattr(run.result, "cancelled", False)),
                         "goals": goals})
        best = outcome.best()
        data = {"schema": "mpservice.study_result", "version": 1,
                "study_type": outcome.study_type, "summary": list(outcome.summary),
                "describe": list(outcome.describe()), "answer": _plain(outcome.answer),
                "estimates": [_estimate(e) for e in outcome.estimates],
                "runs": rows, "best": best.label if best else None,
                "regions": regions,
                "vary": [v.to_dict() for v in study.vary]}
        runs.write_json(os.path.join(self.folder, runs.STUDY_RESULT), _plain(data))


def _plain(value):
    """JSON-safe: non-finite floats as strings, tuples as lists, sets sorted."""
    import math
    if isinstance(value, float):
        return value if math.isfinite(value) else ("nan" if value != value else
                                                   ("inf" if value > 0 else "-inf"))
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, set):
        return sorted(_plain(v) for v in value)
    if value is None or isinstance(value, (bool, int, str)):
        return value
    return str(value)


def _estimate(estimate):
    """A g4qualify.Estimate as data: each error source kept apart."""
    out = {"quantity": estimate.quantity, "region": estimate.region, "value": estimate.value,
           "discretisation": estimate.discretisation, "statistical": estimate.statistical,
           "parametric": estimate.parametric, "omitted": list(estimate.omitted),
           "dominant": estimate.dominant(), "resolved": estimate.resolved(),
           "space": estimate.space(), "balanced": estimate.balanced(),
           "restart_difference": estimate.restart_difference,
           "incomplete_ladders": list(estimate.incomplete_ladders),
           "notes": list(estimate.notes), "describe": estimate.describe(), "ladders": []}
    for ladder in estimate.ladders:
        out["ladders"].append({
            "target": ladder.knob.target, "levels": list(ladder.knob.ordered()),
            "values": list(ladder.values), "h": list(ladder.h), "order": ladder.order,
            "used_order": ladder.used_order, "assumed_order": ladder.assumed_order,
            "extrapolated": ladder.extrapolated, "band": ladder.band,
            "asymptotic": ladder.asymptotic(), "describe": ladder.describe()})
    return out


SAVE_EACH = 12      # a study of at most this many runs keeps every run's record


def _headline_run(outcome, study, spec, first):
    """(the run a many-run answer's headline speaks of, its rule): the run
    whose first goal's value (g4studytypes.goal_value) is the largest, or
    the smallest where the goal's limit is a floor; the first good run where
    there is one run, no goal, or no value."""
    import g4study
    import g4studytypes
    good = [r for r in outcome.runs if r.ok()]
    if len(good) < 2 or not study.goals:
        return first, None
    goal = study.goals[0]
    bodies = [r.name for r in spec.region_list() if r.mixture] if spec else []
    try:
        judged = g4study.goal_limit(goal).judged
    except Exception:
        judged = None
    lowest = judged is not None and judged.compare == "min"
    scored = []
    for run in good:
        try:
            value = g4studytypes.goal_value(run.result, goal, bodies)
        except Exception:
            value = None
        if isinstance(value, (int, float)):
            scored.append((value, run))
    if not scored:
        return first, None
    pick = (min if lowest else max)(scored, key=lambda pair: pair[0])[1]
    return pick, ("lowest" if lowest else "highest")


def _write_assumptions(folder, study, spec, plan):
    """The zeros the run's answer stands on and the goals nothing drives,
    as the contract says them (model.assumptions / nothing_drives), into
    <run>/assumptions.json - result.open reads them; written once."""
    from . import model
    try:
        # the model card's own source (model.zero_lines): a zero the study feeds is none
        zeros = model.zero_lines(study, plan)
        ids = [g.id for g in study.goals]

        def ref_of(goal):
            index = study.goals.index(goal)
            return goal.id if goal.id and ids.count(goal.id) == 1 and not goal.id.startswith("#") else f"#{index}"
        filled = [r.name for r in spec.region_list() if r.mixture] if spec else []
        data = {"assumptions": model.assumptions(study, plan, zeros, ref_of, filled),
                "warnings": model.nothing_drives(study, plan, zeros, ref_of, filled)}
    except Exception as error:
        data = {"refused": f"{type(error).__name__}: {error}"}
    runs.write_json(os.path.join(folder, "assumptions.json"), data)


def _ask_of(study):
    """The study's sentence: its first goal's ask, else the one a draft
    held before its first goal (the interview state)."""
    if study.goals and study.goals[0].ask:
        return study.goals[0].ask
    held = (getattr(study, "unknown", None) or {}).get("multiphysics_desktop") or {}
    return held.get("pending_ask") or study.title


def _headline(study, spec, result):
    """The first goal's answer, for a run list's row: its line in the
    core's words, its value (g4studytypes.goal_value), unit, and whether it
    passed its limit - read once, when the run finishes, so a list of runs
    never loads a saved run."""
    from . import results
    if not study.goals:
        return None
    goal = study.goals[0]
    bodies = [r.name for r in spec.region_list() if r.mixture] if spec else []
    ids = [g.id for g in study.goals]
    ref = goal.id if goal.id and ids.count(goal.id) == 1 else "#0"
    try:
        answer = results.goal_answer(result, goal, bodies, ref)
    except Exception as error:      # said, never raised: the run is saved
        return {"goal": ref, "refused": f"{type(error).__name__}: {error}"}
    return {"goal": ref, "describe": answer["describe"], "value": answer.get("value"),
            "unit": answer.get("unit"), "passed": answer.get("passed"),
            "body": answer.get("value_body")}


SPARK_POINTS = 24


def _spark(study, spec, result):
    """The first goal's course over the run, for a list row's small curve:
    the signal of the body its value speaks of (else its first body), at
    most SPARK_POINTS samples kept as result.series keeps them (first, last,
    each bucket's least and greatest), its unit, and the limit judging it."""
    from . import results
    headline = _headline(study, spec, result)
    if not headline or "refused" in headline:
        return None
    goal = study.goals[0]
    bodies = [r.name for r in spec.region_list() if r.mixture] if spec else []
    try:
        answer = results.goal_answer(result, goal, bodies, headline["goal"])
    except Exception:
        return None
    rows = [r for r in answer["bodies"] if r.get("signal") and "missing" not in r]
    row = next((r for r in rows if r["body"] == answer.get("value_body")), rows[0] if rows else None)
    if row is None:
        return None
    name = row["signal"]
    start = result.waiting.get(name, 0)
    t, v, _kept = results.decimate(result.t[start:], result.data[name][start:], SPARK_POINTS)
    judged = (answer.get("limit") or {}).get("judged") or {}
    return {"t": t, "v": v, "unit": answer.get("unit"), "body": row["body"], "signal": name,
            "limit": judged.get("value") if judged else None}


def git_folders(root):
    """The folder holding the core's HEAD and the folder holding its refs. In a
    plain checkout both are root/.git. In a git worktree, .git is a file naming
    the worktree's own folder ("gitdir: ..."), whose commondir file names the
    shared folder with the branches and packed-refs."""
    git = os.path.join(root, ".git")
    if not os.path.isfile(git):
        return git, git
    with open(git, encoding="utf-8") as handle:
        line = handle.read().strip()
    if not line.startswith("gitdir:"):
        raise OSError(f"{git} names no gitdir")
    own = os.path.normpath(os.path.join(root, line.split(":", 1)[1].strip()))
    common = own
    if os.path.isfile(os.path.join(own, "commondir")):
        with open(os.path.join(own, "commondir"), encoding="utf-8") as handle:
            common = os.path.normpath(os.path.join(own, handle.read().strip()))
    return own, common


def read_only_commit():
    """g4runfile.app_commit's commit, read from the core's .git files - no
    git process, no lock in the core's repository. Whether its tracked files
    differ is not asked (`git status` is not run), and is said so."""
    root = core.CORE or core.core_path()
    try:
        git, common = git_folders(root)
        with open(os.path.join(git, "HEAD"), encoding="utf-8") as handle:
            head = handle.read().strip()
        commit = head
        if head.startswith("ref:"):
            ref = head.split(":", 1)[1].strip()
            path = os.path.join(common, *ref.split("/"))
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as handle:
                    commit = handle.read().strip()
            else:
                commit = ""
                with open(os.path.join(common, "packed-refs"), encoding="utf-8") as handle:
                    for line in handle:
                        parts = line.split()
                        if len(parts) == 2 and parts[1] == ref:
                            commit = parts[0]
    except OSError as error:
        return {"commit": "unknown", "changed": None,
                "said": f"the app's commit is not known here: {error}"}
    if len(commit) != 40:
        return {"commit": "unknown", "changed": None,
                "said": "the app's commit is not known here: its HEAD could not be read"}
    return {"commit": commit, "changed": None,
            "said": "whether the app's files differ from that commit is not known: the desktop "
                    "worker read the commit from the repository's files and ran no git status"}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1:
        print("usage: mpworker_main.py <run folder>", file=sys.stderr)
        return 2
    Worker(argv[0]).run()
    return 0
