"""
Stage 8, M3-6 (Gate's rulings of 20 Oct 09:54-17:55 and 21 Oct 01:39, 01:58): the tier row one_clock_cut_fuel, by its
sealed statement (C:/dev/stage8_measurements/m3/m3_6/ONE_CLOCK_ROW_STATEMENT.md), every judged bound derived there
(row_arithmetic_one_clock.py). KRUSTY's cut fuel on ONE clock through the real doors - compile_study, run_study, the
engine door: point kinetics publishing its power into a transient g4fem meshfem engine (the shape of record, M3-4's
loss on outer/z-/z+, k(T) and c(T) tables, expanding with CalculiX every second step) whose volume mean the Doppler
term reads, 12 s at dt 1 s.

  R0 the wire's pairing; R1a the ledger closure and stored's second reader; R1b the loss's second reader (M3-3's
  one-point film builder); R2 the volume mean and the published reactivity; R3 the one start; R4 the stamp; R5 the
  shape's log line; R6 the one path. Every judged line prints ok/FAIL with its numbers and its bound.

    .venv-engines/Scripts/python.exe tests/check_one_clock_cut_fuel.py            the row
    .venv-engines/Scripts/python.exe tests/check_one_clock_cut_fuel.py --smoke    a scratch input: 0.01 m, 3 s, a
                                                                                  uniform shape made on that mesh
"""
import hashlib
import json
import math
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4catalog  # noqa: E402
import g4compile  # noqa: E402
import g4engine  # noqa: E402
import g4fem  # noqa: E402
import g4native  # noqa: E402
import g4study  # noqa: E402
import g4studytypes  # noqa: E402
import g4wire  # noqa: E402
from g4meshfield import Mesh  # noqa: E402

# -- the statement's numbers ------------------------------------------------------------------------------------------
STUDY = ROOT / "examples/engines/krusty_free_run_study.json"
FEEDBACK = ROOT / "examples/engines/krusty/reactivity_feedback.json"
SHAPE = {"path": "C:/dev/stage8_measurements/m3/m3_6/precompute/heat_shape.json",
         "sha256": "ab181cadb4f70e08197868666bd23afa00d19766ca3010e7a090155a9084c454"}
FINGERPRINT = [393789563, 2237974375, 1695242470]
SMOKE = "--smoke" in sys.argv[1:]
SIZE, T_END = (0.01, 3.0) if SMOKE else (0.005, 12.0)
DT, T0, P0, EVERY = 1.0, 294.0, 3750.0, 2
ALPHA, YOUNG, POISSON = 1.17e-5, 8.5e10, 0.35
# row_arithmetic_one_clock.txt sections 1 and 2: [K, J/kg/K] and [K, W/m/K]
C_TABLE = [[293.15, 138.03196], [323.15, 139.60975], [373.15, 142.0], [473.15, 147.0], [573.15, 154.0],
           [673.15, 161.0], [773.15, 169.0], [873.15, 175.0], [973.15, 181.0], [1073.15, 189.0], [1173.15, 201.0],
           [1273.15, 208.0]]
K_TABLE = [[293.15, 11.3], [373.15, 13.2], [473.15, 17.1], [573.15, 20.3], [673.15, 23.7], [773.15, 27.6],
           [873.15, 31.9], [973.15, 35.4], [1073.15, 37.5]]
LOSS = {"watts": 30.0, "at": 473.15, "surroundings": T0, "faces": ["outer", "z-", "z+"]}
INTERFACES = ("Fuel|LowerMLI", "Fuel|UpperMLI")
READERS = ("SpeciesInterface", "HeatLumped", "HeatStack1D")    # g4domain's model.interfaces readers
EPS = 2.220446049250313e-16
IDENTITY_TOL = 1e-12                                            # M3-3's identity 1, of the largest share

failures = []


def check(label, ok, said):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}: {said}", flush=True)
    if not ok:
        failures.append(label)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def table(pairs, kelvin):
    """The check's own linear interpolation, stated_property's formula."""
    for (k0, v0), (k1, v1) in zip(pairs, pairs[1:]):
        if k0 <= kelvin <= k1:
            return v0 + (v1 - v0) * (kelvin - k0) / (k1 - k0)
    raise ValueError(f"{kelvin} K is outside the table")


def scratch_shape():
    """The smoke's own shape: uniform by measure on the cut fuel at SIZE, meshed as the worker meshes it."""
    import g4placement
    import g4volmesh
    geometry = json.loads(STUDY.read_text(encoding="utf-8"))["model"]["geometry"]
    volumes = {v["name"]: v for v in g4placement.volumes(geometry)}
    body = g4volmesh.meshed_alone(volumes["Fuel"], list(volumes.values()), geometry.get("interfaces"))
    body.mesh(size=SIZE, min_quality=0.05)
    mesh = body.to_mesh()
    fingerprint = mesh.fingerprint()
    stamp = [int(fingerprint[i:i + 8], 16) for i in range(0, 24, 8)]
    folder = Path(tempfile.mkdtemp(prefix="one_clock_smoke_shape_"))
    path = folder / "heat_shape.json"
    path.write_text(json.dumps({"fractions": g4native.normalised_shape(mesh.point_measures()), "fingerprint": stamp,
                                "said": "the smoke's scratch shape: uniform by measure"}), encoding="utf-8")
    print(f"  SMOKE: the scratch shape {path}, sha256 {sha256(path)}, on the mesh {fingerprint} at {SIZE} m")
    return {"path": str(path), "sha256": sha256(path)}, stamp


def connection(work, shape):
    shipped = ROOT / "examples/engines/meshfem.json"
    data = json.loads(shipped.read_text(encoding="utf-8"))
    options = {key: str((shipped.parent / data[key]).resolve()) for key in ("executable", "python")}
    options.update(mesh_size=SIZE, conductivity=K_TABLE, specific_heat=C_TABLE, backend="g4fem", transient=True,
                   carry_state=True, where=["Fuel"], follow=["Fuel"], expand_every=EVERY, expansion_reference=T0,
                   expansion=ALPHA, youngs_modulus=YOUNG, poisson_ratio=POISSON, heat_shape=shape, loss=LOSS,
                   timeout=900)
    config = work / "one_clock_cut_fuel.json"
    config.write_text(json.dumps(options, indent=1), encoding="utf-8")
    return config


def the_study(work, shape):
    study = g4study.Study.load(str(STUDY))
    spec = study.spec()
    # the row's own start in the region's place too: since M3-7 the shipped file's Fuel starts at the free run's
    # 293.25 K; this row's case is 294.0 K in its three places (its record ee24a1f4 at 6b4dae8, the file then 294.0)
    spec.regions["Fuel"].temperature = T0
    study.goals = [g4study.Goal(quantity="temperature", where=["Fuel"], reduce="volume_mean")]
    study.domains = [g4study.Domain("neutronics", "point_kinetics", ["Fuel"], params={
        "rated_power": P0, "reactivity_external": 0.0,
        "reactivity_feedback": {"path": str(FEEDBACK), "sha256": sha256(FEEDBACK)}}, pinned=True)]
    engine = g4study.EngineUse("meshfem", usage="per_step", produces=["temperature", "energy_stored", "energy_lost"],
                               params={"config": str(connection(work, shape)), "workdir": str(work)})
    engine.pinned = True
    study.engine_uses = [engine]
    study.schedule.update(t_start=0.0, t_end=T_END, dt=DT)
    study.resolve(g4catalog.SystemView(spec))
    return study, spec


def read_calls(work):
    calls = []
    for folder in work.glob("meshfem_*"):
        asked = json.loads((folder / "request.json").read_text(encoding="utf-8"))["request"]
        answered = g4wire.hydrate(json.loads((folder / "response.json").read_text(encoding="utf-8")), folder)
        wall = (folder / "response.json").stat().st_mtime - (folder / "request.json").stat().st_mtime
        calls.append({"folder": folder, "request": asked, "response": answered, "wall": wall})
    return sorted(calls, key=lambda c: c["request"]["t0"])


# -- R1a, R1b ---------------------------------------------------------------------------------------------------------
class Faces:
    """The loss faces on the call's mesh: g4fem's own areas and film column sums, and M3-3's one-point shares."""

    def __init__(self, mesh, solid):
        points = np.asarray(mesh.points, dtype=float)
        self.pairs, self.sigma, self.areas, self.shares = [], [], [], []
        self.row_sums = np.zeros(len(mesh.points))
        triangles_at = {}
        for name in LOSS["faces"]:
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
        self.h = LOSS["watts"] / (self.area * (LOSS["at"] - LOSS["surroundings"]))


def operator_scales(mesh, solid):
    """m_row, the conductances at k = 1 by node (G_i at unit k), for R1a's roundings."""
    op = solid.operator(exchanging=tuple(LOSS["faces"]))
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


def ledger(calls, power, fractions_max):
    print(f"(R1a/R1b) the ledger and the loss, {len(calls)} calls")
    mesh = Mesh.from_dict(calls[0]["response"]["mesh_fields"]["temperature"]["Fuel"]["mesh"])
    solid = g4fem.Solid(mesh)
    faces = Faces(mesh, solid)
    op, m_row, g_node, g_sum = operator_scales(mesh, solid)
    places = np.array(op.places[:op.states], dtype=int)
    w = np.asarray(op.measures[:op.states], dtype=float)
    n = op.states
    off_sigma = float(np.max(np.abs(faces.sigma - faces.shares)))
    off_area = float(np.max(np.abs(faces.areas - faces.shares)))
    check("(R1b) identity 1 on this mesh's loss faces: g4fem's film column sums and face areas against the one-point "
          "shares A_t/3", off_sigma <= faces.tau and off_area <= faces.tau,
          f"largest |sigma - s'| {off_sigma:.3e}, |a - s'| {off_area:.3e} m2 against tau = 1e-12 x max s' = "
          f"{faces.tau:.3e} ({len(faces.pairs)} (face, node) pairs, t_max {faces.t_max})")
    print(f"     said: A = {faces.area!r} m2 on this mesh, h = {faces.h!r} W/m2/K (films_for's rule); m_row {m_row}, "
          f"sum|g| at k = 1 {g_sum:.6e} W/K per (W/m/K); N {n} states, none held")
    ta = LOSS["surroundings"]
    total_stored, total_lost, total_in = [], [], []
    for index, call in enumerate(calls, start=1):
        asked, answered = call["request"], call["response"]
        region = next(r for r in asked["regions"] if r["name"] == "Fuel")
        rho = 1000.0 * float(region["density"])
        carried = (asked.get("state") or {}).get("regions", {}).get("Fuel")
        u0_all = np.full(len(mesh.points), float(region["temperature"])) if carried is None else np.asarray(carried)
        u1_all = np.asarray(answered["state"]["regions"]["Fuel"], dtype=float)
        u0, u1 = u0_all[places], u1_all[places]
        p_n = float(asked["inputs"]["heat_source"]["Fuel"])
        stored = float(answered["values"]["energy_stored"]["Fuel"])
        lost = float(answered["values"]["energy_lost"]["Fuel"])
        c0 = np.array([table(C_TABLE, t) for t in u0])
        terms = rho * c0 * w * (u1 - u0)
        magnitude = math.fsum(np.abs(terms)) / DT
        again = math.fsum(terms) / DT
        bound_s = (n + 22) * EPS * magnitude
        check(f"(R1a) call {index}: stored's second reader", abs(stored - again) <= bound_s,
              f"handed {stored!r} W, read {again!r} W; |diff| {abs(stored - again):.3e} <= (N + 22) eps x "
              f"{magnitude:.6e} = {bound_s:.3e} W")
        # R1b: the loss read from the handed field by the one-point builder's shares
        x = u1_all[faces.nodes] - ta
        big_x = float(np.max(np.abs(x)))
        read = LOSS["watts"] * math.fsum(faces.shares * x) / ((LOSS["at"] - ta) * math.fsum(faces.shares))
        scale = LOSS["watts"] / (LOSS["at"] - ta)
        least = min(faces.area, math.fsum(faces.shares))
        bound_l = scale * (2 * len(faces.pairs) * faces.tau * big_x / least + (3 * faces.t_max + 12) * EPS * big_x)
        check(f"(R1b) call {index}: the loss's second reader", abs(lost - read) <= bound_l,
              f"handed {lost!r} W, read {read!r} W; |diff| {abs(lost - read):.3e} <= {bound_l:.3e} W "
              f"(X {big_x:.6f} K)")
        # R1a: the closure
        k_max = table(K_TABLE, float(np.max(u0)))
        c_max = float(np.max(c0))
        top = float(np.max(u1))
        rhs = (float(np.max(rho * c0 * w * u0)) / DT + p_n * fractions_max
               + faces.h * ta * float(np.max(faces.row_sums[places])))
        b_r = n * g4fem.RESIDUAL_LIMIT * rhs
        b_e = ((n + 9) * EPS * magnitude + (n + 1) * EPS * p_n + m_row * EPS * 2 * k_max * g_sum * top
               + (m_row + 1) * EPS * top * math.fsum(rho * c_max * w / DT + 2 * k_max * g_node[places]
                                                       + faces.h * faces.row_sums[places])
               + (3 * faces.t_max + 12) * EPS * big_x * scale)
        miss = stored + lost - p_n
        check(f"(R1a) call {index}: stored + lost against the power the request carried", abs(miss) <= b_r + b_e,
              f"stored {stored:.9g} + lost {lost:.9g} - P_n {p_n:.9g} = {miss:.3e} W <= B_r {b_r:.3e} + B_e "
              f"{b_e:.3e} W (max|rhs| <= {rhs:.6g} W)")
        print(f"     said: stored - P_n {stored - p_n:.6e} W (the loss sits in the closure at the size R1b reads); "
              f"u1 {float(np.min(u1)):.6f} to {top:.6f} K; k_max {k_max:.6g}, c_max {c_max:.6g}")
        total_stored.append(stored)
        total_lost.append(lost)
        total_in.append(p_n)
    print(f"     said: over the {len(calls)} calls, fsum stored {math.fsum(total_stored):.9g} W, lost "
          f"{math.fsum(total_lost):.9g} W, in {math.fsum(total_in):.9g} W (x dt {DT:g} s = J); m c at the start "
          f"{math.fsum(w * np.array([table(C_TABLE, T0)] * n)) * rho:.6g} J/K (mesh volume {math.fsum(w):.9e} m3)")
    print("     said: this row does not judge that the film entered the solve; that was judged at M3-3 (identity 1 on "
          "the film rows, the step against the one-point builder) and M3-4 (its own row), and is carried by name. R1b "
          "judges the loss's READING from the handed field.")


def main():
    started = time.time()
    work = Path(tempfile.mkdtemp(prefix="one_clock_cut_fuel_"))
    if SMOKE:
        shape, stamp = scratch_shape()
    else:
        shape, stamp = dict(SHAPE), FINGERPRINT
        found = sha256(shape["path"])
        check("the shape of record on disk", found == shape["sha256"], f"{shape['path']} sha256 {found}")
    shaped = json.loads(Path(shape["path"]).read_text(encoding="utf-8"))
    fractions_max = max(shaped["fractions"])
    print(f"KRUSTY's cut fuel from {STUDY.name} (sha256 {sha256(STUDY)}), mesh {SIZE} m, t 0-{T_END:g} s at dt {DT:g}; "
          f"work {work}" + ("; SMOKE: a scratch input, not the row's case" if SMOKE else ""))
    study, spec = the_study(work, shape)

    # R3 (a) and R6: the plan
    plan = g4compile.compile_study(study, spec)
    said = " ".join(str(p) for p in plan.problems)
    check("(R3a) the study compiles with the three start temperatures equal",
          "expansion_reference" not in said and "reactivity_feedback" not in said, f"problems {plan.problems}")
    coupled = plan.model.blocks["model"]
    coupled.configure()
    kinds = [(type(d).__name__, [r.name for r in d.regions(coupled)]) for d in coupled.domains]
    check("(R6) the compiled model's domains are point kinetics on Fuel alone, none a model.interfaces reader",
          kinds == [("PointKinetics", ["Fuel"])] and not any(k in READERS for k, _r in kinds), f"{kinds}")
    check("(R6) the plan's engines are the meshfem engine alone", list(plan.engines) == ["engine:meshfem:per_step"],
          f"{list(plan.engines)}")
    print(f"     said: the model's own contacts (g4domain 5031): {len(coupled.interfaces)} in all, Fuel's "
          f"{[(a, b, round(area, 9)) for a, b, area, _d in coupled.interfaces if 'Fuel' in (a, b)]}")

    outcome = g4studytypes.run_study(study, spec)
    best = outcome.best()
    if best is None:
        print(f"\nFAIL: the study did not run: {outcome.describe()}")
        return 1
    result = best.result
    calls = read_calls(work)
    steps = int(round(T_END / DT))
    engine_key = next(k for k in result.data if k.endswith("temperature@Fuel") and k.startswith("engine"))
    means, rho_rec = result.series(engine_key), result.series("model.reactivity@Fuel")
    power, n_rec = result.series("model.heat_source@Fuel"), result.series("model:Fuel:n")
    check("the clock: one call a step, a sample a step and the start's", len(calls) == steps and len(means) == steps + 1,
          f"{len(calls)} calls, {len(means)} samples at t {list(result.t)}")

    # R0 the wire
    worst = [i for i, c in enumerate(calls, start=1)
             if float(c["request"]["inputs"]["heat_source"]["Fuel"]) != power[i - 1]]
    check("(R0) call n's request heat_source is the recorded power at sample n-1, as doubles", not worst,
          f"{[c['request']['inputs']['heat_source']['Fuel'] for c in calls]} against {list(power[:steps])}")
    carried = [i for i in range(1, len(calls)) if calls[i]["request"]["state"]["regions"]["Fuel"]
               != calls[i - 1]["response"]["state"]["regions"]["Fuel"]]
    check("(R0) call n+1's carried state is call n's answered state, value for value", not carried,
          f"differing at calls {[i + 1 for i in carried]}" if carried else f"{len(calls) - 1} carries equal")

    # R3 (b)
    first = calls[0]["request"]
    region = next(r for r in first["regions"] if r["name"] == "Fuel")
    # "no state" is no carried temperatures for Fuel - the adapter hands the first call an empty state, {} (the smoke
    # of 21 Oct 02:08), and the worker starts from the region where none is carried (g4native 3455-3456)
    check("(R3b) call 1 carries no temperatures, its region at 294.0 K and 17.34 g/cm3 exactly",
          ((first.get("state") or {}).get("regions") or {}).get("Fuel") is None and region["temperature"] == T0
          and region["density"] == 17.34,
          f"state {first.get('state')!r}, temperature {region['temperature']!r}, density {region['density']!r}")

    # R4 the stamp, R5 the shape's line, R6 the notes
    for index, call in enumerate(calls, start=1):
        answered, asked = call["response"], call["request"]
        made = answered["state"]["fingerprints"]["Fuel"]
        before = (asked.get("state") or {}).get("fingerprints", {}).get("Fuel")
        check(f"(R4) call {index}: the stamp", [int(v) for v in made] == stamp
              and (index == 1 or [int(v) for v in before] == stamp), f"answered {made}, carried in {before}")
        mesh = Mesh.from_dict(answered["mesh_fields"]["temperature"]["Fuel"]["mesh"])
        lines = [line for line in answered["log"] if shape["sha256"] in line]
        check(f"(R5) call {index}: the log names the shape it loaded", len(lines) == 1 and shape["path"] in lines[0]
              and f"{len(shaped['fractions'])} fractions" in lines[0] and mesh.fingerprint() in lines[0], f"{lines}")
        for name in INTERFACES:
            said = [line for line in answered["log"] if name in line]
            check(f"(R6) call {index}: {name} said as no face of the mesh, nothing held or exchanged",
                  said and all("is not a named face of Fuel's mesh" in s
                               and "nothing is held or exchanged under that name" in s for s in said)
                  and not any("insulated" in s for s in said), f"{said}")

    ledger(calls, power, fractions_max)

    # R2 the volume mean and the Doppler
    block = json.loads(FEEDBACK.read_text(encoding="utf-8"))
    print(f"(R2) the volume mean and the reactivity, {len(means)} samples")
    dims = None
    for i in range(len(means)):
        held = calls[min(i, steps - 1)]["response"]
        field = held["mesh_fields"]["temperature"]["Fuel"]
        weights = Mesh.from_dict(field["mesh"]).point_measures()
        mean = math.fsum(v * x for v, x in zip(field["values"], weights)) / math.fsum(weights)
        check(f"(R2) sample {i}: the recorded engine temperature is the held answer's volume mean", means[i] == mean,
              f"recorded {means[i]!r}, fsum(v w) / fsum(w) {mean!r} (call {min(i + 1, steps)})")
        handed = (held.get("coefficients") or {}).get("followed_dimensions", {}).get("Fuel")
        if handed is not None and i < steps:
            dims = handed
        steps_k = {key: float(dims[key]) - float(block["start"][key]) for key in ("rmax", "rmin", "half_z")}
        steps_k["temperature"] = means[i] - float(block["start"]["temperature"])
        terms = {key: float(block["sensitivities"][key][0]) * steps_k[key] for key in steps_k}
        expected = (0.0 + math.fsum(terms.values())) * 1e5
        bound = 8 * EPS * math.fsum(abs(v) for v in terms.values()) * 1e5
        check(f"(R2) sample {i}: the published reactivity is the block's formula", abs(rho_rec[i] - expected) <= bound,
              f"{rho_rec[i]!r} pcm against {expected!r}; |diff| {abs(rho_rec[i] - expected):.3e} <= 8 eps x "
              f"sum|t| x 1e5 = {bound:.3e}; terms (pcm) " + ", ".join(f"{k} {v * 1e5:+.6f}" for k, v in terms.items())
              + f"; n {n_rec[i]!r}")

    # said: times, extremes, the follow record, h and A
    for index, call in enumerate(calls, start=1):
        answered = call["response"]
        values = answered["state"]["regions"]["Fuel"]
        expands = (index - 1) % EVERY == 0
        print(f"     said: call {index} (t {call['request']['t0']:g}-{call['request']['t1']:g} s"
              f"{', expanding' if expands else ''}): wall {call['wall']:.1f} s, field {min(values):.6f} to "
              f"{max(values):.6f} K")
        for line in answered["log"]:
            if "a film stated by its loss" in line or ("Fuel: " in line and " from " in line and (
                    "rmax" in line or "rmin" in line or "half_z" in line)):
                print(f"       {line}")
    walls = [c["wall"] for c in calls]
    print(f"     said: the step alone (non-expanding calls) {math.fsum(walls[1::2]) / max(len(walls[1::2]), 1):.2f} s "
          f"each; the expanding calls {math.fsum(walls[0::2]) / max(len(walls[0::2]), 1):.2f} s each; the whole "
          f"check {time.time() - started:.1f} s")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s): {', '.join(failures)}")
        return 1
    print("\nPASS: the cut fuel on one clock - the wire paired, the ledger closed and read twice, the volume mean "
          "and its Doppler the block's, one start, one stamp, the shape named, one path")
    return 0


if __name__ == "__main__":
    sys.exit(main())
