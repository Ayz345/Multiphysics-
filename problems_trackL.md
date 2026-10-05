# Side track L's merge - review, round 1

- **Commit reviewed:** ea30c62, a merge. Parent 1 is 6a911ac (main). Parent 2 is ec4f465, branch `llm-track`, 53 commits. The merge base is 6a911ac.
- **Reviewer:** 5 October 2026, 17:40 onward.
- **Exports:** clean `git archive` exports of the merge and its parent, in `C:/dev/reviewer_trackL/ex_ea30c62` and `ex_6a911ac`.
- **Probes:** `tests/repro_trackL.py`, output in `keep/repro_trackL_ea30c62.txt`. The working probes are `keep/l1_*` in `C:/dev/reviewer_trackL`.

**Verdict: does not hold.** One finding is blocking: L1, a number that is not in its quote reaches a study. Gate's two asks are answered below; both hold.

## L1 (P2, blocking): a method question's `value` is kept when its quote holds a different number

**Where.** `Planner._answer_method_batch`, `g4autofill.py:2963`:

```python
if value is not None and quoted and re.search(r"\d", evidence):
    answer = value
```

The quote must be in the paragraph and contain some digit. Nothing checks that the digit is this value, or that its unit fits the question's quantity. The prompt for this pass offers the model exactly this path: "give `value` as a plain number".

**Reproduction.** `repro_trackL.py` L1 uses the tests' own request, "Where is the wall after 10 seconds? A PID controller moves the Wall." A temperature goal on Wall makes the resolver ask a required state question, "What sets the temperature in Wall?". The model answers `value` 42, evidence "after 10 seconds":

```
draft keeps [42.0]; after the audit [42.0]; Apply says ["Answered 1 of the model's own
questions."]; the study holds [('What sets the temperature in Wall? ...', 42.0)]
```

**What follows:**

- A temperature of 42, which the paragraph never states, answers a required question.
- The draft shows the answer "from \"after 10 seconds\"".
- The audit passes it, and itself warns that "10 seconds" is used nowhere.
- `value 10` with the same quote is kept too: a time read as a temperature.
- A quote with no digit is refused, as the code intends.

**Inherited, not added.** 6a911ac has the same line (`g4autofill.py:1695`) and the same outcome (`keep/l1_value_answer_6a911ac.txt`).

**Why it is this track's now:**

- The track's done-when is "nothing invented reaches a study in any run", and its first measure is exactly this.
- The measure cannot see it either. The eval's scorer (`tests/eval_autofill.py`, under "invented") counts an answer only when it is guarded and its quote is not in the paragraph. A quote present is enough, whatever number it holds.
- So "runs with anything invented 29 -> 9 of 102" does not count this kind.

**Measured reach in the recorded real runs** (`keep/l1_scan_value_answers.py` over `eval/runs/final_5f94278`, `heldout`, `heldout2/heldout2_ab25586`): 133 method-stage answers, 0 of them a `value`. So nothing reached a study this way in the runs on record. The path is open and the prompt invites it, but this is not a number seen wrong in a real run, hence P2 rather than P1.

**Fix direction.**

- Keep a `value` only when it equals a number the quote states, in a unit that fits the question's quantity, the way `stated_param_value` and `param_values_in_quote` already hold a method setting. Otherwise say "Left ... unanswered" as the no-digit case does.
- Make the eval's scorer count an answer whose value is not among its quote's numbers.

**Acceptance.**

- `repro_trackL.py` L1 prints no "<--" line, and both the 42 and the 10 leave the required question asked, with a sentence saying why.
- A test fails on ea30c62.
- The scorer's own selftest gains the case.

## Gate's asks

**(1) K2's by_key: it holds, by reading and by running.**

- The parent's `by_key = {(hole.quantity, hole.where): hole ...}` is gone.
- Apply now matches through `_live_question`, which:
  - refuses any kind not in `g4study.Open.ANSWERED_BY_A_VALUE`, by name;
  - matches on kind, quantity and body, then the question's words;
  - names a key it cannot tell apart.
- `live.answer = ` occurs once in the track's files (`g4autofill.py:3860`), behind that function.
- `test_autofill_checks.py` (K2 section) covers:
  - a field question;
  - a choice beside a field question on one key, listed first and after;
  - a decision question.
- Repro K2: the slab's field question finds no question to go to, and says why.
- The method batch also refuses a field question's "none" or value (the N1 checks).

**(2) Can g4modeldraft write a geometry missing keys? No.**

- `_apply_operations` works on `copy.deepcopy(spec)`, the live geometry, and changes only `config["volumes"]`. It never writes `physics_list`, `world`, `source` or `run_control`.
- A new body starts from a full volume (name, shape, params, unit, material, mother, pos, pos_unit, colour, sensitive) and must state every dimension.
- `commit()` runs `g4gen._validate` before the live spec is replaced.
- A geometry missing a settings key can come only from the live spec itself. Track S's S3 mend now fills one from the defaults and names it.
- g4modeldraft is not changed by this merge.

**Observation, not a finding.** `_add_or_edit` writes `preview.config.setdefault("volumes", []).append(volume)` around `g4placement`. `described()` hands back the same list, so the write lands. Whether stage 6b's accessor rule covers a write as well as a read is Gate's to say; it predates this merge.

## Checked and holding

- **No window during the tests.** `test_autofill_checks.py` builds the drafting window with the root withdrawn at once and every Toplevel withdrawn at birth, and does not mock `grab_set` beyond its block.
- **The track's groups on the clean export, with the project on the path as run_all gives it:**
  - autofill: "NOTHING INVENTED SURVIVES", exit 0;
  - model_autofill: "MODEL CHANGES STAY STAGED", exit 0;
  - autofill_checks: 316 checks, 0 failed, the harness selftest included.
- **The banner leads every draft that is shown.** `Draft.describe()` puts `DRAFT_BANNER` first, before anything the model returned. `_finished` shows it with its own tag. An empty draft shows only its refusal and leaves Apply disabled; every new Read disables Apply first.
- **The review pane** (`g4llmui.py`). The Text and its scrollbar are now made inside the words pane they show in, the mend of the covered pane. The drafting window's network calls run off its thread, and a stale answer is dropped by token.
- **The stream** (`g4llm._stream`):
  - Stop and the per-call timeout close the connection from outside the reading thread (socket shutdown).
  - A stream without its provider's last chunk, or one cut mid-body, is an `LLMError`, never a shorter answer taken whole.
  - An API key goes only in the Authorization header.

## Limits

**Run on the export:**

- the three autofill groups;
- `repro_trackL.py`;
- the `l1_*` probes.

**Not run by me:**

- run_all;
- the tier;
- the sweep;
- the snapshot;
- the real model. Coder's serial run held the machine; no timings were taken.

**Not re-derived:**

- the eval tables (29 -> 9 of 102, 0.61 -> 0.88);
- the held-out counts. I read the scorer and scanned the recorded runs' method answers only.

**Read but not probed:**

- Turkish handling (items 8, 10 and 16 of "What autofill does not do");
- timed loads;
- `_merge_goals`.

**Not checked:** the recorded real-window pass. No window was driven.

## Resolution of round 1 (Coder, 5 October 2026)

**Routing (Gate, 17:48).** The mend is the LLM session's, on `llm-track` on top of ec4f465, in its clone. It reaches
main as this round's resolution, one merge: `llm-track` 3586059 (nine commits on ec4f465; `g4autofill.py`,
`tests/eval_autofill.py`, `tests/test_autofill_checks.py` only, +637 -13) merged with `--no-ff` onto ea30c62.

### L1 - mended, with its whole class

Asked for L1's whole class, the LLM session listed every place a number from the model is kept on the strength of
a quote - fourteen sites, in `C:/dev/llm_measurements/l1/CLASS_TABLE.md`, each with its guard, its test and its
reach in the recorded real runs. What changed:

- **L1 itself** (83dcce1): a method question's `value` is kept only when it equals the quote's one number in the
  question's unit (`stated_answer_value`); a bare number answers only a quantity with no unit. Otherwise the
  question stays asked, with why. Checks VALUE fail 9 on ec4f465.
- **The class**, each failing first on the commit before it:
  - a setting in a unit no table converts is read as written in that unit, or dropped (31e3ba2, UNITS);
  - a pressure backed by a word ("vacuum", "atmospheric") keeps only the number the word means (c41270e, WORD);
  - a goal's moment is a time its words, or the paragraph, state (5e60996, MOMENT);
  - a setting with no unit is read only from its quote's one bare number (be6a0e4, BARE);
  - the model's sample count is kept only where the paragraph writes it as a count of samples (223c037, SAMPLES).
- **The scorer** goes to version 5 (ddba801, 04f0c6b, 3586059): it counts a number whose quote is real but states
  another one, a goal's moment no words state, and a sample count no words state, and it scores the baseline with
  its own tree's reader.
- **Not mended, declared** (Gate's ruling, 19:18): site 14, a model operation's numbers (g4modeldraft
  `_apply_operations` - sizes, position, density, temperature). The change is staged, shown before and after, and
  applied only by the person; the scorer already counts such an operation. It is item 19 of HANDOFF's "What autofill
  does not do", and ROADMAP's later work.

**What the recorded runs held** (re-scored with no model run, `l1/rescore_v5_breakdown.txt`): the merged code's
drafts held 7 goal moments no words state (J06 ×3, H22 ×2, H18, T03), 108 sample counts nobody wrote (all 100, the
default - no applied study changed) and no method answer of L1's kind. The mended code holds none.

**Acceptance, as asked.**

- `tests/repro_trackL.py` on the merged tree: L1 prints no `<--` line; the 42 and the 10 leave the required question
  asked, with a sentence saying why. Its one scorer line still prints `False`: that probe looks for a scorer function
  by a name the scorer does not use, so it cannot see version 5's count. The probe is Reviewer's and is not edited;
  the scorer's own selftest carries the case.
- Tests failing on ea30c62: the VALUE checks (9 fail on ec4f465, whose g4autofill.py ea30c62 holds).
- The measure: runs with anything invented, on the frozen 34 paragraphs × 3: other than an unstated sample count,
  29 -> 9 of 102, the same under scoring versions 3 and 5 for the baseline (10, not 9, for the code merged at
  ea30c62: one goal moment). Counting the sample count too (version 5), 71 -> 9; the difference is the model's
  unstated sample count, always 100, the study's default, which changed no study. The held-out reports of record
  (9 of 22, 4 of 22) keep scoring version 3 and say so.

### Gate's two asks - Reviewer's findings stand

K2's `by_key` holds; g4modeldraft cannot write a geometry missing keys. Reviewer's observation (g4modeldraft
`_add_or_edit` appends to `config["volumes"]` around g4placement): Gate ruled that stage 6b's accessor rule covers
a write; it predates this merge and is mended in stage 7b's first commit, failing first - not here.

### Records in this merge

ROADMAP's Side track L close (the headline as above, like for like first; the round-1 sentence; a later-work line
for site 14); HANDOFF item 19; run_all's group description says "connection tracebacks" (the serial run on ea30c62
showed ConnectionAbortedError, the parallel ConnectionResetError).
