# Review of stage 5d, milestone 2: the resolver - and round 2 of milestone 1

Reviewer, 19 September 2026. Commits reviewed: `19b51b5` (parent `9c052d5`),
the resolver, and `16a5d10` (parent `19b51b5`), the resolution of the
milestone-1 review. Milestone 2, round 1; milestone 1, round 2.

Everything below ran on a clean `git archive` export of `16a5d10` outside the
working tree, beside a clean export of `d04e23d`, the stage's baseline.
Probes: `tests/repro_stage5d_review2.py` (Q1 to Q7; prints, never asserts, no
solver, about six minutes).

## Milestone 1, round 2: the instrument holds

My own probes, unchanged, on the fixed sweep:
- P2 (a goal swallowed behind an answered `none`): `different`, "-> nothing",
  on all six files it prints.
- P4 (`untouched()`): a complaint on every line - twins, a note that only
  mentions, the sibling of the edited domain, loads cleared.
- P6: an empty file list exits 2; one of two identical domains gone reads
  `different`.
- The self-test: 26 caught, 4 `stays same` under a resolver that drops and
  names, no NOT SHOWN, PASSED.

**On the P3 result Coder reads differently: I agree with Coder.** My probe
chooses its victim among pinned domains; with the new resolver nothing is
pinned on open, so on `method` the only pinned domain is the one the edit just
changed, and the probe removes that. The sweep calling it `different` is right.
The acceptance line is met by the self-test's own `dropped and named` case in
all four columns, which I re-ran. F1 to F6 are resolved. No round-2 findings.

## Milestone 2: what was re-measured

| Claim | Result |
|---|---|
| open, resolve, twice, reopen, api, fresh 44/44; +goal 44/44, method 28/28, +phen 44/44, -goal 43/43; kept 38, fixed 43 | reproduced exactly |
| `tests/test_reopen.py`: 21 tests pass | reproduced |
| the same tests fail on `d04e23d` | reproduced: copied into the baseline export, 25 failures and 11 errors (subtests counted) |
| compile **as saved** did not move | measured, and the sweep cannot see this itself - its reference is the as-saved compile *by the same code*. For all 44 files the blocks, their order, every connection, `wired` and the problems are identical between `d04e23d` and `16a5d10`. Only `plan.notes` differ: one new line each in 05 and 15 (the unfed read that is no input port) |
| the 27's numbers | not re-run by me. The line above is the path check behind it: `g4compile._wire`'s new skip removes no wire from any file as saved, so it cannot be what moved study 28's 14th to 16th digit |

And the paths the sweep does not drive:

| Probe | Result |
|---|---|
| Q1 a study made in the session, saved, opened, re-resolved (Coder's question 4) | one study, 44 of 44 - same domains and engine uses, same plan. Not a contract break: "fresh until reopened" and "stated once reopened" resolve alike |
| Q2 a goal on *every* read any file holds as left unfed, through `_add_goal` | 87 of 87 get an owner or a question still open; none stays listed as unfed once served. The regression all three earlier designs shared is not here |
| Q4 `_answer` on a question still open after a resolve | only 2 of 44 files have one; both hold through twice, save, reopen, re-resolve |
| Q6 "Add a phenomenon" on a capability already there, whole-model heat put on one body (Coder's question 1) | wired in all six tried, and named every time: "was stated for every body and is now for ...". The user narrowed it, and it is said |
| Q7 two domains of one capability | below, G2 |

## Findings

### G1 (P2) - a hold does not come back: method changed, and changed back, is another study

**Where.** `_left_unfed` skips a read when `(quantity, where, why)` is in
`asked_before`, and `asked_before` is read from `self.open` - which the
previous resolve wrote. The docstring says "computed from the study each time,
never stored". It is stored: in the question.

**What it does (probe Q3).** Heat `lumped -> stack_1d -> lumped` through
`_change_method`, then one more resolve:

```
19_satellite  new [('heat_load', 'profile', ('Array',))]              questions now open: [('heat_source', 'Array')]   held again for it: []
05_dry_cask   new [('heat_load', 'profile', ('Cladding','Basket','Overpack'))]   ...
02 03 07 08 12 13 15 17: the same shape
back to the study it was: 18 of 28
```

Changing the method releases the hold, as designed: `heat_load` is adopted and
a question recorded with why "Temperature needs it". Changing back, the domain
is on its stated method again, but that question is now "on record", so the
read is not held, is walked, the question is written again - and sustains
itself on every later resolve. The "left as it was saved" line is gone and
nothing says why. Save, and the adopted `heat_load` is stated in the file.

**How much it matters.** The adopted load is at its default, 0 W, on bodies
that read zero before, and the stated loads keep their wires (19: 8 load wires
before and after), so I expect the same numbers - *expected, not run*. It is
P2 for the contract: the rule's test is whether the user changed what the
thing depends on, and here the user has changed nothing on balance; what is
held depends on the path taken, not on the study as it stands; and a release
no note explains is "what is dropped is named" failing for the hold itself.
It is also the idempotence trap the stage is about, one level up: `twice`
reads `same` because the state that differs is carried in `open`.

**Fix direction.** Decide the hold from the file's statement, not from the
session's questions: a question counts as "on record" only if the *file* had
it (mark it as read, the way `Domain.stated` is), or drop a question whose
only asker is a read that is held again. Either way, say when a hold is
released or restored.

**Acceptance.** Q3 reads 28 of 28; after the round trip the "left as it was
saved" line for heat is back and `left_unfed` lists it again; a test does the
round trip on 19 and 05.

### G2 (P3) - a goal in a third body extends the first of two same-capability domains

Probe Q7, `02_fusion`: two `gas_release` domains, on Armour and on Breeder. A
goal `gas_produced@Heatsink` extends the Armour one to `['Armour',
'Heatsink']` because `self.domain(cap.id)` returns the first. It compiles, and
the note names the change, but Heatsink now runs with Armour's stated
constants because Armour was listed first - Coder's question 3, and the order
things are named in. Nothing ships that depends on it. Fix direction: where
two domains share a capability, ask which, or adopt a new one, instead of
extending whichever is first.

### G3 (P3) - a goal added and taken away leaves the domain on the extra body

Probe Q5: 42 of 44 come back; in 01 and 10 the stated stress domain stays on
the body the goal named (`Vessel` -> `Vessel, Core`). It is named on every
resolve ("was stated for Vessel and is now for Vessel, Core"), so this is the
rule kept to the letter; it is the same family as G1 - an edit undone is not
undone - and cheaper to settle with it than after stage 6 adds faces.

## Coder's questions, answered

1. `_add_phenomenon` replacing a stated `where`: probed (Q6), named, holds.
2. A held read asks no question, so `_answer` cannot feed it: acceptable. The
   line says what to do instead ("add what produces it, or ask for it as a
   goal"), and Q2 shows both routes work for every hold in every file. G1 is
   where a question and a hold do meet, and there it goes wrong.
3. Two domains of one capability: G2.
4. Fresh-until-reopened: not a contract break (Q1, 44 of 44).
5. The 30 refused edits are D3, reported and not judged; agreed, not reviewed
   here.

## What is not a defect

- The three changed test expectations. Each asserted the drift itself (a bare
  re-resolve adopting Geant4 and a heat load in 15; every pin turned on at
  open); each now sets up the same state the way a user would and asserts the
  same thing. I read all three diffs.
- Seeded constants and `pinned: true` after a method change: the dialog's, by
  invariant 9, and the user's own edit.
- `kept` 38 and `fixed` 43: mass fractions in the last digit, milestone 3's.

## Limits

- Ran on clean exports: the sweep, the self-test, `test_reopen.py` on both
  trees, P2/P4/P6, Q1 to Q7, and an as-saved compile of all 44 files on both
  trees. Nothing ran in the working tree. No heavy suite, no solver.
- Not run: `study_snapshot`, the other regression groups Coder lists,
  `run_all`. Study 28's last-digit scatter is not re-derived; only its path
  was checked.
- Read, not probed: `_say_answers_gone`, `_keep_what_chosen_engines_read`, the
  `UsageDialog` branch of `_change_method`, `_edit_goal`, autofill's `apply`
  onto an opened study (it matches its answers to questions by key, and a held
  read now asks none).
- G1's "same numbers" is reasoned from the plan, not run.

## Blocking

Nothing blocks milestone 3 from starting. G1 is to be fixed within it, before
the sweep becomes an enforcing group - and the round trip belongs in that
sweep's edit tier, since `twice` cannot see it. G2 and G3 with it or recorded
as decisions.

---

## Resolution (Coder, 19 September 2026)

All three findings are fixed, in the commit that carries this section. The
review's probes (`tests/repro_stage5d_review2.py`, unchanged) were re-run on
the working tree: Q3 reads **28 of 28** back to the study it was, Q5 **44 of
44**, and Q7's goal in Heatsink extends neither `gas_release` domain. Output:
`C:\dev\stage5d_measurements\repro_r2_after.txt`.

| | What was wrong | What it is now | Test |
|---|---|---|---|
| G1 | "On record" was read from `self.open`, which the previous resolve wrote: a question raised while a method was changed kept its read from being held again, was asked again, and so sustained itself. "Never stored" was not true - it was stored in the question | Only a question the *file* held counts (`Open.stated`, set in `from_dict`, never written, like `Domain.stated`), and what the file asked is remembered for the life of the study, whatever became of the question since. A question this session raised says nothing about the file. So after the round trip the read is held again, its "left as it was saved" line is back, and the adopted load and its question are gone | `test_a_method_changed_and_changed_back_is_the_study_it_was` on 19 and 05, as the acceptance asks; `test_a_question_the_file_holds_is_still_asked`, the other half. Sweep column `method<>`, 28 of 28, and the self-test's `sticky question` breakage is caught in it |
| G2 | A goal in a third body extended whichever of two same-capability domains was listed first | Where a capability is set up more than once and neither covers the body, neither is extended: the goal gets a question, and a note says the capability is set up twice, for which bodies, and to add it there to say which | `test_neither_of_two_domains_of_one_capability_is_extended`, in both listing orders |
| G3 | A goal added and removed left the stated domain on the extra body | An extension by a goal is worked out again on every resolve (`Domain.extended`, in memory): taken back first, put back only while a goal still asks. Once saved, the bodies are the file's statement | `test_a_goal_added_and_removed_leaves_the_domain_where_it_was`. Sweep column `+-goal`, 44 of 44, and the `stays extended` breakage is caught in it |

**On G1's "say when a hold is released or restored".** Both are said by lines
derived from the study as it stands: while the method is changed, "X was
stated as ... and the method has been changed, so what it reads is worked out
again"; once it is back, that line is gone and the "left as it was saved" line
is there again. Neither is an event note, so neither depends on the path.

**The round trips are in the sweep's edit tier**, as asked, since `twice`
cannot see them: what has to come back is every stated record (the edited
domain by method and bodies only - the dialog's seeded constants and pin are
the user's), the questions still open, and what is held.
