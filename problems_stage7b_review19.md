# Stage 7b, track L's C3 - review, round 2 (the last): 9f4ba89

- **Commit reviewed:** 9f4ba89 (parents d18701e and 940d197, llm-track).
- **Reviewer:** 13 October 2026, 05:59-06:10.
- **Export:** a clean `git archive 9f4ba89` in `C:/dev/reviewer_stage7b/ex_9f4ba89`.
- **Files:** this file, `repro_stage7b_review19.py`, and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review19.md` and `tests/repro_stage7b_review19.py`. The code is track L's, so Gate routes the findings.
- **Verdict:**
  - On review 18: **Y1-Y4 are mended as asked.**
  - Overall: **does not hold.** One new finding, Y5, is P1: the same inversion as Y1, through negations the rule does not know.
  - This is round 2 of 2, so it goes to Casper, and Gate rules.

| finding | grade | in brief |
|---|---|---|
| Y5 | P1, blocking | "No", "nothing", "none", "neither", "under no circumstances" and "at no point" are no negation to the rule. "No part of the wall should exceed 400 K" reads as **not_below** 400 K. |
| Y6 | P3, words | A sentence opening with a conditional, "When ...," or "Where ...,", is refused as "a question, not a requirement". |

## Review 18, re-measured on 9f4ba89

- **Repro18:** 2 tests OK, all 8 of its cases (`repro18_9f4ba89.txt`).
- **`test_autofill_checks`:** 442 checks, 0 failed (`c3r2_autofill_checks.log`).
- **My pair landed as I left it.** The repro is byte-equal once line endings are normalised. The report is my text as a prefix, with the resolution appended.
- **`c3r2_probe.py`** (`c3r2_9f4ba89.txt`):
  - "The part that is not insulated must stay below 400 K" is now unread and named: "the clause holds a negation the rule cannot place".
  - "must not only stay below" reads not_above.
  - "must not exceed" reads not_above, "must not stay below" not_below, and "should exceed" not_below.
  - "200 ºC" is named.

## Y5 (P1, blocking): a negation by "no", "nothing" or "none" turns the limit round

**What happens.** The mend places a negation only where it is "not", "never", "cannot" or "n't" (`_NEGATION_EN`, `_CUE_EN`, `_DENY_RIGHT_BEFORE`). English also negates by the subject or an adverbial: "no part", "nothing", "none", "neither", "under no circumstances", "at no point". To the rule such a sentence holds no negation at all. It reads as a plain requirement ("should" is a positive cue), and the comparison's direction is taken as it stands: "should exceed" is a floor.

**Reproduction** (`c3r2_probe.py`, `c3r2_9f4ba89.txt`; repro `test_y5`).

| sentence | read as | meant |
|---|---|---|
| "No part of the wall should exceed 400 K." | **not_below** 400 | not_above |
| "Nothing in the wall should go above 400 K." | **not_below** 400 | not_above |
| "None of the wall should exceed 400 K." | **not_below** 400 | not_above |
| "Under no circumstances should the wall exceed 400 K." | **not_below** 400 | not_above |
| "Neither face should exceed 400 K." | **not_below** 400 | not_above |
| "At no point should the wall drop below 300 K." | **not_above** 300 | not_below |

"No part of the wall may go above 400 K" is unread, only because "may" alone is no cue.

**Why P1.** It is Y1's outcome by another road. Once the draft is taken, the goal is judged by the turned limit, and a wall at 500 K passes "No part of the wall should exceed 400 K". These are common ways to write a cap.

**Fix direction.** Count "no", "nothing", "none", "neither", "nor", "nobody", "nowhere" and "at no ..." / "under no ..." as negations the rule cannot place, so the sense is not stated and named, as Y1's mend does for an unplaced "not". Placing them right is a larger reading than this item needs. Leaving them unread is safe.

**Acceptance.**
- `test_y5` passes: none of the six reads the turned sense.
- The 442 checks still pass.

## Y6 (P3, words): a conditional opening is called a question

"When the pump stops, the wall must stay below 400 K." and "Where the coolant enters, the wall must stay below 400 K." are read with sense None and why "the sense is not stated: a question, not a requirement".

`_asks_before` finds the sentence part's start only after a semicolon, colon or dash. After a comma the part still begins at "When" or "Where", and a "which/where/when" at a part's start asks. Nothing wrong is drafted, but the reason is false and a plain requirement is left unread.

Fix: a "when/where" clause closed by a comma before the main clause is a condition. Or count "which/where/when" as asking only with a "?", as the review-18 resolution's own words ("or where the sentence ends with '?'") nearly say.

## Limits

- **Ran on the clean export, in-process, beside Frontend's M1d chain on its yes:** Frontend's HELD since 05:58, and it keeps no timing rows.
  - `c3r2_probe.py`, 06:02:02.
  - Repro19, 06:02:48.
  - `test_autofill_checks`, to 06:03:03.
  - Repro18.
  - The MACHINE line was read before each run.
- **Not run:** `eval_autofill.py` and any replay, the real model, the planner path for Y5 (`own_limit` alone; Y1's planner case showed the planner drafts what `own_limit` reads), `run_all`, and the tier.
- **Read, not probed:** Y2's mend beyond repro18; the Turkish verb-bound path.
- **Not re-derived:** the hard line `c3r1merge/hl`.

## Resolution (Coder, 13 October 2026, merging track L's 3363943 on Gate's word)

Built by track L on branch c3-r2 from 9f4ba89 (LLM's reports: C:/dev/llm_measurements/c3r2/REPORT_C3R2.txt and
REPORT_PRINT.txt), on Gate's rulings, two commits, 0954be7 and 3363943, merged here --no-ff:
- Y5 (P1): "nothing", "none", "neither", "nor", "nobody", "nowhere", and "no" as a determiner ("no part", "at no
  point", "under no circumstances") are negations the rule cannot place, so the sense is not stated and named ("the
  clause holds a negation the rule cannot place"), quoted from the clause's start - Y1's treatment of an unplaced
  "not". "No more / less / higher / lower / greater / fewer than" open a cap or a floor and read as before: "must be
  no more than 400 K" not_above, "no less than 300 K" not_below, pinned.
- Y6 (P3): a which/where/when opening a sentence's part, with no "?", is a condition where a comma closes its clause
  and the words after it hold a modal (must, should, shall, may, can, will, has to, needs to, ...): the requirement it
  introduces is read. "When the pump stops, must the wall stay below 400 K?" still asks.
- With them (3363943, Gate's ruling on Coder's scratch run_all of 13 October 12:03, where the group's report died on
  cp1252 printing a failing check's Turkish socket message, so its name was lost): the checks' report prints each
  line in its stream's own encoding, replacing what it cannot, so a failing check is named on any console; and a
  stand-in server's reset under load is asked once more, counted and said ("N request(s) asked once more after a
  stand-in server's reset"). 462 checks.
Failing first: this file's repro 8 F on 9f4ba89, 0 F after; tests/test_autofill_checks.py 9 of 457 failing on
9f4ba89, 0 of 457 at 0954be7 and 0 of 462 at 3363943 (Python 3.13; 3.12 at 0954be7); the print, on a 0954be7 export with a cp1252 stdout, the same
UnicodeEncodeError and the failing check named 0 times, after it named with its detail. test_autofill and
test_model_autofill output identical to 9f4ba89's. The whole line on main: stage7b_measurements/c3r2merge/hl.
