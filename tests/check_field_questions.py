"""
Where, how much and how long, asked of real solvers' fields (roadmap stage 7,
milestone 2) - the done-when's clauses, each against a closed form.

    python tests/check_field_questions.py

1. Where is the largest von Mises stress in a pressurised tube? CalculiX on
   Lame's tube (make_tube_case.py), at its shipped element size and at twice
   it: at the bore, r = a, within one element - a node of the mesh's own.
2. How much of the tube is over a limit? Lame's von Mises falls with the
   radius, so the tube over 1.5 p is r < r*, with r*^4 = 3 B^2 / (v^2 - A^2),
   a share (r*^2 - a^2) / (b^2 - a^2) of the body. At both sizes the closed
   form lies inside the bracket the answer carries - [cells wholly over, cells
   partly over] - and the bracket narrows with the mesh; the miss of the
   estimate is said with its sign.
3. How long was a surface too hot? meshfem, g4fem solving, on a slab: face
   x- held at 900 K, face x+ open, the other faces open, heated uniformly by a
   power that ramps (heat_load.profile). Solved steady at every step - a
   quasi-steady series, nothing here solves a 3-D body transiently - so the
   open face's temperature is 900 + (P(t)/V) L^2 / (2 k) in closed form, and
   the time it stood above melt_generic's 1700 K is exact in closed form; at
   two ramp rates.
4. converge refines a spatial knob that means something: meshfem's mesh_size
   on the pellet, a goal on its largest temperature (closed form
   900 + P / (4 pi k H) at the axis): the level's size is the mesh's nodes, the
   estimate says the space was refined, and the largest value is on the axis.
"""

import json
import math
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "examples" / "engines")]
os.chdir(ROOT)

import g4blocks                                            # noqa: E402,F401
import g4catalog                                           # noqa: E402
import g4compile                                           # noqa: E402
import g4gen                                               # noqa: E402
import g4molecule                                          # noqa: E402
import g4regions                                           # noqa: E402
import g4study                                             # noqa: E402
import g4studytypes                                        # noqa: E402
import check_calculix_field as lame                        # noqa: E402

failures = []


def check(ok, text):
    print(("   ok    " if ok else "   FAIL  ") + text)
    if not ok:
        failures.append(text)


def answered(result, goal, region):
    """(the goal's number, {beside}) at the end of the run."""
    name = g4studytypes.goal_signal(result, goal, region)
    base = name[:-len(".out")]
    beside = {port: result.final(f"{base}.{port}")
              for port in ("at_x", "at_y", "at_z", "ties", "low", "high")
              if f"{base}.{port}" in result.data}
    return result.final(name), beside


# ---------------------------------------------------------------------------
# 1 and 2: CalculiX on Lame's tube, at two element sizes

import make_tube_case                                      # noqa: E402

LIMIT = 1.5 * lame.PRESSURE
R_STAR = (3 * lame.B ** 2 / (LIMIT ** 2 - lame.A ** 2)) ** 0.25
SHARE = (R_STAR ** 2 - lame.INNER ** 2) / (lame.OUTER ** 2 - lame.INNER ** 2)
print(f"Lame's tube: von Mises {lame.von_mises(lame.INNER):.4g} Pa at the bore, "
      f"over {LIMIT:.4g} Pa for r < {R_STAR * 1000:.4f} mm - a share {SHARE:.6f}")

peak = g4study.Goal(ask="where the largest von Mises stress is",
                    quantity="stress_vm", where=["Tube"], reduce="max")
share = g4study.Goal(ask="how much of the tube is over 1.5 p",
                     quantity="stress_vm", where=["Tube"],
                     reduce=f"fraction_above({LIMIT:.12g} Pa)")
widths, misses = {}, {}
coarse = Path(tempfile.mkdtemp(prefix="tube_coarse_"))
make_tube_case.main(folder=coarse, size=2 * make_tube_case.SIZE,
                    executable=str(ROOT / "tools" / "solvers" / "calculix" / "ccx_static.exe"))
for label, config, size in (("shipped", "examples/engines/tube.json", make_tube_case.SIZE),
                            ("twice as coarse", str(coarse / "tube.json"),
                             2 * make_tube_case.SIZE)):
    made = lame.study([peak, share])
    made.engine_uses[0].params["config"] = config
    plan = g4compile.compile_study(made, lame.spec_for())
    if not plan.ready():
        check(False, f"{label}: the tube does not compile: "
                     f"{(plan.problems + plan.unavailable)[:1]}")
        continue
    result = plan.run()
    largest, where = answered(result, peak, "Tube")
    radius = math.hypot(where["at_x"], where["at_y"])
    print(f"  {label} ({size * 1000:g} mm): largest {largest:.5g} Pa at r = "
          f"{radius * 1000:.4f} mm (Lame's {lame.von_mises(lame.INNER):.5g} at "
          f"{lame.INNER * 1000:g} mm), held at {int(where['ties'])} place(s)")
    check(abs(radius - lame.INNER) <= size,
          f"{label}: the largest value is at the bore, within one element "
          f"({abs(radius - lame.INNER) * 1000:.4f} mm off)")
    got, bracket = answered(result, share, "Tube")
    low, high = bracket["low"], bracket["high"]
    widths[label], misses[label] = high - low, got - SHARE
    print(f"  {label}: share over the limit {got:.6f}, bracket [{low:.6f}, "
          f"{high:.6f}], Lame {SHARE:.6f}; the estimate misses by "
          f"{got - SHARE:+.6f}")
    check(low <= SHARE <= high,
          f"{label}: Lame's share lies inside the bracket")
if len(widths) == 2:
    ratio = widths["shipped"] / widths["twice as coarse"]
    print(f"  the bracket's width: {widths['twice as coarse']:.6f} -> "
          f"{widths['shipped']:.6f}, a ratio of {ratio:.3f} for half the element")
    check(ratio < 0.7, "the bracket narrows as the mesh does - near half")
    print(f"  the miss: {misses['twice as coarse']:+.6f} -> {misses['shipped']:+.6f}"
          f" ({'smaller' if abs(misses['shipped']) < abs(misses['twice as coarse']) else 'NOT smaller'})")


# ---------------------------------------------------------------------------
# 3: a surface too hot, meshfem on a slab heated by a ramp

HALF_X, HALF_Y = 0.005, 0.010          # m: 1 cm thick, 2 cm by 2 cm across
CONDUCTIVITY, HELD = 3.0, 900.0         # W/m/K, K on face x-
POWER, END, STEP = 400.0, 150.0, 10.0   # W at the top of the ramp, s, s
THICK, VOLUME = 2 * HALF_X, 2 * HALF_X * (2 * HALF_Y) ** 2
MELT = g4catalog.criterion("melt_generic")


def open_face(power):
    """The open face's temperature under a uniform power, steady."""
    return HELD + power / VOLUME * THICK ** 2 / (2 * CONDUCTIVITY)


def slab_study(width):
    """The shipped example, its ramp over `width` seconds."""
    made = g4study.Study.load(str(ROOT / "examples" / "engines" / "slab_too_hot_study.json"))
    made.domains[0].params["width"] = width
    return made, made.spec()


crossing_power = (MELT.value - HELD) * VOLUME * 2 * CONDUCTIVITY / THICK ** 2
print(f"\nthe slab: its open face reaches {MELT.value:g} K at {crossing_power:.4g} W")
# Three ramps: two that cross early, and one whose crossing falls inside the
# last step (Gate on milestone 2) - after the last answer, at t = 140 s.
for width in (100.0, 200.0, 300.0):
    made, spec = slab_study(width)
    plan = g4compile.compile_study(made, spec)
    if not plan.ready():
        check(False, f"ramp over {width:g} s: the slab does not compile: "
                     f"{(plan.problems + plan.unavailable)[:1]}")
        continue
    result = plan.run()
    goal = made.goals[0]
    name = g4studytypes.goal_signal(result, goal, "Slab")
    measured = g4studytypes.time_beyond(result, name, MELT)
    series = result.series(name)

    def power(at):
        return min(POWER, POWER * at / width)
    # A per_step engine answers at the start of each step, from that moment's
    # heat, and nothing is called at the clock's end: the last sample holds
    # the last step's answer, and the run says from when (`Result.held`).
    # Each answered sample against the closed form at its own heat; the miss
    # is the mesh's, a share of the rise.
    held = result.held.get(name)
    misses = [(series[i] - open_face(power(at))) / (open_face(power(at)) - HELD)
              for i, at in enumerate(result.t[:-1]) if power(at) > 0]
    worst = max(misses, key=abs)
    # The time above counts up to the last answer and no further (the rule,
    # said beside the answer): the closed form on that span, and what the
    # span leaves out.
    crossing = width * crossing_power / POWER
    exact = max(0.0, held - crossing) if held is not None else END - crossing
    after = max(0.0, END - max(crossing, held)) if held is not None else 0.0
    words = dict(g4studytypes.goal_account(result, goal, "Slab"))
    above = next((text for key, text in words.items() if key.startswith("above")), "")
    print(f"  ramp over {width:g} s: worst miss of an answered sample {worst:+.3%} "
          f"of the rise; above {MELT.value:g} K for {measured:.4f} s up to the last "
          f"answer, closed form on that span {exact:.4f} s ({after:g} s above "
          f"after it, not counted); the answer says: {above}")
    check(abs(worst) < 0.005,
          f"ramp over {width:g} s: every answered sample within 0.5 % of the rise")
    check(held == result.t[-2] and series[-1] == series[-2],
          f"ramp over {width:g} s: the last sample holds the answer of t = "
          f"{result.t[-2]:g} s, and the run says so")
    check(abs(measured - exact) < 0.5,
          f"ramp over {width:g} s: the time above the limit within 0.5 s of the "
          f"closed form on the answered span ({measured - exact:+.4f} s)")
    check(f"the last answer is from t = {result.t[-2]:g} s, and the "
          f"{result.t[-1] - result.t[-2]:g} s after it are not counted" in above,
          f"ramp over {width:g} s: the answer says how long, and what it does not "
          f"count, in words")


# ---------------------------------------------------------------------------
# 4: converge on a spatial knob, the pellet's mesh size

example = ROOT / "examples" / "engines" / "meshfem_converge_study.json"
pellet = g4study.Study.load(str(example))
pellet.schedule["workers"] = 1
outcome = g4studytypes.run_study(pellet, pellet.spec())
done = [run for run in outcome.runs if run.ok()]
print(f"\nconverge on the pellet's mesh size: {len(done)} of {len(outcome.runs)} "
      f"levels ran")
described = outcome.describe()
for line in (described.splitlines() if isinstance(described, str) else described)[:30]:
    print("  " + str(line))
for run in outcome.runs:
    if not run.ok():
        print(f"  a level that did not run: {run.assignments} - {str(run.error)[:300]}")
check(len(done) == 3, "all three levels ran")
estimates = getattr(outcome, "estimates", [])
check(bool(estimates) and all(e.space() == "refined" for e in estimates),
      "the estimate says the space was refined: "
      + ", ".join(str(e.space()) for e in estimates))
import g4qualify                                           # noqa: E402
knob = g4qualify.knob_for("engines.meshfem.params.mesh_size", [0.0018, 0.0009, 0.00045])
nodes = [g4studytypes._size_of(run.result, knob, pellet) for run in done]
print(f"  the levels' sizes, the meshes' nodes: {nodes}")
check(nodes == sorted(nodes) and len(set(nodes)) == len(nodes),
      "each level is bigger than the last, by its mesh")
# The order is computed on the h each mesh made, not the h asked (stage 7,
# milestone 2's review, H1): the ladder's h is the meshes' volume per cell,
# to the third.
made = [g4studytypes._h_of(run.result, knob, pellet) for run in done]
ladder = estimates[0].ladders[0] if estimates and estimates[0].ladders else None
print(f"  h made {[round(h * 1e3, 4) for h in made]} mm, ratios "
      f"{[round(a / b, 3) for a, b in zip(made, made[1:])]}; the ladder's h "
      f"{[round(h * 1e3, 4) for h in ladder.h] if ladder else None} mm, "
      f"order {ladder.order if ladder else None}")
check(ladder is not None and ladder.h_measured and ladder.h == made,
      "the ladder's order is on the h of the meshes made")
# The closed form on the axis: a cylinder heated uniformly, its rim held, its
# ends adiabatic - 900 + P / (4 pi k H) (make_studies.meshed_pellet_in_process:
# 250 W, k 3 W/m/K, H 12.6 mm).
AXIS = 900.0 + 250.0 / (4 * math.pi * 3.0 * 0.0126)
goal = pellet.goals[0]
values = [g4studytypes.goal_value(run.result, goal, ["Fuel"]) for run in done]
misses = [v - AXIS for v in values]
print(f"  the largest temperature by level {[round(v, 2) for v in values]}; "
      f"the axis in closed form {AXIS:.2f} K; misses {[round(m, 2) for m in misses]}")
check(all(abs(b) < abs(a) for a, b in zip(misses, misses[1:])),
      "each finer level is closer to the closed form on the axis")
# Whatever the verdict, the band the study states holds the closed form
# (Gate on milestone 2's review: the acceptance that matters).
stated = estimates[0] if estimates else None
verdict = ("asymptotic" if ladder is not None and ladder.asymptotic()
           else "not asymptotic")
print(f"  the study states {stated.value:.6g} +/- {stated.discretisation:.4g} K "
      f"[{stated.value - stated.discretisation:.6g}, "
      f"{stated.value + stated.discretisation:.6g}]; the ladder is {verdict}"
      if stated is not None and stated.discretisation is not None else
      "  the study states no band")
check(stated is not None and stated.discretisation is not None
      and abs(stated.value - AXIS) <= stated.discretisation,
      f"the closed form {AXIS:.2f} K lies inside the band the study states")
finest = done[-1].result
base = g4studytypes.goal_signal(finest, goal, "Fuel")[:-len(".out")]
off_axis = math.hypot(finest.final(base + ".at_x"), finest.final(base + ".at_y"))
check(off_axis < 0.00045, f"the largest value is on the axis, within one element "
                         f"of the finest mesh ({off_axis * 1e3:.4f} mm off)")

print()
print("FIELD QUESTIONS ANSWERED BY THE SOLVERS" if not failures else
      f"FAILED: {len(failures)} of the checks above")
sys.exit(1 if failures else 0)
