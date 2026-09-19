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
