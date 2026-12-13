"""The seventh batch: the contract's own lines by key, plain card words,
keyed sentence chips, a limit's source id, the built-in solvers' line, and
where a run's folder comes from.

Everything is written below the system temp folder (mpservice_tests)."""

import os
import re
import unittest

import support
import test_runs

ROOT = os.path.join(support.TMP, "runs_batch7")


class Contract(unittest.TestCase):
    def test_lines_by_key(self):
        c = support.Client()
        test_runs.simplest(c)
        c.call("flow.answer", card="B3.limit:g1", value={"choice": "yours", "sense": "not_above",
                                                         "value": 100, "unit": "°C"})
        c.call("model.resolve")
        got = c.call("model.contract")
        goal = got["will_answer"]["goals"][0]
        self.assertEqual(goal["line"]["key"], "sentence.goal")
        self.assertEqual((goal["line"]["args"]["quantity_id"], goal["line"]["args"]["goal"],
                          goal["line"]["args"]["bodies"]), ("temperature", "g1", ["Body 1"]))
        self.assertEqual(goal["parts"]["forms"], ["number"])
        self.assertEqual((goal["limit"]["shown_unit"], goal["limit"]["shown_value"]), ("°C", 100.0))
        asked = got["will_answer"]["asked_as_line"]
        self.assertEqual((asked["key"], asked["args"]["type_id"]), ("C4.asked_as", "transient"))
        lines = got["will_answer"]["condition_lines"]
        self.assertEqual([(x["args"]["load_id"], x["args"]["number"], x["args"]["unit"]) for x in lines],
                         [("ambient_pressure", 101325.0, "Pa"), ("heat_load", 100.0, "W")])
        runs = got["cost"]["line"]
        self.assertEqual((runs["key"], runs["args"]["count"], runs["args"]["slowest_id"]),
                         ("C4.runs.one", 1, got["cost"]["slowest"]))
        self.assertEqual(runs["text"], "One run; its slowest part takes " + runs["args"]["slowest"] + ".")
        self.assertEqual(len(got["will_not_tell"]["reads_zero_lines"]), len(got["will_not_tell"]["reads_zero"]))

    def test_zero_lines_against_both_producers(self):
        support.Client()
        from mpservice import model
        unfed = model._zero_line("coolant_temperature in Box 1 has nothing feeding it, so it is zero.")
        self.assertEqual((unfed["key"], unfed["args"]["quantity_id"], unfed["args"]["body"]),
                         ("C4.reads_zero.unfed", "coolant_temperature", "Box 1"))
        self.assertEqual(unfed["core"]["source"], "core")
        nothing = model._zero_line("wall_loss in Body 1 is zero - nothing simple produces it, "
                                   "and no value was stated.")
        self.assertEqual((nothing["key"], nothing["args"]["body"]), ("C4.reads_zero.nothing", "Body 1"))
        whole = model._zero_line("k_eff is zero - nothing simple produces it.")
        self.assertEqual(whole["key"], "C4.reads_zero.nothing.everywhere")
        other = model._zero_line("something else entirely")
        self.assertEqual(other["source"], "core")


class Words(unittest.TestCase):
    def test_card_texts_name_no_program_part(self):
        c = support.Client()
        got = c.call("text.table")
        detail = set(got["detail"])
        left = {k: v for k, v in got["texts"].items() if k not in detail
                and re.search(r"\b(core|service|worker|executors?)\b", v, re.I)}
        self.assertEqual(left, {})
        self.assertNotIn("core", got["texts"]["C4.cost.estimate"])


class Chips(unittest.TestCase):
    def test_b1_b4_b5_b7_by_key(self):
        c = support.Client()
        test_runs.simplest(c)
        c.call("flow.answer", card="B1.type", value="transient")
        flow = c.call("flow.answer", card="B4.duration", value={"value": 3, "unit": "day"})["flow"]
        chips = {s["card"]: s for s in flow["sentence"]}
        self.assertEqual((chips["B1.type"]["label"]["key"], chips["B1.type"]["label"]["args"]["type_id"]),
                         ("sentence.type", "transient"))
        duration = chips["B4.duration"]["label"]
        self.assertEqual((duration["key"], duration["args"]["unit_id"], duration["args"]["number"]),
                         ("sentence.duration", "day", 3.0))
        loads = chips["B5.loads"]
        self.assertEqual(loads["label"]["args"]["load_ids"], ["ambient_pressure", "heat_load"])
        self.assertEqual([x["unit"] for x in loads["parts"]["loads"]], ["Pa", "W"])
        rigor = chips["B7.rigor"]["label"]
        self.assertEqual((rigor["key"], rigor["args"]["rigor_id"]), ("sentence.rigor", "design"))
        self.assertNotEqual(rigor["text"], "design", "the catalogue's label, not the id")


class Limits(unittest.TestCase):
    def test_source_id_beside_its_words(self):
        os.makedirs(ROOT, exist_ok=True)
        c = support.Client()
        test_runs.simplest(c)
        started = c.call("run.start", root=ROOT)
        self.assertEqual(started["root_from"], "root")
        test_runs.wait(c, started["folder"])
        limit = c.call("result.open", folder=started["folder"])["goals"][0]["limit"]
        self.assertEqual(limit["source"], "yours")
        self.assertEqual(limit["source_words"]["source"], "core")


class Machine(unittest.TestCase):
    def test_builtin_line_and_runs_root(self):
        c = support.Client()
        builtin = c.call("machine.engines")["builtin"]
        self.assertEqual(builtin["text"]["key"], "machine.builtin.other")
        self.assertNotIn("Python", builtin["text"]["text"])
        settings = c.call("service.settings")["settings"]
        self.assertEqual(settings["runs_root_from"], "env", "the tests set MPSERVICE_RUNS")
        c.call("service.set_settings", runs_root=os.path.join(support.TMP, "runs"))
        self.assertEqual(c.call("service.settings")["settings"]["runs_root_from"], "set_settings")


if __name__ == "__main__":
    unittest.main()
