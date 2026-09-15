"""Native solver bridges. Optional Python packages run in an isolated worker.

Mesh solvers consume an explicitly supplied reference case, never an invented
mesh or boundary condition. Each invocation gets a fresh output directory.
"""
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

from g4engine import Adapter, Response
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


def run_command(argv, cwd, timeout):
    if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv):
        raise ValueError("executable arguments must be a nonempty JSON array of strings")
    timeout = positive(timeout)
    if _deadline is not None:
        timeout = min(timeout, _deadline - time.monotonic())
        if timeout <= 0:
            raise TimeoutError("solver invocation exhausted the worker time budget")
    done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True,
                          timeout=timeout, shell=False)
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
        if options.get("foam_bashrc"):
            argv += ["--entrypoint", "/bin/bash", options["image"], "-c",
                     sourced_command(options["foam_bashrc"],
                                     [options.get("container_python", "python3"),
                                      "/app/g4native.py", "/work/request.json"])]
        else:
            argv += ["--entrypoint", options.get("container_python", "python3"),
                     options["image"], "/app/g4native.py", "/work/request.json"]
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
        if options.get("foam_bashrc"):
            argv += ["/bin/bash", "-c",
                     sourced_command(options["foam_bashrc"], [python] + list(run))]
        else:
            argv += [python] + list(run)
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
        return ([options.get("python", sys.executable),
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
            for key in self.REQUIRED:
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
            if self.MODULE:
                # Asked wherever the worker will actually run. A container is
                # taken on trust because starting one to check costs as much as
                # the run; WSL is cheap to ask, so it is asked.
                probe = None
                if runtime == "native":
                    probe = [python, "-c", f"import {self.MODULE}"]
                elif runtime == "wsl":
                    probe = self.wsl_command(
                        options, run=["-c", f"import {self.MODULE}"])[0]
                if probe is not None:
                    done = subprocess.run(probe, capture_output=True, text=True,
                                          timeout=60)
                    if done.returncode:
                        where = python if runtime == "native" else "the WSL distribution"
                        return False, (f"{self.MODULE} unavailable in {where}: "
                                       f"{(done.stderr or '')[-300:]}")
            if self.REFERENCE_CASE:
                if not options.get("fixed_geometry"):
                    return False, "reference-case bridge requires fixed_geometry=true"
                for key in self.REFERENCE:
                    if not options.get(key):
                        continue
                    if foreign and foreign_path(options[key]):
                        continue    # inside the distribution or the image
                    if not Path(options[key]).exists():
                        return False, f"supply an existing {key} in the connection JSON"
            executable = options.get("executable", self.EXECUTABLE)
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

    def prepare(self, ctx=None):
        self._geometry = None
        self._composition = None
        super().prepare(ctx)

    def evaluate(self, request, ctx=None):
        container_name = None
        options = {}
        try:
            options = self.options()
            if self.REFERENCE_CASE:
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
            payload = {"engine": self.ID, "options": worker_options, "request": request.to_dict()}
            (folder / "request.json").write_text(json.dumps(payload, allow_nan=False), encoding="utf-8")
            done = subprocess.run(argv, capture_output=True, text=True,
                                  timeout=positive(options.get("timeout", 600)), shell=False)
            (folder / "worker.log").write_text(done.stdout + done.stderr, encoding="utf-8")
            if done.returncode:
                raise RuntimeError(f"worker failed ({done.returncode}); see {folder / 'worker.log'}")
            response = Response.from_dict(json.loads((folder / "response.json").read_text(encoding="utf-8")))
            response.errors = response.validate(request.wants)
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


class OpenMCAdapter(NativeAdapter):
    ID, LABEL, MODULE = "openmc", "OpenMC transport on a reference model", "openmc"
    # activity and decay_heat come from a depletion run rather than a
    # statepoint; the connection's `depletion` block is what selects that path.
    PRODUCES = ("k_eff", "neutron_flux", "heat_source", "power_density",
                "activity", "decay_heat")
    NEEDS = ("temperature",)
    REQUIRED = ("model", "regions", "source_rate")
    REFERENCE = ("model", "cross_sections")
    EXECUTABLE = "openmc"
    REFERENCE_CASE = True
    TRACKS_DENSITY = True   # materials are rebuilt from the live density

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

    def mesh_outputs(self):
        """What the connection tallies over a mesh, for any of its bodies."""
        try:
            regions = self.options().get("regions") or {}
        except Exception:
            return ()
        return tuple(sorted({quantity for entry in regions.values()
                             if isinstance(entry, dict)
                             for quantity in (entry.get("meshes") or {})}))


class CalculixAdapter(NativeAdapter):
    ID, LABEL = "calculix", "CalculiX reference mesh"
    ALIASES = ("fem",)
    PRODUCES = ("stress_vm", "strain", "displacement", "temperature")
    NEEDS = ("temperature",)
    REQUIRED = ("case", "outputs")
    REFERENCE = ("case",)
    EXECUTABLE = "ccx"
    REFERENCE_CASE = True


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
    """

    ID, LABEL = "meshfem", "CalculiX on a mesh built from the geometry"
    PRODUCES = ("temperature", "energy_balance")
    NEEDS = ("heat_source",)
    REQUIRED = ("mesh_size", "conductivity", "boundary")
    EXECUTABLE = "ccx"
    # No REFERENCE_CASE: the geometry *is* the case, so a change in it is a
    # remesh rather than a mismatch to refuse.

    def check(self, options, container):
        if float(options.get("mesh_size", 0) or 0) <= 0:
            return False, "meshfem needs a positive mesh_size in metres"
        boundary = options.get("boundary")
        if not isinstance(boundary, dict) or not boundary:
            return False, ("meshfem needs at least one boundary face held at a "
                           "temperature; a body with none has no steady answer")
        for body in options.get("where") or []:
            if not _boundary_for(boundary, body):
                return False, (f"{body} has no held face. Every surface "
                               f"insulated has no steady answer, so state one "
                               f"or take the body out of `where`.")
        return True, ""

    def mesh_inputs(self):
        """Heat, as watts at the nodes of the mesh this bridge solves on."""
        return ("heat_source",)

    def mesh_outputs(self):
        """Temperature at those nodes: what was solved, before any reduction."""
        return ("temperature",)

    def mesh_for(self, region, geometry):
        """
        The body meshed here, in the app, once.

        So that the values carried onto it and the solve that reads them are
        on one mesh, rather than two meshings of one geometry that happen to
        agree. The worker is sent this mesh and uses it as given.
        """
        import g4volmesh
        options = self.options()
        volumes = {v["name"]: v for v in (geometry or {}).get("volumes", [])}
        if region not in volumes:
            raise ValueError(f"the geometry has no body called {region} to mesh")
        body = g4volmesh.Body.from_volume(volumes[region])
        body.mesh(size=positive(options["mesh_size"]),
                  min_quality=finite(options.get("min_quality", 0.05)))
        return body.to_mesh()


class OpenFOAMAdapter(NativeAdapter):
    ID, LABEL = "openfoam", "OpenFOAM reference case"
    ALIASES = ("cfd",)
    PRODUCES = ("htc", "mass_flow", "pressure", "temperature", "heat_flux")
    REQUIRED = ("case", "outputs", "commands", "end_time")
    REFERENCE = ("case",)
    REFERENCE_CASE = True

    def check(self, options, container):
        """OpenFOAM runs a list of its own utilities, not one executable."""
        commands = options.get("commands", [])
        if not commands or any(not isinstance(c, list) or not c
                               or (not container and not shutil.which(c[0]))
                               for c in commands):
            return False, "supply available OpenFOAM executable argument arrays in commands"
        return True, ""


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
    model = openmc.Model.from_model_xml(options["model"])
    if options.get("cross_sections"):
        model.materials.cross_sections = options["cross_sections"]
    materials = model.geometry.get_all_materials()
    mapping = options["regions"]
    used = set()
    for body in request["regions"]:
        entry = mapping[body["name"]]
        mid = int(entry["material_id"])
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
        else:
            # Explicit nuclear composition is required: molecular names cannot specify enrichment.
            nuclides = entry["nuclides"]
            if not nuclides or abs(sum(finite(v) for v in nuclides.values()) - 1) > 1e-8:
                raise ValueError("OpenMC nuclide atom fractions must sum to one")
            for name, fraction in nuclides.items():
                material.add_nuclide(name, positive(fraction), "ao")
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
        segmented = [int(c) for c in (entry.get("cells") or [])]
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
            if profile is not None:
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
    for key in ("batches", "inactive", "particles", "seed"):
        if key in options:
            setattr(model.settings, key, int(options[key]))
    return model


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
            material = materials[int(options["regions"][body["name"]]["material_id"])]
            for name in list(material.get_nuclides()):
                material.remove_nuclide(name)
            for name, density in (entry.get("atom_densities") or {}).items():
                material.add_nuclide(str(name), positive(density))
            material.set_density("sum")
    for material in model.materials:
        if material.id in {int(entry["material_id"])
                           for entry in options["regions"].values()}:
            material.depletable = True
            material.volume = positive(setting.get(
                "volume_cm3",
                next(finite(body["volume_m3"]) * 1e6 for body in request["regions"]
                     if int(options["regions"][body["name"]]["material_id"])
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
        material_id = str(int(options["regions"][body["name"]]["material_id"]))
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
                str(int(options["regions"][body["name"]]["material_id"])))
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
        if bins != [int(c) for c in declared]:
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
    A heating tally over a mesh, as watts in each bin with the bin's volume.

    Published as a cloud: each bin's centre, in the body's own frame and in
    metres, and the volume of body the bin covers. The bins' curved shapes are
    not shipped - a mapping needs where each amount is and how much body holds
    it, and a `vertex` mesh says exactly that and nothing it does not know.

    Only heating, which is an amount per bin and sums. A flux or a power
    density over a mesh is a value per bin, and carrying those is stage 4's,
    with the rest of the tallies' real filter geometry.

    The connection names the tally and where the body's centre is in the
    model's coordinates (`origin`, in cm). Without it a bin centre in the
    model's frame would be read as a place in the body's, silently.
    """
    import g4meshfield
    where = f"the mesh tally for {quantity} in {region}"
    if quantity != "heat_source":
        raise ValueError(
            f"{where}: only heat_source is published on a mesh, as watts per "
            f"bin; a {quantity} over a mesh is a value per bin and is not "
            f"carried yet")
    tally = sp.get_tally(id=int(described["tally"]))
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
    points, measures = [], []
    for i, j, k in indices:
        centre = centroids[i - 1, j - 1, k - 1]
        points.append([(float(centre[a]) - float(origin[a])) / 100.0
                       for a in range(3)])
        measures.append(float(volumes[i - 1, j - 1, k - 1]) * 1e-6)
    watts = [finite(m) * strength * 1.602176634e-19 for m in means]
    field = g4meshfield.MeshField(
        g4meshfield.Mesh(region, "body", points, "vertex", measures=measures,
                         support="body",
                         name=f"OpenMC {type(mesh).__name__} {mesh.id}, "
                              f"{tuple(int(n) for n in mesh.dimension)} bins"),
        watts, "total", "cell", body=region)
    trouble = field.problems(where)
    if trouble:
        raise ValueError("; ".join(trouble))
    return field.to_dict()


@solver(OpenMCAdapter)
def solve_openmc(request, options, folder):
    if options.get("depletion"):
        return deplete_openmc(request, options, folder)
    import openmc
    point = openmc_run(request, options, folder)
    mapping = options["regions"]
    values, errors, extra, notes, fields = {}, {}, {}, [], {}
    mesh_fields = {}
    with openmc.StatePoint(point) as sp:
        if sp.run_mode == "eigenvalue":
            values["k_eff"] = finite(sp.keff.nominal_value)
            errors["k_eff"] = finite(sp.keff.std_dev)
        for wanted in request["wants"]:
            quantity, region = wanted["quantity"], wanted["region"]
            if quantity == "k_eff":
                continue
            body = next(r for r in request["regions"] if r["name"] == region)
            entry = mapping[region]
            score = {"neutron_flux": "flux", "heat_source": "heating-local",
                     "power_density": "heating-local"}[quantity]
            profile = int((entry.get("profiles") or {}).get(quantity, 0))
            tally = sp.get_tally(id=profile or int(entry["tallies"][quantity]))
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
            errors.setdefault(quantity, {})[region] = math.sqrt(
                math.fsum((finite(s) * per_bin) ** 2 for s in stds)) / (
                    1.0 if kind == "total" else cells)
            notes.append(f"{quantity} in {region} came back as {cells} cells "
                         f"along the body")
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
              "provenance": openmc_provenance(openmc, options),
              "log": ["OpenMC flux: n/cm2/s; heat: W; power density: W/m3; "
                      "prescribed nuclide composition"] + list(_model_notes)
                     + notes}
    if fields:
        answer["fields"] = fields
    if mesh_fields:
        answer["mesh_fields"] = mesh_fields
    return answer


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
    import g4volmesh
    from g4meshfield import Mesh, MeshField

    wanted = [(w["quantity"], w["region"]) for w in request["wants"]]
    for quantity, _region in wanted:
        if quantity not in ("temperature", "energy_balance"):
            raise ValueError(f"meshfem answers for temperature and its energy "
                             f"balance, not {quantity}")
    volumes = {v["name"]: v for v in request["geometry"].get("volumes", [])}
    values, fields, mesh_fields, notes = {}, {}, {}, []
    output = ""            # the last solver's own banner, for the record
    regions = []
    for _quantity, region in wanted:
        if region not in regions:
            regions.append(region)
    for region in regions:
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
            body = g4volmesh.Body.from_volume(volumes[region])
            body.mesh(size=positive(options["mesh_size"]),
                      min_quality=finite(options.get("min_quality", 0.05)))

        held = {}
        for face, setting in _boundary_for(options["boundary"], region).items():
            held[face] = _boundary_value(setting, request, region, face)
        if not held:
            raise ValueError(
                f"{region} has no face held at a temperature. Every surface "
                f"insulated and a source inside is a body that never reaches "
                f"a steady state, so there is nothing for a steady solve to "
                f"answer.")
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
        meshed = math.fsum(g4volmesh._tetra_volume(
            [body.nodes[n] for n in connectivity[:4]])
            for _i, connectivity in body.elements)
        if meshed <= 0:
            raise ValueError("the mesh encloses no volume")

        loads = None
        arrived = ((request.get("mesh_fields") or {}).get("heat_source")
                   or {}).get(region)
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
            carried = math.fsum(heat.values)
            if power and abs(carried - power) > 1e-6 * max(abs(carried), abs(power)):
                raise ValueError(
                    f"heat_source for {region}: the mesh field carries "
                    f"{carried:.9g} W and the number beside it says "
                    f"{power:.9g} W. They are one answer at two ranks, so one "
                    f"of them is wrong.")
            loads = {index + 1: watts for index, watts in enumerate(heat.values)}

        deck = body.heat_deck(
            conductivity=positive(options["conductivity"]),
            boundary=held, source=0.0 if loads is not None else power / meshed,
            initial=region_value(request, "temperature", region),
            loads=loads, reactions=True)
        (folder / "job.inp").write_text(deck, encoding="utf-8")
        output = run_command([options.get("executable", "ccx"), "-i", "job"],
                             folder, options.get("solver_timeout", 540))
        if "*ERROR" in output.upper():
            raise ValueError("CalculiX reported *ERROR; see solver.log")
        dat = (folder / "job.dat").read_text()
        field = g4volmesh.read_field(dat, body.nodes)

        # The balance, off CalculiX's own reactions.
        held_nodes = set()
        for face in held:
            held_nodes.update(body.face_nodes[face])
        reactions = g4volmesh.read_reactions(dat)
        missing = held_nodes - set(reactions)
        if missing:
            raise ValueError(
                f"CalculiX reported no reaction for {len(missing)} of the "
                f"{len(held_nodes)} held nodes of {region}; a balance over part "
                f"of a boundary is not a balance")
        if loads is not None:
            put_in = math.fsum(loads.values())
            on_held = math.fsum(w for node, w in loads.items() if node in held_nodes)
        else:
            # A uniform source on a linear tetrahedron puts a quarter of the
            # element's heat on each corner, which is the load a held corner
            # takes straight out.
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
        scale = max(abs(put_in), abs(taken_out))
        balance = (put_in - taken_out) / scale if scale > 0 else 0.0
        if ("energy_balance", region) in wanted:
            values.setdefault("energy_balance", {})[region] = balance
        notes.append(
            f"{region}: {put_in:.9g} W put in, {taken_out:.9g} W out through "
            f"the held faces by CalculiX's own reactions; balance {balance:.3g}")

        if ("temperature", region) in wanted:
            profile = g4volmesh.to_field(
                body, field, axis=str(options.get("axis", "r")),
                cells=int(options.get("cells", 8)))
            values.setdefault("temperature", {})[region] = profile.reduce()
            fields.setdefault("temperature", {})[region] = profile.to_dict()
            if mesh is not None:
                # The field that was solved, on the mesh it was solved on.
                mesh_fields.setdefault("temperature", {})[region] = MeshField(
                    mesh, [field[index + 1] for index in range(len(mesh.points))],
                    "local", "point", body=region).to_dict()
        # The profile is a summary for the coupling to carry. The nodal field
        # is what was actually solved, and it is kept beside the deck rather
        # than thrown away with the folder - a peak between two cells of the
        # profile is a peak the profile cannot report.
        mesh_file = g4volmesh.write_vtk(
            body, field, folder / f"{region}_temperature.vtk", name="temperature")
        peak = g4volmesh.extremes(body, field)
        worst = ("" if body.quality is None
                 else f", worst element {body.quality:.3f}")
        notes.append(
            f"{region}: {len(body.nodes)} nodes, {len(body.elements)} "
            f"elements{worst}, mesh volume {meshed:.6g} m3 against the "
            f"geometry's {body.volume_m3:.6g}; faces "
            + ", ".join(sorted(body.faces()))
            + ("; the mesh the app carried heat onto" if mesh is not None else ""))
        notes.append(
            f"{region}: nodal temperature {peak['min']:.2f} K to "
            f"{peak['max']:.2f} K, the peak at "
            f"({peak['max_at'][0]:.4g}, {peak['max_at'][1]:.4g}, "
            f"{peak['max_at'][2]:.4g}) m; the whole field and its mesh are in "
            f"{mesh_file.name}")
    answer = {"values": values,
              "provenance": {"solver": version_in(
                                 output, r"CalculiX Version [\d.]+",
                                 fallback="CalculiX, version not reported"),
                             "mesher": f"gmsh {g4volmesh.gmsh_version()}",
                             "elements": "linear tetrahedra"},
              "log": ["CalculiX on a mesh built from the app geometry; "
                      "temperature in K, volume averaged"] + notes}
    if fields:
        answer["fields"] = fields
    if mesh_fields:
        answer["mesh_fields"] = mesh_fields
    return answer


def _boundary_for(boundary, region):
    """This body's held faces, from a map that may or may not name bodies.

    A connection covering one body states its faces directly. One covering
    several has to say which body each belongs to, because two tubes both
    have a `side` and one dictionary cannot hold both.
    """
    if not isinstance(boundary, dict):
        raise ValueError("boundary must map a face to a temperature")
    nested = [v for v in boundary.values() if isinstance(v, dict)
              and not {"input", "region"} & set(v)]
    if nested and len(nested) != len(boundary):
        raise ValueError(
            "boundary mixes per-body entries with bare faces; state every "
            "body, or state faces for the single body this covers")
    if nested:
        return boundary.get(region, {})
    return boundary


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


def parse_ccx(text):
    """Read *NODE PRINT / *EL PRINT blocks, retaining the final printed load step."""
    blocks = {}
    current = None
    for line in text.splitlines():
        header = re.search(r"(displacements|stresses|strains|temperatures)\s+\(.*?\)\s+for set\s+(\S+)\s+and time", line, re.I)
        if header:
            current = (header[1].lower(), header[2].upper())
            blocks[current] = []
            continue
        fields = line.split()
        if not fields:
            continue
        if current and re.fullmatch(r"\d+", fields[0]):
            blocks[current].append([finite(x.replace("D", "E")) for x in fields])
        else:
            current = None
    return blocks


def von_mises(s):
    a, b, c, d, e, f = s
    return math.sqrt(((a-b)**2+(b-c)**2+(c-a)**2)/2 + 3*(d*d+e*e+f*f))


def equivalent_strain(s):
    # Tensor shear components, not engineering shear; sqrt(2/3 e_dev:e_dev).
    return (2/3) * von_mises(s)


@solver(CalculixAdapter)
def solve_calculix(request, options, folder):
    source = Path(options["case"])
    deck = render(source.read_text(encoding="utf-8"), request)
    if re.search(r"\*INCLUDE", deck, re.I):
        raise ValueError("supply a self-contained CalculiX deck (external INCLUDE is not copied)")
    (folder / "job.inp").write_text(deck, encoding="utf-8")
    output = run_command([options.get("executable", "ccx"), "-i", "job"], folder,
                         options.get("solver_timeout", 540))
    if "*ERROR" in output.upper():
        raise ValueError("CalculiX reported *ERROR; see solver.log")
    blocks = parse_ccx((folder / "job.dat").read_text())
    values = {}
    for wanted in request["wants"]:
        q, r = wanted["quantity"], wanted["region"]
        entry = options["outputs"][q][r]
        kind = {"stress_vm": "stresses", "strain": "strains", "displacement": "displacements", "temperature": "temperatures"}[q]
        rows = blocks.get((kind, entry["set"].upper()), [])
        size = {"stress_vm": 8, "strain": 8, "displacement": 4, "temperature": 2}[q]
        if not rows or any(len(row) != size for row in rows):
            raise ValueError(f"missing or malformed CalculiX {q} set {entry['set']}")
        scalar = [von_mises(row[2:]) if q == "stress_vm" else equivalent_strain(row[2:]) if q == "strain" else
                  math.sqrt(sum(x*x for x in row[1:])) if q == "displacement" else row[1]
                  for row in rows]
        reduction = entry.get("reduction", "max")
        value = reduce_values(scalar, reduction)
        values.setdefault(q, {})[r] = value * positive(entry["scale"]) + finite(entry.get("offset", 0))
    return {"values": values,
            "provenance": {"solver": version_in(output, r"CalculiX Version [\d.]+",
                                                r"ccx[_ ]?[\d.]+",
                                                fallback="CalculiX, version not reported"),
                           "case": source.name},
            "log": ["CalculiX reference-mesh solve; explicit SI output conversion"]}


def reduce_values(values, reduction):
    if reduction == "max":
        return max(values)
    if reduction == "min":
        return min(values)
    if reduction == "mean":
        return sum(values)/len(values)
    if reduction == "sum":
        return sum(values)
    raise ValueError(f"unknown reduction {reduction}")


@solver(OpenFOAMAdapter)
def solve_openfoam(request, options, folder):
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
    values = {}
    for wanted in request["wants"]:
        q, r = wanted["quantity"], wanted["region"]
        entry = options["outputs"][q][r]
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
        column = int(entry["column"])
        if column < 1:
            raise ValueError("OpenFOAM output column must be >=1")
        values.setdefault(q, {})[r] = rows[-1][column] * finite(entry["scale"]) + finite(entry.get("offset", 0))
    return {"values": values,
            "provenance": {"solver": openfoam_version(banner),
                           "case": source.name,
                           "commands": " then ".join(
                               " ".join(a) for a in options["commands"])},
            "log": ["OpenFOAM reference-case solve; final function-object samples"]}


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


def main(path):
    global _deadline
    path = Path(path).resolve()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        _deadline = time.monotonic() + positive(payload["options"].get("timeout", 600)) - 10
        bridge = NATIVE[payload["engine"]]
        if bridge.SOLVE is None:
            raise ValueError(f"{bridge.ID} has no solver attached")
        result = bridge.SOLVE(payload["request"], payload["options"], path.parent)
    except Exception as error:
        result = {"errors": [f"{type(error).__name__}: {error}"]}
    finally:
        _deadline = None
    result["protocol"] = "g4exchange/1"
    (path.parent / "response.json").write_text(json.dumps(result, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
