"""
Stage 9, M1-3b (C:/dev/stage9_measurements/m1/m1_3/M1_3_READING.md (c); Gate's ruling GATE_M1_3_READING_WORD_MSG.txt):
k_live is its own quantity. A live OpenMC's k was not kept: a block declares ports for what its use wants, and the
live use wants heat_source; its sigma went to the model's one shared monte_carlo_std_dev coefficient, overwritten by
any other OpenMC block and no series. The k checks need both, as series, read by nothing: k_eff keeps its one writer
(the precompute), and the reactivity stays the sensitivities'.

- B1: the catalogue holds k_live and k_live_sigma, global and dimensionless, and the OpenMC bridge produces them.
- B2: the bridge's answer: from a statepoint's k and its std dev, k_live and k_live_sigma where wanted, and nothing
  where not (g4native.k_live_values; the real door is M1-3's smoke's).
- B3: the free run's study with a k-check OpenMC use (at [0, 300], producing k_live and k_live_sigma) compiles with
  no problem of it; k_eff keeps the precompute as its one writer; the k-check block has its two ports, and no wire
  leaves it.
- B4: an engine that would READ k_live is refused by name: it is a check's own number, read by nothing.
  - B4b (Gate's widening, GATE_M1_3B_WORD_MSG.txt): a DOMAIN requiring it, so that the model would read it, is
    refused the same way.
  - B4c (a pin): no domain class and no catalogue method requires k_live or k_live_sigma today.
- B5: both are recorded as ports, sample by sample, and the saved run reopens with both series (an analytic stand-in
  answering them at named times on a box).

    python tests/test_k_live.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import g4catalog  # noqa: E402
import g4compile  # noqa: E402
import g4domain  # noqa: E402
import g4engine  # noqa: E402
import g4gen  # noqa: E402
import g4molecule  # noqa: E402
import g4native  # noqa: E402
import g4regions  # noqa: E402
import g4runfile  # noqa: E402
import g4study  # noqa: E402
import g4studytypes  # noqa: E402

STUDY = ROOT / "examples/engines/krusty_free_run_study.json"
DT, STEPS = 5.0, 10


def k_check_study():
    """The free run's study with a k-check OpenMC use beside it, its connection in a temp folder."""
    folder = Path(tempfile.mkdtemp(prefix="test_k_live_"))
    connection = json.loads((ROOT / "examples/engines/krusty.json").read_text(encoding="utf-8"))
    connection.update({"where": ["Fuel"], "carry_state": True, "restart": {"inactive": 20},
                       "temperature_method": "interpolation"})
    path = folder / "openmc_k_check.json"
    path.write_text(json.dumps(connection, indent=1), encoding="utf-8")
    study = g4study.Study.load(str(STUDY))
    use = g4study.EngineUse("openmc", usage="per_step", produces=["k_live", "k_live_sigma"],
                            params={"config": str(path), "at": [0.0, 300.0], "lag": {"temperature": 1},
                                    "where": ["Fuel"]})
    use.pinned = True
    study.engine_uses.append(use)
    return study, use


def one_box():
    config = g4gen.default_config()
    config["volumes"] = [{"name": "Core", "shape": "box", "mother": "World", "unit": "cm",
                          "params": {"half_x": 1, "half_y": 1, "half_z": 1}, "pos": {"x": 0, "y": 0, "z": 0},
                          "pos_unit": "cm", "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Core"].mixture = g4molecule.Mixture([(g4molecule.lookup("Fe"), 1)], density=7.8)
    return spec


def box_study(reader=False):
    study = g4study.Study("k_live")
    study.goals = [g4study.Goal(quantity="temperature", where=["Core"])]
    study.engine_uses = [g4study.EngineUse(
        "analytic", usage="per_step", produces=["k_live", "k_live_sigma", "heat_source"],
        params={"formulas": {"k_live": "1.0 + 1e-4 * t", "k_live_sigma": "1e-5 + 1e-8 * t", "heat_source": "7.0"},
                "where": ["Core"], "at": [0.0, 15.0, 30.0]})]
    if reader:
        study.engine_uses.append(g4study.EngineUse(
            "analytic", usage="per_step", produces=["neutron_power"],
            params={"formulas": {"neutron_power": "k_live"}, "needs": ["k_live"], "where": ["Core"]}))
    for use in study.engine_uses:
        use.pinned = True
    study.schedule.update(t_end=DT * STEPS, dt=DT)
    return study


class KLiveIsAQuantity(unittest.TestCase):

    def test_b1_the_catalogue_and_the_bridge(self):
        for name in ("k_live", "k_live_sigma"):
            with self.subTest(quantity=name):
                q = g4catalog.QUANTITIES.get(name)
                self.assertIsNotNone(q, f"{name} is not in the catalogue")
                self.assertEqual((q.unit, q.scope), ("", "global"))
                self.assertIn(name, g4native.OpenMCAdapter.PRODUCES)

    def test_b2_the_bridge_answers_them_where_wanted(self):
        self.assertEqual(g4native.k_live_values(1.0241, 0.00007, {"k_live", "k_live_sigma"}),
                         {"k_live": 1.0241, "k_live_sigma": 0.00007})
        self.assertEqual(g4native.k_live_values(1.0241, 0.00007, {"k_live"}), {"k_live": 1.0241})
        self.assertEqual(g4native.k_live_values(1.0241, 0.00007, {"heat_source"}), {})


class KLiveIsReadByNothing(unittest.TestCase):

    def test_b3_the_k_check_use_compiles_and_nothing_reads_it(self):
        study, use = k_check_study()
        plan = g4compile.compile_study(study, study.spec())
        mine = [p for p in plan.problems if "k_live" in p or use.id in p]
        self.assertEqual(mine, [], plan.problems)
        writers = [u.label() for u in study.engine_uses if "k_eff" in u.produces]
        self.assertEqual(len(writers), 1)
        block = plan.engines[use.id]
        ports = {p.name for p in block.output_specs()}
        self.assertTrue({"k_live", "k_live_sigma"} <= ports, ports)
        self.assertEqual([c for c in plan.model.connections if c.src == block.name], [])

    def test_b4_a_reader_of_k_live_is_refused_by_name(self):
        said = " ".join(g4compile.compile_study(box_study(reader=True), one_box()).problems)
        self.assertIn("k_live is a check's own number, read by nothing", said)


class TheModelReadsItNeither(unittest.TestCase):

    def test_b4b_a_domain_requiring_k_live_is_refused_by_name(self):
        spec = one_box()
        study = box_study()
        domains = g4compile.compile_study(study, spec).coupled.domains
        self.assertTrue(domains, "the box study compiles a domain")
        cls = type(domains[0])
        with mock.patch.object(cls, "REQUIRES", tuple(getattr(cls, "REQUIRES", ())) + ("k_live",)):
            said = " ".join(g4compile.compile_study(box_study(), one_box()).problems)
        self.assertIn("k_live is a check's own number, read by nothing", said)
        self.assertIn("the model's", said)

    def test_b4c_no_domain_or_method_requires_it_today(self):
        reading = set(g4compile.READ_BY_NOTHING)
        classes, seen = [g4domain.Domain], set()
        while classes:
            cls = classes.pop()
            for sub in cls.__subclasses__():
                if sub not in seen:
                    seen.add(sub)
                    classes.append(sub)
        self.assertEqual(sorted(c.__name__ for c in seen if reading & set(getattr(c, "REQUIRES", ()))), [])
        methods = [(cap.id, m.id) for cap in g4catalog.CAPABILITIES for m in cap.methods
                   if reading & set(getattr(m, "requires", ()) or ())]
        self.assertEqual(methods, [])


class KLiveIsRecorded(unittest.TestCase):

    def test_b5_both_series_recorded_and_reopened(self):
        spec = one_box()
        study = box_study()
        study.resolve(g4catalog.SystemView(spec))
        best = g4studytypes.run_study(study, spec).best()
        self.assertIsNotNone(best)
        block = next(iter(best.plan.engines.values())).name
        series = {name: list(best.result.series(f"{block}.{name}")) for name in ("k_live", "k_live_sigma")}
        # each sample holds the latest call at or before its t; an analytic formula's t is its call's t1 = t0 + dt
        held = [max(c for c in (0.0, 15.0, 30.0) if c <= t + 1e-9) + DT for t in best.result.t]
        self.assertEqual(series["k_live"], [1.0 + 1e-4 * t for t in held])
        self.assertEqual(series["k_live_sigma"], [1e-5 + 1e-8 * t for t in held])
        with tempfile.TemporaryDirectory() as folder:
            g4runfile.save(best.plan, best.result, folder=folder)
            back = g4runfile.load(folder)
            for name, values in series.items():
                self.assertEqual(list(back.series(f"{block}.{name}")), values)


if __name__ == "__main__":
    print("K_LIVE IS ITS OWN QUANTITY: RECORDED, WITH ITS SIGMA, AND READ BY NOTHING")
    unittest.main(verbosity=1)
