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
        real = g4native.subprocess.run

        def no_h5py(argv, *args, **kwargs):
            if any("import h5py" in str(a) for a in argv):
                return mock.Mock(returncode=1, stderr="ModuleNotFoundError: No module named 'h5py'")
            return real(argv, *args, **kwargs)
        with mock.patch.object(g4native.subprocess, "run", no_h5py):
            usable, why = adapter.available()
        self.assertFalse(usable)
        self.assertIn("h5py unavailable in", why)


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=1).result
    print()
    print("A MESH ON THE WIRE TRAVELS IN ITS OWN FILE, AND A WRONG ONE IS REFUSED"
          if result.wasSuccessful() else "FAILED")
    sys.exit(0 if result.wasSuccessful() else 1)
