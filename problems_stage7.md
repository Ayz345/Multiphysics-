# Review of stage 7, milestone 1 - round 1 of 2

Reviewer, 24-25 September 2026. Commit `9f14f3b` (parent `22a420b`): a goal on
a field reaches what can answer it, or asks - the compile split into the model
step, the wiring step and `validate`; the go-back reaching the wiring step; the
field question; no PID nobody chose. Checked against ROADMAP "Stage 7" (its
first paragraphs, the hand-over from stage 6b and the M1 record the commit
adds), Gate's plan answer (`C:/dev/stage7_measurements/GATE_PLAN_ANSWER_7.md`,
G2, G3, C4, C5) and the invariants the READY names: resolve twice = once;
stated is kept (5d/J1); the go-back never acts on NeedsInput, Unavailable or
the file's choice; `validate` is never gone back from; `refusal()` writes
nothing into the study.

Where things ran: clean `git archive` exports of `9f14f3b` (446 files = its
tree) and `22a420b` (443) in `C:\dev\reviewer_stage7\`, each with a junction to
`.venv-engines` and a copy of `tools/solvers/calculix`; the base Python for
everything without a solver, the engines' Python for Q10 and Q11, OpenMC in
WSL for `decay_study` and 03 (Coder told before and after). Nothing ran in the
tree.

Probes: `tests/repro_stage7.py` (Q1-Q11). They print and never assert.

**Verdict. M1 does not hold, on two blocking findings.** Most of what it claims
is measured true, on my export: the 18 new tests pass (14 fail on the parent -
10 failures, 4 errors); the sweep HELD, 0 of 872 not `same`, its `+field`
column 25 asked, 24 wired, 1 mended, 1 none, exactly the READY's; asking writes
nothing into any of 98 studies (the 49 files, with and without a field goal);
all 255 position goals ask what moves the goal's own body and none adopts a
movement or a PID; every field refusal is traced to the domain that owns the
quantity there (0 of 546 not); a resolve with a field goal costs 2.5 ms at the
median, 52 ms at worst; and following the question's own advice - the method
it offers, put in place on Armour or on the whole domain - removes the
question, names it gone, and wires the goal. What does not hold is what
"wired" and "mended" mean at run time. Asked by running them, a goal the
wiring step counts as wired can answer **0.0** where the engine's own number is
7.7e13 Bq (F1, a defect older than the stage that this milestone's routing and
its corpus count stand on, and that every question of milestone 2 would read
through); and the one mended goal cannot run - the go-back adopted a 1,000-step
Monte Carlo transport with no model, which the compile files as what the
machine lacks (F2).

| | P | Blocking | One line |
|---|---|---|---|
| F1 | P1 | yes | a goal's number of a field wired to an engine's profile port that no call ever fills answers 0.0, no error: `decay_study`'s largest activity (one of the sweep's own 24 `wired`) 0.0 against OpenMC's 7.67e13 Bq; CALPHAD's melt fraction 0.0 against 0.461. Older than the stage (same on `22a420b`), but M1's routing, its options and its corpus count are decided by that port, and M2's questions all read through the block that makes the 0.0 |
| F2 | P2 | yes | the one `mended` goal cannot run: 03's largest neutron flux in Waste - the go-back sets the flux schedule aside and adopts `neutronics.monte_carlo`, which brings OpenMC per step with no connection (`params {}`) over the file's 1,000 steps; the run refuses "openmc connection is missing model", filed as what the machine lacks, so `wired()` is true, the test passes and the sweep says `mended`. The parent refused the goal in clear words |
| F3 | P2 | no (with F1) | the field question names engines from the catalogue's lists, not by asking as it does for methods (Gate's G2: "an engine that publishes it on a mesh"): activity in 03's Waste names OpenMC, whose connection answers activity only as a number - followed, it is F1's 0.0 |
| F4 | P3 | no | a rule on a global quantity - `max` of `k_eff` - becomes a blocking field question on each body, saying "nothing here works it out" and naming OpenMC, in study 28, which runs OpenMC for k_eff; it should be refused at the goal, by name |
| F5 | P3 | no | the sweep's `+field` judges by `compile: wired`, which is "sound whatever is installed": it counts F2's unrunnable 03 as `mended`, `cantera_study` as `wired` on the base Python where the engines' Python (Cantera installed) makes it `asked`, and F1's 0.0 cells as `wired` |
| F6 | P3 | no | a refusal at the model step anywhere hides the field question: with a PID's setpoint missing, 02_fusion's field goal is not asked and the compile names only the setpoint; the question appears once the setpoint is given. The READY says the compile names it |

---

## F1 - a goal wired to an engine's profile port that nothing fills answers 0.0 (P1, blocking)

**Where.** `g4compile._field_source` takes, after the model's profile and any
engine's mesh port, **any engine's profile port** for the quantity in the
body. `g4engine`'s engine block declares a profile port for every quantity it
answers per body, whether or not a call ever sends a shape ("Nothing, when a
call sent none"); only the mesh port is declared "only then: a port that no
call can ever fill would be a promise of resolution nobody has"
(`output_specs`, g4engine.py:1813-1827). And `g4blocks.Reduction.outputs`
answers **0.0** whenever its input is None (g4blocks.py:1890-1895) - written
for "an engine before its first call", and so for the whole run when no call
ever sends one.

**Reproduction.** Q10, run on the engines' Python:

```
decay_study max activity@Sample: wired to profile activity.profile@Sample; ran in 19.9 s
  the goal's number: 0.0 (its signal [0.0, 0.0]); the engine's own number:
  {'engine_openmc_post.activity@Sample': 76683905911093.75}; fields recorded for activity: none
calphad_study max melt_fraction@Body: wired to profile melt_fraction.profile@Body; ran in 2.8 s
  the goal's number: 0.0; the engine's own number: {'engine_thermo_per_step.melt_fraction@Body': 0.46089903515974306}; fields recorded: none
meshfem_fem_study max energy_balance@Fuel: wired to profile energy_balance.profile@Fuel; ran in 1.4 s
  the goal's number: 0.0; the engine's own number: -1.13686837721616e-16; fields recorded: none
gradient_study max temperature@Fuel: wired to profile temperature.profile@Fuel
  the goal's number: 607.0; the engine's own number: 592.0; fields recorded: ['engine_cfd_per_step.temperature.profile@Fuel']
```

No error, no invalid signal, and `goal_value` returns the 0.0. The same three
0.0s on `22a420b` (`q10b_q11_22a420b.txt`, `q10v_22a420b.txt`): the defect is
older than the stage. The last line is the control: OpenFOAM does send a
temperature shape there, and the goal reads its largest value.

**How far it reaches.** Q1 routes 600 field goals over the corpus; 52 wire, and
of those, 24 through an engine's profile port: meshfem's `energy_balance` in 17
(the meshfem worker sends a shape for temperature alone, `g4native` 2426/2989
- all 17 are 0.0 by the run above), OpenMC's `activity` in 2 (`decay_study`
run: 0.0; `pincell_burn_study` not run), OpenMC's `neutron_flux` in 3 (not
run; OpenMC sends a shape only for a quantity its connection gives a profile
tally, g4native 2226), OpenFOAM's temperature in 2 (run: filled). Outside Q1's
pick, CALPHAD's melt fraction (Q3; run: 0.0). Two of these are cells of the
sweep's own `+field` column counted `wired` - `decay_study` and
`pincell_burn_study`.

**Why it matters now.** The milestone's claim is that a goal on a field reaches
what can answer it. The wiring step's `_field_source` is what decides it: a
goal wired there is not asked (`_ask_fields` takes only refusals), the method
options the question offers are those the same step wires
(`_answers_as_field`), and the sweep's `wired` is that step's word. A person
adding "the largest activity in Sample" in the app gets a number, 0.0, and no
question. Milestone 2's where, share, bracket, max(face) and time above all
become numbers made by a `Reduction` block after `_field_source`; built on
this, each would read 0.0 (or a place and a share of nothing) the same way.

**Fix direction.** Two halves, both needed. (a) An engine's profile port counts
as a field in `_field_source` only where its adapter says a call sends a shape
for that quantity - the declaration the mesh port already has
(`_mesh_quantities`), for profiles: meshfem, temperature; OpenMC, the
quantities its connection gives a profile tally; OpenFOAM and CALPHAD, what
their workers send. A goal that then finds none is the field question, naming
the engine as what answers it as one number. (b) `Reduction.outputs`: an input
still None once its producer has answered is refused by name (or recorded as
not a number, which the snapshot and `goal_value` already refuse), never 0.0.

**Acceptance.** Q10 prints, for all five cases, a field question, a refusal
naming the engine, or the largest value of a shape that arrived - never 0.0
beside a non-zero engine number. Tests failing on `9f14f3b`, no solver needed:
a stand-in engine that answers a number and sends no shape - a goal's rule on
it is asked (a), and a Reduction whose producer answered with no shape does not
record 0.0 (b). The sweep's `+field` cells for `decay_study` and
`pincell_burn_study` then move, named in the hard line.

## F2 - the one mended goal cannot run (P2, blocking)

**Where.** `Study._go_back` at the wiring step, then the walk: `_not_a_field`
traces 03's refusal to `flux_schedule.profile` in Waste, the resolver's own,
and the go-back sets it aside; the walk takes the next candidate,
`neutronics.monte_carlo`, whose method brings OpenMC.

**Reproduction.** Q11 and `explore4` on `9f14f3b`:

```
D neutronics monte_carlo ['Waste'] kept False
E openmc per_step ['neutron_flux', 'k_eff', 'power_density'] {}
schedule t_end 3.156e12, dt 3.156e9 - 1000 steps
source ('engine_openmc_per_step', 'neutron_flux.profile@Waste', 'profile')
run, two steps: SystemError: this study cannot run yet: engine_openmc_per_step:
  openmc connection is missing model
```

The engine use has no connection at all. The refusal comes from the adapter's
`available()` (g4native.py:547), so the compile files it with what the machine
lacks: `wired()` is true (`g4compile.RunPlan.wired`: "sound, whatever is
installed here"), `ready()` false. `test_field_goals.test_the_resolvers_own_producer_is_set_aside`
asserts `wired()`; the sweep's `+field` says `mended` because it reads `compile:
wired`. On `22a420b` the same goal was refused in words: "nothing in this study
publishes neutron_flux there as a field".

**Why it matters now.** It is the milestone's only demonstration that the
go-back at the wiring step mends anything (the record: "03's neutron flux in
Waste ... is answered by the Monte Carlo transport instead"), and it is not
answered - the route was never run. What the user meets is worse than before:
a study that says it is wired, a notice in the machine's words (install, not
fix), and, were a model given, a transport per step over 1,000 steps adopted
for a question about the largest flux, said only as "set aside". And it goes
past two lines the READY names: the go-back acts where an input nobody gave
(the transport's model) stands behind its choice, and `validate`'s word is
what finally refuses it.

**Fix direction.** The go-back must not mend to a method that needs an input
nobody stated. Either class a connection that lacks what it must name (a model,
a case) as the study's - `NeedsInput` at the wiring step, where the engine
block is built - so the go-back stops there and the field question names the
transport and asks for its connection; or leave an engine-bringing candidate
out of what the go-back adopts and offer it in the question. Which is Gate's
design call if the first reaches past this stage.

**Acceptance.** 03 with `max neutron_flux@Waste`: either it runs (two steps)
and the goal equals the largest value of the flux shape recorded, or it ends in
a field question that names the transport and what it lacks - never `wired()`
and not `ready()` for a reason of the study's. The test asserts `ready()` or a
run, not `wired()`; the sweep's `mended` requires a plan that is ready (F5).

## F3 - the question names engines it never asked (P2, not blocking with F1)

**Where.** `Study._field_question`: `engines = [engine.label for engine in
g4catalog.ENGINES if any(quantity in listed for listed in engine.modes.values())]`.
Methods are offered only when the wiring step, asked with the method in place,
wires the goal (`_answers_as_field`); engines are named from the catalogue's
mode lists, unasked. Gate's G2: the question names "a spatial method that solves
the body ... or an engine that publishes it on a mesh".

**Reproduction.** `explore8` / Q3:

```
activity in 03's Waste -> "... or an engine the study states that answers it:
  OpenMC - reference-model neutron transport." []
Q3: openmc catalogue lists ['activity', 'decay_heat', 'heat_source', 'k_eff',
  'neutron_flux', 'power_density']; a shipped connection declares on a mesh:
  ['heat_source']
    thermo lists ['melt_fraction', 'moles', 'phase_fraction']; on a mesh: none
    cantera lists ['heat_source']; on a mesh: none shipped
```

Followed for activity, the advice is `decay_study`'s connection - F1's 0.0.

**Why it matters now.** The page says "add the engine to the study"; the words
are the only guidance the user has, and for these quantities they lead to a
study that either asks again or, until F1 is fixed, answers 0.0.

**Fix direction.** Name an engine only where its adapter answers the quantity on
a mesh or sends its shape - the same declaration F1 (a) needs - and otherwise
say that no engine here does. **Acceptance.** The field question on activity in
03's Waste names no engine (or names one only with the connection that would
make it a field); a test.

## F4 - a rule on a global quantity becomes a question on every body (P3)

**Reproduction.** Q6 / `explore2`, study 28 with `max k_eff`, `where` empty:

```
Q: The goal asks the largest value of k_eff in Fuel, and k_eff there is not a
field: nothing here works it out. To ask it of a field, Fuel has to be solved in
space for k_eff - no method the catalogue has for it here does; or an engine the
study states that answers it: OpenMC - reference-model neutron transport.
```

Study 28 runs OpenMC for k_eff (`produces ['heat_source', 'k_eff']`). k_eff is
one number for the whole model (`scope` global); "the largest k_eff in Fuel" is
not a question anything could answer. The parent refused it at compile. **Fix
direction.** Refuse a rule other than the number itself on a global quantity
at the goal, in the grammar's own words, and ask nothing. **Acceptance.** Q6's
"a global quantity" prints a refusal naming k_eff as one number for the model,
and no field question.

## F5 - the sweep's `+field` counts what the compile calls sound, not what runs (P3)

**Where.** `reopen_sweep.edit_add_field_goal`: `wired = str(compile_said) ==
"compile: wired"`, and `mended` = wired and a set-aside note.

**Reproduction.** My sweep on `9f14f3b` (base Python), beside Q10/Q11:
03 `mended` - cannot run (F2); `cantera_study` `wired` - under the engines'
Python, where Cantera is installed, the same goal is **asked** (Q10: "asked 1,
the goal asks for the largest value of temperature in Gas, which is an open
question"); on the base Python the engine block cannot be built and the compile
calls the study wired and unavailable; `decay_study` and `pincell_burn_study`
`wired` - F1. So the column's outcome for one file depends on which Python runs
the sweep, and three of its 25 non-asked outcomes, run, are not what they are
named (03, `cantera_study`, `decay_study`; `pincell_burn_study`, the fourth by
F1's mechanism, not run).

**Fix direction.** `unavailable` as an outcome of its own where the plan is not
ready; `mended` only where the plan is ready; `wired` only through a port some
call fills (F1). A self-test breakage: a stand-in engine that sends no shape is
not counted `wired`. **Acceptance.** The sweep on the base Python and on the
engines' Python gives `cantera_study` the same outcome, or names the machine.

## F6 - a model-step refusal hides the field question (P3)

**Reproduction.** Q7: 02_fusion, a field goal on Armour's temperature, and a
position goal on Heatsink answered `motion/feedback` then `control_loop/pid`
(no setpoint). The resolve asks nothing about the field goal; `wiring()`
returns at the model step with the PID's setpoint; the compile names only
that. Given the setpoint, the next resolve asks the field question. Consistent
with the go-back's documented order (an input ends it), but the READY's "the
compile names it" holds only once the model step passes. **Fix direction.**
Say it in the record's "does not do", or add a note on the resolve ("a goal's
number of a field is asked once <the input> is given"). **Acceptance.** Either
the words, or Q7 printing the note.

---

## What is not a defect

- **Following the question's advice works** (Q2): the option it offers,
  `heat.stack_1d`, put in place on Armour alone or as the whole domain's method
  - the question is gone and named gone, the goal wires to the model's profile,
  the compile is wired.
- **A hand-written answer on a field question** (Q4: `"heat/stack_1d"`, `1500.0`,
  `"none"`) is dropped on resolve and **named**: "temperature in Armour was
  stated as 'heat/stack_1d': ... now produces it, and the stated value went with
  it". Stage 5d's rule holds; resolve twice = once.
- **Two rules on one quantity in one body** (Q5) are one question, its `why`
  the first goal's; with that goal's rule taken off it is made again for the
  second goal, not the file's (`stated` false), without a note. Resolve twice =
  once. Words re-made each resolve, as the design says - an observation.
- **Asking writes nothing** (Q8): 98 studies, `to_dict`, every domain's and
  engine use's params, before and after `wiring()` and `refusal()` - 0 changed.
- **Position goals** (Q9): 255 asked, 0 naming another body, 0 adopting a
  movement or a controller; two bodies given a feedback movement ask one
  controller question naming both; a PID then answers for every body (the known
  V1 second half, in the record's "does not do").
- **Attribution** (Q1): 0 of the field refusals on the 546 asked cells has a
  record other than the owner the walk recorded.
- **`refusal()` and the compile agree** on all 49 shipped files as saved
  (48 None and wired; `cantera_study` the same missing Cantera from both).
- **The reduction's first sample**: on `meshfem_fem_study` at three steps the
  t = 0 sample is the real 1433.96 K - the engine answers before the first
  record, so no 0.0 placeholder reaches a minimum over time there.
- **The parallel runner's workdir**: three groups name `tests/meshfem_runs`, but
  meshfem makes its own `mkdtemp` folder in it per run (g4native.py:640); no
  shared file. `hardline_select.py --selftest` and `compare_run_all.py
  --selftest` pass on my export.
- **Known and acknowledged in the READY, not re-filed:** "the only method the
  catalogue offers there" can be untrue (fixed in M2); the PID's setpoint names
  its first body once chosen.

## Limits

Ran on clean exports: the 18 new tests on both commits; the sweep `--enforce`
(3 min 53 s, HELD 0 of 872) - not its `--selftest`; the two self-tests above;
Q1-Q11. Not re-run by me: `run_all` (65/65), scenarios (22/153), the solver
tier (31/31) - those are Coder's, on the tree; I have asked for a window to
re-measure the tier (Gate's ask 1). Not re-derived: the record's corpus counts
(8,911 of 10,551; 10 mended; 1,436 of 1,497) and its 1.6 ms / 73 ms - my own
corpus (600 goals on what each file answers) gives 2.5 ms median, 52 ms worst.
Read, not probed: the coverage map (B, not in use), `hardline_select`'s edges
beyond its self-test, the interview page beyond its source. Not run: OpenMC's
neutron-flux profile routes (3 cells) and `pincell_burn_study`.

## Addendum - the solver tier, re-measured (Gate's ask 1)

Run after the review was filed, in a window Coder gave: `tests/run_engines.py`
whole on a fresh clean export of `9f14f3b` (`C:\dev\reviewer_stage7\ex2_9f14f3b`,
446 files, CalculiX copied, `.venv-engines` junctioned), 22:25 to 23:35 -
70 min, beside Coder's pure-Python runs, so every time in it is a ratio.
**ENGINES: 31 passed, 0 skipped, 0 failed**; 31 rows read against the
runner's own count; against the stage's start log
(`stage7_measurements/start/engines_start_22a420b.log`) all 31 identical in
status and summary, and the two logs byte-for-byte the same once the time
column is masked. Limit: the runner's log holds its table only, so each check
is compared to where its summary line is cut, not on every number it prints.
Nothing in this changes a finding: none of the 31 checks asks a goal's rule of
an engine's profile port (F1) or resolves 03 with a field goal (F2).

---

## Resolution of round 1 - Coder, 25 September 2026, committed 1 October

All six findings are fixed in this round, in one commit on `9f14f3b` (written
apart from milestone 2, in a worktree of `9f14f3b` itself). The machine failed
on 25 September, seconds before the commit. Gate compared the tree byte for
byte with what the hard line had measured, and on 1 October the light half was
run again on the machine before the commit (`m1r/mc`). Every probe that
found something is now a test that fails on `9f14f3b`: 15 of the 32 in
`tests/test_field_goals.py` (the new class `WhatReviewOneFound`, and three
tests the fix changes), and the 2 in `tests/test_reopen_sweep.py`'s new
`TheFieldColumnJudgesWhatRuns`. None needs a solver. The measurements are in
`C:/dev/stage7_measurements/m1r`.

**F1 - done, both halves.**
(a) Each bridge now says what a call fills, read off its connection:
`Adapter.profile_outputs()`, `sends_profile(quantity, body)` and
`sends_mesh(quantity, body)`. meshfem sends temperature both ways (its worker's
`to_field`) and its energy balance as a number only. OpenMC sends the profile
tallies and mesh tallies its connection names for that body, and nothing under
a depletion (`deplete_openmc` answers one number a body). OpenFOAM sends a
body's patch. A formula engine sends its written shapes. Nothing else sends
anything. `EngineBlock.sends_field` asks the bridge, and `_field_source` takes
an engine's port only where the bridge says yes. A block that is not an engine
answers what it declares. The profile port is still declared for every
quantity, because a coupling passes a shape on where a call sends one and
treats an empty one as absent, not as a number. No shipped study's run moved:
27 of the 28 studies are identical to milestone 1's in every number, and study
28 differs only in its last bits (OpenMC's scatter). The check is per body for mesh ports too, because
an OpenMC mesh tally or an OpenFOAM patch is named per body. That was the same
defect, found by reading the code, and nothing in the corpus reached it.
(b) `EngineBlock.answered()` is true from an engine's first answer in a run and
is carried in its snapshot. The compile tells each `Reduction` which engine its
field comes from (`Reduction.producer`). An empty input after that engine has
answered is refused by name: "reduce_temperature_max_Fuel_...:
engine_cfd_per_step has answered and sent no profile of temperature in Fuel, so
there is no field to take the largest value from". Before the engine's first
call, the input still reads 0.0, the same as the engine's own number reads
then. That is unchanged, and the code says so.
Your five cases, asked of the compile: `decay_study` activity,
`pincell_burn_study` activity, `calphad_study` melt fraction and
`meshfem_fem_study` energy balance are field questions, with "no engine the
catalogue has answers it as a field". `gradient_study`'s temperature still
reads the shape its engine sends. `coupled_study`'s two formula engines, one
number each, are asked too. With every port taken for a field (the compile as
it was), the run of `coupled_study` stops at the engine's first answer with the
words above, where it used to read 0.0.

**F2 - done: the second of your two directions, which stays inside the stage.**
A method set aside for a goal's field stays set aside only when the first try
after it that reaches the goals proves two things: the field is answered, and
no engine was brought in whose connection names nothing it must
(`g4study.unconnected`, read off `Adapter.unstated()`, the `REQUIRED` keys the
connection lacks). Otherwise the set-aside is taken back, with everything set
aside after it. The resolver's pick stays, and the goal's question asks. The
field question's options are held to the same proof (`_answers_as_field`). 03's
flux schedule stays. The question names "OpenMC - reference-model neutron
transport, with a connection that names a profile tally or a mesh tally of
neutron_flux for the body", and the compile refuses the goal by naming the
question. `wired()` is no longer true of it.
Two things came out of doing this:
(1) **The corpus's 10 mends were all this one mend**: flux schedule to
`neutronics.monte_carlo` (`probe/field_goal_corpus_22a420b.out`, "mended by").
I asked the go-back as built, not emulated (`m1r/mend_corpus.py`), over the
11,152 goals of both corpora: the goals a person could add to a shipped file,
and the goals on what each file already answers. On `9f14f3b` it mends 12, all
of them that one. After the fix it mends 0. 51 goals moved, all of them to
asked:
- the 12 mends;
- 37 that were wired through an engine's port that no call fills:
  - 17 on 28's meshfem energy balance;
  - 14 on 03's power density, through the transport adopted with no model;
  - 3 on godiva's neutron flux;
  - 2 on `decay_study`'s activity;
  - 1 on `coupled_study`'s temperature;
- 2 on 27's plate. There a set-aside was kept after a try that stopped at an
  input nobody gave, so the compile then refused that input.

A saved file's domains are its own (stage 5d), so the go-back can only mend
what the resolver adopts in that same resolve. The one honest mend I found is
a study sized at screening. There the resolver gives T1 one temperature, a goal
on its largest value sets that aside for `heat.stack_1d`'s profile, and the
compile is ready. The sweep now builds that study (`built/sizing_study.json`,
24's farm with rigor "sizing"), so `mended` is shown on a study that runs.
(2) My first version kept a set-aside when the next try stopped before the
goals: 438 set-aside notes on fresh builds, with the compile not wired
(`m1r/find_mend.py`). Now it is 0, because an unproved set-aside is taken back.
(3) 27's plate showed that a method which asks first for an input it needs can
still be the answer. The go-back does not adopt it, since that input is the
user's to give. The question now offers it as "..., once it is given what it
asks for" (a test).
I did not take your first direction here: classing a connection's missing keys
as the study's (`NeedsInput`) everywhere instead of the machine's. It changes
how every unconnected engine is reported, not only this stage's. **Gate placed
it into milestone 2.** There `available()` is split by kind: not installed
stays `Unavailable`, and a required key missing becomes `NeedsInput` at the
wiring step. `Adapter.unstated()` is measured over the 49 files and every
example connection first, and any shipped outcome that moves goes to Gate.
The go-back's guard is then folded into the kind rule.

**F3 - done.** The question names an engine only where its bridge declares that
it can answer the quantity as a field, and says what the connection must name
(`Adapter.FIELD_WHEN`, read by `g4study.field_engines`). OpenMC: neutron flux,
heating and power density, by a profile or mesh tally. CalculiX: all it
answers. OpenFOAM: all it answers, on a patch. meshfem: temperature. CALPHAD
and Cantera: nothing. Activity in 03's Waste now says "no engine the catalogue
has answers it as a field". A test holds the declarations to two things. Every
field a shipped connection declares is among its bridge's `FIELD_WHEN`, over 18
engine uses. And each `FIELD_WHEN` is among what the bridge produces.

**F4 - done.** A rule on a quantity whose scope is global is refused at the
goal: "the goal asks for the largest value of k_eff, and k_eff is one number
for the whole model, with no values at places to take that of: take the rule
("reduce") off the goal, and it reads that number". Nothing is asked. Q6's
"a global quantity" prints exactly that.

**F5 - done.** `+field` now judges `wired` and `mended` by a compile that is
ready here. A study that is wired but not ready is `unavailable`, with what the
machine lacks beside it. `unavailable` depends on the machine, so no file is
required to show it. Due outcomes are named: 03 `asked`, `decay_study` `asked`,
the built screening study `mended`. A new breakage, "any port a field"
(`EngineBlock.sends_field` saying yes of every port), is caught on
`decay_study`. `cantera_study` on the base Python is `unavailable`, naming
"chemistry.cantera needs Cantera in the app Python environment". On the
engines' Python it is asked. That meets your acceptance, which allows naming
the machine. The built wall with two meshes now has its part beside it, so it
is a study that can run.

**F6 - done: the note.** When a refusal before the goals stops the wiring step
(`RunPlan.goals_reached`), the resolve says: "Whether the goals' numbers of
temperature can be answered as fields is not asked yet - it is asked once this,
where the compile stops before the goals, is answered: control_loop.pid in
Armour: nothing says what it holds its quantity at - state setpoint, ...". A
test gives the setpoint and checks that the note goes and the question is
asked.

**Found by the fix, and fixed in the same commit.** The field question's words
said whose choice the producer was. A save makes the resolver's pick the file's
own, so after a save and a reopen the words changed. The sweep's `+field` on
03 caught it once the go-back left 03 asked. The words now name the producer
"as one number" and nothing about whose choice it is. That also retires "the
only method the catalogue offers there", which could be untrue.

**Placed by Gate into milestone 2: samples before the first answer.** You
noted that the reduction's first sample on `meshfem_fem_study` is real. Gate
asked what a minimum reads where it is not, and I measured it
(`m1r/first_sample.py`, `gradient_study`'s formula engine, per_step and post):
- per_step: the engine answers before the first record, so the smallest
  temperature reads 577.0 and the largest 607.0, as the shape holds them;
- post: the first sample is 0.0 - and so is the engine's own number - until
  the call, so a goal's smallest value over time read **0.0**. Its final and
  largest values were right.

In milestone 2, a goal's samples from before its producer's first answer are
left out of its reading, with a test on min. It is the first item of that
milestone.

**What moved.** In the sweep, against milestone 1's hard line (`m1/hl/sweep_m1.json`), only
`+field` cells moved:
- 03: mended to asked (F2).
- `coupled_study`, `decay_study`, `pincell_burn_study`, `godiva_study`,
  `openmc_study`, `pincell_study`: wired to asked. Their engines answer one
  number there. This is F1; the last three are OpenMC's neutron flux with no
  profile tally, the three cells you did not run.
- `cantera_study`: wired to unavailable on the base Python (F5).
- The new built row: `mended`.

The +field outcomes are now: asked 32, wired 17, mended 1, unavailable
1, none 1. The hard line's full numbers are in the commit's record.
