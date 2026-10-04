"""
Custom materials: adding, renaming and deleting one, wherever it is done.

    python tests/test_custom_materials.py

The Geant4 project's Materials page refuses a name already taken, carries a
rename through every volume and the world, and refuses to delete a material
something still uses. Track S characterised that behaviour on the page before
its logic moved into shared helpers (g4dialogs), so the same tests prove the
behaviour moved with the text, and then hold the Multiphysics materials list
to the same answers.

Each case drives the real window, withdrawn. The material dialog is answered
by intercepting the window's wait_window, so the cases do not depend on where
the dialog class lives.
"""

import copy
import os
import sys
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app as radiation_tools


def material(name, density=2.52):
    return {"name": name, "density": density,
            "elements": [{"symbol": "B", "natoms": 4,
                          "isotopes": [{"A": 10, "abundance": 96.0},
                                       {"A": 11, "abundance": 4.0}]},
                         {"symbol": "C", "natoms": 1}]}


class MaterialsPage:
    """The Materials page of Radiation Tools, driven through its own handlers."""

    def __init__(self):
        self.window = radiation_tools.App()
        self.window.withdraw()

    def close(self):
        self.window.destroy()

    @property
    def config(self):
        return self.window.config_data

    def world_material(self):
        return self.window.world_material_var.get()

    def set_world_material(self, name):
        self.window.world_material_var.set(name)

    def select(self, index):
        tree = self.window.mat_tree
        tree.selection_set(() if index is None else (str(index),))

    def add(self):
        self.window._add_mat()

    def edit(self):
        self.window._edit_mat()

    def delete(self):
        self.window._del_mat()

    def listed(self):
        tree = self.window.mat_tree
        return [tree.item(i, "values")[0] for i in tree.get_children()]


class MultiphysicsMaterialsList:
    """Multiphysics' custom materials list (track S, S2b), opened from the
    geometry panel's Materials... button, driven through its own handlers.
    The world's material is the configuration's, as the Geant4 settings
    dialog sets it."""

    def __init__(self):
        import multiphysics
        self.app = multiphysics.MultiphysicsApp()
        self.app.withdraw()
        self.window = None
        with patch.object(self.app, "wait_window",
                          side_effect=lambda d: setattr(self, "window", d)):
            self.app.system_workspace._custom_materials()

    def close(self):
        self.window.destroy()
        self.app.destroy()

    @property
    def config(self):
        return self.app.config_data

    def world_material(self):
        return self.config["world"]["material"]

    def set_world_material(self, name):
        self.config["world"]["material"] = name

    def select(self, index):
        tree = self.window.mat_tree
        tree.selection_set(() if index is None else (str(index),))

    def add(self):
        self.window._add()

    def edit(self):
        self.window._edit()

    def delete(self):
        self.window._delete()

    def listed(self):
        tree = self.window.mat_tree
        return [tree.item(i, "values")[0] for i in tree.get_children()]


class CustomMaterialCases:
    """The cases; a subclass says which surface (make_surface) they drive."""

    def make_surface(self):
        raise NotImplementedError

    def setUp(self):
        self.surface = self.make_surface()
        self.addCleanup(self.surface.close)
        self.answers = []
        original = self.surface.window.wait_window

        def answer(dialog=None):
            # The dialog is up; give it the next answer, as Save or Cancel would.
            if dialog is not None and hasattr(dialog, "result") and self.answers:
                dialog.result = self.answers.pop(0)
                dialog.destroy()
                return None
            return original(dialog)

        patcher = patch.object(self.surface.window, "wait_window", side_effect=answer)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.said = []
        for kind in ("showerror", "showinfo"):
            p = patch(f"tkinter.messagebox.{kind}",
                      side_effect=lambda *a, _k=kind, **k: self.said.append((_k,) + a))
            p.start()
            self.addCleanup(p.stop)
        self.volume = radiation_tools.g4placement.described(self.surface.config)[0]

    def add(self, m):
        self.answers.append(m)
        self.surface.add()

    def test_an_added_material_is_kept_and_listed(self):
        self.add(material("B4C_enriched"))
        names = [m["name"] for m in self.surface.config["custom_materials"]]
        self.assertEqual(names, ["B4C_enriched"])
        self.assertEqual(self.surface.listed(), ["B4C_enriched"])
        self.assertEqual(self.said, [])

    def test_a_name_already_taken_is_refused(self):
        self.add(material("B4C_enriched"))
        before = copy.deepcopy(self.surface.config)
        for taken in ("B4C_enriched", "G4_WATER"):
            with self.subTest(name=taken):
                self.said.clear()
                self.add(material(taken, density=1.0))
                self.assertEqual(self.surface.config, before)
                self.assertEqual([s[:2] for s in self.said],
                                 [("showerror", "Name already used")])

    def test_cancel_changes_nothing(self):
        self.add(material("B4C_enriched"))
        before = copy.deepcopy(self.surface.config)
        self.add(None)
        self.surface.select(0)
        self.answers.append(None)
        self.surface.edit()
        self.assertEqual(self.surface.config, before)

    def test_a_rename_reaches_every_volume_and_the_world(self):
        self.add(material("B4C_enriched"))
        self.volume["material"] = "B4C_enriched"
        self.surface.set_world_material("B4C_enriched")
        self.surface.select(0)
        self.answers.append(material("B4C_96"))
        self.surface.edit()
        self.assertEqual([m["name"] for m in self.surface.config["custom_materials"]],
                         ["B4C_96"])
        self.assertEqual(self.volume["material"], "B4C_96")
        self.assertEqual(self.surface.world_material(), "B4C_96")

    def test_a_rename_to_a_name_already_taken_is_refused(self):
        # A defect of main found by track S: the page let a material be renamed
        # to a custom or NIST name already taken, which add already refused.
        self.add(material("B4C_enriched"))
        self.add(material("B4C_natural", density=2.51))
        self.volume["material"] = "B4C_enriched"
        before = copy.deepcopy(self.surface.config)
        for taken in ("B4C_natural", "G4_WATER"):
            with self.subTest(name=taken):
                self.said.clear()
                self.surface.select(0)
                self.answers.append(material(taken))
                self.surface.edit()
                self.assertEqual(self.surface.config, before)
                self.assertEqual([s[:2] for s in self.said],
                                 [("showerror", "Name already used")])

    def test_a_material_in_use_is_not_deleted(self):
        self.add(material("B4C_enriched"))
        for user in ("volume", "world"):
            with self.subTest(used_by=user):
                self.said.clear()
                self.volume["material"] = "B4C_enriched" if user == "volume" else "G4_WATER"
                self.surface.set_world_material(
                    "B4C_enriched" if user == "world" else "G4_AIR")
                self.surface.select(0)
                self.surface.delete()
                self.assertEqual([m["name"] for m in self.surface.config["custom_materials"]],
                                 ["B4C_enriched"])
                self.assertEqual(self.said[0][:2], ("showerror", "Material in use"))
                self.assertIn(self.volume["name"] if user == "volume" else "World",
                              self.said[0][2])

    def test_an_unused_material_is_deleted(self):
        self.add(material("B4C_enriched"))
        self.surface.select(0)
        self.surface.delete()
        self.assertEqual(self.surface.config["custom_materials"], [])
        self.assertEqual(self.surface.listed(), [])

    def test_edit_and_delete_with_nothing_selected_say_so_and_change_nothing(self):
        self.add(material("B4C_enriched"))
        before = copy.deepcopy(self.surface.config)
        self.surface.select(None)
        self.surface.edit()
        self.surface.delete()
        self.assertEqual(self.surface.config, before)
        self.assertEqual([s[:2] for s in self.said],
                         [("showinfo", "Nothing selected"), ("showinfo", "Nothing selected")])


class TheListKeepsItsGrab(unittest.TestCase):
    """Track S, review 1, S4. The list is modal (grab_set). The material form
    its Add and Edit open takes the grab, and Tk drops it entirely when the
    form closes, so after one Add the main window took clicks while the list
    was open. The list takes it back after each, whatever the form answered."""

    def setUp(self):
        self.surface = MultiphysicsMaterialsList()
        self.addCleanup(self.surface.close)
        for kind in ("showerror", "showinfo", "showwarning"):
            p = patch(f"tkinter.messagebox.{kind}")
            p.start()
            self.addCleanup(p.stop)
        p = patch("tkinter.messagebox.askyesno", return_value=True)
        p.start()
        self.addCleanup(p.stop)

    def answered(self, result):
        def close(dialog):
            dialog.result = result
            dialog.destroy()
        return patch.object(self.surface.window, "wait_window", side_effect=close)

    def test_the_grab_is_the_lists_after_each_button(self):
        window = self.surface.window
        self.assertEqual(window.grab_status(), "local")
        for label, press, answer in (
                ("an add", self.surface.add, material("B4C_enriched")),
                ("a cancelled add", self.surface.add, None),
                ("an edit", lambda: (self.surface.select(0), self.surface.edit()),
                 material("B4C_renamed")),
                ("a delete", lambda: (self.surface.select(0), self.surface.delete()), None)):
            with self.subTest(after=label), self.answered(answer):
                press()
                self.assertEqual(window.grab_status(), "local", label)
        self.assertEqual(self.surface.listed(), [])


class OnTheGeant4MaterialsPage(CustomMaterialCases, unittest.TestCase):
    def make_surface(self):
        return MaterialsPage()


class OnTheMultiphysicsMaterialsList(CustomMaterialCases, unittest.TestCase):
    def make_surface(self):
        return MultiphysicsMaterialsList()


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nA MATERIAL'S NAME IS KEPT, CARRIED AND GUARDED")
    sys.exit(0 if outcome.wasSuccessful() else 1)
