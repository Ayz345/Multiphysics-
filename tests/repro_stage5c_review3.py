"""
Probes for the review of stage 5c, milestone 2 (commit a1dbb93): study 28
checked with its solvers, and C6.

    python tests/repro_stage5c_review3.py            # no solver: sections 1-2
    python tests/repro_stage5c_review3.py --solvers  # also section 3: runs
                                                     # tests/check_coupled_study.py
                                                     # once, recorded (heavy: WSL,
                                                     # OpenMC, preCICE, CalculiX)

Each probe prints what the code does and keeps going when the code refuses.
Nothing here asserts.

  1. A goal on k_eff that names a body - the godiva and pincell examples' only
     goal - is compiled without a problem and can never be answered.
  2. The order the coupling loop asks study 28's two engines in, and what the
     first one is handed.
  3. With --solvers: the check itself, run unchanged, with every bridge call
     recorded a second time, and then what the check does not print - the
     scale each scaled-consistent carry needed, where the hottest node is for
     each seed, and how the hottest node compares with the axis probe.
"""

import math
import os
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.chdir(ROOT)

import g4compile        # noqa: E402
import g4native         # noqa: E402
import g4study          # noqa: E402
import g4studytypes     # noqa: E402
import g4system         # noqa: E402

print(f"tree: {ROOT}")


def attempt(label, fn):
    print(f"\n--- {label}")
    try:
        fn()
    except BaseException as e:                     # a refusal is an outcome
        if isinstance(e, KeyboardInterrupt):
            raise
        print(f"    REFUSED/RAISED: {type(e).__name__}: {e}")
        if os.environ.get("TRACE"):
            traceback.print_exc()


# ---------------------------------------------------------------------------
# 1. A goal on a global quantity that names a body
# ---------------------------------------------------------------------------

def global_goals():
    for path in ("examples/engines/godiva_study.json",
                 "examples/engines/pincell_study.json"):
        study = g4study.Study.load(path)
        plan = g4compile.compile_study(study, study.spec())
        names = plan.model.signal_names()
        result = g4system.Result(names)
        result.record(0.0, {n: 1.0 for n in names})
        result.record(1.0, {n: 1.1 for n in names})
        for goal in study.goals:
            print(f"    {os.path.basename(path)}: goal {goal.quantity} in "
                  f"{goal.where}; compile problems {plan.problems}; k is "
                  f"recorded as {[n for n in names if 'k_eff' in n]}; the goal's "
                  f"answer from a result holding it: "
                  f"{g4studytypes.goal_value(result, goal)!r}")


attempt("1. a k_eff goal that names a body", global_goals)


# ---------------------------------------------------------------------------
# 2. The order the loop asks the engines in
# ---------------------------------------------------------------------------

def loop_order():
    study = g4study.Study.load("studies/28_coupled_pin.json")
    plan = g4compile.compile_study(study, study.spec())
    model = plan.model
    initial = [n for n in model.blocks if model.blocks[n].is_initial()]
    groups = model._exchange_groups(initial)
    print(f"    groups asked before the clock, in order: {groups}")
    first = groups[0][0] if groups and groups[0] else None
    if first:
        block = model.blocks[first]
        defaults = {f"{n}.{p.name}": g4system.RANKS[p.rank].default(p)
                    for n in initial for p in model.blocks[n].output_specs()}
        handed = {spec.name: defaults.get(
                      f"{model.connection_into(first, spec.name).src}."
                      f"{model.connection_into(first, spec.name).src_port}")
                  for spec in block.input_specs()
                  if model.connection_into(first, spec.name) is not None}
        print(f"    so {first} is asked first, and in the first sweep is "
              f"handed its partner's defaults: {handed}")
        print("    (a temperature of 0.0 reaches OpenMC's worker as "
              "positive(0.0), which raises; study 28 is safe because "
              "'meshfem' sorts before 'openmc')")


attempt("2. study 28's loop order", loop_order)


# ---------------------------------------------------------------------------
# 3. The check, run once, recorded
# ---------------------------------------------------------------------------

class Tap:
    def __init__(self):
        self.calls = []

    def wrap(self, cls):
        from unittest.mock import patch
        original = cls.evaluate
        tap = self

        def evaluate(adapter, request, ctx=None):
            response = original(adapter, request, ctx)
            tap.calls.append((cls.ID, request, response, time.time()))
            return response
        return patch.object(cls, "evaluate", evaluate)


def hottest(field):
    index = max(range(len(field.values)), key=lambda i: field.values[i])
    x, y, z = field.mesh.points[index]
    return field.values[index], (x * 100, y * 100, z * 100)


def near_axis(field, z_cm, radius_cm=0.03, band_cm=0.6):
    found = [(field.values[i], p[2] * 100) for i, p in enumerate(field.mesh.points)
             if math.hypot(p[0], p[1]) * 100 <= radius_cm
             and abs(p[2] * 100 - z_cm) <= band_cm]
    return sorted(found, key=lambda v: abs(v[1] - z_cm))[:3]


def slices(field, n=40, half_cm=20.0):
    sums = [0.0] * n
    for value, point in zip(field.values, field.mesh.points):
        z = point[2] * 100
        k = min(max(int((z + half_cm) // (2 * half_cm / n)), 0), n - 1)
        sums[k] += value
    return sums


def with_solvers():
    import check_coupled_study as check
    tap = Tap()
    began = time.time()
    with tap.wrap(g4native.OpenMCAdapter), tap.wrap(g4native.MeshedHeatAdapter):
        try:
            code = check.main()
            print(f"\n    check_coupled_study.main() returned {code} after "
                  f"{time.time() - began:.0f} s")
        except BaseException as e:
            print(f"\n    check_coupled_study.main() RAISED after "
                  f"{time.time() - began:.0f} s: {type(e).__name__}: {e}")
    omc = [c for c in tap.calls if c[0] == "openmc"]
    fem = [c for c in tap.calls if c[0] == "meshfem"]
    print(f"    recorded: {len(omc)} OpenMC runs, {len(fem)} meshfem solves")

    print("    each carry of the heat onto meshfem's nodes:")
    for i, (_id, request, _response, _t) in enumerate(fem):
        carried = (request.mesh_fields.get("heat_source") or {}).get("Fuel")
        if carried is None:
            print(f"      solve {i + 1}: no heat on a mesh")
            continue
        transfer = dict(carried.transfer or {})
        print(f"      solve {i + 1}: {math.fsum(carried.values):.6f} W; "
              f"residual {transfer.get('residual')}, scale "
              f"{transfer.get('scale')}")

    # The runs come in the order main, second seed, CalculiX whole study (the
    # direct CalculiX comparison calls the adapter outside the tap's class
    # patch only if it makes a new adapter - it does, same class).
    fields = [(i, r.mesh_fields[("temperature", "Fuel")])
              for i, (_id, _q, r, _t) in enumerate(fem)
              if ("temperature", "Fuel") in r.mesh_fields]
    print("    the hottest node of each solve, and the nodes on the axis at "
          "z = 0:")
    for i, field in fields:
        value, where = hottest(field)
        axis = near_axis(field, 0.0)
        print(f"      solve {i + 1}: hottest {value:.2f} K at (x, y, z) = "
              f"({where[0]:.3f}, {where[1]:.3f}, {where[2]:.2f}) cm; on the "
              f"axis near z = 0: "
              + ", ".join(f"{v:.2f} K at z {z:+.2f}" for v, z in axis))

    heats = [r.mesh_fields[("heat_source", "Fuel")] for _id, _q, r, _t in omc
             if ("heat_source", "Fuel") in r.mesh_fields]
    if len(heats) >= 2:
        print("    OpenMC's heat per 1 cm slice, the middle ten, for each run "
              "(W):")
        for k, heat in enumerate(heats):
            s = slices(heat)
            print(f"      run {k + 1}: total {math.fsum(s):.3f}; "
                  + " ".join(f"{v:.2f}" for v in s[15:25]))


if "--solvers" in sys.argv:
    attempt("3. check_coupled_study, run once and recorded", with_solvers)
else:
    print("\n--- 3. skipped: pass --solvers to run the check (heavy)")

print("\nDONE")
