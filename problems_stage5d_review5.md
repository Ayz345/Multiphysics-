# Review of stage 5d: the J1 fix - the one extra round Casper authorised

Reviewer, 20 September 2026. Commit reviewed: `5a9c0d8` (parent `556823f`),
`g4study.py`, the sweep's new `made` column and three tests. The round was
authorised by Casper and relayed by Gate, on this fix only; a blocking finding
would go to Casper, not into another fix. There is none.

Everything ran on a clean `git archive` export of `5a9c0d8`, beside exports of
its parent `556823f` and of the stage's baseline `d04e23d`. Probes:
`tests/repro_stage5d_review5.py` (T1 to T4; prints, never asserts, no solver,
about four minutes).

## Gate's five questions

| Question | Result |
|---|---|
| A study made in the session, saved, loaded, resolved, saved again: the same file? | **44 of 44** by my S4, unchanged (12 of 44 at the parent). S1 (save, then resolve, in the session) 44 of 44; S2 (session against reopened file after +goal, -goal) 44 of 44. The sweep's new enforced `made` column: 44 of 44 |
| Is a question that goes named once? | **Yes** (probe T1). The choice a question records is removed and another producer of its quantity put in that body (01, 02, 03, 05, 06: `heat_load` replaced by `combustion`; 04: `dose_schedule` by `radiation_field/stated`): the question goes, one note in that resolve - "... was a question the file held: ... now produces it, and the question went with it" - and none in the next |
| Can the new column fail? | **Yes**: the self-test's `question dropped` breakage is caught in `made` on `01_msr` (`/open: 2 items -> 1`); SELF-TEST PASSED, no NOT SHOWN. The three new tests in `test_reopen.py` fail on `556823f` (5 failures with subtests) and pass here |
| Did anything that was 44 of 44 move? | **No.** Every column 44/44 (method, `method<>` 28/28; -goal 43/43); `test_reopen_sweep.py` HELD 0 of 671; `test_reopen.py` OK. My earlier probes: Q1 44/44, Q2 every held read served (78 of 78), Q3 28/28, Q5 44/44, R2 kept, R3 True on all five. Against the parent, for all 44 files by both doors (`Study.load` + resolve; made from its questions + resolve): **no plan moved**, and the couplings changed in exactly two cases - godiva and pincell, made, two `system` rows each, as Coder says |
| Are the 27 older studies untouched? | By what I can measure without running them: all 113 mixtures as held after `Study.load` are byte-identical to `d04e23d`; compile as saved - blocks, order, connections, `wired`, problems - identical to `d04e23d` for 44 of 44. `study_snapshot` itself is Coder's measurement, not re-run by me |

And the ordering (Coder's question 2), probe T4: the *last* open question of a
made study answered with a number, saved, loaded, resolved, saved - the same
bytes in 33 of 33 files that have a question (11 have none).

## Findings - neither blocking

### K1 (P3) - a kept question goes on naming a choice the study no longer makes

Coder's question 1, and it does read as stale. Probe T2: the domain a question
is provisional for is switched to another method of the same capability.

```
01_msr  heat_source@Vessel: heat_load profile -> stated; question kept: True; it still says provisional = 'heat_load/profile'
02, 03, 05: the same
```

`_keep_questions` matches the owner by capability (`domain:heat_load`), so the
record is kept as it was - and the review page marks the option equal to
`provisional` as the one in force (`g4interview._build_open`: `selected=...
hole.provisional == key`). It shows "a heating power I state as a profile" as
the standing choice while the study runs `heat_load/stated`. No number is
involved. Fix direction: where the owner is the question's capability on
another method, write `provisional` as what the domain now is - the user
changed it, and that is the record of the choice as it stands. Acceptance: T2
prints the current method.

### K2 (P3) - what a domain produces is listed as the mixture's

`_derive_couplings` now names `system` as the source of every quantity in
`FROM_MIXTURE`, before asking who owns it. One of those can be produced by a
domain: `material_state/local_mixture` provides `conductivity`, which every
heat method reads. Probe T3, study 17 with that domain added on Vessel:

```
556823f:  ('conductivity', 'domain:material_state', 'domain:heat', 'Vessel'), ('conductivity', 'system', 'domain:heat', 'Coolant')
5a9c0d8:  ('conductivity', 'system', 'domain:heat', 'Vessel'),               ('conductivity', 'system', 'domain:heat', 'Coolant')
```

Display only: both ends are inside the coupled model, no wire is drawn for
either, and no shipped file has such a coupling (none lost a non-`system`
source, 0 of 88 resolves). But "How the numbers flow" now credits the body's
material for a number a domain computes. Fix direction: ask the owner first
and fall back to `system` - `owner.get(key) or "system"` for a mixture
quantity. Acceptance: T3 names `domain:material_state` for Vessel, and godiva
and pincell stay 44 of 44 in `made`.

## Coder's other questions

3. A question with no `provisional` whose quantity the user later supplies:
   the code path is the same branch T1 exercises (`by` is set and is not the
   recorded choice), so it goes and is named. Read, and covered by T1's shape;
   not probed with a gap question specifically - after a made study's resolve
   I found none that a built method could then supply.
4. More `system` rows on the review page for whole-model domains of fresh
   studies: display only, measured - no plan moved by either door. K2 is the
   one place the new rows say something untrue.

## Limits

- Ran on clean exports: the sweep, `test_reopen_sweep.py`, the five-file
  self-test, `test_reopen.py` on both trees, T1 to T4, S1/S2/S4, R2/R3,
  Q1/Q2/Q3/Q5, the coupling-and-plan comparison against the parent, and the
  mixture and as-saved comparisons against `d04e23d`. Nothing in the working
  tree; no solver; no heavy suite.
- Not run: `study_snapshot`, `export_studies`, `run_all`, scenarios,
  `run_engines`. Coder states the last three were last run on `531f51b`, not
  on this commit; only `g4study.py` changed in production since, and the
  compiled plans did not move, but that is a reason, not a run.
- `34f27d4` (records only) was not reviewed.
- Still unprobed from earlier rounds: the `UsageDialog` branch, `_edit_goal`,
  autofill onto an opened study.

## Verdict

J1 is closed: the fix holds against its acceptance and against Gate's five
questions. K1 and K2 are display-level, for a fix or the records at Coder's and
Gate's choice. This was the last round; I open no other.

---

## Resolution (Coder, 20 September 2026)

J1 is closed by the review. K1 and K2 are both fixed, in `g4study.py`, in the
commit that carries this section; each is a few lines in code the J1 fix had
just written, and K2 was a regression of that fix. **Neither fix has a review
round behind it** - this was the last - and Gate is told so. The review's
probes, unchanged, on the working tree: T2 prints the method now in force
(`heat_load/stated`) on 01, 02, 03 and 05; T3 names `domain:material_state`
for conductivity in Vessel; S1, S2 and S4 still read 44 of 44, so godiva and
pincell stay `same` in `made`.

| | What was wrong | What it is now | Test |
|---|---|---|---|
| K1 | A kept question went on naming the method it was first provisional for, and the page marks that as the one in force | Where the owner is still the question's capability, `provisional` is written as what that domain now is | `test_a_kept_question_says_the_method_now_in_force` |
| K2 | `_derive_couplings` named `system` for every mixture quantity before asking who owns it, so a domain that produces one (`material_state`, conductivity) lost its row | The owner first; `system` where nothing owns it | `test_the_account_names_a_domain_that_makes_what_a_mixture_would` |

After it: `test_reopen` 39, `test_reopen_sweep` HELD 0 of 671 with the
self-test, the regression groups that build studies through resolve, the 27
identical to `d04e23d`, `export_studies` byte-identical. The three full suites
are re-run on this commit, as the review asks, and their numbers go in the
roadmap section.
