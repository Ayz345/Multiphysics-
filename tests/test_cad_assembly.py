"""Several bodies that touch: one file, several solids, and the faces they share.

Roadmap stage 6, its third milestone. An assembly imported as one file has
interfaces, and an interface is where every coupled problem after this one
lives - a pellet against its cladding, a solid against a fluid. What is pinned
here is what `g4cad` says about such a file:

  fragmented, always   where two solids touch, OpenCASCADE makes their two
                       coincident faces one face that both own. A file of
                       several solids is seen that way by everything - the
                       importer, the painter, the mesher - so a name is given
                       and found on the assembly as it will be meshed
  a body is a solid    picked by what it is - volume, centre, box - never by
                       the order the file lists it in; named from the file
                       where the file names its parts
  the shared face      found from OpenCASCADE's topology, one signature seen
                       from both sides, and called by the two bodies' names in
                       the order they sort - whatever order anything else is in
  a body alone         meshed without its neighbour, it has the faces it has
                       beside it, the shared one among them

Needs gmsh; skipped by name without it.
"""

import json
import math
import os
import random
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
for folder in (os.path.dirname(HERE), HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import g4cad                                              # noqa: E402
import g4volmesh                                          # noqa: E402

ROOT = os.path.dirname(HERE)
WALL = os.path.join(ROOT, "examples", "engines", "wall.step")
BRACKET = os.path.join(ROOT, "examples", "engines", "bracket.step")


def has_gmsh():
    try:
        import gmsh                                       # noqa: F401
    except ImportError:
        return False
    return True


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class TheFile(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.bodies, cls.interfaces = g4cad.describe_all(WALL)

    def test_each_solid_is_a_body_named_from_the_file(self):
        self.assertEqual([name for name, _r, _f in self.bodies],
                         ["Lower", "Upper"])
        lower, upper = (record for _n, record, _f in self.bodies)
        self.assertAlmostEqual(lower["volume_m3"], 0.02 * 0.02 * 0.005,
                               delta=1e-15)
        self.assertAlmostEqual(upper["volume_m3"], 0.02 * 0.02 * 0.010,
                               delta=1e-15)
        for record in (lower, upper):
            self.assertEqual(record["digest"], g4cad.digest(WALL))
            self.assertEqual(sorted(record["solid"]),
                             ["box_m", "centre", "volume_m3"])
            self.assertEqual(record["faces"], {})

    def test_the_face_they_share_is_one_face_seen_from_both_sides(self):
        (interface,) = self.interfaces
        self.assertEqual(interface["between"], (0, 1))
        (shared,) = interface["faces"]
        self.assertEqual(shared["type"], "Plane")
        self.assertAlmostEqual(shared["area"], 0.02 * 0.02, delta=1e-15)
        self.assertAlmostEqual(shared["centre"][2], 0.005, delta=1e-12)
        for _name, _record, faces in self.bodies:
            mine = [sig for _tag, sig in faces
                    if g4cad.apart(sig, shared, 0.03) <= g4cad.MATCH_TOLERANCE]
            self.assertEqual(len(mine), 1)

    def test_a_file_of_one_solid_is_one_body_with_no_solid_to_pick(self):
        bodies, interfaces = g4cad.describe_all(BRACKET)
        ((_name, record, faces),) = bodies
        self.assertNotIn("solid", record)
        self.assertEqual((len(faces), interfaces), (9, []))
        alone, _faces = g4cad.describe(BRACKET)
        self.assertEqual(record, alone)

    def test_describe_says_where_an_assembly_is_brought_in(self):
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.describe(WALL)
        self.assertIn("describe_all", str(caught.exception))

    def test_its_name_does_not_depend_on_any_order(self):
        """Gate's C5: a boundary condition that refers to it has to find the
        same face whatever order the bodies were imported, listed or tagged."""
        names = ["Upper", "Lower", "lower", "Clad", "Fuel 2", "Fuel 10"]
        for _ in range(20):
            first, second = random.sample(names, 2)
            self.assertEqual(g4cad.interface_name(first, second),
                             g4cad.interface_name(second, first))
        self.assertEqual(g4cad.interface_name("Upper", "Lower"), "Lower|Upper")


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class ABodyOfAnAssembly(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        bodies, cls.interfaces = g4cad.describe_all(WALL)
        cls.volumes = {name: {"name": name, "shape": "cad", "unit": "m",
                              "params": record}
                       for name, record, _faces in bodies}
        cls.faces = {name: [sig for _t, sig in faces]
                     for name, _r, faces in bodies}

    def test_it_is_picked_by_what_it_is_not_by_where_it_is_listed(self):
        for name, thickness in (("Lower", 0.005), ("Upper", 0.010)):
            body = g4volmesh.Body.from_volume(self.volumes[name]).mesh(0.004)
            self.assertAlmostEqual(body.volume_m3, 0.02 * 0.02 * thickness,
                                   delta=1e-15)
            heights = [point[2] for point in body.nodes.values()]
            low = 0.0 if name == "Lower" else 0.005
            self.assertAlmostEqual(min(heights), low, delta=1e-12)
            self.assertAlmostEqual(max(heights), low + thickness, delta=1e-12)

    def test_a_name_on_it_is_found_with_or_without_its_neighbour(self):
        """The top of the lower slab IS the shared face: named on the
        fragmented assembly, found on the body meshed alone."""
        volume = json.loads(json.dumps(self.volumes["Lower"]))
        top = next(sig for sig in self.faces["Lower"]
                   if abs(sig["centre"][2] - 0.005) < 1e-12)
        volume["params"]["faces"] = {"joint": [top]}
        body = g4volmesh.Body.from_volume(volume).mesh(0.004)
        self.assertEqual(sorted(body.faces()), ["joint"])
        for node in body.face_nodes["joint"]:
            self.assertAlmostEqual(body.nodes[node][2], 0.005, delta=1e-12)

    def test_a_record_that_fits_no_solid_of_the_file_is_refused(self):
        volume = json.loads(json.dumps(self.volumes["Upper"]))
        volume["params"]["solid"]["volume_m3"] *= 1.5
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.Body.from_volume(volume).mesh(0.004)
        said = str(caught.exception)
        self.assertIn("holds 2 solids and none of them is the one", said)
        self.assertIn("import it again", said)

    def test_a_nonsense_solid_record_is_refused(self):
        volume = json.loads(json.dumps(self.volumes["Upper"]))
        volume["params"]["solid"] = {"volume_m3": "big"}
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.Body.from_volume(volume).mesh(0.004)
        self.assertIn("a solid is kept as its volume", str(caught.exception))

    def test_a_body_with_no_solid_picked_in_a_file_of_two_is_refused(self):
        volume = json.loads(json.dumps(self.volumes["Upper"]))
        del volume["params"]["solid"]
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.Body.from_volume(volume).mesh(0.004)
        self.assertIn("holds 2 solids", str(caught.exception))

    def test_its_size_is_held_to_its_record_like_any_part_s(self):
        """The first review's F2, for a member of an assembly."""
        volume = json.loads(json.dumps(self.volumes["Upper"]))
        volume["params"]["area_m2"] = 1.0
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.Body.from_volume(volume).mesh(0.004)
        self.assertIn("the record says 1.0", str(caught.exception))


def wall_volumes():
    bodies, shared = g4cad.describe_all(WALL)
    volumes = [{"name": name, "shape": "cad", "unit": "m", "params": record}
               for name, record, _faces in bodies]
    for volume, (_n, _r, faces), (label, height) in zip(
            volumes, bodies, (("under", 0.0), ("top", 0.015))):
        volume["params"]["faces"] = {label: [
            sig for _t, sig in faces if abs(sig["centre"][2] - height) < 1e-12]}
    interfaces = [{"name": g4cad.interface_name("Upper", "Lower"),
                   "between": ["Lower", "Upper"], "faces": shared[0]["faces"],
                   "conformal": True}]
    return volumes, interfaces


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class MeshedTogether(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.volumes, cls.interfaces = wall_volumes()
        cls.bodies = g4volmesh.mesh_together(cls.volumes, cls.interfaces, 0.003)
        cls.union = g4volmesh.joined(cls.bodies)

    def test_each_body_has_its_own_faces_and_the_one_they_share(self):
        self.assertEqual(sorted(self.bodies["Lower"].faces()),
                         ["Lower|Upper", "under"])
        self.assertEqual(sorted(self.bodies["Upper"].faces()),
                         ["Lower|Upper", "top"])

    def test_the_shared_face_s_nodes_are_both_bodies_own(self):
        """Conformal by construction: gmsh's node, once, in both."""
        tags = {name: {body.mesher_tags[n]
                       for n in body.face_nodes["Lower|Upper"]}
                for name, body in self.bodies.items()}
        self.assertEqual(tags["Lower"], tags["Upper"])
        self.assertGreater(len(tags["Lower"]), 20)
        total = sum(len(body.nodes) for body in self.bodies.values())
        self.assertEqual(len(self.union.nodes), total - len(tags["Lower"]))

    def test_the_union_encloses_both_and_is_a_usable_mesh(self):
        mesh = self.union.to_mesh().usable("the wall")
        self.assertAlmostEqual(mesh.total_measure(), 6e-6, delta=1e-15)
        self.assertEqual(sorted(self.union.face_nodes),
                         ["Lower:under", "Lower|Upper", "Upper:top"])
        self.assertEqual(sorted(self.union.element_sets), ["Lower", "Upper"])
        self.assertEqual(sum(len(ids) for ids in
                             self.union.element_sets.values()),
                         len(self.union.elements))

    def test_a_name_that_is_also_the_shared_face_s_is_refused(self):
        volumes, interfaces = wall_volumes()
        volumes[0]["params"]["faces"]["Lower|Upper"] = \
            volumes[0]["params"]["faces"].pop("under")
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.mesh_together(volumes, interfaces, 0.003)
        self.assertIn("One name is one face", str(caught.exception))

    def test_bodies_that_are_not_one_file_s_are_not_meshed_as_one(self):
        volumes, interfaces = wall_volumes()
        box = {"name": "Wall", "shape": "box", "unit": "m",
               "params": {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0}}
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.mesh_together([volumes[0], box], interfaces, 0.003)
        self.assertIn("solids of one CAD file", str(caught.exception))

    def test_the_deck_has_a_material_for_each_and_nobody_s_word_in_it(self):
        deck = self.union.heat_deck(
            {"Lower": 15.0, "Upper": 3.0},
            {"Lower:under": 300.0, "Upper:top": 350.0},
            source={"Upper": 5e6})
        self.assertIn("*ELSET, ELSET=B_1", deck)
        self.assertIn("*SOLID SECTION, ELSET=B_2, MATERIAL=BODY_2", deck)
        self.assertIn("B_2, BF, 5000000", deck)
        self.assertNotIn("B_1, BF", deck)
        for line in deck.splitlines():
            if not line.startswith("**"):
                self.assertNotIn("Lower", line)
                self.assertNotIn("Upper", line)
        with self.assertRaises(g4volmesh.MeshError):
            self.union.heat_deck(15.0, {"Lower:under": 300.0})
        with self.assertRaises(g4volmesh.MeshError):
            self.bodies["Lower"].heat_deck({"Lower": 15.0}, {"under": 300.0})

    def test_each_side_s_account_of_the_face_is_scikit_fem_s_and_its_own(self):
        """A linear field through two conductivities: the flux is one number
        and each body's own elements give it, with the sign of which way is
        out of that body."""
        import numpy
        import g4fem
        mesh = self.union.to_mesh()
        solid = g4fem.Solid(mesh, label="Wall")
        cells = {name: [i - 1 for i in ids]
                 for name, ids in self.union.element_sets.items()}
        # T = 300 + 1000 z below the face, continuous and five times steeper
        # above: k dT/dz is 15000 W/m2 on both sides, downward.
        values = numpy.array([300 + 1000 * z if z <= 0.005
                              else 305 + 5000 * (z - 0.005)
                              for _x, _y, z in mesh.points])
        triangles = [[i - 1 for i in facet]
                     for facet in self.union.face_facets["Lower|Upper"]]
        out_of_lower = solid.crossing(triangles, cells["Lower"], 15.0, values)
        out_of_upper = solid.crossing(triangles, cells["Upper"], 3.0, values)
        self.assertAlmostEqual(out_of_lower, -15000 * 4e-4, delta=1e-9)
        self.assertAlmostEqual(out_of_upper, +15000 * 4e-4, delta=1e-9)
        shares = solid.measures_of(cells["Upper"])
        self.assertAlmostEqual(float(shares.sum()), 4e-6, delta=1e-18)
        self.assertEqual(float(shares[[i for i, p in enumerate(mesh.points)
                                       if p[2] < 0.005 - 1e-9]].sum()), 0.0)
        with self.assertRaises(g4fem.FemError):
            solid.crossing([[i - 1 for i in facet] for facet in
                            self.union.face_facets["Lower:under"]],
                           cells["Lower"], 15.0, values)


if __name__ == "__main__":
    loaded = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=1).run(loaded)
    if outcome.wasSuccessful():
        print("\nTHE FACE TWO BODIES SHARE IS ONE FACE")
    sys.exit(0 if outcome.wasSuccessful() else 1)
