"""
Reviewer's probes for stage 7b's 9531fd1: round 2 of 8ca2717's review and
round 1 of M0a.

    python tests/repro_stage7b_review2.py

Prints, never asserts; a refusal is printed, not raised. No window, no solver.
See problems_stage7b_review2.md.
"""
import ast
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4molecule as g  # noqa: E402
import g4props  # noqa: E402
import g4study  # noqa: E402

print("=" * 72)
print("C1  The window's material pick: does it go through picked_mixture?")
print("=" * 72)
src = open(os.path.join(ROOT, "g4spatialpage.py"), encoding="utf-8").read()
tree = ast.parse(src)
calls = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Call)
         and getattr(n.func, "attr", "") == "picked_mixture"]
built = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Call)
         and getattr(n.func, "attr", "") == "Mixture"]
print("  g4spatialpage calls picked_mixture at lines:", calls or "none")
print("  g4spatialpage builds g4molecule.Mixture(...) at lines:", built)
recipe = g.material("316 stainless steel")
as_window = g.Mixture([(g.lookup(n), a) for n, a in recipe.components],
                      recipe.density, recipe.basis)
print("  the mixture the window's RegionDialog builds for '316 stainless steel':"
      f" label {getattr(as_window, 'label', None)!r}; conductivity "
      f"{g4props.mixture_property('conductivity', as_window).value:.3g} "
      f"({g4props.mixture_property('conductivity', as_window).tier})")
saved = json.loads(json.dumps(as_window.to_dict()))
print("  its save holds a label:", "label" in saved, "| properties:", "properties" in saved)
via = g.picked_mixture("316 stainless steel", recipe.components, recipe.density, recipe.basis)[0]
print(f"  picked_mixture's mixture: label {via.label!r}; conductivity "
      f"{g4props.mixture_property('conductivity', via).value:.3g}")
for doc in ("ROADMAP.md", "HANDOFF.md"):
    if not os.path.exists(os.path.join(ROOT, doc)):
        # Both left the public tree; the repository's history keeps them.
        print(f"  {doc}: not in this tree (removed for the public release; history keeps it)")
        continue
    text = open(os.path.join(ROOT, doc), encoding="utf-8").read()
    paras = [p for p in text.replace("\r\n", "\n").split("\n\n") if "picked_mixture" in p]
    says = any(w in p for p in paras for w in ("piece 2", "does not call", "does not yet call",
                                               "not called by the window"))
    print(f"  {doc}: {len(paras)} paragraph(s) name picked_mixture; one says the window does not call it yet: {says}")

print()
print("=" * 72)
print("C2  A stored name over another density: the sentence")
print("=" * 72)
d = json.loads(json.dumps(g.material("Liquid sodium").mixture().to_dict()))
d["density"] = d["density"] * 1.01
print("  ", g.Mixture.from_dict(d).load_notes)

print()
print("=" * 72)
print("C3  A region that is a measured material by its parts: gaps it reports")
print("=" * 72)
for path in ("studies/20_ev_crash.json", "studies/16_quantum.json"):
    study = g4study.Study.from_dict(json.load(open(path, encoding="utf-8")))
    for line in study.spec().material_notes():
        print(f"  {path}: {line[:260]}")
