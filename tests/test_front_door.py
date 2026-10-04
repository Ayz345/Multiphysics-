"""
What a person sees when they open either program.

    python tests/test_front_door.py

The window said "Multiphysics System Simulator", the header inside it said
"Geant4 Project Builder", and it opened on the neutron-activation workspace -
three statements about what the app is, disagreeing on the first screen. Stage
0 made the System workspace the app and put the Geant4 builder and the NAA
workspace under Tools. Track S made them two programs: Multiphysics, which is
the System workspace, and Radiation Tools, which is the Geant4 builder and the
NAA workspace. This builds each real window, withdrawn, and reads its widgets
back.

Stage 0's four assertions, old -> new (track S; none dropped):
  1. opens on "system"                      -> Multiphysics opens on "system";
                                               Radiation Tools on "builder"
  2. title bar and header both say
     "Multiphysics System Simulator"         -> Multiphysics: the title bar says
                                               "Multiphysics", the header's words
                                               are kept; Radiation Tools: both
                                               say "Radiation Tools"
  3. the Tools menu holds Geant4 + NAA, the
     header carries only "system"            -> Radiation Tools' header carries
                                               "Geant4 project" and "NAA
                                               simulation" and no Tools menu;
                                               Multiphysics' header carries only
                                               "system" and no Tools menu
  4. a tool opens and the header names it    -> in Radiation Tools each header
                                               button opens its section and is
                                               the one painted active
"""

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app as radiation_tools
import multiphysics
import theme


class Window(unittest.TestCase):
    program = None

    @classmethod
    def setUpClass(cls):
        cls.app = cls.program()
        cls.app.withdraw()
        cls.app.update_idletasks()

    @classmethod
    def tearDownClass(cls):
        cls.app.destroy()

    def opened_on(self):
        fresh = self.program()
        try:
            fresh.withdraw()
            return fresh.section
        finally:
            fresh.destroy()


class MultiphysicsOpensOnTheSystem(Window):
    program = multiphysics.MultiphysicsApp

    def test_it_opens_on_the_system_workspace(self):
        self.assertEqual(self.opened_on(), "system")

    def test_the_title_bar_is_the_programs_name_and_the_header_keeps_its_words(self):
        self.assertEqual(self.app.title(), "Multiphysics")
        self.assertEqual(self.app.header_label.cget("text"),
                         "Multiphysics System Simulator")

    def test_the_header_carries_only_the_system_and_no_tools(self):
        self.assertEqual(set(self.app.section_buttons), {"system"})
        self.assertIsNone(getattr(self.app, "tools_button", None))
        self.assertEqual(set(self.app.section_pages), {"system"},
                         "no Geant4 or NAA page is built in this window")


class RadiationToolsOpensOnTheBuilder(Window):
    program = radiation_tools.App

    def tearDown(self):
        self.app.show_section("builder")

    def test_it_opens_on_the_geant4_project(self):
        self.assertEqual(self.opened_on(), "builder")

    def test_the_title_bar_and_the_header_say_the_same_thing(self):
        self.assertEqual(self.app.title(), "Radiation Tools")
        self.assertEqual(self.app.header_label.cget("text"), "Radiation Tools")

    def test_the_header_carries_both_tools_and_no_menu(self):
        labels = {key: button.cget("text")
                  for key, button in self.app.section_buttons.items()}
        self.assertEqual(labels, {"builder": "Geant4 project",
                                  "naa": "NAA simulation"})
        self.assertIsNone(getattr(self.app, "tools_button", None))
        self.assertEqual(set(self.app.section_pages), {"builder", "naa"},
                         "no System page is built in this window")

    def test_a_header_button_opens_its_section_and_is_painted_active(self):
        # A generated click reaches only a window on screen, and no test maps
        # a window on the desktop (track S, review 1, S2): the label's own
        # <Button-1> binding is run instead, as Tk runs it for a click.
        for key in ("naa", "builder"):
            with self.subTest(section=key):
                click(self.app.section_buttons[key])
                self.app.update()
                self.assertEqual(self.app.section, key)
                for other, button in self.app.section_buttons.items():
                    self.assertEqual(button.cget("fg"),
                                     theme.TEXT if other == key else theme.TEXT_MUTED)


def click(widget):
    """Run the widget's own <Button-1> binding as a click would, without
    mapping its window. Tk's binding script calls a Python command with the
    event's 19 fields (%# %b %f %h %k %s %t %w %x %y %A %E %K %N %W %T %X %Y
    %D); they are given as Tk gives them for button 1 pressed at (4, 4)."""
    script = widget.bind("<Button-1>")
    command = re.search(r"\[(\S+) %#", script)
    assert command, f"no <Button-1> binding on {widget}: {script!r}"
    fields = ["0", "1", "0", "0", "0", "0", "0", "0", "4", "4", "", "0", "??", "0",
              str(widget), "4", "0", "0", "0"]
    widget.tk.call(command.group(1), *fields)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nTHE FRONT DOOR IS THE APP")
    sys.exit(0 if outcome.wasSuccessful() else 1)
