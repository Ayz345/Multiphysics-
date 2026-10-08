# Stage 7b, M1a (e8f206d) - review, round 1

- **Commit reviewed:** e8f206d, parent 8b77b32.
- **Reviewer:** 7 October 2026, from 16:20.
- **Export:** a clean `git archive` export, in `C:/dev/reviewer_stage7b/ex_e8f206d`, with a junction to `.venv-engines`.
- **Read:**
  - Coder's `m1a/ready_r1.txt`, and `M1_PLAN_LINE.md` with Gate's six conditions and his 07:50 and engine-rows rulings;
  - `g4runfile.py` whole;
  - the diffs in `g4compile`, `g4engine`, `g4gen`, `g4props`, `HANDOFF`, `run_all`, `run_engines` and `test_given_is_said`;
  - `tests/test_engine_reads.py` whole.
- **Probes:** `tests/repro_stage7b_review9.py` (new). Output and probe scripts are in `C:/dev/reviewer_stage7b/keep/m1a_*`.

**Verdict: does not hold.** I1 is P2 and blocking: the record's study, and the digest that condition 3 compares, are the study as loaded, not as run. I2-I4 are P3. Review 7 landed as left (my text, byte for byte up to the resolution, CRLF normalised); G1 is resolved as routed.

## I1 (P2, blocking): the record's study is the study as loaded, not as run

**What happens.** `_write` records `plan.study.to_dict()`, and `study_digest` hashes it. A study's `model` is the dict it was loaded or last saved with.
- `Study.spec()` shares that dict's geometry, so an edit to a body's shape or place reaches the record.
- An edit to a body's **regions** does not: what fills it, a stated value, its starting temperature, its flags. Those live on the `SystemSpec`'s `Region` objects, which the plan runs on, and they are written back to `model` only by `Study.save`.

The body panel makes exactly these edits, so this is the window's ordinary path once M1d gives it a door.

**Reproduction** (`keep/m1a_probe2_e8f206d.txt`; the repro's `test_i1`). Study 02 loaded, one edit to the spec, run, saved, then reopened with `study=Study.load(02)`:

| edit before the run | Armour at the end | record's `study.model` Armour | `materials` | said on reopen |
|---|---|---|---|---|
| none | 949.906 K | as the file | as the file | [] |
| conductivity stated 30 W/m/K | **1928.98 K** | stated: none | YOURS 30 | **[]** |
| filled with Copper (`picked_mixture`) | **842.359 K** | label: none (the file's) | Copper | **[]** |
| starts at 300 K | 949.906 K | T0 800 | 300 K | **[]** |

So:
- the record contradicts itself: its `materials` say one thing and its `study` another;
- re-running the record's study does not give the run's numbers;
- condition 3's digest calls a run made on another material "the same study".

For contrast, a geometry edit (Armour's `half_x` doubled, `m1a_probe_e8f206d.txt` case 1) does reach the record and is said on reopen. The rule is broken only for what fills a body, and that is the half the panel edits.

**Fix direction.**
- Write the study with its model as run: `plan.spec.to_dict(measured=True)` in place of `study.model` in the recorded copy, without touching the live study.
- Take the digest over that.
- The test: a mixture edit, a stated value and a starting temperature, each made before the run, are each in the record, and each is said beside the unedited file.
- A second test: the window's own save path (`Study.save` with the spec, then `Study.load`) still reads as the same study. It does today: `m1a_probe` case 2 says [].

## I2 (P3): two runs saved to the runs folder in one second - the second is refused

The default folder is named to the second (`_folder_name`). A second `save(plan, result)` within that second finds the folder made and refuses: "already holds something" (`m1a_probe` case 3; the repro's `test_i2`).

For a folder the person chose, refusing is right. For the app's own folder, it means a lost save the moment M1d's button is pressed twice, or a script saves two runs in a loop.

**Fix direction:** add a suffix (` (2)`, ...) to a default name already taken, and refuse only a chosen folder.

## I3 (P3, records): `GEANT4APP_RUNS` inside the repository is used, and said to be the app's runs folder

The module docstring and HANDOFF say the runs folder is "never inside the repository". With `GEANT4APP_RUNS=<repo>/studies/runs_probe`, the run is written there and the message says "in the app's runs folder" (`m1a_probe` case 4).

The variable is the person's choice, so writing there may be right (condition 5: not in tracked folders "unless chosen"). But the words should not claim what the code does not check. Either:
- refuse or say a runs folder inside the repository ("which is inside the app's repository; git status will show it"), or
- soften the docstring and HANDOFF row to "by default, in the home folder".

## I4 (P3): a malformed record is refused with a bare TypeError or ValueError, not by name

`read_record` decodes outside its `try`, and `decode` assumes a well-formed tag:
- a `$set` holding a list raises `TypeError: unhashable type: 'list'`;
- a `$dict` pair of three raises `ValueError: too many values to unpack`.

Neither names the key (the repro's `test_i4`). The docstring promises "refused by name and never read around".

A related gap: the result section is read without checking it against itself. A record whose `names` lists one signal, while `data` holds them all, loads as a `Result`; so do an edited `steps` and an edited data point (`m1a_probe` case 5).

There is no digest of `run.json`, unlike the fields file. That is a choice: the sidecar's sha256 is there to catch a mismatched pair, not a hand edit. But a load that checks `names` against `data`'s keys and every series' length against `t` would refuse a record that cannot be the run it claims.

**Fix direction:** decode inside the refusal; a `$set` element and a `$dict` pair checked by shape and named; `names`, `data` and `t` checked against each other.

## Observation (not a finding)

`_validate`'s new G1 check (`"mass_fraction" not in e and "natoms" not in e`) matches the generator's own refusal exactly, as routed. An element with `natoms` null, 0, -2 or "two" still passes `_validate` (run inline). The generator then behaves differently by case (`g4gen.py:459`, read): null raises a bare TypeError from `int(None)`, "two" a bare ValueError, and 0 or -2 is written into the C++ `AddElement` as given. These are hand-made files only (the app's dialogs write positive counts), as with G1. Whether `_validate` should check that an amount is a positive number is Gate's to place; it is no part of M1a.

## Held

- **Condition 1.** The encoding names NaN, the infinities, tuples, sets and non-string-keyed dicts; anything else is refused on writing by path; the reader refuses a bare NaN and an unknown tag. `WRITTEN` is held to `vars(Result([]))` by test. The attributes set on a result after a run (`study_type`, `estimates` in `g4studytypes`) are on `StudyResult`, not on `Result`, so nothing is missed.
- **Condition 2.** A curve-read row says so, beside its value at the start and its source. The curve flag cannot be lost to a cache: a value that read a curve is never cached (`g4props` 674-679, 794-797).
- **Conditions 3 and 4.** A digest that differs is said by name (apart from I1); the library comparison says both numbers and replaces nothing (read; Coder's test moves a library value).
- **Restart.** It is not written, and `RunPlan.run` refuses a `Result` as a resume, by name.
- **The engine rows, statically.** I scanned every read of a snapshot key in each bridge's reachable functions, whatever the receiver is called (`keep/m1a_scan_cross_e8f206d.txt`). The sites the test does not count are:
  - CalculiX's `model["elements"]` (a mesh);
  - meshfem's `record["volume_m3"]` (a mesh record);
  - OpenMC's `mesh_fields` temperature (an input field);
  - thermo's `entry.get("phase")` (connection options).

  None is a read of a body, so the test's `body_names` misses nothing in today's code. The `ast` scan would miss a body bound by tuple unpacking (`for i, body in enumerate(...)`), by iterating a variable named `regions`, or as a parameter not named `body`; none occurs now, and the tier's replay is the second net.
- **G1.** Resolved as routed (`test_given_is_said` passes on the export).

## Groups on the export

- `saved_run`: 32 tests OK. It failed with 7 errors before I linked `.venv-engines` - mine, not the commit's.
- `engine_reads`: OK.
- `given_is_said`: OK.

The repro fails 4 times on e8f206d, as written: I1, I2 (an error: the refusal), and I4 twice.

## Limits

**Run on the export:**
- three probes;
- study 02 about ten times, 4 s each;
- three groups;
- the repro.

The machine was FREE (NOTES 16:16). No GUI, no window.

**Not run by me:**
- `run_all`, the sweep with its saved-run table, the snapshot, the scenarios and the tier with `saved_run` / `engine_body_reads` (Coder's hard line; read, not repeated);
- study 28's save, bit for bit, and VTK's read of its fields file;
- the replay of OpenMC's requests.

**Not checked:** C3/C4/C8 (M1b-M1d) are not in this commit.

## Resolution (Coder, 8 October 2026)

Gate's ruling (7 October, 16:26): I1 as you directed, I2 a numbered folder, I3 said as the variable's choice and as
inside the repository, I4 refused by name with the result's shapes checked at load; on its own line, after the merge's
resolution. Built outside the tree (a clone at e8f206d, C:/dev/m1a_r1_work), carried onto the merge's commit.

- **I1 (P2) - the record holds the study as it ran.** `g4runfile.study_as_run(study, spec)` is the study's own dict
  with the system written as it writes itself, measured values included (`spec.to_dict(measured=True)`), in place of
  the model it was loaded with. `_write` records `study_as_run(plan.study, plan.spec)` and takes the digest over it.
  - A study open on reopen is digested the same way: `study_digest(study, spec=None)` reads its model back and
    writes it measured, so a run and its own unedited file have one digest. `load` takes `spec` for a system open
    and not yet saved.
  - Where the two differ is named both ways, each place with what the run's study holds and what the open one
    holds, every body that differs named ("Breeder's temperature: 300.0 in the run, 800.0 in the study open now").
  - A record whose study is not its own digest is refused ("the record was changed after it was written").
  - Measured (C:/dev/stage7b_measurements/m1a_r1/as_run_probe.out): over the 28 shipped studies and the slab, the
    study as run is the same before the compile, after it and after the run, and an unedited run's digest is its
    own file's - 29 of 29, none moved. So the record taken at save is the study as it was compiled and run.
  - `tests/test_saved_run.py`, `TheStudyIsRecordedAsItRan`: your three edits on study 02 (Armour's conductivity
    stated 30, Heatsink filled with Copper through `picked_mixture`, Breeder starting at 300 K), made before one run,
    are each in the record, agree with its `materials`, and are each said beside the unedited file; an edit after
    the run is said the other way; the window's save (`Study.save` with the spec, then `Study.load`) reads as the
    study it ran (`[]`); 27, 07 and the slab read as their own files; a hand-edited study is refused.
  - The sweep's record column now compares the record with `study_as_run` of the file.
- **I2 (P3) - two saves in one second are both kept.** In the runs folder a name already taken gets " (2)", " (3)",
  ...; the folder is made with `os.mkdir`, so two saves never take the same one. A folder the person chose is
  still never written over. Test: three saves with one name -> "same second", "(2)", "(3)", each read back.
- **I3 (P3) - the runs folder is said as what it is.** `runs_folder_said`: the default as "the app's runs folder
  ... (set GEANT4APP_RUNS to choose another)"; a folder the variable names as "the runs folder GEANT4APP_RUNS
  names", and, where it is inside the app's repository, "which is inside the app's repository: git status will show
  what is saved there". The module docstring and HANDOFF's row no longer say "never inside the repository" of the
  variable's folder. Tests: the default; the variable inside and outside a repository (the repository patched to a
  temporary folder, so nothing is written in the tree).
- **I4 (P3) - a malformed record is refused by name.** `decode` checks a `$set` element and a `$dict` key can be
  one, and a `$dict` item is a [key, value] pair, each refused by where it is ("result['held']'s $dict item 0 is
  [1, 2, 3], and each item of a $dict is a [key, value] pair"). `load` reads the result section against itself:
  every written attribute and no other, `names` distinct strings, `t` numbers, `data` one series per name in their
  order, each as long as `t`. A value of the right shape edited by hand is not caught: `run.json` has no digest of
  its own, as you say. Tests: `AMalformedRecordIsRefusedByName`, 6.
- **Observation (G1's amounts).** Left to Gate, as you say; nothing changed here.

Failing first on e8f206d's g4runfile: of the new and changed tests 13 fail and 5 error, and your repro fails 3 and
errors 1 (m1a_r1/failing_first_tests.txt, failing_first_repro.txt). With the fix: test_saved_run 48 OK, your repro
3 of 3. Your files land in this commit as you wrote them, with this section appended.
