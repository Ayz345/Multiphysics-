"""
Stage 9, M5 P-4 (GATE_M5_P4_RULING_CODE_WORD): a stated reactivity path (form a2) in PointKinetics, the KRUSTY
driver's M5_P6_RUNS (R60_PATH, and its rehearsal R60_PATH_SMOKE) and the reader's J5 against the path - composed and
run on a lumped model only, never a run of record.

- T1 (word d.i): a lumped model, no transport (test_prompt.py's way): at each sample the published reactivity port
  equals the path's value at that t plus the block's terms (none here), to J5's own eps; the end value is the total;
  the held ends hold (before the first t and after the last).
- T2 (d.ii): without a path the external term is exactly the old expression: an engine's number wins, the stated
  scalar is the fallback.
- T3 (d.iii): a path stated beside an engine's reactivity_external is refused, naming both; a malformed path is
  refused.
- T4 (d.iv): M5_P6_RUNS held whole (its literals re-made from BETA_PAPER, R155_P0's turnover and Fig. 12's peak);
  R60_PATH composed prints its constants and its path, its connection is R155_P0's key for key; R155_P0 composes
  with no path (its constants line as before); the merges take M5_P6_RUNS after M5_P3_RUNS.

    .venv-engines/Scripts/python.exe -B tests/test_krusty_m5_p4_path.py
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.chdir(ROOT)

import g4domain  # noqa: E402
import g4gen  # noqa: E402
import g4molecule  # noqa: E402
import g4regions  # noqa: E402
import g4system  # noqa: E402
import read_krusty_free_run as reader  # noqa: E402
import run_krusty_free_run as driver  # noqa: E402

KINETICS = ROOT / "examples/engines/krusty/kinetics_groups.json"


def lumped(path, t_end=5.0, dt=0.05):
    """A lumped Core with point kinetics on a stated path and nothing else moving the reactivity."""
    cfg = g4gen.default_config()
    cfg["volumes"] = [
        {"name": "Core", "shape": "tube", "params": {"rmin": 0.0, "rmax": 5.0, "half_z": 10.0}, "unit": "cm",
         "material": "G4_WATER", "mother": "World", "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "color": "0.2 0.5 1 0.5", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(cfg)
    spec.regions["Core"].mixture = g4molecule.material("UO2, 4.95% enriched").mixture()
    model = g4system.System("path")
    model.solver.update({"integrator": "ros2", "t_end": t_end, "dt": dt})
    kinetics = g4domain.PointKinetics(where=["Core"], params={"rated_power": 1.0e3,
                                                              "reactivity_external_path": path})
    coupled = g4domain.CoupledModel("model", spec, [g4domain.HeatLumped(where=["Core"]), kinetics])
    coupled.use_temperature_curves = False
    model.add(coupled)
    coupled.configure()
    return model.run()


class FakeModel:
    def __init__(self, coefficients):
        self.coefficients = dict(coefficients)

    def coefficient(self, name, default=0.0):
        return float(self.coefficients.get(name, default))


class T1ThePathOnALumpedModel(unittest.TestCase):

    def test_the_port_follows_the_path_and_the_ends_hold(self):
        path = [[1.0, 0.0005], [2.0, 0.001], [3.0, 0.002]]
        result = lumped(path)
        rho = result.series("model.reactivity@Core")
        self.assertGreater(len(result.t), 50)
        for t, published in zip(result.t, rho):
            expected, bound = reader.published_reactivity({}, reader.path_value(path, t))
            self.assertLessEqual(abs(published - expected), bound, (t, published, expected))
        before = [r for t, r in zip(result.t, rho) if t < 1.0]
        after = [r for t, r in zip(result.t, rho) if t > 3.0]
        self.assertTrue(before and after)
        self.assertTrue(all(r == 0.0005 * 1e5 for r in before), before[:3])
        self.assertTrue(all(r == 0.002 * 1e5 for r in after), after[:3])
        self.assertEqual(rho[-1], 0.002 * 1e5)

    def test_the_reader_and_the_domain_give_one_value(self):
        kinetics = g4domain.PointKinetics(params={"reactivity_external_path": [[0.0, 1e-3], [480.0, 4e-3]]})
        for t in (-5.0, 0.0, 1.0, 239.5, 480.0, 1e5):
            self.assertEqual(kinetics._external(FakeModel({}), t),
                             reader.path_value([[0.0, 1e-3], [480.0, 4e-3]], t), t)


class T2TheScalarUnchanged(unittest.TestCase):

    def test_no_path_reads_as_before(self):
        kinetics = g4domain.PointKinetics(params={"reactivity_external": 0.0010205})
        for t in (0.0, 100.0):
            self.assertEqual(kinetics._external(FakeModel({}), t), 0.0010205)
            self.assertEqual(kinetics._external(FakeModel({"reactivity_external": 0.002}), t), 0.002)
        self.assertEqual(g4domain.PointKinetics(params={})._external(FakeModel({}), 0.0), 0.0)


class T3Refusals(unittest.TestCase):

    def test_a_path_beside_an_engines_number_is_refused(self):
        kinetics = g4domain.PointKinetics(params={"reactivity_external_path": [[0.0, 1e-3], [1.0, 2e-3]]})
        with self.assertRaises(g4system.SystemError) as caught:
            kinetics._external(FakeModel({"reactivity_external": 1e-3}), 0.5)
        self.assertIn("reactivity_external_path", str(caught.exception))
        self.assertIn("engine reported reactivity_external", str(caught.exception))

    def test_a_malformed_path_is_refused(self):
        for path in ([[0.0, 1e-3]], [[0.0, 1e-3], [0.0, 2e-3]], [[1.0, 1e-3], [0.5, 2e-3]], [[0.0, "x"], [1.0, 0.0]],
                     [[0.0, 1e-3, 5.0], [1.0, 2e-3]], 3.0):
            kinetics = g4domain.PointKinetics(params={"reactivity_external_path": path})
            with self.assertRaises(g4system.SystemError, msg=repr(path)):
                kinetics._external(FakeModel({}), 0.5)


def composed(run_id):
    out = Path(tempfile.mkdtemp(prefix=f"test_krusty_m5_p4_path_{run_id}_")) / "run"
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        made = driver.compose(run_id, out, KINETICS)
    return made, printed.getvalue().split("\n")


class T4TheDriver(unittest.TestCase):

    def test_m5_p6_runs_whole(self):
        r155 = 15.5 / 100 * driver.BETA_PAPER
        r60 = 60 / 100 * driver.BETA_PAPER
        t_s = 690.0 + (10 - 8.865398) * 60
        self.assertEqual((repr(r155), repr(r60), repr(t_s), repr(t_s + 480.0)),
                         ("0.0010075", "0.0039", "758.07612", "1238.07612"))
        base = driver.M5_P3_RUNS["R155_P0"]
        self.assertEqual(driver.M5_P6_RUNS, {
            "R60_PATH": dict(base, t_end=21600.0,
                             reactivity_external_path=[[0.0, r155], [t_s, r155], [t_s + 480.0, r60], [21600.0, r60]]),
            "R60_PATH_SMOKE": dict(base, mesh_size=0.01, shape="uniform", t_end=120.0,
                                   reactivity_external_path=[[0.0, r155], [30.0, r155], [90.0, r60], [120.0, r60]])})
        for table in (driver.VARIANTS, driver.RECORD_RUNS, driver.A2_RUNS, driver.FIX_M3_RUNS, driver.FIX_M4_RUNS,
                      driver.M4_T6_RUNS, driver.M4_T5_RUNS, driver.M5_P3_RUNS):
            for name in driver.M5_P6_RUNS:
                self.assertNotIn(name, table)
            for entry in table.values():
                self.assertNotIn("reactivity_external_path", entry)

    def test_r60_path_composed_and_r155_p0_as_before(self):
        made, lines = composed("R60_PATH")
        base, base_lines = composed("R155_P0")
        path = driver.M5_P6_RUNS["R60_PATH"]["reactivity_external_path"]
        constants = [x for x in lines if x.startswith("   the run's constants: ")]
        self.assertEqual(len(constants), 1)
        self.assertIn("; t_end 21600.0 s;", constants[0])
        self.assertIn("reactivity_external 0.0010075 (100.7500 pcm)", constants[0])
        self.assertTrue(constants[0].endswith("mesh_size 0.005"), constants[0][-40:])
        said = [x for x in lines if x.startswith("   the stated path (M5 P-4, a2): ")]
        self.assertEqual(said, [f"   the stated path (M5 P-4, a2): reactivity_external_path {path!r}; the scalar "
                                "reactivity_external above is not used under it"])
        self.assertEqual(made[2]["params"]["reactivity_external_path"], path)
        self.assertNotIn("reactivity_external_path", base[2]["params"])
        self.assertFalse([x for x in base_lines if "stated path" in x])
        base_constants = [x for x in base_lines if x.startswith("   the run's constants: ")]
        self.assertEqual(constants[0].replace("t_end 21600.0", "t_end 1200.0"), base_constants[0])
        a = json.loads(Path(made[2]["connection"]).read_text(encoding="utf-8"))
        b = json.loads(Path(base[2]["connection"]).read_text(encoding="utf-8"))
        self.assertEqual(a, b)

    def test_the_merges_take_m5_p6_runs(self):
        source = (HERE / "run_krusty_free_run.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("**M5_P3_RUNS), **M5_P6_RUNS)"), 3)


if __name__ == "__main__":
    unittest.main()
