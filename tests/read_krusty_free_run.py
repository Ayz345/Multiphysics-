"""
Stage 8, M3-7 (C:/dev/stage8_measurements/m3/m3_7/M3_7_STATEMENT.md sections 4, 5 and 7): the READER of one run of
KRUSTY's free run, written by tests/run_krusty_free_run.py into <run folder> (driver.json, work/ with the engine's call
folders, saved/). Every judged line prints ok/FAIL with its numbers and its bound; every said figure is printed as said;
the record ends with the fixed SUMMARY block (Gate's F6) and "PASS <run>" or "FAIL <run>". Exit 1 on any FAIL.

  J0 the compile's plan; J1 the one start; J2 the wire; J3 the stamp and the shape's line; J4 the ledger (the one_clock
  row's R1a, its bound from each call's OWN request - its c, k, loss, dt); R1b in R01 and the smoke; J5 the volume mean
  and the published reactivity; J6 the kinetics in force; J7 the worker's code.
  Under a LIVE record (stage 9, M1-4a), J3 is M1-2f's C6 (the shape is live), J4 takes each call's own live largest
  fraction, and the LIVE section judges C1-C5, C7-C10 and K1-K9 (m1/m1_4/M1_4_STATEMENT_DRAFT.md section 6).
  Under a SEGMENTED record (stage 9, M1-4b), S1-S5 judge the segments stitched into the one run (read_segments), and
  every line above reads the stitched run and the calls the segment records name, never a glob of the work.

    .venv-engines/Scripts/python.exe -u tests/read_krusty_free_run.py <run folder> [<nu measure json>]
"""
import hashlib
import json
import math
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import g4fem  # noqa: E402
import g4wire  # noqa: E402
from g4meshfield import Mesh  # noqa: E402

EPS = 2.220446049250313e-16
IDENTITY_TOL = 1e-12
PROBES = {"z -6.25 cm": (0.050813, 0.021048, -0.0625), "mid (stage 9's)": (0.050813, 0.021048, 0.0),
          "z +6.25 cm": (0.050813, 0.021048, 0.0625)}          # M3-0 E, sealed
WORKTREE = ROOT   # J7's root: the tree holding this reader (Gate's SF5), C:/dev/m8m3_wt in the scratch worktree
FINGERPRINT_OF_RECORD = [393789563, 2237974375, 1695242470]

failures, verdicts = [], {}


def check(code, label, ok, said):
    print(f"  {'ok  ' if ok else 'FAIL'}  ({code}) {label}: {said}", flush=True)
    verdicts.setdefault(code, [0, 0])[0 if ok else 1] += 1
    if not ok:
        failures.append(f"({code}) {label}")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def table(pairs, kelvin):
    """stated_property's formula: linear between the stated points, refused outside."""
    for (k0, v0), (k1, v1) in zip(pairs, pairs[1:]):
        if k0 <= kelvin <= k1:
            return v0 + (v1 - v0) * (kelvin - k0) / (k1 - k0)
    raise ValueError(f"{kelvin} K is outside the table")


def table_max(pairs, low, high):
    """The table's largest value over [low, high] - at an end or at a stated point inside (linear pieces)."""
    return max([table(pairs, low), table(pairs, high)] + [v for k, v in pairs if low <= k <= high])


def read_calls(work, named=None):
    calls = []
    folders = (sorted(Path(work).glob("meshfem_*")) if named is None else       # a segmented run: the named alone
               [Path(work) / n for n in named if "/" not in n and n.startswith("meshfem_")])
    for folder in folders:
        asked = json.loads((folder / "request.json").read_text(encoding="utf-8"))
        answered = json.loads((folder / "response.json").read_text(encoding="utf-8"))
        wall = (folder / "response.json").stat().st_mtime - (folder / "request.json").stat().st_mtime
        calls.append({"folder": folder, "options": asked["options"], "request": asked["request"],
                      "response": answered, "wall": wall})
    return sorted(calls, key=lambda c: c["request"]["t0"])


class Faces:
    """The loss faces on the run's mesh: g4fem's film column sums and areas, and M3-3's one-point shares A_t/3 (the
    one_clock row's builder, parameterised by the run's own loss)."""

    def __init__(self, mesh, solid, loss):
        points = np.asarray(mesh.points, dtype=float)
        self.pairs, self.sigma, self.areas, self.shares = [], [], [], []
        self.row_sums = np.zeros(len(mesh.points))
        triangles_at = {}
        self.by_face = {}                           # M5 P-8: each face's nodes and their areas, for a stated law
        for name in loss["faces"]:
            nodes, areas, (f_r, f_c, f_v) = solid.face(name)
            self.by_face[name] = (np.asarray(nodes, dtype=int), np.asarray(areas, dtype=float)[nodes])
            columns = np.bincount(np.asarray(f_c, dtype=int), weights=np.asarray(f_v, dtype=float),
                                  minlength=len(mesh.points))
            self.row_sums += np.bincount(np.asarray(f_r, dtype=int), weights=np.asarray(f_v, dtype=float),
                                         minlength=len(mesh.points))
            one_point = np.zeros(len(mesh.points))
            for triangle in mesh.face_cells[name]:
                corners = [int(i) for i in triangle]
                p = points[corners]
                area = 0.5 * float(np.linalg.norm(np.cross(p[1] - p[0], p[2] - p[0])))
                for c in corners:
                    one_point[c] += area / 3.0
                    triangles_at[(name, c)] = triangles_at.get((name, c), 0) + 1
            for c in nodes:
                self.pairs.append((name, int(c)))
                self.sigma.append(float(columns[c]))
                self.areas.append(float(areas[c]))
                self.shares.append(float(one_point[c]))
        self.sigma, self.areas, self.shares = (np.array(v) for v in (self.sigma, self.areas, self.shares))
        self.nodes = np.array([c for _n, c in self.pairs], dtype=int)
        self.t_max = max(triangles_at.values())
        self.tau = IDENTITY_TOL * float(np.max(self.shares))
        self.area = math.fsum(self.areas)
        if "law" in loss:                           # M5 P-8: h per call and per face, made by law_h
            self.scale, self.h = None, None
        else:
            self.scale = loss["watts"] / (loss["at"] - loss["surroundings"])
            self.h = self.scale / self.area

    def law_h(self, loss, start):
        """The largest face h of a loss stated by its law at one call (M5 P-8), as the worker makes each face's:
        B / S + (A / S) (T_f^2 + Ta^2)(T_f + Ta), S this mesh's area of the loss faces and T_f the face's
        area-weighted mean of the call's START field (lagged one step). Used where the bounds take h."""
        a_law, b_law, ta = float(loss["law"]["A"]), float(loss["law"]["B"]), float(loss["surroundings"])
        start = np.asarray(start, dtype=float)
        largest = 0.0
        for nodes, weights in self.by_face.values():
            t_f = float(np.sum(weights * start[nodes])) / float(np.sum(weights))
            largest = max(largest, b_law / self.area + (a_law / self.area) * (t_f * t_f + ta * ta) * (t_f + ta))
        return largest


def operator_scales(mesh, solid, faces_named):
    op = solid.operator(exchanging=tuple(faces_named))
    g1 = np.abs(np.asarray(op.conductances(1.0), dtype=float))
    a, b = np.asarray(op._a, dtype=int), np.asarray(op._b, dtype=int)
    n = len(mesh.points)
    edges = {(min(i, j), max(i, j)) for i, j in zip(a.tolist(), b.tolist())}
    valence = np.zeros(n, dtype=int)
    for i, j in edges:
        valence[i] += 1
        valence[j] += 1
    per_node = np.bincount(a, weights=g1, minlength=n) + np.bincount(b, weights=g1, minlength=n)
    return op, 1 + int(valence.max()), per_node, float(np.sum(g1))


def probe_weights(mesh, point, face="outer"):
    """The point's value by g4fem's linear basis: the barycentric weights in the tetrahedron that holds it; outside
    the faceted mesh (a surface probe can lie beyond a chord), the nearest outer triangle's projection, clamped -
    the distance said. Returns (nodes, weights, distance)."""
    points = np.asarray(mesh.points, dtype=float)
    cells = np.asarray(mesh.cells, dtype=int)
    p = np.asarray(point, dtype=float)
    a = points[cells[:, 0]]
    m = np.stack([points[cells[:, 1]] - a, points[cells[:, 2]] - a, points[cells[:, 3]] - a], axis=2)
    lam = np.linalg.solve(m, (p - a)[:, :, None])[:, :, 0]
    full = np.concatenate([1.0 - lam.sum(axis=1, keepdims=True), lam], axis=1)
    inside = np.where(full.min(axis=1) >= -1e-12)[0]
    if len(inside):
        i = int(inside[0])
        return cells[i], full[i], 0.0
    best = None
    for triangle in mesh.face_cells[face]:
        t = points[[int(c) for c in triangle]]
        e0, e1 = t[1] - t[0], t[2] - t[0]
        normal = np.cross(e0, e1)
        normal /= np.linalg.norm(normal)
        q = p - np.dot(p - t[0], normal) * normal
        g = np.array([[e0 @ e0, e0 @ e1], [e0 @ e1, e1 @ e1]])
        u, v = np.linalg.solve(g, np.array([(q - t[0]) @ e0, (q - t[0]) @ e1]))
        w = np.clip(np.array([1 - u - v, u, v]), 0.0, None)
        w /= w.sum()
        distance = float(np.linalg.norm(p - w @ t))
        if best is None or distance < best[2]:
            best = (np.array([int(c) for c in triangle]), w, distance)
    return best


def inhour_root(rho, beta, lam, generation):
    """omega with rho = omega Lambda + sum beta_i omega / (omega + lambda_i), by bisection (positive rho)."""
    f = lambda w: w * generation + math.fsum(b * w / (w + l) for b, l in zip(beta, lam)) - rho  # noqa: E731
    lo, hi = 0.0, 1.0
    while f(hi) < 0:
        hi *= 2
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if f(mid) < 0 else (lo, mid)
    return 0.5 * (lo + hi)


# -- the run of record's LIVE lines (stage 9, M1-4a; m1/m1_4/M1_4_STATEMENT_DRAFT.md section 6) -----------------------
# Read only where driver.json holds "live": R01's records never reach them, and R01's lines are printed as they were.
K_REF, S_REF, T_REF, N_SIGMA = 1.025604, 0.000223, 294.0, 3.0      # S4_RECORD.md's reference; n = 3
W_ENTROPY, SIGMAS_ENTROPY = 5, 3.0                                 # the entropy rule's numbers: the reader's own copies
R01_SAID = {"peak": (4331.72, 460.0), "max fuel": (547.352975, 930.0), "mid probe": (546.172109, 915.0)}
PREFIXES = ("this call's ", "source entropy: ", "the active entropies' halves", "the source bank on the entropy mesh")


def live_door_sum(values, power):
    """C6 (b): the door's sum of a call's arrived live field times its power, against the power, within B6 = 2 eps P
    (1 + 4 eps) (M1-2f's row arithmetic section 1)."""
    import g4native
    total = math.fsum(f * power for f in g4native.normalised_shape(values))
    bound = 2 * EPS * power * (1 + 4 * EPS)
    return {"total": total, "bound": bound, "within": abs(total - power) <= bound}


def k9_verdict(rho_live, s_live, rho_pred, s_pred, k0_finding=False):
    """One named time's k check (Gate's (f), M1-4's section 6): the bound n sqrt(s_live^2 + s_pred^2). An informative
    point (bound < |rho_pred|) is JUDGED - within, ok; beyond, a FINDING - and an uninformative one is SAID, neither a
    pass nor a fail of the agreement. After a k_0 finding every line is marked."""
    bound = N_SIGMA * math.sqrt(s_live ** 2 + s_pred ** 2)
    miss = rho_live - rho_pred
    informative = bound < abs(rho_pred)
    numbers = (f"rho_live {rho_live * 1e5:+.4g} pcm +/- {s_live * 1e5:.3g}, rho_pred {rho_pred * 1e5:+.4g} pcm +/- "
               f"{s_pred * 1e5:.3g}, miss {miss * 1e5:+.4g} pcm, bound {bound * 1e5:.4g} pcm")
    if not informative:
        word, ok = f"uninformative: the bound exceeds |rho_pred|; {numbers}", True
    elif abs(miss) <= bound:
        word, ok = f"agrees within the bound; {numbers}", True
    else:
        word, ok = f"beyond the bound: a FINDING, its cause to be found; {numbers}", False
    return {"word": word, "judged": informative, "ok": ok, "bound": bound, "miss": miss,
            "mark": " - read after a k_0 FINDING" if k0_finding else ""}


def k9_own_prediction(block, dims, temperature):
    """K9's second reader of the prediction (the Reviewer's F5; Gate's 1bc6f0eb), never the app's feedback_at:
    rho_pred the fsum of J5's own terms, and s_pred the reader's own quadrature - each term's sigma (the block's
    sensitivities[name][1]) times its step from the block's start, the four in quadrature."""
    steps_k = {key: float(dims[key]) - float(block["start"][key]) for key in ("rmax", "rmin", "half_z")}
    steps_k["temperature"] = temperature - float(block["start"]["temperature"])
    sigma = math.sqrt(math.fsum((float(block["sensitivities"][key][1]) * steps_k[key]) ** 2 for key in steps_k))
    return math.fsum(reactivity_terms(block, dims, temperature).values()), sigma


def false_alarms(informative=6, entropy_calls=7, window=W_ENTROPY):
    """The chances the statement says before the run (Gate's 15:10 additions): a false FAIL among the informative k
    checks at 3 sigma, and a false "NOT flattened" over the k calls, each as if its points were independent."""
    inside = math.erf(SIGMAS_ENTROPY / math.sqrt(2.0))
    k9 = 1.0 - inside ** informative
    entropy = 1.0 - (inside ** window) ** entropy_calls
    words = (f"a false FAIL among {informative} informative k checks at 3 sigma: {100 * k9:.1f} % (they share k_0, so "
             f"they are correlated: an approximation); a false NOT flattened over {entropy_calls} k calls: "
             f"{100 * entropy:.1f} % (batch-to-batch correlation: an approximation)")
    return {"k9": k9, "entropy": entropy, "words": words}


def live_meshfem_fields(calls):
    """Each meshfem call's arrived live field, hydrated one call at a time (720 meshes held at once would be GBs)."""
    for call in calls:
        hydrated = g4wire.hydrate(call["request"], call["folder"])
        yield call, hydrated["mesh_fields"]["heat_source"]["Fuel"]["values"]


def judge_live(driver, out, calls, t, series, block, power, named=None):
    """The LIVE section: M1-2f's C1-C5 and C7-C10 over the whole run, and the k-check smoke's K1-K9 at its seven named
    times, with the agreement JUDGED at each informative one. The sealed checks' helpers are imported unchanged."""
    import statistics
    import check_openmc_live_cut_fuel as lv
    import g4follow
    import g4openmc_app
    import g4runfile
    from g4meshfield import MeshField
    live = driver["live"]
    facts = live["plan"]
    blocks = facts["blocks"]
    work, kwork = Path(live["shape"]["workdir"]), Path(live["k_check"]["workdir"])
    at = [float(x) for x in live["at"]]
    every = int(live["shape"]["every"])
    dt = float(calls[0]["request"]["t1"]) - float(calls[0]["request"]["t0"])
    steps = len(calls)
    reading = lv.read_calls if named is None else (lambda folder, prefix: read_named(driver["work"], named, folder,
                                                                                      prefix))
    shape_calls = [c for c in reading(work, "openmc") if lv.wants(c, "heat_source")]
    k_calls = reading(kwork, "openmc")
    sname = next(b for b, f in blocks.items() if "openmc" in b and "heat_source@Fuel" in f["ports"])
    kname = next(b for b, f in blocks.items() if "k_live" in f["ports"])
    fname = next(b for b in blocks if "meshfem" in b)
    geometry = json.loads((ROOT / "examples/engines/krusty_free_run_study.json").read_text(encoding="utf-8"))["model"]["geometry"]
    placed = {b[0]: b for b in g4openmc_app.bodies(geometry)}
    start = float(driver["t0"])
    s_conn = json.loads(Path(live["shape"]["config"]).read_text(encoding="utf-8"))
    k_conn = json.loads(Path(live["k_check"]["config"]).read_text(encoding="utf-8"))
    s_first, s_restart = int(s_conn["inactive"]), int(s_conn["restart"]["inactive"])
    k_first, k_restart = int(k_conn["inactive"]), int(k_conn["restart"]["inactive"])

    def handed_dims(before):
        dims = None
        for call in calls:
            if float(call["request"]["t0"]) < before:
                d = ((call["response"].get("coefficients") or {}).get("followed_dimensions") or {}).get("Fuel")
                dims = d if d is not None else dims
        return dims

    def ruled(dims):
        return {b[0]: b for b in g4openmc_app.bodies(
            g4follow.followed_config(geometry, {"followed_dimensions": {"Fuel": dims}}, lv.RULE)[0])}

    def built_whole(code, label, m, dims, log_t):
        r = ruled(dims)
        cells = {c.name: c for c in m.geometry.get_all_cells().values()}
        missing = sorted(set(r) - set(cells))
        astray = [n for n, b in r.items() if n in cells and not lv.body_zplanes(b) <= lv.cell_zplanes(cells[n])]
        radii, _planes = lv.fuel_surfaces(lv.fuel_cell(m))
        want = sorted([r["Fuel"][3][1], r["Fuel"][3][0]])
        lift = 2.0 * (r["Fuel"][3][2] - placed["Fuel"][3][2])
        moved = []
        for name, body in placed.items():
            if body[1] == "sphere":
                continue
            lo0, hi0 = body[2][2] - body[3][2], body[2][2] + body[3][2]
            lo1, hi1 = r[name][2][2] - r[name][3][2], r[name][2][2] + r[name][3][2]
            w = ((0.0, lift) if name == "Fuel" else (lift, lift) if name in lv.CARRIES
                 else (0.0, lift) if name in lv.STRETCHES else (0.0, 0.0))
            if abs((lo1 - lo0) - w[0]) > lv.MOTION_TOL or abs((hi1 - hi0) - w[1]) > lv.MOTION_TOL:
                moved.append((name, lo1 - lo0, hi1 - hi0, w))
        check(code, f"{label}: built WHOLE by S4's rule at the dimensions handed before t0 {log_t:g} s - every body a "
              f"cell, the planes the rule's as doubles, the Fuel's radii as handed, the motion to 1e-12 cm",
              not missing and not astray and set(want) <= set(radii) and not moved,
              f"bodies with no cell {missing or 'none'}; planes off {astray or 'none'}; radii {want} among {radii}; "
              f"lift {lift!r} cm; off the rule {moved or 'none'}")
        return r

    # C9 and K1, the one path (the plan's facts)
    check("C9", "the compile has no problems", facts["problems"] == [], f"{facts['problems']}")
    check("C9", "k_eff's one writer is the precompute OpenMC", len(facts["k_eff_writers"]) == 1
          and "once" in facts["k_eff_writers"][0].lower(), f"{facts['k_eff_writers']}")
    at_group = {b: next((i for i, g in enumerate(facts["groups"]) if b in g), None) for b in (sname, kname, fname)}
    check("C9", "the step's groups: both OpenMC blocks before meshfem's", None not in at_group.values()
          and at_group[sname] < at_group[fname] and at_group[kname] < at_group[fname], f"{facts['groups']}")
    lags = {b: blocks[b]["temperature_wires"] for b in (sname, kname)}
    check("C9", "both OpenMC uses' temperature wires carry lag 1",
          all(w and all(lag == 1 for _p, lag in w) for w in lags.values()), f"{lags}")
    check("K1", "the k-check block has k_live and k_live_sigma, and no wire leaves it",
          {"k_live", "k_live_sigma"} <= set(blocks[kname]["ports"]) and not blocks[kname]["wires_out"],
          f"ports {blocks[kname]['ports']}; wires out {blocks[kname]['wires_out']}")

    # C1 and K2, the cadences
    s_t0 = [float(c["request"]["t0"]) for c in shape_calls]
    s_expected = [k * every * dt for k in range(0, (steps - 1) // every + 1)]
    check("C1", f"the shape use's calls, every {every} steps", s_t0 == s_expected, f"{len(s_t0)} calls; t0 {s_t0[:4]}...")
    for name, calls_t, label in ((sname, s_t0, "C1"), (kname, at, "K2")):
        held = series.get(f"{name}.answered_at", [])
        expected = [max(c for c in calls_t if c <= float(x) + 1e-9) for x in t]
        check(label, f"{name}'s answered_at, sample by sample: the latest call at or before each sample's t",
              held == expected, f"{len(held)} samples" if held == expected else f"{held[:20]} against {expected[:20]}")
    k_t0 = [float(c["request"]["t0"]) for c in k_calls]
    check("K2", "the k-check's calls at its named times", k_t0 == at, f"t0 {k_t0}, at {at}")
    if len(k_calls) != len(at) or not shape_calls:
        check("K2", "the calls are the statement's", False, "the rest of the LIVE lines cannot be read")
        return
    k0, s0 = (float(k_calls[0]["response"]["values"][q]) for q in ("k_live", "k_live_sigma"))

    # K8, k_0 against S4, FIRST
    s_t = float(block["sensitivities"]["temperature"][0])
    handed0 = float(k_calls[0]["request"]["inputs"]["temperature"]["Fuel"])
    k_expected = 1.0 / (1.0 / K_REF - s_t * (handed0 - T_REF))
    bound0 = N_SIGMA * math.sqrt(s0 ** 2 + S_REF ** 2)
    k0_finding = not abs(k0 - k_expected) <= bound0
    check("K8", "k_0 against S4's reference at 3 sigma: beyond is a FINDING before any later point is read",
          not k0_finding, f"k_0 {k0!r} +/- {s0!r} against {k_expected!r} (S4's {K_REF} +/- {S_REF} at {T_REF:g} K "
          f"moved by {handed0 - T_REF:+g} K); |difference| {abs(k0 - k_expected):.3g} against {bound0:.3g}")

    # C2/C5/C3/C4/C7 for the shape calls, K3/K4/K5/K6 for the k calls
    log = {b: blocks[b]["log_lines"] for b in (sname, kname)}
    for label, group, name, code_lag in (("shape", shape_calls, sname, "C2"), ("k", k_calls, kname, "K5")):
        for index, call in enumerate(group, start=1):
            t_call = float(call["request"]["t0"])
            handed = float(call["request"]["inputs"]["temperature"]["Fuel"])
            if index == 1:
                check(code_lag, f"{label} call 1 is handed the start, as a double", handed == start,
                      f"handed {handed!r}, start {start!r}")
                continue
            before = next(c for c in calls if float(c["request"]["t0"]) == t_call - dt)
            mean = MeshField.from_dict(g4wire.hydrate(before["response"], before["folder"])
                                       ["mesh_fields"]["temperature"]["Fuel"]).reduce()
            named = [l for l in log[name] if l.startswith(f"t {t_call:g} s:") and "temperature@Fuel" in l
                     and "handed one macro step late" in l]
            check(code_lag, f"{label} call {index} (t0 {t_call:g} s) is handed meshfem's volume mean of t0 = "
                  f"{t_call - dt:g} s, as a double, its log naming it", handed == mean and len(named) == 1
                  and f"answer of t0 = {t_call - dt:g} s" in named[0], f"handed {handed!r}, reduced {mean!r}")
    s_models, k_models = [], []
    for label, group, models, inactive, restarted in (
            ("shape", shape_calls, s_models, s_first, s_restart), ("k", k_calls, k_models, k_first, k_restart)):
        prev_state = None
        for index, call in enumerate(group, start=1):
            m, estimators, points = lv.built(call)
            models.append((m, estimators, points))
            handed = float(call["request"]["inputs"]["temperature"]["Fuel"])
            cell = lv.fuel_cell(m)
            method = (m.settings.temperature or {}).get("method")
            said_points = [l for l in call["response"].get("log", []) if "interpolat" in l]
            check("C5" if label == "shape" else "K5", f"{label} call {index}: the Fuel at its handed temperature as a "
                  f"double; interpolation; the library's points said", float(cell.temperature) == handed
                  and method == "interpolation" and len(said_points) == 1 and "250-2500 K" in said_points[0],
                  f"cell {cell.temperature!r}, handed {handed!r}; {method!r}")
            code = "C3" if label == "shape" else "K4"
            if index == 1:
                check(code, f"{label} call 1: inactive {inactive} from the model's own source",
                      int(m.settings.inactive) == inactive
                      and not any(type(s).__name__ == "FileSource" for s in m.settings.source),
                      f"inactive {m.settings.inactive}")
            else:
                written = re.findall(r'<source type="file"[^>]*file="([^"]+)"',
                                     (call["folder"] / "model.xml").read_text(encoding="utf-8"))
                bank = lv.windows(written[0]) if len(written) == 1 else None
                digest = lv.g4native._digest_hex((prev_state or {}).get("sha256") or [])
                carried = (call["request"].get("state") or {}).get("source")
                check(code, f"{label} call {index}: restarted from call {index - 1}'s bank by its digest, inactive "
                      f"{restarted}", carried == prev_state and bank is not None and bank.is_file()
                      and lv.sha256(bank) == digest and int(m.settings.inactive) == restarted,
                      f"digest {digest[:16]}...; inactive {m.settings.inactive}")
                dims = handed_dims(float(call["request"]["t0"]))
                if dims is None:
                    check("C4" if label == "shape" else "K5", f"{label} call {index}: dimensions handed before it",
                          False, "none")
                else:
                    built_whole("C4" if label == "shape" else "K5", f"{label} call {index}", m, dims,
                                float(call["request"]["t0"]))
            prev_state = (call["response"].get("state") or {}).get("source")
            if label == "shape":
                covered = [l for l in call["response"].get("log", [])
                           if l.startswith("heat_source in Fuel: the mesh tally holds")]
                share = float(re.search(r"holds (\S+) of", covered[0]).group(1)) if len(covered) == 1 else None
                forms = {nm or f"id {tid}": est for (tid, nm), est in estimators.items()
                         if nm == g4openmc_app.mesh_tally_name("Fuel", "heat_source") or tid == 2}
                check("C7", f"shape call {index}: the coverage at least 0.999, both estimators tracklength",
                      share is not None and share >= 0.999 and len(forms) == 2 and set(forms.values()) == {"tracklength"},
                      f"{share!r}; {forms}")
    k_digests = {lv.g4native._digest_hex(((c["response"].get("state") or {}).get("source") or {}).get("sha256") or [])
                 for c in k_calls}
    s_digests = {lv.g4native._digest_hex(((c["response"].get("state") or {}).get("source") or {}).get("sha256") or [])
                 for c in shape_calls}
    check("K4", "the two uses' banks are their own: no digest shared, each in its own workdir", not (k_digests & s_digests)
          and all((kwork / "restart_banks" / f"{d}.h5").is_file() for d in k_digests)
          and all((work / "restart_banks" / f"{d}.h5").is_file() for d in s_digests),
          f"{len(k_digests)} k banks, {len(s_digests)} shape banks")

    # K3, the seeds
    seeds = [(c["response"].get("provenance") or {}).get("seed") for c in k_calls]
    base = int(k_conn["seed"])
    check("K3", "each k call's provenance seed: the connection's plus its place in at; pairwise distinct",
          seeds == [str(base + n) for n in range(len(at))] and len(set(seeds)) == len(seeds), f"{seeds}")
    lines = [l for l in log[kname] if l.startswith("seed ")]
    check("K3", "each k call says its seed once", lines == [f"seed {base + n}: the connection's {base} + call {n} "
                                                            f"(seed_per_call)" for n in range(len(at))], f"{lines[:3]}...")
    shape_seeds = sorted({(c["response"].get("provenance") or {}).get("seed") for c in shape_calls})
    check("K3", "the shape use keeps its one seed and says none", shape_seeds == [str(base)]
          and not [l for l in log[sname] if l.startswith("seed ")], f"{shape_seeds}")

    # K6, the source's convergence, and its pin on the shape use
    mesh_box = k_conn["entropy_mesh"]
    import h5py
    for index, call in enumerate(k_calls, start=1):
        inactive = k_first if index == 1 else k_restart
        found = [[l for l in call["response"].get("log", []) if l.startswith(p)] for p in PREFIXES]
        if not all(len(f) == 1 for f in found):
            check("K6", f"k call {index}: the four entropy lines, once each", False, f"{[len(f) for f in found]}")
            continue
        series_line, rule_line, _halves, sites_line = (f[0] for f in found)
        said = [float(v) for v in re.findall(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?", series_line.split(":", 1)[1])]
        window = [(int(b), float(h)) for b, h in re.findall(r"(\d+): ([^,]+)",
                                                            re.search(r"batches \((.*?)\) against", rule_line).group(1))]
        low, high = (float(v) for v in re.search(r"= \[([^,]+), ([^\]]+)\]", rule_line).groups())
        m_a, s_a, n_a = re.search(r"\(m_a ([^,]+), s_a ([^,]+), (\d+) active\)", rule_line).groups()
        m_a, s_a = float(m_a), float(s_a)
        flat = rule_line.endswith("flattened by its last inactive batch") and "NOT flattened" not in rule_line
        mine = all(m_a - SIGMAS_ENTROPY * s_a <= h <= m_a + SIGMAS_ENTROPY * s_a for _b, h in window)
        point = next(iter(call["folder"].glob("statepoint.*.h5")))
        with h5py.File(point, "r") as f:
            entropy = [float(h) for h in f["entropy"][()]]
            r = f["source_bank"][()]["r"]
            sites = list(zip(r["x"].tolist(), r["y"].tolist(), r["z"].tolist()))
        active = entropy[inactive:]
        check("K6", f"k call {index}: the four lines; the verdict recomputed with the reader's own 5 and 3; m_a and "
              f"s_a the statepoint's to 1e-12", len(window) == W_ENTROPY and said == entropy[:inactive]
              and (low, high) == (m_a - SIGMAS_ENTROPY * s_a, m_a + SIGMAS_ENTROPY * s_a) and flat == mine
              and abs(m_a - statistics.fmean(active)) <= 1e-12 * abs(m_a)
              and abs(s_a - statistics.stdev(active)) <= 1e-12 * abs(s_a) and int(n_a) == len(active),
              f"{'flattened' if flat else 'NOT flattened'}; band [{low!r}, {high!r}]")
        outside = [s for s in sites if any(not lo <= v <= hi for v, lo, hi in
                                           zip(s, mesh_box["lower_left"], mesh_box["upper_right"]))]
        m = k_models[index - 1][0]
        fuel = placed["Fuel"] if index == 1 else ruled(handed_dims(float(call["request"]["t0"])))["Fuel"]
        rmax, zlo, zhi = fuel[3][0], fuel[2][2] - fuel[3][2], fuel[2][2] + fuel[3][2]
        lo_b, hi_b = mesh_box["lower_left"], mesh_box["upper_right"]
        margins = {"-x": -rmax - lo_b[0], "+x": hi_b[0] - rmax, "-y": -rmax - lo_b[1], "+y": hi_b[1] - rmax,
                   "-z": zlo - lo_b[2], "+z": hi_b[2] - zhi}
        check("K6", f"k call {index}: every source site and the built Fuel inside the entropy mesh's box",
              not outside and all(v > 0.0 for v in margins.values()),
              f"{len(sites)} sites, {len(outside)} outside; margins (cm) "
              + ", ".join(f"{k} {v:.6g}" for k, v in margins.items()))
        print(f"     said (K6): k call {index}: {rule_line.rsplit(': ', 1)[-1] if flat else 'NOT flattened'}; "
              f"{sites_line}")
    leaked = [l for c in shape_calls for l in c["response"].get("log", []) if l.startswith(PREFIXES)]
    check("K6", "the shape use states no mesh: none of its calls says an entropy line", not leaked, f"{leaked[:2]}")

    # K7, k_live is its own quantity
    k_series = {q: series.get(f"{kname}.{q}", []) for q in ("k_live", "k_live_sigma")}
    by_t0 = {float(c["request"]["t0"]): c for c in k_calls}
    held_k = series.get(f"{kname}.answered_at", [])
    want = {q: [float(by_t0[x]["response"]["values"][q]) for x in held_k] for q in k_series}
    check("K7", "k_live and k_live_sigma hold, at every sample, the call answered_at names", k_series == want,
          f"{len(held_k)} samples")
    for index, call in enumerate(k_calls, start=1):
        with h5py.File(next(iter(call["folder"].glob("statepoint.*.h5"))), "r") as f:
            k_sp = [float(v) for v in f["k_combined"][()]]
        values = call["response"]["values"]
        check("K7", f"k call {index}: the answer is its statepoint's combined k and std dev, as the same double",
              [float(values["k_live"]), float(values["k_live_sigma"])] == k_sp[:2], f"{values['k_live']!r}")

    # C6 (c) is judged with J3's place; C8 the plan's words; C10 the saved run reopened
    shape_words = [n for n in facts["notes"] if "its shape live from" in n]
    label_words = [n for n in facts["notes"] if "tally normalisation, not the power" in n]
    check("C8", "the plan says where the number and the shape come from, and labels OpenMC's own scalar",
          len(shape_words) == 1 and len(label_words) == 1, f"{shape_words}; {label_words}")
    reopened = {k: [] for k in (f"{sname}.answered_at", f"{kname}.answered_at", f"{kname}.k_live",
                                f"{kname}.k_live_sigma")}
    for folder in ([s["saved"]["folder"] for s in driver["segments"]] if "segments" in driver else [driver["saved"]]):
        back = g4runfile.load(str(Path(folder)))            # segments' saved runs stitched by the boundary rule
        for k in reopened:
            reopened[k] = reopened[k][:-1] + list(back.series(k))
    check("C10", "the saved run reopens the shape's and the k-check's answered_at and k_live's series, value for value",
          all(reopened[k] == series.get(k) for k in reopened), f"{[len(v) for v in reopened.values()]} samples")

    # K9, the agreement JUDGED at each informative named time
    fa = false_alarms(informative=len(at) - 1, entropy_calls=len(at), window=W_ENTROPY)
    print(f"     said (K9): before the run, {fa['words']}")
    import g4domain
    for index, call in enumerate(k_calls[1:], start=2):
        dims = handed_dims(float(call["request"]["t0"]))
        handed = float(call["request"]["inputs"]["temperature"]["Fuel"])
        r = ruled(dims)
        handed_cm = {key: float(dims[key]) for key in ("rmax", "rmin", "half_z")}
        built_cm = dict(zip(("rmax", "rmin", "half_z"), (float(v) for v in r["Fuel"][3][:3])))
        mark = " - read after a k_0 FINDING" if k0_finding else ""
        check("K9", f"k call {index} (t0 {float(call['request']['t0']):g} s): the state handed, the ruled Fuel's "
              f"dimensions the handed ones as doubles, in the block's unit{mark}",
              built_cm == handed_cm and block.get("unit") == g4follow.FOLLOWED_UNIT, f"{handed_cm}")
        terms, s_pred = g4domain.feedback_at(block, dict(handed_cm, temperature=handed))
        rho_pred = math.fsum(terms.values())
        k, s = (float(call["response"]["values"][q]) for q in ("k_live", "k_live_sigma"))
        rho_live = 1.0 / k0 - 1.0 / k
        s_live = math.sqrt((s0 / k0 ** 2) ** 2 + (s / k ** 2) ** 2)
        verdict = k9_verdict(rho_live, s_live, rho_pred, s_pred, k0_finding)
        app = g4domain.k_check(k0, s0, k, s, rho_pred, s_pred)
        same = all(abs(a - b) <= 1e-15 * max(abs(a), abs(b)) for a, b in
                   ((app["rho_live"], rho_live), (app["sigma_live"], s_live), (app["bound"], verdict["bound"])))
        check("K9", f"k call {index}: the app's rho_live, sigma and bound against the reader's own, to 1e-15{mark}",
              same, f"{app['rho_live']!r} / {rho_live!r}")
        rho_own, s_own = k9_own_prediction(block, handed_cm, handed)
        for name, app_value, own, how in (("rho_pred", rho_pred, rho_own, "the fsum of J5's terms"),
                                          ("s_pred", s_pred, s_own, "its quadrature of the block's sigmas")):
            check("K9", f"k call {index}: the app's {name} (feedback_at) against the reader's own, {how}, "
                  f"to 1e-15{mark}", abs(app_value - own) <= 1e-15 * max(abs(app_value), abs(own)),
                  f"{app_value!r} / {own!r}")
        if verdict["judged"]:
            check("K9", f"k call {index} (t0 {float(call['request']['t0']):g} s): JUDGED - {verdict['word']}{mark}",
                  verdict["ok"], f"k {k!r} +/- {s!r}")
        else:
            print(f"     said (K9): k call {index} (t0 {float(call['request']['t0']):g} s): {verdict['word']}{mark}")

    # SAID: against R01, the walls, the sigmas
    peak = max(range(len(power)), key=lambda i: power[i])
    print(f"     said, against R01: the peak {power[peak]:.6g} W at {t[peak]:g} s - R01's {R01_SAID['peak'][0]} W at "
          f"{R01_SAID['peak'][1]:g} s: {power[peak] - R01_SAID['peak'][0]:+.6g} W, {t[peak] - R01_SAID['peak'][1]:+g} s "
          f"(R13's bound beside it: -0.19 % on the peak)")
    for label, group in (("shape", shape_calls), ("k", k_calls)):
        walls = [c["wall"] for c in group]
        print(f"     said: the {label} calls' walls {min(walls):.1f}-{max(walls):.1f} s, {math.fsum(walls):.1f} s in all")
    for index, call in enumerate(k_calls, start=1):
        values = call["response"]["values"]
        print(f"     said: k call {index} at t0 {float(call['request']['t0']):g} s: k {values['k_live']!r} +/- "
              f"{values['k_live_sigma']!r} (against the estimate 6.4e-5: {float(values['k_live_sigma']) / 6.4e-5:.3f})")


def segment_call_folders(work):
    """The call folders on disk under the one work, relative to it, by the driver's rule (a folder holding a
    request.json or a stand-in's call.json, outside restart_banks, not inside another call's folder). Listed only to
    COUNT the ones no record names; never read (Gate's (C))."""
    import g4native
    work = Path(work)
    found = set()
    for name in ("request.json", "call.json"):
        for path in work.rglob(name):
            folder = path.parent.relative_to(work)
            if folder.parts and g4native.RESTART_BANKS not in folder.parts:
                found.add(folder.as_posix())
    return {f for f in found if not any(f.startswith(other + "/") for other in found)}


def same_double(a, b):
    return a == b or (isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b))


def handed_dimensions(response, body):
    """J5: the dimensions a held meshfem answer hands for the body (its followed_dimensions), or None."""
    return (response.get("coefficients") or {}).get("followed_dimensions", {}).get(body)


def reactivity_terms(block, dims, temperature):
    """J5: the block's terms at the dimensions in force and the engine temperature - each sensitivity times its step
    from the block's start."""
    steps_k = {key: float(dims[key]) - float(block["start"][key]) for key in ("rmax", "rmin", "half_z")}
    steps_k["temperature"] = temperature - float(block["start"]["temperature"])
    return {key: float(block["sensitivities"][key][0]) * steps_k[key] for key in steps_k}


def path_value(path, t):
    """M5 P-4 (a2): a stated reactivity_external_path's value at t, by the domain's own rule (g4domain.py
    PointKinetics._external): piecewise linear, held at the first and the last rho outside the span."""
    points = [(float(a), float(b)) for a, b in path]
    t = float(t)
    if t <= points[0][0]:
        return points[0][1]
    if t >= points[-1][0]:
        return points[-1][1]
    for (t0, r0), (t1, r1) in zip(points, points[1:]):
        if t <= t1:
            return r0 + (r1 - r0) * (t - t0) / (t1 - t0)
    return points[-1][1]


def published_reactivity(terms, ext):
    """J5: the published reactivity, ext + the terms (pcm), and its bound eps (10 sum|t| + 4|ext|) x 1e5."""
    return ((ext + math.fsum(terms.values())) * 1e5,
            EPS * (10 * math.fsum(abs(v) for v in terms.values()) + 4 * abs(ext)) * 1e5)


def read_segments(out):
    """A segmented run (stage 9, M1-4b) stitched into the one run: {t, series, log_lines, calls, unread, checks}, each
    check [code, label, ok, said].

    S1 each segment WHOLE: its restart and record are there and are its line's sha256 (Gate's (B)). A segment not
    whole is a FAIL by name, and neither it nor any segment after it is stitched. S2 each record states the compile's
    whole clock and the end set for it (Gate's (3b)), and its samples run from the one to the other.
    S3 THE BOUNDARY (Gate's word 2): the sample at a boundary is REPEATED - the earlier segment's last and the later
    one's first. The stitch takes the LATER one. The earlier one is judged and dropped: the state (model's names) equal
    as doubles, and every port of an engine NOT called at the boundary equal as doubles; an engine is called there
    when it has no answered_at (every step) or its answered_at in the later sample is the boundary. A name that differs
    is a FAIL naming the name and the t. The one model name that is not state (Gate's ruling of 26 Oct 22:05, R-a..R-d;
    step B try 4): model.reactivity@<body>, the point kinetics' PUBLISHES (g4domain 1325) - ext + the block's terms at
    the temperature handed, so the earlier sample, taken before the calls at the boundary, holds it from before them.
    When the ONE engine recording temperature@<body> is called there, the later reactivity is taken like that engine's
    ports; the dropped one is judged by J5's rule at its own sample's temperature and the dimensions the earlier
    segments' meshfem calls handed, within J5's eps; both reactivities and both temperatures are said. Otherwise it
    is judged equal as doubles, as the state is.
    S4 the calls: only the ones the records name, in their order (Gate's (C)); each under the one work, there, and named
    once. The call folders on disk that no record names are counted and left unread: a lost sitting's or a set-aside
    segment's, and a FAIL with neither. S5 the run whole: every segment of the clock stitched, none running."""
    out = Path(out)
    driven = json.loads((out / "driver.json").read_text(encoding="utf-8"))
    work = Path(driven["work"])
    checks = []

    def judge(code, label, ok, said):
        checks.append([code, label, bool(ok), said])

    t, series, log_lines, calls, previous, stitched = [], {}, {}, [], None, []
    for line in driven["segments"]:
        k = line["k"]
        problems = []
        for key in ("restart", "record"):
            path = out / line[key]
            if not path.is_file():
                problems.append(f"its {key} {line[key]} is not there")
            elif sha256(path) != line[f"{key}_sha256"]:
                problems.append(f"its {key} {line[key]} is sha256 {sha256(path)[:16]}, its line's "
                                f"{line[key + '_sha256'][:16]}")
        judge("S1", f"segment {k} whole: its restart and record there, each its line's sha256", not problems,
              "; ".join(problems) if problems else f"{line['restart_sha256'][:16]}, {line['record_sha256'][:16]}")
        if problems:
            judge("S1", f"segment {k} is not whole: it and the segments after it are not stitched", False,
                  f"the stitch ends at t {t[-1] if t else None}; not stitched "
                  f"{[s['k'] for s in driven['segments'] if s['k'] >= k]}")
            break
        record = json.loads((out / line["record"]).read_text(encoding="utf-8"))
        clock, own = record["clock"]["whole"], record["clock"]["segment"]
        judge("S2", f"segment {k} states the whole clock and its own end, its samples from one to the other",
              clock == driven["clock"] and own == line["t"] and record["t"][0] == own[0] and record["t"][-1] == own[1],
              f"whole {clock}, its own {own}, samples t {record['t'][0]!r}-{record['t'][-1]!r}")
        if previous is None:
            t = list(record["t"])
            series = {name: list(values) for name, values in record["series"].items()}
        else:
            boundary = own[0]
            judge("S3", f"the boundary at t {boundary:g} s: the sample repeated, the same names recorded",
                  t[-1] == boundary == record["t"][0] and sorted(series) == sorted(record["series"]),
                  f"earlier ends {t[-1]!r}, later starts {record['t'][0]!r}; names {len(series)} and "
                  f"{len(record['series'])}")
            def called(engine):
                answered = record["series"].get(f"{engine}.answered_at")
                return answered is None or answered[0] == boundary

            state, ports, taken, published = [], [], [], []
            for name in sorted(record["series"]):
                if name not in series:
                    continue
                end, start = series[name][-1], record["series"][name][0]
                if name.startswith("model.reactivity@"):
                    body = name.split("@", 1)[1]
                    hands = [n for n in record["series"]
                             if n.startswith("engine") and n.endswith(f".temperature@{body}")]
                    if len(hands) == 1 and called(hands[0].split(".")[0]):
                        published.append((name, body, hands[0], end, start))
                        continue
                if name.startswith("model"):
                    if not same_double(end, start):
                        state.append(f"{name} at t {boundary:g}: {end!r} against {start!r}")
                    continue
                if called(name.split(".")[0]):
                    taken.append(name)
                elif not same_double(end, start):
                    ports.append(f"{name} at t {boundary:g}: {end!r} against {start!r}")
            judge("S3", f"the boundary at t {boundary:g} s: the state equal in both samples, as doubles", not state,
                  "; ".join(state[:6]) if state else
                  f"{sum(1 for n in record['series'] if n.startswith('model')) - len(published)} names")
            for name, body, hand, end, start in published:
                block = json.loads(Path(driven["block"]).read_text(encoding="utf-8"))
                dims = None                       # J5's: in force at the earlier sample, the last its calls handed
                for held in read_calls(work, calls):
                    handed = handed_dimensions(held["response"], body)
                    if handed is not None:
                        dims = handed
                temp_end, temp_start = series[hand][-1], record["series"][hand][0]
                both = f"{name} {end!r} then {start!r}; {hand} {temp_end!r} then {temp_start!r}"
                if dims is None:
                    judge("S3", f"the boundary at t {boundary:g} s: the dropped {name} by J5's rule", False,
                          f"no dimensions handed by the earlier segments' meshfem calls; {both}")
                    continue
                expected, bound = published_reactivity(reactivity_terms(block, dims, temp_end),
                                                       float(driven["reactivity_external"]))
                judge("S3", f"the boundary at t {boundary:g} s: the dropped {name} is J5's rule at its own sample's "
                      f"temperature, within J5's eps; the later one taken ({hand.split('.')[0]} called there)",
                      abs(end - expected) <= bound, f"{both}; J5's rule at the earlier {expected!r}, |d| "
                      f"{abs(end - expected):.3e} <= {bound:.3e}")
            judge("S3", f"the boundary at t {boundary:g} s: every port of an engine not called there equal, as doubles",
                  not ports, "; ".join(ports[:6]) if ports else
                  f"the later sample taken for the {len(taken)} names of the engines called there")
            t = t[:-1] + list(record["t"])
            for name, values in record["series"].items():
                series[name] = series.get(name, [])[:-1] + list(values)
        for name, lines in record["log_lines"].items():
            log_lines.setdefault(name, []).extend(lines)
        judge("S4", f"segment {k}'s record names its line's calls", record["calls"] == line["calls"],
              f"{len(line['calls'])} calls")
        calls.extend(line["calls"])
        stitched.append(k)
        previous = record

    root = work.resolve()
    astray = [n for n in calls if not (work / n).resolve().is_relative_to(root)
              or not any((work / n / f).is_file() for f in ("request.json", "call.json"))]
    once = len(set(calls)) == len(calls)
    judge("S4", "every named call under the one work, there, and named once", not astray and once,
          f"{len(calls)} calls under {work}" if not astray and once
          else f"astray or missing {astray[:6]}; named twice {len(calls) - len(set(calls))}")
    unread = sorted(segment_call_folders(work) - set(calls))
    lost = [e["segment"] for e in driven.get("lost", [])]
    aside = [e["segment"] for e in driven.get("not_whole", [])]
    judge("S4", "the call folders on disk that no record names, left unread",
          not unread or bool(lost or aside or driven.get("failed")),
          f"{len(unread)} unread; segments lost {lost}, set aside {aside}, failed "
          f"{[e['segment'] for e in driven.get('failed', [])]}")
    ends = driven.get("ends") or []
    judge("S5", "the run whole: every segment of the clock stitched, none running",
          len(stitched) == len(ends) and driven.get("running") is None and bool(t) and t[-1] == (ends or [None])[-1],
          f"{len(stitched)} of {len(ends)} segments; t {t[0] if t else None}-{t[-1] if t else None}; running "
          f"{driven.get('running')}")
    return {"t": t, "series": series, "log_lines": log_lines, "calls": calls, "unread": unread, "checks": checks}


def read_named(work, named, folder, prefix):
    """check_openmc_live_cut_fuel.read_calls's reading, of the calls a segmented run's records name alone, in `folder`
    under the one work (Gate's (C)): a lost sitting's folders on disk are never read."""
    under = Path(folder).relative_to(Path(work)).as_posix()
    calls = []
    for name in named:
        at = Path(work) / name
        if Path(name).parent.as_posix() != under or not at.name.startswith(f"{prefix}_") \
                or not (at / "response.json").exists():
            continue
        payload = json.loads((at / "request.json").read_text(encoding="utf-8"))
        asked = g4wire.hydrate(payload["request"], at)
        answered = g4wire.hydrate(json.loads((at / "response.json").read_text(encoding="utf-8")), at)
        wall = (at / "response.json").stat().st_mtime - (at / "request.json").stat().st_mtime
        calls.append({"folder": at, "request": asked, "response": answered, "wall": wall})
    return sorted(calls, key=lambda c: c["request"]["t0"])


def worker_in_tree(argv1, g4native, tree):
    """J7: the worker ran the driver's g4native.py (its argv[1] that file), and the file lies IN the tree - under it by
    Path.is_relative_to on the resolved paths (the Reviewer's F4; Gate's 1bc6f0eb), so a sibling folder whose name
    extends the tree's (<tree>_old, <tree>2) is not in it. Windows paths compare without case, as the string test
    did."""
    g4native = Path(g4native).resolve()
    return Path(argv1).resolve() == g4native and g4native.is_relative_to(Path(tree).resolve())


def worker_script(argv):
    """The worker's script in a recorded argv: the FIRST item after the interpreter that is not an option (does not
    start with "-"), so [python, script] and, since piece 8, [python, "-B", script] both name it (Gate's F-1 ruling);
    None if the record holds no such item."""
    return next((item for item in list(argv)[1:] if not str(item).startswith("-")), None)


def worker_ran_the_tree(worker, tree):
    """J7's predicate: the recorded argv names a script, and that script is the driver's g4native.py in the tree."""
    script = worker_script(worker["argv"])
    return script is not None and worker_in_tree(script, worker["g4native"], tree)


def main():
    out = Path(sys.argv[1]).resolve()
    nu = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")) if len(sys.argv) > 2 else None
    driver = json.loads((out / "driver.json").read_text(encoding="utf-8"))
    run_id = driver["run"]
    live_run = driver.get("live")
    print(f"== THE READER, M3-7 {run_id}: {out}", flush=True)
    segmented, named = "segments" in driver, None
    if segmented:                                   # M1-4b: the run stitched from its segments, and the named calls
        stitched = read_segments(out)
        for code, label, ok, said in stitched["checks"]:
            check(code, label, ok, said)
        if not driver["segments"]:
            print(f"FAIL {run_id}")
            return 1
        first_seg, last_seg = driver["segments"][0]["saved"], driver["segments"][-1]["saved"]
        driver = dict(driver, t=stitched["t"], series=stitched["series"], plan=first_seg["plan"],
                      start_notes=first_seg["start_notes"], coefficients=last_seg["coefficients"])
        if live_run:
            blocks = {name: dict(facts, log_lines=stitched["log_lines"].get(name, []))
                      for name, facts in first_seg["live_plan"]["blocks"].items()}
            live_run = driver["live"] = dict(live_run, plan=dict(first_seg["live_plan"], blocks=blocks))
        named = stitched["calls"]
    calls = read_calls(driver["work"], named)
    t, series = driver["t"], driver["series"]
    power, rho_rec, n_rec = series["model.heat_source@Fuel"], series["model.reactivity@Fuel"], series["model:Fuel:n"]
    engine_key = next(k for k in series if k.startswith("engine") and k.endswith("temperature@Fuel"))
    means = series[engine_key]
    first = calls[0]
    dt = float(first["request"]["t1"]) - float(first["request"]["t0"])
    steps = int(round((t[-1] - t[0]) / dt))
    every = int(first["options"]["expand_every"])
    loss = first["options"]["loss"]
    t0_run = float(driver["t0"])
    c_table, k_table = first["options"]["specific_heat"], first["options"]["conductivity"]
    shape_stated = first["options"]["heat_shape"]
    if live_run:                                # the shape is OpenMC's, live: no stated file, its fraction per call
        shape, fractions_max, stamp = None, None, None
    else:
        shape = json.loads(Path(shape_stated["path"] if Path(shape_stated["path"]).is_absolute()
                                else ROOT / shape_stated["path"]).read_text(encoding="utf-8"))
        fractions_max = max(shape["fractions"])
        stamp = [int(v) for v in shape["fingerprint"]]

    # J0 the plan (the driver's facts), and the clock
    plan = driver["plan"]
    check("J0", "the plan's domains: point kinetics on Fuel alone", plan["domains"] == [["PointKinetics", ["Fuel"]]],
          f"{plan['domains']}")
    if live_run:
        kinds = sorted(":".join(e.split(":")[:3]) for e in plan["engines"])
        check("J0", "the plan's engines: the kinetics table, meshfem and the two live OpenMC uses",
              kinds == ["engine:meshfem:per_step", "engine:openmc:per_step", "engine:openmc:per_step",
                        "engine:openmc:precompute"], f"{plan['engines']}")
    else:
        check("J0", "the plan's engines: the kinetics table and meshfem",
              sorted(plan["engines"]) == ["engine:meshfem:per_step", "engine:openmc:precompute"], f"{plan['engines']}")
    check("J0", "series_for's rule: ONE recorded producer of temperature@Fuel", len(plan["producers"]) == 1,
          f"{plan['producers']}")
    check("J0", "the clock: one call a step, a sample a step and the start's",
          len(calls) == steps and len(t) == steps + 1, f"{len(calls)} calls, {len(t)} samples, dt {dt:g} s")

    # J1 the one start
    asked1 = first["request"]
    region = next(r for r in asked1["regions"] if r["name"] == "Fuel")
    check("J1", "the compile passed the three start places", plan["problems"] == [], f"problems {plan['problems']}")
    check("J1", f"call 1 carries no temperatures, its region at the run's T0 {t0_run} K and 17.34 g/cm3 exactly",
          ((asked1.get("state") or {}).get("regions") or {}).get("Fuel") is None
          and region["temperature"] == t0_run and region["density"] == 17.34,
          f"state {asked1.get('state')!r}, temperature {region['temperature']!r}, density {region['density']!r} "
          f"(g/cm3, the request's unit)")

    # J2 the wire (the row's R0; sample i holds call i+1's answer, sample N repeats call N's)
    worst = [i for i, c in enumerate(calls, start=1)
             if float(c["request"]["inputs"]["heat_source"]["Fuel"]) != power[i - 1]]
    check("J2", "call n's request heat_source is the recorded power at sample n-1, as doubles", not worst,
          f"differing at calls {worst[:10]}" if worst else f"{len(calls)} pairs equal")
    carried = [i + 1 for i in range(1, len(calls)) if calls[i]["request"]["state"]["regions"]["Fuel"]
               != calls[i - 1]["response"]["state"]["regions"]["Fuel"]]
    check("J2", "call n+1's carried state is call n's answered state, value for value", not carried,
          f"differing at calls {carried[:10]}" if carried else f"{len(calls) - 1} carries equal")

    live_fmax = []
    if live_run:
        # C6 in J3's place: the shape is live (M1-2f's C6 (a)-(c), at every meshfem call)
        shape_t0 = sorted(float(c["request"]["t0"]) for c in (
            __import__("check_openmc_live_cut_fuel").read_calls(Path(live_run["shape"]["workdir"]), "openmc")
            if named is None else read_named(driver["work"], named, live_run["shape"]["workdir"], "openmc")))
        bad_line, bad_sum, bad_field, previous = [], [], [], None
        for index, (call, values) in enumerate(live_meshfem_fields(calls), start=1):
            p_n = float(call["request"]["inputs"]["heat_source"]["Fuel"])
            lines = [line for line in call["response"]["log"]
                     if line.startswith("Fuel: the heat shaped live by the heat_source field handed this step")]
            if len(lines) != 1 or f"times {p_n:.9g} W" not in lines[0]:
                bad_line.append(index)
            door = live_door_sum(values, p_n)
            if not door["within"]:
                bad_sum.append((index, door["total"] - p_n, door["bound"]))
            live_fmax.append(max(__import__("g4native").normalised_shape(values)))
            held = max(s for s in shape_t0 if s <= float(call["request"]["t0"]) + 1e-9)
            digest = hashlib.sha256(json.dumps(list(values)).encode("utf-8")).hexdigest()
            if previous is not None and ((digest == previous[1]) != (held == previous[0])):
                bad_field.append(index)
            previous = (held, digest)
        check("C6", "(a) every meshfem call's one live line, naming its power", not bad_line,
              f"{len(calls)} calls" if not bad_line else f"missing at {bad_line[:10]}")
        check("C6", "(b) every call's door sum against its power, within B6", not bad_sum,
              f"{len(calls)} calls" if not bad_sum else f"{bad_sum[:5]}")
        check("C6", "(c) one field a shape call: the same field between the shape's calls, a new one at each",
              not bad_field, f"{len(shape_t0)} shape calls" if not bad_field else f"wrong at calls {bad_field[:10]}")
    # J3 the stamp and the shape's line
    bad_stamp, bad_line = [], []
    for index, call in enumerate([] if live_run else calls, start=1):
        made = [int(v) for v in call["response"]["state"]["fingerprints"]["Fuel"]]
        before = (call["request"].get("state") or {}).get("fingerprints", {}).get("Fuel")
        if made != stamp or (index > 1 and [int(v) for v in before] != stamp):
            bad_stamp.append(index)
        lines = [line for line in call["response"]["log"] if shape_stated["sha256"] in line]
        if len(lines) != 1 or f"{len(shape['fractions'])} fractions" not in lines[0]:
            bad_line.append(index)
    if not live_run:
        check("J3", "every answer stamped with the shape's fingerprint, every request n >= 2 carrying it",
              not bad_stamp, f"{stamp} at all {len(calls)}" if not bad_stamp else f"differing at {bad_stamp[:10]}")
        check("J3", "every call's log names the shape it loaded", not bad_line,
              f"sha256 {shape_stated['sha256']}, {len(shape['fractions'])} fractions, at all {len(calls)}"
              if not bad_line else f"missing at {bad_line[:10]}")
        print(f"     said: the shape's fingerprint {'IS' if stamp == FINGERPRINT_OF_RECORD else 'is NOT'} the shape of "
              f"record's mesh {FINGERPRINT_OF_RECORD}")

    # J4 the ledger (and R1b where the run is R01 or the smoke)
    hydrated = g4wire.hydrate(first["response"], first["folder"])
    mesh = Mesh.from_dict(hydrated["mesh_fields"]["temperature"]["Fuel"]["mesh"])
    solid = g4fem.Solid(mesh)
    faces = Faces(mesh, solid, loss)
    op, m_row, g_node, g_sum = operator_scales(mesh, solid, loss["faces"])
    places = np.array(op.places[:op.states], dtype=int)
    w = np.asarray(op.measures[:op.states], dtype=float)
    n = op.states
    law = "law" in loss                          # M5 P-8: a loss stated by its law; J4's loss row said (Q-4)
    judge_loss = run_id in ("R01", "SMOKE") and not law and loss["watts"] > 0
    if judge_loss:
        off_sigma = float(np.max(np.abs(faces.sigma - faces.shares)))
        off_area = float(np.max(np.abs(faces.areas - faces.shares)))
        check("J4", "R1b's identity 1 on this mesh's loss faces", off_sigma <= faces.tau and off_area <= faces.tau,
              f"|sigma - s'| {off_sigma:.3e}, |a - s'| {off_area:.3e} m2 against tau {faces.tau:.3e}")
    said_h = "by the law, per call and face, lagged one step" if law else f"{faces.h!r} W/m2/K"
    print(f"     said: A {faces.area!r} m2, h {said_h}"
          f", m_row {m_row}, N {n}; the loss's second reader "
          f"{'judged' if judge_loss else 'said'} in this run")
    ta = loss["surroundings"]
    ledger = {"stored": [], "lost": [], "in": [], "miss": []}
    fields = []
    for index, call in enumerate(calls, start=1):
        asked, answered = call["request"], call["response"]
        call_dt = float(asked["t1"]) - float(asked["t0"])
        reg = next(r for r in asked["regions"] if r["name"] == "Fuel")
        rho = 1000.0 * float(reg["density"])
        carried_in = (asked.get("state") or {}).get("regions", {}).get("Fuel")
        u0_all = np.full(len(mesh.points), float(reg["temperature"])) if carried_in is None \
            else np.asarray(carried_in, dtype=float)
        u1_all = np.asarray(answered["state"]["regions"]["Fuel"], dtype=float)
        fields.append(u1_all)
        u0, u1 = u0_all[places], u1_all[places]
        p_n = float(asked["inputs"]["heat_source"]["Fuel"])
        stored = float(answered["values"]["energy_stored"]["Fuel"])
        lost = float(answered["values"]["energy_lost"]["Fuel"])
        c_tab, k_tab = call["options"]["specific_heat"], call["options"]["conductivity"]
        c0 = np.array([table(c_tab, x) for x in u0])
        terms = rho * c0 * w * (u1 - u0)
        magnitude = math.fsum(np.abs(terms)) / call_dt
        again = math.fsum(terms) / call_dt
        bound_s = (n + 22) * EPS * magnitude
        check("J4", f"call {index}: stored's second reader", abs(stored - again) <= bound_s,
              f"{stored!r} against {again!r}; |diff| {abs(stored - again):.3e} <= {bound_s:.3e} W")
        x = u1_all[faces.nodes] - ta
        h_call = faces.law_h(loss, u0_all) if law else faces.h     # M5 P-8: the call's largest face h
        scale_call = h_call * faces.area if law else faces.scale
        big_x = float(np.max(np.abs(x)))
        if judge_loss:
            read = loss["watts"] * math.fsum(faces.shares * x) / ((loss["at"] - ta) * math.fsum(faces.shares))
            least = min(faces.area, math.fsum(faces.shares))
            bound_l = faces.scale * (2 * len(faces.pairs) * faces.tau * big_x / least
                                     + (3 * faces.t_max + 12) * EPS * big_x)
            check("J4", f"call {index}: the loss's second reader", abs(lost - read) <= bound_l,
                  f"{lost!r} against {read!r}; |diff| {abs(lost - read):.3e} <= {bound_l:.3e} W")
        lo, hi = float(np.min(u0)), float(np.max(u0))
        k_max, c_max = table_max(k_tab, lo, hi), table_max(c_tab, lo, hi)
        top = float(np.max(np.abs(u1)))
        rhs = (float(np.max(rho * c0 * w * u0)) / call_dt + p_n * (live_fmax[index - 1] if live_run else fractions_max)
               + h_call * ta * float(np.max(faces.row_sums[places])))
        b_r = n * g4fem.RESIDUAL_LIMIT * rhs
        b_e = ((n + 9) * EPS * magnitude + (n + 1) * EPS * p_n + m_row * EPS * 2 * k_max * g_sum * top
               + (m_row + 1) * EPS * top * math.fsum(rho * c_max * w / call_dt + 2 * k_max * g_node[places]
                                                       + h_call * faces.row_sums[places])
               + (3 * faces.t_max + 12) * EPS * big_x * scale_call)
        miss = stored + lost - p_n
        check("J4", f"call {index}: stored + lost against the power the request carried", abs(miss) <= b_r + b_e,
              f"{miss:.3e} W <= B_r {b_r:.3e} + B_e {b_e:.3e} W; stored - P_n {stored - p_n:.6e} W")
        for key, value in (("stored", stored), ("lost", lost), ("in", p_n), ("miss", miss)):
            ledger[key].append(value)
    print(f"     said: over the run (x dt = J): in {math.fsum(ledger['in']) * dt:.6f} J, stored "
          f"{math.fsum(ledger['stored']) * dt:.6f} J, lost {math.fsum(ledger['lost']) * dt:.6f} J")

    # J5 the volume mean and the published reactivity
    block = json.loads(Path(driver["block"]).read_text(encoding="utf-8"))
    ext = float(driver["reactivity_external"])
    path = driver.get("reactivity_external_path")   # M5 P-4 (a2): a stated path, when the run carries one
    weights = mesh.point_measures()
    dims, worst_mean, worst_rho, terms_at = None, [], [], []
    for i in range(len(t)):
        held = calls[min(i, steps - 1)]["response"]
        values = held["state"]["regions"]["Fuel"]
        mean = math.fsum(v * x for v, x in zip(values, weights)) / math.fsum(weights)
        if means[i] != mean:
            worst_mean.append(i)
        handed = handed_dimensions(held, "Fuel")
        if handed is not None and i < steps:
            dims = handed
        terms = reactivity_terms(block, dims, means[i])
        terms_at.append(terms)
        expected, bound = published_reactivity(terms, ext if path is None else path_value(path, t[i]))
        if abs(rho_rec[i] - expected) > bound:
            worst_rho.append((i, rho_rec[i], expected, bound))
    check("J5", "every sample's engine temperature is the held answer's volume mean (fsum(v w) / fsum(w))",
          not worst_mean, f"{len(t)} samples equal" if not worst_mean else f"differing at {worst_mean[:10]}")
    if path is None:
        check("J5", "every sample's published reactivity is ext + the block's terms, within eps (10 sum|t| + 4|ext|) "
              "x 1e5", not worst_rho, f"{len(t)} samples" if not worst_rho else f"{worst_rho[:5]}")
    else:
        check("J5", "every sample's published reactivity is the stated path at its t + the block's terms, within eps "
              "(10 sum|t| + 4|ext|) x 1e5", not worst_rho,
              f"{len(t)} samples; the path {path!r}" if not worst_rho else f"{worst_rho[:5]}")

    # J6 the kinetics in force
    kinetics = json.loads(Path(driver["kinetics"]).read_text(encoding="utf-8"))["coefficients"]
    live = driver["coefficients"]
    check("J6", "the live beta_groups, lambda_groups and generation_time are the table's, as doubles",
          all(live[k] == kinetics[k] for k in ("beta_groups", "lambda_groups", "generation_time")),
          f"live {live!r}")
    notes = driver["start_notes"]
    words = (f"the delayed constants handed by the engine (six groups, beta {sum(kinetics['beta_groups']):.6g}, "
             f"generation time {kinetics['generation_time']:.6g} s)")
    check("J6", "the start's note names the HANDED constants at the table's six-digit sum and Lambda",
          len(notes) == 1 and words in notes[0] and "typed" not in notes[0], f"{notes}")

    # J7 the worker's code
    worker = driver["worker"]
    check("J7", "the worker runs g4native.py of the worktree, as the driver imports it",
          worker_ran_the_tree(worker, WORKTREE),
          f"argv {worker['argv']}; the driver's g4native {worker['g4native']}")

    if live_run:
        judge_live(driver, out, calls, t, series, block, power, named=named)

    # SAID - section 5
    print("SAID (section 5):")
    peak = max(range(len(power)), key=lambda i: power[i])
    print(f"     the power: P0 {power[0]!r} W; the peak {power[peak]:.6g} W at t {t[peak]:g} s (the turnover, M3-0 C's "
          f"definition; the paper's clock {t[peak] / 60 - 4:.2f} min)")
    hottest = [float(np.max(f)) for f in fields]
    top_call = max(range(len(hottest)), key=lambda i: hottest[i])
    top_node = int(np.argmax(fields[top_call]))
    print(f"     the fuel's maximum temperature {hottest[top_call]:.6f} K ({hottest[top_call] - 273.15:.2f} C) in call "
          f"{top_call + 1} (t {calls[top_call]['request']['t1']:g} s) at {list(np.asarray(mesh.points)[top_node])} m")
    probe_max = {}
    for name, point in PROBES.items():
        nodes, weights_p, distance = probe_weights(mesh, point)
        values = [float(np.dot(f[nodes], weights_p)) for f in fields]
        j = max(range(len(values)), key=lambda i: values[i])
        probe_max[name] = (values[j], calls[j]["request"]["t1"])
        print(f"     probe {name} {point}: max {values[j]:.6f} K ({values[j] - 273.15:.2f} C) at t "
              f"{calls[j]['request']['t1']:g} s; {'inside the mesh' if distance == 0 else f'{distance:.3e} m outside the faceted surface, projected'}")
    ours = inhour_root(ext, kinetics["beta_groups"], kinetics["lambda_groups"], kinetics["generation_time"])
    for at in (60, 120, 180, 240, 300):
        if at > t[-1]:
            print(f"     the period at t {at} s: not reached (the run ends at {t[-1]:g} s)")
            continue
        i = min(range(len(t)), key=lambda j: abs(t[j] - at))
        tau = (t[i] - t[i - 1]) / math.log(power[i] / power[i - 1])
        fb = math.fsum(terms_at[i].values()) * 1e5
        print(f"     the period at t {t[i]:g} s: {tau:.3f} s (the feedback there {fb:+.4f} pcm); the inhour root for "
              f"{ext * 1e5:.4f} pcm on the table's constants: {1 / ours:.3f} s; the paper's '~50 s' (291-292)")
    at10 = min(range(len(t)), key=lambda j: abs(t[j] - 600.0))
    ten = f"{power[at10]:.6g} W" if t[-1] >= 600.0 else f"not reached (the run ends at {t[-1]:g} s)"
    print(f"     the paper's words in its clock: P at our 10 min {ten} against '>1 kW at 6 min' (376); "
          f"the peak {power[peak]:.6g} W against '~3.75 kW(thermal)' (349); the mid probe's max "
          f"{probe_max['mid (stage 9' + chr(39) + 's)'][0] - 273.15:.2f} C against '~220 C' (359) - FRINK's ring clamps "
          f"(715-717) said beside it")
    rho_kg = 1000.0 * float(region["density"])
    mc = math.fsum(rho_kg * table(c_table, t0_run) * x for x in w)
    print(f"     m c at the start: {mc:.4f} J/K (the stage-9 number; mesh volume {math.fsum(w):.9e} m3)")
    print(f"     the feedback's terms at the peak (pcm): "
          + ", ".join(f"{k} {v * 1e5:+.4f}" for k, v in terms_at[peak].items()))
    if nu:
        print(f"     nu's bound (the measure {nu.get('said', '')}): at the peak "
              + ", ".join(f"{k} +/- {nu['r'][k] * abs(terms_at[peak][k]) * 1e5:.4f} pcm" for k in nu["r"]))
    else:
        print("     nu's bound: the measure not handed to this reader")
    worst_face = []
    for index, call in enumerate(calls, start=1):
        for line in call["response"]["log"]:
            found = re.match(r"Fuel: (rmax|rmin) from \S+ over \d+ nodes: change (\S+) m, extremes \[\[(\S+), (\S+)\]\]",
                             line)
            if found:
                change, low, high = (float(found.group(k)) for k in (2, 3, 4))
                if change:
                    worst_face.append((max(high - change, change - low) / abs(change), found.group(1), index))
    if worst_face:
        top_face = max(worst_face)
        print(f"     M1c's ONE NUMBER (Q1 condition 3): the largest |face value - face mean| over the run as a fraction "
              f"of the followed change: {top_face[0]:.4f} ({top_face[1]}, call {top_face[2]}); half_z's two faces are "
              f"in each call's follow lines")
    walls = [c["wall"] for c in calls]
    expanding = [c["wall"] for i, c in enumerate(calls, start=1) if (i - 1) % every == 0]
    plain = [c["wall"] for i, c in enumerate(calls, start=1) if (i - 1) % every != 0]
    print(f"     walls: the expanding calls {math.fsum(expanding) / max(len(expanding), 1):.2f} s ({len(expanding)}), "
          f"the others {math.fsum(plain) / max(len(plain), 1):.2f} s ({len(plain)}), against the row's 9.44 / 6.52 s; "
          f"all calls {math.fsum(walls):.1f} s")

    # SUMMARY (Gate's F6), a fixed order
    saved = Path(driver["saved"])
    print("\nSUMMARY")
    print(f"  run {run_id}; the change {driver['change'] or 'none (the run of record)'}")
    print(f"  judged: ok {sum(v[0] for v in verdicts.values())}, FAIL {sum(v[1] for v in verdicts.values())}, "
          f"refused 0 (a refusal stops the driver before the reader)")
    codes = ("J0", "J1", "J2", "J3", "J4", "J5", "J6", "J7") if not live_run else (
        "J0", "J1", "J2", "C6", "J4", "J5", "J6", "J7", "C1", "C2", "C3", "C4", "C5", "C7", "C8", "C9", "C10",
        "K1", "K2", "K3", "K4", "K5", "K6", "K7", "K8", "K9")
    if segmented:
        codes += ("S1", "S2", "S3", "S4", "S5")
    for code in codes:
        ok, bad = verdicts.get(code, [0, 0])
        print(f"  {code}: {'PASS' if not bad and ok else 'FAIL'} ({ok} ok, {bad} FAIL)")
    print(f"  peak {power[peak]:.6g} W at {t[peak]:g} s (turnover); max fuel {hottest[top_call]:.6f} K at "
          f"{calls[top_call]['request']['t1']:g} s; probes max " + "; ".join(
              f"{k} {v[0]:.6f} K at {v[1]:g} s" for k, v in probe_max.items()))
    print(f"  m c {mc:.4f} J/K; feedback at the peak (pcm) "
          + ", ".join(f"{k} {v * 1e5:+.4f}" for k, v in terms_at[peak].items()))
    print(f"  walls: expanding {math.fsum(expanding) / max(len(expanding), 1):.2f} s, others "
          f"{math.fsum(plain) / max(len(plain), 1):.2f} s, calls {math.fsum(walls):.1f} s")
    shapes = ([("the shape use", live_run["shape"]["config"]), ("the k-check use", live_run["k_check"]["config"])]
              if live_run else [("shape", shape_stated["path"] if Path(shape_stated["path"]).is_absolute()
                             else ROOT / shape_stated["path"])])
    for label, path in ([("study", ROOT / "examples/engines/krusty_free_run_study.json"),
                         ("connection", driver["connection"]), ("block", driver["block"]),
                         ("kinetics", driver["kinetics"])] + shapes
                        + ([(f"saved/seg_{s['k']}/{f}", Path(s["saved"]["folder"]) / f) for s in driver["segments"]
                            for f in ("run.json", "fields.vtkhdf")] if segmented else
                           [("saved/run.json", saved / "run.json"), ("saved/fields.vtkhdf", saved / "fields.vtkhdf")])
                        + [("driver.json", out / "driver.json")]):
        print(f"  sha256 {label}: {sha256(path)}")
    if failures:
        print(f"FAIL {run_id}")
        return 1
    print(f"PASS {run_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
