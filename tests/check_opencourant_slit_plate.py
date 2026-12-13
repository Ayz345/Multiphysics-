"""Stage 10, piece 5: candidate 1's slit plate under P-1's blast, one mesh size a run.

    OPENCOURANT_PATH=<the unpacked release's OpenCourant folder> python tests/check_opencourant_slit_plate.py 1.5
    OPENCOURANT_PATH=<as above> python tests/check_opencourant_slit_plate.py 0.75 --isolid 18     E2 (1: E1)
    OPENCOURANT_PATH=<as above> python tests/check_opencourant_slit_plate.py 0.75 --nonlocal 1.5     C, LE_MAX mm
    OPENCOURANT_PATH=<as above> python tests/check_opencourant_slit_plate.py 0.75 --threads 8     the engine on 8
                                                                                       threads (1 by default)
    python tests/check_opencourant_slit_plate.py --self-test     the mesh at the three sizes and the deck, no solver

The case (S10B_PLAN_11 and its ERRATUM_1): a quarter of c1's exposed 300 mm x 300 mm (Granum et
al., EPJ Web of Conferences 183, 01032 (2018); C1_PDF_P3_5.txt l.82-84), 1.5 mm thick, of the brick test's AA6016-T4
(LAW131 with /FAIL/COCKCROFT, check_opencourant_failure.material, nothing tuned), as cubes of side h:
- the quarter [0, 0.15] x [0, 0.15] m, z through the thickness from 0 to 1.5 mm; x = 0 held in x and y = 0 in y
  (c1's double symmetry, l.118-122, and its quarter model, l.440-444), the outer edges x = 0.15 and y = 0.15 held in
  x, y and z at every node through the thickness (c1's boundary nodes fixed, l.441-444; bricks have no rotations);
- one slit of the four, a cross (Fig. 3's paths, P11_FIG3_PATHS.txt): an arm along y = 60 mm from x = 30 to
  90 mm and one along x = 60 mm from y = 30 to 90 mm, each a cut, not a gap (the 0.1 mm slit is under every size):
  the bricks on either side of an arm share no node along its inside, the crossing node has four copies, and each
  arm's end node stays shared, where the cut ends (P-5); no volume is removed, as c1's 270 000 elements are the full
  grid's, and no contact is written between the cut's faces;
- P-1's load as c1 applies it: Eq. (1), Pr(t) = Pmax (1 - t/td) exp(-b t/td) with R-1's printed fit (Table 2:
  446.2 kPa, 35.4 ms, 1.571; C1_PDF_P3_5.txt l.229), the shock's arrival at t = 0 (l.459-460), sampled every
  TABLE_STEP to END and one point more at RUN_END, as a pressure on the z = 0 faces (/SURF/SEG, P-4) pushing toward
  +z. The run ends at RUN_END = END + HISTORY_EVERY / 2 (piece 1's form): the engine stops at its end time
  before writing a history row there (P5_PLATE_15_DIAG.txt: the last of 200 rows at 1.990179e-3 s), so
  the schedule's 201 rows reach END itself. Recorded, not mended
  (the plan review's NOTE C): the fit's own impulse to td+ is 4984.6 kPa ms against Table 2's 4904.5 (1.6 %), and P-1's
  incident peak is 6.0 % above R-1's (l.229-230), which c1 assumes negligible (l.177-181);
- /ANIM/MASS on, the ANIM every FIELDS_EVERY, the plate centre's DZ every HISTORY_EVERY.
A deleted brick's face load ends with it: /PLOAD's Idel is left 0, which the starter sets to 1 (hm_read_pload.F
l.170-176 at cb760c2), and chkload.F cuts a segment whose nodes no longer lie on one active element (the review's
read, NOTE A); how often that check runs is NOT READ.

Reported at each size, not tested (P-7): the onset (the first ANIM time with a deleted brick; the failure
itself is up to 4 cycles plus one interval earlier), the separation (the first time the fragment holding the brick at
the origin holds no brick of the clamped edges), the deleted area (the deleted bricks' first-time volume over the
thickness, mm^2 of the quarter) and the class (torn out or not; for each arm end, the boundaries and arm ends its
component of deleted bricks reaches). Only the 1.5 mm run is ruled now; the finer sizes' timeouts are ruled
after its time.

Reds, in order: 2 no build (run_engines' not-here words); 3 the self-test, the build not the pinned release's, a size
with no ruled timeout, or C: under the launch line; 4 the run failed; 5 the ANIM files unread or not the model's;
6 the centre moves first toward -z, so the load's sign is not the plan's; 40 a listing holds a WARNING ID or ERROR ID
line: printed with the reports and judged after them. Red 2 alone may carry a not-here word.
"""

import json
import math
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for folder in (str(ROOT), str(HERE)):
    if folder not in sys.path:
        sys.path.insert(0, folder)

from check_opencourant_contact import say  # noqa: E402
from check_opencourant_failure import (engine_tail, failure_text, isolid_option, material, nonlocal_line,  # noqa: E402
                                       nonlocal_option, variant_tag)

QUARTER = 0.15              # m, half the exposed side (C1_PDF_P3_5.txt l.82-84)
THICK = 1.5e-3              # m (l.19)
ARM_FROM, ARM_TO, ARM_AT = 0.03, 0.09, 0.06     # m, the cross's arms (S10B_PLAN_11_ERRATUM_1)
SIZES = {"1.5": 1.5e-3, "0.75": 0.75e-3, "0.5": 0.5e-3}
BRICKS = {"1.5": 10000, "0.75": 80000, "0.5": 270000}        # the plan's table; c1's 270 000 at 0.5 mm (l.444-448)
RUN_SECONDS = {"1.5": 7200, "0.75": 3600, "0.5": 14400}       # P-9; 0.75 and 0.5 mm scaled from the 1.5 mm time
LAUNCH_FREE = {"1.5": 42e9, "0.75": 42e9, "0.5": 45e9}        # B free on the run's drive at the start (P-9)
# A variant's own solver timeout where RUN_SECONDS would cut it: Isolid 18 at 0.5 mm, about 24557 s of solver by its
# 0.75 mm run (2998.1 s against Isolid 24's 752.9 s, times Isolid 24's 6166.9 s at 0.5 mm), given about twice that.
VARIANT_SECONDS = {("0.5", 18): 50000}
MEMORY_STOP = 8e9           # B: the 0.75 mm peak working set x 27 / 8 over this is a STOP before 0.5 mm
PMAX, TD, B = 446.2e3, 35.4e-3, 1.571       # R-1's fit (Table 2)
IR_TABLE2 = 4904.5          # Pa s (kPa ms), Table 2's ir+
END = 2.0e-3                # s, c1's last frame (l.437)
RUN_END = END + 0.5e-5      # s, END + HISTORY_EVERY / 2: no history row on the run's end time
POLL_SECONDS = 2.0          # s: the engine's memory read this often while SOLVE runs
FRAME_SLACK = 1e-4          # of FIELDS_EVERY, 2.5e-9 s: a frame's time below its sample still "at" it
# the ANIM time is float32; its spacing near 2e-3 s is 2.33e-10 s, so a frame a little past its sample can
# read up to half of that, 1.16e-10 s, below it. 1e-4 of an interval is some ten spacings there, far inside half
# an interval (LINE_S10B_P5_CODE_10 MUST-1; 1e-6, 2.5e-11 s, was below the rounding)
TABLE_STEP = 1e-5           # s
HISTORY_EVERY = 1e-5        # s
FIELDS_EVERY = 2.5e-5       # s, 81 ANIM times to END


def run_seconds(size, isolid=24):
    """The solver's timeout for a size and the bricks' Isolid: VARIANT_SECONDS where it names them, else RUN_SECONDS."""
    return VARIANT_SECONDS.get((size, isolid), RUN_SECONDS[size])


def threads_option(argv):
    """(the engine's threads, the other arguments): --threads N at most once, N a whole number from 1 to this
    machine's processors, in digits; 1 when it is not given. Any other argument that starts with --threads
    (--threads=8 among them) is refused, as --isolid's are, so a count asked in another form never runs as 1."""
    threads, rest, seen, k = 1, [], 0, 0
    most = os.cpu_count() or 1
    message = f"--threads takes a whole number from 1 to {most}, this machine's processors, once"
    while k < len(argv):
        if argv[k].startswith("--threads") and argv[k] != "--threads":
            raise ValueError(message)
        if argv[k] != "--threads":
            rest.append(argv[k])
            k += 1
            continue
        seen += 1
        if seen > 1 or k + 1 >= len(argv) or argv[k + 1] not in {str(n) for n in range(1, most + 1)}:
            raise ValueError(message)
        threads = int(argv[k + 1])
        k += 2
    return threads, rest


RED = {
    3: "FAIL 3: {what}",
    4: "FAIL 4: the run failed ({kind}); its folder is kept: {folder}",
    40: "FAIL 40: the solver's listings hold {count} WARNING ID or ERROR ID line(s), each above with the reports; its "
        "folder is kept: {folder}",
    5: "FAIL 5: the ANIM files: {what}; its folder is kept: {folder}",
    6: "FAIL 6: the load's sign: {what}; its folder is kept: {folder}",
    41: "FAIL 41: the engine's thread count: {what}; its folder is kept: {folder}",
}

# The engine listing's own lines: its thread count and its ELAPSED TIME. The starter's listing (_0000) writes its
# count with dotted leaders, so these match the engine's form only.
ENGINE_THREADS = re.compile(r"^\s*NUMBER OF THREADS PER DOMAIN\s+(\d+)\s*$")
ENGINE_ELAPSED = re.compile(r"^\s*ELAPSED TIME\s+=\s+(\d+(?:\.\d+)?)\s+s\s*$")


class Red(Exception):
    """A red with its fixed message already formatted."""


def friedlander(t):
    """Eq. (1) with ta = 0 (C1_PDF_P3_5.txt l.152-163)."""
    return PMAX * (1 - t / TD) * math.exp(-B * t / TD)


def impulse(t):
    """The integral of Eq. (1) from 0 to t, closed form: Pmax td [exp(-b u) (u/b + (1 - b)/b^2) - (1 - b)/b^2]."""
    u = t / TD
    return PMAX * TD * (math.exp(-B * u) * (u / B + (1 - B) / B ** 2) - (1 - B) / B ** 2)


def load_table():
    """Eq. (1) every TABLE_STEP from 0 to END, then one point at RUN_END, so the table reaches the run's end."""
    count = round(END / TABLE_STEP)
    return [[t, friedlander(t)] for t in (round(k * TABLE_STEP, 12) for k in range(count + 1))] \
        + [[RUN_END, friedlander(RUN_END)]]


def peak_memory():
    """This process's peak working set by psutil as the engines' venv holds it, nothing installed:
    (psutil's version, the peak in B), or None if psutil does not import. The engine is a child process: its memory
    is not in this peak, which holds the model, the deck's writing (the face guard, NOTE A of LINE_S10B_P5_CODE_9)
    and the reading."""
    try:
        import psutil
    except ImportError:
        return None
    return psutil.__version__, psutil.Process().memory_info().peak_wset


def frames_by_sample(times):
    """One frame per ANIM sample k x FIELDS_EVERY, k = 0 to END / FIELDS_EVERY: the first frame at or past
    the sample (FRAME_SLACK of an interval below it, the times being single precision) and before the sample plus
    half an interval. Returns (taken, (sample index, frame index) pairs; missing, the samples with no frame; left,
    the frame indexes not taken)."""
    count = round(END / FIELDS_EVERY)
    taken, missing = [], []
    for k in range(count + 1):
        sample = k * FIELDS_EVERY
        hit = next((i for i, t in enumerate(times)
                    if sample - FRAME_SLACK * FIELDS_EVERY <= t < sample + 0.5 * FIELDS_EVERY), None)
        if hit is None:
            missing.append(k)
        else:
            taken.append((k, hit))
    used = {i for _k, i in taken}
    return taken, missing, [i for i in range(len(times)) if i not in used]


def sample_of(t):
    """The sample whose frames_by_sample window holds the time t, or None; the same inequality, so a stream
    that takes a frame when its sample has none yet takes what frames_by_sample takes (the windows do not overlap)."""
    count = round(END / FIELDS_EVERY)
    near = math.floor(t / FIELDS_EVERY + FRAME_SLACK)
    for k in (near - 1, near, near + 1):
        sample = k * FIELDS_EVERY
        if 0 <= k <= count and sample - FRAME_SLACK * FIELDS_EVERY <= t < sample + 0.5 * FIELDS_EVERY:
            return k
    return None


class EnginePeak:
    """A thread polling this process's children by psutil every `every` s while SOLVE runs
    (run_command unchanged), keeping the largest memory_info().peak_wset seen, its process's name and pid. A peak is
    monotone in its process, so the last poll misses only growth in the final interval. `polls` counts the polls
    that read a child; 0 of them is NOT READ."""

    def __init__(self, every=POLL_SECONDS):
        self.every, self.version, self.error = every, None, None
        self.peak, self.polls, self.tries, self.last = None, 0, 0, None
        self._stop, self._thread = threading.Event(), None

    def __enter__(self):
        try:
            import psutil
        except ImportError:
            return self
        self.version = psutil.__version__
        me, started = psutil.Process(), time.monotonic()

        def poll():
            try:
                while True:
                    self.tries += 1
                    seen = False
                    for child in me.children(recursive=True):
                        try:
                            peak, name = child.memory_info().peak_wset, child.name()
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            continue
                        seen = True
                        if self.peak is None or peak > self.peak[0]:
                            self.peak = (peak, name, child.pid)
                    if seen:
                        self.polls += 1
                        self.last = time.monotonic() - started
                    if self._stop.wait(self.every):
                        return
            except Exception as error:      # the thread's failure is printed, not lost
                self.error = repr(error)

        self._thread = threading.Thread(target=poll, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_exc):
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
        return False

    def line(self):
        if self.version is None:
            return "  the engine's peak working set: NOT READ (psutil does not import)"
        tail = f"; the poll thread failed: {self.error}" if self.error else ""
        if not self.polls or self.peak is None:
            return (f"  the engine's peak working set: NOT READ (psutil {self.version}: 0 of {self.tries} polls every "
                    f"{self.every:g} s read a child){tail}")
        return (f"  the engine's peak working set (psutil {self.version}, this process's children polled every "
                f"{self.every:g} s while SOLVE ran, the largest memory_info().peak_wset seen): {self.peak[0]} B, "
                f"{self.peak[1]} pid {self.peak[2]}; {self.polls} of {self.tries} polls read a child, the last at "
                f"{self.last:.1f} s of SOLVE{tail}")


def cuts_for(h):
    """The cross's arms as grid lines: (axis, the line's index, from, to); 'x' an arm along x at y = index h."""
    at, lo, hi = round(ARM_AT / h), round(ARM_FROM / h), round(ARM_TO / h)
    return [("x", at, lo, hi), ("y", at, lo, hi)]


def plate_model(size, cuts=None, split_ends=False, isolid=24, le_max=None):
    """The quarter at one size, with the given cuts (the cross by default; [] for none) and the grid it was made on.

    A grid node (i, j, k) is at (i h, j h, k h). A cut along x at line j = at from i = lo to hi separates the bricks
    below (row at - 1) from those above (row at) at the nodes lo < i < hi (and at lo and hi too when split_ends, which
    only the self-test's planted cut uses); a cut along y alike in i. A node's copy is its side of each cut through
    it; the copy below or left of every cut keeps the grid id, 1 + i + (n + 1) j + (n + 1)^2 k, and the others are
    numbered after the grid's, in the order the bricks meet them."""
    h = SIZES[size]
    n, layers = round(QUARTER / h), round(THICK / h)
    if not (math.isclose(n * h, QUARTER) and math.isclose(layers * h, THICK)):
        raise ValueError(f"{size} mm does not divide the quarter and the thickness")
    cuts = cuts_for(h) if cuts is None else cuts
    for _axis, at, lo, hi in cuts:
        if not 0 < at < n or not 0 <= lo < hi <= n:
            raise ValueError("a cut lies inside the quarter")
    grid = (n + 1) ** 2 * (layers + 1)
    extra = {}

    def node(i, j, k, bi, bj):
        sides = []
        for axis, at, lo, hi in cuts:
            along, line, own = (i, j, bj) if axis == "x" else (j, i, bi)
            inside = lo <= along <= hi if split_ends else lo < along < hi
            sides.append(int(own >= at) if line == at and inside else 0)
        base = 1 + i + (n + 1) * j + (n + 1) ** 2 * k
        if not any(sides):
            return base
        return extra.setdefault((base, tuple(sides)), grid + len(extra) + 1)

    elements, faces = [], []
    for bk in range(layers):
        for bj in range(n):
            for bi in range(n):
                corners = [node(i, j, k, bi, bj) for k in (bk, bk + 1)
                           for i, j in ((bi, bj), (bi + 1, bj), (bi + 1, bj + 1), (bi, bj + 1))]
                elements.append([1 + bi + n * bj + n * n * bk, *corners])
                if bk == 0:
                    faces.append(corners[:4])      # counterclockwise seen from +z: the pressure pushes toward +z
    coordinates = {1 + i + (n + 1) * j + (n + 1) ** 2 * k: (i * h, j * h, k * h)
                   for k in range(layers + 1) for j in range(n + 1) for i in range(n + 1)}
    nodes = [[nid, *coordinates[nid]] for nid in sorted(coordinates)]
    nodes += [[nid, *coordinates[base]] for (base, _sides), nid in sorted(extra.items(), key=lambda e: e[1])]
    on = {"axis": [], "sym_x": [], "sym_y": [], "clamp": []}
    for k in range(layers + 1):
        for j in range(n + 1):
            for i in range(n + 1):
                key = ("clamp" if i == n or j == n else "axis" if i == 0 and j == 0 else "sym_x" if i == 0
                       else "sym_y" if j == 0 else None)
                if key:
                    on[key].append(1 + i + (n + 1) * j + (n + 1) ** 2 * k)
    on["centre"] = [1]
    name = "SLIT" + size.replace(".", "P")
    model = {"name": name, "units": "SI", "frame": "body", "nodes": nodes,
             "parts": [{"id": 1, "name": "plate", "kind": "solid", "property": {"Isolid": isolid, "Ismstr": 0},
                        "elements": elements}],
             "material": material(le_max), "node_sets": on,
             "supports": [{"set": "axis", "fix": "xy"}, {"set": "sym_x", "fix": "x"}, {"set": "sym_y", "fix": "y"},
                          {"set": "clamp", "fix": "xyz"}],
             "load": {"kind": "pressure", "faces": faces, "table": load_table()},
             "times": {"end": RUN_END, "history_every": HISTORY_EVERY, "fields_every": FIELDS_EVERY, "anim_mass": True},
             "history": {"sets": ["centre"], "vars": ["DZ"]},
             "switches": {"contact": False, "erosion": False, "failure": True, "plasticity": True, "restart": False}}
    return model, {"h": h, "n": n, "layers": layers, "cuts": cuts, "copies": len(extra)}


def brick_id(grid, bi, bj, bk):
    return 1 + bi + grid["n"] * bj + grid["n"] ** 2 * bk


def mesh_problems(model, grid, cuts):
    """The review's NOTE C: what is wrong with the mesh against the intended cuts, [] if nothing. The
    quarter must be one fragment by shared nodes (piece 4's rule), or a cut has detached a piece; across each
    arm's inside no brick face may be shared, or the cut was not made; just past each arm's ends the face must be
    shared, or the cut runs on. No run result would show either of the first two."""
    import g4native
    cells = {e[0]: tuple(e[1:]) for e in model["parts"][0]["elements"]}
    problems = []
    fragments = g4native._oc_components(cells, lambda nodes: nodes)
    if len(fragments) != 1:
        problems.append(f"{len(fragments)} fragments by shared nodes, not 1")
    faces = g4native._OC_BRICK_FACES
    n, layers = grid["n"], grid["layers"]
    shared, open_ = [], []
    for axis, at, lo, hi in cuts:
        # across an arm along x: the brick below's +y face (corners 2, 3, 7, 6) against the one above's -y face
        # (0, 1, 5, 4); along y: the left brick's +x face (1, 2, 6, 5) against the right one's -x face (3, 0, 4, 7)
        mine, theirs = (faces[4], faces[2]) if axis == "x" else (faces[3], faces[5])
        for along in range(max(lo - 1, 0), min(hi + 1, n)):
            for bk in range(layers):
                a, b = ((brick_id(grid, along, at - 1, bk), brick_id(grid, along, at, bk)) if axis == "x"
                        else (brick_id(grid, at - 1, along, bk), brick_id(grid, at, along, bk)))
                same = {cells[a][i] for i in mine} == {cells[b][i] for i in theirs}
                if lo <= along < hi and same:
                    shared.append((axis, along, bk))
                elif not lo <= along < hi and not same:
                    open_.append((axis, along, bk))
    if shared:
        problems.append(f"{len(shared)} brick face(s) shared across an arm's inside, the first {shared[0]}")
    if open_:
        problems.append(f"{len(open_)} face(s) open just past an arm's end, the first {open_[0]}")
    return problems


def self_test():
    import g4native
    checks = 0
    for size in SIZES:
        model, grid = plate_model(size)
        n, layers, cuts = grid["n"], grid["layers"], grid["cuts"]
        _axis, _at, lo, hi = cuts[0]
        want_copies = (2 * (hi - lo - 1) - 1 + 2) * (layers + 1)     # two arms' insides, the crossing's 4 copies
        count = len(model["parts"][0]["elements"])
        if count != BRICKS[size] or grid["copies"] != want_copies \
                or len(model["nodes"]) != (n + 1) ** 2 * (layers + 1) + want_copies:
            raise Red(RED[3].format(what=f"the self-test: at {size} mm {count} bricks (the plan's: {BRICKS[size]}), "
                                         f"{grid['copies']} node copies (the cut's {want_copies})"))
        problems = mesh_problems(model, grid, cuts)
        if problems:
            raise Red(RED[3].format(what=f"the self-test: the {size} mm mesh: {'; '.join(problems)}"))
        say(f"  {size} mm: {n} x {n} x {layers} = {count} bricks, {len(model['nodes'])} nodes of which "
            f"{grid['copies']} the cut's copies; one fragment; the arms' {2 * (hi - lo) * layers} brick pairs share "
            f"no face, the pairs just past their ends do")
        checks += 3
    model, grid = plate_model("1.5")
    for word, (bad, made) in (("not made", plate_model("1.5", cuts=[])),
                              ("detaching", plate_model("1.5", cuts=[("x", grid["cuts"][0][1], 0, grid["n"])],
                                                        split_ends=True))):
        problems = mesh_problems(bad, made, grid["cuts"])
        need = "shared across" if word == "not made" else "fragments"
        if not any(need in p for p in problems):
            raise Red(RED[3].format(what=f"the self-test: a planted cut {word} is not caught ({problems})"))
    checks += 2
    table = load_table()
    to_end = table[:-1]
    trapezoid = sum(0.5 * (a[1] + b[1]) * (b[0] - a[0]) for a, b in zip(to_end, to_end[1:]))
    exact = impulse(END)
    fit = impulse(TD)
    if table[0] != [0.0, PMAX] or to_end[-1][0] != END or len(to_end) != round(END / TABLE_STEP) + 1 \
            or table[-1] != [RUN_END, friedlander(RUN_END)] or abs(trapezoid - exact) > 1e-7 * exact:
        raise Red(RED[3].format(what="the self-test: the load table is not Eq. (1) from 0 to END and one point at "
                                     "RUN_END, or its impulse is off the closed form"))
    # the run's end is half a history interval past END, so SOLVE's schedule asks END's row and no row lies
    # on the end
    every = HISTORY_EVERY
    if int(math.floor(RUN_END / every + 1e-9)) + 1 != round(END / every) + 1 \
            or not 0.4 * every < RUN_END - END < 0.6 * every:
        raise Red(RED[3].format(what=f"the self-test: the run's end {RUN_END!r} s does not give the schedule's "
                                     f"{round(END / every) + 1} rows"))
    # the run tables hold each size
    if not set(RUN_SECONDS) == set(LAUNCH_FREE) == set(SIZES) == set(BRICKS):
        raise Red(RED[3].format(what="the self-test: RUN_SECONDS, LAUNCH_FREE and SIZES do not name the same sizes"))
    checks += 1
    # frames by sample on planted times: a frame a cycle past each sample but sample 40 (none: a red), a
    # second frame after sample 41's (listed, not taken: one frame a sample), and one past the last sample's half
    # (listed, not taken); sample 79's frame 1e-10 s below it, as a float32 time can read, taken for it
    step = 1.9e-7
    below = 79 * FIELDS_EVERY - 1e-10
    planted = [0.0] + [k * FIELDS_EVERY + step for k in range(1, 81) if k not in (40, 79)] \
        + [below, 41 * FIELDS_EVERY + 2 * step, END + 0.6 * FIELDS_EVERY]
    planted.sort()
    taken, missing, left = frames_by_sample(planted)
    if missing != [40] or len(taken) != 80 or [planted[i] for i in left] != [41 * FIELDS_EVERY + 2 * step,
                                                                              END + 0.6 * FIELDS_EVERY] \
            or taken[-1] != (80, planted.index(80 * FIELDS_EVERY + step)) or taken[0] != (0, 0) \
            or (79, planted.index(below)) not in taken:
        raise Red(RED[3].format(what=f"the self-test: frames by sample on planted times ({missing}, {left})"))
    # the stream's choice on the same planted times, one frame at a time, is frames_by_sample's
    streamed = {}
    for i, t in enumerate(planted):
        k = sample_of(t)
        if k is not None and k not in streamed:
            streamed[k] = i
    if sorted(streamed.items()) != taken:
        raise Red(RED[3].format(what="the self-test: the stream's frames by sample are not frames_by_sample's"))
    # the poller reads a child that lives a second
    import subprocess
    with EnginePeak(every=0.1) as polled:
        subprocess.run([sys.executable, "-I", "-B", "-c", "import time; time.sleep(1.0)"], check=True)
    if not polled.polls or polled.peak is None or polled.peak[0] <= 0 or polled.error:
        if polled.version is not None:
            raise Red(RED[3].format(what=f"the self-test: the engine's poller read no child ({polled.line()})"))
    say(f"  the poller on a 1 s child, every 0.1 s:{polled.line()[len('  the engine' + chr(39) + 's'):]}")
    checks += 5 + (polled.version is not None)     # the poller counted where psutil imports
    say(f"  the load: {len(table)} points, Pr(0) {table[0][1]:.6g} Pa, Pr(END) {to_end[-1][1]:.6g} Pa, the last at "
        f"RUN_END {RUN_END!r} s {table[-1][1]:.6g} Pa; the run to RUN_END, 201 history rows to END; impulse to "
        f"END {trapezoid:.8g} Pa s by the table's trapezoid, {exact:.8g} closed form ({(trapezoid - exact) / exact:.2e}"
        f"); the fit's ir+ to td+ {fit:.6g} Pa s against Table 2's {IR_TABLE2:g} ({(fit - IR_TABLE2) / IR_TABLE2:+.2%}"
        f"), recorded, not mended")
    _name, starter, engines = g4native.opencourant_deck(model)
    lines = starter.split("\n")
    k = lines.index("/SURF/SEG/1")
    rows = lines[k + 2:k + 2 + grid["n"] ** 2]
    first = model["load"]["faces"][0]
    if lines[4] != "2612".rjust(10) or "/MAT/LAW131/1" not in lines or "/FAIL/COCKCROFT/1" not in lines \
            or rows[0] != "".join(g4native._oc_id(v) for v in [1, *first]) \
            or lines[k + 2 + grid["n"] ** 2] != "/FUNCT/1" \
            or "/SURF/PART/1" in lines or lines[lines.index("/PLOAD/1") + 2][:20] != "1".rjust(10) * 2 \
            or [line for line in lines if line.startswith("/BCS/")] != ["/BCS/1", "/BCS/2", "/BCS/3", "/BCS/4"]:
        raise Red(RED[3].format(what="the self-test: the 1.5 mm deck is not a 2612 deck with LAW131, Cockcroft, the "
                                     "z = 0 faces as /SURF/SEG/1 under /PLOAD/1, and four supports"))
    engine = engines[0].split("\n") if len(engines) == 1 else []
    if "/ANIM/MASS" not in engine:
        raise Red(RED[3].format(what="the self-test: the engine file holds no /ANIM/MASS"))
    runs = [engine[k + 1] for k, line in enumerate(engine) if line.startswith("/RUN/")]
    if runs != [format(RUN_END, ".17g")]:
        raise Red(RED[3].format(what=f"the self-test: the engine file runs to {runs}, not RUN_END {RUN_END!r} s"))
    # the first loaded face crossed (N1 N3 N2 N4, a bow-tie segment) is refused by the writer
    crossed = [first[0], first[2], first[1], first[3]]
    try:
        g4native.opencourant_deck(dict(model, load=dict(model["load"], faces=[crossed, *model["load"]["faces"][1:]])))
    except ValueError as refused:
        if "cyclic order" not in str(refused):
            raise Red(RED[3].format(what=f"the self-test: a crossed face is refused for another reason ({refused})"))
    else:
        raise Red(RED[3].format(what=f"the self-test: the crossed face {crossed} is written"))
    checks += 4
    say(f"PASS: self-test, {checks} checks: the quarter at 1.5, 0.75 and 0.5 mm (the brick counts, the cut's node "
        f"copies, one fragment, no face shared across the cross's arms and the faces past their ends shared); a "
        f"planted cut not made and a planted detaching cut, each caught; the load table on Eq. (1)'s closed form; the "
        f"1.5 mm deck's cards, /ANIM/MASS and its run to RUN_END; a planted crossed face, refused; the run's end "
        f"against the schedule's rows; frames by sample on planted times, and the stream's the same; the engine's "
        f"poller on a child")
    return 0


def reports(series, model, grid):
    """P-7: the onset, the separation, the deleted area and the class, from piece 4's configurations; the reducer
    run() streams, fed the list."""
    kept = PlateReports(grid)
    for c in series["configurations"]:
        kept.add(c)
    return kept.finish()


class PlateReports:
    """P-7's reports kept per frame, never the frames: the first configuration (its places and corners), the
    onset's time and count, the separation's time and pinches, the last frame's time and deleted ids. add() takes the
    taken frames in time order; finish() prints and returns what reports() did before."""

    def __init__(self, grid):
        n, layers = grid["n"], grid["layers"]
        self.grid = grid
        self.clamped = {brick_id(grid, bi, bj, bk) for bk in range(layers) for bj in range(n) for bi in range(n)
                        if bi == n - 1 or bj == n - 1}
        self.origin = brick_id(grid, 0, 0, 0)
        self.first = self.onset = self.separation = self.last = None

    def add(self, c):
        if self.first is None:
            self.first = c
        if self.onset is None and c.deleted:
            self.onset = (c.time, len(c.deleted))
        if self.separation is None:
            holding = next((members for members in c.fragments.values() if self.origin in members), None)
            if holding is not None and not self.clamped & set(holding):
                self.separation = (c.time, c.pinches)
        self.last = (c.time, tuple(c.deleted))

    def finish(self):
        import g4native
        grid, first, origin = self.grid, self.first, self.origin
        n, layers, h = grid["n"], grid["layers"], grid["h"]
        onset, separation = self.onset, self.separation
        last_time, last_deleted = self.last
        say(f"  onset: {'none to END' if onset is None else f't = {onset[0]!r} s, {onset[1]} brick(s)'} "
            f"(the failure itself up to 4 cycles plus one interval, {FIELDS_EVERY:g} s, earlier)")
        say(f"  separation: {'none to END' if separation is None else f't = {separation[0]!r} s'} (the fragment "
            f"holding brick {origin} at the origin holds no brick of the clamped edges)")
        volume = math.fsum(g4native._oc_brick_volume([first.places[nid] for nid in first.corners[eid]])
                           for eid in last_deleted)
        say(f"  deleted at t = {last_time!r} s: {len(last_deleted)} bricks, {volume * 1e9:.6g} mm^3 at the first "
            f"time, "
            f"{volume / THICK * 1e6:.6g} mm^2 over the thickness (the quarter); a deleted brick's face load ends with "
            f"it (hm_read_pload.F l.170-176, chkload.F; the review's NOTE A)")
        if separation is not None:
            say(f"  pinches at the separation: {separation[1]}")
        gone = {eid: first.corners[eid] for eid in last_deleted}
        groups = g4native._oc_components(gone, lambda nodes: nodes)
        _axis, at, lo, hi = grid["cuts"][0]
        ends = {"arm end x 30": (lo, at), "arm end x 90": (hi, at), "arm end y 30": (at, lo), "arm end y 90": (at, hi)}
        end_nodes = {word: {1 + i + (n + 1) * j + (n + 1) ** 2 * k for k in range(layers + 1)}
                     for word, (i, j) in ends.items()}
        for word, wanted in end_nodes.items():
            reached = set()
            for members in groups.values():
                if not any(set(first.corners[e]) & wanted for e in members):
                    continue
                for e in members:
                    bi, bj = (e - 1) % n, ((e - 1) // n) % n
                    reached |= {b for b, hit in (("x = 0", bi == 0), ("y = 0", bj == 0), ("x = 150 mm", bi == n - 1),
                                                 ("y = 150 mm", bj == n - 1)) if hit}
                    reached |= {other for other, nodes in end_nodes.items()
                                if other != word and set(first.corners[e]) & nodes}
            say(f"  class: from the {word} mm, the deleted bricks reach {sorted(reached) or 'nothing'}")
        say(f"  class: {'the centre torn out' if separation is not None else 'the centre not torn out'} by "
            f"t = {last_time!r} s (h = {h * 1e3:g} mm)")
        return {"onset": None if onset is None else onset[0], "separation": None if separation is None
                else separation[0], "deleted": len(last_deleted), "area_mm2": volume / THICK * 1e6}


def read_frames(folder, model, grid):
    """The run's ANIM files read one at a time by g4native.opencourant_frames, each frame's reports kept
    (PlateReports) and the frame dropped; the frames by sample chosen in the stream and checked against
    frames_by_sample on all the times. Returns (the reports, the seconds of reading). run() calls it after SOLVE;
    a record may call it on a kept folder, with no solver."""
    import g4native
    paths = sorted(Path(folder).glob(f"{model['name']}A[0-9][0-9][0-9]"))
    reading = time.monotonic()
    corners = {e[0]: tuple(e[1:]) for e in model["parts"][0]["elements"]}
    nodes = {row[0] for row in model["nodes"]}
    kept = PlateReports(grid)
    times, streamed, unlike = [], {}, False
    try:
        for i, c in enumerate(g4native.opencourant_frames(paths, "slit plate")):
            if i == 0:
                unlike = set(c.places) != nodes or c.corners != corners
            times.append(c.time)
            k = sample_of(c.time)
            if k is not None and k not in streamed:
                streamed[k] = i
                kept.add(c)
            if unlike:
                break
    except ValueError as error:
        raise Red(RED[5].format(what=str(error), folder=folder))
    if unlike:
        raise Red(RED[5].format(what="the ids or the corners by id are not the model's", folder=folder))
    read_seconds = time.monotonic() - reading
    say(f"  {len(paths)} ANIM files read one at a time in {read_seconds:.1f} s (each frame's reports kept, "
        f"the frame dropped), times {times[0]!r} to {times[-1]!r} s")
    taken, missing, left = frames_by_sample(times)
    if sorted(streamed.items()) != taken:
        raise Red(RED[5].format(what="the stream's frames by sample are not frames_by_sample's", folder=folder))
    say(f"  frames by sample: {len(times)} written, {len(taken)} taken for {round(END / FIELDS_EVERY) + 1} "
        f"samples to END, {len(left)} not taken")
    for k, i in taken:
        say(f"    sample {k}: {k * FIELDS_EVERY!r} s, frame {i + 1} at {times[i]!r} s")
    for i in left:
        say(f"    not taken: frame {i + 1} at {times[i]!r} s")
    if missing:
        raise Red(RED[5].format(what=f"no frame for the sample(s) {missing}", folder=folder))
    got = kept.finish()
    return got, read_seconds


def engine_threads(folder, threads):
    """(lines to say, what is wrong): each engine listing's thread count, read from the listing and not echoed
    from the option, beside its ELAPSED TIME. A listing that states no count, more than one, or another count than
    asked is wrong, and so is a folder with no engine listing."""
    said, wrong = [], []
    listings = [p for p in sorted(Path(folder).glob("*_[0-9][0-9][0-9][0-9].out")) if not p.stem.endswith("_0000")]
    if not listings:
        wrong.append("no engine listing in the folder")
    for listing in listings:
        lines = listing.read_text(encoding="utf-8", errors="replace").splitlines()
        counts = [(k + 1, int(m.group(1))) for k, line in enumerate(lines) for m in [ENGINE_THREADS.match(line)] if m]
        elapsed = [(k + 1, m.group(1)) for k, line in enumerate(lines) for m in [ENGINE_ELAPSED.match(line)] if m]
        stated = ", ".join(f"{n} (l.{k})" for k, n in counts) or "none"
        times = ", ".join(f"{s} s (l.{k})" for k, s in elapsed) or "none"
        said.append(f"  {listing.name}: threads per domain {stated}, {threads} asked; ELAPSED TIME {times}")
        if [n for _k, n in counts] != [threads]:
            wrong.append(f"{listing.name} states {stated} threads per domain, {threads} asked")
    return said, wrong


def run(size, build, isolid=24, le_max=None, threads=1):
    import g4native
    import check_opencourant_smoke as smoke
    self_test()
    try:
        smoke.check_build(build)
    except smoke.Red as red:
        raise Red(RED[3].format(what=f"the build is not the pinned release's ({red})"))
    if size not in RUN_SECONDS:
        raise Red(RED[3].format(what=f"no timeout is ruled for {size} mm yet (after the 1.5 mm time)"))
    free = shutil.disk_usage(tempfile.gettempdir()).free
    say(f"  {tempfile.gettempdir()}: {free} B free at the start, the launch line {LAUNCH_FREE[size]:.0f} B; the "
        f"solver's timeout {run_seconds(size, isolid)} s")
    if free < LAUNCH_FREE[size]:
        raise Red(RED[3].format(what=f"STOP: {free} B free, under the launch line {LAUNCH_FREE[size]:.0f} B"))
    if isolid != 24:
        say(f"  the bricks' Isolid {isolid}, a variant of S10B_PLAN_12 (method E); the shipped brick is 24")
    if le_max is not None:
        say(nonlocal_line(le_max))
    if threads != 1:
        say(f"  the engine on {threads} threads (--threads); the shipped check runs it on 1")
    model, grid = plate_model(size, isolid=isolid, le_max=le_max)
    folder = tempfile.mkdtemp(prefix=f"opencourant_slit_plate_{size}_" + variant_tag(isolid, le_max)
                              + (f"threads{threads}_" if threads != 1 else ""))
    path = os.path.join(folder, "model.json")
    with open(path, "x", encoding="utf-8") as handle:
        json.dump(model, handle)
    started = time.monotonic()
    engine = EnginePeak()
    try:
        with engine:
            result = g4native.NATIVE["opencourant"].SOLVE(
                None, {"model": path, "build": build, "timeout": run_seconds(size, isolid), "threads": threads},
                folder)
    except Exception as error:
        say(engine.line())
        engine_tail(folder)
        raise Red(RED[4].format(kind=failure_text(error), folder=folder))
    seconds = time.monotonic() - started
    say(engine.line())
    engine_tail(folder)
    warned = []
    for listing in sorted(Path(folder).glob("*_[0-9][0-9][0-9][0-9].out")):
        lines = listing.read_text(encoding="utf-8", errors="replace").splitlines()
        warned += [f"{listing.name} l.{k + 1}: {line.rstrip()}" for k, line in enumerate(lines)
                   if "WARNING ID" in line or "ERROR ID" in line]
    for line in warned[:50]:
        say("    " + line)
    if len(warned) > 50:
        say(f"    ... and {len(warned) - 50} more")
    counted, wrong = engine_threads(folder, threads)
    for line in counted:
        say(line)
    if wrong:
        raise Red(RED[41].format(what="; ".join(wrong), folder=folder))
    history = result["history"]
    values = history[str(model["node_sets"]["centre"][0])]
    moved = next((v for v in values if v != 0.0), None)
    if moved is None or moved < 0:
        raise Red(RED[6].format(what=f"the centre's first DZ off 0 is {moved!r} m, not toward +z", folder=folder))
    say(f"  the centre's DZ: first off 0 {moved:.4g} m; at the last row, t = {history['time'][-1]!r} s, "
        f"{values[-1]:.6g} m; largest {max(values):.6g} m")
    got, read_seconds = read_frames(folder, model, grid)
    size_bytes = sum(p.stat().st_size for p in Path(folder).rglob("*") if p.is_file())
    say(f"  run: {seconds:.1f} s of solver; {len(history['time'])} history rows; folder {folder}, {size_bytes} B")
    peak = peak_memory()
    if peak is None:
        say("  peak working set of this process: NOT READ (psutil does not import)")
    else:
        say(f"  peak working set of this process (psutil {peak[0]}, memory_info().peak_wset): {peak[1]} B")
        if size == "0.75":
            scaled = peak[1] * 27 / 8
            say(f"  the memory stop: that peak x 27 / 8 = {scaled:.0f} B against {MEMORY_STOP:.0f} B: "
                f"{'over: a STOP before 0.5 mm, for a ruling' if scaled > MEMORY_STOP else 'under'}")
    if warned:
        raise Red(RED[40].format(count=len(warned), folder=folder))
    say(f"PASS: OpenCourant {smoke.RELEASE} ({smoke.COMMIT[:7]}); c1's slit plate, the quarter at {size} mm "
        f"({BRICKS[size]} bricks), P-1's load toward +z; reported, not tested: onset {got['onset']!r} s, separation "
        f"{got['separation']!r} s, {got['deleted']} bricks deleted, {got['area_mm2']:.6g} mm^2; {seconds:.0f} s of "
        f"solver, {read_seconds:.0f} s of reading")
    return 0


def main(argv):
    try:
        import g4native
        if g4native.NATIVE.get("opencourant") is None:
            print("FAIL 0: no OpenCourant bridge", flush=True)
            return 1
    except Exception as error:
        print(f"FAIL 0: {type(error).__name__}", flush=True)
        return 1
    try:
        isolid, argv = isolid_option(argv)
        le_max, argv = nonlocal_option(argv)
        threads, argv = threads_option(argv)
    except ValueError as error:
        print(f"FAIL 0: {error}", flush=True)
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
    size = argv[0] if argv else ""
    if size not in SIZES:
        print(f"FAIL 0: the size is one of {', '.join(SIZES)} (mm), not {size!r}", flush=True)
        return 1
    build = (argv[1] if len(argv) > 1 else "") or os.environ.get("OPENCOURANT_PATH", "")
    if not build or not os.path.isdir(build):
        # Red 2, the one message that may read as not here, outside the guard.
        print(f"FAIL 2: OpenCourant is not runnable here: no build folder at {build or '<OPENCOURANT_PATH unset>'}",
              flush=True)
        return 1
    try:
        return run(size, os.path.abspath(build), isolid, le_max, threads)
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
