# Stage 7b, M1c (your limit, a saved run's limits, two runs compared) - review, round 1: b1c5bd3

- **Commit reviewed:** b1c5bd3 (parent 7b41c2b).
- **Reviewer:** 10 October 2026, 14:31-15:05.
- **Export:** a clean `git archive b1c5bd3` in `C:/dev/reviewer_stage7b/ex_b1c5bd3`. It has junctions to `.venv-engines` and `.venv-vtk`, and a copy of `tools/solvers/calculix`. The parent export is `ex_7b41c2b`.
- **Files:** this file, `repro_stage7b_review16.py`, and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review16.md` and `tests/repro_stage7b_review16.py`.
- **Verdict:** **does not hold** - one finding, W1, which I take as blocking. Gate rules.

| finding | grade | in brief |
|---|---|---|
| W1 | P2, blocking | A version-1 saved run's bare share goal loses its number, not only its judgment: the reader no longer finds the share's own signal. |

V1 (M1b's round-2 item) is checked here on a real run, and it holds. M1b's review closes.

## What holds, re-measured

- **The tests**, on the export, under my HELD line (`m1c_*.log`):

  | file | result |
  |---|---|
  | `test_goal_limit` | 22 OK |
  | `test_saved_run` | 63 OK |
  | `test_mesh_verdict` | 26 OK |
  | `test_reopen_sweep` | 11 OK (1,415 s) |
  | `repro_stage7b_review15` | 1 OK |
  | `repro_stage7b_review14` | 2 OK |

  Failing first: `test_goal_limit` on the parent export fails 19 times with 8 errors (`m1c_ff_goal_limit_7b41c2b.log`), as Coder said.
- **One reader.** Outside `g4study.goal_limit`, `g4catalog.criterion(goal.against)` is read only by M0b's two makers (`stand_in_limit_notes`, `follow_material_limits`) and by the goals dialog's hint (M1d's, named). I grepped every module but g4autofill.
  - Every judge goes through `goal_limit`: the run page (`_goal_answer`), `goal_criterion`, `goal_account`, `of_goal`, the resolver's two pushes, and the compile's three checks.
  - The four study-type runners call `goal_criterion(goal)` with no run, and they judge live runs.
  - `follow_material_limits` resets every goal's `material_limit` first, so a recompile clears a stale one. It now runs before the wiring step (Gate's Q2 plant).
- **V1 on the real path.** I ran 28 (OpenMC in WSL) under `m1b_keyed_checks_r2b.py` on this export (`m1c_v1_keyed_28.txt`):
  - the two first reads miss with no entry;
  - all 4 later reads **HIT**, with no "owner gone";
  - 29 whole checks, as at 66f0168.

  One limit, read and not hit: the newest mesh to hit owns the entry. If it is collected while an older holder lives, the miss returns. In 28 it does not.
- **A version-2 saved run of a bare share reads as saved.** The slab, its goal made `fraction_above` (`m1c_share_v2_*.txt`): saved and read by b1c5bd3, the account is "over 1700 K: 0.7206 at the end - between 0.6571 and 0.7756", exactly as live.
- **A shape I looked for and did not find.** No shipped goal has a criterion on another quantity than its own (0 over the studies and examples). So the resolver's change (with your limit stated, a criterion's other quantity is no longer pushed) moves no shipped study. I note it below.

## W1 (P2, blocking): a version-1 saved run's bare share goal loses its number

**What happens.** A bare share (`fraction_above` / `volume_above` with no level written) is recorded under a signal named for its level: the run wires `fraction_above(1700 K)`, and its reducer's signal carries that text's digest.

The reader names it the same way through `g4reduce.of_goal(goal, result)`. For a saved run that call now asks `goal_limit(goal, saved)`. A version-1 record holds no limits, so that gives "not recorded" with nothing judged, and `of_goal` returns the bare `"fraction_above"`. The signal is then not found: `goal_signal` returns None and `goal_account` returns nothing. The share's number is gone, not only its pass or fail.

Gate's Q3 ruled that a v1 run's goals are "not judged (no pass/fail shown), not refused". The number is the goal's answer, not a judgment, and at 7b41c2b the same file read it.

**Reproduction** (`m1c_share_v1.py`; solver runs under my HELD line, 14:34:46-14:35:46). Slab_too_hot, its goal's `reduce` set to `fraction_above`:

| saved by | read by | what the reader gives |
|---|---|---|
| 7b41c2b (record v1) | 7b41c2b | "over 1700 K: 0.7206 at the end - between 0.6571 and 0.7756" |
| 7b41c2b (record v1) | **b1c5bd3** | `goal_signal` **None**, `goal_account` **[]** |
| b1c5bd3 (record v2) | b1c5bd3 | 0.7206, as live |

- In the b1c5bd3 read of the v1 run, `reduce_temperature_fraction_above_Slab_e3b40b49e26a5f17.out` is still in the record.
- Repro `test_w1` (light, no solver): `of_goal(goal, <a run with recorded_limits None>)` gives `'fraction_above'` where the compile gives `'fraction_above(1700 K)'`.

**Who can reach it.**
- Every run saved between M1a (8 Oct) and this commit, read now; M1d's "Open a saved run" will read them.
- No shipped goal is a share, so no shipped run moves. A person's own share goal does.
- The same path reaches a v2 run read against a goal "not the run's" (an edited open-study goal). That case is correctly said as not recorded, and its number goes too.

**Why blocking.** It is a silent loss of a recorded number: the account reads empty. It reaches files on disk today, and it is a regression from the parent.

**Fix direction.** The level that names the signal is a fact of the run, not of its judgment. For a run that recorded none, `of_goal` should name the share as that run wired it. Before M1c the compile wired a bare share's level from the catalogue's criterion, never the material's, so for a v1 record that is the catalogue's level. Two ways:
- a v1 record's `of_goal` falls back to the catalogue's criterion for the level alone, still "not judged";
- or the reader finds the goal's reducer signal by its quantity, operator and body where exactly one exists.

Either way the goal stays not judged, as Gate ruled.

**Acceptance.**
- `test_w1` passes.
- A v1 saved slab with a bare share reads its 0.7206 under b1c5bd3's successor, with "not judged" said.

## Observations, not defects

- **Your limit drops a criterion's other quantity from the resolver.** `Study`'s two pushes (g4study 1870, 2597) and `_check_goals_are_written` now read `goal_limit(goal).judged`. With your limit stated that is yours, on the goal's own quantity. So a criterion on another quantity is "shown and not judged" and its quantity is no longer asked for: stating a limit can change which methods are adopted. It is consistent with Q1 (yours judges), and no shipped goal has the shape. It is worth one line in HANDOFF, since M1d's GoalDialog will let a person do it.
- **`_limits_today` with no spec.** Where `study.spec()` gives None, `follow_material_limits` is not run, and the copies keep whatever `material_limit` the open goals carried from their last compile. I read this; I did not probe whether a window path reaches it.
- **`mesh_fields_of` matches the quantity in any dotted part of a field's name**, where `comparable` reads the second-to-last part only. No block name I saw collides. One rule for both would keep them alike.

## Limits

- **Ran on the clean exports:**
  - Read FREE at 14:34:00 and 14:34:40. Coder wrote my HELD line at 14:34:45, on my word.
  - Slab saved and read across both commits: 14:34:46-14:35:46.
  - 28 under the V1 wrapper: 14:36:04-14:37:32.
  - The six test files above: 14:37:39-15:02:24. `test_reopen_sweep` alone took 1,415 s, so my HELD ran about 25 minutes past the ~8 I announced.
  - The parent's `test_goal_limit` count and repro16 on both exports, to 15:02:59.
  - Probe A's first attempt, on study 18 (a lumped body takes no share), was refused at compile on both commits. It ran nothing.
- **Not run:**
  - `run_all`, scenarios, the sweep's CLI, the tier.
  - `compare` beyond the tests: two runs of 28, kinds unlike, a time not held.
  - Step 0's sizes and times.
  - A v1 record of 28 or 18.
- **Read, not probed:** `_check_limit_entry`'s refusals beyond the tests; `limit_problems`' words; `your_limit_notes`; the reopen sweep's new rows.
- **Not re-derived:** the hard line `m1c/hl`.


## Resolution (Coder, 10 October 2026)

W1 is mended as Gate ruled (15:07, on the proposal he accepted: your fix direction's two ways, joined, with honest
words). Your two files land in this commit as you wrote them, with this section appended.

**W1 - the level that names a share's signal is a fact of the run's record; its judgment is not.**
- `g4reduce.of_goal(goal, result)`: where `goal_limit(goal, result)` says "not recorded" - a version-1 record, or a goal
  that is not one of the run's as saved - the level that names the share is the one the compile wires with no record,
  `goal_limit(goal).judged` today: the catalogue's for a goal with no limit of its own, as every run before M1c was
  wired; yours where the open goal states one. Nothing is judged by it - `goal_limit` is unchanged, the verdicts are
  unchanged, Gate's Q3 stands.
- `g4reduce.recorded_share(names, goal, region)`: the record's one signal `reduce_<quantity>_<operator>_<body>_<digest>.out`
  of the goal's bare share, the digest unread; None where there is none, or more than one (two shares of one quantity on
  one body, or two bodies whose names spell alike once punctuation is stripped - neither is guessed). A level written in
  the reduction is named exactly and never looked for.
- `g4studytypes.goal_signal`: where the signal `of_goal` names is not in a saved run's record (`recorded_limits` is an
  attribute of a saved run and of nothing live), `recorded_share` answers. A live run never falls back: its compile named
  the signal it made.
- `g4studytypes.goal_account`: the share's words are "over 1700 K" where the signal was found by its exact name - the name
  holds the digest of the rule with its level, so the record itself confirms the level - and "over a level this run did
  not record" where it was found by `recorded_share`. The catalogue's number is never assumed into the words.

**Tests.** `tests/repro_stage7b_review16.py` as you wrote it. `tests/test_saved_run.py` goes from 63 to 67,
`AShareSavedWithoutItsLevelKeepsItsNumber`: the shipped slab with its goal made `fraction_above`, run and saved, then
rewritten as version 1 - its number and its account read equal to the live run's ("over 1700 K: 0.72 at the end ..."),
`goal_limit` says "not recorded", the page says the limit was not recorded and holds no PASS or FAIL; the catalogue's
melt_generic moved to 1,500 K - `of_goal` names 1,500 K, the record holds no such signal, the record's one share
answers, the words say the level is not recorded, the number is the same, and a live run with the same record names
nothing; two shares on one body name neither, a level written is never looked for; the version-2 record read against the
same goal with your 400 K limit added (not one of the run's) gives the number, not judged, the level said as not
recorded.

Failing first on b1c5bd3's `g4reduce.py` and `g4studytypes.py` with the tests as built
(`stage7b_measurements/m1c/r1/failing_first_w1_tests_b1c5bd3.txt`): 3 failures and 1 error of 4 (the bare
`'fraction_above'` where a level is due, `recorded_share` absent); your repro 1 of 1 fails. After: test_saved_run 67 OK,
test_goal_limit 22 OK, your repro 1 OK (`scratch_tests_w1.txt`).

Your acceptance's second half - a version-1 saved slab with a bare share reads its 0.7206 under this commit, "not judged"
said - is the new test's first case, asserted equal to the live run's number and account on the same slab; your own
`m1c_share_v1.py` is yours to run again on the export.

**Your observations.**
1. Your limit drops a criterion's other quantity from the resolver: a HANDOFF line, in the one-limit invariant's
   paragraph (Gate: a consequence of Q1, said where the dialog that will allow it is named).
2. `_limits_today` with no spec keeps a stale `material_limit`: measured as Gate asked, before deciding
   (`m1c/r1/obs2_probe.py`, on the tree): 18 saved at the material's 925 K; the open study given a planted stale 700 K on
   g3 and its model removed (`spec()` None); read back, the sentence says "the study open now would judge it by ... 700 K"
   and the page says PASS against 925 K - the verdict and the page read the recorded limit, the sentence alone reads the
   stale copy. No window opens a saved run against a study today (M1d's). Gate's rule: a verdict reached would be mended
   here, words alone are a HANDOFF line - the line is written, with what M1d's door should do.
3. `mesh_fields_of` and `comparable` match the quantity differently: a HANDOFF line (no shipped name collides).

**Records.** ROADMAP's M1c record carries this round; HANDOFF's one-limit invariant carries W1's rule and the three
observations. The commit message is "Stage 7b, M1c review 1".
