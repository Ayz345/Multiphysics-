"""
g4mapping.py - values from one mesh of a body onto another.

Roadmap stage 3 calls this the real engineering of the road: two solvers mesh
one body differently and still have to agree about the same watt. The
interpolation is not written here. preCICE does it - nearest neighbour, linear
interpolation inside cells, radial basis functions over a partition of unity -
and was adopted rather than a mapper written after it was measured on this
app's own pellet meshes; ENGINE_INTEGRATIONS.md, *preCICE, and why it does the mapping*, has the numbers.

What is kept here is the contract, because it is this app's and not preCICE's:

    conservative       an amount (kind `total`). Each location's amount is
                       shared out onto the target so the sum is unchanged.
                       Exact in total, and lumpy in detail wherever the two
                       meshes are about as fine as each other
    consistent         a value (kind `local`), interpolated at the target's
                       points. No integral is promised, and none is claimed
    scaled-consistent  a density. Interpolated, then scaled so that its integral
                       over the target's measures is the source's. For an
                       amount, the amount per measure is carried that way and
                       made back into amounts on the target: smooth where
                       `conservative` is lumpy, and exact in total

A carry is refused when the field's kind and the stated constraint disagree -
interpolating watts per location depends on how finely each side cut the body,
and summing temperatures describes nothing - and when the two meshes do not
describe the same geometry, in the same frame, on the same support.

`scaled-consistent` has a domain, and a field outside it is refused rather than
scaled into nonsense (stage 3 review, F3). It scales by the ratio of two
integrals, so each component has to have an integral worth scaling by: one
whose positive and negative parts cancel to less than `SCALED_CONDITIONING` of
its absolute integral would turn a small interpolation error into a large error
in the scale, and one that cancels to zero has no scale at all. Nor may the
interpolation's integral be zero or of the other sign, where a scale would be
infinite or turn the distribution inside out. A field of zeros carries zeros.
A signed field goes `conservative` or `consistent` instead.

Every carry says what it left open, measured on the numbers that came back:
`transfer["residual"]` is the relative difference between what left and what
arrived. For `conservative` that is a measurement of the mapper - an amount
dropped because a point fell outside the target would show in it. For
`scaled-consistent` the scaling makes it exact by construction, and what
measures the interpolation is `transfer["scale"]`: how far its integral was off
before it was corrected.

A carry is cached per wire, and the cache is keyed on what was carried - the
field's digest, its values included - never on which object held it. The first
version keyed on the object and handed back last step's watts, with last step's
closed residual, for a field whose numbers had changed underneath it (stage 3
review, F2). Fields are immutable now as well; the content key does not rely on
it.

    mapped = map_field(field, target_mesh, "scaled-consistent:rbf")
    mapped.transfer["residual"], mapped.transfer["scale"]

preCICE runs in Linux; on this machine that is the `precice` conda environment
in WSL, named in examples/engines/precice.json. `g4precice.py` is the service
that runs there. Standard library only on this side.
"""

import collections
import contextlib
import json
import math
import pathlib
import queue
import subprocess
import threading
import time

from g4meshfield import MeshField, MeshFieldError, component_name, parse_map

ROOT = pathlib.Path(__file__).resolve().parent
CONFIG = ROOT / "examples" / "engines" / "precice.json"
SERVICE = ROOT / "g4precice.py"

# Cell types preCICE can be given connectivity for, in three dimensions.
CONNECTED = ("tetra", "triangle")

# How much of a component's absolute integral its net integral must be before a
# scaled-consistent carry will scale by it. An interpolation misses an integral
# by a fraction of the whole - measured at 0.1 % to 1 % on this app's meshes -
# and the scale inherits that error divided by this ratio. At a tenth the scale
# is at worst ten times as uncertain as the interpolation; below it the
# correction would be noise, and at zero it does not exist.
SCALED_CONDITIONING = 0.1


class MappingError(ValueError):
    """A carry between two meshes that cannot be done as it was asked."""


class MappingUnavailable(MappingError):
    """The carry is sound; this machine has no mapper to do it with."""


_backend = None            # set by use_backend(); otherwise preCICE
_precice = None            # the preCICE backend, made on first use
_services = {}             # open services: key -> service
_carried = {}              # label -> (field digest, target fingerprint, spec, result)
_provenance = {}           # what did the carrying, for the result


# ---------------------------------------------------------------------------
# The contract
# ---------------------------------------------------------------------------

def map_field(field, target, spec, label="a mesh field"):
    """`field` carried onto `target`, a different mesh of the same body.

    Values arrive at the target's points. The result carries `transfer`: what
    left, what arrived, the residual, the scale, the method and its backend.
    The same values carried onto the same mesh by the same wire again are not
    carried twice - "the same" judged by the values themselves, never by which
    object holds them.
    """
    try:
        constraint, method = parse_map(spec)
        field.usable(label)
        target.usable("the mesh it is carried onto")
    except MeshFieldError as error:
        raise MappingError(str(error)) from None
    source = field.mesh
    for what in ("geometry", "frame", "support"):
        mine, theirs = getattr(source, what), getattr(target, what)
        if mine != theirs:
            raise MappingError(
                f"{label} is on a mesh of {what} {mine!r} and would be carried "
                f"onto one of {what} {theirs!r}. Mapping moves values between "
                f"two meshes of the same object in the same coordinates; these "
                f"are not that.")
    if method == "rbf" and source.support == "face":
        # Measured (roadmap stage 6): the face two slabs share is flat, every
        # point of it at one z, and a radial-basis map in three dimensions has
        # no answer for points in one plane - preCICE's target participant did
        # not refuse it, it stopped, with a stack trace for a message. On the
        # same face linear-cell-interpolation, which for a surface is preCICE's
        # projection onto its triangles, carried a linear field to 1.6e-12 K,
        # and nearest-neighbor to 2.7 K of 70.
        raise MappingError(
            f"{label} is on a surface, and an rbf map is built in three "
            f"dimensions: on a flat face its points all lie in one plane and "
            f"the map has no answer - preCICE stops rather than saying so. "
            f"Carry a field on a face by linear-cell-interpolation, which "
            f"places each value on the triangle it falls on.")
    if constraint == "conservative" and field.kind != "total":
        raise MappingError(
            f"{label} holds values at places ('local'), and a conservative map "
            f"keeps a sum. The sum of temperatures is not a quantity of "
            f"anything; use 'consistent', or 'scaled-consistent' for a density.")
    if constraint == "consistent" and field.kind != "local":
        raise MappingError(
            f"{label} holds amounts per location ('total'), and a consistent "
            f"map interpolates them - which puts more of the amount wherever "
            f"the target happens to be cut finer. Use 'conservative', or "
            f"'scaled-consistent' to carry it as a density.")

    content = field.digest()
    fingerprint = target.fingerprint()
    held = _carried.get(label)
    if held is not None and held[:3] == (content, fingerprint, spec):
        return held[3]

    k = field.components
    columns = [list(field.values[i::k]) for i in range(k)]
    weights = field.weights()
    as_density = constraint == "scaled-consistent" and field.kind == "total"
    payload = ([[v / w for v, w in zip(col, weights)] for col in columns]
               if as_density else columns)
    if constraint == "scaled-consistent":
        _scalable(payload, weights, label, k)
    precice_constraint = ("conservative" if constraint == "conservative"
                          else "consistent")
    service = _service(field, target, method, precice_constraint)

    started = time.perf_counter()
    arrived = service.map(payload)
    seconds = time.perf_counter() - started
    count = len(target.points)
    if len(arrived) != k or any(len(col) != count for col in arrived):
        raise MappingError(
            f"the mapper returned {len(arrived)} columns for {k}, or a column "
            f"not {count} long; a partial answer cannot be checked, so it is "
            f"refused")
    if not all(math.isfinite(v) for col in arrived for v in col):
        raise MappingError("the mapper returned a value that is not finite")

    target_weights = target.point_measures()
    transfer = {"from": source.fingerprint(), "to": fingerprint,
                "constraint": constraint, "method": method,
                "backend": service.describe(), "seconds": seconds,
                "residual": None, "scale": None}
    if constraint == "conservative":
        left = [math.fsum(col) for col in columns]
        came = [math.fsum(col) for col in arrived]
        transfer.update(left=_one(left), arrived=_one(came),
                        residual=_residual(left, came))
    elif constraint == "scaled-consistent":
        left = [math.fsum(p * w for p, w in zip(col, weights)) for col in payload]
        unscaled = [math.fsum(a * w for a, w in zip(col, target_weights))
                    for col in arrived]
        scales = [_scale(before, after, label, index, k)
                  for index, (before, after) in enumerate(zip(left, unscaled))]
        arrived = [[a * s for a in col] for col, s in zip(arrived, scales)]
        if as_density:
            arrived = [[a * w for a, w in zip(col, target_weights)]
                       for col in arrived]
            came = [math.fsum(col) for col in arrived]
        else:
            came = [math.fsum(a * w for a, w in zip(col, target_weights))
                    for col in arrived]
        transfer.update(left=_one(left), arrived=_one(came),
                        residual=_residual(left, came), scale=_one(scales),
                        unscaled=_one(unscaled))
    else:
        # Nothing is promised about an integral, so nothing is reported as a
        # residual; what it did is still recorded, for whoever wants to know.
        left = [math.fsum(v * w for v, w in zip(col, weights)) for col in columns]
        came = [math.fsum(a * w for a, w in zip(col, target_weights))
                for col in arrived]
        transfer.update(left=_one(left), arrived=_one(came))

    values = [arrived[c][i] for i in range(count) for c in range(k)]
    result = MeshField(target, values, field.kind, "point", k, field.body,
                       transfer=transfer)
    _carried[label] = (content, fingerprint, spec, result)
    _provenance[label] = _said(transfer)
    return result


def _which(index, components):
    return "" if components == 1 else \
        f", component {component_name(index, components)},"


def _scalable(payload, weights, label, components):
    """Refuse a scaled-consistent carry of a component with no integral to scale by."""
    for index, column in enumerate(payload):
        net = math.fsum(p * w for p, w in zip(column, weights))
        gross = math.fsum(abs(p) * w for p, w in zip(column, weights))
        if gross == 0.0:
            continue        # nothing at all: zeros are carried as zeros
        if abs(net) < SCALED_CONDITIONING * gross:
            raise MappingError(
                f"{label}{_which(index, components)} integrates to {net:g} "
                f"against {gross:g} in absolute value: its positive and "
                f"negative parts cancel to {abs(net) / gross:.2%} of what is "
                f"there. A scaled-consistent carry scales by that net integral, "
                f"so an interpolation error of a fraction of the whole would "
                f"become an error of many times that in the scale - and a net "
                f"of zero would have no scale at all. Carry it 'conservative' "
                f"to keep each amount's sum exactly, or 'consistent' to "
                f"interpolate it with no promise about its integral.")


def _scale(before, after, label, index, components):
    """The factor that puts the source's integral back, or a refusal."""
    which = _which(index, components)
    if before == 0.0:
        if after != 0.0:
            raise MappingError(
                f"{label}{which} carried nothing, and the interpolation "
                f"delivered an integral of {after:g}")
        return 1.0
    if after == 0.0 or (after > 0.0) != (before > 0.0):
        raise MappingError(
            f"{label}{which} integrates to {before:g} where it left and "
            f"{after:g} where the interpolation put it. A scale between the two "
            + ("would be infinite" if after == 0.0 else
               "would turn the distribution inside out")
            + ", so it is refused. Carry it 'conservative' or 'consistent'.")
    return before / after


def _said(transfer):
    """One line of provenance for a carry, whatever its scale was."""
    said = (f"{transfer['constraint']}:{transfer['method']} by "
            f"{transfer['backend']}")
    if transfer["residual"] is not None:
        said += f", residual {transfer['residual']:+.2e}"
    if transfer["scale"] is not None:
        # The number that measures the interpolation, where the scaling has
        # made the residual exact: how far its integral was off beforehand.
        scales = transfer["scale"] if isinstance(transfer["scale"], (list, tuple)) \
            else [transfer["scale"]]
        said += ", integral before scaling off by " + ", ".join(
            f"{(1.0 / s - 1.0) * 100:+.3f} %" if s else "an undefined amount"
            for s in scales)
    return said


def _one(values):
    return values[0] if len(values) == 1 else list(values)


def _residual(left, arrived):
    """The worst relative difference, signed, against the larger of the two."""
    worst = 0.0
    for before, after in zip(left, arrived):
        scale = max(abs(before), abs(after))
        if scale > 0 and abs(after - before) / scale > abs(worst):
            worst = (after - before) / scale
    return worst


def _centroids(mesh):
    pts = mesh.points
    return [tuple(math.fsum(pts[i][axis] for i in cell) / len(cell)
                  for axis in range(3)) for cell in mesh.cells]


def _service(field, target, method, constraint):
    """The open service for this pair of meshes and this mapping, or a new one."""
    source = field.mesh
    by_points = field.location == "point"
    source_cells = (source.cells if by_points and source.cell_type in CONNECTED
                    else None)
    target_cells = target.cells if target.cell_type in CONNECTED else None
    if method == "linear-cell-interpolation":
        if constraint == "consistent" and source_cells is None:
            raise MappingError(
                "linear-cell-interpolation interpolates inside the cells the "
                "values sit on, and values at cell centres or on a cloud have "
                "no cells around them. Use nearest-neighbor or rbf.")
        if constraint == "conservative" and target_cells is None:
            raise MappingError(
                "a conservative linear-cell-interpolation shares each amount "
                "among the corners of the target cell it falls in, and the "
                "target mesh has no such cells. Use nearest-neighbor or rbf.")
    key = (source.fingerprint(), field.location, target.fingerprint(), method,
           constraint, field.components)
    service = _services.get(key)
    if service is None:
        backend = _backend if _backend is not None else precice_backend()
        service = backend.open({
            "source": {"points": [list(p) for p in (source.points if by_points
                                                     else _centroids(source))],
                       "cells": (None if source_cells is None
                                 else [list(c) for c in source_cells]),
                       "cell_type": source.cell_type},
            "target": {"points": [list(p) for p in target.points],
                       "cells": (None if target_cells is None
                                 else [list(c) for c in target_cells]),
                       "cell_type": target.cell_type},
            "method": method, "constraint": constraint,
            "components": field.components})
        _services[key] = service
    return service


@contextlib.contextmanager
def use_backend(backend):
    """Carry with `backend` inside this block, and close what it opened.

    For tests of the bus that must not need a Linux runtime. A backend has
    `open(spec)` returning a service with `map(columns)`, `describe()` and
    `close()`.
    """
    global _backend
    before = _backend
    close_all()
    _backend = backend
    try:
        yield backend
    finally:
        close_all()
        _backend = before


def close_all():
    """Close every open service and forget every cached carry."""
    for service in list(_services.values()):
        try:
            service.close()
        except Exception:
            pass
    _services.clear()
    _carried.clear()
    _provenance.clear()


def provenance():
    return dict(_provenance)


def available():
    """(usable, why) for the mapper a run would use here."""
    if _backend is not None:
        return True, ""
    return precice_backend().available()


# ---------------------------------------------------------------------------
# preCICE, in WSL
# ---------------------------------------------------------------------------

def precice_backend():
    global _precice
    if _precice is None:
        _precice = PreciceBackend()
    return _precice


class PreciceBackend:
    """preCICE, run by `g4precice.py` in the Linux runtime the config names."""

    def __init__(self, config=CONFIG):
        self.path = pathlib.Path(config)
        self.version = None

    def options(self):
        if not self.path.is_file():
            raise MappingUnavailable(
                f"no preCICE runtime is configured here: {self.path} is "
                f"missing. Mapping between two meshes needs one; see "
                f"ENGINE_INTEGRATIONS.md.")
        options = json.loads(self.path.read_text(encoding="utf-8"))
        if options.get("runtime", "wsl") != "wsl":
            raise MappingUnavailable(
                f"{self.path} names runtime {options.get('runtime')!r}; preCICE "
                f"is only reached through WSL here, because it has no Windows "
                f"build.")
        return options

    def command(self, *args):
        import g4native
        options = self.options()
        argv = [g4native.wsl_executable(options)]
        if options.get("distribution"):
            argv += ["-d", str(options["distribution"])]
        return argv + ["--", str(options["python"]),
                       g4native.wsl_path(SERVICE)] + list(args)

    def available(self):
        if self.version:
            return True, ""
        try:
            argv = self.command("version")
        except MappingUnavailable as error:
            return False, str(error)
        except Exception as error:
            return False, f"{type(error).__name__}: {error}"
        try:
            done = subprocess.run(argv, capture_output=True, timeout=180)
        except (OSError, subprocess.TimeoutExpired) as error:
            return False, f"preCICE could not be asked through {argv[0]}: {error}"
        said = done.stdout.decode("utf-8", "replace").strip().splitlines()
        if done.returncode or not said or not said[-1].startswith("preCICE"):
            told = (done.stderr.decode("utf-8", "replace") or
                    done.stdout.decode("utf-8", "replace"))[-500:]
            return False, f"preCICE did not answer from {' '.join(argv[:4])}: {told}"
        self.version = said[-1]
        return True, ""

    def open(self, spec):
        usable, why = self.available()
        if not usable:
            raise MappingUnavailable(why)
        timeout = float(self.options().get("timeout", 300))
        return PreciceService(self.command("serve"), spec, self.version, timeout)


class PreciceService:
    """One pair of preCICE participants, fed one exchange per line."""

    def __init__(self, argv, spec, version, timeout):
        self.version = version
        self.timeout = timeout
        self.said = collections.deque(maxlen=80)
        self.lines = queue.Queue()
        self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE)
        threading.Thread(target=self._pump_out, daemon=True).start()
        threading.Thread(target=self._pump_err, daemon=True).start()
        started = time.perf_counter()
        self.ready = self._ask(spec)
        self.open_seconds = time.perf_counter() - started

    def _pump_out(self):
        for raw in iter(self.proc.stdout.readline, b""):
            self.lines.put(raw.decode("utf-8", "replace").strip())
        self.lines.put(None)

    def _pump_err(self):
        for raw in iter(self.proc.stderr.readline, b""):
            self.said.append(raw.decode("utf-8", "replace").rstrip())

    def _ask(self, message):
        try:
            self.proc.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
            self.proc.stdin.flush()
        except OSError as error:
            raise MappingError(self._last_words(
                f"the preCICE mapping service stopped taking input ({error})"))
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                line = self.lines.get(timeout=max(0.0, deadline - time.monotonic()))
            except queue.Empty:
                self.close()
                raise MappingError(self._last_words(
                    f"the preCICE mapping service did not answer within "
                    f"{self.timeout:g} s")) from None
            if line is None:
                raise MappingError(self._last_words(
                    "the preCICE mapping service stopped"))
            if line.startswith("{"):
                break
            self.said.append(line)          # anything else is not an answer
        answer = json.loads(line)
        if "error" in answer:
            raise MappingError(self._last_words(f"preCICE: {answer['error']}"))
        return answer

    def _last_words(self, what):
        tail = "\n".join(list(self.said)[-12:])
        return what + (f". It last said:\n{tail}" if tail else "")

    def map(self, columns):
        return self._ask({"values": columns})["values"]

    def describe(self):
        return self.version or "preCICE"

    def close(self):
        if self.proc.poll() is None:
            try:
                self.proc.stdin.write(b'{"close": true}\n')
                self.proc.stdin.flush()
            except OSError:
                pass
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
