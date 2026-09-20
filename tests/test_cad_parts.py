"""A part from a CAD file, and names on its faces that outlive a mesh.

Roadmap stage 6. A box has an `x+` and a tube has a `side` because their shape
says so. A bracket has nine faces nobody can name from a shape, in a file the
app did not write, numbered by the mesher in whatever order it met them. What
is pinned here is the contract `g4cad` keeps about such a part:

  the file     a study finds its part beside itself or where it was, tells a
               changed file from the one it described by its digest, and says
               where it looked for one that is gone
  the unit     a part arrives in metres whatever its file declares - the same
               cylinder from a file in millimetres and one in metres - and
               whatever an earlier import in this process left set
  the names    a name is kept by what its faces are, found again among the
               faces of its own solid: an edit elsewhere renumbers every tag
               and moves no name; an edit of the named face refuses the name,
               saying what it was and what is nearest; nothing is ever bound to
               the nearest face
  the mesh     the names reach the mesh as its faces, the same at any size,
               on the surfaces they were given to - and on to both of
               meshfem's backends by the path a box already takes

Nothing here runs a solver; `tests/check_cad_part.py` does. Skipped where gmsh
is not installed: OpenCASCADE reads the parts, and gmsh brings it.
"""

import json
import math
import os
import shutil
import sys
import tempfile
import unittest

import g4cad
import g4catalog
import g4compile
import g4regions
import g4study
import g4volmesh

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARTS = os.path.join(ROOT, "examples", "engines")
BRACKET = os.path.join(PARTS, "bracket.step")
TUBE_MM = os.path.join(PARTS, "tube_part.step")
TUBE_M = os.path.join(PARTS, "tube_part_m.step")
BRACKET_STUDY = os.path.join(PARTS, "bracket_study.json")


def has_gmsh():
    try:
        import gmsh                                       # noqa: F401
    except ImportError:
        return False
    return True


def written_bracket(path, extra_hole=False, thicker_boss=False):
    """The maker's bracket again, with an edit: in millimetre numbers."""
    import gmsh
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
        gmsh.model.add("variant")
        occ = gmsh.model.occ
        plate = occ.addBox(0, 0, 0, 60, 40, 10)
        tools = [(3, occ.addCylinder(15, 20, 0, 0, 0, 10, 6))]
        if extra_hole:
            # Cut first, so every tag after it moves.
            tools.insert(0, (3, occ.addCylinder(30, 8, 0, 0, 0, 10, 3)))
        boss = occ.addCylinder(45, 20, 10, 0, 0, 12, 9 if thicker_boss else 8)
        cut, _ = occ.cut([(3, plate)], tools)
        occ.fuse(cut, [(3, boss)])
        occ.synchronize()
        gmsh.write(path)
    finally:
        gmsh.finalize()
    return path


def face_at(faces, z=None, kind=None, area=None):
    """The one face of a described part with its centre at height z (m)."""
    found = [sig for _tag, sig in faces
             if (z is None or abs(sig["centre"][2] - z) < 1e-9)
             and (kind is None or sig["type"] == kind)
             and (area is None or abs(sig["area"] - area) < 1e-9)]
    if len(found) != 1:
        raise AssertionError(f"{len(found)} faces fit, not one")
    return found[0]


class TheFile(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="g4cad_")
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def part(self, *where, text="one"):
        folder = os.path.join(self.folder, *where)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "part.step")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def model(self, file):
        return {"geometry": {"volumes": [
            {"name": "Bracket", "shape": "cad", "params": {"file": file}},
            {"name": "Wall", "shape": "box", "params": {"half_x": 1.0}}]}}

    def test_a_part_beside_its_study_is_written_relative(self):
        path = self.part("study", "parts")
        self.assertEqual(
            g4cad.written_path(path, os.path.join(self.folder, "study")),
            "parts/part.step")

    def test_a_part_somewhere_else_is_written_where_it_is(self):
        path = self.part("cad")
        written = g4cad.written_path(path, os.path.join(self.folder, "study"))
        self.assertTrue(os.path.isabs(written))
        self.assertNotIn("\\", written)
        self.assertEqual(os.path.normpath(written), os.path.normpath(path))

    def test_a_relative_path_means_beside_the_file_that_holds_it(self):
        path = self.part("study")
        model = g4cad.resolved(self.model("part.step"),
                               os.path.join(self.folder, "study"))
        params = model["geometry"]["volumes"][0]["params"]
        self.assertTrue(os.path.isabs(params["file"]))
        self.assertEqual(os.path.normpath(g4cad.locate(params, "Bracket")),
                         os.path.normpath(path))

    def test_two_studies_with_a_part_of_one_name_keep_their_own(self):
        first, second = self.part("a", text="one"), self.part("b", text="two")
        for path in (first, second):
            model = g4cad.resolved(self.model("part.step"),
                                   os.path.dirname(path))
            params = model["geometry"]["volumes"][0]["params"]
            self.assertEqual(os.path.normpath(g4cad.locate(params)),
                             os.path.normpath(path))

    def test_writing_gives_the_relative_path_back_and_leaves_the_model(self):
        path = self.part("study")
        folder = os.path.join(self.folder, "study")
        model = g4cad.resolved(self.model("part.step"), folder)
        held = model["geometry"]["volumes"][0]["params"]["file"]
        out = g4cad.written(model, folder)
        self.assertEqual(out["geometry"]["volumes"][0]["params"]["file"],
                         "part.step")
        self.assertEqual(model["geometry"]["volumes"][0]["params"]["file"], held)
        self.assertIs(out["geometry"]["volumes"][1],
                      model["geometry"]["volumes"][1])
        # saved somewhere the part is not below: where it is
        elsewhere = g4cad.written(model, os.path.join(self.folder, "other"))
        self.assertEqual(
            os.path.normpath(
                elsewhere["geometry"]["volumes"][0]["params"]["file"]),
            os.path.normpath(path))

    def test_a_model_with_no_part_is_written_as_it_is(self):
        model = {"geometry": {"volumes": [{"name": "W", "shape": "box",
                                           "params": {}}]}}
        self.assertIs(g4cad.written(model, self.folder), model)

    def test_a_part_that_is_gone_is_named_with_where_it_was_sought(self):
        model = g4cad.resolved(self.model("gone.step"), self.folder)
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.locate(model["geometry"]["volumes"][0]["params"], "Bracket")
        said = str(caught.exception)
        self.assertIn("Bracket", said)
        self.assertIn(os.path.join(self.folder, "gone.step"), said)

    def test_a_changed_file_is_a_changed_part(self):
        path = self.part("study", text="one")
        params = {"file": path, "digest": g4cad.digest(path)}
        self.assertFalse(g4cad.changed(params))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("one, edited")
        self.assertTrue(g4cad.changed(params))

    def test_the_declared_unit_is_read_for_the_person(self):
        self.assertEqual(g4cad.declared_unit(TUBE_MM), "millimetre")
        self.assertEqual(g4cad.declared_unit(TUBE_M), "metre")
        self.assertEqual(g4cad.declared_unit(self.part("x")), "")


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class TheUnit(unittest.TestCase):
    """A part a thousand times too large must not be able to run silently."""

    # What the maker wrote: bore 10 mm, skin 20 mm across, 40 mm long.
    BOX = [-0.01, -0.01, -0.02, 0.01, 0.01, 0.02]
    VOLUME = math.pi * (0.01 ** 2 - 0.005 ** 2) * 0.04

    def assert_the_tube(self, record):
        # OpenCASCADE pads a bounding box by 1e-7 m; a wrong unit is a factor.
        for got, wanted in zip(record["box_m"], self.BOX):
            self.assertAlmostEqual(got, wanted, delta=2e-7)
        self.assertAlmostEqual(record["volume_m3"], self.VOLUME,
                               delta=1e-9 * self.VOLUME)

    def test_a_file_in_millimetres_arrives_in_metres(self):
        record, _faces = g4cad.describe(TUBE_MM)
        self.assertEqual(record["declared_unit"], "millimetre")
        self.assert_the_tube(record)

    def test_a_file_in_metres_arrives_the_same_size(self):
        record, _faces = g4cad.describe(TUBE_M)
        self.assertEqual(record["declared_unit"], "metre")
        self.assert_the_tube(record)

    def test_an_earlier_import_s_unit_does_not_leak_into_this_one(self):
        """OpenCASCADE keeps the last target unit for the life of the process."""
        import gmsh
        gmsh.initialize()
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
            gmsh.model.add("before")
            gmsh.model.occ.importShapes(TUBE_MM)
            gmsh.model.occ.synchronize()
            raw = gmsh.model.getBoundingBox(3, 1)
        finally:
            gmsh.finalize()
        self.assertAlmostEqual(raw[5], 20.0, delta=1e-4)   # millimetre numbers
        record, _faces = g4cad.describe(TUBE_MM)
        self.assert_the_tube(record)

    def test_a_unit_stated_for_a_step_is_refused_not_ignored(self):
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.describe(TUBE_MM, unit="cm")
        self.assertIn("declares its own length unit", str(caught.exception))

    def test_a_brep_has_no_unit_and_takes_the_one_stated(self):
        folder = tempfile.mkdtemp(prefix="g4cad_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        path = written_bracket(os.path.join(folder, "bracket.brep"))
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.describe(path)
        self.assertIn("carries no length unit", str(caught.exception))
        record, _faces = g4cad.describe(path, unit="mm")
        self.assertEqual(record["unit"], "mm")
        for got, wanted in zip(record["box_m"], [0, 0, 0, 0.06, 0.04, 0.022]):
            self.assertAlmostEqual(got, wanted, delta=2e-7)
        # Scaled by OpenCASCADE's STEP translator, not by transforming the
        # shape: `dilate` was measured to turn every plane and cylinder into a
        # B-spline and to move this volume by 1.6e-4.
        step, _faces = g4cad.describe(BRACKET)
        self.assertAlmostEqual(record["volume_m3"], step["volume_m3"],
                               delta=1e-12 * step["volume_m3"])
        self.assertEqual(sorted({sig["type"] for _t, sig in _faces}),
                         ["Cylinder", "Plane"])
        _record, faces = g4cad.describe(path, unit="mm")
        self.assertEqual(sorted({sig["type"] for _t, sig in faces}),
                         ["Cylinder", "Plane"])


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class TheNames(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp(prefix="g4cad_")
        cls.record, cls.faces = g4cad.describe(BRACKET)
        cls.top = face_at(cls.faces, z=0.022)               # the boss's top
        cls.base = face_at(cls.faces, z=0.0)                # under the plate
        cls.bore = face_at(cls.faces, kind="Cylinder",
                           area=2 * math.pi * 0.006 * 0.010)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def found(self, path, stated, unit=None):
        """{name: [signatures]} as `named_faces` finds them in the part at path."""
        import gmsh
        params = {"file": path, "digest": g4cad.digest(path)}
        if unit:
            params["unit"] = unit
        gmsh.initialize()
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.model.add("named")
            solid = g4cad.bring_in(gmsh, params, "Bracket")[0]
            named = g4cad.named_faces(gmsh, solid, stated, "Bracket")
            return {name: [(tag, g4cad.signature(gmsh, tag)) for tag in tags]
                    for name, tags in named.items()}
        finally:
            gmsh.finalize()

    def test_the_part_has_the_faces_it_was_made_with(self):
        self.assertEqual(len(self.faces), 9)
        self.assertEqual(sorted(sig["type"] for _t, sig in self.faces),
                         ["Cylinder"] * 2 + ["Plane"] * 7)
        self.assertAlmostEqual(self.top["area"], math.pi * 0.008 ** 2,
                               delta=1e-12)

    def test_a_name_is_found_again_on_its_own_face(self):
        found = self.found(BRACKET, {"hot": [self.top], "cold": [self.base]})
        self.assertEqual(sorted(found), ["cold", "hot"])
        (_tag, hot), = found["hot"]
        self.assertAlmostEqual(hot["centre"][2], 0.022, delta=1e-12)
        (_tag, cold), = found["cold"]
        self.assertAlmostEqual(cold["centre"][2], 0.0, delta=1e-12)

    def test_a_name_may_cover_several_faces(self):
        found = self.found(BRACKET, {"wet": [self.top, self.bore]})
        self.assertEqual(len(found["wet"]), 2)

    def test_an_edit_elsewhere_renumbers_the_tags_and_moves_no_name(self):
        edited = written_bracket(os.path.join(self.folder, "hole.step"),
                                 extra_hole=True)
        before = self.found(BRACKET, {"hot": [self.top], "bore": [self.bore]})
        after = self.found(edited, {"hot": [self.top], "bore": [self.bore]})
        for name in ("hot", "bore"):
            (old_tag, old), = before[name]
            (new_tag, new), = after[name]
            self.assertNotEqual(old_tag, new_tag,
                                "the edit was meant to move this tag")
            self.assertLess(g4cad.apart(old, new, 0.075), 1e-12)

    def test_an_edit_of_the_named_face_refuses_the_name(self):
        edited = written_bracket(os.path.join(self.folder, "boss.step"),
                                 thicker_boss=True)
        with self.assertRaises(g4cad.CadError) as caught:
            self.found(edited, {"hot": [self.top]})
        said = str(caught.exception)
        self.assertIn("'hot'", said)
        self.assertIn("not in the part as it is now", said)
        self.assertIn("The nearest is a plane", said)
        # and a name the edit did not touch is still found in the same part
        self.assertEqual(list(self.found(edited, {"cold": [self.base]})),
                         ["cold"])

    def test_a_hole_through_a_named_face_makes_it_another_face(self):
        """The safe side, and its cost: the plate's underside gains a hole."""
        edited = written_bracket(os.path.join(self.folder, "hole2.step"),
                                 extra_hole=True)
        with self.assertRaises(g4cad.CadError) as caught:
            self.found(edited, {"cold": [self.base]})
        self.assertIn("'cold'", str(caught.exception))

    def test_nothing_is_bound_to_the_nearest_face(self):
        nudged = dict(self.top, centre=[self.top["centre"][0] + 1e-6,
                                        self.top["centre"][1],
                                        self.top["centre"][2]])
        with self.assertRaises(g4cad.CadError):
            self.found(BRACKET, {"hot": [nudged]})

    def test_one_face_answers_to_one_name(self):
        with self.assertRaises(g4cad.CadError) as caught:
            self.found(BRACKET, {"hot": [self.top], "lid": [self.top]})
        self.assertIn("answers to one name", str(caught.exception))

    def test_a_name_that_covers_nothing_or_nonsense_is_refused(self):
        for stated, word in (({"hot": []}, "covers no face"),
                             ({"hot": [{"type": "Plane"}]}, "is recorded as"),
                             ({"hot": [dict(self.top, area=-1.0)]},
                              "is recorded as")):
            with self.assertRaises(g4cad.CadError) as caught:
                self.found(BRACKET, stated)
            self.assertIn(word, str(caught.exception))

    def test_the_same_names_are_found_through_a_brep(self):
        path = written_bracket(os.path.join(self.folder, "bracket.brep"))
        found = self.found(path, {"hot": [self.top]}, unit="mm")
        (_tag, hot), = found["hot"]
        self.assertLess(g4cad.apart(hot, self.top, 0.075), 1e-12)

    def test_a_part_s_face_may_not_take_a_primitive_s_name(self):
        """`faces_meet` answers from names alone, so the two sets stay apart."""
        self.assertEqual(set(g4cad.RESERVED),
                         set(g4volmesh.BOX_FACES) | set(g4volmesh.CURVED_FACES))
        for name in ("x-", "side", ""):
            with self.assertRaises(g4cad.CadError):
                self.found(BRACKET, {name: [self.top]})
        for name in g4cad.RESERVED:
            self.assertIsNotNone(g4volmesh.faces_meet(name, "z+"))
        self.assertIsNone(g4volmesh.faces_meet("hot", "z+"))

    def test_a_record_survives_json(self):
        stated = json.loads(json.dumps({"hot": [self.top]}))
        self.assertEqual(list(self.found(BRACKET, stated)), ["hot"])


def bracket_volume(faces, path=BRACKET):
    """A `cad` volume for the bracket, with these names on its faces."""
    record, found = g4cad.describe(path)
    record["faces"] = {name: [face_at(found, **where) for where in places]
                       for name, places in faces.items()}
    return {"name": "Bracket", "shape": "cad", "unit": "m", "params": record}


BOSS_SIDE = dict(kind="Cylinder", area=2 * math.pi * 0.008 * 0.012)


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class TheMesh(unittest.TestCase):
    """From its named faces on, a part takes the path a box takes."""

    @classmethod
    def setUpClass(cls):
        cls.volume = bracket_volume({"hot": [dict(z=0.022)],
                                     "cold": [dict(z=0.0)]})
        cls.coarse = g4volmesh.Body.from_volume(cls.volume).mesh(size=0.004)
        cls.fine = g4volmesh.Body.from_volume(cls.volume).mesh(size=0.002)

    def test_the_faces_are_known_before_anything_is_opened(self):
        self.assertEqual(g4volmesh.face_names(self.volume), ("cold", "hot"))
        self.assertEqual(g4volmesh.face_names(
            {"name": "B", "shape": "cad", "params": {}}), ())

    def test_the_mesh_has_the_names_and_no_others_at_any_size(self):
        for body in (self.coarse, self.fine):
            self.assertEqual(sorted(body.faces()), ["cold", "hot"])
        self.assertGreater(len(self.fine.nodes), 2 * len(self.coarse.nodes))

    def test_every_node_of_a_name_is_on_the_face_it_was_given_to(self):
        for body in (self.coarse, self.fine):
            for face, height in (("hot", 0.022), ("cold", 0.0)):
                for node in body.face_nodes[face]:
                    self.assertAlmostEqual(body.nodes[node][2], height,
                                           delta=1e-12)
            # and all of it: the boss's top is a disc 8 mm in radius
            reach = max(math.hypot(body.nodes[n][0] - 0.045,
                                   body.nodes[n][1] - 0.020)
                        for n in body.face_nodes["hot"])
            self.assertAlmostEqual(reach, 0.008, delta=1e-9)

    def test_a_face_s_area_is_opencascade_s_and_its_triangles_come_to_it(self):
        from g4meshfield import _triangle_area
        for body in (self.coarse, self.fine):
            self.assertAlmostEqual(body.face_area["hot"], math.pi * 0.008 ** 2,
                                   delta=1e-12)
        gaps = []
        for body in (self.coarse, self.fine):
            covered = math.fsum(
                _triangle_area(*(body.nodes[n] for n in facet))
                for facet in body.face_facets["hot"])
            gaps.append(body.face_area["hot"] - covered)
        # Inscribed in a circle: short of it, and closer on the finer mesh.
        self.assertGreater(gaps[0], gaps[1])
        self.assertGreater(gaps[1], 0.0)

    def test_the_volume_is_the_part_s_and_the_mesh_is_usable(self):
        self.assertAlmostEqual(self.fine.volume_m3,
                               self.volume["params"]["volume_m3"],
                               delta=1e-15)
        mesh = self.fine.to_mesh().usable("the bracket")
        self.assertEqual(sorted(mesh.faces), ["cold", "hot"])
        self.assertLess(mesh.total_measure(), self.fine.volume_m3)
        self.assertGreater(mesh.total_measure(), 0.99 * self.fine.volume_m3)

    def test_a_name_on_several_faces_holds_all_of_them(self):
        volume = bracket_volume({"boss": [dict(z=0.022), BOSS_SIDE]})
        body = g4volmesh.Body.from_volume(volume).mesh(size=0.004)
        heights = {round(body.nodes[n][2], 9) for n in body.face_nodes["boss"]}
        self.assertIn(0.022, heights)
        self.assertIn(0.010, heights)              # the side runs down to the plate
        self.assertAlmostEqual(
            body.face_area["boss"],
            math.pi * 0.008 ** 2 + 2 * math.pi * 0.008 * 0.012, delta=1e-12)
        members = set(body.face_nodes["boss"])
        for facet in body.face_facets["boss"]:
            self.assertTrue(set(facet) <= members)

    def test_two_names_that_meet_keep_the_edge_contract(self):
        """A part's faces arrive on the path stage 5's second review settled."""
        volume = bracket_volume({"top": [dict(z=0.022)], "rim": [BOSS_SIDE]})
        body = g4volmesh.Body.from_volume(volume).mesh(size=0.004)
        self.assertIsNone(g4volmesh.faces_meet("top", "rim"))
        shared = set(body.face_nodes["top"]) & set(body.face_nodes["rim"])
        self.assertTrue(shared)
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.resolve_held(body.face_nodes,
                                   {"top": 400.0, "rim": 300.0}, label="Bracket")
        self.assertIn("rim and top faces meet", str(caught.exception))
        held = g4volmesh.resolve_held(body.face_nodes,
                                      {"top": 400.0, "rim": 300.0},
                                      precedence=("rim",), label="Bracket")
        self.assertTrue(all(held[node] == 300.0 for node in shared))
        deck = body.heat_deck(22.0, {"top": 400.0, "rim": 300.0},
                              precedence=("rim",))
        self.assertIn("*BOUNDARY", deck)

    def test_a_face_nobody_named_cannot_be_held(self):
        with self.assertRaises(g4volmesh.MeshError) as caught:
            self.coarse.heat_deck(22.0, {"bore": 300.0})
        self.assertIn("no face called 'bore'", str(caught.exception))
        self.assertIn("cold, hot", str(caught.exception))

    def test_a_refused_name_stops_the_mesh_and_says_which(self):
        folder = tempfile.mkdtemp(prefix="g4cad_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        edited = written_bracket(os.path.join(folder, "boss.step"),
                                 thicker_boss=True)
        volume = json.loads(json.dumps(self.volume))
        volume["params"]["file"] = edited
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.Body.from_volume(volume).mesh(size=0.004)
        self.assertIn("'hot'", str(caught.exception))

    def test_a_changed_part_whose_names_still_fit_is_meshed_and_said(self):
        folder = tempfile.mkdtemp(prefix="g4cad_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        edited = written_bracket(os.path.join(folder, "hole.step"),
                                 extra_hole=True)
        volume = bracket_volume({"hot": [dict(z=0.022)]})
        volume["params"]["file"] = edited           # the digest is the old one
        body = g4volmesh.Body.from_volume(volume).mesh(size=0.004)
        self.assertEqual(sorted(body.faces()), ["hot"])
        self.assertEqual(len(body.notes), 1)
        self.assertIn("the digest differs", body.notes[0])
        self.assertEqual(self.coarse.notes, [])

    def test_a_file_with_no_solid_or_several_is_refused(self):
        import gmsh
        folder = tempfile.mkdtemp(prefix="g4cad_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        path = os.path.join(folder, "two.step")
        gmsh.initialize()
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
            gmsh.model.add("two")
            gmsh.model.occ.addBox(0, 0, 0, 10, 10, 10)
            gmsh.model.occ.addBox(20, 0, 0, 10, 10, 10)
            gmsh.model.occ.synchronize()
            gmsh.write(path)
        finally:
            gmsh.finalize()
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.describe(path)
        self.assertIn("2 solids", str(caught.exception))
        volume = {"name": "Pair", "shape": "cad",
                  "params": {"file": path, "digest": g4cad.digest(path),
                             "faces": {}}}
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.Body.from_volume(volume).mesh(size=0.004)
        self.assertIn("2 solids", str(caught.exception))


class ThePartInAModel(unittest.TestCase):
    """How much of a part there is, known with no mesher: its record says."""

    VOLUME = {"name": "Bracket", "shape": "cad", "unit": "m", "mother": "World",
              "params": {"file": "nowhere.step", "digest": "0" * 64,
                         "volume_m3": 2.5e-5, "area_m2": 8e-3, "faces": {}}}

    def test_volume_and_area_are_the_record_s(self):
        self.assertEqual(g4regions.shape_volume(self.VOLUME), 2.5e-5)
        self.assertEqual(g4regions.outer_area(self.VOLUME), 8e-3)
        self.assertEqual(g4regions.inner_area(self.VOLUME), 0.0)

    def test_a_record_without_them_says_so(self):
        bare = dict(self.VOLUME, params={"file": "nowhere.step"})
        with self.assertRaises(g4regions.SystemError) as caught:
            g4regions.shape_volume(bare)
        self.assertIn("import it again", str(caught.exception))

    def test_a_part_beside_a_box_touches_nothing_by_guesswork(self):
        box = {"name": "Wall", "shape": "box", "unit": "m", "mother": "World",
               "params": {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0}}
        self.assertEqual(g4regions.find_interfaces([self.VOLUME, box]), [])


class TheStudyAndItsPart(unittest.TestCase):
    """A study depends on a file outside itself (roadmap stage 6, Gate's C4)."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="g4cad_")
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def moved(self, with_part=True, name="bracket_study.json"):
        """The shipped study copied somewhere else, with its part or without."""
        target = os.path.join(self.folder, "elsewhere")
        os.makedirs(target, exist_ok=True)
        shutil.copy(BRACKET_STUDY, os.path.join(target, name))
        if with_part:
            shutil.copy(BRACKET, os.path.join(target, "bracket.step"))
        return os.path.join(target, name)

    @staticmethod
    def part_of(study):
        return study.model["geometry"]["volumes"][0]["params"]

    def text_of(self, path):
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)["model"]["geometry"]["volumes"][0]["params"]

    def test_the_shipped_parts_are_the_parts_the_studies_describe(self):
        """Byte for byte: `.gitattributes` keeps a checkout from rewriting a
        part's line endings, which would make it a changed part."""
        for study, part in ((BRACKET_STUDY, BRACKET),
                            (os.path.join(PARTS, "tube_part_study.json"),
                             TUBE_MM)):
            self.assertEqual(self.text_of(study)["digest"], g4cad.digest(part))
            self.assertFalse(g4cad.changed(
                self.part_of(g4study.Study.load(study))))

    def test_the_shipped_file_says_its_part_is_beside_it(self):
        self.assertEqual(self.text_of(BRACKET_STUDY)["file"], "bracket.step")

    def test_in_memory_the_path_is_the_file_it_means(self):
        study = g4study.Study.load(BRACKET_STUDY)
        self.assertEqual(os.path.normpath(self.part_of(study)["file"]),
                         os.path.normpath(BRACKET))

    def test_saved_beside_its_part_it_is_the_file_it_was(self):
        study = g4study.Study.load(BRACKET_STUDY)
        again = os.path.join(PARTS, "_bracket_study_again.json")
        self.addCleanup(lambda: os.path.exists(again) and os.remove(again))
        study.save(again, study.spec())
        with open(BRACKET_STUDY, "rb") as a, open(again, "rb") as b:
            self.assertEqual(a.read(), b.read())
        # and saving did not turn the session's own path relative
        self.assertTrue(os.path.isabs(self.part_of(study)["file"]))

    def test_saved_somewhere_else_it_still_means_the_same_file(self):
        study = g4study.Study.load(BRACKET_STUDY)
        away = os.path.join(self.folder, "away.json")
        study.save(away, study.spec())
        self.assertEqual(os.path.normpath(self.text_of(away)["file"]),
                         os.path.normpath(BRACKET))
        back = g4study.Study.load(away)
        self.assertEqual(os.path.normpath(self.part_of(back)["file"]),
                         os.path.normpath(BRACKET))

    def test_moved_with_its_part_it_uses_the_part_that_moved_with_it(self):
        path = self.moved(with_part=True)
        study = g4study.Study.load(path)
        self.assertEqual(
            os.path.normpath(self.part_of(study)["file"]),
            os.path.normpath(os.path.join(os.path.dirname(path),
                                          "bracket.step")))
        plan = g4compile.compile_study(study, study.spec())
        self.assertTrue(plan.wired(), plan.problems)
        self.assertFalse([line for line in plan.unavailable
                          if "part file" in line])
        again = os.path.join(os.path.dirname(path), "again.json")
        study.save(again, study.spec())
        self.assertEqual(self.text_of(again)["file"], "bracket.step")

    def test_moved_without_its_part_it_opens_and_the_compile_names_it(self):
        path = self.moved(with_part=False)
        study = g4study.Study.load(path)                  # it still opens
        spec = study.spec()
        self.assertAlmostEqual(spec.regions["Bracket"].volume_m3(),
                               2.528176980266e-05, delta=1e-15)
        study.resolve(g4catalog.SystemView(spec))         # and still resolves
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)      # the wiring is fine
        self.assertFalse(plan.ready())
        missing = [line for line in plan.unavailable if "part file" in line]
        self.assertEqual(len(missing), 1, plan.unavailable)
        self.assertIn(os.path.join(os.path.dirname(path), "bracket.step"),
                      missing[0])

    def test_a_machine_lacking_the_solver_and_the_part_is_told_both(self):
        """Not the part only once the solver is mended - which is what a clean
        export of this repository, with no solver interpreter, first showed."""
        path = self.moved(with_part=False)
        study = g4study.Study.load(path)
        study.engine_uses[0].params["python"] = os.path.join(
            self.folder, "no_such_python.exe")
        plan = g4compile.compile_study(study, study.spec())
        self.assertTrue(plan.wired(), plan.problems)
        self.assertEqual(len(plan.unavailable), 1, plan.unavailable)
        self.assertIn("no_such_python.exe", plan.unavailable[0])
        self.assertIn("part file", plan.unavailable[0])

    @unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
    def test_a_part_changed_under_it_keeps_the_names_that_fit_and_says_so(self):
        path = self.moved(with_part=False)
        written_bracket(os.path.join(os.path.dirname(path), "bracket.step"),
                        extra_hole=True)
        study = g4study.Study.load(path)
        volume = study.spec().config["volumes"][0]
        self.assertTrue(g4cad.changed(volume["params"]))
        # `cold`, the underside, has a new hole through it: another face now.
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.Body.from_volume(volume).mesh(size=0.004)
        self.assertIn("'cold'", str(caught.exception))
        # `hot`, which the edit did not touch, is kept, and the change is said.
        del volume["params"]["faces"]["cold"]
        body = g4volmesh.Body.from_volume(volume).mesh(size=0.004)
        self.assertEqual(sorted(body.faces()), ["hot"])
        self.assertIn("the digest differs", body.notes[0])

    def test_a_model_file_keeps_its_part_the_same_way(self):
        study = g4study.Study.load(BRACKET_STUDY)
        target = os.path.join(self.folder, "model")
        os.makedirs(target)
        shutil.copy(BRACKET, os.path.join(target, "bracket.step"))
        spec = study.spec()
        spec.config["volumes"][0]["params"]["file"] = os.path.join(
            target, "bracket.step")
        path = spec.save(os.path.join(target, "model.json"))
        with open(path, encoding="utf-8") as handle:
            said = json.load(handle)["geometry"]["volumes"][0]["params"]["file"]
        self.assertEqual(said, "bracket.step")
        back = g4regions.SystemSpec.load(path)
        self.assertEqual(
            os.path.normpath(back.config["volumes"][0]["params"]["file"]),
            os.path.normpath(os.path.join(target, "bracket.step")))


def tk_root():
    try:
        import tkinter
        root = tkinter.Tk()
    except Exception:                       # no display to open a window on
        return None
    root.withdraw()
    return root


class TheAppSide(unittest.TestCase):
    """What the app shows of a part, through the handlers a person reaches."""

    def test_the_geometry_table_says_what_the_part_is(self):
        import g4spatialpage
        volume = g4study.Study.load(BRACKET_STUDY).spec().config["volumes"][0]
        said = g4spatialpage.SpatialWorkspace._size_text(volume)
        self.assertEqual(said, "60 x 40 x 22 mm, 2 named faces")

    def test_the_engine_s_page_offers_the_part_s_own_names(self):
        """The held-face boxes come from the body, so a part's are its names -
        and what is typed there reaches the study and compiles."""
        import g4interview
        root = tk_root()
        if root is None:
            self.skipTest("no display")
        self.addCleanup(root.destroy)
        study = g4study.Study.load(BRACKET_STUDY)
        spec, use = study.spec(), study.engine_uses[0]
        dialog = g4interview.UsageDialog(root, use, spec)
        dialog.withdraw()
        self.assertEqual(sorted(dialog.boundary_vars),
                         [("Bracket", "cold"), ("Bracket", "hot")])
        self.assertEqual(float(dialog.boundary_vars[("Bracket", "hot")].get()),
                         310.0)
        dialog.boundary_vars[("Bracket", "hot")].set("325")
        dialog._save()
        self.assertEqual(dialog.params["boundary"],
                         {"Bracket": {"cold": 300.0, "hot": 325.0}})
        use.params = dialog.params
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)


if __name__ == "__main__":
    loaded = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=1).run(loaded)
    if outcome.wasSuccessful():
        print("\nA NAME OUTLIVES THE MESH")
    sys.exit(0 if outcome.wasSuccessful() else 1)
