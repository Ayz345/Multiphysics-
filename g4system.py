"""
g4system.py - a coupled, time-domain system simulator.

Geant4 answers one question extremely well: where energy goes when radiation
crosses matter. It has nothing to say about what happens next - bonds breaking,
radicals reacting, heat spreading, defects piling up in a lattice - and it has no
notion of a system evolving over minutes or years. This module supplies the part
Geant4 leaves out.

A scenario here is a directed graph. Nodes are Blocks, each owning a piece of
physics; edges carry scalar signals between them. The engine advances the whole
graph against one clock, so a Geant4 run can feed a dose rate into a radiolysis
network whose radicals corrode a wall whose temperature feeds back into the
reaction rates - all inside one time integration.

    sim = System()
    sim.add(SomeBlock("beam"))
    sim.add(OtherBlock("water"))
    sim.connect("beam", "dose_rate", "water", "dose_rate")
    result = sim.run(t_end=3600.0, dt=1.0)
    result.series("water.OH")

No GUI dependencies, no third-party packages, nothing written on import.


How the clock works
-------------------
Two kinds of block share one timeline:

  * Continuous blocks own an ODE state and are integrated together as a single
    coupled system. Coupling between them is tight: every substep re-resolves
    every signal, so a stiff chemical network sees the temperature the thermal
    block has at that instant, not the one it had at the top of the step.

  * Macro blocks step themselves over a whole macro step and cannot be asked for
    a derivative - a Geant4 subprocess is the motivating case. Their inputs are
    frozen at the start of the step (zero-order hold) and their outputs are held
    constant across it. That is a real approximation, and the macro step size is
    the knob controlling its error.

Algebraic (stateless) blocks are resolved in topological order. A cycle among
them is an algebraic loop, solved by damped fixed-point iteration; if it will not
converge the run stops with an error naming the blocks involved, rather than
quietly returning a wrong answer.


Choosing an integrator
----------------------
  rk45   Adaptive Cash-Karp. The default. Right for anything smooth.
  rk4    Fixed step. Predictable cost, no error control - for debugging.
  ros2  Rosenbrock, adaptive, with a numerical Jacobian. Use for stiff systems:
         reaction networks whose rate constants span decades, defect kinetics
         with fast recombination, anything where rk45 collapses to tiny steps.

Stiffness is detected and reported, not silently worked around: if rk45 spends
its whole budget shrinking the step, the run says so and names ros2.

The Jacobian ros2 works from is reused across steps and rebuilt when it stops
paying - see `jacobian_age` in the solver settings, which is the one knob that
trades a little accuracy for a lot of speed. It is a genuine trade and it is
bounded by the tolerances rather than hidden behind them: tightening `rtol`
brings a run with an aged Jacobian and one without back to the same answer, and
`jacobian_age = 0` restores the old behaviour exactly.
"""

import csv
import json
import math
import time

# Bumped whenever the interface this module exposes changes, so a stale copy is
# reported as a version mismatch rather than a bare AttributeError somewhere.
MODULE_VERSION = 2


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class SystemError(Exception):
    """Raised for anything that makes a scenario impossible to run."""


class ConvergenceError(SystemError):
    """An algebraic loop or an implicit solve failed to converge."""


class Cancelled(Exception):
    """Raised inside run() when the caller's cancel callback returns True."""


def _finite(values, label):
    """Reject invalid numerical data at the point where it enters a solve."""
    for index, value in enumerate(values):
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            raise SystemError(f"{label}: non-finite or non-numeric value at "
                              f"index {index}: {value!r}")


# ---------------------------------------------------------------------------
# Port and parameter descriptions
#
# These are data, not behaviour: the GUI builds palettes and property panels by
# reading them, and the engine uses them to check wiring. Keeping them
# declarative is what lets a new block appear in the app without touching the
# app.
# ---------------------------------------------------------------------------

class Port:
    """One scalar signal on a block, with the physical quantity it carries."""

    __slots__ = ("name", "quantity", "unit", "default", "help", "required")

    def __init__(self, name, quantity="signal", unit="", default=0.0,
                 help="", required=False):
        self.name = name
        self.quantity = quantity     # what it *is*: "power", "temperature", ...
        self.unit = unit             # what it is measured in: "W", "K", ...
        self.default = default       # value used when nothing is connected
        self.help = help
        self.required = required     # run refuses to start if unconnected

    def label(self):
        return f"{self.name} [{self.unit}]" if self.unit else self.name

    def to_dict(self):
        return {"name": self.name, "quantity": self.quantity, "unit": self.unit,
                "default": self.default, "help": self.help,
                "required": self.required}


class Param:
    """One editable setting on a block."""

    KINDS = ("float", "int", "bool", "choice", "text", "expr", "table", "species",
             "reactions", "path")

    __slots__ = ("name", "label", "kind", "default", "unit", "choices", "help",
                 "minimum", "maximum")

    def __init__(self, name, label=None, kind="float", default=0.0, unit="",
                 choices=None, help="", minimum=None, maximum=None):
        if kind not in self.KINDS:
            raise ValueError(f"unknown param kind {kind!r}")
        self.name = name
        self.label = label or name.replace("_", " ").capitalize()
        self.kind = kind
        self.default = default
        self.unit = unit
        self.choices = list(choices) if choices else []
        self.help = help
        self.minimum = minimum
        self.maximum = maximum

    def coerce(self, value):
        """Turn a GUI string (or anything else) into the right Python type."""
        if self.kind == "float":
            v = float(value)
            if self.minimum is not None and v < self.minimum:
                raise ValueError(f"{self.label} must be >= {self.minimum}")
            if self.maximum is not None and v > self.maximum:
                raise ValueError(f"{self.label} must be <= {self.maximum}")
            return v
        if self.kind == "int":
            v = int(float(value))
            if self.minimum is not None and v < self.minimum:
                raise ValueError(f"{self.label} must be >= {self.minimum}")
            if self.maximum is not None and v > self.maximum:
                raise ValueError(f"{self.label} must be <= {self.maximum}")
            return v
        if self.kind == "bool":
            if isinstance(value, str):
                return value.strip().lower() in ("1", "true", "yes", "on")
            return bool(value)
        if self.kind == "choice":
            v = str(value)
            if self.choices and v not in self.choices:
                raise ValueError(f"{self.label}: {v!r} is not one of "
                                 f"{', '.join(self.choices)}")
            return v
        return value


# ---------------------------------------------------------------------------
# Block base class
# ---------------------------------------------------------------------------

class Block:
    """
    One piece of physics.

    A subclass declares its ports and parameters, then implements whichever of
    the three behaviours it has:

      stateless    outputs(t, y, u) only - a gain, a rate law, a lookup
      continuous   state_names / initial_state / derivatives / outputs
      macro        is_macro() True and advance(t0, t1, u, ctx) - a black box
                   that steps itself, e.g. a Geant4 subprocess

    `u` is a dict of input name -> float, `y` is this block's own slice of the
    global state vector, never the whole thing.

    FEEDTHROUGH matters for scheduling: it lists the outputs whose value at time
    t depends on the inputs at time t. Getting it wrong does not corrupt results,
    but declaring feedthrough where there is none can invent an algebraic loop
    that is not really there, and the engine will refuse a scenario it could
    otherwise have run.
    """

    TYPE = "block"
    LABEL = "Block"
    CATEGORY = "General"
    DESCRIPTION = ""
    INPUTS = ()
    OUTPUTS = ()
    PARAMS = ()
    FEEDTHROUGH = "all"      # "all", "none", or a tuple of output names
    COLOR = None             # palette hint for the canvas; None = category colour

    def __init__(self, name, params=None):
        self.name = name
        self.params = {}
        for spec in self.param_specs():
            self.params[spec.name] = spec.default
        if params:
            self.set_params(params)
        self.notes = ""
        self.pos = (0.0, 0.0)    # canvas position, carried through save/load

    # -- declaration (override for blocks whose ports depend on parameters) ---
    def input_specs(self):
        return list(self.INPUTS)

    def output_specs(self):
        return list(self.OUTPUTS)

    def param_specs(self):
        return list(self.PARAMS)

    def input_names(self):
        return [p.name for p in self.input_specs()]

    def output_names(self):
        return [p.name for p in self.output_specs()]

    def input_spec(self, name):
        for p in self.input_specs():
            if p.name == name:
                return p
        return None

    def output_spec(self, name):
        for p in self.output_specs():
            if p.name == name:
                return p
        return None

    # -- parameters ----------------------------------------------------------
    def set_params(self, values):
        specs = {s.name: s for s in self.param_specs()}
        for key, value in values.items():
            spec = specs.get(key)
            self.params[key] = spec.coerce(value) if spec else value

    def p(self, name, default=None):
        return self.params.get(name, default)

    # -- lifecycle -----------------------------------------------------------
    def configure(self):
        """
        Called once before a run, after parameters are final.

        Do parsing and precomputation here - compiling a reaction network,
        building a stoichiometry matrix, resolving a file path. Raise
        SystemError with a readable message if the parameters do not make sense;
        it is reported against this block by name.
        """

    def finish(self, ctx):
        """Called once after a run, successful or not. Release subprocesses."""

    # -- continuous behaviour ------------------------------------------------
    def state_names(self):
        """Names for this block's ODE state, in order. Empty means stateless."""
        return []

    def initial_state(self):
        return []

    def nonnegative_state_indices(self):
        """Local state indices whose accepted values must be nonnegative."""
        return []

    def next_discontinuity(self, t, t_end):
        """Next scheduled change in (t, t_end], or None. Never enumerate a train."""
        return None

    def derivatives(self, t, y, u):
        return []

    # -- outputs -------------------------------------------------------------
    def outputs(self, t, y, u):
        """Return {output name: float}. Missing names are treated as 0.0."""
        return {}

    # -- macro behaviour -----------------------------------------------------
    def is_macro(self):
        return False

    def is_initial(self):
        return False

    def initialize(self, t, u, ctx):
        return {}

    def is_post(self):
        return False

    def postprocess(self, t, u, ctx):
        return {}

    def advance(self, t0, t1, u, ctx):
        """
        Step a black box across a whole macro step with inputs held constant.

        Return a dict of outputs, held constant over [t0, t1). May be slow -
        this is where a Geant4 subprocess runs. Call ctx.log() to stream
        progress and check ctx.cancelled() to bail out early.
        """
        return {}

    # -- introspection -------------------------------------------------------
    def feedthrough_outputs(self):
        if self.FEEDTHROUGH == "all":
            return set(self.output_names())
        if self.FEEDTHROUGH == "none":
            return set()
        return set(self.FEEDTHROUGH)

    def n_state(self):
        return len(self.state_names())

    def to_dict(self):
        return {"type": self.TYPE, "name": self.name, "params": dict(self.params),
                "pos": list(self.pos), "notes": self.notes}

    def __repr__(self):
        return f"<{type(self).__name__} {self.name!r}>"


# ---------------------------------------------------------------------------
# Block registry
#
# Blocks register themselves by TYPE so a scenario file can name a block type as
# a string. g4blocks imports this and decorates everything it defines.
# ---------------------------------------------------------------------------

_REGISTRY = {}


def register(cls):
    """Class decorator: make a Block type loadable from a scenario file."""
    if not issubclass(cls, Block):
        raise TypeError(f"{cls!r} is not a Block")
    if cls.TYPE in _REGISTRY and _REGISTRY[cls.TYPE] is not cls:
        raise ValueError(f"duplicate block type {cls.TYPE!r}")
    _REGISTRY[cls.TYPE] = cls
    return cls


def block_types():
    """All registered types, as {type: class}."""
    return dict(_REGISTRY)


def make_block(type_name, name, params=None):
    cls = _REGISTRY.get(type_name)
    if cls is None:
        raise SystemError(f"unknown block type {type_name!r}. Is g4blocks imported?")
    return cls(name, params)


def categories():
    """Registered blocks grouped by category, for building a palette."""
    out = {}
    for cls in _REGISTRY.values():
        out.setdefault(cls.CATEGORY, []).append(cls)
    for group in out.values():
        group.sort(key=lambda c: c.LABEL)
    return dict(sorted(out.items()))


# ---------------------------------------------------------------------------
# Connections
# ---------------------------------------------------------------------------

class Connection:
    """
    One wire. `scale` and `offset` apply on the wire itself: value*scale+offset.

    Unit conversion lives here rather than in a block because it is a property of
    the pairing, not of either end - grams per litre out of a chemistry block is
    the same signal whether the wall wants kg/m3 or not.
    """

    __slots__ = ("src", "src_port", "dst", "dst_port", "scale", "offset")

    def __init__(self, src, src_port, dst, dst_port, scale=1.0, offset=0.0):
        self.src = src
        self.src_port = src_port
        self.dst = dst
        self.dst_port = dst_port
        self.scale = float(scale)
        self.offset = float(offset)

    def apply(self, value):
        return value * self.scale + self.offset

    def to_dict(self):
        d = {"src": self.src, "src_port": self.src_port,
             "dst": self.dst, "dst_port": self.dst_port}
        if self.scale != 1.0:
            d["scale"] = self.scale
        if self.offset != 0.0:
            d["offset"] = self.offset
        return d

    def __repr__(self):
        return (f"<Connection {self.src}.{self.src_port} -> "
                f"{self.dst}.{self.dst_port}>")


# ---------------------------------------------------------------------------
# Run context: what a block can talk to while the clock is running
# ---------------------------------------------------------------------------

class RunContext:
    """Logging, cancellation and scratch space handed to blocks during a run."""

    def __init__(self, log=None, cancel=None, workdir=None):
        self._log = log
        self._cancel = cancel
        self.workdir = workdir
        self.scratch = {}        # blocks may stash anything here
        self.t = 0.0
        self.step = 0

    def log(self, message):
        if self._log:
            self._log(str(message))

    def cancelled(self):
        return bool(self._cancel and self._cancel())

    def check_cancel(self):
        if self.cancelled():
            raise Cancelled()


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------

class Result:
    """
    Recorded time histories, plus what the run itself did.

    Signal names are "block.port" for outputs and "block:state" for states, so
    the two namespaces cannot collide.
    """

    def __init__(self, names):
        self.names = list(names)
        self.t = []
        self.data = {n: [] for n in self.names}
        self.messages = []
        self.wall_time = 0.0
        self.steps = 0
        self.rejected = 0
        self.cancelled = False
        self.stiff_warning = False
        self.invalid_signals = set()
        self.solver_settings = {}

    def record(self, t, values):
        self.t.append(t)
        for n in self.names:
            value = values.get(n, float("nan"))
            self.data[n].append(value)
            if not isinstance(value, (int, float)) or not math.isfinite(value):
                self.invalid_signals.add(n)

    def series(self, name):
        if name not in self.data:
            raise KeyError(f"no signal {name!r}. Available: "
                           f"{', '.join(sorted(self.data)[:20])}")
        return self.data[name]

    def final(self, name):
        s = self.series(name)
        return s[-1] if s else float("nan")

    def maximum(self, name):
        s = [v for v in self.series(name) if not math.isnan(v)]
        return max(s) if s else float("nan")

    def minimum(self, name):
        s = [v for v in self.series(name) if not math.isnan(v)]
        return min(s) if s else float("nan")

    def at(self, name, t_query):
        """Linear interpolation of one signal at an arbitrary time."""
        s = self.series(name)
        if not self.t:
            return float("nan")
        if t_query <= self.t[0]:
            return s[0]
        if t_query >= self.t[-1]:
            return s[-1]
        lo, hi = 0, len(self.t) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if self.t[mid] <= t_query:
                lo = mid
            else:
                hi = mid
        span = self.t[hi] - self.t[lo]
        if span <= 0:
            return s[lo]
        f = (t_query - self.t[lo]) / span
        return s[lo] + f * (s[hi] - s[lo])

    def write_csv(self, path, names=None):
        cols = list(names) if names else self.names
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["time_s"] + cols)
            for i, t in enumerate(self.t):
                w.writerow([f"{t:.10g}"] +
                           [f"{self.data[c][i]:.10g}" for c in cols])
        return path

    def summary(self):
        lines = []
        if self.t:
            lines.append(f"{len(self.t)} samples over "
                         f"{self.t[-1] - self.t[0]:.6g} s")
        else:
            lines.append("no samples recorded")
        lines.append(f"{self.steps} accepted steps, {self.rejected} rejected")
        lines.append(f"{self.wall_time:.2f} s wall time")
        if self.cancelled:
            lines.append("run was cancelled before the end time")
        if self.invalid_signals:
            lines.append("Undefined/non-finite reported quantities: " +
                         ", ".join(sorted(self.invalid_signals)))
        if self.stiff_warning:
            lines.append("the step size collapsed repeatedly - this system looks "
                         "stiff, try the ros2 integrator")
        return lines


# ---------------------------------------------------------------------------
# Small dense linear algebra, for the stiff integrator's linear solves.
# Pure Python on purpose: the rest of this app has no third-party dependencies
# and state vectors here are tens to a few hundred long, where the overhead of
# converting to and from an array library would not pay for itself anyway.
# ---------------------------------------------------------------------------

def lu_decompose(a):
    """In-place LU with partial pivoting. Returns (lu, perm)."""
    n = len(a)
    perm = list(range(n))
    for k in range(n):
        pivot_row = max(range(k, n), key=lambda i: abs(a[i][k]))
        if abs(a[pivot_row][k]) < 1e-300:
            raise ConvergenceError("singular matrix in the implicit solve")
        if pivot_row != k:
            a[k], a[pivot_row] = a[pivot_row], a[k]
            perm[k], perm[pivot_row] = perm[pivot_row], perm[k]
        pivot = a[k][k]
        for i in range(k + 1, n):
            factor = a[i][k] / pivot
            a[i][k] = factor
            if factor:
                row_i, row_k = a[i], a[k]
                for j in range(k + 1, n):
                    row_i[j] -= factor * row_k[j]
    return a, perm


def lu_solve(lu, perm, b):
    n = len(lu)
    x = [b[perm[i]] for i in range(n)]
    for i in range(1, n):                      # forward substitution
        s = x[i]
        row = lu[i]
        for j in range(i):
            s -= row[j] * x[j]
        x[i] = s
    for i in range(n - 1, -1, -1):             # back substitution
        s = x[i]
        row = lu[i]
        for j in range(i + 1, n):
            s -= row[j] * x[j]
        x[i] = s / row[i]
    return x


# ---------------------------------------------------------------------------
# The system
# ---------------------------------------------------------------------------

class System:
    """
    A graph of blocks plus the scheduler that advances it.

    Build it, check it, run it:

        sim = System("cooling loop")
        sim.add(block_a); sim.add(block_b)
        sim.connect("block_a", "T", "block_b", "T_in")
        result = sim.run(t_end=100.0, dt=0.5)
    """

    def __init__(self, name="Untitled system"):
        self.name = name
        self.description = ""
        self.blocks = {}
        self.connections = []
        self.solver = {
            "integrator": "rk45",
            "dt": 1.0,             # macro step: the reporting and hold interval
            "t_start": 0.0,
            "t_end": 100.0,
            "rtol": 1e-6,
            "atol": 1e-9,
            "atol_by_state": {},   # exact block:state names; other states use atol
            "max_step": None,      # continuous integration step, seconds
            "min_step": None,      # failure floor, never permission to violate error
            "substeps": 4,         # rk4 only
            # ros2 only: how many accepted steps one Jacobian may serve before
            # it is rebuilt. 0 rebuilds every step, which is what this did
            # before and costs about seven times as much.
            "jacobian_age": 25,
            "max_substeps": 100000,
            "loop_tol": 1e-9,
            "loop_iters": 200,
            "loop_damping": 1.0,
        }

    # -- construction --------------------------------------------------------
    def add(self, block):
        if block.name in self.blocks:
            raise SystemError(f"there is already a block called {block.name!r}")
        self.blocks[block.name] = block
        return block

    def remove(self, name):
        self.blocks.pop(name, None)
        self.connections = [c for c in self.connections
                            if c.src != name and c.dst != name]

    def rename(self, old, new):
        if old not in self.blocks:
            raise SystemError(f"no block called {old!r}")
        if new in self.blocks:
            raise SystemError(f"there is already a block called {new!r}")
        block = self.blocks.pop(old)
        block.name = new
        self.blocks[new] = block
        for c in self.connections:
            if c.src == old:
                c.src = new
            if c.dst == old:
                c.dst = new

    def connect(self, src, src_port, dst, dst_port, scale=1.0, offset=0.0):
        """
        Wire one output to one input.

        An input takes at most one wire - fan-in is a Sum block, explicitly, so
        that what is being added is visible on the canvas rather than implied.
        Outputs fan out freely.
        """
        for owner, port, kind in ((src, src_port, "output"), (dst, dst_port, "input")):
            block = self.blocks.get(owner)
            if block is None:
                raise SystemError(f"no block called {owner!r}")
            names = block.output_names() if kind == "output" else block.input_names()
            if port not in names:
                raise SystemError(
                    f"{owner!r} has no {kind} called {port!r}. It has: "
                    f"{', '.join(names) or '(none)'}")
        if src == dst:
            raise SystemError(f"{src!r} cannot be wired to itself; put a block "
                              "with state (an integrator, a lag) in the loop")
        existing = self.connection_into(dst, dst_port)
        if existing:
            raise SystemError(
                f"{dst}.{dst_port} is already driven by "
                f"{existing.src}.{existing.src_port}. Disconnect it first, or "
                "combine the two signals with a Sum block.")
        conn = Connection(src, src_port, dst, dst_port, scale, offset)
        self.connections.append(conn)
        return conn

    def disconnect(self, dst, dst_port):
        before = len(self.connections)
        self.connections = [c for c in self.connections
                            if not (c.dst == dst and c.dst_port == dst_port)]
        return len(self.connections) != before

    def connection_into(self, dst, dst_port):
        for c in self.connections:
            if c.dst == dst and c.dst_port == dst_port:
                return c
        return None

    def signal_names(self):
        """Every recordable signal: outputs as block.port, states as block:state."""
        names = []
        for name in sorted(self.blocks):
            block = self.blocks[name]
            names += [f"{name}.{p}" for p in block.output_names()]
            names += [f"{name}:{s}" for s in block.state_names()]
        return names

    # -- checking ------------------------------------------------------------
    def validate(self):
        """Return a list of human-readable problems. Empty means runnable."""
        problems = []
        if not self.blocks:
            problems.append("The system is empty - add at least one block.")

        for name in sorted(self.blocks):
            block = self.blocks[name]
            try:
                block.configure()
            except SystemError as e:
                problems.append(f"{name}: {e}")
            except Exception as e:            # a block's own bug, not the user's
                problems.append(f"{name}: {type(e).__name__}: {e}")

            for spec in block.input_specs():
                if spec.required and not self.connection_into(name, spec.name):
                    problems.append(
                        f"{name}.{spec.name} must be connected "
                        f"(it carries {spec.quantity} and has no sensible default).")

        for c in self.connections:
            src = self.blocks.get(c.src)
            dst = self.blocks.get(c.dst)
            if src is None or dst is None:
                problems.append(f"{c} refers to a block that no longer exists.")
                continue
            sp, dp = src.output_spec(c.src_port), dst.input_spec(c.dst_port)
            if sp is None or dp is None:
                problems.append(f"{c} refers to a port that no longer exists.")
                continue
            # A quantity mismatch is a warning, not an error: a scale factor on
            # the wire is a legitimate way to convert, and "signal" means the
            # port is deliberately untyped.
            if (sp.quantity != dp.quantity and "signal" not in
                    (sp.quantity, dp.quantity)):
                problems.append(
                    f"WARNING {c.src}.{c.src_port} carries {sp.quantity} "
                    f"[{sp.unit}] but {c.dst}.{c.dst_port} expects "
                    f"{dp.quantity} [{dp.unit}].")
            elif sp.unit != dp.unit and c.scale == 1.0 and sp.unit and dp.unit:
                problems.append(
                    f"WARNING {c.src}.{c.src_port} is in {sp.unit} but "
                    f"{c.dst}.{c.dst_port} expects {dp.unit}, and the wire has no "
                    "scale factor.")

        try:
            self._schedule()
        except SystemError as e:
            problems.append(str(e))
        return problems

    def errors(self):
        return [p for p in self.validate() if not p.startswith("WARNING")]

    def warnings(self):
        return [p[8:] for p in self.validate() if p.startswith("WARNING")]

    # -- scheduling ----------------------------------------------------------
    def _schedule(self):
        """
        Work out the order to evaluate blocks in.

        Returns (order, loop_group). `order` is a list of block names in
        dependency order; `loop_group` is the set of blocks inside an algebraic
        loop, which have to be iterated rather than evaluated once.
        """
        deps = {name: set() for name in self.blocks}
        for c in self.connections:
            dst = self.blocks.get(c.dst)
            src = self.blocks.get(c.src)
            if dst is None or src is None:
                continue
            # Only a feedthrough output creates an evaluation-order dependency.
            # An output fed purely by state is already known at the top of a
            # step, so it does not constrain ordering - and that is exactly what
            # breaks most loops that look circular on the canvas.
            if c.src_port in src.feedthrough_outputs() and not src.is_macro():
                deps[c.dst].add(c.src)

        order, loop = [], set()
        remaining = dict((k, set(v)) for k, v in deps.items())
        while remaining:
            ready = sorted(k for k, d in remaining.items() if not d)
            if not ready:
                # Everything left is in, or downstream of, a cycle.
                loop = set(remaining)
                order += sorted(loop)
                break
            for k in ready:
                order.append(k)
                remaining.pop(k)
            for d in remaining.values():
                d.difference_update(ready)
        return order, loop

    # -- signal evaluation ---------------------------------------------------
    def _gather_inputs(self, block_name, out_values):
        block = self.blocks[block_name]
        u = {}
        for spec in block.input_specs():
            conn = self.connection_into(block_name, spec.name)
            if conn is None:
                u[spec.name] = spec.default
            else:
                raw = out_values.get(f"{conn.src}.{conn.src_port}")
                u[spec.name] = spec.default if raw is None else conn.apply(raw)
            _finite([u[spec.name]], f"input {block_name}.{spec.name}")
        return u

    def _exchange_order(self, selected):
        """Order external evaluations through direct and algebraic connections.

        A continuous state breaks a dependency, while a stateless conversion
        does not. Cyclic black-box exchanges require a specified coupling
        algorithm; alphabetical order is not one.
        """
        selected = set(selected)
        incoming = {}
        for connection in self.connections:
            incoming.setdefault(connection.dst, []).append(connection)

        def upstream(name, visited):
            found = set()
            for connection in incoming.get(name, []):
                source = connection.src
                if source in selected:
                    found.add(source)
                elif source not in visited:
                    block = self.blocks[source]
                    if (not block.is_macro() and
                            connection.src_port in block.feedthrough_outputs()):
                        found.update(upstream(source, visited | {source}))
            return found

        deps = {name: upstream(name, {name}) for name in selected}
        ordered = []
        while deps:
            ready = sorted(name for name, parents in deps.items() if not parents)
            if not ready:
                raise ConvergenceError(
                    "Cyclic external-engine coupling: " + ", ".join(sorted(deps)) +
                    ". Supply a coupled adapter that converges this loop, or "
                    "an explicit physical state/lag between the engines.")
            ordered.extend(ready)
            for name in ready:
                del deps[name]
            for parents in deps.values():
                parents.difference_update(ready)
        return ordered

    def _exchange(self, names, t, t_next, state, order, loop, held, ctx):
        for name in names:
            # Also restores CoupledModel.last_state after the final RHS probe.
            out, _ = self._evaluate(t, state, order, loop, held)
            block = self.blocks[name]
            u = self._gather_inputs(name, out)
            if block.is_initial():
                values = block.initialize(t, u, ctx) or {}
            elif block.is_post():
                values = block.postprocess(t, u, ctx) or {}
            else:
                values = block.advance(t, t_next, u, ctx) or {}
            for port, value in values.items():
                _finite([value], f"external output {name}.{port}")
                held[f"{name}.{port}"] = value

    def _next_event(self, t, t_end):
        events = []
        for name, block in self.blocks.items():
            event = block.next_discontinuity(t, t_end)
            if event is not None:
                if not math.isfinite(event) or not t < event <= t_end:
                    raise SystemError(f"{name}: invalid next discontinuity "
                                      f"{event!r} after t={t:g}")
                events.append(event)
        return min(events) if events else None

    def _layout_feedthrough(self):
        """
        Split every block's outputs into the ones that depend on its inputs and
        the ones that do not. The distinction drives the two-phase evaluation
        below, so it is worked out once per run rather than per substep.
        """
        self._nonft = {}
        self._has_ft = {}
        for name, block in self.blocks.items():
            through = block.feedthrough_outputs()
            names = block.output_names()
            self._nonft[name] = [p for p in names if p not in through]
            self._has_ft[name] = any(p in through for p in names)

    def _evaluate(self, t, state, order, loop, held):
        """
        Resolve every signal at time t, in two phases.

        Phase one computes the outputs that depend only on state and time. Those
        are exactly the outputs a block will produce whatever its inputs are, so
        they can be published before anything has been resolved - and publishing
        them is what lets the rest of the graph be ordered at all, since most
        wires in a physical model leave a block through a state-driven port.

        Phase two walks the feedthrough subgraph in dependency order. Only cycles
        made entirely of feedthrough edges reach _solve_loop, which is the
        definition of an algebraic loop.

        `state` is the global continuous state vector and `held` the frozen
        outputs of macro blocks. Returns (out_values, inputs_by_block).
        """
        out = dict(held)
        inputs = {}

        for name, ports in self._nonft.items():
            if not ports:
                continue
            block = self.blocks[name]
            if block.is_macro():
                continue          # its outputs are held, not computed here
            # Inputs are unknown at this point, and by construction these ports
            # do not read them. Defaults keep any incidental reference finite.
            u = {spec.name: spec.default for spec in block.input_specs()}
            values = block.outputs(t, self._slice(state, name), u)
            for port in ports:
                if port in values:
                    out[f"{name}.{port}"] = values[port]

        for name in order:
            if name in loop:
                continue
            block = self.blocks[name]
            if block.is_macro():
                continue
            u = self._gather_inputs(name, out)
            inputs[name] = u
            if not self._has_ft[name]:
                continue          # already published in phase one
            y = self._slice(state, name)
            for port, value in block.outputs(t, y, u).items():
                out[f"{name}.{port}"] = value

        if loop:
            self._solve_loop(t, state, loop, out, inputs)
        return out, inputs

    def _solve_loop(self, t, state, loop, out, inputs):
        """Damped Gauss-Seidel over the blocks caught in an algebraic loop."""
        tol = self.solver["loop_tol"]
        damping = self.solver["loop_damping"]
        names = sorted(loop)
        # Seed anything still unknown, so the first sweep has numbers to work on.
        for name in names:
            for port in self.blocks[name].output_names():
                out.setdefault(f"{name}.{port}", 0.0)

        for iteration in range(self.solver["loop_iters"]):
            worst = 0.0
            for name in names:
                block = self.blocks[name]
                u = self._gather_inputs(name, out)
                inputs[name] = u
                if block.is_macro():
                    continue
                y = self._slice(state, name)
                for port, value in block.outputs(t, y, u).items():
                    key = f"{name}.{port}"
                    old = out.get(key, 0.0)
                    new = old + damping * (value - old)
                    scale = max(abs(old), abs(new), 1e-12)
                    worst = max(worst, abs(new - old) / scale)
                    out[key] = new
            if worst < tol:
                return iteration + 1
        raise ConvergenceError(
            "an algebraic loop would not converge after "
            f"{self.solver['loop_iters']} iterations. Blocks in the loop: "
            f"{', '.join(names)}. Break it with a block that has state (an "
            "Integrator or a First-order lag), or lower the loop damping.")

    # -- state vector plumbing ----------------------------------------------
    def _layout_state(self):
        """Assign each block a slice of the global state vector."""
        self._slices = {}
        index = 0
        for name in sorted(self.blocks):
            n = self.blocks[name].n_state()
            self._slices[name] = (index, index + n)
            index += n
        self._n_state = index
        self._state_labels = []
        self._nonnegative = []
        for name in sorted(self.blocks):
            block = self.blocks[name]
            self._state_labels.extend(f"{name}:{state}" for state in block.state_names())
            lo, hi = self._slices[name]
            for local in block.nonnegative_state_indices():
                if not isinstance(local, int) or not 0 <= local < hi - lo:
                    raise SystemError(f"{name}: invalid nonnegative state index {local}")
                self._nonnegative.append(lo + local)
        overrides = self.solver.get("atol_by_state") or {}
        unknown = set(overrides) - set(self._state_labels)
        if unknown:
            raise SystemError("Unknown atol_by_state names: " + ", ".join(sorted(unknown)))
        self._atol = [float(overrides.get(name, self.solver["atol"]))
                      for name in self._state_labels]
        return index

    def _slice(self, state, name):
        lo, hi = self._slices[name]
        return state[lo:hi]

    def _initial_state(self):
        y = [0.0] * self._n_state
        for name in sorted(self.blocks):
            lo, hi = self._slices[name]
            if hi > lo:
                values = list(self.blocks[name].initial_state())
                if len(values) != hi - lo:
                    raise SystemError(
                        f"{name}: initial_state() returned {len(values)} values "
                        f"but state_names() declares {hi - lo}")
                y[lo:hi] = values
        _finite(y, "initial state")
        for index in self._nonnegative:
            if y[index] < 0:
                raise SystemError(f"{self._state_labels[index]}: negative initial state")
        return y

    def _rhs(self, t, state, order, loop, held):
        """dy/dt for the whole coupled system at (t, state)."""
        _finite(state, f"state near t={t:g}")
        endpoint = getattr(self, "_left_endpoint", None)
        if endpoint is not None and t >= endpoint:
            t = math.nextafter(endpoint, -math.inf)
        out, inputs = self._evaluate(t, state, order, loop, held)
        dy = [0.0] * self._n_state
        for name in sorted(self.blocks):
            lo, hi = self._slices[name]
            if hi == lo:
                continue
            block = self.blocks[name]
            u = inputs.get(name)
            if u is None:
                u = self._gather_inputs(name, out)
            d = block.derivatives(t, state[lo:hi], u)
            if len(d) != hi - lo:
                raise SystemError(
                    f"{name}: derivatives() returned {len(d)} values but the "
                    f"block declares {hi - lo} states")
            dy[lo:hi] = d
            _finite(d, f"{name}: derivatives near t={t:g}")
        return dy

    def _error_norm(self, y, trial, error):
        _finite(trial, "trial state")
        _finite(error, "local error estimate")
        tolerances = [self._atol[i] + self.solver["rtol"] *
                      max(abs(y[i]), abs(trial[i])) for i in range(len(y))]
        norm = max((abs(error[i]) / tol for i, tol in enumerate(tolerances)),
                   default=0.0)
        for index in self._nonnegative:
            if trial[index] < -tolerances[index]:
                norm = max(norm, -trial[index] / tolerances[index])
        return norm

    def _step_limits(self, t, t_end):
        remaining = t_end - t
        minimum = float(self.solver.get("min_step") or 0.0)
        # A final/event remainder may be shorter than a user-specified floor.
        minimum = min(minimum, remaining)
        minimum = max(minimum, math.ulp(t) if t else math.ulp(remaining))
        maximum = min(float(self.solver.get("max_step") or remaining), remaining)
        return minimum, maximum

    def _failed_tolerance(self, t, h, err):
        raise ConvergenceError(
            f"Cannot satisfy integration tolerances at t={t:.10g} s "
            f"(step={h:.6g} s, scaled error={err:.6g}). "
            "No inaccurate step was accepted. Check state scales, material "
            "constants and source discontinuities; use ros2 for stiffness.")

    # -- integrators ---------------------------------------------------------
    # Each advances the continuous state across one macro step and returns
    # (state, n_accepted, n_rejected, hit_min_step).

    def _integrate(self, t0, t1, y, order, loop, held, ctx):
        kind = self.solver["integrator"]
        if kind == "rk4":
            return self._integrate_rk4(t0, t1, y, order, loop, held, ctx)
        if kind == "ros2":
            return self._integrate_ros2(t0, t1, y, order, loop, held, ctx)
        return self._integrate_rk45(t0, t1, y, order, loop, held, ctx)

    def _integrate_rk4(self, t0, t1, y, order, loop, held, ctx):
        n = max(1, int(self.solver.get("substeps", 4)))
        if self.solver.get("max_step"):
            n = max(n, int(math.ceil((t1 - t0) / self.solver["max_step"])))
        if n > self.solver["max_substeps"]:
            raise SystemError("rk4 step count exceeds max_substeps")
        h = (t1 - t0) / n
        t = t0
        for _ in range(n):
            k1 = self._rhs(t, y, order, loop, held)
            y2 = [y[i] + 0.5 * h * k1[i] for i in range(len(y))]
            k2 = self._rhs(t + 0.5 * h, y2, order, loop, held)
            y3 = [y[i] + 0.5 * h * k2[i] for i in range(len(y))]
            k3 = self._rhs(t + 0.5 * h, y3, order, loop, held)
            y4 = [y[i] + h * k3[i] for i in range(len(y))]
            k4 = self._rhs(t + h, y4, order, loop, held)
            y = [y[i] + h * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]) / 6.0
                 for i in range(len(y))]
            _finite(y, f"rk4 state near t={t+h:g}")
            if self._error_norm(y, y, [0.0] * len(y)) > 1:
                raise ConvergenceError("rk4 produced a negative physical inventory; "
                                       "reduce the step or use an adaptive solver")
            t += h
            ctx.check_cancel()
        return y, n, 0, False

    # Cash-Karp coefficients: a fifth-order solution with an embedded
    # fourth-order one, so the difference between them estimates the local error
    # without extra right-hand-side evaluations.
    _CK_A = (0.0, 0.2, 0.3, 0.6, 1.0, 0.875)
    _CK_B = (
        (),
        (0.2,),
        (3 / 40, 9 / 40),
        (0.3, -0.9, 1.2),
        (-11 / 54, 2.5, -70 / 27, 35 / 27),
        (1631 / 55296, 175 / 512, 575 / 13824, 44275 / 110592, 253 / 4096),
    )
    _CK_C5 = (37 / 378, 0.0, 250 / 621, 125 / 594, 0.0, 512 / 1771)
    _CK_C4 = (2825 / 27648, 0.0, 18575 / 48384, 13525 / 55296, 277 / 14336, 0.25)

    def _integrate_rk45(self, t0, t1, y, order, loop, held, ctx):
        span = t1 - t0
        if not y:
            return y, 1, 0, False
        h = self._h0 if getattr(self, "_h0", None) else span
        h_min, h_max = self._step_limits(t0, t1)
        h = min(max(h, h_min), h_max)
        t = t0
        accepted = rejected = 0
        hit_min = False
        budget = self.solver["max_substeps"]

        while t < t1:
            h_min, h_max = self._step_limits(t, t1)
            h = min(max(h, h_min), h_max)
            if t + h <= t:
                self._failed_tolerance(t, h, math.inf)
            k = []
            for stage in range(6):
                ys = list(y)
                for j, coeff in enumerate(self._CK_B[stage]):
                    if coeff:
                        kj = k[j]
                        for i in range(len(y)):
                            ys[i] += h * coeff * kj[i]
                k.append(self._rhs(t + self._CK_A[stage] * h, ys, order, loop, held))

            y5 = list(y)
            y4 = list(y)
            for stage in range(6):
                c5, c4 = self._CK_C5[stage], self._CK_C4[stage]
                ks = k[stage]
                for i in range(len(y)):
                    if c5:
                        y5[i] += h * c5 * ks[i]
                    if c4:
                        y4[i] += h * c4 * ks[i]

            err = self._error_norm(y, y5, [a - b for a, b in zip(y5, y4)])

            if err <= 1.0:
                t = t1 if h >= t1 - t else t + h
                y = y5
                accepted += 1
            else:
                if h <= h_min:
                    self._failed_tolerance(t, h, err)
                rejected += 1

            # Step controller with the usual safety factor. Clamping the growth
            # stops one easy step from overshooting into a stiff region.
            factor = 0.9 * (err ** -0.2) if err > 0 else 5.0
            h = max(h_min, h * min(max(factor, 0.2), 5.0))
            budget -= 1
            if budget <= 0 and t < t1:
                raise SystemError(
                    f"the integrator used more than {self.solver['max_substeps']} "
                    f"substeps inside one macro step near t={t:.6g} s. The system "
                    "is probably stiff: switch the integrator to ros2, or raise "
                    "the tolerances.")
            ctx.check_cancel()

        self._h0 = h
        return y, accepted, rejected, hit_min

    def _jacobian(self, t, y, order, loop, held, f0):
        """Numerical Jacobian by forward differences. n extra RHS evaluations."""
        n = len(y)
        jac = [[0.0] * n for _ in range(n)]
        for j in range(n):
            # A fixed perturbation floor overwhelms trace chemical inventories.
            # Scale each perturbation using that state's magnitude and tolerance.
            scale = max(abs(y[j]), self._atol[j] / self.solver["rtol"], 1e-300)
            delta = max(math.sqrt(math.ulp(1.0)) * scale, math.ulp(y[j]))
            yp = list(y)
            yp[j] += delta
            delta = yp[j] - y[j]
            fp = self._rhs(t, yp, order, loop, held)
            for i in range(n):
                jac[i][j] = (fp[i] - f0[i]) / delta
        return jac

    def _integrate_ros2(self, t0, t1, y, order, loop, held, ctx):
        """
        ROS2: a two-stage Rosenbrock method, second order, with a first-order
        embedded estimate for step control.

            W k1 = h f(t, y)                 W = I - h*gamma*J
            W k2 = h f(t+h, y + k1) - 2 k1
            y_new = y + 3/2 k1 + 1/2 k2      embedded: y + k1

        Two linear solves per step and no Newton iteration, which is what keeps
        it cheap. gamma = 1 - sqrt(2)/2 is a root of gamma^2 - 2*gamma + 1/2, so
        R(inf) = 0 and the method is L-stable: a reaction whose relaxation time
        is nanoseconds stops forcing nanosecond steps once it has settled. That
        is the whole reason a radiolysis network is tractable over an hour of
        simulated time.
        """
        n = len(y)
        if n == 0:
            return y, 1, 0, False
        span = t1 - t0
        h = self._h0 if getattr(self, "_h0", None) else span * 0.01
        h_min, h_max = self._step_limits(t0, t1)
        h = min(max(h, h_min), h_max)
        gamma = 1.0 - math.sqrt(2.0) / 2.0
        t = t0
        accepted = rejected = 0
        hit_min = False
        budget = self.solver["max_substeps"]

        # The Jacobian is the expensive part of this method by a long way: it
        # costs n more evaluations of the whole model than the step itself
        # does, and profiling a five-second run put 93 per cent of the time in
        # here. Rebuilding it every step is not what a stiff solver has to do -
        # J only has to be close enough to keep the linear algebra useful,
        # since the error estimate below judges the step either way. So it is
        # kept and reused, and dropped the moment it stops earning its place:
        # after `jacobian_age` accepted steps, or as soon as a step is rejected
        # or a factorisation fails, both of which are what a stale J looks like.
        #
        # W is a different matter. It is I - h*gamma*J, so it goes stale when
        # *h* moves as well, and re-forming it costs one decomposition and no
        # model evaluations at all - cheap next to the Jacobian. It is
        # therefore refactorised on any change of step size, and only the
        # Jacobian inside it is allowed to age.
        #
        # Setting `jacobian_age` to 0 rebuilds on every step, which is what
        # this did before and is the setting to reach for if a result ever
        # looks like it turns on this.
        max_age = int(self.solver.get("jacobian_age", 25))
        jac = None
        jac_age = 0
        lu = perm = None
        lu_h = None

        while t < t1:
            h_min, h_max = self._step_limits(t, t1)
            h = min(max(h, h_min), h_max)
            if t + h <= t:
                self._failed_tolerance(t, h, math.inf)
            f0 = self._rhs(t, y, order, loop, held)
            if jac is None or jac_age >= max_age:
                jac = self._jacobian(t, y, order, loop, held, f0)
                jac_age = 0
                lu = None

            if lu is None or lu_h != h:
                w = [[(1.0 if i == j else 0.0) - h * gamma * jac[i][j]
                      for j in range(n)] for i in range(n)]
                try:
                    lu, perm = lu_decompose(w)
                    lu_h = h
                except ConvergenceError:
                    budget -= 1
                    if budget <= 0:
                        raise ConvergenceError("ros2 exhausted its linear-solve budget")
                    ctx.check_cancel()
                    if jac_age > 0:
                        # A singular W on an aged Jacobian is the Jacobian's
                        # fault more often than the step's. Ask for a fresh one
                        # at the same step before giving up any ground.
                        jac = None
                        continue
                    h *= 0.5
                    rejected += 1
                    lu = None
                    if h < h_min:
                        raise
                    continue

            k1 = lu_solve(lu, perm, [h * f0[i] for i in range(n)])
            y1 = [y[i] + k1[i] for i in range(n)]
            f1 = self._rhs(t + h, y1, order, loop, held)
            k2 = lu_solve(lu, perm,
                          [h * f1[i] - 2.0 * k1[i] for i in range(n)])
            y_new = [y[i] + 1.5 * k1[i] + 0.5 * k2[i] for i in range(n)]

            # The embedded solution is y + k1, so the difference between the two
            # is half of (k1 + k2).
            err = self._error_norm(y, y_new,
                                   [0.5 * (k1[i] + k2[i]) for i in range(n)])

            if err <= 1.0:
                t = t1 if h >= t1 - t else t + h
                y = y_new
                accepted += 1
                jac_age += 1
            else:
                if h <= h_min:
                    self._failed_tolerance(t, h, err)
                rejected += 1
                # A step this method could not take is the first sign that the
                # Jacobian it was taken with no longer describes the model.
                # Shrinking h as well, rather than only refreshing J, is what
                # keeps this from retrying its way around the budget.
                jac = None
            # Exponent 1/2: order two, error estimate of order one.
            factor = 0.9 * (err ** -0.5) if err > 0 else 4.0
            h = max(h_min, h * min(max(factor, 0.25), 4.0))
            budget -= 1
            if budget <= 0 and t < t1:
                raise SystemError(
                    f"the stiff integrator used more than "
                    f"{self.solver['max_substeps']} substeps inside one macro "
                    f"step near t={t:.6g} s. Check for a rate constant or a time "
                    "constant far outside the range you meant.")
            ctx.check_cancel()

        self._h0 = h
        return y, accepted, rejected, hit_min

    # -- the run loop --------------------------------------------------------
    def _validate_solver(self):
        if self.solver["integrator"] not in ("rk4", "rk45", "ros2"):
            raise SystemError("Unknown integrator: " + str(self.solver["integrator"]))
        for key in ("dt", "rtol", "atol", "loop_tol", "loop_damping"):
            value = self.solver[key]
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise SystemError(f"solver {key} must be finite and greater than zero")
        for key in ("t_start", "t_end"):
            _finite([self.solver[key]], f"solver {key}")
        for key in ("max_step", "min_step"):
            value = self.solver.get(key)
            if value is not None and (not isinstance(value, (int, float)) or
                                      not math.isfinite(value) or value <= 0):
                raise SystemError(f"solver {key} must be finite and positive, or None")
        if (self.solver.get("max_step") and self.solver.get("min_step") and
                self.solver["min_step"] > self.solver["max_step"]):
            raise SystemError("solver min_step must not exceed max_step")
        for key in ("max_substeps", "substeps", "loop_iters", "jacobian_age"):
            value = self.solver[key]
            if not isinstance(value, int) or value < (0 if key == "jacobian_age" else 1):
                raise SystemError(f"solver {key} must be a valid integer")
        overrides = self.solver.get("atol_by_state") or {}
        if not isinstance(overrides, dict):
            raise SystemError("atol_by_state must map exact block:state names to tolerances")
        for name, value in overrides.items():
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise SystemError(f"atol_by_state[{name!r}] must be finite and positive")

    def run(self, t_end=None, dt=None, t_start=None, log=None, cancel=None,
            on_step=None, workdir=None, record=None):
        """
        Advance the whole system and return a Result.

        t_end/dt/t_start override the stored solver settings when given. `dt` is
        the macro step: how often signals are recorded, how long a macro block's
        inputs are held, and the outer step the integrator subdivides.

        `on_step(t, fraction)` is called once per macro step for progress, and
        `cancel()` is polled throughout; returning True unwinds the run and the
        partial Result comes back with .cancelled set.
        """
        if t_start is not None:
            self.solver["t_start"] = float(t_start)
        if t_end is not None:
            self.solver["t_end"] = float(t_end)
        if dt is not None:
            self.solver["dt"] = float(dt)

        self._validate_solver()

        t0 = self.solver["t_start"]
        t_final = self.solver["t_end"]
        step = self.solver["dt"]
        if step <= 0:
            raise SystemError("the macro step dt must be greater than zero.")
        if t_final <= t0:
            raise SystemError("the end time must be after the start time.")

        errors = self.errors()
        if errors:
            raise SystemError("This system cannot run yet:\n  - " +
                              "\n  - ".join(errors))

        ctx = RunContext(log=log, cancel=cancel, workdir=workdir)
        order, loop = self._schedule()
        self._layout_state()
        self._layout_feedthrough()
        self._h0 = None
        self._left_endpoint = None
        y = self._initial_state()

        names = list(record) if record is not None else self.signal_names()
        result = Result(names)
        result.solver_settings = json.loads(json.dumps(self.solver))
        if loop:
            result.messages.append(
                "Algebraic loop solved by iteration: " + ", ".join(sorted(loop)))

        macro_blocks = [n for n in self.blocks if self.blocks[n].is_macro()]
        initial_blocks = [n for n in self.blocks if self.blocks[n].is_initial()]
        post_blocks = [n for n in self.blocks if self.blocks[n].is_post()]
        initial_order = self._exchange_order(macro_blocks + initial_blocks)
        macro_order = self._exchange_order(macro_blocks)
        post_order = self._exchange_order(post_blocks)
        held = {f"{n}.{p.name}": p.default for n in macro_blocks + initial_blocks + post_blocks
                for p in self.blocks[n].output_specs()}
        if macro_blocks:
            result.messages.append(
                "External engines exchange in dependency order at coupling boundaries. "
                "Their response is held or approximated between calls; verify coupling "
                "accuracy by reducing dt independently of the ODE tolerances.")
        wall0 = time.time()
        t = t0
        grid_index = 1
        index = 0

        try:
            while t < t_final:
                ctx.check_cancel()
                grid_time = min(t0 + grid_index * step, t_final)
                if grid_time <= t:
                    raise SystemError("dt is too small to advance the simulation clock")
                event = self._next_event(t, grid_time)
                t_next = event if event is not None else grid_time
                ctx.t, ctx.step = t, index
                self._exchange(initial_order if index == 0 else macro_order,
                               t, t_next, y, order, loop, held, ctx)
                out, _ = self._evaluate(t, y, order, loop, held)
                self._record(result, t, out, y)
                # At a scheduled edge the old segment sees its left limit;
                # the next segment starts with the new source value.
                self._left_endpoint = event
                y, acc, rej, hit_min = self._integrate(
                    t, t_next, y, order, loop, held, ctx)
                self._left_endpoint = None
                _finite(y, f"accepted state at t={t_next:g}")
                result.steps += acc
                result.rejected += rej
                if hit_min:
                    result.stiff_warning = True

                t = t_next
                if t >= grid_time:
                    grid_index += 1
                if event is not None:
                    self._h0 = None
                index += 1
                if on_step:
                    on_step(t, (t - t0) / (t_final - t0))

            ctx.t, ctx.step = t, index
            self._exchange(post_order, t, t, y, order, loop, held, ctx)
            out, _ = self._evaluate(t, y, order, loop, held)
            self._record(result, t, out, y)

        except Cancelled:
            result.cancelled = True
            result.messages.append(f"Cancelled at t = {t:.6g} s.")
        finally:
            self._left_endpoint = None
            for name in sorted(self.blocks):
                try:
                    self.blocks[name].finish(ctx)
                except Exception as e:
                    result.messages.append(f"{name}: cleanup failed: {e}")
            result.wall_time = time.time() - wall0

        if result.invalid_signals:
            result.messages.append("Undefined/non-finite reported quantities: " +
                                   ", ".join(sorted(result.invalid_signals)))

        if result.stiff_warning and self.solver["integrator"] != "ros2":
            result.messages.append(
                "The step size kept collapsing to its floor. That is what a stiff "
                "system looks like - switch the integrator to ros2.")
        return result

    def _record(self, result, t, out, state):
        values = dict(out)
        for name in sorted(self.blocks):
            lo, hi = self._slices[name]
            if hi == lo:
                continue
            for offset, sname in enumerate(self.blocks[name].state_names()):
                values[f"{name}:{sname}"] = state[lo + offset]
        result.record(t, values)

    # -- persistence ---------------------------------------------------------
    def to_dict(self):
        return {
            "format": "g4system-scenario",
            "version": MODULE_VERSION,
            "name": self.name,
            "description": self.description,
            "solver": dict(self.solver),
            "blocks": [self.blocks[n].to_dict() for n in sorted(self.blocks)],
            "connections": [c.to_dict() for c in self.connections],
        }

    def save(self, path):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, indent=2)
        return path

    @classmethod
    def from_dict(cls, data):
        if data.get("format") != "g4system-scenario":
            raise SystemError("that file is not a system scenario.")
        model = cls(data.get("name", "Untitled system"))
        model.description = data.get("description", "")
        model.solver.update(data.get("solver", {}))
        for entry in data.get("blocks", []):
            block = make_block(entry["type"], entry["name"], entry.get("params"))
            block.pos = tuple(entry.get("pos", (0.0, 0.0)))
            block.notes = entry.get("notes", "")
            model.add(block)
        for entry in data.get("connections", []):
            model.connect(entry["src"], entry["src_port"],
                          entry["dst"], entry["dst_port"],
                          entry.get("scale", 1.0), entry.get("offset", 0.0))
        return model

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))

    def __repr__(self):
        return (f"<System {self.name!r}: {len(self.blocks)} blocks, "
                f"{len(self.connections)} connections>")
