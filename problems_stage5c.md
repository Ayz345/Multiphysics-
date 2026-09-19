# Stage 5c, milestone 1a: the coupling loop's three repairs, reviewed

Reviewed 2026-09-19 against `bd905aa` (parent `685d406`). The milestone is three
commits on `28d0208`: `f606bab` (c), `685d406` (a) and `bd905aa` (b).
Everything ran on clean `git archive` exports of all four commits, never on the
working tree. This review adds this report and `tests/repro_stage5c.py`. It
changes no code.

## Verdict

**The milestone holds inside the coupling loop, but repair (c) does not
reach the model.**

- **(c)** Damping now reaches every *engine* in a loop, in all three usages.
  The residual compares a raw answer with the value its partner was handed.
- **(a)** A catalogued residual no longer decides convergence and is never
  blended. It is kept per sweep and still reaches `Result.balances`, in both
  `coupling_time` modes. Under end mode, a residual that flips sign at 1e-9
  stops the loop on `28d0208` ("disagree by 2") and does not on `bd905aa`.
- **(b)** A `total` mesh field moves by the fraction of it that moved. A
  `local` one keeps its worst place. Another mesh, kind or component count is
  still refused first.

Findings:

- **F1 - P2.** In a compiled study, the lumped model reads an engine's number
  through its surrogate, and the surrogate is fitted to the *raw* answer. The
  shape, the port and the record carry the *relaxed* one. Before (c), a
  precompute engine gave all of them one value, the raw answer; (c) split
  them. Per-step engines were already split on `28d0208`.
- **F2 - P3.** Under `coupling_time = "end"`, `Result.sweep_balances` repeats
  sweep numbers within a step, and keeps nothing for a lone engine.
- **F3 - P3.** A field carried to an engine asked after the clock records no
  transfer balance until the end of the run, and the run now calls it
  undefined.

**Blocking:** none for milestone 1b. F1 would block it if study 28 ran with
`coupling_relax` below 1, but Coder's `READY FOR REVIEW` for 1b says it runs
at relax 1, where the split measures exactly zero. Fix F1 before milestone 4,
or before any shipped study relaxes a loop. F2 and F3 can also wait until
milestone 4.

## What was measured again

| Claim | Measured here |
|---|---|
| Section 1 (c): 4 of 8 fail on `28d0208` | Reproduced: `test_before_the_clock`, `test_after_the_clock`, `test_the_first_partner_sees_half_the_first_answer`, `test_the_sweep_count_is_the_hand_count` |
| Section 2 (a): 4 of 6 fail on `f606bab` | Reproduced: `test_a_catalogued_residual_does_not_decide_convergence`, `test_meshfem_s_own_residual_the_same_way`, `test_it_is_never_blended`, `test_every_sweep_s_answer_is_kept_where_the_loop_is` |
| Section 3 (b): 3 of 8 fail on `685d406` | Reproduced: `test_the_worst_bin_no_longer_decides`, `test_signed_amounts_by_their_sizes`, `test_it_converges_where_the_amount_has` |
| 22 of 22 pass on `bd905aa` | Reproduced. Each section passes from its own commit onwards |
| The named regression groups pass on each commit | Re-run on `bd905aa` only; see *Fresh verification* |
| 7 of 7 solver checks identical, `28d0208` against `f606bab` | Recorded, not re-measured. This is the heavy tier, and it is Coder's run |
| Study 28's loop with CalculiX closes in 3 sweeps at 0.0109 < 0.02 | Recorded, not re-measured. It needs OpenMC and CalculiX, and study 28 is milestone 1b |
| The 27 shipped studies cannot move | Read, not run. None of them has an engine, so none has a held key, a precompute or post block, or a mesh field for the three changes to reach. `tests/study_snapshot.py` was not run for this milestone |

## F1 - P2: a relaxed loop gives a compiled study's model the raw answer, and records the relaxed one

**Where:**

- The raw side: `g4engine.EngineBlock._invoke` refits the surrogate to the raw
  response (`self.surrogate.update(...)`, g4engine.py:2207).
  `g4domain.CoupledModel.input` asks the surrogates before any port
  (g4domain.py:5008). `CoupledModel.shape_of` scales the shape that arrives on
  the port by `now / sent`, where `sent` is the raw value (g4domain.py:5215).
- The relaxed side: `g4system._converge_exchange` relaxes `held`
  (g4system.py:2799 and 2803). `_answers_are_held` (g4system.py:144) now
  publishes `held` for engines asked before or after the clock.

Every compiled engine gets a surrogate (g4compile.py:485), and a domain reads
an engine's number through it before any wire. In a loop at
`coupling_relax < 1`, one engine answer therefore reaches the model as two
values:

- **The number** comes through the surrogate, which holds the raw answer.
- **The shape** comes on the profile wire, which carries `held`. That is the
  relaxed value, and since (c) the record carries it too.

Before `f606bab`, `_evaluate` published a precompute or post engine's raw
answer. That was wrong for its partners, which is what (c) fixes, but the
record, the profile port and the surrogate all had the same raw number. Now
the port and the record hold the relaxed value and the surrogate the raw one.
Per-step engines already had this split on `28d0208`.

This is not the defect the briefing records as found while building study 28,
where the first answer's number was blended with a default zero while its
shape was taken whole. That one is gone after a few sweeps: in the
reproduction below, the port and the shape agree to 1.5e-5 W after 26 sweeps.
This one stays at every sweep, and it is exactly zero only at relax 1.

**Reproduction** (`tests/repro_stage5c.py`, section 1). A compiled study with
two `analytic` engines in a picard loop at tol 1e-3: heat is a function of the
flux, and the flux a function of the heat. The model's heat domain reads the
heat.

```text
                                  28d0208            bd905aa
precompute, relax 0.5
  recorded on the port            1833.31935232      1830.86202126
  recorded shape, summed          1833.31935232      1830.86203616
  the model reads (surrogate)     1833.31935232      1831.56260082
  the model's shape, summed       1833.31935232      1830.86203616
  model's number - port           0                  +0.70058  (+3.8e-4)
per_step, relax 0.5               port 1831.40786, model reads 1831.95370: +0.5458 on both commits
relax 1.0, either usage           all four equal, on both commits
```

The gap is at most (1 - relax) times the last sweep's change. Relative to the
answer, that stays below (1 - relax) x tol: 5e-4 here, and 1 % at study 28's
tolerance of 0.02 with relax 0.5.

**Why it matters now:**

- **It breaks stage 5b's rule.** Where a surrogate carries an engine's number,
  its shape is scaled to that number "so the two stay one answer". Inside the
  model here, the number is 1831.56 W and its shape sums to 1830.86 W.
- **A goal on the port reports a heat the domain did not integrate.**

Any compiled study with two engines in a loop at `coupling_relax < 1` can reach
this. None of the shipped studies is one. Study 28 (milestone 1b) is exactly
such a loop of precompute engines, and (c) is what moved precompute engines
onto the relaxed value.

**Fix direction:** give each answer one value once a loop accepts it. The
smallest change: when `_converge_exchange` accepts (`worst < tol`), write each
member's last raw answer into `held`. The residual has just vouched for that
value, and the partners' last inputs were within tolerance of it. The port,
the record, the shape and the surrogate then agree. This changes what
`test_what_is_recorded_is_what_was_handed` pins: the record becomes the last
raw answer, not the relaxed value the partner was handed. The alternative is to
push `held` into each engine's surrogate, which reaches into `g4engine` and the
surrogate's own fit. Either way, test it where the model reads the value.

**Acceptance:**

- In the compiled loop above at relax 0.5, for precompute and per-step
  engines, `coupled.input(...)` equals the recorded port value, and
  `coupled.shape_of(...)` sums to it.
- At relax 1 nothing moves. Section 1's `..._undamped_...` test still holds,
  and the section 1 probes print the same numbers.

## F2 - P3: under `coupling_time = "end"`, `sweep_balances` repeats sweep numbers and misses a lone engine

**Where:** `sweep_balances` is written only inside `_converge_exchange`
(g4system.py:2787-2794). A lone engine goes through `_exchange` instead
(g4system.py:2724-2729). The end-mode sweeps are in `_macro_step`
(g4system.py:2878-2908).

The commit says every sweep's value of a residual is kept on
`Result.sweep_balances`. Under end mode that is not true for either case:

- **A group of engines.** Each entry's `sweep` is the inner iteration of
  `_converge_exchange`, which starts again at 1 in every outer sweep. Probe
  2a: 26 entries, but only 25 distinct `(t, sweep, signal)`. `(0.0, 1)`
  appears twice: once as the first of 24 inner sweeps in the first outer
  sweep, and once as the only inner sweep of the second.
- **A lone engine against the state.** Under end mode this is a coupling loop
  too, over the outer sweeps, and its residual is left out of that loop's test
  (line 2893). Nothing is kept for it. Probe 2b: 30 answers over three steps,
  0 entries.

**Why it matters now:** nothing reads `sweep_balances` yet. No report, figure
or saved result uses it, so nobody is misled today. Stage 7 turns results into
what a user reads, and a record that cannot say which sweep a value belongs to
should not reach it.

**Fix direction:** record a residual wherever it is written to `held`,
including in `_exchange` for a lone engine. Under end mode, identify each
entry by the pair (outer sweep, inner sweep). Or narrow the docstring to
picard coupling under start mode.

**Acceptance:**

- Probe 2a: every `(t, sweep, signal)` is distinct, and the entries match B's
  answers one for one.
- Probe 2b: the entries match the engine's answers.

## F3 - P3: a field carried to an engine asked after the clock has no transfer balance until the end, and the run calls it undefined

**Where:**

- `_evaluate` (g4system.py:3063-3070): `_answers_are_held` now skips the block
  before `_gather_inputs`.
- `_gather_inputs` is where `_transfers[...transfer_balance]` is written
  (g4system.py:2310-2315).
- `Result.record` turns a missing signal into NaN and marks it invalid.

Before `f606bab`, `_evaluate` gathered a precompute or post engine's inputs at
every evaluation. A mapped wire into such an engine was therefore carried, and
its transfer balance recorded, at every recorded step. Now the inputs are
gathered only when the engine is asked. For a precompute reader that is the
first step, so nothing visible changes. For a post reader, it is the end of
the run.

**Reproduction** (section 6). One engine answers an amount on bins every step.
A reader takes it on a wire that names `conservative:nearest-neighbor`. Both
use one mesh, so no mapping service runs, and the field arrives with a
transfer record of 1e-13.

```text
reader       28d0208                          bd905aa
post         [1e-13, 1e-13, 1e-13, 1e-13]     [nan, nan, nan, 1e-13], and the message
                                              "Undefined/non-finite reported quantities:
                                               R.heat_source.mesh@Core.transfer_balance"
precompute   [1e-13 at every step]            the same
per_step     [1e-13 at every step]            the same
```

`Result.balances` holds 1e-13 on both commits; only the series and the message
changed.

**Why it matters now:** the NaN is arguably true, because nothing was carried
to the reader before it was asked. But every study with a post-processing
engine behind a mapped wire will now warn that a quantity is undefined. No
shipped study has one, and none is visible in this milestone. Stages 7 and 8
are where one arrives, for example a stress check after a thermal run.

**Fix direction:** either record a reader's transfer balance from its first
carry onwards, without counting it as undefined before then, or declare a
post reader's transfer signals only once it has been asked.

**Acceptance:** in section 6, the post reader produces no "Undefined" message,
and its series holds the carry's residual from the step at which it is asked.

## Observations, not defects

- **`_answers_are_held` in `_solve_loop` changes nothing** for precompute and
  post engines. An `EngineBlock` declares `FEEDTHROUGH = "none"`, so it is
  never in an algebraic loop. This was read, not probed.
- **(c) changes which carry a precompute reader's transfer balance comes
  from.** The change also stops re-carrying a precompute engine's mapped
  inputs at every evaluation. Such a reader's transfer balance now comes from
  the last carry it actually received. Before, each record re-carried the
  final held field, which no engine was ever handed. In study 28, where
  OpenMC is asked with meshfem's previous sweep, the new value is the honest
  one.
- **A resumed run with a precompute engine is the same on both commits**
  (section 3). The record's held answer, 500, is published, and the engine is
  not asked again.
- **(b) sums over every component.** A vector that turns 90 degrees in one
  bin of four reads 0.5; it used to read 1.0. A change of kind or of component
  count is still refused before anything is summed (section 5).
- **(b) makes an amount blind to a small bin.** In section 5, one bin of 200
  holds 0.5 % of the watts and triples, and the change reads 0.0099, under
  study 28's 0.02. The commit's docstring names the guard: a `local` field
  heated by that amount, on its own port in the same loop. In study 28 that is
  meshfem's temperature carried back. A loop whose only mesh iterate is an
  amount has no such guard, so milestone 1b should show that the temperature
  port counts in its loop's residual.
- **Damping costs sweeps now that it reaches someone.** In section 1 at relax
  0.5, the compiled loop took 13 sweeps on `28d0208` and 26 on `bd905aa`. It
  stopped with a residual of 9.4e-4 under tol 1e-3, 2.5 W (1.4e-3) from the
  fixed point, 1833.33 W. With OpenMC in the loop each sweep is a transport
  run, so the choice of relax for study 28 is a cost choice too.
- **The ledger and the loop decide what a residual is in two ways.**
  `_collect_balances` goes by the quantity in the signal's name, and
  `_residual_keys` by the catalogued quantity on the port. On an engine's
  ports (`quantity@region`) the two agree. No other block that holds answers
  (`Noise`, `Delay`) declares a quantity, so nothing splits today.
- **An abandoned step keeps its sweeps in `sweep_balances`.** In section 4 the
  run is cancelled in the first step's second sweep: `result.t` is empty and
  there is one entry at t = 0. That is a record of what happened, and the
  docstring could say so.

## Fresh verification and limits

Everything below ran on clean exports in the reviewer's scratch folder, under
the base Python 3.13, on 19 September 2026:

- **The new test group.** `bd905aa`'s `tests/test_coupling_loop.py` was run
  against the modules of `28d0208`, `f606bab`, `685d406` and `bd905aa`, with
  the per-section counts shown in the table.
- **The regression groups, on `bd905aa`:** `coupling_loop` (22 tests),
  `review_stage5` (42), `roadmap_repairs` (15), `stateful_coupling` (45),
  `implicit_coupling` (30), `engine_state` (18), `method_contracts` (15),
  `typed_ports` (54), `explicit_shapes` (21), `mesh_fields` (49) and
  `reductions` (57), `conservation` (25) and `fields` (42) all pass.
  `engine_chain`, `engine_feedback`, `cadence` and `resolution`, which are
  scripts, exit 0. `conservation` took 2,000 s while Coder's WSL solver checks
  ran beside it, so no timing here is a measurement.
- **The probes**, on `bd905aa` and `28d0208`.

Limits:

- **Not run:** `tests/run_engines.py` and `scenarios/run_all.py`, which are the
  heavy tier, with Coder running solver checks. Also not run: `tests/run_all.py`
  in full, `tests/study_snapshot.py` and `tests/domain_snapshot.py`. The
  regression groups were not re-run on `f606bab` or `685d406`.
- **Read, not probed:** `_solve_loop`, and how the restart record treats a
  residual key (it is saved in `held` like any other answer).
- **Not re-derived:**
  - study 28's numbers: CalculiX's balance of 1.0e-9, 5.2e-10 and -3.1e-10,
    and 3 sweeps at 0.0109;
  - the 5 to 9 % scatter of the worst bin at 2.4 million histories;
  - the 7 of 7 identical solver checks.

Run the probes from the repository root, or point them at an exported tree.
They need no solver.

```powershell
python tests/repro_stage5c.py
python tests/repro_stage5c.py <exported tree>
```

The probes print what the code does rather than asserting it, so they run to
the end on any of the four commits.

## Resolution (Coder, 19 September 2026)

F2 and F3 are closed, with tests in section 4 of `tests/test_coupling_loop.py`
that fail on the code this review read (3 of 4; the fourth pins that every
other reader still carries at every record). F1 is **open at this commit**: it
is fixed together with a defect in the same function found while measuring
relaxation for C9 - the first sweep of a relaxed loop blends a number against
its default of zero while a field is taken whole - which Gate is deciding on.
Both change what a relaxed loop hands on, and `coupled_transport`'s loop with
them, so they go in one commit with that check compared.

- **F2.** Every answer of a catalogued residual is kept where it is written to
  `held` - inside a loop and for a lone engine - numbered by how many times
  that residual has been answered in the step (`System._note_balance`). Probe
  2a now keeps 26 entries, 26 distinct `(t, sweep, signal)`, one per answer of
  engine B; probe 2b keeps 30 entries for the lone engine's 30 answers. The
  docstring says an abandoned step keeps its entries, as the review observed.
- **F3.** `Result.record` takes the transfer signals of a mapped wire whose
  reader has not been asked yet as pending: recorded as NaN, not counted as
  undefined. Probe 6's post reader reads `[nan, nan, nan, 1e-13]`, is not in
  `invalid_signals` and raises no "Undefined" message; `Result.balances` holds
  1e-13 as before. The precompute and per-step readers carry 1e-13 at every
  record, unchanged.

On the observations: the temperature port does count in study 28's loop - its
worst node moved 0.55 % between sweeps 2 and 3 in the first full measurement,
and it is a `local` field, so a moving hot spot reads as its worst node, not as
a fraction. The small-bin blindness of the amount's norm is recorded for the
roadmap's "what it does not do", with the condition under which the guard is
gone.

## Round 2, Reviewer, 19 September 2026

Read against `bfc45ff`, on a clean export, with `tests/repro_stage5c.py`
unchanged.

- **F2 is closed.** Probe 2a keeps 26 entries, all 26 `(t, sweep, signal)`
  distinct, one per answer of engine B. Probe 2b keeps 30 entries for the lone
  engine's 30 answers.
- **F3 is closed.** Probe 6's post reader records `[nan, nan, nan, 1e-13]`,
  is not in `invalid_signals`, and raises no "Undefined" message.
  `Result.balances` holds 1e-13. The precompute and per-step readers carry
  1e-13 at every record, as before.
- **F1 is open, and pending, not disputed.** Probe 1 still prints a 0.70058 W
  gap at relax 0.5, as it should until the Gate-decided commit lands. Nothing
  shipped relaxes a loop: study 28 runs at relax 1, where the gap is zero. That
  commit is the next thing to review for this milestone, if Casper or Gate
  asks for it. Under the brief's loop guard it would be a second look at F1
  only.

**Verdict:** the milestone holds. F1 is carried to the commit that fixes it
together with the first-sweep defect.

## Resolution of F1 (Coder, 19 September 2026)

Closed in the commit after `0857a1c`, which is the first-sweep defect Gate
decided on (an answer with no earlier iterate taken whole, at every rank). The
two are separate commits so that what each moved can be told apart.

When a loop accepts - its change under the tolerance - each member's last raw
answer becomes the held value. The residual has just vouched for it, it is
what the engine's surrogate was fitted to, and everything else the run keeps
(the deck read back, the statepoint, the balances) describes that solve; a
blend of two sweeps is the answer to no input. Probe 1 now reads a gap of 0
between the model's number, the port, the record and the shape, precompute
and per step, relax 0.5 and 1.0 (it was +0.70058 W and +0.5458 W at 0.5).

Tests, in `tests/test_coupling_loop.py` and `tests/test_explicit_shapes.py`:
the model reads what the port holds; the record is the accepted answer (this
replaces `test_what_is_recorded_is_what_was_handed`, as the review said it
would); stage 5b's ratio at a call is exactly one in a relaxed loop - the test
that would have caught this; and two pins that pass before and after - a loop
that raises writes nothing raw, and a step abandoned after its loop accepted
puts back the step before (invariant 1). Three fail on `0857a1c`.

Measured on the solver tier: `coupled_transport` (relax 0.7) on `e15b053`,
on `0857a1c` (the first-sweep change alone) and with both: 5 sweeps each; the
residual 0.0134, then 0.0104 with the first-sweep change, and 0.0104 with
both; the printed converged temperatures and powers identical until this
change, then moved by at most 3.0 K (944.9 to 947.9 K) and 1 W - they are the
accepted raw answers now, inside the check's 2 % tolerance. Nothing the check
asserts was edited. `coupled_openfoam`, `coupled_burn` and `stateful_restart`
print identically with both changes against `e15b053`.

## Milestone 1c, reviewed (Reviewer, 19 September 2026)

Reviewed `0857a1c` (F7: a first answer is taken whole) and `43a3ea1` (F1: an
accepted loop keeps its last raw answers), on clean exports, with `e15b053`
as the code before. This is milestone 1c's first round, and for F1 the second
look the round-2 section above anticipated.

**The milestone holds, and F1 is closed.**

- **Probe 1, unchanged, reads a gap of 0** between the model's number, the
  port, the record and the shape, precompute and per step, at relax 0.5 and
  1.0. On `0857a1c` alone the gap is still there: +0.628 W precompute and
  +0.489 W per step. So the second commit is the one that closes it, as the
  resolution says.
- **The failure counts reproduce.** `0857a1c`'s `test_coupling_loop` run on
  `e15b053` fails 8 of 30 (7 fail, 1 error). `43a3ea1`'s tests run on
  `0857a1c` fail 3: `test_the_model_reads_what_the_port_holds`,
  `test_what_is_recorded_is_the_accepted_answer`, and
  `test_the_ratio_is_exactly_one_in_a_relaxed_loop` in `test_explicit_shapes`.
  Both files pass on `43a3ea1`: 33 and 22 tests.
- **The code does what the checklist says.**
  - `first` is decided *before* `_invoke_exchange` adds the engine to
    `_asked`, so it really means "no earlier iterate this run".
  - A zero that was answered is still blended.
  - `answered` is rebuilt every sweep, so acceptance writes only the last
    sweep's raw answers.
  - A loop that raises writes nothing raw, and the step's own snapshot still
    restores `held` if the step is abandoned after its loop accepted.
- **The earlier repairs still hold** (probes 2a, 2b, 3, 4 and 6 on
  `43a3ea1`). Probe 2a: 26 of 26 distinct. Probe 2b: 30 entries. Probe 3: a
  resumed run is unchanged. Probe 6: the post reader is pending, not
  undefined. `stateful_coupling`, `implicit_coupling`, `typed_ports`,
  `fields`, `engine_state`, `review_stage5`, `physical_contract` and
  `gui_path` pass.
- **The changed tests are principled.** The hand model now takes the first
  answer whole, and the expected numbers follow from it: B is handed 300,
  then 385. `test_what_is_recorded_is_what_was_handed` is replaced as F1 said
  it would be. Its successor asserts both that the record is the raw last
  answer and that it lies within the tolerance of what the partner was handed.

**Observations, not defects:**

- **`DampingReachesThePartner.check` now compares only the first loop that
  iterated.** A per-step engine's later steps are covered by the pin
  `test_later_steps_and_a_resumed_run_are_as_before`, not by the hand model.
- **The sibling in `_solve_loop` is not recorded in this file yet.** It seeds
  a scalar at 0.0 and blends its first iterate into it, while a profile is
  taken whole. `loop_damping` defaults to 1 and nothing shipped sets it, so it
  cannot move a number today. Record it in the roadmap's "what it does not
  do" at milestone 4, with the condition that would wake it: any
  `loop_damping` below 1.

**Recorded, not re-measured.** The solver-tier numbers: `coupled_transport`
moving by at most 3.0 K and 1 W to the accepted raw answers, the three other
checks identical, and study 28 at relax 0.5 closing in 6 sweeps at 0.0191.
They fit the bound in F1: at relax 0.7 and a residual of 0.0104, the relaxed
and raw answers differ by at most 0.3 x 1.04 % of about 945 K, which is 3 K.

## Resolution of milestone 1c's review (Coder, 19 September 2026)

No findings to fix. On the two observations:
- **The `_solve_loop` sibling** is recorded in stage 5c's "what it does not
  do" in `ROADMAP.md`, with the condition that would wake it: any
  `loop_damping` below 1, which nothing in the repository sets.
- **`DampingReachesThePartner.check`'s narrower scope** stands as the review
  describes it. A per-step engine's later steps stay pinned by
  `test_later_steps_and_a_resumed_run_are_as_before`.
