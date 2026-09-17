"""
The numbers the spatial domains produce, taken from one tree and compared with
another's - to rounding, and saying how far.

    python tests/domain_snapshot.py take <tree> <out.json> [case ...]
    python tests/domain_snapshot.py compare <before.json> <after.json>

`study_snapshot.py` covers the 27 shipped studies, and exactly. Only one of them
divides a body into cells, so it says almost nothing about the three domains
roadmap stage 5 rebuilds on one finite-element backend: `heat.stack_1d`,
`species_field.transport_1d` and `joule_heating.spatial_1d`. This runs those
domains through the cases their own tests build - every shape, every kind of
face, a conductivity and a specific heat that follow temperature, composition
that changes the conductivity, contacts and gaps, matter moving by diffusion and
by flow, current in series and in parallel, by current and by voltage - and
records every final signal, the last snapshot of every recorded field, and the
accepted and rejected step counts.

`compare` reports, case by case, whether the two agree exactly and otherwise the
largest relative difference in any number, and whether the steps moved. A
change that reassembles the same discretisation moves numbers by rounding and
keeps the steps; one that changes the discretisation does not, and this is
where that shows.

The baseline has to come from the code before the change, exported into a
folder of its own - see `study_snapshot.py`. Each tree runs in a process of its
own and imports its own tests' builders.
"""

import json
import math
import os
import subprocess
import sys
import time


def _tube(name, rmin, rmax, half_z, material, density, temperature):
    import g4gen
    import g4molecule
    import g4regions
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": name, "shape": "tube", "mother": "World", "unit": "m",
         "params": {"rmin": rmin, "rmax": rmax, "half_z": half_z},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
         "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions[name].mixture = g4molecule.Mixture(
        [(g4molecule.lookup(material), 1)], density=density)
    spec.regions[name].temperature = temperature
    return spec


def _sphere(name, rmin, rmax, material, density, temperature):
    import g4gen
    import g4molecule
    import g4regions
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": name, "shape": "sphere", "mother": "World", "unit": "m",
         "params": {"rmin": rmin, "rmax": rmax},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
         "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions[name].mixture = g4molecule.Mixture(
        [(g4molecule.lookup(material), 1)], density=density)
    spec.regions[name].temperature = temperature
    return spec


def _run(study, spec):
    import g4compile
    plan = g4compile.compile_study(study, spec)
    if not plan.wired():
        raise RuntimeError("; ".join(plan.problems + plan.unavailable))
    return plan.run()


def _domain(capability, method, where, **params):
    import g4study
    return g4study.Domain(capability=capability, method=method,
                          where=list(where), params=params, why="panel")


def pellet_curves():
    """A solid cylinder with k(T) and cp(T), held at its surface, heated."""
    import g4study
    spec = _tube("Pin", 0.0, 0.004, 0.005, "UO2", 10.4, 600.0)
    s = g4study.Study("pellet")
    s.goals = [g4study.Goal(quantity="temperature_max", where=["Pin"])]
    s.domains = [_domain("heat", "stack_1d", ["Pin"], nodes=12,
                         right_temperature=600.0,
                         k_of_T="1.0 + 3000.0 / (T - 100.0)",
                         cp_of_T="296.7 + 0.0243 * T")]
    s.loads.append(g4study.Applied(load="heat_load", value=150.0,
                                   where=["Pin"]))
    s.schedule.update(t_end=60.0, dt=6.0)
    return _run(s, spec)


def tube_cooled():
    """A tube with a bore, cooled on its outer face by a stated stream."""
    import g4study
    spec = _tube("Pipe", 0.01, 0.014, 0.05, "Fe", 7.87, 500.0)
    s = g4study.Study("pipe")
    s.goals = [g4study.Goal(quantity="temperature_max", where=["Pipe"])]
    s.domains = [_domain("heat", "stack_1d", ["Pipe"], nodes=9,
                         cooled_face="back")]
    s.open += [g4study.Open(quantity="htc", where="Pipe", answer=2500.0),
               g4study.Open(quantity="coolant_temperature", where="Pipe",
                            answer=350.0)]
    s.loads.append(g4study.Applied(load="heat_load", value=400.0,
                                   where=["Pipe"]))
    s.schedule.update(t_end=200.0, dt=20.0)
    return _run(s, spec)


def shell_both_faces():
    """A spherical shell held inside and cooled outside."""
    import g4study
    spec = _sphere("Shell", 0.02, 0.03, "Cu", 8.96, 400.0)
    s = g4study.Study("shell")
    s.goals = [g4study.Goal(quantity="temperature_max", where=["Shell"])]
    s.domains = [_domain("heat", "stack_1d", ["Shell"], nodes=7,
                         left_temperature=450.0, cooled_face="back")]
    s.open += [g4study.Open(quantity="htc", where="Shell", answer=800.0),
               g4study.Open(quantity="coolant_temperature", where="Shell",
                            answer=300.0)]
    s.schedule.update(t_end=100.0, dt=10.0)
    return _run(s, spec)


def slab_steady_blocks(tests):
    """test_thermal_geometry's steady stacks, one per shape."""
    import test_thermal_geometry as geometry
    case = geometry.UniformGenerationHasAKnownProfile()
    results = {}
    for shape, size in (("planar", 0.01), ("cylindrical", 0.005),
                        ("spherical", 0.005)):
        _nodes, _bar, result = geometry.steady(case.case(shape, size, 20),
                                               case.POWER, case.SURFACE)
        results[shape] = result
    return results


def conductivity_of_T(tests):
    import test_thermal_geometry as geometry
    case = geometry.ConductivityThatFollowsTemperature()
    return case.slab(f"{case.A} + {case.B} * T", nodes=40)[2]


def fuel_rod_live_gap():
    """A pellet and its cladding with a gap that follows the metal."""
    import g4gen
    import g4molecule
    import g4regions
    import g4study
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Fuel", "shape": "tube", "mother": "World", "unit": "m",
         "params": {"rmin": 0.0, "rmax": 0.0041, "half_z": 0.0063},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
         "material": "G4_WATER", "sensitive": True},
        {"name": "Clad", "shape": "tube", "mother": "World", "unit": "m",
         "params": {"rmin": 0.0041, "rmax": 0.0048, "half_z": 0.0063},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
         "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Fuel"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("UO2"), 1)], density=10.4)
    spec.regions["Clad"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Zr"), 1)], density=6.5)
    for region in spec.regions.values():
        region.temperature = 600.0
    s = g4study.Study("rod with a live gap")
    s.domains = [
        _domain("heat", "stack_1d", ["Fuel"], nodes=8, k_of_T="3.0",
                gap_width=4e-5, gap_gas_conductivity=0.3,
                gap_min_width=5e-6, expansion=1e-5),
        _domain("heat", "stack_1d", ["Clad"], nodes=5, k_of_T="20.0",
                right_temperature=600.0, expansion=6e-6)]
    s.goals = [g4study.Goal(quantity="temperature", where=["Fuel"])]
    s.open += [g4study.Open(quantity="heat_source", where="Fuel", answer=250.0),
               g4study.Open(quantity="heat_source", where="Clad", answer=0.0)]
    s.schedule.update(t_end=300.0, dt=30.0, integrator="ros2", rtol=1e-8,
                      atol=1e-5)
    return _run(s, spec)


def fuel_rod(tests):
    import test_thermal_geometry as geometry
    case = geometry.AFuelRodIsThreeResistancesInSeries(
        "test_the_centreline_matches_the_series_resistance")
    return case.rod(nodes=12)[2]


def slab_diffusion(tests):
    import test_local_composition as local
    return local.slab(nodes=12, transport={"diffusivity": 1e-6},
                      t_end=2000.0, dt=200.0).run()


def slab_flux_face(tests):
    import test_local_composition as local
    return local.slab(nodes=10, initial="1", t_end=500.0, dt=500.0,
                      transport={"diffusivity": 1e-7, "left_boundary": "flux",
                                 "left_flux": "Ethanol: 1e-06"}).run()


def slab_held_concentrations(tests):
    import test_local_composition as local
    return local.slab(nodes=20, initial="1", t_end=20000.0, dt=2000.0,
                      transport={"diffusivity": 1e-6,
                                 "left_boundary": "concentration",
                                 "left_concentration": "Ethanol: 2.0",
                                 "right_boundary": "concentration",
                                 "right_concentration": "Ethanol: 0.0"}).run()


def slab_flow(tests):
    import test_local_composition as local
    return local.slab(nodes=10, initial="1", t_end=500.0, dt=50.0,
                      transport={"diffusivity": 1e-8,
                                 "velocity": 2 * local.HALF / 1000.0,
                                 "inlet_concentration": "Ethanol: 1.0"}).run()


def vessel_transport(tests):
    import test_local_composition as local
    return local.vessel(power=1200.0, t_end=300, dt=30,
                        transport={"diffusivity": 1e-6}).run()


def vessel_activated_diffusion(tests):
    import test_local_composition as local
    return local.vessel(power=1200.0, t_end=300, dt=30,
                        transport={"diffusivity": 2e-3,
                                   "diffusion_Q": 30000.0,
                                   "right_boundary": "concentration",
                                   "right_concentration":
                                       "Water: 50.0, Ethanol: 0.1, P: 0.0"}
                        ).run()


def slab_local_mixture(tests):
    import test_local_composition as local
    case = local.PropertiesFollowTheLocalMixture
    return local.slab(material=case.BETTER, **case.HOT).run()


def joule_through_current(tests):
    import test_joule_spatial as joule
    spec = joule.strap(0.02, 0.05, 0.5)
    return joule.run(spec, joule.study(
        spec, 0.02, 0.05 * 0.5, 0.02, nodes=10, k=1.0, rho0=1.0, alpha=0.004,
        direction="through", current=17.0, h=200.0, t_end=40000.0))


def joule_along_current(tests):
    import test_joule_spatial as joule
    spec = joule.strap(0.02, 0.05, 0.5)
    return joule.run(spec, joule.study(
        spec, 0.02, 0.05 * 0.5, 0.5, nodes=10, k=5.0, rho0=1e-6, alpha=0.004,
        direction="along", current=600.0, h=200.0, t_end=40000.0))


def joule_held_busbar(tests):
    import test_joule_spatial as joule
    spec = joule.strap(0.01, 0.05, 1.0)
    return joule.run(spec, joule.study(
        spec, 0.01, 0.05, 1.0, nodes=5, current=3000.0, held=joule.T_F,
        t_end=4000.0))


def joule_tube_through_voltage(tests):
    """A radial current across a tube's wall, driven by a voltage."""
    import g4study
    spec = _tube("Heater", 0.004, 0.009, 0.02, "C", 2.2, 300.0)
    s = g4study.Study("radial heater")
    s.goals = [g4study.Goal(quantity="temperature_max", where=["Heater"])]
    s.domains = [
        _domain("heat", "stack_1d", ["Heater"], nodes=8, k=2.0,
                cooled_face="back"),
        _domain("joule_heating", "spatial_1d", ["Heater"], resistivity=0.05,
                alpha_resistivity=-0.0005, reference_temperature=300.0,
                direction="through", drive="voltage", voltage=1.0)]
    s.open += [g4study.Open(quantity="current", where="Heater", answer=0.0),
               g4study.Open(quantity="htc", where="Heater", answer=150.0),
               g4study.Open(quantity="coolant_temperature", where="Heater",
                            answer=300.0)]
    s.schedule.update(t_end=3000.0, dt=300.0)
    return _run(s, spec)


def joule_rod_along(tests):
    """A current along a solid rod, which the stack solves by radius."""
    import g4study
    spec = _tube("Rod", 0.0, 0.003, 0.1, "Cu", 8.96, 300.0)
    s = g4study.Study("rod")
    s.goals = [g4study.Goal(quantity="temperature_max", where=["Rod"])]
    s.domains = [
        _domain("heat", "stack_1d", ["Rod"], nodes=6, k=50.0,
                cooled_face="back"),
        _domain("joule_heating", "spatial_1d", ["Rod"], resistivity=2e-7,
                alpha_resistivity=0.004, reference_temperature=300.0,
                direction="along", drive="current")]
    s.open += [g4study.Open(quantity="current", where="Rod", answer=250.0),
               g4study.Open(quantity="htc", where="Rod", answer=2000.0),
               g4study.Open(quantity="coolant_temperature", where="Rod",
                            answer=300.0)]
    s.schedule.update(t_end=600.0, dt=60.0)
    return _run(s, spec)


CASES = {
    "pellet_curves": lambda tests: pellet_curves(),
    "tube_cooled": lambda tests: tube_cooled(),
    "shell_both_faces": lambda tests: shell_both_faces(),
    "steady_blocks": slab_steady_blocks,
    "conductivity_of_T": conductivity_of_T,
    "fuel_rod": fuel_rod,
    "fuel_rod_live_gap": lambda tests: fuel_rod_live_gap(),
    "slab_diffusion": slab_diffusion,
    "slab_flux_face": slab_flux_face,
    "slab_held_concentrations": slab_held_concentrations,
    "slab_flow": slab_flow,
    "vessel_transport": vessel_transport,
    "vessel_activated_diffusion": vessel_activated_diffusion,
    "slab_local_mixture": slab_local_mixture,
    "joule_through_current": joule_through_current,
    "joule_along_current": joule_along_current,
    "joule_held_busbar": joule_held_busbar,
    "joule_tube_through_voltage": joule_tube_through_voltage,
    "joule_rod_along": joule_rod_along,
}


def _record(result, started):
    finals, peaks = {}, {}
    for signal, series in result.data.items():
        if series:
            value = series[-1]
            finals[signal] = (value if isinstance(value, float)
                              and math.isfinite(value) else repr(value))
            sizes = [abs(v) for v in series
                     if isinstance(v, float) and math.isfinite(v)]
            peaks[signal] = max(sizes, default=0.0)
    fields = {signal: list(snapshots[-1][1].values)
              for signal, snapshots in result.fields.items() if snapshots}
    for signal, snapshots in result.fields.items():
        sizes = [abs(v) for _t, field in snapshots for v in field.values
                 if isinstance(v, float) and math.isfinite(v)]
        peaks[f"field {signal}"] = max(sizes, default=0.0)
    return {"finals": finals, "peaks": peaks, "fields": fields,
            "samples": len(result.t),
            "steps": result.steps, "rejected": result.rejected,
            "wall": time.time() - started}


def take(root, out_path, only=()):
    root = os.path.abspath(root)
    sys.path.insert(0, os.path.join(root, "tests"))
    sys.path.insert(0, root)
    os.chdir(root)
    import g4blocks           # noqa: F401  (registers the block types)
    import g4elec             # noqa: F401
    record = {}
    for name, build in CASES.items():
        if only and name not in only:
            continue
        started = time.time()
        try:
            found = build(None)
            if isinstance(found, dict):
                for part, result in found.items():
                    record[f"{name}.{part}"] = _record(result, started)
            else:
                record[name] = _record(found, started)
            said = f"{time.time() - started:.1f} s"
        except Exception as error:
            record[name] = {"error": f"{type(error).__name__}: {error}"}
            said = record[name]["error"]
        print(f"{name:<30} {said}", flush=True)
        with open(out_path, "w", encoding="utf-8") as handle:
            json.dump(record, handle, indent=1)
    return record


def _relative(a, b, peak=0.0):
    """How far apart, against the largest the number ever was in the run.

    A signal that decays to nothing - a spread once a body is mixed, a flux at
    steady state - ends as rounding noise, and two runs' noise differs by all
    of itself. Against its own peak that is the rounding it is.
    """
    if isinstance(a, str) or isinstance(b, str):
        return 0.0 if a == b else math.inf
    if a == b:
        return 0.0
    scale = max(abs(a), abs(b), peak)
    return abs(a - b) / scale if scale > 0 else math.inf


# What reassembling one discretisation can move a number by, and no more: the
# largest seen across every heat case was 1.3e-13.
ROUNDING = 1e-11


def compare(before, after):
    """(lines, worst relative difference over every case)."""
    lines, worst_all, identical = [], 0.0, 0
    for case in sorted(before):
        b, a = before[case], after.get(case)
        if a is None:
            lines.append(f"MISSING  {case}")
            worst_all = math.inf
            continue
        if "error" in b or "error" in a:
            if b.get("error") != a.get("error"):
                lines.append(f"CHANGED  {case}: error {b.get('error')!r} -> "
                             f"{a.get('error')!r}")
                worst_all = math.inf
            else:
                identical += 1
            continue
        worst, where, notes = 0.0, "", []
        for signal, value in b["finals"].items():
            if signal not in a["finals"]:
                notes.append(f"lost {signal}")
                worst = math.inf
                continue
            peak = max(b.get("peaks", {}).get(signal, 0.0),
                       a.get("peaks", {}).get(signal, 0.0))
            gap = _relative(value, a["finals"][signal], peak)
            if gap > worst:
                worst, where = gap, signal
        for signal, values in b["fields"].items():
            other = a["fields"].get(signal)
            if other is None or len(other) != len(values):
                notes.append(f"field {signal} lost or reshaped")
                worst = math.inf
                continue
            size = max([abs(v) for v in values + other
                        if isinstance(v, float)]
                       + [b.get("peaks", {}).get(f"field {signal}", 0.0),
                          a.get("peaks", {}).get(f"field {signal}", 0.0)],
                       default=0.0)
            for index, (x, y) in enumerate(zip(values, other)):
                gap = _relative(x, y, size)
                if gap > worst:
                    worst, where = gap, f"field {signal}[{index}]"
        for signal in sorted(set(a["finals"]) - set(b["finals"])):
            notes.append(f"new {signal}")
        for key in ("samples", "steps", "rejected"):
            if b[key] != a[key]:
                notes.append(f"{key} {b[key]} -> {a[key]}")
        if worst == 0.0 and not notes:
            identical += 1
            lines.append(f"SAME     {case}")
        else:
            label = ("ROUNDING" if worst <= ROUNDING and not notes
                     else "MOVED   ")
            lines.append(f"{label} {case}: largest {worst:.2e} at {where}"
                         + ("; " + "; ".join(notes) if notes else ""))
        worst_all = max(worst_all, worst)
    head = (f"{identical} of {len(before)} cases identical; largest relative "
            f"difference anywhere {worst_all:.2e}")
    return [head] + lines, worst_all


def main(argv):
    if len(argv) >= 3 and argv[0] == "take":
        if os.environ.get("DOMAIN_SNAPSHOT_CHILD") != "1":
            env = dict(os.environ, DOMAIN_SNAPSHOT_CHILD="1",
                       PYTHONIOENCODING="utf-8")
            env.pop("PYTHONPATH", None)
            return subprocess.call([sys.executable, os.path.abspath(__file__)]
                                   + [argv[0], os.path.abspath(argv[1]),
                                      os.path.abspath(argv[2])] + argv[3:],
                                   env=env)
        take(argv[1], argv[2], set(argv[3:]))
        return 0
    if len(argv) == 3 and argv[0] == "compare":
        with open(argv[1], encoding="utf-8") as handle:
            before = json.load(handle)
        with open(argv[2], encoding="utf-8") as handle:
            after = json.load(handle)
        lines, _worst = compare(before, after)
        print("\n".join(lines))
        return 0
    print(__doc__.strip().split("\n\n")[1])
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
