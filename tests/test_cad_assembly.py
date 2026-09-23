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

    def test_a_shape_of_the_app_s_own_is_not_meshed_with_a_part(self):
        # Since stage 6b's milestone 3b, parts of separate files placed to
        # touch are meshed as one (tests/test_placement.py); one of the app's
        # own shapes still is not, and says so.
        volumes, interfaces = wall_volumes()
        box = {"name": "Wall", "shape": "box", "unit": "m",
               "params": {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0}}
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.mesh_together([volumes[0], box], interfaces, 0.003)
        self.assertIn("they are CAD parts", str(caught.exception))
        self.assertIn("The app's own shapes are each meshed alone",
                      str(caught.exception))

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

    def test_the_shared_face_is_a_mesh_of_its_own_from_either_side(self):
        """Two meshes of one object - the interface, under its one name - so a
        value crosses between them by a mapping a wire can name."""
        import g4mapping
        from g4meshfield import MeshField
        sides = {name: body.face_mesh("Lower|Upper", geometry="Lower|Upper")
                 for name, body in self.bodies.items()}
        for mesh in sides.values():
            mesh.usable("the shared face")
            self.assertEqual((mesh.geometry, mesh.support, mesh.cell_type),
                             ("Lower|Upper", "face", "triangle"))
            self.assertAlmostEqual(mesh.total_measure(), 4e-4, delta=1e-15)
        with self.assertRaises(g4volmesh.MeshError):
            self.bodies["Lower"].face_mesh("nowhere")
        # and an rbf map of a face is refused before preCICE is asked: on a
        # flat one its participant stops, with a stack trace for a message
        field = MeshField(sides["Lower"], [300.0] * len(sides["Lower"].points),
                          "local", "point")
        with self.assertRaises(g4mapping.MappingError) as caught:
            g4mapping.map_field(field, sides["Upper"], "consistent:rbf")
        self.assertIn("linear-cell-interpolation", str(caught.exception))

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


PLATE = {"name": "Plate", "shape": "box", "unit": "mm",
         "params": {"half_x": 30.0, "half_y": 20.0, "half_z": 5.0},
         "pos": {"x": 30.0, "y": 20.0, "z": 5.0}, "pos_unit": "mm"}
HOLE = {"name": "Hole", "shape": "tube", "unit": "mm",
        "params": {"rmin": 0.0, "rmax": 6.0, "half_z": 5.0},
        "pos": {"x": 15.0, "y": 20.0, "z": 5.0}, "pos_unit": "mm"}
BOSS = {"name": "Boss", "shape": "tube", "unit": "mm",
        "params": {"rmin": 0.0, "rmax": 8.0, "half_z": 6.0},
        "pos": {"x": 45.0, "y": 20.0, "z": 16.0}, "pos_unit": "mm"}
PLATE_M3 = 0.06 * 0.04 * 0.01
HOLE_M3 = math.pi * 0.006 ** 2 * 0.01
BOSS_M3 = math.pi * 0.008 ** 2 * 0.012


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class ABodyMadeOfOthers(unittest.TestCase):
    """Boolean operations are OpenCASCADE's; the study keeps the recipe."""

    def test_a_cut_a_fuse_and_what_two_have_in_common(self):
        for op, others, volume in (
                ("cut", [HOLE], PLATE_M3 - HOLE_M3),
                ("fuse", [BOSS], PLATE_M3 + BOSS_M3),
                ("common", [dict(HOLE, params=dict(HOLE["params"], half_z=9.0))],
                 HOLE_M3)):
            with self.subTest(op=op):
                record, faces = g4cad.describe_boolean(
                    {"op": op, "of": PLATE, "with": others})
                self.assertAlmostEqual(record["volume_m3"], volume,
                                       delta=1e-12 * volume)
                self.assertEqual(record["faces"], {})
                self.assertGreater(len(faces), 2)

    def test_the_maker_s_bracket_made_again_in_the_app_s_own_shapes(self):
        """The plate, less the hole, with the boss: bracket.step's recipe."""
        holed = {"name": "Holed", "shape": "cad", "unit": "m",
                 "params": {"boolean": {"op": "cut", "of": PLATE,
                                        "with": [HOLE]}}}
        record, faces = g4cad.describe_boolean(
            {"op": "fuse", "of": holed, "with": [BOSS]})
        shipped, theirs = g4cad.describe(BRACKET)
        self.assertAlmostEqual(record["volume_m3"], shipped["volume_m3"],
                               delta=1e-12 * shipped["volume_m3"])
        self.assertEqual(len(faces), len(theirs))
        for got, wanted in zip(record["box_m"], shipped["box_m"]):
            self.assertAlmostEqual(got, wanted, delta=2e-7)

    def test_what_is_not_one_solid_is_refused_and_says_which(self):
        far = dict(BOSS, pos={"x": 500.0, "y": 0.0, "z": 0.0})
        for recipe, word in (
                ({"op": "fuse", "of": PLATE, "with": [far]}, "2 solids"),
                ({"op": "common", "of": PLATE, "with": [far]}, "0 solids"),
                ({"op": "glue", "of": PLATE, "with": [BOSS]}, "one of cut"),
                ({"op": "cut", "of": PLATE, "with": []}, "at least one")):
            with self.assertRaises(g4cad.CadError) as caught:
                g4cad.describe_boolean(recipe, "Made")
            self.assertIn(word, str(caught.exception))

    def test_its_digest_is_the_recipe_s_and_a_changed_operand_changes_it(self):
        recipe = {"op": "cut", "of": PLATE, "with": [HOLE]}
        record, _faces = g4cad.describe_boolean(recipe)
        self.assertFalse(g4cad.changed(record))
        again, _faces = g4cad.describe_boolean(json.loads(json.dumps(recipe)))
        self.assertEqual(again["digest"], record["digest"])
        wider = json.loads(json.dumps(record))
        wider["boolean"]["with"][0]["params"]["rmax"] = 7.0
        self.assertTrue(g4cad.changed(wider))
        # and the body is then held to its record like any part (review 1, F2)
        volume = {"name": "Made", "shape": "cad", "unit": "m", "params": wider}
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.Body.from_volume(volume).mesh(0.004)
        self.assertIn("is not the part its record describes",
                      str(caught.exception))

    def test_an_operand_that_is_a_file_moves_with_the_study(self):
        folder = tempfile.mkdtemp(prefix="g4cad_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        shutil.copy(BRACKET, os.path.join(folder, "bracket.step"))
        part = {"name": "Bracket", "shape": "cad", "unit": "m",
                "params": {"file": os.path.join(folder, "bracket.step")}}
        slot = dict(HOLE, pos={"x": 30.0, "y": 8.0, "z": 5.0},
                    params=dict(HOLE["params"], rmax=3.0))
        record, _faces = g4cad.describe_boolean(
            {"op": "cut", "of": part, "with": [slot]})
        model = {"geometry": {"volumes": [
            {"name": "Slotted", "shape": "cad", "unit": "m", "params": record}]}}
        said = g4cad.written(model, folder)
        inner = said["geometry"]["volumes"][0]["params"]["boolean"]["of"]
        self.assertEqual(inner["params"]["file"], "bracket.step")
        self.assertTrue(os.path.isabs(record["boolean"]["of"]["params"]["file"]))
        back = g4cad.resolved(json.loads(json.dumps(said)), folder)
        params = back["geometry"]["volumes"][0]["params"]
        self.assertFalse(g4cad.changed(params))
        # the digest did not move with the path, and does with the file
        self.assertEqual(g4cad.source_digest(params), record["digest"])
        os.remove(os.path.join(folder, "bracket.step"))
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.source_digest(params, "Slotted")
        self.assertIn("is not at", str(caught.exception))

    def test_it_is_named_meshed_and_solved_like_any_part(self):
        """Through the bridge's own solve, in process: no solver, no case."""
        import g4engine
        import g4native
        from pathlib import Path
        record, faces = g4cad.describe_boolean(
            {"op": "cut", "of": PLATE, "with": [HOLE]})
        record["faces"] = {
            "cold": [sig for _t, sig in faces if abs(sig["centre"][2]) < 1e-9],
            "bore": [sig for _t, sig in faces if sig["type"] == "Cylinder"]}
        volume = {"name": "Holed", "shape": "cad", "unit": "m", "params": record}
        self.assertEqual(g4cad.meeting_names(record, "Holed"),
                         [("bore", "cold")])
        body = g4volmesh.Body.from_volume(volume).mesh(0.004)
        self.assertEqual(sorted(body.faces()), ["bore", "cold"])
        for node in body.face_nodes["bore"]:
            x, y, _z = body.nodes[node]
            self.assertAlmostEqual(math.hypot(x - 0.015, y - 0.020), 0.006,
                                   delta=1e-9)
        adapter = g4engine.make_adapter(
            "meshfem", "probe",
            {"backend": "g4fem", "mesh_size": 0.004, "conductivity": 22.0,
             "where": ["Holed"], "axis": "x", "cells": 4,
             "boundary": {"Holed": {"bore": 350.0, "cold": 300.0}},
             "edge_precedence": ["cold"]})
        self.assertEqual(adapter.refuses(["Holed"], {"volumes": [volume]}), "")
        request = g4engine.Request(
            [("temperature", "Holed"), ("energy_balance", "Holed")], [],
            geometry={"volumes": [volume]}).to_dict()
        request["inputs"] = {"heat_source": {"Holed": 5.0}}
        folder = tempfile.mkdtemp(prefix="g4cad_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        answer = g4native.solve_meshfem(request, adapter.options(), Path(folder))
        field = answer["mesh_fields"]["temperature"]["Holed"]["values"]
        self.assertGreater(max(field), 300.0)
        self.assertLessEqual(max(field), 350.0 + 1.0)
        self.assertLess(abs(answer["values"]["energy_balance"]["Holed"]), 1e-9)
        self.assertIn(record["digest"][:12],
                      answer["provenance"]["mesh of Holed"])


WALL_OPTIONS = {"backend": "g4fem", "mesh_size": 0.003, "axis": "z",
                "cells": 4, "conductivity": {"Lower": 15.0, "Upper": 3.0},
                "where": ["Lower", "Upper"],
                "boundary": {"Lower": {"under": 300.0}, "Upper": {"top": 350.0}}}


def solved(case, volumes, interfaces, options, heat, bodies):
    """The bridge's own solve, in process: (the answer, each body's range)."""
    import g4engine
    import g4native
    from pathlib import Path
    adapter = g4engine.make_adapter("meshfem", "probe", dict(options))
    geometry = {"volumes": volumes, "interfaces": interfaces}
    request = g4engine.Request(
        [(q, body) for body in bodies
         for q in ("temperature", "energy_balance")], [],
        geometry=geometry).to_dict()
    request["inputs"] = {"heat_source": heat}
    folder = tempfile.mkdtemp(prefix="g4cad_")
    case.addCleanup(shutil.rmtree, folder, ignore_errors=True)
    answer = g4native.solve_meshfem(request, adapter.options(), Path(folder))
    spans = {}
    for body in bodies:
        values = answer["mesh_fields"]["temperature"][body]["values"]
        spans[body] = (min(values), max(values))
    return answer, spans


def renamed(volumes, body, old, new):
    for volume in volumes:
        if volume["name"] == body:
            faces = volume["params"]["faces"]
            faces[new] = faces.pop(old)


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class NobodysWordDecidesWhatIsShared(unittest.TestCase):
    """Stage 6, third review, K1-K4."""

    @classmethod
    def setUpClass(cls):
        cls.heat = {"Lower": 0.0, "Upper": 20.0}
        volumes, interfaces = wall_volumes()
        case = cls("test_two_bodies_may_each_call_a_face_of_their_own_the_same")
        answer, cls.shipped = solved(case, volumes, interfaces, WALL_OPTIONS,
                                     cls.heat, ("Lower", "Upper"))
        cls.shipped_balance = dict(answer["values"]["energy_balance"])
        case.doCleanups()

    def test_two_bodies_may_each_call_a_face_of_their_own_the_same(self):
        # K1: both outer faces called `outside` were taken for the shared
        # face - one body's vanished from the union and the solve refused.
        volumes, interfaces = wall_volumes()
        renamed(volumes, "Lower", "under", "outside")
        renamed(volumes, "Upper", "top", "outside")
        bodies = g4volmesh.mesh_together(volumes, interfaces, 0.003)
        union = g4volmesh.joined(bodies)
        self.assertEqual(union.shared, ["Lower|Upper"])
        self.assertEqual(sorted(union.key_of),
                         [("Lower", "outside"), ("Upper", "outside")])
        for body, height in (("Lower", 0.0), ("Upper", 0.015)):
            nodes = union.face_nodes[union.key_of[(body, "outside")]]
            self.assertTrue(nodes)
            for node in nodes:
                self.assertAlmostEqual(union.nodes[node][2], height, delta=1e-12)
        options = dict(WALL_OPTIONS, boundary={"Lower": {"outside": 300.0},
                                               "Upper": {"outside": 350.0}})
        _answer, spans = solved(self, volumes, interfaces, options, self.heat,
                                ("Lower", "Upper"))
        for body in spans:
            for got, want in zip(spans[body], self.shipped[body]):
                self.assertAlmostEqual(got, want, delta=1e-9)

    def test_a_colon_in_anybody_s_word_changes_nothing(self):
        # K2: a shared face was told by having no colon in its key, and a
        # body's face was `<body>:<face>` - so an interface called
        # `steel:oxide` was nobody's (each balance -1 and +0.727), and
        # `Lower`'s `a:b` was `Lower:a`'s `b` (433 K where 356 K is right).
        volumes, interfaces = wall_volumes()
        interfaces[0]["name"] = "steel:oxide"
        answer, spans = solved(self, volumes, interfaces, WALL_OPTIONS,
                               self.heat, ("Lower", "Upper"))
        for body in spans:
            for got, want in zip(spans[body], self.shipped[body]):
                self.assertAlmostEqual(got, want, delta=1e-9)
        self.assertLess(abs(answer["values"]["energy_balance"]["Lower"]), 0.05)
        self.assertTrue(any("across steel:oxide" in line
                            for line in answer["log"]), answer["log"])

        volumes, interfaces = wall_volumes()
        for volume in volumes:
            if volume["name"] == "Upper":
                volume["name"] = "Lower:a"
        interfaces[0]["between"] = ["Lower", "Lower:a"]
        renamed(volumes, "Lower", "under", "a:b")
        renamed(volumes, "Lower:a", "top", "b")
        bodies = g4volmesh.mesh_together(volumes, interfaces, 0.003)
        union = g4volmesh.joined(bodies)
        keys = [union.key_of[("Lower", "a:b")], union.key_of[("Lower:a", "b")]]
        self.assertEqual(len(set(keys)), 2, keys)
        options = dict(WALL_OPTIONS, where=["Lower", "Lower:a"],
                       conductivity={"Lower": 15.0, "Lower:a": 3.0},
                       boundary={"Lower": {"a:b": 300.0},
                                 "Lower:a": {"b": 350.0}})
        _answer, spans = solved(self, volumes, interfaces, options,
                                {"Lower": 0.0, "Lower:a": 20.0},
                                ("Lower", "Lower:a"))
        for got, want in zip(spans["Lower:a"], self.shipped["Upper"]):
            self.assertAlmostEqual(got, want, delta=1e-9)
        for got, want in zip(spans["Lower"], self.shipped["Lower"]):
            self.assertAlmostEqual(got, want, delta=1e-9)

    def test_no_character_in_a_name_is_a_separator(self):
        # Gate, on K2: every printable candidate, in a body's, a face's and
        # an interface's name, and the shipped wall's numbers to the digit.
        # One is not a body's since stage 6b's repeat: `#` separates a
        # repeated body's instance from its number, and a body's name written
        # with it is refused by name (review 8, B2) - asserted below. A
        # face's and an interface's name may still hold it.
        import g4placement
        for mark in ":|/\\,;.-_ =+#@*'\"()[]{}<>&%$!?~^`":
            volumes, interfaces = wall_volumes()
            upper = f"Up{mark}per" if mark != g4placement.MARK else "Upper"
            for volume in volumes:
                if volume["name"] == "Upper":
                    volume["name"] = upper
            interfaces[0]["between"] = ["Lower", upper]
            interfaces[0]["name"] = f"steel{mark}oxide"
            renamed(volumes, "Lower", "under", f"a{mark}b")
            renamed(volumes, upper, "top", f"b{mark}")
            options = dict(WALL_OPTIONS, where=["Lower", upper],
                           conductivity={"Lower": 15.0, upper: 3.0},
                           boundary={"Lower": {f"a{mark}b": 300.0},
                                     upper: {f"b{mark}": 350.0}})
            answer, spans = solved(self, volumes, interfaces, options,
                                   {"Lower": 0.0, upper: 20.0},
                                   ("Lower", upper))
            self.assertEqual(spans["Lower"], self.shipped["Lower"], mark)
            self.assertEqual(spans[upper], self.shipped["Upper"], mark)
            self.assertEqual(answer["values"]["energy_balance"][upper],
                             self.shipped_balance["Upper"], mark)
            self.assertEqual(answer["values"]["energy_balance"]["Lower"],
                             self.shipped_balance["Lower"], mark)
        volumes, _interfaces = wall_volumes()
        volumes[-1]["name"] = f"Up{g4placement.MARK}per"
        with self.assertRaises(g4placement.PlacementError) as refused:
            g4placement.volumes({"volumes": volumes})
        self.assertIn("a body's name may not hold", str(refused.exception))

    def test_two_interfaces_of_one_body_by_one_name_are_refused(self):
        volumes, interfaces = wall_volumes()
        interfaces.append(dict(interfaces[0]))
        with self.assertRaises(g4volmesh.MeshError) as refused:
            g4volmesh.interfaces_of("Lower", interfaces)
        self.assertIn("both called Lower|Upper", str(refused.exception))
        import g4engine
        adapter = g4engine.make_adapter("meshfem", "probe", dict(WALL_OPTIONS))
        self.assertIn("both called", adapter.refuses(
            ["Lower", "Upper"], {"volumes": volumes, "interfaces": interfaces}))

    def test_an_interface_stated_as_not_conformal_is_not_solved_as_if_it_were(self):
        # K3: `conformal` was written and read by nothing - false gave the
        # conformal answer to the last digit and the record said nothing.
        import g4engine
        volumes, interfaces = wall_volumes()
        interfaces[0]["conformal"] = False
        with self.assertRaises(ValueError) as refused:
            solved(self, volumes, interfaces, WALL_OPTIONS, self.heat,
                   ("Lower", "Upper"))
        self.assertIn("not conformal", str(refused.exception))
        self.assertIn("Lower|Upper", str(refused.exception))
        # and when the study compiles, before any mesher
        adapter = g4engine.make_adapter("meshfem", "probe", dict(WALL_OPTIONS))
        geometry = {"volumes": volumes, "interfaces": interfaces}
        self.assertIn("not conformal",
                      adapter.refuses(["Lower", "Upper"], geometry))
        self.assertEqual(adapter.refuses(["Upper"], geometry), "")
        interfaces[0]["conformal"] = True
        self.assertEqual(adapter.refuses(["Lower", "Upper"], geometry), "")

    def test_one_body_of_a_pair_is_solved_alone_and_its_shared_face_is_said(self):
        # K4: a conductivity stated by body was a TypeError alone; the face it
        # shares was insulated and nobody said so; and holding that face - the
        # two-body refusal's own advice - found no face of that name.
        volumes, interfaces = wall_volumes()
        options = dict(WALL_OPTIONS, where=["Upper"],
                       boundary={"Upper": {"top": 350.0}})
        answer, spans = solved(self, volumes, interfaces, options,
                               {"Upper": 20.0}, ("Upper",))
        self.assertAlmostEqual(spans["Upper"][0], 350.0, delta=1e-9)
        self.assertGreater(spans["Upper"][1], 400.0)      # nowhere else to go
        said = [line for line in answer["log"] if "insulated" in line]
        self.assertTrue(said and "Lower|Upper" in said[0] and "Lower" in said[0],
                        answer["log"])

        options["boundary"] = {"Upper": {"Lower|Upper": 320.0, "top": 350.0}}
        answer, spans = solved(self, volumes, interfaces, options,
                               {"Upper": 20.0}, ("Upper",))
        self.assertAlmostEqual(spans["Upper"][0], 320.0, delta=1e-9)
        self.assertLess(spans["Upper"][1], 400.0)
        self.assertFalse([line for line in answer["log"] if "insulated" in line])

    def test_a_body_that_shares_nothing_comes_back_as_it_was(self):
        volumes, interfaces = wall_volumes()
        alone = dict(volumes[0], name="Elsewhere")
        self.assertIs(g4volmesh.with_interfaces(alone, interfaces), alone)
        named = g4volmesh.with_interfaces(volumes[0], interfaces)
        self.assertEqual(sorted(named["params"]["faces"]),
                         ["Lower|Upper", "under"])
        self.assertEqual(sorted(volumes[0]["params"]["faces"]), ["under"])


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class ThreeInAChain(unittest.TestCase):
    """Stage 6, fourth review, L2: three slabs of one file, A|B and B|C
    stated. 20 x 20 mm, 5, 10 and 5 mm thick, k = 10 everywhere; 300 K under
    and 400 K on top is a line from 300 to 400 K and 20 W through every face."""

    @classmethod
    def setUpClass(cls):
        import gmsh
        cls.folder = tempfile.mkdtemp(prefix="g4cad_")
        path = os.path.join(cls.folder, "chain.step")
        gmsh.initialize()
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.model.add("chain")
            for low, high in ((0, 5), (5, 15), (15, 20)):          # millimetres
                gmsh.model.occ.addBox(0, 0, low, 20, 20, high - low)
            gmsh.model.occ.synchronize()
            g4cad.write_part(gmsh, path)
        finally:
            gmsh.finalize()
        bodies, shared = g4cad.describe_all(path)
        order = sorted(range(len(bodies)),
                       key=lambda i: bodies[i][1]["solid"]["centre"][2])
        names = {index: name for index, name in zip(order, "ABC")}
        cls.volumes = []
        for index, (_name, record, faces) in enumerate(bodies):
            for name, label, height in (("A", "under", 0.0), ("C", "top", 0.020)):
                if names[index] == name:
                    record["faces"] = {label: [
                        sig for _t, sig in faces
                        if abs(sig["centre"][2] - height) < 1e-12]}
            cls.volumes.append({"name": names[index], "shape": "cad",
                                "unit": "m", "params": record})
        cls.interfaces = [
            {"name": g4cad.interface_name(*(names[i] for i in entry["between"])),
             "between": sorted(names[i] for i in entry["between"]),
             "faces": entry["faces"], "conformal": True} for entry in shared]
        cls.options = {"backend": "g4fem", "mesh_size": 0.002, "axis": "z",
                       "cells": 4, "where": ["A", "B", "C"],
                       "conductivity": {"A": 10.0, "B": 10.0, "C": 10.0},
                       "boundary": {"A": {"under": 300.0}, "C": {"top": 400.0}}}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def test_all_three_are_one_system_and_the_middle_one_has_two_shared_faces(self):
        self.assertEqual(sorted(i["name"] for i in self.interfaces),
                         ["A|B", "B|C"])
        answer, spans = solved(self, self.volumes, self.interfaces,
                               self.options, {"A": 0.0, "B": 0.0, "C": 0.0},
                               ("A", "B", "C"))
        for body, (low, high) in (("A", (300.0, 325.0)), ("B", (325.0, 375.0)),
                                  ("C", (375.0, 400.0))):
            self.assertAlmostEqual(spans[body][0], low, delta=1e-8)
            self.assertAlmostEqual(spans[body][1], high, delta=1e-8)
            self.assertLess(abs(answer["values"]["energy_balance"][body]), 1e-9)
        middle = [line for line in answer["log"] if line.startswith("B: ")][0]
        self.assertIn("across A|B 20 W by B's own elements", middle)
        self.assertIn("B|C -20 W by B's own elements", middle)

    def test_nothing_put_in_is_not_a_balance_of_one(self):
        # L2b: "0 W put in and -1.56e-13 W out ... a balance of 1".
        answer, _spans = solved(self, self.volumes, self.interfaces,
                                self.options, {"A": 0.0, "B": 0.0, "C": 0.0},
                                ("A", "B", "C"))
        whole = [line for line in answer["log"] if "solved as one system" in line]
        self.assertEqual(len(whole), 1, answer["log"])
        balance = float(whole[0].split("a balance of ")[1].split(" ")[0])
        self.assertLess(abs(balance), 1e-9, whole[0])

    def test_two_of_the_three_solve_and_say_the_third_was_left_out(self):
        # L2a: B|C was taken for a face inside A + B, and `crossing` asked of
        # an outer face: "FemError: that face is on the outside of the mesh".
        options = dict(self.options, where=["A", "B"],
                       conductivity={"A": 10.0, "B": 10.0},
                       boundary={"A": {"under": 300.0}})
        answer, spans = solved(self, self.volumes, self.interfaces, options,
                               {"A": 0.0, "B": 5.0}, ("A", "B"))
        self.assertAlmostEqual(spans["A"][0], 300.0, delta=1e-9)
        self.assertGreater(spans["B"][1], spans["A"][1])
        said = [line for line in answer["log"] if "insulated" in line]
        self.assertEqual(len(said), 1, answer["log"])
        self.assertIn("B|C", said[0])
        self.assertIn("C is not solved with it", said[0])
        # and that face can be held, which is what the note advises
        options["boundary"] = {"A": {"under": 300.0}, "B": {"B|C": 375.0}}
        answer, spans = solved(self, self.volumes, self.interfaces, options,
                               {"A": 0.0, "B": 0.0}, ("A", "B"))
        self.assertAlmostEqual(spans["B"][1], 375.0, delta=1e-9)
        self.assertAlmostEqual(spans["A"][1], 325.0, delta=1e-6)
        self.assertFalse([line for line in answer["log"] if "insulated" in line])
        # A|B is still inside, and still nothing is held there
        options["boundary"] = {"A": {"under": 300.0, "A|B": 320.0}}
        with self.assertRaises(ValueError) as refused:
            solved(self, self.volumes, self.interfaces, options,
                   {"A": 0.0, "B": 0.0}, ("A", "B"))
        self.assertIn("inside the solve", str(refused.exception))


if __name__ == "__main__":
    loaded = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=1).run(loaded)
    if outcome.wasSuccessful():
        print("\nTHE FACE TWO BODIES SHARE IS ONE FACE")
    sys.exit(0 if outcome.wasSuccessful() else 1)
