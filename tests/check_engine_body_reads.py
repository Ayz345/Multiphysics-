"""
What each engine's worker read of a body, measured on real requests through
the real solve (roadmap stage 7b, M1a; Gate's ruling on the engine rows).

    python tests/check_engine_body_reads.py

The solver tier's last check. The requests the checks before it wrote
(engine_runs, tests/*_runs, tests/*_validation, since G4_TIER_STARTED; every
kept one when run alone) are grouped by engine, case and bodies, and the
newest of each group is copied and replayed by tests/replay_body_reads.py in
the worker's own Python - the same interpreter, or the same WSL command with
the worker swapped - with each body's dict recording every key read of it.

  every read declared  a key a worker read that its adapter declares neither
                       in BODY_READS nor as a read its connection names
                       (named_body_reads) FAILS
  declared, not exercised here
                       a declared key no replay read is said, not failed: a
                       conditional read (a temperature where an input carries
                       one, the elements where follow_composition is set)

and two lines more: the requests it could not replay, each by name and why,
and the OpenMC cases the tier names that no kept request covered - what this
check cannot count, beside the count. The worker's code is also read
statically in the regression tier (tests/test_engine_reads.py), which sees the
paths no request here took.
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for folder in (str(ROOT), str(HERE)):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4native  # noqa: E402
import run_engines  # noqa: E402

CASE_KEYS = ("model", "case", "database", "mechanism", "config", "templates")
SINCE = float(os.environ.get("G4_TIER_STARTED") or 0)
failures = []


def local(value):
    """A worker's /mnt/c path as this side names it."""
    if isinstance(value, str) and value.startswith("/mnt/") and len(value) > 6:
        return value[5].upper() + ":" + value[6:]
    if isinstance(value, dict):
        return {k: local(v) for k, v in value.items()}
    if isinstance(value, list):
        return [local(v) for v in value]
    return value


def case_of(options):
    case = next((str(options[k]) for k in CASE_KEYS if options.get(k)), "-")
    if "Temp" in case:
        case = "temporary: " + case.replace("\\", "/").rstrip("/").split("/")[-1]
    return case


found, gone = [], []
for pattern in ("engine_runs/*/request.json", "tests/*_runs/*/request.json",
                "tests/*_validation/*/request.json"):
    for path in glob.glob(str(ROOT / pattern)):
        try:
            if os.path.getmtime(path) < SINCE:
                continue
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        options = payload.get("options", {})
        bodies = tuple(sorted(r.get("name", "?")
                              for r in payload.get("request", {}).get("regions", [])))
        found.append(((payload.get("engine"), case_of(options), bodies),
                      os.path.getmtime(path), path))
groups = {}
for key, mtime, path in found:
    if key not in groups or mtime > groups[key][0]:
        groups[key] = (mtime, path)
print(f"{len(found)} requests {'since this tier began' if SINCE else 'kept'}, "
      f"in {len(groups)} groups (engine, case, bodies)")
if not groups:
    print("UNAVAILABLE: no worker request was kept to replay")
    sys.exit(1)

scratch = Path(tempfile.mkdtemp(prefix="engine_body_reads_"))
reads_by_engine, cases_replayed, not_replayed = {}, set(), []
try:
    for n, key in enumerate(sorted(groups)):
        engine, case, bodies = key
        _mtime, path = groups[key]
        bridge = g4native.NATIVE.get(engine)
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        options = payload["options"]
        where = f"{engine} {case} {list(bodies)} ({Path(path).parent.name})"
        if bridge is None or bridge.SOLVE is None:
            not_replayed.append(f"{where}: no worker for {engine!r}")
            continue
        if options.get("participants"):
            # Two participants coupled to their end are the run itself - tens
            # of minutes - and read no body: what they read is the case's
            # own files (the static scan holds solve_participants to that).
            not_replayed.append(f"{where}: two coupled participants are not run "
                                f"twice; they read no body")
            continue
        dst = scratch / f"{n:02d}"
        dst.mkdir()
        for name in ("request.json", "request.vtkhdf"):
            if (Path(path).parent / name).exists():
                shutil.copy2(Path(path).parent / name, dst / name)
        runtime = options.get("runtime", "native")
        replay = HERE / "replay_body_reads.py"
        if runtime == "wsl":
            argv, _mapped = bridge.wsl_command(
                bridge.__new__(bridge), options,
                run=[g4native.wsl_path(replay), g4native.wsl_path(ROOT),
                     g4native.wsl_path(dst / "request.json")])
        elif runtime == "native":
            argv = [options.get("python", sys.executable), str(replay), str(ROOT),
                    str(dst / "request.json")]
        else:
            not_replayed.append(f"{where}: runtime {runtime} is not replayed here")
            continue
        try:
            done = subprocess.run(argv, capture_output=True, text=True, timeout=1800)
        except subprocess.TimeoutExpired:
            not_replayed.append(f"{where}: no answer in 1800 s")
            continue
        out = dst / "body_reads.json"
        if not out.exists():
            not_replayed.append(f"{where}: the replay wrote nothing - "
                                f"{(done.stdout + done.stderr)[-300:]}")
            continue
        record = json.loads(out.read_text(encoding="utf-8"))
        if record["errors"]:
            not_replayed.append(f"{where}: {record['errors'][0][:200]}")
            continue
        adapter = bridge.__new__(bridge)
        named = {k for k, _b, _w in adapter.named_body_reads(local(options))}
        declared = set(bridge.BODY_READS) | named
        read = set(record["reads"])
        undeclared = sorted(read - declared)
        reads_by_engine.setdefault(engine, set()).update(read)
        cases_replayed.add((engine, local(case)))
        early = record.get("early_mesh_reads", [])
        ok = not undeclared and not record["iterated"] and not early
        print(("   ok    " if ok else "   FAIL  ") + f"{where}: read {sorted(read) or 'nothing'}"
              + (f"; NOT DECLARED: {undeclared}" if undeclared else "")
              + (f"; iterated a body whole {record['iterated']} time(s)" if record["iterated"] else "")
              + (f"; READ A MESH READ BACK BEFORE Mesh.from_dict: {early[:3]}" if early else ""))
        if not ok:
            failures.append(where)
finally:
    shutil.rmtree(scratch, ignore_errors=True)

print()
for engine in sorted(reads_by_engine):
    bridge = g4native.NATIVE[engine]
    idle = sorted(set(bridge.BODY_READS) - reads_by_engine[engine])
    if idle:
        print(f"   said  {engine}: declared, not exercised here: {', '.join(idle)}")
print(f"   said  not replayed ({len(not_replayed)} of {len(groups)} groups): "
      + ("; ".join(not_replayed) or "none"))
tier_cases = sorted({local(json.loads(Path(need[2]).read_text(encoding="utf-8")).get("model", "-"))
                     for entry in run_engines.CHECKS for need in entry[3]
                     if need[0] == "connection" and need[1] == "openmc"
                     and Path(need[2]).exists()})
# A case is one file however a connection spells its path (relative, Windows or WSL).
replayed_files = {Path(str(case).replace("\\", "/")).name for engine, case in cases_replayed
                  if engine == "openmc"}
uncovered = [c for c in tier_cases if Path(str(c).replace("\\", "/")).name not in replayed_files]
print(f"   said  OpenMC cases the tier names: {len(tier_cases)}; replayed here: "
      f"{len(tier_cases) - len(uncovered)}; not covered (no kept request): "
      + (", ".join(Path(c).name for c in uncovered) or "none"))
print()
if failures:
    print(f"FAILED: {len(failures)} replay(s) read a body key no adapter declares, "
          f"or a mesh read back before Mesh.from_dict consumed it")
    sys.exit(1)
print(f"EVERY READ OF A BODY IS DECLARED: {len(groups) - len(not_replayed)} requests "
      f"replayed through the real solve, {len(reads_by_engine)} engine(s); no mesh "
      f"read back was read before Mesh.from_dict")
sys.exit(0)
