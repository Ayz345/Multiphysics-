"""
Stage 9, M1-2f (Gate's rulings GATE_M1_2F_READING_WORD_MSG.txt and GATE_M1_2F_STATEMENT_WORD_MSG.txt): the tier row
openmc_live_cut_fuel, by its sealed statement (C:/dev/stage9_measurements/m1/m1_2/m1_2f/OPENMC_LIVE_ROW_STATEMENT.md),
every judged bound derived in row_arithmetic_openmc_live.md beside it. KRUSTY's cut fuel, the free run's own chain,
with OpenMC LIVE through the real doors - compile_study, run_study, the engine door, g4runfile.save and load: point
kinetics publishing its power into the transient g4fem meshfem engine, shaped live by a per_step OpenMC called every
12 steps (its temperature one macro step late, its Fuel cell at the followed dimensions by S4's rule - the bottom
held, what rests on its top carried or stretched (M1-F5) - restarted from its last source), 65 s at dt 5 s.

  C1 the cadence; C2 the lag; C3 the restart; C4 the followed cells; C5 the temperature; C6 the shape's sum (the log
  line, the door's sum within B6, one field a cadence, the ledger closing); C7 the coverage and the estimators; C8 the
  plan's words; C9 the one path; C10 the saved run reopened. Every judged line prints ok/FAIL with its numbers and its
  bound. Judged on ARITHMETIC; the physics never.

    .venv-engines/Scripts/python.exe tests/check_openmc_live_cut_fuel.py            the row
    .venv-engines/Scripts/python.exe tests/check_openmc_live_cut_fuel.py --smoke    scratch inputs: 0.01 m, every 2,
                                                                                    15 s, 2,000 particles
"""
import hashlib
import json
import math
import re
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4compile  # noqa: E402
import g4fem  # noqa: E402
import g4follow  # noqa: E402
import g4native  # noqa: E402
import g4openmc_app  # noqa: E402
import g4placement  # noqa: E402
import g4runfile  # noqa: E402
import g4study  # noqa: E402
import g4studytypes  # noqa: E402
import g4wire  # noqa: E402
from g4meshfield import Mesh, MeshField  # noqa: E402

# -- the seal --------------------------------------------------------------------------------------------------------
HERE_M = Path("C:/dev/stage9_measurements/m1/m1_2/m1_2f")
SEALED = {HERE_M / "OPENMC_LIVE_ROW_STATEMENT.md": "cfa4a76762b3d64f8fd735c5391bf402c51d80c7cc6197e3d7fad7a933089720",
          HERE_M / "row_arithmetic_openmc_live.md": "89fedc41ec6dea8fbb11f291c67d5f22df867fd5f8a81203f30e04ffa09fd8c1"}

# -- the statement's numbers -----------------------------------------------------------------------------------------
STUDY = ROOT / "examples/engines/krusty_free_run_study.json"
KRUSTY = ROOT / "examples/engines/krusty"
OPENMC = ROOT / "examples/engines/krusty.json"
MESHFEM = KRUSTY / "meshfem_free_run.json"
MAP = "conservative:linear-cell-interpolation"
SMOKE = "--smoke" in sys.argv[1:]
DT = 5.0                                                    # the free run's own dt, unchanged
if SMOKE:
    SIZE, T_END, EVERY = 0.01, 15.0, 2
    PARTICLES, BATCHES, INACTIVE, RESTARTED = 2000, 12, 4, 2
else:
    SIZE, T_END, EVERY = 0.005, 65.0, 12
    PARTICLES, BATCHES, INACTIVE, RESTARTED = 20000, 30, 10, 5
GRID = {"r_bins": 7, "phi_bins": 64, "z_bins": 25}
# S4's rule (M1-F5; S4's builder f9a18e34, proved by test_openmc_followed_stack's K6): the fuel's bottom held, what
# rests on its top carried or stretched by the growth of its length
CARRIES = ["UpperMLI", "UpperReflector", "Plug1", "Plug2", "Plug3"]
STRETCHES = ["RadialMLI"] + [f"HeatPipe{i}" for i in range(8)] + [f"Vapour{i}" for i in range(8)]
RULE = {"Fuel": {"held": "z-", "carries": CARRIES, "stretches": STRETCHES}}
MOTION_TOL = 1e-12                                          # cm, test_openmc_followed_stack's K2
COVERAGE = 0.999
EPS = 2.220446049250313e-16
IDENTITY_TOL = 1e-12                                        # M3-3's identity 1, of the largest share (as one_clock)
FREE = json.loads(MESHFEM.read_text(encoding="utf-8"))
C_TABLE, K_TABLE, LOSS = FREE["specific_heat"], FREE["conductivity"], FREE["loss"]

failures = []


def check(label, ok, said):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}: {said}", flush=True)
    if not ok:
        failures.append(label)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def table(pairs, kelvin):
    """The check's own linear interpolation, stated_property's formula (as one_clock's)."""
    for (k0, v0), (k1, v1) in zip(pairs, pairs[1:]):
        if k0 <= kelvin <= k1:
            return v0 + (v1 - v0) * (kelvin - k0) / (k1 - k0)
    raise ValueError(f"{kelvin} K is outside the table")


def windows(path):
    """A worker's path as this side reads it: /mnt/c/... (the WSL runtime) is C:/..."""
    text = str(path)
    found = re.match(r"^/mnt/([a-zA-Z])/(.*)$", text)
    return Path(f"{found.group(1).upper()}:/{found.group(2)}") if found else Path(text)


# -- the case, in a temp folder ---------------------------------------------------------------------------------------
def connections(work):
    fem = dict(FREE)
    for key in ("executable", "python"):
        fem[key] = str((KRUSTY / fem[key]).resolve())
    fem["heat_shape"] = "live"
    fem["mesh_size"] = SIZE
    fem_path = work / "meshfem_live.json"
    fem_path.write_text(json.dumps(fem, indent=1), encoding="utf-8")
    omc = json.loads(OPENMC.read_text(encoding="utf-8"))
    omc.update({"follow": RULE, "carry_state": True, "restart": {"inactive": RESTARTED}, "where": ["Fuel"],
                "temperature_method": "interpolation", "particles": PARTICLES, "batches": BATCHES,
                "inactive": INACTIVE})
    omc["regions"]["Fuel"].update({"tallies": {"heat_source": 2},
                                   "meshes": {"heat_source": {"cylindrical": dict(GRID), "coverage": COVERAGE}}})
    omc_path = work / "openmc_live.json"
    omc_path.write_text(json.dumps(omc, indent=1), encoding="utf-8")
    return fem_path, omc_path


def the_study(work):
    fem_path, omc_path = connections(work)
    study = g4study.Study.load(str(STUDY))
    spec = study.spec()
    meshfem = next(u for u in study.engine_uses if u.engine == "meshfem")
    meshfem.params.update(config=str(fem_path), workdir=str(work), map={"heat_source": MAP})
    live = g4study.EngineUse("openmc", usage="per_step", produces=["heat_source"],
                             params={"config": str(omc_path), "workdir": str(work), "every": EVERY,
                                     "where": ["Fuel"], "lag": {"temperature": 1}})
    live.pinned = True
    study.engine_uses.append(live)
    study.schedule.update(t_end=T_END, dt=DT)
    return study, spec, meshfem, live


def read_calls(work, prefix):
    calls = []
    for folder in work.glob(f"{prefix}_*"):
        if not (folder / "response.json").exists():
            continue
        payload = json.loads((folder / "request.json").read_text(encoding="utf-8"))
        asked = g4wire.hydrate(payload["request"], folder)
        answered = g4wire.hydrate(json.loads((folder / "response.json").read_text(encoding="utf-8")), folder)
        wall = (folder / "response.json").stat().st_mtime - (folder / "request.json").stat().st_mtime
        calls.append({"folder": folder, "request": asked, "response": answered, "wall": wall})
    return sorted(calls, key=lambda c: c["request"]["t0"])


def wants(call, quantity):
    return any(w.get("quantity") == quantity for w in call["request"].get("wants", []))


# -- the ledger (C6 (d)): one_clock's R1a and R1b, ported with the free run's own tables and loss ------------------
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
    """m_row, the conductances at k = 1 by node (G_i at unit k), for R1a's roundings (as one_clock's)."""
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


def live_fractions(call):
    """The call's arrived field's normalised fractions, as the door makes them (g4native.normalised_shape)."""
    field = call["request"]["mesh_fields"]["heat_source"]["Fuel"]
    return g4native.normalised_shape(field["values"])


def ledger(calls):
    print(f"(C6 d) the ledger, {len(calls)} calls: one_clock's R1a closure and its two second readers, the free run's "
          f"tables and loss (meshfem_free_run.json sha256 {sha256(MESHFEM)})")
    mesh = Mesh.from_dict(calls[0]["response"]["mesh_fields"]["temperature"]["Fuel"]["mesh"])
    solid = g4fem.Solid(mesh)
    faces = Faces(mesh, solid)
    op, m_row, g_node, g_sum = operator_scales(mesh, solid)
    places = np.array(op.places[:op.states], dtype=int)
    w = np.asarray(op.measures[:op.states], dtype=float)
    n = op.states
    off_sigma = float(np.max(np.abs(faces.sigma - faces.shares)))
    off_area = float(np.max(np.abs(faces.areas - faces.shares)))
    check("(C6 d, R1b) identity 1 on this mesh's loss faces", off_sigma <= faces.tau and off_area <= faces.tau,
          f"largest |sigma - s'| {off_sigma:.3e}, |a - s'| {off_area:.3e} m2 against tau {faces.tau:.3e}")
    ta = LOSS["surroundings"]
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
        f_max = max(live_fractions(call))                    # THIS call's live largest fraction (arithmetic 2)
        c0 = np.array([table(C_TABLE, t) for t in u0])
        terms = rho * c0 * w * (u1 - u0)
        magnitude = math.fsum(np.abs(terms)) / DT
        again = math.fsum(terms) / DT
        bound_s = (n + 22) * EPS * magnitude
        check(f"(C6 d, R1a) call {index}: stored's second reader", abs(stored - again) <= bound_s,
              f"handed {stored!r} W, read {again!r} W; |diff| {abs(stored - again):.3e} <= {bound_s:.3e} W")
        x = u1_all[faces.nodes] - ta
        big_x = float(np.max(np.abs(x)))
        read = LOSS["watts"] * math.fsum(faces.shares * x) / ((LOSS["at"] - ta) * math.fsum(faces.shares))
        scale = LOSS["watts"] / (LOSS["at"] - ta)
        least = min(faces.area, math.fsum(faces.shares))
        bound_l = scale * (2 * len(faces.pairs) * faces.tau * big_x / least + (3 * faces.t_max + 12) * EPS * big_x)
        check(f"(C6 d, R1b) call {index}: the loss's second reader", abs(lost - read) <= bound_l,
              f"handed {lost!r} W, read {read!r} W; |diff| {abs(lost - read):.3e} <= {bound_l:.3e} W")
        k_max = table(K_TABLE, float(np.max(u0)))
        c_max = float(np.max(c0))
        top = float(np.max(u1))
        rhs = (float(np.max(rho * c0 * w * u0)) / DT + p_n * f_max
               + faces.h * ta * float(np.max(faces.row_sums[places])))
        b_r = n * g4fem.RESIDUAL_LIMIT * rhs
        b_e = ((n + 9) * EPS * magnitude + (n + 1) * EPS * p_n + m_row * EPS * 2 * k_max * g_sum * top
               + (m_row + 1) * EPS * top * math.fsum(rho * c_max * w / DT + 2 * k_max * g_node[places]
                                                       + faces.h * faces.row_sums[places])
               + (3 * faces.t_max + 12) * EPS * big_x * scale)
        miss = stored + lost - p_n
        check(f"(C6 d, R1a) call {index}: stored + lost against the power the request carried",
              abs(miss) <= b_r + b_e,
              f"stored {stored:.9g} + lost {lost:.9g} - P_n {p_n:.9g} = {miss:.3e} W <= B_r {b_r:.3e} + B_e "
              f"{b_e:.3e} W (f_max {f_max:.6e}, the call's live largest fraction)")


# -- the OpenMC call read back ----------------------------------------------------------------------------------------
def built(call):
    """(the call's built model read back from its model.xml, its statepoint's tallies' (name, estimator))."""
    import h5py
    import openmc
    folder = call["folder"]
    model = openmc.Model.from_model_xml(str(folder / "model.xml"))
    points = list(folder.glob("statepoint.*.h5"))
    estimators = {}
    if len(points) == 1:
        with h5py.File(points[0], "r") as f:
            for key in f["tallies"]:
                if key.startswith("tally "):
                    g = f["tallies"][key]
                    name = g["name"][()].decode() if "name" in g else ""
                    estimators[(int(key.split()[1]), name)] = g["estimator"][()].decode()
    return model, estimators, points


def fuel_cell(model):
    return next(c for c in model.geometry.get_all_cells().values() if c.name == "Fuel")


def cell_zplanes(cell):
    """The z0 of every z-plane among a built cell's surfaces."""
    return {float(s.z0) for s in cell.region.get_surfaces().values() if type(s).__name__ == "ZPlane"}


def body_zplanes(body):
    """A described body's own z-planes as _region builds them, (z0 - half_z, z0 + half_z) in cm; none for a sphere."""
    _name, shape, centre, dims, _mother = body
    return set() if shape == "sphere" else {centre[2] - dims[2], centre[2] + dims[2]}


def fuel_surfaces(cell):
    """(the radii of the z-cylinders about the cell's axis, the z-planes' z0s) among the Fuel cell's surfaces."""
    surfaces = cell.region.get_surfaces().values()
    radii = sorted(float(s.r) for s in surfaces if type(s).__name__ == "ZCylinder"
                   and abs(float(s.x0)) == 0.0 and abs(float(s.y0)) == 0.0)
    planes = sorted(float(s.z0) for s in surfaces if type(s).__name__ == "ZPlane")
    return radii, planes


def main():
    started = time.time()
    print("== the seal")
    sealed_ok = True
    for path, expected in SEALED.items():
        found = sha256(path) if path.exists() else "missing"
        print(f"  {path}: {found} {'OK' if found == expected else 'MISMATCH, expected ' + expected}")
        sealed_ok &= found == expected
    print(f"  this check: {sha256(__file__)}")
    if not sealed_ok:
        print("FAIL: the statement or its arithmetic is not the sealed one - nothing is run")
        return 1
    work = Path(tempfile.mkdtemp(prefix="openmc_live_cut_fuel_"))
    steps = int(round(T_END / DT))
    print(f"KRUSTY's cut fuel from {STUDY.name} (sha256 {sha256(STUDY)}), OpenMC live from {OPENMC.name} (sha256 "
          f"{sha256(OPENMC)}), meshfem from {MESHFEM.name}; mesh {SIZE} m, t 0-{T_END:g} s at dt {DT:g} ({steps} "
          f"steps), OpenMC every {EVERY}, {PARTICLES} particles x {BATCHES} batches ({INACTIVE} inactive, restarted "
          f"{RESTARTED}); work {work}" + ("; SMOKE: scratch inputs, not the row's case" if SMOKE else ""))
    study, spec, fem_use, omc_use = the_study(work)

    # C9 the one path, on the plan compiled as the run compiles it
    plan = g4compile.compile_study(study, spec)
    check("(C9) the compile has no problems", plan.problems == [], f"{plan.problems}")
    omc, fem = plan.engines[omc_use.id].name, plan.engines[fem_use.id].name
    model = plan.model
    macro = [b for b in model.blocks if model.blocks[b].is_macro()]
    groups = model._exchange_groups(macro)
    check("(C9) the step's groups: OpenMC, then meshfem", [g for g in groups if omc in g or fem in g] == [[omc], [fem]],
          f"{groups}")
    into = [(c.dst_port, c.lag) for c in model.connections if c.dst == omc and c.dst_port.startswith("temperature")]
    check("(C9) the temperature wires into OpenMC are lagged one step", bool(into) and all(l == 1 for _p, l in into),
          f"{into}")
    writers = [u.label() for u in study.engine_uses if "k_eff" in u.produces]
    check("(C9) k_eff's one writer is the precompute OpenMC", len(writers) == 1 and "once" in writers[0].lower(),
          f"{writers}")

    outcome = g4studytypes.run_study(study, spec)
    best = outcome.best()
    if best is None:
        print(f"\nFAIL: the study did not run: {outcome.describe()}")
        return 1
    result, run_plan = best.result, best.plan
    omc_calls = [c for c in read_calls(work, "openmc") if wants(c, "heat_source")]
    fem_calls = read_calls(work, "meshfem")
    omc_block = run_plan.model.blocks[omc]
    t_calls = [float(c["request"]["t0"]) for c in omc_calls]
    expected_t = [k * EVERY * DT for k in range(0, (steps - 1) // EVERY + 1)]

    # C1 the cadence
    check("(C1 a) OpenMC's calls, at the stated cadence", t_calls == expected_t, f"t0 {t_calls}, expected {expected_t}")
    key = next((k for k in result.data if k.startswith(omc) and k.endswith("answered_at")), None)
    held = list(result.series(key)) if key else []
    # M1-2a: a call answers at its step's start, and the last sample holds the last step's answer - so the sample at
    # t holds the t0 of the latest call at or before t, the start's sample included
    expected_held = [max(c for c in t_calls if c <= float(t) + 1e-9) for t in result.t] if t_calls else []
    check("(C1 b) its answered_at series, sample by sample: the latest call at or before each sample's t",
          held == expected_held, f"{held} against {expected_held} at t {list(result.t)}")
    check("(C1 c) meshfem: one call a step, a sample a step and the start's",
          len(fem_calls) == steps and len(result.t) == steps + 1, f"{len(fem_calls)} calls, {len(result.t)} samples")
    if len(omc_calls) != 2 or len(fem_calls) != steps:
        print("\nFAIL: the calls are not the statement's - the rest cannot be read")
        return 1
    first, second = omc_calls
    t2 = float(second["request"]["t0"])

    # C2 the lag
    start = float(spec.regions["Fuel"].temperature)
    handed1 = float(first["request"]["inputs"]["temperature"]["Fuel"])
    check("(C2 a) call 1 is handed the body's stated start, as a double", handed1 == start,
          f"handed {handed1!r}, the start {start!r}")
    said1 = [l for l in omc_block.log_lines if l.startswith("t 0 s:") and "handed one macro step late" in l
             and "temperature@Fuel" in l]
    check("(C2 a) its log says the start's", len(said1) == 1 and "the start's, no answer yet" in said1[0], f"{said1}")
    before = next(c for c in fem_calls if float(c["request"]["t0"]) == t2 - DT)
    mean = MeshField.from_dict(before["response"]["mesh_fields"]["temperature"]["Fuel"]).reduce()
    handed2 = float(second["request"]["inputs"]["temperature"]["Fuel"])
    check(f"(C2 b) call 2 is handed meshfem's volume mean of t0 = {t2 - DT:g} s, as a double", handed2 == mean,
          f"handed {handed2!r}, meshfem's field reduced {mean!r}")
    said2 = [l for l in omc_block.log_lines if l.startswith(f"t {t2:g} s:") and "temperature@Fuel" in l
             and "handed one macro step late" in l]
    check("(C2 b) its log names that answer", len(said2) == 1 and f"answer of t0 = {t2 - DT:g} s" in said2[0],
          f"{said2}")

    # C3 the restart, C4 the followed cells, C5 the temperature, C7 the coverage - each OpenMC call read back
    models = []
    for index, call in enumerate(omc_calls, start=1):
        m, estimators, points = built(call)
        models.append((m, estimators, points))
        log = call["response"].get("log", [])
        cell = fuel_cell(m)
        handed = float(call["request"]["inputs"]["temperature"]["Fuel"])
        check(f"(C5) call {index}: the Fuel cell at the handed temperature, as a double",
              float(cell.temperature) == handed, f"cell {cell.temperature!r}, handed {handed!r}")
        method = (m.settings.temperature or {}).get("method")
        points_said = [l for l in log if "interpolat" in l]
        check(f"(C5) call {index}: interpolation, and the library's points said", method == "interpolation"
              and len(points_said) == 1 and "250-2500 K" in points_said[0], f"method {method!r}; {points_said}")
        covered = [l for l in log if l.startswith("heat_source in Fuel: the mesh tally holds")]
        share = float(re.search(r"holds (\S+) of", covered[0]).group(1)) if len(covered) == 1 else None
        check(f"(C7 a) call {index}: the coverage said once, at least {COVERAGE}",
              share is not None and share >= COVERAGE, f"{covered}")
        mesh_name = g4openmc_app.mesh_tally_name("Fuel", "heat_source")
        forms = {name or f"id {tid}": est for (tid, name), est in estimators.items()
                 if name == mesh_name or tid == 2}
        check(f"(C7 b) call {index}: the mesh and cell tallies' estimators, both tracklength",
              len(forms) == 2 and set(forms.values()) == {"tracklength"}, f"{forms} (statepoint {points})")
    m1, m2 = models[0][0], models[1][0]
    check("(C3 a) call 1: its inactive and the model's own source", int(m1.settings.inactive) == INACTIVE
          and not any(type(s).__name__ == "FileSource" for s in m1.settings.source),
          f"inactive {m1.settings.inactive}, source {[type(s).__name__ for s in m1.settings.source]}")
    state1 = (first["response"].get("state") or {}).get("source") or {}
    check("(C3 b) call 1 carries its bank's digest and t0", len(state1.get("sha256") or []) == 8
          and float(state1.get("t0", -1)) == 0.0, f"{state1}")
    carried = (second["request"].get("state") or {}).get("source")
    check("(C3 c) call 2's request carries that state, value for value", carried == state1, f"{carried}")
    # The path as model.xml writes it - what OpenMC, in WSL, reads - not as openmc.FileSource resolves it on this side
    written = re.findall(r'<source type="file"[^>]*file="([^"]+)"', (second["folder"] / "model.xml").read_text(
        encoding="utf-8"))
    bank = windows(written[0]) if len(written) == 1 else None
    digest = g4native._digest_hex(state1.get("sha256") or [])
    check("(C3 c) call 2's FileSource: an absolute path, its file the digest's bank, its inactive the restart's",
          len(written) == 1 and written[0].startswith(("/", "C:", "c:")) and bank.is_file()
          and sha256(bank) == digest and int(m2.settings.inactive) == RESTARTED,
          f"written {written}; read as {bank}; sha256 {sha256(bank) if bank and bank.is_file() else None} against "
          f"{digest}; inactive {m2.settings.inactive}")
    follow1 = [l for l in omc_block.log_lines if l.startswith("t 0 s:") and "Fuel built" in l]
    radii1, planes1 = fuel_surfaces(fuel_cell(m1))
    # The values ARRIVE among the cell's axis cylinders and z-planes: its slots and any body in its bore add their
    # own, so the sets are printed whole and the stated values judged present.
    check("(C4 a) call 1: the placed Fuel, said", follow1 == ["t 0 s: Fuel built as placed: no followed dimensions "
                                                                 "handed yet"] and {2.0, 5.5} <= set(radii1)
          and {-12.5, 12.5} <= set(planes1), f"{follow1}; axis radii {radii1}, z-planes {planes1}")
    handed_dims = None
    for call in fem_calls:
        if float(call["request"]["t0"]) < t2:
            dims = ((call["response"].get("coefficients") or {}).get("followed_dimensions") or {}).get("Fuel")
            handed_dims = dims if dims is not None else handed_dims
    # (C4 b) S4's rule: every body's z-planes where the rule puts them - computed by the same doors the build uses
    # (followed_config, then g4openmc_app.bodies and _region's z0 +/- half_z) and so judged as doubles - and the rule's
    # motion against the placed bodies, judged to test_openmc_followed_stack's 1e-12 cm.
    geometry = json.loads(STUDY.read_text(encoding="utf-8"))["model"]["geometry"]
    placed = {b[0]: b for b in g4openmc_app.bodies(geometry)}
    radii2, _planes2 = fuel_surfaces(fuel_cell(m2))
    follow2 = [l for l in omc_block.log_lines if l.startswith(f"t {t2:g} s:") and "Fuel built" in l]
    held2 = [l for l in omc_block.log_lines if l.startswith(f"t {t2:g} s:") and "Fuel: held at z-" in l]
    if handed_dims is not None:
        ruled = {b[0]: b for b in g4openmc_app.bodies(
            g4follow.followed_config(geometry, {"followed_dimensions": {"Fuel": handed_dims}}, RULE)[0])}
        cells2 = {c.name: c for c in m2.geometry.get_all_cells().values()}
        # One cell a body, and build_model's own "void" around them: so the astray check below skips no body.
        bodies_only, cells_only = sorted(set(ruled) - set(cells2)), sorted(set(cells2) - set(ruled) - {"void"})
        check("(C4 b) call 2: the built model's cells are the ruled bodies and the void, one each",
              not bodies_only and not cells_only and "void" in cells2 and len(cells2) == len(ruled) + 1,
              f"{len(ruled)} bodies, {len(cells2)} cells; bodies with no cell {bodies_only or 'none'}; cells of no "
              f"body {cells_only or 'none'}; void {'void' in cells2}")
        astray = [n for n, b in ruled.items() if n in cells2 and not body_zplanes(b) <= cell_zplanes(cells2[n])]
        want_radii = sorted([ruled["Fuel"][3][1], ruled["Fuel"][3][0]])
        check("(C4 b) call 2: every body's z-planes as S4's rule puts them, as doubles; the Fuel's radii as handed; "
              "said", not astray and set(want_radii) <= set(radii2) and len(follow2) == 1
              and "at the followed dimensions" in follow2[0] and len(held2) == 1,
              f"bodies whose planes are not the rule's: {astray}; Fuel radii {want_radii} among {radii2}; "
              f"{follow2}; {held2}")
        lift = 2.0 * (ruled["Fuel"][3][2] - placed["Fuel"][3][2])
        moved = []
        for name, body in placed.items():
            if body[1] == "sphere":
                continue
            lo0, hi0 = body[2][2] - body[3][2], body[2][2] + body[3][2]
            r = ruled[name]
            lo1, hi1 = r[2][2] - r[3][2], r[2][2] + r[3][2]
            want = ((0.0, lift) if name == "Fuel" else (lift, lift) if name in CARRIES
                    else (0.0, lift) if name in STRETCHES else (0.0, 0.0))
            if abs((lo1 - lo0) - want[0]) > MOTION_TOL or abs((hi1 - hi0) - want[1]) > MOTION_TOL:
                moved.append((name, lo1 - lo0, hi1 - hi0, want))
        check("(C4 b) the rule's motion: the Fuel's bottom held and its top up by lift, the carried up by lift, the "
              "stretched tops up by lift, every other body unmoved", not moved,
              f"lift {lift!r} cm; off the rule: {moved or 'none'} (to {MOTION_TOL} cm)")
        print(f"     said: the expansion by t0 = {t2:g} s: rmax {ruled['Fuel'][3][0] - 5.5:+.3e}, rmin "
              f"{ruled['Fuel'][3][1] - 2.0:+.3e}, half_z {ruled['Fuel'][3][2] - 12.5:+.3e} cm; the lift {lift:+.3e} cm")
    else:
        check("(C4 b) call 2: the followed dimensions were handed before it", False, "no meshfem call handed them")

    # C6 the shape's sum
    print(f"(C6) the shape, {len(fem_calls)} meshfem calls")
    reference = None
    for index, call in enumerate(fem_calls, start=1):
        p_n = float(call["request"]["inputs"]["heat_source"]["Fuel"])
        log = call["response"].get("log", [])
        lines = [l for l in log if l.startswith("Fuel: the heat shaped live by the heat_source field handed this step")]
        check(f"(C6 a) call {index}: one live line, naming the power", len(lines) == 1 and f"times {p_n:.9g} W" in
              lines[0], f"{lines}")
        fractions = live_fractions(call)
        total = math.fsum(f * p_n for f in fractions)
        bound = 2 * EPS * p_n * (1 + 4 * EPS)
        check(f"(C6 b) call {index}: the door's sum against the power, within B6", abs(total - p_n) <= bound,
              f"L {total!r} - P {p_n!r} = {total - p_n:.3e} W <= {bound:.3e} W ({len(fractions)} fractions)")
        values = call["request"]["mesh_fields"]["heat_source"]["Fuel"]["values"]
        if index == 1:
            reference = list(values)
        early = float(call["request"]["t0"]) < t2
        check(f"(C6 c) call {index}: {'call 1' if early else 'OpenMC call 2'}'s field",
              (list(values) == reference) == early, f"{'the same as' if list(values) == reference else 'not'} call "
                                                     f"1's, value for value")
    ledger(fem_calls)

    # C8 the plan's words
    notes = list(run_plan.notes)
    shape = [n for n in notes if "its shape live from" in n]
    label = [n for n in notes if "tally normalisation, not the power" in n]
    check("(C8) the plan says where the number and the shape come from", len(shape) == 1 and MAP in shape[0],
          f"{shape}")
    check("(C8) the plan labels OpenMC's own scalar heat_source", len(label) == 1, f"{label}")
    check("(C8) the plan's problems", list(run_plan.problems) == [], f"{run_plan.problems}")

    # C10 the saved run, reopened
    saved = g4runfile.save(run_plan, result, folder=str(work / "saved"))
    back = g4runfile.load(str(work / "saved"))
    held_back = list(back.series(key)) if key else []
    check("(C10 a) the reopened run's answered_at, value for value", held_back == held, f"{held_back}")
    account = getattr(back, "account", {}) or {}
    back_notes = list(account.get("notes", []))
    check("(C10 b) the reopened run's account holds the two lines", back_notes.count(shape[0] if shape else None) == 1
          and back_notes.count(label[0] if label else None) == 1 and list(account.get("problems", [])) == [],
          f"{len(back_notes)} notes, problems {account.get('problems')}")
    fields = Path(work / "saved" / g4runfile.FIELDS_FILE)
    print(f"     said (C10 c): the fields file {fields}, sha256 {sha256(fields) if fields.exists() else 'none'}; on "
          f"saving: {getattr(saved, 'said', '')!s:.300}")

    # said, not judged
    for index, call in enumerate(omc_calls, start=1):
        solver = (call["folder"] / "solver.log")
        text = solver.read_text(encoding="utf-8", errors="replace") if solver.exists() else ""
        threads = re.findall(r"OpenMP Threads \|\s*(\d+)", text)
        k = (call["response"].get("values") or {}).get("k_eff")
        print(f"     said: OpenMC call {index} at t0 {call['request']['t0']:g} s: wall {call['wall']:.1f} s, threads "
              f"{threads[:1]}, k_eff {k!r} (never judged here)")
    walls = [c["wall"] for c in fem_calls]
    print(f"     said: meshfem walls {min(walls):.1f}-{max(walls):.1f} s a call, {math.fsum(walls):.1f} s in all; the "
          f"memory: the U6 sampler beside the row (its host's)")
    mean_key = next((k for k in result.data if k.startswith(fem) and k.endswith("temperature@Fuel")), None)
    if mean_key:
        print(f"     said: the fuel's mean at the end {list(result.series(mean_key))[-1]:.6f} K; the power "
              f"{list(result.series('model.heat_source@Fuel'))[-1]:.9g} W")
    print(f"\nthe whole check: {time.time() - started:.1f} s; work {work}")
    print("RESULT: " + ("PASS" if not failures else f"FAIL - {len(failures)}: {failures}"))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
