"""
Reviewer's repro, stage 7b review 26: M5a, round 2 (d2d2bd2).

    python tests/repro_stage7b_review26.py

Both tests FAIL on d2d2bd2. No window, no run; GEANT4APP_CATALOG names a
temporary file. A repeat is put on the slab as the window's geometry edit
does: a rule on the body's volume, then `sync_regions`.

  AE1  a repeat put on a body whose matter is a named material: each instance
       takes the mixture (`INHERITED`) but not the name, so a save writes each
       a mixture of its own, the table's entry is named by no body, and
       `put_material` - "defined once, the table wins" - no longer reaches
       them (density 10.4 kept beside the table's 1.234).
       The same on a body whose name was refused on reading ('Copper', not in
       the table): the instances hold no matter, the refusal is no longer
       said, and the save drops {"material": "Copper"} - with no word.
"""

import copy
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4materials    # noqa: E402
import g4study        # noqa: E402

SLAB = os.path.join(ROOT, "examples", "engines", "slab_too_hot_study.json")
MADE = "2026-10-14T00:00:00+03:00"
REPEAT = {"kind": "grid", "counts": [2, 1, 1], "pitch": [2.0, 0.0, 0.0]}


class Base(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="repro26_")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self._was = os.environ.get(g4materials.CATALOG_VARIABLE)
        os.environ[g4materials.CATALOG_VARIABLE] = os.path.join(self.folder, "catalog.json")
        self.addCleanup(self._restore)

    def _restore(self):
        if self._was is None:
            os.environ.pop(g4materials.CATALOG_VARIABLE, None)
        else:
            os.environ[g4materials.CATALOG_VARIABLE] = self._was

    def study(self, names):
        with open(SLAB, encoding="utf-8") as handle:
            data = json.load(handle)
        model = data["model"]
        model["materials"] = {"Slab steel": g4materials.entry_of(
            "Slab steel", model["regions"]["Slab"]["mixture"], {}, made=MADE)}
        model["regions"]["Slab"]["mixture"] = {"material": names}
        path = os.path.join(self.folder, "slab.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=1)
        study = g4study.Study.load(path)
        spec = study.spec()
        for volume in spec.config["volumes"]:
            if volume["name"] == "Slab":
                volume["repeat"] = copy.deepcopy(REPEAT)
        spec.sync_regions()
        return study, spec


class AE1ARepeatOnANamedBody(Base):

    def test_each_instance_still_names_the_material(self):
        study, spec = self.study("Slab steel")
        self.assertEqual(sorted(spec.regions), ["Slab#1", "Slab#2"])
        for name, region in spec.regions.items():
            self.assertEqual(region.material_name, "Slab steel", name)
        written = spec.to_dict()["regions"]
        for name in ("Slab#1", "Slab#2"):
            self.assertEqual(written[name]["mixture"], {"material": "Slab steel"}, name)
        mixture = copy.deepcopy(spec.materials["Slab steel"]["mixture"])
        mixture["density"] = 1.234
        spec.put_material("Slab steel", g4materials.entry_of("Slab steel", mixture, {},
                                                             made=MADE))
        for name, region in spec.regions.items():
            self.assertEqual(region.mixture.density, 1.234, name)

    def test_a_name_refused_on_reading_is_not_dropped_by_a_repeat(self):
        study, spec = self.study("Copper")
        self.assertTrue(any("Copper" in r for r in spec.material_refusals),
                        f"the refusal is no longer said: {spec.material_refusals}")
        out = os.path.join(self.folder, "saved.json")
        study.save(out, spec)
        with open(out, encoding="utf-8") as handle:
            written = json.load(handle)["model"]["regions"]
        self.assertTrue(any(e.get("mixture") == {"material": "Copper"}
                            for e in written.values()),
                        f"the file's name is gone: {written}")


if __name__ == "__main__":
    print("M5a ROUND-2 FINDING (review 26)")
    unittest.main(verbosity=1)
