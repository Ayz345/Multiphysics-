"""Native solver bridges. Optional Python packages run in an isolated worker.

Mesh solvers consume an explicitly supplied reference case, never an invented
mesh or boundary condition. Each invocation gets a fresh output directory.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import uuid

import g4placement
import g4wire
from g4engine import Adapter, Response, keyed, keyed_per_quantity, keyed_void, named_time_index
from g4system import Param

_deadline = None


def docker_executable(options):
    if options.get("docker"):
        return options["docker"]
    found = shutil.which("docker")
    if found:
        return found
    for candidate in (Path.home() / "AppData/Local/Programs/DockerDesktop/resources/bin/docker.exe",
                      Path("C:/Program Files/Docker/Docker/resources/bin/docker.exe")):
        if candidate.is_file():
            return str(candidate)
    return "docker"


LINUX_RUNTIMES = ("docker", "wsl")
RUNTIMES = ("native",) + LINUX_RUNTIMES


def whole_setting(key, value):
    """A count or an id a connection or a study states (OpenMC's particles, batches,
    inactive and seed, the IFP generations, the volume samples, a profile's cells, a
    region's material id, its cells, tallies and profiles, a coupling's sample_every,
    an output's column): that whole number, or refused with its key and value. A
    whole-valued float, as JSON and a Vary hand it, is that number; int() ran 1000.7
    as 1000, and a cut id named another material, cell or tally, with no word (stage
    B5's later item G-12; R-743). tests/test_engine_reads.py walks this file for any
    int() of the options that does not come here."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or (
            isinstance(value, float) and not value.is_integer()):
        raise ValueError(f"{key} is {value!r}: it counts whole things, so state a whole number")
    return int(value)


def sourced_command(script, argv):
    """
    A shell command that sources an environment script, then runs `argv`.

    Written without positional parameters, and both reasons are real. OpenFOAM's
    own `etc/bashrc` reads the calling shell's positional parameters as its
    options and shifts them away, so anything referring to "$2" afterwards
    refers to nothing. And `wsl.exe -- /bin/bash -c '...' a b c` does not
    deliver them in the first place - bash sees only its own `-c` argument.
    Either failure surfaces as `line 1: : No such file or directory`, which
    names neither the solver nor the cause.

    Quoting the command into the script sidesteps both. `shlex.quote` is POSIX
    quoting, which is what the shell on the other side speaks.
    """
    command = " ".join(shlex.quote(str(part)) for part in argv)
    return f". {shlex.quote(str(script))} || exit; exec {command}"


def wsl_executable(options):
    if options.get("wsl"):
        return options["wsl"]
    return shutil.which("wsl") or "wsl.exe"


def wsl_text(raw):
    """Decode what wsl.exe wrote, which is UTF-16 for its own subcommands."""
    if isinstance(raw, str):
        return raw
    if b"\x00" in (raw or b""):
        return (raw or b"").decode("utf-16-le", errors="replace")
    return (raw or b"").decode("utf-8", errors="replace")


def foreign_path(value):
    """
    Whether this path names a file on the Linux side rather than on this one.

    A connection running under a Linux runtime legitimately mixes the two. The
    model, the mesh and the case are this app's - written here, edited here,
    and reached from Linux through /mnt. A nuclear data library or a solver
    installation is not: it lives inside the distribution or the image, it is
    often tens of gigabytes, and there is nothing on this disk to point at.

    The two are told apart by shape, because on Windows they cannot collide: a
    local path this app can resolve always starts with a drive letter, and a
    POSIX absolute path never does.
    """
    text = str(value)
    return text.startswith("/") and not text.startswith("//")


def wsl_path(path):
    """
    A Windows path as the Linux side of WSL sees it.

    Translated here rather than by asking `wslpath`, because the answer is
    needed to build the command that would ask - and because a rule that can
    only describe local drive letters should say so plainly. A UNC path, a
    mapped network drive or anything else is refused rather than turned into a
    plausible-looking path that resolves to nothing.
    """
    resolved = Path(path).resolve()
    drive = resolved.drive
    if not re.fullmatch(r"[A-Za-z]:", drive):
        raise ValueError(f"only a local drive path can be reached from WSL, "
                         f"not {resolved}")
    rest = str(resolved)[len(drive):].replace("\\", "/").lstrip("/")
    return f"/mnt/{drive[0].lower()}/" + rest


def finite(value):
    if isinstance(value, bool):
        raise ValueError("boolean is not a physical value")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("nonfinite physical value")
    return value


def positive(value):
    value = finite(value)
    if value <= 0:
        raise ValueError("expected a positive physical value")
    return value


def inside(root, relative):
    root = Path(root).resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"case path escapes its directory: {relative}")
    return path


def run_command(argv, cwd, timeout, env=None):
    if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv):
        raise ValueError("executable arguments must be a nonempty JSON array of strings")
    timeout = positive(timeout)
    if _deadline is not None:
        timeout = min(timeout, _deadline - time.monotonic())
        if timeout <= 0:
            raise TimeoutError("solver invocation exhausted the worker time budget")
    done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True,
                          timeout=timeout, shell=False, env=env)
    with Path(cwd, "solver.log").open("a", encoding="utf-8") as stream:
        stream.write(done.stdout + done.stderr)
    if done.returncode:
        raise RuntimeError(f"{argv[0]} exited {done.returncode}: {done.stderr[-1000:]}")
    return done.stdout


def openmc_provenance(openmc, options):
    """Which OpenMC, and which nuclear data, produced this answer.

    The data library matters as much as the code version and is easier to get
    wrong: the same model against ENDF/B-VII.1 and ENDF/B-VIII.0 gives two
    different eigenvalues, both correct for what they read, and nothing in the
    answer says which. So the cross-section path travels with the number.
    """
    entry = {"solver": f"OpenMC {getattr(openmc, '__version__', 'unknown')}"}
    library = options.get("cross_sections") or os.environ.get(
        "OPENMC_CROSS_SECTIONS")
    if library:
        entry["nuclear data"] = str(library)
    if options.get("seed") is not None:
        entry["seed"] = str(options["seed"])
    if options.get("runtime"):
        entry["ran in"] = str(options["runtime"])
    return entry


def openfoam_version(banner):
    """OpenFOAM's version, out of the box it draws around its own name.

    Its banner puts the build on its own line as `Version:  2506`, which is
    the number without the name of the thing it is a version of - useless on
    its own in a record meant to be read a year later. So the name is put back.
    """
    found = re.search(r"OpenFOAM-([\w.+-]+)", banner or "")
    if not found:
        found = re.search(r"Version:\s*(\S+)", banner or "")
    return f"OpenFOAM {found.group(1)}" if found else         "OpenFOAM, version not reported"


def version_in(text, *patterns, fallback="version not reported"):
    """The version a solver printed about itself, out of what it printed.

    Asked of the solver's own output rather than of a config file, because a
    config says which build was *meant* to run and this has to say which one
    did. A solver that says nothing about itself is recorded as having said
    nothing - which is a worse provenance record than a version, and a much
    better one than a guess.
    """
    for pattern in patterns:
        found = re.search(pattern, text or "", re.I)
        if found:
            return found.group(0).strip()
    return fallback


_TRANSPORTABLE = {}


def transportable(cross_sections):
    """The nuclides this cross-section library can actually transport.

    A depletion chain knows about a thousand nuclides and a transport library
    usually knows a few hundred - the one on this machine knows five. After a
    single burn step the fuel holds every fission product the chain produced,
    most of which have no neutron data at all. OpenMC's own depletion keeps
    them in its inventory and leaves them out of the transport
    (`_update_materials` writes only `nuclides_with_data`); anything that builds
    a transport material from a burned inventory has to do the same, or the
    first transport after a burn stops on hydrogen-2.

    Read from the library file and cached by its path, since every call in a
    run asks about the same library.
    """
    import openmc.data
    path = str(cross_sections)
    if path not in _TRANSPORTABLE:
        library = openmc.data.DataLibrary.from_xml(path)
        _TRANSPORTABLE[path] = {
            name for entry in library.libraries if entry["type"] == "neutron"
            for name in entry["materials"]}
    return _TRANSPORTABLE[path]


def region_value(request, quantity, region):
    value = request.get("inputs", {}).get(quantity)
    if isinstance(value, dict):
        value = value.get(region)
    if value is None:
        body = next((r for r in request["regions"] if r["name"] == region), None)
        aliases = {"temperature": "temperature", "density": "density",
                   "mass": "mass_kg", "volume": "volume_m3"}
        if body and quantity in aliases:
            value = body[aliases[quantity]]
    if value is None:
        raise ValueError(f"missing input {quantity}@{region}")
    return finite(value)


# The body's own key a quantity named at run time reads, where no input
# carries it (region_value's aliases; stage 7b, M1a).
BODY_KEYS = {"temperature": "temperature", "density": "density",
             "mass": "mass_kg", "volume": "volume_m3"}


def deck_reads(texts):
    """[(snapshot key, body, why)] for the {{quantity:Body}} tokens of a
    deck's text that read the body itself."""
    out = []
    for text in texts:
        for key in TOKEN.findall(text):
            quantity, sep, body = key.partition(":")
            if sep and quantity in BODY_KEYS:
                out.append((BODY_KEYS[quantity], body,
                            f"named by the deck's token {{{{{key}}}}}, where no "
                            f"input carries {quantity}"))
    return out


TOKEN = re.compile(r"\{\{([^{}]+)\}\}")


def render(text, request):
    def replace(match):
        key = match.group(1)
        if key in ("t0", "t1"):
            return format(finite(request[key]), ".17g")
        quantity, sep, region = key.partition(":")
        if not sep:
            raise ValueError(f"unknown template token {key}")
        return format(region_value(request, quantity, region), ".17g")
    return TOKEN.sub(replace, text)


NATIVE = {}


def solver(cls):
    """Attach a worker function to the adapter class it answers for.

    The pairing is written once, at the function, rather than in a dispatch
    table that has to be remembered separately - `main` reads it back off the
    registry, so a bridge with no solver fails at import instead of at run.
    """
    def register(function):
        cls.SOLVE = staticmethod(function)
        return function
    return register


def native_ids():
    """Every engine id a native bridge answers to, aliases included."""
    return sorted(NATIVE)


class NativeAdapter(Adapter):
    """
    A solver this app knows how to drive without a user-written wrapper.

    Everything that differs between one solver and the next is declared on the
    subclass and read back from there: which connection keys are required,
    which of them name a reference file, whether the bridge is tied to a fixed
    mesh, what its executable is called. The shared code below asks the class
    rather than testing its id, so adding a bridge is one class and one solve
    function, and no existing branch has to learn a new name.

    That is not tidiness. The id chains this replaced were spread over three
    modules, and the catalogue's own copy of what OpenFOAM produces had already
    drifted away from the adapter's - the same "declared vs actual" failure the
    rest of the app is built to avoid.
    """

    PARAMS = (
        Param("python", "Solver Python executable", kind="path", default=sys.executable),
        Param("config", "Solver connection JSON", kind="path", default=""),
        Param("workdir", "Run output directory", kind="path", default="engine_runs"),
        Param("timeout", "Worker timeout (s)", default=600.0),
    )
    MODULE = None               # Python package the worker imports, if any
    ALIASES = ()                # other catalogue ids that select this bridge
    REQUIRED = ()               # connection keys that must be set
    REFERENCE = ()              # keys naming a file/directory: resolved and mounted
    OPTIONAL_REFERENCE = ()     # reference keys that may be a built-in name instead
    EXECUTABLE = ""             # default solver executable, when it runs one
    REFERENCE_CASE = False      # tied to a supplied mesh/model, so geometry is frozen
    TRACKS_DENSITY = False      # updates its materials from density rather than refusing

    def required_keys(self, options):
        """The keys this connection must set: `REQUIRED`, unless a bridge says
        otherwise for what this connection is (OpenMC's app geometry, stage 8)."""
        return self.REQUIRED

    def is_reference_case(self, options):
        """Whether this connection is tied to a case somebody wrote, whose
        geometry may not change between calls: `REFERENCE_CASE`, unless a
        bridge says otherwise for what this connection is."""
        return self.REFERENCE_CASE

    def checks_unchanged(self):
        """What `evaluate` fingerprints between calls and refuses to see
        change, for a bridge tied to a reference case (stage 7b, M1a)."""
        if not self.REFERENCE_CASE:
            return ()
        return ("composition", "elements", "phase") + (
            () if self.TRACKS_DENSITY else ("density", "mass_kg"))
    PRODUCES_PREFIXES = ()      # dotted families it supplies, e.g. "mole_rate."
    SOLVE = None                # set by @solver(cls) on the worker function

    def repeatable(self):
        """
        Every native bridge builds its case fresh and solves from time zero.

        The worker makes a new run directory per invocation, copies the
        reference case into it, writes the request's values over the
        templates and runs. Nothing survives from the previous call, so
        asking twice for the same interval re-solves it rather than
        continuing it, and these bridges can sit inside an iterated coupling
        loop.

        The one exception is a depletion, which burns a schedule and hands
        back where it ended. That is refused earlier, at compile time, where
        it is restricted to post mode for the same underlying reason - unless
        the connection says `carry_state`, which is the deliberate exception
        and gives up being repeatable to get it.
        """
        return not self.carries_state()

    def carries_state(self):
        """Whether this connection asked to continue from its own last call."""
        try:
            return bool(self.options().get("carry_state"))
        except Exception:
            # An unreadable connection is a problem `available()` reports
            # properly; it must not decide this by accident.
            return False

    def __init_subclass__(cls, **kwargs):
        """A bridge joins the registry by existing, not by being listed."""
        super().__init_subclass__(**kwargs)
        if not getattr(cls, "ID", None) or cls.ID == "adapter":
            return
        for key in (cls.ID,) + tuple(cls.ALIASES):
            if NATIVE.setdefault(key, cls) is not cls:
                raise ValueError(f"native engine id {key!r} is claimed twice")

    def __init__(self, name, params=None):
        super().__init__(name, params)
        self._explicit = dict(params or {})
        self._geometry = None
        self._composition = None

    def reference_keys(self):
        return tuple(self.REFERENCE) + tuple(self.OPTIONAL_REFERENCE)

    def options(self):
        options = {p.name: p.default for p in self.PARAMS}
        if self.p("config"):
            path = Path(self.p("config")).resolve()
            options.update(json.loads(path.read_text(encoding="utf-8")))
            linux = options.get("runtime") in LINUX_RUNTIMES
            for key in self.REFERENCE:
                if options.get(key) and not (linux and foreign_path(options[key])):
                    options[key] = str((path.parent / options[key]).resolve())
            for key in ("python", "executable", "docker", "wsl"):
                value = options.get(key)
                # On a Linux runtime the interpreter and the solver are named
                # the way that side names them, so a path relative to this file
                # would be meaningless. The launcher itself is still ours.
                if (options.get("runtime") in LINUX_RUNTIMES
                        and key not in ("docker", "wsl")):
                    continue
                if value and ("/" in value or "\\" in value):
                    options[key] = str((path.parent / value).resolve())
            # An optional reference may name something the solver ships with,
            # so it is only treated as a path when a file is actually there.
            for key in self.OPTIONAL_REFERENCE:
                if options.get(key) and (path.parent / options[key]).is_file():
                    options[key] = str((path.parent / options[key]).resolve())
        options.update({k: v for k, v in self._explicit.items() if k != "config"})
        return options

    def needs(self):
        return list(self.options().get("needs", self.NEEDS))

    def supplies(self, quantity):
        """Whether this bridge can answer for a quantity, dotted families too."""
        return (quantity in self.produces()
                or any(quantity.startswith(p) for p in self.PRODUCES_PREFIXES))

    def check(self, options, container):
        """Anything that is genuinely this solver's own. (usable, why not)."""
        return True, ""

    def docker_command(self, options, folder, name):
        """Read-only code/reference mounts; only this invocation's output is writable."""
        docker = docker_executable(options)
        argv = [docker, "run", "--rm", "--name", name, "--network", "none",
                "--cpus", str(positive(options.get("cpus", 2))),
                "--memory", str(options.get("memory", "4g")),
                "--mount", f"type=bind,source={Path(__file__).resolve().parent},target=/app,readonly",
                "--mount", f"type=bind,source={folder},target=/work",
                "--workdir", "/work"]
        mapped = dict(options)
        for key in self.reference_keys():
            if not options.get(key):
                continue
            if foreign_path(options[key]):
                # Already inside the image - the official OpenMC image carries
                # its own nuclear data - so there is nothing here to mount and
                # the path is already the one the container will see.
                continue
            path = Path(options[key]).resolve()
            if not path.exists():
                if key in self.OPTIONAL_REFERENCE:
                    continue  # a name the solver ships with, not a file to mount
                raise ValueError(f"missing reference path: {path}")
            parent = path if path.is_dir() else path.parent
            mount = "/reference_" + key
            if "," in str(parent) or "," in str(folder):
                raise ValueError("Docker bind paths containing commas are not supported")
            argv += ["--mount", f"type=bind,source={parent},target={mount},readonly"]
            mapped[key] = mount if path.is_dir() else mount + "/" + path.name
        # Solver executables are Linux names/paths in this runtime, not Windows paths.
        # -B on every worker's python: a run writes no bytecode beside the code it runs.
        if options.get("foam_bashrc"):
            argv += ["--entrypoint", "/bin/bash", options["image"], "-c",
                     sourced_command(options["foam_bashrc"],
                                     [options.get("container_python", "python3"), "-B",
                                      "/app/g4native.py", "/work/request.json"])]
        else:
            argv += ["--entrypoint", options.get("container_python", "python3"),
                     options["image"], "-B", "/app/g4native.py", "/work/request.json"]
        return argv, mapped

    def wsl_command(self, options, folder=None, run=None):
        """
        Run the worker inside a WSL distribution.

        Simpler than the container runtime and weaker: WSL sees the same
        filesystem this app does, so nothing has to be mounted and the paths
        only need translating. That also means **none of the container's
        isolation applies** - no read-only reference, no writable-output-only
        rule, no disabled network. A solver run this way has the same reach
        over your files as you do, and the honest place to say so is here and
        in the documentation, not in a reassuring name.

        `run` replaces the worker invocation with something else to run in the
        same distribution, under the same environment, which is how the module
        probe asks its question without assembling a second command that could
        differ from this one.
        """
        argv = [wsl_executable(options)]
        if options.get("distribution"):
            argv += ["-d", str(options["distribution"])]
        if options.get("wsl_user"):
            argv += ["-u", str(options["wsl_user"])]
        argv += ["--"]
        python = options.get("container_python", "python3")
        if run is None:
            run = [wsl_path(Path(__file__).resolve()),
                   wsl_path(Path(folder) / "request.json")]
        # -B, the worker's and the probe's alike: no bytecode written beside the code.
        if options.get("foam_bashrc"):
            argv += ["/bin/bash", "-c",
                     sourced_command(options["foam_bashrc"], [python, "-B"] + list(run))]
        else:
            argv += [python, "-B"] + list(run)
        mapped = dict(options)
        for key in self.reference_keys():
            if not options.get(key):
                continue
            if foreign_path(options[key]):
                continue        # already named as the distribution sees it
            path = Path(options[key])
            if not path.exists():
                if key in self.OPTIONAL_REFERENCE:
                    continue    # a name the solver ships with, not a file
                raise ValueError(f"missing reference path: {path}")
            mapped[key] = wsl_path(path)
        if folder is not None:
            mapped["workdir"] = wsl_path(folder)
        return argv, mapped

    def wsl_available(self, options):
        """Is there a distribution to run in, and is it the one named."""
        wsl = wsl_executable(options)
        if not shutil.which(wsl) and not Path(wsl).is_file():
            return False, "no wsl executable was found on this machine"
        try:
            done = subprocess.run([wsl, "-l", "-q"], capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired) as error:
            return False, f"WSL did not answer: {error}"
        if done.returncode:
            return False, "WSL reported no installed distribution: " + \
                wsl_text(done.stderr).strip()[-300:]
        installed = [line.strip() for line in wsl_text(done.stdout).splitlines()
                     if line.strip()]
        if not installed:
            return False, ("WSL has no distribution installed. `wsl --install "
                           "-d Ubuntu` adds one.")
        wanted = options.get("distribution")
        if wanted and wanted not in installed:
            return False, (f"WSL has no distribution named {wanted!r}. "
                           f"Installed: {', '.join(installed)}")
        if not wanted and installed == ["docker-desktop"]:
            # Docker's utility VM is the one distribution that is present on
            # most machines and is not a place to run a solver: it carries no
            # package manager and is rebuilt by Docker Desktop at will.
            return False, ("the only WSL distribution is Docker's own utility "
                           "VM, which is not a general-purpose Linux. Install "
                           "one with `wsl --install -d Ubuntu`.")
        return True, ""

    def worker_argv(self, options, folder, name=None):
        """Where this invocation's worker runs, and how it is started."""
        runtime = options.get("runtime", "native")
        if runtime == "docker":
            return self.docker_command(options, folder, name)
        if runtime == "wsl":
            return self.wsl_command(options, folder)
        # -B: the worker writes no bytecode beside the code it runs.
        return ([options.get("python", sys.executable), "-B",
                 str(Path(__file__).resolve()), str(Path(folder) / "request.json")],
                options)

    def available(self):
        try:
            options = self.options()
            runtime = options.get("runtime", "native")
            # "foreign" means the worker's Python is not this process's: its
            # executables are Linux names and none of them are on this PATH.
            foreign = runtime in LINUX_RUNTIMES
            container = foreign
            if runtime not in RUNTIMES:
                return False, "runtime must be one of " + ", ".join(RUNTIMES)
            if runtime == "wsl":
                usable, why = self.wsl_available(options)
                if not usable:
                    return False, why
            for key in self.required_keys(options):
                if key not in options or options[key] in (None, "", {}):
                    return False, f"{self.ID} connection is missing {key}"
            python = options.get("python", sys.executable)
            if not foreign and not shutil.which(python):
                return False, f"solver Python not found: {python}"
            if runtime == "docker":
                docker = docker_executable(options)
                if not shutil.which(docker) or not options.get("image"):
                    return False, "Docker runtime requires an available docker executable and image"
                for args in (["info", "--format", "{{.ServerVersion}}"], ["image", "inspect", options["image"]]):
                    done = subprocess.run([docker] + args, capture_output=True, text=True, timeout=15)
                    if done.returncode:
                        return False, "Docker service/image unavailable: " + done.stderr[-500:]
            # A wire with a mesh on it has its arrays in their own file, which
            # both sides read and write with h5py (g4wire, stage 7): asked
            # where the worker runs, like any module it needs.
            for module in self.needed_modules(options) + (
                    ["h5py"] if self.carries_mesh() else []):
                # Asked wherever the worker will actually run. A container is
                # taken on trust because starting one to check costs as much as
                # the run; WSL is cheap to ask, so it is asked.
                probe = None
                if runtime == "native":
                    probe = [python, "-c", f"import {module}"]
                elif runtime == "wsl":
                    probe = self.wsl_command(
                        options, run=["-c", f"import {module}"])[0]
                if probe is not None:
                    done = subprocess.run(probe, capture_output=True, text=True,
                                          timeout=60)
                    if done.returncode:
                        where = python if runtime == "native" else "the WSL distribution"
                        return False, (f"{module} unavailable in {where}: "
                                       f"{(done.stderr or '')[-300:]}"
                                       + (f" - {g4wire.INSTALL}" if module == "h5py"
                                          else ""))
            if self.is_reference_case(options):
                if not options.get("fixed_geometry"):
                    return False, "reference-case bridge requires fixed_geometry=true"
                for key in self.REFERENCE:
                    if not options.get(key):
                        continue
                    if foreign and foreign_path(options[key]):
                        continue    # inside the distribution or the image
                    if not Path(options[key]).exists():
                        return False, f"supply an existing {key} in the connection JSON"
            executable = self.needed_executable(options)
            if executable and not container and not shutil.which(executable):
                return False, f"solver executable not found: {executable}"
            usable, why = self.check(options, container)
            if not usable:
                return False, why
            positive(options.get("timeout", 600))
            if float(options.get("timeout", 600)) <= 10:
                return False, "worker timeout must exceed 10 s (reserved for cleanup)"
            return True, ""
        except Exception as error:
            return False, str(error)

    def unstated(self):
        """The keys its connection must name and does not (`REQUIRED`) - the
        study's to give, where `available` reports them among what the machine
        lacks. A connection that cannot be read is `available`'s to say."""
        try:
            options = self.options()
        except Exception:
            return []
        return [key for key in self.required_keys(options)
                if key not in options or options[key] in (None, "", {})]

    def needed_modules(self, options):
        """The Python packages this connection's worker has to import.

        A bridge with a choice in it - meshfem's solver, say - needs different
        ones depending on what was chosen, so it is asked with the options in
        hand rather than declared once on the class.
        """
        return [self.MODULE] if self.MODULE else []

    def carries_mesh(self):
        """Whether this connection's wire can hold a mesh either way - a mesh
        field sent to it, or one it answers with - and so needs h5py on both
        sides of it (g4wire, stage 7)."""
        return bool(self.mesh_inputs())

    def needed_executable(self, options):
        """The program this connection runs, or "" where it runs none."""
        return options.get("executable", self.EXECUTABLE)

    def prepare(self, ctx=None):
        self._geometry = None
        self._composition = None
        super().prepare(ctx)

    def for_this_call(self, options, request):
        """The options this one call's worker is handed, and the lines its log says of them: the connection's own,
        nothing said, unless a bridge varies one call by call (OpenMC's seed_per_call)."""
        return options, []

    def evaluate(self, request, ctx=None):
        container_name = None
        options = {}
        try:
            options = self.options()
            options, said = self.for_this_call(options, request)
            if self.is_reference_case(options):
                if options.get("fixed_geometry") is not True:
                    raise ValueError("reference-case bridge requires fixed_geometry=true")
                identity = json.dumps(request.geometry, sort_keys=True, allow_nan=False)
                if self._geometry is not None and identity != self._geometry:
                    raise ValueError("geometry changed: reference-case bridge requires remeshing/remapping")
                self._geometry = identity
                # A bridge that rebuilds its materials from the live density
                # tolerates that density moving; one holding a fixed mesh mass
                # does not, and would silently solve last step's problem.
                composition = json.dumps({r.name: [r.composition, r.elements, r.phase] +
                                          ([] if self.TRACKS_DENSITY else [r.density, r.mass_kg])
                                          for r in request.regions}, sort_keys=True, allow_nan=False)
                if self._composition is not None and self._composition != composition:
                    raise ValueError("composition changed: reference-case material mapping must be updated")
                self._composition = composition
            root = Path(options.get("workdir", "engine_runs")).resolve()
            root.mkdir(parents=True, exist_ok=True)
            folder = Path(tempfile.mkdtemp(prefix=self.ID + "_", dir=root))
            if options.get("runtime") == "docker":
                container_name = "g4solver-" + uuid.uuid4().hex
            argv, worker_options = self.worker_argv(options, folder, container_name)
            # A mesh's arrays go in their own file beside the JSON, which
            # names it and its digest (g4wire, stage 7).
            keys = {}
            sent = g4wire.dehydrate(request.to_dict(), str(folder / "request.vtkhdf"),
                                    keys)
            request.remember_verdicts(keys)
            payload = {"engine": self.ID, "options": worker_options, "request": sent}
            (folder / "request.json").write_text(json.dumps(payload, allow_nan=False), encoding="utf-8")
            done = subprocess.run(argv, capture_output=True, text=True,
                                  timeout=positive(options.get("timeout", 600)), shell=False)
            (folder / "worker.log").write_text(done.stdout + done.stderr, encoding="utf-8")
            if done.returncode:
                raise RuntimeError(f"worker failed ({done.returncode}); see {folder / 'worker.log'}")
            response = Response.from_dict(g4wire.hydrate(
                json.loads((folder / "response.json").read_text(encoding="utf-8")),
                folder, "the response"))
            response.errors = response.validate(request.wants)
            response.log.extend(said)
            response.log.append(f"{self.ID} artifacts: {folder}")
            return response
        except Exception as error:
            return Response(errors=[f"{self.name}: {error}"])
        finally:
            if container_name:
                # The Docker CLI may time out while its container still runs.
                # Remove only the unique container created by this invocation.
                try:
                    subprocess.run([docker_executable(options), "rm", "-f", container_name],
                                   capture_output=True, timeout=15)
                except (OSError, subprocess.TimeoutExpired):
                    pass


class CanteraAdapter(NativeAdapter):
    ID, LABEL, MODULE = "cantera", "Cantera gas reaction rates", "cantera"
    PRODUCES = ("heat_source",)
    # Per-species rates are named for species this adapter cannot know in
    # advance, so the family is declared rather than the members.
    PRODUCES_PREFIXES = ("mole_rate.",)
    NEEDS = ("temperature",)
    REQUIRED = ("mechanism",)
    OPTIONAL_REFERENCE = ("mechanism",)     # or a mechanism Cantera ships with
    BODY_READS = {
        "composition": "the gas's mole fractions, mapped to the mechanism's species",
        "density": "the gas's density",
        "phase": "refused unless it is a gas",
        "temperature": "the gas's temperature, where no input carries one",
        "volume_m3": "the volume the rates are taken over",
    }


class OpenMCAdapter(NativeAdapter):
    ID, LABEL, MODULE = "openmc", "OpenMC transport on a reference model", "openmc"
    # activity and decay_heat come from a depletion run rather than a
    # statepoint; the connection's `depletion` block is what selects that path.
    PRODUCES = ("k_eff", "neutron_flux", "heat_source", "power_density",
                "activity", "decay_heat", "beta_eff", "generation_time",
                "k_live", "k_live_sigma")
    NEEDS = ("temperature",)
    REQUIRED = ("model", "regions", "source_rate")
    REFERENCE = ("model", "cross_sections")
    EXECUTABLE = "openmc"
    REFERENCE_CASE = True
    TRACKS_DENSITY = True   # materials are rebuilt from the live density
    BY_BODY = dict(NativeAdapter.BY_BODY, regions=keyed)
    # a {"void": true} entry is the connection's word that the body holds nothing (M2-6 (g), M2-14a r2)
    STATED_EMPTY = {"regions": keyed_void}
    BODY_READS = {
        "density": "the model's material rebuilt at the body's density",
        "nuclides": "the inventory an engine burned it to, where one did",
        "temperature": "the material's temperature, where no input carries one",
        "volume_m3": "the body's volume, for its cells and a depletion's amounts",
    }
    NAMED_READS = {"depletion_driving": "a depletion's power_from"}
    STATES = {"composition": "regions.<body>.material_id, a material of the model file"}

    def named_body_reads(self, options=None):
        options = self.options() if options is None else options
        source = (options.get("depletion") or {}).get("power_from")
        if source in BODY_KEYS:
            return [(BODY_KEYS[source], None, f"named by the depletion's power_from "
                                              f"({source}), where no input carries it")]
        return []

    def bodies_handed(self, answering, bodies):
        """In the app's own geometry the transport holds every body the connection gives matter (keyed less
        keyed_void), so each is handed at its own density, beside those it answers for (M2-14b). A reference model
        file's materials are the file's own, so there only `where` is handed, as before."""
        options = self.options()
        if options.get("geometry") != "app":
            return super().bodies_handed(answering, bodies)
        regions = options.get("regions") or {}
        given = set(keyed(regions)) - set(keyed_void(regions))
        return [name for name in bodies if name in given or name in answering]

    def carries_mesh(self):
        """A mesh tally it answers with, or temperature it is sent on a mesh."""
        return bool(self._tallied("meshes") or self.mesh_inputs())

    def advances_composition(self):
        """A depletion's carried state is its bodies' nuclides; a restart's is a source bank's digest, which burns
        nothing (stage 9, M1-F4). No fallback: a connection that cannot be read stops the claim by its own error,
        rather than let a burner through unclaimed."""
        depletion = self.options().get("depletion")         # read first: carries_state() swallows an unreadable one
        return bool(depletion) and self.carries_state()

    def recoverable(self):
        """
        True, a restart's too (stage 9, M1-2b; Gate's rulings (c) and (A)): what a restarted call carries is the
        DIGEST of the last call's final source bank - eight integers and a t0, numbers alone, as the engine door
        asks - and putting that back puts the engine back. The bank is kept in restart_banks/ under its own sha256, so
        it cannot be rewritten without its name ceasing to fit; it is checked against its name on use
        (`openmc_restart`); so a rewound sweep finds the same bytes and runs at the same seed, which is not the same
        double: OpenMC on threads does not repeat its last digits (Gate's ruling at M1-3c's close). A bank gone or
        changed is refused by name, never used silently. The rule this keeps (`Adapter.recoverable`) is about state
        that cannot be put back; this can.
        """
        return True

    def check(self, options, container):
        try:
            _seed_per_call(options)
            _entropy_mesh(options)
        except ValueError as error:
            return False, str(error)
        return super().check(options, container)

    def for_this_call(self, options, request):
        """
        seed_per_call (stage 9, M1-3d; Gate's rulings (g) and of 10:05): a call runs at the connection's seed plus its
        call index - the position of its t0 in the use's own stated `at`, matched by the one matcher the use's firing
        asks (`named_time_index`) - and says so. The index is read from the statement, never from the calls made: a
        re-ask, a go-back, a fresh adapter, a split run's resumed half and a new process all run a step at its own
        seed, not a new draw, and distinct named times run at distinct seeds. (The same seed is not the same double:
        OpenMC on threads does not repeat its last digits, Gate's ruling at M1-3c's close.) A t0 that is none of the
        use's `at` is refused, never given a seed by a count. Without seed_per_call every call runs at the
        connection's one seed and nothing is said, as before.
        """
        if not _seed_per_call(options):
            return options, []
        n = named_time_index([float(t) for t in options["at"]], float(request.t0))
        if n is None:
            raise ValueError(f"seed_per_call: t0 {request.t0:g} s is none of the use's at {options['at']!r}, so it has "
                             f"no seed of its own; it is refused rather than given one by a count")
        seed = options["seed"] + n
        return dict(options, seed=seed), [f"seed {seed}: the connection's {options['seed']} + call {n} (seed_per_call)"]

    def needs(self):
        """What it reads, including the power a depletion was told to burn at.

        Added here rather than left for the connection to list as well: a
        depletion that names `power_from` and forgets to also put it in
        `needs` would have no port for the power to arrive on, read zero, and
        burn nothing - a decay-only run presented as a burn.
        """
        wanted = list(super().needs())
        source = (self.options().get("depletion") or {}).get("power_from")
        if source and source not in wanted:
            wanted.append(source)
        return wanted

    # A statepoint's tally can be split along the body or over a mesh, for
    # what a transport scores; a depletion answers a number per body.
    FIELD_WHEN = {quantity: (f"a connection that names a profile tally or a "
                             f"mesh tally of {quantity} for the body")
                  for quantity in ("neutron_flux", "heat_source", "power_density")}

    def mesh_outputs(self):
        """What the connection tallies over a mesh, for any of its bodies."""
        try:
            regions = self.options().get("regions") or {}
        except Exception:
            return ()
        return tuple(sorted({quantity for entry in regions.values()
                             if isinstance(entry, dict)
                             for quantity in (entry.get("meshes") or {})}))

    def _tallied(self, key, region=None):
        """The quantities the connection names a `key` tally for - "profiles"
        or "meshes" - in `region`, or in any body; none where it burns a
        schedule, whose answers are one number a body (`deplete_openmc`)."""
        try:
            options = self.options()
        except Exception:
            return ()
        if options.get("depletion"):
            return ()
        regions = options.get("regions") or {}
        entries = ([regions.get(region)] if region is not None
                   else list(regions.values()))
        return tuple(sorted({quantity for entry in entries
                             if isinstance(entry, dict)
                             for quantity in (entry.get(key) or {})}))

    def profile_outputs(self):
        """What the connection names a profile tally for, in any body."""
        return self._tallied("profiles")

    def sends_profile(self, quantity, region):
        return quantity in self._tallied("profiles", region)

    def sends_mesh(self, quantity, region):
        return quantity in self._tallied("meshes", region)

    def mesh_kind(self, quantity):
        """Heating is watts in each bin, and sums; a flux or a power density
        is a value at that place."""
        return "total" if quantity == "heat_source" else "local"

    def mesh_inputs(self):
        """Temperature, where the connection names transport cells to hold it."""
        try:
            regions = self.options().get("regions") or {}
        except Exception:
            return ()
        return (("temperature",) if any(isinstance(e, dict) and e.get("cells")
                                        for e in regions.values()) else ())

    def mesh_as_given(self):
        """
        OpenMC holds no mesh of a body; it holds cells.

        A temperature that arrives on someone else's mesh is averaged by volume
        over each transport cell the connection names, with OpenMC's own
        geometry deciding which cell each part of the mesh is in - so nothing is
        carried onto a mesh for it first.
        """
        return self.mesh_inputs()

    def app_geometry(self, options=None):
        """Whether this connection's transport geometry is the app's own -
        built from the bodies by g4openmc_app (stage 8, M1b) - not a model file."""
        try:
            options = self.options() if options is None else options
        except Exception:
            return False
        return options.get("geometry") == "app"

    def required_keys(self, options):
        """A model file's connection names its model; one whose geometry is the
        app's names no file, and states the run's batches instead (stage 8)."""
        if self.app_geometry(options):
            return ("regions", "source_rate", "batches", "inactive", "particles")
        return self.REQUIRED

    def is_reference_case(self, options):
        """A geometry the app describes may change between calls - it is the
        app's to change, and the transport follows it (stage 8, M1)."""
        return False if self.app_geometry(options) else self.REFERENCE_CASE

    def refuses(self, regions, geometry):
        """A body it would track that is placed anywhere but its own origin.
        OpenMC's cells are wherever the connection's model file puts them, and
        nothing tells that file where the app placed a body: the transport
        would hold one geometry and the mesh another, and a carry between them
        would map between places that do not overlap (stage 6b, Gate's Q2 and
        C3). Asked at compile, on the connection, so it covers the heating
        carried out, the temperatures carried in and the volumes compared
        alike. A placed body under a transport engine waits for its geometry
        described from the app's own (stage 8, DAGMC).

        So does an instance of a repeated body, which is refused by the name of
        the rule somebody wrote - even the one the rule leaves at the
        description's own origin: a lattice is OpenMC's own to describe, and
        stage 8's (M3c; Gate's C3)."""
        table = g4placement.instance_table(geometry)
        described = []
        for region in regions:
            if region in table and table[region][0] not in described:
                described.append(table[region][0])
        repeated = g4placement.refuse_repeated(
            described, "OpenMC", "tracks the cells its model file describes, "
            "one cell for each body it names")
        volumes = {v.get("name"): v for v in g4placement.volumes(geometry)}
        if self.app_geometry():
            # The cells are made from the bodies where the app puts them, so a
            # moved body is followed; a turned one is not yet (stage 8, M1b).
            turned = [r for r in regions if r in volumes and r not in table
                      and g4placement.turned(volumes[r])]
            placed = (f"OpenMC builds its cells from the app's bodies and holds no "
                      f"rotation yet: {', '.join(turned)} is turned - state it "
                      f"unturned" if turned else "")
        else:
            placed = g4placement.refuse_placed(
                [volumes[r] for r in regions if r in volumes and r not in table],
                volumes, "OpenMC", "tracks the cells its model file describes, "
                "where that file puts them")
        return " ".join(said for said in (repeated, placed) if said)


class CalculixAdapter(NativeAdapter):
    """
    A CalculiX deck somebody wrote, and the fields it computes.

    Every answer comes back as values at the nodes of the deck's own mesh -
    the stress tensor, its von Mises stress, the equivalent strain, the size
    of the displacement, the temperature - and nothing is reduced on the way.
    Which number of a field a question wants is named on the study's goal
    (stage 4). A connection that still names a `reduction` is refused
    and told where the choice went.
    """

    ID, LABEL = "calculix", "CalculiX reference mesh"
    ALIASES = ("fem",)
    PRODUCES = ("stress_vm", "stress", "strain", "displacement",
                "displacement_vector", "temperature")
    NEEDS = ("temperature",)
    REQUIRED = ("case", "outputs")
    REFERENCE = ("case",)
    EXECUTABLE = "ccx"
    REFERENCE_CASE = True
    BY_BODY = dict(NativeAdapter.BY_BODY, outputs=keyed_per_quantity,
                   origin=keyed)
    NAMED_READS = {"render": "the deck's {{quantity:Body}} tokens"}

    def named_body_reads(self, options=None):
        options = self.options() if options is None else options
        case = Path(str(options.get("case") or ""))
        return deck_reads([case.read_text(encoding="utf-8")] if case.is_file() else [])

    FIELD_WHEN = {quantity: ("a connection whose deck and outputs name the "
                             "body's element set")
                  for quantity in PRODUCES}

    def carries_mesh(self):
        """Every answer is a field on the deck's mesh."""
        return True

    def mesh_outputs(self):
        """Everything: a CalculiX answer is a field on the deck's mesh."""
        return self.PRODUCES

    def mesh_kind(self, quantity):
        """A stress, a strain, a displacement, a temperature: values at places."""
        return "local"

    def check(self, options, container):
        outputs = options.get("outputs") or {}
        bodies = set()
        for quantity, per_body in outputs.items():
            if not isinstance(per_body, dict):
                return False, f"outputs.{quantity} must map a body to its element set"
            for body, entry in per_body.items():
                bodies.add(body)
                if isinstance(entry, dict) and "reduction" in entry:
                    return False, (
                        f"outputs.{quantity}.{body} names a reduction "
                        f"({entry['reduction']!r}). CalculiX's answers come back "
                        f"as fields, and which number of a field a question "
                        f"wants is the study's to say, on its goal - "
                        f"\"reduce\": \"{entry['reduction']}\". Take it out of "
                        f"the connection.")
                if not isinstance(entry, dict) or not entry.get("set"):
                    return False, (f"outputs.{quantity}.{body} must name the "
                                   f"element set that is {body}")
        for body in sorted(bodies):
            origin = (options.get("origin") or {}).get(body)
            if (not isinstance(origin, (list, tuple)) or len(origin) != 3):
                return False, (
                    f"say where {body}'s centre is in the deck's coordinates - "
                    f"\"origin\": {{\"{body}\": [x, y, z]}}. Fields come back in "
                    f"the body's own frame, and a place in the deck's frame "
                    f"read as one in the body's would be somewhere else, "
                    f"silently.")
        return True, ""


def boundary_by_body(boundary):
    """
    Whether a `boundary` map names bodies: True where every value is a body's
    own map of its faces - a dict holding neither `input` nor `region`, which
    are what a held value read off the model holds - and False where every one
    holds a face, as a connection covering one body states them. A map that
    mixes the two is refused (ValueError), here, in these words.

    The one test, asked by every reader of the key: the worker
    (`_boundary_for`), the connection's `check`, the engine page
    (`g4interview._by_body`), the carry of a renamed face (`g4spatialpage`)
    and the one rule for a name (`g4study.EngineUse.bodies_named`, through
    `MeshedHeatAdapter.BY_BODY`). One stated key, one reading: the name rule
    had kept a copy that read a face as a body (stage 6b, review 8, B1).
    """
    nested = [value for value in boundary.values() if isinstance(value, dict)
              and not {"input", "region"} & set(value)]
    if nested and len(nested) != len(boundary):
        raise ValueError(
            "boundary mixes per-body entries with bare faces; state every "
            "body, or state faces for the single body this covers")
    return bool(nested)


def _boundary_bodies(boundary):
    """The bodies a `boundary` names: its keys where it is kept by body, and
    none where it states one body's faces - that body is its `where`. A map
    that mixes the two names none here: `check` refuses it, in its words."""
    try:
        return (list(boundary) if isinstance(boundary, dict)
                and boundary_by_body(boundary) else [])
    except ValueError:
        return []


def loss_by_body(loss):
    """
    Whether a `loss` map names bodies: True where it holds no `watts` - each key
    a body, its value that body's {"watts", "at", "surroundings", "faces"} - and
    False where it states the one body's loss its `where` names. A map that
    mixes the two is refused (ValueError), here, in these words.

    The one test, asked by the worker (`films_for`) and by the one rule for a
    name (`MeshedHeatAdapter.BY_BODY`, through `_loss_bodies`) - one stated key,
    one reading, as `boundary_by_body` is (stage 8, M3-6's G3). A LIST is the
    one body's losses, each over its own faces (stage 9, M3, piece 3): False.
    A map holding a `law` (stage 9, M5 P-8) is one body's loss, as one holding
    `watts` is; its `law` value is that loss's own map, not a body's entry.
    """
    if isinstance(loss, list):
        return False
    if "watts" not in loss and "law" not in loss:
        return True
    if any(isinstance(value, dict) for key, value in loss.items() if key != "law"):
        raise ValueError(
            "loss mixes per-body entries with one body's watts; state every "
            "body's loss, or one loss for the single body this covers")
    return False


def one_loss_one_body(options):
    """Refuse (ValueError) one body's loss - a `loss` map with `watts` - on a
    connection whose `where` names more than one body. Watts are a body's and
    are not shared: read as "one for all" each body would lose all of them
    (review 37, AK3: 57.65 W lost for a stated 30 W). A loss by body, or a
    mixed map (the worker refuses that in its own words), passes here. Asked
    by the worker (`films_for`) and by `check`. A list of losses is one
    body's too (stage 9, M3, piece 3), refused on more than one body alike."""
    loss = options.get("loss")
    if isinstance(loss, list) and loss:
        where = options.get("where") or ()
        where = [where] if isinstance(where, str) else [str(body) for body in where]
        if len(where) > 1:
            raise ValueError(
                f"loss states one body's {len(loss)} losses, and where names "
                f"{', '.join(where)}: watts are a body's and are not shared - each "
                f"would lose all of them. State the losses by body, {{body: [{{watts, "
                f"at, surroundings, faces}}, ...]}} for each")
        return
    if not isinstance(loss, dict) or not loss:
        return
    try:
        if loss_by_body(loss):
            return
    except ValueError:
        return
    where = options.get("where") or ()
    where = [where] if isinstance(where, str) else [str(body) for body in where]
    if len(where) > 1 and "law" in loss:
        law = loss.get("law") if isinstance(loss.get("law"), dict) else {}
        raise ValueError(
            f"loss states one body's law, A {law.get('A')} W/K^4 and B {law.get('B')} W/K, and where names "
            f"{', '.join(where)}: a loss is a body's and is not shared - each "
            f"would lose all of it. State the loss by body, {{body: {{law, "
            f"surroundings, faces}}}} for each")
    if len(where) > 1:
        raise ValueError(
            f"loss states one body's {loss.get('watts')} W, and where names "
            f"{', '.join(where)}: watts are a body's and are not shared - each "
            f"would lose all of them. State the loss by body, {{body: {{watts, "
            f"at, surroundings, faces}}}} for each")


def _after_bodies(after):
    """The bodies a stated change names: those its draw and its loss name kept by body (stage 9, M3, piece 4), by
    the same two rules as the connection's own draw and loss."""
    if not isinstance(after, dict):
        return []
    return _boundary_bodies(after.get("draw") or {}) + _loss_bodies(after.get("loss") or {})


def _loss_bodies(loss):
    """The bodies a `loss` names: its keys where it is kept by body, and none
    where it states one body's loss - that body is its `where`. A map that
    mixes the two names none here: the worker refuses it, in its words."""
    try:
        return list(loss) if isinstance(loss, dict) and loss_by_body(loss) else []
    except ValueError:
        return []


class MeshedHeatAdapter(NativeAdapter):
    """Conduction on a mesh built from the app's own geometry.

    Every other bridge here is handed a case somebody wrote: the app has a
    body, the solver has a mesh, and nothing checks the two describe the same
    object. This one has no case. It reads the body out of the request's own
    geometry, meshes it, names the boundary surfaces from where they are, and
    writes the deck itself - so there is no second geometry to keep in step,
    and `fixed_geometry` is not required because there is nothing to drift
    away from.

    A boundary condition names a face rather than a node set: `side`, `outer`,
    `z+` and so on, which are the names `g4volmesh` gives. Its value may be a
    number or another quantity the model already has, so a wall held at the
    coolant's temperature is stated as one.

    `backend` says who solves it. `calculix` writes the deck and runs the
    solver, as it always has. `g4fem` solves the same mesh in process with the
    app's own finite-element backend (stage 5), which needs no solver
    installed and is the route a study takes into that backend: the two are
    linear tetrahedra either way, and `tests/check_fem_calculix.py` holds them
    to each other on one mesh.

    Two held faces that meet share the nodes along their edge. Held at the same
    value there is nothing to decide; held at two, the connection says which
    face keeps the edge - `edge_precedence`, a list of faces in the order they
    keep one, or per body like `boundary` - or it is refused. One contract for
    both backends, applied by this bridge before either runs: CalculiX used to
    let whichever face's name sorted last win, and the app's backend refused.
    """

    ID, LABEL = "meshfem", "conduction on a mesh built from the geometry"
    BACKENDS = ("calculix", "g4fem")
    PRODUCES = ("temperature", "energy_balance", "displacement_vector",
                "energy_stored", "energy_lost", "energy_stored_coupled",
                "energy_stored_node_b", "energy_into_node_b", "temperature_node_b")
    NEEDS = ("heat_source",)
    REQUIRED = ("mesh_size", "conductivity", "boundary")
    EXECUTABLE = "ccx"
    # `where`, and three maps that may be kept by body: the held faces, which
    # face keeps an edge (`_precedence_for`), and the conductivity
    # (`_conductivity_for`) - each a map by body or one statement for all.
    # A transient body's films (`_boundary_for`, as boundary) and its loss
    # (`loss_by_body`), each read by the worker's own test (stage 8, M3-6's G3).
    # An expansion table's zero (`expansion_zero_for`, M5 P-9) is one for all
    # or a map by body, as the expansion beside it is.
    BY_BODY = dict(NativeAdapter.BY_BODY, boundary=_boundary_bodies,
                   edge_precedence=keyed, conductivity=keyed,
                   expansion=keyed, youngs_modulus=keyed, poisson_ratio=keyed,
                   expansion_reference=keyed, expansion_zero=keyed, film=_boundary_bodies,
                   loss=_loss_bodies, draw=_boundary_bodies, after=_after_bodies)
    BODY_READS = {"temperature": "the body's starting temperature on the mesh, "
                                 "where no input carries one",
                  # stage 8, M3-6's G5: read since M3-3 (0cbb9ed), converted since F8 (437c125)
                  "density": "the body's density in g/cm3, as every body's is (the mixture's "
                             "effective_density), read on the transient path for rho c and "
                             "converted to kg/m3"}
    NAMED_READS = {"_boundary_value": "a held face's {\"input\": quantity}"}
    # A free thermal expansion's constants are stated here as the conductivity
    # is - no engine reads a material property of a body (stage 7b, M1a) - and
    # asked only where a study asks for displacement_vector (stage 8, M1a).
    STATES = {"conductivity": "conductivity", "expansion": "expansion",
              "youngs_modulus": "youngs_modulus", "poisson_ratio": "poisson_ratio"}

    def states(self, options=None):
        """The conductivity always; a free expansion's constants where the
        connection states them. A heat solve that states none ran on none, and
        its saved run does not say they were stated (the scratch run_all before
        stage 8 M1's line: a slab's record said all three)."""
        options = options or {}
        return {prop: option for prop, option in self.STATES.items()
                if prop == "conductivity" or option in options}

    def named_body_reads(self, options=None):
        options = self.options() if options is None else options
        out = []

        def walk(node):
            if isinstance(node, dict):
                quantity = node.get("input")
                if isinstance(quantity, str) and quantity in BODY_KEYS:
                    out.append((BODY_KEYS[quantity], node.get("region"),
                                f"named by a held face's input {quantity!r}, where "
                                f"no input carries it"))
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)
        walk(options.get("boundary"))
        return out
    # No REFERENCE_CASE: the geometry *is* the case, so a change in it is a
    # remesh rather than a mismatch to refuse.

    def carries_mesh(self):
        """It meshes the body, is sent heat on that mesh, and answers on it."""
        return True

    def backend(self, options=None):
        """Which solver this connection asks for."""
        chosen = str((options if options is not None
                      else self.options()).get("backend", "calculix")).lower()
        if chosen not in self.BACKENDS:
            raise ValueError(f"meshfem's backend is "
                             f"{' or '.join(self.BACKENDS)}, not {chosen!r}")
        return chosen

    def needed_modules(self, options):
        # The mesh is built here in either case; the app's own backend has to
        # be importable where the worker runs, and CalculiX is a program
        # rather than a package.
        return ["skfem"] if self.backend(options) == "g4fem" else []

    def needed_executable(self, options):
        if self.backend(options) == "g4fem":
            return ""
        return options.get("executable", self.EXECUTABLE)

    def required_keys(self, options):
        # A transient body stores heat and needs no held face (stage 8, M3-3),
        # so `boundary` is not asked of it here: check() then judges it by the
        # narrowed rule. Asked before check() runs, the full list refused the
        # very case the narrowing was for (M3-3/M3-4's tier row, 20 Oct).
        if options.get("transient"):
            return tuple(key for key in self.REQUIRED if key != "boundary")
        return self.REQUIRED

    def answers_at_step_end(self):
        # A transient connection answers each call with its backward-Euler
        # state at the step's end (stage 8, M3-3; review 37, AK1).
        return bool(self.options().get("transient"))

    def check(self, options, container):
        try:
            self.backend(options)
        except ValueError as error:
            return False, str(error)
        if float(options.get("mesh_size", 0) or 0) <= 0:
            return False, "meshfem needs a positive mesh_size in metres"
        try:
            stated_capacities(options)           # a2's two keys (stage 9, M3; GATE_M3_A2_CODE_WORD)
            stated_node_b(options)               # node B (stage 9b, R-127)
            stated_decay_heat(options)           # the decay heat (stage 9b P-I, R-371, R-372)
        except ValueError as error:
            return False, str(error)
        if options.get("transient"):
            # A transient body stores heat, so it needs no held face: insulated
            # all round it heats as its source and capacity say (stage 8,
            # M3-3). It needs its capacity, and the app has to carry its
            # temperatures from one call to the next.
            if not options.get("carry_state"):
                return False, ("a transient meshfem connection carries its temperatures from one macro step to the "
                               "next: state carry_state true, or each call would start over from the beginning")
            if options.get("specific_heat") is None and options.get("fuel_capacity_J_per_K") is None:
                return False, ("a transient meshfem connection needs specific_heat (J/kg/K, one number or a table "
                               "of [K, value] pairs): the capacity is what makes it transient")
            # g4fem is the run of record's backend; CalculiX's own transient is
            # the cross-check (stage 8, M3-3), asked through the same switch.
            try:
                _stated_edges_agree(options)
                one_loss_one_body(options)
                sets = _after_sets(options)          # a stated change's form and its loss (stage 9, M3, piece 4)
                if sets is not None:
                    one_loss_one_body(sets[2])
            except ValueError as error:
                return False, str(error)
            return True, ""
        boundary = options.get("boundary")
        if not isinstance(boundary, dict) or not boundary:
            return False, ("meshfem needs at least one boundary face held at a "
                           "temperature; a body with none has no steady answer")
        for body in options.get("where") or []:
            if not _boundary_for(boundary, body):
                return False, (f"{body} has no held face. Every surface "
                               f"insulated has no steady answer, so state one "
                               f"or take the body out of `where`.")
        try:
            _stated_edges_agree(options)
        except ValueError as error:
            return False, str(error)
        return True, ""

    def refuses(self, regions, geometry):
        """A held face, or one in `edge_precedence`, that a body does not have.

        Known from the geometry with no mesher - a box's faces from its shape,
        a part's from its record, and the faces bodies share from the
        geometry's interfaces - so it is refused when the study compiles and
        not by the solve (stage 6, second review, H1).
        """
        import g4volmesh
        options = self.options()
        volumes = {v.get("name"): v for v in g4placement.volumes(geometry)}
        for region in regions:
            volume = volumes.get(region)
            if volume is None:
                continue
            try:
                shared = g4volmesh.interfaces_of(
                    region, (geometry or {}).get("interfaces"))
            except g4volmesh.MeshError as error:
                return str(error)
            has = set(g4volmesh.face_names(volume)) | set(shared)
            if not has:
                continue                # a shape this cannot name the faces of
            try:
                named = list(_boundary_for(options.get("boundary") or {}, region)) \
                    + list(_precedence_for(options, region))
            except ValueError:
                continue                # `check` says what is wrong with those
            stray = sorted({face for face in named if face not in has})
            if stray:
                return (f"{region} has no face called {', '.join(stray)}; it "
                        f"has {', '.join(sorted(has))}. A face is held by its "
                        f"name, so a name that was changed or taken away has "
                        f"to be cleared on the engine's page, or given back.")
        return _apart(regions, geometry)

    def remarks(self, regions, geometry):
        """A CAD part whose file is no longer the one its record describes.

        Said when the study compiles, from the digest, which needs no mesher -
        so it is said whichever path meshes the part: the worker's, which has
        notes of its own, or the app's (`mesh_for`), which hands on a mesh and
        has nowhere to put one (stage 6, first review, F3).
        """
        import g4cad
        volumes = {v.get("name"): v for v in g4placement.volumes(geometry)}
        said = []
        for region in regions:
            volume = volumes.get(region) or {}
            if volume.get("shape") not in g4cad.SHAPES:
                continue
            try:
                if g4cad.changed(volume.get("params") or {}, region):
                    said.append(
                        f"{region}: its part file has changed since its faces "
                        f"were named and its size recorded - the digest "
                        f"differs. It is opened as it is now: names that no "
                        f"longer fit a face, or a size that is no longer the "
                        f"record's, stop the run and say so.")
            except g4cad.CadError:
                continue            # a file that is not there is `lacks`'s
        return said

    def lacks(self, regions, geometry):
        """A CAD part whose file is not where its record says it is."""
        import g4cad
        volumes = {v.get("name"): v for v in g4placement.volumes(geometry)}
        for region in regions:
            volume = volumes.get(region) or {}
            if volume.get("shape") not in g4cad.SHAPES:
                continue
            try:
                # its own file, or the files of what it was made of
                for params in g4cad.files_of(volume.get("params") or {}):
                    g4cad.locate(params, region)
            except g4cad.CadError as error:
                return str(error)
        return ""

    def mesh_inputs(self):
        """Heat, as watts at the nodes of the mesh this bridge solves on."""
        return ("heat_source",)

    def advances_composition(self):
        """What it carries is its temperatures, and it publishes no composition: it burns nothing (stage 9,
        M1-F4)."""
        return False

    def shape_alone(self):
        """Under heat_shape "live" (stage 9, M1-2e), the heat an engine hands
        on this mesh is the power's shape; its watts are not used, and the
        number is the scalar heat_source's."""
        try:
            return ("heat_source",) if self.options().get("heat_shape") == "live" else ()
        except Exception:
            return ()

    FIELD_WHEN = {"temperature": ("a connection that names its mesh size, "
                                   "conductivity and boundary"),
                  "displacement_vector": ("a connection that also states the "
                                          "body's expansion, youngs_modulus, "
                                          "poisson_ratio and "
                                          "expansion_reference, on the CalculiX "
                                          "backend")}

    def mesh_outputs(self):
        """Temperature at those nodes: what was solved, before any reduction;
        and, where asked, the displacement of a free thermal expansion."""
        return ("temperature", "displacement_vector")

    def profile_outputs(self):
        """And the same temperature binned along the body, with it - the
        worker's `to_field`. Its energy balance is a number and nothing else."""
        return ("temperature",)

    def mesh_kind(self, quantity):
        return "local"

    def mesh_for(self, region, geometry):
        """
        The body meshed here, in the app, once.

        So that the values carried onto it and the solve that reads them are
        on one mesh, rather than two meshings of one geometry that happen to
        agree. The worker is sent this mesh and uses it as given.
        """
        import g4volmesh
        options = self.options()
        volumes = {v["name"]: v for v in g4placement.volumes(geometry)}
        if region not in volumes:
            raise ValueError(f"the geometry has no body called {region} to mesh")
        body = g4volmesh.meshed_alone(volumes[region], list(volumes.values()),
                                      (geometry or {}).get("interfaces"))
        body.mesh(size=positive(options["mesh_size"]),
                  min_quality=finite(options.get("min_quality", 0.05)))
        # Recorded here, where OpenCASCADE is: how much of the geometry the
        # elements enclose, each face, and gmsh's quality of every element.
        # The worker is sent the mesh and cannot measure any of that - nor
        # judge the shortfall against a stated tolerance, which is done here,
        # and said in the record that travels with the mesh (stage 6b).
        record = body.record()
        lines = body.record_lines()
        against = mesh_against_geometry(record, options, region)
        if against:
            lines[against_key(region)] = against
        self._records = getattr(self, "_records", {})
        self._records[region] = lines
        self._deficits = getattr(self, "_deficits", {})
        if record.get("deficit") is not None:
            self._deficits[region] = (str(record["mesh"]), float(record["deficit"]))
        return body.to_mesh()

    def mesh_record(self, region):
        return dict(getattr(self, "_records", {}).get(region) or {})

    def mesh_deficit(self, region):
        return getattr(self, "_deficits", {}).get(region)


class OpenFOAMAdapter(NativeAdapter):
    """
    An OpenFOAM case somebody wrote, and what it computed on its patches.

    An output names a field and a patch, and comes back as the value at every
    face of the patch - stage 4 - or names a column of a function
    object's own file, a number the case was configured to compute.
    """

    ID, LABEL = "openfoam", "OpenFOAM reference case"
    ALIASES = ("cfd",)
    PRODUCES = ("htc", "mass_flow", "pressure", "temperature", "heat_flux",
                "velocity", "interface_balance")
    REQUIRED = ("case", "outputs", "commands", "end_time")
    REFERENCE = ("case",)
    REFERENCE_CASE = True
    BY_BODY = dict(NativeAdapter.BY_BODY, outputs=keyed_per_quantity,
                   origin=keyed)
    NAMED_READS = {"render": "the case's templates' {{quantity:Body}} tokens"}

    def named_body_reads(self, options=None):
        options = self.options() if options is None else options
        case = Path(str(options.get("case") or ""))
        files = [case / t for t in options.get("templates", [])] if case.is_dir() else []
        return deck_reads([f.read_text(encoding="utf-8") for f in files if f.is_file()])

    @staticmethod
    def _on_mesh(entry):
        """Whether an output comes back as values at places: a patch's faces,
        or - for two participants - every cell of one of them."""
        return isinstance(entry, dict) and bool(entry.get("patch") or entry.get("cells"))

    def carries_mesh(self):
        """An output that names a patch comes back as a field on its faces."""
        try:
            outputs = self.options().get("outputs") or {}
        except Exception:
            return False
        return any(self._on_mesh(entry)
                   for per_body in outputs.values() if isinstance(per_body, dict)
                   for entry in per_body.values())

    def answers(self, quantity, region):
        """With two participants, only what the connection's outputs name for
        that body: a fluid's cells are not a solid's face. One case answers
        every quantity in every body, as before."""
        try:
            options = self.options()
        except Exception:
            return True
        if not options.get("participants"):
            return True
        return isinstance(((options.get("outputs") or {}).get(quantity) or {}).get(region),
                          dict)

    def participants(self):
        """{name: folder} of the case's preCICE participants, or {} for one case."""
        try:
            return dict(self.options().get("participants") or {})
        except Exception:
            return {}

    def _check_participants(self, options, container):
        """
        Two OpenFOAM participants and the preCICE configuration that couples
        them (stage 7b, M2): each named once, with its own folder and its own
        commands, the last of which is the coupled solver.
        """
        where, commands = options.get("participants"), options.get("commands")
        if not isinstance(where, dict) or len(where) < 2:
            return False, ("participants names each coupled case's folder: "
                           "{\"Fluid\": \"fluid-openfoam\", \"Solid\": \"solid-openfoam\"}")
        if not isinstance(commands, dict) or sorted(commands) != sorted(where):
            return False, ("with participants, commands is keyed by participant - "
                           "each its own list, the coupled solver last: "
                           + ", ".join(sorted(where)))
        for name, listed_ in commands.items():
            if not isinstance(listed_, list) or not listed_ or any(
                    not isinstance(c, list) or not c or not all(isinstance(x, str) for x in c)
                    or (not container and not shutil.which(c[0])) for c in listed_):
                return False, (f"commands.{name}: supply available OpenFOAM "
                               f"executable argument arrays, the coupled solver last")
        if not options.get("precice_config"):
            return False, "name the case's preCICE configuration: \"precice_config\""
        for quantity, per_body in (options.get("outputs") or {}).items():
            for body, entry in (per_body or {}).items():
                if not isinstance(entry, dict):
                    continue
                if entry.get("balance"):
                    if quantity != "interface_balance":
                        return False, (f"outputs.{quantity}.{body}: only "
                                       f"interface_balance is read as the balance")
                    sides = (options.get("interface") or {})
                    if not sides.get("solid") or not sides.get("fluid"):
                        return False, ("interface_balance needs the interface's two "
                                       "sides: \"interface\": {\"exports\", \"solid\", "
                                       "\"fluid\"}")
                    continue
                if entry.get("participant") not in where:
                    return False, (f"outputs.{quantity}.{body}: say which participant "
                                   f"it is read from - one of {', '.join(sorted(where))}")
                if entry.get("cells") and not entry.get("field"):
                    return False, f"outputs.{quantity}.{body} reads cells and names no field"
        return True, ""

    def check(self, options, container):
        """OpenFOAM runs a list of its own utilities, not one executable."""
        if options.get("participants") is not None:
            usable, why = self._check_participants(options, container)
            if not usable:
                return usable, why
        else:
            commands = options.get("commands", [])
            if not commands or any(not isinstance(c, list) or not c
                                   or (not container and not shutil.which(c[0]))
                                   for c in commands):
                return False, "supply available OpenFOAM executable argument arrays in commands"
        for quantity, per_body in (options.get("outputs") or {}).items():
            for body, entry in (per_body or {}).items():
                if not isinstance(entry, dict) or not self._on_mesh(entry):
                    continue
                if entry.get("cells"):
                    origin = (options.get("origin") or {}).get(body)
                    if not isinstance(origin, (list, tuple)) or len(origin) != 3:
                        return False, (
                            f"say where {body}'s centre is in the case's "
                            f"coordinates - \"origin\": {{\"{body}\": [x, y, z]}} in "
                            f"metres - so its cells come back in the body's own frame")
                    continue
                if entry.get("kind") not in ("total", "local"):
                    return False, (
                        f"outputs.{quantity}.{body} reads patch "
                        f"{entry['patch']}: say whether each face holds an "
                        f"amount (\"kind\": \"total\", which sums - a flux "
                        f"through it) or a value (\"local\", which averages by "
                        f"area - a pressure on it). It is never guessed.")
                origin = (options.get("origin") or {}).get(body)
                if not isinstance(origin, (list, tuple)) or len(origin) != 3:
                    return False, (
                        f"say where {body}'s centre is in the case's "
                        f"coordinates - \"origin\": {{\"{body}\": [x, y, z]}} in "
                        f"metres - so the patch's faces come back in the body's "
                        f"own frame")
        return True, ""

    def mesh_outputs(self):
        """What the connection reads off a patch, as values at its faces."""
        try:
            outputs = self.options().get("outputs") or {}
        except Exception:
            return ()
        return tuple(sorted({
            quantity for quantity, per_body in outputs.items()
            if isinstance(per_body, dict)
            and any(self._on_mesh(e) for e in per_body.values())}))

    FIELD_WHEN = {quantity: ("a connection whose output reads a patch of the "
                             "body - values on a face of it - or, for two "
                             "participants, every cell of one")
                  for quantity in PRODUCES}

    def sends_mesh(self, quantity, region):
        """Where the connection reads a patch, or a participant's cells, for
        that body."""
        try:
            entry = ((self.options().get("outputs") or {}).get(quantity)
                     or {}).get(region)
        except Exception:
            return False
        return self._on_mesh(entry)

    def mesh_support(self, quantity, region=None):
        """A patch is a surface of the body, not the body; a participant's
        cells fill it."""
        try:
            entry = ((self.options().get("outputs") or {}).get(quantity)
                     or {}).get(region) if region is not None else None
        except Exception:
            entry = None
        return "body" if isinstance(entry, dict) and entry.get("cells") else "face"

    def mesh_kind(self, quantity):
        """What the connection says each face holds, for that quantity - a
        cell field read off a participant holds a value ("local")."""
        try:
            per_body = (self.options().get("outputs") or {}).get(quantity) or {}
        except Exception:
            return None
        kinds = {("local" if e.get("cells") else e.get("kind")) for e in per_body.values()
                 if self._on_mesh(e)}
        return kinds.pop() if len(kinds) == 1 else None


class ThermoAdapter(NativeAdapter):
    """
    CALPHAD equilibrium through pycalphad, against a supplied database.

    Unlike the three bridges above, this one holds no mesh and no geometry. A
    thermodynamic database describes substances, not a shape, so a body may
    move, grow or change composition and the same database still answers for
    it - which is why `REFERENCE_CASE` is false here and true for the others.
    That distinction is the whole reason those checks are declared per class
    rather than tested by name.

    What it answers is where the system *ends up* at the current temperature,
    never how long it takes to get there. Equilibrium has no clock in it.
    """

    ID, LABEL, MODULE = "thermo", "CALPHAD equilibrium on a supplied database", "pycalphad"
    ALIASES = ("calphad",)
    PRODUCES = ("phase_fraction", "melt_fraction")
    # One per phase the database knows, and it cannot know which until it has
    # read the file, so the family is declared rather than its members.
    PRODUCES_PREFIXES = ("phase_fraction.",)
    NEEDS = ("temperature",)
    REQUIRED = ("database", "regions")
    REFERENCE = ("database",)
    REFERENCE_CASE = False
    BY_BODY = dict(NativeAdapter.BY_BODY, regions=keyed)
    BODY_READS = {
        "temperature": "the equilibrium's temperature, where no input carries one",
        "elements": "the composition, where regions.<body>.follow_composition is set",
    }
    STATES = {"composition": "regions.<body>.components"}


class OpenCourantAdapter(NativeAdapter):
    """
    OpenCourant (the community fork of OpenRadioss) on a structural model the app writes out.

    Stage 10, pieces 2 and 3: elastic parts, shells or bricks. The model is a JSON file the connection names -
    nodes, parts with their cells, ids and property, an elastic material, node sets, supports, a pressure table on a
    part, initial velocities, contacts between parts (the pair; the solver's penalty numbers apart), the end time,
    stop times and the output intervals (S10B_PLAN_3 (a), S10B_PLAN_7 (c)); the request is left as it is (Gate's
    R-823). The writer turns it into the solver's starter file and one engine file per stop in SI, with no number
    converted; the starter and each engine run as programs, each engine continuing from the last one's restart; the
    time history comes back through the build's own converter. What it hands back is the history the model names,
    beside the run folder: no quantity of the catalogue yet, so PRODUCES is empty and the history travels outside the
    Response (S10B_P2.md says so).
    """

    ID, LABEL = "opencourant", "OpenCourant on a structural model the app writes"
    REQUIRED = ("model", "build")
    REFERENCE = ("model", "build")
    REFERENCE_CASE = True


def cantera_rates(ct, options, body, temperature=None, composition=None):
    gas = ct.Solution(options["mechanism"])
    fractions = composition if composition is not None else body["composition"]
    mapping = options.get("species_map", {})
    mapped = {}
    for name, amount in fractions.items():
        species = mapping.get(name, name)
        amount = finite(amount)
        if amount < 0 or species not in gas.species_names:
            raise ValueError(f"invalid or unsupported Cantera species: {name}")
        mapped[species] = mapped.get(species, 0) + amount
    if sum(mapped.values()) <= 0:
        raise ValueError("Cantera needs a nonempty composition")
    # Snapshots use g/cm3; Cantera uses kg/m3. Mole fractions remain mole fractions.
    gas.TDX = (positive(temperature if temperature is not None else body["temperature"]),
               positive(body["density"]) * 1000, mapped)
    volume = positive(body["volume_m3"])
    rates = {name: finite(rate) * 1000 * volume
             for name, rate in zip(gas.species_names, gas.net_production_rates)}
    return gas, rates, finite(gas.heat_release_rate) * volume


@solver(CanteraAdapter)
def solve_cantera(request, options, folder):
    import cantera as ct
    values, coefficients = {}, {"mole_rates": {}}
    for body in request["regions"]:
        if body["phase"] != "gas":
            raise ValueError("Cantera bridge currently supports homogeneous gas phases only")
        gas, rates, heat = cantera_rates(ct, options, body,
                                         region_value(request, "temperature", body["name"]))
        values.setdefault("heat_source", {})[body["name"]] = heat
        coefficients["mole_rates"][body["name"]] = rates
        for species, rate in rates.items():
            values.setdefault("mole_rate." + species, {})[body["name"]] = rate
    return {"values": values, "coefficients": coefficients,
            "provenance": {"solver": f"Cantera {ct.__version__}",
                           "mechanism": Path(options["mechanism"]).name},
            "log": [f"Cantera {ct.__version__}; instantaneous mol/s and W; no hidden inventory advance"]}


# What the model builder wants to say about the invocation it just built.
# A module-level list is safe here and nowhere else: the worker process does
# exactly one job and then exits, so there is never a second build to confuse
# it with.
_model_notes = []

# The kinetics constants by delayed group (stage 8, M3-1): six, the count
# PointKinetics claims and the library's U-235 and U-238 carry.
KINETICS_GROUPS = 6
KINETICS_GROUPS_BETA = "kinetics constants by group (IFP beta)"
KINETICS_GROUPS_DECAY = "kinetics constants by group (decay)"


def kinetics_groups(sp):
    """beta_groups, lambda_groups and generation_time, each with `<name>_std_dev`, from a statepoint that carries the
    grouped tallies: beta_i by IFP (OpenMC's own get_kinetics_parameters, an array when its tally is grouped) and
    lambda_i = decay-rate_i / delayed-nu-fission_i on the fuel, summed over its cells, the sigmas propagated as
    independent."""
    kinetics = sp.get_kinetics_parameters()
    beta = list(kinetics.beta_effective) if kinetics.beta_effective is not None else []
    if len(beta) != KINETICS_GROUPS:
        raise ValueError(f"OpenMC's statepoint holds beta by {len(beta)} delayed groups, not {KINETICS_GROUPS}")
    if kinetics.generation_time is None:
        raise ValueError("OpenMC's statepoint holds no generation time")
    decay = sp.get_tally(name=KINETICS_GROUPS_DECAY)

    def by_group(score, value):
        values = [float(v) for v in decay.get_values(scores=[score], value=value).flatten()]
        if len(values) % KINETICS_GROUPS:
            raise ValueError(f"the {score} tally holds {len(values)} values, not a multiple of {KINETICS_GROUPS}")
        cells = len(values) // KINETICS_GROUPS
        # The filters are (cells, groups), so a group's values sit every KINETICS_GROUPS-th place.
        if value == "mean":
            return [sum(values[c * KINETICS_GROUPS + g] for c in range(cells)) for g in range(KINETICS_GROUPS)]
        return [math.sqrt(sum(values[c * KINETICS_GROUPS + g] ** 2 for c in range(cells)))
                for g in range(KINETICS_GROUPS)]

    rate, rate_sd = by_group("decay-rate", "mean"), by_group("decay-rate", "std_dev")
    nu, nu_sd = by_group("delayed-nu-fission", "mean"), by_group("delayed-nu-fission", "std_dev")
    if any(n <= 0.0 for n in nu):
        raise ValueError("a delayed group has no delayed-nu-fission on the fuel, so its decay constant is undefined")
    lam = [r / n for r, n in zip(rate, nu)]
    lam_sd = [abs(l) * math.sqrt((rs / r) ** 2 + (ns / n) ** 2) if r else 0.0
              for l, r, rs, n, ns in zip(lam, rate, rate_sd, nu, nu_sd)]
    return {"beta_groups": [finite(b.nominal_value) for b in beta],
            "beta_groups_std_dev": [finite(b.std_dev) for b in beta],
            "lambda_groups": [finite(v) for v in lam],
            "lambda_groups_std_dev": [finite(v) for v in lam_sd],
            "generation_time": finite(kinetics.generation_time.nominal_value),
            "generation_time_std_dev": finite(kinetics.generation_time.std_dev)}


def incoming_field(request, quantity, region, axis=None):
    """The distribution behind an input, when the model sent one.

    A worker sees fields as plain JSON, the same as everything else it is
    handed. Rebuilding one here rather than reading its lists directly keeps
    the remap - and the conservation that goes with it - in the one place it
    is defined.

    `axis` is the direction the consumer's own cells run along. A field is a
    single line through a body, so two fields with the same number of cells
    can describe completely different lines - a radial profile and an axial
    one both arrive as eight numbers, and remapping one onto the other is
    arithmetic that works and means nothing. Being valid is not the same as
    being compatible, so where the consumer knows its own direction, the two
    are compared before anything is assigned.
    """
    entry = ((request.get("fields") or {}).get(quantity) or {}).get(region)
    if not entry:
        return None
    from g4engine import Field
    field = Field.from_dict(entry)
    problems = field.problems(f"{quantity}@{region}")
    if problems:
        raise ValueError("; ".join(problems))
    if field.body is not None and str(field.body) != str(region):
        raise ValueError(
            f"the {quantity} profile offered for {region} describes "
            f"{field.body!r} instead. A distribution belongs to the body it "
            f"was measured in; laying one body's shape over another's cells "
            f"would produce a number for every cell and a meaning for none.")
    if axis and field.axis is not None and str(field.axis) != str(axis):
        raise ValueError(
            f"the {quantity} profile for {region} runs along {field.axis!r}, "
            f"but the cells it would be written into run along {axis!r}. Both "
            f"are lines through the same body and they are not the same line, "
            f"so remapping one onto the other would assign every value to the "
            f"wrong place while summing correctly. Send a profile along "
            f"{axis!r}, or say which transformation between the two is meant.")
    return field


def cell_means(openmc, model, described, cells, origin, label):
    """
    A value on a mesh, averaged by volume over each of a model's cells.

    Which cell each part of the mesh is in is OpenMC's to say: each mesh cell's
    centre is asked of the model's own geometry, in the model's coordinates
    (`origin` is the body's centre there, in cm). A mesh cell counts wholly
    for the transport cell its centre is in, so a tetrahedron that straddles
    two slices is placed by its middle - an error of one mesh cell at a slice
    boundary, and no rule of its own. Values at points are shared among each
    cell's corners by volume, the lumping `Mesh.point_measures` states.

    Returns (one mean per cell, the fraction of the mesh in none of them). A
    named cell that holds no part of the mesh is refused: it would otherwise
    keep a temperature nothing computed.
    """
    from g4meshfield import MeshField
    field = MeshField.from_dict(described)
    trouble = field.problems(label)
    if trouble:
        raise ValueError("; ".join(trouble))
    if field.kind != "local" or field.components != 1:
        raise ValueError(f"{label} has to be a value at each place, of one "
                         f"component, to be averaged onto transport cells")
    mesh = field.mesh
    wanted = {int(c): [0.0, 0.0] for c in cells}
    outside, everything = 0.0, 0.0
    for index, cell in enumerate(mesh.cells):
        corners = [mesh.points[i] for i in cell]
        centre = [math.fsum(p[a] for p in corners) / len(corners) * 100.0 + origin[a]
                  for a in range(3)]
        path = model.geometry.find(centre)
        owner = next((item.id for item in reversed(path)
                      if isinstance(item, openmc.Cell)), None)
        measure = mesh.measures[index]
        everything += measure
        if owner not in wanted:
            outside += measure
            continue
        if field.location == "point":
            value = math.fsum(field.values[i] for i in cell) / len(cell)
        else:
            value = field.values[index]
        wanted[owner][0] += value * measure
        wanted[owner][1] += measure
    empty = [c for c, (_v, m) in wanted.items() if m <= 0]
    if empty:
        raise ValueError(f"{label}: transport cells {empty} hold no part of the "
                         f"mesh, so there is no temperature for them to take")
    return ([wanted[int(c)][0] / wanted[int(c)][1] for c in cells],
            outside / everything if everything else 0.0)


def openmc_model(request, options, folder, warm=None):
    """
    The reference model, with this invocation's state written into it.

    Separated from running it because depletion needs the same model and does
    not want a statepoint: one builder, so a burnup calculation cannot end up
    describing a slightly different system from a transport one.

    `warm` raises the temperature of the named regions by that many kelvin,
    which is how the Doppler coefficient below gets a second point to compare
    against. Everything else about the two runs is identical by construction,
    because they are the same function.
    """
    import openmc
    folder.mkdir(parents=True, exist_ok=True)
    del _model_notes[:]
    app_geometry = options.get("geometry") == "app"
    if app_geometry:
        # The cells made from the app's own bodies, where it puts them (stage 8,
        # M1b; Gate's ruling 3) - not a model file somebody wrote.
        import g4openmc_app
        try:
            model = g4openmc_app.build_model(openmc, request["geometry"], options)
        except g4openmc_app.AppGeometryError as error:
            raise ValueError(str(error)) from None
        _model_notes.append("the transport geometry built from the app's own bodies: "
                            + ", ".join(c.name for c in model.geometry.get_all_cells().values()))
    else:
        model = openmc.Model.from_model_xml(options["model"])
    if options.get("cross_sections"):
        model.materials.cross_sections = options["cross_sections"]
    materials = model.geometry.get_all_materials()
    if app_geometry:
        # Never silent (stage 8, M2-14b): the builder gives each material a stand-in 1 g/cm3, and only a body the
        # request hands over is rebuilt at its own density. One it does not hand would be transported at the stand-in.
        # By body - each body's own cell, named for it - not by material, which is named for the first body that made
        # it and may fill another.
        handed = {body["name"] for body in request["regions"]}
        stood_in = [cell.name for cell in model.geometry.get_all_cells().values()
                    if isinstance(cell.fill, openmc.Material) and cell.name not in handed]
        if stood_in:
            raise ValueError(" ".join(
                f"{name} holds matter in the transport, and the app handed it no body, so its density would be the "
                f"builder's stand-in." for name in stood_in) + " Hand every body the connection gives matter (stage 8, "
                                                               "M2-14b).")
    mapping = options["regions"]
    used = set()
    for body in request["regions"]:
        entry = mapping[body["name"]]
        mid = whole_setting("material_id", entry["material_id"])
        if mid in used:
            raise ValueError("each live region must own a distinct OpenMC material")
        used.add(mid)
        material = materials[mid]
        temperature = positive(region_value(request, "temperature", body["name"]))
        if warm:
            temperature += finite(warm)
        material.temperature = temperature
        material.set_density("g/cm3", positive(body["density"]))
        # What the model currently agrees this body is made of, if anything
        # has burned it. This takes precedence over the connection's own
        # fractions, which describe the fuel the study was written with and
        # stop being true the moment a depletion advances it. Without this the
        # transport would go on seeing fresh fuel for the whole run while the
        # inventory evolved beside it, and every k_eff would be a number for a
        # reactor that no longer exists.
        burned = body.get("nuclides") or {}
        for name in list(material.get_nuclides()):
            material.remove_nuclide(name)
        if burned:
            # Absolute atom densities, so the density follows the composition
            # rather than being stated separately: transmutation changes how
            # many atoms there are, not only which ones.
            #
            # Only the nuclides the library can transport. A burned inventory
            # holds every fission product the chain made and most of them have
            # no neutron data; OpenMC's own depletion leaves those out of its
            # transport for exactly this reason, and a material that carried
            # them would stop the run on the first one - hydrogen-2, as it
            # happens. They are a trace by number and are not dropped from the
            # inventory itself, which the registry still holds whole: the
            # transport simply does not see what it cannot transport.
            library = options.get("cross_sections")
            keep = transportable(library) if library else None
            for name, density in burned.items():
                if keep is not None and str(name) not in keep:
                    continue
                material.add_nuclide(str(name), positive(density))
            material.set_density("sum")
        elif app_geometry and entry.get("elements"):
            # Elements at their natural abundances, expanded by OpenMC's own data
            # (stage 8, M1b; Gate's C2(d)) - the expansion said, nuclide by nuclide.
            elements = entry["elements"]
            if abs(sum(finite(v) for v in elements.values()) - 1) > 1e-8:
                raise ValueError("OpenMC element atom fractions must sum to one")
            for name, fraction in elements.items():
                material.add_element(str(name), positive(fraction), "ao")
            # The record keeps the nuclides AND their atom fractions, and names
            # the built model beside them (stage 8, M2-6 (e): the M1 word's
            # carry of C2(d)).
            densities = material.get_nuclide_atom_densities()
            total = sum(densities.values())
            _model_notes.append(
                f"{body['name']}: elements expanded at natural abundance by OpenMC - "
                + ", ".join(f"{n} {d / total:.9g}" for n, d in sorted(densities.items()))
                + f"; atom fractions, the built model in {folder / 'model.xml'}")
        else:
            # Explicit nuclear composition is required: molecular names cannot specify enrichment.
            nuclides = entry["nuclides"]
            if not nuclides or abs(sum(finite(v) for v in nuclides.values()) - 1) > 1e-8:
                raise ValueError("OpenMC nuclide atom fractions must sum to one")
            for name, fraction in nuclides.items():
                material.add_nuclide(name, positive(fraction), "ao")
        # S(alpha,beta) named per body on the connection (stage 8, M2-6 (f);
        # Gate's ruling 5b): put on the body's material, each table checked
        # against the library and against the nuclides the body holds.
        tables = entry.get("thermal_scattering") or []
        if tables:
            if not app_geometry:
                raise ValueError(
                    f"{body['name']}: thermal_scattering is stated on a connection whose geometry "
                    f"is the app's; a model file states its own")
            if not options.get("cross_sections"):
                raise ValueError(
                    f"{body['name']} names thermal scattering tables, and the connection names "
                    f"no library to find them in: state cross_sections")
            import g4openmc_app
            said = []
            for table in tables:
                try:
                    info = g4openmc_app.thermal_table(str(table), options["cross_sections"])
                except g4openmc_app.AppGeometryError as error:
                    raise ValueError(f"{body['name']}: {error}") from None
                held = sorted(set(info["nuclides"]) & set(material.get_nuclides()))
                if not held:
                    raise ValueError(
                        f"{table} is for {', '.join(info['nuclides'])}, and {body['name']} "
                        f"holds none of it")
                material.add_s_alpha_beta(str(table))
                said.append(f"{table} for {', '.join(held)}")
            _model_notes.append(f"{body['name']}: S(alpha,beta) " + "; ".join(said)
                                + f", from {options['cross_sections']}")
        if app_geometry and options.get("cross_sections"):
            import g4openmc_app
            short = g4openmc_app.lacking(material.get_nuclides(), options["cross_sections"])
            if short:
                raise ValueError(
                    f"{body['name']} needs {', '.join(short)}, which the nuclear data "
                    f"library {options['cross_sections']} does not hold; it is "
                    f"refused rather than approximated by a neighbour")
        # Cell temperatures override material temperatures in OpenMC.
        cells = model.geometry.get_all_cells()
        for cell in cells.values():
            if cell.fill is material:
                cell.temperature = material.temperature
        # And where the connection names the transport cells in order, each
        # one takes its own temperature from the profile the model sent. One
        # temperature per material is what stops a returned power shape from
        # closing the loop: the shape comes back, nothing carries it forward,
        # and the transport keeps seeing a body that is the same temperature
        # everywhere.
        segmented = [whole_setting("cells", c) for c in (entry.get("cells") or [])]
        if segmented:
            # The cells this connection names run along the axis it declares,
            # which is the same axis the profiles it sends back are stamped
            # with. A temperature arriving along any other line is refused
            # rather than remapped.
            profile = incoming_field(request, "temperature", body["name"],
                                     axis=entry.get("axis",
                                                    options.get("axis", "z")))
            missing = [c for c in segmented if c not in cells]
            if missing:
                raise ValueError(
                    f"{body['name']} names transport cells {missing} that the "
                    f"model does not have")
            on_a_mesh = (((request.get("mesh_fields") or {}).get("temperature")
                          or {}).get(body["name"]))
            if on_a_mesh is not None:
                # What was solved, rather than a line through it: each cell
                # takes the field's mean by volume over the part of the mesh
                # OpenMC's own geometry puts inside it.
                origin = entry.get("origin")
                if not isinstance(origin, (list, tuple)) or len(origin) != 3:
                    raise ValueError(
                        f"a temperature arrived on a mesh for {body['name']}; say "
                        f"where its centre is in the model, as origin [x, y, z] "
                        f"in cm under regions.{body['name']}")
                per_cell, outside = cell_means(
                    openmc, model, on_a_mesh, segmented,
                    [finite(c) for c in origin], f"temperature for {body['name']}")
                _model_notes.append(
                    f"{body['name']}: temperature from a field on a mesh, averaged "
                    f"by volume over each of {len(segmented)} transport cells; "
                    f"{outside:.2%} of the mesh lay in none of them"
                    + ("; the profile beside it was not used" if profile is not None
                       else ""))
            elif profile is not None:
                edges = [i / len(segmented) for i in range(len(segmented) + 1)]
                per_cell = profile.remap(edges).values
            else:
                per_cell = [temperature] * len(segmented)
            for cell_id, value in zip(segmented, per_cell):
                held = positive(value) + (finite(warm) if warm else 0.0)
                cells[cell_id].temperature = held
            notes = f"{body['name']}: {len(segmented)} transport cells at "
            notes += ", ".join(f"{v:.1f}" for v in per_cell[:4])
            if len(per_cell) > 4:
                notes += ", ..."
            _model_notes.append(notes + " K")
    if app_geometry:
        # The temperature method is the connection's statement: OpenMC's own
        # default (the nearest library point, within 10 K) unless it states
        # "temperature_method": "interpolation" - what a body at 1093 K, between
        # the library's 900 and 1200, needs. A temperature the stated method
        # cannot serve, or outside the points every nuclide of the body holds,
        # is refused by name rather than left for OpenMC to stop on or to
        # extrapolate (stage 8, M2-6 (c)).
        method = options.get("temperature_method")
        if method not in (None, "nearest", "interpolation"):
            raise ValueError(f"temperature_method {method!r} is not one OpenMC has: state nearest or interpolation")
        if method is not None:
            model.settings.temperature = {"method": method}
        library = options.get("cross_sections")
        said = (f"temperatures by OpenMC's {method or 'nearest'} method"
                + ("" if method else " (its default: the nearest library point within 10 K)"))
        if library:
            import g4openmc_app
            points, ranges = set(), {}
            for body in request["regions"]:
                material = materials[whole_setting("material_id", mapping[body["name"]]["material_id"])]
                held = g4openmc_app.held_temperatures(material.get_nuclides(), library)
                for table in mapping[body["name"]].get("thermal_scattering") or []:
                    held[str(table)] = g4openmc_app.thermal_table(str(table), library)["kelvins"]
                low = max(min(k) for k in held.values())
                high = min(max(k) for k in held.values())
                points.update(k for ks in held.values() for k in ks)
                ranges[body["name"]] = f"{low:g}-{high:g} K"
                for cell in model.geometry.get_all_cells().values():
                    if cell.fill is not material:
                        continue
                    for kelvin in (cell.temperature if isinstance(cell.temperature, list)
                                   else [cell.temperature]):
                        if method == "interpolation" and not low <= kelvin <= high:
                            raise ValueError(
                                f"{body['name']} is at {kelvin:g} K, outside the temperatures the "
                                f"library {library} holds for every one of its nuclides and tables, "
                                f"{low:g}-{high:g} K; OpenMC would extrapolate, so it is refused")
                        if method != "interpolation" and any(
                                min(abs(kelvin - k) for k in ks) > 10.0 for ks in held.values()):
                            raise ValueError(
                                f"{body['name']} is at {kelvin:g} K, more than 10 K from a point the "
                                f"library holds for one of its nuclides, which OpenMC's nearest method "
                                f"refuses; state the connection's temperature_method as interpolation")
            said += (" between the library's points (" + ", ".join(f"{k:g}" for k in sorted(points))
                     + " K); the range every nuclide holds: "
                     + ", ".join(f"{name} {span}" for name, span in sorted(ranges.items())))
        _model_notes.append(said)
    for key in ("batches", "inactive", "particles", "seed"):
        if key in options:
            setattr(model.settings, key, whole_setting(key, options[key]))
    mesh = _entropy_mesh(options)
    if mesh is not None:
        # The source's convergence, scored by OpenMC on the stated mesh (stage 9, M1-3e): fixed, never followed.
        entropy = openmc.RegularMesh()
        entropy.lower_left, entropy.upper_right, entropy.dimension = mesh
        model.settings.entropy_mesh = entropy
    if options.get("restart") is not None:
        # A warm run's model is built one folder deeper than its call's (doppler_coefficient): its call is folder's
        # parent, and the banks are that call's (`restart_banks`).
        call = Path(folder).resolve().parent if warm else Path(folder).resolve()
        _model_notes.append(openmc_restart(model, request, options, folder, restart_banks(call)))
    # The kinetics parameters, computed by OpenMC for this core by the iterated
    # fission probability method - read back by its own
    # StatePoint.get_kinetics_parameters (stage 8, M2-6 (d)). Only where asked:
    # every other run's settings and tallies stay as they were.
    wanted = {w.get("quantity") for w in request.get("wants") or ()}
    # The kinetics constants by delayed group (stage 8, M3-1), on the
    # connection's word: IFP's beta numerator by group, and on the fuel the
    # delayed-nu-fission and decay-rate by group - the decay constant of a group
    # is their ratio, the library's constants weighted where this core fissions.
    kinetics = options.get("kinetics")
    if kinetics is not None and kinetics != "groups":
        raise ValueError(
            f"the connection's kinetics is {kinetics!r}; the one this bridge knows is \"groups\" "
            f"(beta, the decay constants and the generation time by delayed group), or leave it out")
    grouped = kinetics == "groups"
    if grouped:
        wanted = wanted | {"beta_eff", "generation_time"}
    if wanted & {"beta_eff", "generation_time"}:
        if not app_geometry:
            raise ValueError(
                "beta_eff and the generation time are computed for a connection whose "
                "geometry is the app's (stage 8, M2-6 (d)); this one names a model file")
        generations = whole_setting("ifp_generations", options.get("ifp_generations", 10))
        inactive = int(model.settings.inactive or 0)
        if generations < 1 or generations > inactive:
            raise ValueError(
                f"the iterated fission probability method looks back {generations} generations, "
                f"and the connection runs {inactive} inactive batches; state at least as many "
                f"inactive batches, or fewer ifp_generations")
        model.settings.ifp_n_generation = generations
        tally = openmc.Tally(tally_id=max([t.id for t in model.tallies] + [0]) + 1,
                             name="kinetics parameters (IFP)")
        tally.scores = (["ifp-time-numerator", "ifp-denominator"] if grouped else
                        ["ifp-time-numerator", "ifp-beta-numerator", "ifp-denominator"])
        model.tallies.append(tally)
        _model_notes.append(
            f"beta_eff and the generation time by OpenMC's iterated fission probability "
            f"method over {generations} generations (tally {tally.id}; "
            f"StatePoint.get_kinetics_parameters)")
        if grouped:
            groups = openmc.DelayedGroupFilter(list(range(1, KINETICS_GROUPS + 1)))
            beta = openmc.Tally(tally_id=tally.id + 1, name=KINETICS_GROUPS_BETA)
            beta.filters = [groups]
            beta.scores = ["ifp-beta-numerator"]
            fuel = [c for c in model.geometry.get_all_cells().values()
                    if c.name in set(options.get("where") or ())]
            if not fuel:
                raise ValueError(
                    "the kinetics constants by delayed group are tallied on the connection's where, "
                    "and it names no body of this geometry")
            decay = openmc.Tally(tally_id=tally.id + 2, name=KINETICS_GROUPS_DECAY)
            decay.filters = [openmc.CellFilter(fuel), groups]
            decay.scores = ["delayed-nu-fission", "decay-rate"]
            model.tallies.extend([beta, decay])
            _model_notes.append(
                f"the kinetics constants by delayed group 1-{KINETICS_GROUPS}: IFP's beta numerator by group "
                f"(tally {beta.id}); on {', '.join(sorted(c.name for c in fuel))} delayed-nu-fission and "
                f"decay-rate by group (tally {decay.id}), a group's decay constant their ratio")
            library = options.get("cross_sections") or os.environ.get("OPENMC_CROSS_SECTIONS")
            if library and os.path.exists(str(library)):
                import g4openmc_app
                nuclides = sorted({n for c in fuel if c.fill is not None for n in c.fill.get_nuclides()})
                carry = g4openmc_app.delayed_groups(nuclides, str(library))
                with open(str(library), "rb") as handle:
                    digest = hashlib.sha256(handle.read()).hexdigest()
                _model_notes.append(
                    f"the delayed-neutron data: library {library} (sha256 {digest}); in the fuel, "
                    + ", ".join(f"{n} {k} groups" for n, k in sorted(carry.items()) if k)
                    + "; no delayed groups in " + (", ".join(n for n, k in sorted(carry.items()) if not k) or "none"))
    if options.get("delayed_neutrons") is False:
        # A prompt-only run, on the connection's word: its k beside a full run's
        # is the second method for beta_eff, 1 - k_prompt / k.
        model.settings.create_delayed_neutrons = False
        _model_notes.append("this run transports without delayed neutrons (create_delayed_neutrons "
                            "False): its k is the prompt k")
    return model


RESTART_FILE = "restart_source.h5"


def _restart_inactive(options):
    """The connection's restart.inactive, a whole number of batches of at least 1 and fewer than its own inactive."""
    restart = options.get("restart")
    if not isinstance(restart, dict) or set(restart) != {"inactive"}:
        raise ValueError(f"the connection's restart is {restart!r}; it states {{\"inactive\": n}}, the inactive batches "
                         f"of a call restarted from the last call's source")
    inactive = restart["inactive"]
    if not isinstance(inactive, int) or isinstance(inactive, bool) or not 1 <= inactive < whole_setting("inactive", options.get("inactive", 0)):
        raise ValueError(f"the connection's restart.inactive is {inactive!r}; it is a whole number of batches of at "
                         f"least 1 and fewer than its own inactive ({options.get('inactive')})")
    return inactive


def _seed_per_call(options):
    """The connection's seed_per_call: false unless stated; true or false and nothing else; and true only beside a
    whole-number seed for the call index to be added to, on a use stating the named times `at` it numbers its calls
    by (Gate's ruling of 10:05, change 1)."""
    stated = options.get("seed_per_call", False)
    if not isinstance(stated, bool):
        raise ValueError(f"the connection's seed_per_call is {stated!r}; seed_per_call is true or false")
    if not stated:
        return False
    seed = options.get("seed")
    if seed is None:
        raise ValueError("the connection states seed_per_call but states no seed: each call's seed is the "
                         "connection's plus its call index, so the connection states its seed")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError(f"the connection's seed is {seed!r}; seed_per_call adds the call index to a whole number")
    at = options.get("at")
    if not isinstance(at, (list, tuple)) or not at:
        raise ValueError("seed_per_call numbers its calls by the use's at - each call's index is the position of its "
                         "t0 among the use's named times - and this use states no at")
    return True


# The source's convergence (stage 9, M1-3e; Gate's (j) and its ruling of 10:35): flattened where each of the last
# ENTROPY_WINDOW inactive batches' Shannon entropies lies within ENTROPY_SIGMAS sample standard deviations of the mean
# of the call's own active batches, the edge inside; the source sites a batch over the mesh cells holding any, read
# against ENTROPY_SITES_GUIDE. A sealed check recomputes with its own copies of these numbers (Gate's (D)).
ENTROPY_WINDOW, ENTROPY_SIGMAS, ENTROPY_SITES_GUIDE = 5, 3.0, 20


def _entropy_mesh(options):
    """
    The connection's entropy_mesh as (lower_left, upper_right, dimension), or None where it states none: three numbers
    each, in cm in the model's frame, the upper above the lower on every axis, the dimension whole numbers of at least
    1. A stated mesh needs at least ENTROPY_WINDOW inactive batches a call, the first's and a restarted one's, for the
    rule to read (Gate's (C)); and no depletion beside it, whose call returns before the entropy is said, so a stated
    mesh would be silent there (Gate's ruling of 11:05). Refused by name (ValueError).
    """
    mesh = options.get("entropy_mesh")
    if mesh is None:
        return None
    if options.get("depletion"):
        raise ValueError("the connection states entropy_mesh beside a depletion: a depletion call returns before its "
                         "source's entropy is said, so the mesh would be silent there; state one or the other")
    keys = ("lower_left", "upper_right", "dimension")
    if (not isinstance(mesh, dict) or set(mesh) != set(keys)
            or any(not isinstance(mesh[k], (list, tuple)) or len(mesh[k]) != 3
                   or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in mesh[k]) for k in keys)):
        raise ValueError(f"the connection's entropy_mesh is {mesh!r}; entropy_mesh is {{lower_left, upper_right, "
                         f"dimension}}, three numbers each, in cm in the model's frame")
    low, high = [float(v) for v in mesh["lower_left"]], [float(v) for v in mesh["upper_right"]]
    if any(h <= lo for lo, h in zip(low, high)):
        raise ValueError(f"the connection's entropy_mesh runs from {low} to {high} cm; entropy_mesh's upper_right is "
                         f"above its lower_left on every axis")
    if any(not isinstance(n, int) or n < 1 for n in mesh["dimension"]):
        raise ValueError(f"the connection's entropy_mesh dimension is {mesh['dimension']!r}; entropy_mesh's dimension "
                         f"is three whole numbers of at least 1")
    needs = f"entropy_mesh needs at least {ENTROPY_WINDOW} inactive batches a call, for its rule's window"
    inactive = options.get("inactive")
    if inactive is None or whole_setting("inactive", inactive) < ENTROPY_WINDOW:
        raise ValueError(f"{needs}, and the connection's inactive is {inactive}")
    restart = options.get("restart")
    restarted = restart.get("inactive") if isinstance(restart, dict) else None
    if isinstance(restarted, int) and not isinstance(restarted, bool) and restarted < ENTROPY_WINDOW:
        raise ValueError(f"{needs}, and the connection's restart.inactive is {restarted}")
    return low, high, [int(n) for n in mesh["dimension"]]


def entropy_rule(entropy, inactive):
    """
    The source's convergence by the stated rule, from one call's entropy a batch and its count of inactive batches:
    flattened where each of the last ENTROPY_WINDOW inactive batches' entropies lies within m_a +/- ENTROPY_SIGMAS s_a,
    m_a and s_a the mean and sample standard deviation of the call's own active batches - the settled source by
    construction - the edge inside. s_a = 0 makes the band a point, judged on exact equality, and said. Also the
    active batches' halves, the first floor(n/2) and the rest, apart in units of s_a: said, never judged, as the
    reference's own settledness (Gate's (B)). Fewer inactive batches than the window, or fewer than 2 active, are
    refused by name (ValueError). Returns the numbers and the two lines said.
    """
    W, S = ENTROPY_WINDOW, ENTROPY_SIGMAS
    entropy = [float(h) for h in entropy]
    if inactive < W:
        raise ValueError(f"the source's entropy is judged on its last {W} inactive batches, and the call ran fewer "
                         f"inactive batches ({inactive}) than the window ({W})")
    active = entropy[inactive:]
    if len(active) < 2:
        raise ValueError(f"the source's entropy is judged against the call's own active batches, and it ran fewer "
                         f"than 2 active batches ({len(active)})")
    m_a, s_a = statistics.fmean(active), statistics.stdev(active)
    low, high = m_a - S * s_a, m_a + S * s_a
    window = [(b, entropy[b - 1]) for b in range(inactive - W + 1, inactive + 1)]
    outside = [(b, h) for b, h in window if not low <= h <= high]
    half = len(active) // 2
    first, second = statistics.fmean(active[:half]), statistics.fmean(active[half:])
    apart = (second - first) / s_a if s_a else 0.0
    point = "; the active entropies do not vary; the band is a point, judged on exact equality" if s_a == 0 else ""
    verdict = ("flattened by its last inactive batch" if not outside else
               "NOT flattened by its last inactive batch: " + ", ".join(f"batch {b} at {h!r}" for b, h in outside)
               + f", outside m_a +/- {S:g} s_a")
    said = [f"source entropy: the last {W} of {inactive} inactive batches ("
            + ", ".join(f"{b}: {h!r}" for b, h in window)
            + f") against the active batches' m_a +/- {S:g} s_a = [{low!r}, {high!r}] (m_a {m_a!r}, s_a {s_a!r}, "
              f"{len(active)} active){point}: {verdict}",
            f"the active entropies' halves (said, not judged): the first {half} batches' mean {first!r}, the last "
            f"{len(active) - half}'s {second!r}, {apart:+.3f} s_a apart"]
    return {"flattened": not outside, "window": window, "outside": outside, "m_a": m_a, "s_a": s_a, "low": low,
            "high": high, "active": len(active), "halves": {"first": first, "second": second, "apart": apart},
            "said": said}


def sites_per_occupied_cell(sites, mesh):
    """
    The source's sampling on the entropy mesh (Gate's (E)): a batch's source sites, each (x, y, z) in cm, counted into
    the mesh's cells - a site on the upper face in the last cell, one beyond the box outside - and their number inside
    over the cells holding any, said against ENTROPY_SITES_GUIDE (under it the entropy is mostly noise: said, never
    refused). The cells held are counted, never assumed: an annulus fills only part of its box.
    """
    low, high = [float(v) for v in mesh["lower_left"]], [float(v) for v in mesh["upper_right"]]
    dims = [int(n) for n in mesh["dimension"]]
    counts, outside, total = {}, 0, 0
    for site in sites:
        total += 1
        x = [float(v) for v in site[:3]]
        if any(not lo <= v <= hi for v, lo, hi in zip(x, low, high)):
            outside += 1
            continue
        cell = tuple(min(int((v - lo) / (hi - lo) * n), n - 1) for v, lo, hi, n in zip(x, low, high, dims))
        counts[cell] = counts.get(cell, 0) + 1
    cells = dims[0] * dims[1] * dims[2]
    per_cell = (total - outside) / len(counts) if counts else 0.0
    said = (f"the source bank on the entropy mesh: {total} sites, in {len(counts)} of {cells} cells, {per_cell:.4g} an "
            f"occupied cell (read against {ENTROPY_SITES_GUIDE} or more)"
            + (f"; under {ENTROPY_SITES_GUIDE}, the entropy is mostly noise" if per_cell < ENTROPY_SITES_GUIDE else "")
            + f"; {outside} outside the mesh")
    return {"sites": total, "occupied": len(counts), "cells": cells, "outside": outside, "per_cell": per_cell,
            "said": said}


def _call_inactive(request, options):
    """A call's inactive batches: the connection's own on a first call, its restart.inactive on one restarted from a
    carried source (`openmc_restart`). One rule, read by the restart's words and the entropy's."""
    return whole_setting("inactive", options.get("inactive", 0)) if not (request.get("state") or {}).get("source") \
        else _restart_inactive(options)


def openmc_entropy_said(point, request, options):
    """
    The call's words on its source's convergence (stage 9, M1-3e), from its own final statepoint, where the connection
    states entropy_mesh: each inactive batch's entropy, the rule's line and the halves' (`entropy_rule`), and the
    source sites an occupied cell from the statepoint's source bank (`sites_per_occupied_cell`). [] where it states
    none. A statepoint with no entropy, under a stated mesh, is refused by name: OpenMC was not given the mesh.
    """
    mesh = _entropy_mesh(options)
    if mesh is None:
        return []
    import h5py
    point = Path(point).resolve()
    with h5py.File(point, "r") as f:
        if "entropy" not in f or "source_bank" not in f:
            raise ValueError(f"{point} holds no {'entropy' if 'entropy' not in f else 'source bank'}, though the "
                             f"connection states entropy_mesh: its source's convergence cannot be said")
        entropy = [float(h) for h in f["entropy"][()]]
        r = f["source_bank"][()]["r"]
    sites = zip(r["x"].tolist(), r["y"].tolist(), r["z"].tolist())
    inactive = _call_inactive(request, options)
    rule = entropy_rule(entropy, inactive)
    stated = dict(zip(("lower_left", "upper_right", "dimension"), mesh))
    return ([f"this call's {inactive} inactive batches' entropy: " + ", ".join(repr(h) for h in entropy[:inactive])]
            + rule["said"] + [sites_per_occupied_cell(sites, stated)["said"]])


RESTART_BANKS = "restart_banks"


def restart_banks(call):
    """THE folder a restart's banks live in, named from a call's own folder: beside the call folders, in the workdir
    (<call>/../restart_banks). Both the bank written (`openmc_restart_state`) and the bank read (`openmc_restart`) are
    found by this one rule, so a warm run, whose model sits a folder deeper in its call's, reads where its call wrote
    (stage 9, M1-2b; Gate's mend 2)."""
    return Path(call).resolve().parent / RESTART_BANKS


def _digest_ints(sha):
    """A sha256's 64 hex digits as eight 32-bit integers: a carried state is numbers (Response.validate), as meshfem
    carries its mesh fingerprint (M3-5's F4)."""
    return [int(sha[i:i + 8], 16) for i in range(0, 64, 8)]


def _digest_hex(ints):
    return "".join(f"{int(v):08x}" for v in ints)


def openmc_restart(model, request, options, folder, banks):
    """
    A call restarted from the previous call's converged source (stage 9, M1-2b). The bank is the previous call's final
    statepoint, kept CONTENT-ADDRESSED as <workdir>/restart_banks/<sha256>.h5 (`banks`, beside the call folders), and
    carried in the state as numbers alone - its sha256 as eight 32-bit integers, and its call's t0 (Gate's ruling (A):
    the engine door's contract, that a carried state is numbers, is kept). The bank found by its digest is checked
    again, copied into this call's own folder and named to OpenMC by its ABSOLUTE path - openmc.FileSource resolves a
    relative one against the working directory (M1-0, attempt 1). The call runs the connection's restart.inactive
    inactive batches and its active ones unchanged.

    The bank is a starting guess and nothing more: its batches are inactive and never tallied, and every number this
    call answers is its own transport's (the rule of `deplete_openmc`: a previous run's files are never reused as new
    results). A first call, with nothing carried, starts from the model's own source and the connection's inactive.

    Banks persist in the workdir beyond a run, about 8 MB each at 100,000 particles (60 calls, about 0.5 GB). A bank
    of the same bytes from an earlier run IS the same bank, by its name, so finding it is correct. A bank gone - as
    removing restart_banks/ would make every one (the project owner's QE) - or changed, is refused by name: a restart never
    guesses. Returns the record's words.
    """
    import openmc
    restarted = _restart_inactive(options)
    inactive = int(model.settings.inactive or 0)
    source = (request.get("state") or {}).get("source")
    if source is None:
        return f"the first call: the model's source, {inactive} inactive"
    carried = _digest_hex(source.get("sha256") or [])
    path = (Path(banks) / f"{carried}.h5").resolve()
    if len(carried) != 64 or not path.is_file():
        raise ValueError(f"the restart's bank {path} (the call at t0 {source.get('t0')} s) is gone: a call restarts "
                         f"only from the bank it carried, so it stops here")
    found = hashlib.sha256(path.read_bytes()).hexdigest()
    if found != carried:
        raise ValueError(f"the restart's bank {path} has sha256 {found[:16]}..., not the {carried[:16]}... its name "
                         f"and the state carry: it is not the bank the last call left, so it stops here")
    copy = (Path(folder) / RESTART_FILE).resolve()
    copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, copy)
    active = int(model.settings.batches) - inactive
    model.settings.source = openmc.FileSource(str(copy))
    model.settings.inactive = restarted
    model.settings.batches = restarted + active
    return (f"restarted from the source of the call at t0 {float(source['t0']):g} s ({path}, sha256 {found}), copied "
            f"to {copy}: {restarted} inactive + {active} active")


def openmc_restart_state(point, request, options, call):
    """(the state the next call restarts from, the words): this call's final statepoint kept as a bank in
    `restart_banks(call)` - `call` the call's own folder, as the reader names it - as <sha256>.h5, and carried by its
    digest as eight integers and this call's
    t0; and the k of each of this call's inactive batches, said (Gate's (f): on the clock the state moves between
    calls, so whether its inactive batches settle is seen, not assumed). A statepoint with no source bank cannot be
    restarted from, and is refused by name."""
    import h5py
    point = Path(point).resolve()
    with h5py.File(point, "r") as f:
        if "source_bank" not in f or not len(f["source_bank"]):
            raise ValueError(f"{point} holds no source bank, so no call can restart from it: the connection's "
                             f"restart needs OpenMC to write it (its default)")
        k = [float(v) for v in f["k_generation"][()]] if "k_generation" in f else []
    inactive = _call_inactive(request, options)
    sha = hashlib.sha256(point.read_bytes()).hexdigest()
    bank = restart_banks(call) / f"{sha}.h5"
    if not bank.is_file():          # one of the same name holds the same bytes: it is this bank already
        bank.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(point, bank)
    state = {"source": {"sha256": _digest_ints(sha), "t0": float(request["t0"])}}
    said = (f"the next call restarts from the bank {bank} (sha256 {sha[:16]}...); this call's {inactive} inactive "
            f"batches' k: " + ", ".join(f"{v:.5f}" for v in k[:inactive]))
    return state, said


def openmc_run(request, options, folder, warm=None):
    """Build the model, run the transport, and hand back the statepoint."""
    import openmc
    model = openmc_model(request, options, folder, warm)
    model.export_to_model_xml(folder / "model.xml")
    run_command([options.get("executable", "openmc")], folder,
                options.get("solver_timeout", 540))
    points = list(folder.glob("statepoint.*.h5"))
    if len(points) != 1:
        # Accept only the configured final batch; never an earlier partial result.
        points = [p for p in points if p.name == f"statepoint.{model.settings.batches}.h5"]
    if len(points) != 1 or points[0].name != f"statepoint.{model.settings.batches}.h5":
        raise ValueError("missing final OpenMC statepoint")
    return points[0]


def doppler_coefficient(request, options, folder, base_k, base_sigma):
    """
    Reactivity per kelvin, from a second eigenvalue run at a warmer fuel.

    This is the shape invariant 4 describes: a transport code cannot join the
    state vector, but the *coefficient* it measures can, and point kinetics
    integrates that at the solver's own resolution long after OpenMC has
    stopped. `PointKinetics` reads `alpha_fuel` straight off the model.

    rho = 1 - 1/k, so the difference between two runs is 1/k0 - 1/k1, and a
    system whose k falls when the fuel heats returns a negative number - which
    is the whole point of a Doppler coefficient and the sign to check first.
    """
    setting = options["coefficients"]["alpha_fuel"]
    delta = finite(setting["delta_temperature"] if isinstance(setting, dict)
                   else setting)
    if delta == 0:
        raise ValueError("alpha_fuel needs a nonzero delta_temperature")
    import openmc
    warm_folder = Path(folder) / "warm"
    point = openmc_run(request, options, warm_folder, warm=delta)
    with openmc.StatePoint(point) as state:
        if state.run_mode != "eigenvalue":
            raise ValueError("a Doppler coefficient needs an eigenvalue calculation")
        warm_k = finite(state.keff.nominal_value)
        warm_sigma = finite(state.keff.std_dev)
    if base_k <= 0 or warm_k <= 0:
        raise ValueError("a nonpositive k_eff has no reactivity")
    alpha = (1.0 / base_k - 1.0 / warm_k) / delta
    spread = math.sqrt((base_sigma / base_k ** 2) ** 2
                       + (warm_sigma / warm_k ** 2) ** 2) / abs(delta)
    return alpha, spread, warm_k, delta


def depletion_driving(request, options, carry):
    """What the depletion burns at, as the one keyword OpenMC is given.

    Either a number the connection states - `power`, `power_density` or
    `source_rate` - or `power_from`, which names a quantity the *study* is
    running at and burns at that. The second is the point of it. A stated
    power is right for a study at constant power and wrong for everything
    else: a load-follow, a startup, a transient whose power the thermal model
    or a control rod is deciding. A depletion burning at a connection constant
    while the heat balance beside it runs at a different power is two answers
    about how much fuel was fissioned, and the inventory it hands the next
    transport is the wrong one without anything saying so.

    With `power_from` the burn and the heat are driven by one number, stated
    once: the watts the heat balance receives for these bodies are the watts
    the depletion fissions at. Point it at a quantity that is the fission
    power - `heat_source` on a fuel body, which is where point kinetics and a
    transport code put theirs.

    The value is the one at the start of the step, held across it, which is
    first order in the macro step like every engine exchange here - measured
    in `tests/check_manufactured.py` - and shrinks with it.
    """
    setting = options["depletion"]
    stated = [key for key in ("power", "power_density", "source_rate")
              if key in setting]
    source = setting.get("power_from")
    if source:
        if stated:
            raise ValueError(
                f"the depletion is told its power twice: power_from names "
                f"{source!r} and the connection also states "
                f"{', '.join(stated)}. One of them would be ignored, and "
                f"whichever it was, the inventory would say it burned at the "
                f"other. State one.")
        if not carry:
            raise ValueError(
                f"power_from ties the burn to what the study is running at, "
                f"step by step - which needs the depletion to follow the "
                f"study's clock. Turn carry_state on, or state a constant "
                f"power for a burn over a schedule of its own.")
        bodies = [body["name"] for body in request.get("regions", [])
                  if body["name"] in options.get("regions", {})]
        if not bodies:
            raise ValueError("the depletion has no body to take a power from")
        total = math.fsum(region_value(request, source, name) for name in bodies)
        if total < 0 or not math.isfinite(total):
            raise ValueError(
                f"{source} for {', '.join(bodies)} came to {total!r} W, "
                f"which is not a power anything can burn at.")
        # Zero is a reactor that is shut down, and it decays - the same thing
        # a stated zero means. It is not refused.
        return {"power": total}
    driving = {}
    for key in stated:
        # Zero is meaningful here - it is what makes a run decay only - so
        # this is the one place a nonpositive rate is accepted.
        driving[key if key != "source_rate" else "source_rates"] = \
            finite(setting[key])
    if len(driving) != 1:
        raise ValueError("state exactly one of power, power_density or "
                         "source_rate for the depletion, or name power_from")
    return driving


def deplete_openmc(request, options, folder):
    """
    Burn the fuel over a stated schedule, and say what is left.

    A depletion is not a snapshot, so it does not fit the shape the rest of
    this bridge has: one invocation runs a whole schedule and reports the end
    of it. That is deliberate. Carrying an inventory across macro steps would
    mean reusing one invocation's results as the next one's starting point,
    and "previous run files are never reused as new results" is the rule that
    keeps a stale answer from being reported as a fresh one. A study wanting
    burnup asks for the schedule it means, once.

    `source_rate` of zero is decay only: no transport is run, the inventory
    simply decays, and the answer is the Bateman solution. That is the mode
    worth checking against arithmetic, because it has a closed form.
    """
    # Everything about the *request* is checked before the solver is imported.
    # A schedule with no timesteps or two things driving it is wrong however
    # OpenMC is installed, and finding that out needs nothing installed.
    setting = options["depletion"]
    chain = setting.get("chain")
    if not chain:
        raise ValueError("depletion needs a chain file")
    if not Path(chain).is_file():
        raise ValueError(f"no depletion chain at {chain}")
    carry = bool(options.get("carry_state"))
    if carry:
        # The study's clock is the schedule. Two schedules would be two
        # different answers about how long this step lasted, so a connection
        # that carries state may not also state its own timesteps.
        if setting.get("timesteps"):
            raise ValueError(
                "a depletion that carries state burns the macro step it is "
                "given, so it cannot also declare its own timesteps. Remove "
                "them, or turn carry_state off and use post mode.")
        span = finite(request["t1"]) - finite(request["t0"])
        if span <= 0:
            raise ValueError("a depletion step needs a positive interval; this "
                             "one was asked to burn zero seconds")
        steps, units = [span], "s"
    else:
        steps = [positive(x) for x in setting.get("timesteps") or []]
        if not steps:
            raise ValueError("depletion needs at least one timestep")
        units = str(setting.get("units", "d"))
    driving = depletion_driving(request, options, carry)

    import openmc
    import openmc.deplete

    # Activity and decay heat are read back off the results, and reading them
    # needs the decay data - which OpenMC looks up through its own config
    # rather than through the operator that just used the same file.
    openmc.config["chain_file"] = chain
    model = openmc_model(request, options, folder)
    carried = (request.get("state") or {}).get("regions") or {}
    if carried:
        # Where the last step left this material, as absolute atom densities
        # rather than fractions: transmutation moves atoms between nuclides
        # and changes how many there are, so a fraction plus a mass density
        # cannot express the answer without also being told the new density.
        materials = {m.id: m for m in model.materials}
        for body in request["regions"]:
            entry = carried.get(body["name"])
            if not entry:
                raise ValueError(
                    f"the carried inventory has nothing for {body['name']}. "
                    f"Continuing from a partial state would restart that body "
                    f"from its fresh composition without saying so.")
            material = materials[whole_setting("material_id", options["regions"][body["name"]]["material_id"])]
            for name in list(material.get_nuclides()):
                material.remove_nuclide(name)
            for name, density in (entry.get("atom_densities") or {}).items():
                material.add_nuclide(str(name), positive(density))
            material.set_density("sum")
    for material in model.materials:
        if material.id in {whole_setting("material_id", entry["material_id"])
                           for entry in options["regions"].values()}:
            material.depletable = True
            material.volume = positive(setting.get(
                "volume_cm3",
                next(finite(body["volume_m3"]) * 1e6 for body in request["regions"]
                     if whole_setting("material_id", options["regions"][body["name"]]["material_id"])
                     == material.id)))
    # The depletion keeps every nuclide it was handed - the Python material
    # still holds them all, and `CoupledOperator` seeds its inventory from it,
    # accepting the chain-only ones as decay nuclides. What must not hold them
    # is the transport input. OpenMC writes its own filtered files for that,
    # but it reads a single-file `model.xml` in preference to them, so the
    # record written here has to be filtered the same way or it shadows the
    # correct one - which is how a carried burn stopped on its second step,
    # on hydrogen-2, with the fresh first step having nothing to filter.
    library = options.get("cross_sections")
    ignored = []
    if library:
        keep = transportable(library)
        ignored = sorted({name for material in model.materials
                          if material.depletable
                          for name in material.get_nuclides()
                          if name not in keep})
    model.export_to_model_xml(folder / "model.xml",
                              nuclides_to_ignore=ignored or None)

    if any(rate == 0 for rate in driving.values()):
        # Nothing is driving the system, so no transport is run at all. That is
        # not an optimisation: a decaying inventory needs no cross sections,
        # and requiring them would mean a nuclide could not be decayed unless
        # it also happened to be in the transport library.
        import numpy
        burnable = [m for m in model.materials if m.depletable]
        micros = [openmc.deplete.MicroXS(
            numpy.zeros((len(m.get_nuclides()), 1, 1)),
            list(m.get_nuclides()), ["(n,gamma)"]) for m in burnable]
        operator = openmc.deplete.IndependentOperator(
            openmc.Materials(burnable), [0.0] * len(burnable), micros,
            chain_file=chain, normalization_mode="source-rate")
        driving = {"source_rates": 0.0}
    else:
        operator = openmc.deplete.CoupledOperator(model, chain_file=chain)
    # Depletion writes its results and runs its transport relative to the
    # working directory, not to a path it is handed. The worker process does
    # exactly one job, so moving it into this invocation's folder is the honest
    # way to keep every artifact where the rest of the bridge promises they are.
    operator.output_dir = folder
    here = Path.cwd()
    try:
        os.chdir(folder)
        integrator = openmc.deplete.PredictorIntegrator(
            operator, steps, timestep_units=units, **driving)
        integrator.integrate()
    finally:
        os.chdir(here)

    produced = folder / "depletion_results.h5"
    if not produced.is_file():
        raise ValueError("the depletion wrote no results file")
    results = openmc.deplete.Results(produced)
    values, extra = {}, {}
    for body in request["regions"]:
        material_id = str(whole_setting("material_id", options["regions"][body["name"]]["material_id"]))
        # Both units are stated rather than taken. OpenMC's defaults for these
        # two neighbouring calls disagree with each other - activity comes back
        # per cubic centimetre and decay heat comes back absolute - and the
        # catalogue defines `activity` in Bq. Taking the default would have
        # under-reported it by the volume of the body, which for the sphere
        # this was found on is a factor of four thousand and looks like nothing
        # in particular.
        _times, activity = results.get_activity(material_id, units="Bq")
        values.setdefault("activity", {})[body["name"]] = finite(activity[-1])
        _times, heat = results.get_decay_heat(material_id, units="W")
        values.setdefault("decay_heat", {})[body["name"]] = finite(heat[-1])
        extra.setdefault("burnup_activity", {})[body["name"]] = \
            [finite(x) for x in activity]
        # Whichever nuclides the study says it is watching, as atom counts over
        # the schedule. Named by the connection rather than chosen here: which
        # ones matter is a property of the question, and a chain of 3820 has no
        # sensible default.
        for nuclide in setting.get("track") or []:
            _t, atoms = results.get_atoms(material_id, str(nuclide))
            extra.setdefault("burnup_atoms", {}).setdefault(
                body["name"], {})[str(nuclide)] = [finite(x) for x in atoms]
    times, keff = results.get_keff()
    if len(keff):
        values["k_eff"] = finite(keff[-1][0])
        extra["burnup_k_eff"] = [finite(k[0]) for k in keff]
    extra["burnup_times"] = [finite(t) for t in times]
    answer = {"values": values, "coefficients": extra,
              "provenance": openmc_provenance(openmc, options),
              "log": [f"OpenMC depletion over {len(steps)} steps of {units}; "
                      f"activity in Bq and decay heat in W at the end of the "
                      f"schedule, not at its start"]}
    if carry:
        # What the next step starts from. Read off the results rather than
        # off the model that was handed to the integrator, so it is where the
        # burn actually ended and not where it began.
        # `get_material` rebuilds the material from the step itself. The
        # alternative, `export_to_materials`, reads a `materials.xml` out of
        # the working directory - which this worker has already left, and
        # which held the fresh composition rather than the burned one.
        last = results[-1]
        was = request.get("state") or {}
        # Where this engine believes it is, from its own arithmetic rather
        # than from what it was asked for: the moment the first call started,
        # plus every second it has actually burned since. The system compares
        # that against the step boundary after each accepted step, so a burn
        # taken twice and reported once shows up as a clock two steps ahead
        # instead of as a quietly over-burned fuel.
        leaving = {"regions": {},
                   "seconds": finite(was.get("seconds", 0.0)) + steps[0],
                   "since": finite(was.get("since", request["t0"]))}
        leaving["at"] = leaving["since"] + leaving["seconds"]
        for body in request["regions"]:
            material = last.get_material(
                str(whole_setting("material_id", options["regions"][body["name"]]["material_id"])))
            densities = {str(name): finite(density) for name, density
                         in material.get_nuclide_atom_densities().items()
                         if finite(density) > 0}
            if not densities:
                raise ValueError(
                    f"the burned inventory for {body['name']} came back empty; "
                    f"carrying it forward would restart from nothing")
            leaving["regions"][body["name"]] = {"atom_densities": densities}
        answer["state"] = leaving
        answer["log"].append(
            f"carried {sum(len(r['atom_densities']) for r in leaving['regions'].values())} "
            f"nuclide densities forward; {leaving['seconds']:g} s burned in total")
    return answer


def profile_cells(tally, quantity, region, declared=()):
    """How many cells along the body this tally really describes.

    A flattened tally is just a list of numbers, and reading it as cells along
    a body is an assumption about what produced it. An energy filter with
    eight groups flattens to eight numbers exactly as an eight-bin axial mesh
    does, and the result would be an energy spectrum drawn along the pin as
    though it were a power shape - a picture nobody would question.

    So the filter has to be the one that was assumed: a single mesh, regular,
    split along exactly one axis. Anything else is refused with what it
    actually is, rather than reinterpreted.
    """
    import openmc
    where = f"the profile tally for {quantity} in {region}"
    filters = list(tally.filters)
    if len(filters) != 1:
        raise ValueError(
            f"{where} has {len(filters)} filters. Its bins are read as cells "
            f"along the body, so position must be the only thing splitting "
            f"them; an energy or nuclide filter multiplies the bins and the "
            f"result would be read as a shape it is not.")
    if declared and isinstance(filters[0], openmc.CellFilter):
        # The transport cells themselves, which is the most honest partition
        # available: the bins are the volumes the physics was solved in, not
        # a second grid laid over them. They must be the cells the connection
        # named, in that order, or the profile is a different shape from the
        # one the temperatures were written into.
        bins = [int(b) for b in filters[0].bins]
        if bins != [whole_setting("cells", c) for c in declared]:
            raise ValueError(
                f"{where} is filtered by cells {bins}, but {region} declares "
                f"{list(declared)}. A profile and the cells it feeds back "
                f"into must be the same cells in the same order.")
        return len(bins)
    if not isinstance(filters[0], openmc.MeshFilter):
        raise ValueError(
            f"{where} is filtered by {type(filters[0]).__name__}, which does "
            f"not describe positions along the body. A distribution needs a "
            f"MeshFilter, or a CellFilter over the cells the connection "
            f"names.")
    mesh = filters[0].mesh
    if not isinstance(mesh, openmc.RegularMesh):
        raise ValueError(
            f"{where} uses a {type(mesh).__name__}. Cells are read as equal "
            f"divisions in order, which only a regular mesh guarantees.")
    dimension = [int(n) for n in mesh.dimension]
    split = [n for n in dimension if n > 1]
    if not split:
        raise ValueError(
            f"{where} has mesh dimension {tuple(dimension)}, which is a single "
            f"cell. A distribution needs at least two, so divide one axis.")
    if len(split) != 1:
        raise ValueError(
            f"{where} has mesh dimension {tuple(dimension)}. A field is one "
            f"direction through the body, so exactly one axis may be divided; "
            f"this one divides {len(split)}.")
    return split[0]


def openmc_mesh_field(sp, openmc, quantity, region, described, score, strength):
    """
    A tally over a mesh, as a value in each bin with the bin's volume.

    Published as a cloud: each bin's centre, in the body's own frame and in
    metres, and the volume of body the bin covers. The bins' curved shapes are
    not shipped - a mapping or a reduction needs where each value is and how
    much body holds it, and a `vertex` mesh says exactly that and nothing it
    does not know.

    Heating is watts in each bin, an amount, and sums. A flux (n/cm2/s) or a
    power density (W/m3) is the bin's score over the bin's own volume, a value
    at that place, and averages by volume - stage 4, the tallies' real
    filter geometry. The division is by each bin's exact volume, which is what
    makes the field's mean by volume the body's own number where the mesh
    spans the body.

    The connection names the tally and where the body's centre is in the
    model's coordinates (`origin`, in cm). Without it a bin centre in the
    model's frame would be read as a place in the body's, silently.
    """
    import g4meshfield
    where = f"the mesh tally for {quantity} in {region}"
    if quantity not in ("heat_source", "neutron_flux", "power_density"):
        raise ValueError(
            f"{where}: heat_source, neutron_flux and power_density are "
            f"published on a mesh, not {quantity}")
    if "cylindrical" in described:
        # Built over the body's own cell (stage 9, M1-2e): read back by its
        # name, a mesh filter and that one cell, centred on the body.
        import g4openmc_app
        tally = sp.get_tally(name=g4openmc_app.mesh_tally_name(region, quantity))
        filters = list(tally.filters)
        if (len(filters) != 2 or not isinstance(filters[0], openmc.MeshFilter)
                or not isinstance(filters[1], openmc.CellFilter) or len(filters[1].bins) != 1):
            raise ValueError(f"{where} was built as a mesh filter and the body's one cell, and reads back as "
                             f"{[type(f).__name__ for f in filters]}")
        described = dict(described, origin=[float(v) for v in filters[0].mesh.origin])
        filters = filters[:1]
    else:
        tally = sp.get_tally(id=whole_setting("tally", described["tally"]))
        filters = list(tally.filters)
    if len(filters) != 1 or not isinstance(filters[0], openmc.MeshFilter):
        raise ValueError(
            f"{where} must be filtered by one mesh filter and nothing else, so "
            f"each value is one place; it has "
            f"{[type(f).__name__ for f in filters]}")
    mesh = filters[0].mesh
    if (not isinstance(mesh, (openmc.RegularMesh, openmc.CylindricalMesh))
            or len(mesh.dimension) != 3):
        raise ValueError(
            f"{where} uses a {type(mesh).__name__} of dimension "
            f"{tuple(mesh.dimension)}; a three-dimensional regular or "
            f"cylindrical mesh is read here, because their bin volumes and "
            f"centres are exact")
    origin = described.get("origin")
    if not isinstance(origin, (list, tuple)) or len(origin) != 3:
        raise ValueError(
            f"{where}: say where {region}'s centre is in the model, as origin "
            f"[x, y, z] in cm")
    means = tally.get_values(scores=[score], value="mean").flatten()
    indices = [tuple(int(i) for i in index) for index in mesh.indices]
    if len(indices) != len(means):
        raise ValueError(
            f"{where} has {len(means)} values for {len(indices)} bins; "
            f"something other than position is splitting them")
    volumes, centroids = mesh.volumes, mesh.centroids
    points, measures, values = [], [], []
    electronvolt = 1.602176634e-19
    for (i, j, k), mean in zip(indices, means):
        centre = centroids[i - 1, j - 1, k - 1]
        points.append([(float(centre[a]) - float(origin[a])) / 100.0
                       for a in range(3)])
        bin_cm3 = float(volumes[i - 1, j - 1, k - 1])
        measures.append(bin_cm3 * 1e-6)
        if quantity == "heat_source":
            values.append(finite(mean) * strength * electronvolt)
        elif quantity == "neutron_flux":
            values.append(finite(mean) * strength / bin_cm3)
        else:
            values.append(finite(mean) * strength * electronvolt / (bin_cm3 * 1e-6))
    field = g4meshfield.MeshField(
        g4meshfield.Mesh(region, "body", points, "vertex", measures=measures,
                         support="body",
                         name=f"OpenMC {type(mesh).__name__} {mesh.id}, "
                              f"{tuple(int(n) for n in mesh.dimension)} bins"),
        values, "total" if quantity == "heat_source" else "local", "cell",
        body=region)
    trouble = field.problems(where)
    if trouble:
        raise ValueError("; ".join(trouble))
    return field.to_dict()


def mesh_coverage(field, cell_watts, stated, region):
    """The share of a body's cell tally of heating that its built mesh tally
    holds (stage 9, M1-2e; Gate's (h)), said - or refused below the stated
    `coverage`, so a grid that misses part of the cell is never hidden by the
    shape's normalising."""
    held = math.fsum(field["values"])
    whole = finite(cell_watts)
    if not whole > 0:
        raise ValueError(f"heat_source in {region}: the cell's heating is {whole!r} W, so no share of it is held")
    share, least = held / whole, float(stated["coverage"])
    said = (f"heat_source in {region}: the mesh tally holds {share:.6g} of the {region} cell's heating "
            f"({held:.9g} of {whole:.9g} W; stated at least {least:g})")
    if not share >= least:
        raise ValueError(f"{said} - below it, so the mesh misses heat the cell holds, and it is refused")
    return said


# OpenMC's own volume of a body's cells (stage 6b): how many points its
# stochastic calculation throws, unless the connection says `volume_samples`;
# the largest share of the volume its sigma may be for the answer to count at
# all (Gate's G3: a comparison within three sigma passes anything when sigma is
# large); and the difference past which two descriptions of one body are said
# in the run's notes when the connection states no `volume_tolerance` of its
# own.
VOLUME_SAMPLES = 1_000_000
VOLUME_RESOLVED = 0.003
VOLUME_NOTE = 0.01


def volume_key(model, cells, samples, low, high, identity=None):
    """What a measured volume is kept under: the model file's bytes - so an
    edited model is measured again - or, for a geometry the app describes,
    that geometry's own text (stage 8, M1b) - with the cells, the samples and
    the box."""
    import hashlib
    if identity is not None:
        digest = hashlib.sha256(identity.encode())
    else:
        with open(model, "rb") as handle:
            digest = hashlib.sha256(handle.read())
    digest.update(json.dumps([sorted(int(c) for c in cells), int(samples),
                              [float(v) for v in low],
                              [float(v) for v in high]]).encode())
    return digest.hexdigest()


def cells_volume(options, cells, folder, geometry=None):
    """
    OpenMC's own volume of these cells of the reference model, in cm3:
    (volume, sigma, samples, from the cache) - or None where a cell has no
    finite box to throw points into.

    A separate `openmc --volume` run, in a folder of its own, before any
    transport: the transport's random numbers are not touched by it. Kept in
    a cache beside the engine's working folders - never in a study, never in
    git - under the model file's digest with the cells, the samples and the
    box, so a changed model is measured again and an unchanged one is not.
    """
    import openmc
    identity = None
    if options.get("geometry") == "app":
        import g4openmc_app
        model = g4openmc_app.build_model(openmc, geometry, options)
        identity = json.dumps(geometry, sort_keys=True)
    else:
        model = openmc.Model.from_model_xml(options["model"])
    if options.get("cross_sections"):
        model.materials.cross_sections = options["cross_sections"]
    every = model.geometry.get_all_cells()
    missing = [c for c in cells if c not in every]
    if missing:
        raise ValueError(f"the model has no cells {missing}")
    chosen = [every[c] for c in cells]
    low = [min(float(cell.bounding_box.lower_left[i]) for cell in chosen)
           for i in range(3)]
    high = [max(float(cell.bounding_box.upper_right[i]) for cell in chosen)
            for i in range(3)]
    if not all(math.isfinite(v) for v in low + high):
        return None
    samples = whole_setting("volume_samples", options.get("volume_samples", VOLUME_SAMPLES))
    cache = (Path(folder).resolve().parent / "volume_cache"
             / f"{volume_key(options.get('model'), cells, samples, low, high, identity)}.json")
    if cache.is_file():
        kept = json.loads(cache.read_text(encoding="utf-8"))
        return kept["volume_cm3"], kept["sigma_cm3"], kept["samples"], True
    work = Path(folder) / "volume"
    work.mkdir(parents=True, exist_ok=True)
    model.settings.volume_calculations = [
        openmc.VolumeCalculation(chosen, samples, low, high)]
    model.export_to_model_xml(work / "model.xml")
    run_command([options.get("executable", "openmc"), "--volume"], work,
                options.get("solver_timeout", 540))
    found = openmc.VolumeCalculation.from_hdf5(work / "volume_1.h5")
    box = math.prod(h - l for l, h in zip(low, high))
    share = math.fsum(v.nominal_value for v in found.volumes.values()) / box
    # One throw of points, so the cells' shares are not independent: the
    # sigma of their total is the binomial one of the total share.
    volume = share * box
    sigma = box * math.sqrt(max(share * (1.0 - share), 0.0) / samples)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"volume_cm3": volume, "sigma_cm3": sigma,
                                 "samples": samples, "cells": sorted(cells),
                                 "box": [low, high]}), encoding="utf-8")
    return volume, sigma, samples, False


def described_twice(request, options, folder):
    """
    How OpenMC's cells of each body stand to the body the app describes:
    ({provenance line per body}, [notes]). Raises beyond a stated tolerance.

    The transport tracks the model file's constructive-solid cells; the app
    has the body's geometry, and a finite-element solve its mesh of it. Only
    whoever wrote the model file made the cells that body - so it is
    measured, every run (stage 6b): OpenMC's own volume of the cells
    the connection names, against the volume the request carries for the
    body, which is the volume the flux below is divided by. "Agrees" is said
    only when the two are within three sigma and sigma is under 0.3 % of the
    volume; a larger sigma is "not resolved" at that many samples, not a pass.
    A `volume_tolerance` the connection states refuses beyond it; with none
    stated, beyond 1 % is said.
    """
    lines, said = {}, []
    tolerance = options.get("volume_tolerance")
    tolerance = None if tolerance is None else positive(tolerance)
    volumes = {v.get("name"): v for v in
               g4placement.volumes(request.get("geometry"))}
    for body in request["regions"]:
        entry = (options.get("regions") or {}).get(body["name"]) or {}
        cells = [whole_setting("cells", c) for c in (entry.get("cells") or ())]
        if not cells or not body.get("volume_m3"):
            continue
        name = body["name"]
        got = cells_volume(options, cells, folder, request.get("geometry"))
        if got is None:
            lines[f"cells of {name}"] = (
                f"OpenMC's cells {cells} were not measured: they have no "
                f"finite box to measure them in")
            continue
        volume, sigma, samples, kept = got
        line, note = volume_verdict(name, cells, volume, sigma, samples, kept,
                                    positive(body["volume_m3"]) * 1e6, tolerance,
                                    whose=volume_source(volumes.get(name)))
        lines[f"cells of {name}"] = line
        if note:
            said.append(note)
    return lines, said


def volume_source(volume):
    """Which volume the app hands a bridge for a body - `g4regions.
    shape_volume`'s: a primitive's formula, a CAD part's OpenCASCADE measure,
    an imported surface's own. Never a finite-element mesh's."""
    shape = (volume or {}).get("shape")
    if shape in ("box", "tube", "sphere"):
        return f"its {shape}'s formula"
    if shape == "cad":
        return "its part's volume as OpenCASCADE measured it"
    if shape == "mesh":
        return "its surface mesh's"
    return "as the app holds it"


def volume_verdict(name, cells, volume, sigma, samples, kept, app, tolerance,
                   whose="as the app holds it"):
    """
    One body's two volumes, judged: (the record's line, a note or None).
    Raises beyond a stated tolerance.

    `volume` +/- `sigma` is OpenMC's of the cells, in cm3, from `samples`
    points (`kept`: read from the cache); `app` the body's, in cm3;
    `tolerance` the connection's `volume_tolerance`, or None. Agreement is
    said only of a resolved measurement - sigma under 0.3 % of the volume -
    within three sigma. A refusal or a note is made only of a difference that
    is past three sigma as well as past the bound: a stated tolerance smaller
    than the measurement can see does not refuse on noise.
    """
    difference = (volume - app) / app
    spread = sigma / volume if volume > 0 else math.inf
    apart = abs(volume - app) / sigma if sigma > 0 else math.inf
    head = (f"OpenMC's cells {list(cells)} hold {volume:.6g} cm3 +/- {sigma:.2g} "
            f"({samples:,} samples{', as measured before' if kept else ''}); "
            f"the app's {name} {app:.6g} cm3 ({whose}, which the flux is "
            f"divided by): ")
    if spread > VOLUME_RESOLVED:
        verdict = (f"not resolved at {samples:,} samples - sigma is "
                   f"{spread:.2%} of the volume, over the "
                   f"{VOLUME_RESOLVED:.1%} a comparison needs; raise "
                   f"volume_samples")
        note = (f"{name}: the volume_tolerance of {tolerance:.3%} could not be "
                f"checked - {verdict}." if tolerance is not None else None)
        return head + verdict, note
    if apart <= 3.0:
        return head + f"they agree ({difference:+.3%}, {apart:.1f} sigma)", None
    verdict = f"they differ by {difference:+.3%} ({apart:.1f} sigma)"
    if tolerance is not None and abs(difference) > tolerance:
        raise ValueError(
            f"{name}: OpenMC's cells {list(cells)} hold {volume:.6g} cm3 and "
            f"the app's body {app:.6g} cm3, {difference:+.3%} apart, beyond the "
            f"volume_tolerance of {tolerance:.3%} this connection states - the "
            f"transport and the rest of the study would be describing two "
            f"different parts.")
    note = None
    if tolerance is None and abs(difference) > VOLUME_NOTE:
        note = (f"{name}: OpenMC's cells describe {difference:+.2%} of the "
                f"volume the app's body has ({volume:.6g} against {app:.6g} "
                f"cm3) - more than 1 %, and no volume_tolerance is stated.")
    return head + verdict, note


def against_key(region):
    """Where a mesh's shortfall is said in its record, beside the lines
    `g4volmesh.Body.record_lines` writes for it."""
    return f"mesh of {region} against its geometry"


def mesh_against_geometry(record, options, region):
    """
    What a mesh's shortfall against the geometry it is a mesh of says, where
    the mesh is made (stage 6b): refused beyond a `volume_tolerance` the
    connection states; with none stated, a note past 1 %; otherwise nothing.

    `record` is `g4volmesh.Body.record()`: the volume OpenCASCADE measured of
    the geometry and the one the elements enclose. Tetrahedra inscribed in a
    curved surface enclose less than it, by about the square of the mesh size.
    """
    deficit = record.get("deficit")
    if deficit is None:
        return None
    # One convention with the number published as `mesh_deficit`: positive
    # where the mesh encloses less than the geometry - said as "less" or
    # "more", never as a signed share beside a positive deficit.
    measured = f"{record['meshed_m3']:.6g} of {record['volume_m3']:.6g} m3"
    share = (f"{abs(100 * deficit):.3f} % {'less' if deficit >= 0 else 'more'} "
             f"than the geometry it is a mesh of ({measured}; mesh_deficit "
             f"{deficit:+.4f})")
    tolerance = options.get("volume_tolerance")
    if tolerance is not None:
        tolerance = positive(tolerance)
        if abs(deficit) > tolerance:
            raise ValueError(
                f"{region}: its mesh encloses {share}, beyond the "
                f"volume_tolerance of {tolerance:.3%} this connection states. "
                f"Refine the mesh (mesh_size), or state a looser tolerance.")
        return None
    if abs(deficit) > VOLUME_NOTE:
        return (f"{region}: its mesh encloses {share} - more than 1 %, and no "
                f"volume_tolerance is stated. It is the faceting of a curved "
                f"surface, and falls as the square of the mesh size.")
    return None


# The worker's GLOBAL answers (stage 9, M1-3f): numbers for the whole core, read off the statepoint itself and never
# from a body's tally - exactly the bridge's produced quantities whose catalogue scope is "global" (test_k_live's B6c).
# solve_openmc reads it where it walks the wants; a global answer missing here was looked for as a body named None.
OPENMC_GLOBAL_ANSWERS = ("k_eff", "beta_eff", "generation_time", "k_live", "k_live_sigma")


def k_live_values(k, sigma, asked):
    """{k_live, k_live_sigma} of a statepoint's k and its standard deviation, each where it is asked for (stage 9,
    M1-3b): the live transport's own k as a number of its own, and its sigma beside it as a value, not the shared
    monte_carlo_std_dev coefficient another OpenMC block would overwrite."""
    out = {}
    if "k_live" in asked:
        out["k_live"] = finite(k)
    if "k_live_sigma" in asked:
        out["k_live_sigma"] = finite(sigma)
    return out


@solver(OpenMCAdapter)
def solve_openmc(request, options, folder):
    if options.get("depletion"):
        return deplete_openmc(request, options, folder)
    import openmc
    # How the model's cells stand to the bodies the app describes, measured
    # before the transport and apart from it.
    described, twice = described_twice(request, options, folder)
    point = openmc_run(request, options, folder)
    mapping = options["regions"]
    values, errors, extra, notes, fields = {}, {}, {}, [], {}
    mesh_fields = {}
    with openmc.StatePoint(point) as sp:
        if sp.run_mode == "eigenvalue":
            values["k_eff"] = finite(sp.keff.nominal_value)
            errors["k_eff"] = finite(sp.keff.std_dev)
        asked = {w["quantity"] for w in request["wants"]}
        if sp.run_mode == "eigenvalue":
            values.update(k_live_values(sp.keff.nominal_value, sp.keff.std_dev, asked))
        if asked & {"beta_eff", "generation_time"}:
            # OpenMC's own ratios and their uncertainties (propagated by the
            # uncertainties package as independent, as OpenMC does).
            kinetics = sp.get_kinetics_parameters()
            beta = kinetics.beta_effective
            if beta is not None and getattr(beta, "size", 1) > 1:
                beta = sum(beta)        # grouped (M3-1): the total is the groups' sum
            for quantity, value in (("beta_eff", beta),
                                    ("generation_time", kinetics.generation_time)):
                if quantity in asked:
                    if value is None:
                        raise ValueError(f"OpenMC's statepoint holds no {quantity}")
                    values[quantity] = finite(value.nominal_value)
                    errors[quantity] = finite(value.std_dev)
        if options.get("kinetics") == "groups":
            # The constants PointKinetics reads (stage 8, M3-1): coefficients,
            # each with its sigma; and the record names the library and the
            # nuclides that carry delayed data.
            extra.update(kinetics_groups(sp))
        for wanted in request["wants"]:
            quantity, region = wanted["quantity"], wanted["region"]
            if quantity in OPENMC_GLOBAL_ANSWERS:
                continue
            body = next(r for r in request["regions"] if r["name"] == region)
            entry = mapping[region]
            score = {"neutron_flux": "flux", "heat_source": "heating-local",
                     "power_density": "heating-local"}[quantity]
            profile = whole_setting("profiles", (entry.get("profiles") or {}).get(quantity, 0))
            tally = sp.get_tally(id=profile or whole_setting("tallies", entry["tallies"][quantity]))
            means = tally.get_values(scores=[score], value="mean").flatten()
            stds = tally.get_values(scores=[score], value="std_dev").flatten()
            if not profile and len(means) != 1:
                raise ValueError("each mapped OpenMC tally must have one spatial/energy/nuclide bin")
            if profile:
                cells = profile_cells(tally, quantity, region,
                                      entry.get("cells") or ())
                for filt in tally.filters:
                    if isinstance(filt, openmc.MeshFilter):
                        dimensions = tuple(filt.mesh.dimension)
                        split_axis = 'xyz'[next(i for i, n in enumerate(dimensions) if n > 1)]
                        declared_axis = str(options.get('axis', 'z'))
                        if declared_axis != split_axis:
                            raise ValueError(f'{region}: tally mesh runs along {split_axis}, '
                                             f'but the profile declares {declared_axis}')
                if cells != len(means):
                    raise ValueError(
                        f"the profile tally for {quantity} in {region} has "
                        f"{len(means)} values for {cells} cells; something "
                        f"other than position is splitting the bins")
            strength = positive(options["source_rate"])
            factor = strength / (positive(body["volume_m3"]) * 1e6) if quantity == "neutron_flux" else strength * 1.602176634e-19
            if quantity == "power_density":
                factor /= positive(body["volume_m3"])
            meshed = (entry.get("meshes") or {}).get(quantity)
            if meshed:
                mesh_fields.setdefault(quantity, {})[region] = openmc_mesh_field(
                    sp, openmc, quantity, region, meshed, score, strength)
                notes.append(f"{quantity} in {region} came back on a mesh of "
                             f"{len(mesh_fields[quantity][region]['values'])} "
                             f"bins, as watts at each bin's centre")
            if not profile:
                values.setdefault(quantity, {})[region] = finite(means[0]) * factor
                errors.setdefault(quantity, {})[region] = finite(stds[0]) * factor
                if meshed and "cylindrical" in meshed:
                    notes.append(mesh_coverage(mesh_fields[quantity][region], values[quantity][region],
                                               meshed, region))
                continue
            # The tally's bins in order are cells along the body. A watt is a
            # watt wherever it was scored, so heating sums; a flux or a power
            # density is a value per unit volume, and each bin holds 1/N of
            # the body, so the same tally divided by a smaller volume is that
            # much larger. Getting this the wrong way round would leave the
            # cells right and the total wrong by N, which is why the field and
            # its scalar are checked against each other on arrival.
            cells = len(means)
            kind = "total" if quantity == "heat_source" else "local"
            per_bin = factor if kind == "total" else factor * cells
            shape = [finite(m) * per_bin for m in means]
            fields.setdefault(quantity, {})[region] = {
                "edges": [i / cells for i in range(cells + 1)],
                "values": shape, "kind": kind,
                "axis": str(options.get("axis", "z")), "body": region}
            values.setdefault(quantity, {})[region] = (
                math.fsum(shape) if kind == "total" else math.fsum(shape) / cells)
            # How uncertain the body's number is. Summing the bins' variances
            # assumes the bins are independent, and they are not: one history
            # scores in several, so their deviations are correlated, and a
            # statepoint keeps no covariance between bins. A tally over the
            # whole body carries that covariance in its own batches, so where
            # the connection names one, its deviation is the answer; where it
            # does not, the bins' deviations summed are an upper bound whatever
            # the correlation, and are reported as one.
            whole = whole_setting("tallies", (entry.get("tallies") or {}).get(quantity, 0))
            if whole and whole != profile:
                spread = sp.get_tally(id=whole).get_values(
                    scores=[score], value="std_dev").flatten()
                if len(spread) != 1:
                    raise ValueError(
                        f"tally {whole} for {quantity} in {region} has "
                        f"{len(spread)} bins; a tally over the whole body has one")
                errors.setdefault(quantity, {})[region] = finite(spread[0]) * factor
                said = (f"uncertainty from tally {whole}'s own batches, which "
                        f"carry the covariance between the bins")
            else:
                errors.setdefault(quantity, {})[region] = math.fsum(
                    abs(finite(s)) * per_bin for s in stds) / (
                        1.0 if kind == "total" else cells)
                said = ("uncertainty an upper bound, the bins' deviations "
                        "summed: a statepoint keeps no covariance between bins, "
                        "and no tally over the whole body was named")
            notes.append(f"{quantity} in {region} came back as {cells} cells "
                         f"along the body; {said}")
    if options.get("coefficients", {}).get("alpha_fuel") is not None:
        if "k_eff" not in values:
            raise ValueError("alpha_fuel is measured between two eigenvalue "
                             "runs; this model is not one")
        alpha, spread, warm_k, delta = doppler_coefficient(
            request, options, folder, values["k_eff"], errors["k_eff"])
        # Read by PointKinetics off the model, by this exact name.
        extra["alpha_fuel"] = alpha
        extra["alpha_fuel_std_dev"] = spread
        notes.append(f"alpha_fuel {alpha:.4g} +/- {spread:.2g} per K, from "
                     f"k {values['k_eff']:.6f} at the stated fuel temperature "
                     f"and {warm_k:.6f} at +{delta:g} K")
    answer = {"values": values,
              "coefficients": dict(extra, monte_carlo_std_dev=errors),
              "provenance": dict(openmc_provenance(openmc, options),
                                 **described),
              "log": ["OpenMC flux: n/cm2/s; heat: W; power density: W/m3; "
                      "prescribed nuclide composition"] + list(_model_notes)
                     + twice + notes}
    if fields:
        answer["fields"] = fields
    if mesh_fields:
        answer["mesh_fields"] = mesh_fields
    if options.get("restart") is not None:
        # The state the next call restarts from: this call's own final bank, by its file (stage 9, M1-2b).
        answer["state"], said = openmc_restart_state(point, request, options, folder)
        answer["log"].append(said)
    answer["log"].extend(openmc_entropy_said(point, request, options))
    return answer


def fem_conduction(body, mesh, held, loads, density, conductivity, label,
                   precedence=()):
    """
    Steady conduction on this mesh, solved in process by the app's backend.

    The same problem the deck states - the held faces held, every other face
    insulated, and the heat either spread through the body or placed at named
    nodes - assembled by `g4fem` on the tetrahedra `g4volmesh` built. Returns
    the temperature at every node by its tag, what crosses each held face, and
    who solved it.

    The load for a heat spread evenly is scikit-fem's own integral of it
    against each node's basis function, which for linear tetrahedra is a
    quarter of each element's volume - the same share CalculiX's *DFLUX puts
    on each corner, which is why the two agree node for node.
    """
    import numpy
    import skfem
    import g4fem

    solid = g4fem.Solid(mesh, label=label)
    operator = solid.operator(held=tuple(held), precedence=tuple(precedence))
    tags = sorted(body.nodes)
    if loads is not None:
        per_node = numpy.array([float(loads.get(tag, 0.0)) for tag in tags])
    else:
        per_node = float(density) * solid.measures
    places = numpy.array(operator.places[:operator.states], dtype=int)
    values = operator.solve(positive(conductivity), held=held,
                            source=per_node[places] if places.size else None)
    crossing = operator.face_flows(positive(conductivity),
                                   values[:operator.states], held=held)
    # What was placed on a held node never entered the body: its value is
    # stated, so the heat put there leaves through the boundary without being
    # conducted. CalculiX's reactions leave it out for the same reason, and
    # both balances add it back.
    on_held = float(numpy.sum(per_node)) - float(numpy.sum(per_node[places])
                                                 if places.size else 0.0)
    field = {tags[place]: float(value)
             for place, value in zip(operator.places, values)}
    return field, crossing, on_held, {
        "solver": f"g4fem {g4fem.MODULE_VERSION} on scikit-fem "
                  f"{skfem.__version__}",
        "elements": "linear tetrahedra"}


CAPACITY_AGREEMENT = 1e-12      # a stated capacity against sum(rho c_p measure), relative (GATE_M3_A2_CODE_WORD)


def fem_transient(body, mesh, held, loads, density, conductivity, rho, specific_heat, start, dt, film, label,
                  precedence=(), flux=None, capacity_J_per_K=None, coupled=None, ledger=None, node_film=None,
                  node_ledger=None):
    """
    One backward-Euler step of conduction on this mesh by g4fem (stage 8, M3-3), from `start` ({node tag: K}) over
    `dt`: the capacity rho cp lumped on each node, the conductivity and the specific heat read at the STEP'S START
    temperature - lagged one step, first order like the step, so the step is one linear solve; a stated table is read
    element by element (conductivity) and node by node (specific heat). Returns the field by tag, what crosses each
    held or film face, the heat placed on held nodes, the rate the body stored heat at over the step, and who solved.

    a2 (stage 9, M3, F-i; GATE_M3_A2_CODE_WORD): `capacity_J_per_K`, the body's capacity stated in place of the
    specific heat - its one c_p made at this call, C / sum(rho x measure) on this call's own measures, and the lumped
    capacity held to C within CAPACITY_AGREEMENT; `coupled`, J/K at the body's capacity-weighted mean (g4fem's
    step). Their numbers go into `ledger` (a dict): the coupled capacity's rate, coupled (mean1 - mean0) / dt, is
    apart from the body's stored rate, which stays the body's own.
    """
    import numpy
    import skfem
    import g4fem

    solid = g4fem.Solid(mesh, label=label)
    # A stated flux (a draw, stage 9, M3, piece 2) acts on an exchanging face, as a film does; with none, the
    # operator is the film faces' alone, as before.
    flux = {str(face): float(value) for face, value in (flux or {}).items()}
    exchanging = tuple(film) + tuple(face for face in flux if face not in film)
    operator = solid.operator(held=tuple(held), exchanging=exchanging, precedence=tuple(precedence))
    tags = sorted(body.nodes)
    places = numpy.array(operator.places[:operator.states], dtype=int)
    before = numpy.array([float(start[tags[p]]) for p in places])
    if loads is not None:
        per_node = numpy.array([float(loads.get(tag, 0.0)) for tag in tags])
    else:
        per_node = float(density) * solid.measures
    if isinstance(conductivity, (list, tuple)):
        means = operator.element_means(before, held=held)
        k = numpy.array([stated_property(conductivity, t, "conductivity") for t in means])
    else:
        k = positive(conductivity)
    ledger = {} if ledger is None else ledger
    if capacity_J_per_K is not None:
        # The body's capacity stated (a2): its one specific heat made here, on this call's measures; no mass typed.
        stated = float(capacity_J_per_K)
        mass = math.fsum(float(rho) * operator.measures[:operator.states])
        cp = numpy.full(operator.states, stated / mass)
    else:
        cp = numpy.array([stated_property(specific_heat, t, "specific_heat") for t in before])
    capacity = float(rho) * cp
    if capacity_J_per_K is not None:
        lumped = math.fsum(capacity * operator.measures[:operator.states])
        agreement = (lumped - stated) / stated
        if not abs(agreement) <= CAPACITY_AGREEMENT:
            raise ValueError(f"{label}: the lumped capacity sum(rho c_p measure) is {lumped!r} J/K against the stated "
                             f"{stated!r} J/K, relative {agreement:.3g}, beyond {CAPACITY_AGREEMENT:g}")
        ledger.update(stated_J_per_K=stated, lumped_J_per_K=lumped, agreement=agreement,
                      specific_heat_J_per_kg_K=float(cp[0]) if cp.size else None, mass_kg=mass)
    films = {face: (float(h), float(outside)) for face, (h, outside) in film.items()}
    values = operator.step(k, capacity, before, dt, held=held, film=films or None, flux=flux or None,
                           source=per_node[places] if places.size else None, coupled=coupled)
    after = values[:operator.states]
    stored = float(numpy.sum(capacity * operator.measures[:operator.states] * (after - before))) / float(dt)
    if coupled is not None:
        # The coupled capacity's rate (a2's F-i), apart from the body's: by the step's own weights.
        weights = operator.capacity_weights(capacity)
        mean0, mean1 = float(weights @ before), float(weights @ after)
        ledger.update(coupled_J_per_K=float(coupled), weight="capacity", mean_before_K=mean0, mean_after_K=mean1,
                      dt_s=float(dt), rate_W=float(coupled) * (mean1 - mean0) / float(dt), stored_W=stored)
    crossing = operator.face_flows(k, after, held=held, film=films or None, flux=flux or None)
    if node_film:
        # Node B (stage 9b, R-127): its own film alone, on this step's matrices and its end temperatures, so what
        # leaves the fuel to node B is the number node B takes; positive out of the body, into node B.
        own = operator.face_flows(k, after, held=held, film={face: (float(h), float(outside))
                                                              for face, (h, outside) in node_film.items()})
        node_ledger["into_W"] = -math.fsum(own[face] for face in node_film)
    on_held = float(numpy.sum(per_node)) - float(numpy.sum(per_node[places]) if places.size else 0.0)
    field = {tags[place]: float(value) for place, value in zip(operator.places, values)}
    return field, crossing, on_held, stored, {
        "solver": f"g4fem {g4fem.MODULE_VERSION} on scikit-fem {skfem.__version__}",
        "elements": "linear tetrahedra",
        "transient": "one backward-Euler step per call, the capacity lumped, the conductivity and specific heat at "
                     "the step's start temperature"}


def energy_balance(put_in, flows, on_held=0.0):
    """
    (balance, scale) of one account of a body's heat, or of several bodies'.

    `put_in` is the heat released inside, in watts; `flows` every heat flow
    across the boundary, positive INTO the body - a held face's reaction, or a
    held node's, and what crosses a face it shares with a body solved with it;
    `on_held` the part of `put_in` placed on held nodes, which leaves through
    the boundary without being conducted.

    The balance is what came in less what went out, over the GROSS FLOW:
    max(everything that brings heat in, everything that takes it out) - the
    source and each flow in on one side, each flow out and what left from the
    held nodes on the other (Gate's ruling, stage 6b, M3c). A body with a
    source and flows out only is scaled by what it puts in, as it always was,
    so its number does not move; a body heat runs through is scaled by what
    runs through it. It had been scaled by the NET flow over the boundary,
    which is zero for a body with nothing released in it and two faces held:
    rounding over rounding, published as a balance of 1 (a lone tube, 0 W, its
    bore and skin held), -0.82 or 0.91 (three tubes in a plate) - a stage-5c
    defect the tube cases of M3c exposed.

    A flow known per face - g4fem's reaction on each held face, and every
    flow of bodies solved as one - is counted per face; CalculiX's reactions
    come per held node and are counted per node, so a face that takes heat in
    at one end and out at the other counts both. On the scale the two differ
    by a fraction of a percent; the balance they scale is the same.
    """
    inflow = math.fsum([max(put_in, 0.0), max(-on_held, 0.0)]
                       + [flow for flow in flows if flow > 0])
    outflow = math.fsum([max(-put_in, 0.0), max(on_held, 0.0)]
                        + [-flow for flow in flows if flow < 0])
    scale = max(inflow, outflow)
    return ((inflow - outflow) / scale if scale > 0 else 0.0), scale


@solver(MeshedHeatAdapter)
def solve_meshfem(request, options, folder):
    """
    Mesh the body the request describes, and solve conduction on it.

    A body arrives one of two ways. Ordinarily it is meshed here, from the
    geometry. When the app has already meshed it - because values were carried
    onto that mesh on their way here - the request names the mesh and the solve
    uses it as given: the heat was placed on those nodes, and meshing again,
    however deterministic, would be a second geometry to keep in step.

    Heat is the body's number spread evenly over its elements or, where a mesh
    field arrived, the watts at each node as concentrated loads.

    Either way the answer carries its own heat balance: what went in, against
    what CalculiX says left through the held faces. CalculiX's reaction at a
    held node counts only what conduction brought to it - a load placed on the
    held node itself leaves through the boundary uncounted, which was measured
    when this was written - so the load on held nodes is added back. Left out,
    it read as half the power going nowhere.
    """
    import g4meshfield
    import g4volmesh
    from g4meshfield import Mesh, MeshField

    wanted = [(w["quantity"], w["region"]) for w in request["wants"]]
    for quantity, _region in wanted:
        if quantity not in ("temperature", "energy_balance", "displacement_vector",
                            "energy_stored", "energy_lost", "energy_stored_coupled") + NODE_B_QUANTITIES:
            raise ValueError(f"meshfem answers for temperature and its energy "
                             f"balance, and a free thermal expansion's "
                             f"displacement_vector, not {quantity}")
    # A transient connection that states its expansion (stage 8, M3-5).
    expanding = transient_expansion(options) if options.get("transient") else None
    # The ledger's two flows are a transient g4fem step's own numbers: what it
    # stored over the step and what left through its faces (stage 8, M3-6).
    if any(q in ("energy_stored", "energy_lost", "energy_stored_coupled") for q, _r in wanted) and not (
            options.get("transient")
            and str(options.get("backend", "calculix")).lower() == "g4fem"):
        raise ValueError(
            "energy_stored and energy_lost are a transient g4fem step's own flows - what it "
            "stored over the step and what left through its faces; ask them of a transient "
            "connection with backend g4fem")
    # a2 (stage 9, M3; GATE_M3_A2_CODE_WORD): a coupled capacity's rate is its own quantity, asked beside the body's
    # energy_stored, so the ledger keeps both; the two keys are one body's.
    body_capacity, coupled = stated_capacities(options)
    asked = {q for q, _r in wanted}
    if "energy_stored_coupled" in asked and coupled is None:
        raise ValueError("energy_stored_coupled is a coupled capacity's rate: ask it of a connection that states "
                         "coupled_capacity")
    if coupled is not None and "energy_stored" in asked and "energy_stored_coupled" not in asked:
        raise ValueError("a coupled capacity stores heat apart from the body's energy_stored: ask "
                         "energy_stored_coupled beside it, or the ledger misses the coupled capacity's share")
    if (body_capacity is not None or coupled is not None) and len({r for _q, r in wanted}) != 1:
        raise ValueError(f"fuel_capacity_J_per_K and coupled_capacity are one body's, and this call asks of "
                         f"{len({r for _q, r in wanted})}: {sorted({r for _q, r in wanted})}")
    # Node B (stage 9b, R-127; plan s9b/S9B_PLAN_4.md Q-4): a lumped body of its own temperature behind named faces,
    # read from the connection as stated (its "after" steps with the connection's own). Its heat leaves the fuel
    # through those faces, so the fuel's energy_lost holds it: energy_into_node_b is asked beside it.
    node_b = stated_node_b(options)
    if asked & set(NODE_B_QUANTITIES) and node_b is None:
        raise ValueError(f"{', '.join(sorted(asked & set(NODE_B_QUANTITIES)))}: node B's quantities, asked of a "
                         f"connection that states node_b")
    if node_b is not None and "energy_lost" in asked and "energy_into_node_b" not in asked:
        raise ValueError("node B's heat leaves the fuel through its faces and is in the fuel's energy_lost: ask "
                         "energy_into_node_b beside it, or the ledger counts it as lost")
    if node_b is not None and len({r for _q, r in wanted}) != 1:
        raise ValueError(f"node_b is one body's, and this call asks of {len({r for _q, r in wanted})}: "
                         f"{sorted({r for _q, r in wanted})}")
    # The decay heat (stage 9b P-I; GATE_S9B_PI_PLAN_RULING R-371, R-372): from its from_t, the connection's own switch,
    # the body is heated by f_dep x P + D in place of P (decay_heat_step); before it nothing is changed, carried or said.
    decay = stated_decay_heat(options)
    if decay is not None and len({r for _q, r in wanted}) != 1:
        raise ValueError(f"decay_heat is one body's, and this call asks of {len({r for _q, r in wanted})}: "
                         f"{sorted({r for _q, r in wanted})}")
    if decay is not None:
        dh_t0, dh_t1, dh_at = finite(request["t0"]), finite(request["t1"]), decay["from_t"]
        if dh_t0 + 1e-9 * max(1.0, abs(dh_at)) < dh_at < dh_t1 - 1e-9 * max(1.0, abs(dh_at)):
            raise ValueError(f"decay_heat's from_t = {dh_at:.9g} s falls inside this call's step from {dh_t0:.9g} to "
                             f"{dh_t1:.9g} s; it starts on a step's start")
    if any(q == "displacement_vector" for q, _r in wanted):
        backend = str(options.get("backend", "calculix")).lower()
        if expanding is not None and expanding["every"] != 1:
            raise ValueError(
                f"displacement_vector answered at every step needs an expansion at every "
                f"step, expand_every 1, not {expanding['every']}; the followed dimensions "
                f"are the answer of every k-th step")
        if backend != "calculix" and expanding is None:
            raise ValueError(
                f"displacement_vector is a free thermal expansion CalculiX "
                f"solves on the body's mesh; the {backend} backend solves "
                f"conduction only")
    volumes = {v["name"]: v for v in g4placement.volumes(request["geometry"])}
    values, fields, mesh_fields, notes = {}, {}, {}, []
    followed = {}          # a transient's followed dimensions, by body (M3-5)
    records = {}           # each body's mesh, against its geometry
    capacities = {}        # a2's stated and coupled capacities' numbers, by body (stage 9, M3)
    node_records = {}      # node B's numbers at this call, by body (stage 9b, R-127)
    decay_records = {}     # the decay heat's numbers at this call, by body (stage 9b P-I)
    # A transient connection (stage 8, M3-3): one backward-Euler step over the
    # interval it is asked for, from the temperatures the app carried from the
    # last call - or, at the first, from each body's start temperature, uniform
    # - and those it reaches handed back as the state to carry. The clock is
    # the app's; this keeps nothing.
    transient = bool(options.get("transient"))
    leaving = None
    if transient:
        if any(q == "displacement_vector" for q, _r in wanted) and expanding is None:
            raise ValueError("a transient meshfem connection answers temperature and its energy balance; the free "
                             "thermal expansion is asked of a steady one")
        step = finite(request["t1"]) - finite(request["t0"])
        if not step > 0:
            raise ValueError(f"a transient meshfem step from {request['t0']} to {request['t1']} s goes nowhere")
        was = request.get("state") or {}
        carried = was.get("regions") or {}
        leaving = {"regions": {},
                   "seconds": finite(was.get("seconds", 0.0)) + step,
                   "since": finite(was.get("since", request["t0"]))}
        leaving["at"] = leaving["since"] + leaving["seconds"]
        # The macro steps taken, so an expansion every k-th step knows which
        # this is (stage 8, M3-5).
        leaving["steps"] = int(was.get("steps", 0)) + 1
    # ONE stated change keyed to model time (stage 9, M3, piece 4): from here every reader of this call's options
    # sees the set in force, and the other set is checked at every call too (below, beside films_for).
    options, said, in_force, other_set = sink_in_force(options, request, transient)
    notes.extend(said)
    # Node B (stage 9b, R-127): its draw and loss are the set in force, stepping with the connection's change; T_B at
    # the step's start is the carried state's, or the stated start at the first call.
    node_which = node_set = t_b0 = None
    if node_b is not None:
        node_which = "after" if in_force is not None and in_force[0] == "after" else "before"
        node_set = node_b[node_which]
        t_b0 = finite((was.get("node_b") or {}).get("T_K", node_b["T_start_K"]))
    deficits = {}          # each mesh made here: its fingerprint and deficit
    output = ""            # the last solver's own banner, for the record
    solved_by = None       # what answered, where it was not CalculiX
    regions = []
    for _quantity, region in wanted:
        if region not in regions:
            regions.append(region)
    # Bodies that share a stated interface are one problem: meshed as one
    # conformal mesh and solved as one system, each answering on its own part.
    together = {}
    apart = _apart(regions, request["geometry"])
    if apart:
        raise ValueError(apart)
    interfaces = request["geometry"].get("interfaces") or []
    for group in _groups(regions, volumes, request["geometry"]):
        if transient:
            raise ValueError(f"{', '.join(sorted(group))} touch and are solved together; a transient is solved one "
                             f"body at a time here (stage 8, M3-3)")
        asked = sorted(b for q, b in wanted if q == "displacement_vector" and b in group)
        if asked:
            raise ValueError(
                f"displacement_vector for {', '.join(asked)}: a free thermal "
                f"expansion is solved one body at a time here, and "
                f"{', '.join(sorted(group))} are solved together (stage 8, M1)")
        solved = _solve_together(group, request, options, folder, volumes,
                                 wanted)
        output = solved.pop("output") or output
        solved_by = solved.pop("solved_by") or solved_by
        notes.extend(solved.pop("notes"))
        records.update(solved.pop("records"))
        deficits.update(solved.pop("deficits"))
        for quantity, per_body in solved.pop("values").items():
            values.setdefault(quantity, {}).update(per_body)
        for quantity, per_body in solved.pop("mesh_fields").items():
            mesh_fields.setdefault(quantity, {}).update(per_body)
        for quantity, per_body in solved.pop("fields").items():
            fields.setdefault(quantity, {}).update(per_body)
        together.update({body: True for body in group})
    # The bodies one repeat's rule places, each solved alone, are ONE mesh
    # moved to each place (stage 6b, M3c; Gate's C5 and C16): made here once
    # for all of them, so each has the same mesh under its own rigid motion.
    premade = _families(regions, together, request, volumes, interfaces, options)
    for region in regions:
        if region in together:
            continue
        if region not in volumes:
            raise ValueError(
                f"the geometry has no body called {region}; meshfem builds its "
                f"mesh from the geometry, so a body it cannot find is not a "
                f"body it can mesh")
        given = (request.get("meshes") or {}).get(region)
        if given is not None:
            mesh = Mesh.from_dict(given)
            body = g4volmesh.Body.from_mesh(mesh, region)
        else:
            mesh = None
            if region in premade:
                body = premade[region]
            else:
                try:
                    body = g4volmesh.meshed_alone(volumes[region],
                                                  list(volumes.values()),
                                                  interfaces)
                except g4volmesh.MeshError as error:
                    raise ValueError(str(error)) from None
                body.mesh(size=positive(options["mesh_size"]),
                          min_quality=finite(options.get("min_quality", 0.05)))
            notes.extend(body.notes)
            # Judged against its geometry where it is made (stage 6b), and
            # the shortfall answered as a number beside the record.
            made = body.record()
            against = mesh_against_geometry(made, options, region)
            if against:
                notes.append(against)
                records[against_key(region)] = against
            if made.get("deficit") is not None:
                deficits[region] = {"mesh": str(made["mesh"]),
                                    "deficit": float(made["deficit"])}
        # How this mesh stands to the geometry it is a mesh of - its volume,
        # each named face, and where it was made here its elements' quality -
        # under the body's name, so that two engines meshing one body leave
        # two records of one geometry. A mesh the app sent has its quality
        # where it was made, on the mesh's own label.
        sent = (request.get("mesh_records") or {}).get(region)
        if mesh is not None and isinstance(sent, dict) and sent:
            # The app made this mesh and recorded it where the geometry could
            # be measured; that record is the one written, as it was sent.
            records.update({str(what): str(which)
                            for what, which in sent.items()})
        else:
            records.update(body.record_lines())

        held = {}
        for face, setting in _boundary_for(options.get("boundary") or {}, region).items():
            held[face] = _boundary_value(setting, request, region, face)
        if (options.get("film") or options.get("loss")) and not transient:
            raise ValueError(f"{region}: a film or a loss is stated; the steady meshfem path holds faces, and a "
                             f"film is asked of a transient connection here")
        if options.get("draw") and not transient:
            raise ValueError(f"{region}: a draw is stated; the steady meshfem path holds faces, and a draw is "
                             f"asked of a transient connection here")
        if not held and not transient:
            raise ValueError(
                f"{region} has no face held at a temperature. Every surface "
                f"insulated and a source inside is a body that never reaches "
                f"a steady state, so there is nothing for a steady solve to "
                f"answer.")
        # A face it shares with a body that is not solved with it: no heat
        # crosses it here unless it is held or under a stated film or loss,
        # and that is said, not assumed. A primitive's faces are named by its
        # shape, so an interface's name is no face of its mesh: said as that,
        # never as an insulated face its own conditions may cover (stage 8,
        # M3-6: KRUSTY's fuel under its loss on z-/z+ was said insulated).
        exchanging = set(_boundary_for(options.get("film") or {}, region))
        stated_loss = options.get("loss") or {}
        if stated_loss and loss_by_body(stated_loss):
            stated_loss = stated_loss.get(region) or {}
        # One loss or a list of them (stage 9, M3, piece 3); and a stated draw's faces, said apart (piece 2's W-1).
        for one in (stated_loss if isinstance(stated_loss, list) else [stated_loss]):
            exchanging.update(str(face) for face in (one.get("faces") if isinstance(one, dict) else None) or ())
        drawn = set(_boundary_for(options.get("draw") or {}, region))
        for entry in interfaces:
            name = str(entry.get("name"))
            if region in (entry.get("between") or ()) and name not in held:
                other = ", ".join(b for b in entry.get("between") or ()
                                  if b != region)
                if name not in body.face_nodes:
                    notes.append(
                        f"{region}: {name}, the face it shares with {other}, "
                        f"is not a named face of {region}'s mesh - a "
                        f"{getattr(body, 'shape', 'body')} is named by its "
                        f"shape - so nothing is held or exchanged under that "
                        f"name; the conditions stated on its own faces apply "
                        f"where it lies.")
                elif name in exchanging:
                    notes.append(
                        f"{region}: {name}, the face it shares with {other}, "
                        f"exchanges through its stated film or loss - {other} "
                        f"is not solved with it.")
                elif name in drawn:
                    notes.append(
                        f"{region}: {name}, the face it shares with {other}, "
                        f"carries its stated draw - {other} is not solved "
                        f"with it.")
                else:
                    notes.append(
                        f"{region}: {name}, the face it shares with "
                        f"{other}, is insulated in this solve - {other} is not "
                        f"solved with it and nothing is held there. Hold it, or "
                        f"solve both.")
        # Heat is what the model already computed for this body, spread over
        # the mesh's own volume rather than the geometry's - they differ by
        # the faceting of a curved surface, and using the wrong one would put
        # in more power than the elements can carry out.
        power = 0.0
        source = request.get("inputs", {}).get("heat_source")
        if isinstance(source, dict):
            power = finite(source.get(region, 0.0))
        elif source is not None:
            power = finite(source)
        if decay is not None and finite(request["t0"]) >= decay["from_t"] - 1e-9 * max(1.0, abs(decay["from_t"])):
            # stage 9b P-I (R-371): from from_t the heat is f_dep x P + D, P the power handed at the step's start
            if ((request.get("mesh_fields") or {}).get("heat_source") or {}).get(region) is not None:
                raise ValueError(f"{region}: decay_heat scales the handed power, and a heat_source field arrived "
                                 f"on the mesh: state one")
            power, decay_records[region], leaving["decay_heat"], said_dh = decay_heat_step(
                decay, was.get("decay_heat"), power, finite(request["t0"]), finite(request["t1"]))
            notes.extend(said_dh)
        meshed = math.fsum(g4volmesh._tetra_volume(
            [body.nodes[n] for n in connectivity[:4]])
            for _i, connectivity in body.elements)
        if meshed <= 0:
            raise ValueError("the mesh encloses no volume")

        loads = None
        stated_shape = options.get("heat_shape")
        # "live" (stage 9, M1-2e): the heat_source field an engine hands on this
        # mesh is the power's SHAPE - its node values normalised, times the
        # scalar power (the kinetics') - and its own watts are not used.
        live = stated_shape == "live"
        if isinstance(stated_shape, str) and not live:
            raise ValueError(f"{region}: heat_shape is a stated file {{\"path\": ..., \"sha256\": ...}} or \"live\" "
                             f"(an engine's field on this mesh, as the power's shape), not {stated_shape!r}")
        arrived = ((request.get("mesh_fields") or {}).get("heat_source")
                   or {}).get(region)
        if live and arrived is None:
            # Never spread uniformly in its place (F3 under "live"; Gate's ruling).
            raise ValueError(f"{region}: the live shape did not arrive - no heat_source field on this mesh was handed "
                             f"this step - so the step stops here rather than spread the power uniformly")
        if arrived is not None:
            heat = MeshField.from_dict(arrived)
            trouble = heat.problems(f"heat_source on {region}")
            if trouble:
                raise ValueError("; ".join(trouble))
            if mesh is None or not heat.mesh.same(mesh):
                raise ValueError(
                    f"heat_source for {region} arrived on a mesh this solve "
                    f"was not given. Values are carried onto an engine's own "
                    f"mesh before they are sent, and ones that were not are "
                    f"refused rather than placed on nodes they do not describe.")
            if (heat.kind, heat.location, heat.components) != ("total", "point", 1):
                raise ValueError(
                    f"heat_source for {region} has to be watts at each node - "
                    f"a total, at points, of one component - not a {heat.kind} "
                    f"at {heat.location}s of {heat.components}")
            # Not `carried`: in a transient call that name holds the carried
            # temperatures (stage 8, M3-6's F7).
            field_total = math.fsum(heat.values)
            if live:
                fractions = normalised_shape(heat.values)
                loads = {index + 1: fraction * power for index, fraction in enumerate(fractions)}
                notes.append(f"{region}: the heat shaped live by the heat_source field handed this step ("
                             f"{field_total:.9g} W of its own, not used), {len(fractions)} fractions on the mesh "
                             f"{heat.mesh.fingerprint()}, times {power:.9g} W")
            elif power and abs(field_total - power) > 1e-6 * max(abs(field_total), abs(power)):
                raise ValueError(
                    f"heat_source for {region}: the mesh field carries "
                    f"{field_total:.9g} W and the number beside it says "
                    f"{power:.9g} W. They are one answer at two ranks, so one "
                    f"of them is wrong.")
            if not live:
                loads = {index + 1: watts for index, watts in enumerate(heat.values)}
        if stated_shape and not live:
            # The power's shape, made once and stated (stage 8, M3-6): each node
            # carries its fraction of the scalar heat_source, on the mesh the
            # shape was made on and no other.
            if loads is not None:
                raise ValueError(f"{region}: a heat_shape and a heat_source mesh field both shape the heat; "
                                 f"state one")
            fractions, made_on = _stated_shape(stated_shape)
            shaped = mesh if mesh is not None else body.to_mesh()
            fingerprint = shaped.fingerprint()
            if [int(v) for v in made_on] != [int(fingerprint[i:i + 8], 16) for i in range(0, 24, 8)]:
                raise ValueError(
                    f"{region}: the heat_shape was made on a mesh with fingerprint "
                    f"{''.join(f'{int(v):08x}' for v in made_on)}, and this call's mesh is {fingerprint}: "
                    f"its fractions would land on other nodes, so it is refused")
            order = sorted(body.nodes)
            if len(fractions) != len(order):
                raise ValueError(f"{region}: the heat_shape has {len(fractions)} fractions for {len(order)} nodes")
            loads = {node: fraction * power for node, fraction in zip(order, fractions)}
            notes.append(f"{region}: the heat shaped by {stated_shape['path']}, sha256 {str(stated_shape['sha256']).lower()}, "
                         f"{len(fractions)} fractions on the mesh {fingerprint}")

        backend = str(options.get("backend", "calculix")).lower()
        if backend not in ("calculix", "g4fem"):
            raise ValueError(f"meshfem's backend is calculix or g4fem, not "
                             f"{backend!r}")
        # One contract at an edge two held faces share, checked here on the
        # mesh's own nodes and before either backend runs - with the values as
        # they stand now, since a held value may be a quantity the model is
        # producing. Both backends then apply the same node values.
        precedence = _precedence_for(options, region)
        try:
            g4volmesh.resolve_held(body.face_nodes, held, precedence,
                                   label=region)
        except g4volmesh.MeshError as error:
            raise ValueError(str(error)) from None
        held_nodes = set()
        for face in held:
            held_nodes.update(body.face_nodes[face])
        balanced = True
        if transient:
            order = sorted(body.nodes)
            start = carried.get(region)
            # The carried temperatures are this mesh's, node for node, or they
            # would land on other nodes: stamped with the mesh's fingerprint
            # when written, and a re-made mesh that is not the same refused by
            # name (stage 8, M3-5; M3-3 checked only the count).
            fingerprint = (mesh if mesh is not None else body.to_mesh()).fingerprint()
            # A carried state is numbers - the engine door checks it as it
            # checks coefficients (Response.validate) - so the 24-hex
            # fingerprint is carried as three 32-bit integers (M3-5's F4).
            stamp = [int(fingerprint[i:i + 8], 16) for i in range(0, 24, 8)]
            carried_stamp = (was.get("fingerprints") or {}).get(region)
            if start is not None and [int(v) for v in (carried_stamp or [])] != stamp:
                written = ("".join(f"{int(v):08x}" for v in carried_stamp)
                           if carried_stamp else None)
                raise ValueError(
                    f"{region}: the carried temperatures were written on a mesh with "
                    f"fingerprint {written}, and this call's mesh is {fingerprint}: they "
                    f"would land on other nodes, so the step is refused")
            leaving.setdefault("fingerprints", {})[region] = stamp
            if start is None:
                first = region_value(request, "temperature", region)
                start = {node: first for node in order}
            else:
                if len(start) != len(order):
                    raise ValueError(
                        f"{region}: the carried temperatures are {len(start)} values and this mesh has "
                        f"{len(order)} nodes; the body was meshed differently from the last call")
                start = dict(zip(order, (finite(v) for v in start)))
            # The request's density is g/cm3, as every body's is (the mixture's
            # effective_density; OpenMC sets it so); rho c is in kg/m3 x J/kg/K
            # (stage 8, M3-6's F8: read unconverted, a compiled study's capacity
            # was 1000 x too small).
            rho = 1000.0 * region_value(request, "density", region)
            conductivity = _stated_for(options, "conductivity", region)
            # a2 (stage 9, M3): a stated capacity in place of the specific heat; a coupled capacity beside it.
            body_capacity, coupled = stated_capacities(options)
            specific_heat = None if body_capacity is not None else _stated_for(options, "specific_heat", region)
            import g4fem
            # The films on this mesh's own faces - stated, or stated by their
            # loss (stage 8, M3-4) - with what was said about them.
            faces_of = g4fem.Solid(mesh if mesh is not None else body.to_mesh(), label=region)
            # The step's start temperatures in the mesh's node order (fem_transient's tags), for a loss stated by its
            # law (stage 9, M5 P-8): its faces' h lagged one step.
            at_start = [start[node] for node in order]
            film, said = films_for(options, region, faces_of, start=at_start)
            notes.extend(said)
            # A stated DRAW (stage 9, M3, piece 2): watts taken out through named faces, as a stated flux.
            drawn, said = draws_for(options, region, faces_of)
            notes.extend(said)
            other_drawn = {}
            if other_set is not None:
                # The set not in force is held to the same refusals at every call, so a mis-stated after-set stops
                # the first call and not the switch's (stage 9, M3, piece 4).
                films_for(other_set, region, faces_of, start=at_start)
                other_drawn = draws_for(other_set, region, faces_of)[0]
            if drawn and backend != "g4fem":
                raise ValueError(f"{region}: a draw is stated; it is g4fem's stated flux, and CalculiX's transient "
                                 f"cross-check takes none - state backend g4fem")
            node_film = {}
            if node_b is not None:
                # Node B's film on its faces (stage 9b, R-127), with T_B as its outside, one film with a stated one.
                node_film, said = node_b_film(node_b, node_set, region, faces_of, film, t_b0, (drawn, other_drawn),
                                              step)
                notes.append(said)
            if backend == "g4fem":
                ledger, node_ledger = {}, {}
                field, crossing, on_held, stored, solved_by = fem_transient(
                    body, mesh if mesh is not None else body.to_mesh(), held, loads, power / meshed,
                    conductivity, rho, specific_heat, start, step, film, region, precedence=precedence,
                    flux=drawn, capacity_J_per_K=body_capacity, coupled=coupled, ledger=ledger,
                    node_film=node_film, node_ledger=node_ledger)
                put_in = math.fsum(loads.values()) if loads is not None else power
                coupled_rate = ledger.get("rate_W")
                # What the body stored over the step leaves the account as a
                # flow out, so a step that only heats a body balances; a
                # coupled capacity's share as a flow of its own (a2).
                flows = list(crossing.values()) + [-stored] + ([] if coupled_rate is None else [-coupled_rate])
                taken_out = -math.fsum(crossing.values()) + on_held
                # The ledger handed as numbers (stage 8, M3-6): what the step
                # stored, on average over it, and what left through its faces.
                if ("energy_stored", region) in wanted:
                    values.setdefault("energy_stored", {})[region] = stored
                if ("energy_lost", region) in wanted:
                    values.setdefault("energy_lost", {})[region] = taken_out
                if ("energy_stored_coupled", region) in wanted:
                    values.setdefault("energy_stored_coupled", {})[region] = coupled_rate
                notes.append(
                    f"{region}: one backward-Euler step of {step:.6g} s by g4fem, from t = {request['t0']:.6g} s; "
                    f"{stored:.6g} W stored on average over it; what crosses each face "
                    + (", ".join(f"{face} {value:.6g} W" for face, value in sorted(crossing.items())) or "none")
                    + "; the conductivity and specific heat read at the step's start temperature")
                if ledger:
                    # a2's numbers at every call (stage 9, M3; GATE_M3_A2_CODE_WORD), said and kept whole
                    ledger.update(put_in_W=put_in, lost_W=taken_out, stored_W=stored)
                    capacities[region] = ledger
                if "stated_J_per_K" in ledger:
                    notes.append(
                        f"{region}: the body's capacity stated, {ledger['stated_J_per_K']!r} J/K: c_p "
                        f"{ledger['specific_heat_J_per_kg_K']!r} J/kg/K over sum(rho x measure) "
                        f"{ledger['mass_kg']!r} kg; the lumped capacity sum(rho c_p measure) "
                        f"{ledger['lumped_J_per_K']!r} J/K against {ledger['stated_J_per_K']!r} J/K, relative "
                        f"{ledger['agreement']:.3g} (within {CAPACITY_AGREEMENT:g})")
                if coupled_rate is not None:
                    notes.append(
                        f"{region}: {ledger['coupled_J_per_K']!r} J/K coupled at the body's capacity-weighted mean, "
                        f"no lag (a2's F-i): the mean {ledger['mean_before_K']!r} -> {ledger['mean_after_K']!r} K; "
                        f"{coupled_rate:.6g} W stored by it on average over the step, apart from the body's "
                        f"{stored:.6g} W (energy_stored_coupled)")
                if node_b is not None:
                    # Node B's own step (stage 9b, R-127): what left the fuel to it, less its draw and its loss.
                    record = node_b_step(node_b, node_which, t_b0, node_ledger["into_W"], step, was.get("node_b"))
                    leaving["node_b"] = record.pop("carried")
                    node_records[region] = record
                    for quantity, number in (("energy_stored_node_b", record["stored_W"]),
                                             ("energy_into_node_b", record["into_W"]),
                                             ("temperature_node_b", record["T_after_K"])):
                        if (quantity, region) in wanted:
                            values.setdefault(quantity, {})[region] = number
                    notes.append(
                        f"{region}: node B, {record['J_per_K']!r} J/K: {record['into_W']:.9g} W in from the fuel "
                        f"through its faces, {record['draw_W']!r} W drawn, {record['loss_W']:.9g} W lost (the "
                        f"{record['set']}-set); T_B {record['T_before_K']!r} -> {record['T_after_K']!r} K, "
                        f"{record['stored_W']:.9g} W stored by it (energy_stored_node_b)")
            else:
                # CalculiX's own transient, the cross-check of g4fem's step
                # (stage 8, M3-3): one DIRECT increment over the step, the same
                # start, constant properties - it answers the temperature.
                if isinstance(conductivity, (list, tuple)) or isinstance(specific_heat, (list, tuple)):
                    raise ValueError(f"{region}: CalculiX's transient cross-check is run with constant properties; "
                                     f"state conductivity and specific_heat as numbers for it")
                if ("energy_balance", region) in wanted:
                    raise ValueError(f"{region}: CalculiX's transient cross-check answers the temperature; its "
                                     f"energy balance is g4fem's to give")
                deck = body.heat_deck(
                    conductivity=positive(conductivity), boundary=held,
                    source=0.0 if loads is not None else power / meshed,
                    loads=loads, precedence=precedence, film=film or None,
                    transient={"dt": step, "density": rho, "specific_heat": positive(specific_heat),
                               "start": start})
                (folder / "job.inp").write_text(deck, encoding="utf-8")
                output = run_command([options.get("executable", "ccx"), "-i", "job"],
                                     folder, options.get("solver_timeout", 540))
                if "*ERROR" in output.upper():
                    raise ValueError("CalculiX reported *ERROR; see solver.log")
                field = g4volmesh.read_field((folder / "job.dat").read_text(), body.nodes)
                solved_by = None
                balanced = False
            leaving["regions"][region] = [field[node] for node in order]
        elif backend == "g4fem":
            # The app's own finite-element backend, on the same tetrahedra.
            field, crossing, on_held, solved_by = fem_conduction(
                body, mesh if mesh is not None else body.to_mesh(), held,
                loads, power / meshed, _conductivity_for(options, region),
                region, precedence=precedence)
            put_in = (math.fsum(loads.values()) if loads is not None
                      else power)
            # What left through the held faces is their reaction, and the heat
            # placed on a held node leaves without being conducted. Known per
            # held face here.
            taken_out = -math.fsum(crossing.values()) + on_held
            flows = list(crossing.values())
            notes.append(
                f"{region}: solved in process by g4fem; what crosses each held "
                f"face " + ", ".join(f"{face} {value:.6g} W"
                                     for face, value in sorted(crossing.items()))
                + ". The balance below is an identity for this solve - the "
                  "operator's rows sum to zero - rather than a measure of a "
                  "solver's residual, which is what CalculiX's reactions give")
        else:
            deck = body.heat_deck(
                conductivity=_conductivity_for(options, region),
                boundary=held,
                source=0.0 if loads is not None else power / meshed,
                initial=region_value(request, "temperature", region),
                loads=loads, reactions=True, precedence=precedence)
            (folder / "job.inp").write_text(deck, encoding="utf-8")
            output = run_command([options.get("executable", "ccx"), "-i", "job"],
                                 folder, options.get("solver_timeout", 540))
            if "*ERROR" in output.upper():
                raise ValueError("CalculiX reported *ERROR; see solver.log")
            dat = (folder / "job.dat").read_text()
            field = g4volmesh.read_field(dat, body.nodes)
            solved_by = None

            # The balance, off CalculiX's own reactions.
            reactions = g4volmesh.read_reactions(dat)
            missing = held_nodes - set(reactions)
            if missing:
                raise ValueError(
                    f"CalculiX reported no reaction for {len(missing)} of the "
                    f"{len(held_nodes)} held nodes of {region}; a balance over "
                    f"part of a boundary is not a balance")
            if loads is not None:
                put_in = math.fsum(loads.values())
                on_held = math.fsum(w for node, w in loads.items()
                                    if node in held_nodes)
            else:
                # A uniform source on a linear tetrahedron puts a quarter of
                # the element's heat on each corner, which is the load a held
                # corner takes straight out.
                density = power / meshed
                put_in = density * meshed
                shares = []
                for _i, connectivity in body.elements:
                    corners = connectivity[:4]
                    part = density * g4volmesh._tetra_volume(
                        [body.nodes[n] for n in corners]) / 4.0
                    shares.extend(part for n in corners if n in held_nodes)
                on_held = math.fsum(shares)
            taken_out = -math.fsum(reactions[n] for n in held_nodes) + on_held
            # CalculiX's reactions come per held node, and are counted so.
            flows = [reactions[n] for n in sorted(held_nodes)]
        if balanced:
            balance, _scale = energy_balance(put_in, flows, on_held)
            if ("energy_balance", region) in wanted:
                values.setdefault("energy_balance", {})[region] = balance
            # A transient step's heat leaves through its stated films (and any
            # held face), not by reactions alone (review 37, AK6).
            through = (("its stated films" + (" and held faces" if held else "")
                        + ", by g4fem's step") if transient else
                       "the held faces by " + ("g4fem's reactions" if backend == "g4fem"
                                              else "CalculiX's own reactions"))
            notes.append(
                f"{region}: {put_in:.9g} W put in, {taken_out:.9g} W out through "
                + through + f"; balance {balance:.3g}")

        if ("temperature", region) in wanted:
            # The field that was solved, on the mesh it was solved on - the
            # one the app sent, or the one meshed here - with points in node
            # order either way. The number beside it is not made here: the app
            # takes it from the field, its mean by volume (stage 4).
            solved_on = mesh if mesh is not None else body.to_mesh()
            mesh_fields.setdefault("temperature", {})[region] = MeshField(
                solved_on, [field[node] for node in sorted(body.nodes)],
                "local", "point", body=region).to_dict()
            # The same field binned along one direction, for a reader that
            # takes cells along a line. Both weigh each tetrahedron's corners
            # by its volume, so the profile averages to the field's number,
            # which the response is held to.
            profile = g4volmesh.to_field(
                body, field, axis=str(options.get("axis", "r")),
                cells=whole_setting("cells", options.get("cells", 8)))
            fields.setdefault("temperature", {})[region] = profile.to_dict()
        expand_now = (expanding is not None and region in expanding["follow"]
                      and expands_at(leaving["steps"], expanding["every"]))
        if ("displacement_vector", region) in wanted or expand_now:
            # The free thermal expansion of this body under the temperature just
            # solved, on the same mesh (stage 8, M1a; Gate's ruling 3) - for a
            # transient, the stepped field on the very body the step used
            # (stage 8, M3-5): one mesh for the heat and its expansion.
            constants = _mechanics_for(options, region)
            zero = expansion_zero_for(options, region, constants[0])
            try:
                deck = body.mechanical_deck(field, *constants, zero=zero)
            except g4volmesh.MeshError as error:
                raise ValueError(str(error)) from None
            mech = folder / "mech"
            mech.mkdir(exist_ok=True)
            (mech / "job.inp").write_text(deck, encoding="utf-8")
            said = run_command([options.get("executable", "ccx"), "-i", "job"],
                               mech, options.get("solver_timeout", 540))
            if "*ERROR" in said.upper():
                raise ValueError("CalculiX reported *ERROR in the thermal "
                                 "expansion; see mech/solver.log")
            disp = read_frd((mech / "job.frd").read_text()).get("DISP")
            if not disp:
                raise ValueError(f"CalculiX wrote no displacement for {region}")
            order = sorted(body.nodes)
            missing = [n for n in order if n not in disp]
            if missing:
                raise ValueError(f"CalculiX wrote no displacement at {len(missing)} "
                                 f"nodes of {region}")
            solved_on = mesh if mesh is not None else body.to_mesh()
            moved = MeshField(solved_on,
                              [v for n in order
                               for v in _ccx_values("displacement_vector", disp[n],
                                                    f"displacement at node {n}")],
                              "local", "point", 3, body=region)
            trouble = moved.problems(f"displacement_vector in {region}")
            if trouble:
                raise ValueError("; ".join(trouble))
            if ("displacement_vector", region) in wanted:
                mesh_fields.setdefault("displacement_vector", {})[region] = moved.to_dict()
            if expand_now:
                handed, said = followed_coefficients(volumes[region], moved)
                followed.update(handed["followed_dimensions"])
                notes.extend(said)
                notes.append(f"{region}: expanded at macro step {leaving['steps']}, every "
                             f"{expanding['every']}; the dimensions hold until the next")
            a, b, c = body.rigid_holds()
            if isinstance(constants[0], tuple):     # M5 P-9 (R-23, R-25): mean coefficients from ZERO
                alpha_said = (f"alpha a table of {len(constants[0])} mean coefficients from ZERO "
                              f"{constants[3] if zero is None else zero:.6g} K ({constants[0][0][0]:.6g}-"
                              f"{constants[0][-1][0]:.6g} K)")
            else:
                alpha_said = f"alpha {constants[0]:.6g}/K"
            notes.append(
                f"{region}: free thermal expansion, {alpha_said} "
                f"from {constants[3]:.6g} K, held against rigid motion only at "
                f"nodes {a} (x y z), {b} (x y) and {c} (y)")
        # The profile is a summary for the coupling to carry. The nodal field
        # is what was actually solved, and it is kept beside the deck rather
        # than thrown away with the folder - a peak between two cells of the
        # profile is a peak the profile cannot report.
        mesh_file = g4volmesh.write_vtk(
            body, field, folder / f"{region}_temperature.vtk", name="temperature")
        # The field's extremes by g4meshfield.extreme, the one reader of where
        # a field is highest (stage 8, M3-3; 7b's fold). On a tie it names the
        # first node by mesh order and how many hold the value, where
        # g4volmesh.extremes named the highest tag for the maximum and the
        # lowest for the minimum.
        nodal = MeshField(mesh if mesh is not None else body.to_mesh(),
                          [field[node] for node in sorted(body.nodes)],
                          "local", "point", body=region)
        lowest, highest = g4meshfield.extreme(nodal, "min"), g4meshfield.extreme(nodal, "max")
        worst = ("" if body.quality is None
                 else f", worst element {body.quality:.3f}")
        notes.append(
            f"{region}: {len(body.nodes)} nodes, {len(body.elements)} "
            f"elements{worst}, mesh volume {meshed:.6g} m3 against the "
            f"geometry's {body.volume_m3:.6g}; faces "
            + ", ".join(sorted(body.faces()))
            + ("; the mesh the app carried heat onto" if mesh is not None else ""))
        notes.append(
            f"{region}: nodal temperature {lowest.value:.2f} K to "
            f"{highest.value:.2f} K, the peak at "
            f"({highest.at[0]:.4g}, {highest.at[1]:.4g}, "
            f"{highest.at[2]:.4g}) m"
            + (f", held at {highest.ties} nodes" if highest.ties > 1 else "")
            + f"; the whole field and its mesh are in {mesh_file.name}")
    provenance = {"solver": version_in(
                      output, r"CalculiX Version [\d.]+",
                      fallback="CalculiX, version not reported"),
                  "mesher": f"gmsh {g4volmesh.gmsh_version()}",
                  "elements": "linear tetrahedra"}
    if solved_by is not None:
        provenance.update(solved_by)
    provenance.update(records)
    if in_force is not None:
        # Which set was in force, for a reader to print step by step (stage 9, M3, piece 4).
        provenance["sink_in_force"] = f"{in_force[0]} (the stated change at t = {in_force[1]:.9g} s)"
    if capacities:
        # a2's numbers by body, every digit, for a reader (stage 9, M3; GATE_M3_A2_CODE_WORD): one json string, as a
        # provenance is strings.
        provenance["capacity_stated"] = json.dumps(capacities, sort_keys=True)
    if node_records:
        # node B's numbers by body, every digit, for a reader (stage 9b, R-127): one json string.
        provenance["node_b"] = json.dumps(node_records, sort_keys=True)
    if decay_records:
        # the decay heat's numbers by body, every digit, for a reader (stage 9b P-I, R-371 C-3 (a)): one json string.
        provenance["decay_heat"] = json.dumps(decay_records, sort_keys=True)
    answer = {"values": values,
              "provenance": provenance,
              "log": [f"{provenance['solver']} on a mesh built from the app "
                      f"geometry; temperature in K at every node, and nothing "
                      f"reduced here"] + notes}
    if fields:
        answer["fields"] = fields
    if mesh_fields:
        answer["mesh_fields"] = mesh_fields
    if deficits:
        answer["mesh_deficits"] = deficits
    if leaving is not None:
        answer["state"] = leaving
    if followed:
        answer["coefficients"] = {"followed_dimensions": followed}
    return answer


def _families(regions, together, request, volumes, interfaces, options):
    """{region: its Body, meshed} for every body among `regions` that a
    repeat's rule places and that is solved alone here, from a mesh made here:
    one `g4volmesh.meshed_family` for each description - one gmsh mesh, moved
    to each instance's place. A body solved with a neighbour is meshed with it;
    one the app sent a mesh for is solved on that mesh."""
    import g4volmesh
    table = g4placement.instance_table(request["geometry"])
    families = {}
    for region in regions:
        if (region in together or region not in table
                or (request.get("meshes") or {}).get(region) is not None):
            continue
        description = table[region][0]
        families.setdefault(id(description), (description, []))[1].append(region)
    premade = {}
    for description, members in families.values():
        try:
            made = g4volmesh.meshed_family(
                [volumes[region] for region in members], list(volumes.values()),
                interfaces, size=positive(options["mesh_size"]),
                min_quality=finite(options.get("min_quality", 0.05)),
                by_name=volumes, label=description.get("name"))
        except g4volmesh.MeshError as error:
            raise ValueError(str(error)) from None
        premade.update(zip(members, made))
    return premade


def _apart(regions, geometry):
    """
    Why two of `regions` cannot be answered by one solve, or "".

    An interface stated as not conformal says its two bodies are meshed apart.
    Heat crosses such a face only by an exchange between two solves, which is
    stage 7b's; solved as one conformal mesh the statement would be ignored,
    and solved apart with nothing crossing the face would be insulated without
    anybody having said so. Refused, when the study compiles and again by the
    solve (stage 6, third review, K3).
    """
    for entry in (geometry or {}).get("interfaces") or []:
        pair = [body for body in entry.get("between") or [] if body in regions]
        if len(pair) == 2 and entry.get("conformal") is False:
            return (f"{entry.get('name')}: the face {pair[0]} and {pair[1]} "
                    f"share is stated as not conformal, so the two are meshed "
                    f"apart, and heat crosses it only by an exchange between "
                    f"two solves, which this build does not run. State it "
                    f"conformal to solve them as one system, or solve one of "
                    f"them and hold that face.")
    return ""


def _groups(regions, volumes, geometry):
    """The bodies among `regions` to solve as one: joined by stated interfaces."""
    joined = {}
    for entry in geometry.get("interfaces") or []:
        if entry.get("conformal") is False:
            continue                    # meshed apart: `_apart` has refused it
        pair = [body for body in entry.get("between") or [] if body in regions]
        if len(pair) == 2 and all(
                (volumes.get(body) or {}).get("shape") == "cad" for body in pair):
            first, second = (joined.get(body, {body}) for body in pair)
            merged = first | second
            for body in merged:
                joined[body] = merged
    seen, groups = set(), []
    for region in regions:
        group = joined.get(region)
        if group and region not in seen:
            seen |= group
            groups.append([body for body in regions if body in group])
    return groups


# What a transient meshfem connection states to expand its body every k-th
# step (stage 8, M3-5): the following, the cadence, the expansion's own
# constants and the program that solves it.
EXPANSION_KEYS = ("follow", "expand_every", "expansion_reference", "expansion",
                  "youngs_modulus", "poisson_ratio", "executable")


def expands_at(steps, every):
    """Whether macro step `steps` (1 the first) expands, every `every` steps:
    the FIRST step and every k-th after it, so the first exchange always hands
    the followed dimensions (stage 8, M3-5; Gate's F3)."""
    return (int(steps) - 1) % int(every) == 0


def normalised_shape(values):
    """A power's shape as fractions of 1 (stage 8, M3-6): each value over the
    exactly rounded sum of all of them, so the fractions sum to 1 within the
    roundings of the quotients. Every value at least 0, and the sum above 0."""
    values = [finite(v) for v in values]
    if any(v < 0 for v in values):
        raise ValueError("a power's shape has no negative parts")
    total = math.fsum(values)
    if not total > 0:
        raise ValueError("a power's shape sums to nothing")
    return [v / total for v in values]


def _stated_shape(stated):
    """(fractions, the fingerprint of the mesh they were made on) of a stated
    heat_shape {"path", "sha256"}: the file's hash checked, its fractions
    summing to 1 within 1e-12 (normalised_shape's roundings, far inside), or
    refused by name (stage 8, M3-6)."""
    import hashlib
    import json
    from pathlib import Path
    if not isinstance(stated, dict) or not stated.get("path") or not stated.get("sha256"):
        raise ValueError("a heat_shape is stated as a path and its sha256, {\"path\": ..., \"sha256\": ...}")
    path = Path(str(stated["path"]))
    if not path.is_absolute():
        path = Path(__file__).resolve().parent / path
    if not path.is_file():
        raise ValueError(f"the heat_shape names {stated['path']}, and there is no such file ({path})")
    data = path.read_bytes()
    found = hashlib.sha256(data).hexdigest()
    if found != str(stated["sha256"]).lower():
        raise ValueError(f"the heat_shape {stated['path']} has sha256 {found}, not the {stated['sha256']} stated")
    shape = json.loads(data.decode("utf-8"))
    fractions = [finite(v) for v in shape["fractions"]]
    negative = [i for i, v in enumerate(fractions) if v < 0.0]
    if negative:
        # A shape puts heat in; a negative fraction would take it out of a
        # node (review 37, AK5).
        raise ValueError(f"the heat_shape {stated['path']} has {len(negative)} negative fraction(s), the "
                         f"first {fractions[negative[0]]!r} at node {negative[0]}; a fraction is zero or more")
    if abs(math.fsum(fractions) - 1.0) > 1e-12:
        raise ValueError(f"the heat_shape's fractions sum to {math.fsum(fractions)!r}, not 1")
    return fractions, list(shape["fingerprint"])


def transient_expansion(options):
    """None where a transient connection asks no expansion (neither follow nor
    expand_every stated); else {"every": k, "reference": K, "follow":
    [bodies]} - with every key of EXPANSION_KEYS stated, or refused naming the
    one that is not (stage 8, M3-5; Gate's ruling of 09:13, condition 2)."""
    if options.get("follow") is None and options.get("expand_every") is None:
        return None
    for key in EXPANSION_KEYS:
        if options.get(key) in (None, "", [], {}):
            raise ValueError(
                f"{key} is not stated: a transient meshfem connection that expands its "
                f"body every k-th step states it, with the rest of what the expansion needs")
    every = options["expand_every"]
    if isinstance(every, bool) or not float(every).is_integer() or int(every) < 1:
        raise ValueError(f"expand_every is a whole number of macro steps, 1 or more, not {every!r}")
    follow = options["follow"]
    follow = [follow] if isinstance(follow, str) else list(follow)
    reference = options["expansion_reference"]
    reference = (dict(reference) if isinstance(reference, dict) else finite(reference))
    return {"every": int(every), "reference": reference, "follow": follow}


def followed_coefficients(volume, field):
    """({"followed_dimensions": {body: {rmax, rmin, half_z}}}, the lines said):
    the body's dimensions followed from its displacement field, as NUMBERS in
    g4follow.FOLLOWED_UNIT - an engine's coefficients are numbers (Gate's
    ruling F1) - and the follow record (each face's mean, extremes and fit
    residual) and the unit in the lines, never in the coefficient (stage 8,
    M3-5)."""
    import g4follow
    moved, record = g4follow.follow(volume, field)
    unit = volume.get("unit", "cm")
    scale = g4follow.UNIT_M[unit] / g4follow.UNIT_M[g4follow.FOLLOWED_UNIT]
    keys = [key for key in ("rmax", "rmin", "half_z", "half_x", "half_y") if key in record]
    dims = {key: float(moved["params"][key]) * scale for key in keys}
    name = volume.get("name")
    said = [f"{name}: followed dimensions, in {g4follow.FOLLOWED_UNIT}: "
            + ", ".join(f"{key} {value:.9g}" for key, value in dims.items())]
    for key in keys:
        entry = record[key]
        said.append(f"{name}: {key} from {'/'.join(entry['faces'])} over {sum(entry['nodes'])} nodes: change "
                    f"{entry['change_m']:.6g} m, extremes {entry['extremes_m']}"
                    + (f", fit residual {entry['fit_residual_m']}" if "fit_residual_m" in entry else ""))
    said.append(f"{name}: {record['centre']}")
    return {"followed_dimensions": {name: dims}}, said


def _mechanics_for(options, region):
    """The four constants of a free thermal expansion for one body - stated on
    the connection, one for all or a map by body, as the conductivity is
    (stage 8, M1a); a body asked for one without them is refused by name."""
    out = []
    for key in ("expansion", "youngs_modulus", "poisson_ratio",
                "expansion_reference"):
        stated = options.get(key)
        if isinstance(stated, dict):
            stated = stated.get(region)
        if stated is None:
            raise ValueError(
                f"displacement_vector for {region} is a free thermal expansion, "
                f"and the connection states no {key} for it: state expansion, "
                f"youngs_modulus, poisson_ratio and expansion_reference")
        if key == "expansion" and isinstance(stated, (list, tuple)):
            out.append(expansion_table(stated))
        else:
            out.append(finite(stated))
    return tuple(out)


def expansion_table(stated):
    """M5 P-9 (R-23): an expansion stated as a table of [K, mean coefficient /K] pairs - CalculiX's total coefficients
    from *EXPANSION's ZERO - rising in K, at least two, every number finite and every K above 0, as a tuple of pairs;
    anything else refused by name."""
    try:
        pairs = tuple((finite(k), finite(v)) for k, v in stated)
    except (TypeError, ValueError):
        raise ValueError(f"expansion is stated as one number or as a table of [K, mean coefficient] pairs; "
                         f"{stated!r} is neither") from None
    if len(pairs) < 2 or any(b[0] <= a[0] for a, b in zip(pairs, pairs[1:])) or not pairs[0][0] > 0:
        raise ValueError("expansion is stated as a table of [K, mean coefficient] pairs in rising temperature, at "
                         "least two, every K above 0")
    return pairs


def expansion_zero_for(options, region, expansion):
    """M5 P-9 (R-25): the ZERO of an expansion TABLE - the temperature its mean coefficients are from (Table 2's RT) -
    stated as "expansion_zero" beside the table, one for all or a map by body; None where not stated, and *EXPANSION's
    ZERO is then expansion_reference, as a single coefficient's always is. Beside a single coefficient: refused."""
    zero = options.get("expansion_zero")
    if isinstance(zero, dict):
        zero = zero.get(region)
    if zero is None:
        return None
    if not isinstance(expansion, tuple):
        raise ValueError(f"expansion_zero is stated for {region} beside a single expansion coefficient; it is the "
                         f"ZERO of a TABLE of mean coefficients and is stated only with one")
    return finite(zero)


def stated_property(stated, kelvin, what):
    """A property stated on a connection at one temperature (stage 8, M3-3): one number, or a table of [K, value]
    pairs in rising temperature, linear between them. Outside the table it is refused by name - extrapolating a measured
    property is a choice the connection did not make."""
    if not isinstance(stated, (list, tuple)):
        return positive(stated)
    pairs = [(float(k), float(v)) for k, v in stated]
    if len(pairs) < 2 or any(b[0] <= a[0] for a, b in zip(pairs, pairs[1:])):
        raise ValueError(f"{what} is stated as a table of [K, value] pairs in rising temperature, at least two")
    kelvin = float(kelvin)
    if not pairs[0][0] <= kelvin <= pairs[-1][0]:
        raise ValueError(f"{what} is stated from {pairs[0][0]:g} to {pairs[-1][0]:g} K, and is asked at "
                         f"{kelvin:.6g} K; state the table over the temperatures the run reaches")
    for (k0, v0), (k1, v1) in zip(pairs, pairs[1:]):
        if k0 <= kelvin <= k1:
            return positive(v0 + (v1 - v0) * (kelvin - k0) / (k1 - k0))
    raise ValueError(f"{what}: no interval holds {kelvin:g} K")


def films_for(options, region, solid, start=None):
    """({face: (h, surroundings)}, what was said) for this body's faces: the films a connection states, and a film
    stated by its LOSS (stage 8, M3-4) - {"watts", "at", "surroundings", "faces"} - whose h is watts over (A (at -
    surroundings)), A the summed area of those faces on THIS mesh (g4fem's own, the ones the step uses), so the film
    carries exactly the watts at a body uniformly at `at` whatever the faceting. A linearised radiative loss, exact at
    `at` by construction. No watts is an insulated body, said.

    A loss stated by its LAW (stage 9, M5 P-8) - {"law": {"A": W/K^4, "B": W/K}, "surroundings", "faces"}, no watts
    and no at - loses G(T) = A (T^4 - Ta^4) + B (T - Ta) from a body uniformly at T. Each face f's h is
    B / S + (A / S) (T_f^2 + Ta^2)(T_f + Ta), S the summed area of the loss's faces on THIS mesh and T_f the
    area-weighted mean of f's nodes in `start` - the step's start temperatures, one per node of `solid` in its order -
    so h is lagged one step, as the conductivity and the specific heat are (fem_transient), and the step stays one
    linear solve. A law needs `start`; A or B negative is refused."""
    import numpy
    films = {str(face): (positive(h), finite(outside)) for face, (h, outside) in
             _boundary_for(options.get("film") or {}, region).items()}
    said = []
    loss = options.get("loss")
    if loss:
        if loss_by_body(loss):
            loss = loss.get(region)
        else:
            one_loss_one_body(options)
    # One loss, or a LIST of this body's losses, each over its own faces and each exact at its own "at" on this
    # mesh's area of ITS faces (stage 9, M3, piece 3; ruling C-1 (ii)). A face is in one loss at most.
    stated_films, lost = set(films), set()
    for loss in (loss if isinstance(loss, list) else [loss] if loss else []):
        if not isinstance(loss, dict):
            raise ValueError(f"{region}: each loss of a list is {{watts, at, surroundings, faces}}, not {loss!r}")
        if "law" in loss:
            said.append(_law_films(loss, region, solid, start, films, stated_films, lost))
            continue
        watts, at, around = finite(loss.get("watts")), finite(loss.get("at")), finite(loss.get("surroundings"))
        faces = [str(face) for face in loss.get("faces") or ()]
        if watts < 0:
            raise ValueError(f"{region}: a loss of {watts:g} watts; a loss is zero or more")
        if not at > around:
            raise ValueError(f"{region}: a loss stated at {at:g} K is not above its surroundings at {around:g} K")
        if not faces:
            raise ValueError(f"{region}: a loss names the faces it leaves through")
        twice = sorted({face for face in faces if faces.count(face) > 1})
        if twice:
            # Its area would count twice and h halve (review 37, AK5).
            raise ValueError(f"{region}: the loss lists {', '.join(twice)} twice; name each face once")
        area = 0.0
        for face in faces:
            if face in stated_films:
                raise ValueError(f"{region}: {face} is under a stated film and a stated loss; one face, one film")
            if face in lost:
                raise ValueError(f"{region}: {face} is in two of the stated losses; one face, one film")
            try:
                nodes, areas, _ = solid.face(face)
            except Exception:
                raise ValueError(f"{region}: the loss names {face}, and this mesh has no such face") from None
            area += float(numpy.sum(areas[nodes]))
        h = watts / (area * (at - around)) if watts else 0.0
        for face in faces:
            films[face] = (h, around)
        lost.update(faces)
        said.append(f"{region}: a film stated by its loss - {watts:g} W at {at:g} K against {around:g} K through "
                    f"{', '.join(faces)}, {area:.9g} m2 on this mesh, so h = {h:.9g} W/m2/K"
                    + (" - no watts, an insulated body" if not watts else
                       "; a linearised radiative loss, exact at the stated temperature by construction"))
    return films, said


def _law_films(loss, region, solid, start, films, stated_films, lost):
    """One loss stated by its LAW (stage 9, M5 P-8; see films_for): each of its faces' (h, surroundings) put into
    `films`, its faces into `lost`; returns what is said. Refusals in words, as a watts loss's."""
    import numpy
    if "watts" in loss or "at" in loss:
        raise ValueError(f"{region}: a loss states its law, or its watts at a temperature - not both")
    law = loss.get("law")
    if not isinstance(law, dict) or law.get("A") is None or law.get("B") is None:
        raise ValueError(f"{region}: a loss's law is {{\"A\": W/K^4, \"B\": W/K}}, not {law!r}")
    a_law, b_law, around = finite(law["A"]), finite(law["B"]), finite(loss.get("surroundings"))
    if a_law < 0 or b_law < 0:
        raise ValueError(f"{region}: a loss's law with A {a_law:g} W/K^4 and B {b_law:g} W/K; each is zero or more")
    if not around > 0:
        raise ValueError(f"{region}: a loss's law against surroundings at {around:g} K; a temperature is above 0 K")
    faces = [str(face) for face in loss.get("faces") or ()]
    if not faces:
        raise ValueError(f"{region}: a loss names the faces it leaves through")
    twice = sorted({face for face in faces if faces.count(face) > 1})
    if twice:
        raise ValueError(f"{region}: the loss lists {', '.join(twice)} twice; name each face once")
    if start is None:
        raise ValueError(f"{region}: a loss stated by its law takes each face's temperature at the step's start, "
                         f"and none was handed")
    start = numpy.asarray(start, dtype=float)
    per_face, area = {}, 0.0
    for face in faces:
        if face in stated_films:
            raise ValueError(f"{region}: {face} is under a stated film and a stated loss; one face, one film")
        if face in lost:
            raise ValueError(f"{region}: {face} is in two of the stated losses; one face, one film")
        try:
            nodes, areas, _ = solid.face(face)
        except Exception:
            raise ValueError(f"{region}: the loss names {face}, and this mesh has no such face") from None
        weights = areas[nodes]
        face_area = float(numpy.sum(weights))
        per_face[face] = (face_area, float(numpy.sum(weights * start[nodes])) / face_area)
        area += face_area
    words = []
    for face in faces:
        t_f = per_face[face][1]
        h = b_law / area + (a_law / area) * (t_f * t_f + around * around) * (t_f + around)
        films[face] = (h, around)
        words.append(f"{face} at {t_f:.9g} K, h = {h:.9g} W/m2/K")
    lost.update(faces)
    return (f"{region}: a loss stated by its law - A {a_law!r} W/K^4, B {b_law!r} W/K against {around:g} K through "
            f"{', '.join(faces)}, {area:.9g} m2 on this mesh; each face's h from its area-weighted mean at the "
            f"step's start, lagged one step: " + "; ".join(words))


def draws_for(options, region, solid):
    """({face: flux per unit area}, what was said) for this body's stated DRAW (stage 9, M3, piece 2; plan P4-3):
    {face: watts}, one map for the one body or a map by body, as a film is (`_boundary_for`). Each face's watts leave
    the body through that face whatever its temperature - a stated power, not a conductance - spread uniformly over
    the face's area on THIS mesh (g4fem's own, the ones the step uses, as a loss's area is). g4fem's flux is what
    ARRIVES through a face, so a draw is the flux -watts / A. A face may carry a draw and a film (a stated loss) both:
    the step takes "F u_out + stated flux" on one face. No draw stated: nothing, and nothing said."""
    import numpy
    stated = options.get("draw")
    if not stated:
        return {}, []
    fluxes, said = {}, []
    for face, watts in _boundary_for(stated, region).items():
        face, watts = str(face), finite(watts)
        if watts < 0:
            raise ValueError(f"{region}: a draw of {watts:g} W through {face}; a draw is zero or more")
        try:
            nodes, areas, _ = solid.face(face)
        except Exception:
            raise ValueError(f"{region}: the draw names {face}, and this mesh has no such face") from None
        area = float(numpy.sum(areas[nodes]))
        fluxes[face] = -watts / area
        said.append(f"{region}: a draw of {watts:g} W out through {face}, {area:.9g} m2 on this mesh, so a stated "
                    f"flux of {-watts / area:.9g} W/m2 whatever the face's temperature")
    return fluxes, said


AFTER_KEYS = ("draw", "loss")


def _after_sets(options):
    """None where a connection states no change; else (t, the connection's own set, the after-set), the sets being the
    connection without its "after". A connection's ONE stated change keyed to model time (stage 9, M3, piece 4; ruling
    Q7 / E-1): "after": {"t": seconds, "draw": ..., "loss": ...}. A key the "after" states takes the place of the
    connection's own, whole - "draw": {} is no draw from t on - and a key it does not state keeps the connection's
    own. Anything else in it is refused, as is an "after" with no t."""
    after = options.get("after")
    if not after:
        return None
    if not isinstance(after, dict) or "t" not in after or set(after) - {"t"} - set(AFTER_KEYS):
        raise ValueError(f"after is one change keyed to model time, {{\"t\": seconds, \"draw\": ..., \"loss\": ...}}: "
                         f"it states t, and nothing but {' and '.join(AFTER_KEYS)}; not {after!r}")
    t = finite(after["t"])
    before = {key: value for key, value in options.items() if key != "after"}
    changed = dict(before, **{key: after[key] for key in AFTER_KEYS if key in after})
    return t, before, changed


def sink_in_force(options, request, transient):
    """(the options in force for this call, what was said, (which, t) or None, the other set or None). The stated
    change's set is in force for a call whose request t0 is at or after its t - a STEP at a call's start, no ramp -
    and the connection's own before it. t0 and t are model seconds on the app's whole clock (after a resume too:
    g4system's run starts at the restart record's t). They are compared with a slack of 1e-9 x max(1, |t|) s, so a
    t0 summed from many steps reaches a t it was meant to reach. A change that falls inside this call's step, t0 < t
    < t1 beyond that slack, is refused: the switch is put on a step's start. A steady connection takes none."""
    sets = _after_sets(options)
    if sets is None:
        return options, [], None, None
    if not transient:
        raise ValueError("after (a change keyed to model time) is stated; it is a transient connection's")
    t, before, changed = sets
    t0, t1 = finite(request["t0"]), finite(request["t1"])
    slack = 1e-9 * max(1.0, abs(t))
    if t0 + slack < t < t1 - slack:
        raise ValueError(f"the stated change at t = {t:.9g} s falls inside this call's step from {t0:.9g} to "
                         f"{t1:.9g} s; put it on a step's start")
    switched = t0 >= t - slack
    stated = ", ".join(key for key in AFTER_KEYS if key in options["after"])
    said = []
    if request.get("state") is None:
        said.append(f"a change keyed to model time is stated: from t = {t:.9g} s the stated {stated} take the place "
                    f"of the connection's own")
    if switched and abs(t0 - t) <= slack:
        said.append(f"the stated change at t = {t:.9g} s starts at this call: the after-set is in force from here")
    said.append(f"in force for this call (t = {t0:.9g} to {t1:.9g} s): the {'after' if switched else 'before'}-set")
    return ((changed if switched else before), said, ("after" if switched else "before", t),
            (before if switched else changed))


def stated_capacities(options):
    """
    (the body's capacity in J/K or None, the coupled capacity in J/K or None) a connection states (stage 9, M3, a2's
    F-i; GATE_M3_A2_CODE_WORD). "fuel_capacity_J_per_K": one number above zero, in place of specific_heat - the worker
    makes the body's one c_p from it at each call, C / sum(rho x measure). "coupled_capacity": {"J_per_K": a number
    above zero, "weight": "capacity"}, a capacity at the body's capacity-weighted mean, drawn by the same weights.
    Either is a transient g4fem step's alone. Absent both: (None, None), and nothing of a2 is entered. A mis-stated key
    is refused by name.
    """
    def number(value, what):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not value > 0:
            raise ValueError(f"{what} is a number of J/K above zero, not {value!r}")
        return float(value)

    body, coupled = options.get("fuel_capacity_J_per_K"), options.get("coupled_capacity")
    if body is None and coupled is None:
        return None, None
    if not options.get("transient") or str(options.get("backend", "calculix")).lower() != "g4fem":
        raise ValueError("fuel_capacity_J_per_K and coupled_capacity are a transient g4fem step's: state transient "
                         "true and backend g4fem")
    if body is not None:
        body = number(body, "fuel_capacity_J_per_K")
        if options.get("specific_heat") is not None:
            raise ValueError("fuel_capacity_J_per_K states the body's capacity and specific_heat states it too: state "
                             "one; with the capacity stated, the specific heat is made from it")
    if coupled is not None:
        if not isinstance(coupled, dict) or sorted(coupled) != ["J_per_K", "weight"]:
            raise ValueError("coupled_capacity is {'J_per_K': <J/K>, 'weight': 'capacity'}, not " + repr(coupled))
        if coupled["weight"] != "capacity":
            raise ValueError("coupled_capacity's weight is 'capacity' (its mean and its draw by capacity; F-i), not "
                             + repr(coupled["weight"]))
        coupled = number(coupled["J_per_K"], "coupled_capacity's J_per_K")
    return body, coupled


DECAY_HEAT_FORMS = {"R4lo": ("points",), "WW": ("A", "exponent", "floor_s"), "none": ()}


def stated_decay_heat(options):
    """
    The decay heat a connection states (stage 9b P-I; plan s9b_think/pi/S9B_PI_PLAN.md a0d75aa1; GATE_S9B_PI_PLAN_RULING
    R-371, R-372), checked, or None. "decay_heat": {"from_t": s, "f_dep": f, "form": "R4lo" | "WW" | "none", "T_op": T,
    and the form's own constants: R4lo "points" [[tau s, fraction], ...]; WW "A", "exponent", "floor_s"; none nothing}.
    From from_t, which is the connection's own change point (its "after" t), the body is heated by f_dep x P + D in
    place of the power P handed at each step's start, D the decay power by superposition over the history (decay_power,
    decay_heat_step). A transient g4fem step's alone, with no live shape; R4hi is refused by name (R-372); a mis-stated
    key is refused by name. Returns the key with its numbers as floats.
    """
    stated = options.get("decay_heat")
    if stated is None:
        return None
    if not options.get("transient") or str(options.get("backend", "calculix")).lower() != "g4fem":
        raise ValueError("decay_heat is a transient g4fem step's: state transient true and backend g4fem")
    if not isinstance(stated, dict):
        raise ValueError(f"decay_heat is {{\"from_t\", \"f_dep\", \"form\", \"T_op\" and the form's constants}}, not "
                         f"{stated!r}")
    form = stated.get("form")
    if form == "R4hi":
        raise ValueError("decay_heat's form R4hi is not carried (GATE_S9B_PI_PLAN_RULING R-372): its 3 % at once "
                         "needs the power of the interval starting at a step's end, which the step does not have")
    if form not in DECAY_HEAT_FORMS:
        raise ValueError(f"decay_heat's form is one of {', '.join(DECAY_HEAT_FORMS)}, not {form!r}")
    keys = {"from_t", "f_dep", "form", "T_op"} | set(DECAY_HEAT_FORMS[form])
    if set(stated) != keys:
        raise ValueError(f"decay_heat of form {form} states {', '.join(sorted(keys))} and nothing else; it states "
                         f"{', '.join(sorted(stated))}")
    if options.get("heat_shape") == "live":
        raise ValueError("decay_heat scales the handed power through a stated shape; a live shape is not one")

    def number(value, what, test, words):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
                or not test(value):
            raise ValueError(f"decay_heat's {what} is a number {words}, not {value!r}")
        return float(value)

    out = {"form": form, "from_t": number(stated["from_t"], "from_t", lambda v: True, "of seconds"),
           "f_dep": number(stated["f_dep"], "f_dep", lambda v: 0.0 < v <= 1.0, "above 0 and at most 1"),
           "T_op": number(stated["T_op"], "T_op", lambda v: v > 0.0, "of seconds above zero")}
    sets = _after_sets(options)
    if sets is None or sets[0] != out["from_t"]:
        raise ValueError(f"decay_heat's from_t {out['from_t']!r} s is the connection's own change point, its after's "
                         f"t ({None if sets is None else sets[0]!r})")
    if form == "R4lo":
        points = stated["points"]
        if not isinstance(points, list) or not points or not all(isinstance(p, list) and len(p) == 2 for p in points):
            raise ValueError(f"decay_heat's points are [[tau s, fraction], ...], not {points!r}")
        out["points"] = [[number(tau, "point's tau", lambda v: v > 0.0, "above zero"),
                          number(f, "point's fraction", lambda v: v >= 0.0, "of zero or more")] for tau, f in points]
        if any(b[0] <= a[0] for a, b in zip(out["points"], out["points"][1:])):
            raise ValueError(f"decay_heat's points rise in tau, each above the last, not {points!r}")
    elif form == "WW":
        out["A"] = number(stated["A"], "A", lambda v: v > 0.0, "above zero")
        out["exponent"] = number(stated["exponent"], "exponent", lambda v: v < 0.0, "below zero")
        out["floor_s"] = number(stated["floor_s"], "floor_s", lambda v: v > 0.0, "of seconds above zero")
    return out


def _r4lo_built(tau, points):
    """R4lo's built fraction after a step up (P-F's b_r4 with lo, s9b_surrogate_6b.py l.625-645): nothing before the step;
    below the first point a straight line in tau from 0; between the points a straight line in log10 tau; the last
    point's fraction at and after it."""
    if tau < 0.0:
        return 0.0
    if tau >= points[-1][0]:
        return points[-1][1]
    if tau < points[0][0]:
        return points[0][1] * tau / points[0][0]
    for (t_a, f_a), (t_b, f_b) in zip(points, points[1:]):
        if t_a <= tau <= t_b:
            return f_a + (f_b - f_a) * (math.log10(tau) - math.log10(t_a)) / (math.log10(t_b) - math.log10(t_a))
    raise ValueError(tau)


def decay_power(decay, intervals, t):
    """D at t by superposition over the history [[s, e, p], ...] (P-F's rules, s9b_surrogate_6b.py l.662-672): R4lo each
    interval with s <= t giving p (b(t - s) - b(t - e)); WW (R-354) each interval ended by t giving p (F(t - e) - F(t - s)),
    F(tau) = A max(tau, floor_s)^exponent; none 0."""
    form = decay["form"]
    if form == "none":
        return 0.0
    if form == "WW":
        a, k, floor = decay["A"], decay["exponent"], decay["floor_s"]

        def big_f(tau):
            return a * max(tau, floor) ** k
        return math.fsum(p * (big_f(t - e) - big_f(t - s)) for s, e, p in intervals if e <= t)
    points = decay["points"]
    return math.fsum(p * (_r4lo_built(t - s, points) - _r4lo_built(t - e, points)) for s, e, p in intervals if s <= t)


def decay_heat_step(decay, carried, power, t0, t1):
    """One call's decay heat from from_t (stage 9b P-I, R-371): the history is the carried one, or at the first call
    (t0 = from_t) ONE interval of T_op before from_t at this call's power (P-F's R-333 (c)); this call's own interval
    [t0, t1] at its handed power is added. D_call is the MEAN of D(t0) and D(t1) (C-1 (a)); the heat f_dep x P +
    D_call. Returns (the heat, the record, the state to carry, what is said)."""
    slack = 1e-9 * max(1.0, abs(decay["from_t"]))
    said = []
    if carried is None:
        if abs(t0 - decay["from_t"]) > slack:
            raise ValueError(f"decay_heat: the call from {t0:.9g} s is past from_t {decay['from_t']:.9g} s and no "
                             f"history was carried to it")
        intervals = [[decay["from_t"] - decay["T_op"], decay["from_t"], power]]
        said.append(f"decay heat from t = {decay['from_t']:.9g} s (stage 9b P-I): form {decay['form']}, f_dep "
                    f"{decay['f_dep']!r}, T_op {decay['T_op']!r} s; the history ONE interval [{intervals[0][0]!r}, "
                    f"{intervals[0][1]!r}] s at this call's {power!r} W, then one per call at its handed power; each "
                    f"call's heat f_dep x P + the mean of D at its start and its end")
    else:
        intervals = [[float(s), float(e), float(p)] for s, e, p in carried["intervals"]]
        if abs(intervals[-1][1] - t0) > slack:
            raise ValueError(f"decay_heat: the carried history ends at {intervals[-1][1]:.9g} s, not at this call's "
                             f"start {t0:.9g} s")
    intervals.append([t0, t1, power])
    d0, d1 = decay_power(decay, intervals, t0), decay_power(decay, intervals, t1)
    d = (d0 + d1) / 2.0
    heat = decay["f_dep"] * power + d
    record = {"form": decay["form"], "f_dep": decay["f_dep"], "t0": t0, "t1": t1, "P_W": power, "D_t0_W": d0,
              "D_t1_W": d1, "D_W": d, "deposited_W": heat, "intervals": len(intervals)}
    return heat, record, {"intervals": intervals}, said


NODE_B_KEYS = ("J_per_K", "G_W_per_K", "T_start_K", "faces", "draw_W")
NODE_B_QUANTITIES = ("energy_stored_node_b", "energy_into_node_b", "temperature_node_b")
NODE_B_STEP = 1.0       # dt (G + W / (at - S)) / C_B at most: a node lagged one step does not overshoot (a CHOICE)


def stated_node_b(options):
    """
    The lumped node a connection states (stage 9b, R-127; plan s9b/S9B_PLAN_4.md Q-4), checked, or None.
    "node_b": {"J_per_K": C_B, "G_W_per_K": G, "T_start_K": T_B at the first call, "faces": [the body's faces it sits
    behind], "draw_W": D, and optionally "loss": {"watts", "at", "surroundings"} and "after": {"draw_W", "loss"}}.
    A body with its own temperature T_B and no place in the mesh, joined to the named faces by G (T_face - T_B),
    T_face their area-weighted mean (node_b_film): on the body's side a film of h = G / A on each face, A their summed
    area on this mesh, its outside T_B. D is a stated power leaving node B whatever its temperature; its loss is the
    model's film law, watts (T_B - surroundings) / (at - surroundings), leaving node B. "after" changes D and the loss
    with the connection's own stated change (its "after", sink_in_force), key by key as an after-set does; a node_b
    "after" with no change on the connection is refused. A transient g4fem step's alone; a mis-stated key is refused
    by name. Returns {"J_per_K", "G_W_per_K", "T_start_K", "faces", "before": (D, loss), "after": (D, loss)}.
    """
    node = options.get("node_b")
    if node is None:
        return None
    if not options.get("transient") or str(options.get("backend", "calculix")).lower() != "g4fem":
        raise ValueError("node_b is a transient g4fem step's: state transient true and backend g4fem")
    if not isinstance(node, dict) or set(NODE_B_KEYS) - set(node) or set(node) - set(NODE_B_KEYS) - {"loss", "after"}:
        raise ValueError(f"node_b is {{{', '.join(NODE_B_KEYS)}; and optionally loss and after}}, not {node!r}")

    def number(value, what, zero=False):
        if (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
                or not (value >= 0 if zero else value > 0)):
            raise ValueError(f"{what} is a number {'of zero or more' if zero else 'above zero'}, not {value!r}")
        return float(value)

    def loss_of(loss, what):
        if loss is None:
            return None
        if not isinstance(loss, dict) or sorted(loss) != ["at", "surroundings", "watts"]:
            raise ValueError(f"{what} is {{\"watts\", \"at\", \"surroundings\"}}, not {loss!r}")
        watts = number(loss["watts"], f"{what}'s watts", zero=True)
        around = number(loss["surroundings"], f"{what}'s surroundings")
        at = number(loss["at"], f"{what}'s at")
        if not at > around:
            raise ValueError(f"{what} stated at {at:g} K is not above its surroundings at {around:g} K")
        return {"watts": watts, "at": at, "surroundings": around}

    faces = node["faces"]
    if (not isinstance(faces, list) or not faces or not all(isinstance(face, str) for face in faces)
            or len(set(faces)) != len(faces)):
        raise ValueError(f"node_b's faces are a list of the body's faces, each named once, not {faces!r}")
    before = (number(node["draw_W"], "node_b's draw_W", zero=True), loss_of(node.get("loss"), "node_b's loss"))
    after = node.get("after")
    if after is None:
        changed = before
    else:
        if not isinstance(after, dict) or not after or set(after) - {"draw_W", "loss"}:
            raise ValueError(f"node_b's after is {{\"draw_W\", \"loss\"}}, one or both, not {after!r}")
        if not options.get("after"):
            raise ValueError("node_b states an after-set and the connection states no change: node B's change is "
                             "the connection's own (its after)")
        changed = (number(after["draw_W"], "node_b's after draw_W", zero=True) if "draw_W" in after else before[0],
                   loss_of(after["loss"], "node_b's after loss") if "loss" in after else before[1])
    return {"J_per_K": number(node["J_per_K"], "node_b's J_per_K"),
            "G_W_per_K": number(node["G_W_per_K"], "node_b's G_W_per_K"),
            "T_start_K": number(node["T_start_K"], "node_b's T_start_K"),
            "faces": list(faces), "before": before, "after": changed}


def node_b_film(node, node_set, region, solid, film, t_b, draws, dt):
    """({face: (h, T_B)}, what was said): node B's film on this body's faces (stage 9b, R-127), put into `film`. h is
    G / A on each face, A the faces' summed area on THIS mesh (g4fem's own, as a loss's area is), so the film carries
    G (T_face - T_B) from the body, T_face the faces' area-weighted mean; T_B is the step's start value, lagged one
    step as a law's h is, so the step stays one linear solve. Where a face is under a stated film (h_s, S) already, the
    two are one film, h_s + h at (h_s S + h T_B) / (h_s + h): the same flow, film for film. A face carrying a draw of
    the body's, in either set, is refused: node B's draw is its own. A step longer than NODE_B_STEP of node B's own
    time C_B / (G + W / (at - S)) is refused."""
    import numpy
    area = 0.0
    for face in node["faces"]:
        if any(face in drawn for drawn in draws):
            raise ValueError(f"{region}: {face} carries a draw of the body's and sits behind node B, whose draw is "
                             f"its own (node_b's draw_W); state the draw on one")
        try:
            nodes, areas, _ = solid.face(face)
        except Exception:
            raise ValueError(f"{region}: node_b names {face}, and this mesh has no such face") from None
        area += float(numpy.sum(areas[nodes]))
    _draw, loss = node_set
    slope = node["G_W_per_K"] + (0.0 if loss is None else loss["watts"] / (loss["at"] - loss["surroundings"]))
    if not dt * slope / node["J_per_K"] <= NODE_B_STEP:
        raise ValueError(f"{region}: node B's step of {dt:.9g} s is {dt * slope / node['J_per_K']:.6g} of its own "
                         f"time C_B / (G + W / (at - S)), beyond {NODE_B_STEP:g}: lagged one step, it would overshoot")
    h = node["G_W_per_K"] / area
    own = {}
    for face in node["faces"]:
        own[face] = (h, t_b)
        if face in film:
            h_s, outside = film[face]
            film[face] = (h_s + h, (h_s * outside + h * t_b) / (h_s + h))
        else:
            film[face] = (h, t_b)
    return own, (f"{region}: node B behind {', '.join(node['faces'])}, {area:.9g} m2 on this mesh: G "
                 f"{node['G_W_per_K']!r} W/K, so h = G / A = {h:.9g} W/m2/K against T_B {t_b!r} K at the step's "
                 f"start, lagged one step; a face under a stated film takes the two as one film")


def node_b_step(node, which, t_b, into, dt, carried):
    """Node B's one step (stage 9b, R-127): C_B (T_B1 - T_B0) / dt = into - D - loss(T_B0), `into` what left the body
    through node B's faces over the step (fem_transient's node_ledger), D and the loss node[which], the set in force
    ("before" or "after"), the loss read
    at T_B0, lagged one step as node B's film is. Returns its numbers, and under "carried" the state the next call
    takes: T_K, and the sums since the first call of what came in, was drawn and was lost, in J, beside start_K, so
    C_B (T_K - start_K) = into_J - drawn_J - lost_J is a reader's check of the whole run."""
    draw, loss = node[which]
    lost = 0.0 if loss is None else loss["watts"] * (t_b - loss["surroundings"]) / (loss["at"] - loss["surroundings"])
    t_b1 = t_b + dt * (into - draw - lost) / node["J_per_K"]
    carried = carried or {}
    record = {"J_per_K": node["J_per_K"], "G_W_per_K": node["G_W_per_K"], "T_before_K": t_b, "T_after_K": t_b1,
              "into_W": into, "draw_W": draw, "loss_W": lost, "stored_W": node["J_per_K"] * (t_b1 - t_b) / dt,
              "set": which}
    record["carried"] = {"T_K": t_b1, "start_K": finite(carried.get("start_K", node["T_start_K"])),
                         "into_J": finite(carried.get("into_J", 0.0)) + dt * into,
                         "drawn_J": finite(carried.get("drawn_J", 0.0)) + dt * draw,
                         "lost_J": finite(carried.get("lost_J", 0.0)) + dt * lost}
    return record


def _stated_for(options, key, region):
    """A stated property as written, one for all or a body's own from a map by body."""
    stated = options[key]
    if isinstance(stated, dict):
        if region not in stated:
            raise ValueError(f"{key} is stated by body and {region} has none: {', '.join(sorted(stated))}")
        stated = stated[region]
    return stated


def _conductivity_for(options, region):
    """One conductivity, or a body's own from a map by body."""
    stated = options["conductivity"]
    if isinstance(stated, dict):
        if region not in stated:
            raise ValueError(f"conductivity is stated by body and {region} has "
                             f"none: {', '.join(sorted(stated))}")
        stated = stated[region]
    return positive(stated)


def _solve_together(group, request, options, folder, volumes, wanted):
    """
    Conduction in several bodies that touch, as one system (stage 6).

    The face two of them share is named once, in the geometry, and both use
    it: they are meshed as one conformal mesh (`g4volmesh.mesh_together`), so
    the nodes on it are both bodies', the temperature is continuous across it
    and the heat leaving one enters the other. Each body has its own
    conductivity and its own heat, and answers on its own part of the mesh.

    Each body's `energy_balance` is its own account, by its own elements
    alone: what was put into it, against what left through its held faces - K
    T of its own tetrahedra at their nodes, the one operator with every other
    body's conductivity taken out - and what crossed each shared face *by its
    own elements' gradient* (`g4fem.Solid.crossing`, scikit-fem's). The two
    sides of a face give two numbers for one flow; they differ by what the
    mesh leaves unresolved, close as it is refined, and can disagree - where
    the reactions of the whole, which the notes give beside them, balance by
    construction whatever the mesh is. Where a shared face meets a held face
    or ends at a re-entrant edge, the field is singular along that edge and a
    one-sided gradient closes far slower than the mesh size there (stage 6b,
    review 8, B3: measured on three bars and a plate's tubes). The
    held faces were the whole's reactions until then, which credited to a
    body what a neighbour's elements draw at such an edge.
    """
    import numpy
    import g4fem
    import g4volmesh
    from g4meshfield import MeshField

    label = " + ".join(group)
    if any((request.get("meshes") or {}).get(body) is not None for body in group):
        raise ValueError(
            f"{label}: bodies that share a face are meshed together here, and "
            f"a field carried onto the app's own mesh of one of them is not "
            f"built yet. Take the mapped input off, or solve one body.")
    interfaces = request["geometry"].get("interfaces") or []
    try:
        bodies = g4volmesh.mesh_together(
            [volumes[body] for body in group], interfaces,
            size=positive(options["mesh_size"]),
            min_quality=finite(options.get("min_quality", 0.05)),
            by_name=volumes)
    except g4volmesh.MeshError as error:
        raise ValueError(str(error)) from None
    union = g4volmesh.joined(bodies)
    shared = list(union.shared)

    held, conductivity, power, density = {}, {}, {}, {}
    source = request.get("inputs", {}).get("heat_source")
    for body in group:
        for face, setting in _boundary_for(options["boundary"], body).items():
            if face in shared:
                raise ValueError(
                    f"{body}: {face} is the face it shares with another body "
                    f"solved with it, which is inside the solve. Nothing is "
                    f"held there; hold an outer face, or solve {body} alone.")
            if (body, face) not in union.key_of:
                raise ValueError(
                    f"{body}: no face called {face!r}. It has "
                    f"{', '.join(sorted(f for b, f in union.key_of if b == body))}.")
            held[union.key_of[(body, face)]] = _boundary_value(
                setting, request, body, face)
        conductivity[body] = _conductivity_for(options, body)
        power[body] = (finite(source.get(body, 0.0)) if isinstance(source, dict)
                       else finite(source) if source is not None else 0.0)
        meshed = math.fsum(g4volmesh._tetra_volume(
            [bodies[body].nodes[n] for n in connectivity[:4]])
            for _i, connectivity in bodies[body].elements)
        density[body] = power[body] / meshed
    if not held:
        raise ValueError(f"{label} has no face held at a temperature, so there "
                         f"is nothing for a steady solve to answer.")
    left_out = []
    for entry in interfaces:
        pair = [str(b) for b in entry.get("between") or ()]
        mine = [b for b in pair if b in group]
        if len(pair) == 2 and len(mine) == 1 \
                and union.key_of.get((mine[0], str(entry.get("name")))) not in held:
            other = next(b for b in pair if b != mine[0])
            left_out.append(
                f"{mine[0]}: {entry.get('name')}, the face it shares with "
                f"{other}, is insulated in this solve - {other} is not solved "
                f"with it and nothing is held there. Hold it, or solve "
                f"{other} too.")
    precedence = tuple(union.key_of.get((body, face), f"{body}:{face}")
                       for body in group
                       for face in _precedence_for(options, body))
    try:
        g4volmesh.resolve_held(union.face_nodes, held, precedence, label=label)
    except g4volmesh.MeshError as error:
        raise ValueError(str(error)) from None

    mesh = union.to_mesh()
    solid = g4fem.Solid(mesh, label=label)
    cells = {body: [i - 1 for i in union.element_sets[body]] for body in group}
    per_element = numpy.empty(len(mesh.cells))
    per_node = numpy.zeros(len(mesh.points))
    for body in group:
        per_element[cells[body]] = conductivity[body]
        per_node += density[body] * solid.measures_of(cells[body])
    backend = str(options.get("backend", "calculix")).lower()
    output, solved_by = "", None
    operator = solid.operator(held=tuple(held), precedence=precedence)
    places = numpy.array(operator.places[:operator.states], dtype=int)
    if backend == "g4fem":
        import skfem
        answer = operator.solve(per_element, held=held,
                                source=per_node[places] if places.size else None)
        temperature = numpy.empty(len(mesh.points))
        temperature[numpy.array(operator.places, dtype=int)] = answer
        solved_by = {"solver": f"g4fem {g4fem.MODULE_VERSION} on scikit-fem "
                               f"{skfem.__version__}",
                     "elements": "linear tetrahedra"}
    else:
        deck = union.heat_deck(conductivity=conductivity, boundary=held,
                               source=density,
                               initial=region_value(request, "temperature",
                                                    group[0]),
                               precedence=precedence)
        (folder / "job.inp").write_text(deck, encoding="utf-8")
        output = run_command([options.get("executable", "ccx"), "-i", "job"],
                             folder, options.get("solver_timeout", 540))
        if "*ERROR" in output.upper():
            raise ValueError("CalculiX reported *ERROR; see solver.log")
        read = g4volmesh.read_field((folder / "job.dat").read_text(), union.nodes)
        temperature = numpy.array([read[node] for node in sorted(union.nodes)])

    # What crosses each held face: the reactions of the one operator, on the
    # temperatures whichever backend found - so the two backends are judged by
    # one account, and the whole balances by construction.
    crossing = operator.face_flows(per_element, temperature[places], held=held)
    held_nodes = numpy.zeros(len(mesh.points), dtype=bool)
    for face in held:
        held_nodes[[i - 1 for i in union.face_nodes[face]]] = True

    out = {"values": {}, "mesh_fields": {}, "fields": {}, "notes": list(left_out),
           "records": {}, "deficits": {}, "output": output,
           "solved_by": solved_by}
    whole_in, whole_out, whole_on_held, whole_flows = 0.0, 0.0, 0.0, []
    every_cell = numpy.arange(len(mesh.cells))
    number = numpy.empty(len(mesh.points), dtype=int)
    number[numpy.array(operator.places, dtype=int)] = numpy.arange(
        len(operator.places))
    for body in group:
        mine = bodies[body]
        own = density[body] * solid.measures_of(cells[body])
        on_held = float(own[held_nodes].sum())
        keys = {face: union.key_of[(body, face)] for face in mine.face_nodes
                if union.key_of.get((body, face)) in held}
        across = {face: solid.crossing(
                      [[i - 1 for i in facet] for facet in union.face_facets[face]],
                      cells[body], conductivity[body], temperature)
                  for face in shared if face in mine.face_nodes}
        # What left through its held faces, twice. By the whole's reactions,
        # which the whole's account sums. And by its OWN elements alone - the
        # same operator with every other body's conductivity taken out, K T
        # of its own tetrahedra at those faces' nodes - which its own account
        # takes, as what it puts in and what crosses its shared faces are its
        # own. A held node on a face it shares is that face's: what crosses a
        # shared face is taken over every node of it, the edge where a held
        # face meets it among them, so its only mismatch is its gradient's.
        # The whole's reaction had credited to this body's held face what a
        # neighbour's elements draw on that edge (review 8, B3; Gate's (a)).
        on_its_shared = numpy.zeros(len(mesh.points), dtype=bool)
        for face in across:
            on_its_shared[[i - 1 for i in union.face_nodes[face]]] = True
        through = {face: -crossing[key] for face, key in keys.items()}
        alone = numpy.where(numpy.isin(every_cell, cells[body]), per_element, 0.0)
        by_own = operator.face_flows(alone, temperature[places], held=held,
                                     leave_out=number[on_its_shared])
        its_own = {face: -by_own[key] for face, key in keys.items()}
        its_on_held = float(own[held_nodes & ~on_its_shared].sum())
        put_in = power[body]
        whole_in += put_in
        whole_out += math.fsum(through.values()) + on_held
        whole_on_held += on_held
        whole_flows += [-value for value in through.values()]
        # Its own account, per face: what its held faces and the faces it
        # shares carry by its own elements, each by its own sign, positive
        # into the body.
        balance, _scale = energy_balance(
            put_in, [-value for value in its_own.values()]
            + [-value for value in across.values()], its_on_held)
        if ("energy_balance", body) in wanted:
            out["values"].setdefault("energy_balance", {})[body] = balance
        out["notes"].append(
            f"{body}: {put_in:.9g} W put in; by its own elements, out through "
            f"its held faces "
            + (", ".join(f"{face} {value:.6g} W"
                         for face, value in sorted(its_own.items())) or "none")
            + "; across "
            + ", ".join(f"{face} {value:.6g} W by {body}'s own elements"
                        for face, value in sorted(across.items()))
            + f"; balance {balance:.3g} - which is this body's own account of "
              f"its faces, and measures the mesh")
        if ("temperature", body) in wanted:
            field = {node: float(temperature[i]) for node, i in (
                (node, _union_place(mine, union, node)) for node in mine.nodes)}
            out["mesh_fields"].setdefault("temperature", {})[body] = MeshField(
                mine.to_mesh(), [field[node] for node in sorted(mine.nodes)],
                "local", "point", body=body).to_dict()
            profile = g4volmesh.to_field(
                mine, field, axis=str(options.get("axis", "r")),
                cells=whole_setting("cells", options.get("cells", 8)))
            out["fields"].setdefault("temperature", {})[body] = profile.to_dict()
        out["records"].update(mine.record_lines())
        # Each body's mesh judged against its own geometry (stage 6b).
        made = mine.record()
        against = mesh_against_geometry(made, options, body)
        if against:
            out["notes"].append(against)
            out["records"][against_key(body)] = against
        if made.get("deficit") is not None:
            out["deficits"][body] = {"mesh": str(made["mesh"]),
                                     "deficit": float(made["deficit"])}
    # The whole by the same account as each body, the gross flow through it:
    # with nothing put in, what goes in one face comes out another, the net
    # is rounding, and rounding over rounding read "a balance of 1" (fourth
    # review, L2b - mended then for the whole alone; stage 6b, M3c, for every
    # body, by one function).
    whole, _scale = energy_balance(whole_in, whole_flows, whole_on_held)
    out["notes"].append(
        f"{label}: solved as one system on one conformal mesh, "
        f"{len(mesh.points)} nodes, {len(mesh.cells)} elements, sharing "
        f"{', '.join(shared)}; {whole_in:.9g} W put in and {whole_out:.9g} W out "
        f"through every held face, a balance of {whole:.3g} that is "
        f"exact by construction - the operator's rows sum to zero - and says "
        f"nothing about the mesh")
    return out


def _union_place(body, union, node):
    """Where a body's node is in an answer on the union: by gmsh's own tag."""
    return union.number_of[body.mesher_tags.get(node, node)] - 1


def _boundary_for(boundary, region):
    """This body's held faces, from a map that may or may not name bodies.

    A connection covering one body states its faces directly. One covering
    several has to say which body each belongs to, because two tubes both
    have a `side` and one dictionary cannot hold both. Which it is, is
    `boundary_by_body`'s to say.
    """
    if not isinstance(boundary, dict):
        raise ValueError("boundary must map a face to a temperature")
    if boundary_by_body(boundary):
        return boundary.get(region, {})
    return boundary


def _precedence_for(options, region):
    """The faces, in order, that keep an edge two held faces of a body share.

    A list applies to every body; a map names each body's own, as `boundary`
    does, because two bodies' faces can have the same names.
    """
    stated = options.get("edge_precedence") or ()
    if isinstance(stated, dict):
        stated = stated.get(region) or ()
    if isinstance(stated, str) or not all(isinstance(f, str) for f in stated):
        raise ValueError("edge_precedence is a list of face names, in the order "
                         "they keep an edge two held faces share - or a map of "
                         "such lists by body")
    return tuple(stated)


def _stated_edges_agree(options):
    """Refuse, before anything is meshed, held faces that meet at two values.

    Which faces of a primitive body meet follows from their names
    (`g4volmesh.faces_meet`), so two stated temperatures that disagree along a
    shared edge, with no precedence naming either face, are refused here - at
    `check()`, where a person setting a study up sees it - rather than by the
    worker at the first step. A value that is a quantity the model produces is
    checked at every solve instead, on the mesh's own nodes.
    """
    import g4volmesh
    boundary = options.get("boundary") or {}
    bodies = (list(boundary) if boundary_by_body(boundary) else
              list(options.get("where") or []) or [None])
    for body in bodies:
        faces = _boundary_for(boundary, body) if body else boundary
        precedence = _precedence_for(options, body)
        stray = [face for face in precedence if face not in faces]
        if stray:
            raise ValueError(
                f"{body or 'the body'}: edge_precedence names "
                f"{', '.join(stray)}, which {'is' if len(stray) == 1 else 'are'}"
                f" not held there. It says which held face keeps an edge two "
                f"of them share.")
        stated = {face: float(value) for face, value in faces.items()
                  if not isinstance(value, dict)}
        names = sorted(stated)
        for i, first in enumerate(names):
            for second in names[i + 1:]:
                a, b = stated[first], stated[second]
                if abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b)):
                    continue
                if first in precedence or second in precedence:
                    continue
                if g4volmesh.faces_meet(first, second):
                    raise ValueError(
                        f"{body or 'the body'}: the {first} and {second} faces "
                        f"meet along an edge and are held at {a:g} K and "
                        f"{b:g} K. One place has one temperature: hold them "
                        f"at the same one, leave one to exchange rather than "
                        f"hold, or say which keeps the edge with "
                        f"edge_precedence.")


def _boundary_value(setting, request, region, face):
    """A held face temperature: a number, or a quantity the model has."""
    if isinstance(setting, dict):
        quantity = setting.get("input")
        if not quantity:
            raise ValueError(
                f"boundary {face}: state a number, or an `input` naming a "
                f"quantity the model already has")
        return positive(region_value(request, quantity,
                                     setting.get("region", region)))
    return positive(setting)


# CalculiX element types read as cells, and the corners of each face in the
# order CalculiX numbers faces. Quadratic elements are not read: their mid-side
# nodes belong to no linear cell, and a field at them is CalculiX's own
# extrapolation by a rule nothing downstream could weigh.
_TET_FACES = {1: (0, 1, 2), 2: (0, 3, 1), 3: (1, 3, 2), 4: (2, 3, 0)}
_WEDGE_FACES = {1: (0, 1, 2), 2: (3, 4, 5), 3: (0, 1, 4, 3), 4: (1, 2, 5, 4),
                5: (2, 0, 3, 5)}
_BRICK_FACES = {1: (0, 1, 2, 3), 2: (4, 7, 6, 5), 3: (0, 4, 5, 1),
                4: (1, 5, 6, 2), 5: (2, 6, 7, 3), 6: (3, 7, 4, 0)}
CCX_CELLS = {"C3D4": ("tetra", 4, _TET_FACES),
             "C3D6": ("wedge", 6, _WEDGE_FACES),
             "C3D8": ("hexahedron", 8, _BRICK_FACES),
             "C3D8R": ("hexahedron", 8, _BRICK_FACES),
             "C3D8I": ("hexahedron", 8, _BRICK_FACES)}

# What each quantity is asked of CalculiX as, and the .frd block it comes back
# in. Stresses and strains are computed at integration points; the .frd holds
# them extrapolated to the nodes and averaged there, by CalculiX.
CCX_FIELDS = {"stress_vm": ("*EL FILE", "S", "STRESS"),
              "stress": ("*EL FILE", "S", "STRESS"),
              "strain": ("*EL FILE", "E", "TOSTRAIN"),
              "displacement": ("*NODE FILE", "U", "DISP"),
              "displacement_vector": ("*NODE FILE", "U", "DISP"),
              "temperature": ("*NODE FILE", "NT", "NDTEMP")}


def _card(line):
    """A keyword line: ('*ELEMENT', {'TYPE': 'C3D4', ...})."""
    parts = [p.strip() for p in line.split(",")]
    options = {}
    for part in parts[1:]:
        if "=" in part:
            key, value = part.split("=", 1)
            options[key.strip().upper()] = value.strip()
        elif part:
            options[part.upper()] = True
    return parts[0].upper(), options


def _members(line, options, known):
    """The ids a set line names: numbers, other sets, or a GENERATE range."""
    parts = [p.strip() for p in line.split(",") if p.strip()]
    if options.get("GENERATE"):
        first, last = int(parts[0]), int(parts[1])
        step = int(parts[2]) if len(parts) > 2 else 1
        return list(range(first, last + 1, step))
    out = []
    for part in parts:
        if part.lstrip("-").isdigit():
            out.append(int(part))
        elif part.upper() in known:
            out.extend(known[part.upper()])
        else:
            raise ValueError(f"a set names {part!r}, which is neither a number "
                             f"nor a set defined before it")
    return out


def read_deck(text):
    """
    The mesh a CalculiX deck states: nodes, elements, sets and element faces.

    Read from the deck the bridge wrote and CalculiX ran, so the coordinates
    are the ones it solved with, to every digit the deck gave. Set and surface
    names are compared the way CalculiX compares them, without case. A deck that
    generates its nodes or elements (*NGEN, *ELGEN, ...) is refused rather than
    half read.
    """
    nodes, elements, elsets, nsets, surfaces = {}, {}, {}, {}, {}
    keyword, options, pending = None, {}, ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("**"):
            continue
        if line.startswith("*"):
            keyword, options = _card(line)
            if keyword in ("*NGEN", "*ELGEN", "*NCOPY", "*NFILL", "*NMAP"):
                raise ValueError(
                    f"the deck generates its mesh with {keyword}, which this "
                    f"bridge does not expand; write the nodes and elements out")
            pending = ""
            continue
        if keyword == "*NODE":
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 4:
                raise ValueError(f"*NODE line {line!r} does not give x, y and z")
            ident = int(parts[0])
            nodes[ident] = tuple(float(p) for p in parts[1:4])
            if options.get("NSET"):
                nsets.setdefault(str(options["NSET"]).upper(), []).append(ident)
        elif keyword == "*ELEMENT":
            # A line of more than sixteen entries continues on the next one.
            pending += line
            if line.endswith(","):
                continue
            parts = [p.strip() for p in pending.split(",") if p.strip()]
            pending = ""
            ident = int(parts[0])
            elements[ident] = (str(options.get("TYPE", "")).upper(),
                               [int(p) for p in parts[1:]])
            if options.get("ELSET"):
                elsets.setdefault(str(options["ELSET"]).upper(), []).append(ident)
        elif keyword == "*ELSET" and options.get("ELSET"):
            name = str(options["ELSET"]).upper()
            elsets.setdefault(name, []).extend(_members(line, options, elsets))
        elif keyword == "*NSET" and options.get("NSET"):
            name = str(options["NSET"]).upper()
            nsets.setdefault(name, []).extend(_members(line, options, nsets))
        elif keyword == "*SURFACE" and options.get("NAME"):
            if str(options.get("TYPE", "ELEMENT")).upper() != "ELEMENT":
                continue        # a node surface names points, not faces
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 2 or not re.fullmatch(r"S\d", parts[1].upper()):
                raise ValueError(f"*SURFACE line {line!r} does not name an "
                                 f"element face S1 to S6")
            target = parts[0]
            owners = ([int(target)] if target.isdigit()
                      else elsets.get(target.upper()))
            if owners is None:
                raise ValueError(f"surface {options['NAME']} names element set "
                                 f"{target}, which is not defined before it")
            surfaces.setdefault(str(options["NAME"]).upper(), []).extend(
                (owner, int(parts[1][1:])) for owner in owners)
    return {"nodes": nodes, "elements": elements, "elsets": elsets,
            "nsets": nsets, "surfaces": surfaces}


def read_frd(text):
    """
    Nodal results from a CalculiX .frd file: {block: {node: [values]}}.

    The last block of each name is kept, which is the last increment of the
    last step written - the state the solve ended in. The format is fixed
    width, and a negative number runs straight on from the one before it, so
    columns are read by position, never split on spaces.
    """
    blocks, name, rows, width = {}, None, None, 10
    for line in text.splitlines():
        if line[2:7] == "100CL" or line[4:6] in ("2C", "3C"):
            tokens = line.split()
            width = 10 if tokens and tokens[-1] == "1" else 5
            continue
        code = line[:3]
        if code == " -4":
            name, rows = line[3:].split()[0], {}
        elif name is None:
            continue
        elif code == " -1":
            node = int(line[3:3 + width])
            data = line[3 + width:].rstrip()
            rows[node] = [float(data[i:i + 12]) for i in range(0, len(data), 12)]
        elif code == " -3":
            blocks[name], name = rows, None
    return blocks


def read_volumes(dat_text):
    """Element volumes CalculiX printed (*EL PRINT, EVOL), the last of each."""
    volumes, reading = {}, False
    for line in dat_text.splitlines():
        if re.search(r"volume \(element, volume\)", line, re.I):
            reading = True
            continue
        parts = line.split()
        if reading and len(parts) == 2 and parts[0].isdigit():
            volumes[int(parts[0])] = finite(parts[1].replace("D", "E"))
        elif reading and parts:
            reading = False
    return volumes


def _facet_area(a, b, c):
    u = [b[i] - a[i] for i in range(3)]
    v = [c[i] - a[i] for i in range(3)]
    return 0.5 * math.sqrt((u[1] * v[2] - u[2] * v[1]) ** 2
                           + (u[2] * v[0] - u[0] * v[2]) ** 2
                           + (u[0] * v[1] - u[1] * v[0]) ** 2)


def ccx_mesh(model, elset, region, origin, unit, volumes):
    """
    One body's mesh out of a deck: the element set's cells and their nodes.

    Points are the nodes those cells use, in ascending node number, moved into
    the body's own frame (`origin` is the body's centre in the deck's
    coordinates) and into metres (`unit` metres per deck length). A
    tetrahedron's volume follows from its corners; a brick's or a wedge's is
    the volume CalculiX itself printed. Each element-face surface over the set
    becomes a named face, with the triangles that cover it.
    """
    from g4meshfield import Mesh
    ids = model["elsets"].get(str(elset).upper())
    if not ids:
        raise ValueError(f"the deck has no element set {elset} to be {region}")
    kinds = {model["elements"][e][0] for e in ids if e in model["elements"]}
    if len(kinds) != 1 or any(e not in model["elements"] for e in ids):
        raise ValueError(f"element set {elset} holds {sorted(kinds)} or elements "
                         f"the deck does not define; one type of cell per body")
    kind = kinds.pop()
    if kind not in CCX_CELLS:
        raise ValueError(
            f"element set {elset} is {kind}; fields are read on "
            f"{', '.join(sorted(CCX_CELLS))} only. A quadratic element's "
            f"mid-side nodes belong to no linear cell.")
    cell_type, arity, face_corners = CCX_CELLS[kind]
    used = sorted({n for e in ids for n in model["elements"][e][1][:arity]})
    missing = [n for n in used if n not in model["nodes"]]
    if missing:
        raise ValueError(f"elements of {elset} use nodes the deck does not "
                         f"define: {missing[:5]}")
    index = {n: i for i, n in enumerate(used)}
    points = [[(model["nodes"][n][a] - origin[a]) * unit for a in range(3)]
              for n in used]
    cells = [[index[n] for n in model["elements"][e][1][:arity]] for e in ids]
    measures = None
    if cell_type != "tetra":
        absent = [e for e in ids if e not in volumes]
        if absent:
            raise ValueError(f"CalculiX printed no volume for {len(absent)} "
                             f"elements of {elset}")
        measures = [volumes[e] * unit ** 3 for e in ids]
    members = set(ids)
    faces, face_cells, face_areas = {}, {}, {}
    for name, entries in model["surfaces"].items():
        mine = [(e, f) for e, f in entries if e in members]
        if not mine:
            continue
        on, facets = set(), []
        for element, face in mine:
            corners = face_corners.get(face)
            if corners is None:
                raise ValueError(f"surface {name} names face S{face} of a {kind}, "
                                 f"which has no such face")
            local = [index[model["elements"][element][1][c]] for c in corners]
            on.update(local)
            facets.append(local[:3])
            if len(local) == 4:
                facets.append([local[0], local[2], local[3]])
        faces[name] = sorted(on)
        face_cells[name] = facets
        face_areas[name] = math.fsum(_facet_area(*(points[i] for i in f))
                                     for f in facets)
    return Mesh(region, "body", points, cell_type, cells, measures, "body",
                faces, face_areas, name=f"CalculiX {kind}, {len(ids)} elements "
                                        f"of {elset}", face_cells=face_cells), used


def _ccx_values(quantity, row, where):
    """One node's value of a quantity, from what the .frd holds there."""
    if quantity == "temperature":
        return [row[0]]
    if quantity == "displacement":
        return [math.sqrt(math.fsum(x * x for x in row[:3]))]
    if quantity == "displacement_vector":
        # The three components as CalculiX wrote them, in the deck's frame
        # (stage 8, M1a): the magnitude above is the same answer, read once more.
        if len(row) < 3:
            raise ValueError(f"{where}: CalculiX wrote {len(row)} components "
                             f"where a displacement has three")
        return list(row[:3])
    if len(row) < 6:
        raise ValueError(f"{where}: CalculiX wrote {len(row)} components where "
                         f"a symmetric tensor has six")
    six = row[:6]           # xx yy zz xy yz zx, which is xx yy zz xy yz xz
    if quantity == "stress":
        return list(six)
    if quantity == "stress_vm":
        return [von_mises(six)]
    return [equivalent_strain(six)]


def von_mises(s):
    a, b, c, d, e, f = s
    return math.sqrt(((a-b)**2+(b-c)**2+(c-a)**2)/2 + 3*(d*d+e*e+f*f))


def equivalent_strain(s):
    # Tensor shear components, not engineering shear; sqrt(2/3 e_dev:e_dev).
    return (2/3) * von_mises(s)


@solver(CalculixAdapter)
def solve_calculix(request, options, folder):
    """
    Run a supplied deck, and hand back every field asked for, on its mesh.

    Stage 4. This used to print stresses at the integration points,
    turn each into a von Mises stress and hand back the largest - one float per
    body, chosen here, with nothing downstream able to ask where it was or what
    the stress was anywhere else. Now the bridge asks CalculiX for its nodal
    fields, reads the mesh out of the deck it ran, and returns the values at
    every node: the stress tensor, its von Mises stress, the equivalent strain,
    the size of the displacement, the temperature. The number beside each is
    the one the field stands behind, a value's mean by volume, and is worked
    out from the field by the app, not here. Any other number is the study's
    to name.

    What the fields are is CalculiX's: stresses and strains extrapolated from
    the integration points to the nodes and averaged there, written with six
    significant figures. For linear bricks CalculiX's extrapolation reads a
    uniform stress 4e-5 low, which was measured on the cube this bridge was
    first checked against and is recorded in its check.
    """
    from g4meshfield import MeshField
    source = Path(options["case"])
    deck = render(source.read_text(encoding="utf-8"), request)
    if re.search(r"\*INCLUDE", deck, re.I):
        raise ValueError("supply a self-contained CalculiX deck (external INCLUDE is not copied)")
    wanted = [(w["quantity"], w["region"]) for w in request["wants"]]
    for quantity, region in wanted:
        if quantity not in CCX_FIELDS:
            raise ValueError(f"CalculiX answers {', '.join(CCX_FIELDS)}, not {quantity}")
        entry = options["outputs"][quantity][region]
        if "reduction" in entry:
            raise ValueError(
                f"outputs.{quantity}.{region} names a reduction; a field comes "
                f"back whole, and the number a study wants of it is named on "
                f"its goal")
    model = read_deck(deck)
    unit = positive(options.get("length_unit", 1.0))
    elsets = {}
    for quantity, region in wanted:
        elsets.setdefault(region, set()).add(
            str(options["outputs"][quantity][region]["set"]).upper())
    kinds = {}
    for region, names in elsets.items():
        for name in names:
            for element in model["elsets"].get(name, ()):
                kinds[name] = model["elements"].get(element, ("", ()))[0]

    # Ask for exactly what is wanted, before the last step ends, and for the
    # volumes of any cell whose volume does not follow from its corners.
    node_keys = sorted({CCX_FIELDS[q][1] for q, _r in wanted
                        if CCX_FIELDS[q][0] == "*NODE FILE"})
    element_keys = sorted({CCX_FIELDS[q][1] for q, _r in wanted
                           if CCX_FIELDS[q][0] == "*EL FILE"})
    cards = []
    if node_keys:
        cards += ["*NODE FILE", ", ".join(node_keys)]
    if element_keys:
        cards += ["*EL FILE", ", ".join(element_keys)]
    for name in sorted({n for names in elsets.values() for n in names}):
        if CCX_CELLS.get(kinds.get(name, ""), ("tetra",))[0] != "tetra":
            cards += [f"*EL PRINT, ELSET={name}", "EVOL"]
    ends = list(re.finditer(r"^[ \t]*\*END STEP\b", deck, re.I | re.M))
    if not ends:
        raise ValueError("the deck has no *END STEP, so there is no step to ask "
                         "for its fields")
    at = ends[-1].start()
    deck = deck[:at] + "\n".join(cards) + "\n" + deck[at:]
    (folder / "job.inp").write_text(deck, encoding="utf-8")
    output = run_command([options.get("executable", "ccx"), "-i", "job"], folder,
                         options.get("solver_timeout", 540))
    if "*ERROR" in output.upper():
        raise ValueError("CalculiX reported *ERROR; see solver.log")
    frd = folder / "job.frd"
    if not frd.is_file():
        raise ValueError("CalculiX wrote no .frd, so it computed no field")
    results = read_frd(frd.read_text(encoding="utf-8", errors="replace"))
    dat = folder / "job.dat"
    volumes = read_volumes(dat.read_text(errors="replace")) if dat.is_file() else {}

    meshes, built, mesh_fields, notes = {}, {}, {}, []
    for quantity, region in wanted:
        entry = options["outputs"][quantity][region]
        elset = str(entry["set"]).upper()
        key = f"{region}:{elset}"
        if key not in built:
            origin = [finite(c) for c in options["origin"][region]]
            built[key] = ccx_mesh(model, elset, region, origin, unit, volumes)
            meshes[key] = built[key][0].to_dict()
            mesh, used = built[key]
            notes.append(f"{region}: {len(used)} nodes, {len(mesh.cells)} "
                         f"{mesh.cell_type} cells of {elset}"
                         + (f"; faces {', '.join(sorted(mesh.faces))}"
                            if mesh.faces else ""))
        mesh, used = built[key]
        block = results.get(CCX_FIELDS[quantity][2])
        if block is None:
            raise ValueError(f"CalculiX wrote no {CCX_FIELDS[quantity][2]} block "
                             f"for {quantity}")
        scale = positive(entry.get("scale", 1.0))
        offset = finite(entry.get("offset", 0.0))
        if offset and quantity == "stress":
            raise ValueError("a stress tensor takes no offset: a constant added "
                             "to its shear components describes nothing")
        values = []
        for node in used:
            row = block.get(node)
            if row is None:
                raise ValueError(f"CalculiX wrote no {quantity} at node {node} "
                                 f"of {region}")
            values.extend(v * scale + offset
                          for v in _ccx_values(quantity, row, f"{quantity} at node {node}"))
        components = {"stress": 6, "displacement_vector": 3}.get(quantity, 1)
        field = MeshField(mesh, values, "local", "point", components, body=region)
        trouble = field.problems(f"{quantity} in {region}")
        if trouble:
            raise ValueError("; ".join(trouble))
        mesh_fields.setdefault(quantity, {})[region] = {
            "mesh": key, "values": list(field.values), "kind": "local",
            "location": "point", "components": components, "body": region}
    return {"values": {}, "meshes": meshes, "mesh_fields": mesh_fields,
            "provenance": {"solver": version_in(output, r"CalculiX Version [\d.]+",
                                                r"ccx[_ ]?[\d.]+",
                                                fallback="CalculiX, version not reported"),
                           "case": source.name,
                           "fields": "nodal: extrapolated from integration points "
                                     "and averaged by CalculiX, six figures"},
            "log": ["CalculiX on the deck's own mesh; every answer is a field at "
                    "its nodes, and nothing is reduced here"] + notes}


FOAM_NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
_FOAM_TRIPLE = rf"\(\s*({FOAM_NUMBER})\s+({FOAM_NUMBER})\s+({FOAM_NUMBER})\s*\)"


def foam_text(path):
    """An ASCII OpenFOAM file with its comments and its FoamFile header taken off."""
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"OpenFOAM wrote no {path.parent.name}/{path.name}")
    text = path.read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = re.sub(r"//[^\n]*", " ", text)
    header = re.search(r"FoamFile\s*\{([^}]*)\}", text)
    if header is None:
        return text
    if re.search(r"\bformat\s+binary", header.group(1)):
        raise ValueError(
            f"{path.name} is written in binary. Set writeFormat ascii in the "
            f"case's controlDict so what the solver wrote can be read.")
    return text[header.end():]


def _counted(text, what):
    """(N, the text after it) for an OpenFOAM list written `N ( ...`."""
    match = re.search(r"(\d+)\s*\(", text)
    if match is None:
        raise ValueError(f"{what} holds no counted list")
    return int(match.group(1)), text[match.end():]


def mesh_instance(case, time, name):
    """
    The polyMesh directory OpenFOAM reads mesh file `name` from at `time`.

    OpenFOAM's own rule: a mesh file written into a time directory holds from
    that time on, until a later one replaces it, and `constant/polyMesh` holds
    before any was written. So a mesh that moved writes new `points` at a time,
    and a mesh whose topology changed writes new `faces`, `owner` and
    `boundary`, and a field at the final time sits on the latest of each at or
    before it. Reading `constant` alone attached a moved mesh's final field to
    where the mesh had been (stage 4 review, F2).
    """
    case = Path(case)
    limit = None if time is None else float(time)
    best = None
    for child in case.iterdir():
        if not child.is_dir():
            continue
        try:
            written = float(child.name)
        except ValueError:
            continue
        if limit is not None and written > limit + 1e-9 * max(1.0, abs(limit)):
            continue
        poly = child / "polyMesh"
        if (poly / name).is_file() or (poly / (name + ".gz")).is_file():
            if best is None or written > best[0]:
                best = (written, poly)
    poly = best[1] if best is not None else case / "constant" / "polyMesh"
    if (poly / (name + ".gz")).is_file() and not (poly / name).is_file():
        raise ValueError(
            f"{poly.parent.name}/polyMesh/{name} is compressed. Set "
            f"writeCompression off in the case's controlDict so the mesh the "
            f"solver ended on can be read.")
    return poly


def read_foam_mesh(case, time=None):
    """
    The case's mesh as it stood at `time` - the final one a field was read at.

    Points come from the latest instance that wrote points, and faces, owners
    and patches from the latest that wrote faces, each by `mesh_instance`; with
    no time, or none written, from `constant/polyMesh` as blockMesh or
    snappyHexMesh left it. A face naming a point the points do not have is
    refused: two instances that do not describe one mesh are not read as one.
    """
    at_points = mesh_instance(case, time, "points")
    at_faces = mesh_instance(case, time, "faces")
    count, body = _counted(foam_text(at_points / "points"), "points")
    points = [tuple(float(v) for v in m) for m in re.findall(_FOAM_TRIPLE, body)][:count]
    poly = at_faces
    count_faces, body = _counted(foam_text(poly / "faces"), "faces")
    faces = [[int(i) for i in ids.split()]
             for _n, ids in re.findall(r"(\d+)\s*\(([\d\s]*)\)", body)][:count_faces]
    if any(i >= len(points) for face in faces for i in face):
        raise ValueError(
            f"the faces in {at_faces.parent.name}/polyMesh name points that the "
            f"points in {at_points.parent.name}/polyMesh do not have")
    count_owner, body = _counted(foam_text(poly / "owner"), "owner")
    owner = [int(v) for v in re.findall(r"\d+", body.split(")", 1)[0])]
    if (len(points), len(faces), len(owner)) != (count, count_faces, count_owner):
        raise ValueError(
            f"the polyMesh reads as {len(points)} of {count} points, "
            f"{len(faces)} of {count_faces} faces and {len(owner)} of "
            f"{count_owner} owners; a mesh read in part is not read")
    patches = {}
    for name, entry in re.findall(r"([A-Za-z_][\w.:-]*)\s*\{([^{}]*)\}",
                                  foam_text(poly / "boundary")):
        start = re.search(r"\bstartFace\s+(\d+)", entry)
        size = re.search(r"\bnFaces\s+(\d+)", entry)
        if start and size:
            patches[name] = (int(start.group(1)), int(size.group(1)))
    return {"points": points, "faces": faces, "owner": owner, "patches": patches,
            "instance": {"points": at_points.parent.name,
                         "faces": at_faces.parent.name}}


def face_geometry(points, ids):
    """(centre, area) of one polygonal face, split into triangles about its middle.

    The decomposition OpenFOAM makes of a face itself, so for a flat face the
    two agree exactly: the area is the size of the summed vector area, and the
    centre the triangles' centroids weighed by their areas.
    """
    corners = [points[i] for i in ids]
    n = len(corners)
    middle = [math.fsum(p[a] for p in corners) / n for a in range(3)]
    triangles = ([tuple(corners)] if n == 3 else
                 [(corners[i], corners[(i + 1) % n], middle) for i in range(n)])
    vector, weight, centre = [0.0, 0.0, 0.0], 0.0, [0.0, 0.0, 0.0]
    for a, b, c in triangles:
        u = [b[k] - a[k] for k in range(3)]
        v = [c[k] - a[k] for k in range(3)]
        cross = [0.5 * (u[1] * v[2] - u[2] * v[1]), 0.5 * (u[2] * v[0] - u[0] * v[2]),
                 0.5 * (u[0] * v[1] - u[1] * v[0])]
        size = math.sqrt(math.fsum(x * x for x in cross))
        for k in range(3):
            vector[k] += cross[k]
            centre[k] += size * (a[k] + b[k] + c[k]) / 3.0
        weight += size
    if weight <= 0:
        raise ValueError(f"a face on points {ids} encloses no area")
    return [x / weight for x in centre], math.sqrt(math.fsum(x * x for x in vector))


def _face_normal(corners, area):
    """A face's unit normal, turning with its corners - out of its owner."""
    n = len(corners)
    middle = [math.fsum(p[a] for p in corners) / n for a in range(3)]
    vector = [0.0, 0.0, 0.0]
    for i in range(n):
        a, b = corners[i], corners[(i + 1) % n]
        u = [b[k] - a[k] for k in range(3)]
        v = [middle[k] - a[k] for k in range(3)]
        vector[0] += 0.5 * (u[1] * v[2] - u[2] * v[1])
        vector[1] += 0.5 * (u[2] * v[0] - u[0] * v[2])
        vector[2] += 0.5 * (u[0] * v[1] - u[1] * v[0])
    return [x / area for x in vector]


def _braced(text, name):
    """What is inside `name { ... }`, counting nested braces, or None."""
    match = re.search(rf"(?<![\w.:-]){re.escape(name)}\s*\{{", text)
    if match is None:
        return None
    depth, index = 1, match.end()
    while depth and index < len(text):
        depth += {"{": 1, "}": -1}.get(text[index], 0)
        index += 1
    return text[match.end():index - 1]


def _foam_values(text, count, what):
    """A `uniform` or `nonuniform List<...>` value, as `count` numbers or vectors."""
    text = text.lstrip()
    if text.startswith("uniform"):
        rest = text[len("uniform"):].lstrip()
        vector = re.match(_FOAM_TRIPLE, rest)
        if vector:
            return [tuple(float(v) for v in vector.groups())] * count
        scalar = re.match(FOAM_NUMBER, rest)
        if scalar:
            return [float(scalar.group(0))] * count
        raise ValueError(f"{what}: a uniform value that is neither a number nor a vector")
    listed = re.match(r"nonuniform\s+List<(\w+)>\s*(\d+)\s*\(", text)
    if listed is None:
        raise ValueError(f"{what} is neither a uniform value nor a list OpenFOAM writes")
    kind, size = listed.group(1), int(listed.group(2))
    if size != count:
        raise ValueError(f"{what}: {size} values for {count} places")
    body = text[listed.end():]
    if kind == "scalar":
        values = [float(v) for v in re.findall(FOAM_NUMBER, body[:body.index(")")])]
    elif kind == "vector":
        values = [tuple(float(v) for v in m) for m in re.findall(_FOAM_TRIPLE, body)][:size]
    else:
        raise ValueError(f"{what} is a List<{kind}>; scalars and vectors are read")
    if len(values) != size:
        raise ValueError(f"{what}: {len(values)} of {size} values could be read")
    return values


def read_foam_patch(case, time, field, patch, foam):
    """A field's value at each face of one patch, at one written time.

    The value the patch wrote where it wrote one. A zeroGradient patch writes
    none, and its faces hold the value of the cell each belongs to, because
    that is what zeroGradient says. Any other patch that writes no value is
    refused rather than given one.
    """
    text = foam_text(Path(case) / time / field)
    boundary = _braced(text, "boundaryField")
    if boundary is None:
        raise ValueError(f"{field} at t = {time} has no boundaryField")
    block = _braced(boundary, patch)
    if block is None:
        raise ValueError(f"{field} at t = {time} has no entry for patch {patch}")
    start, size = foam["patches"][patch]
    value = re.search(r"\bvalue\b", block)
    if value:
        return _foam_values(block[value.end():], size, f"{field} on {patch}")
    kind = re.search(r"\btype\s+(\w+)", block)
    if kind and kind.group(1) in ("zeroGradient", "fixedGradient"):
        head = text[:text.index("boundaryField")]
        internal = re.search(r"\binternalField\b", head)
        if internal is None:
            raise ValueError(f"{field} at t = {time} has no internalField")
        cells = max(foam["owner"]) + 1
        inside_values = _foam_values(head[internal.end():], cells,
                                     f"{field} inside the domain")
        owners = [foam["owner"][face] for face in range(start, start + size)]
        if kind.group(1) == "zeroGradient":
            return [inside_values[cell] for cell in owners]
        # fixedGradient writes its gradient and no value (OpenFOAM v2506): a
        # face holds its cell's value plus the gradient over the distance
        # OpenFOAM itself uses, the face normal's share of the way from the
        # cell's centre to the face's (fvPatch::deltaCoeffs) - the centres as
        # OpenFOAM computes them (`writeCellCentres`), never estimated here.
        gradient = re.search(r"\bgradient\b", block)
        centres_file = Path(case) / time / "C"
        if gradient is None or not centres_file.is_file():
            raise ValueError(
                f"patch {patch} of {field} is fixedGradient and wrote no value at "
                f"its faces; its value is read only with the cell centres OpenFOAM "
                f"computes (postProcess -func writeCellCentres)")
        gradients = _foam_values(block[gradient.end():], size, f"{field}'s gradient on {patch}")
        centres_text = foam_text(centres_file)
        centres_head = centres_text[:centres_text.index("boundaryField")]
        centre_at = re.search(r"\binternalField\b", centres_head)
        centres = _foam_values(centres_head[centre_at.end():], cells, "the cell centres")
        if any(isinstance(v, tuple) for v in inside_values):
            raise ValueError(f"{field} is a vector on a fixedGradient patch; only a "
                             f"scalar's value is read there")
        out = []
        for index, face in enumerate(range(start, start + size)):
            corners = [foam["points"][i] for i in foam["faces"][face]]
            centre, area = face_geometry(foam["points"], foam["faces"][face])
            normal = _face_normal(corners, area)
            cell = owners[index]
            reach = math.fsum(normal[k] * (centre[k] - centres[cell][k]) for k in range(3))
            if not reach > 0:
                raise ValueError(f"face {face} of {patch} is not ahead of its cell's centre")
            out.append(inside_values[cell] + gradients[index] * reach)
        return out
    raise ValueError(
        f"patch {patch} of {field} is {kind.group(1) if kind else 'untyped'} and "
        f"wrote no value at its faces; a value there is not something to guess")


def _final_time(folder, end_time):
    """The time directory the solver wrote at the configured end, or a refusal."""
    for child in Path(folder).iterdir():
        if not child.is_dir():
            continue
        try:
            written = float(child.name)
        except ValueError:
            continue
        if abs(written - end_time) <= 1e-9 * max(1.0, abs(end_time)):
            return child.name
    raise ValueError(f"OpenFOAM stopped before the configured final solver time; "
                     f"it wrote no fields at t = {end_time:g}")


def _case_at_end(case, end_time, read, notes):
    """(final time, mesh) of one case, read once per solve and kept in `read`."""
    key = str(case)
    if key not in read:
        final = _final_time(case, end_time)
        foam = read_foam_mesh(case, final)
        moved = {k: v for k, v in foam["instance"].items() if v != "constant"}
        if moved:
            notes.append("the mesh at t = " + final + " is not constant's: "
                         + ", ".join(f"{k} from {v}/polyMesh"
                                     for k, v in sorted(moved.items())))
        read[key] = (final, foam)
    return read[key]


def _component(value, component, field, q):
    """One number from a value OpenFOAM wrote: a scalar, or the part of a
    vector the connection names. Never guessed."""
    if isinstance(value, tuple):
        if component in ("x", "y", "z"):
            return value["xyz".index(component)]
        if component == "magnitude":
            return math.sqrt(math.fsum(v * v for v in value))
        raise ValueError(f"{field} is a vector; say which component "
                         f"of it {q} is - x, y, z or magnitude")
    if component is not None:
        raise ValueError(f"{field} is a scalar and has no component {component}")
    return value


def _patch_output(case, end_time, read, q, r, entry, options, built, meshes,
                  mesh_fields, notes):
    """One output that names a field and a patch: its value at every face."""
    from g4meshfield import Mesh, MeshField
    final, foam = _case_at_end(case, end_time, read, notes)
    patch, field = str(entry["patch"]), str(entry.get("field") or "")
    if not field:
        raise ValueError(f"outputs.{q}.{r} names patch {patch} and no field")
    kind = entry.get("kind")
    if kind not in ("total", "local"):
        raise ValueError(f"outputs.{q}.{r}: kind must be 'total' or 'local'")
    if patch not in foam["patches"]:
        raise ValueError(f"the case has no patch {patch}; it has "
                         f"{', '.join(sorted(foam['patches']))}")
    start, size = foam["patches"][patch]
    key = f"{r}:{patch}"
    if key not in built:
        origin = [finite(c) for c in options["origin"][r]]
        centres, areas = [], []
        for face in range(start, start + size):
            centre, area = face_geometry(foam["points"], foam["faces"][face])
            centres.append([centre[k] - origin[k] for k in range(3)])
            areas.append(area)
        built[key] = Mesh(r, "body", centres, "vertex", measures=areas,
                          support="face",
                          name=f"OpenFOAM patch {patch}, {size} faces, "
                               f"mesh of t = {final}")
        trouble = built[key].problems(f"patch {patch}")
        if trouble:
            raise ValueError("; ".join(trouble))
        meshes[key] = built[key].to_dict()
    scale = finite(entry.get("scale", 1.0))
    offset = finite(entry.get("offset", 0.0))
    if offset and kind == "total":
        raise ValueError(f"outputs.{q}.{r}: an amount at each face takes no "
                         f"offset, which would add it once per face")
    component = entry.get("component")
    per_face = [_component(value, component, field, q) * scale + offset
                for value in read_foam_patch(case, final, field, patch, foam)]
    answer_field = MeshField(built[key], per_face, kind, "cell", body=r)
    trouble = answer_field.problems(f"{q} on {patch}")
    if trouble:
        raise ValueError("; ".join(trouble))
    mesh_fields.setdefault(q, {})[r] = {
        "mesh": key, "values": list(answer_field.values), "kind": kind,
        "location": "cell", "body": r}
    notes.append(f"{q} in {r}: {field} at the {size} faces of patch "
                 f"{patch}, t = {final}")


# -- two OpenFOAM participants coupled by preCICE (stage 7b, M2) -------------

def read_foam_neighbour(case, time=None):
    """Each internal face's neighbour cell, from the same instance as its faces."""
    poly = mesh_instance(case, time, "faces")
    count, body = _counted(foam_text(poly / "neighbour"), "neighbour")
    neighbour = [int(v) for v in re.findall(r"\d+", body.split(")", 1)[0])]
    if len(neighbour) != count:
        raise ValueError(f"neighbour reads as {len(neighbour)} of {count} cells")
    return neighbour


def foam_hexahedra(foam, neighbour):
    """
    Every cell of an OpenFOAM mesh as a hexahedron's eight corners, in VTK's
    order - or a refusal naming the first cell that is not one.

    A cell is a hexahedron here when it has six faces of four corners each.
    One of them, turned to face into the cell, is the bottom (corners 0-3);
    each bottom corner's top partner is the corner it shares an edge with that
    the bottom does not hold. blockMesh makes nothing else; a mesh with any
    other cell is refused, not read in part.
    """
    cells = max(foam["owner"]) + 1
    if neighbour:
        cells = max(cells, max(neighbour) + 1)
    faces_of = [[] for _ in range(cells)]
    for face, owner in enumerate(foam["owner"]):
        # A face's corners turn about the normal that points out of its owner.
        faces_of[owner].append((face, False))
    for face, cell in enumerate(neighbour):
        faces_of[cell].append((face, True))
    hexes = []
    for cell, held in enumerate(faces_of):
        corners = [foam["faces"][face] for face, _ in held]
        if len(held) != 6 or any(len(c) != 4 for c in corners):
            raise ValueError(
                f"cell {cell} has {len(held)} faces of "
                f"{sorted({len(c) for c in corners})} corners; only a mesh of "
                f"hexahedra (six faces of four corners) is read as cells")
        face, flipped = held[0]
        outward = list(foam["faces"][face])
        if flipped:
            outward.reverse()
        bottom = list(reversed(outward))       # VTK: 0-3 turn towards the top
        edges = set()
        for c in corners:
            for i in range(4):
                a, b = c[i], c[(i + 1) % 4]
                edges.add((a, b))
                edges.add((b, a))
        top = []
        for corner in bottom:
            partner = [b for a, b in edges if a == corner and b not in bottom]
            if len(partner) != 1:
                raise ValueError(f"cell {cell}: corner {corner} has "
                                 f"{len(partner)} edges out of its bottom face")
            top.append(partner[0])
        if len(set(bottom + top)) != 8:
            raise ValueError(f"cell {cell} does not have eight corners")
        hexes.append(bottom + top)
    return hexes


def read_foam_cells(case, time, field, cells):
    """A field's value in each cell, as OpenFOAM wrote its internalField."""
    text = foam_text(Path(case) / time / field)
    head = text[:text.index("boundaryField")] if "boundaryField" in text else text
    internal = re.search(r"\binternalField\b", head)
    if internal is None:
        raise ValueError(f"{field} at t = {time} has no internalField")
    return _foam_values(head[internal.end():], cells, f"{field} inside the domain")


def _hexahedron_volume(points, corners):
    """A hexahedron's volume, from its six faces (the divergence theorem)."""
    p = [points[i] for i in corners]
    faces = ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6),
             (3, 0, 4, 7))
    middle = [math.fsum(q[k] for q in p) / 8 for k in range(3)]
    volume = 0.0
    for face in faces:
        corner = [p[i] for i in face]
        centre = [math.fsum(q[k] for q in corner) / 4 for k in range(3)]
        for i in range(4):
            a, b = corner[i], corner[(i + 1) % 4]
            # The tetrahedron (middle, centre, a, b), signed.
            u = [centre[k] - middle[k] for k in range(3)]
            v = [a[k] - middle[k] for k in range(3)]
            w = [b[k] - middle[k] for k in range(3)]
            volume += (u[0] * (v[1] * w[2] - v[2] * w[1])
                       - u[1] * (v[0] * w[2] - v[2] * w[0])
                       + u[2] * (v[0] * w[1] - v[1] * w[0])) / 6.0
    return volume


def read_precice_iterations(path):
    """preCICE's iterations log: one row per time window, by its own header."""
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"preCICE wrote no {path.name}")
    rows, header = [], None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if not parts:
            continue
        if header is None:
            header = parts
            continue
        if len(parts) != len(header):
            raise ValueError(f"{path.name}: a row of {len(parts)} columns under "
                             f"a header of {len(header)}")
        rows.append({name: finite(value) for name, value in zip(header, parts)})
    for needed in ("TimeWindow", "Iterations", "Convergence"):
        if header is None or needed not in header:
            raise ValueError(f"{path.name} has no column {needed}")
    return rows


def read_precice_convergence(path):
    """preCICE's convergence log: {window: [(measure, value) per iteration]}."""
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"preCICE wrote no {path.name}")
    out, header = {}, None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if not parts:
            continue
        if header is None:
            header = parts
            if header[:2] != ["TimeWindow", "Iteration"]:
                raise ValueError(f"{path.name}: its header is {' '.join(header)}")
            continue
        window = int(float(parts[0]))
        out.setdefault(window, []).append(
            {name: finite(value) for name, value in zip(header[2:], parts[2:])})
    return out


def read_vtk_export(path):
    """A preCICE export (legacy ASCII VTK): its points, and each data array on them."""
    words = Path(path).read_text(encoding="utf-8", errors="replace").split()
    if "POINTS" not in words:
        raise ValueError(f"{Path(path).name} holds no POINTS")
    at = words.index("POINTS")
    count = int(words[at + 1])
    numbers = words[at + 3: at + 3 + 3 * count]
    points = [tuple(float(v) for v in numbers[3 * i: 3 * i + 3]) for i in range(count)]
    data = {}
    i = at + 3 + 3 * count
    while i < len(words):
        if words[i] == "SCALARS":
            name = words[i + 1]
            j = i + 3
            if j < len(words) and words[j] == "LOOKUP_TABLE":
                j += 2
            data[name] = [float(v) for v in words[j: j + count]]
            i = j + count
        elif words[i] == "VECTORS":
            name = words[i + 1]
            j = i + 3
            flat = [float(v) for v in words[j: j + 3 * count]]
            data[name] = [tuple(flat[3 * k: 3 * k + 3]) for k in range(count)]
            i = j + 3 * count
        else:
            i += 1
    return points, data


def _function_rows(path, column):
    """{time: value} of one column of a surfaceFieldValue file - the last row
    written at each time, because an implicit coupling repeats a window and
    the function object writes each attempt."""
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"OpenFOAM wrote no {path.parent.parent.name}/{path.name}")
    header, rows = None, {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("#"):
            names = line.lstrip("#").split()
            if names[:1] == ["Time"]:
                header = names
            continue
        parts = line.split()
        if not parts:
            continue
        if header is None or len(parts) != len(header):
            raise ValueError(f"{path.name}: a row that is not under its header")
        rows[float(parts[0])] = finite(parts[header.index(column)]) if column in header \
            else None
        if rows[float(parts[0])] is None:
            raise ValueError(f"{path.name} has no column {column}; it has "
                             f"{', '.join(header[1:])}")
    if not rows:
        raise ValueError(f"{path.name} holds no row")
    return rows


def _export_series(folder, mesh_name):
    """{window: path} of one mesh's preCICE exports in `folder`."""
    out = {}
    for path in Path(folder).glob(f"{mesh_name}.dt*.vtk"):
        match = re.fullmatch(re.escape(mesh_name) + r"\.dt(\d+)\.vtk", path.name)
        if match:
            out[int(match.group(1))] = path
    return out


def _side_areas(case, final, patch, read, notes, export_points):
    """A participant's patch-face areas, in the order preCICE's export holds
    its points - checked point by point against the faces' centres in the
    coupling's plane, not assumed."""
    _final, foam = _case_at_end(case, final, read, notes)
    start, size = foam["patches"][patch]
    centres, areas = [], []
    for face in range(start, start + size):
        centre, area = face_geometry(foam["points"], foam["faces"][face])
        centres.append(centre)
        areas.append(area)
    if len(export_points) != size:
        raise ValueError(f"preCICE exported {len(export_points)} points of patch "
                         f"{patch}, which has {size} faces")
    for index, (point, centre) in enumerate(zip(export_points, centres)):
        if max(abs(point[0] - centre[0]), abs(point[1] - centre[1])) > 1e-9 * max(
                1.0, abs(centre[0]), abs(centre[1])):
            raise ValueError(f"preCICE's point {index} of patch {patch} is not "
                             f"the face centre in that place")
    return areas


def precice_window(config):
    """The coupling's time-window size, as its precice-config.xml states it."""
    text = Path(config).read_text(encoding="utf-8")
    found = re.findall(r'<time-window-size\s+value="([^"]+)"', text)
    if len(found) != 1:
        raise ValueError(f"{Path(config).name} states {len(found)} time-window sizes; one is read")
    return positive(float(found[0]))


def coupling_history(options, run, read, notes):
    """
    One row per coupling window, from preCICE's and the solvers' own files:
    its time, the iterations it took, whether it converged, the convergence
    measure at each iteration, and the heat across the interface as each side
    computed it - the solid's own written flux on its own faces, the fluid's
    own wall heat flux on its own - with the relative difference of the two.
    Every `sample_every`-th window, and the last, also holds each side's
    interface temperature and heat flux at its places. Aitken's relaxation
    factor is in no log preCICE writes at its default level, and is not
    recorded (said).
    """
    where = options["participants"]
    interface = options.get("interface") or {}
    first = options.get("first") or sorted(where)[0]
    rows = read_precice_iterations(
        Path(run) / where[first] / f"precice-{first}-iterations.log")
    convergence = {}
    for participant in where:
        path = Path(run) / where[participant] / f"precice-{participant}-convergence.log"
        if path.is_file():
            convergence.update(read_precice_convergence(path))
    window_size = precice_window(Path(run) / Path(options["precice_config"]).name)
    every = whole_setting("sample_every", interface.get("sample_every", 100))
    solid, fluid = interface.get("solid"), interface.get("fluid")
    end_time = finite(options["end_time"])
    exports = Path(run) / interface["exports"] if interface.get("exports") else None
    solid_files = _export_series(exports, solid["export"]) if solid else {}
    fluid_files = _export_series(exports, fluid["export"]) if fluid and fluid.get("export") else {}
    into_fluid = (_function_rows(Path(run) / where[fluid["participant"]] / fluid["heat_file"],
                                 fluid["heat_column"]) if fluid else {})
    solid_areas = None
    history = []
    for row in rows:
        window = int(row["TimeWindow"])
        t = window * window_size
        entry = {"window": window, "t": t, "iterations": int(row["Iterations"]),
                 "converged": bool(row["Convergence"]),
                 "residuals": [list(it.values()) for it in convergence.get(window, [])]}
        if solid:
            path = solid_files.get(window)
            if path is None:
                raise ValueError(f"preCICE exported nothing of {solid['export']} "
                                 f"at window {window}; the balance is asked of every window")
            points, data = read_vtk_export(path)
            if solid_areas is None:
                solid_areas = _side_areas(Path(run) / where[solid["participant"]],
                                          end_time, solid["patch"], read, notes, points)
            flux = data[solid["heat_flux"]]
            out_of_solid = math.fsum(q * a for q, a in zip(flux, solid_areas))
            nearest = min(into_fluid, key=lambda time_: abs(time_ - t)) if into_fluid else None
            if nearest is None or abs(nearest - t) > 1e-6 * max(1.0, t):
                raise ValueError(f"the fluid's wall heat flux has no row at t = {t:g}")
            entering = HEAT_INTO_FLUID * into_fluid[nearest]
            entry["heat_out_of_solid"] = out_of_solid
            entry["heat_into_fluid"] = entering
            scale = max(abs(out_of_solid), abs(entering))
            entry["balance"] = 0.0 if scale == 0 else (out_of_solid - entering) / scale
            if window % every == 0 or window == len(rows):
                entry["interface"] = {
                    "solid": {"temperature": data[solid["temperature"]], "heat_flux": flux}}
                if fluid_files.get(window) is not None:
                    _points, fluid_data = read_vtk_export(fluid_files[window])
                    entry["interface"]["fluid"] = {
                        "temperature": fluid_data[fluid["temperature"]]}
        history.append(entry)
    if not history:
        raise ValueError("preCICE logged no time window")
    return history


# The sign of OpenFOAM's wallHeatFlux integrated over the fluid's side of the
# interface, against heat entering the fluid: measured, not assumed. A plate
# held at 310 K under a 300 K stream integrates to +5,620 W at 0.1 s (stage
# 7b, M2 step 0, table1_h2's heatIntegral.dat); preCICE's adapter writes the
# solid's Heat-Flux positive leaving the solid (+3,673 W/m2 at the leading
# edge, steady_h2_001's last export, the solid at 304-310 K under the stream).
HEAT_INTO_FLUID = 1.0


def run_participants(options, run):
    """
    Each participant's preparing commands in turn, then the coupled solvers
    together - each the last command of its list - until both end.

    preCICE couples them, so neither can finish alone: one that fails leaves
    the other waiting at its next exchange, and is stopped after a grace. Each
    writes its own solver.log. The preCICE library the adapter was built
    against is put first on the loader's path, for these runs only.
    """
    env = dict(os.environ)
    library = options.get("precice_library")
    if library:
        env["LD_LIBRARY_PATH"] = str(library) + (
            ":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    where, commands = options["participants"], options["commands"]
    banner = ""
    for participant in sorted(where):
        for argv in commands[participant][:-1]:
            banner += run_command(argv, Path(run) / where[participant],
                                  options.get("solver_timeout", 540), env) or ""
    budget = positive(options.get("coupled_timeout", 86400))
    if _deadline is not None:
        budget = min(budget, _deadline - time.monotonic())
        if budget <= 0:
            raise TimeoutError("solver invocation exhausted the worker time budget")
    running, killed = {}, []
    failed = None
    try:
        for participant in sorted(where):
            argv = commands[participant][-1]
            log = (Path(run) / where[participant] / "solver.log").open("a", encoding="utf-8")
            running[participant] = (subprocess.Popen(argv, cwd=Path(run) / where[participant],
                                              stdout=log, stderr=subprocess.STDOUT,
                                              env=env), log)
        ends = time.monotonic() + budget
        while any(p.poll() is None for p, _ in running.values()):
            for participant, (process, _log) in running.items():
                if process.poll() not in (None, 0) and failed is None:
                    failed = participant
                    ends = min(ends, time.monotonic()
                               + positive(options.get("grace", 30.0)))
            if time.monotonic() > ends:
                break
            time.sleep(0.5)
    finally:
        for participant, (process, log) in running.items():
            if process.poll() is None:
                process.kill()
                process.wait()
                killed.append(participant)
            log.close()
    if failed is None:
        # Both may have ended between two looks.
        failed = next((participant for participant, (p, _) in running.items()
                       if participant not in killed and p.returncode != 0), None)
    if failed is None and killed:
        raise TimeoutError(f"the coupled run did not end within {budget:g} s; "
                           f"{', '.join(killed)} stopped")
    if failed is not None or killed:
        first = failed or killed[0]
        tail = (Path(run) / where[first] / "solver.log").read_text(
            encoding="utf-8", errors="replace")[-1000:]
        raise RuntimeError(
            f"participant {first} ({commands[first][-1][0]}) exited "
            f"{running[first][0].returncode}"
            + (f"; {', '.join(killed)} stopped with it" if killed else "")
            + f": {tail}")
    return banner


def solve_participants(request, options, folder):
    """
    Two OpenFOAM participants coupled implicitly by preCICE, run to the end
    once: the precompute a steady conjugate case is (stage 7b, M2). What each
    output names is read off the participant it names - a patch's faces as
    before, or a field in every cell on that participant's own hexahedra,
    each cell holding the volume OpenFOAM itself computes - and the coupling's
    own history, window by window, comes back beside the answer.

    A window preCICE has converged cannot be undone, so a study step that may
    be rejected cannot carry one: the compile refuses this mode anywhere but
    precompute.
    """
    from g4meshfield import Mesh, MeshField
    source = Path(options["case"])
    where = options["participants"]
    run = Path(folder)
    if options.get("run_dir"):
        # The solvers' many small writes are slow through WSL's view of a
        # Windows folder, so the case runs in the distribution's own file
        # system and only what is read comes back (stage 7b, M2 step 0).
        run = Path(options["run_dir"]) / Path(folder).name
        if run.exists():
            raise ValueError(f"{run} exists already; a run starts in a folder of its own")
        run.mkdir(parents=True)
    try:
        shutil.copy2(inside(source, options["precice_config"]),
                     run / Path(options["precice_config"]).name)
        for participant, sub in where.items():
            for part in ("0", "constant", "system"):
                shutil.copytree(inside(source, sub) / part, run / sub / part)
        for relative in options.get("templates", []):
            path = inside(run, relative)
            path.write_text(render(path.read_text(), request), encoding="utf-8")
        banner = run_participants(options, run)
        values, meshes, built, mesh_fields, notes, read = {}, {}, {}, {}, [], {}
        end_time = finite(options["end_time"])
        history = coupling_history(options, run, read, notes)
        # The cells' centres and volumes as OpenFOAM computes them, at the end,
        # in each participant something is read off: a cell's measure, and a
        # fixedGradient face's value (read_foam_patch).
        for participant in sorted({options["outputs"][w["quantity"]][w["region"]].get("participant")
                            for w in request["wants"]} - {None}):
            case = run / where[participant]
            final, _foam = _case_at_end(case, end_time, read, notes)
            run_command(["postProcess", "-funcs", "(writeCellCentres writeCellVolumes)",
                         "-time", final], case, options.get("solver_timeout", 540))
        for wanted in request["wants"]:
            q, r = wanted["quantity"], wanted["region"]
            entry = options["outputs"][q][r]
            if entry.get("balance"):
                values.setdefault(q, {})[r] = history[-1]["balance"]
                notes.append(f"{q} in {r}: the heat out of the solid and into the "
                             f"fluid at the last window, each as its solver "
                             f"computed it: {history[-1]['balance']:.3g} of the larger")
                continue
            case = run / where[entry["participant"]]
            if entry.get("patch"):
                _patch_output(case, end_time, read, q, r, entry, options, built,
                              meshes, mesh_fields, notes)
                continue
            final, foam = _case_at_end(case, end_time, read, notes)
            key = f"{r}:cells"
            if key not in built:
                hexes = foam_hexahedra(foam, read_foam_neighbour(case, final))
                volumes = read_foam_cells(case, final, "V", len(hexes))
                origin = [finite(c) for c in options["origin"][r]]
                points = [[p[k] - origin[k] for k in range(3)] for p in foam["points"]]
                for index in (0, len(hexes) - 1):
                    enclosed = _hexahedron_volume(foam["points"], hexes[index])
                    if abs(enclosed - volumes[index]) > 1e-6 * volumes[index]:
                        raise ValueError(
                            f"cell {index}'s corners enclose {enclosed:.9g} and "
                            f"OpenFOAM says it holds {volumes[index]:.9g}: the "
                            f"corners are not read in the order OpenFOAM keeps")
                built[key] = Mesh(r, "body", points, "hexahedron", hexes,
                                  measures=volumes,
                                  name=f"OpenFOAM {where[entry['participant']]}, "
                                       f"{len(hexes)} hexahedra, mesh of t = {final}")
                trouble = built[key].problems(f"{r}'s cells")
                if trouble:
                    raise ValueError("; ".join(trouble))
                meshes[key] = built[key].to_dict()
            field = str(entry["field"])
            scale = finite(entry.get("scale", 1.0))
            offset = finite(entry.get("offset", 0.0))
            per_cell = [_component(v, entry.get("component"), field, q) * scale + offset
                        for v in read_foam_cells(case, final, field, len(built[key].cells))]
            answer_field = MeshField(built[key], per_cell, "local", "cell", body=r)
            trouble = answer_field.problems(f"{q} in {r}")
            if trouble:
                raise ValueError("; ".join(trouble))
            mesh_fields.setdefault(q, {})[r] = {
                "mesh": key, "values": list(answer_field.values), "kind": "local",
                "location": "cell", "body": r}
            notes.append(f"{q} in {r}: {field} in the {len(per_cell)} cells of "
                         f"{where[entry['participant']]}, t = {final}")
        worst = max(abs(h.get("balance", 0.0)) for h in history)
        unconverged = sum(1 for h in history if not h["converged"])
        notes.append(f"{len(history)} coupling windows, {unconverged} ended at "
                     f"max-iterations; the interface's balance at worst "
                     f"{worst:.3g} of the heat across it")
        answer = {"values": values,
                  "provenance": {"solver": openfoam_version(banner),
                                 "case": source.name,
                                 "participants": ", ".join(
                                     f"{participant} ({' '.join(options['commands'][participant][-1])})"
                                     for participant in sorted(where)),
                                 "precice-config sha256": hashlib.sha256(
                                     (run / Path(options["precice_config"]).name)
                                     .read_bytes()).hexdigest()},
                  "log": ["OpenFOAM participants coupled by preCICE"] + notes,
                  "windows": history}
        if mesh_fields:
            answer["meshes"] = meshes
            answer["mesh_fields"] = mesh_fields
        return answer
    finally:
        if run != Path(folder):
            for participant, sub in where.items():
                for log in [run / sub / "solver.log",
                            *(run / sub).glob("precice-*.log")]:
                    if log.is_file():
                        (Path(folder) / sub).mkdir(parents=True, exist_ok=True)
                        shutil.copy2(log, Path(folder) / sub / log.name)
            if not options.get("keep_run_dir"):
                shutil.rmtree(run, ignore_errors=True)


@solver(OpenFOAMAdapter)
def solve_openfoam(request, options, folder):
    """
    Run a supplied case, and hand back what was asked for.

    Stage 4. An output that names a field and a patch comes back as
    the value at every face of the patch: the case's own mesh is read from
    constant/polyMesh, the field as the solver wrote it at the final time, and
    each face becomes a place holding its area - so a flux through an outlet is
    its faces' fluxes, and a pressure on a wall the pressure at each of its
    faces. The number beside a patch field is made by the app, not here: an
    amount's sum, a value's mean by area.

    An output may instead name a column of a function object's own file, the
    last row at the final time: a number the case's author configured OpenFOAM
    to compute. What the bridge no longer does is pick one number out of a
    field itself.
    """
    if options.get("participants"):
        return solve_participants(request, options, folder)
    source = Path(options["case"])
    # Copy only the reference initial state; no old post-processing can be accepted.
    for name in ("0", "constant", "system"):
        shutil.copytree(source / name, folder / name)
    for relative in options.get("templates", []):
        path = inside(folder, relative)
        path.write_text(render(path.read_text(), request), encoding="utf-8")
    banner = ""
    for argv in options["commands"]:
        banner += run_command(argv, folder,
                              options.get("solver_timeout", 540)) or ""
    values, meshes, built, mesh_fields, notes = {}, {}, {}, {}, []
    read = {}
    end_time = finite(options["end_time"])
    for wanted in request["wants"]:
        q, r = wanted["quantity"], wanted["region"]
        entry = options["outputs"][q][r]
        if entry.get("patch"):
            _patch_output(folder, end_time, read, q, r, entry, options, built,
                          meshes, mesh_fields, notes)
            continue
        path = inside(folder, entry["file"])
        if not path.is_relative_to(folder / "postProcessing"):
            raise ValueError("OpenFOAM outputs must be newly generated postProcessing files")
        rows = []
        for line in path.read_text().splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            rows.append([finite(x) for x in line.replace("(", " ").replace(")", " ").split()])
        if not rows or any(b[0] < a[0] for a, b in zip(rows, rows[1:])):
            raise ValueError("missing or unordered OpenFOAM output")
        if rows[-1][0] < finite(options["end_time"]):
            raise ValueError("OpenFOAM stopped before the configured final solver time")
        # Column zero is solver time, never a physical result.
        column = whole_setting("column", entry["column"])
        if column < 1:
            raise ValueError("OpenFOAM output column must be >=1")
        values.setdefault(q, {})[r] = rows[-1][column] * finite(entry["scale"]) + finite(entry.get("offset", 0))
        notes.append(f"{q} in {r}: column {column} of {Path(entry['file']).name}, "
                     f"a number the case's function object computed")
    answer = {"values": values,
              "provenance": {"solver": openfoam_version(banner),
                             "case": source.name,
                             "commands": " then ".join(
                                 " ".join(a) for a in options["commands"])},
              "log": ["OpenFOAM reference-case solve"] + notes}
    if mesh_fields:
        answer["meshes"] = meshes
        answer["mesh_fields"] = mesh_fields
    return answer


SUBLATTICE_ONLY = ("VA", "/-")      # placeholders a database counts, not substances


def thermo_composition(dbf, entry, body):
    """
    Mole fractions of the components to equilibrate, and where they came from.

    Two sources, and the connection has to choose. A stated composition is a
    fixed alloy: the database answers for that alloy at whatever temperature
    the model has reached. `follow_composition` instead reads the body's own
    elements each call, so an inventory that evolves carries into the
    equilibrium - converted through the molar masses the database itself
    declares, never through a table kept here that could disagree with it.
    """
    stated = entry.get("components")
    if stated:
        fractions = {str(k).upper(): finite(x) for k, x in stated.items()}
        source = "stated in the connection"
    elif entry.get("follow_composition"):
        masses = {element: reference.get("mass") or 0.0
                  for element, reference in dbf.refstates.items()}
        fractions = {}
        # Vacancies and the electron-gas placeholder are sublattice bookkeeping
        # rather than substances, and they are dropped before their mass is
        # asked for - a database gives them none, so looking first would refuse
        # every body that happens to carry one.
        for symbol, weight in (body.get("elements") or {}).items():
            key = str(symbol).upper()
            if key in SUBLATTICE_ONLY:
                continue
            if not masses.get(key):
                raise ValueError(f"{key} has no molar mass in this database; "
                                 "it cannot be equilibrated")
            fractions[key] = finite(weight) / masses[key]
        if not fractions:
            raise ValueError(f"{body['name']} has no elements to equilibrate")
        source = "read from the body"
    else:
        raise ValueError("declare components, or set follow_composition to read "
                         "them off the body")
    fractions = {k: x for k, x in fractions.items() if k not in SUBLATTICE_ONLY}
    total = sum(fractions.values())
    if total <= 0:
        raise ValueError("component amounts must be positive")
    if stated and abs(total - 1) > 1e-8:
        # A stated composition is normalised by its author, not by this code:
        # silently rescaling one that does not add up hides a typo in an alloy.
        raise ValueError("stated component mole fractions must sum to one")
    if any(x < 0 for x in fractions.values()):
        raise ValueError("a negative amount of a component is not a composition")
    # A component that is not present is not a component. Left in, it becomes a
    # condition fixing a mole fraction at exactly zero, which is a boundary the
    # minimiser has no interior to search from.
    return {k: x / total for k, x in fractions.items() if x > 0}, source


@solver(ThermoAdapter)
def solve_thermo(request, options, folder):
    """One equilibrium per body, at the temperature the model has reached."""
    import pycalphad
    from pycalphad import Database, equilibrium, variables as v

    dbf = Database(options["database"])
    mapping = options["regions"]
    wanted = {}
    for item in request["wants"]:
        wanted.setdefault(item["region"], []).append(item["quantity"])

    values, amounts, compositions, notes = {}, {}, {}, []
    for name, quantities in wanted.items():
        if name is None:
            raise ValueError("CALPHAD answers per body; it has no global result")
        if name not in mapping:
            raise ValueError(f"{name} has no entry under regions in this "
                             f"connection; it maps {sorted(mapping)}")
        body = next((r for r in request["regions"] if r["name"] == name), None)
        if body is None:
            raise ValueError(f"{name} was asked about but not described")
        entry = mapping[name]
        fractions, source = thermo_composition(dbf, entry, body)
        phases = entry.get("phases") or sorted(dbf.phases)
        unknown = sorted(set(phases) - set(dbf.phases))
        if unknown:
            raise ValueError(f"{unknown} are not phases in this database; "
                             f"it has {sorted(dbf.phases)}")
        components = sorted(fractions)
        if len(components) < 2:
            raise ValueError("equilibrium needs at least two components")
        temperature = positive(region_value(request, "temperature", name))
        pressure = positive(entry.get("pressure", options.get("pressure", 101325.0)))

        # One component is dependent by construction: pycalphad derives it from
        # the rest, so stating it as well would over-determine the conditions.
        conditions = {v.T: temperature, v.P: pressure, v.N: 1.0}
        for component in components[1:]:
            conditions[v.X(component)] = fractions[component]
        result = equilibrium(dbf, components + ["VA"], phases, conditions)

        found = [str(p) for p in result.Phase.values.reshape(-1)]
        moles = [float(x) for x in result.NP.values.reshape(-1)]
        totals = {}
        for phase, amount in zip(found, moles):
            # A phase may hold more than one vertex across a miscibility gap;
            # taking the first would report part of it as the whole.
            if phase and math.isfinite(amount):
                totals[phase] = totals.get(phase, 0.0) + amount
        stable = sum(totals.values())
        if stable <= 0:
            raise ValueError(f"{name}: equilibrium found no stable phase at "
                             f"{temperature} K")
        share = {phase: amount / stable for phase, amount in totals.items()}
        amounts[name] = dict(share)

        composition = result.X.values.reshape(len(found), -1)
        seen = {}
        for index, phase in enumerate(found):
            if not phase:
                continue
            # Two vertices of the same phase are two different compositions
            # either side of a miscibility gap. Keyed by name alone the second
            # would overwrite the first and the gap would vanish from the log.
            seen[phase] = seen.get(phase, 0) + 1
            label = phase if seen[phase] == 1 else f"{phase}#{seen[phase]}"
            for offset, component in enumerate(result.component.values):
                fraction = float(composition[index][offset])
                if math.isfinite(fraction):
                    compositions.setdefault(name, {})[f"{label}:{component}"] = fraction

        # A phase named here but never equilibrated would report a fraction of
        # exactly zero, which reads as "none of it is there" rather than as a
        # misspelling. Both of these are checked against the phase list rather
        # than against what happened to be stable, because a phase legitimately
        # absent at this temperature must still answer zero.
        liquid = [str(p) for p in entry.get("liquid_phases", ["LIQUID"])]
        missing = sorted(set(liquid) - set(phases))
        if missing:
            raise ValueError(f"liquid_phases names {missing}, which this "
                             f"connection does not equilibrate: {sorted(phases)}")
        for quantity in quantities:
            if quantity == "melt_fraction":
                result_value = sum(x for p, x in share.items() if p in liquid)
            else:
                if quantity == "phase_fraction":
                    phase = entry.get("phase")
                    if not phase:
                        raise ValueError(
                            f"{name}: name the phase this study means by "
                            f"phase_fraction. Stable here: {sorted(share)}")
                elif quantity.startswith("phase_fraction."):
                    phase = quantity.split(".", 1)[1]
                else:
                    raise ValueError(f"CALPHAD does not supply {quantity}")
                if str(phase) not in phases:
                    raise ValueError(f"{phase} is not among the phases this "
                                     f"connection equilibrates: {sorted(phases)}")
                result_value = share.get(str(phase), 0.0)
            values.setdefault(quantity, {})[name] = finite(result_value)
        notes.append(f"{name}: {temperature:.6g} K, composition {source}, "
                     f"stable {sorted(share)}")

    return {"values": values,
            "coefficients": {"calphad_phase_fraction": amounts,
                             "calphad_phase_composition": compositions},
            "provenance": {"solver": f"pycalphad {pycalphad.__version__}",
                           "database": Path(options["database"]).name},
            "log": [f"pycalphad equilibrium on {Path(options['database']).name}; "
                    "phase fractions are mole fractions of the total"] + notes}


OPENCOURANT_LIBRARY_PATHS = ("extlib/hm_reader/win64", "extlib/h3d/lib/win64", "extlib/intelOneAPI_runtime/win64")
OPENCOURANT_STARTER = "exec/starter_win64.exe"
OPENCOURANT_ENGINE = "exec/engine_win64.exe"
OPENCOURANT_TH_TO_CSV = "exec/th_to_csv_win64.exe"
# Every key a stage 10 model may hold, and the switches it may name: a switch with no card here is refused by name
# when on, never written without it (S10B_PLAN_6 (c), red 4). Piece 3 (S10B_PLAN_7, Gate's R-855): the model in one
# form, its parts in "parts"; contact and restart have cards.
OPENCOURANT_MODEL_KEYS = {"name", "units", "frame", "nodes", "parts", "material", "node_sets", "supports", "load",
                          "contacts", "times", "history", "switches", "opencourant", "deletions", "velocities"}
OPENCOURANT_SWITCHES = ("contact", "erosion", "failure", "plasticity", "restart")
# Piece 5 (S10B_PLAN_9 and its ERRATUM_1): plasticity and failure have cards; erosion has none.
OPENCOURANT_NO_CARD = ("erosion",)
# The material laws written, by the model's "law": elastic /MAT/ELAST, "elasto_plastic" /MAT/LAW131 (written in a
# /BEGIN 2612 deck), "hill_voce" /MAT/LAW128 (the stated fallback).
OPENCOURANT_LAWS = {"elastic": {"density", "E", "nu"},
                    "elasto_plastic": {"density", "E", "nu", "voce", "rate", "thermal", "heating"},
                    "hill_voce": {"density", "E", "nu", "SIGY", "QR1", "CR1", "QR2", "CR2", "EPSP0", "CP"}}
# The solver's own numbers for a contact (/INTER/TYPE7, R-855), apart from the pair itself, which is physics.
OPENCOURANT_CONTACT_KEYS = ("Istf", "Stfac", "Igap", "Gapmin", "Idel", "Inacti", "VIS_S")
OPENCOURANT_HISTORY_KEYS = {"sets", "vars", "parts", "part_vars", "contacts", "contact_vars", "bricks", "brick_vars"}


def opencourant_env(build):
    """The solver's own process environment: the three library folders first on PATH, the reader's configuration
    folder, the OpenMP stack (INSTALL.md at cb760c2, as piece 1's check). The app's own environment is not changed."""
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([os.path.join(build, *p.split("/")) for p in OPENCOURANT_LIBRARY_PATHS]
                                  + [env.get("PATH", "")])
    env["RAD_CFG_PATH"] = os.path.join(build, "hm_cfg_files")
    env["KMP_STACKSIZE"] = "400m"
    return env


def _oc_number(value):
    """A finite float in the deck's 20-wide fields, written with 17 significant digits."""
    text = format(finite(float(value)), ".17g")
    if len(text) > 20:
        text = format(float(value), ".12e")
    return text.rjust(20)


def _oc_id(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 0 < value < 10 ** 10:
        raise ValueError(f"an id must be a positive integer below 1e10, not {value!r}")
    return str(value).rjust(10)


def _oc_title(text):
    text = str(text)
    if not re.fullmatch(r"[A-Za-z0-9_ .-]{1,100}", text):
        raise ValueError(f"a title holds letters, digits, '_', '.', '-' and spaces only, up to 100: {text!r}")
    return text


def _oc_material(material, plastic, failing):
    """
    The material's cards and the deck's version, (lines, version), for piece 5 (S10B_PLAN_9 and its ERRATUM_1).
    One material, id 1, every part's. CFG names the build's hm_cfg_files/config/CFG, read as data;
    the starter's and engine's lines are OpenCourant's at cb760c2.
    - "elastic": /MAT/ELAST, as pieces 2 to 4 wrote it, in a /BEGIN 2026 deck.
    - "elasto_plastic": /MAT/LAW131 (radioss2612/MAT/matl131_elasto_plastic.cfg l.104-114: RHO, then keyed clauses,
      matl131_elasto_plastic_support.cfg FORMAT radioss2612, l.603 on). Its CFG holds only that format and the reader
      takes a card's highest format at or below the deck's version, so the deck says 2612; every other card
      the writer writes reads as under 2026 but /PART, whose Irigid (columns 61-70) is left blank. The clauses:
      ELAS_ISOTROPIC E, NU (l.610-615); CRIT_VONMISES (l.672-675; written, since a missing criterion is a warning,
      hm_read_elasto_plastic.F90 l.408-414); HARD_VOCE R0, Q1, B1, Q2, B2 (l.759-766), the model's "voce" (a third
      Voce term, Q3 and B3, is written blank and refused when given); and, when given, SRATE_NLINEAR C, DPS
      (l.822-827: (1 + epsd/DPS)^C, srate_dependency_nonlinear.F90 l.75; VP blank is the plastic strain rate and FCUT
      blank a 10000 Hz filter, hm_read_srate_dependency_nonlinear.F90 l.95-98), THERM_JOHNSONCOOK TREF, TMELT, M
      (l.830-835: 1 - T*^m, therm_softening_johnsoncook.F90 l.78-90) and HEAT_TAYLOR T0, ETA, CP (l.852-857:
      dT/dp = ETA sigy / (rho CP); DEIS and DEAD blank make every rate adiabatic, hm_read_self_heating_taylor.F90
      l.89-90). The thermal clause and the heating clause are given together or not at all.
    - "hill_voce": /MAT/LAW128 (radioss2026/MAT/Law128_hill_visc_plast.cfg l.222-244), the stated fallback,
      in a /BEGIN 2026 deck: the card's own fields SIGY, QR1, CR1, QR2, CR2, EPSP0, CP as the model gives them;
      tab_ID, the kinematic terms and R00 to R90 blank; F, G, H 0.5 and L, M, N 1.5, von Mises for bricks (the
      R-values given would leave L and M as read, hm_read_mat128.F90 l.159-171).
    - "failure" {"kind": "cockcroft", "C0", "ALPHA", "FAILIP"}: /FAIL/COCKCROFT/1 (radioss2025/FAIL/
      fail_cockcroft.cfg l.53-55). C0 is positive: a positive C0 integrates the plastic strain increment, c1's dp
      (fail_cockroft_s.F l.178-181); a negative one a total strain (l.162-177). A plastic law only. Both plastic
      laws reach it: mulaw.F90 calls LAW128 at l.2093-2094 (sigeps128s) and LAW131 at l.2128-2139, and its failure
      loop calls fail_cockroft_s with dpla at l.2571-2578 (the review's NOTE D).
    - "nonlocal" {"LE_MAX"}: /NONLOCAL/MAT/1 on material 1 (radioss2022/MAT/mat_NONLOCAL.cfg l.48-50: LENGTH, LE_MAX,
      %20lg each), for LAW131 only (S10B_PLAN_12's method C). LENGTH is written blank: a positive LE_MAX, the
      element length target in metres, sets the length (hm_read_nonlocal.F l.152-161), and mulaw.F90 then passes
      the nonlocal plastic increment to the failure (l.2290-2305).
    """
    law = material.get("law")
    if law not in OPENCOURANT_LAWS:
        raise ValueError(f"material law {law!r}: this bridge writes the elastic law, 'elasto_plastic' (LAW131) and "
                         f"'hill_voce' (LAW128) only")
    given = set(material) - {"law", "failure", "nonlocal"}
    if given != OPENCOURANT_LAWS[law] and (law != "elasto_plastic"
                                          or not {"density", "E", "nu", "voce"} <= given <= OPENCOURANT_LAWS[law]):
        extra, missing = sorted(given - OPENCOURANT_LAWS[law]), sorted(OPENCOURANT_LAWS[law] - given)
        raise ValueError(f"material law {law!r}: keys with no card here {extra}, keys missing {missing}")
    if plastic != (law != "elastic"):
        raise ValueError("the plasticity switch is on exactly when the material law is a plastic one")
    if failing != ("failure" in material):
        raise ValueError("the failure switch is on exactly when the material holds a failure")
    rho, young, nu = positive(material["density"]), positive(material["E"]), finite(float(material["nu"]))
    version = 2026
    if law == "elastic":
        lines = ["/MAT/ELAST/1", "elastic", _oc_number(rho), _oc_number(young) + _oc_number(nu)]
    elif law == "elasto_plastic":
        version = 2612
        voce = material["voce"]
        if not isinstance(voce, list) or len(voce) == 7:
            raise ValueError("material voce: a third Voce term (Q3, B3) is not written; voce is R0, Q1, B1, Q2, B2")
        if len(voce) != 5:
            raise ValueError(f"material voce is R0, Q1, B1, Q2, B2, five numbers, not {len(voce)}")
        r0, q1, b1, q2, b2 = (finite(float(v)) for v in voce)
        if r0 <= 0 or min(q1, b1, q2, b2) < 0:
            raise ValueError("material voce: R0 is positive and Q1, B1, Q2, B2 are 0 or more")
        lines = ["/MAT/LAW131/1", "elasto_plastic", _oc_number(rho),
                 "ELAS_ISOTROPIC".ljust(20), _oc_number(young) + _oc_number(nu),
                 "CRIT_VONMISES".ljust(20),
                 "HARD_VOCE".ljust(20), "".join(_oc_number(v) for v in (r0, q1, b1, q2, b2)), ""]
        rate = material.get("rate")
        if rate is not None:
            if not isinstance(rate, dict) or set(rate) != {"C", "reference"}:
                raise ValueError("material rate is {'C': the exponent, 'reference': the reference rate, 1/s}")
            c = finite(float(rate["C"]))
            if c < 0:
                raise ValueError("material rate: the exponent C is 0 or more")
            lines += ["SRATE_NLINEAR".ljust(20), _oc_number(c) + _oc_number(positive(rate["reference"]))]
        thermal, heating = material.get("thermal"), material.get("heating")
        if (thermal is None) != (heating is None):
            raise ValueError("material thermal and heating are given together: softening needs the heating's "
                             "temperature")
        if thermal is not None:
            if not isinstance(thermal, dict) or set(thermal) != {"Tref", "Tmelt", "m"}:
                raise ValueError("material thermal is {'Tref': K, 'Tmelt': K, 'm'}")
            if not isinstance(heating, dict) or set(heating) != {"T0", "eta", "cp"}:
                raise ValueError("material heating is {'T0': K, 'eta', 'cp': J/kg K}")
            tref, tmelt, m = positive(thermal["Tref"]), positive(thermal["Tmelt"]), positive(thermal["m"])
            if tmelt <= tref:
                raise ValueError("material thermal: Tmelt is above Tref")
            eta = finite(float(heating["eta"]))
            if not 0 < eta <= 1:
                raise ValueError("material heating: eta, the Taylor-Quinney coefficient, lies in (0, 1]")
            lines += ["THERM_JOHNSONCOOK".ljust(20), "".join(_oc_number(v) for v in (tref, tmelt, m)),
                      "HEAT_TAYLOR".ljust(20), _oc_number(positive(heating["T0"])) + _oc_number(eta)
                      + _oc_number(positive(heating["cp"]))]
    else:
        fields = {k: finite(float(material[k])) for k in ("SIGY", "QR1", "CR1", "QR2", "CR2", "EPSP0", "CP")}
        if fields["SIGY"] <= 0 or min(fields.values()) < 0:
            raise ValueError("material hill_voce: SIGY is positive and QR1, CR1, QR2, CR2, EPSP0, CP are 0 or more")
        lines = ["/MAT/LAW128/1", "hill_voce", _oc_number(rho),
                 _oc_number(young) + _oc_number(nu) + _oc_number(fields["SIGY"]), "",
                 "".join(_oc_number(fields[k]) for k in ("QR1", "CR1", "QR2", "CR2")), "",
                 _oc_number(fields["EPSP0"]) + _oc_number(fields["CP"]), "",
                 "".join(_oc_number(0.5) for _ in range(3)), "".join(_oc_number(1.5) for _ in range(3))]
    failure = material.get("failure")
    if failure is not None:
        if law == "elastic":
            raise ValueError("a failure needs a plastic law: Cockcroft-Latham integrates the plastic strain")
        if not isinstance(failure, dict) or failure.get("kind") != "cockcroft" \
                or set(failure) != {"kind", "C0", "ALPHA", "FAILIP"}:
            raise ValueError("a failure is {'kind': 'cockcroft', 'C0': Pa, 'ALPHA', 'FAILIP'}")
        c0, alpha, failip = finite(float(failure["C0"])), finite(float(failure["ALPHA"])), failure["FAILIP"]
        if c0 <= 0:
            raise ValueError("the failure's C0 is positive: a negative C0 integrates a total strain, not the "
                             "plastic strain")
        if not 0 < alpha <= 1:
            raise ValueError("the failure's ALPHA, the filter on the first principal stress, lies in (0, 1]")
        if isinstance(failip, bool) or not isinstance(failip, int) or failip < 1:
            raise ValueError("the failure's FAILIP, the failed integration points before deletion, is 1 or more")
        lines += ["/FAIL/COCKCROFT/1", _oc_number(c0) + _oc_number(alpha) + str(failip).rjust(10)]
    regular = material.get("nonlocal")
    if regular is not None:
        if law != "elasto_plastic":
            raise ValueError("a nonlocal regularization is written for 'elasto_plastic' (LAW131) only")
        if not isinstance(regular, dict) or set(regular) != {"LE_MAX"}:
            raise ValueError("material nonlocal is {'LE_MAX': the element length target, m}")
        lines += ["/NONLOCAL/MAT/1", " " * 20 + _oc_number(positive(regular["LE_MAX"]))]
    return lines, version


def opencourant_deck(model):
    """
    The starter file and the engine files for a stage 10 model: (name, starter text, [engine texts]).

    Each card is written in the field layout of the build's own keyword definition (hm_cfg_files/config/CFG, read
    as data; S10B_PLAN_6 (b) and S10B_PLAN_7 (c) name each file and its lines). Units are SI and the deck says so in
    /BEGIN, so no number is converted. The same model gives the same bytes; a model of one shell part with no
    contact, stop or "opencourant" block gives piece 2's bytes (the plate check's self-test holds it).
    One engine file is written per stop time in "times"/"stops" and one to the end: engine file n continues from
    engine file n-1's restart (S10B_PLAN_7 (b)).
    Piece 4 (S10B_PLAN_8 (c), R-926): "deletions", [{"at": a stop time, "elements": element ids}], writes /DEL/BRICK
    or /DEL/SHELL with those ids, ten to a line of 10-wide fields, in the engine file that starts at that stop. The
    card: the element type, then element numbers separated by spaces or commas, at most 100 characters a line (Altair's
    online help for /DEL, Engine Keyword, read 10 Dec 2026, unversioned: HELP); the engine reads BRICK, SHELL and the
    other kinds through RDELE (freform.F l.2455-2465 at cb760c2). Not the "erosion" switch, which stays with no card.
    Piece 5's plate (S10B_PLAN_11): a load may name "faces", a list of 4-node faces of the model's bricks,
    written as /SURF/SEG/1 for the /PLOAD instead of a part's /SURF/PART; "times" may hold "anim_mass": true, which adds
    /ANIM/MASS to each engine file. A model without either gives the bytes it gave before.
    """
    if not isinstance(model, dict):
        raise ValueError("the model is a JSON object")
    unknown = sorted(set(model) - OPENCOURANT_MODEL_KEYS)
    if unknown:
        raise ValueError(f"the model holds keys with no card here: {', '.join(unknown)}")
    if model.get("units") != "SI":
        raise ValueError(f"the model's units must be 'SI' (m, s, kg, Pa), not {model.get('units')!r}")
    if model.get("frame") != "body":
        raise ValueError(f"the model's frame must be 'body', not {model.get('frame')!r}")
    switches = model.get("switches") or {}
    for key, value in sorted(switches.items()):
        if key not in OPENCOURANT_SWITCHES:
            raise ValueError(f"switch {key!r} is not one this bridge knows")
        if value and key in OPENCOURANT_NO_CARD:
            raise ValueError(f"switch {key!r} is on, and this bridge writes no card for it yet")
    name = _oc_title(model.get("name", "PLATE")).replace(" ", "_")
    nodes = {}
    for entry in model["nodes"]:
        nid, x, y, z = entry
        if _oc_id(nid) and nid in nodes:
            raise ValueError(f"node {nid} is given twice")
        nodes[nid] = (finite(float(x)), finite(float(y)), finite(float(z)))
    parts = model["parts"]
    if not isinstance(parts, list) or not parts:
        raise ValueError("the model's parts are a nonempty list")
    seen, pids, names, part_nodes = set(), set(), {}, {}
    for part in parts:
        pid, kind, prop = part["id"], part.get("kind"), part.get("property") or {}
        _oc_id(pid)
        if pid in pids or part.get("name") in names:
            raise ValueError(f"part {pid} ({part.get('name')!r}): a part id or name is given twice")
        pids.add(pid)
        names[_oc_title(part["name"])] = part
        corners = {"shell": 4, "solid": 8}.get(kind)
        if corners is None:
            raise ValueError(f"part {pid}'s kind is {kind!r}: a shell or a solid")
        if (kind == "shell") != ("Ishell" in prop) or (kind == "solid") != ("Isolid" in prop):
            raise ValueError(f"part {pid} is a {kind} and its property is not a {kind}'s")
        word = {"shell": "quads", "solid": "8-node bricks"}[kind]
        part_nodes[pid] = set()
        for entry in part["elements"]:
            eid, *ids = entry
            if len(ids) != corners:
                raise ValueError(f"element {eid} of part {pid} has {len(ids)} nodes; a {kind} part writes {word}")
            if len(set(ids)) != corners:
                # R-935: a repeated corner would make a triangle or a tetrahedron under the quad's or brick's card
                raise ValueError(f"element {eid} of part {pid} repeats a corner (nodes {', '.join(map(str, ids))}); "
                                 f"a {kind} part writes {word} with distinct corners")
            _oc_id(eid)
            if eid in seen:
                raise ValueError(f"element {eid} is given twice")
            seen.add(eid)
            for nid in ids:
                if nid not in nodes:
                    raise ValueError(f"element {eid} names node {nid}, which the model does not hold")
            part_nodes[pid].update(ids)
        velocity = part.get("initial_velocity")
        if velocity is not None and (len(velocity) != 3 or not all(math.isfinite(float(v)) for v in velocity)):
            raise ValueError(f"part {pid}'s initial velocity is three finite numbers, m/s")
    material_lines, version = _oc_material(model["material"], bool(switches.get("plasticity")),
                                           bool(switches.get("failure")))
    sets = model.get("node_sets") or {}
    set_ids = {}
    for k, key in enumerate(sorted(sets), start=1):
        if not re.fullmatch(r"[A-Za-z0-9_]{1,40}", key):
            raise ValueError(f"a node set's name is letters, digits and '_' only, up to 40: {key!r}")
        for nid in sets[key]:
            if nid not in nodes:
                raise ValueError(f"node set {key!r} names node {nid}, which the model does not hold")
        set_ids[key] = 100 + k
    dofs = {"x": "100 000", "y": "010 000", "z": "001 000", "xy": "110 000", "xz": "101 000",
            "yz": "011 000", "xyz": "111 000"}
    load = model.get("load")
    if load is not None:
        if load.get("kind") != "pressure" or ("faces" not in load and load.get("on") not in names):
            raise ValueError("a load is a pressure on one of the model's parts")
        if "faces" in load:
            # piece 5's plate (S10B_PLAN_11 P-4): a pressure on listed brick faces, not on a part, since
            # which faces /SURF/PART takes on a solid part is NOT READ (it may hold the back face and the slit walls)
            if "on" in load:
                raise ValueError("a load is on a part or on faces, not both")
            if not load["faces"]:
                raise ValueError("a load on faces lists at least one face")
            # a face is taken only in its cyclic order, either direction: its 4 starts and 2 senses; the
            # same 4 nodes crossed (N1 N3 N2 N4) would be a bow-tie segment, not the brick's face
            bricks_faces = {cycle[k:] + cycle[:k] for part in parts if part["kind"] == "solid"
                            for _eid, *ids in part["elements"] for face in _OC_BRICK_FACES
                            for ring in [tuple(ids[i] for i in face)] for cycle in (ring, ring[::-1])
                            for k in range(4)}
            for seg in load["faces"]:
                if len(seg) != 4 or len(set(seg)) != 4:
                    raise ValueError(f"a loaded face is 4 distinct nodes, not {seg!r}")
                for nid in seg:
                    if nid not in nodes:
                        raise ValueError(f"a loaded face names node {nid}, which the model does not hold")
                if tuple(seg) not in bricks_faces:
                    raise ValueError(f"the loaded face {seg!r} is not a face of one of the model's bricks in its "
                                     f"cyclic order")
        table = [(finite(float(t)), finite(float(p))) for t, p in load["table"]]
        if len(table) < 2 or any(b[0] <= a[0] for a, b in zip(table, table[1:])) or table[0][0] != 0.0:
            raise ValueError("the load table starts at t = 0 and its times increase")
    contacts = model.get("contacts") or []
    if bool(contacts) != bool(switches.get("contact")):
        raise ValueError("the contact switch is on exactly when the model holds contacts")
    own = model.get("opencourant") or {}
    if set(own) - {"parith", "contact"}:
        extra = sorted(set(own) - {"parith", "contact"})
        raise ValueError(f"the opencourant block holds keys with no card here: {extra}")
    if own.get("parith", "ON") != "ON":
        raise ValueError("the opencourant block's parith is 'ON' or absent")
    penalty = own.get("contact")
    if contacts:
        if not isinstance(penalty, dict) or sorted(penalty) != sorted(OPENCOURANT_CONTACT_KEYS):
            raise ValueError("a contact needs the opencourant block's contact numbers: "
                             + ", ".join(OPENCOURANT_CONTACT_KEYS))
    elif penalty is not None:
        raise ValueError("the opencourant block's contact numbers are given with no contact")
    vis_s = finite(float(penalty["VIS_S"])) if contacts else 0.0
    if vis_s < 0:
        raise ValueError("the contact's VIS_S is a damping ratio, 0 or more")
    for c in contacts:
        if set(c) - {"name", "secondary", "main", "friction"}:
            raise ValueError(f"contact {c.get('name')!r} holds keys with no card here")
        _oc_title(c["name"])
        if c["secondary"] not in sets:
            raise ValueError(f"contact {c['name']!r} names node set {c['secondary']!r}, "
                             "which the model does not hold")
        if float(c.get("friction", 0.0)) != 0.0:
            raise ValueError(f"contact {c['name']!r}: friction other than 0 is not written yet")
        if not c["main"] or any(len(seg) != 4 or any(n not in nodes for n in seg) for seg in c["main"]):
            raise ValueError(f"contact {c['name']!r}: its main side is a list of 4-node segments "
                             "of the model's nodes")
    times = model["times"]
    end = positive(times["end"])
    anim_mass = times.get("anim_mass", False)
    if not isinstance(anim_mass, bool):
        raise ValueError("the times' anim_mass is true or false")
    stops = [positive(t) for t in times.get("stops") or []]
    if bool(stops) != bool(switches.get("restart")):
        raise ValueError("the restart switch is on exactly when the times hold stops")
    if any(b <= a for a, b in zip(stops, stops[1:])) or any(t >= end for t in stops):
        raise ValueError("the stop times increase and lie inside (0, end)")
    deletions = model.get("deletions") or []
    kinds = {entry[0]: {"shell": "SHELL", "solid": "BRICK"}[part["kind"]]
             for part in parts for entry in part["elements"]}
    gone = set()
    for deletion in deletions:
        if not isinstance(deletion, dict) or set(deletion) != {"at", "elements"}:
            raise ValueError("a deletion is {'at': a stop time, 'elements': element ids}")
        if deletion["at"] not in stops:
            raise ValueError(f"a deletion at t = {deletion['at']!r} s is not at a stop time: /DEL is read at an engine "
                             f"file's start")
        for eid in deletion["elements"]:
            if eid not in kinds:
                raise ValueError(f"a deletion names element {eid!r}, which the model does not hold")
            if eid in gone:
                raise ValueError(f"element {eid} is deleted twice")
            gone.add(eid)
    history = model["history"]
    if set(history) - OPENCOURANT_HISTORY_KEYS:
        extra = sorted(set(history) - OPENCOURANT_HISTORY_KEYS)
        raise ValueError(f"the history holds keys with no card here: {extra}")
    for key in history.get("sets") or []:
        if key not in sets:
            raise ValueError(f"the history names node set {key!r}, which the model does not hold")
    for key in history.get("parts") or []:
        if key not in names:
            raise ValueError(f"the history names part {key!r}, which the model does not hold")
    for key in history.get("contacts") or []:
        if key not in [c["name"] for c in contacts]:
            raise ValueError(f"the history names contact {key!r}, which the model does not hold")
    bricks = [entry[0] for part in parts if part["kind"] == "solid" for entry in part["elements"]]
    for eid in history.get("bricks") or []:
        if eid not in bricks:
            raise ValueError(f"the history names brick {eid!r}, which the model does not hold")
    velocities = model.get("velocities") or []
    for v in velocities:
        # piece 5's brick test (S10B_PLAN_9 (d), red 4): a node set's velocity in one direction from a table
        if not isinstance(v, dict) or set(v) != {"set", "dir", "table"} or v["set"] not in sets \
                or v["dir"] not in ("x", "y", "z"):
            raise ValueError("an imposed velocity is {'set': a node set, 'dir': 'x', 'y' or 'z', 'table': [t, m/s]}")
        rows = [(finite(float(t)), finite(float(u))) for t, u in v["table"]]
        if len(rows) < 2 or any(b[0] <= a[0] for a, b in zip(rows, rows[1:])) or rows[0][0] != 0.0:
            raise ValueError("an imposed velocity's table starts at t = 0 and its times increase")

    s = ["#RADIOSS STARTER", "# written by the app's OpenCourant bridge (stage 10, piece 2)", "/BEGIN", name,
         str(version).rjust(10), "kg".rjust(20) + "m".rjust(20) + "s".rjust(20),
         "kg".rjust(20) + "m".rjust(20) + "s".rjust(20), "/NODE"]
    s += [_oc_id(nid) + "".join(_oc_number(v) for v in nodes[nid]) for nid in sorted(nodes)]
    for part in parts:
        s += [f"/{'SHELL' if part['kind'] == 'shell' else 'BRICK'}/{part['id']}"]
        s += [_oc_id(eid) + "".join(_oc_id(n) for n in ids) for eid, *ids in part["elements"]]
    for k, part in enumerate(parts, start=1):
        s += [f"/PART/{part['id']}", _oc_title(part["name"]), _oc_id(k) + _oc_id(1) + "0".rjust(10)]
    for k, part in enumerate(parts, start=1):
        prop = part["property"]
        if part["kind"] == "shell":
            s += [f"/PROP/SHELL/{k}", "shell",
                  "".join(str(int(prop[f])).rjust(10) for f in ("Ishell", "Ismstr", "Ish3n", "Idrill", "Ipinch"))
                  + " " * 10 + _oc_number(prop["P_thick_fail"]),
                  "".join(_oc_number(prop[f]) for f in ("hm", "hf", "hr", "dm", "dn")),
                  str(int(prop["N"])).rjust(10) + " " * 10 + _oc_number(positive(prop["thickness"]))
                  + _oc_number(prop["Ashear"]) + " " * 10
                  + "".join(str(int(prop[f])).rjust(10) for f in ("Ithick", "Iplas", "Ipos"))]
        else:
            # radioss2025/PROP/prop_p14_solid.cfg, FORMAT radioss2025: Isolid, Ismstr, Iale, Icpre, Itetra10,
            # Inpts, Itetra4, Iframe, dn; then qa, qb, h, Lambda, Mu; then the time step and shape limits; then
            # Ndir, sphpartID, Icontrol. What the model does not give is written blank, the solver's default.
            s += [f"/PROP/SOLID/{k}", "solid",
                  str(int(prop["Isolid"])).rjust(10) + str(int(prop.get("Ismstr", 0))).rjust(10),
                  "", "", ""]
    s += material_lines
    for key in sorted(sets):
        s += [f"/GRNOD/NODE/{set_ids[key]}", _oc_title(key)]
        ids = sorted(sets[key])
        s += ["".join(_oc_id(n) for n in ids[i:i + 10]) for i in range(0, len(ids), 10)]
    moving = [(k, part) for k, part in enumerate(parts, start=1) if part.get("initial_velocity") is not None]
    for k, part in moving:
        s += [f"/GRNOD/NODE/{300 + k}", _oc_title(f"{part['name']} nodes")]
        ids = sorted(part_nodes[part["id"]])
        s += ["".join(_oc_id(n) for n in ids[i:i + 10]) for i in range(0, len(ids), 10)]
    for k, support in enumerate(model.get("supports") or [], start=1):
        if support["set"] not in set_ids:
            raise ValueError(f"a support names node set {support['set']!r}, which the model does not hold")
        if support["fix"] not in dofs:
            raise ValueError(f"a support fixes {support['fix']!r}; it names translations x, y, z")
        s += [f"/BCS/{k}", _oc_title(f"support {support['set']}"),
              "   " + dofs[support["fix"]] + "0".rjust(10) + str(set_ids[support["set"]]).rjust(10)]
    if load is not None:
        if "faces" in load:
            # radioss110/SETS/surf.cfg, FORMAT radioss110 (l.26-33, l.147-151): /SURF/SEG rows seg_id, N1 to N4
            s += ["/SURF/SEG/1", "loaded faces"]
            s += [_oc_id(j) + "".join(_oc_id(n) for n in seg) for j, seg in enumerate(load["faces"], start=1)]
        else:
            s += ["/SURF/PART/1", "loaded part", _oc_id(names[load["on"]]["id"])]
        # the table in Pa against s; both scales 1, so F(t) = f(t) (/PLOAD's Fscale_y and Ascale_x)
        s += ["/FUNCT/1", "load table"] + [_oc_number(t) + _oc_number(p) for t, p in table]
        s += ["/PLOAD/1", "pressure",
              _oc_id(1) + _oc_id(1) + "".join("0".rjust(10) for _ in range(4)) + _oc_number(1.0) + _oc_number(1.0)]
    for k, v in enumerate(velocities, start=1):
        # radioss120/LOADS/impvel.cfg, FORMAT radioss120 (l.222-242): funct_IDT, Dir, skew_ID blank, sensor_ID 0,
        # grnod_ID; then Scale_x and Scale_y 1, so v(t) = f(t); Tstart and Tstop blank, the solver's default
        s += [f"/FUNCT/{400 + k}", _oc_title(f"velocity table {k}")]
        s += [_oc_number(t) + _oc_number(u) for t, u in v["table"]]
        s += [f"/IMPVEL/{k}", _oc_title(f"velocity {v['set']}"),
              _oc_id(400 + k) + v["dir"].upper().rjust(10) + " " * 10 + "0".rjust(10) + _oc_id(set_ids[v["set"]]),
              _oc_number(1.0) + _oc_number(1.0)]
    for k, part in moving:
        # radioss2025/LOADS/inivel.cfg, FORMAT radioss2025: Vx, Vy, Vz, Gnod_id, Skew_id; then Tstart, sens_ID
        s += [f"/INIVEL/TRA/{k}", _oc_title(f"{part['name']} velocity"),
              "".join(_oc_number(v) for v in part["initial_velocity"]) + _oc_id(300 + k) + "0".rjust(10),
              _oc_number(0.0) + "0".rjust(10)]
    for k, c in enumerate(contacts, start=1):
        # radioss110/SETS/surf.cfg, FORMAT radioss110: /SURF/SEG rows seg_id, N1 to N4
        s += [f"/SURF/SEG/{200 + k}", _oc_title(f"{c['name']} main")]
        s += [_oc_id(j) + "".join(_oc_id(n) for n in seg) for j, seg in enumerate(c["main"], start=1)]
        # radioss2026/INTER/inter_type7.cfg, FORMAT radioss2026 (l.930-980): what R-855 does not name is written
        # blank, the solver's default; Ists blank (R-855); Fric 0
        s += [f"/INTER/TYPE7/{k}", _oc_title(c["name"]),
              _oc_id(set_ids[c["secondary"]]) + _oc_id(200 + k) + str(int(penalty["Istf"])).rjust(10)
              + "0".rjust(10) + str(int(penalty["Igap"])).rjust(10) + " " * 10 + "0".rjust(10)
              + str(int(penalty["Idel"])).rjust(10) + "0".rjust(10) + "0".rjust(10),
              "", "",
              _oc_number(positive(penalty["Stfac"])) + _oc_number(0.0) + _oc_number(positive(penalty["Gapmin"])),
              " " * 7 + "000" + " " * 20 + str(int(penalty["Inacti"])).rjust(10)
              + _oc_number(vis_s),
              ""]
    if history.get("sets"):
        s += ["/TH/NODE/1", "history", "".join(v.ljust(10) for v in history["vars"])]
        for key in history["sets"]:
            for nid in sorted(sets[key]):
                s.append(_oc_id(nid) + "0".rjust(10) + key)
    # radioss2025/OUTPUTBLOCK/th_part.cfg and radioss110/OUTPUTBLOCK/th_inter.cfg: a title, the variables ten to a
    # line in 10-wide fields, then the objects' ids ten to a line
    for k, (kind, keys, ids) in enumerate(
            (("PART", history.get("parts") or [], [names[p]["id"] for p in history.get("parts") or []]),
             ("INTER", history.get("contacts") or [],
              [[c["name"] for c in contacts].index(x) + 1 for x in history.get("contacts") or []])), start=2):
        if not keys:
            continue
        found = history.get("part_vars" if kind == "PART" else "contact_vars") or []
        if not found or any(not re.fullmatch(r"[A-Z|_]{1,10}", v) for v in found):
            raise ValueError(f"the {kind.lower()} history names its variables, up to 10 capitals each")
        s += [f"/TH/{kind}/{k}", "parts" if kind == "PART" else "contacts"]
        s += ["".join(v.ljust(10) for v in found[i:i + 10]) for i in range(0, len(found), 10)]
        s += ["".join(_oc_id(n) for n in ids[i:i + 10]) for i in range(0, len(ids), 10)]
    if history.get("bricks"):
        # radioss2025/OUTPUTBLOCK/th_bric.cfg, FORMAT radioss51 (l.231, l.270-278): a title, the variables ten to a
        # line in 10-wide cells, then one brick id a line. The names are the starter's (hm_read_thgrou.F l.416-420
        # at cb760c2: OFF, SX to SXZ, PLAS, TEMP, PLSR, DAMA among them)
        found = history.get("brick_vars") or []
        if not found or any(not re.fullmatch(r"[A-Z0-9]{1,10}", v) for v in found):
            raise ValueError("the brick history names its variables, up to 10 capitals or digits each")
        s += ["/TH/BRIC/4", "bricks"]
        s += ["".join(v.ljust(10) for v in found[i:i + 10]) for i in range(0, len(found), 10)]
        s += [_oc_id(eid) for eid in history["bricks"]]
    s += ["/END", ""]

    engines = []
    for n, upto in enumerate(stops + [end], start=1):
        e = ["#RADIOSS ENGINE", "# written by the app's OpenCourant bridge (stage 10, piece 2)",
             f"/RUN/{name}/{n}", format(upto, ".17g"), "/VERS/2026"]
        if "parith" in own:
            e += ["/PARITH/ON"]
        e += ["/TFILE/4", format(positive(times["history_every"]), ".17g"),
              "/ANIM/DT", "0 " + format(positive(times["fields_every"]), ".17g"), "/ANIM/VECT/DISP"]
        if anim_mass:
            # the nodes' and elements' masses in each ANIM file (S10B_PLAN_11 P-6): the keyword alone, read
            # by the engine's anim_dcod_key_0.F l.3025-3026 at cb760c2 (KEY2 'MASS' sets ANIM_M = 1); no CFG holds it
            e += ["/ANIM/MASS"]
        e += ["/DT", format(positive(times.get("step_scale", 0.9)), ".17g") + " 0"]
        for deletion in deletions if n > 1 else ():
            if deletion["at"] == stops[n - 2]:
                for word in ("BRICK", "SHELL"):
                    ids = [eid for eid in deletion["elements"] if kinds[eid] == word]
                    if ids:
                        e += [f"/DEL/{word}"] + ["".join(_oc_id(i) for i in ids[k:k + 10])
                                                 for k in range(0, len(ids), 10)]
        e += [f"/PRINT/-{int(times.get('print_every', 1000))}/55", ""]
        engines.append("\n".join(e))
    return name, "\n".join(s), engines


def opencourant_tables(csv_paths):
    """
    The rows of one run's th_to_csv tables, one per engine file, merged in time: {"time": [...], label: [...]}.

    Piece 3 (S10B_PLAN_7 (c)): a column is named by th_to_csv's own label, its words joined by one space ("bar1 VX",
    "contacts 1 bars var 32", read on the first contact run, 9 Dec; S10B_P3.md). A row is written per history
    interval or per cycle, whichever is longer, so the row count is not a schedule's. Refused: a table whose labels
    are not the first's, two columns with one label, a short row, a time going back, a row at a time already held
    that differs from it, a value that is not finite.
    """
    import csv
    labels, rows = None, []
    for csv_path in csv_paths:
        with open(csv_path, encoding="utf-8", errors="replace", newline="") as handle:
            table = list(csv.reader(handle))
        if not table or table[0][0].strip().strip('"') != "time":
            raise ValueError(f"{Path(csv_path).name} is not a th_to_csv table (no 'time' column first)")
        head = [" ".join(h.strip().strip('"').split()) for h in table[0]]
        if labels is None:
            labels = head
            if len(set(labels)) != len(labels):
                raise ValueError(f"{Path(csv_path).name}: two columns share a label")
        elif head != labels:
            raise ValueError(f"{Path(csv_path).name}'s columns are not the first table's")
        for row in table[1:]:
            values = [float(x) for x in row]
            if len(values) != len(labels):
                raise ValueError(f"{Path(csv_path).name}: a row holds {len(values)} values, not {len(labels)}")
            if not all(math.isfinite(v) for v in values):
                raise ValueError(f"{Path(csv_path).name}: a value at t = {values[0]!r} is not finite")
            if rows and values[0] < rows[-1][0]:
                raise ValueError(f"{Path(csv_path).name}: the time goes back at {values[0]!r}")
            if rows and values[0] == rows[-1][0]:
                if values != rows[-1]:
                    raise ValueError(f"{Path(csv_path).name}: two rows at t = {values[0]!r} differ")
                continue
            rows.append(values)
    if not rows:
        raise ValueError("the tables hold no row")
    return {label: [row[k] for row in rows] for k, label in enumerate(labels)}


def opencourant_history(csv_path, title, node_ids, expected_rows):
    """
    The time history the build's th_to_csv writes, for the nodes asked: {"time": [...], node_id: [...]}.

    th_to_csv labels a node's columns "<title> <node id> <name> var <k>", one column per variable asked, in the
    order the deck asked them (read on piece 1's T01, 9 Dec; S10B_P2.md). One variable is asked per node here, so a
    node is one column. Refused: a node with no column or with two, a row count not the schedule's, a value that
    is not finite.
    """
    import csv
    with open(csv_path, encoding="utf-8", errors="replace", newline="") as handle:
        rows = list(csv.reader(handle))
    if not rows or rows[0][0].strip().strip('"') != "time":
        raise ValueError(f"{Path(csv_path).name} is not a th_to_csv table (no 'time' column first)")
    header = [h.split() for h in rows[0]]
    body = rows[1:]
    if len(body) != expected_rows:
        raise ValueError(f"{Path(csv_path).name} holds {len(body)} rows, not the schedule's {expected_rows}")
    out = {"time": [float(r[0]) for r in body]}
    for nid in node_ids:
        where = [k for k, h in enumerate(header) if len(h) >= 4 and h[0] == title and h[1] == str(nid)]
        if len(where) != 1:
            raise ValueError(f"{Path(csv_path).name} has {len(where)} columns for node {nid}, not 1")
        out[nid] = [float(r[where[0]]) for r in body]
    for key, values in out.items():
        if not all(math.isfinite(v) for v in values):
            raise ValueError(f"{Path(csv_path).name}: a value of {key} is not finite")
    return out


# Stage 10, piece 4 (S10B_PLAN_8, its ERRATUM_1, Gate's R-922 to R-933): the engine's own ANIM files, read here at their
# single precision, by the layout of the build's converter anim_to_vtk (OpenCourant/Tools at 4e52942e19,
# output_converters/anim_to_vtk/src/anim_to_vtk.cpp, MIT; "the converter" below, each read by its line there).
OPENCOURANT_ANIM_MAGIC = 21548          # 0x542c: the converter's FASTMAGI10 (l.56); genani.F l.1127 at cb760c2
# How far outside a cell's reference square or cube a probe still counts as inside it, and how far from a shell's
# surface, over the cell's diagonal, a place still counts as on it (R-926: the inverse map's tolerance, stated).
OPENCOURANT_PROBE_INSIDE = 1e-9
OPENCOURANT_PROBE_SURFACE = 1e-6
# Corners in the reference square or cube, in the engine's corner order. The converter hands a brick's eight corners
# to VTK's hexahedron in that order (l.1055-1063) and a facet's four to VTK's quad (l.1030-1034).
_OC_QUAD = ((-1, -1), (1, -1), (1, 1), (-1, 1))
_OC_BRICK = ((-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1))
# A whole face: a quad's edge, a brick's quadrilateral face (R-930).
_OC_QUAD_FACES = ((0, 1), (1, 2), (2, 3), (3, 0))
_OC_BRICK_FACES = ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))


def opencourant_anim(path):
    """
    One ANIM file of the engine, as far as piece 4 reads it: {"time", "node_ids", "points", "vectors", "facets",
    "bricks"}, each kind of element {"ids", "parts", "cells", "active"}, cells by position in "points".

    The engine writes one file per output time (genani.F at cb760c2), big-endian (the converter swaps every read,
    l.121-139).
    In the converter's order:
    - magic (l.310); the time, a 4-byte real (l.316; genani.F l.1130); three 81-byte texts (l.317-319); ten flags
      (l.331) and eight counts: nodes, facets, parts, nodal scalars, facet scalars, vectors, tensors, skews (l.335-342);
    - 6 two-byte values a skew (l.344-349); 3 reals a node (l.358-359);
    - a facet's 4 corners, positions into the nodes (l.361-365), then one byte a facet, the deleted flag (l.369-370);
    - per part the index past its last facet (l.380-383, l.1213-1214) and a 50-byte text whose leading integer the
      converter prints as the part id (l.386-391, l.1215);
    - 3 two-byte normals a node (l.395-397); the scalars' 81-byte texts and values (l.404-422); the vectors' texts and
      3 reals a node (l.427-439); the tensors' texts and 3 reals a facet (l.442-456); the masses if flagA[0] is 1
      (l.460-466); the node and element ids if flagA[1] (l.470-476); 3 integers a part if flagA[4] (l.480-490);
    - if flagA[2], the bricks: 4 counts (l.497-500), 8 corners a brick (l.512-513), one byte a brick (l.519-520),
      parts as above (l.538-546), scalars (l.550-562), tensors of 6 reals (l.566-579), masses (l.582-585), ids
      (l.588-591), 3 integers a part (l.595-607). Nothing after the bricks is read.
    The deleted flag is the engine's NINT(MIN(OFF,1)): 1 an active element, 0 a deleted one (anioffc.F l.145, l.149,
    l.176; bricks anioff6.F l.125, l.168). Where OFF is negative the engine writes a negative byte, and the converter
    prints it as 0 (l.1239-1251, "== true"); here any byte but 0 and 1 is refused by element, byte and time (R-931). A
    brick of material law 0 or 13 is always written 1 (anioff6.F l.116-120; R-932). The time is the engine's step at
    the first cycle at or after each /ANIM/DT multiple, not the multiple (S10B_PLAN_8 (a)).
    Refused besides: another magic; a file without ids (flagA[1]); 1D elements (flagA[3]) or SPH (flagA[7]), not read
    here; a count that runs past the file's end; a node or element id given twice; a corner outside the nodes; a facet
    or a brick whose corners repeat, named by element and corner node ids (the converter prints such a facet as a
    triangle, VTK type 5, l.1084-1086, and such a brick as a tetrahedron, l.1036-1050: shapes not read here; R-935).
    """
    import struct
    path = Path(path)
    data = path.read_bytes()
    at = [0]

    def take(fmt, count, what):
        size = struct.calcsize(">" + fmt) * count
        if count < 0 or at[0] + size > len(data):
            raise ValueError(f"{path.name}: {what} runs past the file's end ({len(data)} B)")
        values = struct.unpack(f">{count}{fmt}", data[at[0]:at[0] + size])
        at[0] += size
        return values

    def text(width, what):
        raw = bytes(take("B", width, what))
        return raw.split(b"\0")[0].decode("ascii", "replace").strip()

    magic, = take("i", 1, "the magic number")
    if magic != OPENCOURANT_ANIM_MAGIC:
        raise ValueError(f"{path.name}: magic {magic}, not an ANIM file's {OPENCOURANT_ANIM_MAGIC}")
    time_, = take("f", 1, "the time")
    for k in range(3):
        text(81, "the head's texts")
    flags = take("i", 10, "the flags")
    nodes, facets, parts, funcs, efuncs, vects, tens, skews = take("i", 8, "the counts")
    if not flags[1]:
        raise ValueError(f"{path.name} holds no node or element ids (its second flag is 0)")
    if flags[3] or flags[7]:
        raise ValueError(f"{path.name} holds {'1D elements' if flags[3] else 'SPH particles'}, which are not read here")
    take("H", 6 * skews, "the skews")
    flat = take("f", 3 * nodes, "the coordinates")
    points = [flat[3 * i:3 * i + 3] for i in range(nodes)]
    facet_cells = take("i", 4 * facets, "the facets' corners")
    facet_flags = take("b", facets, "the facets' deleted flags")
    facet_ends = take("i", parts, "the facet parts")
    facet_texts = [text(50, "the facet parts' texts") for _ in range(parts)]
    take("H", 3 * nodes, "the normals")
    for _ in range(funcs + efuncs):
        text(81, "the scalars' texts")
    take("f", nodes * funcs + facets * efuncs, "the scalars")
    names = [text(81, "the vectors' texts") for _ in range(vects)]
    flat = take("f", 3 * nodes * vects, "the vectors")
    vectors = {name: [flat[3 * (k * nodes + i):3 * (k * nodes + i) + 3] for i in range(nodes)]
               for k, name in enumerate(names)}
    for _ in range(tens):
        text(81, "the tensors' texts")
    take("f", 3 * facets * tens, "the tensors")
    if flags[0] == 1:
        take("f", facets + nodes, "the masses")
    node_ids = take("i", nodes, "the node ids")
    facet_ids = take("i", facets, "the facet ids")
    if flags[4]:
        take("i", 3 * parts, "the facet parts' hierarchy")
    bricks = {"ids": (), "parts": (), "cells": (), "flags": ()}
    if flags[2]:
        count, bparts, befuncs, btens = take("i", 4, "the brick counts")
        cells = take("i", 8 * count, "the bricks' corners")
        bflags = take("b", count, "the bricks' deleted flags")
        ends = take("i", bparts, "the brick parts")
        btexts = [text(50, "the brick parts' texts") for _ in range(bparts)]
        for _ in range(befuncs):
            text(81, "the brick scalars' texts")
        take("f", befuncs * count, "the brick scalars")
        for _ in range(btens):
            text(81, "the brick tensors' texts")
        take("f", 6 * btens * count, "the brick tensors")
        if flags[0] == 1:
            take("f", count, "the brick masses")
        ids = take("i", count, "the brick ids")
        if flags[4]:
            take("i", 3 * bparts, "the brick parts' hierarchy")
        bricks = {"ids": ids, "parts": _oc_parts(path, ends, btexts, count), "cells": cells, "flags": bflags}
    out = {"time": float(time_), "node_ids": tuple(node_ids), "points": tuple(tuple(p) for p in points),
           "vectors": vectors}
    if len(set(node_ids)) != nodes:
        raise ValueError(f"{path.name}: a node id is given twice")
    for kind, corners, block in (("facets", 4, {"ids": facet_ids, "parts": _oc_parts(path, facet_ends, facet_texts,
                                                                                     facets),
                                                "cells": facet_cells, "flags": facet_flags}),
                                 ("bricks", 8, bricks)):
        ids = tuple(block["ids"])
        if len(set(ids)) != len(ids):
            raise ValueError(f"{path.name}: an element id among the {kind} is given twice")
        cells = tuple(tuple(block["cells"][corners * k:corners * k + corners]) for k in range(len(ids)))
        for eid, cell in zip(ids, cells):
            if any(not 0 <= i < nodes for i in cell):
                raise ValueError(f"{path.name}: element {eid} names a corner outside the file's {nodes} nodes")
            if len(set(cell)) != corners:
                raise ValueError(f"{path.name}: {kind[:-1]} {eid} repeats a corner (nodes "
                                 f"{', '.join(str(node_ids[i]) for i in cell)}), a shape not read here")
        active = []
        for eid, byte in zip(ids, block["flags"]):
            if byte not in (0, 1):
                raise ValueError(
                    f"{path.name}: element {eid} at t = {time_!r} has the deleted flag byte {byte}, neither 1 "
                    f"(active) nor 0 (deleted). The engine writes NINT(MIN(OFF,1)), negative where OFF is; the "
                    f"converter prints such a byte as 0. Refused, not read as either (R-931)")
            active.append(byte == 1)
        out[kind] = {"ids": ids, "parts": tuple(block["parts"]), "cells": cells, "active": tuple(active)}
    return out


def _oc_parts(path, ends, texts, count):
    """Each element's part id: the converter's rule, a part running to the index its entry holds (l.1211-1216), the
    id the leading integer of its text (atoi). No parts: 0 for each, as the converter prints for 1D (l.1206-1208)."""
    if not ends:
        return (0,) * count
    out, part = [], 0
    for k in range(count):
        while part < len(ends) and k >= ends[part]:
            part += 1
        if part >= len(ends):
            raise ValueError(f"{Path(path).name}: element {k} lies past its parts' last index {ends[-1]}")
        match = re.match(r"\s*[-+]?\d+", texts[part])
        out.append(int(match.group()) if match else 0)
    return tuple(out)


def _oc_quad_area(p):
    """Half the length of the cross product of a quad's diagonals (R-924): its area if its corners lie in one plane;
    for a warped quad, the area of its projection on the plane both diagonals are parallel to."""
    d1 = [p[2][k] - p[0][k] for k in range(3)]
    d2 = [p[3][k] - p[1][k] for k in range(3)]
    cross = (d1[1] * d2[2] - d1[2] * d2[1], d1[2] * d2[0] - d1[0] * d2[2], d1[0] * d2[1] - d1[1] * d2[0])
    return 0.5 * math.sqrt(sum(c * c for c in cross))


def _oc_brick_jacobian(p, xi):
    """J of the trilinear brick at reference point xi: J[row][col] = d(x, y, z)[row] / d(xi, eta, zeta)[col]."""
    j = [[0.0] * 3 for _ in range(3)]
    for corner, s in zip(p, _OC_BRICK):
        f = [1 + s[k] * xi[k] for k in range(3)]
        grads = (s[0] * f[1] * f[2] / 8, s[1] * f[0] * f[2] / 8, s[2] * f[0] * f[1] / 8)
        for row in range(3):
            for col in range(3):
                j[row][col] += corner[row] * grads[col]
    return j


def _oc_det(m):
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))


def _oc_brick_volume(p, points=2):
    """
    A trilinear brick's volume: det J integrated over the reference cube by Gauss points, 2 a direction (R-929).

    Each entry of J's column d/dxi is of degree 0 in xi and at most 1 in eta and zeta, and so round the columns; a term
    of det J takes one entry from each column, so det J is of degree at most 2 in each coordinate, and 2-point Gauss is
    exact to degree 3: the volume is exact to rounding. `points` 3 is the test's second count, not a rule.
    """
    if points == 2:
        rule = ((-1 / math.sqrt(3), 1.0), (1 / math.sqrt(3), 1.0))
    else:
        rule = ((-math.sqrt(0.6), 5 / 9), (0.0, 8 / 9), (math.sqrt(0.6), 5 / 9))
    return math.fsum(wa * wb * wc * _oc_det(_oc_brick_jacobian(p, (a, b, c)))
                     for a, wa in rule for b, wb in rule for c, wc in rule)


def _oc_shape(kind, xi):
    if kind == "quad":
        return [(1 + s[0] * xi[0]) * (1 + s[1] * xi[1]) / 4 for s in _OC_QUAD]
    return [(1 + s[0] * xi[0]) * (1 + s[1] * xi[1]) * (1 + s[2] * xi[2]) / 8 for s in _OC_BRICK]


def _oc_solve(m, r):
    """m x = r for a 2 x 2 or 3 x 3 m, by Cramer's rule; None where m is singular."""
    if len(m) == 2:
        det = m[0][0] * m[1][1] - m[0][1] * m[1][0]
        if det == 0:
            return None
        return [(r[0] * m[1][1] - m[0][1] * r[1]) / det, (m[0][0] * r[1] - r[0] * m[1][0]) / det]
    det = _oc_det(m)
    if det == 0:
        return None
    out = []
    for col in range(3):
        swapped = [[r[row] if c == col else m[row][c] for c in range(3)] for row in range(3)]
        out.append(_oc_det(swapped) / det)
    return out


def _oc_locate(kind, corners, place):
    """The reference point of `place` in one cell, or None: Newton's method on the map (a brick) or on the squared
    distance to the surface (a quad, Gauss-Newton), from the centre, to a step under 1e-12; inside if every reference
    coordinate is within 1 + OPENCOURANT_PROBE_INSIDE and, for a brick, the map lands within that share of the cell's
    diagonal of the place, for a quad within OPENCOURANT_PROBE_SURFACE of it."""
    lo = [min(c[k] for c in corners) for k in range(3)]
    hi = [max(c[k] for c in corners) for k in range(3)]
    size = math.sqrt(sum((hi[k] - lo[k]) ** 2 for k in range(3)))
    slack = OPENCOURANT_PROBE_SURFACE * size if kind == "quad" else OPENCOURANT_PROBE_INSIDE * size
    if any(place[k] < lo[k] - slack or place[k] > hi[k] + slack for k in range(3)):
        return None
    xi = [0.0, 0.0] if kind == "quad" else [0.0, 0.0, 0.0]
    for _ in range(50):
        shape = _oc_shape(kind, xi)
        at = [sum(n * c[k] for n, c in zip(shape, corners)) for k in range(3)]
        r = [place[k] - at[k] for k in range(3)]
        if kind == "quad":
            ds = [[s[0] * (1 + s[1] * xi[1]) / 4 for s in _OC_QUAD], [s[1] * (1 + s[0] * xi[0]) / 4 for s in _OC_QUAD]]
            cols = [[sum(d * c[k] for d, c in zip(ds[j], corners)) for k in range(3)] for j in range(2)]
            m = [[sum(cols[a][k] * cols[b][k] for k in range(3)) for b in range(2)] for a in range(2)]
            step = _oc_solve(m, [sum(cols[a][k] * r[k] for k in range(3)) for a in range(2)])
        else:
            step = _oc_solve(_oc_brick_jacobian(corners, xi), r)
        if step is None:
            return None
        xi = [x + d for x, d in zip(xi, step)]
        if max(abs(d) for d in step) < 1e-12:
            break
    else:
        return None
    shape = _oc_shape(kind, xi)
    miss = math.sqrt(sum((place[k] - sum(n * c[k] for n, c in zip(shape, corners))) ** 2 for k in range(3)))
    if miss > slack or any(abs(x) > 1 + OPENCOURANT_PROBE_INSIDE for x in xi):
        return None
    return xi


class OpenCourantUnavailable:
    """A probe's answer where the material is gone: the place lies in a deleted element, in no active one, at that
    time (S10B_PLAN_8, R-926). Not a number, and not to be read as one."""

    __slots__ = ("element", "time", "place")

    def __init__(self, element, time, place):
        self.element, self.time, self.place = element, time, tuple(place)

    def __repr__(self):
        return (f"unavailable: ({', '.join(format(c, '.6g') for c in self.place)}) m lies in element {self.element}, "
                f"deleted at t = {self.time!r} s")

    __str__ = __repr__


def _oc_components(cells, keys):
    """Components of `cells` ({element id: node ids}) joined where two share a key their `keys` give (union-find),
    each {smallest element id: sorted element ids}."""
    parent = {e: e for e in cells}

    def root(e):
        while parent[e] != e:
            parent[e] = parent[parent[e]]
            e = parent[e]
        return e

    seen = {}
    for eid in sorted(cells):
        for key in keys(cells[eid]):
            other = seen.setdefault(key, eid)
            a, b = root(eid), root(other)
            if a != b:
                parent[max(a, b)] = min(a, b)
    out = {}
    for eid in sorted(cells):
        out.setdefault(root(eid), []).append(eid)
    return {min(members): members for members in out.values()}


class OpenCourantConfiguration:
    """
    The body at one output time of the engine (S10B_PLAN_8 (b), R-922 to R-926):

    time        the file's own, single precision
    kind        "quad" (facets) or "hexahedron" (bricks); one kind a configuration, as a Mesh holds one cell type
    mesh        a g4meshfield.Mesh of the active cells and the points they use, measures stated by the rules of
                _oc_quad_area and _oc_brick_volume (R-924); None where no cell is active
    point_ids   the node id at each of the mesh's points; cell_ids, cell_parts the element and part id of each cell
    corners     every element's corners by node id, active or deleted
    places      every node's coordinates; displacement every node's, where the file holds the vector
    deleted     the deleted elements' ids
    unused      the node ids no active cell uses (R-922): not in the mesh, which refuses a point no cell uses
                (g4meshfield.py l.482-497), and kept here with their places
    fragments   the components of the active elements, two joined when they share a node (R-925), each named by its
                smallest element id: {name: element ids}
    pinches     where a fragment holds two or more components joined by whole faces (a quad's edge, a brick's face;
                R-930): [{"fragment", "faces": the face-joined components' names, "nodes": the node ids shared across
                them}]. A pinch does not split a fragment.
    """

    def __init__(self, anim, geometry, frame="body"):
        from g4meshfield import Mesh
        facets, bricks = anim["facets"], anim["bricks"]
        if facets["ids"] and bricks["ids"]:
            raise ValueError("the file holds both facets and bricks; a configuration holds one kind, as a mesh holds "
                             "one cell type")
        block = facets if facets["ids"] else bricks
        if not block["ids"]:
            raise ValueError("the file holds no element")
        self.time = anim["time"]
        self.kind = "quad" if block is facets else "hexahedron"
        self.geometry, self.frame = geometry, frame
        ids = anim["node_ids"]
        self.places = dict(zip(ids, anim["points"]))
        shift = anim["vectors"].get("Displacement")
        self.displacement = dict(zip(ids, shift)) if shift is not None else {}
        self.corners = {eid: tuple(ids[i] for i in cell) for eid, cell in zip(block["ids"], block["cells"])}
        parts = dict(zip(block["ids"], block["parts"]))
        active = [eid for eid, on in zip(block["ids"], block["active"]) if on]
        self.deleted = tuple(eid for eid, on in zip(block["ids"], block["active"]) if not on)
        held = {nid for eid in active for nid in self.corners[eid]}
        used = [nid for nid in ids if nid in held]
        self.unused = tuple(nid for nid in ids if nid not in held)
        self.point_ids = tuple(used)
        self.cell_ids = tuple(active)
        self.cell_parts = tuple(parts[eid] for eid in active)
        measure = _oc_quad_area if self.kind == "quad" else _oc_brick_volume
        measures = []
        for eid in active:
            m = measure([self.places[n] for n in self.corners[eid]])
            if not m > 0:
                raise ValueError(f"element {eid} at t = {self.time!r} encloses {m!r}: its corners are flat or turned "
                                 f"inside out")
            measures.append(m)
        self.mesh = None
        if active:
            position = {nid: k for k, nid in enumerate(used)}
            self.mesh = Mesh(geometry, frame, [self.places[n] for n in used], self.kind,
                             [[position[n] for n in self.corners[eid]] for eid in active], measures,
                             "face" if self.kind == "quad" else "body", name=f"{geometry} at t = {self.time!r} s")
            problems = self.mesh.problems(f"{geometry} at t = {self.time!r} s")
            if problems:
                raise ValueError("; ".join(problems))
        live = {eid: self.corners[eid] for eid in active}
        self.fragments = _oc_components(live, lambda nodes: nodes)
        faces = _OC_QUAD_FACES if self.kind == "quad" else _OC_BRICK_FACES
        joined = _oc_components(live, lambda nodes: [frozenset(nodes[i] for i in f) for f in faces])
        self.pinches = []
        for name, members in self.fragments.items():
            inside = sorted(f for f, m in joined.items() if m[0] in set(members))
            if len(inside) > 1:
                owner = {}
                for f in inside:
                    for eid in joined[f]:
                        for nid in live[eid]:
                            owner.setdefault(nid, set()).add(f)
                self.pinches.append({"fragment": name, "faces": inside,
                                     "nodes": sorted(n for n, fs in owner.items() if len(fs) > 1)})

    def probe(self, place, values):
        """
        The value at `place` (metres, this configuration's frame) of a field given at the nodes, `values`
        {node id: number}, by the cell's own shape functions (bilinear on a quad, trilinear on a brick) at the
        reference point the inverse map finds (_oc_locate, its tolerances stated there; R-926). An active cell holding
        the place answers first. A place in a deleted element and in no active one answers OpenCourantUnavailable,
        naming the element and the time. A place in no element is refused, as a probe outside a body is
        (g4reduce._probe).
        """
        place = tuple(float(c) for c in place)
        for eid in self.cell_ids:
            xi = _oc_locate(self.kind, [self.places[n] for n in self.corners[eid]], place)
            if xi is not None:
                missing = [n for n in self.corners[eid] if n not in values]
                if missing:
                    raise ValueError(f"the field has no value at node {missing[0]}, a corner of element {eid}")
                return math.fsum(s * float(values[n]) for s, n in zip(_oc_shape(self.kind, xi), self.corners[eid]))
        for eid in self.deleted:
            if _oc_locate(self.kind, [self.places[n] for n in self.corners[eid]], place) is not None:
                return OpenCourantUnavailable(eid, self.time, place)
        raise ValueError(f"({', '.join(format(c, '.6g') for c in place)}) m is in no element of {self.geometry} at "
                         f"t = {self.time!r} s, so it is not in the body. A probe reads the field where it was "
                         f"computed. Coordinates are in the {self.frame!r} frame, in metres.")


def opencourant_frames(paths, geometry, frame="body"):
    """
    The configurations of one run in time, one at a time (S10B_PLAN_11): each ANIM file in `paths` is
    read, checked and yielded before the next is read, so a caller that keeps only what it reports holds the first
    configuration and the one before, not the run (the 0.75 mm plate's 81 frames held 8.29e9 B, P5_PLATE_MEM_DIAG.txt).
    Refused, as opencourant_series refuses: no file; a time that does not increase; a node id set or an element's
    corners (by node id) that differ from the first file's.
    """
    if not paths:
        raise ValueError("no ANIM file was given")
    first = before = None
    for p in paths:
        c = OpenCourantConfiguration(opencourant_anim(p), geometry, frame)
        if first is None:
            first = c
        if before is not None and not c.time > before.time:
            raise ValueError(f"the time does not increase: t = {c.time!r} s after t = {before.time!r} s")
        if set(c.places) != set(first.places):
            raise ValueError(f"the node ids at t = {c.time!r} s are not the first time's")
        if c.corners != first.corners:
            moved = next(e for e in sorted(set(c.corners) | set(first.corners))
                         if c.corners.get(e) != first.corners.get(e))
            raise ValueError(f"element {moved} at t = {c.time!r} s does not name the first time's corners")
        yield c
        before = c


def opencourant_series(paths, geometry, frame="body"):
    """
    The configurations of one run in time (S10B_PLAN_8, R-922 to R-926): {"configurations", "changes", "origins"}.

    `paths` are the run's ANIM files (A001, A002, ... in the order given). Refused: a time that does not increase, a
    node id set or an element's corners (by node id) that differ from the first file's - the ids are the engine's
    own, and stable is checked, not assumed. "changes" per later time: the elements gone from active to deleted, and
    from deleted to active, by id. "origins" per time: each fragment's name to the names of the first time's fragments
    holding its elements, which is how a fragment at a later time is tied to the body it came from. The list over
    opencourant_frames, which reads and checks each file; its result is the one it was before.
    """
    configurations = list(opencourant_frames(paths, geometry, frame))
    first = configurations[0]
    changes, origins = [], []
    for k, c in enumerate(configurations):
        if k:
            before, now = set(configurations[k - 1].deleted), set(c.deleted)
            changes.append({"time": c.time, "deleted": sorted(now - before), "restored": sorted(before - now)})
        home = {e: name for name, members in first.fragments.items() for e in members}
        origins.append({name: sorted({home[e] for e in members if e in home})
                        for name, members in c.fragments.items()})
    return {"configurations": configurations, "changes": changes, "origins": origins}


def opencourant_threads(options):
    """The engine's thread count: the connection's threads, 1 when it states none, so a connection, request or
    reference written before the option runs as it did. A whole number from 1 to this machine's processors
    (os.cpu_count()); anything else is refused by name before any program starts. It goes to the engine's -nt
    alone: the starter keeps one domain (-np 1)."""
    threads = whole_setting("threads", options.get("threads", 1))
    most = os.cpu_count() or 1
    if not 1 <= threads <= most:
        raise ValueError(f"threads is {threads}: state a whole number from 1 to {most}, this machine's processors")
    return threads


def opencourant_engine_command(build, name, n, threads=1):
    """The engine's command for the deck name's engine file n, on threads threads."""
    return [os.path.join(build, *OPENCOURANT_ENGINE.split("/")), "-i", f"{name}_{n:04d}.rad", "-nt", str(threads)]


@solver(OpenCourantAdapter)
def solve_opencourant(request, options, folder):
    """
    Write the model's deck, run the starter and the engine, and read back the history of the nodes it names.

    Stage 10, piece 2. Each program runs through run_command (shell=False, a timeout, the solver's own environment).
    The run folder keeps the deck, the listings, the restart, the ANIM and T01 files and the converted table.
    """
    model = json.loads(Path(options["model"]).read_text(encoding="utf-8"))
    build = str(options["build"])
    for part in (OPENCOURANT_STARTER, OPENCOURANT_ENGINE, OPENCOURANT_TH_TO_CSV):
        if not os.path.isfile(os.path.join(build, *part.split("/"))):
            raise ValueError(f"OpenCourant is not runnable here: no {part} under {build}")
    name, starter_text, engine_texts = opencourant_deck(model)
    folder = Path(folder)
    (folder / f"{name}_0000.rad").write_text(starter_text, encoding="utf-8")
    for n, text in enumerate(engine_texts, start=1):
        (folder / f"{name}_{n:04d}.rad").write_text(text, encoding="utf-8")
    env = opencourant_env(build)
    timeout = positive(options.get("timeout", 600))
    threads = opencourant_threads(options)
    run_command([os.path.join(build, *OPENCOURANT_STARTER.split("/")), "-i", f"{name}_0000.rad", "-np", "1"],
                str(folder), timeout, env)
    if not list(folder.glob(f"{name}_0000_*.rst")):
        raise RuntimeError(f"the starter wrote no restart file; see {folder / (name + '_0000.out')}")
    # one engine per engine file, each on one thread (S10B_PLAN_7 (b), R-851); file n continues from n-1's restart
    # the thread count is the connection's threads, one unless it states another (opencourant_threads)
    for n in range(1, len(engine_texts) + 1):
        run_command(opencourant_engine_command(build, name, n, threads), str(folder), timeout, env)
        if not (folder / f"{name}T{n:02d}").is_file():
            raise RuntimeError(f"the engine wrote no time history; see {folder / f'{name}_{n:04d}.out'}")
        run_command([os.path.join(build, *OPENCOURANT_TH_TO_CSV.split("/")), f"{name}T{n:02d}"], str(folder),
                    timeout, env)
    every = positive(model["times"]["history_every"])
    expected = int(math.floor(positive(model["times"]["end"]) / every + 1e-9)) + 1
    ids = [nid for key in model["history"].get("sets") or [] for nid in sorted(model["node_sets"][key])]
    if model["history"].get("parts") or model["history"].get("contacts") or model["history"].get("bricks"):
        # piece 3 (piece 5's bricks too): every column of every engine file's table, by its label (opencourant_tables)
        history = opencourant_tables([folder / f"{name}T{n:02d}.csv" for n in range(1, len(engine_texts) + 1)])
        expected = len(history["time"])
    else:
        history = opencourant_history(folder / f"{name}T01.csv", "history", ids, expected)
    return {"values": {}, "history": {str(k): v for k, v in history.items()}, "run_folder": str(folder),
            "provenance": {"solver": "OpenCourant", "build": build},
            "log": [f"OpenCourant on the model {name}: {len(model['nodes'])} nodes, "
                    f"{sum(len(p['elements']) for p in model['parts'])} elements in {len(model['parts'])} part(s), "
                    f"{len(engine_texts)} engine file(s); history of {len(ids)} node(s), {expected} rows; "
                    f"run folder {folder}"]}


def main(path):
    global _deadline
    path = Path(path).resolve()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        _deadline = time.monotonic() + positive(payload["options"].get("timeout", 600)) - 10
        bridge = NATIVE[payload["engine"]]
        if bridge.SOLVE is None:
            raise ValueError(f"{bridge.ID} has no solver attached")
        request = g4wire.hydrate(payload["request"], path.parent, "the request")
        result = bridge.SOLVE(request, payload["options"], path.parent)
        result = g4wire.dehydrate(result, str(path.parent / "response.vtkhdf"))
    except Exception as error:
        result = {"errors": [f"{type(error).__name__}: {error}"]}
    finally:
        _deadline = None
    result["protocol"] = "g4exchange/1"
    (path.parent / "response.json").write_text(json.dumps(result, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
