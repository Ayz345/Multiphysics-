"""
Gap 21's rule held across the real wire (stage 7b, M2; Gate's ruling of 11
October 2026): no code reads a mesh read back - a `g4wire.ReadMesh` - before
`Mesh.from_dict` consumes it. The spy (`readmesh_spy.py`) watches every read
of one; each reader the app has on this side of the wire is driven through it:

- an engine's answer read back by `Response.from_dict`, as a native bridge's
  worker writes it - the conjugate case's own shape, a fluid's hexahedra and a
  plate's face (M2) - and as a command's answer comes back from a real
  subprocess (`CommandAdapter`);
- a native worker's answer in a real run, and a saved run read back
  (`g4runfile.load`), through the slab that is too hot (meshfem);
- the spy itself catches a read made too early, and says where.

The worker's own readers - a request's meshes read by the solves - are held to
the same rule by the solver tier's replay (`replay_body_reads.py`, run by
`check_engine_body_reads.py`), on the kept requests of every bridge.

    python tests/test_read_meshes.py
"""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import g4engine  # noqa: E402
import g4meshfield  # noqa: E402
import g4wire  # noqa: E402
from readmesh_spy import ReadMeshSpy  # noqa: E402


def hexahedra():
    """Two hexahedra side by side - the fluid's cells, as M2's bridge sends them."""
    points = [(x, y, z) for z in (0.0, 0.4) for y in (0.0, 0.1) for x in (0.0, 0.1, 0.2)]
    index = {p: i for i, p in enumerate(points)}

    def corner(x, y, z):
        return index[(x, y, z)]
    cells = []
    for x0, x1 in ((0.0, 0.1), (0.1, 0.2)):
        cells.append([corner(x0, 0.0, 0.0), corner(x1, 0.0, 0.0), corner(x1, 0.1, 0.0),
                      corner(x0, 0.1, 0.0), corner(x0, 0.0, 0.4), corner(x1, 0.0, 0.4),
                      corner(x1, 0.1, 0.4), corner(x0, 0.1, 0.4)])
    return g4meshfield.Mesh("Channel", "body", points, "hexahedron", cells,
                            measures=[0.004, 0.004])


def face():
    """Three faces of a plate's top, as values at their centres."""
    return g4meshfield.Mesh("Plate", "body", [(-0.4, 0.125, 0.0), (0.0, 0.125, 0.0),
                                              (0.4, 0.125, 0.0)], "vertex",
                            measures=[0.08, 0.16, 0.08], support="face")


def answer():
    """An engine's answer the way solve_participants writes it."""
    return {"values": {"interface_balance": {"Plate": 1e-3}},
            "meshes": {"Channel:cells": hexahedra().to_dict(),
                       "Plate:interface": face().to_dict()},
            "mesh_fields": {
                "temperature": {
                    "Channel": {"mesh": "Channel:cells", "values": [301.0, 302.0],
                                "kind": "local", "location": "cell", "body": "Channel"},
                    "Plate": {"mesh": "Plate:interface", "values": [303.5, 306.6, 306.8],
                              "kind": "local", "location": "cell", "body": "Plate"}}},
            "windows": [{"window": 1, "t": 0.01, "iterations": 2, "converged": True,
                         "residuals": [[1.0], [5e-6]], "heat_out_of_solid": 10.0,
                         "heat_into_fluid": 10.0, "balance": 0.0}],
            "log": ["two participants"]}


class TheSpyCatchesAReadMadeTooEarly(unittest.TestCase):
    def test_a_point_read_before_from_dict_is_caught_with_where(self):
        folder = tempfile.mkdtemp(prefix="read_meshes_")
        sent = g4wire.dehydrate({"meshes": {"m": face().to_dict()}},
                                os.path.join(folder, "x.vtkhdf"))
        with ReadMeshSpy() as spy:
            back = g4wire.hydrate(sent, folder, "the test")
            read = back["meshes"]["m"]
            first = read["points"][0]                            # too early
            g4meshfield.Mesh.from_dict(read)
            again = read["points"][0]                            # consumed: not early
        self.assertEqual(first, again)
        self.assertEqual(len(spy.early), 1, spy.early)
        what, where = spy.early[0]
        self.assertEqual(what, "__getitem__")
        self.assertIn("test_read_meshes.py", where)
        self.assertIn("in test_a_point_read_before_from_dict_is_caught_with_where", where)

    def test_every_way_of_reading_is_watched(self):
        folder = tempfile.mkdtemp(prefix="read_meshes_")
        sent = g4wire.dehydrate({"meshes": {"m": face().to_dict()}},
                                os.path.join(folder, "x.vtkhdf"))
        with ReadMeshSpy() as spy:
            read = g4wire.hydrate(sent, folder, "the test")["meshes"]["m"]
            read.get("points")
            "points" in read
            len(read)
            list(read)
            read.keys()
            read.values()
            read.items()
            read.copy()
            read.keyed()
            read == {}
        # Each way is caught (some read through others - a list asks the
        # length, a copy the keys and items), and each is said at this test.
        self.assertEqual({what for what, _ in spy.early},
                         {"get", "__contains__", "__len__", "__iter__", "keys", "values",
                          "items", "copy", "keyed", "__eq__", "__getitem__"})
        self.assertTrue(all("in test_every_way_of_reading_is_watched" in where
                            for _what, where in spy.early), spy.early)

    def test_the_class_is_put_back(self):
        with ReadMeshSpy():
            pass
        self.assertNotIn("__getitem__", g4wire.ReadMesh.__dict__)
        self.assertIn("keyed", g4wire.ReadMesh.__dict__)
        self.assertEqual(g4meshfield.Mesh.from_dict.__func__.__qualname__, "Mesh.from_dict")


class EveryReaderConsumesItFirst(unittest.TestCase):
    def test_an_engines_answer_read_back(self):
        folder = tempfile.mkdtemp(prefix="read_meshes_")
        sent = g4wire.dehydrate(answer(), os.path.join(folder, "response.vtkhdf"))
        with ReadMeshSpy() as spy:
            response = g4engine.Response.from_dict(
                g4wire.hydrate(json.loads(json.dumps(sent)), folder, "the response"))
        self.assertEqual(response.errors, [])
        self.assertEqual(spy.early, [])
        self.assertEqual(len(spy.consumed), 2)
        cells = response.mesh_fields[("temperature", "Channel")]
        self.assertEqual((cells.mesh.cell_type, len(cells.mesh.cells)), ("hexahedron", 2))
        self.assertIsNotNone(cells.mesh._key, "read back keyed, as M1b made it")
        self.assertEqual(response.windows[0]["iterations"], 2)

    def test_a_commands_answer_from_a_real_subprocess(self):
        folder = tempfile.mkdtemp(prefix="read_meshes_")
        script = os.path.join(folder, "answer.py")
        with open(script, "w", encoding="utf-8") as handle:
            handle.write(textwrap.dedent(f"""
                import json, sys
                sys.path.insert(0, {ROOT!r})
                sys.path.insert(0, {os.path.dirname(os.path.abspath(__file__))!r})
                sys.stdin.read()
                import g4wire
                from test_read_meshes import answer
                print(json.dumps(g4wire.dehydrate(answer(), "response.vtkhdf")))
                """))
        adapter = g4engine.CommandAdapter(
            "cmd", {"command": f'"{sys.executable}" "{script}"', "workdir": folder})
        request = g4engine.Request([("temperature", "Plate")], [], t0=0.0, t1=1.0)
        with ReadMeshSpy() as spy:
            response = adapter.evaluate(request)
        self.assertEqual(response.errors, [])
        self.assertEqual(spy.early, [])
        self.assertEqual(len(spy.consumed), 2)

    def test_a_native_run_and_its_saved_run(self):
        engines = os.path.join(ROOT, ".venv-engines", "Scripts", "python.exe")
        if not os.path.exists(engines):
            self.skipTest("the engines' Python is not here")
        import g4compile
        import g4runfile
        import g4study
        study = g4study.Study.load(os.path.join(ROOT, "examples", "engines",
                                                "slab_too_hot_study.json"))
        plan = g4compile.compile_study(study, study.spec())
        self.assertEqual(plan.problems, [])
        folder = os.path.join(tempfile.mkdtemp(prefix="read_meshes_"), "run")
        with ReadMeshSpy() as spy:
            result = plan.run()
            g4runfile.save(plan, result, folder)
            saved = g4runfile.load(folder)
        self.assertEqual(spy.early, [])
        self.assertGreater(len(spy.consumed), 1, "the run and the reload read meshes")
        self.assertEqual(sorted(saved.fields), sorted(result.fields))


if __name__ == "__main__":
    outcome = unittest.main(verbosity=1, exit=False)
    if not outcome.result.wasSuccessful():
        sys.exit(1)
    print("A MESH READ BACK IS CONSUMED BY Mesh.from_dict BEFORE ANYTHING ELSE READS IT")
