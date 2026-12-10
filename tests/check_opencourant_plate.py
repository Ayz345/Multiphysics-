"""Stage 10, piece 2: the OpenCourant bridge on an elastic plate, against the simply supported plate's own answer.

    OPENCOURANT_PATH=<the unpacked release's OpenCourant folder> python tests/check_opencourant_plate.py
    python tests/check_opencourant_plate.py --self-test       the reference, the writer and the reader, no solver

The reference (S10B_PLAN_6 (a), Gate's R-820 to R-824): a square Kirchhoff plate, simply supported, under a uniform
pressure q0 applied as a step at t = 0, from rest and undamped. Navier's static amplitudes (Wikipedia "Bending of
plates", revision 1369012465: w_mn = 16 q0 / (pi^6 D m n (m^2/a^2 + n^2/b^2)^2), m, n odd) and the modes' frequencies
(Wikipedia "Vibration of plates", revision 1322658896, thickness 2h: omega_mn = (m^2/a^2 + n^2/b^2) sqrt(D pi^4 /
(2 rho h))) give each mode w_mn (1 - cos omega_mn t) - that step is the plan's, not a printed equation. On a square
plate every omega_mn / omega_11 is an odd integer, so the centre repeats with T11, is 2 w_static at T11/2 and touches
0 at T11 as a minimum (the Reviewer's MUST-1): the period is timed by mean-level crossings (R-831), never by a
return to zero.

The case (R-823): a = b = 0.30 m, t = 1.5 mm, E 70 GPa, nu 0.33, rho 2700 kg/m3; q0 50 Pa and 25 Pa; quads 20, 40
and 80 a side; the edges held in z, rotations free, one corner held in x and y and the next along x in y, so the
edges draw in. The shell property is the smoke deck's /PROP/SHELL/1 (Ishell 12, Ismstr 0, Ish3n 30, Idrill 0; hm,
hf, hr 0.01; dm, dn 0; Ashear 0.833; Ithick 0, Iplas 0) and its N 0, each written out (R-837: N 5 was withdrawn,
the starter switching the elastic law to global integration, N 0, by its WARNING 1084); Ishell 24 is run once at 80 a
side and 50 Pa and printed beside, with no band.

What is compared at 80 a side and 50 Pa (R-824): the period by mean-level crossings (R-831: the run's own midline,
(first peak + the minimum near T11) / 2, each crossing by linear interpolation, the mean of the up-crossings' and the
down-crossings' intervals; each peak's time and value by a parabola through the three samples around it) within 1
percent of T11, the peak-to-peak period printed beside with no band; the first peak
within 2 percent of 2 w_static, its time within 1 percent of T11/2; the 25 Pa run's peak and period, each over its
own q0, within 0.5 percent of the 50 Pa run's; and across the meshes, the 40-to-80 change smaller than the 20-to-40
change, unless the 20-to-40 change is below 0.1 percent of the reference, when both are said converged (R-821). The
minimum near T11 is printed, not compared.

Reds, in order: 1 no adapter; 2 no build (run_engines' not-here words, so the tier skips it); 3 the reference's
self-test; 4 the writer's; 5 the build not the pinned release's (piece 1's check_build, imported); 6 a run failed;
7 the history unreadable; 8 the centre's first excursion of the wrong sign or size, a STOP (R-824); 9 a comparison
outside its band. As piece 1: red 2 alone may carry a not-here word; every other message passes through `say`;
nothing the solver writes is printed (it stays in each kept run folder); any other exception prints "FAIL 0:" and
its type name.
"""

import hashlib
import json
import math
import os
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

A = 0.30                    # m, the plate's side (R-823)
THICK = 1.5e-3              # m
E, NU, RHO = 70.0e9, 0.33, 2700.0
D = E * THICK ** 3 / (12 * (1 - NU ** 2))
LOADS = (50.0, 25.0)        # Pa
MESHES = (20, 40, 80)
MODES = 201                 # m, n odd up to this
SHELL = {"Ishell": 12, "Ismstr": 0, "Ish3n": 30, "Idrill": 0, "Ipinch": 0, "P_thick_fail": 0.0,
         "hm": 0.01, "hf": 0.01, "hr": 0.01, "dm": 0.0, "dn": 0.0, "N": 0, "thickness": THICK,
         "Ashear": 0.833, "Ithick": 0, "Iplas": 0, "Ipos": 0}   # TWISBEAM_0000.rad l.110-117, cb760c2 (R-837)
HISTORY_EVERY = 1.0e-5      # s
BAND = {"period": 0.01, "peak": 0.02, "peak_time": 0.01}       # R-824
AMPLITUDE_BAND = 0.005      # R-824
MESH_FLOOR = 0.001          # R-821
RUN_SECONDS = 600.0         # each program of one run; Gate's R-839: under the tier's 1620 s for this row's
                            # 9 minutes (run_engines l.365, max(600, minutes x 180)); the longest run seen, 204 s

RED = {
    1: "FAIL 1: no OpenCourant adapter: g4native has no 'opencourant' bridge with a solve function",
    3: "FAIL 3: the reference's self-test failed: {what}",
    4: "FAIL 4: the writer's self-test failed: {what}",
    5: "FAIL 5: the build is not the pinned release's (piece 1's check_build: {what})",
    6: "FAIL 6: run {run} failed ({kind}); its folder is kept: {folder}",
    60: "FAIL 6: run {run}: the solver's listings hold {count} WARNING ID line(s), each above; its folder is kept: "
        "{folder}",
    7: "FAIL 7: run {run}'s history could not be read ({kind}); its folder is kept: {folder}",
    8: "FAIL 8 (STOP): run {run}: the centre's first excursion {what}; its folder is kept: {folder}",
    9: "FAIL 9: {what}",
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

def reference(q0, modes=MODES, rule=None):
    """(w_static at the centre, T11, [(centre amplitude, omega)]) for the square plate under q0."""
    rule = rule or (lambda m, n: (m / A) ** 2 + (n / A) ** 2)
    out = []
    for m in range(1, modes + 1, 2):
        for n in range(1, modes + 1, 2):
            k = (m / A) ** 2 + (n / A) ** 2
            amplitude = 16 * q0 / (math.pi ** 6 * D * m * n * k ** 2)
            centre = amplitude * math.sin(m * math.pi / 2) * math.sin(n * math.pi / 2)
            omega = rule(m, n) * math.sqrt(D * math.pi ** 4 / (RHO * THICK))
            out.append((centre, omega))
    static = sum(c for c, _ in out)
    return static, 2 * math.pi / out[0][1], out


def w_centre(t, modes):
    return sum(c * (1 - math.cos(o * t)) for c, o in modes)


# ---- what is measured ------------------------------------------------------------------------------------------

def vertex(points):
    """The parabola through three (t, w) points: its vertex (t, w), in coordinates local to the middle one."""
    (t0, y0), (t1, y1), (t2, y2) = points
    u0, u2 = t0 - t1, t2 - t1
    denominator = u0 * u2 * (u0 - u2)
    a = (u2 * (y0 - y1) - u0 * (y2 - y1)) / denominator
    b = (u0 * u0 * (y2 - y1) - u2 * u2 * (y0 - y1)) / denominator
    if a == 0:
        raise ValueError("three samples on a line have no vertex")
    u = -b / (2 * a)
    return t1 + u, y1 + b * u + a * u * u


def extrema(times, values, sign):
    """Local extrema of sign * w over the samples, each by its parabola: [(t, w)]."""
    out = []
    for i in range(1, len(values) - 1):
        if sign * values[i] >= sign * values[i - 1] and sign * values[i] > sign * values[i + 1]:
            out.append(vertex([(times[i + k], values[i + k]) for k in (-1, 0, 1)]))
    return out


def crossings(times, values, level, up):
    """The times w crosses `level` upward (or downward), each by linear interpolation between its two samples."""
    out = []
    for i in range(len(values) - 1):
        a, b = values[i] - level, values[i + 1] - level
        if (up and a < 0 <= b) or (not up and a > 0 >= b):
            out.append(times[i] + (times[i + 1] - times[i]) * a / (a - b))
    return out


def measure(times, values, expected_peak, period):
    """
    The first peak (the highest between T11/4 and 3 T11/4), the second (the highest from T11 on, at least T11/2
    after the first) and the minimum (the lowest between 3 T11/4 and 5 T11/4), each by its parabola (Gate's R-840:
    a ripple on a hump cannot be taken for the next peak); the
    period by mean-level crossings (Gate's R-831): the level is the run's own midline, (first peak + that minimum)
    / 2, and the period is the mean of the two up-crossings' interval and the two down-crossings'. At T/4, 3T/4,
    5T/4 and 7T/4 every mode term of the reference is zero with one slope sign, so the centre crosses steeply there,
    where the peaks are where every mode crowds. The peak-to-peak period is kept beside it, with no band.
    On a hump with two maxima the peak and its time are the higher shoulder's, so a ripple reads as red 9, not as a
    pass (R-843 NOTE B; LATER_ITEMS_PLAN_2 section 9).
    """
    maxima = [p for p in extrema(times, values, +1) if p[1] > 0.5 * expected_peak]
    firsts = [p for p in maxima if period / 4 <= p[0] <= 3 * period / 4]
    if not firsts:
        raise ValueError("no peak between T11/4 and 3 T11/4")
    first = max(firsts, key=lambda p: p[1])
    seconds = [p for p in maxima if p[0] >= max(period, first[0] + period / 2)]
    if not seconds:
        raise ValueError("no peak from T11 on")
    second = max(seconds, key=lambda p: p[1])
    troughs = [p for p in extrema(times, values, -1) if 3 * period / 4 <= p[0] <= 5 * period / 4]
    if not troughs:
        raise ValueError("no minimum between 3 T11/4 and 5 T11/4")
    trough = min(troughs, key=lambda p: p[1])
    level = (first[1] + trough[1]) / 2
    ups, downs = crossings(times, values, level, True), crossings(times, values, level, False)
    if len(ups) < 2 or len(downs) < 2:
        raise ValueError(f"{len(ups)} up- and {len(downs)} down-crossings of the midline, not 2 each")
    return {"peak_time": first[0], "peak": first[1], "second_time": second[0],
            "period": ((ups[1] - ups[0]) + (downs[1] - downs[0])) / 2, "period_peaks": second[0] - first[0],
            "level": level, "ups": ups[:2], "downs": downs[:2], "trough_time": trough[0], "trough": trough[1]}


def mesh_condition(values, ref):
    """R-821: (passes, sentence) for one quantity's values at 20, 40 and 80 a side."""
    d1, d2 = abs(values[1] - values[0]), abs(values[2] - values[1])
    if d1 <= MESH_FLOOR * abs(ref):
        return True, f"converged: the 20-to-40 change {d1 / abs(ref):.2e} of the reference is below {MESH_FLOOR:g}"
    return d2 < d1, f"20-to-40 change {d1 / abs(ref):.2e}, 40-to-80 change {d2 / abs(ref):.2e} of the reference"


# ---- the model -------------------------------------------------------------------------------------------------

def plate_model(n, q0, ishell, end):
    """A stage 10 model of the plate, n quads a side, in the body frame (centre at the origin, normal +z)."""
    h = A / n
    nid = lambda i, j: j * (n + 1) + i + 1   # noqa: E731
    nodes = [[nid(i, j), -A / 2 + i * h, -A / 2 + j * h, 0.0] for j in range(n + 1) for i in range(n + 1)]
    # counterclockwise seen from +z, so N1N3 x N2N4 is +z: a positive /PLOAD pushes toward +z (Altair's 2023 help,
    # pload_starter_r, read 9 Dec; the sign red holds it on this build)
    shells = [[j * n + i + 1, nid(i, j), nid(i + 1, j), nid(i + 1, j + 1), nid(i, j + 1)]
              for j in range(n) for i in range(n)]
    edges = sorted(nid(i, j) for j in range(n + 1) for i in range(n + 1) if i in (0, n) or j in (0, n))
    shell = dict(SHELL, Ishell=ishell)
    return {
        "name": f"PLATE{n}", "units": "SI", "frame": "body", "nodes": nodes,
        "parts": [{"id": 1, "name": "plate", "kind": "shell", "property": shell, "elements": shells}],
        "material": {"law": "elastic", "density": RHO, "E": E, "nu": NU},
        "node_sets": {"edges": edges, "corner_xy": [nid(0, 0)], "corner_y": [nid(n, 0)],
                      "centre": [nid(n // 2, n // 2)]},
        "supports": [{"set": "edges", "fix": "z"}, {"set": "corner_xy", "fix": "xy"},
                     {"set": "corner_y", "fix": "y"}],
        "load": {"kind": "pressure", "on": "plate", "table": [[0.0, q0], [1.0, q0]]},
        "times": {"end": end, "history_every": HISTORY_EVERY, "fields_every": end / 4, "step_scale": 0.9},
        "history": {"sets": ["centre"], "vars": ["DZ"]},
        "switches": {"contact": False, "erosion": False, "failure": False, "plasticity": False, "restart": False},
    }


def end_time():
    _static, period, _modes = reference(LOADS[0], 3)
    # half a history interval past a sample, so no row sits on the end time (piece 1's deck ends at 0.02001)
    return (math.ceil(2 * period / HISTORY_EVERY) + 0.5) * HISTORY_EVERY


# ---- the self-test ---------------------------------------------------------------------------------------------

def self_test():
    import g4native
    checks = 0
    # 3: the reference
    static, period, modes = reference(50.0)
    static_51, _p, _m = reference(50.0, 51)
    if abs(static_51 - static) / static > 1e-8:
        raise Red(RED[3].format(what="the series at 51 against 201"))
    if abs(w_centre(period / 2, modes) / (2 * static) - 1) > 1e-9 or abs(w_centre(period, modes)) > 1e-9 * static:
        raise Red(RED[3].format(what="w(T/2) = 2 w_static and w(T) = 0"))
    _s, p_wrong, wrong = reference(50.0, 51, rule=lambda m, n: (m / A) ** 2 + (n / A) ** 2 + (m * n - 1) / A ** 2)
    if abs(w_centre(p_wrong / 2, wrong) / (2 * _s) - 1) <= 1e-9:
        raise Red(RED[3].format(what="a planted wrong frequency rule kept the T/2 property"))
    checks += 3
    # the measure, on the reference itself, sampled every 1e-5 s with a cycle-like lag
    scan = reference(50.0, 51)[2]
    times = [k * HISTORY_EVERY + ((k * 7919) % 13) * 1e-7 for k in range(int(2.05 * period / HISTORY_EVERY))]
    got = measure(times, [w_centre(t, scan) for t in times], 2 * static, period)
    if abs(got["period"] / period - 1) > 1e-4 or abs(got["peak"] / (2 * static) - 1) > 1e-4 \
            or abs(got["peak_time"] / (period / 2) - 1) > 1e-4:
        raise Red(RED[3].format(what="the peak measure on the sampled reference"))
    if not math.isfinite(got["trough_time"]) or abs(got["trough_time"] / period - 1) > 1e-3:
        raise Red(RED[3].format(what="the trough near T11 on the sampled reference"))
    if abs(got["period"] / period - 1) > 1e-5:
        raise Red(RED[3].format(what="the crossing period on the sampled reference"))
    lines = [f"sampled reference: crossing period {got['period'] / period - 1:+.2e}, peak-to-peak "
             f"{got['period_peaks'] / period - 1:+.2e} of T11"]
    for eps in (1e-4, -1e-4):
        def dispersed(m, n, eps=eps):
            k = (m * m + n * n) / 2
            return ((m / A) ** 2 + (n / A) ** 2) * (1 + eps * k * k)
        s_eps, p_eps, m_eps = reference(50.0, 51, rule=dispersed)
        got_eps = measure(times, [w_centre(t, m_eps) for t in times], 2 * s_eps, p_eps)
        lines.append(f"dispersion eps {eps:+g}: crossing period {got_eps['period'] / p_eps - 1:+.2e}, peak-to-peak "
                     f"{got_eps['period_peaks'] / p_eps - 1:+.2e} of the fundamental's own period")
        if abs(got_eps["period"] / p_eps - 1) > 1e-4:
            raise Red(RED[3].format(what=f"the crossing period under dispersion eps {eps:+g}"))
    for shift in (1e-3, -1e-3):
        got_off = measure(times, [w_centre(t, scan) + shift * static for t in times], 2 * static, period)
        lines.append(f"offset {shift:+g} w_static: crossing period {got_off['period'] / period - 1:+.2e} of T11")
        if abs(got_off["period"] / period - 1) > 1e-5:
            raise Red(RED[3].format(what=f"the crossing period with an offset {shift:+g} w_static"))
    dip = [w_centre(t, scan) - 0.02 * 2 * static * math.exp(-((t - period / 2) / 3.0e-4) ** 2) for t in times]
    humps = [p for p in extrema(times, dip, +1) if period / 4 <= p[0] <= 3 * period / 4]
    if len(humps) < 2:
        raise Red(RED[3].format(what="the planted ripple did not make two maxima on the first hump"))
    got_dip = measure(times, dip, 2 * static, period)
    lines.append(f"ripple on the first hump ({len(humps)} maxima within it): crossing period "
                 f"{got_dip['period'] / period - 1:+.2e} of T11")
    if abs(got_dip["period"] / period - 1) > 1e-4:
        raise Red(RED[3].format(what="the crossing period with a ripple on the first hump"))
    for line in lines:
        say("  self-test: " + line)
    checks += 7
    # R-821's condition
    if not mesh_condition([1.0, 1.0005, 1.0006], 1.0)[0] or not mesh_condition([1.0, 1.01, 1.012], 1.0)[0] \
            or mesh_condition([1.0, 1.01, 1.03], 1.0)[0]:
        raise Red(RED[3].format(what="the mesh condition"))
    checks += 1
    # 4: the writer
    model = plate_model(4, 50.0, 12, end_time())
    first, second = g4native.opencourant_deck(model), g4native.opencourant_deck(json.loads(json.dumps(model)))
    if first != second:
        raise Red(RED[4].format(what="the same model gave two decks"))
    # Gate's R-855: the plate's deck in the one form is the bytes 7a4935f's writer gave (sha256 of the starter and
    # of the engine file, written by that writer on 9 Dec before the move; S10B_P3.md)
    for n, want in ((4, ("74b903d69b9612810b2d8253d959f404cf3bf736f072629734579de5d58de127",
                         "9770c3c6d67bfbf325ec341dd6282c8fa656f36459f9888721cd2130136087e3")),
                    (20, ("01c909ab788162dbe89a98ae53eeaa192f41cae8769d80a021fb9cb246a81025",
                          "865195348e491466fee9f05697ec9d894073b87740fba4a0fbf013efe66c5d56"))):
        _name, starter, engines = g4native.opencourant_deck(plate_model(n, 50.0, 12, end_time()))
        got = (hashlib.sha256(starter.encode()).hexdigest(), hashlib.sha256(engines[0].encode()).hexdigest())
        if len(engines) != 1 or got != want:
            raise Red(RED[4].format(what=f"the {n} a side plate's deck is not 7a4935f's bytes"))
    checks += 1
    planted = [("erosion", dict(model, switches=dict(model["switches"], erosion=True))),
               ("units", dict(model, units="mm")),
               ("keys with no card", dict(model, damping=0.01)),
               ("quads", dict(model, parts=[dict(model["parts"][0], elements=[model["parts"][0]["elements"][0][:4]]
                                                      + model["parts"][0]["elements"][1:])])),
               ("node set", dict(model, history={"sets": ["middle"], "vars": ["DZ"]})),
               ("elastic law", dict(model, material=dict(model["material"], law="plastic")))]
    for word, bad in planted:
        try:
            g4native.opencourant_deck(bad)
        except ValueError as error:
            if word not in str(error):
                raise Red(RED[4].format(what=f"the {word} refusal does not name it"))
        else:
            raise Red(RED[4].format(what=f"a model with bad {word} was written"))
    checks += 1 + len(planted)
    # 7: the reader, on a table written here in th_to_csv's form
    with tempfile.TemporaryDirectory() as scratch:
        path = os.path.join(scratch, "PT01.csv")

        def table(rows, label="history                                  5 centre        var 2"):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write('"time","' + label + '"\n' + "".join(f"{t:e},{v}\n" for t, v in rows))
        table([(0.0, "0.0"), (1e-5, "1.5e-06")])
        if g4native.opencourant_history(path, "history", [5], 2)[5] != [0.0, 1.5e-06]:
            raise Red(RED[70].format(what="a good table"))
        for what, rows, label, expected in (("a missing node", [(0.0, "0.0")], "history 6 other var 2", 1),
                                            ("a short table", [(0.0, "0.0")], None, 2),
                                            ("a non-finite value", [(0.0, "nan")], None, 1)):
            table(rows, label) if label else table(rows)
            try:
                g4native.opencourant_history(path, "history", [5], expected)
            except ValueError:
                continue
            raise Red(RED[70].format(what=f"{what} was read"))
    checks += 4
    # the guard
    if any(word in message for key, message in RED.items() for word in NOT_HERE):
        raise Red(RED[3].format(what="a fixed message holds a not-here word"))
    try:
        say(NOT_HERE[0])
    except ValueError:
        checks += 1
    else:
        raise Red(RED[3].format(what="say printed a not-here word"))
    say(f"PASS: self-test, {checks} checks: the reference (series, the T/2 and T properties, a planted wrong rule), "
        f"the peak measure on the sampled reference (period, peak and its time within 1e-4, the trough near T11), "
        f"R-821's mesh condition, the writer (one deck per model; the plate's bytes as 7a4935f's; "
        f"{len(planted)} planted refusals, each named), the "
        f"reader (a good table, a missing node, a short table, a non-finite value), the guard")
    return 0


# ---- the runs --------------------------------------------------------------------------------------------------

def folder_size(folder):
    return sum(p.stat().st_size for p in Path(folder).rglob("*") if p.is_file())


def one_run(g4native, build, n, q0, ishell, end, static):
    label = f"{n}x{n} {q0:g} Pa Ishell {ishell}"
    folder = tempfile.mkdtemp(prefix=f"opencourant_plate_{n}_{int(q0)}_{ishell}_")
    model_path = os.path.join(folder, "model.json")
    with open(model_path, "x", encoding="utf-8") as handle:
        json.dump(plate_model(n, q0, ishell, end), handle)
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
    for listing in sorted(Path(folder).glob("*_000[01].out")):
        lines = listing.read_text(encoding="utf-8", errors="replace").splitlines()
        for k, line in enumerate(lines):
            if "WARNING ID" in line:
                warned.append([f"{listing.name} l.{j + 1}: {lines[j].rstrip()}"
                               for j in range(k, min(k + 5, len(lines)))])
    if warned:                                   # Gate's R-838: no warning is allowed by name in this piece
        for block in warned:
            for line in block:
                say("    " + line)
        raise Red(RED[60].format(run=label, count=len(warned), folder=folder))
    history = result["history"]
    times = history["time"]
    centre = str(plate_model(n, q0, ishell, end)["node_sets"]["centre"][0])
    values = history[centre]
    expected_peak = 2 * static
    moved = [v for v in values if abs(v) > 0.1 * expected_peak]
    if not moved or moved[0] < 0:
        raise Red(RED[8].format(run=label, what="is not toward +z, the pressure's side", folder=folder))
    peak = max(values)
    if not 0.1 * expected_peak <= peak <= 10 * expected_peak:
        raise Red(RED[8].format(run=label, what=f"peaks at {peak:.4e} m, not within 10 times of "
                                               f"{expected_peak:.4e} m", folder=folder))
    try:
        got = measure(times, values, expected_peak, reference(LOADS[0], 3)[1])
    except ValueError:
        raise Red(RED[7].format(run=label, kind="no two peaks", folder=folder))
    with open(os.path.join(folder, "result.txt"), "x", encoding="utf-8") as handle:
        handle.write(json.dumps(dict(got, run=label, seconds=seconds, rows=len(times)), indent=1) + "\n")
    say(f"  run {label}: {seconds:.1f} s; {len(times)} history rows; first peak {got['peak']:.6e} m at "
        f"{got['peak_time'] * 1e3:.5f} ms, second at {got['second_time'] * 1e3:.5f} ms; minimum "
        f"{got['trough']:.3e} m at {got['trough_time'] * 1e3:.5f} ms; midline {got['level']:.6e} m, crossed up at "
        f"{got['ups'][0] * 1e3:.5f} and {got['ups'][1] * 1e3:.5f} ms, down at {got['downs'][0] * 1e3:.5f} and "
        f"{got['downs'][1] * 1e3:.5f} ms; period {got['period'] * 1e3:.5f} ms (peak-to-peak "
        f"{got['period_peaks'] * 1e3:.5f} ms, no band); folder {folder}, {folder_size(folder)} B")
    return dict(got, seconds=seconds, folder=folder)


def run(build):
    import g4native
    import check_opencourant_smoke as smoke
    self_test()
    try:
        files = smoke.check_build(build)
    except smoke.Red as red:
        raise Red(RED[5].format(what=str(red)))
    end = end_time()
    rows, failed = [], []
    results = {}
    static = {q0: reference(q0)[0] for q0 in LOADS}
    _s, period, _m = reference(LOADS[0])
    for n, q0, ishell in [(n, LOADS[0], 12) for n in MESHES] + [(MESHES[-1], LOADS[1], 12),
                                                                (MESHES[-1], LOADS[0], 24)]:
        results[(n, q0, ishell)] = one_run(g4native, build, n, q0, ishell, end, static[q0])
    main_run = results[(MESHES[-1], LOADS[0], 12)]
    expected = {"period": period, "peak": 2 * static[LOADS[0]], "peak_time": period / 2}
    for key in ("period", "peak", "peak_time"):
        error = main_run[key] / expected[key] - 1
        ok = abs(error) <= BAND[key]
        rows.append(f"  {key} at {MESHES[-1]}x{MESHES[-1]}, {LOADS[0]:g} Pa: run {main_run[key]:.6e} reference "
                    f"{expected[key]:.6e} relative {error:+.3e} allowed {BAND[key]:g} {'ok' if ok else 'OUTSIDE'}")
        if not ok:
            failed.append(f"{key} outside its band")
    low = results[(MESHES[-1], LOADS[1], 12)]
    for key, scale in (("peak", LOADS[0] / LOADS[1]), ("period", 1.0)):
        error = low[key] * scale / main_run[key] - 1
        ok = abs(error) <= AMPLITUDE_BAND
        rows.append(f"  {key} at {LOADS[1]:g} Pa over its q0 against {LOADS[0]:g} Pa: relative {error:+.3e} allowed "
                    f"{AMPLITUDE_BAND:g} {'ok' if ok else 'OUTSIDE'}")
        if not ok:
            failed.append(f"the {key}'s amplitude condition")
    for key in ("period", "peak", "peak_time"):
        values = [results[(n, LOADS[0], 12)][key] for n in MESHES]
        ok, sentence = mesh_condition(values, expected[key])
        listed = ", ".join(f"{v:.6e}" for v in values)
        rows.append(f"  {key} by mesh {listed}: {sentence} {'ok' if ok else 'OUTSIDE'}")
        if not ok:
            failed.append(f"the {key}'s mesh condition")
    rows.append(f"  beside, no band: the peak-to-peak period at {MESHES[-1]}x{MESHES[-1]}, {LOADS[0]:g} Pa, relative "
                f"{main_run['period_peaks'] / period - 1:+.3e}; by mesh "
                + ", ".join(f"{results[(n, LOADS[0], 12)]['period_peaks']:.6e}" for n in MESHES))
    q4 = results[(MESHES[-1], LOADS[0], 24)]
    rows.append(f"  beside, no band: Ishell 24 at {MESHES[-1]}x{MESHES[-1]}, {LOADS[0]:g} Pa: period relative "
                f"{q4['period'] / period - 1:+.3e}, peak relative {q4['peak'] / (2 * static[LOADS[0]]) - 1:+.3e}, "
                f"peak time relative {q4['peak_time'] / (period / 2) - 1:+.3e}")
    for row in rows:
        say(row)
    if failed:
        say(RED[9].format(what="; ".join(failed)))
        return 1
    seconds = sum(r["seconds"] for r in results.values())
    say(f"PASS: OpenCourant {smoke.RELEASE} ({smoke.COMMIT[:7]}), {files} files as the zip; the simply supported "
        f"plate, T11 {period * 1e3:.6f} ms, 2 w_static {2 * static[LOADS[0]]:.6e} m: period, peak and its time "
        f"within R-824's bands at {MESHES[-1]} a side, the amplitude and mesh conditions hold; {len(results)} runs, "
        f"{seconds:.0f} s of solver")
    return 0


def main(argv):
    try:
        import g4native
        bridge = g4native.NATIVE.get("opencourant")
        if bridge is None or bridge.SOLVE is None:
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
