"""
KRUSTY's heat shape: the precompute (stage 8, M3-6; sealed by m3/m3_6/HEAT_SHAPE_PRECOMPUTE_STATEMENT.md).

The fraction of the fuel's heat each node of the cut fuel's FE mesh carries, made ONCE from OpenMC's tally on the h14
model and shipped beside krusty_free_run_study.json as heat_shape.json - the file a meshfem connection states as `heat_shape`
{"path", "sha256"} (g4native._stated_shape). Two steps, split as the app splits its own work:

  transport - OpenMC's Python, in WSL as the OpenMC worker runs (krusty.json: Ubuntu-24.04, /opt/conda/envs/omc):
      python make_heat_shape.py transport <model.xml> <out folder> [particles batches inactive]
    The model is S1's h14 model.xml (the app's own, M2-14e's route: identical). Three tallies are added, nothing else:
    PLAIN, a CylindricalMesh on the fuel's axis alone (openmc_mesh_field's door; the bin order proven on it); FUEL, the
    same mesh and the Fuel cell (the shape: heat deposited IN the fuel - Gate's amendment of 17:31); SHARES, the Fuel
    cell and every heat pipe's cells. Under WSL's OpenMC Python the step imports the app's g4native and g4meshfield
    (numpy beside OpenMC's own; the SMOKE is where that is first measured). The score is heating-local: in a neutron-only run (this model sets no photon
    transport) it is MT=901, photon energy deposited at its birth; "heating" there is MT=301, without it (OpenMC's
    documentation, methods/energy_deposition 10.2.1 and 10.2.2).

  shape - the app's Python:
      python make_heat_shape.py shape <transport.json> <study.json> <mesh_size> <heat_shape.json>
    The study is the one the shape is for, krusty_free_run_study.json - its geometry states the fuel's contact with the
    two MLIs (Gate's rulings of 17:44 and 17:48), so its mesh is the compiled study's. The cut fuel meshed by the app's
    own steps (MeshFEMAdapter.mesh_for) from that study's whole geometry; the FUEL
    field carried onto it by map_field "conservative:linear-cell-interpolation" (non-negative barycentric shares), its
    sigma carried by the same map (an upper bound per node: sigma(sum w x) <= sum w sigma for w >= 0); normalised by
    g4native.normalised_shape; written; read back by the worker's own reader.

  fingerprint - the same meshing in a second process, printing the fingerprint only (check P5).

Every check the statement judges is printed as `ok` or `FAIL` with its numbers; a FAIL ends the step with exit 1.
"""
import hashlib
import json
import math
import re
import struct
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]                       # examples/engines/krusty -> the tree
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# -- the tally, stated (FROZEN with the statement) ---------------------------------------------------------------------
REGION = "Fuel"
R_GRID_CM = [2.0 + 0.5 * i for i in range(8)]            # 7 bins over the fuel's 2.0 - 5.5 cm
PHI_BINS = 64                                            # 5.625 degrees; a slot spans about 2.5 bins at r 5.17 cm
Z_GRID_CM = [-12.5 + 1.0 * i for i in range(26)]         # 25 bins over the fuel's 25 cm
ORIGIN_CM = [0.0, 0.0, 0.0]                              # the fuel's centre in the model (krusty_study.json: Fuel pos)
SCORE = "heating-local"
STRENGTH = 1.0                                           # per source particle; the shape is normalised, so it cancels
PIPES = tuple(f"{kind}{i}" for i in range(8) for kind in ("HeatPipe", "Pool", "Vapour"))
OPENMC = "/opt/conda/envs/omc/bin/openmc"                # krusty.json's executable
ELECTRONVOLT = 1.602176634e-19                           # as g4native.openmc_mesh_field
EPS = 2.220446049250313e-16
NODE_TOL = 1e-7                                          # m: OpenCASCADE's Precision::Confusion (g4volmesh.TOUCH_TOLERANCE)
MAP = "conservative:linear-cell-interpolation"

failures = []


def check(label, ok, said):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}: {said}", flush=True)
    if not ok:
        failures.append(label)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# -- the pure parts (tests/test_make_heat_shape.py) --------------------------------------------------------------------
def finite(value):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"not a finite number: {value!r}")
    return value


def field_from_bins(indices, centroids, volumes, means, origin, region, strength, name):
    """A heat_source MeshField's dict built from a mesh tally's bins EXACTLY as g4native.openmc_mesh_field builds it -
    the same expressions in the same order - for a tally that door refuses (more than one filter). Check P2 proves the
    two equal bit for bit on the plain tally."""
    import g4meshfield
    if len(indices) != len(means):
        raise ValueError(f"{len(means)} values for {len(indices)} bins: something other than position splits them")
    points, measures, values = [], [], []
    for (i, j, k), mean in zip(indices, means):
        centre = centroids[i - 1, j - 1, k - 1]
        points.append([(float(centre[a]) - float(origin[a])) / 100.0 for a in range(3)])
        measures.append(float(volumes[i - 1, j - 1, k - 1]) * 1e-6)
        values.append(finite(mean) * strength * ELECTRONVOLT)
    field = g4meshfield.MeshField(
        g4meshfield.Mesh(region, "body", points, "vertex", measures=measures, support="body", name=name),
        values, "total", "cell", body=region)
    trouble = field.problems(name)
    if trouble:
        raise ValueError("; ".join(trouble))
    return field.to_dict()


def bitwise_mismatches(a, b):
    """The indices where two lists of doubles differ in any bit (-0.0 and 0.0 differ), or a length."""
    if len(a) != len(b):
        return [f"lengths {len(a)} and {len(b)}"]
    pack = struct.Struct("<d").pack
    return [i for i, (x, y) in enumerate(zip(a, b)) if pack(float(x)) != pack(float(y))]


def same_field(one, other):
    """(points, measures, values) mismatches between two MeshField dicts, each as bitwise_mismatches gives them."""
    def flat(field, key):
        if key == "values":
            return list(field["values"])
        mesh = field["mesh"]
        if key == "points":
            return [x for p in mesh["points"] for x in p]
        return list(mesh["measures"])
    return {key: bitwise_mismatches(flat(one, key), flat(other, key)) for key in ("points", "measures", "values")}


def carry(field_dict, sigma_dict, target):
    """The field and its sigma carried onto `target` by the same map - the same spec between the same two meshes. Each
    is linear with non-negative shares, so the carried sigma at a node bounds the sigma of the carried value there,
    whatever the bins' correlations."""
    import g4mapping
    from g4meshfield import MeshField
    values = g4mapping.map_field(MeshField.from_dict(field_dict), target, MAP, label="the fuel's heat")
    sigma = g4mapping.map_field(MeshField.from_dict(sigma_dict), target, MAP, label="the fuel's heat's sigma")
    return values, sigma


def transfer_said(field):
    """A carried field's transfer record as JSON. map_field hands it read-only (g4meshfield._frozen: a
    MappingProxyType), which json.dumps refuses; default=dict thaws each mapping."""
    return json.dumps(field.transfer, default=dict)


def outside_every_tet(points, mesh_points, cells, tolerance=1e-12):
    """The indices of `points` that lie in no tetrahedron of the mesh (barycentric coordinates each >= -tolerance),
    found through a bucket grid of the tetrahedra's bounding boxes."""
    import numpy as np
    xyz = np.asarray(mesh_points, dtype=float)
    tets = np.asarray(cells, dtype=int)
    corners = xyz[tets]                                         # (n, 4, 3)
    low, high = corners.min(axis=1), corners.max(axis=1)
    size = float(np.max(high - low)) or 1.0
    origin = xyz.min(axis=0)
    buckets = {}
    first, last = np.floor((low - origin) / size).astype(int), np.floor((high - origin) / size).astype(int)
    for t in range(len(tets)):
        for a in range(first[t, 0], last[t, 0] + 1):
            for b in range(first[t, 1], last[t, 1] + 1):
                for c in range(first[t, 2], last[t, 2] + 1):
                    buckets.setdefault((a, b, c), []).append(t)
    outside = []
    for index, point in enumerate(np.asarray(points, dtype=float)):
        key = tuple(int(v) for v in np.floor((point - origin) / size))
        found = False
        for t in buckets.get(key, ()):
            a, b, c, d = corners[t]
            matrix = np.column_stack((b - a, c - a, d - a))
            try:
                l1, l2, l3 = np.linalg.solve(matrix, point - a)
            except np.linalg.LinAlgError:
                continue
            if min(l1, l2, l3, 1.0 - l1 - l2 - l3) >= -tolerance:
                found = True
                break
        if not found:
            outside.append(index)
    return outside


def in_the_tally_mesh(points, r_low, r_high, half_z, tolerance):
    """The indices of FE points (m) beyond the tally mesh's annulus about the z axis (cm grids given in m)."""
    beyond = []
    for index, (x, y, z) in enumerate(points):
        r = math.hypot(x, y)
        if r < r_low - tolerance or r > r_high + tolerance or abs(z) > half_z + tolerance:
            beyond.append(index)
    return beyond


def shape_file(fractions, fingerprint, said):
    """heat_shape.json's bytes: what g4native._stated_shape reads, and a line of provenance."""
    stamp = [int(fingerprint[i:i + 8], 16) for i in range(0, 24, 8)]
    return json.dumps({"fractions": fractions, "fingerprint": stamp, "said": said}).encode("utf-8")


def judged_fractions(fractions, nodes):
    """P3 and P4: |fsum - 1| <= eps - the sum T is fsum's, within eps/2 of itself; each quotient within eps/2 of
    itself; so the fractions' exact sum is within eps / (1 - eps/2) of 1, and fsum's one rounding to the nearest
    double lands on 1 - eps, 1 - eps/2, 1 or 1 + eps (the statement's section 1a); every fraction >= 0, one per node."""
    total = math.fsum(fractions)
    return [("P3 fsum(fractions) - 1", abs(total - 1.0) <= EPS, f"{total - 1.0!r} against eps {EPS!r}"),
            ("P4 every fraction >= 0, one per node", min(fractions) >= 0 and len(fractions) == nodes,
             f"min {min(fractions)!r}; {len(fractions)} fractions for {nodes} nodes")]


# -- the cut fuel's mesh, by the app's own steps -----------------------------------------------------------------------
def fuel_mesh(study_path, size):
    """The cut fuel meshed as MeshFEMAdapter.mesh_for meshes it (g4native 1321-1353) from the study's whole geometry."""
    import g4placement
    import g4volmesh
    geometry = json.loads(Path(study_path).read_text(encoding="utf-8"))["model"]["geometry"]
    volumes = {v["name"]: v for v in g4placement.volumes(geometry)}
    body = g4volmesh.meshed_alone(volumes[REGION], list(volumes.values()), geometry.get("interfaces"))
    body.mesh(size=float(size), min_quality=0.05)
    return body.to_mesh()


# -- transport ---------------------------------------------------------------------------------------------------------
def transport(model_xml, out, particles=None, batches=None, inactive=None):
    import openmc
    import g4native
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    model = openmc.Model.from_model_xml(str(model_xml))
    smoke = particles is not None
    if smoke:
        model.settings.particles, model.settings.batches, model.settings.inactive = particles, batches, inactive
    print(f"photon transport: {getattr(model.settings, 'photon_transport', None)!r} (None or False: neutron-only)")
    cells = {c.name: c for c in model.geometry.get_all_cells().values()}
    missing = [n for n in (REGION,) + PIPES if n not in cells]
    if missing:
        raise SystemExit(f"the model has no cells {missing}")
    mesh = openmc.CylindricalMesh(r_grid=R_GRID_CM, z_grid=Z_GRID_CM,
                                  phi_grid=[2 * math.pi * k / PHI_BINS for k in range(PHI_BINS + 1)],
                                  origin=ORIGIN_CM, name="the fuel's heat shape")
    plain = openmc.Tally(name="shape plain")
    plain.filters, plain.scores = [openmc.MeshFilter(mesh)], [SCORE]
    fuel = openmc.Tally(name="shape fuel")
    fuel.filters, fuel.scores = [openmc.MeshFilter(mesh), openmc.CellFilter([cells[REGION]])], [SCORE]
    shares = openmc.Tally(name="shape shares")
    shares.filters, shares.scores = [openmc.CellFilter([cells[REGION]] + [cells[n] for n in PIPES])], [SCORE]
    model.tallies = openmc.Tallies([plain, fuel, shares])
    model.export_to_model_xml(str(out / "model.xml"))
    started = time.time()
    with open(out / "solver.log", "w", encoding="utf-8") as log:
        done = subprocess.run([OPENMC], cwd=out, stdout=log, stderr=subprocess.STDOUT)
    seconds = time.time() - started
    if done.returncode:
        raise SystemExit(f"openmc exited {done.returncode}; its log is {out / 'solver.log'}")
    text = (out / "solver.log").read_text(encoding="utf-8", errors="replace")
    statepoint = out / f"statepoint.{model.settings.batches}.h5"
    record = {"smoke": smoke, "seconds": seconds, "model_sha256": sha256(out / "model.xml"),
              "statepoint_sha256": sha256(statepoint),
              "printed_k": re.findall(r"Combined k-effective\s*=\s*([0-9.]+) \+/- ([0-9.]+)", text),
              "threads": re.findall(r"OpenMP Threads \|\s*(\d+)", text),
              "version": re.findall(r"Version \|\s*(\S+)", text)[:1]}
    with openmc.StatePoint(str(statepoint)) as sp:
        record["k"] = [float(sp.keff.nominal_value), float(sp.keff.std_dev)]
        t_plain, t_fuel = sp.get_tally(name="shape plain"), sp.get_tally(name="shape fuel")
        t_shares = sp.get_tally(name="shape shares")
        the_mesh = t_plain.filters[0].mesh
        indices = [tuple(int(i) for i in index) for index in the_mesh.indices]
        name = f"OpenMC {type(the_mesh).__name__} {the_mesh.id}, {tuple(int(n) for n in the_mesh.dimension)} bins"
        door = g4native.openmc_mesh_field(sp, openmc, "heat_source", REGION,
                                          {"tally": t_plain.id, "origin": ORIGIN_CM}, SCORE, STRENGTH)

        def built(tally, value):
            means = tally.get_values(scores=[SCORE], value=value).flatten()
            return field_from_bins(indices, the_mesh.centroids, the_mesh.volumes, means, ORIGIN_CM, REGION,
                                   STRENGTH, name)
        own_plain = built(t_plain, "mean")
        record["P2"] = {key: len(found) for key, found in same_field(door, own_plain).items()}
        record["plain"], record["plain_sigma"] = door, built(t_plain, "std_dev")
        record["fuel"], record["fuel_sigma"] = built(t_fuel, "mean"), built(t_fuel, "std_dev")
        names = [c.name for c in [cells[REGION]] + [cells[n] for n in PIPES]]
        means = t_shares.get_values(scores=[SCORE], value="mean").flatten()
        sigmas = t_shares.get_values(scores=[SCORE], value="std_dev").flatten()
        record["shares"] = {n: [float(m) * STRENGTH * ELECTRONVOLT, float(s) * STRENGTH * ELECTRONVOLT]
                            for n, m, s in zip(names, means, sigmas)}
    (out / "transport.json").write_text(json.dumps(record), encoding="utf-8")
    print(f"transport: {seconds:.1f} s; k {record['k']!r}; printed {record['printed_k']}; threads "
          f"{record['threads']}; OpenMC {record['version']}; model.xml {record['model_sha256']}; statepoint "
          f"{record['statepoint_sha256']}")
    check("P2 the script's bins equal openmc_mesh_field's, bit for bit (points, measures, values)",
          not any(record["P2"].values()), f"mismatching entries {record['P2']}")
    return 1 if failures else 0


# -- shape -------------------------------------------------------------------------------------------------------------
def shape(transport_json, study_path, size, out_path, s1_printed=("1.025669", "0.000225")):
    import g4native
    record = json.loads(Path(transport_json).read_text(encoding="utf-8"))
    print(f"transport.json {sha256(transport_json)}: k {record['k']!r}, printed {record['printed_k']}, threads "
          f"{record['threads']}, OpenMC {record['version']}, smoke {record['smoke']}")
    if record["smoke"]:
        print("  P1 SKIPPED by name: a smoke run's k is not S1's")
    else:
        # The same form S1's figure was printed in: m2/model/run_krusty.py:40, f"k_eff = {k:.6f} +/- {s:.6f}", on
        # the worker's double (s1_record.txt 209). OpenMC's own log prints five digits; it is kept beside, not judged.
        printed = (f"{record['k'][0]:.6f}", f"{record['k'][1]:.6f}")
        check("P1 k to every printed digit of S1's h14", printed == tuple(s1_printed),
              f"{printed[0]} +/- {printed[1]} against S1's {s1_printed[0]} +/- {s1_printed[1]}; solver.log "
              f"{record['printed_k']}")
    check("P2 (from transport) the bin order", not any(record["P2"].values()), f"{record['P2']}")
    started = time.time()
    mesh = fuel_mesh(study_path, size)
    meshed = time.time() - started
    fingerprint = mesh.fingerprint()
    other = subprocess.run([sys.executable, str(Path(__file__).resolve()), "fingerprint", str(study_path), str(size)],
                           capture_output=True, text=True, encoding="utf-8")
    check("P5 a second process meshes the same fingerprint", other.stdout.strip() == fingerprint,
          f"{fingerprint} here, {other.stdout.strip() or other.stderr.strip()[-300:]} there")
    nodes = len(mesh.points)
    print(f"  the cut fuel at {size} m: {nodes} nodes, {len(mesh.cells)} tetrahedra, volume "
          f"{math.fsum(mesh.point_measures())!r} m3, fingerprint {fingerprint}; meshed in {meshed:.1f} s")
    beyond = in_the_tally_mesh(mesh.points, R_GRID_CM[0] / 100, R_GRID_CM[-1] / 100, Z_GRID_CM[-1] / 100, NODE_TOL)
    check("P6 every FE node inside the tally mesh's annulus about its axis", not beyond,
          f"{len(beyond)} beyond r [{R_GRID_CM[0]}, {R_GRID_CM[-1]}] cm, |z| <= {Z_GRID_CM[-1]} cm (+{NODE_TOL} m)")
    fuel, fuel_sigma = record["fuel"], record["fuel_sigma"]
    centroids = fuel["mesh"]["points"]
    outside = outside_every_tet(centroids, mesh.points, mesh.cells)
    print(f"  bins whose centroid is in no tetrahedron: {len(outside)} of {len(centroids)}, carrying "
          f"{math.fsum(fuel['values'][i] for i in outside)!r} of {math.fsum(fuel['values'])!r} J per source "
          f"particle (where preCICE puts them: the statement's words)")
    plain_total, fuel_total = math.fsum(record["plain"]["values"]), math.fsum(fuel["values"])
    print(f"  the mesh's heat outside the fuel (plain - fuel): {(plain_total - fuel_total) / plain_total!r} of the "
          f"plain total; the shares tally (J per source particle, mean and sigma): {record['shares']}")
    started = time.time()
    carried, sigma = carry(fuel, fuel_sigma, mesh)
    print(f"  the map {MAP}: {time.time() - started:.1f} s; transfer {transfer_said(carried)}")
    values = list(carried.values)
    fractions = g4native.normalised_shape(values)
    for label, ok, said in judged_fractions(fractions, nodes):
        check(label, ok, said)
    zero = sum(1 for v in values if v == 0)
    relative = sorted(s / v for s, v in zip(sigma.values, values) if v > 0)
    print(f"  per node: {zero} nodes with no heat; relative sigma bound max {relative[-1]!r}, median "
          f"{relative[len(relative) // 2]!r}, power-weighted {math.fsum(sigma.values) / math.fsum(values)!r}; the "
          f"total's relative sigma {math.sqrt(math.fsum(s * s for s in fuel_sigma['values'])) / fuel_total!r} "
          f"(the bins taken as independent, said)")
    said = (f"KRUSTY h14's fuel heat shape: OpenMC {record['version']} {SCORE} on a {len(R_GRID_CM) - 1} x {PHI_BINS} x "
            f"{len(Z_GRID_CM) - 1} cylindrical mesh and the Fuel cell (statepoint {record['statepoint_sha256']}), "
            f"carried by {MAP} onto the cut fuel at {size} m (fingerprint {fingerprint}), normalised by fsum")
    data = shape_file(fractions, fingerprint, said)
    Path(out_path).write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    read, stamp = g4native._stated_shape({"path": str(Path(out_path).resolve()), "sha256": digest})
    check("P7 the worker's reader loads it, unrefused, the same fractions and stamp",
          bitwise_mismatches(read, fractions) == [] and stamp == [int(fingerprint[i:i + 8], 16) for i in (0, 8, 16)],
          f"{out_path} sha256 {digest}")
    print("FAILED: " + ", ".join(failures) if failures else "PASS")
    return 1 if failures else 0


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "transport":
        extra = [int(v) for v in sys.argv[4:7]] if len(sys.argv) >= 7 else [None, None, None]
        sys.exit(transport(sys.argv[2], sys.argv[3], *extra))
    if what == "shape":
        sys.exit(shape(sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5]))
    if what == "fingerprint":
        print(fuel_mesh(sys.argv[2], float(sys.argv[3])).fingerprint())
        sys.exit(0)
    print(__doc__)
    sys.exit(2)
