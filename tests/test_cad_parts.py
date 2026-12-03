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

HERE = os.path.dirname(os.path.abspath(__file__))
for folder in (os.path.dirname(HERE), HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import g4cad                                              # noqa: E402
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
        g4cad.write_part(gmsh, path)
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

    def test_a_part_in_the_project_beside_the_studies_is_written_relative(self):
        """First review, F6: `parts/` beside `studies/` is the usual shape of
        a project, and it has to stay movable after its first save."""
        path = self.part("home", "parts")
        self.assertEqual(
            g4cad.written_path(path, os.path.join(self.folder, "home",
                                                  "studies")),
            "../parts/part.step")

    def test_a_part_somewhere_else_is_written_where_it_is(self):
        path = self.part("cad")
        study = os.path.join(self.folder, "a", "b", "c", "study")
        written = g4cad.written_path(path, study)
        self.assertTrue(os.path.isabs(written))
        self.assertNotIn("\\", written)
        self.assertEqual(os.path.normpath(written), os.path.normpath(path))

    def test_a_path_nothing_resolved_is_refused_not_tried_against_the_cwd(self):
        """F6: from the repo root a raw document's part was refused, and from
        examples/engines it was found."""
        held = os.getcwd()
        self.addCleanup(os.chdir, held)
        os.chdir(PARTS)
        self.assertTrue(os.path.isfile("bracket.step"))
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.locate({"file": "bracket.step"}, "Bracket")
        self.assertIn("nothing has said relative to what",
                      str(caught.exception))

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
        # saved in a folder beside the part's: still one project
        beside = g4cad.written(model, os.path.join(self.folder, "other"))
        self.assertEqual(beside["geometry"]["volumes"][0]["params"]["file"],
                         "../study/part.step")
        # and far from it: where it is
        far = g4cad.written(model, os.path.join(self.folder, "a", "b", "c", "d"))
        self.assertEqual(
            os.path.normpath(far["geometry"]["volumes"][0]["params"]["file"]),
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

    def test_two_meshes_of_one_part_are_two_records_of_one_geometry(self):
        """One geometry, several solver-specific meshes, each related to it."""
        coarse, fine = self.coarse.record(), self.fine.record()
        for record in (coarse, fine):
            self.assertEqual(record["geometry"], "Bracket")
            self.assertEqual(record["part"], self.volume["params"]["digest"])
            self.assertEqual(record["volume_m3"],
                             self.volume["params"]["volume_m3"])
        self.assertNotEqual(coarse["mesh"], fine["mesh"])
        self.assertEqual(coarse["mesh"], self.coarse.to_mesh().fingerprint())
        self.assertEqual((coarse["size_m"], fine["size_m"]), (0.004, 0.002))
        # what relates each to the geometry: the volume its elements enclose,
        # and how much of each named face its triangles cover
        self.assertGreater(abs(coarse["deficit"]), abs(fine["deficit"]))
        self.assertLess(abs(fine["deficit"]), 1e-3)
        for record in (coarse, fine):
            hot = record["faces"]["hot"]
            self.assertAlmostEqual(hot["area_m2"], math.pi * 0.008 ** 2,
                                   delta=1e-12)
            self.assertLess(hot["meshed_m2"], hot["area_m2"])
        self.assertLess(
            fine["faces"]["hot"]["area_m2"] - fine["faces"]["hot"]["meshed_m2"],
            coarse["faces"]["hot"]["area_m2"]
            - coarse["faces"]["hot"]["meshed_m2"])

    def test_a_mesh_s_quality_is_reported_whole_and_is_gmsh_s(self):
        quality = self.fine.quality_report
        self.assertEqual(quality["measure"], "minSICN")
        self.assertTrue(quality["by"].startswith("gmsh "))
        self.assertEqual(quality["elements"], len(self.fine.elements))
        self.assertEqual(sum(quality["tenths"]), quality["elements"])
        self.assertEqual(quality["worst"], self.fine.quality)
        self.assertLessEqual(quality["worst"], quality["lowest_tenth"])
        self.assertLessEqual(quality["lowest_tenth"], quality["median"])
        self.assertEqual(quality["under_floor"], 0)
        # where the worst element is: inside the part's box, in metres
        low, high = self.volume["params"]["box_m"][:3], \
            self.volume["params"]["box_m"][3:]
        for value, a, b in zip(quality["worst_at"], low, high):
            self.assertTrue(a <= value <= b, quality["worst_at"])
        lines = self.fine.record_lines()
        self.assertEqual(sorted(lines), ["faces of Bracket",
                                         "mesh of Bracket",
                                         "mesh quality of Bracket"])
        self.assertIn("by tenths", lines["mesh quality of Bracket"])
        self.assertIn("part " + self.volume["params"]["digest"][:12],
                      lines["mesh of Bracket"])

    def test_a_mesh_that_was_sent_keeps_its_maker_s_word_on_quality(self):
        """The worker that is handed a mesh cannot ask gmsh about it."""
        mesh = self.fine.to_mesh()
        self.assertIn(f"worst element {self.fine.quality:.3f}", mesh.name)
        self.assertEqual(mesh.fingerprint(),
                         g4volmesh.Body.from_volume(self.volume)
                         .mesh(size=0.002).to_mesh().fingerprint())
        given = g4volmesh.Body.from_mesh(mesh, "Bracket")
        lines = given.record_lines()
        # It can say which mesh it is, and nothing about a geometry it was
        # never shown (second review, H6): the record proper is made where the
        # mesh is, and sent beside it.
        self.assertEqual(sorted(lines), ["mesh of Bracket"])
        self.assertIn("was not measured", lines["mesh of Bracket"])
        self.assertEqual(given.record()["mesh"], self.fine.record()["mesh"])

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

    def test_names_that_fold_to_one_word_stay_two_faces_in_the_deck(self):
        """First review, F1. `end-a` and `endMa` were one node set, and to
        CalculiX - upper case, blanks dropped - so were `Hot` and `hot`."""
        for first, second in (("end-a", "endMa"), ("in+", "inP"),
                              ("Hot", "hot"), ("hot face", "hotface"),
                              ("top, left", "a*b")):
            with self.subTest(names=(first, second)):
                volume = bracket_volume({first: [dict(z=0.022)],
                                         second: [dict(z=0.0)]})
                body = g4volmesh.Body.from_volume(volume).mesh(size=0.004)
                deck = body.heat_deck(22.0, {first: 400.0, second: 300.0},
                                      reactions=True)
                sets = body.face_sets()
                self.assertEqual(sorted(sets.values()), ["F_1", "F_2"])
                declared = [line for line in deck.splitlines()
                            if line.startswith("*NSET, NSET=F_")]
                self.assertEqual(len({line.upper().replace(" ", "")
                                      for line in declared}), 2, declared)
                self.assertIn(f"{sets[first]}, 11, 11, 400", deck)
                self.assertIn(f"{sets[second]}, 11, 11, 300", deck)
                # no line of the deck but a comment carries the person's word
                for line in deck.splitlines():
                    if not line.startswith("**"):
                        self.assertNotIn(first, line)

    def test_a_primitive_s_sets_keep_their_spelling(self):
        tube = g4volmesh.Body.from_volume(
            {"name": "Fuel", "shape": "tube", "unit": "m",
             "params": {"rmin": 0.002, "rmax": 0.004, "half_z": 0.006}})
        tube.mesh(size=0.002)
        self.assertEqual(tube.face_sets(),
                         {"inner": "F_inner", "outer": "F_outer",
                          "z+": "F_zP", "z-": "F_zM"})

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

    def test_the_same_part_in_a_file_saved_again_is_meshed_and_said(self):
        """A CAD system stamps the time into every STEP it writes: a digest
        that differs is not yet a part that differs."""
        folder = tempfile.mkdtemp(prefix="g4cad_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        again = os.path.join(folder, "bracket.step")
        with open(BRACKET, encoding="utf-8") as handle:
            text = handle.read()
        self.assertEqual(text.count("2026-09-20T00:00:00"), 1)
        with open(again, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text.replace("2026-09-20T00:00:00",
                                      "2027-01-01T12:00:00"))
        volume = bracket_volume({"hot": [dict(z=0.022)]})
        volume["params"]["file"] = again            # the digest is the old one
        self.assertTrue(g4cad.changed(volume["params"]))
        body = g4volmesh.Body.from_volume(volume).mesh(size=0.004)
        self.assertEqual(sorted(body.faces()), ["hot"])
        self.assertEqual(len(body.notes), 1)
        self.assertIn("the digest differs - but it is the same part",
                      body.notes[0])
        self.assertEqual(self.coarse.notes, [])

    def test_a_part_edited_away_from_its_record_is_not_meshed_as_it_is_now(self):
        """First review, F2: a block lengthened from 30 to 60 mm kept its one
        name, was meshed at 12 cm3, and weighed by the model at 6."""
        folder = tempfile.mkdtemp(prefix="g4cad_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        edited = written_bracket(os.path.join(folder, "hole.step"),
                                 extra_hole=True)
        volume = bracket_volume({"hot": [dict(z=0.022)]})   # a face it kept
        recorded = volume["params"]["volume_m3"]
        volume["params"]["file"] = edited
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.Body.from_volume(volume).mesh(size=0.004)
        said = str(caught.exception)
        self.assertIn("is not the part its record describes", said)
        self.assertIn(repr(recorded), said)                 # both volumes
        self.assertIn("its volume is 2.49990", said)
        self.assertIn("Its file has changed since it was described", said)
        self.assertIn("every name that still fits a face is kept", said)
        # measured again, with the name that still fits, it is a part again
        volume["params"] = g4cad.refreshed(volume["params"])
        self.assertLess(volume["params"]["volume_m3"], recorded)
        self.assertFalse(g4cad.changed(volume["params"]))
        body = g4volmesh.Body.from_volume(volume).mesh(size=0.004)
        self.assertEqual((sorted(body.faces()), body.notes), (["hot"], []))

    def test_a_record_somebody_typed_a_size_into_is_refused(self):
        """F2's second case: the file untouched, `volume_m3` typed as 1.0 -
        used as 1.0, meshed at 2.5e-05, and nothing said."""
        volume = bracket_volume({"hot": [dict(z=0.022)]})
        volume["params"]["volume_m3"] = 1.0
        self.assertFalse(g4cad.changed(volume["params"]))
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.Body.from_volume(volume).mesh(size=0.004)
        self.assertIn("the record says 1.0", str(caught.exception))
        self.assertIn("so the record was altered", str(caught.exception))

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
            g4cad.write_part(gmsh, path)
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

    def test_a_part_that_cannot_be_measured_is_refused_where_heat_holds_both(self):
        """Core finding F-7, R-213: the part and the box may touch by their boxes and OpenCASCADE cannot read the part's
        file, so find_interfaces gives the pair no area and marks it; a model whose heat.lumped holds both refuses it by
        name, the cause in the words, and one holding the box alone does not."""
        import copy
        import io
        from contextlib import redirect_stdout
        import g4gen
        import g4molecule
        box = {"name": "Wall", "shape": "box", "unit": "m", "mother": "World",
               "params": {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0}}
        marked = []
        self.assertEqual(g4regions.find_interfaces([copy.deepcopy(self.VOLUME), copy.deepcopy(box)],
                                                   unmeasured=marked), [])
        self.assertEqual([(a, b) for a, b, _why in marked], [("Bracket", "Wall")])
        said = {}
        for where in (("Bracket", "Wall"), ("Wall",)):
            config = g4gen.default_config()
            config["volumes"] = [copy.deepcopy(self.VOLUME), copy.deepcopy(box)]
            spec = g4regions.SystemSpec.from_config(config)
            for name in ("Bracket", "Wall"):
                spec.regions[name].mixture = g4molecule.Mixture([(g4molecule.lookup("UO2"), 1)], density=10.4)
                spec.regions[name].temperature = 400.0 if name == "Bracket" else 300.0
            study = g4study.Study("r213")
            study.goals = [g4study.Goal(quantity="temperature", where=[n]) for n in where]
            study.domains.append(g4study.Domain(capability="heat", method="lumped", where=list(where), params={},
                                                why="asked for"))
            study.schedule.update(t_end=10.0, dt=1.0)
            with redirect_stdout(io.StringIO()):
                plan = g4compile.compile_study(study, spec)
            said[where] = (plan.wired(), " ".join(plan.problems))
        print()
        print("  both: %s" % (said[("Bracket", "Wall")],))
        wired, words = said[("Bracket", "Wall")]
        self.assertFalse(wired)
        for part in ("Contact Bracket / Wall", "heat.lumped", "OpenCASCADE", "meshfem"):
            self.assertIn(part, words)
        self.assertEqual(said[("Wall",)], (True, ""))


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
        # The change is said when the study compiles, from the digest alone,
        # so whichever path meshes the part (first review, F3) ...
        plan = g4compile.compile_study(study, study.spec())
        said = [line for line in plan.notes if "digest differs" in line]
        self.assertEqual(len(said), 1, plan.notes)
        self.assertIn("Bracket: its part file has changed", said[0])
        # ... and the app's own meshing, which hands on a mesh and has nowhere
        # to put a note, cannot mesh a part that is not its record's either.
        block = next(iter(plan.engines.values()))
        with self.assertRaises(Exception) as caught:
            block.adapter.mesh_for("Bracket", study.spec().config)
        self.assertIn("'cold'", str(caught.exception))
        # `hot`, which the edit did not touch, is kept once the record is
        # measured again - which is what Name faces does in the app.
        del volume["params"]["faces"]["cold"]
        volume["params"] = g4cad.refreshed(volume["params"])
        body = g4volmesh.Body.from_volume(volume).mesh(size=0.004)
        self.assertEqual((sorted(body.faces()), body.notes), (["hot"], []))

    def test_an_unchanged_part_is_not_remarked_on(self):
        study = g4study.Study.load(BRACKET_STUDY)
        plan = g4compile.compile_study(study, study.spec())
        self.assertFalse([line for line in plan.notes if "digest" in line])

    def test_a_project_of_parts_beside_studies_moves_as_one(self):
        """First review, F6: opened and saved, `../parts/bracket.step` became
        a whole path, and a copy of the project read the original's part."""
        home = os.path.join(self.folder, "home")
        os.makedirs(os.path.join(home, "parts"))
        os.makedirs(os.path.join(home, "studies"))
        shutil.copy(BRACKET, os.path.join(home, "parts", "bracket.step"))
        with open(BRACKET_STUDY, encoding="utf-8") as handle:
            document = json.load(handle)
        document["model"]["geometry"]["volumes"][0]["params"]["file"] = \
            "../parts/bracket.step"
        path = os.path.join(home, "studies", "study.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(document, handle)
        study = g4study.Study.load(path)
        study.save(path, study.spec())
        self.assertEqual(self.text_of(path)["file"], "../parts/bracket.step")
        copy = os.path.join(self.folder, "copy")
        shutil.copytree(home, copy)
        moved = g4study.Study.load(os.path.join(copy, "studies", "study.json"))
        self.assertEqual(
            os.path.normpath(self.part_of(moved)["file"]),
            os.path.normpath(os.path.join(copy, "parts", "bracket.step")))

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


class WhatIsWrittenRelative(unittest.TestCase):
    """Second review, H7: the rule counted the steps up and not the way down,
    and one of its tests passed or failed by where the checkout was."""

    def test_the_whole_relative_path_is_bounded(self):
        study = os.path.join(os.sep, "home", "me", "project", "studies")
        here = os.path.abspath(study)
        for part, written in (
                (os.path.join(here, "bracket.step"), "bracket.step"),
                (os.path.join(here, "a", "b", "c", "x.step"), "a/b/c/x.step"),
                (os.path.join(here, "..", "parts", "x.step"), "../parts/x.step"),
                (os.path.join(here, "..", "x.step"), "../x.step")):
            self.assertEqual(g4cad.written_path(part, study), written)
        for part in (os.path.join(here, "..", "parts", "old", "x.step"),
                     os.path.join(here, "..", "..", "Downloads", "x.step"),
                     os.path.join(here, "..", "..", "a", "b", "c", "d", "x.step")):
            whole = g4cad.written_path(part, study)
            self.assertTrue(os.path.isabs(whole), whole)
            self.assertEqual(os.path.normpath(whole), os.path.normpath(part))


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class TheRecordOfAMeshThatWasSent(unittest.TestCase):
    """Second review, H6: on the mapped path - study 28's - the record compared
    the mesh with itself and read -0.000 %, a measurement nobody made."""

    PIN = {"name": "Fuel", "shape": "tube", "unit": "m",
           "params": {"rmin": 0.0, "rmax": 0.0041, "half_z": 0.02}}

    def adapter(self):
        import g4engine
        return g4engine.make_adapter(
            "meshfem", "probe",
            {"backend": "g4fem", "mesh_size": 0.0015, "conductivity": 3.0,
             "where": ["Fuel"], "boundary": {"Fuel": {"side": 900.0}},
             "axis": "z", "cells": 4})

    def test_a_body_made_from_a_mesh_says_what_it_did_not_measure(self):
        body = g4volmesh.Body.from_volume(self.PIN).mesh(size=0.0015)
        given = g4volmesh.Body.from_mesh(body.to_mesh(), "Fuel")
        record = given.record()
        self.assertIsNone(record["volume_m3"])
        self.assertIsNone(record["deficit"])
        line = given.record_lines()["mesh of Fuel"]
        self.assertNotIn("%", line)
        self.assertIn("was not measured where this was written", line)
        self.assertNotIn("faces of Fuel", given.record_lines())

    def test_the_record_is_made_where_the_mesh_is_and_travels_beside_it(self):
        import g4engine
        import g4native
        adapter = self.adapter()
        self.assertEqual(adapter.mesh_record("Fuel"), {})
        mesh = adapter.mesh_for("Fuel", {"volumes": [self.PIN]})
        made = adapter.mesh_record("Fuel")
        self.assertIn("(-1.6", made["mesh of Fuel"])       # the pin's faceting
        self.assertIn("minSICN by gmsh", made["mesh quality of Fuel"])
        request = g4engine.Request(
            [("temperature", "Fuel")], [], geometry={"volumes": [self.PIN]},
            meshes={"Fuel": mesh}, mesh_records={"Fuel": made})
        sent = request.to_dict()
        self.assertEqual(sent["mesh_records"], {"Fuel": made})
        self.assertNotIn("mesh_records", g4engine.Request(
            [("temperature", "Fuel")], []).to_dict())
        folder = tempfile.mkdtemp(prefix="g4cad_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        from pathlib import Path
        sent["inputs"] = {"heat_source": {"Fuel": 10.0}}
        answer = g4native.solve_meshfem(sent, adapter.options(), Path(folder))
        written = answer["provenance"]
        self.assertEqual(written["mesh of Fuel"], made["mesh of Fuel"])
        self.assertEqual(written["mesh quality of Fuel"],
                         made["mesh quality of Fuel"])
        # and with no record sent, the worker says what it cannot know
        del sent["mesh_records"]
        bare = g4native.solve_meshfem(sent, adapter.options(), Path(folder))
        self.assertIn("was not measured", bare["provenance"]["mesh of Fuel"])


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class FacesThatMeetAtACorner(unittest.TestCase):
    """Second review, H2: two flanks of a pyramid share its apex and no edge."""

    def pyramid(self, folder):
        import gmsh
        path = os.path.join(folder, "pyramid.step")
        gmsh.initialize()
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
            gmsh.model.add("pyramid")
            occ = gmsh.model.occ
            base = [occ.addPoint(x, y, 0) for x, y in
                    ((0, 0), (20, 0), (20, 20), (0, 20))]
            apex = occ.addPoint(10, 10, 15)
            around = [occ.addLine(base[i], base[(i + 1) % 4]) for i in range(4)]
            up = [occ.addLine(base[i], apex) for i in range(4)]
            faces = [occ.addPlaneSurface([occ.addCurveLoop(around)])]
            for i in range(4):
                faces.append(occ.addPlaneSurface([occ.addCurveLoop(
                    [around[i], up[(i + 1) % 4], up[i]])]))
            occ.addVolume([occ.addSurfaceLoop(faces)])
            occ.synchronize()
            g4cad.write_part(gmsh, path)
        finally:
            gmsh.finalize()
        return path

    def test_they_are_named_as_meeting(self):
        folder = tempfile.mkdtemp(prefix="g4cad_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        record, faces = g4cad.describe(self.pyramid(folder))
        flanks = sorted((sig for _t, sig in faces if sig["centre"][2] > 1e-6),
                        key=lambda sig: (sig["centre"][1], sig["centre"][0]))
        south, north = flanks[0], flanks[-1]
        self.assertAlmostEqual(south["centre"][0], north["centre"][0])
        record["faces"] = {"south": [south], "north": [north]}
        self.assertEqual(g4cad.meeting_names(record, "Pyramid"),
                         [("north", "south")])
        surface = g4cad.surface(record, "Pyramid")
        naming = g4cad.Naming(surface["faces"], record["faces"], surface["size"])
        self.assertEqual(naming.meeting(surface["meets"]), [("north", "south")])
        body = g4volmesh.Body.from_volume(
            {"name": "Pyramid", "shape": "cad", "params": record}).mesh(0.004)
        self.assertEqual(len(set(body.face_nodes["south"])
                             & set(body.face_nodes["north"])), 1)


class TwoNamesOneFace(unittest.TestCase):
    """From the second review's answers: a hand-made record in which two names
    claim one face kept whichever name sorted first."""

    FACE = {"type": "Plane", "area": 1e-4, "centre": [0.0, 0.0, 0.01],
            "box": [0, 0, 0.01, 0.01, 0.01, 0.01]}
    OTHER = {"type": "Plane", "area": 2e-4, "centre": [0.0, 0.0, 0.0],
             "box": [0, 0, 0, 0.01, 0.02, 0]}

    def test_both_are_set_aside_whichever_sorts_first(self):
        for first, second in (("also", "hot"), ("hot", "zz-later")):
            naming = g4cad.Naming([self.FACE, self.OTHER],
                                  {first: [self.FACE], second: [self.FACE],
                                   "base": [self.OTHER]}, 0.03)
            self.assertEqual(list(naming.names), ["base"])
            self.assertEqual(sorted(naming.refused), sorted((first, second)))
            self.assertIn("Both are set aside", naming.refused[first])
            self.assertIsNone(naming.owner(0))


class ACadFileIsWrittenOneWay(unittest.TestCase):
    """Gate's audit of part A: the unit a STEP file declares is a static of
    the process, and a writer that forgets it writes a part a thousand times
    too large. So there is one writer, and the source is read for another."""

    def test_no_cad_file_is_written_by_a_bare_gmsh_write(self):
        import re
        bare = re.compile(r"\bgmsh\.write\(")
        found = []
        for folder in (ROOT, os.path.join(ROOT, "tests"),
                       os.path.join(ROOT, "examples", "engines"),
                       os.path.join(ROOT, "scenarios")):
            for name in sorted(os.listdir(folder)):
                # Reviewer's probes are Reviewer's files, kept as they came.
                if not name.endswith(".py") or name.startswith("repro_"):
                    continue
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as stream:
                    lines = stream.read().splitlines()
                inside = False
                for number, line in enumerate(lines, 1):
                    if line.startswith("def "):
                        inside = (name == "g4cad.py"
                                  and line.startswith("def write_part("))
                    if bare.search(line) and not inside \
                            and not line.lstrip().startswith("#") \
                            and "bare = re.compile" not in line:
                        found.append(f"{os.path.relpath(path, ROOT)}:{number}")
        self.assertEqual(found, [], "write a CAD file with g4cad.write_part")

    @unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
    def test_a_part_written_after_an_import_is_still_its_own_size(self):
        import gmsh
        folder = tempfile.mkdtemp(prefix="g4cad_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        g4cad.describe(os.path.join(PARTS, "bracket.step"), None)  # sets "M"
        path = os.path.join(folder, "block.step")
        gmsh.initialize()
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.model.add("block")
            gmsh.model.occ.addBox(0, 0, 0, 30, 10, 10)
            gmsh.model.occ.synchronize()
            g4cad.write_part(gmsh, path)
        finally:
            gmsh.finalize()
        record, _faces = g4cad.describe(path, None)
        self.assertAlmostEqual(record["volume_m3"], 30e-3 * 10e-3 * 10e-3,
                               delta=1e-15)


if __name__ == "__main__":
    loaded = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=1).run(loaded)
    if outcome.wasSuccessful():
        print("\nA NAME OUTLIVES THE MESH")
    sys.exit(0 if outcome.wasSuccessful() else 1)
