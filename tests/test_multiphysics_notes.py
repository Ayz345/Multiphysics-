"""
What the System flow says lands where a person can read it.

    python tests/test_multiphysics_notes.py

Before track S the flow's notes - a study opened without a model, a part
imported, Combine leaving bodies out, parts that no longer touch - landed on
the Geant4 and NAA pages' log panels, and a System user could read them only
by going to another workspace's page. Several are said nowhere else (see
C:/dev/split_measurements/S2b_log_notes.md). In Multiphysics they go to the
Notes window, opened from one button on the header that counts what arrived
since it was last opened.
"""

import os
import sys
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import multiphysics


class NotesAreKept(unittest.TestCase):

    def setUp(self):
        self.app = multiphysics.MultiphysicsApp()
        self.app.withdraw()
        self.addCleanup(self.app.destroy)

    def text(self):
        return self.app.notes_log.get("1.0", "end").strip()

    def test_the_notes_window_is_the_one_log_and_starts_hidden(self):
        self.assertEqual(self.app.logs, [self.app.notes_log])
        self.assertEqual(self.app.notes_window.state(), "withdrawn")

    def test_a_note_from_the_flow_is_kept_and_counted(self):
        self.app._log_write("Opened cask.json. It carries no model, so the "
                            "geometry already loaded is what it will run against.")
        self.assertIn("It carries no model", self.text())
        self.assertEqual(self.app.notes_button.cget("text"), "Notes (1)")

    def test_opening_the_window_clears_the_count_and_keeps_the_text(self):
        self.app._log_write("Saved C:/somewhere/model.json", "ok")
        self.app._log_write("Combine: Cell#2 is placed by a rule", None)
        self.assertEqual(self.app.notes_button.cget("text"), "Notes (2)")
        # The window's own calls are patched: no test maps a window on the
        # desktop (track S, review 1, S2). What show_notes asks of the window
        # is checked instead.
        window = self.app.notes_window
        with patch.object(window, "deiconify") as deiconify, \
                patch.object(window, "lift") as lift:
            self.app.show_notes()
        deiconify.assert_called_once_with()
        lift.assert_called_once_with()
        self.assertEqual(window.state(), "withdrawn")
        self.assertEqual(self.app.notes_button.cget("text"), "Notes")
        self.assertIn("Combine: Cell#2", self.text())

    def test_the_geometry_panel_writes_into_the_notes(self):
        # The panel's own Save, not a call of _log_write from here.
        import tempfile
        folder = tempfile.mkdtemp(prefix="track_s_notes_")
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        workspace = self.app.system_workspace
        workspace.path = os.path.join(folder, "model.json")
        workspace._save()
        self.assertIn("Saved " + workspace.path, self.text())
        self.assertEqual(self.app.notes_button.cget("text"), "Notes (1)")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nWHAT THE FLOW SAYS IS KEPT WHERE IT CAN BE READ")
    sys.exit(0 if outcome.wasSuccessful() else 1)
