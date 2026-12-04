"""
The body panel: a body edited beside the 3-D view, with no second window.

    python tests/test_body_panel.py

Piece 2, M1 (the project owner's Option A). The panel replaces the two windows Edit
shape and Set contents opened. These hold, on withdrawn windows:

  - opening a study, selecting every body and passing through every field
    without typing writes the same bytes as a plain save, for every shipped
    model file (Gate's C1);
  - every size the panel shows as a full length reads back as the stored
    half-length, exactly, per shape and parameter (C3);
  - no Geant4 material is asked anywhere in the geometry step; a body added
    or emptied is written as G4_Galactic with no mixture;
  - a value that does not read, or that g4gen refuses, changes nothing and is
    said; each kind of edit is undone back to the same bytes (C5);
  - a CAD part is shown, not edited (C2);
  - the review step and the run say which bodies are empty (C6);
  - M2: a material picked from the library in the panel keeps its name and
    measured values through a save and hands them to every engine; an edit
    to its mix or density turns them into estimates and says so; an old file
    equal to a library material is offered its measured values, never
    swapped; every property shown is what the engines are handed, with the
    backend's tier word (C8, C10); a fresh start's Target is water;
  - M2b: a layered shape is made by Multiphysics' own window, which asks no
    Geant4 material: the layers are g4gen's bodies, made empty, added
    selected and undone in one step; an older file's layered body opens,
    shows and saves unchanged.
"""

import glob
import json
import os
import sys
import tempfile
import time
import tkinter as tk
import unittest
from tkinter import ttk
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4domain
import g4gen
import g4interview
import g4materials
import g4molecule
import g4props
import g4study
import g4placement
import g4spatialpage
import multiphysics
import tk_events

STUDY = os.path.join(ROOT, "studies", "13_bioreactor.json")


def model_files():
    out = []
    for path in (sorted(glob.glob(os.path.join(ROOT, "studies", "*.json")))
                 + sorted(glob.glob(os.path.join(ROOT, "examples", "**", "*.json"),
                                    recursive=True))):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        model = data.get("model") if isinstance(data, dict) else None
        if isinstance(model, dict) and isinstance(model.get("geometry"), dict):
            out.append(path)
    return out


class Window(unittest.TestCase):

    def setUp(self):
        # no test reads or writes the person's own catalog (M5b): a temporary one
        holder = tempfile.TemporaryDirectory(prefix="catalog_")
        self.addCleanup(holder.cleanup)
        env = patch.dict(os.environ, {g4materials.CATALOG_VARIABLE:
                                      os.path.join(holder.name, "catalog.json")})
        env.start()
        self.addCleanup(env.stop)
        self.app = multiphysics.MultiphysicsApp()
        self.app.withdraw()
        self.addCleanup(self.app.destroy)
        self.said = []
        # every kind of message box: one maps even when its master is
        # withdrawn (a save says "saved")
        for kind in ("showerror", "showinfo", "showwarning", "askyesno", "askokcancel",
                     "askyesnocancel", "askretrycancel", "askquestion"):
            p = patch(f"tkinter.messagebox.{kind}",
                      side_effect=lambda *a, _k=kind, **k: self.said.append((_k,) + a))
            p.start()
            self.addCleanup(p.stop)
        self.folder = tempfile.mkdtemp(prefix="body_panel_")
        self.addCleanup(lambda: __import__("shutil").rmtree(self.folder, ignore_errors=True))
        self.flow = self.app.interview
        self.ws = self.app.system_workspace

    @property
    def panel(self):
        """Built with the geometry step, the first time it is shown."""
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

    def state(self):
        return json.dumps(self.ws.spec.to_dict(), sort_keys=True)

    def select(self, name):
        self.assertTrue(self.ws._select_body(name))
        self.app.update()
        self.assertEqual(self.panel.current, name)

    def bodies(self):
        tree = self.ws.geo_tree
        return [tree.item(i, "text") for i in tree.get_children()]

    def pass_through(self):
        """Every field of the shown body committed with what it shows - what
        Return or leaving the field does when nothing was typed."""
        for key in ("name", "half_x", "half_y", "half_z", "rmin", "rmax",
                    "pos_x", "pos_y", "pos_z", "temperature"):
            var = getattr(self.panel, f"var_{key}", None)
            if var is not None:
                try:
                    exists = var.get() is not None
                except tk.TclError:
                    exists = False
                if exists:
                    self.panel.commit(key, var.get())
        # what fills it: the mix opened and used as shown, the library opened
        # and left - neither is an edit (piece 2, M2)
        self.panel.start_mix()
        self.panel.apply_mix()
        self.panel._paint_fill("library")
        self.panel._paint_fill("summary")

    def pick(self, name):
        """Fill the shown body from the library entry `name`, as a click does."""
        self.panel._paint_fill("library")
        self.panel.lib_query.set(name)
        entries = [getattr(e, "name", None) for e in self.panel._lib_entries]
        self.assertIn(name, entries)
        self.panel.lib_list.selection_clear(0, "end")
        self.panel.lib_list.selection_set(entries.index(name))
        return self.panel.fill_with_selected()


class OpenSelectSaveChangesNothing(Window):

    def test_every_shipped_model_file(self):
        files = model_files()
        self.assertGreaterEqual(len(files), 50)
        for path in files:
            with self.subTest(file=os.path.relpath(path, ROOT)):
                self.open(path)
                plain = self.save("plain.json")
                for name in self.bodies():
                    self.select(name)
                    self.pass_through()
                self.assertEqual(self.save("selected.json"), plain)
                self.assertEqual(self.panel.undo_stack, [], "an edit was recorded")


class FullLengthsReadBackExactly(Window):

    def test_every_shipped_size_per_shape_and_parameter(self):
        checked = 0
        for path in model_files():
            with open(path, encoding="utf-8") as fh:
                geometry = json.load(fh)["model"]["geometry"]
            for volume in g4placement.described(geometry):
                for key, _label, factor in g4spatialpage.BodyPanel.LENGTHS.get(
                        volume.get("shape"), ()):
                    if key not in volume.get("params", {}):
                        continue
                    stored = float(volume["params"][key])
                    shown = g4spatialpage.shown_length(stored, factor)
                    with self.subTest(file=os.path.basename(path), body=volume["name"], key=key):
                        self.assertEqual(float(shown) / factor, stored)
                    checked += 1
        self.assertGreater(checked, 50)

    def test_what_is_shown_per_parameter(self):
        self.open()
        for name in self.bodies():
            self.select(name)
            _i, volume, _p = self.panel._target()
            for key, _label, factor in self.panel.LENGTHS[volume["shape"]]:
                with self.subTest(body=name, key=key):
                    self.assertEqual(float(getattr(self.panel, f"var_{key}").get()),
                                     float(volume["params"][key]) * factor)
        self.assertEqual([f for _k, _l, f in self.panel.LENGTHS["box"]], [2.0, 2.0, 2.0])
        self.assertEqual({k: f for k, _l, f in self.panel.LENGTHS["tube"]},
                         {"rmax": 1.0, "rmin": 1.0, "half_z": 2.0})
        self.assertEqual({k: f for k, _l, f in self.panel.LENGTHS["sphere"]},
                         {"rmax": 1.0, "rmin": 1.0})


class NoGeant4MaterialIsAsked(Window):

    def test_the_geometry_step_has_no_material_control(self):
        self.open()
        for name in self.bodies():
            self.select(name)
        step = self.ws.geo_tree.master.master

        def walk(widget):
            for child in widget.winfo_children():
                yield child
                yield from walk(child)
        for widget in walk(step):
            if isinstance(widget, ttk.Combobox):
                values = list(widget.cget("values"))
                self.assertNotIn("G4_AIR", values)
                self.assertNotIn("G4_WATER", values)
            if isinstance(widget, (ttk.Button, ttk.Label)):
                self.assertNotIn(widget.cget("text"), ("Materials...", "Material:",
                                                       "Edit shape", "Set contents"))

    def test_a_body_added_is_empty_vacuum_and_selected(self):
        self.open()
        name = self.ws._add_body("sphere")
        (volume,) = [v for v in g4placement.described(self.ws.spec.config)
                     if v["name"] == name]
        self.assertEqual(volume["material"], "G4_Galactic")
        self.assertEqual(volume["params"], {"rmin": 0.0, "rmax": 5.0})
        self.assertIsNone(self.ws.spec.regions[name].mixture)
        self.assertEqual(self.panel.current, name)

    def test_empty_it_writes_vacuum_and_no_mixture(self):
        self.open()
        name = self.bodies()[0]
        self.select(name)
        self.assertTrue(self.panel.empty())
        _i, volume, _p = self.panel._target()
        self.assertEqual(volume["material"], "G4_Galactic")
        self.assertIsNone(self.ws.spec.regions[name].mixture)
        self.assertIn("Empty", self.panel.fill_summary.cget("text"))


class AValueThatDoesNotReadChangesNothing(Window):

    def test_each_refusal_is_said_and_changes_nothing(self):
        self.open()
        names = self.bodies()
        self.select(names[0])
        start = self.state()
        for key, value, words in (
                ("name", "  ", "needs a name"),
                ("name", "A#1", "no '#'"),
                ("name", names[1], "is taken"),
                ("rmax", "abc", "not a number"),
                ("rmax", "0", "above 0"),
                ("rmin", "-1", "below 0"),
                ("half_z", "-2", "above 0"),
                ("pos_x", "left", "not a number"),
                ("temperature", "-5", "above 0 K")):
            with self.subTest(key=key, value=value):
                self.assertFalse(self.panel.commit(key, value))
                shown = " ".join(label.cget("text") for label in self.panel.messages.values())
                self.assertIn(words, shown)
                self.assertEqual(self.state(), start)
        _i, volume, _p = self.panel._target()
        rmax = float(volume["params"]["rmax"])
        self.assertFalse(self.panel.commit("rmin", repr(rmax)))
        self.assertIn("smaller than the outer", self.panel.messages["size"].cget("text"))
        self.panel.start_mix()
        amount = self.panel._mix_rows[0][1]
        shown = amount.get()
        for typed, words in (("lots", "is not an amount"), ("-3", "above 0"),
                             (repr(float(shown) + 7), "not 100%")):
            with self.subTest(mix=typed):
                amount.set(typed)
                self.assertFalse(self.panel.apply_mix())
                self.assertIn(words, self.panel.messages["mix"].cget("text"))
                self.assertEqual(self.state(), start)
        amount.set(shown)
        self.panel.mix_density.set("dense")
        self.assertFalse(self.panel.apply_mix())
        self.assertIn("not a number", self.panel.messages["mix"].cget("text"))
        self.assertEqual(self.state(), start)

    def test_each_kind_of_edit_is_undone_to_the_same_bytes(self):
        self.open()
        names = self.bodies()
        start = self.state()

        def fill():
            return self.pick("Borated polyethylene (5% B)")

        def mix():
            self.panel.start_mix()
            self.panel._mix_rows[0][0].set("Ethanol")
            return self.panel.apply_mix()

        for label, edit in (
                ("a size", lambda: self.panel.commit("half_z", "33")),
                ("the name", lambda: self.panel.commit("name", "Renamed")),
                ("the shape", lambda: self.panel.commit("shape", "box")),
                ("the unit", lambda: self.panel.commit("unit", "mm")),
                ("inside", lambda: self.panel.commit("mother", "World")
                 if self.panel._target()[1].get("mother") != "World"
                 else self.panel.commit("pos_unit", "m")),
                ("the centre", lambda: self.panel.commit("pos_z", "4.5")),
                ("the temperature", lambda: self.panel.commit("temperature", "350")),
                ("a behaviour", lambda: self.panel.commit(
                    "damage", not self.ws.spec.regions[self.panel.current].damage)),
                ("what fills it", fill),
                ("a mix of your own", mix),
                ("empty it", self.panel.empty),
                ("a body added", lambda: bool(self.ws._add_body("box")))):
            with self.subTest(edit=label):
                self.select(names[-1])
                self.assertTrue(edit(), f"{label} was not applied")
                self.assertNotEqual(self.state(), start)
                self.panel.undo()
                self.assertEqual(self.state(), start)
        self.assertEqual(self.panel.undo_stack, [])

    def test_a_rename_carries_the_bodies_inside_it(self):
        self.open()
        inner = [v for v in g4placement.described(self.ws.spec.config)
                 if v.get("mother") not in (None, "World")]
        self.assertTrue(inner, "this study has a body inside another")
        mother = inner[0]["mother"]
        self.select(mother)
        self.assertTrue(self.panel.commit("name", "Vessel"))
        self.assertEqual(inner[0]["mother"], "Vessel")
        self.assertIn("Vessel", self.bodies())


class ACadPartIsShownNotEdited(Window):

    def test_a_part_body(self):
        self.open(os.path.join(ROOT, "examples", "engines", "wall_placed_study.json"))
        start = self.state()
        for name in self.bodies():
            self.select(name)
            self.assertIsNone(getattr(self.panel, "var_half_x", None))
            said = " ".join(w.cget("text") for w in self.panel.inner.winfo_children()
                            if w.winfo_class() == "TLabel")
            self.assertIn("kept exactly as it is", said)
            self.pass_through()
        self.assertEqual(self.state(), start)


class AnEmptyBodyIsSaid(Window):

    def test_the_review_step_and_the_run_name_the_empty_bodies(self):
        self.open()
        name = "Jacket"         # in the world: Broth sits inside a filled body
        self.select(name)
        self.panel.empty()
        line = self.flow._empty_line()
        self.assertIn(f"Empty: {name}.", line)
        self.assertIn("Nothing is worked out inside them", line)
        self.assertIn(f"Geant4 transports through {name} as vacuum.", line)
        self.flow.current = "review"
        self.flow._render()
        self.assertEqual(self.flow.empty_line.cget("text"), line)
        with patch.object(g4interview.RunDialog, "_work", lambda self: None), \
                patch.object(g4interview.RunDialog, "after", lambda self, *a: None):
            said = [line]
            run = g4interview.RunDialog(self.app, self.flow.plan(rebuild=True), said=said)
        run.withdraw()
        self.addCleanup(run.destroy)
        self.assertIn(line, run.log.get("1.0", "end"))

    def test_a_body_with_an_older_material_and_no_fill_is_said_as_that(self):
        self.open()
        name = self.bodies()[-1]
        self.ws.spec.regions[name].mixture = None
        self.assertIn(f"Geant4 transports {name} as ", self.flow._empty_line())

    def test_an_empty_body_inside_a_filled_one_is_a_cavity_and_said_plainly(self):
        # Stage 7b's cut (696ff03): an empty child is a cavity of its mother,
        # as Geant4 has it, so nothing is worked out in its space - the words
        # 80ef90b gave it ("But Jacket's heat and matter are worked out over
        # Broth's space too") are no longer true, and go.
        self.open()
        self.select("Broth")                 # inside Jacket, which is filled
        self.panel.empty()
        line = self.flow._empty_line()
        self.assertIn("Empty: Broth. Nothing is worked out inside them", line)
        self.assertIn("Geant4 transports through Broth as vacuum.", line)
        self.assertNotIn("But ", line)
        self.assertNotIn("Jacket", line)

    def test_an_empty_body_at_the_top_keeps_the_plain_words(self):
        self.open()
        self.select("Jacket")                # in the world; Broth inside stays filled
        self.panel.empty()
        line = self.flow._empty_line()
        self.assertIn("Empty: Jacket. Nothing is worked out inside them", line)
        self.assertNotIn("But ", line)


class APickedMaterialKeepsWhatWasMeasured(Window):
    """Piece 2, M2: the library in the panel, through g4molecule.picked_mixture."""

    PICK = "Borated polyethylene (5% B)"

    def engine_text(self, region, name):
        """What an engine is handed (g4domain.material_known), as the panel
        writes a value - or "-" where it is handed nothing."""
        value = g4domain.material_known(region, name)
        if value is None:
            return "-"
        found = region.material_property(name)
        return f"{float(found.value):.4g} {found.unit}".strip()

    def test_a_pick_hands_every_engine_its_measured_values_and_a_save_keeps_them(self):
        self.open()
        self.select("Jacket")
        self.assertTrue(self.pick(self.PICK))
        region = self.ws.spec.regions["Jacket"]
        recipe = g4molecule.material(self.PICK)
        self.assertEqual(region.mixture.label, self.PICK)
        used = self.panel._used("Jacket")
        self.assertTrue(used, "13_bioreactor's methods read a property of Jacket")
        self.assertEqual(set(self.panel.shown_properties), set(used))
        for name, value in recipe.properties.items():
            with self.subTest(property=name):
                self.assertEqual(g4domain.material_known(region, name), value)
                if name in used:
                    self.assertEqual(self.panel.shown_properties[name],
                                     (self.engine_text(region, name), "MEASURED"))
        saved = os.path.join(self.folder, "picked.json")
        self.save("picked.json")
        self.open(saved)
        again = self.ws.spec.regions["Jacket"]
        self.assertEqual(again.mixture.label, self.PICK)
        for name, value in recipe.properties.items():
            self.assertEqual(g4domain.material_known(again, name), value)

    def test_an_edit_to_the_mix_turns_them_into_estimates_and_says_so(self):
        self.open()
        self.select("Jacket")
        self.pick(self.PICK)
        self.panel.start_mix()
        rows = {n.get(): a for n, a in self.panel._mix_rows}
        self.assertEqual(self.panel.mix_basis.get(), "mass")
        first, second = list(rows)
        rows[first].set("90")
        rows[second].set("10")
        self.assertTrue(self.panel.apply_mix())
        region = self.ws.spec.regions["Jacket"]
        self.assertIsNone(region.mixture.label)
        said = " ".join(w.cget("text") for w in self.panel.fill_box.winfo_children()
                        if w.winfo_class() == "TLabel")
        self.assertIn(f"Edited from {self.PICK}", said)
        self.assertIn("estimates", said)
        for name, (text, word) in self.panel.shown_properties.items():
            with self.subTest(property=name):
                self.assertEqual(text, self.engine_text(region, name))
                self.assertIn(word, ("ESTIMATE", "NOT KNOWN"))

    def test_an_edit_to_the_density_alone_is_an_edit_too(self):
        self.open()
        self.select("Jacket")
        self.pick(self.PICK)
        self.panel.start_mix()
        self.panel.mix_density.set("1.2")
        self.assertTrue(self.panel.apply_mix())
        self.assertIsNone(self.ws.spec.regions["Jacket"].mixture.label)
        self.assertIn("Edited from", " ".join(
            w.cget("text") for w in self.panel.fill_box.winfo_children()
            if w.winfo_class() == "TLabel"))

    def test_the_library_has_every_category_and_the_studys_own_substances(self):
        self.open()
        self.select("Jacket")
        self.panel._paint_fill("library")
        combo = [w for w in self.panel.fill_box.winfo_children()
                 if isinstance(w, ttk.Combobox)][0]
        self.assertEqual(list(combo.cget("values")),
                         ["All"] + list(g4molecule.material_categories())
                         + ["My substances"])
        self.panel.lib_query.set("bor")
        names = [e.name for e in self.panel._lib_entries]
        self.assertIn("Boron carbide, natural", names)
        self.assertIn(self.PICK, names)
        self.panel.lib_query.set("")
        self.panel.lib_category.set("My substances")
        self.panel._refresh_library()
        self.assertEqual([e.name for e in self.panel._lib_entries],
                         sorted(self.ws.spec.molecules))


class AnOldFileIsOfferedNotSwapped(Window):
    """Gate's C10: a body that IS a library material its file kept no name for."""

    def test_the_offer_changes_nothing_until_it_is_taken_and_is_undone(self):
        # 02 as its file was before M0b's re-make, with no material's name.
        import shutil
        folder = tempfile.mkdtemp(prefix="old_02_")
        self.addCleanup(shutil.rmtree, folder, True)
        old = os.path.join(folder, "02_fusion.json")
        made = g4study.Study.load(os.path.join(ROOT, "studies", "02_fusion.json"))
        made.save(old, made.spec(), measured=False)
        self.open(old)
        start = self.state()
        self.select("Breeder")
        recipe = g4molecule.material("FLiBe (Li-7)")
        self.assertIsNone(self.ws.spec.regions["Breeder"].mixture.label)
        self.assertLessEqual(set(recipe.properties), set(self.panel.shown_properties))
        said = " ".join(w.cget("text") for w in self.panel.fill_box.winfo_children()
                        if w.winfo_class() == "TLabel")
        self.assertIn("exactly the library's FLiBe (Li-7)", said)
        self.assertEqual(self.state(), start)
        self.panel.keep_as_file()
        self.assertEqual(self.state(), start)
        self.assertEqual(set(self.panel.shown_properties), set(self.panel._used("Breeder")))
        self.assertEqual(self.panel.undo_stack, [])
        self.panel._kept_as_file.clear()
        self.panel._paint_fill("summary")
        self.assertTrue(self.panel.use_measured(recipe))
        region = self.ws.spec.regions["Breeder"]
        self.assertEqual(region.mixture.label, "FLiBe (Li-7)")
        for name, value in recipe.properties.items():
            self.assertEqual(g4domain.material_known(region, name), value)
        self.panel.undo()
        self.assertEqual(self.state(), start)


class WhatIsShownIsWhatTheEngineGets(Window):
    """Gate's C8, over every shipped study: each property the panel shows, with
    its value as the engines are handed it and the backend's tier word."""

    def test_every_body_of_every_shipped_study(self):
        checked = 0
        for path in sorted(glob.glob(os.path.join(ROOT, "studies", "*.json"))):
            self.open(path)
            for name in self.bodies():
                self.select(name)
                region = self.ws.spec.regions.get(name)
                used = {k for k in g4study.properties_used(self.flow.study, self.ws.spec)
                        .get(name, {}) if k in g4props.PROPERTIES}
                if region is not None and region.mixture is not None:
                    # B1: every property the study reads of the body is shown
                    with self.subTest(study=os.path.basename(path), body=name, used=True):
                        self.assertLessEqual(used, set(self.panel.shown_properties))
                for prop, (text, word) in self.panel.shown_properties.items():
                    with self.subTest(study=os.path.basename(path), body=name, prop=prop):
                        self.assertEqual(text, APickedMaterialKeepsWhatWasMeasured.engine_text(
                            self, region, prop))
                        self.assertEqual(word, g4props.tier_word(
                            region.material_property(prop)))
                    checked += 1
        self.assertGreater(checked, 0)


class AValueStatedIsYours(Window):
    """M0c's B2 (Mixture.state): a value a person states wins, reads as YOURS
    (g4props.tier_word), is kept through a save, and is taken back."""

    def test_state_save_take_back_and_undo(self):
        self.open()
        self.select("Jacket")
        self.pick(APickedMaterialKeepsWhatWasMeasured.PICK)
        name = next(iter(self.panel._used("Jacket")))
        start = self.state()
        self.panel.state_name.set(name)
        self.panel.state_value.set("abc")
        self.assertFalse(self.panel.state_property())
        self.assertIn("not a number", self.panel.messages["state"].cget("text"))
        self.assertEqual(self.state(), start)
        self.panel.state_value.set("2.5")
        self.assertTrue(self.panel.state_property())
        region = self.ws.spec.regions["Jacket"]
        self.assertEqual(g4domain.material_known(region, name), 2.5)
        self.assertEqual(self.panel.shown_properties[name][1], "YOURS")
        self.save("stated.json")
        self.open(os.path.join(self.folder, "stated.json"))
        self.select("Jacket")
        again = self.ws.spec.regions["Jacket"]
        self.assertEqual(g4domain.material_known(again, name), 2.5)
        self.assertEqual(self.panel.shown_properties[name][1], "YOURS")
        self.panel.state_name.set(name)
        self.assertTrue(self.panel.take_back())
        self.assertNotEqual(self.panel.shown_properties[name][1], "YOURS")
        self.panel.undo()
        self.assertEqual(self.panel.shown_properties[name][1], "YOURS")

    def test_the_word_is_the_backends(self):
        value = g4molecule.material("Light water").mixture()
        for prop in g4props.PROPERTIES:
            found = g4props.mixture_property(prop, value)
            self.assertEqual(g4spatialpage.BodyPanel.source_word(found),
                             g4props.tier_word(found))


class WhatWasStatedIsKeptOrSaid(Window):
    """Review 12, N4: a new mixture put in a body carried neither its stated
    phase (M0b) nor its stated values (M0c) - 01's Core, liquid by its stated
    phase, read solid after a density edit, and nothing said. A mix edit
    keeps them and says so; another material picked from the library drops
    them and names each one - and so does taking a material's measured
    values, which are what the button says they are (Gate's G1)."""

    MSR = os.path.join(ROOT, "studies", "01_msr.json")

    def core_with_a_stated_value(self):
        self.open(self.MSR)
        self.select("Core")
        self.panel.state_name.set("conductivity")
        self.panel.state_value.set("1.5")
        self.assertTrue(self.panel.state_property())
        mixture = self.ws.spec.regions["Core"].mixture
        self.assertEqual(mixture.stated_phase[0], "liquid")
        return dict(mixture.stated), mixture.stated_phase

    def note(self):
        return self.panel._notes.get("Core") or ""

    def test_a_mix_edit_keeps_the_stated_phase_and_values_and_says_so(self):
        stated, phase = self.core_with_a_stated_value()
        before = self.state()
        self.panel.start_mix()
        self.panel.mix_density.set("3.3")
        self.assertTrue(self.panel.apply_mix())
        mixture = self.ws.spec.regions["Core"].mixture
        self.assertEqual(mixture.density, 3.3)
        self.assertEqual(mixture.dominant_phase(), "liquid")
        self.assertEqual(mixture.stated_phase, phase)
        self.assertEqual(mixture.stated, stated)
        self.assertEqual(self.panel.shown_properties["conductivity"][1], "YOURS")
        self.assertIn("phase liquid", self.note())
        self.assertIn("conductivity 1.5", self.note())
        self.panel.undo()
        self.assertEqual(self.state(), before)

    def test_taking_the_measured_values_drops_them_by_name(self):
        import shutil
        folder = tempfile.mkdtemp(prefix="old_02_")
        self.addCleanup(shutil.rmtree, folder, True)
        old = os.path.join(folder, "02_fusion.json")
        made = g4study.Study.load(FUSION)
        made.save(old, made.spec(), measured=False)
        self.open(old)
        self.select("Breeder")
        self.panel.state_name.set("conductivity")
        self.panel.state_value.set("1.5")
        self.assertTrue(self.panel.state_property())
        self.ws.spec.regions["Breeder"].mixture.state_phase("solid", "stated by you")
        before = self.state()
        recipe = g4molecule.material("FLiBe (Li-7)")
        self.assertTrue(self.panel.use_measured(recipe))
        region = self.ws.spec.regions["Breeder"]
        mixture = region.mixture
        self.assertEqual(mixture.label, "FLiBe (Li-7)")
        self.assertEqual(mixture.stated, {})
        self.assertIsNone(mixture.stated_phase)
        self.assertEqual(g4domain.material_known(region, "conductivity"),
                         recipe.properties["conductivity"])
        self.assertEqual(mixture.dominant_phase(), recipe.phase)
        note = self.panel._notes.get("Breeder") or ""
        for words in ("phase solid", "conductivity 1.5", "Breeder", "measured values"):
            self.assertIn(words, note)
        self.assertNotIn("Kept", note)
        self.panel.undo()
        self.assertEqual(self.state(), before)

    def test_another_material_picked_drops_them_by_name(self):
        self.core_with_a_stated_value()
        before = self.state()
        self.assertTrue(self.pick(APickedMaterialKeepsWhatWasMeasured.PICK))
        mixture = self.ws.spec.regions["Core"].mixture
        self.assertEqual(mixture.stated, {})
        self.assertIsNone(mixture.stated_phase)
        for words in ("phase liquid", "conductivity 1.5", "Core"):
            self.assertIn(words, self.note())
        self.panel.undo()
        self.assertEqual(self.state(), before)


FUSION = os.path.join(ROOT, "studies", "02_fusion.json")


class AValueTypedStaysWithItsBody(Window):
    """Review 8, H1: a field applies 600 ms after typing stops; a value typed
    for one body and a click on another's row within that time wrote it into
    the second body. It belongs to the body it was typed for: applied there
    when another is shown, never to the one shown next."""

    CASES = (("pos_x", "7"), ("half_x", "20"), ("temperature", "612"))

    def settle(self, ms=900):
        end = time.time() + ms / 1000.0
        while time.time() < end:
            self.app.update()
            time.sleep(0.02)

    def body(self, name):
        return next(v for v in g4placement.described(self.ws.spec.config) if v["name"] == name)

    def held(self, name):
        return (dict(self.body(name)["pos"]), dict(self.body(name)["params"]),
                self.ws.spec.regions[name].temperature)

    def entry_of(self, var):
        def walk(widget):
            for child in widget.winfo_children():
                yield child
                yield from walk(child)
        return next(w for w in walk(self.panel.inner)
                    if isinstance(w, ttk.Entry) and w.cget("textvariable") == str(var))

    def check(self, focus_out):
        for key, typed in self.CASES:
            with self.subTest(key=key, focus_out=focus_out):
                self.open(FUSION)
                self.select("Armour")
                heatsink = self.held("Heatsink")
                var = getattr(self.panel, f"var_{key}")
                entry = self.entry_of(var)
                var.set(typed)                       # typed; applies when typing stops
                if focus_out:
                    tk_events.fire(entry, "<FocusOut>")
                self.select("Heatsink")              # the next row, clicked at once
                self.settle()
                self.assertEqual(self.held("Heatsink"), heatsink,
                                 f"{key} typed for Armour was written into Heatsink")
                armour = self.held("Armour")
                wanted = {"pos_x": armour[0].get("x"), "half_x": armour[1].get("half_x"),
                          "temperature": armour[2]}[key]
                self.assertEqual(wanted, {"pos_x": 7.0, "half_x": 10.0,
                                          "temperature": 612.0}[key],
                                 f"{key} typed for Armour did not reach Armour")
                self.assertEqual(self.panel._pending, {})

    def test_with_no_focus_out_only_the_waiting_commit(self):
        self.check(focus_out=False)

    def test_with_focus_out_first_as_a_click_on_the_row_does(self):
        self.check(focus_out=True)

    def test_undo_takes_back_a_waiting_value_rather_than_applying_it_after(self):
        self.open(FUSION)
        self.select("Armour")
        self.assertTrue(self.panel.commit("temperature", "444"))
        self.panel.var_temperature.set("555")        # waiting
        self.panel.undo()
        self.settle()
        self.assertNotEqual(self.ws.spec.regions["Armour"].temperature, 555.0)
        self.assertEqual(self.panel._pending, {})


class EveryChangeOutsideThePanelIsAnUndoStep(Window):
    """Review 8, H3 (C5): Delete, Import CAD, Import part and Combine are each
    one Undo step of their own; one step back gives the same bytes."""

    def box(self, name):
        return {"name": name, "shape": "box", "unit": "cm", "mother": "World",
                "material": "G4_Galactic", "pos": {"x": 40.0, "y": 0.0, "z": 0.0},
                "pos_unit": "cm", "params": {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0},
                "color": "0.5 0.5 0.5 0.5", "sensitive": False}

    def made(self, **fields):
        class Made:
            def __init__(self, *_a, **_k):
                for key, value in fields.items():
                    setattr(self, key, value)
        return Made

    def test_each_is_a_step_of_its_own(self):
        import g4cadui
        combined = self.box("Joined")
        combined["params"]["boolean"] = {"of": {"name": "Armour"}, "with": [{"name": "Heatsink"}],
                                         "op": "fuse"}
        for label, change in (
                ("delete", lambda: (self.select("Breeder"), self.ws._delete_volume())),
                ("import CAD", lambda: self.with_dialog(
                    g4spatialpage, "MeshImportDialog",
                    self.made(result=[self.box("Mesh body")], source="part.stl"),
                    self.ws._import_mesh)),
                ("import part", lambda: self.with_dialog(
                    g4cadui, "PartDialog",
                    self.made(result=[self.box("Part body")], source="part.step",
                              interfaces=[]), self.ws._import_part)),
                ("combine", lambda: self.with_dialog(
                    g4cadui, "CombineDialog", self.made(result=combined),
                    self.ws._combine))):
            with self.subTest(change=label):
                self.open(FUSION)
                start = self.state()
                self.select("Armour")
                self.assertTrue(self.panel.commit("temperature", "444"))
                edited = self.state()
                change()
                self.app.update()
                self.assertNotEqual(self.state(), edited, f"{label} changed nothing")
                self.panel.undo()
                self.assertEqual(self.state(), edited, f"one Undo after {label}")
                self.panel.undo()
                self.assertEqual(self.state(), start)
                self.assertEqual(self.panel.undo_stack, [])

    def with_dialog(self, module, name, made, call):
        with patch.object(module, name, made), \
                patch.object(self.app, "wait_window", lambda *a: None), \
                patch.object(self.ws, "_name_faces", lambda *a, **k: None):
            call()


class TheOtherButtonsAreUndoStepsToo(Window):
    """Review 10, J2: Movement..., Where parts touch and Name faces changed the
    model and pushed no step, so one Undo after them took back the panel edit
    before them as well. Each is one step of its own, like H3's four doors."""

    PARTS = os.path.join(ROOT, "examples", "engines", "wall_placed_study.json")

    def test_each_is_a_step_of_its_own(self):
        import g4cad
        import g4cadui
        import g4motion

        class Saved:                        # the Movement dialog, saved, shown nowhere
            def __init__(self, _app, region, _spec):
                region.motions = [g4motion.Motion(target="pos.z", expression="0.001*t")]
                self.saved = True

        class Named:                        # the face painter: "under" renamed "base"
            def __init__(self, _app, volume, _fonts):
                self.result = {"base": volume["params"]["faces"]["under"]}
                self.renamed = {"under": "base"}

        moved_face = [{"type": "Plane", "area": 2e-4, "centre": [0.015, 0.01, 0.005],
                       "box": [0.01, 0.0, 0.005, 0.02, 0.02, 0.005]}]
        for label, path, body, change in (
                ("movement", FUSION, "Armour", lambda: self.with_patches(
                    [(g4spatialpage, "MotionDialog", Saved)], self.ws._edit_motion)),
                ("where parts touch", self.PARTS, "Lower", lambda: self.with_patches(
                    [(g4cad, "describe_placed",
                      lambda *_a, **_k: [{"between": ["Lower", "Upper"],
                                          "faces": moved_face}])],
                    self.ws._where_parts_touch)),
                ("name faces", self.PARTS, "Lower", lambda: self.with_patches(
                    [(g4cadui, "FacePainter", Named),
                     (g4cad, "refreshed", lambda params, faces=None: dict(params, faces=faces))],
                    self.ws._name_faces))):
            with self.subTest(change=label):
                self.open(path)
                start = self.state()
                self.select(body)
                self.assertTrue(self.panel.commit("temperature", "444"))
                edited = self.state()
                change()
                self.app.update()
                self.assertNotEqual(self.state(), edited, f"{label} changed nothing")
                self.panel.undo()
                self.assertEqual(self.state(), edited, f"one Undo after {label}")
                self.panel.undo()
                self.assertEqual(self.state(), start)
                self.assertEqual(self.panel.undo_stack, [])

    def test_a_value_waiting_is_applied_to_its_body_first_as_its_own_step(self):
        """The panel's waiting value is applied before the dialog opens - to the
        body it was typed for - so the button's step does not hold it."""
        import g4motion

        class Saved:
            def __init__(self, _app, region, _spec):
                region.motions = [g4motion.Motion(target="pos.z", expression="0.001*t")]
                self.saved = True

        self.open(FUSION)
        start = self.state()
        self.select("Armour")
        self.panel.var_temperature.set("444")          # typed, waiting
        self.with_patches([(g4spatialpage, "MotionDialog", Saved)], self.ws._edit_motion)
        self.app.update()
        self.assertEqual(self.ws.spec.regions["Armour"].temperature, 444.0)
        self.assertEqual(len(self.ws.spec.regions["Armour"].motions), 1)
        self.panel.undo()
        self.assertEqual(self.ws.spec.regions["Armour"].temperature, 444.0)
        self.assertEqual(self.ws.spec.regions["Armour"].motions, [])
        self.panel.undo()
        self.assertEqual(self.state(), start)

    def with_patches(self, patches, call):
        from contextlib import ExitStack
        with ExitStack() as stack:
            for module, name, value in patches:
                stack.enter_context(patch.object(module, name, value))
            stack.enter_context(patch.object(self.app, "wait_window", lambda *a: None))
            call()


class AStatedValueTheBackendRefusesIsSaid(Window):
    """Review 8, H2: a value no material can have is refused by the backend
    (Mixture.state raises g4props.PropertyError, Coder's); the State row says
    the backend's sentence and writes nothing. Planted until Coder's lands."""

    def test_the_sentence_is_shown_and_nothing_written(self):
        self.open()
        self.select("Jacket")
        start = self.state()
        sentence = "a conductivity of -5 W/m/K is not one any material has: it is above 0."

        def refuse(mixture, quantity, value, *a, **k):
            raise g4props.PropertyError(sentence)
        with patch.object(g4molecule.Mixture, "state", refuse):
            self.panel.state_value.set("-5")
            self.assertFalse(self.panel.state_property())
        self.assertEqual(self.panel.messages["state"].cget("text"), sentence)
        self.assertEqual(self.state(), start)
        self.assertEqual(self.panel.undo_stack, [])

class AFreshStartIsFilled(unittest.TestCase):
    """Gate's routing of 6 Oct: a fresh start's Target states its filling."""

    def test_the_target_is_the_librarys_water_and_nothing_is_said_empty(self):
        app = multiphysics.MultiphysicsApp()
        app.withdraw()
        self.addCleanup(app.destroy)
        target = app.system_workspace.spec.regions["Target"]
        self.assertEqual(target.mixture.label, "Light water")
        self.assertEqual(app.interview._empty_line(), "")

class ALayeredShapeAsksNoMaterial(Window):
    """Piece 2, M2b: Multiphysics' own window for concentric layers."""

    def dialog(self):
        made = g4spatialpage.LayersDialog(self.app)
        made.withdraw()
        self.addCleanup(lambda: made.winfo_exists() and made.destroy())
        return made

    def test_the_window_asks_no_material_and_makes_the_makers_bodies_empty(self):
        made = self.dialog()

        def walk(widget):
            for child in widget.winfo_children():
                yield child
                yield from walk(child)
        for widget in walk(made):
            if isinstance(widget, ttk.Combobox):
                self.assertFalse([v for v in widget.cget("values") if str(v).startswith("G4_")])
            if isinstance(widget, (ttk.Label, ttk.Button)):
                self.assertNotIn("aterial", widget.cget("text"))
        made.prefix_var.set("Shield")
        made.shape_var.set("tube")
        made.length_var.set("30")
        made._add_layer()
        made.thickness_vars[0].set("1")
        made.thickness_vars[1].set("2.5")
        made._on_save()
        empty = {"material": "G4_Galactic", "sensitive": False}
        self.assertEqual(made.result, g4gen.make_layered_tube(
            "Shield", [dict(empty, thickness=1.0), dict(empty, thickness=2.5)], 15.0,
            center={"x": 0.0, "y": 0.0, "z": 0.0}, pos_unit="cm", unit="cm"))

    def test_a_value_that_does_not_read_makes_nothing_and_is_said(self):
        for field, value, words in (("prefix", "", "need a name"),
                                    ("thickness", "abc", "not a number"),
                                    ("thickness", "0", "above 0"),
                                    ("length", "-4", "above 0"),
                                    ("prefix", "Shell#", "may not hold '#'")):
            with self.subTest(field=field, value=value):
                made = self.dialog()
                made.shape_var.set("tube")
                {"prefix": made.prefix_var, "thickness": made.thickness_vars[0],
                 "length": made.length_var}[field].set(value)
                made._on_save()
                self.assertIsNone(made.result)
                self.assertIn(words, made.message.cget("text"))

    def test_the_layers_are_added_empty_selected_said_and_undone(self):
        self.open()
        start = self.state()
        result = g4gen.make_layered_sphere(
            "Core", [{"thickness": 1.0, "material": "G4_Galactic"},
                     {"thickness": 2.0, "material": "G4_Galactic"}])

        class Made:
            def __init__(self, _parent):
                self.result = result
        with patch.object(g4spatialpage, "LayersDialog", Made), \
                patch.object(self.app, "wait_window", lambda *a: None):
            names = self.ws._add_layered()
        self.assertEqual(names, ["Core_L1", "Core_L2"])
        for name in names:
            self.assertIsNone(self.ws.spec.regions[name].mixture)
        self.assertEqual(self.panel.current, "Core_L1")
        self.assertIn("Empty: Core_L1, Core_L2.", self.flow._empty_line())
        self.panel.undo()
        self.assertEqual(self.state(), start)

    def test_an_older_files_layered_body_opens_shows_and_saves_unchanged(self):
        # No shipped model file holds one (0 of 51; seven hold hand-written
        # shells, which C1 covers): an older file is made here as the shared
        # LayeredShapeDialog wrote it, a Geant4 material per layer.
        with open(STUDY, encoding="utf-8") as fh:
            data = json.load(fh)
        data["model"]["geometry"]["volumes"] += (
            g4gen.make_layered_sphere("Old", [{"thickness": 1.0, "material": "G4_Fe"},
                                              {"thickness": 0.5, "material": "G4_Pb"}],
                                      center={"x": 30.0, "y": 0.0, "z": 0.0})
            + g4gen.make_layered_tube("Pipe", [{"thickness": 0.3, "material": "G4_Cu"}],
                                      4.0, center={"x": -30.0, "y": 0.0, "z": 0.0}))
        older = os.path.join(self.folder, "older_layers.json")
        with open(older, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        self.open(older)
        plain = self.save("plain.json")
        for name in ("Old_L1", "Old_L2", "Pipe_L1"):
            self.select(name)
            self.assertIn("a material set before fillings were chosen",
                          self.panel.fill_summary.cget("text"))
            self.pass_through()
        self.assertEqual(self.save("selected.json"), plain)
        self.assertEqual(self.panel.undo_stack, [])

if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nA BODY IS EDITED WHERE IT IS SEEN")
    sys.exit(0 if outcome.wasSuccessful() else 1)
