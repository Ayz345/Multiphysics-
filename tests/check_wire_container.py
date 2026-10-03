"""
The wire's arrays' file read by readers that are not ours (roadmap stage 7,
milestone 3; Gate's C7 and its condition on the WSL install).

  1. VTK's own vtkHDFReader, in the throwaway venv that holds `vtk` and
     nothing of the app's, reads a request's and a response's file that
     `g4wire` wrote, and every array - the points, the cells, a point field
     and a six-number cell field - is compared bit for bit with what was
     written.
  2. The other HDF5 on this wire: WSL's system Python (h5py 3.10 on HDF5
     1.10.10, for the OpenFOAM worker) reads the same files through
     `g4wire.hydrate` and compares the payload whole; and writes its own,
     which this side reads back.

Each part SKIPS BY NAME where its reader is not on this machine: the venv is
named by G4_VTK_PYTHON (default: the stage's measurement folder's
venv_vtk_throwaway; remove it with
`Remove-Item -Recurse -Force C:\\dev\\stage7_measurements\\m3\\venv_vtk_throwaway`),
WSL's by its distribution, Ubuntu-24.04. A reader that hangs is stopped after
120 s and that is a failure, not a skip.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for folder in (str(ROOT), str(HERE)):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4wire                                   # noqa: E402
from test_wire import a_request, a_response     # noqa: E402

VTK_PYTHON = Path(os.environ.get(
    "G4_VTK_PYTHON",
    r"C:\dev\stage7_measurements\m3\venv_vtk_throwaway\Scripts\python.exe"))
DISTRIBUTION = "Ubuntu-24.04"
failures, skips = [], []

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


def check(ok, said):
    print(("   ok    " if ok else "   FAIL  ") + said)
    if not ok:
        failures.append(said)


def skip(said):
    print("   SKIP  " + said)
    skips.append(said)


def what_vtk_must_find(payload):
    """block/where/array -> the numbers written, from the written payload."""
    want = {}
    wire = g4wire.dehydrate(payload, os.path.join(tempfile.gettempdir(), "g4wire_probe.vtkhdf"))
    os.remove(os.path.join(tempfile.gettempdir(), "g4wire_probe.vtkhdf"))
    for key, mesh in (payload.get("meshes") or {}).items():
        block = wire["meshes"][key]["$block"]
        want[f"{block}/-/Points"] = mesh["points"]
        want[f"{block}/-/Connectivity"] = [i for cell in mesh["cells"] for i in cell]
    for quantity, per_region in (payload.get("mesh_fields") or {}).items():
        for region, entry in per_region.items():
            want[wire["mesh_fields"][quantity][region]["values"]["$array"]] = entry["values"]
    return want


def run(argv, label):
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        check(False, f"{label}: no answer in 120 s - stopped")
        return None
    if done.returncode:
        check(False, f"{label}: exit {done.returncode}: {(done.stderr or '')[-400:]}")
        return None
    return done.stdout


def wsl_path(path):
    path = str(Path(path).resolve())
    return "/mnt/" + path[0].lower() + path[2:].replace("\\", "/")


folder = Path(tempfile.mkdtemp(prefix="g4wire_check_"))
try:
    cases = {"request": a_request(), "response": a_response()}
    for which, payload in cases.items():
        wire = g4wire.dehydrate(payload, str(folder / f"{which}.vtkhdf"))
        (folder / f"{which}.json").write_text(json.dumps(wire), encoding="utf-8")
        (folder / f"{which}_full.json").write_text(json.dumps(payload), encoding="utf-8")
        (folder / f"{which}_vtk.json").write_text(json.dumps(what_vtk_must_find(payload)),
                                                  encoding="utf-8")

    print("1. VTK's own reader")
    if not VTK_PYTHON.exists():
        skip(f"VTK's reader: no venv at {VTK_PYTHON} (G4_VTK_PYTHON names it)")
    else:
        reader = folder / "vtk_reader.py"
        reader.write_text(VTK_READER, encoding="utf-8")
        for which in cases:
            said = run([str(VTK_PYTHON), str(reader), str(folder / f"{which}.vtkhdf"),
                        str(folder / f"{which}_vtk.json")], f"VTK reading the {which}")
            if said is None:
                continue
            print("  " + "\n  ".join(said.strip().splitlines()))
            lines = [l for l in said.splitlines() if l.startswith(("BIT-EXACT", "DIFFERS"))]
            check(bool(lines) and all(l.startswith("BIT-EXACT") for l in lines),
                  f"VTK reads the {which}'s file bit for bit ({len(lines)} arrays)")

    print("2. The other HDF5 on the wire (WSL's system Python)")
    wsl = shutil.which("wsl.exe") or shutil.which("wsl")
    probe = None
    if wsl:
        probe = subprocess.run([wsl, "-d", DISTRIBUTION, "--", "/usr/bin/python3", "-c",
                                "import h5py; print(h5py.__version__, h5py.version.hdf5_version)"],
                               capture_output=True, text=True, timeout=120)
    if not wsl or probe.returncode:
        skip(f"WSL's reader: no h5py in {DISTRIBUTION}'s /usr/bin/python3 here")
    else:
        print(f"  WSL: h5py {probe.stdout.strip()}")
        script = folder / "wsl_side.py"
        script.write_text(
            "import json, sys\n"
            f"sys.path.insert(0, {wsl_path(ROOT)!r})\n"
            "import g4wire\n"
            "folder, which, mode = sys.argv[1], sys.argv[2], sys.argv[3]\n"
            "if mode == 'read':\n"
            "    back = g4wire.hydrate(json.load(open(f'{folder}/{which}.json')), folder, which)\n"
            "    print('BIT-EXACT' if back == json.load(open(f'{folder}/{which}_full.json')) else 'DIFFERS')\n"
            "else:\n"
            "    full = json.load(open(f'{folder}/{which}_full.json'))\n"
            "    wire = g4wire.dehydrate(full, f'{folder}/wsl_{which}.vtkhdf')\n"
            "    json.dump(wire, open(f'{folder}/wsl_{which}.json', 'w'))\n"
            "    print('written')\n", encoding="utf-8")
        for which in cases:
            said = run([wsl, "-d", DISTRIBUTION, "--", "/usr/bin/python3", wsl_path(script),
                        wsl_path(folder), which, "read"], f"WSL reading the {which}")
            check(said is not None and said.strip().endswith("BIT-EXACT"),
                  f"HDF5 1.10 reads the {which} this side wrote, whole and exact")
            said = run([wsl, "-d", DISTRIBUTION, "--", "/usr/bin/python3", wsl_path(script),
                        wsl_path(folder), which, "write"], f"WSL writing the {which}")
            if said is None:
                continue
            wire = json.loads((folder / f"wsl_{which}.json").read_text(encoding="utf-8"))
            back = g4wire.hydrate(wire, folder, f"WSL's {which}")
            check(back == cases[which], f"this side reads the {which} WSL's HDF5 wrote, "
                                        f"whole and exact")
finally:
    shutil.rmtree(folder, ignore_errors=True)

print()
if failures:
    print(f"FAILED: {len(failures)} of the checks above")
elif skips:
    print(f"THE WIRE'S FILE IS READ BY READERS NOT OURS - {len(skips)} part(s) skipped by name")
else:
    print("THE WIRE'S FILE IS READ BY READERS NOT OURS")
sys.exit(1 if failures else 0)
