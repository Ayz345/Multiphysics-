"""A part from a STEP or BREP file through the core's g4cad doors.

The core's own example parts are read where they are (its examples/engines/*.step), never copied
or written; gmsh runs inside g4cad, one call at a time."""

import json
import os
import unittest

import support
from mpservice import cadpart

ENGINES = os.path.join(support.CORE, "examples", "engines")
BRACKET = os.path.join(ENGINES, "bracket.step")
WALL = os.path.join(ENGINES, "wall.step")


def scene_body(c, name):
    return next(b for b in c.call("geometry.scene")["bodies"] if b["name"] == name)


class Look(unittest.TestCase):
    def test_a_step_file_is_described_before_anything_is_added(self):
        c = support.Client()
        c.call("study.new")
        seen = c.call("geometry.part_file_look", path=BRACKET)
        self.assertFalse(seen["needs_unit"])
        self.assertEqual(len(seen["solids"]), 1)
        solid = seen["solids"][0]
        self.assertEqual(solid["name"], "bracket")
        self.assertTrue(all(s > 0 for s in solid["size_mm"]))
        self.assertGreater(solid["volume_cm3"], 0)
        self.assertGreater(solid["faces"], 0)
        self.assertTrue(seen["unit"]["declared"])               # a STEP declares its unit
        self.assertIsNone(seen["words"])                         # a STEP's own unit needs no second look
        self.assertEqual(c.call("geometry.scene")["bodies"], [])      # looking adds nothing

    def test_a_file_of_several_solids_names_each_and_the_faces_they_share(self):
        c = support.Client()
        seen = c.call("geometry.part_file_look", path=WALL)
        self.assertGreater(len(seen["solids"]), 1)
        names = [s["name"] for s in seen["solids"]]
        self.assertEqual(len(set(names)), len(names))
        for entry in seen["shared"]:
            self.assertTrue(set(entry["between"]) <= set(names))
            self.assertGreater(entry["area_mm2"], 0)

    def test_what_is_not_a_part_file_is_refused_in_words(self):
        c = support.Client()
        for path, code in ((os.path.join(ENGINES, "bracket_study.json"), "bad_file"),
                           (os.path.join(ENGINES, "no_such_part.step"), "bad_file")):
            bad = c.raw("geometry.part_file_look", path=path)
            self.assertEqual(bad["error"]["data"]["code"], code, path)
        stated = c.raw("geometry.part_file_look", path=BRACKET, unit="mm")
        self.assertEqual(stated["error"]["data"]["code"], "bad_unit")          # a STEP says its own


class Add(unittest.TestCase):
    def test_the_part_is_written_as_the_core_writes_an_import(self):
        c = support.Client()
        c.call("study.new")
        made = c.call("geometry.add_part_file", path=BRACKET, position={"x": 1, "y": 2, "z": 3}, pos_unit="cm")
        self.assertEqual(made["names"], ["bracket"])
        volume = next(v for v in c.call("study.get")["study"]["model"]["geometry"]["volumes"]
                      if v["name"] == "bracket")
        self.assertEqual((volume["shape"], volume["unit"], volume["pos_unit"]), ("cad", "m", "cm"))
        self.assertEqual(volume["pos"], {"x": 1.0, "y": 2.0, "z": 3.0})
        params = volume["params"]
        # the lumped heat path reads volume_m3 / area_m2 from this record, so it is describe's, whole
        for key in ("digest", "box_m", "volume_m3", "area_m2", "faces"):
            self.assertIn(key, params)
        self.assertEqual(params["volume_m3"] * 1e6,
                         c.call("geometry.part_file_look", path=BRACKET)["solids"][0]["volume_cm3"])
        body = scene_body(c, "bracket")
        self.assertEqual(body["shape"], "cad")
        self.assertFalse(body["filled"])
        self.assertAlmostEqual(body["centre_m"][2], 0.03)

    def test_a_name_already_taken_is_refused(self):
        c = support.Client()
        c.call("study.new")
        c.call("geometry.add_part_file", path=BRACKET)
        again = c.raw("geometry.add_part_file", path=BRACKET)
        self.assertEqual(again["error"]["data"]["code"], "bad_name")
        other = c.call("geometry.add_part_file", path=BRACKET, name="Bracket 2")
        self.assertEqual(other["names"], ["Bracket_2"])

    def test_several_solids_come_in_together_with_their_shared_faces_stated(self):
        c = support.Client()
        c.call("study.new")
        seen = c.call("geometry.part_file_look", path=WALL)
        made = c.call("geometry.add_part_file", path=WALL)
        self.assertEqual(made["names"], [s["name"] for s in seen["solids"]])
        stated = c.call("study.get")["study"]["model"]["geometry"].get("interfaces") or []
        self.assertEqual(len(stated), len(seen["shared"]))
        for entry in stated:
            self.assertTrue(entry["conformal"])


class Review(unittest.TestCase):
    """Antigravity's S0 review (S0_INCELEME.md, 2 Dec): what it found that the code bore out."""

    def test_each_solid_of_a_file_is_drawn_from_its_own_triangles(self):
        c = support.Client()
        c.call("study.new")
        names = c.call("geometry.add_part_file", path=WALL)["names"]
        bodies = {b["name"]: b for b in c.call("geometry.scene")["bodies"]}
        keys = [bodies[n]["part"]["surface_key"] for n in names]
        self.assertEqual(len(set(keys)), len(keys))                 # B1: one digest, one key per solid
        first, second = (c.call("geometry.part_surface", name=n) for n in names[:2])
        self.assertNotEqual(first["points"], second["points"])

    def test_a_shared_face_the_shapes_find_is_not_said(self):
        # OpenCASCADE finds wall's shared face, and heat.lumped carries heat across it; the
        # old "only in the 3-D mesh" finding was false there
        c = support.Client()
        c.call("study.new")
        c.call("part.add_file", path=WALL)
        stated = lambda card: [f for f in card.get("findings") or [] if f["id"].startswith("stated:")]  # noqa: E731
        self.assertEqual(stated(c.call("thought.card", card="system")["card"]), [], "before any material")
        c.call("part.material", parts=["Lower", "Upper"], choice={"source": "library", "name": "316 stainless steel"})
        card = c.call("thought.card", card="system")["card"]
        self.assertEqual(stated(card), [], "with their materials")
        contacts = next(r for r in card["rows"] if r["id"] == "contacts")["contacts"]
        self.assertEqual([(x["between"], round(x["area_m2"], 12)) for x in contacts], [(["Lower", "Upper"], 0.0004)])

    def test_a_shared_face_the_parts_were_moved_off_is_said(self):
        # the file's stated face, the parts placed apart - the core refuses it, and the card says why
        c = support.Client()
        c.call("study.new")
        c.call("part.add_file", path=WALL)
        moved = c.call("part.edit", part="Upper", changes={"position": {"x": 1, "y": 1, "z": 2.0}, "pos_unit": "cm"})
        self.assertNotIn("refused", moved)
        card = c.call("thought.card", card="system")["card"]
        said = [f for f in card.get("findings") or [] if f["id"].startswith("stated:")]
        self.assertEqual(len(said), 1)
        self.assertEqual(said[0]["text"]["key"], "contact.stated.apart")
        self.assertEqual({said[0]["text"]["args"]["a"], said[0]["text"]["args"]["b"]}, {"Lower", "Upper"})

    def test_a_removed_or_renamed_solid_takes_its_shared_faces_along(self):
        c = support.Client()
        c.call("study.new")
        names = c.call("geometry.add_part_file", path=WALL)["names"]
        geometry = lambda: c.call("study.get")["study"]["model"]["geometry"]    # noqa: E731
        stated = geometry().get("interfaces") or []
        self.assertTrue(stated)
        old = names[0]
        c.call("geometry.edit_body", name=old, changes={"name": "Inner"})
        for entry in geometry().get("interfaces") or []:            # B3: a rename follows into the interface
            self.assertNotIn(old, entry["between"])
            self.assertEqual(entry["name"], "|".join(entry["between"]))
        c.call("geometry.remove_body", name="Inner")
        for entry in geometry().get("interfaces") or []:            # B3: a removal takes it away
            self.assertNotIn("Inner", entry["between"])

    def test_a_file_part_is_placed_by_its_position_not_by_leaning(self):
        c = support.Client()
        c.call("study.new")
        c.call("geometry.add_body", shape="box", name="Box", size={"x": 10, "y": 10, "z": 10})
        c.call("geometry.add_part_file", path=BRACKET)
        got = c.raw("part.edit", part="bracket", place={"against": "Box", "face": "x+"})
        self.assertIn("part.place.file_part", json.dumps(got))       # B4: said, not a TypeError
        self.assertNotIn("internal error", json.dumps(got))
        opened = c.call("thought.card", card="system", open={"row": "part:bracket"})
        row = next(r for r in opened["card"]["rows"] if r["id"] == "part:bracket")
        ids = [f["id"] for s in row["form"]["sections"] for f in s.get("fields") or []]
        self.assertNotIn("place", ids)
        self.assertNotIn("inner", ids)

    def test_the_world_grows_to_hold_a_file_part(self):
        c = support.Client()
        c.call("study.new")
        c.call("geometry.add_part_file", path=BRACKET, position={"x": 300, "y": 0, "z": 0}, pos_unit="cm")
        world = c.call("study.get")["study"]["model"]["geometry"]["world"]
        scale = {"m": 1.0, "cm": 0.01, "mm": 0.001}[world.get("unit", "m")]
        self.assertGreater(float(world["half_x"]) * scale, 3.0)       # B4: the cad part counts


def box(x, y, z, at=(0, 0, 0), unit="cm"):
    return {"shape": "box", "size": {"x": x, "y": y, "z": z}, "unit": unit,
            "position": {"x": at[0], "y": at[1], "z": at[2]}, "pos_unit": unit}


def heat_sink():
    """10 x 6 x 0.8 cm base, five 0.2 x 6 x 4 cm fins on top at equal spacing (22.5 mm), the mockup's."""
    fins = [box(0.2, 6, 4, at=(0.1 + 2.45 * i, 3, 2.8)) for i in range(5)]
    return box(10, 6, 0.8, at=(5, 3, 0.4)), fins


class Combined(unittest.TestCase):
    """A part made of others, built by OpenCASCADE through the core's recipe."""

    def test_a_heat_sink_is_one_solid_of_the_right_volume(self):
        c = support.Client()
        c.call("study.new")
        base, fins = heat_sink()
        made = c.request("geometry.add_combined", {"name": "Sink", "op": "fuse", "of": base, "with": fins})
        self.assertEqual(made["name"], "Sink")
        body = scene_body(c, "Sink")
        self.assertEqual(body["shape"], "cad")
        self.assertTrue(body["part"]["made"])
        self.assertAlmostEqual(body["part"]["volume_m3"] * 1e6, 72.0, places=3)     # 48 + 5 x 4.8 cm3
        size_mm = [v * 1e3 for v in body["part"]["size_m"]]
        for got, want in zip(size_mm, (100.0, 60.0, 48.0)):
            self.assertAlmostEqual(got, want, delta=0.01)
        self.assertGreater(len(c.call("geometry.part_surface", name="Sink")["triangles"]), 20)

    def test_a_plate_with_a_hole(self):
        c = support.Client()
        c.call("study.new")
        hole = {"shape": "tube", "size": {"outer_diameter": 2, "inner_diameter": 0, "length": 2}, "unit": "cm",
                "position": {"x": 0, "y": 0, "z": 0}}
        c.request("geometry.add_combined", {"name": "Plate", "op": "cut", "of": box(10, 10, 1), "with": [hole]})
        vol = scene_body(c, "Plate")["part"]["volume_m3"] * 1e6
        self.assertAlmostEqual(vol, 100 - 3.141592653589793 * 1.0, delta=0.05)      # pi r^2 h, r 1 cm, h 1 cm

    def test_the_core_refuses_what_is_not_one_solid(self):
        c = support.Client()
        c.call("study.new")
        through = box(1, 20, 20)                     # a slab right through the plate: two pieces are left
        cut = c.raw("geometry.add_combined", op="cut", of=box(10, 10, 1), **{"with": [through]})
        self.assertEqual(cut["error"]["data"]["code"], "cad_refused")
        apart = c.raw("geometry.add_combined", op="fuse", of=box(1, 1, 1), **{"with": [box(1, 1, 1, at=(5, 0, 0))]})
        self.assertEqual(apart["error"]["data"]["code"], "cad_refused")
        self.assertEqual(c.call("geometry.scene")["bodies"], [])                      # nothing was added

    def test_a_recipe_is_checked_before_the_core_sees_it(self):
        c = support.Client()
        c.call("study.new")
        for params, code in (({"op": "melt", "of": box(1, 1, 1), "with": [box(1, 1, 1)]}, "bad_op"),
                             ({"op": "fuse", "of": box(1, 1, 1), "with": []}, "bad_recipe"),
                             ({"op": "fuse", "of": {"shape": "cone"}, "with": [box(1, 1, 1)]}, "bad_shape"),
                             ({"op": "fuse", "of": box(-1, 1, 1), "with": [box(1, 1, 1)]}, "bad_size")):
            got = c.raw("geometry.add_combined", **params)
            self.assertEqual(got["error"]["data"]["code"], code, params)

    def test_the_card_shows_the_recipe(self):
        c = support.Client()
        c.call("study.new")
        base, fins = heat_sink()
        c.request("part.add_combined", {"name": "Sink", "op": "fuse", "of": base, "with": fins})
        opened = c.call("thought.card", card="system", open={"row": "part:Sink"})
        row = next(r for r in opened["card"]["rows"] if r["id"] == "part:Sink")
        self.assertEqual(row["line"]["key"], "part.line.cad.made")
        fields = {f["id"]: f for s in row["form"]["sections"] for f in s.get("fields") or []}
        recipe = fields["part_recipe"]
        self.assertEqual(recipe["kind"], "part_recipe")
        self.assertEqual(recipe["value"]["op"], "fuse")
        self.assertEqual(len(recipe["value"]["operands"]), 6)
        first = recipe["value"]["operands"][0]
        self.assertEqual((first["role"], first["shape"], first["unit"]), ("of", "box", "cm"))
        self.assertEqual(first["size"], {"x": 10.0, "y": 6.0, "z": 0.8})
        self.assertEqual(recipe["display"]["key"], "part.recipe.fuse")
        self.assertNotIn("part_file", fields)
        self.assertEqual(fields["shape"]["choices"][0]["label"]["key"], "part.shape.made")   # not "from a file"


SINK_TEXT = ("10 × 6 cm, 8 mm kalın alüminyum taban; üstünde 5 kanat, her biri 2 mm kalın, 6 cm uzun, 4 cm yüksek, "
             "aralarında eşit boşluk.")


def sink_call(**over):
    fin = {"shape": "box", "size": {"x": 0.2, "y": 6, "z": 4}, "unit": "cm",
           "on": {"piece": "of", "face": "z+"}, "spread": {"count": 5, "along": "x"}}
    inp = {"op": "fuse", "name": "Sink", "of": {"shape": "box", "size": {"x": 10, "y": 6, "z": 0.8}, "unit": "cm"},
           "with": [fin], "source": "stated",
           "quotes": {"of.size": "10 × 6 cm, 8 mm kalın", "with.0.size.x": "2 mm kalın", "with.0.size.y": "6 cm uzun",
                      "with.0.size.z": "4 cm yüksek", "with.0.spread.count": "5 kanat"}}
    inp.update(over)
    return inp


class Assistant(unittest.TestCase):
    """The assistant's part.add_combined, through assistant.apply (the locks)."""

    def apply(self, c, inp, text=SINK_TEXT):
        return c.call("assistant.apply", tool="part.add_combined", input=inp, text=text)

    def test_the_heat_sink_from_the_sentence(self):
        c = support.Client()
        c.call("study.new")
        out = self.apply(c, sink_call())
        self.assertTrue(out["ok"], out.get("refused"))
        marks = out["marks"]
        self.assertEqual(marks["part:Sink/of.size"], "stated")
        self.assertEqual(marks["part:Sink/with.0.size"], "stated")
        for i in range(5):                                    # the spread's places: worked out, not the model's
            self.assertEqual(marks[f"part:Sink/with.{i}.position"], "rule")
        self.assertEqual(marks["part:Sink/shape"], "default")  # the part's own shape is OpenCASCADE's, no proposal
        self.assertAlmostEqual(scene_body(c, "Sink")["part"]["volume_m3"] * 1e6, 72.0, places=3)
        opened = c.call("thought.card", card="system", open={"row": "part:Sink"})
        row = next(r for r in opened["card"]["rows"] if r["id"] == "part:Sink")
        recipe = next(f for s in row["form"]["sections"] for f in s.get("fields") or [] if f["id"] == "part_recipe")
        self.assertEqual(recipe["value"]["operands"][1]["sources"], {"size": "stated", "position": "rule"})
        gaps = [p["position"]["x"] for p in recipe["value"]["operands"][1:]]
        self.assertAlmostEqual(gaps[1] - gaps[0] - 0.2, 2.25, places=9)     # 22.5 mm between fins, computed

    def test_a_count_the_person_did_not_say_is_refused(self):
        c = support.Client()
        c.call("study.new")
        inp = sink_call()
        inp["with"][0]["spread"]["count"] = 6
        out = self.apply(c, inp)
        self.assertFalse(out["ok"])
        self.assertEqual(out["refused"]["code"], "lock.stated.differs")
        self.assertEqual(c.call("geometry.scene")["bodies"], [])

    def test_a_size_is_never_proposed(self):
        c = support.Client()
        c.call("study.new")
        out = self.apply(c, sink_call(sources={"with.0.size": "proposed"}))
        self.assertEqual(out["refused"]["code"], "lock.proposed.not_allowed")

    def test_fins_that_do_not_fit_are_said(self):
        c = support.Client()
        c.call("study.new")
        inp = sink_call()
        inp["with"][0]["size"]["x"] = 3
        inp["quotes"]["with.0.size.x"] = "3 cm kalın"
        out = self.apply(c, inp, SINK_TEXT + " Kanatlar 3 cm kalın.")
        self.assertFalse(out["ok"])
        self.assertEqual(out["refused"]["text_key"], "cad.rule.no_room")

    def test_a_hole_right_through_the_middle(self):
        c = support.Client()
        c.call("study.new")
        text = "10 × 10 cm, 1 cm kalın çelik plaka, ortasından 2 cm çaplı delik boydan boya."
        hole = {"shape": "tube", "size": {"outer_diameter": 2, "inner_diameter": 0}, "unit": "cm",
                "centred_on": "of", "through": True}
        inp = {"op": "cut", "name": "Plate", "of": {"shape": "box", "size": {"x": 10, "y": 10, "z": 1}, "unit": "cm"},
               "with": [hole], "source": "stated",
               "quotes": {"of.size": "10 × 10 cm, 1 cm kalın", "with.0.size.outer_diameter": "2 cm çaplı"}}
        out = self.apply(c, inp, text)
        self.assertTrue(out["ok"], out.get("refused"))
        self.assertEqual(out["marks"]["part:Plate/with.0.size"], "rule")       # its length is worked out
        self.assertAlmostEqual(scene_body(c, "Plate")["part"]["volume_m3"] * 1e6, 100 - 3.141592653589793, delta=0.05)

    def test_the_tool_is_offered_with_its_rules(self):
        c = support.Client()
        tools = {t["name"]: t for t in c.call("assistant.tools")["tools"]}
        schema = tools["part.add_combined"]["input_schema"]
        self.assertEqual(schema["required"], ["op", "of", "with"])
        piece = schema["properties"]["of"]["properties"]
        for rule in ("on", "spread", "centred_on", "through"):
            self.assertIn(rule, piece)


class Surface(unittest.TestCase):
    def test_triangles_for_the_view_only(self):
        c = support.Client()
        c.call("study.new")
        c.call("geometry.add_part_file", path=BRACKET)
        got = c.call("geometry.part_surface", name="bracket")
        self.assertGreater(len(got["triangles"]), 10)
        self.assertEqual(len(got["face"]), len(got["triangles"]))
        n = len(got["points"])
        self.assertTrue(all(0 <= i < n for t in got["triangles"] for i in t))
        self.assertTrue(got["outward"])
        self.assertNotIn("volume_m3", got)          # numbers shown come from the record
        # the triangles lie in the part's own box, as the record measured it
        box = c.call("geometry.part_file_look", path=BRACKET)["solids"][0]["box_m"]
        for p in got["points"][::25]:
            for k in range(3):
                self.assertGreaterEqual(p[k], box[k] - 1e-6)
                self.assertLessEqual(p[k], box[k + 3] + 1e-6)
        again = c.call("geometry.part_surface", name="bracket")       # the cache answers the same
        self.assertEqual(again["triangles"], got["triangles"])

    def test_a_primitive_has_no_file_surface(self):
        c = support.Client()
        c.call("study.new")
        c.call("geometry.add_body", shape="box", name="Box", size={"x": 1, "y": 1, "z": 1})
        self.assertEqual(c.raw("geometry.part_surface", name="Box")["error"]["data"]["code"], "not_a_part")

    def test_one_lock_guards_every_g4cad_call(self):
        self.assertFalse(cadpart._GMSH.locked())

    @unittest.skipUnless(os.name == "nt", "the process PATH CreateProcess searches is Windows'")
    def test_a_g4cad_call_leaves_the_process_path_as_it_was(self):
        # gmsh cut this process's PATH on its first STEP read (1312 -> 316 characters, 2 Dec): every later
        # start by name failed (the CalculiX test's git, in the full suite)
        import subprocess
        before = cadpart._process_path()
        c = support.Client()
        c.call("study.new")
        c.call("geometry.add_part_file", path=WALL)
        c.call("geometry.part_surface", name=c.call("geometry.scene")["bodies"][0]["name"])
        self.assertEqual(cadpart._process_path(), before)
        self.assertEqual(subprocess.run(["git", "--version"], capture_output=True, timeout=60).returncode, 0)


if __name__ == "__main__":
    unittest.main()
