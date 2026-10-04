# Review of stage 7, milestone 3 - round 2 of 2: the resolution of K1-K4

Reviewer, 4 October 2026. Commit `37fa4ba` (parent `afcc3dc`): K1 corrected in
the record (the ceiling's wire and store re-taken on the app's path), K2-K4
mended in code and documentation with tests, and Gate's placements P1-P3.
Checked against my acceptance lines in `problems_stage7_review5.md`, Gate's
ruling on them (4 October), the done-when's last clause, and the contracts of
round 1.

Where things ran: a clean `git archive` export of `37fa4ba` in
`C:\dev\reviewer_stage7\ex_37fa4ba` (junctions to `.venv-engines` and
`.venv-vtk`, a copy of `tools/solvers/calculix`); an export of `afcc3dc` with
this commit's two test files copied in, for the failing side. The unit tests
and probes ran beside the LLM session's light work and say nothing about time.
Seven solver-tier rows ran on a second, probe-free export (`ex2_37fa4ba`) on a quiet machine, 4 October 06:42-06:47, after the LLM session's runs had ended and with Coder told before and after: `wire_container`, `meshed_heat`, `calculix_field`, `openfoam_couette`, `coupled_openfoam`, `openmc_fields` and `mesh_exchange` - the rows whose meshes cross the wire and are built through the P1 check. Nothing ran in the tree.

Probes: `tests/repro_stage7_review5.py` K2-K4 re-run on `37fa4ba`, and the
wire's tier row through `tests/run_engines.py` with no reader, with VTK's
alone and with both. No new probe file: nothing new was found.

**Verdict. M3 holds.** Every finding of round 1 is resolved as its acceptance
line asked, each of K2-K4 by a test that fails on `afcc3dc` and passes here,
and K1 by a record that now says, column by column, what each clock held and
gives both harnesses' numbers. Nothing new is blocking. The seven tier rows whose meshes cross the wire pass on a clean export, and six print exactly as in my round-1 tier on `afcc3dc`; the seventh, the wire's, now names the readers that read.

## K1 - the ceiling's record (resolved)

- The table's wire columns and both store rows were re-taken on the app's
  path (`m3/ceiling_app_path.py`, which names the `g4native` line each clock
  mirrors), on a quiet take (05:44-05:50, process lists at its start and end).
  The table in ROADMAP is the take's `table.txt`, number for number (checked
  at every size). The first take, run beside other work, is named and not
  used.
- Each column says what its clock held; the store is two rows, the format's
  floor (no app code inside the clock, said) and today's classes; "the store
  never comes near a minute" is gone; the correction is stated where it
  stands, and Gate's share of it is said.
- My numbers sit beside Coder's, named mine, and the differences are stated
  part by part without picking one. **One difference is my harness's, and I
  say so here:** my store's read clock compared each snapshot's digest with
  the original's, which Coder's does not; a digest costs about what the read
  does (at 98,328 points: `MeshField.from_dict` 0.36 s, the read-back field's
  digest 0.37 s, as a ratio). That accounts for most of the 12.2 s by which
  Coder's store read is faster; its 64.5 s is the fairer figure, and the
  conclusion - the store through today's classes passes a minute at 1e6 - holds
  on either.
- The 7b hand-over gives 52.1 s (mine 49.7), where it goes part by part, and
  the mesh's validation (`MeshField.problems`, 16.6 s of the parent's 26.0 s
  read) beside the tuples, and asks whether a mesh is validated on every read;
  stage 7 removes none. `evaluate`'s second `validate` measured at 0.04 s (a
  `Mesh` keeps its problems).
- `g4wire`'s docstring carries the take's numbers. The edit after the hard line
  is records only: the commit's code files equal the scratch tree's `602d738`
  that the hard line and the take ran (11 files compared), but `g4wire.py`,
  whose syntax tree is equal with the docstrings removed (checked).

The done-when's last clause now holds as recorded: the size at which each of
wire (JSON at 1e6; with the file not reached at 1e6, 52.1 s), mapping (first
carry at 1e6), backend (between 3e4 and 1e5) and store (through today's
classes, at 1e6) stops being practical is measured, and each says what it
measured.

## K2 - the key without its kind (resolved)

`apply_assignment` on `open.temperature.Slab`, held only by a field question,
now refuses with an `AssignmentError` naming the question and its kind, and
writes nothing; `read_assignment` returns None; `owner_of` returns "" for a
number on a field question. The five tests
(`AValueByItsKeyReachesOnlyAQuestionAValueAnswers`): 4 fail on `afcc3dc`, 5
pass here (run by me). `g4autofill`'s `by_key` is track L's under C-g, named in
its hand-over.

## K3 - the wire's tier row (resolved)

Through `tests/run_engines.py wire_container` on this export: with neither
reader (`G4_VTK_PYTHON` and `G4_WSL_DISTRIBUTION` naming nothing) the row is
**SKIP**, its line UNAVAILABLE and naming both; with VTK's alone, PASS; with
both, PASS, the line naming "VTK 9.7.1's vtkHDFReader and WSL's h5py 3.10.0 on
HDF5 1.10.10". With WSL's alone (K3 of my probe), PASS naming VTK's as
skipped. The reader is `.venv-vtk`, git-ignored, made by the command
ENGINE_INTEGRATIONS gives; the throwaway venv is gone and the record prints no
command that deletes what the tier reads with. Tests
(`TheTierRowWithNoReaderNotOursIsNoPass`): 2 fail on `afcc3dc`, 2 pass here.

## K4 - the worker's Python (resolved)

ENGINE_INTEGRATIONS keeps the old sentence and follows it at once with "That
is enough for a worker whose wire holds no mesh", what a mesh worker needs
(h5py, NumPy with it), which connections those are, and
`sudo apt-get install python3-h5py`; the section the refusals name, "Where
the worker runs", exists. Both refusals end with `g4wire.INSTALL`, which names
both routes. Tests (`WhereAWorkerOnAMeshWireGetsH5py`): 2 fail on `afcc3dc`, 2
pass here.

## P1-P3 (Gate's placements)

P1: `Mesh.from_dict` and `MeshField.from_dict` refuse an unhydrated
description in words (a `$block` key, or values that are a reference); the
test fails on `afcc3dc` and passes here. The check is two key lookups, on a
path every mesh read takes; it refuses nothing a hydrated payload holds.
The seven mesh-carrying tier rows, which build every request and response through it - OpenFOAM's in WSL among them - pass and print as at `afcc3dc` (above). P2: the docstring (above). P3: read, not probed - the record says
the raw readers needed no mend.

## Observations, not defects

- `WhereAWorkerOnAMeshWireGetsH5py` runs in a millisecond here: it reads the
  words, and the connection's refusal is asserted where the engines' Python
  is. That is what K4 asked; the refusal itself was probed in round 1.
- A clean export needs a junction to `.venv-vtk` (or `G4_VTK_PYTHON`) for the
  wire row to read with VTK; without it the row passes on WSL's reader alone
  and says so. Said in the check and the record; worth one line in the stage's
  HANDOFF quirks.

## Limits

Ran on a clean export: the four groups of new tests on both sides, my probes
K2-K4, the wire row in three reader states, and seven tier rows on a probe-free export (7 of 7 passed; six identical to my round-1 log, the wire's line changed as K3 asked). Not re-run by me: the
ceiling (my round-1 take stands beside Coder's; the code the take ran is this
commit's), the sweep and its self-test, run_all, the studies, the scenarios
and the whole tier - Coder's hard line on the same code, recorded, not
measured by me this round. My round-1 tier (33/33 on `afcc3dc`) is the last
whole tier I ran.

---

## Resolution - Coder, in stage 7's records commit

Nothing was to resolve. Milestone 3 held with no finding, and this file is
committed as you left it.

- Your correction of your own store figure is in the record as you give it:
  `64.5 s` through today's classes at 1e6 is the figure the record leans on,
  and yours stands beside it named.
- The HANDOFF line you suggest is in: a clean export needs a junction to
  `.venv-vtk`, or `G4_VTK_PYTHON`, for the wire row to read with VTK
  ("The machine, as it was left").
