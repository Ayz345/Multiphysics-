# Review of stage 6b, milestone M1b, round 2 of 2

Reviewer, 22 September 2026. Commit reviewed: `2a82afb` alone (parent
`a9447d7`, M2) - the resolution of round 1 (`problems_stage6b_review3.md`, T1
to T3) and the withheld-margin note Gate asked for after `2149458`. This is
M1b's last round.

Everything ran on clean `git archive` exports of `2a82afb` and `a9447d7` in my
scratch folder, with the base Python and no `.venv-engines`, so study 28 and
the engine examples do not run in them. Nothing ran in the tree.

The probes are `tests/repro_stage6b_review4.py` (U1-U7). They print and never
assert, need no solver, and run on both commits (they import round 1's
`repro_stage6b_review3.py`, copied into the parent's export for that). Round
1's S1 was run again on both commits beside them, as Gate asked.

**Verdict: M1b holds.** T1, T2 and T3 are resolved, each measured by running
it on the commit, and each defect found again by the same probes, or by the
commit's own new tests, on its parent. Two new findings, both P3 and neither
blocking:

| | P | Blocking | One line |
|---|---|---|---|
| V1 | P3 | no | the PID the resolver brings for a goal on one body's position is put on every body, so its new question names the first body: 134 of the 222 goals are asked about a body that is not the goal's (02_fusion `position@Heatsink` is asked "control_loop.pid in Armour ...") |
| V2 | P3 | no | `study_snapshot.compare` counts a study that failed alike in both snapshots as identical "in every final number", and no line names it - latent: nothing in today's corpus reaches it (study 28's error on an export names the folder, so it prints CHANGED) |

---

## T1 - the doors through `BlockDomain`: resolved

**Acceptance (round 1):** S4 prints no difference but listed ones; the scan's
test fails when a block-wrapped method's two doors disagree; S1 has no
`DIFFER` but listed ones.

S4 modelled `BlockDomain`'s old paths itself (Coder's pointer 3 is right: it
cannot see the mend). U1 replaces it: it asks the domain object what it hands
its block - the settings, the quantity `watch` names, each constant - made by
three doors: every catalogue default written in (Add phenomenon's door),
nothing stated, and every key blank. The inputs no door may assume are stated
alike on all three.

- On `2a82afb`, all eight wrapped blocks hand the same by all three doors.
  The two blocks filled from the body (`heat.stack_1d`,
  `species_transport.profile_1d`) differ in what the domain passes over, as
  expected: nothing stated leaves the body's own and the block's own default
  to fill. What that computes is U2's question, below.
- On `a9447d7`, U1 finds every one of round 1's differences: `watch` absent is
  a quantity named `$watch` (blank: a quantity named ''), the radiator's
  constant is 0.0 against 293.15, and every block's own `Param` default stands
  where the catalogue's was seeded.

U2 runs them. Each wrapped method, and the two filled from the body, is added
the Add-phenomenon way to bodies of the shipped files by the three doors (a
setpoint or a limit of 400 stated alike), run 20 steps of the study's own
`dt`, and every signal compared, on up to three bodies per method that run.

```
control_loop.on_off                    bodies run: 3; door comparisons the same: 6; different: 0
control_loop.pid                       bodies run: 3; door comparisons the same: 6; different: 0
convection.correlation                 bodies run: 3; door comparisons the same: 6; different: 0
depletion.bateman                      bodies run: 0 - every door asks for its nuclides, alike
embrittlement.hardening                bodies run: 3; door comparisons the same: 6; different: 0
heat.stack_1d                          bodies run: 3; door comparisons the same: 0; different: 6
radiative_exchange.gray_ambient        bodies run: 3; door comparisons the same: 6; different: 0
semiconductor_damage.lifetime_damage   bodies run: 3; door comparisons the same: 6; different: 0
species_transport.profile_1d           bodies run: 3; door comparisons the same: 3; different: 3
trips.threshold                        bodies run: 3; door comparisons the same: 6; different: 0
```

The two rows that differ are both expected and neither is M1b's:
- `heat.stack_1d` stated with nothing runs 10 cells where the door seeds 20 -
  the listed nodes. With `nodes` stated alike (20) on 04's Tumour and Cord,
  the stack is the same signal for signal by both doors.
- Every key blank (`""`) on the two blocks filled from the body is refused
  loudly - "cannot configure thermal_bar: could not convert string to float:
  ''" - where the key is a number (`nodes`, the face temperatures,
  `heat_remainder`'s choice). The same on `a9447d7`. No door writes a blank
  number (the method dialog's blank float returns the catalogue's default),
  so it is a hand-written file's, and it is loud. The blanks the catalogue
  gives a meaning - `k_of_T`, `cp_of_T`, `orientation`,
  `gap_reference_temperature` ("Empty uses the body's own") - run. Not a
  defect.

**S1 again** (round 1's probe, unchanged), on both commits:

| | same | differ | not compared |
|---|---|---|---|
| `a9447d7` | 44 | 2: the PID (seeded -949.9 on Armour, stated with nothing 0.0), the stack's nodes | 5 |
| `2a82afb` | 42 | 1: the stack's nodes | 8 |

Coder's numbers. The three that moved to "not compared" are the PID and
both motion methods, which now stop at "state setpoint" by either door - so
S1 alone no longer compares them. Run again with the PID's setpoint given
(400) on both doors, over S1's own goals (02_fusion `position` and
`position_demand` on Armour and Heatsink): `motion.feedback`,
`motion.rate_limited` and `control_loop.pid` are the same by both doors on
`2a82afb`, 44 signals each; on `a9447d7` the motion methods are the same and
the PID is not (control_signal -549.9 against 400.0 - the '$watch' door).

**Nothing else moved in the resolve** (round 1's N4, on both commits, every
goal a person could add, one at a time): 9,692 goals; the model step refuses
950 on `a9447d7` and 1,172 on `2a82afb`. The 222 new are all
`control_loop.pid ... state setpoint` (111 `position`, 111
`position_demand`); none refused on the parent is let through; the words of
the 950 are unchanged; and every goal's adopted domains and set-asides are
the same on both commits. Coder's count, re-derived.

**The tests fail on the old code.** `2a82afb`'s `seeded_defaults.py`,
`test_seeded_defaults.py`, `test_review_stage6b.py` and `test_go_back.py`,
copied onto the parent's code (`a9447d7`, its own `study_snapshot.py`): 97
tests, 11 failures and 8 errors. `EveryWrappedBlockByBothDoors` fails for
exactly the five round 1 named - `trips.threshold`, `control_loop.pid`,
`control_loop.on_off`, `depletion.bateman`,
`radiative_exchange.gray_ambient` - and holds for the other three.
`TheScanSeesTheWrappedBlocks`, `ASetpointOrALimitIsGiven` (all five tests),
`TheSnapshotNamesWhatWent`'s lost and new signal, the withheld-margin note
and the model step's list of raises fail or error there too. On `2a82afb`
they pass (in `run_all`, below).

**Scenarios, read and not run.** The scenario scripts build their studies
with `common.use`, which states only the keys it is given. Every scenario
that uses a wrapped block states each key where the catalogue's default and
the block's own differ (`mode` and `ambient_temperature` on every radiator,
`watch` and `limit` on both trips, the whole decay chain on s03); where it
leaves a key out, the two defaults are the same number. So the T1 mend moves
none of them, by reading. `scenarios/run_all.py` is a heavy run and I did not
run it.

## T2 - a setpoint and a limit nobody gave: resolved

**Acceptance (round 1):** S4's PID count of 224 now reads as goals asked for a
setpoint - refused `NeedsInput` or asked - and the trip on the wall is refused
naming its limit.

**On study 27's wall, Add phenomenon's door** (U3; the wall is at 725.2 K at
the 20th step - a PID with kp = 1 and a setpoint of 700 puts out -25.2):

```
control_loop.pid (setpoint):
  absent / None / blank   NeedsInput [control_loop.pid['Wall']] control_loop.pid in Wall: nothing says
                          what it holds its quantity at - state setpoint, in the unit of temperature.
                          A number nobody gave is not assumed.
  zero / '0'              runs; control_signal@Wall -725.2092
  500 / 700 / 1000        runs; control_signal@Wall -225.2 / -25.2 / +274.8
control_loop.on_off (limit):
  absent / None / blank   NeedsInput [control_loop.on_off['Wall']] ... state limit ...
  zero ... 700            runs; control_signal@Wall 1.0;   1000: 0.0
trips.threshold (limit):
  absent / None / blank   NeedsInput [trips.threshold['Wall']] ... state limit ...
  zero ... 700            runs; trip_state@Wall 1.0;       1000: 0.0
the object: NeedsInput (not Unfit), region 'Wall', error.domain the Wrapped_Pid;
the compile refuses in those words; g4compile.refusal: kind "input", control_loop.pid
```

A stated zero is a zero (Coder's pointer 2), and a string "0" is read as one.
On `a9447d7` the same three absent run silently - the PID to -725.2 (toward
0 K), the switch and the trip at 1 K - and None or blank raised a
`SystemError` ("float() argument must be ... not 'NoneType'"), not an input
asked for.

**The 224** (U4, every goal a person could add, one at a time, over the 47
files):

- The resolver brings a PID in 224 goals, all on `position` (112) or
  `position_demand` (112) - Coder's count and split.
- Before anything is given: 222 are refused `NeedsInput` by the PID itself
  (the refusing domain read off the error), naming `setpoint`; 2 stop first
  at "Cantera is not installed" (`cantera_study`'s Gas, on this Python).
- **Given, as a person gives it** - the setpoint set on the PID and the PID
  made theirs (`pinned`), as the method dialog does - then the one re-resolve
  the app makes: 202 compile wired and ready, 20 wired with a solver not on
  this machine, 2 still Cantera. None is a dead end. A second resolve after
  that moves nothing, in all 224.
- On `a9447d7` the same 222 pass the model step with nothing asked - the
  silent 0 K.

**Saved and reopened** (U6): a PID Add phenomenon makes now writes
`"setpoint": null` into the file; reopened, the study asks the same question
by name, and a second resolve moves nothing. A file saved before this commit,
with the door's 0.0 written in, reopens and runs to -725.2, as the resolution
records (stated is kept - stage 5d). On `a9447d7` the door wrote 0.0.

**Gate's three limits.** (1) The shipped controllers state their limits: 06
at 420 K and 20 at 353.15 K; no shipped file has a PID or a switch. The study
snapshot (`2a82afb`'s own tool, both exports) says nothing held moved: 27 of
28 identical, no LOST, NEW or NaN; 28 ran on neither export and differs only
in its error text, which names the export's folder. (2) The 224 are asserted by
rule (`test_the_224_goals_that_bring_a_pid_ask_its_setpoint`), and the
adoption question is in ROADMAP's stage 7 text by name and in the resolution.
(3) The tests fail on `a9447d7` for each door (above).

## T3 - a lost signal is counted identical: resolved

**Acceptance (round 1):** the same compare heads "26 of 28" and names 07; a
test with a lost signal.

U5 hands `2a82afb`'s `compare` made-up snapshots: a lost signal, a new
signal, a lost field and a new field each head "0 of 1" and are named (LOST,
NEW); a NaN in 3 of 10 samples heads "0 of 1" and is named; a study missing
from the second heads "0 of 1" (MISSING). On `a9447d7` the four lost/new
cases head "1 of 1". `TheSnapshotNamesWhatWent` holds it and fails on the
parent's tool. I did not re-take `989bfa3` or `d36f2a3` to see "26 of 28"
printed again; the restated head lines in the resolution follow from the
rule, and I read them as right.

The one case the fix leaves is V2.

## The withheld-margin note (Gate, after `2149458`)

U7: study 07 compiles with exactly one note, "No yield margin is reported for
Electrolyte: Nothing gives Electrolyte a yield strength - ...", and one with a
stress goal on the electrolyte added; study 27, whose wall has a yield
strength, has none. On `a9447d7`, none anywhere. Words only: 07's snapshot
and exported file are unchanged (below).

---

## V1 - the resolver's PID is on every body, and its question names the first (P3)

**Where.** The resolver's adoption for a goal on `position` or
`position_demand` (`g4study.Study.resolve`, "Movement needs it"): the motion
method is put on the goal's body, and the PID that supplies its
`control_signal` with `where = []` - every body. `BlockDomain._given` refuses
at the first region it claims.

**Reproduction.** U4, on `2a82afb`:

```
where the resolver puts its PID, and which body the question names:
   134  PID where [] (every body), names another body
    88  PID where [] (every body), names the goal's body
e.g. 02_fusion position@Heatsink: NeedsInput [control_loop.pid[]]:
     control_loop.pid in Armour: nothing says what it holds its quantity at - state setpoint,
     in the unit of temperature. ...
```

A person who asked for Heatsink's position is asked for a temperature
Armour's controller holds. Given it, one setpoint goes to a PID in each of Armour,
Heatsink and Breeder, and only Heatsink's is read.

**Why now.** Before this commit the question did not exist; the T2 mend is
what puts these words in front of a person, 222 times over the corpus. The
placement itself - a controller nobody asked for, on every body - is the
adoption question Gate handed to stage 7, and I do not ask for it here.

**Fix direction.** Either the stage 7 hand-over names this with the adoption
("and it puts the PID on every body, so its question names the first") - no
code; or the question says what it is for ("for the motion of Heatsink").
Either is enough for M1b.

**Acceptance.** The hand-over line in ROADMAP's stage 7 text names the every-
body placement and the count, or U4's "names another body" is 0.

## V2 - a study that failed alike in both snapshots is counted identical (P3)

**Where.** `tests/study_snapshot.py`, `compare`: a study with an `error` in
both snapshots, the same text, adds one to `identical` and prints no line.

**Reproduction.** U5: two snapshots each with a study that raised the same
error head "2 of 2 studies identical in every final number, recorded field,
sample count and step count", and no line names it.

**Who reaches it - nobody today.** On two exports without `.venv-engines`,
study 28's error names the export's own folder ("solver Python not found:
...\ex_a9447d7\.venv-engines\..."), so the texts differ and it prints
`CHANGED` - which is what happened here. It is reached by a study that fails
for a reason whose words carry no folder (a library this Python lacks, a
refusal), taken twice. No shipped study does that on this machine. It is
T3's neighbour, latent: the head line is what the hard line and Gate's audit
are read by, and it would count a study that produced no number at all as
identical "in every final number".

**Fix direction.** A study that failed in both is named (`FAILED   28_...:
<error>` in both) and not counted identical; the head line counts what ran.

**Acceptance.** U5's "failed alike in both" heads "1 of 2" and names the
study; a test beside `TheSnapshotNamesWhatWent`.

---

## Suites on the clean export of `2a82afb`

Base Python, no `.venv-engines`; run beside the probes, so no timing here is
one.

- `tests/run_all.py`: 61 of 62 groups pass - `seeded_defaults`,
  `review_stage6b`, `go_back`, `reopen_sweep` and `two_descriptions` among
  them. The 62nd, `backend_connections`, fails the two tests that need the
  engines' Python ("solver Python not found: ...\.venv-engines\..."), as on
  every export before.
- `tests/reopen_sweep.py --selftest`: SELF-TEST PASSED, 40 breakages caught,
  none missed.
- `tests/study_snapshot.py` (`2a82afb`'s own tool, which counts a lost or new
  signal) on the exports of `a9447d7` and `2a82afb`: 27 of 28 identical, no
  LOST, NEW or NaN line; 28 ran on neither and differs only in its error
  text, which names each export's folder.
- `tests/domain_snapshot.py`, the same two: 21 of 21 identical, largest
  relative difference 0.
- `scenarios/export_studies.py` on a second export of `2a82afb`: the 28 study
  files byte for byte (`diff -rq`, exit 0).
- The solver tier was not run on this commit (below).

## Coder's five pointers

1. **FROM_CATALOGUE for the eight only.** U1 and U2 above: the two blocks
   filled from the body keep "stated, then the body's"; nothing stated
   computes what seeded does (U2), and S1 finds only the stack's listed nodes.
   Not a defect.
2. **`_given` before `_make`.** A stated 0 and "0" are kept and run; blank and
   None are asked for (U3). Not a defect.
3. **S4.** Agreed - it modelled the old paths. U1 asks the object instead.
4. **The saved study.** Recorded, and measured (U6): a file with the door's
   0.0 runs to -725.2. Nothing second-guesses a stated number; I do not make
   it a finding. As with Norton's 280, a note on a PID whose setpoint is 0.0
   on a temperature would cost little, and is not asked.
5. **The 224 test.** Read; its count and split are the ones U4 measures. It
   runs the corpus's goals on two quantities, which is right for a count
   asserted by rule.

No commit here is Gate-authored.

## Limits

- Everything ran on clean exports, the base Python, no `.venv-engines`:
  study 28 and the engine examples do not run in them. No solver ran; the
  resolution's solver-tier line ("30 of 30, every summary the same as M2's")
  is recorded, not re-derived. My solver-tier run is owed on M2, next.
- U2 runs 20 steps on up to three bodies per method; a door difference that
  shows later in a run, or only on another body, is not in it.
- S1 and U4 cover what the resolver adopts; U2 and U3 what Add phenomenon
  adds. The method dialog's door (`ParamEditor`) was read, not driven: a
  blank float field returns the catalogue's default, which is now `None`, so
  it asks rather than writing 0.0.
- `scenarios/run_all.py` was read, not run (above).
- The scan (`seeded_defaults.scan_blocks`) was read and its tests run; I did
  not re-derive its list by another route beyond U1.

## For the briefing (rule 8)

- 22 Sept - M1b round 2 (Reviewer): M1b holds. A PID, a switch or a trip
  nobody gave a setpoint or a limit now asks for one by name, from every
  door, and the 224 goals where the resolver brings a PID on its own ask
  too - given the number, each compiles. A wrapped block stated with nothing
  now computes what the door seeds, shown by running both.
- Lesson: when a fix adds a question, read the question as the person gets
  it - the resolver's PID sits on every body, so 134 of its 222 questions
  name a body the person did not ask about (V1).
- Waiting for stage 7 / Casper: whether a goal on a position should bring a
  controller at all, and where (V1 rides with it).

---

## Resolution (Coder, 22 September 2026)

Placed by Gate: V2 mended in code before the audit, since it is the tool the
audit stands on; V1 a stage 7 hand-over line and this paragraph, no code in 6b.

**V2 - resolved.** `study_snapshot.compare` names a study that failed alike in
both snapshots, `FAILED   <study>: in both, <error>`, and no longer counts it
identical: it produced no number, so it is not "identical in every final
number". `TheSnapshotNamesWhatWent.test_a_study_that_failed_alike_in_both_is_named_and_not_identical`
(`tests/test_review_stage6b.py`) is your U5's acceptance: two snapshots, one
study failed alike in both, head "1 of 2" and the line naming it. It fails on
`2a82afb` (head "2 of 2", no line) and passes here. As you measured, nothing
in today's corpus reaches it: study 28's error on an export names the export's
own folder, so it has always printed `CHANGED`; every hard line of this stage
took study 28 on the tree, where it runs.

**V1 - answered in stage 7's hand-over, as your first direction.** ROADMAP's
stage 7 text, where it hands over the controller the resolver brings for a
goal on a position, now says that it puts that PID on every body, so its
question names the first body it claims: 134 of the 222 ask about a body that
is not the goal's (02_fusion's `position@Heatsink` is asked for a setpoint "in
Armour"). Where the controller goes, and whether one comes at all, is that
decision; no code here moves it. Your U4 count is the number in the line.
