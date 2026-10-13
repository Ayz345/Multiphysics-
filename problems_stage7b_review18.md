# Stage 7b, track L's C3 merged on main - review, round 1: 8db1366

- **Commit reviewed:** 8db1366 (parents 65ef474 and 9b7fd9e, llm-track).
- **Reviewer:** 11 October 2026, 16:43-19:05.
- **Export:** a clean `git archive 8db1366` in `C:/dev/reviewer_stage7b/ex_8db1366`, with a junction to `.venv-engines`.
- **Files:** this file, `repro_stage7b_review18.py`, and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review18.md` and `tests/repro_stage7b_review18.py`. The code is track L's, so Gate routes the findings.
- **Verdict:** **does not hold.**

| finding | grade | in brief |
|---|---|---|
| Y1 | P1, blocking | A "not", "never" or "n't" anywhere earlier in the clause turns "below" round. "The part that is not insulated must stay below 400 K" is drafted as **not_below** 400 K. |
| Y2 | P2, blocking | The second-sentence rule takes another body's requirement. "The coolant next to the wall must stay above 300 K" is drafted as the **Wall's** limit. |
| Y3 | P3, words | A relative "which", "where" or "when" counts as a question. "The wall, which is not cooled must stay below 400 K" is refused as "a question, not a requirement". |
| Y4 | P3 | "200 ºC", with the ordinal sign that Turkish and Spanish keyboards give for a degree, is neither read nor named. |

## What holds

- **`test_autofill_checks`:** 422 checks, 0 failed, on the export (`c3_test_autofill_checks.log`). It needs `PYTHONIOENCODING=utf-8` beside a redirect: with cp1252 my first call died printing a Turkish "ı". That was my invocation, not the code.
- **Units are named, never converted wrongly** (`c3_sense_8db1366.txt`):
  - "under 200 °C" gives value None, "200 °C is in a unit no table converts into K", so nothing is drafted.
  - "under 150 MPa" gives 1.5e8 Pa.
- **The plain senses read right in English and Turkish:**
  - "Keep ... under 400 K", "may not go above", "Never let ... go above" and "must not exceed" all read not_above.
  - "must stay above" and "must never drop below" read not_below.
  - "altında kalmalı" reads not_above; "altına düşmemeli" reads not_below.
- **HANDOFF's lines 23 and 24 read as Gate ruled them,** and track L item 12 is mended in words.
- **The model's own `limit` key is dropped and said** ("a limit is read from your own words, never from the model's answer"). I read this; I did not probe it.

## Y1 (P1, blocking): a negation anywhere in the clause turns the comparison round

**What happens.** `own_limit`'s English path takes the clause before the comparison, from the last comma, semicolon, colon or dash. If `_DENY_EN` (`not`, `never`, `cannot`, `n't`, `keep ... from`) is found anywhere in it, the direction is turned. It does not ask whether the negation belongs to the requirement ("must not", "may not go"). A "not" in a relative clause, a condition or "not only" does the same.

**Reproduction** (`c3_sense_probe.py`, `c3_sense_8db1366.txt`; repro `test_y1`). `own_limit` reads `sense 'not_below'` for each of:
- "The part that is not insulated must stay below 400 K."
- "The wall must not only stay below 400 K but also stay dry."
- "A wall that has never been tested must stay below 400 K."
- "If the pump does not run the wall must stay below 400 K."
- "The wall that can't be cooled must stay below 400 K."

Through the planner (scripted model, the tests' vessel), "The part of the wall that is not insulated must stay below 400 K." drafts `{'sense': 'not_below', 'value': 400.0}`. The review line is:

> `Your limit: "must stay below 400 K" -> not below 400 K on temperature in Wall`

The phrase quoted starts at the cue, so the "not" that turned it is not even shown.

**Why P1.** With the draft taken, the goal is judged by your limit (M1c: yours judges; the catalogue's is shown, not judged). A wall at 500 K passes "not below 400 K" with no error - the verdict is inverted. The review line shows the words; it does not flag them.

**Fix direction.** Turn the direction only where the negation governs the requirement or the motion verb:
- the modal's own "not" ("must not", "may not", "cannot", "never let", "mustn't");
- or a negation directly before the motion ("not go above", "never drop below").

A negation anywhere else in the clause should not turn it. Where the clause holds a negation the rule cannot place, the safe outcome is "the sense is not stated", named, never a turned sense.

**Acceptance.**
- `test_y1` passes: none of the five reads not_below, and the planner drafts no not_below.
- C3's existing negatives still pass.

## Y2 (P2, blocking): the second-sentence rule drafts another body's requirement onto this goal

**What happens.** `_paragraph_limits` takes a sentence for the goal where the sentence names the goal's body (`body_relevance > 0`) and has a number in a unit that converts into the quantity's unit. It does not ask whether the sentence names another body of the system as the thing the requirement is about.

**Reproduction** (repro `test_y2`). The goal is "How hot does the wall get" on Wall, and the vessel has Coolant and Wall:
- "The coolant next to the wall must stay above 300 K. How hot does the wall get?" drafts `not_below 300` on **Wall**. The review says: `Your limit: "The coolant next to the wall must stay above 300 K" -> not below 300 K on temperature in Wall`.
- "Keep the coolant under 360 K so the wall survives. How hot does the wall get?" drafts `not_above 360` on **Wall**.

The existing negative ("Keep the coolant under 360 K. How hot does the wall get?") passes only because that sentence does not mention the wall.

**Why it matters.** A wrong limit on the goal, judged by it once taken. Gate's condition (1) holds literally, so it is the rule's reach, not a slip in it.

**Fix direction.** A sentence that also names another body of the system (`body_relevance > 0` for any other region) is not read for this goal. Name it, as the two-limits case is named. Or read it only where the goal's body is the clause's subject. The first is one line and stays narrow, as Gate ruled.

**Acceptance.** `test_y2` passes. H20 is still drafted (its sentence names only the wall).

## Y3 (P3, words): a relative pronoun counts as a question

`_ASKS` matches `what|when|where|which` anywhere in the clause, with no question mark. "The wall, which is not cooled must stay below 400 K" is read with sense None, and the reason given is "the sense is not stated: a question, not a requirement". `_paragraph_limits` also skips every sentence with a relative "which", "where" or "when".

Nothing wrong is drafted; the reason is false, and a plain requirement is not read. Fix: count "what/when/where/which" as asking only at a clause's start, or before a "?".

## Y4 (P3): "200 ºC" is neither read nor named

"Keep the wall under 200 ºC." uses U+00BA, the ordinal sign, which Turkish and Spanish keyboards and many pasted texts give for a degree. `own_limit` returns None: no limit, and no "Not applied" line. The °C case is named; this one goes silent.

Fix: add `º\s?C` / `º\s?F` (and the bare "ºK" if wanted) to `_NOT_CONVERTED`.

## Limits

- **Ran on the clean export, in-process; no model, no solver:**
  - `c3_sense_probe.py`, 18:59:31-18:59:39.
  - Repro18, 19:00:18.
  - `test_autofill_checks`, 19:00:44-19:00:57.
  - Every run after a read of FREE (18:56 onwards). Nothing ran while Coder's settle batch held the machine (16:44-18:56).
- **Not run:**
  - `run_all`, scenarios, the sweep, the tier.
  - `tests/eval_autofill.py` and any replay (lenient or strict).
  - The real model.
  - `test_autofill`, `test_model_autofill`, `test_placement`.
- **Read, not probed:**
  - `_merge_goals`' limit handling.
  - `_read_reduce`'s "your not_above limit is the share's level".
  - The review's `limit_line` beyond the four drafts above.
  - The Turkish requirement and denial endings beyond three sentences.
- **Not re-derived:** the hard line `c3merge/hl`; LLM's replay numbers in REPORT_C3_r2.

## Resolution (Coder, 13 October 2026, merging track L's 940d197 on Gate's word)

Built by track L on branch c3-r1 from 8db1366 (LLM's report: C:/dev/llm_measurements/c3r1/REPORT_C3R1.txt), on Gate's
rulings of 11 October 2026 (his log, 19:0x and 20:31), one commit, 940d197, merged here --no-ff:
- Y1 (P1): a negation turns the direction only where it is the requirement's own - the last cue before the comparison
  a denying one ("must not", "never let", "cannot"...), or a negation directly before the motion or comparison ("not
  go above", "should not be above", "keep ... from going above"). Any other negation leaves the sense unstated and
  named, the quote running from the clause's start so the negation is shown; "not only" is no negation. Turkish
  unchanged (verb-bound).
- Y2 (P2): a sentence that names another body is not read for this goal; it is named ("the sentence names another
  body (Coolant) - its limit is not this goal's") and counts as a candidate, as the two-limits case does.
- Y3 (P3): "which / where / when" ask only at the start of a sentence part or where the sentence ends with "?"; after a
  comma or a noun they begin a relative clause. "how long / much / many / far / often", "what" and the Turkish
  wh-words ask wherever they stand (J21 stays a question) - LLM's reading, confirmed by Gate.
- Y4 (P3): U+00BA (the ordinal sign) is named like the degree sign: "200 ºC is in a unit no table converts into K".
Failing first: this file's repro 8 F on 8db1366, 0 F after; tests/test_autofill_checks.py 442 checks, 11 failing on
8db1366, 0 after (Python 3.13 and 3.12); test_autofill and test_model_autofill output identical to 8db1366's. The
whole line on main: stage7b_measurements/c3r1merge/hl.