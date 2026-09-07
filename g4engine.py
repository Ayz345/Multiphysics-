"""
g4engine.py - external codes as participants in one model.

Geant4 is one of these. It is not the shape of the interface, and nothing in
this module knows what a photon is.

An engine is any code that can be handed a description of the system and asked
for numbers about it: a neutron transport code, a finite element solver, a CFD
run, a thermodynamic database, a spreadsheet, a shell script somebody wrote on
a Tuesday. What they have in common is the only thing this module models:

    you give it   the geometry, what each body is made of, and the current
                  value of the quantities it says it needs
    it gives back the quantities it says it produces, per body

Everything else - what language it is written in, whether it runs in this
process or as a subprocess on another machine, whether it takes microseconds or
an hour - is the adapter's problem, not the model's.

Usage modes
-----------
The same code answers different questions depending on when it is asked, so
*when* is a property of the use rather than of the engine:

    precompute   once, before the clock starts. Produces constants and tables
                 the model then reads for free. The cheapest way to use an
                 expensive code, and the one to reach for first.
    per_step     every macro step, with its inputs frozen. Fresh numbers at the
                 current state. The macro step is the coupling error.
    on_trigger   when a stated condition fires - the composition has drifted,
                 a temperature crossed a line. Refreshes a stale table without
                 paying for it every step.
    post         once, on the final state. Answers a question about where it
                 ended up rather than how it got there.

Data flow between engines
-------------------------
An adapter declares `produces` and `needs`, both as quantity names from the
catalog's vocabulary. That is all the compiler needs to wire them: whoever owns
a quantity is connected to whoever needs it, whether the two ends are two
engines, an engine and a domain, or two domains. There is no special case for
one code talking to another - a neutronics run feeding a thermal solver which
feeds a fuel performance code is three adapters and two edges, and none of them
knows about the others.

The exchange protocol
---------------------
`CommandAdapter` runs an arbitrary program and talks to it in JSON, which is
what lets a code participate without this app knowing anything about it:

    ->  {"protocol": "g4exchange/1", "usage": "per_step",
         "t0": 0.0, "t1": 60.0,
         "wants": [{"quantity": "dose_rate", "region": "Core"}],
         "regions": [{"name": "Core", "volume_m3": 1e-4, "mass_kg": 1.1,
                      "temperature": 900.0, "composition": {...}}],
         "geometry": {...},
         "inputs": {"temperature": {"Core": 900.0}, "k_eff": 1.02}}

`inputs` is keyed by quantity. A per-body quantity arrives as a dictionary of
bodies; a global one - k_eff, and anything else the catalog marks global -
arrives as a bare number.

    <-  {"protocol": "g4exchange/1",
         "values": {"dose_rate": {"Core": 1.5}},
         "log": ["ran 10000 histories"], "errors": []}

Write that and your code is a first-class part of the model.
"""

import json
import math
import os
import subprocess
import tempfile

import g4blocks
from g4system import (Block, Param, Port, SystemError,
                      lu_decompose, lu_solve)

MODULE_VERSION = 4

PROTOCOL = "g4exchange/1"

USAGE_MODES = ("precompute", "per_step", "on_trigger", "post")


# ===========================================================================
# What an adapter is asked, and what it answers
# ===========================================================================

class Request:
    """Everything an engine is told about the system before being asked."""

    def __init__(self, wants, regions, geometry=None, inputs=None,
                 t0=0.0, t1=0.0, usage="per_step", params=None):
        self.wants = list(wants)        # [(quantity, region or None)]
        self.regions = list(regions)    # [RegionSnapshot]
        self.geometry = geometry or {}  # the volume list, moved to t0
        self.inputs = inputs or {}      # {quantity: {region: value}}
        self.t0 = float(t0)
        self.t1 = float(t1)
        self.usage = usage
        self.params = dict(params or {})

    def quantities(self):
        return sorted({q for q, _r in self.wants})

    def region_names(self):
        return [r.name for r in self.regions]

    def to_dict(self):
        return {
            "protocol": PROTOCOL,
            "usage": self.usage,
            "t0": self.t0, "t1": self.t1,
            "wants": [{"quantity": q, "region": r} for q, r in self.wants],
            "regions": [r.to_dict() for r in self.regions],
            "geometry": self.geometry,
            "inputs": self.inputs,
            "params": self.params,
        }


class RegionSnapshot:
    """One body, as an engine needs to see it.

    Deliberately not a Region: an adapter should not have to import the app's
    object model to answer a question, and a subprocess cannot anyway."""

    def __init__(self, name, volume_m3=0.0, mass_kg=0.0, density=0.0,
                 temperature=293.15, composition=None, elements=None,
                 material=None, phase="solid"):
        self.name = name
        self.volume_m3 = volume_m3
        self.mass_kg = mass_kg
        self.density = density
        self.temperature = temperature
        self.composition = dict(composition or {})   # molecule -> mole fraction
        self.elements = dict(elements or {})         # symbol -> mass fraction
        self.material = material                     # a g4gen material entry
        self.phase = phase

    def to_dict(self):
        return {"name": self.name, "volume_m3": self.volume_m3,
                "mass_kg": self.mass_kg, "density": self.density,
                "temperature": self.temperature,
                "composition": self.composition, "elements": self.elements,
                "material": self.material, "phase": self.phase}

    @classmethod
    def from_region(cls, region, temperature=None):
        """Read one off a g4regions.Region, tolerating an empty one."""
        composition, elements, material, phase = {}, {}, None, "solid"
        density = 0.0
        if region.mixture:
            try:
                composition = {m.name: x for m, x in region.mixture.components}
                elements = region.mixture.element_mass_fractions()
                material = region.mixture.material_config(region.name)
                phase = region.mixture.dominant_phase()
                density = region.mixture.effective_density()
            except Exception:
                pass
        try:
            volume_m3, mass_kg = region.volume_m3(), region.mass_kg()
        except Exception:
            volume_m3, mass_kg = 0.0, 0.0
        return cls(region.name, volume_m3, mass_kg, density,
                   temperature if temperature is not None else region.temperature,
                   composition, elements, material, phase)


class Response:
    """
    What came back. Values are keyed (quantity, region); region None is global.

    `coefficients` is the other half, and for anything fast it is the important
    half. A value is what the engine measured at one instant; a coefficient is
    how that measurement *responds*, and a domain holding a coefficient can be
    integrated at the solver's own resolution long after the engine has stopped
    running. A transport code that reports a Doppler coefficient and a set of
    delayed-neutron fractions has said everything needed to follow a power
    excursion in milliseconds, having itself run once.
    """

    def __init__(self, values=None, log=None, errors=None, coefficients=None):
        self.values = dict(values or {})
        self.coefficients = dict(coefficients or {})
        self.log = list(log or [])
        self.errors = list(errors or [])

    def get(self, quantity, region=None, default=0.0):
        return self.values.get((quantity, region), default)

    def ok(self):
        return not self.errors

    def validate(self, wants=()):
        """Reject incomplete or invalid answers before publishing any values."""
        problems = list(self.errors)
        for quantity, region in wants:
            if (quantity, region) not in self.values:
                problems.append(f"missing required output {_port_name(quantity, region)}")
        for key, value in self.values.items():
            if not isinstance(key, tuple) or len(key) != 2:
                problems.append(f"invalid output key {key!r}")
                continue
            try:
                finite = not isinstance(value, bool) and math.isfinite(float(value))
            except (ValueError, TypeError, OverflowError):
                finite = False
            if not finite:
                problems.append(f"non-finite or non-numeric output {_port_name(*key)}: {value!r}")

        def check_coefficients(value, path):
            if isinstance(value, dict):
                for key, item in value.items():
                    check_coefficients(item, f"{path}.{key}")
            elif isinstance(value, (list, tuple)):
                for index, item in enumerate(value):
                    check_coefficients(item, f"{path}[{index}]")
            elif (not isinstance(value, (int, float)) or isinstance(value, bool)
                  or not math.isfinite(value)):
                problems.append(f"non-finite or non-numeric coefficient {path}: {value!r}")

        check_coefficients(self.coefficients, "coefficients")
        return problems

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            return cls(errors=["engine response must be a JSON object"])
        if data.get("protocol", PROTOCOL) != PROTOCOL:
            return cls(errors=[f"unsupported engine protocol {data['protocol']!r}"])
        values = {}
        try:
            for quantity, per_region in (data.get("values") or {}).items():
                if isinstance(per_region, dict):
                    for region, value in per_region.items():
                        key = None if region in ("", "*", "global") else region
                        values[(quantity, key)] = value
                else:
                    values[(quantity, None)] = per_region
            response = cls(values, data.get("log"), data.get("errors"),
                           data.get("coefficients"))
        except (TypeError, ValueError, AttributeError) as e:
            return cls(errors=[f"malformed engine response: {e}"])
        response.errors = response.validate()
        if not response.errors:
            response.values = {key: float(value) for key, value in values.items()}
        return response

    def __repr__(self):
        return f"<Response {len(self.values)} values, {len(self.errors)} errors>"


# ===========================================================================
# Adapters
# ===========================================================================

class Adapter:
    """
    One way of getting numbers out of an external code.

    A subclass implements `evaluate`. Everything else has a default that does
    the harmless thing, so an adapter that is only ever precomputed does not
    have to think about macro steps.
    """

    ID = "adapter"
    LABEL = "An external code"
    PRODUCES = ()          # quantity names it can supply
    NEEDS = ()             # quantity names it wants supplied to it
    PARAMS = ()
    SCOPE = "region"       # "region" or "global": how its answers are keyed
    HEAT_INCLUDES_DOSE = False  # true only when W and Gy/s describe the same deposition

    def __init__(self, name, params=None):
        self.name = name
        self.params = {p.name: p.default for p in self.PARAMS}
        if params:
            for key, value in params.items():
                self.params[key] = value
        self._prepared = False

    def p(self, key, default=None):
        return self.params.get(key, default)

    # -- lifecycle -----------------------------------------------------------
    def available(self):
        """(usable, why not). Checked before a run rather than during one."""
        return True, ""

    def prepare(self, ctx=None):
        """Compile, build, open a file - whatever costs once rather than often."""
        self._prepared = True

    def evaluate(self, request, ctx=None):
        raise NotImplementedError

    def finish(self, ctx=None):
        """Release anything held. Called whether or not the run succeeded."""

    def produces(self):
        return list(self.PRODUCES)

    def needs(self):
        return list(self.NEEDS)

    def supplies(self, quantity):
        """
        Whether this adapter can answer for a quantity.

        Asked rather than compared against `produces()`, because some answers
        are named for something the adapter cannot know until it runs - a rate
        per species, an amount per phase. An adapter with a family of those
        says so by overriding this; the compiler does not need to know which
        adapter it is talking to.
        """
        return quantity in self.produces()

    def describe(self):
        return self.LABEL

    def __repr__(self):
        return f"<{type(self).__name__} {self.name!r}>"


class AnalyticAdapter(Adapter):
    """
    An engine that is a formula.

    Not a toy: a great many couplings in a real model are a correlation someone
    fitted, and making that a first-class engine means it is wired, logged and
    reported exactly like a code that takes an hour. It is also the only adapter
    that can be tested without anything installed, which makes it what the rest
    of this module is tested against.

    Formulas go through the same restricted-arithmetic parser as everything
    else, and may use `t`, and any quantity this adapter declares it needs,
    under the name `<quantity>` for a global or `<quantity>_<region>` per body.
    """

    ID = "analytic"
    LABEL = "A formula"

    def __init__(self, name, params=None, produces=None, needs=None,
                 formulas=None, scope="region"):
        super().__init__(name, params)
        self._produces = list(produces or [])
        self._needs = list(needs or [])
        self.formulas = dict(formulas or {})    # quantity -> expression
        self.SCOPE = scope
        self._code = {}

    def produces(self):
        return list(self._produces)

    def needs(self):
        return list(self._needs)

    def prepare(self, ctx=None):
        allowed = {"t"} | set(self._needs)
        for quantity in self._produces:
            expression = self.formulas.get(quantity, "0")
            # Per-region names are only known once the regions are, so the
            # compile allows any name and evaluation supplies what it has.
            self._code[quantity] = (expression, allowed)
        self._prepared = True

    def evaluate(self, request, ctx=None):
        values = {}
        for quantity, region in request.wants:
            expression = self.formulas.get(quantity)
            if expression is None:
                continue
            # The snapshot goes in first, as a description of the body, and
            # the wired inputs go on top. The other order looks harmless and is
            # not: a snapshot carries the temperature the body *started* at, so
            # letting it overwrite a live input silently freezes the feedback
            # loop while every other sign of life - the calls, the logs, the
            # values arriving - carries on looking correct.
            env = {"t": request.t1}
            snapshot = next((r for r in request.regions if r.name == region), None)
            if snapshot is not None:
                env["mass_kg"] = snapshot.mass_kg
                env["volume_m3"] = snapshot.volume_m3
                env["density"] = snapshot.density
                env["temperature"] = snapshot.temperature
            for needed, per_region in request.inputs.items():
                if isinstance(per_region, dict):
                    env[needed] = per_region.get(region, 0.0)
                    for other, value in per_region.items():
                        env[f"{needed}_{_ident(other)}"] = value
                else:
                    env[needed] = per_region
            try:
                code = g4blocks.compile_expr(expression, set(env),
                                             where=f"{self.name}.{quantity}")
                values[(quantity, region)] = float(g4blocks.eval_expr(code, env))
            except SystemError as e:
                return Response(errors=[str(e)])
        return Response(values)


class TableAdapter(Adapter):
    """
    An engine whose answer was worked out earlier and written down.

    This is how the result of *any* external code gets into a model without the
    app knowing anything about that code: run it however you like, write a
    table, point at the file. It is also what a precompute run leaves behind, so
    an expensive engine is paid for once and read for free afterwards.

    The file is JSON: {"values": {"<quantity>": {"<region>": number}}}, which is
    the same shape a live engine returns.
    """

    ID = "table"
    LABEL = "A table worked out earlier"
    PARAMS = (Param("path", "Table file", kind="path", default=""),)

    def __init__(self, name, params=None, produces=None):
        super().__init__(name, params)
        self._produces = list(produces or [])
        self._table = None

    def produces(self):
        if self._table is not None:
            return sorted({q for q, _r in self._table.values})
        return list(self._produces)

    def available(self):
        path = self.p("path", "")
        if not path:
            return False, "no table file was given"
        if not os.path.exists(path):
            return False, f"{path} does not exist"
        return True, ""

    def prepare(self, ctx=None):
        path = self.p("path", "")
        try:
            with open(path, encoding="utf-8") as fh:
                self._table = Response.from_dict(json.load(fh))
        except Exception as e:
            raise SystemError(f"{self.name}: could not read {path}: {e}")
        self._prepared = True

    def evaluate(self, request, ctx=None):
        if self._table is None:
            self.prepare(ctx)
        if self._table.errors:
            return Response(errors=self._table.errors)
        values = {}
        for quantity, region in request.wants:
            if (quantity, region) in self._table.values:
                values[(quantity, region)] = self._table.values[(quantity, region)]
            elif (quantity, None) in self._table.values:
                values[(quantity, region)] = self._table.values[(quantity, None)]
        return Response(values, log=[f"read {len(values)} values from a table"],
                        coefficients=self._table.coefficients)


class CommandAdapter(Adapter):
    """
    An engine that is another program.

    The general case, and the reason this module is not shaped around any one
    code. The program is handed a JSON request on standard input and is expected
    to write a JSON response to standard output; anything it writes to standard
    error is logged rather than treated as failure, because a great many
    scientific codes are chatty on stderr while working perfectly.

    Nothing about the program is assumed: it may be a Python script, a compiled
    binary, a shell wrapper around a queue submission. If it can read JSON and
    write JSON it can take part in the model.
    """

    ID = "command"
    LABEL = "Another program"
    PARAMS = (
        Param("command", "Program to run", kind="text", default=""),
        Param("workdir", "Working directory", kind="path", default=""),
        Param("timeout", "Seconds to wait", kind="float", default=600.0),
    )

    def __init__(self, name, params=None, produces=None, needs=None):
        super().__init__(name, params)
        self._produces = list(produces or [])
        self._needs = list(needs or [])

    def produces(self):
        return list(self._produces)

    def needs(self):
        return list(self._needs)

    def available(self):
        command = str(self.p("command", "")).strip()
        if not command:
            return False, "no command was given"
        return True, ""

    def evaluate(self, request, ctx=None):
        command = str(self.p("command", "")).strip()
        if not command:
            return Response(errors=[f"{self.name}: no command to run"])
        payload = json.dumps(request.to_dict())
        workdir = self.p("workdir", "") or None
        try:
            finished = subprocess.run(
                command, shell=True, input=payload, capture_output=True,
                text=True, cwd=workdir or None,
                timeout=float(self.p("timeout", 600.0)))
        except subprocess.TimeoutExpired:
            return Response(errors=[f"{self.name}: timed out after "
                                    f"{self.p('timeout')} s"])
        except OSError as e:
            return Response(errors=[f"{self.name}: could not run it: {e}"])

        log = [line for line in (finished.stderr or "").splitlines() if line.strip()]
        if finished.returncode != 0:
            return Response(log=log, errors=[
                f"{self.name}: exited {finished.returncode}. "
                f"{(log or ['no message'])[-1]}"])
        text = (finished.stdout or "").strip()
        if not text:
            return Response(log=log, errors=[f"{self.name}: wrote nothing back"])
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            return Response(log=log, errors=[
                f"{self.name}: its output is not JSON ({e}). "
                f"First line: {text.splitlines()[0][:120]!r}"])
        response = Response.from_dict(data)
        response.log = log + response.log
        return response


class Geant4Adapter(Adapter):
    """
    Geant4 transport, as one engine among several.

    Wraps the project generation and per-volume scoring that already exist in
    g4field, so nothing about the transport changes - what changes is that it
    now sits behind the same interface as everything else and is wired by the
    same rule.
    """

    ID = "geant4"
    LABEL = "Geant4 - Monte Carlo particle transport"
    PRODUCES = ("dose_rate", "niel_rate", "heat_source")
    NEEDS = ()
    HEAT_INCLUDES_DOSE = True
    PARAMS = (
        Param("events_per_step", "Events per invocation", kind="int",
              default=1000, minimum=1),
        Param("rate", "Beam rate", kind="float", default=1e9, unit="1/s"),
        Param("energy_MeV", "Beam energy", kind="float", default=6.0, unit="MeV"),
        Param("particle", "Particle", kind="text", default=""),
        Param("niel_fraction", "NIEL fraction", kind="float", default=0.0),
        Param("geant4_dir", "Geant4 install", kind="path", default=""),
        Param("workdir", "Build folder", kind="path", default=""),
        Param("cache_tolerance", "Relative energy tolerance for cached transport",
              kind="float", default=0.0, minimum=0.0),
        Param("timeout", "Transport timeout", default=1800.0, unit="s", minimum=1.0),
    )

    def __init__(self, name, params=None):
        super().__init__(name, params)
        self.spec = None                # set by the compiler
        self.runtime_config = None
        self._block = None

    def available(self):
        try:
            import g4build
        except ImportError as e:
            return False, f"g4build is not importable: {e}"
        try:
            found = g4build.find_geant4_cmake_dir(self.p("geant4_dir") or None)
        except g4build.Geant4NotFound:
            found = None
        if found:
            return True, ""
        return False, ("no Geant4 installation was found. Set one on the "
                       "Generate page, or use a table instead.")

    def prepare(self, ctx=None):
        import g4field
        self._block = g4field.Geant4Field(self.name, dict(self.params))
        self._block.spec = self.spec
        self._block.runtime_config = self.runtime_config
        self._block.configure()
        self._prepared = True

    def evaluate(self, request, ctx=None):
        if self._block is None:
            self.prepare(ctx)
        try:
            self._block.set_transport_state(request.geometry, request.regions)
            inputs = {port.name: port.default for port in self._block.input_specs()}
            for name in inputs:
                if name in request.inputs and not isinstance(request.inputs[name], dict):
                    inputs[name] = request.inputs[name]
            raw = self._block.advance(request.t0, request.t1, inputs, ctx)
        except Exception as e:
            return Response(errors=[f"{self.name}: {e}"])
        if not raw or raw.get("ok") != 1.0:
            return Response(errors=[f"{self.name}: transport did not produce a valid result"])
        values = {}
        for key, value in (raw or {}).items():
            if key.startswith("dose_"):
                values[("dose_rate", key[5:])] = value
            elif key.startswith("niel_"):
                values[("niel_rate", key[5:])] = value
            elif key.startswith("power_"):
                values[("heat_source", key[6:])] = value
        return Response(values)

    def finish(self, ctx=None):
        if self._block is not None:
            try:
                self._block.finish(ctx)
            except Exception:
                pass


ADAPTERS = {cls.ID: cls for cls in
            (AnalyticAdapter, TableAdapter, CommandAdapter, Geant4Adapter)}


def native_adapters():
    """The native bridges, asked for rather than listed here.

    Imported late and only on demand: g4native imports this module, and a
    machine with no solver installed must still open the app.
    """
    try:
        import g4native
    except ImportError:
        return {}
    return dict(g4native.NATIVE)


def make_adapter(kind, name, params=None, **extra):
    native = native_adapters()
    if kind in native:
        return native[kind](name, params, **extra)
    cls = ADAPTERS.get(kind)
    if cls is None:
        known = sorted(set(ADAPTERS) | set(native))
        raise SystemError(f"unknown engine adapter {kind!r}. "
                          f"Known: {', '.join(known)}")
    return cls(name, params, **extra)


def _ident(name):
    out = "".join(c if c.isalnum() or c == "_" else "_" for c in str(name))
    return out.strip("_") or "x"


# ===========================================================================
# Standing in for an engine between its calls
#
# An engine cannot be part of the state vector. A Monte Carlo run cannot be
# asked for a derivative, it takes seconds to minutes, and the integrator wants
# an answer a hundred times per macro step - so the engine itself has to stay
# outside, stepping at its own cadence.
#
# What can go inside is a stand-in. Between calls, the engine's answer is
# represented as a local linear response in the quantities it consumes:
#
#     dose_rate(T) ~= dose_rate(T0) + d(dose_rate)/dT * (T - T0)
#
# evaluated at whatever T the integrator has reached at that substep, and
# refreshed the next time the engine actually runs. The engine is still called
# ten times; the model now sees a smooth, differentiable response instead of a
# staircase, so the feedback resolves at the integrator's own resolution rather
# than at the macro step's.
#
# The slope comes from the engine's own history - the secant between the last
# two calls - so nothing extra is run to get it. An adapter that can report its
# own sensitivities can supply them directly instead, which is better where it
# exists and rare where it does not.
#
# The honest limits, both enforced below:
#
#   * With one sample there is no slope, so it behaves exactly as a held
#     constant until a second call gives it one.
#   * A linear extrapolation run far from where it was fitted is a fiction.
#     The step it is allowed to make is capped at the size of the last step the
#     engine actually reported, and beyond that it flattens rather than
#     continuing to a number nobody measured.
# ===========================================================================

class Surrogate:
    """A differentiable stand-in for one engine, valid near its last call."""

    def __init__(self, name, produces=(), needs=(), regions=(), damping=1.0):
        self.name = name
        self.produces = list(produces)      # quantity names it supplies
        self.needs = list(needs)            # quantity names it responds to
        self.regions = list(regions)
        self.damping = float(damping)       # how far past the last step to trust
        self.basis = {}                     # (quantity, region) -> input at fit
        self.values = {}                    # (quantity, region) -> output at fit
        self.slopes = {}                    # (out, in) -> d out / d in
        self.last_span = {}                 # (out) -> |change| at the last call
        self.input_span = {}                # (in)  -> |change| at the last call
        self.history = []                   # recent (inputs, outputs) pairs
        self.samples = 0
        self.extrapolations = 0
        self.clamped = 0

    # -- learning ---------------------------------------------------------
    HISTORY = 12          # calls kept for the fit; older ones stop being true

    def update(self, inputs, outputs, sensitivities=None):
        """
        Take one real engine call and re-fit around it.

        `sensitivities` is the engine's own dOut/dIn where it can report them.
        Without it the slopes are fitted by least squares over the last several
        calls, which is what lets an output depend on more than one input:
        a secant between two calls attributes the whole change to every input
        that moved, so with two bodies heating at once it double counts, and
        the more inputs there are the worse it gets. Least squares separates
        them, and falls back to a secant while there are too few calls to
        separate anything.
        """
        self.history.append((dict(inputs), dict(outputs)))
        del self.history[:-self.HISTORY]

        if self.samples and not sensitivities:
            for out_key, new_value in outputs.items():
                old_value = self.values.get(out_key)
                if old_value is not None:
                    self.last_span[out_key] = abs(new_value - old_value)
            self._fit()
        if sensitivities:
            self.slopes.update(sensitivities)
        for in_key, new_input in inputs.items():
            old_input = self.basis.get(in_key)
            if old_input is not None:
                span = abs(new_input - old_input)
                if span > 0:
                    self.input_span[in_key] = span
        self.basis = dict(inputs)
        self.values = dict(outputs)
        self.samples += 1

    # -- answering --------------------------------------------------------
    def value(self, quantity, region, current):
        """
        What the engine would say now, given where the state has moved to.

        `current` is {(quantity, region): value} read from the live state.
        Returns None when this surrogate has nothing to say about that
        quantity, so the caller can fall back to a port.
        """
        key = (quantity, region)
        if key not in self.values:
            return None
        base = self.values[key]
        if self.samples < 2:
            return base                     # no slope yet: a held constant

        change = 0.0
        for in_key, now in current.items():
            slope = self.slopes.get((key, in_key))
            if slope is None:
                continue
            start = self.basis.get(in_key)
            if start is None:
                continue
            change += slope * (now - start)

        if change:
            self.extrapolations += 1
        span = self.last_span.get(key)
        if span is not None and span > 0:
            cap = self.damping * span
            if abs(change) > cap:
                # Past where the engine has actually been. Flatten rather than
                # carry a straight line into territory nobody measured.
                change = cap if change > 0 else -cap
                self.clamped += 1
        return base + change

    def _fit(self):
        """
        Least squares for d(output)/d(input) over the calls kept.

        Solved through the normal equations with a small ridge term, which is
        enough for the handful of inputs an engine actually responds to and
        keeps the fit from blowing up when two of them move together.
        """
        if len(self.history) < 2:
            return
        in_keys = sorted({k for sample, _out in self.history for k in sample})
        out_keys = sorted({k for _in, sample in self.history for k in sample})
        if not in_keys or not out_keys:
            return
        if len(self.history) < len(in_keys) + 1:
            self._fit_secant(in_keys, out_keys)
            return

        base_in = self.history[-1][0]
        rows = []
        for sample, _out in self.history:
            rows.append([sample.get(k, 0.0) - base_in.get(k, 0.0)
                         for k in in_keys])
        n = len(in_keys)
        ridge = 1e-12
        normal = [[sum(r[i] * r[j] for r in rows) + (ridge if i == j else 0.0)
                   for j in range(n)] for i in range(n)]
        try:
            lu, perm = lu_decompose([row[:] for row in normal])
        except Exception:
            self._fit_secant(in_keys, out_keys)
            return

        base_out = self.history[-1][1]
        for out_key in out_keys:
            targets = [sample.get(out_key, 0.0) - base_out.get(out_key, 0.0)
                       for _in, sample in self.history]
            rhs = [sum(rows[r][i] * targets[r] for r in range(len(rows)))
                   for i in range(n)]
            try:
                solution = lu_solve(lu, perm, rhs)
            except Exception:
                continue
            for i, in_key in enumerate(in_keys):
                if abs(solution[i]) > 1e-30:
                    self.slopes[(out_key, in_key)] = solution[i]

    def _fit_secant(self, in_keys, out_keys):
        """Two calls and one input that moved: the only honest fit available."""
        if len(self.history) < 2:
            return
        (prev_in, prev_out), (now_in, now_out) = self.history[-2], self.history[-1]
        moved = [k for k in in_keys
                 if abs(now_in.get(k, 0.0) - prev_in.get(k, 0.0)) > 1e-12]
        if len(moved) != 1:
            return                  # cannot tell which input did it
        key = moved[0]
        step = now_in[key] - prev_in.get(key, 0.0)
        for out_key in out_keys:
            if out_key in prev_out and out_key in now_out:
                self.slopes[(out_key, key)] = \
                    (now_out[out_key] - prev_out[out_key]) / step

    def drift(self, current):
        """
        How far the inputs have moved from the fit, as a multiple of the last
        step the engine itself reported. One means "as far as the last time it
        was re-measured", which is the natural place to re-measure again.
        """
        if not self.basis:
            return 0.0
        worst = 0.0
        for key, now in current.items():
            start = self.basis.get(key)
            if start is None:
                continue
            step = self.input_span.get(key)
            if not step:
                continue
            worst = max(worst, abs(now - start) / step)
        return worst

    def report(self):
        if self.samples < 2:
            return (f"{self.name}: held constant between calls - it needs two "
                    f"calls before it has a slope to follow.")
        text = (f"{self.name}: {len(self.slopes)} response slopes from "
                f"{self.samples} calls, evaluated continuously between them.")
        if self.clamped:
            text += (f" Clamped {self.clamped} times at the edge of what the "
                     f"engine has actually reported - shorten the macro step "
                     f"if that is often.")
        return text


# ===========================================================================
# An engine in the graph
# ===========================================================================

class EngineBlock(Block):
    """
    One adapter, used one way, as a node in the model.

    A per-step engine is a macro block, which is the right shape for it: a
    Monte Carlo run or a finite element solve cannot be asked for a derivative,
    so it steps itself with its inputs frozen and its outputs held constant. A
    precomputed one is not a macro block at all - it runs during configure and
    is a constant thereafter, which is exactly what makes an expensive code
    affordable inside a long integration.
    """

    TYPE = "engine"
    LABEL = "External engine"
    CATEGORY = "System"
    FEEDTHROUGH = "none"

    def __init__(self, name, adapter=None, usage="per_step", regions=(),
                 wants=(), every=1, trigger=None):
        super().__init__(name)
        self.adapter = adapter
        self.usage = usage
        self.regions = list(regions)        # RegionSnapshot providers
        self.wants = list(wants)            # [(quantity, region)]
        self.every = max(int(every), 1)     # for on_trigger: every N steps
        self.trigger = trigger              # callable(t, u) -> bool
        self.drift_threshold = 0.0          # re-run when the inputs move this far
        self.geometry_at = None             # callable(t) -> geometry config
        self.snapshot_at = None             # callable(t, u) -> [RegionSnapshot]
        self._held = {}
        self._step = 0
        self.log_lines = []
        # The stand-in the coupled model reads between calls. Given to it by
        # the compiler; without one this block behaves exactly as before.
        self.surrogate = None
        self.coefficient_sink = None    # the CoupledModel, when there is one
        self._last_inputs = {}

    # -- declaration ---------------------------------------------------------
    def output_specs(self):
        ports = []
        for quantity, region in self.wants:
            ports.append(Port(_port_name(quantity, region), quantity,
                              _unit_of(quantity), default=0.0))
        return ports

    def input_specs(self):
        """
        One port per thing this engine needs - per body, or once.

        The scope matters: k_eff is one number for the whole model, so asking
        for it per body would build ports nothing produces, and the engine
        would be handed a zero while the value sat unconnected a few lines
        away.
        """
        ports = []
        for quantity in (self.adapter.needs() if self.adapter else []):
            if _scope_of(quantity) == "global":
                ports.append(Port(quantity, quantity, _unit_of(quantity),
                                  default=0.0))
                continue
            for region in self.regions:
                ports.append(Port(_port_name(quantity, region), quantity,
                                  _unit_of(quantity), default=0.0))
        return ports

    def is_macro(self):
        return self.usage in ("per_step", "on_trigger")

    # -- lifecycle -----------------------------------------------------------
    def configure(self):
        if self.usage not in USAGE_MODES:
            raise SystemError(f"{self.name}: unknown engine usage {self.usage!r}")
        if self.adapter is None:
            raise SystemError(f"{self.name} has no adapter behind it")
        usable, why = self.adapter.available()
        if not usable:
            raise SystemError(f"{self.name}: {why}")
        self.adapter.prepare()
        self._held = {port.name: 0.0 for port in self.output_specs()}
        self._step = 0
        self._last_inputs = {}
        self.log_lines = []
        if self.surrogate is not None:
            self.surrogate.__init__(
                self.surrogate.name, self.surrogate.produces,
                self.surrogate.needs, self.surrogate.regions,
                self.surrogate.damping)

    def is_initial(self):
        return self.usage == "precompute"

    def initialize(self, t, u, ctx):
        self._invoke(t, t, u, ctx)
        return dict(self._held)

    def is_post(self):
        return self.usage == "post"

    def postprocess(self, t, u, ctx):
        self._invoke(t, t, u, ctx)
        return dict(self._held)

    def finish(self, ctx):
        if self.adapter is not None:
            self.adapter.finish(ctx)

    # -- running -------------------------------------------------------------
    def advance(self, t0, t1, u, ctx):
        self._step += 1
        if self.usage == "on_trigger" and not self._fires(t0, u):
            return dict(self._held)
        self._invoke(t0, t1, u, ctx)
        return dict(self._held)

    def outputs(self, t, y, u):
        return dict(self._held)

    def _fires(self, t, u):
        """
        Whether to actually run the code this step.

        A clock is the wrong test for a system that changes unevenly: a rod
        withdrawal wants the transport re-measured, and the hour of steady
        operation after it does not. So the default is drift - re-run when the
        quantities this engine responds to have moved further than the last
        step it was fitted over, which is exactly the point where the stand-in
        stops being trustworthy.
        """
        if self.trigger is not None:
            try:
                return bool(self.trigger(t, u))
            except Exception:
                return True
        if self.drift_threshold and self.surrogate is not None:
            moved = self.surrogate.drift(self._read_inputs(u))
            if moved >= self.drift_threshold:
                return True
        return (self._step - 1) % self.every == 0

    def _read_inputs(self, u):
        out = {}
        for quantity in (self.adapter.needs() if self.adapter else []):
            if _scope_of(quantity) == "global":
                out[(quantity, None)] = u.get(quantity, 0.0)
                continue
            for region in self.regions:
                out[(quantity, region)] = u.get(_port_name(quantity, region), 0.0)
        return out

    def _invoke(self, t0, t1, u, ctx):
        snapshots = []
        if self.snapshot_at is not None:
            snapshots = self.snapshot_at(t0, u)
        geometry = self.geometry_at(t0) if self.geometry_at else {}
        inputs = {}
        for quantity in (self.adapter.needs() if self.adapter else []):
            # Mirrors input_specs: a global quantity is one number, and arrives
            # as one, rather than as a dictionary keyed by bodies that all hold
            # the same value.
            if _scope_of(quantity) == "global":
                inputs[quantity] = u.get(quantity, 0.0)
                continue
            inputs[quantity] = {region: u.get(_port_name(quantity, region), 0.0)
                                for region in self.regions}

        request = Request(self.wants, snapshots, geometry, inputs,
                          t0=t0, t1=t1, usage=self.usage, params=dict(self.params))
        response = self.adapter.evaluate(request, ctx)
        if not isinstance(response, Response):
            raise SystemError(f"{self.name}: adapter must return a Response")
        self._last_inputs = {}
        for quantity, per_region in inputs.items():
            if isinstance(per_region, dict):
                for region, value in per_region.items():
                    self._last_inputs[(quantity, region)] = value
            else:
                self._last_inputs[(quantity, None)] = per_region
        for line in response.log:
            self.log_lines.append(line)
            if ctx is not None:
                ctx.log(f"[{self.name}] {line}")
        problems = response.validate(self.wants)
        if problems:
            raise SystemError(f"{self.name}: " + "; ".join(problems))
        for (quantity, region), value in response.values.items():
            port = _port_name(quantity, region)
            if port in self._held:
                self._held[port] = float(value)
        if self.surrogate is not None:
            self.surrogate.update(self._last_inputs,
                                  {k: float(v) for k, v in response.values.items()})
        if response.coefficients and self.coefficient_sink is not None:
            # Coefficients go straight into the model, where a domain can
            # integrate them at whatever resolution the solver is using.
            self.coefficient_sink.coefficients.update(response.coefficients)


def _port_name(quantity, region):
    """One flat name for a quantity in a body, since ports are flat."""
    return quantity if region in (None, "", "*") else f"{quantity}@{region}"


def split_port(name):
    """The inverse: 'dose_rate@Core' -> ('dose_rate', 'Core')."""
    if "@" in name:
        quantity, region = name.split("@", 1)
        return quantity, region
    return name, None


def _scope_of(quantity):
    try:
        import g4catalog
        spec = g4catalog.quantity(quantity)
        return spec.scope if spec else "region"
    except Exception:
        return "region"


def _unit_of(quantity):
    try:
        import g4catalog
        spec = g4catalog.quantity(quantity)
        return spec.unit if spec else ""
    except Exception:
        return ""


# ===========================================================================
# Writing a table out, so an expensive answer is paid for once
# ===========================================================================

def write_table(path, values, note=""):
    """Save {(quantity, region): value} in the same shape an engine returns."""
    grouped = {}
    for (quantity, region), value in values.items():
        grouped.setdefault(quantity, {})[region or "*"] = value
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"protocol": PROTOCOL, "note": note, "values": grouped},
                  fh, indent=2)
    return path
