"""The screen agents' gaps: a recipe read without writing, its basis, the
interview's state kept in the file, my materials' density and phase, saving
into a new folder, the examples and copy-on-open, where the materials
catalog is, the core's geometry sentences at the edit, layers inside a
mother, repeated parts, and contacts."""

import json
import os
import unittest

import support
from mpservice import core, session as session_module

KEY = session_module.INTERVIEW_KEY


def _box(client, name="Body 1", size=10, **kw):
    return client.call("geometry.add_body", shape="box", name=name,
                       size={"x": size, "y": size, "z": size}, **kw)


class Recipe(unittest.TestCase):
    def setUp(self):
        self.client = support.Client()
        _box(self.client)

    def test_preview_writes_nothing(self):
        before = json.dumps(self.client.call("study.get")["study"], sort_keys=True)
        mix = {"source": "custom", "components": [["Uranium", 88], ["Molybdenum", 12]], "basis": "mass",
               "name": "U-Mo", "keep_in_catalog": True}
        seen = self.client.call("matter.preview", body="Body 1", choice=mix)
        self.assertTrue(seen["ok"])
        self.assertEqual(json.dumps(self.client.call("study.get")["study"], sort_keys=True), before)
        self.assertFalse(os.path.exists(os.environ["GEANT4APP_CATALOG"]), "no catalog written")
        flow = self.client.call("flow.get")
        self.assertFalse(support.cards(flow)["A3.matter:Body 1"]["answered"])
        same = self.client.call("matter.set", body="Body 1", choice=mix, dry_run=True)
        self.assertEqual(same["reading"], seen["reading"])
        bad = self.client.call("matter.preview", body="Body 1",
                               choice={"source": "custom", "components": [["Uranium", 80]]})
        self.assertFalse(bad["ok"])
        self.assertIn("not 100%", bad["refusal"]["text"])

    def test_reading_on_both_bases(self):
        seen = self.client.call("matter.preview", body="Body 1", choice={
            "source": "custom", "components": [["Uranium", 88], ["Molybdenum", 12]], "basis": "mass"})
        parts = {p["name"]: p for p in seen["reading"]["composition"]}
        self.assertAlmostEqual(parts["Uranium"]["mass_percent"], 88.0)
        self.assertAlmostEqual(parts["Molybdenum"]["mass_percent"], 12.0)
        self.assertAlmostEqual(parts["Uranium"]["mole_percent"], 74.72, places=1)
        self.assertEqual(seen["reading"]["composition_labels"]["mass_percent"]["key"], "matter.basis.mass")
        self.assertEqual(seen["reading"]["describe_basis"], "mole_percent")
        self.assertGreater(seen["reading"]["density"]["g_cm3"], 15)
        self.assertFalse(seen["reading"]["density"]["stated"])
        self.assertEqual(seen["reading"]["describe_text"]["source"], "core")


class InterviewState(unittest.TestCase):
    def test_the_core_keeps_the_key_byte_for_byte(self):
        import g4compile
        import g4study
        folder = support.fresh_dir("interview_key")
        path = os.path.join(support.CORE, "studies", "17_pressure_vessel.json")
        first, again = os.path.join(folder, "a.json"), os.path.join(folder, "b.json")
        plain = os.path.join(folder, "plain.json")
        with core.core_call():
            study = g4study.Study.load(path)
            study.save(plain, study.spec())
            study = g4study.Study.load(path)
            study.unknown[KEY] = {"version": 1, "emptied": ["Coolant"], "pending_ask": "Why?"}
            study.save(first, study.spec())
            reread = g4study.Study.load(first)
            reread.save(again, reread.spec())
            with open(first, "rb") as a, open(again, "rb") as b:
                self.assertEqual(a.read(), b.read(), "load -> save keeps the key, byte for byte")
            self.assertEqual(reread.unknown[KEY]["emptied"], ["Coolant"])
            # and the old flow does not see it: the same study, the same compile
            with_key = support.load_json(first)
            self.assertEqual({k: v for k, v in with_key.items() if k != KEY}, support.load_json(plain))
            one = g4study.Study.load(plain)
            two = g4study.Study.load(first)
            p1 = g4compile.compile_study(one, one.spec(), one.spec().config)
            p2 = g4compile.compile_study(two, two.spec(), two.spec().config)
            self.assertEqual((p1.problems, p1.unavailable, p1.notes), (p2.problems, p2.unavailable, p2.notes))
            one.resolve(__import__("g4catalog").SystemView(one.spec()))
            two.resolve(__import__("g4catalog").SystemView(two.spec()))
            self.assertEqual([o.to_dict() for o in one.open], [o.to_dict() for o in two.open])
            self.assertEqual([d.to_dict() for d in one.domains], [d.to_dict() for d in two.domains])

    def test_empty_and_the_early_sentence_survive_reopening(self):
        client = support.Client()
        client.call("flow.answer", card="A1.sentence", value="Does the shell keep the core warm?")
        _box(client, "Core", 4)
        _box(client, "Gap", 6)
        client.call("flow.answer", card="A3.matter:Core", value={"source": "library", "name": "Copper"})
        client.call("flow.answer", card="A3.matter:Gap", value={"source": "empty"})
        path = os.path.join(support.fresh_dir("interview_reopen"), "s.json")
        client.call("study.save", path=path)
        data = support.load_json(path)
        self.assertEqual({k: data[KEY][k] for k in ("version", "emptied", "pending_ask", "draft")},
                         {"version": 1, "emptied": ["Gap"],
                          "pending_ask": "Does the shell keep the core warm?", "draft": True})
        self.assertIn("A3.matter:Gap", data[KEY]["confirmed"])
        other = support.Client()
        flow = other.call("study.open", path=path)["flow"]
        cards = support.cards(flow)
        self.assertTrue(cards["A3.matter:Gap"]["answered"])
        self.assertEqual(cards["A3.matter:Gap"]["value"], {"source": "empty"})
        self.assertEqual(cards["A1.sentence"]["value"], "Does the shell keep the core warm?")
        # once a goal carries the sentence and the gap is filled, both go
        # (a draft keeps its draft mark and what was answered)
        other.call("flow.answer", card="B2.quantity:new", value="temperature")
        other.call("flow.answer", card="A3.matter:Gap", value={"source": "library", "name": "Air"})
        other.call("study.save", path=path)
        kept = support.load_json(path)[KEY]
        self.assertNotIn("emptied", kept)
        self.assertNotIn("pending_ask", kept)
        self.assertTrue(kept["draft"])
        self.assertEqual(support.load_json(path)["goals"][0]["ask"], "Does the shell keep the core warm?")

    def test_shipped_files_never_gain_it(self):
        client = support.Client()
        folder = support.fresh_dir("interview_shipped")
        studies, examples = support.shipped()
        for path in studies + examples:
            with self.subTest(study=os.path.basename(path)):
                client.call("study.open", path=path)
                client.call("flow.get")
                out = os.path.join(folder, os.path.basename(path))
                client.call("study.save", path=out)
                self.assertNotIn(KEY, support.load_json(out))


class MaterialsAndFiles(unittest.TestCase):
    def test_my_materials_carry_density_and_phase(self):
        client = support.Client()
        _box(client)
        client.call("flow.answer", card="A3.matter:Body 1", value={
            "source": "custom", "components": [["Water", 50], ["Iron", 50]], "name": "Sludge", "density": 3.0})
        found = client.call("catalog.materials", query="sludge")
        mine = found["mine"][0]
        self.assertEqual(mine["density_g_cm3"], 3.0)
        self.assertIn(mine["phase"], ("solid", "liquid", "gas"))
        substances = client.call("catalog.materials")["substances_library"]
        water = next(s for s in substances if s["name"] == "Water")
        self.assertEqual(water["formula"], "H2O")
        self.assertIn("phase", water)
        self.assertIn("density_g_cm3", water)

    def test_save_into_a_new_folder(self):
        client = support.Client()
        base = support.fresh_dir("save_new")
        path = os.path.join(base, "a", "b", "study.json")
        saved = client.call("study.save", path=path)
        self.assertTrue(saved["folder_made"])
        self.assertTrue(os.path.isfile(path))
        self.assertTrue(saved["file"]["writable"])
        blocker = os.path.join(base, "file")
        with open(blocker, "w") as handle:
            handle.write("x")
        refused = client.raw("study.save", path=os.path.join(blocker, "s.json"))
        self.assertEqual(refused["error"]["data"]["text"]["key"], "error.not_a_folder")
        inside = client.raw("study.save", path=os.path.join(support.CORE, "new_folder_never", "s.json"))
        self.assertEqual(inside["error"]["data"]["text"]["key"], "error.inside_core")
        self.assertFalse(os.path.exists(os.path.join(support.CORE, "new_folder_never")))

    def test_examples_and_copy_on_open(self):
        client = support.Client()
        listed = client.call("catalog.examples")["examples"]
        self.assertEqual(len(listed), 56)     # the core's 29 studies and its engine examples
        first = next(e for e in listed if e["file"] == "01_msr.json")
        self.assertEqual(first["description"]["text"], "Molten salt reactor on load-follow")
        self.assertGreater(first["bodies"], 0)
        self.assertEqual(first["study_type"], "transient")
        opened = client.call("study.open", path=first["path"])
        self.assertEqual(opened["file"], {**opened["file"], "has_path": True, "writable": False})
        self.assertEqual(opened["file"]["not_writable_because"]["key"], "file.inside_core")
        copy = client.call("study.open_copy", path=first["path"])
        self.assertIsNone(copy["path"])
        self.assertEqual((copy["file"]["has_path"], copy["file"]["opened_as_copy"]), (False, True))
        self.assertEqual(copy["file"]["copy_of"], os.path.normpath(first["path"]))
        self.assertTrue(copy["flow"]["file"]["opened_as_copy"])
        self.assertTrue(support.cards(copy["flow"])["C4.contract"])
        again = client.call("study.open", path=first["path"], copy=True)
        self.assertIsNone(client.call("study.get")["file"]["path"])
        self.assertTrue(again["file"]["opened_as_copy"])

    def test_where_the_materials_catalog_is(self):
        settings = support.Client().call("service.settings")
        catalog = settings["materials_catalog"]
        self.assertEqual(os.path.normcase(catalog["path"]),
                         os.path.normcase(os.path.abspath(os.environ["GEANT4APP_CATALOG"])))
        self.assertEqual(catalog["chosen_by"], "GEANT4APP_CATALOG")
        self.assertTrue(catalog["shared_with_old_app"])


class Geometry(unittest.TestCase):
    def test_the_cores_nesting_sentences_at_the_edit(self):
        client = support.Client()
        _box(client, "Can", 10)
        client.call("flow.answer", card="A3.matter:Can", value={"source": "library", "name": "Copper"})
        _box(client, "A", 2, mother="Can", position={"x": -0.5})
        reply = _box(client, "B", 2, mother="Can", position={"x": 0.5})
        for name in ("A", "B"):
            client.call("flow.answer", card=f"A3.matter:{name}", value={"source": "library", "name": "Copper"})
        said = client.call("geometry.scene")["said"]
        overlap = [s for s in said if s["kind"] == "refused_at_compile" and "overlap" in s["text"]["text"]]
        self.assertTrue(overlap, said)
        self.assertEqual(overlap[0]["bodies"], ["A", "B", "Can"])
        self.assertTrue(any("overlap" in s["text"]["text"] for s in reply["said_here"]))
        flow = client.call("flow.answer", card="B2.quantity:new", value="temperature")["flow"]
        a2 = support.cards(flow)["A2.parts"]
        self.assertIn(overlap[0]["text"]["text"], [s["text"]["text"] for s in a2["said"]])
        client.call("model.resolve")
        contract = client.call("model.contract")
        carried = [s["text"]["text"] for s in contract["geometry_said"]]
        self.assertIn(overlap[0]["text"]["text"], carried, "the same sentence, in the contract")
        # the compile states it only once its earlier steps pass: here an
        # earlier refusal stops it first, and that is said too
        entry = next(s for s in contract["geometry_said"] if s["text"]["text"] == overlap[0]["text"]["text"])
        problems = [p["text"] for p in contract["can_run"]["problems"]]
        self.assertEqual(entry["in_this_compile"], overlap[0]["text"]["text"] in problems)

    def test_a_part_bigger_than_its_mother_is_said(self):
        client = support.Client()
        _box(client, "Small", 10)
        reply = _box(client, "Big", 30, mother="Small")
        sticks = [s for s in reply["said_here"] if s.get("sticks_out")]
        self.assertTrue(sticks)
        self.assertEqual(sticks[0]["kind"], "note", "refused only where Geant4 is an engine")

    def test_layers_inside_a_mother(self):
        client = support.Client()
        _box(client, "Box", 40)
        client.call("geometry.add_layered", name="Pin", shape="tube", thicknesses=[1, 1], length=10,
                    mother="Box")
        volumes = {v["name"]: v for v in client.call("study.get")["study"]["model"]["geometry"]["volumes"]}
        self.assertEqual((volumes["Pin_L1"]["mother"], volumes["Pin_L2"]["mother"]), ("Box", "Box"))
        bad = client.raw("geometry.add_layered", name="X", shape="sphere", thicknesses=[1], mother="Nope")
        self.assertEqual(bad["error"]["data"]["code"], "bad_mother")

    def test_repeated_parts_and_their_copies(self):
        client = support.Client()
        client.call("geometry.add_body", shape="tube", name="Rod", size={"outer_diameter": 1, "length": 4})
        client.call("geometry.set_repeat", name="Rod",
                    rule={"kind": "ring", "count": 3, "radius": 5, "axis": "z", "face_outward": True})
        client.call("geometry.set_rotation", name="Rod", axis=[1, 0, 0], angle=10)
        scene = client.call("geometry.scene")
        copies = [b for b in scene["bodies"] if b["repeat_of"] == "Rod"]
        self.assertEqual([c["repeat_index"] for c in copies], [1, 2, 3])
        self.assertTrue(all(c["edit_name"] == "Rod" for c in copies))
        self.assertEqual(copies[1]["own_rotation"], {"axis": [1, 0, 0], "angle": 10})
        self.assertIsNotNone(copies[1]["instance_turn"])
        part = scene["repeated_parts"][0]
        self.assertEqual((part["name"], part["editable"]), ("Rod", True))
        self.assertEqual(part["rotation"], {"axis": [1, 0, 0], "angle": 10})
        self.assertEqual(part["repeat"]["count"], 3)
        self.assertEqual(part["instances"], ["Rod#1", "Rod#2", "Rod#3"])
        client.call("geometry.edit_body", name="Rod", changes={"size": {"length": 6}})

    def test_contacts(self):
        client = support.Client()
        _box(client, "Left", 2, position={"x": -1})
        _box(client, "Right", 2, position={"x": 1})
        for name in ("Left", "Right"):
            client.call("flow.answer", card=f"A3.matter:{name}", value={"source": "library", "name": "Copper"})
        found = client.call("geometry.contacts")
        self.assertEqual(found["found"][0]["between"], ["Left", "Right"])
        self.assertAlmostEqual(found["found"][0]["area_m2"], 0.02 * 0.02)
        self.assertEqual(found["by_body"]["Left"]["found"], [0])
        # a counted sentence, by its form's key (item 3 of batch 5)
        self.assertEqual(found["words"]["text"], "1 contact found")
        self.assertEqual((found["words"]["key"], found["words"]["plural"]),
                         ("A2.contacts.one", {"of": "A2.contacts", "count": 1}))


if __name__ == "__main__":
    unittest.main()
