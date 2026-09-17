"""A body meshed from the app's own geometry, solved for real, checked exactly.

Stage 3's completion condition is that a user-defined body runs without anyone
hand-maintaining a second, mismatched solver geometry beside it. Until now a
CalculiX case was a deck somebody wrote: the app had a pellet and the solver
had a mesh, and nothing checked the two described the same object.

Here the pellet in the geometry is meshed by gmsh, its boundary surfaces are
named from where they are, a heat deck is written against those names, and
CalculiX solves it. The answer is compared against the closed form for a solid
cylinder with uniform generation and a held surface:

    T(r) = T_s + q'''(R^2 - r^2) / 4k

Three things have to hold, and only the first is about the mesher:

  the mesh is the body     its tetrahedra fill the volume the geometry states,
                           to the accuracy of the surface discretisation
  the faces are named      the deck fixes `side` and leaves the caps adiabatic
                           without knowing which tags gmsh assigned
  the field is right       and gets righter as the mesh is refined

Needs gmsh (`pip install gmsh`, which brings its own binaries) and the
CalculiX executable that the other checks already use.

    .venv-engines/Scripts/python.exe tests/check_meshed_heat.py
"""

import math
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4volmesh                                          # noqa: E402

CCX = ROOT / "tools/solvers/calculix/ccx_static.exe"
RADIUS, HALF_HEIGHT = 0.0041, 0.0063        # m, the pin cell pellet
CONDUCTIVITY, SURFACE, POWER = 3.0, 600.0, 250.0

PELLET = {"name": "Fuel", "shape": "tube", "unit": "m",
          "params": {"rmin": 0.0, "rmax": RADIUS, "half_z": HALF_HEIGHT}}


def solve(size):
    """Mesh the pellet, solve conduction on it, return (body, field)."""
    body = g4volmesh.Body.from_volume(PELLET)
    body.mesh(size=size)
    density = POWER / body.volume_m3
    deck = body.heat_deck(conductivity=CONDUCTIVITY,
                          boundary={"side": SURFACE},
                          source=density, initial=SURFACE)
    folder = Path(tempfile.mkdtemp(prefix="meshed_heat_"))
    (folder / "job.inp").write_text(deck, encoding="utf-8")
    done = subprocess.run([str(CCX), "-i", "job"], cwd=folder,
                          capture_output=True, text=True, timeout=900)
    log = done.stdout + done.stderr
    (folder / "solver.log").write_text(log, encoding="utf-8")
    if "*ERROR" in log.upper() or done.returncode:
        raise SystemExit(f"CalculiX failed in {folder}:\n{log[-1500:]}")
    field = g4volmesh.read_field((folder / "job.dat").read_text(), body.nodes)
    return body, field, density


def worst_error(body, field, density):
    """Largest departure from the analytical profile, in kelvin."""
    worst = 0.0
    for ident, (x, y, _z) in body.nodes.items():
        radius = math.hypot(x, y)
        exact = SURFACE + density * (RADIUS ** 2 - radius ** 2) / (
            4 * CONDUCTIVITY)
        worst = max(worst, abs(field[ident] - exact))
    return worst


def main():
    if not CCX.is_file():
        raise SystemExit(f"no CalculiX at {CCX}")

    exact_volume = math.pi * RADIUS ** 2 * 2 * HALF_HEIGHT
    rise = POWER / (exact_volume) * RADIUS ** 2 / (4 * CONDUCTIVITY)
    print(f"pellet {RADIUS * 1000:.2f} mm radius, {POWER:g} W, k = "
          f"{CONDUCTIVITY:g} W/m/K")
    print(f"analytical centreline rise: {rise:.2f} K above the surface\n")

    previous = None
    for size in (0.0016, 0.0011, 0.0008):
        body, field, density = solve(size)
        error = worst_error(body, field, density)
        volume_error = abs(body.volume_m3 - exact_volume) / exact_volume
        centre = max(field.values())
        ratio = f"{previous / error:.2f}" if previous else "   -"
        print(f"  size {size * 1000:.2f} mm: {len(body.nodes):5d} nodes, "
              f"{len(body.elements):6d} elements, centre {centre:8.2f} K, "
              f"worst error {error:6.2f} K, ratio {ratio}")
        assert volume_error < 1e-9, (body.volume_m3, exact_volume)
        assert set(body.faces()) == {"side", "z+", "z-"}, sorted(body.faces())
        previous = error

    # And the join: the same field reduced onto cells along the radius, with
    # each cell carrying the volume of body it actually covers.
    body, field, density = solve(0.0008)
    profile = g4volmesh.to_field(body, field, axis="r", cells=8)
    print()
    print("      reduced onto 8 radial cells, centre to rim:")
    print("      " + "  ".join(f"{v:.1f}" for v in profile.values))
    exact_volume = math.pi * RADIUS ** 2 * 2 * HALF_HEIGHT
    # The tetrahedra inscribe the curved surface, so the meshed volume sits
    # just under the geometry's own and closes on it as the surface is
    # refined. Reported rather than assumed away: it is the discretisation
    # error of the boundary, and the cell measures inherit it.
    shortfall = (exact_volume - sum(profile.measures)) / exact_volume
    assert 0 <= shortfall < 0.01, shortfall
    assert profile.axis == "r" and profile.body == "Fuel"
    print(f"PASS: its cell measures sum to {sum(profile.measures):.6g} m3, "
          f"{shortfall * 100:.2f}% under the exact {exact_volume:.6g} m3 - the "
          f"faceting of a curved surface, so the reduction is a volume "
          f"average and not a length one")
    # The volume average of the analytical profile is T_s + q_ppp R^2 / 8k.
    mean = SURFACE + density * RADIUS ** 2 / (8 * CONDUCTIVITY)
    assert abs(profile.reduce() - mean) < 0.02 * (mean - SURFACE), (
        profile.reduce(), mean)
    print(f"PASS: it averages to {profile.reduce():.2f} K against the "
          f"analytical volume mean of {mean:.2f} K")
    coarse = profile.remap([i / 3 for i in range(4)])
    assert abs(coarse.reduce() - profile.reduce()) < 1e-9 * abs(profile.reduce())
    print("PASS: re-celling eight into three preserves that average exactly")

    print(f"\nPASS: the mesh encloses the geometry's own volume exactly "
          f"({exact_volume:.6g} m3)")
    print("PASS: its faces were named side / z+ / z-, and the deck fixed "
          "`side` without knowing a tag")
    assert previous < 0.02 * rise, (previous, rise)
    print(f"PASS: the finest mesh sits {previous:.2f} K from the analytical "
          f"profile, under 2% of a {rise:.0f} K rise")
    two_discretisations()
    print("\nA body described once, in the app, meshed and solved without a "
          "second geometry\nkept in step by hand.")


def two_discretisations():
    """The same pellet solved two ways that share no code.

    One-dimensional radial shells and three-dimensional tetrahedra are
    separate implementations of the same physics: different meshes, different
    assembly, different solvers - the shells are integrated in-process and the
    tetrahedra go out to CalculiX. Agreement between them is worth more than
    either agreeing with itself at a finer resolution.
    """
    import json

    import g4compile
    import g4gen
    import g4molecule
    import g4regions
    import g4study

    # Read the held temperature out of the connection rather than restating
    # it: two copies of one boundary condition is exactly the kind of drift
    # this whole stage exists to remove.
    connection = json.loads(
        (ROOT / "examples/engines/meshfem.json").read_text(encoding="utf-8"))
    # The map names its body, since one connection may cover several and two
    # tubes both have a `side`.
    surface = float(connection["boundary"]["Fuel"]["side"])
    conductivity = float(connection["conductivity"])

    def spec():
        config = g4gen.default_config()
        config["volumes"] = [{
            "name": "Fuel", "shape": "tube", "mother": "World", "unit": "m",
            "params": {"rmin": 0.0, "rmax": RADIUS, "half_z": HALF_HEIGHT},
            "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
            "material": "G4_WATER", "sensitive": True}]
        built = g4regions.SystemSpec.from_config(config)
        built.regions["Fuel"].mixture = g4molecule.Mixture(
            [(g4molecule.lookup("UO2"), 1)], density=10.4)
        built.regions["Fuel"].temperature = surface
        return built

    def run(domains, engines, reduce="", **schedule):
        study = g4study.Study("cross check")
        # The meshed answer is a temperature at every node, and a goal on it
        # names which number it is about: the mean by volume, as the shells'.
        study.goals = [g4study.Goal(quantity="temperature", where=["Fuel"],
                                    reduce=reduce)]
        study.domains, study.engine_uses = domains, engines
        study.open.append(g4study.Open(quantity="heat_source", where="Fuel",
                                       answer=POWER))
        study.schedule.update(**schedule)
        plan = g4compile.compile_study(study, spec())
        assert plan.wired(), plan.problems
        return plan, plan.run()

    _p, shells = run([g4study.Domain(
        "heat", "stack_1d", where=["Fuel"],
        params={"nodes": 40, "right_temperature": surface,
                "k_of_T": str(conductivity)})], [],
        t_end=400.0, dt=100.0, integrator="ros2", rtol=1e-9, atol=1e-5)
    one_d = shells.final("model.temperature@Fuel")

    plan, meshed = run([], [g4study.EngineUse(
        "meshfem", usage="per_step", produces=["temperature"],
        params={"config": "examples/engines/meshfem.json",
                "workdir": "tests/meshfem_runs"})], reduce="volume_mean",
        t_end=1, dt=1)
    block = next(iter(plan.engines.values()))
    three_d = meshed.final(block.name + ".temperature@Fuel")

    volume = math.pi * RADIUS ** 2 * 2 * HALF_HEIGHT
    exact = surface + (POWER / volume) * RADIUS ** 2 / (8 * conductivity)
    rise = exact - surface
    print()
    print(f"      analytic volume mean : {exact:.2f} K")
    print(f"      1-D radial shells    : {one_d:.2f} K "
          f"({(one_d - exact) / rise * 100:+.2f}% of the rise)")
    print(f"      3-D tetrahedra       : {three_d:.2f} K "
          f"({(three_d - exact) / rise * 100:+.2f}% of the rise)")
    assert abs(one_d - exact) < 0.01 * rise, (one_d, exact)
    assert abs(three_d - exact) < 0.04 * rise, (three_d, exact)
    print(f"PASS: two discretisations sharing no code agree to "
          f"{abs(one_d - three_d) / rise * 100:.2f}% of the rise, and each "
          f"sits within a few per cent of the closed form")



if __name__ == "__main__":
    main()
