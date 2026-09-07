"""Real OpenFOAM verification against an exact solution.

Needs a runtime with OpenFOAM in it; see ENGINE_INTEGRATIONS.md. Run it with
the interpreter the app uses:

    .venv-engines/Scripts/python.exe tests/check_openfoam_couette.py

The bundled cavity case is a connection example whose mean gauge pressure has
no value to compare against. This one does. Planar Couette flow - a gap between
a moving plate and a stationary one, cyclic along the flow so the solution is
one-dimensional - has the exact steady profile

    u(y) = U * y / h

and the volume average of a linear profile is its midpoint value. So the mean
velocity is **U/2 exactly**, independent of the mesh, and it stays exact when
the lid speed changes because the convective term vanishes identically for a
profile with no variation along the flow.

Four checks:

  1. The mean velocity is U/2, to a tolerance the discretisation has to meet.
  2. It is exactly linear in the lid speed.
  3. The value the bridge reports is the last row of the function object's own
     file, times the stated scale - recomputed here from the retained
     artifacts, so a units or column error cannot hide.
  4. A case asked to reach a time it does not reach is refused, rather than
     reported from whatever partial result exists.

What this establishes is that the bridge renders the case, runs the solver,
reads the right column of the right file and applies the stated unit
conversion. It is one laminar one-dimensional flow: not a turbulence model, not
a mesh convergence study, and not evidence for any case but this one.
"""
import json
import math
from pathlib import Path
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
    return answer.values[("mass_flow", "Body")], folder


def main():
    if not CONFIG.is_file():
        raise SystemExit(f"no connection at {CONFIG}")
    connection = json.loads(CONFIG.read_text(encoding="utf-8"))
    entry = connection["outputs"]["mass_flow"]["Body"]
    scale = float(entry["scale"])

    # -- 1: the exact solution ------------------------------------------------
    reported, folder = run(bridge(), LID_SPEED)
    mean_velocity = reported / scale
    exact = LID_SPEED / 2.0
    error = abs(mean_velocity / exact - 1)
    assert error < 1e-4, (mean_velocity, exact)
    print(f"PASS: mean velocity {mean_velocity:.9f} m/s against the exact U/2 = "
          f"{exact:.9f}; relative error {error:.3g}")
    print(f"      reported as {reported:.9g} kg/s, at the stated "
          f"{DENSITY:g} kg/m3")

    # -- 2: exactly linear in the lid speed -----------------------------------
    doubled, _ = run(bridge(), 2 * LID_SPEED)
    ratio = doubled / reported
    assert abs(ratio - 2) < 1e-6, ratio
    print(f"PASS: twice the lid speed is twice the flow ({ratio:.9f}), which "
          f"is Couette flow having no convective term to be nonlinear about")

    # -- 3: recomputed from the artifacts the run kept ------------------------
    sampled = folder / entry["file"]
    assert sampled.is_file(), f"no function-object output at {sampled}"
    rows = [line for line in sampled.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")]
    last = rows[-1].replace("(", " ").replace(")", " ").split()
    recomputed = float(last[int(entry["column"])]) * scale
    assert abs(recomputed - reported) < 1e-12, (recomputed, reported)
    assert abs(float(last[0]) - float(connection["end_time"])) < 1e-9, last[0]
    print(f"PASS: the reported value is the last row of "
          f"{Path(entry['file']).name} times {scale:g}, recomputed here to "
          f"{recomputed:.9g}; that row is at t = {float(last[0]):g} s")

    # -- 4: a run that stops early is refused ---------------------------------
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
