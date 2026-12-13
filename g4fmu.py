"""
g4fmu.py - a network model from another tool, adopted through FMI 2.0 Model Exchange (stage 7b, M3).

A loop of pipes that circulates because one leg is hot is a differential-algebraic system on a graph, and the app
does not write its equations: they come from a Modelica library, compiled by the tool that exports the FMU. What is
ours is the study's clock, the ledger and the refusals.

**The states are the app's.** A Model Exchange FMU leaves its continuous states to its importer, so `FMUNetwork`
claims them as the model's own state slots and adds the FMU's derivatives at every evaluation; the app's integrator
steps them, checkpoints them before a step and restores them on a rejection as it does every other state (the
invariant: no advance is kept unless its step is committed). An FMU keeps nothing else between evaluations but the start values of its own internal solves; how far
those can move an answer is measured before the FMU is used (the purity detour) and refused past 1e-10 of the
largest derivative.

**Where the FMU runs.** In this process when this Python has FMPy, and otherwise in a persistent worker under
.venv-engines (g4fmu_worker.py), one per run, asked once per evaluation over pipes - the same `Core` either way, held
equal by a test.

**What is refused, by name, before anything runs:** a file FMPy cannot validate; anything but FMI 2.0 Model
Exchange (a co-simulation FMU without get/set FMU state cannot be rolled back); an FMU with events - event
indicators, discrete variables or a time event scheduled at initialisation - whatever it declares of its FMU state:
the block handles no events (nothing here locates a crossing or iterates discrete states after initialisation, so
its switches would never fire - review 29); event handling is a build of its own with its own sealed check, not in
7b; an FMU whose derivative depends on its history past the limit; an input or output the
connection names that the FMU lacks, or whose unit is not the one the quantity is kept in; a worker that stops or
does not answer within its timeout.

The ledger: the connection names the FMU's own energy outputs - heat in, heat out, energy held, enthalpy carried in
from a boundary - and the domain integrates heat in - heat out + boundary alongside the physics (`energy_in`), so the
body's `energy_balance` is what the FMU held against what crossed into it, measured off the state.
"""

import collections
import json
import queue
import subprocess
import threading
import time
import weakref
from pathlib import Path

from g4domain import Domain, port_name
from g4system import SystemError, Unavailable

HERE = Path(__file__).resolve().parent
ENGINES_PYTHON = HERE / ".venv-engines" / "Scripts" / "python.exe"
WORKER = HERE / "g4fmu_worker.py"
PURITY_LIMIT = 1e-10

# What the connection's names must carry, in the units the catalogue keeps each quantity in.
UNITS = {"mass_flow_output": "kg/s", "heat_input": "W", "heat_in_output": "W", "heat_out_output": "W",
         "stored_output": "J", "boundary_output": "W"}


class FMURefused(SystemError):
    """An FMU this app will not run, and why."""


def resolve(path):
    path = Path(str(path))
    return path if path.is_absolute() else HERE / path


class InProcess:
    """The FMU held in this process (this Python has FMPy)."""

    where = "in this process"

    def __init__(self, path, label, options=None):
        import g4fmu_worker
        try:
            self.core = g4fmu_worker.Core(path, label)
        except g4fmu_worker.FMUError as error:
            raise FMURefused(str(error)) from None
        self.info = self.core.describe()

    def evaluate(self, t, x, inputs, outputs):
        return self.core.evaluate(t, x, inputs, outputs)

    def purity(self, t, x, inputs, outputs):
        return self.core.purity(t, x, inputs, outputs)

    def close(self):
        if self.core is not None:
            self.core.close()
            self.core = None


class Worker:
    """The FMU held by a persistent worker under .venv-engines, one JSON line each way (g4precice's family)."""

    where = "in a worker under .venv-engines"

    def __init__(self, path, label, options=None):
        options = options or {}
        python = Path(options.get("python") or ENGINES_PYTHON)
        if not python.exists():
            raise Unavailable(f"{label} needs FMPy: this Python has none, and the engines' Python {python} is not there")
        self.label = label
        self.timeout = float(options.get("timeout", 60.0))
        self.said = collections.deque(maxlen=40)
        self.lines = queue.Queue()
        self.proc = subprocess.Popen([str(python), "-I", "-B", str(WORKER), "serve"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        # The pumps are given the streams and the queue or deque, never the Worker: a thread holding the Worker kept it
        # alive, so its last reference could go on a pump thread, and the finalizer then joined that thread itself.
        self.pumps = [threading.Thread(target=Worker._pump_out, args=(self.proc.stdout, self.lines), daemon=True),
                      threading.Thread(target=Worker._pump_err, args=(self.proc.stderr, self.said), daemon=True)]
        for pump in self.pumps:
            pump.start()
        weakref.finalize(self, Worker._stop, self.proc, self.pumps)
        self.info = self._ask({"fmu": str(path), "label": label})

    @staticmethod
    def _stop(proc, pumps):
        if proc.poll() is None:
            try:
                proc.stdin.write(b'{"close": true}\n')
                proc.stdin.flush()
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        Worker._release(proc, pumps)

    @staticmethod
    def _release(proc, pumps):
        """Once it has gone: its readers let finish, then its pipes closed, so none is left open for the collector."""
        try:
            proc.wait(timeout=15)
        except Exception:
            pass
        for pump in pumps:
            if pump is not threading.current_thread():  # a guard: no thread joins itself
                pump.join(timeout=5)
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            try:
                stream.close()
            except Exception:
                pass

    @staticmethod
    def _pump_out(stream, lines):
        for raw in iter(stream.readline, b""):
            lines.put(raw.decode("utf-8", "replace").strip())
        lines.put(None)

    @staticmethod
    def _pump_err(stream, said):
        for raw in iter(stream.readline, b""):
            said.append(raw.decode("utf-8", "replace").rstrip())

    def _last_words(self, what):
        tail = "\n".join(list(self.said)[-8:])
        return what + (f". It last said:\n{tail}" if tail else "")

    def _ask(self, message):
        try:
            self.proc.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
            self.proc.stdin.flush()
        except OSError as error:
            raise SystemError(self._last_words(f"the FMU worker for {self.label} stopped taking input ({error})"))
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                line = self.lines.get(timeout=max(0.0, deadline - time.monotonic()))
            except queue.Empty:
                self.close()
                raise SystemError(self._last_words(
                    f"the FMU worker for {self.label} did not answer within {self.timeout:g} s")) from None
            if line is None:
                raise SystemError(self._last_words(f"the FMU worker for {self.label} stopped"))
            if line.startswith("{"):
                break
            self.said.append(line)
        answer = json.loads(line)
        if "error" in answer:
            if answer.get("refused"):
                self.close()
                raise FMURefused(answer["error"])
            raise SystemError(self._last_words(f"the FMU worker for {self.label}: {answer['error']}"))
        return answer

    def evaluate(self, t, x, inputs, outputs):
        answer = self._ask({"evaluate": [float(t), [float(v) for v in x], inputs, list(outputs)]})
        return answer["dx"], answer["out"]

    def purity(self, t, x, inputs, outputs):
        return self._ask({"purity": [float(t), [float(v) for v in x], inputs, list(outputs)]})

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
        Worker._release(self.proc, self.pumps)


def has_fmpy():
    try:
        import fmpy  # noqa: F401
        return True
    except ImportError:
        return False


def open_fmu(path, label="the FMU", options=None):
    """The FMU at `path`, in this process when this Python has FMPy, else in a worker. `options["where"]` may force
    "process" or "worker"."""
    options = options or {}
    path = resolve(path)
    if not path.exists():
        raise SystemError(f"{label}: there is no FMU at {path}")
    where = options.get("where", "auto")
    if where == "process" or (where == "auto" and has_fmpy()):
        return InProcess(path, label, options)
    return Worker(path, label, options)


def admit(backend, label, connection, t=0.0):
    """The checks every FMU passes before it joins a model, beyond what opening it checked: the names the connection
    gives exist with the units their quantities are kept in, an output that aliases a state reads as that state, and
    the derivative does not depend on its history (the purity detour). Returns what was measured."""
    info = backend.info
    for key, unit in UNITS.items():
        name = connection.get(key)
        if not name:
            continue
        table = info["inputs"] if key == "heat_input" else info["outputs"]
        kind = "input" if key == "heat_input" else "output"
        if name not in table:
            raise FMURefused(f"{label} has no {kind} {name!r} (its {kind}s: {', '.join(sorted(table)) or 'none'})")
        if table[name] != unit:
            raise FMURefused(f"{label}'s {kind} {name!r} is in {table[name] or 'no unit'}, and the connection reads it "
                             f"as {unit}")
    outputs = [connection[k] for k in UNITS if k != "heat_input" and connection.get(k)]
    inputs = {connection["heat_input"]: 0.0} if connection.get("heat_input") else {}
    x0 = info["x0"]
    aliases = info.get("aliases", {})
    if aliases:
        names = sorted(aliases)
        _dx, out = backend.evaluate(t, x0, inputs, names)
        for name, value in zip(names, out):
            state = info["states"].index(aliases[name])
            if value != x0[state]:
                raise FMURefused(f"{label}'s output {name!r} reads {value!r} while the state it is, "
                                 f"{aliases[name]}, holds {x0[state]!r}")
    measured = backend.purity(t, x0, inputs, outputs)
    if measured["derivative_miss"] > PURITY_LIMIT or measured["output_miss"] > PURITY_LIMIT:
        raise FMURefused(f"{label}'s derivative depends on its history: {measured['derivative_miss']:.3g} of its largest "
                         f"(outputs {measured['output_miss']:.3g}) after a detour, past {PURITY_LIMIT:g}")
    return measured


# The FMU outputs a connection names, by role: (role, the method's parameter that names it).
ROLES = (("flow", "mass_flow_output"), ("heat_in", "heat_in_output"), ("heat_out", "heat_out_output"),
         ("stored", "stored_output"), ("boundary", "boundary_output"))


class FMUNetwork(Domain):
    """
    A network model from another tool: an FMI 2.0 Model Exchange FMU whose continuous states the model holds.

    It reads the heat put into it from the model (`heat_source` on its body, summed from whatever domain supplies it)
    as the FMU's heat input, publishes the FMU's flow as the body's `mass_flow`, and lands its own energy terms on the
    body's `energy_balance`. It requires `heat_source`, so the model resolves whatever supplies it first.
    """

    ID = "flow_network.fmu"
    CAPABILITY, METHOD = "flow_network", "fmu"
    PROVIDES = ("mass_flow",)
    REQUIRES = ("heat_source",)
    PUBLISHES = ("mass_flow", "energy_balance")

    def _connection(self):
        return {key: str(self.p(key, "") or "") for key in UNITS}

    def claim(self, model):
        regions = list(self.regions(model))
        if len(regions) != 1:
            raise SystemError(f"a network FMU stands for one body; it was given {len(regions)}")
        self.body = regions[0].name
        label = f"the network FMU of {self.body}"
        path = self.p("fmu", "")
        if not path:
            raise SystemError(f"{label} names no FMU file")
        self.connection = self._connection()
        self.roles = [(role, self.connection[param]) for role, param in ROLES if self.connection[param]]
        if not dict(self.roles).get("flow"):
            raise SystemError(f"{label}: name the FMU's output that is the flow (mass_flow_output)")
        self.path, self.label = path, label
        self.options = {"where": self.p("where", "auto") or "auto", "timeout": self.p("timeout", 60.0),
                        "python": self.p("python", "") or None}
        self.outputs = [name for _role, name in self.roles]
        # Opened for its admission only and let go at once: a study compiled and never run - the window's Check -
        # holds no process. The run's own opens at its first evaluation and closes at `finish`.
        backend = open_fmu(path, label, self.options)
        try:
            self.measured = admit(backend, label, self.connection)
            info = backend.info
            _dx, out = backend.evaluate(0.0, info["x0"], self._inputs(0.0), self.outputs)
        finally:
            backend.close()
        self.info = info
        self.state_names = list(info["states"])
        self.base = model.claim(self, "fmu", self.body, self.state_names, info["x0"])
        self.n = len(self.state_names)
        self.ebase = model.claim(self, "fmu_energy", self.body, ["energy_in"], [0.0])
        self.backend = None
        self._cache = None
        self.stored0 = self._named(out).get("stored")

    def _inputs(self, heat):
        return {self.connection["heat_input"]: float(heat)} if self.connection["heat_input"] else {}

    def _named(self, out):
        return dict(zip([role for role, _name in self.roles], out))

    def _evaluate(self, model, t, y, u):
        heat = model.input(u, "heat_source", self.body) if self.connection["heat_input"] else 0.0
        x = [float(v) for v in y[self.base:self.base + self.n]]
        key = (float(t), float(heat), tuple(x))
        if self._cache is None or self._cache[0] != key:
            if self.backend is None:
                self.backend = open_fmu(self.path, self.label, self.options)
                if self.backend.info["guid"] != self.info["guid"]:
                    self.backend.close()
                    self.backend = None
                    raise FMURefused(f"{self.label} changed on disk after it was admitted (its guid is not the one "
                                     "checked)")
            dx, out = self.backend.evaluate(t, x, self._inputs(heat), self.outputs)
            self._cache = (key, dx, self._named(out))
        return self._cache[1], self._cache[2]

    def sources(self, model, t, y, u):
        _dx, named = self._evaluate(model, t, y, u)
        model.contribute("mass_flow", self.body, named["flow"])

    def derivatives(self, model, t, y, dy, u):
        dx, named = self._evaluate(model, t, y, u)
        for i, value in enumerate(dx):
            dy[self.base + i] += value
        dy[self.ebase] += named.get("heat_in", 0.0) - named.get("heat_out", 0.0) + named.get("boundary", 0.0)

    def publish(self, model, t, y, u, out):
        _dx, named = self._evaluate(model, t, y, u)
        out[port_name("mass_flow", self.body)] = named["flow"]
        if self.stored0 is not None:
            held = named["stored"] - self.stored0
            crossed = float(y[self.ebase])
            scale = max(abs(held), abs(crossed))
            out[port_name("energy_balance", self.body)] = (held - crossed) / scale if scale > 0 else 0.0

    def finish(self, ctx=None):
        backend = getattr(self, "backend", None)
        if backend is not None:
            backend.close()
            self.backend = None


DOMAINS = (FMUNetwork,)

import g4domain as _g4domain                            # noqa: E402

_g4domain.adopt(DOMAINS)
