"""
Stage 9, M3, HP-4 piece 7: the reader OF ITS OWN for SC-2, KRUSTY's loss-of-heat-removal test (ruling F-2; plan P4-6;
the HP-5 statement draft v2 063ad2ef, sec. 3-5, with errata E-1..E-5 (GATE_M3_HP5_DRAFT_V2_RULING), E-6
(GATE_M3_HP5_ERRATA_E6) and form (C) of u_place (GATE_M3_UPLACE_ANSWER); Gate's word GATE_M3_PIECE6_COMMIT_WORD, 6).
The free run's reader is not touched; nothing here is imported from it.

It reads the FOUR run folders the driver (tests/run_krusty_free_run.py) wrote - SC2, SC2_FP, SC2_FM and SC2_SR - and
prints ONE result text: each run's own facts; D-2 on every run (E-6); row 0 on every run (E-2, E-3); rows 1-9; u2 and
u5 with every term; the test's power beside each judged row; the outcome word of each judged row; and the sentences
the statement fixes, each beside its row. The reactivity's four terms in pcm per sample go to a side file per run.

    .venv-engines/Scripts/python.exe -B tests/read_krusty_sc2.py --side-dir <new folder> SC2=<folder> \
        SC2_FP=<folder> SC2_FM=<folder> SC2_SR=<folder>
    .venv-engines/Scripts/python.exe -B tests/read_krusty_sc2.py --side-dir <new folder> --smoke-windows 2 \
        SC2_SMOKE=<folder>
        the rehearsal: its one record stands for all four runs, its windows are n steps, and every line of the
        result says "SMOKE: NOT A RESULT"; nothing is judged

THE STEPS. Step i (1..N) runs from t = (i - 1) dt to i dt. P(i) is model.heat_source@Fuel (rated_power x max(n, 0),
g4domain l.1624-1631) at the sample t = i dt. The engine's call for step i is the one from (i - 1) dt to i dt: its
energy_stored and volume mean (the record's series at the sample t = (i - 1) dt, where the call's answer is recorded)
and its field (the call's field file, the temperature at i dt) are step i's. A segment's last sample repeats the next
segment's first time with the state held from before; that earlier sample is dropped, as the free run's S3 drops it.

THE WINDOWS are the run entry's (driver RECORD_RUNS), never typed here twice: i_s = switch / dt; N = t_end / dt; L =
WINDOW_SECONDS / dt, the statement's 20 minutes. The run-in's windows are i_s - L + 1..i_s and i_s - 2L + 1..i_s - L;
the window after the step is i_s + 1..N, and its last L steps are N - L + 1..N.

a2 (stage 9, M3, route A step 3; plan m3/M3_A2_PLAN_v2.md 0158afcf sec. 3 THE READER, MUST-1; GATE_M3_A2_CODE_WORD):
given FIVE runs - SC-2's four and SC2_A2 (the driver's A2_RUNS) - the central is SC2_A2. uF2, uF5 from SC2_FP against
SC2_FM as now; uS2, uS5 from SC2_SR against SC2 (SC-2's own, never SC2_A2), checked EQUAL to the SC-2 result's printed
terms (SC2_RESULT, at their printed digits) and REFUSED otherwise; u_place SC2_A2's own. D-2a on a run with the coupled
capacity is the mean of energy_stored plus energy_stored_coupled. At every call of an a2 run the worker's stated
capacity is the entry's and its lumped capacity within CAPACITY_AGREEMENT of it, else REFUSED. G2 and G5, the share of
SC-2's gap closed, are printed beside the outcome words. SC2_A2_SMOKE is read alone with --smoke-windows, its record
standing for all five; the uS check is NOT MADE on it. Given SC-2's four, the reading is SC-2's, as before.

    .venv-engines/Scripts/python.exe -B tests/read_krusty_sc2.py --side-dir <new folder> SC2=<folder> \
        SC2_FP=<folder> SC2_FM=<folder> SC2_SR=<folder> SC2_A2=<folder>

PIECE 7b (GATE_M3_PIECE7_COMMIT_WORD, 6 a-f): on a central NO MINIMUM every side run's D-2 and row 0 beside row 2, and
U, d2, u2 "REPORTED, NO TEST MADE" with no test's power (G-4, W-2); a run of record on another kinetics table refused
(W-4); --smoke-windows given a non-number refused; the scratch compose folder removed after the compare (W-6).
"""
import contextlib
import io
import json
import math
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import g4domain  # noqa: E402
import g4wire  # noqa: E402
import run_krusty_free_run as driver  # noqa: E402

RUNS = ("SC2", "SC2_FP", "SC2_FM", "SC2_SR")       # the four runs of record (draft sec. 6)
SMOKE = "SC2_SMOKE"
# a2 (GATE_M3_A2_CODE_WORD): the central with the piece, its rehearsal, the five runs, the entries of both tables
A2 = "SC2_A2"
A2_SMOKE = "SC2_A2_SMOKE"
RUNS_A2 = RUNS + (A2,)
ENTRIES = dict(driver.RECORD_RUNS, **driver.A2_RUNS)
# The SC-2 result's printed terms (note 3 of GATE_M3_A2_CODE_WORD), copied by script from SC2_RESULT l.44-48 (row 2)
# and l.59-64 (row 5a): uS2 and uS5 for the equality check, U and e5 for G2 and G5; each compared as printed (repr).
SC2_RESULT = "C:/dev/stage9_measurements/m3/sc2_reading/SC2_READING_result.txt"
SC2_RESULT_SHA = "033adf4ed533f611804b25b999a25eccbf2d20660d418b3a2664551f23ea5f2d"
SC2_PRINTED = {"U": "579.9874052684289", "uS2": "101.45954247625559",
               "e5": "32.970123781311486", "uS5": "2.445587289030982"}
CAPACITY_AGREEMENT = 1e-12          # a2: the lumped capacity against the stated, relative, at every call
WORDS = ("WITHIN", "ABOVE", "BELOW", "NO MINIMUM", "NOT JUDGED", "NOT A RUN OF RECORD")   # Gate's fixed set

# The statement's numbers (draft v2 sec. 3-5 with E-1..E-6; each a number of the statement, not of the reader)
WINDOW_SECONDS = 1200.0             # "last 20 min" (sec. 3; E-1's 240 steps at dt 5 s)
D2_STORED_W = 2.0                   # D-2a: mean energy_stored within +/- 2 W (sec. 3)
D2_POWER_W = 10.0                   # D-2b: the two windows' mean P within 10 W (sec. 3)
PROMINENCE_W = 10.0                 # row 0's U > 10 W (E-2) and row 7's prominence: the same CHOICE
TEXT_UNDERSHOOT_W = 1350.0 - 1200.0  # row 2: the text's 1350 - 1200 W, ARITHMETIC (sec. 4)
TEXT_MINIMUM_W = 1200.0             # row 2, reported beside: P(i*) - 1200 W
TEXT_END_KW = 1.35                  # row 4, beside
TEXT_EXCURSION_C = 16.0             # row 5a: "about 16 C"
TEXT_PEAK_C = 11.0                  # row 6, beside
U2_ROUNDING = (50.0 / math.sqrt(3.0), 5.0 / math.sqrt(3.0))   # sec. 5: half a last digit as a uniform u
U5_ROUNDING = 1.0 / math.sqrt(3.0)                            # sec. 5: "about" read as +/- 1 C
CLOSURE_PCM = 1e-9                  # G-1: recorded against recomputed reactivity, pcm, every sample
IDENTITY_K = 1e-9                   # E-4: (C)'s identity, the mean of r_p against e5
# G-2 / W-4 (GATE_M3_PIECE7_COMMIT_WORD 6 c): the kinetics table every M3-7 run of record names; a run of record of
# SC-2 on another table is refused (the smoke is not held to it)
KINETICS_SHA = "f3e0f9a43225f7d6291ef8b5c7b7ee9e75aa3a360924cde01c1a9f3f107c48d2"
# T-A1's places (M3_TA1_STATEMENT_v3.md 2e62180c l.89-114), re-stated, not imported (Gate's 6 c)
PIPES = tuple(f"cut:HeatPipe{i}" for i in range(8))
HEIGHTS = (("near-bottom", 0.1), ("middle", 0.5), ("near-top", 0.9))    # l.105-107: of the mesh's z extent
HALF_ANGLE_DEG, HALF_DZ = 5.0, 0.0075                                    # l.108-109: a place's patch

SAID = {
    "D-2": "D-2 is read FIRST, on the record before the step, before any row; both parts must hold, else the run is "
           "NOT A RUN OF RECORD: its values are reported and nothing of it is judged (sec. 3). D-2 is read on EVERY "
           "run of the set (E-6).",
    "row 0": "Row 0 is formed for every run (E-3). MINIMUM iff i* lies before the last 240 steps AND U > 10 W, the "
             "prominence of row 7, the same CHOICE (E-2). A real undershoot whose lowest point falls in the last 240 "
             "steps reads NO MINIMUM; a false NO MINIMUM is possible and is looked for on the record (E-6). P carries "
             "no statistical noise in a not-live run; the integrator's numerical ripple is NOT CHECKED (sec. 4).",
    "row 1": "Not judged (D-1). If P_0 differs from 2750 W, rows 2-9 are read from the model's own start (sec. 4).",
    "row 2": "U is a difference of two of the run's own powers. The model is not told 150 W anywhere: the sink's sums "
             "are 2740 and 1330 W, and the text's 1200 W enters only the comparison (sec. 4). Judged only if all "
             "four runs read MINIMUM (E-3) and all four are balanced (E-6). A side run's U uses its window's minimum "
             "whether or not its own row 0 reads MINIMUM (sec. 5).",
    "no minimum, side": "That a stated move of the feedback or of the surroundings removes the undershoot is then "
                        "the finding (E-3).",
    "no minimum, central": "Rows 2 and 3 are not formed: NO MINIMUM is said as a model-form finding (sec. 4).",
    "no minimum, side not balanced": "{run} not balanced: reported; it does not change a NO MINIMUM, which is the "
                                     "central run's alone",       # G-4 (GATE_M3_PIECE7_COMMIT_WORD 6 a)
    "u": "The roundings as uniform standard uncertainties, half a last digit each, a CHOICE (sec. 5). The terms are put "
         "in quadrature as independent: their independence is NOT GIVEN. FP / FM are a conservative joint move of all "
         "four slopes, not a sampled sigma (sec. 5).",
    "not in u": "NOT in u (sec. 5): the step's time law (a STEP); the mesh (UNMEASURED); k's band (not run); the "
                "footing (sec. 1 item 5); the shape (sec. 1 item 4).",
    "row 3": "Reported; the text gives no time for the minimum (sec. 9).",
    "row 4": "Reported, CIRCULAR: P_end sits near the after-sink's 1330 W by construction; beside it the text's "
             "1.35 kW (sec. 4, E-1).",
    "row 5a": "u_place is a spread between half-way places of THIS model; it is not an estimate of what the text's "
              "unnamed TC average would read, and the places at pipe azimuths have no outer-surface place on this "
              "mesh (GATE_M3_UPLACE_ANSWER). That 16 C is the excursion is the Reviewer's reading (R2), not a text "
              "claim. Its end-value part is pinned (row 5b); a WITHIN comes from the dynamics. The missing reflector "
              "/ vacuum-can feedback (sec. 1 item 11) and T-A1's BELOW act on the same excursion. Beside it, the "
              "text's own spread between azimuths under an uneven draw, ~5 C (ref4 l.1220-1222 L). M(i_s) is the "
              "places' mean at the step, not t0 (sec. 4).",
    "row 5b": "Reported: by construction near the gradient change (T-A1's size); NOT a test (sec. 4).",
    "row 6": "Reported, not judged: which TC, and excursion or end, is NOT GIVEN (sec. 4).",
    "row 7": "Reported: j is the first step after i* whose P is below both neighbours AND lies at least 10 W below "
             "the highest P between i* and j (the prominence, a CHOICE); none: NOT FORMED (sec. 4).",
    "row 8": "Reported, CIRCULAR (t0's role). V is the volume mean, NOT the text's importance-weighted thermostat "
             "(sec. 4, W-3).",
    "row 9": "Reported: rests on t0 (sec. 1 item 12); with the end mean pinned at t0 this row reads the places' offset "
             "from the mean: CIRCULAR IN VALUE though not in source (sec. 4, W-4).",
    "places": "T-A1's places (TA1 statement v3 2e62180c l.89-114), re-stated: the outer face's nodes less every "
              "cut:HeatPipe face's node; the 8 azimuths half-way between neighbouring pipes, each pipe's azimuth the "
              "mean (x, y) of its face's nodes; 3 heights at 0.1, 0.5, 0.9 of the mesh's z extent; a place's value "
              "the plain mean of the outer nodes within 5 deg and 0.0075 m. A patch with no node STOPS.",
    "a2 capacity": "a2 (plan v2 R-1): the fuel's capacity is the text's 6.0 kJ/C, its one c_p made by the worker at "
                   "each call; with it the fuel's own capacity moves off the property table, so a move of the run's "
                   "numbers cannot be laid on the 9.0 kJ/C coupled mass alone.",
    "a2 D-2": "D-2a on a run with the coupled capacity is the mean of the fuel's energy_stored plus the coupled "
              "capacity's energy_stored_coupled, its own quantity (plan v2 R-4); the fuel's energy_stored stays "
              "SC-2's quantity.",
    "a2 u": "a2's u (plan v2 MUST-1): uF from SC-2's FP against FM; uS from SC-2's SR against SC-2's own SC2, checked "
            "equal to the SC-2 result's printed terms; all runs without the piece. u_place is SC2_A2's own. The window "
            "is SC-2's model's spread; the piece's effect on it NOT TESTED.",
    "a2 G": "G2 and G5, fixed before the run: the share of SC-2's gap closed, (U_SC2 - U) / (U_SC2 - 150 W) and "
            "(e5_SC2 - e5) / (e5_SC2 - 16 C), U_SC2 and e5_SC2 the SC-2 result's own digits (checked equal). A reading "
            "of the move, not a judgment.",
    "closure": "G-1: the four terms recomputed by g4domain.feedback_at from the run's own block, the followed "
               "dimensions the latest expanding call handed at or before the sample, and the fuel's volume mean at "
               "the sample; their sum, with the external reactivity, against model.reactivity@Fuel (pcm). The t = 0 "
               "sample holds the first call's answer (the step 0 to dt): its feedback is that state's, not the "
               "start's zero.",
}


class Refused(Exception):
    """A refusal in the reader's own words: it prints no row."""


def sha256(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fmean(values):
    values = list(values)
    return math.fsum(values) / len(values)


def same_inputs(run_id, folder, driven):
    """The run's composed inputs against the driver's entry for its id: the change it ran equal to RECORD_RUNS[id],
    and inputs/ composed again (as --resume composes them, into a scratch folder) byte for byte, the scratch folder's
    path read as the run's. The driver and the reader tied, as S8 ties them."""
    entry = ENTRIES.get(run_id)
    if entry is None:
        raise Refused(f"{run_id} is no run of the driver's RECORD_RUNS")
    if driven.get("change") != entry:
        raise Refused(f"{folder} ran {driven.get('change')!r}, and the driver's entry for {run_id} is {entry!r}")
    made = Path(tempfile.mkdtemp(prefix="read_krusty_sc2_"))   # W-6: this folder alone, removed after the compare
    scratch = made / "run"

    def read(base):
        return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file()}

    try:
        with contextlib.redirect_stdout(io.StringIO()):
            composed = driver.compose(run_id, scratch, driven["kinetics"])
        if composed is None:
            raise Refused(f"{run_id}: the driver refused to compose it again")
        again, ran = read(scratch / "inputs"), read(Path(folder) / "inputs")
    finally:
        shutil.rmtree(made)
    pairs = [(str(scratch), str(Path(driven["saved"]).parent)),
             (json.dumps(str(scratch))[1:-1], json.dumps(str(Path(driven["saved"]).parent))[1:-1])]
    for name in again:
        data = again[name]
        for old, new in pairs:
            data = data.replace(old.encode("utf-8"), new.encode("utf-8"))
        again[name] = data
    if sorted(again) != sorted(ran) or any(again[n] != ran[n] for n in again):
        moved = sorted(n for n in set(again) | set(ran) if again.get(n) != ran.get(n))
        raise Refused(f"{folder}: the composed inputs differ from the driver's entry for {run_id}: {moved}")
    return sorted(ran)


def load_run(run_id, folder):
    """One run's record, checked whole; refused in the reader's words otherwise."""
    folder = Path(folder)
    path = folder / "driver.json"
    if not path.is_file():
        raise Refused(f"{folder} holds no driver.json: no run there")
    driven = json.loads(path.read_text(encoding="utf-8"))
    if driven.get("run") != run_id:
        raise Refused(f"{folder} is the run {driven.get('run')!r}, given as {run_id}")
    for key in ("lost", "not_whole", "failed"):
        if driven.get(key):
            raise Refused(f"{run_id}: its record holds a {key.replace('_', ' ')} segment: {driven[key]}")
    if driven.get("running") is not None or not driven.get("ends") or len(driven["segments"]) != len(driven["ends"]):
        raise Refused(f"{run_id}: the run is not whole ({len(driven.get('segments') or [])} of "
                      f"{len(driven.get('ends') or [])} segments, running {driven.get('running')})")
    if run_id.startswith("SC2") and run_id not in (SMOKE, A2_SMOKE):           # W-4
        table = Path(str(driven.get("kinetics")))
        if not table.is_file():
            raise Refused(f"{run_id}: its kinetics table {table} is not there")
        if sha256(table) != KINETICS_SHA:
            raise Refused(f"{run_id}: its kinetics table {table} is sha256 {sha256(table)}, not the table of the "
                          f"M3-7 runs of record, {KINETICS_SHA} (G-2)")
    inputs = same_inputs(run_id, folder, driven)
    entry = ENTRIES[run_id]
    work = Path(driven["work"])
    coupled_series = "engine_meshfem_per_step.energy_stored_coupled@Fuel" if "coupled_capacity" in entry else None
    samples, calls, dt = [], [], None
    for k, line in enumerate(driven["segments"]):
        record = json.loads((folder / line["record"]).read_text(encoding="utf-8"))
        dt = float(record["dt"]) if dt is None else dt
        series = record["series"]
        if coupled_series is not None and coupled_series not in series:
            raise Refused(f"{run_id}: its entry states a coupled capacity and the record {line['record']} holds no "
                          f"{coupled_series}")
        last = k == len(driven["segments"]) - 1
        for index, t in enumerate(record["t"]):
            if index == len(record["t"]) - 1 and not last:
                continue                    # the boundary's earlier sample, the state held from before: dropped
            samples.append({"t": float(t), "P": series["model.heat_source@Fuel"][index],
                            "rho": series["model.reactivity@Fuel"][index],
                            "T": series["engine_meshfem_per_step.temperature@Fuel"][index],
                            "stored": series["engine_meshfem_per_step.energy_stored@Fuel"][index],
                            "lost": series["engine_meshfem_per_step.energy_lost@Fuel"][index],
                            "coupled": None if coupled_series is None else series[coupled_series][index]})
        for name in line["calls"]:
            at = work / name
            if not (at / "response.json").is_file() or not (at / "request.json").is_file():
                raise Refused(f"{run_id}: the call folder {at} is missing or holds no request / response")
            response = json.loads((at / "response.json").read_text(encoding="utf-8"))
            sidecar = (response.get("sidecar") or {}).get("file")
            if not sidecar or not (at / sidecar).is_file():
                raise Refused(f"{run_id}: the call {at} has no field file ({sidecar})")
            request = json.loads((at / "request.json").read_text(encoding="utf-8"))["request"]
            calls.append({"folder": at, "t0": float(request["t0"]), "t1": float(request["t1"]),
                          "dims": (response.get("coefficients") or {}).get("followed_dimensions", {}).get("Fuel"),
                          "fingerprint": (response.get("state") or {}).get("fingerprints", {}).get("Fuel"),
                          "sink": response["provenance"].get("sink_in_force"),
                          "capacity": response["provenance"].get("capacity_stated")})
    calls.sort(key=lambda c: c["t0"])
    capacity = capacity_check(run_id, entry, calls)
    clock = [float(x) for x in driven["clock"]]
    steps = round((clock[1] - clock[0]) / dt)
    if abs(steps * dt - (clock[1] - clock[0])) > 1e-9 * max(1.0, clock[1]) or clock[1] != float(entry["t_end"]):
        raise Refused(f"{run_id}: its clock {clock} at dt {dt} is not the entry's t_end {entry['t_end']}")
    times = [s["t"] for s in samples]
    if len(samples) != steps + 1 or any(abs(t - j * dt) > 1e-9 * max(1.0, t) for j, t in enumerate(times)):
        raise Refused(f"{run_id}: {len(samples)} samples, not one at each of the {steps + 1} step ends")
    if len(calls) != steps or any(abs(c["t0"] - j * dt) > 1e-9 * max(1.0, c["t0"]) or
                                  abs(c["t1"] - (j + 1) * dt) > 1e-9 * max(1.0, c["t1"]) for j, c in enumerate(calls)):
        raise Refused(f"{run_id}: {len(calls)} calls, not one for each of the {steps} steps")
    return {"id": run_id, "folder": folder, "driven": driven, "entry": entry, "dt": dt, "N": steps,
            "samples": samples, "calls": calls, "inputs": inputs, "driver_sha": sha256(path), "capacity": capacity}


def capacity_check(run_id, entry, calls):
    """a2: each call's own numbers (the worker's provenance capacity_stated, Fuel's): the stated capacity the entry's
    and the lumped capacity within CAPACITY_AGREEMENT of it, recomputed here from the two; the coupled capacity and
    its weight the entry's. None for a run whose entry states neither. Refused otherwise."""
    if "fuel_capacity_J_per_K" not in entry and "coupled_capacity" not in entry:
        return None
    worst = (0.0, None)
    for call in calls:
        stated = call["capacity"]
        try:
            got = json.loads(stated)["Fuel"]
        except (TypeError, ValueError, KeyError):
            raise Refused(f"{run_id}: the call {call['folder']} states no capacity for Fuel ({stated!r}): the piece "
                          f"was not on") from None
        if "fuel_capacity_J_per_K" in entry:
            if got.get("stated_J_per_K") != float(entry["fuel_capacity_J_per_K"]):
                raise Refused(f"{run_id}: the call {call['folder']} stated {got.get('stated_J_per_K')!r} J/K, and the "
                              f"entry {entry['fuel_capacity_J_per_K']!r}")
            agreement = (got["lumped_J_per_K"] - got["stated_J_per_K"]) / got["stated_J_per_K"]
            if not abs(agreement) <= CAPACITY_AGREEMENT:
                raise Refused(f"{run_id}: at the call {call['folder']} the lumped capacity {got['lumped_J_per_K']!r} "
                              f"J/K is {agreement!r} of the stated, beyond {CAPACITY_AGREEMENT}")
            if abs(agreement) > worst[0] or worst[1] is None:
                worst = (abs(agreement), call["t0"])
        if "coupled_capacity" in entry and (got.get("coupled_J_per_K") != float(entry["coupled_capacity"]["J_per_K"])
                                            or got.get("weight") != entry["coupled_capacity"]["weight"]):
            raise Refused(f"{run_id}: the call {call['folder']} coupled {got.get('coupled_J_per_K')!r} J/K by "
                          f"{got.get('weight')!r}, and the entry {entry['coupled_capacity']}")
    return {"worst": worst, "n": len(calls), "first": json.loads(calls[0]["capacity"])["Fuel"]}


def field_of(call):
    """(points, faces, values) of a call's field file (its response's sidecar, hydrated by g4wire)."""
    at = call["folder"]
    try:
        answered = g4wire.hydrate(json.loads((at / "response.json").read_text(encoding="utf-8")), at,
                                  "the response")
        field = answered["mesh_fields"]["temperature"]["Fuel"]
    except Exception as error:
        raise Refused(f"the call {at}: its field file cannot be read: {type(error).__name__}: {error}") from None
    return field["mesh"]["points"], field["mesh"]["faces"], field["values"]


def places(points, faces):
    """T-A1's 24 places on this mesh: [(height name, azimuth deg, [node indices])], and what was found."""
    pipe_nodes = set()
    for face in PIPES:
        if face not in faces:
            raise Refused(f"the field's mesh has no face {face}")
        pipe_nodes.update(faces[face])
    outer = sorted(set(faces["outer"]) - pipe_nodes)
    angles = []
    for face in PIPES:
        ids = faces[face]
        x = math.fsum(points[i][0] for i in ids) / len(ids)
        y = math.fsum(points[i][1] for i in ids) / len(ids)
        angles.append(math.degrees(math.atan2(y, x)) % 360.0)
    angles.sort()
    mids = [(a + ((b - a) % 360.0) / 2.0) % 360.0 for a, b in zip(angles, angles[1:] + angles[:1])]
    z_low, z_high = min(p[2] for p in points), max(p[2] for p in points)
    found = []
    for name, fraction in HEIGHTS:
        z_at = z_low + fraction * (z_high - z_low)
        for mid in mids:
            patch = [i for i in outer
                     if abs((math.degrees(math.atan2(points[i][1], points[i][0])) - mid + 180.0) % 360.0 - 180.0)
                     <= HALF_ANGLE_DEG and abs(points[i][2] - z_at) <= HALF_DZ]
            if not patch:
                raise Refused(f"the place {name} at {mid:.3f} deg has no outer node within {HALF_ANGLE_DEG} deg and "
                              f"{HALF_DZ} m of z {z_at:.6f} m: T-A1's rule STOPS")
            found.append((name, mid, patch))
    return found, {"pipe angles": angles, "z": [z_low, z_high], "outer nodes": len(outer)}


def closure(run, side_dir):
    """G-1: the four terms recomputed per sample, their sum against the recorded reactivity, a side file of them."""
    driven = run["driven"]
    block = json.loads(Path(driven["block"]).read_text(encoding="utf-8"))
    external = float(driven["reactivity_external"])
    rows, worst, dims = [], (0.0, None), None
    calls = iter(run["calls"])
    pending = next(calls, None)
    for sample in run["samples"]:
        while pending is not None and pending["t0"] <= sample["t"] + 1e-9 * max(1.0, sample["t"]):
            if pending["dims"] is not None:
                dims = pending["dims"]
            pending = next(calls, None)
        if dims is None:
            raise Refused(f"{run['id']}: no followed dimensions handed by t = {sample['t']} s")
        terms, sigma = g4domain.feedback_at(block, dict(dims, temperature=sample["T"]))
        pcm = {key: value * 1e5 for key, value in terms.items()}
        total = (external + math.fsum(terms.values())) * 1e5
        gap = abs(total - sample["rho"])
        if gap > worst[0] or worst[1] is None:
            worst = (gap, sample["t"])
        rows.append({"t": sample["t"], "pcm": pcm, "sigma_pcm": sigma * 1e5, "sum_pcm": total,
                     "recorded_pcm": sample["rho"]})
    side = Path(side_dir) / f"terms_{run['id']}.json"
    with open(side, "x", encoding="utf-8") as f:
        json.dump({"run": run["id"], "folder": str(run["folder"]), "unit": "pcm", "said": SAID["closure"],
                   "samples": rows}, f, indent=0)
    if worst[0] > CLOSURE_PCM:
        raise Refused(f"{run['id']}: G-1's closure fails: the recomputed reactivity differs from the recorded by "
                      f"{worst[0]!r} pcm at t = {worst[1]} s, beyond {CLOSURE_PCM} pcm (side file {side})")
    return {"worst": worst, "side": side, "first": rows[0], "n": len(rows)}


def form_run(run, windows):
    """Every row's numbers for one run, by the statement's formulas; nothing judged here."""
    dt, N = run["dt"], run["N"]
    L = windows
    i_s = round(float(run["entry"]["switch"]) / dt)
    if abs(i_s * dt - float(run["entry"]["switch"])) > 1e-9 * max(1.0, i_s * dt):
        raise Refused(f"{run['id']}: the switch {run['entry']['switch']} s is not a whole step of {dt} s")
    if i_s - 2 * L + 1 < 1 or N - L + 1 <= i_s:
        raise Refused(f"{run['id']}: windows of {L} steps do not fit the run-in (1..{i_s}) and the window after the "
                      f"step ({i_s + 1}..{N})")
    sinks = [str(call["sink"]).split(" ", 1)[0] for call in run["calls"]]
    if sinks != ["before"] * i_s + ["after"] * (N - i_s):
        raise Refused(f"{run['id']}: the sink in force does not change at step {i_s}: the calls say "
                      f"{sinks[:3]} ... {sinks[i_s - 2:i_s + 2]} ... {sinks[-2:]}")
    s = run["samples"]
    P = {i: s[i]["P"] for i in range(N + 1)}                    # P(i) at t = i dt
    stored = {i: s[i - 1]["stored"] if s[i - 1]["coupled"] is None else s[i - 1]["stored"] + s[i - 1]["coupled"]
              for i in range(1, N + 1)}   # step i's call answers at the sample (i - 1) dt; a2: the coupled's added
    V = {i: s[i - 1]["T"] for i in range(1, N + 1)}
    runin_last = range(i_s - L + 1, i_s + 1)
    runin_prev = range(i_s - 2 * L + 1, i_s - L + 1)
    window = range(i_s + 1, N + 1)
    last = range(N - L + 1, N + 1)
    d2a = fmean(stored[i] for i in runin_last)
    d2b = fmean(P[i] for i in runin_last) - fmean(P[i] for i in runin_prev)
    balanced = abs(d2a) <= D2_STORED_W and abs(d2b) <= D2_POWER_W
    i_star = min(window, key=lambda i: (P[i], i))               # the first if tied (E-2)
    p_end = fmean(P[i] for i in last)
    U = p_end - P[i_star]
    minimum = i_star < N - L + 1 and U > PROMINENCE_W
    j = next((j for j in range(i_star + 1, N) if P[j] < P[j - 1] and P[j] < P[j + 1]
              and max(P[k] for k in range(i_star, j + 1)) - P[j] >= PROMINENCE_W), None)
    # the fields: the places from the first needed call's mesh, every later call's mesh the same by fingerprint
    needed = {i: run["calls"][i - 1] for i in range(i_s, N + 1)}
    points, faces, values = field_of(needed[i_s])
    found, about = places(points, faces)
    T_place, M, Q = {}, {}, {}
    for i, call in needed.items():
        if call["fingerprint"] != needed[i_s]["fingerprint"]:
            raise Refused(f"{run['id']}: the call {call['folder']} is on another mesh ({call['fingerprint']} against "
                          f"{needed[i_s]['fingerprint']})")
        if i != i_s:
            _points, _faces, values = field_of(call)
        T_place[i] = [math.fsum(values[n] for n in patch) / len(patch) for _name, _mid, patch in found]
        M[i] = fmean(T_place[i])
        Q[i] = max(T_place[i])
    i5 = max(window, key=lambda i: (M[i], -i))                  # the first if tied (E-4)
    e5 = M[i5] - M[i_s]
    r = [a - b for a, b in zip(T_place[i5], T_place[i_s])]
    own = []                                                    # form (A): each place's own-maximum excursion
    for p in range(len(found)):
        best = max(window, key=lambda i: (T_place[i][p] - T_place[i_s][p], -i))
        own.append((T_place[best][p] - T_place[i_s][p], best))
    t0 = float(run["entry"]["t0"])
    return {"coupled": s[0]["coupled"] is not None,
            "i_s": i_s, "N": N, "L": L, "dt": dt, "P": P, "d2a": d2a, "d2b": d2b, "balanced": balanced,
            "i_star": i_star, "P_star": P[i_star], "P_end": p_end, "U": U, "minimum": minimum,
            "end_swing": max(P[i] for i in last) - min(P[i] for i in last),
            "P_0": fmean(P[i] for i in runin_last), "rated": float(run["entry"]["rated_power"]),
            "t_star": i_star * dt - float(run["entry"]["switch"]), "j": j,
            "period": None if j is None else (j - i_star) * dt,
            "i5": i5, "e5": e5, "r": r, "identity": fmean(r) - e5, "u_place": (max(r) - min(r)) / 2.0,
            "own": own, "M_end": M[N] - M[i_s], "Q_exc": max(Q[i] for i in window) - Q[i_s],
            "Q_end": Q[N] - Q[i_s], "V_change": V[N] - V[i_s], "V_t0": V[N] - t0, "M_t0": M[N] - t0,
            "places": found, "about": about, "fields": len(needed)}


def word(d, u):
    return "WITHIN" if abs(d) <= 2.0 * u else ("ABOVE" if d > 2.0 * u else "BELOW")


def read(given, side_dir, smoke_windows=None):
    """The result text, as lines. `given` maps run id -> folder. Raises Refused before any row."""
    smoke = smoke_windows is not None
    if smoke:
        if sorted(given) not in ([SMOKE], [A2_SMOKE]):
            raise Refused(f"--smoke-windows reads the smoke alone ({SMOKE}, or a2's {A2_SMOKE}); given {sorted(given)}")
        try:
            windows = int(smoke_windows)
        except (TypeError, ValueError):
            raise Refused(f"--smoke-windows takes a whole number of steps; given {smoke_windows!r}") from None
        if windows < 1:                     # Q-1 (GATE_M3_PIECE7B_Q1_RULING)
            raise Refused(f"--smoke-windows takes at least one step; given {windows}")
        a2 = sorted(given) == [A2_SMOKE]
        roles = {role: sorted(given)[0] for role in (RUNS_A2 if a2 else RUNS)}
    else:
        for rehearsal in (SMOKE, A2_SMOKE):
            if rehearsal in given:
                raise Refused(f"{rehearsal} is the rehearsal, not a run of record: it is read only with "
                              f"--smoke-windows")
        a2 = sorted(given) == sorted(RUNS_A2)
        if not a2 and sorted(given) != sorted(RUNS):
            raise Refused(f"the four runs of record are {', '.join(RUNS)}, each once; given {sorted(given)}"
                          + (f" (a2's five are {', '.join(RUNS_A2)})" if A2 in given else ""))
        windows = None
        roles = {role: role for role in (RUNS_A2 if a2 else RUNS)}
    order = RUNS_A2 if a2 else RUNS
    central = A2 if a2 else "SC2"
    sides = [role for role in order if role != central]
    side_dir = Path(side_dir)
    if side_dir.exists():
        raise Refused(f"the side folder {side_dir} is already there: a new one is named for each reading")
    loaded = {run_id: load_run(run_id, folder) for run_id, folder in given.items()}
    side_dir.mkdir(parents=True)
    out = []
    say = (lambda line: out.append("SMOKE: NOT A RESULT | " + line)) if smoke else out.append
    closures = {run_id: closure(run, side_dir) for run_id, run in loaded.items()}
    formed = {}
    for run_id, run in loaded.items():
        L = windows if smoke else round(WINDOW_SECONDS / run["dt"])
        if not smoke and abs(L * run["dt"] - WINDOW_SECONDS) > 1e-9:
            raise Refused(f"{run_id}: {WINDOW_SECONDS} s is not a whole number of steps of {run['dt']} s")
        formed[run_id] = form_run(run, L)
    row = {role: formed[roles[role]] for role in order}
    c = row[central]
    base = row["SC2"]                       # uS's other run: SC-2's own SC2 (a2's MUST-1); the central when not a2
    if a2 and not smoke:
        printed = {"U": repr(base["U"]), "uS2": repr(abs(row["SC2_SR"]["U"] - base["U"])), "e5": repr(base["e5"]),
                   "uS5": repr(abs(row["SC2_SR"]["e5"] - base["e5"]))}
        moved = {key: (printed[key], SC2_PRINTED[key]) for key in SC2_PRINTED if printed[key] != SC2_PRINTED[key]}
        if moved:
            raise Refused(f"a2: SC-2's terms read now differ from the SC-2 result's printed ones ({SC2_RESULT}, sha256 "
                          f"{SC2_RESULT_SHA}): {moved} (now, printed)")

    if a2:
        say("== SC-2, the reader of its own (piece 7), a2: "
            + ("THE a2 SMOKE, its one record standing for all five runs" if smoke else
               f"the five runs, SC-2's four and {A2}, the central {A2}"))
    else:
        say("== SC-2, the reader of its own (piece 7): "
            + ("THE SMOKE, its one record standing for all four runs" if smoke else "the four runs of record"))
    for run_id, run in loaded.items():
        d, f, cl = run["driven"], formed[run_id], closures[run_id]
        say(f"-- {run_id}: {run['folder']}; driver.json {run['driver_sha']}; the entry {run['entry']}")
        say(f"   t0 {d['t0']} K; reactivity_external {d['reactivity_external']}; connection {d['connection']} "
            f"(sha256 {sha256(d['connection'])}); block {d['block']} (sha256 {sha256(d['block'])}); kinetics "
            f"{d['kinetics']} (sha256 {sha256(d['kinetics'])})")
        say(f"   worker {d.get('worker')}; sittings {len(d['sittings'])}; segments {len(d['segments'])}; calls "
            f"{len(run['calls'])}; samples {len(run['samples'])}; dt {run['dt']} s; N {f['N']}; i_s {f['i_s']}; "
            f"windows of {f['L']} steps; inputs composed again equal to the run's: {run['inputs']}")
        say(f"   sink_in_force (each call's provenance): before for the {f['i_s']} calls from t0 0 to "
            f"{run['calls'][f['i_s'] - 1]['t0']:g} s, after for the {f['N'] - f['i_s']} calls from t0 "
            f"{run['calls'][f['i_s']]['t0']:g} s: the switch at step {f['i_s']}, as the entry states")
        say(f"   the places: {len(f['places'])} on the mesh {run['calls'][f['i_s'] - 1]['fingerprint']}; pipe "
            f"azimuths {[round(a, 4) for a in f['about']['pipe angles']]} deg; z {f['about']['z']} m; "
            f"{f['about']['outer nodes']} outer nodes; patch sizes {[len(p) for _n, _m, p in f['places']]}; "
            f"{f['fields']} field files read")
        say(f"   G-1 closure: {cl['n']} samples; the largest |recorded - recomputed| {cl['worst'][0]!r} pcm at t = "
            f"{cl['worst'][1]} s, within {CLOSURE_PCM} pcm; the t = 0 sample: terms {cl['first']['pcm']} pcm, sum "
            f"{cl['first']['sum_pcm']!r} against {cl['first']['recorded_pcm']!r}; side file {cl['side']}")
        if run["capacity"] is not None:
            cap = run["capacity"]
            say(f"   a2: at each of the {cap['n']} calls the stated capacity {cap['first'].get('stated_J_per_K')!r} "
                f"J/K and the coupled {cap['first'].get('coupled_J_per_K')!r} J/K by {cap['first'].get('weight')!r}, "
                f"the entry's; the lumped capacity against the stated, the largest |relative| {cap['worst'][0]!r} "
                f"(the call at t0 {cap['worst'][1]} s), within {CAPACITY_AGREEMENT}; the first call's c_p "
                f"{cap['first'].get('specific_heat_J_per_kg_K')!r} J/kg/K over {cap['first'].get('mass_kg')!r} kg")
    say(f"   SAID: {SAID['closure']}")
    say(f"   SAID: {SAID['places']}")
    if a2:
        say(f"   SAID: {SAID['a2 capacity']}")

    say("== D-2 (sec. 3; E-6), each run")
    for role in order:
        f = row[role]
        stored_name = "energy_stored + energy_stored_coupled" if f["coupled"] else "energy_stored"
        say(f"   {role}: D-2a mean {stored_name} over steps {f['i_s'] - f['L'] + 1}-{f['i_s']} = {f['d2a']!r} W "
            f"(within +/- {D2_STORED_W} W: {abs(f['d2a']) <= D2_STORED_W}); D-2b mean P {f['i_s'] - f['L'] + 1}-"
            f"{f['i_s']} less {f['i_s'] - 2 * f['L'] + 1}-{f['i_s'] - f['L']} = {f['d2b']!r} W (within "
            f"{D2_POWER_W} W: {abs(f['d2b']) <= D2_POWER_W}): {'BALANCED' if f['balanced'] else 'NOT BALANCED'}")
    say(f"   SAID: {SAID['D-2']}")
    if a2:
        say(f"   SAID: {SAID['a2 D-2']}")
    central_ok = c["balanced"]
    if not central_ok:
        say(f"   the central run {central}: NOT A RUN OF RECORD - every row below is reported and nothing is judged")
    unbalanced = [role for role in sides if not row[role]["balanced"]]

    say("== ROW 0, a minimum exists (E-2, E-3), each run")
    for role in order:
        f = row[role]
        say(f"   {role}: i* {f['i_star']} (t {f['i_star'] * f['dt']:g} s), P(i*) {f['P_star']!r} W; P_end (mean P "
            f"over {f['N'] - f['L'] + 1}-{f['N']}) {f['P_end']!r} W; U {f['U']!r} W; i* before the last {f['L']} "
            f"steps: {f['i_star'] < f['N'] - f['L'] + 1}; U > {PROMINENCE_W} W: {f['U'] > PROMINENCE_W}: "
            f"{'MINIMUM' if f['minimum'] else 'NO MINIMUM'}")
    say(f"   SAID: {SAID['row 0']}")

    say("== ROW 1, the run-in's end power (D-1)")
    say(f"   P_0 = mean P over {c['i_s'] - c['L'] + 1}-{c['i_s']} = {c['P_0']!r} W; P_0 - {c['rated']} W = "
        f"{c['P_0'] - c['rated']!r} W: REPORTED")
    say(f"   SAID: {SAID['row 1']}")

    uF2 = abs(row["SC2_FP"]["U"] - row["SC2_FM"]["U"]) / 2.0
    uS2 = abs(row["SC2_SR"]["U"] - base["U"])
    u2 = math.sqrt(uF2 ** 2 + uS2 ** 2 + U2_ROUNDING[0] ** 2 + U2_ROUNDING[1] ** 2)
    d2 = c["U"] - TEXT_UNDERSHOOT_W
    no_min_sides = [role for role in sides if not row[role]["minimum"]]
    if smoke:
        out2 = "NOT JUDGED (the smoke)"
    elif not central_ok:
        out2 = "NOT A RUN OF RECORD"
    elif not c["minimum"]:
        out2 = "NO MINIMUM"
    elif unbalanced or no_min_sides:
        out2 = "NOT JUDGED (" + "; ".join([f"{r} not balanced" for r in unbalanced]
                                          + [f"{r} shows no minimum" for r in no_min_sides]) + ")"
    else:
        out2 = word(d2, u2)
    say("== ROW 2, the undershoot (sec. 4; E-1, E-3, E-6), form (i)")
    no_test = out2 == "NO MINIMUM"          # the central run's own finding: no test is made (G-4, W-2)
    tag = ": REPORTED, NO TEST MADE" if no_test else ""
    if no_test:
        say(f"   {out2}: {SAID['no minimum, central']}")
    say(f"   U = P_end - P(i*) = {c['U']!r} W; d2 = U - {TEXT_UNDERSHOOT_W} W = {d2!r} W{tag}")
    say(f"   u2 = sqrt(uF2^2 + uS2^2 + {U2_ROUNDING[0]!r}^2 + {U2_ROUNDING[1]!r}^2) = {u2!r} W; uF2 = |U_FP - U_FM| / 2 "
        f"= |{row['SC2_FP']['U']!r} - {row['SC2_FM']['U']!r}| / 2 = {uF2!r} W; uS2 = |U_SR - "
        f"{'U_SC2' if a2 else 'U'}| = |{row['SC2_SR']['U']!r} - {base['U']!r}| = {uS2!r} W{tag}")
    if not no_test:
        say(f"   THE TEST'S POWER: WITHIN is U in [{TEXT_UNDERSHOOT_W - 2 * u2!r}, {TEXT_UNDERSHOOT_W + 2 * u2!r}] W; "
            f"2 u2 / {TEXT_UNDERSHOOT_W} = {2 * u2 / TEXT_UNDERSHOOT_W!r}")
    say(f"   REPORTED beside: P(i*) {c['P_star']!r} W, P(i*) - {TEXT_MINIMUM_W} W = {c['P_star'] - TEXT_MINIMUM_W!r} W; "
        f"every run's U, P(i*), P_end: " + "; ".join(f"{r} {row[r]['U']!r}, {row[r]['P_star']!r}, {row[r]['P_end']!r}"
                                                     for r in order))
    if no_test:                             # G-4: every side run's D-2 and row 0 beside row 2
        for role in sides:
            f = row[role]
            say(f"   beside row 2, {role}: D-2a {f['d2a']!r} W, D-2b {f['d2b']!r} W: "
                f"{'BALANCED' if f['balanced'] else 'NOT BALANCED'}; row 0: i* {f['i_star']}, U {f['U']!r} W: "
                f"{'MINIMUM' if f['minimum'] else 'NO MINIMUM'}")
        for role in unbalanced:
            say(f"   SAID: {SAID['no minimum, side not balanced'].format(run=role)}")
    g2 = None
    if a2:
        g2 = (None if base["U"] == TEXT_UNDERSHOOT_W
              else (base["U"] - c["U"]) / (base["U"] - TEXT_UNDERSHOOT_W))
        say(f"   G2 = (U_SC2 - U) / (U_SC2 - {TEXT_UNDERSHOOT_W}) = ({base['U']!r} - {c['U']!r}) / ({base['U']!r} - "
            f"{TEXT_UNDERSHOOT_W}) = {g2!r}: REPORTED beside, not a judgment"
            + ("; the uS check against the SC-2 result NOT MADE (the smoke)" if smoke else
               f"; uS2 and SC-2's U equal to the SC-2 result's printed {SC2_PRINTED['uS2']} W and "
               f"{SC2_PRINTED['U']} W"))
    say(f"   ROW 2: {out2}")
    if no_min_sides and c["minimum"] and not smoke:
        say(f"   SAID: {SAID['no minimum, side']}")
    say(f"   SAID: {SAID['row 2']}")
    say(f"   SAID: {SAID['u']}")
    if a2:
        say(f"   SAID: {SAID['a2 u']}")
        say(f"   SAID: {SAID['a2 G']}")
    say(f"   SAID: {SAID['not in u']}")

    say("== ROW 3, the minimum's time")
    if c["minimum"] or smoke:
        say(f"   t(i*) - {ENTRIES[roles[central]]['switch']} s = {c['t_star']!r} s: REPORTED")
    else:
        say("   NOT FORMED (row 0: NO MINIMUM)")
    say(f"   SAID: {SAID['row 3']}")

    say("== ROW 4, the power at the window's end (E-1)")
    say(f"   P_end {c['P_end']!r} W; max P - min P over {c['N'] - c['L'] + 1}-{c['N']} = {c['end_swing']!r} W; "
        f"beside the after-sink's 1330 W and the text's {TEXT_END_KW} kW: REPORTED, CIRCULAR")
    say(f"   SAID: {SAID['row 4']}")

    uF5 = abs(row["SC2_FP"]["e5"] - row["SC2_FM"]["e5"]) / 2.0
    uS5 = abs(row["SC2_SR"]["e5"] - base["e5"])
    u5 = math.sqrt(uF5 ** 2 + uS5 ** 2 + c["u_place"] ** 2 + U5_ROUNDING ** 2)
    d5 = c["e5"] - TEXT_EXCURSION_C
    if smoke:
        out5 = "NOT JUDGED (the smoke)"
    elif not central_ok:
        out5 = "NOT A RUN OF RECORD"
    elif unbalanced:
        out5 = "NOT JUDGED (" + "; ".join(f"{r} not balanced" for r in unbalanced) + ")"
    else:
        out5 = word(d5, u5)
    say("== ROW 5a, the average TC's excursion (sec. 4, 5; form (C); E-4, E-6), form (i)")
    say(f"   i5 {c['i5']} (t {c['i5'] * c['dt']:g} s); e5 = M(i5) - M(i_s) = {c['e5']!r} K; d5 = e5 - "
        f"{TEXT_EXCURSION_C} = {d5!r} K")
    say(f"   (C)'s identity: mean r_p - e5 = {c['identity']!r} K (within {IDENTITY_K} K: "
        f"{abs(c['identity']) <= IDENTITY_K}); r_p over the 24 places from {min(c['r'])!r} to {max(c['r'])!r} K; "
        f"u_place = {c['u_place']!r} K")
    say(f"   u5 = sqrt(uF5^2 + uS5^2 + u_place^2 + {U5_ROUNDING!r}^2) = {u5!r} K; uF5 = |e5_FP - e5_FM| / 2 = "
        f"|{row['SC2_FP']['e5']!r} - {row['SC2_FM']['e5']!r}| / 2 = {uF5!r} K; uS5 = |e5_SR - "
        f"{'e5_SC2' if a2 else 'e5'}| = |{row['SC2_SR']['e5']!r} - {base['e5']!r}| = {uS5!r} K")
    say(f"   THE TEST'S POWER: WITHIN is e5 in [{TEXT_EXCURSION_C - 2 * u5!r}, {TEXT_EXCURSION_C + 2 * u5!r}] K")
    own = c["own"]
    low, high = min(own), max(own)
    say(f"   REPORTED beside, not in u (form (A)): the places' own-maximum excursions from {low[0]!r} K (step "
        f"{low[1]}) to {high[0]!r} K (step {high[1]}); their times from {min(o[1] for o in own)} to "
        f"{max(o[1] for o in own)}")
    g5 = None
    if a2:
        g5 = (None if base["e5"] == TEXT_EXCURSION_C
              else (base["e5"] - c["e5"]) / (base["e5"] - TEXT_EXCURSION_C))
        say(f"   G5 = (e5_SC2 - e5) / (e5_SC2 - {TEXT_EXCURSION_C}) = ({base['e5']!r} - {c['e5']!r}) / "
            f"({base['e5']!r} - {TEXT_EXCURSION_C}) = {g5!r}: REPORTED beside, not a judgment"
            + ("; the uS check against the SC-2 result NOT MADE (the smoke)" if smoke else
               f"; uS5 and SC-2's e5 equal to the SC-2 result's printed {SC2_PRINTED['uS5']} K and "
               f"{SC2_PRINTED['e5']} K"))
    say(f"   ROW 5a: {out5}")
    say(f"   SAID: {SAID['row 5a']}")
    say(f"   SAID: {SAID['not in u']}")

    say("== ROW 5b, the average TC's end value")
    say(f"   M(i_e) - M(i_s) = {c['M_end']!r} K: REPORTED")
    say(f"   SAID: {SAID['row 5b']}")
    say("== ROW 6, the peak TC place's rise")
    say(f"   excursion max Q - Q(i_s) = {c['Q_exc']!r} K; end Q(i_e) - Q(i_s) = {c['Q_end']!r} K; beside "
        f"{TEXT_PEAK_C} C: REPORTED")
    say(f"   SAID: {SAID['row 6']}")
    say("== ROW 7, the period")
    say("   " + ("NOT FORMED: no next minimum after i*" if c["period"] is None else
                 f"j {c['j']}; t(j) - t(i*) = {c['period']!r} s: REPORTED"))
    say(f"   SAID: {SAID['row 7']}")
    say("== ROW 8, the thermostat")
    say(f"   V(i_e) - V(i_s) = {c['V_change']!r} K; V(i_e) - t0 = {c['V_t0']!r} K: REPORTED, CIRCULAR")
    say(f"   SAID: {SAID['row 8']}")
    say("== ROW 9, 820 C at T 28.0")
    say(f"   M(i_e) - t0 = {c['M_t0']!r} K: REPORTED")
    say(f"   SAID: {SAID['row 9']}")
    say(f"== THE OUTCOMES: row 2 {out2}; row 5a {out5}" + (f"; beside them G2 {g2!r}, G5 {g5!r}" if a2 else ""))
    return out, {"row 2": out2, "row 5a": out5, "formed": row, "u2": u2, "u5": u5, "d2": d2, "d5": d5,
                 "closures": closures, "G2": g2, "G5": g5}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    side_dir, smoke_windows, given = None, None, {}
    while argv:
        item = argv.pop(0)
        if item == "--side-dir" and argv:
            side_dir = argv.pop(0)
        elif item == "--smoke-windows" and argv:
            smoke_windows = argv.pop(0)
        elif "=" in item and not item.startswith("-"):
            run_id, folder = item.split("=", 1)
            if run_id in given:
                print(f"REFUSED: {run_id} is given twice")
                return 2
            given[run_id] = folder
        else:
            print(f"REFUSED: {item!r} is not --side-dir <folder>, --smoke-windows <n> or RUN=<folder>")
            return 2
    if side_dir is None:
        print("REFUSED: --side-dir <new folder> names where the reactivity's terms are written")
        return 2
    try:
        lines, _outcome = read(given, side_dir, smoke_windows)
    except Refused as refusal:
        print(f"REFUSED: {refusal}")
        return 2
    for line in lines:
        print(line, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
