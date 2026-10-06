"""
Reviewer's probes for stage 7b's first commit (8ca2717), round 1.

    python tests/repro_stage7b.py

Prints, never asserts; a refusal is printed, not raised. No window, no model,
no solver. See problems_stage7b.md.
"""
import ast
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4molecule as g  # noqa: E402


def read(f):
    try:
        return {k: round(v, 4) for k, v in g.parse_formula(f).items()}
    except g.FormulaError as e:
        return f"REFUSED: {str(e)[:170]}"


print("=" * 72)
print("B1  A hydrate mark, then a full-stop water at the end")
print("=" * 72)
for f, meant in (("CuSO4*5H2O.2H2O", "CuSO4 + 7 H2O = O 11, H 14"),
                 ("CuSO4·5H2O.H2O", "CuSO4 + 6 H2O = O 10, H 12"),
                 ("CuSO4.5H2O.H2O", "CuSO4 + 6 H2O = O 10, H 12"),
                 ("CuSO4*7H2O", "CuSO4 + 7 H2O = O 11, H 14")):
    print(f"  {f!r:20} now {read(f)}   (written for {meant})")

print()
print("=" * 72)
print("B2  Whitespace other than a space before a number: the spelling offered")
print("=" * 72)
for f in ("CuSO4\t5H2O", "CuSO4 5H2O", "CuSO4 5H2O"):
    out = read(f)
    print(f"  {f!r:20} {out}")
    if isinstance(out, str):
        offered = [s for s in out.split("'") if "H2O" in s and s != f]
        again = {s: read(s) for s in offered}
        for s, r in again.items():
            print(f"      offered {s!r}: {'refused again' if isinstance(r, str) else r}")

print()
print("=" * 72)
print("B3  Writes to the volume list the contract scan does not see")
print("=" * 72)
sys.path.insert(0, HERE)
import test_placement as t  # noqa: E402
import g4placement  # noqa: E402


class Writes(ast.NodeVisitor):
    def __init__(self):
        self.found, self.stack = [], []

    def visit_FunctionDef(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    def visit_Call(self, node):
        f = node.func
        if (isinstance(f, ast.Attribute) and f.attr in ("append", "extend", "insert")
                and isinstance(f.value, ast.Call) and getattr(f.value.func, "attr", "") == "described"):
            self.found.append((node.lineno, ".".join(self.stack), f.attr))
        self.generic_visit(node)

    def visit_Assign(self, node):
        for target in node.targets:
            if (isinstance(target, ast.Subscript) and isinstance(target.value, ast.Call)
                    and getattr(target.value.func, "attr", "") == "described"):
                self.found.append((node.lineno, ".".join(self.stack), "[i] ="))
        self.generic_visit(node)


for path in sorted(glob.glob("*.py")):
    src = open(path, encoding="utf-8").read()
    w = Writes()
    w.visit(ast.parse(src))
    scanned = {line for line, _f in t.direct_reads(src, path)}
    for line, func, how in w.found:
        print(f"  {path}:{line} {func} described(...){'.' + how if how != '[i] =' else how}"
              f"  seen by the scan: {line in scanned}")
config = {"world": {}}
g4placement.described(config).append({"name": "Lost"})
print("  described(config).append on a config with no 'volumes': config now",
      config, "- the body is", "kept" if "volumes" in config else "LOST")
g4placement.add_described(config, {"name": "Kept"})
print("  add_described on the same config:", config)
