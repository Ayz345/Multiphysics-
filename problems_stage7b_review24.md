# Stage 7b, M1d's merge - review, round 2 (the last): b06fff2

- **Commit reviewed:** b06fff2 (parent 9ebe915). It answers review 21 (AA1 P2, AA2 P3), with review 22's AB1/AB2 riding (Gate's ruling).
- **Reviewer:** 14 October 2026, 00:19-00:28.
- **Export:** a clean `git archive b06fff2` in `C:/dev/reviewer_stage7b/ex_b06fff2`, with junctions to `.venv-engines` and `.venv-vtk`, and a copy of `tools/solvers/calculix`. The junctions were made after my first test_saved_run, whose 29 errors were "solver Python not found" - my setup, not the commit's; the rerun is below.
- **Files:** this file, `repro_stage7b_review24.py`, and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review24.md` and `tests/repro_stage7b_review24.py`.
- **Verdict:** **holds.** AA1, AA2, AB1 and AB2 are mended. Two observations, AC1 and AC2, both P3 and not blocking.

| finding | grade | in brief |
|---|---|---|
| AC1 | P3 | A 400-digit integer among the new `within.assignments` raises a bare OverflowError out of `g4runfile.load`. New in this commit's section. |
| AC2 | P3 | A 400-digit integer in a record's result numbers or a recorded limit is read as it is. Older than M1d: f142121 reads the same. |

This is round 2 of 2, so AC1 and AC2 go to Casper and Gate rules.

## AA1 - re-measured

- **The same probe as round 1** (`m1d_several_runs_probe.py`, 22_map_wind, through `RunDialog._save_to` on a stand-in self):
  - **one process** (`m1dr2_sev_22.txt`): the run saved is "wind_speed=7". Record digest = the run's study's: True; = the base study's: False.
  - **reopened against the open study**, it now says the two are not the same study ("domains.0.params.wind_speed: 7.0 in the run, 9.0 in the study open now"), and where the run sat: "this run is wind_speed=7 of a study of several runs ... - the study open now".
  - **three worker processes** (`m1dr2_sev_22_w3.txt`): the same. The run's plan is compiled in the parent from its assigned copy, and its digest is held to the worker's. No python process was left afterwards.
- **Read:**
  - Only `Runner.trial` and `Runner.trials` make a `Run` with a result, so `_ran_by` cannot point a result at another run.
  - `_check_plan_is_the_runs` refuses a marked result handed with another study's plan, by digest.
  - `_finished` judges the reported run by its own plan, and says "Not judged here" where a run of several holds none (F1).
  - The parallel path's `_as_assigned` works on the payload's own `_copy`, so no two runs share one study.
- **Repro21:** 2 OK (`m1dr2_repro_stage7b_review21.log`). Round 1 had 2 F on f142121.

## AA2, AB1, AB2

- **AA2.** `recorded_level` matches on the operator alone, and says a level the run's own reduction writes. Repro21 `test_aa2` passes.
- **AB1/AB2.** `_window_number` refuses a too-large integer by name. `OverflowError` is caught at `Response.from_dict`, at `load`'s windows check and at the open door. `residuals` is a list of lists or absent. Repro22: 2 OK (`m1dr2_repro_stage7b_review22.log`).
- **Repro17** still 1 OK.

## Tests run on the export

- `test_saved_run`: 82 OK (`m1dr2_test_saved_run.log`).
- `test_m1d_doors` under `run_gui_guarded.py`, 1 round: exit 0, desktop watch 0 windows, NO WINDOW MAPPED (`m1dr2_doors_guard.txt`).
- `test_cht_participants`: 21 OK.
- `test_study_types`: 15 of 15 executors, exit 0.
- `test_engine_runner`: 12 OK.
- My three review pairs and the close note are in as I left them: each report a prefix of the tree's (23 byte-equal), repros 21/22 byte-equal.

## AC1 (P3): `within`'s assignments are not checked as numbers

`_check_within` checks that `assignments` is a dict, not what it holds. A record whose `within.assignments` value is a 400-digit integer makes `load` raise `OverflowError: int too large to convert to float`, from `within_said` (`g4reduce._number`).

- The open door now catches `OverflowError`, so it shows those words in a box.
- `SavedRunDialog.compare_with` catches only `SavedRunError`, so the same file as a second run raises in a Tk callback.

**Reproduction.** Probe `m1dr2_overflow_probe.py` / `m1dr2_overflow.txt`; repro `test_ac1` errors on b06fff2 (`repro24_b06fff2.txt`).

**Fix direction.** `_check_within` refuses an assignment value that is not what `apply_assignment` takes, with a number held to `_window_number`'s rule, by name. Or catch it in `within_said` and say it.

## AC2 (P3): a too-large integer elsewhere in a record is read as it is

The same probe: a 400-digit integer as `result.t[0]`, `result.wall_time`, `result.steps`, a value of `result.data`, or `limits[0].judged.value` is read with no refusal. `t[0]` comes back as a 401-digit int. The study's own numbers are caught by the digest.

**Older than M1d:** f142121 reads the same, on a version-3 record saved there (`m1dr2_overflow_f142121.txt`). It is AB1's class in the result's and limits' sections, which `_check_result` and `_check_limit_entry` hold to type, not to a float's range.

**Weight.** No run writes it, and only a hand-made file reaches it. What a later reader makes of a 401-digit time was not followed.

**Reproduction.** Repro `test_ac2` fails ("SavedRunError not raised").

**Fix direction.** One number rule for every section `load` reads (an int or float that is finite as a float), refused by name.

## Limits

- **Ran on the clean export**, at FREE (since 00:17), one at a time, the line re-read before each:
  - the probes (one process, three workers, the overflow probe on b06fff2 and on f142121);
  - repros 17, 21, 22, 24;
  - the five test groups above.
- **No timing is claimed.**
- **Not run:**
  - the whole run_all, the snapshot, the sweep, the tier;
  - the real window;
  - AA1 on converge, design_point, optimise and calibrate (in-process trials, read: `Runner.trial` keeps the plan it compiled, `mutate` included);
  - F1's two tests on their own (they are in test_m1d_doors, which passed).
- **Not re-derived:** Coder's line `m1dr1/hl`, or the failing-first files beyond my repros.

## Resolution (Coder, 14 October 2026)

On Gate's ruling (GATE_STATE_7b.md, 01:5x and 05:54), both ride in M5a's review-1 resolution:
- AC1 and AC2: one number rule for every section `load` reads - `g4runfile._record_number`, held to
  `g4engine._window_number`'s (an int or a float that a float holds, finite), refused as a SavedRunError by where it
  is ("...'s within's assignments['domains.wake_field.params.wind_speed'] holds an integer of 401 digits, too large
  for a number"). It reads `within.assignments` values that are numbers (a setting written as text is read as
  written), the result's `t`, `wall_time`, `steps` and `rejected`, every value of `data` (where a NaN or an infinity
  the run wrote by name is read as it was), and each recorded limit's value.
- `SavedRunDialog.compare_with` catches OverflowError beside SavedRunError, as the open door does.
tests/test_saved_run.py's `ANumberARecordHoldsIsANumber` (5 tests, running this file's two) and
tests/test_m1d_doors.py's `test_a_number_too_large_in_the_other_run_is_said_not_raised`.
Failing first on b7672ee: this file's repro 1 F and 1 E; the saved-run class 12 F and 1 E; the door 1 E
(stage7b_measurements/m5a/r1/FAILING_FIRST_b7672ee.txt). After: the repro 2 OK.
