"""
Reviewer's repro, stage 7b review 12: M0b, round 1 (12c7c73).

    python tests/repro_stage7b_review12.py

Each test states what should hold; on 12c7c73 each FAILS. The window test
builds a withdrawn window and answers every message box (none is shown).

  N1  a coolant flow stated as 0 (or below) runs the endless-coolant branch
      with no word: 15 at 0 kg/s passes its survival goal (0.980), where
      0.02 kg/s fails it (0.914) and 0.005 kg/s reaches 494 K;
  N2  a melting point stated on the body (YOURS) is not the limit its
      melt_generic goal follows: 18's Structure stated 450 K is still judged
      against Aluminium 6061's 925 K;
  N4  a mix edit in the body panel drops a stated phase: 01's Core, liquid
      by its stated phase, reads solid after its density is set, and
      nothing is said;
  N5  a mass_flow load on a body no coolant reads is taken with no word;
  N6  the library sentence says "The file is unchanged" beside the sentence
      that the study open now differs from the run's.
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
import g4runfile      # noqa: E402
import g4study        # noqa: E402
import g4studytypes   # noqa: E402

STUDIES = os.path.join(ROOT, "studies")
FOLDER = tempfile.mkdtemp(prefix="review12_")


def edited(name, edit):
    with open(os.path.join(STUDIES, name), encoding="utf-8") as f:
        data = json.load(f)
    edit(data)
    path = os.path.join(FOLDER, f"{len(os.listdir(FOLDER))}_{name}")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    study = g4study.Study.load(path)
    return study, g4compile.compile_study(study, study.spec())


def flow_15(value, where="Heatsink"):
    def edit(d):
        for load in d["loads"]:
            if load["load"] == "mass_flow":
                load["value"], load["where"] = value, [where]
    return edit


class Backend(unittest.TestCase):

    def test_n1_a_stated_flow_of_zero_is_not_endless_coolant(self):
        for value in (0.0, -0.02):
            with self.subTest(value=value):
                _study, plan = edited("15_chip.json", flow_15(value))
                said = [p for p in plan.problems + plan.notes if "flow" in p and "Heatsink" in p
                        and "nothing feeding it" not in p]
                self.assertTrue(said, f"a coolant flow of {value} kg/s stated on Heatsink is run as "
                                      "endless coolant (15 passes at 0, fails at 0.02) with no word")

    def test_n2_a_stated_melting_point_is_the_limit(self):
        study = g4study.Study.load(os.path.join(STUDIES, "18_hypersonic.json"))
        spec = study.spec()
        spec.regions["Structure"].mixture.state("melting_point", 450.0)
        g4compile.compile_study(study, spec)
        goal = next(g for g in study.goals if g.id == "g3")
        self.assertEqual(g4studytypes.goal_criterion(goal).value, 450.0,
                         "Structure's stated melting point (450 K, YOURS) is not the limit its "
                         "melt_generic goal is judged by")

    def test_n5_a_flow_on_a_body_no_coolant_reads_is_said(self):
        _study, plan = edited("15_chip.json", flow_15(0.02, "Die"))
        said = [p for p in plan.problems + plan.notes if "Die" in p and "flow" in p.lower()]
        self.assertTrue(said, "a coolant flow of 0.02 kg/s on Die, which no coolant reads, "
                              "is taken without a word")

    def test_n6_the_library_sentence_does_not_say_the_file_is_unchanged_beside_an_edit(self):
        study = g4study.Study.load(os.path.join(STUDIES, "02_fusion.json"))
        spec = study.spec()
        steel = g4molecule.material("316 stainless steel")
        spec.regions["Heatsink"].mixture, _note = g4molecule.picked_mixture(
            steel.name, steel.components, steel.density, steel.basis)
        path = os.path.join(FOLDER, "02_steel.json")
        copy.deepcopy(study).save(path, spec)
        opened = g4study.Study.load(path)
        plan = g4compile.compile_study(opened, opened.spec())
        run = os.path.join(FOLDER, "run_steel")
        g4runfile.save(plan, plan.run(), run)
        before = steel.properties["conductivity"]
        steel.properties["conductivity"] = before + 1.0
        try:
            now = g4study.Study.load(path)
            now_spec = now.spec()
            now_spec.regions["Breeder"].temperature = 300.0
            said = g4runfile.load(run, study=now, spec=now_spec).said
        finally:
            steel.properties["conductivity"] = before
        differs = any("not the same study" in s for s in said)
        unchanged = any("file is unchanged" in s for s in said)
        self.assertFalse(differs and unchanged,
                         f"said both that the file is unchanged and that the study differs: {said}")


class Window(unittest.TestCase):

    def test_n4_a_mix_edit_keeps_a_stated_phase_or_says_it_is_gone(self):
        import multiphysics
        app = multiphysics.MultiphysicsApp()
        app.withdraw()
        self.addCleanup(app.destroy)
        for kind in ("showerror", "showinfo", "showwarning", "askyesno", "askokcancel",
                     "askyesnocancel", "askretrycancel", "askquestion"):
            p = patch(f"tkinter.messagebox.{kind}", return_value=True)
            p.start()
            self.addCleanup(p.stop)
        with patch.object(g4interview.filedialog, "askopenfilename",
                          return_value=os.path.join(STUDIES, "01_msr.json")):
            app.interview._open_study()
        app.interview.current = "geometry"
        app.interview._render()
        app.update()
        ws = app.system_workspace
        ws._select_body("Core")
        app.update()
        panel = ws.body_panel
        self.assertEqual(ws.spec.regions["Core"].mixture.dominant_phase(), "liquid")
        panel.start_mix()
        app.update()
        panel.mix_density.set("3.3")
        self.assertTrue(panel.apply_mix())
        app.update()
        core = ws.spec.regions["Core"].mixture
        said = " ".join(str(n) for n in panel._notes.values() if n)
        self.assertTrue(core.dominant_phase() == "liquid" or "phase" in said or "liquid" in said,
                        f"01's Core, liquid by its stated phase, reads {core.dominant_phase()} "
                        f"after a density edit, and nothing says so")


if __name__ == "__main__":
    unittest.main(verbosity=2)
