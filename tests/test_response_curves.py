"""
NAA's measured detector response curves open.

    python tests/test_response_curves.py

A defect of main found by track S: app.py's _show_response_curves built a
`ResponseCurvePlot` it never imported - the class lives in g4preview - so
"show measured response curves" raised NameError on the NAA Spectrum page
whenever a Geant4 response matrix was loaded. This opens that view on the
real Radiation Tools window, with the response matrix the repository ships.
"""

import os
import sys
import unittest
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app as radiation_tools
import g4preview


class TheResponseCurvesOpen(unittest.TestCase):

    def setUp(self):
        self.app = radiation_tools.App()
        self.app.withdraw()
        self.addCleanup(self.app.destroy)

    def test_the_view_opens_with_the_measured_curves(self):
        self.assertIsNotNone(self.app.g4_detector,
                             "the shipped response_matrix.json was not loaded")
        self.app._show_response_curves()
        windows = [w for w in self.app.winfo_children()
                   if isinstance(w, tk.Toplevel) and w.title() == "Detector response curves"]
        self.assertEqual(len(windows), 1)
        plots = [w for w in windows[0].winfo_children()
                 if isinstance(w, g4preview.ResponseCurvePlot)]
        self.assertEqual(len(plots), 1)
        windows[0].destroy()


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nTHE MEASURED RESPONSE IS SHOWN")
    sys.exit(0 if outcome.wasSuccessful() else 1)
