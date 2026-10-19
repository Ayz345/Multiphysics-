"""
Stage 8, M2-14d (Gate's ruling of 23:13): a use's `where` is what it answers for, for EVERY adapter. The resolver read
it (g4study.EngineUse.regions) and the compile honoured it only for a bridge with options(); an analytic, table,
command or Geant4 use claimed its `where` and answered every body that holds matter - its value reaching a body the
user had stated something else for, silently. Measured on 1e9c57b: a stated 2 W heat load on Shell, an analytic use
whose where is Core producing heat_source 7.0, and Shell's temperature went from 300.288 K to 318.134 K.
What a use is HANDED stays the bridge's to say (Adapter.bodies_handed, M2-14b): Geant4 transports every volume and is
handed every body with matter (M2-14c refuses one left out).

    python tests/test_engine_where.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import g4catalog  # noqa: E402
import g4compile  # noqa: E402
import g4gen  # noqa: E402
import g4molecule  # noqa: E402
import g4regions  # noqa: E402
import g4study  # noqa: E402
import g4studytypes  # noqa: E402

def two_boxes():
    """Two iron boxes apart, Core and Shell, each holding matter."""
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": name, "shape": "box", "mother": "World", "unit": "cm",
         "params": {"half_x": 1, "half_y": 1, "half_z": 1}, "pos": {"x": x, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_WATER", "sensitive": True}
        for name, x in (("Core", 0.0), ("Shell", 5.0))]
    spec = g4regions.SystemSpec.from_config(config)
    for name in ("Core", "Shell"):
        spec.regions[name].mixture = g4molecule.Mixture([(g4molecule.lookup("Fe"), 1)], density=7.8)
    return spec


def block_of(engine, produces, params):
    """The one engine block a study of the two boxes compiles to, and the bodies it is handed."""
    spec = two_boxes()
    study = g4study.Study("where")
    study.goals = [g4study.Goal(quantity=produces[0], where=["Core"])]
    study.engine_uses = [g4study.EngineUse(engine, usage="per_step", produces=produces, params=params)]
    plan = g4compile.compile_study(study, spec)
    blocks = list(plan.engines.values())
    return plan, (blocks[0] if blocks else None)


def handed(block):
    return [s.name for s in block.snapshot_at(0.0, {})]


def shell_temperature(with_engine):
    """The measured case: a stated 2 W on Shell, its temperature the goal; with or without an analytic use whose
    where is Core and which produces heat_source 7.0."""
    spec = two_boxes()
    study = g4study.Study("where, measured")
    study.goals = [g4study.Goal(quantity="temperature", where=["Shell"])]
    study.loads = [g4study.Applied("heat_load", ["Shell"], 2.0, "2 W")]
    if with_engine:
        study.engine_uses = [g4study.EngineUse("analytic", usage="per_step", produces=["heat_source"],
                                               params={"formulas": {"heat_source": "7.0"}, "where": ["Core"]})]
        study.engine_uses[0].pinned = True
    study.schedule.update(t_end=100, dt=10)
    study.resolve(g4catalog.SystemView(spec))
    outcome = g4studytypes.run_study(study, spec)
    best = outcome.best()
    assert best is not None, outcome.describe()
    (value,) = [g4studytypes.goal_value(best.result, goal) for goal in study.goals]
    return value


class AUseAnswersOnlyWhereItSays(unittest.TestCase):

    def test_a_core_only_engine_leaves_the_shell_as_it_was(self):
        # on 1e9c57b: 300.28837016732336 K without the engine, 318.13429558563183 K with it
        self.assertEqual(shell_temperature(with_engine=True), shell_temperature(with_engine=False))

    def test_geant4_answers_at_its_where_and_is_still_handed_every_body_with_matter(self):
        plan, block = block_of("geant4", ["dose_rate"], {"where": ["Core"]})
        self.assertEqual(block.wants, [("dose_rate", "Core")])
        self.assertEqual(block.surrogate.regions, ["Core"])
        self.assertEqual(list(block.regions), ["Core"])
        self.assertEqual(handed(block), ["Core", "Shell"])

    def test_a_table_with_a_default_row_answers_at_its_where_only(self):
        table = Path(tempfile.mkdtemp(prefix="test_engine_where_")) / "table.json"
        table.write_text(json.dumps({"values": {"heat_source": {"*": 7.0}}}))
        plan, block = block_of("table", ["heat_source"], {"path": str(table), "where": ["Core"]})
        self.assertEqual(block.wants, [("heat_source", "Core")])
        self.assertEqual(handed(block), ["Core"])

    def test_a_use_with_no_where_is_unchanged(self):
        # the same on 1e9c57b and on the mend
        plan, block = block_of("geant4", ["dose_rate"], {})
        self.assertEqual(block.wants, [("dose_rate", "Core"), ("dose_rate", "Shell")])
        self.assertEqual(list(block.regions), ["Core", "Shell"])
        self.assertEqual(handed(block), ["Core", "Shell"])

    def test_a_where_naming_no_placed_body_is_refused_for_every_adapter(self):
        # the same on 46d88f5 and on the mend: the one rule for a name (g4study.names_refused, asked first in the
        # compile) refuses it for every adapter, before the compile's own where check is reached
        table = Path(tempfile.mkdtemp(prefix="test_engine_where_")) / "table.json"
        table.write_text(json.dumps({"values": {"heat_source": {"*": 7.0}}}))
        for engine, produces, params in (("analytic", ["heat_source"], {"formulas": {"heat_source": "7.0"}}),
                                         ("table", ["heat_source"], {"path": str(table)}),
                                         ("geant4", ["dose_rate"], {})):
            with self.subTest(engine=engine):
                plan, _block = block_of(engine, produces, dict(params, where=["Nowhere"]))
                self.assertEqual(plan.problems, [
                    f"the engine engine:{engine}:per_step (its study entry's where) names Nowhere, and there is no "
                    f"body called that. The bodies this geometry places are: Core, Shell."])


class AnEmptyWhereIsRefused(unittest.TestCase):
    """M2-14d's mend (Gate 23:59, question 4): `"where": []` had the resolver claim no body (EngineUse.regions keeps
    none of a list that names none) while the compile answered every body (an empty where read as unset). Measured on
    60f34b7: an analytic use with where [] put its 7 W on Shell, 318.134 K against 300.288 K - as if where were unset,
    while the resolver said the use claimed nothing. It is refused, in words, for every bridge."""

    def test_an_empty_where_is_refused_for_every_bridge(self):
        table = Path(tempfile.mkdtemp(prefix="test_engine_where_")) / "table.json"
        table.write_text(json.dumps({"values": {"heat_source": {"*": 7.0}}}))
        for engine, produces, params in (("analytic", ["heat_source"], {"formulas": {"heat_source": "7.0"}}),
                                         ("table", ["heat_source"], {"path": str(table)}),
                                         ("geant4", ["dose_rate"], {})):
            with self.subTest(engine=engine):
                plan, block = block_of(engine, produces, dict(params, where=[]))
                self.assertIsNone(block)
                self.assertEqual(plan.problems, [
                    f"engine:{engine}:per_step: an empty where answers for no body; leave it out to answer every "
                    f"body, or name the bodies it answers for."])


if __name__ == "__main__":
    print("A USE ANSWERS ONLY WHERE IT SAYS, WHATEVER ITS BRIDGE")
    unittest.main(verbosity=1)
