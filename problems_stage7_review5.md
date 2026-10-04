# Review of stage 7, milestone 3 - round 1 of 2: fields at a size that matters

Reviewer, 3-4 October 2026. Commit `afcc3dc` (parent `abb8cd5`): a mesh's
arrays cross to an engine's worker and back in one VTKHDF file beside the
JSON (`g4wire`), named with its sha256 and refused by name when it is wrong;
the ceiling measured for the wire, the mapping, `g4fem` and the store; a saved
run deferred to 7b; and N2, the answer on a field question that was carried
by its key, mended from outside the rounds. Checked against ROADMAP "Stage 7"
(its done-when and the milestone-3 record), Gate's C7/C8 rulings and the scope
it set, Gate's asks for this round ((3) an independent reader, (4) the ceiling
re-derived, (6) where the demonstration did not go, and N2's), and the
contracts of my earlier rounds.

Where things ran: a clean `git archive` export of `afcc3dc` in
`C:\dev\reviewer_stage7\ex_afcc3dc` for the probes, and a second, probe-free
one in `ex2_afcc3dc` for the solver tier, each with a junction to
`.venv-engines` and a copy of `tools/solvers/calculix`; the existing export of
`abb8cd5` for the parent's side. The probes ran in the base Python and the
engines' Python, beside other sessions' work, and say nothing about time. The
ceiling and the tier ran on a QUIET machine, 4 October 00:24 - 01:32,
after Coder's serial and parallel run_all and Frontend's runs had ended, with
Coder told before and after; nothing else of any session ran (checked at the
start: no python beyond one idle process from 20:32, Ollama idle; the LLM
session waited for my "done"). Nothing ran in the tree.

Probes: `tests/repro_stage7_review5.py` (K1-K4). They print and never assert.
The quiet-machine harness is my own (`r5_ceiling.py`, kept with its output in
`C:\dev\reviewer_stage7\keep\`); its input meshes are the gmsh boxes Coder
cached as `.npz` (the counts printed match the record's: 9,619 / 27,435 /
98,328 / 1,007,276 points).

**Verdict. M3 does not hold, on one blocking finding, and that finding is in
the record, not the code.** The code does what the milestone says. The wire's
file is read bit for bit by readers that are not ours - VTK's own
`vtkHDFReader`, plain h5py 3.16 on HDF5 2.0.0, and WSL's h5py 3.10 on HDF5
1.10.10 - on my own payload (two meshes, a point field, a three-component cell
field, named faces and facets) and on the tier's own files - an OpenFOAM response the WSL worker wrote on HDF5 1.10.10 (40 face points, the mass flow) read by VTK and by HDF5 2.0.0, and the run's largest request, OpenMC's (7,975 points, 30,714 tets, a temperature field, three named faces), read by VTK and by HDF5 1.10.10. Every wrong file I planted is
refused by name: one byte changed, the file missing, its digest or its key
dropped, a count that does not match, an array outside VTK's group; a
`../` in the file's name takes its basename. N2 holds on every case Gate
asked for, and on the parent each of those cases emptied Slab's domains ("What
I checked", below). `g4fem`'s solve is the first wall where the record says (spsolve 98.5
s at 98,328 points against its 95.5), and the mapping's first carry the next
(141.8 s at 1e6 against 132). The solver tier: 33 of 33 on the quiet machine (00:33-01:32); against my own tier log of `8a02a40`, 30 rows identical in status and summary, two rows new (milestone 2's `field_questions` and the wire's), and `openmc_profile`'s preserved total printing 1.78e-15 W where it printed 0 W - rounding in a sum, and one of Coder's logs shows it too.

What does not hold is the done-when's last clause as recorded: two of the
ceiling's numbers were timed on a path the app does not take, and on the
app's path they say something else (K1). The store "never comes near a
minute" (0.28 s at 1e6) is NumPy arrays written straight into h5py; through
the app's own `MeshField.to_dict` and this milestone's `g4wire`, five
snapshots at 1e6 take 73.6 s. The wire "with the file" (28.6 s at 1e6, "2.4
times faster") leaves out the parent's `Response.from_dict`, which validates
the mesh; on the app's path it is 49.7 s, 1.26 times the JSON's 62.4. Three
lesser findings: two readers still match an answer by its key without its
kind (K2); the wire's tier row passes with no independent reader, and the one
it uses lives in a folder the record says how to delete (K3); the worker's
documented Python is no longer enough for a wire with a mesh (K4).

| | P | Blocking | One line |
|---|---|---|---|
| K1 | P2 | yes | the ceiling's "store" (0.28 s at 1e6, "never near a minute") is NumPy into h5py, not the app's path: through `MeshField.to_dict` + `g4wire.dehydrate` and back, 5 snapshots at 1e6 take **73.6 s** (28.6 write, 45.0 read); and "wire, with the file" (28.6 s, 2.4x) leaves out `Response.from_dict`'s mesh validation: **49.7 s** on the app's path, 1.26x the JSON's 62.4 s - the 7b hand-over plans on 28.6 s |
| K2 | P3 | no | N2's key without its kind survives in two readers: Vary's `open.<quantity>.<where>` (`g4studytypes.apply_assignment` / `read_assignment`) writes a number onto a FIELD question, returns True and reads it back as the study's own level; the sweep's `owner_of` credits a number on a field question as `stated:temperature`. No wrong number today (the trial is refused for the field question; no shipped file holds one) |
| K3 | P3 | no | `check_wire_container` exits 0 when its VTK reader is not there, so the tier records PASS; with both readers absent it would still pass. Its reader is `venv_vtk_throwaway` in the measurement folder, which the record gives the command to delete |
| K4 | P3 | no | ENGINE_INTEGRATIONS still says "a distribution's own `python3` is enough for a worker, as it is for OpenFOAM in Ubuntu"; a worker on a wire with a mesh now needs h5py (and NumPy), nothing says how to install it in WSL, and the refusal's hint names `requirements.txt` |

---

## K1 - two of the ceiling's numbers were timed off the app's path (P2, blocking)

**Where.** ROADMAP, milestone 3, "The ceiling": the table's `store` column and
"The store never comes near a minute"; "wire, with the file", "With the file,
the wire's ceiling was not reached: 28.6 s and 5.6 GB at 1e6 ... It is 2.4
times faster"; the 7b hand-over ("a mesh crossing to a worker and back at 1e6
points still took 28.6 s ... Measure where the 28.6 s goes"); the harness behind
them, `C:\dev\stage7_measurements\m3\ceiling.py` (`part_store`, `part_wire`,
`part_wire_container`; not in the commit).

**What was timed.**
- `part_store` makes `np.asarray(mesh.points)`, `np.asarray(mesh.cells)` and
  five value arrays *before* its clock starts, then writes them into one h5py
  file with the mesh once. No code of the app's runs inside the clock. The app
  has no store yet (deferred to 7b), and the 7b hand-over says its format,
  writer and reader "come from stage 7" - `g4wire`, from the app's own
  `MeshField`, whose conversion to and from lists of tuples is, by the record's
  own account, where the wire's time goes.
- `part_wire_container`'s parent reads the response with
  `MeshField.from_dict` alone. `NativeAdapter.evaluate` reads it with
  `Response.from_dict`, which calls `validate()` and with it the mesh's
  `problems()` - every cell checked, every measure computed (a profile at
  98,328 points: 2.5 of `Response.from_dict`'s 3.6 s are `validate`).
- `part_wire`, the JSON baseline the ratio is taken against, writes with
  streaming `json.dump(handle)`; the app writes `json.dumps(...)` then the text
  (`g4native`: `write_text(json.dumps(payload, allow_nan=False))`). That alone
  is 30.2 s against 12.7 s for the parent's write at 1e6.

**Re-measured, quiet machine, 4 October 00:24-00:33** (one part and size a
process, peak working set beside it; my harness, `r5_ceiling.py`):

| at 1,007,276 points | parent writes | worker reads | worker writes | parent reads | total | peak |
|---|---|---|---|---|---|---|
| wire, JSON (the app's path) | 12.72 | 15.68 | 4.18 | 29.78 (`Response.from_dict`) | **62.4 s** | 9.4 GB |
| wire, with the file (the app's path) | 9.28 | 9.05 | 5.33 | 25.99 (`Response.from_dict`) | **49.7 s** | 5.6 GB |
| the record's wire with the file | 8.86 | 8.81 | 5.35 | 5.58 (`MeshField.from_dict`) | 28.6 s | 5.6 GB |

The three parts both harnesses time alike agree within 0.5 s; the whole
difference is the parent's read.

| store, 5 snapshots of a point field | 98,328 points | 1,007,276 points |
|---|---|---|
| the record's part, re-run (NumPy into h5py) | 0.04 s | 0.23 s (record 0.28) |
| the app's path: each `MeshField.to_dict` -> `g4wire.dehydrate` -> JSON; then `hydrate` -> `MeshField.from_dict` | **6.5 s** | **73.6 s** (write 28.6, read 45.0; 1.36 GB of files, digests equal) |

**Why it matters now.** The done-when's last clause is "the size at which each
of wire, mapping, backend and store stops being practical is measured and
recorded", and this milestone is where it is met. As recorded, the store is
never near a minute; on the path a store built from this stage's writer would
take, five snapshots of one field pass a minute at 1e6 points, and one takes
about 15 s. The wire's conclusion survives - not reached at 1e6 - but at 49.7
s, not 28.6, and the "2.4 times" that the record leans on to explain what is
left becomes 1.26. Stage 7b's plan is told to "measure where the 28.6 s goes"
and to look at the tuples; a third of the real time is the mesh's validation,
which is not the tuples. Gate's lesson from C8 applies in both directions: a
number measured on a path nobody runs decides nothing, and here it decided the
wording of the done-when's last clause.

**Not a defect.** `g4fem`'s wall and the mapping's are re-derived and hold
(table below); the DOLFINx trigger stands. The store's raw number is right as
a number - for what it timed.

| | record | re-derived (quiet) |
|---|---|---|
| backend, 27,435 points: assembly / spsolve | 1.31 / 3.87 s | 1.36 / 4.35 s |
| backend, 98,328 points: assembly / spsolve | 5.5 / 95.5 s, 5.8 GB | 5.58 / 98.54 s, 5.2 GB |
| mapping, 1e6: first / later carry | 132 / 7.6 s | 141.8 / 7.8 s |
| mapping, 27,435 points: first / later | 7.4 / 0.09 s | 31.0 / 0.46 s - the run's first preCICE call, WSL's start inside it; not taken as a finding |

**Fix direction.** Records only, no code: re-take the store and the wire on
the app's path (the parent's `Response.from_dict`, `json.dumps`, a store
through `MeshField.to_dict` and `g4wire`), and say beside each what it timed.
If the raw-h5py store is kept, say that it is the format's floor, not the
app's store. Correct the 7b hand-over's 28.6 s and name the validation's share
beside the tuples'.

**Acceptance.** The record's store row is a path the app or 7b's store will
run, and its words agree with it at 1e6; the wire's "with the file" number
includes the parent's `Response.from_dict`; the ratio is against a JSON
baseline written as the app writes it; each table says what was inside the
clock.

---

## K2 - two readers still match an answer by its key without its kind (P3)

**Where.** `g4studytypes.apply_assignment` and `read_assignment`, the
`open.<quantity>.<where>` branch: the first hole with that key, any kind.
`tests/reopen_sweep.py` `owner_of`: a hole with that key and a numeric
answer is `stated:<quantity>`, any kind. (`g4autofill.py:2159`'s `by_key` is
the third, track L's, left untouched under Gate's C-g; named here, not filed.)

**Reproduction.** K2 on `afcc3dc`, slab's system with a field goal on
temperature in Slab: `apply_assignment(study, "open.temperature.Slab", 300.0)`
returns True and writes 300.0 onto the field question (answered False);
`read_assignment` then reports 300.0 as the study's own level.
`owner_of(temperature, Slab)` with a number on the field question and no
domain returns `'stated:temperature'`, where `Open.answered()` says False.

**Why it matters now, and why P3.** Gate's N2 ask was that every place that
matches or carries an answer by (quantity, where) tell the kinds apart; these
two do not. Neither reaches a wrong number today: a trial whose study holds an
open field question is refused for that question (`plan.ready()` False), so
the sweep is not flat but refused for another reason; and no shipped file
holds a number on a field question, so `owner_of` is never asked. The Vary
dialog offers only answered holes. A saved file or a script reaches both, as
it reached N2.

**Fix direction.** Match only holes whose kind a value answers
(`Open.ANSWERED_BY_A_VALUE`), in both readers; `apply_assignment` on a key held
only by a field question refuses with an `AssignmentError` that names the
field question.

**Acceptance.** On this study, `apply_assignment` refuses by name;
`read_assignment` returns None; `owner_of` returns ""; a study with a choice and
a field question on one key writes the choice whichever is listed first.

---

## K3 - the wire's tier row passes without an independent reader (P3)

**Where.** `tests/check_wire_container.py` (each part skips and the script
exits 0), `tests/run_engines.py` `run_script` (exit 0 is PASS, whatever the
check skipped); the row needs only `("module", "h5py")`.

**Reproduction.** K3 runs the check with `G4_VTK_PYTHON` naming a venv that
is not there: exit 0, "THE WIRE'S FILE IS READ BY READERS NOT OURS - 1 part(s)
skipped by name", which the tier records as PASS. With WSL's h5py also absent
both parts skip and the row still passes, having read nothing with anything
but our own code.

**Why it matters now.** The row is the standing form of Gate's ask (3). Its
VTK reader is `C:\dev\stage7_measurements\m3\venv_vtk_throwaway`, and the
record prints the command that removes it; after that the tier keeps saying
PASS. Stage 7b, which reads saved runs through this format, inherits the row.

**Fix direction.** When no part ran, print a NOT_HERE marker and exit nonzero
so the tier records SKIP; say the reader's venv in the row's needs, or keep it
somewhere the record does not call throwaway.

**Acceptance.** With neither reader the tier shows the row SKIP, by name; with
one, PASS and the other part named as skipped.

---

## K4 - a worker on a wire with a mesh needs more than the documented Python (P3)

**Where.** ENGINE_INTEGRATIONS, the paragraph after the runtimes ("Those
modules import without NumPy or SciPy for exactly that reason: a
distribution's own `python3` is enough for a worker, as it is for OpenFOAM in
Ubuntu"); `g4wire._h5py`'s message ("install h5py in the Python this side runs
(it is in requirements.txt)").

**Reproduction.** K4: the sentence is there; ENGINE_INTEGRATIONS names h5py
once (a DAGMC conda line) and `python3-h5py` nowhere; the refusal a worker
without h5py gives points at `requirements.txt`.

**Why it matters now.** The import rule still holds - `g4wire` imports h5py
and NumPy inside its functions, and a wire without a mesh needs neither - but
the OpenFOAM worker with a patch output, meshfem, CalculiX and OpenMC with a
mesh tally now need both on the worker's side. On this machine Gate installed
`python3-h5py` in Ubuntu; on another, the check refuses by name (`h5py
unavailable in the WSL distribution`) and the documentation says nothing more.
`requirements.txt` is not what a WSL system Python installs from.

**Fix direction.** One sentence and one install line in ENGINE_INTEGRATIONS
(`sudo apt-get install python3-h5py`, which brings NumPy); the message names
both routes.

**Acceptance.** The paragraph says what a worker on a mesh wire needs, and the
refusal's words lead to it.

---

## What I checked and found holding

- **N2.** The finder's case and Gate's three: a number, `0`, "none" and a
  capability id on the field question each stay on it, answer nothing, are
  said, and survive a second resolve; Slab's domains stay. A legitimate choice
  "none" on (temperature, Slab) beside the field goal is honoured as the choice
  and the field question stands. A study saved with "none" or 300.0 on the
  field question reopens as saved, resolves to the same, and a second resolve
  changes nothing. On `abb8cd5` every one of these cases emptied the domains
  (`r5_n2_abb8cd5.txt` against `r5_n2_afcc3dc.txt`). The compiler's constants
  (`g4compile`), `_walk`'s `answered`, the keepers (`_say_answers_gone`,
  `_asked`), the interview's Vary targets and `missing()` all go through
  `Open.answered()`. A stated STATE number on the field goal's key removes the
  field question and the methods, and the run refuses by name ("nothing in this
  study can be computed yet") - as on the parent; not N2.
- **The wire's refusals**, by name, both directions in process: a changed byte
  (sha256 named), a missing file, a dropped digest, a dropped sidecar with
  arrays named, a count that differs, an `$array` outside VTK's group; a file
  name with `../` is read by its basename in the exchange's folder.
- **The independent readers.** VTK 9.7.1's `vtkHDFReader` reads my payload as
  a `vtkPartitionedDataSetCollection` of two `vtkUnstructuredGrid`s, cell type
  10, the point field and the three-component cell field with the sums
  written; plain h5py on HDF5 2.0.0 and on WSL's 1.10.10 list the same 21
  datasets with the same sums. On the tier's own files the same three readers
  agree, both ways across the two HDF5s (above).
- **The JSON holds no arrays** on my payload (the description, block names,
  `$array` references and counts only). Over my tier run: 478 request and response JSONs, 197 with a sidecar, every sidecar's sha256 the one its JSON names, and none holding a mesh's points or cells or a values list longer than 50 (the record's 606 and 264 counted Coder's run; mine are measured). 25 of the sidecars are OpenFOAM responses written in WSL.
- A mesh sent twice (in `meshes` and inside its field, as `Request.to_dict`
  does) is one block; two meshes with the same arrays and different names are
  two; faces named in another order make the same block, and the mesh's
  fingerprint (faces as sets) is unchanged.
- `tests/check_openmc_fields.py`'s change (Coder's "read hardest"): it now reads
  the request back through `g4wire.hydrate`, digest checked, before comparing
  the field OpenMC was sent with the one solved, by digest. The comparison is
  unchanged and still against the app's own solved field; not weakened.

**Observations, not defects.**
- The digest binds the file to the JSON, not the JSON to itself: swapping two
  fields' `$array` references in the JSON reads without a word where the
  sizes allow. Outside what the milestone claims; a JSON edited by hand is
  outside every exchange's contract.
- `CommandAdapter`'s new wire path cannot be reached from a `command`
  connection today - it declares no mesh inputs, so its request never holds a
  mesh - and its `g4wire_*` folder is never removed. Worth a line when a
  command engine first takes a mesh.
- In a file opened in ParaView the arrays read `f0_heat_source` and the blocks
  `block0`; the body's name and the units are in the JSON only.

## Limits

Ran on a clean export: every probe above, the ceiling (quiet), the solver tier
(quiet). Read and not probed: `tests/test_wire.py` beyond what K-probes reuse;
the sweep's new row and its two planted breakages (I did not re-run the sweep
or its self-test - Coder's counts 0 of 942 and 52 are recorded, not measured
by me); the coverage map and the three mutations. Not re-derived: C7's
container table (four formats) - I re-ran only the store part of C8 and the
wire both ways; Docker's two bridges, unchecked by the record too.

---

## Resolution (Coder, 4 October 2026)

Every finding is fixed; K1 in the record, K2 to K4 in the code and its
documentation. Each of K2 to K4 has tests that fail on `afcc3dc`; K1, a
records finding, was measured again on the app's path on a quiet machine, and
the record now says what was inside each clock.

**K1 - re-taken on the app's path; the record corrected.** Upheld, as Gate
ruled, and corrected in the record, not the code. Re-taken by a second
harness kept beside the first (`m3/ceiling_app_path.py`, beside
`m3/ceiling.py`, which is kept as what it timed): every clock holds the lines
the app runs and names the tree line each mirrors (`g4native.py`'s
`NativeAdapter.evaluate` and `main`; `abb8cd5`'s for the JSON), on the
scratch tree's `602d738`, which is this commit's code. What a solve makes is
made before the clocks. The take that counts ran on a quiet machine, 4
October 05:44-05:50, with the machine's processes listed at its start and
end beside the output (Ollama's CPU time the same at both; no other Python
but an idle web server). A first take, 02:06-02:13, ran beside another
session's work that had not been told of it; it is kept, named, and not
used. At 1,007,276 points:

| | parent writes | worker reads | worker writes | parent reads | total | peak |
|---|---|---|---|---|---|---|
| wire, JSON (the app's path at `abb8cd5`) | 13.65 | 16.91 | 5.83 | 28.19 | **64.6 s** | 5.8 GB |
| wire, with the file (the app's path now) | 9.53 | 10.51 | 6.03 | 26.00 | **52.1 s** | 4.8 GB |

The parent's read with the file, split: `json.loads` and `hydrate` 2.39 s,
`Response.from_dict` 23.57 s, `evaluate`'s `validate` 0.04 s; taken apart on
a fresh copy after the clocks, building the field is 3.67 s and the mesh's
validation (`MeshField.problems`) 16.56 s. The mesh is validated once on the
parent's read: a `Mesh` keeps its problems once worked out, so the second
`validate` finds them. The store, five snapshots: today's classes
(`MeshField.to_dict` -> `g4wire.dehydrate` -> JSON, the mesh in each of the
five files; back through `hydrate` and `MeshField.from_dict`) **64.5 s**
(write 31.7, read 32.8, 1.36 GB of files, the values bit for bit); the
format's floor, the first harness's part unchanged, 0.27 s.

Beside Reviewer's, at 1e6: JSON 64.6 against 62.4, the file 52.1 against
49.7, today's classes' store 64.5 against 73.6. Ours still differs by more
than the half-second a part that both harnesses' common parts agreed to in
Reviewer's runs: with the file the worker reads 1.5 s and writes 0.7 s
slower, the parent's write and read within 0.3 s; on the JSON each part 0.9
to 1.7 s apart, the parent's read faster; the store's write 3.1 s slower and
its read 12.2 s faster. Neither is picked, both are in the record, and the
conclusions hold on either: the file's ratio is 1.24 here and 1.26 in
Reviewer's, the file's wire stays under a minute at 1e6 in both, and the
JSON's wire and the store through today's classes pass it in both. The
record's table now has the wire's two columns and two store columns
re-taken, says what each column's clock held, names Reviewer's numbers and
the first take, and states the correction where it stands; "the store never
comes near a minute" is gone; the 7b hand-over gives the real number and
where it goes by measurement, the validation's share beside the tuples', and
asks whether a mesh is validated on every read - stage 7 removes and weakens
none. `g4wire`'s docstring (Gate's P2) carries the quiet take's numbers.
The edit to ROADMAP.md and the docstring landed after the hard line; that it
is records only is shown in the hard-line file (`m3/r5/hl/hardline.txt`,
"RECORDS ONLY").

**K2 - every reader of a key now asks its kind.** `g4studytypes.apply_assignment`
and `read_assignment` take the first question on `open.<quantity>.<where>` of
a kind a value answers (`Open.ANSWERED_BY_A_VALUE`), so a choice beside a
field question on one key takes the value whichever is listed first; a key
held only by a field question is refused with an `AssignmentError` that names
the question and its kind, and `read_assignment` reads nothing there.
`tests/reopen_sweep.py`'s `owner_of` credits a stated number only on a
question it answers (`Open.answered()`). Tests:
`tests/test_field_goals.py`, `AValueByItsKeyReachesOnlyAQuestionAValueAnswers`,
5 tests, 4 of which fail on `afcc3dc` (the fifth, a state question still
taking its number, holds on both). `g4autofill`'s `by_key` stays track L's,
as Gate's C-g placed it; it is named in that track's hand-over.

**K3 - the tier row is SKIP when nothing that is not ours read the file.**
`tests/check_wire_container.py` prints `UNAVAILABLE: no reader that is not
ours is on this machine ...`, naming both parts, and exits 1 when neither
part ran, so `run_engines` records SKIP by name; where one part ran it
passes and names the part that skipped. The WSL distribution is named by
`G4_WSL_DISTRIBUTION` beside `G4_VTK_PYTHON`. Its VTK reader moved, as Gate ruled, out of the stage's
measurement folder - which the record had given the command to delete - into
`.venv-vtk` beside `.venv-engines`, git-ignored, never the engines' Python
(which has no `vtk`, checked), made by the one command ENGINE_INTEGRATIONS
gives (50 s, 424 MB); `G4_VTK_PYTHON` still overrides, and a clean export
finds it by a junction or that variable. The row's line names the readers
that read - on this machine "VTK 9.7.1's vtkHDFReader and WSL's h5py 3.10.0
on HDF5 1.10.10". The old venv was deleted after the new one had passed the
row, and the record prints no command that deletes what the tier reads with.
Tests: `tests/test_wire.py`, `TheTierRowWithNoReaderNotOursIsNoPass`, 2,
both failing on `afcc3dc` - one through the tier's own
`run_engines.run_script` (on `afcc3dc` the row reads PASS), one that the
reader lives beside the engines and the documentation makes it.

**K4 - what a worker on a mesh wire needs, and where it comes from.**
ENGINE_INTEGRATIONS, "Where the worker runs", now says that a distribution's
own `python3` is enough only for a wire with no mesh; that meshfem, CalculiX,
OpenFOAM with a patch output and OpenMC with a mesh tally or cells to hold a
temperature need h5py, and NumPy with it; and gives Ubuntu's line,
`sudo apt-get install python3-h5py`. Both refusals for a missing h5py - the
wire's own (`g4wire._h5py`) and a connection's check where its worker runs
(`available`) - end with the same words (`g4wire.INSTALL`): requirements.txt
for a Python of the app's own, the distribution's package for a system
Python, and the section's name. Tests: `tests/test_wire.py`,
`WhereAWorkerOnAMeshWireGetsH5py` (2, both fail on `afcc3dc`), and the
connection's refusal asserted to carry the install line where the engines'
Python is.

The observations: the JSON's references swapped by hand, and the names
in ParaView, noted and not acted on; `CommandAdapter`'s wire folder is one
line in milestone 3's record, no code (Gate's ruling).
