"""The fifth batch: where a reopened draft lands, quantity names, counted
sentences, C1's reason and field options, engine reasons, the machine's
check entry, answer forms (B2.form), study.peek, run headlines and example
scenes.

Everything is written below the system temp folder (mpservice_tests)."""

import json
import os
import unittest

import support
import test_runs
from mpservice import core, texts

ROOT = os.path.join(support.TMP, "runs_batch5")


def run(client, seconds=300):
    started = client.call("run.start", root=ROOT)
    return started, test_runs.wait(client, started["folder"], seconds)


def stress_goal(client, show=None):
    """simplest()'s study and a second goal: the largest von Mises stress."""
    test_runs.simplest(client)
    client.call("flow.answer", card="B2.more", value="add")
    client.call("flow.answer", card="B2.quantity:new", value="stress_vm")
    if show:
        client.call("flow.answer", card="B2.form:g2", value=show)
    else:
        client.call("flow.answer", card="B2.reduce:g2", value="max")
    return client.call("model.resolve")["flow"]


class Current(unittest.TestCase):
    def test_draft_file_and_live_rules(self):
        c = support.Client()
        live = test_runs.simplest(c)
        self.assertEqual(live["current_rule"]["key"], "flow.current.live")
        path = os.path.join(support.fresh_dir("batch5_draft"), "draft.study.json")
        c.call("study.save", path=path)
        again = support.Client()
        flow = again.call("study.open", path=path)["flow"]
        self.assertEqual(flow["current_rule"]["key"], "flow.current.draft_first_open")
        first_open = next(x["id"] for x in flow["cards"] if not x["answered"] and not x.get("read_only"))
        self.assertEqual(flow["current"], first_open)
        shipped = support.Client().call(
            "study.open", path=os.path.join(support.CORE, "studies", "17_pressure_vessel.json"))["flow"]
        self.assertEqual(shipped["current_rule"]["key"], "flow.current.file")


class Words(unittest.TestCase):
    def test_counted_sentences_have_both_forms(self):
        table = support.Client().call("text.table")["texts"]
        for key in ("A2.contacts", "have.read_by", "run.interrupted.silent",
                    "geometry.remove.repeated", "model.domain.ambiguous"):
            self.assertIn(f"{key}.one", table)
            self.assertIn(f"{key}.other", table)
        self.assertEqual(texts.app("A2.contacts", count=1)["text"], "1 contact found")
        two = texts.app("A2.contacts", count=2)
        self.assertEqual((two["key"], two["plural"], two["args"]), ("A2.contacts.other",
                                                                     {"of": "A2.contacts", "count": 2},
                                                                     {"count": 2}))
        self.assertEqual(texts.app("A2.contacts", count=0)["key"], "A2.contacts.other")

    def test_repeated_body_refusal_is_counted(self):
        c = support.Client()
        c.call("geometry.add_body", shape="tube", name="Rod", size={"outer_diameter": 1, "length": 4})
        c.call("geometry.set_repeat", name="Rod", rule={"kind": "grid", "counts": [3, 1, 1], "pitch": [2, 0, 0]})
        names = [b["name"] for b in c.call("geometry.scene")["bodies"]]
        refused = c.raw("geometry.remove_body", name=names[-1])["error"]["data"]["text"]
        self.assertEqual(refused["key"], "geometry.remove.repeated.other")
        self.assertEqual(refused["args"]["count"], 3)

    def test_quantity_names(self):
        c = support.Client()
        every = {q["id"]: q for q in c.call("catalog.quantity_names")["quantities"]}
        import g4catalog
        self.assertEqual(set(every), set(g4catalog.QUANTITIES))
        for q in every.values():
            self.assertTrue(q["name"])
            self.assertIn(q["name_source"], ("id", "g4catalog.Quantity.help", "g4catalog.Capability.label",
                                             "g4catalog.Load.label"))
            if q["name_source"] == "id":
                self.assertEqual(q["name"], q["id"].replace("_", " "))
        self.assertEqual((every["temperature"]["name"], every["temperature"]["name_source"]), ("temperature", "id"))
        self.assertEqual(every["temperature"]["help"]["text"], "How hot each body is")
        self.assertEqual(every["conductivity"]["name"], "Thermal conductivity")
        self.assertEqual(every["stress_vm"]["name"], "Von Mises equivalent stress")
        self.assertEqual(every["decay_heat"]["name_source"], "g4catalog.Capability.label")
        self.assertEqual((every["dose_rate"]["name"], every["dose_rate"]["name_source"]),
                         ("Dose rate", "g4catalog.Load.label"))
        test_runs.simplest(c)
        groups = c.call("catalog.goal_quantities")["groups"]
        entry = next(q for g in groups for q in g["quantities"] if q["name"] == "conductivity" or q["id"] == "temperature")
        self.assertIn("display_name", entry)
        self.assertEqual(entry["id"], entry["name"])

    def test_sentence_chip_names_the_quantity(self):
        c = support.Client()
        flow = stress_goal(c)
        chip = next(s for s in flow["sentence"] if s["card"] == "B2.quantity:g2")
        self.assertEqual(chip["label"]["key"], "sentence.goal.reduce", "its reduction is said (batch 10)")
        self.assertEqual(chip["label"]["args"]["quantity"], "Von Mises equivalent stress")
        self.assertEqual(chip["parts"]["quantity"]["id"], "stress_vm")


class FieldQuestion(unittest.TestCase):
    def test_why_items_candidates_and_engines(self):
        c = support.Client()
        flow = stress_goal(c)
        card = next(x for x in flow["cards"] if x["id"] == "C1.open:field:stress_vm@Body 1")
        items = card["why_items"]
        self.assertEqual(items[0]["key"], "C1.why.because")
        self.assertEqual((items[1]["source"], items[1]["text"]), ("core", "goal g2"))
        self.assertEqual(items[2]["goal"], "g2")
        self.assertEqual(items[2]["from"], "g4study.Goal.describe")
        self.assertEqual(card["why"]["key"], "C1.why", "the joined reason stays, as before")
        cands = card["options"]["candidates"]
        self.assertTrue(cands)
        for cand in cands:
            for key in ("tier", "cost", "ready", "answers_as_field", "set_up_for_body"):
                self.assertIn(key, cand)
        self.assertEqual({c_["id"] for c_ in cands if c_["answers_as_field"]},
                         {m["id"] for m in card["options"]["methods"]})
        import g4study
        self.assertEqual([e["text"] for e in card["options"]["engines"]], g4study.field_engines("stress_vm"))


class EngineReasons(unittest.TestCase):
    def test_empty_reason_is_null_with_the_sentence(self):
        c = support.Client()
        c.call("study.open_copy", path=os.path.join(support.CORE, "examples", "engines", "calculix_study.json"))
        summary = c.call("model.summary")
        for use in summary["engines"]:
            self.assertEqual(use["why"] is None, use["why_absent"] is not None)
            if use["why"] is not None:
                self.assertTrue(use["why"]["text"])
            else:
                self.assertEqual(use["why_absent"]["key"], "model.engine_why_absent")


class MachineCheckEntry(unittest.TestCase):
    def test_check_entry_follows_machine_check(self):
        c = support.Client()
        c.call("study.open_copy", path=os.path.join(support.CORE, "examples", "engines", "godiva_study.json"))
        before = next(e for e in c.call("machine.engines")["engines"] if e["id"] == "openmc")
        self.assertFalse(before["check"]["exercised"])
        c.call("machine.check", engine="openmc")
        after = next(e for e in c.call("machine.engines")["engines"] if e["id"] == "openmc")
        self.assertFalse(after["check"]["exercised"], "a WSL engine is not checked")
        self.assertEqual(after["check"]["why"]["key"], "machine.not_checked_container")
        import test_engine_native
        if test_engine_native.measurement_run_live():
            self.skipTest("a measurement run (run_krusty_free_run) is live")
        c.call("study.open_copy", path=os.path.join(support.CORE, "examples", "engines", "calculix_study.json"))
        got = c.call("machine.check", engine="fem")
        fem = next(e for e in c.call("machine.engines")["engines"] if e["id"] == "fem")
        self.assertTrue(fem["check"]["exercised"])
        self.assertEqual(fem["check"]["why"]["key"], "machine.exercised")
        self.assertEqual(fem["check"]["usable"], got["usable"])


class AnswerForms(unittest.TestCase):
    def test_card_storage_and_sentence(self):
        c = support.Client()
        flow = test_runs.simplest(c)
        ids = [x["id"] for x in flow["cards"]]
        self.assertLess(ids.index("B2.where:g1"), ids.index("B2.form:g1"))
        self.assertLess(ids.index("B2.form:g1"), ids.index("B2.reduce:g1"))
        card = next(x for x in flow["cards"] if x["id"] == "B2.form:g1")
        self.assertEqual(card["kind"], "checklist")
        self.assertEqual([o["id"] for o in card["options"]], ["number", "over_time", "through_part", "everything"])
        self.assertTrue(all(o["label"]["key"] and o["help"]["key"] for o in card["options"]))
        self.assertEqual((card["default"], card["value"], card["answered"]), (["number"], ["number"], False))
        self.assertIn("always keeps everything", card["why"]["text"])
        refused = c.call("flow.answer", card="B2.form:g1", value=[])
        self.assertEqual(refused["refused"]["text"]["key"], "B2.form.refusal.empty")
        flow = c.call("flow.answer", card="B2.form:g1", value=["through_part", "over_time"])["flow"]
        ids = [x["id"] for x in flow["cards"]]
        self.assertNotIn("B2.reduce:g1", ids, "no reduction is asked without a number")
        card = next(x for x in flow["cards"] if x["id"] == "B2.form:g1")
        self.assertEqual((card["value"], card["answered"]), (["over_time", "through_part"], True))
        chip = next(s for s in flow["sentence"] if s["card"] == "B2.quantity:g1")
        self.assertEqual(chip["label"]["key"], "sentence.goal.forms")
        self.assertEqual(chip["label"]["text"], "temperature in Body 1: over time, through the part")
        self.assertEqual(c.call("study.get")["study"]["outputs"], [{"goal": "g1", "show": ["over_time", "through_part"]}])
        # it round-trips through the core's own load and save
        path = os.path.join(support.fresh_dir("batch5_forms"), "forms.study.json")
        c.call("study.save", path=path)
        import g4study
        with core.core_call():
            self.assertEqual(g4study.Study.load(path).outputs, [{"goal": "g1", "show": ["over_time", "through_part"]}])
        again = support.Client().call("study.open", path=path)["flow"]
        self.assertEqual(next(x for x in again["cards"] if x["id"] == "B2.form:g1")["value"],
                         ["over_time", "through_part"])

    def test_one_number_body_is_said(self):
        c = support.Client()
        flow = stress_goal(c, show=["through_part"])
        said = [x for x in flow["cards"] if x["id"].startswith("C1.form:")]
        self.assertEqual([x["id"] for x in said], ["C1.form:g2@Body 1"])
        self.assertFalse(said[0]["required"])
        self.assertTrue(said[0]["options"]["candidates"])
        self.assertFalse([x for x in flow["cards"] if x["id"].startswith("C1.open:field:")],
                         "no reduction, so the core asks no field question")
        # temperature in the same body has a profile: nothing is said for it
        c.call("flow.answer", card="B2.form:g1", value=["through_part"])
        flow = c.call("model.resolve")["flow"]
        self.assertNotIn("C1.form:g1@Body 1", [x["id"] for x in flow["cards"]])
        c.call("goal.remove", goal="g2")
        self.assertEqual([e["goal"] for e in c.call("study.get")["study"]["outputs"]], ["g1"])

    def test_result_forms_views_and_lead(self):
        os.makedirs(ROOT, exist_ok=True)
        c = support.Client()
        test_runs.simplest(c)
        plain, state = run(c)
        self.assertEqual(state["state"], "done")
        opened = c.call("result.open", folder=plain["folder"])
        goal = opened["goals"][0]
        self.assertEqual(goal["forms"], ["number"])
        self.assertEqual(opened["lead"], "answer")
        self.assertEqual(goal["views"]["over_time"]["signals"], [{"body": "Body 1", "signal": "model.temperature@Body 1"}])
        through = goal["views"]["through_part"]
        self.assertTrue(through["available"])
        self.assertIn("model.temperature.profile@Body 1", [p["signal"] for p in through["profiles"]])
        self.assertIsNone(through["why_not"])
        saved = c.call("result.signals", folder=plain["folder"])
        everything = opened["all_data"]
        self.assertEqual(everything["signals"], len([s for s in saved["signals"] if s.get("recorded") is not False]))
        self.assertEqual([e["id"] for e in everything["exports"]], ["report", "csv", "paraview"])
        c.call("flow.answer", card="B2.form:g1", value=["number", "everything"])
        lead, state = run(c)
        opened = c.call("result.open", folder=lead["folder"])
        self.assertEqual(opened["lead"], "all_data")
        self.assertEqual(opened["goals"][0]["forms"], ["number", "everything"])
        # a stress goal answered as one number: the spread is said missing
        c.call("flow.answer", card="B2.more", value="add")
        c.call("flow.answer", card="B2.quantity:new", value="stress_vm")
        c.call("flow.answer", card="B2.form:g2", value=["through_part"])
        c.call("model.resolve")
        stress, state = run(c)
        self.assertEqual(state["state"], "done", state.get("error"))
        second = c.call("result.open", folder=stress["folder"])["goals"][1]
        through = second["views"]["through_part"]
        # the compile wires stress_vm as one number; its method still keeps the
        # shape in the record (g4mech._publish_fields), and the answer says so
        kept = [f["name"] for f in c.call("result.fields", folder=stress["folder"])["fields"]
                if f["quantity"] == "stress_vm" and f["body"] == "Body 1"]
        self.assertEqual(through["available"], bool(kept))
        self.assertEqual([p["signal"] for p in through["profiles"] + through["fields"]], kept)

    def test_why_not_where_nothing_was_kept(self):
        import types
        from mpservice import results
        support.Client()
        saved = types.SimpleNamespace(field_names=lambda: [], fields={})
        answer = {"bodies": [{"body": "Fuel", "signal": "model.temperature@Fuel"}]}
        goal = types.SimpleNamespace(quantity="temperature")
        with core.core_call():
            views = results.goal_views(saved, goal, answer)
            whole = results.goal_views(saved, types.SimpleNamespace(quantity="k_eff"), answer)
        self.assertFalse(views["through_part"]["available"])
        self.assertEqual(views["through_part"]["why_not"]["key"], "result.through_part.none")
        self.assertEqual(views["through_part"]["missing_bodies"], ["Fuel"])
        self.assertEqual(whole["through_part"]["why_not"]["key"], "result.through_part.global")

    def test_old_run_reads_as_number(self):
        from mpservice import forms
        import g4study
        with core.core_call():
            study = g4study.Study()
        self.assertEqual(forms.forms_of(study, "g1"), ["number"])
        study.outputs = ["something else's", {"goal": "g1", "show": ["over_time"]}]
        forms.set_forms(study, "g1", ["everything"])
        self.assertEqual(study.outputs, ["something else's", {"goal": "g1", "show": ["everything"]}])


class Opening(unittest.TestCase):
    def test_peek_leaves_the_session(self):
        c = support.Client()
        test_runs.simplest(c)
        folder = support.fresh_dir("batch5_peek")
        draft = os.path.join(folder, "draft.study.json")
        c.call("study.save", path=draft)
        broken = os.path.join(folder, "broken.study.json")
        with open(broken, "w", encoding="utf-8") as handle:
            handle.write("{ not json")
        c.call("study.set_title", title="Changed")
        before = c.call("study.get")
        stamp = os.path.getmtime(draft)
        got = c.call("study.peek", paths=[draft, os.path.join(support.CORE, "studies", "17_pressure_vessel.json"),
                                          os.path.join(folder, "missing.json"), broken, "relative.json"])["studies"]
        self.assertEqual(c.call("study.get"), before)
        self.assertEqual(os.path.getmtime(draft), stamp)
        mine, shipped, missing, bad, relative = got
        self.assertEqual((mine["exists"], mine["draft"], mine["ask"], mine["bodies"]),
                         (True, True, "How hot does it get?", 1))
        self.assertEqual(mine["kind"]["id"], "transient")
        self.assertEqual(mine["scene"]["scene"]["bodies"][0]["name"], "Body 1")
        self.assertIn(mine["station"], ("system", "question", "model"))
        self.assertFalse(shipped["draft"])
        self.assertGreater(shipped["bodies"], 0)
        self.assertEqual((missing["exists"], missing["scene"]), (False, None))
        self.assertEqual((bad["exists"], bad["scene"]), (True, None))
        self.assertIsNotNone(bad["error"])
        self.assertFalse(relative["exists"])

    def test_run_list_ask_and_headline(self):
        os.makedirs(ROOT, exist_ok=True)
        c = support.Client()
        test_runs.simplest(c)
        started, state = run(c)
        row = next(r for r in c.call("run.list", root=ROOT)["runs"] if r["folder"] == started["folder"])
        self.assertEqual(row["ask"], "How hot does it get?")
        head = row["headline"]
        opened = c.call("result.open", folder=started["folder"])["goals"][0]
        self.assertEqual((head["goal"], head["value"], head["unit"], head["passed"]),
                         ("g1", opened["value"], opened["unit"], opened["passed"]))
        # a run whose worker wrote neither: read off its snapshot, headline left null
        status_path = os.path.join(started["folder"], "status.json")
        with open(status_path, encoding="utf-8") as handle:
            data = json.load(handle)
        data.pop("ask")
        data.pop("headline")
        with open(status_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        row = next(r for r in c.call("run.list", root=ROOT)["runs"] if r["folder"] == started["folder"])
        self.assertEqual((row["ask"], row["headline"]), ("How hot does it get?", None))


class Examples(unittest.TestCase):
    def test_rows_draw_without_opening(self):
        c = support.Client()
        rows = c.call("catalog.examples")["examples"]
        self.assertEqual(len(rows), 55)
        for row in rows:
            for key in ("title", "study_type", "bodies", "description", "scene"):
                self.assertIn(key, row)
            self.assertIsNotNone(row["scene"], row["file"])
            self.assertEqual(len(row["scene"]["scene"]["bodies"]) > 0, row["bodies"] > 0, row["file"])
        one = c.call("catalog.example_scene", path=rows[0]["path"])
        self.assertEqual(one["scene"], rows[0]["scene"])
        self.assertIsNone(c.call("catalog.examples", scenes=False)["examples"][0].get("scene"))


if __name__ == "__main__":
    unittest.main()
