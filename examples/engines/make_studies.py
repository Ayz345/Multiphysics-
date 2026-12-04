"""Write a saved study for every verified engine case.

Each `tests/check_*.py` drives an adapter directly, which proves the bridge
works but says nothing about whether a person can open the same case in the
app and press Run. This writes the studies that close that gap: one saved
`*_study.json` per verified case, each carrying its own geometry, its goal, its
engine use and the path to its solver connection.

    python examples/engines/make_studies.py

Needs no solver. Writing a study and compiling it is wiring, not physics: the
check at the end asserts that every study reopens and compiles, and reports
separately whether the machine could actually run it. Those are different
questions and the output keeps them apart.

To use one: launch the app (`launch_with_engines.ps1`), open the study in
**System model**, double-click the engine on the method review to confirm the
**Solver connection JSON**, press **Check**, then run.

The connections say `fixed_geometry`, so each solver uses the reference model
named in its connection rather than a translation of the geometry below. The
bodies here exist so the study has a region to hang the goal on, and their
dimensions match the reference model so the two do not contradict each other.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1].parent
sys.path.insert(0, str(ROOT))

import g4compile                                          # noqa: E402
import g4gen                                              # noqa: E402
import g4molecule                                         # noqa: E402
import g4regions                                          # noqa: E402
import g4study                                            # noqa: E402

HERE = Path(__file__).resolve().parent


def spec_for(name, shape, params, mixture, temperature, unit="cm"):
    """A one-body model, named the way the connection's `where` names it."""
    config = g4gen.default_config()
    config["volumes"] = [{
        "name": name, "shape": shape, "mother": "World", "unit": unit,
        "params": params, "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": unit,
        "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions[name].mixture = mixture
    spec.regions[name].temperature = temperature
    return spec


def spec_for_part(name, step, faces, mixture, temperature):
    """A one-body model whose body is a CAD part, with names on its faces.

    `faces` maps a name to a test of a face's signature - what a person does
    on the geometry page by pointing, done here by saying where the face is.
    Each test has to pick exactly one face, so a part that changed under this
    script fails here and not in a solver.
    """
    import g4cad
    record, found = g4cad.describe(str(HERE / step))
    for label, fits in faces.items():
        chosen = [signature for _tag, signature in found if fits(signature)]
        if len(chosen) != 1:
            raise SystemExit(f"{step}: {len(chosen)} faces fit {label!r}, not one")
        record["faces"][label] = chosen
    config = g4gen.default_config()
    config["volumes"] = [{
        "name": name, "shape": "cad", "mother": "World", "unit": "m",
        "params": record, "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
        "material": "G4_Ti", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions[name].mixture = mixture
    spec.regions[name].temperature = temperature
    return spec


def spec_for_assembly(step, bodies):
    """A model whose bodies are the solids of one CAD file, and the faces they
    share named once, in the geometry, the way the app's Import part does it.

    `bodies` maps each solid's name in the file to (mixture, temperature,
    {face name: test of a signature}).
    """
    import g4cad
    found, shared = g4cad.describe_all(str(HERE / step))
    names = [name for name, _record, _faces in found]
    if sorted(names) != sorted(bodies):
        raise SystemExit(f"{step} holds {names}, not {sorted(bodies)}")
    config = g4gen.default_config()
    config["volumes"] = volumes = []
    for name, record, faces in found:
        for label, fits in bodies[name][2].items():
            chosen = [sig for _tag, sig in faces if fits(sig)]
            if len(chosen) != 1:
                raise SystemExit(f"{step}: {len(chosen)} faces of {name} fit "
                                 f"{label!r}, not one")
            record["faces"][label] = chosen
        volumes.append({
            "name": name, "shape": "cad", "mother": "World", "unit": "m",
            "params": record, "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
            "material": "G4_Fe", "sensitive": True})
    config["interfaces"] = [
        {"name": g4cad.interface_name(names[i], names[j]),
         "between": sorted((names[i], names[j])), "faces": entry["faces"],
         "conformal": True}
        for entry in shared for i, j in [entry["between"]]]
    spec = g4regions.SystemSpec.from_config(config)
    for name, (mixture, temperature, _faces) in bodies.items():
        spec.regions[name].mixture = mixture
        spec.regions[name].temperature = temperature
    return spec


def spec_for_placed(parts):
    """A model whose bodies are parts of separate CAD files, each placed where
    its pos and rotation say, and the faces they share found where they stand
    (`g4cad.describe_placed`) and named once, in the geometry (stage 6b).

    `parts` maps each body's name to (its STEP file, its origin in metres, its
    rotation or None, mixture, temperature, {face name: test of a signature in
    the part's own frame}).
    """
    import g4cad
    config = g4gen.default_config()
    config["volumes"] = volumes = []
    for name, (step, origin, rotation, _mixture, _temperature, tests) in parts.items():
        record, faces = g4cad.describe(str(HERE / step))
        for label, fits in tests.items():
            chosen = [sig for _tag, sig in faces if fits(sig)]
            if len(chosen) != 1:
                raise SystemExit(f"{step}: {len(chosen)} faces fit {label!r}, not one")
            record["faces"][label] = chosen
        volume = {"name": name, "shape": "cad", "mother": "World", "unit": "m",
                  "params": record, "pos": dict(zip("xyz", origin)),
                  "pos_unit": "m", "material": "G4_Fe", "sensitive": True}
        if rotation is not None:
            volume["rotation"] = rotation
        volumes.append(volume)
    config["interfaces"] = [
        {"name": g4cad.interface_name(*entry["between"]),
         "between": list(entry["between"]), "faces": entry["faces"],
         "conformal": True}
        for entry in g4cad.describe_placed(volumes)]
    spec = g4regions.SystemSpec.from_config(config)
    for name, (_s, _o, _r, mixture, temperature, _t) in parts.items():
        spec.regions[name].mixture = mixture
        spec.regions[name].temperature = temperature
    return spec


def uranium_metal():
    """Godiva's HEU alloy, as a density and an element."""
    return g4molecule.Mixture([(g4molecule.lookup("U"), 1)], density=18.74)


def uranium_dioxide():
    return g4molecule.Mixture([(g4molecule.lookup("UO2"), 1)], density=10.4)


def caesium():
    return g4molecule.Mixture([(g4molecule.lookup("Cs"), 1)], density=1.93)


def water():
    return g4molecule.material("Light water").mixture()


# ---------------------------------------------------------------------------
# The studies
#
# Each returns (filename, Study, spec). `why` is the sentence the app shows
# against the engine on the method review, so it is written for a reader who
# has just opened the study and wants to know what it is about to do.
# ---------------------------------------------------------------------------

def godiva():
    """A bare HEU sphere, run once for its eigenvalue.

    Criticality is a property of the configuration, not of the clock, so this
    is a precompute: one eigenvalue run before the integration starts. The
    answer is comparable against HEU-MET-FAST-001, which is the point of it.
    """
    spec = spec_for("Core", "sphere", {"rmax": 8.7407}, uranium_metal(), 293.15)
    study = g4study.Study("Godiva criticality benchmark (OpenMC)")
    study.goals = [g4study.Goal(quantity="k_eff", where=["Core"])]
    study.engine_uses = [g4study.EngineUse(
        "openmc", usage="precompute", produces=["k_eff", "neutron_flux"],
        params={"config": "examples/engines/godiva.json",
                "workdir": "tests/openmc_wsl"},
        why="One eigenvalue run on the ICSBEP HEU-MET-FAST-001 sphere. Its "
            "benchmark value is 1.0000 +/- 0.0010, which is a number nobody "
            "in this project chose.")]
    study.schedule.update(t_end=1, dt=1)
    return "godiva_study.json", study, spec


def pincell():
    """An LEU pin cell, run for its eigenvalue and its Doppler coefficient.

    The connection asks for `alpha_fuel`, which costs a second eigenvalue run
    at a raised fuel temperature. A coefficient is not a quantity: it does not
    appear in `produces` and never joins the state vector. It arrives on the
    model, where point kinetics reads it at the solver's own resolution.
    """
    spec = spec_for("Fuel", "tube", {"rmax": 0.41, "half_z": 0.63},
                    uranium_dioxide(), 900.0)
    study = g4study.Study("LEU pin cell eigenvalue and Doppler coefficient (OpenMC)")
    study.goals = [g4study.Goal(quantity="k_eff", where=["Fuel"])]
    study.engine_uses = [g4study.EngineUse(
        "openmc", usage="precompute", produces=["k_eff", "neutron_flux"],
        params={"config": "examples/engines/pincell.json",
                "workdir": "tests/openmc_wsl"},
        why="Two eigenvalue runs 606 K apart. The first is the eigenvalue, "
            "the pair is the fuel temperature coefficient that point kinetics "
            "integrates.")]
    study.schedule.update(t_end=1, dt=1)
    return "pincell_study.json", study, spec


def pincell_burn():
    """Five days of burnup on the same pin cell.

    A depletion runs a whole schedule inside one invocation and reports where
    it ended, so it is a post answer. It is not an inventory the app carries
    forward: see the limits in SCIENTIFIC_VALIDATION.md before reading the
    numbers as a coupled burnup.
    """
    spec = spec_for("Fuel", "tube", {"rmax": 0.41, "half_z": 0.63},
                    uranium_dioxide(), 900.0)
    study = g4study.Study("Pin cell depletion, five days at 250 W (OpenMC)")
    study.goals = [g4study.Goal(quantity="activity", where=["Fuel"])]
    study.engine_uses = [g4study.EngineUse(
        "openmc", usage="post", produces=["activity", "decay_heat", "k_eff"],
        params={"config": "examples/engines/pincell_burn.json",
                "workdir": "tests/openmc_wsl"},
        why="Five one-day steps at 250 W in 0.665 cm3 of fuel, tracking the "
            "nuclides the connection lists. The schedule is the connection's, "
            "not the study clock's.")]
    study.schedule.update(t_end=1, dt=1)
    return "pincell_burn_study.json", study, spec


def decay():
    """Ten years of caesium-137, which has a closed form to check against."""
    spec = spec_for("Sample", "box", {"half_x": 1, "half_y": 1, "half_z": 1},
                    caesium(), 293.15)
    study = g4study.Study("Caesium-137 decay over ten years (OpenMC)")
    study.goals = [g4study.Goal(quantity="activity", where=["Sample"])]
    study.engine_uses = [g4study.EngineUse(
        "openmc", usage="post", produces=["activity", "decay_heat"],
        params={"config": "examples/engines/decay.json",
                "workdir": "tests/openmc_wsl"},
        why="Pure decay at zero source rate, so the answer is exp(-lambda t) "
            "and can be checked against it rather than against another code.")]
    study.schedule.update(t_end=1, dt=1)
    return "decay_study.json", study, spec


def couette():
    """Planar Couette flow, whose steady mean velocity is exactly U/2.

    The connection needs `control_signal`, so the study answers it. An engine
    input nothing supplies is a compile failure, not a zero.
    """
    spec = spec_for("Body", "box", {"half_x": 0.5, "half_y": 0.5, "half_z": 0.5},
                    water(), 300.0, unit="m")
    study = g4study.Study("Couette flow against its exact solution (OpenFOAM)")
    study.goals = [g4study.Goal(quantity="mass_flow", where=["Body"])]
    study.open = [g4study.Open(quantity="control_signal", where="*", answer=1.0)]
    study.engine_uses = [g4study.EngineUse(
        "cfd", usage="per_step", produces=["mass_flow"],
        params={"config": "examples/engines/couette.json",
                "workdir": "tests/openfoam_validation"},
        why="icoFoam on a moving-lid channel. The steady mean x-velocity is "
            "U/2 exactly, so the reported mass flow has an analytical target.")]
    study.schedule.update(t_end=1, dt=1)
    return "couette_study.json", study, spec


def cht():
    """A plate heated from below in a stream, its heat crossing into the fluid -
    conjugate heat transfer, two OpenFOAM participants coupled by preCICE
    (stage 7b, M2): preCICE's flow-over-heated-plate tutorial at Vynnycky et
    al. 1998's Fig. 8(a) conditions, checked against the paper by
    tests/check_cht_published.py.

    Two boxes where the case's two meshes stand, in metres: the channel the
    fluid fills (2 b high, from 2 b before the plate to 5 b after it, 0.4 m
    deep) and the plate under it (1 b long, 0.25 b thick). The case states its
    own fluid and solid; the bodies' matter is what the study's own pages show.
    """
    config = g4gen.default_config()
    config["world"] = dict(config["world"], half_x=8.0, half_y=3.0, half_z=1.0,
                           unit="m")
    config["volumes"] = [
        {"name": name, "shape": "box", "mother": "World", "unit": "m",
         "params": dict(zip(("half_x", "half_y", "half_z"), half)),
         "pos": dict(zip("xyz", centre)), "pos_unit": "m",
         "material": "G4_WATER", "sensitive": True}
        for name, half, centre in (("Channel", (4.0, 1.0, 0.2), (2.0, 1.0, 0.2)),
                                   ("Plate", (0.5, 0.125, 0.2), (0.5, -0.125, 0.2)))]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Channel"].mixture = water()
    spec.regions["Channel"].temperature = 300.0
    spec.regions["Plate"].mixture = g4molecule.Mixture([(g4molecule.lookup("Al"), 1)],
                                                       density=2.7)
    spec.regions["Plate"].temperature = 310.0
    study = g4study.Study("A heated plate in a stream: conjugate heat transfer "
                          "(two OpenFOAM participants, preCICE)")
    study.goals = [g4study.Goal(quantity="temperature", where=["Plate"], reduce="max"),
                   g4study.Goal(quantity="interface_balance", where=["Plate"])]
    study.engine_uses = [g4study.EngineUse(
        "cfd", usage="precompute",
        produces=["temperature", "heat_flux", "velocity", "interface_balance"],
        params={"config": "examples/engines/cht.json",
                "workdir": "tests/cht_validation"},
        why="buoyantPimpleFoam in the channel and laplacianFoam in the plate, "
            "coupled implicitly by preCICE window by window, run once to its "
            "steady end before the study's clock. The plate's surface "
            "temperature is the paper's conjugate boundary temperature. The "
            "case is preCICE's tutorial with one change to its meshes: the "
            "solid's interface cells are the fluid's, so the heat each side "
            "computes across it agrees.")]
    study.schedule.update(t_end=1, dt=1)
    return "cht_study.json", study, spec


def coupled():
    """Two engines that each need the other's answer, solved by iteration.

    Power falls as the fuel heats and the fuel heats in proportion to the
    power, so neither engine can go first. Before iterated coupling existed
    this study was refused outright; explicit coupling still refuses it, which
    is why the schedule turns iteration on.

    Both sides are correlations rather than solvers, deliberately: this is the
    one coupled example that runs in milliseconds on any machine with nothing
    installed, and its steady state can be worked out by hand:

        P = P0 (1 + a (T_in - T0)) / (1 - P0 a R) = 90.909... W
        T = T_in + R P                            = 345.454... K

    A single pass - one engine, then the other, which is what explicit
    coupling would do if it did not refuse - gives 100 W and 350 K instead.
    The physics here is arithmetic; what is being demonstrated is that the
    loop is solved rather than sequenced.
    """
    spec = spec_for("Fuel", "tube", {"rmax": 0.41, "half_z": 0.63},
                    uranium_dioxide(), 300.0)
    study = g4study.Study("Power against temperature, solved as a loop")
    study.goals = [g4study.Goal(quantity="heat_source", where=["Fuel"])]
    study.engine_uses = [
        g4study.EngineUse(
            "openmc", usage="per_step", produces=["heat_source"],
            params={"needs": ["temperature"],
                    "formulas": {"heat_source":
                                 "100.0 * (1 + -0.002 * (temperature - 300.0))"}},
            why="Power against fuel temperature, standing in for a transport "
                "run with a negative temperature coefficient."),
        g4study.EngineUse(
            "cfd", usage="per_step", produces=["temperature"],
            params={"needs": ["heat_source"],
                    "formulas": {"temperature": "300.0 + 0.5 * heat_source"}},
            why="Fuel temperature against power, standing in for a coolant "
                "solve with a fixed thermal resistance."),
    ]
    study.schedule.update(t_end=1, dt=1, coupling="picard",
                          coupling_tol=1e-12, coupling_iters=200)
    return "coupled_study.json", study, spec


def gradient():
    """A body with a hot end, exchanged between engines that disagree on cells.

    The power is four times higher at one end than the other, and the thermal
    engine divides the body into five cells where the source engine used eight.
    A scalar exchange would have reported the body's average temperature
    correctly and lost the hot spot entirely, which is the thing a coupled
    model is usually built to find.

    Runs anywhere with nothing installed. `tests/check_openmc_profile.py` is
    the same shape with a real Monte Carlo transport run in place of the
    formula.
    """
    spec = spec_for("Fuel", "tube", {"rmax": 0.41, "half_z": 20.0},
                    uranium_dioxide(), 900.0)
    study = g4study.Study("An axial power shape, and the hot spot it makes")
    study.goals = [g4study.Goal(quantity="temperature", where=["Fuel"])]
    study.engine_uses = [
        g4study.EngineUse(
            "openmc", usage="per_step", produces=["heat_source"],
            params={"needs": [], "cells": 8,
                    "shapes": {"heat_source": ["1 + 3 * x", "total"]}},
            why="A power that rises along the pin, standing in for a transport "
                "run. Eight cells, and the cells are watts, so they sum to the "
                "body's heat_source."),
        g4study.EngineUse(
            "cfd", usage="per_step", produces=["temperature"],
            params={"needs": ["heat_source"], "cells": 5,
                    "shapes": {"temperature": ["560 + 8 * heat_source", "local"]}},
            why="A coolant correlation on its own five cells. The power is "
                "re-celled onto them conservatively, so nothing is gained or "
                "lost on the way across."),
    ]
    study.schedule.update(t_end=1, dt=1)
    return "gradient_study.json", study, spec


def pellet():
    """A fuel pellet solved as the cylinder it is, heated where the power lands.

    The body is a tube, so the stack solves cylindrical shells: its outer
    cells hold far more material than its centre and conduct across a much
    larger face. Solved as the equivalent slab it used to be, the same body
    and the same power give a centre temperature roughly twice as far above
    the surface.

    The power arrives as a distribution rather than a number, peaked towards
    the rim the way a self-shielded pellet's is, and each cell is heated with
    its own share. Runs anywhere with nothing installed.
    """
    spec = spec_for("Fuel", "tube", {"rmax": 0.41, "half_z": 0.63},
                    uranium_dioxide(), 900.0)
    study = g4study.Study("A pellet solved as a cylinder, heated where the power is")
    study.goals = [g4study.Goal(quantity="temperature", where=["Fuel"])]
    study.domains = [g4study.Domain(
        "heat", "stack_1d", where=["Fuel"],
        params={"nodes": 12, "right_temperature": 900.0,
                "geometry": "auto", "reduction": "mean"})]
    study.engine_uses = [g4study.EngineUse(
        "openmc", usage="per_step", produces=["heat_source"],
        params={"needs": [], "cells": 12,
                "shapes": {"heat_source": ["16.45 * (1 + 0.8 * x * x)",
                                           "total"]}},
        why="A radial power shape rising towards the rim, standing in for a "
            "transport run on a self-shielded pellet. Twelve cells of watts "
            "summing to about 250 W, which is a normal linear rating for a "
            "1.26 cm length of PWR pin.")]
    study.schedule.update(t_start=0.0, t_end=200.0, dt=20.0, integrator="ros2")
    return "pellet_study.json", study, spec


def fuel_rod():
    """A pellet, a gas gap and a cladding tube, as three bodies in contact.

    Nothing here says which faces touch. The two are nested, so the geometry
    settles it: the pellet's outer surface is the clad's inner one. Heat
    crossing into the wrong face would enter at the far side of the body, so
    a contact that cannot be resolved is refused rather than guessed.

    The three resistances in series are the formula every fuel-rod textbook
    prints, and the model sits within about a kelvin of it. Conductivities are
    pinned rather than taken from the material table so that the study is
    about the contact rather than about property data. Runs anywhere with
    nothing installed.
    """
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
    spec.regions["Fuel"].mixture = uranium_dioxide()
    spec.regions["Clad"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Zr"), 1)], density=6.5)
    for region in spec.regions.values():
        region.temperature = 600.0

    study = g4study.Study("A fuel rod: pellet, gap and cladding in contact")
    study.goals = [g4study.Goal(quantity="temperature", where=["Fuel"])]
    study.domains = [
        g4study.Domain("heat", "stack_1d", where=["Fuel"],
                       params={"nodes": 20, "gap_conductance": 6000.0,
                               "k_of_T": "3.0", "reduction": "mean"}),
        g4study.Domain("heat", "stack_1d", where=["Clad"],
                       params={"nodes": 20, "right_temperature": 600.0,
                               "k_of_T": "20.0", "reduction": "mean"})]
    study.open = [
        g4study.Open(quantity="heat_source", where="Fuel", answer=250.0),
        g4study.Open(quantity="heat_source", where="Clad", answer=0.0)]
    study.schedule.update(t_start=0.0, t_end=600.0, dt=60.0, integrator="ros2",
                          rtol=1e-9, atol=1e-5)
    return "fuelrod_study.json", study, spec


def meshed_pellet():
    """The same pellet, meshed in three dimensions and solved by CalculiX.

    The only engine here with no case to supply. It reads the body out of the
    geometry, meshes it, names the boundary faces from where they are and
    writes the deck itself, so there is no second geometry to keep in step.
    `side` is the rim; the flat ends are left adiabatic by saying nothing
    about them.

    Worth opening beside `pellet_study.json`, which is the same body solved as
    one-dimensional radial shells. The two share no code and land within about
    two per cent of each other, and of the closed form.

    Needs gmsh and CalculiX; see ENGINE_INTEGRATIONS.md.
    """
    spec = spec_for("Fuel", "tube", {"rmax": 0.41, "half_z": 0.63},
                    uranium_dioxide(), 900.0)
    study = g4study.Study("A pellet meshed in 3D and solved by CalculiX")
    # The answer is a temperature at every node; the goal says it is about
    # their mean by volume, the number pellet_study.json's shells give.
    study.goals = [g4study.Goal(quantity="temperature", where=["Fuel"],
                                reduce="volume_mean")]
    study.open = [g4study.Open(quantity="heat_source", where="Fuel",
                               answer=250.0)]
    study.engine_uses = [g4study.EngineUse(
        "meshfem", usage="per_step", produces=["temperature"],
        params={"config": "examples/engines/meshfem.json",
                "workdir": "tests/meshfem_runs"},
        why="Meshes the pellet out of this study's own geometry, holds the "
            "rim at 900 K and leaves the ends adiabatic. Answers with the "
            "volume-averaged temperature and the radial profile behind it.")]
    study.schedule.update(t_end=1, dt=1)
    return "meshfem_study.json", study, spec


def meshed_pellet_in_process():
    """The same pellet again, solved by the app's own finite-element backend.

    `meshfem`'s `backend` says who solves the mesh it builds: CalculiX, as
    `meshfem_study.json` does, or `g4fem` in process - the backend roadmap
    stage 5 adopted, which is the same linear tetrahedra and needs no solver
    installed. This is the route a saved study takes into that backend, and
    `tests/check_fem_study.py` runs it: mesh, boundary conditions, a field at
    every node, the number the goal names, and the heat balance.

    Two goals on one quantity, because a field holds more than one answer: the
    hottest node and the mean over the body's own volume. Both are named in
    the file rather than chosen on the way out.

    Needs gmsh and scikit-fem; see ENGINE_INTEGRATIONS.md.
    """
    spec = spec_for("Fuel", "tube", {"rmax": 0.41, "half_z": 0.63},
                    uranium_dioxide(), 900.0)
    study = g4study.Study("A pellet meshed in 3D and solved in process")
    study.goals = [g4study.Goal(quantity="temperature", where=["Fuel"],
                                reduce="max"),
                   g4study.Goal(quantity="temperature", where=["Fuel"],
                                reduce="volume_mean")]
    study.open = [g4study.Open(quantity="heat_source", where="Fuel",
                               answer=250.0)]
    study.engine_uses = [g4study.EngineUse(
        "meshfem", usage="per_step", produces=["temperature",
                                               "energy_balance"],
        params={"config": "examples/engines/meshfem_fem.json",
                "workdir": "tests/meshfem_runs"},
        why="Meshes the pellet out of this study's own geometry and solves "
            "conduction on it with g4fem, the app's finite-element backend, "
            "holding the rim at 900 K and leaving the ends adiabatic. The "
            "goals name which number of the field they want.")]
    study.schedule.update(t_end=1, dt=1)
    return "meshfem_fem_study.json", study, spec


def cad_bracket():
    """A real CAD part: a bracket from a STEP file, two of its faces named.

    Roadmap stage 6's first slice. `bracket.step` - a plate with a hole through
    it and a boss standing on it, written by `make_cad_parts.py` - is a body
    here as a file, a digest and what OpenCASCADE measured of it. Two of its
    nine faces carry names, kept by what each face *is* (`g4cad`): the boss's
    top is `hot`, the plate's underside is `cold`. The connection holds them at
    310 K and 300 K and insulates the rest, and 150 W is released inside - enough
    that the hottest place is inside the plate and not on a held face, so the
    study's first goal is a number of the field. No solver case exists anywhere:
    `meshfem` meshes the part and solves it, in process or with CalculiX.

    `tests/check_cad_part.py` runs it. Needs gmsh and scikit-fem.
    """
    spec = spec_for_part(
        "Bracket", "bracket.step",
        {"hot": lambda face: abs(face["centre"][2] - 0.022) < 1e-9,
         "cold": lambda face: abs(face["centre"][2]) < 1e-9},
        g4molecule.material("Titanium").mixture(), 300.0)
    study = g4study.Study("A bracket from a STEP file, held by two named faces")
    study.goals = [g4study.Goal(quantity="temperature", where=["Bracket"],
                                reduce="max"),
                   g4study.Goal(quantity="temperature", where=["Bracket"],
                                reduce="volume_mean")]
    study.open = [g4study.Open(quantity="heat_source", where="Bracket",
                               answer=150.0)]
    study.engine_uses = [g4study.EngineUse(
        "meshfem", usage="per_step", produces=["temperature",
                                               "energy_balance"],
        params={"config": "examples/engines/bracket_meshfem.json",
                "workdir": "tests/meshfem_runs",
                # Stage 6b: the mesh may enclose no less than 99 % of the
                # part's volume, or the run is refused; at 3 mm it encloses
                # 99.96 %. The one stated tolerance in the corpus, so the
                # reopen sweep has one to keep.
                "volume_tolerance": 0.01},
        why="Meshes the bracket out of its STEP file and solves conduction on "
            "it, holding the face named hot at 310 K and the one named cold "
            "at 300 K. The names are this study's own, on the part's own "
            "faces; nobody wrote a solver case.")]
    study.schedule.update(t_end=1, dt=1)
    return "bracket_study.json", study, spec


def cad_tube():
    """The one imported part with a closed form: a hollow cylinder.

    From `tube_part.step`, its `bore` held at 600 K and its `skin` at 400 K,
    with 400 W released in the wall. The ends are insulated, so the field is
    radial and `tests/check_cad_part.py` holds every node to T(r) - and to the
    same cylinder described as the app's own `tube`, run by the path that
    already worked.
    """
    spec = spec_for_part(
        "Tube", "tube_part.step",
        {"bore": lambda face: (face["type"] == "Cylinder"
                               and face["box"][3] - face["box"][0] < 0.015),
         "skin": lambda face: (face["type"] == "Cylinder"
                               and face["box"][3] - face["box"][0] > 0.015)},
        g4molecule.material("316 stainless steel").mixture(), 400.0)
    study = g4study.Study("A hollow cylinder from a STEP file, against its closed form")
    study.goals = [g4study.Goal(quantity="temperature", where=["Tube"],
                                reduce="max"),
                   g4study.Goal(quantity="temperature", where=["Tube"],
                                reduce="volume_mean")]
    study.open = [g4study.Open(quantity="heat_source", where="Tube",
                               answer=400.0)]
    study.engine_uses = [g4study.EngineUse(
        "meshfem", usage="per_step", produces=["temperature",
                                               "energy_balance"],
        params={"config": "examples/engines/tube_part_meshfem.json",
                "workdir": "tests/meshfem_runs"},
        why="Meshes the cylinder out of its STEP file and solves conduction "
            "between its bore, held at 600 K, and its skin, at 400 K. The "
            "closed form for that is what the check holds it to.")]
    study.schedule.update(t_end=1, dt=1)
    return "tube_part_study.json", study, spec


def cad_wall():
    """Two bodies that touch, from one CAD file, their interface named once.

    Roadmap stage 6's second done-when. `wall.step` holds two slabs - `Lower`,
    5 mm of steel, under `Upper`, 10 mm of uranium dioxide with 20 W released in
    it - enough that its hottest place is inside it and not on a held face - named in the file and touching on one face. The face is in the
    geometry once, as `Lower|Upper`, and both bodies use it: `meshfem` meshes
    them as one conformal mesh and solves them as one system, each with its
    own conductivity, and each answers on its own part. Held at 300 K under
    and 350 K on top, a wall of two layers has a closed form, which is what
    `tests/check_cad_assembly.py` holds the shared face to.
    """
    spec = spec_for_assembly("wall.step", {
        "Lower": (g4molecule.material("316 stainless steel").mixture(), 300.0,
                  {"under": lambda face: abs(face["centre"][2]) < 1e-9}),
        "Upper": (uranium_dioxide(), 350.0,
                  {"top": lambda face: abs(face["centre"][2] - 0.015) < 1e-9})})
    study = g4study.Study("A wall of two layers from one CAD file")
    study.goals = [g4study.Goal(quantity="temperature", where=["Upper"],
                                reduce="max"),
                   g4study.Goal(quantity="temperature", where=["Lower"],
                                reduce="surface_mean(Lower|Upper)")]
    study.open = [g4study.Open(quantity="heat_source", where="Upper",
                               answer=20.0),
                  g4study.Open(quantity="heat_source", where="Lower",
                               answer=0.0)]
    study.engine_uses = [g4study.EngineUse(
        "meshfem", usage="per_step", produces=["temperature",
                                               "energy_balance"],
        params={"config": "examples/engines/wall_meshfem.json",
                "workdir": "tests/meshfem_runs"},
        why="Meshes the two slabs as one conformal mesh out of their one STEP "
            "file and solves conduction through both, the face they share "
            "inside the solve. Each body's balance is its own account of that "
            "face, so it measures the mesh.")]
    study.schedule.update(t_end=1, dt=1)
    return "wall_study.json", study, spec


def cad_wall_placed():
    """The same wall from two files, each slab a part of its own.

    Stage 6b, milestone 3b: a part is solved where it is placed. The lower
    slab stands at its file's origin; the upper one, drawn in its own file
    with its corner at the origin, is turned a quarter turn about z and moved
    onto the lower - where the one-file wall has it. The face they share is
    found by OpenCASCADE where they stand and stated once, `Lower|Upper`, as
    in the one-file wall; `meshfem` fragments the two placed parts and meshes
    them as one. Same materials, same held faces, same closed form, which
    `tests/check_cad_assembly.py` holds it to beside the one-file wall. The
    one body in the shipped files stated turned.
    """
    spec = spec_for_placed({
        "Lower": ("wall_lower.step", (0.0, 0.0, 0.0), None,
                  g4molecule.material("316 stainless steel").mixture(), 300.0,
                  {"under": lambda face: abs(face["centre"][2]) < 1e-9}),
        "Upper": ("wall_upper.step", (0.02, 0.0, 0.005),
                  {"axis": [0, 0, 1], "angle": 90}, uranium_dioxide(), 350.0,
                  {"top": lambda face: abs(face["centre"][2] - 0.010) < 1e-9})})
    study = g4study.Study("A wall of two layers from two CAD files, one turned "
                          "and placed")
    study.goals = [g4study.Goal(quantity="temperature", where=["Upper"],
                                reduce="max"),
                   g4study.Goal(quantity="temperature", where=["Lower"],
                                reduce="surface_mean(Lower|Upper)")]
    study.open = [g4study.Open(quantity="heat_source", where="Upper",
                               answer=20.0),
                  g4study.Open(quantity="heat_source", where="Lower",
                               answer=0.0)]
    study.engine_uses = [g4study.EngineUse(
        "meshfem", usage="per_step", produces=["temperature",
                                               "energy_balance"],
        params={"config": "examples/engines/wall_meshfem.json",
                "workdir": "tests/meshfem_runs"},
        why="Places the two slabs from their own files - the upper one turned "
            "- fragments them where they stand and meshes them as one "
            "conformal mesh, the face they share inside the solve.")]
    study.schedule.update(t_end=1, dt=1)
    return "wall_placed_study.json", study, spec


TUBE_BANK = (3, 3)
"""Rows and columns of the tube bank - the one place they are said."""

TUBE_BANK_POWER = 200.0
"""Watts released in each tube's wall."""


def tube_bank_pair(row, column):
    """The bore and skin temperatures of the tube in `row`, `column`: nine
    different pairs, so that no two tubes carry the same heat.

    The one rule that turns a place in the bank into a load, and it lives here,
    in the maker: the study states the nine pairs it gives, each under its
    tube's name, and nothing that reads the study derives a load from where a
    tube stands (stage 6b, M3c; Gate's C4). Each row's bore 50 K hotter and
    its skin 2 K cooler, each column's 10 K and 5 K - distinct, and physical
    for any bank up to 60 columns."""
    return 500.0 + 50.0 * row + 10.0 * column, 400.0 - 2.0 * row - 5.0 * column


def cad_tube_bank():
    """The tube part, described once and placed nine times by a rule.

    Stage 6b, milestone 3c: repeated geometry. `tube_part.step` is written into
    the geometry ONCE, with a `repeat` rule - a grid of 3 x 3 at 30 mm, the
    tubes free-standing, 10 mm apart - and the study solves its nine instances,
    `Tube#1` .. `Tube#9`, numbered along x first. Each has its own bore and
    skin temperature (`tube_bank_pair`), stated in the study under its own
    name, and 200 W released in its wall, so each has its own closed form -
    radial conduction between the two - which `tests/check_tube_bank.py` holds
    every tube to. `meshfem` meshes the description once and moves that mesh
    to each place.
    """
    import g4placement
    spec = spec_for_part(
        "Tube", "tube_part.step",
        {"bore": lambda face: (face["type"] == "Cylinder"
                               and face["box"][3] - face["box"][0] < 0.015),
         "skin": lambda face: (face["type"] == "Cylinder"
                               and face["box"][3] - face["box"][0] > 0.015)},
        g4molecule.material("316 stainless steel").mixture(), 400.0)
    rows, columns = TUBE_BANK
    g4placement.described(spec.config)[0]["repeat"] = {
        "kind": "grid", "counts": [columns, rows, 1], "pitch": [0.03, 0.03, 0.0]}
    # The matter stated once, on the tube's own entry, which each of the nine
    # takes (review 8, B10), and each tube stating only where it starts - its
    # skin's temperature - for itself, key by key (review 9, D2): the file a
    # person writes, read the way the app reads one, so the save writes it
    # back as stated (review 9, D1).
    # Each body filled by a ready-made material carries its name and its
    # measured values (stage 7b, M0b, on the project owner's word: the re-make).
    model = spec.to_dict()
    boundary = {}
    for name, (_description, number) in g4placement.instance_table(
            spec.config).items():
        row, column = divmod(number - 1, columns)
        bore, skin = tube_bank_pair(row, column)
        boundary[name] = {"bore": bore, "skin": skin}
        model["regions"][name] = {"temperature": skin}
    spec = g4regions.SystemSpec.from_dict(model)
    study = g4study.Study("A bank of nine tubes, described once and placed by a rule")
    study.goals = [g4study.Goal(quantity="temperature", where=[name],
                                reduce="max") for name in boundary]
    study.goals.append(g4study.Goal(quantity="mesh_deficit", where=["Tube#5"]))
    study.open = [g4study.Open(quantity="heat_source", where=name,
                               answer=TUBE_BANK_POWER) for name in boundary]
    study.engine_uses = [g4study.EngineUse(
        "meshfem", usage="per_step", produces=["temperature",
                                               "energy_balance"],
        params={"config": "examples/engines/tube_bank_meshfem.json",
                "workdir": "tests/meshfem_runs", "boundary": boundary},
        why="Meshes the tube once out of its STEP file, moves that mesh to "
            "each of the nine places the rule gives, and solves conduction in "
            "each between its bore and its skin, held at the pair the study "
            "states for it. Each tube's closed form is what the check holds "
            "it to.")]
    study.schedule.update(t_end=1, dt=1)
    return "tube_bank_study.json", study, spec


def slab_too_hot():
    """How long a surface stood too hot (roadmap stage 7).

    A slab 1 cm thick and 2 cm by 2 cm across, meshed out of this study's own
    geometry and solved by g4fem at every step: face x- is HELD at 900 K,
    face x+ is OPEN, and so are the four sides - no heat crosses them. The
    heating is uniform, a power that ramps from nothing to 400 W over 100 s
    (heat_load.profile). Nothing here solves a 3-D body transiently, so this
    is a quasi-steady series - the steady answer at every step - and the open
    face's temperature is 900 + (P / V) L^2 / (2 k) in closed form. The goal
    asks the hottest place on the open face against melt_generic's 1700 K;
    its answer says how long it stood above it, which the closed form puts at
    150 - 48 = 102 s. `tests/check_field_questions.py` runs it, and again at
    half the rate.

    Needs gmsh and scikit-fem; see ENGINE_INTEGRATIONS.md.
    """
    spec = spec_for("Slab", "box", {"half_x": 0.5, "half_y": 1.0, "half_z": 1.0},
                    uranium_dioxide(), 900.0)
    study = g4study.Study("A slab heated by a ramp: how long its open face was too hot")
    study.domains = [g4study.Domain("heat_load", "profile", where=["Slab"], params={
        "shape": "ramp", "value": 400.0, "baseline": 0.0, "start": 0.0,
        "width": 100.0})]
    study.goals = [g4study.Goal(ask="the hottest place on the open face, x+",
                                quantity="temperature", where=["Slab"],
                                reduce="max(x+)", against="melt_generic")]
    study.engine_uses = [g4study.EngineUse(
        "meshfem", usage="per_step", produces=["temperature", "energy_balance"],
        params={"config": "examples/engines/slab_meshfem.json",
                "workdir": "tests/meshfem_runs"},
        why="Meshes the slab out of this study's own geometry and solves it "
            "steady at every step with g4fem: face x- held at 900 K, face x+ "
            "and the four sides open.")]
    study.schedule.update(t_end=150.0, dt=10.0, output_every=10.0)
    return "slab_too_hot_study.json", study, spec


def pellet_converged():
    """A spatial knob that means something (roadmap stage 7): the pellet of
    `meshfem_fem_study.json`, its mesh size refined as a converge ladder -
    1.8, 0.9 and 0.45 mm - with a goal on its largest temperature, which lies
    on the axis and is 900 + P / (4 pi k H) in closed form. Each level's size
    is the nodes of the mesh the run solved on. `tests/check_field_questions.py`
    runs it.

    Needs gmsh and scikit-fem; see ENGINE_INTEGRATIONS.md.
    """
    _name, study, spec = meshed_pellet_in_process()
    study.title = "The pellet's largest temperature, its mesh refined"
    study.study_type = "converge"
    study.goals = [g4study.Goal(ask="the largest temperature in the pellet, and where",
                                quantity="temperature", where=["Fuel"],
                                reduce="max")]
    study.vary = [g4study.Vary(target="engines.meshfem.params.mesh_size",
                               kind="list", values=[0.0018, 0.0009, 0.00045])]
    # Four cells along the radius for the profile beside the mesh field: at
    # 1.8 mm the connection's eight leave one with no element in it, which
    # the worker refuses rather than invent (measured; the goal reads the mesh
    # field, not the profile).
    for use in study.engine_uses:
        if use.engine == "meshfem":
            use.params["cells"] = 4
    return "meshfem_converge_study.json", study, spec


def natural_loop():
    """A loop that circulates because one leg is hot, from a model nobody here wrote the equations of (stage 7b, M3).

    The loop is a Modelica.Fluid model exported by OpenModelica as an FMI 2.0 Model Exchange FMU
    (natural_loop/NaturalLoop.mo, natural_loop/PROVENANCE.md): four pipes, the library's laminar friction, a liquid
    whose density falls linearly with temperature. Its 40 continuous states are the model's, stepped by the app's
    integrator. Its heater power is not a constant inside it: a heat load on the same body ramps it from 0 to 100 W
    over 500 s, and the loop's flow follows - on the steady stretch it is the circulation rate that buoyancy against
    the library's own friction law gives (tests/check_natural_loop.py)."""
    spec = spec_for("Loop", "box", {"half_x": 50, "half_y": 0.5, "half_z": 50}, water(), 293.15)
    study = g4study.Study("A loop that circulates because one leg is hot (FMI)")
    study.goals = [g4study.Goal(quantity="mass_flow", where=["Loop"])]
    study.domains = [
        g4study.Domain("heat_load", "profile", where=["Loop"],
                       params={"shape": "ramp", "value": 100.0, "baseline": 0.0, "start": 0.0,
                               "width": 500.0}),
        g4study.Domain("flow_network", "fmu", where=["Loop"],
                       params={"fmu": "examples/engines/natural_loop/natural_loop.fmu",
                               "heat_input": "Q_heat", "mass_flow_output": "m_flow",
                               "heat_in_output": "Q_in", "heat_out_output": "Q_out",
                               "stored_output": "U", "boundary_output": "H_ref"})]
    study.schedule.update(t_start=0.0, t_end=4000.0, dt=10.0, integrator="ros2")
    return "natural_loop_study.json", study, spec


def krusty():
    """KRUSTY's core with the platen closed, run once for its eigenvalue in the app's own geometry (stage 8, M2-14).

    The 49 bodies are stage 8's frozen h14 model (krusty/, byte for byte; krusty/PROVENANCE.md for its three papers
    and nineteen assumptions), built untuned from the open papers. Unlike the cases above, the geometry is not a
    reference model: the connection says `"geometry": "app"`, so OpenMC transports these bodies as the app places
    and cuts them. Each body is made of its connection entry's nuclides, summed by element, at the model's density;
    the eight vapour spaces hold nothing, which their entries say ({"void": true})."""
    import re
    import g4placement
    folder = HERE / "krusty"
    read = lambda name: json.loads((folder / name).read_text(encoding="utf-8"))  # noqa: E731
    # the volume list as written, read through the one reader of it (tests/test_placement.py)
    volumes, bodies = g4placement.described(read("krusty_volumes.json")), read("krusty_bodies.json")
    regions = read("krusty_regions.json")
    config = g4gen.default_config()
    config["volumes"] = [dict(v, material="G4_WATER", sensitive=True) for v in volumes]
    spec = g4regions.SystemSpec.from_config(config)
    for name, region in spec.regions.items():
        entry = regions[name]
        region.temperature = bodies[name]["temperature"]
        if entry.get("void"):
            region.mixture = None
            continue
        elements = {}
        for nuclide, fraction in (entry.get("nuclides") or entry["elements"]).items():
            symbol = re.match(r"[A-Z][a-z]?", nuclide).group(0)
            elements[symbol] = elements.get(symbol, 0.0) + fraction
        region.mixture = g4molecule.Mixture(
            [(g4molecule.lookup(symbol), x) for symbol, x in sorted(elements.items())],
            density=bodies[name]["density"])
    study = g4study.Study("KRUSTY cold critical, platen closed (OpenMC, the app's geometry)")
    study.goals = [g4study.Goal(quantity="k_eff", where=["Fuel"])]
    study.engine_uses = [g4study.EngineUse(
        "openmc", usage="precompute", produces=["k_eff"],
        params={"config": "examples/engines/krusty.json",
                "workdir": "tests/openmc_wsl"},
        why="One eigenvalue run on NASA and LANL's KRUSTY core with the platen "
            "closed, built untuned from the open papers (doi "
            "10.1080/00295450.2020.1725382, 10.1080/00295450.2020.1727287, "
            "10.1080/00295450.2020.1712950). Its nineteen assumptions are "
            "numbered in examples/engines/krusty/PROVENANCE.md.")]
    study.schedule.update(t_end=1, dt=1)
    return "krusty_study.json", study, spec


BUILDERS = (godiva, pincell, pincell_burn, decay, couette, coupled, gradient,
            pellet, fuel_rod, meshed_pellet, meshed_pellet_in_process,
            cad_bracket, cad_tube, cad_wall, cad_wall_placed, cad_tube_bank,
            slab_too_hot, pellet_converged, cht, natural_loop, krusty)


def volume_disagreement(study, region, volume_m3):
    """Whether the body and its connection describe the same lump of matter.

    A depletion normalises power over a volume it is told explicitly, because
    the app's body is not always the depleted zone. That freedom is also a way
    to be quietly wrong by a factor: if the two are meant to be the same
    volume, they had better agree.
    """
    for use in study.engine_uses:
        config = (use.params or {}).get("config")
        if not config:
            continue
        path = ROOT / config
        if not path.exists():
            return f"connection {config} is missing"
        declared = json.loads(path.read_text(encoding="utf-8"))
        stated = (declared.get("depletion") or {}).get("volume_cm3")
        if stated is None or region.name not in (declared.get("where") or []):
            continue
        ours = volume_m3 * 1e6
        if abs(ours - stated) / stated > 1e-3:
            return (f"{region.name} is {ours:.6g} cm3 but {Path(config).name} "
                    f"deplete over {stated:.6g} cm3")
    return ""


def main():
    written = []
    for builder in BUILDERS:
        filename, study, spec = builder()
        path = HERE / filename
        # Each body filled by a ready-made material carries its name and its
        # measured values (stage 7b, M0b, on the project owner's word: the re-make).
        study.save(path, spec)
        written.append(path)

    print(f"{len(written)} studies written to {HERE}\n")
    failed = []
    for path in written:
        opened = g4study.Study.load(path)
        plan = g4compile.compile_study(opened, opened.spec())
        if not plan.ready():
            failed.append((path.name, plan.problems))
            print(f"  FAIL  {path.name}: {'; '.join(plan.problems)}")
            continue
        # Compiling is wiring. Whether this machine can run it is a separate
        # question, and the answer belongs beside the study rather than
        # hidden inside it.
        # A shape parameter the geometry does not recognise survives
        # compilation - nothing has asked the body how big it is yet. Ask, so
        # a misnamed radius fails here rather than inside a solver run.
        spec = opened.spec()
        for name, region in spec.regions.items():
            volume, mass = region.volume_m3(), region.mass_kg()
            if not volume > 0 or not mass > 0:
                failed.append((path.name, [f"{name} has volume {volume} m3"]))
                print(f"  FAIL  {path.name}: {name} has no usable size")
                continue
            disagreement = volume_disagreement(opened, region, volume)
            if disagreement:
                failed.append((path.name, [disagreement]))
                print(f"  FAIL  {path.name}: {disagreement}")

        blocked = []
        for block in plan.engines.values():
            usable, why = block.adapter.available()
            if not usable:
                blocked.append(why)
        state = "compiles; runnable here" if not blocked else \
                "compiles; not runnable here: " + "; ".join(blocked)
        print(f"  ok    {path.name:26} {state}")

    if failed:
        raise SystemExit(f"\n{len(failed)} study did not compile")
    print("\nEvery study opens and compiles the way the app opens it.")


if __name__ == "__main__":
    main()
