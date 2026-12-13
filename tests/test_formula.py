"""
How a chemical formula is read (stage 7b's first commit; Gate's rule of
5 October 2026 and its rulings on the cases).

A full stop is a decimal point, with digits on both sides of it, except
".nH2O" ending a formula, which is n waters. The hydrate marks are "*", the
middle dot and its look-alikes. A space before a number, a full stop that
touches a symbol or a bracket, and ".nD2O" are refused with the spellings to
use. A formula a file stored goes through one reader that says, at every load,
when it now reads differently from the reader before stage 7b - which is kept
only to compare, and pinned here to what it read.

    python tests/test_formula.py
"""
import ast
import copy
import glob
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import g4molecule as g  # noqa: E402

REFUSED = "refused"

# what a desktop build or run leaves beside the desktop app's own sources: not
# the app's strings, and a tree of thousands of files when present
BUILD_TREES = tuple(os.path.join(ROOT, *parts) for parts in (
    ("desktop", "app", "node_modules"),
    ("desktop", "app", "src-tauri", "target"),
    ("desktop", "service", ".tmp")))


def in_build_tree(path):
    path = os.path.abspath(path)
    return any(path.startswith(tree + os.sep) for tree in BUILD_TREES)

# spelling: (what the reader before stage 7b read, what it reads now).
# The first column was taken from 9b6cf20's parse_formula on a clean export
# (stage7b_measurements/first/formula_old_column.txt).
TABLE = {
    # a hydrate written with a full stop - read wrong, in silence, before
    "CuSO4.5H2O": ({"Cu": 1, "S": 1, "O": 5.5, "H": 2}, {"Cu": 1, "S": 1, "O": 9, "H": 10}),
    "Na2B4O7.10H2O": ({"Na": 2, "B": 4, "O": 8.1, "H": 2}, {"Na": 2, "B": 4, "O": 17, "H": 20}),
    "NaCl.2H2O": ({"Na": 1, "Cl": 0.2, "H": 2, "O": 1}, {"Na": 1, "Cl": 1, "H": 4, "O": 2}),
    "MgCl2.6H2O": ({"Mg": 1, "Cl": 2.6, "H": 2, "O": 1}, {"Mg": 1, "Cl": 2, "H": 12, "O": 6}),
    "CaSO4.2H2O": ({"Ca": 1, "S": 1, "O": 5.2, "H": 2}, {"Ca": 1, "S": 1, "O": 6, "H": 4}),
    "Al2(SO4)3.18H2O": ({"Al": 2, "S": 3.18, "O": 13.72, "H": 2}, {"Al": 2, "S": 3, "O": 30, "H": 36}),
    "KAl(SO4)2.12H2O": ({"K": 1, "Al": 1, "S": 2.12, "O": 9.48, "H": 2},
                        {"K": 1, "Al": 1, "S": 2, "O": 20, "H": 24}),
    "NaCl.H2O": ("ValueError", {"Na": 1, "Cl": 1, "H": 2, "O": 1}),
    "CaSO4.0.5H2O": ("FormulaError", {"Ca": 1, "S": 1, "O": 4.5, "H": 1}),
    "Cu(NO3)2.2.5H2O": ("FormulaError", {"Cu": 1, "N": 2, "O": 8.5, "H": 5}),
    "UO2.5H2O": ({"U": 1, "O": 3.5, "H": 2}, {"U": 1, "O": 7, "H": 10}),
    "H2O.": ("ValueError", REFUSED),
    # waters at the end after a hydrate mark are their own adduct (review 1, B1)
    "CuSO4*5H2O.2H2O": ({"Cu": 1, "S": 1, "O": 10, "H": 20}, {"Cu": 1, "S": 1, "O": 11, "H": 14}),
    "CuSO4·5H2O.H2O": ("ValueError", {"Cu": 1, "S": 1, "O": 10, "H": 12}),
    "CuSO4.5H2O.H2O": ("ValueError", {"Cu": 1, "S": 1, "O": 10, "H": 12}),
    # any blank before a number (review 1, B2)
    "CuSO4\t5H2O": ("FormulaError", REFUSED),
    "CuSO4 5H2O": ("FormulaError", REFUSED),
    "CuSO4.5D2O": ("FormulaError", REFUSED),
    # spaces
    "CuSO4 5H2O": ({"Cu": 1, "S": 1, "O": 46, "H": 2}, REFUSED),
    "Na2B4O7 10H2O": ({"Na": 2, "B": 4, "O": 711, "H": 2}, REFUSED),
    "Ca(OH) 2": ({"Ca": 1, "O": 2, "H": 2}, REFUSED),
    "Na Cl": ({"Na": 1, "Cl": 1}, {"Na": 1, "Cl": 1}),
    " H2O ": ({"H": 2, "O": 1}, {"H": 2, "O": 1}),
    # the marks that worked, and the look-alike dots
    "CuSO4*5H2O": ({"Cu": 1, "S": 1, "O": 9, "H": 10}, {"Cu": 1, "S": 1, "O": 9, "H": 10}),
    "Na2B4O7*10H2O": ({"Na": 2, "B": 4, "O": 17, "H": 20}, {"Na": 2, "B": 4, "O": 17, "H": 20}),
    "CuSO4\u00b75H2O": ({"Cu": 1, "S": 1, "O": 9, "H": 10}, {"Cu": 1, "S": 1, "O": 9, "H": 10}),
    "CuSO4\u20225H2O": ("FormulaError", {"Cu": 1, "S": 1, "O": 9, "H": 10}),
    "CuSO4\u22195H2O": ("FormulaError", {"Cu": 1, "S": 1, "O": 9, "H": 10}),
    "CuSO4\u22c55H2O": ("FormulaError", {"Cu": 1, "S": 1, "O": 9, "H": 10}),
    # decimal counts, which stay
    "La1.85Sr0.15CuO4": ({"La": 1.85, "Sr": 0.15, "Cu": 1, "O": 4}, {"La": 1.85, "Sr": 0.15, "Cu": 1, "O": 4}),
    "UO2.05": ({"U": 1, "O": 2.05}, {"U": 1, "O": 2.05}),
    "Li0.5CoO2": ({"Li": 0.5, "Co": 1, "O": 2}, {"Li": 0.5, "Co": 1, "O": 2}),
    "YBa2Cu3O6.5": ({"Y": 1, "Ba": 2, "Cu": 3, "O": 6.5}, {"Y": 1, "Ba": 2, "Cu": 3, "O": 6.5}),
    "C2.5H6": ({"C": 2.5, "H": 6}, {"C": 2.5, "H": 6}),
    "Li0.5(H2O)": ({"Li": 0.5, "H": 2, "O": 1}, {"Li": 0.5, "H": 2, "O": 1}),
    # no grammar decides this one: the stated limit, guarded by the window
    "C4H10N2.2HCl": ({"C": 4, "H": 11, "N": 2.2, "Cl": 1}, {"C": 4, "H": 11, "N": 2.2, "Cl": 1}),
    # a full stop touching a symbol or a bracket - silent before, loud now
    "H2.O": ({"H": 2, "O": 1}, REFUSED),
    "Sr.5": ({"Sr": 0.5}, REFUSED),
    "Fe2.": ({"Fe": 2}, REFUSED),
    "Ca(OH)2.": ({"Ca": 1, "O": 2, "H": 2}, REFUSED),
    "Li0.5H2O": ({"Li": 0.5, "H": 2, "O": 1}, REFUSED),
    "C6H5NH2.HCl": ({"C": 6, "H": 8, "N": 1, "Cl": 1}, REFUSED),
    "NaCl.2HCl": ({"Na": 1, "Cl": 1.2, "H": 1}, REFUSED),
}


def reading(reader, spelling):
    try:
        return {k: float(v) for k, v in reader(spelling).items()}
    except g.FormulaError:
        return "FormulaError"
    except ValueError:
        return "ValueError"


class TheTable(unittest.TestCase):

    def test_the_reader_reads_each_spelling_as_ruled(self):
        for spelling, (_before, now) in TABLE.items():
            with self.subTest(spelling=spelling):
                got = reading(g.parse_formula, spelling)
                if now == REFUSED:
                    self.assertEqual(got, "FormulaError")
                else:
                    self.assertEqual(got, {k: float(v) for k, v in now.items()})

    def test_the_reader_before_7b_still_reads_what_it_read(self):
        # it compares and never computes; pinned so it stays what it was
        for spelling, (before, _now) in TABLE.items():
            with self.subTest(spelling=spelling):
                want = before if isinstance(before, str) else {k: float(v) for k, v in before.items()}
                self.assertEqual(reading(g._parse_formula_before_7b, spelling), want)

    def test_a_refusal_names_the_spellings_to_use(self):
        cases = {
            "CuSO4 5H2O": ["'CuSO4*5H2O' for a hydrate", "'CuSO45H2O' if the number"],
            "H2.O": ["'H2*O' for an adduct"],
            "Sr.5": ["'Sr0.5' for a fractional count"],
            "C6H5NH2.HCl": ["'C6H5NH2*HCl' for an adduct"],
            "NaCl.2HCl": ["'NaCl0.2HCl' for a fractional count", "'NaCl*2HCl' for an adduct"],
            "Fe2.": ["remove it"],
            "Li0.5H2O": ["read as 5 water(s)", "'Li0.5(H2O)'"],
            "CuSO4.5D2O": ["enriched", "H2O"],
        }
        for spelling, words in cases.items():
            with self.subTest(spelling=spelling):
                with self.assertRaises(g.FormulaError) as caught:
                    g.parse_formula(spelling)
                for word in words:
                    self.assertIn(word, str(caught.exception))

    def test_a_malformed_number_is_a_formula_error_not_a_value_error(self):
        for spelling in ("NaCl.H2O.", "H2O.", "Fe2.", ".5H2"):
            with self.subTest(spelling=spelling):
                with self.assertRaises(g.FormulaError):
                    g.parse_formula(spelling)

    def test_waters_after_a_hydrate_mark_are_their_own_adduct(self):
        # stage 7b's review 1, B1: the full-stop waters at the end are not
        # multiplied by the count after the mark before them
        for spelling, want in (("CuSO4*5H2O.2H2O", {"Cu": 1, "S": 1, "O": 11, "H": 14}),
                               ("CuSO4·5H2O.H2O", {"Cu": 1, "S": 1, "O": 10, "H": 12}),
                               ("CuSO4.5H2O.H2O", {"Cu": 1, "S": 1, "O": 10, "H": 12})):
            with self.subTest(spelling=spelling):
                self.assertEqual(reading(g.parse_formula, spelling),
                                 {k: float(v) for k, v in want.items()})

    def test_each_spelling_a_space_refusal_offers_reads(self):
        # B2: a tab or a no-break space before a number is refused like a
        # space, and both spellings offered read
        for spelling in ("CuSO4 5H2O", "CuSO4\t5H2O", "CuSO4 5H2O"):
            with self.subTest(spelling=spelling):
                with self.assertRaises(g.FormulaError) as caught:
                    g.parse_formula(spelling)
                offered = [part.split("'")[1] for part in str(caught.exception).split("Write ")[1:]]
                offered += [w.split("'")[0] for w in str(caught.exception).split(", or '")[1:]]
                self.assertEqual(len(offered), 2, str(caught.exception))
                self.assertIn({" ": "a space", "\t": "a tab", " ": "a no-break space"}[spelling[5]],
                              str(caught.exception))
                for spelling_offered in offered:
                    self.assertIsInstance(reading(g.parse_formula, spelling_offered), dict,
                                          spelling_offered)


class AStoredFormulaIsSaidWhenItReadsDifferently(unittest.TestCase):

    def stored(self, formula, name="blue vitriol"):
        return {"name": name, "formula": formula, "density": 2.28, "phase": "solid",
                "bond_energy": 0.0, "g_value": 0.0, "description": ""}

    def test_a_models_own_molecule_reads_now_and_says_both_readings(self):
        import g4regions
        data = g4regions.SystemSpec().to_dict()
        data["molecules"] = {"blue vitriol": self.stored("CuSO4.5H2O")}
        for _load in range(2):              # said at every load, while it is in the file
            spec = g4regions.SystemSpec.from_dict(copy.deepcopy(data))
            self.assertEqual(spec.molecules["blue vitriol"].elements,
                             {"Cu": 1.0, "S": 1.0, "O": 9.0, "H": 10.0})
            notes = spec.read_notes()
            self.assertEqual(len(notes), 1)
            for words in ("'blue vitriol'", "'CuSO4.5H2O'", "CuSO5.5H2", "CuSO9H10",
                          "every number made from it move",
                          "'CuSO4*5H2O' to keep this reading", "'CuSO5.5H2' for the earlier one"):
                self.assertIn(words, notes[0])
            # a save does not rewrite a person's formula
            self.assertEqual(spec.to_dict()["molecules"]["blue vitriol"]["formula"], "CuSO4.5H2O")

    def test_a_formula_that_no_longer_reads_is_refused_by_name_never_read_the_old_way(self):
        import g4regions
        data = g4regions.SystemSpec().to_dict()
        data["molecules"] = {"mine": self.stored("H2.O", "mine")}
        with self.assertRaises(g.FormulaError) as caught:
            g4regions.SystemSpec.from_dict(data)
        for words in ("'mine'", "'H2.O'", "'H2*O' for an adduct",
                      "Before 6 October 2026 it was read as H2O", "write 'H2O'"):
            self.assertIn(words, str(caught.exception))

    def test_the_study_names_its_file_when_a_stored_formula_is_refused(self):
        import g4regions
        import g4study
        data = g4regions.SystemSpec().to_dict()
        data["molecules"] = {"mine": self.stored("Sr.5O", "mine")}
        study = g4study.Study()
        study.model = data
        study.path = os.path.join("somewhere", "my_study.json")
        with self.assertRaises(g.FormulaError) as caught:
            study.spec()
        self.assertIn("my_study.json: ", str(caught.exception))
        self.assertIn("'Sr0.5O' for a fractional count", str(caught.exception))

    def test_a_component_named_by_a_bare_formula_is_said_too(self):
        mixture = g.Mixture.from_dict({"components": [["CuSO4.5H2O", 1.0]], "density": 2.28})
        molecule = mixture.molecules()[0]
        self.assertEqual(molecule.elements, {"Cu": 1.0, "S": 1.0, "O": 9.0, "H": 10.0})
        self.assertIn("'CuSO4.5H2O'", molecule.read_note)

    def test_a_formula_both_readers_read_alike_says_nothing(self):
        mixture = g.Mixture.from_dict({"components": [["H2O", 1.0], ["NaCl", 0.1]]})
        self.assertEqual([m.read_note for m in mixture.molecules()], [None, None])


class NothingTheAppShipsMoves(unittest.TestCase):
    """The old reader against the new over every string the app ships - every
    string constant in its Python (by ast) and every key and value of its JSON:
    a superset of the formulas it ships and its tests use. Literals only; a
    formula built while running is not among them."""

    def strings(self):
        found = set()
        for path in glob.glob(os.path.join(ROOT, "**", "*.py"), recursive=True):
            if (os.sep + ".venv" in path or os.sep + "retired" + os.sep in path
                    or in_build_tree(path)
                    or os.path.abspath(path) == os.path.abspath(__file__)
                    or os.path.basename(path).startswith("repro_")):
                # this file's own spellings are the table's cases, and a
                # review's probe spells the defects it found on purpose
                continue
            try:
                with open(path, encoding="utf-8") as handle:
                    tree = ast.parse(handle.read())
            except (SyntaxError, UnicodeDecodeError):
                continue
            found |= {n.value for n in ast.walk(tree)
                      if isinstance(n, ast.Constant) and isinstance(n.value, str)
                      and len(n.value) < 80}

        def walk(value):
            if isinstance(value, str):
                if len(value) < 80:
                    found.add(value)
            elif isinstance(value, dict):
                for k, v in value.items():
                    walk(k)
                    walk(v)
            elif isinstance(value, list):
                for v in value:
                    walk(v)
        for path in (glob.glob(os.path.join(ROOT, "studies", "*.json"))
                     + glob.glob(os.path.join(ROOT, "examples", "**", "*.json"), recursive=True)
                     + glob.glob(os.path.join(ROOT, "*.json"))):
            try:
                with open(path, encoding="utf-8") as handle:
                    walk(json.load(handle))
            except (ValueError, UnicodeDecodeError):
                continue
        return found - set(TABLE)        # the table's spellings move by ruling, wherever spelled

    def test_every_shipped_string_the_old_reader_read_reads_the_same(self):
        moved = []
        read = 0
        for text in sorted(self.strings()):
            before = reading(g._parse_formula_before_7b, text)
            if isinstance(before, dict):
                read += 1
                if reading(g.parse_formula, text) != before:
                    moved.append(text)
        self.assertGreater(read, 150)       # 170 on 8ca2717, the probes left out
        self.assertEqual(moved, [])

    def test_the_walk_leaves_out_the_desktop_build_trees_only(self):
        left_out = [os.path.join(ROOT, "desktop", "app", "node_modules", "pkg", "gyp", "x.py"),
                    os.path.join(ROOT, "desktop", "app", "src-tauri", "target", "debug", "x.py"),
                    os.path.join(ROOT, "desktop", "service", ".tmp", "capture", "x.py")]
        kept = [os.path.join(ROOT, "desktop", "service", "mpservice", "core.py"),
                os.path.join(ROOT, "desktop", "app", "node_modules_notes.py"),
                os.path.join(ROOT, "g4molecule.py")]
        self.assertEqual([in_build_tree(p) for p in left_out], [True, True, True])
        self.assertEqual([in_build_tree(p) for p in kept], [False, False, False])

    def test_no_shipped_study_or_example_has_a_read_note(self):
        import g4study
        noted = {}
        for path in (sorted(glob.glob(os.path.join(ROOT, "studies", "*.json")))
                     + sorted(glob.glob(os.path.join(ROOT, "examples", "engines", "*_study.json")))):
            study = g4study.Study.load(path)
            spec = study.spec()
            if spec is not None and spec.read_notes():
                noted[os.path.basename(path)] = spec.read_notes()
        self.assertEqual(noted, {})


if __name__ == "__main__":
    outcome = unittest.main(verbosity=1, exit=False)
    if not outcome.result.wasSuccessful():
        sys.exit(1)
    print("\nA FORMULA READS AS RULED, AND A STORED ONE SAYS WHEN IT MOVED")
