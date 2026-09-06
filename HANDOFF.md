# Handoff

Orientation for picking this up cold. `README.md` documents the app for whoever
uses it; this is for whoever works on it.

**Verify changes with `python tests/run_all.py`** — 19 regression groups,
including analytical unit tests, coupling contracts and GUI/save-load checks.
See [Scientific validation](SCIENTIFIC_VALIDATION.md) for accuracy controls,
real Geant4 verification and limits that these checks do not establish.
For native Cantera/OpenMC/CalculiX/OpenFOAM work, read
[Engine integrations](ENGINE_INTEGRATIONS.md). Cantera and CalculiX have real-solver
verification for the new bridges on this machine; do not report synthetic
parser/normalization tests as real OpenMC or CFD validation.

**And `python scenarios/run_all.py`** — 21 scenarios and 147 checks,
end to end. Slower, broader, and the place a defect in
new physics shows up first: nearly every fix listed under *Traps* below was
found by a scenario refusing to produce a sensible number.

---

## What it is

A desktop app (Tkinter, no third-party packages) for describing a physical
system and evolving it. Three workspaces:

- **Geant4 project** — configure a Geant4 simulation, generate C++, build, run.
- **NAA simulation** — activation physics and synthetic HPGe spectra.
- **System model** — the large one. Fill a geometry with molecules and evolve
  transport, chemistry, heat, diffusion, damage and neutronics on one clock.

~39 000 lines across 38 modules, plus 3 600 lines of worked scenarios and
1 650 of checks. The System workspace is a guided sequence, not a set of pages;
the other two are page-and-rail.

Two folders are the app's own worked examples rather than its machinery.
`scenarios/` holds twenty complete systems driven from Python, each with its
own opinion of whether its answer is believable; `studies/` holds the same
twenty as files the app opens directly, written by
`scenarios/export_studies.py`. Between them they are the best documentation of
what the thing can do, and the place a defect in new physics surfaces first.

---

## The layers, outside in

| | |
|---|---|
| `g4interview.py` | The System flow: one question per screen, the results view. `MethodDialog` picks a method **and sets its constants** through `ParamEditor` |
| `g4llmui.py` | "Describe it in words": the paragraph, the proposal, and the button that applies it. Nothing is changed until that button |
| `g4autofill.py` | Prose → a `Draft`, through focused goal, condition, method, parameter, and audit stages, **every field checked against the catalog and source text**. Answers the interview and only the interview: it reads `SystemSpec` for body names and **never writes to it**. `Draft.repairs` is what was corrected or dropped, and it is shown, not swallowed. `apply()` is the only thing here that mutates anything, and it mutates only the `Study` |
| `g4llm.py` | The pipe to a local model (Ollama / OpenAI-shaped). Stdlib only. Knows no physics; its contract stops at "well-formed JSON came back" |
| `g4spatialpage.py` | Molecules and Geometry panels, and their dialogs, including `ReactionDialog` — the reaction set, transients, G values and diffusivities |
| `g4catalog.py` | **What can be asked**, as data: quantities, capabilities, methods, engines, loads, criteria, study types |
| `g4study.py` | A study, and the resolver that turns goals into a model |
| `g4compile.py` | A study → a runnable `g4system` graph, couplings wired |
| `g4studytypes.py` | The 14 kinds of question, each as a tree of runs |
| `g4domain.py` | Domains sharing one state vector; `CoupledModel` |
| `g4engine.py` | External codes: adapters, usage modes, surrogates, JSON protocol |
| `g4props.py` | Where constants come from, and how well each is known |
| `g4molecule.py` | Molecules, isotopes, mixtures, ready-made materials |
| `g4motion.py` | Bodies that move, as formulas in time or in model state |
| `g4regions.py` | Volumes as regions; `SystemSpec`; `config_at(t)` |
| `g4system.py` | The solver: blocks, ports, rk45/ros2. Predates all the above |

Physics lives in six modules beside `g4domain`, which keeps the shared
machinery and the nuclear domains. They join the registry through
`g4domain.adopt`, which works whichever module is imported first:

| | |
|---|---|
| `g4mech.py` | thermal stress, creep, fatigue, crack growth |
| `g4matter.py` | corrosion, combustion, melting, transformation, grain growth, gas release, ablation |
| `g4flow.py` | flow networks, boiling margin, dispersion, wakes |
| `g4elec.py` | joule heating, battery ageing, reliability |
| `g4life.py` | dose response, excitable tissue, population growth |
| `g4nuc.py` | decay heat, dose at a distance, sources with a shape in time |

Flow of a study: **catalog → resolver → study file → compiler → graph → run**.

---

## Invariants — break these and things go quietly wrong

1. **Domains share one state vector.** Chemistry, heat, damage and kinetics are
   integrated together, not wired as signals. Radical recombination in
   nanoseconds beside composition over hours is what stiffness means; an
   explicit hand-off between them would sit in the worst possible place.
   `tests/test_equiv.py` proves the decomposition still reproduces the old
   monolith bit for bit — if that fails, a domain's physics changed.

2. **Owning and contributing are different.** `SpeciesInventory` owns `moles`;
   chemistry, radiolysis and diffusion *contribute*. Turning reactions off in a
   body must not make the body stop existing.

3. **Sources are published in a pass before derivatives.** Fission power must
   reach the heat balance in the *same* substep. A one-step lag would be
   invisible and would cap the resolution of every internal coupling.

4. **Engines never join the state vector.** A Monte Carlo run has no derivative.
   Two mechanisms bridge the gap: a **surrogate** (linear response, re-fitted
   each call) and **coefficients** (the engine reports `alpha_fuel`, `beta`,
   `Lambda`; `PointKinetics` integrates them at solver resolution). Both are in
   `g4engine.py` / `g4domain.py`.

5. **`Method.ready()` is asked, never declared.** A backend registers itself;
   there is no `implemented` flag to get wrong. It was a flag once, and it
   drifted on 14 methods — review page said ready, contract said nothing
   missing, compiler refused. Do not reintroduce a hand-maintained truth.

   The same rule has since claimed two more hand-written mirrors.
   `register_backend` now takes what the backend *produces* and merges it into
   the capability's `provides`, because those were two copies of one fact and
   they drifted the moment mechanics arrived — `creep` declared `strain_rate`
   while its backend produced `creep_life_fraction`, so a goal asking how much
   creep life was left resolved to nothing at all. And `Domain.publishes()` is
   asked rather than read off `PUBLISHES`, because several of those ports are
   conditional: a complication probability needs a stated tolerance, a gas
   pressure needs a free volume to rise in, and a port declared but never
   written comes back as NaN.

6. **A published port that reads an input must say so.** `CoupledModel` is
   `FEEDTHROUGH = "none"`, which is what breaks the algebraic loop between an
   engine and the model it drives - so the graph computes its outputs against a
   dictionary of *defaults* before any input is known. Anything a domain
   derives from a source it was handed must be listed in `Domain.FEEDTHROUGH`,
   or it is reported as zero while the derivatives use the real number: the
   same quantity in two places, disagreeing. Reading a quantity the model owns
   is not feedthrough; `input()` takes those off the state.

7. **Anything claimed is published.** `CoupledModel.outputs` walks `_layout`
   rather than naming groups. It used to name four, and any group added later
   had a port declared for it and nothing writing one - which comes back as
   NaN, not as zero.

8. **`Domain.LATE` is the only place ordering is allowed to matter.** Every
   domain adds into `dy`, so the order is irrelevant by construction. The one
   exception is a domain that reads `dy` - latent heat correcting dT/dt - and
   `configure` sorts those to the end.

9. **A constant nobody can set is a constant nobody has.** Physics being
   reachable from Python is not the same as it being reachable from the app.
   `Method.params` is the only channel the interview has: it is what
   `MethodDialog` renders and what a study keeps, so a knob that is not
   declared there cannot be set at all. `g4catalog.METHOD_PARAMS` is where
   they live, and `tests/test_gui_path.py` drives the real widgets to check
   every buildable method offers its own and round-trips them.

   The dialog *merges* rather than replaces. It used to rebuild the dict from
   the declared list alone, so a study written in Python lost every constant
   the catalog did not know about simply by being opened.

   What belongs to the *model* rather than to a method — the reaction set, the
   transient species, the G values, the diffusivities — is not a method
   parameter and has its own editor, `ReactionDialog`, on the Molecules step.

10. **A study carries the system it is about.** `Study.model` holds a
   `SystemSpec` dict, `save(path, spec)` writes it and `spec()` hands it back.
   A study names bodies and a model holds them, so the two were only ever
   openable as a pair in the right order. Files written before this still
   open — they have no model to give, and whatever geometry is loaded is used.

   The join between the two formats is where a round trip can quietly lose
   something. `tests/test_study_files.py` compares the object that went in
   against the object that came out, field by field, for all twenty.

11. **Everything visual comes from `theme.py`.** Warm paper ground, five accent
   hues each meaning one thing. The preview and plots read `CANVAS`/`CANVAS_GRID`
   from it — no literal colours outside the palette and the two series lists.

12. **A language model proposes; the catalog decides.** Nothing `g4autofill.py`
   reads back from a model reaches a `Study` without being checked against
   `g4catalog` — a quantity, a criterion, a load id, a body name, a method
   choice. What cannot be rescued is dropped and *listed* on `Draft.repairs`,
   which the dialog shows before anything is applied. Two ways to break this:
   passing a model's string through as an id because it "looked right", and
   swallowing a repair to keep the summary tidy. The second is worse — a
   correction the user cannot see is a wrong answer they will believe.

13. **A macro step is physics, not plot resolution.** `dt` in
   `Study.schedule` is the interval an engine's inputs are held over and the
   only times anything is recorded — so it must be set against the fastest
   thing in the model, never as a fraction of the run. A ratio rule has no
   scale in it: `t_end/200` is a tenth of a second over twenty seconds and
   seventy-three days over forty years, and the second one reports a flat line
   with no warning, because a transient that is never sampled has not failed —
   it is absent. Measured on the excursion case, peak power comes back as
   *exactly* rated once `dt` passes the precursor timescale. Capabilities with
   an inherent short timescale declare it in `g4catalog` (`Capability.
   timescale`, seconds, `None` = not known and never = slow), and
   `Planner._check_clock` reports the mismatch rather than papering over it —
   forty years at a tenth of a second is 1.3e10 steps, so there is no step
   size that rescues it and pretending otherwise would be the lie.

14. **The system model is the user's; autofill only answers the interview.**
   `g4autofill` reads `SystemSpec` for body names and resolves against it. It
   must never write a volume, a mixture or a molecule — the geometry is
   described by the person who knows it, and a model that invents a plausible
   cylinder produces a study about something that does not exist. `Draft` has
   no field that could carry one, which is the point: the invariant is
   enforced by there being nowhere to put it, not by remembering not to.
   `tests/test_autofill.py` scripts a model that tries anyway and compares the
   spec before and after.

---

## Where it stands

```
catalog        46 capabilities, 71 methods, 108 quantities, 6 engines,
               9 external loads, 16 criteria
buildable      57 of 71 methods          <- the honest number
study types    14 of 14 execute
domains        55 registered (43 native, 12 wrapping existing blocks)
materials      68 molecules, 44 ready-made materials, isotope-aware
tests          13 checks in tests/, 21 systems and 143 checks in scenarios/
studies        26 openable study files, each carrying its own model
               (20 forward runs, and six asking the other kinds of question)
settings       311 method parameters, all reachable from the interview
```

Buildable means a domain or a stated source exists. The fourteen that are not
are described in the catalog and marked not built — deliberately, so the
breadth is visible without the app pretending. Eleven of the fourteen are
satisfied by pointing at an external program (`fem`, `cfd`, `openmc`, `geant4`,
`cantera`, `thermo`), which is a configuration question rather than missing
physics. What is genuinely absent is `neutronics.few_group`,
`radiative_exchange.view_factors`, `cost.itemised` and `waste.inventory_based`.

The catalog grew a twelfth field, `biology`, because carrying a computed dose
through to what it does to something alive had no vocabulary at all.

---

## What is not done

1. **Spatial neutronics.** `PointKinetics` assumes the flux shape holds. Wrong
   wherever the shape is the story — a rod worth dollars, a loosely coupled
   core. The shape is what an engine is for. `few_group` is still unbuilt and
   is the largest genuine gap left.
2. **Everything is lumped.** Mechanics, corrosion, ablation and combustion all
   exist now, and every one of them has one value per body. A stress *field*, a
   char front, a melt pool, a hot spot on a die: none of those can exist in a
   body with one temperature. `heat.stack_1d` and `species_transport.profile_1d`
   resolve one direction through a body and are the cheap way out; a field
   needs a mesh, and a mesh needs an engine.
3. **Fatigue has no cycle counting.** `fatigue.miner` takes a stated amplitude
   and rate. Reducing a real load spectrum to those two numbers is where the
   engineering judgement lives, and it happens outside the app.
4. **Resonance self-shielding.** Cross sections are thermal (2200 m/s) with a
   1/sqrt(T) correction, per isotope, resonance absorbers excluded. For U-238
   and Gd that is where most of the absorption actually lives.
5. **No uncertainty on material properties.** A provenance tier is not an error
   bar.
6. **Property temperature curves** exist for about ten substances. `properties/`
   takes JSON files that outrank the built-in table.
7. **Geant4 adapter is untested against a real install** — no Geant4 here. The
   subprocess and table adapters are exercised; `Geant4Adapter` is not.
8. **"Describe it in words" is verified against one model, on one machine.**
   `qwen2.5:7b-instruct` under Ollama, three cases (vessel embrittlement,
   radiolysis in a gamma cell, loss-of-flow heating), 7–10 s each, all
   resolving and compiling. It picks `dbtt_shift` out of 101 quantities from
   the word "embrittle" and `melt_fraction` from "near melting". Nothing else
   has been tried — not a 3B, not a 70B, not LM Studio or llama.cpp, whose wire
   shapes are covered only by the stub in `tests/test_autofill.py`.

   Three defects came out of that first real run, and all three were mine, not
   the model's. They are worth knowing because the same shapes will recur:

   - **Few-shot examples leak.** The prompts' examples were nuclear, so the
     model returned the example's own goal and load nearly verbatim and the
     first run looked perfect for the wrong reason. Every example is now about
     a lamp filament and says so. **Never write an example in the domain you
     are testing on** — you cannot tell copying from understanding.
   - **The gloss comes back attached.** Shown `Wall (tube) - Iron 70%`, it
     answered `"Wall (tube)"`. The names are quoted and repeated as a bare
     list now, and `_snap` strips a trailing gloss.
   - **It cannot divide.** Asked for an interval giving 50–500 points over
     forty years it gave 10, then 14 600. That arithmetic is now done here and
     the model's answer kept only if it lands in the band.

   What did *not* respond to prompting is arithmetic on exponents: it writes
   1e11 for 1e14 while quoting the right words. Hence `stated_in_request` — the
   `note` must quote the request, and where the quote is real *and* carries the
   load's own unit, the quote wins and the correction is reported. Deliberately
   narrow: "155 bar" against a load in Pa is a conversion the model may well
   have right, so a unit mismatch means the check does nothing.

   The prompts are the only parts of this feature tuned rather than derived.
   Change them against a real model, not by reading them. The manual complex
   exercise now uses a 16-region BWR-style system for scram, station blackout,
   and lifetime requests; run `tests/manual_complex_autofill.py` with Qwen.
9. **`schedule["output_every"]` is stored, shown and ignored.** The interview
   has a *Record every (s)* box, `Study.schedule` carries the value, and
   `g4compile` passes only `dt` to the solver — where `dt` is *both* the macro
   step and the recording interval (`g4system.System.run`). So the box does
   nothing, and the two cannot presently be set apart: asking for a finer plot
   also shortens every engine hold. Either wire it through or take the box off
   the page; leaving a control that does nothing is the worse of the three.
10. **Autofill does not fill in `vary`, or the "what I already have" step.**
   `vary` targets only exist after the resolve, so the draft notes it and the
   review step still asks. `Have` entries point at a file on disk, which is not
   something to guess at.

---

## Speed, and what it cost

A run used to spend **93 per cent of its time building the numerical
Jacobian**, and about half of what was left deriving material properties it had
already derived. Two changes, together worth nine to thirteen times on the
molten-salt reactor:

- **`g4props` caches.** A property lookup is pure, and the solver asks for
  hundreds of thousands of them. Nothing quantises temperature: rounding it to
  a bin would be faster and would flatten the Jacobian, whose whole method is
  to move one state by 1e-7 of itself. What is cached is every answer that
  provably did not read a temperature curve, decided by watching a counter in
  `_interpolate` rather than by predicting which branch will be taken - the
  same "asked, never declared" rule as everywhere else. Exactly
  value-preserving: 59 048 samples against a cache-free path, no differences.
- **`ros2` reuses its Jacobian** for up to `jacobian_age` accepted steps, and
  drops it on any rejected step or failed factorisation. W is refactorised
  whenever *h* moves, because W is `I - h*gamma*J`; only J ages.

The second one is the only change in the app that trades accuracy for speed,
so it is worth knowing what the trade is. Against the twenty study files, 40
of 41 series in the worst case agree to within 0.007 per cent of their own
peak and the 41st to 0.25 per cent - inside the solver's own `rtol`. It
converges: tightening `rtol` from 1e-5 to 1e-6 shrinks the gap between an aged
Jacobian and a fresh one by two hundred times. And `jacobian_age = 0` restores
the old behaviour **bit for bit**, which is the check to run if an answer ever
looks like it turns on this.

Timings move a lot with how hot the machine is - the same benchmark read 18.8 s
cold and 35.4 s after six minutes of load - so compare configurations
back to back, never across sessions.

---

## Traps that have bitten more than once

- **A goal that names several bodies still has to answer with one number,
  and which one cannot be the order they were typed in.** `goal_value` returned
  `values[0]`. A wind farm whose second machine took the fatigue reported its
  first: 0.0135 against 0.108, eighty-seven per cent low, in seven of the
  fourteen study types. It read as correct whenever the first body happened to
  be the worst one, which is most of the time. It now reduces toward the goal's
  own limit - largest for a `max` criterion, smallest for a `min` one - and
  `goal_body` says which body it was. `crossing` had the same shape and now
  takes the earliest crossing rather than the first body listed that crosses.
- **A penalty added to a sentinel is not a penalty.** Ranking infeasible
  designs as `1e300 + missed` orders none of them: the violation lands below
  the last bit of that exponent, `1e300 + 2870 == 1e300`, and an optimiser
  given that walks nowhere. Rank with a tuple - `(0, value)` against
  `(1, missed)` - where the ordering is exact by construction.
- **A search with a fixed step is not a search.** `_optimise` moved by a
  quarter of each range and never contracted, so it could only ever land on
  five points per direction however many sweeps it ran. It now halves the step
  when a whole round finds nothing, down to a five-hundredth of the range.
- **Silent zeros.** The commonest failure mode by far: something reads a
  quantity nobody produces, gets `0.0`, and every other sign of life looks
  correct. Three separate bugs were this — a snapshot overwriting a live input,
  `model.input()` not seeing owned state, a global quantity asked for per body.
  When a coupling "does nothing", check the value is arriving before checking
  the physics.
- **Declared vs actual.** Any hand-written flag mirroring a fact will drift.
- **Dark-theme assumptions.** `parse_color` used to lighten dark colours and
  `shade` faded toward black. Both were backwards on paper.
- **Writing patch scripts through a shell heredoc mangles backslashes.** Write
  the patch to a file and run it, or use an editor. It has now done this six
  times across two sessions — `"\n"` becoming a literal newline — most recently
  in a dialog whose help text was full of them. The file still *parses*,
  because a string literal may span lines, so it fails later and elsewhere.
- **A NaN passes every bounds check.** Every comparison against NaN is False,
  so `low <= v <= high` says nothing and the value is reported as fine. Test
  `v != v` first. A claimed group with nothing writing its port produced
  exactly this, in a scenario that otherwise looked healthy.
- **A singular rate at t = 0 destroys the step size.** The bare parabolic law
  `dx/dt = kp/2x` and the square-root ageing law `df/dt = B^2/2f` are both
  infinite at zero, and an implicit solver answers by taking microsecond steps
  for the whole run. Both now carry a finite surface-reaction term in series -
  Deal-Grove for the oxide - which is faster *and* more correct.
- **A hard switch in a derivative is worse than a stiff one.** Ablation
  switching on at a temperature made the reentry case run past ten minutes
  without finishing; smoothed over a 50 K band it takes 0.7 seconds. The gate
  in `MitchellSchaeffer` is smoothed for the same reason.
- **A domain that contributes to a source and then reads it reads its own
  contribution.** `AblationSEB` subtracts its heat sink from `heat_source` and
  reads `heat_source` to size that sink - which by the derivatives pass is the
  *net*, cutting the recession by two orders of magnitude while the published
  value stayed right. It now records what it removed and adds it back.
- **A wrapped block's units are its own.** `swelling` reports per cent and
  megapascals into catalog quantities defined as a fraction and pascals, so
  `swelling_limit` at 0.05 would have tripped a hundred times early.
  `OUTPUT_SCALE` on `BlockDomain` is where that conversion belongs; a
  translation layer that does not translate units is not one.
- **A wrapped block's defaults are its own too.** `thermal_bar` defaults its
  right face to `fixed`, and fixed to an unstated temperature is fixed to
  absolute zero. An unstated face is now insulated.
- **A cache keyed on temperature is a trap, not an optimisation.** Property
  lookups are cached, and it is tempting to widen the cache by rounding the
  temperature to a bin. The Jacobian perturbs a state by 1e-7 of itself, which
  lands inside any bin worth having, so `d(property)/dT` would come back as
  exactly zero and the solver would quietly lose the coupling it is there to
  find. The answer would still look reasonable. Cache what does not read the
  temperature at all, and let the rest recompute.
- **Anything rebuilt per substep costs more than the physics.** `motion_env`
  was reconstructing the whole signal vocabulary on every call, and was four
  fifths of the run time of a reactor with a moving rod.
- **A source narrower than the solver's step is not there.** A 100 ms pulse on
  a 2 s clock is stepped straight over and nothing happens at all. Widen the
  source or shorten the step; the schedule method says so, and it was still
  worth finding out the hard way.
- **A capability's `provides` is looser than a method's.** Recording what a
  backend produces on the *capability* made every creep method look like a
  provider of creep **life**, so a goal asking how much life was left resolved
  to the strain law — which cannot compute it. It compiled cleanly and the port
  simply did not exist. `providers_of` now prefers method-level truth where the
  backends have given it, and calls `_ensure_registered` so the answer does not
  depend on import order.
- **A wrapped block reads every port it declares, not just the mapped ones.**
  `BlockDomain._inputs` supplied only what the map named, so `diffusion1d`
  raised a `KeyError` on its unmapped `source` port. It now seeds from the
  block's own input defaults first.
- **Borrowing methods by assignment does not borrow what they need.**
  `ReliabilityDegradation` copied three functions off `ReliabilityConstant`
  without inheriting from it, and one of them reached for a class constant that
  had not been copied — only when `activation_energy` was set, so nothing
  noticed. Subclass instead.
- **JSON has lists and no tuples.** A schedule written as `(t, value)` pairs
  comes back as two-element lists. Everything unpacks either, so compare values
  rather than containers — or a round-trip check fails on the storage format.
- **A GUI widget is not tested by importing it.** Everything in
  `tests/test_gui_path.py` and the reaction-editor checks drives the real
  Tkinter widgets on a withdrawn root: build the dialog, type into the field,
  read the value back. That is the only way the discarded-parameter bug would
  have been caught, because every part of it worked in isolation.

---

## If you continue

In rough order of value:

1. **Spatial neutronics** (`neutronics.few_group`). The one remaining gap that
   is physics rather than plumbing, and the one `PointKinetics` keeps pointing
   at.
2. **A field, not a lump.** Mechanics, corrosion, ablation and combustion all
   exist now and every one of them has a single value per body. `heat.stack_1d`
   resolves one direction, but wires into the shared conduction through its
   *first* node - wrong wherever the far face is what touches the next body.
   Either the contact map learns about stacks, or that method stays a
   single-body tool.
3. **Nested study types** — an uncertainty study *over* a map. `StudyResult` is
   flat; the tree it describes is one level deep. Now the biggest remaining
   thing on the question axis, since the flat ones are exercised.
4. **Rainflow counting**, so `fatigue.miner` can take a load history instead of
   a stated amplitude and rate.
5. Interfaces recompute on a fixed cadence when geometry moves. Event-driven
   would be better.
6. `BlockDomain` entries for `annealing` and `bond_damage` — translation, not
   physics.
7. ~~Solver tolerance has no field.~~ Done. `rtol`, `jacobian_age` and
   `workers` are all on the contract page now, under HOW HARD IT WORKS, and any
   of them may be left blank for the app's own default.
   `tests/test_gui_path.py` drives them.
8. **`_calibrate` and `_design_point` are still one-at-a-time searches**, like
   `_optimise` was. Neither has been given the same treatment; `_design_point`
   is a secant search and wants a monotonic response it does not check for.
9. **Correlated inputs.** The hypercube spreads each range evenly and still
   samples the inputs independently of one another. Two properties of the same
   alloy are not independent, and a study that treats them so understates the
   spread.

---

## If you are picking this up cold

The fastest orientation is not this file. Run one scenario and read it:

```
python scenarios/s17_pressure_vessel.py
```

Forty years of a vessel, then the same thermal shock on new steel and on
end-of-life steel. It uses eight domains across four modules, prints what each
one found, and ends by naming the number that decides the answer and does not
come from the model. Every scenario is built that way.

Then `python tests/run_all.py` — thirteen checks, five minutes — which is the
fastest way to know nothing is broken before you change anything.
