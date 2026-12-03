"""A body gmsh cannot fill is refused as MeshError, by its name and gmsh's words (core finding F-8, R-180).

g4volmesh.Body.mesh let gmsh's own exception out of generate: it named no body, and every caller that catches MeshError
let it pass. P-0d's cone (a triangle with a side and a vertex on the axis, turned 360 degrees) is such a body: OpenCASCADE
makes it, the mesher cannot fill its apex. The BREP is written by the test (g4cad.write_part) into a temporary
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


def _write(path, points):
    """A triangle in the XY plane turned 360 degrees about the y axis, written as a BREP."""
    gmsh = g4cad._gmsh()
    g4cad.start_gmsh(gmsh)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("turned")
        occ = gmsh.model.occ
        p = [occ.addPoint(x * mm, y * mm, 0) for x, y in points]
        lines = [occ.addLine(p[i], p[(i + 1) % len(p)]) for i in range(len(p))]
        occ.revolve([(2, occ.addPlaneSurface([occ.addCurveLoop(lines)]))], 0, 0, 0, 0, 1, 0, 2 * math.pi)
        occ.synchronize()
        g4cad.write_part(gmsh, path)
    finally:
        gmsh.finalize()


def _body(folder, name, points):
    path = os.path.join(folder, name + ".brep")
    _write(path, points)
    record, _faces = g4cad.describe(path, unit="m")
    return g4volmesh.Body.from_volume({"name": name, "shape": "cad", "params": record})


class AMeshGmshCannotMakeIsAMeshError(unittest.TestCase):
    def test_the_cone_is_refused_by_name_and_gmsh_words(self):
        with tempfile.TemporaryDirectory() as folder:
            body = _body(folder, "Cone", [(0, 0), (10, 0), (0, 30)])
            with self.assertRaises(g4volmesh.MeshError) as caught:
                body.mesh(3e-3)
        said = str(caught.exception)
        self.assertTrue(said.startswith("Cone: gmsh could not fill it with tetrahedra - "), said)
        self.assertIn("overlapping facets", said)
        self.assertIsNone(caught.exception.__cause__)

    def test_a_body_it_can_fill_is_meshed_as_before(self):
        with tempfile.TemporaryDirectory() as folder:
            body = _body(folder, "Rod", [(0, 0), (10, 0), (10, 30), (0, 30)])
            body.mesh(3e-3)
        self.assertGreater(len(body.elements), 0)
        self.assertAlmostEqual(body.volume_m3, math.pi * 0.01 ** 2 * 0.03, delta=1e-15)


if __name__ == "__main__":
    unittest.main()
