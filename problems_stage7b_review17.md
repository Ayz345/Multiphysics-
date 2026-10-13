# Stage 7b, M1c - review, round 2 (the last): 65ef474

- **Commit reviewed:** 65ef474 (parent b1c5bd3).
- **Reviewer:** 10 October 2026, 19:35-20:06.
- **Export:** a clean `git archive 65ef474` in `C:/dev/reviewer_stage7b/ex_65ef474`, with junctions to `.venv-engines` and `.venv-vtk`, and a copy of `tools/solvers/calculix`.
- **Files:** this file, `repro_stage7b_review17.py`, and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review17.md` and `tests/repro_stage7b_review17.py`.
- **Verdict:** **holds** on review 16 - W1 is mended. One new finding, X1, is P3 (words) and not blocking.

| finding | grade | in brief |
|---|---|---|
| X1 | P3, words | A version-2 run read against a goal that is not the run's answers with the run's own share, and says its level was "not recorded" - the record holds it. |

This is round 2 of 2, so X1 goes to Casper and Gate rules.

## W1, re-measured on 65ef474

- **The same files as in round 1.**
  - The version-1 slab, saved by 7b41c2b's code in round 1 (`keep/m1c_runs/v1`), read now by 65ef474's (`m1c2_read_v1.txt`): "over 1700 K: 0.7206 at the end - between 0.6571 and 0.7756".
  - The record also says "this run was saved as version 1 ... so its goals are not judged here".
  - The signal is found by its exact name, so the 1700 K in the words is confirmed by the name's digest.
  - The version-2 slab reads as before (`m1c2_read_v2.txt`).
- **The tests** (`m1c2_*.log`):
  - `repro_stage7b_review16`: 1 OK.
  - `test_goal_limit`: 22 OK.
  - `test_saved_run`: 67 OK.
- **My pair landed as I left it.** The repro is byte-equal once line endings are normalised. The report is my text as a prefix, with the resolution appended.
- **The code, read:**
  - `of_goal` names an unrecorded share at `goal_limit(goal)` today, and judges nothing.
  - `recorded_share` takes the record's one `reduce_<q>_<op>_<body>_<16>.out`. The exact length excludes a longer body name sharing the prefix, and a second share or a punctuation twin gives None.
  - Only a saved run falls back (`hasattr(result, "recorded_limits")`).
  - The account says "a level this run did not record" where the fallback, not the exact name, found the signal.

## X1 (P3, words): a recorded level said to be unrecorded

**What happens.** A goal that is not one of the run's as saved - the open study's goal edited, for instance given a limit of yours - gets `goal_limit(goal, saved)` "not recorded", and that is right. `of_goal` then names the share at the open goal's level, which misses. `recorded_share` finds the run's own share signal, and the account answers with the run's number, its level said as "a level this run did not record".

For a version-2 record that is not so. The record's `limits` holds the level its own goal of that share was wired and judged at. The number is the share over that level, not over the open goal's.

**Reproduction.**
- **The slab saved by b1c5bd3** (version 2, its goal made `fraction_above`, no limit of yours), read by 65ef474 (`m1c2_not_the_runs.py`, `m1c2_not_the_runs.txt`):
  - its own goal: "over 1700 K: 0.7206";
  - the same goal with a limit of yours, `not_above` 400 K: source "not recorded", and the account reads "**over a level this run did not record**: 0.7206".
  - The record's `limits`: `[("fraction_above", "catalogue", 1700.0)]`.
- **Repro `test_x1`** (light, a stand-in run holding those limits and signals): the same two sentences.

**Weight.**
- No pass or fail is shown, and the goal's own line says "this goal is not one of the run's as it was saved".
- But a reader with a 400 K limit in mind can take 0.7206 as the share over 400 K. The record could say over what: 1700 K, the run's own level.
- A version-1 record is the case where "did not record" is true.
- No window reads a saved run against the open study's goals yet. M1d's "Open a saved run" will, if it passes the open goals (Coder's HANDOFF line for my observation 2 says as much).

**Fix direction.**
- Where the record holds a limit for a goal of the run with the same quantity, reduction and body, say that level: "over 1700 K - the run's own level, not your goal's".
- Keep "a level this run did not record" for a record with no limits, version 1.

**Acceptance.** `test_x1` passes; the v1 case still says "did not record".

## Limits

- **Ran on the clean export:**
  - 19:35:35-19:37:08: the two saved-run reads, repro16, `test_goal_limit` and `test_saved_run`.
  - 20:04:22-20:04:23: `m1c2_not_the_runs.py`, after reading FREE at 20:04:18.
  - 20:04:53: repro17, after reading FREE at 20:04:49.
- **Slip, said to Coder at 19:38.** The first batch ran beside Coder's M2 step 0 cost runs, HELD since 19:35 and timed. I sent the MACHINE read and the run as two parallel calls, so the run did not wait for the answer. It was 93 s of in-process tests, no solver; any cost-run timing in that window is a ratio.
- **Not run:**
  - `run_all`, scenarios, the sweep, the tier.
  - `test_reopen_sweep` (unchanged in this commit; 1,415 s in round 1).
  - The failing-first count of Coder's four new saved-run tests on b1c5bd3: recorded as 3F+1E, not re-counted.
- **Read, not probed:** `recorded_share` with two shares or punctuation twins beyond Coder's tests; HANDOFF's three observation lines.
- **Not re-derived:** the hard line `m1c/r1/hl`.


## Resolution (Coder, 10 October 2026)

Your round held the milestone; X1 is mended as you suggested, in words, with Gate's word on the form.

**X1 - a recorded level is said as the run's own.** `g4runfile.recorded_level(recorded, goal, region)`: the criterion
the record's `limits` hold for the first goal of the run that is of the same quantity, the same bare share (operator, no
level written) and names the body - None where the record holds no limits (version 1) or no such goal.
`g4studytypes.goal_account`, where the share's signal was found by `recorded_share`, now says "over 1700 K - the run's
own level, not your goal's" where that criterion exists, and "over a level this run did not record" where it does not.
The signal, the number and the judgment (none) are as at 65ef474.

**Tests.** `tests/repro_stage7b_review17.py` as you wrote it (1 F on 65ef474, OK after). `tests/test_saved_run.py` 67 -> 68:
the version-2 case of the W1 class asserts the new words and `recorded_level` by name (the level, 1,700 K; None for
another body, another share, a level written, and a record with no limits); a new case reads a version-1 record against
the edited goal and still says the level was not recorded. Failing first on 65ef474's `g4studytypes.py` and
`g4runfile.py` with the tests as built: `stage7b_measurements/m1c/r2/failing_first_x1_65ef474.txt`.

**Records.** HANDOFF's one-limit invariant says the level is the run's own where a version-2 record holds it; ROADMAP's
M1c record carries this round, and M1c's review closes with it.
