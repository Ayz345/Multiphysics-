"""
Stage 7b, M5b: shape-first parts and your own materials, in Multiphysics'
window - the project owner's three screens, on M5a's catalog (g4materials) and the
study's one table of named materials (g4regions).

    python tests/test_m5b_materials.py

These hold, on withdrawn windows, with GEANT4APP_CATALOG pointed at a
temporary file (no test reads or writes the person's own catalog):

  1. Add a part: the name is asked first, a ready "Body N" offered; a name
     already held, an empty one or one with '#' is refused inline and nothing
     is added; the new part is drawn as it is typed; Next adds it - its full
     lengths read back as the stored half-lengths - and opens what fills it;
     one Undo takes it back to the same bytes; Cancel adds nothing.
  2. What fills it, from the catalog: your materials on this computer come
     first, then the library; a search narrows both; filling a body names the
     material, the study keeps its own copy (one table entry, the catalog's
     digest), the file holds {"material": name}; the volume's colour is not
     written (Gate's plant) and the 3-D view is tinted with the material's.
  3. Define it yourself: a named material kept in the catalog (by the digest
     rule) and the body filled with it; not kept when unticked; a name the
     catalog holds otherwise is refused, not overwritten; a catalog changed
     on disk since it was read is said with both digests and nothing is
     written; a blank name is a mix of the body's own, as before.
  4. A named material is defined once: an edit of it - its mix, a value
     stated - is the study's table entry, for every body naming it, and saves;
     a library pick or Empty leaves the name; each is one Undo step.
  5. What the catalog holds otherwise is said on the body and never applied:
     a name the catalog lacks offers "Keep it in my catalog"; a catalog entry
     that differs is said both ways, and "Take the catalog's version" is an
     edit with Undo.
  6. The look: a composition bar by mass with every element named in text
     beside its colour, a periodic table lit brighter for more, a number card
     with the backend's tier group AND the tier's own word beside every
     number ("derived" never shown as measured alone), "Nothing read yet" for
     a body no question reads; every colour from theme.py.
  7. No number moves: a study naming no material, opened, its catalog page
     browsed with a catalog full of entries, saves byte-identical.
  8. Through the doors (Gate's ruling 8): a body named, a material put and a
     body filled only by SystemSpec.name_material / put_material and
     Region.set_matter - a name or a table entry refused on reading, filled
     again from the catalog, is refused no more; the window's files hold
     none of the fields those doors keep.
  9. What the real window showed (the drive of 15 Oct; ruling 12): at the
     window's own size, after Next, Define it yourself and a catalog pick,
     FILLED WITH is in the panel's view; the body list names the material a
     body names; step 3's words say what holds now; the status bar counts
     "Geant4 custom materials", never read as your catalog.
 10. Review 1 of the merge (rulings 13, 14): at the window's own size a pick
     brings the card into view; a body whose catalog copy differs is marked
     in the body list and opens at FILLED WITH, the differences and "Take
     the catalog's version" in view.
"""

import json
import os
import shutil
import sys
import tempfile
import tkinter as tk
import unittest
from tkinter import ttk
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4interview
import g4materials
import g4molecule
import g4placement
import g4props
import g4regions
import multiphysics
import theme

STUDY = os.path.join(ROOT, "studies", "13_bioreactor.json")


def fuel_salt(colour="#029897"):
    """The design's Fuel salt, as M5a's entry: LiF 66, BeF2 31, UO2 3 by mole,
    a liquid."""
    mixture = g4molecule.Mixture([("LiF", 66), ("BeF2", 31), ("UO2", 3)])
    mixture.state_phase("liquid")
    return g4materials.entry_of("Fuel salt", mixture.to_dict(True), {}, colour)


class Window(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="m5b_")
        self.addCleanup(lambda: shutil.rmtree(self.folder, ignore_errors=True))
        self.catalog = os.path.join(self.folder, "catalog", "catalog.json")
        env = patch.dict(os.environ, {g4materials.CATALOG_VARIABLE: self.catalog})
        env.start()
        self.addCleanup(env.stop)
        self.app = multiphysics.MultiphysicsApp()
        self.app.withdraw()
        self.addCleanup(self.app.destroy)
        self.said = []
        for kind in ("showerror", "showinfo", "showwarning", "askyesno", "askokcancel",
                     "askyesnocancel", "askretrycancel", "askquestion"):
            p = patch(f"tkinter.messagebox.{kind}",
                      side_effect=lambda *a, _k=kind, **k: self.said.append((_k,) + a) or True)
            p.start()
            self.addCleanup(p.stop)
        self.flow = self.app.interview
        self.ws = self.app.system_workspace

    @property
    def panel(self):
        return self.ws.body_panel

    def open(self, path=STUDY):
        with patch.object(g4interview.filedialog, "askopenfilename", return_value=path):
            self.flow._open_study()
        self.flow.current = "geometry"
        self.flow._render()
        self.app.update()

    def save(self, name):
        out = os.path.join(self.folder, name)
        with patch.object(g4interview.filedialog, "asksaveasfilename", return_value=out):
            self.flow._save_study()
        with open(out, "rb") as fh:
            return fh.read()

    def saved_model(self, name):
        return json.loads(self.save(name).decode("utf-8"))["model"]

    def select(self, name):
        self.assertTrue(self.ws._select_body(name))
        self.app.update()
        self.assertEqual(self.panel.current, name)

    def keep(self, entry):
        """An entry put in the test's catalog, as another window would."""
        catalog = g4materials.read_catalog()
        return g4materials.keep(entry, catalog.digests())

    def names(self):
        return [v["name"] for v in g4placement.described(self.ws.spec.config)]

    @staticmethod
    def walk(widget):
        for child in widget.winfo_children():
            yield child
            yield from Window.walk(child)

    def texts(self, widget, kind=(ttk.Label, ttk.Button, ttk.Checkbutton)):
        return [w.cget("text") for w in self.walk(widget) if isinstance(w, kind)]


# ---------------------------------------------------------------------------
# 1. Add a part: name it, shape it
# ---------------------------------------------------------------------------

class AddAPartNameFirst(Window):

    def test_a_ready_name_is_offered(self):
        self.open()
        self.panel.start_new_part("tube")
        self.assertEqual(self.panel.new_name.get(), "Body 1")
        self.assertEqual(self.panel.new_shape.get(), "tube")
        self.assertIn("A NEW PART", self.texts(self.panel.inner))
        self.assertIn("What do you call it?", self.texts(self.panel.inner))
        self.assertIn("Next: what fills it?", self.texts(self.panel.inner))

    def test_the_ready_name_skips_one_taken(self):
        self.open()
        self.ws._add_body("box")                      # Body 1
        self.panel.start_new_part("box")
        self.assertEqual(self.panel.new_name.get(), "Body 2")

    def test_a_name_held_empty_or_with_a_hash_is_refused_and_nothing_added(self):
        self.open()
        before = json.dumps(self.ws.spec.to_dict(), sort_keys=True)
        self.panel.start_new_part("box")
        for typed, words in (("Jacket", "Jacket is taken."), ("World", "World is taken."),
                             ("  ", "A part needs a name."),
                             ("Pipe#2", "A name holds no '#'")):
            with self.subTest(typed=typed):
                self.panel.new_name.set(typed)
                self.assertIsNone(self.panel.next_part())
                self.assertIn(words, self.panel.messages["new_name"].cget("text"))
                self.assertEqual(json.dumps(self.ws.spec.to_dict(), sort_keys=True), before)
        self.assertEqual(self.panel.undo_stack, [])

    def test_a_length_that_does_not_read_is_refused(self):
        self.open()
        self.panel.start_new_part("tube")
        self.panel.new_name.set("Pipe")
        self.panel.new_lengths["rmax"].set("wide")
        self.assertIsNone(self.panel.next_part())
        self.assertIn("not a number", self.panel.messages["new_size"].cget("text"))
        self.assertNotIn("Pipe", self.names())

    def test_next_adds_it_as_typed_and_opens_what_fills_it(self):
        self.open()
        self.panel.start_new_part("tube")
        self.panel.new_name.set("Pipe")
        self.panel.new_lengths["rmax"].set("4")
        self.panel.new_lengths["rmin"].set("3")
        self.panel.new_lengths["half_z"].set("80")            # shown as the full length
        self.panel.new_pos["z"].set("12.5")
        self.panel.new_mother.set("Jacket")
        self.assertEqual(self.panel.next_part(), "Pipe")
        (volume,) = [v for v in g4placement.described(self.ws.spec.config)
                     if v["name"] == "Pipe"]
        self.assertEqual(volume["shape"], "tube")
        self.assertEqual(volume["params"], {"rmin": 3.0, "rmax": 4.0, "half_z": 40.0})
        self.assertEqual(volume["pos"], {"x": 0.0, "y": 0.0, "z": 12.5})
        self.assertEqual(volume["mother"], "Jacket")
        self.assertEqual(volume["material"], "G4_Galactic")
        self.assertIsNone(self.ws.spec.regions["Pipe"].mixture)
        self.assertEqual(self.panel.current, "Pipe")
        self.assertEqual(self.panel.fill_mode, "library")
        self.assertEqual(len(self.panel.undo_stack), 1)

    def test_one_undo_takes_the_part_back_to_the_same_bytes(self):
        self.open()
        plain = self.save("plain.json")
        self.panel.start_new_part("sphere")
        self.panel.new_name.set("Ball")
        self.assertEqual(self.panel.next_part(), "Ball")
        self.panel.undo()
        self.assertNotIn("Ball", self.names())
        self.assertEqual(self.save("undone.json"), plain)

    def test_cancel_adds_nothing(self):
        self.open()
        plain = self.save("plain.json")
        self.panel.start_new_part("box")
        self.panel.new_name.set("Never")
        self.panel.cancel_new_part()
        self.assertNotIn("Never", self.names())
        self.assertEqual(self.panel.undo_stack, [])
        self.assertEqual(self.save("cancelled.json"), plain)

    def test_the_new_part_is_drawn_as_it_is_typed(self):
        self.open()
        shown = []
        with patch.object(self.ws.geo_preview, "show",
                          side_effect=lambda config, colours=None: shown.append(
                              (config, dict(colours or {})))):
            self.panel.start_new_part("box")
            self.panel.new_name.set("Draft")
            self.panel.new_lengths["half_x"].set("30")
            self.panel.redraw_draft()
        config, colours = shown[-1]
        (draft,) = [v for v in g4placement.described(config) if v["name"] == "Draft"]
        self.assertEqual(draft["params"]["half_x"], 15.0)
        self.assertIn("Draft", colours)
        self.assertNotIn("Draft", self.names(), "the drawing wrote the part")

    def test_the_add_menu_asks_the_name_first(self):
        self.open()
        labels = [self.ws.add_menu.entrycget(i, "label")
                  for i in range(self.ws.add_menu.index("end") + 1)
                  if self.ws.add_menu.type(i) == "command"]
        index = labels.index("Tube")
        before = self.names()
        self.ws.add_menu.invoke(index)
        self.assertEqual(self.names(), before, "the menu added a part before its name")
        self.assertEqual(self.panel.new_shape.get(), "tube")


# ---------------------------------------------------------------------------
# 2. What fills it: from the catalog
# ---------------------------------------------------------------------------

class FromTheCatalog(Window):

    def test_your_materials_come_first_then_the_library(self):
        self.keep(fuel_salt())
        self.open()
        self.select("Jacket")
        self.panel._paint_fill("library")
        self.assertEqual([name for name, _e, _w in self.panel._my_entries], ["Fuel salt"])
        texts = self.texts(self.panel.fill_box)
        self.assertIn("MY MATERIALS · ON THIS COMPUTER", texts)
        self.assertIn("LIBRARY", texts)
        self.assertLess(texts.index("MY MATERIALS · ON THIS COMPUTER"), texts.index("LIBRARY"))
        self.panel.lib_query.set("fuel")
        self.assertEqual([name for name, _e, _w in self.panel._my_entries], ["Fuel salt"])
        self.panel.lib_query.set("stainless")
        self.assertEqual(self.panel._my_entries, [])
        self.assertTrue(self.panel._lib_entries)

    def test_filling_names_it_and_the_study_keeps_its_own_copy(self):
        entry = fuel_salt()
        self.keep(entry)
        self.open()
        self.select("Jacket")
        self.panel._paint_fill("library")
        self.panel.pick_mine("Fuel salt")
        self.assertIn("Fill Jacket with Fuel salt",
                      self.texts(self.panel.fill_box, (ttk.Button,)))
        self.assertTrue(self.panel.fill_with_selected())
        region = self.ws.spec.regions["Jacket"]
        self.assertEqual(region.material_name, "Fuel salt")
        self.assertEqual(self.ws.spec.materials["Fuel salt"]["digest"], entry["digest"])
        model = self.saved_model("filled.json")
        self.assertEqual(model["regions"]["Jacket"]["mixture"], {"material": "Fuel salt"})
        self.assertEqual(list(model["materials"]), ["Fuel salt"])
        self.assertEqual(model["materials"]["Fuel salt"]["digest"], entry["digest"])
        again = g4regions.SystemSpec.from_dict(model)
        self.assertEqual(again.regions["Jacket"].mixture.to_dict(True), entry["mixture"])

    def test_a_filled_bodys_colour_is_not_written_and_its_view_is_tinted(self):
        self.keep(fuel_salt("#bb584d"))
        self.open()
        self.select("Jacket")
        (before,) = [v["color"] for v in g4placement.described(self.ws.spec.config)
                     if v["name"] == "Jacket"]
        self.assertTrue(self.panel.fill_with_named("Fuel salt"))
        (after,) = [v["color"] for v in g4placement.described(self.ws.spec.config)
                    if v["name"] == "Jacket"]
        self.assertEqual(after, before, "the fill wrote the volume's colour")
        self.ws._select_body("Broth")
        self.app.update()
        shown = []
        with patch.object(self.ws.geo_preview, "show",
                          side_effect=lambda config, colours=None: shown.append(dict(colours or {}))):
            self.ws._draw_geometry()
        r, g, b = (int("bb584d"[i:i + 2], 16) / 255 for i in (0, 2, 4))
        tint = [float(x) for x in shown[-1]["Jacket"].split()]
        self.assertEqual([round(x, 4) for x in tint[:3]], [round(r, 4), round(g, 4), round(b, 4)])

    def test_undo_after_a_fill_is_the_same_bytes(self):
        self.keep(fuel_salt())
        self.open()
        plain = self.save("plain.json")
        self.select("Jacket")
        self.assertTrue(self.panel.fill_with_named("Fuel salt"))
        self.panel.undo()
        self.assertIsNone(self.ws.spec.regions["Jacket"].material_name)
        self.assertEqual(self.save("undone.json"), plain)

    def test_two_bodies_one_material_one_entry(self):
        self.keep(fuel_salt())
        self.open()
        for body in ("Jacket", "Broth"):
            self.select(body)
            self.assertTrue(self.panel.fill_with_named("Fuel salt"))
        model = self.saved_model("both.json")
        self.assertEqual(list(model["materials"]), ["Fuel salt"])
        self.assertEqual({b: model["regions"][b]["mixture"] for b in ("Jacket", "Broth")},
                         {"Jacket": {"material": "Fuel salt"},
                          "Broth": {"material": "Fuel salt"}})
        self.select("Broth")
        self.assertIn("Fuel salt fills Jacket and Broth: a change to it changes both.",
                      self.texts(self.panel.fill_box))


# ---------------------------------------------------------------------------
# 3. Define it yourself
# ---------------------------------------------------------------------------

class DefineItYourself(Window):

    def define(self, name, keep=True, phase="liquid"):
        self.panel.start_mix(fresh=True)
        self.assertTrue(self.panel.mix_keep.get(), "keep is ticked for a new material")
        self.panel.mix_name.set(name)
        rows = (("LiF", "66"), ("BeF2", "31"), ("UO2", "3"))
        while len(self.panel._mix_rows) < len(rows):
            self.panel._add_mix_row()
        for (n, a), (nv, av) in zip(rows, self.panel._mix_rows):
            nv.set(n)
            av.set(a)
        self.panel.mix_basis.set("mole")
        self.panel.mix_phase.set(phase)
        self.panel.mix_keep.set(keep)

    def test_kept_in_the_catalog_by_the_digest_rule_and_the_body_filled(self):
        self.open()
        self.select("Jacket")
        self.define("Fuel salt")
        self.assertIn("Save to my catalog and fill Jacket",
                      self.texts(self.panel.fill_box, (ttk.Button,)))
        self.assertTrue(self.panel.apply_mix())
        catalog = g4materials.read_catalog()
        entry = catalog.entries["Fuel salt"]
        self.assertEqual(entry["digest"], g4materials.digest(
            "Fuel salt", entry["mixture"], entry["molecules"]))
        self.assertEqual(entry["mixture"]["phase"]["value"], "liquid")
        self.assertEqual(self.ws.spec.regions["Jacket"].material_name, "Fuel salt")
        self.assertEqual(self.ws.spec.materials["Fuel salt"]["digest"], entry["digest"])
        self.assertEqual(self.ws.spec.regions["Jacket"].mixture.phase, "liquid")

    def test_not_kept_when_unticked(self):
        self.open()
        self.select("Jacket")
        self.define("Fuel salt", keep=False)
        self.assertIn("Fill Jacket with it", self.texts(self.panel.fill_box, (ttk.Button,)))
        self.assertTrue(self.panel.apply_mix())
        self.assertFalse(os.path.exists(self.catalog))
        self.assertEqual(self.ws.spec.regions["Jacket"].material_name, "Fuel salt")
        self.assertIn("Fuel salt", self.saved_model("study_only.json")["materials"])

    def test_a_name_the_catalog_holds_otherwise_is_refused_not_overwritten(self):
        other = g4materials.entry_of(
            "Fuel salt", g4molecule.Mixture([("Water", 1)]).to_dict(True), {})
        self.keep(other)
        self.open()
        self.select("Jacket")
        self.define("Fuel salt")
        self.assertFalse(self.panel.apply_mix())
        self.assertIn("Fuel salt is already in your catalog",
                      self.panel.messages["mix"].cget("text"))
        self.assertEqual(g4materials.read_catalog().entries["Fuel salt"]["digest"],
                         other["digest"])
        self.assertIsNone(self.ws.spec.regions["Jacket"].material_name)

    def test_a_catalog_changed_since_it_was_read_is_said_and_nothing_written(self):
        self.open()
        self.select("Jacket")
        self.define("Fuel salt")
        plain = json.dumps(self.ws.spec.to_dict(), sort_keys=True)
        # another window keeps a Fuel salt of its own meanwhile
        self.keep(g4materials.entry_of(
            "Fuel salt", g4molecule.Mixture([("Water", 1)]).to_dict(True), {}))
        self.assertFalse(self.panel.apply_mix())
        text = self.panel.messages["mix"].cget("text")
        self.assertIn("changed in the catalog since it was read", text)
        self.assertEqual(json.dumps(self.ws.spec.to_dict(), sort_keys=True), plain)
        self.assertEqual(self.panel.undo_stack, [])

    def test_a_blank_name_is_a_mix_of_the_bodys_own(self):
        self.open()
        self.select("Jacket")
        self.define("", keep=True)
        self.assertTrue(self.panel.apply_mix())
        self.assertFalse(os.path.exists(self.catalog))
        self.assertIsNone(self.ws.spec.regions["Jacket"].material_name)
        self.assertNotIn("materials", self.saved_model("own.json"))

    def test_what_is_typed_is_drawn_as_it_reads(self):
        self.open()
        self.select("Jacket")
        self.define("Fuel salt")
        preview = self.panel.preview()
        self.assertEqual([s["symbol"] for s in preview["segments"]],
                         ["F", "U", "Li", "Be", "O"])
        self.assertIn("F 61.0%", [s["text"] for s in preview["segments"]])
        self.panel._mix_rows[0][1].set("sixty")
        self.assertIsNone(self.panel.preview()["segments"])
        self.assertIn("does not read", self.panel.preview()["why"])

    def test_the_copy_sentence_is_shown(self):
        self.open()
        self.select("Jacket")
        self.define("Fuel salt")
        texts = self.texts(self.panel.fill_box)
        self.assertIn("Keep it in my catalog, on this computer, for every study.", texts)
        self.assertIn("This study keeps its own copy: a later change in the catalog is "
                      "said here, never applied.", texts)


# ---------------------------------------------------------------------------
# 4. A named material is defined once
# ---------------------------------------------------------------------------

class DefinedOnce(Window):

    def setUp(self):
        super().setUp()
        self.keep(fuel_salt())
        self.open()
        for body in ("Jacket", "Broth"):
            self.select(body)
            self.assertTrue(self.panel.fill_with_named("Fuel salt"))

    def test_an_edit_of_its_mix_is_the_tables_for_every_body(self):
        self.select("Jacket")
        self.panel.start_mix()
        self.assertEqual(self.panel.mix_name.get(), "Fuel salt")
        self.panel.mix_density.set("3.3")
        self.panel.mix_keep.set(False)
        self.assertTrue(self.panel.apply_mix())
        entry = self.ws.spec.materials["Fuel salt"]
        self.assertEqual(entry["mixture"]["density"], 3.3)
        for body in ("Jacket", "Broth"):
            self.assertEqual(self.ws.spec.regions[body].mixture.density, 3.3)
            self.assertEqual(self.ws.spec.regions[body].material_name, "Fuel salt")
        model = self.saved_model("edited.json")
        self.assertEqual(model["materials"]["Fuel salt"]["mixture"]["density"], 3.3)
        self.assertNotEqual(model["materials"]["Fuel salt"]["digest"],
                            fuel_salt()["digest"])

    def test_a_value_stated_is_the_tables_and_saves(self):
        self.select("Broth")
        self.panel.state_name.set("conductivity")
        self.panel.state_value.set("1.1")
        self.assertTrue(self.panel.state_property())
        for body in ("Jacket", "Broth"):
            self.assertEqual(self.ws.spec.regions[body].mixture.stated["conductivity"][0], 1.1)
        model = self.saved_model("stated.json")
        self.assertEqual(model["materials"]["Fuel salt"]["mixture"]["stated"]
                         ["conductivity"]["value"], 1.1)
        self.panel.undo()
        self.assertNotIn("conductivity", self.ws.spec.regions["Jacket"].mixture.stated)

    def test_a_library_pick_leaves_the_name(self):
        self.select("Jacket")
        self.panel._paint_fill("library")
        self.panel.lib_query.set("Light water")
        names = [getattr(e, "name", None) for e in self.panel._lib_entries]
        self.panel.lib_list.selection_clear(0, "end")
        self.panel.lib_list.selection_set(names.index("Light water"))
        self.panel._show_library_entry()
        self.assertTrue(self.panel.fill_with_selected())
        self.assertIsNone(self.ws.spec.regions["Jacket"].material_name)
        model = self.saved_model("picked.json")
        self.assertEqual(model["regions"]["Broth"]["mixture"], {"material": "Fuel salt"})
        self.assertIn("components", model["regions"]["Jacket"]["mixture"])

    def test_empty_leaves_the_name_and_saves(self):
        self.select("Jacket")
        self.assertTrue(self.panel.empty())
        model = self.saved_model("emptied.json")
        self.assertIsNone(model["regions"]["Jacket"]["mixture"])

    def test_a_material_no_body_names_any_more_is_not_written(self):
        for body in ("Jacket", "Broth"):
            self.select(body)
            self.assertTrue(self.panel.empty())
        self.assertNotIn("materials", self.saved_model("none.json"))


# ---------------------------------------------------------------------------
# 5. Said, never applied
# ---------------------------------------------------------------------------

class SaidNeverApplied(Window):

    def filled_study(self, entry):
        """A study whose Jacket names `entry`, saved and opened again."""
        self.keep(entry)
        self.open()
        self.select("Jacket")
        self.assertTrue(self.panel.fill_with_named(entry["name"]))
        path = os.path.join(self.folder, "named.json")
        self.save("named.json")
        return path

    def test_a_name_the_catalog_lacks_offers_keep_it(self):
        entry = fuel_salt()
        path = self.filled_study(entry)
        os.remove(self.catalog)
        g4materials.keep(g4materials.entry_of(
            "Other", g4molecule.Mixture([("Water", 1)]).to_dict(True), {}), {})
        self.open(path)
        self.select("Jacket")
        texts = " ".join(self.texts(self.panel.fill_box))
        self.assertIn("Fuel salt is not in your materials catalog on this computer", texts)
        self.assertIn("Keep it in my catalog", self.texts(self.panel.fill_box, (ttk.Button,)))
        self.assertTrue(self.panel.keep_in_catalog())
        self.assertEqual(g4materials.read_catalog().entries["Fuel salt"]["digest"],
                         entry["digest"])

    def test_a_catalog_that_differs_is_said_and_taken_only_when_asked(self):
        entry = fuel_salt()
        path = self.filled_study(entry)
        changed = g4molecule.Mixture([("LiF", 66), ("BeF2", 31), ("UO2", 3)], density=3.0)
        changed.state_phase("liquid")
        newer = g4materials.entry_of("Fuel salt", changed.to_dict(True), {})
        g4materials.keep(newer, {"Fuel salt": entry["digest"]})
        self.open(path)
        self.select("Jacket")
        texts = " ".join(self.texts(self.panel.fill_box))
        self.assertIn("mixture.density: None in the study, 3.0 in your catalog", texts)
        self.assertEqual(self.ws.spec.materials["Fuel salt"]["digest"], entry["digest"])
        self.assertTrue(self.panel.take_catalog_version())
        self.assertEqual(self.ws.spec.materials["Fuel salt"]["digest"], newer["digest"])
        self.assertEqual(self.ws.spec.regions["Jacket"].mixture.density, 3.0)
        self.panel.undo()
        self.assertEqual(self.ws.spec.materials["Fuel salt"]["digest"], entry["digest"])


# ---------------------------------------------------------------------------
# 6. The look
# ---------------------------------------------------------------------------

class TheLook(Window):

    def test_the_bar_names_every_element_beside_its_colour(self):
        import g4materialui
        fractions = {"Fe": 0.68, "Cr": 0.17, "Ni": 0.12, "Mo": 0.03}
        segments = g4materialui.bar_segments(fractions, 290)
        self.assertEqual([s["symbol"] for s in segments], ["Fe", "Cr", "Ni", "Mo"])
        self.assertEqual(segments[0]["x0"], 0)
        self.assertEqual(segments[-1]["x1"], 290)
        for s in segments:
            self.assertEqual(s["colour"], theme.ELEMENT_COLOURS[s["symbol"]])
            self.assertTrue(s["text"].startswith(s["symbol"] + " "))
        self.assertEqual(segments[0]["text"], "Fe 68.0%")

    def test_the_table_is_lit_brighter_for_more(self):
        import g4materialui
        cells = g4materialui.table_cells({"F": 0.61, "U": 0.18, "Li": 0.12})
        self.assertEqual(len(cells), 118)
        lit = {c["symbol"]: c["level"] for c in cells if c["lit"]}
        self.assertEqual(set(lit), {"F", "U", "Li"})
        self.assertGreater(lit["F"], lit["U"])
        self.assertGreater(lit["U"], lit["Li"])
        self.assertEqual({(c["row"], c["column"]) for c in cells if c["symbol"] == "U"},
                         {(10, 6)})

    def test_every_element_has_its_colour_in_the_theme(self):
        for symbol in g4molecule.ELEMENTS:
            self.assertRegex(theme.ELEMENT_COLOURS.get(symbol, theme.ELEMENT_UNKNOWN),
                             r"^#[0-9A-F]{6}$")
        import g4viz
        self.assertEqual(list(theme.MATERIAL_SWATCHES), list(g4viz.SERIES))
        self.assertEqual(theme.TIER_BADGES, {"MEASURED": theme.NEUTRAL,
                                             "ESTIMATE": theme.POSITIVE,
                                             "YOURS": theme.BEAM,
                                             "NOT KNOWN": theme.TEXT_MUTED})

    def test_the_number_card_says_the_group_and_the_tiers_own_word(self):
        import g4materialui
        steel = g4molecule.material("316 stainless steel").mixture()
        rows = g4materialui.number_rows(steel, ["conductivity", "melting_point"])
        for row in rows:
            value = g4props.mixture_property(row["name"], steel)
            self.assertEqual(row["group"], g4props.tier_word(value))
            self.assertEqual(row["tier"], value.tier)
        salt = g4materialui.entry_mixture(fuel_salt(), g4molecule.MOLECULES)
        (row,) = g4materialui.number_rows(salt, ["specific_heat"])
        self.assertEqual(row["group"], "ESTIMATE")
        self.assertNotEqual(row["tier"], "")

    def test_a_body_no_question_reads_says_nothing_read_yet(self):
        self.keep(fuel_salt())
        self.open()
        self.select("Jacket")
        self.panel._paint_fill("library")
        self.panel.pick_mine("Fuel salt")
        with patch.object(self.panel, "_used", return_value={}):
            self.panel._show_picked()
            self.assertIn("Nothing read yet: no question of this study reads a property "
                          "of Jacket.", self.texts(self.panel.fill_box))


# ---------------------------------------------------------------------------
# 7. No number moves
# ---------------------------------------------------------------------------

class NoNumberMoves(Window):

    def test_browsing_the_catalog_writes_nothing(self):
        self.keep(fuel_salt())
        self.open()
        plain = self.save("plain.json")
        for body in ("Jacket", "Broth"):
            self.select(body)
            self.panel._paint_fill("library")
            self.panel.pick_mine("Fuel salt")
            self.panel._paint_fill("summary")
            self.panel.start_mix()
            self.assertTrue(self.panel.mix_keep.get() is False)
            self.panel.apply_mix()
            self.panel._paint_fill("summary")
        self.assertEqual(self.panel.undo_stack, [])
        self.assertEqual(self.save("browsed.json"), plain)
        self.assertNotIn(b'"materials"', plain)


# ---------------------------------------------------------------------------
# 8. Through the doors (Gate's ruling 8, on M5a's review 1): the window names,
#    puts and fills a body only by SystemSpec.name_material / put_material and
#    Region.set_matter - never by the fields those doors keep
# ---------------------------------------------------------------------------

WINDOW_FILES = ("g4spatialpage.py", "g4materialui.py")
PRIVATE = ("_material_as_read", "_mixture_refused", "_materials_as_read",
           "_material_refusal", "_table_refusals")


class ThroughTheDoors(Window):

    def named_study(self, change):
        """A study whose Jacket names Fuel salt, saved, `change`d as a file
        another hand wrote could be, and opened again; the catalog holds the
        material as it was."""
        entry = fuel_salt()
        self.keep(entry)
        self.open()
        self.select("Jacket")
        self.assertTrue(self.panel.fill_with_named("Fuel salt"))
        path = os.path.join(self.folder, "named.json")
        self.save("named.json")
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        change(data["model"])
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        self.open(path)
        return entry

    def filled_again(self, entry):
        self.assertTrue(self.ws.spec.material_refusals)
        self.select("Jacket")
        self.assertTrue(self.panel.fill_with_named("Fuel salt"))
        self.assertEqual(self.ws.spec.material_refusals, [])
        region = self.ws.spec.regions["Jacket"]
        self.assertEqual(region.material_name, "Fuel salt")
        self.assertEqual(region.mixture.to_dict(True), entry["mixture"])
        model = self.saved_model("named_again.json")
        self.assertEqual(model["regions"]["Jacket"]["mixture"], {"material": "Fuel salt"})
        self.assertEqual(model["materials"]["Fuel salt"]["digest"], entry["digest"])

    def test_a_body_whose_name_was_refused_on_reading_filled_with_it_is_refused_no_more(self):
        entry = self.named_study(lambda model: model.pop("materials"))
        self.filled_again(entry)

    def test_a_table_entry_refused_on_reading_put_again_is_refused_no_more(self):
        def spoil(model):
            model["materials"]["Fuel salt"]["digest"] = "0" * 64
        entry = self.named_study(spoil)
        self.filled_again(entry)

    def test_the_window_writes_none_of_the_fields_the_doors_keep(self):
        for name in WINDOW_FILES:
            with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
                source = fh.read()
            for field in PRIVATE:
                self.assertFalse(field in source, f"{name} holds {field}")
            self.assertNotRegex(source, r"\.material_name\s*=[^=]", name)
            self.assertNotRegex(source, r"materials\[[^\]]*\]\s*=[^=]", name)
            self.assertNotRegex(source, r"del\s+[\w.]*materials\[", name)

    def test_undo_goes_back_through_the_door(self):
        """Ruling 10: Undo restores the bodies and the table through
        SystemSpec.restore_matter, and writes neither itself."""
        import inspect
        import g4spatialpage
        source = inspect.getsource(g4spatialpage.BodyPanel.undo)
        self.assertIn("spec.restore_matter(", source)
        self.assertNotRegex(source, r"spec\.(materials|regions)\s*=[^=]")
        self.keep(fuel_salt())
        self.open()
        self.select("Jacket")
        self.assertTrue(self.panel.fill_with_named("Fuel salt"))
        with patch.object(self.ws.spec, "restore_matter",
                          wraps=self.ws.spec.restore_matter) as door:
            self.panel.undo()
        self.assertEqual(door.call_count, 1)

    def test_an_undo_of_a_cure_says_again_what_reading_refused(self):
        """Ruling 10's gap, from the window: a table entry refused on reading,
        cured by a fill from your catalog, and the fill undone - every
        refusal reading made is said again, the table's among them."""
        def spoil(model):
            model["materials"]["Fuel salt"]["digest"] = "0" * 64
        self.named_study(spoil)
        before = sorted(self.ws.spec.material_refusals)
        self.assertEqual(len(before), 2)
        self.select("Jacket")
        self.assertTrue(self.panel.fill_with_named("Fuel salt"))
        self.assertEqual(self.ws.spec.material_refusals, [])
        self.panel.undo()
        self.assertEqual(sorted(self.ws.spec.material_refusals), before)


# ---------------------------------------------------------------------------
# 9. What the real window showed (the drive of 15 Oct, m5b/drive/; Gate's
#    ruling 12): at the window's own size what fills a body is in the panel's
#    view when it is asked for; the body list names the material a body
#    names; the step's words say what holds now; the status bar's count is
#    of Geant4's custom materials, not of your catalog
# ---------------------------------------------------------------------------

DRIVEN_SIZE = "1216x939"          # the window's own size, as the drive saw it


class WhatTheDriveShowed(Window):

    def setUp(self):
        super().setUp()
        self.app.geometry(DRIVEN_SIZE)
        self.app.update()

    def fill_in_view(self):
        """The FILLED WITH heading, and the first lines under it, inside the
        panel's view."""
        self.app.update()
        (heading,) = [w for w in self.panel.inner.winfo_children()
                      if isinstance(w, ttk.Label) and w.cget("text") == "FILLED WITH"]
        height = self.panel.inner.winfo_reqheight()
        top, bottom = self.panel.canvas.yview()
        place = heading.winfo_y() / height
        below = (heading.winfo_y() + 120) / height
        self.assertTrue(top <= place and below <= bottom,
                        f"FILLED WITH at {place:.3f} of the panel; the view shows "
                        f"{top:.3f}-{bottom:.3f}")

    def test_next_shows_what_fills_the_new_part(self):
        self.open()
        self.panel.start_new_part("tube")
        self.panel.new_name.set("Pipe")
        self.assertEqual(self.panel.next_part(), "Pipe")
        self.fill_in_view()

    def test_define_it_yourself_is_shown(self):
        self.open()
        self.select("Jacket")
        self.app.update()
        self.panel.canvas.yview_moveto(0)
        self.panel.start_mix(fresh=True)
        self.fill_in_view()

    def test_the_catalog_is_shown(self):
        self.keep(fuel_salt())
        self.open()
        self.select("Jacket")
        self.app.update()
        self.panel.canvas.yview_moveto(0)
        self.panel._paint_fill("library")
        self.fill_in_view()
        # a pick then brings the card into view (review 1, R1: InViewAtTheWindowsSize)

    def test_the_body_list_names_the_material(self):
        self.keep(fuel_salt())
        self.open()
        self.select("Jacket")
        self.assertTrue(self.panel.fill_with_named("Fuel salt"))
        tree = self.ws.geo_tree
        rows = {tree.item(i, "text"): tree.set(i, "contents") for i in tree.get_children()}
        self.assertTrue(rows["Jacket"].startswith("Fuel salt"), rows["Jacket"])
        self.assertFalse(rows["Broth"].startswith("Fuel salt"), rows["Broth"])

    def test_the_step_says_what_holds_now(self):
        self.open()
        hint = self.flow._step("geometry").hint
        self.assertNotIn("rather than a material name", hint)
        self.assertIn("your materials", hint)

    def test_the_status_bar_counts_geant4s_custom_materials(self):
        self.keep(fuel_salt())
        self.open()
        self.select("Jacket")
        self.assertTrue(self.panel.fill_with_named("Fuel salt"))
        self.app._refresh_status()
        status = " ".join(self.app.status_left.cget("text").split())
        self.assertTrue(status.endswith("0 Geant4 custom materials"), status)


# ---------------------------------------------------------------------------
# 10. Review 1 of the merge (Gate's rulings 13 and 14): at the window's own
#     size a pick brings the card into view; a body whose catalog copy
#     differs is marked in the body list and opens at FILLED WITH
# ---------------------------------------------------------------------------

class InViewAtTheWindowsSize(Window):

    def setUp(self):
        super().setUp()
        self.app.geometry(DRIVEN_SIZE)
        self.app.update()

    def in_view(self, widget, below=60):
        """`widget`'s top, and `below` px under it, inside the panel's view."""
        self.app.update()
        inner = self.panel.inner
        height = inner.winfo_reqheight()
        y = widget.winfo_rooty() - inner.winfo_rooty()
        top, bottom = self.panel.canvas.yview()
        self.assertTrue(top <= y / height and (y + below) / height <= bottom,
                        f"{widget.winfo_class()} at {y / height:.3f} of the panel; the "
                        f"view shows {top:.3f}-{bottom:.3f}")

    def heading(self):
        (heading,) = [w for w in self.panel.inner.winfo_children()
                      if isinstance(w, ttk.Label) and w.cget("text") == "FILLED WITH"]
        return heading

    def rows(self):
        tree = self.ws.geo_tree
        return {tree.item(i, "text"): tree.set(i, "contents") for i in tree.get_children()}

    def test_a_pick_brings_the_card_into_view(self):
        self.keep(fuel_salt())
        self.open()
        self.select("Jacket")
        self.panel._paint_fill("library")
        self.panel.pick_mine("Fuel salt")
        self.in_view(self.panel.pick_box, below=120)

    def differing_study(self):
        """A study whose Jacket names Fuel salt, opened again after another
        window changed your catalog's Fuel salt (density 3.0)."""
        entry = fuel_salt()
        self.keep(entry)
        self.open()
        self.select("Jacket")
        self.assertTrue(self.panel.fill_with_named("Fuel salt"))
        self.assertNotIn("differs from your catalog", self.rows()["Jacket"])
        path = os.path.join(self.folder, "named.json")
        self.save("named.json")
        changed = g4molecule.Mixture([("LiF", 66), ("BeF2", 31), ("UO2", 3)], density=3.0)
        changed.state_phase("liquid")
        g4materials.keep(g4materials.entry_of("Fuel salt", changed.to_dict(True), {}),
                         {"Fuel salt": entry["digest"]})
        self.open(path)

    def test_a_body_whose_catalog_copy_differs_is_marked_in_the_list(self):
        self.differing_study()
        rows = self.rows()
        self.assertTrue(rows["Jacket"].startswith("Fuel salt - differs from your catalog"),
                        rows["Jacket"])
        self.assertNotIn("differs", rows["Broth"])

    def test_selecting_it_opens_at_what_fills_it(self):
        self.differing_study()
        self.select("Broth")
        self.select("Jacket")
        self.in_view(self.heading(), below=120)
        texts = " ".join(self.texts(self.panel.fill_box))
        self.assertIn("3.0 in your catalog", texts)
        self.assertIn("Take the catalog's version",
                      self.texts(self.panel.fill_box, (ttk.Button,)))


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nA PART IS NAMED FIRST, AND A MATERIAL IS DEFINED ONCE")
    sys.exit(0 if outcome.wasSuccessful() else 1)
