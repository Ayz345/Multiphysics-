"""Naming a part's faces in the app: from the list, or by pointing.

Roadmap stage 6, its second milestone. `tests/test_cad_parts.py` pins what a
name on a face *is*. This pins how a person gives one, through the handlers
the app's own buttons call - the dialog holds no rule of its own, so driving
its handlers is driving the app:

  the naming      `g4cad.Naming`, with no window in it: a face given to a
                  second name is moved and said to be; a name left with no face
                  is refused when the names are used; a record read back onto a
                  part that changed sets the names that no longer fit aside,
                  and re-binds nothing
  the surface     what is drawn: gmsh's triangles, each knowing its face, wound
                  outward (checked against the part's volume, not assumed), and
                  which faces share an edge, from OpenCASCADE's topology
  the import      `PartDialog`: the part's size in millimetres is on the page
                  before anything is imported - the cheapest place to catch a
                  wrong unit
  from the list   every name made, given faces, renamed, emptied and removed
                  with the list and the buttons alone
  by pointing     one real click on the canvas, found by Tk, on a face nobody
                  had named - and one on a face that answered to another name
  the page        the geometry page's own Import part and Name faces, their
                  dialogs answered through those dialogs' handlers, and the
                  study that results saved, reopened and compiled
  the preview     a part drawn from its record, as the box that was measured
  the engine page two names that meet, held at two temperatures, refused while
                  they are typed - from OpenCASCADE's topology, since a part's
                  names say nothing about where they are

Needs gmsh, and a display for the windows; each is skipped by name without it.
"""

import json
import math
import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
for folder in (os.path.dirname(HERE), HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import g4cad                                              # noqa: E402
import g4catalog
import g4compile
import g4gen
import g4molecule
import g4regions
import g4study
import g4viz

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARTS = os.path.join(ROOT, "examples", "engines")
BRACKET = os.path.join(PARTS, "bracket.step")


def has_gmsh():
    try:
        import gmsh                                       # noqa: F401
    except ImportError:
        return False
    return True


_ROOT = []


def tk_root():
    """One Tk root for the whole file, or None where there is no display."""
    if not _ROOT:
        try:
            import tkinter
            import theme
            root = tkinter.Tk()
            root.withdraw()
            root.fonts = theme.apply(root)
            _ROOT.append(root)
        except Exception:
            _ROOT.append(None)
    return _ROOT[0]


def face_index(faces, z=None, kind=None, area=None):
    found = [i for i, sig in enumerate(faces)
             if (z is None or abs(sig["centre"][2] - z) < 1e-9)
             and (kind is None or sig["type"] == kind)
             and (area is None or abs(sig["area"] - area) < 1e-9)]
    assert len(found) == 1, found
    return found[0]


BOSS_SIDE = dict(kind="Cylinder", area=2 * math.pi * 0.008 * 0.012)


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class TheSurface(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.surface = g4cad.surface({"file": BRACKET}, "Bracket")

    def test_every_triangle_knows_its_face(self):
        s = self.surface
        self.assertEqual(len(s["faces"]), 9)
        self.assertEqual(len(s["face"]), len(s["triangles"]))
        self.assertEqual(sorted(set(s["face"])), list(range(9)))
        for corners in s["triangles"]:
            self.assertTrue(all(0 <= i < len(s["points"]) for i in corners))

    def test_the_winding_is_checked_against_the_part_s_volume(self):
        s = self.surface
        self.assertTrue(s["outward"])
        enclosed = math.fsum(g4cad._signed(*(s["points"][i] for i in t))
                             for t in s["triangles"])
        self.assertAlmostEqual(enclosed, s["volume_m3"],
                               delta=0.01 * s["volume_m3"])
        # and a surface wound the other way is said not to be outward
        flipped = [(a, c, b) for a, b, c in s["triangles"]]
        inside_out = math.fsum(g4cad._signed(*(s["points"][i] for i in t))
                               for t in flipped)
        self.assertLess(inside_out, 0.0)

    def test_which_faces_meet_is_opencascade_s_topology(self):
        s = self.surface
        top = face_index(s["faces"], z=0.022)
        side = face_index(s["faces"], **BOSS_SIDE)
        base = face_index(s["faces"], z=0.0)
        self.assertIn(frozenset((top, side)), s["meets"])
        self.assertNotIn(frozenset((top, base)), s["meets"])

    def test_the_far_side_is_dropped_and_the_rest_is_back_to_front(self):
        s = self.surface
        drawn = g4viz.part_shell(s["points"], s["triangles"], 35.0, 22.0, True)
        everything = g4viz.part_shell(s["points"], s["triangles"], 35.0, 22.0,
                                      False)
        self.assertEqual(len(everything), len(s["triangles"]))
        self.assertLess(len(drawn), 0.75 * len(everything))
        depths = [depth for _flat, _index, depth in drawn]
        self.assertEqual(depths, sorted(depths))
        # Seen from above, the underside is not drawn at all.
        base = face_index(s["faces"], z=0.0)
        above = g4viz.part_shell(s["points"], s["triangles"], 35.0, 80.0, True)
        self.assertFalse([i for _f, i, _d in above if s["face"][i] == base])


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class TheNaming(unittest.TestCase):
    """The rule under the dialog, with no window in it."""

    @classmethod
    def setUpClass(cls):
        cls.record, found = g4cad.describe(BRACKET)
        cls.faces = [sig for _tag, sig in found]
        cls.size = math.dist(cls.record["box_m"][:3], cls.record["box_m"][3:])
        cls.top = face_index(cls.faces, z=0.022)
        cls.base = face_index(cls.faces, z=0.0)
        cls.side = face_index(cls.faces, **BOSS_SIDE)

    def naming(self, stated=None, faces=None):
        return g4cad.Naming(faces or self.faces, stated, self.size, "Bracket")

    def test_a_name_is_made_given_faces_and_recorded(self):
        naming = self.naming()
        naming.add(" hot ")
        self.assertIn("now covers a plane", naming.give(self.top, "hot"))
        naming.give(self.side, "hot")
        record = naming.record()
        self.assertEqual(list(record), ["hot"])
        self.assertEqual(len(record["hot"]), 2)
        # what it records is what the mesher finds again
        self.assertEqual(
            g4cad.matched(dict(enumerate(self.faces)), record, self.size),
            {"hot": sorted((self.top, self.side))})

    def test_a_face_given_to_a_second_name_is_moved_and_said_to_be(self):
        naming = self.naming()
        naming.add("hot")
        naming.add("cold")
        naming.give(self.top, "hot")
        said = naming.give(self.top, "cold")
        self.assertIn("moved from 'hot' to 'cold'", said)
        self.assertIn("leaves 'hot' with no face", said)
        self.assertEqual(naming.owner(self.top), "cold")
        self.assertEqual(naming.names["hot"], [])

    def test_a_name_with_no_face_is_refused_when_the_names_are_used(self):
        naming = self.naming()
        naming.add("hot")
        with self.assertRaises(g4cad.CadError) as caught:
            naming.record()
        self.assertIn("'hot' covers no face", str(caught.exception))
        naming.remove("hot")
        self.assertEqual(naming.record(), {})

    def test_names_that_cannot_be(self):
        naming = self.naming()
        naming.add("hot")
        for bad in ("", "  ", "x+", "side", "hot"):
            with self.assertRaises(g4cad.CadError):
                naming.add(bad)
        with self.assertRaises(g4cad.CadError):
            naming.rename("hot", "z-")
        with self.assertRaises(g4cad.CadError):
            naming.give(self.top, "nobody")
        with self.assertRaises(g4cad.CadError):
            naming.give(99, "hot")

    def test_a_rename_keeps_the_faces_and_the_order(self):
        naming = self.naming()
        for name in ("a", "hot", "z"):
            naming.add(name)
        naming.give(self.top, "hot")
        naming.rename("hot", "lid")
        self.assertEqual(list(naming.names), ["a", "lid", "z"])
        self.assertEqual(naming.owner(self.top), "lid")

    def test_a_click_toggles(self):
        naming = self.naming()
        naming.add("hot")
        self.assertIn("now covers", naming.toggle(self.top, "hot"))
        self.assertIn("taken out of 'hot'", naming.toggle(self.top, "hot"))
        self.assertIsNone(naming.owner(self.top))
        self.assertEqual(naming.take(self.top), "that face has no name")

    def test_names_whose_faces_meet_are_found_from_the_topology(self):
        surface = g4cad.surface({"file": BRACKET}, "Bracket")
        naming = g4cad.Naming(surface["faces"], size=surface["size"])
        top = face_index(surface["faces"], z=0.022)
        side = face_index(surface["faces"], **BOSS_SIDE)
        base = face_index(surface["faces"], z=0.0)
        for name, face in (("lid", top), ("rim", side), ("foot", base)):
            naming.add(name)
            naming.give(face, name)
        self.assertEqual(naming.meeting(surface["meets"]), [("lid", "rim")])

    def test_a_record_is_read_back_onto_the_same_faces(self):
        first = self.naming()
        first.add("hot")
        first.add("cold")
        first.give(self.top, "hot")
        first.give(self.base, "cold")
        again = self.naming(json.loads(json.dumps(first.record())))
        self.assertEqual(again.refused, {})
        self.assertEqual(again.owner(self.top), "hot")
        self.assertEqual(again.owner(self.base), "cold")
        self.assertEqual(again.record(), first.record())

    def test_on_a_changed_part_a_name_that_no_longer_fits_is_set_aside(self):
        sys.path.insert(0, os.path.join(ROOT, "tests"))
        import test_cad_parts
        folder = tempfile.mkdtemp(prefix="g4cad_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        edited = test_cad_parts.written_bracket(
            os.path.join(folder, "boss.step"), thicker_boss=True)
        first = self.naming()
        first.add("hot")
        first.add("cold")
        first.give(self.top, "hot")
        first.give(self.base, "cold")
        _record, found = g4cad.describe(edited)
        now = self.naming(first.record(), faces=[sig for _t, sig in found])
        self.assertEqual(list(now.names), ["cold"])          # kept, as it fits
        self.assertEqual(list(now.refused), ["hot"])         # set aside
        self.assertIn("not in the part as it is now", now.refused["hot"])
        self.assertIsNone(now.owner(face_index(now.faces, z=0.022)))
        # given again on the part as it stands, it is a name like any other
        now.add("hot")
        now.give(face_index(now.faces, z=0.022), "hot")
        self.assertEqual(sorted(now.record()), ["cold", "hot"])
        self.assertEqual(now.refused, {})


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class TheImportDialog(unittest.TestCase):

    def setUp(self):
        self.root = tk_root()
        if self.root is None:
            self.skipTest("no display")

    def dialog(self, existing=()):
        import g4cadui
        dialog = g4cadui.PartDialog(self.root, list(existing))
        dialog.withdraw()
        self.addCleanup(lambda: dialog.winfo_exists() and dialog.destroy())
        return dialog

    def test_the_size_is_on_the_page_before_anything_is_imported(self):
        dialog = self.dialog()
        self.assertEqual(str(dialog.ok_button.cget("state")), "disabled")
        dialog.path_var.set(BRACKET)
        dialog._reload()
        said = dialog.report.cget("text")
        self.assertIn("60 x 40 x 22 mm", said)
        self.assertIn("the file declares millimetres", said)
        self.assertIn("9 faces: 2 cylinder, 7 plane", said)
        self.assertEqual(str(dialog.ok_button.cget("state")), "normal")
        self.assertEqual(dialog.name_var.get(), "bracket")
        self.assertEqual(str(dialog.unit_box.cget("state")), "disabled")

    def test_the_same_part_from_a_file_in_metres_is_the_same_size(self):
        dialog = self.dialog()
        dialog.path_var.set(os.path.join(PARTS, "tube_part_m.step"))
        dialog._reload()
        self.assertIn("20 x 20 x 40 mm", dialog.report.cget("text"))
        self.assertIn("declares metres", dialog.report.cget("text"))

    def test_what_is_imported_is_a_cad_body_with_no_names_yet(self):
        dialog = self.dialog()
        dialog.path_var.set(BRACKET)
        dialog._reload()
        dialog.name_var.set("My bracket")
        dialog.pos_vars[2].set("1.5")
        dialog._import()
        (volume,) = dialog.result
        self.assertEqual(volume["name"], "My_bracket")
        self.assertEqual(volume["shape"], "cad")
        self.assertEqual(volume["pos"], {"x": 0.0, "y": 0.0, "z": 1.5})
        self.assertEqual(volume["params"]["faces"], {})
        self.assertEqual(volume["params"]["digest"], g4cad.digest(BRACKET))
        self.assertTrue(os.path.isabs(volume["params"]["file"]))
        self.assertAlmostEqual(g4regions.shape_volume(volume),
                               2.528176980266e-05, delta=1e-15)

    def test_a_file_that_is_not_a_part_says_so_and_cannot_be_imported(self):
        dialog = self.dialog()
        dialog.path_var.set(os.path.join(PARTS, "bracket_study.json"))
        dialog._reload()
        self.assertIn("is not a part this reads", dialog.report.cget("text"))
        self.assertEqual(str(dialog.ok_button.cget("state")), "disabled")
        dialog._import()
        self.assertIsNone(dialog.result)

    def test_a_name_already_used_is_refused(self):
        dialog = self.dialog(existing=["bracket"])
        dialog.path_var.set(BRACKET)
        dialog._reload()
        with patch("g4cadui.messagebox.showerror") as shown:
            dialog._import()
        self.assertIsNone(dialog.result)
        self.assertIn("already exists", shown.call_args[0][1])

    def test_a_brep_asks_for_its_unit(self):
        sys.path.insert(0, os.path.join(ROOT, "tests"))
        import test_cad_parts
        folder = tempfile.mkdtemp(prefix="g4cad_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        path = test_cad_parts.written_bracket(os.path.join(folder, "b.brep"))
        dialog = self.dialog()
        dialog.path_var.set(path)
        dialog._reload()
        self.assertEqual(str(dialog.unit_box.cget("state")), "readonly")
        self.assertIn("60 x 40 x 22 mm - taken as mm, which you stated",
                      dialog.report.cget("text"))
        dialog.unit_var.set("cm")
        dialog._reload()
        self.assertIn("600 x 400 x 220 mm", dialog.report.cget("text"))


def bracket_volume():
    record, _found = g4cad.describe(BRACKET)
    return {"name": "Bracket", "shape": "cad", "unit": "m", "params": record,
            "mother": "World", "pos": {"x": 0, "y": 0, "z": 0},
            "pos_unit": "m", "material": "G4_Ti", "sensitive": False}


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class ThePainter(unittest.TestCase):

    def setUp(self):
        self.root = tk_root()
        if self.root is None:
            self.skipTest("no display")

    def painter(self, volume=None, shown=False):
        import g4cadui
        dialog = g4cadui.FacePainter(self.root, volume or bracket_volume(),
                                     self.root.fonts)
        self.addCleanup(lambda: dialog.winfo_exists() and dialog.destroy())
        if shown:
            # Laid out at a size, never mapped: no test shows a window on
            # the project owner's desktop (track S, review 1). A canvas nobody has laid
            # out is one pixel wide and draws nothing to click on; withdrawn,
            # it is laid out by tk_events.sized and drawn by its own redraw,
            # which its <Configure> would have called on screen.
            import tk_events
            tk_events.sized(dialog, "980x640")
            dialog.view.redraw()
        else:
            dialog.withdraw()
        return dialog

    def rows(self, dialog):
        return {int(item): dialog.faces_tree.item(item, "values")[3]
                for item in dialog.faces_tree.get_children()}

    def test_everything_can_be_done_from_the_list_alone(self):
        dialog = self.painter()
        faces = dialog.surface["faces"]
        top, base = face_index(faces, z=0.022), face_index(faces, z=0.0)
        side = face_index(faces, **BOSS_SIDE)
        self.assertEqual(len(dialog.faces_tree.get_children()), 9)

        dialog.name_var.set("hot")
        dialog._add_name()
        self.assertEqual(dialog.current(), "hot")
        dialog.faces_tree.selection_set([str(top), str(side)])
        dialog._give_selected()
        self.assertEqual(self.rows(dialog)[top], "hot")
        self.assertEqual(self.rows(dialog)[side], "hot")
        self.assertIn("(2 faces)", dialog.names_box.get(0))

        dialog.name_var.set("cold")
        dialog._add_name()
        dialog.faces_tree.selection_set([str(base)])
        dialog._give_selected()
        self.assertEqual(self.rows(dialog)[base], "cold")

        dialog._select_name("hot")
        dialog.name_var.set("lid")
        dialog._rename()
        self.assertEqual(self.rows(dialog)[top], "lid")
        self.assertIn("has to be stated again on 'lid'",
                      dialog.status.cget("text"))

        dialog.faces_tree.selection_set([str(side)])
        dialog._take_selected()
        self.assertEqual(self.rows(dialog)[side], "")

        dialog.name_var.set("spare")
        dialog._add_name()
        dialog._save()                          # refused: `spare` covers nothing
        self.assertIsNone(dialog.result)
        self.assertIn("'spare' covers no face", dialog.status.cget("text"))
        dialog._select_name("spare")
        dialog._remove_name()
        dialog._save()
        self.assertEqual(sorted(dialog.result), ["cold", "lid"])
        self.assertEqual(len(dialog.result["lid"]), 1)
        self.assertAlmostEqual(dialog.result["lid"][0]["centre"][2], 0.022)

    def test_what_cannot_be_a_name_is_said_in_the_dialog(self):
        dialog = self.painter()
        dialog.name_var.set("x+")
        dialog._add_name()
        self.assertIn("what a box, a tube or a sphere calls",
                      dialog.status.cget("text"))
        self.assertEqual(list(dialog.naming.names), [])
        dialog._give_selected()
        self.assertIn("Select a name", dialog.status.cget("text"))

    def test_the_names_it_opens_with_are_the_part_s_own(self):
        volume = g4study.Study.load(os.path.join(
            PARTS, "bracket_study.json")).spec().config["volumes"][0]
        dialog = self.painter(volume)
        self.assertEqual(list(dialog.naming.names), ["cold", "hot"])
        dialog._save()
        self.assertEqual(dialog.result, volume["params"]["faces"])

    def click(self, dialog, face):
        where = dialog.view.centre_of(face)
        self.assertIsNotNone(where, "the face is not in view")
        x, y = (int(round(c)) for c in where)
        import tk_events                     # the view's own bindings, as a click runs them
        tk_events.fire(dialog.view, "<ButtonPress-1>", x, y)
        tk_events.fire(dialog.view, "<ButtonRelease-1>", x, y)
        dialog.update()

    def test_a_click_on_the_part_gives_the_face_under_it(self):
        dialog = self.painter(shown=True)
        top = face_index(dialog.surface["faces"], z=0.022)
        self.assertGreater(len(dialog.view.find_withtag(f"face:{top}")), 0)
        self.click(dialog, top)                 # no name selected yet
        self.assertIn("Select or add a name first", dialog.status.cget("text"))
        self.assertIsNone(dialog.naming.owner(top))

        dialog.name_var.set("hot")
        dialog._add_name()
        self.click(dialog, top)
        self.assertEqual(dialog.naming.owner(top), "hot")
        self.assertEqual(self.rows(dialog)[top], "hot")
        self.assertEqual(dialog.faces_tree.selection(), (str(top),))
        self.click(dialog, top)                 # and again takes it out
        self.assertIsNone(dialog.naming.owner(top))

    def test_a_click_on_a_face_of_another_name_moves_it_and_says_so(self):
        dialog = self.painter(shown=True)
        top = face_index(dialog.surface["faces"], z=0.022)
        for name in ("hot", "cold"):
            dialog.name_var.set(name)
            dialog._add_name()
        dialog._select_name("hot")
        self.click(dialog, top)
        dialog._select_name("cold")
        dialog._name_chosen()
        self.click(dialog, top)
        self.assertEqual(dialog.naming.owner(top), "cold")
        self.assertIn("moved from 'hot' to 'cold'", dialog.status.cget("text"))
        self.assertIn("leaves 'hot' with no face", dialog.status.cget("text"))

    def test_a_drag_turns_the_part_and_names_nothing(self):
        dialog = self.painter(shown=True)
        dialog.name_var.set("hot")
        dialog._add_name()
        before = dialog.view.azimuth
        import tk_events                     # the view's own bindings, as a drag runs them
        tk_events.fire(dialog.view, "<ButtonPress-1>", 200, 200)
        tk_events.fire(dialog.view, "<B1-Motion>", 260, 210)
        tk_events.fire(dialog.view, "<ButtonRelease-1>", 260, 210)
        dialog.update()
        self.assertNotEqual(dialog.view.azimuth, before)
        self.assertEqual(dialog.naming.names["hot"], [])


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class TheGeometryPage(unittest.TestCase):
    """Import part and Name faces, as the page's own buttons call them."""

    def setUp(self):
        self.root = tk_root()
        if self.root is None:
            self.skipTest("no display")
        self.folder = tempfile.mkdtemp(prefix="g4cad_")
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def workspace(self, answer):
        """The geometry workspace over a stub app whose wait_window answers
        each dialog through that dialog's own handlers."""
        import tkinter as tk
        import g4spatialpage
        root = self.root
        root.config_data = g4gen.default_config()
        root.config_data["volumes"] = []
        root.logged = []
        root._log_write = lambda text, tag=None: root.logged.append(text)
        root.wait_window = answer
        self.addCleanup(lambda: root.__dict__.pop("wait_window", None))
        workspace = g4spatialpage.SpatialWorkspace(root)
        frame = tk.Frame(root)
        workspace.build_geometry(frame, with_files=False)
        return workspace

    def test_a_part_is_imported_named_held_saved_reopened_and_compiled(self):
        import g4cadui

        def answer(dialog):
            if isinstance(dialog, g4cadui.PartDialog):
                dialog.path_var.set(BRACKET)
                dialog._reload()
                dialog.name_var.set("Bracket")
                dialog._import()
            elif isinstance(dialog, g4cadui.FacePainter):
                faces = dialog.surface["faces"]
                for name, where in (("hot", dict(z=0.022)), ("cold", dict(z=0.0))):
                    dialog.name_var.set(name)
                    dialog._add_name()
                    dialog.faces_tree.selection_set(
                        [str(face_index(faces, **where))])
                    dialog._give_selected()
                dialog._save()

        workspace = self.workspace(answer)
        workspace._import_part()
        (volume,) = workspace.spec.config["volumes"]
        self.assertEqual(volume["shape"], "cad")
        self.assertEqual(sorted(volume["params"]["faces"]), ["cold", "hot"])
        self.assertTrue(any("faces named cold, hot" in line
                            for line in self.root.logged), self.root.logged)
        # the table says what it is
        row = workspace.geo_tree.item(workspace.geo_tree.get_children()[0])
        self.assertEqual(row["values"][0], "cad")
        self.assertIn("60 x 40 x 22 mm, 2 named faces", row["values"][1])

        # A study of it, made the way the app makes one, saved beside nothing
        # it owns, reopened, and compiled: the part is referenced where it is.
        spec = workspace.spec
        spec.regions["Bracket"].mixture = g4molecule.material("Titanium").mixture()
        study = g4study.Study("A bracket named in the app")
        study.goals = [g4study.Goal(quantity="temperature", where=["Bracket"],
                                    reduce="max")]
        study.open = [g4study.Open(quantity="heat_source", where="Bracket",
                                   answer=150.0)]
        study.engine_uses = [g4study.EngineUse(
            "meshfem", usage="per_step", produces=["temperature"],
            params={"config": "examples/engines/bracket_meshfem.json",
                    "workdir": "tests/meshfem_runs"})]
        study.schedule.update(t_end=1, dt=1)
        path = os.path.join(self.folder, "made.json")
        study.save(path, spec)
        back = g4study.Study.load(path)
        self.assertEqual(
            os.path.normpath(back.spec().config["volumes"][0]["params"]["file"]),
            os.path.normpath(BRACKET))
        back.resolve(g4catalog.SystemView(back.spec()))
        plan = g4compile.compile_study(back, back.spec())
        self.assertTrue(plan.wired(), plan.problems)
        # and it is the shipped example's part, names and all
        shipped = g4study.Study.load(os.path.join(
            PARTS, "bracket_study.json")).spec().config["volumes"][0]["params"]
        made = back.spec().config["volumes"][0]["params"]
        self.assertEqual(made["faces"], shipped["faces"])
        self.assertEqual(made["digest"], shipped["digest"])

    def test_naming_the_faces_of_a_changed_part_measures_it_again(self):
        """First review, F2: what makes a changed part a part again is
        somebody looking at it - the names that fit stay, the one that does
        not is set aside, and the record's size and digest are the file's."""
        import g4cadui
        import test_cad_parts
        edited = test_cad_parts.written_bracket(
            os.path.join(self.folder, "bracket.step"), thicker_boss=True)
        seen = {}

        def answer(dialog):
            if isinstance(dialog, g4cadui.FacePainter):
                seen["kept"] = list(dialog.naming.names)
                seen["aside"] = list(dialog.naming.refused)
                dialog._save()

        workspace = self.workspace(answer)
        volume = g4study.Study.load(os.path.join(
            PARTS, "bracket_study.json")).spec().config["volumes"][0]
        before = dict(volume["params"])
        volume["params"]["file"] = edited
        workspace.spec.config["volumes"].append(volume)
        workspace._geometry_changed()
        workspace._name_faces("Bracket")
        self.assertEqual(seen, {"kept": ["cold"], "aside": ["hot"]})
        after = volume["params"]
        self.assertEqual(sorted(after["faces"]), ["cold"])
        self.assertEqual(after["digest"], g4cad.digest(edited))
        self.assertGreater(after["volume_m3"], before["volume_m3"])
        self.assertFalse(g4cad.changed(after))

    def test_a_file_of_two_solids_comes_in_as_two_bodies_and_their_face(self):
        """Roadmap stage 6: an assembly imported as one file has interfaces.
        What the app makes of wall.step is what the shipped study holds."""
        import g4cadui
        wall = os.path.join(PARTS, "wall.step")
        seen = {}

        def answer(dialog):
            if isinstance(dialog, g4cadui.PartDialog):
                dialog.path_var.set(wall)
                dialog._reload()
                seen["said"] = dialog.report.cget("text")
                dialog._import()
            else:
                seen["painter"] = True      # not opened for several bodies

        workspace = self.workspace(answer)
        workspace._import_part()
        self.assertIn("20 x 20 x 15 mm over all", seen["said"])
        self.assertIn("2 solids, each a body: Lower 2 cm3, Upper 4 cm3",
                      seen["said"])
        self.assertIn("Lower|Upper: the face they share, 400 mm2", seen["said"])
        self.assertNotIn("painter", seen)
        config = workspace.spec.config
        self.assertEqual([v["name"] for v in config["volumes"]],
                         ["Lower", "Upper"])
        shipped = g4study.Study.load(os.path.join(
            PARTS, "wall_study.json")).spec().config
        self.assertEqual(config["interfaces"], shipped["interfaces"])
        for made, kept in zip(config["volumes"], shipped["volumes"]):
            self.assertEqual(made["params"]["solid"], kept["params"]["solid"])
            self.assertEqual(made["params"]["digest"], kept["params"]["digest"])
        # and a body of it can have its faces named, and its record measured
        # again, like any part
        record = g4cad.refreshed(config["volumes"][1]["params"])
        self.assertEqual(record["solid"], config["volumes"][1]["params"]["solid"])
        self.assertAlmostEqual(record["volume_m3"], 4e-6, delta=1e-15)

    def held_study(self):
        study = g4study.Study.load(os.path.join(PARTS, "bracket_study.json"))
        study.engine_uses[0].params.update(
            boundary={"Bracket": {"hot": 310.0, "cold": 300.0}},
            edge_precedence=["hot"])
        return study

    def test_a_renamed_face_takes_what_was_held_on_it_with_it(self):
        """Second review, H1: `hot` renamed `heated` showed `heated` insulated
        on the engine's page while a held `hot` was what would run."""
        import g4cadui
        study = self.held_study()

        def answer(dialog):
            if isinstance(dialog, g4cadui.FacePainter):
                dialog._select_name("hot")
                dialog.name_var.set("heated")
                dialog._rename()
                dialog._save()

        workspace = self.workspace(answer)
        workspace.engine_uses = lambda: study.engine_uses
        workspace.spec.config["volumes"].append(
            study.spec().config["volumes"][0])
        workspace._geometry_changed()
        workspace._name_faces("Bracket")
        params = study.engine_uses[0].params
        self.assertEqual(params["boundary"],
                         {"Bracket": {"heated": 310.0, "cold": 300.0}})
        self.assertEqual(params["edge_precedence"], ["heated"])
        self.assertTrue(any("now holds on heated" in line
                            for line in self.root.logged), self.root.logged)

    def test_a_held_face_that_was_taken_away_is_said_and_refused_at_compile(self):
        import g4cadui
        import g4interview
        study = self.held_study()

        def answer(dialog):
            if isinstance(dialog, g4cadui.FacePainter):
                dialog._select_name("hot")
                dialog._remove_name()
                dialog._save()

        workspace = self.workspace(answer)
        workspace.engine_uses = lambda: study.engine_uses
        spec = study.spec()
        workspace.spec.config["volumes"].append(spec.config["volumes"][0])
        workspace._geometry_changed()
        with patch("g4spatialpage.messagebox.showinfo") as shown:
            workspace._name_faces("Bracket")
        self.assertIn("holds hot of Bracket", shown.call_args[0][1])
        # it compiles to a refusal that names the face - no mesher needed
        spec.config["volumes"][0] = workspace.spec.config["volumes"][0]
        study.engine_uses[0].params["edge_precedence"] = []
        plan = g4compile.compile_study(study, spec)
        refused = [line for line in plan.problems if "no face called hot" in line]
        self.assertEqual(len(refused), 1, plan.problems)
        self.assertIn("it has cold", refused[0])
        # the engine's page shows what would run, marked, and it can be cleared
        dialog = g4interview.UsageDialog(self.root, study.engine_uses[0], spec)
        dialog.withdraw()
        self.addCleanup(lambda: dialog.winfo_exists() and dialog.destroy())
        self.assertEqual(sorted(dialog.boundary_vars),
                         [("Bracket", "cold"), ("Bracket", "hot")])
        self.assertEqual(dialog.not_faces, {("Bracket", "hot")})
        self.assertEqual(float(dialog.boundary_vars[("Bracket", "hot")].get()),
                         310.0)
        dialog.boundary_vars[("Bracket", "hot")].set("")
        dialog._save()
        study.engine_uses[0].params = dialog.params
        plan = g4compile.compile_study(study, spec)
        self.assertFalse([line for line in plan.problems if "no face" in line],
                         plan.problems)

    def test_two_bodies_are_combined_into_one_and_its_faces_named(self):
        """Boolean operations, through the page's own Combine: a plate with a
        tube cut out of it, where the two stand in the model."""
        import g4cadui
        seen = {}

        def answer(dialog):
            if isinstance(dialog, g4cadui.CombineDialog):
                dialog.first_var.set("Plate")
                dialog.op_var.set("cut")
                dialog.second_var.set("Hole")
                dialog.name_var.set("Holed")
                dialog._make()                   # nothing worked out yet
                seen["early"] = dialog.result
                dialog._work_out()
                seen["said"] = dialog.report.cget("text")
                dialog._make()
            elif isinstance(dialog, g4cadui.FacePainter):
                seen["faces"] = len(dialog.surface["faces"])
                dialog.destroy()

        workspace = self.workspace(answer)
        workspace.spec.config["volumes"] += [
            {"name": "Plate", "shape": "box", "unit": "mm", "mother": "World",
             "params": {"half_x": 30.0, "half_y": 20.0, "half_z": 5.0},
             "pos": {"x": 3.0, "y": 2.0, "z": 0.5}, "pos_unit": "cm",
             "material": "G4_Fe"},
            {"name": "Hole", "shape": "tube", "unit": "mm", "mother": "World",
             "params": {"rmin": 0.0, "rmax": 6.0, "half_z": 5.0},
             "pos": {"x": 1.5, "y": 2.0, "z": 0.5}, "pos_unit": "cm",
             "material": "G4_Fe"}]
        workspace._geometry_changed()
        workspace._combine()
        self.assertIsNone(seen["early"])
        self.assertIn("One solid, 60 x 40 x 10 mm", seen["said"])
        self.assertEqual(seen["faces"], 7)       # six of the plate, and the bore
        made = workspace.spec.config["volumes"][-1]
        self.assertEqual((made["name"], made["shape"]), ("Holed", "cad"))
        recipe = made["params"]["boolean"]
        self.assertEqual((recipe["op"], recipe["of"]["name"],
                          recipe["with"][0]["name"]), ("cut", "Plate", "Hole"))
        self.assertEqual(recipe["of"]["pos_unit"], "m")
        self.assertAlmostEqual(recipe["with"][0]["pos"]["x"], 0.015)
        self.assertAlmostEqual(
            made["params"]["volume_m3"],
            0.06 * 0.04 * 0.01 - math.pi * 0.006 ** 2 * 0.01, delta=1e-15)
        # the recipe holds its bodies whole: deleting one changes nothing
        workspace.spec.config["volumes"][:] = [made]
        self.assertFalse(g4cad.changed(made["params"]))
        row = workspace._size_text(made)
        self.assertIn("made by cut", row)

    def test_name_faces_on_a_box_says_why_not(self):
        workspace = self.workspace(lambda dialog: None)
        workspace.spec.config["volumes"].append(
            {"name": "Wall", "shape": "box", "unit": "cm", "mother": "World",
             "params": {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0},
             "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
             "material": "G4_Fe"})
        workspace._geometry_changed()
        with patch("g4spatialpage.messagebox.showinfo") as shown:
            workspace._name_faces("Wall")
        self.assertIn("names from its shape", shown.call_args[0][1])

    def test_cancelling_the_painter_leaves_the_names_as_they_were(self):
        import g4cadui

        def answer(dialog):
            if isinstance(dialog, g4cadui.FacePainter):
                dialog.name_var.set("other")
                dialog._add_name()
                dialog.destroy()

        workspace = self.workspace(answer)
        volume = g4study.Study.load(os.path.join(
            PARTS, "bracket_study.json")).spec().config["volumes"][0]
        workspace.spec.config["volumes"].append(volume)
        workspace._geometry_changed()
        workspace._name_faces("Bracket")
        self.assertEqual(sorted(volume["params"]["faces"]), ["cold", "hot"])


class ThePreview(unittest.TestCase):
    """The geometry preview draws a part from its record: no mesher, no file."""

    def scene(self, params):
        import g4preview
        config = g4gen.default_config()
        config["volumes"] = [{"name": "Bracket", "shape": "cad", "unit": "m",
                              "mother": "World", "params": params,
                              "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm"}]
        return g4preview.compute_scene(config)

    def test_a_part_is_drawn_as_the_box_opencascade_measured(self):
        scene = self.scene({"file": "nowhere.step",
                            "box_m": [0, 0, 0, 0.06, 0.04, 0.022]})
        (shape,) = scene["shapes"]
        self.assertEqual(shape["shape"], "cad")
        self.assertEqual(len(shape["edges"]), 12)
        self.assertEqual(len(shape["outline"]), 4)
        self.assertAlmostEqual(shape["hx"], 60.0)
        self.assertAlmostEqual(shape["hz"], 22.0)
        self.assertEqual(scene["warnings"], [])

    def test_a_record_with_no_size_is_said_not_to_be_drawn(self):
        scene = self.scene({"file": "nowhere.step"})
        self.assertEqual(scene["shapes"], [])
        self.assertIn("no size", scene["warnings"][0])


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class TheEnginePage(unittest.TestCase):
    """Two named faces that meet, held at two temperatures, are refused while
    they are being typed - as a box's are, but from the part's topology."""

    def setUp(self):
        self.root = tk_root()
        if self.root is None:
            self.skipTest("no display")

    def page(self, faces):
        import g4interview
        sys.path.insert(0, os.path.join(ROOT, "tests"))
        import test_cad_parts
        study = g4study.Study.load(os.path.join(PARTS, "bracket_study.json"))
        spec = study.spec()
        spec.config["volumes"][0] = test_cad_parts.bracket_volume(faces)
        use = study.engine_uses[0]
        use.params["boundary"] = {}
        dialog = g4interview.UsageDialog(self.root, use, spec)
        dialog.withdraw()
        self.addCleanup(lambda: dialog.winfo_exists() and dialog.destroy())
        return dialog

    def test_which_names_meet_is_asked_of_the_part(self):
        sys.path.insert(0, os.path.join(ROOT, "tests"))
        import test_cad_parts
        volume = test_cad_parts.bracket_volume(
            {"lid": [dict(z=0.022)], "rim": [test_cad_parts.BOSS_SIDE],
             "foot": [dict(z=0.0)]})
        self.assertEqual(g4cad.meeting_names(volume["params"], "Bracket"),
                         [("lid", "rim")])

    def test_two_names_that_meet_at_two_temperatures_are_refused_as_typed(self):
        sys.path.insert(0, os.path.join(ROOT, "tests"))
        import test_cad_parts
        dialog = self.page({"lid": [dict(z=0.022)],
                            "rim": [test_cad_parts.BOSS_SIDE],
                            "foot": [dict(z=0.0)]})
        dialog.boundary_vars[("Bracket", "lid")].set("400")
        dialog.boundary_vars[("Bracket", "rim")].set("300")
        usable, why = dialog.connection_report()
        self.assertFalse(usable)
        self.assertIn("the lid and rim faces meet", why)
        self.assertIn("400 K and 300 K", why)
        # the same value: nothing to decide
        dialog.boundary_vars[("Bracket", "rim")].set("400")
        self.assertNotIn("faces meet", dialog.connection_report()[1])
        # a precedence settles it, exactly as it does for a box
        dialog.boundary_vars[("Bracket", "rim")].set("300")
        dialog.precedence_var.set("rim")
        self.assertNotIn("faces meet", dialog.connection_report()[1])

    def test_two_names_that_do_not_meet_may_differ(self):
        dialog = self.page({"lid": [dict(z=0.022)], "foot": [dict(z=0.0)]})
        dialog.boundary_vars[("Bracket", "lid")].set("400")
        dialog.boundary_vars[("Bracket", "foot")].set("300")
        self.assertNotIn("faces meet", dialog.connection_report()[1])


class TheVolumeDialogKeepsWhatItDoesNotEdit(unittest.TestCase):
    """"Edit shape" and the Geant4 page's Edit open app.VolumeDialog on any
    body. Since stage 6 it rebuilt the volume from its own fields: saved
    unchanged, an imported part came back with params {} - its file, digest,
    named faces and measured size gone - and a volume came back with a colour,
    an inner radius or a sensitive flag nobody had set (stage 6b, found
    building a part's place; 21 of the 117 volumes in the shipped files and
    examples came back different). A save writes what was changed and keeps
    the rest."""

    def setUp(self):
        self.root = tk_root()
        if self.root is None:
            self.skipTest("no display")

    def saved(self, volume, change=None):
        import app
        dialog = app.VolumeDialog(self.root, [volume["name"]], ["G4_Fe", "G4_Cu"],
                                  volume=json.loads(json.dumps(volume)))
        dialog.withdraw()
        self.addCleanup(lambda: dialog.winfo_exists() and dialog.destroy())
        if change:
            change(dialog)
        dialog._on_save()
        return dialog.result

    def test_every_volume_shipped_saved_unchanged_is_the_volume(self):
        import glob
        files = (sorted(glob.glob(os.path.join(ROOT, "studies", "*.json")))
                 + sorted(glob.glob(os.path.join(PARTS, "*study*.json"))))
        seen, different = 0, []
        for path in files:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
            for volume in data["model"]["geometry"]["volumes"]:
                seen += 1
                if self.saved(volume) != volume:
                    different.append(f"{os.path.basename(path)} {volume['name']}")
        self.assertGreater(seen, 100)
        self.assertEqual(different, [])

    def test_an_imported_part_keeps_its_record(self):
        with open(os.path.join(PARTS, "bracket_study.json"), encoding="utf-8") as handle:
            part = json.load(handle)["model"]["geometry"]["volumes"][0]
        self.assertEqual(self.saved(part), part)
        moved = self.saved(part, lambda d: d.pos_z.set(0.5))
        self.assertEqual(moved["params"], part["params"])
        self.assertEqual(moved["pos"], {"x": 0.0, "y": 0.0, "z": 0.5})

    def test_what_is_changed_is_written_and_nothing_else(self):
        tube = {"name": "Pipe", "shape": "tube", "unit": "mm", "mother": "World",
                "params": {"rmax": 10, "half_z": 20, "note": "kept"},
                "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "mm",
                "material": "G4_Fe", "anything": [1, 2]}
        longer = self.saved(tube, lambda d: d.dim_vars["half_z"].set(30.0))
        self.assertEqual(longer, dict(tube, params={"rmax": 10, "half_z": 30.0,
                                                    "note": "kept"}))
        copper = self.saved(tube, lambda d: d.material_var.set("G4_Cu"))
        self.assertEqual(copper, dict(tube, material="G4_Cu"))
        # another shape: its dimensions are the fields, nothing of the tube's
        box = self.saved(tube, lambda d: d.shape_var.set("box"))
        self.assertEqual(box["shape"], "box")
        self.assertEqual(sorted(box["params"]), ["half_x", "half_y", "half_z"])
        self.assertEqual(box["anything"], [1, 2])

    def test_a_new_volume_is_every_field_as_it_stands(self):
        import app
        dialog = app.VolumeDialog(self.root, [], ["G4_Fe"])
        dialog.withdraw()
        self.addCleanup(lambda: dialog.winfo_exists() and dialog.destroy())
        dialog.name_var.set("Block")
        dialog._on_save()
        self.assertEqual(dialog.result, {
            "name": "Block", "shape": "box",
            "params": {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0},
            "unit": "cm", "material": "G4_Fe", "mother": "World",
            "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm",
            "color": "0.5 0.5 0.5 0.5", "sensitive": False})


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class APartsPlaceInTheApp(unittest.TestCase):
    """Stage 6b, milestone 3b: a part is solved where it is drawn, so where it
    is drawn - its origin and its turn - is set in the app and kept."""

    def setUp(self):
        self.root = tk_root()
        if self.root is None:
            self.skipTest("no display")
        self.folder = tempfile.mkdtemp(prefix="g4place_")
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def edited(self, volume, change=None):
        import app
        dialog = app.VolumeDialog(self.root, [volume["name"]], ["G4_Fe"],
                                  volume=json.loads(json.dumps(volume)))
        dialog.withdraw()
        self.addCleanup(lambda: dialog.winfo_exists() and dialog.destroy())
        if change:
            change(dialog)
        dialog._on_save()
        return dialog.result

    def test_edit_shape_keeps_a_parts_record_and_its_turn(self):
        # On stage 6's page, "Edit shape" saved a part's params as {} - its
        # file, digest, named faces and measured size gone - and dropped
        # every key the dialog does not show.
        with open(os.path.join(PARTS, "bracket_study.json"), encoding="utf-8") as handle:
            part = json.load(handle)["model"]["geometry"]["volumes"][0]
        part["rotation"] = {"axis": [0, 0, 1], "angle": 30}
        same = self.edited(part)
        self.assertEqual(same["params"], part["params"])
        self.assertEqual(same["rotation"], part["rotation"])
        moved = self.edited(part, lambda d: d.pos_x.set(0.25))
        self.assertEqual(moved["params"], part["params"])
        self.assertEqual(moved["pos"]["x"], 0.25)
        self.assertEqual(moved["rotation"], {"axis": [0, 0, 1], "angle": 30})

    def test_a_turn_typed_is_written_and_none_where_nobody_typed_one(self):
        box = {"name": "Block", "shape": "box", "unit": "cm", "mother": "World",
               "params": {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0},
               "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm",
               "material": "G4_Fe"}
        self.assertNotIn("rotation", self.edited(box))
        turned = self.edited(box, lambda d: d.turn_angle.set(45.0))
        self.assertEqual(turned["rotation"], {"axis": [0.0, 0.0, 1.0], "angle": 45.0})
        # a zero typed over a stated turn is a stated zero, kept
        zeroed = self.edited(turned, lambda d: d.turn_angle.set(0.0))
        self.assertEqual(zeroed["rotation"]["angle"], 0.0)

    def test_the_import_dialog_takes_a_turn(self):
        import g4cadui

        def imported(angle, axis=None):
            dialog = g4cadui.PartDialog(self.root, [])
            dialog.withdraw()
            self.addCleanup(lambda: dialog.winfo_exists() and dialog.destroy())
            dialog.path_var.set(BRACKET)
            dialog._reload()
            dialog.name_var.set("Bracket")
            dialog.turn_var.set(angle)
            for var, value in zip(dialog.axis_vars, axis or ()):
                var.set(value)
            with patch("g4cadui.messagebox.showerror") as said:
                dialog._import()
            return dialog.result, said

        result, _said = imported("0")
        self.assertNotIn("rotation", result[0])
        result, _said = imported("90")
        self.assertEqual(result[0]["rotation"], {"axis": [0.0, 0.0, 1.0], "angle": 90.0})
        result, said = imported("30", ("0", "0", "0"))
        self.assertIsNone(result)
        self.assertIn("give it a direction", said.call_args[0][1])

    def slab(self, name, x, y, z):
        import gmsh
        path = os.path.join(self.folder, name)
        gmsh.initialize()
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
            gmsh.model.add(name)
            gmsh.model.occ.addBox(0, 0, 0, x, y, z)
            gmsh.model.occ.synchronize()
            g4cad.write_part(gmsh, path)
        finally:
            gmsh.finalize()
        record, _faces = g4cad.describe(path)
        return record

    def test_where_parts_touch_states_the_face_and_again_once_one_moves(self):
        import tkinter as tk
        import g4spatialpage
        root = self.root
        root.config_data = g4gen.default_config()
        root.logged = []
        root._log_write = lambda text, tag=None: root.logged.append(text)
        workspace = g4spatialpage.SpatialWorkspace(root)
        workspace.build_geometry(tk.Frame(root), with_files=False)
        lower = {"name": "Lower", "shape": "cad", "unit": "m", "mother": "World",
                 "params": self.slab("lower.step", 20, 20, 5),
                 "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "mm", "material": "G4_Fe"}
        upper = {"name": "Upper", "shape": "cad", "unit": "m", "mother": "World",
                 "params": self.slab("upper.step", 20, 20, 10),
                 "pos": {"x": 0, "y": 0, "z": 5}, "pos_unit": "mm", "material": "G4_Fe"}
        workspace.spec.config["volumes"] = [lower, upper]
        self.assertEqual(workspace._where_parts_touch(quiet=True),
                         ["Lower|Upper: stated, the face they share where they stand"])
        (entry,) = workspace.spec.config["interfaces"]
        self.assertAlmostEqual(entry["faces"][0]["area"], 4e-4, delta=1e-15)
        upper["pos"]["x"] = 10          # half of it overhangs now
        self.assertEqual(workspace._where_parts_touch(quiet=True),
                         ["Lower|Upper: stated again, where they now stand"])
        self.assertAlmostEqual(workspace.spec.config["interfaces"][0]["faces"][0]["area"],
                               2e-4, delta=1e-15)
        upper["pos"]["z"] = 6           # lifted clear
        said = workspace._where_parts_touch(quiet=True)
        self.assertEqual(len(said), 1)
        self.assertIn("Lower|Upper: they no longer touch", said[0])
        self.assertEqual(len(workspace.spec.config["interfaces"]), 1)


if __name__ == "__main__":
    loaded = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=1).run(loaded)
    if outcome.wasSuccessful():
        print("\nA FACE IS NAMED FROM THE LIST OR BY POINTING")
    sys.exit(0 if outcome.wasSuccessful() else 1)
