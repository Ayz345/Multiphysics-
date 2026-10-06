"""
Reviewer's probes for stage 7b's 696ff03: M0a's round 2 and the cut's round 1.

    python tests/repro_stage7b_review3.py

Prints, never asserts; a refusal is printed, not raised. No window, no solver
run. See problems_stage7b_review3.md.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4gen  # noqa: E402
import g4regions  # noqa: E402


def vol(name, shape, params, mother="World", pos=(0, 0, 0)):
    return {"name": name, "shape": shape, "params": params, "unit": "cm",
            "material": "G4_Fe", "mother": mother,
            "pos": dict(zip("xyz", map(float, pos))), "pos_unit": "cm"}


def spec_of(volumes):
    config = g4gen.default_config()
    config["world"] = {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0, "unit": "m",
                       "material": "G4_AIR"}
    config["volumes"] = volumes
    return g4regions.SystemSpec.from_config(config)


def say(label, spec, mother="M"):
    try:
        cut = [(n, round(v * 1e6, 4)) for n, v in spec.regions[mother].cut]
        refused = spec.nesting_refusals()
    except Exception as e:  # a refusal is an outcome
        print(f"  {label}: RAISED {type(e).__name__}: {e}")
        return
    print(f"  {label}: cut {cut} cm3; refusals {refused}")


print("=" * 72)
print("D1a  A round child wholly inside a round mother")
print("=" * 72)
cases = [
    ("sphere r7 centred in sphere r10 (|c| + r = 7 <= 10)",
     vol("M", "sphere", {"rmin": 0.0, "rmax": 10.0}),
     vol("C", "sphere", {"rmin": 0.0, "rmax": 7.0}, "M")),
    ("tube r8 coaxial in solid tube r10, half_z 10 in 20",
     vol("M", "tube", {"rmin": 0.0, "rmax": 10.0, "half_z": 20.0}),
     vol("C", "tube", {"rmin": 0.0, "rmax": 8.0, "half_z": 10.0}, "M")),
    ("sphere r9 centred in tube r10, half_z 20",
     vol("M", "tube", {"rmin": 0.0, "rmax": 10.0, "half_z": 20.0}),
     vol("C", "sphere", {"rmin": 0.0, "rmax": 9.0}, "M")),
    ("sphere r5 centred in sphere r10 (cut, for comparison)",
     vol("M", "sphere", {"rmin": 0.0, "rmax": 10.0}),
     vol("C", "sphere", {"rmin": 0.0, "rmax": 5.0}, "M")),
]
for label, mother, child in cases:
    expect = g4regions.shape_volume(child) * 1e6
    print(f"  ({label}: the child is {expect:.6g} cm3, all of it inside)")
    say(label, spec_of([mother, child]))

print()
print("=" * 72)
print("D1b  Two round children that do not touch")
print("=" * 72)
box = vol("M", "box", {"half_x": 10.0, "half_y": 10.0, "half_z": 10.0})
a = vol("A", "sphere", {"rmin": 0.0, "rmax": 3.0}, "M", (-3, -3, 0))
b = vol("B", "sphere", {"rmin": 0.0, "rmax": 3.0}, "M", (1.6, 1.6, 0))
print(f"  centres {math.hypot(4.6, 4.6):.4g} cm apart, radii 3 + 3 = 6: they do not touch")
say("two spheres", spec_of([box, a, b]))

print()
print("=" * 72)
print("D2  The interface's distance from the uncut shape; V/A elsewhere from the cut")
print("=" * 72)
mother = vol("M", "box", {"half_x": 10.0, "half_y": 10.0, "half_z": 10.0})
child = vol("C", "box", {"half_x": 9.0, "half_y": 9.0, "half_z": 9.0}, "M")
spec = spec_of([mother, child])
r = spec.regions["M"]
outer = g4regions.outer_area(r.volume)
for x, y, area, dist in spec.interfaces() if hasattr(spec, "interfaces") else []:
    print(f"  interface {x}-{y}: distance {dist * 1e3:.4g} mm")
print(f"  M: V/A from its shape {g4regions.shape_volume(r.volume) / outer * 1e3:.4g} mm; "
      f"from its cut volume {r.volume_m3() / outer * 1e3:.4g} mm")
