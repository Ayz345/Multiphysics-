"""
The service half of the Run station: a run folder, the detached worker that
fills it, and reading it back.

A run folder holds:

    study.json        the study as it stood when the run was started - the
                      bytes Study.save would write, written without touching
                      the open study (Study.save marks the session's domains
                      as stated)
    status.json       the worker's state, rewritten whole (temp + replace):
                      starting / compiling / running / saving / done / failed
                      / cancelled; a reader adds "interrupted" for a worker
                      that is gone
    log.jsonl         every line the core's executors `log`, with wall time
    cancel            present: stop (polled by the executors' `cancel`)
    saved/            the run as g4runfile.save writes it (run.json, ...)
    study_result.json what the study made of its runs (StudyResult), which
                      the core keeps only in memory: summary, answer,
                      estimates, and each run's label, assignments, error and
                      goal values - the service's own file
    worker.log        the worker process's stdout/stderr

The worker outlives the window and the service: it is its own detached
process, at below-normal priority on Windows.
"""

import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time

from . import core
from .session import ServiceError, absolute
from .texts import TEXTS, app

SCHEMA = "mpservice.run_status"
VERSION = 1
STATUS = "status.json"
LOG = "log.jsonl"
CANCEL = "cancel"
STUDY = "study.json"
SAVED = "saved"
SAVED_RUNS = "saved_runs"
STUDY_RESULT = "study_result.json"
WORKER_LOG = "worker.log"
PID = "worker.pid"
FINAL = ("done", "failed", "cancelled")
STATES = ("starting", "compiling", "running", "saving") + FINAL
STALE_HEARTBEAT = 120.0      # s: a live worker beats every 2 s
WORKER = os.path.join(core.SERVICE_ROOT, "mpworker_main.py")
_started = []


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="milliseconds")


def write_json(path, data):
    part = path + ".part"
    with open(part, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=1, ensure_ascii=False, allow_nan=False)
    for _try in range(50):
        try:
            os.replace(part, path)
            return
        except PermissionError:          # a reader has it open on Windows
            time.sleep(0.02)
    os.replace(part, path)


def read_json(path):
    for _try in range(25):
        try:
            with open(path, encoding="utf-8") as handle:
                return json.load(handle)
        except FileNotFoundError:
            return None
        except (PermissionError, ValueError):
            time.sleep(0.02)
    return None


def slug(title):
    text = re.sub(r"[^A-Za-z0-9]+", "-", str(title or "study")).strip("-").lower()
    return (text or "study")[:40]


def free_disk(path):
    probe = path
    while probe and not os.path.exists(probe):
        parent = os.path.dirname(probe)
        if parent == probe:
            break
        probe = parent
    try:
        usage = shutil.disk_usage(probe or os.path.expanduser("~"))
    except OSError:
        return None
    return {"path": probe, "free_bytes": usage.free, "total_bytes": usage.total,
            "drive": os.path.splitdrive(os.path.abspath(probe))[0] or "/"}


# ---------------------------------------------------------------------------
# is the worker there
# ---------------------------------------------------------------------------

def pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = wintypes.HANDLE
        handle = kernel.OpenProcess(0x1000, False, pid)   # QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5          # access denied: it exists
        try:
            code = wintypes.DWORD()
            if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == 259                     # STILL_ACTIVE
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _seconds_since(stamp):
    try:
        then = datetime.datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return None
    return (datetime.datetime.now().astimezone() - then).total_seconds()


def status(folder):
    """status.json as the worker wrote it, with `interrupted` where the
    worker is gone (its pid is not alive) or silent (no heartbeat for
    STALE_HEARTBEAT s) while its state is not final - the service's rule."""
    folder = absolute(folder)
    data = read_json(os.path.join(folder, STATUS))
    if data is None:
        raise ServiceError("no_run", {"key": "run.none", "source": "app",
                                      "text": f"{folder} holds no run status."})
    data = dict(data)
    data["folder"] = folder
    data["cancel_requested"] = os.path.exists(os.path.join(folder, CANCEL))
    if data.get("pid") is None:
        try:
            with open(os.path.join(folder, PID), encoding="utf-8") as handle:
                data["pid"] = int(handle.read().strip())
        except (OSError, ValueError):
            pass
    if data.get("state") not in FINAL:
        alive = pid_alive(data.get("pid"))
        quiet = _seconds_since(data.get("heartbeat"))
        if not alive or (quiet is not None and quiet > STALE_HEARTBEAT):
            data["state_written"] = data.get("state")
            data["state"] = "interrupted"
            data["interrupted"] = (app("run.interrupted.gone") if not alive else
                                   app("run.interrupted.silent", seconds=f"{quiet:.0f}", count=int(round(quiet))))
    data["disk"] = free_disk(folder)
    # the state as a phase the screen names by key, and a failure said
    # plainly first, the core's own words kept in `error`
    data["phase"] = {"id": data.get("state"), "label": app(f"run.phase.{data.get('state')}")
                     if f"run.phase.{data.get('state')}" in TEXTS else None}
    if data.get("state") == "failed":
        error = data.get("error") or {}
        if isinstance(error, dict) and error.get("source") == "app":
            data["error_plain"] = error
        elif data.get("fenced") or "not exercised by the desktop service" in str(error.get("text", "")):
            data["error_plain"] = app("run.failed.fenced")
        else:
            data["error_plain"] = app("run.failed.plain")
    return data


# ---------------------------------------------------------------------------
# starting one
# ---------------------------------------------------------------------------

def _snapshot(session, path):
    """The study as Study.save would write it (g4study.py l.2875-2892),
    without Study.save's side effect on the open study (`_now_stated`)."""
    from .session import write_study
    session._store_interview()
    with core.core_call():
        write_study(session.study, session.spec, path)


def _inside_core(path):
    root = os.path.normcase(os.path.abspath(core.CORE or core.core_path()))
    path = os.path.normcase(os.path.abspath(path))
    return path == root or path.startswith(root + os.sep)


def start(session, folder=None, root=None):
    """Snapshot the study into a new run folder and start a worker on it."""
    study = session.study
    if not session.body_names():
        raise ServiceError("nothing_to_run", {"key": "run.no_bodies", "source": "app",
                                              "text": "There is no part to run."})
    if study.goals and not session.resolved:
        raise ServiceError("not_resolved", {"key": "run.not_resolved", "source": "app",
                                            "text": "Work out the model first (C0): the resolver's "
                                                    "answer is not current."})
    from . import thoughtedit
    with core.core_call():
        identical = thoughtedit.scan_refusal(session)
    if identical:
        # a scan whose runs would all carry the same inputs
        raise ServiceError("identical_runs", identical)
    if folder:
        folder = absolute(folder)
        root_from = "folder"
        if os.path.exists(folder) and (not os.path.isdir(folder) or os.listdir(folder)):
            raise ServiceError("folder_not_empty", {"key": "run.folder_not_empty", "source": "app",
                                                    "text": f"{folder} already holds something: a run "
                                                            "is started in an empty folder."})
    else:
        base = absolute(root) if root else core.SETTINGS.get("runs_root") or core.default_runs_root()
        root_from = "root" if root else core.SETTINGS.get("runs_root_from", "default")
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        name = f"{stamp}-{slug(study.title)}"
        folder = os.path.join(base, name)
        number = 2
        while os.path.exists(folder):
            folder = os.path.join(base, f"{name}-{number}")
            number += 1
    if _inside_core(folder):
        raise ServiceError("inside_core", {"key": "error.inside_core", "source": "app",
                                           "text": f"{folder} is in the physics program's folder; "
                                                   "it cannot be written to."})
    os.makedirs(folder, exist_ok=True)
    _snapshot(session, os.path.join(folder, STUDY))
    from . import model
    with core.core_call():
        expected = model.executor_runs(study)
    total = expected["total"]
    write_json(os.path.join(folder, STATUS), {
        "schema": SCHEMA, "version": VERSION, "state": "starting", "pid": None,
        "started": now(), "heartbeat": now(), "title": study.title,
        "study_type": study.study_type, "runs_done": 0, "runs_total": total,
        "runs_expected": expected, "fence": core.fence_enabled(), "fence_mode": core.fence_mode()})
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env[core.ENV_CORE] = core.CORE or core.core_path()
    env[core.ENV_FENCE] = core.fence_mode()
    env[core.ENV_PROBES] = str(core.SETTINGS.get("probes", "python"))
    env["MPSERVICE_TRIAL_WORKERS"] = str(core.SETTINGS.get("trial_workers", 1))
    flags = 0
    if os.name == "nt":
        flags = (subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
                 | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
    out = open(os.path.join(folder, WORKER_LOG), "ab")
    try:
        process = subprocess.Popen(
            [sys.executable, "-I", "-B", WORKER, folder], cwd=folder, env=env,
            stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
            creationflags=flags, close_fds=True,
            start_new_session=(os.name != "nt"))
    finally:
        out.close()
    _started.append(process)      # held, so a detached child is not reaped as garbage
    # The pid beside the status, not in it: the worker owns status.json, and
    # a reader needs a pid before the worker's first write.
    with open(os.path.join(folder, PID), "w", encoding="utf-8") as handle:
        handle.write(str(process.pid))
    return {"folder": folder, "root_from": root_from, "pid": process.pid, "disk": free_disk(folder),
            "runs_total": total, "runs_expected": expected}


def cancel(folder):
    folder = absolute(folder)
    data = status(folder)
    if data["state"] in FINAL or data["state"] == "interrupted":
        return data
    with open(os.path.join(folder, CANCEL), "w", encoding="utf-8") as handle:
        handle.write(now() + "\n")
    return status(folder)


def log_lines(folder, after=0, limit=500):
    """Lines of log.jsonl from line `after` (0-based), at most `limit`."""
    folder = absolute(folder)
    path = os.path.join(folder, LOG)
    lines = []
    total = 0
    if os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            for index, line in enumerate(handle):
                total = index + 1
                if index < after or len(lines) >= limit:
                    continue
                line = line.strip()
                if not line:
                    continue
                try:
                    lines.append(json.loads(line))
                except ValueError:
                    lines.append({"line": index, "text": line, "unread": True})
    return {"folder": folder, "after": after, "lines": lines,
            "next": after + len(lines), "total": total}


def list_runs(root=None):
    base = absolute(root) if root else core.SETTINGS.get("runs_root") or core.default_runs_root()
    out = []
    if os.path.isdir(base):
        for name in os.listdir(base):
            folder = os.path.join(base, name)
            if os.path.isfile(os.path.join(folder, STATUS)):
                try:
                    row = status(folder)
                except ServiceError:
                    continue
                if "ask" not in row:
                    # a run started before the worker wrote it: its snapshot's
                    # sentence, read as JSON (no study is loaded)
                    snap = read_json(os.path.join(folder, STUDY)) or {}
                    goals = snap.get("goals") or []
                    held = snap.get("multiphysics_desktop") or {}
                    row["ask"] = ((goals[0].get("ask") if goals and isinstance(goals[0], dict) else None)
                                  or held.get("pending_ask") or snap.get("title"))
                row.setdefault("headline", None)
                row.setdefault("spark", None)
                out.append(row)
    out.sort(key=lambda s: s.get("started") or "", reverse=True)
    listed = {"root": base, "runs": out, "disk": free_disk(base)}
    if not root:
        from . import folders
        listed["legacy_root"] = folders.legacy_root()
    return listed


# ---------------------------------------------------------------------------
# a run's own study, from its snapshot - never made the current study
# ---------------------------------------------------------------------------

def _snapshot_session(folder):
    from .session import Session
    path = os.path.join(absolute(folder), STUDY)
    if not os.path.isfile(path):
        raise ServiceError("no_snapshot", app("run.no_snapshot"))
    return Session().open(path, copy=True), path


def snapshot_study(folder):
    """What the run ran, read off its study.json: title, sentence, study
    type, each goal in the core's words (Goal.describe), each load
    (Applied.describe), each entry that varies (Vary.describe) - and, once
    the run is saved, where it sat in a study of several runs (its
    `within`: label and assignments)."""
    from . import flow, results
    held, path = _snapshot_session(folder)
    study = held.study
    with core.core_call():
        built = flow.build(held)
        goals = [{"goal": g.id or f"#{i}", "quantity": g.quantity, "where": list(g.where),
                  "reduce": g.reduce, "describe": _ctext(g.describe(), "g4study.Goal.describe")}
                 for i, g in enumerate(study.goals)]
        loads = [{"load": a.load, "where": list(a.where), "value": a.amount(),
                  "unit": a.spec().unit if a.spec() else None,
                  "describe": _ctext(a.describe(), "g4study.Applied.describe")}
                 for a in study.loads]
        vary = [{"target": v.target, "kind": v.kind,
                 "describe": _ctext(v.describe(), "g4study.Vary.describe")} for v in study.vary]
    within = None
    try:
        within = results.load(folder)[0].within
    except ServiceError:
        pass
    return {"folder": absolute(folder), "study_file": path, "title": study.title,
            "sentence": built.get("sentence"), "study_type": study.study_type,
            "rigor": study.rigor, "samples": study.samples, "goals": goals, "loads": loads,
            "vary": vary, "within": within,
            "schedule": {k: study.schedule.get(k) for k in ("t_start", "t_end", "dt", "integrator")}}


def snapshot_scene(folder, quantity=None, time=None, reduce=None):
    """The run's bodies as geometry.scene shows them, from its study.json;
    once the run is saved, tinted by `quantity` (the first goal's, with its
    reduction, when none is named) as result.scene tints them."""
    import types
    from . import geometry, results
    held, path = _snapshot_session(folder)
    try:
        results._folder_of(folder)
        saved = True
    except ServiceError:
        saved = False
    if saved:
        if quantity is None and held.study.goals:
            quantity = held.study.goals[0].quantity
            reduce = held.study.goals[0].reduce if reduce is None else reduce
        if quantity:
            out = results.scene(folder, quantity, time, reduce or "")
            out.update({"tinted": True, "study_file": path})
            return out
    with core.core_call():
        shown = geometry.scene(types.SimpleNamespace(spec=held.spec, emptied=set()))
    return {"folder": absolute(folder), "study_file": path, "tinted": False,
            "quantity": quantity, "scene": shown}


def _ctext(text, source):
    from .texts import core as ctext
    return ctext(text, source)
