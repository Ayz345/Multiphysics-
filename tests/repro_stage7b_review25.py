"""
Reviewer's repro, stage 7b review 25: M5a, round 1 (b7672ee).

    python tests/repro_stage7b_review25.py

Every test FAILS on b7672ee. No window; GEANT4APP_CATALOG names a file in a
temporary folder, so nothing is written to the home folder. AD1 starts two
writer processes per trial (the `__main__` guard below is needed: Windows
spawn imports this file again in each child).

  AD1  two writers keeping at the same moment: both are told "kept" and one
       entry is not on disk, or one gets a bare PermissionError from
       os.replace. Both writers write the one name catalog.json.part, and
       nothing holds the file between the re-read and the replace. Under load
       the catalog itself was left unreadable (two JSON texts in one file).
  AD2  rename to a name keep() refuses ("", "   ", 5, None) is written, and
       the catalog then refuses every read and every write.
  AD3  a catalog of another shape that is still JSON - a lone surrogate in a
       name, nesting deeper than the reader recurses - raises a bare
       UnicodeEncodeError or RecursionError out of read_catalog, and out of
       Study.load of a study that names a material, which should open on its
       own copy with the catalog said unreadable. The same surrogate in the
       study's own table raises out of spec(), not refused by name.
  AD4  a body whose named material was refused ({"material": "Copper"}, no
       entry) is given a fill; the save writes {"material": "Copper"} back
       and the fill is gone, with no word.
"""

import json
import multiprocessing
import os
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4materials    # noqa: E402

SLAB = os.path.join(ROOT, "examples", "engines", "slab_too_hot_study.json")
MADE = "2026-10-14T00:00:00+03:00"


def read(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def slab_entry(name="Slab steel"):
    mixture = read(SLAB)["model"]["regions"]["Slab"]["mixture"]
    return g4materials.entry_of(name, mixture, {}, made=MADE)


def _one_writer(name, path, at, out):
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
        out.put((name, f"bare {type(error).__name__}"))


class Base(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="repro25_")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.path = os.path.join(self.folder, "catalog.json")
        self._was = os.environ.get(g4materials.CATALOG_VARIABLE)
        os.environ[g4materials.CATALOG_VARIABLE] = self.path
        self.addCleanup(self._restore)

    def _restore(self):
        if self._was is None:
            os.environ.pop(g4materials.CATALOG_VARIABLE, None)
        else:
            os.environ[g4materials.CATALOG_VARIABLE] = self._was

    def named_study(self, change=None):
        data = read(SLAB)
        model = data["model"]
        model["materials"] = {"Slab steel": slab_entry()}
        model["regions"]["Slab"]["mixture"] = {"material": "Slab steel"}
        if change:
            change(model)
        path = os.path.join(self.folder, f"study_{len(os.listdir(self.folder))}.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=1)
        return path


class AD1TwoWritersAtOnce(Base):

    def test_neither_writer_is_told_kept_for_an_entry_not_on_disk(self):
        lost, bare = [], []
        for trial in range(12):
            path = os.path.join(self.folder, f"race_{trial}.json")
            g4materials.keep(g4materials.entry_of("Seed", {"components": []}, {}, made=MADE),
                             {}, path)
            queue = multiprocessing.Queue()
            at = time.time() + 1.5
            writers = [multiprocessing.Process(target=_one_writer, args=(n, path, at, queue))
                       for n in ("A", "B")]
            for w in writers:
                w.start()
            said = dict(queue.get() for _ in writers)
            for w in writers:
                w.join()
            try:
                on_disk = set(g4materials.read_catalog(path).entries)
            except g4materials.CatalogError as error:
                lost.append(f"trial {trial}: the catalog is unreadable ({error})")
                continue
            for name, word in said.items():
                if word == "kept" and name not in on_disk:
                    lost.append(f"trial {trial}: {name} told kept, not on disk")
                if word.startswith("bare"):
                    bare.append(f"trial {trial}: {name} {word}")
        self.assertEqual(lost, [], "an entry kept and lost")
        self.assertEqual(bare, [], "a writer's refusal not said by name")


class AD2RenameToANameNotAName(Base):

    def test_rename_refuses_what_keep_refuses_and_the_catalog_stays_readable(self):
        for new in ("", "   ", 5, None):
            with self.subTest(new=new):
                if os.path.exists(self.path):
                    os.remove(self.path)
                g4materials.keep(slab_entry(), {})
                g4materials.keep(slab_entry("Other"), {})
                read_then = g4materials.read_catalog().digests()
                with self.assertRaises(g4materials.CatalogError):
                    g4materials.rename("Slab steel", new, read_then)
                self.assertEqual(sorted(g4materials.read_catalog().entries),
                                 ["Other", "Slab steel"])


class AD3ACatalogOfAnotherShapeSaidByName(Base):

    def files(self):
        good = slab_entry()
        surrogate = json.dumps({"schema": g4materials.SCHEMA, "version": 1,
                                "entries": {"X": dict(good, name="X")}}).replace(
            '"X"', '"\\ud800"')
        deep = json.dumps({"schema": g4materials.SCHEMA, "version": 1,
                           "entries": {"Slab steel": dict(good, mixture="@@")}}).replace(
            '"@@"', '{"components":[],"x":' + "[" * 100000 + "]" * 100000 + "}")
        return {"a lone surrogate in a name": surrogate, "nesting 100000 deep": deep}

    def test_read_catalog_refuses_by_name(self):
        for label, text in self.files().items():
            with self.subTest(label):
                with open(self.path, "w", encoding="utf-8") as handle:
                    handle.write(text)
                with self.assertRaises(g4materials.CatalogError):
                    g4materials.read_catalog()

    def test_a_study_naming_a_material_opens_on_its_own_copy(self):
        import g4study
        study = self.named_study()
        for label, text in self.files().items():
            with self.subTest(label):
                with open(self.path, "w", encoding="utf-8") as handle:
                    handle.write(text)
                said = g4study.Study.load(study).said
                self.assertTrue(any("cannot be read" in s for s in said), said)

    def test_the_same_in_the_studys_own_table_is_refused_by_name(self):
        import g4study

        def surrogate(model):
            model["materials"]["Slab steel"]["mixture"]["label"] = "\ud800"
        spec = g4study.Study.load(self.named_study(surrogate)).spec()
        self.assertTrue(any("Slab steel" in r for r in spec.material_refusals),
                        spec.material_refusals)


class AD4AFillOnARefusedBodyIsNotDropped(Base):

    def test_the_fill_is_written_or_the_save_refuses_by_name(self):
        import g4molecule
        import g4regions
        import g4study

        def lacks(model):
            model["regions"]["Slab"]["mixture"] = {"material": "Copper"}
        study = g4study.Study.load(self.named_study(lacks))
        spec = study.spec()
        self.assertTrue(spec.material_refusals)
        water = g4molecule.material("Light water").mixture()
        spec.regions["Slab"].mixture = water      # as the body panel's fill does
        out = os.path.join(self.folder, "saved.json")
        try:
            study.save(out, spec)
        except (g4regions.SystemError, ValueError) as error:
            self.assertIn("Slab", str(error))
            return
        written = read(out)["model"]["regions"]["Slab"]["mixture"]
        self.assertNotEqual(written, {"material": "Copper"},
                            "the fill was dropped by the save, and nothing said so")


if __name__ == "__main__":
    print("M5a ROUND-1 FINDINGS (review 25)")
    unittest.main(verbosity=1)
