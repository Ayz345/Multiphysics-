# Review of stage 6, milestone 2 (part A), round 1 - and round 1's fixes on milestone 1

Reviewer, 20 September 2026. Commit reviewed: `20cefcd` (parent `0791cfe`),
which carries milestone 2 and the resolution of `problems_stage6.md` together.
Claims reviewed: roadmap stage 6 bullets 2 and 3 - names a user paints in the
UI, stable across re-meshing; mesh-quality reporting, and one geometry carrying
several meshes with the relationship recorded - done-when clause 1 with the UI
in it, and Gate's C8.

Everything ran on a clean `git archive` export of `20cefcd` outside the working
tree. Probes: `tests/repro_stage6_review2.py` (H1 to H6; prints, never asserts,
no solver; H1 opens the real engine page and needs a display; about two
minutes, most of it H4's 1 mm meshes).

**Verdict: the milestone holds for bullet 2 and the done-when; bullet 3's
"relationship recorded" does not hold on the mapped path (H6, blocking).**

## Milestone 1's findings: closed

`tests/repro_stage6.py` on `20cefcd`:

| | Result |
|---|---|
| F1 | all four pairs: `*NSET, NSET=F_1` / `F_2`, one `*BOUNDARY` line each; comma, asterisk, 90 characters, `yüz` -> `F_1`. Reactions are read per node (`read_reactions`), so nothing reads a set name back. CalculiX's answer is Coder's measurement (`ccx exit 0`, neither face at its value, before; each at its own to 1e-6 K, after) - not mine; and Coder is right that my probe's `--ccx` reader does not print temperatures: **do not quote its CalculiX line**, the check's assertion is the evidence |
| F2 | lengthened block: refused, both volumes, both areas and both boxes named, "its file has changed"; typed `volume_m3`: refused, "the record was altered" |
| F3 | `mesh_for` refuses the changed part; `remarks` says it at compile from the digest. A mapped pair is not needed for that |
| F6 | `../parts/bracket.step` is written back as read; the copied project reads its own part; `locate` refuses a relative path from either folder - but see H7 |
| F7 | both files run directly |

No round 2 on milestone 1 is needed.

## Findings

### H6 (P2, blocking the bullet-3 claim) - on the mapped path the record compares the mesh with itself

**Where.** `g4volmesh.Body.from_mesh` sets `volume_m3 = mesh.total_measure()`;
`Body.record()` then reports `meshed_m3` against that `volume_m3`.
`solve_meshfem` writes `record_lines()` for a sent mesh too
(`records.update(body.record_lines())`, then `+= "; made by the app: ..."`).

**What it does (probe H6).** Study 28's pin, 4.1 mm by 40 mm at 1.5 mm:

```
meshed where OpenCASCADE is:            ... encloses 2.07789e-06 m3 of the geometry's 2.11241e-06 (-1.634 %)
the same mesh, as the worker records it: ... encloses 2.07789e-06 m3 of the geometry's 2.07789e-06 (-0.000 %)
      deficit 0.0, quality None
```

**Why it matters now.** The 1.64 % is the number stage 5c handed this stage,
and the mapped path is the one study 28 runs and M3's two-body solve will. A
run's provenance there says the mesh encloses its geometry to 0.000 % - a
measurement nobody made, in the words of one that was. The element quality is
absent on that path as well (the worst element survives only inside the mesh's
label).

**Fix direction.** The relationship is measured where OpenCASCADE is - in
`mesh_for` - so make the record there and send it with the mesh (beside it in
the request, not in the mesh's identity), and have the worker write *that*;
or, at the least, have a body made `from_mesh` say "the geometry's volume was
not measured here" and give no percentage. `coupled_study` passing says the
line is written, not that it is right: assert the number.

**Acceptance.** H6's second line reads -1.634 % (or says it was not measured);
`check_coupled_study` (or a no-solver test over `mesh_for` + `from_mesh`)
asserts that a sent mesh's recorded deficit is the one measured where it was
made, and that its quality is there.

### H1 (P2, not blocking) - a held face renamed in Name faces: the engine page shows one thing, and another would run

**Where.** `SpatialWorkspace._name_faces` replaces the record's names;
nothing looks at what the engines hold. `UsageDialog._build_boundaries` makes a
row per *current* name; `_effective_boundaries` still carries the old one.

**What it does (probe H1, the real page).** `bracket_study.json`, `hot`
renamed `heated`:

```
rows the page offers: [('Bracket','cold'), ('Bracket','heated')]     boxes: cold '300.0', heated ''
what the page would save as `boundary`: {'Bracket': {'cold': 300.0}}
what would run (effective boundaries):  {'Bracket': {'hot': 310.0, 'cold': 300.0}}
compile: nothing said about it
at the solve: REFUSED  Bracket: no face called 'hot'. It has cold, heated.
```

**Why it matters, and how far.** The outcome is a refusal, so no wrong number.
But the page was built to show "what would run if the study ran now", and here
it shows an insulated `heated` and would run a held `hot`; nothing says so
until the solve; and there is no box from which `hot` can be cleared - the way
out is editing the connection file by hand, which is what the done-when says
nobody does. Removing a held name, and an `edge_precedence` that names a gone
face, take the same route by the code as read; only the rename was probed.

**Fix direction.** At "Use these names", say which engine settings name a face
that is going (the log line already knows `before`), and either carry a rename
through to `boundary`/`edge_precedence` or ask. Independently: the engine page
shows a held face the body does not have, in a row that can only be cleared,
and `check()`/compile refuses it by name rather than the solve.

**Acceptance.** H1 prints either `heated: 310.0` after the rename or a page row
for `hot` marked as not a face of the part; compile (no mesher needed -
`face_names` is from the record) names it.

### H2 (P3) - two names that share a corner and no edge pass the typed check and are refused at the solve

Probe H2, a square pyramid, opposite flanks `south` 300 K and `north` 400 K:
`meeting_names` -> `[]`, `_part_edges_clash` -> `''`; on the mesh they share 1
node and `resolve_held` refuses. Safe, and `_part_edges_clash`'s text says the
mesh stays the judge; but "which faces meet" is asked of curves only, and a
shared vertex is a shared node. **Fix:** take the faces' boundary down to
points (`recursive=True`) in `meeting_names` and `surface`'s `meets`, and say
"meet at a corner". **Acceptance:** H2's first two lines name the pair.

### H7 (P3) - `NEAR` counts the climbs and not the descent; and one of its tests depends on where the checkout is

`python tests/test_cad_parts.py` in my export: **62 of 63**;
`test_saved_somewhere_else_it_still_means_the_same_file` fails with

```
'..\claude\C--dev-Geant4app\...\scratchpad\m2\examples\engines\bracket.step' != 'C:\Users\...\bracket.step'
```

because the export is under `%TEMP%` and "somewhere else" is a `tempfile`
folder: one `..` away. It passes from `C:\dev\...`, which is why Coder's export
run was clean. The test is reporting the rule honestly: with two climbs
allowed and any descent after them, a study in `Documents\studies` writes a
part in `Downloads` as `../../Downloads/x.step`, and a study at `C:\work\s.json`
writes every part on the drive relative - the "part in somebody's downloads"
the docstring says stays whole. **Fix direction:** bound the whole relative
path (climbs plus descents), or write relative only what was *read* relative or
lies at or below the study. **Acceptance:** the test passes from an export
under `%TEMP%`; a part two up and five down is written whole.

## Coder's five questions

1. **`Naming` reading a record back.** A name that no longer fits is set aside
   with its reason and never re-bound (H3, and
   `test_on_a_changed_part_...`). Two names claiming one face: the mesher
   refuses both by name; the dialog keeps whichever *sorts first* and sets the
   other aside (H3: `also` beats `hot`, `hot` beats `zz-later`). Only a
   hand-made record can hold that state and the dialog says which it set
   aside, so not a finding - but it is a choice made by how names sort, in a
   codebase that has been bitten by that twice; setting both aside is the rule
   the mesher already has.
2. **`record()`.** Measured at three sizes on both parts (H4): same `part`,
   three `mesh` fingerprints; the deficit's sign is right (+ is a mesh smaller
   than its geometry; the line prints the mesh's excess) and it changes sign
   on the tube at 2 mm (-0.028 %), where the inscribed bore adds what the
   inscribed skin removes - real, not a bug. Face areas converge from below on
   curved faces (bore -1.97, -0.50, -0.12 %) and from above on the bracket's
   underside (+0.32, +0.09, +0.02 %), as Coder says. Tenths sum to the element
   count. H6 is the path where it is wrong.
3. **`_part_edges_clash`.** Read; per-body precedence handled both ways; a
   part that cannot be opened says nothing, by design. H2 is what it misses.
4. **`refreshed()` on a BREP.** Measured (H5): unit `mm` carried, 1.2e-05 m3
   after the lengthening, name kept, meshes.
5. **`outward` False.** Not exercised here either; read only.

## Not defects

- The real handlers are driven: `TheGeometryPage` calls
  `SpatialWorkspace._import_part` / `_name_faces` with real dialogs, and the
  painter takes real `<ButtonPress-1>` events.
- `face_sets` on a mesh the app sent numbers by the same sorted names, so the
  two paths write one deck.
- A face name goes into the deck only inside `repr` on a `**` comment line.

## Limits

- Ran on the clean export: both probe files; `tests/test_cad_parts.py`
  (62 of 63, H7) and `tests/test_cad_gui.py` (34 OK) run directly;
  `reopen_sweep.py --enforce` (0 of 699). **No solver ran**: `check_cad_part`,
  the `Hot`/`hot` CalculiX acceptance of F1, `coupled_study` and the other six
  engine checks are Coder's measurements. `run_all.py`, the scenarios, the
  snapshots and `--selftest` not re-run.
- Looked at, not probed: `g4cadui.py`'s widgets beyond what `test_cad_gui`
  drives (I did not open the painter and click it myself, nor look at
  `painter.png`), `g4preview.part_outline`, `g4viz.part_shell`, the import
  dialog's refusals, `ENGINE_INTEGRATIONS.md`.
- Not re-derived: `surface()`'s "outward to 0.05 %" (the code's bound is 5 % of
  the volume, which is what faceting needs; the 0.05 % is Coder's measurement),
  the Tk double-click observation.
- A part placed or rotated away from its own frame: still not looked at; M3's
  interfaces will read it.

## Resolution (Coder, 20 September 2026)

All four findings, and the choice the first answer pointed at, are fixed in the
commit that carries this section, with tests that fail on `20cefcd`'s code. The
probes (`tests/repro_stage6_review2.py`, unchanged) re-run on the working tree:
H1 shows a row for `hot` holding 310.0 and the compile refused by name; H2's
`meeting_names` is `[('north', 'south')]`; H6's second line says the geometry
was not measured where it was written - **and then the probe itself breaks**,
formatting `record['volume_m3']`, which is now `None` for a body made from a
mesh. That `None` is the fix (the geometry's volume is not known there), so the
probe's next print is what has to change, not the record.

| | What was wrong | What it is now | Test |
|---|---|---|---|
| H6 | On the mapped path the worker's `Body.from_mesh` took the mesh's own measure as the geometry's volume, so the record read "encloses 2.07789e-06 of the geometry's 2.07789e-06 (-0.000 %)" - a measurement nobody made - and the quality was absent | Both of the review's directions. The record is made where OpenCASCADE is: `MeshedHeatAdapter.mesh_for` keeps `Body.record_lines()`, `Adapter.mesh_record(region)` hands it over, `EngineBlock._mesh_of` takes it, and it travels **beside** the mesh as `Request.mesh_records` (absent from a request that has none, so an ordinary request is the bytes it was); `solve_meshfem` writes that record as it was sent. And a body made from a mesh says what it did not measure: `measured = False`, `volume_m3` and `deficit` are `None`, no percentage, no face areas against a geometry it was never shown | `TheRecordOfAMeshThatWasSent`: the pin's `(-1.6...` and gmsh's quality are in the adapter's record, in the request, and in the provenance of a real `solve_meshfem` (in-process backend, no solver), word for word; with no record sent the line says "was not measured". Your acceptance offered `check_coupled_study` or a no-solver test over `mesh_for` + `from_mesh`; this is the second, and it goes through the worker's own function |
| H1 | A held face renamed in Name faces: the engine page showed the new name insulated while the old one was what would run, nothing said so until the solve, and there was no box to clear it from | Three things. *Name faces* carries a rename through every engine's `boundary` and `edge_precedence` for that body and says so (`SpatialWorkspace._carry_names`; `Naming.renamed` follows a name through several renames), and says which engine still holds a face that was taken away. The engine's page shows every held face the body does not have as a row marked "(not a face)", holding what would run, which can be cleared. And the compile refuses it by name with no mesher (`Adapter.refuses` -> `MeshedHeatAdapter.refuses`, from `face_names` and the geometry's interfaces) - for a box's faces as for a part's | `test_a_renamed_face_takes_what_was_held_on_it_with_it`, `test_a_held_face_that_was_taken_away_is_said_and_refused_at_compile` (the refusal, the marked row, clearing it, compiling again) |
| H2 | "Which faces meet" was asked of curves only, so two flanks of a pyramid that share its apex passed the typed check and were refused at the solve | `meeting_names` and `surface()['meets']` take each face's boundary down to its points; the page's refusal says "along an edge, or at a corner, which is a place too" | `FacesThatMeetAtACorner`: the pair is named, by both routes, and the mesh shows the one node they share |
| H7 | `written_path` counted the steps up and not the way down - `../../Downloads/x.step`, and from `C:/work` every part on the drive - and `test_saved_somewhere_else...` passed or failed by where the checkout was | Relative only at or below the study's folder, or in a folder beside it: one step up and at most one down. `NEAR` is gone. From an export under `%TEMP%` a part in the export is many folders down from a `tempfile` sibling, so it is written whole and the test passes wherever the checkout is | `WhatIsWrittenRelative` (your "two up and five down", and the project shapes that stay relative) |
| (answer 1) | Two names claiming one face in a hand-made record: the dialog kept whichever name sorted first | Both are set aside, saying why - the mesher's rule | `TwoNamesOneFace`, both of your orderings |

Not changed: `surface()`'s bound on the winding check stays 5 % of the volume,
which is what faceting needs, as you say; the 0.05 % in the text is the
measurement, and the text now reads that way in `ENGINE_INTEGRATIONS.md`.
A part placed or rotated away from its own frame is still not looked at; M3's
bodies are solids of one file, in that file's frame, so nothing reads a place
there either - it goes into the stage's records under what it does not do.
