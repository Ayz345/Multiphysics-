"""
A saved study, meshed in three dimensions and solved by the app's own backend.

Roadmap stage 5 adopted `g4fem`, and the review of that stage
(`problems_stage5.md`, item 3) asked for the route a study takes into it to be
proved before stage 6's geometry work begins, on a primitive body: a saved
file, opened the way the app opens one, with named faces, a field at every
node, the number a goal names, and a heat balance.

    examples/engines/meshfem_fem_study.json

is that file. Its connection says `"backend": "g4fem"`, so `meshfem` - the one
bridge with no case to supply - meshes the pellet out of the study's own
geometry with gmsh and solves conduction on those tetrahedra in process,
needing no solver installed. `meshfem_study.json` is the same body through the
same bridge with CalculiX behind it, and where CalculiX is here the two are
compared: the same mesh, solved twice.

What is checked:

  the route           the file opens, compiles and runs through the app path;
                      the answer arrives as a mesh field on the mesh that was
                      solved, with the body's own faces named on it
  the numbers named   the study names two numbers of that one field, the
                      hottest node and the mean over the body's volume, and
                      each goal is the number it named, recomputed here
  the physics         against the closed form for a solid cylinder with
                      uniform generation held at its rim, T(r) = T_s +
                      q'''(R^2 - r^2)/4k, which nobody here chose
  the balance         what went in against what crossed the held faces, in
                      `Result.balances` - an identity for this solve rather
                      than a solver's residual, and said to be one
  the two backends    CalculiX on the same mesh, where it is installed

Needs gmsh and scikit-fem. CalculiX only for the last part.

    python tests/check_fem_study.py
"""
import json
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4compile                                          # noqa: E402
import g4engine                                           # noqa: E402
import g4study                                            # noqa: E402
import g4studytypes                                       # noqa: E402
from g4system import mesh_port_name                       # noqa: E402

STUDY = ROOT / "examples/engines/meshfem_fem_study.json"
CALCULIX_STUDY = ROOT / "examples/engines/meshfem_study.json"
RADIUS, HALF_HEIGHT = 0.0041, 0.0063      # m, the pellet in the study
POWER, CONDUCTIVITY, SURFACE = 250.0, 3.0, 900.0


def exact(radius):
    """The closed form: a solid cylinder, uniform generation, held rim."""
    volume = math.pi * RADIUS ** 2 * 2 * HALF_HEIGHT
    density = POWER / volume
    return SURFACE + density * (RADIUS ** 2 - radius ** 2) / (4 * CONDUCTIVITY)


def run(path):
    """Open a saved study the way the app does, compile it and run it."""
    opened = g4study.Study.load(str(path))
    plan = g4compile.compile_study(opened, opened.spec())
    assert plan.wired(), "; ".join(plan.problems + plan.unavailable)
    started = time.time()
    result = plan.run()
    return opened, plan, result, time.time() - started


def main():
    for module in ("gmsh", "skfem"):
        try:
            __import__(module)
        except ImportError:
            print(f"not runnable here: {module} is not installed in "
                  f"{sys.executable}")
            return 0
    adapter = g4engine.make_adapter(
        "meshfem", "probe",
        {"config": str(ROOT / "examples/engines/meshfem_fem.json")})
    usable, why = adapter.available()
    if not usable:
        print(f"not runnable here: {why}")
        return 0

    said = json.loads(STUDY.read_text(encoding="utf-8"))
    connection = json.loads(
        (ROOT / "examples/engines/meshfem_fem.json").read_text(encoding="utf-8"))
    assert connection["backend"] == "g4fem", connection
    named = [goal.get("reduce") for goal in said["goals"]]
    assert named == ["max", "volume_mean"], named
    print(f"a saved study - {STUDY.name} - whose connection says "
          f"\"backend\": \"g4fem\", with goals naming {' and '.join(named)}")

    opened, plan, result, wall = run(STUDY)
    print(f"      opened, compiled and ran in {wall:.1f} s")

    # -- the route -----------------------------------------------------------
    engine = next(block for block in plan.model.blocks.values()
                  if hasattr(block, "log_lines"))
    solver = next(line for line in engine.log_lines if "g4fem" in line)
    assert "CalculiX" not in solver, solver
    print(f"PASS: {solver.split(' on a mesh')[0]} answered, with no solver "
          f"executable in the connection")
    port = f"{engine.name}.{mesh_port_name('temperature', 'Fuel')}"
    field = result.field_series(port)[-1][1]
    mesh = field.mesh
    assert field.kind == "local" and field.location == "point", field
    assert len(field.values) == len(mesh.points), (len(field.values),
                                                   len(mesh.points))
    assert "side" in mesh.faces, sorted(mesh.faces)
    print(f"PASS: the answer is a field at all {len(field.values)} nodes of "
          f"{len(mesh.cells)} tetrahedra, on the mesh that was solved, with "
          f"faces {', '.join(sorted(mesh.faces))}")

    # -- the numbers the study named -----------------------------------------
    answers = {goal.reduce: g4studytypes.goal_value(result, goal)
               for goal in opened.goals}
    hottest, mean = answers["max"], answers["volume_mean"]
    assert abs(hottest - max(field.values)) <= 1e-9 * hottest, hottest
    assert abs(mean - field.reduce()) <= 1e-9 * abs(mean), (mean, field.reduce())
    assert hottest > mean, (hottest, mean)
    print(f"PASS: the goals are the numbers they named - the hottest node "
          f"{hottest:.2f} K exactly, and the mean by volume {mean:.2f} K, "
          f"recomputed here from the field")

    # -- against the closed form ---------------------------------------------
    centre = exact(0.0)
    volume_mean = SURFACE + POWER / (math.pi * RADIUS ** 2 * 2 * HALF_HEIGHT) \
        * RADIUS ** 2 / (8 * CONDUCTIVITY)
    worst = max(abs(value - exact(math.hypot(x, y)))
                for (x, y, _z), value in zip(mesh.points, field.values))
    print(f"      against the closed form: centre {hottest:.2f} K against "
          f"{centre:.2f} ({(hottest / centre - 1) * 100:+.2f} %), volume mean "
          f"{mean:.2f} K against {volume_mean:.2f} "
          f"({(mean / volume_mean - 1) * 100:+.2f} %), worst node {worst:.2f} K")
    rise = centre - SURFACE
    assert abs(hottest - centre) < 0.03 * rise, (hottest, centre)
    assert abs(mean - volume_mean) < 0.02 * rise, (mean, volume_mean)
    assert worst < 0.05 * rise, worst
    print(f"PASS: every node is within {worst / rise * 100:.1f} % of a "
          f"{rise:.1f} K rise of the analytical profile, which is the mesh, "
          f"not the solver")

    # -- the balance ---------------------------------------------------------
    balance = next(value for name, value in result.balances.items()
                   if "energy_balance" in name)
    assert abs(balance) < 1e-9, balance
    note = next(line for line in engine.log_lines if "identity" in line)
    print(f"PASS: its energy balance is {balance:.1e} and is recorded as a "
          f"balance - and the log says what it is: {note.split(';')[-1].strip()}")

    # -- and the same mesh, solved by CalculiX -------------------------------
    other = g4engine.make_adapter(
        "meshfem", "probe",
        {"config": str(ROOT / "examples/engines/meshfem.json")})
    usable, why = other.available()
    if not usable:
        print(f"\n      CalculiX is not here, so the two backends were not "
              f"compared: {why}")
    else:
        _opened, _plan, theirs, wall = run(CALCULIX_STUDY)
        their_engine = next(block for block in _plan.model.blocks.values()
                            if hasattr(block, "log_lines"))
        their_field = theirs.field_series(
            f"{their_engine.name}.{mesh_port_name('temperature', 'Fuel')}"
        )[-1][1]
        assert their_field.mesh.same(mesh), "the two runs meshed differently"
        gap = max(abs(a - b) for a, b in zip(field.values, their_field.values))
        print(f"\n      CalculiX on the same mesh, in {wall:.1f} s: largest "
              f"difference at any node {gap:.1e} K")
        assert gap < 1e-3, gap
        print(f"PASS: the app's backend and CalculiX answer this study's own "
              f"mesh to {gap:.1e} K of each other - two solvers, one saved "
              f"study, no case written by hand")

    print("\nA study reaches the finite-element backend in three dimensions: "
          "geometry to mesh to field to the number it named, and the balance "
          "beside it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
