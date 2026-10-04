"""
A mesh's arrays on the wire to an engine's worker and back, in their own
file (roadmap stage 7, milestone 3; `g4wire`).

The JSON keeps the description - names, units, frame, kind, location - and
names the file and its sha256; the file holds the arrays, in VTK's own HDF5
layout, each mesh once. One format, no size below which the arrays stay in
the JSON, and what is wrong refused by name, never read around:

  - the round trip is exact, the request's and the response's alike: a
    point field, a six-number cell field, a mesh named by a field and in
    `meshes` stored once, a mesh with its stated measures, faces and facets,
    a cloud of points with no cells;
  - Gate's two planted breakages, on the wire both ways: the file edited by
    one byte, and the file swapped for another exchange's - refused by its
    digest, in the worker (the request) and in the parent (the response);
  - a file named and not there, a digest missing, arrays named and no file,
    a side without h5py: each refused in words;
  - a connection whose wire holds a mesh asks for h5py where its worker runs,
    and is refused by name where it is missing.
"""

import builtins
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4engine             # noqa: E402
import g4meshfield          # noqa: E402
import g4native             # noqa: E402
import g4wire               # noqa: E402
from test_mesh_fields import cube  # noqa: E402


def a_mesh(n=2, **extra):
    base = cube(n)
    return g4meshfield.Mesh(base.geometry, base.frame, base.points, "tetra",
                            base.cells, name=f"cube {n}", **extra)


def a_request(mesh=None):
    mesh = mesh or a_mesh(2, faces={"x-": [0, 1, 2]}, face_areas={"x-": 1e-4})
    heat = g4meshfield.MeshField(mesh, [0.5 * i for i in range(len(mesh.points))],
                                 "total", "point", body="Box")
    stress = g4meshfield.MeshField(mesh, [float(i % 7) for i in range(6 * len(mesh.cells))],
                                   "local", "cell", components=6, body="Box")
    request = g4engine.Request(wants=[("temperature", "Box")], regions=[],
                               mesh_fields={"heat_source": {"Box": heat},
                                            "stress": {"Box": stress}},
                               meshes={"Box": mesh}, t0=0.0, t1=1.0)
    return json.loads(json.dumps(request.to_dict()))


def a_response(mesh=None):
    mesh = mesh or a_mesh(3)
    field = g4meshfield.MeshField(mesh, [300.0 + i for i in range(len(mesh.points))],
                                  "local", "point", body="Box")
    return {"values": {"temperature": {"Box": 350.0}},
            "meshes": {"deck": mesh.to_dict()},
            "mesh_fields": {"temperature": {"Box": dict(field.to_dict(), mesh="deck")}}}


class Folder(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="g4wire_test_")

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def path(self, name):
        return os.path.join(self.folder, name)


class TheRoundTripIsExact(Folder):

    def test_a_request_comes_back_as_it_was_written(self):
        sent = a_request()
        wire = g4wire.dehydrate(sent, self.path("request.vtkhdf"))
        text = json.dumps(wire)
        self.assertNotIn('"points"', text)            # the JSON holds no array
        self.assertEqual(wire["sidecar"]["file"], "request.vtkhdf")
        self.assertEqual(len(wire["sidecar"]["sha256"]), 64)
        self.assertEqual(g4wire.hydrate(json.loads(text), self.folder, "the request"),
                         sent)

    def test_one_mesh_is_stored_once_however_many_name_it(self):
        g4wire.dehydrate(a_request(), self.path("request.vtkhdf"))
        import h5py
        with h5py.File(self.path("request.vtkhdf"), "r") as f:
            blocks = [k for k in f["VTKHDF"] if k.startswith("block")]
        self.assertEqual(blocks, ["block0"])

    def test_a_response_with_a_named_mesh_comes_back_as_it_was(self):
        sent = a_response()
        wire = g4wire.dehydrate(sent, self.path("response.vtkhdf"))
        back = g4wire.hydrate(json.loads(json.dumps(wire)), self.folder, "the response")
        self.assertEqual(back, sent)
        self.assertIn(("temperature", "Box"), g4engine.Response.from_dict(back).mesh_fields)

    def test_measures_facets_and_a_cloud_of_points_come_back(self):
        mesh = a_mesh(2)
        stated = g4meshfield.Mesh(mesh.geometry, mesh.frame, mesh.points, "tetra",
                                  mesh.cells, measures=list(mesh.measures),
                                  faces={"z+": [0, 1, 2, 3]},
                                  face_cells={"z+": [[0, 1, 2], [1, 2, 3]]})
        cloud = g4meshfield.Mesh("Cloud", "body", [(0, 0, 0), (1e-3, 0, 0)], "vertex",
                                 measures=[1e-9, 1e-9])
        sent = {"meshes": {"Box": stated.to_dict(), "Cloud": cloud.to_dict()}}
        wire = g4wire.dehydrate(sent, self.path("x.vtkhdf"))
        self.assertEqual(g4wire.hydrate(json.loads(json.dumps(wire)), self.folder), sent)

    def test_an_exchange_without_a_mesh_has_no_file(self):
        sent = {"values": {"k_eff": {"": 1.0}}}
        self.assertIs(g4wire.dehydrate(sent, self.path("none.vtkhdf")), sent)
        self.assertFalse(os.path.exists(self.path("none.vtkhdf")))
        self.assertEqual(g4wire.hydrate(sent, self.folder), sent)


class WhatIsWrongIsRefusedByName(Folder):

    def written(self, which="request"):
        sent = a_request() if which == "request" else a_response()
        wire = g4wire.dehydrate(sent, self.path(f"{which}.vtkhdf"))
        return json.loads(json.dumps(wire))

    def test_a_file_edited_by_one_byte_is_refused(self):
        wire = self.written()
        data = bytearray(Path(self.path("request.vtkhdf")).read_bytes())
        data[len(data) // 2] ^= 0x01
        Path(self.path("request.vtkhdf")).write_bytes(data)
        with self.assertRaisesRegex(g4wire.WireError,
                                    "is not the file this was written with"):
            g4wire.hydrate(wire, self.folder, "the request")

    def test_a_file_swapped_for_another_exchanges_is_refused(self):
        wire = self.written()
        other = tempfile.mkdtemp(prefix="g4wire_other_")
        try:
            g4wire.dehydrate(a_request(a_mesh(3)), os.path.join(other, "request.vtkhdf"))
            shutil.copy(os.path.join(other, "request.vtkhdf"), self.path("request.vtkhdf"))
        finally:
            shutil.rmtree(other, ignore_errors=True)
        with self.assertRaisesRegex(g4wire.WireError, "has sha256 .* and the request "
                                    "was written with"):
            g4wire.hydrate(wire, self.folder, "the request")

    def test_a_named_file_that_is_not_there_is_refused(self):
        wire = self.written()
        os.remove(self.path("request.vtkhdf"))
        with self.assertRaisesRegex(g4wire.WireError, "and there is none in"):
            g4wire.hydrate(wire, self.folder, "the request")

    def test_a_file_without_its_digest_is_refused(self):
        wire = self.written()
        del wire["sidecar"]["sha256"]
        with self.assertRaisesRegex(g4wire.WireError, "without a name and a sha256"):
            g4wire.hydrate(wire, self.folder, "the request")

    def test_arrays_named_and_no_file_said_is_refused(self):
        wire = self.written()
        del wire["sidecar"]
        with self.assertRaisesRegex(g4wire.WireError, "names arrays in a file beside "
                                    "it, and says no file"):
            g4wire.hydrate(wire, self.folder, "the request")

    def test_a_side_without_h5py_is_refused_not_read_around(self):
        real = builtins.__import__

        def without_h5py(name, *args, **kwargs):
            if name == "h5py":
                raise ImportError("no h5py here")
            return real(name, *args, **kwargs)
        wire = self.written()
        with mock.patch("builtins.__import__", without_h5py):
            with self.assertRaisesRegex(g4wire.WireError, "needs h5py to read"):
                g4wire.hydrate(wire, self.folder, "the request")
            with self.assertRaisesRegex(g4wire.WireError, "needs h5py to write"):
                g4wire.dehydrate(a_request(), self.path("again.vtkhdf"))

    def test_a_format_this_side_cannot_open_is_refused(self):
        wire = self.written()
        data = bytearray(Path(self.path("request.vtkhdf")).read_bytes())
        data[8] = 9                                  # a superblock from the future
        Path(self.path("request.vtkhdf")).write_bytes(data)
        wire["sidecar"]["sha256"] = hashlib.sha256(data).hexdigest()
        with self.assertRaisesRegex(g4wire.WireError, "cannot be opened by this "
                                    "side's HDF5"):
            g4wire.hydrate(wire, self.folder, "the request")


class OnTheWireBothWays(Folder):
    """The two planted breakages where the exchange really reads its file:
    the worker reading the request, and the parent reading the response."""

    def test_the_worker_refuses_a_request_file_edited_by_one_byte(self):
        wire = g4wire.dehydrate(a_request(), self.path("request.vtkhdf"))
        with open(self.path("request.json"), "w", encoding="utf-8") as handle:
            json.dump({"engine": "meshfem", "options": {"timeout": 60},
                       "request": wire}, handle)
        data = bytearray(Path(self.path("request.vtkhdf")).read_bytes())
        data[-1] ^= 0x01
        Path(self.path("request.vtkhdf")).write_bytes(data)
        g4native.main(self.path("request.json"))
        answer = json.loads(Path(self.path("response.json")).read_text(encoding="utf-8"))
        self.assertTrue(any("is not the file this was written with" in e
                            for e in answer["errors"]), answer["errors"])

    def test_the_parent_refuses_a_response_file_swapped_for_another(self):
        mine = g4wire.dehydrate(a_response(), self.path("response.vtkhdf"))
        with open(self.path("response.json"), "w", encoding="utf-8") as handle:
            json.dump(mine, handle)
        other = tempfile.mkdtemp(prefix="g4wire_other_")
        try:
            g4wire.dehydrate(a_response(a_mesh(2)), os.path.join(other, "response.vtkhdf"))
            shutil.copy(os.path.join(other, "response.vtkhdf"), self.path("response.vtkhdf"))
        finally:
            shutil.rmtree(other, ignore_errors=True)
        # the parent's own read of a response, as NativeAdapter.evaluate does it
        with self.assertRaisesRegex(g4wire.WireError, "it is not the file this was "
                                    "written with"):
            g4engine.Response.from_dict(g4wire.hydrate(
                json.loads(Path(self.path("response.json")).read_text(encoding="utf-8")),
                self.folder, "the response"))


class AReferenceNobodyReadBackIsRefused(Folder):
    """Gate's P1: a reader that builds a mesh or a field from the wire's JSON
    without reading it through `g4wire.hydrate` is refused in words, not met
    with a traceback - check_openmc_fields did exactly that once, and a
    float() of {"$array": ...} came out of g4meshfield."""

    def test_a_field_named_on_the_wire_is_refused_by_name(self):
        wire = json.loads(json.dumps(
            g4wire.dehydrate(a_response(), self.path("response.vtkhdf"))))
        # A response says what is wrong with it among its errors
        said = g4engine.Response.from_dict(wire).errors
        self.assertTrue(any("read the exchange through g4wire.hydrate" in e
                            for e in said), said)
        entry = wire["mesh_fields"]["temperature"]["Box"]
        with self.assertRaisesRegex(g4meshfield.MeshFieldError,
                                    "names arrays in a file beside its JSON"):
            g4meshfield.MeshField.from_dict(entry)
        with self.assertRaisesRegex(g4meshfield.MeshFieldError, "a mesh here names"):
            g4meshfield.Mesh.from_dict(wire["meshes"]["deck"])
        # read back, it builds as it always did
        back = g4wire.hydrate(wire, self.folder, "the response")
        self.assertIn(("temperature", "Box"), g4engine.Response.from_dict(back).mesh_fields)


class ItAsksForH5pyWhereTheWorkerRuns(unittest.TestCase):

    def test_a_connection_whose_wire_holds_a_mesh_asks_for_h5py(self):
        for config, engine, carries in (
                ("examples/engines/meshfem_fem.json", "meshfem", True),
                ("examples/engines/calculix.json", "calculix", True),
                ("examples/engines/couette.json", "openfoam", True),
                ("examples/engines/pin_mesh.json", "openmc", True),
                ("examples/engines/godiva.json", "openmc", False),
                ("examples/engines/cantera.json", "cantera", False)):
            adapter = g4engine.make_adapter(engine, "x", {"config": config})
            self.assertEqual(adapter.carries_mesh(), carries, config)

    def test_it_is_refused_by_name_where_h5py_is_missing(self):
        adapter = g4engine.make_adapter(
            "meshfem", "x", {"config": "examples/engines/meshfem_fem.json"})
        usable, why = adapter.available()
        if not usable:
            # where the worker's own Python is not here, the check stops
            # before it reaches the modules it would ask for
            self.skipTest(f"meshfem's worker is not here: {why}")
        real = g4native.subprocess.run

        def no_h5py(argv, *args, **kwargs):
            if any("import h5py" in str(a) for a in argv):
                return mock.Mock(returncode=1, stderr="ModuleNotFoundError: No module named 'h5py'")
            return real(argv, *args, **kwargs)
        with mock.patch.object(g4native.subprocess, "run", no_h5py):
            usable, why = adapter.available()
        self.assertFalse(usable)
        self.assertIn("h5py unavailable in", why)
        # and the words lead to where it comes from (milestone 3's review, K4)
        self.assertIn("sudo apt-get install python3-h5py", why)
        self.assertIn("requirements.txt", why)


class TheTierRowWithNoReaderNotOursIsNoPass(unittest.TestCase):
    """Milestone 3's review, K3: `check_wire_container` skipped each part
    whose reader was absent and exited 0, so the tier recorded PASS having
    read the file with nothing but the app's own code. With neither reader
    the row is now SKIP, by name, through the tier's own `run_script`."""

    def test_neither_reader_here_is_a_skip_by_name(self):
        import run_engines
        nowhere = os.path.join(tempfile.gettempdir(), "g4_no_such_venv", "python.exe")
        with mock.patch.dict(os.environ, {"G4_VTK_PYTHON": nowhere,
                                          "G4_WSL_DISTRIBUTION": "G4-No-Such-Distribution"}):
            outcome = run_engines.run_script(
                "wire_container", "the wire", sys.executable,
                os.path.join(HERE, "check_wire_container.py"), [], [], 1)
        self.assertEqual(outcome.status, "SKIP", outcome.why)
        self.assertIn("UNAVAILABLE: no reader that is not ours", outcome.why)
        self.assertIn("VTK's reader", outcome.why)
        self.assertIn("WSL's reader", outcome.why)

    def test_its_reader_lives_beside_the_engines_and_the_docs_make_it(self):
        # Gate's ruling on K3: a standing row reads with a venv that is not in
        # one stage's measurement folder, and the record prints no command
        # that deletes what the tier reads with.
        check = Path(HERE, "check_wire_container.py").read_text(encoding="utf-8")
        self.assertNotIn("stage7_measurements", check)
        self.assertNotIn("throwaway", check)
        self.assertIn('ROOT / ".venv-vtk"', check)
        self.assertIn(".venv-vtk/", Path(ROOT, ".gitignore").read_text(encoding="utf-8"))
        docs = Path(ROOT, "ENGINE_INTEGRATIONS.md").read_text(encoding="utf-8")
        self.assertIn("python -m venv .venv-vtk && .venv-vtk/Scripts/python -m pip "
                      "install vtk==9.7.1 numpy", docs)


class WhereAWorkerOnAMeshWireGetsH5py(unittest.TestCase):
    """Milestone 3's review, K4: the worker's documented Python - "a
    distribution's own python3 is enough" - is not enough for a wire with a
    mesh on it, and the refusal named only requirements.txt, which a
    distribution's system Python does not install from."""

    def test_the_refusal_names_both_routes(self):
        real = builtins.__import__

        def without_h5py(name, *args, **kwargs):
            if name == "h5py":
                raise ImportError("no h5py here")
            return real(name, *args, **kwargs)
        with mock.patch("builtins.__import__", without_h5py):
            with self.assertRaises(g4wire.WireError) as said:
                g4wire._h5py("the worker, reading")
        for words in ("requirements.txt", "sudo apt-get install python3-h5py",
                      "ENGINE_INTEGRATIONS.md, 'Where the worker runs'"):
            self.assertIn(words, str(said.exception))

    def test_the_worker_section_says_what_a_mesh_wire_needs(self):
        text = Path(ROOT, "ENGINE_INTEGRATIONS.md").read_text(encoding="utf-8")
        start = text.index("## Where the worker runs")
        section = text[start:text.index("\n## ", start + 1)]
        self.assertIn("sudo apt-get install python3-h5py", section)
        self.assertIn("needs h5py", section)
        for engine in ("meshfem", "CalculiX", "OpenFOAM", "OpenMC"):
            self.assertIn(engine, section)


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=1).result
    print()
    print("A MESH ON THE WIRE TRAVELS IN ITS OWN FILE, AND A WRONG ONE IS REFUSED"
          if result.wasSuccessful() else "FAILED")
    sys.exit(0 if result.wasSuccessful() else 1)
