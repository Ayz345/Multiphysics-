# Stage 8, M2 - review, round 2 (the last): 21747c6

- **Commits reviewed:** e310ceb..21747c6: b7a9f81 (review 34's file), abdf287 (review 35's file) and 21747c6 (AJ1's mend), on Gate's ruling of 14:37 (GATE_M2_R1_RULING_8.md).
- **Reviewer:** 19 October 2026, 14:41-14:43. The MACHINE line read FREE since 14:38. One light run on my own export (`C:/dev/reviewer_stage7b/ex_21747c6`). **No timings are claimed.**
- **My files as left:** `problems_stage8_review34.md` and `problems_stage8_review35.md` are byte-identical to keep's.
- **Verdict:** **holds. AJ1 is mended; nothing new.** No repro. M2's review closes from my side.

## AJ1, as mended

- **The diff** `21747c6~1..21747c6` is one line of `examples/engines/krusty/PROVENANCE.md`, the shim pan's bullet: 1 insertion, 1 deletion, nothing else.
- **The bullet** equals the text in Gate's ruling section 2, character for character, after joining its wrapped lines (my script, against `GATE_M2_R1_RULING_8.md`). It now says:
  - "our model's bias", in cents and in k, for both placements;
  - "each beyond the sealed 2u band";
  - "neither chosen by its k".
- **Untouched:** the three DOIs (each present once, before and after) and the numbered list (19 entries, before and after). The blob's line endings are as in the parent (LF in the blob both times).
- **The group that reads the file:** `test_krusty_example` gives 7 OK on a clean export of 21747c6 (`s8_m2r2_krusty_example.txt`).
- **The scan's selection:** Coder's `SELECT_abdf287.txt` selects run_all's krusty_example alone (0 of 22 scenarios, 0 of 43 engines). I read it and did not re-run it. Gate ruled no whole line for a words-only change.

## Not run

`hardline_select` and every other group. Nothing executable changed in these three commits.
