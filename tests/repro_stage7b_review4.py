"""
Reviewer's probes for stage 7b's 748bffc: the cut's round 2 (the last).

    python tests/repro_stage7b_review4.py

Prints, never asserts; a refusal is printed, not raised. No window, no solver
run. See problems_stage7b_review4.md.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4gen  # noqa: E402
import g4regions as G  # noqa: E402


def vol(name, shape, params, mother="World", pos=(0, 0, 0)):
    return {"name": name, "shape": shape, "params": params, "unit": "cm",
            "material": "G4_Fe", "mother": mother,
            "pos": dict(zip("xyz", map(float, pos))), "pos_unit": "cm"}


def spec_of(volumes):
    config = g4gen.default_config()
    config["world"] = {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0, "unit": "m",
                       "material": "G4_AIR"}
    config["volumes"] = volumes
    return G.SystemSpec.from_config(config)


def say(label, mother, child, truth):
    try:
        s = spec_of([mother, child])
        kind, what = G._child_space(child, mother)
        shown = what if isinstance(what, str) else f"{what * 1e6:.6g} cm3"
        print(f"  {label}\n      code: {kind} {shown}; mother volume_m3 "
              f"{s.regions['M'].volume_m3() * 1e6:.6g} of shape {G.shape_volume(mother) * 1e6:.6g} cm3; "
              f"refusals {s.nesting_refusals()}; notes {len(s.nested_notes())}\n      truth: {truth}")
    except Exception as e:  # a refusal is an outcome
        print(f"  {label}: RAISED {type(e).__name__}: {e}")


print("=" * 72)
print("E1  A hollow sphere's 'bore' read from the z axis only; a tube's without its length")
print("=" * 72)
S = vol("M", "sphere", {"rmin": 5.0, "rmax": 10.0})
T = vol("M", "tube", {"rmin": 5.0, "rmax": 10.0, "half_z": 10.0})
say("sphere r1 at z=7 in a hollow sphere (5..10)", S,
    vol("C", "sphere", {"rmin": 0.0, "rmax": 1.0}, "M", (0, 0, 7)),
    "wholly in the shell: inside, cut 4.18879 cm3")
say("box half 1 at z=8 in the same", S,
    vol("C", "box", {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0}, "M", (0, 0, 8)),
    "wholly in the shell: inside, cut 8 cm3")
say("sphere r1 at z=5 in the same", S,
    vol("C", "sphere", {"rmin": 0.0, "rmax": 1.0}, "M", (0, 0, 5)),
    "crosses the inner surface: refused")
say("sphere r1 at z=20 in the same", S,
    vol("C", "sphere", {"rmin": 0.0, "rmax": 1.0}, "M", (0, 0, 20)),
    "outside the mother: refused")
say("sphere r1 at the centre of the same", S,
    vol("C", "sphere", {"rmin": 0.0, "rmax": 1.0}, "M"),
    "in the hollow: bore, 0")
say("tube r1 on a hollow tube's axis at z=15 (the tube ends at 10)", T,
    vol("C", "tube", {"rmin": 0.0, "rmax": 1.0, "half_z": 2.0}, "M", (0, 0, 15)),
    "outside the mother: refused")

print()
print("=" * 72)
print("E2  A hollow child, and a hollow sibling, read as solid")
print("=" * 72)
say("hollow tube (3..4) coaxial in a hollow tube (2..10, half_z 20)",
    vol("M", "tube", {"rmin": 2.0, "rmax": 10.0, "half_z": 20.0}),
    vol("C", "tube", {"rmin": 3.0, "rmax": 4.0, "half_z": 10.0}, "M"),
    "its shell lies in the mother's wall: inside, cut 439.823 cm3")
B = vol("B", "box", {"half_x": 20.0, "half_y": 20.0, "half_z": 20.0})
tube = vol("T", "tube", {"rmin": 4.0, "rmax": 6.0, "half_z": 10.0}, "B")
ball = vol("P", "sphere", {"rmin": 0.0, "rmax": 2.0}, "B")
s = spec_of([B, tube, ball])
print(f"  sphere r2 sibling in a sibling tube's hollow (rmin 4): _overlap {G._overlap(tube, ball)}; "
      f"refusals {s.nesting_refusals()}\n      truth: they share no material")
