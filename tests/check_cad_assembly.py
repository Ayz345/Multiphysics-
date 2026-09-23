"""
Two bodies that touch, from one CAD file, their interface named once and used
by both.

Roadmap stage 6, its second done-when: *a two-body assembly runs with its
interface named once and used by both sides.* `examples/engines/wall_study.json`
is that, opened the way the app opens it: `wall.step` holds two slabs - `Lower`,
5 mm at 15 W/m/K, under `Upper`, 10 mm at 3 W/m/K with 20 W released in it -
touching on one face, which the geometry names once: `Lower|Upper`. `meshfem`
meshes them as one conformal mesh and solves them as one system. Held at 300 K
under and 350 K on top with insulated sides, the wall has a closed form, and
that - not the two sides agreeing with each other - is the judge.

What is checked:

  the route           the file opens, compiles and runs; each body answers on
                      its own part of one mesh, and the shared face is on both
                      under its one name, at the same places
  the closed form     the temperature of the shared face, every node of both
                      bodies against T(z), and the heat crossing the face
  both sides          the face's temperature read from Lower's field and from
                      Upper's is one number, node for node
  a balance that      each body's `energy_balance` is its own account of the
  can fail            shared face - the crossing by its own elements' gradient,
                      scikit-fem's. Lower's field is linear and its account is
                      exact; Upper's is not, and its balance is the size the
                      mesh makes it: it halves when the mesh does, and it would
                      not if the two bodies were solved wrongly. That halving
                      is this wall's: its shared face meets no held face and
                      ends at no re-entrant edge. Where one does, the field is
                      singular along that edge and the own account closes far
                      slower (stage 6b, review 8, B3: three bars in a row, a
                      plate's tubes), so the ratio held here is held for this
                      wall only. The whole's reactions, which balance by
                      construction, are beside it in the notes and are said to
  the two backends    CalculiX on the same conformal mesh, two materials in one
                      deck, by the study's own `backend` setting
  not conformal       each body meshed alone, at its own size: the shared face
                      is then two meshes of one object - the interface, under
                      its one name - and a value crosses between them by the
                      mapping a wire would name, preCICE's, with its residual.
                      One measured case; two solvers iterating across it is
                      stage 7b's
  two files, placed   stage 6b: `wall_placed_study.json`, the same wall from a
                      file per slab, the upper one turned a quarter turn and
                      placed onto the lower - fragmented where they stand, the
                      face they share one face on both, held to the same closed
                      form, under both backends

Needs gmsh and scikit-fem. CalculiX for the backends, preCICE for the carry.

    python tests/check_cad_assembly.py
"""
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

STUDY = ROOT / "examples/engines/wall_study.json"
PLACED = ROOT / "examples/engines/wall_placed_study.json"
K1, K2, L1, L2, AREA = 15.0, 3.0, 0.005, 0.010, 0.02 * 0.02
T_UNDER, T_TOP, POWER = 300.0, 350.0, 20.0
Q = POWER / (AREA * L2)
SLOPE = (T_TOP - T_UNDER + Q * L2 ** 2 / (2 * K2)) / (L1 + K1 * L2 / K2)
T_FACE = T_UNDER + SLOPE * L1
UPWARD = -AREA * K1 * SLOPE             # W crossing the shared face, towards +z


def exact(z):
    if z <= L1:
        return T_UNDER + SLOPE * z
    return (T_FACE + (K1 * SLOPE / K2) * (z - L1)
            - Q * (z - L1) ** 2 / (2 * K2))


def run(study):
    plan = g4compile.compile_study(study, study.spec())
    assert plan.wired(), "; ".join(plan.problems + plan.unavailable)
    started = time.time()
    result = plan.run()
    engine = next(block for block in plan.model.blocks.values()
                  if hasattr(block, "log_lines"))
    fields = {body: result.field_series(
        f"{engine.name}.{mesh_port_name('temperature', body)}")[-1][1]
        for body in ("Lower", "Upper")}
    balances = {body: next(value for name, value in result.balances.items()
                           if "energy_balance" in name and body in name)
                for body in ("Lower", "Upper")}
    return plan, result, engine, fields, balances, time.time() - started


def main():
    for module in ("gmsh", "skfem"):
        try:
            __import__(module)
        except ImportError:
            print(f"not runnable here: {module} is not installed in "
                  f"{sys.executable}")
            return 0
    print(f"closed form: the shared face at {T_FACE:.4f} K, {UPWARD:+.4f} W "
          f"crossing it upward")

    opened = g4study.Study.load(str(STUDY))
    geometry = opened.spec().config
    (interface,) = geometry["interfaces"]
    assert interface["name"] == "Lower|Upper", interface["name"]
    assert interface["between"] == ["Lower", "Upper"]
    plan, result, engine, fields, balances, wall = run(opened)
    print(f"PASS: {STUDY.name} opened, compiled and ran in {wall:.1f} s - "
          + ", ".join(f"{body} {len(field.mesh.points)} nodes"
                      for body, field in fields.items())
          + f", sharing the face the geometry names once: {interface['name']}")

    # -- the shared face, from both sides ---------------------------------------
    sides = {}
    for body, field in fields.items():
        assert "Lower|Upper" in field.mesh.faces, sorted(field.mesh.faces)
        sides[body] = {tuple(round(c, 12) for c in field.mesh.points[i]):
                       field.values[i] for i in field.mesh.faces["Lower|Upper"]}
        assert all(abs(z - L1) < 1e-12 for (_x, _y, z) in sides[body])
    assert set(sides["Lower"]) == set(sides["Upper"]), "the face is not one face"
    apart = max(abs(sides["Lower"][p] - sides["Upper"][p]) for p in sides["Lower"])
    assert apart == 0.0, apart
    print(f"PASS: both bodies have it, at the same {len(sides['Lower'])} "
          f"places, and read it the same to the last digit")

    # -- the closed form ----------------------------------------------------------
    depth = (K1 * SLOPE / K2) * K2 / Q      # where Upper is hottest, above the face
    peak = exact(L1 + depth)
    rise = peak - T_UNDER
    face = sum(sides["Lower"].values()) / len(sides["Lower"])
    worst = max(abs(value - exact(point[2]))
                for field in fields.values()
                for point, value in zip(field.mesh.points, field.values))
    assert abs(face - T_FACE) < 0.005 * rise, (face, T_FACE)
    assert worst < 0.03 * rise, worst
    goals = {goal.where[0]: g4studytypes.goal_value(result, goal)
             for goal in opened.goals}
    print(f"PASS: the shared face is at {face:.4f} K against {T_FACE:.4f}; every "
          f"node of both bodies is within {worst:.3f} K of T(z), "
          f"{100 * worst / rise:.1f} % of the wall's {rise:.1f} K rise; the "
          f"study's goal on the face reads {goals['Lower']:.4f} K")
    assert abs(goals["Lower"] - T_FACE) < 0.005 * rise, goals
    # Upper's hottest place is inside it, where the closed form puts it - so
    # the goal is a number of the solve and not the 350 K somebody typed.
    assert peak > T_TOP + 1.0, peak
    assert abs(goals["Upper"] - peak) < 0.03 * rise, (goals["Upper"], peak)
    print(f"PASS: Upper's hottest node, {goals['Upper']:.3f} K, is inside it - "
          f"the closed form has {peak:.3f} K, {depth * 1e3:.2f} mm above the "
          f"shared face - and hotter than either held face")

    # -- a balance that can fail ------------------------------------------------------
    said = [line for line in engine.log_lines if "own elements" in line]
    crossed = {body: float(next(line for line in said if line.startswith(body))
                           .split("Lower|Upper ")[1].split(" W")[0])
               for body in ("Lower", "Upper")}
    # Out of Lower is towards +z; out of Upper is towards -z.
    # Lower's field is linear, so its own account is as good as the face's
    # temperature is; Upper's carries the source, and a one-sided gradient of
    # linear elements is first order there.
    assert abs(crossed["Lower"] - UPWARD) < 0.01 * abs(UPWARD), crossed
    print(f"PASS: by Lower's own elements {crossed['Lower']:+.4f} W leaves it "
          f"across the face, the closed form's {UPWARD:+.4f} to "
          f"{100 * abs(crossed['Lower'] - UPWARD) / abs(UPWARD):.2f} %; by "
          f"Upper's, {-crossed['Upper']:+.4f} W, off by "
          f"{100 * (-crossed['Upper'] - UPWARD) / abs(UPWARD):+.2f} %")
    assert abs(balances["Lower"]) < 0.01, balances
    assert 10 * abs(balances["Lower"]) < abs(balances["Upper"]) < 0.3, balances
    finer = g4study.Study.load(str(STUDY))
    finer.engine_uses[0].params["mesh_size"] = 0.001
    _p, _r, _e, _f, fine, _w = run(finer)
    ratio = abs(balances["Upper"]) / abs(fine["Upper"])
    print(f"      Upper's balance {balances['Upper']:+.4f} at 2 mm and "
          f"{fine['Upper']:+.4f} at 1 mm: a ratio of {ratio:.2f}")
    # first order, for THIS wall: no held face meets its shared face and the
    # face ends at no re-entrant edge (review 8, B3 - where one does, it is
    # far slower, and this is not the test of it)
    assert 1.5 < ratio < 3.0, ratio
    whole = next(line for line in engine.log_lines if "by construction" in line)
    print(f"PASS: each body's balance is its own account of the shared face - "
          f"Lower's {balances['Lower']:+.1e}, Upper's the mesh's and halving "
          f"with it - and the notes say the whole's is exact by construction: "
          f"...{whole.split('a balance of')[1][:60]}")

    # -- the two backends -----------------------------------------------------------
    other = g4study.Study.load(str(STUDY))
    other.engine_uses[0].params["backend"] = "calculix"
    probe = g4engine.make_adapter("meshfem", "probe",
                                  dict(other.engine_uses[0].params))
    usable, why = probe.available()
    if not usable:
        print(f"\n      CalculiX is not here, so the two backends were not "
              f"compared: {why}")
    else:
        _p, _r, theirs_engine, theirs, _b, wall = run(other)
        assert any("CalculiX" in line for line in theirs_engine.log_lines)
        gap = max(abs(a - b) for body in fields
                  for a, b in zip(fields[body].values, theirs[body].values))
        assert all(theirs[body].mesh.same(fields[body].mesh) for body in fields)
        assert gap < 1e-3, gap
        print(f"\nPASS: CalculiX, two materials in one deck on the same "
              f"conformal mesh, in {wall:.1f} s: every node of both bodies to "
              f"{gap:.1e} K of the app's backend")

    # -- not conformal: the shared face, meshed from both sides ------------------------
    import g4mapping
    import g4volmesh
    from g4meshfield import MeshField
    if not g4mapping.available():
        print("\n      preCICE is not here, so the carry across a face meshed "
              "from both sides was not measured")
    else:
        volumes = {v["name"]: v for v in geometry["volumes"]}
        alone = {"Lower": g4volmesh.Body.from_volume(volumes["Lower"]).mesh(0.002),
                 "Upper": g4volmesh.Body.from_volume(volumes["Upper"]).mesh(0.0013)}
        shared = {}
        for body, meshed in alone.items():
            names = g4volmesh.interfaces_of(body, geometry["interfaces"])
            part = dict(volumes[body], params=dict(
                volumes[body]["params"],
                faces={**volumes[body]["params"]["faces"], **names}))
            again = g4volmesh.Body.from_volume(part).mesh(meshed.size)
            shared[body] = again.face_mesh("Lower|Upper", geometry="Lower|Upper")
        assert not shared["Lower"].same(shared["Upper"])
        assert len(shared["Lower"].points) != len(shared["Upper"].points)

        def plane(point):               # a field the face can be held to
            return 300.0 + 2000.0 * point[0] - 1500.0 * point[1]

        field = MeshField(shared["Lower"],
                          [plane(p) for p in shared["Lower"].points],
                          "local", "point")
        try:
            g4mapping.map_field(field, shared["Upper"], "consistent:rbf",
                                label="the face's temperature")
            raise AssertionError("an rbf map of a flat face was not refused")
        except g4mapping.MappingError as error:
            assert "linear-cell-interpolation" in str(error), error
        carried = g4mapping.map_field(
            field, shared["Upper"], "consistent:linear-cell-interpolation",
            label="the face's temperature")
        off = max(abs(value - plane(point)) for point, value
                  in zip(shared["Upper"].points, carried.values))
        span = 2000.0 * 0.02 + 1500.0 * 0.02
        assert off < 1e-9 * span, off
        print(f"\nPASS: meshed alone, Lower at 2 mm and Upper at 1.3 mm, the "
              f"face they share is {len(shared['Lower'].points)} points from "
              f"one side and {len(shared['Upper'].points)} from the other - two "
              f"meshes of `Lower|Upper`. A temperature carried across by "
              f"preCICE (consistent:linear-cell-interpolation) arrives within "
              f"{off:.1e} K of a {span:g} K field; an rbf map of a face is "
              f"refused by name, since on a flat one preCICE stops instead")

    # -- two files, placed: the same wall (stage 6b, milestone 3b) --------------------
    # The upper slab from a file of its own, drawn with its corner at the
    # origin, turned a quarter turn about z and placed onto the lower one: the
    # parts are fragmented where they stand, and the face they share is found
    # there - held to the same closed form, and beside the one-file wall.
    placed = g4study.Study.load(str(PLACED))
    upper = next(v for v in placed.spec().config["volumes"] if v["name"] == "Upper")
    assert upper.get("rotation") == {"axis": [0, 0, 1], "angle": 90}, upper
    _p, placed_result, placed_engine, placed_fields, placed_balances, wall = run(placed)
    placed_sides = {}
    for body, field in placed_fields.items():
        assert "Lower|Upper" in field.mesh.faces, sorted(field.mesh.faces)
        placed_sides[body] = {tuple(round(c, 12) for c in field.mesh.points[i]):
                              field.values[i] for i in field.mesh.faces["Lower|Upper"]}
        assert all(abs(z - L1) < 1e-12 for (_x, _y, z) in placed_sides[body])
    # the path: the fragment of two placed parts made one face, both bodies' own
    assert set(placed_sides["Lower"]) == set(placed_sides["Upper"]), \
        "the face is not one face"
    assert max(abs(placed_sides["Lower"][p] - placed_sides["Upper"][p])
               for p in placed_sides["Lower"]) == 0.0
    placed_face = sum(placed_sides["Lower"].values()) / len(placed_sides["Lower"])
    assert abs(placed_face - T_FACE) < 0.005 * rise, (placed_face, T_FACE)
    placed_worst = max(abs(value - exact(point[2]))
                       for field in placed_fields.values()
                       for point, value in zip(field.mesh.points, field.values))
    assert placed_worst < 0.03 * rise, placed_worst
    print(f"\nPASS: {PLACED.name}, two files, Upper turned and placed, in "
          f"{wall:.1f} s: the face they share is one face on both, at "
          f"{len(placed_sides['Lower'])} places; at {placed_face:.4f} K against "
          f"the closed form's {T_FACE:.4f} and the one-file wall's {face:.4f}; "
          f"every node within {placed_worst:.3f} K of T(z)")
    if usable:
        other = g4study.Study.load(str(PLACED))
        other.engine_uses[0].params["backend"] = "calculix"
        _p, _r, theirs_engine, theirs, _b, wall = run(other)
        assert any("CalculiX" in line for line in theirs_engine.log_lines)
        assert all(theirs[body].mesh.same(placed_fields[body].mesh)
                   for body in placed_fields)
        gap = max(abs(a - b) for body in placed_fields
                  for a, b in zip(placed_fields[body].values, theirs[body].values))
        assert gap < 1e-3, gap
        print(f"PASS: CalculiX on the placed wall's conformal mesh, in {wall:.1f} "
              f"s: every node of both bodies to {gap:.1e} K of the app's backend")

    print("\nPASS: two bodies from one CAD file run as one system, the face "
          "between them named once and on both, held to a wall's closed form; "
          "and from two files, placed, the same")
    return 0


if __name__ == "__main__":
    sys.exit(main())
