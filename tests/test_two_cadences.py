"""
Stage 9, M1-3g (the k-check smoke's record K_CHECK_SMOKE_RECORD_e356475.txt, a FINDING; Gate's ruling
GATE_M1_3G_WORD_MSG.txt, route (A)): two engines each called only at some steps - every N > 1 (M1-2a) or at named
times (M1-3a) - in one study. Each block's answered_at is its own record of which call its held answers are, keyed
"<block>.answered_at", read by nothing; the compile's one-writer rule took two blocks' answered_at for two writers of
one quantity and refused the study (the smoke's shape use every 12 beside its k-check use at [0, 60]). Its port now
says it is a block's own record, read by nothing: the one-writer rule passes it by, and anything that would read it
is refused by name.

- G1: two cadenced stand-ins on a box, one every 2 (heat_source), one at [0, 15] (k_live and its sigma), 20 s at dt
  5 s: the compile has no problem; each block's answered_at port says it is its own record, and no other port does.
- G2: they run; each block keeps its OWN answered_at series - the latest call at or before each sample - and the two
  differ, as their cadences do.
- G3: the saved run reopens both, value for value.
- G4: an engine that would read answered_at is refused by name; so is a domain requiring it.
- G5 (a pin): a study with ONE cadenced engine compiles with no problem and records its answered_at as before.

    python tests/test_two_cadences.py
"""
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
import g4gen  # noqa: E402
import g4molecule  # noqa: E402
import g4regions  # noqa: E402
import g4runfile  # noqa: E402
import g4study  # noqa: E402
import g4studytypes  # noqa: E402

DT, T_END = 5.0, 20.0
EVERY_CALLS = [0.0, 10.0]                       # every 2 on dt 5 over 4 steps: steps 1 and 3
AT = [0.0, 15.0]


def one_box():
    config = g4gen.default_config()
    config["volumes"] = [{"name": "Core", "shape": "box", "mother": "World", "unit": "cm",
                          "params": {"half_x": 1, "half_y": 1, "half_z": 1}, "pos": {"x": 0, "y": 0, "z": 0},
                          "pos_unit": "cm", "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Core"].mixture = g4molecule.Mixture([(g4molecule.lookup("Fe"), 1)], density=7.8)
    return spec


def a_study(both=True, reader=False):
    study = g4study.Study("two_cadences")
    study.goals = [g4study.Goal(quantity="temperature", where=["Core"])]
    study.engine_uses = [g4study.EngineUse(
        "analytic", usage="per_step", produces=["heat_source"],
        params={"formulas": {"heat_source": "7.0 + t"}, "where": ["Core"], "every": 2})]
    if both:
        study.engine_uses.append(g4study.EngineUse(
            "analytic", usage="per_step", produces=["k_live", "k_live_sigma"],
            params={"formulas": {"k_live": "1.0 + 1e-4 * t", "k_live_sigma": "1e-5"}, "where": ["Core"],
                    "at": list(AT)}))
    if reader:
        study.engine_uses.append(g4study.EngineUse(
            "analytic", usage="per_step", produces=["neutron_power"],
            params={"formulas": {"neutron_power": "answered_at"}, "needs": ["answered_at"], "where": ["Core"]}))
    for use in study.engine_uses:
        use.pinned = True
    study.schedule.update(t_end=T_END, dt=DT)
    return study


def compiled(study):
    spec = one_box()
    study.resolve(g4catalog.SystemView(spec))
    return g4compile.compile_study(study, spec), spec


def ran(study):
    spec = one_box()
    study.resolve(g4catalog.SystemView(spec))
    best = g4studytypes.run_study(study, spec).best()
    return best


def held(calls, t):
    return max(c for c in calls if c <= float(t) + 1e-9)


class TwoCadencedEnginesCompile(unittest.TestCase):

    def test_g1_no_problem_and_each_answered_at_is_its_own_record(self):
        plan, _spec = compiled(a_study())
        self.assertEqual(plan.problems, [])
        for block in plan.engines.values():
            ports = {p.name: p for p in block.output_specs()}
            with self.subTest(block=block.name):
                self.assertIn("answered_at", ports)
                self.assertIs(getattr(ports["answered_at"], "own_record", None), True)
                self.assertEqual([n for n, p in ports.items() if getattr(p, "own_record", False)], ["answered_at"])


class EachKeepsItsOwnSeries(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.best = ran(a_study())

    def test_g2_two_series_each_its_own_cadence(self):
        self.assertIsNotNone(self.best, "the study did not run")
        blocks = [block.name for block in self.best.plan.engines.values()]
        t = list(self.best.result.t)
        series = {b: list(self.best.result.series(f"{b}.answered_at")) for b in blocks}
        expected = [[held(EVERY_CALLS, time) for time in t], [held(AT, time) for time in t]]
        self.assertEqual(sorted(series.values()), sorted(expected))
        self.assertNotEqual(*series.values())

    def test_g3_the_saved_run_reopens_both(self):
        self.assertIsNotNone(self.best, "the study did not run")
        blocks = [block.name for block in self.best.plan.engines.values()]
        with tempfile.TemporaryDirectory() as folder:
            g4runfile.save(self.best.plan, self.best.result, folder=folder)
            back = g4runfile.load(folder)
            for b in blocks:
                with self.subTest(block=b):
                    self.assertEqual(list(back.series(f"{b}.answered_at")),
                                     list(self.best.result.series(f"{b}.answered_at")))


class NothingReadsIt(unittest.TestCase):

    def test_g4_an_engine_reading_answered_at_is_refused_by_name(self):
        plan, _spec = compiled(a_study(reader=True))
        said = " ".join(plan.problems)
        self.assertIn("would read answered_at", said)
        self.assertIn("its own record, read by nothing", said)

    def test_g4_a_domain_requiring_answered_at_is_refused_by_name(self):
        plan, _spec = compiled(a_study())
        domains = plan.coupled.domains
        self.assertTrue(domains, "the box study compiles a domain")
        cls = type(domains[0])
        with mock.patch.object(cls, "REQUIRES", tuple(getattr(cls, "REQUIRES", ())) + ("answered_at",)):
            plan, _spec = compiled(a_study())
        said = " ".join(plan.problems)
        self.assertIn("would read answered_at", said)
        self.assertIn("its own record, read by nothing", said)
        self.assertIn("the model's", said)


class OneCadenceIsAsItWas(unittest.TestCase):

    def test_g5_one_cadenced_engine_as_before(self):
        plan, _spec = compiled(a_study(both=False))
        self.assertEqual(plan.problems, [])
        best = ran(a_study(both=False))
        self.assertIsNotNone(best)
        block = next(iter(best.plan.engines.values())).name
        self.assertEqual(list(best.result.series(f"{block}.answered_at")),
                         [held(EVERY_CALLS, time) for time in best.result.t])


if __name__ == "__main__":
    print("TWO CADENCES: EACH ENGINE'S ANSWERED_AT ITS OWN RECORD, READ BY NOTHING")
    unittest.main(verbosity=1)
