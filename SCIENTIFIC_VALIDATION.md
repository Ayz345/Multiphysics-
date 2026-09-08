# Numerical accuracy and scientific validation

The system workspace combines specialist transport with reduced physical models.
It cannot represent every complex system. Passing the checks below verifies
specific equations and software contracts; it does not establish experimental
validity for an arbitrary study. Catalogue method tiers describe implementation
and assumptions, not an accuracy certificate.
New specialist connections and their distinct installation/verification status
are documented in [Engine integrations](ENGINE_INTEGRATIONS.md).

## A third answer that changed

**A body's average is now over substance, not over depth.** A `Field`'s cells
carry their own measure - how much body each one actually is - and a local
quantity is averaged over that. Equal steps through a body are not equal
amounts of it: a pellet divided into twelve equal radial steps has an outer
cell holding far more material than its centre, and averaging the twelve
numbers without saying so answers a question nobody asked.

For the pellet example the reported mean temperature moves from 1278.98 K, the
arithmetic mean of the nodes, to 1159.32 K, the volume-weighted one. Nothing
about the profile changed; what changed is which number is called the body's
temperature. A slab is unaffected, because its cells are equal.

A field without measures keeps the old length-weighted behaviour, so the
normalised line remains a supported special case and travels as the same JSON
it always did. A remap preserves the measure-weighted average exactly, and
refuses a cell that holds nothing rather than dividing by it.

Fields also now say which direction through the body they run and whose body
it is. Two fields that disagree about either are refused where they meet: the
same list of numbers read as two directions is two different answers, and
neither is detectably wrong on its own.

## Two answers that changed

Both were ambiguities rather than bugs in the arithmetic, and both had been
producing believable numbers. Studies run before 7 September 2026 that used a
resolved temperature profile will report different values now.

**A heat flux is per unit area.** `HeatStack1D` published the power leaving
its face, in watts, straight into `heat_flux`, which the catalog defines in
W/m². That was correct only for a face of exactly one square metre. The flux
is now that power divided by the face area, and the power itself is published
beside it as `face_power` so the two are never conflated again. On the
0.27 m² slab used to check it, the old code reported 1000 W/m² where the
answer is 3703.7 W/m² — a factor of 3.7, and nothing about the old number
looked wrong.

**A body with a profile answers a scalar question by a named reduction.**
Anything asking for "the temperature" of a body solved by `heat.stack_1d` -
a reaction rate, a material property, a creep law - used to be handed the
first node, which is one face. For a wall heated on that face it is the
hottest point, so every rate computed from it was the rate at the hot face
reported as the rate of the body. The default is now the volume average, and
`reduction` on the method selects `mean`, `front`, `back`, `max` or `min`
explicitly; `front` reproduces the old behaviour exactly. The reported
`temperature` port and the value the physics reads are the same number by
construction. The full profile is also published as a field, so a consumer
that wants a particular end can have it rather than inferring one.

## A stack that knows what shape the body is

`heat.stack_1d` solved an equivalent planar slab whatever the body was. A
pellet is not a slab: its outer cells hold hundreds of times the material of
its centre and conduct across a much larger face, so preserving the body's
total volume does not make the two profiles equivalent. A tube is now solved
as cylindrical shells and a sphere as spherical ones, taken from the body's
own geometry; `geometry` overrides that, and a box or an imported mesh stays
the equivalent slab it always was.

Three things were checked, against the closed-form steady solution for uniform
volumetric generation - `q'L²/2k` for a slab, `/4k` for a cylinder, `/6k`
for a sphere - which is a reference nobody in this project chose:

| shape | 10 cells | 20 cells | 40 cells | ratio | power out |
|---|---|---|---|---|---|
| planar | 4.167 K | 1.042 K | 0.260 K | 4.00 | 99.99997 W |
| cylindrical | 2.694 K | 0.750 K | 0.207 K | 3.6 | 100.00000 W |
| spherical | 6.322 K | 1.810 K | 0.510 K | 3.5 | 100.00000 W |

Halving the cell quarters the error, so the discretisation is second order -
which is what says it is discretising the right equation rather than merely a
plausible one. The power leaving the surface matches the power going in to
within 3e-7 relative, the remainder still going into storage after six
diffusion times.

Energy conservation itself is exact and needs no integrator: the sum over
cells of heat capacity times rate of change equals power in minus power out,
to 1e-12 relative, at any state and any mesh. That is checked directly on the
derivatives, on a deliberately lopsided profile so no symmetry can make it
true by accident.

Conductivity may now follow temperature, evaluated at each cell's own value
and at the face temperature between cells. Its reference is the Kirchhoff
transform: the steady slab satisfies `∫k(T)dT from T_s to T_centre = q'L²/2`,
which for `k = a + bT` is a quadratic solved outright. The centre matches it
to 2e-3 of the temperature rise.

An engine's spatial deposition now reaches those cells. Where the engine
reports a distribution behind its `heat_source`, the stack heats each cell
with its own share rather than with an average: at equal total power, heat
deposited near the insulated face raises that face further and steepens the
gradient across the body. A coarser engine mesh is remapped conservatively
onto the stack's cells, so every watt still arrives. A uniform distribution
reproduces the scalar answer exactly, which is the check that the new path
does not move an answer that has not changed.

That required one thing worth recording. An engine feeding a *domain* reaches
it through a surrogate, not through a wire - invariant 4, and the reason a
Monte Carlo run can sit in a stiff integration at all - and a surrogate
carries a scalar response. Following the wires alone found no shape, quietly,
because there were no wires to follow. The model now asks the engine that
produced the number for the distribution behind it.

Two bodies that touch can now exchange heat through their profiles. A contact
attaches to a *face*, not to a body: heat crossing into the wrong end of a
profile enters at the far side and has the whole thickness to cross, which is
why an unanswerable contact is refused rather than guessed. Nested bodies
answer it from geometry - two shells meet where one's outer radius is the
other's inner one, naming both faces at once - and anything else needs
`contact_face` said explicitly, because a box's equivalent slab has no
orientation in the model.

The resistance is written out in series rather than approximated: from the
touching node to its own surface on each side, using the exact half-cell
conductance the mesh actually has, plus a `gap_conductance` between them if
one was stated. The reference is the formula every fuel-rod textbook prints -
a pellet, a gas gap and a cladding tube, each with its own closed form:

```
T_centre = T_surface + Q/(4·pi·k_f·H) + Q/(h·2·pi·R1·H) + Q·ln(R2/R1)/(2·pi·k_c·H)
```

At 250 W in a 4.1 mm pellet with a 6000 W/m²/K gap, that predicts 1279.56 K
and the model gives 1280.72 K - 1.16 K on a 680 K rise, closing further under
refinement. Halving the gap conductance doubles the step across it, to within
a kelvin of the predicted difference. Nothing in that case says which faces
touch; the geometry does.

One limit stays, and it is now the shape of a field rather than its
weighting. A stack is one line through one body. Two bodies that touch
exchange heat through their faces, with a gap conductance if one is stated,
which is what a multilayer assembly needs; what does not exist is transfer
between two three-dimensional meshes, where the interface is a surface with
its own discretisation on each side rather than a pair of faces.

## A specific heat that changes as the body heats

Conductivity has been evaluated at each cell's own temperature for a while;
heat capacity was still one number for the whole body at every temperature. It
does not change a steady answer at all, which is why it survived so long, and
it changes the *pace* of every transient: a solid's specific heat commonly
rises by around a third between room temperature and operating temperature, so
a body reaches a given temperature about a third later than a constant value
predicts.

The reference needs no discretisation to state. An insulated body absorbing a
constant power satisfies the enthalpy integral

```
rho * V * integral(cp(T) dT, from T0 to T) = q * t
```

which for `cp = a + b(T - T0)` inverts in closed form. A 20 mm steel slab,
insulated on both faces, 50 W in for 20 s, `cp = 500 + 0.5(T - 300)`:

| | |
|---|---:|
| constant cp = 500 J/kg/K | 425.000 K, against 425.000 K in closed form |
| cp(T), computed | 418.034 K |
| cp(T), enthalpy integral | 418.034 K |
| difference | 6e-4 K |

The 7 K gap between the two is the whole point: it is the error a constant
specific heat makes over 20 seconds, and it grows with the temperature range.
The residual 6e-4 K is the explicit integrator's own, not the model's.

What this does not establish: `cp(T)` is an expression the user supplies, and
nothing here checks that any particular expression describes any particular
material. It establishes that the solver integrates the one it is given.

## Deposited power to local temperature, and back again

The pairing the roadmap puts first. A transport run reports where its power
landed, a thermal model turns that into a temperature at each depth, and those
temperatures go back into the transport cells they came from. Until now the
loop was open at one end: OpenMC took one temperature per *material*, so a
power profile could come out and nothing could go back in.

A connection may now name the transport cells of a body, in order. Temperatures
are written into those cells from the incoming profile, and the same cells are
the tally bins - so the power profile and the temperature profile are the same
partition of the same body by construction rather than by agreement.

The path is established before anything is read from it. Holding all eight
slices of a segmented pin at 600 K and then at 1500 K moves the eigenvalue by
**-1901 pcm at 20.3 sigma**, an implied coefficient of -1.52 pcm/K. Without
that, nothing downstream would mean anything: a profile can be written into a
model that ignores it and the answer still looks reasonable.

The loop then closes. At 4 kW in a 40 cm pin, coupled by Picard iteration to a
per-slice thermal model:

```
power per slice, W     226.7  464.5  623.5  707.3  705.4  626.0  463.1  226.9
temperature, K         697.2  819.5  901.9  944.9  944.7  902.4  818.2  696.9
```

Five sweeps, leaving a relative residual of 0.0134 against a tolerance of 0.02.
That tolerance is set above the Monte Carlo noise deliberately: a transport
run's answer varies by its own uncertainty between identical calls, so a
tighter one could not be met however many sweeps it was given. The power
profile sums to the total the run reports exactly, and the temperature peaks in
the fourth slice of eight, away from both cooled ends, which is where the power
is.

Two defects surfaced only because this was run for real, and both were silent.
An axial power profile was being handed to a stack solving *radial* shells:
both had eight cells, so the remap succeeded and the power landed at the wrong
depths with nothing to show for it. A field states which direction it runs and
the reader now checks, refusing a clash rather than reinterpreting it. And the
coupling's own relaxation rebuilt a field from its numbers alone, dropping the
cell measures and the direction - turning a volume average back into a length
one after the first sweep. Both have regression checks.

What this does not establish: the thermal side here is one resistance per
slice, not a resolved pellet, and the check verifies that the loop closes and
conserves rather than that either half is a validated model of a fuel rod.

## A body meshed from the geometry it is already described by

A spatial solve used to need a second geometry. A CalculiX case was a deck
somebody wrote beside the app: the app had a pellet, the solver had a mesh,
and nothing checked the two described the same object — any drift between them
was invisible, because neither half could see the other.

`g4volmesh` meshes a body straight from the geometry that already describes
it, and names the boundary surfaces from where they are rather than from the
mesher's numbering: `x-`…`z+` for a box, `side` or `inner`/`outer` plus `z-`
and `z+` for a tube, `surface` for a sphere. A boundary condition attaches to
a name, and the names are stable — remeshing at a different resolution
produces the same names for the same faces, which is what stops a condition
quietly moving to another surface when the mesh changes.

`tests/check_meshed_heat.py` meshes the pin-cell pellet, fixes `side`, leaves
the caps adiabatic and solves conduction with uniform generation, against

```
T(r) = T_s + q'(R² - r²)/4k        centreline rise 526.31 K
```

| mesh size | nodes | elements | centreline | worst error |
|---|---|---|---|---|
| 1.60 mm | 299 | 985 | 1153.38 K | 28.07 K |
| 1.10 mm | 692 | 2669 | 1136.09 K | 15.25 K |
| 0.80 mm | 1524 | 6612 | 1132.46 K | 8.08 K |

The meshed volume matches the geometry's own to 1e-9 at every resolution, and
the error falls steadily — 1.8 to 1.9 per refinement, consistent with the
linear tetrahedra used. The finest sits 1.5% from the analytical profile.

That solve is now reachable from a study rather than only from a script. The
`meshfem` bridge is the only one here with no case to supply: it reads the
body out of the request's own geometry, meshes it, names the boundary faces
and writes the deck. A boundary condition names a face - `side`, `outer`,
`z+` - and may be held at a number or at another quantity the model already
has, so a wall held at the coolant's temperature is stated as one.
`examples/engines/meshfem_study.json` opens and runs it.

Which makes the strongest check here possible: the same pellet solved twice by
routes sharing no code. One-dimensional radial shells integrated in process,
and three-dimensional tetrahedra solved by CalculiX — different meshes,
different assembly, different solvers.

| | |
|---|---|
| analytic volume mean | 1163.15 K |
| 1-D radial shells | 1163.43 K, +0.10% of the rise |
| 3-D tetrahedra | 1158.61 K, −1.72% of the rise |

They agree to 1.83% of the rise and each sits within a few per cent of the
closed form. Two independent implementations agreeing is worth more than
either agreeing with itself at a finer resolution, which is why it is the
check the file closes on.

Three limits, all deliberate. Only a box, a tube and a sphere are meshed,
because those are the shapes the geometry describes exactly; an imported STL
is a surface and has no interior to fill. Only linear tetrahedra are written:
second-order ones were tried and CalculiX rejected them as having inverted
elements, because gmsh's ten-node ordering is not CalculiX's, and an
unverified reordering would be worse than none. And a mesh whose worst element
falls below a stated shape quality is refused here rather than at the solver,
where a sliver surfaces as an arithmetic error naming an element number and
nothing else.

## An inventory that survives being asked several times

An implicit macro step re-solves the same interval until the engines and the
state they are asked about agree with each other. For an engine that rebuilds
from its request that is a re-solve. For one that carries an inventory it
would be a *second step*, and then a third — and the result would look
completely ordinary: finite numbers, a converged residual, a smooth curve,
and a fuel burned four times over.

`tests/check_stateful_restart.py` separates the two halves so this is
checkable rather than arguable. A decaying inventory advances by its own
closed form,

```
dN/dt = -λN        ⇒        N(t) = N₀ exp(-λt)
```

so what it should be is known exactly and depends on nothing but time. The
power it *reports* depends on the temperature it is told, and the temperature
depends on that power — so the loop genuinely has to iterate. The inventory
has an exact answer that no amount of sweeping may disturb, and the sweeps
really happen:

| dt | steps | engine calls | sweeps per step | N at t = 20 s | relative to the closed form |
|---:|---:|---:|---:|---:|---:|
| 4 s | 5 | 48 | 9.6 | 3.678794412e+23 | 1.8e-16 |
| 2 s | 10 | 95 | 9.5 | 3.678794412e+23 | 7.3e-16 |
| 1 s | 20 | 184 | 9.2 | 3.678794412e+23 | 0 |
| 0.5 s | 40 | 359 | 9.0 | 3.678794412e+23 | 1.8e-15 |

Closed form: N₀ exp(-λt) = 3.678794412e+23 atoms, for N₀ = 1e24 and
λ = 0.05 s⁻¹. Every row is at machine precision, and every row was arrived at
by asking the engine roughly nine times per step.

**What it would have been otherwise.** Remove the checkpoint — one line, the
block reporting that it carries nothing — and the same model does not converge
at all: each sweep answers about a fuel the last sweep already spent, so the
answer moves every time it is asked. By the time the loop gives up, N has
fallen to 4.54e+19, a factor of **8.1 × 10³** below the right answer.

That failure is the lucky one. The same defect in a slower-burning engine
converges perfectly well onto a number wrong by however many sweeps it took,
and nothing in the run says so. Which is why the engine's own clock is checked
rather than trusted: the native depletion reports where it believes it is —
when it started, plus every second it has really burned — and after every
accepted step that is compared with the step boundary:

```
decay finished the step from t = 0 to 1, but what it carries describes t = 2.
The state and the clock have come apart by +1 s, which means the engine
advanced by a different amount than it was asked for - most often a step taken
twice and reported once. Every later step would inherit this, so it is stopped
here.
```

**A restart is the same run, continued.** Running 0 → 20 s uninterrupted, and
running 0 → 10 s, writing `Result.restart` to a 764-byte JSON file, and
resuming from it to 20 s, give bit-identical results:

| | final power | inventory |
|---|---|---|
| uninterrupted | 373.37370151794374 W | 3.678794412e+23 |
| stopped at 10 s, resumed | 373.37370151794374 W | 3.678794412e+23 |

Identical, not close. That is only possible because the record carries the
held engine responses and the carried inventories as well as the state vector,
and because it is packed so tuple keys and `Field` objects survive JSON
exactly — a `(quantity, region)` key flattened to a string would reload into a
surrogate that had never heard of that input and would quietly refit itself.

**What is not covered.** A bridge holding something outside this process — a
case directory it will reopen, a restart file already written, a random seed
it advances itself — cannot be put back by copying a dictionary. Such an
adapter answers `False` to `recoverable()` and is refused from an iterated
step, which is the honest result rather than a silent one.

## What a review of stages 1 to 5 found, and what it changed

A review on 8 September 2026 reproduced seven defects across the first five
stages. Two of them were introduced by the stage-5 work itself, which is worth
recording as such: a lifecycle added to a system and not pushed all the way
through it leaves exactly this kind of debris.

| | what it did | how it shows |
|---|---|---|
| the inventory was published and never read | every burned composition reached the registry and nothing consumed one | a reader engine saw `{'fresh_fuel': 1.0}` for the whole run while the fuel burned |
| the rewind rewound too much | a block's last *answer* was put back between sweeps, so each sweep compared against the start of the step | a one-step run converged; a two-step run stopped at residual 1.0e-2 against a 1.0e-4 tolerance |
| a restart re-initialised | precompute engines were asked again at the restart time | 4 uninterrupted, 8 split — the source answered 1 then 3 |
| a restart forgot history | `Delay`, `Noise` and `Probe` kept history in private attributes | 6 uninterrupted, 3 split |
| a profile was remapped unchecked | a radial temperature was accepted onto axial cells | eight values, 600–1300 K, assigned to cells 100–107 along z |
| cooling was refused | the guard could not tell an overstated profile from a body losing heat | 10 W of heating plus 2 W of cooling raised instead of giving 8 W |
| the catalog advertised what nothing produced | two capabilities offered quantities no method of theirs computed | a goal for `dbtt_shift` resolved to a method that cannot answer it |

Three of these deserve their numbers written out, because the fix is only
meaningful against them.

**The rewind.** A carrying engine emitting a two-cell heat-source profile,
against a partner returning `T = 300 + heat_source`, has a closed-form fixed
point: `v = (100 - s) / (1 - 10⁻⁴(100 - s))`. Separating the physical rollback
from the answer being iterated, the loop now lands on it at every step count
tried, and the inventory still advances exactly once per accepted step:

| run | converges | seconds burned | final value | closed form |
|---|---|---:|---:|---:|
| 1 step | yes | 1.0 | — | — |
| 2 steps | was a `ConvergenceError` | 2.0 | — | — |
| 4 steps | yes | 4.0 | 96.930533 | 96.930533 |

**Cooling.** The guard that was removed refused a negative remainder between a
spatial heating profile and the net scalar input. That remainder is cooling.
The two numbers cannot distinguish an overstated profile from a body losing
heat — a 100 W profile against a 10 W net is a profile wrong by a factor of
ten, or 90 W going to a coolant — so refusing the second to catch the first
refused real physics and caught nothing a wrong profile could not also produce
with the opposite sign. What replaces it is a stated allocation:

| profile | net `q_in` | allocation | cells | sum |
|---|---:|---|---|---:|
| [3, 7] W | 10 W | — | [3.0, 7.0] | 10 W |
| [3, 7] W | 8 W | volume | [2.0, 6.0] | 8 W |
| [3, 7] W | 8 W | surface | [3.0, 5.0] | 8 W |
| [3, 7] W | 30 W | volume | [13.0, 17.0] | 30 W |

`heat_remainder` says which: `volume` spreads the difference by how much
material each cell holds, which is what decay heat or ambient radiation from a
transparent body does; `surface` puts all of it in the outermost cell, which
is what convection to a coolant does. They reach the same total and give
different profiles, which is the point of asking.

**The transition shift.** `dbtt_shift` was advertised and not computed. It is
now the standard hardening–embrittlement correlation, ΔT = C·Δσy, with C
defaulting to 0.45 K/MPa — reported values for ferritic pressure-vessel steels
sit between about 0.4 and 0.7. **This is a fitted proportionality for
hardening-dominated embrittlement only.** It says nothing about non-hardening
mechanisms such as phosphorus segregation to grain boundaries, which shift the
transition with no change in yield strength at all, and it returns zero shift
for zero hardening as an assumption rather than a result.

The axis check is a refusal rather than a number: a profile declaring an axis
that differs from the direction the consumer's cells run along is now refused
by name, and so is one declaring a different body. A profile that declares
neither is still accepted — saying nothing is not the same as saying something
wrong — so this catches mismatches, not silence.

## Accuracy changes

- Adaptive RK45 and ROS2 reject steps that fail their error tolerances. A minimum
  step or exhausted budget produces a failure instead of accepting an inaccurate
  step. Nonfinite initial states, derivatives and numeric engine inputs fail.
- Per-state absolute tolerances support trace inventories. The numerical Jacobian
  scales its perturbations to each state's magnitude and tolerance, rather than
  imposing a perturbation larger than molecular inventories.
- Declared pulse, step, ramp and table events split integration intervals. The
  derivative at an interval's closing discontinuity uses its left limit. Very
  short intervals are integrated rather than skipped by a fixed time cutoff.
- External engines execute in dependency order, including dependencies through
  algebraic blocks. Precompute and postprocess execute at their proper boundaries.
  Direct external feedback cycles fail with a diagnostic: a simultaneous coupled
  solution is not implemented. A continuous physical state can mediate feedback.
- Moving-body contact uses the current geometry during derivative evaluations,
  including when a rejected trial is followed by an earlier-time evaluation.
- Transport requests carry current geometry, composition, mass, density and
  temperature. Changed transport configurations rebuild generated transport;
  mesh content is part of the cache identity. Approximate response caching is
  disabled by default (`cache_tolerance=0`). Rebuilding can be expensive.
- Engine responses require requested quantities and regions, finite numeric
  values, and valid coefficients. Transport failures and missing scoring cannot
  masquerade as zero deposition. Switched-off beams and scored zero-hit regions
  remain valid zero results.
- Geant4 dose and heat from the same deposition are counted once. A custom adapter
  must explicitly declare `HEAT_INCLUDES_DOSE` or `heat_includes_dose` to claim this
  relationship; independently defined sources remain additive.
- Missing, cancelled or nonfinite uncertainty trials cannot be dropped silently.
  Reports show coverage and withhold affected statistics. Goal assessments require
  every requested body. Reported extrema and threshold crossings describe recorded
  samples, with interpolation between samples for crossings.

## Choosing numerical controls

`rtol` is dimensionless. `atol` is an absolute error scale in each state's own
units, so a single default is rarely appropriate for a model combining kelvin,
moles, metres and particle populations. `atol_by_state` overrides exact state
names. For example, the saved quantum study uses:

```json
{
  "rtol": 1e-6,
  "atol_by_state": {
    "model:Stage:QP": 1e-24,
    "model:Stage:CP": 1e-24,
    "model:Substrate:QP": 1e-24,
    "model:Substrate:CP": 1e-24
  }
}
```

Unknown state names are rejected. Use tolerances small enough to resolve the
smallest scientifically relevant amount; a tighter tolerance does not improve
uncertain material data or omitted physics.

`dt` sets the regular external exchange/recording cadence. Declared events can
insert additional boundaries. `max_step` caps internal solver steps and does not
replace refinement of the external exchange cadence. `min_step` limits allowable
step reduction; it never authorizes an inaccurate step. RK4 is fixed-step and
does not provide adaptive error control. Compare results with smaller steps and
tighter tolerances, especially for feedback, peaks and threshold decisions.
Custom source functions must declare their discontinuities or use sufficiently
small steps; the solver cannot infer every hidden jump.

## Reproducing the checks

Verification completed on 2026-09-05:

- All 17 regression groups passed, including 59 focused accuracy/contract tests.
  The full run identified a reaction-string formatting mismatch in the saved
  quantum example; after synchronizing it, the affected study-file group passed
  separately with 157 checks across all 26 saved files.
- All 21 scenarios passed all 147 checks in 512 seconds.
- The real Geant4 transport check passed both generated builds and runs.

Re-run on 2026-09-07, after iterated engine coupling was added:

- All 23 regression groups passed, now including `implicit_coupling` (23 checks
  against closed-form fixed points) and `example_studies` (40 checks that every
  saved engine example opens, compiles and describes the same body its
  connection does).
- `check_coupled_openfoam.py` passed with a real solver inside the loop, and
  `check_openmc_profile.py` with a real spatial distribution crossing it.
- All 25 groups pass after the field and carried-state work, `fields` (22
  checks) and `engine_state` (17 checks) among them.
- Re-run again after roadmap stages 1 and 2: 27 groups, adding
  `physical_contract` (16 checks) and `thermal_geometry` (22 checks). The 21
  scenarios and their 147 checks pass throughout; neither the changed
  temperature reduction nor the curved geometry moved a scenario's verdict.
- And after stage 3: **28 groups**, adding `volmesh` (21 checks, skipped where
  gmsh is absent). 14 saved engine examples open and compile; 21 scenarios and
  147 checks pass. The counts above are dated records of what was true when
  each line was written, not claims about the present - the current figure is
  this one.
- And after stage 5: **30 groups**, adding `review_findings` (19 checks
  pinning the defects the first review found) and `stateful_coupling` (45
  checks on checkpoint/rewind/commit, restart equality, the packing under a
  restart record, and shared compositions). The 21 scenarios and their 147
  checks pass in 816 s; putting a checkpoint around every macro step moved no
  scenario's verdict.
- After the stages 1-5 review and its seven fixes: **31 groups**, adding
  `review_stage5` (42 checks). Every group passes, `method_contracts`
  included - the capability-advertisement failure that had been open through
  this work was one of the seven.
- The expensive native cases were not all re-run; their earlier results stand
  as earlier results and must not be read as fresh verification here.

Run from the repository root with Python and the project's dependencies:

```powershell
$env:PYTHONPATH=(Get-Location).Path
python tests/run_all.py
python scenarios/run_all.py
python tests/check_geant4_transport.py tests/transport_validation
python tests/check_stateful_restart.py
```

The real-solver checks are separate, need the interpreter that has each solver,
and are described in [Engine integrations](ENGINE_INTEGRATIONS.md):

```powershell
.venv-engines/Scripts/python.exe tests/check_cantera_integration.py
.venv-engines/Scripts/python.exe tests/check_calculix_integration.py
.venv-engines/Scripts/python.exe tests/check_calphad_integration.py
.venv-engines/Scripts/python.exe tests/check_openmc_api.py
.venv-engines/Scripts/python.exe tests/check_openmc_transport.py
```

```powershell
.venv-engines/Scripts/python.exe tests/check_openmc_criticality.py
.venv-engines/Scripts/python.exe tests/check_openmc_depletion.py
.venv-engines/Scripts/python.exe tests/check_openfoam_couette.py
python tests/check_coupled_openfoam.py
.venv-engines/Scripts/python.exe tests/check_openmc_profile.py
.venv-engines/Scripts/python.exe tests/check_openmc_carry.py
```

`check_openmc_api.py` deliberately stops before the transport executable;
`check_openmc_transport.py` runs it, through a WSL distribution, and checks the
normalization against two physical bounds — deposited power against injected
power, and the reported flux against the uncollided flux implied by the same
data library. `check_openmc_criticality.py` compares Godiva against its ICSBEP
benchmark eigenvalue and measures a Doppler coefficient on an LEU pin cell;
`check_openfoam_couette.py` compares a shear flow against its exact solution.

`check_coupled_openfoam.py` closes a proportional controller around icoFoam so
that neither engine can go first, and solves the loop by iteration. Because
Couette flow is linear the coupled steady state is exact arithmetic: a wall
velocity of 1.2 m/s and a mass flow of 0.006 kg/s. It converged in 23 sweeps -
23 real solver runs inside one macro step - to 1.200000143 m/s and
0.005999999 kg/s, errors of 1.4e-7 and 1.4e-9. This establishes that the
coupling iteration drives an external solver repeatedly and lands where the
arithmetic says; it validates neither OpenFOAM nor a control scheme.

That run is also what found a silent zero: an engine producing a *global*
quantity from a per-body input read that input as 0.0, because the lookup was
keyed by the output's region and a global output has none. The loop converged,
reported a zero residual, and settled on the wrong number. A single body now
resolves unambiguously and several leave the name undefined so the formula
fails by name. Regression checks are in `tests/test_implicit_coupling.py`.

`check_openmc_profile.py` asks OpenMC where the power is rather than only how
much. A 40 cm pin with vacuum at both ends, tallied through eight axial bins,
came back as 0.838 / 1.712 / 2.322 / 2.625 / 2.632 / 2.315 / 1.727 / 0.833 W -
peaked in the middle at 3.15 times the ends, with the two ends agreeing to
0.6% as a symmetric pin must. Nothing in the app chose that shape; leakage
did. The mesh spans exactly the fuel cell, so the bins partition the cell
tally and their sum matched the body's `heat_source` to 0 W. Passing it
through a compiled study into an engine that divides the body into five cells
instead of eight preserved the total to 0 W and left the middle the hot end.
That establishes that a distribution crosses the bridge, the compiler and a
change of discretisation without gaining or losing what it describes. It does
not validate OpenMC, this pin, or an eight-bin axial mesh as sufficient
resolution for any particular question.

`check_openmc_carry.py` checks the one thing that makes burning along a
study's own clock trustworthy: that an inventory crossing a macro boundary
neither gains nor loses anything. Caesium-137 decayed over ten years as five
two-year macro steps gave step-to-step ratios agreeing with each other to
9.3e-16 - which needs no half-life at all, since every step burned the same
interval and so every ratio must be the same number - matching
exp(-lambda t) for a 30.08 y half life to 3.9e-10. The five carried steps
landed on 7.66839059e+13 Bq against 7.66839059e+13 Bq for the same ten years
run as a single schedule: the same number to the last digit reported. This
establishes the carry mechanism, not the decay data, which is the chain
file's.

`check_openmc_depletion.py` burns a pin cell and decays a caesium sample. Only
the decay half has a closed form; the burnup half is checked against a balance
— the uranium destroyed against the fissions the released energy requires —
which is a consistency argument, not a benchmark.

All six bridges now have a real solver run. What each establishes is that the
bridge drives its solver and reports the answer without distorting it. None of
them validates a case as a model of anything: the pin cell's absolute
eigenvalue is deliberately not checked, the Al-Zn database is not evidence for
another alloy, and a laminar one-dimensional shear flow is not a turbulence
model.

Two limits specific to depletion. A burnup calculation inherits every
uncertainty of the chain, the fission yields and the cross sections it was run
with, none of which this app checks. And an inventory is **not** carried across
macro steps: a depletion answers for the schedule it was given, so a study that
wants burnup coupled to an evolving thermal-hydraulic state is not something
these bridges provide.

The last command additionally requires an installed Geant4, CMake and a C++
compiler. It generates and builds a real transport project. GUI checks require
an accessible Tcl/Tk installation and desktop session.

The regression suite includes independent exponential decay, time-dependent
integration, stiff-transfer conservation, pulse-energy and quadratic
recombination references, plus coupling, transport and reporting contracts.
The scenario suite exercises 21 application examples. Scenario checks are a mix
of analytical comparisons and plausibility checks; passing all of them is not
equivalent to independent physical validation.

The real transport check on Geant4 11.4.2 used 1,000 events of 1 MeV electrons
in a 1 kg water body. It measured 0.9976925652 MeV deposited per event and
0.0001598479716 W, numerically equal to the dose rate in Gy/s for that mass.
Rebuilding at 293.15 K and 350 K verified that changed material temperature
invalidates the build identity. This tests normalization and transport state
propagation, not temperature sensitivity or statistical uncertainty.

The quantum example additionally compares four 10 ms recombination tails with
the independent analytical solution. Checked relative errors were below
0.00007%; the regression threshold is 0.002%. This accuracy applies to the
specified lumped recombination equation, not to a complete quantum device.

## Remaining scientific limits

- An inventory can now be carried across macro steps, so a depletion may run
  along the study's own clock rather than as one schedule inside a single
  invocation. It is declared per connection (`carry_state`), never inferred,
  and an engine that carries state gives up being re-askable - but not, since
  stage 5, being iterated: it takes part in a coupling loop by being put back
  to the start of the step between sweeps. What is still refused by name is a
  bridge holding something this process cannot restore, such as a case
  directory it will reopen, a restart file already written, or a random seed
  it advances itself. What the carry buys is burnup coupled to an evolving
  state, now published where the rest of the model reads it; what it does not
  buy is any check on the chain, the yields or the cross sections that burnup
  was computed with, and it costs one depletion per macro step. The carried
  state does not outlive a run, though `Result.restart` will carry it into the
  next one deliberately.
- A body may now carry a distribution as well as a value: a `Field` is one
  direction through it, in cells, exchanged conservatively so that two engines
  dividing a body differently neither gain nor lose what it describes. That is
  one line through a body and not a mesh. It does not make the app a spatial
  solver, does not resolve a field the producing engine did not compute, and
  does not perform conjugate heat transfer between two CAD meshes. A field's
  resolution is whatever the engine that made it chose, and a remap onto more
  cells than it arrived with invents no detail.
- Many domains are lumped or empirical. Spatial resolution, constitutive laws,
  material provenance, boundary conditions and calibration must fit the intended
  application. Live transport snapshots do not create a general reacting-flow,
  deforming-solid or continuum multiphysics solver.
- External coupling holds exchanged values between updates. Under the default
  explicit coupling each engine is called once per macro step in dependency
  order, and a feedback loop between two engines is refused rather than
  sequenced arbitrarily. Setting the coupling to `picard` repeats the macro
  step until the exchanged values agree to `coupling_tol`, which makes a
  two-way loop solvable and reports the residual it converged to. Two limits
  come with it. Only an engine that re-solves its interval from the request
  may be iterated — one carrying state forward is refused, since repeating its
  call would advance it rather than re-solve it — and converging the exchange
  is not by itself a demonstrated global order in time, so exchange-step
  convergence studies are still required for strongly coupled problems.
  `coupling_time = "end"` addresses the second of those directly: the macro
  step is re-solved until the engines and the state the step reaches agree,
  which removes the one-step lag of holding an answer across the interval. It
  is stable where holding is not — for `dT/dt = -aT`, holding gives
  `T(1 - a·h)` and diverges once `a·h > 2`, while closing the step gives
  `T/(1 + a·h)` at any step — but both are first order, so it buys stability
  and self-consistency rather than an order of accuracy. A coupling tolerance
  below an engine's own stochastic noise cannot
  be met; a Monte Carlo transport engine in a loop will exhaust its sweeps
  rather than converge, which is a real limit and is reported as a failure.
- Positivity guards cover declared inventory states; they are not a proof of
  conservation or thermodynamic consistency for arbitrary user equations.
- Monte Carlo confidence intervals and an end-to-end controlled seed protocol
  are not supplied by these changes. Increase event counts and run independent
  histories when estimating transport precision.
- Uncertainty sampling currently assumes independent inputs. Empirical quantiles
  and sample standard deviations do not include model discrepancy, unmodelled
  correlations or a validated confidence interval for a single Latin hypercube.
- Finite output sampling can miss a peak or a crossing. Refine recording and
  integration around decisions; a sampled pass is not a continuous-time proof.
- Unsupported evolved material species and invalid or zero transport masses fail
  instead of inventing material properties. Broader material evolution needs
  explicit models and data.
- CALPHAD equilibrium states an end point, not a rate. A melt or phase fraction
  from the `thermo` bridge assumes the body reaches equilibrium within the step
  it is asked about, which is wrong wherever diffusion, nucleation or an
  undercooled transformation controls the answer. The bridge's verification
  establishes that it drives pycalphad correctly and does not distort the
  result; it establishes nothing about a thermodynamic database applied outside
  the system that database was assessed for.
- Application-specific experimental benchmarks and published reference cases
  remain necessary before using results as scientific evidence.
