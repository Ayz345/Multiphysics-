"""
Stage 9, M3, HP-4 piece 7 (Gate's word GATE_M3_PIECE6_COMMIT_WORD, 6 f): the SC-2 reader, tests/read_krusty_sc2.py.
No transport runs here.

- (1) THE SMOKE: on the smoke's own record (stage9_measurements/m3/sc2_smoke, read, never written) the reader runs to
  its end with --smoke-windows; G-1's closure holds; (C)'s identity holds to 1e-9 K; every line says "SMOKE: NOT A
  RESULT" and nothing is judged.
- (2) SYNTHETIC RECORDS: a small maker writes run folders whose every file says "SYNTHETIC - NOT A RUN" (a top key, or
  a line): the inputs composed by the driver itself, the series, the calls and their field files (by g4wire, on a
  tiny mesh carrying T-A1's 24 places). ONE CASE PER OUTCOME WORD AND PER REFUSAL. Each case's expected word is
  written here from the statement's rule (draft v2 sec. 3-5, E-1..E-6), not from the reader's output.

    .venv-engines/Scripts/python.exe -B tests/test_read_krusty_sc2.py
"""
import contextlib
import io
import json
import math
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.chdir(ROOT)

import g4domain  # noqa: E402
import g4wire  # noqa: E402
import read_krusty_sc2 as reader  # noqa: E402
import run_krusty_free_run as driver  # noqa: E402

KINETICS = ROOT / "examples/engines/krusty/kinetics_groups.json"
SMOKE_RECORD = Path("C:/dev/stage9_measurements/m3/sc2_smoke")
MARK = "SYNTHETIC - NOT A RUN"
DT, N, I_S, L = 5.0, 2182, 1440, 240             # the entry's: 10910 / 5, 7200 / 5, the statement's 20 min / 5
T0 = 1093.15
# the statement's rule, written here (sec. 5): the roundings as uniform u, and the texts' numbers
ROUND2 = math.sqrt((50.0 / math.sqrt(3.0)) ** 2 + (5.0 / math.sqrt(3.0)) ** 2)
ROUND5 = 1.0 / math.sqrt(3.0)
TEXT_U, TEXT_E5 = 150.0, 16.0


def expected_word(d, u):
    """WITHIN if |d| <= 2 u, ABOVE if d > 2 u, BELOW if d < -2 u (sec. 4, rows 2 and 5a)."""
    return "WITHIN" if abs(d) <= 2 * u else ("ABOVE" if d > 2 * u else "BELOW")


# THE TINY MESH: eight pipe faces at 45 i deg (their nodes' mean azimuth exactly that), and T-A1's 24 places, one
# outer node each, half-way between the pipes at 0.1, 0.5, 0.9 of the z extent (-0.125..0.125 m, held by two inner
# nodes); the outer face's nodes are the 24 place nodes.
def tiny_mesh():
    points, faces = [], {"outer": [], "inner": []}
    for k in range(8):
        a = math.radians(45.0 * k)
        ids = []
        for z in (-0.05, 0.05):
            for da in (-0.05, 0.05):
                ids.append(len(points))
                points.append([0.05169258 * math.cos(a) + 0.00635 * math.cos(a + math.pi / 2) * da * 10,
                               0.05169258 * math.sin(a) + 0.00635 * math.sin(a + math.pi / 2) * da * 10, z])
        faces[f"cut:HeatPipe{k}"] = ids
    for fraction in (0.1, 0.5, 0.9):
        z = -0.125 + fraction * 0.25
        for k in range(8):
            a = math.radians(22.5 + 45.0 * k)
            faces["outer"].append(len(points))
            points.append([0.055 * math.cos(a), 0.055 * math.sin(a), z])
    for z in (-0.125, 0.125):
        faces["inner"].append(len(points))
        points.append([0.02, 0.0, z])
    return {"geometry": "Fuel", "frame": "body", "support": "body", "cell_type": "tetra", "face_areas": {},
            "name": MARK, "points": points, "cells": [[0, 1, 2, 3]], "faces": faces,
            "face_cells": {name: [] for name in faces}}


MESH = tiny_mesh()
PLACE_NODES = MESH["faces"]["outer"]          # in the reader's order: heights, then the 8 half-way azimuths
SIGNS = [1.0 if p % 2 == 0 else -1.0 for p in range(24)]   # 12 up, 12 down: the places' mean is the base


def ramp(a, b, steps):
    return [a + (b - a) * k / steps for k in range(1, steps + 1)]


def power_profile(p_min, i_min, p_end, tie=0, monotone=False, min_late=None, dip=None):
    """P(0..N): 2750 W through the run-in; after the step down to p_min at i_min (held for `tie` more steps), up to
    p_end by step N - L, flat at p_end over the last L steps. monotone: down to p_end at N, no rise. min_late: (step,
    value), a lower point at that step inside the last L steps. dip: (step, depth), one step that much below the ramp:
    a next minimum for row 7."""
    P = [2750.0] * (I_S + 1)
    if monotone:
        P += ramp(2750.0, p_end, N - I_S)
        return P
    P += ramp(2750.0, p_min, i_min - I_S)
    P += [p_min] * tie
    P += ramp(p_min, p_end, N - L - len(P) + 1)
    P += [p_end] * L
    if min_late is not None:
        P[min_late[0]] = min_late[1]
    if dip is not None:
        P[dip[0]] -= dip[1]
    assert len(P) == N + 1
    return P


def mean_profile(peak, i_peak, end, tie=0):
    """The places' mean M(i) above t0: 0 through the run-in, up to `peak` at i_peak (held for `tie` more), down to
    `end` at N."""
    M = [0.0] * (I_S + 1)
    M += ramp(0.0, peak, i_peak - I_S)
    M += [peak] * tie
    M += ramp(peak, end, N - len(M) + 1)
    assert len(M) == N + 1
    return M


def make_run(base, run_id, P, M, stored=0.0, spread=0.5, folder_name=None):
    """A synthetic run folder for `run_id`, made as the driver makes one, whose files all say MARK."""
    out = Path(base) / (folder_name or run_id) / "run"
    with contextlib.redirect_stdout(io.StringIO()):
        study, spec, facts = driver.compose(run_id, out, KINETICS)
    block = json.loads(Path(facts["block"]).read_text(encoding="utf-8"))
    external = float(facts["params"]["reactivity_external"])
    work = Path(facts["work"])
    start = {key: block["start"][key] for key in ("rmax", "rmin", "half_z")}
    peak = max(M) or 1.0

    def offsets(i):           # +/- spread x M(i) / peak per place: r_p = +/- spread at the mean's maximum
        return [s * spread * M[i] / peak for s in SIGNS]

    calls, dims_at, pre_field = [], {}, None
    for j in range(N):        # the call for step j + 1, from j dt to (j + 1) dt; its field is T at (j + 1) dt
        i = j + 1
        at = work / f"call_{j:05d}"
        at.mkdir()
        dims = None
        if j % 2 == 0:        # an expanding call every second step hands its dimensions
            dims = {key: value + 1e-4 * i / N for key, value in start.items()}
            dims_at[j] = dims
        values = [T0 + M[i]] * len(MESH["points"])
        for node, extra in zip(PLACE_NODES, offsets(i)):
            values[node] = T0 + M[i] + extra
        response = {"SYNTHETIC": MARK, "values": {},
                    "provenance": {"sink_in_force": f"{'before' if j < I_S else 'after'} (the stated change at "
                                                    f"t = 7200 s)"},
                    "coefficients": {"followed_dimensions": {"Fuel": dims}} if dims else {},
                    "state": {"fingerprints": {"Fuel": [1, 2, 3]}},
                    "mesh_fields": {"temperature": {"Fuel": {"mesh": MESH, "values": values, "kind": "local",
                                                             "location": "point", "body": "Fuel"}}}}
        if j < I_S - 1 and pre_field is not None:      # the run-in's fields are not read: one file, copied
            shutil.copyfile(pre_field[0], at / "response.vtkhdf")
            sent = dict(pre_field[1], **{k: v for k, v in response.items() if k != "mesh_fields"})
        else:
            sent = g4wire.dehydrate(response, str(at / "response.vtkhdf"), {})
            if j < I_S - 1:
                pre_field = (at / "response.vtkhdf", {"mesh_fields": sent["mesh_fields"], "sidecar": sent["sidecar"]})
        (at / "response.json").write_text(json.dumps(sent), encoding="utf-8")
        (at / "request.json").write_text(json.dumps({"SYNTHETIC": MARK, "request": {"t0": j * DT, "t1": i * DT}}),
                                         encoding="utf-8")
        calls.append(at.name)
    # the samples: P at i dt; the engine's answers of the call from i dt at the sample i dt (the last one held)
    T = [T0 + M[min(k + 1, N)] for k in range(N + 1)]
    rho, dims = [], None
    for k in range(N + 1):
        if k < N and k in dims_at:
            dims = dims_at[k]
        terms, _sigma = g4domain.feedback_at(block, dict(dims, temperature=T[k]))
        rho.append((external + math.fsum(terms.values())) * 1e5)
    store = [stored] * (N + 1)
    lost = [1330.0] * (N + 1)
    segments = []
    (out / "segments").mkdir()
    for k, (a, b) in enumerate(((0, I_S), (I_S, N)), 1):
        idx = list(range(a, b + 1))
        series = {"model.heat_source@Fuel": [P[x] for x in idx], "model.reactivity@Fuel": [rho[x] for x in idx],
                  "engine_meshfem_per_step.temperature@Fuel": [T[x] for x in idx],
                  "engine_meshfem_per_step.energy_stored@Fuel": [store[x] for x in idx],
                  "engine_meshfem_per_step.energy_lost@Fuel": [lost[x] for x in idx]}
        if k == 1:            # the boundary's earlier sample holds the state from before: a value the reader drops
            for name in series:
                if name != "model.heat_source@Fuel":
                    series[name][-1] = series[name][-2]
        record = {"SYNTHETIC": MARK, "k": k, "dt": DT, "t": [x * DT for x in idx], "series": series}
        name = f"segments/record_{k}.json"
        (out / name).write_text(json.dumps(record), encoding="utf-8")
        segments.append({"k": k, "t": [a * DT, b * DT], "record": name, "calls": calls[a:b]})
    driven = {"SYNTHETIC": MARK, "run": run_id, "change": facts["change"], "t0": facts["t0"],
              "connection": facts["connection"], "block": facts["block"], "kinetics": facts["kinetics"],
              "saved": facts["saved"], "reactivity_external": external, "live": None,
              "worker": {"argv": [str(a) for a in facts["argv"][:3]]}, "work": str(work), "clock": [0.0, N * DT],
              "ends": [I_S * DT, N * DT], "segments": segments, "lost": [], "not_whole": [], "failed": [],
              "running": None, "sittings": [{"started": 0.0, "resume": False}]}
    (out / "driver.json").write_text(json.dumps(driven), encoding="utf-8")
    return out


BASE = Path(tempfile.mkdtemp(prefix="test_read_krusty_sc2_"))
CACHE = {}


def run_of(key, run_id, **profile):
    """One synthetic run per key, made once."""
    if key not in CACHE:
        P = profile.get("P") or power_profile(**profile.get("power", {}))
        M = profile.get("M") or mean_profile(**profile.get("mean", {}))
        CACHE[key] = make_run(BASE, run_id, P, M, stored=profile.get("stored", 0.0), folder_name=key)
    return CACHE[key]


def profile(U, e5):
    """A run whose U is p_end 1340 W less p_min (the minimum at step 1600) and whose e5 is its mean's peak (step 1700)."""
    return {"power": {"p_min": 1340.0 - U, "i_min": 1600, "p_end": 1340.0},
            "mean": {"peak": e5, "i_peak": 1700, "end": 3.0}}


# Each central's sides sit near it, so that u2 and u5 carry terms of a fixed size whatever the central: FP U + 10 and
# e5 + 1, FM U - 10 and e5 - 1, SR U + 20 and e5 + 2 (uF2 10 W, uS2 20 W; uF5 1 K, uS5 2 K)
SIDE_MOVE = {"SC2_FP": (10.0, 1.0), "SC2_FM": (-10.0, -1.0), "SC2_SR": (20.0, 2.0)}
NORMAL = profile(150.0, 16.0)


def sides_for(U, e5):
    return {role: run_of(f"side_{role}_{U:g}_{e5:g}", role, **profile(U + du, e5 + de))
            for role, (du, de) in SIDE_MOVE.items()}


def side(role):
    return sides_for(150.0, 16.0)[role]


def reading(central=None, centre=(150.0, 16.0), **sides):
    """The reader on a set: the central and each side run folder (the sides about `centre` unless given)."""
    given = {"SC2": central or run_of("central_normal", "SC2", **NORMAL)}
    near = sides_for(*centre)
    for role in ("SC2_FP", "SC2_FM", "SC2_SR"):
        given[role] = sides.get(role) or near[role]
    side_dir = Path(tempfile.mkdtemp(prefix="side_", dir=BASE)) / "side"
    return reader.read({k: str(v) for k, v in given.items()}, side_dir)


def u2_of(U):
    """sec. 5: sqrt(uF2^2 + uS2^2 + the roundings^2), uF2 = |U_FP - U_FM| / 2, uS2 = |U_SR - U|."""
    fp, fm, sr = (U + SIDE_MOVE[r][0] for r in ("SC2_FP", "SC2_FM", "SC2_SR"))
    return math.sqrt((abs(fp - fm) / 2) ** 2 + abs(sr - U) ** 2 + ROUND2 ** 2)


def u5_of(e5, u_place=0.5):
    """sec. 5: sqrt(uF5^2 + uS5^2 + u_place^2 + 0.577^2); u_place by (C): the maker's places rise +/- 0.5 K about the
    mean at its maximum, so half their range is 0.5 K."""
    fp, fm, sr = (e5 + SIDE_MOVE[r][1] for r in ("SC2_FP", "SC2_FM", "SC2_SR"))
    return math.sqrt((abs(fp - fm) / 2) ** 2 + abs(sr - e5) ** 2 + u_place ** 2 + ROUND5 ** 2)


@unittest.skipUnless(SMOKE_RECORD.is_dir(), "the smoke's record is not on this machine")
class TheSmoke(unittest.TestCase):

    def test_the_reader_runs_to_its_end_on_the_smokes_record(self):
        side_dir = Path(tempfile.mkdtemp(prefix="side_", dir=BASE)) / "side"
        lines, outcome = reader.read({"SC2_SMOKE": str(SMOKE_RECORD)}, side_dir, smoke_windows=2)
        self.assertTrue(all(line.startswith("SMOKE: NOT A RESULT | ") for line in lines))
        self.assertTrue(lines[-1].endswith("== THE OUTCOMES: row 2 NOT JUDGED (the smoke); row 5a NOT JUDGED (the "
                                           "smoke)"))
        worst = outcome["closures"]["SC2_SMOKE"]["worst"][0]
        self.assertLessEqual(worst, 1e-9)
        self.assertLessEqual(abs(outcome["formed"]["SC2"]["identity"]), 1e-9)
        terms = json.loads((side_dir / "terms_SC2_SMOKE.json").read_text(encoding="utf-8"))
        self.assertEqual(len(terms["samples"]), 13)
        self.assertEqual(sorted(terms["samples"][0]["pcm"]), ["half_z", "rmax", "rmin", "temperature"])


class TheOutcomeWords(unittest.TestCase):

    def check(self, outcome, row2, row5a):
        self.assertEqual(outcome["row 2"], row2)
        self.assertEqual(outcome["row 5a"], row5a)

    def judged(self, U, e5, key):
        central = run_of(key, "SC2", **profile(U, e5))
        lines, outcome = reading(central, centre=(U, e5))
        u2, u5 = u2_of(U), u5_of(e5)
        self.assertAlmostEqual(outcome["u2"], u2, delta=1e-9)
        self.assertAlmostEqual(outcome["u5"], u5, delta=1e-9)
        self.check(outcome, expected_word(U - TEXT_U, u2), expected_word(e5 - TEXT_E5, u5))
        return lines, outcome

    def test_within(self):
        lines, outcome = self.judged(150.0, 16.0, "central_normal")
        self.assertEqual((outcome["row 2"], outcome["row 5a"]), ("WITHIN", "WITHIN"))
        self.assertTrue(any(line.startswith("   SAID: ") for line in lines))
        self.assertTrue(all(MARK in Path(p).read_text(encoding="utf-8")
                            for p in (CACHE["central_normal"] / "driver.json",
                                      CACHE["central_normal"] / "segments/record_1.json",
                                      CACHE["central_normal"] / "work/call_00000/response.json")))

    def test_above(self):
        # u2 = sqrt(10^2 + 20^2 + 29.01^2) = 36.63 W: U 250 W is d2 100 W > 73.3 W; u5 2.363 K: e5 22 is d5 6 > 4.73
        _lines, outcome = self.judged(250.0, 22.0, "central_above")
        self.assertEqual((outcome["row 2"], outcome["row 5a"]), ("ABOVE", "ABOVE"))

    def test_below(self):
        _lines, outcome = self.judged(50.0, 10.0, "central_below")
        self.assertEqual((outcome["row 2"], outcome["row 5a"]), ("BELOW", "BELOW"))

    def test_central_no_minimum(self):
        # P falls through the whole window: i* = N, inside the last 240 steps (E-2)
        central = run_of("central_monotone", "SC2", power={"p_min": 0.0, "i_min": 0, "p_end": 1340.0,
                                                           "monotone": True}, mean=NORMAL["mean"])
        lines, outcome = reading(central)
        self.assertEqual(outcome["formed"]["SC2"]["i_star"], N)
        self.check(outcome, "NO MINIMUM", "WITHIN")
        self.assertIn("   NOT FORMED (row 0: NO MINIMUM)", lines)

    def test_a_side_run_with_no_minimum(self):
        fp = run_of("side_fp_monotone", "SC2_FP", power={"p_min": 0.0, "i_min": 0, "p_end": 1340.0,
                                                         "monotone": True}, mean=profile(160.0, 17.0)["mean"])
        lines, outcome = reading(SC2_FP=fp)
        self.check(outcome, "NOT JUDGED (SC2_FP shows no minimum)", "WITHIN")
        self.assertTrue(any(reader.SAID["no minimum, side"] in line for line in lines))

    def test_central_d2_not_met(self):
        central = run_of("central_unbalanced", "SC2", stored=5.0, **NORMAL)     # D-2a: 5 W beyond +/- 2 W
        _lines, outcome = reading(central)
        self.check(outcome, "NOT A RUN OF RECORD", "NOT A RUN OF RECORD")

    def test_a_side_run_with_d2_not_met(self):
        sr = run_of("side_sr_unbalanced", "SC2_SR", stored=-5.0, **profile(170.0, 18.0))
        _lines, outcome = reading(SC2_SR=sr)
        self.check(outcome, "NOT JUDGED (SC2_SR not balanced)", "NOT JUDGED (SC2_SR not balanced)")

    def test_the_minimum_inside_the_last_240_steps(self):
        # the lowest point at N - 100: i* inside the last L steps, NO MINIMUM though U is large (E-2, E-6)
        central = run_of("central_late", "SC2", power={"p_min": 1190.0, "i_min": 1600, "p_end": 1340.0,
                                                       "min_late": (N - 100, 1100.0)}, mean=NORMAL["mean"])
        _lines, outcome = reading(central)
        f = outcome["formed"]["SC2"]
        self.assertEqual(f["i_star"], N - 100)
        self.assertGreater(f["U"], 10.0)
        self.check(outcome, "NO MINIMUM", "WITHIN")

    def test_u_10_w_exactly(self):
        # U > 10 W is strict (E-2): 1340 - 1330 = 10 W reads NO MINIMUM
        central = run_of("central_u10", "SC2", power={"p_min": 1330.0, "i_min": 1600, "p_end": 1340.0},
                         mean=NORMAL["mean"])
        _lines, outcome = reading(central)
        self.assertEqual(outcome["formed"]["SC2"]["U"], 10.0)
        self.check(outcome, "NO MINIMUM", "WITHIN")

    def test_a_tie_in_i_star_and_in_i5(self):
        # four steps at the minimum and four at the mean's maximum: the first of each (E-2, E-4). One step 30 W below
        # the rising ramp at 1700: below both neighbours and >= 10 W below the highest P since i*, so row 7's next
        # minimum is j = 1700 and the period (1700 - 1600) x 5 s = 500 s (sec. 4, row 7)
        central = run_of("central_ties", "SC2", power={"p_min": 1190.0, "i_min": 1600, "p_end": 1340.0, "tie": 3,
                                                       "dip": (1700, 30.0)},
                         mean={"peak": 16.0, "i_peak": 1700, "end": 3.0, "tie": 3})
        lines, outcome = reading(central)
        f = outcome["formed"]["SC2"]
        self.assertEqual(f["i_star"], 1600)
        self.assertEqual(f["i5"], 1700)
        self.assertEqual((f["j"], f["period"]), (1700, 500.0))
        self.assertIn("   j 1700; t(j) - t(i*) = 500.0 s: REPORTED", lines)
        self.check(outcome, "WITHIN", "WITHIN")


class TheRefusals(unittest.TestCase):

    def refused(self, pattern, given=None, smoke_windows=None):
        given = given or {"SC2": run_of("central_normal", "SC2", **NORMAL), "SC2_FP": side("SC2_FP"),
                          "SC2_FM": side("SC2_FM"), "SC2_SR": side("SC2_SR")}
        side_dir = Path(tempfile.mkdtemp(prefix="side_", dir=BASE)) / "side"
        with self.assertRaisesRegex(reader.Refused, pattern):
            reader.read({k: str(v) for k, v in given.items()}, side_dir, smoke_windows)
        self.assertFalse(side_dir.exists(), "a refusal wrote a side file")

    def copy(self, name):
        source = run_of("central_normal", "SC2", **NORMAL)
        target = BASE / f"copy_{name}" / "run"
        shutil.copytree(source, target)
        driven = json.loads((target / "driver.json").read_text(encoding="utf-8"))
        driven.update(work=str(target / "work"), saved=str(target / "saved"))     # the copy's own calls
        (target / "driver.json").write_text(json.dumps(driven), encoding="utf-8")
        return target, driven

    def given_with(self, central):
        return {"SC2": central, "SC2_FP": side("SC2_FP"), "SC2_FM": side("SC2_FM"), "SC2_SR": side("SC2_SR")}

    def test_a_folder_given_as_another_run(self):
        given = {"SC2": side("SC2_FP"), "SC2_FP": run_of("central_normal", "SC2", **NORMAL),
                 "SC2_FM": side("SC2_FM"), "SC2_SR": side("SC2_SR")}
        self.refused("is the run 'SC2_FP', given as SC2", given)

    def test_inputs_that_differ_from_the_drivers_entry(self):
        target, driven = self.copy("inputs")
        path = target / "inputs" / "meshfem_connection.json"
        connection = json.loads(path.read_text(encoding="utf-8"))
        connection["draw"]["cut:HeatPipe2"] = 260.0
        path.write_text(json.dumps(connection, indent=1), encoding="utf-8")
        self.refused("composed inputs differ from the driver's entry", self.given_with(target))

    def test_a_change_that_is_not_the_drivers_entry(self):
        target, driven = self.copy("change")
        driven["change"] = dict(driven["change"], switch=7100.0)
        (target / "driver.json").write_text(json.dumps(driven), encoding="utf-8")
        self.refused("and the driver's entry for SC2 is", self.given_with(target))

    def test_a_lost_a_not_whole_and_a_failed_segment(self):
        for key in ("lost", "not_whole", "failed"):
            with self.subTest(key=key):
                target, driven = self.copy(key)
                driven[key] = [{"segment": 2, "said": MARK}]
                (target / "driver.json").write_text(json.dumps(driven), encoding="utf-8")
                self.refused(f"holds a {key.replace('_', ' ')} segment", self.given_with(target))

    def test_the_smoke_given_as_a_run_of_record_and_the_smoke_windows_with_a_run_of_record(self):
        self.refused("is the rehearsal, not a run of record", {"SC2_SMOKE": BASE, "SC2": BASE, "SC2_FP": BASE,
                                                               "SC2_FM": BASE})
        self.refused("--smoke-windows reads the smoke alone", smoke_windows=2)

    def test_a_missing_call_folder_and_a_missing_field_file(self):
        target, driven = self.copy("call")
        shutil.rmtree(target / "work" / "call_01000")
        self.refused("the call folder .* is missing", self.given_with(target))
        target, driven = self.copy("field")
        (target / "work" / "call_01500" / "response.vtkhdf").unlink()
        self.refused("has no field file", self.given_with(target))


if __name__ == "__main__":
    unittest.main(verbosity=1)
