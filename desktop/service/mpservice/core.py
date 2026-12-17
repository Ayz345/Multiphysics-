"""
Where the physics core is, and the fence every call into it goes through.

The core (the repository folder two levels above service/, by default) is imported, never copied and never
written. Three things are done once, before the first core module is imported:

    sys.dont_write_bytecode   no .pyc beside the core's sources
    PYTHONDONTWRITEBYTECODE   the same for any Python the core starts itself
    sys.path                  the core's folder, first

And every call into the core runs inside `core_call()`:

    the working directory is the core's folder, because the shipped studies
    name their engine connections by paths relative to it
    (`"config": "examples/engines/calculix.json"`, read by
    `g4study.EngineUse._connection` with `os.path.abspath`) - the core's own
    tests `os.chdir(ROOT)` for the same reason;

    `subprocess.run` and `subprocess.Popen` are fenced: the core asks a
    machine whether an engine is there while it compiles
    (`g4native.Bridge.available`: `wsl -l -q`, `docker info`,
    `python -c "import h5py"`, an FMU worker). Nothing here may start WSL,
    Docker, a solver or a worker, so every such start is refused with an
    OSError the core already catches and reports as "unavailable". A bare
    `python -c "import <module>"` probe is let through (policy "python"),
    started from a scratch folder so that the core's folder is never on its
    path; `MPSERVICE_PROBES=none` refuses those too.
"""

import contextlib
import json
import os
import subprocess
import sys
import tempfile
import threading

SERVICE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CORE = os.path.normpath(os.path.join(SERVICE_ROOT, "..", ".."))   # desktop/service -> the repository
CONFIG_FILE = os.path.join(SERVICE_ROOT, "mpservice.config.json")
ENV_CORE = "MPSERVICE_CORE"
ENV_PROBES = "MPSERVICE_PROBES"

_lock = threading.RLock()
_ready = False
CORE = None
PROBES = []                  # every start the fence saw: {"argv", "allowed", "why"}


def log(*parts):
    """Logs go to stderr; stdout belongs to the protocol."""
    print("[mpservice]", *parts, file=sys.stderr, flush=True)


def fault(error):
    """An exception said without anything the person wrote: its type and
    where it happened (file, line, function), never its message, its
    arguments or a value (a part name, a sentence, a direction). What a log
    or a JSON-RPC error may carry about an internal fault."""
    import os
    import traceback
    frames = traceback.extract_tb(error.__traceback__) if error is not None else []
    where = [f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" for f in frames]
    return {"type": type(error).__name__, "where": where}


def fault_line(error):
    said = fault(error)
    return said["type"] + " at " + " < ".join(reversed(said["where"][-6:]))


def core_path():
    """The core's folder: $MPSERVICE_CORE, else mpservice.config.json's
    "core", else the repository this folder sits in (DEFAULT_CORE)."""
    path = os.environ.get(ENV_CORE)
    if not path and os.path.isfile(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, encoding="utf-8") as handle:
                path = (json.load(handle) or {}).get("core")
        except (OSError, ValueError):
            path = None
    return os.path.abspath(path or DEFAULT_CORE)


ENV_FENCE = "MPSERVICE_FENCE"
ENV_RUNS = "MPSERVICE_RUNS"


def _config():
    if os.path.isfile(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}
    return {}


def default_runs_root():
    """<this computer's local app data>\\Multiphysics\\runs - on Windows the
    folder the shell gives for FOLDERID_LocalAppData, never one that syncs
    (folders.local_data_root); made only when a run is started."""
    from . import folders
    return os.path.join(folders.local_data_root(), "Multiphysics", "runs")


def legacy_runs_root():
    """The default before: %USERPROFILE%\\Documents\\Multiphysics\\runs (read only)."""
    return os.path.join(os.path.expanduser("~"), "Documents", "Multiphysics", "runs")


# The service's settings, read once: mpservice.config.json, then the
# environment over it, then `service.set_settings` over both (for the life of
# the process; nothing here writes the config file).
SETTINGS = {}


FENCE_MODES = ("all", "native", "off")


def fence_mode_of(value):
    """'all' (start nothing but import probes), 'native' (also a native
    solver or worker - never WSL, Docker or git) or 'off'."""
    if isinstance(value, bool):
        return "all" if value else "off"
    text = str(value).strip().lower()
    if text in ("native", "native_only", "native-only"):
        return "native"
    if text in ("0", "false", "off", "no"):
        return "off"
    return "all"


def load_settings():
    data = _config()
    mode = fence_mode_of(data.get("fence", True))
    env = os.environ.get(ENV_FENCE)
    if env is not None:
        mode = fence_mode_of(env)
    SETTINGS.clear()
    SETTINGS.update({
        "fence": mode != "off",
        "fence_mode": mode,
        "runs_root": os.path.abspath(os.environ.get(ENV_RUNS) or data.get("runs_root")
                                     or default_runs_root()),
        # where runs_root came from: the environment (MPSERVICE_RUNS), the
        # config file, or the service's own default (local app data\Multiphysics\runs)
        "runs_root_from": ("env" if os.environ.get(ENV_RUNS) else
                           "config" if data.get("runs_root") else "default"),
        # trials one at a time: g4studytypes.Runner.workers would otherwise
        # spread a study of four or more runs over every core
        "trial_workers": int(data.get("trial_workers", 1) or 1),
        "probes": os.environ.get(ENV_PROBES, data.get("probes", "python")),
    })
    return SETTINGS


def fence_enabled():
    if not SETTINGS:
        load_settings()
    return SETTINGS.get("fence_mode", "all") != "off" and SETTINGS["fence"]


def fence_mode():
    if not SETTINGS:
        load_settings()
    if not SETTINGS["fence"]:
        return "off"
    return SETTINGS.get("fence_mode", "all")


NEVER_NATIVE = ("wsl", "docker", "git", "bash", "sh", "cmd", "powershell", "pwsh")


def _is_native(argv):
    """A start the 'native' fence lets through: not WSL, Docker, git or a
    shell - a solver executable or a Python worker on this machine."""
    if not argv:
        return False
    exe = os.path.splitext(os.path.basename(argv[0]).lower())[0]
    return exe not in NEVER_NATIVE and not any(a.lower().startswith(("wsl", "docker")) for a in argv[:1])


def scratch_dir():
    """A folder outside the core for the fence's allowed probes."""
    folder = os.path.join(tempfile.gettempdir(), "mpservice_probe")
    os.makedirs(folder, exist_ok=True)
    return folder


def _argv_list(argv):
    if isinstance(argv, (list, tuple)):
        return [str(a) for a in argv]
    return [str(argv)]


def _is_import_probe(argv):
    """[python, "-c", "import <one module>"] and nothing else."""
    if len(argv) != 3 or argv[1] != "-c":
        return False
    exe = os.path.basename(argv[0]).lower()
    if not exe.startswith("python"):
        return False
    words = argv[2].split()
    return len(words) == 2 and words[0] == "import" and words[1].replace(".", "").replace("_", "").isalnum()


_real_run = subprocess.run
_real_popen = subprocess.Popen


_ALLOWED = []      # (test, why): starts a check the person pressed may make, while it runs


@contextlib.contextmanager
def allow_starts(test, why):
    """Let the starts `test(argv)` accepts through the fence while the block runs, each recorded with `why`;
    everything else stays fenced as before."""
    entry = (test, why)
    _ALLOWED.append(entry)
    try:
        yield
    finally:
        _ALLOWED.remove(entry)


def _decide(argv):
    if not SETTINGS:
        load_settings()
    for test, why in list(_ALLOWED):
        if test(argv):
            return True, why
    policy = str(SETTINGS.get("probes", "python")).lower()
    if policy == "python" and _is_import_probe(argv):
        return True, "an import probe of the engine's Python, allowed"
    if fence_mode() == "native" and _is_native(argv):
        return True, "a native engine start, allowed by the 'native' fence"
    return False, ("not exercised by the desktop service: it starts "
                   f"{os.path.basename(argv[0]) if argv else 'a program'}, and the service "
                   "starts no solver, worker, WSL or Docker")


def _fenced_run(argv, *args, **kwargs):
    listed = _argv_list(argv)
    allowed, why = _decide(listed)
    PROBES.append({"argv": listed, "allowed": allowed, "why": why})
    if not allowed:
        log("refused start:", listed[:4])
        raise OSError(why)
    if _is_import_probe(listed) or not kwargs.get("cwd"):
        # never the core's folder: a start with no folder of its own runs in
        # the run's work folder (the worker names it) or a scratch folder
        kwargs["cwd"] = os.environ.get("MPSERVICE_WORKDIR") or scratch_dir()
    env = dict(kwargs.get("env") or os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    kwargs["env"] = env
    log("allowed probe:", listed)
    # subprocess.run calls the module's own Popen, which is fenced: let this
    # one start through it, then fence it again.
    fenced = subprocess.Popen
    subprocess.Popen = _real_popen
    try:
        return _real_run(argv, *args, **kwargs)
    finally:
        subprocess.Popen = fenced


class _FencedPopen:
    """Popen refused outright: nothing the service lets the core start needs
    a long-lived process."""

    def __new__(cls, argv, *args, **kwargs):
        listed = _argv_list(argv)
        if fence_mode() == "native" and _is_native(listed):
            PROBES.append({"argv": listed, "allowed": True,
                           "why": "a native engine process, allowed by the 'native' fence"})
            if not kwargs.get("cwd"):
                kwargs["cwd"] = os.environ.get("MPSERVICE_WORKDIR") or scratch_dir()
            env = dict(kwargs.get("env") or os.environ)
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            kwargs["env"] = env
            log("allowed process:", listed[:4])
            return _real_popen(argv, *args, **kwargs)
        return super().__new__(cls)

    def __init__(self, argv, *args, **kwargs):
        listed = _argv_list(argv)
        why = ("not exercised by the desktop service: it starts "
               f"{os.path.basename(listed[0]) if listed else 'a program'} as a running "
               "process, and the service starts no solver, worker, WSL or Docker")
        PROBES.append({"argv": listed, "allowed": False, "why": why})
        log("refused process:", listed[:4])
        raise OSError(why)


def boot():
    """Put the core on the path, once. Returns its folder."""
    global _ready, CORE
    with _lock:
        if _ready:
            return CORE
        sys.dont_write_bytecode = True
        os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
        # A git the core starts (g4runfile.app_commit), where the fence is
        # lifted, takes no optional lock in the core's repository.
        os.environ["GIT_OPTIONAL_LOCKS"] = "0"
        load_settings()
        CORE = core_path()
        if not os.path.isfile(os.path.join(CORE, "g4study.py")):
            raise RuntimeError(f"no physics core at {CORE}: set {ENV_CORE} or "
                               f"{CONFIG_FILE}")
        if CORE not in sys.path:
            sys.path.insert(0, CORE)
        with core_call():
            import g4catalog  # noqa: F401  (registers the backends on first use)
            import g4study  # noqa: F401
            import g4regions  # noqa: F401
            import g4compile  # noqa: F401
            g4catalog._ensure_registered()
            # A module that reaches for tkinter would be a window inside a
            # headless service; none of these may.
            for name in list(sys.modules):
                if name == "tkinter" or name.startswith("tkinter."):
                    raise RuntimeError("a core module imported tkinter")
        _ready = True
        return CORE


@contextlib.contextmanager
def core_call():
    """Run a block as the core expects to be run: from its folder, with
    starts fenced. Re-entrant."""
    with _lock:
        depth = _depth[0]
        if depth == 0:
            here = os.getcwd()
            os.chdir(CORE or core_path())
            if fence_enabled():
                subprocess.run, subprocess.Popen = _fenced_run, _FencedPopen
        _depth[0] = depth + 1
        try:
            yield
        finally:
            _depth[0] -= 1
            if _depth[0] == 0:
                subprocess.run, subprocess.Popen = _real_run, _real_popen
                os.chdir(here)


_depth = [0]


def probes_since(mark):
    """What the fence saw since `mark` (an index into PROBES)."""
    return [dict(p) for p in PROBES[mark:]]
