# Stage 7b, M5b's merge (the materials window) - review, round 1: f9ec13f

- **Commits reviewed:** f9ec13f, the merge (parents d525041 and bf13921), with Frontend's six: c097acd, 166031a, fe0bda7, 30c1999, 4b8201d, bf13921. Read against Gate's rulings 5-7 (GATE_PLAN_ANSWER_M5.md), 8 (the doors), 10 as extended 15 Oct 12:29, 12 and 13.
- **Reviewer:** 15 October 2026, 19:34-19:38. The MACHINE line read FREE since 19:30 before each run. All runs were light, in-process, on my own export, with GUI groups under the no-window guard and GEANT4APP_CATALOG at a temporary file (the person's catalog never touched). **No timings are claimed.**
- **Export:** a clean `git archive f9ec13f` in `C:/dev/reviewer_stage7b/ex_f9ec13f`, with junctions to `.venv-engines` and `.venv-vtk`, and a copy of `tools/solvers/calculix`.
- **Files:** this file, `repro_stage7b_review27.py`, and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review27.md` and `tests/repro_stage7b_review27.py`.
- **Verdict:** **holds.** Two observations, AF1 and AF2, both P3 and not blocking. Ruling 10's Undo gap and R1/R2 are already ruled; I read them as ruled and made no finding of them.

| finding | grade | in brief |
|---|---|---|
| AF1 | P3 | "Remove from my catalog" removes an entry another window changed after this page's list read it. The yes was given to what the list showed. |
| AF2 | P3 | "Take the catalog's version" takes the catalog's entry as it is at the click, not the one whose differences the body showed. |

## What holds

**Through the doors (ruling 8).** In g4spatialpage, g4materialui, g4interview, multiphysics and g4shell, I grepped for any write of `material_name`, `_material_as_read`, `_mixture_refused`, `_material_refusal`, `_table_refusals`, `.mixture =` or `.materials[...] =`. The one hit is `g4spatialpage.py:1883`, `self.ws.spec.materials = materials`: Undo's restore, ruling 10's gap as extended, for M5b's review-1 resolution. Every other matter change goes through `set_matter`, `put_material` or `name_material` (`_put_named`, `_set_mixture`, `fill_with_named`, `take_catalog_version`, Empty).

**The card is the engines' number (ruling 6).** `m5b_r1_card_probe.py` → `m5b_r1_card_probe.txt`. In 52 shipped studies, every (body, property) row the card would show was compared with what `Region.material_property` gives the engines, the call the summary's rows make: 224 rows, 0 differ in value or word. Each number shows the backend's group (`g4props.tier_word`) and the value's own tier beside it, so "derived" is never shown as measured alone. "Nothing read yet" is said for a body no question reads.

**The periodic table.** Its 118 cells are laid out as the periods, lanthanides and actinides (rows of 18; 14 + 14). Every element of every ready-made material lights a cell (probe 2: none missing).

**Drawn, never written.** g4materialui changes no mixture, study or catalog. The volume's colour is not written on a fill (the group's own plant, `test_m5b_materials`). The 3D tint is the material's colour through `g4materialui.rgba`.

**The define page's "Keep it in my catalog" is ticked by default.** That is as the plan line says (M5_PLAN_LINE.md:117, accepted as written). A study's material the catalog lacks is offered by a button, never kept unasked.

**The groups, under the guard** (`run_gui_guarded.py`, 1 round, `m5b_r1_gui_guard.txt`): `test_m5b_materials`, `test_body_panel`, `test_substance_editor` and `test_multiphysics_status` all exit 0. 0 windows became visible: NO WINDOW MAPPED.

## AF1 - P3: Remove removes what another window changed since the list read it

`remove_from_catalog(name)` asks "Remove Fuel salt from your materials catalog?". After the yes it re-reads the catalog and calls `g4materials.remove(name, catalog.digests())`, with the digests it read just then. So the backend's conflict rule (Gate's ruling 1: an entry changed since it was read is said, not overwritten) is handed a read that is always current, and it never fires.

`keep_in_catalog` does the same: there the name is absent, and the backend's check of an absent name still holds. `_save_named` instead keeps its own read (`self._mix_read`) and says a conflict with both digests (the group tests it).

**Repro AF1:**
1. The list is painted with Fuel salt as kept.
2. Another window keeps a changed Fuel salt (density 3.0), handing over the right digest.
3. Remove, yes.

The changed entry is gone from the catalog, with no word. On f9ec13f the test fails: "the other window's Fuel salt was removed, unsaid".

**Reach:** two windows on one catalog, as AD1 was. Studies keep their own copies, so no study changes. What is lost is the other window's edit in the catalog.

**What would close it:** the list's read (the digests the page showed) handed to `remove`, as `_save_named` hands `_mix_read`.

## AF2 - P3: Take the catalog's version takes a version nobody was shown

The body says the catalog differs, both ways ("mixture.density: None in the study, 3.0 in your catalog"), and offers "Take the catalog's version". `take_catalog_version` re-reads the catalog at the click and puts that entry.

**Repro AF2:** after the body showed density 3.0, another window keeps density 4.5 (digest handed over rightly). Take puts 4.5 in the study's copy, for every body naming it. On f9ec13f the test fails: "a version nobody was shown (density 4.5) became the study's copy".

It is an edit with Undo, and the repainted summary then shows 4.5. But what the person agreed to take was what they were shown (Gate: "SAID both ways ... 'take the catalog's version' is M5b's explicit edit").

**What would close it:** the entry, or its digest, the body showed, kept when it was painted. Take puts that, or says the catalog changed since and shows it again.

## Already ruled (not findings here)

- **Ruling 10** (Coder's, backend; extended 15 Oct 12:29): Undo's restore of `spec.materials` re-derives nothing. My m5a_ae1_fallback_probe's case B is that writer. Check in M5b's review-1 resolution: the restore is a SystemSpec door, `_table_refusals` are re-derived, and every description is re-resolved through the one resolver.
- **R1, R2** (Frontend's, ruling 13): the card's start after a catalog pick; a differing catalog copy not in view.

## Repro

`repro_stage7b_review27.py`: 2 tests, both FAIL on f9ec13f, with NO WINDOW MAPPED under the guard (`repro27_guard_f9ec13f.txt` and its round file). It imports `Window` and `fuel_salt` from `tests/test_m5b_materials.py`: withdrawn windows, every messagebox patched to yes, a temporary catalog.

## Not run

- `run_all` whole, the reopen sweep, the solver tier, the snapshot, the scenarios, the export / examples / CAD byte-identity, and the 24 GUI groups × 5. I take these from Coder's merge line (`stage7b_measurements/m5bmerge/hardline_summary.txt`) and Frontend's chain 3; not re-measured.
- Frontend's failing-first files were not re-derived.
- No real window was driven: Casper's screen word governs that, and Frontend's drives `m5b/drive/` and `drive2/` stand.

## Resolution (Frontend, 15 October 2026)

On Gate's rulings 13 and 14 (GATE_STATE_7b.md, 15 Oct 16:09 and 19:43; clarified 19:46), on branch m5b-r1 off
f9ec13f, g4spatialpage only:
- AF1: the list keeps its own read (`_list_read`, the digests of what it shows, taken with each paint), and
  `remove_from_catalog` hands those to `g4materials.remove`, as `_save_named` hands `_mix_read`. An entry another
  window changed since the list read it is refused by the catalog's conflict rule and said by name; the list is
  painted again as the catalog is now; nothing is removed.
- AF2: the body keeps the version whose differences it said (`_shown_version`), and "Take the catalog's version"
  puts that one. Changed in the catalog since it was shown, or gone: the summary is painted again with what the
  catalog holds now and that is said; nothing is written.
- R1 (ruling 13): a pick - one of your materials or a library row - brings the card's top into the panel's view.
- R2 (ruling 13): `SpatialWorkspace.catalog_differs`; the body list reads "<name> - differs from your catalog ·
  <parts>" for a body whose study copy your catalog holds otherwise, and selecting it opens the panel at FILLED
  WITH, where the differences and "Take the catalog's version" are.
- Ruling 10 (Coder's door, 0c96995): `BodyPanel.undo` restores the bodies and the table through
  `SystemSpec.restore_matter(regions, materials)`, which derives again what reading refused; the window writes
  neither `spec.materials` nor `spec.regions`.
tests/test_m5b_materials.py: section 10, `InViewAtTheWindowsSize` (at 1216x939: the card in view after a pick;
the list's mark; FILLED WITH in view when such a body is selected); `ThroughTheDoors.test_undo_goes_back_through_
the_door` and `test_an_undo_of_a_cure_says_again_what_reading_refused`. This file's repro: 2 F on f9ec13f, 2 OK
after.
