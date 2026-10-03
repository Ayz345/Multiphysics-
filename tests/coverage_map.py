"""The map `tests/hardline_select.py --map` selects run_all's groups by: which
functions of the tree each group runs, every Python process it starts
included (tests/coverage/sitecustomize.py, put on PYTHONPATH), and its wall
time traced. Retaken at every milestone commit (Gate's G1-B, stage 7).

    python tests/coverage_map.py <tree> <out.json> [group ...]

A group's entry: the functions (file, qualified name, first line) any of its
processes started, and its wall time traced.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

TREE = os.path.abspath(sys.argv[1])
OUT = os.path.abspath(sys.argv[2])
ONLY = set(sys.argv[3:])
COV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "coverage")

sys.path.insert(0, os.path.join(TREE, "tests"))
import run_all      # noqa: E402

rows = {}
for name, _what, expect in run_all.CHECKS:
    if ONLY and name not in ONLY:
        continue
    folder = tempfile.mkdtemp(prefix=f"cov_{name}_")
    env = dict(os.environ)
    env["PYTHONPATH"] = COV + os.pathsep + TREE + os.pathsep + env.get("PYTHONPATH", "")
    env["G4_COVERAGE_OUT"] = folder
    env["G4_COVERAGE_ROOT"] = TREE
    began = time.perf_counter()
    done = subprocess.run([sys.executable, os.path.join(TREE, "tests", f"test_{name}.py")],
                          cwd=TREE, env=env, capture_output=True, text=True)
    took = time.perf_counter() - began
    functions, processes = set(), 0
    for part in os.listdir(folder):
        with open(os.path.join(folder, part), encoding="utf-8") as handle:
            functions |= {tuple(x) for x in json.load(handle)}
        processes += 1
    shutil.rmtree(folder, ignore_errors=True)
    rows[name] = {"seconds": round(took, 2), "returncode": done.returncode,
                  "passed": done.returncode == 0 and (not expect or expect in done.stdout),
                  "processes": processes, "functions": sorted(functions)}
    print(f"{name:22s} {took:7.1f} s  rc {done.returncode}  processes {processes}  "
          f"functions {len(functions)}", flush=True)
# Where it was taken - the selection prints it (Gate's terms for B).
commit = subprocess.run(["git", "-C", TREE, "rev-parse", "--short", "HEAD"],
                        capture_output=True, text=True).stdout.strip()
dirty = len([line for line in subprocess.run(
    ["git", "-C", TREE, "status", "--short"], capture_output=True,
    text=True).stdout.splitlines() if line.strip()])
rows["__map__"] = {"commit": commit or "?", "dirty": dirty,
                   "groups": len(rows)}
with open(OUT, "w", encoding="utf-8") as handle:
    json.dump(rows, handle)
groups = {k: r for k, r in rows.items() if not k.startswith("__")}
print(f"{len(groups)} groups mapped, {sum(r['seconds'] for r in groups.values()):.0f} s traced")
