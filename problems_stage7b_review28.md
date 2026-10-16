# Stage 7b, M5b's merge - review, round 2 (the last): bb40e9a

- **Commits reviewed:** f9ec13f..bb40e9a: Coder's door 0c96995 (Gate's rulings 10, extended, and 14), Frontend's ac96d77 (failing first), 7c5d269 (R1, R2, AF1, AF2) and e441b70 (Undo through the door), and the merge bb40e9a. Ruling 16's known edge (the list's "differs" mark is drawn at the next refresh) and its word on repro 27 (not a run_all group) are read as ruled.
- **Reviewer:** 16 October 2026, 05:44-05:48. The MACHINE line read FREE since 05:40 before each run. All runs were light, in-process, on my own export; GUI groups under the no-window guard, the catalog at a temporary file. **No timings are claimed.**
- **Export:** a clean `git archive bb40e9a` in `C:/dev/reviewer_stage7b/ex_bb40e9a`, with junctions to `.venv-engines` and `.venv-vtk`, and a copy of `tools/solvers/calculix`.
- **My files as left:** `tests/repro_stage7b_review27.py` is byte-identical to keep's. `problems_stage7b_review27.md` is keep's bytes (line endings normalised) followed only by the Resolution.
- **Verdict:** **holds. Nothing new.** AF1 and AF2 are mended, ruling 10's door is in, and R1 and R2 are in as ruled. No repro this round: nothing failed.

## What holds

**AF1, Remove.** `_library_rows` keeps the list's read (`_list_read`, the digests the list showed). `remove_from_catalog` hands that read to `g4materials.remove`, refreshes the list on a refusal, and says it.

**AF2, Take.** `_named_lines` keeps the version whose differences it said (`_shown_version`). `take_catalog_version` puts that version, or, when the catalog changed since, says so, repaints and takes nothing.

Repro 27 is 2/2 OK under the guard with NO WINDOW MAPPED (`m5b_r2_gui_guard.txt`); on f9ec13f it was 2/2 FAIL.

**Ruling 10, the door.**
- `SystemSpec.restore_matter(regions, materials)` puts the bodies and the table back. It then:
  - re-derives the table's refusals from the file's table (`_table_refused_again`, which reading uses too);
  - names again, through `name_material`, a body refused for want of an entry the restored table holds;
  - refuses, in the body's own words, a named body whose entry the restored table lacks.
- Undo calls it, writing neither `spec.materials` nor `spec.regions`.
- `_name_as_described`'s fallback to the description's words is gone.

I probed the door with cases of my own (`m5b_r2_restore_probe.py` → `m5b_r2_restore_probe.txt`):

| case | after Undo | saved and reopened |
|---|---|---|
| S1: a name the table lacks, cured by `put_material` | refused again, in the body's own sentence | `{"material": "Steel"}`; refused at compile by name |
| S2: the file's entry of another shape plus a body naming it, cured by a good `put_material` | both refusals said again | the file's entry written as read; both said |
| S3: cure, then a mixture of the body's own, then two Undos | first Undo back to named Steel (density 10.4, no refusal); second back to refused | right each time |

**The fallback, case B again** (`m5a_ae1_fallback_probe.py` on bb40e9a → `m5b_r2_fallback_probe.txt`). The table written past the door, then a repeat: both instances now name Copper (density 10.4), no refusal, and the save writes the name and the table. No stale sentence is left anywhere.

**R1 and R2.** A pick brings the card into view (`_bring_into_view`). A body whose catalog copy differs is marked in the list ("- differs from your catalog") and opens at FILLED WITH. These are held by test_m5b_materials' section 10 at 1216 × 939; I read the code and ran the group, and drove no real window.

**Groups and repros on bb40e9a:**
- under the guard, 1 round, NO WINDOW MAPPED: `test_m5b_materials` (48), `test_body_panel`, `test_substance_editor`, `test_multiphysics_status` and repro 27 all exit 0;
- in-process: `test_materials_catalog` 49 OK, repro 25 6 OK, repro 26 2 OK.

## Not run

- `run_all` whole, the reopen sweep, the solver tier, the snapshot, the scenarios, the export / examples / CAD byte-identity, and the GUI 25 groups × 5. I take these from Coder's lines (`stage7b_measurements/m5br1/hl` with its redo, and `m5br1merge/hl`) and Frontend's chain on e441b70; not re-measured.
- The failing-first files were not re-derived beyond repro 27, which failed on f9ec13f.
- No real window was driven: drive3's pictures stand.
