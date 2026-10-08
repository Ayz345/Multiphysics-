"""
Reviewer's repro, stage 7b review 8: piece 2's merge (8b77b32), round 1.

    python tests/repro_stage7b_review8.py

Each test states what should hold; on 8b77b32 each FAILS. Withdrawn windows,
every message box answered (none is shown).

  H1  a value typed for one body is written into the next body selected
      within the 600 ms the field waits for typing to stop;
  H2  a stated property no material can have (a conductivity of 0 or -5
      W/m/K) is taken, and the study is planned ready with no word;
  H3  one Undo after Delete brings the body back and also undoes the edit
      made before it.
"""

import os
import sys
import time
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4compile      # noqa: E402
import g4interview    # noqa: E402
import g4placement    # noqa: E402
import g4study        # noqa: E402
import multiphysics   # noqa: E402

STUDY = os.path.join(ROOT, "studies", "02_fusion.json")


class Window(unittest.TestCase):

    def setUp(self):
        self.app = multiphysics.MultiphysicsApp()
        self.app.withdraw()
        self.addCleanup(self.app.destroy)
        for kind in ("showerror", "showinfo", "showwarning", "askyesno", "askokcancel",
                     "askyesnocancel", "askretrycancel", "askquestion"):
            p = patch(f"tkinter.messagebox.{kind}", return_value=True)
            p.start()
            self.addCleanup(p.stop)
        with patch.object(g4interview.filedialog, "askopenfilename", return_value=STUDY):
            self.app.interview._open_study()
        self.app.interview.current = "geometry"
        self.app.interview._render()
        self.app.update()
        self.ws = self.app.system_workspace

    def select(self, name):
        self.assertTrue(self.ws._select_body(name))
        self.app.update()
        self.assertEqual(self.ws.body_panel.current, name)

    def body(self, name):
        return next(v for v in g4placement.described(self.ws.spec.config) if v["name"] == name)

    def settle(self, ms=900):
        end = time.time() + ms / 1000.0
        while time.time() < end:
            self.app.update()
            time.sleep(0.02)

    def test_h1_a_value_typed_for_one_body_stays_with_it(self):
        for key, typed in (("pos_x", "7"), ("half_x", "20"), ("temperature", "612")):
            with self.subTest(key=key):
                self.select("Armour")
                panel = self.ws.body_panel
                heatsink = (dict(self.body("Heatsink")["pos"]),
                            dict(self.body("Heatsink")["params"]),
                            self.ws.spec.regions["Heatsink"].temperature)
                getattr(panel, f"var_{key}").set(typed)   # typed; applies when typing stops
                self.select("Heatsink")                   # the next body's row, clicked at once
                self.settle()
                self.assertEqual((dict(self.body("Heatsink")["pos"]),
                                  dict(self.body("Heatsink")["params"]),
                                  self.ws.spec.regions["Heatsink"].temperature), heatsink,
                                 f"{key} typed for Armour was written into Heatsink")

    def test_h3_one_undo_after_delete_undoes_one_thing(self):
        self.select("Armour")
        before = self.ws.spec.regions["Armour"].temperature
        self.assertTrue(self.ws.body_panel.commit("temperature", "444"))
        self.select("Breeder")
        self.ws._delete_volume()
        self.app.update()
        self.ws.body_panel.undo()
        self.app.update()
        names = [v["name"] for v in g4placement.described(self.ws.spec.config)]
        undone = (("Breeder" in names), self.ws.spec.regions["Armour"].temperature)
        # either Delete is a step of its own (Breeder back, Armour still 444),
        # or it is not undoable and Undo leaves both alone (no Breeder, 444)
        self.assertNotEqual(undone, (True, before),
                            "one Undo brought Breeder back AND undid Armour's 444")


class Stated(unittest.TestCase):

    def test_h2_a_conductivity_no_material_has_is_refused_by_name(self):
        for value in (0.0, -5.0):
            with self.subTest(value=value):
                study = g4study.Study.load(STUDY)
                spec = study.spec()
                mixture = spec.regions["Armour"].mixture
                try:
                    mixture.state("conductivity", value)
                except ValueError as e:                  # refused where it is stated
                    self.assertIn("conductivity", str(e))
                    continue
                plan = g4compile.compile_study(study, spec)
                said = [p for p in plan.problems if "onductivity" in p]
                self.assertTrue(said, f"a stated conductivity of {value} W/m/K is planned "
                                      "ready; 02 then runs Armour to 1.02e9 K")


if __name__ == "__main__":
    unittest.main(verbosity=2)
