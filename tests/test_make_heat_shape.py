"""
Stage 8, M3-6 (Gate's ruling of 20 Oct 17:31, QD): the pure parts of the heat shape's precompute,
examples/engines/krusty/make_heat_shape.py - what the sealed run relies on and can be tested without OpenMC or preCICE.

- The bins of a tally that g4native.openmc_mesh_field refuses (a mesh and a cell filter) are built into a MeshField by
  the SAME expressions in the same order: on a tally the door reads, the two are equal bit for bit, and a change
  in one bin is found.
- The sigma rides the SAME map as the values: each carried by a linear map with non-negative shares, so the carried
  sigma at a node is sum w sigma - an upper bound on the carried value's sigma whatever the correlations.
- A bin centroid in no tetrahedron is found as such; an FE node beyond the tally mesh's annulus is found as such.
- The written file is what the worker's own reader loads; the fractions' sum within eps of 1 (derived), none negative.

    python tests/test_make_heat_shape.py
"""
import importlib.util
import json
import math
import sys
import tempfile
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

import g4mapping  # noqa: E402
import g4native  # noqa: E402
from g4meshfield import Mesh, MeshField  # noqa: E402

EPS = 2.220446049250313e-16


def precompute():
    spec = importlib.util.spec_from_file_location(
        "make_heat_shape", ROOT / "examples" / "engines" / "krusty" / "make_heat_shape.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# -- a statepoint as openmc_mesh_field reads one: a 2 x 3 x 2 cylindrical mesh, one filter, one score -------------------
class FakeMesh:
    def __init__(self):
        self.id, self.dimension = 7, (2, 3, 2)
        self.indices = [(i, j, k) for k in (1, 2) for j in (1, 2, 3) for i in (1, 2)]
        self.volumes = np.array([[[1.5 + i + 0.25 * j + 0.125 * k for k in range(2)] for j in range(3)]
                                 for i in range(2)])
        self.centroids = np.array([[[[0.1 + i, 0.2 * j - 0.3, 1.7 * k - 0.9] for k in range(2)] for j in range(3)]
                                   for i in range(2)])


class FakeMeshFilter:
    def __init__(self, mesh):
        self.mesh = mesh


class FakeTally:
    def __init__(self, means):
        self.filters = [FakeMeshFilter(FakeMesh())]
        self.means = np.array(means).reshape(len(means), 1, 1)

    def get_values(self, scores, value):
        assert value == "mean"
        return self.means


class FakeStatepoint:
    def __init__(self, tally):
        self.tally = tally

    def get_tally(self, id):
        return self.tally


FAKE_OPENMC = types.SimpleNamespace(MeshFilter=FakeMeshFilter, RegularMesh=type("RegularMesh", (), {}),
                                    CylindricalMesh=FakeMesh)
MEANS = [3.1e-3, 0.0, 7.7e-2, 1.0 / 3.0, 2.5e-4, 9.9, 0.1, 0.2, 0.3, 1e-9, 4.4, 5.5]
ORIGIN = [0.5, -0.25, 2.0]


class TheBinsAreTheDoorsBins(unittest.TestCase):

    def door(self, means):
        return g4native.openmc_mesh_field(FakeStatepoint(FakeTally(means)), FAKE_OPENMC, "heat_source", "Fuel",
                                          {"tally": 1, "origin": ORIGIN}, "heating-local", 1.0)

    def built(self, means):
        mesh = FakeMesh()
        return precompute().field_from_bins(mesh.indices, mesh.centroids, mesh.volumes, MEANS if means is None
                                            else means, ORIGIN, "Fuel", 1.0, "a test's bins")

    def test_equal_bit_for_bit(self):
        found = precompute().same_field(self.door(MEANS), self.built(MEANS))
        self.assertEqual(found, {"points": [], "measures": [], "values": []})

    def test_a_change_in_one_bin_is_found(self):
        moved = list(MEANS)
        moved[3] = moved[3] * (1 + 2.0 ** -40)          # a few hundred ulps: survives the product by eV, unlike one
        self.assertNotEqual(self.door(moved)["values"][3], self.door(MEANS)["values"][3])
        found = precompute().same_field(self.door(MEANS), self.built(moved))
        self.assertEqual(found, {"points": [], "measures": [], "values": [3]})

    def test_a_signed_zero_differs(self):
        self.assertEqual(precompute().bitwise_mismatches([0.0, 1.0], [-0.0, 1.0]), [0])


class Weighted:
    """A conservative map with fixed non-negative shares W[target][source], recording what it was opened with."""

    def __init__(self, shares):
        self.shares, self.opened = shares, []

    def open(self, spec):
        self.opened.append((spec["method"], spec["constraint"], json.dumps(spec["target"]["points"])))
        backend = self

        class Service:
            def map(self, columns):
                return [[math.fsum(w * column[i] for i, w in enumerate(row)) for row in backend.shares]
                        for column in columns]

            def describe(self):
                return "a test's fixed shares"

            def close(self):
                pass
        return Service()


class TheSigmaRidesTheSameMap(unittest.TestCase):

    def test_values_and_sigma_by_one_map(self):
        module = precompute()
        source = MeshField(Mesh("Fuel", "body", [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]], "vertex",
                                measures=[1.0, 1.0], support="body"), [2.0, 6.0], "total", "cell", body="Fuel")
        sigma = MeshField(source.mesh, [0.5, 0.25], "total", "cell", body="Fuel")
        target = Mesh("Fuel", "body", [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], "tetra", cells=[[0, 1, 2, 3]],
                      support="body")
        shares = [[1.0, 0.0], [0.0, 0.5], [0.0, 0.5], [0.0, 0.0]]
        backend = Weighted(shares)
        with g4mapping.use_backend(backend):
            values, carried = module.carry(source.to_dict(), sigma.to_dict(), target)
        self.assertEqual(len({opened for opened in backend.opened}), 1, backend.opened)
        self.assertEqual(backend.opened[0][:2], ("linear-cell-interpolation", "conservative"))
        self.assertEqual(list(values.values), [2.0, 3.0, 3.0, 0.0])
        self.assertEqual(list(carried.values), [0.5, 0.125, 0.125, 0.0])

    def test_the_transfer_is_said_as_json(self):
        """The smoke of 21 Oct 01:03 stopped at shape()'s print of the transfer: map_field hands the record
        read-only, and json.dumps refuses it. The record is printed through transfer_said."""
        module = precompute()
        source = MeshField(Mesh("Fuel", "body", [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]], "vertex",
                                measures=[1.0, 1.0], support="body"), [2.0, 6.0], "total", "cell", body="Fuel")
        sigma = MeshField(source.mesh, [0.5, 0.25], "total", "cell", body="Fuel")
        target = Mesh("Fuel", "body", [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], "tetra", cells=[[0, 1, 2, 3]],
                      support="body")
        shares = [[1.0, 0.0], [0.0, 0.5], [0.0, 0.5], [0.0, 0.0]]
        with g4mapping.use_backend(Weighted(shares)):
            values, _ = module.carry(source.to_dict(), sigma.to_dict(), target)
        with self.assertRaises(TypeError):
            json.dumps(values.transfer)
        said = json.loads(module.transfer_said(values))
        self.assertEqual((said["constraint"], said["method"]), ("conservative", "linear-cell-interpolation"))
        self.assertEqual((said["left"], said["arrived"]), (8.0, 8.0))


class WhereThePointsAre(unittest.TestCase):

    def test_a_point_in_no_tetrahedron(self):
        module = precompute()
        points = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]]
        inside, on_a_face, beyond = [0.1, 0.1, 0.1], [0.0, 0.3, 0.3], [0.6, 0.6, 0.6]
        self.assertEqual(module.outside_every_tet([inside, on_a_face, beyond], points, [[0, 1, 2, 3]]), [2])

    def test_a_node_beyond_the_annulus(self):
        module = precompute()
        nodes = [[0.02, 0.0, 0.0], [0.0, 0.055, 0.125], [0.0201, 0.0, -0.1], [0.0552, 0.0, 0.0],
                 [0.03, 0.0, 0.1252], [0.0199, 0.0, 0.0]]
        self.assertEqual(module.in_the_tally_mesh(nodes, 0.02, 0.055, 0.125, 1e-7), [3, 4, 5])


class TheFileIsWhatTheWorkerReads(unittest.TestCase):

    def test_written_then_read_by_the_workers_reader(self):
        module = precompute()
        values = [3.0, 0.0, 1.0 / 7.0, 2.5e-3, 11.0, 0.3]
        fractions = g4native.normalised_shape(values)
        fingerprint = "0123456789abcdef01234567"
        data = module.shape_file(fractions, fingerprint, "a test's shape")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "heat_shape.json"
            path.write_bytes(data)
            import hashlib
            read, stamp = g4native._stated_shape({"path": str(path), "sha256": hashlib.sha256(data).hexdigest()})
        self.assertEqual(module.bitwise_mismatches(read, fractions), [])
        self.assertEqual(stamp, [0x01234567, 0x89abcdef, 0x01234567])
        for label, ok, said in module.judged_fractions(fractions, len(values)):
            self.assertTrue(ok, f"{label}: {said}")

    def test_a_negative_or_a_short_count_is_judged(self):
        module = precompute()
        verdicts = dict((label, ok) for label, ok, _ in module.judged_fractions([0.5, 0.5, 0.0], 4))
        self.assertFalse(verdicts["P4 every fraction >= 0, one per node"])
        with self.assertRaises(ValueError):
            g4native.normalised_shape([1.0, -1e-300, 2.0])


if __name__ == "__main__":
    print("THE HEAT SHAPE'S PRECOMPUTE: ITS PURE PARTS")
    unittest.main(verbosity=1)
