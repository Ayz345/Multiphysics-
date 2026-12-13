"""A drawing pulled or turned (the core's door P) and chosen edges rounded or bevelled (door E), as steps
of the part screen. Volumes are held to their closed forms."""

import math
import unittest

import support

R2 = math.sqrt(0.5)
BASE = {"id": "s1", "name": "Base", "shape": "box", "op": None, "size": {"x": 100, "y": 60, "z": 8}, "unit": "mm",
        "position": {"x": 0, "y": 0, "z": 0}}
TOP = {"origin": [0, 0, 4], "u": [1, 0, 0], "v": [0, 1, 0]}
FRONT = {"origin": [0, 0, 0], "u": [1, 0, 0], "v": [0, 0, 1]}
# a 56 x 16 slot, its round ends each drawn through their middle, as the screen draws it
SLOT = {"kind": "path", "points": [[-20, -8], [20, -8], [28, 0], [20, 8], [-20, 8], [-28, 0]], "closed": True,
        "arcs": {"1": [20 + 8 * R2, -8 * R2], "2": [20 + 8 * R2, 8 * R2], "4": [-20 - 8 * R2, 8 * R2],
                 "5": [-20 - 8 * R2, -8 * R2]}}
HOLE = {"kind": "circle", "x": 0, "y": 0, "r": 5}
SLOT_MM2 = 40 * 16 + math.pi * 64
HUB = {"kind": "path", "points": [[6, 4], [18, 4], [18, 12], [11, 12], [11, 30], [6, 30]], "closed": True}


def sketch(sid, plane, shapes, make, op="fuse", **more):
    return {"id": sid, "name": more.pop("name", sid), "shape": "sketch", "op": op, "unit": "mm",
            "sketch": {"plane": plane, "shapes": shapes, "make": make}, **more}


class Drawn(unittest.TestCase):
    def setUp(self):
        self.c = support.Client()
        self.c.call("study.new")

    def preview(self, *steps, **more):
        return self.c.call("part.steps_preview", steps=list(steps), **more)

    def test_a_slot_with_a_hole_pulled_from_the_top(self):
        seen = self.preview(BASE, sketch("s2", TOP, [SLOT, HOLE], {"kind": "pull", "length": 20}))
        self.assertTrue(seen["ok"], seen["refused"])
        want = 48 + (SLOT_MM2 - math.pi * 25) * 20 / 1e3
        self.assertAlmostEqual(seen["volume_cm3"], want, places=6)
        self.assertAlmostEqual(seen["size_mm"][2], 28, places=3)

    def test_a_slot_cut_right_through_and_to_a_depth(self):
        through = self.preview(BASE, sketch("s2", TOP, [SLOT], {"kind": "pull", "length": 1}, op="cut", through=True))
        self.assertTrue(through["ok"], through["refused"])
        self.assertAlmostEqual(through["volume_cm3"], 48 - SLOT_MM2 * 8 / 1e3, places=6)
        self.assertGreater(through["steps"][1]["length_mm"], 8)
        deep = self.preview(BASE, sketch("s2", TOP, [SLOT], {"kind": "pull", "length": 3}, op="cut"))
        self.assertAlmostEqual(deep["volume_cm3"], 48 - SLOT_MM2 * 3 / 1e3, places=6)

    def test_a_hub_turned_alone_on_the_front_plane_stands_upright(self):
        seen = self.preview(sketch("s1", FRONT, [HUB], {"kind": "turn", "axis": "v", "angle": 360}, op=None))
        self.assertTrue(seen["ok"], seen["refused"])
        area, mx = 12 * 8 + 5 * 18, 12 * 8 * 12 + 5 * 18 * 8.5
        self.assertAlmostEqual(seen["volume_cm3"], 2 * math.pi * mx / 1e3, places=6)
        # turned about the drawing's own v, which is the part's z: 36 across, 26 high
        self.assertEqual([round(v, 3) for v in seen["size_mm"]], [36, 36, 26])
        self.assertTrue(seen["surface"]["points"])
        half = self.preview(sketch("s1", FRONT, [HUB], {"kind": "turn", "axis": "v", "angle": 180}, op=None))
        self.assertAlmostEqual(half["volume_cm3"], math.pi * mx / 1e3, places=6)
        del area

    def test_the_axis_may_be_a_line_of_the_drawing(self):
        on = {"kind": "path", "points": [[0, 0], [10, 0], [10, 20], [0, 20]], "closed": True}
        seen = self.preview(sketch("s1", FRONT, [on], {"kind": "turn", "axis": {"shape": 0, "piece": 3},
                                                        "angle": 360}, op=None))
        self.assertTrue(seen["ok"], seen["refused"])
        self.assertAlmostEqual(seen["volume_cm3"], math.pi * 100 * 20 / 1e3, places=6)

    def test_refusals_name_the_step(self):
        open_ = dict(SLOT, closed=False)
        seen = self.preview(BASE, sketch("s2", TOP, [open_], {"kind": "pull", "length": 5}))
        self.assertEqual((seen["refused"]["step"], seen["refused"]["code"]), ("s2", "sketch_open"))
        across = self.preview(sketch("s1", FRONT, [HUB], {"kind": "turn", "axis": "u", "angle": 360}, op=None))
        self.assertTrue(across["ok"], across["refused"])
        crossing = {"kind": "path", "points": [[-20, -12], [20, 12], [20, -12], [-20, 12]], "closed": True}
        seen = self.preview(BASE, sketch("s2", TOP, [crossing], {"kind": "pull", "length": 5}))
        self.assertEqual((seen["refused"]["step"], seen["refused"]["code"]), ("s2", "cad_refused"))
        self.assertTrue(seen["refused"]["core"]["text"])
        out = self.preview(BASE, sketch("s2", TOP, [SLOT, dict(HOLE, y=18)], {"kind": "pull", "length": 5}))
        self.assertEqual(out["refused"]["code"], "cad_refused")
        both = {"kind": "path", "points": [[-6, 4], [18, 4], [18, 12], [-6, 12]], "closed": True}
        seen = self.preview(sketch("s1", FRONT, [both], {"kind": "turn", "axis": "v", "angle": 360}, op=None))
        self.assertEqual(seen["refused"]["code"], "cad_refused")

    def test_written_alone_it_stands_where_its_plane_does_and_comes_back(self):
        hub = sketch("s1", dict(FRONT, origin=[0, 10, 0]), [HUB], {"kind": "turn", "axis": "v", "angle": 360}, op=None)
        self.c.call("part.set_steps", steps=[hub], name="Hub")
        body = next(b for b in self.c.call("geometry.scene")["bodies"] if b["name"] == "Hub")
        self.assertAlmostEqual(body["part"]["volume_m3"] * 1e9, 2 * math.pi * (12 * 8 * 12 + 5 * 18 * 8.5), places=3)
        back = self.c.call("part.steps", part="Hub")["steps"]
        self.assertEqual(back[0]["sketch"]["plane"]["origin"], [0, 10, 0])
        # made again with one more step: the frame of the lone drawing is taken off, not added twice
        cut = sketch("s2", {"origin": [0, 10, 30], "u": [1, 0, 0], "v": [0, 1, 0]}, [dict(HOLE, r=3)],
                     {"kind": "pull", "length": 1}, op="cut", through=True)
        out = self.c.call("part.set_steps", part="Hub", steps=back + [cut])
        self.assertFalse(out.get("refused"))
        again = self.c.call("part.steps", part="Hub")["steps"]
        self.assertEqual(len(again), 2)
        self.c.call("part.set_steps", part="Hub", steps=again[:1])
        body = next(b for b in self.c.call("geometry.scene")["bodies"] if b["name"] == "Hub")
        self.assertAlmostEqual(body["part"]["volume_m3"] * 1e9, 2 * math.pi * (12 * 8 * 12 + 5 * 18 * 8.5), places=3)


class Edges(unittest.TestCase):
    def setUp(self):
        self.c = support.Client()
        self.c.call("study.new")

    def preview(self, *steps, **more):
        return self.c.call("part.steps_preview", steps=list(steps), **more)

    def upright(self, *steps):
        seen = self.preview(*steps, edges=True)
        self.assertTrue(seen["ok"], seen["refused"])
        lines = [e["signature"] for e in seen["surface"]["edges"]]
        return [s for s in lines if s["type"] == "Line" and abs(s["box"][5] - s["box"][2] - s["length"]) < 1e-6]

    def test_one_plain_step_gives_its_edges(self):
        seen = self.preview(BASE, edges=True)
        self.assertEqual(len(seen["surface"]["edges"]), 12)
        self.assertEqual(len(self.upright(BASE)), 4)

    def test_the_four_upright_edges_rounded_and_bevelled(self):
        four = self.upright(BASE)
        r = 5
        seen = self.preview(BASE, {"id": "s2", "name": "Round", "shape": "round", "size": {"r": r}, "edges": four})
        self.assertTrue(seen["ok"], seen["refused"])
        self.assertAlmostEqual(seen["volume_cm3"], (48000 - 4 * (r * r - math.pi * r * r / 4) * 8) / 1e3, places=6)
        self.assertEqual(seen["steps"][1]["count"], 4)
        seen = self.preview(BASE, {"id": "s2", "name": "Bevel", "shape": "bevel", "size": {"r": 2}, "edges": four})
        self.assertAlmostEqual(seen["volume_cm3"], (48000 - 4 * 2 * 8) / 1e3, places=6)

    def test_edges_of_a_pulled_slot_and_a_step_after_them(self):
        pulled = sketch("s2", TOP, [SLOT], {"kind": "pull", "length": 20})
        before = self.preview(BASE, pulled, edges=True)
        top = [e["signature"] for e in before["surface"]["edges"]
               if abs(e["signature"]["centre"][2] * 1e3 - 24) < 1e-6]
        self.assertEqual(len(top), 4)           # two lines and two half circles: OpenCASCADE joins the quarter arcs
        rounded = {"id": "s3", "name": "Round", "shape": "round", "size": {"r": 1}, "edges": top}
        hole = sketch("s4", TOP, [dict(HOLE, r=2, x=40, y=20)], {"kind": "pull", "length": 1}, op="cut", through=True)
        seen = self.preview(BASE, pulled, rounded, hole)
        self.assertTrue(seen["ok"], seen["refused"])
        self.assertLess(seen["volume_cm3"], 48 + SLOT_MM2 * 20 / 1e3)

    def test_refusals(self):
        four = self.upright(BASE)
        first = self.preview({"id": "s1", "shape": "round", "size": {"r": 1}, "edges": four})
        self.assertEqual(first["refused"]["code"], "edges_first")
        big = self.preview(BASE, {"id": "s2", "name": "Round", "shape": "round", "size": {"r": 40}, "edges": four})
        self.assertEqual((big["refused"]["step"], big["refused"]["code"]), ("s2", "cad_refused"))
        moved = dict(BASE, size={"x": 90, "y": 60, "z": 8})
        gone = self.preview(moved, {"id": "s2", "name": "Round", "shape": "round", "size": {"r": 2}, "edges": four})
        self.assertEqual((gone["refused"]["step"], gone["refused"]["code"]), ("s2", "cad_refused"))

    def test_written_and_read_back(self):
        four = self.upright(BASE)
        steps = [BASE, {"id": "s2", "name": "Round", "shape": "round", "size": {"r": 5}, "edges": four}]
        out = self.c.call("part.set_steps", steps=steps, name="Plate")
        self.assertFalse(out.get("refused"))
        back = self.c.call("part.steps", part="Plate")["steps"]
        self.assertEqual([s["shape"] for s in back], ["box", "round"])
        self.assertEqual(len(back[1]["edges"]), 4)


class Helper(unittest.TestCase):
    """The assistant draws, pulls and rounds on the part screen's draft (part.step_draw, part.step_edges)."""

    def setUp(self):
        self.c = support.Client()
        self.c.call("study.new")
        self.c.call("part.draft_set", steps=[BASE])

    def apply(self, tool, inp, text):
        return self.c.call("assistant.apply", tool=tool, input=inp, text=text)

    def test_the_tools_are_offered_with_the_draft(self):
        names = {t["name"] for t in self.c.call("assistant.tools")["tools"]}
        self.assertTrue({"part.step_draw", "part.step_edges"} <= names)

    def test_a_slot_with_a_hole_pulled_from_the_top(self):
        text = "Üstüne 56 × 16 mm yuva çiz, ortasında Ø10 mm delik, 20 mm çek."
        out = self.apply("part.step_draw", {
            "on": "z+", "outline": {"kind": "slot", "length": {"value": 56, "unit": "mm"},
                                    "width": {"value": 16, "unit": "mm"}},
            "holes": [{"kind": "circle", "d": {"value": 10, "unit": "mm"}}], "length": {"value": 20, "unit": "mm"},
            "source": "stated", "quotes": {"outline": "56 × 16 mm", "holes": "Ø10 mm", "length": "20 mm"}}, text)
        self.assertTrue(out["ok"], out["refused"])
        step = self.c.call("part.draft_get")["draft"]["steps"][-1]
        self.assertEqual((step["shape"], step["sketch"]["plane"]["origin"]), ("sketch", [0, 0, 4]))
        want = 48 + (SLOT_MM2 - math.pi * 25) * 20 / 1e3
        self.assertAlmostEqual(out["digest"]["part_draft"]["solid"]["volume_cm3"], want, places=3)
        self.assertEqual(self.c.call("geometry.scene")["bodies"], [])

    def test_a_length_the_person_did_not_say_is_refused(self):
        inp = {"on": "z+", "outline": {"kind": "rect", "w": {"value": 20, "unit": "mm"},
                                       "h": {"value": 10, "unit": "mm"}},
               "length": {"value": 15, "unit": "mm"}, "source": "stated", "quotes": {"outline": "20 × 10 mm"}}
        out = self.apply("part.step_draw", inp, "Üstüne 20 × 10 mm dikdörtgen çiz ve çek")
        self.assertTrue(out["refused"])
        self.assertEqual(len(self.c.call("part.draft_get")["draft"]["steps"]), 1)

    def test_the_four_upright_edges_rounded(self):
        text = "Dört dik kenarı 5 mm yuvarla."
        out = self.apply("part.step_edges", {"kind": "round", "r": {"value": 5, "unit": "mm"}, "edges": "upright",
                                             "source": "stated", "quotes": {"r": "5 mm"}}, text)
        self.assertTrue(out["ok"], out["refused"])
        step = self.c.call("part.draft_get")["draft"]["steps"][-1]
        self.assertEqual((step["shape"], len(step["edges"])), ("round", 4))
        self.assertAlmostEqual(out["digest"]["part_draft"]["solid"]["volume_cm3"],
                               (48000 - 4 * (25 - math.pi * 25 / 4) * 8) / 1e3, places=3)

    def test_upright_edges_where_a_slot_meets_its_round_ends_are_left_out(self):
        self.c.call("part.draft_set", steps=[BASE, sketch("s2", TOP, [SLOT], {"kind": "pull", "length": 20})])
        out = self.apply("part.step_edges", {"kind": "round", "r": {"value": 1, "unit": "mm"}, "edges": "upright",
                                             "source": "stated", "quotes": {"r": "1 mm"}}, "Dik kenarları 1 mm yuvarla")
        self.assertTrue(out["ok"], out["refused"])
        edges = self.c.call("part.draft_get")["draft"]["steps"][-1]["edges"]
        self.assertEqual(sorted(round(e["length"] * 1e3, 6) for e in edges), [8, 8, 8, 8])

    def test_the_top_edges_bevelled_and_a_size_that_does_not_fit(self):
        out = self.apply("part.step_edges", {"kind": "bevel", "r": {"value": 1, "unit": "mm"}, "edges": "top",
                                             "source": "stated", "quotes": {"r": "1 mm"}}, "Üst kenarlara 1 mm pah")
        self.assertTrue(out["ok"], out["refused"])
        self.assertEqual(len(self.c.call("part.draft_get")["draft"]["steps"][-1]["edges"]), 4)
        out = self.apply("part.step_edges", {"kind": "round", "r": {"value": 40, "unit": "mm"}, "edges": "upright",
                                             "source": "stated", "quotes": {"r": "40 mm"}}, "Dik kenarları 40 mm yuvarla")
        self.assertTrue(out["refused"])


if __name__ == "__main__":
    unittest.main()
