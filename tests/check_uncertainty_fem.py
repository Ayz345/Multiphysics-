"""
An uncertainty study through a real bridge: the pellet's conductivity uncertain, every trial meshed and solved by
meshfem with the app's own finite-element backend, against what 1/k makes exact.

Stage B5, P-5 (Gate's ruling of 7 December 2026, R-654 to R-659). The pellet is `check_fem_study.py`'s:

    examples/engines/meshfem_fem_study.json

through `meshfem_fem.json`, which holds the rim at a stated temperature, leaves the ends adiabatic and states one
conductivity. The study's power is fixed, so the steady problem is linear: every node's rise over the held rim is
(P / k) times a shape of the mesh alone, and on one mesh the rise at any k is the rise at a reference k scaled by
k_ref / k. That makes the distribution of the rise under a stated distribution of k exact, given one reference
solve - which nobody here chose:

    k ~ U(a, b):  E[rise] = rise_ref k_ref ln(b/a) / (b - a)
                  the p-quantile of the rise = rise_ref k_ref / (the (1 - p)-quantile of k)

What is checked (ROADMAP.md, stage B5, Done when (4)):

  1  every trial       its rise at the hottest node and its volume mean are the reference's scaled as k_ref / k,
                       to 1e-9 relative (the solve is direct, so to rounding), on the reference's own mesh
                       (the same node count and fingerprint)
  2  the mean          the ensemble's mean within two of its own standard errors of the exact mean
  3  the percentiles   the exact q05 and q95 inside the study's own 95 % intervals on them
  4  stated beside     the reference solve's mesh error against the closed form, as check_fem_study.py bounds it
                       (l.144-146: a fraction of the CENTRE rise), not folded into 1 to 3

The standard error and the intervals are the uncertainty study's own (g4studytypes.py: s / sqrt(n), and the
binomial order-statistic interval), formulas for independent draws, and the draws here are a Latin hypercube's,
which are not: what runs is the iid formula on a Latin hypercube, conservative for the mean (the study says so
in its own summary). Each estimate's distance from the exact value is printed in those units.

The study and its connection are found from this file's own place, not the working folder, and its trials write
into a temporary folder of its own outside the tree. Needs gmsh and scikit-fem, and the worker Python the
connection names; without them the check says it is not runnable here.

    python tests/check_uncertainty_fem.py
"""
import json
import math
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4compile                                          # noqa: E402
import g4engine                                           # noqa: E402
import g4study                                            # noqa: E402
import g4studytypes                                       # noqa: E402
from g4system import mesh_port_name                       # noqa: E402

STUDY = ROOT / "examples/engines/meshfem_fem_study.json"
CONNECTION = ROOT / "examples/engines/meshfem_fem.json"
TARGET = "engines.meshfem.params.conductivity"
LOW, HIGH = 2.0, 4.0            # the conductivity's range, in the closed form's units (W, m, K)
REFERENCE = 3.0                 # the reference solve's conductivity
SAMPLES = 128
TRIAL_TOLERANCE = 1e-9
RADIUS, HALF_HEIGHT, POWER = 0.0041, 0.0063, 250.0     # check_fem_study.py l.56-57
FIELD = mesh_port_name("temperature", "Fuel")


def scaled(k):
    """The rise at conductivity k, as a multiple of the reference solve's."""
    return REFERENCE / k


# E[scaled(k)] for k ~ U(LOW, HIGH).
MEAN_SCALE = REFERENCE * math.log(HIGH / LOW) / (HIGH - LOW)


def opened(folder):
    """The saved study, its connection named from this tree and its files sent to `folder`."""
    study = g4study.Study.load(str(STUDY))
    use = g4studytypes._engine_use(study, "meshfem")
    use.params["config"] = str(CONNECTION)
    use.params["workdir"] = folder
    return study


def solved(result):
    """(hottest, volume mean, mesh) of a run's temperature field on the pellet."""
    names = [name for name in result.field_names() if name.endswith(FIELD)]
    assert len(names) == 1, names
    field = result.field_series(names[0])[-1][1]
    return max(field.values), field.reduce(), field.mesh


def main():
    for module in ("gmsh", "skfem"):
        try:
            __import__(module)
        except ImportError:
            print(f"not runnable here: {module} is not installed in {sys.executable}")
            return 0
    adapter = g4engine.make_adapter("meshfem", "probe", {"config": str(CONNECTION)})
    usable, why = adapter.available()
    if not usable:
        print(f"not runnable here: {why}")
        return 0
    connection = json.loads(CONNECTION.read_text(encoding="utf-8"))
    assert connection["backend"] == "g4fem", connection
    surface = float(connection["boundary"]["Fuel"]["side"])
    failures = []

    def judge(ok, passed, failed):
        print(f"PASS: {passed}" if ok else f"FAIL: {failed}")
        if not ok:
            failures.append(failed)

    with tempfile.TemporaryDirectory(prefix="uncertainty_fem_") as folder:
        assert not Path(folder).resolve().is_relative_to(ROOT), folder

        # -- the reference solve -------------------------------------------------
        # Compiled and run the way check_fem_study.py runs the same file (l.67-74).
        reference = opened(folder)
        assert g4studytypes.apply_assignment(reference, TARGET, REFERENCE)
        plan = g4compile.compile_study(reference, reference.spec())
        assert plan.wired(), "; ".join(plan.problems + plan.unavailable)
        started = time.time()
        hottest, mean, mesh = solved(plan.run())
        rise = {"hottest node": hottest - surface, "volume mean": mean - surface}
        print(f"the reference solve at k = {REFERENCE:g}, in {time.time() - started:.1f} s: hottest node "
              f"{hottest:.4f} K, volume mean {mean:.4f} K over the held {surface:g} K, on {len(mesh.points)} "
              f"nodes and {len(mesh.cells)} tetrahedra")

        # -- the ensemble ----------------------------------------------------------
        study = opened(folder)
        study.study_type = "uncertainty"
        study.samples = SAMPLES
        study.vary = [g4study.Vary(target=TARGET, kind="uniform", low=LOW, high=HIGH)]
        study.schedule["workers"] = 1
        started = time.time()
        ensemble = g4studytypes.run_study(study, study.spec())
        wall = time.time() - started
        done = [trial for trial in ensemble.runs if trial.ok()]
        print(f"an uncertainty study, k ~ U({LOW:g}, {HIGH:g}) on {TARGET}: {len(done)} of {SAMPLES} trials "
              f"solved in {wall:.1f} s ({wall / max(len(done), 1):.2f} s a trial)")
        assert len(done) == SAMPLES == len(ensemble.runs), ensemble.describe()
        answer = ensemble.answer or {}
        assert answer.get("status") == "complete", answer

    # -- 1: every trial is the reference scaled as k_ref / k -------------------------
    worst = {name: (0.0, None) for name in rise}
    other_mesh = []
    for trial in done:
        k = trial.assignments[TARGET]
        t_hottest, t_mean, t_mesh = solved(trial.result)
        for name, value in (("hottest node", t_hottest - surface), ("volume mean", t_mean - surface)):
            miss = abs(value / (rise[name] * scaled(k)) - 1.0)
            if miss >= worst[name][0]:
                worst[name] = (miss, k)
        if len(t_mesh.points) != len(mesh.points) or t_mesh.fingerprint() != mesh.fingerprint():
            other_mesh.append((trial.label, k))
    judge(not other_mesh,
          f"all {len(done)} trials solved on the reference's own mesh ({len(mesh.points)} nodes, fingerprint "
          f"{mesh.fingerprint()})",
          f"{len(other_mesh)} trials meshed differently from the reference, first {other_mesh[:1]}")
    for name, (miss, k) in worst.items():
        judge(miss <= TRIAL_TOLERANCE,
              f"every trial's {name} rise is the reference's scaled as k_ref / k: worst relative miss {miss:.2e} "
              f"(at k = {k!r}), within {TRIAL_TOLERANCE:g}",
              f"a trial's {name} rise is not the reference's scaled as k_ref / k: worst relative miss {miss:.3e} "
              f"at k = {k!r}, over {TRIAL_TOLERANCE:g}")

    # -- 2 and 3: the ensemble against the exact distribution -------------------------
    for goal, report in zip(study.goals, answer["goals"]):
        name = {"max": "hottest node", "volume_mean": "volume mean"}[goal.reduce]
        stats = report["statistics"]
        exact_mean = surface + rise[name] * MEAN_SCALE
        exact = {"q05": surface + rise[name] * scaled(LOW + 0.95 * (HIGH - LOW)),
                 "q95": surface + rise[name] * scaled(LOW + 0.05 * (HIGH - LOW))}
        error = stats["mean_standard_error"]
        margin = (stats["mean"] - exact_mean) / error
        judge(abs(stats["mean"] - exact_mean) <= 2 * error,
              f"{name}: the ensemble's mean {stats['mean']:.4f} K against the exact {exact_mean:.4f} K, "
              f"{margin:+.3f} of its standard errors ({error:.4g} K; two allowed)",
              f"{name}: the ensemble's mean {stats['mean']:.4f} K is {margin:+.3f} of its standard errors "
              f"({error:.4g} K) from the exact {exact_mean:.4f} K; two allowed")
        for quantile in ("q05", "q95"):
            interval = stats[f"{quantile}_interval"]
            estimate = stats[f"empirical_{quantile}"]
            assert interval is not None, (name, quantile)
            # The interval's half width over 1.96 is the estimate's standard error the interval implies.
            implied = (interval["high"] - interval["low"]) / (2 * 1.959963984540054)
            inside = interval["low"] <= exact[quantile] <= interval["high"]
            judge(inside,
                  f"{name}: the exact {quantile} {exact[quantile]:.4f} K is inside the study's 95 % interval "
                  f"{interval['low']:.4f} to {interval['high']:.4f} K (ranks {interval['ranks']}, coverage "
                  f"{interval['coverage']:.4f}); the empirical {estimate:.4f} K is "
                  f"{(estimate - exact[quantile]) / implied:+.3f} of the interval's implied standard errors "
                  f"({implied:.4g} K) from it",
                  f"{name}: the exact {quantile} {exact[quantile]:.4f} K is outside the study's 95 % interval "
                  f"{interval['low']:.4f} to {interval['high']:.4f} K; the empirical {estimate:.4f} K is "
                  f"{(estimate - exact[quantile]) / implied:+.3f} of its implied standard errors from it")

    # -- 4: the reference solve against the closed form, stated beside -------------------
    # The closed form's centre rise q''' R^2 / 4k and volume-mean rise q''' R^2 / 8k, at the reference's k.
    density = POWER / (math.pi * RADIUS ** 2 * 2 * HALF_HEIGHT)
    centre_rise = density * RADIUS ** 2 / (4 * REFERENCE)
    mean_rise = density * RADIUS ** 2 / (8 * REFERENCE)
    hottest_off = rise["hottest node"] - centre_rise
    mean_off = rise["volume mean"] - mean_rise
    print(f"      beside, not folded in - the mesh, not the sampling: the reference solve against the closed form "
          f"T(r) = T_s + q'''(R^2 - r^2)/4k at k = {REFERENCE:g}, each percentage of the CENTRE rise "
          f"{centre_rise:.4f} K (check_fem_study.py l.144), as l.145-146 bound them: hottest node "
          f"{hottest_off / centre_rise * 100:+.3f} % (3 % is fem_study's bound, l.145), volume mean "
          f"{mean_off / centre_rise * 100:+.3f} % (2 %, l.146); of its own rise {mean_rise:.4f} K the volume mean is {mean_off / mean_rise * 100:+.3f} %")

    if failures:
        print(f"\n{len(failures)} of the checks above failed")
        return 1
    print("\nAn uncertainty study through meshfem / g4fem gives the distribution 1/k makes exact: every trial "
          "the reference scaled, the mean within its standard errors, both tails inside their intervals.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
