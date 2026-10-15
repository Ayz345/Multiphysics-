"""
Multiphysics' status bar says what the window holds.

    python tests/test_multiphysics_status.py

Track S, mend 3. The status bar counts the window's volumes, sensitive volumes
and custom materials (the shell's _refresh_status), but in Multiphysics it was
refreshed only when the page was shown - so it said "1 volume ... 0 custom
materials" beside a study of two parts, and beside a materials list holding
one. The single window's Materials page refreshed it after an add; the
Multiphysics list, added by the split, did not. It is now refreshed wherever
Multiphysics changes the configuration: a study opened, the geometry panel's
edits (the custom materials list among them), and the Geant4 settings saved.
"""

import os
import sys
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4interview
import multiphysics

MATERIAL = {"name": "B4C_enriched", "density": 2.52,
            "elements": [{"symbol": "B", "natoms": 4}, {"symbol": "C", "natoms": 1}]}


class TheStatusSaysWhatIsThere(unittest.TestCase):

    def setUp(self):
        self.app = multiphysics.MultiphysicsApp()
        self.app.withdraw()
        self.addCleanup(self.app.destroy)
        for kind in ("showerror", "showinfo"):
            p = patch(f"tkinter.messagebox.{kind}")
            p.start()
            self.addCleanup(p.stop)

    def status(self):
        return " ".join(self.app.status_left.cget("text").split())

    def open_study(self, *parts):
        path = os.path.join(ROOT, *parts)
        with patch.object(g4interview.filedialog, "askopenfilename", return_value=path):
            self.app.interview._open_study()

    def test_a_study_opened_is_counted(self):
        # The wall's two parts, Lower and Upper, are both marked sensitive in the file.
        self.open_study("examples", "engines", "wall_placed_study.json")
        self.assertEqual(self.status(), "2 volumes 2 sensitive 0 Geant4 custom materials")

    def test_a_material_added_in_the_list_is_counted(self):
        listing = []
        with patch.object(self.app, "wait_window", side_effect=listing.append):
            self.app.system_workspace._custom_materials()
        dialog = listing[0]
        self.addCleanup(lambda: dialog.winfo_exists() and dialog.destroy())
        with patch.object(dialog, "wait_window",
                          side_effect=lambda d: (setattr(d, "result", dict(MATERIAL)),
                                                 d.destroy())):
            dialog._add()
        self.assertTrue(self.status().endswith("1 Geant4 custom material"), self.status())

    def test_the_geant4_settings_saved_refresh_it(self):
        self.app.config_data.setdefault("custom_materials", []).append(dict(MATERIAL))
        with patch.object(self.app, "wait_window",
                          side_effect=lambda d: d._on_save()):
            self.app.interview._geant4_settings()
        self.assertTrue(self.status().endswith("1 Geant4 custom material"), self.status())


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nTHE STATUS SAYS WHAT THE WINDOW HOLDS")
    sys.exit(0 if outcome.wasSuccessful() else 1)
