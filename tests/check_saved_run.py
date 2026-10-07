"""
Study 28 saved to disk and read back as the run it was, and its fields file
read by a reader that is not ours (roadmap stage 7b, M1a; Gate's C2(b) and
C2(e)).

    python tests/check_saved_run.py

1. Study 28 runs (OpenMC through WSL, preCICE, meshfem), is saved by
   `g4runfile.save` and read back by `g4runfile.load`: every written attribute
   of the result, every field sample, every signal's series, the largest
   value of each field and where it is, and every balance, bit for bit.
2. VTK's own vtkHDFReader, in `.venv-vtk` (or G4_VTK_PYTHON) as the wire's
   check uses it, opens the saved run's fields.vtkhdf, and each field's
   values there are compared bit for bit with the run's. Where VTK is not on
   this machine that part SKIPS BY NAME, and the line says so.

The regression tier asserts the same of study 27, study 07 and the slab
(tests/test_saved_run.py); this is the study that needs a solver.
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for folder in (str(ROOT), str(HERE)):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4blocks                                   # noqa: E402,F401
import g4compile                                  # noqa: E402
import g4meshfield                                # noqa: E402
import g4runfile                                  # noqa: E402
import g4study                                    # noqa: E402
from test_saved_run import bits, differences, field_as_data   # noqa: E402

STUDY = ROOT / "studies" / "28_coupled_pin.json"
# VTK's reader as tests/check_wire_container.py finds and drives it (that file
# is a script, so it is not imported).
VTK_VENV = ROOT / ".venv-vtk"
VTK_PYTHON = Path(os.environ.get("G4_VTK_PYTHON") or next(
    (p for p in (VTK_VENV / "Scripts" / "python.exe", VTK_VENV / "bin" / "python")
     if p.exists()), VTK_VENV / "Scripts" / "python.exe"))
VTK_READER = r'''
import json, sys
import numpy as np
import vtk
from vtk.util.numpy_support import vtk_to_numpy
path, reference = sys.argv[1], json.load(open(sys.argv[2]))
r = vtk.vtkHDFReader(); r.SetFileName(path); r.Update()
out = r.GetOutputDataObject(0)
grids = []
it = out.NewIterator(); it.InitTraversal()
while not it.IsDoneWithTraversal():
    grids.append(it.GetCurrentDataObject()); it.GoToNextItem()
print("read by", out.GetClassName(), "with", len(grids), "block(s), VTK", vtk.vtkVersion.GetVTKVersion())
for name, want in reference.items():
    block, where, array = name.split("/")
    g = grids[int(block[len("block"):])]
    if array == "Points":
        got = vtk_to_numpy(g.GetPoints().GetData())
    elif array == "Connectivity":
        got = vtk_to_numpy(g.GetCells().GetConnectivityArray())
    else:
        data = (g.GetPointData() if where == "PointData" else g.GetCellData()).GetArray(array)
        got = vtk_to_numpy(data)
    want = np.asarray(want, dtype=got.dtype).reshape(got.shape)
    print(("BIT-EXACT " if np.array_equal(got, want) else "DIFFERS ") + name, got.shape)
'''

failures, skips = [], []


def check(ok, said):
    print(("   ok    " if ok else "   FAIL  ") + said)
    if not ok:
        failures.append(said)


folder = Path(tempfile.mkdtemp(prefix="saved_run_28_"))
try:
    study = g4study.Study.load(str(STUDY))
    plan = g4compile.compile_study(study, study.spec())
    if plan.unavailable:
        print("UNAVAILABLE: study 28 cannot run here - " + "; ".join(plan.unavailable))
        sys.exit(1)
    check(not plan.problems, f"study 28 compiles ({plan.problems[:2]})")
    result = plan.run()
    saved_at = folder / "run"
    saved = g4runfile.save(plan, result, str(saved_at))
    print("  " + saved.said)
    back = g4runfile.load(saved.folder, study=study)

    print("1. Read back bit for bit")
    for name in g4runfile.WRITTEN:
        found = differences(getattr(result, name), getattr(back, name), name)
        check(not found, f"{name}: as the run gave it" + (f" - {found[:3]}" if found else ""))
    meshed = 0
    for name, series in result.fields.items():
        again = back.fields.get(name, [])
        found = [] if len(series) == len(again) else [f"{len(series)} samples, {len(again)} back"]
        for (t, field), (t2, field2) in zip(series, again):
            if bits(t) != bits(t2) or type(field) is not type(field2):
                found.append(f"sample at {t!r}")
            found += differences(field_as_data(field), field_as_data(field2), name)
        meshed += isinstance(series[0][1], g4meshfield.MeshField)
        check(not found, f"field {name}: {len(series)} samples" + (f" - {found[:3]}" if found else ""))
        try:
            a = result.hottest(name)
        except g4meshfield.MeshFieldError as refused:
            # A field of amounts per location has no largest value of the
            # body's own: the saved run refuses it in the same words.
            try:
                back.hottest(name)
                check(False, f"field {name}: the run refused its largest value, the saved run did not")
            except g4meshfield.MeshFieldError as again:
                check(str(again) == str(refused), f"field {name}: its largest value refused "
                                                  f"as the run refused it")
            continue
        b = back.hottest(name)
        same = bits(a[0]) == bits(b[0]) and bits(a[2]) == bits(b[2]) and (
            not differences([getattr(a[1], k) for k in g4meshfield.Place.__slots__],
                            [getattr(b[1], k) for k in g4meshfield.Place.__slots__])
            if isinstance(a[1], g4meshfield.Place) else bits(a[1]) == bits(b[1]))
        check(same, f"field {name}: its largest value and where it is")
    check(meshed > 0, f"{meshed} of the fields are on a mesh, through {g4runfile.FIELDS_FILE}")
    check(back.said == [], f"nothing said on reopen ({back.said[:2]})")
    fuel = back.materials["bodies"]["Fuel"]
    engines = sorted(block.name for block in plan.engines.values())
    check(isinstance(fuel["read_by"], list) and set(engines) <= set(fuel["read_by"]),
          f"the Fuel is said to be read by {fuel['read_by']} (its engine uses: {engines})")

    print("2. VTK's own reader")
    if not VTK_PYTHON.exists():
        print(f"   SKIP  VTK's reader: no venv at {VTK_PYTHON} (G4_VTK_PYTHON names it)")
        skips.append("VTK's reader")
    else:
        record = g4runfile.read_record(saved.folder)
        want = {}
        for name, entries in record["fields"]["series"].items():
            for index, entry in enumerate(entries):
                if "mesh" in entry:
                    ref = record["fields"]["wire"][name][entry["mesh"]]["values"]["$array"]
                    want[ref] = list(result.fields[name][index][1].values)
        (folder / "want.json").write_text(json.dumps(want), encoding="utf-8")
        (folder / "vtk_reader.py").write_text(VTK_READER, encoding="utf-8")
        import subprocess
        done = subprocess.run([str(VTK_PYTHON), str(folder / "vtk_reader.py"),
                               str(Path(saved.folder) / g4runfile.FIELDS_FILE),
                               str(folder / "want.json")],
                              capture_output=True, text=True, timeout=300)
        lines = [l for l in done.stdout.splitlines() if l.startswith(("BIT-EXACT", "DIFFERS"))]
        print("  " + (done.stdout.splitlines() or ["(nothing)"])[0])
        check(done.returncode == 0 and len(lines) == len(want) and
              all(l.startswith("BIT-EXACT") for l in lines),
              f"VTK reads the saved run's {g4runfile.FIELDS_FILE}: {len(lines)} of "
              f"{len(want)} field samples bit for bit"
              + (f" ({done.stderr[-300:]})" if done.returncode else ""))
finally:
    shutil.rmtree(folder, ignore_errors=True)

print()
if failures:
    print(f"FAILED: {len(failures)} of the checks above")
    sys.exit(1)
print("STUDY 28 IS SAVED AND READ BACK AS IT RAN"
      + ("; VTK's reader skipped by name" if skips else
         ", AND VTK READS ITS FIELDS FILE"))
sys.exit(0)
