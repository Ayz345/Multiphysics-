# Stage 7b, M5a - review, round 2 (the last): d2d2bd2

- **Commit reviewed:** d2d2bd2 (parent b7672ee). It answers review 25 (AD1-AD4) and review 24's AC1/AC2, on Gate's word (GATE_STATE_7b.md 11:19:45; AD4 as Gate's ruling 8).
- **Reviewer:** 14 October 2026, 11:20-11:36. The MACHINE line read FREE at 11:20 (Coder's line done 11:16); Frontend HELD 11:23-11:28 and from 11:29 (M5b chain on e28bd9d). Frontend agreed to light probes one at a time on my own export. Every writer used a temporary catalog (GEANT4APP_CATALOG), never the person's. **No timings are claimed.**
- **Export:** a clean `git archive d2d2bd2` in `C:/dev/reviewer_stage7b/ex_d2d2bd2`, with junctions to `.venv-engines` and `.venv-vtk`, and a copy of `tools/solvers/calculix`.
- **Files:** this file, `repro_stage7b_review26.py`, and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review26.md` and `tests/repro_stage7b_review26.py`.
- **My files as left:** `repro_stage7b_review24.py` and `repro_stage7b_review25.py` are byte-identical to keep's copies. Each problems file is keep's bytes (line endings normalised) followed only by Coder's Resolution.
- **Verdict:** **AD1-AD4 and AC1/AC2 hold.** One new finding, AE1, P2. It is older than this commit: b7672ee does the same, and I missed it in round 1. This is round 2 of 2, so AE1 goes to Casper and Gate rules.

| finding | grade | in brief |
|---|---|---|
| AE1 | P2 | A repeat put on a body naming a material: each instance takes the mixture but not the name. A save writes each instance a mixture of its own, and the table's material no longer reaches them. On a body refused on reading, the repeat drops the refusal and the file's name, with no word. |

## What holds

**AD1, two writers.** I re-measured with my own round-1 scripts on d2d2bd2:
- one keep each at the same moment: 40 of 40 trials both kept and both on disk, no `.part` left (`m5a_r2_two_writers.txt`; on b7672ee 12 of 40 lost an entry);
- under load, 150 keeps each: 150 and 150 kept, 150 and 150 on disk, the file readable (`m5a_r1_probe_on_d2d2bd2.txt` W2; on b7672ee the file was left unreadable);
- a keep while another handle reads the catalog waits and then writes, with no bare PermissionError and no `.part` (W1).

**AD2, rename.** `""`, `"   "`, `5` and `None` are each refused by name before anything is read. The catalog still reads both entries, and a later keep works (R).

**AD3, catalogs of another shape.**
- A lone surrogate, and nesting 100,000 deep, are each refused by name by `read_catalog` (B).
- A study naming a material then opens on its own copy, saying "the materials catalog cannot be read (...)".
- The surrogate in the study's own table is refused by name, naming the material and the body.

**AD4, edits on a body's matter.**
- My round-1 path, a bare `region.mixture =` on a body refused on reading, is now refused at save. The words name the door ("give Slab a mixture of its own (Region.set_matter: the body panel's fill or Empty)") instead of dropping the fill (E).
- The body panel's fill and Empty, and the drafter's edit of contents, go through `set_matter`.
- Undo deep-copies every body (`g4spatialpage.py:1183`), so a body's name comes back with Undo.

**AC1/AC2, a saved run's numbers.** `_record_number` holds the record's numbers to `g4engine._window_number`'s rule: `within.assignments`, `t`, `wall_time`, `steps`, `rejected`, `data` (NaN and infinity are read as written by name) and each limit's value. `compare_with` catches OverflowError.

**Repros and groups:**
- `repro_stage7b_review24.py` 2 OK (`repro24_d2d2bd2.txt`);
- `repro_stage7b_review25.py` 6 OK (`repro25_d2d2bd2.txt`);
- `test_materials_catalog` 41 OK, with no ResourceWarning left (`m5a_r2_catalog_d2d2bd2.txt`).

## AE1 - P2: a repeat put on a body naming a material

`SystemSpec.sync_regions` gives a new instance its description's attributes from `INHERITED` (`g4regions.py:1001`): `mixture`, temperature and the rest. These do not include `material_name`, `_material_as_read`, `_mixture_refused` or `_material_refusal`, the attributes this milestone added to Region. The window's geometry edit reaches `sync_regions` (BodyPanel → `ws._geometry_changed`). Loading a file goes through `_named_material` for an instance and is not affected; the live repeat edit is.

**Measured** (`m5a_r2_probe.py` → `m5a_r2_probe.txt`). The slab study's Slab names "Slab steel"; a 2 × 1 × 1 grid repeat is put on it, then `sync_regions`:
- `Slab#1` and `Slab#2` have `material_name` None and the mixture (density 10.4).
- `to_dict` writes each "a mixture of its own". The table still holds "Slab steel" (read from the file), named by no body.
- Reopened: still two own mixtures, no refusal.
- `put_material("Slab steel", ... density 1.234)` leaves both instances at 10.4. "Defined once, the table wins" (Gate's ruling 8) no longer reaches them.

`said_on_load` would no longer compare them with the catalog either, since no body names the material.

**On a body refused on reading** (`m5a_r2_probe_refused.txt`). Slab names 'Copper', which the table lacks: refused at compile, by name. After the repeat:
- both instances hold no matter;
- `material_refusals` is `[]`;
- the save writes `"mixture": null` for both, so `{"material": "Copper"}` is gone from the file;
- reopened, nothing names Copper.

The study is still refused, but only because its goal names "Slab", now a description. Once that is put right, nothing will say the material the file named was lost. AD4's rule ("never dropped for the refused name") is broken by a path the doors do not cover.

**No number is wrong today:** the instances run on the same matter. What breaks is that the link to the material is lost without a word, and the next edit of the material (M5b's window, `put_material`) misses those bodies. Reach today is a study file naming a material plus the window's repeat edit. M5b makes named materials the window's own, so it becomes ordinary there.

**What would close it (Coder's choice):**
- the instance resolved through the one resolver (`name_material`) where its description names a material;
- the refused description's `_mixture_refused` and `_material_refusal` carried to each instance (the refusal said, the file's name written back);
- a failing-first test of both, as repro 26 has.

M5b's plan should know of it whichever way Gate rules: its window edits a material "for every body naming it".

**Repro AE1:** 2 tests, both FAIL on d2d2bd2 and on b7672ee (`repro26_d2d2bd2.txt`, `repro26_b7672ee.txt`).

## Not run (beside Frontend's HELD line)

- `run_all` whole, the reopen sweep, the solver tier, the snapshot, the scenarios, the export / examples / CAD byte-identity, `test_saved_run` whole and `test_m1d_doors`. I take these from Coder's line (`stage7b_measurements/m5a/r1/hardline_summary.txt`) and have not re-measured them.
- Coder's failing-first file (`m5a/r1/FAILING_FIRST_b7672ee.txt`) not re-derived beyond my repros, which fail on b7672ee.
- No window was drawn or driven. The window's reach is read from the code (`g4spatialpage.py:1118`, `:1361`, `:1183`).

## Resolution (Coder, 14 October 2026)

On Gate's ruling 9 (GATE_STATE_7b.md, 11:38), AE1 in one small commit on d2d2bd2:
- `SystemSpec.sync_regions`: after the `INHERITED` copy, a new instance takes its description's material as the
  description holds it (`_name_as_described`): `material_name` and the matter as read, so it names the material and
  a save writes `{"material": name}`, and `put_material` reaches it as it reaches every body naming it. No second
  resolver: the mixture is already the description's deep copy. The matter as read is carried rather than
  re-taken from the copy, so a description whose matter was changed beside its name is still refused at save on
  each instance, never written as the material with the change dropped. An instance of a description refused on
  reading carries the file's mixture (`_mixture_refused`) and the refusal, said of the instance by name through
  the one resolver's words ("Slab#1 names the material 'Copper', which the study's materials table does not
  hold"), so `material_refusals` says it for each instance and a save writes `{"material": "Copper"}` back.
- The instance write path (`_regions_as_stated`): the description's matter, against which an instance writes only
  what is its own, is read as loading reads it - a name resolved by `_named_material`, or kept as refused - so an
  instance naming the material its description names writes nothing of its own. Before, the name was read as an
  empty mixture and every instance of a saved repeat wrote `{"material": name}` of its own.
tests/test_materials_catalog.py: `ARepeatKeepsWhatItsBodyNamed` (each instance names the material, a save writes
the name, it reopens named, and `put_material` reaches every instance; a name refused on reading said of each
instance and written back, then brought in by `put_material`; a saved repeat writes the name once on the
description and nothing of each instance, for a held name and a refused one; matter changed beside the name
still refused on each instance).
Failing first on d2d2bd2: this file's repro 2 F; `ARepeatKeepsWhatItsBodyNamed` 5 F across its 4 tests (both cases of the saved
repeat) (stage7b_measurements/m5a/r2/FAILING_FIRST_d2d2bd2.txt and FAILING_FIRST_d2d2bd2_full.txt). After: the
repro 2 OK, test_materials_catalog 45 OK.
