"""Stage 10, piece 4: the engine's own output read as configurations, with elements it deleted.

    OPENCOURANT_PATH=<the unpacked release's OpenCourant folder> python tests/check_opencourant_topology.py
    python tests/check_opencourant_topology.py --self-test     the writer and the VTK parser, no solver

The case (S10B_PLAN_8 (c) and (d), its ERRATUM_1, Gate's R-922 to R-933): piece 3's two bars
(check_opencourant_contact's bar_model) at 25 bricks a bar, stopped at piece 3's t1 and continued by a second engine
file that deletes, by /DEL/BRICK, the middle brick of bar 2 and bar 1's far-end brick. The run's ANIM files are read
by the app's reader
(g4native.opencourant_series): the ids, the deleted elements, the points no active cell uses (bar 1's far-end face),
the fragments (2 before the stop, 3 after), and the probe at each deleted brick's centre (a number before, unavailable
after). Then the build's converter anim_to_vtk makes a second reading of each file, parsed here, not by
read_vtk_export (R-923): ids, connectivity and EROSION_STATUS equal to the reader's, time and coordinates within the
converter's 6 significant digits.

Reds, in order: 1 the writer has no deletion key; 2 no build (run_engines' not-here words, so the tier skips it);
3 the writer's self-test, or the build not the pinned release's (piece 1's check_build); 4 the run failed or a
listing holds a WARNING ID (R-838); 5 the reader at each time; 6 deletion; 7 the points no active cell uses;
8 the fragments; 9 the probe; 10 the second reading. Red 2 alone may carry a not-here word; every other message
passes through `say`; any other exception prints "FAIL 0:" and its type name. A negative deleted flag byte is refused by the reader (R-931): if /DEL makes one, red 5 shows it, for Gate.
"""

import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for folder in (str(ROOT), str(HERE)):
    if folder not in sys.path:
        sys.path.insert(0, folder)

from check_opencourant_contact import bar_model, say, RUN_SECONDS, HISTORY_EVERY, STOP_INTERVALS  # noqa: E402

N = 25                                   # bricks a bar (R-926)
STOP = STOP_INTERVALS * HISTORY_EVERY    # piece 3's t1, the time engine file 2 starts and deletes at
GONE = (10001, 20013)                    # bar 1's far-end brick and bar 2's middle brick (bar_model's ids)
ANIM_TO_VTK = "exec/anim_to_vtk_win64.exe"

RED = {
    1: "FAIL 1: no deletion in the writer: g4native's OpenCourant writer refuses a model with deletions",
    3: "FAIL 3: the writer's self-test failed: {what}",
    4: "FAIL 4: the run failed ({kind}); its folder is kept: {folder}",
    40: "FAIL 4: the solver's listings hold {count} WARNING ID line(s), each above; its folder is kept: {folder}",
    5: "FAIL 5: the reader: {what}; its folder is kept: {folder}",
    6: "FAIL 6: deletion: {what}; its folder is kept: {folder}",
    7: "FAIL 7: points no active cell uses: {what}; its folder is kept: {folder}",
    8: "FAIL 8: fragments: {what}; its folder is kept: {folder}",
    9: "FAIL 9: the probe: {what}; its folder is kept: {folder}",
    10: "FAIL 10: the second reading: {what}; its folder is kept: {folder}",
}


class Red(Exception):
    """A red with its fixed message already formatted."""


def model():
    out = bar_model(N, stop=True)
    out["name"] = f"TOPO{N}"
    out["deletions"] = [{"at": STOP, "elements": list(GONE)}]
    return out


def bound(v):
    """Half a unit in the sixth significant digit of a value the converter printed (C++ stream default)."""
    return 0.0 if v == 0 else 0.5 * 10 ** (math.floor(math.log10(abs(v))) - 5)


def parse_vtk(text):
    """The converter's legacy VTK (anim_to_vtk.cpp l.947-1253): TIME, POINTS, CELLS, NODE_ID, ELEMENT_ID,
    EROSION_STATUS, read by their section words; each section's count from its own head line."""
    lines = text.splitlines()
    at = {}
    for i, line in enumerate(lines):
        words = line.split()
        if words and words[0] in ("TIME", "POINTS", "CELLS"):
            at[words[0]] = i
        elif words[:2] in (["SCALARS", "NODE_ID"], ["SCALARS", "ELEMENT_ID"], ["SCALARS", "EROSION_STATUS"]):
            at[words[1]] = i
    missing = [k for k in ("TIME", "POINTS", "CELLS", "NODE_ID", "ELEMENT_ID", "EROSION_STATUS") if k not in at]
    if missing:
        raise ValueError(f"the VTK holds no {', '.join(missing)}")
    n = int(lines[at["POINTS"]].split()[1])
    m = int(lines[at["CELLS"]].split()[1])
    return {"time": float(lines[at["TIME"] + 1]),
            "points": [tuple(float(v) for v in lines[at["POINTS"] + 1 + k].split()) for k in range(n)],
            "cells": [tuple(int(v) for v in lines[at["CELLS"] + 1 + k].split()[1:]) for k in range(m)],
            "node_ids": [int(lines[at["NODE_ID"] + 2 + k]) for k in range(n)],
            "element_ids": [int(lines[at["ELEMENT_ID"] + 2 + k]) for k in range(m)],
            "status": [int(lines[at["EROSION_STATUS"] + 2 + k]) for k in range(m)]}


def self_test():
    import g4native
    checks = 0
    _name, _starter, engines = g4native.opencourant_deck(model())
    if len(engines) != 2 or "/DEL/" in engines[0]:
        raise Red(RED[3].format(what="engine file 1 deletes, or there are not two engine files"))
    lines = engines[1].split("\n")
    if "/DEL/BRICK" not in lines or lines[lines.index("/DEL/BRICK") + 1] != "".join(str(e).rjust(10) for e in GONE):
        raise Red(RED[3].format(what="engine file 2 does not hold /DEL/BRICK and the two ids on one line"))
    checks += 1
    plain = bar_model(N, stop=True)
    if g4native.opencourant_deck(plain)[2][1] != engines[1].replace(
            "/DEL/BRICK\n" + "".join(str(e).rjust(10) for e in GONE) + "\n", "").replace(
            f"/RUN/TOPO{N}/", f"/RUN/BARS{N}/"):
        raise Red(RED[3].format(what="a model without deletions does not write piece 3's engine file"))
    checks += 1
    planted = [("not at a stop", dict(model(), deletions=[{"at": STOP / 2, "elements": [10001]}])),
               ("does not hold", dict(model(), deletions=[{"at": STOP, "elements": [99]}])),
               ("deleted twice", dict(model(), deletions=[{"at": STOP, "elements": [10001, 10001]}])),
               ("no card", dict(model(), switches=dict(model()["switches"], erosion=True)))]
    for words, bad in planted:
        try:
            g4native.opencourant_deck(bad)
        except ValueError as error:
            if words not in str(error):
                raise Red(RED[3].format(what=f"the {words!r} refusal does not name it"))
        else:
            raise Red(RED[3].format(what=f"a planted deletion ({words}) was written"))
        checks += 1
    sample = ("# vtk DataFile Version 3.0\nvtk output\nASCII\nDATASET UNSTRUCTURED_GRID\nFIELD FieldData 2\n"
              "TIME 1 1 double\n2.10511e-05\nCYCLE 1 1 int\n0\nPOINTS 2 float\n0 0 0\n1 0 0\n\nCELLS 1 3\n2 0 1\n\n"
              "CELL_TYPES 1\n3\n\nPOINT_DATA 2\nSCALARS NODE_ID int 1\nLOOKUP_TABLE default\n7\n9\n\nCELL_DATA 1\n"
              "SCALARS ELEMENT_ID int 1\nLOOKUP_TABLE default\n5\n\nSCALARS EROSION_STATUS int 1\n"
              "LOOKUP_TABLE default\n0\n")
    got = parse_vtk(sample)
    if (got["time"], got["node_ids"], got["cells"], got["element_ids"], got["status"]) != (
            2.10511e-05, [7, 9], [(0, 1)], [5], [0]):
        raise Red(RED[3].format(what="the VTK parser on a planted file"))
    checks += 1
    say(f"PASS: self-test, {checks} checks: the writer (/DEL/BRICK in engine file 2 only, a model without deletions "
        f"as piece 3's, {len(planted)} planted refusals, each named), the VTK parser on a planted file")
    return 0


def run(build):
    import g4native
    import check_opencourant_smoke as smoke
    self_test()
    try:
        smoke.check_build(build)
    except smoke.Red as red:
        raise Red(RED[3].format(what=f"the build is not the pinned release's ({red})"))
    folder = tempfile.mkdtemp(prefix=f"opencourant_topology_{N}_")
    case = model()
    path = os.path.join(folder, "model.json")
    with open(path, "x", encoding="utf-8") as handle:
        json.dump(case, handle)
    started = time.monotonic()
    try:
        g4native.NATIVE["opencourant"].SOLVE(None, {"model": path, "build": build, "timeout": RUN_SECONDS}, folder)
    except Exception as error:
        raise Red(RED[4].format(kind=type(error).__name__, folder=folder))
    seconds = time.monotonic() - started
    warned = []
    for listing in sorted(Path(folder).glob("*_[0-9][0-9][0-9][0-9].out")):
        lines = listing.read_text(encoding="utf-8", errors="replace").splitlines()
        warned += [f"{listing.name} l.{k + 1}: {line.rstrip()}" for k, line in enumerate(lines) if "WARNING ID" in line]
    if warned:
        for line in warned:
            say("    " + line)
        raise Red(RED[40].format(count=len(warned), folder=folder))
    paths = sorted(Path(folder).glob(f"{case['name']}A[0-9][0-9][0-9]"))
    try:
        series = g4native.opencourant_series(paths, "bars")
    except ValueError as error:
        raise Red(RED[5].format(what=str(error), folder=folder))
    configurations = series["configurations"]
    node_ids = {n[0] for n in case["nodes"]}
    corners = {e[0]: tuple(e[1:]) for part in case["parts"] for e in part["elements"]}
    first = configurations[0]
    if set(first.places) != node_ids or first.corners != corners:
        raise Red(RED[5].format(what="the ids or the corners by id are not the model's", folder=folder))
    before = [c for c in configurations if c.time < STOP]
    after = [c for c in configurations if c.time > STOP]
    if not before or not after:
        raise Red(RED[6].format(what=f"no output time on both sides of the stop ({[c.time for c in configurations]})",
                                folder=folder))
    if any(c.deleted for c in before) or any(set(c.deleted) != set(GONE) for c in after):
        raise Red(RED[6].format(what=f"deleted before {[c.deleted for c in before]}, after {[c.deleted for c in after]}"
                                     f", not none and {list(GONE)}", folder=folder))
    face = {n for n in corners[GONE[0]]} - {n for e, c in corners.items() if e != GONE[0] for n in c}
    if any(c.unused for c in before) or any(set(c.unused) != face for c in after):
        raise Red(RED[7].format(what=f"after the stop {[sorted(c.unused) for c in after]}, not bar 1's far-end face "
                                     f"{sorted(face)}", folder=folder))
    if any(len(c.fragments) != 2 for c in before) or any(len(c.fragments) != 3 for c in after):
        raise Red(RED[8].format(what=f"{[len(c.fragments) for c in configurations]} fragments, not 2 before the stop "
                                     f"and 3 after", folder=folder))
    for eid in GONE:
        for c in (before[-1], after[0]):
            centre = tuple(sum(c.places[n][k] for n in corners[eid]) / 8 for k in range(3))
            values = {n: v[0] for n, v in c.displacement.items()}
            answer = c.probe(centre, values)
            gone = isinstance(answer, g4native.OpenCourantUnavailable)
            if gone != (c.time > STOP) or (gone and answer.element != eid):
                raise Red(RED[9].format(what=f"brick {eid}'s centre at t = {c.time!r} s answered {answer!r}",
                                        folder=folder))
    exe = os.path.join(build, *ANIM_TO_VTK.split("/"))
    second = Path(folder) / "anim_to_vtk"
    second.mkdir()
    for p, c in zip(paths, configurations):
        target = second / (p.name + ".vtk")
        with open(target, "x", encoding="utf-8") as out:
            done = subprocess.run([exe, str(p)], stdout=out, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                  timeout=60, text=True)
        if done.returncode or done.stderr.strip():
            raise Red(RED[10].format(what=f"{p.name}: exit {done.returncode}, stderr {done.stderr.strip()[:200]!r}",
                                     folder=folder))
        theirs = parse_vtk(target.read_text(encoding="utf-8"))
        anim = g4native.opencourant_anim(p)
        block = anim["bricks"]
        if (theirs["node_ids"] != list(anim["node_ids"]) or theirs["element_ids"] != list(block["ids"])
                or theirs["cells"] != [tuple(cell) for cell in block["cells"]]
                or theirs["status"] != [int(a) for a in block["active"]]):
            raise Red(RED[10].format(what=f"{p.name}: ids, connectivity or EROSION_STATUS differ from the reader's",
                                     folder=folder))
        worst = max([abs(c.time - theirs["time"]) / bound(theirs["time"]) if theirs["time"] else 0.0]
                    + [abs(a - b) / bound(b) if b else abs(a) for p_, q in zip(anim["points"], theirs["points"])
                       for a, b in zip(p_, q)])
        if worst > 1:
            raise Red(RED[10].format(what=f"{p.name}: the time or a coordinate is {worst:.3f} of the 6-digit bound "
                                          f"from the reader's", folder=folder))
    say(f"  run: {seconds:.1f} s; {len(configurations)} output times {[c.time for c in configurations]}; deleted after "
        f"the stop {sorted(after[0].deleted)}; points no active cell uses {sorted(after[0].unused)}; fragments "
        f"{[sorted(c.fragments) for c in configurations]}; pinches {[c.pinches for c in configurations]}; changes "
        f"{series['changes']}; origins {series['origins']}; folder {folder}")
    say(f"PASS: OpenCourant {smoke.RELEASE} ({smoke.COMMIT[:7]}); two bars at {N} bricks a bar, two bricks deleted "
        f"by /DEL/BRICK at the stop: the reader's ids are the model's; deleted exactly those after the stop; bar 1's "
        f"far-end face kept beside the mesh; fragments 2 then 3; the probe a number before and unavailable after; "
        f"the converter's second reading equal; {seconds:.0f} s of solver")
    return 0


def main(argv):
    try:
        import g4native
        bridge = g4native.NATIVE.get("opencourant")
        if bridge is None or bridge.SOLVE is None or not hasattr(g4native, "opencourant_series"):
            say(RED[1])
            return 1
        try:
            g4native.opencourant_deck(model())
        except ValueError:
            say(RED[1])
            return 1
    except Exception as error:
        print(f"FAIL 0: {type(error).__name__}", flush=True)
        return 1
    if "--self-test" in argv:
        try:
            return self_test()
        except Red as red:
            say(str(red))
            return 1
        except Exception as error:
            print(f"FAIL 0: {type(error).__name__}", flush=True)
            return 1
    build = (argv[0] if argv and not argv[0].startswith("-") else "") or os.environ.get("OPENCOURANT_PATH", "")
    if not build or not os.path.isdir(build):
        # Red 2, the one message that may read as not here (Gate's R-778, R-780), outside the guard.
        print(f"FAIL 2: OpenCourant is not runnable here: no build folder at {build or '<OPENCOURANT_PATH unset>'}",
              flush=True)
        return 1
    try:
        return run(os.path.abspath(build))
    except Red as red:
        try:
            say(str(red))
        except Exception as error:
            print(f"FAIL 0: {type(error).__name__}", flush=True)
        return 1
    except Exception as error:
        print(f"FAIL 0: {type(error).__name__}", flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
