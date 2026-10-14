"""
Stage 7b, M5a: the person's own materials catalog, and a study's one table of
the materials its bodies name (Gate's rulings on M5's plan and his four
conditions on M5a's build line).

    python tests/test_materials_catalog.py

No test writes the home folder: GEANT4APP_CATALOG names a file in this file's
own temporary folder for every test, and the catalog's default place is only
asked for, never written.
"""
import copy
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4compile  # noqa: E402
import g4materials  # noqa: E402
import g4molecule  # noqa: E402
import g4props  # noqa: E402
import g4regions  # noqa: E402
import g4runfile  # noqa: E402
import g4study  # noqa: E402

SLAB = os.path.join(ROOT, "examples", "engines", "slab_too_hot_study.json")
CANTERA = os.path.join(ROOT, "examples", "engines", "cantera_study.json")
CELLS = os.path.join(ROOT, "studies", "06_battery_runaway.json")
MADE = "2026-10-14T00:00:00+03:00"
TEMPS = []


def temp():
    if not TEMPS:
        TEMPS.append(tempfile.mkdtemp(prefix="materials_catalog_test_"))
    return TEMPS[0]


def read(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def named(path, bodies, name, molecules_from_model=False):
    """The study at `path` with `bodies` naming `name`, the first body's
    mixture its table entry; written beside this file's other temporaries."""
    data = read(path)
    model = data["model"]
    mixture = model["regions"][bodies[0]]["mixture"]
    molecules = {}
    if molecules_from_model:
        molecules = model.pop("molecules")
    model["materials"] = {name: g4materials.entry_of(name, mixture, molecules, made=MADE)}
    for body in bodies:
        model["regions"][body]["mixture"] = {"material": name}
    target = os.path.join(temp(), f"{len(os.listdir(temp()))}_{os.path.basename(path)}")
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)
    return target, data


class Catalog(unittest.TestCase):
    """Every test reads and writes its own catalog file, never the home
    folder's."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="catalog_", dir=temp())
        self.path = os.path.join(self.folder, "catalog.json")
        p = patch.dict(os.environ, {g4materials.CATALOG_VARIABLE: self.path})
        p.start()
        self.addCleanup(p.stop)

    def slab_entry(self, name="Slab steel"):
        mixture = read(SLAB)["model"]["regions"]["Slab"]["mixture"]
        return g4materials.entry_of(name, mixture, {}, made=MADE)


class TheDigestRule(Catalog):

    def test_a_shipped_examples_digest_recomputed_from_the_rule_by_hand(self):
        # The rule, written out here and not called from the module: canonical
        # JSON of name + mixture + molecules, sorted keys, "," and ":", no
        # ASCII escaping, UTF-8; colour, made and changed outside it.
        mixture = read(SLAB)["model"]["regions"]["Slab"]["mixture"]
        text = json.dumps({"name": "Slab steel", "mixture": mixture, "molecules": {}},
                          sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        by_hand = hashlib.sha256(text.encode("utf-8")).hexdigest()
        entry = g4materials.entry_of("Slab steel", mixture, {}, made=MADE)
        self.assertEqual(entry["digest"], by_hand)
        repainted = g4materials.entry_of("Slab steel", mixture, {}, colour="#c08040",
                                         made="2030-01-01T00:00:00+00:00")
        self.assertEqual(repainted["digest"], by_hand)       # outside the digest
        self.assertNotEqual(g4materials.entry_of("Slab steel 2", mixture, {}, made=MADE)
                            ["digest"], by_hand)               # the name is inside
        for words in ("keys sorted", 'separators "," and ":"', "ensure_ascii off", "UTF-8",
                      "`colour`, `made` and `changed` are outside it"):
            self.assertIn(words, g4materials.__doc__)


class ReadAndWrite(Catalog):

    def test_no_file_is_an_empty_catalog_and_the_place_is_said(self):
        catalog = g4materials.read_catalog()
        self.assertEqual((catalog.found, catalog.entries), (False, {}))
        self.assertEqual(catalog.path, os.path.abspath(self.path))
        self.assertIn(f"the materials catalog {g4materials.CATALOG_VARIABLE} names",
                      g4materials.catalog_said(self.path))
        with patch.dict(os.environ, {g4materials.CATALOG_VARIABLE: ""}):
            default = g4materials.catalog_path()
            self.assertEqual(default, os.path.join(os.path.expanduser("~"),
                                                   "Geant4app materials", "catalog.json"))
            self.assertIn("your materials catalog", g4materials.catalog_said(default))
        self.assertFalse(os.path.exists(self.path))

    def test_kept_read_back_and_written_whole_through_a_file_beside_it(self):
        entry = self.slab_entry()
        real = os.replace
        replaced = []
        with patch.object(g4materials.os, "replace",
                          side_effect=lambda a, b: (replaced.append((a, b)), real(a, b))):
            g4materials.keep(entry, {})
        self.assertEqual(replaced, [(os.path.abspath(self.path) + ".part",
                                     os.path.abspath(self.path))])
        self.assertEqual(os.listdir(self.folder), ["catalog.json"])
        back = g4materials.read_catalog()
        self.assertTrue(back.found)
        self.assertEqual(back.entries, {"Slab steel": entry})
        self.assertEqual(read(self.path)["schema"], "geant4app.materials")
        self.assertEqual(read(self.path)["version"], 1)

    def test_a_catalog_or_entry_of_another_shape_is_refused_by_name(self):
        entry = self.slab_entry()
        good = {"schema": "geant4app.materials", "version": 1,
                "entries": {"Slab steel": entry}}
        cases = [
            (dict(good, schema="other"), "says it is 'other'"),
            (dict(good, version=2), "version 2, and this reader knows version 1"),
            (dict(good, version="1"), "version '1'"),
            (dict(good, extra=1), "holds extra, which a geant4app.materials version 1"),
            (dict(good, entries=[entry]), "entries are not entries by name"),
            (dict(good, entries={"Slab steel": dict(entry, extra=1)}),
             "entry 'Slab steel' holds"),
            (dict(good, entries={"Other": entry}), "is named 'Slab steel' inside"),
            (dict(good, entries={"Slab steel": dict(entry, digest="0" * 64)}),
             "digest is not its definition's"),
            (dict(good, entries={"Slab steel": dict(entry, mixture=[1])}),
             "mixture is not a mixture"),
            (dict(good, entries={"Slab steel": dict(entry, colour=3)}), "colour is not"),
            ([], "it is no JSON object"),
        ]
        for data, words in cases:
            with self.subTest(words=words):
                with open(self.path, "w", encoding="utf-8") as handle:
                    json.dump(data, handle)
                with self.assertRaises(g4materials.CatalogError) as caught:
                    g4materials.read_catalog()
                self.assertIn(words, str(caught.exception))
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("{not json")
        with self.assertRaises(g4materials.CatalogError) as caught:
            g4materials.read_catalog()
        self.assertIn("cannot be read as a materials catalog", str(caught.exception))


class TwoWriters(Catalog):

    def test_an_entry_changed_since_it_was_read_is_said_with_both_digests(self):
        g4materials.keep(self.slab_entry(), {})
        mine = g4materials.read_catalog().digests()
        theirs = g4materials.read_catalog().digests()
        changed = copy.deepcopy(self.slab_entry())
        changed["mixture"]["density"] = 7900.0
        changed = g4materials.entry_of("Slab steel", changed["mixture"], {}, made=MADE)
        g4materials.keep(changed, theirs)                    # the other writer first
        before = open(self.path, "rb").read()
        mixture = copy.deepcopy(self.slab_entry()["mixture"])
        mixture["density"] = 8100.0
        late = g4materials.entry_of("Slab steel", mixture, {}, made=MADE)
        with self.assertRaises(g4materials.CatalogConflict) as caught:
            g4materials.keep(late, mine)
        said = str(caught.exception)
        self.assertIn("'Slab steel' changed in the catalog since it was read", said)
        self.assertIn(f"digest {mine['Slab steel'][:12]}... when read", said)
        self.assertIn(f"{changed['digest'][:12]}... on disk now", said)
        self.assertEqual((caught.exception.read, caught.exception.on_disk),
                         (mine["Slab steel"], changed["digest"]))
        self.assertEqual(open(self.path, "rb").read(), before)   # not overwritten
        # one that was absent when read, and is there now: said too
        with self.assertRaises(g4materials.CatalogConflict) as caught:
            g4materials.keep(late, {})
        self.assertIn("digest absent when read", str(caught.exception))
        with self.assertRaises(g4materials.CatalogConflict):
            g4materials.remove("Slab steel", mine)
        with self.assertRaises(g4materials.CatalogConflict):
            g4materials.rename("Slab steel", "Steel", mine)
        self.assertEqual(open(self.path, "rb").read(), before)


class RemoveAndRename(Catalog):

    def test_a_study_naming_a_removed_or_renamed_material_keeps_its_copy(self):
        g4materials.keep(self.slab_entry(), {})
        path, _data = named(SLAB, ["Slab"], "Slab steel")
        self.assertEqual(g4study.Study.load(path).said, [])          # the same
        g4materials.rename("Slab steel", "Steel", g4materials.read_catalog().digests())
        back = g4materials.read_catalog()
        self.assertEqual(sorted(back.entries), ["Steel"])
        self.assertEqual(back.entries["Steel"]["made"], MADE)
        self.assertNotEqual(back.entries["Steel"]["digest"], self.slab_entry()["digest"])
        study = g4study.Study.load(path)
        self.assertEqual(study.said, [
            "Slab steel is not in your materials catalog on this computer: the study "
            "runs on its own copy (Keep it in my catalog adds it; nothing is added "
            "unasked)"])
        g4materials.remove("Steel", g4materials.read_catalog().digests())
        self.assertEqual(g4materials.read_catalog().entries, {})
        plan = g4compile.compile_study(study, study.spec())
        self.assertEqual(plan.problems, [])
        self.assertEqual(study.spec().regions["Slab"].material_name, "Slab steel")
        with self.assertRaises(g4materials.CatalogError) as caught:
            g4materials.remove("Steel", {})
        self.assertIn("'Steel' is not in", str(caught.exception))


class SaidOnLoad(Catalog):

    def test_no_catalog_said_once_and_a_study_naming_none_reads_none(self):
        path, _data = named(CELLS, ["CellA", "CellB"], "Cell")
        self.assertEqual(g4study.Study.load(path).said, [
            f"there is no materials catalog at {os.path.abspath(self.path)}: this study "
            f"runs on its own copies of Cell"])
        with patch.object(g4materials, "read_catalog",
                          side_effect=AssertionError("read for a study naming none")):
            self.assertEqual(g4study.Study.load(SLAB).said, [])

    def test_an_entry_the_catalog_holds_otherwise_is_said_both_ways_never_applied(self):
        mixture = copy.deepcopy(read(SLAB)["model"]["regions"]["Slab"]["mixture"])
        mixture["density"] = 1234.0
        g4materials.keep(g4materials.entry_of("Slab steel", mixture, {}, made=MADE), {})
        path, data = named(SLAB, ["Slab"], "Slab steel")
        study = g4study.Study.load(path)
        (said,) = study.said
        copy_density = data["model"]["materials"]["Slab steel"]["mixture"]["density"]
        self.assertIn("Slab steel in your materials catalog is not this study's copy", said)
        self.assertIn(f"mixture.density: {copy_density!r} in the study, 1234.0 in your "
                      f"catalog", said)
        self.assertIn("nothing from the catalog is applied", said)
        spec = study.spec()
        self.assertEqual(spec.regions["Slab"].mixture.density, copy_density)
        self.assertEqual(study.model["materials"]["Slab steel"]["mixture"]["density"],
                         copy_density)

    def test_differences_are_read_both_ways(self):
        a = self.slab_entry()
        b = copy.deepcopy(a)
        b["mixture"]["density"] = 1.0
        b["molecules"] = {"X": {"formula": "X"}}
        found = g4materials.differences(a, b)
        places = [place for place, _a, _b in found]
        self.assertIn("mixture.density", places)
        self.assertIn("molecules.X", places)
        x = next(f for f in found if f[0] == "molecules.X")
        self.assertEqual(x[1], "absent")
        self.assertEqual(g4materials.differences(a, copy.deepcopy(a)), [])


class OneTableOneCopy(Catalog):

    def test_bodies_naming_one_material_share_its_one_entry(self):
        path, data = named(CELLS, ["CellA", "CellB", "CellC"], "Cell")
        spec = g4study.Study.load(path).spec()
        for body in ("CellA", "CellB", "CellC"):
            self.assertEqual(spec.regions[body].material_name, "Cell")
        first = spec.regions["CellA"].mixture.to_dict(True)
        self.assertEqual(spec.regions["CellB"].mixture.to_dict(True), first)
        written = spec.to_dict()
        self.assertEqual(sorted(written["materials"]), ["Cell"])
        for body in ("CellA", "CellB", "CellC"):
            self.assertEqual(written["regions"][body]["mixture"], {"material": "Cell"})

    def test_the_named_study_runs_on_the_same_numbers_and_saves_the_same_bytes(self):
        plain = g4study.Study.load(SLAB)
        path, _data = named(SLAB, ["Slab"], "Slab steel")
        study = g4study.Study.load(path)
        a = g4compile.compile_study(plain, plain.spec()).run()
        b = g4compile.compile_study(study, study.spec()).run()
        self.assertEqual(list(a.data), list(b.data))
        for name in a.data:
            self.assertEqual(a.data[name], b.data[name], name)
        one, two = os.path.join(temp(), "named_one.json"), os.path.join(temp(), "named_two.json")
        study.save(one, study.spec())
        again = g4study.Study.load(one)
        again.save(two, again.spec())
        with open(one, "rb") as x, open(two, "rb") as y:
            self.assertEqual(x.read(), y.read())
        self.assertNotIn("materials", plain.spec().to_dict())       # written only when used

    def test_an_entry_carries_the_molecules_it_uses(self):
        path, data = named(CANTERA, ["Gas"], "Hydrogen gas", molecules_from_model=True)
        self.assertNotIn("molecules", data["model"])
        spec = g4study.Study.load(path).spec()
        self.assertEqual(spec.material_refusals, [])
        kept = data["model"]["materials"]["Hydrogen gas"]["molecules"]
        ((molecule, _x),) = spec.regions["Gas"].mixture.components
        self.assertEqual(molecule.name, "H2")
        self.assertNotIn("H2", g4molecule.MOLECULES)       # not the app's own: the entry's
        self.assertEqual(molecule.density, kept["H2"]["density"])
        self.assertEqual(molecule.phase, kept["H2"]["phase"])

    def test_a_named_materials_matter_edited_beside_its_name_is_refused_on_save(self):
        path, _data = named(SLAB, ["Slab"], "Slab steel")
        spec = g4study.Study.load(path).spec()
        spec.regions["Slab"].mixture.density = 1.0
        with self.assertRaises(g4regions.SystemError) as caught:
            spec.to_dict()
        self.assertIn("Slab's matter was changed here, and it is the material 'Slab steel'",
                      str(caught.exception))

    def test_a_table_or_a_name_not_read_is_refused_at_compile_by_name(self):
        def build(change):
            path, data = named(SLAB, ["Slab"], "Slab steel")
            change(data["model"])
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle)
            study = g4study.Study.load(path)
            return g4compile.compile_study(study, study.spec())
        cases = [
            (lambda m: m["regions"]["Slab"]["mixture"].update(density=1.0),
             "Slab names the material 'Slab steel' and holds a mixture of its own beside "
             "it (density): a body takes its matter from one place"),
            (lambda m: m["regions"]["Slab"]["mixture"].update(material="Copper"),
             "Slab names the material 'Copper', which the study's materials table does "
             "not hold"),
            (lambda m: m["materials"]["Slab steel"].pop("colour"),
             "the study's material 'Slab steel' holds changed, digest, made, mixture, "
             "molecules, name"),
            (lambda m: m["materials"]["Slab steel"]["mixture"].update(density=1.0),
             "the study's material 'Slab steel''s digest is not its definition's"),
            (lambda m: m.update(materials=["Slab steel"]),
             "the study's materials table is of kind list"),
        ]
        for change, words in cases:
            with self.subTest(words=words):
                plan = build(change)
                self.assertFalse(plan.ready())
                self.assertTrue(plan.problems[0].startswith(words), plan.problems[0])


class Tiers(unittest.TestCase):

    def test_each_tier_in_its_group_with_its_word_beside(self):
        expected = {"measured": "MEASURED", "derived": "MEASURED", "mixed": "ESTIMATE",
                    "estimated": "ESTIMATE", "class": "ESTIMATE", "stated": "YOURS",
                    "n/a": "NOT KNOWN"}
        self.assertEqual(sorted(expected), sorted(g4props.TIERS))
        for word, group in expected.items():
            with self.subTest(word=word):
                self.assertEqual(g4materials.tier_group(word), (group, word))
        self.assertEqual(g4materials.tier_group(None), ("NOT KNOWN", "none"))
        with self.assertRaises(g4materials.CatalogError):
            g4materials.tier_group("guessed")


def tearDownModule():
    for folder in TEMPS:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    print("A MATERIAL IS DEFINED ONCE, AND A STUDY RUNS ON ITS OWN COPY")
    unittest.main(verbosity=1)
