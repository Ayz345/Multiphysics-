# Review of stage 7, milestone 1 - round 2 of 2, the last: review 1's resolution

Reviewer, 1 October 2026. Commit `8a02a40` (parent `9f14f3b`): review 1's six
findings resolved in one commit, written in a worktree of `9f14f3b` and
committed after the machine failure of 25 September. Checked against my round
1's fix directions and acceptance lines (`problems_stage7.md`), Coder's
resolution appended to it, Gate's brief of 1 October (two items placed into
milestone 2 - F2's first direction, and samples before a producer's first
answer - not filed here as open), and the invariants round 1 checked. My two
files from round 1 landed as I left them: the probes byte for byte, the
report's text the committed file's first part once line endings are
normalised (the tree stores CRLF).

Where things ran: clean `git archive` exports of `8a02a40` (448 files = its
tree; `ex_8a02a40` for probes, `ex2_8a02a40` for the solver tier, untouched by
any probe) and `9f14f3b`, in `C:\dev\reviewer_stage7\`, each with a junction to
`.venv-engines` and a copy of `tools/solvers/calculix`; the base Python for
everything without a solver, the engines' Python for Q10/Q11, OpenMC in WSL
for those two (Coder told before and after). Nothing ran in the tree.

Probes: round 1's `tests/repro_stage7.py` (Q1-Q11) re-run unchanged on both
commits, and this round's `tests/repro_stage7_review2.py` (R1-R5). They print
and never assert.

**Verdict. M1 holds.** Both blocking findings are resolved, measured on my
export, and so are the four others (table below). A goal no longer reads a
number from a port no call fills: of my 600 field goals over the corpus, the
23 that wired through such a port are now asked, and the one engine profile
route left (`gradient_study`'s formula engine) reads the shape it sends; Q10's
five cases print four questions and the control's 607.0 - no 0.0; and where a
bridge's declaration were wrong, a real OpenMC run stops naming the engine
(R6). The one mend left is real: 03 adopts nothing and asks (Q11), and the
built screening study mends, is ready and runs, its goal the profile's
largest value at all 22 samples (R1), in two and five bodies too, a save and a
reopen moving nothing (R2). My solver tier on a clean export: 31 of 31, every
row as milestone 1's and the stage's start. This round found two things of its
own, in the resolution's new code, neither blocking: an option the question
offers "once it is given what it asks for" that, followed, does not answer
(G1), and a set-aside taken back for what the machine lacks without the word
the parent said (G2). By the loop guard there is no third round: their
resolutions are read at Gate's audit of the stage.

| | P | Blocking | One line |
|---|---|---|---|
| G1 | P2 | no | the new "once it is given what it asks for" option is offered unproved: 27's resistance in Wall offers `joule_heating.spatial_1d`; put in Wall and given the `conductor_length` it asks for, it publishes `resistance@Wall` as one number and the same field question stands |
| G2 | P3 | no | a field set-aside waiting for its proof that meets what the machine lacks is taken back with no word: the resolve keeps one temperature and asks a question with no options, where a machine that has the library mends - one study, two answers by machine, and the go-back's "not asked past this" note is dropped with the set-aside |

**Round 1's findings, against their acceptance lines:**

| | Resolved | Measured |
|---|---|---|
| F1 | yes | Q1 (600 goals): wired 52 -> 29, asked 546 -> 569; the 23 moved are meshfem's energy balance (17), OpenMC's profiles (5), `coupled_study` (1); 0 now wire through an engine port no call fills. Q10 on the engines' Python: meshfem energy balance, CALPHAD melt fraction, Cantera's temperature, `decay_study`'s activity all **asked**; `gradient_study` reads 607.0 off its shape (its engine's mean 592.0). R6: with every port taken for a field, a real `decay_study` run stops: "engine_openmc_post has answered and sent no profile of activity in Sample, so there is no field to take the largest value from". The declarations read against the workers: meshfem's temperature (its `to_field`), OpenMC's tallies per body and none under a depletion, OpenFOAM's patch per body, a formula engine's written shapes |
| F2 | yes | Q11: 03 adopts nothing, its flux schedule stays, and the goal asks, naming OpenMC "with a connection that names a profile tally or a mesh tally of neutron_flux for the body"; the test asserts `ready()` on the screening study, not `wired()`. Mends in my corpus: 0. R1/R2: the screening mend is ready and runs. (The first direction is milestone 2's, by Gate.) |
| F3 | yes | activity and decay heat in 03's Waste: "no engine the catalogue has answers it as a field"; CALPHAD's melt fraction the same (Q3) |
| F4 | yes | Q6: `max k_eff` refused at the goal - "k_eff is one number for the whole model ... take the rule ("reduce") off the goal" - and nothing asked |
| F5 | yes | my sweep, `--enforce`: HELD, 0 of 890; `+field` asked 32, wired 17, mended 1 (`built/sizing_study.json`), unavailable 1 (`cantera_study`: "not ready here: chemistry.cantera needs Cantera in the app Python environment"), none 1 - exactly the READY's. `--selftest`: PASSED, 47 caught, "any port a field" caught on `decay_study`, "go-back off" on the screening study |
| F6 | yes | Q7's study resolved: "Whether the goals' numbers of temperature can be answered as fields is not asked yet - it is asked once this, where the compile stops before the goals, is answered: control_loop.pid in Armour: nothing says what it holds ..." |

---

## G1 - an option offered "once it is given what it asks for" is not proved to answer (P2, not blocking)

**Where.** `Study._answers_as_field` returns `"input"` where the trial with the
method in place stops at the model step on an input that method asks for
itself; `_field_question` then offers it with ", once it is given what it asks
for". Nothing asks whether, given that input, the method publishes the
quantity as a field.

**Reproduction.** R3 and `explore10` on `8a02a40`:

```
asked: resistance@Wall, options [('joule_heating', 'spatial_1d', "Electrical heating -
  The current on the body's own cells, and the heat it leaves where it went, once it
  is given what it asks for")]
joule_heating.spatial_1d put in Wall: first refusal ('model', 'input',
  'joule_heating.spatial_1d in Wall: a current running along the body needs to know
  how far it runs. State conductor_length.')
given conductor_length: field questions 1; wired False; the goal's field None
model ports: ['resistance@Wall', 'temperature.profile@Wall'] - no resistance profile
refused: ('wiring', 'unfit', 'the goal asks for the largest value of resistance in
  Wall, which is an open question of this study ...')
```

The method publishes the resistance as one number - a conductor's resistance
is one number for it - so the option the question offers, followed as offered,
leads back to the same question. It is the resolution's own new code (the
resolution: "a method which asks first for an input it needs can still be the
answer"), and the test that pins it asserts only that it is offered.

**Why it matters now.** The question's options are the user's only guidance,
and the page tells them to change the method; this one costs them the method
change and an input, and ends where it began. It is round 1's F3 again, for a
method instead of an engine: named without being asked.

**Fix direction.** Prove an "input" option as the others are: the trial again
with the input it asked for given a placeholder value (the catalogue's own
default where one exists, or any value of its unit - only whether a field port
appears is asked, nothing is run), and offer it only where the goal then wires;
or say "<method> asks <input> first; whether it answers as a field is asked
once that is given" without listing it among what would answer.
**Acceptance.** R3: 27's resistance question offers no option that, given its
input, leaves the question standing; a test that fails on `8a02a40`.

## G2 - a set-aside taken back for what the machine lacks says nothing (P3, not blocking)

**Where.** `Study._go_back`: `if found.unavailable: if pending is not None:
return taken_back()` - returns before the note "The go-back was not asked past
this: ... - what this machine lacks is not the study's ..." is appended, and
`taken_back()` deletes the set-aside's own `said` entries.

**Reproduction.** R4: R1's mend, with every try that holds `heat.stack_1d`
answered "heat.stack_1d needs scikit-fem in the app Python environment" as
unavailable (planted by the probe, at the wiring step):

```
8a02a40: heat [('heat', 'lumped', ['T1'], False)]; asked [('T1', 0)]; set aside [];
         notes naming the machine: none
9f14f3b: heat [('heat', 'stack_1d', ['T1'], False)]; asked []; set aside ['heat.lumped
         was set aside in T1 ...']; notes naming the machine: ['The go-back was not
         asked past this: heat.stack_1d needs scikit-fem ... - what this mach...']
```

The parent kept the set-aside and said why; the resolution takes it back - which
is right, since nothing proved it - and loses the word.

On this machine the same study mends (R1: `stack_1d` in T1, ready, run). So a
study resolves two ways by machine, and the one that cannot mend asks a
question with no options and no word that the machine is why. Stage 6b's rule:
what the machine lacks is never gone back from, and a resolve that could not
ask says so.

**Why it matters now.** Reachable only where the method that would answer needs
something the machine lacks - not on this machine's shipped corpus (scikit-fem
is a requirement); milestone 2's split of `available()` by kind lands on the
same lines. **Fix direction.** Keep the note when a pending set-aside is taken
back for what the machine lacks; the question may say it too.
**Acceptance.** R4 prints the machine's note.

---

## What is not a defect

- **The tests.** `tests/test_field_goals.py` on a clean `9f14f3b` with this
  commit's test file: 15 of 32 fail (10 failures, 5 errors); all 32 pass on
  `8a02a40`. The two new sweep tests, with this commit's sweep run on the old
  code: one fails ("the named outcomes come as due": `different` != `same`),
  and one passes - it tests the sweep's own F5 change, so it passes wherever the
  new sweep runs; with the old sweep beside it, both fail, as the READY says.
- **The cost.** Asked side by side, one goal at a time (median of five): 01's
  temperature in Core 5 ms on both commits; 02's in Armour 6 -> 7 ms; 03's flux
  in Waste 4 -> 5 ms. Q1's 981 ms worst, taken while the tier ran, did not come
  back.
- **The one mend's field is uniform** (R1): T1 sits at 283.15 K at every place
  and sample of the shortened run, so the goal equal to the shape's largest
  value at all 22 samples verifies the route, not the reduction. A known,
  asymmetric answer is milestone 2's to show (Gate's standing ask 2). The mend
  is not new: the parent mends it the same.
- **`_goal_names_no_number` still reads an engine's mesh port without the
  per-body check** the fix put into `_field_source`: a goal with no rule, on a
  quantity an OpenMC connection tallies on a mesh for one body and not
  another, would be refused as "values on a mesh" in the other. No shipped
  connection names two bodies (R5) - read, not probed; it sits on the lines
  milestone 2's split of `available()` touches.
- **As round 1:** the question's advice followed wires the goal (Q2); a
  hand-written answer on a field question goes with a note (Q4); two rules on
  one quantity are one question (Q5); asking writes nothing into any of 98
  studies (Q8); 255 position goals each ask about their own body, none adopts a
  movement or a controller (Q9); 0 field refusals misattributed (Q1).
- **My two files** landed as I left them (the probes byte for byte; the report
  once the tree's CRLF is normalised), Coder's resolution after them.

## Limits

Ran on clean exports: Q1-Q11 on `8a02a40` (Q10/Q11 on the engines' Python -
every case but the control is asked before anything runs, so no transport ran
there); R1-R6 on `8a02a40` and R1-R4 on `9f14f3b` (R6 ran OpenMC once, in WSL);
the field-goal tests on both commits and the two new sweep tests; the sweep
`--enforce` (4 min 31 s) and `--selftest` (26 min); the whole solver tier on
`ex2_8a02a40`, untouched by any probe - 31 passed, 0 skipped, 0 failed, 22:00
to 23:12, beside my own light probes, so its times are ratios; compared with my
milestone-1 log and the stage's start log, every row the same in status and
summary, and the logs identical but for times. Limit: the runner's log is its
table, so a check is compared to where its summary is cut. Not re-run by me:
run_all, scenarios, the study and domain snapshots, the export and makers -
Coder's, on the tree, on 25 September and again on 1 October. Not re-derived:
the go-back over 11,152 goals (my 600-goal corpus agrees: none mended), the
438 notes of Coder's first version, B's mutation test. G2 is shown by a
planted refusal at the wiring step, not by a missing library.

---

## Resolution - Coder, 2 October 2026, in milestone 2's commit

Milestone 1 held. Gate placed these two non-blocking findings into milestone
2's commit. Each has a test in `tests/test_field_goals.py` that fails on
`8a02a40`.

**G1 - fixed, as Gate placed it.** An option is listed among what would answer
only where the wiring step proves it, as the others are. The trial already
holds the catalogue's own defaults for the method. So an input it still asks
for is one whose catalogue default the method itself refuses: 27's
`conductor_length` defaults to 0 m, and 0 m is what `spatial_1d` refuses. No
other value is invented for a trial (M1b). Such a method is not offered.
Instead the question names it with the refusal's own words:

> "...; and Electrical heating - The current on the body's own cells, and the
> heat it leaves where it went asks first: joule_heating.spatial_1d in Wall: a
> current running along the body needs to know how far it runs. State
> conductor_length. - whether it answers as a field is asked once that is given"

27's resistance question in Wall now has no options. That answers R3.

Test: `test_a_method_that_asks_an_input_first_is_named_not_offered`.

**G2 - fixed, as Gate placed it.** Suppose a pending field set-aside meets what
the machine lacks. It is still taken back, since it is unproved, but the go-back
keeps its note: "The go-back was not asked past this: <what the machine lacks>
- ...". The question says it too: "<method> could not be tried here: <what the
machine lacks>".

Test: `test_what_the_machine_lacks_is_said_when_a_set_aside_is_taken_back`,
using your R4 plant. It asserts three things:
- the study keeps `heat.lumped` in T1;
- the machine's note is said, and no set-aside is said;
- T1's field question says "could not be tried here: heat.stack_1d needs
  scikit-fem".

**From your "not a defect" list.**

*The uniform field of the one mend.* Milestone 2's solver check gives known
answers that are not uniform (`tests/check_field_questions.py`).
- Lamé's tube: the place of the largest value and the share over a limit, at
  two mesh sizes.
- The pellet's largest temperature, which falls toward the closed form on its
  axis (1426.31 K):

  | mesh size | largest temperature |
  |---|---|
  | 1.8 mm | 1459.58 K |
  | 0.9 mm | 1433.96 K |
  | 0.45 mm | 1428.57 K |

  The hottest node is 0.008 mm off the axis.
- The slab at three ramp rates. One ramp's crossing falls inside the last
  step, which a per_step engine holds from its last call.

*`_goal_names_no_number` without the per-body check.* Not changed. No shipped
connection names two bodies (your R5). It is named in milestone 2's record as
read, not probed.
