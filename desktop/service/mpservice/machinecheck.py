"""
"This machine": which engines are there, and the core's own Check for the
ones that run natively.

The old app's Check is UsageDialog.connection_report (g4interview.py
l.3366-3409): `g4engine.make_adapter(engine, "check", params).available()`.
For a native runtime that asks this machine's files and, at most, starts the
engine's own Python to import a module and a solver to say its version -
which the fence's 'native' mode allows (Geant4's own Check is file lookups,
g4engine l.1667). A WSL or Docker runtime would start WSL or Docker: those
are not checked here.
"""

import datetime
import os
import shutil

from . import core
from .texts import app
from .texts import core as ctext

_checked = {}            # engine use id or engine id -> last check


def _runtime_of(adapter):
    try:
        return (adapter.options() or {}).get("runtime", "native")
    except Exception:
        return "native"


def _use_for(study, engine, use_id=None):
    for use in study.engine_uses:
        if (use_id and use.id == use_id) or (not use_id and use.engine == engine):
            return use
    return None


def _now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def check(session, engine, use_id=None, start_wsl=False):
    """The core's Check for one engine - its use in the study where it has
    one (its connection), else the bridge with no connection - where it runs
    natively. A use that runs in WSL is checked there only when the person
    pressed the WSL check (`start_wsl`); Docker never."""
    import g4catalog
    import g4engine
    entry = g4catalog.engine(engine)
    # a use names an adapter kind - a catalogue engine, a native bridge
    # (calculix, openfoam, calphad are bridges the catalogue does not list)
    # or one of g4engine.ADAPTERS
    known = entry is not None or engine in g4engine.native_adapters() or engine in g4engine.ADAPTERS
    if not known:
        return {"engine": engine, "checked": False,
                "why": app("machine.unknown", engine=engine)}
    use = _use_for(session.study, engine, use_id)
    params = dict(use.params) if use is not None else {}
    with core.core_call():
        try:
            adapter = g4engine.make_adapter(engine, "check", params)
        except Exception as error:
            return {"engine": engine, "use": use.id if use else None, "checked": True,
                    "usable": False, "said": ctext(str(error), "g4engine.make_adapter"), "at": _now()}
        where = _runtime_of(adapter)
        if where == "wsl" and start_wsl and use is not None:
            out = {"engine": engine, "use": use.id, "runs_where": where, **wsl_check(adapter), "at": _now()}
            _checked[use.id] = out
            return out
        if where in ("wsl", "docker"):
            out = {"engine": engine, "use": use.id if use else None, "checked": False,
                   "runs_where": where, "why": app("machine.not_checked_container", where=where)}
            _checked[use.id if use else engine] = out
            return out
        mode = core.SETTINGS.get("fence_mode", "all")
        was_fence = core.SETTINGS.get("fence", True)
        mark = len(core.PROBES)
        core.SETTINGS["fence_mode"], core.SETTINGS["fence"] = "native", True
        try:
            try:
                usable, why = adapter.available()
            except Exception as error:
                usable, why = False, f"{type(error).__name__}: {error}"
            try:
                produces = list(adapter.produces()) if usable else []
            except Exception:
                produces = []
        finally:
            core.SETTINGS["fence_mode"], core.SETTINGS["fence"] = mode, was_fence
    said = (f"ready. It can supply {', '.join(produces) or 'nothing declared'}."
            if usable else why)
    out = {"engine": engine, "use": use.id if use else None, "checked": True, "runs_where": where,
           "usable": bool(usable),
           "said": ctext(said, "g4interview.UsageDialog.connection_report (its words)"),
           "starts": core.probes_since(mark), "at": _now()}
    _checked[use.id if use else engine] = out
    return out


WSL_TIMEOUT = 60          # seconds, each step of the WSL check
_NEVER_WSL = ("--shutdown", "--terminate", "-t", "--unregister", "--install", "--update", "--set-default",
              "--set-version", "--import", "--export", "--mount", "--unmount")


def wsl_check(adapter):
    """One bounded sequence the person asked for - the core's wsl_available, then the program's
    version, then that each file the connection names on the Linux side is there - each step with a timeout.
    WSL is never shut down here (other work may be running in it). Only `wsl` starts pass the fence while it
    runs, and none that would stop, remove or change a distribution."""
    import subprocess
    import g4native
    options = adapter.options()
    wsl = g4native.wsl_executable(options)
    name = os.path.splitext(os.path.basename(wsl))[0].lower()

    def is_this_wsl(argv):
        return (bool(argv) and os.path.splitext(os.path.basename(argv[0]))[0].lower() == name
                and not any(a.lower() in _NEVER_WSL for a in argv[1:]))

    steps = []
    mark = len(core.PROBES)
    with core.allow_starts(is_this_wsl, "a WSL check the person pressed"):
        try:
            ok, why = adapter.wsl_available(options)
        except Exception as error:
            ok, why = False, f"{type(error).__name__}: {error}"
        steps.append({"step": "wsl", "ok": bool(ok),
                      "said": ctext(why, "g4native.NativeAdapter.wsl_available") if why else app("machine.wsl.answered")})
        prefix = None
        if ok:
            try:
                argv = adapter.wsl_command(options, run=["-c", "pass"])[0]
                prefix = argv[:argv.index("--") + 1]
            except Exception as error:
                steps.append({"step": "command", "ok": False,
                              "said": ctext(str(error), "g4native.NativeAdapter.wsl_command")})
        if prefix:
            program = adapter.needed_executable(options) or ""
            if program:
                try:
                    done = subprocess.run(prefix + [program, "--version"], capture_output=True, text=True,
                                          encoding="utf-8", errors="replace", timeout=WSL_TIMEOUT)
                    line = next((x.strip() for x in ((done.stdout or "") + "\n" + (done.stderr or "")).splitlines()
                                 if x.strip()), "")
                    steps.append({"step": "version", "program": program, "ok": done.returncode == 0,
                                  "said": ctext(line[:300], f"{program} --version") if line else None})
                except subprocess.TimeoutExpired:
                    steps.append({"step": "version", "program": program, "ok": False,
                                  "said": app("machine.wsl.timeout", seconds=WSL_TIMEOUT)})
                except OSError as error:
                    steps.append({"step": "version", "program": program, "ok": False, "said": ctext(str(error), "OSError")})
            for key in adapter.reference_keys():
                value = options.get(key)
                if not value or not g4native.foreign_path(value):
                    continue
                try:
                    done = subprocess.run(prefix + ["test", "-e", str(value)], capture_output=True,
                                          timeout=WSL_TIMEOUT)
                    steps.append({"step": "file", "key": key, "path": value, "ok": done.returncode == 0})
                except subprocess.TimeoutExpired:
                    steps.append({"step": "file", "key": key, "path": value, "ok": False,
                                  "said": app("machine.wsl.timeout", seconds=WSL_TIMEOUT)})
                except OSError as error:
                    steps.append({"step": "file", "key": key, "path": value, "ok": False,
                                  "said": ctext(str(error), "OSError")})
    usable = all(s["ok"] for s in steps)
    return {"checked": True, "usable": usable, "steps": steps, "starts": core.probes_since(mark),
            "said": app("machine.wsl.ready" if usable else "machine.wsl.not_ready")}


def engines(session):
    """Each engine as three things kept apart: `here` - found on
    this computer by file lookups (machinefind.found); `connection` - this
    study's connection (machinefind.connection); `check_here.last` - what a
    Check the person pressed ran, with its time. found_state and found_words
    are `here`'s alone: a check's answer is never folded into them."""
    import g4catalog
    import g4engine
    from . import machinefind
    out = []
    native = set(g4engine.native_adapters())
    for entry in g4catalog.ENGINES:
        uses = [u for u in session.study.engine_uses if u.engine == entry.id]
        where = []
        for use in uses:
            try:
                adapter = g4engine.make_adapter(use.engine, "where", dict(use.params))
                where.append({"use": use.id, "runs_where": _runtime_of(adapter)})
            except Exception as error:
                where.append({"use": use.id, "runs_where": None,
                              "refused": ctext(str(error), "g4engine.make_adapter")})
        here = machinefind.found(entry.id)
        last = [c for k, c in _checked.items() if c.get("engine") == entry.id]
        out.append({"id": entry.id, "found": here["state"] == "found", "found_by": {"by": here.get("by")},
                    "found_state": here["state"], "found_words": here["words"], "here": here,
                    "connection": machinefind.connection(session, entry.id),
                    "version": next((i.get("version") for i in here["items"] if i.get("version")
                                     and i["what"] != "python"), None),
                    "version_note": app("machine.version_after_run"),
                    "native_bridge": entry.id in native, "uses": where,
                    "check_here": {"method": "machine.check", "native_only": True,
                                   "wsl_on_press": True,
                                   "last": last[-1] if last else None}})
    return {"engines": out, "on_path": {"wsl": bool(shutil.which("wsl")), "docker": bool(shutil.which("docker"))},
            "home": os.path.expanduser("~"), "builtin": builtin()}


def builtin():
    """What is true of the app's own solvers, from the catalogue: the
    methods it can build (Method.ready, the build registry) that name no
    engine run in the core's own Python. Not "ready" without a compile: one
    may still want a Python package (the cantera backend) or start a worker
    process of its own (an FMU, g4fmu l.103; a mesh-to-mesh mapping,
    g4mapping l.446-473), which only a compile of a study shows."""
    import g4catalog
    built = [(cap, m) for cap in g4catalog.CAPABILITIES for m in cap.methods if m.ready()]
    own = [(cap, m) for cap, m in built if not m.engine]
    return {"ready": None, "methods_built": len(own), "methods_with_an_engine": len(built) - len(own),
            "text": app("machine.builtin", count=len(own)),
            "not_claimed": app("machine.builtin.not_claimed"),
            "from": "g4catalog Method.ready (is_buildable) and Method.engine"}
