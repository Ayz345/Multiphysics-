"""
The body panel: a body edited beside the 3-D view, with no second window.

    python tests/test_body_panel.py

Piece 2, M1 (Casper's Option A). The panel replaces the two windows Edit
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
  - the review step and the run say which bodies are empty (C6).
"""

import glob
import json
import os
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
import g4placement
import g4spatialpage
import multiphysics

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
        self.app = multiphysics.MultiphysicsApp()
        self.app.withdraw()
        self.addCleanup(self.app.destroy)
        self.said = []
        for kind in ("showerror", "showinfo", "showwarning"):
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
        self.panel.commit_fill()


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
        self.panel.fill_text.delete("1.0", "end")
        self.panel.fill_text.insert("1.0", "Water = lots")
        self.panel._fill_dirty = True
        self.assertFalse(self.panel.commit_fill())
        self.assertIn("is not an amount", self.panel.messages["fill"].cget("text"))
        self.assertEqual(self.state(), start)

    def test_each_kind_of_edit_is_undone_to_the_same_bytes(self):
        self.open()
        names = self.bodies()
        start = self.state()

        def fill():
            self.panel.fill_text.delete("1.0", "end")
            self.panel.fill_text.insert("1.0", "Water = 1")
            self.panel._fill_dirty = True
            return self.panel.commit_fill()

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

    def test_an_empty_body_inside_a_filled_one_is_said_as_that_bodys_space(self):
        # Measured (empty_body_measured.md): meshfem and the system model do
        # not cut a body out of its mother, so the mother's matter is worked
        # out over an empty child's space; Geant4 transports it as vacuum.
        self.open()
        self.select("Broth")                 # inside Jacket, which is filled
        self.panel.empty()
        line = self.flow._empty_line()
        self.assertIn("Empty: Broth.", line)
        self.assertNotIn("Nothing is worked out inside", line)
        self.assertIn("Geant4 transports through Broth as vacuum.", line)
        self.assertIn("But Jacket's heat and matter are worked out over Broth's space "
                      "too: the heat engines and the system model do not cut a body "
                      "out of the one it sits in.", line)

    def test_an_empty_body_at_the_top_keeps_the_plain_words(self):
        self.open()
        self.select("Jacket")                # in the world; Broth inside stays filled
        self.panel.empty()
        line = self.flow._empty_line()
        self.assertIn("Empty: Jacket. Nothing is worked out inside them", line)
        self.assertNotIn("But ", line)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nA BODY IS EDITED WHERE IT IS SEEN")
    sys.exit(0 if outcome.wasSuccessful() else 1)
