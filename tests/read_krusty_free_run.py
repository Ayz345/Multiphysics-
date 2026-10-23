"""
Stage 8, M3-7 (C:/dev/stage8_measurements/m3/m3_7/M3_7_STATEMENT.md sections 4, 5 and 7): the READER of one run of
KRUSTY's free run, written by tests/run_krusty_free_run.py into <run folder> (driver.json, work/ with the engine's call
folders, saved/). Every judged line prints ok/FAIL with its numbers and its bound; every said figure is printed as said;
the record ends with the fixed SUMMARY block (Gate's F6) and "PASS <run>" or "FAIL <run>". Exit 1 on any FAIL.

  J0 the compile's plan; J1 the one start; J2 the wire; J3 the stamp and the shape's line; J4 the ledger (the one_clock
  row's R1a, its bound from each call's OWN request - its c, k, loss, dt); R1b in R01 and the smoke; J5 the volume mean
  and the published reactivity; J6 the kinetics in force; J7 the worker's code.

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


def read_calls(work):
    calls = []
    for folder in sorted(Path(work).glob("meshfem_*")):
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
        for name in loss["faces"]:
            nodes, areas, (f_r, f_c, f_v) = solid.face(name)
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
        self.scale = loss["watts"] / (loss["at"] - loss["surroundings"])
        self.h = self.scale / self.area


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


def main():
    out = Path(sys.argv[1]).resolve()
    nu = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")) if len(sys.argv) > 2 else None
    driver = json.loads((out / "driver.json").read_text(encoding="utf-8"))
    run_id = driver["run"]
    print(f"== THE READER, M3-7 {run_id}: {out}", flush=True)
    calls = read_calls(driver["work"])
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
    shape = json.loads(Path(shape_stated["path"] if Path(shape_stated["path"]).is_absolute()
                            else ROOT / shape_stated["path"]).read_text(encoding="utf-8"))
    fractions_max = max(shape["fractions"])
    stamp = [int(v) for v in shape["fingerprint"]]

    # J0 the plan (the driver's facts), and the clock
    plan = driver["plan"]
    check("J0", "the plan's domains: point kinetics on Fuel alone", plan["domains"] == [["PointKinetics", ["Fuel"]]],
          f"{plan['domains']}")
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

    # J3 the stamp and the shape's line
    bad_stamp, bad_line = [], []
    for index, call in enumerate(calls, start=1):
        made = [int(v) for v in call["response"]["state"]["fingerprints"]["Fuel"]]
        before = (call["request"].get("state") or {}).get("fingerprints", {}).get("Fuel")
        if made != stamp or (index > 1 and [int(v) for v in before] != stamp):
            bad_stamp.append(index)
        lines = [line for line in call["response"]["log"] if shape_stated["sha256"] in line]
        if len(lines) != 1 or f"{len(shape['fractions'])} fractions" not in lines[0]:
            bad_line.append(index)
    check("J3", "every answer stamped with the shape's fingerprint, every request n >= 2 carrying it", not bad_stamp,
          f"{stamp} at all {len(calls)}" if not bad_stamp else f"differing at {bad_stamp[:10]}")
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
    judge_loss = run_id in ("R01", "SMOKE") and loss["watts"] > 0
    if judge_loss:
        off_sigma = float(np.max(np.abs(faces.sigma - faces.shares)))
        off_area = float(np.max(np.abs(faces.areas - faces.shares)))
        check("J4", "R1b's identity 1 on this mesh's loss faces", off_sigma <= faces.tau and off_area <= faces.tau,
              f"|sigma - s'| {off_sigma:.3e}, |a - s'| {off_area:.3e} m2 against tau {faces.tau:.3e}")
    print(f"     said: A {faces.area!r} m2, h {faces.h!r} W/m2/K, m_row {m_row}, N {n}; the loss's second reader "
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
        rhs = (float(np.max(rho * c0 * w * u0)) / call_dt + p_n * fractions_max
               + faces.h * ta * float(np.max(faces.row_sums[places])))
        b_r = n * g4fem.RESIDUAL_LIMIT * rhs
        b_e = ((n + 9) * EPS * magnitude + (n + 1) * EPS * p_n + m_row * EPS * 2 * k_max * g_sum * top
               + (m_row + 1) * EPS * top * math.fsum(rho * c_max * w / call_dt + 2 * k_max * g_node[places]
                                                       + faces.h * faces.row_sums[places])
               + (3 * faces.t_max + 12) * EPS * big_x * faces.scale)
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
    weights = mesh.point_measures()
    dims, worst_mean, worst_rho, terms_at = None, [], [], []
    for i in range(len(t)):
        held = calls[min(i, steps - 1)]["response"]
        values = held["state"]["regions"]["Fuel"]
        mean = math.fsum(v * x for v, x in zip(values, weights)) / math.fsum(weights)
        if means[i] != mean:
            worst_mean.append(i)
        handed = (held.get("coefficients") or {}).get("followed_dimensions", {}).get("Fuel")
        if handed is not None and i < steps:
            dims = handed
        steps_k = {key: float(dims[key]) - float(block["start"][key]) for key in ("rmax", "rmin", "half_z")}
        steps_k["temperature"] = means[i] - float(block["start"]["temperature"])
        terms = {key: float(block["sensitivities"][key][0]) * steps_k[key] for key in steps_k}
        terms_at.append(terms)
        expected = (ext + math.fsum(terms.values())) * 1e5
        bound = EPS * (10 * math.fsum(abs(v) for v in terms.values()) + 4 * abs(ext)) * 1e5
        if abs(rho_rec[i] - expected) > bound:
            worst_rho.append((i, rho_rec[i], expected, bound))
    check("J5", "every sample's engine temperature is the held answer's volume mean (fsum(v w) / fsum(w))",
          not worst_mean, f"{len(t)} samples equal" if not worst_mean else f"differing at {worst_mean[:10]}")
    check("J5", "every sample's published reactivity is ext + the block's terms, within eps (10 sum|t| + 4|ext|) x 1e5",
          not worst_rho, f"{len(t)} samples" if not worst_rho else f"{worst_rho[:5]}")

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
          Path(worker["argv"][1]).resolve() == Path(worker["g4native"]).resolve()
          and str(Path(worker["g4native"]).resolve()).lower().startswith(str(WORKTREE).lower().replace("/", "\\")),
          f"argv {worker['argv'][:2]}; the driver's g4native {worker['g4native']}")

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
    for code in ("J0", "J1", "J2", "J3", "J4", "J5", "J6", "J7"):
        ok, bad = verdicts.get(code, [0, 0])
        print(f"  {code}: {'PASS' if not bad and ok else 'FAIL'} ({ok} ok, {bad} FAIL)")
    print(f"  peak {power[peak]:.6g} W at {t[peak]:g} s (turnover); max fuel {hottest[top_call]:.6f} K at "
          f"{calls[top_call]['request']['t1']:g} s; probes max " + "; ".join(
              f"{k} {v[0]:.6f} K at {v[1]:g} s" for k, v in probe_max.items()))
    print(f"  m c {mc:.4f} J/K; feedback at the peak (pcm) "
          + ", ".join(f"{k} {v * 1e5:+.4f}" for k, v in terms_at[peak].items()))
    print(f"  walls: expanding {math.fsum(expanding) / max(len(expanding), 1):.2f} s, others "
          f"{math.fsum(plain) / max(len(plain), 1):.2f} s, calls {math.fsum(walls):.1f} s")
    for label, path in (("study", ROOT / "examples/engines/krusty_free_run_study.json"),
                        ("connection", driver["connection"]), ("block", driver["block"]),
                        ("kinetics", driver["kinetics"]), ("shape", shape_stated["path"]
                                                          if Path(shape_stated["path"]).is_absolute()
                                                          else ROOT / shape_stated["path"]),
                        ("saved/run.json", saved / "run.json"), ("saved/fields.vtkhdf", saved / "fields.vtkhdf"),
                        ("driver.json", out / "driver.json")):
        print(f"  sha256 {label}: {sha256(path)}")
    if failures:
        print(f"FAIL {run_id}")
        return 1
    print(f"PASS {run_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
