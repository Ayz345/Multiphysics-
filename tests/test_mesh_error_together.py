"""gmsh's failure to mesh bodies made in one session is a MeshError naming them (core finding F-9, R-194).

F-8 made Body.mesh refuse a body gmsh cannot fill by its name. The three other places that mesh - meshed_family (one
mesh for every instance of a description), mesh_together (one file of several solids) and its _mesh_placed (parts of
separate files) - let gmsh's own exception out, which names no body and passes every caller that catches MeshError.
g4cad.surface's surface mesh did the same, where a CadError is what its callers expect. P-0d's cone (a triangle with a
side and a vertex on the axis, turned 360 degrees) fails in all four, measured on gmsh 4.15.2: a surface mesh of it
finds "Identical points in triangulation" or, in some runs, "Adjacent nullptrs found" (2 of 27 tries seen, 8 Dec,
R-804), a volume mesh "overlapping facets". The BREPs are written by the test (g4cad.write_part) into a temporary
folder.
"""

import math
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import g4cad                                               # noqa: E402
import g4volmesh                                           # noqa: E402

mm = 1e-3


def _cone(occ):
    p = [occ.addPoint(x * mm, y * mm, 0) for x, y in [(0, 0), (10, 0), (0, 30)]]
    lines = [occ.addLine(p[i], p[(i + 1) % 3]) for i in range(3)]
    occ.revolve([(2, occ.addPlaneSurface([occ.addCurveLoop(lines)]))], 0, 0, 0, 0, 1, 0, 2 * math.pi)


def _write(path, build):
    gmsh = g4cad._gmsh()
    g4cad.start_gmsh(gmsh)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("written")
        build(gmsh.model.occ)
        gmsh.model.occ.synchronize()
        g4cad.write_part(gmsh, path)
    finally:
        gmsh.finalize()


class TheFolder(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        here = cls.folder.name
        cone = os.path.join(here, "cone.brep")
        _write(cone, _cone)
        cls.cone, _faces = g4cad.describe(cone, unit="m")
        block = os.path.join(here, "block.brep")
        _write(block, lambda occ: occ.addBox(0, 0, 0, 10 * mm, 10 * mm, 10 * mm))
        cls.block, _faces = g4cad.describe(block, unit="m")
        both = os.path.join(here, "both.brep")      # the cone standing on a block, one file

        def build(occ):
            _cone(occ)
            occ.addBox(-15 * mm, -10 * mm, -15 * mm, 30 * mm, 10 * mm, 30 * mm)
        _write(both, build)
        cls.both, cls.foot = g4cad.describe_all(both, unit="m")

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def assertNamed(self, caught, start, words):
        said = str(caught.exception)
        self.assertTrue(said.startswith(start), said)
        self.assertIn(words, said)
        self.assertIsNone(caught.exception.__cause__)


class EachPlaceThatMeshesNamesItsBodies(TheFolder):

    def test_meshed_family(self):
        a = {"name": "ConeA", "shape": "cad", "params": dict(self.cone), "pos": {"x": 0}}
        b = {"name": "ConeB", "shape": "cad", "params": dict(self.cone), "pos": {"x": 10}}
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.meshed_family([a, b], [a, b], [], 3e-3, label="Cone")
        self.assertNamed(caught, "Cone, ConeA, ConeB: gmsh could not fill them with tetrahedra - ",
                         "overlapping facets")

    def test_mesh_together_of_one_file(self):
        self.assertEqual((len(self.both), len(self.foot)), (2, 1))
        volumes = [{"name": f"B{i}", "shape": "cad", "params": record}
                   for i, (_name, record, _faces) in enumerate(self.both)]
        interfaces = [{"name": "foot", "between": ["B0", "B1"], "faces": self.foot[0]["faces"]}]
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.mesh_together(volumes, interfaces, 3e-3)
        self.assertNamed(caught, "B0, B1: gmsh could not fill them with tetrahedra - ", "overlapping facets")

    def test_mesh_together_of_separate_files(self):
        volumes = [{"name": "Cone", "shape": "cad", "params": dict(self.cone), "pos": {"x": 0}},
                   {"name": "Block", "shape": "cad", "params": dict(self.block), "pos": {"x": 10}}]
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.mesh_together(volumes, [], 3e-3)
        self.assertNamed(caught, "Cone, Block: gmsh could not fill them with tetrahedra - ", "overlapping facets")

    # gmsh 4.15.2 refuses P-0d's cone's surface with either reason; the second was seen in 2 of 27 tries
    # (hard line 7, and the R-801 reader's run 8, 8 Dec), the first in the rest (R-804).
    SURFACE_REASONS = ("Identical points in triangulation", "Adjacent nullptrs found")

    def test_surface(self):
        start = "Cone: gmsh could not mesh its surface to draw it - "
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.surface(dict(self.cone), "Cone")
        said = str(caught.exception)
        self.assertIs(type(caught.exception), g4cad.CadError)
        self.assertTrue(said.startswith(start), said)
        self.assertTrue(said[len(start):].startswith(self.SURFACE_REASONS), said)
        self.assertIsNone(caught.exception.__cause__)


class WhatMeshesStillMeshes(TheFolder):

    def test_two_blocks_apart_and_a_block_drawn(self):
        volumes = [{"name": "One", "shape": "cad", "params": dict(self.block), "pos": {"x": 0}},
                   {"name": "Two", "shape": "cad", "params": dict(self.block), "pos": {"x": 10}}]
        bodies = g4volmesh.mesh_together(volumes, [], 3e-3)
        self.assertEqual(sorted(bodies), ["One", "Two"])
        self.assertTrue(all(len(body.elements) > 0 for body in bodies.values()))
        family = g4volmesh.meshed_family(volumes, volumes, [], 3e-3, label="Block")
        self.assertEqual(len(family), 2)
        drawn = g4cad.surface(dict(self.block), "Block")
        self.assertTrue(drawn["outward"])
        self.assertAlmostEqual(drawn["volume_m3"], 1e-6, delta=1e-18)


if __name__ == "__main__":
    unittest.main()
