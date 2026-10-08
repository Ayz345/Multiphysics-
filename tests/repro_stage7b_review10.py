"""
Reviewer's repro, stage 7b review 10: piece 2's merge, round 2 (bac9b6a).

    python tests/repro_stage7b_review10.py

Each test states what should hold; on bac9b6a each FAILS. Withdrawn windows,
every message box answered (none is shown); the Movement dialog is replaced
by one that shows nothing.

  J1  a file stating a value for a name that is no property ("conductivty")
      opens, plans ready and is written back - the value is read by nothing,
      and nothing is said (on e8f206d it was refused by name at load);
  J2  Movement... pushes no Undo step: one Undo after it takes back the
      movement and the panel edit made before it;
  J3  the refusal's sentence rounds the value: a Poisson ratio of 0.5000001
      is refused as "poisson_ratio 0.5 is outside ...: between -1 and 0.5".
"""

import copy
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4compile      # noqa: E402
import g4interview    # noqa: E402
import g4molecule     # noqa: E402
import g4props        # noqa: E402
import g4study        # noqa: E402

STUDY = os.path.join(ROOT, "studies", "02_fusion.json")


class Backend(unittest.TestCase):

    def test_j1_a_stated_name_that_is_no_property_is_refused_by_name(self):
        with open(STUDY, encoding="utf-8") as f:
            data = copy.deepcopy(json.load(f))
        data["model"]["regions"]["Armour"]["mixture"]["stated"] = {
            "conductivty": {"value": 30.0, "source": "stated by you"}}
        folder = tempfile.mkdtemp(prefix="review10_")
        path = os.path.join(folder, "02_typo.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        try:
            study = g4study.Study.load(path)
            spec = study.spec()
        except g4props.PropertyError as e:          # refused at load, by name
            self.assertIn("conductivty", str(e))
            return
        plan = g4compile.compile_study(study, spec)
        said = [p for p in plan.problems if "conductivty" in p]
        self.assertTrue(said, "a stated 'conductivty' of 30 W/m/K opens, plans ready "
                              f"(ready={plan.ready()}) and is read by nothing")

    def test_j3_the_refusal_says_the_value_as_stated(self):
        mixture = g4molecule.material("Light water").mixture()
        for name, value in (("poisson_ratio", 0.5000001), ("emissivity", 1.0000001)):
            with self.subTest(name=name):
                with self.assertRaises(g4props.PropertyError) as caught:
                    mixture.state(name, value)
                words = str(caught.exception)
                self.assertNotIn(f"{name} {value:g} is outside", words,
                                 f"refused as a value its own range includes: {words!r}")


class Window(unittest.TestCase):

    def setUp(self):
        import multiphysics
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

    def test_j2_movement_is_one_undo_step(self):
        import g4motion
        import g4spatialpage

        class Saved:                       # the dialog, saving one movement, shown nowhere
            def __init__(self, app, region, spec):
                region.motions = [g4motion.Motion(target="pos.z", expression="0.001*t")]
                self.saved = True

        self.select("Heatsink")
        self.assertTrue(self.ws.body_panel.commit("temperature", "444"))
        self.select("Armour")
        with patch.object(g4spatialpage, "MotionDialog", Saved), \
                patch.object(self.app, "wait_window", lambda *a: None):
            self.ws._edit_motion()
        self.app.update()
        self.assertEqual(len(self.ws.spec.regions["Armour"].motions), 1)
        self.ws.body_panel.undo()
        self.app.update()
        undone = (len(self.ws.spec.regions["Armour"].motions),
                  self.ws.spec.regions["Heatsink"].temperature)
        # either Movement is a step of its own (no movement, Heatsink still 444),
        # or Undo leaves it alone (movement kept, Heatsink back)
        self.assertNotEqual(undone, (0, 500.0),
                            "one Undo took back the movement AND Heatsink's 444")


if __name__ == "__main__":
    unittest.main(verbosity=2)
