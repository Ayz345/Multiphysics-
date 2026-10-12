"""
Conjugate heat transfer checked against the published case (stage 7b, M2):
preCICE's flow-over-heated-plate tutorial, two OpenFOAM participants coupled
implicitly, at the conditions of Vynnycky et al. 1998's Fig. 8(a) - Pr = 1e-2,
lambda = 0.25, Re = 500, k = 1 - on the domain M2's step 0 measured as the
comparison domain (2 b high, 2 b upstream, 5 b downstream; the domain moved
the profile 0.0015 at 5 b, the mesh 0.0024 refined 1.5).

    .venv-engines/Scripts/python.exe tests/check_cht_published.py [--beside]

What it runs: the saved study examples/engines/cht_study.json through the app
- compiled, run (the coupled case to 100 s, steady by ~60 s), saved as a run
and read back - and the fluid alone with the plate held at 310 K (Table 1's
problem), both in WSL. With --beside, k = 5 and k = 20 too, each against its
own curve (an hour more).

What it compares, each against a tolerance set on 10 October 2026 before any
run, reported as it falls - inside or outside, never widened (Gate's rule):

  1. theta_b, the plate's surface temperature, against Fig. 8(a)'s k = 1
     Navier-Stokes curve at its 41 x: 0.016 (digitising 0.005, mesh band,
     domain, steady). The ends at the first and last face centre's own x.
  2. Table 1: C_d Re^1/2 and Nu-bar/(Re Pr)^1/2 of the fluid alone, against
     1.482 and 1.035: 1.2 %.
  3. The balance: the heat out of the solid (its own Heat-Flux, its own faces)
     against the heat into the fluid (its own wall heat flux, its own faces),
     every window and the last: 1e-4 of the larger.
  4. Fig. 12(a)'s Nu-bar at Re = 500 (1.498, digitised +-0.14): said against
     its digitising error.
  5. Eq. (91), the thin-slab limit, shown beside - no tolerance: the slab here
     is not thin.

And that it is steady: theta_b's largest change over the last flow-through
(10 s, from the run's recorded interface samples) <= 0.001.

It PASSES when every comparison was made; each one outside its tolerance is
named a DISAGREEMENT in the last line. It FAILS when one could not be made.
The published numbers are tests/cht_published.json; the paper is not in the
repository.
"""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "examples" / "engines"))
os.chdir(ROOT)

import g4compile  # noqa: E402
import g4native  # noqa: E402
import g4runfile  # noqa: E402
import g4study  # noqa: E402
from g4system import mesh_port_name  # noqa: E402

PUBLISHED = json.loads((ROOT / "tests" / "cht_published.json").read_text(encoding="utf-8"))
BUDGET = json.loads((ROOT / "tests" / "cht_budget.json").read_text(encoding="utf-8"))
unmet = []
CONNECTION = json.loads((ROOT / "examples" / "engines" / "cht.json").read_text(encoding="utf-8"))
T_INF, T_C = 300.0, 310.0                 # the inlet's and the slab's underside's (K)
RE, PR, LAMBDA = 500.0, 1e-2, 0.25
DEPTH, K_FLUID, U, RHO = 0.4, 100.0, 0.1, 1.0
TOL_THETA = {1: 0.016, 5: 0.025, 20: 0.018}
TOL_TABLE1, TOL_BALANCE, STEADY = 0.012, 1e-4, 0.001
disagreements, failures = [], []
# What was measured before this check was read (stage 7b, M2; Gate's rulings of 11 October 2026), on this domain,
# through the bridge: stage7b_measurements/m2/step0/STEP0.md and m2/settle/analyse.out.
SETTLED = (
    "the domain: 2 b -> 5 b moves theta_b 0.0015; the fluid's mesh refined 1.5: 0.0024",
    "the inlet: the paper's far-field velocity (p. 53) in place of a uniform one moves theta_b <= 0.0008 and Table 1 "
    "by -0.8 % and -0.2 % - not the cause of Table 1's disagreement",
    "the leading edge: the fluid's cells beside it halved move theta_b at the first face 0.3501 -> 0.3471 - not the "
    "cause of the edge's disagreement",
    "the solid's mesh: the tutorial's 32 x 16 cells made to conform to the fluid's 161 interface faces moved theta_b "
    "<= 0.0027 for |x| < 0.45 and 0.0165 at the first face; the conforming solid refined again - its depth doubled, "
    "and its interface cells doubled with the fluid's - moves it <= 0.0004 inside and 0.0038 at the ends (the "
    "solid's band; every part per x in tests/cht_budget.json, which sums to <= 0.0128 at every x - conservatively: "
    "the plate's refinement refined the fluid too, so the fluid is counted twice, which errs toward not made)",
    "the balance: on the tutorial's own 161-against-32 interface faces, mapped nearest-neighbour and consistently both "
    "ways, -1.75e-3 at steady state, by construction - so this case (the shipped one) has the solid's interface "
    "cells matched to the fluid's, the tutorial's one change here (Gate, 11 Oct): -1.5e-7 at the end")


def say(text=""):
    print(text, flush=True)


def interp(xs, ys, x):
    """Linear between the two places either side of x; None outside them."""
    for (x0, y0), (x1, y1) in zip(zip(xs, ys), list(zip(xs, ys))[1:]):
        if x0 <= x <= x1:
            return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return None


def eq91(x, k):
    """The thin-slab, Pr << 1 limit (p. 51): theta_b at x."""
    tau = k / (LAMBDA * math.sqrt(RE * PR))
    big_x = x + 0.5
    return 1.0 - math.exp(tau * tau * big_x) * math.erfc(tau * math.sqrt(big_x))


def surface(saved):
    """(x of each face centre in the plate's frame, theta_b there) at the end."""
    name = next((n for n in saved.fields if n.endswith("." + mesh_port_name("temperature", "Plate"))),
                None)
    if name is None:
        raise SystemExit(f"the saved run records no {mesh_port_name('temperature', 'Plate')}: "
                         f"it has {sorted(saved.fields)}")
    field = saved.fields[name][-1][1]
    pairs = sorted((p[0], (t - T_INF) / (T_C - T_INF)) for p, t in zip(field.mesh.points, field.values))
    return [x for x, _ in pairs], [th for _, th in pairs]


def compare_profile(k, xs, theta):
    """Fig. 8(a)'s curve for k at its 41 x: each said, inside or outside -
    and, for k = 1, not made where the measured budget's ceilings sum past
    the tolerance (tests/cht_budget.json; Gate's ruling of 11 October)."""
    curve = [(x, th) for x, th in PUBLISHED["fig8a"]["curves"][f"k={k}"] if th is not None]
    cx, cy = [x for x, _ in curve], [th for _, th in curve]
    tolerance = TOL_THETA[k]
    budget = {round(r["x"], 3): r for r in BUDGET["rows"]} if k == 1 else {}
    say(f"   theta_b against Fig. 8(a)'s k = {k} Navier-Stokes curve (digitised "
        f"+-{PUBLISHED['fig8a']['error'][f'k={k}']}), tolerance {tolerance} set 10 Oct 2026"
        + (", where the measured budget sums within it:" if budget else ":"))
    say("        x      run    paper    run-paper   eq.(91)  budget")
    outside, not_made = [], []
    for x, paper in curve:
        at = x
        if x < xs[0]:
            at, paper = xs[0], interp(cx, cy, xs[0])     # the first face centre's own x
        elif x > xs[-1]:
            at, paper = xs[-1], interp(cx, cy, xs[-1])
        run = interp(xs, theta, at)
        difference = run - paper
        row = budget.get(round(x, 3))
        if row is not None and not row["made"]:
            not_made.append((at, row["total"], difference))
            mark = f"  NOT MADE: ceilings sum to {row['total']:.4f}"
        elif abs(difference) <= tolerance:
            mark = ""
        else:
            mark = "  OUTSIDE"
            outside.append((at, difference))
        say(f"   {at:+8.5f}  {run:.4f}  {paper:.4f}   {difference:+.4f}    {eq91(at, k):.4f}"
            f"  {'' if row is None else format(row['total'], '.4f')}{mark}")
    made = len(curve) - len(not_made)
    say(f"   {made - len(outside)} of {made} made inside {tolerance}"
        + (f"; not made at {len(not_made)} x (x = {not_made[0][0]:+.4f} .. {not_made[-1][0]:+.4f}): "
           f"the mesh ceiling is unmet there" if not_made else ""))
    if not_made:
        unmet.append(f"Fig. 8(a) k = {k}: not made at {len(not_made)} x, "
                     f"{not_made[0][0]:+.4f} .. {not_made[-1][0]:+.4f} (the ceilings sum to "
                     f"{max(n[1] for n in not_made):.3f} at worst; the run is "
                     f"{min(n[2] for n in not_made):+.3f} from the curve there)")
    if outside:
        worst = max(outside, key=lambda o: abs(o[1]))
        ends = [o for o in outside if o[0] in (xs[0], xs[-1])]
        words = (f"Fig. 8(a) k = {k}: {len(outside)} of {made} x outside {tolerance} "
                 f"(at worst {worst[1]:+.3f} at x = {worst[0]:+.4f}"
                 + "".join(f"; {'leading' if e[0] == xs[0] else 'trailing'} edge {e[1]:+.3f}"
                           for e in ends) + ")")
        disagreements.append(words)
    return outside


def steady(windows):
    """theta_b's largest change over the last 10 s, from the recorded samples."""
    sampled = [w for w in windows if "interface" in w and "fluid" in w["interface"]]
    last = sampled[-1]
    before = [w for w in sampled if w["t"] <= last["t"] - 10.0 + 1e-9]
    if not before:
        failures.append("the run recorded no interface sample 10 s before its end")
        return None
    a = before[-1]["interface"]["fluid"]["temperature"]
    b = last["interface"]["fluid"]["temperature"]
    return max(abs(x - y) for x, y in zip(a, b)) / (T_C - T_INF)


def coupled():
    study = g4study.Study.load(ROOT / "examples" / "engines" / "cht_study.json")
    plan = g4compile.compile_study(study, study.spec())
    if plan.unavailable:
        say("UNAVAILABLE: " + "; ".join(plan.unavailable))
        sys.exit(0)
    if not plan.ready():
        raise SystemExit("the study does not compile: " + "; ".join(plan.problems))
    say("1. The coupled run, through the app (cht_study.json), to 100 s ...")
    result = plan.run()
    folder = Path(tempfile.mkdtemp(prefix="cht_check_")) / "run"
    g4runfile.save(plan, result, str(folder))
    saved = g4runfile.load(str(folder))
    record = json.loads((folder / g4runfile.RUN_FILE).read_text(encoding="utf-8"))
    (name, windows), = saved.windows.items()
    say(f"   saved as {g4runfile.SCHEMA} version {record['version']} and read back: "
        f"{len(windows)} windows of {name}, "
        f"{sum(1 for w in windows if not w['converged'])} at the iteration limit, "
        f"{sum(w['iterations'] for w in windows)} iterations")
    if saved.windows != result.windows:
        failures.append("the saved run's windows are not the run's")
    sizes = {p.name: p.stat().st_size for p in folder.iterdir() if p.is_file()}
    say("   the saved run on disk: " + ", ".join(f"{name} {size / 1e6:.2f} MB"
                                                for name, size in sorted(sizes.items())))
    xs, theta = surface(saved)
    say(f"   the plate's surface: {len(xs)} face centres, x = {xs[0]:+.5f} .. {xs[-1]:+.5f} "
        f"in the plate's frame")
    name_t = next(n for n in saved.fields if n.endswith("." + mesh_port_name("temperature", "Plate")))
    read = list(saved.fields[name_t][-1][1].values)
    sent = windows[-1]["interface"]["fluid"]["temperature"]
    gap = max(abs(a - b) for a, b in zip(read, sent))
    say(f"   the fluid's face values as read off its field (a fixedGradient patch: its cell's "
        f"value plus the gradient over OpenFOAM's own distance) against what it wrote to "
        f"preCICE at the last window: {gap:.1e} K at worst over {len(read)} faces")
    if len(read) != len(sent) or gap > 1e-6:
        failures.append(f"the surface read off the field is not what the fluid wrote: {gap:.2e} K")
    change = steady(windows)
    if change is not None:
        say(f"   steady: theta_b's largest change over the last 10 s {change:.2e} "
            f"({'<=' if change <= STEADY else 'ABOVE'} {STEADY})")
        if change > STEADY:
            disagreements.append(f"not steady: theta_b moved {change:.2e} over the last 10 s")
    say("2. The plate's surface temperature:")
    compare_profile(1, xs, theta)
    balances = [abs(w["balance"]) for w in windows]
    worst = max(range(len(windows)), key=lambda i: balances[i])
    say(f"3. The balance: the heat out of the solid against the heat into the fluid, each as "
        f"its solver computed it - last window {windows[-1]['balance']:+.3e} "
        f"({windows[-1]['heat_out_of_solid']:.2f} W out, {windows[-1]['heat_into_fluid']:.2f} W in), "
        f"at worst {windows[worst]['balance']:+.3e} at t = {windows[worst]['t']:g} s; "
        f"tolerance {TOL_BALANCE:g}")
    above = [w for w in windows if abs(w["balance"]) > TOL_BALANCE]
    if above:
        say(f"   {len(above)} of {len(windows)} windows above {TOL_BALANCE:g}, the last at "
            f"t = {above[-1]['t']:g} s")
        disagreements.append(f"balance: {len(above)} of {len(windows)} windows above "
                             f"{TOL_BALANCE:g} (the last at t = {above[-1]['t']:g} s, at worst "
                             f"{windows[worst]['balance']:+.2e}); {windows[-1]['balance']:+.2e} "
                             f"at the end")
    nu = windows[-1]["heat_into_fluid"] / (DEPTH * K_FLUID * (T_C - T_INF))
    paper = PUBLISHED["fig12a"]["by_k"]["k=1"]
    say(f"4. Nu-bar = {nu:.3f} (the fluid's own heat over depth k_f dT, eqs. 17-18) against "
        f"Fig. 12(a)'s {paper['Nu']} +-{paper['error']}: {nu - paper['Nu']:+.3f}")
    if abs(nu - paper["Nu"]) > paper["error"]:
        disagreements.append(f"Fig. 12(a): Nu-bar {nu:.3f} against {paper['Nu']} +-{paper['error']}")
    mean = sum(theta) / len(theta)
    mu = 2 * LAMBDA * math.sqrt(RE * PR) / (1.0 * math.sqrt(math.pi))
    say(f"5. Eq. (91) shown beside the profile above; the paper's own averaged estimate (eqs. 95, "
        f"96, 99): theta_b-bar {1 / (1 + mu):.3f}, Nu-bar {4 * mu / (1 + mu):.3f} - run "
        f"{mean:.3f} (face-centre mean) and {nu:.3f}. No tolerance: the slab is not thin.")
    return saved


def wsl(script, timeout):
    command = [g4native.wsl_executable(CONNECTION), "-d", CONNECTION["distribution"], "--",
               "/bin/bash", "-c", f". {CONNECTION['foam_bashrc']} || exit 9; {script}"]
    done = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    if done.returncode:
        raise SystemExit(f"WSL exited {done.returncode}: {(done.stdout + done.stderr)[-800:]}")
    return done.stdout


def rows(text, column):
    out = {}
    header = None
    for line in text.splitlines():
        if line.startswith("#"):
            names = line.lstrip("#").split()
            if names[:1] == ["Time"]:
                header = names
            continue
        parts = line.replace("(", " ").replace(")", " ").split()
        if parts and header:
            out[float(parts[0])] = float(parts[column])
    return out


def table1():
    import make_cht_case
    say("6. Table 1's problem: the fluid alone, the plate held at 310 K, to 100 s ...")
    local = Path(tempfile.mkdtemp(prefix="cht_table1_"))
    shutil.copytree(ROOT / "examples" / "engines" / "cht" / "fluid-openfoam", local / "fluid-openfoam")
    make_cht_case.to_fluid_only(str(local / "fluid-openfoam"))
    remote = f"/root/g4cht/table1_{uuid.uuid4().hex[:8]}"
    try:
        wsl(f"mkdir -p {remote} && cp -r {g4native.wsl_path(local / 'fluid-openfoam')}/. {remote} && "
            f"cd {remote} && blockMesh > log.blockMesh 2>&1 && buoyantPimpleFoam > log.solver 2>&1 && "
            f"cp postProcessing/shearIntegral/0/surfaceFieldValue.dat "
            f"{g4native.wsl_path(local)}/shear.dat && "
            f"cp postProcessing/heatIntegral/0/surfaceFieldValue.dat "
            f"{g4native.wsl_path(local)}/heat.dat", timeout=7200)
    finally:
        wsl(f"rm -rf {remote}", timeout=120)
    shear = rows((local / "shear.dat").read_text(), 1)
    heat = rows((local / "heat.dat").read_text(), 1)
    end = max(shear)
    area = DEPTH * 1.0
    cd = {t: abs(fx) / (0.5 * RHO * U * U * area) * math.sqrt(RE) for t, fx in shear.items()}
    nu = {t: q / (DEPTH * K_FLUID * (T_C - T_INF)) / math.sqrt(RE * PR) for t, q in heat.items()}
    table = PUBLISHED["table1"]
    for label, series, paper in (("C_d Re^1/2", cd, table["Cd_Re_half"]),
                                 ("Nu-bar/(Re Pr)^1/2", nu, table["Nu_over_RePr_half"])):
        last = series[end]
        drift = max(abs(v - last) for t, v in series.items() if t >= end - 10.0 - 1e-9) / abs(last)
        relative = (last - paper) / paper
        mark = "" if abs(relative) <= TOL_TABLE1 else "  OUTSIDE"
        say(f"   {label} = {last:.4f} against {paper} (p. 53): {relative:+.2%}, tolerance "
            f"{TOL_TABLE1:.1%}; moved {drift:.1e} over the last 10 s{mark}")
        if mark:
            disagreements.append(f"Table 1 {label}: {last:.3f} against {paper} ({relative:+.1%})")
    say("   Read as ours, not the paper's: Table 1's non-conjugate plate is held isothermal (p. 47's "
        "problem with the slab at T_c), and its Theoretical row's 1.128 is the isothermal Pr -> 0 "
        f"value; the fluid alone here sits at {nu[end]:.3f} beside it (p. 53).")


def beside(k):
    """The same case with the solid k times the fluid's conductivity, through
    the bridge itself, against Fig. 8(a)'s k curve."""
    import g4engine
    import make_cht_case
    say(f"   k = {k}: the shipped case, the solid's conductivity {k * K_FLUID:g} W/m/K, to 100 s ...")
    local = Path(tempfile.mkdtemp(prefix=f"cht_k{k}_"))
    shutil.copytree(ROOT / "examples" / "engines" / "cht", local / "cht")
    make_cht_case.sub(str(local), str(local / "cht" / "solid-openfoam" / "system" / "preciceDict"),
                      r"k\s+\[ 1  1 -3 -1 0 0 0 \] [0-9.e-]+;",
                      f"k   [ 1  1 -3 -1 0 0 0 ] {k * K_FLUID:g};")
    spec = dict(CONNECTION, case=str(local / "cht"))
    spec["outputs"] = {"temperature": {"Plate": CONNECTION["outputs"]["temperature"]["Plate"]}}
    (local / "cht.json").write_text(json.dumps(spec), encoding="utf-8")
    adapter = g4native.OpenFOAMAdapter("cfd", {"config": str(local / "cht.json"),
                                               "workdir": str(local)})
    response = adapter.evaluate(g4engine.Request([("temperature", "Plate")], [],
                                                 usage="precompute"))
    if response.errors:
        failures.append(f"k = {k}: " + "; ".join(response.errors))
        return
    field = response.mesh_fields[("temperature", "Plate")]
    pairs = sorted((p[0], (t - T_INF) / (T_C - T_INF)) for p, t in zip(field.mesh.points, field.values))
    compare_profile(k, [x for x, _ in pairs], [th for _, th in pairs])
    printed = PUBLISHED["fig8a"]["points"]["by_k"].get(f"k={k}", [])
    if printed:
        xs, theta = [x for x, _ in pairs], [th for _, th in pairs]
        worst = max(((x, interp(xs, theta, x) - th) for x, th in printed
                     if interp(xs, theta, x) is not None), key=lambda e: abs(e[1]))
        say(f"   beside its {len(printed)} printed points (the boundary-layer solution, "
            f"no tolerance): at worst {worst[1]:+.3f} at x = {worst[0]:+.3f}")


def main():
    say("CONJUGATE HEAT TRANSFER AGAINST VYNNYCKY ET AL. 1998 (Pr 1e-2, lambda 0.25, Re 500)")
    say("Measured before this check was read (M2's step 0 and settlements):")
    for line in SETTLED:
        say("   - " + line)
    coupled()
    table1()
    if "--beside" in sys.argv:
        say("7. Beside the primary check, each against its own curve:")
        for k in (5, 20):
            beside(k)
    say()
    if failures:
        say("FAILED: " + "; ".join(failures))
        sys.exit(1)
    for line in unmet:
        say("NOT MADE: " + line)
    if disagreements:
        say("PASS: checked against the paper - each comparison said as it falls; "
            f"{len(disagreements)} DISAGREEMENT(S): " + " | ".join(disagreements)
            + (f"; NOT MADE where the ceilings are unmet ({len(unmet)})" if unmet else ""))
    else:
        say("PASS: checked against the paper - every comparison made inside its tolerance"
            + (f"; NOT MADE where the ceilings are unmet ({len(unmet)})" if unmet else ""))


if __name__ == "__main__":
    main()
