"""
Study 28, run the way the app runs it, and every path it claims checked.

    python tests/check_coupled_study.py

Roadmap stage 5c ships `studies/28_coupled_pin.json`: OpenMC's heating on a
mesh of its own, carried by preCICE onto a tetrahedral mesh of the same pin,
solved there by the app's finite-element backend, and the temperature carried
back onto OpenMC's eight axial transport cells - iterated until neither moves
by more than the Monte Carlo scatter lets it be seen to move.

A matching number proves nothing about a route that was never taken, so this
reads what each solver was actually handed, not only what came out:

  the app's own path   the file is opened, saved and reopened through the
                       System workspace's own code, compiled the way its Run
                       button compiles it and run through the call its run
                       dialog makes
  who fed whom         which block drove each of OpenMC's inputs, and that the
                       fuel's temperature has one writer
  heat, forward        OpenMC's watts in its bins are the watts on meshfem's
                       nodes, and the watts that left through the held face;
                       both balances are in `Result.balances`
  temperature, back    the field in OpenMC's last request is the field meshfem
                       last solved, and the cell temperatures in the model
                       OpenMC ran are that field's means by volume, recomputed
                       here - not the scalar beside it
  the loop closed      it took a sweep past the first feedback, stopped under
                       its tolerance, and the feedback it closed is larger than
                       the noise: k at the solved temperature against k at the
                       uniform one
  the numbers named    each goal is the number it names, recomputed from the
                       field
  one pin, two ways    the volume and length OpenMC's cells describe against
                       the mesh's
  the other backend    CalculiX on the same mesh and the same carried heat

Needs OpenMC through WSL (examples/engines/pin_loop.json), preCICE, gmsh and
scikit-fem; CalculiX only for the last part.
"""
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch
import xml.etree.ElementTree as ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import g4engine                                           # noqa: E402
import g4interview                                        # noqa: E402
import g4mapping                                          # noqa: E402
import g4native                                           # noqa: E402
import g4report                                           # noqa: E402
import g4study                                            # noqa: E402
import g4studytypes                                       # noqa: E402
import g4vtk                                              # noqa: E402

STUDY = ROOT / "studies" / "28_coupled_pin.json"
BODY = "Fuel"


class Recorder:
    """Every request each bridge was handed and what it answered, in order."""

    def __init__(self):
        self.calls = []

    def wrap(self, cls):
        original = cls.evaluate
        recorder = self

        def evaluate(adapter, request, ctx=None):
            began = time.time()
            response = original(adapter, request, ctx)
            recorder.calls.append(SimpleNamespace(
                engine=cls.ID, request=request, response=response,
                wall=time.time() - began))
            return response
        return patch.object(cls, "evaluate", evaluate)

    def of(self, engine):
        return [c for c in self.calls if c.engine == engine]


def through_the_app(path):
    """Open, save, reopen and run: the System workspace's own code, headless."""
    app = SimpleNamespace(fonts=None, config_data={}, _log_write=lambda *a: None)
    flow = g4interview.SystemFlow(app, SimpleNamespace(spec=None))
    flow._render = lambda: None
    flow.title_var = SimpleNamespace(value="", set=lambda v: None,
                                     get=lambda: flow.study.title)
    with patch.object(g4interview.filedialog, "askopenfilename",
                      return_value=str(path)):
        flow._open_study()
    assert flow.current == "review" and flow._resolved, flow.current
    saved = Path(tempfile.mkdtemp()) / "saved_28.json"
    with patch.object(g4interview.filedialog, "asksaveasfilename",
                      return_value=str(saved)), \
            patch.object(g4interview.messagebox, "showinfo"):
        flow._save_study()
    with patch.object(g4interview.filedialog, "askopenfilename",
                      return_value=str(saved)):
        flow._open_study()
    plan = flow.plan(rebuild=True)          # what the Run button compiles
    return flow, plan, saved


def artifacts(response):
    return Path([line for line in response.log if "artifacts:" in line][-1]
                .split("artifacts:")[1].strip())


def cell_temperatures(folder):
    root = ElementTree.parse(folder / "model.xml").getroot()
    return {int(cell.get("id")): float(cell.get("temperature").split()[0])
            for cell in root.iter("cell") if cell.get("temperature")}


def slab_means(field, cells, height_cm):
    """Each axial slice's mean by volume, each tetrahedron placed by its centre."""
    sums = [[0.0, 0.0] for _ in cells]
    mesh = field.mesh
    for index, cell in enumerate(mesh.cells):
        z = math.fsum(mesh.points[i][2] for i in cell) / len(cell) * 100.0
        slab = min(max(int((z + height_cm / 2) // (height_cm / len(cells))), 0),
                   len(cells) - 1)
        value = math.fsum(field.values[i] for i in cell) / len(cell)
        sums[slab][0] += value * mesh.measures[index]
        sums[slab][1] += mesh.measures[index]
    return [s / m for s, m in sums]


def fuel_geometry(model_xml, cells):
    """The fuel's radius and axial extent, as OpenMC's own surfaces state them."""
    root = ElementTree.parse(model_xml).getroot()
    surfaces = {int(s.get("id")): (s.get("type"), [float(v) for v in
                                                   s.get("coeffs").split()])
                for s in root.iter("surface")}
    radius, planes = None, set()
    for cell in root.iter("cell"):
        if int(cell.get("id")) not in cells:
            continue
        for token in cell.get("region").split():
            kind, coeffs = surfaces[abs(int(token))]
            if kind == "z-cylinder":
                radius = coeffs[2]
            elif kind == "z-plane":
                planes.add(coeffs[0])
    return radius, min(planes), max(planes)


def main():
    usable, why = g4mapping.available()
    if not usable:
        print(f"not runnable here: preCICE is not reachable: {why}")
        return 0
    said = json.loads(STUDY.read_text(encoding="utf-8"))
    tol = float(said["schedule"]["coupling_tol"])
    flow, plan, saved = through_the_app(STUDY)
    if plan.unavailable:
        print("not runnable here: " + "; ".join(plan.unavailable))
        return 0
    assert plan.ready(), plan.problems
    print(f"PASS: {STUDY.name} opened, saved as {saved.name}, reopened and "
          f"compiled by the System workspace's own code; it lands on "
          f"'{flow.current}' and its Run button would run it")

    # -- who feeds whom ------------------------------------------------------
    transport = next(b for b in plan.engines.values() if b.adapter.ID == "openmc")
    thermal = next(b for b in plan.engines.values() if b.adapter.ID == "meshfem")
    fed = {spec.name: plan.model.connection_into(transport.name, spec.name)
           for spec in transport.input_specs()}
    for port, wire in sorted(fed.items()):
        assert wire is not None and wire.src == thermal.name, (port, wire)
    heat_wire = plan.model.connection_into(thermal.name, "heat_source.mesh@Fuel")
    assert heat_wire.src == transport.name and heat_wire.map, heat_wire
    writers = sorted({c.src for c in plan.model.connections
                      if c.src_port.startswith("temperature")})
    assert writers == [thermal.name], writers
    print(f"PASS: every input OpenMC reads ({', '.join(sorted(fed))}) is driven "
          f"by {thermal.name}; the heat reaches it on a wire with "
          f"map={heat_wire.map!r}; and the fuel's temperature has one writer")

    # -- run it the way the run dialog does ----------------------------------
    recorder = Recorder()
    began = time.time()
    with recorder.wrap(g4native.OpenMCAdapter), \
            recorder.wrap(g4native.MeshedHeatAdapter):
        outcome = g4studytypes.run_study(flow.plan().study, flow.plan().spec,
                                         runtime=flow.plan().runtime_config,
                                         log=None, cancel=lambda: False)
    wall = time.time() - began
    best = outcome.best()
    assert best is not None, outcome.describe()
    result = best.result
    omc, fem = recorder.of("openmc"), recorder.of("meshfem")
    print(f"      ran in {wall:.0f} s: {len(omc)} transport runs "
          f"({sum(c.wall for c in omc) / len(omc):.0f} s each), {len(fem)} "
          f"finite-element solves; the study says: "
          + " ".join(outcome.describe())[:300])

    # -- the loop closed -----------------------------------------------------
    sweeps, residual = result.coupling_effort()
    assert sweeps >= 3 and len(omc) == sweeps, (sweeps, len(omc))
    assert residual < tol, (residual, tol)
    print(f"PASS: the loop took {sweeps} sweeps and stopped at a residual of "
          f"{residual:.3g}, under its tolerance {tol:g}: one feedback, then a "
          f"check that the next changed nothing the noise would not")
    first_T = omc[0].request.mesh_fields.get("temperature", {}).get(BODY)
    assert first_T is None or max(abs(v - 900.0) for v in first_T.values) < 1e-9
    k0 = omc[0].response.values[("k_eff", None)]
    k1 = omc[-1].response.values[("k_eff", None)]
    s0 = omc[0].response.coefficients["monte_carlo_std_dev"]["k_eff"]
    s1 = omc[-1].response.coefficients["monte_carlo_std_dev"]["k_eff"]
    moved = (k1 - k0) / math.hypot(s0, s1)
    print(f"      k at a uniform 900 K {k0:.5f} +- {s0:.5f}; at the solved "
          f"temperature {k1:.5f} +- {s1:.5f}: {(k1 - k0) * 1e5:+.0f} pcm, "
          f"{moved:+.1f} sigma")
    assert moved < -3.0, moved
    print("PASS: the temperature that came back moved the transport by more "
          "than its noise - the return leg is not closing on nothing")

    # -- heat, forward -------------------------------------------------------
    last_fem = fem[-1]
    carried = last_fem.request.mesh_fields["heat_source"][BODY]
    source = omc[-2].response.mesh_fields[("heat_source", BODY)]
    deposited = math.fsum(source.values)
    arrived = math.fsum(carried.values)
    assert len(source.values) == 1280 and len(carried.values) == len(
        last_fem.request.meshes[BODY].points)
    assert abs(arrived - deposited) <= 1e-12 * deposited, (arrived, deposited)
    transfer = f"{thermal.name}.heat_source.mesh@{BODY}.transfer_balance"
    balance = f"{thermal.name}.energy_balance@{BODY}"
    for name in (transfer, balance):
        assert name in result.balances, sorted(result.balances)
        assert result.balances[name] <= 1e-6, (name, result.balances[name])
    out_line = next(line for line in last_fem.response.log if "W put in" in line)
    print(f"PASS: OpenMC deposited {deposited:.6f} W in {len(source.values)} "
          f"bins; {arrived:.6f} W arrived on {len(carried.values)} nodes; "
          f"{out_line.split(':', 1)[1].strip()[:110]}")
    print(f"      Result.balances: transfer {result.balances[transfer]:.1e}, "
          f"energy {result.balances[balance]:.1e}")
    # Both of those are exact by construction here: a scaled-consistent carry
    # is rescaled to the source's integral, and g4fem's balance is its own
    # reaction rows summed. What measures the interpolation is the scale it
    # needed, and what a solver can fail is CalculiX's balance, below.
    scale = carried.transfer.get("scale")
    assert scale is not None and abs(scale - 1.0) < 0.02, scale
    print(f"PASS: the carry needed a scale of {scale:.5f} - preCICE's "
          f"interpolation left the integral {abs(scale - 1) * 100:.2f} % "
          f"{'low' if scale > 1 else 'high'} before it was corrected, inside the "
          f"2 % the two meshes of the pin differ by; the two balances above are "
          f"exact by construction, and the one a solver can fail is "
          f"CalculiX's, in the last part")

    # -- temperature, back ---------------------------------------------------
    solved = fem[-1].response.mesh_fields[("temperature", BODY)]
    sent = omc[-1].request.mesh_fields["temperature"][BODY]
    assert sent.mesh.same(solved.mesh) and list(sent.values) == list(solved.values)
    folder = artifacts(omc[-1].response)
    ran = cell_temperatures(folder)
    connection = json.loads((ROOT / "examples/engines/pin_loop.json")
                            .read_text(encoding="utf-8"))
    cells = connection["regions"][BODY]["cells"]
    expected = slab_means(sent, cells, 40.0)
    worst = max(abs(ran[c] / t - 1) for c, t in zip(cells, expected))
    assert worst < 1e-9, (worst, [ran[c] for c in cells], expected)
    scalar = omc[-1].request.inputs["temperature"][BODY]
    assert any(abs(ran[c] - scalar) > 1.0 for c in cells), scalar
    print(f"PASS: OpenMC's last run was handed the field meshfem solved, and "
          f"its cells held {', '.join(f'{ran[c]:.0f}' for c in cells)} K - each "
          f"that field's mean over its slice, recomputed here to {worst:.0e}, "
          f"not the {scalar:.1f} K scalar beside it")

    # -- the numbers named ---------------------------------------------------
    final = result.field_series(f"{thermal.name}.temperature.mesh@{BODY}")[-1][1]
    answers = [g4studytypes.goal_value(result, goal) for goal in flow.plan().study.goals]
    mean, hottest, axis = answers
    assert abs(mean - final.reduce()) <= 1e-9 * mean
    assert abs(hottest - max(final.values)) <= 1e-9 * hottest
    nearest = min(range(len(final.values)),
                  key=lambda i: sum(c * c for c in final.mesh.points[i]))
    rise = hottest - 900.0
    assert abs(axis - final.values[nearest]) < 0.01 * rise, (
        axis, final.values[nearest])
    k = result.final(f"{transport.name}.k_eff")
    assert abs(k - k1) <= 1e-12
    print(f"PASS: the goals are the numbers they name: mean by volume "
          f"{mean:.2f} K, hottest node {hottest:.2f} K, on the axis half way up "
          f"{axis:.2f} K (the node nearest that place reads "
          f"{final.values[nearest]:.2f} K); and k, recorded, {k:.5f}")

    # -- one pin, two descriptions -------------------------------------------
    radius, bottom, top = fuel_geometry(folder / "model.xml", cells)
    openmc_volume = math.pi * radius ** 2 * (top - bottom) * 1e-6
    mesh_volume = math.fsum(final.mesh.measures)
    zs = [p[2] * 100.0 for p in final.mesh.points]
    print(f"      OpenMC's cells: r = {radius} cm, z from {bottom} to {top} cm, "
          f"{openmc_volume * 1e6:.4f} cm3; the mesh: z from {min(zs):.4f} to "
          f"{max(zs):.4f} cm, {mesh_volume * 1e6:.4f} cm3 "
          f"({(mesh_volume / openmc_volume - 1) * 100:+.3f} %)")
    assert abs(min(zs) - bottom) < 1e-9 and abs(max(zs) - top) < 1e-9
    # The mesh's surface nodes lie on the cylinder, so its faceted body is
    # inscribed in OpenMC's: smaller, never larger, by a deficit that shrinks
    # with the square of the mesh size. Recorded, not tuned away - stage 6 is
    # where one body's two descriptions are kept in a checked relationship.
    deficit = 1 - mesh_volume / openmc_volume
    assert 0 < deficit < 0.03, deficit
    print(f"PASS: the two descriptions of the pin agree in length exactly; the "
          f"mesh is inscribed in OpenMC's cylinder and {deficit * 100:.2f} % "
          f"smaller by volume - the faceting of {len(final.mesh.points):,} "
          f"nodes, and a difference the two solvers do not reconcile")

    # -- what the restated indicator counts ----------------------------------
    sys.path.insert(0, str(ROOT / "tests"))
    import indicators
    row = indicators.count(str(STUDY))
    (_engine, _body, nodes, free), = row["meshes"]
    assert nodes == len(final.mesh.points), (nodes, len(final.mesh.points))
    print(f"PASS: the restated indicator counts {row['unknowns']:,} unknowns here - "
          f"{row['states']} model state and {free:,} free nodes of the "
          f"{nodes:,} the run actually solved on - with OpenMC's "
          f"{row['bins'][0][2]:,} tally bins beside the count, not in it")

    # -- where it can be looked at -------------------------------------------
    look = Path(tempfile.mkdtemp())
    report = g4report.write(str(look / "study_28.html"), result,
                            study=flow.plan().study)
    written = g4vtk.write_result(str(look / "vtk"), result)
    html = Path(report).read_text(encoding="utf-8")
    assert "temperature in Fuel" in html and "heat_source in Fuel" in html
    collections = [os.path.basename(w) for w in written if w.endswith(".pvd")]
    for quantity in ("temperature", "heat_source"):
        assert any(quantity in c and "mesh" in c for c in collections), collections
    print(f"PASS: the report draws the heating and the temperature it solved "
          f"({Path(report).stat().st_size // 1024} kB of HTML), and "
          f"{len(written)} files were written for ParaView and spreadsheets")

    goals = {"mean": mean, "hottest": hottest, "axis": axis, "k": k}
    another_seed(goals)
    other_backend(last_fem, solved, plan)
    return 0


def rerun(mutate):
    """The saved study, changed, run the way the app runs it."""
    study = g4study.Study.load(str(STUDY))
    mutate(study)
    outcome = g4studytypes.run_study(study, study.spec())
    best = outcome.best()
    assert best is not None, outcome.describe()
    return study, best.result


def another_seed(goals):
    """The same study with a different seed: the Monte Carlo spread of each goal."""
    def reseed(study):
        next(e for e in study.engine_uses if e.engine == "openmc").params["seed"] = 2718
    study, result = rerun(reseed)
    again = dict(zip(("mean", "hottest", "axis"),
                     [g4studytypes.goal_value(result, g) for g in study.goals]))
    again["k"] = next(v for n, v in ((n, result.final(n)) for n in result.data)
                      if n.endswith(".k_eff"))
    print("      the same study with seed 2718 instead of 1729:")
    for name in ("mean", "hottest", "axis", "k"):
        print(f"        {name:8s} {goals[name]:.5f}  then  {again[name]:.5f}  "
              f"({again[name] - goals[name]:+.5f})")
    sweeps, residual = result.coupling_effort()
    assert residual < 0.02 and sweeps >= 3, (sweeps, residual)
    print(f"PASS: with another seed the loop closed again, in {sweeps} sweeps, and "
          f"the goals moved by the amounts above - the Monte Carlo spread, "
          f"stated beside every number rather than hidden by a fixed seed")


def other_backend(last_fem, solved, plan):
    """CalculiX on the same mesh and heat, then the whole study through it."""
    thermal = next(b for b in plan.engines.values() if b.adapter.ID == "meshfem")
    options = dict(thermal.adapter.params)
    options["backend"] = "calculix"
    adapter = g4engine.make_adapter("meshfem", "calculix_check", options)
    usable, why = adapter.available()
    if not usable:
        print("\n      CalculiX is not here, so the backends were not "
              f"compared: {why}")
        return
    adapter.prepare()
    response = adapter.evaluate(last_fem.request)
    problems = response.validate(last_fem.request.wants)
    assert not problems, problems
    theirs = response.mesh_fields[("temperature", BODY)]
    assert theirs.mesh.same(solved.mesh)
    gap = max(abs(a - b) for a, b in zip(solved.values, theirs.values))
    assert gap < 1e-3, gap
    print(f"PASS: CalculiX, handed the very request g4fem was last handed - the "
          f"same {len(theirs.values)} nodes and the same carried watts - agrees "
          f"at every node to {gap:.1e} K")

    def calculix(study):
        next(e for e in study.engine_uses
             if e.engine == "meshfem").params["backend"] = "calculix"
    _study, result = rerun(calculix)
    sweeps, residual = result.coupling_effort()
    balances = {n: v for n, v in result.balances.items() if "energy_balance" in n}
    assert residual < 0.02 and balances and max(balances.values()) <= 1e-6, (
        sweeps, residual, balances)
    print(f"PASS: the whole saved study run with CalculiX behind meshfem closes "
          f"its loop in {sweeps} sweeps (residual {residual:.3g}) with CalculiX's "
          f"own balance at {max(balances.values()):.1e} - its residual is "
          f"recorded, not iterated, so it no longer decides the loop")


if __name__ == "__main__":
    sys.exit(main())
