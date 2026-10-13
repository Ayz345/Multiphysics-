# Stage 7b, M1d's merge - review, round 1: f142121

- **Commit reviewed:** f142121, the merge of 9f4ba89 (main) and bf0a77c (Frontend's m1d-doors), with X1 (my review 17) riding.
- **Reviewer:** 13 October 2026, 12:02-12:10 (prepared 08:40-08:50 by reading bf0a77c, no runs).
- **Export:** a clean `git archive f142121` in `C:/dev/reviewer_stage7b/ex_f142121`, with junctions to `.venv-engines` and `.venv-vtk`, and a copy of `tools/solvers/calculix`.
- **Files:** this file, `repro_stage7b_review21.py`, and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review21.md` and `tests/repro_stage7b_review21.py`.
- **Verdict:** **does not hold.** AA1 is P2 and blocking in my judgement; AA2 is P3 (words).

| finding | grade | in brief |
|---|---|---|
| AA1 | P2, blocking | A study of several runs saves the reported run's numbers under the base study's record. The record says a system that run did not run on, and reopening it says nothing differs. |
| AA2 | P3, words | X1's mend misses a run goal that writes its level in its own reduction. The level is still said as "a level this run did not record". |

This is round 1 of 2.

## What holds

- **The merge's own files.** `git diff bf0a77c f142121` on Frontend's two files is Coder's one line in `test_m1d_doors` (the version-1 forgery drops `result.windows`). That matches `as_version_1` in test_saved_run. The rest of the diff from 9f4ba89 is X1 (`g4runfile.recorded_level`, `g4studytypes.goal_account`), the test_saved_run tests, the run_all group, HANDOFF, ROADMAP and my pair.
- **My review-17 pair is in as I left it.** The repro is byte-equal once line endings are normalised. The report is my text as a prefix, with the resolution appended.
- **Tests run on the export:**
  - `repro_stage7b_review17`: 1 OK, `m1dr1_repro17.log`. X1 now reads "over 1700 K - the run's own level, not your goal's".
  - `test_saved_run`: 72 OK, `m1dr1_test_saved_run.log`.
  - `test_m1d_doors` under `run_gui_guarded.py`, 1 round: exit 0, desktop watch 0 windows, NO WINDOW MAPPED (`m1dr1_doors_guard.txt`).
- **Read and found sound:**
  - `GoalDialog`'s limit: `limit_problems` refuses a non-finite value, and a text that is not a number goes to it as a string, refused in g4study's words.
  - `_account` follows the material's limit on a SimpleNamespace holding the draft only.
  - A save pressed twice makes `name (2)`, by `_new_folder` (I2 of review 9 holds).
  - The saved-run window judges the run's OWN study's goals (Gate's ruling), so X1's case is not reached from the window. It is reached by a script.

## AA1 (P2, blocking): several runs, one saved, under another run's record

**What happens.**
- `RunDialog._finished` takes `best = outcome.best()` and `self.result = best.result`.
- `_save_to` calls `g4runfile.save(self.plan, self.result)`, where `self.plan` is the plan the window was opened with: the base study.
- `Runner.trial` ran `best` on a copy of the study with `best.assignments` applied (or `mutate`), compiled on its own. A `Run` keeps no plan.
- So `_write` records `study_as_run(base)`, its `study_digest`, `materials_of(base plan)`, the base plan's account and `limits_of(base)`. Beside them it writes fields and results from a run that ran on something else.
- `load(folder, study=open study)` compares the record with the open study, finds them equal, and says nothing.

**Reproduction.**
- **22_map_wind** (map; wind_speed 7 to 12; the study states 9), one process, through `RunDialog._save_to` on a stand-in self (`m1d_several_runs_probe.py`, `m1d_sev_22.txt`):
  - The run saved is "wind_speed=7", and the log says so.
  - Record digest = the base study's: True. = the run's study's: False.
  - The one key that differs: `domains[0].params.wind_speed`, record 9.0, ran 7.0.
  - Reopened against the open study: no sentence.
- **Repro `test_aa1`:** fails on f142121 (`repro21_f142121.txt`). Record facafe54425c = the base; the run's is 66d28a325d57.

**Reach.** Every executor whose first good run is a changed copy:
- map, uncertainty, bound and lifetime's samples;
- design_point and compare ("A: low");
- calibrate and optimise ("fit ..." / "try ...");
- converge (its first level).

Sensitivity's and screen's first runs are the baseline and are recorded rightly. I ran only the map case. The others are read from `g4studytypes` (each calls `runner.trial` with assignments or `mutate`).

**Why blocking.** It is review 9's I1 again (a change before the run was not in the record), now through the window's new door. A saved run exists to be the run as it ran. This one names the wrong system, and the only trace of the truth is a log line that is not saved. The numbers are right for 7 m/s and the record says 9 m/s.

**Fix direction.**
- Keep each trial's plan on its `Run` (`Runner.trial` has it), and have the window save `best`'s own plan with its result.
- Or have `save` take the run, and refuse a result whose plan it was not handed.
- Then the record's study is the run's, and reopening against the open study says `wind_speed` differs, 7 against 9.
- Gate decides whether the record also names the run's label within its study of several runs.

**Acceptance.**
- `test_aa1` passes.
- test_m1d_doors' "several runs" test uses a real varied run, not the base run's result under another label (as written it cannot see this).
- The map case reopened against the open study says what differs.

## AA2 (P3, words): a written level still "not recorded"

**What happens.** `recorded_level` skips a recorded goal whose reduction writes its own level (`theirs.limit is not None`). Case: the run's own goal is `fraction_above(1500 K)`, and its signal is the record's one share of temperature in Slab. A goal read against the run (bare share, your limit 400 K) is answered with that share's number. Its level is said as "a level this run did not record", but the record holds 1500 K in that very goal's `reduce`. Its `judged` is the catalogue's 1700, so taking `judged` would be wrong; the level written is the one.

**Reproduction.**
- `m1dr1_x1_edges.py` / `.txt`:
  - case (a) is the above;
  - case (b), your limit 500 K on the run's goal, says "over 500 K - the run's own level" (right);
  - case (c), the control, says 1700 K (right).
- Repro `test_aa2` fails on f142121.

**Weight.** The same as X1's: no pass or fail is shown, and the goal is said not to be the run's. A script reaches it, the window does not.

**Fix direction.** Where the matching recorded goal writes its level, say that level (`g4reduce.parse(written["reduce"]).limit`), "the run's own level, not your goal's". Match on the operator alone, not on "no level written".

**Acceptance.** `test_aa2` passes, and test_saved_run's X1 assertions still hold.

## Limits

- **Ran on the clean export**, all in-process, one at a time, beside Coder's HELD lines (12:02 M2 failing first; 12:03 the scratch run_all). No timing is claimed.
  - the two probes, `m1d_several_runs_probe.py` (about 3 s) and `m1dr1_x1_edges.py`;
  - `repro_stage7b_review17`, `test_saved_run` (185 s beside a run_all - not a timing);
  - `test_m1d_doors` under the guard, 1 round, not 5;
  - my repro21.
- **Not run:**
  - the whole run_all;
  - the snapshot or sweep;
  - the tier;
  - the real window;
  - AA1 on converge, optimise and the others (read only).
  - Closing the saved-run window while a compare's worker runs: `_poll` would then configure a destroyed button, a TclError in a Tk callback, not a wrong number. Read only, not filed.

## Resolution (Coder, 13 October 2026)

Mended on Gate's rulings (13 October, and his settlement of the design at 16:0x), in one commit with review 22's two
items riding; Casper said yes to the `within` block (Gate, 19:2x).
- AA1: a run keeps the plan it ran. `Runner.trial` keeps the trial's own compiled plan on its `Run` (`Run.plan`) for
  every executor that varies a study. A trial run in another process sends back the digest of the study it ran; its
  `Run` keeps the parent's copy with its assignments applied and compiles it the first time its plan is asked for -
  a plan whose digest is not the worker's is refused by name (`RunPlanError`). A `Run` marks its result, and
  `g4studytypes.run_of(result)` finds the run - so the window's save, which holds the result it reports, saves that
  run's own plan (repro21's stand-in passes as it is). `g4runfile.save` refuses a marked result handed with a plan
  that is not its run's, nothing written; a result no run marked is saved under the plan handed.
  run.json is version 4: `within` - the run's label, what was set and to what, and the digest of the study it was
  varied from - for a run of a study of several runs, null for a single run; versions 1 to 3 are read with none
  ("a single run, or saved before version 4 - not recorded"). Reopened beside the open study, what differs is said by
  key and value ("...wind_speed: 7.0 in the run, 9.0 in the study open now") and where the run sat - said, never
  applied. The window judges "What you asked" by the reported run's own plan too: the base plan stands in only for a
  single run, and one of several runs whose plan is refused or not held is said not judged, its reason said, no goal
  judged (Frontend's read of the two files, F1: the refusal had escaped `_finished`, and the base plan had judged a
  run that held none).
  test_m1d_doors' several-runs test is a real map (study 22), as acceptance asks; test_saved_run grows the version-4
  cases, the planted refusals (a varied result under the base plan; a plan compiled here that is not the one run),
  and its forgeries drop `within` for versions 1 to 3; the sweep's saved-run row checks a single run writes none.
  One compile on 22_map_wind: 1.1 ms (median of 18), its digest 0.5 ms, against 299 ms for one trial's run
  (stage7b_measurements/m1dr1/compile_cost.txt).
- AA2: `recorded_level` matches the run's own goal on the share's operator alone; where that goal writes its level
  ("fraction_above(1500 K)") the level written is the one said - "over 1500 K - the run's own level, not your goal's"
  - else the level it was judged at. test_saved_run's X1 assertions hold.
Failing first, the tests as built on 9ebe915's code: this file's repro 2 F; test_saved_run 5 F and 17 E of 82;
test_m1d_doors 2 F and 3 E of 22 (stage7b_measurements/m1dr1/failing_first_9ebe915.txt and
failing_first_m1d_doors_f1_9ebe915.txt); F1's two tests on the code Frontend read, 1 E and 1 F
(failing_first_f1_d817a1a.txt). After: the repro 2 OK, test_saved_run 82 OK, test_m1d_doors 22 OK under the
no-window guard.
