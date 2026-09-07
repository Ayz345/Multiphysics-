"""A body meshed from the geometry it is already described by.

The point of stage 3 is that a spatial solve stops needing a second geometry.
A CalculiX case used to be a deck somebody wrote beside the app: the app had a
pellet, the solver had a mesh, and nothing checked they were the same object.

These checks are about the join. The mesh has to enclose the volume the
geometry states, and its faces have to be findable by name - because a
boundary condition names a face, and a name taken from the mesher's own
numbering would move the moment anything about the build changed, putting the
condition on a different surface without saying so.

Nothing here runs a solver. `tests/check_meshed_heat.py` does that, and
compares the field against the closed form for a heated cylinder.

Skipped where gmsh is not installed, which is most interpreters: it is an
optional dependency and the rest of the app does not need it.
"""

import math
import os
import tempfile
import unittest

import g4volmesh


def has_gmsh():
    try:
        import gmsh                                       # noqa: F401
    except ImportError:
        return False
    return True


PELLET = {"name": "Fuel", "shape": "tube", "unit": "m",
          "params": {"rmin": 0.0, "rmax": 0.0041, "half_z": 0.0063}}
SHELL = {"name": "Clad", "shape": "tube", "unit": "m",
         "params": {"rmin": 0.0041, "rmax": 0.0048, "half_z": 0.0063}}
BLOCK = {"name": "Wall", "shape": "box", "unit": "m",
         "params": {"half_x": 0.05, "half_y": 0.25, "half_z": 0.25}}
BALL = {"name": "Ball", "shape": "sphere", "unit": "m",
        "params": {"rmin": 0.0, "rmax": 0.005}}


class WhatCanBeMeshed(unittest.TestCase):

    def test_an_imported_mesh_is_refused_for_what_it_is(self):
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.Body.from_volume({"name": "Bracket", "shape": "mesh",
                                        "unit": "mm", "params": {}})
        self.assertIn("no interior to fill", str(caught.exception))

    def test_a_shell_must_have_room_between_its_radii(self):
        body = g4volmesh.Body.from_volume(
            {"name": "Bad", "shape": "sphere", "unit": "m",
             "params": {"rmin": 0.01, "rmax": 0.005}})
        with self.assertRaises(g4volmesh.MeshError):
            body._dimensions()

    def test_units_are_read_from_the_geometry(self):
        centimetres = g4volmesh.Body.from_volume(
            {"name": "Fuel", "shape": "tube", "unit": "cm",
             "params": {"rmin": 0.0, "rmax": 0.41, "half_z": 0.63}})
        self.assertAlmostEqual(centimetres._dimensions()["outer"], 0.0041)


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class TheMeshIsTheBody(unittest.TestCase):

    def test_it_encloses_the_volume_the_geometry_states(self):
        for volume, size, exact in (
                (PELLET, 0.0015, math.pi * 0.0041 ** 2 * 0.0126),
                (SHELL, 0.0008, math.pi * (0.0048 ** 2 - 0.0041 ** 2) * 0.0126),
                (BLOCK, 0.06, 0.1 * 0.5 * 0.5),
                (BALL, 0.0015, 4 / 3 * math.pi * 0.005 ** 3)):
            with self.subTest(body=volume["name"]):
                body = g4volmesh.Body.from_volume(volume)
                body.mesh(size=size)
                self.assertLess(abs(body.volume_m3 - exact) / exact, 1e-9)
                self.assertGreater(len(body.elements), 100)

    def test_faces_are_named_for_where_they_are(self):
        for volume, size, names in (
                (PELLET, 0.0015, {"side", "z+", "z-"}),
                (SHELL, 0.0008, {"inner", "outer", "z+", "z-"}),
                (BLOCK, 0.06, {"x-", "x+", "y-", "y+", "z-", "z+"}),
                (BALL, 0.0015, {"surface"})):
            with self.subTest(body=volume["name"]):
                body = g4volmesh.Body.from_volume(volume)
                body.mesh(size=size)
                self.assertEqual(set(body.faces()), names)
                for nodes in body.faces().values():
                    self.assertTrue(nodes)

    def test_the_names_survive_a_change_of_resolution(self):
        """A boundary condition must not move when the mesh is refined."""
        coarse = g4volmesh.Body.from_volume(SHELL)
        coarse.mesh(size=0.0009)
        fine = g4volmesh.Body.from_volume(SHELL)
        fine.mesh(size=0.0005)
        self.assertEqual(set(coarse.faces()), set(fine.faces()))
        self.assertNotEqual(len(coarse.nodes), len(fine.nodes))
        # And each named face still sits where its name says.
        for body in (coarse, fine):
            for ident in body.faces()["inner"]:
                x, y, _z = body.nodes[ident]
                self.assertLess(math.hypot(x, y), 0.00445)
            for ident in body.faces()["outer"]:
                x, y, _z = body.nodes[ident]
                self.assertGreater(math.hypot(x, y), 0.00445)

    def test_a_sliver_mesh_is_refused_before_the_solver_sees_it(self):
        body = g4volmesh.Body.from_volume(PELLET)
        with self.assertRaises(g4volmesh.MeshError) as caught:
            body.mesh(size=0.0015, min_quality=0.99)
        self.assertIn("shape quality", str(caught.exception))

    def test_second_order_elements_are_refused_rather_than_written_wrong(self):
        body = g4volmesh.Body.from_volume(PELLET)
        with self.assertRaises(g4volmesh.MeshError) as caught:
            body.mesh(size=0.0015, order=2)
        self.assertIn("CalculiX", str(caught.exception))


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class TheDeckNamesFacesNotTags(unittest.TestCase):

    def body(self):
        body = g4volmesh.Body.from_volume(PELLET)
        body.mesh(size=0.0015)
        return body

    def test_a_condition_on_a_face_that_does_not_exist_is_refused(self):
        with self.assertRaises(g4volmesh.MeshError) as caught:
            self.body().heat_deck(conductivity=3.0, boundary={"north": 600.0})
        message = str(caught.exception)
        self.assertIn("north", message)
        self.assertIn("side", message)          # it lists what there is

    def test_the_deck_carries_the_mesh_and_the_named_sets(self):
        body = self.body()
        deck = body.heat_deck(conductivity=3.0, boundary={"side": 600.0},
                              source=1e8)
        self.assertIn("*ELEMENT, TYPE=C3D4", deck)
        self.assertIn("*NSET, NSET=F_side", deck)
        self.assertIn("F_side, 11, 11, 600", deck)
        self.assertIn("EALL, BF, 100000000", deck)
        self.assertIn("*HEAT TRANSFER, STEADY STATE", deck)
        # Self-contained: the bridge refuses a deck that reads another file.
        self.assertNotIn("*INCLUDE", deck.upper())
        self.assertEqual(deck.count("*NODE\n"), 1)

    def test_a_face_left_out_is_adiabatic_and_says_nothing(self):
        deck = self.body().heat_deck(conductivity=3.0,
                                     boundary={"side": 600.0})
        self.assertNotIn("F_zP, 11", deck)
        self.assertNotIn("F_zM, 11", deck)

    def test_a_nonpositive_conductivity_is_refused(self):
        with self.assertRaises(g4volmesh.MeshError):
            self.body().heat_deck(conductivity=0.0, boundary={"side": 600.0})

    def test_a_partial_field_is_refused_rather_than_averaged(self):
        body = self.body()
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.read_field("temperatures (nt) for set NALL and time\n"
                                 "1, 600.0\n", body.nodes)
        self.assertIn("partial field", str(caught.exception))

    def test_a_complete_field_reads_back(self):
        body = self.body()
        lines = ["temperatures (nt) for set NALL and time  1.000000"]
        # Space separated, which is the format CalculiX actually writes.
        lines += [f"{ident:10d}   {600.0 + ident:.6E}"
                  for ident in sorted(body.nodes)]
        field = g4volmesh.read_field("\n".join(lines), body.nodes)
        self.assertEqual(len(field), len(body.nodes))
        self.assertAlmostEqual(field[min(body.nodes)], 600.0 + min(body.nodes))


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class ReducingAMeshOntoAField(unittest.TestCase):
    """A cloud of tetrahedra onto cells along one direction.

    Not a conversion: the same mesh binned along `r` and along `z` gives two
    different, both correct, answers, so the direction is stated rather than
    inferred. Each cell carries the volume of body it actually covers, which
    is what makes the reduction a volume average and a later remap conserve.
    """

    def body(self, size=0.0011):
        body = g4volmesh.Body.from_volume(PELLET)
        body.mesh(size=size)
        return body

    def flat(self, body, value=500.0):
        return {ident: value for ident in body.nodes}

    def test_a_uniform_field_reduces_to_itself(self):
        body = self.body()
        field = g4volmesh.to_field(body, self.flat(body), axis="r", cells=6)
        self.assertAlmostEqual(field.reduce(), 500.0, places=9)
        for value in field.values:
            self.assertAlmostEqual(value, 500.0, places=9)

    def test_the_cells_carry_the_volume_they_cover(self):
        body = self.body()
        field = g4volmesh.to_field(body, self.flat(body), axis="r", cells=6)
        exact = math.pi * 0.0041 ** 2 * 0.0126
        # Under the exact volume by the faceting of the curved surface, and
        # never over it: the tetrahedra are inscribed.
        self.assertLess(sum(field.measures), exact)
        self.assertGreater(sum(field.measures), 0.98 * exact)
        # Radial cells grow outward, which is the whole reason measures exist.
        self.assertGreater(field.measures[-1], 5 * field.measures[0])

    def test_it_says_which_direction_and_whose_body(self):
        body = self.body()
        field = g4volmesh.to_field(body, self.flat(body), axis="z", cells=4)
        self.assertEqual(field.axis, "z")
        self.assertEqual(field.body, "Fuel")

    def test_the_same_mesh_along_two_axes_is_two_answers(self):
        body = self.body()
        # A field varying with radius is flat along z, and vice versa.
        radial = {i: 100.0 + math.hypot(x, y) * 1e5
                  for i, (x, y, _z) in body.nodes.items()}
        along_r = g4volmesh.to_field(body, radial, axis="r", cells=6)
        along_z = g4volmesh.to_field(body, radial, axis="z", cells=6)
        self.assertGreater(max(along_r.values) - min(along_r.values), 100.0)
        self.assertLess(max(along_z.values) - min(along_z.values), 20.0)
        self.assertTrue(along_r.compatible(along_z))

    def test_a_cell_that_caught_nothing_is_refused(self):
        body = self.body(size=0.0016)
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.to_field(body, self.flat(body), axis="r", cells=400)
        self.assertIn("caught no element", str(caught.exception))

    def test_an_unknown_axis_is_refused(self):
        body = self.body()
        with self.assertRaises(g4volmesh.MeshError):
            g4volmesh.to_field(body, self.flat(body), axis="theta", cells=4)

    def test_the_reduction_survives_a_remap(self):
        body = self.body()
        varying = {i: 300.0 + 2e4 * math.hypot(x, y)
                   for i, (x, y, _z) in body.nodes.items()}
        # Six, not more: near the axis a radial cell is a sliver of volume
        # and catches no tetrahedron at this mesh size, which `to_field`
        # refuses rather than reporting as empty.
        field = g4volmesh.to_field(body, varying, axis="r", cells=6)
        coarse = field.remap([0, 0.5, 1.0])
        self.assertAlmostEqual(coarse.reduce(), field.reduce(), places=8)


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class TheNodalFieldIsKept(unittest.TestCase):
    """What was solved, not only the summary it was reduced to.

    A coupling needs one profile along one direction, and that is what a
    solve answers with. It is not everything the solver computed: a peak
    between two of the profile's cells is a peak the profile cannot report,
    and a body's hot spot is often exactly there. So the nodal field and the
    mesh under it are written out beside the deck.
    """

    def body(self):
        made = g4volmesh.Body.from_volume(
            {"name": "Pellet", "shape": "tube", "unit": "m",
             "params": {"rmin": 0.0, "rmax": 0.0041, "half_z": 0.0063}})
        made.mesh(size=0.0018)
        return made

    def parabola(self, body):
        """Hottest on the rim, which is a place the profile can be checked at."""
        return {tag: 900.0 + 3e7 * (x * x + y * y)
                for tag, (x, y, _z) in body.nodes.items()}

    def written(self, body, field):
        folder = tempfile.mkdtemp(prefix="volmesh_")
        path = g4volmesh.write_vtk(body, field, os.path.join(folder, "t.vtk"))
        return path.read_text(encoding="utf-8")

    def test_it_holds_every_node_and_every_element(self):
        body = self.body()
        text = self.written(body, self.parabola(body))
        self.assertIn(f"POINTS {len(body.nodes)} double", text)
        self.assertIn(f"CELLS {len(body.elements)} {5 * len(body.elements)}",
                      text)
        self.assertIn(f"POINT_DATA {len(body.nodes)}", text)
        self.assertIn("SCALARS temperature double 1", text)

    def test_every_cell_is_a_tetrahedron(self):
        body = self.body()
        lines = self.written(body, self.parabola(body)).splitlines()
        start = lines.index(f"CELL_TYPES {len(body.elements)}") + 1
        self.assertEqual(set(lines[start:start + len(body.elements)]), {"10"})

    def test_a_node_the_solver_did_not_report_is_not_invented(self):
        """NaN, which a reader shows as a hole. Zero would show as very cold."""
        body = self.body()
        field = self.parabola(body)
        for tag in list(field)[:3]:
            del field[tag]
        self.assertEqual(self.written(body, field).lower().count("nan"), 3)

    def test_the_peak_is_the_mesh_s_own_and_not_a_cell_average(self):
        body = self.body()
        found = g4volmesh.extremes(body, self.parabola(body))
        rim = 900.0 + 3e7 * 0.0041 ** 2          # 1404.3 K, a 504 K rise
        self.assertAlmostEqual(found["max"], rim, delta=1.0)
        self.assertAlmostEqual(found["min"], 900.0, delta=5.0)
        self.assertAlmostEqual(math.hypot(*found["max_at"][:2]), 0.0041,
                               places=4)
        # The reduction cannot see it: the outermost cell is an average over a
        # shell, so its value sits below the rim it contains.
        # Four cells, not more: near the axis a radial cell is a sliver of
        # volume and catches no tetrahedron at this mesh size.
        profile = g4volmesh.to_field(body, self.parabola(body), axis="r",
                                     cells=4)
        self.assertLess(profile.values[-1], found["max"] - 25.0)

    def test_a_solve_that_reported_nothing_says_so(self):
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.extremes(self.body(), {})
        self.assertIn("no nodal values", str(caught.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
