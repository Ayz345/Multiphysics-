"""
Stage 8, M3-7 (C:/dev/stage8_measurements/m3/m3_7/M3_7_STATEMENT.md): ONE run of KRUSTY's 15-cent free run - the run of
record R01, or one of its bounds R02-R17, each R01 but the one thing VARIANTS names - through the real doors:
Study.load of the shipped examples/engines/krusty_free_run_study.json, compile_study, run_study, g4runfile.save. Every
input a variant changes is written into the run's own folder (inputs/) and its sha256 printed; the shipped files are
read, never written. After the run the live model's kinetics constants are printed with every digit (the statement's
J6, Gate's F1) and the saved run's two files hashed. The judged lines are the reader's (tests/read_krusty_free_run.py).

    .venv-engines/Scripts/python.exe -u tests/run_krusty_free_run.py R01 <run folder> <kinetics table>
    .venv-engines/Scripts/python.exe -u tests/run_krusty_free_run.py SMOKE <run folder>
        the smoke: a scratch input that is no run's case - mesh 0.01 m, 60 s, a uniform shape made on that mesh, and
        a scratch kinetics table whose numbers differ from PointKinetics' typed six in every entry (Gate's F2)
"""
import hashlib
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4catalog  # noqa: E402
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


def main():
    run_id, out = sys.argv[1], Path(sys.argv[2]).resolve()
    if run_id not in VARIANTS:
        raise SystemExit(f"no run {run_id}; the runs are {sorted(VARIANTS)}")
    change = VARIANTS[run_id]
    smoke = run_id == "SMOKE"
    inputs, work, saved = out / "inputs", out / "work", out / "saved"
    for folder in (inputs, work):
        folder.mkdir(parents=True, exist_ok=False)
    kinetics = scratch_kinetics(inputs) if smoke else Path(sys.argv[3]).resolve()
    started = time.time()
    said(f"== M3-7 {run_id}: {change or 'the run of record'}; the tree {ROOT}; {time.strftime('%Y-%m-%d %H:%M:%S')}")

    study = g4study.Study.load(str(ROOT / STUDY))
    shipped = json.loads((ROOT / CONNECTION).read_text(encoding="utf-8"))
    connection = dict(shipped)
    for key in ("executable", "python"):            # absolute, resolved against the shipped connection's folder
        connection[key] = str(((ROOT / CONNECTION).parent / shipped[key]).resolve())
    # THE START IS READ, never pinned (Gate's P1 ruling, condition 3): the shipped study's region temperature, the
    # shipped block's start and the shipped connection's expansion_reference are one number, or the run stops here
    read_start = float(study.spec().regions["Fuel"].temperature)
    block_start = float(json.loads((ROOT / FEEDBACK).read_text(encoding="utf-8"))["start"]["temperature"])
    said(f"   the shipped start, read: the study's Fuel {read_start!r} K, the block's start {block_start!r} K, the "
         f"connection's expansion_reference {shipped['expansion_reference']!r} K")
    if not read_start == block_start == float(shipped["expansion_reference"]):
        said("STOPPED: the shipped files state more than one start temperature")
        return 1
    t0 = float(change.get("t0", read_start))
    connection["expansion_reference"] = t0
    connection["loss"] = dict(shipped["loss"], surroundings=t0, watts=float(change.get("watts", shipped["loss"]["watts"])))
    for key in ("specific_heat", "conductivity", "expansion", "expand_every", "mesh_size"):
        if key in change:
            connection[key] = change[key]
    if change.get("shape") == "uniform":
        path, fingerprint = uniform_shape(json.loads((ROOT / STUDY).read_text(encoding="utf-8"))["model"]["geometry"],
                                          connection["mesh_size"], inputs)
        connection["heat_shape"] = {"path": str(path), "sha256": sha256(path)}
        said(f"   the uniform shape {path}, sha256 {sha256(path)}, on the mesh {fingerprint} at "
             f"{connection['mesh_size']} m")
    connection_path = inputs / "meshfem_connection.json"
    connection_path.write_text(json.dumps(connection, indent=1), encoding="utf-8")

    domain = study.domains[0]
    params = domain.params
    feedback_path = ROOT / FEEDBACK
    if t0 != shipped["expansion_reference"]:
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
    for use in study.engine_uses:
        if use.engine == "openmc":
            use.params["path"] = str(kinetics)
        else:
            use.params.update(config=str(connection_path), workdir=str(work))
    study.schedule.update(t_end=float(change.get("t_end", study.schedule["t_end"])),
                          dt=float(change.get("dt", study.schedule["dt"])))
    spec = study.spec()
    if t0 != read_start:                              # R05 / R06 alone: the start is that run's one change
        spec.regions["Fuel"].temperature = t0
    study.resolve(g4catalog.SystemView(spec))

    said(f"   inputs by sha256: study {sha256(ROOT / STUDY)} ({STUDY}); connection {sha256(connection_path)} "
         f"({connection_path}); block {sha256(feedback_path)} ({feedback_path}); kinetics table {sha256(kinetics)} "
         f"({kinetics}); shape {connection['heat_shape']['sha256']} ({connection['heat_shape']['path']})")
    said(f"   the run's constants: T0 {t0} K; rated_power {params['rated_power']!r} W; reactivity_external "
         f"{params['reactivity_external']!r} ({params['reactivity_external'] * 1e5:.4f} pcm); dt "
         f"{study.schedule['dt']!r} s; t_end {study.schedule['t_end']!r} s; expand_every {connection['expand_every']}; "
         f"expansion {connection['expansion']!r}; loss {connection['loss']}; mesh_size {connection['mesh_size']}")
    adapter = g4engine.make_adapter("meshfem", "meshfem", {"config": str(connection_path), "workdir": str(work)})
    argv, _options = adapter.worker_argv(adapter.options(), work, None)
    said(f"   the worker (F7): {argv[:2]}; the driver's g4native {Path(g4native.__file__).resolve()}; the driver's "
         f"python {sys.executable}")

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
    facts = {"domains": [[type(d).__name__, [r.name for r in d.regions(model)]] for d in model.domains],
             "engines": sorted(plan.engines), "problems": [str(p) for p in plan.problems],
             # series_for's fallback rule (g4studytypes 513-525): every recorded name it could answer for the body
             "producers": sorted(name for name in result.data
                                 if name == "temperature@Fuel" or name.endswith(".temperature@Fuel"))}
    said(f"   the plan: {facts}")
    (out / "driver.json").write_text(json.dumps({
        "run": run_id, "change": change, "t0": t0, "connection": str(connection_path), "block": str(feedback_path),
        "kinetics": str(kinetics), "work": str(work), "saved": str(saved), "plan": facts,
        "reactivity_external": params["reactivity_external"],
        "worker": {"argv": [str(a) for a in argv[:2]], "g4native": str(Path(g4native.__file__).resolve()),
                   "python": sys.executable},
        "start_notes": [str(n) for n in result.messages if "point kinetics:" in str(n)],
        "coefficients": {k: coefficients.get(k) for k in ("beta_groups", "lambda_groups", "generation_time")},
        "series": {name: list(result.series(name)) for name in result.data
                   if name.startswith("model") or name.startswith("engine")},
        "t": list(result.t)}, indent=0), encoding="utf-8")
    said(f"   driver.json {sha256(out / 'driver.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
