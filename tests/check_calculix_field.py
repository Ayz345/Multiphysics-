"""A solver's field, and the numbers a study names of it.

Roadmap stage 4 is done when a CalculiX run's von Mises field can be probed at
a location, and asking for its maximum is visibly a choice recorded in the
study file. This is that check.

    CalculiX   solves a quarter of a thick-walled tube under internal pressure -
               examples/engines/tube.inp, linear tetrahedra - and hands back
               its fields at every node. Nothing is reduced in the bridge
    the study  names three numbers of one von Mises field, on three goals: its
               largest value, its value at a place in the wall, and its mean
               over the bore. It is saved to a study file, opened again the
               way the app opens one, compiled and run
    preCICE    interpolates the field at the probe, inside the tetrahedron the
               place is in

The tube is the case because Lame's solution for it is exact in three
dimensions: with free ends there is no axial stress, and the von Mises stress
is sqrt(A**2 + 3 B**2 / r**4) at every radius. So a number taken from the field
at a place can be held to a number from a formula, and the largest value - at
the bore - is a different answer from the value in the middle of the wall.

What is checked:

  the choice is in the file   the saved study says "reduce": "max", the probe
                              and "surface_mean(INNER)" in plain text, and a
                              goal on the same field that names no number is
                              refused when compiled
  the path                    each goal is answered by the block made for it,
                              wired to the field the engine published; the
                              largest is the field's largest node exactly; the
                              probe is what linear interpolation inside the
                              containing tetrahedron gives, recomputed here;
                              the pressure in the deck CalculiX ran is the
                              study's
  the numbers                 against Lame: the probe in the middle of the wall
                              to 1 %, the displacement at every node to 1 %,
                              the volume mean to 0.5 %; the bore's mean and the
                              largest value against the stress at the bore to
                              what linear tetrahedra resolve of a gradient
                              going as 1/r**2, which is measured and printed

What it does not establish: anything about a part that is not this tube -
stress concentrations, contact, plasticity, quadratic elements.

Needs CalculiX, and preCICE through examples/engines/precice.json.

    python tests/check_calculix_field.py
"""
import math
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4compile                                          # noqa: E402
import g4gen                                              # noqa: E402
import g4mapping                                          # noqa: E402
import g4molecule                                         # noqa: E402
import g4reduce                                           # noqa: E402
import g4regions                                          # noqa: E402
import g4study                                            # noqa: E402
import g4studytypes                                       # noqa: E402
from g4system import mesh_port_name                       # noqa: E402

STUDY_FILE = ROOT / "examples/engines/tube_study.json"
PRESSURE = 1.0e8                      # Pa, in the bore
INNER, OUTER, HALF = 0.010, 0.020, 0.005
YOUNG, POISSON = 200e9, 0.3
MID = 0.015                           # m, the radius the probe is at
PROBE = (MID / math.sqrt(2), MID / math.sqrt(2), 0.0)
GOALS = (
    ("max", "the largest von Mises stress anywhere in the tube"),
    (f"probe({PROBE[0]:.12g}, {PROBE[1]:.12g}, {PROBE[2]:g})",
     "the von Mises stress in the middle of the wall"),
    ("surface_mean(INNER)", "the mean von Mises stress over the bore"),
)
A = PRESSURE * INNER ** 2 / (OUTER ** 2 - INNER ** 2)
B = PRESSURE * INNER ** 2 * OUTER ** 2 / (OUTER ** 2 - INNER ** 2)


def von_mises(r):
    return math.sqrt(A * A + 3 * B * B / r ** 4)


def displacement(x, y, z):
    """The size of Lame's displacement, with the base of the deck held at z = 0."""
    r = math.hypot(x, y)
    radial = ((1 - POISSON) * A * r + (1 + POISSON) * B / r) / YOUNG
    axial = -2 * POISSON * A / YOUNG * (z + HALF)
    return math.hypot(radial, axial)


def spec_for():
    config = g4gen.default_config()
    config["volumes"] = [{
        "name": "Tube", "shape": "tube", "mother": "World", "unit": "mm",
        "params": {"rmin": INNER * 1000, "rmax": OUTER * 1000, "half_z": HALF * 1000},
        "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "mm", "material": "G4_Fe"}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Tube"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Iron"), 1)], density=7.85)
    spec.regions["Tube"].temperature = 293.15
    return spec


def study(goals=None):
    made = g4study.Study("Three numbers of one von Mises field in a pressurised tube")
    made.goals = goals if goals is not None else [
        g4study.Goal(ask=ask, quantity="stress_vm", where=["Tube"], reduce=how)
        for how, ask in GOALS]
    made.engine_uses = [g4study.EngineUse(
        "fem", usage="per_step", produces=["stress_vm", "displacement"],
        params={"config": "examples/engines/tube.json",
                "workdir": "tests/calculix_validation"},
        why="The stress at every node of the deck's own mesh.")]
    made.open.append(g4study.Open(question="What pressure is in the bore?",
                                  quantity="pressure", where="Tube",
                                  answer=PRESSURE))
    made.schedule.update(t_end=1, dt=1)
    return made


def containing_tetrahedron(mesh, point):
    """(corner indices, barycentric weights) of the cell holding a point."""
    pts = mesh.points
    for cell in mesh.cells:
        a, b, c, d = (pts[i] for i in cell)
        m = [[b[k] - a[k], c[k] - a[k], d[k] - a[k]] for k in range(3)]
        det = (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
               - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
               + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
        if det == 0:
            continue
        rhs = [point[k] - a[k] for k in range(3)]
        weights = []
        for column in range(3):
            swapped = [row[:] for row in m]
            for k in range(3):
                swapped[k][column] = rhs[k]
            weights.append((swapped[0][0] * (swapped[1][1] * swapped[2][2] - swapped[1][2] * swapped[2][1])
                            - swapped[0][1] * (swapped[1][0] * swapped[2][2] - swapped[1][2] * swapped[2][0])
                            + swapped[0][2] * (swapped[1][0] * swapped[2][1] - swapped[1][1] * swapped[2][0])) / det)
        full = [1.0 - sum(weights)] + weights
        if min(full) >= -1e-12:
            return cell, full
    return None, None


def main():
    os.chdir(ROOT)
    usable, why = g4mapping.available()
    if not usable:
        raise SystemExit(f"not runnable here: preCICE is not reachable: {why}")
    spec = spec_for()

    # -- a goal that names no number is refused ------------------------------
    silent = g4compile.compile_study(
        study([g4study.Goal(quantity="stress_vm", where=["Tube"])]), spec)
    complaint = " ".join(silent.problems)
    assert "does not say which number" in complaint, silent.problems
    print("PASS: a goal on the von Mises field that names no number is refused:")
    print(f"      {complaint[:150]}...")

    # -- the choice, in the file ---------------------------------------------
    study().save(STUDY_FILE, spec)
    text = STUDY_FILE.read_text(encoding="utf-8")
    for how, _ask in GOALS:
        assert f'"reduce": "{how}"' in text, how
    print(f"PASS: {STUDY_FILE.name} records each number in plain text: "
          + ", ".join(f'"reduce": "{how}"' for how, _a in GOALS))

    opened = g4study.Study.load(STUDY_FILE)
    plan = g4compile.compile_study(opened, opened.spec())
    assert plan.wired(), plan.problems
    if plan.unavailable:
        raise SystemExit("not runnable here: " + "; ".join(plan.unavailable))
    engine = next(iter(plan.engines.values()))
    field_port = mesh_port_name("stress_vm", "Tube")
    for goal in opened.goals:
        block = g4reduce.block_name(goal.quantity, "Tube", goal.reduce)
        wire = plan.model.connection_into(block, "in")
        assert wire is not None and (wire.src, wire.src_port) == (engine.name, field_port), wire
    print(f"PASS: reopened and compiled, each goal is a reduction block wired to "
          f"{engine.name}.{field_port}")

    started = time.time()
    result = plan.run()
    print(f"      ran in {time.time() - started:.1f} s")

    # -- the path ------------------------------------------------------------
    folder = Path(next(line for line in engine.log_lines if "artifacts:" in line)
                  .split("artifacts:")[1].strip())
    deck = (folder / "job.inp").read_text(encoding="utf-8").splitlines()
    loaded = deck[deck.index("*DSLOAD") + 1].split(",")
    assert loaded[0].strip() == "INNER" and float(loaded[2]) == PRESSURE, loaded
    print(f"PASS: the deck CalculiX ran ({folder.name}) loads the bore with the "
          f"study's {float(loaded[2]):g} Pa")
    field = result.field_series(f"{engine.name}.{field_port}")[-1][1]
    mesh = field.mesh
    print(f"PASS: the field came back whole: {len(field.values)} nodes of "
          f"{len(mesh.cells)} tetrahedra ({mesh.name}), faces "
          f"{', '.join(sorted(mesh.faces))}")
    number = result.final(f"{engine.name}.stress_vm@Tube")
    assert abs(number - field.reduce()) <= 1e-9 * number, (number, field.reduce())
    print(f"PASS: the engine's own number is the field's mean by volume, "
          f"{number:.6g} Pa, made from the field and not in the bridge")

    answers = {goal.reduce: g4studytypes.goal_value(result, goal) for goal in opened.goals}
    largest, probe_spec, bore_spec = (how for how, _a in GOALS)
    largest, probed, bore = answers[largest], answers[probe_spec], answers[bore_spec]
    assert largest == max(field.values), (largest, max(field.values))
    cell, weights = containing_tetrahedron(mesh, PROBE)
    assert cell is not None, "the probe is inside no tetrahedron"
    linear = math.fsum(w * field.values[i] for w, i in zip(weights, cell))
    assert abs(probed - linear) <= 1e-9 * abs(linear), (probed, linear)
    weights_on_bore = mesh.facet_weights("INNER")
    by_area = (math.fsum(field.values[i] * w for i, w in weights_on_bore.items())
               / math.fsum(weights_on_bore.values()))
    assert abs(bore - by_area) <= 1e-12 * abs(by_area), (bore, by_area)
    print(f"PASS: the largest is the field's largest node exactly; the probe is "
          f"linear interpolation inside tetrahedron {mesh.cells.index(tuple(cell))} "
          f"to {abs(probed / linear - 1):.1e}, recomputed here; the bore's mean "
          f"is its nodes weighed by area to {abs(bore / by_area - 1):.1e}")

    # -- the numbers ---------------------------------------------------------
    at_bore, mid_wall = von_mises(INNER), von_mises(MID)
    print("\n      three numbers of one field, against Lame:")
    for label, value, exact in (("largest value", largest, at_bore),
                                ("probe mid-wall", probed, mid_wall),
                                ("mean over the bore", bore, at_bore)):
        print(f"        {label:20s} {value:.6g} Pa   Lame {exact:.6g}   "
              f"{(value / exact - 1) * 100:+.2f} %")
    assert abs(probed / mid_wall - 1) < 0.01, probed / mid_wall
    assert abs(largest / at_bore - 1) < 0.03, largest / at_bore
    assert abs(bore / at_bore - 1) < 0.06, bore / at_bore
    print(f"PASS: the probe is Lame's stress mid-wall to "
          f"{abs(probed / mid_wall - 1) * 100:.2f} %; the largest value is "
          f"{largest / probed:.2f} times it, where Lame says {at_bore / mid_wall:.2f}")
    print(f"      the bore reads {abs(bore / at_bore - 1) * 100:.1f} % low: nodal "
          f"stresses are averaged over the tetrahedra around each node, all of "
          f"them further out where the stress is lower")

    steps = 20000
    width = (OUTER - INNER) / steps
    exact_mean = (math.fsum(von_mises(INNER + (i + .5) * width) * (INNER + (i + .5) * width)
                            for i in range(steps)) * width / ((OUTER ** 2 - INNER ** 2) / 2))
    assert abs(field.reduce() / exact_mean - 1) < 0.005, field.reduce() / exact_mean
    moved = result.field_series(
        f"{engine.name}.{mesh_port_name('displacement', 'Tube')}")[-1][1]
    worst = max(abs(v / displacement(*p) - 1) for p, v in zip(moved.mesh.points, moved.values))
    assert worst < 0.01, worst
    print(f"PASS: the volume mean is Lame's to {abs(field.reduce() / exact_mean - 1) * 100:.2f} %, "
          f"and the displacement at all {len(moved.values)} nodes to "
          f"{worst * 100:.2f} % at worst")
    g4mapping.close_all()
    print("\nOne CalculiX field, three numbers a study named - and the file says "
          "which,\nwhere anybody opening it can read it.")


if __name__ == "__main__":
    main()
