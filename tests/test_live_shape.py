"""
Stage 9, M1-2e-1 (C:/dev/stage9_measurements/m1/m1_2/m1_2e/M1_2E_READING.md; Gate's ruling GATE_M1_2E_WORD_MSG.txt):
meshfem's live shape door. A transient meshfem connection stating heat_shape "live" takes the heat_source field an
engine handed on its mesh as a SHAPE: its node values normalised (g4native.normalised_shape), times the scalar power -
the kinetics' - with the field's own watts never used. A live shape that did not arrive stops the step by name: it is
never spread uniformly (F3, under "live").

- L1: under "live", an arrived field of ANY total heats the body by the scalar power: a field by measure gives the
  uniform rise of the power, and the step's stored energy is the power's, not the field's. Said in the log.
- L2: heat_shape is a stated file or "live", and any other word is refused by name. A stated file with an arrived
  field stays refused (a pin).
- L3: "live" with NO field arrived is refused by name, not spread uniformly.
- L4: "live" with a field on another mesh is refused by name (the door's own rule).

    python tests/test_live_shape.py
"""
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.chdir(ROOT)

import g4native  # noqa: E402
from g4meshfield import Mesh, MeshField  # noqa: E402
from test_free_run_parts import shape_file, slab_fingerprint_and_points  # noqa: E402
from test_meshfem_transient import RHO_C, SLAB_VOLUME, request, transient_options  # noqa: E402

POWER, FIELD_TOTAL, DT = 500.0, 123.0, 5.0


def with_field(mesh, values):
    """A request at POWER whose heat_source field, on `mesh`, holds `values` (W at each node)."""
    asked = request(0.0, DT, POWER)
    asked["meshes"] = {"Slab": mesh.to_dict()}
    asked["mesh_fields"] = {"heat_source": {"Slab": MeshField(mesh, values, "total", "point", body="Slab").to_dict()}}
    return asked


def by_measure(mesh, total):
    shares = mesh.point_measures()
    whole = math.fsum(shares)
    return [total * m / whole for m in shares]


def solved(asked, **options):
    with tempfile.TemporaryDirectory() as folder:
        return g4native.solve_meshfem(asked, transient_options(**options), Path(folder))


class TheLiveShapeIsAShape(unittest.TestCase):

    def test_l1_a_field_of_any_total_heats_by_the_scalar_power(self):
        mesh, _fingerprint = slab_fingerprint_and_points()
        answer = solved(with_field(mesh, by_measure(mesh, FIELD_TOTAL)), heat_shape="live")
        expected = 293.25 + POWER * DT / (RHO_C * SLAB_VOLUME)
        worst = max(abs(v - expected) for v in answer["state"]["regions"]["Slab"]) / expected
        self.assertLessEqual(worst, 1e-9)
        stored = answer["values"]["energy_stored"]["Slab"]
        self.assertAlmostEqual(stored / POWER, 1.0, places=9)                    # the power's, not 123 W's

    def test_l1_the_log_says_the_live_shape(self):
        mesh, _fingerprint = slab_fingerprint_and_points()
        answer = solved(with_field(mesh, by_measure(mesh, FIELD_TOTAL)), heat_shape="live")
        said = [line for line in answer["log"] if "live" in line and "shape" in line]
        self.assertEqual(len(said), 1, answer["log"])
        self.assertIn(f"{len(mesh.points)} fractions", said[0])
        self.assertIn(mesh.fingerprint(), said[0])


class WhatIsNotALiveShapeIsRefused(unittest.TestCase):

    def test_l2_a_word_other_than_live_is_refused_by_name(self):
        mesh, _fingerprint = slab_fingerprint_and_points()
        with self.assertRaisesRegex(Exception, "heat_shape is a stated file"):
            solved(with_field(mesh, by_measure(mesh, POWER)), heat_shape="engine")

    def test_l2_a_stated_file_with_an_arrived_field_stays_refused(self):
        mesh, fingerprint = slab_fingerprint_and_points()
        stated = shape_file(g4native.normalised_shape(mesh.point_measures()), fingerprint)
        with self.assertRaisesRegex(Exception, "both shape the heat"):
            solved(with_field(mesh, by_measure(mesh, POWER)), heat_shape=stated)

    def test_l3_live_with_no_field_arrived_is_refused_not_uniform(self):
        with self.assertRaisesRegex(Exception, "the live shape did not arrive"):
            solved(request(0.0, DT, POWER), heat_shape="live")

    def test_l4_live_with_a_field_on_another_mesh_is_refused(self):
        mesh, _fingerprint = slab_fingerprint_and_points()
        other = Mesh(mesh.geometry, mesh.frame, [(x * 1.01, y, z) for x, y, z in mesh.points], mesh.cell_type,
                     mesh.cells, support=mesh.support, faces=dict(mesh.faces), face_cells=dict(mesh.face_cells))
        asked = with_field(other, by_measure(other, POWER))
        asked["meshes"] = {"Slab": mesh.to_dict()}
        with self.assertRaisesRegex(Exception, "arrived on a mesh this solve was not given"):
            solved(asked, heat_shape="live")


if __name__ == "__main__":
    print("MESHFEM'S LIVE SHAPE IS A SHAPE, TIMES THE KINETICS' POWER")
    unittest.main(verbosity=1)
