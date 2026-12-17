"""The thought edits as the app calls them (the Card 1-3 engineers' list,
1 Dec): every edit takes `open`; an add opens its new row; an accepted edit
changes something or says why not; time shapes never fill in a number the
person did not give; a table reads as people paste it; every number sent is
rounded to 12 significant figures."""

import json
import os
import sys
import unittest

import support

sys.path.insert(0, os.path.join(support.SERVICE, "tools"))
import thought_stories  # noqa: E402


def row(reply, rid):
    found = [r for r in reply["card"]["rows"] if r["id"] == rid]
    return found[0] if found else None


def effect_id(reply):
    return reply["card"]["open"]["row"].split(":", 1)[1]


class EveryEditTakesOpen(unittest.TestCase):
    """Each thought edit, called with `open`, answers with a card (a
    refusal is an answer too): never -32602 for the `open` it was given."""

    EDITS = ("part.add", "part.edit", "part.remove", "part.material", "part.property", "contact.set",
             "effect.add", "effect.set", "effect.remove", "study.set_sentence", "study.set_kind",
             "goal.add", "goal.set", "goal.drop", "question.answer", "model.rigor",
             "phenomenon.add", "phenomenon.set", "phenomenon.remove",
             "solver.add", "solver.set", "solver.remove", "link.set")

    def test_each_edit_called_with_open(self):
        c = support.Client()
        called = set()

        def edit(method, **params):
            response = c.raw(method, **params)
            self.assertNotIn("error", response, f"{method}: {json.dumps(response.get('error'))[:400]}")
            called.add(method)
            return response["result"]

        c.call("study.new")
        made = edit("part.add", shape="box", name="A", open={"row": "part:A"})
        self.assertEqual(made["card"]["open"], {"row": "part:A", "section": "shape"})
        edit("part.add", shape="box", name="B", position={"x": 10, "y": 0, "z": 0}, open={"row": "part:A"})
        edit("part.edit", part="A", changes={"size": {"x": 10, "y": 10, "z": 10}}, open={"row": "part:A"})
        edit("part.material", parts=["A", "B"], choice={"source": "library", "name": "316 stainless steel"},
             open={"row": "part:A"})
        edit("part.property", part="A", name="thermal_conductivity", value=None, open={"row": "part:A"})
        edit("contact.set", between=["A", "B"], resistance=None, open={"row": "contacts"})
        added = edit("effect.add", kind="heating", parts=["A"], open={"row": "part:A"})
        e1 = effect_id(added)
        edit("effect.set", effect=e1, amounts={"power": {"value": 100, "unit": "W"}}, open={"row": f"effect:{e1}"})
        e2 = effect_id(edit("effect.add", kind="heating", parts=["B"], open=None))
        edit("effect.remove", effect=e2, open={"row": f"effect:{e2}"})
        edit("study.set_sentence", text="How hot does A get?", open={"row": "sentence"})
        edit("study.set_kind", duration={"value": 1, "unit": "h"}, open={"row": "study"})
        goal = edit("goal.add", quantity="temperature", open={"row": "study"})["card"]["open"]["row"]
        self.assertTrue(goal.startswith("goal:"), goal)
        g = goal.split(":", 1)[1]
        edit("goal.set", goal=g, limit={"sense": "not_above", "value": 200, "unit": "C"}, open={"row": goal})
        g2 = edit("goal.add", quantity="heat_flux")["card"]["open"]["row"].split(":", 1)[1]
        edit("goal.drop", goal=g2, open={"row": f"goal:{g2}"})
        edit("question.answer", row="question:none", value=1, open={"row": "study"})
        edit("model.rigor", rigor="design", open={"row": "rigor"})
        model = c.call("thought.card", card="model")["card"]
        heat = [r for r in model["rows"] if r["kind"] == "solver"][0]["id"]
        edit("phenomenon.set", row=heat, level="heat/lumped", open={"row": heat})
        edit("phenomenon.add", capability="combustion", parts=["A"], params={"fuel": "Hydrogen"},
             open={"row": heat})
        edit("phenomenon.remove", row=heat, open={"row": heat})
        solver = edit("solver.add", kind="formula", engine="openmc", usage="per_step", produces=["heat_source"],
                      needs=["temperature"], formulas={"heat_source": "100.0"}, parts=["A"], open={"row": heat})
        sid = solver["card"]["open"]["row"]
        edit("solver.set", row=sid, params={}, open={"row": sid})
        edit("link.set", iters=20, open={"row": "links"})
        edit("solver.remove", row=sid, open={"row": sid})
        edit("part.remove", part="B", open={"row": "part:B"})
        self.assertEqual(called, set(self.EDITS))


class AddsOpenTheirRow(unittest.TestCase):
    def test_an_add_opens_the_new_row_whatever_open_was_sent(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="A")
        c.call("part.add", shape="box", name="B", position={"x": 30, "y": 0, "z": 0})
        first = c.call("effect.add", kind="heating", parts=["A"], open={"row": "part:A"})
        e1 = effect_id(first)
        self.assertEqual(first["card"]["open"], {"row": f"effect:{e1}", "section": "amount"})
        self.assertIsNotNone(row(first, f"effect:{e1}")["form"])
        other = c.call("effect.add", kind="heating", open={"row": f"effect:{e1}"})
        e2 = effect_id(other)
        self.assertNotEqual(e1, e2)
        self.assertEqual(other["card"]["open"], {"row": f"effect:{e2}", "section": "where"},
                         "several parts: the new row waits for its part")
        self.assertEqual(row(other, f"effect:{e2}")["status"], "needs")


class TimeNeedsItsNumbers(unittest.TestCase):
    def setUp(self):
        self.c = support.Client()
        self.c.call("study.new")
        self.c.call("part.add", shape="box", name="A", material={"source": "library", "name": "316 stainless steel"})
        self.e = effect_id(self.c.call("effect.add", kind="heating"))
        self.c.call("effect.set", effect=self.e, amounts={"power": {"value": 100, "unit": "W"}})
        self.c.call("study.set_kind", duration={"value": 1, "unit": "h"})

    def test_a_pulse_without_its_numbers_waits_and_draws_nothing(self):
        reply = self.c.call("effect.set", effect=self.e, time={"shape": "pulse"},
                            open={"row": f"effect:{self.e}", "section": "time"})
        r = row(reply, f"effect:{self.e}")
        self.assertEqual(r["status"], "needs")
        self.assertEqual(r["refusal"]["key"], "effects.needs.time")
        self.assertEqual(r["refusal"]["args"]["missing_id"], "start,lasts")
        time = [p for p in r["pills"] if p["id"] == "time"][0]
        self.assertEqual((time["text"]["key"], time["tone"]), ("time.pulse", "warn"))
        section = [s for s in r["form"]["sections"] if s["id"] == "time"][0]
        self.assertNotIn("curve", section)
        self.assertNotIn("totals", section)
        self.assertEqual(section["info"], [], "no core sentence about shapes")

    def test_the_step_sentence_only_where_it_applies(self):
        reply = self.c.call("effect.set", effect=self.e, time={
            "shape": "pulse", "start": {"value": 60, "unit": "s"}, "lasts": {"value": 120, "unit": "s"},
            "outside": {"value": 0, "unit": "W"}}, open={"row": f"effect:{self.e}", "section": "time"})
        section = [s for s in row(reply, f"effect:{self.e}")["form"]["sections"] if s["id"] == "time"][0]
        self.assertFalse([t for t in section["info"] if t["key"] == "effects.time.engine_misses"],
                         "one temperature per part is told every edge")
        self.assertIn("curve", section)


class TablesReadAsPasted(unittest.TestCase):
    def test_separators_and_decimal_commas(self):
        from mpservice import effects as fx
        self.assertEqual(fx.parse_table("0, 0\n60; 100\n120\t50\n180 25,5\n240;1,5e2"),
                         [[0.0, 0.0], [60.0, 100.0], [120.0, 50.0], [180.0, 25.5], [240.0, 150.0]])
        self.assertEqual(fx.parse_table("# t, P\n0,0\n\n10,5"), [[0.0, 0.0], [10.0, 5.0]])

    def test_an_unreadable_row_is_named_in_words(self):
        from mpservice import effects as fx
        from mpservice.session import ServiceError
        with self.assertRaises(ServiceError) as caught:
            fx.parse_table("0, 0\n60, 100\nsixty, 3")
        self.assertEqual(caught.exception.text["key"], "time.table.row_unreadable")
        self.assertEqual(caught.exception.text["args"]["row"], 3)
        self.assertNotIn("float", caught.exception.text["text"])
        with self.assertRaises(ServiceError) as caught:
            fx.parse_table("0, 0")
        self.assertEqual(caught.exception.text["key"], "time.table.too_few")

    def test_a_pasted_table_with_its_time_unit(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="A", material={"source": "library", "name": "316 stainless steel"})
        e = effect_id(c.call("effect.add", kind="heating"))
        c.call("effect.set", effect=e, amounts={"power": {"value": 100, "unit": "W"}})
        reply = c.call("effect.set", effect=e, time={"shape": "table", "points_text": "0; 0\n1; 100\n2; 50",
                                                     "time_unit": "min"},
                       open={"row": f"effect:{e}", "section": "time"})
        self.assertNotIn("refused", reply)
        section = [s for s in row(reply, f"effect:{e}")["form"]["sections"] if s["id"] == "time"][0]
        fields = {f["id"]: f for f in section["fields"]}
        self.assertEqual(fields["time_unit"]["value"], "min")
        self.assertEqual([ch["id"] for ch in fields["time_unit"]["choices"]], ["s", "min", "h", "day"])
        self.assertEqual(fields["points"]["value"], [[0, 0], [1, 100], [2, 50]])
        bad = c.call("effect.set", effect=e, time={"shape": "table", "points_text": "0; 0\nx; y"})
        self.assertEqual(bad["refused"]["text"]["key"], "time.table.row_unreadable")


class KindsWithoutTime(unittest.TestCase):
    def test_a_held_temperature_has_no_time_section_and_says_so(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="A", material={"source": "library", "name": "316 stainless steel"})
        reply = c.call("effect.add", kind="held")
        r = row(reply, reply["card"]["open"]["row"])
        sections = {s["id"]: s for s in r["form"]["sections"]}
        self.assertNotIn("time", sections)
        self.assertIn("time.not_for_kind", [t["key"] for t in sections["amount"]["info"]])


class Assumptions(unittest.TestCase):
    def test_first_moment_one_sentence_then_no_not_heated(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="A")
        c.call("part.add", shape="box", name="B", position={"x": 30, "y": 0, "z": 0})
        first = c.call("thought.card", card="effects")["card"]["assumptions"]
        self.assertEqual([a["id"] for a in first], ["nothing"])
        e = effect_id(c.call("effect.add", kind="heating", parts=["A"]))
        c.call("effect.set", effect=e, amounts={"power": {"value": 10, "unit": "W"}})
        said = c.call("thought.card", card="effects")["card"]["assumptions"]
        self.assertNotIn("not_heated", [a["id"] for a in said])


class PartEditsDoSomething(unittest.TestCase):
    """Every documented `part.edit` change moves the part, or is refused in
    a sentence: none is dropped without a word."""

    def scene(self, c):
        return {b["name"]: b for b in c.call("geometry.scene")["bodies"]}

    def test_each_documented_change(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="Big", size={"x": 40, "y": 40, "z": 40})
        c.call("part.add", shape="tube", name="T", position={"x": 60, "y": 0, "z": 0})
        cases = [
            ("T", {"size": {"outer_diameter": 4, "inner_diameter": 0, "length": 8}}),
            ("T", {"unit": "mm"}),
            ("T", {"unit": "cm", "position": {"x": 70, "y": 0, "z": 0}}),
            ("T", {"pos_unit": "mm"}),
            ("T", {"pos_unit": "cm", "inner": {"value": 1, "unit": "cm"}}),
            ("T", {"inner": 0}),
            ("T", {"turn": {"axis": [1, 0, 0], "angle": 90}}),
            ("T", {"temperature": {"value": 80, "unit": "C"}}),
            ("T", {"shape": "sphere"}),
            ("T", {"position": {"x": 0, "y": 0, "z": 0}, "mother": "Big"}),
            ("T", {"name": "Top"}),
        ]
        name = "T"
        for part, changes in cases:
            before = self.scene(c)
            reply = c.call("part.edit", part=name if part == "T" else part, changes=changes)
            self.assertNotIn("refused", reply, (changes, reply.get("refused")))
            after = self.scene(c)
            name = changes.get("name", name)
            self.assertNotEqual(before, after, f"{changes}: nothing changed")
        repeated = c.call("part.edit", part=name, changes={"repeat": {"kind": "grid", "n": [2, 1, 1],
                                                                       "pitch": [3, 0, 0]}})
        if "refused" not in repeated:
            self.assertNotEqual(self.scene(c).keys(), {"Big", name})

    def test_an_unread_change_is_refused_by_name(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="box", name="A")
        reply = c.call("part.edit", part="A", changes={"thikness": 1})
        self.assertEqual(reply["refused"]["text"]["key"], "part.edit.unknown")
        self.assertEqual(reply["refused"]["text"]["args"]["names"], ["thikness"])
        reply = c.call("part.edit", part="A", changes={"thickness": 1})
        self.assertEqual(reply["refused"]["text"]["key"], "part.thickness.not_a_layer")

    def test_a_layer_thickness_moves_the_layers_outside_it(self):
        c = support.Client()
        c.call("study.new")
        c.call("part.add", shape="layered", name="Pelet",
               layers={"shape": "sphere", "thicknesses": [0.5, 0.2, 0.1], "unit": "cm"})
        reply = c.call("part.edit", part="Pelet_L2", changes={"thickness": {"value": 0.3, "unit": "cm"}},
                       open={"row": "part:Pelet_L2"})
        self.assertNotIn("refused", reply)
        sizes = {n: b["size"] for n, b in self.scene(c).items()}
        self.assertAlmostEqual(sizes["Pelet_L1"]["outer_diameter"], 1.0)
        self.assertAlmostEqual(sizes["Pelet_L2"]["inner_diameter"], 1.0)
        self.assertAlmostEqual(sizes["Pelet_L2"]["outer_diameter"], 1.6)
        self.assertAlmostEqual(sizes["Pelet_L3"]["inner_diameter"], 1.6)
        self.assertAlmostEqual(sizes["Pelet_L3"]["outer_diameter"], 1.8)
        thin = c.call("part.edit", part="Pelet_L1", changes={"thickness": 0.2})
        self.assertNotIn("refused", thin)
        sizes = {n: b["size"] for n, b in self.scene(c).items()}
        self.assertAlmostEqual(sizes["Pelet_L3"]["outer_diameter"], 1.2)
        layers = row(c.call("thought.card", card="system", open={"row": "part:Pelet"}), "part:Pelet")
        shown = [f["value"] for layer in layers["form"]["sections"][0]["layers"] for f in layer["fields"]
                 if f["id"] == "thickness"]
        self.assertEqual(shown, [0.2, 0.3, 0.1], "sent rounded")
        zero = c.call("part.edit", part="Pelet_L1", changes={"thickness": 0})
        self.assertEqual((zero["refused"]["row"], zero["refused"]["text"]["key"]),
                         ("part:Pelet", "part.thickness.above_zero"))


def floats(value):
    if isinstance(value, float):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from floats(v)
    elif isinstance(value, list):
        for v in value:
            yield from floats(v)


class Rounded(unittest.TestCase):
    def test_every_number_sent_has_at_most_12_significant_figures(self):
        seen = 0
        for build in (thought_stories.story_a, thought_stories.story_b, thought_stories.story_layered):
            for name, _story, _state, _request, reply in build(support.Client()):
                for f in floats(reply):
                    self.assertEqual(f, float(f"{f:.12g}"), f"{name}: {f!r}")
                    seen += 1
        self.assertGreater(seen, 100)


class Words(unittest.TestCase):
    def test_the_untitled_study_is_a_key_and_a_typed_title_is_as_typed(self):
        c = support.Client()
        c.call("study.new")
        self.assertEqual(c.call("thought.flow")["title"]["key"], "A1.default_title")
        c.call("study.set_title", title="Pil hücresi")
        self.assertEqual(c.call("thought.flow")["title"], {"key": None, "text": "Pil hücresi", "source": "you"})

    def test_vary_targets_are_keyed(self):
        c = support.Client()
        list(thought_stories.story_a(c))
        c.call("study.set_kind", type="map")
        reply = c.call("thought.card", card="question", open={"row": "study", "section": "vary"})
        vary = [s for s in row(reply, "study")["form"]["sections"] if s["id"] == "vary"][0]["fields"][0]
        by_target = {t["id"]: t["words"] for t in vary["targets"]}
        effect = [w for t, w in by_target.items() if "/" in t][0]
        self.assertEqual((effect["key"], effect["args"]["effect_key"]), ("study.vary.effect.amount", "effect.kind.heating"))
        self.assertEqual(by_target["schedule.t_end"]["key"], "study.vary.duration")
        for target, words in by_target.items():
            self.assertEqual(words.get("source"), "app", target)
            if target.startswith("domains."):
                self.assertEqual(words["key"], "study.vary.setting")
                self.assertIn("setting_id", words["args"])

    def test_each_study_kind_says_in_keyed_words(self):
        c = support.Client()
        list(thought_stories.story_a(c))
        reply = c.call("thought.card", card="question", open={"row": "study", "section": "kind"})
        kinds = [t for fam in row(reply, "study")["form"]["sections"][0]["families"] for t in fam["types"]]
        self.assertEqual(len(kinds), 16)
        for t in kinds:
            self.assertEqual(t["says"]["key"], f"study.type.{t['id']}.says")

    def test_every_material_has_its_id(self):
        c = support.Client()
        c.call("study.new")
        found = c.call("catalog.materials", query="")
        for group in ("library", "mine", "substances"):
            for entry in found[group]:
                self.assertTrue(entry.get("id"), (group, entry.get("name")))


if __name__ == "__main__":
    unittest.main()
