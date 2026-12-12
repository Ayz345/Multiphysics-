"""Stage 10, piece 5: plasticity and failure, a single brick pulled to its Cockcroft-Latham failure.

    OPENCOURANT_PATH=<the unpacked release's OpenCourant folder> python tests/check_opencourant_failure.py
    OPENCOURANT_PATH=<as above> python tests/check_opencourant_failure.py --isolid 18     E2 of S10B_PLAN_12 (1: E1)
    OPENCOURANT_PATH=<as above> python tests/check_opencourant_failure.py --nonlocal 1.5     its method C, LE_MAX mm
    python tests/check_opencourant_failure.py --self-test     the writer's cards, no solver

The case (S10B_PLAN_9 (d) red 4 and its ERRATUM_1): one 0.5 mm brick of candidate 1's
AA6016-T4 (Granum et al., EPJ Web of Conferences 183, 01032 (2018), Tables 3 and 4: C1_PDF_P3_5.txt l.311-316) as
/MAT/LAW131 with /FAIL/COCKCROFT, its three faces at x = 0, y = 0 and z = 0 held in their normal, its top face pulled
in z at a true constant strain rate RATE: the engine integrates a logarithmic strain (Ismstr 0 reads as 4 for
Isolid 24, hm_read_prop14.F l.283-284 at cb760c2), so the top face moves at v(t) = RATE H exp(RATE t), from t = 0, as
the /IMPVEL function, sampled every TABLE_STEP (linear between samples: the rate's relative error at most
(RATE TABLE_STEP)^2 / 8, 1.25e-7). The brick's own history (/TH/BRIC: the stress, PLAS, TEMP, PLSR, OFF; its columns
come unnamed and are named by the engine's codes, BRIC_CODES) is read against c1's model whole:
- the starter's listing shows LAW131 and /FAIL/COCKCROFT read with each parameter as written, and no WARNING ID or
  ERROR ID line: if not, STOP: LAW128 with its stated gap is the next ruling's choice, not a further version;
- the stress: sigma_eq = [sigma0 + Q1 (1 - exp(-C1 p)) + Q2 (1 - exp(-C2 p))] (1 + pdot/pdot0)^c (1 - T*^m), Eq. (2),
  with the engine's own p (PLAS), pdot (PLSR) and T (TEMP), on every row from yield to the failure;
- the temperature: T = T0 + chi / (rho cp) times the integral of sigma_eq dp, Eq. (3), adiabatic at every rate
  (DEIS and DEAD blank: DEAD reads as minus infinity, below this brick's 100/s as below the plate's rates, the
  review's NOTE B), from the rows, the interval where PLAS leaves 0 by the mean of the yield stress and its
  end stress and the trapezoid after it (flow_rows, W's integral too); the stress is read against
  Eq. (2) whole, its rate and thermal terms on;
- the deletion: W, the integral of max(sigma1, 0) dp from the rows (Eq. (4)), reaches C0 in the row where OFF first
  leaves 1. In that interval W's integrand is the row before's value (the element carried that stress until
  its deletion inside the interval; the deleted row's zero stress is the deletion, not the flow), and PLAS stops at
  the deletion, so W at that row by this form is C0 by the engine's own rule: W at the row before is below
  C0, and W at the row is within DELETION_BAND of C0, both margins printed.
The band on the stress and on the temperature is STRESS_BAND and TEMP_BAND of the value (proposed, stated; the
engine's iterative return mapping's tolerance is NOT READ). The plate at three sizes (S10B_PLAN_9 (b))
is check_opencourant_slit_plate.py (S10B_PLAN_11). Its deletion times are stated with their lag:
the ANIM flag turns 0 up to 4 cycles after W reaches C0, 4 x 2.29e-7 s = 0.92 microseconds at 1.5 mm (0.46 at
0.75 mm), plus one output interval (the review's NOTE C).

Reds, in order: 1 the writer writes no LAW131; 2 no build (run_engines' not-here words, so the tier skips it); 3 the
writer's self-test, or the build not the pinned release's; 41 the starter's listing does not echo each parameter as
written, or it holds a WARNING ID or ERROR ID line (a STOP), read first, whether or not the run went on; on it
each word's hit count and the listing's material block are printed first, so a refused card is told from a
wording or a duplicate miss; 4 the run failed or a listing holds a WARNING ID or ERROR ID (the engine listing's tail
is printed: what it prints once no element is active); 5 the history's columns; 6 the stress against
Eq. (2); 7 the temperature against Eq. (3); 8 the deletion against C0 (the carry form, DELETION_BAND).
Red 2 alone may carry a not-here word; every other message passes through say; any other exception prints
"FAIL 0:" and its type name.
"""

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

from check_opencourant_contact import NOT_HERE, say  # noqa: E402

# c1's Tables 3 and 4 (C1_PDF_P3_5.txt l.311-316), SI
SIGMA0, Q1, C1, Q2, C2, PDOT0, WC = 115.0e6, 97.5e6, 24.9, 240.9e6, 2.0, 5e-4, 199.0e6
E, NU, RHO, CP, CHI, TR, TM, C, M = 70000e6, 0.3, 2700.0, 910.0, 0.9, 293.0, 923.0, 0.001, 1.0
H = 0.5e-3                  # the brick's edge, c1's element size (C1_PDF_P3_5.txt l.444-448)
RATE = 100.0                # 1/s, the true (logarithmic) strain rate, constant from t = 0
# Eq. (2) with Eq. (3), integrated at a constant 100/s plastic rate to W = C0 (the review's integration in
# LINE_S10B_P5_CODE, and ours, dp 1e-6, trapezoid): p 0.6648, a rise of 72.9 K, sigma 348.8 MPa; with the elastic
# strain sigma/E 0.0050, a total logarithmic strain 0.6698, at t = 0.6698 / RATE = 6.698e-3 s. Yield near 1.66e-5 s.
FAILURE_T = 6.698e-3        # s, that estimate
HISTORY_EVERY = 1e-5        # s
# END is 10 output rows past the estimate (stated): a stress 1 percent under Eq. (2), red 6's band, moves W's
# crossing by about 0.01 W / sigma = 0.0057 in p, 5.7e-5 s, under 6 rows; the run then goes on with no active
# element for at most about 10 rows.
END = 6.8e-3                # s
TABLE_STEP = 1e-5           # s, the velocity table's sampling
RUN_SECONDS = 1800
STRESS_BAND = 0.01          # of Eq. (2)'s value, proposed
TEMP_BAND = 0.01            # of the temperature rise, proposed
DELETION_BAND = 1e-3        # of C0, |W at the failure row - C0|; the run prints red 7's ratio beside it
VARS = ["OFF", "SX", "SY", "SZ", "SXY", "SYZ", "SXZ", "PLAS", "TEMP", "PLSR"]
BRICK = 1
# The /TH/BRIC variables' codes: their places in the starter's table VARS (hm_read_thgrou.F l.416-420, VARS1 first,
# l.1829-1834, at cb760c2), the engine's channels (thsol.F l.59-72). HM_THVARC keeps the codes asked in the table's
# ascending order, not the deck's (hm_read_thvarc.F l.162-168), and the engine writes the values in that order
# (thsol.F l.2257-2260). DAMA (19) is not asked: the engine fills it for law 24 only (thsol.F l.77,
# l.769-772), so for LAW131 it is a zero column that would read as no damage.
BRIC_CODES = {"OFF": 1, "SX": 2, "SY": 3, "SZ": 4, "SXY": 5, "SYZ": 6, "SXZ": 7, "PLAS": 12, "TEMP": 13, "PLSR": 14}
# th_to_csv's global labels as this build writes them for this deck (OpenCourant/Tools at 3fc8c859,
# output_converters/th_to_csv/src/th_to_csv.c l.1203-1242: 22 named, then one "NO NAME" for the 23rd), their words
# joined by one space as opencourant_tables joins them. With no titles file (the engine writes none without /TH/TITLE)
# it labels a group's columns "<group> <id> var i", i the column's own place counted from time at 0 (l.1258-1260): a
# column count, not the engine's code (P5_BRICK_DIAG.txt).
TH_GLOBALS = ("INTERNAL ENERGY", "KINETIC ENERGY", "X-MOMENTUM", "Y-MOMENTUM", "Z-MOMENTUM", "MASS", "TIME STEP",
              "ROTATION ENERGY", "EXTERNAL WORK", "SPRING ENERGY", "CONTACT ENERGY", "HOURGLASS ENERGY",
              "ELASTIC CONTACT ENERGY", "FRICTIONAL CONTACT ENERGY", "DAMPING CONTACT ENERGY", "PLASTIC WORK",
              "ADDED MASS", "PERCENTAGE ADDED MASS", "INLET MASS", "OUTLET MASS", "INLET ENERGY", "OUTLET ENERGY",
              "NO NAME")

RED = {
    1: "FAIL 1: no plasticity in the writer: g4native's OpenCourant writer refuses LAW131 or /FAIL/COCKCROFT",
    3: "FAIL 3: the writer's self-test failed: {what}",
    4: "FAIL 4: the run failed ({kind}); its folder is kept: {folder}",
    40: "FAIL 4: the solver's listings hold {count} WARNING ID or ERROR ID line(s), each above; its folder is kept: "
        "{folder}",
    41: "FAIL 41: STOP: the starter's listing does not show {what}; LAW128 with its stated gap is the next ruling's "
        "choice; its folder is kept: {folder}",
    5: "FAIL 5: the brick's history: {what}; its folder is kept: {folder}",
    6: "FAIL 6: the stress against Eq. (2): {what}; its folder is kept: {folder}",
    7: "FAIL 7: the temperature against Eq. (3): {what}; its folder is kept: {folder}",
    8: "FAIL 8: the deletion against C0: {what}; its folder is kept: {folder}",
}


class Red(Exception):
    """A red with its fixed message already formatted."""


# The brick's /PROP/SOLID Isolid: 24, the shipped one point with physical stabilization, or S10B_PLAN_12's variants
# E1, 1 (one point, viscous hourglass; h blank, which the starter reads as 0.1: hm_read_prop14.F l.362-366 at cb760c2)
# and E2, 18 (8 points; for LAW131 with Icpre and Ismstr blank the starter runs it as element 17 with Icpre 1 and
# Ismstr 2: sgrtails.F l.1168-1249). Ismstr is written 0, blank, at each.
ISOLIDS = (24, 1, 18)


def isolid_option(argv):
    """(Isolid, the other arguments): --isolid N at most once, N one of ISOLIDS; 24 when it is not given.

    Any other argument that starts with --isolid (--isolid=18 among them) is refused, so a variant asked in another
    form never runs as the shipped brick."""
    isolid, rest, seen, k = 24, [], 0, 0
    message = f"--isolid takes one of {', '.join(str(n) for n in ISOLIDS)}, once"
    while k < len(argv):
        if argv[k].startswith("--isolid") and argv[k] != "--isolid":
            raise ValueError(message)
        if argv[k] != "--isolid":
            rest.append(argv[k])
            k += 1
            continue
        seen += 1
        if seen > 1 or k + 1 >= len(argv) or argv[k + 1] not in {str(n) for n in ISOLIDS}:
            raise ValueError(message)
        isolid = int(argv[k + 1])
        k += 2
    return isolid, rest


# S10B_PLAN_12's method C: the material regularized by /NONLOCAL/MAT/1 with one element length target, LE_MAX, given
# in mm here (1.5, one length for the 1.5, 0.75 and 0.5 mm meshes) and written in metres; Wc as written below.
NONLOCAL_MM = ("1.5",)


def nonlocal_option(argv):
    """(LE_MAX in metres, or None for no /NONLOCAL card; the other arguments): --nonlocal L at most once, L one of
    NONLOCAL_MM in mm. Any other argument that starts with --nonlocal is refused, as --isolid's are."""
    le_max, rest, seen, k = None, [], 0, 0
    message = f"--nonlocal takes LE_MAX in mm, one of {', '.join(NONLOCAL_MM)}, once"
    while k < len(argv):
        if argv[k].startswith("--nonlocal") and argv[k] != "--nonlocal":
            raise ValueError(message)
        if argv[k] != "--nonlocal":
            rest.append(argv[k])
            k += 1
            continue
        seen += 1
        if seen > 1 or k + 1 >= len(argv) or argv[k + 1] not in NONLOCAL_MM:
            raise ValueError(message)
        le_max = float(argv[k + 1]) / 1000
        k += 2
    return le_max, rest


def variant_tag(isolid=24, le_max=None):
    """The run folder's name part for a variant: none for the shipped brick, else isolid{N}_ and nonlocal{L}mm_."""
    return (f"isolid{isolid}_" if isolid != 24 else "") + (f"nonlocal{le_max * 1000:g}mm_" if le_max is not None
                                                           else "")


def nonlocal_line(le_max):
    """The record's variant line for method C, said before the run."""
    return (f"  the material nonlocal by /NONLOCAL/MAT/1, a variant of S10B_PLAN_12 (method C): Wc as is, LE_MAX "
            f"{le_max * 1000:g} mm, not a match test against c1; the shipped material has none")


def material(le_max=None):
    """c1's model as LAW131 with /FAIL/COCKCROFT (ERRATUM_1); with LE_MAX (m), /NONLOCAL/MAT too."""
    law = {"law": "elasto_plastic", "density": RHO, "E": E, "nu": NU,
           "voce": [SIGMA0, Q1, C1, Q2, C2], "rate": {"C": C, "reference": PDOT0},
           "thermal": {"Tref": TR, "Tmelt": TM, "m": M}, "heating": {"T0": TR, "eta": CHI, "cp": CP},
           "failure": {"kind": "cockcroft", "C0": WC, "ALPHA": 1.0, "FAILIP": 1}}
    if le_max is not None:
        law["nonlocal"] = {"LE_MAX": le_max}
    return law


def velocity_table():
    """v(t) = RATE H exp(RATE t), the top face's velocity for a constant logarithmic strain rate, every TABLE_STEP from
    0 to END."""
    count = round(END / TABLE_STEP)
    times = [round(k * TABLE_STEP, 12) for k in range(count + 1)]
    return [[t, RATE * H * math.exp(RATE * t)] for t in times]


def brick_model(isolid=24, le_max=None):
    """One brick, nodes 1 to 8 at the corners of [0, H]^3, held on three faces, its top face pulled in z."""
    corners = [(x, y, z) for z in (0.0, H) for y in (0.0, H) for x in (0.0, H)]
    nodes = [[k + 1, *p] for k, p in enumerate(corners)]
    on = {key: sorted(k + 1 for k, p in enumerate(corners) if p[axis] == value)
          for key, axis, value in (("x0", 0, 0.0), ("y0", 1, 0.0), ("z0", 2, 0.0), ("top", 2, H))}
    return {"name": "BRICK1", "units": "SI", "frame": "body", "nodes": nodes,
            "parts": [{"id": 1, "name": "brick", "kind": "solid", "property": {"Isolid": isolid, "Ismstr": 0},
                       "elements": [[BRICK, 1, 2, 4, 3, 5, 6, 8, 7]]}],
            "material": material(le_max), "node_sets": on,
            "supports": [{"set": "x0", "fix": "x"}, {"set": "y0", "fix": "y"}, {"set": "z0", "fix": "z"}],
            "velocities": [{"set": "top", "dir": "z", "table": velocity_table()}],
            "times": {"end": END, "history_every": HISTORY_EVERY, "fields_every": END / 10},
            "history": {"bricks": [BRICK], "brick_vars": VARS},
            "switches": {"contact": False, "erosion": False, "failure": True, "plasticity": True, "restart": False}}


def flow_stress(p, pdot, temp):
    """Eq. (2) (C1_PDF_P3_5.txt l.233-242)."""
    star = max(temp - TR, 0.0) / (TM - TR)
    return ((SIGMA0 + Q1 * (1 - math.exp(-C1 * p)) + Q2 * (1 - math.exp(-C2 * p)))
            * (1 + max(pdot, 0.0) / PDOT0) ** C * (1 - star ** M))


# The starter's echo of each parameter (OpenCourant at cb760c2): its words, the value written, the relative bound of
# its print. 1PG20.13 prints 14 digits; Cockcroft's C0 prints E12.4 (hm_read_fail_cockcroft.F l.118).
ECHO = [("INITIAL DENSITY", RHO, 1e-12),                                       # hm_read_elasto_plastic.F90 l.665
        ("YOUNG MODULUS (E)", E, 1e-12), ("POISSON RATIO (NU)", NU, 1e-12),     # hm_read_elasticity_isotropic l.137-138
        ("INITIAL YIELD STRESS (R0)", SIGMA0, 1e-12),                           # hm_read_work_hardening_voce l.108-114
        ("VOCE 1 SATURATION STRESS (Q1)", Q1, 1e-12), ("VOCE 1 SATURATION RATE (B1)", C1, 1e-12),
        ("VOCE 2 SATURATION STRESS (Q2)", Q2, 1e-12), ("VOCE 2 SATURATION RATE (B2)", C2, 1e-12),
        ("VOCE 3 SATURATION STRESS (Q3)", 0.0, 0.0), ("VOCE 3 SATURATION RATE (B3)", 0.0, 0.0),
        ("NON-LINEAR STRAIN-RATE DEPENDENCY EXPONENT (CS)", C, 1e-12),          # ..._srate_dependency_nonlinear l.113-120
        ("REFERENCE STRAIN RATE (DPS)", PDOT0, 1e-12), ("VISCOPLASTIC FLAG (VP)", 1, 0.0),
        ("STRAIN RATE FILTERING FREQUENCY (FCUT)", 10000.0, 1e-12),               # FCUT blank: 10000 Hz (l.98)
        ("REFERENCE TEMPERATURE (TREF)", TR, 1e-12),                            # ..._therm_softening_johnsoncook l.101-103
        ("MELTING TEMPERATURE (TMELT)", TM, 1e-12), ("SOFTENING EXPONENT (M)", M, 1e-12),
        ("INITIAL TEMPERATURE (T0)", TR, 1e-12),                                # ..._self_heating_taylor l.109-113
        ("TAYLOR-QUINNEY COEFFICIENT (ETA)", CHI, 1e-12), ("THERMAL MASSIC CAPACITY (CP)", CP, 1e-12),
        ("COEFFICIENT C0", WC, 5e-4), ("FILTER COEFFICIENT EMA", 1.0, 5e-4),    # hm_read_fail_cockcroft.F l.118-121
        ("NUMBER OF FAILED INTG. POINTS PRIOR TO ELEM DELETION", 1, 0.0)]
# The starter's echo of /NONLOCAL/MAT, its heading and LE_MAX by 1PG20.13 (hm_read_nonlocal.F l.180-190 at cb760c2).
NONLOCAL_ECHO = ("NON-LOCAL REGULARIZATION", "MAXIMAL ELEMENT LENGTH TARGET")
ECHO_WORDS = ["MATERIAL MODEL: ELASTO-PLASTIC", "VON MISES YIELD CRITERION", "JOHNSON-COOK THERMAL SOFTENING",
              "COCKROFT-LATHAM FAILURE CRITERIA", "PLASTIC STRAIN INCTEMENT USED"]


def echo_report(lines):
    """Each ECHO word's hit count and the listing's lines from MATERIAL MODEL: ELASTO-PLASTIC to the Cockcroft
    block's end, printed before red 41, so a refused card is told from a wording or a duplicate miss."""
    say(f"  the starter's listing: {len(lines)} lines")
    for words in ECHO_WORDS:
        say(f"  {sum(words in line for line in lines)} line(s) hold {words!r}")
    for words, _value, _bound in ECHO:
        starts = [line for line in lines if line.strip().startswith(words)]
        say(f"  {len(starts)} line(s) start with {words!r}, {sum('=' in line for line in starts)} with '='")
    start = next((k for k, line in enumerate(lines) if "MATERIAL MODEL: ELASTO-PLASTIC" in line), None)
    if start is None:
        say("  no line holds 'MATERIAL MODEL: ELASTO-PLASTIC'; the listing's last 40 lines:")
        for line in lines[-40:]:
            say("    " + line.rstrip())
        return
    ends = [k for k, line in enumerate(lines) if k > start and ("NUMBER OF FAILED INTG. POINTS" in line
                                                                 or "PLASTIC STRAIN INCTEMENT USED" in line)]
    end = min(max(ends) + 3 if ends else start + 150, start + 300, len(lines))
    say(f"  the listing's l.{start + 1} to l.{end}:")
    for line in lines[start:end]:
        say("    " + line.rstrip())


def nonlocal_misses(lines, le_max):
    """What the starter's listing does not show of /NONLOCAL/MAT: its heading once and LE_MAX as written."""
    misses = [] if sum(NONLOCAL_ECHO[0] in line for line in lines) == 1 else [f"{NONLOCAL_ECHO[0]!r} once"]
    hits = [line.split("=", 1)[1] for line in lines if line.strip().startswith(NONLOCAL_ECHO[1]) and "=" in line]
    try:
        got = float(hits[0]) if len(hits) == 1 else None
    except ValueError:
        got = None
    if got is None or abs(got - le_max) > 1e-12 * le_max:
        misses.append(f"{NONLOCAL_ECHO[1]} = {le_max!r} (it prints {got!r})")
    return misses


def engine_tail(folder, count=25):
    """Each engine listing's last lines, so the record shows what the engine prints once no element is
    active; red 40 is judged on the WARNING ID and ERROR ID lines printed with their text."""
    for listing in sorted(Path(folder).glob("*_[0-9][0-9][0-9][0-9].out")):
        if listing.name.endswith("_0000.out"):
            continue
        lines = listing.read_text(encoding="utf-8", errors="replace").splitlines()
        say(f"  {listing.name}, its last {min(count, len(lines))} of {len(lines)} lines:")
        for line in lines[-count:]:
            say("    " + line.rstrip())


def read_echo(lines):
    """Each ECHO parameter's printed value, by its words, from the starter's listing lines; missing or twice: None."""
    found = {}
    for words, _value, _bound in ECHO:
        hits = [line.split("=", 1)[1] for line in lines if line.strip().startswith(words) and "=" in line]
        try:
            found[words] = float(hits[0]) if len(hits) == 1 else None
        except ValueError:
            found[words] = None
    return found


def self_test():
    import g4native
    checks = 0
    name, starter, engines = g4native.opencourant_deck(brick_model())
    lines = starter.split("\n")
    if lines[4] != "2612".rjust(10) or "/MAT/LAW131/1" not in lines or "/FAIL/COCKCROFT/1" not in lines:
        raise Red(RED[3].format(what="the brick's deck is not a 2612 deck with /MAT/LAW131/1 and /FAIL/COCKCROFT/1"))
    checks += 1
    k = lines.index("/IMPVEL/1")
    if lines[k + 2] != "401".rjust(10) + "Z".rjust(10) + " " * 10 + "0".rjust(10) + str(101).rjust(10):
        raise Red(RED[3].format(what=f"the /IMPVEL line {lines[k + 2]!r}"))
    k = lines.index("/TH/BRIC/4")
    if lines[k + 2] != "".join(v.ljust(10) for v in VARS) or lines[k + 3] != str(BRICK).rjust(10):
        raise Red(RED[3].format(what="the /TH/BRIC variables or brick id"))
    checks += 2
    # the build's unnamed form planted (time, the 23 globals, then the brick's run from var 24), each column
    # holding its own place, so a name's column is told by its value; asked in the deck's order and shuffled
    def planted(run, names=VARS):
        heads = ["time", *TH_GLOBALS, *run]
        return {label: [float(k)] for k, label in enumerate(heads)}, names
    first = 1 + len(TH_GLOBALS)
    unnamed = [f"bricks {BRICK} var {first + k}" for k in range(len(VARS))]
    expected = {name: [float(first + k)] for k, name in enumerate(sorted(VARS, key=BRIC_CODES.get))}
    shuffled = ["TEMP", "SZ", "PLSR", "OFF", "SXZ", "PLAS", "SY", "SXY", "SX", "SYZ"]
    for history, names in (planted(unnamed), planted(unnamed, shuffled)):
        if brick_columns(history, names, "<planted>") != expected:
            raise Red(RED[3].format(what=f"the brick's unnamed columns not laid by their codes ({names})"))
    checks += 1
    gap = unnamed[:4] + [f"bricks {BRICK} var {first + 11}"] + unnamed[5:]
    named = unnamed[:-1] + [f"bricks {BRICK} PLSR"]
    for what, (history, names) in (("a gap", planted(gap)), ("a named label", planted(named)),
                                   ("one column short", planted(unnamed[:-1])),
                                   ("one column over", planted(unnamed + [f"bricks {BRICK} var {first + 10}"])),
                                   ("a name with no code", planted(unnamed, VARS[:-1] + ["DAMA"])),
                                   ("a global missing", ({k: v for k, v in planted(unnamed)[0].items()
                                                          if k != "NO NAME"}, VARS))):
        try:
            brick_columns(history, names, "<planted>")
        except Red as red:
            if not str(red).startswith("FAIL 5:"):
                raise
        else:
            raise Red(RED[3].format(what=f"the brick's column reader takes {what}"))
    checks += 1
    listing = ["     INITIAL DENSITY. . . . . . . =   2700.000000000000",
               "     COEFFICIENT C0. . . . . . . . . . . . .=  0.1990E+09", "     YOUNG MODULUS (E). . . =   7.0E10"]
    got = read_echo(listing)
    if got["INITIAL DENSITY"] != 2700.0 or got["COEFFICIENT C0"] != 199e6 or got["YOUNG MODULUS (E)"] != 7e10 \
            or got["POISSON RATIO (NU)"] is not None:
        raise Red(RED[3].format(what="the listing reader on planted lines"))
    checks += 1
    if flow_stress(0.0, 0.0, TR) != SIGMA0:
        raise Red(RED[3].format(what="Eq. (2) at p = 0, no rate, T = Tr is not sigma0"))
    checks += 1
    # a planted yield-crossing interval, one function for both reds: PLAS 0, 0, then 0.01 and 0.03
    # under stresses 100, 200, 300, 310, yield 250 in the crossing; the interval where PLAS leaves 0 takes the mean of
    # yield and the row's end ((250 + 300) / 2 x 0.01), the next the trapezoid (305 x 0.02); the end form 300 x
    # 0.01, the trapezoid over the rows 250 x 0.01
    forms = flow_rows([0.0, 0.0, 0.01, 0.03], [100.0, 200.0, 300.0, 310.0], [None, None, 250.0, None])
    if not all(math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-15) for a, b in
               zip(sum(forms, []), [0.0, 0.0, 2.75, 8.85] + [0.0, 0.0, 3.0, 9.1] + [0.0, 0.0, 2.5, 8.6])):
        raise Red(RED[3].format(what=f"the flow integral's forms on a planted yield crossing ({forms})"))
    checks += 1
    # a planted deletion row: PLAS 0, 0.1, 0.2, 0.25 under max(sigma1, 0) of 0, 100, 100 and the
    # deleted row's 0; the trapezoid gives W 0, 5, 15, 17.5, the carry form at the failure row 15 + 100 x 0.05 = 20.
    # C0 at 20 holds, just inside the band (20.019: |20 - C0| = 0.019 <= 0.020019) holds, just outside on either side
    # (20.03 and 19.97: 0.03 over 0.02003 and 0.01997) does not, and 15 (W at the row before not below it) does not
    plas, firsts = [0.0, 0.1, 0.2, 0.25], [0.0, 100.0, 100.0, 0.0]
    w_rows = flow_rows(plas, firsts, [None, 0.0, None, None])[0]
    band = deletion_band(w_rows, plas, firsts, 3)
    verdicts = [deletion_holds(*band, c0) for c0 in (20.0, 20.019, 20.03, 19.97, 15.0)]
    if not (math.isclose(w_rows[3], 17.5) and math.isclose(band[0], 15.0) and math.isclose(band[1], 20.0)
            and verdicts == [True, True, False, False, False]):
        raise Red(RED[3].format(what=f"the deletion band on a planted deletion row ({w_rows}, {band}, {verdicts})"))
    checks += 1
    # red 4's text on a planted failure: the message with its not-here words replaced, and the innermost
    # file:line, here this file's raise
    def planted():
        raise ValueError(f"OpenCourant is {NOT_HERE[0]}: T01.csv holds 200 rows, not the schedule's 201")
    try:
        planted()
    except ValueError as error:
        text = failure_text(error)
    line = planted.__code__.co_firstlineno + 1
    if text != (f"ValueError: OpenCourant is [a not-here word]: T01.csv holds 200 rows, not the schedule's 201 at "
                f"{os.path.basename(__file__)}:{line}") or any(word in text for word in NOT_HERE) \
            or failure_text(KeyError("x")) != "KeyError: 'x'":
        raise Red(RED[3].format(what=f"red 4's text on a planted failure ({text})"))
    checks += 1
    table = velocity_table()
    lift, worst = 0.0, 0.0                  # the top face's lift, the trapezoid of the table's velocities
    for (t0, v0), (t1, v1) in zip(table, table[1:]):
        lift += 0.5 * (v0 + v1) * (t1 - t0)
        worst = max(worst, abs(math.log(1 + lift / H) - RATE * t1))
    if table[0] != [0.0, RATE * H] or table[-1][0] != END or len(table) != round(END / TABLE_STEP) + 1 \
            or worst > 1e-6 or FAILURE_T + 5 * HISTORY_EVERY > END:
        raise Red(RED[3].format(what="the velocity table is not RATE H exp(RATE t) from 0 to END, or END is not past "
                                     "the failure's estimate"))
    checks += 1
    say(f"PASS: self-test, {checks} checks: the brick's 2612 deck with LAW131 and /FAIL/COCKCROFT, its /IMPVEL and "
        f"/TH/BRIC lines, the brick's unnamed columns laid by their codes and six planted refusals, the listing "
        f"reader on planted lines, Eq. (2) at rest, the flow integral on a planted yield crossing, the deletion "
        f"band on a planted deletion row, red 4's text on a planted failure, the constant-rate velocity table")
    return 0


def flow_rows(plas, ends, at_yield):
    """The integral of an integrand over dp to each row, for both reds (red 7's sigma_eq, red 8's max(sigma1,
    0)): (form, end form, trapezoid). Plastic flow starts at yield, so in the interval where PLAS leaves 0 the integrand
    runs from its value at yield (at_yield[k]) to its value at the row's end: the interval's trapezoid in p, the mean of
    the two. The trapezoid over the rows would weight dp with half the row before's elastic stress, at which no
    plastic work is done (red 7's 24.64 % on the first row of flow, GATE_S10B_P5_BRICK_RED7_RULING); the end form,
    the row's end value, is 0.41 % high there (the review's NOTE B). Every later interval: the trapezoid. The end form
    and the trapezoid are returned for the check's print only. The caller gives the start of flow: at_yield[k],
    the integrand's value at yield, is used only in the interval where PLAS leaves 0; this function assumes nothing of
    the stress state."""
    form, end, plain = [0.0], [0.0], [0.0]
    for k in range(1, len(plas)):
        dp = plas[k] - plas[k - 1]
        trapezoid = 0.5 * (ends[k] + ends[k - 1]) * dp
        crossing = plas[k - 1] <= 0 < plas[k]
        plain.append(plain[-1] + trapezoid)
        end.append(end[-1] + (ends[k] * dp if crossing else trapezoid))
        form.append(form[-1] + (0.5 * (at_yield[k] + ends[k]) * dp if crossing else trapezoid))
    return form, end, plain


def failure_text(error):
    """Red 4's kind with the exception's own message and its innermost file:line (P5_PLATE_15_DIAG.txt: the
    kind alone hid g4native.py:7639's row guard). A not-here word in the message is replaced, so the line still
    passes through say (red 2's rule)."""
    import traceback
    message = str(error)
    for word in NOT_HERE:
        message = message.replace(word, "[a not-here word]")
    frames = traceback.extract_tb(error.__traceback__) if error.__traceback__ is not None else []
    where = f" at {os.path.basename(frames[-1].filename)}:{frames[-1].lineno}" if frames else ""
    return f"{type(error).__name__}: {message}{where}"


def deletion_band(w_rows, plas, ends, failed):
    """The carry form: (W at the row before the failure row, W at it) where, in the interval where OFF leaves 1,
    W's integrand is the row before's value ends[failed - 1]: the element carried that stress until its deletion
    inside the interval, and the failure row's zero stress is the deletion, not the flow (p5_brick_3.txt's 0 margin:
    the trapezoid there took half the increment, LINE_S10B_P5_BRICK_RUN_3 NOTE B). Red 8 asks deletion_holds."""
    return w_rows[failed - 1], w_rows[failed - 1] + ends[failed - 1] * (plas[failed] - plas[failed - 1])


def deletion_holds(before, at, c0):
    """PLAS stops at the deletion, so W at the failure row by the carry form is C0 by the engine's own rule:
    W at the row before is below C0 (OFF was still 1 there), and |W at the row - C0| is at most DELETION_BAND of C0."""
    return before < c0 and abs(at - c0) <= DELETION_BAND * c0


def brick_columns(history, names, folder):
    """The brick's columns by name: th_to_csv writes them unnamed, so the labels must be time, the build's 23
    globals (TH_GLOBALS), then one run of "bricks <id> var N" with N from 24 up by one, exactly one column per name
    asked, and nothing after; the names are laid on that run in the order of their codes (BRIC_CODES). A label before
    the run not in that form, a gap, a named label, a count other than the request's or a name with no code: red 5,
    so a converter that labels otherwise is a red, not a silent remap."""
    labels = list(history)
    head = ["time", *TH_GLOBALS]
    if labels[:len(head)] != head:
        raise Red(RED[5].format(what=f"the labels before the brick's are not time and th_to_csv's {len(TH_GLOBALS)} "
                                     f"globals ({labels[:len(head)]})", folder=folder))
    unknown = [name for name in names if name not in BRIC_CODES]
    if unknown:
        raise Red(RED[5].format(what=f"no pinned code for {unknown}", folder=folder))
    run = labels[len(head):]
    want = [f"bricks {BRICK} var {len(head) + k}" for k in range(len(names))]
    if run != want:
        raise Red(RED[5].format(what=f"the brick's columns are {run}, not {want}: one unnamed run of {len(names)}, "
                                     f"as th_to_csv writes it with no titles file", folder=folder))
    return {name: history[label] for name, label in zip(sorted(names, key=BRIC_CODES.get), run)}


def run(build, isolid=24, le_max=None):
    import g4native
    import check_opencourant_smoke as smoke
    self_test()
    try:
        smoke.check_build(build)
    except smoke.Red as red:
        raise Red(RED[3].format(what=f"the build is not the pinned release's ({red})"))
    if isolid != 24:
        say(f"  the brick's Isolid {isolid}, a variant of S10B_PLAN_12 (method E); the shipped brick is 24")
    if le_max is not None:
        say(nonlocal_line(le_max))
    folder = tempfile.mkdtemp(prefix="opencourant_failure_brick_" + variant_tag(isolid, le_max))
    case = brick_model(isolid, le_max)
    path = os.path.join(folder, "model.json")
    with open(path, "x", encoding="utf-8") as handle:
        json.dump(case, handle)
    started = time.monotonic()
    try:
        result = g4native.NATIVE["opencourant"].SOLVE(None, {"model": path, "build": build, "timeout": RUN_SECONDS},
                                                      folder)
    except Exception as error:
        result = error
    seconds = time.monotonic() - started
    # the listing first: it is the proof the starter read LAW131 and each parameter as written; a starter that
    # refused the card is this STOP, not a bare failed run
    listing = Path(folder) / f"{case['name']}_0000.out"
    lines = listing.read_text(encoding="utf-8", errors="replace").splitlines() if listing.is_file() else []
    misses = [repr(words) for words in ECHO_WORDS if not any(words in line for line in lines)]
    got = read_echo(lines)
    misses += [f"{words} = {value!r} (it prints {got[words]!r})" for words, value, bound in ECHO
               if got[words] is None or abs(got[words] - value) > bound * abs(value)]
    warned = [f"{listing.name} l.{k + 1}: {line.rstrip()}" for k, line in enumerate(lines)
              if "WARNING ID" in line or "ERROR ID" in line]
    if le_max is not None:
        misses += nonlocal_misses(lines, le_max)
    if warned:
        misses.append(f"a read with no warning or error ({len(warned)} WARNING ID or ERROR ID line(s), each above)")
    if misses:
        echo_report(lines)
        if le_max is not None:
            k = next((k for k, line in enumerate(lines) if NONLOCAL_ECHO[0] in line), None)
            say(f"  no line holds {NONLOCAL_ECHO[0]!r}" if k is None else f"  the listing's l.{k + 1} to l.{k + 6}:")
            for line in [] if k is None else lines[k:k + 6]:
                say("    " + line.rstrip())
        for line in warned:
            say("    " + line)
        for miss in misses[1:]:
            say(f"  also not shown: {miss}")
        raise Red(RED[41].format(what=misses[0], folder=folder))
    if isinstance(result, Exception):
        engine_tail(folder)
        raise Red(RED[4].format(kind=failure_text(result), folder=folder))
    warned = []
    for listing in sorted(Path(folder).glob("*_[0-9][0-9][0-9][0-9].out")):
        lines = listing.read_text(encoding="utf-8", errors="replace").splitlines()
        warned += [f"{listing.name} l.{k + 1}: {line.rstrip()}" for k, line in enumerate(lines)
                   if "WARNING ID" in line or "ERROR ID" in line]
    if warned:
        engine_tail(folder)
        for line in warned:
            say("    " + line)
        raise Red(RED[40].format(count=len(warned), folder=folder))
    history = {k: v for k, v in result["history"].items()}
    t = history["time"]
    named = brick_columns(history, VARS, folder)
    off, plas, temp, plsr = (named[v] for v in ("OFF", "PLAS", "TEMP", "PLSR"))
    stress = [named[v] for v in ("SX", "SY", "SZ", "SXY", "SYZ", "SXZ")]
    rows = len(t)
    failed = next((k for k in range(rows) if off[k] < 1.0), None)
    if failed is None or failed < 2:
        raise Red(RED[5].format(what=f"OFF never leaves 1 in {rows} rows to t = {t[-1]!r} s, or at once (the "
                                     f"estimate {FAILURE_T!r} s)", folder=folder))

    def eq(k):
        sx, sy, sz, sxy, syz, sxz = (s[k] for s in stress)
        return math.sqrt(0.5 * ((sx - sy) ** 2 + (sy - sz) ** 2 + (sz - sx) ** 2) + 3 * (sxy ** 2 + syz ** 2 + sxz ** 2))

    def principal_max(k):
        sx, sy, sz, sxy, syz, sxz = (s[k] for s in stress)
        mean = (sx + sy + sz) / 3
        a, b, c = sx - mean, sy - mean, sz - mean
        j2 = (a * a + b * b + c * c) / 2 + sxy ** 2 + syz ** 2 + sxz ** 2
        if j2 <= 0:
            return mean
        j3 = a * b * c + 2 * sxy * syz * sxz - a * syz ** 2 - b * sxz ** 2 - c * sxy ** 2
        theta = math.acos(max(-1.0, min(1.0, j3 / 2 * (3 / j2) ** 1.5))) / 3
        return mean + 2 * math.sqrt(j2 / 3) * math.cos(theta)

    yielded = [k for k in range(failed) if plas[k] > 0]
    if len(yielded) < 10:
        raise Red(RED[5].format(what=f"{len(yielded)} rows between yield and failure", folder=folder))
    worst = max(yielded, key=lambda k: abs(eq(k) - flow_stress(plas[k], plsr[k], temp[k]))
                / flow_stress(plas[k], plsr[k], temp[k]))
    stress_off = abs(eq(worst) - flow_stress(plas[worst], plsr[worst], temp[worst])) \
        / flow_stress(plas[worst], plsr[worst], temp[worst])
    if stress_off > STRESS_BAND:
        raise Red(RED[6].format(what=f"at t = {t[worst]!r} s (p = {plas[worst]:.5f}, pdot = {plsr[worst]:.4g}, T = "
                                     f"{temp[worst]:.3f} K) the stress is {eq(worst):.6g} Pa, Eq. (2) "
                                     f"{flow_stress(plas[worst], plsr[worst], temp[worst]):.6g} Pa: "
                                     f"{stress_off:.4%} over {STRESS_BAND:.0%}", folder=folder))
    # red 7's start of flow is Eq. (2) evaluated at p = 0 with the row's own PLSR and TEMP (116.22 MPa
    # on p5_brick_3.txt's first row of flow, its PLSR 18.87/s; 116.41 MPa was the nominal 100/s's, NOTE A of
    # LINE_S10B_P5_BRICK_RUN_3), not the bare SIGMA0. Red 8's W caller
    # gives that value times the row's sigma1 / sigma_eq, the stress state's shape held across the interval; in this
    # uniaxial brick the factor is 1 to the printed digits, printed below on the yield row, and a multiaxial case reads
    # its own factor there rather than inheriting the brick's
    eqs = [eq(k) for k in range(failed + 1)]
    yields = [flow_stress(0.0, plsr[k], temp[k]) for k in range(failed + 1)]
    firsts = [max(principal_max(k), 0.0) for k in range(failed + 1)]
    factors = [s / q if q > 0 else 0.0 for s, q in zip(firsts, eqs)]
    w_rows = flow_rows(plas[:failed + 1], firsts, [y * f for y, f in zip(yields, factors)])[0]
    for k in (k for k in range(1, failed + 1) if plas[k - 1] <= 0 < plas[k]):
        say(f"  start of flow, row {k}, t = {t[k]!r} s: Eq. (2) at p = 0 with PLSR {plsr[k]:.6g} and TEMP "
            f"{temp[k]:.6g} K is {yields[k]:.6g} Pa; W's factor sigma1 / sigma_eq {factors[k]:.9g}, W's integrand at "
            f"yield {yields[k] * factors[k]:.6g} Pa (the row's end {firsts[k]:.6g} Pa)")
    heat, ended, plain = flow_rows(plas[:failed + 1], eqs, yields)
    flowing = [k for k in range(1, failed) if heat[k] > 0]
    off_at = {k: abs((temp[k] - TR) - CHI * heat[k] / (RHO * CP)) / (CHI * heat[k] / (RHO * CP)) for k in flowing}
    hot = max(flowing, key=off_at.get)
    temp_off = off_at[hot]
    # rise / integral of sigma_eq dp by three forms, beside chi/(rho cp), at the first 5 rows of
    # flow, a quarter, a half and the last before failure, so the change of form is seen, not only its result
    say(f"  rise / integral of sigma_eq dp, chi/(rho cp) = {CHI / (RHO * CP):.6g} K/(J/m^3): row, t, the check's form"
        f", the end form, the trapezoid over the rows")
    for k in dict.fromkeys(flowing[:5] + [flowing[len(flowing) // 4], flowing[len(flowing) // 2], flowing[-1]]):
        say(f"    row {k}, t = {t[k]!r} s: " + ", ".join(
            f"{(temp[k] - TR) / form[k]:.6g}" if form[k] > 0 else "nan" for form in (heat, ended, plain)))
    if temp_off > TEMP_BAND:
        raise Red(RED[7].format(what=f"at row {hot}, t = {t[hot]!r} s, the rise TEMP - T0 is {temp[hot] - TR:.6g} K "
                                     f"and chi/(rho cp) times the integral of sigma_eq dp "
                                     f"{CHI * heat[hot] / (RHO * CP):.6g} K (rise / integral "
                                     f"{(temp[hot] - TR) / heat[hot]:.6g}, chi/(rho cp) "
                                     f"{CHI / (RHO * CP):.6g}): {temp_off:.4%} over {TEMP_BAND:.0%}", folder=folder))
    before, at = deletion_band(w_rows, plas, firsts, failed)
    last = flowing[-1]
    ratio = (temp[last] - TR) / heat[last]
    say(f"  deletion, row {failed}, t = {t[failed]!r} s: W at the row before {before:.9g} Pa (C0 - W {WC - before:.9g} "
        f"Pa), at the row by the carry form {at:.9g} Pa (W - C0 {at - WC:.9g} Pa, {(at - WC) / WC:.4e} of C0 against "
        f"the band {DELETION_BAND:.1e}); the trapezoid with the deleted row's zero stress gave {w_rows[failed]:.9g} Pa")
    say(f"  beside the band: red 7's rise / integral at row {last}, the last before failure, "
        f"{ratio:.9g} against chi/(rho cp) {CHI / (RHO * CP):.9g}, {ratio / (CHI / (RHO * CP)) - 1:.4e} relative")
    if not deletion_holds(before, at, WC):
        raise Red(RED[8].format(what=f"OFF leaves 1 at t = {t[failed]!r} s with W {before:.9g} Pa at the row before "
                                     f"and {at:.9g} Pa at it by the carry form: C0 {WC:.9g} Pa asks W before below it "
                                     f"and W at within {DELETION_BAND:.1e} of it", folder=folder))
    engine_tail(folder)
    say(f"  run: {seconds:.1f} s; {rows} rows; yield to failure {len(yielded)} rows; failure row t = {t[failed]!r} s "
        f"(the estimate {FAILURE_T!r} s), p = {plas[failed]:.5f}, T = {temp[failed]:.3f} K, OFF {off[failed]!r}; "
        f"W at the rows "
        f"{before:.6g} and {at:.6g} Pa against C0 {WC:.6g}; stress worst {stress_off:.4%} at "
        f"t = {t[worst]!r} s; temperature worst {temp_off:.4%}; folder {folder}")
    say(f"PASS: OpenCourant {smoke.RELEASE} ({smoke.COMMIT[:7]}); one 0.5 mm brick of c1's AA6016-T4 as LAW131 in a "
        f"2612 deck, read by the starter as written; the stress on Eq. (2) whole within {STRESS_BAND:.0%}, the "
        f"temperature on Eq. (3) within {TEMP_BAND:.0%}, OFF leaving 1 where W reaches C0; {seconds:.0f} s of solver")
    return 0


def main(argv):
    try:
        import g4native
        bridge = g4native.NATIVE.get("opencourant")
        if bridge is None or bridge.SOLVE is None:
            say(RED[1])
            return 1
        try:
            g4native.opencourant_deck(brick_model())
        except ValueError:
            say(RED[1])
            return 1
    except Exception as error:
        print(f"FAIL 0: {type(error).__name__}", flush=True)
        return 1
    try:
        isolid, argv = isolid_option(argv)
        le_max, argv = nonlocal_option(argv)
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
    build = (argv[0] if argv and not argv[0].startswith("-") else "") or os.environ.get("OPENCOURANT_PATH", "")
    if not build or not os.path.isdir(build):
        # Red 2, the one message that may read as not here, outside the guard.
        print(f"FAIL 2: OpenCourant is not runnable here: no build folder at {build or '<OPENCOURANT_PATH unset>'}",
              flush=True)
        return 1
    try:
        return run(os.path.abspath(build), isolid, le_max)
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
