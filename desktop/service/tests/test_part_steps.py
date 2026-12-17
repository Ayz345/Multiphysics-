"""A part built step by step - nested recipes through g4cad, copies by rule, and the steps kept with the
study so a rule (a count, "right through") can be changed later."""

import copy
import math
import os
import tempfile
import unittest

import support
from mpservice import partsteps


def box(x, y, z, at=(0, 0, 0), op=None, sid="s1", **more):
    return {"id": sid, "name": more.pop("name", sid), "shape": "box", "op": op, "size": {"x": x, "y": y, "z": z},
            "unit": "mm", "position": dict(zip("xyz", at)), **more}


def tube(d, length, at=(0, 0, 0), op="cut", sid="s3", inner=0, **more):
    return {"id": sid, "name": more.pop("name", sid), "shape": "tube", "op": op,
            "size": {"outer_diameter": d, "inner_diameter": inner, "length": length}, "unit": "mm",
            "position": dict(zip("xyz", at)), **more}


BASE = box(100, 60, 8)
FINS = box(2, 60, 40, (0, 0, 24), "fuse", "s2", name="Fin", pattern={"kind": "row", "along": "x", "count": 5})
HOLE = tube(6, 10, (32, -22, 0), through=True, name="Hole")


class Preview(unittest.TestCase):
    def setUp(self):
        self.c = support.Client()
        self.c.call("study.new")

    def preview(self, *steps, **more):
        return self.c.call("part.steps_preview", steps=list(steps), **more)

    def test_the_heat_sink_with_a_hole_is_one_solid(self):
        seen = self.preview(BASE, FINS, HOLE)
        self.assertTrue(seen["ok"], seen["refused"])
        self.assertAlmostEqual(seen["volume_cm3"], 48 + 24 - math.pi * 0.3 ** 2 * 0.8, places=6)
        self.assertEqual([round(s, 2) for s in seen["size_mm"]], [100, 60, 48])
        self.assertTrue(seen["surface"]["triangles"])
        fin = seen["steps"][1]
        self.assertEqual(fin["count"], 5)
        self.assertEqual([p["position"]["x"] for p in fin["pieces"]], [-49, -24.5, 0, 24.5, 49])
        self.assertAlmostEqual(fin["gap_mm"], 22.5)
        # right through: past everything before it
        self.assertEqual(seen["steps"][2]["position"]["z"], 20)
        self.assertAlmostEqual(seen["steps"][2]["size"]["length"], 48 * 1.2)
        self.assertEqual(self.c.call("geometry.scene")["bodies"], [])        # nothing written

    def test_one_step_is_a_plain_shape(self):
        seen = self.preview(BASE)
        self.assertTrue(seen["ok"] and seen["single"])
        self.assertAlmostEqual(seen["volume_cm3"], 48)
        self.assertIsNone(seen["surface"])

    def test_copies_in_a_ring_and_mirrored(self):
        ring = tube(4, 10, (20, 0, 0), through=True, pattern={"kind": "ring", "count": 4})
        seen = self.preview(BASE, ring)
        self.assertTrue(seen["ok"], seen["refused"])
        at = [(p["position"]["x"], p["position"]["y"]) for p in seen["steps"][1]["pieces"]]
        for got, want in zip(at, [(20, 0), (0, 20), (-20, 0), (0, -20)]):
            self.assertAlmostEqual(got[0], want[0])
            self.assertAlmostEqual(got[1], want[1])
        self.assertAlmostEqual(seen["volume_cm3"], 48 - 4 * math.pi * 0.04 * 0.8, places=6)
        four = tube(4, 10, (42, 22, 0), through=True, pattern={"kind": "mirror", "x": True, "y": True})
        seen = self.preview(BASE, four)
        self.assertEqual({(p["position"]["x"], p["position"]["y"]) for p in seen["steps"][1]["pieces"]},
                         {(42, 22), (-42, 22), (42, -22), (-42, -22)})
        self.assertAlmostEqual(seen["volume_cm3"], 48 - 4 * math.pi * 0.04 * 0.8, places=6)

    def test_a_mirrored_turn_is_the_mirror_image(self):
        # a slat leaning 30 degrees about z, mirrored across x: it leans -30
        slat = box(30, 4, 8, (20, 0, 8), "fuse", "s2", rotation={"axis": [0, 0, 1], "angle": 30},
                   pattern={"kind": "mirror", "x": True, "y": False})
        seen = self.preview(BASE, slat)
        self.assertTrue(seen["ok"], seen["refused"])
        a, b = [p["rotation"] for p in seen["steps"][1]["pieces"]]
        self.assertAlmostEqual(a["angle"] * a["axis"][2], 30)
        self.assertAlmostEqual(b["angle"] * b["axis"][2], -30)
        self.assertAlmostEqual(seen["volume_cm3"], 48 + 2 * 0.96, places=6)

    def test_a_ring_turns_its_copies(self):
        arm = box(20, 4, 8, (15, 0, 8), "fuse", "s2", pattern={"kind": "ring", "count": 3})
        pieces = self.preview(BASE, arm)["steps"][1]["pieces"]
        self.assertIsNone(pieces[0]["rotation"])
        self.assertAlmostEqual(pieces[1]["rotation"]["angle"], 120)

    def test_a_row_by_its_pitch_and_a_row_of_holes_with_equal_gaps(self):
        pins = tube(3, 8, (-20, 0, 8), "fuse", "s2", pattern={"kind": "row", "along": "x", "count": 3, "pitch": 10})
        seen = self.preview(BASE, pins)
        self.assertEqual([p["position"]["x"] for p in seen["steps"][1]["pieces"]], [-20, -10, 0])
        holes = tube(4, 10, (0, 0, 0), through=True, pattern={"kind": "row", "along": "x", "count": 4})
        seen = self.preview(BASE, holes)
        self.assertEqual([p["position"]["x"] for p in seen["steps"][1]["pieces"]], [-37.5, -12.5, 12.5, 37.5])

    def test_common_keeps_what_is_shared(self):
        seen = self.preview(BASE, tube(40, 30, op="common", sid="s2"))
        self.assertTrue(seen["ok"], seen["refused"])
        self.assertAlmostEqual(seen["volume_cm3"], math.pi * 4 * 0.8, places=6)

    def test_a_refusal_names_the_step(self):
        away = box(10, 10, 10, (0, 0, 50), "fuse", "s9", name="Island")
        last = tube(4, 10, (0, 0, 0), through=True, sid="s4")
        seen = self.preview(BASE, away, last)
        self.assertFalse(seen["ok"])
        self.assertEqual((seen["refused"]["step"], seen["refused"]["code"]), ("s9", "cad_refused"))
        self.assertIn("Island", seen["refused"]["text"]["text"])
        self.assertTrue(seen["refused"]["core"]["text"])
        missing = self.preview(BASE, dict(HOLE, position={"x": 57, "y": -22, "z": 0}))
        self.assertEqual((missing["refused"]["step"], missing["refused"]["code"]), ("s3", "cut_misses"))
        crowd = dict(FINS, pattern={"kind": "row", "along": "x", "count": 60})
        self.assertEqual(self.preview(BASE, crowd)["refused"]["code"], "no_room")
        sized = self.preview(BASE, dict(HOLE, size={"outer_diameter": 0, "length": 1}))
        self.assertEqual((sized["refused"]["step"], sized["refused"]["code"]), ("s3", "bad_size"))

    def test_without_the_solid_only_the_copies_are_worked_out(self):
        seen = self.preview(BASE, FINS, solid=False)
        self.assertEqual(seen["steps"][1]["count"], 5)
        self.assertIsNone(seen["surface"])
        self.assertIsNone(seen["volume_cm3"])


class Written(unittest.TestCase):
    def setUp(self):
        self.c = support.Client()
        self.c.call("study.new")

    def body(self, name):
        return next(b for b in self.c.call("geometry.scene")["bodies"] if b["name"] == name)

    def test_a_part_from_steps_and_the_steps_come_back(self):
        made = self.c.call("part.set_steps", steps=[BASE, FINS, HOLE], name="Sink")
        self.assertNotIn("refused", {k for k, v in made.items() if v})
        self.assertAlmostEqual(self.body("Sink")["volume_m3"] * 1e6, 72 - math.pi * 0.09 * 0.8, places=6)
        back = self.c.call("part.steps", part="Sink")["steps"]
        self.assertEqual(back[1]["pattern"], {"kind": "row", "along": "x", "count": 5, "pitch": None})
        self.assertTrue(back[2]["through"])

    def test_the_count_is_changed_later_and_the_matter_and_place_are_kept(self):
        self.c.call("part.set_steps", steps=[BASE, FINS], name="Sink", position={"x": 5, "y": 0, "z": 0})
        self.c.call("part.material", parts=["Sink"], choice={"source": "library", "name": "316 stainless steel"})
        before = self.body("Sink")
        self.assertTrue(before["filled"])
        steps = self.c.call("part.steps", part="Sink")["steps"]
        steps[1]["pattern"]["count"] = 7
        out = self.c.call("part.set_steps", part="Sink", steps=steps, name="Cooler")
        self.assertIsNone(out.get("refused"))
        after = self.body("Cooler")
        self.assertTrue(after["filled"])
        self.assertEqual(after["centre_m"], before["centre_m"])
        self.assertAlmostEqual(after["volume_m3"] * 1e6, 48 + 7 * 4.8, places=6)
        self.assertEqual(self.c.call("part.steps", part="Cooler")["steps"][1]["pattern"]["count"], 7)
        self.assertEqual([b["name"] for b in self.c.call("geometry.scene")["bodies"]], ["Cooler"])

    def test_a_new_part_stands_beside_the_last_one(self):
        self.c.call("part.add", shape="box", name="Chip", size={"x": 4, "y": 4, "z": 1}, unit="cm",
                    position={"x": 0, "y": 0, "z": 0})
        self.c.call("part.set_steps", steps=[BASE, FINS], name="Sink")
        sink = self.body("Sink")
        low = sink["centre_m"][0] + sink["part"]["box_m"][0]
        self.assertAlmostEqual(low, 0.02, places=6)                       # its box against the chip's +x side
        middle = sink["centre_m"][2] + (sink["part"]["box_m"][2] + sink["part"]["box_m"][5]) / 2
        self.assertAlmostEqual(middle, 0.0, places=6)
        # made again, it stays where it is
        self.c.call("part.set_steps", part="Sink", steps=[BASE, FINS, HOLE])
        self.assertEqual(self.body("Sink")["centre_m"], sink["centre_m"])

    def test_the_steps_are_in_the_file(self):
        self.c.call("part.set_steps", steps=[BASE, FINS, HOLE], name="Sink")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "s.json")
            self.c.call("study.save", path=path)
            other = support.Client()
            other.call("study.open", path=path)
            back = other.call("part.steps", part="Sink")["steps"]
        self.assertEqual(back[1]["pattern"]["count"], 5)
        self.assertEqual([s["name"] for s in back], ["s1", "Fin", "Hole"])

    def test_steps_that_no_longer_make_the_part_are_read_from_its_recipe(self):
        self.c.call("part.set_steps", steps=[BASE, FINS, HOLE], name="Sink")
        session = self.c.service.session
        session.part_steps["Sink"][1]["pattern"]["count"] = 3        # as if the file was edited elsewhere
        back = self.c.call("part.steps", part="Sink")["steps"]
        self.assertEqual(len(back), 7)                               # base, five fins, the hole, each a step
        self.assertEqual([s["op"] for s in back], [None] + ["fuse"] * 5 + ["cut"])
        seen = self.c.call("part.steps_preview", steps=back)
        self.assertAlmostEqual(seen["volume_cm3"], 72 - math.pi * 0.09 * 0.8, places=6)

    def test_a_part_the_assistant_made_opens_as_steps(self):
        self.c.call("geometry.add_combined", op="cut", name="Plate", of={"shape": "box", "unit": "cm",
                                                                       "size": {"x": 10, "y": 10, "z": 1}},
                    **{"with": [{"shape": "tube", "unit": "cm", "size": {"outer_diameter": 2, "length": 2}}]})
        back = self.c.call("part.steps", part="Plate")["steps"]
        self.assertEqual([(s["shape"], s["op"], s["unit"]) for s in back], [("box", None, "mm"), ("tube", "cut", "mm")])
        self.assertEqual(back[1]["size"]["outer_diameter"], 20)

    def test_a_plain_part_grows_into_one_of_steps_and_back(self):
        self.c.call("part.add", shape="box", name="Plate", size={"x": 10, "y": 6, "z": 0.8}, unit="cm",
                    position={"x": 1, "y": 2, "z": 3})
        steps = self.c.call("part.steps", part="Plate")["steps"]
        self.assertEqual((len(steps), steps[0]["size"]["x"]), (1, 100))
        out = self.c.call("part.set_steps", part="Plate", steps=steps + [FINS])
        self.assertIsNone(out.get("refused"))
        body = self.body("Plate")
        self.assertEqual(body["shape"], "cad")
        self.assertEqual([round(v, 9) for v in body["centre_m"]], [0.01, 0.02, 0.03])
        self.c.call("part.set_steps", part="Plate", steps=steps)
        self.assertEqual(self.body("Plate")["shape"], "box")
        self.assertEqual(self.c.service.session.part_steps, {})

    def test_the_card_shows_every_piece_with_its_own_operation(self):
        self.c.call("part.set_steps", steps=[BASE, FINS, HOLE], name="Sink")
        card = self.c.call("thought.card", card="system", open={"row": "part:Sink", "section": "shape"})["card"]
        found = []

        def walk(node):
            if isinstance(node, dict):
                if node.get("id") == "part_recipe":
                    found.append(node)
                for v in node.values():
                    walk(v)
            elif isinstance(node, list):
                for v in node:
                    walk(v)
        walk(card)
        value = found[0]["value"]
        self.assertEqual(value["op"], "mixed")
        self.assertEqual([p["op"] for p in value["operands"]], [None] + ["fuse"] * 5 + ["cut"])
        self.assertEqual(value["operands"][1]["sources"]["position"], "rule")
        self.assertEqual(value["operands"][0]["sources"]["size"], "stated")
        self.assertEqual(found[0]["display"]["key"], "part.recipe.mixed")

    def test_a_refusal_leaves_the_study_as_it_was(self):
        self.c.call("part.set_steps", steps=[BASE, FINS], name="Sink")
        before = copy.deepcopy(self.c.call("study.get")["study"]["model"])
        out = self.c.call("part.set_steps", part="Sink", steps=[BASE, dict(HOLE, position={"x": 90, "y": 0, "z": 0})])
        self.assertEqual(out["refused"]["code"], "cut_misses")
        self.assertEqual(self.c.call("study.get")["study"]["model"], before)

    def test_removal_and_rename_take_the_steps_along(self):
        self.c.call("part.set_steps", steps=[BASE, FINS], name="Sink")
        self.c.call("part.edit", part="Sink", changes={"name": "Cooler"})
        self.assertEqual(list(self.c.service.session.part_steps), ["Cooler"])
        self.c.call("part.remove", part="Cooler")
        self.assertEqual(self.c.service.session.part_steps, {})

    def test_one_solid_of_several_has_no_steps(self):
        path = os.path.join(support.CORE, "examples", "engines", "wall.step")
        names = self.c.call("geometry.add_part_file", path=path)["names"]
        self.assertEqual(self.c.raw("part.steps", part=names[0])["error"]["data"]["code"], "not_steps")


class FromFile(unittest.TestCase):
    """A STEP file's one solid as a step: built on, cut into, read back, never copied."""

    PATH = os.path.join(support.CORE, "examples", "engines", "bracket.step").replace("\\", "/")

    def setUp(self):
        self.c = support.Client()
        self.c.call("study.new")
        self.look = self.c.call("geometry.part_file_look", path=self.PATH)["solids"][0]
        self.step = {"id": "f", "name": "Bracket", "shape": "file", "op": None, "size": {}, "unit": "mm",
                     "position": {"x": 0, "y": 0, "z": 0}, "file": {"path": self.PATH, "unit": None}}

    def preview(self, *steps):
        return self.c.call("part.steps_preview", steps=list(steps))

    def test_alone_it_is_the_file_s_solid(self):
        seen = self.preview(self.step)
        self.assertTrue(seen["ok"], seen["refused"])
        self.assertAlmostEqual(seen["volume_cm3"], self.look["volume_cm3"], places=6)
        self.assertTrue(seen["surface"]["triangles"])
        self.c.call("part.set_steps", steps=[self.step], name="Bracket")
        body = next(b for b in self.c.call("geometry.scene")["bodies"] if b["name"] == "Bracket")
        self.assertEqual((body["shape"], body["part"]["file"], body["part"]["made"]), ("cad", "bracket.step", False))

    def test_a_block_on_it_and_a_hole_in_it(self):
        x, y, z = self.look["size_mm"]
        box_ = self.look["box_m"]
        mid = [(box_[i] + box_[i + 3]) / 2 * 1e3 for i in range(3)]
        block = box(x, y, 10, (mid[0], mid[1], box_[5] * 1e3 + 5), "fuse", "b")
        seen = self.preview(self.step, block)
        self.assertTrue(seen["ok"], seen["refused"])
        self.assertAlmostEqual(seen["volume_cm3"], self.look["volume_cm3"] + x * y * 10 / 1e3, delta=0.02)
        out = self.c.call("part.set_steps", steps=[self.step, block], name="Built")
        self.assertIsNone(out.get("refused"))
        back = self.c.call("part.steps", part="Built")["steps"]
        self.assertEqual((back[0]["shape"], back[0]["file"]["path"]), ("file", self.PATH))
        # read from the recipe alone, the file's step is there too
        self.c.service.session.part_steps.clear()
        read = self.c.call("part.steps", part="Built")["steps"]
        self.assertEqual([s["shape"] for s in read], ["file", "box"])

    def test_a_file_s_part_opens_as_a_first_step(self):
        self.c.call("geometry.add_part_file", path=self.PATH)
        steps = self.c.call("part.steps", part="bracket")["steps"]
        self.assertEqual((len(steps), steps[0]["shape"], steps[0]["name"]), (1, "file", "bracket"))

    def test_what_a_step_cannot_take_is_said(self):
        wall = dict(self.step, file={"path": os.path.join(support.CORE, "examples", "engines", "wall.step")})
        self.assertEqual(self.preview(wall)["refused"]["code"], "bad_file")
        twice = dict(self.step, id="g", op="fuse", pattern={"kind": "mirror", "x": True, "y": False})
        self.assertEqual(self.preview(self.step, twice)["refused"]["code"], "bad_pattern")
        gone = dict(self.step, file={"path": "C:/no/such/file.step"})
        self.assertEqual(self.preview(gone)["refused"]["code"], "bad_file")


class Draft(unittest.TestCase):
    """The assistant on the part screen: part.step_* through assistant.apply, on the draft and nothing else."""

    def setUp(self):
        self.c = support.Client()
        self.c.call("study.new")
        self.c.call("part.draft_set", steps=[BASE, FINS])

    def apply(self, tool, inp, text):
        return self.c.call("assistant.apply", tool=tool, input=inp, text=text)

    def draft(self):
        return self.c.call("part.draft_get")["draft"]

    def test_only_the_draft_is_offered_while_it_is_open(self):
        names = {t["name"] for t in self.c.call("assistant.tools")["tools"]}
        self.assertTrue({"part.step_add", "part.step_set", "part.step_remove", "ask_person"} <= names)
        self.assertNotIn("part.add", names)
        out = self.apply("part.add", {"shape": "box", "source": "proposed"}, "bir kutu")
        self.assertEqual(out["refused"]["code"], "lock.tool.unknown")
        digest = self.c.call("thought.digest", card="system")["part_draft"]
        self.assertEqual([s["id"] for s in digest["steps"]], ["s1", "s2"])
        self.assertAlmostEqual(digest["solid"]["volume_cm3"], 72.0, places=3)
        self.c.call("part.draft_end")
        names = {t["name"] for t in self.c.call("assistant.tools")["tools"]}
        self.assertIn("part.add", names)
        self.assertNotIn("part.step_add", names)

    def test_four_holes_in_the_corners_from_the_sentence(self):
        text = "Köşelere Ø4 mm dört delik aç, kenardan 8 mm, boydan boya."
        out = self.apply("part.step_add", {
            "shape": "tube", "op": "cut", "name": "Delik", "size": {"outer_diameter": 4}, "unit": "mm",
            "place": {"from_edges": {"x+": {"value": 8, "unit": "mm"}, "y+": {"value": 8, "unit": "mm"}}},
            "through": True, "pattern": {"kind": "mirror", "x": True, "y": True}, "source": "stated",
            "quotes": {"size": "Ø4 mm", "place": "kenardan 8 mm"}}, text)
        self.assertTrue(out["ok"], out["refused"])
        draft = self.draft()
        hole = draft["steps"][-1]
        self.assertEqual((hole["position"]["x"], hole["position"]["y"]), (42, 22))
        self.assertEqual(draft["sources"][hole["id"]], {"size": "stated", "position": "rule"})
        self.assertAlmostEqual(out["digest"]["part_draft"]["solid"]["volume_cm3"], 72 - 4 * math.pi * 0.04 * 0.8,
                               places=3)
        self.assertEqual(self.c.call("geometry.scene")["bodies"], [])          # the study is untouched

    def test_a_number_the_person_did_not_say_is_refused(self):
        inp = {"shape": "tube", "op": "cut", "size": {"outer_diameter": 4}, "unit": "mm", "through": True,
               "place": {"from_edges": {"x+": {"value": 8, "unit": "mm"}}}, "source": "stated",
               "quotes": {"size": "Ø4 mm"}}
        out = self.apply("part.step_add", inp, "Ø4 mm bir delik aç")
        self.assertEqual(out["refused"]["code"], "lock.stated.no_quote")
        out = self.apply("part.step_add", dict(inp, sources={"size": "proposed"}), "Ø4 mm bir delik aç")
        self.assertEqual(out["refused"]["code"], "lock.proposed.not_allowed")
        self.assertEqual(len(self.draft()["steps"]), 2)

    def test_the_count_is_changed(self):
        out = self.apply("part.step_set", {"step": "s2", "pattern": {"kind": "row", "along": "x", "count": 7},
                                            "source": "stated", "quotes": {"pattern.count": "7 yap"}},
                         "Kanat sayısını 7 yap")
        self.assertTrue(out["ok"], out["refused"])
        self.assertEqual(self.draft()["steps"][1]["pattern"]["count"], 7)

    def test_a_part_from_nothing_and_a_refusal_in_the_core_s_words(self):
        self.c.call("part.draft_set", steps=[])
        text = "100 × 60 × 8 mm taban, üstüne 2 × 60 × 40 mm kanat, 5 tane"
        base = self.apply("part.step_add", {"shape": "box", "name": "Taban", "size": {"x": 100, "y": 60, "z": 8},
                                             "unit": "mm", "source": "stated",
                                             "quotes": {"size": "100 × 60 × 8 mm"}}, text)
        self.assertTrue(base["ok"], base["refused"])
        first = self.draft()["steps"][0]["id"]
        fins = self.apply("part.step_add", {
            "shape": "box", "op": "fuse", "name": "Kanat", "size": {"x": 2, "y": 60, "z": 40}, "unit": "mm",
            "place": {"on": {"step": first, "face": "z+"}}, "pattern": {"kind": "row", "along": "x", "count": 5},
            "source": "stated", "quotes": {"size": "2 × 60 × 40 mm", "pattern.count": "5 tane"}}, text)
        self.assertTrue(fins["ok"], fins["refused"])
        self.assertAlmostEqual(fins["digest"]["part_draft"]["solid"]["volume_cm3"], 72.0, places=3)
        nowhere = self.apply("part.step_add", {"shape": "box", "op": "fuse", "size": {"x": 2, "y": 60, "z": 40},
                                                "unit": "mm", "source": "stated",
                                                "quotes": {"size": "2 × 60 × 40 mm"}}, text)
        self.assertEqual(nowhere["refused"]["row_code"], "bad_rule")
        gone = self.apply("part.step_remove", {"step": first}, text)
        self.assertEqual(gone["refused"]["row_code"], "first_step")

    def test_the_turn_taken_back_takes_the_draft_back(self):
        snap = self.c.call("study.snapshot", label="turn")["id"]
        self.apply("part.step_remove", {"step": "s2"}, "kanatları sil")
        self.assertEqual(len(self.draft()["steps"]), 1)
        self.c.call("study.restore", id=snap)
        self.assertEqual(len(self.draft()["steps"]), 2)


class Recipe(unittest.TestCase):
    def test_steps_of_one_operation_are_one_level(self):
        pin = tube(3, 8, (0, 0, 8), "fuse", "s4")
        kind, made = partsteps.recipe(partsteps.expand(partsteps.clean([BASE, FINS, pin, HOLE])), "P")
        self.assertEqual((kind, made["op"], len(made["with"])), ("boolean", "cut", 1))
        inner = made["of"]["params"]["boolean"]
        self.assertEqual((inner["op"], len(inner["with"])), ("fuse", 6))
        self.assertEqual(inner["of"]["shape"], "box")


if __name__ == "__main__":
    unittest.main()
