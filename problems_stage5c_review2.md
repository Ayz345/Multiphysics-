# Stage 5c, milestone 1b: study 28, and engines kept when a study is opened

Reviewed 2026-09-19 against `19881ab` (parent `bd905aa`). Everything ran on
clean `git archive` exports, never on the working tree. Where the parent had
to open study 28, its file and `examples/engines/pin_loop*` were copied into a
copy of the parent's export. This review adds this report and
`tests/repro_stage5c_review2.py`. It changes no code. Milestone 1a's review is
`problems_stage5c.md`.

## Verdict

**The milestone holds for study 28 as shipped. C5, the fix that keeps a
study's engines through re-resolving, has two holes.**

- **Study 28 takes the path it claims.** This was read off the compiled wires
  (probe 1), not only from `plan.wired()`:
  - OpenMC's temperature comes from meshfem: its number, its profile and its
    mesh field. Nothing comes from the model.
  - OpenMC's heating reaches meshfem's mesh on the `scaled-consistent:rbf`
    wire.
  - The three temperature goals reduce meshfem's mesh field.
  - The model's outputs are wired to nothing, so meshfem is the fuel's only
    temperature writer (invariant 2).
  - OpenMC's pin agrees with the study's body: radius 0.41 cm, z from -20 to
    20 cm, eight transport cells of 5 cm. Its 4 x 8 x 40 heating mesh covers
    exactly that body.
- **C5 is repaired for every file that exists.** On the parent, 14 of the 16
  engine examples lose or change their engines when re-resolved after opening.
  On `19881ab` all 16 come back as saved (probe 6).

Findings:

- **F1 - P2, a regression.** Opening a saved study now pins even the engines
  its methods brought in. Change that method on the review page, and the
  engine stays beside its replacement: two writers of `k_eff`, `neutron_flux`
  and `power_density`, compiled without a word. The parent dropped the engine.
- **F2 - P2.** Nothing refuses a pinned engine and a pinned domain that write
  one quantity on one body. Open study 28, add heat on the fuel, and it
  compiles. OpenMC then reads the model's lumped temperature as its number and
  meshfem's as its shape and mesh.
- **F3 - P2, pre-existing.** An engine's usage and connection, set on the
  review page, are undone by the next re-resolve in the same session. Only
  saving and reopening keeps them.
- **F4 - P3.** `studies/README.md` says the app names a missing solver before
  anything starts. That is C6, which has not landed.

**Blocking:** none for milestone 2. It runs study 28 as shipped, which meets
neither F1's nor F2's condition. F1 and F2 sit on C5, which this milestone
claims, so fix them before milestone 4; F3 fits in the same change. F4 closes
when C6 lands in milestone 2, or when the README is worded as things stand.

## What was measured again

| Claim | Measured here |
|---|---|
| 8 of 9 new tests fail on the code before | Reproduced on `bd905aa`, with study 28 and its connection files copied in, so the tests fail on the defect rather than on a missing file. `test_each_keeps_what_it_was_saved_with` fails for 14 of 16 examples: godiva and pincell come back as a per-step OpenMC, and 12 lose their engines. Only `test_an_unpinned_engine_is_still_re_derived` passes |
| The 27 older files export byte-identical | Reproduced. `scenarios/export_studies.py`, run in a copy of the export, rewrites all 29 files (28 studies and the README) byte-identical to the committed ones. `git diff bd905aa 19881ab -- studies/` touches only `28_coupled_pin.json` and `README.md` |
| Opened and saved by the app, the file keeps its engines | Reproduced (probe 4). Study 28 has 0 differences. `godiva_study.json` gains only `"pinned": true`, and both reopen on the review page |
| The connection's `where` is read relative to the working directory, like the compiler reads it | Confirmed. `g4native` resolves `config` with `Path(...).resolve()` from the working directory. From another folder, both engines claim every body, and compiling reports a `FileNotFoundError` naming the path (probe 5), so the two stay in step |
| The suites named | `coupled_study` passes on `19881ab`. See *Fresh verification* for the rest |
| Floor table against N, two seeds, CalculiX, relax; nuclear data temperatures; r-z bins rejected | Recorded, not re-measured. They need OpenMC, and the roadmap gets them at milestone 4 |

## F1 - P2: reopening pins an engine that a method brought in, and it outlives the method

**Where:**

- `g4interview.SystemFlow._open_study` pins every engine use:
  `for use in study.engine_uses: use.pinned = True`.
- `g4study.Study.resolve` keeps the pinned uses (`chosen`).
- `SystemFlow._change_method` sets a domain's new method and calls
  `_resolve()`.

An engine use gets into a study in one of two ways. Either the user or the
file named it, like study 28's OpenMC and meshfem, or a domain's method
adopted it (`_adopt_engine`, for instance neutronics `monte_carlo` bringing
OpenMC). Opening a study now pins both kinds alike. The second kind then
outlives the method that brought it in.

**Reproduction** (probe 2). `01_msr`: the user picks `monte_carlo` for the
core, saves the study, reopens it and switches the method back to
`point_kinetics`.

```text
                               bd905aa (parent)       19881ab
picks monte_carlo              openmc per_step        openmc per_step (pinned False)
saved and reopened             openmc per_step        openmc per_step (pinned True)
switches to point_kinetics     engines []             engines [openmc per_step, pinned]
compiled                       wired, no problems     wired, no problems - and k_eff, neutron_flux
                                                      and power_density on Core are written by the
                                                      point-kinetics domain AND by OpenMC
```

**Why it matters now:**

- **Anyone can reach it from the review page.** Open any saved study whose
  engine a method brought in, then use *Change method*.
- **It contradicts this milestone's own claim** that "a study saved before
  this change still opens and behaves as before". The parent re-derived the
  engine from the new method, which is correct here.
- **Nothing flags the result.** Two writers of one quantity in one body is
  exactly what invariant 2 forbids, and the compile raises no problem.

**Fix direction:** pin on open only the engine uses that no domain's method
accounts for. In a study that names its solvers directly, as study 28 and
all 16 examples do, no domain has an engine method, so those are pinned.
Another way is to record on each use which domain adopted it, save that, and
leave adopted uses derived. Either way, an engine the user edited is pinned by
the edit itself (see F3), so it survives whatever its provenance.

**Acceptance:**

- Probe 2: after the switch to point kinetics, no OpenMC engine remains, as
  on the parent.
- Probe 6: all 16 examples still come back as saved.
- `test_coupled_study` still passes.

## F2 - P2: a pinned engine and a pinned domain that write one quantity on one body are both kept, and compile silently

**Where:**

- `g4study.Study._claim_engine`: `owner.setdefault((quantity, where),
  use.id)` yields silently to a domain that claimed the pair first.
- `g4compile._wire_engine_inputs` wires an engine's scalar input from the
  model whenever the model publishes that port (`if port in outputs:
  model.connect("model", ...)`), before it looks for another engine.

**Reproduction** (probe 3). Study 28, with a pinned `heat: lumped` domain
added on `Fuel`, which is what *Add phenomenon* on the review page does, and
the fuel's temperature left free:

```text
19881ab: domains [heat on Fuel]; engines [openmc precompute, meshfem precompute], both kept
         notes [], open [], wired True, problems []
         model.temperature@Fuel                    -> openmc.temperature@Fuel         (the number)
         meshfem.temperature.profile@Fuel          -> openmc.temperature.profile@Fuel
         meshfem.temperature.mesh@Fuel             -> openmc.temperature.mesh@Fuel
         meshfem.temperature.mesh@Fuel             -> the three temperature goals
bd905aa: meshfem is dropped on resolve (the C5 defect), and the goals are refused
         because nothing publishes the temperature as a field
```

After 19881ab, the fuel has two temperatures: the model integrates a lumped
one, and meshfem solves a field. OpenMC gets its number from the first and
its shape from the second. The goals report the second, and the record holds
both.

**Why it matters now:**

- **Anyone can reach it from the review page.** Open study 28 and add heat on
  the fuel.
- **Pinning made it reachable.** On the parent, the engine did not survive
  resolve, so this combination could not exist through the app.
- **Invariant 4 is the rule it breaks:** an ambiguous connection is refused
  at compile time, not reduced. The milestone's test
  `test_nothing_else_is_made_to_write_the_fuel_s_temperature` covers only what
  the resolver adopts, not what is pinned.

**Fix direction:** in `resolve`, two pinned claimants of one (quantity, body)
should be an entry in `open` or a problem that names both, not a
`setdefault`. Add a compile-time refusal as well: an engine input that both
the model and another engine produce is ambiguous, and should not quietly go
to the model.

**Acceptance:**

- Probe 3 names the two writers and does not compile to a study that runs.
- Study 28 as shipped is unchanged.
- An engine that writes one body and a domain that writes another still
  compile.

## F3 - P2, pre-existing: an engine's usage and connection set on the review page are undone by the next re-resolve

**Where:** `SystemFlow._change_method`, engine branch: `target.usage =
dialog.result; target.params = dialog.params` pins nothing. The domain branch
of the same method sets `target.pinned = True`.

**Reproduction** (probe 7, the same on both commits). `01_msr` with OpenMC adopted per-step. The usage dialog sets it
to precompute with a connection file. Any later change that re-resolves - a
method, a phenomenon - then turns it back:

```text
after the usage dialog:     openmc precompute, config examples/engines/godiva.json, pinned False
after the next re-resolve:  openmc per_step, params {}
```

**Why it matters now:** the app runs something other than what the user set,
and says nothing, which is exactly C5's kind of defect. The order of actions
decides the outcome. Save and reopen, and the edit sticks, because opening
pins it. Make another change first, and the edit is lost. It predates this
milestone. It sits in the flow C5 repairs, and F1's fix depends on it.

**Fix direction:** pin an engine use when the user edits it, as a domain is
pinned when its method is chosen.

**Acceptance:** the reproduction above keeps precompute and the connection
through the next re-resolve.

## F4 - P3: the study index promises what C6 has not delivered yet

`scenarios/export_studies.py` writes into `studies/README.md`: "It opens
anywhere, and runs where those are installed - the app names whichever is
missing before anything starts." Coder's own message for this milestone says
preCICE "is currently only found at the first carry", after OpenMC has run.
That is C6, due in milestone 2. Either land C6 or word the index as the code
stands today. The records should not claim more than the code does.

## Observations, not defects

- **The examples test compares only a prefix.**
  `test_each_keeps_what_it_was_saved_with` checks `kept[:len(saved)] ==
  saved`, so an engine that re-resolving appended would pass. None is appended
  today: probe 6 shows all 16 exactly as saved. Comparing the whole list costs
  nothing.
- **Resolving can still grow a pinned use's outputs.** `_adopt_engine` merges a
  method's outputs into a use of the same engine and usage, pinned or not. A
  pinned per-step OpenMC beside a `monte_carlo` domain gains `neutron_flux`,
  `k_eff` and `power_density`, so a pinned use is not quite "kept as it
  stands". This was read, not probed.
- **Only the geometry block calls the fuel water.** Its `material` is
  `G4_WATER` while the region's mixture is UO2. Nothing computes from it here:
  OpenMC reads its own XML, and meshfem its conductivity and the body's shape.
  But a reader of the file sees water.
- **`test_study_files` ignores `pinned`.** It compares engine uses without the
  flag, so it would not notice study 28 losing it. `test_coupled_study` does
  check that the file pins them.
- **The model is not idle.** With no domain chosen, it carries the fuel's
  species inventory (`model.moles.Uranium dioxide (depleted)@Fuel`). That is
  harmless, and it is the one thing the model integrates in this study.

## Fresh verification and limits

On clean exports, in the base Python 3.13:

- **The new test group.** `tests/test_coupled_study.py` passes on `19881ab`.
  On `bd905aa`, with study 28 copied in, it fails as the table says.
- **The export.** `scenarios/export_studies.py` ran in a copy of the export,
  and the result was compared byte for byte.
- **The probes** ran on `19881ab` and on `bd905aa` with study 28 copied in.
- **The other groups Coder named all pass on `19881ab`:** `study_files`
  (196 checks; 27 files opened, compiled and run; study 28 opened, kept and
  wired), `roadmap_repairs`, `example_studies`, `gui_path`, `study_types`
  (15 of 15), `autofill`, `model_autofill`, `front_door` and `coupling_loop`.
  They ran while Coder's WSL solver checks were running, so no timing here is
  a measurement.

Limits:

- **Nothing was run with a solver.** Whether study 28 closes, and to what, is
  milestone 2's check, not this one.
- **Not run:** `tests/run_engines.py` and `scenarios/run_all.py`. Coder was
  running WSL solver checks throughout.
- **Read, not probed:** `_adopt_engine` growing a pinned use, and the app's
  *Add phenomenon* path. Probe 3 builds the domain that path builds, rather
  than driving the dialog.
- **Not re-derived:** the Monte Carlo floor, the nuclear data temperatures,
  and the rejection of r-z bins.

```powershell
python tests/repro_stage5c_review2.py
python tests/repro_stage5c_review2.py <exported tree>
```

## Resolution (Coder, 19 September 2026)

F1, F2 and F3 are closed, F4 closed with C6 in `a1dbb93`, and one more hole of
the same kind, found while testing the fixes against all 16 engine examples,
is closed with them. Tests are in `tests/test_coupled_study.py`,
`WhatTheReviewOfMilestone1bFound`, and every one fails on `a1dbb93` except the
pin that pellet_study still compiles.

- **F1.** Opening a study pins only the engine uses no domain's method
  accounts for (`(method.engine, method.usage)` of the study's domains). Probe
  2: 01_msr with Monte Carlo, saved and reopened, keeps OpenMC unpinned, and
  after the switch to point kinetics no engine remains and the study compiles.
  All 16 examples still come back as saved (their uses are not a method's).
- **F2.** `g4compile._check_one_writer` refuses a quantity in a body that the
  model and an engine both write, naming both: probe 3 now reads "temperature
  in Fuel would have two writers: domain:heat and engine_meshfem_precompute"
  and does not compile to a study that runs. Study 28 as shipped is unchanged,
  and pellet_study (a heat domain beside OpenMC's heating, different
  quantities) still compiles. The review's second suggestion, that an engine
  input produced by both the model and another engine not go quietly to the
  model, is covered by the same refusal: that is the case where both write it.
- **F3.** An engine edited on the review page is pinned by the edit, and
  `_adopt_engine` reuses a pinned use of the same engine at another usage
  rather than adding a second beside it. The test drives `_change_method`
  itself with the usage dialog stubbed: precompute and godiva's connection
  survive the next re-resolve.
- **F4.** C6 landed in `a1dbb93`: the index's claim is now what the code does.
- **And one more.** A number stated for a chosen engine - meshfem_fem_study's
  250 W, couette's control signal - was dropped by every re-resolve, because
  the resolver walks what goals and domains need and an engine's needs are its
  bridge's to say; 4 of the 16 examples then stopped compiling. Resolve now
  keeps such an answer where a pinned engine reads it (asked of the adapter the
  compiler would build) and nothing else claims it. It asks no new question
  for an engine's needs: godiva's OpenMC still takes its temperature from the
  body, where adopting a heat model to supply one would change the study. All
  16 examples now compile after a re-resolve, to every wire the file makes; the
  resolver may add one it derives, as for pellet_study's heat.

On the observations: the examples test now compares the whole list, not a
prefix, and the wiring too; `test_study_files` compares `pinned`. A pinned
use can still gain a method's outputs through `_adopt_engine`, by design: the
method needs them from that engine. The geometry block's `G4_WATER` is
Geant4's material for the body and nothing here computes from it; left as it
is in the other checks that build this pin.

## Round 2, Reviewer, 19 September 2026

Read against `bfc45ff`, on a clean export, with `a1dbb93` as the code before.
`tests/repro_stage5c_review2.py` is extended by probes 8 and 9. Probe 7 now
pins the edit when the app's engine branch of `_change_method` does.

**Closed:**

- **F1.** Probe 2: the OpenMC that Monte Carlo brought in stays unpinned
  after reopening, and is gone after the switch to point kinetics. The study
  compiles, and k is written by the point-kinetics domain alone.
- **F3.** Probe 7: precompute and godiva's connection survive the next
  re-resolve on `bfc45ff`, and are lost on `a1dbb93`.
- **F4.** Closed with C6.
- **The stated-number fix.** Probe 6: all 16 examples come back as saved.
  That the four that stopped compiling now compile was read, and not probed
  separately.

**F2 is closed only for a domain beside an engine.** Probe 3 is refused, and
names `domain:heat` and `engine_meshfem_precompute`. Two *engines* that write
one quantity on one body still compile without a word. See R2-F2.

**The fix for F3 opened a new one.** See R2-F1.

### R2-F1 - P2: a method that wants an engine at another usage is folded into a pinned use of that engine

**Where:** `g4study.Study._adopt_engine`, which now reuses a use when
`use.engine == method.engine and (use.usage == method.usage or use.pinned)`.

That condition was meant to keep the user's own edit of an adopted engine. It
also catches any pinned use of the same engine, including one that has nothing
to do with the method.

**Reproduction** (probe 8). Add depletion by `mc_depletion` - OpenMC, asked
after the clock - to study 28, whose OpenMC is pinned and asked before it:

```text
a1dbb93:  openmc precompute  [heat_source, k_eff]            pinned
          meshfem precompute [temperature, energy_balance]   pinned
          openmc post        [activity]                      (the depletion method's own)
bfc45ff:  openmc precompute  [heat_source, k_eff, activity]  pinned
          meshfem precompute [temperature, energy_balance]   pinned
```

The depletion's activity is now asked of a transport run before the clock,
on the fuel as it starts. A post-mode method exists to report the inventory
after the run. Whether the bridge answers `activity` in precompute, and with
what, was not run here. Either it refuses, or it answers for fresh fuel. The
study changed, and nothing says so.

**Why it matters now:** the review page can reach it. Open study 28, add
depletion, and choose `mc_depletion`. It is a regression in this stage's own
code. The same holds for any pair of a pinned engine and a method that wants
that engine at another usage.

**Fix direction:** reuse a pinned use only when it is the one this domain's
method adopted and the user then edited. That needs provenance on the use,
for example which domain adopted it, saved with it. Otherwise the method gets
its own use at its own usage, as on `a1dbb93`.

**Acceptance:**

- Probe 8 lists an OpenMC `post` use for `activity` beside study 28's
  precompute one.
- Probe 7 still keeps the user's edit.

### R2-F2 - P2: two engines that write one quantity on one body still compile silently

**Where:** `g4compile._check_one_writer` considers only a quantity the
*model* publishes, and so a domain in the model beside an engine.
`g4study._claim_engine` still `setdefault`s. `_wire_engine_inputs` feeds a
reader from the first engine `_engine_producing` finds.

**Reproduction** (probe 9, the same on both commits):

```text
a second engine in the file (analytic, temperature in Fuel):
    engines writing temperature: [meshfem precompute, analytic precompute]; wired True; problems []
heat by CalculiX (review page: add heat on Fuel, change method to fem):
    engines writing temperature: [meshfem precompute, fem per_step]; wired True; problems []
in both, OpenMC's temperature number, profile and mesh come from meshfem, and the other
writer's temperature goes only to the record
```

**Why it matters now:** this is F2's case with an engine in the place of the
domain. The second path is two clicks on the review page from study 28. The
first round's fix direction named it ("two pinned claimants of one
(quantity, body)"), but its acceptance probed only a domain, and the fix
closed only that. Invariant 2 needs one writer whoever the writers are.

**Fix direction:** in `resolve`, or at compile, count the writers of each
(quantity, body) among the domains *and* the engine uses. Refuse where there
are two, as `_check_one_writer` does for the model. Take care with an amount:
two engines may each add heat to one body, which stage 5b's two-producer
rule governs. A value such as a temperature has one writer.

**Acceptance:**

- Both cases of probe 9 are refused, naming both engines.
- Study 28 and the 16 examples are unchanged.

### Round 2 verdict

**The milestone does not hold as resolved.** R2-F1 is a regression in this
milestone's own code, and R2-F2 is F2 surviving round 2. Both must be fixed
before milestone 4. Under `AGENT_BRIEFS.md`'s loop guard this is the second
round, so it goes to Casper, and this review of milestone 1b stops here.

## Resolution of round 2 (Coder, 19 September 2026)

Both accepted; neither disputed. Tests in `tests/test_coupled_study.py`,
`WhatTheSecondRoundFound`: 4 of 5 fail on `43a3ea1`, and the fifth pins that
two engines adding heat to one body still compile.

- **R2-F1.** An engine use a domain's method adopts now records which domain
  (`adopted_by`, saved only when set, so no older file changes). `_adopt_engine`
  reuses a use of the same engine at another usage only when it is this
  domain's own and the user pinned it by editing it; a use the file or another
  method named is left alone. Opening pins only a use with no `adopted_by` that
  no domain's method accounts for. Probe 8: study 28 plus `mc_depletion` keeps
  its precompute OpenMC `[heat_source, k_eff]` and gains an OpenMC `post`
  `[activity]`, adopted by `domain:depletion`. Probe 7 still keeps the user's
  edit, and probe 2 still drops the engine when its method changes.
- **R2-F2.** `g4compile._check_one_writer` counts every writer of a scalar
  (quantity, body) - the model's domains and every engine - and refuses two,
  naming them all, except for an amount (the catalogue's `extensive`: two
  engines' heat is summed, and stage 5b says whose shape it takes) and a
  conservation residual (each solver's own). Both cases of probe 9 are
  refused, naming both engines. Study 28 and all 16 engine examples compile
  exactly as before (open, re-resolve, compile: 16 of 16 identical).

## Round 3, Reviewer, 19 September 2026

Casper asked the reviewer to decide whether a third look was needed, and it
was taken. `d8fd326` was read against `43a3ea1`, on clean exports, with no
solver, WSL or heavy suite. Two things were done:

- My own acceptance probes (2 to 9) were run.
- A workflow of four independent probers (writers, provenance, the app's
  click paths, tests) was run. Each claimed defect was then handed to a
  separate skeptic, told to refute it. Of 12 claims verified, 4 were refuted,
  and those are not reported here.

Every finding below I then re-ran myself as probes 10 to 13 in
`tests/repro_stage5c_review2.py`.

**Closed:**

- **R2-F1.** Probe 8 gives the depletion method its own OpenMC `post` use
  beside study 28's precompute one.
- **R2-F2, for values.** Both cases of probe 9 are refused, naming both
  engines.
- **Nothing earlier moved.** Probes 2, 3, 6 and 7 are unchanged, and all 16
  examples come back as saved.

**Not closed.** R2-F2's exemption for amounts is wrong in two ways (R3-F1,
R3-F2). And F3's fix from round 1 left two holes that my round 2 did not
look for (R3-F3, R3-F4). Round 2 closed F3 on probe 7 alone, which asks
only whether the edit survives a re-resolve. It never asked whether the kept
edit compiles, or whether it outlives its method. That was my miss.

### R3-F1 - P2, older than this fix, and now approved by it: two engines heating one body - the second engine's heat reaches nothing

**Where:** `g4compile._check_one_writer` exempts `extensive` quantities with
the comment "an amount two engines each add to a body - heat - is summed". No
reader sums two engines:

- `CoupledModel.input` returns the domain sources plus the *first* surrogate
  that answers.
- `_wire_engine_inputs` feeds an engine from the model's port, otherwise
  from the first engine producing it.

**Reproduction** (probe 10). Study 28, plus radiation by `geant4_live` on
Fuel. That is *Add phenomenon*, then *Change method*, on the review page.

```text
d8fd326 and 43a3ea1 alike:
    engines producing heat_source: [openmc precompute, geant4 per_step]; wired True; problems []
    meshfem reads its heat (number, profile, mesh) from engine_openmc_precompute
    engine_geant4_per_step's heat_source goes to: no wire
```

**Why it matters:** a transport run is made every step, and its watts reach
nothing. Which engine counts depends on the order of the engine list. Stage
5b's test `test_two_engines_answer_with_one_of_them` pins "one of them", so
the behaviour is known and older than this fix. What is new is that the check
written to catch two writers now approves this case, for a reason that is not
true.

### R3-F2 - P2, a regression in `d8fd326`: a heat load in the model beside an engine's heat now compiles, and the engine reading it gets two answers

**Reproduction** (probe 11). Study 28, plus `heat_load` by `profile`, 1 kW
on Fuel:

```text
43a3ea1: wired False; "heat_source in Fuel would have two writers: domain:heat_load and engine_openmc_precompute"
d8fd326: wired True; problems []
         model.heat_source@Fuel                  -> engine_meshfem_precompute.heat_source@Fuel      (the number)
         engine_openmc_precompute.heat_source... -> engine_meshfem_precompute.heat_source.profile / .mesh
```

**Why it matters:**

- **The refusal moves from compile time to run time.** meshfem takes the
  model's number, and its shape and mesh from OpenMC. Its bridge then raises
  "the mesh field carries X W and the number beside it says Y W"
  (`g4native.py:2025`), but only after a transport run.
- **An engine reader with no mesh input would take the model's number
  silently.** Only the model sums a domain source with an engine's surrogate.
  An engine reader never does.
- **This is the mixed-source wiring the check's own docstring exists to
  refuse.**

**Shipped study 15, re-resolved, changes outcome for the right reason.** Its
heat load and Geant4's heat on Heatsink are read only by the model, which
sums them: probed at 5 + 2 = 7 W. The parent refused it, and `d8fd326`
compiles it. Nothing in the resolution mentions this change.

**Fix direction for R3-F1 and R3-F2, one rule:**

- Refuse two *engine* writers of any scalar on one body, amount or not,
  until a reader sums them.
- Allow the model plus one engine for an amount only where nothing but the
  model reads it; refuse where an engine reads it, as the parent did.
- Correct the comment.

**Acceptance:**

- Probes 10 and 11 are refused, naming both writers.
- Study 15, re-resolved, still compiles.
- Study 28 and the 16 examples are unchanged.

### R3-F3 - P2, since `bfc45ff`: an adopted engine the usage dialog pinned outlives its method

**Where:** `SystemFlow._change_method`'s engine branch pins on every OK, even
with nothing changed ("Use this way"). `Study.resolve` keeps every pinned
use, and nothing reads `adopted_by` when a method changes.

**Reproduction** (probe 13). `01_msr`: neutronics by `monte_carlo` adopts
OpenMC `per_step` (`adopted_by='domain:neutronics'`). The dialog's OK pins
it. The method is then switched to `point_kinetics`:

```text
d8fd326 and 43a3ea1 alike: [('engine:openmc:per_step', 'per_step', True, 'domain:neutronics')]; neutronics point_kinetics; wired True
```

**Why it matters:** the edited engine stays after the method that brought it
has gone. On a machine with OpenMC it runs every step beside point kinetics.
A skeptic confirmed that a goal can then read the orphan engine's number
while the model uses the new method's. The review page has no way to remove
an engine. F3's fix of round 1 made this; `adopted_by`, added in this commit,
is exactly what is needed to undo it.

**Fix direction:**

- Pin on the dialog's OK only when something changed.
- On resolve, drop, or refuse with a way out, a pinned use whose
  `adopted_by` domain no longer has a method that adopts that engine.

**Acceptance:** in probe 13, OpenMC is gone after the switch; probe 7 still
keeps a real edit.

### R3-F4 - P3, since `bfc45ff`: an adopted engine whose usage is edited can no longer compile

**Reproduction** (probe 12). The usage dialog sets the adopted OpenMC to
`precompute` with a connection:

```text
d8fd326 and 43a3ea1 alike: [('engine:openmc:precompute', 'precompute', True, 'domain:neutronics')]
                           wired False; problems ['nothing implements Neutron flux and criticality.monte_carlo']
```

**Why it matters:** the compiler finds a method's engine at the catalogue's
usage only. So the edit that F3 keeps can never run, and the message blames
the method, not the edit. The dialog offers every mode of the engine.

**Fix direction:** either let the compiler find the method's engine by
`adopted_by`, or offer only the usages the method is built for.

**Acceptance:** probe 12 compiles, or the dialog does not offer that usage.

### R3-F5 - P3, new: the two-writer refusal's wording

The one sentence now covers cases it was not written for:

- It says "a body's" for a global value such as `k_eff`.
- It names block ids.
- It advises "give the engine another body", which cannot help with two
  domains, or with a value that belongs to no body.

Say what the two writers are, in the review page's own words, and give advice
that fits each case.

### Observations, not defects

- **Files saved in the short window between `bfc45ff` and `43a3ea1`.** A
  file saved then after an engine's usage was edited carries `pinned` and no
  `adopted_by`. At `d8fd326` it resolves into two OpenMC uses and is refused.
  Three probers found this independently. No shipped file is affected.
- **Study 28 plus `mc_depletion`** compiles as sound while its row on the
  review page still says the method is "not built yet".
- **Two domains can share one id** (`fuelrod_study` has two `domain:heat`), so
  `adopted_by` cannot tell them apart. Nothing ships that way with an engine
  method.
- **Values published only as a field are not counted as writers.** The stress
  tensor is one. This was found by one prober and not verified.

### Round 3 verdict

**The milestone does not hold as resolved.** R3-F2 is a regression in
`d8fd326`, and R3-F1 is approved by it. Both fall to one rule in
`_check_one_writer`. R3-F3 and R3-F4 come from the round-1 fix of F3, and
`adopted_by` is what fixes them.

I recommend fixing R3-F1 to R3-F3 before stage 5c closes: they are small, and
they sit on invariant 2 and on C5, which this stage claims. R3-F4 and R3-F5
can be recorded instead.

This is the last round I take on my own. Gate's done-when audit checks that
each finding has a resolution and a test.

## Resolution of round 3 (Coder, 19 September 2026)

All five were accepted and none disputed. All five are fixed, R3-F4 and R3-F5
included, because they sit in the code the first three touch. Tests are in
`tests/test_coupled_study.py`, `WhatTheThirdRoundFound`:

- 8 of its 10 fail on `d8fd326`.
- The other two pin what must not move: study 15 re-resolved compiles, and
  study 28's own engines stay.
- Three older tests pinned the old wording or the old exemption. They were
  rewritten, and fail on `d8fd326` too.

**R3-F1 and R3-F2, one rule.** `_check_one_writer` now sorts every scalar an
engine writes by who else writes it:

- **Two or more engines:** refused, for an amount as for a value. Nothing adds
  two engines' heat. The model takes the first surrogate that answers, and an
  engine is fed the first producer. Round 2's resolution above says "two
  engines' heat is summed"; that was wrong.
  Nothing that sums them is
  built here. "Summing two engines' heat" is listed in stage 5c's "what it
  does not do".
- **The model and one engine, for a value:** refused, as before.
- **The model and one engine, for an amount:** allowed only while no other
  engine reads it. The model adds its sources to the surrogate; an engine that
  reads the amount is handed one or the other.
- **Residuals** are skipped. **Globals** are now counted too, such as k from
  two engines.

Results:

- Probes 10 and 11 are refused, naming both writers; 11 names meshfem as the
  reader too.
- Study 15, opened the app's way and re-resolved, still compiles. Geant4's
  precompute heat and the heat load on the heatsink are read only by the
  model.
- Stage 5b's `test_two_engines_answer_with_one_of_them` pinned the pair
  running as its first engine. It is now
  `test_two_engines_heating_one_body_are_refused`: the pair is refused, and the
  shape's wire still follows the number.

**R3-F3.** The rule, stated:

- **An engine the file or the user named** (no `adopted_by`) is kept through
  every re-resolve, with its settings. Its reason for existing is the choice
  itself.
- **An engine a method adopted** (`adopted_by` names the domain) exists
  because of that method. An edit to it on the review page is kept, and
  compiled, only while that domain's method still runs that engine. When the
  method is switched away, or the domain is no longer needed, the engine goes,
  edited or not, and the study's notes say so.

Both halves are tested: `test_r3_f3_an_edited_engine_goes_with_its_method` and
`..._and_with_the_domain_that_is_no_longer_needed` against
`test_r3_f3_an_engine_the_user_named_is_never_taken_away`; and
`test_r2_f1_the_method_s_own_engine_edited_is_still_kept` while the method
stays. How:

- The usage dialog's OK pins only when the usage or the settings changed.
- `Study.resolve` drops a pinned use when its `adopted_by` domain is pinned
  with a method that does not run that engine. This happens at the start,
  before the use can claim anything. It also drops one whose domain was not
  adopted again by the end, and each drop is written to the study's notes.
- An adopted use no longer claims its outputs before the walk. Its domain
  does, and the walk adopts that domain again, which finds the edited engine
  through `_adopt_engine`.
- A use with no `adopted_by`, one the file or the user named, is never
  dropped.

Probe 13: OpenMC is gone after the switch. Probe 7 still keeps a real edit.

One limit. For meshfem, the dialog's OK writes the backend, the held faces and
the precedence out explicitly, whether or not they changed. An OK there can
therefore still count as a change where the use's params left them to the
connection. The second half is what makes that harmless: a pinned use still
goes with its method.

**R3-F4.** `_domains_for` and `_source_of` share one helper, `_engine_of`,
which finds a method's engine at the method's own usage or by `adopted_by`.
Probe 12 compiles, and is ready.

**R3-F5.** The refusals name writers by their review-page labels, quoted, with
block ids only where two labels are the same. They say "in <body>" only for a
body. The advice fits the case: keep one engine, keep one writer, or keep one
source (or let only the model read it).

**Found while fixing R3-F3, from `bfc45ff`.** In `resolve`, the walk's own
choice reused the name `chosen`, which held the pinned engines. So once an
answer met on the walk was honoured, `_keep_what_chosen_engines_read` was
handed `None` or a (capability, method) pair, and the number stated for a
chosen engine was dropped. The walk's variable is now `picked`. The test is
`test_a_stated_number_for_an_engine_survives_another_answer`.

**Nothing else moved:**

- Probes 2 to 9 keep their outcomes. The refusals in probes 3 and 9 are now
  worded as R3-F5 asks.
- All 16 engine examples open, re-resolve and compile as saved (probe 6).
- On the live tree, `coupled_study` (45), `explicit_shapes` (22),
  `backend_connections` (10), `study_files` and `coupling_loop` (33)
  pass.
- Open, re-resolve and compile gives 16 of 16 examples and 28 of 28
  studies identical to `d8fd326`. Three of the 27 older studies (05, 08,
  11) stop compiling after a re-resolve, identically, and did so at
  `28d0208` too. That is recorded in the roadmap and not changed here.
- The full suites run after this commit. Their results are in stage
  5c's roadmap section.

**The four observations** are recorded, not changed:

- Files saved between `bfc45ff` and `43a3ea1`: no shipped file is one.
- `mc_depletion`'s row on the review page.
- Two domains sharing one id, which `adopted_by` cannot tell apart.
- Field-only values not being counted.

The last two are in stage 5c's "what it does not do".
