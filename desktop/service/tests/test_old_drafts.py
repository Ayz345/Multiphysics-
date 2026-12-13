"""An old-flow draft opened by the new flow (the owner's own drafts were
checked on copies, 1 Dec): opening it, reading the flow and the four cards
and standing on each changes nothing in the file but where the person stood
(`reached`, `thought_reached`); no goal is proposed into it. Built on a
synthetic draft, never on a person's files. And three wording leftovers:
an effect's carrier row named by the effect kind, a measurement file the core
cannot read said in words, substances with their ids."""

import json
import os
import sys
import unittest

import support

sys.path.insert(0, os.path.join(support.SERVICE, "tools"))


def old_draft(folder, with_goal):
    c = support.Client()
    c.call("study.new")
    c.call("flow.answer", card="A1.sentence", value="How hot does it get?")
    c.call("geometry.add_body", shape="box", size={"x": 10, "y": 10, "z": 10}, unit="cm")
    c.call("geometry.add_body", shape="sphere", size={"outer_diameter": 4}, unit="cm",
           position={"x": 30, "y": 0, "z": 0})
    c.call("flow.answer", card="A3.matter:Body 1", value={"source": "library", "name": "316 stainless steel"})
    if with_goal:
        c.call("flow.answer", card="B2.quantity:new", value="temperature")
        c.call("flow.answer", card="B5.loads", value=[{"load": "heat_load", "value": 10.0}])
    path = os.path.join(folder, f"draft_{'goal' if with_goal else 'nogoal'}.json")
    c.call("study.save", path=path)
    return path


def changed_keys(a, b, path=""):
    out = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            p = f"{path}.{k}" if path else k
            if k not in a or k not in b:
                out.append(p)
            else:
                out += changed_keys(a[k], b[k], p)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            out += changed_keys(x, y, f"{path}[{i}]")
    elif a != b:
        out.append(path)
    return out


class OpeningAndLooking(unittest.TestCase):
    def test_an_old_draft_is_unchanged_but_for_where_the_person_stood(self):
        folder = support.fresh_dir("old_drafts")
        for with_goal in (True, False):
            path = old_draft(folder, with_goal)
            with open(path, encoding="utf-8") as handle:
                before = json.load(handle)
            self.assertTrue(before["multiphysics_desktop"]["draft"])
            c = support.Client()
            c.call("study.open", path=path)
            flow = c.call("thought.flow")
            self.assertEqual(flow["opened_as"], "draft")
            for card in ("system", "effects", "question", "model"):
                c.call("thought.stand", card=card)
                reply = c.call("thought.card", card=card)
                self.assertIn("card", reply)
            again = os.path.join(folder, "looked.json")
            c.call("study.save", path=again)
            with open(again, encoding="utf-8") as handle:
                after = json.load(handle)
            changed = [k for k in changed_keys(before, after)
                       if k not in ("multiphysics_desktop.reached", "multiphysics_desktop.thought_reached")
                       and not k.startswith("multiphysics_desktop.reached.")]
            self.assertEqual(changed, [], f"with_goal={with_goal}")
            self.assertEqual(len(after.get("goals") or []), len(before.get("goals") or []), "no goal proposed")


class Leftovers(unittest.TestCase):
    def test_a_zero_heating_carrier_row_is_named_by_the_effect_kind(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="A", material={"source": "library", "name": "316 stainless steel"})
        c.call("part.add", shape="box", name="B", position={"x": 30, "y": 0, "z": 0},
               material={"source": "library", "name": "316 stainless steel"})
        e = c.call("effect.add", kind="heating", parts=["A"])["card"]["open"]["row"].split(":", 1)[1]
        c.call("effect.set", effect=e, amounts={"power": {"value": 100, "unit": "W"}})
        c.call("thought.card", card="question")
        card = c.call("thought.card", card="model")["card"]
        printed = [r.get(k) for r in card["rows"] for k in ("name", "line", "short")] + [e["line"] for e in card["links"]]
        self.assertNotIn("A heating power", json.dumps(printed), "the core's label stays under core only")
        carriers = [r for r in card["rows"] if r.get("capability") == "heat_load"]
        for r in carriers:
            self.assertEqual(r["name"]["key"], "effect.kind.heating")
            self.assertEqual(r["line"]["args"]["level_key"], "model.level.carrier.profile")

    def test_a_measurement_file_that_does_not_read_is_said_in_words(self):
        folder = support.fresh_dir("bad_measurements")
        path = os.path.join(folder, "bad.txt")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("not, numbers\nat, all\n")
        c = support.Client()
        got = c.call("have.preview", path=path)
        self.assertFalse(got["ok"])
        self.assertEqual((got["refusal"]["key"], got["refusal"]["args"]["file"]),
                         ("have.measurement_unreadable", "bad.txt"))
        self.assertEqual(got["refusal"]["core"]["source"], "core")
        from mpservice import modelcard
        said = modelcard.keyed_problem({"key": None, "text": "Could not read measurements from bad.txt.",
                                        "source": "core"})
        self.assertEqual(said["key"], "have.measurement_unreadable")

    def test_substances_carry_their_ids(self):
        c = support.Client()
        c.call("study.new")
        found = c.call("catalog.materials", query="")
        self.assertTrue(all(s["id"] == s["name"] for s in found["substances_library"]))
        self.assertTrue(all(e["component_ids"] == [x[0] for x in e["components"]] for e in found["library"]))
        c.call("part.add", shape="box", name="A", material={"source": "library", "name": "316 stainless steel"})
        body = [b for b in c.call("geometry.scene")["bodies"] if b["name"] == "A"][0]
        matter = body["matter"]
        self.assertEqual(matter["component_ids"], [x[0] for x in matter["components"]])
        self.assertTrue(all(row["id"] == row["name"] for row in matter["composition"]))


if __name__ == "__main__":
    unittest.main()
