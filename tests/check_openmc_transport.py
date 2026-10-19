"""Real OpenMC transport verification, through a Linux runtime.

OpenMC has no Windows build, so this needs `runtime: "wsl"` (or `"docker"`) and
a distribution with OpenMC and nuclear data in it. See ENGINE_INTEGRATIONS.md
for how this machine's was set up. Run it with the interpreter that has the
OpenMC *Python* API, which is used here only to read back what the run wrote:

    .venv-engines/Scripts/python.exe tests/check_openmc_transport.py

Five checks. Two of them are physical bounds rather than comparisons against
this app's own arithmetic, which is the point - a normalization error survives
any amount of self-consistency:

  1. Nothing is distorted. The reported flux and heat are recomputed from the
     statepoint the run left behind, independently of the worker.
  2. Deposited power cannot exceed injected power. The source is 1 MeV
     neutrons at a stated rate; whatever is absorbed is a fraction of that,
     and the rest leaks through a vacuum boundary.
  3. The flux is at least the uncollided flux. A neutron born at the centre of
     a sphere of radius R lays down (1 - exp(-S*R))/S of track length before
     its first collision, and scattering only adds. S is computed from the
     same data library the run read, so this is a first-principles bound
     rather than a remembered cross section.
  4. Normalization is linear in the source rate, exactly.
  5. Statistics converge as the square root of the histories.

Then the whole thing again through the app's own path.

None of this makes the water sphere a benchmark. It establishes that the
bridge drives OpenMC, reads its tallies, and normalizes them into the units
the catalogue declares.
"""
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import g4compile
import g4engine
import g4gen
import g4molecule
import g4native
import g4regions
import g4study

CONFIG = ROOT / "examples/engines/openmc_wsl.json"
WORKDIR = ROOT / "tests/openmc_wsl"
EV_PER_JOULE = 1.602176634e-19
AVOGADRO = 6.02214076e23
WATER_MOLAR_MASS = 18.010565     # g/mol, H2-16O exactly as this model is made
SOURCE_MEV = 1.0                 # the reference model's discrete source energy
RADIUS_CM = 1.0                  # and its sphere
DENSITY = 1.0                    # g/cm3, what the body is described with here
VOLUME_M3 = 4.0 / 3.0 * math.pi * (RADIUS_CM / 100.0) ** 3


def from_windows(linux_path, distribution):
    """
    A path inside a WSL distribution, as Windows can open it.

    The inverse of `g4native.wsl_path`, and needed only here: the nuclear data
    lives on the Linux side because that is where it is used, and this check
    has to read the same library to work out what the answer should be.
    """
    return Path(f"//wsl.localhost/{distribution}") / str(linux_path).lstrip("/")


def bridge(**params):
    adapter = g4engine.make_adapter("openmc", "transport", dict(
        config=str(CONFIG), workdir=str(WORKDIR), **params))
    usable, why = adapter.available()
    if not usable:
        raise SystemExit(f"OpenMC is not reachable from here: {why}")
    adapter.prepare()
    return adapter


def run(adapter, wants=("neutron_flux", "heat_source")):
    body = g4engine.RegionSnapshot("Body", VOLUME_M3, VOLUME_M3 * DENSITY * 1000.0,
                                   DENSITY, 293.6)
    request = g4engine.Request([(q, "Body") for q in wants], [body],
                               geometry={"volumes": [{"name": "Body"}]})
    answer = adapter.evaluate(request)
    assert not answer.errors, answer.errors
    return answer, Path(answer.log[-1].split("artifacts:")[1].strip())


def library_file(library, nuclide, distribution):
    """
    The file holding `nuclide`'s neutron data, where the library's own
    cross_sections.xml says it is - as OpenMC resolves it: an absolute path as
    written (inside the distribution), a relative one against the xml's
    <directory> if it states one, else against the xml's own folder. Not a
    file-name pattern beside the xml: an extended library names files
    elsewhere by absolute path (stage 8, Gate's ruling 4 (d)(i), M2-5).
    """
    import xml.etree.ElementTree as ET
    root = ET.parse(str(library)).getroot()
    stated = root.findtext("directory")
    for entry in root.iter("library"):
        if entry.get("type") != "neutron" or nuclide not in (entry.get("materials") or "").split():
            continue
        path = entry.get("path")
        if path.startswith("/"):
            return from_windows(path, distribution)
        if stated:
            base = (from_windows(stated, distribution) if stated.startswith("/")
                    else Path(library).parent / stated)
            return base / path
        return Path(library).parent / path
    raise LookupError(f"{library} names no neutron data for {nuclide}")


def macroscopic_total(library, energy_ev, distribution):
    """Sigma_t of this water at one energy, from the library the run read."""
    import openmc.data
    import shutil
    import tempfile
    molecules = DENSITY / WATER_MOLAR_MASS * AVOGADRO       # H2O per cm3
    total = 0.0
    with tempfile.TemporaryDirectory() as scratch:
        for nuclide, per_molecule in (("H1", 2.0), ("O16", 1.0)):
            source = library_file(library, nuclide, distribution)
            assert source.is_file(), f"{library} names {source} for {nuclide}, and it is not there"
            # HDF5 takes a lock, and a WSL share cannot give it one. The file
            # is read from a local copy rather than in place; it is the same
            # library the solver read either way.
            local = Path(scratch, source.name)
            shutil.copyfile(source, local)
            data = openmc.data.IncidentNeutron.from_hdf5(str(local))
            temperature = sorted(data.temperatures)[0]
            barns = float(data[1].xs[temperature](energy_ev))  # MT=1 is the total
            total += per_molecule * molecules * barns * 1e-24
    return total


def main():
    if not CONFIG.is_file():
        raise SystemExit(f"no connection at {CONFIG}")
    connection = json.loads(CONFIG.read_text(encoding="utf-8"))
    source_rate = float(connection["source_rate"])

    answer, folder = run(bridge())
    flux = answer.values[("neutron_flux", "Body")]
    heat = answer.values[("heat_source", "Body")]

    # -- 1: recompute both from the statepoint, without the worker ------------
    import openmc
    point = next(folder.glob("statepoint.*.h5"))
    with openmc.StatePoint(str(point)) as state:
        track_length = float(state.get_tally(id=1).get_values(
            scores=["flux"], value="mean").flatten()[0])
        deposited_ev = float(state.get_tally(id=2).get_values(
            scores=["heating-local"], value="mean").flatten()[0])
    expected_flux = track_length * source_rate / (VOLUME_M3 * 1e6)
    expected_heat = deposited_ev * source_rate * EV_PER_JOULE
    assert abs(flux / expected_flux - 1) < 1e-12, (flux, expected_flux)
    assert abs(heat / expected_heat - 1) < 1e-12, (heat, expected_heat)
    print(f"PASS: flux and heat recomputed from {point.name} match the bridge "
          f"exactly ({flux:.6g} n/cm2/s, {heat:.6g} W)")

    # -- 2: deposited power cannot exceed injected power ----------------------
    injected = source_rate * SOURCE_MEV * 1e6 * EV_PER_JOULE
    assert 0 < heat < injected, (heat, injected)
    print(f"PASS: {heat:.4g} W deposited of {injected:.4g} W injected "
          f"({100 * heat / injected:.1f}% absorbed; the rest leaks through the "
          f"vacuum boundary)")

    # -- 3: at least the uncollided flux --------------------------------------
    library = from_windows(connection["cross_sections"], connection["distribution"])
    assert library.is_file(), f"cannot read the run's data library at {library}"
    sigma = macroscopic_total(library, SOURCE_MEV * 1e6, connection["distribution"])
    uncollided = (1 - math.exp(-sigma * RADIUS_CM)) / sigma   # cm per source neutron
    floor = uncollided * source_rate / (VOLUME_M3 * 1e6)
    assert flux > floor, (flux, floor)
    print(f"PASS: Sigma_t = {sigma:.5g} /cm at 1 MeV puts the uncollided flux at "
          f"{floor:.6g} n/cm2/s; transport gives {flux:.6g}, "
          f"{flux / floor:.3f}x it, which is the scattered contribution")

    # -- 4: linear in the source rate -----------------------------------------
    # A fresh adapter, because a connection override belongs to the adapter it
    # was built with; reaching into a live one would not reach `options()`.
    scaled, _ = run(bridge(source_rate=10 * source_rate))
    ratio = scaled.values[("neutron_flux", "Body")] / flux
    assert abs(ratio - 10) < 1e-9, ratio
    print(f"PASS: ten times the source rate is exactly ten times the flux "
          f"({ratio:.12g})")

    # -- 5: statistics converge -----------------------------------------------
    coarse, _ = run(bridge(particles=500, seed=7))
    fine, _ = run(bridge(particles=8000, seed=7))
    spread = coarse.coefficients["monte_carlo_std_dev"]["neutron_flux"]["Body"]
    tighter = fine.coefficients["monte_carlo_std_dev"]["neutron_flux"]["Body"]
    improvement = spread / tighter
    assert 2.5 < improvement < 5.5, improvement
    print(f"PASS: sixteen times the histories cut the standard deviation "
          f"{improvement:.2f}x, against the 4x root-N predicts")

    # -- the app's own path ---------------------------------------------------
    config = g4gen.default_config()
    config["volumes"] = [{"name": "Body", "shape": "sphere", "unit": "cm",
                          "params": {"rmin": 0.0, "rmax": RADIUS_CM},
                          "material": "G4_WATER", "mother": "World",
                          "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm"}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Body"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Water"), 1)], density=DENSITY)
    spec.regions["Body"].temperature = 293.6
    study = g4study.Study("OpenMC water sphere transport verification")
    study.engine_uses = [g4study.EngineUse(
        "openmc", produces=["neutron_flux", "heat_source"],
        params={"config": "examples/engines/openmc_wsl.json",
                "workdir": "tests/openmc_wsl"})]
    study.goals = [g4study.Goal(quantity="neutron_flux", where=["Body"])]
    study.schedule.update(t_end=1, dt=1)
    path = ROOT / "examples/engines/openmc_study.json"
    study.save(path, spec)
    opened = g4study.Study.load(path)
    plan = g4compile.compile_study(opened, opened.spec())
    assert plan.ready(), plan.problems
    result = plan.run()
    block = next(iter(plan.engines.values()))
    through_app = result.final(block.name + ".neutron_flux@Body")
    assert through_app > floor, through_app
    print(f"PASS: saved study reopened, compiled, wired and ran a real transport "
          f"through the app path; flux {through_app:.6g} n/cm2/s")


if __name__ == "__main__":
    main()
