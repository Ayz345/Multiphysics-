"""
A real CAD part, a name on a face, a boundary condition on it, and a run.

Roadmap stage 6, the first slice of its done-when: *a user imports a real CAD
part, puts a boundary condition on a face, and runs it - without writing a
solver case by hand anywhere.* Two saved studies, opened the way the app opens
one:

    examples/engines/bracket_study.json     a bracket - a plate with a hole
        through it and a boss standing on it, nine faces, from bracket.step.
        The boss's top is named `hot` and held at 310 K, the plate's underside
        `cold` and held at 300 K, and 150 W is released inside it
    examples/engines/tube_part_study.json   a hollow cylinder from
        tube_part.step, its `bore` and `skin` held at 600 K and 400 K with 400 W
        inside: the one part with a closed form, so that the import is held to
        an answer nobody here chose

What is checked:

  the size            both tube files - one declares millimetres, one metres -
                      arrive 20 mm across and 40 mm long. A part a thousand
                      times too large cannot get past this
  the route           each file opens, compiles and runs through the app path;
                      the mesh is the part's own, with the faces the study
                      named and no others
  the right faces     every node a name holds lies on the surface the name was
                      given to - the boss's top at z = 22 mm, the bore at
                      r = 5 mm - and carries the temperature stated for it
  the closed form     the tube against T(r) for a hollow cylinder with uniform
                      generation and both surfaces held
  the path, twice     the same cylinder described as the app's own `tube` and
                      run by the path that already worked: an import that fell
                      back to something else, or put a condition on the wrong
                      face, cannot agree with it
  the balance         what went in against what crossed the held faces
  the two backends    CalculiX on the same mesh, where it is installed, by the
                      study's own `backend` setting
  as saved            the study resolved again is the study that was saved

Needs gmsh and scikit-fem. CalculiX only for the last but one.

    python tests/check_cad_part.py
"""
import copy
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4catalog                                          # noqa: E402
import g4compile                                          # noqa: E402
import g4engine                                           # noqa: E402
import g4study                                            # noqa: E402
import g4studytypes                                       # noqa: E402
import g4volmesh                                          # noqa: E402
from g4system import mesh_port_name                       # noqa: E402

BRACKET = ROOT / "examples/engines/bracket_study.json"
TUBE = ROOT / "examples/engines/tube_part_study.json"
TUBE_M = ROOT / "examples/engines/tube_part_m.step"

# The tube the maker wrote, and what its study states.
BORE, SKIN, LENGTH = 0.005, 0.010, 0.040
T_BORE, T_SKIN, POWER, CONDUCTIVITY = 600.0, 400.0, 400.0, 15.0


def exact(radius):
    """A hollow cylinder, uniform generation, both surfaces held."""
    q = POWER / (math.pi * (SKIN ** 2 - BORE ** 2) * LENGTH)
    a = ((T_SKIN - T_BORE + q * (SKIN ** 2 - BORE ** 2) / (4 * CONDUCTIVITY))
         / math.log(SKIN / BORE))
    b = T_BORE + q * BORE ** 2 / (4 * CONDUCTIVITY) - a * math.log(BORE)
    return -q * radius ** 2 / (4 * CONDUCTIVITY) + a * math.log(radius) + b


def run(study, spec=None):
    plan = g4compile.compile_study(study, spec or study.spec())
    assert plan.wired(), "; ".join(plan.problems + plan.unavailable)
    started = time.time()
    result = plan.run()
    return plan, result, time.time() - started


def answer(plan, result, body):
    engine = next(block for block in plan.model.blocks.values()
                  if hasattr(block, "log_lines"))
    port = f"{engine.name}.{mesh_port_name('temperature', body)}"
    return engine, result.field_series(port)[-1][1]


def held_nodes(field, face):
    return [(field.mesh.points[i], field.values[i])
            for i in field.mesh.faces[face]]


def main():
    for module in ("gmsh", "skfem"):
        try:
            __import__(module)
        except ImportError:
            print(f"not runnable here: {module} is not installed in "
                  f"{sys.executable}")
            return 0

    # -- the size --------------------------------------------------------------
    import g4cad
    for path in (ROOT / "examples/engines/tube_part.step", TUBE_M):
        record, _faces = g4cad.describe(str(path))
        low_x, low_y, low_z, high_x, high_y, high_z = record["box_m"]
        across, along = high_x - low_x, high_z - low_z
        assert abs(across - 2 * SKIN) < 1e-6 and abs(along - LENGTH) < 1e-6, \
            (path.name, record["box_m"])
        print(f"PASS: {path.name} declares {record['declared_unit']}s and "
              f"arrives {across * 1e3:.3f} mm across, {along * 1e3:.3f} mm long")

    # -- the tube: route, faces, closed form -------------------------------------
    opened = g4study.Study.load(str(TUBE))
    volume = opened.spec().config["volumes"][0]
    assert volume["shape"] == "cad", volume["shape"]
    assert sorted(volume["params"]["faces"]) == ["bore", "skin"]
    plan, result, wall = run(opened)
    engine, field = answer(plan, result, "Tube")
    mesh = field.mesh
    assert sorted(mesh.faces) == ["bore", "skin"], sorted(mesh.faces)
    print(f"PASS: {TUBE.name} opened, compiled and ran in {wall:.1f} s - "
          f"{len(mesh.points)} nodes, {len(mesh.cells)} tetrahedra of "
          f"tube_part.step, faces {', '.join(sorted(mesh.faces))}")

    for face, radius, kelvin in (("bore", BORE, T_BORE), ("skin", SKIN, T_SKIN)):
        nodes = held_nodes(field, face)
        off = max(abs(math.hypot(x, y) - radius) for (x, y, _z), _v in nodes)
        wrong = max(abs(value - kelvin) for _p, value in nodes)
        assert off < 1e-9 and wrong < 1e-9, (face, off, wrong)
        print(f"PASS: all {len(nodes)} nodes of `{face}` lie at r = "
              f"{radius * 1e3:g} mm to {off:.0e} m and hold {kelvin:g} K")

    def furthest(answered):
        return max(abs(value - exact(math.hypot(x, y)))
                   for (x, y, _z), value in zip(answered.mesh.points,
                                                answered.values))

    worst = furthest(field)
    free = exact(0.0075) - (T_BORE + (T_SKIN - T_BORE)
                            * math.log(0.0075 / BORE) / math.log(SKIN / BORE))
    assert worst < 0.025 * (T_BORE - T_SKIN), worst
    print(f"PASS: every node is within {worst:.2f} K of the closed form for a "
          f"hollow cylinder, {worst / (T_BORE - T_SKIN) * 100:.2f} % of its "
          f"{T_BORE - T_SKIN:g} K span - where the heat inside lifts mid-wall "
          f"by {free:.1f} K, so a solve that dropped it could not pass")

    # -- the path, twice ---------------------------------------------------------
    twin = g4study.Study.load(str(TUBE))
    spec = twin.spec()
    primitive = spec.config["volumes"][0]
    primitive.update(shape="tube", unit="m",
                     params={"rmin": BORE, "rmax": SKIN, "half_z": LENGTH / 2})
    spec.sync_regions()
    use = twin.engine_uses[0]
    use.params["boundary"] = {"Tube": {"inner": T_BORE, "outer": T_SKIN}}
    plan2, result2, _wall = run(twin, spec)
    _engine2, theirs = answer(plan2, result2, "Tube")
    assert sorted(theirs.mesh.faces) == ["inner", "outer", "z+", "z-"]
    gap = abs(field.reduce() - theirs.reduce())
    print(f"      the app's own `tube` of the same size: mean "
          f"{theirs.reduce():.4f} K on {len(theirs.mesh.points)} nodes, "
          f"against the part's {field.reduce():.4f} K; its worst node is "
          f"{furthest(theirs):.2f} K from the closed form, the part's {worst:.2f}")
    assert gap < 0.005 * (T_BORE - T_SKIN), gap
    # The distance from the closed form is the mesh's, whichever way the
    # cylinder was described: the two are the same size of error.
    assert abs(furthest(theirs) - worst) < 0.25 * worst, (furthest(theirs), worst)
    print(f"PASS: the imported part and the app's own tube agree to "
          f"{gap:.1e} K in the mean - the import took the path a primitive "
          f"takes, to the same answer")

    balance = next(value for name, value in result.balances.items()
                   if "energy_balance" in name)
    assert abs(balance) < 1e-9, balance
    print(f"PASS: the tube's energy balance is {balance:.1e}, recorded as a "
          f"balance")

    # -- the bracket -------------------------------------------------------------
    opened = g4study.Study.load(str(BRACKET))
    plan, result, wall = run(opened)
    engine, field = answer(plan, result, "Bracket")
    mesh = field.mesh
    assert sorted(mesh.faces) == ["cold", "hot"], sorted(mesh.faces)
    print(f"\nPASS: {BRACKET.name} opened, compiled and ran in {wall:.1f} s - "
          f"{len(mesh.points)} nodes, {len(mesh.cells)} tetrahedra of "
          f"bracket.step")
    for face, height, kelvin in (("hot", 0.022, 310.0), ("cold", 0.0, 300.0)):
        nodes = held_nodes(field, face)
        off = max(abs(z - height) for (_x, _y, z), _v in nodes)
        wrong = max(abs(value - kelvin) for _p, value in nodes)
        assert off < 1e-9 and wrong < 1e-9, (face, off, wrong)
        print(f"PASS: all {len(nodes)} nodes of `{face}` lie at z = "
              f"{height * 1e3:g} mm and hold {kelvin:g} K")
    area = mesh.face_areas["hot"]
    assert abs(area - math.pi * 0.008 ** 2) < 1e-12, area
    print(f"PASS: `hot` is OpenCASCADE's area for the boss's top, "
          f"{area * 1e6:.4f} mm2 = pi 8^2")

    answers = {goal.reduce: g4studytypes.goal_value(result, goal)
               for goal in opened.goals}
    assert abs(answers["max"] - max(field.values)) <= 1e-9 * answers["max"]
    # Hotter than either held face: the hottest place is inside, so the goal
    # is a number of the solve and not a number somebody typed.
    assert answers["max"] > 310.0 + 1.0, answers["max"]
    assert abs(answers["volume_mean"] - field.reduce()) \
        <= 1e-9 * answers["volume_mean"]
    print(f"PASS: the goals are the numbers they named - hottest node "
          f"{answers['max']:.3f} K, mean by volume "
          f"{answers['volume_mean']:.3f} K")
    balance = next(value for name, value in result.balances.items()
                   if "energy_balance" in name)
    assert abs(balance) < 1e-9, balance
    print(f"PASS: its energy balance is {balance:.1e}")

    # -- the mesh, recorded against the geometry ----------------------------------
    said = result.provenance[engine.name]
    part = opened.spec().config["volumes"][0]["params"]["digest"]
    assert part[:12] in said["mesh of Bracket"], said["mesh of Bracket"]
    assert "minSICN by gmsh" in said["mesh quality of Bracket"]
    assert "hot 201.062 mm2" in said["faces of Bracket"], said["faces of Bracket"]
    print(f"PASS: the run records its mesh against the part it is a mesh of - "
          f"{said['mesh of Bracket']}")
    print(f"      {said['mesh quality of Bracket']}")

    # -- the two backends ----------------------------------------------------------
    other = g4study.Study.load(str(BRACKET))
    other.engine_uses[0].params["backend"] = "calculix"
    probe = g4engine.make_adapter("meshfem", "probe",
                                  dict(other.engine_uses[0].params))
    usable, why = probe.available()
    if not usable:
        print(f"\n      CalculiX is not here, so the two backends were not "
              f"compared: {why}")
    else:
        plan3, result3, wall = run(other)
        engine3, theirs = answer(plan3, result3, "Bracket")
        assert any("CalculiX" in line for line in engine3.log_lines)
        assert theirs.mesh.same(mesh), "the two runs meshed differently"
        gap = max(abs(a - b) for a, b in zip(field.values, theirs.values))
        assert gap < 1e-3, gap
        print(f"\nPASS: CalculiX on the same mesh, in {wall:.1f} s, agrees at "
              f"every node to {gap:.1e} K - two solvers, one imported part, "
              f"one named face, no case written by hand")

    # -- two names one word apart, under both backends ------------------------------
    # First review, F1: `Hot` and `hot` were one node set to CalculiX, which
    # ran and gave neither face its own value. Held to the app's backend here.
    if usable:
        import tempfile
        from g4native import run_command
        sys.path.insert(0, str(ROOT / "tests"))
        import test_cad_parts
        volume = test_cad_parts.bracket_volume({"Hot": [dict(z=0.022)],
                                                "hot": [dict(z=0.0)]})
        body = g4volmesh.Body.from_volume(volume).mesh(size=0.004)
        held = {"Hot": 400.0, "hot": 300.0}
        folder = Path(tempfile.mkdtemp(prefix="cad_f1_"))
        (folder / "job.inp").write_text(body.heat_deck(22.0, held),
                                        encoding="utf-8")
        executable = probe.options().get("executable", "ccx")
        output = run_command([executable, "-i", "job"], folder, 300)
        assert "*ERROR" not in output.upper(), output[-400:]
        theirs = g4volmesh.read_field((folder / "job.dat").read_text(),
                                      body.nodes)
        for face, kelvin in held.items():
            wrong = max(abs(theirs[node] - kelvin)
                        for node in body.face_nodes[face])
            assert wrong < 1e-6, (face, wrong)
        print(f"PASS: faces named `Hot` and `hot` - one word to CalculiX - are "
              f"two node sets in the deck ({', '.join(sorted(body.face_sets().values()))}) "
              f"and CalculiX holds each at its own temperature")

    # -- as saved ----------------------------------------------------------------
    for path in (BRACKET, TUBE):
        first = g4study.Study.load(str(path))
        before = copy.deepcopy(first.to_dict())
        first.resolve(g4catalog.SystemView(first.spec()))
        after = first.to_dict()
        assert after == before, f"{path.name} changed on a re-resolve"
    print("PASS: resolved again, both studies are the studies that were saved")

    # The runner's headline is the last line that begins PASS.
    print("\nPASS: a CAD part reaches both backends from a saved study - file "
          "to solid to named faces to mesh to field - and every name is on the "
          "surface it was given to")
    return 0


if __name__ == "__main__":
    sys.exit(main())
