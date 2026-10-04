"""
Reviewer's probes for stage 7, milestone 3, round 1 (commit afcc3dc).

Run from the repository root:  python tests/repro_stage7_review5.py [K1 K2 ...]
Each probe prints what the code does and never asserts; a refusal is printed
as an outcome. K3 needs h5py (the app's Python has it from this milestone).

  K1  the ceiling's "store" and "wire, with the file" against the app's own
      path: MeshField.to_dict -> g4wire.dehydrate and back, and the parent's
      Response.from_dict (which validates the mesh); small size, ratios
  K2  a value set by its key alone on a FIELD question: Vary's
      `open.<quantity>.<where>` (g4studytypes) and the sweep's `owner_of`
  K3  the wire's tier row with no independent reader: what the tier records
  K4  the worker paragraph of ENGINE_INTEGRATIONS against a wire with a mesh
"""
import json
import math
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
os.chdir(ROOT)


def key_only():
    import g4catalog, g4study, g4studytypes
    shipped = g4study.Study.load(os.path.join("examples", "engines", "slab_too_hot_study.json"))
    spec = shipped.spec()
    view = g4catalog.SystemView(spec)
    s = g4study.Study("k1")
    s.goals = [g4study.Goal("hottest on x+", "temperature", ["Slab"], reduce="max(x+)", id="g1")]
    s.resolve(view)
    print("  open:", [(o.kind, o.quantity, o.where) for o in s.open])
    for value in (300.0, 900.0):
        t = g4study.Study.from_dict(json.loads(json.dumps(s.to_dict())))
        try:
            ok = g4studytypes.apply_assignment(t, "open.temperature.Slab", value)
        except Exception as e:
            ok = f"{type(e).__name__}: {e}"
        held = [(o.kind, o.answer, o.answered()) for o in t.open
                if (o.quantity, o.where) == ("temperature", "Slab")]
        print(f"  apply_assignment(open.temperature.Slab, {value}) -> {ok!r}; "
              f"the hole it wrote (kind, answer, answered): {held}")
        print(f"     read_assignment says the study's own level is "
              f"{g4studytypes.read_assignment(t, 'open.temperature.Slab')!r}")
    # the sweep's owner_of, on a field question holding a number
    import reopen_sweep
    t = g4study.Study.from_dict(json.loads(json.dumps(s.to_dict())))
    for o in t.open:
        if o.kind == "field":
            o.answer = 300.0
    t.domains = []          # nothing computes it, so the holes are what is left
    print("  reopen_sweep.owner_of(temperature, Slab) with a number on the FIELD "
          "question and no domain:", repr(reopen_sweep.owner_of(t, "temperature", "Slab", view)))
    print("  g4study's own rule (Open.answered) for that hole:",
          [o.answered() for o in t.open if o.kind == "field"])


def docs():
    text = open("ENGINE_INTEGRATIONS.md", encoding="utf-8").read()
    at = text.find("a distribution's own `python3` is enough")
    print("  ENGINE_INTEGRATIONS says:", repr(text[max(0, at - 120):at + 160]) if at >= 0 else "(sentence not found)")
    print("  mentions of h5py in ENGINE_INTEGRATIONS:", text.count("h5py"),
          "| of python3-h5py:", text.count("python3-h5py"))
    import g4native
    for cls in ("MeshedHeatAdapter", "CalculixAdapter", "OpenFOAMAdapter", "OpenMCAdapter"):
        print(f"  {cls}.carries_mesh is defined:", hasattr(getattr(g4native, cls), "carries_mesh"))
    try:
        import g4wire
        g4wire._h5py.__globals__  # noqa
        msg = None
        try:
            raise g4wire.WireError("x")
        except g4wire.WireError:
            pass
        import builtins
        real = builtins.__import__

        def no_h5py(name, *a, **k):
            if name == "h5py":
                raise ImportError("no h5py")
            return real(name, *a, **k)
        builtins.__import__ = no_h5py
        try:
            g4wire._h5py("the worker, reading")
        except g4wire.WireError as e:
            msg = str(e)
        finally:
            builtins.__import__ = real
        print("  the refusal a worker without h5py gives:", repr(msg))
    except Exception as e:
        print("  RAISED", type(e).__name__, e)


def store():
    import numpy as np
    import h5py
    import g4meshfield, g4wire
    n = 20                                           # n^3 points, a structured box of tets
    pts = [(i / n, j / n, k / n) for k in range(n + 1) for j in range(n + 1) for i in range(n + 1)]
    idx = lambda i, j, k: i + (n + 1) * (j + (n + 1) * k)
    cells = []
    for k in range(n):
        for j in range(n):
            for i in range(n):
                a, b, c, d = idx(i, j, k), idx(i + 1, j, k), idx(i, j + 1, k), idx(i + 1, j + 1, k)
                e, f, g, h = idx(i, j, k + 1), idx(i + 1, j, k + 1), idx(i, j + 1, k + 1), idx(i + 1, j + 1, k + 1)
                cells += [(a, b, d, h), (a, d, c, h), (a, c, g, h), (a, g, e, h), (a, e, f, h), (a, f, b, h)]
    mesh = g4meshfield.Mesh("Box", "body", pts, "tetra", cells)
    fields = [g4meshfield.MeshField(mesh, [300.0 + p[0] + s for p in mesh.points], "local", "point", body="Box")
              for s in range(5)]
    folder = tempfile.mkdtemp(prefix="k3_")
    t0 = time.perf_counter()
    with h5py.File(os.path.join(folder, "raw.h5"), "w") as f:
        f.create_dataset("Points", data=np.asarray(mesh.points))
        f.create_dataset("Connectivity", data=np.asarray(mesh.cells, dtype=np.int64).ravel())
        f.create_dataset("T", data=np.concatenate([np.asarray(x.values) for x in fields]))
    raw = time.perf_counter() - t0
    t0 = time.perf_counter()
    for s, x in enumerate(fields):
        d = g4wire.dehydrate({"mesh_fields": {"temperature": {"Box": x.to_dict()}}},
                             os.path.join(folder, f"s{s}.vtkhdf"))
        json.dumps(d)
    app = time.perf_counter() - t0
    print(f"  {len(mesh.points)} points, {len(mesh.cells)} tets, 5 snapshots, WRITE only:")
    print(f"     the ceiling's store part (numpy arrays into h5py):           {raw:.4f} s")
    print(f"     the app's own path (MeshField.to_dict -> g4wire.dehydrate): {app:.4f} s")
    print(f"     ratio {app / raw:.0f}x - a ratio on whatever else this machine runs")
    import g4engine
    data = json.loads(json.dumps({"values": {}, "mesh_fields": {"temperature": {"Box": fields[0].to_dict()}}}))
    t0 = time.perf_counter()
    g4meshfield.MeshField.from_dict(data["mesh_fields"]["temperature"]["Box"])
    alone = time.perf_counter() - t0
    t0 = time.perf_counter()
    g4engine.Response.from_dict(data)
    whole = time.perf_counter() - t0
    print(f"  the parent's read of one response: MeshField.from_dict alone {alone:.4f} s "
          f"(what the ceiling timed); Response.from_dict {whole:.4f} s (what "
          f"NativeAdapter.evaluate runs - it validates the mesh)")


def tier_row():
    env = dict(os.environ, G4_VTK_PYTHON=os.path.join(tempfile.gettempdir(), "no_such_venv", "python.exe"))
    done = subprocess.run([sys.executable, os.path.join("tests", "check_wire_container.py")],
                          capture_output=True, text=True, env=env, timeout=600)
    lines = [l for l in (done.stdout + done.stderr).splitlines() if l.strip()]
    print("  exit code:", done.returncode)
    for l in lines[-6:]:
        print("   |", l)
    import run_engines
    print("  what the tier makes of exit 0: PASS (run_engines.run_script returns PASS "
          "for returncode 0 whatever the check skipped); its NOT_HERE markers:",
          getattr(run_engines, "NOT_HERE", "?"))


PROBES = {"K1": store, "K2": key_only, "K3": tier_row, "K4": docs}
if __name__ == "__main__":
    for name in (sys.argv[1:] or PROBES):
        print(f"\n=== {name}: {PROBES[name].__doc__ or ''}")
        try:
            PROBES[name]()
        except Exception as e:
            print(f"  RAISED {type(e).__name__}: {e}")
