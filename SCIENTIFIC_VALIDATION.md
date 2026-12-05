# Numerical accuracy and scientific validation

Stage numbers on this page are those of [Process and results](docs/PROCESS_AND_RESULTS.md).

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

The pairing the plan puts first. A transport run reports where its power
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

**A shape between two engine calls** (stage 5b). An engine answers at a macro
boundary with a number and the shape behind it; between boundaries its
surrogate moves the number with the state and nobody has asked for a new shape.
The shape the model hands the bar is the engine's last one scaled by the
surrogate's number over the number the engine sent with it, so it carries the
watts the model is using for that engine at every evaluation, in the
proportions the engine last computed, and the remainder above is what else
arrived on `q_in` rather than the surrogate's drift. With a surrogate moved
20 % off its call, a [10, 20, 30, 40] W shape is handed on as [12, 24, 36, 48] W
to 1e-12. This holds the distribution fixed between calls: right for a power
that rises or falls, and not for a peak that moves, which needs the engine
called more often. No solver check reaches this rule: traced, none of them
hands a shape to a heat stack through a surrogate that moves, so it is held
only by the tests in `test_explicit_shapes.py`. (This paragraph first said
`check_coupled_burn` moved 0.05 % because of it. That was run-to-run scatter,
which the check shows on the code before the rule as well.) The number and the shape also come from one engine now; they
used to come from the first and the last of two engines producing the same
quantity in one body, which put a peaked engine's watts in a flat engine's cells
and read 2.03 K low at the hot face of an eight-cell stack.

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

## A heated, cooled component, deforming while the balance holds

Stage 6 needed three things that did not exist, and each was checked against an
answer worked out without the model. `tests/check_cooled_component.py` runs all
three; none of them needs an external solver.

### The stress a temperature gradient causes

A free body whose temperature varies through it is stressed by nothing outside
it: the hot part wants to be bigger than the cold part and they are the same
piece of metal. `thermal_stress.gradient_1d` integrates the profile into that
stress, in the closed forms for a slab, a cylinder and a sphere (Timoshenko and
Goodier). A solid cylinder with a parabolic profile has an exact answer, and
the model reproduces it:

| r/R | radial (MPa) | | hoop (MPa) | | axial (MPa) | |
|---:|---:|---:|---:|---:|---:|---:|
| | model | exact | model | exact | model | exact |
| 0.013 | −342.64 | −342.80 | −342.64 | −342.70 | −685.29 | −685.50 |
| 0.487 | −261.11 | −261.38 | −98.46 | −98.41 | −359.57 | −359.79 |
| 0.988 | −8.25 | −8.52 | +660.11 | +660.16 | +651.86 | +651.64 |

For E = 200 GPa, α = 1.2e-5 /K, ν = 0.3, R = 5 mm and a 400 K centre-to-rim
rise, so Eα∆T/(1−ν) = 1371 MPa. The worst difference over the whole section
converges at **second order**:

| cells | worst error, as a share of Eα∆T/(1−ν) | |
|---:|---:|---|
| 5 | 1.2378 % | |
| 10 | 0.3118 % | 3.97× |
| 20 | 0.0781 % | 3.99× |
| 40 | 0.0195 % | 4.00× |
| 80 | 0.0049 % | 4.00× |

Three structural facts hold whatever the profile is: the radial traction goes
to zero at a free surface (approached from inside, first order, because the
outermost value is reported half a cell in); the radial and hoop stresses are
equal at the centre, which axisymmetry requires; and a uniform temperature
produces no stress at all — 7.8e-13 MPa at 600 K, which is rounding.

### A wall and a stream that agree about the interface

`convection.wall_film` drives the wall's convective face rather than removing
heat from the body's mean by volume. A 100 × 100 mm plate 20 mm thick,
k = 15 W/m/K, 4 kW generated through it, front face insulated, back face cooled
by 0.02 kg/s of water at 300 K with h = 3000 W/m²/K:

| | model | hand solve | difference |
|---|---:|---:|---:|
| insulated face | 725.209 K | 725.338 K | −0.129 K |
| wetted surface | 458.543 K | 458.672 K | −0.129 K |
| fluid the wall exchanges with | 325.209 K | 325.338 K | −0.129 K |
| stream outlet | 347.824 K | 347.824 K | 0.000 K |
| power into the stream | 4000.000 W | 4000.000 W | 0.000 W |

**The interface residual is zero by construction, not by tolerance.** A stream
that warms as it passes is at neither its inlet nor its outlet temperature, so
using either at the wall puts the power out by roughly the fluid's rise. What
the wall is handed instead is the temperature that makes the two sides equal
identically — `T_f = T_node − qR`, so `(T_node − T_f)/R` is `q` again. Across
the whole range of flow and film the residual stays at rounding:

| flow (kg/s) | h (W/m²/K) | hot face (K) | surface (K) | outlet (K) | q (W) | residual |
|---:|---:|---:|---:|---:|---:|---:|
| 0.002 | 3000 | 1050.7 | 784.0 | 778.2 | 4000.0 | 2.3e-16 |
| 0.02 | 3000 | 725.2 | 458.5 | 347.8 | 4000.0 | 1.1e-16 |
| 0.2 | 3000 | 702.4 | 435.7 | 304.8 | 4000.0 | −5.5e-15 |
| 0.02 | 500 | 1390.8 | 1124.1 | 347.8 | 4000.0 | −4.5e-16 |
| 0.02 | 20000 | 616.1 | 349.4 | 347.8 | 4000.0 | 5.7e-16 |
| 0 | 3000 | 22853.6 | 22853.6 | 300.0 | 0.0 | 0 |

The last row is the limit worth stating: a stream that is not moving carries
nothing away, and the plate runs away, which is correct. The naive form
`hA(T_s − T_in)` would go on removing heat forever from a fluid that is not
going anywhere.

**Two defects this found.** The convective boundary treated the outermost cell
*centre* as the surface, leaving out the half-cell conduction resistance that
the held boundary beside it had always included. That is `q·∆x/(2kA)` — 13.3 K
on this plate at twenty cells, 26.7 K at ten — and it looks exactly like a
converged answer. And there was no way to read the wetted surface at all: the
nearest number to hand was `temperature_back`, which is the last cell centre
and not the surface. Both are fixed, and `wall_surface` is now its own
quantity.

The plate's peak converges at **first order**, not second: the outermost cell's
resistance to its own surface is the linear conduction across that half cell,
and the heat generated *inside* the half cell is not in it. 0.41 K at five
cells, 0.035 K at eighty, against a 425 K rise.

### A gap that follows the metal

A UO₂ pellet, r = 4.1 mm in twelve radial cells, cladding held at 560 K, an
80 µm cold helium gap with a 2 µm roughness floor, α = 1e-5 /K:

| power (W) | centre (K) | growth (µm) | gap (µm) | h_gap (W/m²/K) | peak hoop (MPa) |
|---:|---:|---:|---:|---:|---:|
| 50 | 702.4 | 4.60 | 75.40 | 1989 | 78.4 |
| 100 | 836.2 | 8.83 | 71.17 | 2108 | 156.8 |
| 200 | 1081.3 | 16.40 | 63.60 | 2358 | 313.6 |
| 300 | 1301.6 | 22.94 | 57.06 | 2629 | 470.4 |
| 400 | 1501.8 | 28.66 | 51.34 | 2922 | 627.2 |

These rows were re-made on 3 December 2026: the earlier ones conducted the
contact Fuel|Clad twice, once by the pellet's profile and once by the lumped
cladding's domain (core finding F-1).

The loop is worth having: against a conductance frozen at its cold value the
pellet runs 18.1 K cooler at 100 W, 101.6 K at 250 W and **235.5 K** at 400 W. A
fixed number cannot represent that in either direction.

The stress field is the classic one, and it is why fuel cracks radially: at
300 W the hoop stress is −268 MPa at the centre and +470 MPa at the rim, so a
crack starts on the outside and runs in. The radial stress is −268 MPa at the
centre and approaches zero at the free surface.

### Reactions where the body is hot

An Arrhenius rate is exponential in temperature, so a body solved as a profile
does not react at the rate its mean temperature gives. By Jensen's inequality
the real rate is always the larger, and how much larger is not a correction
factor — it depends on the activation energy and on how wide the spread is.
`chemistry.local_kinetics` evaluates the same rate law cell by cell and sums
it. Against a brute-force quadrature of the same parabolic profile, for a step
with A = 1e6 /s and Ea = 150 kJ/mol from a 400 K surface:

| centre-to-rim spread | exact ⟨k⟩/k(⟨T⟩) | 16 cells | 32 | 64 | 128 |
|---:|---:|---:|---:|---:|---:|
| 50 K | 2.251 | 2.244 | 2.249 | 2.251 | 2.251 |
| 200 K | 38.329 | 37.925 | 38.228 | 38.304 | 38.323 |
| 400 K | 150.282 | 147.962 | 149.697 | 150.135 | 150.245 |
| 600 K | 190.459 | 187.130 | 189.620 | 190.249 | 190.407 |
| 1000 K | 121.905 | 119.697 | 121.349 | 121.766 | 121.870 |

Converging at second order: the relative error at a 600 K spread is 1.75 % on
16 cells and 0.028 % on 128, quartering at each halving. A factor of 190 is not
an accuracy problem — a lumped model of that body is answering a different
question.

**Reaction enthalpy did not exist at all** before this: no reaction in the app
released or absorbed anything. `dH=` on a step states it in the chemical sign
convention (negative is exothermic), a reversible pair absorbs what it released
so an equilibrium sitting still makes no heat, and the local method puts the
heat in the cell that made it rather than spreading it through a body that is
not uniformly reacting. That is the runaway a lumped model cannot see: the rate
is exponential in temperature, so far more of the heat is made in the middle,
and putting it back in the middle raises the peak more than it raises the mean.

### What this does not establish

The thermoelasticity is elastic, one direction through the body, and with
constant properties across the range; past yield it keeps rising and the real
stress does not. The gap model is a gas conduction gap with a roughness floor —
no contact pressure, no solid-to-solid conduction once the surfaces meet, and
no fission-gas release changing what is in the gap. The film correlation is
Dittus–Boelter above Re 2300 with the laminar constant below it and a step
between them, single phase, with constant fluid properties. None of these has
been checked against an experiment or a reference code; what is checked is that
each reproduces the closed form it claims to implement.

The local chemistry integrates the rate over the temperature profile and no
further: the **composition stays uniform through the body**, so it describes
the regime where the reacting species mixes faster than heat spreads — a fluid
in a vessel with a gradient across it. A species that does not mix would
deplete where it is hot, and this would go on consuming it there. Per-cell
inventories are not built. `rate_ratio` is published partly so a run leaning
hard on that assumption is visible rather than implied. Material properties do
not follow the local composition either.

## What a review of stages 1 to 6 found, and what it changed

A review on 9 September 2026 reproduced seven defects in the stage-6 work and
named four capability boundaries. Every one of the seven was in code that
looked finished, and the shape repeats: a quantity computed twice inside one
participant and called an agreement; a default that could not tell absence
from zero; a closed form applied outside the geometry it was derived for;
magnitudes added where signs were needed; a diagnostic clamped to the side of
one it was expected to be on.

| | what it did | the number |
|---|---|---|
| a wetted area nobody owned | the stream exchanged over its own area, the wall over its face, and the residual reconstructed both from the stream | 6257 W left the wall, 3575 W reached the stream, residual reported 0 |
| a stopped pump kept cooling | a supplied zero read as "nothing supplied" | flow 0 in, 0.02 kg/s used |
| a lumped body cooled on paper | the film contributed `htc` that no lumped heat balance consumes | 7563 W reported carried away, dT/dt exactly 0 |
| a tube treated as a rod | the solid-cylinder integral leaves a traction on the bore | −53.0 → −55.3 → −55.5 MPa at 20/200/2000 cells — refinement converges *to* it |
| loads added as magnitudes | `abs(thermal) + abs(applied)` | +100 and −100 MPa both gave 224.99 MPa, field said 124.99 |
| profiles that would not say which way they ran | every profile stamped `axis="depth"` | a pellet's radial temperature refused by a consumer correctly requiring `r` |
| a ratio clamped at one | `max(ratio, …)` starting from 1.0 | true 0.98606, reported 1.0 |

Three were fixed by **generalising**, two by **refusing**, two by correcting
arithmetic.

**The hollow-body stress solutions.** The solid-cylinder and solid-sphere
integrals now carry the bore through, and the bore is released:

| cells | cylinder bore traction | sphere bore traction |
|---:|---:|---:|
| 20 | −2.556 MPa | −5.540 MPa |
| 200 | −0.276 MPa | −0.602 MPa |
| 2000 | −0.028 MPa | −0.061 MPa |

It now converges *to zero* rather than to −55 MPa. Setting the bore to zero
gives the solid forms back exactly — radial and hoop equal at the centre — so
this removed a restriction rather than adding one. A free-ended tube carries
no net axial force (1.2e-15 of what it carries), and a uniform hollow body is
unstressed to 4.6e-13 MPa.

**Signed load combination.** An applied stress is now added component by
component, with its sign, before any von Mises is taken — which needs a
direction, so `applied_direction` says (`axial`, `hoop`, `biaxial`, `all`).
The scalar is derived from the same field:

| direction | 0 | +100 MPa | −100 MPa |
|---|---:|---:|---:|
| axial | 115.73 | 186.99 | 166.83 |
| biaxial | 115.73 | 215.73 | 192.59 |
| all (hydrostatic) | 115.73 | 115.73 | 115.73 |

Tension and compression now differ, and a hydrostatic load leaves von Mises
**exactly** unchanged — which is what the invariant means, and what a
magnitude sum can never show. Scalar and field agree to nine places in every
case.

**The physical axis.** A cylindrical stack publishes `axis="r"` and reaches a
consumer configured along `r`; an axial one is still refused. A planar slab
stays honestly `"depth"` — a box's equivalent slab has no orientation in the
model — until `orientation` states one.

**The ratio, unclamped.** `A exp(-Ea/RT)` has `k'' = k·a·(a − 2T)/T⁴` with
`a = Ea/R`, so it is convex only below `T = Ea/2R`. With Ea = 150 kJ/mol that
boundary is 9020 K and every spread speeds the reaction up; with Ea = 1 kJ/mol
it is 60 K, and a 400–800 K spread gives a ratio of **0.983** — a body
reacting *slower* than its mean says. Every such case used to be reported as
exactly 1.0.

### What is refused rather than approximated

A wetted area the wall's boundary cannot exchange over is refused before the
run — partial wetting is not modelled — and reverse flow is refused rather
than turned around. A mechanics expansion coefficient or reference temperature
that differs from the gap's is refused: the two share `face_movement`, which
makes the arithmetic common and does *not* make the answers agree, so a study
setting them differently is describing one body growing two ways.

### What was said rather than fixed, and has since been fixed

Four capability boundaries were left standing when the seven defects were
closed, each reaching the study's own notes rather than living only in a
docstring. Three of them were the review's items D and E, and they are now
built — the sections below are their evidence. What remains of the fourth is
that `rate_ratio` still measures the temperature spread and nothing else: it
is not a test of whether a body is well mixed, because multiplying `A` by a
million makes the reaction a million times faster and leaves the ratio
untouched. `composition_spread` is the number that answers that question, and
it is made of the composition itself.

## Composition that varies inside a body

The review's item D. Until this, every body held one composition: a reaction
running in the hot middle of a pellet took its reactant out of a pot the cold
rim was also in, so the middle went on reacting long after the material where
it was reacting had run out. `species_field.cell_inventory` holds an amount per
species **per cell**, on the mesh `heat.stack_1d` already built;
`chemistry.cell_kinetics` consumes what is in front of it;
`species_field.transport_1d` moves material between cells; and
`material_state.local_mixture` lets the properties follow what each cell now
holds.

### Diffusion, against the analytic answer

A cosine is an eigenfunction of the diffusion operator on a closed slab, so its
amplitude decays exponentially at a rate the continuum equation fixes exactly,
and a cell-centred finite volume mesh has its own exact eigenvalue,
`(4D/Δx²)·sin²(πΔx/2L)`. A 20 mm slab at `D = 1e-7 m²/s` should decay at
`D(π/L)² = 2.4674011e-3 s⁻¹`:

| cells | measured rate (1/s) | vs the exact discrete value | vs the continuum value |
|---|---:|---:|---:|
| 10 | 2.44717716e-3 | 1.2e-6 | 8.196e-3 |
| 20 | 2.46233488e-3 | 1.2e-6 | 2.053e-3 |
| 40 | 2.46613602e-3 | 1.2e-6 | 5.127e-4 |
| 80 | 2.46708705e-3 | 1.2e-6 | 1.273e-4 |

The scheme sits on its own discrete eigenvalue to the integrator's tolerance
at every refinement, and converges on the continuum rate at second order —
the last column falls by a factor of 4.00 each time the mesh doubles.

### Conservation, which is an identity rather than a tolerance

Each interior face is evaluated once and the same number is taken out of one
neighbour and added to the other, so a closed body's inventory cannot move
because of transport. Measured on a reacting, diffusing 8-cell vessel:

- consumed **0.322756858985 mol**, produced **0.322756858985 mol**, difference
  **−2.2e-16** — one extent per reaction per cell, used for both the
  stoichiometry and the heat;
- a species taking no part in any reaction ends the run with what it started
  with, to twelve places;
- a stated boundary flux of 1e-6 mol/s/m² over 0.01 m² for 500 s delivers
  5.000000e-6 mol, in error by **1.6e-11** of itself;
- two stated outside concentrations give the exact linear steady profile
  (1950, 1850, … 50 mol/m³ at the cell centres of a 20-cell mesh) with a net
  boundary flux of **4.6e-18 mol/s**: what goes in comes out.

### Both ends of the mixing range

The body-wide inventory was never wrong so much as always at one end of a
range. A vessel heated to a 700 K spread, run for 300 s:

| transport | ethanol left (mol) | distance from the well-mixed answer | `composition_spread` |
|---|---:|---:|---:|
| none | 0.264116 | 2.03e-2 | 4.42 |
| D = 1e-8 | 0.263931 | 2.01e-2 | 4.39 |
| D = 1e-7 | 0.262442 | 1.87e-2 | 4.11 |
| D = 1e-6 | 0.254690 | 1.09e-2 | 2.30 |
| D = 1e-5 | 0.245909 | 2.12e-3 | 0.415 |
| D = 1e-4 | 0.244024 | 2.34e-4 | 0.0452 |
| well mixed (`chemistry.local_kinetics`) | 0.243789 | — | — |

Measured again after stage 5, which moved these rows by up to 0.4 % and nothing
else in this section. The vessel is a cylinder, and its cells now exchange
matter across the exact conductance of the shell between them - the operator
the heat has always used - where they used each face's area over the distance
between cell centres. The old code gave 0.254645, 0.245891 and 0.244022 mol in
the last three rows. The slabs above are planar, where the two are the same
arithmetic, and are unchanged to rounding.

Monotone, in both columns, onto the answer the body-wide inventory gives. That
is the check that matters: a model that could not reproduce the old one in the
old one's own regime would be a different model rather than a more general one.
At the other end, with no transport at all, a 1500 W run leaves **43 %** of the
reactant sitting in cells too cold to use it while the well-mixed inventory
consumes all of it.

### Refined three ways, because they fail three ways

The macro step is not a physics step — the integrator subdivides it
adaptively — so changing it must not change the answer, and it does not: the
same reacting, diffusing run at a 100 s macro step and at 10 s agree to
**6.5e-11 mol** of 0.2546. The mesh is a physics choice and the answer does
move with it, so what is asked there is that it settles:

| cells | ethanol left (mol) | change |
|---:|---:|---:|
| 6 | 0.254018079 | — |
| 12 | 0.255112140 | 1.09e-3 |
| 24 | 0.255400470 | 2.88e-4 |
| 48 | 0.255473499 | 7.30e-5 |

Each halving of the cell size cuts the change by about four. A depletion front
is a real feature of the solution and it needs resolving; that is a cost of
using this, not a defect in it.

### Properties that follow the mixture

A slab converting a reactant into a product that conducts ten times better:
the body's conductivity rises from **15.00 to 19.22 W/m/K**, the multipliers
running 1.92 in the fully converted cells down to 1.00 in the untouched ones;
the peak temperature falls from **800.0 K to 772.8 K**; and less reactant is
consumed, because the cooler body reacts more slowly. With every species given
the same conductivity the multipliers are exactly one and the answer is the
old one to nine places, which is the property worth having.

The two mixture laws are the Wiener forms — parallel above, series below —
with **mole** fractions where Wiener uses volume fractions. That is the bounds'
arithmetic and not their guarantee: it is exact only where the species take up
the same room per mole, and the documentation says so rather than claiming a
bracket the app cannot supply without molar volumes. What does survive is the
ordering and the pure limits. Every species needs a value, because this treats
what the inventory holds as what the material *is*. Density, stiffness and
expansion do not follow composition, so the closed-form gradient-stress solver
beside it is still solving a constant-property problem; that restriction is
retained explicitly rather than quietly violated.

### Energy, where it has nowhere to go

The check the review asked for twice — "integrated reaction heat matches
reaction extent", and "correct constant-property limits". An insulated closed
body with an exothermic step running in it has one invariant: total enthalpy,
sensible plus the heat of formation carried by whatever has been made. Nothing
can enter or leave, so this is an identity rather than a tolerance.

- **constant properties: 1.6e-16** of itself, over a run that converts 2.7 mol;
- **with a heat capacity that follows the composition: 1.1e-7**, the
  integrator's own tolerance.

The second number found a real inconsistency. A molar `cp` table says how the
heat capacity *changes* with composition; the body's own material says how big
it is, and everything in `material_state.local_mixture` is a ratio for exactly
that reason. Kirchhoff's law — carrying the reaction enthalpy from its
reference temperature to the cell's — has to be measured in the same units, so
it is scaled by the same ratio. The scale is 0.71 to 1.73 across the cells of
the test body, and without it the adiabatic body drifts **2343 J in 370 kJ,
0.63%**, while every species and every stoichiometric invariant still balances
exactly. That is the kind of error that survives every conservation check made
of *material* and is only visible in one made of *energy*.

### The two diagnostics measure different things

The review's own test, run as it asked: multiply the pre-exponential factor by
a hundred and hold the temperature profile fixed (`dH = 0`, so the chemistry
cannot move it).

| | A = 1e6 | A = 1e8 |
|---|---:|---:|
| `rate_ratio` | 36.234576752733 | 36.234576610514 |
| ethanol left (mol) | 0.264116 | 0.139154 |
| `composition_spread` | 4.42 | 2.33 |

`rate_ratio` does not move — eight identical figures — while the body consumes
nearly twice as much. That is the design gap: it is made of rate constants, and
`A` cancels out of a ratio of them.

`composition_spread` does move, and the direction is worth stating because it
is not the obvious one. It **falls**, because past a point the cold cells
deplete too and a body that has burned out everywhere is uniform again. It
answers "how unevenly is this body's material sitting now", which is the
question; read as "how much worse is this getting" it would be `rate_ratio`'s
mistake wearing different clothes. Both the number and that limit are pinned.

### Temperature and composition act separately

Two multipliers on one constant, and the failure worth guarding against is the
second quietly absorbing the first. The face conductivity is checked cell by
cell to be exactly `k_of_T(T_face)` times the harmonic mean of the two cells'
mixture multipliers, **to twelve places**, on a body caught part way through
its conversion so those multipliers are both away from one (1.08) and
different from each other. At the other limit a table with equal values per
species gives a composition multiplier of exactly one, and the whole study
then reproduces one with no material domain at all — the temperature law
acting alone, unchanged.

### All of it at once

Each piece above was checked on its own, which is how a defect is found and
not how a model is qualified. One wall does all of it: 9 kW into a 20 mm
plate, cooled by a 0.02 kg/s stream on its back face, with 40 % ethanol
decomposing exothermically cell by cell, diffusing between cells, changing the
conductivity as it goes, and stressed by the profile it is left with.

| | |
|---|---:|
| peak temperature | 931.90 K |
| coolant outlet | 407.72 K |
| power across the wetted face | 9009.71 W |
| **interface residual** | **0.000e+00 W** |
| conductivity, from 15.00 | 34.53 W/m/K |
| `composition_spread` | 4.59 |
| peak von Mises | 184.66 MPa |
| ethanol consumed / product made | 2.49197282652 / 2.49197282652 mol |
| difference | 8.9e-16 mol |

The interface is still an identity with everything else running beside it,
the species accounting still closes to rounding, and the whole thing —
temperature, composition in every cell, properties and stress — restarts from
a saved record to 1e-6 of itself. That is the check the single-physics files
cannot make: an identity does not stop being one because something else is
running, but nothing establishes that except running them together.

## Contact, past first touch

The review's item E. A gap that followed free expansion stopped at a numerical
floor, and past that there was no contact pressure, no solid-to-solid
conduction and no change to the stress. `contact.elastic_1d` solves the
interference fit instead: the two bodies press on each other exactly hard
enough to fit, which for these shapes is a closed form.

**The pressure.** For a solid pellet of radius `b` in a tube out to `c`,
`δ = p·b·[((c²+b²)/(c²−b²) + ν_out)/E_out + ((b²+a²)/(b²−a²) − ν_in)/E_in]`.
Checked against an independent evaluation of that expression, fed the same
interference the model is working from: at 1000 W the pellet overlaps its
cladding by **8.958 µm** and both give **27.536518 MPa**, agreeing to twelve
figures. It is exactly zero before the surfaces meet, and comes up from zero
continuously through first touch rather than appearing at a finite value.

**The stress.** The traction is added component by component, before any von
Mises. A solid pellet under external pressure gains a uniform `−p` in both
radial and hoop — checked cell by cell to 1 Pa — and the cladding gains the
Lamé field of an internal pressure, `σ_r = pb²/(c²−b²)·(1 − c²/r²)` and
`σ_θ = pb²/(c²−b²)·(1 + c²/r²)`, also cell by cell. At the bore that is
**188.5 MPa** of hoop tension for 27.5 MPa of contact, and it is zero at the
cladding's free outer surface. Before the gap closes, a model with a contact
method gives the same numbers to nine places as one without.

**The conduction.** Cooper–Mikic–Yovanovich, `1.25·k·(m/σ)·(P/H)^0.95` with
`k` the harmonic mean conductivity, added *in parallel* with the gas rather
than replacing it — so at low pressure the gas is still most of the answer.
A harder surface conducts less, and the pellet runs cooler than the same run
with the floor and no contact.

**Unloading.** There is no history to keep - the pressure is a function of
how far past each other the two bodies have grown and of nothing else - so
what is checked is that nothing has quietly acquired one. Two independently
built models, one that has only ever been cool and one that has only ever been
far hotter, are handed the *same* state vector and asked what the bodies are
pressing with: the answers are equal to the last bit. End to end, taking the
power off reopens the gap, `gap_closed` goes back to 0 and the pressure to
exactly zero.

**And the caveats change with it.** The note saying nothing happens past first
touch is not printed when something is solving what happens past first touch;
what is printed instead says there is no plasticity, no friction and no
history, so a pressure past either body's yield is one this keeps computing
and the metal does not, and unloading retraces loading exactly.

## Fields from the solvers, and the numbers named from them

Stage 4. Each bridge used to reduce its solver's answer to one number on
the way out; now it hands back the field, and a study names the number. Three
checks establish that the fields are where they say and that the named numbers
are the ones asked for, each against something other than itself.

**CalculiX, against Lamé** (`tests/check_calculix_field.py`). A quarter of a
thick-walled tube under 100 MPa of internal pressure, bore 20 mm, outside 40 mm,
53,180 linear tetrahedra. With free ends Lamé's solution is exact in three
dimensions, so every node has an exact answer.

| | Field | Lamé |
|---|---|---|
| `"reduce": "max"` | 237.291 MPa | 233.333 MPa at the bore, +1.70 % |
| `"reduce": "probe(...)"`, mid-wall | 107.364 MPa | 107.917 MPa, -0.51 % |
| `"reduce": "surface_mean(INNER)"` | 222.434 MPa | 233.333 MPa, -4.67 % |
| von Mises, volume mean | | within 0.25 % |
| displacement, every node | | within 0.49 % |

The probe is preCICE's linear interpolation inside the tetrahedron, and equals
the check's own recomputation to 3.4e-13. The bore's 4.67 % is a property of
the nodal field, not of the reduction: a node's stress is the average of its
tetrahedra's, and every tetrahedron around a bore node lies further out. Linear
tetrahedra and nodal averaging are the case's discretisation, not a claim about
any other part.

**OpenFOAM, against Couette flow** (`tests/check_openfoam_couette.py`). The
outlet patch's 40 face fluxes sum to the exact flow to 2.7e-13, and the
velocity through each face is the linear profile at its own height to 8e-13.

**OpenMC, against its own statepoint** (`tests/check_openmc_fields.py`). A flux
and a power density on the pin's 1,280-bin mesh average by volume to the cell
tallies' numbers to 1e-9. The pin's heating carries the deviation of the tally
over the whole pin, 0.0722 W - where the quadrature sum of its bins, which the
bridge used to report, said 0.0783 W, and the bound is 0.214 W. A temperature
on 3,973 tetrahedra reaches the segmented pin's eight cells as their means by
volume, recomputed to rounding and within 0.21 K of a linear field's exact
slice means. None of it is a statement about the transport's accuracy: the
settings are cut down, and what is checked is arithmetic on what OpenMC wrote.

## One finite-element backend

Stage 5. `heat.stack_1d`, `species_field.transport_1d` and
`joule_heating.spatial_1d` each discretised the same operator by hand; they are
now one operator, `g4fem`, assembled by scikit-fem. Four things were checked.

**The stack is the discretisation it replaced** (`tests/test_fem_backend.py`,
section 1). A stack's elements run between cell centres in the coordinate where
a shell's steady conduction is a straight line - depth, ln r, -1/r - so a linear
element's stiffness is the exact conductance of the shell between two radii.
Against the closed forms, for slabs, solid and hollow cylinders and spheres:
every conductance and half cell to 1e-13, every cell volume to 1e-14. A film in
series with the half cell, a stated flux arriving whole, and one conductivity
being one per element to the bit, are each held.

**The domains' numbers are what they were** (`tests/domain_snapshot.py`,
against a clean export of the code before). Twenty-one cases built by the
domains' own tests, each compared in every final signal and every recorded
field against the largest that signal reached: eighteen agree to rounding - at
most 1.3e-13 in any heat case and 3.0e-12 in a slab whose conductivity follows
its composition - with every accepted and rejected step count the same. The
three that moved are the two results below, which were wrong before.

**Two old answers were wrong on a curved body.** A current through a tube's
wall is a series of shells, and each shell's resistance was divided by a height
taken at that shell's own outer radius rather than the body's: on a tube from 4
to 9 mm, 40 mm tall, at 0.05 Ohm m, the old resistance was 0.116 Ohm against
`rho ln(r_o/r_i) / (2 pi H)` = 0.161, 28 % low. The backend's is the logarithm
to 1e-12. And matter crossing a curved body was carried by each face's area over
the distance between cell centres, a second-order approximation where the heat
beside it used the exact shell: a steady flux through an eight-cell tube wall
was 0.20 % off the logarithm, and is now within 1e-6. Both tests fail on the old
code. The mixing-range table under *Composition that varies inside a body* was
measured on a cylinder, and is measured again.

**The same operator in three dimensions** (sections 3 and
`tests/check_fem_calculix.py`). On linear tetrahedra a linear field is in the
element space, so a held slab is a straight line at every vertex to 2.8e-12 K,
its heat `kA dT/L` to 3.7e-14 and its resistance `rho L/A` to 2.9e-15. A quarter
tube's radial conduction converges on the logarithm at second order when every
direction is refined - RMS error 0.46 K then 0.12 K across 400 K, heat 0.72 %
then 0.18 %; refining it while holding the axial count stretched the elements
and the largest error fell by only 1.8 per halving. A slab heated through and
cooled by a film, integrated by the app's own `ros2`, settles within 1.9e-3 of
its rise of `T_f + qL/h + q(L^2 - x^2)/2k`, and the film carries away what is
made to 3.4e-10. And on one gmsh mesh of a tube, 23,545 elements, CalculiX and
`g4fem` agree at every node to the seven figures CalculiX prints - 5.0e-5 K at
700 K - held, heated evenly and heated node by node.

**A saved study, through the same operator** (`tests/check_fem_study.py`).
`meshfem`'s `backend` option runs the app's own backend on the mesh it builds
from a study's geometry, so a saved file reaches it: the pellet of
`examples/engines/meshfem_fem_study.json`, 1,116 nodes on 4,665 tetrahedra,
held at its rim and heated at 250 W. Against the closed form for a solid
cylinder with uniform generation, `T(r) = T_s + q'''(R^2 - r^2)/4k`: the
hottest node +0.54 %, the mean by volume -0.39 %, and no node further than
2.4 % of the 526 K rise. Its heat balance is 1.1e-16, which for this solve is
an identity - the operator's rows sum to zero - rather than a measure of a
solver's residual, and the log says so. Where CalculiX is installed, the same
study through it agrees at every node to 5.0e-4 K.

**What a review of this stage found** (`problems_stage5.md`), both at the
boundary of a solid and both now pinned in section 5 of
`tests/test_fem_backend.py`. A held face reported only the heat that reached a
free state, so a body one element thick - every vertex on a face - reported
nothing crossing either face while 300 W ran through it; a face's flow is its
reaction now, the whole row of the operator at each of its nodes, and the
review's cube reads +300 W and -300 W with its dissipation equal to that flow
times the drop. And two faces meeting at a node held it at whichever value was
named last, which moved an interior vertex of a sheared box by 21 K when the
faces were listed the other way round; that is refused now, by name, checked at
every call.

**What a second review found** (`problems_stage5_review2.md`), pinned in section
6 of the same file. The review reproduced the done-when to the digit on clean
exports, and found the boundary contract kept by one backend and not the other:
CalculiX, given two held faces meeting at 600 K and 300 K, held the shared
nodes at whichever face's name sorted last - 449.710 K at the centre one way,
450.000 K with a face renamed. Both backends now refuse that, or hold every
shared node at the face a stated `edge_precedence` puts first; on a tube whose
end is held at 450 K where it meets a 700 K bore and a 300 K skin, the two then
agree to 1.6e-8 K beyond CalculiX's printed figures. A steady solve with
nothing fixing a body's level returned -6.3e15 K without complaint; it is
refused now before solving, and a system singular only to rounding is caught
after, by its own residual. The heat through two held faces meeting at an edge
no longer depends on which was named first: a shared node's reaction is split
by each face's area there, and a mesh's mirror image reports the mirrored flows
exactly - the first-named rule moved 0.3 % of the heat between the two faces of
a cube. A point no element uses, and a negative or non-finite coefficient, are
refused in words.

What this does not establish: that the 3-D backend is right for anything but
conduction-type operators on linear tetrahedra, or for a body a study describes
in any way but a primitive shape - a CAD part with painted faces is stage 6.
The agreement with CalculiX is two solutions of one linear system, not two
independent discretisations; what makes it a check of the backend is that
nothing in the backend was written from CalculiX, and the closed forms above
hold it independently.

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
- Re-run again after stages 1 and 2: 27 groups, adding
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
- After the stages 1-6 review and its seven fixes: **34 groups**, adding
  `review_stage6` (46 checks). Every group passes.
- After stage 6: **33 groups**, adding `thermomechanics` (45 checks on
  gradient stress, gap feedback and the interface balance) and
  `local_chemistry` (28 checks on the rate integral, reaction heat and where
  it lands). The convective boundary fix it found moves every model with a
  `convective` face, so the scenarios were re-run in full.
- After the stages 1-5 review and its seven fixes: **31 groups**, adding
  `review_stage5` (42 checks). Every group passes, `method_contracts`
  included - the capability-advertisement failure that had been open through
  this work was one of the seven.
- After the review's items D and E - composition inside a body, and contact
  past first touch: **36 groups**, adding `local_composition` (62 checks on
  the inventory's shape, local depletion, conservative transport against its
  analytic answer, the two mixing limits, composition-dependent properties,
  refinement in three separate directions, restart, and one wall doing all of
  it at once) and `contact` (26 checks on the interference pressure against
  its closed form, the traction reaching both stress fields cell by cell, the
  conductance correlation, and what is refused). Every group passes:
  **619 unittest checks over 36 groups**, alongside 157 checks over 26 study
  files, 54 across 14 engine examples and 103 on the autofill guard. The 21
  scenarios and their 147 checks pass in 454 s - none of this work moved a
  scenario's verdict, which is what an opt-in capability should do.
- The expensive native cases were not all re-run; their earlier results stand
  as earlier results and must not be read as fresh verification here.

Run from the repository root with Python and the project's dependencies:

```powershell
$env:PYTHONPATH=(Get-Location).Path
python tests/run_all.py
python scenarios/run_all.py
python tests/check_geant4_transport.py tests/transport_validation
python tests/check_stateful_restart.py
python tests/check_cooled_component.py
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
- A composition that varies inside a body varies along **one** direction: the
  cells the heat method already made, in the shape that method is solving. The
  transport is Fick's law with a stated diffusivity, which is the dilute
  limit - a concentrated mixture where the species interact needs a mixture
  law this does not have - and the flow term is a stated velocity rather than
  a solved field, since a stream's mass flow rate does not determine a
  velocity inside a body. A depletion front is only as resolved as the mesh
  under it: the reaction extent is a midpoint value for a whole cell, and a
  front thinner than one cell is smeared over one. Mesh refinement is
  therefore part of using it, not an optional check.
- Composition changes conductivity and heat capacity and nothing else. Density,
  stiffness and expansion stay the body's own, which is why the closed-form
  gradient stress remains a constant-property solution - it is exact for one,
  and there is no version of it that is exact for a body whose stiffness
  varies with depth. The mixture laws offered are the Wiener forms with mole
  fractions in place of volume fractions - a true bracket only where the
  species take up the same room per mole - and not a microstructure model.
  Where two components differ by a factor of ten so do the two answers.
- Contact is elastic and conforming. There is no plasticity, so a pressure
  past either body's yield is one this keeps computing and the metal does not;
  no friction, so nothing resists sliding; and no history, so unloading
  retraces loading exactly. The conductance correlation is for conforming
  rough surfaces, and partial or tilted contact is outside it.
- An inventory per cell multiplies the state vector by the number of cells,
  and the implicit integrator still assembles a **dense** Jacobian and solves
  it densely (`g4system._jacobian`, `_integrate_ros2`). Correctness came
  first, and what that costs was measured rather than guessed - a 300 s
  reacting, diffusing vessel with three species:

  | cells | states | seconds | vs 4 cells |
  |---:|---:|---:|---|
  | 4 | 16 | 1.20 | — |
  | 8 | 32 | 2.14 | 2.0× states, 1.8× time |
  | 16 | 64 | 5.40 | 4.0× states, 4.5× time |
  | 24 | 96 | 10.25 | 6.0× states, 8.5× time |
  | 32 | 128 | 17.37 | 8.0× states, 14.4× time |

  Eight times the states for fourteen times the time - superlinear and not yet
  cubic, because at these sizes the step count and the Jacobian rebuilds cost
  more than the solves do. Memory is not the constraint: peak allocation over
  the same runs goes 0.29, 0.25, 0.60, 1.88 MiB for 16 to 128 states, which is
  the dense Jacobian growing as the square of a small number. Time is. That is the range these were verified in: 8 to 48
  cells with 2 to 3 species. A study an order of magnitude larger will meet
  the dense solve properly and needs sparse assembly first; nothing here
  establishes a supported problem size beyond what was measured.
- Application-specific experimental benchmarks and published reference cases
  remain necessary before using results as scientific evidence.
