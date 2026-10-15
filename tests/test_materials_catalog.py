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
import multiprocessing
import os
import shutil
import sys
import tempfile
import time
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


def on_disk(path):
    """The file's bytes as they are now."""
    with open(path, "rb") as handle:
        return handle.read()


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
        # a temporary file of this writer's own beside it (M5a's review 1, AD1),
        # and the lock file the writers share, left empty
        [(part, target)] = replaced
        self.assertEqual(target, os.path.abspath(self.path))
        self.assertEqual(os.path.dirname(part), os.path.dirname(target))
        self.assertTrue(os.path.basename(part).startswith("catalog.json."), part)
        self.assertTrue(part.endswith(".part"), part)
        self.assertEqual(sorted(os.listdir(self.folder)), ["catalog.json", "catalog.json.lock"])
        self.assertEqual(os.path.getsize(self.path + ".lock"), 0)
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
        before = on_disk(self.path)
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
        self.assertEqual(on_disk(self.path), before)   # not overwritten
        # one that was absent when read, and is there now: said too
        with self.assertRaises(g4materials.CatalogConflict) as caught:
            g4materials.keep(late, {})
        self.assertIn("digest absent when read", str(caught.exception))
        with self.assertRaises(g4materials.CatalogConflict):
            g4materials.remove("Slab steel", mine)
        with self.assertRaises(g4materials.CatalogConflict):
            g4materials.rename("Slab steel", "Steel", mine)
        self.assertEqual(on_disk(self.path), before)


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


def _one_writer(name, path, at, out):
    """One writer in its own process: reads, waits for the moment `at`, then
    keeps an entry of its own name with what it read (Reviewer's repro 25)."""
    entry = g4materials.entry_of(name, {"components": [["Fe", 1.0]], "density": 7.9}, {},
                                 made=MADE)
    read_then = g4materials.read_catalog(path).digests()
    time.sleep(max(0.0, at - time.time() - 0.01))
    while time.time() < at:
        pass
    try:
        g4materials.keep(entry, read_then, path)
        out.put((name, "kept"))
    except g4materials.CatalogError as error:
        out.put((name, f"said: {error}"))
    except Exception as error:      # noqa: BLE001 - what escapes is the finding
        out.put((name, f"bare {type(error).__name__}: {error}"))


def _many_writer(name, path, at, count, out):
    """One writer keeping `count` entries of its own, one after another,
    from the moment `at` (the load case)."""
    time.sleep(max(0.0, at - time.time()))
    try:
        for index in range(count):
            entry = g4materials.entry_of(f"{name}{index}", {"components": [["Fe", 1.0]]}, {},
                                         made=MADE)
            g4materials.keep(entry, g4materials.read_catalog(path).digests(), path)
        out.put((name, f"kept {count}"))
    except Exception as error:      # noqa: BLE001 - said or bare, both are reported
        out.put((name, f"{type(error).__name__}: {error}"))


def _hold_forever(path, ready):
    """A writer that takes the catalog's lock and never lets go - until killed."""
    with g4materials._held(os.path.abspath(path)):
        ready.set()
        time.sleep(600)


class TwoWritersAtOnce(Catalog):
    """M5a's review 1, AD1: two writers at the same moment. One holds the
    catalog's lock across its re-read, check and replace, the other waits for
    it, and each writes a temporary file of its own - so both entries are
    kept, and what cannot go ahead is said by name, nothing written."""

    def entries_on_disk(self, path):
        return set(g4materials.read_catalog(path).entries)

    def test_two_processes_keeping_at_once_are_both_kept(self):
        found = []
        for trial in range(12):
            path = os.path.join(self.folder, f"race_{trial}", "catalog.json")
            g4materials.keep(g4materials.entry_of("Seed", {"components": []}, {}, made=MADE),
                             {}, path)
            queue = multiprocessing.Queue()
            at = time.time() + 1.5
            writers = [multiprocessing.Process(target=_one_writer, args=(n, path, at, queue))
                       for n in ("A", "B")]
            for writer in writers:
                writer.start()
            said = dict(queue.get(timeout=60) for _ in writers)
            for writer in writers:
                writer.join(60)
            if said != {"A": "kept", "B": "kept"}:
                found.append(f"trial {trial}: {said}")
            elif self.entries_on_disk(path) != {"Seed", "A", "B"}:
                found.append(f"trial {trial}: on disk {sorted(self.entries_on_disk(path))}")
            left = sorted(os.listdir(os.path.dirname(path)))
            if left != ["catalog.json", "catalog.json.lock"]:
                found.append(f"trial {trial}: the folder holds {left}")
        self.assertEqual(found, [])

    def test_two_processes_keeping_many_leave_every_entry_readable(self):
        # the load case: two writers, 40 keeps each, at the same moment
        path = os.path.join(self.folder, "load", "catalog.json")
        g4materials.keep(g4materials.entry_of("Seed", {"components": []}, {}, made=MADE),
                         {}, path)
        queue = multiprocessing.Queue()
        at = time.time() + 1.5
        writers = [multiprocessing.Process(target=_many_writer, args=(n, path, at, 40, queue))
                   for n in ("A", "B")]
        for writer in writers:
            writer.start()
        said = dict(queue.get(timeout=300) for _ in writers)
        for writer in writers:
            writer.join(60)
        self.assertEqual(said, {"A": "kept 40", "B": "kept 40"})
        expected = {"Seed"} | {f"{n}{i}" for n in "AB" for i in range(40)}
        self.assertEqual(self.entries_on_disk(path), expected)
        self.assertEqual(sorted(os.listdir(os.path.dirname(path))),
                         ["catalog.json", "catalog.json.lock"])

    def test_a_writer_holding_the_lock_is_said_by_who_and_since_when(self):
        g4materials.keep(self.slab_entry(), {})
        before = on_disk(self.path)
        lock = os.path.abspath(self.path) + ".lock"
        with open(lock, "r+b") as other, patch.object(g4materials, "LOCK_WAIT", 0.2):
            other.write(b"process 4242 since 2026-10-14T06:00:00+03:00\n")
            other.flush()
            g4materials._lock(other)
            try:
                with self.assertRaises(g4materials.CatalogError) as caught:
                    g4materials.keep(self.slab_entry("Other"), {})
            finally:
                g4materials._unlock(other)
        self.assertEqual(str(caught.exception),
                         f"the materials catalog is being written by process 4242 since "
                         f"2026-10-14T06:00:00+03:00, which has held its lock {lock} for "
                         f"0.2 s or more: nothing was written here - try again")
        self.assertEqual(on_disk(self.path), before)
        g4materials.keep(self.slab_entry("Other"), {})             # let go: it goes ahead
        self.assertEqual(self.entries_on_disk(self.path), {"Slab steel", "Other"})
        self.assertEqual(os.path.getsize(lock), 0)                  # its holder's line, gone

    def test_a_holder_that_dies_lets_go_of_the_lock(self):
        # the lock is the operating system's: a writer killed while holding it
        # leaves no lock behind, so there is no stale lock to delete
        g4materials.keep(self.slab_entry(), {})
        ready = multiprocessing.Event()
        holder = multiprocessing.Process(target=_hold_forever, args=(self.path, ready))
        holder.start()
        self.assertTrue(ready.wait(60))
        with patch.object(g4materials, "LOCK_WAIT", 0.2):
            with self.assertRaises(g4materials.CatalogError) as caught:
                g4materials.keep(self.slab_entry("Other"), {})
        self.assertIn(f"process {holder.pid} since", str(caught.exception))
        holder.kill()
        holder.join(60)
        g4materials.keep(self.slab_entry("Other"), {})
        self.assertEqual(self.entries_on_disk(self.path), {"Slab steel", "Other"})

    def test_a_replace_a_reader_holds_off_is_said_and_leaves_no_file(self):
        g4materials.keep(self.slab_entry(), {})
        before = on_disk(self.path)
        held = PermissionError(13, "The process cannot access the file")
        with patch.object(g4materials.os, "replace", side_effect=held), \
                patch.object(g4materials, "REPLACE_WAIT", 0.1):
            with self.assertRaises(g4materials.CatalogError) as caught:
                g4materials.keep(self.slab_entry("Other"), {})
        self.assertIn("is held open by another program, so it could not be replaced: "
                      "nothing was written", str(caught.exception))
        self.assertEqual(on_disk(self.path), before)
        self.assertEqual(sorted(os.listdir(self.folder)), ["catalog.json", "catalog.json.lock"])

    def test_a_read_meeting_a_replace_waits_for_it(self):
        g4materials.keep(self.slab_entry(), {})
        real, refusals = g4materials._text, [PermissionError(13, "in use")] * 2
        def meeting(path):
            if refusals:
                raise refusals.pop()
            return real(path)
        with patch.object(g4materials, "_text", side_effect=meeting):
            self.assertEqual(set(g4materials.read_catalog().entries), {"Slab steel"})
        self.assertEqual(refusals, [])


class ARenameKeepRefuses(Catalog):
    """M5a's review 1, AD2: `rename` refuses a new name `keep` would refuse,
    and the catalog is left as it was, readable."""

    def test_a_name_that_is_not_a_name_is_refused_and_nothing_written(self):
        g4materials.keep(self.slab_entry(), {})
        g4materials.keep(self.slab_entry("Other"), {})
        before = on_disk(self.path)
        for new, words in (("", "'' is not a name"), ("   ", "'   ' is not a name"),
                           (5, "5 is not a name"), (None, "None is not a name"),
                           ("\ud800", "holds text that is not UTF-8")):
            with self.subTest(new=new):
                with self.assertRaises(g4materials.CatalogError) as caught:
                    g4materials.rename("Slab steel", new, g4materials.read_catalog().digests())
                self.assertIn(words, str(caught.exception))
                self.assertEqual(on_disk(self.path), before)
                self.assertEqual(sorted(g4materials.read_catalog().entries),
                                 ["Other", "Slab steel"])


class ACatalogOfAnotherShapeIsSaid(Catalog):
    """M5a's review 1, AD3: a catalog that is JSON but holds a lone surrogate
    or nests deeper than the reader recurses is refused by name, and a study
    naming a material opens on its own copy with the catalog said unread;
    the same in the study's own table is refused by name at compile."""

    def files(self):
        good = self.slab_entry()
        surrogate = json.dumps({"schema": g4materials.SCHEMA, "version": 1,
                                "entries": {"X": dict(good, name="X")}}).replace(
            '"X"', '"\\ud800"')
        deep = json.dumps({"schema": g4materials.SCHEMA, "version": 1,
                           "entries": {"Slab steel": dict(good, mixture="@@")}}).replace(
            '"@@"', '{"components":[],"x":' + "[" * 100000 + "]" * 100000 + "}")
        return {"holds text that is not UTF-8": surrogate,
                "nests deeper than a catalog is read": deep}

    def write(self, text):
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def test_read_catalog_refuses_by_name(self):
        for words, text in self.files().items():
            with self.subTest(words=words):
                self.write(text)
                with self.assertRaises(g4materials.CatalogError) as caught:
                    g4materials.read_catalog()
                self.assertIn(words, str(caught.exception))

    def test_a_study_naming_a_material_opens_on_its_own_copy(self):
        path, _data = named(SLAB, ["Slab"], "Slab steel")
        for words, text in self.files().items():
            with self.subTest(words=words):
                self.write(text)
                said = g4study.Study.load(path).said
                self.assertEqual(len(said), 1, said)
                self.assertTrue(said[0].startswith("the materials catalog cannot be read"),
                                said)
                self.assertIn(words, said[0])
                self.assertTrue(said[0].endswith("this study runs on its own copies of "
                                                 "Slab steel"), said)

    def test_the_same_in_the_studys_own_table_is_refused_by_name(self):
        path, data = named(SLAB, ["Slab"], "Slab steel")
        data["model"]["materials"]["Slab steel"]["mixture"]["label"] = "\ud800"
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        spec = g4study.Study.load(path).spec()
        self.assertEqual(spec.material_refusals, [
            "the study's material 'Slab steel': the material 'Slab steel' holds text that "
            "is not UTF-8 (a lone surrogate), so it has no digest",
            "Slab names the material 'Slab steel', which the study's materials table does "
            "not hold"])
        with self.assertRaises(g4materials.CatalogError):
            g4materials.entry_of("\ud800", {"components": []})


class ABodyGivenAMixtureHoldsItsOwn(Catalog):
    """M5a's review 1, AD4 (Gate's ruling): `Region.set_matter` is the one
    door that gives a body a mixture of its own - the body panel's fill and
    Empty and the drafter's edit of contents come through it - and a save
    writes what it set, never a refused name over a fill. A mixture put
    beside a name by any other path is still refused (Gate's condition 3),
    its advice naming the door; bodies naming one material share its entry."""

    def saved(self, study, spec, body="Slab"):
        out = os.path.join(self.folder, f"saved_{len(os.listdir(self.folder))}.json")
        study.save(out, spec)
        return out, read(out)["model"]["regions"][body]["mixture"]

    def water(self):
        return g4molecule.material("Light water").mixture()

    def refused_copper(self):
        path, data = named(SLAB, ["Slab"], "Slab steel")
        data["model"]["regions"]["Slab"]["mixture"] = {"material": "Copper"}
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        study = g4study.Study.load(path)
        return study, study.spec()

    def test_refused_then_filled_saves_the_fill(self):
        study, spec = self.refused_copper()
        self.assertIsNone(spec.regions["Slab"].mixture)
        _out, written = self.saved(study, spec)
        self.assertEqual(written, {"material": "Copper"})            # untouched: as stated
        spec.regions["Slab"].set_matter(self.water())                 # the body panel's fill
        out, written = self.saved(study, spec)
        self.assertEqual(written, self.water().to_dict())
        back = g4study.Study.load(out).spec()
        self.assertEqual(back.material_refusals, [])
        self.assertIsNone(back.regions["Slab"].material_name)
        self.assertEqual(back.regions["Slab"].mixture.to_dict(), self.water().to_dict())

    def test_refused_then_given_matter_by_another_path_is_refused_never_dropped(self):
        study, spec = self.refused_copper()
        spec.regions["Slab"].mixture = self.water()
        with self.assertRaises(g4regions.SystemError) as caught:
            self.saved(study, spec)
        self.assertEqual(str(caught.exception),
                         "Slab was given matter here beside the material 'Copper' its file "
                         "names, which was refused on reading: give Slab a mixture of its "
                         "own (Region.set_matter: the body panel's fill or Empty)")

    def test_named_then_filled_saves_the_mixture_and_no_name(self):
        path, _data = named(SLAB, ["Slab"], "Slab steel")
        study = g4study.Study.load(path)
        spec = study.spec()
        spec.regions["Slab"].set_matter(self.water())
        out, written = self.saved(study, spec)
        self.assertEqual(written, self.water().to_dict())
        back = g4study.Study.load(out).spec()
        self.assertIsNone(back.regions["Slab"].material_name)
        self.assertEqual(back.material_refusals, [])

    def test_named_then_emptied_saves_no_matter_and_no_name(self):
        path, _data = named(SLAB, ["Slab"], "Slab steel")
        study = g4study.Study.load(path)
        spec = study.spec()
        spec.regions["Slab"].set_matter(None)                         # Empty
        out, written = self.saved(study, spec)
        self.assertIsNone(written)
        back = g4study.Study.load(out).spec()
        self.assertIsNone(back.regions["Slab"].material_name)
        self.assertIsNone(back.regions["Slab"].mixture)

    def test_a_bare_assignment_beside_a_name_is_still_refused_naming_the_door(self):
        path, _data = named(SLAB, ["Slab"], "Slab steel")
        for given, label in ((self.water(), "a mixture"), (None, "none")):
            with self.subTest(label):
                spec = g4study.Study.load(path).spec()
                spec.regions["Slab"].mixture = given
                with self.assertRaises(g4regions.SystemError) as caught:
                    spec.to_dict()
                self.assertEqual(str(caught.exception),
                                 "Slab's matter was changed here, and it is the material "
                                 "'Slab steel' of the study's table: change that material, "
                                 "which every body naming it shares, or give Slab a mixture "
                                 "of its own (Region.set_matter: the body panel's fill or "
                                 "Empty)")

    def test_bodies_naming_one_material_still_share_its_entry(self):
        path, _data = named(CELLS, ["CellA", "CellB", "CellC"], "Cell")
        study = g4study.Study.load(path)
        spec = study.spec()
        spec.regions["CellA"].set_matter(self.water())
        out, written = self.saved(study, spec, "CellA")
        self.assertEqual(written, self.water().to_dict())
        model = read(out)["model"]
        for body in ("CellB", "CellC"):
            self.assertEqual(model["regions"][body]["mixture"], {"material": "Cell"})
        self.assertEqual(list(model["materials"]), ["Cell"])
        back = g4study.Study.load(out).spec()
        self.assertEqual([back.regions[b].material_name for b in ("CellA", "CellB", "CellC")],
                         [None, "Cell", "Cell"])

    def test_the_doors_go_through_set_matter(self):
        import g4modeldraft
        import g4spatialpage
        for module, words in ((g4spatialpage, "region.set_matter(mixture)"),
                              (g4spatialpage, "region.set_matter(None)"),
                              (g4modeldraft, "region.set_matter(g4molecule.Mixture(parts, "
                                             "density, basis))"),
                              (g4modeldraft, "region.set_matter(None)")):
            with self.subTest(words):
                with open(module.__file__, encoding="utf-8") as handle:
                    self.assertIn(words, handle.read())
        for module in (g4spatialpage, g4modeldraft):
            with open(module.__file__, encoding="utf-8") as handle:
                self.assertNotIn("region.mixture = ", handle.read())


class TheDoorsNameAndPutAMaterial(Catalog):
    """Gate's ruling 8 (M5a's review 1): the window names a body's material
    and puts a material in the study's table through two doors of
    SystemSpec, never through the fields - `name_material`, by the one
    resolver loading uses, and `put_material`, checked first, every body
    naming it resolved again; an entry put here is written only while some
    body names it. With plantings (e) and (f) of the identity guard."""

    saved = ABodyGivenAMixtureHoldsItsOwn.saved
    water = ABodyGivenAMixtureHoldsItsOwn.water
    refused_copper = ABodyGivenAMixtureHoldsItsOwn.refused_copper

    def water_entry(self, name):
        return g4materials.entry_of(name, self.water().to_dict(), {}, made=MADE)

    def test_e_a_shallow_copy_edited_in_place_is_still_refused(self):
        path, _data = named(SLAB, ["Slab"], "Slab steel")
        spec = g4study.Study.load(path).spec()
        live = copy.copy(spec.regions["Slab"])                         # as a run's live region
        spec.regions["Slab"] = live
        live.mixture.density = 1.0
        with self.assertRaises(g4regions.SystemError) as caught:
            spec.to_dict()
        self.assertIn("Slab's matter was changed here", str(caught.exception))

    def test_f_unchanged_matter_after_an_undo_copy_writes_the_name(self):
        path, _data = named(SLAB, ["Slab"], "Slab steel")
        study = g4study.Study.load(path)
        spec = study.spec()
        spec.regions = copy.deepcopy(spec.regions)                     # as the undo restores it
        _out, written = self.saved(study, spec)
        self.assertEqual(written, {"material": "Slab steel"})

    def test_name_material_on_a_held_name(self):
        path, _data = named(SLAB, ["Slab"], "Slab steel")
        study = g4study.Study.load(path)
        spec = study.spec()
        as_loaded = spec.regions["Slab"].mixture.to_dict()
        spec.regions["Slab"].set_matter(self.water())
        spec.name_material("Slab", "Slab steel")
        self.assertEqual(spec.regions["Slab"].material_name, "Slab steel")
        self.assertEqual(spec.regions["Slab"].mixture.to_dict(), as_loaded)
        _out, written = self.saved(study, spec)
        self.assertEqual(written, {"material": "Slab steel"})

    def test_name_material_on_a_name_the_table_lacks_is_refused_body_unchanged(self):
        path, _data = named(SLAB, ["Slab"], "Slab steel")
        spec = g4study.Study.load(path).spec()
        region = spec.regions["Slab"]
        before = (region.mixture, region.material_name, region._material_as_read)
        with self.assertRaises(g4materials.CatalogError) as caught:
            spec.name_material(region, "Copper")
        self.assertEqual(str(caught.exception), "Slab names the material 'Copper', which "
                                                "the study's materials table does not hold")
        self.assertEqual((region.mixture, region.material_name, region._material_as_read),
                         before)

    def test_name_material_on_a_body_whose_name_was_refused(self):
        study, spec = self.refused_copper()
        self.assertEqual(len(spec.material_refusals), 1, spec.material_refusals)
        spec.name_material("Slab", "Slab steel")
        region = spec.regions["Slab"]
        self.assertEqual(spec.material_refusals, [])
        self.assertIsNone(region._mixture_refused)
        self.assertEqual(region.material_name, "Slab steel")
        self.assertEqual(g4compile.compile_study(study, spec).problems, [])
        _out, written = self.saved(study, spec)
        self.assertEqual(written, {"material": "Slab steel"})

    def test_put_material_resolves_every_body_naming_it_again(self):
        path, _data = named(CELLS, ["CellA", "CellB"], "Cell")
        study = g4study.Study.load(path)
        spec = study.spec()
        spec.regions["CellA"].mixture.density = 1.0                    # edited in place
        new = self.water_entry("Cell")
        spec.put_material("Cell", new)
        for body in ("CellA", "CellB"):
            self.assertEqual(spec.regions[body].material_name, "Cell")
            self.assertEqual(spec.regions[body].mixture.to_dict(), self.water().to_dict())
        out, _written = self.saved(study, spec, "CellA")
        model = read(out)["model"]
        self.assertEqual(model["materials"], {"Cell": new})
        self.assertEqual([model["regions"][b]["mixture"] for b in ("CellA", "CellB")],
                         [{"material": "Cell"}] * 2)

    def test_put_material_refuses_a_bad_entry_or_a_name_mismatch_changing_nothing(self):
        path, _data = named(CELLS, ["CellA", "CellB"], "Cell")
        spec = g4study.Study.load(path).spec()
        table = copy.deepcopy(spec.materials)
        held = {b: spec.regions[b].mixture for b in ("CellA", "CellB")}
        bad = dict(self.water_entry("Cell"), digest="0" * 64)
        for name, entry, words in (
                ("Cell", bad, "the material 'Cell''s digest is not its definition's"),
                ("Cell", dict(self.water_entry("Cell"), colour=3),
                 "the material 'Cell''s colour is not a colour"),
                ("Other", self.water_entry("Cell"),
                 "the material 'Other' is named 'Cell' inside: a material is kept under "
                 "its own name")):
            with self.subTest(words):
                with self.assertRaises(g4materials.CatalogError) as caught:
                    spec.put_material(name, entry)
                self.assertIn(words, str(caught.exception))
                self.assertEqual(spec.materials, table)
                self.assertEqual({b: spec.regions[b].mixture for b in held}, held)

    def test_put_material_brings_a_body_refused_for_want_of_it(self):
        study, spec = self.refused_copper()
        spec.put_material("Copper", self.water_entry("Copper"))
        self.assertEqual(spec.material_refusals, [])
        self.assertEqual(spec.regions["Slab"].material_name, "Copper")
        _out, written = self.saved(study, spec)
        self.assertEqual(written, {"material": "Copper"})

    def test_an_entry_put_here_is_written_only_while_a_body_names_it(self):
        path, _data = named(SLAB, ["Slab"], "Slab steel")
        study = g4study.Study.load(path)
        spec = study.spec()
        spec.put_material("Spare", self.water_entry("Spare"))
        out, _written = self.saved(study, spec)
        self.assertEqual(list(read(out)["model"]["materials"]), ["Slab steel"])   # unnamed
        spec.name_material("Slab", "Spare")
        out, written = self.saved(study, spec)
        self.assertEqual(written, {"material": "Spare"})
        self.assertEqual(list(read(out)["model"]["materials"]), ["Slab steel", "Spare"])
        spec.regions["Slab"].set_matter(self.water())                 # Spare named by none again
        out, _written = self.saved(study, spec)
        self.assertEqual(list(read(out)["model"]["materials"]), ["Slab steel"])   # file-held kept


class ARepeatKeepsWhatItsBodyNamed(Catalog):
    """M5a's review 2, AE1: a repeat put on a body - the window's geometry
    edit, then `sync_regions` - leaves each instance naming the material its
    body named, so the table still reaches it, and a name refused on reading
    still said of each instance and written back, never dropped."""

    saved = ABodyGivenAMixtureHoldsItsOwn.saved
    water = ABodyGivenAMixtureHoldsItsOwn.water
    refused_copper = ABodyGivenAMixtureHoldsItsOwn.refused_copper
    water_entry = TheDoorsNameAndPutAMaterial.water_entry

    def repeated(self, spec):
        for volume in spec.config["volumes"]:
            if volume["name"] == "Slab":
                volume["repeat"] = {"kind": "grid", "counts": [2, 1, 1],
                                    "pitch": [2.0, 0.0, 0.0]}
        spec.sync_regions()
        self.assertEqual(sorted(spec.regions), ["Slab#1", "Slab#2"])
        return ["Slab#1", "Slab#2"]

    def test_each_instance_names_the_material_and_the_table_reaches_it(self):
        path, _data = named(SLAB, ["Slab"], "Slab steel")
        study = g4study.Study.load(path)
        spec = study.spec()
        as_loaded = spec.regions["Slab"].mixture.to_dict()
        bodies = self.repeated(spec)
        for body in bodies:
            self.assertEqual(spec.regions[body].material_name, "Slab steel")
            self.assertEqual(spec.regions[body].mixture.to_dict(), as_loaded)
        out, _written = self.saved(study, spec, "Slab#1")
        model = read(out)["model"]
        self.assertEqual([model["regions"][b]["mixture"] for b in bodies],
                         [{"material": "Slab steel"}] * 2)
        back = g4study.Study.load(out).spec()
        self.assertEqual([back.regions[b].material_name for b in bodies], ["Slab steel"] * 2)
        spec.put_material("Slab steel", self.water_entry("Slab steel"))
        for body in bodies:
            self.assertEqual(spec.regions[body].mixture.to_dict(), self.water().to_dict())

    def test_a_name_refused_on_reading_is_said_of_each_instance_and_kept(self):
        study, spec = self.refused_copper()
        bodies = self.repeated(spec)
        self.assertEqual(spec.material_refusals, [
            f"{body} names the material 'Copper', which the study's materials table "
            "does not hold" for body in bodies])
        out, _written = self.saved(study, spec, "Slab#1")
        model = read(out)["model"]
        self.assertEqual([model["regions"][b]["mixture"] for b in bodies],
                         [{"material": "Copper"}] * 2)
        spec.put_material("Copper", self.water_entry("Copper"))
        self.assertEqual(spec.material_refusals, [])
        self.assertEqual([spec.regions[b].material_name for b in bodies], ["Copper"] * 2)

    def test_a_saved_repeat_writes_the_name_once_and_nothing_of_each_instance(self):
        for name, held in (("Slab steel", True), ("Copper", False)):
            with self.subTest(name):
                path, data = named(SLAB, ["Slab"], "Slab steel")
                model = data["model"]
                for volume in model["geometry"]["volumes"]:
                    if volume["name"] == "Slab":
                        volume["repeat"] = {"kind": "grid", "counts": [2, 1, 1],
                                            "pitch": [2.0, 0.0, 0.0]}
                entry = {key: value for key, value in model["regions"]["Slab"].items()
                         if key in g4regions.INHERITED}
                entry["mixture"] = {"material": name}
                model["regions"] = {"Slab": entry}
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(data, handle)
                study = g4study.Study.load(path)
                spec = study.spec()
                self.assertEqual([spec.regions[b].material_name for b in ("Slab#1", "Slab#2")],
                                 [name if held else None] * 2)
                self.assertEqual(len(spec.material_refusals), 0 if held else 2)
                out, written = self.saved(study, spec, "Slab")
                self.assertEqual(written, {"material": name})
                self.assertEqual(sorted(read(out)["model"]["regions"]), ["Slab"])

    def test_matter_changed_beside_the_name_is_still_refused_on_each_instance(self):
        path, _data = named(SLAB, ["Slab"], "Slab steel")
        spec = g4study.Study.load(path).spec()
        spec.regions["Slab"].mixture.density = 1.0                     # edited in place
        self.repeated(spec)
        with self.assertRaises(g4regions.SystemError) as caught:
            spec.to_dict()
        self.assertIn("matter was changed here, and it is the material 'Slab steel'",
                      str(caught.exception))


class UndoRestoresThroughADoor(Catalog):
    """Gate's rulings 10 (extended) and 14 (M5b's review 1): the door Undo is
    to put the bodies and the study's table back through,
    `SystemSpec.restore_matter`, derives what reading refused again from the
    table restored and resolves every body's name again by the one resolver;
    and an instance of a description refused on reading whose name the table
    holds now (a table written past put_material - the Reviewer's fallback
    probe, case B) is named, never left with its description's words. The
    window's Undo is switched to the door on Frontend's branch."""

    saved = ABodyGivenAMixtureHoldsItsOwn.saved
    water = ABodyGivenAMixtureHoldsItsOwn.water
    refused_copper = ABodyGivenAMixtureHoldsItsOwn.refused_copper
    water_entry = TheDoorsNameAndPutAMaterial.water_entry
    repeated = ARepeatKeepsWhatItsBodyNamed.repeated

    def refused_entry(self):
        """Slab names 'Slab steel', whose table entry the file holds with a
        digest not its definition's: the table's refusal and the body's."""
        path, data = named(SLAB, ["Slab"], "Slab steel")
        good = copy.deepcopy(data["model"]["materials"]["Slab steel"])
        data["model"]["materials"]["Slab steel"]["digest"] = "0" * 64
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        study = g4study.Study.load(path)
        return study, study.spec(), good

    def test_an_undo_of_a_fill_that_cured_a_refused_entry_refuses_it_again(self):
        study, spec, good = self.refused_entry()
        before = list(spec.material_refusals)
        self.assertEqual(len(before), 2, before)
        step = (copy.deepcopy(spec.regions), copy.deepcopy(spec.materials))
        spec.put_material("Slab steel", good)
        self.assertEqual(spec.material_refusals, [])
        spec.restore_matter(*step)
        self.assertEqual(spec.material_refusals, before)
        _out, written = self.saved(study, spec)
        self.assertEqual(written, {"material": "Slab steel"})

    def test_a_body_refused_for_want_of_an_entry_the_restored_table_holds_is_cured(self):
        study, spec, good = self.refused_entry()
        refused_regions = copy.deepcopy(spec.regions)
        spec.put_material("Slab steel", good)
        spec.restore_matter(refused_regions, copy.deepcopy(spec.materials))
        self.assertEqual(spec.material_refusals, [])
        self.assertEqual(spec.regions["Slab"].material_name, "Slab steel")
        self.assertEqual(g4compile.compile_study(study, spec).problems, [])

    def test_a_named_body_whose_entry_the_restored_table_lacks_is_refused_by_name(self):
        path, _data = named(SLAB, ["Slab"], "Slab steel")
        spec = g4study.Study.load(path).spec()
        spec._materials_as_read = None                 # a table the file never held
        spec.restore_matter(copy.deepcopy(spec.regions), {})
        self.assertEqual(spec.material_refusals, [
            "Slab names the material 'Slab steel', which the study's materials table "
            "does not hold"])
        self.assertIsNone(spec.regions["Slab"].mixture)

    def test_an_instance_of_a_refused_description_the_table_holds_now_is_named(self):
        study, spec = self.refused_copper()
        spec.materials["Copper"] = self.water_entry("Copper")      # past the door
        bodies = self.repeated(spec)
        self.assertEqual(spec.material_refusals, [])
        self.assertEqual([spec.regions[b].material_name for b in bodies], ["Copper"] * 2)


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
