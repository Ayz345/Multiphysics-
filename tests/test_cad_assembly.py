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


if __name__ == "__main__":
    loaded = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=1).run(loaded)
    if outcome.wasSuccessful():
        print("\nTHE FACE TWO BODIES SHARE IS ONE FACE")
    sys.exit(0 if outcome.wasSuccessful() else 1)
