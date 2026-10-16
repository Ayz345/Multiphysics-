"""
A loop that circulates because one leg is hot, through an FMU nobody here wrote the equations of (stage 7b, M3).

    .venv-engines/Scripts/python.exe tests/check_natural_loop.py

Run under the engines' Python, which has FMPy, so the FMU can be held in this process AND through the worker, and the
two compared. What it compares and the tolerances were sealed before its first run (stage7b_measurements/m3/build/
CHECK_STATEMENT.md, its sha256 in stage7 NOTES.txt at 06:38:13, 16 October; item 4's output tolerance
replaced by Gate's ruling 21 in CHECK_STATEMENT_r2.md, sealed at 06:45:06):

1. the circulation rate at steady state against closed form (B) - the library's own laminar friction law and the
   medium's own linear density, at the model's own discretization (m3/P6_closed_form.md) - within 1e-4;
2. T_hot - T_cold against Q/(m cp) + g H/cp (the pressure work the library's energy balance carries) within 1e-4;
3. the FMU's own energy balance at steady state within 1e-3 W;
4. rollback: every state of a run that rejected and re-took steps within 1e-10 of one that did not; outputs after a
   restore within 1e-10 of before the attempt (ruling 21);
5. the purity detour within 1e-10;
6. the saved study run in this process and through the worker: mass_flow within 1e-10 of each other;
7. in that run the heat load ramps 0 -> 100 W over 500 s, the flow follows, and at 4000 s it is (B) within 1e-4;
8. the IF97 water case refused by name.
Prints "not runnable here" and stops where this Python has no FMPy.
"""

import math
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "examples" / "engines"))

try:
    import fmpy  # noqa: F401
except ImportError:
    print("FMPy is not in this Python: not runnable here")
    sys.exit(0)

import numpy as np  # noqa: E402

import g4compile  # noqa: E402
import g4fmu  # noqa: E402
import g4study  # noqa: E402

LOOP = ROOT / "examples" / "engines" / "natural_loop" / "natural_loop.fmu"
WATER = ROOT / "examples" / "engines" / "natural_loop" / "natural_loop_water.fmu"
OUT = ["m_flow", "T_hot", "T_cold", "Q_in", "Q_out", "U", "H_ref"]
CONNECTION = {"heat_input": "Q_heat", "mass_flow_output": "m_flow", "heat_in_output": "Q_in",
              "heat_out_output": "Q_out", "stored_output": "U", "boundary_output": "H_ref"}

g, H, L, D, Q, G, n = 9.81, 1.0, 1.0, 0.01, 100.0, 20.0, 10
rho0, b, T0, cp, mu, T_wall = 1000.0, 0.3, 273.15, 4180.0, 1.0e-3, 293.15
failures = []


def check(what, ok, said):
    print(f"  {'ok  ' if ok else 'FAIL'}  {what}: {said}")
    if not ok:
        failures.append(what)


def rho(T):
    return rho0 - b * (T - T0)


def closed_form_B(Qh):
    """m^2 = g H b Q pi D^4 / (128 mu cp S(m)), every node temperature from m (m3/P6_closed_form.md)."""
    m = 2e-3
    for _ in range(200):
        dT = Qh / (m * cp)
        r = 1.0 / (1.0 + G / (n * m * cp))
        T_cold = T_wall + dT * r ** n / (1 - r ** n)
        T_hot = T_cold + dT
        legs = ([T_cold + k * dT / n for k in range(1, n + 1)], [T_hot] * n,
                [T_wall + (T_hot - T_wall) * r ** k for k in range(1, n + 1)], [T_cold] * n)
        S, upstream = 0.0, legs[3][-1]
        for pipe in legs:
            prev = upstream
            for T in pipe:
                S += (L / n) / rho(0.5 * (prev + T))
                prev = T
            upstream = pipe[-1]
        m_new = math.sqrt(g * H * b * Qh * math.pi * D ** 4 / (128 * mu * cp * S))
        if abs(m_new - m) < 1e-16:
            break
        m = m_new
    return m_new


def rk4(backend, t, x, h, inputs):
    f = lambda tt, xx: np.asarray(backend.evaluate(tt, xx, inputs, [])[0])  # noqa: E731
    k1 = f(t, x)
    k2 = f(t + h / 2, x + h / 2 * k1)
    k3 = f(t + h / 2, x + h / 2 * k2)
    k4 = f(t + h, x + h * k3)
    return t + h, x + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)


def outputs(backend, t, x, inputs):
    return dict(zip(OUT, backend.evaluate(t, x, inputs, OUT)[1]))


def run_study(where):
    import make_studies
    name, study, spec = make_studies.natural_loop()
    for domain in study.domains:
        if domain.method == "fmu":
            domain.params["where"] = where
    path = os.path.join(tempfile.mkdtemp(prefix="check_natural_loop_"), name)
    study.save(path, spec)
    opened = g4study.Study.load(path)
    plan = g4compile.compile_study(opened, opened.spec())
    assert plan.ready(), plan.problems
    result = plan.run()
    return result.data["time"] if "time" in result.data else None, result


def main():
    inputs = {"Q_heat": Q}
    print("FMU", LOOP.name, "in this process (FMPy here)")
    backend = g4fmu.open_fmu(LOOP, "the loop", {"where": "process"})
    measured = g4fmu.admit(backend, "the loop", CONNECTION)
    x0 = np.asarray(backend.info["x0"], dtype=float)

    # 1-3: to steady state at 100 W, in this process
    t, x, last = 0.0, x0.copy(), []
    while True:
        t, x = rk4(backend, t, x, 1.0, inputs)
        if int(round(t)) % 10 == 0:
            last = (last + [(t, outputs(backend, t, x, inputs))])[-2:]
        if t >= 3140 and len(last) == 2:
            (ta, oa), (tb, ob) = last
            rate = abs(ob["m_flow"] - oa["m_flow"]) / (tb - ta) / ob["m_flow"]
            if rate < 1e-9 or t >= 40000:
                break
    o = last[-1][1]
    mB = closed_form_B(Q)
    check("1 the circulation rate against closed form (B)", abs(o["m_flow"] / mB - 1) <= 1e-4,
          f"m {o['m_flow']!r} kg/s against {mB!r}: {o['m_flow'] / mB - 1:+.3e} (tolerance 1e-4; Re "
          f"{4 * o['m_flow'] / (math.pi * D * mu):.0f}; steady at {t:.0f} s, |dm/dt|/m {rate:.1e} per s)")
    dT = o["T_hot"] - o["T_cold"]
    expected = Q / (o["m_flow"] * cp) + g * H / cp
    check("2 T_hot - T_cold with the pressure work", abs(dT - expected) <= 1e-4 * dT,
          f"{dT!r} K against Q/(m cp) + g H/cp = {expected!r} K: {dT - expected:+.3e} K (tolerance {1e-4 * dT:.3e} K)")
    (ta, oa), (tb, ob) = last
    balance = ob["Q_in"] - ob["Q_out"] - (ob["U"] - oa["U"]) / (tb - ta) + ob["H_ref"]
    check("3 the FMU's own energy balance at steady state", abs(balance) <= 1e-3,
          f"Q_in - Q_out - dU/dt + H_ref = {balance:+.3e} W (tolerance 1e-3 W)")

    # 4: rollback, as the integrator does it - checkpoint (t, x), try, restore, re-take
    def run(reject_every):
        tt, xx, worst = 0.0, x0.copy(), 0.0
        for k in range(600):
            if reject_every and k % reject_every == 0:
                before = np.asarray(backend.evaluate(tt, xx, inputs, OUT)[1])
                rk4(backend, tt, xx, 5.0, inputs)            # the attempt, rejected: (tt, xx) never changed
                after = np.asarray(backend.evaluate(tt, xx, inputs, OUT)[1])
                worst = max(worst, float(np.max(np.abs(after - before) / np.maximum(np.abs(before), 1e-300))))
            tt, xx = rk4(backend, tt, xx, 1.0, inputs)
        return xx, worst
    xa, _ = run(0)
    xb, worst = run(10)
    states = float(np.max(np.abs(xb - xa) / np.maximum(np.abs(xa), 1e-300)))
    check("4 rollback: states re-taken against never taken", states <= 1e-10,
          f"60 rejected 5 s attempts in 600 s: worst {states:.3e} relative (tolerance 1e-10)")
    check("4 rollback: outputs after a restore against before the attempt", worst <= 1e-10,
          f"worst {worst:.3e} relative (tolerance 1e-10, Gate's ruling 21)")

    # 5: purity, at the admission point and at 200 s
    x200 = x0.copy()
    tt = 0.0
    for _ in range(200):
        tt, x200 = rk4(backend, tt, x200, 1.0, inputs)
    later = backend.purity(200.0, x200, inputs, OUT)
    worst_purity = max(measured["derivative_miss"], measured["output_miss"], later["derivative_miss"],
                       later["output_miss"])
    check("5 the purity detour", worst_purity <= 1e-10,
          f"at t = 0 {measured}, at t = 200 s {later} (tolerance 1e-10)")
    backend.close()

    # 6-7: the saved study, in this process and through the worker
    _t, here = run_study("process")
    _t, there = run_study("worker")
    flow_here = np.asarray(here.data["model.mass_flow@Loop"], dtype=float)
    flow_there = np.asarray(there.data["model.mass_flow@Loop"], dtype=float)
    diff = float(np.max(np.abs(flow_here - flow_there) / np.maximum(np.abs(flow_here), 1e-300)))
    check("6 in this process against the worker", len(flow_here) == len(flow_there) and diff <= 1e-10,
          f"{len(flow_here)} and {len(flow_there)} samples of mass_flow, worst {diff:.3e} relative (tolerance 1e-10)")
    heat = here.data["model.heat_source@Loop"]
    times = here.data.get("time") or [None] * len(heat)
    print("     the loop's response (t, heat load W, mass_flow kg/s):")
    for i in (0, 10, 25, 50, 100, 200, 300, len(heat) - 1):
        if i < len(heat):
            print(f"       {times[i]!s:>8} {heat[i]:8.2f} {flow_here[i]:.9e}")
    check("7 the coupled run's flow at its end against (B) at 100 W", abs(flow_here[-1] / mB - 1) <= 1e-4,
          f"{flow_here[-1]!r} against {mB!r}: {flow_here[-1] / mB - 1:+.3e} (tolerance 1e-4); heat load at the end "
          f"{heat[-1]:g} W, energy_balance's worst over the run {here.balances.get('model.energy_balance@Loop')!r}")

    # 8: the water case
    try:
        g4fmu.open_fmu(WATER, "the water loop", {"where": "process"}).close()
        check("8 the IF97 water case refused by name", False, "it was admitted")
    except g4fmu.FMURefused as error:
        check("8 the IF97 water case refused by name", "cannot restore a rejected step" in str(error), str(error))

    if failures:
        print(f"\nFAIL: {len(failures)} check(s): {', '.join(failures)}")
        return 1
    print("\nTHE LOOP CIRCULATES AS ITS OWN LAWS SAY, AND A STEP IT TOOK BACK IS AS IF NEVER TAKEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
