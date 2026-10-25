"""
Stage 9, M1-1b (C:/dev/stage9_measurements/m1/M1_PLAN.md; Gate's ruling on M1-1a, 25 Oct): a run keeps no copy of a
call's mesh for every sample.

M1-1a traced the free run's driver on its SMOKE (m1/m1_1/trace.txt e1c235cf): 3.59 MiB kept a meshfem call, 35.4 of
35.9 MiB of it each reply's mesh made into Python twice - g4wire's read-back as lists, Mesh.from_dict's tuples - and
kept by every sample's field (SystemResult.record_fields). R01's driver kept about 28 MB a call, 24 GB at 720 calls.

Here the same door with no solver: an engine whose every call hands back the temperature on the SMOKE's own mesh (the
cut fuel at 0.01 m, meshed by the app's own steps from the shipped study), through the wire as a worker's reply is read
(g4wire.dehydrate -> response.json -> g4wire.hydrate -> Response.from_dict, g4native.py's NativeAdapter.evaluate).

- B1 (Gate's ruling): the memory kept between calls 2 and 12, traced, is under 0.5 MiB a call.
- Every sample's field is still its own call's values, on that call's mesh.

    python tests/test_driver_memory.py
"""
import json
import os
import sys
import tempfile
import tracemalloc
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.chdir(ROOT)

import g4engine  # noqa: E402
import g4system  # noqa: E402
import g4wire  # noqa: E402
from g4meshfield import MeshField  # noqa: E402

STUDY = "examples/engines/krusty_free_run_study.json"
SMOKE_SIZE, SMOKE_NODES = 0.01, 3086          # the driver's SMOKE mesh, and its node count in M1-1a
CALLS, FROM, TO = 14, 2, 12                   # the growth is read between the ends of calls FROM and TO
B1_MIB = 0.5                                  # Gate's B1: MiB kept a call, traced
T0 = 293.25


def smoke_mesh():
    """The cut fuel at the SMOKE's size, meshed as the driver's uniform_shape meshes it."""
    import g4placement
    import g4volmesh
    geometry = json.loads((ROOT / STUDY).read_text(encoding="utf-8"))["model"]["geometry"]
    volumes = {v["name"]: v for v in g4placement.volumes(geometry)}
    body = g4volmesh.meshed_alone(volumes["Fuel"], list(volumes.values()), geometry.get("interfaces"))
    body.mesh(size=SMOKE_SIZE, min_quality=0.05)
    return body.to_mesh()


class WiredReplies(g4engine.Adapter):
    """Stands in for the meshfem worker: each call's temperature on one mesh, written and read back over the wire as
    the native bridge reads a worker's reply. The traced size is taken as each call starts, so it holds what the run
    kept of every call before it."""

    ID, LABEL = "wired", "replies over the wire"
    PRODUCES = ("temperature",)

    def __init__(self, mesh, folder):
        super().__init__("wired")
        self.mesh, self.folder, self.calls, self.traced = mesh, Path(folder), 0, []

    def mesh_outputs(self):
        return ("temperature",)

    def evaluate(self, request, ctx=None):
        self.traced.append(tracemalloc.get_traced_memory()[0])
        self.calls += 1
        values = [T0 + self.calls + 1e-6 * i for i in range(len(self.mesh.points))]
        field = MeshField(self.mesh, values, "local", "point", body="Fuel")
        reply = {"protocol": g4engine.PROTOCOL, "values": {"temperature": {"Fuel": T0 + self.calls}},
                 "mesh_fields": {"temperature": {"Fuel": field.to_dict()}}}
        folder = self.folder / f"call_{self.calls:02d}"
        folder.mkdir()
        sent = g4wire.dehydrate(reply, str(folder / "response.vtkhdf"))
        (folder / "response.json").write_text(json.dumps(sent, allow_nan=False), encoding="utf-8")
        del reply, field, values, sent
        return g4engine.Response.from_dict(g4wire.hydrate(
            json.loads((folder / "response.json").read_text(encoding="utf-8")), folder, "the response"))


class ARunKeepsNoMeshPerSample(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mesh = smoke_mesh()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.adapter = WiredReplies(cls.mesh, cls.tmp.name)
        model = g4system.System("memory")
        model.solver.update({"integrator": "ros2", "t_end": 5.0 * CALLS, "dt": 5.0})
        engine = g4engine.EngineBlock("wired", cls.adapter, "per_step", regions=["Fuel"],
                                      wants=[("temperature", "Fuel")])
        engine.snapshot_at = lambda t, u: []
        engine.geometry_at = lambda t: {}
        model.add(engine)
        tracemalloc.start()
        try:
            cls.result = model.run()
            cls.adapter.traced.append(tracemalloc.get_traced_memory()[0])
        finally:
            tracemalloc.stop()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_mesh_is_the_smokes(self):
        self.assertEqual(len(self.mesh.points), SMOKE_NODES)

    def test_every_call_was_made(self):
        self.assertGreaterEqual(self.adapter.calls, TO + 1, self.adapter.calls)

    def test_b1_a_call_keeps_under_half_a_mib(self):
        traced = self.adapter.traced                      # traced[k] = the size as call k + 1 starts
        per_call = (traced[TO] - traced[FROM]) / (TO - FROM) / 2 ** 20
        print(f"\n   kept between calls {FROM} and {TO}: {per_call:.3f} MiB a call, traced "
              f"({len(self.mesh.points)} nodes; bound {B1_MIB} MiB)")
        self.assertLess(per_call, B1_MIB)

    def test_every_sample_is_its_own_calls_field(self):
        name = [n for n in self.result.field_names() if n.startswith("wired.")]
        self.assertEqual(len(name), 1, self.result.field_names())
        series = self.result.field_series(name[0])
        firsts = [field.values[0] for _t, field in series]
        # one call a sample, in order; the last sample is held from its step's start (HANDOFF's contract)
        self.assertEqual(firsts[:-1], [T0 + n for n in range(1, len(firsts))], firsts)
        self.assertEqual(firsts[-1], firsts[-2], firsts)
        self.assertTrue(all(len(field.values) == SMOKE_NODES for _t, field in series))
        self.assertTrue(all(field.mesh.same(self.mesh) for _t, field in series))


class AMeshReadBackIsSharedOnlyByItsWholeContent(unittest.TestCase):
    """The mend's rule (M1-1c): a mesh read back with the content of a mesh this process holds is that mesh - by
    everything the verdict key reads, and its name and face areas, which the key leaves out - and the table keeps
    no mesh alive."""

    def read_back(self, mesh, folder, tag):
        field = MeshField(mesh, [T0] * len(mesh.points), "local", "point", body="Fuel")
        where = Path(folder) / tag
        where.mkdir()
        sent = g4wire.dehydrate({"mesh_fields": {"temperature": {"Fuel": field.to_dict()}}},
                                str(where / "response.vtkhdf"))
        back = g4wire.hydrate(json.loads(json.dumps(sent)), where, "the response")
        return MeshField.from_dict(back["mesh_fields"]["temperature"]["Fuel"]).mesh

    def small(self, name="small", face_areas=None):
        from g4meshfield import Mesh
        return Mesh("Fuel", "body", [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)], cells=[(0, 1, 2, 3)],
                    faces={"outer": (0, 1, 2)}, face_areas=face_areas or {"outer": 0.5}, name=name)

    def test_the_same_content_read_twice_is_one_mesh(self):
        with tempfile.TemporaryDirectory() as folder:
            one = self.read_back(self.small(), folder, "a")
            self.assertIs(self.read_back(self.small(), folder, "b"), one)

    def test_another_name_or_face_area_is_its_own_mesh(self):
        with tempfile.TemporaryDirectory() as folder:
            one = self.read_back(self.small(), folder, "a")
            named = self.read_back(self.small(name="other"), folder, "b")
            areas = self.read_back(self.small(face_areas={"outer": 0.25}), folder, "c")
            self.assertIsNot(named, one)
            self.assertIsNot(areas, one)
            self.assertEqual((named.name, dict(areas.face_areas)), ("other", {"outer": 0.25}))

    def test_a_mesh_gone_is_not_kept(self):
        import gc
        import weakref
        with tempfile.TemporaryDirectory() as folder:
            gone = weakref.ref(self.read_back(self.small(), folder, "a"))
            gc.collect()
            self.assertIsNone(gone())


if __name__ == "__main__":
    print("A RUN KEEPS NO MESH PER SAMPLE")
    unittest.main(verbosity=1)
