"""Stage 10, piece 3: the OpenCourant bridge on two elastic bars meeting end to end, and a run stopped and restarted.

    OPENCOURANT_PATH=<the unpacked release's OpenCourant folder> python tests/check_opencourant_contact.py
    python tests/check_opencourant_contact.py --self-test     the reference, the writer, the reader, no solver

The reference (S10B_PLAN_7 (a), Gate's R-855 to R-857): W. Goldsmith, Impact (Edward Arnold, 1960), section 3.5,
p.38-41, read as the Internet Archive's OCR text: two plane-ended elastic bars of one material and section, in the
one-dimensional theory of section 3.4 (Eq. (3.46), c0^2 = E/rho; Eq. (3.49), |sigma| = rho c0 v for a wave in one
direction). For equal lengths L (p.41) the contact stress is uniform, (1/2) rho c0 (v1 - v2), the reflected waves
end the collision at 2L/c0 and the bars exchange their velocities. Restated here, not copied.

The case (R-855): two bars 0.10 m long, 10 x 10 mm, E 70 GPa, rho 2700 kg/m3, nu 0 (so a free-sided solid bar has
no lateral strain and its dilatational speed is c0), bar 1 at 2 m/s along +x against bar 2 at rest, their faces
2e-05 m apart at t = 0; one 8-node brick across (Isolid 17), 25, 50 and 100 along each bar; the contact
/INTER/TYPE7 with Istf 1000, Stfac 1, Igap 1000, Gapmin 1e-05 m, Idel 1000, Inacti 1000, VIS_S 0.05 (the solver's
default, written), friction 0.

What is compared at 100 a bar (R-856): the plateau of the interface's normal force over the area, the mean over the
middle half of the contact, within 2 percent of (1/2) rho c0 v1; the contact time, from the force's up-crossing to
its down-crossing of half the plateau by linear interpolation, within 2 percent of 2L/c0; the impulse (the
interface's cumulative impulse column, its last value minus its first, R-889) within 2 percent of rho A L v1
(R-868); each bar's average velocity after separation
within 2 percent of v1 of its exchanged value (bar 1 at 0, bar 2 at v1); R-821's mesh condition on the plateau and
the contact time. Printed beside: bar 2's momentum change, the energy that left the bars, the largest penetration
over Gapmin (red at 1 or more, R-854).

The restart (R-851 to R-853): at 100 a bar, run A whole and run B stopped at t1 = 114 history intervals (2.85e-05
s) and continued by a second engine file. Their time histories are compared as the Tnn records decoded as
big-endian 4-byte IEEE values, the decoder first checked against th_to_csv's CSV to its 7 printed digits; each
column under its rule (R-852): compared as values within one single-precision ulp, |a - b| <= 2^-23 max(|a|, |b|)
with a floor of 2^-23 times the column's largest magnitude for a column crossing zero; the bit-equal count printed.

Reds, in order: 1 no contact in the writer; 2 no build (run_engines' not-here words, so the tier skips it); 3 the
reference's self-test; 4 the writer's; 5 the build not the pinned release's (piece 1's check_build); 6 a run failed
or a listing holds a WARNING ID (R-838); 7 a history unreadable, or the decoder unmatched (a STOP, R-851); 8 the
force of the wrong sign or size, a STOP (R-856); 9 a comparison outside its band; 10 the restart. As the plate
check: red 2 alone may carry a not-here word; every other message passes through `say`; any other exception prints
"FAIL 0:" and its type name.
"""

import json
import math
import os
import struct
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for folder in (str(ROOT), str(HERE)):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import run_engines  # noqa: E402

NOT_HERE = tuple(run_engines.NOT_HERE)

L = 0.10                    # m, each bar (R-855)
SIDE = 0.010                # m, the square section
AREA = SIDE * SIDE
E, NU, RHO = 70.0e9, 0.0, 2700.0
V1 = 2.0                    # m/s, bar 1 against bar 2 at rest
FACE_GAP = 2.0e-5           # m, between the faces at t = 0
MESHES = (25, 50, 100)      # bricks along each bar
HISTORY_EVERY = 2.5e-7      # s
STOP_INTERVALS = 114        # R-853: t1 on a sample time
CONTACT = {"Istf": 1000, "Stfac": 1.0, "Igap": 1000, "Gapmin": 1.0e-5, "Idel": 1000, "Inacti": 1000,
           "VIS_S": 0.05}   # R-855
SOLID = {"Isolid": 17, "Ismstr": 0}
# R-856; the impulse band moved from 0.01 to 0.02 after the runs (R-868, the owner's ruling, 9 Dec): the impulse and the
# velocities after are one quantity, the momentum the bars exchange
BAND = {"plateau": 0.02, "contact_time": 0.02, "impulse": 0.02, "velocity": 0.02}
MESH_FLOOR = 0.001          # R-821
RUN_SECONDS = 600.0
PART_VARS = ("VX", "XMOM", "KE", "IE")
CONTACT_VARS = ("FNX", "FNY", "FNZ", "CE_ELAST")
# R-852: every column is compared as values until the first restart run shows it reset at the stop and HELP or a
# listing states the reset; a move is recorded in S10B_P3.md. {label: "increment" or "left out"}
COLUMN_RULES = {}

RED = {
    1: "FAIL 1: no contact in the writer: g4native's OpenCourant writer refuses a model with a contact",
    3: "FAIL 3: the reference's self-test failed: {what}",
    4: "FAIL 4: the writer's self-test failed: {what}",
    5: "FAIL 5: the build is not the pinned release's (piece 1's check_build: {what})",
    6: "FAIL 6: run {run} failed ({kind}); its folder is kept: {folder}",
    60: "FAIL 6: run {run}: the solver's listings hold {count} WARNING ID line(s), each above; its folder is kept: "
        "{folder}",
    7: "FAIL 7: run {run}'s history could not be read ({kind}); its folder is kept: {folder}",
    71: "FAIL 7 (STOP): run {run}: the decoded records do not match th_to_csv's table ({what}); its folder is kept: "
        "{folder}",
    8: "FAIL 8 (STOP): run {run}: {what}; its folder is kept: {folder}",
    9: "FAIL 9: {what}",
    10: "FAIL 10: the restart: {what}",
    70: "FAIL 7: the reader's self-test failed: {what}",
}


class Red(Exception):
    """A red with its fixed message already formatted."""


def say(message):
    """Print a message that must not read as 'not here' to run_engines (Gate's R-778)."""
    if any(word in message for word in NOT_HERE):
        raise ValueError("a message would carry a not-here word")
    print(message, flush=True)


# ---- the reference ---------------------------------------------------------------------------------------------

def reference():
    """Goldsmith p.41 for equal bars, v2 = 0: c0, the contact stress, the contact time, the impulse."""
    c0 = math.sqrt(E / RHO)
    stress = 0.5 * RHO * c0 * V1
    return {"c0": c0, "stress": stress, "force": stress * AREA, "contact_time": 2 * L / c0,
            "impulse": RHO * AREA * L * V1}


def times(stop=False):
    """The schedule: the end half an interval past the sample after 5e-6 s + 2 x 2L/c0; t1 on a sample (R-853)."""
    span = 5.0e-6 + 2 * reference()["contact_time"]
    end = (math.ceil(span / HISTORY_EVERY) + 0.5) * HISTORY_EVERY
    # the listing prints every cycle, so engine 1's last step and engine 2's first are read (R-853)
    out = {"end": end, "history_every": HISTORY_EVERY, "fields_every": end / 4, "step_scale": 0.9,
           "print_every": 1}
    if stop:
        out["stops"] = [STOP_INTERVALS * HISTORY_EVERY]
    return out


def bar_model(n, stop=False):
    """Two bars along x, n bricks each, one across; bar 1 ends at x = -FACE_GAP, bar 2 starts at x = 0."""
    corners = [(-SIDE / 2, -SIDE / 2), (SIDE / 2, -SIDE / 2), (SIDE / 2, SIDE / 2), (-SIDE / 2, SIDE / 2)]
    h = L / n
    nid = lambda bar, i, c: bar * 100000 + 4 * i + c + 1   # noqa: E731
    starts = {1: -FACE_GAP - L, 2: 0.0}
    nodes = [[nid(bar, i, c), starts[bar] + i * h, y, z]
             for bar in (1, 2) for i in range(n + 1) for c, (y, z) in enumerate(corners)]
    # 1-2-3-4 on station i, counterclockwise seen from +x, 5-8 the same on station i + 1
    parts = [{"id": bar, "name": f"bar{bar}", "kind": "solid", "property": dict(SOLID),
              "elements": [[bar * 10000 + i + 1] + [nid(bar, i, c) for c in range(4)]
                           + [nid(bar, i + 1, c) for c in range(4)] for i in range(n)]}
             for bar in (1, 2)]
    parts[0]["initial_velocity"] = [V1, 0.0, 0.0]
    return {
        "name": f"BARS{n}", "units": "SI", "frame": "body", "nodes": nodes, "parts": parts,
        "material": {"law": "elastic", "density": RHO, "E": E, "nu": NU},
        "node_sets": {"bar1_face": [nid(1, n, c) for c in range(4)], "bar2_face": [nid(2, 0, c) for c in range(4)]},
        # bar 2's face with its normal out of bar 2 (-x): written the other way, the starter renumbers it with its
        # WARNING 3025 (the first contact run, 9 Dec; S10B_P3.md), which R-838 makes a red
        "contacts": [{"name": "bars", "secondary": "bar1_face",
                      "main": [[nid(2, 0, 0), nid(2, 0, 3), nid(2, 0, 2), nid(2, 0, 1)]], "friction": 0.0}],
        "times": times(stop),
        "history": {"sets": ["bar1_face", "bar2_face"], "vars": ["DX"],
                    "parts": ["bar1", "bar2"], "part_vars": list(PART_VARS),
                    "contacts": ["bars"], "contact_vars": list(CONTACT_VARS)},
        "switches": {"contact": True, "erosion": False, "failure": False, "plasticity": False, "restart": stop},
        "opencourant": {"parith": "ON", "contact": dict(CONTACT)},
    }


# ---- the measures ----------------------------------------------------------------------------------------------

def crossings(times, values, level, up):
    """The times the values cross `level` upward (or downward), each by linear interpolation between two samples."""
    out = []
    for i in range(len(values) - 1):
        a, b = values[i] - level, values[i + 1] - level
        if (up and a < 0 <= b) or (not up and a > 0 >= b):
            out.append(times[i] + (times[i + 1] - times[i]) * a / (a - b))
    return out


def contact_measure(times, impulse):
    """
    The interface's force from its time history and the contact it makes.

    /TH/INTER's normal force column holds the impulse summed from t = 0, in N s (the first contact run, 9 Dec: it
    rises through the contact to the bars' momentum change and holds after; S10B_P3.md). So the force over each
    interval is its change over the interval, set at the interval's middle. The contact window is where that force
    is above half its plateau, by linear interpolation (R-856): from the first up-crossing to the last
    down-crossing, after which the force stays under half the plateau to the run's end (Gate's R-860: a ringing
    onset crosses inside the rise). The plateau is the mean over the window's middle half; the two are found
    together, starting from half the largest force, three passes.
    """
    mids = [(times[i] + times[i + 1]) / 2 for i in range(len(times) - 1)]
    force = [(impulse[i + 1] - impulse[i]) / (times[i + 1] - times[i]) for i in range(len(times) - 1)]
    level = 0.5 * max(force)
    for _ in range(3):
        ups = crossings(mids, force, level, True)
        if not ups:
            raise ValueError("the force never rises past half its plateau")
        downs = [t for t in crossings(mids, force, level, False) if t > ups[0]]
        if not downs:
            raise ValueError("the force never falls back past half its plateau")
        if ups[-1] > downs[-1]:
            raise ValueError("the force is over half its plateau at the run's end")
        up, down = ups[0], downs[-1]
        span = down - up
        inside = [f for t, f in zip(mids, force) if up + span / 4 <= t <= down - span / 4]
        if not inside:
            raise ValueError("no sample in the contact's middle half")
        plateau = sum(inside) / len(inside)
        level = 0.5 * plateau
    return {"up": up, "down": down, "contact_time": down - up, "plateau": plateau, "samples": len(inside),
            "impulse": impulse[-1] - impulse[0], "peak_force": max(force), "crossings": (len(ups), len(downs))}


def mesh_condition(values, ref):
    """R-821: (passes, sentence) for one quantity's values at 25, 50 and 100 a bar."""
    d1, d2 = abs(values[1] - values[0]), abs(values[2] - values[1])
    if d1 <= MESH_FLOOR * abs(ref):
        return True, f"converged: the 25-to-50 change {d1 / abs(ref):.2e} of the reference is below {MESH_FLOOR:g}"
    return d2 < d1, f"25-to-50 change {d1 / abs(ref):.2e}, 50-to-100 change {d2 / abs(ref):.2e} of the reference"


def column(history, words, what):
    """The one column whose label's words begin with `words`."""
    found = [k for k in history if k.split()[:len(words)] == list(words)]
    if len(found) != 1:
        raise ValueError(f"{len(found)} columns for {what}, not 1")
    return history[found[0]]


def interface_columns(history):
    """th_to_csv labels the interface's variables by column number ("contacts 1 bars var 32"), not by name. The engine
    writes them in the order of their codes in the starter's /TH/INTER table, not the deck's (hm_read_thvarc.F
    l.162-168 at cb760c2; P5_BRICK_DIAG.txt); CONTACT_VARS are ascending there (VARIN, hm_read_thgrou.F l.1155-1162:
    FNX 1, FNY 2, FNZ 3, CE_ELAST 26), so laid in their own order on the ascending columns each takes its own."""
    found = sorted((int(k.split()[-1]), k) for k in history if k.split()[:4] == ["contacts", "1", "bars", "var"])
    if len(found) != len(CONTACT_VARS):
        raise ValueError(f"{len(found)} interface columns, not {len(CONTACT_VARS)}")
    return {name: history[key] for name, (_n, key) in zip(CONTACT_VARS, found)}


def measure(history, n):
    """Everything R-856 compares and prints beside, from one run's merged history."""
    model = bar_model(n)
    t = history["time"]
    inter = interface_columns(history)
    got = contact_measure(t, inter["FNX"])
    after = [k for k, tk in enumerate(t) if tk >= got["down"] + (t[-1] - got["down"]) / 2]
    if len(after) < 2:
        raise ValueError("fewer than two samples after the separation")
    for bar in (1, 2):
        vx = column(history, [f"bar{bar}", "VX"], f"bar {bar}'s VX")
        got[f"v{bar}"] = sum(vx[k] for k in after) / len(after)
    xmom = column(history, ["bar2", "XMOM"], "bar 2's XMOM")
    got["momentum2"] = xmom[-1] - xmom[0]
    energy = [sum(column(history, [f"bar{bar}", var], f"bar {bar}'s {var}")[k] for bar in (1, 2)
                  for var in ("KE", "IE")) for k in (0, -1)]
    got["energy_left"] = (energy[0] - energy[1]) / energy[0]
    worst = -math.inf
    for c in range(4):
        dx1 = column(history, ["history", str(model["node_sets"]["bar1_face"][c])], "a bar 1 face node")
        dx2 = column(history, ["history", str(model["node_sets"]["bar2_face"][c])], "a bar 2 face node")
        worst = max(worst, max(CONTACT["Gapmin"] - (FACE_GAP + b - a) for a, b in zip(dx1, dx2)))
    got["penetration"] = worst / CONTACT["Gapmin"]   # R-854: the largest, over Gapmin
    got["rows"] = len(t)
    return got


# ---- the restart: the time histories decoded (R-851) -----------------------------------------------------------

def records(path):
    """The Fortran records of a Tnn file: each a big-endian length, the bytes, the length again."""
    data = Path(path).read_bytes()
    out, i = [], 0
    while i < len(data):
        if i + 4 > len(data):
            raise ValueError("a record's length is cut short")
        size = struct.unpack(">i", data[i:i + 4])[0]
        if size < 0 or i + 8 + size > len(data) or data[i + 4 + size:i + 8 + size] != data[i:i + 4]:
            raise ValueError(f"the record at byte {i} has unmatched length markers")
        out.append(data[i + 4:i + 4 + size])
        i += 8 + size
    return out


def decode(path, columns, rows):
    """
    The last `rows` samples of a Tnn file as rows of floats, each sample a group of records of 4-byte big-endian
    IEEE values whose first record is the time and whose values number the table's columns (the layout read on the
    first contact run: 4, 92, 32 and 16 bytes a sample; the group is found, not assumed).
    """
    found = records(path)
    for size in range(1, 9):
        if size * rows > len(found):
            break
        tail = found[len(found) - size * rows:]
        pattern = [len(r) for r in tail[:size]]
        if pattern[0] != 4 or sum(pattern) != 4 * columns or any(p % 4 for p in pattern):
            continue
        if all([len(r) for r in tail[k * size:(k + 1) * size]] == pattern for k in range(rows)):
            return [[v for r in tail[k * size:(k + 1) * size] for v in struct.unpack(f">{len(r) // 4}f", r)]
                    for k in range(rows)]
    raise ValueError(f"no group of 4-byte records matches {rows} rows of {columns} columns")


def decoded_table(folder, name, n):
    """Tnn decoded, first checked against th_to_csv's table to its 7 printed digits, value for value (R-851)."""
    import csv
    path = Path(folder) / f"{name}T{n:02d}"
    with open(f"{path}.csv", encoding="utf-8", newline="") as handle:
        table = list(csv.reader(handle))
    labels = [" ".join(h.strip().strip('"').split()) for h in table[0]]
    body = table[1:]
    rows = decode(path, len(labels), len(body))
    for printed, row in zip(body, rows):
        for k, (text, value) in enumerate(zip(printed, row)):
            if f"{value:.6e}" != text.strip():
                raise ValueError(f"{path.name} at t = {printed[0]}, column {labels[k]!r}: decoded {value:.6e}, "
                                 f"printed {text.strip()}")
    return labels, rows


def ulp_equal(a, b, floor):
    """R-851: one single-precision unit in the last place, |a - b| <= 2^-23 max(|a|, |b|), or the column's floor."""
    return abs(a - b) <= max(2.0 ** -23 * max(abs(a), abs(b)), floor)


def bits(value):
    return struct.pack(">f", value)


def number(word):
    try:
        float(word)
        return True
    except ValueError:
        return False


def cycles(listing):
    """
    The listing's cycle lines: [(time, step)] as printed, every cycle (the engine file's /PRINT/-1). Gate's R-859:
    a line is read only inside the cycle table, its first word an integer, its second and third numbers, its fourth
    an element kind in letters (SOLID, NODE); the runtime summary's rows ("1 .1533E-02 .1104E-02 ...") are not. The
    cycle numbers run from 0 by one; a gap or a repeat raises.
    """
    out, inside = [], False
    for line in Path(listing).read_text(encoding="utf-8", errors="replace").splitlines():
        words = line.split()
        if words[:3] == ["CYCLE", "TIME", "TIME-STEP"]:
            inside = True
            continue
        if inside and len(words) > 3 and words[0].isdigit() and number(words[1]) and number(words[2]) \
                and words[3].isalpha():
            if int(words[0]) != len(out):
                raise ValueError(f"{Path(listing).name}: cycle {words[0]} where cycle {len(out)} was due")
            out.append((words[1], words[2]))
    if not out:
        raise ValueError(f"{Path(listing).name} holds no cycle table")
    return out


def restart(whole, stopped):
    """
    R-851 to R-853: run A whole against run B stopped at t1 and continued, at one mesh. Returns the rows it prints
    and the failures; a STOP (the sample times or the step sequence not A's) raises.
    """
    name = whole["name"]
    labels, a = decoded_table(whole["folder"], name, 1)
    labels_1, b1 = decoded_table(stopped["folder"], name, 1)
    labels_2, b2 = decoded_table(stopped["folder"], name, 2)
    if not labels == labels_1 == labels_2:
        raise Red(RED[10].format(what="the tables' columns are not the same"))
    rows, failed = [], []
    if b2 and b1 and b2[0][0] == b1[-1][0]:
        # R-852: red 7's two-rows rule on the columns compared as values
        same = all(ulp_equal(x, y, 0.0) for k, (x, y) in enumerate(zip(b1[-1], b2[0]))
                   if COLUMN_RULES.get(labels[k], "values") == "values")
        if not same:
            raise Red(RED[7].format(run=f"{name} stopped", kind="two rows at the stop differ",
                                    folder=stopped["folder"]))
        b2 = b2[1:]
    b = b1 + b2
    ta, tb = [r[0] for r in a], [r[0] for r in b]
    whole_cycles = cycles(Path(whole["folder"]) / f"{name}_0001.out")
    first, second = (cycles(Path(stopped["folder"]) / f"{name}_{k:04d}.out") for k in (1, 2))
    rows.append(f"  restart: cycles read: A {len(whole_cycles)}; B's engine 1 {len(first)}, engine 2 {len(second)}")
    rows.append(f"  restart: engine 1 stopped after {len(first)} printed cycles, its last at t {first[-1][0]} step "
                f"{first[-1][1]}; engine 2's first at t {second[0][0]} step {second[0][1]}; B's T01 ends at "
                f"{b1[-1][0]:.6e} s, T02 starts at {b2[0][0] if b2 else float('nan'):.6e} s (t1 "
                f"{STOP_INTERVALS * HISTORY_EVERY:.6e} s)")
    joined = first + (second[1:] if second and first and second[0] == first[-1] else second)
    if joined != whole_cycles:
        k = next((i for i, (x, y) in enumerate(zip(joined, whole_cycles)) if x != y), min(len(joined),
                                                                                              len(whole_cycles)))
        for row in rows:
            say(row)
        raise Red(RED[10].format(what=f"STOP (R-853): the step sequence differs: A has {len(whole_cycles)} cycles, B "
                                      f"{len(joined)}; first difference at cycle {k}: A "
                                      f"{whole_cycles[k] if k < len(whole_cycles) else None}, B "
                                      f"{joined[k] if k < len(joined) else None}"))
    if [bits(x) for x in ta] != [bits(x) for x in tb]:
        for row in rows:
            say(row)
        raise Red(RED[10].format(what=f"STOP (R-853): B's sample times are not A's ({len(ta)} and {len(tb)} rows)"))
    for k, label in enumerate(labels[1:], start=1):
        rule = COLUMN_RULES.get(label, "values")
        xa, xb = [r[k] for r in a], [r[k] for r in b]
        if rule == "left out":
            rows.append(f"  restart column {label!r}: left out (R-852, S10B_P3.md)")
            continue
        if rule == "increment":
            at = next(i for i, t in enumerate(ta) if t >= b2[0][0]) if b2 else len(ta)
            xa = xa[:at] + [x - xa[at - 1] for x in xa[at:]]
            xb = xb[:at] + [x - xb[at - 1] for x in xb[at:]]
        top = max(abs(x) for x in xa + xb)
        floor = 2.0 ** -23 * top if min(xa + xb) < 0 < max(xa + xb) else 0.0
        bad = sum(1 for x, y in zip(xa, xb) if not ulp_equal(x, y, floor))
        same = sum(1 for x, y in zip(xa, xb) if bits(x) == bits(y))
        rows.append(f"  restart column {label!r}: {rule}; {same} of {len(xa)} bit for bit, {bad} outside one ulp")
        if bad:
            failed.append(f"{label} ({bad} values outside one ulp)")
    rows.append(f"  restart: {len(ta)} sample times equal bit for bit; {len(whole_cycles)} cycles, the step sequence "
                f"as printed the same")
    return rows, failed


# ---- the self-test ---------------------------------------------------------------------------------------------

def self_test():
    import g4native
    checks = 0
    # 3: the reference against bar_reference.py's printed numbers (S10B_PLAN_7 (a))
    ref = reference()
    for key, printed in (("c0", 5091.750772), ("stress", 1.374773e+07), ("force", 1374.773),
                         ("contact_time", 3.927922e-05), ("impulse", 0.054)):
        if abs(ref[key] / printed - 1) > 1e-6:
            raise Red(RED[3].format(what=f"{key} is {ref[key]!r}, not the plan's {printed}"))
    if abs(ref["force"] * ref["contact_time"] / ref["impulse"] - 1) > 1e-12:
        raise Red(RED[3].format(what="the force times the contact time is not the impulse"))
    wrong = RHO * ref["c0"] * V1               # the rigid-wall stress, twice the true one
    if abs(wrong / ref["stress"] - 1) <= BAND["plateau"]:
        raise Red(RED[3].format(what="a planted wrong rule passes the plateau's band"))
    checks += 7
    # the measure on a sampled trapezoid force (rise tau), its impulse summed as the history holds it
    tau, start = 5.892e-07, 5.0e-6

    def trapezoid(t):
        if t <= start or t >= start + ref["contact_time"] + tau:
            return 0.0
        rise = min(1.0, (t - start) / tau)
        fall = min(1.0, (start + ref["contact_time"] + tau - t) / tau)
        return ref["force"] * min(rise, fall)
    grid = [k * HISTORY_EVERY for k in range(int(times()["end"] / HISTORY_EVERY))]
    fine = 50
    impulse, total = [], 0.0
    for k, t in enumerate(grid):
        if k:
            h = (t - grid[k - 1]) / fine
            total += sum(trapezoid(grid[k - 1] + (j + 0.5) * h) for j in range(fine)) * h
        impulse.append(total)
    got = contact_measure(grid, impulse)
    # half-crossings a rise apart at both ends: the trapezoid's contact time is 2L/c0 and its area the impulse
    for key, want, allowed in (("contact_time", ref["contact_time"], 1e-4), ("plateau", ref["force"], 1e-9),
                               ("impulse", ref["impulse"], 1e-6)):
        if abs(got[key] / want - 1) > allowed:
            raise Red(RED[3].format(what=f"the measure on a sampled trapezoid: {key} {got[key]!r}, not {want!r}"))
    # R-860: a ringing onset, the force dipping to 0.3 of the plateau just after the rise, crosses half twice more
    dip = (start + tau, start + 4 * tau)

    def ringing(t):
        base = trapezoid(t)
        return 0.3 * ref["force"] if dip[0] < t < dip[1] else base
    impulse, total = [], 0.0
    for k, t in enumerate(grid):
        if k:
            h = (t - grid[k - 1]) / fine
            total += sum(ringing(grid[k - 1] + (j + 0.5) * h) for j in range(fine)) * h
        impulse.append(total)
    rung = contact_measure(grid, impulse)
    if rung["crossings"][0] < 2 or abs(rung["contact_time"] / ref["contact_time"] - 1) > 1e-4:
        raise Red(RED[3].format(what=f"the ringing onset: {rung['crossings']} crossings, contact time "
                                     f"{rung['contact_time']!r}"))
    checks += 1
    own = got["contact_time"] / ref["contact_time"] - 1
    lines = [f"sampled trapezoid (rise {tau:.3e} s): contact time {own:+.2e} of its own, plateau "
             f"{got['plateau'] / ref['force'] - 1:+.2e}",
             f"ringing onset ({rung['crossings'][0]} up- and {rung['crossings'][1]} down-crossings): contact time "
             f"{rung['contact_time'] / ref['contact_time'] - 1:+.2e}"]
    # R-859: the cycle table read alone; the runtime summary's rows are not cycles; a gap is refused
    with tempfile.TemporaryDirectory() as scratch:
        table = ["   CYCLE    TIME      TIME-STEP  ELEMENT          ERROR  I-ENERGY",
                 "       0   0.000      0.1291E-06 NODE      200003   0.0%   0.000",
                 "     ANIMATION FILE: X001 WRITTEN",
                 "       1  0.1291E-06  0.1291E-06 NODE      200003   0.0%   0.000",
                 " #PROC  CONTSORT  CONTFOR   ELEMENT",
                 "   1   .1533E-02 .1104E-02 .3727E-01 .4481E-03 .1165E-02 .1285E-01"]
        listing = Path(scratch) / "X_0001.out"
        listing.write_text("\n".join(table) + "\n", encoding="utf-8")
        if cycles(listing) != [("0.000", "0.1291E-06"), ("0.1291E-06", "0.1291E-06")]:
            raise Red(RED[3].format(what="the cycle table with the runtime summary's rows"))
        listing.write_text("\n".join(table[:2] + [table[3].replace("       1 ", "       2 ")]) + "\n",
                           encoding="utf-8")
        try:
            cycles(listing)
        except ValueError:
            pass
        else:
            raise Red(RED[3].format(what="a gap in the cycle numbers was read"))
    checks += 2
    checks += 3
    # the ulp rule (R-851): one ulp that prints differently passes, two ulps fail
    one, two = (13747745.0, 13747746.0), (13747745.0, 13747747.0)
    if f"{one[0]:.6e}" == f"{one[1]:.6e}" or not ulp_equal(*one, 0.0) or ulp_equal(*two, 0.0):
        raise Red(RED[3].format(what="the one-ulp rule"))
    checks += 1
    # the decoder (R-851): a planted Tnn decodes to its planted values; a planted CSV digit is caught
    with tempfile.TemporaryDirectory() as scratch:
        planted = [[struct.unpack(">f", struct.pack(">f", v))[0] for v in [k * 2.5e-7] + [float(k * 10 + j)
                    for j in range(23)] + [1.5, -2.25]] for k in range(3)]   # single-precision values

        def record(raw):
            return struct.pack(">i", len(raw)) + raw + struct.pack(">i", len(raw))
        data = record(b"x" * 84) + record(b"y" * 24)
        for row in planted:
            data += record(struct.pack(">f", row[0])) + record(struct.pack(">23f", *row[1:24])) \
                + record(struct.pack(">2f", *row[24:]))
        path = Path(scratch) / "PLANTT01"
        path.write_bytes(data)
        if decode(path, 26, 3) != planted:
            raise Red(RED[3].format(what="the decoder on a planted file"))
        labels = '"time",' + ",".join(f'"g{j}"' for j in range(25))
        lines_csv = [labels] + [",".join(f"{v:.6e}" for v in row) for row in planted]
        Path(f"{path}.csv").write_text("\n".join(lines_csv) + "\n", encoding="utf-8")
        decoded_table(scratch, "PLANT", 1)
        lines_csv[2] = lines_csv[2].replace("1.500000e+00", "1.500001e+00")
        Path(f"{path}.csv").write_text("\n".join(lines_csv) + "\n", encoding="utf-8")
        try:
            decoded_table(scratch, "PLANT", 1)
        except ValueError:
            pass
        else:
            raise Red(RED[3].format(what="a planted digit was not caught"))
    checks += 2
    # 4: the writer
    model = bar_model(4)
    first, second = g4native.opencourant_deck(model), g4native.opencourant_deck(json.loads(json.dumps(model)))
    if first != second:
        raise Red(RED[4].format(what="the same model gave two decks"))
    stopped = g4native.opencourant_deck(bar_model(4, stop=True))
    if stopped[1] != first[1] or len(stopped[2]) != 2 or len(first[2]) != 1 \
            or "/PARITH/ON" not in first[2][0] or "/INTER/TYPE7/1" not in first[1]:
        raise Red(RED[4].format(what="the stopped model's deck is not the whole model's starter with two engines"))
    part = model["parts"][0]
    planted = [("contact switch", dict(model, switches=dict(model["switches"], contact=False))),
               ("friction", dict(model, contacts=[dict(model["contacts"][0], friction=0.1)])),
               ("8-node bricks", dict(model, parts=[dict(part, elements=[part["elements"][0][:8]]
                                                         + part["elements"][1:])] + model["parts"][1:])),
               ("names node set", dict(model, contacts=[dict(model["contacts"][0], secondary="nowhere")])),
               ("stop times", dict(model, switches=dict(model["switches"], restart=True),
                                   times=dict(model["times"], stops=[2 * model["times"]["end"]]))),
               ("units", dict(model, units="mm")),
               ("property", dict(model, parts=[dict(part, property={"Ishell": 12})] + model["parts"][1:]))]
    for word, bad in planted:
        try:
            g4native.opencourant_deck(bad)
        except ValueError as error:
            if word not in str(error):
                raise Red(RED[4].format(what=f"the {word} refusal does not name it"))
        else:
            raise Red(RED[4].format(what=f"a model with bad {word} was written"))
    checks += 2 + len(planted)
    # 7: the bridge's table reader, on tables written here in th_to_csv's form
    with tempfile.TemporaryDirectory() as scratch:
        head = '"time","bar1                 VX ","contacts 1 bars       var 32"'

        def tables(*bodies):
            paths = []
            for k, body in enumerate(bodies, start=1):
                path = os.path.join(scratch, f"T{k:02d}.csv")
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write("\n".join(body) + "\n")
                paths.append(path)
            return paths
        good = g4native.opencourant_tables(tables([head, "0,2,0", "1e-7,2,0"], [head, "1e-7,2,0", "2e-7,1.5,1e-3"]))
        if good["time"] != [0.0, 1e-7, 2e-7] or good["contacts 1 bars var 32"] != [0.0, 0.0, 1e-3]:
            raise Red(RED[70].format(what="two tables with one row held twice"))
        for bodies, why in (([head, "0,2,0"], ['"time","x"', "1,1"]), "other columns"), \
                (([head, "1e-7,2,0", "0,2,0"],), "a time going back"), \
                (([head, "1e-7,2,0"], [head, "1e-7,2,1"]), "two rows at one time that differ"), \
                (([head, "0,nan,0"],), "a value not finite"):
            try:
                g4native.opencourant_tables(tables(*bodies))
            except ValueError:
                checks += 1
            else:
                raise Red(RED[70].format(what=f"{why} was read"))
    checks += 1
    for line in lines:
        say("  self-test: " + line)
    try:
        say(f"guard: {NOT_HERE[0]}")
    except ValueError:
        checks += 1
    else:
        raise Red(RED[3].format(what="say printed a not-here word"))
    say(f"PASS: self-test, {checks} checks: the reference (Goldsmith's numbers, the impulse identity, a planted "
        f"rigid-wall rule), the measure on a sampled trapezoid and on a ringing onset, the "
        f"cycle table (the summary rows, a gap), the one-ulp rule, the decoder (a planted file, a "
        f"planted digit), the writer (one deck per model, a stopped model's two engine files; {len(planted)} planted "
        f"refusals, each named), the table reader (two tables merged; four refusals), the guard")
    return 0


# ---- the runs --------------------------------------------------------------------------------------------------

def folder_size(folder):
    return sum(p.stat().st_size for p in Path(folder).rglob("*") if p.is_file())


def one_run(g4native, build, n, stop):
    label = f"{n} a bar, {'stopped at t1 and continued' if stop else 'whole'}"
    folder = tempfile.mkdtemp(prefix=f"opencourant_contact_{n}_{'B' if stop else 'A'}_")
    model = bar_model(n, stop)
    model_path = os.path.join(folder, "model.json")
    with open(model_path, "x", encoding="utf-8") as handle:
        json.dump(model, handle)
    started = time.monotonic()
    try:
        result = g4native.NATIVE["opencourant"].SOLVE(
            None, {"model": model_path, "build": build, "timeout": RUN_SECONDS}, folder)
    except Exception as error:
        kind = type(error).__name__
        if ".csv" in str(error):
            raise Red(RED[7].format(run=label, kind=kind, folder=folder))
        raise Red(RED[6].format(run=label, kind=kind, folder=folder))
    seconds = time.monotonic() - started
    warned = []
    for listing in sorted(Path(folder).glob("*_[0-9][0-9][0-9][0-9].out")):
        lines = listing.read_text(encoding="utf-8", errors="replace").splitlines()
        for k, line in enumerate(lines):
            if "WARNING ID" in line:
                warned.append([f"{listing.name} l.{j + 1}: {lines[j].rstrip()}"
                               for j in range(k, min(k + 5, len(lines)))])
    if warned:                                   # Gate's R-838: no warning is allowed by name
        for block in warned:
            for line in block:
                say("    " + line)
        raise Red(RED[60].format(run=label, count=len(warned), folder=folder))
    try:
        got = measure(result["history"], n)
    except ValueError as error:
        raise Red(RED[7].format(run=label, kind=str(error), folder=folder))
    ref = reference()
    if not 0.1 <= got["impulse"] / ref["impulse"] <= 10 or not 0.1 <= got["plateau"] / ref["force"] <= 10:
        raise Red(RED[8].format(run=label, what=f"the interface's impulse {got['impulse']:.4e} N s and plateau "
                                                f"{got['plateau']:.4e} N are not within 10 times of "
                                                f"{ref['impulse']:.4e} and {ref['force']:.4e}, pushing bar 2 "
                                                "along +x",
                                folder=folder))
    if not got["v1"] < V1:
        raise Red(RED[8].format(run=label, what=f"bar 1 ends at {got['v1']:.4e} m/s, not slower than {V1:g}",
                                folder=folder))
    with open(os.path.join(folder, "result.txt"), "x", encoding="utf-8") as handle:
        handle.write(json.dumps(dict(got, run=label, seconds=seconds), indent=1) + "\n")
    say(f"  run {label}: {seconds:.1f} s; {got['rows']} history rows; force over half its plateau from "
        f"{got['up'] * 1e6:.4f} to {got['down'] * 1e6:.4f} us ({got['crossings'][0]} up- and "
        f"{got['crossings'][1]} down-crossings found); plateau {got['plateau']:.6e} N over "
        f"{got['samples']} samples (largest {got['peak_force']:.6e} N); impulse {got['impulse']:.6e} N s, bar 2's "
        f"momentum change {got['momentum2']:.6e} kg m/s; after: bar 1 {got['v1']:.6e}, bar 2 {got['v2']:.6e} m/s; "
        f"energy left {got['energy_left']:.3e}; largest penetration over Gapmin {got['penetration']:.3f}; folder "
        f"{folder}, {folder_size(folder)} B")
    if got["penetration"] >= 1:                  # Gate's R-854
        raise Red(RED[9].format(what=f"run {label}: the penetration reached Gapmin ({got['penetration']:.3f})"))
    return dict(got, seconds=seconds, folder=folder, name=model["name"])


def run(build):
    import g4native
    import check_opencourant_smoke as smoke
    self_test()
    try:
        files = smoke.check_build(build)
    except smoke.Red as red:
        raise Red(RED[5].format(what=str(red)))
    ref = reference()
    results = {n: one_run(g4native, build, n, False) for n in MESHES}
    stopped = one_run(g4native, build, MESHES[-1], True)
    main_run = results[MESHES[-1]]
    rows, failed = [], []
    for key, value, want in (("plateau", main_run["plateau"] / AREA, ref["stress"]),
                             ("contact_time", main_run["contact_time"], ref["contact_time"]),
                             ("impulse", main_run["impulse"], ref["impulse"])):
        error = value / want - 1
        ok = abs(error) <= BAND[key]
        rows.append(f"  {key} at {MESHES[-1]} a bar: run {value:.6e} reference {want:.6e} relative {error:+.3e} "
                    f"allowed {BAND[key]:g} {'ok' if ok else 'OUTSIDE'}")
        if not ok:
            failed.append(f"the {key} outside its band")
    for bar, want in ((1, 0.0), (2, V1)):
        error = (main_run[f"v{bar}"] - want) / V1
        ok = abs(error) <= BAND["velocity"]
        rows.append(f"  bar {bar}'s velocity after at {MESHES[-1]} a bar: run {main_run[f'v{bar}']:.6e} m/s against "
                    f"{want:g}, off by {error:+.3e} of v1, allowed {BAND['velocity']:g} {'ok' if ok else 'OUTSIDE'}")
        if not ok:
            failed.append(f"bar {bar}'s velocity outside its band")
    for key, want in (("plateau", ref["force"]), ("contact_time", ref["contact_time"])):
        values = [results[n][key] for n in MESHES]
        ok, sentence = mesh_condition(values, want)
        rows.append(f"  {key} by mesh " + ", ".join(f"{v:.6e}" for v in values) + f": {sentence} "
                    f"{'ok' if ok else 'OUTSIDE'}")
        if not ok:
            failed.append(f"the {key}'s mesh condition")
    rows.append(f"  beside, no band: bar 2's momentum change {main_run['momentum2'] / ref['impulse'] - 1:+.3e} of "
                f"rho A L v1; the energy that left the bars {main_run['energy_left']:.3e} of the initial; by mesh "
                + ", ".join(f"{results[n]['energy_left']:.3e}" for n in MESHES))
    restart_rows, restart_failed = restart(dict(main_run), stopped)
    for row in rows + restart_rows:
        say(row)
    if failed:
        say(RED[9].format(what="; ".join(failed)))
        return 1
    if restart_failed:
        say(RED[10].format(what="columns outside one ulp: " + "; ".join(restart_failed)))
        return 1
    seconds = sum(r["seconds"] for r in results.values()) + stopped["seconds"]
    say(f"PASS: OpenCourant {smoke.RELEASE} ({smoke.COMMIT[:7]}), {files} files as the zip; two equal bars at "
        f"{V1:g} m/s against rest (Goldsmith p.41): plateau, contact time, impulse and the velocities after within "
        f"R-856's bands (the impulse's R-868) at {MESHES[-1]} a bar, the mesh condition holds; run whole and stopped "
        f"at t1 equal to one "
        f"single-precision ulp in every column; {len(results) + 1} runs, {seconds:.0f} s of solver")
    return 0


def main(argv):
    try:
        import g4native
        bridge = g4native.NATIVE.get("opencourant")
        if bridge is None or bridge.SOLVE is None:
            say(RED[1])
            return 1
        try:
            g4native.opencourant_deck(bar_model(2))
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
