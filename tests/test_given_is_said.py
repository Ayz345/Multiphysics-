"""
Stage 7b, the C7 mends (Frontend's C7, Gate's ruling): what a study gives and
the app does not use is said, never dropped without a word.

    python tests/test_given_is_said.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4blocks  # noqa: E402,F401
import g4catalog  # noqa: E402
import g4compile  # noqa: E402
import g4gen  # noqa: E402
import g4study  # noqa: E402


def plan_of(name):
    study = g4study.Study.load(os.path.join(ROOT, "studies", name))
    plan = g4compile.compile_study(study, study.spec())
    assert not plan.problems, (name, plan.problems)
    return plan


class ALoadThatIsNoLoadIsSaid(unittest.TestCase):
    """Item 2 (a): 08 and 15 carry a mass_flow load, which is no load this
    app applies; it was dropped without a word. Said now; whether it becomes
    a load is Casper's, with M0b (it flips 15's survival verdict)."""

    def test_08_and_15_say_their_mass_flow_by_name(self):
        for name, said in (
                ("08_electrolyzer.json",
                 "a load of mass_flow 3 kg/s on Stack is no load this app applies - "
                 "it has no effect."),
                ("15_chip.json",
                 "a load of mass_flow 0.02 kg/s on Heatsink is no load this app "
                 "applies - it has no effect.")):
            with self.subTest(study=name):
                self.assertIn(said, plan_of(name).notes)

    def test_a_load_the_app_applies_is_not_said_so(self):
        for note in plan_of("08_electrolyzer.json").notes:
            self.assertFalse(note.startswith("a load of current"), note)


class AnElementWithNoAmountIsRefused(unittest.TestCase):
    """Item 1: never one atom by default."""

    def test_refused_by_name(self):
        config = {"custom_materials": [{"name": "Glass", "density": 2.5,
                                        "elements": [{"symbol": "Si", "natoms": 1},
                                                     {"symbol": "O"}]}]}
        with self.assertRaises(ValueError) as caught:
            g4gen._gen_custom_material_code(config)
        self.assertEqual(str(caught.exception),
                         "element O of material Glass states no amount - give natoms "
                         "or mass_fraction")

    def test_no_amount_is_refused_by_validate_before_anything_is_made(self):
        # Reviewer's G1 (problems_stage7b_review7.md): refused by name in
        # _validate's material loop, so nothing is made and the window's own
        # "Nothing written. Fix these first" list says it.
        config = g4gen.default_config()
        config["custom_materials"] = [{"name": "Glass", "density": 2.5,
                                       "elements": [{"symbol": "Si", "natoms": 1},
                                                    {"symbol": "O"}]}]
        self.assertIn("Material 'Glass', element 'O' states no amount - give natoms "
                      "or mass_fraction.", g4gen._validate(config))
        config["custom_materials"][0]["elements"][1]["natoms"] = 2
        self.assertEqual([e for e in g4gen._validate(config) if "Glass" in e], [])

    def test_an_amount_given_is_written(self):
        config = {"custom_materials": [{"name": "Glass", "density": 2.5,
                                        "elements": [{"symbol": "Si", "natoms": 1},
                                                     {"symbol": "O", "natoms": 2}]}]}
        code = "\n".join(g4gen._gen_custom_material_code(config))
        self.assertIn("AddElement", code)


class FlowNetworkRequiresWhatItsMethodsDo(unittest.TestCase):
    """Item 3 (Gate's routing, this one catalogue entry): flow_network provides
    pressure and required it of something else; its methods say what they
    need, as the classes do (05_dry_cask resolves and compiles the same)."""

    def test_flow_network(self):
        cap = g4catalog.capability("flow_network")
        self.assertEqual(cap.requires, [])
        self.assertEqual({m.id: m.requires for m in cap.methods},
                         {"resistance": [], "natural_circulation": ["temperature"]})


if __name__ == "__main__":
    print("WHAT IS GIVEN AND NOT USED IS SAID")
    unittest.main(verbosity=1)
