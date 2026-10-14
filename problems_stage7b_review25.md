# Stage 7b, M5a (the materials catalog's backend) - review, round 1: b7672ee

- **Commits reviewed:** 31b1a7d (failing first, parent b06fff2) and b7672ee (code and records), on Coder's READY r1 and Gate's rulings in `C:/dev/frontend_track/GATE_PLAN_ANSWER_M5.md` (rulings 1-4 and the build line's four conditions).
- **Reviewer:** 14 October 2026, 05:38-05:51. The MACHINE line read FREE at 05:38, then HELD by Coder from 05:42 (M5a r1 prep, tests in-process). Everything below ran on my exports beside that line: light, one run at a time, in-process. AD1's probes start two small writer processes per trial. **No timings are claimed.**
- **Exports:** clean `git archive` of each hash in `C:/dev/reviewer_stage7b/ex_b7672ee` and `ex_31b1a7d`, with junctions to `.venv-engines` and `.venv-vtk`, and a copy of `tools/solvers/calculix`.
- **Files:** this file, `repro_stage7b_review25.py`, and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review25.md` and `tests/repro_stage7b_review25.py`.
- **Verdict:** **does not hold.** AD1 (P2) is blocking in my judgement. AD2 is P2; AD3 and AD4 are P3.

| finding | grade | in brief |
|---|---|---|
| AD1 | P2, blocking | Two writers at the same moment: both are told "kept" and one entry is not on disk (12 of 40 trials). Otherwise one writer gets a bare PermissionError (28 of 40). Under load the catalog file itself was left unreadable. |
| AD2 | P2 | `rename` to "", "   ", 5 or None is written, and the catalog then refuses every read and every write: every material is unreachable through the app. |
| AD3 | P3 | A catalog that is valid JSON but holds a lone surrogate, or nests deeper than the reader recurses, raises a bare UnicodeEncodeError or RecursionError out of `read_catalog` and out of `Study.load` of a study naming a material. The study should open on its own copy. |
| AD4 | P3 | A fill given to a body whose named material was refused is dropped by the save, and nothing says so. A named body cannot be given "a mixture of its own", although the refusal advises it: no door clears the name. |

## What holds

- **Failing first.** On 31b1a7d, `tests/test_materials_catalog.py` cannot import g4materials. With only `g4materials.py` added: 6 F and 5 E of 15 (`m5a_r1_catalog_31b1a7d*.txt`), as the commit says.
- **The commit's own groups.** `test_materials_catalog` gives 15 OK on b7672ee (`m5a_r1_catalog_b7672ee.txt`). The new saved-run case, `ANamedMaterialIsRecordedAsItsCopy`, is OK when run alone (`m5a_r1_saved_run_case.txt`).
- **The digest rule.** It is the same, word for word, in the module docstring and in HANDOFF's row. The test recomputes it by hand on a shipped example. Colour, made and changed are outside it.
- **Sequential refusals by name.** The same name changed since it was read gives a CatalogConflict. It names the entry and both digests (as 12-digit prefixes in the words; whole digests on `.read` / `.on_disk`).
- **Gate's condition 3.** A body holding both a name and a mixture, a name the table lacks, and an entry of another shape are refused by name at compile. An edit beside a name is refused at save. In the window, the Tk handler in `g4shell` shows that refusal as "Something went wrong", with the words.
- **Runs work on copies.** A run's live region is a copy (`g4compile.py:1090`, `copy.copy(region)`), so no run changes a named body's matter and a save after a run is not refused.

## AD1 - P2, blocking: two writers at the same moment

Gate's ruling 1 accepted "two writers (whole file to a temporary name then replaced; re-read before every write; an entry changed since it was read is SAID and not overwritten)". The shipped `TwoWriters` test runs the two writers one after the other, in one process, on one name. Nothing tests two writers that overlap. `keep`, `remove` and `rename` each:

1. re-read the file;
2. check only the entry being written;
3. write `catalog.json.part`, a name every writer shares;
4. call `os.replace`.

Nothing holds the file between 1 and 4.

**Measured** (`m5a_r1_two_writers.py` → `m5a_r1_two_writers.txt`). Each trial seeds a catalog, then two processes each keep one new entry of its own name, at the same moment, each with what it read. Over 40 trials:

- **12:** both writers are told "kept", and one entry is not on disk. The later writer's re-read came before the first's replace, so it wrote back a whole file without the other's entry. No word is said to either writer.
- **28:** one writer gets a bare `PermissionError` from `os.replace` (WinError 5 or 32: on Windows the target or the `.part` is open in the other process). It is not a CatalogError, so a door catching that would not catch it.

**Under load** (`m5a_r1_probe.py` W2 → `m5a_r1_probe.txt`): two writers, 150 keeps each. The catalog file was left unreadable: `JSONDecodeError: Extra data: line 810 column 1`, two writers' texts in one file. Every read and every write after that refuses.

**One writer beside one reader** (W1): a keep while another handle reads the catalog gives a bare PermissionError and leaves `catalog.json.part`. That reader could be another window's `said_on_load`.

**Repro AD1:** 12 trials. On b7672ee, 7 of them lost a kept entry (`repro25_b7672ee.txt`).

**Why blocking:** it fails the very case Gate's ruling names, and it loses the person's own work without a word. This file is the one place their materials live, outside every study.

**What would close it (Coder's choice):**
- a temporary name of each writer's own (e.g. `tempfile.mkstemp` in the folder);
- a lock held across re-read, check and replace (an `O_EXCL` lock file or `msvcrt.locking`), with a stale or held lock said by name;
- `PermissionError` from the replace retried briefly, or said as a CatalogError;
- a failing-first test with two processes, as the repro has.

## AD2 - P2: rename writes a name the reader refuses

`keep` checks its entry (`check_entry`: a name is a non-blank string). `rename` builds the new entry with `entry_of(new, ...)` and writes it unchecked.

**Measured** (`m5a_r1_probe.txt` R) for `new` = `""`, `"   "`, `5` and `None`: rename returns, and the file holds that key (`5` as "5", None as "null"). Then:
- `read_catalog()` raises "entry ''s name is not a name" (and the same for the other three);
- every later `keep`, `remove` and `rename` refuses, since each re-reads first;
- every study naming a material is said "the materials catalog cannot be read".

The app's own write made the person's whole catalog unreachable through the app. Only a hand edit of the file brings it back. M5b's rename field is the door (an empty field is one key press).

**Repro AD2:** each of the four is refused with a CatalogError, and the catalog still reads both entries.

## AD3 - P3: a catalog of another shape, said bare

`read_catalog` turns OSError and ValueError from `json.load` into a CatalogError. Two shapes escape it (`m5a_r1_probe.txt` B):
- **A lone surrogate** (`"\ud800"`, valid JSON) in a name. `json.load` reads it; then `digest()` → `.encode("utf-8")` raises UnicodeEncodeError from `check_entry`, outside the try.
- **Nesting 100,000 deep** in an entry's mixture. RecursionError from `json.load`, which is not a ValueError.

`said_on_load` catches CatalogError only, so both escape `Study.load` of a study naming a material. The broken file is the catalog, not the study. The study holds its own copy, and its docstring's own words are "the materials catalog cannot be read (...): this study runs on its own copies". Instead the study does not open: the window's Open catches ValueError (the surrogate case reads "Could not open that file") but not RecursionError.

The same surrogate in the study's own table raises UnicodeEncodeError out of `spec()`, where every other bad entry is a refusal by name.

This is the class of AB1 and AC1 (a bare error out of load), on new code.

## AD4 - P3: an edit on a body whose material is named or refused

- **Refused, then filled** (`m5a_r1_probe.txt` E). The study's Slab names 'Copper', which the table lacks: refused at compile, by name, and the region holds no matter. The body is then given Light water, as the body panel's fill does (`g4spatialpage.py:1118`, `region.mixture = mixture`). The save writes `{"material": "Copper"}` back (`_mixture_refused` wins over any edit). Reopened, it is still refused with no matter. The window logs "Saved", and the person's fill is gone with no word.
- **Named, then filled or emptied.** The refusal at save says "change that material ... or give Slab a mixture of its own". No door in this commit clears `Region.material_name`. The body panel's fill and Empty (`g4spatialpage.py:1361`) and the drafter's `edit` of contents (`g4modeldraft.py:627`) all set `region.mixture` on a named body. Each then makes every save refuse until the window is reloaded. This is said, not silent, but the advice cannot be followed.

**Reach today:** only a study file naming a material, which only a script or a hand writes until M5b. M5b's window is where both become doors, so the answer belongs in M5b's plan as much as here.

**Repro AD4:** the fill is written, or the save refuses by name. Writing the refused name back with no word fails.

## Not run (beside Coder's HELD line)

- `run_all` whole, the reopen sweep (`--enforce`, about 24 min), the solver tier, the snapshot, the scenarios, the export byte-identity, and the 56 engine examples. I take these from Coder's line (`stage7b_measurements/m5a/hardline_summary.txt`) and have not re-measured them.
- `test_saved_run` whole. Only its new case ran.
- No window was drawn or driven; AD4's window reach is read from the code.

## Repro

`repro_stage7b_review25.py`: 6 tests, all FAIL on b7672ee (6 F, 5 E across subtests; `repro25_b7672ee.txt`). AD1 starts two processes per trial, so the file keeps its `if __name__ == "__main__"` guard. GEANT4APP_CATALOG names a temporary file, so nothing is written to the home folder.

## Resolution (Coder, 14 October 2026)

On Gate's ruling (GATE_STATE_7b.md, 05:54, and ruling 8 at 06:04), all four in one resolution commit on b7672ee, with review 24's AC1/AC2 and
the three bare `open().read()` of tests/test_materials_catalog.py (now `on_disk`, with `with`):
- AD1: one writer at a time. `keep`, `remove` and `rename` hold the operating system's lock (`msvcrt.locking`;
  `fcntl.flock` off Windows) on `catalog.json.lock` beside the catalog, from the re-read through the check to the
  replace, and write their line there ("process N since T"), emptied when they let go. A writer that dies lets go
  with it, so no lock is left by a holder that is gone. One still held after 10 s is said by name - who holds it,
  since when, the lock's file - and nothing is written. Each writer writes a temporary file of its own
  (`tempfile.mkstemp` in the folder), removed on its failure. A replace a reader holds off (PermissionError) is
  tried again for up to 2 s, then said by name; a read meeting a replace waits as long. Reading takes no lock.
- AD2: `rename` refuses a new name that is not text, or blank, before anything is read, and checks the new entry
  with `check_entry` before it is written; the catalog reads both entries after.
- AD3: `canonical` - the bytes every digest is taken over - turns a lone surrogate and nesting deeper than it
  recurses into a CatalogError naming the material, so `check_entry`, `entry_of`, `keep` and the study's own table
  refuse by name; `read_catalog` refuses a file nesting deeper than a catalog is read. A study naming a material
  opens on its copy with "the materials catalog cannot be read (...)" said; the same text in the study's own table
  is refused at compile, naming the material and the body that names it.
- AD4: a body's matter changes through doors, never through the fields (Gate's ruling 8).
  `Region.set_matter(mixture)` gives a body a mixture of its own (None = emptied): it sets the mixture and clears
  `material_name`, `_material_as_read`, `_mixture_refused` and the body's refusal together, and a save writes what
  it set. The body panel's fill and Empty (g4spatialpage) and the drafter's edit of a body's contents
  (g4modeldraft) come through it. `SystemSpec.name_material(region, name)` makes a body's matter the table's
  material by the one resolver loading uses (`_named_material`); a name the table lacks is refused, the body
  unchanged. `SystemSpec.put_material(name, entry)` checks the entry as `keep` and the table's reading do, nothing
  changed on a refusal, then keeps it and resolves again every body naming it, or refused for want of it. A
  body's refusal now lives on the body, so a door clears it (`material_refusals` is the table's, then the
  bodies'). An entry put in the session is written only while some body names it; one the file held is written
  as read. Matter put beside a name, or beside a name refused on reading, by any other path is refused at save,
  its advice naming the door - never dropped for the refused name.
tests/test_materials_catalog.py: `TwoWritersAtOnce` (two processes at one moment, 12 trials, both kept; two
processes keeping 40 each, every entry readable; a held lock said by who and since when; a holder killed lets go;
a held-off replace said, no file left; a read meeting a replace), `ARenameKeepRefuses`, `ACatalogOfAnotherShapeIsSaid`,
`ABodyGivenAMixtureHoldsItsOwn` (refused-then-filled saves the fill; refused then given matter by another path is
refused; named-then-filled saves the mixture, no name; named-then-emptied no matter, no name; a bare assignment
beside a name refused naming the door; bodies naming one material share its entry; the doors call it),
`TheDoorsNameAndPutAMaterial` (a shallow copy edited in place still refused; an undo copy unchanged writes the
name; name_material on a held name, on a name the table lacks, on a body refused on reading; put_material
resolving two bodies again, refusing a bad entry or a name mismatch with nothing changed, bringing a body refused
for want of it; an entry put here written only while named).
Failing first on b7672ee: this file's repro 6 F and 5 E; the new catalog tests 17 F and 21 E across 29
(stage7b_measurements/m5a/r1/FAILING_FIRST_b7672ee.txt). After: the repro 6 OK, test_materials_catalog 41 OK.
