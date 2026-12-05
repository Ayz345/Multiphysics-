"""
g4fmu_worker.py - the FMU's side of g4fmu: one FMI 2.0 Model Exchange FMU, held through FMPy.

    python g4fmu_worker.py serve        driven by g4fmu, one JSON line at a time

Runs wherever FMPy is: in the app's own process when its Python has FMPy (g4fmu imports `Core` from here), and
otherwise as a persistent worker under .venv-engines' Python, started once per run and asked once per derivative
evaluation (stage 7b, M3; measured 0.44 ms a call). The protocol is g4precice's family: a header line, a "ready"
answer, then one request per line and one answer per line on stdout, which carries nothing else; an error is
answered as {"error": ...}; {"close": true} ends it.

Nothing here is physics. The FMU's equations are the exporting tool's library's; this file only checks what the FMU
says of itself, asks it for derivatives and outputs, and measures whether it can be taken back to an earlier state -
the conditions under which the app's integrator, which owns the FMU's continuous states, can reject a step and re-take
it (no advance is kept unless its step is committed). Nothing in the app imports this module except g4fmu.
"""

import json
import sys

# A detour of five seconds and one part in a thousand of every state, then the derivative at the starting point
# again: what an integrator does when it tries a step and rejects it (stage 7b, M3, P4; Gate's ruling 19).
DETOUR_SECONDS = 5.0
DETOUR_RELATIVE = 1e-3


class FMUError(Exception):
    """Why this FMU cannot be used, in words the person can act on."""


def _unit(variable):
    if variable.unit:
        return variable.unit
    declared = getattr(variable, "declaredType", None)
    return getattr(declared, "unit", None) or ""


class Core:
    """One Model Exchange FMU, instantiated and initialised, its continuous states set from outside."""

    def __init__(self, path, label="the FMU"):
        try:
            import numpy as np
            import fmpy
            from fmpy.fmi2 import FMU2Model
            from fmpy.validation import validate_fmu
        except ImportError as error:
            raise FMUError(f"{label} needs FMPy, which this Python does not have ({error})") from None
        self.np = np
        self.label = label
        self.path = str(path)
        try:
            problems = validate_fmu(self.path)
        except Exception as error:                                 # not an FMU at all
            raise FMUError(f"{label} is not a file FMPy can read as an FMU: {error}") from None
        if problems:
            raise FMUError(f"{label}'s model description does not pass FMPy's validation: {str(problems[0])[:300]}")
        md = fmpy.read_model_description(self.path)
        self.md = md
        if md.fmiVersion != "2.0":
            raise FMUError(f"{label} is FMI {md.fmiVersion}; only FMI 2.0 is read")
        if md.modelExchange is None:
            cs = md.coSimulation
            if cs is not None and not cs.canGetAndSetFMUstate:
                raise FMUError(f"{label} is a co-simulation FMU without get/set FMU state, so a rejected step cannot be "
                               "rolled back; export it for Model Exchange")
            raise FMUError(f"{label} is not a Model Exchange FMU; only Model Exchange is read")
        me = md.modelExchange
        # Nothing here reads event indicators, stops at a crossing, iterates discrete states after initialisation or
        # calls completedIntegratorStep: an FMU with events would run as if it had none, its switches never firing.
        # So it is refused whatever it declares - canGetAndSetFMUstate does not change that (review 29, AG1).
        discrete = [v.name for v in md.modelVariables if v.variability == "discrete"]
        if md.numberOfEventIndicators or discrete:
            named = f" ({', '.join(discrete[:4])}{'...' if len(discrete) > 4 else ''})" if discrete else ""
            raise FMUError(
                f"{label} has events this importer does not handle: {md.numberOfEventIndicators} event indicator(s) "
                f"and {len(discrete)} discrete variable(s){named}; their switches would never fire under the app's "
                "integrator, so its answer would be wrong - only an FMU of continuous states is read (declaring "
                "canGetAndSetFMUstate does not change that)")
        self.unzipped = fmpy.extract(self.path)
        self.fmu = FMU2Model(guid=md.guid, unzipDirectory=self.unzipped, modelIdentifier=me.modelIdentifier,
                             instanceName="g4fmu")
        self.refs = {v.name: v.valueReference for v in md.modelVariables}
        self.variables = {v.name: v for v in md.modelVariables}
        self.states = [d.variable.derivative.name for d in md.derivatives]
        self.nx = md.numberOfContinuousStates
        if len(self.states) != self.nx:
            raise FMUError(f"{label} lists {len(self.states)} derivatives for {self.nx} continuous states")
        self.inputs = {v.name: _unit(v) for v in md.modelVariables if v.causality == "input"}
        self.outputs = {v.name: _unit(v) for v in md.modelVariables if v.causality == "output"}
        self.fmu.instantiate()
        self.fmu.setupExperiment(startTime=0.0)
        self.fmu.enterInitializationMode()
        self.fmu.exitInitializationMode()
        while True:
            needed, _, _, _, timed, at = self.fmu.newDiscreteStates()
            if not needed:
                break
        if timed:
            self.fmu.terminate()
            self.fmu.freeInstance()
            import shutil
            shutil.rmtree(self.unzipped, ignore_errors=True)
            raise FMUError(f"{label} schedules a time event at {at:g} s, which this importer does not handle; it "
                           "would run past it as if it were not there - only an FMU of continuous states is read")
        self.fmu.enterContinuousTimeMode()
        self.x0 = np.zeros(self.nx)
        self.fmu.getContinuousStates(self._ptr(self.x0), self.nx)
        self._dx = np.zeros(self.nx)

    def _ptr(self, array):
        import ctypes
        return array.ctypes.data_as(ctypes.POINTER(ctypes.c_double))

    def describe(self):
        md = self.md
        return {"states": self.states, "x0": [float(v) for v in self.x0], "inputs": self.inputs,
                "outputs": self.outputs, "tool": md.generationTool, "fmi": md.fmiVersion, "guid": md.guid,
                "model": md.modelName, "event_indicators": md.numberOfEventIndicators,
                "aliases": self.state_aliases()}

    def state_aliases(self):
        """{output: state} where an output is the same variable as a continuous state (one value reference)."""
        by_ref = {self.refs[s]: s for s in self.states}
        return {name: by_ref[self.refs[name]] for name in self.outputs if self.refs[name] in by_ref}

    def evaluate(self, t, x, inputs, outputs):
        """Derivatives and outputs at (t, x) with these inputs. The outputs are read BEFORE the derivatives: an
        OpenModelica 1.27.1 export left an output that aliases a state stale when read after getDerivatives
        (stage 7b, M3, P9b)."""
        np = self.np
        for name, value in inputs.items():
            self.fmu.setReal([self.refs[name]], [float(value)])
        self.fmu.setTime(float(t))
        xx = np.ascontiguousarray(x, dtype=float)
        self.fmu.setContinuousStates(self._ptr(xx), self.nx)
        out = [float(v) for v in self.fmu.getReal([self.refs[n] for n in outputs])] if outputs else []
        self.fmu.getDerivatives(self._ptr(self._dx), self.nx)
        return [float(v) for v in self._dx], out

    def purity(self, t, x, inputs, outputs):
        """The relative miss of the derivatives and of the outputs at (t, x) after a detour, against before it."""
        np = self.np
        d1, o1 = self.evaluate(t, x, inputs, outputs)
        self.evaluate(t + DETOUR_SECONDS, np.asarray(x, dtype=float) * (1 + DETOUR_RELATIVE), inputs, outputs)
        d3, o3 = self.evaluate(t, x, inputs, outputs)
        d1, d3, o1, o3 = map(lambda v: np.asarray(v, dtype=float), (d1, d3, o1, o3))
        scale = float(np.max(np.abs(d1))) if len(d1) else 0.0
        miss = float(np.max(np.abs(d3 - d1))) / scale if scale > 0 else float(np.max(np.abs(d3 - d1), initial=0.0))
        out_miss = float(np.max(np.abs(o3 - o1) / np.maximum(np.abs(o1), 1e-300), initial=0.0))
        return {"derivative_miss": miss, "output_miss": out_miss}

    def close(self):
        import shutil
        try:
            self.fmu.terminate()
            self.fmu.freeInstance()
        finally:
            shutil.rmtree(self.unzipped, ignore_errors=True)


def say(message):
    sys.stdout.write(json.dumps(message) + "\n")
    sys.stdout.flush()


def serve():
    header = json.loads(sys.stdin.readline())
    try:
        core = Core(header["fmu"], header.get("label", "the FMU"))
    except FMUError as error:
        say({"error": str(error), "refused": True})
        return
    except Exception as error:
        say({"error": f"{type(error).__name__}: {error}"})
        return
    say({"ready": True, **core.describe()})
    for line in sys.stdin:
        if not line.strip():
            continue
        message = json.loads(line)
        if message.get("close"):
            break
        try:
            if "evaluate" in message:
                t, x, inputs, outputs = message["evaluate"]
                dx, out = core.evaluate(t, x, inputs, outputs)
                say({"dx": dx, "out": out})
            elif "purity" in message:
                say(core.purity(*message["purity"]))
            else:
                say({"error": f"no such request: {sorted(message)}"})
        except Exception as error:
            say({"error": f"{type(error).__name__}: {error}"})
    core.close()


if __name__ == "__main__":
    if sys.argv[1:] == ["serve"]:
        serve()
    else:
        print(__doc__)
