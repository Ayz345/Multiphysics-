"""
Multiphysics cannot be made narrower than its widest step.

    python tests/test_multiphysics_min_size.py

Track S, mend 5 (a defect of main). The flow gives every wide step a card at
least 1120 px wide (g4interview._layout), but the window could be made as
narrow as 1020 px (minsize(1020, 820), the single window's and then
Multiphysics'). Between 1020 and 1119 px the right side of every wide step -
the molecules, the geometry with its preview, the review, the results, the
contract - ran past the window's edge. The window's minimum is now the card's.

The window is opened at its own minimum: a withdrawn window takes only the
first size it is given, so the program's geometry("1200x900") is answered with
the minimum it sets for itself. Nothing is shown on screen.
"""

import os
import sys
import tkinter as tk
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4interview
import multiphysics

STUDY = os.path.join(ROOT, "studies", "13_bioreactor.json")


class TheWindowHoldsItsWidestStep(unittest.TestCase):

    def setUp(self):
        # The minimum the program sets for itself, read from a window that is
        # made and destroyed first.
        probe = multiphysics.MultiphysicsApp()
        probe.withdraw()
        self.minimum = tuple(probe.minsize())
        probe.destroy()

        geometry = tk.Wm.wm_geometry

        def at_minimum(window, spec=None):
            if spec == "1200x900" and isinstance(window, tk.Tk):
                spec = "%dx%d" % self.minimum
            return geometry(window, spec)

        with patch.object(tk.Wm, "wm_geometry", at_minimum), \
                patch.object(tk.Wm, "geometry", at_minimum):
            self.app = multiphysics.MultiphysicsApp()
        self.app.withdraw()
        self.addCleanup(self.app.destroy)
        for kind in ("showerror", "showinfo", "showwarning"):
            p = patch(f"tkinter.messagebox.{kind}")
            p.start()
            self.addCleanup(p.stop)
        with patch.object(g4interview.filedialog, "askopenfilename", return_value=STUDY):
            self.app.interview._open_study()
        self.app.update()

    def right_edge(self, widget):
        x = 0
        w = widget
        while w is not self.app:
            x += w.winfo_x()
            w = w.nametowidget(w.winfo_parent())
        return x + widget.winfo_width()

    def test_the_window_opened_at_its_minimum(self):
        self.assertEqual((self.app.winfo_width(), self.app.winfo_height()), self.minimum)

    def test_every_wide_step_ends_inside_the_window(self):
        flow = self.app.interview
        wide = [s for s in flow._steps() if s.wide]
        self.assertGreaterEqual(len(wide), 3, [s.id for s in wide])
        for step in wide:
            with self.subTest(step=step.id):
                flow.current = step.id
                flow._render()
                self.app.update()
                self.assertGreater(flow.card.winfo_width(), 1)
                self.assertLessEqual(self.right_edge(flow.card), self.app.winfo_width(),
                                     f"{step.id}: the card runs past the window "
                                     f"at {self.minimum[0]} x {self.minimum[1]}")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("THE WINDOW HOLDS ITS WIDEST STEP")
    sys.exit(0 if outcome.wasSuccessful() else 1)
