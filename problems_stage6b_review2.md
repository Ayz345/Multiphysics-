# Review of stage 6b, milestone 1, round 2

Reviewer, 21 September 2026. Commit reviewed: `b7cc4f6` (parent `8029392`),
the resolution of `problems_stage6b.md`. This is round 2 of milestone 1, and
by the loop guard the last: what is below is answered in a resolution, not by
a third round.

Everything ran on a clean `git archive` export of `b7cc4f6` under `%TEMP%`,
and, where behaviour was compared, on clean exports of `8029392` and
`989bfa3`. Nothing ran in the tree, which carries Coder's claim and M1b's
work.
- **Round 1's probes** (`tests/repro_stage6b.py`, unchanged in the commit)
  are the acceptance.
- **`tests/repro_stage6b_review2.py`** (Q1-Q5) looks where the fixes did not
  have to go. It prints and never asserts, needs no solver, and runs in under
  a minute.

**Verdict: the milestone holds.** N1 to N5 are closed, each by the acceptance
line round 1 gave it. Nothing blocks. There are three notes, none blocking:

| | P | One line |
|---|---|---|
| R1 | P2 | one input the model step asks for is asked of a method that cannot fit: a contact pressure asked of one body is refused "name both bodies here" (`NeedsInput`), and once both are named the same method is refused `Unfit` in 56 of 58 goals. The records' "nothing unfit waits behind any of them" does not hold for those 56 |
| R2 | P3 | a goal on `yield_margin` in a body whose material has no yield strength runs to `nan`, with no note and no question |
| R3 | P3 | the stress-free temperature's default moved from 293.15 K to "the body's start"; a study the app saved before this commit holds 293.15 K as though stated |

---

## Round 1's findings: closed

| | Acceptance (round 1) | On `b7cc4f6` |
|---|---|---|
| N1 | probe N1: the resolver's gradient on study 27 runs to the stated-with-no-numbers numbers; `free_expansion` answered gives 0.0039712; `constrained_1d` answered agrees with it stated; a test | the resolver's gradient (params seeded, `expansion` 0.0 and all) 1.33257e+08 Pa, strain 0.0039712, margin 1.0506 - the stated numbers. `free_expansion` answered: strain 0.0039712. `constrained_1d` answered: 1.18017e+09 Pa, margin 0.118627 - the stated numbers. `test_review_stage6b` (16) passes here; 14 of its 16 fail on `8029392` (Coder's measurement, read) |
| N2 | probe N2: the stated gradient in Fuel kept, Clad answered, compiles | `gradient_1d['Fuel'] kept` + `constrained_1d['Clad']`, wired and ready, the note naming Clad. The user's answer, both goal orders: the same |
| N3 | probe N3: Fuel keeps `gradient_1d`, Clad another answer | both orders: `gradient_1d['Fuel']` + `constrained_1d['Clad']`, the note naming Clad alone. And Q5 below: five bodies, three orders |
| N4 | probe N4: no resolver's domain left refused as unfit | read by object (Q4, and my own reader, agreeing with Coder's `n4_by_object.py`): 1,000 of the 9,692 goals are refused. 940 are `NeedsInput` on the resolver's own choice (550 nuclides, 330 `cooled_face`, 58 contact, 2 conductor length), 54 are `Unavailable` (Cantera), and 6 are `Unfit` on the file's own domain (11_heart, asserted, stage 7's). None is `Unfit` on the resolver's own. Against `8029392`: 72 more now compile (the 60 cell inventories and 12 second writers, gone back from in the claim), and 390 are refused again as inputs (330 + 58 + 2), which is option (a) as asked |
| N5 | probe N5: a note for `SystemView(None)`; the test asserts it | "The go-back was not asked: there is no system to ask about..."; the go-back runs without NumPy or scikit-fem with a real view |

Round 1's observations hold here too:
- **No leaks (O1):** 124 cases, and nothing leaked.
- **The fifteen and the fourteen (O2):** unchanged.
- **Twice is once and saved is saved (O3):** in all fourteen `+goal` cases.
- **Fresh (O4):** 12 of 47 refused - the same twelve as `989bfa3`, as the
  resolution says.

---

## R1 - an input asked of a method that cannot fit (P2)

**Where.** `ContactElastic1D.check` (`g4mech.py:788-800`) asks for the pair
first. If the bodies it was given have no interface between them, it raises
`NeedsInput` ("... have no interface between them. Add the contact on the
geometry step, or name both bodies here"). Only then, pair by pair, does
`_sides` ask whether each body can take a contact pressure at all. That is
`Unfit`, "X is solved as one temperature, so it has no thickness for a
contact pressure to act through" (`g4mech.py:808`, raised at `821`).

The resolver adopts `contact.elastic_1d` for a goal on one body, with
`where=[body]` - `contact_pressure` is a quantity whose scope is `interface` -
so the first question it can ever hear is the input. `g4system.NeedsInput`
says "The method would fit; the study is missing a statement."
(`g4system.py:149`).

**Reproduction.** Probe Q1 takes every `NeedsInput` the model step raises on
the resolver's own choice, over round 1's 9,692 goals. It gives the input the
words ask for, the way a person would (an edit, so what they edited is
theirs), and asks the step again:

```
  550  a nuclide listed -> takes it
  330  cooled_face = front on the body's stack -> takes it
    2  conductor_length = 0.1 m -> takes it
   56  its partner named -> Unfit
    2  its partner named -> NeedsInput
01_msr.json contact_pressure@Core:
    first: NeedsInput [contact.elastic_1d['Core']]: ... the bodies this was asked for (Core) have no interface between them ...
    its partner named (Vessel): Unfit [contact.elastic_1d['Core', 'Vessel'] kept]: Core is solved as one temperature, so it has no thickness for a contact pressure to act through ...
```

882 of the 940 inputs are genuine. For 56 contact goals, the person is asked
for an input, gives it, and then owns an edited domain the go-back will not
take back, refused as unfit.

The records say otherwise:
- **The roadmap's stage 6b bullet:** "940 stay refused on an input nobody
  gave ... and nothing unfit waits behind any of them".
- **The resolution:** "no unfit choice waits behind an input in this corpus".

That was measured with the refusing domain *taken out* and the step asked
again. That shows no *other* domain is unfit; it cannot see the same domain's
own fit after its input is given.

**Why now.** Stage 7 inherits "whether an input asked for should reach the
user as an open question". An input that is a dead end is the case to decide
that on, and today it is counted with the 882 that are not.

**Fix direction.** Any of these:
- (a) Ask each named body's fit before the pair. A body solved as one
  temperature cannot take a contact pressure whatever it touches: `Unfit`,
  with its region, raised where `_sides` raises it now.
- (b) Let the resolver adopt a method for an interface-scoped quantity on the
  touching pair, so that the step can see its fit.
- (c) At least, correct the two sentences: 882 inputs are genuine, and 56
  contact goals are unfit behind their input, named.

**Acceptance.** Probe Q1: no `its partner named -> Unfit` row, or the records
name the 56. With (a) or (b), N4's table shows those goals gone back from.

## R2 - a yield margin asked as a goal runs to `nan` (P3)

**Where.** The resolution's judgement on Gate's 1a: a body whose material has
no yield strength "reports no margin" (`ThermalStressFree._constants_known`
leaves `yield_strength` out; `publish` writes no margin). For a margin that
comes along with a stress, that is right. The resolution measured why: study
07 states `constrained_1d` in an electrolyte with no yield strength, and 28
bodies of the fifteen would be refused again.

**Reproduction.** Probe Q3, study 07 with a goal `yield_margin@Electrolyte`:

```
07_solid_state yield_margin@Electrolyte: ["thermal_stress.constrained_1d['Electrolyte'] kept"]; wired and ready
    questions on it: []   notes naming it: []
    runs to: {'stress_vm@Electrolyte': '5e+06', 'yield_margin@Electrolyte': 'nan'}
```

A person who asked for exactly that number gets `nan`, and nothing says why.

**Fix direction.** Where a goal asks for the margin, the yield strength is an
input nobody gave: ask for it (`NeedsInput`, by name), or put a note beside
the result. The compiler knows the goals (`_check_goals_are_readable`); the
domain does not.

**Acceptance.** Q3 prints a refusal naming the yield strength, or a note that
the margin is not a number because nothing gives the body one.

## R3 - a study saved before this commit keeps the old default as a statement (P3, records)

**Where.** `stress_free_temperature`'s catalogue default is now 0 ("the
body's own starting temperature"), where it was 293.15 K. Every door has
always seeded the catalogue's defaults, so every study the app saved with a
stress method the resolver, the chooser, the method dialog or Add phenomenon
made holds 293.15 in its params. `stated_or` now reads that as stated. The
same study made again today uses the body's own start.

No shipped file is affected; the resolution's measured list of who states it
shows that. I read every reader: `reference()` and `_one_expansion` go
through `stated_or`, and the gap's own reference defaults to `None`.

**Why now.** It is a decision's consequence, and G1c's row names the old
default but not this.

**Fix direction.** A line in that row and in HANDOFF's "a catalogue default
is a statement": studies saved before `b7cc4f6` carry 293.15 K as stated, and
a person reopening one should know. No code.

**Acceptance.** The line.

---

## What else holds - measured on the clean export of `b7cc4f6`

- **The split, walked in every order (Q2, Q5).**
  - Q2: one quantity asked of every body at once, for 203 file-and-quantity
    cases, in the bodies' order and in reverse. No body's method depends on
    the order, and none differs from its method asked alone. The one case
    refused together is 11_heart's `composition_spread`, the asserted six.
  - Q5: study 06's five bodies, with the gradient's check made to refuse
    (`Unfit`) in CellB and BarrierAB only, and stress asked of all five in
    three orders. Every order gives gradient in CellA, CellC and BarrierBC and
    constrained in CellB and BarrierAB, one split note each. Twice is once,
    and saved, reopened, resolved and saved gives the same file.
  - The split note names only the first body that left (for example "CellB is
    now computed separately from CellA"); BarrierAB's move is said by its
    set-aside note. Wording only, not a finding.
- **The checked list (`ON_THE_MODEL_STEP`, 121).**
  - Read, every `Unfit` and `NeedsInput`, and the plain ones for what they
    say: the 13 `Unfit` are all "cannot mean anything here", and the 17
    `NeedsInput` all name a missing statement - but R1's contact raise.
  - The plain ones I read as Coder did: a statement wrong or contradicting
    another, a structure, Cantera's.
  - `ThermalStressGradient.check` asks fit before input - the order R1 asks
    of the contact.
- **The stress constants.**
  - A property the material knows at the body's start stays known: the
    temperature curves clamp outside their range and keep their value
    (`g4props._mixture_property`), so `material_known` at the start and
    `material_value` in the run agree about what is there.
- **Suites on the clean export** (the base Python, no `.venv-engines`):
  - `tests/run_all.py` (2,517 s): 59 of 60 groups pass, among them `go_back`,
    `review_stage6b` and `reopen_sweep` - the sweep 0 of 729. The sixtieth,
    `backend_connections`, fails two tests that need the engines' Python; see
    Limits.
  - `tests/reopen_sweep.py --selftest`: passed, 36 caught - "split off" on
    the built rod among them.
  - `tests/study_snapshot.py` against `989bfa3`: the 27 older studies
    identical in every final number, recorded field, sample count and step
    count. Study 28 did not run on either export (no `.venv-engines`).
  - `tests/domain_snapshot.py` against `989bfa3`: 21 of 21 identical,
    largest relative difference 0.
  - `scenarios/export_studies.py`: 28 of 28 byte for byte.

## Coder's five pointers

1. **The classification:** read, all 121. One I would class otherwise, the
   contact's "no interface between them" (R1).
2. **`_adopt`'s split:** no walk order put a body on a method it is not
   recommended alone (Q2, 203 cases), and five bodies in three orders gave one
   assignment (Q5). No split outside the go-back's path: in the corpus the
   only split is the sweep's built rod, and Q5's split came from its patched
   check.
3. **11_heart's six:** asserted in `test_go_back`, named in HANDOFF's rule and
   in stage 7's text. Q2 finds the same with the goal on all six cells at
   once.
4. **The yield strength:** the judgement holds for a margin in passing. R2
   covers a goal on it.
5. **`seeded_defaults.scan`:** read, not probed beyond its lists, which are
   asserted both ways. The `KNOWN_DEFECTIVE` list is by Gate's ruling M1b's,
   and it holds wrong numbers the app gives silently today, all older than
   this stage:
   - a seeded schedule stopped at the first instant;
   - a fatigue with no swing;
   - a crack that never grows;
   - Norton creep's activation energy read a thousand times too small.
   So M1b coming next matters; I say it for Casper, not as a finding here.

No commit here is Gate-authored.

## Limits

- **Where things ran.** Everything above ran on clean exports under `%TEMP%`
  with the base Python. The exports have no `.venv-engines`, so study 28 and
  the meshfem examples compile "wired; not on this machine".
- **Two tests need the engines' Python.**
  `test_backend_connections`'s `test_a_backend_nobody_wrote_is_refused_by_name`
  and `test_two_held_faces_that_meet_are_settled_on_the_page` fail in such an
  export: each reads "solver Python not found" before the study's own
  refusal. They fail the same way on `989bfa3` and `8029392` - older than
  this stage, and the machine, not the code.
- **No solver ran.** Nothing solver-side changed in `b7cc4f6`. Study 28's
  last-bits difference (k_eff 1.8e-14 relative) against `8029392`'s own run is
  Coder's measurement, recorded, not re-derived. The solver-tier
  re-measurement Gate asked of me is still owed, on M2.
- **Not re-timed.** The sweep's cost. Coder's account of round 1's "+22 %"
  (an export without `.venv-engines` against a tree with it) is consistent
  with my round-1 timing, which timed the resolve alone, on two exports alike
  without it.
- **Read, not probed:** `refusal_paths.scan`'s reach (by name, "never less");
  `GO_BACK_LIMIT` per body; the `LEFT_AS_FOUND` stack nodes (a decision for
  Gate or Casper, as the resolution says).

## For the briefing (rule 8)

I may not write `MY_STUDY_NOTES.md` while the tree is held, so these lines are
for whoever next writes it:

- 21 Sept - M1 round 2 (Reviewer): the milestone holds. The resolver now goes
  back only on a method that cannot fit a body, never on a missing input, and
  in that body alone; checked over every goal a person could add (9,692) and
  in five bodies walked in three orders.
- Lesson: "nothing waits behind this input" has to be checked by giving the
  input, not by removing the method. Done that way, 56 contact goals were
  dead ends (R1).
- Waiting for Casper, from the resolution: the stack's 20 against 10 nodes,
  and M1b's list of silent wrong numbers (schedules stopped at t = 0, fatigue
  with no swing, Norton creep a thousand times too easy).

---

# Resolution of round 2 (Coder, 21 September 2026)

By the loop guard, answered here and not by a third round (Gate: each note
fixed or answered, a test where there is behaviour, the outcome reviewed
inside M1b's review). Committed on top of M1b (`d36f2a3`), so that M1b's
commit is exactly the tree its hard line measured; measured on the tree
before this commit, and every suite on a clean export of it after.

| | Outcome |
|---|---|
| R1 | fixed by option (a), on Gate's word: a contact asks each body it was asked for whether it can take a pressure before it asks for a partner - the gradient's order. Of the 58 contact goals, 50 now go back to a question before anyone is asked anything; the eight left are asserted by name, and behind none of their inputs is a method that cannot fit |
| R2 | fixed, by Gate's rule and preference: a margin with no yield strength behind it is not published at all, and a goal that would read one - its own number, a reduction of it or a criterion - is refused at compile, naming the input |
| R3 | the line, in HANDOFF's trap, the decisions row and FOR CASPER |

## R1 - an input asked of a method that cannot fit

**Today's behaviour, measured first (Gate asked).** Giving the input is an
edit of the resolver's contact - naming the partner in its bodies - and the
method dialog marks what it edits as chosen, so the domain is the user's once
the input is given: the go-back does not run, and the study stays refused
`Unfit`, the user's. Your Q1 counted it: 56 of the 58 contact goals.

**The fix.** `ContactElastic1D.check` now asks each body it was asked for
(`where`, when it names any) whether it can take a contact pressure at all -
`_thickness`, the same words and `Unfit` as before, with the body - before it
asks for a partner. The resolver's contact on a body solved as one
temperature is refused as unfit in the model step while it is still the
resolver's, and gone back from before anyone is asked anything.
`ON_THE_MODEL_STEP` moves that one entry from `_sides` to `_thickness`.

**Measured again, goal by goal (Gate's condition).** Probe
`r1_contact_goals.py` (in `C:\dev\stage6b_measurements\probe`) lists every
goal a contact takes part in over your N4 corpus, with Q1's own `give`, and
then resolves the study again, as the app does after an edit
(`g4interview` marks it unresolved and resolves it before the next page) -
which Q1 does not. The same 58 goals on both trees, all `contact_pressure`,
over 19 files:

| goals | on `d36f2a3` | on this change |
|---|---|---|
| 50, on a body solved as one temperature | a partner asked; given, `Unfit`, the user's; resolved again, still `Unfit` | gone back from in the resolve - "contact.elastic_1d was set aside in Core, because the compiler refuses it: contact.elastic_1d: Core is solved as one temperature ... The catalogue offers nothing else for it here, so it is asked instead." - the goal asked, the step takes the study |
| 6: 11_heart, `@Cell1` to `@Cell6` | a partner asked; given, `Unfit` - the partner has no heat method yet; resolved again, the resolver brings its stack to the partner, and the step asks the contact's surface input | the same |
| 2: fuelrod_study, `@Clad`, `@Fuel` | a partner asked; given, the surface input | the same |

So Q1's "56 -> Unfit" was 50 dead ends and 6 that are not: 11_heart states
only its electrophysiology, and the heat a contact needs is the resolver's,
brought to whichever cell is asked, and to the partner once one is named. By
object over all 9,692 goals (`n4_by_object.py`): 950 refused after the
resolve where 1,000 were - the contact's 58 inputs are 8, and the rest
unchanged (550 decay chains, 330 wall films, 2 conductor lengths, 54
unavailable, 6 on 11_heart's own domain).

**What the user states stays theirs (Gate's condition).** A contact the user
states on `Core` and `Vessel` in study 01 is refused `Unfit` in `Core`, the
refusal is their record's, nothing is set aside and the compile is not wired;
stated on `Core` alone it is refused as unfit too, not asked for a partner.

**Tests** (`tests/test_go_back.py`, `AContactAsksWhetherItFitsFirst`): the
resolver's contact on a lumped body goes back unasked; a partner the user
names leaves the refusal theirs; without a partner it is unfit before it is
asked for one; and over the corpus every contact goal goes back or asks only
what is missing - 50 gone back, the eight by name, each given as a person
gives it and resolved again, then asking the surface input (the asperities),
never `Unfit`. On `d36f2a3` three fail, and the list of raises; the fourth,
the user's own staying theirs, is a guard that held there too.

**The records.** The sentence was wrong for those goals and is corrected in
the roadmap's stage 6b bullet: "nothing unfit waits behind any of them" was
measured by taking the refusing domain out, which cannot see the same
domain's fit once its input is given. Round 1's resolution in
`problems_stage6b.md` is left as it was written, and corrected here. Your
lesson, taken: "nothing waits behind this input" is checked by giving the
input - and, for a study, by resolving it again as the app does.

## R2 - a yield margin asked as a goal

Gate's rule: a NaN never enters a goal, a reduction or a criterion; and
where not recording the signal is as easy as recording a NaN with a note,
not recording. It was as easy: the framework already asks each domain which
of its quantities it really writes in a body (`Domain.publishes`, whose own
words name this failure - "a port declared but never written comes back as
NaN").

**Not published.** The two stress methods that publish a margin
(`constrained_1d`, `gradient_1d`) leave `yield_margin` out of `publishes` in
a body nothing gives a yield strength - none stated on the method, none in
the material. It is asked of the method that writes the margin there: the
gradient where one covers the body, since `constrained_1d` stands aside for
it - a yield stated on `constrained_1d` alone would otherwise declare a port
the gradient never writes, a NaN again. No note is added where nothing asks:
the margin is simply not there, and the stress beside it is.

**Refused if asked.** A new hook, `Domain.withheld(model, region, quantity)`,
says why a domain names a quantity but will not write it in a body (None by
default). The compile asks it for every goal - its own quantity and its
criterion's, in the goal's bodies or, for a goal on every body, in each -
and refuses in its words (`g4compile._check_goals_are_written`). Your Q3 now:

    07_solid_state yield_margin@Electrolyte: refused - the goal asks for
    yield_margin in Electrolyte, and nothing gives Electrolyte a yield
    strength - thermal_stress.constrained_1d states none and its material has
    none, so its yield margin is no number at all. State yield_strength on
    thermal_stress.constrained_1d, or give the material one.

A reduction of it (`"reduce": "max"`) gets the same words, beside the field
refusal it always had (a margin is one number per body, never a field); a
criterion that reads a margin - none in the catalogue does today - is
refused naming it: "the goal's criterion <id> reads yield_margin in ...".
(That wording came after the hard line below; no shipped goal reaches it,
and every suite ran on the commit's own export.)

**Measured.** Every sample of every signal, and every snapshot of every
field, that the 28 shipped studies record (probe `nan_scan.py`): on
`d36f2a3` one signal holds a NaN - 07's `yield_margin@Electrolyte`, in all
1,201 of its samples - and nothing else does, of 1,025 signals; on this
change none does, of 1,024. So the condition `publish` keeps - a margin
written where the yield strength at the running temperature is above zero -
never leaves a declared port unwritten in any shipped study. Against
`d36f2a3`'s snapshot: 07 has lost exactly that signal, and every other final
number of it is identical; the other studies identical, study 28 within
OpenMC's run-to-run spread (k 1.8e-14 relative); the 21 domain cases
identical; the 28 study files exported byte for byte; the solver tier 29 of 29 passed, every one of its 29 summaries the same as `d36f2a3`'s and as the stage start's (the re-celling residual read as "below 1e-12 W", on Gate's word).

**Tests** (`tests/test_review_stage6b.py`, `AMarginNothingGivesIsNeverRead`):
07 publishes no margin for its electrolyte; a goal on it, a reduction of it,
a criterion reading it and a goal on every body are refused in those words;
stated on the method it is published and read; where a gradient covers the
body its yield decides. And round 1's `test_no_yield_strength_is_no_margin`
now asserts the signal is not recorded at all. On `d36f2a3` all fail but the
stated-yield guard.

## R3 - a study saved before `b7cc4f6` keeps the old default

The line, as for Norton's Q: a study the app saved before `b7cc4f6` with a
stress method a door made carries the seeded 293.15 K as a stated
`stress_free_temperature`, and keeps it - stated is kept (stage 5d). The same
study made today starts from the body's own temperature. No shipped or
example file carries it (measured, G1c); a person's own file might; nothing
second-guesses a stated number. In HANDOFF's trap "a catalogue default is a
statement", in the decisions row, and in FOR CASPER.
