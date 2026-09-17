"""Two solvers, two meshes of one body, and the same watt on both.

Roadmap stage 3 is done when two solvers holding different meshes of one body
exchange heat and the integrated power balances to solver tolerance, checked
by the conservation ledger that already exists. This is that check.

    OpenMC     tallies heating over a cylindrical mesh through a 40 cm fuel pin:
               1,280 bins, each a real volume at a real place
    preCICE    carries the watts from those bins onto the other solver's mesh,
               by the mapping the study names
    CalculiX   solves conduction on gmsh tetrahedra of the same pin, taking
               the watts as loads on its own nodes

Three numbers have to be the same, and each comes from a different program:

  the watts OpenMC deposited in its bins                       (OpenMC)
  the watts that arrived on CalculiX's nodes                   (preCICE)
  the watts CalculiX conducted out through the held surface    (CalculiX)

The first two are compared by the transfer residual, the last two by the
solver's own heat balance, and both land in `Result.balances` - the ledger -
because the catalogue marks them as residuals. Neither is an identity of the
arithmetic here: a bin dropped by the mapping would open the first, and a
solve that did not converge, or a load on a held node counted wrongly, would
open the second.

And the path is checked, not only the numbers: the deck CalculiX actually ran
is read back, its loads summed and its mesh counted, because stage 2 once
matched to the last digit through a wire it never used.

Needs OpenMC through the runtime in examples/engines/pin_mesh.json, preCICE
through examples/engines/precice.json, gmsh, and CalculiX.

    .venv-engines/Scripts/python.exe tests/check_mesh_exchange.py
"""
import math
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4compile                                          # noqa: E402
import g4engine                                           # noqa: E402
import g4gen                                              # noqa: E402
import g4mapping                                          # noqa: E402
import g4molecule                                         # noqa: E402
import g4native                                           # noqa: E402
import g4regions                                          # noqa: E402
import g4study                                            # noqa: E402
from g4system import mesh_port_name                       # noqa: E402

HEIGHT_CM = 40.0
RADIUS_CM = 0.41
SURFACE = 900.0
# A folder of this run's own, so the deck read back below can only be the one
# this run's CalculiX solved - not another check's, written a moment later.
RUNS = ROOT / "tests" / "meshfem_runs" / f"exchange_{int(time.time())}"
MAP = "scaled-consistent:rbf"


def spec_for():
    config = g4gen.default_config()
    config["volumes"] = [{
        "name": "Fuel", "shape": "tube", "mother": "World", "unit": "cm",
        "params": {"rmax": RADIUS_CM, "half_z": HEIGHT_CM / 2},
        "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
        "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Fuel"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("UO2"), 1)], density=10.4)
    spec.regions["Fuel"].temperature = SURFACE
    return spec


def study():
    plan = g4study.Study("Heat from a Monte Carlo mesh into a finite-element mesh")
    # CalculiX answers a temperature at every node; the question is the pin's
    # hottest, and the goal says so.
    plan.goals = [g4study.Goal(quantity="temperature", where=["Fuel"],
                               reduce="max")]
    plan.engine_uses = [
        g4study.EngineUse(
            "openmc", usage="per_step", produces=["heat_source"],
            # One way: what is being checked is heat crossing between two
            # meshes, and a temperature feedback would cost a transport run
            # per sweep to prove nothing more about that.
            params={"config": "examples/engines/pin_mesh.json",
                    "workdir": "tests/openmc_wsl", "needs": []},
            why="Where the power is deposited, bin by bin."),
        g4study.EngineUse(
            "meshfem", usage="per_step",
            produces=["temperature", "energy_balance"],
            params={"config": "examples/engines/pin_meshfem.json",
                    "workdir": str(RUNS.relative_to(ROOT)).replace("\\", "/"),
                    "map": {"heat_source": MAP}},
            why="Conduction on tetrahedra of the same pin."),
    ]
    plan.schedule.update(t_end=1, dt=1)
    return plan


def the_deck():
    decks = list(RUNS.glob("*/job.inp"))
    if len(decks) != 1:
        raise SystemExit(f"expected exactly one CalculiX deck under {RUNS} from "
                         f"this run's one solve, found {len(decks)}")
    return decks[0]


def read_deck(deck):
    """The loads, the node count and whether a spread source was used."""
    text = deck.read_text(encoding="utf-8")
    loads, nodes, reading = [], 0, None
    for line in text.splitlines():
        if line.startswith("*"):
            reading = line.split(",")[0].strip().upper()
            continue
        if reading == "*CFLUX":
            loads.append(float(line.split(",")[2]))
        elif reading == "*NODE" and re.match(r"\s*\d+,", line):
            nodes += 1
    return loads, nodes, "*DFLUX" in text.upper()


def main():
    usable, why = g4mapping.available()
    if not usable:
        raise SystemExit(f"not runnable here: preCICE is not reachable: {why}")

    plan = g4compile.compile_study(study(), spec_for())
    assert plan.wired(), plan.problems
    if plan.unavailable:
        raise SystemExit("not runnable here: " + "; ".join(plan.unavailable))
    port = mesh_port_name("heat_source", "Fuel")
    thermal = next(b for b in plan.engines.values()
                   if b.input_spec(port) is not None)
    transport = next(b for b in plan.engines.values()
                     if b.output_spec(port) is not None)
    wire = plan.model.connection_into(thermal.name, port)
    assert wire is not None and wire.src == transport.name and wire.map == MAP, wire
    print(f"PASS: the compiler wired {transport.name}.{port} -> "
          f"{thermal.name}.{port} with map={wire.map!r}")

    result = plan.run()

    # -- what OpenMC deposited, on its own mesh ------------------------------
    source = transport.mesh_out.get("heat_source@Fuel")
    assert source is not None, "OpenMC answered without heat on a mesh"
    deposited = source.reduce()
    number = result.final(f"{transport.name}.heat_source@Fuel")
    assert abs(deposited - number) <= 1e-6 * number, (deposited, number)
    bins = len(source.values)
    print(f"PASS: OpenMC deposited {deposited:.9g} W in {bins} mesh bins "
          f"({source.mesh.name}); its cell tally says {number:.9g} W")
    assert bins == 1280, bins
    slices = [math.fsum(source.values[i] for i in range(bins)
                        if abs(source.mesh.points[i][2] - z) < 1e-9)
              for z in sorted({round(p[2], 12) for p in source.mesh.points})]
    middle = max(slices)
    ends = (slices[0] + slices[-1]) / 2
    assert middle > 1.5 * ends, (middle, ends)
    print(f"PASS: summed slice by slice it sags towards both ends - middle "
          f"{middle / ends:.2f} times the ends - so the bins are where they "
          f"say they are, not shuffled")

    # -- what arrived on CalculiX's mesh -------------------------------------
    solved_on = thermal._meshes.get("Fuel")
    assert solved_on is not None, "the thermal engine was never given a mesh"
    assert not solved_on.same(source.mesh)
    print(f"PASS: two meshes of one body - {len(source.mesh.points)} bin centres "
          f"against {len(solved_on.points)} nodes of {len(solved_on.cells)} "
          f"tetrahedra ({solved_on.name})")
    deck = the_deck()
    loads, nodes, spread = read_deck(deck)
    assert not spread, "the deck spread the heat evenly instead of placing it"
    assert nodes == len(solved_on.points), (nodes, len(solved_on.points))
    in_deck = math.fsum(loads)
    print(f"PASS: the deck CalculiX ran ({deck.parent.name}) places "
          f"{in_deck:.9g} W as loads on {len(loads)} of its {nodes} nodes, "
          f"and spreads nothing")
    assert abs(in_deck - deposited) <= 1e-12 * deposited, (in_deck, deposited)

    # -- the ledger ----------------------------------------------------------
    transfer = f"{thermal.name}.{port}.transfer_balance"
    solver = f"{thermal.name}.energy_balance@Fuel"
    print("\n      conservation residuals on the result:")
    for name in sorted(result.balances):
        print(f"        {name:52s} {result.balances[name]:.3e}")
    assert transfer in result.balances, sorted(result.balances)
    assert solver in result.balances, sorted(result.balances)
    assert result.balances[transfer] <= 1e-12, result.balances[transfer]
    assert result.balances[solver] <= 1e-6, result.balances[solver]
    print(f"PASS: OpenMC's watts arrived on CalculiX's nodes to "
          f"{result.balances[transfer]:.1e}, and CalculiX conducted them out "
          f"through the held surface to {result.balances[solver]:.1e} - the "
          f"ledger closes across both solvers and the mapping between them")
    said = next((line for line in thermal.log_lines if "W put in" in line), "")
    print(f"      {said.strip()}")
    # Which mapping carried it, and - because the scaling makes the carried
    # total exact - how far the interpolation's integral was off before it.
    for carried in (result.provenance.get("mapping") or {}).values():
        print(f"      mapped: {carried}")

    # -- the field that was solved ------------------------------------------
    solved = result.field_series(f"{thermal.name}.temperature.mesh@Fuel")[-1][1]
    assert solved.mesh.same(solved_on)
    hottest = max(range(len(solved.values)), key=solved.values.__getitem__)
    where = solved.mesh.points[hottest]
    radius = math.hypot(where[0], where[1])
    print(f"PASS: CalculiX's nodal temperature came back on its own mesh: "
          f"{min(solved.values):.1f} K to {max(solved.values):.1f} K, the peak "
          f"{radius * 1000:.2f} mm off the axis at z = {where[2] * 100:+.1f} cm")
    assert radius < 0.5 * RADIUS_CM / 100, radius
    assert abs(where[2]) < 0.25 * HEIGHT_CM / 100, where

    conservative_too(source, solved_on)
    print("\nOne study, two solvers, two meshes of one pin: the watt a Monte "
          "Carlo code\ndeposited is the watt a finite-element code carried "
          "out, and the ledger says so.")


def conservative_too(source, target):
    """The other constraint that keeps a sum, straight through the bridge.

    A study would name one mapping; this carries the same bins with the
    constraint that keeps the sum by construction rather than by scaling, and
    solves again, to show both close - and how differently they place the heat.
    """
    carried = g4mapping.map_field(source, target, "conservative:rbf",
                                  label="conservative check")
    adapter = g4engine.make_adapter(
        "meshfem", "conservative",
        {"config": str(ROOT / "examples/engines/pin_meshfem.json"),
         "workdir": str(RUNS)})
    adapter.prepare()
    spec = spec_for()
    region = spec.regions["Fuel"]
    request = g4engine.Request(
        wants=[("temperature", "Fuel"), ("energy_balance", "Fuel")],
        regions=[g4engine.RegionSnapshot.from_region(region)],
        geometry=spec.config_at(0.0),
        inputs={"heat_source": {"Fuel": source.reduce()},
                "temperature": {"Fuel": SURFACE}},
        mesh_fields={"heat_source": {"Fuel": carried}},
        meshes={"Fuel": target}, t0=0.0, t1=1.0)
    response = adapter.evaluate(request)
    problems = response.validate(request.wants)
    assert not problems, problems
    balance = response.values[("energy_balance", "Fuel")]
    assert abs(balance) <= 1e-6, balance
    lumpy = response.mesh_fields[("temperature", "Fuel")]
    print(f"PASS: carried conservatively instead ({carried.transfer['residual']:+.1e} "
          f"on the sum), CalculiX closes to {abs(balance):.1e}; peak "
          f"{max(lumpy.values):.1f} K, where the scaled-consistent carry "
          f"gave the smoother field above")
    g4mapping.close_all()


if __name__ == "__main__":
    main()
