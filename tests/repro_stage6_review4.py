"""
repro_stage6_review4.py - probes for round 2 on stage 6, milestone 3 (commit
98548e4, the resolution of problems_stage6_review3.md). Prints what the code
does; a refusal is an outcome; nothing asserts. No solver (g4fem, in process).

    python tests/repro_stage6_review4.py          every probe
    python tests/repro_stage6_review4.py L2       only that

Round 1's own probes, tests/repro_stage6_review3.py, are the acceptance; these
look where the fixes did not have to go. Findings: problems_stage6_review4.md.
"""

import copy
import os
import shutil
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4cad                    # noqa: E402
import repro_stage6_review3 as r3   # noqa: E402

WORK = tempfile.mkdtemp(prefix="repro_stage6_r4_")
say, outcome = r3.say, r3.outcome


# ---------------------------------------------------------------------------
def L1():
    say("\nL1  a touching box whose `length` somebody stated: the block, and "
        "what the plan says of it")
    import g4domain
    import g4regions
    import test_method_contracts as contracts
    case = contracts.ThermalStack()
    pair = case.touching_boxes()
    box = pair.config["volumes"][0]
    say(f"    Core: {box['params']} {box.get('unit')}, Next beside it on x")
    for params in ({}, {"length": 0.5}, {"area": 2.0}):
        plan = case.plan(pair, params=dict(params))
        if not plan.ready():
            say(f"    stated {params}: not ready - {plan.problems[:1]}")
            continue
        domain = next(d for d in plan.coupled.domains
                      if isinstance(d, g4domain.HeatStack1D))
        block = domain._blocks["Core"][0]
        region = plan.coupled.region("Core")
        note = [n for n in plan.notes if "profile runs along" in n][0]
        tail = note[note.find("It is the box"):][:110]
        say(f"    stated {params}: block length {block.p('length'):.6g} m, "
            f"area {block.p('area'):.6g} m2, length x area "
            f"{block.p('length') * block.p('area'):.6g} m3 against the body's "
            f"{region.volume_m3():.6g}")
        say(f"      the plan: ...{tail}")


# ---------------------------------------------------------------------------
def three_slabs(path):
    """Three 20 x 20 mm slabs stacked on z, 5, 10 and 5 mm thick, one file."""
    import gmsh
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setString("Geometry.OCCTargetUnit", "M")
        gmsh.model.add("chain")
        for low, high in ((0.0, 0.005), (0.005, 0.015), (0.015, 0.020)):
            gmsh.model.occ.addBox(0, 0, low, 0.02, 0.02, high - low)
        gmsh.model.occ.synchronize()
        gmsh.write(path)
    finally:
        gmsh.finalize()
    return path


def L2():
    say("\nL2  three bodies in a chain: the middle one has two shared faces")
    path = outcome("three slabs written", lambda: three_slabs(
        os.path.join(WORK, "chain.brep")))
    if path is None:
        return
    found = outcome("describe_all", lambda: g4cad.describe_all(path, unit="m"))
    if found is None:
        return
    bodies, shared = found
    order = sorted(range(len(bodies)),
                   key=lambda i: bodies[i][1]["solid"]["centre"][2])
    names = {index: name for index, name in zip(order, ("A", "B", "C"))}
    volumes = []
    for index, (_name, record, faces) in enumerate(bodies):
        record = copy.deepcopy(record)
        if names[index] == "A":
            record["faces"] = {"under": [s for _t, s in faces
                                         if abs(s["centre"][2]) < 1e-12]}
        if names[index] == "C":
            record["faces"] = {"top": [s for _t, s in faces
                                       if abs(s["centre"][2] - 0.02) < 1e-12]}
        volumes.append({"name": names[index], "shape": "cad", "unit": "m",
                        "params": record})
    interfaces = [{"name": g4cad.interface_name(*(names[i] for i in
                                                  entry["between"])),
                   "between": sorted(names[i] for i in entry["between"]),
                   "faces": entry["faces"], "conformal": True}
                  for entry in shared]
    say(f"    interfaces: {[(i['name'], i['between']) for i in interfaces]}")
    geometry = {"volumes": volumes, "interfaces": interfaces}
    options = {"backend": "g4fem", "mesh_size": 0.002, "axis": "z", "cells": 4,
               "conductivity": {"A": 10.0, "B": 10.0, "C": 10.0},
               "where": ["A", "B", "C"],
               "boundary": {"A": {"under": 300.0}, "C": {"top": 400.0}}}

    def solved():
        line, answer = r3.solve(geometry, options,
                                heat={"A": 0.0, "B": 0.0, "C": 0.0},
                                bodies=("A", "B", "C"))
        say(f"      {line}")
        for note in answer.get("log", []):
            if "across" in note or "one system" in note:
                say(f"      {note[:260]}")
        return "exact: 300..325, 325..375, 375..400 K; 10 * 100 K / 0.02 m * " \
               "4e-4 m2 = 20 W through every face"
    outcome("no heat inside, 300 K under, 400 K on top, k = 10 everywhere",
            solved)
    say("  and B solved with A only, C left out:")
    options2 = dict(options, where=["A", "B"],
                    conductivity={"A": 10.0, "B": 10.0},
                    boundary={"A": {"under": 300.0}})

    def pair():
        line, answer = r3.solve(geometry, options2, heat={"A": 0.0, "B": 5.0},
                                bodies=("A", "B"))
        about = [n[:200] for n in answer.get("log", []) if "insulated" in n]
        return f"{line}; said of B|C: {about}"
    outcome("A + B, 5 W in B", pair)


PROBES = {"L1": L1, "L2": L2}

if __name__ == "__main__":
    asked = [word for word in sys.argv[1:] if not word.startswith("--")]
    say(f"repro_stage6_review4: root {ROOT}")
    for key in asked or list(PROBES):
        try:
            PROBES[key]()
        except Exception:
            say(f"  {key}: THE PROBE ITSELF BROKE")
            traceback.print_exc()
    shutil.rmtree(WORK, ignore_errors=True)
    shutil.rmtree(r3.WORK, ignore_errors=True)
