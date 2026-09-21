"""Roadmap stage 6b: the DAGMC measurement against the rule pre-registered in stage 6's
plan and restated by Gate (K3): adopt DAGMC for CAD bodies if k agrees within
3 sigma with a CSG model of the same volume, the heating is within the Monte
Carlo scatter, and the slowdown is under 10x; primitives stay CSG.

    python analyse.py <full_dir>
"""
import json
import math
import os
import sys

OUT = sys.argv[1]
SEEDS = (1729, 4242)
VARIANTS = ("csg_exact", "csg_equal_1p5", "dagmc_1p5", "csg_equal_0p75",
            "dagmc_0p75")


def load(name):
    with open(os.path.join(OUT, name + ".json"), encoding="utf-8") as handle:
        return json.load(handle)


runs = {(v, s): load(f"{v}_s{s}") for v in VARIANTS for s in SEEDS}
volume = {v: load(f"volume_{v}") for v in VARIANTS}


def k_mean(variant):
    """Both seeds' k, weighted by inverse variance, and its sigma."""
    ks = [(runs[(variant, s)]["k"], runs[(variant, s)]["k_sigma"]) for s in SEEDS]
    weights = [1 / s ** 2 for _k, s in ks]
    mean = sum(w * k for w, (k, _s) in zip(weights, ks)) / sum(weights)
    return mean, math.sqrt(1 / sum(weights)), ks


print("k per variant (two seeds, 20,000 particles x 120 active batches each):")
for v in VARIANTS:
    mean, sigma, ks = k_mean(v)
    each = ", ".join(f"{k:.5f} +- {s * 1e5:.0f} pcm" for k, s in ks)
    print(f"  {v:15s} {mean:.5f} +- {sigma * 1e5:.0f} pcm   ({each})")


def compare(a, b):
    ka, sa, _ = k_mean(a)
    kb, sb, _ = k_mean(b)
    d, s = (ka - kb), math.sqrt(sa ** 2 + sb ** 2)
    return d * 1e5, s * 1e5, abs(d) / s


print("\nk, DAGMC against the CSG cylinder of the same volume (the rule), and "
      "against the exact cylinder (the faceting):")
for mesh in ("1p5", "0p75"):
    for other in (f"csg_equal_{mesh}", "csg_exact"):
        d, s, z = compare(f"dagmc_{mesh}", other)
        print(f"  dagmc_{mesh} - {other:15s} {d:+7.0f} pcm +- {s:.0f} pcm "
              f"({z:.1f} sigma){'  <- rule' if other.startswith('csg_equal') else ''}")


def heating(variant, seed):
    got = runs[(variant, seed)]
    return got["heating"], got["heating_sigma"]


print("\nheating per bin (1,280 bins of the reference's cylindrical mesh):")
for mesh in ("1p5", "0p75"):
    for base in (f"csg_equal_{mesh}",):
        # The two-seed scatter of the CSG model itself is the yardstick.
        a1, s1 = heating(base, SEEDS[0])
        a2, s2 = heating(base, SEEDS[1])
        d1, t1 = heating(f"dagmc_{mesh}", SEEDS[0])
        d2, t2 = heating(f"dagmc_{mesh}", SEEDS[1])
        total_csg = sum(a1) + sum(a2)
        total_dag = sum(d1) + sum(d2)
        csg_mean = [(x + y) / 2 for x, y in zip(a1, a2)]
        dag_mean = [(x + y) / 2 for x, y in zip(d1, d2)]
        scatter = [abs(x - y) for x, y in zip(a1, a2)]
        diff = [abs(x - y) for x, y in zip(csg_mean, dag_mean)]
        rms = lambda values, ref: math.sqrt(sum((v / r) ** 2 for v, r in zip(values, ref) if r > 0) / sum(1 for r in ref if r > 0))
        # z per bin: the DAGMC-CSG difference over its own combined sigma.
        z = []
        for i in range(len(csg_mean)):
            sig = math.sqrt((s1[i] ** 2 + s2[i] ** 2) / 4 + (t1[i] ** 2 + t2[i] ** 2) / 4)
            if sig > 0:
                z.append((dag_mean[i] - csg_mean[i]) / sig)
        within = sum(1 for v in z if abs(v) <= 3) / len(z)
        chi = sum(v * v for v in z) / len(z)
        print(f"  dagmc_{mesh} vs {base}: total heating {total_dag / total_csg - 1:+.3%}; "
              f"RMS bin difference {rms(diff, csg_mean):.2%} against the CSG's own "
              f"seed-to-seed {rms(scatter, csg_mean):.2%}; |z| <= 3 in "
              f"{within:.1%} of bins, mean z^2 {chi:.2f} (1 is scatter alone)")

print("\nwall time of the transport, DAGMC over the equal-volume CSG (same seed, "
      "run side by side):")
for mesh in ("1p5", "0p75"):
    ratios = [runs[(f"dagmc_{mesh}", s)]["wall_s"] / runs[(f"csg_equal_{mesh}", s)]["wall_s"]
              for s in SEEDS]
    print(f"  {mesh}: " + ", ".join(f"{r:.2f}x" for r in ratios))

print("\nOpenMC's own volume of the fuel (1e7 samples):")
mesh_cm3 = {"1p5": 20.77728, "0p75": 21.03712}
for v in VARIANTS:
    got = volume[v]
    tail = ""
    if v.startswith("dagmc_"):
        m = v.split("_")[-1]
        tail = (f"   the mesh's own tetrahedra: {mesh_cm3[m]:.5f} "
                f"({(got['fuel_cm3'] - mesh_cm3[m]) / got['sigma_cm3']:+.1f} sigma)")
    print(f"  {v:15s} {got['fuel_cm3']:.5f} +- {got['sigma_cm3']:.5f} cm3{tail}")
print(f"  exact cylinder pi r^2 h = {math.pi * 0.41 ** 2 * 40:.5f} cm3")
