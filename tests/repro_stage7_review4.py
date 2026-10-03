"""
repro_stage7_review4.py - probes for stage 7, milestone 2, round 2 (abb8cd5:
review 3's resolution). Prints; never asserts. Round 1's probes
(`tests/repro_stage7_review3.py`, S1-S9) are run beside these, unchanged.

    python tests/repro_stage7_review4.py T1     the shipped converge studies
    .venv-engines/Scripts/python.exe tests/repro_stage7_review4.py T2     study 28

T1  the two shipped converge studies through `g4studytypes.run_study`: the
    pellet's summary, its band and verdict, against the closed form 1426.31 K;
    27's estimate and band, a domain knob's, to compare with the parent's.
T2  study 28 run whole: the account of its largest temperature (H3), the
    nodes within 0.001 .. 1 K of it, and its recorded signal names (count and
    digest) - Gate's "the snapshot gains no signal". Needs OpenMC in WSL and
    preCICE; writes s28_names.txt where NAMES_OUT says (default: here).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
os.chdir(ROOT)


def t1():

    import os, sys
    sys.path[:0] = [os.getcwd(), os.path.join(os.getcwd(), "tests")]
    import g4study, g4studytypes
    for path in ("examples/engines/meshfem_converge_study.json", "studies/27_converge_plate.json"):
        s = g4study.Study.load(path)
        out = g4studytypes.run_study(s, s.spec())
        print("==", path)
        for line in out.describe(): print(" |", line)
        for e in out.estimates:
            band = getattr(e, "discretisation", None)
            print("   estimate value", repr(e.value), "band", band, "space", e.space() if hasattr(e, "space") else None)
            for l in e.ladders:
                print("   ladder ratios", [round(r, 4) for r in l.ratios], "order", l.order,
                      "asymptotic", l.asymptotic(), "abs band", l.absolute_band(),
                      "finest band", getattr(l, "finest_band", lambda: None)(), "values", l.values)


def t2():

    import math
    import os
    import sys
    import time

    sys.path[:0] = [os.getcwd(), os.path.join(os.getcwd(), "tests")]
    import g4study, g4compile, g4studytypes, g4reduce, g4meshfield  # noqa: E401,E402

    s = g4study.Study.load("studies/28_coupled_pin.json")
    spec = s.spec()
    plan = g4compile.compile_study(s, spec)
    print("ready", plan.ready(), (plan.problems + plan.unavailable)[:1])
    t0 = time.time()
    r = plan.run()
    print(f"ran in {time.time() - t0:.0f} s")
    for g in s.goals:
        print("goal", g.quantity, g.where, g.reduce, "->", g4studytypes.goal_value(r, g))
        for region in g.where:
            for what, text in g4studytypes.goal_account(r, g, region):
                print("   ", what, ":", text)
    name = next(n for n in r.fields if n.endswith("temperature.mesh@Fuel"))
    f = r.field_series(name)[-1][1]
    place = g4meshfield.extreme(f, "max")
    print("extreme:", place.describe("K"))
    top = place.value
    pts = f.mesh.points
    for d in (1e-3, 1e-2, 1e-1, 1.0):
        near = [i for i, v in enumerate(f.values) if v >= top - d]
        zs = [pts[i][2] for i in near]
        rs = [math.hypot(pts[i][0], pts[i][1]) for i in near]
        print(f"within {d:g} K: {len(near)} nodes; z {min(zs) * 1000:.2f} .. {max(zs) * 1000:.2f} mm; "
              f"r up to {max(rs) * 1000:.3f} mm")
    axis = sorted((pts[i][2], v) for i, v in enumerate(f.values)
                  if math.hypot(pts[i][0], pts[i][1]) < 1e-9)
    print(f"axis nodes: {len(axis)}; the five hottest (z mm, K): "
          f"{[(round(z * 1000, 2), round(v, 4)) for z, v in sorted(axis, key=lambda a: -a[1])[:5]]}")
    print("axis T spread (K):", round(max(v for _z, v in axis) - min(v for _z, v in axis), 4) if axis else None)
    noise = getattr(r, "noise", {})
    print("recorded noise:", {k: v for k, v in noise.items() if "heat" in str(k)})
    import hashlib
    names = sorted(r.data)
    print("signals:", len(names), hashlib.sha256("\n".join(names).encode()).hexdigest()[:16],
          "| finals (fields):", len(r.fields), "| read_from:", len(getattr(r, "read_from", {}) or {}))
    open(os.path.join(os.environ.get("NAMES_OUT", "."), "s28_names.txt"), "w").write("\n".join(names))


if __name__ == "__main__":
    wanted = [a.upper() for a in sys.argv[1:]] or ["T1"]
    for key in wanted:
        {"T1": t1, "T2": t2}[key]()
