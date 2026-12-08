"""
Stage 9, M1-3 (Gate's rulings GATE_M1_3_READING_WORD_MSG.txt (a)-(j), the 3c close, GATE_M1_3D_*_MSG.txt,
GATE_M1_3E_*_MSG.txt and GATE_M1_3E_DRAFT_AND_SMOKE_READING_MSG.txt): the k-check SMOKE, by its sealed statement
(stage9_measurements/m1/m1_3/K_CHECK_SMOKE_STATEMENT.md), every bound derived in K_CHECK_SMOKE_ARITHMETIC.md
beside it. M1-2f's row - KRUSTY's cut fuel, the free run's own chain, the live SHAPE use every 12 steps - with a
second live OpenMC use beside it, the K-CHECK use: per_step at [0, 60], producing k_live and k_live_sigma and nothing
else, built whole at its handed state by S4's rule, restarted with restart.inactive 20, each call at the connection's
seed plus its place in at (seed_per_call), its source's Shannon entropy scored on a stated mesh and said by the sealed
rule. 65 s at dt 5 s, through the real doors: compile_study, run_study, the engine door, g4runfile.save and load.

  K1 the one path; K2 the cadence; K8 k_0 against S4 FIRST; K3 the seeds; K4 the restart; K5 the handed state, built
  whole; K6 the source's convergence (the rule recomputed from the said numbers, the statepoint, the sites and the
  geometry inside the mesh, the shape use's pin); K7 k_live's record and the saved run; K9 the k check at t0 = 60.
  Every judged line prints ok/FAIL with its numbers and its bound. Judged on ARITHMETIC and RECORD, k_0 on S4's
  reference; the feedback's agreement never (M1-4's). No line claims that an OpenMC answer repeats.

    .venv-engines/Scripts/python.exe tests/check_k_checks_cut_fuel.py
"""
import hashlib
import json
import math
import re
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import check_openmc_live_cut_fuel as live  # noqa: E402  (M1-2f's sealed row: its case and its readers)
import g4compile  # noqa: E402
import g4domain  # noqa: E402
import g4follow  # noqa: E402
import g4openmc_app  # noqa: E402
import g4runfile  # noqa: E402
import g4study  # noqa: E402
import g4studytypes  # noqa: E402
from g4meshfield import MeshField  # noqa: E402

# -- the seal --------------------------------------------------------------------------------------------------------
HERE_M = Path("C:/dev/stage9_measurements/m1/m1_3")
SEALED = {HERE_M / "K_CHECK_SMOKE_STATEMENT.md": "d0cbe8d332533608586c565e6612ea976d72406a9c59be0c3899bbebc258de67",
          HERE_M / "K_CHECK_SMOKE_ARITHMETIC.md": "9ef3bffe59a109bbc1211655a97ae45ad6a2840ba671428fa24bbd20a79db342"}

# M1-2f's sealed check (NOTES 05:39), moved by R-752 to the text main holds since 191aea0 (P-3): the case's only
# change there is its docstring's citation line (l.3, the machine's folder dropped); its code is the sealed code.
LIVE_SEALED_LF = "7e481b6f238fe86228a817f66ed2ee75f71b8438ff466af4ca8736c613afad97"


def lf_sha256(path):
    """A file's sha256 with its CRLF read as LF: a sealed file is compared by its LF form (the tree is CRLF)."""
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


# -- the statement's numbers -----------------------------------------------------------------------------------------
STUDY, OPENMC = live.STUDY, live.OPENMC
BLOCK = ROOT / "examples/engines/krusty/reactivity_feedback_free_run.json"
DT, T_END, EVERY = 5.0, 65.0, 12                           # M1-2f's row, unchanged: the shape use at t0 0 and 60
SHAPE = (20000, 30, 10, 5)                                  # the shape use: particles, batches, inactive, restarted
AT = [0.0, 60.0]                                            # the k-check use's named times
K_PARTICLES, K_BATCHES, K_INACTIVE, K_RESTARTED = 20000, 130, 30, 20
SEED = 1729
MESH = {"lower_left": [-5.7, -5.7, -12.6], "upper_right": [5.7, 5.7, 12.95], "dimension": [10, 10, 10]}
W, SIGMAS, GUIDE = 5, 3.0, 20                               # the rule's numbers: the check's own copies (Gate's (D))
K_REF, S_REF, T_REF, N = 1.025604, 0.000223, 294.0, 3.0     # S4_RECORD.md's reference; n = 3 (Gate's (d), (f))
S_ESTIMATE = 6.1e-4                                         # the arithmetic's section 4 estimate of a smoke k's sigma
REL = 1e-15                                                 # the check's formulas against the app's
PREFIXES = ("this call's ", "source entropy: ", "the active entropies' halves", "the source bank on the entropy mesh")

failures = []


def check(label, ok, said):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}: {said}", flush=True)
    if not ok:
        failures.append(label)


def close(a, b, rel=REL):
    return abs(a - b) <= rel * max(abs(a), abs(b))


# -- the case, in a temp folder ---------------------------------------------------------------------------------------
def k_connection(work):
    omc = json.loads(OPENMC.read_text(encoding="utf-8"))
    omc.update({"follow": live.RULE, "carry_state": True, "restart": {"inactive": K_RESTARTED}, "where": ["Fuel"],
                "temperature_method": "interpolation", "particles": K_PARTICLES, "batches": K_BATCHES,
                "inactive": K_INACTIVE, "seed": SEED, "seed_per_call": True, "entropy_mesh": MESH})
    path = work / "openmc_k_check.json"
    path.write_text(json.dumps(omc, indent=1), encoding="utf-8")
    return path


def the_study(work):
    study, spec, meshfem, shape = live.the_study(work)          # M1-2f's row's case, its own constants
    kwork = work / "kcheck"
    kwork.mkdir()
    kuse = g4study.EngineUse("openmc", usage="per_step", produces=["k_live", "k_live_sigma"],
                             params={"config": str(k_connection(work)), "workdir": str(kwork), "at": list(AT),
                                     "where": ["Fuel"], "lag": {"temperature": 1}})
    kuse.pinned = True
    study.engine_uses.append(kuse)
    return study, spec, meshfem, shape, kuse, kwork


def statepoint(call):
    points = list(call["folder"].glob("statepoint.*.h5"))
    return points[0] if len(points) == 1 else None


def statepoint_read(call):
    """(the combined k and its std dev, the entropy a batch, the source sites) from the call's own statepoint."""
    import h5py
    with h5py.File(statepoint(call), "r") as f:
        k = [float(v) for v in f["k_combined"][()]]
        entropy = [float(h) for h in f["entropy"][()]] if "entropy" in f else None
        r = f["source_bank"][()]["r"]
        sites = list(zip(r["x"].tolist(), r["y"].tolist(), r["z"].tolist()))
    return k, entropy, sites


def floats(text):
    return [float(v) for v in re.findall(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?", text)]


def ruled_bodies(geometry, dims):
    return {b[0]: b for b in g4openmc_app.bodies(
        g4follow.followed_config(geometry, {"followed_dimensions": {"Fuel": dims}}, live.RULE)[0])}


def main():
    started = time.time()
    print("== the seal")
    sealed_ok = True
    for path, expected in SEALED.items():
        found = live.sha256(path) if path.exists() else "missing"
        print(f"  {path}: {found} {'OK' if found == expected else 'MISMATCH, expected ' + expected}")
        sealed_ok &= found == expected
    print(f"  this check: {live.sha256(__file__)} raw, {lf_sha256(__file__)} LF")
    case_lf = lf_sha256(live.__file__)
    print(f"  M1-2f's check it reads its case from: {live.sha256(live.__file__)} raw, {case_lf} LF "
          f"{'OK' if case_lf == LIVE_SEALED_LF else 'MISMATCH, expected ' + LIVE_SEALED_LF}")
    if not sealed_ok or case_lf != LIVE_SEALED_LF:
        print("FAIL: the statement, its arithmetic or M1-2f's check is not the sealed one - nothing is run")
        return 1
    if (live.PARTICLES, live.BATCHES, live.INACTIVE, live.RESTARTED, live.EVERY, live.T_END) != SHAPE + (EVERY, T_END):
        print("FAIL: M1-2f's row's case is not the statement's shape use - nothing is run")
        return 1
    work = Path(tempfile.mkdtemp(prefix="k_checks_cut_fuel_"))
    steps = int(round(T_END / DT))
    block_data = json.loads(BLOCK.read_text(encoding="utf-8"))
    s_t = float(block_data["sensitivities"]["temperature"][0])
    print(f"the k-check SMOKE: M1-2f's row ({STUDY.name} sha256 {live.sha256(STUDY)}, {OPENMC.name} sha256 "
          f"{live.sha256(OPENMC)}), t 0-{T_END:g} s at dt {DT:g} ({steps} steps); the shape use every {EVERY}, "
          f"{SHAPE[0]} x {SHAPE[1]} ({SHAPE[2]} inactive, restarted {SHAPE[3]}); the k-check use at {AT}, "
          f"{K_PARTICLES} x {K_BATCHES} ({K_INACTIVE} inactive, restarted {K_RESTARTED}), seed {SEED} per call, "
          f"entropy mesh {MESH}; the block {BLOCK.name} sha256 {live.sha256(BLOCK)}; work {work}")
    study, spec, fem_use, shape_use, k_use, kwork = the_study(work)

    # K1 the one path, on the plan compiled as the run compiles it
    plan = g4compile.compile_study(study, spec)
    check("(K1) the compile has no problems", plan.problems == [], f"{plan.problems}")
    omc, kname, fem = (plan.engines[u.id].name for u in (shape_use, k_use, fem_use))
    model = plan.model
    writers = [u.label() for u in study.engine_uses if "k_eff" in u.produces]
    check("(K1) k_eff's one writer is the precompute OpenMC", len(writers) == 1 and "once" in writers[0].lower(),
          f"{writers}")
    ports = {p.name for p in plan.engines[k_use.id].output_specs()}
    leaving = [(c.src_port, c.dst, c.dst_port) for c in model.connections if c.src == kname]
    check("(K1) the k-check block has k_live and k_live_sigma, and no wire leaves it",
          {"k_live", "k_live_sigma"} <= ports and not leaving, f"ports {sorted(ports)}; wires out {leaving}")
    into = {b: [(c.dst_port, c.lag) for c in model.connections if c.dst == b and c.dst_port.startswith("temperature")]
            for b in (omc, kname)}
    check("(K1) both OpenMC uses' temperature wires carry lag 1",
          all(wires and all(lag == 1 for _p, lag in wires) for wires in into.values()), f"{into}")
    groups = model._exchange_groups([b for b in model.blocks if model.blocks[b].is_macro()])
    at = {name: next((i for i, g in enumerate(groups) if name in g), None) for name in (omc, kname, fem)}
    check("(K1) the step's groups: both OpenMC blocks before meshfem's",
          None not in at.values() and at[omc] < at[fem] and at[kname] < at[fem], f"{groups}")

    outcome = g4studytypes.run_study(study, spec)
    best = outcome.best()
    if best is None:
        print(f"\nFAIL: the study did not run: {outcome.describe()}")
        return 1
    result, run_plan = best.result, best.plan
    shape_calls = [c for c in live.read_calls(work, "openmc") if live.wants(c, "heat_source")]
    k_calls = live.read_calls(kwork, "openmc")
    fem_calls = live.read_calls(work, "meshfem")
    kblock, sblock = run_plan.model.blocks[kname], run_plan.model.blocks[omc]

    # K2 the cadence
    k_t = [float(c["request"]["t0"]) for c in k_calls]
    check("(K2) the k-check's calls, at its named times", k_t == AT, f"t0 {k_t}, at {AT}")
    key = next((k for k in result.data if k.startswith(kname + ".") and k.endswith("answered_at")), None)
    held = list(result.series(key)) if key else []
    expected_held = [max(c for c in AT if c <= float(t) + 1e-9) for t in result.t]
    check("(K2) its answered_at series, sample by sample", held == expected_held,
          f"{held} against {expected_held} at t {list(result.t)}")
    s_t0 = [float(c["request"]["t0"]) for c in shape_calls]
    s_expected = [k * EVERY * DT for k in range(0, (steps - 1) // EVERY + 1)]
    check(f"(K2) the shape use's calls, every {EVERY} steps as M1-2f's C1", s_t0 == s_expected,
          f"t0 {s_t0}, expected {s_expected}")
    if len(k_calls) != 2 or len(fem_calls) != steps or len(shape_calls) != 2:
        print("\nFAIL: the calls are not the statement's - the rest cannot be read")
        return 1
    first, second = k_calls
    k0, s0 = (float(first["response"]["values"][q]) for q in ("k_live", "k_live_sigma"))
    k2, s2 = (float(second["response"]["values"][q]) for q in ("k_live", "k_live_sigma"))
    start = float(spec.regions["Fuel"].temperature)
    handed = [float(c["request"]["inputs"]["temperature"]["Fuel"]) for c in k_calls]

    # K8 k_0 against S4, FIRST (Gate's (d), S3)
    k0c = g4domain.k0_check(k0, s0, K_REF, S_REF, handed[0], T_REF, s_t)
    mine_expected = 1.0 / (1.0 / K_REF - s_t * (handed[0] - T_REF))
    mine_bound = N * math.sqrt(s0 ** 2 + S_REF ** 2)
    check("(K8) the app's k_expected and bound against the check's own formulas, to 1e-15 relative",
          close(k0c["k_expected"], mine_expected) and close(k0c["bound"], mine_bound) and k0c["rounding_k"] == 0.0,
          f"k_expected {k0c['k_expected']!r} / {mine_expected!r}; bound {k0c['bound']!r} / {mine_bound!r}; rounding "
          f"{k0c['rounding_k']!r}")
    k0_finding = not abs(k0 - mine_expected) <= mine_bound
    check("(K8) k_0 against S4's reference at 3 sigma: beyond is a FINDING before any later point is read",
          not k0_finding, f"{k0c['said']}; handed {handed[0]!r} K (the start {start!r})")

    # K3 the seeds (Gate, from 3d): from the provenance, and said once a call
    seeds = [(c["response"].get("provenance") or {}).get("seed") for c in k_calls]
    check("(K3) each k call's provenance seed: the connection's 1729 plus its place in at",
          seeds == [str(SEED + n) for n in range(len(AT))], f"{seeds}")
    lines = [l for l in kblock.log_lines if l.startswith("seed ")]
    check("(K3) each says its seed once", lines == [f"seed {SEED + n}: the connection's {SEED} + call {n} "
                                                    f"(seed_per_call)" for n in range(len(AT))], f"{lines}")
    check("(K3) the k calls' seeds pairwise distinct", len(set(seeds)) == len(seeds), f"{seeds}")
    shape_seeds = [(c["response"].get("provenance") or {}).get("seed") for c in shape_calls]
    shape_lines = [l for l in sblock.log_lines if l.startswith("seed ")]
    check("(K3) the shape use keeps its one seed and says none", shape_seeds == [str(SEED)] * 2 and not shape_lines,
          f"{shape_seeds}; {shape_lines}")

    # K4 the restart
    m1, _e1, _p1 = live.built(first)
    m2, _e2, _p2 = live.built(second)
    check("(K4) k call 1: its inactive and the model's own source", int(m1.settings.inactive) == K_INACTIVE
          and not any(type(s).__name__ == "FileSource" for s in m1.settings.source),
          f"inactive {m1.settings.inactive}, source {[type(s).__name__ for s in m1.settings.source]}")
    state1 = (first["response"].get("state") or {}).get("source") or {}
    written = re.findall(r'<source type="file"[^>]*file="([^"]+)"', (second["folder"] / "model.xml").read_text(
        encoding="utf-8"))
    bank = live.windows(written[0]) if len(written) == 1 else None
    digest = live.g4native._digest_hex(state1.get("sha256") or [])
    check(f"(K4) k call 2's FileSource: absolute, its file the digest's bank, inactive {K_RESTARTED} and batches "
          f"{K_RESTARTED + K_BATCHES - K_INACTIVE}",
          len(written) == 1 and written[0].startswith(("/", "C:", "c:")) and bank.is_file()
          and live.sha256(bank) == digest and int(m2.settings.inactive) == K_RESTARTED
          and int(m2.settings.batches) == K_RESTARTED + K_BATCHES - K_INACTIVE,
          f"written {written}; sha256 {live.sha256(bank) if bank and bank.is_file() else None} against {digest}; "
          f"inactive {m2.settings.inactive}, batches {m2.settings.batches}")
    shape_digests = {live.g4native._digest_hex(((c["response"].get("state") or {}).get("source") or {}).get("sha256")
                                               or []) for c in shape_calls}
    kept = kwork / "restart_banks" / f"{digest}.h5"
    elsewhere = work / "restart_banks" / f"{digest}.h5"
    check("(K4) the k-check's banks are its own: call 1's bank kept by its digest in the k-check's workdir, not the "
          "shape use's", kept.is_file() and live.sha256(kept) == digest and not elsewhere.exists()
          and digest not in shape_digests,
          f"kept {kept} ({kept.is_file()}); in the shape use's banks {elsewhere.exists()}; the shape use's digests "
          f"{sorted(d[:16] for d in shape_digests)}; the FileSource is the call's own copy {bank}")

    # K5 the handed state, built whole
    check("(K5) k call 1 is handed the start, as a double", handed[0] == start, f"handed {handed[0]!r}, start {start!r}")
    t2 = AT[1]
    before = next(c for c in fem_calls if float(c["request"]["t0"]) == t2 - DT)
    mean = MeshField.from_dict(before["response"]["mesh_fields"]["temperature"]["Fuel"]).reduce()
    named = [l for l in kblock.log_lines if l.startswith(f"t {t2:g} s:") and "temperature@Fuel" in l
             and "handed one macro step late" in l]
    check(f"(K5) k call 2 is handed meshfem's volume mean of t0 = {t2 - DT:g} s, as a double, its log naming it",
          handed[1] == mean and len(named) == 1 and f"answer of t0 = {t2 - DT:g} s" in named[0],
          f"handed {handed[1]!r}, meshfem's field reduced {mean!r}; {named}")
    geometry = json.loads(STUDY.read_text(encoding="utf-8"))["model"]["geometry"]
    placed = {b[0]: b for b in g4openmc_app.bodies(geometry)}
    follow1 = [l for l in kblock.log_lines if l.startswith("t 0 s:") and "Fuel built" in l]
    check("(K5) k call 1 built as placed, said", follow1 == ["t 0 s: Fuel built as placed: no followed dimensions "
                                                             "handed yet"], f"{follow1}")
    handed_dims = None
    for call in fem_calls:
        if float(call["request"]["t0"]) < t2:
            dims = ((call["response"].get("coefficients") or {}).get("followed_dimensions") or {}).get("Fuel")
            handed_dims = dims if dims is not None else handed_dims
    ruled = ruled_bodies(geometry, handed_dims) if handed_dims is not None else None
    if ruled is not None:
        cells2 = {c.name: c for c in m2.geometry.get_all_cells().values()}
        astray = [n for n, b in ruled.items() if n in cells2 and not live.body_zplanes(b) <= live.cell_zplanes(cells2[n])]
        radii2, _planes2 = live.fuel_surfaces(live.fuel_cell(m2))
        want_radii = sorted([ruled["Fuel"][3][1], ruled["Fuel"][3][0]])
        missing = sorted(set(ruled) - set(cells2))
        check("(K5) k call 2 built WHOLE by S4's rule: every body a cell, its z-planes the rule's as doubles, the "
              "Fuel's radii as handed", not missing and not astray and set(want_radii) <= set(radii2),
              f"bodies with no cell {missing or 'none'}; planes off the rule {astray or 'none'}; radii {want_radii} "
              f"among {radii2}")
        lift = 2.0 * (ruled["Fuel"][3][2] - placed["Fuel"][3][2])
        moved = []
        for name, body in placed.items():
            if body[1] == "sphere":
                continue
            lo0, hi0 = body[2][2] - body[3][2], body[2][2] + body[3][2]
            r = ruled[name]
            lo1, hi1 = r[2][2] - r[3][2], r[2][2] + r[3][2]
            want = ((0.0, lift) if name == "Fuel" else (lift, lift) if name in live.CARRIES
                    else (0.0, lift) if name in live.STRETCHES else (0.0, 0.0))
            if abs((lo1 - lo0) - want[0]) > live.MOTION_TOL or abs((hi1 - hi0) - want[1]) > live.MOTION_TOL:
                moved.append((name, lo1 - lo0, hi1 - hi0, want))
        check("(K5) the rule's motion against the placed, to 1e-12 cm", not moved,
              f"lift {lift!r} cm; off the rule {moved or 'none'}")
    else:
        check("(K5) k call 2: the followed dimensions were handed before it", False, "no meshfem call handed them")
    for index, (call, m) in enumerate(((first, m1), (second, m2)), start=1):
        cell = live.fuel_cell(m)
        method = (m.settings.temperature or {}).get("method")
        points_said = [l for l in call["response"].get("log", []) if "interpolat" in l]
        check(f"(K5) k call {index}: the Fuel at its handed temperature as a double; interpolation; the library's "
              f"points said", float(cell.temperature) == handed[index - 1] and method == "interpolation"
              and len(points_said) == 1 and "250-2500 K" in points_said[0],
              f"cell {cell.temperature!r}, handed {handed[index - 1]!r}; {method!r}; {points_said}")

    # K6 the source's convergence (M1-3e; Gate's (j), (A)-(F), S1, S2)
    verdicts = []
    for index, call in enumerate(k_calls, start=1):
        inactive = K_INACTIVE if index == 1 else K_RESTARTED
        log = call["response"].get("log", [])
        found = [[l for l in log if l.startswith(p)] for p in PREFIXES]
        check(f"(K6 a) k call {index}: the four entropy lines, once each", all(len(f) == 1 for f in found),
              f"{[len(f) for f in found]}")
        if not all(len(f) == 1 for f in found):
            continue
        series_line, rule_line, halves_line, sites_line = (f[0] for f in found)
        said_series = floats(series_line.split(":", 1)[1])
        window_text = re.search(r"inactive batches \((.*?)\) against", rule_line).group(1)
        window = [(int(b), float(h)) for b, h in re.findall(r"(\d+): ([^,]+)", window_text)]
        low, high = (float(v) for v in re.search(r"= \[([^,]+), ([^\]]+)\]", rule_line).groups())
        m_a, s_a, n_active = re.search(r"\(m_a ([^,]+), s_a ([^,]+), (\d+) active\)", rule_line).groups()
        m_a, s_a, n_active = float(m_a), float(s_a), int(n_active)
        said_flat = rule_line.endswith("flattened by its last inactive batch") and "NOT flattened" not in rule_line
        mine_low, mine_high = m_a - SIGMAS * s_a, m_a + SIGMAS * s_a
        mine_flat = all(mine_low <= h <= mine_high for _b, h in window)
        check(f"(K6 b) k call {index}: the verdict recomputed from the said numbers with the check's own 5 and 3",
              len(said_series) == inactive and len(window) == W
              and window == [(inactive - W + 1 + i, h) for i, h in enumerate(said_series[-W:])]
              and (low, high) == (mine_low, mine_high) and said_flat == mine_flat,
              f"window {window}; band said [{low!r}, {high!r}], recomputed [{mine_low!r}, {mine_high!r}]; said "
              f"{'flattened' if said_flat else 'NOT flattened'}, recomputed {'flattened' if mine_flat else 'NOT'}")
        k_sp, entropy, sites = statepoint_read(call)
        active = entropy[inactive:] if entropy else []
        sp_m, sp_s = (statistics.fmean(active), statistics.stdev(active)) if len(active) > 1 else (None, None)
        check(f"(K6 c) k call {index}: m_a and s_a against the statepoint's own entropies, to 1e-12 relative",
              sp_m is not None and close(m_a, sp_m, 1e-12) and close(s_a, sp_s, 1e-12) and n_active == len(active)
              and said_series == entropy[:inactive],
              f"said {m_a!r}, {s_a!r} ({n_active}); statepoint {sp_m!r}, {sp_s!r} ({len(active)})")
        low_box, high_box = MESH["lower_left"], MESH["upper_right"]
        outside = [s for s in sites if any(not lo <= v <= hi for v, lo, hi in zip(s, low_box, high_box))]
        check(f"(K6 d) k call {index}: every source site inside the entropy mesh's box", not outside,
              f"{len(sites)} sites, {len(outside)} outside; the said line: {sites_line}")
        m = m1 if index == 1 else m2
        fuel = placed["Fuel"] if index == 1 else (ruled or placed)["Fuel"]
        rmax = fuel[3][0]
        zlo, zhi = fuel[2][2] - fuel[3][2], fuel[2][2] + fuel[3][2]
        radii, planes = live.fuel_surfaces(live.fuel_cell(m))
        margins = {"-x": -rmax - low_box[0], "+x": high_box[0] - rmax, "-y": -rmax - low_box[1],
                   "+y": high_box[1] - rmax, "-z": zlo - low_box[2], "+z": high_box[2] - zhi}
        check(f"(K6 d2) k call {index}: the built Fuel's box inside the entropy mesh's box",
              rmax in radii and {zlo, zhi} <= set(planes) and all(v > 0.0 for v in margins.values()),
              f"Fuel rmax {rmax!r}, z [{zlo!r}, {zhi!r}] as built; margins (cm) "
              + ", ".join(f"{k} {v:.6g}" for k, v in margins.items()))
        verdict = ("flattened by its last inactive batch" if said_flat
                   else rule_line[rule_line.index("NOT flattened"):] if "NOT flattened" in rule_line else rule_line)
        verdicts.append((index, verdict, halves_line, sites_line))
    leaked = [l for c in shape_calls for l in c["response"].get("log", []) if l.startswith(PREFIXES) or "entropy" in l]
    check("(K6 f) the shape use states no mesh: none of its calls says an entropy line", not leaked, f"{leaked}")
    for index, verdict, halves_line, sites_line in verdicts:
        print(f"     said (K6 e): k call {index}: {verdict} - read against the false-alarm rate, about 1.3% a call and "
              f"2.7% over the smoke's 2 (an approximation); {halves_line}; {sites_line}")

    # K7 k_live is its own quantity
    series = {q: list(result.series(f"{kname}.{q}")) if f"{kname}.{q}" in result.data else [] for q in
              ("k_live", "k_live_sigma")}
    by_t0 = {float(c["request"]["t0"]): c for c in k_calls}
    want = {q: [float(by_t0[t]["response"]["values"][q]) for t in held] for q in series} if held else {}
    check("(K7) k_live and k_live_sigma hold, at every sample, the call answered_at names", series == want,
          f"{ {q: v[:3] + ['...'] for q, v in series.items()} }")
    for index, call in enumerate(k_calls, start=1):
        k_sp, _entropy, _sites = statepoint_read(call)
        values = call["response"]["values"]
        check(f"(K7) k call {index}: the answer is its statepoint's combined k and std dev, as the same double",
              [float(values["k_live"]), float(values["k_live_sigma"])] == k_sp[:2],
              f"answered {values['k_live']!r} +/- {values['k_live_sigma']!r}; statepoint {k_sp[:2]}")
    g4runfile.save(run_plan, result, folder=str(work / "saved"))
    back = g4runfile.load(str(work / "saved"))
    reopened = {q: list(back.series(f"{kname}.{q}")) for q in series}
    check("(K7) the saved run reopens with both series and answered_at, value for value",
          reopened == series and key is not None and list(back.series(key)) == held,
          f"{len(reopened['k_live'])} samples")

    # K9 the k check at t0 = 60 (Gate's (e), (f)), read after K8
    marked = " - read after a k_0 FINDING" if k0_finding else ""
    if ruled is not None:
        handed_cm = {key: float(handed_dims[key]) for key in ("rmax", "rmin", "half_z")}
        built_cm = dict(zip(("rmax", "rmin", "half_z"), (float(v) for v in ruled["Fuel"][3][:3])))
        check(f"(K9) the state handed: the block's unit is the followed one, and the ruled Fuel's dimensions are the "
              f"handed ones, as doubles{marked}", block_data.get("unit") == g4follow.FOLLOWED_UNIT
              and built_cm == handed_cm,
              f"unit {block_data.get('unit')!r} / {g4follow.FOLLOWED_UNIT!r}; handed {handed_cm}; ruled {built_cm}")
        state = dict(handed_cm, temperature=handed[1])
        terms, s_pred = g4domain.feedback_at(block_data, state)
        rho_pred = math.fsum(terms.values())
        kc = g4domain.k_check(k0, s0, k2, s2, rho_pred, s_pred)
        mine_live = 1.0 / k0 - 1.0 / k2
        mine_s = math.sqrt((s0 / k0 ** 2) ** 2 + (s2 / k2 ** 2) ** 2)
        mine_bound = N * math.sqrt(mine_s ** 2 + s_pred ** 2)
        check(f"(K9) the app's rho_live, its sigma and the bound against the check's own formulas{marked}",
              close(kc["rho_live"], mine_live) and close(kc["sigma_live"], mine_s) and close(kc["bound"], mine_bound),
              f"rho_live {kc['rho_live']!r} / {mine_live!r}; sigma {kc['sigma_live']!r} / {mine_s!r}; bound "
              f"{kc['bound']!r} / {mine_bound!r}")
        mine_word = ("uninformative" if mine_bound >= abs(rho_pred) else
                     "agrees" if abs(mine_live - rho_pred) <= mine_bound else "beyond the bound")
        check(f"(K9) the word: uninformative where the bound >= |rho_pred|, never agrees; beyond is a FINDING{marked}",
              kc["said"].startswith(mine_word) and mine_word != "beyond the bound",
              f"{kc['said']}; the state handed {state}")
        if mine_word != "uninformative":
            print(f"     said (K9): the word is {mine_word!r}, not the expected 'uninformative'")
    else:
        check(f"(K9) the handed state of k call 2 could not be read{marked}", False, "no followed dimensions")

    # said, not judged
    for index, (call, s) in enumerate(((first, s0), (second, s2)), start=1):
        solver = call["folder"] / "solver.log"
        text = solver.read_text(encoding="utf-8", errors="replace") if solver.exists() else ""
        threads = re.findall(r"OpenMP Threads \|\s*(\d+)", text)
        print(f"     said: k call {index} at t0 {call['request']['t0']:g} s: wall {call['wall']:.1f} s, threads "
              f"{threads[:1]}, k {call['response']['values']['k_live']!r} +/- {s!r}; s against the arithmetic's "
              f"estimate {S_ESTIMATE:g}: {s / S_ESTIMATE:.3f}")
    walls = [c["wall"] for c in shape_calls + fem_calls]
    print(f"     said: the shape use's and meshfem's walls {min(walls):.1f}-{max(walls):.1f} s; the memory: Gate's U6 "
          f"sampler beside the smoke")
    print(f"\nthe whole check: {time.time() - started:.1f} s; work {work}")
    print("RESULT: " + ("PASS" if not failures else f"FAIL - {len(failures)}: {failures}"))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
