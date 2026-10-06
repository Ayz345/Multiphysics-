"""
g4live.py - a Geant4 run as a block inside a time-domain system.

The block builds a Geant4 project once, then runs the executable again at every
macro step with the beam conditions the rest of the system has arrived at, and
publishes what came back as ordinary signals. Energy deposition becomes a heating
power; that power warms a thermal block; the temperature changes a reaction rate;
the reaction changes a material property - and the next Geant4 step sees it.

    beam energy ->[Geant4]-> edep per event -> power -> temperature -> ...
                     ^                                                  |
                     +--------------- a controller, a trip, a feedback -+

Why this is a macro block
-------------------------
A Monte Carlo run cannot be asked for a derivative. It is a black box that takes
seconds to minutes and returns a number with statistical noise on it, so it
steps itself across a whole macro step with its inputs frozen, and its outputs
are held constant until the next one. Two consequences worth planning for:

  * The macro step is the coupling error. Halve it and the feedback resolves
    twice as finely, at twice the Geant4 cost. Start coarse.
  * Statistical noise enters the system as a real signal. With N events the
    deposited energy carries a relative error of roughly 1/sqrt(N); if that noise
    is larger than the feedback effect you are looking for, you will be watching
    the noise. Raise events per step before believing a small trend.

Rebuild policy
--------------
Beam energy, particle, position, direction and event count all go through the
run macro, because G4ParticleGun carries its own messenger - so changing them
costs one subprocess launch, not a recompile. Geometry and materials are
generated into C++, so changing those means a rebuild. The block therefore
builds once on the first step and re-runs thereafter, which is what makes live
coupling usable at all.

Requires a working Geant4 install, CMake and a compiler. Everything else in the
system simulator runs without them.
"""

import json
import os
import re
import subprocess
import time

import g4build
import g4gen
from g4system import Block, Param, Port, SystemError, register

MODULE_VERSION = 1

MEV_JOULE = 1.602176634e-13

_RE_EVENTS = re.compile(r"Events simulated\s*:\s*(\d+)")
_RE_TOTAL = re.compile(r"Total energy deposited in sensitive volume\(s\):\s*"
                       r"(\S+)\s*MeV")
_RE_MEAN = re.compile(r"Mean energy deposited per event:\s*(\S+)\s*MeV")
_RE_COUNT = re.compile(r"^\s+(\S+)\s*:\s*(\d+)\s*$")

IS_WINDOWS = os.name == "nt"


def parse_run_summary(text):
    """
    Pull the numbers out of the generated application's run summary.

    Returns {"events", "total_MeV", "mean_MeV", "counts"}. Anything the summary
    did not contain is absent, so a caller can tell "zero" from "not reported".
    """
    out = {"counts": {}}

    # Geant4 prints a summary per run manager - the master and each worker - and
    # only the workers ever scored anything, because the generated RunAction
    # accumulates in plain members with no G4Run merging. Taking the first
    # summary found would therefore return the master's zeros about as often as
    # the real numbers. Deposits are summed across every summary, which is right
    # whether there is one worker or several; the event count is the largest
    # reported, since the master counts the whole run.
    events = [int(m.group(1)) for m in _RE_EVENTS.finditer(text)]
    if events:
        out["events"] = max(events)

    # The whole token before the unit is captured and then parsed, rather than
    # matching number-shaped characters. If two threads have spliced their
    # output together the result is not a number, and that has to be caught -
    # a lenient pattern would happily read the first half of the splice and
    # return a wrong answer that looks perfectly reasonable.
    total = None
    for m in _RE_TOTAL.finditer(text):
        try:
            total = (total or 0.0) + float(m.group(1))
        except ValueError:
            out.setdefault("garbled", []).append(m.group(1))
    if total is not None:
        out["total_MeV"] = total
        if out.get("events"):
            out["mean_MeV"] = total / out["events"]

    if "Particles produced" in text:
        tail = text.split("Particles produced", 1)[1]
        for line in tail.splitlines()[1:]:
            if not line.strip() or line.lstrip().startswith(("STOP", "---")):
                break
            m = _RE_COUNT.match(line)
            if m:
                out["counts"][m.group(1)] = int(m.group(2))
    return out


def single_threaded_env(base):
    """
    Geant4's environment plus a hard cap of one worker thread.

    Two reasons, and the second is the one that matters. Worker threads write to
    stdout concurrently, so a summary read back from a multithreaded run can be
    two numbers spliced together. More seriously, the generated RunAction
    accumulates its tallies in plain members with no G4Run merging, so in
    multithreaded mode the totals are per-worker fragments rather than the whole
    run. Scoring has to be serial for the numbers coming back here to mean what
    they say.
    """
    env = dict(base)
    env["G4FORCENUMBEROFTHREADS"] = "1"
    env["OMP_NUM_THREADS"] = "1"
    return env


def find_executable(build_dir, project_name):
    """Locate the built binary across the layouts CMake produces."""
    name = project_name + (".exe" if IS_WINDOWS else "")
    for folder in (build_dir, os.path.join(build_dir, "Release"),
                   os.path.join(build_dir, "Debug")):
        candidate = os.path.join(folder, name)
        if os.path.isfile(candidate):
            return candidate
    return None


@register
class Geant4Live(Block):
    """
    Runs a Geant4 simulation once per macro step and publishes what it measured.

    The geometry comes from a saved builder configuration - the JSON a Geant4
    configuration is saved as - so a scenario references a detector or target
    you have already set up rather than describing it again here.

    Outputs are what the generated application actually reports: energy deposited
    in the volumes marked sensitive, and counts of any particles the
    configuration asks it to tally. Everything else is derived from those by
    arithmetic that is written out below, so you can check it:

        power_W       = mean edep per event [MeV] * MeV->J * particles per second
        dose_rate     = power_W / sensitive mass [kg]
        niel_dose_rate = dose_rate * niel_fraction

    That last line deserves care. Geant4 reports total energy deposition, which
    for electrons and photons is overwhelmingly ionisation - energy that heats
    the material and breaks bonds but displaces almost no atoms. Feeding a total
    dose into a displacement-damage block overstates lattice damage by orders of
    magnitude. niel_fraction is yours to supply from a NIEL table for the
    particle and energy in question, and it defaults to zero so that nothing
    silently claims displacement damage that was never calculated.
    """

    TYPE = "geant4_live"
    LABEL = "Geant4 (live)"
    CATEGORY = "Radiation"
    DESCRIPTION = ("Builds and runs a real Geant4 simulation at every macro step, "
                   "with the beam conditions the system has reached.")
    COLOR = None

    INPUTS = (
        Port("beam_on", "fraction", "", default=1.0,
             help="0 turns the beam off for this step: no subprocess, all "
                  "outputs zero. Wire an interlock here."),
        Port("energy_MeV", "energy", "MeV", default=-1.0,
             help="Negative means keep the energy from the saved configuration."),
        Port("rate", "rate", "1/s", default=-1.0,
             help="Particles per second in the real beam. Negative uses the "
                  "parameter. This is what converts per-event physics into power."),
        Port("n_events", "count", "", default=-1.0,
             help="Override the events per step. Negative uses the parameter."),
    )
    PARAMS = (
        Param("config_path", kind="path", default="",
              help="A saved builder configuration (JSON). Empty uses the app's "
                   "current Geant4 project settings, or a default target if this "
                   "is running headless."),
        Param("workdir", kind="path", default="",
              help="Where the project is generated and built. Empty puts it "
                   "beside the scenario, under 'system_g4'."),
        Param("geant4_dir", kind="path", default="",
              help="Directory holding Geant4Config.cmake. Empty auto-detects."),
        Param("particle", kind="text", default="",
              help="Override the beam particle, e.g. 'proton'. Empty keeps the "
                   "one in the configuration."),
        Param("energy_MeV", default=6.0, unit="MeV", minimum=0.0),
        Param("events_per_step", kind="int", default=1000, minimum=1,
              help="Statistics per macro step. The deposited energy carries a "
                   "relative error of roughly 1/sqrt(N)."),
        Param("rate", "Beam rate", default=1e9, unit="1/s", minimum=0.0),
        Param("sensitive_mass", default=0.001, unit="kg", minimum=1e-12,
              help="Mass of the sensitive volume, for turning power into dose."),
        Param("niel_fraction", default=0.0, minimum=0.0, maximum=1.0,
              help="Fraction of the deposited energy that is non-ionising. "
                   "Zero unless you have a NIEL value for this beam."),
        Param("count_particles", kind="text", default="",
              help="Particle names to tally, comma separated. Each becomes an "
                   "output port."),
        Param("cache_tolerance", default=0.01, minimum=0.0,
              help="Reuse the previous result when the beam energy has moved by "
                   "less than this fraction. 0 always re-runs."),
        Param("timeout", default=600.0, unit="s", minimum=1.0,
              help="Give up on one Geant4 run after this long."),
        Param("keep_output", kind="bool", default=False,
              help="Write each run's stdout to the working directory."),
    )

    # Set by the compiled study (g4compile) so a scenario can use the
    # configuration the program holds - its Geant4 settings - without saving
    # it to disk first.
    runtime_config = None

    def is_macro(self):
        return True

    # -- declaration ---------------------------------------------------------
    def _counted(self):
        return [p for p in (self.p("count_particles") or "").replace(",", " ").split()]

    def output_specs(self):
        ports = [
            Port("edep_per_event", "energy", "MeV"),
            Port("edep_total", "energy", "MeV"),
            Port("power", "power", "W"),
            Port("dose_rate", "dose_rate", "Gy/s"),
            Port("niel_dose_rate", "dose_rate", "Gy/s"),
            Port("events", "count", ""),
            Port("ok", "fraction", "",
                 help="1 when the last run succeeded, 0 when it failed or was "
                      "skipped. Wire it to a Threshold monitor to catch a run "
                      "that quietly stopped producing numbers."),
        ]
        for name in self._counted():
            ports.append(Port(f"n_{name}", "count", ""))
        return ports

    # -- setup ---------------------------------------------------------------
    def configure(self):
        self._config = self._load_config()
        self._project_name = self._config.get("project_name", "SystemRun")
        self._built = None            # path to the executable once built
        self._project_dir = None
        # What Geant4 actually measured, keyed by the beam conditions that
        # produced it. The beam rate is deliberately not part of the key: it
        # scales the result afterwards and changing it costs nothing.
        self._cache = []              # [(energy, particle, n_events, physics)]
        self._last = None
        self._cmake_dir = None
        self._runs = 0
        self._skipped = 0

    def _load_config(self):
        if self.runtime_config:
            return json.loads(json.dumps(self.runtime_config))   # a private copy
        path = (self.p("config_path") or "").strip()
        if not path:
            return g4gen.default_config()
        if not os.path.isfile(path):
            raise SystemError(f"no configuration file at {path}")
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError) as e:
            raise SystemError(f"could not read {path}: {e}")
        if "volumes" not in data or "source" not in data:
            raise SystemError(f"{path} does not look like a Geant4 project "
                              "configuration - it has no volumes or source.")
        return data

    def _resolve_workdir(self, ctx):
        folder = (self.p("workdir") or "").strip()
        if not folder:
            base = ctx.workdir or os.getcwd()
            folder = os.path.join(base, "system_g4")
        os.makedirs(folder, exist_ok=True)
        return folder

    # -- building ------------------------------------------------------------
    def _prepare(self, ctx):
        """Generate and build the project. Runs once, on the first live step."""
        if self._built:
            return self._built

        workdir = self._resolve_workdir(ctx)
        config = json.loads(json.dumps(self._config))
        config["project_name"] = self._project_name
        counted = self._counted()
        if counted:
            rc = config.setdefault("run_control", {})
            existing = list(rc.get("count_particles", []))
            rc["count_particles"] = existing + [c for c in counted if c not in existing]
            # A stop-on-particle run ends early and would make the event count
            # depend on the physics rather than on what was asked for, which
            # breaks the per-event normalisation below.
            if rc.get("mode") == "until_particle":
                ctx.log("  [geant4] the saved configuration stops on a particle; "
                        "forcing a fixed-length run so the statistics stay "
                        "comparable between steps")
                rc["mode"] = "fixed"

        ctx.log(f"  [geant4] generating {self._project_name} in {workdir}")
        ok, messages = g4gen.generate_project(config, workdir)
        if not ok:
            raise SystemError("the Geant4 project could not be generated:\n  - " +
                              "\n  - ".join(messages))

        hint = (self.p("geant4_dir") or "").strip() or None
        try:
            self._cmake_dir = g4build.find_geant4_cmake_dir(hint)
        except g4build.Geant4NotFound as e:
            raise SystemError(
                f"{e}\n\nThis block needs a real Geant4 install. Everything else "
                "in the system simulator runs without one - to model the "
                "radiation source analytically instead, replace this block with a "
                "Constant or a Time table feeding the same dose rate.")

        project_dir = os.path.join(workdir, self._project_name)
        self._project_dir = project_dir
        build_dir = os.path.join(project_dir, "build")
        os.makedirs(build_dir, exist_ok=True)
        env = g4build.build_environment(self._cmake_dir)

        exe = find_executable(build_dir, self._project_name)
        if exe and os.path.getmtime(exe) > os.path.getmtime(
                os.path.join(project_dir, "CMakeLists.txt")):
            ctx.log(f"  [geant4] reusing the existing build: {exe}")
            self._built = exe
            return exe

        ctx.log("  [geant4] configuring (this happens once)")
        self._command(["cmake", f"-DGeant4_DIR={self._cmake_dir}", ".."],
                      build_dir, env, ctx, "cmake configure")
        ctx.log("  [geant4] compiling (this happens once, and takes a while)")
        cmd = ["cmake", "--build", ".", "--config", "Release"]
        if not IS_WINDOWS:
            cmd += ["--", f"-j{max(os.cpu_count() or 2, 2)}"]
        self._command(cmd, build_dir, env, ctx, "build")

        exe = find_executable(build_dir, self._project_name)
        if not exe:
            raise SystemError("the build reported success but no executable "
                              f"turned up in {build_dir}")
        ctx.log(f"  [geant4] built {exe}")
        self._built = exe
        return exe

    def _command(self, cmd, cwd, env, ctx, label):
        """Run a build command, streaming it into the log, and raise on failure."""
        try:
            proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True,
                                  text=True, errors="replace",
                                  timeout=self.p("timeout") * 10)
        except FileNotFoundError:
            raise SystemError(f"{cmd[0]!r} is not on PATH. CMake and a compiler "
                              "have to be installed for the live Geant4 block.")
        except subprocess.TimeoutExpired:
            raise SystemError(f"{label} timed out")
        output = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0:
            tail = "\n".join(output.strip().splitlines()[-25:])
            raise SystemError(f"{label} failed (exit {proc.returncode}):\n{tail}")
        return output

    # -- running -------------------------------------------------------------
    def _write_macro(self, project_dir, energy, particle, n_events):
        """A macro carrying this step's beam conditions."""
        lines = ["# Written by the system simulator, once per macro step.",
                 "/run/initialize"]
        if particle:
            lines.append(f"/gun/particle {particle}")
        if energy > 0:
            lines.append(f"/gun/energy {energy:.10g} MeV")
        lines.append("/run/printProgress 0")
        lines.append(f"/run/beamOn {int(n_events)}")
        path = os.path.join(project_dir, "macros", "system_step.mac")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        return path

    def _cached(self, energy, particle, n_events):
        tol = self.p("cache_tolerance")
        if tol <= 0:
            return None
        for e, p, n, values in self._cache:
            if p != particle or n != n_events:
                continue
            if e == energy or (e > 0 and abs(energy - e) / e <= tol):
                return values
        return None

    def _zero(self):
        values = {"edep_per_event": 0.0, "edep_total": 0.0, "power": 0.0,
                  "dose_rate": 0.0, "niel_dose_rate": 0.0, "events": 0.0,
                  "ok": 0.0}
        for name in self._counted():
            values[f"n_{name}"] = 0.0
        return values

    def advance(self, t0, t1, u, ctx):
        if u["beam_on"] <= 0:
            self._skipped += 1
            return self._zero()

        energy = u["energy_MeV"] if u["energy_MeV"] > 0 else self.p("energy_MeV")
        rate = u["rate"] if u["rate"] >= 0 else self.p("rate")
        n_events = int(u["n_events"]) if u["n_events"] >= 1 else \
            int(self.p("events_per_step"))
        particle = (self.p("particle") or "").strip()

        cached = self._cached(energy, particle, n_events)
        if cached is not None:
            self._skipped += 1
            self._last = self._derive(rate, cached)
            return self._last

        exe = self._prepare(ctx)
        # _prepare sets the project directory; fall back to the binary's own
        # folder so a macro always lands somewhere writable next to it.
        macro = self._write_macro(self._project_dir or os.path.dirname(exe),
                                  energy, particle, n_events)

        env = single_threaded_env(g4build.build_environment(self._cmake_dir))
        ctx.log(f"  [geant4] t={t0:.6g}s  {n_events} events at "
                f"{energy:.4g} MeV{' ' + particle if particle else ''}")
        started = time.time()
        try:
            proc = subprocess.run([exe, macro], cwd=os.path.dirname(exe), env=env,
                                  capture_output=True, text=True, errors="replace",
                                  timeout=self.p("timeout"))
        except subprocess.TimeoutExpired:
            ctx.log(f"  [geant4] the run passed the {self.p('timeout'):.0f} s "
                    "timeout and was stopped")
            return self._zero()
        output = (proc.stdout or "") + (proc.stderr or "")

        if self.p("keep_output"):
            log_path = os.path.join(os.path.dirname(macro),
                                    f"step_{self._runs:04d}.log")
            with open(log_path, "w", encoding="utf-8") as fh:
                fh.write(output)

        if proc.returncode != 0:
            tail = "\n".join(output.strip().splitlines()[-12:])
            ctx.log(f"  [geant4] the run exited with code {proc.returncode}:\n{tail}")
            return self._zero()

        summary = parse_run_summary(output)
        if summary.get("garbled"):
            ctx.log(f"  [geant4] unreadable numbers in the run summary "
                    f"({', '.join(summary['garbled'][:2])}). That is what "
                    "interleaved thread output looks like; this step is being "
                    "skipped rather than guessed at.")
            return self._zero()
        if "total_MeV" not in summary:
            ctx.log("  [geant4] the run produced no summary. The usual cause is "
                    "that no volume is marked sensitive, so nothing was scored.")
            return self._zero()

        events = float(summary.get("events", n_events)) or 1.0
        total = summary["total_MeV"]
        per_event = summary.get("mean_MeV", total / events)
        counts = summary.get("counts", {})
        self._runs += 1
        ctx.log(f"  [geant4] {total:.6g} MeV deposited, "
                f"{per_event:.6g} MeV/event, {time.time() - started:.1f} s")

        physics = {"per_event": per_event, "total": total, "events": events,
                   "counts": dict(counts)}
        self._cache.append((energy, particle, n_events, physics))
        if len(self._cache) > 64:
            self._cache.pop(0)
        self._last = self._derive(rate, physics)
        return self._last

    def _derive(self, rate, physics):
        """Turn one run's per-event physics into signals at the given beam rate."""
        per_event = physics["per_event"]
        total, events = physics["total"], physics["events"]
        counts = physics["counts"]
        power = per_event * MEV_JOULE * rate
        dose_rate = power / self.p("sensitive_mass")
        values = {
            "edep_per_event": per_event,
            "edep_total": total,
            "power": power,
            "dose_rate": dose_rate,
            "niel_dose_rate": dose_rate * self.p("niel_fraction"),
            "events": events,
            "ok": 1.0,
        }
        for name in self._counted():
            # Per incident particle, then scaled to the real beam rate, so a
            # count is a production rate in the same currency as everything else.
            per = counts.get(name, 0) / events if events else 0.0
            values[f"n_{name}"] = per * rate
        return values

    def outputs(self, t, y, u):
        return self._last or self._zero()

    def finish(self, ctx):
        if self._runs or self._skipped:
            ctx.log(f"  [geant4] {self._runs} run(s), {self._skipped} step(s) "
                    "served from cache or with the beam off")
