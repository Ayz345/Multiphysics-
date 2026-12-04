"""
Reviewer's probe for stage 7b's M0c (9b3b0f4), round 1: a liquid material
read by its parts, without a label.

    python tests/repro_stage7b_review6.py

Prints, never asserts. No window, no run. See problems_stage7b_review6.md.
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4catalog  # noqa: E402
import g4molecule as g  # noqa: E402
import g4props as p  # noqa: E402
import g4study  # noqa: E402

print("=" * 72)
print("F1  A liquid by its parts, with no label: what it reads as")
print("=" * 72)
for name in ("Liquid sodium", "FLiBe (Li-7)"):
    recipe = g.material(name)
    for label, m in (("labelled (Material.mixture, picked_mixture)", recipe.mixture()),
                     ("its parts, no label (every shipped file; the window's RegionDialog)",
                      g.Mixture([(g.lookup(n), a) for n, a in recipe.components],
                                recipe.density, recipe.basis))):
        bits = []
        for q in ("youngs_modulus", "displacement_energy", "viscosity"):
            v = p.mixture_property(q, m)
            bits.append(f"{q} {v.value:g} ({p.tier_word(v)})")
        print(f"  {name}, {label}:\n      phase {m.phase!r}, reads as {m.dominant_phase()!r}; " + "; ".join(bits))

print()
print("  Shipped bodies that are a liquid material by their parts, and what they read:")
for path in sorted(glob.glob("studies/*.json")):
    data = json.load(open(path, encoding="utf-8"))
    study = g4study.Study.from_dict(data)
    spec = study.spec()
    study.resolve(g4catalog.SystemView(spec))
    used = g4study.properties_used(study, spec)
    for body, region in spec.regions.items():
        m = region.mixture
        recipe = g.recipe_matching(m) if m is not None else None
        if recipe is None or getattr(recipe, "phase", "solid") != "liquid":
            continue
        solid_only = [q for q in used.get(body, {})
                      if q in p.PROPERTIES and not p.PROPERTIES[q].applies_to("liquid")]
        print(f"    {path}: {body} is {recipe.name} by its parts, reads as {m.dominant_phase()!r}; "
              f"reads {sorted(used.get(body, {}))}; solid-only among them: {solid_only or 'none'}")

if os.path.exists(os.path.join(ROOT, "HANDOFF.md")):
    handoff = open(os.path.join(ROOT, "HANDOFF.md"), encoding="utf-8").read()
    print("\n  HANDOFF says 'no longer read from their largest part':",
          "no longer read from their largest part" in handoff)
else:
    # HANDOFF.md left the public tree; the repository's history keeps it.
    print("\n  HANDOFF.md: not in this tree (removed for the public release; history keeps it)")
