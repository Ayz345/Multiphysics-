"""
Stage 7b, M1d: the window's doors for saved runs and your limit.

    python tests/test_m1d_doors.py

On withdrawn windows, every message box answered and every folder picker
replaced (none is shown). The slab study (a field on a mesh) is run once
through the study executor, as the run window runs it, and that outcome is
what each run window here reports.

  - Save this run: a new folder in the runs folder (g4runfile's name); Save
    this run in...: the folder picked, empty; a folder that holds something is
    refused with save's own sentence and nothing is written; a study of several
    runs saves the one reported and says so; a run stopped before the end is
    saved, and said stopped when it is opened;
  - Open a saved run...: the record's goals judged by their recorded limits
    (_goal_answer on the saved run), every sentence load says, the open study's
    differences, a version-1 record's goals not judged, a folder that is no
    saved run refused with load's sentence and no window;
  - Compare with another saved run...: the quantity and body both runs hold,
    the finals or a time both recorded, the difference's extremes and a share
    over a value, each in compare's and g4meshfield's words; two meshes and
    nothing in common said;
  - Your limit: not above / not below, a value in the catalogue's unit, the
    account goal_limit gives (the material's limit beside yours), every
    refusal in limit_problems' words; a goal saved untouched gains no limit.
"""

import copy
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4catalog      # noqa: E402
import g4compile      # noqa: E402
import g4interview    # noqa: E402
import g4meshfield    # noqa: E402
import g4runfile      # noqa: E402
import g4study        # noqa: E402
import g4studytypes   # noqa: E402
import multiphysics   # noqa: E402

SLAB = os.path.join(ROOT, "examples", "engines", "slab_too_hot_study.json")
MAP = os.path.join(ROOT, "studies", "22_map_wind.json")
HYPERSONIC = os.path.join(ROOT, "studies", "18_hypersonic.json")
FIELD = "engine_meshfem_per_step.temperature.mesh@Slab"
KINDS = ("showerror", "showinfo", "showwarning", "askyesno", "askokcancel",
         "askyesnocancel", "askretrycancel", "askquestion")
OUTCOME = {}


def map_outcome(plan):
    """Study 22 run once in this process (its runs one at a time, set on a
    copy - the study open in the window stays the shipped 22), as RunDialog
    runs it."""
    if "map" not in OUTCOME:
        study = g4studytypes._copy(plan.study)
        study.schedule["workers"] = 1
        OUTCOME["map"] = g4studytypes.run_study(study, plan.spec,
                                                runtime=plan.runtime_config)
    return OUTCOME["map"]


def slab_outcome():
    """The slab study run once through the executor, as RunDialog runs it."""
    if "slab" not in OUTCOME:
        study = g4study.Study.load(SLAB)
        plan = g4compile.compile_study(study, study.spec())
        OUTCOME["slab"] = g4studytypes.run_study(plan.study, plan.spec,
                                                 runtime=plan.runtime_config)
    return OUTCOME["slab"]


class Window(unittest.TestCase):

    def setUp(self):
        self.app = multiphysics.MultiphysicsApp()
        self.app.withdraw()
        self.addCleanup(self.app.destroy)
        self.said = []
        for kind in KINDS:
            p = patch(f"tkinter.messagebox.{kind}",
                      side_effect=lambda *a, _k=kind, **k: self.said.append((_k,) + a))
            p.start()
            self.addCleanup(p.stop)
        self.folder = tempfile.mkdtemp(prefix="m1d_")
        self.addCleanup(shutil.rmtree, self.folder, True)
        runs = os.path.join(self.folder, "runs")
        p = patch.dict(os.environ, {g4runfile.RUNS_VARIABLE: runs})
        p.start()
        self.addCleanup(p.stop)
        self.runs = runs
        self.flow = self.app.interview

    def open(self, path=SLAB):
        with patch.object(g4interview.filedialog, "askopenfilename", return_value=path):
            self.flow._open_study()
        self.app.update()

    def run_window(self, outcome=None):
        """A run window that has finished with `outcome`, never shown."""
        with patch.object(g4interview.RunDialog, "_work", lambda self: None), \
                patch.object(g4interview.RunDialog, "after", lambda self, *a: None):
            run = g4interview.RunDialog(self.app, self.flow.plan(rebuild=True))
        run.withdraw()
        self.addCleanup(run.destroy)
        run._finished(outcome or slab_outcome())
        return run

    def log(self, window):
        return window.log.get("1.0", "end")

    def errors(self):
        return [entry for entry in self.said if entry[0] == "showerror"]

    def saved_folder(self, name="run", result=None):
        """The slab's run saved through g4runfile, as the window would."""
        self.open()
        plan = self.flow.plan(rebuild=True)
        folder = os.path.join(self.folder, name)
        g4runfile.save(plan, result or slab_outcome().best().result, folder)
        return folder

    def saved_window(self, folder):
        """Open a saved run through the run step's door, never shown."""
        made = []
        real = g4interview.SavedRunDialog

        class Withdrawn(real):
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                self.withdraw()
                made.append(self)

        with patch.object(g4interview, "SavedRunDialog", Withdrawn):
            opened = self.flow._open_saved_run(folder)
        for window in made:
            self.addCleanup(window.destroy)
        return opened


class SaveThisRun(Window):

    def test_save_this_run_makes_a_new_folder_in_the_runs_folder(self):
        self.open()
        run = self.run_window()
        self.assertEqual(run.save_button.cget("text"), "Save this run")
        self.assertEqual(run.save_in_button.cget("text"), "Save this run in...")
        self.assertTrue(run.save_run())
        made = os.listdir(self.runs)
        self.assertEqual(len(made), 1)
        folder = os.path.join(self.runs, made[0])
        saved = g4runfile.load(folder)
        self.assertEqual(saved.t, run.result.t)
        self.assertIn(f"Saved in {folder}, in {g4runfile.runs_folder_said(self.runs)}.",
                      self.log(run))
        self.assertEqual(self.errors(), [])

    def test_save_this_run_in_the_folder_picked(self):
        self.open()
        run = self.run_window()
        chosen = os.path.join(self.folder, "chosen")
        with patch.object(g4interview.filedialog, "askdirectory", return_value=chosen):
            self.assertTrue(run.save_run_in())
        self.assertTrue(os.path.exists(os.path.join(chosen, g4runfile.RUN_FILE)))
        self.assertIn(f"Saved in {os.path.abspath(chosen)}, the folder you chose.",
                      self.log(run))
        with patch.object(g4interview.filedialog, "askdirectory", return_value=""):
            self.assertFalse(run.save_run_in())          # the picker cancelled

    def test_a_folder_that_holds_something_is_refused_and_nothing_is_written(self):
        self.open()
        run = self.run_window()
        full = os.path.join(self.folder, "full")
        os.makedirs(full)
        with open(os.path.join(full, "notes.txt"), "w") as handle:
            handle.write("mine")
        with patch.object(g4interview.filedialog, "askdirectory", return_value=full):
            self.assertFalse(run.save_run_in())
        self.assertEqual(os.listdir(full), ["notes.txt"])
        (error,) = self.errors()
        self.assertIn("already holds something", error[2])
        self.assertIn(error[2], self.log(run))

    def test_a_study_of_several_runs_saves_the_one_reported_and_says_so(self):
        # A real map (study 22, the wind speed 7 to 12 m/s; the study states
        # 9): the run reported, "wind_speed=7", ran on its own copy of the
        # study, and that copy is what its record holds - with where it sat
        # (M1d's review 1, AA1; the stand-in this test held before reused the
        # base run's result under another label, and could not see it).
        self.open(MAP)
        outcome = map_outcome(self.flow.plan(rebuild=True))
        self.assertGreater(len(outcome.runs), 1)
        best = outcome.best()
        self.assertEqual(best.label, "wind_speed=7")
        run = self.run_window(outcome)
        self.assertTrue(run.save_run())
        self.assertIn("the run saved is wind_speed=7, the one reported above", self.log(run))
        (made,) = os.listdir(self.runs)
        folder = os.path.join(self.runs, made)
        saved = g4runfile.load(folder, study=self.flow.study, spec=self.flow.spec())
        self.assertEqual(saved.record["study_digest"],
                         g4runfile.study_digest(best.plan.study, best.plan.spec))
        self.assertEqual(saved.within["label"], "wind_speed=7")
        self.assertEqual(saved.within["base_study_digest"],
                         g4runfile.study_digest(self.flow.study, self.flow.spec()))
        differs = [s for s in saved.said if s.startswith("this run was made from a study")]
        self.assertEqual(len(differs), 1, saved.said)
        self.assertIn("wind_speed: 7.0 in the run, 9.0 in the study open now", differs[0])
        window = self.saved_window(folder)
        for sentence in saved.said:
            self.assertIn(sentence, self.log(window))
        self.assertIn("this run is wind_speed=7 of a study of several runs", self.log(window))
        self.assertNotIn("Within its study:", self.log(window))
        self.assertEqual(self.errors(), [])

    def asked(self, run, label):
        """The report's lines after "What you asked, from <label>:"."""
        tail = self.log(run).split(f"What you asked, from {label}:\n", 1)[1]
        return [line.strip() for line in tail.strip().splitlines()]

    def test_one_of_several_runs_whose_plan_is_refused_is_said_not_judged(self):
        # Frontend's read, F1: Run.plan raised RunPlanError up through
        # _finished, and the report stopped after its heading with no word.
        self.open(MAP)
        base = self.flow.plan(rebuild=True)
        outcome = map_outcome(base)
        best = outcome.best()
        kept = g4studytypes._as_assigned(g4studytypes._copy(best.plan.study), {})
        refused = g4studytypes.Run(best.label, best.assignments, result=copy.copy(best.result),
                                   study=kept, spec=base.spec, runtime=base.runtime_config,
                                   ran_digest="0" * 64)
        several = g4studytypes.StudyResult(outcome.study_type, [refused] + outcome.runs[1:])
        run = self.run_window(several)
        lines = self.asked(run, "wind_speed=7")
        self.assertEqual(len(lines), 2, lines)
        self.assertIn("the study it ran in its worker had 000000000000...", lines[0])
        self.assertEqual(lines[1], "Not judged here: the run reported does not hold the plan "
                                   "it ran on.")
        self.assertFalse(run.save_run())
        (error,) = self.errors()
        self.assertIn("is not the plan it ran", error[2])
        self.assertFalse(os.path.exists(self.runs) and os.listdir(self.runs))

    def test_one_of_several_runs_without_its_plan_is_not_judged_by_the_base_plan(self):
        # F1's second half: the base plan stood in for a run of several that
        # held none - AA1 again, in the report.
        self.open(MAP)
        outcome = map_outcome(self.flow.plan(rebuild=True))
        best = outcome.best()
        bare = g4studytypes.Run(best.label, best.assignments, result=copy.copy(best.result))
        several = g4studytypes.StudyResult(outcome.study_type, [bare] + outcome.runs[1:])
        run = self.run_window(several)
        self.assertEqual(self.asked(run, "wind_speed=7"),
                         ["Not judged here: the run reported does not hold the plan it ran on."])
        self.assertFalse(run.save_run())
        (error,) = self.errors()
        self.assertIn("does not hold the plan it ran on", error[2])

    def test_a_single_run_says_it_is_one(self):
        folder = self.saved_folder()
        self.assertIn("Within its study: a single run, not one of a study of several runs",
                      self.log(self.saved_window(folder)))

    def test_a_run_stopped_before_the_end_is_saved_and_said_stopped_when_opened(self):
        stopped = copy.copy(slab_outcome().best().result)
        stopped.cancelled = True
        folder = self.saved_folder("stopped", stopped)
        window = self.saved_window(folder)
        self.assertTrue(g4runfile.load(folder).cancelled)
        self.assertIn("Stopped before the end. The numbers below are where it got to, "
                      "not an answer.", self.log(window))


class OpenASavedRun(Window):

    def goals_of(self, saved):
        return [g4study.Goal.from_dict(d) for d in saved.study.get("goals", [])]

    def test_the_goals_are_judged_by_the_recorded_limits(self):
        folder = self.saved_folder()
        self.flow.current = "contract"          # the step that holds Run
        self.flow._render()
        self.app.update()
        self.assertEqual(self.flow.open_saved_button.cget("text"), "Open a saved run...")
        window = self.saved_window(folder)
        self.assertIsNotNone(window)
        saved = g4runfile.load(folder, study=self.flow.study, spec=self.flow.spec())
        shown = self.log(window)
        self.assertIn(f"Saved {saved.record['saved_at']}", window.saved_line.cget("text"))
        self.assertIn(saved.record["folder"], window.saved_line.cget("text"))
        # the record's app is {"commit", "changed", "said"}: its commit is shown,
        # never the dict (the real-window drive of 13 Oct showed "app {'commit': '")
        commit = saved.record["app"]["commit"]
        self.assertIn(f"app {commit[:12]}", window.saved_line.cget("text"))
        self.assertNotIn("{", window.saved_line.cget("text"))
        bodies = sorted(saved.study["model"]["regions"])
        for goal in self.goals_of(saved):
            lines = g4interview._goal_answer(None, saved, goal, bodies=bodies)
            self.assertTrue(any("against" in line for line in lines), lines)  # judged
            for line in lines:
                self.assertIn(line, shown)
        self.assertEqual(self.errors(), [])

    def test_every_sentence_load_says_is_shown_and_the_open_study_is_not_changed(self):
        folder = self.saved_folder()
        self.flow.study.title = "Another title"
        before = json.dumps(self.flow.study.to_dict(), sort_keys=True)
        window = self.saved_window(folder)
        said = g4runfile.load(folder, study=self.flow.study, spec=self.flow.spec()).said
        self.assertTrue(said)
        for sentence in said:
            self.assertIn(sentence, self.log(window))
        self.assertIn("'Another title' in the study open now", self.log(window))
        self.assertEqual(json.dumps(self.flow.study.to_dict(), sort_keys=True), before)

    def test_a_version_1_record_is_read_and_its_goals_are_not_judged(self):
        folder = self.saved_folder()
        path = os.path.join(folder, g4runfile.RUN_FILE)
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
        record.pop("limits")
        record["result"].pop("windows")         # version 3's (M2): no version-1 result holds it
        record.pop("within")                    # version 4's (M1d's review 1)
        record["version"] = 1
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(record, handle)
        shown = self.log(self.saved_window(folder))
        self.assertIn(g4study.NOT_RECORDED, shown)
        self.assertNotIn("PASS", shown)
        self.assertNotIn("FAIL", shown)

    def test_a_folder_that_is_no_saved_run_is_refused_with_loads_sentence(self):
        self.open()
        empty = os.path.join(self.folder, "empty")
        os.makedirs(empty)
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.load(empty)
        self.assertIsNone(self.saved_window(empty))
        (error,) = self.errors()
        self.assertEqual(error[1], "Open a saved run")
        self.assertIn(str(caught.exception), error[2])
        with patch.object(g4interview.filedialog, "askdirectory", return_value=""):
            self.assertIsNone(self.flow._open_saved_run())     # the picker cancelled


class CompareWithAnotherSavedRun(Window):

    def two(self):
        first = self.saved_folder("first")
        second = os.path.join(self.folder, "second")
        g4runfile.save(self.flow.plan(rebuild=True), slab_outcome().best().result, second)
        return self.saved_window(first), first, second

    def compared(self, window, when="the finals", share=""):
        window.what_var.set("temperature in Slab")
        window.when_var.set(when)
        window.share_var.set(share)
        window.compare()
        end = time.time() + 60
        while window.busy and time.time() < end:
            self.app.update()
            time.sleep(0.02)
        self.assertFalse(window.busy)
        return window.compare_text.get("1.0", "end")

    def test_the_finals_their_extremes_and_a_share_over_a_value(self):
        window, first, second = self.two()
        self.assertTrue(window.compare_with(second))
        self.assertEqual(list(window.what_combo.cget("values")), ["temperature in Slab"])
        shown = self.compared(window, share="0.5")
        found = g4runfile.compare(g4runfile.load(first), g4runfile.load(second),
                                  "temperature", "Slab")
        self.assertIn(found.said, shown)
        for which in ("max", "min"):
            place = g4meshfield.extreme(found.difference, which)
            self.assertIn(f"{place.value:.6g}", shown)
        measure, low, high, whole = g4meshfield.over(found.difference, 0.5)
        self.assertIn(f"{measure:.6g} of {whole:.6g} ({measure / whole * 100:.3g} %)", shown)
        self.assertEqual(window.message.cget("text"), "")

    def test_a_time_both_runs_recorded(self):
        window, first, _second = self.two()
        self.assertTrue(window.compare_with(_second))
        times = [t for t, _f in g4runfile.load(first).fields[FIELD]]
        offered = list(window.when_combo.cget("values"))
        self.assertEqual(offered[0], "the finals")
        self.assertEqual(offered[1:], [f"t = {t:g} s" for t in times])
        shown = self.compared(window, when=f"t = {times[0]:g} s")
        self.assertIn(f"t = {times[0]:g} s in both", shown)

    def test_a_share_value_that_is_not_a_number_is_said(self):
        window, _first, second = self.two()
        window.compare_with(second)
        self.compared(window, share="abc")
        self.assertEqual(window.message.cget("text"), "'abc' is not a number")

    def test_two_meshes_are_refused_by_name(self):
        window, _first, second = self.two()
        sys.path.insert(0, HERE)
        from test_saved_run import cube_field
        other = SimpleNamespace(fields={FIELD: [(0.0, cube_field(1))]}, said=[],
                                record={"folder": "elsewhere"})
        with patch.object(g4interview.g4runfile, "load", return_value=other):
            self.assertTrue(window.compare_with(second))
        self.compared(window)
        self.assertIn(g4runfile.TWO_MESHES, window.message.cget("text"))

    def test_nothing_both_runs_hold_is_said(self):
        window, _first, second = self.two()
        other = SimpleNamespace(fields={}, said=[], record={"folder": "elsewhere"})
        with patch.object(g4interview.g4runfile, "load", return_value=other):
            self.assertFalse(window.compare_with(second))
        self.assertIn("hold no field on a mesh under one name", window.message.cget("text"))

    def test_a_number_too_large_in_the_other_run_is_said_not_raised(self):
        # Review 24, AC1: compare's door catches what the open door catches.
        window, _first, second = self.two()
        too_large = OverflowError("int too large to convert to float")
        with patch.object(g4interview.g4runfile, "load", side_effect=too_large):
            self.assertFalse(window.compare_with(second))
        self.assertEqual(window.message.cget("text"), "int too large to convert to float")


class YourLimit(Window):

    def dialog(self, goal):
        made = g4interview.GoalDialog(self.app, self.flow.view(), goal, spec=self.flow.spec())
        made.withdraw()
        self.addCleanup(lambda: made.winfo_exists() and made.destroy())
        return made

    def goal(self, gid):
        return next(g for g in self.flow.study.goals if g.id == gid)

    def test_not_above_a_value_in_the_catalogue_unit_with_the_account(self):
        self.open(HYPERSONIC)
        dialog = self.dialog(self.goal("g3"))
        self.assertEqual(dialog.unit_label.cget("text"),
                         g4catalog.quantity("temperature").unit)
        self.assertEqual(list(dialog.sense_combo.cget("values")),
                         ["(none)", "not above", "not below"])
        dialog.sense_var.set("not above")
        dialog.limit_var.set("400")
        draft = copy.deepcopy(self.goal("g3"))
        draft.limit = {"sense": "not_above", "value": 400.0}
        g4compile.follow_material_limits(SimpleNamespace(goals=[draft]), self.flow.spec())
        said = g4study.goal_limit(draft).said
        self.assertIn("925", said)                      # the material's, beside yours
        self.assertEqual(dialog.account.cget("text"), said)
        dialog._save()
        self.assertEqual(dialog.result.limit, {"sense": "not_above", "value": 400.0})
        self.assertIsNone(getattr(self.goal("g3"), "limit", None))   # the open goal untouched

    def test_without_yours_the_account_says_what_judges(self):
        self.open(HYPERSONIC)
        dialog = self.dialog(self.goal("g3"))
        self.assertIn("the limit that follows the body's material", dialog.account.cget("text"))
        self.assertIn("925", dialog.account.cget("text"))
        dialog = self.dialog(self.goal("g1"))
        self.assertEqual(dialog.account.cget("text"),
                         "nothing judges it - it reports a number")

    def test_each_refusal_is_limit_problems_own(self):
        self.open(HYPERSONIC)
        for sense, value, reduce in (("not above", "", ""), ("(none)", "5", ""),
                                     ("not above", "abc", ""),
                                     ("not below", "5", "fraction_above(900)")):
            with self.subTest(sense=sense, value=value, reduce=reduce):
                self.said.clear()
                dialog = self.dialog(self.goal("g1"))
                dialog.sense_var.set(sense)
                dialog.limit_var.set(value)
                dialog.reduce_var.set(reduce)
                draft = dialog._draft()
                problems = g4study.limit_problems(draft)
                self.assertTrue(problems)
                for problem in problems:
                    self.assertIn(problem, dialog.limit_message.cget("text"))
                dialog._save()
                self.assertIsNone(dialog.result)
                (error,) = self.errors()
                for problem in problems:
                    self.assertIn(problem, error[2])

    def test_a_goal_saved_untouched_gains_no_limit(self):
        for path in (HYPERSONIC, SLAB):
            self.open(path)
            for goal in self.flow.study.goals:
                with self.subTest(study=os.path.basename(path), goal=goal.id):
                    dialog = self.dialog(goal)
                    dialog._save()
                    self.assertIsNotNone(dialog.result)
                    self.assertIsNone(dialog.result.limit)
                    self.assertNotIn("limit", dialog.result.to_dict())

    def test_a_stated_limit_is_shown_when_the_goal_is_edited(self):
        self.open(HYPERSONIC)
        goal = copy.deepcopy(self.goal("g1"))
        goal.limit = {"sense": "not_below", "value": 250.0}
        dialog = self.dialog(goal)
        self.assertEqual((dialog.sense_var.get(), dialog.limit_var.get()),
                         ("not below", "250"))


if __name__ == "__main__":
    loaded = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=1).run(loaded)
    if outcome.wasSuccessful():
        print("A RUN IS SAVED, OPENED AND COMPARED, AND A GOAL STATES ITS LIMIT, FROM THE WINDOW")
    sys.exit(0 if outcome.wasSuccessful() else 1)
