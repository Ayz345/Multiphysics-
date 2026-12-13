"""The sixth batch: quantity ids beside names, C1.form's reason and
writes, B2.at with a number only, the units a limit and the duration were
typed in, found vs could not be checked, the built-in solvers' statement,
counted solver calls.

Everything is written below the system temp folder (mpservice_tests)."""

import os
import unittest

import support
import test_runs
import test_batch5

ROOT = os.path.join(support.TMP, "runs_batch6")


class Ids(unittest.TestCase):
    def test_every_quantity_text_carries_its_id(self):
        c = support.Client()
        flow = test_batch5.stress_goal(c, show=["through_part"])
        said = next(x for x in flow["cards"] if x["id"] == "C1.form:g2@Body 1")
        self.assertEqual(said["prompt"]["args"]["quantity_id"], "stress_vm")
        chip = next(s for s in flow["sentence"] if s["card"] == "B2.quantity:g2")
        self.assertEqual((chip["label"]["args"]["quantity_id"], chip["label"]["args"]["form_ids"]),
                         ("stress_vm", ["through_part"]))
        self.assertEqual(chip["label"]["args"]["bodies"], ["Body 1"])
        # 2: its reason as items, and what its exit writes
        self.assertEqual(said["why_items"][0]["key"], "C1.form.why")
        self.assertEqual(said["why_items"][1]["goal"], "g2")
        self.assertEqual(said["writes"], "outputs[goal=g2].show")

    def test_source_has_no_quantity_without_its_id(self):
        import glob
        import re
        for path in glob.glob(os.path.join(support.SERVICE, "mpservice", "*.py")):
            with open(path, encoding="utf-8") as handle:
                source = handle.read()
            for found in re.finditer(r'\bapp\("', source):
                depth, end = 0, found.start()
                for end in range(found.end() - 2, len(source)):
                    depth += {"(": 1, ")": -1}.get(source[end], 0)
                    if depth == 0:
                        break
                call = source[found.start():end + 1]
                if re.search(r'\bquantity=', call):
                    self.assertIn("quantity_id=", call, f"{os.path.basename(path)}: {call}")


class AtWithANumber(unittest.TestCase):
    def test_b2_at_only_for_a_number(self):
        c = support.Client()
        flow = test_runs.simplest(c)
        self.assertIn("B2.at:g1", [x["id"] for x in flow["cards"]])
        flow = c.call("flow.answer", card="B2.form:g1", value=["over_time"])["flow"]
        self.assertNotIn("B2.at:g1", [x["id"] for x in flow["cards"]])


class ShownUnits(unittest.TestCase):
    def test_limit_and_duration_units_travel(self):
        os.makedirs(ROOT, exist_ok=True)
        c = support.Client()
        test_runs.simplest(c)
        c.call("flow.answer", card="B3.limit:g1", value={"choice": "yours", "sense": "not_above",
                                                         "value": 100, "unit": "°C"})
        flow = c.call("flow.answer", card="B4.duration", value={"value": 90, "unit": "min"})["flow"]
        limit = next(x for x in flow["cards"] if x["id"] == "B3.limit:g1")["value"]
        self.assertEqual(limit["limit"]["value"], 373.15)
        self.assertEqual((limit["shown_unit"], limit["shown_value"]), ("°C", 100.0))
        duration = next(x for x in flow["cards"] if x["id"] == "B4.duration")["value"]
        self.assertEqual((duration["unit"], duration["value"], duration["shown_unit"]), ("min", 90.0, "min"))
        state = c.call("study.get")["interview_state"]
        self.assertEqual(state["shown_units"], {"limits": {"g1": "°C"}, "duration": "min"})
        # kept in a saved file and given back on reopening
        path = os.path.join(support.fresh_dir("batch6_units"), "units.study.json")
        c.call("study.save", path=path)
        again = support.Client().call("study.open", path=path)["flow"]
        self.assertEqual(next(x for x in again["cards"] if x["id"] == "B3.limit:g1")["value"]["shown_unit"], "°C")
        # and with the run
        c.call("model.resolve")
        started = c.call("run.start", root=ROOT)
        state = test_runs.wait(c, started["folder"])
        self.assertEqual(state["state"], "done", state.get("error"))
        goal = c.call("result.open", folder=started["folder"])["goals"][0]
        self.assertEqual((goal["limit"]["shown_unit"], goal["limit"]["shown_value"]), ("°C", 100.0))
        # a limit stated without a unit keeps none
        c.call("flow.answer", card="B3.limit:g1", value={"choice": "yours", "sense": "not_above", "value": 380})
        self.assertNotIn("limits", {k: v for k, v in c.call("study.get")["interview_state"]
                                    .get("shown_units", {}).items() if v})


class Machine(unittest.TestCase):
    def test_not_found_is_not_could_not_check(self):
        from mpservice import machinecheck
        machinecheck._checked.clear()      # one process is one session; earlier tests checked engines
        c = support.Client()
        c.call("study.open_copy", path=os.path.join(support.CORE, "examples", "engines", "calculix_study.json"))
        rows = {e["id"]: e for e in c.call("machine.engines")["engines"]}
        # found_state is the file lookups' alone, never a check's answer folded in
        self.assertEqual(rows["fem"]["found_state"], rows["fem"]["here"]["state"])
        self.assertEqual(rows["fem"]["found"], rows["fem"]["here"]["state"] == "found")
        # a check that fails for lack of a connection: a cantera use with none
        before = rows["cantera"]["found_state"]
        got = c.call("machine.check", engine="cantera")
        row = next(e for e in c.call("machine.engines")["engines"] if e["id"] == "cantera")
        if got.get("checked") and not got.get("usable"):
            self.assertEqual(row["found_state"], before, "the check's answer is kept apart")
            self.assertFalse(row["check_here"]["last"]["usable"])
            self.assertIn("at", row["check_here"]["last"])
        builtin = c.call("machine.engines")["builtin"]
        self.assertIsNone(builtin["ready"], "not claimed without a compile")
        self.assertGreater(builtin["methods_built"], 0)
        self.assertEqual(builtin["text"]["args"]["count"], builtin["methods_built"])


class Counts(unittest.TestCase):
    def test_solver_calls_are_counted(self):
        from mpservice import texts
        self.assertEqual(texts.app("result.engine_calls.count", count=1)["text"], "1 solver call")
        self.assertEqual(texts.app("result.engine_calls.count", count=3)["key"], "result.engine_calls.count.other")


if __name__ == "__main__":
    unittest.main()
