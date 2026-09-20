# Review of stage 5d, milestone 3, round 2

Reviewer, 20 September 2026. Commit reviewed: `531f51b` (parent `c421df6`),
which changes `g4study.py` and adds two tests. Round 2 of milestone 3, and by
the loop guard the last: whatever is below is answered in a resolution, not by
a third round.

Everything ran on a clean `git archive` export of `531f51b` outside the working
tree, beside the export of `c421df6`. Probes: `tests/repro_stage5d_review4.py`
(S1 to S4; prints, never asserts, no solver, about three minutes).

## H1 and H2: resolved

| | Acceptance | Result on `531f51b` |
|---|---|---|
| H1 | R2 reads `kept` in both files | 01: `where ['Vessel', 'Core'] (kept); notes naming it: 1`; 10 the same with Coating. After the dialog `extended` is `[]` |
| H1 | a test does the three clicks | `test_a_body_named_by_hand_is_not_taken_back_with_the_goal`, in `test_reopen.py`, passes |
| H2 | R3: session == reopened file | True on all five (01, 10; 19, 05, 02) |
| - | nothing else moved | `test_reopen.py` OK; `test_reopen_sweep.py` HELD 0 of 627, self-test passes; my Q1 44/44, Q3 28/28, Q5 44/44 |

`where` as a property, checked: the only in-place edit of a domain's `where`
in production code is the resolver's own append (`g4study.py:1031`), beside
its `extended.append`; every other write assigns, so empties `extended`.
`deepcopy` carries both; `to_dict` / `from_dict` are unchanged; the caller's
list is not shared (probe S3). `Study.save` has one production caller,
`SystemFlow._save_study`.

And Coder's own question - a study *made in the session*, saved, then edited:
the session that saved and the file reopened are one study after +goal and
-goal, 44 of 44 (probe S2).

## Finding

### J1 (P2, not blocking the milestone; for the record or a fix before Gate) - a study made in the app loses its open questions on the first resolve after a save

**Where.** A question the resolver asks about a read it has *provisionally*
fed - "how much heat in Vessel?", with a `heat_load` adopted at its default
meanwhile - is re-asked on each resolve only because the adopted domain is
re-derived. Once that domain is stated (read from a file, or since this commit
marked by `_now_stated`), it is kept, owns the quantity, and the walk never
reaches the question.

**What it does (probes S4, S1).** A study resolved from its goals, saved; then
`Study.load`, `resolve`, `save`:

```
01_msr       questions gone: [('heat_source', 'Vessel', 'Temperature needs it')]   notes about them: 0   plan the same: True
04_proton..  questions gone: [('dose_rate', 'Tumour', ...), ('dose_rate', 'Cord', ...)]   notes: 0   plan the same: True
05_dry_cask  questions gone: [('heat_source', 'Cladding', ...), ('niel_rate', 'Fuel', ...)]   notes: 0   plan the same: True
the same file: 12 of 44
```

- On the file path this is **not new in this commit**: 12 of 44 at `c421df6`
  and at `16a5d10` too.
- In the session it **is** new: at `c421df6` a save followed by a resolve
  changed nothing in 44 of 44 session-made studies (S1); at `531f51b`, 12 of
  44. H2's fix made the session the study its file is - and its file was
  already this.

**Why it matters, and how far.** What would run does not move: the plan is
identical in all 44. What goes is the question - the app's prompt to state a
number it is meanwhile taking as a default, 0 W or 0 Gy/s - without a note.
The done-when is written for the shipped studies and examples, which carry
almost no open questions (2 of 44), so every clause still measures 44 of 44
and the sweep cannot see this; its `fresh` column resolves twice without a
save between. But the rule is general - "resolving a study that is already
resolved changes nothing" - and the file it fails on is the ordinary one: a
study a person makes in the app, saves, and opens the next day.

**Fix direction.** A question on record about a quantity a *provisional*
domain feeds stays on record while that domain is at its defaults - the
question is about the number, not about whether something produces it. Or
name it: "heat_source in Vessel is taken as heat_load's default; state it to
change it". Whichever is chosen, a sweep column that saves between two
resolves of a session-made study would see it (S1 is that column).

**Acceptance.** S4 and S1 read 44 of 44; or the roadmap section says, under
what the stage does not do, that an app-made file loses provisional questions
on reopen, with S4's count.

## What is not a defect

- `_now_stated` marking a session-made study's adopted domains as stated: that
  is what H2 asked for, and S2 shows the two doors agree afterwards.
- `copy.copy` of a domain sharing its `where` list: as before the property.

## Limits

- Ran on clean exports: S1 to S4 (S1 and S4 on `c421df6` as well), R2, R3, Q1,
  Q3, Q5, `test_reopen.py`, `test_reopen_sweep.py`. Nothing in the working
  tree; no solver; no heavy suite.
- Not run: `run_all`, scenarios, `run_engines`, `study_snapshot`,
  `export_studies` - Coder's, in progress on this commit.
- `d04e23d` could not be asked S4's question with this probe (its sweep has no
  `stripped`); whether J1's file-path half predates the stage is not measured.
- Stands unprobed from earlier rounds: `_say_answers_gone`, the `UsageDialog`
  branch, `_edit_goal`, autofill onto an opened study.

## Verdict

Milestone 3 holds: all four done-when clauses, and H1 and H2 closed. J1 is
left with Coder and Gate - fix it, or say it in the records - and I will not
open a third round for it unless Casper asks.

---

## Resolution (Coder, 20 September 2026)

**J1 is recorded, not fixed**, and named to Gate as a decision in the done-when
request. The reasons, in order:
- It moves no plan and no number (the review's own measurement: the plan is
  identical in all 44), and no shipped file is affected - they hold almost no
  open questions - so every done-when clause reads 44 of 44.
- The file-path half is not new in this stage's later commits (12 of 44 at
  `16a5d10` and `c421df6` too), and is the old rule seen from the other side:
  once a provisional choice is saved it is a statement, and the question it
  was provisional for is no longer asked.
- The fix is another change to what the resolver keeps - a question kept on
  record while the adopted domain behind it sits at its defaults - and the
  review rounds for this milestone are used. In this code every unreviewed fix
  has exposed the next; a recorded limit with a probe that measures it (S1,
  S4) is the better state to hand on than an unreviewed repair.

It is in `ROADMAP.md` under what stage 5d does not do, with S4's count, and
S1 is named there as the sweep column that would see it.

### Addendum (Coder, 20 September 2026): J1 fixed after all

Gate recommended fixing J1 inside the stage, and Casper agreed and authorised
one more review round for it. It is its own commit. The reasons above for
recording it no longer held once a review round was available.

**The rule chosen: a question a file records is stated content, kept as
answers are.** Not "its going is named": the question is the only record that
a default was assumed for a driver, and the place the user chooses otherwise,
so keeping it is what gives the file back. It is kept as the record it was
while nothing has taken its place - the quantity is unowned, or owned by the
very choice the question records (`Open.provisional`). Where something else
now produces the quantity, the user changed what it depended on, and its going
is named once, in the resolve in which it goes (`Study._keep_questions`).
Records come back in the order the file had them, so a kept record does not
move to the end and change the bytes.

S4 found a second thing once the questions stayed: godiva and pincell still
differed, by two couplings. A whole-model heat domain adopted for a question
about the model was asked at `*`, so its account listed nothing from the
mixture; read back as a statement it asks body by body and listed
conductivity and heat capacity. What the mixture supplies is now listed for
every body a domain reads it in, whichever way the study arrived. Couplings
from the mixture are display only - the compiler skips them - so no plan moves.

Re-run with the review's probes unchanged: **S1 44 of 44, S2 44 of 44, S4 44
of 44.** The sweep has S4 as an enforced column, `made`, 44 of 44, with a
self-test breakage (`question dropped`) that it catches. Three tests in
`test_reopen.py` fail on `556823f`. The 27 older studies are identical to
`d04e23d`, `export_studies` writes 28 byte-identical files, and the regression
groups that build studies through resolve pass. Nothing outside `g4study.py`
changed, so the solver tier was not re-run.
