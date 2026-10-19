"""
g4field.py - Geant4 transport as the radiation source for a spatial system.

Where g4live reports one number for the whole run, this block reports where the
energy went: how much landed in each region, every macro step. That is what a
spatial model needs, because a dose rate averaged over a target says nothing
about the gradient that drives the chemistry at its face.

The project it builds is generated from the same geometry the Regions page is
describing, with two differences that matter:

  * per-volume scoring is switched on, so the run summary carries a line per
    volume rather than one total;
  * every region's material is rebuilt from its mixture, so Geant4 transports
    through the molecules the chemistry is evolving. Change a mixture and the
    transport changes with it.

The build is reused while the geometry and materials are unchanged. Changes to
their current state regenerate and rebuild the transport before the next run.

Requires Geant4, CMake and a compiler. The rest of the spatial model runs without
them - a stated dose rate does the same job with no transport behind it.
"""

import json
import hashlib
import math
import os
import re
import shutil
import subprocess
import time
from types import SimpleNamespace

import g4build
import g4gen
import g4live
import g4placement
from g4system import Block, Param, Port, SystemError

MODULE_VERSION = 1

MEV_JOULE = 1.602176634e-13

# "    VOL Target : 12.345"
_RE_VOLUME = re.compile(r"^\s+VOL\s+(\S+)\s*:\s*(\S+)\s*$")


def parse_volume_edep(text):
    """
    Per-volume deposits from a run summary, as {volume: MeV}.

    Like the total in g4live, each number is parsed strictly and a value that
    does not read as a number is reported rather than salvaged - a spliced line
    from two threads must not become a plausible-looking dose.
    """
    out, garbled = {}, []
    for line in text.splitlines():
        m = _RE_VOLUME.match(line)
        if not m:
            continue
        try:
            # Added rather than assigned: the master and each worker print their
            # own table, and only the workers scored anything. Summing is
            # correct for any number of them.
            value = float(m.group(2))
            if not math.isfinite(value) or value < 0:
                raise ValueError("invalid energy deposit")
            out[m.group(1)] = out.get(m.group(1), 0.0) + value
        except ValueError:
            garbled.append(m.group(2))
    return out, garbled


class Geant4Field(Block):
    """
    Runs Geant4 once per macro step and publishes a dose rate for every region.

    For each region, from what the run measured:

        dose_rate  = edep [MeV] / events * MeV->J * beam rate / region mass
        niel       = dose_rate * niel_fraction

    The NIEL fraction is yours to supply and defaults to zero. Geant4 reports
    total deposition, nearly all of which is ionisation for electrons and
    photons; treating it as displacement damage would overstate lattice damage
    by orders of magnitude. Nothing here will claim displacement damage that was
    not calculated.
    """

    TYPE = "geant4_field"
    LABEL = "Geant4 (per region)"
    CATEGORY = "System"
    DESCRIPTION = "Transport that says where the energy landed, region by region."
    COLOR = None

    INPUTS = (
        Port("beam_on", "fraction", "", default=1.0),
        Port("energy_MeV", "energy", "MeV", default=-1.0),
        Port("rate", "rate", "1/s", default=-1.0),
    )
    PARAMS = (
        Param("events_per_step", kind="int", default=1000, minimum=1),
        Param("rate", "Beam rate", default=1e9, unit="1/s", minimum=0.0),
        Param("energy_MeV", default=6.0, unit="MeV", minimum=0.0),
        Param("particle", kind="text", default=""),
        Param("niel_fraction", default=0.0, minimum=0.0, maximum=1.0),
        Param("geant4_dir", kind="path", default=""),
        Param("workdir", kind="path", default=""),
        Param("cache_tolerance", default=0.0, minimum=0.0),
        Param("timeout", default=1800.0, unit="s", minimum=1.0),
    )

    spec = None                 # set by SystemSpec.build
    runtime_config = None
    runtime_regions = None

    def is_macro(self):
        return True

    # -- declaration ---------------------------------------------------------
    def _regions(self):
        if self.runtime_regions is not None:
            return self.runtime_regions
        return self.spec.active_regions() if self.spec else []

    def output_specs(self):
        ports = []
        for region in self._regions():
            ports.append(Port(f"dose_{region.name}", "dose_rate", "Gy/s"))
            ports.append(Port(f"niel_{region.name}", "dose_rate", "Gy/s"))
            ports.append(Port(f"power_{region.name}", "power", "W"))
        ports.append(Port("total_power", "power", "W"))
        ports.append(Port("ok", "fraction", ""))
        return ports

    def configure(self):
        if not self.spec:
            raise SystemError("this block has no system to run for")
        self._built = None
        self._project_dir = None
        self._cmake_dir = None
        self._project_name = None
        self._cache = []
        self._last = None
        self._runs = 0
        self.runtime_regions = None
        self._request_geometry = None
        self._built_state = None
        self._state_key = None

    def set_transport_state(self, geometry, snapshots):
        """Use the compiler's current geometry and conserved material inventory."""
        self._request_geometry = geometry or None
        self.runtime_regions = list(snapshots) if snapshots else None

    @staticmethod
    def _mass(region):
        mass = region.mass_kg() if callable(region.mass_kg) else region.mass_kg
        if not math.isfinite(mass) or mass <= 0:
            raise SystemError(f"{region.name}: transport needs a finite positive mass")
        return mass

    # -- the project ---------------------------------------------------------
    def _transport_config(self):
        """
        The geometry, with every region's material rebuilt from its mixture.

        A region with no mixture keeps whatever material its configuration
        gives it, so a shield you never intend to evolve chemically still shields.
        """
        base = self.runtime_config or (self.spec.config if self.spec else {})
        config = json.loads(json.dumps(base))
        if self._request_geometry:
            # Geometry comes from the system; the run's solver and physics
            # settings keep the configuration's own (the program's Geant4 settings).
            for key in ("volumes", "world", "custom_materials"):
                if key in self._request_geometry:
                    config[key] = json.loads(json.dumps(self._request_geometry[key]))
        config["per_volume_scoring"] = True
        config["project_name"] = (config.get("project_name") or "System") + "Field"
        config.setdefault("run_control", {})
        if config["run_control"].get("mode") == "until_particle":
            # An early stop would make the event count depend on the physics,
            # and every dose here is normalised per event.
            config["run_control"]["mode"] = "fixed"

        materials = list(config.get("custom_materials", []))
        existing = {m["name"] for m in materials}
        repeated = g4placement.refuse_repeated(
            g4placement.described(config), "the Geant4 transport run",
            "describes each body once, as a volume of its own")
        if repeated:
            raise SystemError(repeated)
        by_name = {v["name"]: v for v in g4placement.described(config)}
        if self.runtime_regions is not None and self.spec is not None:
            # Never silent (stage 8, M2-14c): a volume whose body holds matter in the study and that the transport was
            # handed no snapshot for would keep its configured material - a stand-in for what the study says it is.
            # A body with no mixture keeps its configured material, as a shield still shields (above).
            handed = {region.name for region in self.runtime_regions}
            left_out = [region.name for region in self.spec.regions.values()
                        if region.mixture and region.name in by_name and region.name not in handed]
            if left_out:
                raise SystemError(" ".join(
                    f"{name} holds matter in the study, and the transport was handed no body for it, so its volume "
                    f"would be filled with its configured material ({by_name[name].get('material')})."
                    for name in left_out) + " Hand every body that holds matter (stage 8, M2-14c).")
        for region in self._regions():
            if region.name not in by_name:
                raise SystemError(f"{region.name}: no matching volume in transport geometry")
            self._mass(region)
            material_name = f"mix_{region.name}"
            if self.runtime_regions is not None:
                entry = json.loads(json.dumps(region.material)) if region.material else None
                if entry is not None:
                    entry["name"] = material_name
                    entry["density"] = region.density
                    entry["temperature"] = region.temperature
                    entry["phase"] = region.phase
                    # Preserve exact current mass fractions and isotope data;
                    # integer stoichiometry approximates a changing mixture.
                    if region.elements:
                        metadata = {e["symbol"]: e for e in entry["elements"]}
                        entry["elements"] = []
                        for symbol, fraction in region.elements.items():
                            element = dict(metadata.get(symbol, {"symbol": symbol}))
                            element.pop("natoms", None)
                            element["mass_fraction"] = fraction
                            entry["elements"].append(element)
            else:
                entry = region.mixture.material_config(material_name) if region.mixture else None
                if entry is not None:
                    entry["temperature"] = region.temperature
                    entry["phase"] = region.mixture.dominant_phase()
            if entry is None:
                continue
            if material_name in existing:
                materials = [m for m in materials if m["name"] != material_name]
            materials.append(entry)
            existing.add(material_name)
            by_name[region.name]["material"] = material_name
        config["custom_materials"] = materials
        return config

    def _prepare(self, ctx):
        config = self._transport_config()
        state_key = self._transport_key(config)
        if self._built and self._built_state == state_key:
            return self._built
        self._built = None
        self._project_name = config["project_name"]
        workdir = (self.p("workdir") or "").strip() or \
            os.path.join(ctx.workdir or os.getcwd(), "system_field")
        os.makedirs(workdir, exist_ok=True)

        ctx.log(f"  [geant4] generating {self._project_name} in {workdir}")
        ok, messages = g4gen.generate_project(config, workdir)
        if not ok:
            raise SystemError("the transport project could not be generated:\n  - "
                              + "\n  - ".join(messages))

        hint = (self.p("geant4_dir") or "").strip() or None
        try:
            self._cmake_dir = g4build.find_geant4_cmake_dir(hint)
        except g4build.Geant4NotFound as e:
            raise SystemError(
                f"{e}\n\nSet the beam to a stated dose rate instead if you do "
                "not have Geant4 here - the rest of the system runs without it.")

        project_dir = os.path.join(workdir, self._project_name)
        self._project_dir = project_dir
        build_dir = os.path.join(project_dir, "build")
        self._discard_foreign_cache(build_dir, project_dir, ctx)
        os.makedirs(build_dir, exist_ok=True)
        env = g4build.build_environment(self._cmake_dir)

        ctx.log("  [geant4] configuring and compiling the current transport state")
        self._command(["cmake", f"-DGeant4_DIR={self._cmake_dir}", ".."],
                      build_dir, env, "cmake configure")
        command = ["cmake", "--build", ".", "--config", "Release"]
        if os.name != "nt":
            command += ["--", f"-j{max(os.cpu_count() or 2, 2)}"]
        self._command(command, build_dir, env, "build")

        exe = g4live.find_executable(build_dir, self._project_name)
        if not exe:
            raise SystemError("the build succeeded but no executable appeared in "
                              f"{build_dir}")
        ctx.log(f"  [geant4] built {exe}")
        self._built = exe
        self._built_state = state_key
        return exe

    @staticmethod
    def _transport_key(config):
        try:
            payload = json.dumps(config, sort_keys=True, separators=(",", ":"), allow_nan=False)
        except (ValueError, TypeError) as e:
            raise SystemError(f"invalid transport configuration: {e}") from e
        digest = hashlib.sha256(payload.encode("utf-8"))
        for volume in g4placement.volumes(config):
            if volume.get("shape") == "mesh":
                path = volume.get("params", {}).get("file", "")
                try:
                    with open(path, "rb") as mesh:
                        for chunk in iter(lambda: mesh.read(1024 * 1024), b""):
                            digest.update(chunk)
                except OSError as e:
                    raise SystemError(f"cannot read transport mesh {path!r}: {e}") from e
        return digest.hexdigest()

    @staticmethod
    def _discard_foreign_cache(build_dir, project_dir, ctx=None):
        """Throw away a build directory that was configured somewhere else.

        A CMake cache records the absolute paths it was made with, and cmake
        refuses outright when it is asked to reuse one from a different
        directory - it will not silently build the wrong sources, which is
        right. But the project this writes is regenerated from the system
        model every time, so there is nothing in the old build worth keeping,
        and the failure it produces names CMake's rule rather than the thing
        that actually happened: the folder was moved, or copied, or the same
        study was run from a second checkout.

        So the cache is read first and thrown away when it points elsewhere.
        Only then - a build directory that agrees with where it is stays, and
        an incremental rebuild is still the fast path.
        """
        cache = os.path.join(build_dir, "CMakeCache.txt")
        if not os.path.isfile(cache):
            return
        try:
            with open(cache, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except OSError:
            return
        recorded = {}
        for line in text.splitlines():
            for key in ("CMAKE_HOME_DIRECTORY", "CMAKE_CACHEFILE_DIR"):
                prefix = key + ":"
                if line.startswith(prefix):
                    recorded[key] = line.split("=", 1)[-1].strip()
        def same(a, b):
            return os.path.normcase(os.path.normpath(a)) == \
                   os.path.normcase(os.path.normpath(b))
        wanted = {"CMAKE_HOME_DIRECTORY": project_dir,
                  "CMAKE_CACHEFILE_DIR": build_dir}
        stale = [key for key, value in recorded.items()
                 if not same(value, wanted[key])]
        if not stale:
            return
        if ctx is not None:
            ctx.log(f"  [geant4] the build cache in {build_dir} was made at "
                    f"{recorded.get('CMAKE_HOME_DIRECTORY', 'another path')}; "
                    f"discarding it and configuring here")
        shutil.rmtree(build_dir, ignore_errors=True)

    def _command(self, command, cwd, env, label):
        try:
            proc = subprocess.run(command, cwd=cwd, env=env, capture_output=True,
                                  text=True, errors="replace",
                                  timeout=self.p("timeout") * 4)
        except FileNotFoundError:
            raise SystemError(f"{command[0]!r} is not on PATH. CMake and a "
                              "compiler are needed for live transport.")
        except subprocess.TimeoutExpired:
            raise SystemError(f"{label} timed out")
        if proc.returncode != 0:
            output = (proc.stdout or "") + (proc.stderr or "")
            tail = "\n".join(output.strip().splitlines()[-25:])
            raise SystemError(f"{label} failed (exit {proc.returncode}):\n{tail}")

    # -- running -------------------------------------------------------------
    def _macro(self, energy, particle, events):
        lines = ["# Written by the system model, once per macro step.",
                 "/run/initialize"]
        if particle:
            lines.append(f"/gun/particle {particle}")
        if energy > 0:
            lines.append(f"/gun/energy {energy:.10g} MeV")
        lines += ["/run/printProgress 0", f"/run/beamOn {int(events)}"]
        path = os.path.join(self._project_dir, "macros", "system_step.mac")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        return path

    def _zero(self):
        # An explicitly switched-off beam is a valid zero measurement.
        values = {"total_power": 0.0, "ok": 1.0}
        for region in self._regions():
            values[f"dose_{region.name}"] = 0.0
            values[f"niel_{region.name}"] = 0.0
            values[f"power_{region.name}"] = 0.0
        return values

    def advance(self, t0, t1, u, ctx):
        ctx = ctx or SimpleNamespace(workdir=os.getcwd(), log=lambda message: None)
        beam_on = float(u.get("beam_on", 1.0))
        energy_input = float(u.get("energy_MeV", -1.0))
        rate_input = float(u.get("rate", -1.0))
        if not all(math.isfinite(v) for v in (beam_on, energy_input, rate_input)):
            raise SystemError("non-finite beam input")
        if beam_on <= 0:
            self._last = self._zero()
            return self._last

        energy = energy_input if energy_input > 0 else self.p("energy_MeV")
        rate = rate_input if rate_input >= 0 else self.p("rate")
        events = int(self.p("events_per_step"))
        particle = (self.p("particle") or "").strip()
        if not math.isfinite(energy) or energy < 0 or not math.isfinite(rate) or rate < 0:
            raise SystemError("beam energy and rate must be finite and nonnegative")
        if events < 1:
            raise SystemError("transport requires at least one event")
        niel = self.p("niel_fraction")
        if not math.isfinite(niel) or not 0 <= niel <= 1:
            raise SystemError("NIEL fraction must be finite and between zero and one")
        if rate == 0:
            self._last = self._zero()
            return self._last
        state_key = self._transport_key(self._transport_config())
        if state_key != self._state_key:
            self._cache = []
            self._state_key = state_key

        cached = self._cached(energy, particle, events)
        if cached is None:
            exe = self._prepare(ctx)
            macro = self._macro(energy, particle, events)
            env = g4live.single_threaded_env(
                g4build.build_environment(self._cmake_dir))
            ctx.log(f"  [geant4] t={t0:.6g}s  {events} events at {energy:.4g} MeV"
                    f"{' ' + particle if particle else ''}")
            started = time.time()
            try:
                proc = subprocess.run([exe, macro], cwd=os.path.dirname(exe),
                                      env=env, capture_output=True, text=True,
                                      errors="replace", timeout=self.p("timeout"))
            except subprocess.TimeoutExpired:
                raise SystemError("Geant4 transport timed out; no result was accepted")
            except OSError as e:
                raise SystemError(f"Geant4 transport could not run: {e}") from e
            output = (proc.stdout or "") + (proc.stderr or "")
            if proc.returncode != 0:
                tail = "\n".join(output.strip().splitlines()[-12:])
                raise SystemError(f"Geant4 transport failed (exit {proc.returncode}):\n{tail}")

            per_volume, garbled = parse_volume_edep(output)
            if garbled:
                raise SystemError("invalid energy deposits in the Geant4 per-volume table: "
                                  + ", ".join(garbled[:2]))
            if not per_volume:
                raise SystemError("Geant4 reported no per-volume deposits; transport "
                                  "scoring could not be verified")
            missing = [region.name for region in self._regions() if region.name not in per_volume]
            if missing:
                raise SystemError("Geant4 omitted requested scoring volumes: " + ", ".join(missing))

            summary = g4live.parse_run_summary(output)
            if summary.get("garbled"):
                raise SystemError("Geant4 reported a malformed run summary")
            counted = float(summary.get("events", 0))
            if not math.isfinite(counted) or counted != events:
                raise SystemError(f"Geant4 reported {counted:g} events; expected {events}")
            cached = {"per_volume": per_volume, "events": counted}
            self._cache.append((energy, particle, events, cached))
            if len(self._cache) > 32:
                self._cache.pop(0)
            self._runs += 1
            landed = sum(per_volume.values()) / counted
            ctx.log(f"  [geant4] {landed:.6g} MeV/event over "
                    f"{len(per_volume)} volume(s), {time.time() - started:.1f} s")

        self._last = self._derive(rate, cached)
        return self._last

    def _cached(self, energy, particle, events):
        tolerance = self.p("cache_tolerance")
        if tolerance <= 0:
            return None
        for e, p, n, values in self._cache:
            if p == particle and n == events and e > 0 and \
                    abs(energy - e) / e <= tolerance:
                return values
        return None

    def _derive(self, rate, measured):
        """Per-event deposits into a dose rate for each region."""
        per_volume, events = measured["per_volume"], measured["events"]
        niel = self.p("niel_fraction")
        values = {"ok": 1.0}
        total_power = 0.0
        for region in self._regions():
            edep = per_volume.get(region.name, 0.0) / events      # MeV/event
            power = edep * MEV_JOULE * rate                       # W
            dose = power / self._mass(region)                    # Gy/s
            values[f"dose_{region.name}"] = dose
            values[f"niel_{region.name}"] = dose * niel
            values[f"power_{region.name}"] = power
            total_power += power
        values["total_power"] = total_power
        if not all(math.isfinite(value) for value in values.values()):
            raise SystemError("non-finite derived transport result")
        return values

    def outputs(self, t, y, u):
        return self._last or self._zero()

    def finish(self, ctx):
        if self._runs and ctx is not None:
            ctx.log(f"  [geant4] {self._runs} transport run(s)")
