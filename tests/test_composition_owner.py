"""
Stage 9, M1-F4 (C:/dev/stage9_measurements/m1/m1_2/m1_2f/M1_F4_READING.md; Gate's ruling GATE_M1_F4_WORD_MSG.txt):
who owns a body's composition. The one-burner rule (MaterialState.claim, refused before the run) asked
EngineBlock.owns_composition, which took every engine that carries state to burn its bodies. But a block publishes a
composition only where its carried state maps bodies to composition dicts (EngineBlock's publication): meshfem
carries temperatures, and OpenMC's restart a source bank's digest - neither burns. M1-2f's smoke ran OpenMC with its
restart beside meshfem on Fuel and was refused as two burners. The adapter now says whether its carried state is an
inventory: advances_composition(), defaulting to carries_state().

- O1: an OpenMC block that carries its restart state, and states no depletion, owns no composition.
- O2: that block and a meshfem block carrying its state, on one body, claim their materials without the refusal.
- O3 (a pin): an OpenMC block under depletion owns its bodies, and two such blocks on one body are still refused by the
  rule's own words.
- O4: a meshfem block carrying its state owns no composition.
- O5 (a pin): an adapter that carries state and says nothing of its composition still owns its bodies - the default
  is unchanged.

    python tests/test_composition_owner.py
"""
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import g4engine  # noqa: E402
import g4system  # noqa: E402

BODY = "Fuel"


def openmc_block(name, **stated):
    options = dict({"geometry": "app", "regions": {BODY: {"material_id": 1}}, "source_rate": 1.0,
                    "carry_state": True}, **stated)
    adapter = g4engine.make_adapter("openmc", name, options)
    return g4engine.EngineBlock(name, adapter, "per_step", regions=[BODY], wants=[("heat_source", BODY)])


def meshfem_block(name="meshfem"):
    options = {"mesh_size": 0.005, "conductivity": 11.3, "specific_heat": 142.0, "backend": "g4fem",
               "transient": True, "carry_state": True}
    adapter = g4engine.make_adapter("meshfem", name, options)
    return g4engine.EngineBlock(name, adapter, "per_step", regions=[BODY], wants=[("temperature", BODY)])


class Carrying(g4engine.Adapter):
    """An adapter that carries state and says nothing of its composition (as check_stateful_restart's Decay)."""

    ID = "carrying"

    def produces(self):
        return ["heat_source"]

    def carries_state(self):
        return True


def claimed(*blocks):
    system = g4system.System("who burns " + BODY)
    for block in blocks:
        system.add(block)
    system._claim_materials()
    return system


class WhoBurnsABody(unittest.TestCase):

    def test_o1_an_openmc_restart_owns_no_composition(self):
        block = openmc_block("live", restart={"inactive": 5})
        self.assertTrue(block.adapter.carries_state())
        self.assertEqual(tuple(block.owns_composition() or ()), ())

    def test_o2_openmc_restart_beside_meshfem_claims_without_refusal(self):
        system = claimed(openmc_block("live", restart={"inactive": 5}), meshfem_block())
        self.assertIsNone(system.materials.owner_of(BODY))                  # neither burns: nobody owns Fuel

    def test_o3_a_depletion_owns_and_two_are_still_refused(self):
        burn = openmc_block("burn", depletion={"power_from": "heat_source"})
        self.assertEqual(tuple(burn.owns_composition()), (BODY,))
        with self.assertRaisesRegex(g4system.SystemError, "both advance the composition of Fuel"):
            claimed(burn, openmc_block("again", depletion={"power_from": "heat_source"}))

    def test_o4_meshfem_carrying_its_state_owns_no_composition(self):
        block = meshfem_block()
        self.assertTrue(block.adapter.carries_state())
        self.assertEqual(tuple(block.owns_composition() or ()), ())

    def test_o5_the_default_is_unchanged(self):
        block = g4engine.EngineBlock("carrying", Carrying("carrying"), "per_step", regions=[BODY],
                                     wants=[("heat_source", BODY)])
        self.assertEqual(tuple(block.owns_composition()), (BODY,))


if __name__ == "__main__":
    print("A BODY'S COMPOSITION IS OWNED ONLY BY AN ENGINE WHOSE CARRIED STATE IS ITS INVENTORY")
    unittest.main(verbosity=1)
