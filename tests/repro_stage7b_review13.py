"""
Reviewer's repro, stage 7b review 13: M0b, round 2 (eba8c76).

    python tests/repro_stage7b_review13.py

Each test states what should hold; on eba8c76 each FAILS. Compile only - no
solver runs, no window.

  T1  a load an engine reads is said to have "no effect there": 28 with a
      heat_load on Fuel wires it into meshfem's heat_source@Fuel (the
      engine NEEDS heat_source), and the plan says "nothing in Fuel reads
      heat_source, so it has no effect there" - `_read_in` asks the coupled
      model's domains only, never the engines `_connect_constant` lands on;
  T2  a flow stated and refused is also said to be unstated: 15 at 0 kg/s on
      Heatsink is refused by name, and beside the refusal the plan says the
      coolant "runs with no coolant flow stated, so its coolant is taken as
      endless".
"""

import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4compile      # noqa: E402
import g4study        # noqa: E402

STUDIES = os.path.join(ROOT, "studies")
FOLDER = tempfile.mkdtemp(prefix="review13_")


def edited(name, edit):
    with open(os.path.join(STUDIES, name), encoding="utf-8") as f:
        data = json.load(f)
    edit(data)
    path = os.path.join(FOLDER, f"{len(os.listdir(FOLDER))}_{name}")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    study = g4study.Study.load(path)
    return study, g4compile.compile_study(study, study.spec())


class Backend(unittest.TestCase):

    def test_t1_a_load_an_engine_reads_is_not_said_to_have_no_effect(self):
        def edit(d):
            d.setdefault("loads", []).append(
                {"load": "heat_load", "where": ["Fuel"], "value": 5.0, "note": ""})
        _study, plan = edited("28_coupled_pin.json", edit)
        engines = [b.name for b in plan.engines.values()
                   if "heat_source@Fuel" in {p.name for p in b.input_specs()}
                   and plan.model.connection_into(b.name, "heat_source@Fuel") is not None]
        print("T1: engines fed heat_source@Fuel:", engines)
        false = [n for n in plan.notes if "no effect there" in n and "Fuel" in n]
        print("T1: notes:", false)
        self.assertTrue(engines, "the probe's premise: an engine is fed the load")
        self.assertFalse(false, "a heat load the meshfem engine is fed and reads is said to "
                                "have no effect in Fuel")

    def test_t2_a_refused_flow_is_not_said_to_be_unstated(self):
        def edit(d):
            for load in d["loads"]:
                if load["load"] == "mass_flow":
                    load["value"], load["where"] = 0.0, ["Heatsink"]
        _study, plan = edited("15_chip.json", edit)
        refused = [p for p in plan.problems if "mass_flow 0 kg/s on Heatsink" in p]
        unstated = [n for n in plan.notes if "Heatsink" in n and "no coolant flow stated" in n]
        print("T2: refused:", refused)
        print("T2: beside it:", unstated)
        self.assertTrue(refused, "the probe's premise: the flow is refused by name")
        self.assertFalse(unstated, "a flow stated (and refused) is also said to be not stated")


if __name__ == "__main__":
    print("THE M0b ROUND-2 FINDINGS (review 13)")
    unittest.main(verbosity=1)
