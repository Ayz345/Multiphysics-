"""
g4blocks.py - the general-purpose half of the block library.

Sources, arithmetic, dynamics, control, thermal transport and the two escape
hatches (Expression and Custom ODE) that let a scenario express something nobody
wrote a block for. Domain physics - chemistry, radiolysis, lattice damage,
decay - lives in g4physics.py, and the live Geant4 coupling in g4live.py.

Everything here registers itself with g4system, so importing this module is what
makes these types available to a scenario file and to the palette in the app.

Units are SI unless a port says otherwise, and every port says otherwise in its
own label. The engine will warn when a wire connects two different units without
a scale factor, so mismatches surface at validation rather than as a number that
is quietly a thousand times too big.
"""

import ast
import math
import random

# A solver worker imports this module - for its port, parameter and error
# classes, through g4engine - and it runs under whatever Python the solver's
# own runtime provides: the distribution's inside WSL, or a container's. That
# Python need not have NumPy, and OpenFOAM's worker in Ubuntu does not. The
# worker never integrates anything, so the module still imports there, and
# whatever does need the arithmetic refuses by name instead.
try:
    import numpy as np
except ImportError:
    np = None

from g4system import Block, NeedsInput, Param, Port, SystemError, register

MODULE_VERSION = 5

STEFAN_BOLTZMANN = 5.670374419e-8      # W/m2/K4
GAS_CONSTANT = 8.314462618             # J/mol/K
BOLTZMANN_EV = 8.617333262e-5          # eV/K


# ---------------------------------------------------------------------------
# Safe expression evaluation
#
# The Expression and Custom ODE blocks let a scenario carry a formula, which
# means text from a file becomes something that runs. Rather than hand that to
# eval() and hope, the AST is walked first and anything outside a small
# arithmetic grammar is rejected by name: no attribute access, no subscripts, no
# lambdas, no comprehensions, and calls only to the whitelisted maths functions
# below. What survives can compute a number and nothing else.
# ---------------------------------------------------------------------------

MATH_FUNCTIONS = {
    "abs": abs, "min": min, "max": max, "round": round, "pow": pow,
    "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "asin": math.asin, "acos": math.acos, "atan": math.atan, "atan2": math.atan2,
    "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh,
    "exp": math.exp, "log": math.log, "log10": math.log10, "log2": math.log2,
    "sqrt": math.sqrt, "hypot": math.hypot, "erf": math.erf, "erfc": math.erfc,
    "floor": math.floor, "ceil": math.ceil, "fmod": math.fmod,
    "copysign": math.copysign, "degrees": math.degrees, "radians": math.radians,
    "gamma": math.gamma, "isnan": math.isnan, "isinf": math.isinf,
}

MATH_CONSTANTS = {"pi": math.pi, "e": math.e, "tau": math.tau, "inf": math.inf}

_ALLOWED_NODES = (
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Name, ast.Load,
    ast.Call, ast.IfExp, ast.Compare, ast.BoolOp, ast.Tuple,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow,
    ast.USub, ast.UAdd, ast.Not, ast.And, ast.Or,
    ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
)


def compile_expr(text, names, where="expression"):
    """
    Compile one arithmetic expression, or raise SystemError explaining why not.

    `names` is everything the formula is allowed to refer to besides the maths
    library - typically the block's input names plus 't'.
    """
    text = (text or "").strip()
    if not text:
        raise SystemError(f"the {where} is empty")
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as e:
        raise SystemError(f"{where}: {e.msg} (at column {e.offset})")

    allowed = set(names) | set(MATH_CONSTANTS)
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_NODES):
            raise SystemError(
                f"{where}: {type(node).__name__} is not allowed here. This field "
                "takes arithmetic only - names, numbers, operators, comparisons "
                "and maths functions.")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name):
                raise SystemError(f"{where}: only plain function calls are allowed")
            if node.func.id not in MATH_FUNCTIONS:
                raise SystemError(
                    f"{where}: unknown function {node.func.id!r}. Available: "
                    f"{', '.join(sorted(MATH_FUNCTIONS))}")
            if node.keywords:
                raise SystemError(f"{where}: keyword arguments are not allowed")
        elif isinstance(node, ast.Name):
            if node.id not in allowed and node.id not in MATH_FUNCTIONS:
                raise SystemError(
                    f"{where}: unknown name {node.id!r}. Available: "
                    f"{', '.join(sorted(allowed)) or '(none)'}")
    return compile(tree, f"<{where}>", "eval")


_EXPR_GLOBALS = {"__builtins__": {}}
_EXPR_GLOBALS.update(MATH_FUNCTIONS)
_EXPR_GLOBALS.update(MATH_CONSTANTS)


def eval_expr(code, variables):
    """Evaluate a compiled expression. Domain errors come back as NaN, not a crash."""
    try:
        return float(eval(code, dict(_EXPR_GLOBALS), variables))
    except (ValueError, OverflowError, ZeroDivisionError):
        return float("nan")


def split_names(text):
    """Parse a comma- or whitespace-separated list of identifiers."""
    raw = (text or "").replace(",", " ").split()
    out = []
    for name in raw:
        if not name.isidentifier():
            raise SystemError(f"{name!r} is not a usable name - letters, digits "
                              "and underscores only, not starting with a digit")
        if name in out:
            raise SystemError(f"{name!r} is listed twice")
        out.append(name)
    return out


def parse_pairs(text, what="entry"):
    """
    Parse lines of "name value" or "name = value" into an ordered list.

    Blank lines and anything after a '#' are ignored, so a table can carry
    comments explaining where its numbers came from.
    """
    out = []
    for lineno, raw in enumerate((text or "").splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if "=" in line:
            name, _, value = line.partition("=")
        else:
            parts = line.split()
            if len(parts) < 2:
                raise SystemError(f"line {lineno}: expected '{what} value', got {raw!r}")
            name, value = parts[0], " ".join(parts[1:])
        name = name.strip()
        try:
            number = float(value.strip())
        except ValueError:
            raise SystemError(f"line {lineno}: {value.strip()!r} is not a number")
        out.append((name, number))
    return out


# ===========================================================================
# Sources
# ===========================================================================

@register
class Constant(Block):
    TYPE = "const"
    LABEL = "Constant"
    CATEGORY = "Sources"
    DESCRIPTION = "A fixed value. The simplest way to pin an input."
    OUTPUTS = (Port("out"),)
    PARAMS = (Param("value", default=1.0),)
    FEEDTHROUGH = "none"

    def outputs(self, t, y, u):
        return {"out": self.p("value")}


@register
class Clock(Block):
    TYPE = "clock"
    LABEL = "Clock"
    CATEGORY = "Sources"
    DESCRIPTION = "Simulation time itself, scaled - for driving anything by hand."
    OUTPUTS = (Port("t", "time", "s"),)
    PARAMS = (Param("scale", default=1.0), Param("offset", default=0.0))
    FEEDTHROUGH = "none"

    def outputs(self, t, y, u):
        return {"t": t * self.p("scale") + self.p("offset")}


@register
class Step(Block):
    TYPE = "step"
    LABEL = "Step"
    CATEGORY = "Sources"
    DESCRIPTION = "Switches from one level to another at a given time."
    OUTPUTS = (Port("out"),)
    PARAMS = (
        Param("before", default=0.0),
        Param("after", default=1.0),
        Param("t_step", "Step time", default=0.0, unit="s"),
    )
    FEEDTHROUGH = "none"

    def outputs(self, t, y, u):
        return {"out": self.p("after") if t >= self.p("t_step") else self.p("before")}

    def next_discontinuity(self, t, t_end):
        edge = float(self.p("t_step"))
        return edge if t < edge <= t_end else None


@register
class Ramp(Block):
    TYPE = "ramp"
    LABEL = "Ramp"
    CATEGORY = "Sources"
    DESCRIPTION = "Linear in time from a start moment, optionally clipped."
    OUTPUTS = (Port("out"),)
    PARAMS = (
        Param("start_value", default=0.0),
        Param("slope", default=1.0, unit="1/s"),
        Param("t_start", default=0.0, unit="s"),
        Param("limit", default=1e30, help="Value the ramp stops at."),
    )
    FEEDTHROUGH = "none"

    def outputs(self, t, y, u):
        if t < self.p("t_start"):
            return {"out": self.p("start_value")}
        v = self.p("start_value") + self.p("slope") * (t - self.p("t_start"))
        limit = self.p("limit")
        v = min(v, limit) if self.p("slope") >= 0 else max(v, -abs(limit))
        return {"out": v}

    def next_discontinuity(self, t, t_end):
        start = float(self.p("t_start"))
        candidates = [start]
        slope = float(self.p("slope"))
        if slope:
            limit = self.p("limit") if slope > 0 else -abs(self.p("limit"))
            duration = (limit - self.p("start_value")) / slope
            if duration > 0:
                candidates.append(start + duration)
        return min((edge for edge in candidates if t < edge <= t_end), default=None)


@register
class Pulse(Block):
    TYPE = "pulse"
    LABEL = "Pulse train"
    CATEGORY = "Sources"
    DESCRIPTION = ("A repeating rectangular pulse - a beam that is chopped, a "
                   "duty-cycled heater, a periodic sample changer.")
    OUTPUTS = (Port("out"),)
    PARAMS = (
        Param("amplitude", default=1.0),
        Param("baseline", default=0.0),
        Param("period", default=10.0, unit="s", minimum=1e-12),
        Param("width", "Pulse width", default=1.0, unit="s", minimum=0.0),
        Param("t_start", default=0.0, unit="s"),
        Param("n_pulses", kind="int", default=0, minimum=0,
              help="0 means repeat forever."),
    )
    FEEDTHROUGH = "none"

    def outputs(self, t, y, u):
        base = self.p("baseline")
        if t < self.p("t_start"):
            return {"out": base}
        start = self.p("t_start")
        period = self.p("period")
        index = math.floor((t - start) / period)
        if t < start + index * period:
            index -= 1
        elif t >= start + (index + 1) * period:
            index += 1
        n = self.p("n_pulses")
        if n and index >= n:
            return {"out": base}
        on = t < start + index * period + self.p("width")
        return {"out": base + (self.p("amplitude") if on else 0.0)}

    def next_discontinuity(self, t, t_end):
        start, period = float(self.p("t_start")), float(self.p("period"))
        width, n = float(self.p("width")), int(self.p("n_pulses"))
        if width <= 0:
            return None
        stop = start + n * period if n else None
        if stop is not None and t >= stop:
            return None
        candidates = [] if stop is None else [stop]
        if t < start:
            candidates.append(start)
        elif width < period:
            cycle = max(0, math.floor((t - start) / period))
            for index in (max(0, cycle - 1), cycle, cycle + 1, cycle + 2):
                edge = start + index * period
                candidates.extend((edge, edge + width))
        return min((edge for edge in candidates if t < edge <= t_end
                    and (stop is None or edge <= stop)), default=None)


@register
class Sine(Block):
    TYPE = "sine"
    LABEL = "Sine"
    CATEGORY = "Sources"
    OUTPUTS = (Port("out"),)
    PARAMS = (
        Param("amplitude", default=1.0),
        Param("frequency", default=0.1, unit="Hz"),
        Param("phase", default=0.0, unit="rad"),
        Param("offset", default=0.0),
    )
    FEEDTHROUGH = "none"

    def outputs(self, t, y, u):
        return {"out": self.p("offset") + self.p("amplitude") *
                math.sin(2 * math.pi * self.p("frequency") * t + self.p("phase"))}


@register
class Lookup(Block):
    TYPE = "lookup"
    LABEL = "Time table"
    CATEGORY = "Sources"
    DESCRIPTION = ("A measured or planned history, given as 'time value' lines and "
                   "interpolated between them - a reactor power schedule, a "
                   "furnace ramp profile, a logged inlet temperature.")
    OUTPUTS = (Port("out"),)
    PARAMS = (
        Param("table", kind="table", default="0    0\n100  1\n",
              help="One 'time value' pair per line. # starts a comment."),
        Param("interpolation", kind="choice", default="linear",
              choices=["linear", "hold"]),
    )
    FEEDTHROUGH = "none"

    def configure(self):
        rows = parse_pairs(self.p("table"), "time")
        points = []
        for name, value in rows:
            try:
                points.append((float(name), value))
            except ValueError:
                raise SystemError(f"{name!r} is not a time")
        if not points:
            raise NeedsInput("the table is empty")
        points.sort()
        self._points = points

    def outputs(self, t, y, u):
        pts = self._points
        if t <= pts[0][0]:
            return {"out": pts[0][1]}
        if t >= pts[-1][0]:
            return {"out": pts[-1][1]}
        lo, hi = 0, len(pts) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if pts[mid][0] <= t:
                lo = mid
            else:
                hi = mid
        if self.p("interpolation") == "hold":
            return {"out": pts[lo][1]}
        span = pts[hi][0] - pts[lo][0]
        f = 0.0 if span <= 0 else (t - pts[lo][0]) / span
        return {"out": pts[lo][1] + f * (pts[hi][1] - pts[lo][1])}

    def next_discontinuity(self, t, t_end):
        return min((edge for edge, _value in self._points if t < edge <= t_end),
                   default=None)


@register
class Noise(Block):
    TYPE = "noise"
    LABEL = "Noise"
    CATEGORY = "Sources"
    DESCRIPTION = ("Random value, redrawn once per macro step and held. It is a "
                   "macro block on purpose: a value that changed inside an "
                   "integrator substep would make the error estimate meaningless "
                   "and the run unrepeatable.")
    OUTPUTS = (Port("out"),)
    PARAMS = (
        Param("distribution", kind="choice", default="gaussian",
              choices=["gaussian", "uniform"]),
        Param("mean", default=0.0),
        Param("sigma", "Sigma / half-width", default=1.0, minimum=0.0),
        Param("seed", kind="int", default=1234),
    )

    def is_macro(self):
        return True

    def configure(self):
        self._rng = random.Random(self.p("seed"))
        self._value = self.p("mean")

    def advance(self, t0, t1, u, ctx):
        if self.p("distribution") == "uniform":
            s = self.p("sigma")
            self._value = self.p("mean") + self._rng.uniform(-s, s)
        else:
            self._value = self._rng.gauss(self.p("mean"), self.p("sigma"))
        return {"out": self._value}

    def outputs(self, t, y, u):
        return {"out": getattr(self, "_value", self.p("mean"))}

    # -- what it carries ----------------------------------------------------
    #
    # The generator's position in its own sequence, which is the only reason a
    # seeded run is repeatable at all. Two things need it. A resumed run has to
    # continue the sequence rather than restart it, or the same seed gives a
    # different history depending on where somebody stopped. And a coupling
    # sweep has to be handed the *same* draw each time: a fresh number per
    # sweep is a moving target, and the loop would be chasing noise it was
    # generating itself.

    def carries_state(self):
        return True

    def recoverable(self):
        return True

    def checkpoint(self):
        return {"rng": self._rng.getstate(), "value": self._value}

    def restore(self, snapshot):
        self._rng.setstate(snapshot["rng"])
        self._value = snapshot["value"]


# ===========================================================================
# Maths and logic
# ===========================================================================

@register
class Gain(Block):
    TYPE = "gain"
    LABEL = "Gain"
    CATEGORY = "Maths"
    DESCRIPTION = "out = gain * in + offset. Also the place to put unit conversions."
    INPUTS = (Port("in"),)
    OUTPUTS = (Port("out"),)
    PARAMS = (Param("gain", default=1.0), Param("offset", default=0.0))

    def outputs(self, t, y, u):
        return {"out": self.p("gain") * u["in"] + self.p("offset")}


@register
class Sum(Block):
    TYPE = "sum"
    LABEL = "Sum"
    CATEGORY = "Maths"
    DESCRIPTION = ("Adds inputs with per-input signs. Fanning several signals into "
                   "one input is done here rather than implicitly on the wire, so "
                   "what is being added stays visible on the canvas.")
    OUTPUTS = (Port("out"),)
    PARAMS = (
        Param("n_inputs", kind="int", default=2, minimum=1, maximum=8),
        Param("signs", kind="text", default="+ +",
              help="One + or - per input, e.g. '+ - +'."),
    )

    def input_specs(self):
        return [Port(f"in{i + 1}") for i in range(int(self.p("n_inputs")))]

    def configure(self):
        n = int(self.p("n_inputs"))
        signs = (self.p("signs") or "").replace(",", " ").split()
        if not signs:
            signs = ["+"] * n
        if len(signs) < n:
            signs += ["+"] * (n - len(signs))
        for s in signs[:n]:
            if s not in ("+", "-"):
                raise SystemError(f"{s!r} is not a sign - use + or -")
        self._signs = [1.0 if s == "+" else -1.0 for s in signs[:n]]

    def outputs(self, t, y, u):
        total = 0.0
        for i, sign in enumerate(self._signs):
            total += sign * u.get(f"in{i + 1}", 0.0)
        return {"out": total}


@register
class Product(Block):
    TYPE = "product"
    LABEL = "Multiply / divide"
    CATEGORY = "Maths"
    INPUTS = (Port("a", default=1.0), Port("b", default=1.0))
    OUTPUTS = (Port("out"),)
    PARAMS = (Param("operation", kind="choice", default="multiply",
                    choices=["multiply", "divide"]),)

    def outputs(self, t, y, u):
        if self.p("operation") == "divide":
            b = u["b"]
            return {"out": u["a"] / b if b else float("inf") * (1 if u["a"] >= 0 else -1)}
        return {"out": u["a"] * u["b"]}


@register
class Saturation(Block):
    TYPE = "saturate"
    LABEL = "Limit"
    CATEGORY = "Maths"
    DESCRIPTION = "Clamps a signal between two values. Also usable as a rectifier."
    INPUTS = (Port("in"),)
    OUTPUTS = (Port("out"),)
    PARAMS = (Param("lower", default=0.0), Param("upper", default=1.0))

    def configure(self):
        if self.p("upper") < self.p("lower"):
            raise SystemError("the upper limit is below the lower limit")

    def outputs(self, t, y, u):
        return {"out": min(max(u["in"], self.p("lower")), self.p("upper"))}


@register
class Switch(Block):
    TYPE = "switch"
    LABEL = "Switch"
    CATEGORY = "Maths"
    DESCRIPTION = ("Passes a or b depending on how the control input compares with "
                   "a threshold - an interlock, a controller changing mode, a "
                   "beam that trips off above a temperature.")
    INPUTS = (Port("control"), Port("a"), Port("b"))
    OUTPUTS = (Port("out"),)
    PARAMS = (
        Param("threshold", default=0.5),
        Param("test", kind="choice", default=">=", choices=[">=", ">", "<=", "<"]),
    )

    def outputs(self, t, y, u):
        c, thr, test = u["control"], self.p("threshold"), self.p("test")
        hit = (c >= thr if test == ">=" else c > thr if test == ">" else
               c <= thr if test == "<=" else c < thr)
        return {"out": u["a"] if hit else u["b"]}


@register
class Expression(Block):
    TYPE = "expr"
    LABEL = "Expression"
    CATEGORY = "Maths"
    DESCRIPTION = ("An arbitrary formula over its inputs and time. This is the "
                   "escape hatch for a relationship nobody wrote a block for - an "
                   "empirical fit, a correlation out of a paper, a correction "
                   "factor.")
    OUTPUTS = (Port("out"),)
    PARAMS = (
        Param("inputs", kind="text", default="a b",
              help="Names of the input ports, space separated."),
        Param("formula", kind="expr", default="a * b",
              help="Arithmetic over the inputs, 't' for time, and the usual "
                   "maths functions."),
        Param("out_quantity", kind="text", default="signal"),
        Param("out_unit", kind="text", default=""),
    )

    def input_specs(self):
        try:
            names = split_names(self.p("inputs"))
        except SystemError:
            names = []
        return [Port(n) for n in names]

    def output_specs(self):
        return [Port("out", self.p("out_quantity") or "signal", self.p("out_unit") or "")]

    def configure(self):
        names = split_names(self.p("inputs"))
        self._names = names
        self._code = compile_expr(self.p("formula"), names + ["t"], "formula")

    def outputs(self, t, y, u):
        env = {n: u.get(n, 0.0) for n in self._names}
        env["t"] = t
        return {"out": eval_expr(self._code, env)}


@register
class Threshold(Block):
    TYPE = "threshold"
    LABEL = "Threshold monitor"
    CATEGORY = "Maths"
    DESCRIPTION = ("Reports whether a signal has crossed a limit, and latches once "
                   "it has - a design margin, a trip point, a failure criterion.")
    INPUTS = (Port("in"),)
    OUTPUTS = (Port("over", "fraction", ""), Port("latched", "fraction", ""),
               Port("margin"))
    PARAMS = (
        Param("limit", default=1.0),
        Param("direction", kind="choice", default="above", choices=["above", "below"]),
    )
    FEEDTHROUGH = ("over", "margin")

    def state_names(self):
        return ["latched"]

    def initial_state(self):
        return [0.0]

    def derivatives(self, t, y, u):
        # A latch is a step, and a step has no derivative an integrator can use.
        # Driving it with a steep but finite ramp keeps the state continuous, so
        # the error controller never sees a discontinuity it cannot resolve.
        over = self._over(u["in"])
        return [50.0 * (1.0 - y[0])] if over else [0.0]

    def _over(self, value):
        return (value >= self.p("limit") if self.p("direction") == "above"
                else value <= self.p("limit"))

    def outputs(self, t, y, u):
        value = u["in"]
        margin = (self.p("limit") - value if self.p("direction") == "above"
                  else value - self.p("limit"))
        return {"over": 1.0 if self._over(value) else 0.0,
                "latched": min(1.0, y[0] if y else 0.0),
                "margin": margin}


# ===========================================================================
# Dynamics and control
# ===========================================================================

@register
class Integrator(Block):
    TYPE = "integrator"
    LABEL = "Integrator"
    CATEGORY = "Dynamics"
    DESCRIPTION = ("Accumulates its input over time. Dose from dose rate, charge "
                   "from current, burnup from power - and the standard way to "
                   "break an algebraic loop.")
    INPUTS = (Port("in"),)
    OUTPUTS = (Port("out"),)
    PARAMS = (
        Param("initial", default=0.0),
        Param("lower", default=-1e30),
        Param("upper", default=1e30),
    )
    FEEDTHROUGH = "none"

    def state_names(self):
        return ["value"]

    def initial_state(self):
        return [self.p("initial")]

    def derivatives(self, t, y, u):
        rate = u["in"]
        # Anti-windup: at a limit, stop integrating in the direction that would
        # push further past it, but let the state come back.
        if y[0] >= self.p("upper") and rate > 0:
            return [0.0]
        if y[0] <= self.p("lower") and rate < 0:
            return [0.0]
        return [rate]

    def outputs(self, t, y, u):
        return {"out": min(max(y[0], self.p("lower")), self.p("upper"))}


@register
class Lag(Block):
    TYPE = "lag"
    LABEL = "First-order lag"
    CATEGORY = "Dynamics"
    DESCRIPTION = ("tau * dy/dt = gain*in - y. A thermal probe that cannot keep up, "
                   "a mixing volume, a filter - and a clean way to break an "
                   "algebraic loop with something physical.")
    INPUTS = (Port("in"),)
    OUTPUTS = (Port("out"),)
    PARAMS = (
        Param("tau", "Time constant", default=1.0, unit="s", minimum=1e-12),
        Param("gain", default=1.0),
        Param("initial", default=0.0),
    )
    FEEDTHROUGH = "none"

    def state_names(self):
        return ["value"]

    def initial_state(self):
        return [self.p("initial")]

    def derivatives(self, t, y, u):
        return [(self.p("gain") * u["in"] - y[0]) / self.p("tau")]

    def outputs(self, t, y, u):
        return {"out": y[0]}


@register
class SecondOrder(Block):
    TYPE = "second_order"
    LABEL = "Second-order system"
    CATEGORY = "Dynamics"
    DESCRIPTION = ("A damped oscillator driven by its input: a mass on a spring, an "
                   "RLC loop, a servo. Natural frequency and damping ratio rather "
                   "than raw coefficients, because that is how they are quoted.")
    INPUTS = (Port("in"),)
    OUTPUTS = (Port("out"), Port("rate", "signal", "1/s"))
    PARAMS = (
        Param("omega_n", "Natural frequency", default=1.0, unit="rad/s", minimum=1e-12),
        Param("zeta", "Damping ratio", default=0.7, minimum=0.0),
        Param("gain", default=1.0),
        Param("initial", default=0.0),
        Param("initial_rate", default=0.0),
    )
    FEEDTHROUGH = "none"

    def state_names(self):
        return ["value", "rate"]

    def initial_state(self):
        return [self.p("initial"), self.p("initial_rate")]

    def derivatives(self, t, y, u):
        w, z = self.p("omega_n"), self.p("zeta")
        return [y[1], w * w * (self.p("gain") * u["in"] - y[0]) - 2 * z * w * y[1]]

    def outputs(self, t, y, u):
        return {"out": y[0], "rate": y[1]}


@register
class PID(Block):
    TYPE = "pid"
    LABEL = "PID controller"
    CATEGORY = "Dynamics"
    DESCRIPTION = ("Holds a measurement at a setpoint. The derivative term is "
                   "filtered, because differentiating a signal that a stiff solver "
                   "is already straining to produce is a good way to make a run "
                   "unrunnable.")
    INPUTS = (Port("setpoint"), Port("measurement"))
    OUTPUTS = (Port("out"), Port("error"))
    PARAMS = (
        Param("kp", default=1.0),
        Param("ki", default=0.0, unit="1/s"),
        Param("kd", default=0.0, unit="s"),
        Param("tau_d", "Derivative filter", default=1.0, unit="s", minimum=1e-9),
        Param("lower", default=-1e30),
        Param("upper", default=1e30),
    )
    FEEDTHROUGH = ("out", "error")

    def state_names(self):
        return ["integral", "d_filtered"]

    def initial_state(self):
        return [0.0, 0.0]

    def derivatives(self, t, y, u):
        error = u["setpoint"] - u["measurement"]
        raw = self._unclamped(y, error)
        # Conditional integration: freeze the integral while the output is
        # saturated and the error would push it further out.
        if ((raw >= self.p("upper") and error > 0) or
                (raw <= self.p("lower") and error < 0)):
            d_int = 0.0
        else:
            d_int = error
        return [d_int, (error - y[1]) / self.p("tau_d")]

    def _unclamped(self, y, error):
        derivative = (error - y[1]) / self.p("tau_d")
        return (self.p("kp") * error + self.p("ki") * y[0] +
                self.p("kd") * derivative)

    def outputs(self, t, y, u):
        error = u["setpoint"] - u["measurement"]
        raw = self._unclamped(y, error)
        return {"out": min(max(raw, self.p("lower")), self.p("upper")),
                "error": error}


@register
class Delay(Block):
    TYPE = "delay"
    LABEL = "Transport delay"
    CATEGORY = "Dynamics"
    DESCRIPTION = ("Holds a signal back by a whole number of macro steps - coolant "
                   "travelling down a pipe, a measurement that arrives late. The "
                   "delay is quantised to the macro step, so choose dt to match "
                   "the transport time you mean.")
    INPUTS = (Port("in"),)
    OUTPUTS = (Port("out"),)
    PARAMS = (
        Param("steps", kind="int", default=1, minimum=1,
              help="Delay in macro steps."),
        Param("initial", default=0.0),
    )

    def is_macro(self):
        return True

    def configure(self):
        self._buffer = [self.p("initial")] * int(self.p("steps"))

    def advance(self, t0, t1, u, ctx):
        self._buffer.append(u["in"])
        value = self._buffer.pop(0)
        return {"out": value}

    def outputs(self, t, y, u):
        return {"out": self._buffer[0] if self._buffer else self.p("initial")}

    # -- what it carries ----------------------------------------------------
    #
    # The buffer is the whole block. Without these it is invisible twice over:
    # a resumed run starts with a buffer full of `initial` and replays the
    # delay from nothing, and a coupling sweep pushes a value through it per
    # sweep rather than per step, so the signal comes out early by however
    # many times the loop iterated.

    def carries_state(self):
        return True

    def recoverable(self):
        return True

    def checkpoint(self):
        return list(self._buffer)

    def restore(self, snapshot):
        self._buffer = list(snapshot)


@register
class CustomODE(Block):
    TYPE = "ode"
    LABEL = "Custom ODE"
    CATEGORY = "Dynamics"
    DESCRIPTION = ("State variables and their derivatives, written out as formulas. "
                   "Anything expressible as dx/dt = f(x, inputs, t) goes here: a "
                   "population model, a rate law from a paper, a lumped model of a "
                   "component that has no dedicated block.")
    PARAMS = (
        Param("states", kind="text", default="x",
              help="State variable names, space separated."),
        Param("initial", kind="table", default="x = 1.0",
              help="One 'name = value' per line."),
        Param("inputs", kind="text", default="",
              help="Input port names, space separated. May be empty."),
        Param("equations", kind="table", default="x = -0.1 * x",
              help="One 'state = derivative formula' per line. The formula may "
                   "use the states, the inputs, 't', and the constants below."),
        Param("constants", kind="table", default="",
              help="Optional 'name = value' lines usable in the formulas."),
    )
    FEEDTHROUGH = "none"

    def input_specs(self):
        try:
            return [Port(n) for n in split_names(self.p("inputs"))]
        except SystemError:
            return []

    def output_specs(self):
        try:
            return [Port(n) for n in split_names(self.p("states"))]
        except SystemError:
            return []

    def configure(self):
        states = split_names(self.p("states"))
        if not states:
            raise NeedsInput("list at least one state variable")
        inputs = split_names(self.p("inputs"))
        overlap = set(states) & set(inputs)
        if overlap:
            raise SystemError(f"{', '.join(sorted(overlap))} is both a state and "
                              "an input - give one of them another name")

        constants = dict(parse_pairs(self.p("constants"), "constant"))
        initial = dict(parse_pairs(self.p("initial"), "state"))
        missing = [s for s in states if s not in initial]
        if missing:
            raise NeedsInput("no initial value for " + ", ".join(missing))

        equations = {}
        for lineno, raw in enumerate((self.p("equations") or "").splitlines(), 1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            name, sep, formula = line.partition("=")
            if not sep:
                raise SystemError(f"line {lineno}: expected 'state = formula'")
            name = name.strip()
            if name.startswith("d") and name[1:] in states:
                name = name[1:]           # accept dx = ... as well as x = ...
            if name not in states:
                raise SystemError(f"line {lineno}: {name!r} is not one of the "
                                  f"states ({', '.join(states)})")
            equations[name] = formula.strip()
        missing = [s for s in states if s not in equations]
        if missing:
            raise NeedsInput("no derivative given for " + ", ".join(missing))

        allowed = states + inputs + list(constants) + ["t"]
        self._states = states
        self._constants = constants
        self._initial = [initial[s] for s in states]
        self._codes = [compile_expr(equations[s], allowed, f"d{s}/dt") for s in states]

    def state_names(self):
        return list(getattr(self, "_states", []))

    def initial_state(self):
        return list(self._initial)

    def _env(self, t, y, u):
        env = dict(self._constants)
        env.update(u)
        for i, name in enumerate(self._states):
            env[name] = y[i]
        env["t"] = t
        return env

    def derivatives(self, t, y, u):
        env = self._env(t, y, u)
        return [eval_expr(code, dict(env)) for code in self._codes]

    def outputs(self, t, y, u):
        return {name: y[i] for i, name in enumerate(self._states)}


@register
class StateSpace(Block):
    TYPE = "state_space"
    LABEL = "State space"
    CATEGORY = "Dynamics"
    DESCRIPTION = ("dx/dt = A x + B u, y = C x + D u, with the matrices written out "
                   "row by row. For a linearised model or a transfer function "
                   "somebody has already reduced.")
    PARAMS = (
        Param("A", kind="table", default="-1"),
        Param("B", kind="table", default="1"),
        Param("C", kind="table", default="1"),
        Param("D", kind="table", default="0"),
        Param("x0", kind="text", default="0"),
    )
    FEEDTHROUGH = "all"

    @staticmethod
    def _matrix(text, what):
        rows = []
        for lineno, raw in enumerate((text or "").splitlines(), 1):
            line = raw.split("#", 1)[0].replace(",", " ").strip()
            if not line:
                continue
            try:
                rows.append([float(v) for v in line.split()])
            except ValueError:
                raise SystemError(f"{what} line {lineno}: {raw.strip()!r} is not "
                                  "a row of numbers")
        if not rows:
            raise SystemError(f"{what} is empty")
        width = len(rows[0])
        if any(len(r) != width for r in rows):
            raise SystemError(f"{what} has rows of different lengths")
        return rows

    def _shapes(self):
        a = self._matrix(self.p("A"), "A")
        b = self._matrix(self.p("B"), "B")
        c = self._matrix(self.p("C"), "C")
        d = self._matrix(self.p("D"), "D")
        return a, b, c, d

    def input_specs(self):
        try:
            _, b, _, _ = self._shapes()
            return [Port(f"u{i + 1}") for i in range(len(b[0]))]
        except SystemError:
            return [Port("u1")]

    def output_specs(self):
        try:
            _, _, c, _ = self._shapes()
            return [Port(f"y{i + 1}") for i in range(len(c))]
        except SystemError:
            return [Port("y1")]

    def configure(self):
        a, b, c, d = self._shapes()
        n = len(a)
        if len(a[0]) != n:
            raise SystemError(f"A must be square; it is {n}x{len(a[0])}")
        if len(b) != n:
            raise SystemError(f"B must have {n} rows to match A; it has {len(b)}")
        if len(c[0]) != n:
            raise SystemError(f"C must have {n} columns to match A; it has {len(c[0])}")
        if len(d) != len(c) or len(d[0]) != len(b[0]):
            raise SystemError(f"D must be {len(c)}x{len(b[0])} to match C and B")
        x0 = [float(v) for v in (self.p("x0") or "").replace(",", " ").split()]
        if len(x0) != n:
            raise SystemError(f"x0 needs {n} values, got {len(x0)}")
        self._a, self._b, self._c, self._d, self._x0 = a, b, c, d, x0

    def state_names(self):
        try:
            return [f"x{i + 1}" for i in range(len(self._matrix(self.p("A"), "A")))]
        except SystemError:
            return []

    def initial_state(self):
        return list(self._x0)

    def derivatives(self, t, y, u):
        uv = [u.get(f"u{i + 1}", 0.0) for i in range(len(self._b[0]))]
        out = []
        for i, row in enumerate(self._a):
            s = sum(row[j] * y[j] for j in range(len(y)))
            s += sum(self._b[i][j] * uv[j] for j in range(len(uv)))
            out.append(s)
        return out

    def outputs(self, t, y, u):
        uv = [u.get(f"u{i + 1}", 0.0) for i in range(len(self._b[0]))]
        result = {}
        for i, row in enumerate(self._c):
            s = sum(row[j] * y[j] for j in range(len(y)))
            s += sum(self._d[i][j] * uv[j] for j in range(len(uv)))
            result[f"y{i + 1}"] = s
        return result


# ===========================================================================
# Thermal
# ===========================================================================

@register
class ThermalMass(Block):
    TYPE = "thermal_mass"
    LABEL = "Thermal mass"
    CATEGORY = "Thermal"
    DESCRIPTION = ("A lumped body at one temperature: m*cp*dT/dt = sum of heat in. "
                   "Wire a Geant4 block's deposited power straight into q_in and "
                   "the target heats up as it is irradiated.")
    INPUTS = (
        Port("q_in", "power", "W", help="Heat flowing in. Negative removes heat."),
        Port("q_in2", "power", "W"),
    )
    OUTPUTS = (Port("T", "temperature", "K"),)
    PARAMS = (
        Param("mass", default=1.0, unit="kg", minimum=1e-12),
        Param("cp", "Specific heat", default=896.0, unit="J/kg/K", minimum=1e-12,
              help="896 aluminium, 385 copper, 4182 water, 700 silicon."),
        Param("T0", "Initial temperature", default=293.15, unit="K"),
    )
    FEEDTHROUGH = "none"

    def state_names(self):
        return ["T"]

    def initial_state(self):
        return [self.p("T0")]

    def derivatives(self, t, y, u):
        c = self.p("mass") * self.p("cp")
        return [(u["q_in"] + u["q_in2"]) / c]

    def outputs(self, t, y, u):
        return {"T": y[0]}


@register
class ThermalLink(Block):
    TYPE = "thermal_link"
    LABEL = "Thermal link"
    CATEGORY = "Thermal"
    DESCRIPTION = ("Heat flow between two temperatures by conduction, convection or "
                   "radiation. Wire q to one mass and -q (a Gain of -1) to the "
                   "other, so the pair conserves energy visibly.")
    INPUTS = (Port("T_hot", "temperature", "K", default=300.0),
              Port("T_cold", "temperature", "K", default=293.15))
    OUTPUTS = (Port("q", "power", "W"), Port("q_reverse", "power", "W"))
    PARAMS = (
        Param("mode", kind="choice", default="conduction",
              choices=["conduction", "convection", "radiation"]),
        Param("k", "Conductivity", default=200.0, unit="W/m/K", minimum=0.0,
              help="Conduction only. 400 copper, 200 aluminium, 1.4 glass."),
        Param("area", default=0.01, unit="m2", minimum=0.0),
        Param("length", default=0.05, unit="m", minimum=1e-12,
              help="Conduction only."),
        Param("h", "Film coefficient", default=25.0, unit="W/m2/K", minimum=0.0,
              help="Convection only. 5-25 free air, 50-500 forced, 1e3-1e4 water."),
        Param("emissivity", default=0.8, minimum=0.0, maximum=1.0,
              help="Radiation only."),
    )

    def outputs(self, t, y, u):
        hot, cold = u["T_hot"], u["T_cold"]
        mode = self.p("mode")
        if mode == "conduction":
            q = self.p("k") * self.p("area") / self.p("length") * (hot - cold)
        elif mode == "convection":
            q = self.p("h") * self.p("area") * (hot - cold)
        else:
            q = (self.p("emissivity") * STEFAN_BOLTZMANN * self.p("area") *
                 (max(hot, 0.0) ** 4 - max(cold, 0.0) ** 4))
        return {"q": q, "q_reverse": -q}


@register
class ThermalBar(Block):
    TYPE = "thermal_bar"
    LABEL = "1-D conduction bar"
    CATEGORY = "Thermal"
    DESCRIPTION = ("A rod or slab split into n nodes, conducting along its length: "
                   "the heat equation by method of lines. Use it when a single "
                   "lumped temperature hides the gradient you care about - the "
                   "centre of an irradiated target against its cooled face.")
    INPUTS = (
        Port("q_in", "power", "W", help="Deposited into node 1, or spread if "
                                        "'distribute heat' is on."),
        # Where that power goes, when whoever sends it knows. Optional: q_in
        # is the net of everything arriving and is always the total; a shape
        # here says where one contribution to it went - its watts are its own
        # reduction, the sum of a total or the volume integral of a density -
        # and whatever q_in carries beyond them is placed by heat_remainder.
        # Nothing arriving means nobody said, and q_in is spread by volume.
        Port("q_in.profile", "power", "W", rank="profile", support="body",
             help="Where q_in goes through the body, cell by cell, when the "
                  "sender computed it. Only used with 'distribute heat' on."),
        Port("T_left", "temperature", "K", default=293.15),
        Port("T_right", "temperature", "K", default=293.15),
        # A film coefficient the model works out, rather than one stated once.
        # Zero means "use the `h` parameter", so a bar with nothing connected
        # behaves exactly as it did. A correlation that depends on the flow -
        # and every one of them does - cannot be a constant set before the run.
        Port("h_left", "coefficient", "W/m2/K", default=0.0),
        Port("h_right", "coefficient", "W/m2/K", default=0.0),
    )
    OUTPUTS = (
        Port("T_first", "temperature", "K"), Port("T_mid", "temperature", "K"),
        Port("T_last", "temperature", "K"), Port("T_max", "temperature", "K"),
        Port("q_left", "power", "W"), Port("q_right", "power", "W"),
    )
    PARAMS = (
        # 400 was as many cells as a dense Jacobian built one state at a time
        # could be asked for. A structured one costs four evaluations however
        # many cells there are, so how fine is now a question of what the
        # answer needs.
        Param("n_nodes", kind="int", default=10, minimum=2, maximum=1_000_000),
        Param("length", default=0.1, unit="m", minimum=1e-9),
        Param("area", "Cross-section", default=1e-4, unit="m2", minimum=1e-12),
        Param("k", "Conductivity", default=200.0, unit="W/m/K", minimum=1e-12),
        Param("rho", "Density", default=2700.0, unit="kg/m3", minimum=1e-12),
        Param("cp", "Specific heat", default=896.0, unit="J/kg/K", minimum=1e-12),
        Param("T0", "Initial temperature", default=293.15, unit="K"),
        Param("left_bc", "Left boundary", kind="choice", default="insulated",
              choices=["insulated", "fixed", "convective"]),
        Param("right_bc", "Right boundary", kind="choice", default="fixed",
              choices=["insulated", "fixed", "convective"]),
        Param("h", "Film coefficient", default=100.0, unit="W/m2/K", minimum=0.0,
              help="Used by convective boundaries."),
        Param("distribute_heat", kind="bool", default=True,
              help="Spread q_in evenly over all nodes instead of the first one."),
        Param("heat_remainder", "Where the rest of q_in goes", kind="choice",
              default="volume", choices=["volume", "surface"],
              help="When a heating profile arrives on q_in, it describes one "
                   "contribution and q_in is the net of all of them. This says "
                   "where the difference is put - which matters most when it "
                   "is negative, because that difference is cooling. "
                   "'volume' spreads it through the body by how much material "
                   "each cell holds, which is what decay heat or ambient "
                   "radiation from a transparent body does. 'surface' puts it "
                   "all in the outermost cell, which is what convection to a "
                   "coolant does."),
        Param("orientation", "Which way a slab's thickness runs", kind="text",
              default="",
              help="Only for a planar stack, and only where something else "
                   "has to know: a curved body takes its direction from its "
                   "shape. An equivalent slab has a thickness and no "
                   "orientation, so its profiles are labelled 'depth' until "
                   "this says 'x', 'y' or 'z'."),
        Param("geometry", "Shape", kind="choice", default="planar",
              choices=["planar", "cylindrical", "spherical"],
              help="How the cells grow with depth. A slab's cells are all the "
                   "same size; a pellet's outer cells hold far more material "
                   "than its centre, and conduct across a larger face."),
        Param("length_z", "Cylinder height", default=1.0, unit="m", minimum=1e-12,
              help="Only used by a cylindrical stack, where the volume of a "
                   "shell depends on how tall it is. A domain wrapping this "
                   "sets it from the body's own volume."),
        Param("r_inner", "Inner radius", default=0.0, unit="m", minimum=0.0,
              help="Zero for a solid pellet. Nonzero makes it a tube or shell, "
                   "with `length` the wall thickness."),
        Param("k_of_T", "Conductivity against temperature", kind="text",
              default="",
              help="An expression in T, evaluated at each cell's own "
                   "temperature, overriding the constant above. Empty means "
                   "the constant. Example: 1.0 + 3000.0 / (T - 100.0)"),
        Param("cp_of_T", "Specific heat against temperature", kind="text",
              default="",
              help="An expression in T, evaluated at each cell's own "
                   "temperature, overriding the constant above. Empty means "
                   "the constant. A solid's specific heat commonly rises by "
                   "a third between room temperature and operating "
                   "temperature, which is the difference between a transient "
                   "that heats too fast and one that does not. Example: "
                   "296.7 + 0.0243 * T"),
    )
    FEEDTHROUGH = ("q_left", "q_right")
    # Which way its cells run. A stack divides a body through its thickness -
    # from one face to the other, or from the centre outward - which is not
    # the same direction as along a pin, and a profile that disagrees is
    # refused rather than reinterpreted.
    # What a stack's cells run along when its shape does not say. A slab has a
    # thickness and no orientation - the model knows a box is 20 mm through
    # and not which way round it sits - so "depth" is the honest label until
    # somebody states one. A curved body has no such ambiguity: its cells run
    # along a radius, and calling that "depth" too threw away the one piece of
    # spatial identity a consumer needs to check compatibility.
    AXIS = "depth"
    SHAPE_AXIS = {"cylindrical": "r", "spherical": "radius"}
    # How much the local material multiplies the constant conductivity and the
    # constant volumetric heat capacity, cell by cell. Set by whatever is
    # solving for composition; None means nothing is, and every cell is the
    # mixture the body started as.
    #
    # A callable rather than a list because the composition moves inside a
    # step: a table filled once per step would be describing the state at the
    # top of it while the temperatures beside it are the ones at this substage,
    # and the whole reason the state vector is shared is that those two are not
    # allowed to differ.
    k_scale = None
    c_scale = None

    def configure(self):
        # What this Python lacks is the machine's, not the study's - said as
        # `Unavailable`, as the integrator says it: the compile then asks for
        # an install rather than a fix, and the resolver never goes back on
        # it, which would make a study depend on the computer (stage 6b).
        from g4system import Unavailable
        if np is None:
            raise Unavailable(
                f"{self.name}: the conduction bar needs NumPy, and this Python "
                f"has not got it. Install it with `pip install -r "
                f"requirements.txt`.")
        # The conduction is the finite-element backend's (roadmap stage 5),
        # imported here rather than at the top: a solver worker imports this
        # module and never builds a bar, and need not have scikit-fem.
        try:
            import g4fem
        except ImportError as error:
            raise Unavailable(
                f"{self.name}: the conduction bar is solved by the finite-"
                f"element backend, which needs scikit-fem ({error}). Install "
                f"it with `pip install -r requirements.txt`.") from None
        n = int(self.p("n_nodes"))
        self._n = n
        self._dx = self.p("length") / n
        self._shape = str(self.p("geometry", "planar"))
        inner = float(self.p("r_inner", 0.0))
        if self._shape != "planar" and inner + self.p("length") <= 0:
            raise SystemError("a curved stack needs a positive outer radius")
        # Faces at inner..outer, cell centres halfway between. `length` is the
        # depth through the body either way, so a slab and a pellet of the
        # same thickness have the same number of cells at the same depths -
        # what differs is how much material each one holds, which the backend
        # integrates.
        faces = [inner + i * self._dx for i in range(n + 1)]
        # What a unit of depth is multiplied by to make a volume: a slab's
        # cross-section, a cylinder's height. A shell of a sphere needs none.
        extent = {"planar": self.p("area"),
                  "cylindrical": self.p("length_z", 1.0)}.get(self._shape, 1.0)
        # A held face is a held surface and a convective one passes its film
        # through the half cell; an insulated face is simply not there.
        held = tuple(face for face in ("left", "right")
                     if self.p(f"{face}_bc") == "fixed")
        exchanging = tuple(face for face in ("left", "right")
                           if self.p(f"{face}_bc") == "convective")
        try:
            self._stack = g4fem.Stack(self._shape, faces, extent,
                                      label=self.name)
            self._operator = self._stack.operator(held=held,
                                                  exchanging=exchanging)
        except g4fem.FemError as error:
            raise SystemError(str(error)) from None
        self._faces = list(self._stack.faces)
        self._centres = list(self._stack.centres)
        self._volumes = list(self._stack.volumes)
        capacity = self.p("rho") * self.p("cp")
        # Thermal capacity per cell, in J/K. Constant unless `cp_of_T` says
        # otherwise, in which case this is the value at the stated `cp` and
        # the expression scales it cell by cell as the body heats.
        self._cell_c = [capacity * v for v in self._volumes]
        # The conductance of the half cell between the outermost node and each
        # surface, which anything exchanging with a surface needs in series
        # with its own side - zero at the centre of a solid body.
        self._left_cond = self.p("k") * self._stack.surface_conductance("left")
        self._right_cond = (self.p("k")
                            * self._stack.surface_conductance("right"))
        # The same mesh as arrays, and as one frozen description. A derivative
        # is asked for thousands of times a run and the mesh does not change
        # between any two of them: profiling a 320-cell plate found the
        # geometry rebuilt five times per evaluation, which was more time than
        # the conduction itself.
        self._cell_c_array = np.array(self._cell_c, dtype=float)
        self._volume_array = np.array(self._volumes, dtype=float)
        self._volume_total = math.fsum(self._volumes)
        self._element_states = self._operator.element_states()
        self._geometry = {"shape": self._shape,
                          "faces": tuple(self._faces),
                          "centres": tuple(self._centres),
                          "volumes": tuple(self._volumes),
                          "areas": tuple(self._stack.areas)}
        self._code = None
        expression = str(self.p("k_of_T", "") or "").strip()
        if expression:
            self._code = compile_expr(expression, {"T"},
                                      where=f"{self.name}.k_of_T")
        self._cp_code = None
        expression = str(self.p("cp_of_T", "") or "").strip()
        if expression:
            self._cp_code = compile_expr(expression, {"T"},
                                         where=f"{self.name}.cp_of_T")

    def state_names(self):
        return [f"T{i + 1}" for i in range(int(self.p("n_nodes")))]

    def initial_state(self):
        return [self.p("T0")] * int(self.p("n_nodes"))

    def _k_at(self, temperature):
        """Conductivity where the body is this hot, relative to the constant."""
        if self._code is None:
            return 1.0
        value = eval_expr(self._code, {"T": temperature})
        if not math.isfinite(value) or value <= 0:
            raise SystemError(
                f"{self.name}: conductivity came out {value!r} at {temperature:g} K. "
                f"A conductivity must be finite and positive.")
        return value / self.p("k")

    def _cp_at(self, temperature):
        """Specific heat where the body is this hot, relative to the constant."""
        if self._cp_code is None:
            return 1.0
        value = eval_expr(self._cp_code, {"T": temperature})
        if not math.isfinite(value) or value <= 0:
            raise SystemError(
                f"{self.name}: specific heat came out {value!r} at "
                f"{temperature:g} K. A specific heat must be finite and "
                f"positive; a body that stores no heat has no transient.")
        return value / self.p("cp")

    def capacity_at(self, y):
        """Each cell's thermal capacity in J/K at the temperatures it holds."""
        if self._cp_code is None and self.c_scale is None:
            return list(self._cell_c)
        return [self.capacity_of(i, t) for i, t in enumerate(y)]

    def capacity_of(self, index, temperature):
        """One cell's thermal capacity in J/K, as it currently is.

        Temperature first, then composition. Both are multipliers on the
        constant the block was built with, so a body whose composition never
        changes gets exactly the number it always did.
        """
        value = self._cell_c[index] * self._cp_at(temperature)
        if self.c_scale is not None:
            value *= self._scaled(self.c_scale, index, temperature,
                                  "heat capacity")
        return value

    def _scaled(self, hook, index, temperature, what):
        """One multiplier from a composition hook, refused if it is not one."""
        value = float(hook(index, temperature))
        if not math.isfinite(value) or value <= 0:
            raise SystemError(
                f"{self.name}: the local composition put the {what} of cell "
                f"{index + 1} at {value!r} times its base value. A material "
                f"property has to stay finite and positive; a mixture law "
                f"that reaches zero is describing a cell made of nothing.")
        return value

    def k_at_end(self, which, temperature):
        """Conductivity in the cell against one outer surface, relative to
        the constant. The same multiplier the interior faces carry, applied to
        the one cell that half-shell actually crosses."""
        value = self._k_at(temperature)
        if self.k_scale is None:
            return value
        index = 0 if which == "left" else self._n - 1
        return value * self._scaled(self.k_scale, index, temperature,
                                    "conductivity")

    def k_at_face(self, index, temperature):
        """Conductivity at an interior face, relative to the constant.

        `index` is the face between cell `index` and cell `index + 1`. The
        composition multiplier is the harmonic mean of the two cells', which
        is the series-resistance answer and the one that keeps a face between
        an insulator and a conductor conducting like the insulator.
        """
        value = self._k_at(temperature)
        if self.k_scale is None:
            return value
        left = self._scaled(self.k_scale, index, temperature, "conductivity")
        right = self._scaled(self.k_scale, index + 1, temperature,
                             "conductivity")
        return value * 2.0 * left * right / (left + right)

    def conductivities(self, temps):
        """The conductivity each element of the backend's operator carries.

        One number while nothing varies. Where the conductivity follows
        temperature or composition, one per element: an element between two
        cells is a face, taken at the mean of the two, and an element against a
        surface is the half cell of the one cell beside it, taken at that
        cell's temperature - the surface holds no temperature of its own.
        """
        k = self.p("k")
        if self._code is None and self.k_scale is None:
            return k
        means = self._operator.element_means(temps)
        found = []
        for element, cells in enumerate(self._element_states):
            temperature = float(means[element])
            if len(cells) == 2:
                found.append(k * self.k_at_face(cells[0], temperature))
            else:
                which = "left" if cells[0] == 0 else "right"
                found.append(k * self.k_at_end(which, temperature))
        return found

    def surface_area(self, which):
        """The area of one end face, in m2, for whichever shape this is."""
        return self._stack.areas[0 if which == "left" else -1]

    def _conditions(self, u):
        """(held, film) as the backend takes them, from this call's inputs."""
        held, film = {}, {}
        for face in ("left", "right"):
            kind = self.p(f"{face}_bc")
            if kind == "fixed":
                held[face] = u[f"T_{face}"]
            elif kind == "convective":
                live = u.get(f"h_{face}", 0.0)
                film[face] = (live if live > 0 else self.p("h"), u[f"T_{face}"])
        return held, film

    def _boundary_flux(self, which, t_node, t_env, film=0.0):
        """Heat into the end node from outside. Positive means heating.

        A held face conducts through the half cell between the end node and
        the surface. A convective one puts the film in series with that half
        cell: `t_node` is a cell *centre*, and the heat has to conduct from
        there to the surface before the film can take it. Leaving that out
        treats the outermost node as if it were the surface, which puts every
        temperature in the body low by the half-cell drop - q*dx/(2*k*A), 27 K
        on a ten-cell steel plate carrying 4 kW - and it looks exactly like a
        well-converged answer. Both are the backend's surface flow.
        """
        kind = self.p("left_bc" if which == "left" else "right_bc")
        if kind == "insulated":
            return 0.0
        scale = self.p("k") * self.k_at_end(which, t_node)
        if kind == "fixed":
            return self._operator.surface_flow(which, scale, t_node, t_env)
        coefficient = film if film > 0 else self.p("h")
        return self._operator.surface_flow(which, scale, t_node, t_env,
                                           h=coefficient)

    def heating(self, u):
        """Power into each cell, in watts.

        Spread by volume rather than by node, which is the same thing for a
        slab and is not for a pellet: equal shares per node would put as much
        power into the centre cell as into an outer one holding hundreds of
        times the material.

        A `q_in` that arrived with a distribution behind it, on `q_in.profile`,
        is used cell by cell, remapped onto these cells conservatively - so a
        peaked profile stays peaked and still sums to the same watts.
        """
        q_in = u["q_in"]
        if not self.p("distribute_heat"):
            return [q_in] + [0.0] * (self._n - 1)
        field = u.get("q_in.profile")
        if field is not None:
            # This bar's cells run through the body's thickness. A heating
            # profile that runs some other way - along a pin, say, when this
            # is solving radial shells - has the same number of numbers and
            # means something entirely different, and remapping it would put
            # the power at the wrong depths without a word.
            axis = getattr(field, "axis", None)
            if axis is not None and axis != self.axis():
                raise SystemError(
                    f"{self.name}: the heating profile runs along {axis!r} and "
                    f"this stack solves along {self.axis()!r}. They divide the "
                    f"body in different directions, so one cannot be read as "
                    f"the other. Solve along the same direction, or hand it "
                    f"the total instead of the shape.")
            moved = field.remap(self._edges())
            if moved.kind == "total":
                shares = list(moved.values)
            else:
                shares = [v * w for v, w in zip(moved.values, self._volumes)]
            # The field says where *its* power went. `q_in` is the net of
            # everything crossing into this body, which is not the same
            # number: a deposited dose arrives on the same port with no
            # transport profile describing it, and convection and ambient
            # radiation arrive on it negative. Taking the field as the whole
            # answer dropped all of that quietly.
            #
            # So the remainder is whatever `q_in` is that the profile did not
            # account for, of either sign, and it is placed where this block
            # is told to place it. Its sign is not checked, because it cannot
            # be: a profile carrying 100 W against a net of 10 W is a profile
            # that is wrong by a factor of ten, or a body losing 90 W to its
            # coolant, and these two numbers do not say which. Refusing the
            # second to catch the first refused real cooling and caught
            # nothing that a wrong profile could not also produce with the
            # opposite sign.
            delivered = math.fsum(shares)
            remainder = q_in - delivered
            return [s + r for s, r in
                    zip(shares, self._allocate(remainder))]
        total = self._volume_total
        return [q_in * v / total for v in self._volumes]

    def _allocate(self, power):
        """
        Split one signed power across the cells, the way this block is told to.

        By volume, or all of it into the outermost cell. The choice matters
        because the two are physically different processes and give different
        answers: heat generated through a body and heat leaving its surface
        reach the same total and do not produce the same profile.
        """
        if str(self.p("heat_remainder", "volume")) == "surface":
            return [0.0] * (self._n - 1) + [power]
        volume = self._volume_total
        return [power * v / volume for v in self._volumes]

    def face_resistance(self, which, t_node):
        """K/W from the outermost cell's centre to the surface it faces.

        The conductance of that half shell, which the backend integrates for a
        held face too. Handed out as a resistance because anything exchanging
        with this surface needs it: a film coefficient describes the fluid
        side only, and the two are in series.
        """
        conductance = (self._left_cond if which == "left"
                       else self._right_cond) * self.k_at_end(which, t_node)
        return 1.0 / conductance if conductance > 0 else 0.0

    def axis(self):
        """The direction this stack's cells actually run along.

        A curved body answers from its shape. A slab answers `orientation` if
        one was stated and "depth" otherwise, because an equivalent slab
        genuinely has no orientation in the model and inventing one would let
        an axial profile be read as a through-thickness one without a word.
        """
        found = self.SHAPE_AXIS.get(self._shape)
        if found is not None:
            return found
        stated = str(self.p("orientation", "") or "").strip()
        return stated or self.AXIS

    def cell_geometry(self):
        """
        Where this bar's cells actually are, in metres.

        Handed out rather than reached into, because anything that wants to
        integrate over this body - a thermal stress, an expansion - needs the
        real radii and the real shell volumes, not the 0-to-1 coordinate a
        field travels in. Tuples, so a consumer cannot reshape the bar it is
        reading.
        """
        # The area of every face, the two outer surfaces included, is in
        # there too. Conduction never needed those - it uses the exact shell
        # conductance instead - but anything moving *substance* across a face
        # does, and a consumer deriving them from the volumes would be a
        # second opinion about the same mesh.
        #
        # Built once, at configure, rather than copied out on every call: the
        # tuples cannot be reshaped either, and nobody pays for four copies of
        # the mesh on every evaluation of the model.
        return dict(self._geometry)

    def _edges(self):
        """This bar's cells as a field's normalised coordinate, 0 to 1."""
        span = self._faces[-1] - self._faces[0]
        return [(r - self._faces[0]) / span for r in self._faces]

    def derivatives(self, t, y, u):
        temps = np.asarray(y, dtype=float)
        held, film = self._conditions(u)
        # Everything crossing into each cell: the faces between cells, and the
        # two surfaces as they are held or cooled. The backend's operator,
        # evaluated with one conductivity or one per element.
        flux_in = self._operator.flows(self.conductivities(temps), temps,
                                       held=held, film=film)
        flux_in = flux_in + self._heating_array(u)
        # dT/dt = q / (rho*cp(T)*V), each cell at its own temperature. This is
        # the pointwise form of rho*dh/dt = div(k grad T) + q with cp = dh/dT,
        # so it is the transient that a varying specific heat actually gives -
        # not the same as one constant cp chosen somewhere in the range. It is
        # a differential statement: energy is conserved to the integrator's
        # accuracy, not identically.
        if self._cp_code is None and self.c_scale is None:
            capacity = self._cell_c_array
        else:
            capacity = np.array(self.capacity_at(y), dtype=float)
        return (flux_in / capacity).tolist()

    def _heating_array(self, u):
        """`heating` as an array, without building a list in the usual case."""
        if (not self.p("distribute_heat")
                or u.get("q_in.profile") is not None):
            return np.array(self.heating(u), dtype=float)
        return u["q_in"] * self._volume_array / self._volume_total

    def jacobian_pattern(self):
        """
        Each cell's temperature moves with its own and its two neighbours'.

        The backend's operator says so: heat crosses one face at a time, a
        surface is passed straight to the cell against it, and a conductivity
        or specific heat that follows temperature is taken at the cell - or,
        across a face, at the mean of the two cells either side of it.
        Everything else arrives through an input, which the graph accounts
        for. A composition hook is the exception: it reads the inventory in
        whichever cell it is asked about, which this block cannot see, so with
        one attached the block declines to say.
        """
        if self.k_scale is not None or self.c_scale is not None:
            return None
        if getattr(self, "_operator", None) is None:
            self.configure()
        return self._operator.pattern()

    def outputs(self, t, y, u):
        temps = np.asarray(y, dtype=float)
        held, film = self._conditions(u)
        crossing = self._operator.face_flows(self.conductivities(temps), temps,
                                             held=held, film=film)
        return {
            "T_first": y[0],
            "T_mid": y[len(y) // 2],
            "T_last": y[-1],
            "T_max": max(y),
            "q_left": -crossing.get("left", 0.0),
            "q_right": -crossing.get("right", 0.0),
        }


@register
class Coolant(Block):
    TYPE = "coolant"
    LABEL = "Coolant flow"
    CATEGORY = "Thermal"
    DESCRIPTION = ("A stream at a given flow rate picking up heat from a wall: "
                   "q = h*A*(T_wall - T_fluid) and the fluid warms by q/(m_dot*cp) "
                   "as it passes. Enough to tell whether a loop can carry the load.")
    INPUTS = (Port("T_wall", "temperature", "K", default=350.0),
              Port("m_dot", "flow", "kg/s", default=0.1))
    OUTPUTS = (Port("q", "power", "W"), Port("T_out", "temperature", "K"),
               Port("dT", "temperature", "K"))
    PARAMS = (
        Param("T_in", "Inlet temperature", default=293.15, unit="K"),
        Param("cp", default=4182.0, unit="J/kg/K", minimum=1e-12),
        Param("h", "Film coefficient", default=5000.0, unit="W/m2/K", minimum=0.0),
        Param("area", "Wetted area", default=0.01, unit="m2", minimum=0.0),
    )

    def outputs(self, t, y, u):
        m_dot = max(u["m_dot"], 0.0)
        ua = self.p("h") * self.p("area")
        t_in = self.p("T_in")
        if m_dot <= 0:
            q = ua * (u["T_wall"] - t_in)
            return {"q": q, "T_out": t_in, "dT": 0.0}
        # Effectiveness form: the outlet approaches the wall exponentially rather
        # than linearly, which matters as soon as the flow is slow enough for the
        # stream to come near wall temperature.
        ntu = ua / (m_dot * self.p("cp"))
        effectiveness = 1.0 - math.exp(-ntu)
        d_t = effectiveness * (u["T_wall"] - t_in)
        q = m_dot * self.p("cp") * d_t
        return {"q": q, "T_out": t_in + d_t, "dT": d_t}


# ===========================================================================
# Fluid, electrical and mechanical - small concrete models, mostly as worked
# examples of what the generic blocks above can be shaped into.
# ===========================================================================

@register
class Tank(Block):
    TYPE = "tank"
    LABEL = "Tank"
    CATEGORY = "Other domains"
    DESCRIPTION = "Level from flow in and out, with an optional gravity drain."
    INPUTS = (Port("q_in", "flow", "m3/s"), Port("q_out", "flow", "m3/s"))
    OUTPUTS = (Port("level", "length", "m"), Port("volume", "volume", "m3"),
               Port("q_drain", "flow", "m3/s"))
    PARAMS = (
        Param("area", "Base area", default=1.0, unit="m2", minimum=1e-9),
        Param("level0", default=0.5, unit="m", minimum=0.0),
        Param("drain_coeff", default=0.0, unit="m2.5/s",
              help="Torricelli drain: q = coeff*sqrt(level). 0 disables it."),
        Param("max_level", default=1e30, unit="m"),
    )
    FEEDTHROUGH = "none"

    def state_names(self):
        return ["level"]

    def initial_state(self):
        return [self.p("level0")]

    def _drain(self, level):
        return self.p("drain_coeff") * math.sqrt(max(level, 0.0))

    def derivatives(self, t, y, u):
        level = y[0]
        net = u["q_in"] - u["q_out"] - self._drain(level)
        if level <= 0 and net < 0:
            return [0.0]
        if level >= self.p("max_level") and net > 0:
            return [0.0]
        return [net / self.p("area")]

    def outputs(self, t, y, u):
        level = min(max(y[0], 0.0), self.p("max_level"))
        return {"level": level, "volume": level * self.p("area"),
                "q_drain": self._drain(level)}


@register
class RCCircuit(Block):
    TYPE = "rc"
    LABEL = "RC circuit"
    CATEGORY = "Other domains"
    DESCRIPTION = ("A capacitor charged through a resistor from a driven voltage, "
                   "with an optional injected current - a detector preamplifier "
                   "input, a bias network, an integrating charge collector.")
    INPUTS = (Port("v_in", "voltage", "V"), Port("i_inject", "current", "A"))
    OUTPUTS = (Port("v_out", "voltage", "V"), Port("i", "current", "A"),
               Port("charge", "charge", "C"))
    PARAMS = (
        Param("R", default=1e6, unit="ohm", minimum=1e-12),
        Param("C", default=1e-9, unit="F", minimum=1e-18),
        Param("v0", default=0.0, unit="V"),
    )
    FEEDTHROUGH = ("i",)

    def state_names(self):
        return ["v"]

    def initial_state(self):
        return [self.p("v0")]

    def derivatives(self, t, y, u):
        i_r = (u["v_in"] - y[0]) / self.p("R")
        return [(i_r + u["i_inject"]) / self.p("C")]

    def outputs(self, t, y, u):
        return {"v_out": y[0], "i": (u["v_in"] - y[0]) / self.p("R"),
                "charge": y[0] * self.p("C")}


@register
class SpringMass(Block):
    TYPE = "spring_mass"
    LABEL = "Mass-spring-damper"
    CATEGORY = "Other domains"
    DESCRIPTION = ("m x'' + c x' + k x = F. A stage, a mount, a sample holder that "
                   "rings when something knocks it.")
    INPUTS = (Port("force", "force", "N"),)
    OUTPUTS = (Port("x", "length", "m"), Port("v", "velocity", "m/s"),
               Port("a", "acceleration", "m/s2"))
    PARAMS = (
        Param("mass", default=1.0, unit="kg", minimum=1e-12),
        Param("stiffness", default=100.0, unit="N/m", minimum=0.0),
        Param("damping", default=1.0, unit="N.s/m", minimum=0.0),
        Param("x0", default=0.0, unit="m"),
        Param("v0", default=0.0, unit="m/s"),
    )
    FEEDTHROUGH = ("a",)

    def state_names(self):
        return ["x", "v"]

    def initial_state(self):
        return [self.p("x0"), self.p("v0")]

    def _accel(self, y, force):
        return (force - self.p("damping") * y[1] - self.p("stiffness") * y[0]) / \
            self.p("mass")

    def derivatives(self, t, y, u):
        return [y[1], self._accel(y, u["force"])]

    def outputs(self, t, y, u):
        return {"x": y[0], "v": y[1], "a": self._accel(y, u["force"])}


# ===========================================================================
# Probes
# ===========================================================================

@register
class Reduction(Block):
    """
    One number from a field, by a rule stated where it can be read.

    Roadmap stage 4: a solver hands back its field, and which number of it a
    question wants - the peak, the mean over a face, the value at a bolt hole -
    is named here rather than chosen inside a bridge on the way out. A goal
    that names `reduce` is compiled into one of these after the field; the
    rules, and what each refuses, are `g4reduce`'s.
    """

    TYPE = "reduce"
    LABEL = "Reduce a field"
    CATEGORY = "Probes"
    DESCRIPTION = ("One number from a profile or a mesh field, by the rule "
                   "named: its total, its mean by volume or over a face, its "
                   "largest or smallest value, or the value at a place.")
    PARAMS = (
        Param("how", kind="text", default="max",
              help="sum, mean, volume_mean, surface_mean, surface_mean(face), "
                   "max, min, max(face), min(face), fraction_above(limit unit), "
                   "volume_above(limit unit), or probe(x, y, z) in metres, "
                   "where the body is placed - probe(x, y, z):rbf to name the "
                   "interpolation"),
        Param("rank", kind="choice", default="mesh_field",
              choices=["mesh_field", "profile"]),
        Param("quantity", kind="text", default="signal"),
        Param("region", kind="text", default="",
              help="The body the field is of - part of which number this is"),
        Param("unit", kind="text", default=""),
    )
    FEEDTHROUGH = "all"
    # The engine the field comes from, where one does - set by the compiler.
    # Once it has answered, a field still missing is not one yet to come.
    producer = None

    def input_specs(self):
        return [Port("in", self.p("quantity") or "signal", self.p("unit") or "",
                     rank=self.p("rank") or "mesh_field")]

    def not_yet(self):
        """Every port, until the engine its field comes from has answered:
        the number then is a placeholder, and no goal reads it (stage 7)."""
        answered = getattr(self.producer, "answered", None)
        if answered is None or answered():
            return ()
        return ("out",) + tuple(name for name, _unit in self._beside())

    def held_since(self):
        """Its ports hold what its engine's field held: from the time of the
        engine's last answer, where the engine says one is held."""
        held = getattr(self.producer, "held_since", None)
        if held is None:
            return {}
        times = set(held().values())
        if len(times) != 1:
            return {}
        at = times.pop()
        return {name: at for name in ("out",) + tuple(
            name for name, _unit in self._beside())}

    def _rule(self):
        """The parsed rule, or None where it does not parse (configure says)."""
        import g4reduce
        try:
            return g4reduce.parse(self.p("how"))
        except g4reduce.ReductionError:
            return None

    def _beside(self):
        """What this rule publishes beside its number, on a mesh field (stage
        7): where an extreme is, the bracket around a share."""
        import g4reduce
        how = self._rule()
        if how is None or (self.p("rank") or "mesh_field") != "mesh_field":
            return ()
        return g4reduce.BESIDE.get(how.operator, ())

    def output_specs(self):
        import g4reduce
        how = self._rule()
        if how is not None and how.operator in g4reduce.UNIT_OF:
            # A share is a fraction of the body, a volume is in the mesh's
            # measure: neither is in the quantity's own unit.
            out = Port("out", "signal", g4reduce.UNIT_OF[how.operator])
        else:
            out = Port("out", self.p("quantity") or "signal", self.p("unit") or "")
        return [out] + [Port(name, "signal", unit) for name, unit in self._beside()]

    def configure(self):
        import g4reduce
        try:
            self._how = g4reduce.parse(self.p("how"))
        except g4reduce.ReductionError as error:
            raise SystemError(f"{self.name}: {error}") from None
        if self._how.operator == "probe":
            # A probe is a one-point carry, and preCICE does it: said now, by
            # name, rather than when the field first arrives.
            import g4mapping
            usable, why = g4mapping.available()
            if not usable:
                from g4system import Unavailable
                raise Unavailable(f"{self.name} reads {self._how.text()}, a "
                                  f"one-point carry that preCICE does, and "
                                  f"preCICE is not reachable here: {why}")

    def outputs(self, t, y, u):
        import g4reduce
        value = u.get("in")
        beside = [name for name, _unit in self._beside()]
        answered = getattr(self.producer, "answered", None)
        if value is None and answered is not None and answered():
            producer = self.producer
            # The engine has answered, and sent no field: there is nothing to
            # take the number from, and 0.0 would be a number nobody computed
            # read as an answer (stage 7, review 1, F1).
            raise SystemError(
                f"{self.name}: {producer.name} has answered and sent no "
                f"{(self.p('rank') or 'mesh_field').replace('_', ' ')} of "
                f"{self.p('quantity')} in {self.p('region')}, so there is no "
                f"field to take {self._how.describe()} from")
        if value is None:
            # Nothing has been answered yet - an engine before its first call.
            # The number reads what the engine's own number reads then, the
            # port's default, rather than a value nobody computed.
            return dict({"out": 0.0}, **{name: 0.0 for name in beside})
        # Asked at every evaluation of the graph. The number is remembered by
        # g4reduce against what the field holds, not here: this block carries
        # nothing from one call to the next, so there is nothing of it for a
        # restart or a rewound sweep to put back.
        try:
            number, extra = g4reduce.reduce(value, self._how,
                                            label=f"input {self.name}.in",
                                            beside=True)
        except ValueError as error:
            if type(error).__name__ == "MappingUnavailable":
                from g4system import Unavailable
                raise Unavailable(str(error)) from None
            raise SystemError(f"{self.name}: {error}") from None
        return dict({"out": number}, **{name: extra.get(name, 0.0)
                                        for name in beside})


@register
class Probe(Block):
    TYPE = "probe"
    LABEL = "Probe"
    CATEGORY = "Probes"
    DESCRIPTION = ("Passes a signal through untouched while giving it a name worth "
                   "plotting, and keeps a running minimum, maximum and mean. Every "
                   "signal is recorded anyway - this is for the handful you want "
                   "to find quickly afterwards.")
    INPUTS = (Port("in"),)
    OUTPUTS = (Port("out"), Port("mean"), Port("min"), Port("max"))
    PARAMS = (Param("label", kind="text", default=""),)
    FEEDTHROUGH = "all"

    def state_names(self):
        return ["integral"]

    def initial_state(self):
        return [0.0]

    def configure(self):
        self._min = float("inf")
        self._max = float("-inf")
        self._t0 = None

    def derivatives(self, t, y, u):
        return [u["in"]]

    def outputs(self, t, y, u):
        value = u["in"]
        # Tracking extremes here means they follow every substep the integrator
        # takes, including rejected ones. That is deliberate: a peak the solver
        # looked at and stepped over is still a peak the system reached.
        if value < self._min:
            self._min = value
        if value > self._max:
            self._max = value
        if self._t0 is None:
            self._t0 = t
        elapsed = t - self._t0
        mean = y[0] / elapsed if elapsed > 0 else value
        return {"out": value, "mean": mean,
                "min": self._min if self._min < float("inf") else value,
                "max": self._max if self._max > float("-inf") else value}

    # -- what it carries ----------------------------------------------------
    #
    # The running extremes and the moment the mean is measured from. A resumed
    # run without them reports the minimum since the restart and calls it the
    # minimum of the run, which is the kind of wrong that reads as a result.
    #
    # `rewind` is deliberately not overridden away from doing nothing here: a
    # coupling sweep that was thrown away still evaluated a state, and this
    # block's stated purpose is to record every state the solver looked at,
    # rejected substeps included. `restore` does put them back, because an
    # abandoned step and a restart are both cases where the run is being told
    # a stretch of time did not happen.

    def carries_state(self):
        return True

    def recoverable(self):
        return True

    def rewind(self, snapshot):
        """A peak the solver looked at is a peak, sweep or no sweep."""

    def checkpoint(self):
        # None rather than the infinities, so a record stays ordinary JSON.
        return {"min": None if self._min == float("inf") else self._min,
                "max": None if self._max == float("-inf") else self._max,
                "t0": self._t0}

    def restore(self, snapshot):
        self._min = float("inf") if snapshot["min"] is None else snapshot["min"]
        self._max = float("-inf") if snapshot["max"] is None else snapshot["max"]
        self._t0 = snapshot["t0"]
