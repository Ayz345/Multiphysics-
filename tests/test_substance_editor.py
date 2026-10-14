"""
The substance editor shows what a formula was read as, before Save.

    python tests/test_substance_editor.py

Piece 2, M3. Stage 7b's formula rule (g4molecule.parse_formula) decides what
a formula means; the editor shows that reading and adds none. These hold, on
withdrawn windows:

  - for every case Gate named (a full stop, a space, "*", the middle dot,
    fractional counts, waters at the end), the atoms shown are the counts
    parse_formula read and the shares of the mass are the Mixture's;
  - a formula the reader refuses shows the reader's own sentence, and Save is
    not offered;
  - the isotopes are set in the same window, as the molecule's enrichment,
    and one that does not read stops Save the same way; the other isotope
    system (a custom Geant4 material's) has no control in Multiphysics (C12);
  - a substance made from the library's "New substance..." is the study's
    own, shown and selected there, and fills a body.
"""

import os
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tkinter import ttk  # noqa: E402

import g4interview  # noqa: E402
import g4materials  # noqa: E402
import g4molecule  # noqa: E402
import g4spatialpage  # noqa: E402
import multiphysics  # noqa: E402

STUDY = os.path.join(ROOT, "studies", "13_bioreactor.json")

READ = ("H2O", "Ca(OH)2", "CuSO4*5H2O", "CuSO4·5H2O", "CuSO4.5H2O",
        "Na2B4O7.10H2O", "CuSO4*5H2O.2H2O", "La1.85Sr0.15CuO4", "UO2.05",
        "C4H10N2.2HCl", "C4H10N2*2HCl")
REFUSED = ("CuSO4 5H2O", "CuSO4\t5H2O", "NaCl.2HCl", "H2.O", "Sr.5", "H2O.",
           "CuSO4.5D2O", "Xx2", "Ca(OH", "CO)", "co2", "")


class Editor(unittest.TestCase):

    def setUp(self):
        # no test reads or writes the person's own catalog (M5b): a temporary one
        holder = tempfile.TemporaryDirectory(prefix="catalog_")
        self.addCleanup(holder.cleanup)
        env = patch.dict(os.environ, {g4materials.CATALOG_VARIABLE:
                                      os.path.join(holder.name, "catalog.json")})
        env.start()
        self.addCleanup(env.stop)
        self.app = multiphysics.MultiphysicsApp()
        self.app.withdraw()
        self.addCleanup(self.app.destroy)
        # every kind of message box: one maps even when its master is withdrawn
        self.said_boxes = []
        for kind in ("showerror", "showinfo", "showwarning", "askyesno", "askokcancel",
                     "askyesnocancel", "askretrycancel", "askquestion"):
            box = patch(f"tkinter.messagebox.{kind}",
                        side_effect=lambda *a, _k=kind, **k: self.said_boxes.append((_k,) + a))
            box.start()
            self.addCleanup(box.stop)

    def editor(self, molecule=None):
        made = g4spatialpage.MoleculeDialog(self.app, molecule)
        made.withdraw()
        self.addCleanup(lambda: made.winfo_exists() and made.destroy())
        return made


class WhatIsShownIsWhatWasRead(Editor):

    def test_every_case_reads_as_the_reader_counts_it(self):
        made = self.editor()
        for formula in READ:
            with self.subTest(formula=formula):
                made.formula_var.set(formula)
                counts = g4molecule.parse_formula(formula)
                self.assertEqual(made.shown_counts, counts)
                molecule = g4molecule.Molecule("x", formula)
                self.assertEqual(made.shown_fractions, g4molecule.Mixture(
                    [(molecule, 1.0)]).element_mass_fractions())
                said = made.read_label.cget("text")
                for symbol, n in counts.items():
                    self.assertIn(f"{symbol} {n:g}", said)
                self.assertIn(f"{molecule.molar_mass:.4f} g/mol", said)
                self.assertFalse(made.save_button.instate(["disabled"]))
        made.formula_var.set("C4H10N2.2HCl")
        self.assertEqual(made.shown_counts["N"], 2.2)     # as ruled: a decimal point

    def test_a_refused_formula_shows_the_readers_own_sentence_and_offers_no_save(self):
        made = self.editor()
        made.name_var.set("Thing")
        for formula in REFUSED:
            with self.subTest(formula=formula):
                made.formula_var.set(formula)
                with self.assertRaises(g4molecule.FormulaError) as caught:
                    g4molecule.parse_formula(formula)
                self.assertEqual(made.read_label.cget("text"), str(caught.exception))
                self.assertIsNone(made.shown_counts)
                self.assertTrue(made.save_button.instate(["disabled"]))
                self.assertFalse(made._save())
                self.assertIsNone(made.result)


class IsotopesAreSetInTheSameWindow(Editor):

    def type_isotopes(self, made, text):
        made.iso_text.delete("1.0", "end")
        made.iso_text.insert("1.0", text)
        made._show_read()

    def test_an_enrichment_is_the_molecules_and_is_saved(self):
        made = self.editor()
        made.name_var.set("Fuel")
        made.formula_var.set("UO2")
        made.density_var.set("10.4")
        self.type_isotopes(made, "U-235 = 4.95")
        wanted = g4molecule.normalise_enrichment(g4molecule.parse_enrichment("U-235 = 4.95"))
        self.assertIn(g4molecule.Molecule("p", "UO2", enrichment=wanted).enrichment_text(),
                      made.iso_label.cget("text"))
        self.assertTrue(made._save())
        self.assertEqual(made.result.enrichment, wanted)
        self.assertEqual(made.result.formula, "UO2")

    def test_an_isotope_line_that_does_not_read_stops_save(self):
        made = self.editor()
        made.name_var.set("Fuel")
        made.formula_var.set("UO2")
        self.type_isotopes(made, "U-235 = lots")
        with self.assertRaises(g4molecule.FormulaError) as caught:
            g4molecule.normalise_enrichment(g4molecule.parse_enrichment("U-235 = lots"))
        self.assertEqual(made.iso_label.cget("text"), str(caught.exception))
        self.assertTrue(made.save_button.instate(["disabled"]))
        self.assertFalse(made._save())

    def test_an_isotope_of_an_element_not_in_the_formula_is_said(self):
        made = self.editor()
        made.formula_var.set("H2O")
        self.type_isotopes(made, "Li-6 = 90")
        self.assertIn("Li, which H2O does not contain", made.iso_label.cget("text"))

    def test_the_other_isotope_system_has_no_control_in_multiphysics(self):
        # C12: a custom Geant4 material's isotopes are set by
        # CustomMaterialsDialog, which nothing in this window opens.
        with open(g4spatialpage.__file__, encoding="utf-8") as fh:
            source = fh.read()
        self.assertEqual(source.count("_custom_materials"), 1)       # its def, no caller
        self.assertEqual(source.count("CustomMaterialsDialog("), 1)  # inside it
        for module in (g4interview, multiphysics):
            with open(module.__file__, encoding="utf-8") as fh:
                self.assertNotIn("CustomMaterialsDialog", fh.read())


class ANewSubstanceFromTheLibrary(Editor):

    def test_it_is_the_studys_own_shown_selected_and_fills_a_body(self):
        flow, ws = self.app.interview, self.app.system_workspace
        with patch.object(g4interview.filedialog, "askopenfilename", return_value=STUDY):
            flow._open_study()
        flow.current = "geometry"
        flow._render()
        self.app.update()
        self.assertTrue(ws._select_body("Jacket"))
        self.app.update()
        made = g4molecule.Molecule("Brine salt", "NaCl", 2.16)

        class Editor_:
            def __init__(self, _parent, _molecule):
                self.result = made
        with patch.object(g4spatialpage, "MoleculeDialog", Editor_), \
                patch.object(self.app, "wait_window", lambda *a: None):
            name = ws.body_panel.new_substance()
        self.assertEqual(name, "Brine salt")
        self.assertIs(ws.spec.molecules["Brine salt"], made)
        self.assertEqual(ws.body_panel.lib_category.get(), "My substances")
        self.assertEqual(ws.body_panel._library_selected(), made)
        self.assertTrue(ws.body_panel.fill_with_selected())
        mixture = ws.spec.regions["Jacket"].mixture
        self.assertEqual([m.name for m, _x in mixture.components], ["Brine salt"])
        def walk(widget):
            for child in widget.winfo_children():
                yield child
                yield from walk(child)
        buttons = [w.cget("text") for w in walk(ws.body_panel.fill_box)
                   if isinstance(w, ttk.Button)]
        self.assertIn("Change material", buttons)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nWHAT A FORMULA READS AS IS SHOWN BEFORE IT IS SAVED")
    sys.exit(0 if outcome.wasSuccessful() else 1)
