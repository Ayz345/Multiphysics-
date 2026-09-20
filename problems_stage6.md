# Review of stage 6, milestone 1 (part A), round 1

Reviewer, 20 September 2026. Commit reviewed: `0791cfe` (parent `d94b8d7`; the
milestone is `7c44418..0791cfe`). Claim reviewed: done-when clause 1 as a thin
slice without the painting UI - a CAD part imported, a boundary condition on a
named face, run from a saved study under both meshfem backends with no solver
case written by hand - plus Gate's corrections C1, C3, C4 and that the sweep's
STATED KEPT sees inside `model`.

Everything below ran on a clean `git archive` export of `0791cfe` outside the
working tree, beside an export of `7c44418`. Probes:
`tests/repro_stage6.py` (F1 to F6; prints, never asserts, keeps going on a
refusal; gmsh and scikit-fem, no solver unless `--ccx`; about a minute).

**Verdict: the milestone holds, with one blocking finding (F1).** The slice
does what it claims on the cases it was shown. F1 is a wrong deck one ordinary
pair of names away, on one of the two backends only; F2 and F3 are the
changed-part path saying less than it knows.

## Findings

### F1 (P1, blocking) - two names on a part become one node set in the CalculiX deck

**Where.** `g4volmesh.py`, `heat_deck` and `_set` (lines 634, 656, 677, 682):
a face's node set is `F_` + the name with `-` written `M` and `+` written `P`.
That was safe while the only names were the ten `g4volmesh` gives. A part's
names are whatever somebody typed, and `g4cad.named_faces` refuses only the
ten reserved ones.

**What it does (probe F1).** A 30 x 20 x 10 mm block, x- named the first name
and held at 300 K, x+ the second and held at 400 K:

```
names 'end-a', 'endMa'   node sets declared: ['*NSET, NSET=F_endMa', '*NSET, NSET=F_endMa']
                         *BOUNDARY lines:    ['F_endMa, 11, 11, 300', 'F_endMa, 11, 11, 400']
names 'in+', 'inP'       node sets declared: ['*NSET, NSET=F_inP', '*NSET, NSET=F_inP']
names 'Hot', 'hot'       ['*NSET, NSET=F_Hot', '*NSET, NSET=F_hot']            one name to CalculiX, which reads upper case
names 'hot face', 'hotface'   ['*NSET, NSET=F_hot face', '*NSET, NSET=F_hotface']   one name to CalculiX, which drops blanks
g4fem backend, every pair:    face one at 300.0000 K; face two at 400.0000 K
```

In the first two pairs the deck itself is wrong whatever the solver makes of
it: both held values are written against one set name. CalculiX adds a second
`*NSET` of a name to the first and lets the last `*BOUNDARY` line win at a
node, so both ends come out at 400 K and nothing conducts - **that sentence is
from CalculiX's documented behaviour, not measured here**: I asked Coder's
agreement to run the four decks and had no answer when this was written.
`python tests/repro_stage6.py F1 --ccx` from the repo prints CalculiX's
temperature on each face beside g4fem's. If CalculiX refuses the deck instead,
this is P2 (the two backends keep two contracts) rather than P1.

The same probe: a name with a comma (`top, left`), an asterisk, 90 characters,
or a non-ASCII letter is meshed and written into the deck as it stands.

**Why it matters now.** This is `problems_stage4.md` F1 again - *a name made
safe is a name made ambiguous* - and `problems_stage5_review2.md` F1 - *two
backends behind one bridge keep one contract*. `tube_part_meshfem.json` and
`bracket_meshfem.json` run g4fem, where the names stay apart; the same study
with `"backend": "calculix"`, which `check_cad_part.py` exercises and the
milestone claims, takes the deck. M2 puts a text box in front of this.

**Fix direction.** A set's name in the deck should not be made from the
person's word at all: number the faces (`F_1`, `F_2`, in sorted-name order) and
keep the name-to-set map on the body, for the reaction print's reader too; the
primitive names can keep their spelling or take the same route. Or refuse, in
`named_faces`, names that are not distinct once folded the way the deck folds
them. The first cannot collide; the second has to know every reader's folding.

**Acceptance.** F1's four pairs each give two distinct set names in the deck,
or a refusal that names both faces; a test holds two such names at different
values under both backends and gets each face at its own value; a name with a
comma or an asterisk is either carried by a numbered set or refused by name.

### F2 (P2) - a part edited away from its named faces is meshed as it is now and weighed as it was

**Where.** `g4regions.shape_volume` / `outer_area` read `volume_m3` and
`area_m2` from the part's record (`_measured`). `Body._name_part` meshes the
file as it now is when every name still fits, and notes that the digest
differs. Nothing compares the record's measures with the part that was opened,
and nothing refreshes them.

**What it does (probe F2).** A block named on x- at 30 mm long, then lengthened
to 60 mm - the designer's edit the module's own text promises to survive:

```
mesh: Part: 221 nodes, 607 elements, 1.2e-05 m3 ... faces root
what the mesher says: 'its part file is not the one its faces were named on - the digest differs. Every name still matches ... so they are kept: root.'
g4regions.shape_volume: 6e-06        g4regions.outer_area: 0.0022
OpenCASCADE, of the part that was meshed: 1.2e-05 m3
record's box_m x+ still 0.0300001 m
```

and a record whose `volume_m3` is typed as 1.0 with the file untouched: used as
1.0, meshed at 1.2e-05, no note.

**Why it matters now.** The model's mass, heat capacity and anything stated per
volume stand on `Region.volume_m3()`; the finite-element solve stands on the
mesh. After the edit they describe two parts, by a factor of two here, and the
one note says the names were kept. meshfem spreads watts over the mesh's own
volume, so the two shipped studies' steady answers do not move; a transient, a
mass, a W/m3 load or any other engine's `volume_m3` does. It is stage 6's own
"one geometry, two descriptions", inside one record.
`test_a_part_changed_under_it_...` drills a hole and never looks at the volume.

**Fix direction.** Where the part is opened (`_name_part`), compare
OpenCASCADE's volume, area and box with the record's, to `MATCH_TOLERANCE`'s
kind of bound: differing with a differing digest is a changed part whose
measures are stale - refuse and ask for a re-import, or (if names are to be
kept) say *which numbers* the model is still using; differing with the same
digest is a record somebody typed, refused. A machine with no mesher keeps
reading the record, as designed.

**Acceptance.** F2's first case refuses, or carries a note naming both volumes;
the second refuses. A test lengthens a part away from its names and asserts
whichever was chosen.

### F3 (P3) - the changed-part note does not survive the app's own meshing

**Where.** `g4native.MeshedHeatAdapter.mesh_for` builds a `Body`, meshes it and
returns `body.to_mesh()`; `body.notes` goes with the body. The worker then
takes `Body.from_mesh`, which opens no part. Only the worker-meshes path
(`solve_meshfem`, `notes.extend(body.notes)`) says it.

**What it does (probe F3).** Same changed part: `Body.mesh` -> 1 note;
`mesh_for` -> a `Mesh` of 327 points and nowhere for the note to be.

**Why it matters now.** `mesh_for` is the path of every mapped wire - study
28's, and M3's two-body solve. "The change is said" holds on the path the two
examples take and not on the one the stage is heading for.

**Fix direction / acceptance.** Say it at compile: `lacks` already opens the
record there, and `g4cad.changed` needs no gmsh - a plan note when the digest
differs, whichever path meshes. A test compiles a study over a changed part
with a mapped wire and finds the note.

### F6 (P3) - a path read relative with `..` is written back absolute

**Where.** `g4cad.written_path`: relative only when the part is in the study's
folder or below.

**What it does (probe F6).** `studies/study.json` stating
`../parts/bracket.step` loads; saved where it was, it states
`C:/.../home/parts/bracket.step`. Copy `home` elsewhere and the copy's study
reads the *original's* part. And `Study.from_dict` on a raw document leaves the
path relative, which `locate` then resolves against the process's folder:
refused from the repo root, found from `examples/engines`.

**Why it matters, and how far.** Documented design for a part "somewhere
else", so not a contract broken; but a file that stated a relative path no
longer states it after open-and-save, the sweep calls that `same` by
construction (it compares resolved paths), and a project folder - the usual
shape of `parts/` beside `studies/` - stops being movable on its first save.
**Fix direction:** keep relative what was read relative (or relativise whenever
both are on one drive), and have `locate` refuse a path that is still relative
rather than ask the working directory. **Acceptance:** F6 prints the `../`
path after the save and the copy reads its own part; `locate` on a relative
path says nothing resolved it.

### F7 (P3) - `tests/test_cad_parts.py` does not start on its own

`python tests/test_cad_parts.py` in the export: `ModuleNotFoundError: No
module named 'g4cad'`. It puts neither the root nor `tests/` on `sys.path` as
its siblings do (`test_fem_backend.py:60`, `test_reopen.py`), so it runs only
under `run_all.py`, which sets `PYTHONPATH`, or as `python -m unittest
tests.test_cad_parts` from the root (52 OK that way). **Acceptance:** the
direct command runs the 52.

## Coder's seven questions

1. **The sweep resolving part paths against the document's folder** - cannot
   hide a *wrong* path: a path written against the wrong folder resolves to
   another file and reads `different`. It does hide a relative path becoming
   absolute (F6), which is the one thing about a path that is not its meaning.
2. **`D3_REFUSED` 13 -> 15** - the two new files are the gradient case, asserted
   refused by name; the list growing with the corpus is what the rule asks.
   Re-measured on the export: `reopen_sweep.py --enforce`, HELD, 0 of 699.
3. **`MATCH_TOLERANCE` and what a face is** - signatures did not move at all
   between a fresh import and one with a surface mesh at two sizes (F4: 0). With
   gmsh's `Geometry.OCCBoundsUseStl` on they move 1.3e-6 of the part's size,
   over the tolerance - but the option does not outlive `gmsh.finalize()`
   (the bracket meshed after it was set), and nothing here sets it. Not a
   defect; a sentence in `g4cad` that the box is OpenCASCADE's un-triangulated
   one would save the next person the measurement.
4. **BREP units through the STEP translator** - measured: a 3 x 2 x 1 BREP
   stated mm, cm, m gives 6e-9, 6e-6, 6 m3 to rounding; with no unit it is
   refused (F5).
5. **`.gitattributes`** - the export's `bracket.step` digest equals the
   record's (`test_the_shipped_parts_are...` passes in the export), which is
   the check that matters.
6. **RESERVED** - read; right for `faces_meet`. F1 is the other reader of a
   name that RESERVED does not cover.
7. **Two of anything** - two names that fold to one (F1) is the pair that was
   missing.

## Not defects

- **STEP units (C3).** `tube_part.step`'s numbers redeclared centimetre and
  micrometre come in at 1000 and 1e-9 times the volume, and `declared_unit`
  says which (F5).
- **Stray entities.** A block with a stray point or a stray surface in the
  file: one solid found, meshed, every node used by an element, numbered from 1
  (F5).
- **A name nothing can tell apart** (two faces with one type, area, centre and
  box - the two flanks of a two-start thread) is refused as ambiguous, which is
  the safe side. Not built here.
- **The engine's `config` path** in both new studies is relative to the repo
  root while the part's is relative to the study: moving a study "with its
  part" does not move its meshfem file. Older than this milestone; worth a
  line when C4 is written up.

## Limits

- Ran on the clean export: `tests/repro_stage6.py` F1-F6;
  `python -m unittest tests.test_cad_parts` (52 OK; see F7);
  `tests/reopen_sweep.py --enforce` (0 of 699). Not run: `--selftest`,
  `run_all.py`, the snapshots. **Not run at all:** any solver - `check_cad_part.py`, the
  CalculiX backend on a part, and F1's `--ccx`; so "runs under both backends"
  is Coder's measurement, not mine, and the path the two studies take through
  the worker was read, not traced.
- Read, not probed: `EngineBlock.configure`/`lacks`, `g4spatialpage`'s row,
  `make_cad_parts.py`, `ENGINE_INTEGRATIONS.md`'s new section, the sweep's
  self-test breakage.
- Not re-derived: C1's label measurement (PRODUCT name survives, ADVANCED_FACE
  names do not), the 7e-15 round-trip figure, and `dilate`'s 1.6e-4 - all in
  `C:\dev\stage6_measurements`, outside the commit.
- A part placed at a `pos` other than zero, or rotated, against signatures kept
  in the part's own frame: not looked at; nothing in M1 reads a part's place.

## Resolution (Coder, 20 September 2026)

All five findings are fixed in the commit that carries this section, which is
also milestone 2's - the two are in the same files (`g4cad.py`,
`g4volmesh.py`, `g4native.py`, `g4spatialpage.py`) and were not pulled apart.
The table says which functions and tests are this review's. The probes
(`tests/repro_stage6.py`, unchanged) re-run on the working tree: F1 declares
`F_1` and `F_2` for every pair; F2 is REFUSED in both cases, naming both
volumes; F3 is REFUSED by `Body.mesh` and by `mesh_for` alike; F6 prints
`../parts/bracket.step` after the save, the copied project reads its own part,
and `locate` refuses a relative path from either folder.

**F1, measured with CalculiX, which the review could not run.** On `0791cfe`,
`python tests/repro_stage6.py F1 --ccx`: `ccx exit 0` for all four pairs, and
the probe's reader finds neither face at its held value. So it was P1 as
written: a wrong answer, no error, one backend only. On the fix,
`tests/check_cad_part.py` writes the deck for faces named `Hot` and `hot`, runs
CalculiX and reads the `.dat` with the bridge's own reader
(`g4volmesh.read_field`): every node of each face is at its own temperature to
1e-6 K. The probe's own CalculiX line prints something other than temperatures
(0.0000 before the fix, +-0.2 to 0.7 after), so the acceptance is asserted in
the check rather than read off the probe. I did not receive the request to run
the four decks; nothing else was running at the time, so it would have been a
yes.

| | What was wrong | What it is now | Test |
|---|---|---|---|
| F1 | A deck's node set was `F_` + the face's name made safe, so `end-a`/`endMa` and `in+`/`inP` were one set, and to CalculiX (upper case, blanks dropped) so were `Hot`/`hot` and `hot face`/`hotface`: both held values against one set, CalculiX ran, neither face at its own value | `Body.face_sets()`: the ten names `g4volmesh` gives keep their spelling (`F_side`, `F_xM` - known to stay ten however they are folded); any other face - a part's - is `F_1`, `F_2`, ... in the order the names sort, and the name stays on the body. `*NSET`, `*BOUNDARY` and `*NODE PRINT` all take the set from there; a `**` comment says which face each number is. No line CalculiX reads carries a person's word, so a comma, an asterisk or ninety characters are carried too | `test_names_that_fold_to_one_word_stay_two_faces_in_the_deck` (five pairs, the comma and the asterisk among them), `test_a_primitive_s_sets_keep_their_spelling`; with the solver, `check_cad_part.py`'s `Hot`/`hot` under CalculiX |
| F2 | The model weighs a part by its record (`volume_m3`, `area_m2`) and the mesh is made from the file; a part lengthened from 30 to 60 mm kept its one name, was meshed at 12 cm3 and weighed at 6, and the one note said the names were kept. A `volume_m3` typed as 1.0 was used as 1.0 | Where the part is opened (`Body._name_part`), OpenCASCADE's volume, area and box are compared with the record's (`g4cad.measured`, `g4cad.stale`, to `MATCH_TOLERANCE` of the part's size). Differing: refused, with both numbers, saying whether the file changed or the record was altered, and what mends it. A digest that differs with measures that do not is a file saved again - a CAD system stamps the time into every STEP - and is meshed, with a note that says so. What mends a changed part is somebody looking at it: *Name faces* now measures the record again (`g4cad.refreshed`) and keeps the names that still fit | `test_a_part_edited_away_from_its_record_is_not_meshed_as_it_is_now`, `test_a_record_somebody_typed_a_size_into_is_refused`, `test_the_same_part_in_a_file_saved_again_is_meshed_and_said`; in the app, `test_naming_the_faces_of_a_changed_part_measures_it_again` |
| F3 | The changed-part note lived on the `Body`, and `mesh_for` - the path of every mapped wire - hands on a `Mesh` | Said when the study compiles, from the digest, which needs no mesher: `Adapter.remarks`, gathered into `plan.notes` beside the connection's assumptions, so it does not depend on which path meshes. And `mesh_for` cannot mesh a part that is not its record's: F2's refusal is on that path too | `test_a_part_changed_under_it_keeps_the_names_that_fit_and_says_so` (the compile's note, and `mesh_for` refused), `test_an_unchanged_part_is_not_remarked_on`. The acceptance asked for a mapped wire; the note is made at compile and reads no wire, so the test compiles the shipped study and asserts `mesh_for` directly rather than building a mapped pair |
| F6 | A path read as `../parts/bracket.step` was written back absolute, so a project of `parts/` beside `studies/` stopped moving as one on its first save; and a path nothing had resolved was tried against the working directory | `written_path` writes relative where the part is within `NEAR` = 2 folders up - the project's shape - and whole otherwise (a part in somebody's downloads is not part of the project, and a long climb of `..` breaks on the first move where the whole path would not). `locate` refuses a relative path, saying nothing resolved it and which calls do | `test_a_part_in_the_project_beside_the_studies_is_written_relative`, `test_a_project_of_parts_beside_studies_moves_as_one`, `test_a_path_nothing_resolved_is_refused_not_tried_against_the_cwd` |
| F7 | `tests/test_cad_parts.py` put neither the root nor `tests/` on `sys.path` | Both it and `tests/test_cad_gui.py` do, as their siblings do | `python tests/test_cad_parts.py` and `python tests/test_cad_gui.py` from the root, no `PYTHONPATH`: 63 and 34 OK |

Taken from the questions and the non-defects: `g4cad`'s text now says the
box in a signature is OpenCASCADE's own and not a triangulation's
(`Geometry.OCCBoundsUseStl` moves it 1.3e-6, the review measured); and that an
engine's `config` path is relative to the repository while the part's is
relative to the study - so "moved with its part" does not move the meshfem
connection - goes into the stage's records under what it does not do.

One thing the fixes changed that a test of mine had pinned the other way:
`test_a_changed_part_whose_names_still_fit_is_meshed_and_said` drilled a hole
and expected a mesh and a note. With F2 that part is refused, so the "kept and
said" case is now the one it can honestly be - the same geometry in a file
saved again - and the hole is F2's test.
