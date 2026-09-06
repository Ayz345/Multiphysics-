"""Native solver bridges. Optional Python packages run in an isolated worker.

Mesh solvers consume an explicitly supplied reference case, never an invented
mesh or boundary condition. Each invocation gets a fresh output directory.
"""
import json
import math
from pathlib import Path
import re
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
            for key in self.REFERENCE:
                if options.get(key):
                    options[key] = str((path.parent / options[key]).resolve())
            for key in ("python", "executable", "docker"):
                value = options.get(key)
                if options.get("runtime") == "docker" and key != "docker":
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
                     'source "$1" || exit; exec python3 "$2" "$3"', "g4-worker",
                     options["foam_bashrc"], "/app/g4native.py", "/work/request.json"]
        else:
            argv += ["--entrypoint", options.get("container_python", "python3"),
                     options["image"], "/app/g4native.py", "/work/request.json"]
        return argv, mapped

    def available(self):
        try:
            options = self.options()
            container = options.get("runtime", "native") == "docker"
            if options.get("runtime", "native") not in ("native", "docker"):
                return False, "runtime must be native or docker"
            for key in self.REQUIRED:
                if key not in options or options[key] in (None, "", {}):
                    return False, f"{self.ID} connection is missing {key}"
            python = options.get("python", sys.executable)
            if not container and not shutil.which(python):
                return False, f"solver Python not found: {python}"
            if container:
                docker = docker_executable(options)
                if not shutil.which(docker) or not options.get("image"):
                    return False, "Docker runtime requires an available docker executable and image"
                for args in (["info", "--format", "{{.ServerVersion}}"], ["image", "inspect", options["image"]]):
                    done = subprocess.run([docker] + args, capture_output=True, text=True, timeout=15)
                    if done.returncode:
                        return False, "Docker service/image unavailable: " + done.stderr[-500:]
            if self.MODULE and not container:
                done = subprocess.run([python, "-c", f"import {self.MODULE}"],
                                      capture_output=True, text=True, timeout=15)
                if done.returncode:
                    return False, f"{self.MODULE} unavailable in {python}: {done.stderr[-300:]}"
            if self.REFERENCE_CASE:
                if not options.get("fixed_geometry"):
                    return False, "reference-case bridge requires fixed_geometry=true"
                for key in self.REFERENCE:
                    if not options.get(key):
                        continue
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
            worker_options = options
            argv = [options.get("python", sys.executable), str(Path(__file__).resolve()), str(folder / "request.json")]
            if options.get("runtime") == "docker":
                container_name = "g4solver-" + uuid.uuid4().hex
                argv, worker_options = self.docker_command(options, folder, container_name)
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
    PRODUCES = ("k_eff", "neutron_flux", "heat_source", "power_density")
    NEEDS = ("temperature",)
    REQUIRED = ("model", "regions", "source_rate")
    REFERENCE = ("model", "cross_sections")
    EXECUTABLE = "openmc"
    REFERENCE_CASE = True
    TRACKS_DENSITY = True   # materials are rebuilt from the live density


class CalculixAdapter(NativeAdapter):
    ID, LABEL = "calculix", "CalculiX reference mesh"
    ALIASES = ("fem",)
    PRODUCES = ("stress_vm", "strain", "displacement", "temperature")
    NEEDS = ("temperature",)
    REQUIRED = ("case", "outputs")
    REFERENCE = ("case",)
    EXECUTABLE = "ccx"
    REFERENCE_CASE = True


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
            "log": [f"Cantera {ct.__version__}; instantaneous mol/s and W; no hidden inventory advance"]}


def solve_openmc(request, options, folder):
    import openmc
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
        material.temperature = positive(region_value(request, "temperature", body["name"]))
        material.set_density("g/cm3", positive(body["density"]))
        # Explicit nuclear composition is required: molecular names cannot specify enrichment.
        nuclides = entry["nuclides"]
        if not nuclides or abs(sum(finite(v) for v in nuclides.values()) - 1) > 1e-8:
            raise ValueError("OpenMC nuclide atom fractions must sum to one")
        for name in list(material.get_nuclides()):
            material.remove_nuclide(name)
        for name, fraction in nuclides.items():
            material.add_nuclide(name, positive(fraction), "ao")
        # Cell temperatures override material temperatures in OpenMC.
        for cell in model.geometry.get_all_cells().values():
            if cell.fill is material:
                cell.temperature = material.temperature
    for key in ("batches", "inactive", "particles", "seed"):
        if key in options:
            setattr(model.settings, key, int(options[key]))
    model.export_to_model_xml(folder / "model.xml")
    run_command([options.get("executable", "openmc")], folder, options.get("solver_timeout", 540))
    points = list(folder.glob("statepoint.*.h5"))
    if len(points) != 1:
        # Accept only the configured final batch; never an earlier partial result.
        points = [p for p in points if p.name == f"statepoint.{model.settings.batches}.h5"]
    if len(points) != 1 or points[0].name != f"statepoint.{model.settings.batches}.h5":
        raise ValueError("missing final OpenMC statepoint")
    values, errors = {}, {}
    with openmc.StatePoint(points[0]) as sp:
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
            tally = sp.get_tally(id=int(entry["tallies"][quantity]))
            means = tally.get_values(scores=[score], value="mean").flatten()
            stds = tally.get_values(scores=[score], value="std_dev").flatten()
            if len(means) != 1:
                raise ValueError("each mapped OpenMC tally must have one spatial/energy/nuclide bin")
            strength = positive(options["source_rate"])
            factor = strength / (positive(body["volume_m3"]) * 1e6) if quantity == "neutron_flux" else strength * 1.602176634e-19
            if quantity == "power_density":
                factor /= positive(body["volume_m3"])
            values.setdefault(quantity, {})[region] = finite(means[0]) * factor
            errors.setdefault(quantity, {})[region] = finite(stds[0]) * factor
    return {"values": values, "coefficients": {"monte_carlo_std_dev": errors},
            "log": ["OpenMC flux: n/cm2/s; heat: W; power density: W/m3; prescribed nuclide composition"]}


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
    return {"values": values, "log": ["CalculiX reference-mesh solve; explicit SI output conversion"]}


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


def solve_openfoam(request, options, folder):
    source = Path(options["case"])
    # Copy only the reference initial state; no old post-processing can be accepted.
    for name in ("0", "constant", "system"):
        shutil.copytree(source / name, folder / name)
    for relative in options.get("templates", []):
        path = inside(folder, relative)
        path.write_text(render(path.read_text(), request), encoding="utf-8")
    for argv in options["commands"]:
        run_command(argv, folder, options.get("solver_timeout", 540))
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
    return {"values": values, "log": ["OpenFOAM reference-case solve; final function-object samples"]}


def main(path):
    global _deadline
    path = Path(path).resolve()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        _deadline = time.monotonic() + positive(payload["options"].get("timeout", 600)) - 10
        solve = {"cantera": solve_cantera, "openmc": solve_openmc,
                 "calculix": solve_calculix, "openfoam": solve_openfoam}[payload["engine"]]
        result = solve(payload["request"], payload["options"], path.parent)
    except Exception as error:
        result = {"errors": [f"{type(error).__name__}: {error}"]}
    finally:
        _deadline = None
    result["protocol"] = "g4exchange/1"
    (path.parent / "response.json").write_text(json.dumps(result, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
