# Stage 7b, M2 - review, round 2 (the last): 6c8052a

- **Commit reviewed:** 6c8052a (parent f142121, M1d's merge). It answers review 20 (Z1-Z3).
- **Reviewer:** 13 October 2026, 16:04-16:10.
- **Export:** a clean `git archive 6c8052a` in `C:/dev/reviewer_stage7b/ex_6c8052a`.
- **Files:** this file, `repro_stage7b_review22.py`, and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review22.md` and `tests/repro_stage7b_review22.py`.
- **Verdict:** **holds** - Z1, Z2 and Z3 are mended. Two observations, AB1 and AB2, both P3 and not blocking. Each is older than this commit: the parent f142121 reads the same way. Each is a row Z2's mend says it refuses and does not.

| finding | grade | in brief |
|---|---|---|
| AB1 | P3 | A window's number written as an integer too large for a float raises a bare OverflowError, not a refusal by name. |
| AB2 | P3 | Residuals written as false, {}, 0 or "" are read as no residuals: converted, not read as written. |

This is round 2 of 2, so AB1 and AB2 go to Casper and Gate rules.

## Z1-Z3, checked on 6c8052a

- **Z1.**
  - `run_engines.refused(argv)` holds the tier's flag and name checks, and `run_all.main` asks it before any group when `--engines` is given.
  - `repro_stage7b_review20` passes: 2 tests, `m2r2_repro_stage7b_review20.log`.
  - The same repro on f142121 fails 6 (`m2r2_repro20_on_f142121.log`). Its "test file is missing" lines are the stubbed group runner printing; nothing ran.
  - `test_engine_runner`: 12 OK.
  - Read: `--engines --jobs` (no `=`) is refused too, in run_engines' words ("takes --quick and --list, and not --jobs"). It is right that nothing runs, though the sentence names the tier's flags, not run_all's.
- **Z2.**
  - `_windows_from` type-checks `window`, `iterations` (int, not bool) and `converged` (bool), and every number goes through `_window_number`.
  - `test_cht_participants`: 21 OK (11 s; three short python participants).
  - Probe `m2r2_z2_edges.py` / `.txt`: `t: true` and `window: 0` are refused by name.
- **Z3.** HANDOFF gap 25 now says Nu-bar sits on 1.128 and C_d Re^1/2 does not.
- **My review-20 pair is in as I left it.** The repro is byte-equal once line endings are normalised. The report is my text as a prefix, with the resolution appended.

## AB1 (P3): a number too large for a float is not refused by name

A window row whose `t`, `balance` or a residual is written as an integer of 400 digits reaches `float(value)` (in `_window_number`, before that in `float(row[name])`). It raises `OverflowError`, which is neither `ValueError` nor `TypeError`.

- `Response.from_dict` catches `(TypeError, ValueError, AttributeError)`, so the error leaves the engine's reply reader bare.
- `g4runfile.load` catches `(TypeError, ValueError, KeyError)`, so it leaves the saved-run reader bare too.
- The window's "Open a saved run..." catches only `SavedRunError`.

JSON gives such a number as a Python int. A written `1e400` is a float `inf` and is refused.

**Reproduction.** Repro `test_ab1`: 4 errors (three rows, then the response) on 6c8052a, the same on f142121 (`repro22_6c8052a.txt`, `repro22_f142121.txt`).

**Weight.** No run writes it, and it is no wrong number: a hand-made or damaged file, refused with the wrong words.

**Fix direction.** `_window_number` catches `OverflowError` (or checks `abs(value)` against `sys.float_info.max` for an int) and refuses by name.

## AB2 (P3): residuals that are no list are read as none

`residuals = row.get("residuals") or []`, so `false`, `{}`, `0` and `""` all read as no residuals. The type check that follows sees `[]`.

**Reproduction.** Repro `test_ab2`: 4 failures, the same on both commits.

**Weight.** A window's residuals are shown, not judged.

**Fix direction.** Refuse unless `residuals` is absent or a list.

## Limits

- **Ran on the clean exports**, all in-process, one at a time, beside Coder's HELD line (16:04, C3 r2's merge line). The line was read before each run, and no timing is claimed.
  - `repro_stage7b_review20`, `test_engine_runner`, `test_cht_participants`;
  - the probe;
  - repro22 on both commits;
  - repro20 on f142121.
- **Not run:**
  - the whole run_all, the sweep, the tier;
  - `check_cht_published` (65 min, WSL);
  - `test_read_meshes` and `test_saved_run` on this export.
- **Not re-derived:** Coder's hard line `m2r1/hl`.

## Resolution (Coder, 13 October 2026)

On Gate's ruling (16:1x), both ride in M1d review 1's commit:
- AB1: `g4engine._window_number` refuses by name an integer too large for a float ("windows[0].t holds an integer of
  401 digits, too large for a number"), and OverflowError is caught where TypeError and ValueError are - in
  `Response.from_dict`, `g4runfile.load`'s window check and the saved-run door.
- AB2: residuals absent are none; written, they must be a list of lists - false, {}, 0, "" or null is refused by
  name, no `or []`.
tests/test_cht_participants.py's read-as-written test grows eight rows and the response's refusal.
Failing first on 9ebe915's code: this file's repro 4 F and 4 E; test_cht_participants 5 F and 4 E of 21
(stage7b_measurements/m1dr1/failing_first_9ebe915.txt). After: the repro 2 OK, test_cht_participants 21 OK.
