"""Quantitative regressions for schedules, reporting and engine snapshots."""

import math
import copy
import unittest
from types import SimpleNamespace

import g4blocks
import g4compile
import g4domain
import g4engine
import g4gen
import g4molecule
import g4motion
import g4nuc
import g4regions
import g4system


def specimen():
    config = g4gen.default_config()
    config["volumes"] = [{
        "name": "Body", "shape": "box", "unit": "cm",
        "params": {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0},
        "material": "G4_WATER", "mother": "World",
        "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
        "color": "0.2 0.5 1 0.5", "sensitive": False}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Body"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Water"), 1)], density=1.0, specific_heat=1000.0)
    spec.conduction = False
    return spec


def coupled(domains, spec=None):
    model = g4domain.CoupledModel("model", spec or specimen(), domains)
    model.configure()
    model.outputs(0.0, model.initial_state(), {})
    return model


class Energy(g4domain.Domain):
    PROVIDES = ("energy",)
    REQUIRES = ("heat_source",)

    def claim(self, model):
        model.claim(self, "energy", "Body", ["energy"], [0.0])

    def derivatives(self, model, t, y, dy, u):
        dy[model.find("energy", "Body")] += model.input(u, "heat_source", "Body")


class ScheduleAccuracy(unittest.TestCase):
    def test_profile_edges(self):
        cases = {
            "pulse": [2, 2.01, 9], "step": [2, 9],
            "ramp": [2, 2.01, 9], "exp": [2, 9],
            "table": [1, 3, 5, 9], "constant": [9],
        }
        for shape, expected in cases.items():
            source = g4nuc.ProfileSource(params={
                "shape": shape, "start": 2, "width": .01, "stop": 9,
                "points": [(1, 0), (3, 4), (5, 2)]})
            found, t = [], 0
            while True:
                t = source.next_discontinuity(None, t, 10)
                if t is None:
                    break
                found.append(t)
            self.assertEqual(found, expected)

    def test_long_train_is_lazy_and_keeps_both_edges(self):
        source = g4nuc.ProfileSource(params={
            "shape": "train", "start": .25, "period": 1, "width": .01,
            "value": 100.0})
        self.assertAlmostEqual(source.next_discontinuity(None, 1e12, 2e12), 1e12 + .25)
        self.assertAlmostEqual(source.next_discontinuity(None, .25, 5), .26)
        self.assertAlmostEqual(source.next_discontinuity(None, .26, 5), 1.25)
        self.assertEqual(source.value(.25), 100)
        self.assertEqual(source.value(math.nextafter(.25, -math.inf)), 0)
        self.assertEqual(source.value(.26), 0)

    def test_full_duty_train_only_has_start_and_stop(self):
        source = g4nuc.ProfileSource(params={
            "shape": "train", "start": 2, "period": 1, "width": 2, "stop": 8})
        self.assertEqual(source.next_discontinuity(None, 0, 10), 2)
        self.assertEqual(source.next_discontinuity(None, 2, 10), 8)

    def test_block_edges(self):
        step = g4blocks.Step("step", {"t_step": 3})
        ramp = g4blocks.Ramp("ramp", {"t_start": 2, "slope": 2, "limit": 6})
        pulse = g4blocks.Pulse("pulse", {"t_start": 2, "period": 1,
                                        "width": .01, "n_pulses": 2})
        table = g4blocks.Lookup("table", {"table": "0 0\n2 5\n3 0\n"})
        table.configure()
        self.assertEqual(step.next_discontinuity(0, 5), 3)
        self.assertEqual(ramp.next_discontinuity(2, 9), 5)
        self.assertEqual(pulse.next_discontinuity(2, 5), 2.01)
        self.assertEqual(pulse.next_discontinuity(4, 5), None)
        self.assertEqual(table.next_discontinuity(2, 5), 3)

    def test_narrow_pulse_integrates_one_joule(self):
        for integrator in ("rk45", "ros2", "rk4"):
            system = g4system.System("pulse energy")
            system.solver.update({"integrator": integrator, "t_end": 1,
                                  "dt": 1, "rtol": 1e-7, "atol": 1e-10})
            system.add(coupled([Energy(), g4nuc.ProfileSource(params={
                "shape": "pulse", "value": 100, "start": .5, "width": .01})]))
            result = system.run()
            self.assertAlmostEqual(result.final("model:Body:energy"), 1.0, places=7)


class SnapshotAccuracy(unittest.TestCase):
    def test_evolved_inventory_conserves_mass_and_changes_density(self):
        spec = specimen()
        spec.transients = ["Hydrogen", "Dissolved oxygen"]
        spec.regions["Body"].motions = [g4motion.Motion("params.half_z", "5 * (1 + t)")]
        model = coupled([g4domain.SpeciesInventory(), g4domain.HeatLumped()], spec)
        original_mass = spec.regions["Body"].mass_kg()
        y = model.initial_state()
        base = model.find("moles", "Body")
        initial_water = y[base]
        y[base] = 0.0
        y[base + model.species.index("Hydrogen")] = initial_water
        y[base + model.species.index("Dissolved oxygen")] = initial_water / 2
        y[model.find("temperature", "Body")] = 450
        model.outputs(1, y, {})
        snap = g4compile._live_snapshots(model, 1, {})[0]
        self.assertAlmostEqual(snap.mass_kg, original_mass, places=12)
        self.assertAlmostEqual(snap.volume_m3, 0.002, places=12)
        self.assertAlmostEqual(snap.density, .5, places=12)
        self.assertEqual(snap.temperature, 450)
        self.assertAlmostEqual(snap.composition["Hydrogen"], 2/3)
        self.assertAlmostEqual(snap.composition["Dissolved oxygen"], 1/3)
        self.assertAlmostEqual(sum(snap.elements.values()), 1)
        self.assertAlmostEqual(snap.material["density"], .5)
        self.assertEqual(spec.regions["Body"].volume["params"]["half_z"], 5)
        self.assertEqual(spec.regions["Body"].mixture.fraction("Water"), 1)

    def test_feedback_geometry_uses_current_temperature_and_inventory(self):
        spec = specimen()
        spec.regions["Body"].motions = [g4motion.Motion("pos.z", "T_Body / 100 + n_Body_Water")]
        model = coupled([g4domain.SpeciesInventory(), g4domain.HeatLumped()], spec)
        y = model.initial_state()
        y[model.find("moles", "Body")] = 2
        y[model.find("temperature", "Body")] = 400
        model.outputs(1, y, {})
        self.assertEqual(model.geometry_at(1)["volumes"][0]["pos"]["z"], 6)

    def test_rate_limited_position_beats_demand(self):
        spec = specimen()
        spec.regions["Body"].motions = [g4motion.Motion("pos.z", "100")]
        model = coupled([g4domain.MotionRateLimited()], spec)
        y = model.initial_state()
        y[model.find("position", "Body")] = 3
        model.outputs(1, y, {})
        self.assertEqual(model.geometry_at(1)["volumes"][0]["pos"]["z"], 3)

    def test_snapshot_rejects_bad_inventory(self):
        model = coupled([g4domain.SpeciesInventory()])
        for amount in (float("nan"), -1):
            model.last_state[0] = amount
            with self.assertRaises(g4system.SystemError):
                g4compile._live_snapshots(model, 0, {})

    def test_inventory_roundoff_uses_configured_absolute_tolerance(self):
        model = coupled([g4domain.SpeciesInventory()])
        model.last_state[0] = -1e-10
        snap = g4compile._live_snapshots(model, 0, {}, {"atol": 1e-9})[0]
        self.assertEqual(snap.mass_kg, 0)
        with self.assertRaises(g4system.SystemError):
            g4compile._live_snapshots(model, 0, {}, {"atol_by_state": {"model:Body:Water": 1e-12}})

    def test_no_inventory_keeps_mass_when_geometry_expands(self):
        spec = specimen()
        spec.regions["Body"].motions = [g4motion.Motion("params.half_z", "5 * (1 + t)")]
        model = coupled([g4domain.HeatLumped()], spec)
        snapshot = g4compile._live_snapshots(model, 1, {})[0]
        self.assertAlmostEqual(snapshot.mass_kg, 1, delta=1e-14)
        self.assertAlmostEqual(snapshot.density, .5, delta=1e-14)


class DomainReporting(unittest.TestCase):
    def test_contact_geometry_restores_after_a_rejected_future_probe(self):
        config = specimen().config
        other = copy.deepcopy(config["volumes"][0])
        other["name"] = "Other"
        other["pos"]["x"] = 10
        config["volumes"].append(other)
        spec = g4regions.SystemSpec.from_config(config)
        for region in spec.regions.values():
            region.mixture = g4molecule.Mixture([(g4molecule.lookup("Water"), 1)], density=1)
        spec.regions["Other"].motions = [g4motion.Motion("pos.x", "10 + t")]
        model = coupled([g4domain.HeatLumped()], spec)
        state = model.initial_state()
        model.derivatives(0, state, {})
        original = list(model.interfaces)
        self.assertTrue(original)
        model.derivatives(1, state, {})
        self.assertEqual(model.interfaces, [])
        model.derivatives(0, state, {})
        self.assertEqual(model.interfaces, original)

    def test_published_rod_reactivity_uses_current_time(self):
        spec = specimen()
        spec.regions["Body"].motions = [g4motion.Motion("pos.z", "t")]
        kinetics = g4domain.PointKinetics(params={"rod_body": "Body", "alpha_rod": .001})
        model = coupled([kinetics], spec)
        out = model.outputs(5, model.initial_state(), {})
        self.assertAlmostEqual(out["reactivity@Body"], 500)

    def test_deposited_heat_is_not_counted_twice(self):
        model = coupled([g4domain.HeatLumped(),
                         g4nuc.ProfileDose(params={"shape": "constant", "value": 5})])
        model.dose_in_heat_source.add("Body")
        y = model.initial_state()
        # External 10 Gy/s in 1 kg is already included in external 10 W;
        # independent scheduled 5 Gy/s contributes another 5 W.
        dy = model.derivatives(0, y, {"heat_source@Body": 10, "dose_rate@Body": 10})
        self.assertAlmostEqual(dy[0] * 1000, 15)

    def test_compiler_marks_shared_engine_deposition(self):
        model = coupled([g4domain.HeatLumped()])
        system = g4system.System("duplicate deposition")
        system.add(model)
        adapter = g4engine.AnalyticAdapter("transport", produces=["heat_source", "dose_rate"],
                                           formulas={"heat_source": "10", "dose_rate": "10"})
        engine = g4engine.EngineBlock("engine", adapter, "per_step", regions=["Body"],
                                      wants=[("heat_source", "Body"), ("dose_rate", "Body")])
        system.add(engine)
        for quantity in ("heat_source", "dose_rate"):
            system.connect("engine", quantity + "@Body", "model", quantity + "@Body")
        plan = SimpleNamespace(model=system, coupled=model, engines={"engine": engine})
        # One adapter can report independent heating and radiation: sharing
        # an engine alone does not establish that their energies are identical.
        g4compile._mark_deposited_heat(plan)
        self.assertEqual(model.dose_in_heat_source, set())
        adapter.params["heat_includes_dose"] = True
        g4compile._mark_deposited_heat(plan)
        self.assertEqual(model.dose_in_heat_source, {"Body"})


if __name__ == "__main__":
    unittest.main()
