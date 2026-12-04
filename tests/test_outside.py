"""
The outside: what Geant4 transports through around the bodies, and what it
does not set.

    python tests/test_outside.py

Piece 2, M4 (the project owner's Option A; Gate's ruling on C7, and P1-P3). Measured
first (c7_measured.md): the World's material is read by Geant4 alone; the heat
methods read their own ambient settings. These hold, on withdrawn windows:

  - a gas typed at a temperature and pressure is saved as a custom material's
    density and temperature (no pressure key) and reopens showing the same
    text (P1); a file naming G4_AIR shows Air and saves byte-identical;
  - the density says it is an ideal gas and the range it is trusted in, and
    warns past it (carbon dioxide at 100 bar) (P2); a density stated by hand
    wins, is shown as YOURS, and the pressure says it is not worked out (P3);
  - the gas reaches Geant4: g4gen's detector and g4field's transport config
    carry it as the World's material with its density and temperature;
  - the row says it does not set the surroundings' temperature for heat, and
    lists each heat method's own setting as the study holds it (06, 18, 19,
    05); a World's temperature changes no heat number;
  - refusals change nothing; each change undoes to the same bytes; the
    world's size is shown as full lengths.
"""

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

import g4blocks  # noqa: E402
import g4domain  # noqa: E402
import g4field  # noqa: E402
import g4gen  # noqa: E402
import g4interview  # noqa: E402
import g4molecule  # noqa: E402
import g4regions  # noqa: E402
import g4spatialpage  # noqa: E402
import g4system  # noqa: E402
import multiphysics  # noqa: E402

STUDIES = os.path.join(ROOT, "studies")
STUDY = os.path.join(STUDIES, "13_bioreactor.json")


class Window(unittest.TestCase):

    def setUp(self):
        self.app = multiphysics.MultiphysicsApp()
        self.app.withdraw()
        self.addCleanup(self.app.destroy)
        self.folder = tempfile.mkdtemp(prefix="outside_")
        self.addCleanup(lambda: __import__("shutil").rmtree(self.folder, ignore_errors=True))
        self.flow = self.app.interview
        self.ws = self.app.system_workspace
        # A message box is a window of its own, mapped even when its master is
        # withdrawn (a save says "saved"): every kind is answered here.
        self.said_boxes = []
        for kind in ("showerror", "showinfo", "showwarning", "askyesno",
                     "askokcancel", "askyesnocancel", "askretrycancel", "askquestion"):
            box = patch(f"tkinter.messagebox.{kind}",
                        side_effect=lambda *a, _k=kind, **k: self.said_boxes.append((_k,) + a))
            box.start()
            self.addCleanup(box.stop)

    @property
    def panel(self):
        return self.ws.body_panel

    def open(self, path=STUDY):
        with patch.object(g4interview.filedialog, "askopenfilename", return_value=path):
            self.flow._open_study()
        self.flow.current = "geometry"
        self.flow._render()
        self.app.update()
        self.ws._select_outside()

    def save(self, name):
        out = os.path.join(self.folder, name)
        with patch.object(g4interview.filedialog, "asksaveasfilename", return_value=out):
            self.flow._save_study()
        with open(out, "rb") as fh:
            return fh.read()

    def config(self):
        return self.ws.spec.config

    def state(self):
        return json.dumps(self.config(), sort_keys=True)

    def set_outside(self, gas, temperature=None, pressure=None, density=""):
        self.panel.outside_gas.set(gas)
        if temperature is not None:
            self.panel.var_outside_temperature.set(temperature)
            self.panel.var_outside_pressure.set(pressure)
            self.panel.var_outside_density.set(density)
        return self.panel.commit_outside()

    def said(self):
        return " ".join(w.cget("text") for w in self.panel.inner.winfo_children()
                        if w.winfo_class() == "TLabel")


class APressureTypedReadsBackAsTyped(Window):
    """P1: no pressure key - it is read back from density and temperature."""

    CASES = (("Air", "293.15", "101.325"), ("Air", "600", "50"),
             ("Nitrogen", "77.5", "1000"), ("Argon", "300", "200"),
             ("Helium", "4.5", "10"), ("Helium", "1200", "7000"),
             ("Carbon dioxide", "350", "2500"), ("Carbon dioxide", "293.15", "0.001"))

    def test_every_gas_temperature_and_pressure_reopens_as_typed(self):
        for gas, temperature, pressure in self.CASES:
            with self.subTest(gas=gas, T=temperature, p=pressure):
                self.open()
                self.set_outside(gas, temperature, pressure)
                world = self.config()["world"]["material"]
                entry = next(m for m in self.config()["custom_materials"] if m["name"] == world)
                self.assertNotIn("pressure", entry)
                self.assertEqual(entry["phase"], "gas")
                self.assertEqual(entry["temperature"], float(temperature))
                self.save("gas.json")
                self.open(os.path.join(self.folder, "gas.json"))
                self.assertEqual(self.panel.outside_gas.get(), gas)
                self.assertEqual(self.panel.var_outside_temperature.get(),
                                 repr(float(temperature)).removesuffix(".0"))
                self.assertEqual(self.panel.var_outside_pressure.get(), pressure)

    def test_a_g4_air_file_shows_air_and_saves_byte_identical(self):
        self.open()
        self.assertEqual(self.config()["world"]["material"], "G4_AIR")
        plain = self.save("plain.json")
        self.assertEqual(self.panel.outside_gas.get(), "Air")
        self.assertEqual(self.panel.var_outside_temperature.get(), "293.15")
        self.assertIn("Geant4's own air (G4_AIR)", self.said())
        for key in ("temperature", "pressure", "density"):
            var = getattr(self.panel, f"var_outside_{key}")
            var.set(var.get())
        self.assertFalse(self.panel.commit_outside())
        self.assertEqual(self.save("passed.json"), plain)
        self.assertEqual(self.panel.undo_stack, [])
        self.assertIn("Outside: Air, 293.15 K", self.ws.outside_button.cget("text"))


class TheDensitySaysHowItWasFound(Window):

    def test_the_ideal_gas_is_said_with_its_range(self):
        self.open()
        self.set_outside("Argon", "300", "200")
        text = self.panel.outside_density.cget("text")
        self.assertIn("worked out as an ideal gas", text)
        self.assertIn("within 1% of ideal", text)
        self.assertNotIn("State the density yourself", text)

    def test_carbon_dioxide_at_100_bar_is_warned_and_offered_a_stated_density(self):
        self.open()
        self.set_outside("Carbon dioxide", "293.15", "10000")
        text = self.panel.outside_density.cget("text")
        self.assertIn("from ideal", text)
        self.assertIn("State the density yourself", text)

    def test_a_stated_density_wins_is_yours_and_survives_a_save(self):
        self.open()
        self.set_outside("Carbon dioxide", "293.15", "10000", density="0.8")
        world = self.config()["world"]["material"]
        self.assertEqual(world, "Outside_Carbon_dioxide_stated")
        entry = next(m for m in self.config()["custom_materials"] if m["name"] == world)
        self.assertEqual(entry["density"], 0.8)
        self.assertIn("YOURS", self.panel.outside_density.cget("text"))
        self.assertIn("not worked out", self.panel.outside_density.cget("text"))
        self.assertEqual(self.panel.var_outside_pressure.get(), "")
        self.save("stated.json")
        self.open(os.path.join(self.folder, "stated.json"))
        self.assertEqual(self.panel.var_outside_density.get(), "0.8")
        self.assertIn("YOURS", self.panel.outside_density.cget("text"))


class TheGasReachesGeant4(Window):

    def test_the_detector_and_the_transport_config_carry_it(self):
        self.open()
        self.set_outside("Argon", "300", "200")
        config = self.config()
        code = g4gen._gen_detector_cc(config)
        density = next(m for m in config["custom_materials"]
                       if m["name"] == "Outside_Argon")["density"]
        self.assertIn(f'new G4Material("Outside_Argon", {float(density)}*g/cm3, 1, '
                      'kStateGas, 300.0*kelvin)', code)
        self.assertIn("new G4LogicalVolume(solidWorld, mat_Outside_Argon", code)
        self.assertAlmostEqual(density, g4spatialpage.ideal_gas_density("Argon", 300.0, 2e5))
        field = object.__new__(g4field.Geant4Field)
        field.runtime_config, field.spec, field._request_geometry = None, self.ws.spec, None
        field.runtime_regions = None
        field._regions = lambda: []
        made = field._transport_config()
        self.assertEqual(made["world"]["material"], "Outside_Argon")
        entry = next(m for m in made["custom_materials"] if m["name"] == "Outside_Argon")
        self.assertEqual((entry["density"], entry["temperature"], entry["phase"]),
                         (density, 300.0, "gas"))

    def test_vacuum_is_g4_galactic_and_undoes(self):
        self.open()
        start = self.state()
        self.assertTrue(self.set_outside("Nothing (vacuum)"))
        self.assertEqual(self.config()["world"]["material"], "G4_Galactic")
        self.assertIn("Outside: vacuum", self.ws.outside_button.cget("text"))
        self.panel.undo()
        self.assertEqual(self.state(), start)


class ItSaysWhatItDoesNotSet(Window):

    def expected(self, name):
        with open(os.path.join(STUDIES, name), encoding="utf-8") as fh:
            data = json.load(fh)
        out = []
        settings = g4spatialpage.AMBIENT_SETTINGS
        for domain in data.get("domains", []):
            key = settings.get((domain["capability"], domain["method"]))
            if key is not None:
                out.append((domain["capability"], domain["method"],
                            domain.get("params", {}).get(key)))
        return out

    def test_the_words_and_each_heat_methods_own_setting(self):
        for name in ("06_battery_runaway.json", "18_hypersonic.json",
                     "19_satellite.json", "05_dry_cask.json", "13_bioreactor.json"):
            with self.subTest(study=name):
                self.open(os.path.join(STUDIES, name))
                self.assertIn("does not set the surroundings' temperature for heat",
                              self.said())
                shown = self.panel.outside_ambients
                expected = self.expected(name)
                self.assertEqual(len(shown), len(expected))
                for (method, _where, _label, value, unit), (cap, meth, stated) in zip(
                        shown, expected):
                    self.assertEqual(method, f"{cap}.{meth}")
                    self.assertEqual(unit, "K")
                    if stated is not None:
                        self.assertEqual(value, stated)
        self.open(os.path.join(STUDIES, "19_satellite.json"))
        self.assertEqual([v for *_r, v, _u in self.panel.outside_ambients], [4.0])

    def test_a_worlds_temperature_changes_no_heat_number(self):
        def final(world_gas, ambient):
            cfg = g4gen.default_config()
            cfg["volumes"] = [{"name": "Core", "shape": "box",
                               "params": {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0},
                               "unit": "cm", "material": "G4_WATER", "mother": "World",
                               "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm"}]
            if world_gas:
                g4spatialpage.write_outside(cfg, "Air", 600.0, 101325.0)
            spec = g4regions.SystemSpec.from_config(cfg)
            spec.regions["Core"].mixture = g4molecule.material("Light water").mixture()
            model = g4system.System("c7")
            model.solver.update({"integrator": "ros2", "t_end": 600.0, "dt": 10.0})
            radiating = g4domain.DOMAINS["radiative_exchange.gray_ambient"](
                where=["Core"], params={"ambient_temperature": ambient, "mode": "radiation",
                                        "area": 0.06, "emissivity": 0.9})
            coupled = g4domain.CoupledModel("model", spec, [g4domain.HeatLumped(), radiating])
            coupled.use_temperature_curves = False
            model.add(coupled)
            coupled.configure()
            model.add(g4blocks.Constant("q", {"value": 3000.0}))
            model.connect("q", "out", "model", "heat_source@Core")
            return model.run().final("model:Core:T")
        base = final(False, 293.15)
        self.assertEqual(final(True, 293.15), base)          # a 600 K World: nothing
        self.assertNotEqual(final(False, 600.0), base)       # the method's own: moves it


class RefusalsAndUndo(Window):

    def test_a_value_that_does_not_read_changes_nothing_and_is_said(self):
        self.open()
        start = self.state()
        for temperature, pressure, density, words in (
                ("-5", "101.325", "", "above 0 K"), ("cold", "101.325", "", "number"),
                ("293.15", "0", "", "above 0"), ("293.15", "lots", "", "number"),
                ("293.15", "101.325", "0", "above 0")):
            with self.subTest(T=temperature, p=pressure, d=density):
                self.panel.outside_gas.set("Argon")
                self.panel.var_outside_temperature.set(temperature)
                self.panel.var_outside_pressure.set(pressure)
                self.panel.var_outside_density.set(density)
                self.assertFalse(self.panel.commit_outside())
                self.assertIn(words, self.panel.messages["outside"].cget("text"))
                self.assertEqual(self.state(), start)

    def test_each_change_undoes_to_the_same_bytes(self):
        self.open()
        start = self.state()
        for label, change in (("a gas", lambda: self.set_outside("Helium", "293.15", "101.325")),
                              ("a temperature", lambda: self.set_outside("Air", "350", "101.325")),
                              ("a stated density", lambda: self.set_outside("Air", "293.15", "1", "0.0013")),
                              ("the world's size", lambda: self.panel.commit_world("x") if
                               self.panel.var_world_x.set("777") is None else False)):
            with self.subTest(change=label):
                self.ws._select_outside()
                self.assertTrue(change(), label)
                self.assertNotEqual(self.state(), start)
                self.panel.undo()
                self.assertEqual(self.state(), start)
        self.assertEqual(self.panel.undo_stack, [])

    def test_the_worlds_size_is_shown_full_and_kept_half(self):
        self.open()
        world = self.config()["world"]
        self.assertEqual(float(self.panel.var_world_x.get()), float(world["half_x"]) * 2)
        self.panel.var_world_y.set("12.5")
        self.assertTrue(self.panel.commit_world("y"))
        self.assertEqual(self.config()["world"]["half_y"], 6.25)
        self.panel.var_world_z.set("-1")
        self.assertFalse(self.panel.commit_world("z"))
        self.assertIn("above 0", self.panel.messages["world"].cget("text"))


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nTHE OUTSIDE SAYS WHAT IT SETS AND WHAT IT DOES NOT")
    sys.exit(0 if outcome.wasSuccessful() else 1)
