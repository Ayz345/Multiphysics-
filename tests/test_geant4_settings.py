"""
What Multiphysics hands Geant4, set from Multiphysics.

    python tests/test_geant4_settings.py

Before track S the physics list, the world, the beam's start and direction,
the particles killed on creation and the custom materials were set only on the
Geant4 project pages, and the System ran Geant4 with whatever those pages had
written into the one shared configuration. After the split Multiphysics keeps
its own configuration, so it hosts the setting of them: a "Geant4 settings"
dialog on the review step and a "Materials..." list in the geometry panel
(S2b). These hold that:

  - the particle the beam fires is set there too, reaches all three
    hand-overs, and is named on the review step and in the run's log (track
    S, review 1, S1);
  - each of the five set there reaches what the Geant4 engine is handed - read
    from the hand-over itself (the flow's own plan(), compile_study's
    runtime_config, the adapter's block, g4field._transport_config(), and
    g4live's _load_config()), not from a run's answer;
  - Cancel changes nothing, by value;
  - a refusal the Geant4 pages make is the same refusal here (one copy);
  - a study file saved and reopened keeps all five when the dialog is never
    opened.
"""

import copy
import glob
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

import g4compile
import g4dialogs
import g4gen
import g4live
import g4study
import multiphysics

PHYSICS = "QGSP_BIC_HP"
KILLED = [p for p in g4gen.TRACKABLE_PARTICLES if p != "pi0"][:2]
assert PHYSICS in g4gen.PHYSICS_LISTS and PHYSICS != g4gen.default_config()["physics_list"]
PARTICLE = "neutron"
assert PARTICLE in g4gen.COMMON_PARTICLES
assert PARTICLE != g4gen.default_config()["source"]["particle"]

MATERIAL = {"name": "B4C_enriched", "density": 2.52,
            "elements": [{"symbol": "B", "natoms": 4,
                          "isotopes": [{"A": 10, "abundance": 96.0},
                                       {"A": 11, "abundance": 4.0}]},
                         {"symbol": "C", "natoms": 1}]}


class Window(unittest.TestCase):

    def setUp(self):
        self.app = multiphysics.MultiphysicsApp()
        self.app.withdraw()
        self.addCleanup(self.app.destroy)
        self.said = []
        for kind in ("showerror", "showinfo"):
            p = patch(f"tkinter.messagebox.{kind}",
                      side_effect=lambda *a, _k=kind, **k: self.said.append((_k,) + a))
            p.start()
            self.addCleanup(p.stop)

    def settings_dialog(self):
        dialog = g4dialogs.Geant4SettingsDialog(self.app, self.app.config_data)
        self.addCleanup(lambda: dialog.winfo_exists() and dialog.destroy())
        return dialog

    def set_all_five(self):
        """Through the two doors: the materials list and the settings dialog."""
        materials = g4dialogs.CustomMaterialsDialog(self.app, self.app.config_data)
        with patch.object(materials, "wait_window",
                          side_effect=lambda d: (setattr(d, "result", copy.deepcopy(MATERIAL)),
                                                 d.destroy())):
            materials._add()
        materials.destroy()

        dialog = self.settings_dialog()
        dialog.physics_var.set(PHYSICS)
        for var, value in zip(dialog.world, (2.0, 3.0, 4.0)):
            var.set(value)
        dialog.world_unit_var.set("m")
        dialog.world_material_var.set("B4C_enriched")
        for var, value in zip(dialog.pos, (1.0, 2.0, -30.0)):
            var.set(value)
        dialog.pos_unit_var.set("mm")
        for var, value in zip(dialog.dir, (0.0, 1.0, 0.0)):
            var.set(value)
        dialog.kill_list.selection_clear(0, "end")
        for i, p in enumerate(g4gen.TRACKABLE_PARTICLES):
            if p in KILLED:
                dialog.kill_list.selection_set(i)
        dialog._on_save()
        self.assertTrue(dialog.result)
        self.assertEqual(self.said, [])

    def assert_five(self, config, where):
        with self.subTest(where=where):
            self.assertEqual(config["physics_list"], PHYSICS)
            self.assertEqual(config["world"], {"half_x": 2.0, "half_y": 3.0, "half_z": 4.0,
                                               "unit": "m", "material": "B4C_enriched"})
            self.assertEqual(config["source"]["pos"], {"x": 1.0, "y": 2.0, "z": -30.0})
            self.assertEqual(config["source"]["pos_unit"], "mm")
            self.assertEqual(config["source"]["dir"], {"x": 0.0, "y": 1.0, "z": 0.0})
            self.assertEqual(config["run_control"]["kill_particles"], KILLED)
            self.assertIn("B4C_enriched", [m["name"] for m in config["custom_materials"]])


class TheFiveReachTheEngine(Window):

    def test_what_the_engine_is_handed_holds_all_five(self):
        self.set_all_five()
        flow = self.app.interview
        flow.study.engine_uses = [g4study.EngineUse("geant4", "per_step")]
        self.assertTrue(flow._uses_geant4())
        plan = flow.plan(rebuild=True)
        self.assert_five(plan.runtime_config, "compile_study's runtime_config")

        adapter, problem = g4compile._adapter_for(
            flow.study.engine_uses[0], flow.spec(), plan.runtime_config)
        self.assertIsNone(problem)
        adapter.prepare()
        self.assert_five(adapter._block._transport_config(), "g4field._transport_config()")

        live = g4live.Geant4Live("geant4_live", {})
        live.runtime_config = plan.runtime_config
        live.configure()
        self.assert_five(live._config, "g4live._load_config()")

    def test_the_button_is_offered_only_where_geant4_is_an_engine(self):
        flow = self.app.interview
        self.assertFalse(flow._uses_geant4(), "a new study does not use Geant4")
        flow.study.engine_uses = [g4study.EngineUse("geant4", "per_step")]
        self.assertTrue(flow._uses_geant4())
        flow.study.engine_uses = [g4study.EngineUse("openmc", "per_step")]
        self.assertFalse(flow._uses_geant4())

    def test_the_source_keeps_what_the_dialog_does_not_set(self):
        # Review 1, S1: the dialog now sets the particle, so it left this list
        # (old: particle, energy, energy_unit -> new: energy, energy_unit).
        before = copy.deepcopy(self.app.config_data["source"])
        self.set_all_five()
        after = self.app.config_data["source"]
        for key in ("energy", "energy_unit"):
            self.assertEqual(after[key], before[key])
        self.assertEqual(sorted(after), sorted(before), "no new key")


class TheParticleReachesTheEngine(Window):
    """Track S, review 1, S1. The single window's Source page wrote
    source.particle into the one configuration; Multiphysics had no door to
    it, showed it nowhere, and a new study always fired e-."""

    def set_particle(self, particle=PARTICLE):
        dialog = self.settings_dialog()
        dialog.particle_var.set(particle)
        dialog._on_save()
        return dialog

    def handed(self):
        """The particle in each of the three hand-overs, as the engine takes them."""
        flow = self.app.interview
        flow.study.engine_uses = [g4study.EngineUse("geant4", "per_step")]
        plan = flow.plan(rebuild=True)
        adapter, problem = g4compile._adapter_for(
            flow.study.engine_uses[0], flow.spec(), plan.runtime_config)
        self.assertIsNone(problem)
        adapter.prepare()
        live = g4live.Geant4Live("geant4_live", {})
        live.runtime_config = plan.runtime_config
        live.configure()
        return {"compile_study's runtime_config": plan.runtime_config["source"]["particle"],
                "g4field._transport_config()":
                    adapter._block._transport_config()["source"]["particle"],
                "g4live._load_config()": live._config["source"]["particle"]}

    def test_the_particle_set_in_the_dialog_reaches_all_three_hand_overs(self):
        self.assertTrue(self.set_particle().result)
        self.assertEqual(self.said, [])
        for where, particle in self.handed().items():
            with self.subTest(where=where):
                self.assertEqual(particle, PARTICLE)

    def test_the_choices_are_the_source_pages_own_list(self):
        dialog = self.settings_dialog()
        combo = next(w for w in dialog.winfo_children()[0].grid_slaves(row=4, column=1))
        self.assertEqual(list(combo.cget("values")), g4gen.COMMON_PARTICLES)
        self.assertEqual(dialog.particle_var.get(),
                         self.app.config_data["source"]["particle"])

    def test_cancel_leaves_the_particle(self):
        before = copy.deepcopy(self.app.config_data)
        dialog = self.settings_dialog()
        dialog.particle_var.set(PARTICLE)
        dialog.destroy()                       # Cancel's command
        self.assertEqual(self.app.config_data, before)

    def test_an_empty_particle_is_refused_by_name(self):
        before = copy.deepcopy(self.app.config_data)
        dialog = self.set_particle("  ")
        self.assertIsNone(dialog.result)
        self.assertEqual(self.app.config_data, before)
        self.assertEqual(self.said[0][:2], ("showerror", "Geant4 settings"))
        self.assertIn("A source particle is required.", self.said[0][2])

    def test_a_study_saved_and_reopened_keeps_it(self):
        import g4interview
        self.set_particle()
        folder = tempfile.mkdtemp(prefix="track_s_particle_")
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        path = os.path.join(folder, "particle.json")
        flow = self.app.interview
        with patch.object(g4interview.filedialog, "asksaveasfilename", return_value=path):
            flow._save_study()
        self.app.config_data["source"]["particle"] = "e-"          # changed after the save
        with patch.object(g4interview.filedialog, "askopenfilename", return_value=path):
            flow._open_study()
        self.assertEqual(self.app.config_data["source"]["particle"], PARTICLE)
        self.assertEqual(set(self.handed().values()), {PARTICLE})

    def test_the_review_step_and_the_run_name_it(self):
        # A study that uses Geant4, opened by the flow's own Open: the review
        # step resolves the study again, and an engine use set by hand here
        # would not survive that.
        import g4interview
        with open(os.path.join(ROOT, "studies", "13_bioreactor.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        data.setdefault("engines", []).append(
            {"engine": "geant4", "usage": "per_step", "produces": [], "params": {}})
        folder = tempfile.mkdtemp(prefix="track_s_review_")
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        path = os.path.join(folder, "uses_geant4.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        flow = self.app.interview
        with patch.object(g4interview.filedialog, "askopenfilename", return_value=path):
            flow._open_study()
        self.set_particle()
        self.assertTrue(flow._uses_geant4())
        self.assertEqual(flow._geant4_line(),
                         f"Geant4 fires {PARTICLE}, physics list "
                         f"{self.app.config_data['physics_list']}")
        flow.current = "review"
        flow._render()
        self.assertEqual(flow.geant4_line.cget("text"), flow._geant4_line())
        # The run's log: the dialog is made with its worker and poll stopped,
        # and withdrawn before anything could map it.
        with patch.object(g4interview.RunDialog, "_work", lambda self: None), \
                patch.object(g4interview.RunDialog, "after", lambda self, *a: None):
            run = g4interview.RunDialog(self.app, flow.plan(rebuild=True),
                                        said=[flow._geant4_line() + "."])
        run.withdraw()
        self.addCleanup(run.destroy)
        self.assertIn(f"Geant4 fires {PARTICLE}, physics list", run.log.get("1.0", "end"))

    def test_a_particle_the_study_states_is_the_one_named(self):
        flow = self.app.interview
        flow.study.engine_uses = [g4study.EngineUse("geant4", "per_step",
                                                    params={"particle": "proton"})]
        self.assertTrue(flow._geant4_line().startswith("Geant4 fires proton,"))

    def test_the_models_beam_is_not_named_since_no_engine_fires_it(self):
        # Track S review 2, T1: the model's beam reaches an engine only through
        # SystemSpec.build, which g4compile never calls, so the line names what
        # runs - an engine use's particle, else the configuration's source.
        flow = self.app.interview
        self.addCleanup(flow.spec().beam.__setitem__, "particle",
                        flow.spec().beam.get("particle", ""))
        flow.spec().beam["particle"] = "proton"
        self.app.config_data["source"]["particle"] = "neutron"
        flow.study.engine_uses = [g4study.EngineUse("geant4", "per_step", params={})]
        self.assertTrue(flow._geant4_line().startswith("Geant4 fires neutron,"),
                        flow._geant4_line())
        flow.spec().beam["particle"] = "alpha"
        flow.study.engine_uses = [g4study.EngineUse("geant4", "per_step",
                                                    params={"particle": "proton"})]
        self.assertTrue(flow._geant4_line().startswith("Geant4 fires proton,"),
                        flow._geant4_line())


class AFilesValuesArrive(Window):

    def test_a_study_file_stating_them_hands_them_to_the_engine(self):
        """A study file whose geometry states a non-default physics list and
        beam position, opened by the flow's own Open, the dialog never touched:
        the engine's hand-over holds the file's values."""
        import g4interview
        source = os.path.join(ROOT, "studies", "13_bioreactor.json")
        with open(source, encoding="utf-8") as fh:
            data = json.load(fh)
        geometry = data["model"]["geometry"]
        geometry["physics_list"] = PHYSICS
        geometry["source"]["pos"] = {"x": 1.5, "y": -2.0, "z": -40.0}
        geometry["source"]["pos_unit"] = "mm"
        data.setdefault("engines", []).append(
            {"engine": "geant4", "usage": "per_step", "produces": [], "params": {}})
        folder = tempfile.mkdtemp(prefix="track_s_file_")
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        path = os.path.join(folder, "stated.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)

        flow = self.app.interview
        with patch.object(g4interview.filedialog, "askopenfilename", return_value=path):
            flow._open_study()
        self.assertTrue(flow._uses_geant4(), "the file's geant4 engine use was read")
        plan = flow.plan(rebuild=True)
        use = next(u for u in flow.study.engine_uses if u.engine == "geant4")
        adapter, problem = g4compile._adapter_for(use, flow.spec(), plan.runtime_config)
        self.assertIsNone(problem)
        adapter.prepare()
        handed = adapter._block._transport_config()
        self.assertEqual(handed["physics_list"], PHYSICS)
        self.assertEqual(handed["source"]["pos"], {"x": 1.5, "y": -2.0, "z": -40.0})
        self.assertEqual(handed["source"]["pos_unit"], "mm")


class CancelAndRefusal(Window):

    def test_cancel_changes_nothing(self):
        before = copy.deepcopy(self.app.config_data)
        dialog = self.settings_dialog()
        dialog.physics_var.set(PHYSICS)
        dialog.world[0].set(9.0)
        dialog.destroy()                       # Cancel's command
        self.assertEqual(self.app.config_data, before)

    def test_a_number_that_does_not_read_is_refused_as_the_pages_refuse_it(self):
        before = copy.deepcopy(self.app.config_data)
        dialog = self.settings_dialog()
        dialog.world[1].set("two")
        dialog._on_save()
        self.assertEqual(self.app.config_data, before)
        self.assertEqual(self.said[0][:2], ("showerror", "Check the numbers"))
        self.assertTrue(dialog.winfo_exists())

    def test_what_g4gen_refuses_is_refused_and_nothing_changes(self):
        before = copy.deepcopy(self.app.config_data)
        for field, value, reason in (
                (lambda d: d.world[2], 0.0, "World half_z must be > 0."),
                (lambda d: d.world_material_var, "NoSuchMaterial",
                 "World uses unknown material 'NoSuchMaterial'.")):
            with self.subTest(reason=reason):
                self.said.clear()
                dialog = self.settings_dialog()
                field(dialog).set(value)
                dialog._on_save()
                self.assertEqual(self.app.config_data, before)
                self.assertEqual(self.said[0][:2], ("showerror", "Geant4 settings"))
                self.assertIn(reason, self.said[0][2])
                self.assertIn(reason, g4gen._validate(dialog.settings(), writes=False))
                dialog.destroy()


class SaveWhereAKeyIsAbsent(Window):
    """Track S, review 1, S3. On a configuration lacking a key, a Save with
    nothing touched wrote a default without a word: '' for the physics list,
    a zero direction, G4_AIR, and a killed particle the list does not offer
    dropped. An absent key is now taken from g4gen.default_config() and named;
    an empty list or a zero direction is refused by name; an unoffered killed
    particle is kept."""

    def save_untouched(self, config):
        before = copy.deepcopy(config)
        dialog = g4dialogs.Geant4SettingsDialog(self.app, config)
        self.addCleanup(lambda: dialog.winfo_exists() and dialog.destroy())
        intro = dialog.winfo_children()[0].grid_slaves(row=0, column=0)[0].cget("text")
        dialog._on_save()
        return before, dialog, intro

    def test_an_absent_key_is_taken_from_the_defaults_and_named(self):
        defaults = g4gen.default_config()
        for label, drop, path, value in (
                ("physics list", lambda c: c.pop("physics_list"),
                 ("physics_list",), defaults["physics_list"]),
                ("beam direction", lambda c: c["source"].pop("dir"),
                 ("source", "dir"), defaults["source"]["dir"]),
                ("world", lambda c: c["world"].pop("material"),
                 ("world", "material"), "G4_AIR")):
            with self.subTest(absent=label):
                config = g4gen.default_config()
                drop(config)
                before, dialog, intro = self.save_untouched(config)
                self.assertTrue(dialog.result)
                self.assertEqual(dialog.filled_labels(), [label])
                self.assertIn(f"taken from the defaults: {label}.", intro)
                here = config
                for part in path:
                    here = here[part]
                self.assertEqual(here, value)

    def test_a_killed_particle_the_list_does_not_offer_is_kept_in_order(self):
        config = g4gen.default_config()
        config["run_control"]["kill_particles"] = ["geantino", "neutron"]
        self.assertNotIn("geantino", g4gen.TRACKABLE_PARTICLES)
        before, dialog, _ = self.save_untouched(config)
        self.assertTrue(dialog.result)
        self.assertEqual(config, before)

    def test_an_empty_list_and_a_zero_direction_are_refused_by_name(self):
        for reason, spoil in (
                ("Choose a physics list.", lambda c: c.__setitem__("physics_list", "")),
                ("The beam direction is 0 0 0: give it a direction.",
                 lambda c: c["source"].__setitem__("dir", {"x": 0.0, "y": 0.0, "z": 0.0}))):
            with self.subTest(reason=reason):
                self.said.clear()
                config = g4gen.default_config()
                spoil(config)
                before, dialog, _ = self.save_untouched(config)
                self.assertIsNone(dialog.result)
                self.assertEqual(config, before)
                self.assertEqual(self.said[0][:2], ("showerror", "Geant4 settings"))
                self.assertIn(reason, self.said[0][2])

    def test_the_flow_says_what_was_taken_from_the_defaults(self):
        del self.app.config_data["physics_list"]
        with patch.object(self.app, "wait_window", side_effect=lambda d: d._on_save()):
            self.app.interview._geant4_settings()
        notes = self.app.notes_log.get("1.0", "end")
        self.assertIn("Not in the study, so taken from the defaults: physics list.", notes)

    def test_every_shipped_geometry_saved_untouched_changes_only_what_it_names(self):
        paths = (sorted(glob.glob(os.path.join(ROOT, "studies", "*.json")))
                 + sorted(glob.glob(os.path.join(ROOT, "examples", "**", "*.json"),
                                    recursive=True)))
        checked = 0
        for path in paths:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            model = data.get("model") if isinstance(data, dict) else None
            geometry = model.get("geometry") if isinstance(model, dict) else None
            if not isinstance(geometry, dict):
                continue
            checked += 1
            with self.subTest(file=os.path.relpath(path, ROOT)):
                self.said.clear()
                before, dialog, _ = self.save_untouched(geometry)
                self.assertTrue(dialog.result, self.said)
                for key in ("physics_list", "world", "source", "run_control"):
                    if geometry.get(key) != before.get(key):
                        self.assertTrue(any(p == key or p.startswith(key + ".")
                                            for p in dialog.filled), key)
        self.assertGreater(checked, 40)


class AStudyFileKeepsThem(Window):

    def test_every_study_opened_and_saved_in_multiphysics_keeps_the_five(self):
        """The dialog never opened: each study opened by the flow's own Open,
        saved by its own Save, and the five read back from the file."""
        import g4interview
        keys = ("physics_list", "world", "source", "run_control", "custom_materials")
        folder = tempfile.mkdtemp(prefix="track_s_studies_")
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        paths = sorted(glob.glob(os.path.join(ROOT, "studies", "*.json")))
        self.assertGreater(len(paths), 20)
        flow = self.app.interview
        for path in paths:
            with self.subTest(study=os.path.basename(path)):
                with open(path, encoding="utf-8") as fh:
                    saved = json.load(fh)["model"]["geometry"]
                out = os.path.join(folder, os.path.basename(path))
                with patch.object(g4interview.filedialog, "askopenfilename",
                                  return_value=path):
                    flow._open_study()
                with patch.object(g4interview.filedialog, "asksaveasfilename",
                                  return_value=out):
                    flow._save_study()
                with open(out, encoding="utf-8") as fh:
                    again = json.load(fh)["model"]["geometry"]
                for key in keys:
                    self.assertEqual(again.get(key), saved.get(key), key)
        self.assertEqual([s[:2] for s in self.said if s[0] == "showerror"], [])


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nWHAT GEANT4 IS HANDED IS SET WHERE THE SYSTEM IS")
    sys.exit(0 if outcome.wasSuccessful() else 1)
