"""A tube met across its end has no cell there when it is solved
through its thickness (heat.stack_1d), and heat.lumped does not carry a stated contact resistance. In the app,
what the core will refuse is not offered, and a setting the app
takes never leaves the person with no way out the app allows."""

import os
import unittest

import support

STEEL = {"source": "library", "name": "316 stainless steel"}
TUBE = {"outer_diameter": 4, "inner_diameter": 2, "length": 10}
END_TO_END = (5, 15)          # T1 spans z 0-10 cm, T2 10-20 cm: T2 meets T1 across T1's end


def tube(c, name, z, material=True, **size):
    params = {"shape": "tube", "name": name, "size": dict(TUBE, **size), "unit": "cm",
              "position": {"x": 0, "y": 0, "z": z}, "pos_unit": "cm"}
    if material:
        params["material"] = STEEL
    return c.request("part.add", params)


def study(*tubes):
    c = support.Client()
    c.call("study.new")
    for name, z, kw in tubes:
        tube(c, name, z, **kw)
    return c


def two_tubes(z2=END_TO_END[1], **kw):
    return study(("T1", END_TO_END[0], kw), ("T2", z2, kw))


def heat_with_goal(c):
    first = c.call("geometry.scene")["bodies"][0]["name"]
    e = [r for r in c.call("effect.add", kind="heating", parts=[first])["card"]["rows"]
         if r.get("effect", {}).get("kind") == "heating"][0]["effect"]["id"]
    c.call("effect.set", effect=e, amounts={"power": {"value": 50, "unit": "W"}})
    c.call("goal.add", quantity="temperature")
    c.call("study.set_kind", duration={"value": 1, "unit": "h"})


def heat_row(c):
    card = c.call("thought.card", card="model")["card"]
    return next(r for r in card["rows"] if r["kind"] == "solver" and r.get("capability") == "heat")


def levels(c):
    row = heat_row(c)
    opened = c.call("thought.card", card="model", open={"row": row["id"], "section": "level"})["card"]
    found = next(r for r in opened["rows"] if r.get("form"))
    return {lv["id"]: lv for s in found["form"]["sections"] for lv in s.get("levels") or []}


def held_inner(c, part="T1"):
    e = [r for r in c.call("effect.add", kind="held")["card"]["rows"]
         if r.get("effect", {}).get("kind") == "held"][-1]["effect"]["id"]
    return c.call("effect.set", effect=e, amounts={"temperature": {"value": 300, "unit": "C"}},
                  where={"part": part, "face": "inner"})


def assert_end_words(test, text, tube="T1", other="T2"):
    test.assertEqual(text["key"], "effects.profile.tube_end")
    test.assertEqual((text["args"]["tube"], text["args"]["other"], text["args"]["where"]),
                     (tube, other, f"across {tube}'s end"))
    test.assertEqual(text["core"], {"key": None, "text": f"across {tube}'s end", "source": "core",
                                    "from": "g4regions.how_met"})
    test.assertIn("finite-element solve", text["text"])


class NotOffered(unittest.TestCase):
    """Through the thickness is not offered where the core does not offer heat.stack_1d."""

    def test_two_tubes_end_to_end_are_not_offered_the_profile_in_the_cores_words(self):
        c = two_tubes()
        heat_with_goal(c)
        stack = levels(c)["heat/stack_1d"]
        self.assertFalse(stack["available"])
        self.assertEqual(stack["why_not"]["key"], "model.level.stack.end_met")
        self.assertEqual(stack["why_not"]["args"], {"tube": "T1", "other": "T2", "where": "across T1's end"})
        self.assertEqual(stack["why_not"]["core"]["from"], "g4regions.how_met")
        self.assertTrue(levels(c)["heat/lumped"]["available"])
        refused = c.call("phenomenon.set", row=heat_row(c)["id"], level="heat/stack_1d")["refused"]
        self.assertEqual(refused["text"], stack["why_not"])
        self.assertEqual(heat_row(c)["method"], "lumped")

    def test_tubes_apart_and_coaxial_shells_are_offered_it_as_before(self):
        for c in (two_tubes(z2=30),
                  study(("Inner", 5, {"outer_diameter": 2, "inner_diameter": 1}), ("Outer", 8, {}))):
            heat_with_goal(c)
            self.assertTrue(levels(c)["heat/stack_1d"]["available"])
            reply = c.call("phenomenon.set", row=heat_row(c)["id"], level="heat/stack_1d")
            self.assertNotIn("refused", reply)
            self.assertEqual(heat_row(c)["method"], "stack_1d")
            verdict = c.call("thought.card", card="model")["card"]["verdict"]
            self.assertTrue(verdict["can_run"], verdict)

    def test_a_tubes_end_on_a_box_keeps_the_boxs_own_reason(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="B", size={"x": 10, "y": 10, "z": 2}, unit="cm",
               position={"x": 0, "y": 0, "z": -1}, pos_unit="cm", material=STEEL)
        tube(c, "T1", 5)
        heat_with_goal(c)
        self.assertEqual(levels(c)["heat/stack_1d"]["why_not"]["key"], "model.level.stack.no_axis")


class RefusedWhenSet(unittest.TestCase):
    """A face condition or a contact resistance that would put a tube met across its end through the
    thickness is refused when it is set; so is a part placed against such a tube's end."""

    def test_a_held_face_is_refused_and_nothing_is_kept(self):
        c = two_tubes()
        refused = held_inner(c)["refused"]
        assert_end_words(self, refused["text"])
        self.assertFalse([e for e in c.call("thought.card", card="effects")["card"]["rows"]
                          if e.get("effect", {}).get("kind") == "held" and e["effect"].get("where", {}).get("face")])
        heat_with_goal(c)
        self.assertEqual(heat_row(c)["method"], "lumped")

    def test_a_contact_resistance_is_refused_the_same_way(self):
        c = two_tubes()
        reply = c.call("contact.set", between=["T1", "T2"], resistance={"value": 1e-4, "unit": "m2K/W"})
        assert_end_words(self, reply["refused"]["text"])
        row = next(r for r in c.call("thought.card", card="system")["card"]["rows"] if r["id"] == "contacts")
        self.assertIsNone(row["contacts"][0]["resistance"])

    def test_a_part_added_against_a_held_tubes_end_is_refused(self):
        c = study(("T1", END_TO_END[0], {}))
        self.assertNotIn("refused", held_inner(c))
        reply = tube(c, "T2", END_TO_END[1])
        assert_end_words(self, reply["refused"]["text"])
        self.assertEqual([b["name"] for b in c.call("geometry.scene")["bodies"]], ["T1"])

    def test_a_part_moved_against_a_held_tubes_end_is_refused_and_put_back(self):
        c = study(("T1", END_TO_END[0], {}), ("T3", 40, {}))
        self.assertNotIn("refused", held_inner(c))
        moved = c.raw("geometry.edit_body", name="T3", changes={"position": {"x": 0, "y": 0, "z": END_TO_END[1]},
                                                                "pos_unit": "cm"})
        self.assertEqual(moved["error"]["data"]["code"], "refused")
        assert_end_words(self, moved["error"]["data"]["text"], other="T3")
        t3 = next(b for b in c.call("geometry.scene")["bodies"] if b["name"] == "T3")
        self.assertEqual(round(t3["position"]["z"], 9), 40.0)

    def test_an_empty_tube_against_the_end_is_refused_when_it_gets_its_material(self):
        # a part with no material carries no heat, and the core finds no contact for it: the refusal comes when
        # it would carry heat, in the same words
        c = study(("T1", END_TO_END[0], {}))
        self.assertNotIn("refused", held_inner(c))
        c.call("geometry.add_body", shape="tube", name="T2", size=TUBE, unit="cm",
               position={"x": 0, "y": 0, "z": END_TO_END[1]}, pos_unit="cm")
        reply = c.call("part.material", parts=["T2"], choice=STEEL)
        assert_end_words(self, reply["refused"]["text"])
        # the material screen's own call (matter.set) the same way, and the part left empty
        reply = c.raw("matter.set", body="T2", choice=STEEL)
        self.assertEqual(reply["error"]["data"]["code"], "refused")
        assert_end_words(self, reply["error"]["data"]["text"])
        self.assertNotIn("T2", [r.name for r in c.service.session.view().filled()])


class ResistanceNeedsMaterial(unittest.TestCase):
    """A resistance asked between parts with no material is refused by name, never 'do not touch'."""

    def test_refused_by_name_and_kept_once_both_have_a_material(self):
        c = study(("T1", 5, {"material": False}), ("T2", 5, {"material": False, "outer_diameter": 6,
                                                              "inner_diameter": 4}))
        reply = c.call("contact.set", between=["T1", "T2"], resistance={"value": 1e-4, "unit": "m2K/W"})
        self.assertEqual(reply["refused"]["text"]["key"], "contact.resistance.needs_material")
        self.assertEqual(reply["refused"]["text"]["args"]["parts"], ["T1", "T2"])
        c.call("part.material", parts=["T1", "T2"], choice=STEEL)
        reply = c.call("contact.set", between=["T1", "T2"], resistance={"value": 1e-4, "unit": "m2K/W"})
        self.assertNotIn("refused", reply)
        row = next(r for r in reply["card"]["rows"] if r["id"] == "contacts")
        self.assertEqual(row["contacts"][0]["resistance"], {"value": 0.0001, "unit": "m2K/W"})


class VerdictHead(unittest.TestCase):
    """A model the core refuses is not 'does not run on this machine'."""

    def test_the_head_line_names_the_model(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add_file", path=os.path.join(support.CORE, "examples", "engines", "wall.step"))
        c.call("part.edit", part="Upper", changes={"position": {"x": 1, "y": 1, "z": 2.0}, "pos_unit": "cm"})
        c.call("part.material", parts=["Lower", "Upper"], choice=STEEL)
        e = [r for r in c.call("effect.add", kind="heating", parts=["Lower"])["card"]["rows"]
             if r.get("effect", {}).get("kind") == "heating"][0]["effect"]["id"]
        c.call("effect.set", effect=e, amounts={"power": {"value": 50, "unit": "W"}})
        c.call("goal.add", quantity="temperature")
        c.call("study.set_kind", duration={"value": 1, "unit": "h"})
        verdict = c.call("thought.card", card="model")["card"]["verdict"]
        self.assertFalse(verdict["can_run"])
        self.assertEqual(verdict["state"], "not_yet")
        self.assertEqual(verdict["text"]["key"], "model.verdict.model")
        self.assertTrue(any("Interface Lower|Upper" in (p.get("text") or "") for p in verdict["problems"]))


if __name__ == "__main__":
    unittest.main()
