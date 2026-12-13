"""
This computer's engines, kept as three things apart:

  (a) found on this computer: what, where, and a version where a file says it. File lookups only: nothing is
      started, so "found" never means "works" (a file that is there has not been run);
  (b) this study's connection: complete, or the key it lacks in the core's own words (g4native available()),
      a path it names that is no longer there, and what may be offered for its machine keys;
  (c) checked: only what a Check the person pressed has run (machinecheck.check), with its time.

What is looked up for an engine is what the core's bridge says it needs (g4native NativeAdapter.needed_modules,
needed_executable). Where it is looked for: the connection's own path, the PATH, the core's tools/solvers folder
(a solver unpacked there, tools/solvers/PROVENANCE.md), and the Pythons a worker could run in - the connection's
own, the Python this program runs in (the core's default), and the core's .venv-engines.
"""

import glob
import os
import platform
import shutil
import sys

from . import core
from .texts import app
from .texts import core as ctext

WSL_LIKE = ("wsl", "docker")


# -- Pythons and their packages --------------------------------------------------------------------------------

def engines_python():
    """The core's own environment for engine workers: <core>/.venv-engines."""
    root = os.path.join(core.core_path(), ".venv-engines")
    for path in (os.path.join(root, "Scripts", "python.exe"), os.path.join(root, "bin", "python")):
        if os.path.isfile(path):
            return path
    return None


def _venv_root(python):
    here = os.path.dirname(os.path.abspath(python))
    return os.path.dirname(here) if os.path.basename(here).lower() in ("scripts", "bin") else here


def _site_dirs(python):
    """The folders a Python's packages are in, read from its files (not by starting it)."""
    if os.path.normcase(os.path.abspath(python)) == os.path.normcase(os.path.abspath(sys.executable)):
        dirs = [p for p in sys.path if os.path.basename(p).lower() == "site-packages"]
    else:
        root = _venv_root(python)
        dirs = [os.path.join(root, "Lib", "site-packages")] + glob.glob(os.path.join(root, "lib", "python3*",
                                                                                     "site-packages"))
    return [d for d in dirs if os.path.isdir(d)]


def _metadata_version(dist_info):
    try:
        with open(os.path.join(dist_info, "METADATA"), encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("Version:"):
                    return line.split(":", 1)[1].strip()
                if not line.strip():
                    break
    except OSError:
        pass
    return None


def _tops(dist_info):
    """The importable names a distribution installs: its top_level.txt, else the first parts of its RECORD."""
    try:
        with open(os.path.join(dist_info, "top_level.txt"), encoding="utf-8") as f:
            return {line.strip() for line in f if line.strip()}
    except OSError:
        pass
    tops = set()
    try:
        with open(os.path.join(dist_info, "RECORD"), encoding="utf-8", errors="replace") as f:
            for line in f:
                first = line.split(",", 1)[0].replace("\\", "/").split("/", 1)[0]
                if first and not first.endswith((".dist-info", ".data")) and first != "..":
                    tops.add(first[:-3] if first.endswith(".py") else first.split(".")[0])
    except OSError:
        pass
    return tops


def package(python, module):
    """A package in one Python, by its files: {module, distribution, version, path} or None."""
    for site in _site_dirs(python):
        there = [p for p in (os.path.join(site, module), os.path.join(site, module + ".py")) if os.path.exists(p)]
        there += glob.glob(os.path.join(site, module + ".*.pyd"))
        if not there:
            continue
        found = {"module": module, "distribution": None, "version": None, "path": there[0]}
        for info in sorted(glob.glob(os.path.join(site, "*.dist-info"))):
            name = os.path.basename(info)[:-len(".dist-info")].rsplit("-", 1)[0]
            if module in _tops(info) or name.lower().replace("-", "_") == module.lower():
                found["distribution"], found["version"] = name, _metadata_version(info)
                break
        return found
    return None


def python_version(python):
    """A Python's version from its files: this program's own, or a venv's pyvenv.cfg."""
    if os.path.normcase(os.path.abspath(python)) == os.path.normcase(os.path.abspath(sys.executable)):
        return platform.python_version()
    cfg = os.path.join(_venv_root(python), "pyvenv.cfg")
    try:
        with open(cfg, encoding="utf-8") as f:
            for line in f:
                key, _, value = line.partition("=")
                if key.strip() in ("version", "version_info"):
                    return value.strip()
    except OSError:
        pass
    return None


def _python_base_missing(python):
    """A venv whose base Python is gone cannot start: its pyvenv.cfg names the base."""
    cfg = os.path.join(_venv_root(python), "pyvenv.cfg")
    try:
        with open(cfg, encoding="utf-8") as f:
            for line in f:
                key, _, value = line.partition("=")
                if key.strip() == "home":
                    home = value.strip()
                    return None if os.path.isdir(home) else home
    except OSError:
        pass
    return None


def pythons(explicit=None):
    """The Pythons a worker could run in, in the order they are asked: the connection's own, this program's own
    (the core's default where a connection names none), the core's .venv-engines."""
    out = []
    for path, origin in ((explicit, "connection"), (sys.executable, "own_python"),
                         (engines_python(), "engines_python")):
        if not path or not os.path.isfile(path):
            continue
        if any(os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(p["path"])) for p in out):
            continue
        out.append({"path": os.path.abspath(path), "from": origin})
    return out


# -- programs ----------------------------------------------------------------------------------------------------

def solvers_folder():
    return os.path.join(core.core_path(), "tools", "solvers")


def programs(name, explicit=None):
    """Where a program the bridge runs is, by file lookups: the connection's own path, the PATH, then a file
    named for it in the core's tools/solvers (ccx_static.exe for ccx)."""
    out = []

    def add(path, origin):
        if path and os.path.isfile(path) and not any(
                os.path.normcase(os.path.abspath(path)) == os.path.normcase(o["path"]) for o in out):
            out.append({"path": os.path.abspath(path), "from": origin})

    if explicit and ("/" in explicit or "\\" in explicit):
        add(explicit, "connection")
    add(shutil.which(explicit or name), "path")
    if explicit and explicit != name:
        add(shutil.which(name), "path")
    for pattern in (f"{name}.exe", f"{name}_*.exe", name):
        for path in sorted(glob.glob(os.path.join(solvers_folder(), "*", pattern))):
            add(path, "tools_solvers")
    return out


# -- (a) found on this computer ----------------------------------------------------------------------------------

def _adapter(engine, params):
    import g4engine
    try:
        return g4engine.make_adapter(engine, "find", dict(params or {}))
    except Exception:
        return None


def _needs(adapter):
    """(options, modules, executable) as the core's bridge says them; Nones where it cannot be read."""
    try:
        options = adapter.options()
    except Exception:
        return None, [], ""
    try:
        modules = list(adapter.needed_modules(options))
    except Exception:
        modules = []
    try:
        if adapter.carries_mesh() and "h5py" not in modules:
            modules.append("h5py")
    except Exception:
        pass
    try:
        executable = adapter.needed_executable(options) or ""
    except Exception:
        executable = getattr(adapter, "EXECUTABLE", "") or ""
    return options, modules, executable


def runs_where(engine, options, from_use):
    """Where a worker would run: the connection's runtime; with no connection, WSL for the engines with no
    Windows build here (modelcard.WSL_ENGINES), else this computer."""
    from . import modelcard
    runtime = (options or {}).get("runtime")
    if runtime:
        return runtime
    if from_use:
        return "native"
    return "wsl" if engine in modelcard.WSL_ENGINES else "native"


def found(engine, params=None):
    """(a) for one engine: the program and packages its bridge needs, found where, by file lookups."""
    if engine == "geant4":
        import g4build
        cmake = g4build.find_geant4_cmake_dir()
        items = [{"what": "geant4", "name": "Geant4", "path": cmake, "version": None, "from": "g4build"}] if cmake else []
        return {"state": "found" if cmake else "not_found", "runs_where": "native", "items": items, "missing": [] if
                cmake else [{"what": "geant4", "name": "Geant4"}],
                "words": app("machine.find.found" if cmake else "machine.find.not_found"),
                "by": "g4build.find_geant4_cmake_dir (file lookups)"}
    adapter = _adapter(engine, params)
    if adapter is None:
        return {"state": "not_looked_up", "runs_where": None, "items": [], "missing": [],
                "words": app("machine.find.not_looked_up")}
    options, modules, executable = _needs(adapter)
    where = runs_where(engine, options, params is not None)
    items, missing = [], []
    if executable:
        if where in WSL_LIKE:
            missing.append({"what": "program", "name": executable, "runs_where": where})
        else:
            got = programs(os.path.basename(executable) if not ("/" in executable or "\\" in executable) else
                           os.path.splitext(os.path.basename(executable))[0], explicit=executable)
            for g in got:
                items.append({"what": "program", "name": os.path.basename(g["path"]), "path": g["path"],
                              "version": None, "from": g["from"]})
            if not got:
                missing.append({"what": "program", "name": executable})
    explicit_python = (params or {}).get("python") or (options or {}).get("python")
    chosen = None
    if modules and where in WSL_LIKE:
        # its packages are asked where it runs, not of this computer's Pythons
        missing += [{"what": "package", "name": m, "runs_where": where} for m in modules]
    elif modules:
        best = None
        for p in pythons(explicit_python if explicit_python != sys.executable else None):
            have = {m: package(p["path"], m) for m in modules}
            n = sum(1 for v in have.values() if v)
            if best is None or n > best[0]:
                best = (n, p, have)
            if n == len(modules):
                break
        if best and best[0]:
            _n, chosen, have = best
            base_gone = _python_base_missing(chosen["path"])
            items.append({"what": "python", "name": os.path.basename(chosen["path"]), "path": chosen["path"],
                          "version": python_version(chosen["path"]), "from": chosen["from"],
                          **({"base_missing": base_gone} if base_gone else {})})
            for m, got in have.items():
                if got:
                    items.append({"what": "package", "name": got["distribution"] or m, "module": m,
                                  "path": got["path"], "version": got["version"], "from": chosen["from"]})
                else:
                    missing.append({"what": "package", "name": m})
        else:
            missing += [{"what": "package", "name": m} for m in modules]
    needed = (1 if executable else 0) + len(modules)
    if where in WSL_LIKE:
        state = "elsewhere"
    elif not needed:
        state = "not_looked_up"
    elif not missing:
        state = "found"
    elif len(missing) < needed:
        state = "partly"
    else:
        state = "not_found"
    words = (app("machine.find.elsewhere", where=where.upper() if where == "wsl" else "Docker")
             if state == "elsewhere" else app(f"machine.find.{state}"))
    return {"state": state, "runs_where": where, "items": items, "missing": missing, "words": words,
            "python": chosen["path"] if chosen else None,
            "by": "g4native needed_modules / needed_executable; file lookups only"}


# -- (b) this study's connection ---------------------------------------------------------------------------------

def _path_like(value):
    return isinstance(value, str) and ("/" in value or "\\" in value)


def connection(session, engine):
    """(b) for one engine: each use of it in the study - complete, or what it lacks in the core's words; a
    path it names that is not there; and the machine keys that may be offered."""
    study = getattr(session, "study", None)
    uses = [u for u in (study.engine_uses if study is not None else []) if u.engine == engine]
    if not uses:
        return {"state": "not_used", "uses": [], "words": app("machine.conn.not_used")}
    out = []
    for use in uses:
        out.append(_use_connection(engine, use))
    states = {u["state"] for u in out}
    state = "missing" if "missing" in states or "unreadable" in states else "complete"
    return {"state": state, "uses": out, "words": None}


def _use_connection(engine, use):
    import g4engine
    params = dict(use.params)
    entry = {"use": use.id, "state": "complete", "missing": [], "said": None, "dead": [], "offers": []}
    if getattr(use, "adapter", None) in ("analytic", "table") or params.get("formulas") is not None:
        entry["state"], entry["said"] = "complete", app("machine.conn.standin")
        return entry
    try:
        adapter = g4engine.make_adapter(use.engine, "check", params)
        options = adapter.options()
    except Exception as error:
        entry["state"], entry["said"] = "unreadable", ctext(str(error), "g4engine.make_adapter / options")
        return entry
    runtime = options.get("runtime", "native")
    missing = list(adapter.unstated()) if hasattr(adapter, "unstated") else []
    entry["runs_where"] = runtime
    if missing:
        entry["state"], entry["missing"] = "missing", missing
        said = None
        if runtime == "native":
            # available() says the first missing key before it starts anything (g4native l.576-592); the fence
            # records any start, and a start here would be a fault: its words are then not used
            mark = len(core.PROBES)
            try:
                usable, why = adapter.available()
            except Exception as error:
                usable, why = False, f"{type(error).__name__}: {error}"
            if not core.probes_since(mark) and not usable and why:
                said = ctext(why, "g4native.NativeAdapter.available")
        entry["said"] = said or app("machine.conn.missing", keys=", ".join(missing))
    # a path the connection names that is not on this computer (a saved study from elsewhere, a moved file)
    for key in ("python", "executable"):
        value = options.get(key)
        if runtime == "native" and _path_like(value) and not os.path.exists(value):
            entry["dead"].append({"field": key, "path": value, "said": app("machine.conn.dead", what=key, path=value)})
    entry["offers"] = offers_for(engine, use, adapter, options)
    return entry


def offers_for(engine, use, adapter, options):
    """The machine keys (executable, python) that may be offered for this use, from what (a) found, each
    with where it came from. Offered only where the use would otherwise not find it; never filled in."""
    if options.get("runtime", "native") != "native":
        return []
    out = []
    try:
        executable = adapter.needed_executable(options) or ""
    except Exception:
        executable = ""
    if executable:
        here = (os.path.isfile(executable) if _path_like(executable) else bool(shutil.which(executable)))
        if not here:
            name = os.path.splitext(os.path.basename(executable))[0]
            got = programs(name)
            if got:
                out.append({"id": f"{use.id}:executable", "use": use.id, "field": "executable", "value": got[0]["path"],
                            "from": got[0]["from"], "was": options.get("executable"),
                            "words": app("machine.offer.executable", path=got[0]["path"])})
    try:
        modules = list(adapter.needed_modules(options))
    except Exception:
        modules = []
    if modules:
        current = options.get("python") or sys.executable
        ok_now = os.path.isfile(current) and all(package(current, m) for m in modules)
        if not ok_now:
            for p in pythons():
                if os.path.normcase(p["path"]) == os.path.normcase(os.path.abspath(current)):
                    continue
                if all(package(p["path"], m) for m in modules):
                    out.append({"id": f"{use.id}:python", "use": use.id, "field": "python", "value": p["path"],
                                "from": p["from"], "was": options.get("python"),
                                "words": app("machine.offer.python", path=p["path"], modules=", ".join(modules))})
                    break
    return out


def accept_offer(session, offer_id):
    """The person took an offer: its key enters the use's own params (the study changes); nothing else does."""
    from .session import ServiceError
    use_id, _, key = str(offer_id).rpartition(":")      # a use id has colons of its own (engine:fem:per_step)
    use = next((u for u in session.study.engine_uses if u.id == use_id), None)
    if use is None:
        raise ServiceError("refused", app("machine.offer.gone"))
    entry = _use_connection(use.engine, use)
    offer = next((o for o in entry["offers"] if o["id"] == offer_id), None)
    if offer is None:
        raise ServiceError("refused", app("machine.offer.gone"))
    use.params[key] = offer["value"]
    session.changed()
    return offer
