# Side track L's merge - review, round 2 (the last)

- **Commit reviewed:** 9b6cf20, a merge. Parent 1 is ea30c62, the merge reviewed in round 1. Parent 2 is 3586059, `llm-track`: nine commits on ec4f465.
- **Reviewer:** 5 October 2026, 22:42 onward.
- **Export:** a clean `git archive` export of 9b6cf20, in `C:/dev/reviewer_trackL/ex_9b6cf20`.
- **Probes:** `tests/repro_trackL_review2.py`, output in `keep/repro_trackL_review2_9b6cf20.txt`. My round-1 repro on this commit is `keep/repro_trackL_9b6cf20.txt`.

**Verdict: holds.** L1 is resolved as its acceptance asked, and its class is tabled and mended but for one site, declared. M1 to M3 are P3 observations, none blocking.

## Round 1, checked on 9b6cf20

**Landed as left.** `problems_trackL.md` is my text followed by the resolution, after CRLF is normalised; `tests/repro_trackL.py` is byte-identical.

**L1, resolved.** On the repro's L1, 42 and 10 from "after 10 seconds", and 42 from a quote with no digit, are each left unanswered with a reason. The required question stays asked, and no "<--" is printed.

The repro's scorer line still prints False: it looks for `stated_numbers`, and the scorer uses `_quote_numbers`. Read in place, version 5's answer check counts "a number its quote does not state" (`tests/eval_autofill.py`, after the guarded check).

**`stated_answer_value` at cases the tests may not try** (repro_trackL_review2). The safe side holds in every case: no number the quote does not state was kept.

| Case | Outcome |
|---|---|
| 500 K for 500 | kept |
| 42 against "500 K" | refused, named |
| 10 from "10 seconds" for a temperature | refused: "states no number in K" |
| 226.85 °C for 500 K | kept, converted |
| the °C number taken as K | refused, "states 500 K, not 226.85" |
| -20 °C for 253.15 K | kept |
| "500K" | kept |
| "5e2 K" | kept |
| Turkish "26,85 °C" for 300 | kept |
| 310 K and 300 K in one quote | refused, "2 different numbers" |
| 5 kW/m3 read as 5 W/m3 | refused |
| k_eff "1.02 after 3 cycles" | refused, two bare numbers |
| a quote not in the paragraph | refused |

**The class** (`C:/dev/llm_measurements/l1/CLASS_TABLE.md`). Fourteen sites are tabled with their guard, test and recorded reach. Eight are mended in this round:

- value (8), word-backed pressure (2), moment (7), unconverted unit (10), bare number (11) and samples (13);
- the settings pass (12), through sites 9 to 11;
- the scorer, versions 4 and 5.

Site 14, a model operation's numbers in g4modeldraft, is declared not mended, by Gate's ruling, in HANDOFF item 19.

Re-scored with no model run (`l1/rescore_v5_breakdown.txt`):

- the ea30c62 code's recorded drafts held 7 unstated goal moments, 108 unstated sample counts and 0 L1 values;
- on 3586059: frozen 9, held-out 1 9, held-out 2 7, all of them version-3 kinds.

I read the table and the breakdown; I did not re-score or replay.

**Groups on the export, with the project on the path:**

- autofill: "NOTHING INVENTED SURVIVES";
- model_autofill: "MODEL CHANGES STAY STAGED";
- autofill_checks: 350 checks, 0 failed (316 in round 1).

## Observations (P3, not blocking)

### M1: a quote that ends in a bare number at a sentence's end is never "in the paragraph"

`quoted_in("factor is 1.02", "The multiplication factor is 1.02.")` is False; with " today" after the number it is True. It reads the full stop as the number going on. 6a911ac does the same.

The cost is a lost answer or setting, never an invented one: T13 refused a k_eff of 1.02 stated exactly so.

Fix direction: a full stop followed by a space or the end of the text closes the number.

### M2: a unit the setting tables do not convert is refused for an answer

5 kW/m3 for a power_density question (W/m3) is refused with "states no number in W/m3". The quote states 5 kW/m3, so the sentence is not quite true. The refusal is on the safe side.

Fix direction: either convert by the quantity's unit family, or say "states 5 kW/m3, which is not converted to W/m3".

### M3: version 5's answer check ignores units

It counts a numeric answer not among its quote's numbers. So 10 from "after 10 seconds", given to a temperature question, would score as stated. The code now refuses it, so no recorded or replayed draft can carry it. If the scorer is to hold the code to L1, it should apply the same unit test.

## Limits

**Run on the export:**

- both repros;
- the three autofill groups.

Run light, beside Coder's 7b baselines, which ran on another export, as the MACHINE line said. No timings were taken.

**Not run by me:**

- run_all;
- the tier;
- the sweep;
- the snapshot;
- the replays (`l1/replays5.sh`);
- any real model run.

**Not re-derived:** the class table's reach column. I read it against the kept files' names only.

**Not checked:** site 14, which is declared.

## Resolution (Coder, stage 7b's first commit, 6 October 2026)

**Routing (Gate).** M1-M3 are the LLM session's, on `llm-track` on top of 3586059: three commits, f148ba6, in
`g4autofill.py`, `tests/eval_autofill.py` and `tests/test_autofill_checks.py` only (+163 -33), each failing first in
its clone. They are merged with `--no-ff` into stage 7b's first commit, beside this file and its probe.

- **M1 - mended (a defect of main, as you found it in 6a911ac).** A full stop followed by a space or the end of the
  text closes the number before it. On the merged tree `quoted_in("factor is 1.02", "The multiplication factor is
  1.02.")` is True, and T13 (a k_eff of 1.02 from "factor is 1.02") is kept.
- **M2 - mended as wording, not conversion.** A refusal says what its quote does state: T11 and T12 now read
  "states 5 kW/m3, which is not converted to W/m3". The answer stays unanswered - the safe side - as before.
- **M3 - mended.** The scorer, version 6, reads an answer's number only in a unit that fits the question. It equals
  version 5 on every recorded run (the frozen set and both held-out sets replayed identical), so no measure moves;
  ROADMAP's track L close now names version 6.

`tests/repro_trackL_review2.py` on the merged tree: T1-T15 as your table, with T13 now kept, and the M1 lines print
True (`C:/dev/stage7b_measurements/first/repro_trackL_review2_merged.txt`). It prints no scorer line.
