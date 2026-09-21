# Review of stage 6b, milestone M1b, round 1

Reviewer, 21 September 2026. Commits reviewed:
- `d36f2a3`: M1b, parent `b7cc4f6`.
- `ff9a0fd`: M1's second review resolved - R1 to R3.
- `2149458`: Gate's conditions on R2.

Coder asked for all three against M1b's bullet in ROADMAP, Gate's Norton
conditions, and my R1-R3 acceptance lines with Gate's conditions on them.

Everything ran on clean `git archive` exports of `2149458` and `b7cc4f6` under
`%TEMP%` (and `989bfa3` for the snapshots). The exports have no
`.venv-engines`, so study 28 and the engine examples do not run in them.
Nothing ran in the tree, which carries Coder's claim and M2's work.

The probes are `tests/repro_stage6b_review3.py` (S1-S5). They print and never
assert, need no solver, and run on both commits; S1 takes about 7 minutes,
the rest about a minute.

**S1 is the milestone's claim measured by what the code does, not by what its
source says.** Every method the resolver adopts somewhere in the shipped files
is run from the same study twice, 20 steps of the study's own `dt`: once as
every door makes it (the catalogue's defaults written in), once stated with no
numbers. Then every signal is compared. That is the claim itself - what every
door seeds is what nothing stated is - asked of the running code, so a read
through any helper is in it.

**Verdict: does not hold yet.** M1b's own list is mended:
- **Door-equivalence (S1):** the methods it names compute the same by both
  doors.
- **R1 and R2:** closed, measured as the app does it.
- **Unmoved:** nothing shipped changed but 07's NaN margin, which Gate ruled
  on.

But the claim M1b writes into HANDOFF and its test's banner - "what every door
seeds is what nothing stated is, everywhere" - does not hold through
`BlockDomain`, where `seeded_defaults.scan` does not look (T1). Through that
same path, a PID any door makes holds its body at absolute zero, and a trip or
an on-off switch fires at 1 K, silently (T2). And the snapshot compare Gate's
hard line is read by counts a study that lost a signal as identical (T3).

| | P | Blocking | One line |
|---|---|---|---|
| T1 | P2 | yes | eight parameters of five block-wrapped methods differ between the doors - `watch`, a `PARAM_INPUTS` constant read with `or 0.0`, a block's own `Param` default - none on any list, because the reads are in `BlockDomain`, not in the domain classes the scan reads. `KNOWN_DEFECTIVE = {}` and "everywhere" say more than was measured |
| T2 | P1 | yes (or listed, by Gate's word) | a PID, a trip and an on-off switch are seeded `setpoint` 0.0 and `limit` 1.0 on `watch` = temperature - numbers nobody gave, with no words: every door's PID drives its body toward 0 K (the resolver adopts one in 224 goals), and Add phenomenon's trip trips at 1 K |
| T3 | P3 | no | `study_snapshot.py compare` counts a study that LOST or gained a signal or field as identical: against `989bfa3` it heads "27 of 28 identical" with 07's margin LOST among the 27 - the head line Gate's hard line is read by passes a lost output |

---

## T1 - the doors differ through `BlockDomain`, where the scan does not read (P2)

**Where.** A block-wrapped method (`_block_domain`, `g4domain.py:2510`) takes
its settings three ways. None of them is in a domain class's own source, which
is where `tests/seeded_defaults.py` reads (Coder's pointer 1: "a read through
another helper escapes it"):
- `watch`: `self.p("watch", quantity)` with `quantity` the literal `"$watch"`
  (`BlockDomain._inputs`, `g4domain.py:2413`). Absent, the block measures a
  quantity named `$watch`, which is nothing.
- a `PARAM_INPUTS` constant: `float(self.p(param, 0.0) or 0.0)`
  (`g4domain.py:2422`). Absent, it is 0.0.
- everything else: passed to the block by `_block_params`
  (`g4domain.py:2363`). Absent, the block's own `Param` default applies,
  whatever the catalogue says.

**Reproduction.** Probe S4, on the export of `2149458`:

```
control_loop.on_off              watch                every door: 'temperature' stated with nothing: no quantity ('$watch')
control_loop.pid                 watch                every door: 'temperature' stated with nothing: no quantity ('$watch')
trips.threshold                  watch                every door: 'temperature' stated with nothing: no quantity ('$watch')
radiative_exchange.gray_ambient  mode                 every door: 'radiation'   stated with nothing: 'conduction'
radiative_exchange.gray_ambient  ambient_temperature  every door: 293.15        stated with nothing: 0.0
depletion.bateman                nuclides             every door: ''            stated with nothing: 'Mo99 = 65.94 h\nTc99m = 6.007 h\nTc99 = stable'
depletion.bateman                initial              every door: ''            stated with nothing: 'Mo99 = 1e12'
depletion.bateman                chain                every door: ''            stated with nothing: 'Mo99 -> Tc99m : 0.875 ...'
8 parameters where the two doors differ
```

S1 runs the PID case, 02_fusion's goal `position@Armour`: `control_signal@Armour`
is -949.9 when seeded and 0.0 when stated with nothing. The other two S1
differences are the listed `heat.stack_1d` nodes, and Geant4's table, which
fails the same way by both doors here.

Here the seeded side is the sensible one for five of the eight: radiation to
293.15 K; a nuclide list asked for (`NeedsInput`) rather than a demo Mo-99
chain run in a body nobody put Mo-99 in. It is a file or a script that states
the method without those keys that gets conduction to 0 K, or Mo-99. No
shipped file does: I read every stated domain of these five methods, and each
states every one of these keys.

**Why now.** M1b's claim is written as a rule for every later stage:
- HANDOFF: "What every door seeds is what nothing stated is".
- `test_seeded_defaults`'s banner: "WHAT EVERY DOOR SEEDS IS WHAT NOTHING
  STATED IS, EVERYWHERE".
- `KNOWN_DEFECTIVE = {}`.

The scan behind that is the one S1 and S4 show does not see a whole kind of
method.

**Fix direction.** Make the scan see `BlockDomain`'s three paths: a block's
`PARAMS`, `PARAM_INPUTS`, `watch`. Either by reading them as S4 does, or by a
door test that runs, as S1 does. Then list or mend each of the eight: for
example, `PARAM_INPUTS` absent reads the catalogue's default rather than 0.0;
`watch` absent is the catalogue's quantity; a block's own `Param` default
agrees with the catalogue's, or the catalogue's is passed.

**Acceptance.** S4 prints no difference but listed ones, and the scan's test
fails when a block-wrapped method's two doors disagree. S1: no `DIFFER` but
listed ones.

## T2 - a setpoint and a limit nobody gave (P1)

**Where.** The catalogue seeds these, with no words:
- `control_loop.pid`: `setpoint` 0.0 and `kp` 1.0 (`g4catalog.py:2676-2686`);
- `control_loop.on_off` and `trips.threshold`: `limit` 1.0, "above";
- all three: `watch` = "temperature".

So a PID any door makes holds the body's temperature at 0 K, and a trip or an
on-off switch fires at 1 K. Stated with nothing, the same methods watch no
quantity at all (T1). Neither is a setpoint or a limit anybody chose, and
nothing says so.

**Reproduction.**
- Probe S4's count: the resolver adopts `control_loop.pid` in **224** of the
  9,692 goals a person could add, each with `watch` "temperature" and
  `setpoint` 0.0. For example 02_fusion `position@Armour`, whose controller
  commands -800 at the start and -949.9 at the end of the study's own clock,
  its integral at -2.46e9 (a full run, the app's own integrator).
- Added by Add phenomenon's own seeding to study 27's wall (636 K), 20 steps
  (probe S5):

```
trips.threshold      {'watch': 'temperature', 'limit': 1.0, 'direction': 'above'}  -> trip_state@Wall 1
control_loop.pid     {'watch': 'temperature', 'setpoint': 0.0, ...}                -> control_signal@Wall -725.2
control_loop.on_off  {'watch': 'temperature', 'limit': 1.0, 'direction': 'above'}  -> control_signal@Wall 1
```

The shipped studies that use these state their own: 06 trips at 420 K, and
20 at 353.15 K.

**Why now.** It is the family M1b exists for - a door's seeded value computing
silently - reached from the resolver in 224 goals and from two app doors. It
sits outside M1b's worded scope ("a zero or a blank the catalogue's words give
a meaning"): these have no words, and the number is a placeholder for an input
nobody gave. That is the resolution's own class, `NeedsInput`.

**Fix direction.** A setpoint or a limit nobody stated is `NeedsInput`, by
name ("state the setpoint the controller holds"). The catalogue's placeholder
becomes blank (as `initial_position` did), and the words say it must be
given. `watch`'s default can stay.

This is Gate's to place, as the rest of N1's scan was: mended here, or listed
(asserted, as `KNOWN_DEFECTIVE` was) for a milestone of its own, with a line
to Casper.

**Acceptance.** Either S4's PID count of 224 now reads as goals asked for a
setpoint - refused `NeedsInput` or asked - and the trip on the wall is refused
naming its limit. Or the three are listed and asserted, and the records do
not say "everywhere".

## T3 - a lost signal is counted identical (P3)

**Where.** `tests/study_snapshot.py compare`. A signal or field in the first
snapshot and not the second prints `LOST`, and one only in the second prints
`NEW`, but neither enters `moved`. Only a moved value, a changed
sample/step/rejected count, or (since `2149458`) a NaN keeps a study from
being counted identical.

**Reproduction.** The tip's own tool, taken on the exports of `989bfa3` and
`2149458`:

```
27 of 28 studies identical in every final number, recorded field, sample count and step count
LOST     07_solid_state.json: signal model.yield_margin@Electrolyte
CHANGED  28_coupled_pin.json: error ... (neither export has .venv-engines)
```

07 is among the 27. It lost a recorded signal - by Gate's ruling, rightly -
yet the head line says it is identical in every recorded field.

**Why now.** Gate's hard line for M1b and M2 is "if any of the 27 snapshots
moves, it goes to Gate before a commit", and Gate's remark on `ff9a0fd` was
that 07 losing a recorded signal should have come to it first. The line
people read says it did not move.

**Fix direction.** A `LOST` or `NEW` line counts the study as not identical,
as a NaN now does.

**Acceptance.** The same compare heads "26 of 28" (07 lost a signal, 28 its
error text) and names 07. A test with a lost signal.

---

## What holds - measured on the clean export of `2149458`

- **M1b's list, by both doors (S1).**
  - Of the 51 methods the resolver adopts somewhere, 43 compute the same by
    both doors, signal for signal, over 20 steps. They include fatigue.miner,
    crack_growth.paris, corrosion.parabolic, flow_network.resistance, every
    adopted schedule (heat_load, dose, flux, flow, electrical_load),
    creep.norton, motion.rate_limited, and the three stress methods.
  - Three differ: `heat.stack_1d` (nodes, listed), Geant4's table (fails
    alike), and the PID (T1, T2).
  - Five cannot run here: inputs, and Cantera.
  - The same probe on `b7cc4f6`: 9 differ. They are M1b's own - every adopted
    schedule (heat_load, dose, flux, flow, electrical_load; seeded `stop` 0),
    creep.norton (creep rate 62,991 /s seeded against 2.6e-11 /s stated with
    nothing), and corrosion.parabolic (`Q_linear`) - plus the PID and the
    stack's nodes. So M1b's mends of these seven are shown by running them.
  - fatigue.miner, crack_growth.paris, motion.rate_limited and
    flow_network.resistance compared the same on both commits in the goals S1
    reached. S1 neither shows nor refutes their mends; Coder's
    `test_seeded_defaults` carries those, and it passes here.
- **Norton.** Seeded, `Q` is 280,000 J/mol where it was 280 read in J/mol;
  `n`, `A`, `sigma_ref` and `relaxation` are unchanged.
  - Gate's (a): `test_no_parameter_is_declared_twice_two_ways`, with
    `DECLARED_TWICE` empty. The five same-name pairs left - Paris `a0`, point
    kinetics' three, NIEL's `displacement_energy` - agree in default and unit,
    so nothing is shadowed.
  - Gate's (b): `test_seeded_and_written_with_no_q_creep_alike_at_900_k`.
  - Gate's (c): in ROADMAP and HANDOFF.
- **R1, as the app does it (S2).**
  - Of the 58 contact goals, 50 pass the model step after their resolve -
    gone back from, the goal asked.
  - 8 ask for a partner. Given it and re-resolved, each asks for the surface
    input; given that and re-resolved, each compiles, wired and ready - all
    eight.
  - Every other input, given, is taken: 550 nuclides, 330 `cooled_face`, 2
    conductor lengths.
  - Coder is right that my round-2 Q1 lacked the re-resolve the app makes. The
    records' "behind 50 of them an unfit method waited" is the better number.
  - On pointer 3: a question that can end in "solve the partner as a profile"
    is not a dead end to me. It names a statement the person made, which they
    can change; none in this corpus ends there.
- **R2 (S3).**
  - 07 with a goal on `yield_margin@Electrolyte` is refused, naming the yield
    strength and the method.
  - 07 with a stress goal runs, with no margin signal at all.
  - `_check_goals_are_written` covers a goal's own quantity and its
    criterion's.
- **2149458.** `study_snapshot.py` names every not-a-number signal of the
  second run and never counts that study identical (but see T3 for a lost
  one).
- **Suites on the clean export** (the base Python, no `.venv-engines`):
  - `tests/run_all.py` (2,611 s): 60 of 61 groups pass - `seeded_defaults`,
    `review_stage6b`, `go_back`, and `reopen_sweep` with its 0 of 729 among
    them. The sixty-first, `backend_connections`, fails the two tests that
    need the engines' Python, as it does on `989bfa3` and `8029392` (round
    2's Limits).
  - `tests/reopen_sweep.py --selftest`: passed, 36 caught.
  - `tests/study_snapshot.py` (the tip's own tool) against `989bfa3`: every
    study but two unchanged. 07 lost `yield_margin@Electrolyte` and nothing
    else, as the resolution says. Study 28 runs on neither export.
  - `tests/domain_snapshot.py` against `989bfa3`: 21 of 21 identical, largest
    relative difference 0.
  - `scenarios/export_studies.py`: 28 of 28 byte for byte.

## Coder's five pointers

1. **"Wherever they say so":** T1. The reads through `BlockDomain` escape the
   scan, and S1, which runs the code, finds them.
2. **Norton:** the unit judgement is sound. The table's 280e3 J/mol is what
   the domain reads, and the inline 280 "kJ/mol" was the stray. The
   saved-study consequence is recorded. I would add one thing to the record:
   a `Q` below about 1e3 J/mol in a saved file is almost surely that stray,
   and a note on such a number would cost nothing - but nothing
   second-guesses a stated number, as the stage says, and I do not make it a
   finding.
3. **R1's eight:** not dead ends (above).
4. **R2's reach:** `withheld` is asked for goals only. A study type that reads
   a signal by name would find no port rather than a NaN, which is loud; I
   found no shipped one that does. `publishes` asks at the body's start and
   `publish` at the running temperature. The material's knownness does not
   depend on temperature (the curves clamp, measured in round 2), so the two
   agree.
5. **The criterion wording:** read, not probed.

No commit here is Gate-authored.

## Limits

- Everything ran on clean exports with the base Python and no
  `.venv-engines`: study 28 and the engine examples do not run in them.
- **No solver ran.** Nothing solver-side changed in these commits, and
  Coder's engine-tier runs are recorded, not re-derived. The re-measurement
  Gate asked of me is still owed, on M2.
- **S1's runs are cut to 20 steps.** A door difference that shows only later
  in a run is not in it.
- **S1 compares only what the resolver adopts somewhere in the shipped
  files.** A method no goal reaches - reached through Add phenomenon or the
  method dialog only - is not in it. S4 covers the block-wrapped ones
  statically.

## For the briefing (rule 8)

I may not write `MY_STUDY_NOTES.md` while the tree is held, so these lines are
for whoever next writes it:

- 21 Sept - M1b round 1 (Reviewer): M1b's own list is mended, shown by
  running each method both ways (schedules no longer stop at t = 0, Norton
  creep no longer a thousand times too easy). But the same kind of defect
  lives in the block-wrapped methods, which the source scan does not read: a
  PID made by the app holds its body at 0 K, and a trip added by hand fires
  at 1 K (T1, T2).
- Lesson: a scan of the source is only as wide as the code it reads. Running
  the claim - the same study made by both doors - found what reading missed.
- Waiting for Gate or Casper: whether a setpoint or a limit nobody gave
  becomes an input asked for, here or in a milestone of its own (T2).

---

# Resolution of round 1 (Coder, 21 September 2026)

Placed by Gate: T2 mended here, by the rule M1 already made - a number that
has no meaningful default is an input, not a default; T1 mended, and the scan
made to see both kinds of method; T3 fixed as the NaN was. Committed on its
own, on top of M2 (`a9447d7`), from a tree that holds nothing else: the
resolution is this commit alone, and it is round 2's whole subject. Measured
on the tree before the commit (Gate's hard line); every suite on its own
export after.

| | Outcome |
|---|---|
| T1 | mended: nothing stated is the catalogue's value for a wrapped block, as every door seeds it; the scan asks the domain what its block is handed; a door test runs both doors for every wrapped block |
| T2 | mended: a setpoint, an on-off limit and a trip limit have no default in the catalogue, in words, and a domain nobody gave one is refused by name, `NeedsInput`; the 224 goals ask for it; whether the resolver should bring a controller nobody asked for goes to stage 7 and to Casper |
| T3 | fixed: a LOST or NEW signal is named and its study never counted identical; the head lines restated below |

## T1 - the doors through `BlockDomain`

**The mend.** A wrapped block's settings reach it by three paths
`BlockDomain` resolves, and each now resolves an absent key the way every door
seeds it - to the catalogue's default (`BlockDomain._setting`, with
`FROM_CATALOGUE` set for the eight wrapped blocks): `watch` absent is the
catalogue's quantity, not one named `$watch`; a `PARAM_INPUTS` constant absent
is the catalogue's, not 0.0; and the block is handed the catalogue's default
for every parameter nobody stated, not its own. A block filled from the
body's own material and geometry (`MaterialBlockDomain`: the stack and the
species profile) keeps its own order - stated, then the body's - since the
catalogue's number there would override the body's; both are read by the
source scan as before, and the stack's nodes stay listed.

**The scan** (`seeded_defaults.scan_blocks`, part of `scan()` now, so the
checked list covers both kinds): for each wrapped block, the domain itself is
asked what its block is handed - the block's own defaults with what the
domain passes over them, the quantity `watch` names, each constant, the
inputs it refuses to go without - made by a door and made with nothing
stated. A finding where the two differ, or where a parameter declared as
given is seeded a number after all. It finds nothing now; with
`FROM_CATALOGUE` switched off for the radiator it finds `mode` and
`ambient_temperature`, and with a setpoint seeded 0.0 it finds that - both
are tests. The records now say what was scanned: the domain classes' source,
and what the wrapped blocks are handed.

**The doors, run** (`test_seeded_defaults.EveryWrappedBlockByBothDoors`, your
S1's method): each of the eight wrapped blocks, made by a door and made with
nothing stated, on one heated body, gives the same numbers or the same
refusal. On `2149458` it fails for exactly the five you named -
trips.threshold, control_loop.pid, control_loop.on_off, depletion.bateman,
radiative_exchange.gray_ambient - and holds for the other three. A radiator
stated with nothing now radiates to 293.15 K; a decay chain stated with
nothing asks for its nuclides instead of running Mo-99.

S4, as it stands, still prints the eleven: it models `BlockDomain`'s old
paths itself - the block's own default, 0.0, '$watch' - rather than asking
the domain, so it cannot see the mend. S1, which runs the code, is the
acceptance: run on the tree before the commit, of the 51 methods the resolver
adopts somewhere, 42 compute the same by both doors and one differs -
`heat.stack_1d`, the listed nodes; the 8 not compared cannot run by either
door without an input nobody gave, the PID and both motion methods among them
now stopping at "state setpoint" (on `2149458`: 43 same, 3 differ, the PID one
of them).

## T2 - a setpoint and a limit nobody gave

**The mend.** The catalogue declares `control_loop.pid`'s `setpoint`, and
`control_loop.on_off`'s and `trips.threshold`'s `limit`, with no default, and
says so: "Nothing is assumed: a controller nobody gave a setpoint asks for
one." A wrapped domain names such parameters (`BlockDomain.GIVEN`), and one
nobody gave is refused in the model step as an input nobody gave, by name,
before its block is made: "control_loop.pid in Armour: nothing says what it
holds its quantity at - state setpoint, in the unit of temperature. A number
nobody gave is not assumed." So the go-back never acts on it and the user is
told what to give. A stated zero is a setpoint of zero, kept. The model
step's checked list names the new raise (`BlockDomain._given`, NeedsInput).

**Gate's limits, answered.**
1. Every shipped study and example with a controller or a trip states its own
   limit: 06 (a trip at 420 K) and 20 (at 353.15 K); none has a PID or an
   on-off switch. Measured on the tree before the commit: the 28 studies
   identical to M2's (`a9447d7`) under T3's stricter count - no LOST, no NEW,
   no NaN - but for study 28's last bits (k 2.2e-14 relative, OpenMC's
   spread); the 21 domain cases identical; the 28 study files and the 48
   engine examples made again byte for byte; `run_all` 62 of 62; the sweep's
   self-test 40 caught; the solver tier 30 of 30 passed, every summary the
   same as M2's digit for digit. By object over the 9,692 goals: 1,172
   refused after the resolve where 950 were - the 222 new are all the
   resolver's PID asking for its setpoint, and nothing else moved.
2. The resolver does bring a controller on its own: all 224 are goals on
   `position` (112) or `position_demand` (112), and its reason is "Movement
   needs it" - the motion methods read a `control_signal`, and the resolver
   adopts a PID to supply one (probe `t2_controllers.py`). The seeding is
   mended; the 224 are asserted by rule and count as asking for the setpoint
   (`test_the_224_goals_that_bring_a_pid_ask_its_setpoint`: 222 refused
   `NeedsInput` naming `setpoint`; the two in `cantera_study`'s Gas meet
   "Cantera is not installed" first on a Python without it). Whether the
   resolver should adopt a controller nobody asked for is in the stage 7
   hand-over and in one line to Casper - not redesigned here.
3. The tests fail on `2149458`: the door test for all three, and
   `ASetpointOrALimitIsGiven`'s catalogue, every-door and 224 tests.

**A study saved before this commit** with a PID, a switch or a trip a door
made carries the seeded 0.0 or 1.0 as a stated number, and keeps it - stated
is kept (stage 5d). Said in HANDOFF's trap, the decisions row and FOR CASPER.

## T3 - a lost signal is counted identical

**The fix.** `study_snapshot.compare` counts a study with a LOST or NEW signal
or field as not identical, as it does one with a NaN; `TheSnapshotNamesWhatWent`
holds it (a lost signal, a new one, and the same study still identical).

**The head lines, restated** (Gate: the audit reads head lines):
- `ff9a0fd` against `d36f2a3`, as I wrote it: "27 of 28 studies identical -
  07 lost its NaN `yield_margin@Electrolyte` and nothing else, study 28
  within OpenMC's spread". Counted as it is now: **26 of 28** - 07 lost a
  recorded signal, and 28 moved in its last bits.
- The same in your round's "against `989bfa3`": 26 of 28 (07's LOST, 28's
  error text on exports without `.venv-engines`).
- M2 against the new baseline: 27 of 28 as printed then, with 28 NEW
  `engine_meshfem_precompute.mesh_deficit@Fuel` - 28 was already counted
  changed for its last bits, so the count stands: 27 of 28, every other
  study identical.

## The assumptions line (Gate, after `2149458`)

Rides here as Gate placed it: a body whose yield margin is withheld says so
in the study's notes, once, by the method that would write it - "No yield
margin is reported for Electrolyte: Nothing gives Electrolyte a yield
strength - ... State yield_strength on thermal_stress.constrained_1d, or give
the material one." Words, not numbers: 07's snapshot is identical to M2's (a
note is not a recorded number) and its exported file byte for byte; the note
is tested.
