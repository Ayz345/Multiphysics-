"""
What a person sees when they open the app.

    python tests/test_front_door.py

The window said "Multiphysics System Simulator", the header inside it said
"Geant4 Project Builder", and it opened on the neutron-activation workspace -
three statements about what the app is, disagreeing on the first screen. The
System workspace is the app now and opens first; the Geant4 builder and the NAA
workspace are the tooling it grew out of, and live under Tools. This builds the
real window, withdrawn, and reads its widgets back.
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app as application


class TheAppOpensOnTheApp(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.app = application.App()
        cls.app.withdraw()
        cls.app.update_idletasks()

    @classmethod
    def tearDownClass(cls):
        cls.app.destroy()

    def tearDown(self):
        self.app.show_section("system")

    def test_it_opens_on_the_system_workspace(self):
        fresh = application.App()
        try:
            fresh.withdraw()
            self.assertEqual(fresh.section, "system")
        finally:
            fresh.destroy()

    def test_the_window_and_the_header_say_the_same_thing(self):
        self.assertEqual(self.app.title(), "Multiphysics System Simulator")
        self.assertEqual(self.app.header_label.cget("text"),
                         "Multiphysics System Simulator")

    def test_the_geant4_and_naa_workspaces_are_tools(self):
        menu = self.app.tools_menu
        labels = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1)]
        self.assertEqual(labels, ["Geant4 project", "NAA simulation"])
        self.assertEqual(set(self.app.section_buttons), {"system"},
                         "the header itself carries only the app")

    def test_a_tool_opens_and_the_header_says_which_one(self):
        self.app.tools_menu.invoke(1)
        self.assertEqual(self.app.section, "naa")
        self.assertIn("NAA simulation", self.app.tools_button.cget("text"))
        self.app.tools_menu.invoke(0)
        self.assertEqual(self.app.section, "builder")
        self.assertIn("Geant4 project", self.app.tools_button.cget("text"))
        self.app.show_section("system")
        self.assertNotIn(":", self.app.tools_button.cget("text"))


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nTHE FRONT DOOR IS THE APP")
    sys.exit(0 if outcome.wasSuccessful() else 1)
