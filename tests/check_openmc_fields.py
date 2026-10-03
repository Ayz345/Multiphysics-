"""OpenMC's tallies on their own geometry, their uncertainty, and a temperature field onto its cells.

Roadmap stage 4, for the transport bridge. Three things it used to do on the way
out, undone, and each checked against the files OpenMC itself wrote:

  the geometry     a flux and a power density tallied over a cylindrical mesh
                   come back as a value at each bin's centre with the bin's
                   volume - not only heating. Their mean by volume is the body's
                   own number, a bin's value is recomputed here from the
                   statepoint, and the flux is highest where the bins say the
                   middle of the pin is
  the uncertainty  a profile's number used to carry its bins' variances summed,
                   as though one history did not score in several bins. It now
                   carries the deviation of the tally over the whole body where
                   the connection names one - recomputed here from the
                   statepoint - and the bins' deviations summed, an upper bound
                   and said to be one, where it does not
  the way back     a temperature solved on a finite-element mesh reaches
                   OpenMC's transport cells as each cell's mean by volume, with
                   OpenMC's own geometry deciding which part of the mesh is in
                   which cell. The temperatures in the model OpenMC ran are
                   recomputed here from the field that was sent - once handed
                   straight to the bridge, and once through a study whose loop
                   carries heat to CalculiX and temperature back

The transport settings are cut down from the connections' own, so this takes
minutes. What is checked is arithmetic on what OpenMC wrote, and that does not
need a converged tally.

Needs OpenMC (examples/engines/pin_mesh.json, axial.json, segmented.json),
gmsh and CalculiX.

    .venv-engines/Scripts/python.exe tests/check_openmc_fields.py
"""
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4compile                                          # noqa: E402
import g4engine                                           # noqa: E402
import g4gen                                              # noqa: E402
import g4molecule                                         # noqa: E402
import g4wire                                             # noqa: E402
import g4regions                                          # noqa: E402
import g4study                                            # noqa: E402
import g4volmesh                                          # noqa: E402
from g4meshfield import MeshField                         # noqa: E402

QUICK = {"batches": 20, "inactive": 5, "particles": 4000}
RADIUS_CM, HALF_CM, SLICES = 0.41, 20.0, 8
ELECTRONVOLT = 1.602176634e-19


def spec(temperature=900.0):
    config = g4gen.default_config()
    config["volumes"] = [{
        "name": "Fuel", "shape": "tube", "mother": "World", "unit": "cm",
        "params": {"rmin": 0.0, "rmax": RADIUS_CM, "half_z": HALF_CM},
        "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
        "material": "G4_WATER", "sensitive": True}]
    built = g4regions.SystemSpec.from_config(config)
    built.regions["Fuel"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("UO2"), 1)], density=10.4)
    built.regions["Fuel"].temperature = temperature
    return built


def connection(name):
    return json.loads((ROOT / "examples/engines" / name).read_text(encoding="utf-8"))


def adapter(name):
    made = g4engine.make_adapter("openmc", Path(name).stem, dict(
        config=str(ROOT / "examples/engines" / name),
        workdir=str(ROOT / "tests/openmc_wsl"), **QUICK))
    usable, why = made.available()
    if not usable:
        raise SystemExit(f"not runnable here: OpenMC is not reachable: {why}")
    made.prepare()
    return made


def artifacts(lines):
    return Path([line for line in lines if "artifacts:" in line][-1]
                .split("artifacts:")[1].strip())


def ask(made, wants, **extra):
    built = spec()
    request = g4engine.Request(
        wants=wants, regions=[g4engine.RegionSnapshot.from_region(built.regions["Fuel"])],
        geometry=built.config_at(0.0), t0=0.0, t1=1.0, **extra)
    answer = made.evaluate(request)
    problems = answer.validate(wants)
    if problems:
        raise SystemExit("OpenMC refused: " + "; ".join(problems))
    return answer, artifacts(answer.log)


def statepoint(folder):
    import openmc
    return openmc.StatePoint(next(folder.glob("statepoint.*.h5")))


def the_geometry():
    wants = [("heat_source", "Fuel"), ("neutron_flux", "Fuel"), ("power_density", "Fuel")]
    answer, folder = ask(adapter("pin_mesh.json"), wants)
    heat, flux, density = (answer.mesh_fields[w] for w in wants)
    assert heat.kind == "total" and flux.kind == density.kind == "local"
    assert flux.mesh.same(heat.mesh) and density.mesh.same(heat.mesh)
    print(f"PASS: heating, flux and power density came back on one mesh of "
          f"{len(flux.values)} bins ({flux.mesh.name}): heating as watts in "
          f"each bin, flux and power density as values there")
    for key, field in (wants[1], flux), (wants[2], density):
        number, mean = answer.values[key], field.reduce()
        assert abs(mean / number - 1) < 1e-9, (key, mean, number)
    assert abs(heat.reduce() / answer.values[wants[0]] - 1) < 1e-6
    worst = max(abs(d * m / h - 1) for d, h, m in
                zip(density.values, heat.values, heat.mesh.measures) if h > 0)
    assert worst < 1e-12, worst
    print(f"PASS: the flux's and the power density's means by volume are the "
          f"body's own numbers from the cell tallies, to 1e-9; each bin's power "
          f"density is its watts over its volume, to {worst:.1e}")
    strength = float(connection("pin_mesh.json")["source_rate"])
    with statepoint(folder) as sp:
        tally = sp.get_tally(id=4)
        mesh = tally.filters[0].mesh
        first = tuple(int(i) for i in next(iter(mesh.indices)))
        volume = float(mesh.volumes[first[0] - 1, first[1] - 1, first[2] - 1])
        score = float(tally.get_values(scores=["flux"], value="mean").flatten()[0])
    assert abs(score * strength / volume / flux.values[0] - 1) < 1e-12
    print(f"PASS: bin {first}'s flux recomputed from the statepoint: "
          f"{score * strength / volume:.6g} n/cm2/s against the field's "
          f"{flux.values[0]:.6g}")
    heights = sorted({round(p[2], 9) for p in flux.mesh.points})
    by_height = []
    for z in heights:
        chosen = [(v, m) for p, v, m in zip(flux.mesh.points, flux.values,
                                            flux.mesh.measures) if round(p[2], 9) == z]
        by_height.append(math.fsum(v * m for v, m in chosen) / math.fsum(m for _v, m in chosen))
    middle = max(by_height)
    assert by_height.index(middle) not in (0, len(by_height) - 1)
    assert middle > 1.3 * (by_height[0] + by_height[-1]) / 2
    print(f"PASS: slice by slice the flux is {middle / ((by_height[0] + by_height[-1]) / 2):.2f} "
          f"times higher in the middle than at the two vacuum ends, where the "
          f"bins' own centres put them")


def the_uncertainty():
    axial = connection("axial.json")
    answer, folder = ask(adapter("axial.json"), [("heat_source", "Fuel")])
    reported = answer.coefficients["monte_carlo_std_dev"]["heat_source"]["Fuel"]
    factor = float(axial["source_rate"]) * ELECTRONVOLT
    whole_id = axial["regions"]["Fuel"]["tallies"]["heat_source"]
    bins_id = axial["regions"]["Fuel"]["profiles"]["heat_source"]
    with statepoint(folder) as sp:
        whole = float(sp.get_tally(id=whole_id).get_values(
            scores=["heating-local"], value="std_dev").flatten()[0]) * factor
        bins = [float(s) * factor for s in sp.get_tally(id=bins_id).get_values(
            scores=["heating-local"], value="std_dev").flatten()]
    quadrature, bound = math.sqrt(math.fsum(s * s for s in bins)), math.fsum(bins)
    assert abs(reported / whole - 1) < 1e-12, (reported, whole)
    assert whole <= bound * (1 + 1e-12)
    print(f"PASS: the pin's heating carries tally {whole_id}'s own deviation, "
          f"{whole:.4g} W, recomputed from the statepoint; its {len(bins)} bins "
          f"summed in quadrature, as the bridge used to, say {quadrature:.4g} W "
          f"- the real deviation is {whole / quadrature:.2f} of that - and summed "
          f"outright {bound:.4g} W, the bound it can never exceed")
    segmented = connection("segmented.json")
    answer, folder = ask(adapter("segmented.json"), [("heat_source", "Fuel")],
                         inputs={"temperature": {"Fuel": 900.0}})
    reported = answer.coefficients["monte_carlo_std_dev"]["heat_source"]["Fuel"]
    factor = float(segmented["source_rate"]) * ELECTRONVOLT
    with statepoint(folder) as sp:
        bins = [float(s) * factor for s in sp.get_tally(
            id=segmented["regions"]["Fuel"]["profiles"]["heat_source"]).get_values(
                scores=["heating-local"], value="std_dev").flatten()]
    assert abs(reported / math.fsum(bins) - 1) < 1e-12, (reported, math.fsum(bins))
    assert any("upper bound" in line for line in answer.log), answer.log
    print(f"PASS: where no tally covers the whole body (segmented.json) it "
          f"carries the bins' deviations summed, {reported:.4g} W, and its log "
          f"says that is an upper bound")


def slab_means(field, origin_z=0.0):
    """Each slice's mean by volume, placing each cell by its centre - recomputed here."""
    sums = [[0.0, 0.0] for _ in range(SLICES)]
    mesh = field.mesh
    for index, cell in enumerate(mesh.cells):
        corners = [mesh.points[i] for i in cell]
        z = math.fsum(p[2] for p in corners) / len(corners) * 100.0 + origin_z
        slab = min(max(int((z + HALF_CM) // (2 * HALF_CM / SLICES)), 0), SLICES - 1)
        value = math.fsum(field.values[i] for i in cell) / len(cell)
        sums[slab][0] += value * mesh.measures[index]
        sums[slab][1] += mesh.measures[index]
    return [s / m for s, m in sums]


def temperatures_run(folder):
    root = ElementTree.parse(folder / "model.xml").getroot()
    return {int(cell.get("id")): float(cell.get("temperature").split()[0])
            for cell in root.iter("cell") if cell.get("temperature")}


def the_way_back():
    volume = next(v for v in spec().config_at(0.0)["volumes"] if v["name"] == "Fuel")
    body = g4volmesh.Body.from_volume(volume)
    body.mesh(size=0.003)
    mesh = body.to_mesh()
    field = MeshField(mesh, [900.0 + 1500.0 * p[2] for p in mesh.points], "local",
                      "point", body="Fuel")
    cells = connection("segmented.json")["regions"]["Fuel"]["cells"]
    _answer, folder = ask(adapter("segmented.json"), [("k_eff", None)],
                          inputs={"temperature": {"Fuel": field.reduce()}},
                          mesh_fields={"temperature": {"Fuel": field}})
    ran = temperatures_run(folder)
    expected = slab_means(field)
    worst = max(abs(ran[c] / t - 1) for c, t in zip(cells, expected))
    assert worst < 1e-9, (worst, [ran[c] for c in cells], expected)
    exact = [900.0 + 1500.0 * (-HALF_CM + (i + 0.5) * 2 * HALF_CM / SLICES) / 100.0
             for i in range(SLICES)]
    furthest = max(abs(ran[c] - t) for c, t in zip(cells, exact))
    assert furthest < 2.0, furthest
    print(f"PASS: a temperature on {len(mesh.cells)} tetrahedra reached OpenMC's "
          f"{len(cells)} cells as each cell's mean by volume: the model it ran "
          f"holds {', '.join(f'{ran[c]:.1f}' for c in cells)} K, the means "
          f"recomputed here to {worst:.1e}, within {furthest:.2f} K of the linear "
          f"field's exact slice means")


def through_the_app():
    # A chain rather than a loop. What is checked is the temperature's way into
    # the transport cells through a compiled study; heat crossing the other way
    # is check_mesh_exchange.py's, and a loop here would converge on Monte Carlo
    # noise at these cut-down settings rather than on anything it could show.
    def study(openmc_params):
        made = g4study.Study("A temperature field back onto OpenMC's cells")
        made.goals = [g4study.Goal(quantity="k_eff"),
                      g4study.Goal(quantity="temperature", where=["Fuel"], reduce="max")]
        made.open = [g4study.Open(quantity="heat_source", where="Fuel", answer=4000.0)]
        made.engine_uses = [
            g4study.EngineUse("openmc", usage="per_step", produces=["k_eff"],
                              params=dict(config="examples/engines/segmented.json",
                                          workdir="tests/openmc_wsl", **QUICK,
                                          **openmc_params)),
            g4study.EngineUse("meshfem", usage="per_step", produces=["temperature"],
                              params={"config": "examples/engines/pin_meshfem.json",
                                      "workdir": "tests/meshfem_runs",
                                      "mesh_size": 0.004})]
        made.schedule.update(t_end=1, dt=1)
        return made

    refused = g4compile.compile_study(study({"map": {"temperature": "consistent:rbf"}}), spec())
    assert any("nowhere to go" in p for p in refused.problems), refused.problems
    print("PASS: a map named for OpenMC's temperature is refused - it holds cells, "
          "not a mesh to carry values onto")
    plan = g4compile.compile_study(study({}), spec())
    assert plan.wired(), plan.problems
    if plan.unavailable:
        raise SystemExit("not runnable here: " + "; ".join(plan.unavailable))
    transport = next(b for b in plan.engines.values() if b.adapter.ID == "openmc")
    thermal = next(b for b in plan.engines.values() if b.adapter.ID == "meshfem")
    wire = plan.model.connection_into(transport.name, "temperature.mesh@Fuel")
    assert wire is not None and wire.src == thermal.name and wire.map is None, wire
    print(f"PASS: the compiler wired {thermal.name}.temperature.mesh@Fuel into "
          f"{transport.name} with no map")
    result = plan.run()
    folder = artifacts(transport.log_lines)
    sent = json.loads((folder / "request.json").read_text(encoding="utf-8"))
    # The arrays travel in their own file beside the JSON (stage 7, M3):
    # read back as the worker reads them, digest and all.
    sent["request"] = g4wire.hydrate(sent["request"], folder, "the request")
    field = MeshField.from_dict(sent["request"]["mesh_fields"]["temperature"]["Fuel"])
    solved = result.field_series(f"{thermal.name}.temperature.mesh@Fuel")[-1][1]
    assert field.digest() == solved.digest(), "OpenMC was sent another field"
    ran = temperatures_run(folder)
    cells = connection("segmented.json")["regions"]["Fuel"]["cells"]
    expected = slab_means(field)
    worst = max(abs(ran[c] / t - 1) for c, t in zip(cells, expected))
    assert worst < 1e-9, (worst, [ran[c] for c in cells], expected)
    assert any("averaged by volume over each of 8 transport cells" in line
               for line in transport.log_lines)
    print(f"PASS: the transport run after CalculiX held "
          f"{', '.join(f'{ran[c]:.0f}' for c in cells)} K, each the mean over its "
          f"slice of the very field CalculiX solved on {len(field.mesh.cells)} "
          f"tetrahedra, recomputed here to {worst:.1e}; k = "
          f"{result.final(transport.name + '.k_eff'):.5f}")


def main():
    the_geometry()
    the_uncertainty()
    the_way_back()
    through_the_app()
    print("\nTallies on their own bins, an uncertainty that knows what it is, and a "
          "temperature\nfield back onto the transport's cells, each read off what "
          "OpenMC wrote.")


if __name__ == "__main__":
    main()
