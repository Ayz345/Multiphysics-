"""
Reviewer's repro, stage 7b review 27: M5b's merge, round 1 (f9ec13f).

    python tests/repro_stage7b_review27.py

Both tests FAIL on f9ec13f. Withdrawn windows on test_m5b_materials' own
fixture (GEANT4APP_CATALOG at a temporary file, every messagebox patched to
yes); run it under the no-window guard. "Another window" is a plain
g4materials.keep between what the panel showed and the person's click.

  AF1  "Remove from my catalog" removes an entry another window changed after
       this page read the catalog: the yes was given to what the list showed,
       and remove_from_catalog re-reads the catalog and hands g4materials
       the digests it read just then - so the conflict rule (Gate's ruling
       1: an entry changed since it was read is said, not overwritten) never
       fires, and the other window's edit is gone with no word.
  AF2  "Take the catalog's version" takes the catalog's entry as it is at the
       click, not the one whose differences the body showed: a version
       nobody was shown becomes the study's copy for every body naming it.
       _save_named holds a read of its own (`_mix_read`); these two doors
       do not.
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for p in (ROOT, HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

import g4materials    # noqa: E402
import g4molecule     # noqa: E402
from test_m5b_materials import Window, fuel_salt    # noqa: E402


def fuel_salt_at(density):
    mixture = g4molecule.Mixture([("LiF", 66), ("BeF2", 31), ("UO2", 3)], density=density)
    mixture.state_phase("liquid")
    return g4materials.entry_of("Fuel salt", mixture.to_dict(True), {})


class AF1RemoveWhatWasShown(Window):

    def test_an_entry_changed_since_the_list_read_it_is_not_removed_unsaid(self):
        shown = fuel_salt()
        self.keep(shown)
        self.open()
        self.select("Jacket")
        self.panel._paint_fill("library")             # the list read: Fuel salt as shown
        self.app.update()
        other = fuel_salt_at(3.0)                     # another window, after the list
        g4materials.keep(other, {"Fuel salt": shown["digest"]})
        removed = self.panel.remove_from_catalog("Fuel salt")
        on_disk = g4materials.read_catalog().entries.get("Fuel salt")
        self.assertIsNotNone(on_disk, "the other window's Fuel salt was removed, unsaid")
        self.assertFalse(removed)


class AF2TakeWhatWasShown(Window):

    def test_the_version_taken_is_the_one_whose_differences_were_shown(self):
        entry = fuel_salt()
        self.keep(entry)
        self.open()
        self.select("Jacket")
        self.assertTrue(self.panel.fill_with_named("Fuel salt"))
        path = os.path.join(self.folder, "named.json")
        self.save("named.json")
        seen = fuel_salt_at(3.0)
        g4materials.keep(seen, {"Fuel salt": entry["digest"]})
        self.open(path)
        self.select("Jacket")
        texts = " ".join(self.texts(self.panel.fill_box))
        self.assertIn("3.0 in your catalog", texts)  # what the person was shown
        unseen = fuel_salt_at(4.5)                    # another window, after it was shown
        g4materials.keep(unseen, {"Fuel salt": seen["digest"]})
        taken = self.panel.take_catalog_version()
        held = self.ws.spec.materials["Fuel salt"]["digest"]
        self.assertFalse(taken and held == unseen["digest"],
                         "a version nobody was shown (density 4.5) became the study's copy")


if __name__ == "__main__":
    print("M5b MERGE ROUND-1 FINDINGS (review 27)")
    unittest.main(verbosity=1)
