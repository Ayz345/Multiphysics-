"""
A window is built withdrawn, and only run() shows it.

    python tests/test_built_withdrawn.py

Track S, review 1 (rule 14 of the Frontend brief: no window on the project owner's
desktop without his word). On Windows, setting a window's icon (wm iconbitmap,
early in each program's construction) maps a window that is not withdrawn. So
every test that made a window put it on the desktop for a moment, before its
own withdraw(), and a watch on the desktop saw them (split_measurements/
r1_s2_failing_first_68e9f75.txt). The shell now withdraws the window as its
first act, and run() shows it once it is whole, just before the mainloop.
"""

import ctypes
import os
import sys
import tkinter as tk
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app as radiation_tools
import g4shell
import multiphysics


def on_screen(window):
    """Whether Windows holds the window's frame visible (False off Windows)."""
    try:
        return bool(ctypes.windll.user32.IsWindowVisible(int(window.wm_frame(), 16)))
    except AttributeError:
        return False


class EachProgramIsBuiltWithdrawn(unittest.TestCase):

    def check(self, program):
        window = program()
        self.addCleanup(window.destroy)
        # Read before anything here could withdraw it.
        self.assertEqual(window.state(), "withdrawn", f"{window.title()} was built shown")
        self.assertFalse(on_screen(window), f"{window.title()} is visible on the desktop")
        window.update()
        self.assertFalse(on_screen(window), f"{window.title()} became visible on update")

    def test_multiphysics(self):
        self.check(multiphysics.MultiphysicsApp)

    def test_radiation_tools(self):
        self.check(radiation_tools.App)


class RunShowsTheWindowWhenItIsWhole(unittest.TestCase):

    def test_run_shows_it_just_before_the_mainloop(self):
        calls = []
        with patch.object(g4shell, "check_module_versions", return_value=[]), \
                patch.object(tk.Wm, "deiconify", lambda self: calls.append("deiconify")), \
                patch.object(tk.Misc, "mainloop",
                             lambda self, n=0: (calls.append("mainloop"), self.destroy())):
            g4shell.run(multiphysics.MultiphysicsApp)
        self.assertEqual(calls, ["deiconify", "mainloop"])


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nA WINDOW IS SHOWN ONLY WHEN IT IS WHOLE")
    sys.exit(0 if outcome.wasSuccessful() else 1)
