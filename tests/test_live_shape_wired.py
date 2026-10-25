"""
Stage 9, M1-2e-3 (C:/dev/stage9_measurements/m1/m1_2/m1_2e/M1_2E3_READING.md, G1, G2, (i)-(v); Gate's ruling
GATE_M1_2E3_WORD_MSG.txt, narrowed by its three conditions): the live shape wired. The free run's own study
(krusty_free_run_study.json) compiled with a live OpenMC per_step use publishing heat_source on its built mesh
(M1-2e-2), meshfem stating heat_shape "live" (M1-2e-1) and a map, and the lag on OpenMC's temperature (M1-2d-1). Under
"live" OpenMC's heat_source is the power's SHAPE, its watts never used: the one-writer rule, which protects an amount,
does not count it as a second source for a reader that takes q's shape alone and whose only wire of q from that engine
is the mesh wire. No run, no transport; nothing is written into the tree.

- W1: the shape wire, its map, "live" and the lag compile with no problems.
- W2: meshfem's heat_source@Fuel comes from the model alone; the mesh wire from OpenMC with the stated map, at lag 0;
  no wire of OpenMC's heat_source or its profile into meshfem. The plan says where the number and the shape come
  from, and labels OpenMC's own scalar heat_source as its tally normalisation, not the power.
- W3 (a pin): the step's groups are [[OpenMC], [meshfem]], the temperature into OpenMC at lag 1 - so meshfem's first
  call takes OpenMC's first answer, of t0 = 0.
- W4 (a pin): without the lag, the analysis refuses the cycle in its own words.
- W5: "live" with no engine publishing heat_source on a mesh for the body is refused at compile, naming the body and
  what is missing.
- P1 (a pin): meshfem WITHOUT "live", with the same two sources, is refused by the rule's own words.
- P2 (a pin): two engines each publishing heat_source on a mesh into one live reader are refused.
- P3 (a pin): beside the live meshfem, an engine that takes heat_source's AMOUNT from the model and OpenMC is refused
  as before.
- P4 (a guard of the new check, in the mend): with no model writer of heat_source, meshfem's number would come from
  the engine its shape comes from - refused by name.

    python tests/test_live_shape_wired.py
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

import g4compile  # noqa: E402
import g4study  # noqa: E402
import g4system  # noqa: E402

STUDY = ROOT / "examples" / "engines" / "krusty_free_run_study.json"
KRUSTY = ROOT / "examples" / "engines" / "krusty"
MAP = "conservative:linear-cell-interpolation"
FOLDER = Path(tempfile.mkdtemp(prefix="test_live_shape_wired_"))


def openmc_connection():
    connection = json.loads((ROOT / "examples" / "engines" / "krusty.json").read_text(encoding="utf-8"))
    connection.update({"follow": ["Fuel"], "carry_state": True, "restart": {"inactive": 5}, "where": ["Fuel"],
                       "temperature_method": "interpolation"})
    connection["regions"]["Fuel"].update({
        "tallies": {"heat_source": 2},
        "meshes": {"heat_source": {"cylindrical": {"r_bins": 7, "phi_bins": 64, "z_bins": 25}, "coverage": 0.999}}})
    path = FOLDER / "openmc_live.json"
    path.write_text(json.dumps(connection, indent=1), encoding="utf-8")
    return path


def meshfem_connection(live):
    """meshfem's own free-run connection, beside the test rather than the tree: its relative paths made absolute."""
    connection = json.loads((KRUSTY / "meshfem_free_run.json").read_text(encoding="utf-8"))
    for key in ("executable", "python"):
        connection[key] = str((KRUSTY / connection[key]).resolve())
    if live:
        connection["heat_shape"] = "live"
    else:
        connection["heat_shape"]["path"] = str((ROOT / connection["heat_shape"]["path"]).resolve())
    path = FOLDER / f"meshfem_{'live' if live else 'stated'}.json"
    path.write_text(json.dumps(connection, indent=1), encoding="utf-8")
    return path


def compiled(lag=True, live=True, openmc=1, amount_reader=False, kinetics=True):
    """(study, the OpenMC uses, the meshfem use, the reader use or None, plan)."""
    study = g4study.Study.load(str(STUDY))
    if not kinetics:
        study.domains = [d for d in study.domains if d.method != "point_kinetics"]
    meshfem = next(u for u in study.engine_uses if u.engine == "meshfem")
    meshfem.params["config"] = str(meshfem_connection(live))
    meshfem.params["map"] = {"heat_source": MAP}
    uses = []
    for _i in range(openmc):
        params = {"config": str(openmc_connection()), "every": 12, "where": ["Fuel"]}
        if lag:
            params["lag"] = {"temperature": 1}
        use = g4study.EngineUse("openmc", usage="per_step", produces=["heat_source"], params=params)
        use.pinned = True
        study.engine_uses.append(use)
        uses.append(use)
    reader = None
    if amount_reader:
        reader = g4study.EngineUse("analytic", usage="per_step", produces=["power_density"],
                                   params={"formulas": {"power_density": "heat_source_Fuel / 0.0011"},
                                           "needs": ["heat_source"], "where": ["Fuel"]})
        reader.pinned = True
        study.engine_uses.append(reader)
    plan = g4compile.compile_study(study, study.spec())
    return study, uses, meshfem, reader, plan


def kinetics_label(study):
    return next(d.label() for d in study.domains if d.method == "point_kinetics")


class TheLiveShapeIsWired(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.study, (cls.openmc,), cls.meshfem, _r, cls.plan = compiled()
        cls.omc, cls.fem = cls.plan.engines[cls.openmc.id].name, cls.plan.engines[cls.meshfem.id].name

    def into_meshfem(self):
        return [c for c in self.plan.model.connections if c.dst == self.fem]

    def test_w1_it_compiles_with_no_problems(self):
        self.assertEqual(self.plan.problems, [])

    def test_w2_the_number_from_the_model_the_shape_from_openmcs_mesh(self):
        wires = {c.dst_port: c for c in self.into_meshfem()}
        self.assertEqual(wires["heat_source@Fuel"].src, "model")
        mesh = wires["heat_source.mesh@Fuel"]
        self.assertEqual((mesh.src, mesh.src_port, mesh.map, mesh.lag), (self.omc, "heat_source.mesh@Fuel", MAP, 0))
        from_openmc = sorted(c.dst_port for c in self.into_meshfem() if c.src == self.omc)
        self.assertEqual(from_openmc, ["heat_source.mesh@Fuel"])

    def test_w2_the_plan_says_where_the_number_and_the_shape_come_from(self):
        said = [n for n in self.plan.notes if "its shape live from" in n]
        self.assertEqual(len(said), 1, self.plan.notes)
        self.assertIn("heat_source in Fuel", said[0])
        self.assertIn(kinetics_label(self.study), said[0])
        self.assertIn(self.openmc.label(), said[0])
        self.assertIn(MAP, said[0])

    def test_w2_openmcs_own_scalar_is_labelled_its_normalisation_not_the_power(self):
        said = [n for n in self.plan.notes if "tally normalisation, not the power" in n]
        self.assertEqual(len(said), 1, self.plan.notes)
        self.assertIn("heat_source@Fuel", said[0])
        self.assertIn(self.openmc.label(), said[0])
        self.assertIn(f"the power is {kinetics_label(self.study)}", said[0])

    def test_w3_openmc_is_called_first_and_handed_the_temperature_one_step_late(self):
        model = self.plan.model
        macro = [n for n in model.blocks if model.blocks[n].is_macro()]
        self.assertEqual(model._exchange_groups(macro), [[self.omc], [self.fem]])
        into = [c for c in model.connections if c.dst == self.omc and c.dst_port.startswith("temperature")]
        self.assertTrue(into and all(c.lag == 1 for c in into), [(c.dst_port, c.lag) for c in into])


class WhatIsNotALiveShapeIsRefused(unittest.TestCase):

    def test_w4_without_the_lag_the_cycle_is_refused(self):
        _s, _o, _m, _r, plan = compiled(lag=False)
        model = plan.model
        macro = [n for n in model.blocks if model.blocks[n].is_macro()]
        with self.assertRaisesRegex(g4system.ConvergenceError, "Cyclic external-engine coupling"):
            model._exchange_groups(macro)

    def test_w5_live_with_no_mesh_source_is_refused_naming_the_body(self):
        _s, _o, meshfem, _r, plan = compiled(openmc=0)
        said = [p for p in plan.problems if "live" in p and "heat_source on a mesh" in p]
        self.assertEqual(len(said), 1, plan.problems)
        self.assertIn("Fuel", said[0])

    def test_p1_without_live_the_two_sources_are_refused_by_the_rules_words(self):
        _s, _o, _m, _r, plan = compiled(live=False)
        self.assertTrue(any("heat_source in Fuel" in p and "never their sum" in p for p in plan.problems),
                        plan.problems)

    def test_p2_two_mesh_shapes_into_one_live_reader_are_refused(self):
        _s, _o, _m, _r, plan = compiled(openmc=2)
        self.assertTrue(any("heat_source in Fuel" in p and "Keep one engine" in p for p in plan.problems),
                        plan.problems)

    def test_p3_an_amount_reader_beside_the_live_one_is_refused_as_before(self):
        _s, _o, _m, reader, plan = compiled(amount_reader=True)
        said = [p for p in plan.problems if "heat_source in Fuel" in p and "never their sum" in p]
        self.assertEqual(len(said), 1, plan.problems)
        self.assertIn(reader.label(), said[0])

    def test_p4_a_live_shapes_number_from_its_own_engine_is_refused(self):
        """A guard of the new check (Gate's ruling GATE_M1_2E3_DRAFT_WORD_MSG.txt): with no model writer of
        heat_source - the kinetics left out - meshfem's number would be wired from OpenMC, whose watts are its tally
        normalisation, not the power. It has no red apart from the check itself."""
        _s, (openmc,), _m, _r, plan = compiled(kinetics=False)
        said = [p for p in plan.problems if "its number from the same engine" in p]
        self.assertEqual(len(said), 1, plan.problems)
        self.assertIn("heat_source in Fuel", said[0])
        self.assertIn(openmc.label(), said[0])


if __name__ == "__main__":
    print("THE LIVE SHAPE IS WIRED: ITS NUMBER FROM THE MODEL, ITS SHAPE FROM ONE ENGINE'S MESH")
    unittest.main(verbosity=1)
