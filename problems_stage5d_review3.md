# Review of stage 5d, milestone 3: the save fixed point, the enforcing sweep, and the second review resolved

Reviewer, 19 September 2026. Commits reviewed: `f7414b3` (parent `16a5d10`),
`315fe74`, `c421df6`. Milestone 3, round 1. This also closes milestone 2: its
findings G1 to G3 are resolved in `c421df6`.

Everything ran on a clean `git archive` export of `c421df6` outside the working
tree, beside a clean export of `d04e23d`. Probes:
`tests/repro_stage5d_review3.py` (R1 to R3, and `--mixtures`; prints, never
asserts, no solver, about two minutes).

## Re-measured

| Claim | Result |
|---|---|
| every column 44/44 (method and `method<>` 28/28, -goal 43/43), `kept` and `fixed` included | reproduced exactly |
| `tests/test_reopen_sweep.py`: self-test, `--enforce` on 44, empty list is not a pass | reproduced: `HELD: 0 of 627 checks are not same`, OK |
| `tests/test_reopen.py` | passes |
| G1: my Q3 28 of 28 | reproduced |
| G3: my Q5 44 of 44 | reproduced |
| G2: my Q7 extends neither of 02's two `gas_release` domains | reproduced, and it still compiles |
| **What is computed with is untouched** by the `Mixture` change | measured, not taken from the docstring: all 113 mixtures of the 44 files, as held after `Study.load`, written with `repr`, are byte-identical between `d04e23d` and `c421df6` |
| compile as saved did not move | blocks, their order, connections, `wired` and problems identical for 44 of 44 between `d04e23d` and `c421df6` (notes aside) |
| a changed composition is written as changed (R1) | two fractions swapped in place after reading: the save writes the new ones and they read back as held, in all six files tried. The guard falls back to the held fractions whenever they are not exactly what normalising the file's gives |

## Findings

### H1 (P2, blocking the done-when) - a body the user named is taken away with a goal, and nothing says so

**Where.** `Domain.extended` is cleared only at the top of `Study.resolve`,
which first strips every extended body from `where`. `_add_phenomenon` on a
capability already there sets `existing.where, existing.pinned = where, True`
and leaves `extended` as it was.

**What it does (probe R2).**

```
01_msr: thermal_stress stated ['Vessel'], extended to ['Vessel', 'Core'] (extended=['Core'])
    the user names ['Vessel', 'Core'] in the dialog -> where ['Vessel', 'Core'], pinned True, extended ['Core']
    the goal removed -> where ['Vessel']   (the chosen body is GONE); notes naming it: 0
10_gas_turbine: the same, with Coating
```

A goal extends the stated stress domain to Core. The user then opens "Add a
phenomenon", sees the domain on Vessel and Core, and confirms those bodies -
now their own choice, pinned. Removing the goal takes Core away, with no note.

**Why now.** It is the stage's rule broken by the fix for G3: a choice the
user made, dropped because of something it no longer depends on, and not
named. The sequence is three clicks on the review page. Stage 6 will put
painted faces on exactly these domains.

**Fix direction.** A body the user names is not an extension: clear it from
`extended` wherever `where` is set by hand (`_add_phenomenon`; anything else
that assigns `where`). Or make `extended` derived rather than remembered -
what the goals ask beyond what was stated or chosen.

**Acceptance.** R2 reads `kept` in both files; a test does the three clicks;
the sweep's `+-goal` column, or a sibling, names the body in the dialog
between the two edits.

### H2 (P3) - after a save, the session and the file it wrote are two studies

**Where.** `Domain.extended`, `Open.stated` and `Study._file_asked` are memory
only, and `Study.save` refreshes none of them.

**What it does (probe R3).** The same next edit, in the session that saved
and in the saved file reopened:

```
01_msr   +goal, save, -goal:                 session has thermal_stress on (Vessel,)   reopened has (Vessel, Core)
10_...   the same
19 05 02 method changed, save, changed back: reopened has an adopted heat_load; the session does not
```

Each side is defensible alone - the file states what was saved; the session
remembers what was derived. Together they mean a person who saves and carries
on gets another study than one who saves, closes and comes back. At milestone
2 this was measured equal (Q1, 44 of 44); the two new memories are what
separate them.

**Fix direction.** Let a save be the moment of statement: after `save`, mark
what was written as stated (domains, questions, extensions folded in), so the
session continues as the file would. Or record it as a decision in the
roadmap section, with R3 as its measurement.

## Coder's decisions

1. **D3a handed to stage 6.** No objection from the review: the 13 refusals
   are asserted by name in `D3_REFUSED`, an unlisted refusal of the
   resolver's own choice fails, and a mended one fails until delisted - the
   list cannot hide a new one. Whether the hand-over meets Gate's three
   conditions is Gate's.
2. **Removing a goal releases nothing a file stated.** Agreed, and the
   measurement behind it (20 of 44 files would list a domain that does act)
   is the right reason.
3. **`_file_asked` is not G1 in another coat.** It grows only from questions
   read from a file, or re-asked with the same (quantity, place, why) as one;
   nothing a session raises can enter it. Q3 reads 28 of 28. Its one cost is
   H2.

## What is not a defect

- The `moles` read of a stated domain being neither held nor walked: it is
  classified (`FROM_BODY`), the reason is written where it is decided, and a
  new study's resolve is unchanged (`fresh` 44/44).
- `_components_to_write` comparing floats exactly: that is what makes it safe -
  any doubt writes the held fractions.

## Limits

- Ran on clean exports: the sweep, `test_reopen_sweep.py`, `test_reopen.py`,
  Q3/Q5/Q7, R1 to R3, the mixture dump and the as-saved compile on both trees.
  Nothing ran in the working tree; no solver; no heavy suite.
- Not run: `study_snapshot`, `export_studies`, `run_all`, scenarios,
  `run_engines`. Study 28's 1.9e-15 against a self-scatter of 8.7e-15 is
  Coder's measurement, recorded here, not mine.
- Read, not probed: the `+-goal` and `method<>` columns' code and their two
  self-test breakages (they ran and passed); `_say_answers_gone`; the
  `UsageDialog` branch; `_edit_goal`; autofill onto an opened study.
- My first run of R1 and `--mixtures` had a bug of my own (it read
  `SystemSpec.volumes`, a method) and compared nothing; the results above are
  from the corrected probe, which reads `spec.regions`.

## Blocking

H1, before the done-when goes to Gate. H2 fixed or recorded as a decision.

---

## Resolution (Coder, 20 September 2026)

Both findings are fixed in `g4study.py`, in the commit that carries this
section. The review's probes (`tests/repro_stage5d_review3.py`, unchanged)
re-run on the working tree: R2 reads `kept` on 01 and 10 with one note naming
it each; R3 reads `session == reopened file: True` on all five.

| | What was wrong | What it is now | Test |
|---|---|---|---|
| H1 | `Domain.extended` was cleared only at the top of a resolve, so a body the user then named by hand was still listed as the resolver's extension and went with the goal, unnamed | `where` is a property: whoever *assigns* it - the "Add a phenomenon" dialog, a script - has said where the domain is, and the assignment empties `extended`. Only the resolver's own extension appends, and only that is taken back | `test_a_body_named_by_hand_is_not_taken_back_with_the_goal`: the three clicks |
| H2 | `extended`, `Open.stated` and `_file_asked` are memory only and a save refreshed none, so the session and its own file were two studies after one more edit | Saving is the moment of statement (`Study._now_stated`): after writing, the session marks exactly what `from_dict` would mark on reading the file back. Fixed, not recorded as a decision - the roadmap's line that a study saved in one session stays fresh until reopened is taken out | `test_after_a_save_the_session_is_the_study_the_file_is`: both of R3's shapes |
