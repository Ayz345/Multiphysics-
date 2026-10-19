# Native solver integrations

Six native bridges are implemented in `g4native.py`: Cantera, OpenMC,
CalculiX (`fem`), OpenFOAM (`cfd`), pycalphad (`thermo`) and `meshfem`. They
prepare native input, invoke the solver and read native output; they do not
require a user-written JSON wrapper. The existing generic command/table/formula
overrides remain compatible.

Implementation is not the same as installation or physical validation. All six
are installed on this machine and all six have been run for real. Five are
handed a case somebody wrote; `meshfem` is the one that builds its own from
the app's geometry, which is why it appears separately below.

| bridge | installed here | real solver run | checked against |
|---|---|---|---|
| Cantera | 3.2.0, `.venv-engines` | yes | its own ReactorNet, and an analytical rate |
| CalculiX (`fem`) | 2.23, `tools/solvers` | yes | the uniform elastic/thermal solution |
| pycalphad (`thermo`) | 0.11.2, `.venv-engines` | yes | the lever rule, and two SGTE melting points |
| OpenMC | 0.16.0, WSL Ubuntu 24.04 | yes | the Godiva criticality benchmark |
| OpenFOAM (`cfd`) | 2506, WSL Ubuntu 24.04 | yes | the exact Couette solution |
| `meshfem` | gmsh 4.15.2 + CalculiX 2.23 | yes | the heated-cylinder profile, and a 1-D solve of the same body |

Serpent is not implemented. "Verified" above means the bridge drives the solver
and reports its answer without distorting it — never that a given case is a
validated model of anything you intend to build.

## Adding a bridge

One class and one solve function. A subclass of `NativeAdapter` joins the
registry by existing - `__init_subclass__` records it under its `ID` and any
`ALIASES` - and everything the shared code needs is declared on the class
rather than tested by name:

| | |
|---|---|
| `REQUIRED` | connection keys that must be set before it will run |
| `REFERENCE` | keys naming a file: resolved relative to the connection JSON, mounted read-only under a container runtime |
| `OPTIONAL_REFERENCE` | reference keys that may instead name something the solver ships with, as Cantera's mechanisms do |
| `EXECUTABLE` | the program it invokes, when it invokes one |
| `REFERENCE_CASE` | it is tied to a supplied mesh or model, so `fixed_geometry` is required and geometry drift is refused |
| `TRACKS_DENSITY` | it rebuilds its materials from the live density instead of refusing when that density moves |
| `PRODUCES_PREFIXES` | families of output named for something it cannot know in advance, such as `mole_rate.` per species |
| `check()` | anything genuinely its own, such as OpenFOAM's list of utilities |

`@solver(TheAdapter)` on the worker function attaches it; `main` dispatches
through the registry, so a bridge with no solver fails at import rather than at
run. `g4engine.make_adapter` and the compiler ask the registry too, and no
module keeps a second list of engine names.

### Saying what produced the answer

A solve function may return a `provenance` object of strings beside its
`values`, and every bridge here does:

```json
"provenance": {"solver": "OpenMC 0.16.0",
               "nuclear data": "/opt/nucdata/hdf5/cross_sections.xml",
               "seed": "1", "ran in": "wsl"}
```

It is collected per engine and carried out of the run on `Result.provenance`,
and named in the result's messages. Separate from `log`, which is prose meant
to be read once: this is meant to be compared with the next run, because a
number without the version of the code that made it is not a reproducible
result whatever else it is.

The data library belongs in it as much as the code version, and is easier to
get wrong. The same OpenMC model against ENDF/B-VII.1 and ENDF/B-VIII.0 gives
two different eigenvalues, both correct for what they read, and nothing in the
answer says which one it read.

What a bridge records it must have been *told by the solver*, not by the
connection. `version_in` scans the solver's own banner, and a solver that says
nothing about itself is recorded as having said nothing - which is a worse
provenance record than a version and a much better one than a guess.

Both halves of what an engine produces are checked against each other.
`tests/test_native_engines.py` requires that everything an adapter really
computes is offered by some usage mode in `g4catalog` - otherwise no study can
ask for it - and that a quantity the catalogue offers but no adapter supplies
is only advertised while no buildable method asks that engine for it. Two
copies of this fact had already drifted apart before the check existed: the
OpenFOAM bridge has read a mean gauge pressure since it was written and its own
example connection demonstrates it, but no usage mode offered `pressure`, so it
was unreachable from the app.

## Use from the app

Launch `launch_with_engines.ps1` to use the project-local Cantera environment.
Open `examples/engines/cantera_study.json` in the System workspace for a runnable
isothermal analytical example. Its mechanism path assumes the app is launched
from the project directory, as that launcher does.
To reproduce that environment elsewhere:

```powershell
python -m venv .venv-engines
.venv-engines/Scripts/python.exe -m pip install -r requirements-engines.txt
```

For external engines, open the System model's method review, double-click an
engine and choose its **Solver connection JSON**. Settings survive study saves.
Paths for `case`, `model`, `mechanism` (when a local file) and `cross_sections`
are resolved relative to that JSON file. Path-like `python`, `executable` and
`docker` values are also relative to it (container executables remain Linux paths).
An optional `python` setting chooses
the interpreter that has the solver's Python package installed. Explicit
parameters on the study override the connection file.

An engine is still selected by the study's required outputs and methods; the
connection picker configures that engine. For scripted studies, for example:

```python
study.engine_uses.append(g4study.EngineUse(
    "fem", usage="per_step", produces=["stress_vm", "displacement"],
    params={"config": "/absolute/path/examples/engines/calculix.json"}))
```

`where` in the connection JSON selects body names. They must match the study.
`needs` declares additional input quantities for compiler wiring. Cantera,
OpenMC and CalculiX request temperature by default. Missing required connections
fail compilation. A region's initial temperature is an explicit fallback when
no solver supplies temperature.

Each external invocation writes an isolated directory under `workdir` (default
`engine_runs`). It retains `request.json`, `response.json`, worker/solver logs
and native outputs for inspection. Executables use argument arrays without a
shell. Nonzero exits, missing results, nonfinite numbers and incomplete requested
outputs fail; previous run files are never reused as new results.

## What a meshed solve leaves behind

`meshfem` answers with the temperature at every node of the mesh it solved on,
and with that field binned into one profile along one direction for a reader
that takes cells along a line. The number beside them is the field's mean by
volume, made by the app from the field (roadmap stage 4), and the profile is
held to it. The solve's files are kept rather than discarded with the working
folder too:

```
<artifacts>/Fuel_temperature.vtk     every node, every tetrahedron
```

Legacy ASCII VTK, written without a library, opens in ParaView or VisIt. The
run log also records the true nodal range and where the peak sits, in metres -
a hot spot between two cells of the reduced profile is one the profile cannot
report. A node the solver did not report is written `nan`, never zero.

The folder is the one named in the run log as `meshfem artifacts: ...`.

## Temperature back into the transport

A connection may name a body's transport cells, in order along its axis:

```json
"regions": {"Fuel": {
    "material_id": 1, "nuclides": {...},
    "cells": [100, 101, 102, 103, 104, 105, 106, 107],
    "tallies":  {"neutron_flux": 1, "heat_source": 2},
    "profiles": {"heat_source": 2, "neutron_flux": 1}}}
```

With `cells` present, an incoming temperature profile is remapped onto them and
each cell is held at its own value - which is what lets a power profile close
the loop rather than merely come out of it. The model needs
`settings.temperature = {"method": "interpolation"}` for the transport to use
values between the library's tabulated ones;
`examples/engines/make_segmented_case.py` writes such a model.

A temperature may also arrive **on a mesh** - the nodal field meshfem solved,
say. OpenMC holds cells rather than a mesh, so it takes the field as it arrives
(`Adapter.mesh_as_given`) and no map is named: a wire into it that names one is
refused. Each named cell takes the field's mean by volume over the part of the
mesh inside it, and which cell a part is in is OpenMC's own geometry's answer
for that mesh cell's centre - not a node's, because a node on the fuel's
surface is in no cell by OpenMC's half-space rule. The region says where the
body's centre is in the model:

```json
"regions": {"Fuel": {"cells": [100, 101, ...], "origin": [0.0, 0.0, 0.0], ...}}
```

A named cell holding no part of the mesh is refused, and the log says how much
of the mesh lay in none of them. Where a profile arrives beside the mesh field,
the mesh field is used and the log says so. `tests/check_openmc_fields.py`
sends a linear field on 3,973 tetrahedra and finds the eight cells OpenMC ran
at its slice means, recomputed from the field to rounding, and runs a study
that carries CalculiX's solved field into those cells.

Naming the cells also lets a `profiles` tally be filtered by `CellFilter` over
exactly those cells, which is a better partition than a mesh laid over them:
the bins are the volumes the physics was solved in. The bins must be the
declared cells in that order, or the profile and the temperatures written back
would be different shapes of the same body.

`tests/check_coupled_transport.py` runs the loop and is described in
[Scientific validation](SCIENTIFIC_VALIDATION.md).

## Ready-made studies

Every verified case above also exists as a saved study, so it can be opened in
**System model** and run rather than reached only through a check script.
`examples/engines/make_studies.py` writes them and verifies that each one
reopens, compiles and describes the same body its connection does:

| Study | What it runs | Needs |
|---|---|---|
| `godiva_study.json` | Bare HEU sphere eigenvalue, against HEU-MET-FAST-001 | OpenMC + Linux runtime |
| `pincell_study.json` | LEU pin cell eigenvalue and Doppler coefficient | OpenMC + Linux runtime |
| `pincell_burn_study.json` | Five days of burnup at 250 W, post mode | OpenMC + depletion chain |
| `decay_study.json` | Caesium-137 over ten years, closed form | OpenMC + depletion chain |
| `krusty_study.json` | KRUSTY's core, platen closed, eigenvalue in the app's own geometry; built untuned from three open papers (`examples/engines/krusty/PROVENANCE.md`) | OpenMC + Linux runtime + the KRUSTY library (`hdf5_krusty`) |
| `couette_study.json` | Shear flow against its exact solution | OpenFOAM + Linux runtime |
| `calphad_study.json` | Al-Zn melt fraction at equilibrium | pycalphad |
| `calculix_study.json` | Elastic thermal cube | CalculiX |
| `cantera_study.json` | Isothermal gas kinetics | Cantera |
| `coupled_study.json` | Power against temperature as a feedback loop | nothing |
| `gradient_study.json` | A power shape crossing to an engine that re-cells it | nothing |
| `pellet_study.json` | A pellet solved as a cylinder, heated where the power is | nothing |
| `fuelrod_study.json` | Pellet, gas gap and cladding in contact | nothing |
| `meshfem_study.json` | The same pellet meshed in 3D and solved by CalculiX | gmsh + CalculiX |

The last four run anywhere with nothing installed. `coupled_study.json` is the
shortest demonstration of iterated coupling below; `fuelrod_study.json` is the
one to open to see contacts, and it sits within about a kelvin of the
series-resistance formula for a fuel rod.

Compiling a study and running it are separate questions and the app now keeps
them apart. A study that is wired correctly but whose solver is not installed
here reports **"The study is sound. This machine is missing what it needs to
run"** rather than being listed among wiring mistakes — install the solver, do
not edit the study. `tests/test_example_studies.py` asserts the wiring of every
example on any machine and merely reports what is installed.

## Engines that need each other's answers

Power depends on temperature and temperature depends on power. Neither engine
can go first, and calling one and then the other once is not a coupled answer —
it is the first step of an iteration, stopped early and reported as a result.

The default coupling is `explicit`: each engine is called once per macro step
in dependency order, and a genuine cycle is **refused**, naming the engines in
it. A dependency that passes through a continuous physical state is not a
cycle, because a state's value at time *t* does not depend on its input at time
*t*; that is why putting a real thermal mass between two engines has always
worked.

Setting the study's coupling to `picard` solves the cycle instead:

```python
study.schedule.update(coupling="picard", coupling_tol=1e-8,
                      coupling_iters=50, coupling_relax=1.0)
```

or tick **Solve engine feedback loops by iteration** under NUMERICAL ACCURACY.
The macro step is then repeated — Gauss-Seidel over the engines in the loop,
each re-asked with the best values its neighbours have produced — until no
exchanged value moves by more than `coupling_tol` relative. What it converged
to is reported with the result:

```
Coupling converged: at worst 14 sweeps in one macro step, leaving a
relative residual of 1.45e-13 against a tolerance of 1e-12.
```

Four things worth knowing before using it.

**It costs what it says.** Every engine in the loop runs once per sweep. A
transport run that takes four minutes and needs six sweeps takes twenty-four.
Engines outside the loop are still called once, and an engine that merely reads
a loop's answer is not dragged into the iteration.

**Only an engine that can be asked twice may be iterated.** Repeating a call
is only a re-solve for a bridge that rebuilds its case from the request — which
every native bridge does, since each invocation copies the reference case into
a fresh directory and starts from time zero. An engine that carries state
forward would treat the sweeps as successive steps and answer, plausibly, for
the wrong span of time. Those are refused before the run starts, by name. A
`command` engine declares `"repeatable": true` in its connection to opt in; the
default is no.

**Relaxation changes how it gets there, never where it arrives.** A loop that
oscillates apart under `coupling_relax = 1.0` will often converge at 0.35, to
the same fixed point. Above 1.0 over-relaxes a loop that converges too slowly.

**A loop that will not converge stops the run.** It does not report the last
guess. The message names the value still moving, by how much, and against what
tolerance. One case deserves singling out: a Monte Carlo engine's answer varies
by its own statistical uncertainty between identical calls, so a coupling
tolerance tighter than that noise can never be met and the loop will exhaust
its sweeps. That is a real limit of coupling to a stochastic solver, not a bug
— raise the tolerance above the noise, or the particle count above the
tolerance.

`tests/test_implicit_coupling.py` checks this against closed-form fixed points
rather than against another run of the same code, including the case that says
why it matters: a neutronics/thermal loop whose converged power is 90.909 W
where a single explicit pass gives 100 W.

### Closing the step on itself

Two engines agreeing with each other is one thing; agreeing with the state the
step actually reaches is another. By default an engine is asked at the *start*
of a macro step and its answer is held across it, so over the step everything
it was told has moved on and its answer describes where the step began. That
is a lag of one step, and it does not announce itself: the curve is smooth,
the residuals are small, and it is simply late.

`coupling_time = "end"` — the second tickbox, **Close each step on itself** —
re-solves the step instead. The engines are asked about the state the step is
currently believed to reach, the step is re-integrated from its own beginning,
and that repeats until the two agree.

The difference is stability, not just digits. For `dT/dt = -a·T` driven by an
engine, holding the answer across a step of length *h* gives `T ← T(1 - a·h)`,
which flies apart once `a·h > 2`. Closing the step gives `T ← T/(1 + a·h)`,
stable at any step. At `a·h = 5` the first reaches 256 after four steps while
the second decays properly; both are first order, and only one of them is
usable there. The regression checks that error halving as the step halves.

It applies to every engine, not only the ones in a loop, so **every** engine
must be `repeatable()` — and it multiplies their cost by the sweep count.
Relaxation applies to the state guess here, which is what makes an undamped
stiff loop settle. Reach for it when a coupled run oscillates at a step size
that ought to be fine; reach for a shorter `dt` first if you simply want
accuracy, since that is the setting this one is really about.

## A body that is not one number

Everything two engines exchanged used to be a single value per body. A body
with one temperature has no hot spot, and averaging one away is not a
modelling choice anybody made deliberately.

A **field** is one direction through one body, in the body's own normalised
coordinate from 0 to 1, divided into cells that need not be equal. It is
deliberately not a mesh: one line through a body, not an unstructured grid,
and conjugate heat transfer between two CAD meshes remains out of reach.

It rides alongside the scalar rather than replacing it. The body's port keeps
carrying one number, so an engine that knows nothing about fields loses
nothing — it simply gets the same answer at lower resolution.

```json
{"protocol": "g4exchange/1",
 "fields": {"heat_source": {"Fuel": {
     "edges": [0, 0.25, 0.5, 0.75, 1.0],
     "values": [0.84, 2.32, 2.32, 0.83],
     "kind": "total"}}}}
```

`kind` has no default, because the app's own quantities disagree about it:
`heat_source` is a total in watts, `temperature` is a temperature. Guessing
would produce a plausible number.

| kind | each value is | the body's scalar is | a remap preserves |
|---|---|---|---|
| `total` | the amount in that cell | their sum | the sum |
| `local` | the value there | the length-weighted mean | the mean |

**Transfer is conservative.** Two engines that divide a body differently
exchange a shape without either gaining or losing what it describes: the
remap is overlap-weighted, so a total stays that total and a mean stays that
mean, exactly. What a coarser set of cells costs is detail, never substance.

**A field and its scalar must agree.** If an engine sends both and they differ
by more than 1e-6 relative, that is refused rather than reconciled — it is
almost always a unit mistake, watts against watts per cubic metre, and both
numbers look reasonable.

**A field crosses the same wires the numbers cross.** It arrives from exactly
the block its scalar arrived from, never another. A wire that scales is fine;
a wire with an offset passes the number only, because adding a constant to
every cell of a total invents that constant once per cell.

### Profiles on ports of their own

Since roadmap stage 2 a shape does not have to be found behind a number. Beside
each answer it gives for a body, every engine publishes a port
`quantity.profile@region` carrying the `Field` it sent - or nothing, when a call
sent none - and beside each quantity it needs in a body it offers an optional
input of the same name. The coupled model does the same for every body it
solves as cells, and takes `heat_source.profile@region` where a heat method can
place a profile cell by cell.

Since stage 5b a shape travels on a profile wire and nowhere else. A system
draws one beside every number whose two ends both have a profile port - from
the block the number comes from, when the model is checked, so a hand-built
system and one saved before this change get it too, and it is never written
into a saved file. Where an engine's number reaches the coupled model through
its surrogate rather than a wire, the compiler wires that engine's profile to
the model's, so the number and the shape come from the same engine. An engine
reads `request.fields` from its profile inputs only; nothing is found by
following a number's wire back or by asking an engine for its shape. Nothing
changes for an adapter: `request.fields` is filled as before, from a
better-declared source.

Between two calls the surrogate moves the number with the state and the engine
has not been asked for a new shape, so the model hands on the engine's last
shape scaled to the surrogate's number (`CoupledModel.shape_of`): the two
reduce to the same watts at every evaluation, in the proportions the engine
last computed, and at a call the factor is one. The conduction bar takes the
shape on `q_in.profile`, beside `q_in`; whatever else arrives on `q_in` - a
deposited dose, a stated load - is the difference, placed by `heat_remainder`.

A profile wire is checked when the model is validated. It cannot feed a number
unless the wire names a reduction - `reduce="sum"` for an amount, `"mean"`,
`"max"` or `"min"` for a value at a place - and it cannot cross an offset, feed a
different quantity, or feed a port that declares a different frame.

### Asking OpenMC for one

Name a mesh-filtered tally under `profiles` in the region, beside the ordinary
`tallies`, and its bins in order become the body's cells:

```json
"regions": {"Fuel": {
    "tallies":  {"neutron_flux": 1, "heat_source": 2, "power_density": 2},
    "profiles": {"heat_source": 3, "neutron_flux": 4}}}
```

The tally is checked before its numbers are believed, because a flattened
tally is only a list of numbers and reading it as cells along a body is an
assumption about what produced it. Eight energy groups flatten to eight
numbers exactly as an eight-bin axial mesh does, and an energy spectrum drawn
along the pin as though it were a power shape is a picture nobody would
question. So the filter has to be the one that was assumed:

- exactly one filter, since an energy or nuclide filter multiplies the bins
- it must be a `MeshFilter`; anything else does not describe position
- on a `RegularMesh`, since cells are read as equal divisions in order
- with exactly one axis divided, and at least two cells along it

Anything else is refused for what it actually is rather than reinterpreted.

The body's uncertainty is not its bins' variances summed: one history scores
in several bins, and a statepoint keeps no covariance between them. Where the
region also names a tally over the whole body under `tallies` - a different
tally from the profile's, as above - the body's number carries that tally's own
deviation, which has the covariance in its batches. Where it does not, the
bins' deviations are summed outright, which is an upper bound whatever the
correlation, and the log says it is one. On this pin the quadrature sum the
bridge used to report said 0.0783 W against a real 0.0722 W, and the bound is
0.214 W.

`examples/engines/make_axial_case.py` writes such a case: 40 cm of fuel with
vacuum at both ends, so neutrons leak away and the power sags towards each
end. `tests/check_openmc_profile.py` runs it. The mesh spans exactly the fuel
cell, so every scoring event lands in exactly one bin and the bins must sum to
the cell tally — an equality, not an approximation, and the thing that catches
a per-bin normalisation applied the wrong way round.

```
PASS: the eight cells sum to 15.0031864 W, which is the body's heat_source to 0 W
      axial power, bottom to top, in W:
      0.8377  1.712  2.322  2.625  2.632  2.315  1.727  0.8328
PASS: the middle carries 3.15 times the ends
PASS: the two ends agree to 0.6%, as a symmetric pin must
PASS: OpenMC's 8 cells reached a five-cell engine as temperature;
      574.9  588.3  593.6  588.3  574.9 K
PASS: re-celling eight into five preserved the total to 0 W
```

Nothing chose that shape: leakage did.

### A profile the app solves itself

Fields are not only an engine thing. A body solved by `heat.stack_1d`
publishes its whole temperature profile as a field beside the single number,
so a downstream engine can have the gradient rather than an average of it. The
stack is solved by the app's finite-element backend, `g4fem`, since roadmap
stage 5 - the same operator its species transport and its current use.
Which single number that is, is a named choice - see the `reduction` parameter
in [Scientific validation](SCIENTIFIC_VALIDATION.md); it defaults to the
volume average.

### Writing one from a formula

An `AnalyticAdapter` declares `shapes` beside `formulas` — an expression in
`x`, the position along the body, plus a cell count:

```python
params={"cells": 4, "shapes": {"heat_source": ["1 + 3 * x", "total"]}}
```

Inside a shape, a needed quantity means its value *here* rather than for the
whole body, which is what makes a cell-wise coupling ordinary to write:
`["300 + 20 * heat_source", "local"]` is this cell's temperature from this
cell's heat. When the producer sent no shape, the body's one number stands in
for every cell, which is exactly the lumped answer.

Declaring both a `formula` and a `shape` for one quantity is refused. A shape
already says how much there is, so a second formula for the same quantity can
only agree by accident.

## An engine that continues from where it left off

Every bridge here rebuilds from its request: a fresh directory, the reference
case copied in, the solve started from time zero. That is what makes
*previous run files are never reused as new results* enforceable, and it is
what lets an implicit coupling re-ask the same engine as often as it needs.

A depletion cannot work that way. An inventory *is* the answer to everything
that came before it, so burning along a study's own clock means one call
handing the next its composition.

`carry_state: true` on the connection allows exactly that, and the trade is
explicit:

| | |
|---|---|
| it is declared | never inferred. An engine returning state without saying so is an error, not a convenience |
| it stops being repeatable | it cannot be asked twice for one interval and simply answer again. It can still take part in one — see *Iterating an engine that carries state* below |
| it cannot go quiet | a carrying engine that answers without state would silently restart next call, so that is refused too |
| it does not outlive the run | the carried state is emptied at every configure. A second run inheriting the first one's inventory would be wrong in the worst way available — reproducible until somebody ran the study twice |
| it publishes what it burned | the composition it produces is shared, not private. See *One body, one owner* below |

What travels is a small JSON object on the exchange protocol: the request
carries `state` (what the last call left), the response may return `state`
(what this one leaves). Every number in it is checked finite, like everything
else that crosses.

### Iterating an engine that carries state

An implicit macro step re-solves the same interval until the engines and the
state they are asked about agree. That means calling each one several times
for one interval — a re-solve for a bridge that rebuilds, a *second step* for
one that carries an inventory. The second used to be refused outright, which
left the engines that most want implicit coupling as the ones that could not
have it.

They are put back instead:

```
checkpoint()        before the first attempt at a step
rewind(snapshot)    before every attempt after the first
restore(snapshot)   if the step is abandoned, and on a restart
commit(t0, t1)      once, after the step is accepted
```

`rewind` and `restore` are not the same operation, and the difference is the
whole reason a sweep converges. What a block *carries* has to go back before
every attempt, so each starts from the same physical state. What a block last
*answered* must not: that is the iterate, and a loop converges by comparing
each sweep against the one before it. Put the answer back too and every sweep
is measured against the start of the step instead — a field that is settling
reads as still moving, and the loop runs out of sweeps a hair from its own
fixed point.

The rule that makes this legitimate rather than plausible-looking is that
**no advance a block makes is kept unless the step is committed**. A sweep
that is thrown away leaves no trace — not in the inventory, not in the shared
composition, not in the step counter that decides when an `on_trigger` engine
next fires, not in the surrogate fitted between calls.

That last one is why an `on_trigger` engine can now sit in a coupling loop at
all. Nothing about it is physics — the adapter behind it rebuilds from its
request like any other — but the *block* keeps bookkeeping that `_fires` reads,
and a sweep that left it advanced would turn `every N steps` into `every N
sweeps`.

What is *not* claimed is anything outside this process. A bridge holding a
case directory it will reopen, or a restart file already written, cannot be
put back by copying a dictionary, and says so by answering `False` to
`Adapter.recoverable()`. It is then refused from an iterated step exactly as
before, which is the honest result: restoring the block would leave the file
it wrote still saying otherwise.

**The clock is checked.** A block that knows where its own state is answers
`state_time()`, and after every accepted step that is compared with the step
boundary. The native depletion answers from its own arithmetic — when it
started, plus every second it has really burned — so an engine that advanced
twice and reported once is caught by name rather than absorbed into a
plausible number. Without the check it would be invisible: finite numbers,
converged residuals, and every later step inheriting the drift.

### Stopping and continuing

`Result.restart` is everything needed to carry on: the state vector, the held
engine responses, every carried inventory, and the shared compositions. It is
packed so it survives JSON exactly — tuple keys and `Field` objects included,
because a `(quantity, region)` key flattened to a string would reload into a
surrogate that has never heard of that input and would quietly refit itself.

```python
first = model.run(t_end=2.0)
json.dump(first.restart, open("halfway.json", "w"))
...
rest = model.run(t_end=4.0, resume=json.load(open("halfway.json")))
```

A compiled study takes the same argument, so this is reachable without
building a system by hand:

```python
plan = g4compile.compile_study(study, spec)
plan.run(resume=json.load(open("halfway.json")))
plan.restart()          # where this plan's last run got to
```

Stopping at t = 2 and continuing to t = 4 gives bit-identical numbers to never
stopping. A record written by a different model is refused with the difference
named, because the saved state is a list of numbers whose meaning is the
layout it was written against. A cancelled run leaves a usable record too —
written from the last *accepted* step, since an abandoned one has already put
the engines back.

### One body, one owner

A carried inventory used to belong to the engine that produced it. That is
enough to burn correctly and not enough for anybody else: a transport run, a
property lookup or a chemistry step went on reading the composition the study
was written with, while the fuel changed underneath it.

`System.materials` is where a composition is published and read:

```python
model.materials.composition("Fuel")     # {"atom_densities": {...}}
model.materials.as_of("Fuel")           # the time it describes
model.materials.published_by("Fuel")    # which block wrote it
```

Two engines claiming the same body is refused **before the run**, where it is
still a wiring mistake rather than a burn counted twice. And a body nobody
wrote reads as unknown rather than unchanged — an engine that will not say
what a body is now made of should not be taken to have said it is the same.

**And it is read, not only written.** Every engine call carries what the model
currently agrees each body is made of: on each `RegionSnapshot` as `nuclides`
(with `nuclides_as_of` and `nuclides_from`), and on the request as
`materials`, so a bridge that sees only JSON gets it too. Absolute atom
densities rather than fractions, for the same reason the depletion carries
them that way — transmutation changes how many atoms there are, not only which
ones. The OpenMC model builder prefers them over the connection's own
`nuclides` fractions, which describe the fuel the study was written with and
stop being true the moment anything burns.

An engine is never handed its own inventory back. It already has that in its
carried state, and the same composition arriving twice under two names invites
it to be counted twice.

### Depletion along the study's clock

With `carry_state`, `depletion` may run in **per_step** mode and burns the
macro step it is given. The connection must then *not* declare its own
`timesteps` — two schedules would be two different answers about how long the
step lasted:

```json
{"carry_state": true,
 "depletion": {"chain": "/opt/nucdata/chain/chain_endfb80_pwr.xml",
               "source_rate": 0.0}}
```

What is carried is the burned composition as **absolute atom densities** per
nuclide, read off the depletion step itself rather than from a `materials.xml`
in a directory the worker has already left. Densities rather than fractions,
because transmutation changes how many atoms there are as well as which: a
fraction plus a mass density cannot express the answer without also being told
the new density.

`tests/check_openmc_carry.py` decays caesium-137 over ten years as five
two-year macro steps and checks the one property that matters:

```
PASS: 5 carried steps ran; activity in Bq after each:
      9.22073e+13  8.80542e+13  8.40882e+13  8.03007e+13  7.66839e+13
      step-to-step ratios: 0.954958959  0.954958959  0.954958959  0.954958959
PASS: every carried step advanced the same interval; the ratios agree to 9.3e-16
PASS: one ten-year schedule gives 7.66839059e+13 Bq; five carried
      two-year steps give 7.66839059e+13 Bq — they agree to 0 relative
PASS: exp(-lambda t) over ten years predicts 7.6683906e+13 Bq; error 1.55e-09
```

The identical ratios need no half-life at all: every step burned the same two
years, so every ratio must be the same number. A step that restarted, doubled
or dropped an interval shows up there as one ratio out of line with the rest.

A burnup run coupled to an evolving thermal state is now something these
bridges can do. What it is *not* is cheap — one depletion per macro step — and
it is not validated physics: the decay constant is the chain file's, and this
checks only that the inventory crosses the boundary without gaining or losing
anything.


### Burning at the study's own power

A depletion used to state its power in the connection file - `power`,
`power_density` or `source_rate`. That is right for a study at constant power
and wrong for everything else: a load-follow, a startup, a transient whose power
the thermal model or a control rod is deciding. The heat balance read its power
from the model while the burn read its own from the file, and nothing required
the two to agree.

`power_from` names a quantity the study is running at instead, and with
`carry_state` the burn follows it step by step:

```json
"depletion": {"chain": "/opt/nucdata/chain/chain_endfb80_pwr.xml",
              "volume_cm3": 0.665408, "power_from": "heat_source"}
```

The burn then fissions at the sum of that quantity over the connection's
bodies - `heat_source` on a fuel body is the watts point kinetics and a
transport code already put there - held across each macro step like every
engine exchange. The adapter declares the port from the name alone, so the
power cannot go undelivered and read as zero. Stating a power *and* naming one
is refused, as is naming one on a burn that does not follow the study's clock.

`tests/check_coupled_burn.py` burns one pin three ways: 250 W, 500 W, and a
load schedule of 500, 500 and then shut down. Every step is handed exactly the
power the study was running at; the shut-down day destroys no uranium at all;
and every burning step destroys the same number of U-235 atoms per joule.

**Chain-only nuclides stay out of the transport.** After one burn step the fuel
holds every fission product the chain made - about a thousand nuclides - while
a transport library may have data for a few hundred, or five. OpenMC's own
depletion keeps those in its inventory and leaves them out of its transport. A
material built from a burned inventory has to do the same, or the next
transport stops on the first nuclide it has no data for; a carried burn used to
stop on its second step, on hydrogen-2. `g4native.transportable` reads the
library's neutron entries, and both the depletion's `model.xml` and any
transport built from the shared registry keep to it. The inventory itself is
not trimmed: the registry still holds every nuclide, and the transport simply
does not see what it cannot transport.
## Meshing a body the app already describes

`g4volmesh` turns a body in the geometry into a volume mesh with named
boundary faces, and writes a self-contained CalculiX heat deck against those
names. It needs **gmsh**, which is optional and brings its own binaries:

```powershell
.venv-engines/Scripts/python.exe -m pip install gmsh
```

Nothing else in the app needs it, and it is imported only when a mesh is
actually wanted.

```python
body = g4volmesh.Body.from_volume(geometry["volumes"][0])
body.mesh(size=0.0011)               # metres; refuses slivers
body.faces()                          # {"side": [...], "z+": [...], "z-": [...]}
deck = body.heat_deck(conductivity=3.0, boundary={"side": 600.0},
                      source=q_per_m3)
```

Why CalculiX rather than a new solver: it is already installed, already
bridged, already verified against an analytic case, and it does conduction.
preCICE, which this paragraph once dismissed for the same reason, turned out to
be exactly what stage 3 needed once two solvers had to share a body - see
[Values on a mesh, between two meshes](#values-on-a-mesh-between-two-meshes).

Roadmap stage 5 answered the question this paragraph used to leave to it: the
app's in-process finite-element backend is scikit-fem, as `g4fem`, not DOLFINx.
It is not a bridge and needs no case. `g4fem.Solid` takes the same mesh -
`body.to_mesh()` - and solves conduction on the same tetrahedra, and
`tests/check_fem_calculix.py` holds the two to each other: on one gmsh mesh of
a tube, 23,545 elements, held faces, a uniform source and a source placed node
by node, they agree at every node to the seven figures CalculiX prints, 5.0e-5
K at 700 K, and 2.2e-8 K beyond them at worst. Both are linear tetrahedra with
a constant gradient in each, so they are one linear system solved twice. No
study reaches `g4fem` in three dimensions yet; the study files, the catalogue
and the bridges are frozen until stage 8, and meshfem is still how a study gets
a 3-D temperature.

From a study, the `meshfem` engine does all of that itself:

```json
{"mesh_size": 0.0009, "conductivity": 3.0, "where": ["Fuel"],
 "boundary": {"side": 900.0}, "axis": "r", "cells": 8}
```

`backend` says who solves the mesh it builds. `calculix` writes the deck and
runs the solver, which is the default and what it has always done; `g4fem`
solves the same tetrahedra in process with the app's own finite-element
backend, and needs no solver installed - only `scikit-fem`, which the app
already requires. That is the route a saved study takes into the backend in
three dimensions, and `examples/engines/meshfem_fem_study.json` is one:

```json
{"backend": "g4fem", "mesh_size": 0.0009, "conductivity": 3.0,
 "where": ["Fuel"], "boundary": {"Fuel": {"side": 900.0}}}
```

In the app the choice is on the engine's own page, beside the held faces:
*Solved by - CalculiX / the app's own backend*. What is chosen is written into
the study, which overrides the connection file, and the **Check** button then
asks that backend whether it can actually run here - CalculiX needs the solver
installed, `g4fem` needs only scikit-fem.

`tests/check_fem_study.py` opens that file the way the app does, compiles and
runs it: the pellet is meshed from the study's own geometry, the answer comes
back as a field at every one of its 1,116 nodes with the body's faces named on
it, the two goals are the numbers they name - the hottest node and the mean by
volume, +0.54 % and -0.39 % against the closed form - and the heat balance is
beside them. Where CalculiX is installed the check runs the same study through
it as well: one mesh, two solvers, 5.0e-4 K apart at any node.

It is the only bridge with no `case` to supply, and it does not want
`fixed_geometry`: the geometry *is* the case, so a change in it is a remesh
rather than a mismatch to refuse. A boundary value may also name a quantity
the model already has - `{"side": {"input": "temperature", "region": "Clad"}}`
holds a face at the cladding's temperature. Anything not named is adiabatic.

Two held faces that meet - a box's `x-` and `y-`, a tube's `side` and `z-` -
share the nodes along their edge, and a node has one temperature. Held at the
same value there is nothing to decide. Held at two, the connection has to say
which face keeps the edge, or it is refused:

```json
{"boundary": {"Fuel": {"side": 900.0, "z-": 600.0}},
 "edge_precedence": ["side"]}
```

`edge_precedence` lists faces in the order they keep an edge they share - the
first that holds a node wins it - and may be given per body, like `boundary`.
One contract for both backends, applied by the bridge before either runs:
`check()` refuses two stated numbers on faces that meet, which it can tell from
their names before anything is meshed, and each solve refuses a clash on the
mesh's own nodes, where a held value may be a quantity the model produces.
Where a precedence settles a shared node, the CalculiX deck writes each held
node once, with its one value; it used to write one `*BOUNDARY` line per face
in the order the names sort, and CalculiX let the last line win at a shared
node, so renaming a face moved its edge (second review of stage 5, F1). On the engine's page the precedence is a box under the
held faces - *the edge takes the first of* - and a clash typed into the faces
is reported there, before anything is saved.

Faces are named from where they are, so a boundary condition survives a change
of resolution. `tests/check_meshed_heat.py` is the verification; see
[Scientific validation](SCIENTIFIC_VALIDATION.md) for the numbers and for the
three limits that come with it.

## A part from a CAD file

Roadmap stage 6. A box, a tube and a sphere are what the geometry can describe
exactly; a real part arrives as a STEP or BREP file. `g4cad` opens one through
gmsh's OpenCASCADE kernel, and a body of shape `cad` is that part:

```json
{"name": "Bracket", "shape": "cad", "unit": "m",
 "params": {"file": "bracket.step",
            "digest": "2e4cd65c...c014",
            "declared_unit": "millimetre",
            "box_m": [0, 0, 0, 0.06, 0.04, 0.022],
            "volume_m3": 2.528e-05, "area_m2": 0.00796,
            "faces": {"hot":  [{"type": "Plane", "area": 2.01e-4,
                                "centre": [0.045, 0.02, 0.022], "box": [...]}],
                      "cold": [{"type": "Plane", "area": 2.29e-3,
                                "centre": [0.0307, 0.02, 0.0], "box": [...]}]}}}
```

`g4cad.describe(path)` makes the record and lists every face's signature for
whoever is about to name some; `examples/engines/make_cad_parts.py` writes the
parts the examples use, and `make_studies.py` names their faces by saying
where they are.

**In the app** (`g4cadui`): *Import part* on the geometry page reads the file
and shows what OpenCASCADE found - the part's size in millimetres first, since
a wrong unit is a factor of a thousand and that line is the cheapest place to
catch it - and *Name faces* opens the part itself: a list of its faces, a list
of names, and the part drawn beside them, each face in its name's colour. A
name is given from the list or by clicking the face; everything can be done
from the list alone, and the picture is the faster way, not the only one. A
face given to a second name is moved and the dialog says so; a name left with
no face is refused when the names are used. Both dialogs call `g4cad.Naming`
and `g4cad.describe` and hold no rule of their own, so the tests drive their
handlers (`tests/test_cad_gui.py`, two real canvas clicks among them). The part
is drawn from gmsh's own surface triangles, culled by their winding - which
`g4cad.surface` checks against the part's volume each time rather than trusting
(measured: outward on gmsh 4.15.2, to 0.05 % of the volume).

**A name is kept by what its faces are.** OpenCASCADE reports each face's
surface type, area, centre of mass and bounding box, in metres, in the part's
own frame; a name is a list of those, never a mesh entity and never a gmsh tag.
Each time the part is opened every stored face has to be found again, exactly
once, among the faces of the body's own solid, within 1e-9 of the part's size.
Measured first: a signature survives a STEP or BREP round trip to 7e-15, and
the nearest other face of the test bracket is 0.13 away. So:

- re-meshing cannot move a name - names exist before any mesh, become physical
  groups, and the mesh's face sets follow them;
- an edit elsewhere in the part renumbers every tag and moves no name;
- an edit *of a named face* - a hole through it moves its area and its centre -
  makes it a different face, and the name is refused: what was named, and what
  is nearest now. Nothing is ever bound to the nearest face. That is the safe
  side and it costs the person a second naming;
- a face answers to one name, and a face nobody named is insulated and cannot
  be held.

A face's *name in the CAD file* does not arrive: measured on gmsh 4.15.2 with
`Geometry.OCCImportLabels` on, a STEP's `PRODUCT` name comes through as the
solid's label and the names on its `ADVANCED_FACE` entities do not.

**Units.** A STEP file declares its length unit and OpenCASCADE converts on
import - to whatever `Geometry.OCCTargetUnit` was last set to *in this
process*, since the setting outlives a gmsh session. `g4cad` sets metres before
every import. A BREP file has no unit, so its record states one (`"unit":
"mm"`), applied by OpenCASCADE's STEP translator: scaling the shape in the
kernel (`dilate`) was measured to turn every plane and cylinder into a B-spline
and to move the test bracket's volume by 1.6e-4. `box_m` is the part's bounding
box in metres as OpenCASCADE reported it - the number to check a unit against.
A `unit` stated for a STEP is refused rather than ignored.

**The file.** The part is referenced where it is and never copied. A study
saved beside its part, or above it, writes the path relative to itself, so the
two move together; reading the study resolves it against the study's own folder
and no other. `digest` is the SHA-256 of the file: a file that differs is a
changed part, whose names are matched again. A part that is not there is named
when the study compiles, before anything runs.

From there a part takes the path a box takes: `g4volmesh.Body.from_volume`,
`meshfem`, either backend, the same boundary by face name -

```json
{"backend": "g4fem", "mesh_size": 0.003, "conductivity": 22.0,
 "where": ["Bracket"], "boundary": {"Bracket": {"hot": 310.0, "cold": 300.0}}}
```

In the app the engine's page offers a part's own names as its held faces, the
way it offers a box its `x+`. Two named faces that meet at two temperatures
are refused or settled by `edge_precedence` exactly as a box's are. Which of a
box's faces meet is told from their names; a part's names say nothing about
where they are, so the page asks OpenCASCADE's topology which of them share an
edge (`g4cad.meeting_names`, no mesh made) and refuses the clash while it is
being typed. Each solve still judges it on the mesh's own nodes. A part's face
may not take a name a box, a tube or a sphere gives its own (`x-`, `side`...),
so that a name alone never claims to know.

**Every mesh is recorded against the geometry it is a mesh of**
(`g4volmesh.Body.record`), and the record is in the run's provenance under the
body's name: which part (its digest), the mesh's own identity
(`Mesh.fingerprint`, the one a field on it is held to), the size asked for,
how much of the geometry's volume the elements enclose and how much of each
named face their triangles cover, against what OpenCASCADE measured of the
solid. Two engines meshing one body at two sizes leave two records of one
geometry, and what relates them is what each says about it. With it goes the
mesh's quality as gmsh measured it - `minSICN` of every element, not only the
worst: its worst element and where that is, the value a tenth of the elements
fall under, the median, how many are under the floor, and the count in each
tenth - because one sliver in a good mesh and a mesh of slivers have the same
minimum. The bracket at 3 mm: 1,466 nodes, 5,317 tetrahedra enclosing 99.96 %
of the part; worst 0.302, a tenth under 0.668, none under the 0.05 floor.

`examples/engines/bracket_study.json` and `tube_part_study.json` are saved
studies of it, and `tests/check_cad_part.py` runs them with the real solvers:

- both tube files - one declaring millimetres, one metres - arrive 20.000 mm
  across and 40.000 mm long;
- every node a name holds lies on the surface the name was given to - all 43
  nodes of `hot` at z = 22 mm, all 1,100 of `bore` at r = 5 mm to 1e-18 m -
  and `hot`'s area is OpenCASCADE's, pi 8^2 mm2;
- the hollow cylinder, 6,257 nodes, sits within 2.49 K (1.25 % of its 200 K
  span) of the closed form for uniform generation between two held surfaces,
  where the heat inside lifts mid-wall by 8.9 K; the same cylinder described as
  the app's own `tube` is 2.39 K from it and agrees with the part to 2.3e-3 K
  in the mean, so the distance is the mesh's and the import took the path a
  primitive takes;
- the bracket's hottest place, 319.8 K, is inside the plate and hotter than
  either held face; its energy balance is at rounding;
- CalculiX, by the study's own `backend` setting, answers the bracket's mesh
  at every node to 5.0e-5 K of the app's backend - the seven figures it prints.

What it does not do yet: a part solved by a `meshfem` worker in a container would not find its
file, since the path is this machine's; the geometry preview draws a part as
the box that was measured around it, not as its silhouette; and the Geant4
generator refuses the shape by name.

### Several bodies that touch

An assembly imported as one file has interfaces, and an interface is where
every coupled problem after this lives. Read as they are, two solids of one
STEP file touch as two coincident faces; after OpenCASCADE's *fragment* they
touch as one face that both own - measured: one signature seen from either
side, identical from session to session. So `g4cad` sees a file of several
solids **fragmented, always**. Fragment splits a face a smaller neighbour sits
on and gmsh hands back no lineage for faces, so a name is given, kept and found
on the assembly as it will be meshed - and a body meshed alone then has the
faces it has beside its neighbour, the shared one among them.

Each solid is a body. Its record says which solid of the file it is by what
the solid is - `"solid": {"volume_m3", "centre", "box_m"}` - never by the order
the file lists it in, and a body is named from the file where the file names
its parts (a STEP `PRODUCT`'s name survives the import). The faces two bodies
share are found from the topology - a face whose upward adjacency is two
volumes - and stated **once**, in the geometry:

```json
"interfaces": [{"name": "Lower|Upper", "between": ["Lower", "Upper"],
                "faces": [{"type": "Plane", "area": 4e-4, ...}],
                "conformal": true}]
```

The name is the two bodies' names in the order they sort, whatever order
anything else is in, until somebody calls it something else. *Import part*
does all of this for a file of several solids, and says what it found before
importing: the size over all, each body's volume, each shared face's area.

`meshfem` solves bodies that share a stated interface **as one system**: meshed
as one conformal mesh (`g4volmesh.mesh_together` - the nodes on the shared face
are both bodies', by construction, and nothing matches nodes by where they
are), a conductivity and a heat source for each, under either backend - one
operator with a coefficient per element in process, two materials in one deck
for CalculiX, whose set and material names are numbered like a part's faces.
Each body answers on its own part of the mesh, with the shared face on it
under its one name, so a goal can ask for `surface_mean(Lower|Upper)` of either.

```json
{"backend": "g4fem", "mesh_size": 0.002, "where": ["Lower", "Upper"],
 "conductivity": {"Lower": 15.0, "Upper": 3.0},
 "boundary": {"Lower": {"under": 300.0}, "Upper": {"top": 350.0}}}
```

**Each body's `energy_balance` is its own account of the face it shares**: what
was put into it against what left through its held faces and what crossed the
shared face *by its own elements' gradient* - scikit-fem's, on its one-sided
facet basis (`g4fem.Solid.crossing`); no gradient is written here. In one
conformal solve what leaves one body and enters the other agree at the shared
nodes by construction, and a balance built on that cannot fail. The two sides'
own accounts are two numbers for one flow: they differ by what the mesh leaves
unresolved, close as it is refined, and can disagree. The whole's reactions,
which balance to rounding whatever the mesh, are in the notes and are said to
be exact by construction.

**How a balance is scaled** (stage 6b, milestone 3c, on Gate's ruling). Every
`energy_balance` meshfem publishes - a body solved alone, a body's own account
in several solved as one, and the whole's in the notes - is one function,
`g4native.energy_balance`: what came in less what went out, over the *gross
flow*, the larger of everything that brings heat in (the heat released inside,
and each face that takes heat in) and everything that takes it out (each face
that lets heat out, and what was placed on held nodes, which leaves without
being conducted). A flow is counted per face where it is known per face - g4fem's
reaction on each held face, and every flow of bodies solved as one - and per
node where CalculiX gives its reactions per held node; on the scale the two
differ by a fraction of a percent. A body with a source and flows out only is
scaled by what it puts in, as it always was, so its number did not move (the
same to the last digit, measured); one that heat runs through is scaled by what
runs through it. Until 3c a body alone was scaled by the *net* flow over its
boundary, which is zero for a body with nothing released in it and two faces
held: a lone tube, its bore and skin held, published a balance of 1.0 -
rounding over rounding - a defect since stage 5c, found by M3c's tube cases.

**A body's own account among several** (stage 6b, review 8, B3 - Gate's
decision). Each body's `energy_balance` is counted by its own elements alone:
what it puts in; what leaves its held faces, K T of its own tetrahedra at their
nodes (the one operator with every other body's conductivity taken out); and
what crosses each face it shares, by its own elements' gradient. A held node
that lies on a face the body shares is counted with that shared face, not with
the held one: the gradient's flow across a face is taken over all of its
nodes, the edge where a held face meets it among them, so a held face that
counted them too would count them twice. With the edge left to the shared
face (`g4fem.Operator.face_flows(..., leave_out=)`), nothing is counted twice
and the account's one mismatch is its gradient's, which is what measures the
mesh. The evidence: the first bar below reads 0.0997, which is Reviewer's
consistent and gradient flows to the digit (6.278 W and 5.652 W, review 8's
V10). The first build counted the edge nodes with the held face and read
0.238 - the edge counted once as held and again inside the shared face's
gradient flow. The same on either backend, on the field it solved; the whole's
balance is still the one operator's reactions, exact by construction. Until
then a body's held faces were the whole's reactions, which credited to it
whatever a neighbour's elements drew at the edge where its held face meets
their shared face: three bars in a row, the end bars' bottoms held, published
0.447 for the first at 2 mm, 86 % of it that; now 0.0997 (the gradient's miss
alone) and 0.0635 at 1 mm. Where a shared face meets a held face or ends at a
re-entrant edge the field is singular along the edge, and the gradient's miss
closes far slower than the mesh size - measured at 2 and 1 mm only, by
factors, not one exponent: the end bars by 1.57 and 1.66 each halving, the
middle bar, both of whose shared faces end at such an edge, by 1.07; three
tubes in a plate's bores with their ends held apart by 2.4, 1.41 and 1.43;
and the plate's own account grew, 0.037 at 2 mm to 0.048 at 1 mm - measured,
with no cause found for it and none claimed. Where a shared face does neither
- the wall below - the account halves when the mesh does (1.99), and the
wall's accounts are the same to the last digit under both definitions.

`examples/engines/wall_study.json` is the saved study - 5 mm of steel under
10 mm of uranium dioxide with 20 W in it, held at 300 K under and 350 K on top -
and `tests/check_cad_assembly.py` holds it to the closed form of a wall of two
layers: the shared face at 312.107 K against 312.121; every node of both bodies
within 2.1 % of the wall's 56 K rise; Upper's hottest node, 356.37 K, inside it
where the closed form has 356.20; by Lower's own elements 14.50 W crosses the
face, the closed form's 14.55 to 0.31 %, since its field is linear; by Upper's,
which carries the source, 12.26 W - so Upper's balance is 0.114 at 2 mm and
0.057 at 1 mm, halving with the mesh; and CalculiX answers every node of both
bodies to 5.0e-5 K of the app's backend.

**Meshed from both sides.** Each body meshed alone, at its own size, has the
shared face on it too, cut differently: `Body.face_mesh("Lower|Upper",
geometry="Lower|Upper")` is that face as a surface mesh of the *interface* -
two meshes of one object, so a value crosses between them by a mapping a wire
can name, like any other. Measured on the wall's face, 144 points from one
side and 342 from the other, a linear field of 70 K: `linear-cell-interpolation`
- for a surface, preCICE's projection onto its triangles - arrives within
1.6e-12 K; `nearest-neighbor` within 2.7 K; and `rbf` **stops preCICE's
participant**, with a stack trace for a message, because a radial-basis map in
three dimensions has no answer for points that all lie in one plane. So an rbf
map of a face mesh is refused by name, before preCICE is asked, and says which
method to use. One measured case, in `check_cad_assembly.py`; two solvers
iterating across the face is stage 7b's.

**One body of a pair, alone.** An engine whose `where` names one of the two
solves that body by itself, and the face it shares is still a face of it, under
the interface's name (`g4volmesh.with_interfaces`): it can be held - which is
what the two-body refusal advises - and when it is not, the run says that it
is insulated in this solve and which neighbour was left out. A conductivity
stated by body is that body's on either path.

**More than two.** Three slabs of one file with `A|B` and `B|C` stated are one
system like two: the middle body has two shared faces and gives its own
account of each (a line from 300 to 400 K is exact at every node, 20 W across
each face from each side). A face is *inside* a solve only when both its
bodies are in it: with `where: ["A", "B"]`, `B|C` is on the outside of that
mesh - it can be held, and when it is not the run says it is insulated and
that `C` was left out (fourth review, L2a; it was a raw solver error). The
whole's balance is scaled by the gross flow through it, like every body's (see
*How a balance is scaled*), so nothing put in and rounding out does not read
"a balance of 1" (L2b, mended for the whole then and for every body in 6b).

**Whose word is whose.** In the union a body's own face is looked up -
`union.key_of[(body, face)]` - and a shared face is one the geometry's
`interfaces` stated, listed in `union.shared`. Nothing is told from how a key
is spelled: two bodies may each have an `outside`, and a colon in a body's, a
face's or an interface's name changes nothing (third review, K1 and K2 - an
interface called `steel:oxide` was nobody's, and `Lower`'s `a:b` was
`Lower:a`'s `b`, held at the wrong value with no error).

**Stated as not conformal.** `"conformal": false` says the two bodies are
meshed apart. Heat crosses such a face only by an exchange between two solves,
which is stage 7b's, so an engine asked for both bodies is refused by the
interface's name - when the study compiles, and again by the solve - rather
than solved as the opposite of what the file states.

What it does not do: two solvers iterating across an interface is stage 7b's
(preCICE's own loop); a held face may not be the shared one in a solve of both;
bodies from separate files, or the app's own shapes, are each meshed alone;
and a field carried onto the app's mesh of one body of a pair is refused.

### A body made of others

Boolean operations are OpenCASCADE's. A `cad` body may be a recipe where
another is a file -

```json
{"name": "Holed", "shape": "cad", "unit": "m",
 "params": {"boolean": {"op": "cut", "of": {"name": "Plate", "shape": "box", ...},
                        "with": [{"name": "Hole", "shape": "tube", ...}]},
            "digest": "...", "box_m": [...], "volume_m3": ..., "faces": {...}}}
```

- `cut`, `fuse` or `common`, each operand one of the app's own shapes or a CAD
part (or another recipe), described as the geometry describes a body and
placed where its `pos` says. The result has to be one solid, or it is refused
saying how many it was. It is then a part like any other: its faces are named
on it and kept by what they are, it is held to its record, meshed and solved
by the same path. Its `digest` is the recipe's, with each operand's file as
that file's own digest, so it does not move when the study does and does when
an operand changes. The recipe holds its operands whole and refers to no other
body by name: a body it was made from can be edited or deleted afterwards
without this one quietly becoming something else. *Combine* on the geometry
page makes one of two bodies where they stand in the model, shows what comes of
it - one solid, its size, its volume - before making it, and goes straight on
to its faces, which are new faces with no names. `bracket.step`'s own recipe,
made again from a box and two tubes, has the STEP file's volume to 1e-12.

## Values on a mesh, between two meshes

Roadmap stage 3. A port's third rank, `mesh_field`, carries a
`g4meshfield.MeshField`: values at the points or cells of one mesh of a body,
with the mesh itself - which geometry it discretises, in which frame, how much
body each cell holds. Two solvers mesh one body differently, so a value
arriving on a mesh the reader does not hold is carried onto the reader's own
mesh **only by a mapping the wire names**, and refused otherwise.

Four bridges take part:

| Bridge | On a mesh |
|---|---|
| `openmc` | publishes `heat_source`, `neutron_flux` and `power_density` where the connection names a mesh tally for a body: `"meshes": {"heat_source": {"tally": 3, "origin": [0, 0, 0]}}`. Watts in each bin - an amount - or the flux or power density there, the bin's score over its own volume - a value - at the bin's centre, with the bin's volume: a cloud, because a mapping needs where each value is and how much body holds it, not the curved shape of the bin. A three-dimensional regular or cylindrical mesh. `origin` is where the body's centre is in the model, in cm, and is required. It also takes a `temperature` on someone else's mesh, onto its transport cells - see *Temperature back into the transport* |
| `calculix` | answers every quantity at every node of the deck's own mesh - see *CalculiX solid mechanics* |
| `openfoam` | answers a field at every face of a patch, on a surface - see *OpenFOAM fluid mechanics* |
| `meshfem` | takes `heat_source` on a mesh and answers `temperature` on it. When heat arrives on a mesh, the app meshes the body once, carries the watts onto that mesh and sends both; the worker solves on that mesh as given, places the watts as `*CFLUX` loads on its nodes, and answers with the nodal temperature on the same mesh. It also answers `energy_balance`: the heat put in against what CalculiX's own reactions say left through the held faces, over the gross flow (*How a balance is scaled*, above) |

The mapping is named on the consumer, by quantity, and the compiler refuses a
study with a mesh at both ends and no mapping:

```json
{"engine": "meshfem", "usage": "per_step",
 "produces": ["temperature", "energy_balance"],
 "params": {"config": "examples/engines/pin_meshfem.json",
            "map": {"heat_source": "scaled-consistent:rbf"}}}
```

A map is `constraint:method`. The constraint is a promise, held to the field's
kind; the method is how the values are placed:

| Constraint | For | Promises |
|---|---|---|
| `conservative` | an amount (`total`) | the sum, exactly - and lumpy detail wherever the two meshes are about equally fine |
| `consistent` | a value at a place (`local`) | nothing about an integral; the values are interpolated |
| `scaled-consistent` | a density, or an amount carried as one, of one sign | interpolated, then scaled so the integral over the target's measures is the source's: smooth, and exact in total. Refused for a component whose positive and negative parts cancel to under a tenth of its absolute integral, or whose interpolated integral comes out zero or of the other sign - a scale would then be noise, infinite, or inside out. Carry a signed field `conservative` or `consistent` |

Methods: `nearest-neighbor`, `linear-cell-interpolation` (needs cells around
the source values - not a cloud), and `rbf`, a partition of unity with
thin-plate splines. Every carry records what it left open as
`<block>.<port>.transfer_balance`, which the catalogue marks a residual, so it
lands in `Result.balances` beside everything else. For `conservative` it
measures the mapper; for `scaled-consistent` the scaling makes it exact by
construction, and `transfer["scale"]` - how far the interpolation's integral
was off before correcting it - is the number that measures the method.

### preCICE, and why it does the mapping

The roadmap said to evaluate preCICE before writing a mapper. It was measured
on this app's own meshes of the 4.1 mm by 12.6 mm fuel pellet: a cloud of
cylindrical-grid bin centres carrying an uneven power shape, onto gmsh
tetrahedra, against the shape it was drawn from.

| | 1,536 points onto 1,524 vertices | 12,288 points onto 13,616 vertices |
|---|---|---|
| `conservative`, sum | exact, 0 to 1.7e-15 | exact, 0 to 1.1e-16 |
| `conservative`, density at interior nodes, RMS error | 26 % (RBF) to 65 % (nearest) | 40 % to 45 % |
| `scaled-consistent`, `rbf`, RMS / worst at interior nodes | 0.42 % / 0.63 % | 0.10 % / 0.18 % |
| `scaled-consistent`, `nearest-neighbor`, RMS / worst | 2.5 % / 7.1 % | 1.1 % / 3.5 % |
| the integral before scaling, off by | -1.1 % to +0.31 % | -0.25 % to +0.12 % |
| initialise / one exchange | 0.05-0.2 s / 1-4 ms | 0.4-0.7 s / 4-12 ms, first RBF exchange 0.24-0.35 s |
| a temperature carried back, `consistent` linear-cell, worst | 1.6 K on a 60 K range | 0.34 K |

Three things found by doing it. **Two participants in one Python process hang**
in their first exchange, so the service is two processes. **preCICE's default
partition-of-unity clusters failed** on the large pair - a rim vertex belonged
to no cluster - so the settings that worked are written into `g4precice.py`.
And **conservative mapping is exact and lumpy**: at comparable resolutions
nearest-neighbour left 721 of 1,524 vertices with nothing, which is why
`scaled-consistent` exists here at all.

What preCICE is used for is its mappings, and nothing else. It couples
participants on a clock of its own, with acceleration and time interpolation;
the app has its own orchestrator for that, and two owners of one clock is the
disagreement stage 3 exists to stop. So each carry is one time window of the
simplest serial-explicit scheme. The kind rules, the scaling and the residual
are `g4mapping`'s, because they are this app's contract, not the library's.

### Running it

preCICE has no Windows build - conda-forge has none for `win-64` - so it runs in
WSL, like OpenMC. `g4mapping` starts `g4precice.py serve` there through the
distribution and Python in `examples/engines/precice.json`, keeps one service
open per pair of meshes for the length of a run, and closes them all when the
run ends, however it ended. The first carry costs about four seconds of
starting processes; later ones on the same pair cost milliseconds plus the pipe.

```powershell
# about 905 MB, in the distribution's own conda
wsl -d Ubuntu-24.04 -- /opt/conda/bin/conda create -y -n precice -c conda-forge --override-channels python=3.12 pyprecice=3.4.0 numpy scipy
# to remove it again
wsl -d Ubuntu-24.04 -- /opt/conda/bin/conda env remove -y -n precice
```

Without it, a study that maps between two meshes is reported **unavailable**,
not wrong: the model is sound and this machine cannot carry it. Everything else
runs as before, and a mesh field that arrives on the mesh its reader holds -
or at a reader with no mesh of its own - needs no mapper at all. The same
warning as every WSL runtime applies: the service runs with your reach over
your files.

`tests/check_mesh_exchange.py` is the verification, and roadmap stage 3's
condition. One study drives OpenMC over a 4 by 8 by 40 cylindrical heating mesh
through the 40 cm pin and meshfem on 30,714 tetrahedra of the same pin, with
`map: {"heat_source": "scaled-consistent:rbf"}`. OpenMC's 14.9679566 W reach
all 7,975 of CalculiX's nodes - read back out of the deck it ran, not taken on
trust - the transfer residual is at rounding, 0.0 to 1.2e-16 from run to run,
and CalculiX's own balance closes to 1.35e-9. The zero is the scaling's doing; the interpolation itself came out
0.537 % low on the integral before it was scaled, which the result's
provenance records beside the mapping. Carried `conservative:rbf` instead it closes to 2.3e-9 as well, with
the pin's peak temperature rise at 3.4 K against 1.4 K: the lumps.

What it does not do yet: surface meshes are accepted by the code path and have
not been verified against a solver; a body is meshed from the geometry as it
stands at the start of a run, so a moving body is not re-meshed; mapped values
always arrive at the target's points; and an iterate that arrives on a
different mesh from the one before it is refused rather than mapped inside a
convergence test.

## One number from a field

Roadmap stage 4. A bridge hands back the field it computed, and a field holds
more than one answer to a question: the largest von Mises stress in a part and
the stress at its bolt hole are both "the stress". The number beside a field is
the one it stands behind whatever the mesh - an amount's sum, a value's mean by
measure - and any other number is named by the study, on the goal:

```json
"goals": [
  {"quantity": "stress_vm", "where": ["Tube"], "reduce": "max"},
  {"quantity": "stress_vm", "where": ["Tube"], "reduce": "probe(0.0106, 0.0106, 0)"},
  {"quantity": "stress_vm", "where": ["Tube"], "reduce": "surface_mean(INNER)"}
]
```

| `reduce` | The number | Of |
|---|---|---|
| `sum` | the total | an amount |
| `mean` | the mean by measure over what the field covers | a value |
| `volume_mean` | the same, of a field that fills a body | a value |
| `surface_mean` | the mean by area of a field on a surface | a value |
| `surface_mean(face)` | the mean by area over a named face of a body's mesh, for values at its points - weighed by the triangles that cover the face, which the mesh has to give | a value |
| `max`, `min` | the extreme value at any place | a value |
| `probe(x, y, z)` | the value at a place - metres, in the field's own frame, the body's centre at the origin - interpolated by preCICE, `linear-cell-interpolation` unless it says `probe(x, y, z):rbf` or `:nearest-neighbor` | a value |

The compiler puts a `Reduction` block after the field for each goal that names
one, and the goal's answer is read from that block and nothing else. A rule
that does not fit the field is refused: the largest, a mean or a value at a
place of amounts per location depends on how finely the body was cut, and the
sum of values at places is not a quantity of anything. A probe further from
every point of the mesh than its largest cell is across is refused as outside
the body. And **a goal on a value an engine answers on a mesh that names no
number is refused**, with the choices listed; an amount has one number and is
not asked. The interview's goal dialog has a *Which number* box for it.

A wire's `reduce` takes the same rules, for a system built by hand.

A tensor - `stress`, six components in the order xx, yy, zz, xy, yz, xz - has no
one number and no line through a body, so an engine publishes it on a mesh port
alone. Reduce a scalar made from it, such as `stress_vm`.

## Cantera chemistry and thermal evolution

Select **Chemistry → Cantera closed gas reactor at every solver stage** and set
the mechanism YAML path. This backend integrates species and temperature in the
shared ODE state, rather than holding reaction rates across macro steps.

- It supports closed, homogeneous, fixed-volume gas regions. Set `conduction`
  to false and remove overlapping heat, chemistry and species-transport domains.
  Supply heating/cooling through explicit heat sources. Moving bodies and flow
  are rejected because their energy and work terms are not implemented here.
- Include every mechanism species in the mixture or model `transients`, with
  exact Cantera species names. Missing species are rejected instead of losing
  reaction products. Unknown populated species also fail.
- Cantera provides current reaction rates, internal energies and heat capacity.
  The temperature equation uses internal energy and **Cv** for a rigid vessel.
  `fixed_temperature` instead holds the supplied temperature constant.
- Choose mole-state tolerances appropriate to your inventories and perform
  convergence checks. This does not turn a mechanism into validated chemistry
  outside its intended temperature, pressure and composition range.

The external `cantera` engine is a separate instantaneous-rate interface: it
returns `heat_source` in W using reaction enthalpy, `mole_rate.<species>` in
mol/s, and `coefficients.mole_rates`. It does **not** advance or overwrite the
model inventory. Do not attach its reaction heat again to a Cantera closed
reactor, which already accounts for chemical energy. Its `species_map` can map
snapshot molecule names to mechanism names; the shared-state backend requires
exact names.

`examples/engines/cantera.yaml` is deliberately an analytical test mechanism,
not a calibrated combustion mechanism. Real verification:

```powershell
.venv-engines/Scripts/python.exe tests/check_cantera_integration.py
```

On this machine: first-order dissociation relative error **1.45e-9**, hydrogen
atom inventory conserved within **1e-10 relative**, and adiabatic temperature
within **1.54e-6 K** of Cantera's own ReactorNet result. The subprocess rate
interface also passed a real invocation.

The native chemistry API and units are described in the
[Cantera phase documentation](https://www.cantera.org/3.1/python/importing.html).

## OpenMC

Use `examples/engines/make_openmc_case.py` with an OpenMC Python installation to
generate a fixed-source water-sphere example and connection JSON. Supply nuclear
cross-section data using `cross_sections` or OpenMC's configured data environment.
The Python package and the `openmc` executable must both be available.

The OpenMC **0.16.0 Python API** is installed in `.venv-engines`; reproduce it
with `pip install -r requirements-openmc-api.txt`. The generated `openmc_model.xml`
and connection files are included. `tests/check_openmc_api.py` passed native
XML reload and current density/temperature/nuclide/tally checks. It deliberately
stops before starting the C++ transport executable and is not a transport test.

### Running the transport, on Windows

There is no Windows build of OpenMC: the Python API installs, the C++ solver
does not exist for this platform. `examples/engines/openmc_wsl.json` runs it in
a WSL distribution instead. What was installed on this machine, in full:

```powershell
wsl --install -d Ubuntu-24.04 --no-launch
```

```bash
# inside the distribution, as root
curl -sSfL -o /tmp/mf.sh https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-x86_64.sh
bash /tmp/mf.sh -b -p /opt/conda
/opt/conda/bin/mamba create -y -n omc -c conda-forge openmc
/opt/conda/envs/omc/bin/pip install openmc_data_downloader
/opt/conda/envs/omc/bin/openmc_data_downloader \
    -l ENDFB-8.0-NNDC -i H1 O16 -d /opt/nucdata/hdf5
```

The last step is worth noting: the official ENDF/B-VIII.0 library is a couple
of gigabytes, and the water-sphere example needs two nuclides. Downloading only
H1 and O16 gives a real ENDF/B-VIII.0 library in about 9 MB. Point
`cross_sections` at the `cross_sections.xml` it writes.

The data library stays a **Linux** path in the connection while the model stays
a Windows one, and the bridge tells them apart by shape - a local path this app
can resolve begins with a drive letter, a path inside the distribution begins
with `/`. The first is translated to `/mnt/...`, the second is passed through
untouched and is not required to exist on this disk. That distinction was found
by the first real run: resolved against the connection file,
`/opt/nucdata/hdf5/cross_sections.xml` had become `C:\opt\nucdata\...`.

Real verification, OpenMC 0.16.0 under Ubuntu 24.04, ENDF/B-VIII.0:

```powershell
.venv-engines/Scripts/python.exe tests/check_openmc_transport.py
```

A 1 cm water sphere, 1 MeV point source at its centre, vacuum boundary,
20 batches of 2000 histories. On this machine:

- Flux and heat **recomputed from the statepoint** the run left behind match
  what the bridge reported exactly: 267 863 n/cm²/s and 2.76084e-8 W.
- **2.761e-8 W deposited of 1.602e-7 W injected**, 17.2 per cent; the rest
  leaks through the vacuum boundary. Deposited power exceeding injected power
  would be the normalization failing, and it is a bound rather than a
  comparison against this app's own arithmetic.
- Σ<sub>t</sub> computed from the same data library gives **0.55585 /cm** at
  1 MeV, so the uncollided flux is 183 142 n/cm²/s. Transport gives 267 863,
  **1.463×** it - the scattered contribution, and a first-principles floor the
  reported flux has to clear.
- Ten times the source rate is **exactly** ten times the flux.
- Sixteen times the histories cut the reported standard deviation 3.37×,
  against the 4× that root-N predicts.
- `examples/engines/openmc_study.json` was saved, reopened, compiled and run
  through the same path the app uses, and returned the same flux.

This establishes that the bridge drives OpenMC, reads its tallies and
normalizes them into the units the catalogue declares. A water sphere is not
evidence for a reactor; the eigenvalue path is checked separately, below.

### Criticality, and a coefficient point kinetics can integrate

```powershell
.venv-engines/Scripts/python.exe examples/engines/make_godiva_case.py
.venv-engines/Scripts/python.exe examples/engines/make_pincell_case.py
.venv-engines/Scripts/python.exe tests/check_openmc_criticality.py
```

Two cases, because between them they can fail in opposite directions.

**Godiva** (`godiva.json`) is ICSBEP HEU-MET-FAST-001, a bare sphere of highly
enriched uranium with a benchmark eigenvalue of 1.0000 ± 0.0010. It checks the
absolute number: an eigenvalue path that mis-maps the material, loses the
fissile composition or mis-normalizes does not land on a published critical
mass by accident. Measured here with 130 active batches of 20 000 histories:
**k_eff = 0.999435**, 57 pcm from the benchmark.

**An LEU pin cell** (`pincell.json`) checks the *coefficient*. Godiva's own
Doppler coefficient came out at +0.10 ± 0.07 pcm/K — correct for a bare fast
metal system, and useless as a test, because zero is also what a broken
measurement returns. The pin cell is a thermal spectrum over a lot of U-238,
where resonance broadening makes the coefficient firmly negative. Measured
between 294 K and 900 K: **alpha_fuel = −1.897 ± 0.067 pcm/K**, negative at
28 σ and inside the −1.5 to −3.5 pcm/K a thermal LEU lattice has.

Its absolute k is deliberately **not** checked. With no cladding and no
S(α,β) thermal scattering law for hydrogen in water, k_inf comes out near 1.48
and is not meant to be right. The coefficient is a difference between two runs
that share both omissions, and the resonances producing it are epithermal.

This is the shape invariant 4 in the handoff describes, and the first time it
has run end to end. A transport code cannot join the state vector — it has no
derivative and takes minutes — but the coefficient it measures can:

```json
"coefficients": {"alpha_fuel": {"delta_temperature": 606.0}}
```

The bridge then runs the eigenvalue twice, at the stated fuel temperature and
that many kelvin above it, and reports `alpha_fuel` as (1/k₀ − 1/k₁)/ΔT
alongside `alpha_fuel_std_dev`. `PointKinetics` reads `alpha_fuel` straight off
the model **by that name** and applies it against its own reference
temperature, so a coefficient measured once in minutes becomes feedback the
solver integrates at microsecond resolution. Fed the pin cell's number, point
kinetics returns −1151 pcm at 900 K.

The name is the whole interface and there is nothing in between to catch a
typo: a coefficient published under any other spelling is not an error
anywhere, it is simply never read, and the reactor runs with no Doppler
feedback while everything else looks healthy. `tests/test_native_engines.py`
checks the two ends against each other.

Opt-in, and it doubles the cost: two eigenvalue calculations per invocation.

The adapter loads a native `model.xml`. Map each app region to a distinct
`material_id`, explicit nuclide atom fractions, and tally IDs. Current region
temperature and density update materials; mapped cell temperatures update too.
Enrichment is never guessed from a molecular label.

Supported outputs are eigenvalue `k_eff`, `neutron_flux` (n/cm²/s),
`heat_source` (W), and `power_density` (W/m³). A mapped tally must have a single
spatial/energy/nuclide bin and the requested `flux` or `heating-local` score.
`source_rate` is required for physical normalization in source particles/s;
for eigenvalue calculations it must be independently normalized to the intended
power. The adapter does not infer source rate from an arbitrary k-effective.
Tally standard deviations are retained in `coefficients.monte_carlo_std_dev`.
Only a final-batch statepoint is accepted.

### Depletion

A `depletion` block in the connection burns the fuel over a stated schedule and
reports what is left. It answers with `activity` (Bq) and `decay_heat` (W) per
body, plus `k_eff`, and puts the whole timeline in coefficients.

```json
"depletion": {
  "chain": "/opt/nucdata/chain/chain_endfb80_pwr.xml",
  "timesteps": [1.0, 1.0, 1.0, 1.0, 1.0],
  "units": "d",
  "power": 250.0,
  "volume_cm3": 0.665408,
  "track": ["U235", "U238", "Pu239", "Xe135", "Cs137"]
}
```

Exactly one of `power` (W), `power_density` (W/gHM) or `source_rate` must be
given; stating two is two answers to one question and is refused. A
`source_rate` of **zero** is the one place a nonpositive rate is accepted: it
means decay only, no transport is run at all, and an inventory can then be
decayed without its nuclides needing to be in the transport library.

`volume_cm3` is the **fuel** volume, and it matters more than it looks. The
power is normalised over the atoms the operator is told about, so handing it the
app's body volume — a box enclosing a whole lattice cell — spreads the same
watts over three times the fuel and under-burns it by that factor, quietly.
`fixed_geometry` is the author's assertion that the mesh matches the body; this
is the number that assertion is really about.

`track` names the nuclides to report atom counts for. There is no default: a
3820-nuclide chain has no sensible one, and which nuclides matter is a property
of the question.

**A depletion runs its whole schedule in one invocation and reports the end of
it.** It does not carry an inventory across macro steps. That would mean using
one invocation's results as the next one's starting point, and *previous run
files are never reused as new results* is the rule that stops a stale answer
being reported as a fresh one. A study wanting burnup asks for the schedule it
means, once — which is why the catalogue offers these as `post` answers.

Chain files are not shipped here. `download_chain -r b8.0 -l endf -b PWR` from
the `openmc_data` package fetches the ENDF/B-VIII.0 PWR chain used above.

Real verification:

```powershell
.venv-engines/Scripts/python.exe examples/engines/make_decay_case.py
.venv-engines/Scripts/python.exe tests/check_openmc_depletion.py
```

The decay half has a closed form and is checked against arithmetic this app
does for itself: a caesium-137 sphere's activity at t=0 against λN from the
mass and the half life, then a pure exponential from the first step on. **A
units error was found by exactly that check** — `get_activity` returns
**Bq/cm³** by default while `get_decay_heat` beside it returns **W**, so the
first answer was low by the volume of the body, which for that sphere is a
factor of four thousand and looks like nothing in particular. Both units are
now stated rather than taken.

The same check also shows Ba-137m growing in: the t=0 point sits about a factor
of two below the exponential through the later points, because the daughter has
not appeared yet. That is not an error, and its being visible at all is
evidence the chain is being integrated rather than one nuclide scaled.

This bridge does not implement isotope feedback from chemical
evolution, delayed-neutron parameter extraction or automatic Geant4-to-OpenMC
geometry conversion. Nuclear composition is prescribed in the reference case;
changing snapshot composition aborts rather than silently retaining old physics.
Native model loading and statepoint access follow the
[OpenMC Model API](https://docs.openmc.org/en/stable/pythonapi/generated/openmc.model.Model.html)
and [StatePoint API](https://docs.openmc.org/en/v0.15.0/pythonapi/generated/openmc.StatePoint.html).

### Its cells against the body the app describes

*(Roadmap stage 6b.)* The transport tracks the cells a model file holds, and
whoever wrote the file made them the body - nothing else did. So every transport
run now measures them first: OpenMC's own stochastic volume of the cells the
connection names under `regions.<body>.cells`, against the volume the app has
for the body - the one the flux is divided by. It is a separate `openmc
--volume` run in a folder of its own, so the transport's random numbers are not
touched (`tests/check_two_descriptions.py` shows the same k from a run that
measured and one that read the cache, to within OpenMC's own rounding between
two runs of one input - about 1e-15, since OpenMC does not repeat its last bit
- where another random stream would move it by its sigma), and it is kept in
`<workdir>/volume_cache/`, beside the engine's run folders and never in a study
or in git, under the model file's SHA-256 with the cells, the samples and the
box - a changed model is measured again.

The run's provenance says, per body, `cells of <body>`: the two volumes and one
of three verdicts. **They agree** only when they are within three sigma *and*
sigma is under 0.3 % of the volume - a comparison within three sigma passes
anything when sigma is large, so a larger sigma is **not resolved** at that
many samples, not a pass (`volume_samples`, default 1,000,000, raises it).
Otherwise **they differ**, by how much and by how many sigma. A connection may
state `volume_tolerance` (a fraction): beyond it, and past three sigma, the run
is refused with both volumes. With none stated, a difference past 1 % is said
in the run's log. Study 28's pin: the eight slices hold 21.1101 ± 0.011 cm³
against the app's 21.1241 - they agree, -0.066 %, 1.3 sigma.

The finite-element side is measured where its mesh is made (`meshfem`): the
volume its tetrahedra enclose against the geometry's, under `mesh of <body>
against its geometry` in the same provenance, refused beyond a
`volume_tolerance` on the meshfem connection and said past 1 % otherwise.
Study 28's pin at 1.5 mm encloses 1.642 % less than its cylinder, and says so.

That shortfall is also a number a study can ask for: `mesh_deficit`, how much
of the geometry's volume the elements leave out, relative to it (0.0164 for
the pin). It is per engine mesh, never per body - two engines meshing one body
have two - and made where the mesh is made: in the app for a mesh the app
sends, beside the record that travels with it, and in the worker for one the
worker makes, which answers it as `mesh_deficits` beside its values. The run
records it beside the engine's ports as `<engine block>.mesh_deficit@<body>`,
from the first mesh made; a re-mesh - `converge` at another `mesh_size` -
records its own mesh's. Only a bridge that solves on a mesh of the app's own
geometry has one, and the catalogue's `meshes` flag says which (meshfem; a
CalculiX, OpenFOAM or OpenMC case solves on the mesh or cells somebody wrote).
The resolver credits it to the engine only where a goal asks for it, so
nothing else resolves differently; a goal on it in a body two meshing engines
share is refused naming both, since it cannot yet say which mesh it means, and
in a body no engine meshes it is a question. The volume OpenMC's flux is divided by is the
body's own - the pin's cylinder, measured on study 28's compiled engines - so
the heating per cubic metre carries none of the faceting.

### DAGMC, measured and not adopted

DAGMC lets OpenMC track on a triangulated surface instead of CSG - here, the
boundary of the very mesh the finite-element solve uses, so that the transport
and the solve would describe one surface. `omc`'s OpenMC 0.16.0 is built with
it (`openmc -v`: "DAGMC support: yes"). Making the surface file needs MOAB's
Python bindings, which `omc` does not have, so it was measured with a
**throwaway environment** and `omc` was not touched:

```powershell
wsl -d Ubuntu-24.04 -- /opt/conda/bin/conda create -y -n dagmc6b -c conda-forge --override-channels python=3.12 "moab=5.5.1=nompi_tempest_py312*" numpy h5py
wsl -d Ubuntu-24.04 -- /opt/conda/envs/dagmc6b/bin/python -m pip install vertices_to_h5m==0.1.7 setuptools==75.8.0
# 591 MB. MOAB 5.6.0's builds carry no pymoab; pymoab imports pkg_resources,
# which setuptools after 80 no longer has. To remove it again:
wsl -d Ubuntu-24.04 -- /opt/conda/bin/conda env remove -y -n dagmc6b
```

`vertices_to_h5m` (fusion-energy, PyPI) writes the file through pymoab; writing
the triangles through pymoab directly is the alternative. The water outside the
fuel is DAGMC's implicit complement, given its material by a group
`mat:water_comp` - the way cad_to_dagmc 0.14.1 writes one.

Study 28's pin as one fuel cell in water, two seeds each at the study's own
20,000 particles x 150 batches (sigma_k about 60 pcm a run), against a CSG
cylinder of the same volume as the mesh - so a difference is tracking, not
volume - under the rule set before measuring: adopt for CAD bodies if k agrees
within 3 sigma, the heating within the Monte Carlo scatter, and the slowdown is
under 10x; primitives stay CSG.

| | 1.5 mm mesh (the study's) | 0.75 mm mesh |
|---|---|---|
| k, DAGMC - the equal-volume CSG | -137 ± 62 pcm (2.2 sigma) | +5 ± 64 pcm (0.1 sigma) |
| heating, 1,280 bins | 99.4 % of bins within 3 sigma, mean z² 1.07 | 99.5 %, 1.09 |
| transport time, DAGMC over CSG | 3.95x, 3.75x | 4.12x, 3.85x |
| OpenMC's volume of the DAGMC fuel | the mesh's own tetrahedra, -0.6 sigma | -0.5 sigma |
| k, DAGMC - the exact cylinder | +215 ± 61 pcm (3.5 sigma) | +120 ± 64 pcm (1.9 sigma) |

It passes the rule. **Adopting it is not done here**: it would change `omc` and
what the OpenMC bridge writes for a CAD body, which is its own commit and
Casper's decision. The last row is the other finding: the 1.5 mm mesh's 1.64 %
of missing fuel moves k by about 200 pcm, which is what "the two descriptions
differ" costs when they are left to differ. The scripts, rerunnable, are in
`examples/engines/dagmc/`.

## CalculiX solid mechanics

`examples/engines/calculix.json` uses a self-contained `.inp` deck with a cubic
elastic block, displacement loading and thermal expansion. Its SI mesh is one
cubic metre and must be matched to `Body`; it is a connection example, not a
representative component design.

`{{temperature:Body}}` and other `{{quantity:Region}}` tokens inject numeric
current inputs. `{{t0}}` and `{{t1}}` are also available. Unknown/nonfinite inputs
fail. External `*INCLUDE` files are currently rejected; supply a self-contained
deck, with its nodes and elements written out rather than generated.

**Every answer is a field** (roadmap stage 4). The bridge adds `*NODE FILE` and
`*EL FILE` requests for what is wanted before the deck's last `*END STEP`, runs
`ccx -i job`, reads the mesh the deck states - its nodes, the element set that
is the body, and each element-face `*SURFACE` over it as a named face with its
triangles - and returns the value at every node from the `.frd`:

| Quantity | At each node |
|---|---|
| `stress` | the tensor, xx yy zz xy yz xz - six components, no scalar |
| `stress_vm` | its von Mises stress |
| `strain` | equivalent deviatoric strain, `sqrt(2/3 e_dev:e_dev)`, tensor shear components |
| `displacement` | the size of the displacement |
| `temperature` | the nodal temperature |

```json
"origin": {"Body": [0.5, 0.5, 0.5]},
"outputs": {"stress_vm": {"Body": {"set": "BODY", "scale": 1}}}
```

`set` is the element set that is the body; `origin` is where the body's centre
is in the deck's coordinates, so the field comes back in the body's own frame,
and is required; `length_unit` (metres per deck length, 1 by default) scales
the points. `scale` converts native units to SI and `offset` suits a
temperature. Linear tetrahedra, wedges and bricks are read, a brick's and a
wedge's volume as CalculiX prints it (`*EL PRINT, EVOL`); quadratic elements
are refused, because their mid-side nodes belong to no linear cell. Which
number of a field a study wants is named on its goal - see *One number from a
field* - and a connection that still names a `reduction` is refused and told so.

What the field is, is CalculiX's: stresses and strains extrapolated from the
integration points to the nodes and averaged there, written with six
significant figures. For a linear brick that extrapolation reads a uniform
stress 4e-5 low, and at a surface with a steep gradient the averaging
under-reads it.

The native input/output keywords are documented in the
[CalculiX manual](https://www.dhondt.de/ccx_2.22.pdf).

Real verification with CalculiX 2.23:

```powershell
.venv-engines/Scripts/python.exe tests/check_calculix_integration.py
```

The imposed axial strain is 0.001, Young's modulus is 210 GPa, Poisson ratio
is 0.3 and thermal expansion coefficient is 12e-6/K, so the stress is uniform:
**210 MPa at 293.15 K** and **192.738 MPa at 300 K**. All eight nodes read
209.992 and 192.730 MPa - 3.8e-5 and 4.2e-5 low, CalculiX's nodal extrapolation
on a brick, where its integration points print the formula to the last digit -
and the check holds them to 1e-4 and prints the gap. The equivalent strain and
the tensor's xx component agree the same way. This verifies a simple linear
element and temperature transfer, not nonlinear contact or a complex component
mesh. `examples/engines/calculix_study.json` was also saved with its goal's
`"reduce": "max"`, reopened, compiled and run through the same path the app
uses.

### Real verification: a field probed, and its maximum named

```powershell
.venv-engines/Scripts/python.exe tests/check_calculix_field.py
```

Roadmap stage 4's condition. A quarter of a thick-walled tube, bore 20 mm,
outside 40 mm, under 100 MPa of internal pressure -
`examples/engines/tube.inp`, 53,180 linear tetrahedra written by
`make_tube_case.py`, held only normal to its planes of symmetry - whose Lamé
solution is exact in three dimensions. `tube_study.json` names three numbers
of its von Mises field on three goals:

| Goal's `reduce` | Field | Lamé |
|---|---|---|
| `max` | 237.291 MPa, the field's largest node | 233.333 MPa at the bore, +1.70 % |
| `probe(0.0106066017178, 0.0106066017178, 0)` | 107.364 MPa | 107.917 MPa mid-wall, -0.51 % |
| `surface_mean(INNER)` | 222.434 MPa | 233.333 MPa, -4.67 % |

The probe equals linear interpolation inside its tetrahedron, recomputed by
the check, to 3.4e-13; the displacement is Lamé's within 0.49 % at every node,
and the volume mean within 0.25 %. The bore reads low because each bore node's
stress is averaged over tetrahedra that all lie further out. A goal on the
same field that names no number is refused when the study compiles.

## OpenFOAM fluid mechanics

`examples/engines/openfoam.json` includes a small cavity case for OpenCFD-style
`blockMesh`/`icoFoam` installations. Supply `control_signal@Body` numerically as
the lid speed in m/s. Match the body to the case's 0.1×0.1×0.01 m domain. The
example reads mean gauge pressure; kinematic pressure is converted to Pa with
the explicitly assumed density 1000 kg/m³. It is not a flow convergence benchmark.
OpenFOAM distributions differ; its function-object and solver dictionaries must
be checked against the installed distribution before use.

The adapter copies only `0`, `constant` and `system` into a fresh case, renders
the listed `templates`, then runs each array in `commands`.

**An output names a field and a patch** (roadmap stage 4), and comes back as the
value at every face of the patch:

```json
"origin": {"Body": [0.001, 0.005, 0.0005]},
"outputs": {"mass_flow": {"Body": {"field": "phi", "patch": "outlet",
                                   "kind": "total", "scale": 1000.0}}}
```

The bridge reads the field as the solver wrote it in the time directory at
`end_time` - a case that stopped earlier is refused - and the case's own mesh as
it stood at that time: each polyMesh file from the latest time directory at or
before `end_time` that wrote it, the way OpenFOAM reads it, and from
`constant/polyMesh` where none did. So a moving mesh's field sits where the
points had moved to, and a changed topology brings its own faces and patches; a
compressed mesh is refused. Each face becomes a place on a surface holding its area,
its centre in the body's frame from the stated `origin`, in metres. `kind`
says whether each face holds an amount, which sums - a flux through it - or a
value, which averages by area - a pressure on it - and is required, never
guessed. A vector field needs a `component`: `x`, `y`, `z` or `magnitude`. A
patch that writes a value is read as written; a zeroGradient patch writes
none, and its faces hold their cells' values, which is what zeroGradient says;
a fixedGradient patch writes its gradient and no value (OpenFOAM 2506), and its
faces hold their cells' values plus the gradient over the distance OpenFOAM
itself uses - the face normal's share of the way from the cell's centre to the
face's, the centres as OpenFOAM writes them (`writeCellCentres`; the two
participants' solve writes them; read that way, the fluid's interface
temperature is what it sent preCICE to 5e-10 K); any other patch without a
value is refused. Fields must be written in ASCII.

An output may instead name a column of a function object's own file under
`postProcessing` - zero-based, column 0 is time and cannot be selected - read
from the last row, which must reach `end_time`: a number the case was
configured to compute. The cavity examples still do. A wall heat-transfer
coefficient is not inferred from pressure or velocity alone.
See the official [OpenFOAM surfaceFieldValue documentation](https://doc.openfoam.com/2306/tools/post-processing/function-objects/field/surfaceFieldValue/)
for surface averages and flux reductions when configuring additional outputs.

### Real verification: Couette flow

`examples/engines/couette/` is a case with an exact answer, which the cavity
does not have. Planar Couette flow - a gap between a moving plate and a
stationary one, cyclic along the flow - has the steady profile u(y) = U·y/h, so
the flow through a cross-section is **U h d / 2 exactly**, independent of the
mesh. `couette.json` reads it off the outlet patch: the volume flux through
each of its 40 faces, times the stated density.

```powershell
.venv-engines/Scripts/python.exe tests/check_openfoam_couette.py
```

On this machine, with OpenFOAM 2506 through WSL: **0.005 kg/s** against the
exact rho U h d / 2 to **2.7e-13**; the velocity through each face the linear
profile at that face's own height to 8e-13 of the lid speed, so the field is
where it says as well as summing right; exactly linear in the lid speed; the
reported flow recomputed from the outlet's fluxes in the `phi` file the run
kept, with a parse of the check's own; and a case asked to reach a time it
does not reach is refused rather than reported from its partial result.
`check_coupled_openfoam.py` puts the same patch field inside a converged
control loop, and lands on its analytical fixed point with the flow 1.4e-9
kg/s off.

Three things that case cost, all of them the case author's problem rather than
the bridge's, and all of them worth knowing before writing your own:

- **`icoFoam` needs a `pFinal` entry** in `fvSolution` for its final PISO
  corrector. Without it the solver stops before its first time step. The
  bundled `cavity` case was missing one and could never have run; it has one
  now, and `examples/engines/openfoam_wsl.json` runs it.
- **Cyclic patches need their transform stated.** Left to be inferred on a
  one-cell-thick patch they did not pair cleanly: a spurious `Uy` appeared -
  identically zero in Couette flow, so any of it at all was the mesh talking -
  and the Courant number ran from 0.2 to 35 in twenty milliseconds.
- **`empty` is not a way to say "nothing varies here".** Making the flow
  direction empty removed the cyclics and also the answer: OpenFOAM constrains
  the velocity component normal to an empty direction to zero, so `Ux` was held
  at 0 and the mean velocity came back as exactly **0.0** with the solver
  reporting no trouble at all. That is the failure shape to fear from any of
  these bridges - not a crash, a confident zero.

Each invocation solves a fresh **reference case**. It does not continue a CFD
checkpoint across global time steps. Use it for independent response solves or
precomputation; do not interpret repeated runs as a continuous transient CFD
trajectory. One case is read on its patches; two participants (below) on their
patches and in their cells. It does not transfer a moving interface.

### Two participants coupled by preCICE (stage 7b)

A fluid and a solid, each its own OpenFOAM case, coupled implicitly window by
window by preCICE's OpenFOAM adapter - conjugate heat transfer. The connection
names each participant's folder and commands, keyed by participant, the coupled
solver last; the case folder holds the two and the preCICE configuration:

```json
"participants": {"Fluid": "fluid-openfoam", "Solid": "solid-openfoam"},
"commands": {"Fluid": [["blockMesh"], ["buoyantPimpleFoam"]],
             "Solid": [["blockMesh"], ["laplacianFoam"]]},
"precice_config": "precice-config.xml",
"precice_library": "/opt/precice-3.4.0/lib",
"run_dir": "/root/g4cht"
```

Each participant's commands but the last run in turn; then the two solvers run
together until both end. One that fails stops the other after a grace and is
named, with its log's tail; a run past its budget is stopped and said. The
preCICE library the adapter was built against goes first on the loader's path,
for these runs only (preCICE 3.4.0 built from source against the system Open
MPI: conda's library beside OpenFOAM's Open MPI crashed both participants,
stage 7b's plan line). `run_dir` runs the case in the distribution's own file
system - the solvers write thousands of small files, slow through WSL's view of
a Windows folder - and only what is read comes back, with the logs.

**An output names its participant.** A patch is read as above; `"cells": true`
reads a field in every cell of that participant, each cell a hexahedron whose
corners are read from OpenFOAM's faces, owners and neighbours and whose measure
is the volume OpenFOAM computes (`writeCellVolumes`, checked against the
corners); a mesh with any other cell is refused. A participants connection
answers only what its outputs name for each body - the fluid's cells are not
the solid's face - and the compile asks it nothing else.

**The coupling's own history comes back**, one entry per window, on the
result's `windows` (a saved run's record, version 3): its time, the iterations
it took, whether it converged or stopped at the iteration limit, the
convergence measure at each iteration (preCICE's iterations and convergence
logs), and the heat across the interface as each side computed it - the
solid's own written Heat-Flux on its own faces, against the fluid's own wall
heat flux integrated on its own (a `surfaceFieldValue` of `wallHeatFlux` every
step, the last row of each time, since a repeated window writes each attempt).
`interface_balance` is their difference over the larger, at the last window.
Every `sample_every`-th window, and the last, also keeps each side's interface
values at its places. Aitken's relaxation factor is in no log preCICE writes
at its default level, and is not recorded.

**precompute only.** A window preCICE has converged cannot be undone; a study
step that may be rejected cannot carry one. The compile refuses the mode
anywhere else, by name.

`examples/engines/cht/` is preCICE's flow-over-heated-plate tutorial (tutorials
98a78fe2) at the conditions of Vynnycky et al. 1998, Fig. 8(a) - Pr = 1e-2,
lambda = 0.25, Re = 500, k = 1 - made by `make_cht_case.py` from the tutorial:
g = 0, constant density 1, a slip floor downstream too, the channel grown to
2 b high from 2 b before the plate to 5 b after it (37,393 cells), window
0.01 s to 100 s - and one change to the tutorial's meshes: the solid's
interface cells made the fluid's 161 (the plate block's grading), so the two
interface meshes conform. `cht_study.json` runs it through the app;
`tests/check_cht_published.py` compares it with the paper:

```powershell
python tests/check_cht_published.py
```

On this machine (11 October 2026; ~56 min: the coupled study ~32 min, then
the fluid alone ~24): every comparison made - the measured budget of each x
sums to at most 0.0128, under the 0.016 set before any run - and each read as
it falls. theta_b, the plate's surface temperature: 17 of Fig. 8(a)'s 41 x
inside 0.016 (from x = -0.025 to 0.3 the run is 0.010-0.016 below the curve);
below it by more at the leading edge (-0.098 at the first face), over
x = -0.475 to -0.05 (-0.016 to -0.062), x = 0.325 to 0.475 (-0.017 to -0.030)
and the trailing edge (-0.041) - DISAGREEMENTS, named. The balance -1.5e-7 at
the end, inside 1e-4 from 10.6 s - its 717 start-up windows above it named as
set. Table 1, the fluid alone: C_d Re^1/2 1.642 (+10.8 % on 1.482) and
Nu-bar/(Re Pr)^1/2 1.133 (+9.5 % on 1.035) - DISAGREEMENTS; the paper's own
far-field inlet moves them by under 1 %. Fig. 12(a)'s Nu-bar 1.561 against
1.498 +- 0.143, a coarse pass. The saved run: 4.06 MB of `run.json` (10,000
windows), 5.80 MB of `fields.vtkhdf`. `--beside` adds k = 5 and k = 20.

What was measured before the comparison was made (M2's step 0): the window
0.1 s diverges on every grown domain (the fluid solver runs PISO there, at
Courant 4-5), so 0.01 s; steady by ~60 s; the domain stops moving the profile
at 2 b (5 b moved it 0.0015) and the fluid's mesh band refined 1.5 is 0.0024.
The tutorial's own interface meshes do not conform - 161 fluid faces, 32 solid
- and preCICE maps nearest-neighbour, consistently, both ways, so what crosses
is not conserved by construction: the balance stayed at -1.75e-3 there, every
window. Matched, it closes to -1.5e-7; that is why the shipped case changes
them.

## CALPHAD equilibrium (`thermo`)

`pycalphad` answers where a body's phases end up at the temperature the model
has reached, against a thermodynamic database you supply. Reproduce the
environment with:

```powershell
.venv-engines/Scripts/python.exe -m pip install -r requirements-thermo.txt
```

Unlike the three bridges above it holds no mesh. A database describes
substances rather than a shape, so `fixed_geometry` is not required, bodies may
move and change size, and composition changing is the point rather than a
reason to refuse. Supported outputs are `melt_fraction`, `phase_fraction` and
`phase_fraction.<PHASE>` for a named phase; all are mole fractions of the total,
per body.

`examples/engines/make_calphad_case.py` writes a connection against the Al-Zn
database that ships inside pycalphad. That database is NIMS copyright and is
**not** redistributed here - the connection points at the installed copy, and a
real study should point at its own `.tdb`.

Composition comes from one of two places and the connection has to choose.
`components` states an alloy as mole fractions, which must sum to one: a
composition that does not add up is a typo in an alloy and is refused rather
than rescaled. `follow_composition` instead reads the body's own elements each
call and converts mass fractions to mole fractions **through the molar masses
the database itself declares**, so an inventory that evolves carries into the
equilibrium and there is no second table of masses here to disagree with the
database. Vacancies and the electron-gas placeholder are dropped as sublattice
bookkeeping rather than treated as substances.

`phase_fraction` on its own does not name a phase, so the connection must say
which one it means through `phase`; asking without it fails and lists the
phases that were stable. `liquid_phases` defaults to `["LIQUID"]` and is what
`melt_fraction` sums. A phase occupying more than one vertex across a
miscibility gap is summed, not sampled.

Equilibrium has no clock in it: this says where the system ends up, never how
long it takes to get there. Speciation back into the model's inventory
(`moles`) is deliberately **not** implemented - that would have an engine
overwrite state the solver integrates, which is the same line the external
Cantera rate interface does not cross.

Real verification with pycalphad 0.11.2:

```powershell
.venv-engines/Scripts/python.exe examples/engines/make_calphad_case.py
.venv-engines/Scripts/python.exe tests/check_calphad_integration.py
```

On this machine, for Al-30 at% Zn: reported phase fractions matched a direct
`equilibrium()` call **exactly**, and the lever rule closed on the stated alloy
with a zinc balance residual of **2.8e-15**. Melt fraction was 0 at 600 K, 1 at
1000 K and monotone between (0.1535, 0.2907, 0.4609, 0.7013 at 760/780/800/820 K).
Dilute-limit melting points came out at **933.59 K for aluminium** against the
SGTE unary value of 933.47 K, and **692.69 K for zinc** against 692.68 K - the
0.12 K on aluminium is the freezing-point depression of the 1 ppm zinc that has
to be present for a binary calculation. Composition read off the body as mass
fractions reached the same equilibrium as the equivalent stated mole fractions
to 1.5e-14. `examples/engines/calphad_study.json` was saved, reopened, compiled
and run through the same path the app uses, and returned the same melt fraction.

That verifies the bridge drives pycalphad correctly and does not distort its
answer. It does not validate the Al-Zn database, and no database is evidence
for an alloy it was not assessed for. The
[pycalphad equilibrium API](https://pycalphad.org/docs/latest/api/pycalphad.core.html)
documents the conditions and result shape used here.

## Where the worker runs

`runtime` chooses one of three, and the worker protocol is the same in all of
them: a request file in a directory, a response file beside it.

| | |
|---|---|
| `native` (default) | this machine's Python, named by `python` |
| `docker` | a Linux solver image, isolated |
| `wsl` | a WSL distribution, **not** isolated |

`native` is the only one where `python` and `executable` are resolved as paths
relative to the connection file. On a Linux runtime both are names on that
side's PATH, and translating them would be meaningless.

Whichever runtime it is, the worker imports this app's `g4native` - and through
it `g4engine`, `g4blocks` and `g4system` - under the Python it runs with, which
on a Linux runtime is `container_python`. Those modules import without NumPy or
SciPy for exactly that reason: a distribution's own `python3` is enough for a
worker, as it is for OpenFOAM in Ubuntu, even though the app's integrators need
both. Keep it that way when adding anything at the top of those files;
`tests/test_sparse_jacobian.py` blocks both packages and imports the worker.

That is enough for a worker whose wire holds no mesh. A worker whose wire can
hold one - meshfem, CalculiX, OpenFOAM with a patch output, OpenMC with a mesh
tally or cells to hold a temperature - reads and writes the mesh's arrays in a
file of their own beside the JSON (`g4wire`, stage 7), and needs h5py, and with
it NumPy, in the Python it runs. A connection asks for it where the worker runs
before anything runs, and is refused by name without it. A Python of the app's
own takes it from `requirements.txt`; a distribution's system Python takes it
from the distribution's packages, on Ubuntu:

```bash
sudo apt-get install python3-h5py
```

which brings NumPy with it (on Ubuntu 24.04: h5py 3.10 on HDF5 1.10, which
reads and writes the same files as the app's h5py on HDF5 2.0).

The wire's file is also read in the solver tier by readers that are not ours
(`tests/check_wire_container.py`): WSL's HDF5 1.10, above, and VTK's own
`vtkHDFReader`, which brings its own HDF5. VTK's lives in a venv of its own,
`.venv-vtk` beside `.venv-engines` (git-ignored), and never in `.venv-engines`,
whose packages the snapshots stand on. Made, from the repository's root, by:

```bash
python -m venv .venv-vtk && .venv-vtk/Scripts/python -m pip install vtk==9.7.1 numpy
```

(`.venv-vtk/bin/python` off Windows; `G4_VTK_PYTHON` names another
interpreter.) Without either reader the tier's row is SKIP, by name; with one,
it passes and names the other.

### WSL

For solvers with no Windows build at all - OpenMC is one - a WSL distribution
is the shortest route. Set `runtime: "wsl"` and, when more than one is
installed, `distribution`. `wsl_user` chooses the account and
`container_python` the interpreter, which is shared with the Docker runtime
because it means the same thing in both.

```json
{
  "runtime": "wsl",
  "distribution": "Ubuntu-24.04",
  "container_python": "/opt/conda/envs/omc/bin/python",
  "executable": "/opt/conda/envs/omc/bin/openmc"
}
```

WSL sees the same disk this app does, so nothing is mounted: reference paths
are **translated**, `C:\...` becoming `/mnt/c/...`. Only local drive paths can
be translated; a UNC or mapped network path is refused rather than turned into
a plausible path that resolves to nothing.

**The isolation the container runtime provides does not exist here.** No
read-only reference, no writable-output-only rule, no disabled network. A
solver invoked through WSL runs with the same reach over your files as you
have. Prefer `docker` where the image is available; reach for `wsl` when there
is no other way to run the solver at all, and read the case you are running.

Cleanup is weaker too. The Docker runtime names its container and removes that
exact container after a timeout; there is no equivalent here, so a solver that
outlives its timeout is terminated by killing `wsl.exe` and is not separately
hunted down inside the distribution. `wsl --terminate <distribution>` is the
blunt instrument if one ever survives.

The distribution is checked before anything is submitted to it: that WSL is
present, that it has any distribution, that the named one exists, and - when
the bridge declares a `MODULE` - that the interpreter on that side can import
it. The one refusal worth knowing is that a machine whose *only* distribution
is `docker-desktop` is reported as having none: Docker's utility VM carries no
package manager and Docker Desktop rebuilds it at will, so it is not a place to
install a solver. `wsl --install -d Ubuntu-24.04` adds a real one.

## Coupling and validation boundaries

On Windows, `runtime: "docker"` runs the native worker in a Linux solver image.
Supply an `image` already present in Docker; the app never pulls images or
starts Docker implicitly. `openfoam_docker.json` demonstrates OpenCFD 2512 and
its environment script. OpenMC supports the same runtime with the official
OpenMC image and its nuclear data.

Code and reference inputs are mounted read-only; only this invocation's output
directory is writable. Container networking is disabled, and the uniquely named
container is removed after completion or timeout. Reference paths are translated
into container paths. Additional files referenced by a solver must reside in
its mounted reference/data directory.

Docker Desktop must expose a running Linux engine. On 2026-09-06, the local
Linux engine reported version 29.6.2 and the official `hello-world` image was
downloaded and executed successfully. Startup had been blocked by inaccessible
Windows AF_UNIX sockets (`dockerInference` and `engine.sock`). Backing up both
runtime directories while Docker was stopped restored startup. This is a
workaround: the stale-socket error recurred after a later shutdown.

`repair_docker_sockets.ps1` provides a manual recovery helper for that specific
error. Quit Docker Desktop first; the script checks both directories, refuses
unrecognized contents, and renames them to backups. It never deletes Docker
images, volumes or WSL data. `-WhatIf` previews the renames. Start Docker Desktop
afterward. Related upstream report:
https://github.com/docker/desktop-feedback/issues/460

Real Docker solver runs remain **unverified**. Their image pulls failed with EOF
at `production.cloudfront.docker.com`; fetching the same image metadata URL
directly from Windows also returned a connection reset. Docker login did not
resolve it. The passing `hello-world` test establishes basic runtime operation,
not solver availability. Note that PyPI, GitHub and the IAEA all download at
full speed from this machine, and the WSL route below works, so the failure is
specific to the registry CDN rather than to the network.

**A WSL distribution has since been installed** - `Ubuntu-24.04` - which is how
OpenMC now runs here. That is a change to the machine, not only to this repo:
`wsl --unregister Ubuntu-24.04` removes it and everything installed inside it.
Docker's own `docker-desktop` utility VM was left untouched.

Reference-case bridges require `fixed_geometry: true`: this is the author's
assertion that the native mesh/model matches the app geometry and region volumes.
Subsequent geometry or composition changes are rejected. CalculiX/OpenFOAM also
reject density/mass drift; OpenMC updates density. The initial spatial mapping
and unit conventions still need inspection by the case author.

External feedback is explicit at the existing exchange cadence by default, and
a direct cyclic external dependency is rejected under that setting. Setting the
study's coupling to `picard` solves the cycle instead, by repeating the macro
step until the exchanged values stop moving — see
[Engines that need each other's answers](#engines-that-need-each-others-answers)
below. No OpenMC, CFD or FEM result is experimentally validated merely by
passing these software contracts.

Validation commands:

```powershell
.venv-engines/Scripts/python.exe tests/test_native_engines.py
.venv-engines/Scripts/python.exe tests/run_all.py
```

The real-solver checks are separate, deliberate, and need whatever each solver
needs. One command runs them all, each under the interpreter that has its
solver. It skips a check only when what the check needs is not here - asking
the adapter's own `available()` - and fails it when the solver is here and the
check breaks:

```powershell
python tests/run_engines.py              every check, then a line per bridge
python tests/run_engines.py --quick      without the ones that take many minutes
python tests/run_engines.py --list       what each check needs, and which Python runs it
python tests/run_all.py --engines        the regression tier, then all of these
```

Any one of them still runs on its own:

```powershell
.venv-engines/Scripts/python.exe tests/check_cantera_integration.py
.venv-engines/Scripts/python.exe tests/check_calculix_integration.py
.venv-engines/Scripts/python.exe tests/check_calphad_integration.py
.venv-engines/Scripts/python.exe tests/check_openmc_api.py
.venv-engines/Scripts/python.exe tests/check_openmc_transport.py
.venv-engines/Scripts/python.exe tests/check_openmc_criticality.py
.venv-engines/Scripts/python.exe tests/check_openmc_depletion.py
.venv-engines/Scripts/python.exe tests/check_openfoam_couette.py
python tests/check_coupled_openfoam.py
```

`check_openmc_criticality.py` is slow - three eigenvalue calculations, several
minutes each. `check_coupled_openfoam.py` runs a controller in a closed loop
around icoFoam and takes a couple of minutes, because every coupling sweep is
another solver run; it needs no Python package of its own, only the runtime
that `couette.json` names.

The native contract tests use labelled synthetic OpenMC/CalculiX/OpenFOAM outputs
to exercise parsers, units and failure behaviour. Real Cantera, CalculiX and
CALPHAD verification are separate as described above. Real OpenMC and OpenFOAM
runs are verified through WSL on the machine this was developed on (see
`HANDOFF.md`); anywhere else `run_engines.py` skips them until their runtimes
and data are there.

After the registry and CALPHAD work: the targeted native suite has **29 passing
tests** - container mount isolation, engine-only studies, external-temperature
coupling into internal domains, the registry's own contracts, the
catalogue-against-adapter check, and the CALPHAD composition and misspelled-phase
refusals. Three of them skip cleanly when pycalphad is absent. The full suite
passed all **19 groups**, and `scenarios/run_all.py` passed **21 scenarios and
147 checks in 473 s**. Cantera, CalculiX and the OpenMC Python API were
rechecked afterwards and still pass.

A misspelled phase name is refused rather than answered with zero. That is the
one failure mode worth stating on its own: `liquid_phases: ["LIQUD"]` would
otherwise report a melt fraction of exactly 0.0, which reads as a body that is
not melting rather than as a typo, and every other sign of life would look
correct.
