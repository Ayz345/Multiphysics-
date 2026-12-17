"""Five robustness checks: every time shape to every other shape is a
card, never an internal error; no thought edit answers -32603 (an
unexpected exception is a keyed refusal and the study is as it was); a stated
stand-in's settings are keyed fields of their own kinds; the program in "needs
a case" is keyed; a form's quantities carry their id; part names are the
app's, unique, never an invented "Body N"."""

import json
import os
import sys
import unittest
from unittest import mock

import support

sys.path.insert(0, os.path.join(support.SERVICE, "tools"))
import thought_stories  # noqa: E402

FULL = {
    "constant": {},
    "pulse": {"start": {"value": 60, "unit": "s"}, "lasts": {"value": 120, "unit": "s"},
              "outside": {"value": 0, "unit": "W"}},
    "ramp": {"start": {"value": 60, "unit": "s"}, "lasts": {"value": 120, "unit": "s"},
             "outside": {"value": 0, "unit": "W"}},
    "step": {"start": {"value": 60, "unit": "s"}, "outside": {"value": 0, "unit": "W"}},
    "repeat": {"start": {"value": 0, "unit": "s"}, "lasts": {"value": 60, "unit": "s"},
               "every": {"value": 600, "unit": "s"}, "outside": {"value": 0, "unit": "W"}},
    "decay": {"start": {"value": 0, "unit": "s"}, "tau": {"value": 600, "unit": "s"}},
    "table": {"points": [[0, 0], [60, 100], [600, 50]], "time_unit": "s"},
}


def study_of(c):
    held = c.call("study.get")
    return json.dumps({"study": held["study"], "effects": held.get("interview_state")}, sort_keys=True, default=str)


class EveryShapeToEveryShape(unittest.TestCase):
    def test_each_switch_is_a_card(self):
        from mpservice import effects as fx
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="A", material={"source": "library", "name": "316 stainless steel"})
        e = c.call("effect.add", kind="heating")["card"]["open"]["row"].split(":", 1)[1]
        c.call("effect.set", effect=e, amounts={"power": {"value": 100, "unit": "W"}})
        c.call("study.set_kind", duration={"value": 1, "unit": "h"})
        seen = 0
        for before in fx.TIME_SHAPES:
            for after in fx.TIME_SHAPES:
                for numbers in (False, True):
                    first = c.raw("effect.set", effect=e, time=dict(FULL[before], shape=before))
                    self.assertNotIn("error", first, (before, json.dumps(first.get("error"))[:300]))
                    time = dict(FULL[after], shape=after) if numbers else {"shape": after}
                    response = c.raw("effect.set", effect=e, time=time,
                                     open={"row": f"effect:{e}", "section": "time"})
                    self.assertNotIn("error", response, (before, after, numbers,
                                                         json.dumps(response.get("error"))[:300]))
                    result = response["result"]
                    self.assertIn("card", result)
                    refused = result.get("refused")
                    self.assertTrue(refused is None or refused["code"] != "internal", (before, after, refused))
                    seen += 1
        self.assertEqual(seen, 98)

    def test_pulse_to_a_table_without_rows_waits_for_them(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="A", material={"source": "library", "name": "316 stainless steel"})
        e = c.call("effect.add", kind="heating")["card"]["open"]["row"].split(":", 1)[1]
        c.call("effect.set", effect=e, amounts={"power": {"value": 100, "unit": "W"}}, time=dict(FULL["pulse"], shape="pulse"))
        reply = c.call("effect.set", effect=e, time={"shape": "table"})
        row = [r for r in reply["card"]["rows"] if r["id"] == f"effect:{e}"][0]
        self.assertEqual((row["status"], row["refusal"]["key"]), ("needs", "effects.needs.time"))
        self.assertEqual(row["refusal"]["args"]["missing_id"], "points")


class NeverAnInternalError(unittest.TestCase):
    def test_an_unexpected_failure_in_an_edit_is_a_refusal_and_changes_nothing(self):
        from mpservice import geometry
        c = support.Client()
        list(thought_stories.story_a(c))
        before = study_of(c)
        with mock.patch.object(geometry, "edit_body", side_effect=RuntimeError("boom")):
            response = c.raw("part.edit", part="Kutu 1", changes={"size": {"x": 20, "y": 10, "z": 10}},
                             open={"row": "part:Kutu 1"})
        self.assertNotIn("error", response)
        refused = response["result"]["refused"]
        self.assertEqual((refused["code"], refused["text"]["key"]), ("internal", "thought.edit.failed"))
        self.assertNotIn("boom", json.dumps(refused))
        self.assertEqual(study_of(c), before)

    def test_a_failure_while_answering_puts_the_study_back(self):
        from mpservice import thought
        c = support.Client()
        list(thought_stories.story_a(c))
        before = study_of(c)
        real = thought.effects_card
        calls = []

        def once(session, open_):
            if not calls:
                calls.append(1)
                raise KeyError("time.field.points")
            return real(session, open_)
        with mock.patch.object(thought, "effects_card", once):
            response = c.raw("effect.add", kind="dose", parts=["Kutu 1"])
        self.assertNotIn("error", response)
        self.assertEqual(response["result"]["refused"]["text"]["key"], "thought.edit.failed")
        self.assertEqual(study_of(c), before)


class StandIns(unittest.TestCase):
    def test_a_stated_formula_shows_its_settings_as_fields(self):
        c = support.Client()
        list(thought_stories.story_a(c))
        reply = c.call("solver.add", kind="formula", engine="openmc", usage="per_step", produces=["heat_source"],
                       needs=["temperature"], formulas={"heat_source": "100.0"}, parts=["Kutu 1"])
        rid = reply["card"]["open"]["row"]
        row = [r for r in reply["card"]["rows"] if r["id"] == rid][0]
        section = [s for s in row["form"]["sections"] if s["id"] == "solver"][0]
        fields = {f["id"]: f for f in section["fields"]}
        self.assertEqual(sorted(fields), ["formulas", "needs", "where"])
        self.assertEqual([(f["kind"], f["label"]["key"]) for f in (fields["formulas"], fields["needs"], fields["where"])],
                         [("formulas", "model.connect.field.formulas"), ("checklist", "model.connect.field.needs"),
                          ("parts", "model.connect.field.parts")])
        self.assertEqual(fields["formulas"]["value"], {"heat_source": "100.0"})
        self.assertEqual(fields["formulas"]["quantities"][0]["quantity_id"], "heat_source")
        self.assertIn("model.connect.yours", [t["key"] for t in section["info"]])

    def test_engines_in_sentences_are_keyed_and_quantities_carry_their_id(self):
        c = support.Client()
        list(thought_stories.story_a(c))
        card = c.call("thought.card", card="model")["card"]
        offered = {o["id"]: o for o in card["add"][1]["offered"]}
        fem = offered["engine/fem"]["why_not"]
        self.assertEqual((fem["key"], fem["args"]["engine_key"], fem["args"]["engine_id"]),
                         ("model.level.engine.needs", "model.engine.fem", "fem"))
        self.assertEqual(offered["engine/openmc"]["why_not"]["args"]["solver_key"], "model.engine.openmc")
        produced = [q for e in offered["formula"]["form"]["engines"] for m in e["modes"] for q in m["produces"]]
        self.assertTrue(produced and all(q["quantity_id"] == q["id"] for q in produced))


class PartNames(unittest.TestCase):
    def test_the_apps_name_is_kept_unique_and_said_when_changed(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="Kutu 1")
        reply = c.call("part.add", shape="box", name="Kutu 1", position={"x": 30, "y": 0, "z": 0})
        names = [r["id"] for r in reply["card"]["rows"] if r["kind"] == "part"]
        self.assertEqual(names, ["part:Kutu 1", "part:Kutu 2"])
        self.assertEqual(reply["card"]["open"]["row"], "part:Kutu 2")
        self.assertEqual(reply["notes"][0]["key"], "part.name.taken_other")
        self.assertEqual(reply["notes"][0]["args"], {"asked": "Kutu 1", "took": "Kutu 2"})
        layered = c.call("part.add", shape="layered", name="Kutu 2", position={"x": 60, "y": 0, "z": 0},
                         layers={"shape": "sphere", "thicknesses": [1.0, 0.5], "unit": "cm"})
        self.assertIn("part:Kutu 3", [r["id"] for r in layered["card"]["rows"]])

    def test_no_body_n(self):
        c = support.Client()
        c.call("study.new")
        reply = c.call("part.add", shape="sphere")
        names = [r["id"] for r in reply["card"]["rows"] if r["kind"] == "part"]
        self.assertEqual(names, ["part:Sphere 1"])
        self.assertNotIn("Body", json.dumps(reply))


class OneLayer(unittest.TestCase):
    def test_a_layered_part_holds_with_one_layer_and_takes_another(self):
        c = support.Client()
        c.call("study.new")
        reply = c.call("part.add", shape="layered", name="Pelet")
        self.assertEqual(reply["card"]["open"], {"row": "part:Pelet", "section": "layers"})
        rows = [r for r in reply["card"]["rows"] if r["kind"] == "part"]
        self.assertEqual([r["id"] for r in rows], ["part:Pelet"])
        self.assertEqual(rows[0]["line"]["key"], "part.line.layered.sphere.one")
        section = rows[0]["form"]["sections"][0]
        self.assertEqual([layer["part"] for layer in section["layers"]], ["Pelet_L1"])
        self.assertEqual((section["add"]["method"], section["add"]["params"]), ("part.add_layer", {"part": "Pelet"}))
        two = c.call("part.add_layer", part="Pelet", thickness={"value": 2, "unit": "mm"}, open={"row": "part:Pelet"})
        self.assertNotIn("refused", two)
        sizes = {b["name"]: b["size"] for b in c.call("geometry.scene")["bodies"]}
        self.assertAlmostEqual(sizes["Pelet_L2"]["inner_diameter"], sizes["Pelet_L1"]["outer_diameter"])
        self.assertAlmostEqual(sizes["Pelet_L2"]["outer_diameter"], sizes["Pelet_L1"]["outer_diameter"] + 0.4)
        row = [r for r in two["card"]["rows"] if r["id"] == "part:Pelet"][0]
        self.assertEqual(row["line"]["key"], "part.line.layered.sphere.other")
        self.assertEqual(len(row["form"]["sections"][0]["layers"]), 2)

    def test_a_lone_part_named_like_a_second_layer_is_a_part(self):
        c = support.Client()
        c.call("study.new")
        reply = c.call("part.add", shape="sphere", name="Shell_L2")
        self.assertEqual([r["id"] for r in reply["card"]["rows"] if r["kind"] == "part"], ["part:Shell_L2"])


class FreeSpace(unittest.TestCase):
    def test_the_chip_and_the_launch_card_read_the_same_folder_at_call_time(self):
        import collections
        from mpservice import runs
        c = support.Client()
        list(thought_stories.story_a(c))
        usage = collections.namedtuple("usage", "total used free")
        with mock.patch.object(runs.shutil, "disk_usage", return_value=usage(999e9, 900e9, 69.8e9)):
            chip = c.call("thought.card", card="model")["card"]["run"]
            root = c.call("service.settings")["settings"]["runs_root"]
            listed = c.call("run.list", root=root)
        self.assertEqual(chip["disk"]["free_bytes"], listed["disk"]["free_bytes"])
        self.assertEqual(chip["free"]["args"]["free"], 69.8)
        self.assertEqual(chip["free"]["args"]["total"], 999)
        with mock.patch.object(runs.shutil, "disk_usage", return_value=usage(999e9, 915.6e9, 83.4e9)):
            again = c.call("thought.card", card="model")["card"]["run"]
        self.assertEqual(again["free"]["args"]["free"], 83.4, "read when the card is built, never cached")


if __name__ == "__main__":
    unittest.main()
