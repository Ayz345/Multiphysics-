"""
Stage 8, M3-7 (stage8_measurements/m3/m3_7/M3_7_STATEMENT.md): ONE run of KRUSTY's 15-cent free run - the run of
record R01, or one of its bounds R02-R17, each R01 but the one thing VARIANTS names - through the real doors:
Study.load of the shipped examples/engines/krusty_free_run_study.json, compile_study, run_study, g4runfile.save. Every
input a variant changes is written into the run's own folder (inputs/) and its sha256 printed; the shipped files are
read, never written. After the run the live model's kinetics constants are printed with every digit (the statement's
J6, Gate's F1) and the saved run's two files hashed. The judged lines are the reader's (tests/read_krusty_free_run.py).

    .venv-engines/Scripts/python.exe -u tests/run_krusty_free_run.py R01 <run folder> <kinetics table>
    .venv-engines/Scripts/python.exe -u tests/run_krusty_free_run.py LIVE <run folder> <kinetics table>
        stage 9's run of record (M1-4): R01 with OpenMC's heating shape live every 12 steps and the k checks at the
        seven named times (m1/m1_4/M1_4_STATEMENT_DRAFT.md section 1); its record's live lines are the reader's;
        run in segments of SEGMENT_SECONDS (M1-4b), each resumed from the last one's restart record
    .venv-engines/Scripts/python.exe -u tests/run_krusty_free_run.py LIVE <run folder> <kinetics table> --resume
        continues a segmented run whose process ended, from its last whole segment, in a new process; REFUSED while a
        process inside WSL still works on the run's work (W2's R1)
    .venv-engines/Scripts/python.exe -u tests/run_krusty_free_run.py LIVE <run folder> [<kinetics table>] --end-sitting
        ends the WSL side of a sitting whose Windows tree was ended (W2's R2): what a host runs after its taskkill
    .venv-engines/Scripts/python.exe -u tests/run_krusty_free_run.py SMOKE <run folder>
        the smoke: a scratch input that is no run's case - mesh 0.01 m, 60 s, a uniform shape made on that mesh, and
        a scratch kinetics table whose numbers differ from PointKinetics' typed six in every entry (Gate's F2)
    .venv-engines/Scripts/python.exe -B -u tests/run_krusty_free_run.py SC2 <run folder> <kinetics table> [--resume]
        stage 9 M3's SC-2, KRUSTY's heat-pipe test (SC2_FP / SC2_FM: the block's slopes at +/- sigma; SC2_SR: the
        surroundings at 293.15 K; SC2_SMOKE: its rehearsal, mesh 0.01 m, uniform shape, 60 s, the switch at 30 s), in
        segments as LIVE is
"""
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4catalog  # noqa: E402
import g4compile  # noqa: E402
import g4domain  # noqa: E402
import g4engine  # noqa: E402
import g4native  # noqa: E402
import g4runfile  # noqa: E402
import g4study  # noqa: E402
import g4studytypes  # noqa: E402

STUDY = "examples/engines/krusty_free_run_study.json"
CONNECTION = "examples/engines/krusty/meshfem_free_run.json"
FEEDBACK = "examples/engines/krusty/reactivity_feedback_free_run.json"
BETA_PAPER, CENTS = 0.0065, 0.157                 # M3-0 D: the experimenters' 15.7 cents in their beta (Grove)
# run_arithmetic_m3_7.txt sections 2 and 3: the bound runs' tables, [K, J/kg/K] and [K, W/m/K]
C_LOW = [[288.15, 134.248075], [293.15, 134.4348], [323.15, 135.5625], [373.15, 141.0], [473.15, 144.0],
         [573.15, 149.0], [673.15, 155.0], [773.15, 165.0], [873.15, 168.0], [973.15, 172.0], [1073.15, 181.0],
         [1173.15, 200.0], [1273.15, 207.0]]
C_HIGH = [[288.15, 141.29688], [293.15, 141.62912], [323.15, 143.657], [373.15, 143.0], [473.15, 150.0],
          [573.15, 159.0], [673.15, 167.0], [773.15, 173.0], [873.15, 182.0], [973.15, 190.0], [1073.15, 197.0],
          [1173.15, 202.0], [1273.15, 209.0]]
K_LOW = [[288.15, 9.775], [293.15, 9.9], [373.15, 11.9], [473.15, 14.7], [573.15, 17.6], [673.15, 21.4],
         [773.15, 25.1], [873.15, 28.8], [973.15, 33.3], [1073.15, 37.3]]
K_HIGH = [[288.15, 12.5875], [293.15, 12.7], [373.15, 14.5], [473.15, 19.5], [573.15, 23.0], [673.15, 26.0],
          [773.15, 30.1], [873.15, 35.0], [973.15, 37.5], [1073.15, 37.7]]
VARIANTS = {
    "R01": {},
    "R02": {"insertion": "ours"},
    "R03": {"rated_power": 0.1}, "R04": {"rated_power": 10.0},
    "R05": {"t0": 288.25}, "R06": {"t0": 298.25},
    "R07": {"watts": 0.0}, "R08": {"watts": 60.0},
    "R09": {"specific_heat": C_LOW}, "R10": {"specific_heat": C_HIGH},
    "R11": {"dt": 2.5}, "R12": {"expand_every": 1},
    "R13": {"shape": "uniform"},
    "R14": {"conductivity": K_LOW}, "R15": {"conductivity": K_HIGH},
    "R16": {"expansion": 11.7e-6}, "R17": {"expansion": 13.05e-6},
    "SMOKE": {"mesh_size": 0.01, "t_end": 60.0, "shape": "uniform"},
}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def said(line):
    """One line of the run's record, printed whole on whatever stream the driver has (stage 9, M1-1d). A stop's cause
    is often the OS's own words: M1-1a's worker said "Sistem belirtilen dosyayı bulamıyor", a cp1252 file
    raised on it, and the cause was lost. A stream that cannot write a line is made UTF-8 from that line on, and the
    record says so; no character of the line is replaced. A stream set in that cannot be made so (no reconfigure, as
    a wrapper may have none) has the line's UTF-8 written to its buffer, or, with no buffer either, the line with each
    character it cannot write escaped - said, so the cause still reaches the record (Gate's addition)."""
    out = sys.stdout
    try:
        print(line, file=out, flush=True)
        return
    except UnicodeEncodeError:
        pass
    was = getattr(out, "encoding", None) or "ascii"
    if hasattr(out, "reconfigure"):
        out.reconfigure(encoding="utf-8")
        print(f"   (the record is UTF-8 from here: {was} cannot write the next line)", file=out, flush=True)
        print(line, file=out, flush=True)
    elif getattr(out, "buffer", None) is not None:
        out.flush()
        out.buffer.write(f"   (the next line is written as UTF-8: {was} cannot write it)\n{line}\n".encode("utf-8"))
        out.buffer.flush()
    else:
        print(f"   (the next line is escaped: {was} cannot write it, each such character as \\uXXXX)", file=out,
              flush=True)
        print(line.encode(was, "backslashreplace").decode(was), file=out, flush=True)


def uniform_shape(geometry, size, folder):
    """A uniform shape by measure on the cut fuel at `size`, meshed as the worker meshes it (the one_clock smoke's
    method, check_one_clock_cut_fuel.scratch_shape), with the mesh's fingerprint."""
    import g4placement
    import g4volmesh
    volumes = {v["name"]: v for v in g4placement.volumes(geometry)}
    body = g4volmesh.meshed_alone(volumes["Fuel"], list(volumes.values()), geometry.get("interfaces"))
    body.mesh(size=size, min_quality=0.05)
    mesh = body.to_mesh()
    fingerprint = mesh.fingerprint()
    stamp = [int(fingerprint[i:i + 8], 16) for i in range(0, 24, 8)]
    path = folder / "uniform_shape.json"
    path.write_text(json.dumps({"fractions": g4native.normalised_shape(mesh.point_measures()), "fingerprint": stamp,
                                "said": f"uniform by measure on the cut fuel at {size} m (M3-7)"}), encoding="utf-8")
    return path, fingerprint


def scratch_kinetics(folder):
    """The smoke's table: PointKinetics' typed six scaled to S2's sum 0.006835, each lambda x 1.01, Lambda 5.0e-6 -
    every entry differs from the typed fallback, so J6 tells handed from typed by value (Gate's F2)."""
    typed_beta, typed_lambda = g4domain.PointKinetics.BETA, g4domain.PointKinetics.LAMBDA
    scale = 0.006835 / math.fsum(typed_beta)
    beta = [b * scale for b in typed_beta]
    lam = [v * 1.01 for v in typed_lambda]
    assert all(a != b for a, b in zip(beta, typed_beta)) and all(a != b for a, b in zip(lam, typed_lambda))
    path = folder / "scratch_kinetics_groups.json"
    # the use names no body, so it is asked for global values (quantity, None): plain numbers, not keyed by body
    path.write_text(json.dumps({"values": {"k_eff": 1.0, "beta_eff": math.fsum(beta), "generation_time": 5.0e-6},
                                "coefficients": {"beta_groups": beta, "lambda_groups": lam, "generation_time": 5.0e-6},
                                "said": "SCRATCH (the smoke): the typed six scaled, lambda x 1.01, Lambda 5e-6"},
                               indent=1), encoding="utf-8")
    return path


# The run of record's live case (stage 9, M1-4; m1/m1_4/M1_4_STATEMENT_DRAFT.md section 1, Gate's ruling of 15:10):
# R01 with OpenMC's heating shape live every 12 steps and the k checks at the seven named times. Only "live" adds them.
OPENMC_CONNECTION = "examples/engines/krusty.json"
LIVE_MAP = "conservative:linear-cell-interpolation"
LIVE_RULE = {"Fuel": {"held": "z-", "carries": ["UpperMLI", "UpperReflector", "Plug1", "Plug2", "Plug3"],
                      "stretches": ["RadialMLI"] + [f"HeatPipe{i}" for i in range(8)] + [f"Vapour{i}" for i in range(8)]}}
LIVE_AT = [0.0, 400.0, 460.0, 540.0, 620.0, 900.0, 3300.0]
LIVE_SHAPE = {"every": 12, "particles": 100000, "batches": 200, "inactive": 50, "restart": 5,
              "grid": {"r_bins": 7, "phi_bins": 64, "z_bins": 25}, "coverage": 0.999}
LIVE_K = {"particles": 100000, "batches": 1828, "inactive": 30, "restart": 20, "seed": 1729,
          "entropy_mesh": {"lower_left": [-5.7, -5.7, -12.6], "upper_right": [5.7, 5.7, 12.95],
                           "dimension": [10, 10, 10]}}
# A run of record of its own, never one of R01's bounds: VARIANTS stays M3-7's set (Gate's route (b), 15:24).
# Run in SEGMENTS (M1-4b): a whole number of the shape's every 12 steps at R01's dt, 5 s. No VARIANT names segments,
# so R01 and its bounds keep their one sitting.
SEGMENT_SECONDS = 600.0
RECORD_RUNS = {"LIVE": {"live": True, "segments": SEGMENT_SECONDS}}

# SC-2, KRUSTY's heat-pipe test (stage 9, M3, HP-4 piece 6; plan P4-6; the HP-5 statement draft v2 063ad2ef, sec. 2,
# with errata E-1..E-6; Gate's word GATE_M3_PIECE4_COMMIT_WORD, 7 b-c). Runs of record of their own, never R01's bounds.
# Each is SC2 but the one thing its entry names. Not live: h14's shipped shape; the block is SC-2's own, its zero
# re-referenced to t0; the sink is the stated draw and losses (pieces 2-3), changed once at SC2_SWITCH (piece 4).
SC2_FEEDBACK = "examples/engines/krusty/reactivity_feedback_sc2.json"
SC2_T0 = 1093.15                     # the uniform start, expansion_reference and the block's zero (draft sec. 2.1)
SC2_SWITCH = 7200.0                  # the step: 1440 steps of 5 s of run-in (draft sec. 2.1, 2.5)
SC2_PIPES = [f"HeatPipe{i}" for i in range(8)]                 # HeatPipe i at 45 i deg from +x (draft sec. 2.3)
SC2_CONVERTERS = ("HeatPipe2", "HeatPipe6")                    # 90 and 270 deg: the text's 0 deg on +x (sec. 2.3 (i))
SC2_MLI_FACES = ["outer", "z-", "z+"]
# W per pipe face (draft sec. 2.4): before the step, converters draw 265 and lose 35, simulators draw 240 and lose 50;
# after it, no draw, and they lose 75 and 130; the MLI loses 400 through outer, z-, z+ throughout.
SC2_SINK = {"before": {"draw": (265.0, 240.0), "loss": (35.0, 50.0), "mli": 400.0},
            "after": {"loss": (75.0, 130.0), "mli": 400.0}}       # and "draw": {}, no draw (piece 4)
SC2 = {"sc2": True, "t0": SC2_T0, "rated_power": 2750.0, "reactivity_external": 0.0, "conductivity": 37.5,
       "t_end": 10910.0, "switch": SC2_SWITCH, "segments": SEGMENT_SECONDS}
RECORD_RUNS.update({
    "SC2": SC2,
    "SC2_FP": dict(SC2, slopes=1.0),                # the block's four slopes each at value + sigma
    "SC2_FM": dict(SC2, slopes=-1.0),               # ... each at value - sigma
    "SC2_SR": dict(SC2, surroundings=293.15),       # every loss's surroundings at 293.15 K
    # the rehearsal, not a run of record: mesh 0.01 m, a uniform shape, 60 s, the switch at 30 s, segments of 10 s
    "SC2_SMOKE": dict(SC2, mesh_size=0.01, shape="uniform", t_end=60.0, switch=30.0, segments=10.0),
})
# a2 (stage 9, M3, route A step 3; plan m3/M3_A2_PLAN_v2.md 0158afcf, R-1 and R-2's F-i; GATE_M3_A2_CODE_WORD): SC2 but
# the fuel's capacity stated as the text's 6.0 kJ/C - the worker makes the fuel's one c_p from it at each call, on that
# call's own mesh, in place of the specific heat's table - and 9.0 kJ/C coupled at the fuel's capacity-weighted mean,
# no lag. A table of its own beside RECORD_RUNS, which stays SC-2's set (test_krusty_sc2_run's S1 holds it whole).
SC2_A2_KEYS = {"fuel_capacity_J_per_K": 6000.0, "coupled_capacity": {"J_per_K": 9000.0, "weight": "capacity"}}
A2_RUNS = {
    "SC2_A2": dict(SC2, **SC2_A2_KEYS),
    # its rehearsal, not a run of record: SC2_SMOKE with the piece
    "SC2_A2_SMOKE": dict(RECORD_RUNS["SC2_SMOKE"], **SC2_A2_KEYS),
}
# The fix runs (stage 9, M3, route A step 4; m3/M3_FIX_PLAN.md a490de76; GATE_M3_FIX_S4_CODE_WORD, F-4): the mesh at
# 0.004 m with the heat shape on that mesh, re-made ONCE from stage 8's transport record (transport.json 858c1be4) by
# make_heat_shape.py's "shape" step (GATE_M3_FIX_SHAPE_TOL_RULING ST-2), a file OUTSIDE the tree stated by its sha256;
# compose checks the hash and copies it into the run's inputs. Tables of their own beside A2_RUNS: VARIANTS,
# RECORD_RUNS and A2_RUNS stay whole. S-4b: SC2_A2's change (its driver.json c6a1f4d1) on the 0.004 m mesh, and its
# rehearsal of a few calls; S-4a (M4's T-8): R01's form on the 0.004 m mesh, the same study, so the same shape.
FIX_SHAPE_H4 = {"path": "C:/dev/stage9_measurements/m3/fix/shape/h0.004/heat_shape.json",
                "sha256": "62ce3a3857ca1a41d56fed9a1fc7f5026e2479d15ef15b6c6c3e2e3b045bf4b4"}
FIX_H4_KEYS = {"mesh_size": 0.004, "heat_shape": FIX_SHAPE_H4}
FIX_M3_RUNS = {
    "SC2_A2_H4": dict(A2_RUNS["SC2_A2"], **FIX_H4_KEYS),
    # its rehearsal, not a run of record: 60 s, the switch at 30 s, segments of 30 s (12 calls)
    "SC2_A2_H4_SMOKE": dict(A2_RUNS["SC2_A2"], **FIX_H4_KEYS, t_end=60.0, switch=30.0, segments=30.0),
}
FIX_M4_RUNS = {"R01_H4": dict(VARIANTS["R01"], **FIX_H4_KEYS)}
# M4's T-6 (GATE_M4_T1_T6_WORD; m4/M4_PLAN_v2.md Q-5's T-6 row): R01's form, the 0.005 m mesh and the shipped
# shape (R01's own), with ONE key: the external reactivity at the insertion read from D's period, rho_D_pcm of
# m4/must6/E_TABLE_ADDENDUM_2.json (sha256 302ac1e4729e7f80c48bd5f8b4ba10461c3af58161d7953330c33cd17916a663),
# 89.52353680379478 pcm, times 1e-5, written as a literal by repr. A named variant, not the run of record.
M4_T6_RUNS = {"R01_RHO": dict(VARIANTS["R01"], reactivity_external=0.0008952353680379479)}
# M4's T-5 (GATE_M4_T5_WORD): R01_RHO with ONE key more, the start power at P0_exp, the key R03 / R04 use. P0_exp
# is E_TABLE.json's "P0_exp" (m2/krusty_warm_r2/etable_in/E_TABLE.json l.670, sha256
# 22db24854fa40bd0dce7c489091d41a26ac234c94783079c2ad7065af67823b6), written as a literal by repr;
# E_TABLE.md l.64 prints it rounded (0.00996332 W). The 0.005 m mesh and the shipped shape.
# A named variant, not the run of record.
M4_T5_RUNS = {"R01_RHO_P0": dict(M4_T6_RUNS["R01_RHO"], rated_power=0.009963315190160001)}
# M5's P-3 (GATE_M5_P2_P3_WORD, item 3; m5/M5_PLAN.md Q-6's P-3 row with its errata): the free part of the 30- and
# 60-cent runs, R01's form (the 0.005 m mesh, the shipped shape) at the start power P0_exp, M4_T5_RUNS' literal
# (E_TABLE.json l.670, sha256 22db24854fa40bd0dce7c489091d41a26ac234c94783079c2ad7065af67823b6), and the length
# t_end 1200 s (240 steps of 5 s), the driver's own key for a run's length (SMOKE's). R01_P0 keeps R01's insertion,
# the study's 102.05 pcm (15.7 cents on BETA_PAPER); R155_P0 is R01_P0 at the text's 15.5 cents (paper l.318, l.404)
# on BETA_PAPER, 15.5 / 100 x 0.0065, written as a literal by repr (100.75 pcm). Named variants, not runs of record.
M5_P3_RUNS = {"R01_P0": dict(VARIANTS["R01"], rated_power=0.009963315190160001, t_end=1200.0),
              "R155_P0": dict(VARIANTS["R01"], rated_power=0.009963315190160001, t_end=1200.0,
                              reactivity_external=0.0010075)}
# M5's P-6 code (GATE_M5_P4_RULING_CODE_WORD, R-5 to R-7; m5/p4/M5_P4_PLAN.md with its errata): R155_P0 at 6 h with
# a stated path (form a2, linear in t): 15.5 cents on BETA_PAPER to t_s, a ramp of 480 s (10 to 18 min, paper
# l.405-408) to the text's predicted 60 cents, held to 21600 s. t_s = R155_P0's turnover 690.0 s (its result l.501)
# + (10 - 8.865398) x 60 s (Fig. 12's peak, P-2's result l.25): R-6. Every number a literal by repr from
# m5/p4/p4_literals.py. A named variant, NOT LAUNCHED (it waits on the project owner). R60_PATH_SMOKE is its rehearsal, not a
# run of record: the 0.01 m mesh, a uniform shape, 120 s, the ramp squeezed into 30-90 s.
M5_P6_RUNS = {
    "R60_PATH": dict(M5_P3_RUNS["R155_P0"], t_end=21600.0,
                     reactivity_external_path=[[0.0, 0.0010075], [758.07612, 0.0010075], [1238.07612, 0.0039],
                                               [21600.0, 0.0039]]),
    "R60_PATH_SMOKE": dict(M5_P3_RUNS["R155_P0"], mesh_size=0.01, shape="uniform", t_end=120.0,
                           reactivity_external_path=[[0.0, 0.0010075], [30.0, 0.0010075], [90.0, 0.0039],
                                                     [120.0, 0.0039]]),
}
# M5's P-8 code (GATE_M5_P8_PLAN_RULING; m5/p8/M5_P8_PLAN.md with its errata): R60_PATH and its smoke with the loss
# stated by its LAW, G(T) = A (T^4 - Ta^4) + B (T - Ta), Ta the run's t0, on the shipped loss faces. A and B are
# CALIBRATION (R-16): solved from the text's two states, ~30 W at ~200 C and the 60-cent run's own ~100 W at ~400 C,
# read as the loss faces' temperatures (Q-1); literals by repr from m5/p8/p8_ab_out.txt l.31. NOT LAUNCHED.
M5_P8_LAW = {"A": 3.402384211083989e-10, "B": 0.08595892088885802}
M5_P8_RUNS = {
    "R60_LAW": dict(M5_P6_RUNS["R60_PATH"], loss_law=M5_P8_LAW),
    "R60_LAW_SMOKE": dict(M5_P6_RUNS["R60_PATH_SMOKE"], loss_law=M5_P8_LAW),
}
# M5's P-9 code (GATE_M5_P9_CODE_WORD; m5/p9/M5_P9_CODE_PLAN.md): R60_PATH and its smoke with the shipped connection
# meshfem_free_run_alpha_table.json - the fuel's expansion a TABLE of mean coefficients from RT = 20 C (INL/EXT-10-19373
# Table 2's Average column, U-10Mo; R-22 to R-26), the old connection otherwise unchanged. RT's 20 C and the first
# row's 11.7 at 293.15 K are choices (the report says "RT" only). NOT LAUNCHED (the order is the project owner's).
M5_P9_CONNECTION = "examples/engines/krusty/meshfem_free_run_alpha_table.json"
M5_P9_RUNS = {
    "R60_ALPHA": dict(M5_P6_RUNS["R60_PATH"], connection_file=M5_P9_CONNECTION),
    "R60_ALPHA_SMOKE": dict(M5_P6_RUNS["R60_PATH_SMOKE"], connection_file=M5_P9_CONNECTION),
}
# M5's P-12 code (GATE_M5_P12_TABLE_RULING R-33 to R-35): R60_ALPHA and its smoke with the shipped connection
# meshfem_free_run_u8mo_table.json - the fuel's expansion the U8Mo integral (mean) coefficients of D. I. Poston,
# LA-UR-16-28377 p.196 ("MRPLOW CTEs (1x)", 300-1200 K by 50; x 1e-6 /K by p.77's axis), ZERO 293.15 K and a
# first row [293.15, 1.15e-05] holding the 300-K value (choices). The alloy chosen, not the balance (R-32, R-33).
M5_P12_CONNECTION = "examples/engines/krusty/meshfem_free_run_u8mo_table.json"
M5_P12_RUNS = {
    "R60_U8MO": dict(M5_P9_RUNS["R60_ALPHA"], connection_file=M5_P12_CONNECTION),
    "R60_U8MO_SMOKE": dict(M5_P9_RUNS["R60_ALPHA_SMOKE"], connection_file=M5_P12_CONNECTION),
}
# M5's P-13 code (GATE_M5_P13_WORD R-61; the project owner's answer, 28 Nov: the run with loss law b and the U8Mo
# expansion together): R60_U8MO and its smoke with P-8's loss law (M5_P8_LAW) - P-12's shipped connection
# meshfem_free_run_u8mo_table.json (P-12's own words above) and P-8's law on its loss faces (P-8's own words above).
# A and B are P-8's CALIBRATION (R-16), made on loss law b's two text states, NOT re-made with the U8Mo table:
# said, not sized. NOT LAUNCHED.
M5_P13_RUNS = {
    "R60_LAW_U8MO": dict(M5_P12_RUNS["R60_U8MO"], loss_law=M5_P8_LAW),
    "R60_LAW_U8MO_SMOKE": dict(M5_P12_RUNS["R60_U8MO_SMOKE"], loss_law=M5_P8_LAW),
}
# Stage 9b's bounding run (GATE_S9B_FIG20_RECORD_REFL_WORD R-92, R-93; the Fig. 20 read s9b/fig20/S9B_FIG20_RESULT.md):
# SC2 with ONE change, a stated external reactivity path (M5 P-4's kind, a2) standing for a radial-BeO term at its
# read bound: zero to SC2_SWITCH, then rising linearly at Fig. 20's S-2 rate bound, 11.6883 K per hour, times the
# text's upper 4/30 cents per K, in rho on the text's beta 0.00688 (ref2 l.836), to t_end. A BOUND, not a model of
# the reflector and not a fit; the can's term NOT added (NOT GIVEN). Literals by repr from s9b/refl/refl_literals.py.
# SC2_REFL_SMOKE is SC2_SMOKE with the path by the same rule from its own switch to its t_end. NOT LAUNCHED.
S9B_REFL_RUNS = {
    "SC2_REFL": dict(SC2, reactivity_external_path=[[0.0, 0.0], [7200.0, 0.0], [10910.0, 0.00011049685919999999]]),
    "SC2_REFL_SMOKE": dict(RECORD_RUNS["SC2_SMOKE"],
                           reactivity_external_path=[[0.0, 0.0], [30.0, 0.0], [60.0, 8.935056e-07]]),
}

# Stage 9b's node B (GATE_S9B_SURROGATE_RECORD_WORD R-127; GATE_S9B_R126_ANSWER R-130; GATE_S9B_R128_ERRATUM R-131;
# GATE_S9B_ENTRY_SWITCH_RULING R-132; plan s9b/S9B_PLAN_4.md Q-4 with its errata): SC2 with the converters' mass, a
# lumped node B of 9000 J/K (ref4 l.1261-1262 R) with its own temperature T_B, behind cut:HeatPipe2 and cut:HeatPipe6,
# joined to them by G (T_face - T_B). The converters' draw (SC2_SINK's 2 x 265 W) leaves node B, not the fuel, and
# steps to zero at the switch with the sink's after-set. ONE switch, "loss_at_node_b": on (Form B', R-131), the
# converters' passive losses (SC2_SINK's 2 x 35 W before, 2 x 75 W after, the model's film law with its reference at
# t0, read at T_B) leave node B and not the fuel; off (Form B), they stay on the fuel's faces. G and T_B(0) by the
# before-balance either way, at the stated drop dT: B, G = 530 / dT and T_B(0) = t0 - 530 / G; B', T_B(0) = t0 - dT and
# G = (530 + loss_B(T_B(0))) / dT. The entry: B' at dT 190 C (R-132); the 200-C end is the surrogate's, not run.
# SC2_NODEB_SMOKE is SC2_SMOKE with the same key, its rehearsal. NOT LAUNCHED (R-94: C: free >= 70e9 B first).
SC2_NODE_B_J_PER_K = 9000.0
S9B_NODEB_RUNS = {
    "SC2_NODEB": dict(SC2, node_b={"dT": 190.0, "loss_at_node_b": True}),
    "SC2_NODEB_SMOKE": dict(RECORD_RUNS["SC2_SMOKE"], node_b={"dT": 190.0, "loss_at_node_b": True}),
}

# Stage 9b's Form B'' (GATE_S9B_PLAN5_RULING R-141 to R-144; GATE_S9B_BPP_ENGINE_WORD R-146 to R-148): SC2_NODEB with Ref.
# 4's ~9.0 kJ/C split (R-141: the pipes, the ring clamps and the two converters' hot ends): C_A, the pipes' Haynes 230 at
# L_r 0 (R-147: every number stated; the rings' axial length NOT STATED adds none), coupled at the fuel's temperature in
# SC2_A2's coupled_capacity form WITHOUT its fuel_capacity_J_per_K (SC2's table fuel kept), and node B's J_per_K
# C_B = 9000 - C_A behind the drop; G and T_B(0) by B''s before-balance, as SC2_NODEB's. C_A = 2.369584536134992 kg x
# 595.0 J/kg-C (the maker's sheet at 800 C, s9b/plan5/haynes_read/HAYNES230_C_READ.md) = 1409.9027990003203 J/K and C_B
# 7590.097200999679 J/K, by repr from s9b/plan5/s9b_surrogate_3_out.txt l.91. SC2_NODEBB_SMOKE is SC2_SMOKE with the
# same keys, its rehearsal. NOT LAUNCHED (R-94; Gate's merge word first).
S9B_NODEBB_CA = {"J_per_K": 1409.9027990003203, "weight": "capacity"}
S9B_NODEBB_RUNS = {
    "SC2_NODEBB": dict(SC2, node_b={"dT": 190.0, "loss_at_node_b": True, "J_per_K": 7590.097200999679},
                       coupled_capacity=dict(S9B_NODEBB_CA)),
    "SC2_NODEBB_SMOKE": dict(RECORD_RUNS["SC2_SMOKE"], node_b={"dT": 190.0, "loss_at_node_b": True,
                                                              "J_per_K": 7590.097200999679},
                             coupled_capacity=dict(S9B_NODEBB_CA)),
}

# Stage 9b's G-7 (GATE_S9B_G7_WORD R-239): SC2_NODEBB at the other end of the rings' axial length, L_r 25 cm (the fuel's
# 25 cm; NOT STATED, R-143): C_A, the pipes' and rings' Haynes 230 at L_r 25 (4.869862675597089 kg x 595.0 J/kg-C),
# coupled at the fuel's temperature as SC2_NODEBB's, and node B's J_per_K C_B = 9000 - C_A; G and T_B(0) by B''s
# before-balance, as SC2_NODEBB's. C_A 2897.568291980268 J/K and C_B 6102.4317080197325 J/K by repr from
# s9b/plan5/s9b_surrogate_3_out.txt l.92 (EQUAL s9b_gaps/s9b_surrogate_5_out.txt l.92). t_end 14510.0 s, 10910 s + one
# model hour (R-239). SC2_NODEBB25_SMOKE is SC2_SMOKE with the same split, its rehearsal. NOT LAUNCHED (R-242).
S9B_NODEBB25_CA = {"J_per_K": 2897.568291980268, "weight": "capacity"}
S9B_NODEBB25_RUNS = {
    "SC2_NODEBB25": dict(SC2, node_b={"dT": 190.0, "loss_at_node_b": True, "J_per_K": 6102.4317080197325},
                         coupled_capacity=dict(S9B_NODEBB25_CA), t_end=14510.0),
    "SC2_NODEBB25_SMOKE": dict(RECORD_RUNS["SC2_SMOKE"], node_b={"dT": 190.0, "loss_at_node_b": True,
                                                                "J_per_K": 6102.4317080197325},
                               coupled_capacity=dict(S9B_NODEBB25_CA)),
}

# Stage 9b's k run (GATE_S9B_K_READ_RECORD R-260; GATE_S9B_NODEBB25_RESULT_RECORD R-262): SC2_NODEBB with the fuel's
# conductivity stated as ONE number, 38.5 W/m-K, for every temperature, as SC2 states its 37.5 (R-262 reads R-260's "at
# its 800 C row and above" in that form): IAEA-TECDOC-1923 Table 29's quadratic fit at 820 C, the largest stated value
# of the source's own table, not chosen on X.E (s9b/k_read/S9B_K_READ.md); everything else SC2_NODEBB's (node_b,
# coupled_capacity, t_end 10910.0, segments). SC2_NODEBB_K385_SMOKE is SC2_NODEBB_SMOKE with the same conductivity, its
# rehearsal. NOT LAUNCHED (R-264).
S9B_K385_RUNS = {
    "SC2_NODEBB_K385": dict(S9B_NODEBB_RUNS["SC2_NODEBB"], conductivity=38.5),
    "SC2_NODEBB_K385_SMOKE": dict(S9B_NODEBB_RUNS["SC2_NODEBB_SMOKE"], conductivity=38.5),
}

# Stage 9b's G-6 at L_r 0 (GATE_S9B_G6_G4_ENGINE_WORD R-281): SC2_NODEBB, the model of record (Form B'', L_r 0, k 37.5),
# with ONE change, a later t_end: 21000.0 s, Gate's choice of the length (R-281: the first whole 1000 s past the
# surrogate's time for node B storing under 1 W at L_r 0, 20765 s; GATE_S9B_GAPS_STANDING_ERRATUM E-1), 35 segments of
# 600 s; everything else SC2_NODEBB's. SC2_NODEBB_T21000_SMOKE is SC2_NODEBB_SMOKE with its t_end doubled, 120.0 s (12
# segments of 10 s), a rehearsal of the longer clock, not a run of record. NOT LAUNCHED (R-284).
S9B_G6_RUNS = {
    "SC2_NODEBB_T21000": dict(S9B_NODEBB_RUNS["SC2_NODEBB"], t_end=21000.0),
    "SC2_NODEBB_T21000_SMOKE": dict(S9B_NODEBB_RUNS["SC2_NODEBB_SMOKE"], t_end=120.0),
}

# Stage 9b's G-4 (GATE_S9B_G6_G4_ENGINE_WORD R-283; GATE_S9B_G6_RESULT_RECORD R-331): SC2_NODEBB, the model of record
# (Form B'', L_r 0, k 37.5, t_end 10910.0 s), with ONE change, S-4b's mesh and shape: FIX_H4_KEYS (mesh_size 0.004 m and
# the 0.004 m heat shape stated by its sha256, the file outside the tree that SC2_A2_H4 ran with); everything else
# SC2_NODEBB's. SC2_NODEBB_H4_SMOKE is SC2_A2_H4_SMOKE's form on SC2_NODEBB: the same keys, 60 s, the switch at 30 s,
# segments of 30 s (12 calls), a rehearsal, not a run of record. NOT LAUNCHED (R-284).
S9B_G4_RUNS = {
    "SC2_NODEBB_H4": dict(S9B_NODEBB_RUNS["SC2_NODEBB"], **FIX_H4_KEYS),
    "SC2_NODEBB_H4_SMOKE": dict(S9B_NODEBB_RUNS["SC2_NODEBB"], **FIX_H4_KEYS, t_end=60.0, switch=30.0, segments=30.0),
}

# Stage 9b's P-I (GATE_S9B_PI_PLAN_RULING R-371 to R-375; plan s9b_think/pi/S9B_PI_PLAN.md a0d75aa1): SC2_NODEBB, the
# model of record, with ONE change, the decay heat: from the switch the fuel is heated by f_dep x P + D in place of P
# (the worker's decay_heat; compose adds from_t, the entry's switch). T_op 97092.0 s (GATE_S9B_PF_RULING R-351, (A)).
# R4LO: Ref. 4's four points (ref4 l.175-180), below 60 s a straight line from 0, f_dep 0.94 (1 - 0.06, ref4 l.171-174,
# l.791-797). WW: the tree's curve as a step response (R-354; g4nuc.py l.259-261 at 3a32827), f_dep 1 - F(0) + F(T_op),
# F(0) - F(T_op) = 0.05594317950819124 by repr from s9b_think/pf/s9b_surrogate_6b_out.txt l.203. R4hi gets no entry
# (R-372). The _SMOKEs are SC2_NODEBB_SMOKE with the same key, rehearsals; SC2_NODEBB_DH0_SMOKE the control (form none,
# f_dep 1.0: the heat P by repr at every call). NOT LAUNCHED (R-376).
S9B_PI_T_OP = 97092.0
S9B_PI_R4LO = {"form": "R4lo", "f_dep": 0.94, "T_op": S9B_PI_T_OP,
               "points": [[60.0, 0.03], [300.0, 0.04], [1800.0, 0.05], [86400.0, 0.06]]}
S9B_PI_WW = {"form": "WW", "f_dep": 1.0 - 0.05594317950819124, "T_op": S9B_PI_T_OP, "A": 0.0622, "exponent": -0.2,
             "floor_s": 1.0}
S9B_PI_NONE = {"form": "none", "f_dep": 1.0, "T_op": S9B_PI_T_OP}
S9B_PI_RUNS = {
    "SC2_NODEBB_DH_R4LO": dict(S9B_NODEBB_RUNS["SC2_NODEBB"], decay_heat=S9B_PI_R4LO),
    "SC2_NODEBB_DH_WW": dict(S9B_NODEBB_RUNS["SC2_NODEBB"], decay_heat=S9B_PI_WW),
    "SC2_NODEBB_DH_R4LO_SMOKE": dict(S9B_NODEBB_RUNS["SC2_NODEBB_SMOKE"], decay_heat=S9B_PI_R4LO),
    "SC2_NODEBB_DH_WW_SMOKE": dict(S9B_NODEBB_RUNS["SC2_NODEBB_SMOKE"], decay_heat=S9B_PI_WW),
    "SC2_NODEBB_DH0_SMOKE": dict(S9B_NODEBB_RUNS["SC2_NODEBB_SMOKE"], decay_heat=S9B_PI_NONE),
}
# Stage 9b's L25DH (GATE_S9B_L25DH_PLAN_WORD R-515): the rings' length bracket on the model of record (R-506).
# SC2_NODEBB25's entry (L_r 25: node B's C_B and C_A above) with P-I's R4LO decay heat, and t_end 10910.0 s, the model
# of record's, not SC2_NODEBB25's 14510.0. No new constant. The _SMOKE is SC2_NODEBB25_SMOKE with the same key.
S9B_L25DH_RUNS = {
    "SC2_NODEBB25_DH_R4LO": dict(S9B_NODEBB25_RUNS["SC2_NODEBB25"], decay_heat=S9B_PI_R4LO, t_end=10910.0),
    "SC2_NODEBB25_DH_R4LO_SMOKE": dict(S9B_NODEBB25_RUNS["SC2_NODEBB25_SMOKE"], decay_heat=S9B_PI_R4LO),
}


def sc2_sink(at, surroundings, switch):
    """SC-2's sink as a meshfem connection states it: the draw {face: W}, the losses a LIST, one per pipe face (each
    exact at `at` on its own face's area) and one for the MLI's three faces, and the one change at `switch`."""
    def losses(side):
        converter, simulator = SC2_SINK[side]["loss"]
        return ([{"watts": converter if pipe in SC2_CONVERTERS else simulator, "at": at, "surroundings": surroundings,
                  "faces": [f"cut:{pipe}"]} for pipe in SC2_PIPES]
                + [{"watts": SC2_SINK[side]["mli"], "at": at, "surroundings": surroundings,
                    "faces": list(SC2_MLI_FACES)}])
    converter, simulator = SC2_SINK["before"]["draw"]
    return {"draw": {f"cut:{pipe}": converter if pipe in SC2_CONVERTERS else simulator for pipe in SC2_PIPES},
            "loss": losses("before"),
            "after": {"t": switch, "draw": {}, "loss": losses("after")}}


def sc2_node_b(connection, at, surroundings, stated):
    """Node B's key for SC-2's connection (stage 9b, R-127), `connection` holding sc2_sink's sink, which is moved here:
    the converters' draw off the fuel's faces and onto node B (stepping to zero with the sink's after-set); with
    "loss_at_node_b" (Form B', R-131) their losses too, off the fuel's two loss lists and onto node B as the model's
    film law, watts (T_B - surroundings) / (at - surroundings), `at` the run's t0. G and T_B(0) by the before-balance at
    the stated drop dT: G (t0 - T_B(0)) = the draw + node B's before-loss at T_B(0). Returns the node_b key.
    Form B'' (R-148): an optional "J_per_K", node B's own capacity in place of SC2_NODE_B_J_PER_K; G and T_B(0) do not
    depend on it."""
    if (not isinstance(stated, dict) or set(stated) - {"J_per_K"} != {"dT", "loss_at_node_b"}
            or not isinstance(stated["loss_at_node_b"], bool)):
        raise SystemExit(f"node_b is {{\"dT\": C, \"loss_at_node_b\": true or false[, \"J_per_K\": C_B]}}, not "
                         f"{stated!r}")
    c_b = stated.get("J_per_K", SC2_NODE_B_J_PER_K)
    if isinstance(c_b, bool) or not isinstance(c_b, (int, float)) or not (math.isfinite(c_b) and c_b > 0):
        raise SystemExit(f"node_b's J_per_K is a capacity above zero, not {c_b!r}")
    d_t = float(stated["dT"])
    if not (math.isfinite(d_t) and d_t > 0):
        raise SystemExit(f"node_b's dT is a drop above zero, not {stated['dT']!r}")
    faces = [f"cut:{pipe}" for pipe in SC2_CONVERTERS]
    draw = math.fsum(connection["draw"][face] for face in faces)
    connection["draw"] = {face: watts for face, watts in connection["draw"].items() if face not in faces}
    node = {"J_per_K": float(c_b), "faces": faces, "draw_W": draw, "after": {"draw_W": 0.0}}
    if stated["loss_at_node_b"]:
        def take(losses):
            moved = [loss for loss in losses if loss["faces"] in [[face] for face in faces]]
            if len(moved) != len(faces) or any(loss["at"] != at or loss["surroundings"] != surroundings
                                               for loss in moved):
                raise SystemExit(f"node_b: the converters' losses are not one per face at {at!r} K against "
                                 f"{surroundings!r} K: {moved}")
            return ([loss for loss in losses if loss not in moved],
                    {"watts": math.fsum(loss["watts"] for loss in moved), "at": at, "surroundings": surroundings})
        connection["loss"], node["loss"] = take(connection["loss"])
        connection["after"] = dict(connection["after"])
        connection["after"]["loss"], node["after"]["loss"] = take(connection["after"]["loss"])
        t_b = at - d_t
        g = (draw + node["loss"]["watts"] * (t_b - surroundings) / (at - surroundings)) / d_t
    else:
        g = draw / d_t
        t_b = at - draw / g
    node.update(G_W_per_K=g, T_start_K=t_b)
    return node


def live_connections(inputs, shape_stats=None, k_stats=None):
    """The two live uses' connections, krusty.json with the statement's settings, written into the run's inputs/."""
    shape_stats, k_stats = dict(LIVE_SHAPE, **(shape_stats or {})), dict(LIVE_K, **(k_stats or {}))
    base = json.loads((ROOT / OPENMC_CONNECTION).read_text(encoding="utf-8"))
    shape = json.loads(json.dumps(base))
    shape.update({"follow": LIVE_RULE, "carry_state": True, "restart": {"inactive": shape_stats["restart"]},
                  "where": ["Fuel"], "temperature_method": "interpolation", "particles": shape_stats["particles"],
                  "batches": shape_stats["batches"], "inactive": shape_stats["inactive"]})
    shape["regions"]["Fuel"].update({"tallies": {"heat_source": 2},
                                     "meshes": {"heat_source": {"cylindrical": dict(shape_stats["grid"]),
                                                                "coverage": shape_stats["coverage"]}}})
    k_check = json.loads(json.dumps(base))
    k_check.update({"follow": LIVE_RULE, "carry_state": True, "restart": {"inactive": k_stats["restart"]},
                    "where": ["Fuel"], "temperature_method": "interpolation", "particles": k_stats["particles"],
                    "batches": k_stats["batches"], "inactive": k_stats["inactive"], "seed": k_stats["seed"],
                    "seed_per_call": True, "entropy_mesh": k_stats["entropy_mesh"]})
    paths = {"shape": inputs / "openmc_shape.json", "k_check": inputs / "openmc_k_check.json"}
    for name, connection in (("shape", shape), ("k_check", k_check)):
        paths[name].write_text(json.dumps(connection, indent=1), encoding="utf-8")
    return paths, shape_stats


def compose(run_id, out, kinetics=None, again=False):
    """(study, spec, facts) of one run, every input written into out/inputs and nothing run: R01's composition, as
    main() has always made it, and under "live" (stage 9, M1-4a) the two live OpenMC uses added after the kinetics.
    `again` (a segmented run's --resume, M1-4b) composes over the folders the first sitting made."""
    runs = dict(dict(dict(dict(dict(VARIANTS, **RECORD_RUNS, **A2_RUNS, **FIX_M3_RUNS, **FIX_M4_RUNS, **M4_T6_RUNS),
                               **M4_T5_RUNS), **M5_P3_RUNS), **M5_P6_RUNS), **M5_P8_RUNS, **M5_P9_RUNS,
                               **M5_P12_RUNS,
                               **M5_P13_RUNS, **S9B_REFL_RUNS, **S9B_NODEB_RUNS, **S9B_NODEBB_RUNS, **S9B_NODEBB25_RUNS, **S9B_K385_RUNS, **S9B_G6_RUNS, **S9B_G4_RUNS, **S9B_PI_RUNS, **S9B_L25DH_RUNS)
    if run_id not in runs:
        raise SystemExit(f"no run {run_id}; the runs are {sorted(runs)}")
    change = runs[run_id]
    smoke = run_id == "SMOKE"
    live = bool(change.get("live"))
    inputs, work, saved = out / "inputs", out / "work", out / "saved"
    for folder in (inputs, work):
        folder.mkdir(parents=True, exist_ok=again)
    kinetics = scratch_kinetics(inputs) if smoke else Path(kinetics).resolve()
    said(f"== M3-7 {run_id}: {change or 'the run of record'}; the tree {ROOT}; {time.strftime('%Y-%m-%d %H:%M:%S')}")

    study = g4study.Study.load(str(ROOT / STUDY))
    shipped_file = ROOT / change.get("connection_file", CONNECTION)   # M5 P-9: a run may name its shipped file
    shipped = json.loads(shipped_file.read_text(encoding="utf-8"))
    connection = dict(shipped)
    for key in ("executable", "python"):            # absolute, resolved against the shipped connection's folder
        connection[key] = str((shipped_file.parent / shipped[key]).resolve())
    # THE START IS READ, never pinned (Gate's P1 ruling, condition 3): the shipped study's region temperature, the
    # shipped block's start and the shipped connection's expansion_reference are one number, or the run stops here
    sc2 = bool(change.get("sc2"))
    read_start = float(study.spec().regions["Fuel"].temperature)
    block_start = float(json.loads((ROOT / (SC2_FEEDBACK if sc2 else FEEDBACK)).read_text(encoding="utf-8"))
                        ["start"]["temperature"])
    said(f"   the shipped start, read: the study's Fuel {read_start!r} K, the block's start {block_start!r} K, the "
         f"connection's expansion_reference {shipped['expansion_reference']!r} K")
    if sc2:
        # SC-2's form of the rule (Gate's 7 d): the study and the connection still state one start; SC-2's block
        # states its own, the temperature its slopes were read about, and the run moves all three to its t0, said.
        if not read_start == float(shipped["expansion_reference"]):
            said("STOPPED: the shipped study and connection state more than one start temperature")
            return None
        said(f"   SC-2's one start: the study's and the connection's {read_start!r} K and SC-2's block's own "
             f"{block_start!r} K are all set to this run's t0 {float(change['t0'])!r} K - the uniform start, the "
             f"expansion's reference and the block's re-referenced zero")
    elif not read_start == block_start == float(shipped["expansion_reference"]):
        said("STOPPED: the shipped files state more than one start temperature")
        return None
    t0 = float(change.get("t0", read_start))
    connection["expansion_reference"] = t0
    if sc2:                                         # the stated sink; the free run's loss at surroundings t0 is not SC-2's
        around = float(change.get("surroundings", t0 - t0 / 4))
        connection.update(sc2_sink(t0, around, float(change["switch"])))
        if "node_b" in change:                      # stage 9b, R-127: node B behind the converters' faces
            connection["node_b"] = sc2_node_b(connection, t0, around, change["node_b"])
    elif "node_b" in change:
        said("STOPPED: node_b is SC-2's (its sink's converters); this run is not SC-2's")
        return None
    elif "loss_law" in change:                      # M5 P-8: the loss stated by its law on the shipped faces
        connection["loss"] = {"law": dict(change["loss_law"]), "surroundings": t0,
                              "faces": list(shipped["loss"]["faces"])}
    else:
        connection["loss"] = dict(shipped["loss"], surroundings=t0,
                                  watts=float(change.get("watts", shipped["loss"]["watts"])))
    for key in ("specific_heat", "conductivity", "expansion", "expand_every", "mesh_size"):
        if key in change:
            connection[key] = change[key]
    if "fuel_capacity_J_per_K" in change:           # a2 (R-1): the capacity stated, the specific heat made from it
        connection.pop("specific_heat", None)
        connection["fuel_capacity_J_per_K"] = change["fuel_capacity_J_per_K"]
    if "coupled_capacity" in change:                # a2 (R-2, F-i)
        connection["coupled_capacity"] = dict(change["coupled_capacity"])
    if "decay_heat" in change:                      # stage 9b P-I (R-371, R-372): from the switch, f_dep x P + D
        if not sc2:
            said("STOPPED: decay_heat starts at SC-2's switch; this run is not SC-2's")
            return None
        connection["decay_heat"] = dict(json.loads(json.dumps(change["decay_heat"])), from_t=float(change["switch"]))
    if change.get("shape") == "uniform":
        path, fingerprint = uniform_shape(json.loads((ROOT / STUDY).read_text(encoding="utf-8"))["model"]["geometry"],
                                          connection["mesh_size"], inputs)
        connection["heat_shape"] = {"path": str(path), "sha256": sha256(path)}
        said(f"   the uniform shape {path}, sha256 {sha256(path)}, on the mesh {fingerprint} at "
             f"{connection['mesh_size']} m")
    if isinstance(change.get("heat_shape"), dict):  # a fix run (step 4): a stated shape outside the tree, by sha256
        stated = change["heat_shape"]
        found = sha256(stated["path"]) if Path(stated["path"]).is_file() else None
        if found != stated["sha256"]:
            said(f"STOPPED: the stated heat_shape {stated['path']} is sha256 {found}, not the entry's "
                 f"{stated['sha256']}")
            return None
        copy = inputs / "heat_shape.json"
        copy.write_bytes(Path(stated["path"]).read_bytes())
        connection["heat_shape"] = {"path": str(copy), "sha256": sha256(copy)}
        said(f"   the stated heat shape {stated['path']}, sha256 {found}, copied into {copy} for the mesh at "
             f"{connection['mesh_size']} m")
    if live:
        connection["heat_shape"] = "live"           # OpenMC's tally's shape times the kinetics' power (M1-2e)
    connection_path = inputs / "meshfem_connection.json"
    connection_path.write_text(json.dumps(connection, indent=1), encoding="utf-8")

    domain = study.domains[0]
    params = domain.params
    feedback_path = ROOT / FEEDBACK
    if sc2:
        # SC-2's block, written into the run's inputs with its "said" (as R05 / R06's is): its start temperature at
        # t0, so its temperature term is zero at the uniform start; under "slopes" its four slopes each at value +/-
        # sigma, the sigmas kept. The tree's file is read, never written.
        parent_path = ROOT / SC2_FEEDBACK
        block = json.loads(parent_path.read_text(encoding="utf-8"))
        was = block["start"]["temperature"]
        block["start"]["temperature"] = t0
        sign = change.get("slopes")
        if sign:
            block["sensitivities"] = {key: [value + sign * sigma, sigma]
                                      for key, (value, sigma) in block["sensitivities"].items()}
        block["said"] = (f"stage 9 M3 {run_id}: SC-2's block (sha256 {sha256(parent_path)}) with its start temperature "
                         f"at this run's t0 {t0} K (the file's {was} K: its zero re-referenced)"
                         + (f" and its four slopes each at value {'+' if sign > 0 else '-'} sigma, the sigmas kept"
                            if sign else "") + "; nothing else changed. The parent's words: " + block["said"])
        feedback_path = inputs / "reactivity_feedback.json"
        feedback_path.write_text(json.dumps(block, indent=1) + "\n", encoding="utf-8")
        said(f"   SC-2's block {feedback_path}: start temperature {was!r} -> {t0!r} K"
             + (f"; slopes at value {'+' if sign > 0 else '-'} sigma: "
                + ", ".join(f"{key} {value!r}" for key, (value, _s) in block["sensitivities"].items()) if sign else ""))
    elif t0 != shipped["expansion_reference"]:
        block = json.loads(feedback_path.read_text(encoding="utf-8"))
        parent = sha256(feedback_path)
        block["start"]["temperature"] = t0
        block["said"] = (f"M3-7 {run_id}: the free run's block (sha256 {parent}) with its start at this run's T0 {t0} "
                         f"K and nothing else changed (Gate's QA (i)). The parent's words: " + block["said"])
        feedback_path = inputs / "reactivity_feedback.json"
        feedback_path.write_text(json.dumps(block, indent=1) + "\n", encoding="utf-8")
    params["reactivity_feedback"] = {"path": str(feedback_path), "sha256": sha256(feedback_path)}
    table = json.loads(kinetics.read_text(encoding="utf-8"))
    if change.get("insertion") == "ours":
        params["reactivity_external"] = CENTS * math.fsum(table["coefficients"]["beta_groups"])
    if "rated_power" in change:
        params["rated_power"] = change["rated_power"]
    if "reactivity_external" in change:              # SC-2: 0, the run-in balances the sink through the feedback
        params["reactivity_external"] = change["reactivity_external"]
    if "reactivity_external_path" in change:         # M5 P-4 (a2): the stated path; the scalar is not used under it
        params["reactivity_external_path"] = [list(pair) for pair in change["reactivity_external_path"]]
    for use in study.engine_uses:
        if use.engine == "openmc":
            use.params["path"] = str(kinetics)
        else:
            use.params.update(config=str(connection_path), workdir=str(work))
            if "coupled_capacity" in change and "energy_stored_coupled" not in use.produces:
                use.produces.append("energy_stored_coupled")    # a2 (R-4): the mass's rate, its own quantity
            if "node_b" in change:                  # stage 9b, R-127: node B's three quantities, its own
                for quantity in ("energy_stored_node_b", "energy_into_node_b", "temperature_node_b"):
                    if quantity not in use.produces:
                        use.produces.append(quantity)
    live_facts = None
    if live:
        # AFTER the kinetics loop above, so the table goes to the precompute alone (Gate's 4a reading: the hazard).
        paths, shape_stats = live_connections(inputs, change.get("shape_stats"), change.get("k_stats"))
        kwork = work / "kcheck"
        kwork.mkdir(exist_ok=again)
        next(u for u in study.engine_uses if u.engine == "meshfem").params["map"] = {"heat_source": LIVE_MAP}
        shape_use = g4study.EngineUse("openmc", usage="per_step", produces=["heat_source"],
                                      params={"config": str(paths["shape"]), "workdir": str(work),
                                              "every": shape_stats["every"], "where": ["Fuel"],
                                              "lag": {"temperature": 1}})
        at = list(change.get("at", LIVE_AT))
        k_use = g4study.EngineUse("openmc", usage="per_step", produces=["k_live", "k_live_sigma"],
                                  params={"config": str(paths["k_check"]), "workdir": str(kwork), "at": at,
                                          "where": ["Fuel"], "lag": {"temperature": 1}})
        for use in (shape_use, k_use):
            use.pinned = True
            study.engine_uses.append(use)
        live_facts = {"at": at, "shape": {"config": str(paths["shape"]), "sha256": sha256(paths["shape"]),
                                          "workdir": str(work), "every": shape_stats["every"]},
                      "k_check": {"config": str(paths["k_check"]), "sha256": sha256(paths["k_check"]),
                                  "workdir": str(kwork)}}
        said(f"   LIVE (M1-4): the shape use every {shape_stats['every']} ({paths['shape']}, sha256 "
             f"{live_facts['shape']['sha256']}); the k-check use at {at} ({paths['k_check']}, sha256 "
             f"{live_facts['k_check']['sha256']}); meshfem's heat_shape live, map {LIVE_MAP}")
    study.schedule.update(t_end=float(change.get("t_end", study.schedule["t_end"])),
                          dt=float(change.get("dt", study.schedule["dt"])))
    spec = study.spec()
    if t0 != read_start:                              # R05 / R06 alone: the start is that run's one change
        spec.regions["Fuel"].temperature = t0
    study.resolve(g4catalog.SystemView(spec))

    shape_said = ("live (OpenMC's, the shape use)" if live
                  else f"{connection['heat_shape']['sha256']} ({connection['heat_shape']['path']})")
    said(f"   inputs by sha256: study {sha256(ROOT / STUDY)} ({STUDY}); connection {sha256(connection_path)} "
         f"({connection_path}); block {sha256(feedback_path)} ({feedback_path}); kinetics table {sha256(kinetics)} "
         f"({kinetics}); shape {shape_said}")
    said(f"   the run's constants: T0 {t0} K; rated_power {params['rated_power']!r} W; reactivity_external "
         f"{params['reactivity_external']!r} ({params['reactivity_external'] * 1e5:.4f} pcm); dt "
         f"{study.schedule['dt']!r} s; t_end {study.schedule['t_end']!r} s; expand_every {connection['expand_every']}; "
         f"expansion {connection['expansion']!r}; loss {connection['loss']}; mesh_size {connection['mesh_size']}")
    if "reactivity_external_path" in params:
        said(f"   the stated path (M5 P-4, a2): reactivity_external_path {params['reactivity_external_path']!r}; "
             "the scalar reactivity_external above is not used under it")
    if "law" in connection["loss"]:
        said(f"   the loss stated by its law (M5 P-8): G(T) = A (T^4 - Ta^4) + B (T - Ta), A "
             f"{connection['loss']['law']['A']!r} W/K^4, B {connection['loss']['law']['B']!r} W/K, Ta "
             f"{connection['loss']['surroundings']!r} K; CALIBRATION (R-16): A and B from the text's two states, one "
             "of them the 60-cent run's own ~100 W at ~400 C")
    if sc2:
        kind = ("uniform" if change.get("shape") == "uniform"
                else "stated" if isinstance(change.get("heat_shape"), dict) else "shipped")
        said(f"   SC-2's sink: draw {connection['draw']}; the change {connection['after']}; conductivity "
             f"{connection['conductivity']!r}; shape {kind}")
    if "fuel_capacity_J_per_K" in change or "coupled_capacity" in change:
        said("   a2 (plan v2 R-1, R-2 F-i; GATE_M3_A2_CODE_WORD): " + (  # R-149: the clause only when stated
             f"the connection's fuel_capacity_J_per_K {connection.get('fuel_capacity_J_per_K')!r} J/K in place of "
             "specific_heat (removed: the worker makes the fuel's one c_p from it at each call, on that call's mesh); "
             if "fuel_capacity_J_per_K" in change else "") + f"coupled_capacity {connection.get('coupled_capacity')}; "
             "the meshfem use asks energy_stored_coupled beside energy_stored")
    if "node_b" in change:
        said(f"   node B (stage 9b, R-127, R-131, R-132): {change['node_b']} -> node_b {connection['node_b']}; the "
             f"fuel's draw now {connection['draw']}; the meshfem use asks energy_stored_node_b, energy_into_node_b "
             f"and temperature_node_b")
    if "decay_heat" in change:
        said(f"   the decay heat (stage 9b P-I, R-371, R-372): decay_heat {connection['decay_heat']}; before from_t "
             f"nothing changes, from it each call's heat is f_dep x P + the mean of D at its start and end")
    adapter = g4engine.make_adapter("meshfem", "meshfem", {"config": str(connection_path), "workdir": str(work)})
    argv, _options = adapter.worker_argv(adapter.options(), work, None)
    # The worker's argv up to AND INCLUDING its script, argv[:3] since piece 8 put -B after the interpreter (Gate's
    # F-1 ruling): the record names the script, as J7 reads it, at the said line and in both records below.
    said(f"   the worker (F7), its argv to its script: {argv[:3]}; the driver's g4native "
         f"{Path(g4native.__file__).resolve()}; the driver's python {sys.executable}")
    facts = {"run": run_id, "change": change, "t0": t0, "connection": str(connection_path), "block": str(feedback_path),
             "kinetics": str(kinetics), "table": table, "params": params, "work": str(work), "saved": str(saved),
             "argv": argv, "live": live_facts}
    return study, spec, facts


def plan_facts(plan, study):
    """What the live reader judges of the run's plan (M1-4a: C2, C8, C9, K1, K3, K5), kept in driver.json: the plan's
    notes and problems, the step's groups, the temperature wires into each engine block and their lags, each block's
    ports, the wires leaving each, each block's own log lines, and k_eff's writers."""
    model = plan.model
    names = {use_id: block.name for use_id, block in plan.engines.items()}
    groups = model._exchange_groups([b for b in model.blocks if model.blocks[b].is_macro()])
    blocks = {}
    for use_id, block in plan.engines.items():
        blocks[block.name] = {
            "use": use_id, "ports": sorted(p.name for p in block.output_specs()),
            "temperature_wires": [[c.dst_port, c.lag] for c in model.connections
                                  if c.dst == block.name and c.dst_port.startswith("temperature")],
            "wires_out": [[c.src_port, c.dst, c.dst_port] for c in model.connections if c.src == block.name],
            "log_lines": [str(line) for line in getattr(block, "log_lines", [])]}
    return {"notes": [str(n) for n in plan.notes], "problems": [str(p) for p in plan.problems], "groups": groups,
            "blocks": blocks, "names": names,
            "k_eff_writers": [u.label() for u in study.engine_uses if "k_eff" in u.produces]}


def written_whole(path, data):
    """A file written WHOLE (Gate's (B)): under a temporary name beside it, then renamed onto its name. Its sha256 is
    read back from the disk after the rename, and only then goes into driver.json."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    os.replace(part, path)
    return sha256(path)


def call_folders(work):
    """The call folders under the one work, relative to it: every folder holding a call's request (a bridge's
    request.json, a stand-in's call.json), outside restart_banks and not inside another call's folder. The driver
    lists them to name each segment's calls; the reader reads only the calls named (Gate's (C))."""
    work = Path(work)
    found = set()
    for name in ("request.json", "call.json"):
        for path in work.rglob(name):
            folder = path.parent.relative_to(work)
            if folder.parts and g4native.RESTART_BANKS not in folder.parts:
                found.add(folder.as_posix())
    return {f for f in found if not any(f.startswith(other + "/") for other in found)}


def made_at(work, folder):
    """When a call folder's request was written: the order the calls were made in."""
    for name in ("request.json", "call.json"):
        if (Path(work) / folder / name).is_file():
            return (Path(work) / folder / name).stat().st_mtime_ns
    return 0


def segment_ends(clock, dt, segment_seconds=SEGMENT_SECONDS):
    """The segments' ends on the compile's WHOLE clock [t_start, t_end] (Gate's (3a)): segment k ends at
    min(t_start + k * segment_seconds, t_end), each from k, never by repeated addition. The named times (the k check's
    at, the shape's every) stay ABSOLUTE: a segment only sets its model's t_end. Returns (ends, off): off names every
    segment (k, its end) that is not a whole number of dt from t_start. The driver refuses those at compile, before
    any engine runs, and never rounds an end (Gate's (T2))."""
    ends, k = [], 1
    while not ends or ends[-1] < clock[1]:
        ends.append(min(clock[0] + k * float(segment_seconds), clock[1]))
        k += 1
    off = [(k, e) for k, e in enumerate(ends, 1)
           if abs(round((e - clock[0]) / dt) * dt - (e - clock[0])) > 1e-9 * max(1.0, abs(e))]
    return ends, off


def run_segments(compile_plan, out, work, segment_seconds=SEGMENT_SECONDS, resume=False, facts=None, after=None):
    """A run's clock as segments of `segment_seconds` (stage 9, M1-4b; Gate's words GATE_M1_4B_READING_WORD_MSG.txt and
    GATE_M1_4B_RED_WORD_MSG.txt). Each segment is a fresh compile_plan() on the WHOLE clock, its end set on its model
    (plan.model.solver["t_end"]; g4system's own override), resumed from the last segment's restart record READ BACK
    from its file, as a new process reads it. Segment k ends at min(t_start + k * segment_seconds, t_end), never by
    repeated addition, so the last one ends at the compile's t_end exactly (Gate's (3a)).

    Per segment, under out/segments/: restart_<k>.json (Result.restart) and record_<k>.json (both clocks (3b); t;
    every model and engine series; each engine block's log lines; the calls it made, relative to the one work), each
    written whole, then its line in driver.json with both sha256s. "segment k of n" is said when segment k ENDS whole,
    flushed (Gate's (1c)): a process killed in segment k+1 has said it, and has not said k+1's.

    ONE work for every segment and every sitting (Gate's (A)): restart_banks(call) is <call>/../restart_banks, so the
    engines' banks are found only there. The driver names the work in driver.json and a --resume handed another stops.

    resume=True continues from the last WHOLE segment: one whose two files exist and are its line's sha256 (Gate's
    (B)). A segment not whole is said, set aside with every segment after it, and the run continues from the segment
    before it. A segment that was running when its process ended is LOST: said, and kept in "lost" with its start, the
    resume and the wall between them - an upper bound, said as one; a killed process cannot write its own end. Its
    call folders stay on disk, named by no record. What its processes may have left after its end - a call folder
    holding a response.json, a bank newer than driver.json's last write (the lost segment's start) - is NAMED, and
    the call stays lost (W2's R3).
    A segment lost TWICE stops the next --resume by name, which then
    runs nothing. A lost segment re-runs with the same seeds by position (Gate's (E)): _seed_per_call indexes a call by
    its t0's place in its use's at.

    `facts` are kept in driver.json beside the segments (main()'s run facts). `after(k, plan, result)`, if given, runs
    once a segment is whole, and what it returns is kept in that segment's line (main()'s saved/seg_<k>/).
    Returns the exit: 0 the run whole, 1 a segment that did not run whole, 2 refused, 4 STOPPED (lost twice)."""
    out, work = Path(out), Path(work)
    out.mkdir(parents=True, exist_ok=True)
    driver_path = out / "driver.json"

    def kept():
        written_whole(driver_path, json.dumps(driven, indent=0).encode("utf-8"))

    if resume:
        if not driver_path.is_file():
            said(f"STOPPED: --resume, and {driver_path} is not there: no run to continue")
            return 2
        last_record = driver_path.stat().st_mtime        # before this resume writes it (R3)
        driven = json.loads(driver_path.read_text(encoding="utf-8"))
        if Path(driven["work"]) != work:
            said(f"STOPPED: --resume handed the work {work}, and the run's one work is {driven['work']} (Gate's (A))")
            return 2
        resumed = time.time()
        driven["sittings"].append({"started": resumed, "resume": True})
        running = driven.get("running")
        if running is not None:
            wall = resumed - float(running["started"])
            driven["lost"].append({"segment": running["segment"], "t": running["t"], "started": running["started"],
                                   "resumed": resumed, "wall": wall})
            said(f"   segment {running['segment']} was lost: its sitting began it at "
                 f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(running['started']))} and wrote no whole record; "
                 f"its wall at most {wall:.1f} s (to this resume: a killed process cannot write its own end); its call "
                 f"folders stay on disk, named by no record")
            # R3: what the lost sitting's processes left after its end (W2) is NAMED; such a call is still lost
            named = {c for line in driven["segments"] + driven["failed"] for c in line.get("calls", [])}
            answered = sorted(c for c in call_folders(work) - named if (work / c / "response.json").is_file())
            banks = sorted(p.relative_to(work).as_posix() for p in work.rglob(f"{g4native.RESTART_BANKS}/*")
                           if p.is_file() and p.stat().st_mtime > last_record)
            driven["lost"][-1].update(answered=answered, banks_after=banks)
            said(f"   (R3) the call folders named by no record that hold a response.json: {len(answered)} {answered}; "
                 f"still lost: no record names them, and the reader reads none. The banks newer than driver.json's "
                 f"last write (the lost segment's start, "
                 f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(last_record))}): {len(banks)} "
                 f"{banks}; a bank is read only when a carried digest names it")
            driven["running"] = None
        for index, line in enumerate(driven["segments"]):
            problems = not_whole(out, line)
            if problems:
                dropped = driven["segments"][index:]
                for gone in dropped:
                    for key in ("restart", "record"):
                        if (out / gone[key]).is_file():
                            os.replace(out / gone[key], out / f"{gone[key]}.set_aside_{len(driven['not_whole']) + 1}")
                driven["not_whole"].append({"segment": line["k"], "said": problems, "at": resumed,
                                            "set_aside": [gone["k"] for gone in dropped]})
                driven["segments"] = driven["segments"][:index]
                said(f"   segment {line['k']} is not whole: {problems}; it and every segment after it are set aside "
                     f"({[gone['k'] for gone in dropped]}), and the run continues from "
                     f"{f'segment {index}' if index else 'the start'}")
                break
        done = {line["k"] for line in driven["segments"]}
        twice = sorted({e["segment"] for e in driven["lost"]
                        if sum(1 for f in driven["lost"] if f["segment"] == e["segment"]) >= 2} - done)
        if twice:
            kept()
            said(f"STOPPED: segment {twice[0]} was lost twice "
                 f"({[e['started'] for e in driven['lost'] if e['segment'] == twice[0]]}): this --resume runs nothing; "
                 f"the cause is to be found before a third sitting")
            return 4
    else:
        if driver_path.exists():
            said(f"STOPPED: {driver_path} is already there: a run is continued with --resume, never started over it")
            return 2
        driven = dict(facts or {})
        driven.update({"work": str(work), "segment_seconds": float(segment_seconds), "clock": None, "ends": None,
                       "segments": [], "lost": [], "not_whole": [], "failed": [], "running": None,
                       "sittings": [{"started": time.time(), "resume": False}]})
        said(f"   SEGMENTED (M1-4b): segments of {segment_seconds:g} s; the one work {work}; driver.json {driver_path}")

    restart = None
    if driven["segments"]:
        restart = json.loads((out / driven["segments"][-1]["restart"]).read_text(encoding="utf-8"))
    k = len(driven["segments"]) + 1
    while driven["ends"] is None or k <= len(driven["ends"]):
        plan = compile_plan()
        if not plan.ready():
            driven["failed"].append({"segment": k, "said": "; ".join(plan.problems + plan.unavailable)})
            kept()
            said(f"STOPPED: the plan for the segment after {k - 1} cannot run: {driven['failed'][-1]['said']}")
            return 1
        solver = plan.model.solver
        clock, dt = [float(solver["t_start"]), float(solver["t_end"])], float(solver["dt"])
        if driven["clock"] is None:
            ends, off = segment_ends(clock, dt, segment_seconds)
            if off:                                     # refused at compile, before any engine runs; never rounded
                said("STOPPED: " + "; ".join(f"segment {k} would end at t {e!r} s, not a whole number of dt {dt!r} s "
                                             f"from t_start {clock[0]!r} s" for k, e in off)
                     + f"; nothing ran (segment_seconds {float(segment_seconds)!r}, clock {clock})")
                return 2
            driven["clock"], driven["ends"] = clock, ends
        elif clock != driven["clock"]:
            said(f"STOPPED: this sitting's compile has the clock {clock}, and the run's is {driven['clock']}")
            return 2
        n = len(driven["ends"])
        a, b = (driven["ends"][k - 2] if k > 1 else clock[0]), driven["ends"][k - 1]
        solver["t_end"] = b
        driven["running"] = {"segment": k, "t": [a, b], "started": time.time()}
        kept()
        said(f"   the segment at t {a:g}-{b:g} s ({k} of the {n}), resumed from "
             f"{f'segment {k - 1} record' if restart is not None else 'the start'}")
        before = call_folders(work)
        started = time.time()
        try:
            result = plan.run(resume=restart)
            ended = float(result.restart["t"]) if result.restart is not None else None
            problem = None if (not result.cancelled and ended == b) else (
                f"it ended at {ended} (cancelled {result.cancelled}), not at its end {b}")
        except Exception as error:                     # the failing call's own words, whatever the bridge says
            result, problem = None, f"{type(error).__name__}: {error}"
        wall = time.time() - started
        calls = sorted(call_folders(work) - before, key=lambda f: (made_at(work, f), f))
        if problem is not None:
            driven["running"] = None
            driven["failed"].append({"segment": k, "t": [a, b], "said": problem, "wall": wall, "calls": calls})
            kept()
            said(f"STOPPED: the segment at t {a:g}-{b:g} s is not whole: {problem}")
            return 1
        restart_name, record_name = f"segments/restart_{k}.json", f"segments/record_{k}.json"
        restart_sha = written_whole(out / restart_name, json.dumps(result.restart).encode("utf-8"))
        record = {"k": k, "clock": {"whole": clock, "segment": [a, b]}, "dt": dt,
                  "resumed_from": driven["segments"][-1]["restart_sha256"] if driven["segments"] else None,
                  "t": list(result.t),
                  "series": {name: list(result.series(name)) for name in result.data
                             if name.startswith("model") or name.startswith("engine")},
                  "log_lines": {block.name: [str(line) for line in block.log_lines] for block in plan.engines.values()},
                  "calls": calls}
        record_sha = written_whole(out / record_name, json.dumps(record).encode("utf-8"))
        line = {"k": k, "t": [a, b], "clock": clock, "restart": restart_name, "restart_sha256": restart_sha,
                "record": record_name, "record_sha256": record_sha, "wall": wall, "calls": calls}
        if after is not None:
            line["saved"] = after(k, plan, result)
        driven["segments"].append(line)
        driven["running"] = None
        kept()
        said(f"   segment {k} of {n}: t {a:g}-{b:g} s whole; {len(result.t)} samples; {len(calls)} calls; wall "
             f"{wall:.1f} s; restart {restart_sha[:16]}, record {record_sha[:16]}")
        restart = json.loads((out / restart_name).read_text(encoding="utf-8"))     # as the next sitting reads it
        k += 1
    said(f"   the run is whole: {len(driven['segments'])} of {len(driven['ends'])} segments; lost "
         f"{len(driven['lost'])}, not whole {len(driven['not_whole'])}")
    return 0


def not_whole(out, line):
    """Why a segment's line is not whole (Gate's (B)), or "": each of its two files there, and its line's sha256."""
    problems = []
    for key in ("restart", "record"):
        path = Path(out) / line[key]
        if not path.is_file():
            problems.append(f"its {key} {line[key]} is not there")
        elif sha256(path) != line[f"{key}_sha256"]:
            problems.append(f"its {key} {line[key]} is sha256 {sha256(path)[:16]}, its line's "
                            f"{line[key + '_sha256'][:16]}")
    return "; ".join(problems)


# A sitting's WSL side (stage 9, M1-4b W2; Gate's ruling of 26 Oct 19:31, R1-R3). taskkill /F /T on a sitting's Windows
# tree ends its wsl.exe and NOT the Linux processes behind it: at layer 2's step B the k check's g4native.py and its
# openmc lived on, answered 8.9 s after the kill and wrote a response and a new bank. A worker is the sitting's by its
# PATH, never its name (W3): a word of its command line under the run's work as WSL names it, or its folder under it -
# openmc's command line names no path, and it runs in its call's folder. The listing runs from the distribution's home
# (--cd ~), so its own processes are in no run's work.
WSL_CONNECTIONS = (OPENMC_CONNECTION, "examples/engines/precice.json")
WSL_LISTING = ("ps -eo pid,args || exit 9; echo '== cwd'; "
               "find /proc -mindepth 2 -maxdepth 2 -name cwd -printf '%h %l\\n' 2>/dev/null; echo '== end'")
END_WAIT = 5.0


def wsl_distributions():
    """The WSL distributions the run's workers run in: those its WSL connections name (OpenMC's, preCICE's)."""
    names = []
    for name in WSL_CONNECTIONS:
        connection = json.loads((ROOT / name).read_text(encoding="utf-8"))
        if connection.get("runtime") == "wsl" and connection.get("distribution") not in names:
            names.append(connection.get("distribution"))
    return names


def wsl(distribution, *command):
    """argv: `command` inside the distribution, from its home."""
    return ([g4native.wsl_executable({})] + (["-d", distribution] if distribution else []) + ["--cd", "~", "--"]
            + list(command))


def wsl_listing(distribution):
    """([(pid, its command line, its folder)], None) of every process inside the distribution, or (None, the problem
    said): a listing that cannot be had, or does not end whole, is never an empty one."""
    argv = wsl(distribution, "sh", "-c", WSL_LISTING)
    try:
        done = subprocess.run(argv, capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as error:
        return None, f"{argv[:3]} could not be run: {type(error).__name__}: {error}"
    lines = done.stdout.decode("utf-8", "replace").splitlines()
    if (done.returncode != 0 or "== cwd" not in lines or lines[-1:] != ["== end"]
            or lines[0].split() != ["PID", "COMMAND"]):
        return None, (f"{argv[:3]} ... exited {done.returncode}: {lines[-3:]} "
                      f"{g4native.wsl_text(done.stderr).strip()[-300:]!r}")
    cut = lines.index("== cwd")
    folders = {}
    for line in lines[cut + 1:-1]:                      # "/proc/<pid> <its folder>"
        proc, _, folder = line.partition(" ")
        folders[proc.rsplit("/", 1)[-1]] = folder
    processes = []
    for line in lines[1:cut]:
        pid, _, args = line.strip().partition(" ")
        processes.append((int(pid), args.strip(), folders.get(pid, "")))
    return processes, None


def sitting_workers(work):
    """([(distribution, pid, the path under the work it was matched on, its command line)], the problems said): every
    process inside WSL on the run's own work, those its command line names first - the workers, before an openmc found
    by its folder alone: a worker whose openmc ended first would write the error as its response.json (g4native.main),
    so end_sitting signals in this order."""
    root = g4native.wsl_path(work)

    def under(path):
        return path == root or path.startswith(root + "/")
    named, found, problems = [], [], []
    for distribution in wsl_distributions():
        processes, problem = wsl_listing(distribution)
        if problem is not None:
            problems.append(f"{distribution}: {problem}")
            continue
        for pid, args, folder in processes:
            words = [word for word in args.split() if under(word)]
            if words:
                named.append((distribution, pid, words[0], args))
            elif under(folder):
                found.append((distribution, pid, folder, args))
    return named + found, problems


def resume_guard(work):
    """R1: before --resume composes or calls anything, the processes inside WSL are listed; while one works on the run's
    work the resume is REFUSED, each named, and nothing is ended - that is the job of whoever ended the sitting
    (end_sitting). A listing that cannot be had is a refusal too, never a pass. Returns 0, or 2 refused."""
    found, problems = sitting_workers(work)
    if problems:
        said(f"STOPPED: --resume cannot list the processes inside WSL ({'; '.join(problems)}): whether a worker of the "
             f"lost sitting is still running is not known, so nothing is composed or called")
        return 2
    if found:
        said("STOPPED: a worker of the lost sitting is still running: "
             + "; ".join(f"pid {pid} on {on} ({distribution}: {args})" for distribution, pid, on, args in found)
             + "; nothing is composed or called, and nothing is ended (--end-sitting ends a sitting's WSL side)")
        return 2
    said(f"   --resume's guard (R1): no process inside WSL ({', '.join(map(str, wsl_distributions()))}) on the work "
         f"{g4native.wsl_path(work)}, listed {time.strftime('%Y-%m-%d %H:%M:%S')}")
    return 0


def end_sitting(work, wait=None):
    """R2: THE one end of a sitting's WSL side, after its Windows tree was ended (a host's taskkill /F /T, as a memory
    trip ends it): the processes inside WSL on the run's work, by sitting_workers' path match, are sent TERM; those left
    after `wait` s (END_WAIT) KILL; then listed again. Returns 0 when that last listing shows none, 1 when one is left
    (each named), 2 when a listing cannot be had."""
    wait = END_WAIT if wait is None else wait
    for signal, pause in (("TERM", wait), ("KILL", 1.0)):
        found, problems = sitting_workers(work)
        if problems:
            said(f"STOPPED: the sitting's WSL side cannot be listed ({'; '.join(problems)})")
            return 2
        if not found:
            break
        for distribution in sorted({d for d, *_ in found}, key=str):
            pids = [pid for d, pid, *_ in found if d == distribution]
            done = subprocess.run(wsl(distribution, "kill", "-s", signal, *map(str, pids)), capture_output=True,
                                  timeout=120)
            said(f"   (R2) {signal} {time.strftime('%Y-%m-%d %H:%M:%S')}: "
                 + "; ".join(f"pid {pid} on {on}" for d, pid, on, _ in found if d == distribution)
                 + f" ({distribution}); kill exited {done.returncode}")
        time.sleep(pause)
    found, problems = sitting_workers(work)
    if problems:
        said(f"STOPPED: the sitting's WSL side cannot be listed again ({'; '.join(problems)})")
        return 2
    if found:
        said("STOPPED: the sitting's WSL side is still running after KILL: "
             + "; ".join(f"pid {pid} on {on} ({distribution})" for distribution, pid, on, _ in found))
        return 1
    said(f"   (R2) the sitting's WSL side: no process on the work {g4native.wsl_path(work)}, listed "
         f"{time.strftime('%Y-%m-%d %H:%M:%S')}")
    return 0


def main_segmented(run_id, out, kinetics, resume):
    """A RECORD_RUNS run with "segments" (stage 9, M1-4b): composed as main() composes it, then run by run_segments on
    its one work, each segment's run saved into saved/seg_<k>/ (g4runfile.save) once it is whole, with what the reader
    judges of it. A segment's plan is compiled as run_study's trial compiles one (a copy of the study, the spec, no
    runtime). On --resume the run is composed again over the same inputs: they must come out byte for byte the first
    sitting's, or the resume stops with the first sitting's put back. Before any of it, a --resume is refused while a
    process inside WSL still works on the run's work (resume_guard, W2's R1)."""
    change = dict(dict(dict(dict(dict(RECORD_RUNS, **A2_RUNS, **FIX_M3_RUNS, **FIX_M4_RUNS, **M4_T6_RUNS),
                                 **M4_T5_RUNS), **M5_P3_RUNS), **M5_P6_RUNS), **M5_P8_RUNS, **M5_P9_RUNS,
                                 **M5_P12_RUNS,
                                 **M5_P13_RUNS, **S9B_REFL_RUNS, **S9B_NODEB_RUNS, **S9B_NODEBB_RUNS, **S9B_NODEBB25_RUNS, **S9B_K385_RUNS, **S9B_G6_RUNS, **S9B_G4_RUNS, **S9B_PI_RUNS, **S9B_L25DH_RUNS)[run_id]
    if resume and resume_guard(out / "work"):
        return 2
    inputs = out / "inputs"
    first = {p: p.read_bytes() for p in inputs.rglob("*") if p.is_file()} if resume else None
    if resume and not first:
        said(f"STOPPED: --resume, and {inputs} holds no first sitting's inputs")
        return 2
    composed = compose(run_id, out, kinetics, again=resume)
    if composed is None:
        return 1
    if resume:
        now = {p: p.read_bytes() for p in inputs.rglob("*") if p.is_file()}
        moved = sorted(str(p) for p in set(first) | set(now) if first.get(p) != now.get(p))
        if moved:
            for p in set(now) - set(first):
                p.unlink()
            for p, data in first.items():
                p.write_bytes(data)
            said(f"STOPPED: --resume composed inputs that are not the first sitting's: {moved}; theirs put back")
            return 2
        said(f"   --resume: the {len(now)} inputs composed again are the first sitting's, byte for byte")
    study, spec, facts = composed
    saved = Path(facts["saved"])
    argv = facts["argv"]
    kept = {key: facts[key] for key in ("run", "change", "t0", "connection", "block", "kinetics", "saved")}
    kept.update(reactivity_external=facts["params"]["reactivity_external"], live=facts["live"],
                worker={"argv": [str(a) for a in argv[:3]], "g4native": str(Path(g4native.__file__).resolve()),
                        "python": sys.executable})

    def compile_plan():
        return g4compile.compile_study(g4studytypes._copy(study), spec)

    def after(k, plan, result):
        folder = saved / f"seg_{k}"
        g4runfile.save(plan, result, folder=str(folder))
        model = plan.model.blocks["model"]
        said(f"   saved segment {k}: {folder}; run.json {sha256(folder / 'run.json')}; fields.vtkhdf "
             f"{sha256(folder / 'fields.vtkhdf')}")
        return {"folder": str(folder), "run.json": sha256(folder / "run.json"),
                "fields.vtkhdf": sha256(folder / "fields.vtkhdf"),
                "plan": {"domains": [[type(d).__name__, [r.name for r in d.regions(model)]] for d in model.domains],
                         "engines": sorted(plan.engines), "problems": [str(p) for p in plan.problems],
                         "producers": sorted(name for name in result.data if name == "temperature@Fuel"
                                             or name.endswith(".temperature@Fuel"))},
                "live_plan": plan_facts(plan, study) if facts["live"] is not None else None,
                "start_notes": [str(n) for n in result.messages if "point kinetics:" in str(n)],
                "coefficients": {key: model.coefficients.get(key)
                                 for key in ("beta_groups", "lambda_groups", "generation_time")}}

    code = run_segments(compile_plan, out, Path(facts["work"]), segment_seconds=change["segments"], resume=resume,
                        facts=kept, after=after)
    if code == 0:
        last = json.loads((out / "driver.json").read_text(encoding="utf-8"))["segments"][-1]["saved"]
        said("   THE KINETICS IN FORCE (the live model's coefficients after the last segment, every digit; J6):")
        for key, value in last["coefficients"].items():
            said(f"     {key} = {value!r}")
    said(f"   driver.json {sha256(out / 'driver.json')}; exit {code}")
    return code


def main():
    run_id, out = sys.argv[1], Path(sys.argv[2]).resolve()
    runs = dict(dict(dict(dict(dict(VARIANTS, **RECORD_RUNS, **A2_RUNS, **FIX_M3_RUNS, **FIX_M4_RUNS, **M4_T6_RUNS),
                               **M4_T5_RUNS), **M5_P3_RUNS), **M5_P6_RUNS), **M5_P8_RUNS, **M5_P9_RUNS,
                               **M5_P12_RUNS,
                               **M5_P13_RUNS, **S9B_REFL_RUNS, **S9B_NODEB_RUNS, **S9B_NODEBB_RUNS, **S9B_NODEBB25_RUNS, **S9B_K385_RUNS, **S9B_G6_RUNS, **S9B_G4_RUNS, **S9B_PI_RUNS, **S9B_L25DH_RUNS)
    if run_id not in runs:
        raise SystemExit(f"no run {run_id}; the runs are {sorted(runs)}")
    if "--end-sitting" in sys.argv[3:]:             # W2's R2: a host's end of the sitting's WSL side
        return end_sitting(out / "work")
    started = time.time()
    if runs[run_id].get("segments"):                # a run of record in segments (M1-4b)
        return main_segmented(run_id, out, sys.argv[3], "--resume" in sys.argv[4:])
    composed = compose(run_id, out, None if run_id == "SMOKE" else sys.argv[3])
    if composed is None:
        return 1
    study, spec, facts = composed
    change, t0, kinetics, table, params = (facts[k] for k in ("change", "t0", "kinetics", "table", "params"))
    connection_path, feedback_path, saved, argv = (facts["connection"], facts["block"], Path(facts["saved"]),
                                                   facts["argv"])
    outcome = g4studytypes.run_study(study, spec)
    run = outcome.runs[0] if outcome.runs else None
    if run is None or run.result is None:
        said(f"STOPPED: {run_id} did not run: {outcome.describe() if hasattr(outcome, 'describe') else outcome}"
             f"{'; ' + run.error if run is not None else ''}")
        return 1
    plan, result = run.plan, run.result
    coefficients = plan.model.blocks["model"].coefficients
    said("   THE KINETICS IN FORCE (the live model's coefficients after the run, every digit; J6):")
    for key in ("beta_groups", "lambda_groups", "generation_time"):
        said(f"     {key} = {coefficients.get(key)!r}")
    said(f"     the table's: beta_groups = {table['coefficients']['beta_groups']!r}")
    said(f"     the table's: lambda_groups = {table['coefficients']['lambda_groups']!r}")
    said(f"     the table's: generation_time = {table['coefficients']['generation_time']!r}")
    for note in result.messages:
        if "point kinetics:" in str(note):
            said(f"     the start's note: {note}")
    saved_at = g4runfile.save(plan, result, folder=str(saved))
    said(f"   saved: {getattr(saved_at, 'folder', saved_at)}; run.json {sha256(saved / 'run.json')}; fields.vtkhdf "
         f"{sha256(saved / 'fields.vtkhdf')}")
    said(f"   {len(result.t)} samples, t {result.t[0]:g}-{result.t[-1]:g} s; the run's wall {time.time() - started:.1f} s")
    model = plan.model.blocks["model"]
    facts_plan = {"domains": [[type(d).__name__, [r.name for r in d.regions(model)]] for d in model.domains],
                  "engines": sorted(plan.engines), "problems": [str(p) for p in plan.problems],
                  # series_for's fallback rule (g4studytypes 513-525): every recorded name it could answer for the body
                  "producers": sorted(name for name in result.data
                                      if name == "temperature@Fuel" or name.endswith(".temperature@Fuel"))}
    said(f"   the plan: {facts_plan}")
    record = {
        "run": run_id, "change": change, "t0": t0, "connection": str(connection_path), "block": str(feedback_path),
        "kinetics": str(kinetics), "work": facts["work"], "saved": str(saved), "plan": facts_plan,
        "reactivity_external": params["reactivity_external"],
        "worker": {"argv": [str(a) for a in argv[:3]], "g4native": str(Path(g4native.__file__).resolve()),
                   "python": sys.executable},
        "start_notes": [str(n) for n in result.messages if "point kinetics:" in str(n)],
        "coefficients": {k: coefficients.get(k) for k in ("beta_groups", "lambda_groups", "generation_time")},
        "series": {name: list(result.series(name)) for name in result.data
                   if name.startswith("model") or name.startswith("engine")},
        "t": list(result.t)}
    if "reactivity_external_path" in params:        # M5 P-4 (a2): the path the reader's J5 compares with
        record["reactivity_external_path"] = params["reactivity_external_path"]
    if facts["live"] is not None:                    # the live reader's facts (M1-4a); R01's driver.json is as it was
        record["live"] = dict(facts["live"], plan=plan_facts(plan, study))
    (out / "driver.json").write_text(json.dumps(record, indent=0), encoding="utf-8")
    said(f"   driver.json {sha256(out / 'driver.json')}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
