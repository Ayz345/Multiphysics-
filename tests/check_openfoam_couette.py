"""Real OpenFOAM verification against an exact solution.

Needs a runtime with OpenFOAM in it; see ENGINE_INTEGRATIONS.md. Run it with
the interpreter the app uses:

    .venv-engines/Scripts/python.exe tests/check_openfoam_couette.py

The bundled cavity case is a connection example whose mean gauge pressure has
no value to compare against. This one does. Planar Couette flow - a gap between
a moving plate and a stationary one, cyclic along the flow so the solution is
one-dimensional - has the exact steady profile

    u(y) = U * y / h

so the flow through any cross-section is U h / 2 per unit depth, exactly,
independent of the mesh, and it stays exact when the lid speed changes because
the convective term vanishes identically for a profile with no variation along
the flow.

Since roadmap stage 4 the bridge reads that flow off the outlet itself: the
volume flux through each of the outlet patch's faces, as icoFoam wrote it, with
each face's centre and area - a field on the patch, whose sum is the flow. Five
checks:

  1. The flow is rho U h d / 2, to a tolerance the discretisation has to meet.
  2. The flux at each face is the linear profile at that face's height, so the
     field has its shape where it says it is, not only the right total.
  3. It is exactly linear in the lid speed.
  4. The number the bridge reports is the sum of the outlet's fluxes in the
     phi file the run kept, times the stated density - recomputed here from the
     retained artifacts with a parse of its own, so a units, patch or face
     error cannot hide.
  5. A case asked to reach a time it does not reach is refused, rather than
     reported from whatever partial result exists.

What this establishes is that the bridge renders the case, runs the solver,
reads the case's own mesh and the right patch of the right field, and applies
the stated unit conversion. It is one laminar one-dimensional flow: not a
turbulence model, not a mesh convergence study, and not evidence for any case
but this one.
"""
import json
import math
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import g4engine

CONFIG = ROOT / "examples/engines/couette.json"
WORKDIR = ROOT / "tests/openfoam_validation"
LID_SPEED = 1.0             # m/s, what the app drives the moving wall with
GAP = 0.01                  # m, from the blockMeshDict
DEPTH = 0.001               # m, the empty direction's thickness
DENSITY = 1000.0            # kg/m3, the assumption behind the kinematic solver


def bridge(**params):
    adapter = g4engine.make_adapter("cfd", "flow", dict(
        config=str(CONFIG), workdir=str(WORKDIR), **params))
    usable, why = adapter.available()
    if not usable:
        raise SystemExit(f"OpenFOAM is not reachable from here: {why}")
    adapter.prepare()
    return adapter


def run(adapter, lid_speed):
    body = g4engine.RegionSnapshot("Body", GAP * GAP * DEPTH,
                                   GAP * GAP * DEPTH * DENSITY, 1.0, 293.15)
    request = g4engine.Request(
        [("mass_flow", "Body")], [body],
        geometry={"volumes": [{"name": "Body"}]},
        inputs={"control_signal": {"Body": lid_speed}})
    answer = adapter.evaluate(request)
    assert not answer.errors, answer.errors
    folder = Path(answer.log[-1].split("artifacts:")[1].strip())
    return (answer.values[("mass_flow", "Body")],
            answer.mesh_fields[("mass_flow", "Body")], folder)


def outlet_fluxes(phi_file):
    """The outlet's face fluxes, read out of a phi file without the bridge."""
    text = phi_file.read_text(encoding="utf-8")
    block = text[text.index("boundaryField"):]
    block = block[re.search(r"\n\s*outlet\s*\{", block).end():]
    listed = re.search(r"nonuniform\s+List<scalar>\s*(\d+)\s*\(([^)]*)\)", block)
    values = [float(v) for v in listed.group(2).split()]
    assert len(values) == int(listed.group(1)), (len(values), listed.group(1))
    return values


def main():
    if not CONFIG.is_file():
        raise SystemExit(f"no connection at {CONFIG}")
    connection = json.loads(CONFIG.read_text(encoding="utf-8"))
    entry = connection["outputs"]["mass_flow"]["Body"]
    scale = float(entry["scale"])

    # -- 1: the exact solution ------------------------------------------------
    reported, field, folder = run(bridge(), LID_SPEED)
    exact = DENSITY * LID_SPEED * GAP * DEPTH / 2.0
    error = abs(reported / exact - 1)
    assert error < 1e-4, (reported, exact)
    print(f"PASS: {reported:.9g} kg/s through the outlet against the exact "
          f"rho U h d / 2 = {exact:.9g}; relative error {error:.3g}")

    # -- 2: the shape, face by face -------------------------------------------
    mesh = field.mesh
    assert (mesh.support, field.kind, len(field.values)) == ("face", "total", 40), field
    assert abs(math.fsum(mesh.measures) / (GAP * DEPTH) - 1) < 1e-12, mesh.measures
    worst = 0.0
    for (x, y, _z), flow, area in zip(mesh.points, field.values, mesh.measures):
        assert abs(x - 0.001) < 1e-12, x          # the outlet, in the body's frame
        velocity = flow / (DENSITY * area)
        expected = LID_SPEED * (y + GAP / 2) / GAP
        worst = max(worst, abs(velocity - expected) / LID_SPEED)
    assert worst < 1e-4, worst
    print(f"PASS: 40 faces of the outlet, {math.fsum(mesh.measures):.6g} m2 "
          f"between them; the velocity through each is U y / h at its own "
          f"height to {worst:.2g} of U")

    # -- 3: exactly linear in the lid speed -----------------------------------
    doubled, _field, _ = run(bridge(), 2 * LID_SPEED)
    ratio = doubled / reported
    assert abs(ratio - 2) < 1e-6, ratio
    print(f"PASS: twice the lid speed is twice the flow ({ratio:.9f}), which "
          f"is Couette flow having no convective term to be nonlinear about")

    # -- 4: recomputed from the artifacts the run kept ------------------------
    final = folder / "1"
    fluxes = outlet_fluxes(final / "phi")
    recomputed = math.fsum(fluxes) * scale
    assert abs(recomputed - reported) <= 1e-12 * abs(reported), (recomputed, reported)
    assert [v * scale for v in fluxes] == list(field.values)
    print(f"PASS: the reported flow is the sum of the {len(fluxes)} outlet fluxes "
          f"in {final.name}/phi times {scale:g}, recomputed here to "
          f"{recomputed:.9g}, and the field is those fluxes face by face")

    # -- 5: a run that stops early is refused ---------------------------------
    with tempfile.TemporaryDirectory() as scratch:
        case = Path(scratch, "couette")
        shutil.copytree(ROOT / "examples/engines/couette", case)
        control = case / "system/controlDict"
        text = control.read_text(encoding="utf-8")
        control.write_text(text.replace("endTime 1.0;", "endTime 0.1;"),
                           encoding="utf-8")
        short = dict(connection, case=str(case))
        path = Path(scratch, "couette.json")
        path.write_text(json.dumps(short), encoding="utf-8")
        adapter = g4engine.make_adapter("cfd", "flow", {
            "config": str(path), "workdir": str(WORKDIR)})
        adapter.prepare()
        body = g4engine.RegionSnapshot("Body", GAP * GAP * DEPTH, 1.0, 1.0, 293.15)
        answer = adapter.evaluate(g4engine.Request(
            [("mass_flow", "Body")], [body],
            geometry={"volumes": [{"name": "Body"}]},
            inputs={"control_signal": {"Body": LID_SPEED}}))
        complaint = " ".join(answer.errors)
        assert "before the configured final solver time" in complaint, complaint
    print(f"PASS: a case that stops at 0.1 s while the connection asks for "
          f"{connection['end_time']:g} s is refused, not reported from its "
          f"partial result")


if __name__ == "__main__":
    main()
