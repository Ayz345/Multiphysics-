# Roadmap

**Follow-on plan:** After stages 0–10 below are completed and their evidence is
reviewed, [SMR_ROADMAP.md](SMR_ROADMAP.md) defines stages 11–19 for a scoped SMR
analysis application, including verification, experimental validation,
uncertainty and quality assurance gates. It is a future specialization plan;
the implementation stages in this file remain the current work.

**Order of work, set 19 September 2026.** The general engine comes first: the
stages below in the order 5c, 5d, 6, 7, 7b, 8, 9, 10, then the breadth track.
The SMR specialization waits for that, and its stage 11 will say which breadth
rows it needs. Stage 5d was added at the end of stage 5c on Gate's
recommendation, and Casper approved it on 19 September 2026. On 21 September
2026, at stage 6's checkpoint, Casper moved the rest of stage 6 - its
milestones 4 to 6 - out "for now": they are **stage 6b**, below stage 6, each
with the latest point by which it has to be done. Later the same day his go
began it, as a stage of its own before stage 7.

**Direction set 12 September 2026.** This replaces `MULTIPHYSICS_ROADMAP.md`,
`problems.md`, `promplems.md` and `SIMULATION_REVIEW.md`, all four deleted in the
same commit. Those were point-in-time reviews of a direction we are no longer
taking; every defect they recorded is repaired and pinned in `tests/`, and git
history holds them if anyone needs to read one again.

There is one road here on purpose. The alternatives were considered and closed.

---

## Where we actually are

Measured on the working tree, not estimated. Re-derive any of it with the
commands in the appendix rather than trusting this table to stay true.

| | Measured |
|---|---|
| Degrees of freedom the solver advances, across all 27 shipped studies | **4 to 41**, median 8. *(After stage 5c, restated as unknowns solved, engines' meshes included: **2,502** in study 28; the old count is still 41)* |
| Largest model in the shipped corpus | 6 bodies |
| Shipped studies that use an external solver | **0 of 27**. *(After stage 5c: **1 of 28**)* |
| Shipped studies that divide any body into cells | **1 of 27** — the cooled plate; the other 26 are lumped. *(After stage 5c: 2 of 28 - study 28's pin is 7,975 nodes of an engine's mesh)* |
| Engine examples that also use an internal domain | 1 of 14 (`pellet_study.json`). *(At stage 8's opening: 2 of 25 - pellet, slab_too_hot. After stage 8: 3 of 27, the free run added)* |
| Catalog methods with no engine behind them | **72 of 82** |
| Cost of the in-process core, 1-D slab, 200 s simulated | Before stage 1: 10 cells 0.29 s → 320 cells 24.8 s, the multiplier still climbing. After: 320 cells 0.60 s, 10,000 cells 14.9 s |
| Automatic 3-D path | steady conduction, temperature only, constant *k*, three primitive shapes, binned onto ~12 cells along one axis |
| What a solver hands back | one float per quantity per body |
| Test tiers | `tests/run_all.py`, 46 regression groups; `tests/run_engines.py`, the 20 `check_*.py` files that drive real solvers, with a line per bridge. Until stage 0 nothing ran the second set |

The app is a very good lumped-parameter system simulator. That is not a
criticism and it is not the problem. The problem is that eight roadmap stages
all added depth *inside* a 0-D architecture, and the four layers that would
have to change were never touched: the scalar port, the 1-D field, the
pure-Python dense core, and the bridges that reduce a finite-element result to
a single number on the way out.

---

## What we are building

**A coupling engine.** We keep the orchestrator, the catalogue and the study
types — they are the asset and nothing here disturbs them. We replace the
*exchange bus* so it can carry mesh fields, and we let real solvers own every
PDE.

The test that decides any design question in this document:

> A user asks for the temperature field in a 3-D body. **Who computes it?**
> The answer must always be: an external solver, or an adopted finite-element
> library. Never code we wrote.

We are building the thing that makes OpenMC, CalculiX, OpenFOAM and a
finite-element backend agree about one clock, one geometry and one energy
balance. Almost nobody does that part properly, and we are already most of the
way there.

### What we are explicitly not building

- **Our own PDE solver.** No assembly routines, no element libraries, no
  preconditioners, no mesh data structure we maintain ourselves.
- **Our own CFD, FEM or transport code.** Those exist, they are better than
  ours would be, and the bridges to three of them already work.
- **More reduced-order correlations.** The catalogue is frozen — see below.

### The tripwire

The realistic failure mode is not choosing the wrong road; it is drifting onto
the other one without noticing. It starts as *"just a small 2-D solver for this
one case."*

We have already run that strategy once. Seventy-two of our eighty-two catalog
methods are hand-written implementations of published models, because each time
the answer was *we need this physics, so we will implement it.* It produced a
broad catalogue and it hit the ceiling in the table above. Doing it again one
dimension up is the same decision at a hundred times the cost, against codes
with thirty-year head starts.

**So: the moment anyone finds themselves hand-writing a stiffness matrix, a
shape function, or a linear-system preconditioner, stop and reread this
section.** Adopting `scikit-fem` or DOLFINx is this road. Writing the
equivalent of them is the other one.

---

## The architecture change, in one picture

Today, a 3-D result loses a dimension at each handoff:

```
6,612 tetrahedra   --to_field()-->   8 cells on a line   --reduce()-->   1 float
 g4volmesh.py:416                      g4engine.py:221              g4system.py:125
```

Everything downstream of that last arrow — every coupling, every goal, every
criterion — has only ever seen the float.

After stages 2 and 3, a port declares what it carries and the validator refuses
a mismatch instead of quietly reducing:

```
Port(rank="scalar")      a number per body            — today's behaviour, still the default
Port(rank="profile")     today's Field, unchanged     — the right model for a pin or a wall
Port(rank="mesh_field")  values on a named mesh       — coordinates, connectivity, cell
                                                       measures, face areas, tensor rank,
                                                       coordinate frame, geometry id
```

Reduction stops being something a bridge does on the way out and becomes an
operator the study asks for by name.

---

## Stages

In dependency order. Each stage states the condition that says it is finished,
and that condition is something you run, not something you assert.

### Stage 0 — Clear the desk *(done 14 September 2026)*

Three independent items, none of which blocks anything, all of which are cheap
and stop the repository arguing with itself.

- **The front door.** The window title says "Multiphysics System Simulator", the
  header label inside says "Geant4 Project Builder", and the app opens on the
  NAA workspace. Open on System; fix the label; move the Geant4 builder and NAA
  tools behind a Tools menu. `app.py:1216`, `app.py:1255`.

  **Amended by track S (October 2026).** The app is now two programs.
  - Multiphysics opens on the System flow. Its title bar says "Multiphysics",
    and its header keeps "Multiphysics System Simulator" until the restyle.
  - Radiation Tools opens on the Geant4 project, with both tools on its header
    and no Tools menu.
  - Stage 0's four assertions were carried over old -> new in
    `tests/test_front_door.py`; none was dropped.
  - Casper's decisions: "Radiation Tools" is the name of the Geant4 + NAA
    program; the old shortcut and `Geant4Builder.pyw` open Radiation Tools; the
    two programs do not share geometry; the launcher is `Multiphysics.pyw`.
  - Gate's decision under Casper's delegation: Multiphysics hosts what it needs
    to set Geant4 as an engine (track S, S2b).
- **A second runner tier.** `tests/run_all.py` runs 43 `test_*.py` files and
  none of the 20 `check_*.py` files — which are exactly the ones that drive
  OpenMC, OpenFOAM, CalculiX, Cantera, pycalphad and Geant4. Add a tier that
  skips cleanly when a solver is absent and fails loudly when it is present and
  broken.
- **Honest qualification.** `check_qualified_studies.py` refines only
  `schedule.dt` and `nodes`/`cells`. For a lumped study there is nothing spatial
  to refine, so it measures time-step error on a non-stiff ODE and reports a
  band of 1e-11 % in the same column as the plate's 0.0324 %. Say so on the face
  of the result: *resolved in time; no spatial discretisation to refine; the
  dominant error in this study is the lumped-body assumption.*

> **Done when** one command reports the state of all six bridges; the first
> screen a user sees is the System workspace; and the qualification table
> distinguishes "resolved" from "nothing to resolve" and names the governing
> assumption.

**Done.** All three conditions hold.

| | Measured |
|---|---|
| One command reports every bridge | `python tests/run_engines.py` runs the 20 `check_*.py` files, each under the interpreter that has its solver, and ends with a line per bridge. On this machine Cantera, pycalphad, CalculiX, meshfem, OpenFOAM, OpenMC and Geant4 all pass: 15 of 15 solver checks, and the four numerics checks beside them. `python tests/run_all.py --engines` runs it after the regression tier |
| Skipped cleanly, failed loudly | A check is skipped only when what it needs is not here, and that is decided by the adapter's own `available()` in the check's own interpreter - so "is OpenMC here" has one answer, not two. A check whose solver is here and which fails is a failure, printed with its last lines, and the runner exits 1. `tests/test_engine_runner.py` pins both halves with stand-in checks and needs no solver |
| The first screen is the System workspace | The app opens on System model, the header says "Multiphysics System Simulator" as the window title does, and the Geant4 project builder and the NAA workspace are under Tools, whose button names whichever is open. `tests/test_front_door.py` builds the real window |
| The table tells resolved from nothing-to-resolve, and names the assumption | `Estimate.space()` is `refined`, `lumped`, `unrefined`, or unknown, read off the compiled model, and the converge summary says it in words. The sweep over the shipped studies prints it per file - 1 refined, the plate, and 26 lumped - and says of the lumped ones that their bands are time-step error and that what limits them is the lumped-body assumption. A body on cells that no ladder refined fails the sweep, and so does a file that cannot say |
| Suites | `run_all.py` 46 of 46; 22 scenarios with 153 checks; 27 of 27 qualified study files; every check in `run_engines.py` |

Two things beyond the plan:

- *The side channel stopped publishing false shapes.* Stage 2 kept groups that
  are several numbers rather than cells off the declared ports and left the old
  side channel publishing them. `CoupledModel.outputs` now writes a profile
  only where the owning domain has cells. All 27 studies give identical
  numbers, samples and step counts; the 19 recorded "profiles" that went, in
  studies 01-05, 11, 15, 17 and 19, were defect pairs, precursor groups, gating
  variables and inventories laid out along a depth that is not there.
  `NoShapeWhereThereAreNoCells` in `tests/test_typed_ports.py` pins it.
- *`Estimate.qualified()` did not change.* A meshed wall refined only in time
  still qualifies - `test_successful_time_refinement_still_qualifies` says so on
  purpose - and the new word is stated beside the verdict rather than folded
  into it. The sweep over the shipped set is where a mesh nobody refined is a
  failure.

### Stage 1 — NumPy and SciPy in the core *(done 14 September 2026)*

Lift the stdlib-only rule. It is the single policy that makes the goal
arithmetically impossible, and both packages are already installed on this
machine and already used by the engine worker.

- `lu_decompose`/`lu_solve` (`g4system.py:1030`) → `scipy.sparse.linalg`.
- `_jacobian` (`g4system.py:2330`) builds a **sparse** matrix. The sparsity
  pattern is not a guess: the block graph already knows which blocks touch which,
  and each block already declares its own state. Colour the pattern and the
  *n* full-model evaluations collapse to a handful.
- `_rhs` returns arrays rather than lists.

The guardrail is `tests/test_equiv.py` — "domains reproduce the old monolith
exactly." If it stops printing `EQUIVALENT`, the port is wrong.

> **Done when** the 320-cell sweep that takes 24.8 s finishes under 1 s, a
> 10,000-cell 1-D problem runs at all, and `test_equiv.py` still says
> `EQUIVALENT`.

**Done.** All three conditions hold, measured on this machine.

| | Before | After |
|---|---|---|
| 320-cell plate, 200 s simulated | 24.8 s | 0.60 s |
| Steps it takes, accepted / rejected | 798 / 5 | 798 / 5 |
| Worst relative difference in any cell, against the code before stage 1 | — | 9.4e-14 |
| 10,000-cell plate, 200 s simulated | refused: the bar was capped at 400 cells, and a dense Jacobian would hold 10⁸ entries | 14.9 s, 798 / 5 steps, 5 evaluations per Jacobian |
| `tests/test_equiv.py` | 0.000e+00 | 0.000e+00 |
| `tests/run_all.py` | 42 of 42 | 43 of 43 |
| `scenarios/run_all.py`, `check_qualified_studies.py`, `check_qualified.py`, `check_manufactured.py` | pass | pass: 153 scenario checks, 27 of 27 study files |
| Real solvers: Cantera, CalculiX, meshed heat, stateful restart, cooled component, OpenMC coupled transport, OpenFOAM coupled loop | pass | pass; the OpenFOAM loop in the same 23 sweeps, flow error 1.4e-9 |

What changed:

- The integrators work on arrays. Every block is still handed a list of floats
  and hands one back, so no block had to change to be carried along, and `rk45`
  and `rk4` are the list code to the last bit: `tests/test_sparse_jacobian.py`
  keeps the old integrators and compares against them.
- `W = I - hγJ` is factorised by LAPACK up to 64 states and by SuperLU above
  that, dense or not. OpenBLAS starts threads for mid-sized factorisations, and
  on this 32-core machine a 320-state one took 140 ms that way against 2.4 ms in
  SuperLU.
- A Jacobian is built on a declared structure. `Block.jacobian_pattern()` and
  `Domain.jacobian_pattern(model)` say which states each derivative reads; the
  system adds what the wiring implies, groups states that share no derivative
  (Curtis–Powell–Reid colouring) and perturbs each group at once. A chain of
  cells is three groups at any length. Every structured Jacobian is checked
  against one more evaluation along a mixed direction; a structure that fails is
  dropped for the rest of the run and the result says why. `jacobian = "dense"`
  in a schedule turns it off, and `Result.jacobian` records which was used.
- The conduction bar computes its faces as arrays and builds its geometry once,
  and its 400-cell cap is gone.

Three corrections to the plan above, found by doing it:

- *"The block graph already knows which blocks touch which"* bought nothing.
  Every shipped study keeps all of its state inside one `CoupledModel` block, so
  the structure had to come from the domains inside it, not the graph around it.
- *"Already used by the engine worker"* was the wrong way round, and it was the
  one regression this stage caused. A solver worker runs under its runtime's own
  Python - OpenFOAM's is Ubuntu's `python3` - and imports `g4engine`, which
  imports `g4blocks` and `g4system`. That was the reason for the stdlib-only
  rule, and nobody had written it down. `check_coupled_openfoam.py` failed on
  the first import. The modules now import without NumPy and SciPy, `System.run`
  refuses by name without them, and a test blocks both and imports the worker.
- The indicator at the bottom of this file did not move: the most capable
  shipped study still advances 41 states. Stage 1 changed what the solver can be
  asked, not what any study asks it, which by this file's own rule means it did
  not advance the product on its own. It is what stages 2 to 5 stand on.

What it does not do, and where the time goes now:

- Structure is used only where every domain in a model declares one - today
  `heat.stack_1d` and `convection.wall_film`, which is one shipped study. Every
  other model is dense: correct, faster than before, but one evaluation per
  state. Declaring structure domain by domain is not the plan; stage 5 is.
- Even where every domain declares, a derivative that reads a whole profile - a
  lumped consumer of a stack's mean temperature - is a dense row, and a dense
  row leaves nothing to group.
- At 10,000 cells the linear algebra is no longer the cost. Profiled,
  `CoupledModel.outputs` takes 23 of 42 seconds: it runs twice per evaluation
  and builds a profile `Field` each time that nothing inside the integration
  reads. Finite checks on Python lists take 10 more, and SuperLU's 803
  factorisations 3 - one per step, because W is refactorised whenever h moves.

### Stage 2 — Make the port polymorphic *(done 14 September 2026)*

The highest-leverage change in the codebase, and the one everything after it
depends on.

`Port` gains `rank` (`scalar` / `profile` / `mesh_field`), `support` (body,
face, cell) and `frame`. `System.validate` already checks quantity, unit and
scope; extend it to check rank, support and frame, and make a mismatch a
**refusal** rather than a silent reduction. `scalar` is the default, so every
existing study is unaffected.

> **Done when** a block can declare a temperature *field* output and another
> block consumes it with no reduction anywhere in between, and all 27 shipped
> studies produce the same numbers they do today.

**Done.** Both conditions hold.

| | Measured |
|---|---|
| A block declares a temperature field output, and another consumes it unreduced | The cooled plate publishes `temperature.profile@Wall`. A block wired to it receives the wall's 20 cells - bit for bit the state, with their measures and their direction - and finds the same peak the stack reports about itself |
| All 27 shipped studies: every final number, recorded field, sample count and step count | Identical to the code before stage 2, 27 of 27. The one new recorded field is the plate's temperature profile |
| A real engine through a profile port | The OpenMC coupled loop now takes its per-cell temperatures on a declared `temperature.profile@Fuel` wire, and closes in the same 5 sweeps with the same residual and the same transport-cell temperatures |
| Cost | 380.1 s against 373.6 s for all 27 studies, run side by side: +1.7 % |
| Suites | `run_all.py` 44 of 44; 22 scenarios with 153 checks; 27 of 27 qualified study files; manufactured solutions at orders 1.997, 1.994 and 2.001; and every engine check - Cantera, CalculiX, meshed heat, stateful restart, cooled component, the OpenFOAM coupled loop, the coupled burn, qualification, and the OpenMC coupled transport - passes |

What changed:

- `Port` has a `rank` - `scalar` by default, or `profile` - and optional
  `support` (`body`, `face`, `global`) and `frame`. A profile port carries a
  `Field` whole. Each rank is a class that knows how to check, pass, relax,
  compare, pack and record its values, so the code that moves values - inputs,
  algebraic loops, iterated couplings, restart records, results - never looks
  inside one.
- `System.validate` refuses, as errors: a profile into a number without a
  reduction named on the wire, a number into a profile, a reduction where there
  is nothing to reduce, an offset on a profile, two quantities on a profile
  wire, two supports or two frames. A wire names its reduction with `reduce=` -
  `sum` for an amount, `mean`, `max` or `min` for a value at a place - and a
  reduction that does not fit what the cells hold is refused when it is asked.
- The coupled model publishes `quantity.profile@region` for every body it
  solves as cells, and takes a heat profile where a domain can place one. Every
  engine publishes a profile port beside each answer it gives for a body, and
  offers an optional profile input beside each thing it needs there. The
  compiler wires a profile beside its number wherever both ends have one: model
  to engine, engine to engine, engine to model.

Four corrections to the plan above, found by doing it:

- *"`System.validate` already checks quantity, unit and scope"* was not true.
  It checked quantity and unit, as warnings, and never scope. Those scalar
  warnings are unchanged - existing studies convert with a wire's scale - and
  the new shape checks are refusals from the start.
- `mesh_field` is not a rank yet. A rank with no value to check is only a name;
  stage 3 adds it as one more `Rank` class. `support` is `body`, `face` or
  `global`, because a cell is what a profile *is*, not where it lives.
- Several slots are not cells. The first version declared a profile port for
  every state group wider than one, which turned a vacancy and an interstitial
  concentration, a neutron population and its precursors, and a cell
  membrane's gating variables into profiles along a depth - shapes that looked
  entirely plausible and described nothing. Profile ports now exist only where
  the owning domain can say where its cells are. The old side channel went on
  publishing those false shapes after this stage; stage 0's clean-up stopped
  it, nine studies lost recorded fields that described nothing, and no number
  moved.
- The first check of the real OpenMC loop proved nothing. Its temperature was
  arriving from another engine, on the side channel the change had not reached,
  and identical numbers are what an unused path produces too. Engines
  publishing profiles came after that, and the loop was run again through a
  wire confirmed to carry it.

What it does not do:

- The side channel - `field_out`, `field_in`, a shape found behind a number -
  is still there, as the fallback for hand-built systems and for shapes that
  reach the model through a surrogate. Stage 4 retires it, once bridges return
  fields on ports of their own.
- A profile is still one line through one body. Stage 3 gives fields a geometry.
- The indicator at the bottom of this file did not move: 41 states. Stage 2
  changed what can travel on a wire, not what any shipped study asks for.

**Review corrections, 15 September 2026.** A review of this stage
(`problems.md`) found four contracts that were declared and not enforced. All
four are enforced now, with tests in section 4 of `tests/test_typed_ports.py`:

- A field is held to the direction its ports declare. Two ports agreeing about
  `frame` had proved nothing about the value between them, and a radial field
  crossed a depth wire and was read.
- A required profile that its producer was asked for and did not send stops
  the run - told apart from an engine not yet called and from an algebraic
  loop's first seed.
- An iterate that changes its kind, direction or body is refused, and a change
  of cell measures counts in the residual, so no loop can call a field
  converged while what it describes is changing.
- A reduction checks the field it reduces.

All 27 shipped studies give identical numbers, fields and step counts;
`run_all.py` passes 46 of 46, the 22 scenarios all 153 checks, and
`run_engines.py` 20 of 20.

### Stage 3 — Give fields a geometry *(done 15 September 2026)*

Keep today's `Field` as `profile` — it is a good abstraction for a pin, a wall
or a burnup gradient, and it stays a first-class rank. Add `MeshField` beside
it: real coordinates, a geometry identifier, connectivity, cell measures and
face areas, tensor rank, and a coordinate frame.

Then the mapping layer, which is the real engineering in this road: two solvers
will mesh the same body differently and they still have to agree about the same
watt. Conservative mapping for extensive quantities, consistent interpolation
for intensive ones. **Evaluate preCICE before writing our own** — it exists for
exactly this and the adapters would still be ours.

> **Done when** two solvers holding different meshes of one body exchange a heat
> flux and the integrated power balances to solver tolerance, checked by the
> conservation ledger that already exists.

**Done.** The condition holds, in `tests/check_mesh_exchange.py`.

| | Measured |
|---|---|
| Two solvers, two meshes of one body | OpenMC 0.16 tallies heating over a cylindrical mesh through the 40 cm fuel pin: 1,280 bins, 4 rings by 8 sectors by 40 slices. CalculiX 2.23 solves conduction on gmsh tetrahedra of the same pin: 7,975 nodes, 30,714 elements |
| They exchange heat | OpenMC's 14.9679566 W, carried by preCICE 3.4.0 with `scaled-consistent:rbf`, read back out of the deck CalculiX actually ran: loads on all 7,975 nodes summing to 14.9679566 W, and no heat spread evenly |
| The integrated power balances, in the ledger | the carry's `transfer_balance` at rounding - 0.0 in some runs and 1.2e-16 in others, as preCICE's RBF solve differs in its last bit; CalculiX's own `energy_balance` 1.35e-9 - the heat put in against what its reactions carried out through the held surface. Both are catalogued residuals and both are in `Result.balances`. The carry's zero is exact by construction of the scaling; what measures the interpolation is that its integral was 0.537 % low before it was scaled. Carried `conservative:rbf` instead, CalculiX closes to 2.3e-9 |
| The solved field comes back on its own mesh | nodal temperature on CalculiX's mesh, recorded as a field; peak 0.12 mm off the axis at z = +0.3 cm, as a pin with leakage at both ends should have |
| Suites | `run_all.py` 47 of 47, with `test_mesh_fields.py` new; 22 scenarios with 153 checks; `run_engines.py` 21 of 21, nothing skipped - Cantera, pycalphad, CalculiX, meshfem, OpenFOAM, OpenMC's eight, preCICE, Geant4 and the five numerics checks, among them every check that crosses the meshfem and OpenMC bridges stage 3 changed |
| All 27 shipped studies | identical to the code before stage 3 in every final number, recorded field, sample count and step count, compared exactly against a clean export of `81ba67a` with `tests/study_snapshot.py` |

**preCICE was evaluated before anything was written, and adopted.** On this
app's own meshes of the fuel pellet it kept every conservative sum to rounding,
and carried a density `scaled-consistent` with a partition-of-unity RBF to
0.42 % RMS at interior nodes on 1,536 points onto 1,524 vertices and 0.10 % on
12,288 onto 13,616, in milliseconds per exchange after half a second of set-up.
Writing our own would have meant point location, barycentric weights and
radial basis functions - shape functions, which the tripwire above names. The
full measurement is in `ENGINE_INTEGRATIONS.md`, *Values on a mesh, between
two meshes*.

What changed:

- `g4meshfield`: a `Mesh` - geometry identifier, frame, support, points, one
  cell type, measures computed from tetrahedra and triangles and checked when
  stated, named faces with their areas - and a `MeshField` on it, `total` or
  `local`, at cells or points, of 1, 3 or 6 components. Standard library only,
  so a solver worker can unpack one.
- `g4system`: a `mesh_field` rank, one more `Rank` class. A reader that holds a
  mesh of its own says so (`Block.input_mesh`), and a value arriving on any
  other mesh crosses only by the mapping its wire names (`Connection.map`,
  `constraint:method`); validation refuses a map on any other wire and a
  profile turning into a mesh field or back. The review's lessons applied from
  the start: the field is held to its port's frame and support, a required one
  has to arrive, an iterate on another mesh is refused, and a reduction checks
  what it reduces. Every carry's residual is recorded as
  `<block>.<port>.transfer_balance`.
- `g4mapping` keeps the contract - which constraint fits which kind, the
  scaling, the residual measured on what came back - and `g4precice` runs
  preCICE in WSL as two participant processes, one serial-explicit window per
  carry. Without preCICE a mapped study is `Unavailable`.
- Engines: an adapter says what it answers or takes on a mesh and which mesh it
  solves on; requests and responses carry mesh fields as JSON, and a response's
  amount on a mesh has to sum to its number. The compiler wires a mesh port
  between two engines only when the consumer names the map, and refuses the
  study otherwise.
- Two bridges, only as far as the condition needed; stage 4 does the rest.
  OpenMC publishes a heating tally over a mesh as watts at bin centres with
  bin volumes. meshfem meshes the body in the app once, solves on that mesh as
  given, takes heat as nodal loads, answers temperature on the mesh, and
  reports `energy_balance` from CalculiX's reactions.
- The catalogue gained a quantity, `transfer_balance`, and meshfem offers
  `energy_balance`. No capability, method, study file or engine bridge was
  added; preCICE is not a solver.

Five corrections to the plan, found by doing it:

- *"Conservative mapping for extensive quantities"* is exact and lumpy. At
  comparable resolutions conservative mapping put 26 % to 65 % RMS error on the
  density at interior nodes, and nearest-neighbour left 721 of 1,524 vertices
  with nothing. Carried into CalculiX, a conservative carry more than doubled
  the pin's peak temperature rise against a scaled-consistent one - 3.4 K
  against 1.4 K - from lumps of heat, not physics. So there are three
  constraints, not two: an amount that feeds a field solve wants
  `scaled-consistent`, which keeps the total exact by scaling a smooth
  interpolation.
- *"Evaluate preCICE"* was an evaluation of a library that couples processes,
  not of a function that maps arrays, and four things had to be found: it has
  no Windows build; two participants in one Python process hang; its default
  partition-of-unity clusters failed on 13,616 vertices; and it writes a
  profiling folder into whatever directory it was started from. All four are
  handled and recorded.
- CalculiX's reaction at a held node does not include the load placed on that
  node. A closure that sums reactions alone read 125.5 W of 250 leaving the
  pellet. And CalculiX reads a number from at most twenty characters: the first
  real run stopped on `6.9945002552076547e-05`.
- *"Checked by the conservation ledger that already exists"* means its
  collection, not its domain. `conservation.ledger` accounts for bodies the
  internal model integrates, and neither body here is the model's; what closes
  is the ledger's other half - catalogued residuals gathered into
  `Result.balances` - fed by the carry and by the solver's own balance.
- The first version of the check found the deck to read back by taking the
  newest one in a shared folder, which another check could have written a
  moment later. Verify the path: each run now has a folder of its own and
  exactly one deck in it.

What it does not do:

- Heat goes one way, from the transport to the conduction. Temperature back
  onto OpenMC's cells, and every other tally on its real filter geometry, are
  stage 4's.
- A body is meshed from the geometry as it stands at the start of a run, so a
  moving body is not re-meshed. Surface meshes are accepted and have not been
  verified against a solver. Mapped values arrive at the target's points.
- The indicator at the bottom of this file did not move: 41 states, and 0 of
  27 shipped studies use an external solver. Stage 3 made two real solvers
  agree about one body in a check, not in a shipped study - the study files are
  frozen - and the number moves when stage 8's scenario ships.

**Review corrections, 15 September 2026.** A review of this stage
(`problems_stage3.md`) found three contracts that the demonstration never
exercised. All three are closed, with tests in section 5 of
`tests/test_mesh_fields.py`:

- A mesh's identity left out its stated measures, so two clouds at the same
  places holding different amounts of body counted as one mesh: an iterate
  whose weights changed read as settled, and a reader was handed values
  weighted for the other cloud without a mapping. Identity is now everything a
  value on the mesh depends on, faces and their areas included.
- The mapping cache was keyed on the source object, and a field's values were a
  public list, so a field changed in place was answered with the previous
  carry and its closed residual. Meshes and mesh fields are immutable values
  now, and the cache is keyed on the field's content regardless.
- `scaled-consistent` divided by an integral that a signed field can make zero.
  It now has a stated domain - each component's net integral at least a tenth of
  its absolute integral, and an interpolated integral of the same sign - and a
  field outside it is refused towards `conservative` or `consistent`.

`g4system.py` did not change. The mesh-field suite passes 49 of 49; the rest of
the verification is recorded with the resolution in `problems_stage3.md`.

### Stage 4 — Stop reducing in the bridges *(done 16 September 2026)*

This was Stage 1 item 7 of the old roadmap. It was correctly diagnosed there,
prescribed there, and then five further stages were built on top of it while it
stayed open. It is the cheapest large win on this list.

- `solve_calculix` (`g4native.py:1630`) returns nodal temperature and the full
  stress tensor, not `von_mises()` then `max()`.
- `solve_openfoam` returns patch fields, not selected final columns.
- `solve_openmc` returns tallies carrying their real filter geometry, and its
  uncertainty stops summing bin variances without their covariance.
- `reduce_values` (`g4native.py:1664`) becomes a downstream operator the study
  names — `max`, `volume_mean`, `surface_mean`, `probe(x,y,z)`.

> **Done when** a CalculiX run's von Mises field can be probed at a location,
> and asking for its maximum is visibly a choice recorded in the study file.

**Done.** The condition holds, in `tests/check_calculix_field.py`.

| | Measured |
|---|---|
| A CalculiX run's von Mises field | a quarter of a thick-walled tube under 100 MPa of internal pressure - `examples/engines/tube.inp`, 53,180 linear tetrahedra on 10,542 nodes, written by `make_tube_case.py` - comes back as the stress tensor, the von Mises stress and the displacement at every node, in 3 s. Nothing is reduced in the bridge. The tube is the case because Lamé's solution for it is exact in three dimensions |
| Probed at a location | `"reduce": "probe(0.0106066017178, 0.0106066017178, 0)"`, mid-wall, gives 1.07364e8 Pa against Lamé's 1.07917e8, -0.51 %. preCICE interpolates linearly inside the tetrahedron the place is in, and the check recomputes that interpolation itself: equal to 3.4e-13 |
| Its maximum, visibly a choice in the study file | `examples/engines/tube_study.json` holds `"reduce": "max"` on a goal, beside the probe and `"surface_mean(INNER)"`. Reopened, compiled and run, the maximum is the field's largest node exactly, 2.37291e8 Pa - +1.70 % against Lamé at the bore, and 2.21 times the probe where Lamé says 2.16. The same goal naming no number is refused when compiled |
| The field against the exact solution | displacement within 0.49 % at every one of the 10,542 nodes; the von Mises stress's volume mean within 0.25 %; its mean over the bore 4.67 % low, because a nodal stress is averaged over tetrahedra that all lie further out, where the stress is lower |
| OpenFOAM, patch fields | Couette flow's mass flow is the outlet patch's 40 face fluxes as icoFoam wrote them, not a function object's final column: 0.005 kg/s against the exact rho U h d / 2 to 2.7e-13, and the velocity through each face the linear profile at that face's own height to 8e-13. The converged control loop around it still lands on its fixed point, the flow 1.4e-9 kg/s off |
| OpenMC, real filter geometry | flux and power density over the pin's 1,280-bin cylindrical mesh come back as values at the bins' centres with the bins' volumes, not only heating. Their means by volume are the cell tallies' numbers to 1e-9, and a bin's flux recomputed from the statepoint is the field's exactly |
| OpenMC, uncertainty | the pin's heating now carries the deviation of the tally over the whole body, 0.0722 W, recomputed from the statepoint. The quadrature sum the bridge used to report said 0.0783 W, and the bins' deviations summed - a bound whatever the correlation - 0.214 W. Where no tally covers the whole body the bound is reported, and the log says it is one |
| Temperature back onto OpenMC's cells | a temperature on 3,973 tetrahedra reached the segmented pin's 8 transport cells as each cell's mean by volume, OpenMC's own geometry placing each tetrahedron. The model OpenMC ran held the check's own recomputation to rounding, within 0.21 K of a linear field's exact slice means; and through a compiled study, the field CalculiX solved reached OpenMC's cells on a wire with no map |
| Suites | `run_all.py` 48 of 48, with `test_reductions.py` new; 22 scenarios with 153 checks; `run_engines.py` 23 of 23, nothing skipped, with `check_calculix_field.py` and `check_openmc_fields.py` new and every check that crosses the CalculiX, meshfem, OpenFOAM and OpenMC bridges among them |
| All 27 shipped studies | identical to the code before stage 4 in every final number, recorded field, sample count and step count, compared exactly against a clean export of `28a32bd` with `tests/study_snapshot.py` |

preCICE was adopted in stage 3 for mappings, and a probe is one: a consistent
carry onto a mesh of one point. Writing the interpolation here would have meant
point location and a linear element's shape functions, which the tripwire above
names.

What changed:

- `g4reduce`: one grammar for a number of a field - `sum`, `mean`,
  `volume_mean`, `surface_mean`, `surface_mean(face)`, `max`, `min`,
  `probe(x, y, z)` with an optional `:method` - held to the field's kind the way
  a mapping is. The largest value, a mean or a value at a place of amounts per
  location depends on how finely the body was cut, and is refused; so is the
  sum of values at places. A probe further from every point than the mesh's
  largest cell is across is refused as outside the body.
- A goal names its number (`Goal.reduce`), and the compiler builds a
  `g4blocks.Reduction` after the field, named for the quantity, the body and the
  rule; the goal's answer is read from that block and from nothing else. A goal
  on a value an engine answers on a mesh that names no number is refused. A
  wire's `reduce` takes the same grammar. The interview's goal dialog has a
  *Which number* box.
- The catalogue says how many numbers one value of a quantity is, and gained
  `stress`, the tensor, with six. A tensor gets a mesh port and nothing else -
  no scalar port, no profile - and a response may answer it without a number.
  Several fields in a response share one mesh, sent once.
- A mesh may carry the triangles that cover each named face, which weigh a
  mean over the face; gmsh's are kept by `g4volmesh`, and CalculiX's come from
  the deck's element-face surfaces. They are part of the mesh's identity.
- CalculiX: the bridge adds output requests before the deck's last `*END STEP`,
  reads the mesh the deck states - nodes, elements, sets and surfaces, in the
  body's frame from a stated `origin` - and returns every wanted quantity at
  every node from the `.frd`. A brick's volume is the one CalculiX prints. A
  connection that still names a `reduction` is refused, and told where the
  choice went.
- meshfem always answers on the mesh it solved, and the number beside the field
  is made from it by the app; the profile it also sends is held to that number.
- OpenFOAM: an output names a field and a patch - and whether each face holds
  an amount or a value, which is never guessed - and comes back at every face,
  read from the case's own polyMesh and the time directory the solver wrote at
  its end. A zeroGradient patch's faces hold their cells' values. A function
  object's column is still accepted, as a number the case was configured to
  compute.
- OpenMC: a flux or a power density on a mesh tally; a profile's uncertainty
  from the tally over the whole body, or the bound; and a temperature on
  someone else's mesh averaged onto the transport cells a connection names,
  with the engine taking the field as it arrives (`Adapter.mesh_as_given`), so
  no map is named or allowed.

Six corrections to the plan, found by doing it:

- *"An operator the study names"* belongs on the goal, not on the bridge's
  output. One field holds several numbers a study may want at once - the peak
  and the value at a bolt hole - and one output port holds one number.
- *"`probe(x,y,z)`"* is an interpolation, which is a shape function if it is
  written here, so it is preCICE's. It has an error of its own, and names it:
  `linear-cell-interpolation` by default, anything else stated.
- *"Nodal temperature and the full stress tensor"* are CalculiX's extrapolation,
  not what it computed. Its integration-point stresses in the `.dat` are the
  formula to seven figures; its nodal ones in the `.frd` have six, read a
  uniform stress 4e-5 low on a linear brick, and under-read a steep gradient at
  a surface. The nodal field is taken because it is the one with a mesh around
  it, and the limits are recorded where it is checked.
- *"The full stress tensor"* has no one number and no line through a body, so a
  quantity had to say how many components it has before a bridge could return
  one.
- *"Stops summing bin variances without their covariance"* cannot be done from
  a statepoint: it keeps no covariance between bins. The tally over the whole
  body is the only exact source; without one, the bins' deviations summed are a
  bound. The old quadrature sum was neither - here it read 8 % above the real
  deviation.
- *"Temperature back onto OpenMC's cells"* could not place mesh nodes: a node on
  the fuel's surface is in no cell by OpenMC's own rule, and a quarter of a
  pin's nodes are on its surface. Each mesh cell is placed by its centre.

What it does not do:

- The side channel - `field_out`, `field_in`, and the provider lookup that
  finds the shape behind a surrogate's number - is not retired. It still
  carries a profile into the coupled model behind the number a surrogate
  hands it. Replacing it means wiring profile ports into the model, which
  changes how a loop between an engine and the model is found; it belongs with
  stage 5, where those profile domains become one backend.
- A number is named on a goal or a wire. A coupling the resolver derives still
  reads an engine's own number - an amount's sum, a value's mean - and a
  criterion cannot name one; field-aware criteria are stage 7's.
- OpenFOAM's patch fields are read, not its cell fields, and the cavity
  examples still read a function object's column. OpenMC's mesh fields carry
  no per-bin uncertainty, and a cell-filtered tally is not published on a mesh.
  Quadratic CalculiX elements are refused. A probe within one cell of a surface
  is answered from the nearest cell.
- The indicator did not move: 41 states, and 0 of 27 shipped studies use an
  external solver. The study files are frozen until stage 8.

**Review corrections, 17 September 2026.** A review of this stage
(`problems_stage4.md`) found two results that could be wrong without an error.
Both are closed, with tests in section 6 of `tests/test_reductions.py`:

- A named number's block was named from the body's name made safe for a block,
  with only the rule hashed into it, so two bodies whose names differ only in
  punctuation - `Body-A` and `Body_A` - shared one block, and the second body's
  goal read the first body's answer. The name now carries a digest of the
  quantity, the body and the rule as written, and a block is shared only when it
  is the same number. Writing the test for that found the same fault one layer
  down, older than this stage: a number stated for `Wall_A` was wired from the
  constant block already made for `Wall-A`. A constant is now shared only when it
  holds the same value.
- OpenFOAM coordinates were always read from `constant/polyMesh`, so a field at
  the final time of a case whose mesh had moved, or whose topology had changed,
  was placed where the mesh used to be. The bridge now reads each mesh file from
  the instance OpenFOAM itself would - the latest time directory at or before
  the final time that wrote it, else `constant` - and refuses a compressed mesh.

### Stage 5 — Adopt one general finite-element backend *(done 17 September 2026)*

Then *collapse* physics into it rather than adding beside it. Heat, species
transport, electric potential and linear elasticity are the same assembly with
different coefficients.

Evaluate in this order:

| Candidate | Why | Against |
|---|---|---|
| **`scikit-fem`** | pip-installable, NumPy/SciPy only, in-process, no Docker or WSL; after stage 1 the dependency is already there | smaller, no built-in parallelism |
| **DOLFINx** | the real thing; PETSc, proper scaling | heavy install, MPI, a second runtime to manage on Windows |
| **MFEM** | high order, strong AMR | C++-first, thinner Python story |

Start with `scikit-fem`. Move to DOLFINx when a scenario demands scale, not
before.

*(The trigger, measured at stage 7's milestone 3.)* Move to DOLFINx when a
study needs `g4fem` to solve more than about 1e5 points at once. On this
machine its steady solve took 5.4 s at 27,435 points and 102 s at 98,328 (5.8
GB), and 95.5 s of that was SciPy's direct `spsolve`, not the assembly (5.5
s). It is the first of the four walls stage 7 measured - wire, mapping,
backend, store - and the only one below 1e6 points.

The measure of this stage is that the amount of physics we *maintain* goes
**down** while what the app can do goes up — the opposite of the last eight
stages. `heat.stack_1d`, `species_field.transport_1d` and
`joule_heating.spatial_1d` should end up as one backend at `ndim=1`.

> **Done when** those three domains are one assembly, their existing regression
> numbers are unchanged, and the same code runs at `ndim=3`.

**Done.** The three conditions hold, in `tests/test_fem_backend.py`,
`tests/domain_snapshot.py` and `tests/check_fem_calculix.py`.

| | Measured |
|---|---|
| The backend | `scikit-fem` 12.0.2, adopted as `g4fem.py`: NumPy and SciPy only, in-process, `pip install`ed. It was evaluated first and nothing in it fell short, so DOLFINx and MFEM were not reached |
| Those three domains are one assembly | `heat.stack_1d`'s conduction bar, `species_field.transport_1d`'s diffusion and `joule_heating.spatial_1d`'s current through a body each call `g4fem.Operator` on the one stack the temperature is solved on. A test counts the calls a run makes and checks that every mesh was made by the heat and every operator built on one of those. The three hand-written copies are gone: 20 discretisation formulas - three shells' volumes, face areas and conductances, the fixed and convective faces, Fick's face flux and its surface, three shells' series resistances - became 10, a stack's area, coordinate and scale for each shape and one series film, and none is shape-specific at ndim = 3 |
| Their existing regression numbers are unchanged | every test in `run_all.py` and every scenario passes with no expected number changed. `tests/domain_snapshot.py` runs the three domains through 21 cases their own tests build - every shape, every kind of face, k(T) and cp(T), composition, contacts and a live gap, diffusion and flow, current in series and in parallel - on the code before and after: 18 agree to rounding, the largest difference 3.0e-12 of a signal's own peak and 1.3e-13 in any heat case, with every accepted and rejected step count the same. The other three are two old results that were wrong, below |
| The same code runs at ndim = 3 | `g4fem.Solid` puts the same `Operator` on linear tetrahedra. A held slab is a straight line at every vertex to 2.8e-12 K across 300 K, its heat `kA dT/L` to 3.7e-14 and its resistance `rho L/A` to 2.9e-15, and matter crossing it is the same operator with a diffusivity. A quarter tube's radial conduction converges at second order - RMS error 0.46 K then 0.12 K across 400 K, heat 0.72 % then 0.18 % - and solves on gmsh's own mesh of a tube from `g4volmesh`. A heated slab cooled by a film on one face, run on the app's own `ros2` integrator with the operator's pattern as its sparse Jacobian (81 states, 22 evaluations per Jacobian), settles within 1.9e-3 of its rise of the analytical profile, and every watt made leaves by the film to 3.4e-10 |
| Against another finite-element code | one gmsh mesh of a tube, 5,158 nodes and 23,545 tetrahedra, solved by CalculiX from the deck the app writes and by `g4fem` from the same elements: held faces, a uniform source, and a source placed node by node. The two agree at every node to the seven figures CalculiX prints - 5.0e-5 K at 700 K - and 2.2e-8 K beyond them at worst. The backend's own heat balance on that mesh closes to 6.2e-15 |
| Speed | slower, and said so. Old code then new, back to back, on the same steps: the cooled plate at 40 cells 0.44 s and 0.49 s, at 320 cells 0.82 s and 0.88 s - the operator is 3 % of that run, the rest the domain machinery around it; species cases from the snapshot about 25 % slower (6.3 s and 8.0 s, 1.8 s and 2.25 s); a current along a body 18 %; and a current through one 1.8 times (2.95 s and 5.4 s), because a steady solve at every evaluation replaced ten additions. Small solves are dense, as the integrators' are, and built once: the first version assembled a sparse matrix and an operator at every evaluation and took three times as long, measured under the same load |
| Suites | `run_all.py` 49 of 49, with `test_fem_backend.py` new; 22 scenarios with 153 checks; `run_engines.py` 24 of 24, nothing skipped, with `check_fem_calculix.py` new and every check that compiles a study with a stack among them |
| All 27 shipped studies | 26 identical to `868df83` in every final number, recorded field, sample count and step count, compared exactly with `tests/study_snapshot.py` against a clean export. The 27th is the cooled plate, the one study with a stack: every number within 4.6e-16 of itself, the same 41 samples and 995 accepted and 3 rejected steps, and its interface residual - zero - read 1.1e-16 W before and -3.4e-16 W after, across 4,000 W |

What changed:

- `g4fem`: a `Stack` (ndim = 1) and a `Solid` (ndim = 3) that build an
  `Operator` for named faces held, exchanging or insulated. The operator hands
  back what crosses into each state, what crosses each face, the flow across
  each pair of cells, a steady solution, each element's dissipation and its own
  Jacobian pattern, for a coefficient that is one number or one per element. It
  holds nothing between calls. scikit-fem integrates the stiffness, the
  volumes, the face areas and the film matrices, and they are applied as one
  coupling per pair of nodes, so every exchange is conservative by
  construction.
- The conduction bar keeps its ports, its parameters and its state, and its
  conduction is the operator: a conductivity that follows temperature or
  composition is one per element, taken at the mean of the two cells a face is
  between and at the cell against a surface. Its volumes, faces and half cells
  are the backend's, built once.
- Species transport asks the heat's owner for its stack (`stack_of`) and builds
  its operator there: a stated concentration holds a face, a stated flux passes
  through it. Advection stays an upwind face flux, on the backend's areas.
- A current through a body is a potential at the stack's faces, solved for one
  ampere - linear in the current, so one solve answers either drive - with each
  cell's watts its dissipation. A current along a body is its cells in parallel
  and uses the backend's volumes.
- `tests/domain_snapshot.py` takes and compares the three domains' numbers
  between two trees, scaled by each signal's peak. `tests/test_fem_backend.py`
  is a new regression group and `tests/check_fem_calculix.py` a new solver
  check. `scikit-fem` joined `requirements.txt`, which `requirements-engines.txt`
  now includes.

Six corrections to the plan, found by doing it:

- *"Their existing regression numbers are unchanged"* cannot mean to the bit.
  The same discretisation integrated by another library differs in the last
  bits, and was measured as rounding with the step counts held; the 27 studies
  are compared exactly as before, and only the one study with a stack could
  move.
- *"Those three domains are one assembly"* had to choose between them, because
  two disagreed about a curved body - and both times the choice fell on the
  closed form, so two old answers changed. A current through a tube's wall took
  each shell's height at that shell's own outer radius, which put the tube's
  resistance 28 % low (0.116 Ohm against the logarithm's 0.161); no test had a
  radial current through a hollow body. Matter crossing a curved body
  took each face's area over the distance between centres, second order where
  the heat's shells are exact: 0.20 % off in a steady flux through an
  eight-cell tube wall, and 0.8 % to 2.7 % in the curved cases of the snapshot,
  with a handful of steps more or fewer. Both are pinned by tests that fail on
  the old code, and the table in `SCIENTIFIC_VALIDATION.md` that was measured
  on a curved vessel is measured again.
- *"The same assembly"* at ndim = 1 is not linear elements on the radius, whose
  stiffness is `k pi H (a + b) / (b - a)` where a shell conducts by the
  logarithm: that would have moved every curved stack. Laid out in ln r for a
  cylinder and -1/r for a sphere, a linear element's stiffness is the shell's
  exact conductance, to 1e-13.
- A temperature lives at a stack's cells and a potential at its faces: at
  ndim = 1 those are the two meshes of one stack, and at ndim = 3 both are the
  vertices.
- A convective face at ndim = 1 is a surface that stores nothing. It passes on
  what its face exchanges at every call - the film and the half cell in series,
  which the bar wrote by hand - and a stated flux arrives whole even through a
  body that does not conduct, which the first version dropped.
- *"Heat, species transport, electric potential and linear elasticity"*:
  elasticity is a vector problem with its own boundary conditions, and it was
  not collapsed. Mechanics inside the model is still lumped, and a stress field
  is CalculiX's. The done-when never asked for it.

What it does not do:

- *(Superseded by the review corrections below: `meshfem`'s `backend` option
  takes a saved study to it.)* No study can reach the backend at ndim = 3. The
  catalogue and the bridges are frozen until stage 8 and `heat.stack_1d` stays
  one direction, so a 3-D temperature in a study still comes from meshfem,
  which is CalculiX. The backend is ready for stage 6's painted faces and stage
  8's temperature in 3-D; it is not yet offered to anyone.
- The side channel - `field_out`, `field_in` and the provider lookup behind a
  surrogate's number - is still there, left by stage 4 for this stage and left
  again, measured: the bar's heating would take its shape from a profile port
  that three pinned review suites hand it directly; the compiler would wire
  every engine's profile into the model where a surrogate carries its number,
  adding edges to every engine-model loop and so changing how every coupled
  engine check iterates. It is a stage's worth of engine-tier risk and was not
  in this done-when, so it is named in `HANDOFF.md` and has no stage yet.
  *(Superseded: it became stage 5b, below, and is retired.)*
- Lines of code went up, not down: `g4fem.py` was 795 lines when this stage
  ended - 1,057 after both reviews' repairs - about half of them what each part
  is for. What went down is the number of places the app writes
  a discretisation, from three to one - the measure this stage set - and what
  went up is that the one runs in three dimensions.
- The indicator did not move: 41 states, and 0 of 27 shipped studies use an
  external solver. The study files are frozen until stage 8.

**Review corrections, 17 September 2026.** A review of this stage
(`problems_stage5.md`) found two defects in the boundary of a solid - which is
what stage 6's painted faces stand on - and asked three questions about what
this stage deferred. Both defects are closed, with tests in section 5 of
`tests/test_fem_backend.py`; run with the old behaviour patched back in, 9 of
those 11 fail.

- **A face reported only what crossed it on its way to a free state.** In a
  body one element thick every vertex is on a face, so every edge that carries
  heat runs from one held face to the other, and both faces reported nothing
  crossing them - a net balance of zero cannot tell that from two equal and
  opposite flows both dropped. A held face's flow is now its reaction: the
  whole row of the operator at each of its nodes, less whatever a film or a
  stated flux already applied there. The review's cube reads +300 W and -300 W,
  its dissipation is that flow times the drop across it, a current across it
  gives `rho L / A` to 1e-15, and on a gmsh mesh of a thin plate - some
  elements spanning it, some not - the faces are exact to 1e-9.
- **Two faces meeting at a node held it at whichever value was named last.**
  Adjacent faces always share their edges, so a part with two painted faces
  changed answer when the faces were listed in the other order - 21 K at a
  vertex in the middle of the body. A node held twice is now checked at every
  call, since a held value may be a number the model is producing: equal values
  are accepted and order stops mattering, and different ones are refused naming
  both faces, the node and the two values. A held face may still share nodes
  with a film face; that is not a conflict, and what the film puts at a held
  node is taken off that face's reaction so the body still balances.

And the three deferrals, answered:

- **A study now reaches the backend in three dimensions**, which the review
  asked for before stage 6's geometry work rather than at stage 8. `meshfem`
  gained a `backend` option - `calculix`, as before, or `g4fem` in process -
  which deepens the bridge that already exists rather than adding a seventh or
  a catalogue method. `examples/engines/meshfem_fem_study.json` is the saved
  study, and `tests/check_fem_study.py` opens it the way the app does: the
  pellet is meshed from the study's own geometry, the field comes back at all
  1,116 nodes with its faces named, the two goals are the numbers they name
  (the hottest node +0.54 % and the mean by volume -0.39 % against the closed
  form), the balance is beside them, and where CalculiX is installed the same
  study through it agrees at every node to 5.0e-4 K. That route uses mesh-field
  ports and not the side channel. Who solves it is a control on the engine's
  page in the app - *Solved by* - and not only a key in the connection file,
  since a person setting a study up should be able to see the choice.
- **Linear elasticity stays with CalculiX**, as the review recommends. This
  backend solves a scalar operator; a vector one is a different assembly, and
  stage 8 already names CalculiX for thermomechanics. Nothing will be written
  in process for it until a scenario asks.
- **The side channel has a stage of its own**, below, rather than staying
  unassigned. It was not retired here: the done-when did not ask for it, and
  the work is an integration pass with its own exit test.

**Second review corrections, 19 September 2026.** A second review
(`problems_stage5_review2.md`), run on clean exports of the three commits,
reproduced all three parts of the done-when to the digit and found six
problems, none of them reopening it. Three sat on the call stage 6's painted
faces and imported parts make first; all six are closed, with tests in section
6 of `tests/test_fem_backend.py` - 16 of its 19 fail on the code the review
read, and the other 3 pin what must not change.

- **meshfem's two backends kept two contracts at an edge two held faces
  share.** The app's backend refused a node held at two values; the CalculiX
  deck wrote one `*BOUNDARY` line per face in the order the names sort, and
  CalculiX let the last line win - renaming a face moved its edge's
  temperature and the field beside it. Now one contract, applied by the bridge
  before either runs: refused, unless the connection's `edge_precedence` says
  which face keeps the edge, in which case both hold every shared node at that
  face's value. `check()` refuses two stated numbers on faces that meet,
  known from their names before anything is meshed; each solve checks the
  mesh's own nodes, where a value may be a quantity the model produces; where
  a precedence settles a node, the deck writes each held node once. On a tube
  with an end held at 450 K meeting its bore and its skin, both backends
  refuse without a precedence and, with one, hold the 103 shared nodes alike
  and agree 1.6e-8 K beyond the figures CalculiX prints. The engine's page has the precedence under the held faces,
  and reports a clash typed into them before anything is saved.
- **A steady problem with no answer returned one.** With nothing fixing a
  body's level - no held face, a film whose coefficient is zero at that call -
  the solve returned -6e15 K, confidently, or numpy's word for a singular
  matrix. Each connected part of the body is now checked for a held node or a
  film above zero before solving, and the answer after solving for how far it
  misses its own equations; either refuses in words, naming the faces. A film
  of 1e-300 passes the first and is caught by the second.
- **A point no element used crashed the backend or made every value NaN.** A
  mesh now refuses one by name, and `g4volmesh` keeps only the nodes its
  tetrahedra use, renumbered through its faces and triangles: a gmsh model with
  a stray vertex, as an imported part brings, meshes, drops it and solves.
- **The heat at an edge two held faces share went to whichever was named
  first**, which moved 0.3 % of it between two faces of a cube when they were
  listed the other way round. A shared node's reaction is split by the area
  each face has around it: the order changes nothing, and a mesh's mirror image
  reports the mirror image of its flows, exactly.
- **The operator took any coefficient.** A negative conductivity turned a
  heated body held at 300 K colder than 300 K. Negative and non-finite values
  are refused, naming the element; zero is refused by a steady solve and
  allowed in a rate, where a species that does not diffuse still takes a
  stated flux.
- **The lines above that stage 5b and the review had reversed** are marked as
  superseded.

Measured after, against a clean export of `a9cc8a1`: the 27 shipped studies
and the 21 domain cases identical, bit for bit; `run_all.py` 51 of 51; 22
scenarios with 153 checks; `run_engines.py` 25 of 25, nothing skipped, every
CalculiX and meshfem check printing what it printed before except the new
shared-edge case - a deck with no edge in dispute is written as before, byte
for byte.

### Stage 5b — Retire the side channel *(done 18 September 2026)*

Stage 4 deferred it to stage 5, stage 5 measured it and did not do it, and the
review of stage 5 said not to leave it unassigned. So it is a stage, and it
comes before stage 6 because stage 6 must not add dependencies on it.

`field_out`, `field_in` and the provider lookup behind a surrogate's number
carry a distribution into the coupled model beside the wire that carries the
number. Three things use them: the conduction bar's heating shape, an engine's
own inputs, and a domain reading the shape behind a surrogate's scalar. The
first two have declared ports to move to. The third is a design question rather
than a rewiring - an engine called at macro boundaries publishes a shape, a
surrogate interpolates a number between those calls, and what keeps the two
consistent has to be stated rather than left to whichever provider answers.

- The bar takes its heating distribution from a declared profile or mesh-field
  port, with the reduction named, and `test_review_findings`,
  `test_review_stage5` and `test_review_stage6` hand it theirs the same way,
  with their assertions unchanged.
- The compiler wires an engine's profile into the model wherever a surrogate
  carries its number, and says how the scalar and the shape stay one answer.
- Nothing in production reads `field_out`, `field_in` or the provider lookup to
  move a distribution. A saved study written before the change still opens, and
  what it used to carry that way arrives on an explicit wire.

> **Done when** those three hold, and every engine-coupled check runs with its
> loops, its relaxation, its rejected-step rollback, its restart and its
> conservation ledger unchanged - the regression tier, the scenarios and the
> solver tier all green, and the 27 shipped studies identical.

**Done.** The conditions hold, in `tests/test_explicit_shapes.py` and in the
suites that moved onto the ports.

| | Measured |
|---|---|
| Where the side channel was actually used | every regression group and every scenario run with each route counted as it was taken, before anything changed. Engines reading a shape by following a number's wire back: the hand-built systems of three test files. The coupled model asking an engine for its shape behind a surrogate's number: one, `test_thermal_geometry`, an engine feeding a heat stack with no coupling wire. The bar reading its shape through the lookup the model installed: two, plus the review suites handing it one directly. No scenario and no shipped study took any of them |
| The bar takes its heating from a declared port | `q_in.profile`, beside `q_in`: a profile, on the body, in watts. The shape's own watts are its reduction - the sum of a total, the volume integral of a density - and whatever `q_in` carries beyond them is placed by the stated `heat_remainder`. `test_review_findings`, `test_review_stage5` and `test_review_stage6` hand it their shapes on that port, with every assertion as it was: 19, 42 and 46 tests pass. A lookup installed the old way is no longer read |
| The compiler wires the shape where a surrogate carries the number | an engine's profile goes to the model's on a wire of its own, from the engine whose surrogate the model asks - the first to produce the quantity. The lookup it replaces took the number from the first engine and the shape from the last one registered: a peaked engine beside a flat one put the peaked engine's watts in the flat one's cells, 2.03 K off at the hot face of an eight-cell stack. The pair now answers exactly as the peaked engine alone, and the engine alone exactly as before |
| How the number and the shape stay one answer | between two calls the model hands on the engine's last shape scaled by the surrogate's number over the number the engine sent with it. So the shape reduces to the watts the model is using for that engine at every evaluation, in the proportions the engine last computed; at a call the factor is one and the shape is the one sent. A shape of nothing is not scaled into something. Checked on a surrogate moved 20 % off its call: the shape carries 120 W in the engine's proportions to 1e-12 |
| Nothing in production reads it | a test reads the source of every module of the app for `field_in`, `field_out`, the provider table and the functions that served them, and finds none |
| A system saved before the change | a number wired between two blocks that both have a profile port beside it gets a wire for its shape, drawn when the model is checked, from the same block and scaled by the same factor; an offset carries the number only, as before. The wire is among the model's connections and checked with them, and is never written into a saved file, so a file saved before this stage and one saved after read the same. A compiled study wires its shapes explicitly |
| Engine-coupled checks | `run_engines.py` 25 of 25, nothing skipped. The 21 that touch an engine or a coupling loop were also run on a clean export of `5541841`, keeping everything each printed, and compared line by line with wall times and folder names masked: 17 identical, their loops, relaxation, rollback, restart and balances included. `calphad_integration` and `mesh_exchange` differ in the last digits of a residual - 5e-16 against 2.8e-15, 0 against 1.2e-16 - and so do two runs of the old code. `coupled_transport` printed its converged profiles about 1 % apart, because it printed an engine's own last answer, which the side channel used to overwrite with the relaxed copy; its loop took the same 5 sweeps to the same residual, 0.0134, and read from the port the other engine was handed - which the check now does - it prints the old numbers exactly. `coupled_burn` printed the uranium a step destroys up to 0.05 % apart. *(Corrected 19 September 2026: this was first put down to the scaling between calls, on one run of each version, with the scaling switched off matching the old code. It is not. The check scatters between runs of the same code by that much - the code before this stage included, one run in six - and it never reaches the scaling at all: traced, `shape_of` is called in none of the solver checks. The rule is exercised by the tests in `test_explicit_shapes.py` and by nothing in the solver tier.)* |
| Suites | `run_all.py` 51 of 51, with `test_explicit_shapes.py` new - 21 tests, 15 of which fail on the code before; 22 scenarios with 153 checks; `run_engines.py` 25 of 25, nothing skipped |
| All 27 shipped studies | identical to the code before this stage in every final number, recorded field, sample count and step count, compared exactly with `tests/study_snapshot.py` against a clean export of `5541841`. The 21 cases `tests/domain_snapshot.py` builds through the three spatial domains are identical too, with no difference anywhere |

What changed:

- `g4system`: `System._wire_shapes` draws a profile wire beside every scalar wire
  whose ends both have one, marked `derived`, again at every check and left out
  of `to_dict`. It replaces `_wire_fields`, which handed each block a lookup
  instead. A shape's convergence and relaxation in a coupling loop are the
  profile port's, as they already were beside the lookup's copy; the copy, and
  the second measurement of the same change on it, are gone. `_record` keeps
  what a block holds in `recorded_fields`, and an engine's shapes are recorded
  under their profile ports' names only.
- `g4engine`: an engine's shapes are its profile ports' answers and nothing
  else reads them; `field_for` stays, for looking, and now says what the engine
  last answered - in a relaxed loop that is the raw iterate, and what the loop
  converged on is the port's value, in the record. *(Corrected at stage 5c:
  that "port's value" was the relaxed copy, which the model did not read - it
  read the raw answer through the surrogate. Since `43a3ea1` an accepted loop
  holds its last raw answers, so the port, the record, the shape and
  `field_for` are one value.)* Its inputs' shapes come off
  its profile inputs only. A surrogate can be asked for its number a second
  time without counting it again.
- `g4domain`: `CoupledModel.shape_of` replaces `field_for_port`, reading the
  model's profile input and nothing else, scaled as above where a surrogate
  carries the number. A wrapped block gets the shape on the port it declares
  beside an input, and the model offers a profile input only where one does.
  The per-cell reaction heat, stress and inventory it keeps for the record are
  `recorded_fields`.
- `g4blocks`: the conduction bar's `q_in.profile`.
- `g4compile`: the surrogate's shape is wired in the engine loop, in the order
  the surrogates are asked; the wire beside a coupling's number is the
  system's to draw, so the compiler's own copy of that rule went.

Corrections to the plan, found by doing it:

- *"A declared profile or mesh-field port"*: a profile port only. The bar is one
  line through a body, and a mesh field reaches a line only by a projection
  with a direction and a rule of its own, which the ranks already refuse to
  invent.
- *"Says how the scalar and the shape stay one answer"* turned out to hide a
  defect as well as a question: the number and the shape came from different
  engines when two produced the same quantity in one body. Neither route had a
  test with two.
- *"The compiler wires"* is half of it. A hand-built system, and a system saved
  before this stage, had its shapes from the lookup too, so the system draws
  the wire beside a number itself, where the compiler used to draw it only for
  the couplings it derived. Drawn beside a number the user wired between two
  different quantities, a shape keeps the warning the number gets rather than
  being refused, as the lookup never refused it.
- *"Nothing in production reads `field_out`"*: the coupled model keeps what it
  derives cell by cell - reaction heat, stress, the inventory - for the record,
  where a number has a port and its shape had only the side channel. Giving
  those shapes ports would add signals to every shipped study's record, so they
  stay recorded and are read by nothing, under `recorded_fields`.

What it does not do:

- The rule between calls is linear in the number and holds the shape: a
  surrogate that moves an engine's power holds where it goes. A shape that
  moves between calls - a flux peak following a control rod - needs the engine
  called more often, as it always did.
- The indicator did not move: 41 states, and 0 of 27 shipped studies use an
  external solver. The study files are frozen until stage 8.

### Stage 5c — Ship the first coupled study *(added and done 19 September 2026)*

Seven stages have closed and neither indicator at the bottom of this file has
moved, and by this file's own rule that means none of them advanced the product
on its own. The cause is not the work; it is that the study files are frozen
until stage 8, so everything stages 2 to 5b built is exercised by checks and
offered to nobody. Stages 6 and 7 would be built the same way: for a consumer
that does not exist yet.

So one study file is unfrozen, before stage 6, and it is a thin slice of stage
8 made of parts that already pass: OpenMC's heating on its own mesh, carried by
preCICE onto the solid's mesh, solved by `meshfem` under either backend, and the
temperature carried back onto the transport cells, iterated to a fixed point.
`check_mesh_exchange.py`, `check_openmc_fields.py` and `check_fem_study.py`
already do each half. This stage adds no bridge, no catalogue method and no
physics; it makes a saved study of what the checks prove.

- `studies/28_*.json`, opened, saved, reopened and run the way the app does it,
  with goals that name their numbers (`max`, `volume_mean`, a probe).
- It goes through `check_qualified_studies.py` with a *spatial* knob - the
  solid's mesh size - so the sweep has a second study that is `refined` and not
  `lumped`.
- The first indicator is restated so that it can see an engine: unknowns solved
  in the most capable shipped study, the model's states plus the unknowns of
  every mesh an engine solved on. Counted the old way this study would still
  read as a handful of states, which is the old way's fault.

> **Done when** study 28 runs from the app with OpenMC and a finite-element
> solve closing a two-way loop, its transfer and energy balances are in
> `Result.balances`, the 27 older studies are identical, and the indicators read
> something other than 41 and 0 of 27.

**Done.** The conditions hold, in `tests/check_coupled_study.py` and
`tests/check_qualified_coupled.py` with the real solvers, `tests/indicators.py`,
and `tests/study_snapshot.py` against a clean export of `28d0208`. The
indicators moved, for the first time since this file was written.

| | Measured |
|---|---|
| The study | `studies/28_coupled_pin.json`: a 40 cm UO2 pin, 4.9 % enriched, radius 0.41 cm, in a square cell of water. OpenMC tallies its heating on a mesh of its own - 4 rings x 8 sectors x 40 slices, 1,280 bins; preCICE carries the watts onto 7,975 nodes of gmsh tetrahedra of the same pin (`scaled-consistent:rbf`); g4fem solves steady conduction with the surface held at 900 K; and the temperature goes back onto OpenMC's eight axial transport cells as each one's mean by volume. Both engines are asked once before the clock and loop, Picard, tolerance 0.02, no relaxation. Its case, `examples/engines/pin_loop.json`, is `segmented_model.xml` read back with one mesh tally added, so its geometry is segmented's by construction |
| Runs from the app | opened, saved and reopened by the System workspace's own code, compiled as its Run button compiles, run through the call its run dialog makes |
| Two ways, and the path checked | read from what each solver was handed, not only what came out: every input OpenMC reads is driven by meshfem, and the fuel's temperature has one writer. OpenMC's 4,027.98 W in 1,280 bins arrive whole on 7,975 nodes and leave through the held surface; the field in OpenMC's last request is the one meshfem solved, and the eight cell temperatures in the model it ran - 955 to 1,069 K - are that field's slice means recomputed from the file, exactly, not the 1,020.8 K scalar beside them |
| The loop closes | 3 sweeps, residual 0.0105 against 0.02 (g4fem); 3 sweeps, 0.0109, with CalculiX behind meshfem. Convergence here means one feedback, then agreement within twice the measured Monte Carlo floor |
| The floor is noise, not non-convergence | after one feedback every port plateaus, fixed seed or not, and every column halves for four times the histories. 0.6 / 2.4 / 9.6 million active histories: heat, worst bin 12-18 / 5.5-8.9 / 3.3-4.9 %; heat, watts moved 2.0 / 1.0 / 0.54 %; temperature, worst node 0.87 / 0.45 / 0.24 % (10 / 5 / 3 K); k's deviation 0.00128 / 0.00065 / 0.00033; 11 / 30 / 100 s a transport run. The tolerance, 0.02, sits over the 0.010 at the study's 2.4 million |
| The return leg | resolved in k and in the total heat, not in the shape of the heating. k at a uniform 900 K against k at the solved field: -368 to -550 pcm in five runs, 4 to 7 sigma each, about -3.8 pcm/K for a 121 K mean rise; the total heat -12 W, about 4 sigma. The heating's shape moved by less than its noise at every number of histories tried (at most 2.6 sigma in any cell at 9.6 million, and no pattern) |
| Balances in `Result.balances` | transfer 1.1e-16; energy 2.3e-16 under g4fem. Both are exact by construction there - a scaled-consistent carry is rescaled to the source's integral, and g4fem's balance is its own reactions summed - and the check says so. What measures the carry is the scale it needed, **1.0054**: preCICE's interpolation left the integral 0.54 % low before it was corrected. The balance a solver can fail is CalculiX's: 5.2e-10 from its reactions |
| Goals, and their Monte Carlo spread | mean by volume 1,020.83 K, hottest node 1,288.24 K, on the axis half way up 1,280.84 K; k 1.17615, recorded. With a second seed: 1,020.81 K, 1,286.81 K, 1,279.35 K, 1.17591 |
| The two backends | CalculiX handed g4fem's own last request - the same nodes and the same carried watts - agrees at every node to 5.0e-4 K; the whole study with CalculiX behind meshfem closes in 3 sweeps |
| One pin, two descriptions | OpenMC's cells and the mesh agree in length exactly; the mesh is inscribed in OpenMC's cylinder and 1.64 % smaller by volume at 1.5 mm. Recorded, stated among the study's assumptions, and not reconciled |
| Refined in space | the shipped-study sweep refines the solid's mesh - 3, 2.12 and 1.5 mm, through `engines.meshfem.params.mesh_size` - and not the time step, which nothing the goals read is integrated over. The rungs give the mean temperature 1,001.48, 1,013.57 and 1,020.83 K - steps of 12.1 and 7.3 K, against 0.03 K between two seeds, so the ladder measures the mesh and not the noise. Observed order 1.47 against a formal 2, extrapolated 1,031.8 K, a band of **13.7 K**: 1.33 % of the temperature, and 11 % of the 121 K rise above the held surface. Inside its asymptotic range; balances at rounding; stopped halfway and continued, the same answer to 3.6e-16; nine assumptions carried out with the number |
| Indicators | first, restated: **2,502 unknowns** solved in study 28 - one model state and 2,501 free nodes of the 7,975 the run solved on, OpenMC's 1,280 tally bins beside the count and not in it. Counted the old way, states only, it is still **41**, in `20_ev_crash`. Second: **1 of 28** shipped studies uses an external solver. `python tests/indicators.py` re-derives both |
| Suites | after the last code change (`9638361`): `tests/run_all.py` 53 of 53 groups (31 min); `tests/run_engines.py` 27 of 27 with the real solvers, none skipped (68 min); `scenarios/run_all.py` 22 scenarios, 153 of 153 checks (10 min); `test_coupled_study.py` 48 of 48 with the tests added after them. The solver tier also passed 27 of 27 on `d8fd326`, before the last review round |
| The 27 older studies | identical to `28d0208` in every final number, recorded field, sample count and step count, compared exactly with `tests/study_snapshot.py` |

What changed:

- **The case and the study.** `examples/engines/make_pin_loop_case.py` writes
  `pin_loop_model.xml` and `pin_loop.json`; `pin_loop_meshfem.json` is
  meshfem's connection, backend g4fem. `scenarios/s23_coupled_pin.py` builds
  study 28 and `scenarios/export_studies.py` writes it; the 27 older files
  export byte-identical.
- **The coupling loop, four repairs, each a commit** - `f606bab`, `685d406`,
  `bd905aa`, `0857a1c`, `43a3ea1` (below).
- **A study runs as it was saved.** An engine use a file or a user names is
  pinned, kept through every re-resolve with the numbers stated for it, and
  claims what it produces. One a domain's method adopted records which domain
  (`adopted_by`) and goes with that method, edited or not; while the method
  stays, an edit to its usage is kept and compiled. A quantity whose writers
  nothing reconciles is refused at compile, named as the review page names
  them: a value with two writers, domains and engines alike; an amount - heat -
  from two engines; an amount from the model and an engine where an engine
  reads it. The model is the one reader that adds, its own sources to one
  engine's surrogate, so that last pair compiles where only the model reads it.
- **What a machine lacks is named before anything runs** - a solver, gmsh, or
  preCICE behind a mapped wire or a probe goal, which used to surface only at
  the first carry, after a transport run - and a trial that cannot run says
  which.
- **`engines.<engine>.params.<name>`** is a path every study type can vary,
  refused in words where it would set nothing a bridge reads.
- **The shipped-study sweep** refines an engine's own mesh (a ladder of 2x, as
  a tetrahedron 4x larger is wider than the pin's radius), skips time
  refinement for a study none of whose goals reaches anything integrated or
  asked each step, and splits by what a study needs (`--solvers`,
  `check_qualified_coupled.py`).
- **A connection states what its model takes for granted** (`"assumptions"`),
  and the compiler carries it out with the number: a study computed by
  solvers used to arrive with no conditions at all. No other study or example
  compiles differently.
- **`tests/indicators.py`** re-derives the two indicators.
- **`tests/reopen_sweep.py`** measures what the app gives back of every shipped
  study and example, with no solver. It is stage 5d's starting point.
- Tests: `test_coupling_loop.py` and `test_coupled_study.py`, new groups;
  `check_coupled_study.py` and `check_qualified_coupled.py`, new solver checks.

Corrections to the plan, found by doing it:

- **"Adds no physics" held; "changes no core" did not.** The first shipped
  loop between two solvers was the first real use of the coupling loop with a
  Monte Carlo member and a finite-element one, and measuring it found four
  defects in `g4system`'s loop, each fixed in a commit of its own with Gate's
  approval: (c) an engine asked before or after the clock published its raw
  answer, so `coupling_relax` reached none of its partners and the residual
  was measured against a relaxed value nobody was handed - it hid because
  every such run was undamped (relax 0.5 and 1.0 gave the same transport
  answers digit for digit); (a) a conservation residual an engine answers was
  a loop iterate, so rounding over rounding decided convergence - CalculiX's
  balance changing sign read as moving 160 %, and no CalculiX loop could ever
  converge; (b) an amount on a mesh converged on its worst bin, the one with
  the fewest scores (5-9 % at the study's histories, where 1 % of the watts
  moved), and now converges on the fraction of it that moved; and, once
  relaxation reached anyone, a first answer blended into a default of zero
  while its shape was taken whole, and an accepted loop recorded the relaxed
  value while the model read the raw one through the surrogate. The algebraic
  loop solver seeds a scalar the same way; its damping is 1 by default and
  nothing sets it, and it is recorded rather than changed.
- **The app did not run what a study saved.** Every re-resolve - any later
  choice on the review page - emptied a study's engine uses and rebuilt them
  from the catalogue. Measured over the 16 engine examples: 14 of them ran a
  different study than their file once the app re-resolved them - godiva's
  precompute OpenMC came back per-step beside a lumped heat stack, pellet's
  OpenMC heating as a stated profile - and 4 more lost the numbers stated for
  their engines and stopped compiling. It is the most user-visible defect this
  stage found; "runs from the app" meant nothing until a saved study reopened
  as the study that was saved.
- **"Iterated to a fixed point" is iterated to a noise floor.** A Picard loop
  on a Monte Carlo answer cannot settle below its tallies' scatter in any
  norm; it gets there after one feedback. The tolerance is set against the
  measured floor, and the answer's spread comes from a second seed.
- **"A spatial knob"** needed a path to an engine's setting, which nothing
  had; **"goals that name their numbers"** named three, and a goal on k is
  accepted and never answered (below), so k is recorded instead.
- **"r-z bins instead of sectors"**, suggested to cut the noise: a whole ring
  has no point inside it to stand for it - OpenMC gives its centroid as
  (-r_mid, 0, z) - so the bins keep their sectors.
- **The heating's shape** was expected to carry the feedback; above its noise
  it does not. k does.

`coupled_transport`, the one existing check with a relaxed loop (0.7), is the
witness to the last two repairs: on `e15b053` 5 sweeps to 0.0134; with the
first-sweep change alone 5 sweeps to 0.0104 and every printed value the same;
with both, 5 sweeps to 0.0104 and its printed converged temperatures and powers
moved by at most 3.0 K (944.9 to 947.9 K) and 1 W - they are the accepted raw
answers now, inside its 2 % tolerance. No expected value in it was edited.
`coupled_openfoam`, `coupled_burn`, `stateful_restart`, `mesh_exchange`,
`openmc_fields` and `fem_study` print identically.

Relaxation, measured for the record (C9): study 28's loop at relax 0.5 takes 6
sweeps - six transport runs - to 0.0191, against 3 at relax 1, and lands on
1,020.90 K, 1,287.49 K and k 1.17604, inside the second seed's spread. Damping
cannot lower a floor measured on raw answers, so study 28 runs undamped.

What it does not do:

- **The return leg does not show in the heating's shape**, above its noise, at
  any number of histories tried. In a 40 cm pin at about 100 W/cm the Doppler
  redistribution is smaller than the scatter; raising the power to chase it
  would have been tuning.
- **The accepted answer is one Monte Carlo realisation.** Under-relaxation
  would average noise across sweeps, and taking the last raw answer gives that
  up; the second seed's spread beside every headline number is what covers it.
- **An amount's norm is blind to one small bin**: a bin holding 0.5 % of the
  watts can triple and read 1 %. Study 28's guard is the temperature it heats,
  a value held to its worst node on its own port; a loop whose only mesh
  iterate is an amount has no such guard. The profile rank keeps its worst
  cell for amounts - an asymmetry kept on purpose, since a profile's few cells
  each carry many scores.
- **A tally bin that is a whole ring cannot travel as a point with a volume**,
  because its centroid is not inside it. Stage 7's field container, and any
  r-z tally, will meet this again.
- **Two descriptions of one pin, 1.64 % apart in volume**, are recorded and not
  reconciled; stage 6 keeps them in a checked relationship.
- **A goal on a quantity no body owns - k - is accepted and never answered.**
  `goal_parts` looks for `k_eff@<body>` and OpenMC records `<engine>.k_eff`;
  godiva_study's and pincell_study's only goal is one. Open.
- **The shipped mesh leaves a tenth of the rise to the mesh.** At 1.5 mm, about
  three elements through the radius, the mean temperature is 1,020.83 K where
  the ladder extrapolates to 1,031.8 K; the band says so, and the study's goals
  are the numbers at its own mesh. The hottest node and the axis probe, which
  the sweep does not judge, move non-monotonically on the coarse rungs
  (1,340.8, 1,317.5 and 1,288.2 K; 1,258.4, 1,247.0 and 1,280.8 K). A finer
  mesh costs every transport call: the temperature field sent to OpenMC was
  1.7 MB of JSON at 7,975 nodes - stage 7's first data point for a container.
- **The mesh ladder speaks for this pin's field**, a near-parabola that linear
  elements err on as h² from 1.4 elements a radius; it says little about stage
  6's imported parts.
- **A machine without preCICE asks again at every compile** - its availability
  is cached only when present. And the loop asks meshfem first only because of
  its name, so its first solve, with no heat yet, is a wasted sweep.
- **The HTML report does not carry the assumptions**; the review page and the
  qualification notes do. Stage 7's.
- **The algebraic loop solver still blends a first scalar into a seed of
  zero**, while a profile is taken whole - the first-sweep defect's sibling,
  probed and left as it is. It is reached only by setting `loop_damping` below
  1, which nothing in the repository does; study 28's engines are not
  feedthrough and never enter it.
- **Nothing adds two engines' heat on one body.** The model adds its sources
  to one engine's surrogate, and an engine that reads heat is handed one
  writer's number. So two heating engines on one body are now refused, where
  stage 5b's pair ran as its first engine and the second one's watts reached
  nothing. A reader that adds them is open.
- **Three shipped studies are refused after one re-resolve**, and this
  predates the stage: `28d0208` does the same. `05_dry_cask`,
  `08_electrolyzer` and `11_heart` compile as saved and when opened. The first
  later choice on the review page re-resolves them into a refusal:
  - 05: *"depletion.bateman in Fuel: cannot configure decay_chain: list at
    least one nuclide"*
  - 08: *"thermal_stress.gradient_1d in Stack: this is the stress a
    temperature gradient through a body causes, and Stack is solved as one
    temperature, which has no gradient to cause it"*
  - 11: *"Contact Cell1 / Cell2: nothing says which face of Cell1 it
    touches"*

  The refusals are the visible part. `tests/reopen_sweep.py`, committed at
  the end of this stage, compares what each compile would run: the coupled
  model's domains, their bodies and parameters, the blocks and the
  connections. It needs no solver. Over all 28 studies and 16 examples:
  - open alone gives back 44 of 44;
  - one re-resolve gives back **17**: study 04, study 28, and 15 of the 16
    examples;
  - **26 of the 27 older studies come back running other physics**, three of
    them refused and 23 silently. In `19_satellite`, the 120, 40 and 6 W loads
    reach nothing and the avionics goes from 200.3 K to 18.9 K (reproduced
    three times). One run of `14_lpbf` put its track at 169,936 K;
  - resolving twice equals resolving once in 19;
  - open, resolve, save gives back the file in 15.

  A first version of the probe compared connections alone and read 39. Most
  older studies have no connections, so it could not see this.

  A root-cause investigation, with two skeptics for each cause, found three
  resolver defects, all older than this stage. The first commit has them, and
  opening a study straight onto the review page (`297634e`) exposed them. Every
  value a file states survives a re-resolve. What breaks is what the file left
  unstated, and a scope:
  - An empty `where`, which means every body, is read by the resolver as one
    place and then narrowed to the bodies a question named.
  - Needs the file left unfed are filled with catalogue defaults. These
    include capability requirements the saved method does not read: 05's
    decay heat by standard curve reads no activity, yet a depletion chain with
    no nuclides is adopted for it.
  - The recommender picks a method the compiler always refuses beside the
    physics that was kept: 08's gradient stress beside one temperature, and
    11's one-dimensional stack between touching boxes.

  Study 28 comes back the same from every path
  (`Study28SurvivesTheReviewPage`, and the probe's fingerprint). The rest is
  stage 5d's.
- **`adopted_by` names a domain by its capability**, and two domains of one
  capability share that id (`fuelrod_study` has two `domain:heat`). Nothing
  ships that way with an engine method. A value published only as a field -
  the stress tensor - is not counted as a writer.

### Stage 5d — A saved study reopens as the study that was saved *(added at the end of stage 5c on Gate's recommendation; approved by Casper on 19 September 2026; done 20 September 2026)*

Stage 5c found the app re-deriving what a file had stated, and filling what
it had left unstated, again and again:
- 14 of the 16 engine examples reopened as a different study;
- 4 of them lost the numbers stated for their engines and stopped compiling;
- at the stage's end, three shipped studies were refused after one
  re-resolve, and 23 more silently ran other physics.

Each was fixed or found one at a time, and each fix in that code - resolve,
pinning, re-derivation - exposed the next: three review rounds on one
milestone. The rule underneath them was never stated. It is stated here:

> **Resolving a study that is already resolved changes nothing.** Every choice
> a file states is kept unless the user changes the thing it depends on:
> methods, engines and their usage, stated inputs, contacts and their faces,
> parameters. When something is dropped because of such a change, what was
> dropped is named.

Stage 6 puts imported parts, painted faces and named interfaces into saved
studies. Study 11's refusal is already that territory: a contact face the
saved study never needed, demanded by a heat method the resolver adopted
for it. Building on a resolver that does not give back the
study it was handed would be building on a side channel again.

The starting measurement is `tests/reopen_sweep.py` at the end of stage 5c,
comparing what each compile would run:
- open alone gives back 44 of 44;
- one re-resolve gives back 17: 04, 28 and 15 of the 16 examples. 05, 08 and
  11 are refused, and 23 older studies and `pellet_study` are different;
- resolving twice equals resolving once in 19;
- open, resolve, save gives back the file in 15.

What the cause is was settled at 5c's end by an investigation with two
skeptics per cause (`problems_stage5d_start.md`). It is three resolver
defects, not one. Every stated value survives. What breaks:
- **(D1)** An empty `where`, which means every body, is read as one place,
  and the domain is narrowed to the bodies a question named.
- **(D2)** Needs the file left unfed are filled with catalogue defaults.
- **(D3)** The recommender picks methods the compiler always refuses beside
  the kept physics.

The plan to Gate answered three questions the text above left open. **D3** was
split: a method whose own check refuses beside the kept physics was to be
dropped from the recommendation here by asking that check, and a stack between
touching boxes was stage 6's; measuring it sent both to stage 6 (below).
**"The same file"**, for files exported unresolved, is two clauses: every
value the file states is in the re-saved file and equal, with nothing added but
the resolver's own account; and a second open-resolve-save gives the same
bytes. No shipped file was re-exported. **`Study.load` then resolve** is the
same door as the app's Open, because the rule is the study's and not the
file dialog's.

> **Done when**, for every shipped study and every engine example:
> - open, resolve, save gives the same file;
> - resolve twice equals resolve once;
> - open, re-resolve, compile gives the same plan as compiling as saved;
> - a sweep in the regression tier enforces all three, with no solver.
>
> The 27's numbers are untouched by construction, since the snapshot never
> resolves, and are shown untouched anyway.

**Done.** All four hold, in `tests/test_reopen_sweep.py` - the sweep's
self-test, then `reopen_sweep.py --enforce` over the 44 files - and in
`tests/test_reopen.py`, the rule one case at a time. No solver in either.

| | Measured, 44 files: 28 studies and 16 engine examples |
|---|---|
| Same, of 44, at the start (`d04e23d`, the sweep as first widened) and now | open 44 and 44; one re-resolve **17 and 44**; resolving twice, notes included, **19 and 44**; open-resolve-save keeps every stated value, pin marks counted as content, **1 and 44**; a second save is the same bytes, **18 and 44**; the saved file reopens to the same plan, 17 and 44; `Study.load` then resolve - the door scripts and tests use - **1 and 44**; idempotent where nothing is kept, 44 and 44. Now, "the same" is the plan *and* the statement: the blocks and what each is built from, the domains, the connections, the solver settings, and the document beside them |
| Edits made through the app's own handlers | a goal added on a quantity nothing owns, a method switched, a phenomenon added, a goal removed: `same` when the edit took effect, every other stated record is as it was one for one, and what went or changed is named. Start and now: 19 and 44 of 44; 16 and 28 of 28; 19 and 44 of 44; 24 and 43 of 43 |
| A file the app itself would write | each study made again from its questions, resolved and saved; then loaded, resolved and saved: the same bytes and the same plan, **12 of 44 before the fourth review's fix, 44 of 44 now** |
| An edit undone is undone | a method switched and switched back, 28 of 28; a goal added and removed, 44 of 44: the stated records, the questions still open and what is held are what they were. Before the second review's fix: 18 of 28, and 42 of 44 |
| The three that were refused | 05, 08 and 11 compile to the plan they were saved with after any number of re-resolves, and after a save and a reopen |
| 19's loads | 120, 40 and 6 W stay wired after a re-resolve; no heat load is adopted over them |
| The sweep can fail | 29 breakages put into the resolver or the app's open - a narrowed `where`, an engine's number, a load's value, a dropped input, a goal swallowed two ways, a record dropped unnamed or only mentioned, pin marks cleared, a note appended, a question that sustains itself, an extension that stays, a recorded question dropped - each turn a column that was `same` into one that is not, on a named file; a resolver that drops a thing and names it stays `same` in all four edit columns. `--enforce` on a filter that matches no file exits 2 |
| The 27 older studies | identical to `d04e23d` in every final number, recorded field, sample count and step count (`tests/study_snapshot.py`), after milestone 2, again after the save fix alone, and at the end. `export_studies.py` writes all 28 byte-identical. And compiled as saved, all 44 files give the same blocks in the same order, the same connections and the same problems on `d04e23d` and now (Reviewer's measurement); only the notes gain lines |
| Study 28 | not bit-identical, and neither is the old code to itself: two runs of `d04e23d` differ by 8.7e-15 of k, the new code from the old by 1.9e-15; step, sample and rejected counts identical. Within its own run-to-run scatter, measured. Its path never resolves. The likely source is the one stage 3 recorded: preCICE's RBF solve differs in its last bit between runs |
| Suites | on `3b61e14`, the last code change, one at a time with nothing else running: `tests/run_all.py` 55 of 55 groups (25 min); `scenarios/run_all.py` 22 scenarios, 153 of 153 checks (9 min); `tests/run_engines.py` 27 of 27 with the real solvers, none skipped (62 min). The same three had passed on `531f51b`, before the fourth and fifth reviews' fixes, with every solver check's verdict the same. What the solver checks print was not compared line by line with stage 5c's run: no log of it was kept - the next stage keeps the solver tier's full log from its start |
| Indicators | **did not move, and were not meant to**: 2,502 unknowns in study 28 (41 the old way), 1 of 28 with an external solver. This stage repairs what every later study is saved through; it adds no study |

To re-derive it:

```
python tests/reopen_sweep.py                  the table, ~2 min
python tests/reopen_sweep.py --selftest       the breakages, ~6 min on all 44
python tests/test_reopen_sweep.py             both, as the regression group runs them
python tests/test_reopen.py                   the rule, case by case
python tests/repro_stage5d.py                 the first review's probes
python tests/repro_stage5d_review2.py         the second's
python scenarios/export_studies.py ; git status --short studies/
```

What changed:

- **Reading a file is what keeps it.** A domain, an engine use or a question a
  file held carries a mark, `stated`: read from a file, never written, ignored
  by `to_dict`; `from_dict` sets it and a copy keeps it. `Study.resolve` keeps
  what is stated or pinned as it stands, so the app's Open, a script and a test
  hold the same study, and `_open_study` marks nothing. The pin mark is written
  back as it was read and means what it meant: the user chose this by hand.
  What the resolver adopted itself it still works out again. Both places the
  app clones a study - the study types' `_copy` and autofill's deepcopy -
  resolve like their original, tested.
- **An empty `where` is every body, in the resolver too** (`_places`), as the
  compiler always read it. A kept domain is never narrowed to the bodies a
  question named. A stated list of bodies is extended only by a goal of the
  user's own, said while it lasts and taken back when the goal goes; a
  driver's default or another domain's need never extends it - that copied one
  body's stated power onto its neighbours - and asks instead. Of two domains of
  one capability neither is extended: it is asked, and said.
- **What a file's domain reads and the file left unfed stays unfed**
  (`_left_unfed`), held per (domain, quantity, body): a goal, an added
  phenomenon or an adopted domain asking for the same quantity in the same
  body is another asker, is worked out as usual, and then feeds the held read
  too. Held while the domain is on the method the file stated; change the
  method and what it reads is worked out again, and said; change it back and
  it is held again. Decided by the study as it stands, never by the path to
  it: only a question the file held says a read was never left unfed.
  Independent of list order and of import order. Each held read is said once:
  in the resolver's notes, by `Study.left_unfed` without resolving, and in the
  compile notes the contract page prints. What every body has - its inventory
  - is fed, so a stated domain's read of `moles` is neither held nor walked.
- **An answer is its author's.** A stated number comes back as the record it
  was given in; one nothing asks about stays, since the compiler feeds it as it
  did when the file was saved; one whose quantity something now produces goes,
  and is named in the resolve in which it goes.
- **One route from an engine into the model.** The compiler draws no wire
  beside an engine's surrogate, which carried nothing and was drawn only once a
  study had been re-resolved (`pellet_study`). No file compiles differently as
  saved.
- **A save writes the fractions it read** (`g4molecule.Mixture`). What is
  computed with is untouched; the file's own figures are written while
  normalising them gives exactly what is held.
- **Saving is the moment of statement.** After writing, the session marks
  what reading the file back would mark, so the session that saved and the
  file reopened are one study after the next edit too. And a body the user
  names by hand is theirs: only the resolver's own extension of a stated
  domain is ever taken back.
- **A question a file records is its author's too** (`_keep_questions`):
  kept as the record it was, in the file's order, while the quantity is
  unowned or owned by the choice the question records; named when something
  else takes its place.
- Tests: `test_reopen.py` (39) and `test_reopen_sweep.py`, new groups. Three
  existing expectations changed, each with its reason in the test:
  `r3_f2_one` asserted study 15's drift - a Geant4 run and a heat load a bare
  re-resolve adopted; they are now added the way a user adds them and what is
  asserted of them is unchanged - `an_unpinned_engine_is_still_re_derived`
  stood a loaded use in for the resolver's own, and
  `open_preserves_all_shipped_physics` asserted every pin mark turned on at
  open.

Corrections to the plan, found by doing it:

- **"Pin on read" could not be done by the pin.** Gate's correction to the plan
  was one rule by content - pin what a file holds when it is read - with pin
  marks ruled content. Both cannot hold over frozen files that write
  `"pinned": false` on every domain: the first re-save of each would differ,
  or 43 files would be re-exported. So the keep is a mark in memory, per
  record, set where a record is read. Gate accepted it, for this reason: the
  only pair of equal studies that still resolve differently by arrival is one
  assembled in code with unpinned domains and never serialised against the
  same content read from a file, and the first behaves as it always has;
  wherever the in-code study is a fixed point of a fresh resolve - the `fresh`
  column, 44 of 44 - the two agree. The two arrivals are separate columns.
- **The instrument needed a review before the resolver did.** The widened
  sweep went to Reviewer before milestone 2's numbers were read, and came back
  with four blocking blind spots: an answered question counted as a question;
  two edit columns reading the notes of a second resolve the app never makes;
  a plan fingerprint that left out what blocks are built from, so an engine's
  lost number - stage 5c's own defect - read `same`; and "untouched" matched by
  mention, by set and by id prefix, over domains and engines only. Fixed, the
  wider instrument found three defects in the new resolver that the narrower
  one had passed: **a stated answer rewritten on every re-resolve** (fuelrod's
  250 W lost its wording and its `blocking`), **an answer dropped without a
  word** when a phenomenon took its quantity - the old resolver's too - and
  holds that depended on import order (a bare process held one read too many
  until backends were registered before owners are read).
- **"Computed each time, never stored" was not true the first time.** Whether
  a read had a question on record was read from the questions the last resolve
  wrote, so a method switched and switched back left a heat load adopted for
  good in 10 of 28 files, with the hold's line gone and nothing saying why
  (second review, G1). `twice` could not see it: the state rode in the
  questions. The edit tier now makes both round trips.
- **Marks in memory have to be refreshed wherever the statement changes**
  (third review). A goal extended a stated domain to a body; the user
  confirmed those bodies by hand; the goal went, and took the body with it,
  unnamed - the extension was remembered, and nothing had told it the user had
  since said the same thing. And after a save, the next edit gave one study in
  the session and another in the file reopened. Assigning `where` now ends an
  extension, and a save restates the session.
- **The shipped files could not show what every new study would** (fourth
  review, J1). The resolver adopts a default for a driver and records the
  choice as a question - "what is heating it? provisionally, a heat load".
  Once saved, the adopted domain is a statement and owns the quantity, so the
  question was never asked again and went without a word: made from its goals,
  saved, loaded, resolved and saved, the file was the same in 12 of 44. No
  shipped file holds such a question, so every done-when clause read 44 of 44
  while every study a user *makes* in the app broke the rule. First recorded,
  then fixed on Gate's recommendation and Casper's word, with a review round
  of its own: a question a file records is stated content, kept as answers
  are, while nothing but the choice it records has taken its place; where
  something else now produces the quantity, its going is named. The sweep's
  `made` column is that case for all 44, enforced. It found one more thing:
  a whole-model domain adopted for a question about the model gave a different
  account of what the mixture supplies once read back as a statement. The
  review of that fix closed it and found two slips in its own few lines - a
  kept question naming a method no longer in force, and the mixture named
  before a domain that produces the quantity - both mended, with no review
  round left behind them: Gate, who wrote neither, read them in place of one
  at the done-when.
- **A hold keyed on the quantity swallows a goal; keyed on who reads it, it
  cannot.** All three scratch designs from 5c's end shared that gap. The sweep
  adds the three goals that were swallowed (09 + temperature, 05 + dpa,
  03 + neutron flux) to every run, and Reviewer put a goal on every one of the
  87 held reads: all 87 get an owner or a question.
- **A hold must be seen, and the catalogue lists reads a backend does not
  make.** 05's decay-heat curve is listed as reading an activity it never
  reads. So the line says "is listed as reading".
- **The save drift was in the read, not the write.** The plan put it in
  `g4regions`; it is `Mixture.from_dict` normalising on the way in. Fixing the
  read would have moved compositions in the last place under an exact
  snapshot, so the write gives back the file's figures instead.
- **D3 could not be done by asking the method.** A method's check is asked of
  a configured model, and mid-walk the model is incomplete: `gradient_1d` is
  refused in a fresh study before the `stack_1d` that makes it right has been
  adopted, where the full resolve compiles. A sound version resolves,
  compiles, and goes back for another candidate - a recommender that
  backtracks, which is a redesign. Gate's condition for keeping it here was
  that the check could be asked without restructuring, so it goes to stage 6.
- **What releases a stated domain cannot be read off the catalogue.** Gate
  asked for the rule. It is: the user acting on the domain - its method, its
  bodies, a phenomenon put in its place. Taking away the goal it served
  releases nothing, because a file states a domain and not why, and the
  `-goal` column asserts exactly that. Listing the orphans this leaves was
  tried and taken out: by the catalogue's reads, 20 of the 44 shipped files
  would list a domain that in fact acts - convection, radiative exchange, a
  wake - because a contributor to the shared state is read by nobody.

What it does not do:

- **The recommender still picks methods the compiler refuses (D3), one
  ordinary action away.** A reopened study never reaches the recommender, so
  no shipped file is refused; an edit can be. The sweep holds the 13 known
  cases as `D3_REFUSED`, asserted refused by name: `thermal_stress.gradient_1d`
  recommended beside one temperature for a `stress_vm` goal on 06, 15, 16, 18,
  19, 20, 28 and four examples and for 08 with fatigue added, and a
  one-dimensional stack recommended between touching boxes for a temperature
  goal on 11, which asks for a contact face nothing states. Stage 6's: it
  starts with a failing target, and the sweep fails until a mended case is
  taken off the list. A refusal of the resolver's choice that is *not* on the
  list fails the sweep too. The other 17 refusals among the sweep's edits are
  the user's own choice - a stack chosen between boxes, a second writer of a
  temperature an engine owns - and are answers.
- **A new study's first resolve is as it was.** The capability's reads are
  walked, not the method's (05 built fresh with a decay-heat curve still adopts
  a depletion chain with no nuclides); a new study's read of `moles` still
  adopts a chemistry model; 08's load id `mass_flow` is dropped without a word
  by resolver and compiler alike. Each predates the stage and is not
  idempotence.
- **A study built in code with unpinned domains and never serialised is still
  re-derived by `resolve`**, as it always was: a decision, with a test. No
  caller in the repository needs the other behaviour, so no call was added
  for it.
- **The compiler notes a displaced stated load; it does not refuse it.** A
  re-resolve no longer causes it (19). The one-writer rule for a load and a
  domain a user adds over it is open.
- **"Add a phenomenon" on a capability the file already has replaces its
  stated bodies** with the ones picked, as it always did. It is said; it is not
  asked.
- **The sweep drives four of the review page's doors.** Answering a question
  (Reviewer drove it: only 2 of 44 files have one open, and both hold), editing
  a goal, an engine's usage dialog and "what varies" are not in it. Autofill's
  `apply` onto an opened study matches its answers to questions by key, and a
  held read asks none: read, not probed.
- **Record kinds the keep rule covers**, and the sweep's stated-kept clause
  with it: title, study type, goals, stated inputs (`have`), loads, domains
  with their method, bodies, parameters and pin mark, engine uses likewise,
  what varies, the schedule, outputs, the model, and answered questions. A
  contact and its face live in the model and in a domain's parameters, and are
  covered there. **A new kind of record in a study - stage 6's painted faces
  and named interfaces - has to be classed in `reopen_sweep.py` as stated or
  derived in the commit that adds it: the sweep fails every column of a file
  with a top-level key it does not know.**

### Stage 6 — Close the geometry-to-solver loop for real bodies *(done 21 September 2026, as its done-when is written; three of its bullets parked as stage 6b on Casper's word)*

*(Gated in parts, on Gate's correction to the plan, 20 September 2026. **Part A**
- milestones 1 to 3 - is the done-when as written: import a real part, put a
condition on a face, run it; and two bodies that touch. It has its own audit and
a checkpoint for Casper. **Milestone 4** is the recommender that goes back (the
gradient-stress refusals), **5** one geometry with two descriptions, **6**
repeated geometry; each ends with a short audit of its own, and Casper may
reorder or drop them at the checkpoint. **At that checkpoint, on 21 September
2026, Casper moved milestones 4, 5 and 6 out for now; they are stage 6b, below,
parked and not dropped. Stage 6 closes on part A, which is its done-when as
written; what the bullets above asked for and part A does not do is said
there, plainly.** The last sentences of the sixth bullet -
the transport geometry following a displacement field - moved to the opening of
stage 8: their only consumer is the flagship, they need the OpenMC case to
become parametric, and the validation target chosen there decides what has to
move.)*

Gmsh is wired and works; `g4volmesh.Body.from_volume` handles box, tube and
sphere. Extend it:

- STEP/BREP import through Gmsh's OpenCASCADE kernel, and boolean operations.
- Named boundary regions a user can paint onto a surface in the UI, stable
  across re-meshing the way the primitive face names already are.
- Mesh-quality reporting, and one geometry carrying several solver-specific
  meshes with the relationship recorded.
- *(Added 19 September 2026.)* **Several bodies that touch.** An assembly
  imported as one file has interfaces, and an interface is where every coupled
  problem in stage 7b and stage 8 lives: a solid against a fluid, a pellet
  against its cladding. The shared surface is named once and both bodies'
  meshes know it, conformal or not, with which it is recorded.
- *(Added 19 September 2026.)* **Repeated geometry.** A part placed many times -
  a tube bank, a fin array, a lattice of pins, a winding - is described once
  and placed by a rule, not imported as a thousand solids.
- *(Added 19 September 2026.)* **One geometry, two descriptions.** The particle
  transport codes here, OpenMC and Geant4, read constructive solid geometry and
  not a mesh. One body has to be able to give both, with the relationship
  checked - the volumes agree - or a transport and a finite-element solve
  quietly describe different parts. Evaluate DAGMC, which lets OpenMC track on
  the CAD's own surfaces, before writing a converter. *(The rest of this
  bullet - the relationship surviving the body changing, a transport model
  that follows a displacement field - moved to the opening of stage 8 on 20
  September 2026, in its own words.)*
- *(Handed over by stage 5d, 19 September 2026.)* **The recommender does not
  pick what the compiler refuses.** Two kinds, 13 measured cases, held in
  `tests/reopen_sweep.py` as `D3_REFUSED` and asserted refused by name, so
  this starts with a failing target: a gradient stress recommended beside one
  temperature (12), and a one-dimensional stack recommended between touching
  boxes, which asks for a contact face nothing states (study 11, and on a
  fresh resolve of the goals of twelve older studies). The second is this
  stage's named-interface work. The first cannot be had by asking a method's
  own check when it is recommended - the check is asked of a configured model,
  and mid-walk it refuses what the finished resolve compiles - so it is a
  recommender that resolves, compiles and goes back. Mending a case means
  taking it off the list: the sweep fails until it is.

> **Done when** a user imports a real CAD part, paints a boundary condition on a
> face, and runs it — without writing a solver case by hand anywhere; and a
> two-body assembly runs with its interface named once and used by both sides.

**Done (21 September 2026), as part A.** Both clauses of the done-when hold, each by
something that is run with the real solvers: `tests/check_cad_part.py` and
`tests/check_cad_assembly.py`, over saved studies opened the way the app opens
one; and through the app's own handlers in `tests/test_cad_gui.py`.
Milestones 4 to 6 are not done: Casper parked them as stage 6b at the
checkpoint. Of the bullets above, that leaves the recommender, "one geometry,
two descriptions" and "repeated geometry" undone, and the mesh-quality bullet's
"relationship recorded" done for a mesh against its geometry but not yet for a
mesh against a constructive-solid description.

| | Measured |
|---|---|
| A real CAD part, a condition on a face, a run | `examples/engines/bracket_study.json`: `bracket.step` - a plate with a hole through it and a boss on it, nine faces - two faces named, held at 310 K and 300 K, 150 W inside. 1,466 nodes; every node a name holds lies on the surface the name was given to (all 43 of `hot` at z = 22 mm); `hot`'s area is OpenCASCADE's, pi 8^2 mm2; hottest node 319.8 K, inside the plate; balance at rounding; CalculiX by the study's own `backend` answers every node to 5.0e-5 K. No solver case exists anywhere |
| Held to an answer nobody chose | `tube_part_study.json`, a hollow cylinder from a STEP file, 400 W in its wall between 600 K and 400 K: every one of 6,257 nodes within 2.49 K (1.25 % of the span) of the closed form; the same cylinder as the app's own `tube` is 2.39 K from it and agrees with the part to 2.3e-3 K in the mean - the distance is the mesh's, and the import took the path a primitive takes |
| The unit | the same cylinder from a file declaring millimetres and one declaring metres arrives 20.000 mm across and 40.000 mm long from both; `unit` in the study is what was applied |
| A name is kept by what the face is | OpenCASCADE's type, area, centre and box, matched among the body's own faces to 1e-9 of its size. Measured first: a signature survives a STEP or BREP round trip to 7e-15; the nearest other face of the bracket is 0.13 away. An edit elsewhere renumbers every tag and moves no name; an edit of a named face refuses the name, saying what it was and what is nearest. A name written on a face *inside* a STEP file does not arrive through gmsh 4.15.2 (a part's PRODUCT name does) |
| Named in the app | Import part shows the part's size in millimetres before importing; Name faces gives names from the face list or by clicking the part, every name makeable, editable and removable from the list alone; a face given to a second name is moved and said to be. Driven through the real handlers, two real canvas clicks among them. Re-meshed at 4 mm and at 2 mm the names are the same faces, and their triangles' area closes on OpenCASCADE's as h^2 (the boss's top -3.85 % and -0.97 %) |
| The part's file | referenced, never copied: relative in the study file when it sits by the study, found again when the two move together, named when it is missing, refused with both sizes when it has changed size, run with a note when it was only saved again. Its SHA-256 is its identity, so part files are kept byte for byte (`.gitattributes`) |
| Mesh quality, and a mesh against its geometry | every mesh is recorded under its body's name in the run's provenance: the part's digest, the mesh's own fingerprint, the size asked for, the share of the volume its elements enclose (the bracket at 3 mm: 99.96 %), each named face's triangles against OpenCASCADE's area, and gmsh's `minSICN` of every element - worst and where, the lowest tenth, the median, how many under the floor, the count by tenths. Two engines meshing one body leave two records of one geometry. On the mapped path the record is made where the mesh is and travels beside it; study 28's pin reads -1.634 % there, the number stage 5c handed over. *(Measured again in stage 6b's milestone 2: study 28's own pin, 40 cm long at its 1.5 mm, encloses 1.642 % less than its cylinder; the 1.634 % was a pin a tenth as long, in the second review's probe.)* |
| Two bodies that touch | `wall_study.json`: `wall.step`'s two slabs, named in the file, the face they share stated once as `Lower\|Upper`. One conformal mesh, one system, a conductivity and a source each, both backends. Shared face 312.107 K against the closed form's 312.121, read the same to the last digit from both bodies at the same 144 places; every node within 2.1 % of the wall's 56 K rise; Upper's hottest node 356.37 K inside it, closed form 356.20; CalculiX, two materials in one deck, to 5.0e-5 K at every node of both |
| A balance that can fail | each body's `energy_balance` is its own account of the shared face, by its own elements' gradient - scikit-fem's one-sided facet basis. Lower's, whose field is linear: the closed form's 14.55 W to 0.31 %. Upper's, which carries the source: 0.114 at 2 mm and 0.057 at 1 mm, halving with the mesh. The whole's reactions balance to 7e-15 and the notes say that is by construction |
| Three in a chain | found by the fourth review's probe and pinned since: three slabs of one file, `A\|B` and `B\|C` stated, 300 K under and 400 K on top - a line from 300 to 400 K exact at every node, 20 W across each face by each side's own elements, balances at 1e-14. Two of the three solve too: the face shared with the one left out is an outer face, holdable, and said to be insulated when it is not held |
| Meshed from both sides | the shared face as two meshes of one object, 144 points against 342: linear-cell-interpolation carries a 70 K field to 1.6e-12 K, nearest-neighbor to 2.7 K, and rbf stops preCICE's participant on a flat face - refused by name now. One measured case; no UI |
| A body made of others | cut, fuse, common, OpenCASCADE's; the study keeps the recipe. `bracket.step`'s recipe made again from a box and two tubes: the file's volume to 1e-12. Combine on the geometry page makes one where the two bodies stand |
| D3b | two boxes that meet face to face say which face themselves, derived each time and never written; study 11 with a temperature goal added compiles, and the plan states the direction nobody stated; off `D3_REFUSED`. 15 remain, all the gradient-stress case (milestone 4) - 12 handed over, and one for each of the three new example studies |
| The 5d sweep | 0 of 713 over 47 files; the three new studies `same` in every column, `made` included; a named face and an interface are STATED KEPT, compared deeply inside `model`; its self-test breaks the code 33 ways (29 before) and needs each caught where named |
| What did not move | 27 of 27 older studies and 21 of 21 domain cases identical to `7c44418`, largest relative difference 0; study 28 comes back as saved; `make_studies.py` rewrites the 16 older examples byte for byte |
| The suites | `tests/run_all.py` 58 of 58 groups (55 before; `cad_parts`, `cad_gui`, `cad_assembly`), `scenarios/run_all.py` 22 scenarios and 153 checks, `tests/run_engines.py` 29 passed, none skipped, none failed (27 at `7c44418`; `cad_part`, `cad_assembly`) |
| The solver tier's log, start against end | line for line the same but the two new checks and one line: `openmc_profile`'s re-celled total reads 0 W where the start's read 1.78e-15 W - one unit in the last place of a sum of Monte Carlo tallies. Both readings are in logs from before this stage (stage 5d's final two read 1.78e-15), so it is the run's, not the code's; it was not traced further. The 27 shared checks took 3,195 s at the start and 3,390 s at the end. The one large mover, `qualified_studies` (198 s, then 350 s), was measured again: alone through the runner 302 s and then 231 s, and its script run directly, back to back, 212 s on `7c44418`'s export and 195 s on this tree - study by study within 0.5 s of each other but `03_repository`, 158.7 s and 142.5 s. It is the machine after two hours of load, not the code. (The start's `manufactured` and `qualified` overlapped the baseline snapshots, so those two timings are ratios). *(Re-read on 21 September 2026, in stage 6b: the comparison used there between solver logs had read 24 of the 29 rows - its tool column taken as one word, so the five "app numerics" checks were never compared. The comparison behind this row was not kept; its two logs were, and read again over every row - 27 at `7c44418`, 29 at the end and 29 at `e58e862` - they say what this row and the next say, digit for digit.)* |
| The solver tier once more, on the last code | the whole tier on `e58e862`, after the third and fourth reviews' fixes: 29 passed, none skipped, none failed; against the start's log the same two new lines and the same one line, `openmc_profile` reading 0 W. `qualified` read 1,564 s there against 893 s and 869 s before, and was not left at that: alone it took 964 s straight after the tier, the code before the reviews' fixes 852 s next, and this code again with the machine idle 837 s; a compile of a stack study costs 2.5 ms on either. The machine, not the code - and what made the machine slow that once was not found |

What changed: `g4cad.py` and `g4cadui.py` are new; `g4volmesh` gained the `cad`
shape, meshing together, the multi-material deck, the record and the face mesh;
`g4fem.Solid` `measures_of` and `crossing`; the meshfem bridge solves bodies
that share a stated interface as one; an engine adapter can say what a machine
lacks beyond its solver, what it refuses, and what it remarks on, all at
compile; `g4regions.touching_faces` and the stack's derived direction in
`g4domain`; `g4mapping` refuses an rbf map of a face; the geometry page has
Import part, Name faces and Combine. No catalogue method, no study file, no
bridge, nothing in `g4system`. Four reviews - `problems_stage6.md` (milestone
1), `_review2.md` (2), `_review3.md` and `_review4.md` (3, two rounds) - each
finding resolved with a test that fails on the code before. Gate's audit held
on `275e58c` and closed part A on `98548e4`, the third review's resolution;
the fourth review's three P3 fixes (`e58e862`) have no review round behind
them, and Gate checked them on a clean export in place of one.

Corrections to the plan, found by doing it:

- **gmsh writes every STEP as millimetres, and OpenCASCADE's target unit
  outlives a gmsh session.** After one import in metres a later "default"
  import is in metres too. The unit is set before every import, and test parts
  are built in millimetre numbers so the file is true.
- **Scaling a unit-less BREP in the kernel is not harmless**: `dilate` turned
  every plane and cylinder into a B-spline and moved the bracket's volume by
  1.6e-4. OpenCASCADE's STEP translator applies the unit instead.
- **A name made safe is a name made ambiguous, again** (first review, F1): a
  deck's node set spelled from a face's name made `Hot` and `hot` one set to
  CalculiX, which ran and gave neither face its value. Sets are numbered. The
  same held for a body's name on the deck's heading line, which my own test
  found.
- **"Names that still fit are kept" is not "so mesh the changed part"** (F2):
  the model weighed a lengthened part by its old record. A part whose size is
  no longer its record's is refused with both numbers; a file merely saved
  again runs with a note; Name faces is what measures a changed part again.
- **Fragment splits faces and gmsh keeps no lineage for them**, so a file of
  several solids is seen fragmented by everything - importer, painter, mesher.
- **The sweep could not see a lost interface in what would run**: its plan
  fingerprint never read the geometry an engine meshes from. Found by its own
  self-test not catching its own breakage.
- **On the mapped path the mesh record compared the mesh with itself** (second
  review, H6) and read -0.000 %.
- **preCICE's rbf has no answer on a flat face and does not say so.** Stage
  7b's interfaces are surfaces; they are carried by linear-cell-interpolation.
- **D3b's refusal was a contract a test pinned on purpose.**
  `test_a_box_contact_must_say_which_face_it_touches`
  (`tests/test_method_contracts.py`) held the old contract: a contact between
  two boxes is refused until `contact_face` says which face, because "a box
  cannot" say it. It was mended by changing the contract in the open, and the
  test became three: `test_two_boxes_that_meet_face_to_face_say_which_face_
  themselves` - touched on one axis a box has a direction, the minus face its
  front, and the plan states it; `test_a_box_touched_on_two_axes_still_has_to_
  be_told` - refused as before, now saying why; and `test_which_faces_of_two_
  boxes_touch`. The old test's last lines (with conduction off the plan is
  ready) went with it.
- **A direction derived is a length owed** (third review, K5). D3b gave a
  touching box its axis and named the box's own faces as the profile's ends,
  while the profile stayed the equivalent slab: a quarter of the resistance
  for study 11's cells, a ten-thousandth for a plate touched edge-on. Where
  the contacts give the axis, the block is the box's extent along it and its
  cross-section, and the plan says the length. No shipped study stacks a box
  that touches another - measured - and the snapshots did not move.
- **Two people's words joined into one string, a third time** (K2, K1): the
  union keyed a face `<body>:<face>` and told a shared face by its key having
  no colon, and by two bodies spelling a face alike. An interface called
  `steel:oxide` was nobody's, and two faces became one key, held at the wrong
  value with no error. A key is looked up and never read; a shared face is one
  the geometry's interfaces state. The test that puts every printable mark
  into every name at once then found one more of the kind: two interfaces of
  one body under one name were one entry, the second over the first - refused
  by name now.
- **A key that is written has to be read** (K3): `conformal: false` was solved
  as conformal. Refused by the interface's name now.
- **Curvature sizing does not close the pin's 1.64 %** any cheaper than uniform
  refinement; it falls as h^2 either way (0.41 % costs 49,000 nodes). It is
  bounded and published, not reconciled - milestone 5 says what it does to an
  answer.
- **A Tk double-click binding swallows the second of two quick clicks**, so
  give-then-take-out on one face did nothing; the painter has a button instead.

What part A does not do:

- **An edit that changes a named face refuses its name** - a hole put through
  it moves its area and centre. That is the safe side, and it costs a second
  naming.
- **Two solvers iterating across an interface** is stage 7b's; here two bodies
  that share a face are one solve, and a held face may not be the shared one.
  Bodies from separate files, or the app's own shapes, are each meshed alone.
- **Boundary values are one number per face**; a field on a face as a boundary
  value arrives with 7b's exchange.
- **A part's place.** A part is meshed in its file's own frame; nothing in
  part A reads a `pos` or a rotation against it, and an assembly's bodies are
  in one file's frame. (A recipe's operands are placed by their `pos`.)
- **A box that touches nothing is still its equivalent slab** - volume over
  surface - since nothing gives it a direction. One whose contacts give it a
  direction is the box's own length along it (third review, K5, below).
- **A study moved "with its part" does not take its solver connection with
  it**: an engine's `config` path is relative to the repository, as it always
  was.
- The geometry preview draws a part as the box measured around it; the Geant4
  generator refuses the shape by name; a `meshfem` worker in a container would
  not find a part's file.
- Face **colours** in a STEP file were not measured: nothing here writes them.
- The test parts are made by gmsh's own OpenCASCADE kernel
  (`examples/engines/make_cad_parts.py`); no file from another CAD system has
  been through the importer.

**The indicators did not move**, and were not expected to: study files are
frozen until stage 8, and the three new studies are examples. 2,502 unknowns
(old count 41) and 1 of 28, re-derived by `tests/indicators.py` at the end.

### Stage 6b — The rest of the geometry loop *(parked 21 September 2026 on Casper's word; begun the same day on his go, as a stage of its own before stage 7; done 24 September 2026)*

Three pieces of stage 6 that its done-when did not need. Each has a consumer
and a latest point; none blocks stage 7 or 7b. Whoever picks one up sends Gate
a short plan first, as for any milestone. Gate's conditions for each (C6, C7,
Q2, Q3 of its answer to stage 6's plan) stand.

*(21 September 2026.)* Casper's go ("the problems ongoing from stage 6 as
stage 6b can be fixed right now") unparked it; Gate approved the plan with
conditions, in the order below: milestone 1 the recommender, 2 the two
descriptions, 3 repeated geometry and a part's place (reviewed as 3a+3b and
3c); and, on Gate's ruling during milestone 1's review, M1b between 1 and 2.
**Done (24 September 2026): milestones 1, M1b, 2 and 3 (3a, 3b and 3c) are
built, and each closed at review - milestones 1 and M1b by their two rounds
each, milestone 2's two rounds resolved (the last finding of its second, Y1,
on Casper's decision, `a85203d`), 3a and 3b holding on their first, 3c on its
second (review 9, whose six findings, none blocking, are resolved in
`0470da0` and read at Gate's audit).** Their bullets say what each does and
what was measured; the stage's measured table is at its end.

- **The recommender resolves, compiles and goes back** (stage 6's milestone 4;
  handed over by stage 5d). The recommender still picks a gradient stress
  beside one temperature, which the compiler refuses - one ordinary action
  away from a reopened study. **15 measured cases** are `D3_REFUSED` in
  `tests/reopen_sweep.py`, asserted refused by name, so the suites stay green
  and the defect stays visible; mending one means taking it off the list.
  Measured, read-only, on 20 September: in all 14 `+goal` cases the
  recommender's next candidate in its own order,
  `thermal_stress/constrained_1d`, compiles, and one compile costs 0 to 4.5 s
  (study 28 meshes); the fifteenth is a `+phen` on study 08. The refusal is
  `g4mech`'s own check. *Latest:* before stage 7 changes how a goal reaches a
  method, since that is this code; at the latest before stage 8 ships, where a
  user will ask a stress of a body an engine heats. This is its second move -
  5d could not mend it, stage 6 did not reach it. *(Gate, at stage 6's audit:)*
  **stage 7's plan answers, as its first question to Gate, whether the stage
  touches how a goal reaches a method** - new kinds of goal on fields almost
  certainly do. If it does, this piece is stage 7's first milestone, not a
  latest point somebody may remember.
  **Built as stage 6b's milestone 1 (21 September), and mended on its first
  review.** The resolver walks a copy, asks the compiler's own model step
  (`g4compile.refusal`, the `_model_step` every compile runs first) of what it
  adopted, sets aside a method of its own choosing that the step refuses as
  unfit for a body (`g4system.Unfit`) - in that body alone, which then gets a
  domain of its own - walks again, and then walks the study itself once; each
  set-aside is said in the compiler's words, with whatever else the refusal
  was about. All 15 cases are off `D3_REFUSED` - each goes back to
  `thermal_stress/constrained_1d` and compiles - and the 14 refusals that are
  the user's own answers stay refused, each asserted by its words
  (`USER_REFUSED`). Measured before any code: the model step costs 9.6 ms over
  all 47 files (study 27's first call, 127 ms, is scikit-fem's first import,
  not the build); which module is imported first changes no candidate and no
  pick (four orders, 0 of 369 picks); and a resolve is the same on a machine
  without Cantera, gmsh or OpenMC. A missing library (NumPy, scikit-fem) says
  `Unavailable` all the way out, so what a machine lacks is never gone back
  from.
  *(Its first review, problems_stage6b.md.)* The line between going back and
  not was first drawn by phase - a method's check, never its claim - which is
  not what a refusal is: of every goal a person could add to a shipped file,
  one at a time (9,692), 390 went back from a refusal asking for an input and
  72 stayed refused on the resolver's own choice that could not fit. Now a
  refusal says its kind where it is raised - `Unfit` (a gradient in one
  temperature, a method on the cells of a body that has none, a second writer
  the resolver brought) or `NeedsInput` (a face, a length, a nuclide list, the
  contact geometry) - and only `Unfit` is gone back from, in a claim or a
  check alike. A set-aside is per body, and a body the resolver extended a
  stated or answered domain to is the resolver's to take back. Over the 9,692
  goals, none is left refused on an unfit choice of the resolver's own; 940
  stayed refused on an input nobody gave, which is the user's (behind 50 of
  them an unfit method waited - corrected by the second review, below); six
  on 11_heart are the file's own domain made unfit by the resolver's
  inventory per cell, handed to stage 7 by name.
  Built from their goals alone, 12 of the 47 files are refused - the same
  twelve as before this stage, each asserted by what it asks: five contact
  faces nobody states, three decay chains with no nuclide listed, two with
  nothing computable, and two goals on a field nothing publishes. The review
  also found (N1) that a zero the catalogue says "takes the material's own"
  was read as the number zero by the stress domains, which every door seeds:
  the resolver's gradient computed 0 Pa on study 27's wall, where the same
  method stated with no numbers computed 133 MPa. The stress methods now
  read such a zero as the material's own (`Domain.stated_or`), a constant
  neither the method nor the material gives is asked for by name, and the
  seeded stress-free temperature is the body's own start, as stated-with-
  nothing always was; no shipped file moves. The same scan, set against every
  ready method's defaults, found the defect in a dozen more methods -
  fatigue, crack growth, corrosion, both flow networks, every schedule's
  stop, a drive's start, and an activation energy declared in kJ/mol and read
  in J/mol (Norton creep). By Gate's ruling they are not this milestone's:
  they are `KNOWN_DEFECTIVE` in `tests/test_review_stage6b.py`, each asserted
  still so, and mended by milestone M1b below.
  *(Its second review, problems_stage6b_review2.md, resolved on top of M1b.)*
  Round 1's five held. Giving each input as a person would - which taking the
  asking domain out, the way "nothing unfit waits" had been measured, cannot
  do - found a contact asking a body solved as one temperature for its
  partner, and every answer meeting "no thickness", then as the user's own
  refusal. A contact now asks whether a body can take a pressure before it
  asks for a partner, as the gradient does: of the 58 contact goals, 50 go
  back to a question in the resolve, and the eight left (11_heart's six
  cells, the rod's fuel and cladding), given their partner and resolved again
  as the app does, ask for the surface input and never meet an unfit method -
  each asserted by name; 950 of the 9,692 goals stay refused where 1,000 did.
  And a yield margin with nothing to give it a yield strength - study 07's
  electrolyte, a ceramic with none in the materials table, whose margin the
  study had published as NaN in every sample since it shipped, the only NaN
  any shipped study recorded - is not published at all, and a goal that
  would read one, as its own number, a reduction or a criterion, is refused
  at compile, naming the input (Gate: a NaN never enters a goal, a reduction
  or a criterion). Measured on the tree before its commit: no shipped study
  records a NaN in any sample; 07 lost that one signal and nothing else; the
  other studies identical to `d36f2a3` but for study 28's last bits (k 1.8e-14
  relative, OpenMC's spread); the 21 domain cases identical; the 28 files
  exported byte for byte; the solver tier 29 of 29, every summary the same.
  Losing a shipped study's recorded output comes to Gate before the commit,
  even where Gate's own ruling implies it (Gate, after this one). **From
  `ff9a0fd` on, the snapshot baseline for study 07 is `d36f2a3`'s less
  `model.yield_margin@Electrolyte`**, and every other study's is unchanged -
  what Gate's audit and the reviews compare against. So that a NaN cannot
  ship unseen again (Gate's condition), `study_snapshot.py compare` names
  every signal that is not a number in any sample and never counts its study
  identical, and the study files group asks it of every study it runs; both
  fail on `d36f2a3`, on 07 alone.
- **M1b - a zero that means "the material's own" is read that way wherever
  the catalogue says so** *(added 21 September 2026, on Gate's authority under
  Casper's go for stage 6's ongoing problems: these are wrong numbers a user
  gets silently - a schedule stopped at t = 0 is a dead study)*. Parameter
  handling only - no new method, no new numerics; each change with a test that
  fails on the code before it; `KNOWN_DEFECTIVE` shrinks to empty or to named
  leftovers. **Hard line:** if any of the 27 snapshots, the 21 domain cases,
  the 28 exported files or a solver-tier number moves, it goes to Gate before
  any commit - a shipped number moving means a shipped study was computing
  from a misread parameter, and that is Casper's to hear first. The Norton
  creep unit is a physics judgement, laid before Gate first. Reviewed as its
  own milestone, two rounds: five milestones in all.
  **Built (21 September).** Every entry but Norton creep's came off
  `KNOWN_DEFECTIVE`, each with a test that fails on the code before it
  (`tests/test_seeded_defaults.py`): under a held stress a fatigue and a crack
  grow as they do with nothing stated, a parabolic oxide takes its own
  activation energy, both loops run on the body's own coolant and its own
  heat, a pumped loop on its head, every schedule to the end of the clock,
  and a drive starts where the geometry puts it. And Norton creep, on Gate's
  word: its activation energy was declared twice - on the method as 280
  labelled kJ/mol, which won, and in the parameter table as 280e3 J/mol, which
  the method reads in J/mol - so a creep any door made ran a thousand times
  too easy; the stray declaration is gone, and a test holds that no parameter
  is declared twice two ways. The one other was the stack's `nodes`, inline 20
  over the table's 10: on Gate's word it is declared once, 20 - what every
  door seeded and every shipped stack states, so nothing a user sees moves.
  The code's own fallback, for a stack built with no settings at all, stays
  10: set to 20 it left the 21 domain cases identical but moved seven held
  test numbers (six in `test_physical_contract`, one in `test_reductions`,
  whose fixtures build stacks with no `nodes` - 304.24 K at 10 cells against
  305.82 at 20), so by Gate's rule it is listed with its cause and not moved.
  Parameter handling only; two defaults changed (the drive's start, to the
  blank its words always named; Norton's Q, to the table's). **A study saved from the app before this
  carries what the door seeded as stated values, Norton's Q = 280 among them,
  and keeps it: stated is kept (stage 5d).** No shipped or example file does;
  a user's own file might, and nothing second-guesses a stated number.
  Measured on M1b's own tree before its commit (Gate's hard line): the 27
  older studies identical to `989bfa3`, study 28 within OpenMC's run-to-run
  spread, the 21 domain cases identical, the 28 study files exported byte for
  byte, and the engine tier 29 of 29 passed with 28 of its 29 summaries
  identical to the stage's start - the 29th a re-celling residual that reads
  1.78e-15 W or 0 W from run to run (0 W in five earlier logs, 1.78e-15 in
  two). On Gate's word the comparison between solver logs now reads that
  residual as "below 1e-12 W" (HANDOFF's trap), and M1b was committed as
  `d36f2a3`. That comparison had read 24 of the 29 rows - a two-word tool
  column, so the five "app numerics" checks were skipped - and now fails if
  it reads fewer rows than the runner reports; read again over all 29, this
  paragraph's numbers hold.
  *(Its first review, problems_stage6b_review3.md, resolved on top of M2.)*
  M1b's own list held - shown by running each method by both
  doors - but its claim, "everywhere", said more than the scan measured: the
  scan read the domain classes' source, and a wrapped block's settings are
  resolved in `BlockDomain`, where eight parameters of five methods still
  differed by door (a radiator stated with nothing lost heat by conduction to
  0 K; a decay chain stated with nothing ran a demo Mo-99 chain). And the
  controllers had no words at all: a PID's setpoint was seeded 0.0 and a trip's
  or a switch's limit 1.0, on a temperature - every door's PID drove its body
  toward 0 K, and the resolver adopts one, for a goal on a position, in 224 of
  the 9,692 goals a person could add. Now, on Gate's placement: nothing stated
  is the catalogue's value for a wrapped block; a setpoint or a limit has no
  default and is asked for by name, never assumed - the 224 ask for it; the
  scan asks each wrapped block's domain what its block is handed, and a test
  runs all eight by both doors. Measured on the tree before its commit,
  nothing held moved: the 28 studies identical to M2's but for study 28's
  last bits (k 2.2e-14 relative), the 21 domain cases identical, the 28
  study files and the 48 engine examples made again byte for byte, the
  solver tier 30 of 30 with every summary the same digit for digit;
  `run_all` 62 of 62; and Reviewer's S1, both doors run: 42 methods the
  same, one different - the stack's listed nodes.
- **One geometry, two descriptions** (milestone 5): a record of the
  relationship between a body's mesh and its constructive-solid description,
  the faceting deficit published so a criterion can name it, and DAGMC
  measured against writing CSG (in a throwaway conda environment in WSL, not
  `omc`; adoption its own commit and its own line to Casper). Part A already
  records the deficit beside the mesh where it is made - study 28's pin's mesh
  encloses 1.642 % less than its cylinder (the 1.634 % once written here was
  a pin a tenth as long) - and
  measured that curvature sizing closes it no cheaper than uniform refinement
  (h^2 either way). *Latest:* the opening of stage 8, beside
  "the transport geometry follows a displacement field", which moved there
  first and has the same consumer.
  **Built as stage 6b's milestone 2 (21 September).** Each description is now
  measured against the body's geometry, every run, where it is made. OpenMC's
  cells: its own stochastic volume of the cells the connection names
  (`g4native.described_twice`, a separate `openmc --volume` before the
  transport, cached under the model file's digest in `<workdir>/volume_cache`),
  against the body's volume - measured on study 28's compiled engines, the
  pin's cylinder by its formula, which is what the flux is divided by, so the
  heating per cubic metre carries none of the faceting. "They agree" only
  within three sigma with sigma under 0.3 % of the volume, "not resolved" when
  sigma is larger, otherwise "they differ". Study 28's slices: 21.1101 ± 0.011
  cm3 against 21.1241 - they agree, -0.066 %, 1.3 sigma. A mesh: the volume
  its tetrahedra enclose against the geometry's (`mesh_against_geometry`),
  where the mesh is made - in the app for a mesh the app sends, carried in the
  record that travels with it, since the worker has nothing to measure
  against. `volume_tolerance` on a connection refuses beyond it, with both
  numbers; with none stated, past 1 % is said: study 28's pin says its mesh
  encloses 1.642 % less than its cylinder. And the shortfall is published, so a
  criterion can name it, positive where the mesh encloses less:
  `mesh_deficit`, per engine mesh, kept by the body and the mesh's fingerprint
  and recorded beside the engine's ports as `<block>.mesh_deficit@<body>` from
  the first mesh made - a re-mesh records its own. The catalogue's `meshes`
  flag says which bridges have one - meshfem alone, held to what each bridge
  does by a test (CalculiX solved stage 6's wall through meshfem's bridge; its
  own runs a deck on the deck's mesh). The resolver credits it to the engine
  only where a goal asks, so nothing else resolves differently and no file
  changes; a goal on it in a body two meshing engines share is refused naming
  both, and in a body none meshes it is a question - all three asserted by a
  new sweep column, `+deficit`, with a wall the sweep builds with two meshing
  engines, and two self-test breakages. `series_for` now matches a recorded
  name from its block's dot: over the 47 files' 132 goal bodies it picks what
  it picked before, and a longer quantity ending in the goal's no longer
  answers it. Measured on the tree before its commit: the other 27 studies
  identical in every final number and field; study 28 gains one recorded
  signal, `engine_meshfem_precompute.mesh_deficit@Fuel` = 0.0164, and its
  other numbers move only in their last bits (k 6.2e-15 relative, OpenMC's
  spread) - shown to Gate before the commit; no NaN in any sample; the 21
  domain cases identical; the 28 study files made again byte for byte, and
  the 48 engine examples by their maker byte for byte with this commit's -
  one of which it changes: `bracket_study.json` states a `volume_tolerance`
  of 0.01, through `make_studies.py`, so the sweep has a stated one to keep;
  the other 47 are as they were; `run_all` 62 of 62; the sweep's self-test
  40 caught; the solver tier 30 of 30, every summary it shares with the
  stage's start the same; study 28's k the same to the five decimals the
  checks print, and within 2.5e-14 at full precision - OpenMC's own
  run-to-run scatter, the same between two runs of one input. The evidence
  that the volume step cannot move k is the route: the model.xml the
  transport is handed is byte-identical with and without it (M2's first
  review, which measured that).
  *(Its first review, problems_stage6b_review5.md.)* The results page read a
  goal, picked its series and tinted a body by a second copy of the rule the
  study reads a goal by, which the delimiting above did not reach: over the
  12,635 (quantity, body) pairs of the 27 studies that run without engines
  the two differed in 15, and the page coloured 01's Rod by its position and
  07's electrodes by moles of zirconia when asked for a state's short name.
  The copy is gone - the page calls `g4studytypes.series_for` - and a state is
  offered to tint by only under the quantity it is (`STATE_NAMES`, one table
  now): over 12,768 pairs none differ. And a goal or criterion on
  `mesh_deficit` whose meshing engine is asked only after the clock (`post`,
  `on_trigger`) is refused at compile, since it would be asked before its mesh
  exists and read nothing.
  DAGMC measured against CSG (throwaway env `dagmc6b`, omc untouched), under
  the rule set before measuring: k within 3 sigma of an equal-volume CSG
  cylinder, heating within scatter, slowdown under 10x. It passes: -137 ± 62
  pcm (2.2 sigma) at 1.5 mm and +5 ± 64 at 0.75 mm; 99.4-99.5 % of 1,280
  heating bins within 3 sigma; 3.8-4.1x slower; OpenMC's volume of the DAGMC
  fuel is the mesh's own tetrahedra within 0.6 sigma at 1e7 samples. Not
  adopted: its own commit and Casper's word. And the faceting itself moves k:
  DAGMC on the 1.5 mm mesh against the exact cylinder, +215 ± 61 pcm (3.5
  sigma).
  Found in the doing: study 28's pin at its 1.5 mm encloses 1.642 % less; the
  1.634 % the records gave was a pin a tenth as long, in a review's probe
  (`problems_stage6_review2.md`, 2.11e-6 m3). Study 28's pin is meshed at run
  time, at its first carry, not at compile - so the mesh's word travels in its
  record, not as a compile remark. gmsh's mesh of one cylinder differs with the
  last bit of its size: typed in metres it has 8,046 nodes and 1.621 % less,
  in the study's centimetres 7,975 and 1.642 % less.
- **Repeated geometry, and a part's place** (milestone 6): a part described
  once and placed by a rule - a tube bank, a fin array, a lattice of pins; the
  accessor move for `config["volumes"]` as its own commit with the snapshots
  and both sweeps run on it alone; a tube-bank example study. With it, because
  it is the same machinery: **a part is meshed in its file's own frame** -
  nothing reads a `pos` or a rotation against a `cad` body, so an assembly
  built in the app from two separate files cannot be placed (one file of
  several solids works). *Latest:* **stage 8's opening if the flagship has
  repeated parts or more than one file - which the candidate flagship does**
  *(Gate, at stage 6's audit: the validation target Casper and Gate have
  discussed is a heat-pipe microreactor, a ring of heat pipes around a core,
  several bodies)*; then it opens stage 8 together with the two-descriptions
  piece and the displacement text. Otherwise the breadth track.
  **Its first commit, 3a (22 September): the accessor move, alone.** Every
  reader of a geometry's volume list in the app reads it through
  `g4placement`, which needs nothing beyond the standard library:
  `described(config)`, the list as written and the list object itself - the
  editors, and code that writes into the entries of its own copy (a moment's
  positions, a preview's colours, a transport run's materials) - or
  `volumes(config)`, the bodies as placed, which everything that meshes,
  draws or solves reads, and which is the written list itself, by identity,
  until a body can be placed by a rule. 62 readers in 13 modules; eight
  functions that read a body's own cells' volumes, a different list under the
  same key, are named in `tests/test_placement.py`, which reads the source for
  any reader that goes around the two and for any write through the placed
  bodies. That second scan (Gate's C2) found one before the commit: the
  transport run's configuration writes each region's material into the
  entries it reads - its own json copy's, as they always were (the live
  entries keep theirs, measured the same on `2a82afb`) - and reads that copy as
  written now, so the write still lands once the placed bodies are built from
  a rule. A geometry with
  no volume list at all, which no door writes, reads as empty where some
  readers raised KeyError. Measured on the tree before the commit, nothing
  held moved: the 28 studies as `2a82afb` left them but study 28's last bits
  (k 3.0e-14 relative), no NaN, `mesh_deficit@Fuel` the one signal the
  `ff9a0fd` baseline lacks; the 21 domain cases identical; the 28 study files
  and the 48 engine examples made again byte for byte; `run_all` 63 of 63.
  **Its second commit, 3b (22 September): a part's place.** A body is solved
  where it is drawn. Its `pos` - summed up its mother chain, as the preview
  and the contact finder always read it - and a new `rotation`,
  {"axis": [x, y, z], "angle": degrees}, are one reading, `g4cad.placement`,
  which every placed thing asks; SciPy turns the axis and angle into a
  matrix, a turn about no axis is refused, a stated 0 is kept, and a turned
  mother is refused by name (turns do not compose up the mother chain in 6b).
  Nothing in the mesher or the solvers had read `pos` at all: the Import
  dialog asked where a part's origin goes, the preview drew it there, and the
  solve used the file's own frame. On Gate's ruling every body the app meshes,
  part or primitive, is now meshed where it is placed - in its own frame first
  and the mesh then moved by gmsh's own affine transform, because gmsh meshes
  a solid OpenCASCADE has moved differently (3,491 nodes; 3,500 moved; 3,481
  turned), which would make a body's answer and its `mesh_deficit` depend on
  where it stands. So a part and a primitive give the same field wherever
  they are placed, to rounding (nodes 1e-15 m, temperatures 1e-9 K, the
  deficit equal) - exactly at metres; at a kilometre the deficit holds to
  1e-13, the spacing of doubles there, not the method (Reviewer, review 7) -
  and a `probe(x, y, z)` reads metres where the body is placed. Measured once against NumPy's R x + t on nine placements of the
  tube part at two sizes: agreement 1.1e-16 m, volume 7.2e-16, minSICN
  2.3e-13, and nine apply-and-undo pairs 1e-16 m - gmsh's own route is used,
  NumPy's is not a second path. Before a body is meshed alone OpenCASCADE is
  asked whether it touches any other body where each stands (`occ.getDistance`
  within 1e-7 m, OpenCASCADE's own confusion distance; a body inside its
  mother is contained, as the geometry states, not touching): touching one no
  stated interface names, it is refused by name - meshed alone it would be
  insulated there without anybody having said so. Every placed mesh's record
  says which path put it where it is: "placed mesh" or "meshed with ...".
  **Two files assembled.** Parts of separate files, each placed, are
  fragmented together and meshed as one conformal mesh (`mesh_together`); the
  face they share is found by OpenCASCADE where they stand
  (`g4cad.describe_placed`, and the Geometry page's "Where parts touch", which
  states it again after a move). A name stated on a part alone is found on it
  in its own frame, placed by OpenCASCADE, and found again after the fragment
  (Gate's ruling 3): by what it is where the fragment left it whole; by the
  fragment's own out-map where it split it - its pieces accepted only if each
  is a face of the part and together they are the whole face, since the
  out-map of an untouched face is empty or names another (measured) - the
  shared piece becoming the interface and the rest keeping the name, said:
  "lower_top: 300 of 400 mm2 kept; 100 mm2 is the interface with Small". A
  named face that became all interface is refused by name. Known limit: a
  neighbour touching only a sliver smaller than g4cad's match tolerance (1e-9
  of the part's size) leaves the rest matching the whole name, and no "kept"
  line is written - in practice such a sliver is refused first, by the
  mesh-quality floor: a strip 0.001 mm wide gave an element of quality 0.0006,
  under the 0.05 floor (review 7). The wall from two files - its upper slab drawn in its own
  file, turned a quarter turn and placed onto the lower
  (`wall_placed_study.json`) - shares exactly the one-file wall's recorded
  interface (apart 0), and `check_cad_assembly` holds it to the same closed
  form under both backends: the face they share is one face on both, at the
  same 144 places, and reads 312.1105 K against the closed form's 312.1212 K
  and the one-file wall's 312.1074 K, with CalculiX within 5.0e-05 K of the
  app's backend at every node. The 3 mK between the two walls is two
  different conformal meshes - one fragmented from two placed solids, one from
  a single file - both inside the discretisation error the closed form
  measures; the placement itself moves nothing (the same field at any pos, to
  1e-9 K). Not done in 6b: a primitive and a part that touch are not meshed
  as one - `mesh_together` refuses one of the app's own shapes with a part,
  because a part's named faces are found by their OpenCASCADE signature in the
  file it came from and a primitive has no file. Stage 8's opening lifts it,
  where a core built of the app's own shapes has to hold CAD pipes.
  Two stage 6 defects found and mended here, each with a test that fails on
  `2a82afb`: the import answered every solid in the model and fragmented them
  all, where it assumes an empty one - a box cut by a CAD part came back "Tube
  is 3 solids"; it now answers its own and fragments only its own (the cut is
  136.931 cm3, the box less its groove by closed form).
  What cannot honour a turn refuses it by name: the contact finder for two
  boxes or two tubes, the Geant4 generator, and DAGMC's surface script; the
  preview says it draws a part unturned. An OpenMC connection refuses a body
  placed anywhere but its own origin - its cells are where the model file
  puts them, which nothing tells of the placement - until the transport
  geometry is described from the app's own (stage 8). `rotation` is a stated
  key inside a body, kept like the rest of it; `wall_placed_study.json`
  states one, and the sweep's self-test drops it on the way to the file.
  Measured on the tree before the commit: the 28 studies as `d26e26f` left
  them but study 28's last bits (k
  8.7e-15 relative), no NaN and the baseline's one new signal still
  `mesh_deficit@Fuel`; the 21 domain cases identical; the 28 study files byte
  for byte; the 49 engine examples and the 6 CAD parts made again byte for
  byte; `run_all` 63 of 63; the sweep 0 of 807 not same; its self-test 41
  caught; the solver tier 30 of 30, every summary as `1b2ad85`'s. Four checks
  held a count or a word this milestone changes - the corpus's 47 files, the
  19 engine examples, the 224 goals that bring a PID, and the words
  `mesh_together` refuses two files with - and each was read again before it
  was updated.
  **Its third commit, 3c (23 September): repeated geometry.** A body states a
  `repeat` - `{"kind": "grid", "counts": [nx, ny, nz], "pitch": [px, py, pz]}`,
  a `ring` of `count` at a `radius` about `"x"`, `"y"` or `"z"`, or a `list` of
  places - and is then a DESCRIPTION: the study solves the bodies it places,
  its INSTANCES, `Tube#1` .. `Tube#9`, each with its own name, place, mesh
  record and answer. What does not grow with the count is the geometry's
  list of bodies - one entry and its rule, whatever it places; the tube bank's
  file states its held pairs, its answers and its goals once per instance -
  nine pairs, nine answers, ten goals (review 8, B10) - and its matter once,
  on `Tube`, each tube stating only where it starts (review 9, D1). Of those,
  an instance takes its description's stated MATTER where the
  file states none for it by name (Gate's placement on B10: reading the
  description's own words, not assuming), on one principle - what describes
  the matter inherits, what is done to a body never does: `g4regions.
  INHERITED` lists what fills it, the state it starts in, which of its own
  processes run and the parameters of its matter they read (`mixture`,
  `temperature`, `chemistry`, `damage`, `displacement_energy`,
  `cascade_efficiency`, `defect_kinetics`, `sink_strength`), and a statement
  for the instance by name wins key by key - what its own entry states is its
  own, the rest of its matter still the description's (review 9, D2: it had
  won whole, and an instance stating only where it starts was left with no
  matter and out of the solve without a word); `NOT_INHERITED` its own name,
  a held temperature, a motion and its notes. A load, a held value, an answer
  or a goal is never inherited (C4): each is keyed by a body's name and the
  one rule refuses the description's; a description's matter that states a
  held temperature or a motion is refused by name, not dropped. Every key a
  region entry holds is in one list or the other - a test holds the shipped
  files' 128 entries and the app's own writer to it, and catches a planted key
  in neither. A repeat put on a body that has matter leaves every instance
  with that matter (it had left each with none). A save writes back what was
  stated: the description's entry as the file stated it, and an instance's
  only as far as its own entry stated or it has changed since (review 9, D1:
  it had written the matter out per instance, the reopen sweep called such a
  file `kept: different`, and the next edit of the rule lost the matter for
  the bodies it added). Whether a held pair may be stated once for every
  instance is stage 8's, beside the interface forms handed on below.
  `g4placement.volumes` expands it (M3a's accessor, which is what it was for:
  every reader moved onto it sees the instances unchanged, and a body with no
  rule still passes through by identity); an instance is looked up in
  `instance_table`, never taken apart, and `#` is written only there - a name
  written with it is refused, rule or none, where every reader of the placed
  bodies passes and in the two dialogs that write a name as typed (review 8,
  B2: it had been refused only in a repeated body's own name, so a written
  `Tube#2` beside a repeated `Tube` placed two bodies of one name; 238 names
  in 77 files scanned, none holds it). An
  instance's place is 3b's one reading, the body's own turn first and then the
  rule's (Gate's Q1; nine placed faces against SciPy's product to 1e-12 m, the
  other order failing eight of nine); the ring is written clause by clause -
  centre, plane, angle, facing - with a test each. A repeated body is nobody's
  mother, both ways (Q2). What cannot place a repeat refuses it by the rule's
  name: the Geant4 generator, the Geant4 transport run, an OpenMC connection -
  even for the instance at the description's own origin - and DAGMC's surface
  script, one test each (C3).
  **One rule for a name** (Gate's C11). A study names bodies in a dozen places
  - goals, loads, domains, answers, every setting an engine reads by body, the
  model's settings, the interfaces - and every reader had its own list: some
  refused a stranger in their own words, several passed it by without a word.
  `Study.stated_bodies` now lists them all and `g4study.names_refused` holds
  each to one wording where every compile starts (the model step, which the
  resolver's go-back asks too): a body passes; a repeated body's own name is
  its description and is refused pointing at its instances ("goal g1 and the
  load heat_load name Cell, which a rule repeats 3 times ... Cell#1, Cell#2,
  Cell#3"); anything else is refused naming the bodies there are. An engine's
  settings are read as the engine reads them (review 8, B1 and B7): each
  once, where it is in effect - the study's entry over the connection file -
  and in the form its bridge declares it reads it in (`Adapter.BY_BODY`:
  every bridge's `where`; meshfem's `boundary` only where it is kept by body,
  by the one test all five of its readers ask, and its `edge_precedence` and
  `conductivity` maps; OpenMC's and CALPHAD's `regions`; a reference case's
  `outputs` and `origin`). The first reading had read every key of a
  `boundary` as a body - so a connection stating one body's faces, the form
  ENGINE_INTEGRATIONS shows, was refused as "no body called side" - and read
  connection settings the study overrides. Measured before it went in: 420
  names in the 48 files, none refused; 0.05 ms a call; and again with the
  engines read so, 474 in the 49, none refused.
  The editors are handed what somebody wrote (C12): a pick on `Tube#3` on the
  Geometry page opens `Tube`, a rename carries every instance's matter, a
  delete says it deletes all of them.
  **One mesh, moved** (C5, C16). The instances of a description solved alone
  are meshed once and that mesh moved to each place by gmsh's own affine
  transform (`g4volmesh.meshed_family`, which meshfem's worker calls): one mesh
  call for nine, each instance's nodes the description's under its own (R, t)
  to 1e-15 m, the same node count, worst element and `mesh_deficit`, each
  published under the instance's name. Each is still asked on its own whether
  it touches anything, and **what touches is solved or refused, never left
  free-standing**: instances of one part that meet face to face (a bar at its
  own width) are fragmented and meshed as one where their faces are stated,
  and refused naming the pair where they are not (C14); tangent tubes touch
  along a line and share no face - OpenCASCADE's fragment says so - and are
  refused in words that do not ask for one (case b; and every touch refusal
  now says what OpenCASCADE says the two share, Reviewer's A3).
  **The tube bank** (Ruling 2: an example, not a 29th study):
  `examples/engines/tube_bank_study.json`, by `make_studies.py`, the tube part
  written once and repeated 3 x 3 at 30 mm; nine bore/skin pairs stated under
  the nine names, from a row/column rule that lives in the maker and nowhere
  else; 200 W in each wall. `tests/check_tube_bank.py`, new in the solver
  tier: every node of every tube within 1.54 % of its span of its own closed
  form T(r) at the 1.2 mm its connection states - discretisation, measured
  once at 2.4, 1.2 and 0.8 mm: 3.09, 1.54 and 0.76 %; 6,257 nodes and a
  `mesh_deficit` of +0.000029 in every tube, spread 0; each tube's balance
  2e-15 by g4fem and 1.4e-8 by CalculiX's reactions; with two tubes' answers
  swapped the check refuses both, and a copy with two tubes' pairs exchanged
  meets the pairs under their names, not the rule's for their places (Gate's
  K1 and C4); CalculiX within 5.0e-05 K on the same nine meshes. **And in a
  plate** (C1): three instances in the bores of `holed_plate.step`, placed and
  fragmented with it, each shared face one Cylinder of 628.3185 mm2 (2 pi r h
  = 628.3185), one face on both bodies, three distinct faces; solved as one
  under both backends (5.0e-05 K). Held on one field linear in height, the
  bores carry no heat: exact in the continuum, to discretisation on the mesh,
  measured at two sizes - the field is that line to 2.6e-4 of its span at 2
  mm and 9.7e-5 at 1 mm, since linear tetrahedra hold a linear field exactly
  only where every insulated facet is parallel to the gradient and a faceted
  cylinder's triangles lean; each bore carries under 7e-05 of the heat
  through its tube and each body's own account balances to 3.2e-05. With the
  tubes' ends held apart heat crosses the bores (-1.7 to +7.1 W), the whole
  balances to 4e-14 and the backends agree. Each body's own account there is
  printed, not held. What it is (review 8, B3, and Gate's decision (a) on it):
  a body's own account among several is counted by its own elements alone -
  what it puts in, what leaves its held faces as K T of its own tetrahedra
  (a held node on a face it shares counted with that face), and what crosses
  each face it shares by its own elements' gradient - so its one mismatch is
  that gradient's, which measures the mesh. It is not a defect of the fields
  (the backends agree to 5.0e-05 K, the whole is exact by construction); it
  has two causes, both measured by Reviewer (V9, V10). Where a shared face
  meets a held face or ends at a re-entrant edge - a tube leaving the plate,
  a corner the joined solid folds inward at; three bars in a row whose held
  bottoms meet the faces they share - the field is singular along that edge
  and a one-sided gradient closes far slower than the mesh size: Tube#2 reads
  0.436 of the heat through it at 2 mm and 0.310 at 1 mm, 6.4 of its 6.6 W
  miss within half an element of the edge; measured at those two sizes only,
  by factors and not one exponent, the three tubes close by 2.4, 1.41 and
  1.43 each halving, the end bars by 1.57 and 1.66 and the middle bar, both of
  whose shared faces end at such an edge, by 1.07, and the plate's own account
  grew, 0.037 to 0.048 - measured, with no cause found for it and none
  claimed - where the wall, with no such edge, halves (1.99). A held node on a
  face a body shares is counted with that face, whose gradient flow is taken
  over all its nodes, so nothing is counted twice (the first build counted the
  edge with the held face too, and read 0.238 for the first bar below, not
  Reviewer's 0.0997). And until (a) a body's held faces were the
  whole's reactions, which credited to it what a neighbour's elements draw on
  the edge where its held face meets their shared face: the bars' first read
  0.447 at 2 mm, 86 % of it that, and reads 0.0997 now - the gradient's miss
  alone - and 0.0635 at 1 mm. The plate's accounts did not move with (a), to
  six digits, nor did the wall's, to the last.
  **The ceiling, measured with it off** (Gate's Q4): the tube bank at n x n,
  run as the app runs it, against study 28's own run on the same machine
  (99.9 s, the app at 131 MB; OpenMC in WSL and the meshfem worker are
  processes of their own and not counted): 9 tubes in 9.9 s, the app at 236
  MB; 49 in 84.3 s, 925 MB; 64 in 137.9 s, 1.18 GB; 100 in 328.3 s, 1.80 GB,
  its worker 1.93 GB beside it - 209 s of the worker's 284 asking each tube
  whether it touches any other, each asking it of every body, built afresh.
  At most **49** bodies placed by a study's rules, all its rules together: the
  most that still runs within study 28's own time; the refusal says both
  measurements and "Place fewer". It bounds what rules place and only that - a
  body written out by hand is its writer's own doing, and sixty of them place
  as they always did (review 8, B6, Gate's placement: the first count took in
  the written bodies only where some rule placed one too, and its refusal
  offered writing the instances out, which costs the same, as a way round).
  Stage 8's ring of 8 to 12 sits far under it; a lattice of hundreds is the
  SMR's, and asks the touch question once for all first.
  **A stage-5c defect the tube cases exposed, mended here on Gate's ruling:**
  meshfem scaled a body's `energy_balance` by the net flow over its boundary,
  which is zero for a body with nothing released in it and two faces held - a
  lone tube, bore and skin held, published 1.0, the plate's tubes -0.82, 0.91
  and 0.26: rounding over rounding. Every balance meshfem publishes is now one
  function, `g4native.energy_balance`, over the gross flow - the larger of
  what brings heat in and what takes it out - per face where the flow is known
  per face, per node for CalculiX's reactions; ENGINE_INTEGRATIONS says it in
  words. A lone body with 0 W and two held faces published -1.0 and publishes
  -2.3e-15; a body with a source and one held face publishes the same number
  on both commits (-8.952838470577182e-15, measured on each); a body with a
  source that also takes heat in at a held face is scaled by more and reads
  smaller (-7.0e-15 -> -1.4e-15). None of the 28 studies moves; the solver
  tier's lines whose balance moved are listed on the hard line below, changed
  by the definition, on purpose.
  Two 3b defects mended here, each with a test that fails on `a85203d`:
  `mesh_together` sent one-solid parts of one file to the one-file path, which
  refused them as "one file's one solid twice" - so instances of one part could
  never be fragmented together; and two bodies placed in the very same space
  fragment to one solid, one piece each, which the fragment's piece count
  cannot see - refused now, in the mesher and in `describe_placed`.
  **What 3c does not do - refused by name, each with a test:** a motion on an
  instance (both movers move the written entries, so it would move nothing
  while the reactivity read it); a ring with no axis, count or radius (an
  absent axis had been read as `z`), and a ring off a principal axis; a grid
  pitch of 0 across more than one body; a repeated body as anybody's mother; a
  repeated body's own name - its description's - for any stated thing; a
  body's name written with `#`; and more than 49 bodies placed by a study's
  rules (9, 49, 64 and 100 tubes ran in 9.9, 84.3, 137.9 and 328.3 s, study
  28 in 99.9 s). **Nor this, said rather than refused:** a
  repeat is written in a file, not in the app - the Geometry page shows the
  instances and edits the description, and has no control for the rule; a
  study whose rule cannot be read does not open, "Open study" says why, and it
  is mended by hand; the "describe it in words" door changes a body written
  once and says of an instance, or a description, that it is changed on the
  Geometry page (review 8, B8). **Handed on by name:** an interface stated
  once for "every instance to X" or "each instance to its neighbour" (both
  refused today by the one rule for a name - stage 8, which has a consumer); a
  repeated mother (nine mothers need a naming rule for their children - stage
  8); a ring about any axis but x, y or z (the rotation taking z to it is
  SciPy's `align_vectors`, in `g4cad.placement` - nothing needs it before stage
  8's ring, which is about z); a primitive and a part meshed as one (3b's
  limit, above - stage 8's opening); asking the touch question once for all
  rather than once for each instance, which is what costs at a hundred; and a
  face named on the description and wholly shared on some instances - Ruling
  3's rule, read per instance, refuses such a name on every instance whose
  neighbour covers it, even where nothing is held on it there, so a row of
  touching instances cannot hold its two ends by one name (a face no
  neighbour touches can; review 8's observation) - stage 8's ring will want
  to name faces some of its instances share.
  Built from its goals alone - the sweep's `fresh` - the tube bank is the
  thirteenth file the compiler refuses, as it should: with no meshing engine,
  its goal on `Tube#5`'s `mesh_deficit` is refused as milestone 2 refuses a
  deficit nothing meshes.
  **The indicators did not move, and were not meant to:** 2,502 unknowns and 1
  of 28 studies with an external solver - the tube bank is an example. Beside
  the headline, never in it: described, one tube's 6,257 nodes; placed, x9.
  Reviewer's review 7 (round 1 of 3a+3b) is resolved in this commit: A1 one
  reading of a stated turn for every reader and the record, A2 the placement
  scan by a rule, A3 the touch refusal's words from OpenCASCADE.
  Measured on the tree before the commit: the 28 studies as `a85203d` left
  them but study 28's last bits (k 9.2e-15 relative; its Fuel's balance
  2.3e-16 -> 1.1e-16, which the old rule and the new give alike on that run's
  own request - one of the values it has read in earlier runs, OpenMC's
  spread), no NaN and the baseline's one new signal still `mesh_deficit@Fuel`;
  the 21 domain cases identical; the 28 study files byte for byte; the 51
  engine-example files and the 8 CAD parts made again byte for byte;
  `run_all` 64 of 64; the sweep 0 of 822 not same; its self-test 43 caught;
  the solver tier 30 of 30 with every summary as `41133c3`'s. `tube_bank`,
  new, was skipped in that run by its own requirement - its connection states
  no boundary, the nine pairs being the study's, and the runner asks a
  connection alone; the runner's entry was changed after the tier ran to ask
  meshfem through the tube part's own connection, and `tube_bank` then passed
  by the runner (51 s). Every balance line of the five meshfem-bridge checks
  set against a clean export of `a85203d`: three moved, **changed by the
  definition, on purpose** - the tube part's 1.1e-15 -> 3.3e-16 (it takes heat
  in at its bore beside its own 400 W, so the heat through it is the scale)
  and 2.3e-15 -> 2.5e-15 (the same flows summed differently, per node for
  CalculiX), and the wall's receiving slab, Lower, +3.2e-03 -> +3.1e-03 (its
  heat comes across the shared face, now counted as flow in); the whole's
  6.75e-15 and every other line the same. The OpenMC-coupled checks that run
  meshfem were not compared beyond their summaries, which are the same. Four
  checks held a count or a list this milestone changes - the 20 engine
  examples, the corpus's 48 files (twice), the 228 goals that bring a PID and
  the twelve files refused from their goals alone - and the self-test's list
  of files gained the bank; each was measured before it was updated.
  **3c's second round (24 September), on Reviewer's review 8** - milestone 3's
  second round held, Y1 closed milestone 2, and 3c's first did not hold on B1
  and B2. Resolved, all ten, each with tests that fail on `54388b6`: the one
  rule for a name reads every engine setting as its engine reads it (B1, B7 -
  above); a body's name written with `#` is refused wherever the bodies are
  read (B2); a stated zero turn on a mother is no turn (B4); every refusal of
  a rule names its body (B5); the ceiling bounds what rules place (B6); the
  words door checks the geometry, not the Geant4 generator's own refusals of a
  repeat, a turn or a part (B8); Y1's counts as measured, each pair held by a
  test (B9); what does not grow is the volume list, and an instance takes its
  description's matter (B10); a body's own account among several by its own
  elements (B3, Gate's decision (a) - above); and both turn operations
  SciPy's, the undo and the composition (Gate, on Reviewer's C18
  observation; 6.7e-16 from the NumPy route at most). One test of stage 6
  changed with B2, and says so: K2's every printable character in a body's
  name - `#` is now the one it may not hold. Measured on the tree before the
  commit: the 28 studies as `54388b6` left them but study 28's last bits (k
  2.0e-14 relative - OpenMC's spread, on a path this commit does not change);
  the 21 domain cases identical; the
  28 study files, the 51 engine-example files and the 8 CAD parts byte for
  byte; `run_all` 64 of 64; the sweep 0 of 822 not same, its self-test 43
  caught; the solver tier 31 of 31, none skipped, every summary as
  `54388b6`'s; every balance line of the six meshfem checks as `54388b6`'s,
  the wall's to the digit. B3 moves only a body whose held face meets a face
  it shares: in the plate case, the plate itself where it is held at its top
  and bottom, which meet each bore at its rims (its own account 2.4e-06 ->
  7.6e-07 of what runs through it, under the check's printed 3.0e-05, a
  tube's). The plate's tubes, whose held ends stand 15 mm clear of the plate,
  did not move at all, nor did the wall - balances, meshes and fields bit for
  bit, at 2 mm under both backends and at 1 mm under the app's: the row of a
  held node no other body's element touches is the same terms either way, and
  nothing of such a body is left out (review 9, D5, measured on both commits'
  exports: this had said the tubes' held faces meet a shared face and that
  they moved below their sixth digit - six printed digits that agreed, and
  nothing beyond them compared). The bars that it moves are held in
  `test_repeat`.
  **Review 9, 3c's last round: M3c holds, and milestone 3 with it** (no third
  round - its six findings, none blocking, are read at Gate's audit of the
  stage). Resolved after it, each with a test that fails on `8365fa8`: a save
  writes back the matter stated once, and an instance's own entry wins key by
  key (D1, D2 - above), and the tube bank states its matter once. A body an
  engine names - in its `where` or in a setting it reads by body - that
  nothing gives matter is refused by name where every compile starts, written
  or placed by a rule (found here, on Gate's placement for D2): an engine is
  handed only the bodies that hold matter, and on `989bfa3`, the stage's
  start, such a body written once was compiled, run and left out of the solve
  where the per-body boundary named it and `where` did not - its neighbour's
  shared face insulated, a line in the solver's log the only word - and was
  refused in words saying it was not a body where `where` named it; none of
  the 49 shipped studies names one. The Combine door leaves a repeated body
  out and says so in C3's words, and a recipe refuses an operand a rule
  repeats (D3 - a plate cut by a cell three times over had lost one hole of
  three). The results page tints each placed body by its own value and ghosts
  only a body that holds no matter, and the Geometry page ghosts the same way:
  the preview takes a colour by a placed body's name, as a repeat's bodies are
  written nowhere (D4 - it had ghosted every tube of the bank; no mean, by
  Gate's word). The sentence above on the plate's tubes, traced (D5). And the
  reopen sweep reports a file the app refuses to open in the app's own words,
  where its stand-in app had crashed on the refusal's dialog (D6 - the
  self-test's "repeat expanded" was being caught by that crash).
  Measured on the tree before the commit: the 28 studies as `8365fa8` left
  them but study 28's last bits (k 1.4e-14 relative - OpenMC's spread, on a
  path this commit does not change); the 21 domain cases identical; the 28
  study files, the 51 engine-example files - the tube bank's in the form the
  maker now writes - and the 8 CAD parts byte for byte; `run_all` 64 of 64;
  `scenarios/run_all.py` 22 scenarios and 153 checks; the sweep 0 of 822 not
  same, its self-test 43 caught - 40 as different and 3 as refused, none by an
  error of its own; the solver tier 31 of 31, none skipped, every summary as
  `8365fa8`'s; the indicators unmoved.

**Done (24 September 2026), `0470da0`.** The three pieces stage 6 parked are
built, each reviewed in two rounds and closed at review, and each measured on
the tree before its commit, with nothing held moving but what is named below.
Stage 6b had no done-when of its own: each piece carried its consumer, its
latest point and Gate's conditions (C6, C7, Q2 and Q3 of the answer to stage
6's plan), and the milestones' bullets above say how each was met.

| | Measured |
|---|---|
| The recommender goes back (M1) | The resolver asks the compiler's own model step of what it adopted, and sets aside, in the one body that refused it, a method of its own choosing refused as unfit; a refusal says its kind where it is raised - `Unfit`, `NeedsInput`, `Unavailable`. All 15 `D3_REFUSED` cases go back to `thermal_stress/constrained_1d` and compile; the 14 refusals that are the user's own answers stay refused, each asserted by its words. Over the 9,692 goals a person could add to a shipped file, none is left refused on an unfit choice of the resolver's own; 890 end on an input nobody gave, which is the user's. The model step costs 9.6 ms over all 47 files |
| What a seeded zero means (M1b) | every door's seeded zero or blank read as the catalogue's words say, in a dozen methods beyond stress (fatigue, crack growth, corrosion, both flow networks, every schedule's stop, a drive's start); Norton creep's activation energy declared once, in J/mol; a controller's setpoint and a trip's limit asked for, never assumed (the goals that bring a PID and ask: 224 then; 246 with the stage's new bodies) |
| A NaN never shipped again (M1, R2) | study 07's electrolyte had published a NaN yield margin in every sample since it shipped; now it publishes none, a goal that would read one is refused naming the input, and `study_snapshot.py compare` names any signal that is not a number |
| Two descriptions of one body (M2) | OpenMC's own volume of the cells a connection names against the body's: study 28's slices 21.1101 ± 0.011 cm3 against 21.1241, they agree (-0.066 %, 1.3 sigma); a mesh's volume against its geometry where the mesh is made; `mesh_deficit` published per engine mesh - study 28's pin +0.0164 (1.642 % less); the one new signal any shipped study gained this stage |
| DAGMC, measured, not adopted (M2) | against an equal-volume CSG cylinder: -137 ± 62 pcm at 1.5 mm and +5 ± 64 at 0.75 mm, 99.4-99.5 % of 1,280 heating bins within 3 sigma, 3.8-4.1x slower - it passes the rule set before measuring; adoption is Casper's word. The faceting itself moves k: +215 ± 61 pcm against the exact cylinder |
| The accessor move (M3a) | every reader of a geometry's volume list goes through `g4placement` - as written or as placed; 62 readers in 13 modules; behaviour-neutral, measured alone with the solver tier (Gate's G4) |
| A part's place (M3b) | a body is solved where it is drawn: its mesh made in its own frame and moved by gmsh (nodes 1e-15 m, temperatures 1e-9 K, the deficit equal at any pos); a body that touches another no stated interface names is refused by name; two files placed to touch are meshed as one - the two-file wall's shared face one face on both, 312.1105 K against the closed form's 312.1212 and the one-file wall's 312.1074 (two different conformal meshes), CalculiX within 5.0e-05 K |
| Repeated geometry (M3c) | a body written once and placed by a rule, solved as its instances; one rule for every name a study states, every engine setting read as its engine reads it (474 names in 49 files, none refused); a body's name written with `#` refused where every reader passes; one mesh moved to each instance (one mesh call for nine; nodes to 1e-15 m); an instance takes its description's stated matter, key by key beneath what its own entry states, never a held value or a motion (every region key of the 49 files in one of the two lists), and a save writes the matter back as stated - the tube bank states it once, on `Tube`. The tube bank: every tube within 1.54 % of its own closed form at 1.2 mm (3.09 / 1.54 / 0.76 % at 2.4 / 1.2 / 0.8 mm), both swap tests refused, CalculiX 5.0e-05 K; three tubes in a plate's bores solved as one under both backends, three distinct shared faces of 628.3185 mm2 each; at most 49 bodies placed by a study's rules (9 / 49 / 64 / 100 tubes: 9.9 / 84.3 / 137.9 / 328.3 s and the app's peak 236 / 925 / 1,183 / 1,802 MB, against study 28's 99.9 s) |
| A compile refusal added at the stage's close: a body an engine names that holds no matter (review 9, D2; older than the stage) | every engine is handed only the bodies that hold matter, so a body any engine names - in its `where` or in a setting it reads by body - that holds none is out of its solve. On `989bfa3` such a body written once, named by a meshing engine's per-body boundary with no `where`, was compiled, run and left out, a line in the solver's log the only word; one its `where` named was refused in words saying it was not a body. Refused by name where every compile starts now, for every engine, written or placed by a rule, and the resolver does not go back on it: none of the 49 shipped studies names one (54 names read out of their engines' settings), and the three planted are refused |
| A balance that cannot divide by zero (M3c, a stage-5c defect), and each body's own (M3c round 2) | meshfem's `energy_balance` scaled by the gross flow: a lone through-body -1.0 -> -2.3e-15; a source with one face out -8.952838470577182e-15 on both codes; three balance lines in the meshfem checks' output changed by the definition, on purpose (`cad_part`'s 1.1e-15 -> 3.3e-16 and 2.3e-15 -> 2.5e-15, `cad_assembly`'s Lower +3.2e-03 -> +3.1e-03), their summaries not. Among bodies solved as one, each body's own account by its own elements, a held node on a shared face counted with that face: three bars' first 0.447 -> 0.0997 at 2 mm (Reviewer's 6.278 W by its own elements and 5.652 W by the gradient, to the digit); the plate held at its top and bottom, whose held faces meet its bores' rims, 2.4e-06 -> 7.6e-07; the wall's slabs and the plate's tubes bit for bit on both backends. It closes far slower than the mesh size at a singular edge (1.07 to 2.4 per halving, and the plate's grew), the wall by 1.99 |
| What did not move | at each hard line, against the code before it: the 27 older studies identical - but study 07's NaN margin, withdrawn once at `ff9a0fd` - and study 28 within OpenMC's spread (k to ~1e-14 relative), plus its `mesh_deficit@Fuel` from M2; against the stage's baseline at the end (07's less that margin), 27 of 28 identical in every final number and 28 with that one new signal; the 21 domain cases identical; the 28 study files exported byte for byte; the engine examples and CAD parts made again byte for byte, but the tube bank's file where review 9 made it state its matter once (its numbers the same) |
| The suites | `tests/run_all.py` 64 of 64 (58 at stage 6's end; `go_back`, `seeded_defaults`, `review_stage6b`, `two_descriptions`, `placement`, `repeat` and others added); `scenarios/run_all.py` 22 scenarios and 153 checks; `tests/run_engines.py` 31 of 31, none skipped (29 at stage 6's end; `two_descriptions`, `tube_bank`); the reopen sweep 0 of 822 not same over 49 files, its self-test 43 breakages caught, each by what it breaks |
| The solver tier's log, start against end | all 29 checks of `989bfa3`'s log print the same verdict and summary in `0470da0`'s hard line (a residual below 1e-12 W read as that); the two new, `two_descriptions` and `tube_bank`, pass |

What changed: `g4placement.py` is new - the one reading of the bodies a
geometry holds, as written or as placed, a repeat's rule and its instances'
names. `g4study` resolves, compiles and goes back, holds every name a study
states to one rule and refuses a body an engine names that holds no matter;
`g4compile.refusal` is the model step the resolver asks; `g4system`'s refusals
say their kind; `g4mech`, `g4domain` and the doors read a seeded zero as the
catalogue says; `g4catalog` gained one quantity, `mesh_deficit`, and no
method. `g4native`'s meshfem bridge solves a body where it is placed, meshes a
description's instances as one mesh moved, fragments what touches, and counts
each body's own account by its own elements (`g4fem.Operator.face_flows`'
`leave_out`); OpenMC's bridge measures its cells' volumes against the body.
`g4volmesh` meshes a placed family and records it once; `g4cad` places a part
and refuses a repeated operand; `g4regions` gives an instance its
description's matter and writes it back as stated; the preview draws every
instance and takes a colour per placed body. No bridge, no method and no
study file changed; study 07 publishes one signal fewer, its NaN. Nine
reviews - `problems_stage6b.md` to `problems_stage6b_review9.md` - each
finding resolved with a test that fails on the code before, their probes in
`tests/repro_stage6b*.py`.

Corrections to the plan, found by doing it:

- **The line between going back and not was first drawn by phase** (M1's
  first review). A refusal's KIND, said where it is raised, is what decides.
- **"Nothing unfit waits behind this input" is checked by giving the input**
  and resolving again as the app does (M1's second review, R1): taking the
  asking domain out said nothing waited, and giving a contact the partner it
  asked for met "this body has no thickness". A contact asks whether a body
  can take a pressure first now; of the 58 contact goals 50 go back, and the
  eight left never meet an unfit method.
- **A scan's claim ("everywhere") said more than it measured** (M1b's first
  review, T1): it read the domain classes, and wrapped blocks resolve their
  settings elsewhere.
- **The results page read goals by a second copy of the study's rule** (M2's
  first review, X1); one rule, one place.
- **A part was drawn at its origin and solved at the file's** (M3's Ruling 1);
  and gmsh meshes a solid OpenCASCADE has moved differently, so a placed body
  is meshed in its own frame and its mesh moved.
- **The name check the plan called "a function" had to be wired** as one list
  of what a study names, asked where every compile starts - it had been called
  nowhere, and C3's refusal of a repeat was not wired either.
- **The plan's "exact closed form" for tubes in a plate** is exact in the
  continuum, and to discretisation on the mesh: a faceted cylinder's
  triangles lean.
- **The tube cases exposed a stage-5c defect**: a balance divided by the net
  flow, zero for a body heat only runs through.
- **The ceiling was a guess (64) until measured (49)**; and it had counted
  written bodies only where a rule placed some (review 8) - it bounds what
  rules place.
- **The one rule for a name read engine settings its own way** (review 8, B1)
  - a face as a body, an overridden setting as in effect. It reads them as
  each engine's own reader does now. The corpus scan could not see it, having
  read with the rule's own reader: a scan reads the input as its consumer
  does.
- **"A name holding # is refused" held only for repeated bodies**; the
  refusal is where every reader passes now.
- **A body's own balance among several mixed the whole's reactions with its
  own elements' gradient** (review 8, B3); Gate's decision (a) counts it by
  its own elements, and the edge where a held face meets a shared face belongs
  to the shared face - the first build counted it twice.
- **An instance takes its description's stated matter** (Gate): what
  describes the matter inherits, what is done to a body never. First read as
  "a statement for the instance wins whole", which left an instance stating
  only its start with no matter and out of the solve (review 9, D2); it wins
  key by key. And a save wrote the matter out per instance (D1).
- **A body with no matter that an engine names was out of its solve without a
  word before this stage** - found measuring D2 on `989bfa3`, on Gate's word,
  and refused at compile for every engine.
- **A cause written for a number that did not move** (review 9, D5): "the
  plate's tubes moved below their sixth digit" was six printed digits agreeing
  with nothing beyond them compared, and the reason given read the wrong
  faces. Measured at full precision they did not move at all.

What stage 6b does not do:

- **A goal a compile refuses after the model step** - an engine block, a
  wire, a reduction - is not gone back from; stage 7 says whether it has to.
  The recommender that brings a controller nobody asked for is stage 7's.
- **DAGMC is measured, not adopted**; adoption is Casper's word, at stage 8.
- **A body placed away from its own origin under a transport engine** is
  refused by an OpenMC connection until the transport geometry is described
  from the app's own (stage 8).
- **Turns are not composed up the mother chain**, and a primitive and a part
  are not meshed as one (stage 8's opening).
- **An interface for "every instance to X" or "each to its neighbour"**, a
  repeated mother and a ring off a principal axis are refused by name (stage
  8); so are a held pair stated once for every instance and a face named on a
  description where some instances share it (stage 8's ring).
- **A repeat is written in the file**, not made in the app; the touch question
  is asked of every pair, not once for all (the SMR's lattice).
- **The preview draws a part as the box measured around it**, and a turned
  body unturned at its place, and says so.

**The indicators did not move, and were not meant to:** 2,502 unknowns solved
(study 28; 41 counted the old way) and 1 of 28 studies with an external
solver, re-derived by `tests/indicators.py` at the end. The stage's new
example, the tube bank, is an example - beside the headline, never in it:
described, one tube's 6,257 nodes; placed, x9.

### Stage 7 — Field-aware results, goals and criteria *(begun 24 September 2026 on Casper's go; done 4 October 2026)*

`Result` records named scalar time series; external fields live on engine
blocks. So computing a field still does not let anyone ask the questions a
field exists to answer.

Store field snapshots with their mesh and time. Then: probes, spatial extrema
*and where they occurred*, integrals, threshold volumes, time-above-limit, and
location-aware comparison between two runs.

*(Corrected at milestone 3, on Gate's ruling.)* This stage stores the snapshots
in the run (`Result.fields`) and on the wire to an engine's worker. Storing
them on disk, with a reader that opens a saved run, is stage 7b's.

*(Added 19 September 2026.)* **Fields at a size that matters.** A mesh field
crosses to a worker and back as JSON, preCICE is started as two processes for
every carry, and the in-process backend is serial. *(Corrected at milestone 3,
where it was measured: preCICE starts one service for each mapping, which stays
open for the run.)* All three are right for a
pin of eight thousand nodes and none has been measured beyond it. Snapshots
through time make the question unavoidable here, so it is answered here:

- Snapshots, requests and responses hold their arrays in a binary container -
  evaluate VTKHDF and XDMF/HDF5, which ParaView reads, before `.npz` - and the
  JSON keeps only the description. *(Milestone 3: requests and responses do,
  in VTKHDF; snapshots on disk are stage 7b's.)*
- Measure the ceiling and write it down: the largest field that crosses a wire,
  is mapped, is solved by `g4fem` and is stored, each in under a minute on this
  machine. That number is the stated trigger for DOLFINx in stage 5's table,
  which until now said only "when a scenario demands scale".

> **Done when** a study can ask "where did the maximum occur", "how much
> material exceeded the limit" and "how long was this surface too hot", and the
> `converge` study type can refine a *spatial* knob that means something; and
> the size at which each of wire, mapping, backend and store stops being
> practical is measured and recorded.

**The pictures of it are in place; the questions are not.** *(18 September
2026, see [VISUALS.md](VISUALS.md).)* `g4viz`, `g4viewui`, `g4vtk` and
`g4report` draw every rank a run records - a mesh field as a surface and a cut,
a profile as steps and as a carpet through time, the volume histogram against a
limit, the coupling residual and every conservation balance - in the app, as a
self-contained HTML report, and as `.vtu`/`.pvd` for ParaView. So a person can
now *see* where a mesh field peaked. A study still cannot *ask*:
`Result.hottest` refuses a mesh field on purpose (`g4system._on_a_line`), and
that refusal is this stage's work, not something the drawing layer should
paper over. *(Corrected by stage 7's plan, measured: this said `fraction_above`
and `time_above` refused one too. They did not - `fraction_above` answered a
mesh field wrongly, a six-number stress 0.25 where von Mises gives 1.0 and an
amount per cell 1.0 where `g4viz` gave 0.5, and `time_above` counted each
interval by its first sample; milestone 2 mends both.)* `g4viz.volume_histogram`
already weights by cell measure and is the natural thing for `fraction_above`
on a mesh to reuse.

*(Handed over by stage 6b, 21 September 2026.)* **How far a goal's method is
gone back from.** Stage 6b's resolver asks the compiler's model step
(`g4compile.refusal`: the `_model_step` every compile begins with - each
domain claimed and asked its own check, no engine built, nothing meshed) of
what it adopted, and goes back on a method of its own choosing that the step
refuses as unfit for a body (`g4system.Unfit`). It does not go back on the
file's own domain when a choice of the resolver's elsewhere made it unfit:
built with a goal on `composition_spread` in one of its cells, 11_heart's
stated electrophysiology, which reads one composition per body, is refused
beside the inventory per cell the resolver adopts (six goals, asserted in
`tests/test_go_back.py`). And a refusal that asks for an input nobody gave
(`g4system.NeedsInput`) stays a refused study, by Gate's word at stage 6b: 890
of the 9,692 goals a person could add to a shipped file end on one (940 until
a contact asked whether a body can take a pressure before asking for its
partner). So does a goal on a number a body cannot have - a yield margin with
no yield strength behind it - which the compile refuses naming the input
(`_check_goals_are_written`). Whether either should reach the user as an open
question instead - the better door - is stage 7's to decide. And a goal finds
its answer in a run's record by the end of a recorded name
(`g4studytypes.series_for`): matched from the block's dot since stage 6b, and
still the first match. There it becomes a lookup keyed by quantity, body and
source (Gate, on stage 6b's M2) - which is also what lets a goal on
`mesh_deficit` say which mesh it means; until then one two engines would
answer is refused, naming both. And the resolver brings a controller nobody
asked for: a goal on a body's `position` or `position_demand` has it adopt a
motion method, which reads a `control_signal`, and a PID to supply one
("Movement needs it") - 224 of the 9,692 goals a person could add. Since
stage 6b's M1b round 1 that PID asks for its setpoint, so nothing runs held
at 0 K; whether a goal on a position should bring a controller at all, or
ask what drives the body, is this stage's to decide - and where: it puts that
PID on every body, so its question names the first body it claims, and 134 of
the 222 ask about a body that is not the goal's (02_fusion's
`position@Heatsink` is asked for a setpoint "in Armour"; M1b's second review,
V1). It asks nothing a compile refuses after that step: an
engine block (`_engine_block`), a wire (`_wire`, `_wire_engine_inputs`,
`_wire_engine_fields`), `_check_one_writer`, `validate`, or a goal's
reduction (`_wire_goal_reductions`). Asking would be a whole compile on every
resolve - a mesh of the pin on study 28, 4.5 s measured - and nothing then
needed it. Goals on fields are refused or wired exactly there: built from
their goals alone, two engine examples are refused today because a goal asks
the largest `stress_vm` of a body nothing publishes it on
(`calculix_study.json`, `tube_study.json`). So this stage's plan says first
whether its goals need the go-back to reach that far, and what that costs,
measured.

*(Begun 24 September 2026 on Casper's go; the plan gated by Gate the same day,
approved with six rulings and twelve corrections - its measurements and Gate's
answer are in `C:/dev/stage7_measurements`.)*

**Milestone 1 - a goal on a field reaches what can answer it, or asks.** The
plan's first question, answered by measurement: yes, a goal on a field touches
how a goal reaches a method, and going back further buys almost nothing. Put as
field questions - `"reduce": "max"` - 8,911 of the 10,551 goals a person could
add to a shipped file were refused where the compile wires a goal's number to
its field; a go-back reaching that step seemed to mend 10 of them - and all ten
were one mend that answers nothing, a flux schedule set aside for a Monte Carlo
transport brought with no model (review 1, below). The rest are the study's own
choice, or nothing the resolver may adopt answers the quantity as a field
there. Asked of what the files already compute, 1,436 of 1,497 such goals
were refused and none could be mended. So the go-back was taken that far
because it is cheap and right, and the work on the question is the refusal
turned into the user's question.

- **The compile is three steps**: the model step, the wiring step
  (`g4compile._wiring_step` - the engine blocks, the imposed and stated sources,
  the one-writer checks, the wires, a goal's number of a field) and `validate`,
  which asks the machine. `g4compile.refusal` asks the first two
  (`g4compile.wiring`); each step is one function the compile calls too, and a
  source scan with a planted reader keeps it so (`tests/test_field_goals.py`).
  Asking costs 1.6 ms a try at the median over the goal corpus, 73 ms at most;
  the whole compile of the 49 shipped files is 12.6 s, and all of it is
  `validate`. The go-back never reaches `validate`: what a machine lacks is
  never gone back from.
- **A goal's number of a field that nothing publishes as one is refused by
  object**: `Unfit`, traced to the domain that answers the quantity as one
  number (`Refusal.field`). The go-back sets that domain aside where the
  resolver chose it, and keeps it aside only where what takes its place answers
  the field (review 1): a study sized at screening has one temperature a body,
  which a goal on the largest temperature sets aside for `heat.stack_1d`'s
  profile. 03's neutron flux in Waste stays the flux schedule's, and is asked.
- **What is left is an open question on the goal**, kind `field`
  (`Study._ask_fields`). It names the methods that would answer the quantity as
  a field there - each found by asking the wiring step of the study with that
  method in place - and the engines whose bridges can answer it as a field,
  with what their connections must name (review 1). It blocks; the
  compile's refusal names it; every resolve makes it again, a save and a reopen
  keep it as the file's, and its going is named. `tube_study.json` built from
  its goal alone asks, naming CalculiX; 02_fusion's lumped temperature, asked
  for its largest value, names `heat.stack_1d`. The app shows it as a page of
  its own, which says what would answer and where to change it.
- **Stage 6b's three hand-overs.** *(a) NeedsInput as the user's question:*
  decided for what this stage creates - the field question. The 1,189
  model-step input refusals of today's corpus (890 of 9,692 at stage 6b's count)
  stay refusals whose words name the input. The two doors, side by side, for
  stage 8's opening to unify if its flagship needs one:

  | | an input nobody gave (`NeedsInput`) | a goal's number of a field nothing answers |
  |---|---|---|
  | raised by | a domain's own check, in the model step | the wiring step, where the goal is wired |
  | reaches the user | as the compile's refusal, naming the input | as an open question on the goal, at resolve |
  | recorded | nothing in the study file | an `open` record of kind `field`, the file's once saved |
  | answered by | stating the input on the domain | a method solved in space, an engine, or another rule on the goal |

  *(b) `series_for` as a keyed lookup:* deferred to stage 7b. 0 of 12,635
  goal/record pairs are ambiguous (stage 6b's review 8, W1), and this stage's
  new readings go through a reduction's identity name (`g4reduce.signal_name`),
  not the suffix match. It becomes necessary where two engines answer one
  quantity in one body - 7b's interface temperature - and is handed there.
  *(c) The controller on a position goal:* decided by Gate's ruling (Casper's
  word overrides it): a goal on where a body is asks "What moves <the body>?",
  the catalogue's movements as the choices, and adopts nothing; a movement
  driven by a controller asks which controller, naming the moved body. No PID
  arrives that nobody chose; no shipped file had one. Over the goals a person
  could add, 255 now ask what moves the body: on 22a420b 246 of them brought a
  PID, and 9 did not - in 01_msr a position on Core, Vessel or Jacket was
  answered by stretching the Rod's stated schedule onto that body, and a
  position_demand was a gap; in couette_study a movement came with no
  controller. Both are defects older than the stage - a stated schedule read for
  another body without a word, and a movement with nothing to drive it - and
  each of the nine asks now too (`tests/test_field_goals.py`, failing on
  22a420b).
- **The sweep asks it of every file**: a `+field` column - a goal on the
  largest value of what each file already answers in a body - comes to `asked`
  in 25 files, `wired` in 24 and `mended` in 1 (03), each shown; three new
  breakages are caught (the question dropped on save, asked twice, the go-back
  switched off). No other outcome of the sweep moved against the stage's start.
- **The hard line's selection** (Gate's G1): the import-graph scan is the floor,
  `tests/hardline_select.py` - measured, the core imports itself in a ring, so a
  core change reaches every entry and only a change to the pages and pictures
  is spared; self-tested every run with planted readers of each import form,
  read through the runners' own lists. `tests/run_all.py --jobs=N` runs the
  groups side by side, adopted after one serial run and one parallel run of the
  same code matched in all 65 groups - 16 identical, 49 identical but for times
  and temporary folders' names - and every group run alone showed no path two of
  them write (11.5 min in parallel against 36 serially, both beside other work).
  The hard line's first compare of the two read "DIFFER 5": the fault was the
  comparer's - gmsh prints each STEP file's random temporary folder, and the
  parallel log's closing summary was read as its last group - and on the same
  logs, fixed, it read 0; the comparer is `tests/compare_run_all.py`, with a
  self-test that finds a planted verdict and counts neither a time nor a
  temporary folder. The serial run stays the reference, re-run beside the
  parallel one at every milestone commit. A coverage map by function (B) is
  measured and not yet in use: a map of the functions each of the 65 groups
  runs, every Python process it starts included (sys.monitoring, 7,998
  functions, the tracing about 6 % beside other work), and a mutation self-test
  of 30 functions of the core modules (three batches of ten, every group run
  each time), in which every group that failed was one the map selected and each
  batch killed something; but batches of ten left only 16, 11 and 5 groups
  unselected to show the other side. So, before it is used, ten functions each
  run by few groups are mutated one at a time with every group run each time
  (milestone 2's start); until then every commit runs run_all whole, in
  parallel. It would cover run_all only.
- *Does not do:* the PID's own setpoint question, once the user picks it, still
  names the first body it claims - a PID answers for every body (V1's second
  half; stage 10's, where motion is the subject). And nothing past `validate`
  is asked at resolve time.
- Measured, on the tree before the commit: 27 of 28 studies identical to 22a420b
  in every number, 28 in its last bits (OpenMC's own scatter); 21 of 21 domain
  cases; the 28 study files and the 51 + 8 made files byte-identical; the sweep
  0 of 872 not the same, nothing moved against the stage's start and 51 new
  `+field` cells; its self-test 46 caught; run_all 65 of 65; scenarios 22 of 22
  (153 checks); the solver tier 31 of 31, each printing what it printed at the
  stage's start; the indicators 2,502 / 41 / 1 of 28, not moved and not meant
  to.

**Milestone 1's review, round 1** (Reviewer, 24-25 September;
`problems_stage7.md`, its probes `tests/repro_stage7.py`): does not hold, on two
blocking findings. Both were about what "wired" and "mended" came to when run.
All six findings are fixed in one commit on `9f14f3b`, and each probe is now a
test that fails on `9f14f3b`: 15 of the 32 in `tests/test_field_goals.py`, and
2 in `tests/test_reopen_sweep.py`.

- **An engine's port that no call fills was taken for a field** (F1, a defect
  older than the stage). An engine declares a profile port for every quantity
  it answers in a body. The compile took any such port as a goal's field, and
  the goal's number read 0.0 wherever no call sent a shape: `decay_study`'s
  largest activity came out 0.0 beside OpenMC's 7.7e13 Bq, and CALPHAD's melt
  fraction 0.0 beside 0.461. Now each bridge says what a call fills, read off
  its connection (`Adapter.profile_outputs`, `sends_profile`, `sends_mesh`), and
  a goal takes an engine's port only where the bridge says so:
  - meshfem sends its temperature, on a mesh and as a profile;
  - OpenMC sends the tallies its connection names for that body, and nothing
    when it burns a schedule;
  - OpenFOAM sends a body's patch;
  - a formula engine sends its written shapes.

  An empty field after an engine has answered is refused by that engine's name
  (`Reduction.producer`, `EngineBlock.answered`).
- **The one mend answered nothing** (F2). All ten of the corpus's mends were
  the same mend: 03's flux schedule was set aside for a Monte Carlo transport
  that arrived with no model, was counted as wired, and could not run. A
  set-aside for a goal's field now stands only when the first try after it
  that reaches the goals answers the field, and brings in no engine whose
  connection lacks a key it must name (`g4study.unconnected`, read off
  `Adapter.unstated`). Otherwise the set-aside is taken back, and the goal
  asks its question. Asked of the go-back as built, over the 11,152 goals of
  the two corpora, it mends 12 goals on `9f14f3b`, all of them that one mend,
  and none now; 51 goals moved, all to asked. A saved file's domains are its
  own, so a mend happens only where the resolver adopts something in that very
  resolve. The one shown here is a study sized at screening: its heat model
  there gives one temperature per body, the go-back sets that aside for a
  profile, and the study is ready to run. The sweep now builds that study.
- **The question names what could answer, with what it needs** (F3, and two
  more found by the fix). It names an engine only where that engine's bridge
  declares it can answer the quantity as a field (`Adapter.FIELD_WHEN`), with
  what the connection must name. A method that stops first at an input it
  asks for is offered as such, and the go-back never adopts it. The words no
  longer say whose choice the producer was: a save made the resolver's pick the
  file's own, so the words changed on reopening.
- **Also:**
  - A rule on one number for the whole model, such as `k_eff`, is refused at
    the goal (F4).
  - The sweep's `+field` column judges by a plan that is ready here, so an
    outcome that depends on the machine reads `unavailable` and names what is
    missing (F5).
  - A refusal that comes before the goals says that the field question waits
    on it (F6).
- **B's narrow test ran** (Gate's placement): 10 functions, each run by 1 to 6
  groups, were mutated one at a time, and every group was run each time. It
  held: in all ten, the groups that failed were exactly the groups the map
  selected. It took 2 h 6 min beside other work. Gate adopted B for run_all
  only, from milestone 2's first commit, under these conditions:
  - it selects only when every changed line is inside a function body;
  - a new function, a changed signature, a module-level change or a change to
    a file that is not Python falls back to the import scan;
  - the map is retaken at each milestone, and after any commit that changes a
    runner's list;
  - each milestone mutates three more functions narrowly.

  Scenarios and the solver tier stay on the scan.
- **Placed by Gate into milestone 2.**
  - *An engine's missing connection keys are the study's.* A connection that
    lacks a key it must name is to be the study's `NeedsInput` at the wiring
    step, split from what the machine lacks; the go-back's guard against an
    unconnected engine then folds into that kind rule. Until then, such an
    engine is reported among what the machine lacks everywhere but the
    go-back.
  - *Samples before the first answer.* A goal's samples from before its
    producer first answers are to be left out of its reading. Measured: a
    per_step engine answers before the first record, so its first sample is
    real. An engine at usage `post` records 0.0 until its call, so the smallest
    temperature a goal read was 0.0 - and so was the engine's own number. The
    largest value and the final value were right.
- Committed on 1 October. The machine failed on 25 September, seconds before
  this commit. Gate compared the tree byte for byte with what the hard line had
  measured, and the light half was run again on the machine before the commit
  (below).
- Measured on the tree before the commit (25 September; the light half again on
  1 October, matching):
  - 27 of 28 studies identical to milestone 1's in every number; 28 differs in
    its last bits (OpenMC's scatter).
  - 21 of 21 domain cases identical.
  - The 28 study files and the 51 + 8 made files byte-identical.
  - The sweep: 0 of 890 not the same (a built row adds 18). Against milestone
    1's, 8 `+field` cells moved and nothing else did. `+field` now reads asked
    32, wired 17, mended 1, unavailable 1 (Cantera, on the base Python), none 1.
  - Its self-test: 47 caught.
  - run_all 65 of 65 in parallel and serially, 0 differing.
  - Scenarios 22 of 22 (153 checks).
  - The solver tier: 31 of 31, each printing what it printed at milestone 1.
  - The indicators unmoved.

**Milestone 2 - the questions a field is for.** A goal can now ask three things
of a field and get an answer that says where it came from:
- where the largest or smallest value is, and how many places hold it;
- how much of a body is over a limit, with the bracket the answer carries;
- how long a value stood beyond its criterion.

Each answer goes through one copy of the arithmetic, which reads the mesh's own
places and measures. Nothing interpolates, locates a point in a mesh, or maps
between meshes (Gate's C6).

- **One copy of each question** (`g4meshfield`).
  - `over(field, limit)` answers the share of a body over a limit as `g4viz`'s
    cell-mean rule: a cell is over when its value is, for a field on cells, or
    when the mean of its corners is, for a field at points. It always comes with
    a bracket: [the cells wholly over, the cells partly over]. The exact share
    lies inside it, the width of the bracket is the share of the cells the limit
    crosses, and the bracket shrinks as the mesh does - O(h). On a field on
    cells, the bracket collapses to the share itself.
  - `extreme` answers where a largest or smallest value is: a node of the mesh
    for a field at points, a cell's centroid for a field on cells, never a
    point between them. On a plateau it gives the first place in mesh order and
    the count of ties, with ties meaning exact equality. The place is in metres,
    where the body is placed.
  - `numbers_only` refuses a field holding a NaN, by count and first place,
    before any question reads it (C2).
  - `g4viz`, `g4reduce` and `Result` call this one copy; `g4viz`'s own was
    moved here (G4).
- **The grammar** (`g4reduce`):
  - `max` and `min` publish, beside the number, where it is (`at_x`, `at_y`,
    `at_z`) and how many places tie.
  - `max(face)` and `min(face)` ask the question of a named face's own nodes or
    facets.
  - `fraction_above(v unit)` and `volume_above(v unit)` publish the bracket
    beside the number. Their limit is written in the quantity's catalogue unit,
    or taken from the goal's criterion when none is written (`of_goal`).
  - Refused by name:
    - a limit with no unit, or in another unit;
    - a criterion on another quantity;
    - an amount (`kind total`);
    - several numbers at each place;
    - a volume question of a face mesh;
    - a face or share rule on a profile, which has no face and no cells to take
      a share of. It is refused by object at the wiring step, and asked as the
      goal's field question.
- **How long** (`g4system.time_above`, `crossing_time`): the time a goal's
  reading stands strictly beyond its criterion. Crossings are linear between
  samples, through the same interpolation `g4studytypes.crossing` uses (called,
  not copied). A peak between two samples is not seen, and that is said. The
  interval after the last sample is not counted.
- **The answer says it**: the results page and the report give the place, the
  bracket, and the time beyond the criterion (`goal_account`). A goal's unit is
  its quantity's, except for a share (a fraction) and a volume (m3).
- **Defects older than the stage**, each pinned by a test that fails on
  `22a420b` (Gate's C1):
  - `Result.fraction_above` answered wrongly: a six-number stress gave 0.25
    where von Mises gives 1.0; an amount per cell gave 1.0 where `g4viz` gave
    0.5; and the two copies disagreed on a scalar, 1/6 against 0, where the
    exact answer is 1/12.
  - `time_above` judged a stress by its largest component, and counted each
    interval by its first sample.
  - `converge` recorded a level's size as the number of recorded signals.

  The roadmap's sentence that all three "refuse a mesh field on purpose" was
  corrected where it stands.
- **converge refines a spatial knob** (C11): an engine that meshes the app's
  geometry counts as a body in cells, and a level's size is what its run
  divided, read off the run's own structured record:
  - an engine's knob, by the meshes that engine recorded its fields on - the
    `MeshField` as it came back from the worker, and only that engine's;
  - a domain's knob, by the model's state unknowns.

  The ladder's h is the mesh MADE, not the size asked: h = (the meshes'
  volume / their cells)^(1/3) - area and 1/2 for a face mesh - the h of the
  grid convergence procedure (Roache; ASME V&V 20). The observed order, the
  extrapolation, the band and the cost exponent all read it, and the words
  give the h made beside the sizes asked. Nodes are reported, not used for h.
  A domain's nodes or cells make exactly the count asked - measured on 27, 5,
  10, 20 and 40 states at 5, 10, 20 and 40 nodes - so its h is the setting
  itself, said in one line. A space knob whose run recorded neither has no
  size: the study says so by name, the order is on the sizes asked, and the
  space is not called refined.

  The pellet asked at 1.8, 0.9 and 0.45 mm made meshes with h = 0.900, 0.522
  and 0.268 mm (272, 1116 and 6833 nodes) - 1.73 and 1.94 times finer, not 2
  and 2: the coarse meshes are dominated by the body. They give 1459.58,
  1433.96 and 1428.57 K against the axis's closed form, 1426.31 K. On the h
  made the observed order is 2.98, above the formal 2 by more than the module
  allows, so the ladder is not asymptotic: no correction is made, the band is
  on the formal order with the wider safety, and the study states its own
  setting's value, 1433.96 +/- 11.22 K, which holds the closed form. Against
  the closed form, the pairwise orders on the h made fall from 2.69 to 1.83.

  *Corrected by review 3* (Reviewer's H1, upheld): this record first said
  "h is the size asked" and an observed order of 2.25 against a formal 2. That
  was the order of a halving the mesher did not make; the sizes were measured
  and stored, and read by nothing that decided.

  The hottest node is 0.008 mm off the axis.

  Found by running the check, which had never run:
  - the first size reader parsed a sentence of the provenance, and its unit
    test built the structure it read. A reader is tested on what a real run
    produces;
  - at 1.8 mm, one of the profile's eight radial cells held no element. The
    example asks for four.
- **A per_step engine's last sample**: each call answers at the start of its
  step, and nothing is called at the clock's end. So the last sample holds the
  answer of the last step's start, as it did on `22a420b` (measured on the
  slab: 1674.96 K at both 140 and 150 s).
  - The run now says from when (`EngineBlock.held_since`, `Result.held`, also
    for a reduction read from it).
  - A time above a limit counts up to the last answer and no further
    (`answered_span`), and the words beside the answer say how much after it
    is not counted.
  - The slab at three ramp rates: every answered sample is within 0.385 % of
    the rise of its closed form. The time above is within 0.37 s of the closed
    form on the answered span. A ramp whose crossing falls inside the held
    step reads 0 s up to the last answer, and says that the 10 s after it are
    not counted.
- **Gate's placements on milestone 1's review**, built here:
  - A goal's samples from before its producer first answers are left out of
    its reading (`Result.waiting`, `g4studytypes.answered`). A post engine's
    smallest value had read 0.0; it now reads 577.
  - A connection that lacks a key it must name is the study's input at the
    wiring step, not what the machine lacks. It was measured first: no shipped
    engine use lacks one. Built from their goals alone, godiva and pincell are
    now refused for it.
  - B selects run_all's groups by function, on Gate's terms. The map was
    retaken on milestone 2's code, and three more functions were mutated one
    at a time: it held, with no false skip. One of the three, `Clock.outputs`,
    repeats milestone 1's ten.
- **Milestone 1's second review** (G1, G2):
  - A method whose trial stops at an input it asks for itself is named in the
    question with the refusal's words, not offered as an answer. The trial
    holds the catalogue's own defaults, so such an input is one whose default
    the method refuses - 27's `conductor_length`, 0 m - and no other value is
    invented.
  - A method this machine could not try is said in the question, and a
    set-aside taken back for it keeps the go-back's note.
- Measured on the tree before the commit:
  - 27 of 28 studies are identical to `8a02a40`'s in every number. Study 28
    differs in its last bits (relative 1e-16 to 2e-14), plus four new signals:
    where its largest temperature is, on the axis at z = -10.7 mm, with 1 tie.
    Sample and step counts are unchanged, and no value is non-finite.
  - The shipped studies with a post engine are `decay_study` and
    `pincell_burn_study`. No study under `studies/` has one.
  - 21 of 21 domain cases are identical.
  - The 28 study files and the 54 + 8 made files are byte-identical.
  - The sweep: 0 of 924 checks are not the same. Two new rows are the slab and
    the converge examples. One cell's words moved: 01's `method` edit, refused
    before and after, now first for the transport's missing keys.
  - The sweep's self-test catches 47.
  - run_all: 66 of 66, in parallel and serially, with 0 differing once the
    comparer stopped half-reading a random temporary name as a time.
  - Scenarios: 22 of 22 (153 checks), and the solver tier, 32 of 32 - first
    on the code before Gate's 2 October asks (`0a09fb4`), then on `e2936ed`
    itself after the commit (Gate's condition): no scenario row moved, and
    each of the 32 printed what it printed before. The 31 that were there
    print as they did at `8a02a40`, and `field_questions` is new.
  - The indicators are unmoved.
  - Re-measured after Gate's asks on the final code: run_all 66 of 66; the sweep
    0 of 924, nothing moved; 21 of 21 domain cases; 90 made files
    byte-identical; 27 of 28 studies identical, 28 in its last bits; the
    solver check 22 of 22 on the tree.
- *Does not do* (the stage's list):
  - no transient 3-D solver of ours - the slab's series is quasi-steady;
  - no clipping inside a cell, so a share is a bracket;
  - no comparison of two runs on different meshes - stage 9, preCICE's
    mapping;
  - no new method, study file or bridge;
  - no keyed lookup for `series_for` (7b);
  - no input-as-question beyond field goals;
  - no go-back past `validate`;
  - no call of a per_step engine at the clock's end: it would move every
    per_step study's last sample. The held step is said instead.

**Milestone 2's review, round 1** (Reviewer, 3 October;
`problems_stage7_review3.md`): does not hold, on one blocking finding, and two
lesser. Gate ruled each, and one older defect found by doing the first.
- **H1 (blocking) - converge's order was computed on the mesh size asked, not
  the mesh made.** Upheld, and part of it was Gate's own acceptance of "h is
  the size asked" on 2 October. Fixed as Gate ruled: the ladder's h is the
  mesh made, from that engine's meshes only (the paragraph above, corrected).
  A test with a stand-in ladder whose sizes do not halve fails on `e2936ed`.
- **Found by doing H1, older than the stage - a band that missed its closed
  form.** Where a ladder is not asymptotic, no correction is made and the
  study states its own setting's value, but the band it stated was the
  finest level's - a band on another number. On the pellet, 1433.96 +/- 5.83
  K missed 1426.31 K. Gate's option (i): such a ladder's band on the study's
  value adds its distance to the finest level, and the words say both parts
  ("+/- 11.22 K: 5.389 from this setting to the finest level tried, and the
  finest's 5.826 on an assumed order"). It holds whenever the finest's own
  band does, and computes nothing from an order that is not trusted.
  Asymptotic and flat ladders, and a study run at its finest level, carry
  nothing. The C1 test, 27's plate refined 2, 4, 40 with the study at 4 and
  only what `22a420b` had, fails on `22a420b` and on `e2936ed`: 724.864 +/-
  0.0123 K stated, the finest 725.271 K.
- **H2 - a bare share against a minimum criterion took the wrong side.** A
  share over a minimum is the share that meets it. A bare `fraction_above` or
  `volume_above` now takes a limit from a maximum only, and against a minimum
  it is refused by name, with the criterion's words; a written limit stands.
- **H3 - study 28's place read as more than it is.** Its largest temperature
  is at one node, and the field stays within 1 K of it 13 mm along the axis:
  a plateau whose top the Monte Carlo noise picks. Gate's choice: beside the
  place and its exact ties, the account says how far the field stays near its
  extreme - the places within 1 % of the field's own spread (`NEAR_SHARE`),
  their count and their box - in words only, from the recorded field the
  reduction read (`Result.read_from`, off the model's wire; not a signal).
  Study 28 now reads: "1288.24 K at (-1.347e-05, 5.562e-06, -0.01067) m ...;
  within 3.88 K of it (1% of the field's spread) at 7 places, from (..., ...,
  -0.01229) to (..., ..., 0.01063) m". After a reopen there is no run, and
  nothing is said.
- Every converge study shipped, measured before and after: 27 and the
  pellet example. 27's estimate is unchanged to the last digit (its nodes
  ladder asymptotic, its step ladder flat); its words gain the line that its h
  is the setting. The pellet example moves on purpose, from 1427.14 +/- 1.79
  to 1433.96 +/- 11.22 K, and the solver check asserts that the closed form
  lies inside the band the study states.
- Measured on the tree before the commit (3 October):
  - 27 of 28 studies are identical to `e2936ed`'s in every number. Study 28
    differs in its last bits (relative 1e-16 to 2e-14), with no new signal.
  - 21 of 21 domain cases; the 28 study files and the 54 + 8 made files are
    byte-identical.
  - The sweep: 0 of 924 checks are not the same, and no cell moved against
    `e2936ed`'s - the minimum's refusal moves no shipped goal. Its self-test
    catches 47.
  - run_all: 66 of 66; one group differs from `e2936ed`'s only by
    `field_questions`' seven new tests.
  - Scenarios: 22 of 22 (153 checks), no row moved. The solver tier: 32 of 32,
    each printing what it printed at `e2936ed`.
  - The solver check: 24 of 24, the closed form inside the band stated.
  - The indicators are unmoved.

**Milestone 3 - fields at a size that matters.** A mesh now crosses to an
engine's worker and back in a file of its own, and the size at which each of
wire, mapping, backend and store stops being practical is measured and
written down.

- **The container, measured before it was chosen** (Gate's C7). One series - a
  tetrahedral mesh and five snapshots of a point field - was written and read
  back in four candidates, one size per process, at 1e4 to 1e6 points:

  | at 1e6 points (5.8e6 tets), 5 steps | write | read | on disk | peak memory |
  |---|---|---|---|---|
  | today's JSON (the app's own `MeshField.to_dict`, the mesh in each step) | 79.8 s | 33.6 s | 1,360 MB | 12.5 GB |
  | VTKHDF, written with h5py, read by VTK's own `vtkHDFReader` | 0.16 s | 0.11 s | 289 MB | 0.69 GB |
  | XDMF + HDF5, read by VTK's `vtkXdmfReader` | 0.12 s | 0.23 s | 239 MB, two files | 0.97 GB |
  | `.npz`, read by NumPy (no independent reader) | 0.20 s | 0.18 s | 239 MB | 0.53 GB |

  All four read back bit for bit at every size. **VTKHDF was chosen**: one
  file, so one digest beside the record; read by VTK's own reader, and
  ParaView opens it; a mesh stored once however many fields name it.
  *Corrected by measurement*: the "about 500 times faster, a fifth of the
  size" it was accepted on is true of a five-step series of arrays, not of
  the app's wire. There, with one snapshot, on the app's own path, it is
  1.24 times faster (Reviewer's take: 1.26) and about the same size (the
  ceiling below; *corrected
  by review 5*, which found the first figure, 2.4, timed off that path). The
  choice stands on its other reasons. The install, measured in a venv of its
  own: h5py 3.16.0, 9 MB in 5 s; `vtk` 9.7.1, 368 MB in 135 s.
- **The wire** (`g4wire`). A request or a response that holds a mesh or a
  field on one has those arrays in one VTKHDF file beside its JSON - a
  `PartitionedDataSetCollection`, one block per mesh - and the JSON keeps the
  description (names, units, frame, kind, location, face areas) and the
  file's name and sha256. One format: no size below which the arrays stay in
  the JSON. The native worker's parent and worker and the command adapter all
  go through it; every reader after it sees the payload it always saw.
  - Refused by name, never read around: the file missing, its digest missing
    or not the file's, arrays named and no file, a format this side's HDF5
    cannot open, and a side without h5py. A connection whose wire can hold a
    mesh asks for h5py where its worker runs, before anything runs
    (`carries_mesh`: meshfem, CalculiX, OpenFOAM with a patch, OpenMC with a
    mesh tally or cells to hold a temperature).
  - Gate's two planted breakages are tested on the wire both ways: the worker
    refuses a request file edited by one byte, and the parent refuses a
    response file swapped for another exchange's.
  - Written with h5py's defaults - `h5py.File(path, "w")`, no `libver`, read
    off h5py as ('earliest', 'v200'), superblock version 0 - with groups that
    keep their links' creation order, which VTK's reader walks. Without that,
    the reader erred and then hung.
  - Two HDF5s share this wire: h5py 3.16.0 on HDF5 2.0.0 (the app's Python
    and the engines') and h5py 3.10.0 on HDF5 1.10.10 (WSL's system Python,
    for the OpenFOAM worker). On a real meshfem request and response, each
    reads what the other wrote, bit for bit. A file written with
    `libver='latest'`, or pinned to HDF5 2.0's format, writes superblock 3,
    which 1.10.10 also reads exactly. A file whose superblock version was
    forged to 9, its digest updated to match, is refused by name on both
    sides.
  - `tests/check_wire_container.py` reads the files with VTK's own reader
    and with WSL's HDF5, every array compared. It runs as a tier row - the
    tier's rule is that every check runs - and each of its parts skips by
    name where its reader is not on the machine. Where neither ran, the row
    is SKIP by name, never PASS, and where it passes its line names the
    readers that read (review 5, K3). VTK's reader is a venv of its own,
    `.venv-vtk` beside `.venv-engines`, git-ignored and never the engines'
    Python, made by the one command ENGINE_INTEGRATIONS gives;
    `G4_VTK_PYTHON` names another, and a clean export finds it by a
    junction or by that variable.
  - Made for it, beside the app: h5py into `requirements.txt` and the app's
    Python. `python3-h5py` was installed in WSL's Ubuntu-24.04 by Gate, on
    Casper's word: 10 packages, 40.3 MB on disk, numpy 1.26.4 with it.
    Removed with `apt-get remove python3-h5py && apt-get autoremove`. What
    a worker on a mesh wire needs, and that line, are in ENGINE_INTEGRATIONS
    ("Where the worker runs"), and every refusal for a missing h5py names
    both routes (review 5, K4). Docker's two bridges
    (`openmc_docker`, `openfoam_docker`) were not checked - the daemon was
    down - and are in no tier row and no shipped study; a container without
    h5py is refused by name there, as any module is.
- **The ceiling** (Gate's C8), on a quiet machine, each part in its own
  process with its peak memory beside it, on gmsh's boxes, at 1e4, 3e4, 1e5,
  3e5 and 1e6 points until a part passed 60 s. The mapping and the backend
  were timed on 3 October; the wire and the store again on 4 October, on the
  app's own path (review 5, K1, below):

  | points | wire, JSON | wire, with the file | mapping, first carry (of it, the service's open) / a later one | backend: assembly / spsolve | store, today's classes (5 snapshots) | store, the format's floor (5 snapshots) |
  |---|---|---|---|---|---|---|
  | 9,619 | 0.62 s, 0.11 GB | 0.47 s, 0.11 GB | 8.8 s (3.9) / 0.03 s | 0.40 / 0.24 s, 0.28 GB | 0.70 s | 0.02 s |
  | 27,435 | 1.5 s, 0.21 GB | 1.3 s, 0.19 GB | 7.4 s (4.7) / 0.09 s | 1.31 / 3.87 s, 0.95 GB | 1.8 s | 0.03 s |
  | 98,328 | 5.4 s, 0.61 GB | 4.3 s, 0.52 GB | 15.1 s (7.1) / 0.37 s | 5.5 / **95.5 s**, 5.8 GB | 5.7 s | 0.04 s |
  | 306,959 | 17.7 s, 1.80 GB | 14.3 s, 1.50 GB | 38.0 s (18.8) / 1.37 s | not run | 17.5 s | 0.09 s |
  | 1,007,276 | **64.6 s**, 5.8 GB | 52.1 s, 4.8 GB | **132 s** (74.1) / 7.6 s | not run | **64.5 s**, 5.5 GB | 0.27 s |

  What each clock held, column by column:
  - *wire, JSON* - the wire as the app ran it before this milestone
    (`g4native` at `abb8cd5`), both ways: the parent's `Request.to_dict`,
    `json.dumps` and the text written; the worker's text read, `json.loads`
    and the `Mesh` and `MeshField` its bridge builds; the worker's
    `MeshField.to_dict`, `json.dumps` and the text; the parent's
    `Response.from_dict` of `json.loads`, and `evaluate`'s `validate`.
  - *wire, with the file* - the same, with `g4wire.dehydrate` after each
    `to_dict` and `g4wire.hydrate` before each `from_dict`, as
    `NativeAdapter.evaluate` and `g4native.main` run them now.
  - *mapping* - `g4mapping.map_field` through preCICE (WSL), the first carry
    (the service opened, every point and cell sent) and a later one on the
    same meshes (the values only).
  - *backend* - `g4fem`'s `Solid` and operator (the assembly), then the
    steady solve with SciPy's `spsolve` timed apart.
  - *store, today's classes* - five snapshots of a point field through this
    stage's writer, as a store built from it would run: each
    `MeshField.to_dict`, `g4wire.dehydrate` and `json.dumps` to its own file,
    the mesh in each of the five (a store that keeps the mesh once is 7b's,
    and the floor shows what that costs); then each read back through
    `g4wire.hydrate` and `MeshField.from_dict`. The values come back bit for
    bit.
  - *store, the format's floor* - the same five snapshots as NumPy arrays,
    made before the clock, written straight into one h5py file with the mesh
    once and read back; no code of the app's inside the clock. It is what the
    format costs, not the app's store, which does not exist yet (7b).

  What a solve makes - the request, the worker's answer - is made before the
  clocks. Both wire columns and the store's are the scratch tree's code at
  `602d738`, which is this commit's `g4native`, `g4wire`, `g4meshfield` and
  `g4engine`, taken on a quiet machine on 4 October, 05:44-05:50, with the
  machine's processes listed at the take's start and end beside its output
  (Ollama's CPU time the same at both, no other Python but an idle web
  server); the harness is `m3/ceiling_app_path.py` in the stage's
  measurement folder, kept beside the first one, `m3/ceiling.py`, as what it
  timed. A first take of the same harness, 02:06-02:13, ran beside another
  session's work that had not been told of it, and is kept there, named,
  and not used (`m3/r5/ceiling_app_path.out`).

  - **The app's own backend is the first wall**: `g4fem`'s steady solve
    passes a minute between 3e4 and 1e5 points, and it is SciPy's direct
    `spsolve`, not the assembly. That is the DOLFINx trigger, now written in
    stage 5's table.
  - The mapping's first carry is the next wall, at 1e6 - most of it the
    service's start and the meshes sent once. A later carry on the same
    meshes takes 7.6 s. The roadmap's "two processes for every carry" is
    corrected where it stands: one preCICE service per mapping, kept open for
    the run.
  - With the file, the wire's ceiling was not reached, though nearly: 52.1 s
    and 4.8 GB at 1e6, against 64.6 s with the JSON, which passes a minute
    there. It was measured up to 1e6, and nothing is extrapolated beyond
    that. It is 1.24 times faster, not the floor's hundreds: what is left is
    the app's own `Mesh` and `MeshField`, lists of tuples, built from Python
    lists and into them on both sides, and the mesh's validation on the
    parent's read. At 1e6, of the parent's 26.0 s read, `json.loads` and
    `hydrate` are 2.4 s and `Response.from_dict` 23.6 s; taken apart on a
    fresh copy, building the field is 3.7 s of it and the mesh's validation
    (`MeshField.problems`) 16.6 s. `evaluate`'s second `validate` takes 0.04
    s, because a `Mesh` keeps its problems once worked out: the mesh is
    validated once on the parent's read, measured. For one snapshot the file
    is about the JSON's size (272 MB against 282 at 1e6): integer cells and
    VTK's offsets take the room that short numbers took as text. Those
    classes and that validation are the wire's next wall, handed to stage 7b,
    which reads a saved run's fields and OpenFOAM's cell fields through
    them.
  - Through today's classes the store passes a minute at 1e6: five
    snapshots take 64.5 s, about 13 s each, and 17.5 s at 3e5. The format's
    floor - the same arrays straight into h5py - is 0.27 s at 1e6, so the
    classes, not the format, are the store's wall too.
  - *Corrected by review 5* (Reviewer's K1, upheld; Gate had accepted the
    first figures without reading what each clock held). This table first
    said "wire, with the file" 28.6 s at 1e6 and 2.4 times the JSON's 67.5,
    and "the store never comes near a minute" on 0.28 s. The first harness's
    parent read the response with `MeshField.from_dict` alone, where the app
    reads it with `Response.from_dict`, which validates the mesh; its JSON
    was written by `json.dump` to the handle, where the app writes
    `json.dumps` and then the text; and its store was the format's floor
    alone. Reviewer's own harness, on a quiet machine on 4 October, at 1e6:
    the JSON 62.4 s, the file 49.7 s (1.26 times), today's classes' store
    73.6 s. Ours, above, on the same boxes and a quiet machine, still
    differs from Reviewer's by more than the half-second a part that both
    harnesses' common parts agreed to in Reviewer's runs. With the file the
    worker reads 1.5 s and writes 0.7 s slower, and the parent's write and
    read are within 0.3 s. On the JSON every part is 0.9 to 1.7 s apart,
    three slower and the parent's read faster. The store writes 3.1 s slower
    and reads 12.2 s faster. In all: the JSON 64.6 against 62.4 s, the file
    52.1 against 49.7 s, the store 64.5 against 73.6 s; the file's ratio 1.24
    against 1.26. Neither is picked: both are recorded, and the conclusions
    hold on either - the file's wire under a minute at 1e6, the JSON's wire
    and the store through today's classes over it.
  - Making the gmsh box itself took 0.6, 1.8, 8.3, 33 and 136 s. That is said
    beside the parts, not counted in them.
- **What was deferred, by Gate's ruling.** A saved run's fields - a run
  written to disk with its fields, and read back by the results page, the
  report and the field questions - goes to stage 7b, with the format and the
  writer and reader from here in hand. This stage stores snapshots in the run
  (`Result.fields`) and on the wire. A record nobody reads is not a record,
  so the sweep gains no record kind here. The stage's opening sentence is
  corrected where it stands.
- **N2, found from outside the review rounds** by the LLM session at
  `abb8cd5`, with no autofill involved, and mended here as Gate placed it. An
  answer stated on a field question - which a saved file or a script can
  hold, though the interview's page offers none - was matched by (quantity,
  body) without its kind. The walk took a field question's "none" as the
  choice "nothing produces the temperature in Slab": a new choice question
  appeared holding it, and every method that computed the temperature went.
  It is the stage's own defect: milestone 1 made the field question and left
  it answerable by its key. Every place that matches an answer by that key
  was measured first. The kinds a stated value answers are now named in one
  place on `Open` - a state question and a choice - and a field question is
  not one of them: it is answered by a method that publishes the field. So
  its answer is matched and carried nowhere - not by the walk, not by the
  compiler's constants, not by the questions a resolve keeps. It stays on the
  question it was stated on, and where it goes is said: kept when the field
  question is asked again (carried by its quantity and body, and said when
  another goal now asks it), and gone with the question when nothing asks it.
  A test fails on any kind in the source that is not classed.
  - Measured over the 51 study files, as saved and once resolved: no key
    holds two questions of the kinds a value answers, and no field question
    carries an answer. Planted cases show both counts.
  - Tests that fail on `abb8cd5`: the finder's case, its file read back as it
    resolves twice, and a number on a field question wiring no constant.
  - The limit, in the stage's words: an answer written on a field question
    is kept while the question is asked; where the question is no longer
    asked, the answer goes with it, named, at that resolve. So a file holding
    one on a question nothing asks does not reopen as saved - and no file the
    app writes or ships is one, which a standing test checks.
  - Which instrument holds which case: a field question asked again is the
    sweep's new row, a study refused by design and judged by its own words in
    every column (`REFUSED_BY_DESIGN`, counted on its summary line), with the
    unit tests; a question no longer asked - its goal gone, or a method that
    now publishes the field - and the same key asked for another goal are the
    unit tests'. A sweep row for the second was measured and dropped: its
    answer goes on resolve by the rule itself, so read = resolved is false
    for it by construction.
  - Two planted breakages - the answer moved to a choice, and the answer
    dropped - are each caught by name in the sweep's self-test, in what a
    file states and in a second resolve; the moved one in the reopened file
    too.
  - Found by doing it: the first built row could show neither breakage - the
    shipped slab's engine answers the field, so no question was raised - and
    the self-test said so, NOT SHOWN, refusing a row that proved nothing. And
    a breakage that patched an old signature errored instead of breaking; the
    self-test now reports a breakage that errors as ERRORED, a failure, never
    as caught and never as having nothing to break.
- B selects run_all's groups by function. The map was retaken on
  milestone 3's code, and three functions none of the earlier milestones
  tried were mutated one at a time -
  `Delay.advance`, `EngineBlock.field_for` and `Ladder.absolute_band`, each
  run by six groups or fewer. It held: every group that failed was one the map
  selects, 0 false skips. A first try had shown three false skips, all in
  one group. That group failed on its own, because its rule is that every
  check file runs in the tier and the new wire check was not yet listed - so
  the check became a tier row (the tier is 33).
- Milestone 2's second review held with nothing new; its two files are
  committed here, with the resolution line that nothing was to resolve. And
  one count in milestone 2's review-1 record, said precisely: "8 of them fail
  or error on `e2936ed`" is 7 and the real-level test's skip where the
  engines are not there, as Reviewer counted.
- Measured on the tree before the commit (3 October, 18:12 - 21:46):
  - every test group OK, among them the wire's 16 and the field goals' 47;
  - 27 of 28 studies identical to `abb8cd5`'s in every number. Study 28
    differs in its last bits (relative 1e-16 to 7e-15), with the same 15
    signals, though both its engines now carry their meshes through the file;
  - 21 of 21 domain cases; the 28 study files and the 54 + 8 made files are
    byte-identical;
  - the sweep: 0 of 942 checks are not the same, one row refused by design
    and judged by its own words, and no cell moved against `abb8cd5`'s - the
    only change is the new row. Its self-test catches 52, 47 as before and
    the five of N2's two breakages;
  - run_all: 67 groups. The sweep's own files changed after its first pass,
    so the five groups that read them ran again, all OK; the rest read as at
    `abb8cd5`, but for the field goals' new tests and the wire, which is new;
  - scenarios: 22 of 22 (153 checks), no row moved;
  - the solver tier: 33. The 32 that were there print as they did at
    `abb8cd5`, the two OpenFOAM rows among them, now crossing the wire on
    HDF5 1.10, and the wire check is new. One of the 32, `openmc_fields`,
    failed once, because the check read the request JSON for the arrays it
    had sent; it was mended to read them back through `g4wire`, as the worker
    does, and run again, printing as at `abb8cd5`;
  - the run's 606 request and response files hold no mesh's points; the
    workers wrote 264 arrays' files beside them;
  - the solver check: 24 of 24; the wire check: 6 of 6, nothing skipped;
  - the indicators are unmoved.
- After the commit (Gate's condition): run_all serially and with
  `--jobs=8` on `afcc3dc`, 67 of 67 each, 0 differing.
- *Does not do*: no saved run (7b); no change to the mesh classes' lists of
  tuples, or to the mesh's validation on every read, which the wire's
  remaining time is (7b); no DOLFINx - its trigger is written, not pulled; no
  faster first carry. `CommandAdapter` goes through the wire too, but no
  `command` connection declares a mesh input, so its request never holds a
  mesh, and its `g4wire_*` folder is not removed: worth a line when a command
  engine first takes a mesh (review 5's observation).

**Milestone 3's review, round 1** (Reviewer, 3-4 October;
`problems_stage7_review5.md`, its probes `tests/repro_stage7_review5.py`):
does not hold, on one blocking finding, which is in the record, not the code.
Gate ruled each finding, and all four are mended in one commit on `afcc3dc`.
K2 to K4 have tests that fail on `afcc3dc`; K1 was measured again.

- **K1 (blocking) - two of the ceiling's numbers were timed off the app's
  path.** Upheld, and part of it was Gate's acceptance of them. The first
  harness timed the store as NumPy arrays straight into h5py, read the
  wire's response with `MeshField.from_dict` alone where the app reads it
  with `Response.from_dict`, which validates the mesh, and wrote its JSON in
  a way the app does not. Re-taken on a quiet machine on the app's own path,
  each clock holding the lines the app runs and naming them: the ceiling's
  table above, corrected where it stands, with what each column's clock held
  and Reviewer's own numbers beside. The wire with the file is 1.24 times the
  JSON (Reviewer's take: 1.26), not 2.4; the store through today's classes
  passes a minute at 1e6;
  the wire's and the store's next wall is the mesh classes and the mesh's
  validation on the parent's read, measured, handed to 7b - where whether a
  mesh is validated on every read is its plan's question. Stage 7 removes and
  weakens no validation.
- **K2 - two readers still matched an answer by its key without its kind.**
  Vary's `open.<quantity>.<where>` (`g4studytypes.apply_assignment`,
  `read_assignment`) wrote a number onto a field question and read it back
  as the study's own level; the sweep's `owner_of` credited a number on a
  field question as stated. Both now take only a question of a kind a value
  answers (N2's `Open.ANSWERED_BY_A_VALUE`). A key held only by a field
  question is refused by name, and a choice beside a field question on one
  key takes the value whichever is listed first. `g4autofill`'s own match
  by key is track L's, and goes to it at the stage's boundary (Gate's C-g).
- **K3 - the wire's tier row passed with no reader that is not ours.** Where
  neither ran it is SKIP by name, and its line names the readers that read.
  Its VTK reader moved out of the stage's measurement folder, which the
  record had given the command to delete, into `.venv-vtk` beside
  `.venv-engines` (above).
- **K4 - a worker on a mesh wire needs more than the documented Python.**
  ENGINE_INTEGRATIONS says what it needs and gives Ubuntu's line, and the
  refusal names both routes.
- **Placed by Gate after the commit, built here.** A mesh or a field
  described on the wire and built without `g4wire.hydrate` is refused in
  words, not with a traceback (P1; `check_openmc_fields` once did exactly
  that); `g4wire`'s docstring gives the wire's measured numbers, now K1's
  (P2); the raw readers of request and response files were each read, and
  none needed mending - `test_native_engines`' four carry no mesh, and stage
  6b's review-5 probe reads only provenance and options (P3); the h5py
  refusal's test skips by name where the worker's Python is absent, and runs
  where it is (0 skipped on this machine).
- Measured on the tree before the commit (4 October, 02:20-05:43):
  - every test group OK, among them the wire's 21 and the field goals' 52;
  - 27 of 28 studies identical to `afcc3dc`'s in every number; study 28
    differs in its last bits, with the same signals;
  - 21 of 21 domain cases; the 28 study files and the 54 + 8 made files are
    byte-identical;
  - the sweep: 0 of 942 checks are not the same, and no cell moved against
    `afcc3dc`'s; its self-test catches 52, as at `afcc3dc`;
  - run_all: 67 of 67; two groups differ from `afcc3dc`'s, each only by its
    new tests - the wire's, 16 to 21, and the field goals', 47 to 52;
  - scenarios: 22 of 22 (153 checks), no row moved;
  - the solver tier: 33 of 33, each printing as at `afcc3dc` but two: the
    wire's row, whose line now names the readers that read - VTK 9.7.1's
    `vtkHDFReader` and WSL's h5py 3.10.0 on HDF5 1.10.10 - and
    `openmc_fields`, which prints as at its mended re-run on `afcc3dc`;
  - the wire's check with neither reader: UNAVAILABLE, which the tier
    records SKIP;
  - the indicators are unmoved.
  - The ceiling's quiet take ran after the hard line, and the edit it made
    to this record and to `g4wire`'s docstring is records only - its diff,
    and `g4wire`'s syntax tree equal with its docstrings removed.

**Milestone 3's review, round 2** (Reviewer, 4 October;
`problems_stage7_review6.md`): holds, with nothing new. Each of K2 to K4 and
P1 has tests that fail on `afcc3dc` and pass on `37fa4ba`, run by Reviewer;
K1's record says what each clock held and matches the quiet take's table.
Reviewer corrected one figure of its own: its store's read clock compared
digests, so `64.5 s` is the fairer number, and the conclusion is the same.
The seven tier rows that carry a mesh, on a clean export, quiet: 7 of 7.

**Done (4 October 2026), closed by Casper on Gate's audit; the last code
commit is `37fa4ba`.** Three milestones, each reviewed in
two rounds and closed at review, each measured on the tree before its commit
against the code before it. The done-when, clause by clause, each held by
something that is run:

- *"Where did the maximum occur"*: a goal's `"reduce": "max"` publishes,
  beside the number, the place it is - a node of the mesh or a cell's
  centroid, in metres where the body is placed - and how many places hold it
  (`at_x`, `at_y`, `at_z`, `ties`); the account says how far the field stays
  near it. Study 28 publishes its own: 1288.24 K on the axis at z = -10.7 mm,
  one place, and within 1 % of the field's spread at 7 places along 23 mm of
  the axis (`tests/check_field_questions.py`, `test_field_questions.py`).
- *"How much material exceeded the limit"*: `fraction_above` and
  `volume_above` answer the share of a body over a limit with the bracket the
  answer carries - the cells wholly over, the cells partly over - the exact
  share inside it, the bracket shrinking with the mesh.
- *"How long was this surface too hot"*: a goal's criterion on `max(face)`
  reads how long the face stood beyond it, crossings linear between samples
  and counted up to the producer's last answer; on the slab at three ramp
  rates, within 0.37 s of the closed form (`slab_too_hot_study.json`).
- *"`converge` can refine a spatial knob that means something"*: a ladder of
  an engine's mesh size is read by the meshes that engine made - h is the
  mesh made, not the size asked - and the pellet's study states 1433.96 ±
  11.22 K, which holds the closed form's 1426.31 K
  (`meshfem_converge_study.json`).
- *"The size at which each of wire, mapping, backend and store stops being
  practical is measured and recorded"*: milestone 3's table, on the app's own
  path. `g4fem`'s steady solve is the first wall, between 3e4 and 1e5 points
  (SciPy's `spsolve`) - the DOLFINx trigger, written in stage 5's table; the
  mapping's first carry the next, at 1e6; the wire with its file stays under a
  minute at 1e6 (52.1 s) and the JSON's does not (64.6 s); a store through
  today's classes passes a minute at 1e6 (64.5 s) where the format's floor is
  0.27 s.

| | Measured |
|---|---|
| A goal on a field reaches what can answer it, or asks (M1) | 8,911 of the 10,551 goals a person could add to a shipped file, put as field questions, were refused where the compile wires a goal's number to its field; the go-back taken to that step mends none that answers (its ten apparent mends were one transport with no model). What is left is an open question of kind `field`, which names what would answer and with what it needs, blocks, is kept by a save and said when it goes. Asking costs 1.6 ms a try at the median. 255 goals on where a body is ask what moves it, where 246 brought a PID nobody chose |
| The questions a field is for (M2) | one copy of each in `g4meshfield` (`over`, `extreme`, `numbers_only`), called by `g4viz`, `g4reduce` and `Result`; nothing interpolates, locates a point or maps between meshes. Study 28's four new signals, its largest temperature's place; the slab's time beyond its limit within 0.37 s of the closed form at three ramp rates |
| A spatial knob, refined (M2) | the pellet asked at 1.8, 0.9 and 0.45 mm made h = 0.900, 0.522 and 0.268 mm; observed order 2.98 on the h made, not asymptotic, so the band adds the distance to the finest level: 1433.96 ± 11.22 K against 1426.31 K. 27's estimate unchanged to the last digit |
| A mesh on the wire, in a file of its own (M3) | VTKHDF, chosen after four candidates were measured; read bit for bit by VTK's own reader and by HDF5 1.10 in WSL, both ways; a wrong file refused by name, never read around. A tier run's 606 request and response files hold no mesh's points; 264 arrays' files beside them |
| The ceiling, at 1e6 points (M3, on the app's path) | wire, JSON 64.6 s; wire with the file 52.1 s (1.24 times; Reviewer's take 62.4 / 49.7 s); mapping, first carry 132 s, later 7.6 s; `g4fem` spsolve 95.5 s already at 98,328 points; store, five snapshots through today's classes 64.5 s (Reviewer's 73.6), the format's floor 0.27 s. Of the parent's read with the file, the mesh's validation is 16.6 s of 26.0 |
| Defects older than the stage, each pinned by a test that fails on the code before | `Result.fraction_above` answered a six-number stress 0.25 where von Mises gives 1.0 and an amount per cell 1.0 where `g4viz` gave 0.5; `time_above` judged a stress by its largest component and counted each interval by its first sample; `converge` recorded a level's size as the number of recorded signals; an engine's profile port that no call fills read 0.0 (`decay_study`'s activity beside OpenMC's 7.7e13 Bq); a stated schedule stretched onto another body; a movement with nothing to drive it; a post engine's smallest sample 0.0; a band on another number than the one stated (the pellet's 1433.96 ± 5.83 K missed 1426.31 K) |
| What did not move | at every hard line, against the code before it: 27 of 28 studies identical in every number and study 28 in its last bits (OpenMC's scatter); against the stage's start, `22a420b`, at the end: 27 of 28 identical in every final number, recorded field, sample count and step count, and study 28 in its last bits with four new signals, its largest temperature's place; the 21 domain cases identical; the 28 study files exported byte for byte; the 51 engine examples and 8 CAD parts made again byte for byte, beside three new examples |
| The suites | `tests/run_all.py` 67 of 67 (64 at stage 6b's end; `field_goals`, `field_questions` and `wire` new), run serially and in parallel at each milestone commit with 0 differing; `scenarios/run_all.py` 22 scenarios and 153 checks; `tests/run_engines.py` 33 of 33, none skipped (31 at the start; `field_questions`, `wire_container`); the reopen sweep 0 of 942 not same over 55 rows (822 at the start), its self-test 52 breakages caught (43) |
| The solver tier's log, start against end | all 31 checks of `22a420b`'s log print the same verdict and summary in the last hard line (a residual below 1e-12 W read as that); the two new pass, the wire's naming both readers |

> **Corrected 6 October 2026 (stage 7b's first commit), the ceiling row.** The
> mesh's validation at 1e6 points is BIMODAL on this machine, cause unknown:
> 16.6 s in stage 7's takes, and on 4 October 18.1 s once and 32.7 to 33.9 s in
> the other five of six takes (stage 7b's quiet take, `C:/dev/stage7b_measurements/NOTES.txt`,
> 14:45-14:58; the parent's whole read 24.5 to 54.0 s). Not the core type (the two
> runs pinned to P-cores took 33 s), not paging, on mains power; not the garbage
> collector (15 runs with it on, disabled and frozen were equal, 17.7-20.3 s,
> no full collection inside the check - all in the fast mode). So "the file's
> wire under a minute at 1e6" holds in the fast mode only.

What changed: `g4wire.py` is new - a mesh's arrays on the wire, in a file
beside the JSON. `g4meshfield` gained the one copy of each field question and
a refusal for a description nobody read back; `g4reduce` the grammar of
`max`, `min`, a face's, `fraction_above` and `volume_above`; `g4system`
`time_above` and `crossing_time`, and an engine's held answer said;
`g4compile` is three steps, the model step, the wiring step and `validate`,
each one function the compile calls and the resolver asks; `g4study` asks a
field question, asks what moves a body, and takes a connection's missing key
as the study's input; `g4engine` and `g4native` say what a call fills and
carry a mesh through the wire; `g4qualify` reads a ladder's h from the mesh
made; `g4studytypes` reads a goal's samples from its producer's first answer
and sets a value only on a question a value answers; the results page and the
report give the place, the bracket and the time beyond. `g4interview` shows a
field question as a page of its own. `h5py` joined `requirements.txt`. No
method, quantity, bridge or study file changed; three engine examples are new
(`slab_meshfem.json`, `slab_too_hot_study.json`,
`meshfem_converge_study.json`). Six reviews - `problems_stage7.md` to
`problems_stage7_review6.md` - each finding resolved with a test that fails
on the code before, their probes in `tests/repro_stage7*.py`.

Corrections to the plan, found by doing it:

- **The go-back reaching the wiring step was the plan's first question, and
  it buys almost nothing** (M1): its one apparent mend was a transport with
  no model. The work was the refusal turned into the user's question.
- **"Refuses a mesh field on purpose" was true of one of three** (the plan's
  probes): `fraction_above` and `time_above` answered, wrongly.
- **An engine's port was taken for a field whether or not a call fills it**
  (M1's review, F1, older than the stage); a bridge says what a call fills
  now.
- **The import-graph selector selects everything for a core change** (the
  plan's probes, Gate's G1): a function map was measured before it was used,
  and is used for run_all only, on Gate's terms.
- **converge's h was the size asked, not the mesh made** (M2's review, H1) -
  and Gate's own acceptance of that; and a band on the finest level stood for
  a study stated at another (found by doing H1).
- **A reader tested on a structure its own test built** read a sentence of
  the provenance (M2): a reader is tested on what a real run produces.
- **preCICE starts one service per mapping, kept open**, not two processes
  per carry (M3).
- **"About 500 times faster, a fifth of the size"** was true of a series of
  arrays, not of the app's wire: 1.24 times on the app's path, the same size
  (M3, and its review's K1).
- **The ceiling's first numbers were timed off the app's path** (M3's review,
  K1, and Gate's acceptance of them): a clock holds the lines the app runs,
  and says which. A first re-take ran beside another session's unannounced
  work; a quiet take lists the machine's processes at its start and end.
- **A key without its kind** carried a field question's answer as a choice
  (N2, found by the LLM session) and was still read by two readers (K2): every
  match by (quantity, where) asks the kind.
- **Storing snapshots on disk** was in this stage's opening; Gate's ruling
  moved a saved run to 7b with the format, writer and reader from here.

What stage 7 does not do:

- **No saved run.** A run written to disk with its fields, read back by the
  results page, the report and the field questions, is stage 7b's.
- **No comparison of two runs at a place**, on one mesh or two - the
  opening's "location-aware comparison between two runs". On two meshes it is
  a mapping, stage 9's (preCICE); on one mesh it rides with stage 7b's saved
  runs (Casper, at the close).
- **No change to the mesh classes' lists of tuples, or to validating a mesh
  on every read**, which are the wire's and a store's remaining time (7b);
  stage 7 removes and weakens no validation.
- **No keyed lookup for `series_for`** (7b, where two engines answer one
  quantity in one body).
- **No DOLFINx** - its trigger is written, not pulled; no faster first carry.
- **No transient 3-D solver of the app's own**; the slab's series is
  quasi-steady. No clipping inside a cell, so a share is a bracket.
- **No input-as-question beyond field goals**; no go-back past `validate`.
- **No call of a per_step engine at the clock's end**: its last sample is held
  from its step's start, and said.
- **A PID's setpoint question, once the user picks one, still names the first
  body it claims** (stage 10's).

**The indicators did not move, and were not meant to:** 2,502 unknowns solved
(study 28; 41 counted the old way) and 1 of 28 studies with an external
solver, re-derived by `tests/indicators.py` at the last hard line. Study 28
answers a new question of its own field - where its hottest place is - and
that is a new answer, not a new unknown.

**Closed (4 October 2026).** Gate's audit of the done-when holds, on a clean
export of `82476e5`: each clause run there, every suite passing, nothing of a
shipped study moved since the stage's start but study 28's four new place
signals and its last digits, and every number of this record equal to its log
(`C:\dev\stage7_measurements\GATE_AUDIT_7.md`; the ceiling was read against
its takes, not re-timed). Casper closed the stage on it ("the stages are
mainly focused on backend"); the window he looked at first was the split's
Multiphysics preview, not this commit's, and no session drove the real window
on the three questions - the split's merge does. The stage's commits: `9f14f3b`, `8a02a40`, `e2936ed`, `abb8cd5`,
`afcc3dc`, `37fa4ba`, `82476e5`, and this records commit, which releases the
tree. What Casper placed at the close is written where stage 7b takes it over.


### Stage 7b — Fluids that are a field, and fluids that are a network *(added 19 September 2026)*

**Closed (17 October 2026).** Every milestone is done and reviewed - M0a-M0c,
M1a-M1d, M2, M3, M5a, M5b, and M6, the close's debts - and its "Done when" is
met by name below. Gate's audit holds, on a clean export of `2b4aa7d`: the
solver tier 37 of 37 and the scenarios 22 of 22 identical to the last line,
run_all 95 of 95, the sweep 0 of 1075, the exports and makers byte-identical,
and C1-C9 each met (`C:\dev\stage7b_measurements\GATE_AUDIT_7b.md`). Casper
closed it the same day, and gave the go on stage 8.

Stage 8 says "a coolant channel" and does not say who computes it. Asked the
question that decides everything in this file - *a user asks for the flow and
the heat it carries; who computes it?* - the honest answer today is a film
coefficient from the frozen catalogue, or an OpenFOAM case somebody wrote by
hand whose patch fields we read. Moving fluid is the widest gap in the app, and
it is two gaps, because a fluid is modelled at two scales that do not replace
each other.

*(Handed over by stage 7's milestone 3, on Gate's ruling.)* **A saved run's
fields, and their reader.** Stage 7 keeps a run's field snapshots in the run and
carries a mesh to a worker and back in a file of its own (`g4wire`, VTKHDF,
measured and chosen). No run is saved to disk, because a record nobody reads is
not a record. Saving one means its reader too: the results page and the report
opening a saved run, stage 7's field questions answered on it, and the account
reading its field. The file's digest goes in the record, so a changed file is a
changed record, and the sweep keeps it. The format, the writer and the reader
come from stage 7.

*(Also handed over by milestone 3, corrected by its review 5.)* **The mesh
classes' lists of tuples, and the mesh's validation on every read.** With its
arrays in their own file, a mesh crossing to a worker and back at 1e6 points
still took 52.1 s on the app's own path (Reviewer's harness: 49.7 s), and
five snapshots stored through the same classes 64.5 s (73.6). Where it goes,
measured at 1e6: the parent writes in 9.5 s, the worker reads in 10.5 s and
writes in 6.0 s, and the parent reads in 26.0 s - of which the mesh's
validation (`MeshField.problems`, through `Response.from_dict`) is 16.6 s,
building the field 3.7 s, and `json.loads` with `hydrate` 2.4 s; `evaluate`'s
second `validate` finds the problems kept, 0.04 s. What this stage's plan
must answer first: `g4meshfield` is the standard library only, and the core is
imported by a worker that has no NumPy, so arrays inside `Mesh` and
`MeshField` meet that rule head-on; and whether a mesh the parent sent, or one
a worker made and the parent already validated, is validated again on every
read. Stage 7 removes and weakens no validation. Measure each side's share -
`to_dict`, `from_dict`, the tuples, the validation - again before choosing
how.

*(Placed by Casper at stage 7's close, 4 October 2026, on Gate's audit.)*

- **A run saved to disk is this stage's** - the hand-over above, confirmed.
- **Comparing two runs at a place** rides with the saved runs on one mesh,
  where two runs first exist side by side; on two meshes it is a mapping,
  stage 9's.
- **A limit the user states**: this stage's plan includes a place on a goal
  for a limit the user states. A draft from a paragraph names such a limit
  and cannot apply it: "keep the wall under 500 K" is held and said back as
  *not applied*, never a pass or fail (track L's evidence,
  `C:/dev/llm_measurements/own_limit_probe*.log`; before its mends, held-out
  H20's "may not go above 480 K" was lost and the catalogue's 1700 K put on
  the goal).

*(From Gate's audit of stage 7.)* `g4volmesh.extremes`, older than stage 7
and unchanged by it, still answers "where is the maximum" on a CalculiX body's
nodes inside one bridge's worker (`g4native.py:2771`), outside a goal's path -
worth a line when this stage touches that bridge. And take this stage's start
tier log on a clean export: `openmc_profile` prints its preserved total's
residual as 1.78e-15 W or 0 W, passing in both. Which one is run to run, on an
export and in the tree alike, not a property of either (7b's start export and
M3's r1 tree read 1.78e-15 W; M3's second line, M6's side-by-side run and
Gate's audit export read 0 W). The comparer's residual rule reads both as
"below 1e-12 W".

**The field scale: conjugate heat transfer, coupled properly.** A solid and the
flow over it, each on its own mesh, exchanging temperature and heat flux at the
interface stage 6 names.

- OpenFOAM's cell fields are read, not only its patches (stage 4 left this).
- The coupling is preCICE's, not ours. Until now preCICE has been used as a
  mapper: one serial-explicit window per carry. It exists to run the *loop* -
  implicit coupling with quasi-Newton acceleration, subcycling, checkpointed
  retries - and it ships a maintained adapter for OpenFOAM and one for
  CalculiX. Evaluate those adapters in the WSL environment before extending our
  own exchange: what they need built, whether their checkpoint contract meets
  invariant 1 below, and whether `g4fem` can sit as a participant through the
  Python bindings.
- The orchestrator still owns the study's clock, the ledger and the refusals. A
  window in which preCICE iterates two solvers is, to the study, one engine
  step that reports its own residual history.

**The network scale: pipes, pumps, valves, heat exchangers, a loop that
circulates because one leg is hot.** Nobody meshes a plant. This is a
differential-algebraic system on a graph, with two-phase properties, and it is
exactly the kind of thing the catalogue would once have grown forty hand-written
methods for. Evaluate in this order, measured before adopted, as preCICE was:

| Candidate | Why | Against |
|---|---|---|
| **FMI, through `FMPy`, with OpenModelica as the source of models** | `pip install`, runs on Windows in process, and a Functional Mock-up Unit is already a block with typed ports, states, events and rollback. `Modelica.Fluid` and the open power-plant libraries cover networks and two-phase flow. And it is not only fluids: adopting the standard opens every model any tool exports as an FMU - hydraulics, drives, controls, batteries, vehicles - which is the largest single step toward "anything" available to a system simulator | an FMU is a black box: its internal balance has to be published as an output to reach the ledger; co-simulation FMUs own their own step, so rollback needs FMI's get/set-state, which not every export supports - refuse the ones that do not |
| **MOOSE's thermal-hydraulics module** | a real 1-D two-phase component code, open, and MOOSE brings more behind it | a large build in WSL, a second framework with its own coupling ideas, and no Windows story |
| **OpenFOAM alone** | already bridged | wrong scale: a loop of pipes as CFD is a week of compute for a number a network gives in a second |

- Fluid properties come from an adopted library - evaluate `CoolProp` - and not
  from correlations typed into the catalogue. `properties/` records which.
- An FMU block declares its ports from the FMU's own model description, units
  included, and the validator treats them like any other port.

*(Inherited from stage 6, part A, 20 September 2026.)* An interface here is a
surface, and preCICE's `rbf` mapping has no answer for points that all lie in
one plane: asked to carry a value across the flat face two slabs share, its
participant stopped with a stack trace and no message. `g4mapping` refuses an
`rbf` map of a face mesh by name. A face is carried by
`linear-cell-interpolation` - measured on that face, 144 points to 342, a 70 K
linear field to 1.6e-12 K - or by `nearest-neighbor` (2.7 K on the same). The
interface itself is already a named geometry: `geometry["interfaces"]`, and
`g4volmesh.Body.face_mesh(name, geometry=name)` from either side.

> **Done when** (field) a heated solid in a channel flow runs as one saved
> study with OpenFOAM and a solid solver coupled implicitly at a named
> interface, the heat leaving the solid and the heat entering the fluid agree in
> `Result.balances`, and the interface temperature is checked against a case
> with a published solution; and (network) a closed loop with a heated leg and a
> cooled leg reaches the circulation rate that the balance of buoyancy against
> friction gives in closed form, from a model nobody here wrote the equations
> of, with a rejected step rolled back through the adopted block.

**Met, both halves, each reviewed** (17 October 2026): the field half by M2
(`d18701e` with its review-1 resolution `6c8052a`; review 22), the network
half by M3 (`1ec3f3e` with its review-1 resolution `ee569dc`, records
`8d65ff3`; review 30). Each is below, with what it was checked against.

This stage is an exception to the bridge freeze below, decided on purpose: the
freeze was there to deepen six bridges before adding a seventh, stages 4 to 5b
did the deepening, and stage 8 cannot be built honestly without this.

*(Placed by stage 7b's first commit, 6 October 2026: what the side tracks'
merges and reviews left for this stage - observations and questions, not done
here.)*
- **Two ways to ask a maximum.** A goal on the scalar `temperature_max` in a
  body whose temperature an engine publishes on a mesh brings a 1-D method
  beside the engine, and the study's own `max(x+)` goal is then asked of a
  field. Should a scalar maximum be answered from a published field of the same
  quantity before a second method is brought? (Track L's real-window drive on
  the slab, `C:/dev/llm_measurements/merge/required_probe.log`; seen again on
  screen on 5 October - HANDOFF's autofill gaps, item 18.) **Carried to stage
  8 by name** (M6, Gate's ruling 25): today's two answers each say what they
  are, and M6 found no (quantity, body) two producers answer in 53 study
  files; whether a scalar maximum is answered from a published field of the
  same quantity, before a second method is brought, is stage 8's plan
  question.
- **The model's beam.** It reaches an engine only through `SystemSpec.build`,
  which `g4compile` never calls; the review step no longer names it (track S,
  review 2, T1). Whether a model's beam should reach the engines at all is this
  stage's question to decide, not a change made. **Decided** (M6, ruling 25):
  a study's source is its engine use's; `SystemSpec.beam` is the spatial
  page's, read only by `build()`; none of 53 study files turns it on. A
  compile refusal of a beam that is on is named for stage 8's first commit.
- **A dialog maps when events run under a withdrawn window** (track S, review
  2): no test processes events with a dialog up today, and the GUI guard cannot
  see such a mapping. **Decided** (M6, ruling 25): the desktop window watch
  judges a GUI change; a guard that sees a Toplevel mapped under a withdrawn
  master, and a test opening each named dialog under it, are carried by name
  to the next GUI milestone (Frontend's).
- **A saved substance loses what was measured.** `Mixture.to_dict` drops a
  recipe's label and measured properties, so a study built from a recipe runs on
  measured values until it is saved and reopened, then on mixing-rule
  estimates, without a word; 9 of the 28 shipped studies compute on estimates
  where a measured value exists. Gate's M0 plan line, before M1's code.
  **M0a (6 October), the round trip, no shipped number moved:** the app's save
  keeps a region's material name and measured values and a custom molecule's
  counts; a stored name is checked against the parts and density at load; the
  library speaks for it and a differing stored value is said with both numbers;
  `g4molecule.picked_mixture` is the window's hand-over, which the window does
  not call yet - until Frontend's piece 2, milestone M2, a material picked there runs and saves
  as estimates, and the run's account says so; every region that is a
  measured material by its parts but runs on estimates says so in the run's
  account, as does a body whose mass counts the bodies inside it (86 % for study
  10's coating), a mixing-rule estimate that has missed by several times (its
  measured worst miss), and a limit written for another material than the
  body's. The makers save with `measured=False`: **M0b**, on Casper's word, turns
  that and re-makes the shipped files - no goal's verdict flips by the materials
  (`C:/dev/stage7b_measurements/M0B_TABLE.md`) - and, if his word is in, cuts a
  child's space out of its mother in the same commit (study 10's creep verdict
  rests on it: 1.957 FAIL with the double count, 0.897 pass without).
  **The cut (6 October, its own commit as Casper's word was not in):** a placed
  child displaces its mother's material, as Geant4 has it - shipped numbers move
  in 08, 10, 12, 16 and 19, each named in the commit, and study 10's blade creep
  verdict goes from FAIL to pass (1.957 -> 0.897); the snapshot is re-taken.
  Study 19's Array sticks out of its Bus (the only such child in 51 files): cut by
  its exact part inside, said, refused by a Geant4 engine; M0b re-makes it.
- **A run saved to disk (M1a, 7 October; Gate's C2 and his six conditions on
  M1's plan line).** `g4runfile` writes a run as `run.json` and
  `fields.vtkhdf` (g4wire's one writer). The record holds:
  - schema `geant4app.saved_run` v1;
  - the app's commit, and whether its files differed;
  - the study as run, and its digest;
  - every `Result` attribute but `restart`, NaN and the infinities by name,
    tuples and sets as named kinds;
  - each field's samples;
  - the plan's account, verbatim;
  - what the run ran on: every body with matter (its mixture as written, the
    phase it was read as and by what) and a row per property a method reads
    (value at the starting temperature, tier and word, source, whether a curve
    gave it), plus per engine use what it read of the body, what its connection
    names and states in the body's place, and what it checks unchanged.

  `load` gives a `SavedRun` that is a `Result`, bit for bit on studies 27 and
  07, the slab and (in the tier) 28. VTK's own reader reads 28's fields file
  bit for bit. On reopen, a moved library value or another study is said, and
  the saved rows stand. What is wrong is refused by name. A saved run cannot be
  resumed. It is written to a chosen folder, or a new folder in the runs
  folder - by default in the home folder, outside the repository; one
  `GEANT4APP_RUNS` names is said as that choice, and as inside the repository
  where it is. The sweep keeps two saved runs and catches two planted
  breakages by name.

  Review 1 (Reviewer's I1-I4, 8 October): the record held the study as
  loaded, so a body filled, a value stated or a starting temperature set
  before the run was not in it, and reopening beside the file said nothing.
  It now holds the study with the system it ran on, written measured, and the
  digest is over that; a study open on reopen is digested the same way, and
  where the two differ is named both ways. Measured: over the 28 studies and
  the slab, compiling and running move nothing of it, and an unedited run's
  digest is its own file's. Two saves in one second are both kept, numbered;
  a malformed record is refused by where it is, and the result's names,
  series and times are checked against each other.

  Measured first: no engine reads a material property of a body. Every engine
  reads a snapshot - composition, elements, phase, density, temperature, mass,
  volume - and states its conductivity or composition on its connection. So
  each adapter declares its reads. A static scan of the workers' code (run_all)
  and a replay of the tier's own requests through the real solve (the tier's
  last check) hold the declarations to the code. Reviewer's G1 on M0c lands
  here: `_validate` refuses an element with no amount.

- **The shipped studies re-made on measured values (M0b, 9 October; Casper's
  word on every item of `M0B_TABLE.md`, Gate's answer to its plan line).**
  - Each body filled by a ready-made material carries its name and measured
    values: the makers save measured. 23 of the 28 studies and 6 of the 54
    engine example files gained names.
  - A stated coolant flow is a load (`mass_flow`, kg/s), read by the coolant
    block's `m_dot`. 08 and 15 stated one the app dropped, so their coolant
    ran as if endless. A load id the app does not apply is refused by name.
  - A mixture can state its phase. 01's Core (a fuel salt no ready-made
    material matches) states liquid; 01's sodium and 02's FLiBe read liquid
    by their names. A liquid's dpa is withheld and said - 02's Breeder - and
    a gas release made per displacement is refused there.
  - `melt_generic` follows a body's measured melting point: 18's aluminium
    structure is judged against 925 K. 13's broth, 20's cabin air and the
    slab have none known and keep 1700 K, said.
  - 19's array, 80 cm wide in a 60 cm bus, sits beside the bus against its
    +y face. Geant4's own overlap check, at 0 nm, finds no overlap; on the old
    geometry it reported the array overlapping its mother.
  - A zero that is no default (`REQUIRED_FROM_M0B`) is refused at compile.
    None of the 51 files trips it.
  - Reviewer's K1 on M1a lands here: a measured value that moved in the
    library after a run is said as the library's, the file unchanged.

  Measured before any shipped file changed (step 0,
  `C:\dev\stage7b_measurements\m0b\step0\STEP0.md`), against the files as
  they were:

  | study | what moved |
  |---|---|
  | 01 | Vessel yield margin 1.43 -> 10.3, creep life x2.03; Core read liquid moves nothing |
  | 02 | `dpa@Breeder` withheld and said; Armour +2.7e-6 |
  | 03, 20 | below 0.2 % |
  | 05 | Cladding creep life x3.58, yield margin 272 -> 371 |
  | 08 | Stack survival 0.581 -> 0.517 (fails both ways), wall loss +24 %, coolant oxygen -3.8 % |
  | 10 | creep 0.897 -> 0.881 (pass) |
  | **15** | **Die 319.6 -> 339.4 K; survival 0.980 -> 0.914: pass -> FAIL** (limit 0.95) |
  | 17 | yield margin 0.146 -> 0.271 |
  | 18 | Structure 481.6 -> 481.4 K, judged against 925 K: pass |
  | 19 | failure rate +1.3 % |
  | the other 16, the examples | identical |

  One verdict flips: 15's survival, as its authors' numbers have it.
  - A zero that is no default refused at compile was M0c's condition coming
    due (Gate kept it in M0b).
  - A checker's window moved after its result was read: scenario 8's
    "hottest stack" check. With the stated flow its hardest duty runs
    420.7 K, over the 420 K top read off runs whose coolant was taken as
    endless. Its top is now the stack's own physics: PTFE's measured melting
    point, 600 K, the lowest of its parts. The scenario prints both windows,
    old and new, and why each was set.

  Review 1 (Reviewer's review 12, 9 October) found the new load's edge and
  the new limit's source:
  - A stated flow of 0 or below ran the coolant as endless, so 15 passed on
    less flow than fails it. A load now states a range (`Load.above`), and
    `mass_flow` 0 kg/s is refused by name. A coolant with no flow load at all
    keeps its zero-flow branch, and now says it is taken as endless (02's
    heatsink, 13's broth).
  - The limit read the recipe's melting point where the body states its own;
    a stated value is the limit now, and fails the goal it should.
  - A load on a body no method reads is said. Measured over the 51 files, one
    shipped load gains the line: 19's neutron flux on its array.
  - The library sentence makes no claim about the whole file, and says what
    the run computed on.
  - A mix edit in the window keeps a stated phase and stated values
    (Frontend's).
  - A saved run read back still judges such a goal by the catalogue's limit:
    M1c's question (HANDOFF's gap 20).

  Review 2 (Reviewer's review 13, 9 October) held on review 1, and found two
  sentences of round 1's own:
  - The new per-body note asked only the coupled model's methods, so a load
    an engine is fed (a heat load on 28's fuel, which meshfem needs) was said
    to have "no effect there". A body counts as read where an engine was fed
    the load too. Over the 51 files no note moves: 19's array still gets the
    line, and 02's armour, 07's anode and 17's vessel keep the older
    whole-model one.
  - A flow stated and refused was also said to be "no coolant flow stated";
    the refusal is said alone now.
  - "Use the measured values" in the window drops the stated values and the
    stated phase and names each, as its words say; Undo brings them back
    (Gate's cut on review 1's mix edit, Frontend's).

- **The mesh's time (M1b, 9 October; Gate's C1, his answers to M1b's plan
  line and step 0).** Checking a mesh was most of what reading a solver's
  answer cost the parent, and the same content was checked again on every
  read. Now a mesh's verdict is kept by its content, in one process:
  - The key is everything the check reads - the words (None and "None" are
    two), the points with their shape, the cells in order, the measures
    absent, empty or stated, the faces and their triangles in their own order -
    and not `name` or `face_areas`, which it does not read. `g4wire` makes it
    from the arrays it already holds, sending and reading. Its block digest
    could not be the key: it sorts faces and takes an absent measure as an
    empty one.
  - A mesh already checked when it is sent keeps its verdict (no check is run
    to keep one); a mesh read and checked keeps its own. A hit hands back the
    same words and the same measures object, within the process.
  - The table is in memory only and bounded at eight entries. An entry holds
    its measures: 184.8 MB at a million points, so about 1.5 GB at most once
    their meshes are gone. A key read from a file is never taken.
  - Found for it: the wire read a mesh whose points were not three coordinates
    each as other points (three points of two coordinates came back as two
    of three). It is refused by name now.

  | points | the parent's read, whole | a hit | saved per hit |
  |---|---|---|---|
  | 9,619 | 0.124 s | 0.053 s | 57 % |
  | 27,435 | 0.340 s | 0.153 s | 55 % |
  | 98,328 | 1.306 s | 0.605 s | 54 % |
  | 306,959 | 5.187 s | 2.146 s | 59 % |
  | 1,007,276 | 20.776 s | 8.301 s | 60 % |

  Measured on the app's path, the machine quiet (ollama only), one evening; a
  miss costs what a read cost before (21.086 s at a million points), and the
  key is 0.13-0.14 s each way there. The check itself took 13.0-13.6 s at a
  million points this evening; on 4 October it took 18 to 34 s - the machine
  is bimodal, and why is still unknown. At the shipped studies' sizes (4,086 to
  10,542 points) all the parent's checking is about a third of a second a
  study, so no shipped run is claimed faster: the gain is for meshes of 10^5 to
  10^6 points, which stage 8 will bring.

  Not done: a mesh the parent builds itself (g4volmesh's, three times a run in
  study 28) or one pickled across processes - a key from tuples there costs
  1.75 of a 13.4 s check, and how often it would hit is not known - is
  checked whole as before. Way 2, arrays inside the mesh classes, stays out
  (C1).

  Review 1 (Reviewer's review 14, 10 October) held, and with Gate's G2 left
  the table and the wire tighter:
  - The table no longer outlives its meshes: an entry holds the words and the
    mesh that owns the measures, weakly - 176 bytes at every size measured,
    where it held 184.8 MB at a million points - and a mesh gone is a miss.
    A hit still saves 54-61 % of the read.
  - One lock serves the table: four threads at a forced switch interval had
    raised errors out of the check.
  - The wire's block digest folded a measure absent with one stated empty,
    cells of another shape, and faces in another order, so a second mesh came
    back as the first; it holds all three now, and the verdict key.
  - A mesh read back and changed item by item loses its key, and one with a
    point moved is checked whole; a change inside an item is not seen, and
    the class says so.
- **Your limit, and two runs compared (M1c, 10 October; Gate's C3 and C4,
  his answers to M1c's plan line and step 0).** A goal now has one reader
  of the limit it is judged by, `g4study.goal_limit`, and every module asks
  it:
  - Yours, `Goal.limit = {"sense": "not_above" | "not_below", "value": x}` in
    the quantity's catalogue unit, judges where it is stated; else the limit
    that follows the body's material (M0b); else the catalogue's criterion.
    With yours stated, the others are shown beside it and not judged, and the
    account says which judged and which were shown. A limit that is not one
    - no sense or an unknown one, a value that is no finite number, a key a
    limit does not have, no quantity, a not_below sense on a share over a
    limit - is refused at the compile by name. It is written only when
    stated, so no shipped file moves.
  - A bare share's level follows the same reader. Found by Gate's plant: the
    compile wired a share's level before the material's limit was set, so a
    share against melt_generic on 18's Structure was over 1,700 K while its
    goal was judged by 925 K. The material's limit is set before the wiring
    now; no shipped goal is a share.
  - A saved run records each goal's limit as `goal_limit` returned it at
    save (`run.json` version 2, `limits`), and its goals are judged by that,
    never by one derived today: 18's run read back judges its Structure
    against 925 K, as it ran, where it had read 1,700 K (HANDOFF's gap 20,
    Reviewer's N3). Where the study open now would judge a goal by another
    limit, both are said. A version-1 record is read, and its goals are said
    as not judged.
  - `g4runfile.compare` gives the second run's field minus the first's, one
    quantity in one body, on the one mesh both are on - the finals, or a
    time both recorded exactly. The difference is a field on that mesh, so
    stage 7's own questions are asked of it, and keep their rules. Two
    meshes are refused (carrying a field between them is stage 9's), as are
    a time one run does not hold, a field neither holds, and fields not
    alike place by place. Fields on a mesh only; profiles and scalars are
    not compared here.

  Measured at step 0 (m1c/STEP0.md): 18, the slab and 28 saved and read back
  bit for bit, each goal judged on reopen as at save; the limits are 0.6 to
  1.5 KB of the record. Two runs of 28 differ in Fuel's temperature by at
  most 1.36e-12 K. The comparison at a million points: 5.9 s for its first
  call, which is the two meshes' fingerprints, and 0.05 s for the
  subtraction (HANDOFF's gap 22: M1b's key could serve there).

  With it, M1b's round 2 (Reviewer's review 15, 10 October) held on review
  14, and its one item is mended here on Gate's ruling: a hit did not become
  the table entry's owner, so the first owner's death made the next read
  check whole while another mesh still held the measures (28's OpenMC mesh,
  30 checks where 29 were due). The latest mesh to hold them owns the entry.
  M1b's review closes with this commit.

  Review 1 (Reviewer's review 16, 10 October) found one regression from the
  parent, blocking: a version-1 saved run's bare share goal lost its number,
  not only its judgment - the reader asked the one reader for the run's
  recorded limit, found none, and named the share as a bare rule, a signal
  the record does not hold (the slab's share saved by 7b41c2b read 0.7206 at
  7b41c2b and nothing at b1c5bd3). Mended on Gate's ruling: the level that
  names a share's signal is a fact of the run's record, its judgment is not -
  where the run recorded no limit for the goal, the share is named at the
  level the compile wires with no record (the catalogue's, as every run
  before M1c was wired), and where the record does not hold even that
  signal, its one share of that quantity on that body is the answer, with
  the level said as not recorded. Nothing is judged by a level so found.
  Reviewer's three observations are measured and recorded in HANDOFF: a
  stated limit can change which methods the resolver adopts; a stale
  material limit on an open study with no model reaches the reopen's words
  and not its verdict; two readers match a field's quantity differently.

  Review 2 (Reviewer's review 17, 10 October, the last) held the milestone
  and found one wording: a version-2 run read against a goal that is not
  the run's said its share was over "a level this run did not record" where
  the record's limits held the run's own goal's level. The account now says
  that level as the run's own, and "not recorded" only for a version-1
  record (`g4runfile.recorded_level`). M1c's review closes with this.
- **The window's doors to a saved run and to your limit (M1d, Frontend's;
  merged 13 October on Gate's word).** The run window saves a run - "Save this
  run" into the runs folder, "Save this run in..." into a folder the person
  picks, a stopped run offered too; the run step opens one ("Open a saved
  run...": the run as it ran, its goals judged by the limits it recorded, and
  "Compare with another saved run" on one mesh); a goal states its own limit
  ("Your limit", `Goal.limit`), with what judges and what is shown beside.
  Built on M1c's commit (failing first 23070bf, the doors ae9b6d1), driven in
  the real window on Casper's screen word (13 October 02:16), and mended from
  what it showed (failing first cf8fca9, bf0a77c: the saved run's header said
  the record's app as a dict, a share lacked its percent). 19 tests, a GUI
  group run without a window. Its first run on M2's version 3 found one test
  forging a version-1 record from a version-3 one with `windows` left in the
  result, which load rightly refuses; the forgery now drops it, as
  test_saved_run's does. M1c's round-2 words (X1) ride in the merge:
  a share read against a goal not the run's is said over the run's own level
  where the record holds it, over a level not recorded only for a version-1
  record.

  Review 1 (Reviewer's review 21, 13 October) did not hold: a study of
  several runs saved the reported run's fields under the base study's record
  (22_map_wind's "wind_speed=7" recorded as 9 m/s, and reopening said nothing
  differed). Mended on Gate's rulings: each run keeps the plan it ran
  (`Run.plan`, a trial in another process compiled here and held to the
  digest it sent), the window saves that run's own plan, and run.json is
  version 4 - `within` says where the run sat (its label, what was set, the
  study it was varied from), null for a single run; reopened, what differs is
  said by key and value, never applied. A level the run's own goal writes is
  the level said (AA2). Frontend read its two files before the line and found
  F1: the report had stopped without a word where a run's plan was refused,
  and judged one of several runs by the base plan; each is now said not
  judged. Review 22's two items on M2's window rows ride here: a number too
  large for a float, and residuals written as no list, refused by name.
- **Conjugate heat transfer, the published case (M2, 11 October; Gate's
  rulings on its plan line, step 0 and settlements).** Two OpenFOAM
  participants - buoyantPimpleFoam in a channel, laplacianFoam in the plate
  under it - coupled implicitly by preCICE window by window, through the
  OpenFOAM bridge's participants mode, in precompute only (`per_step` is
  refused by name: a window preCICE has converged cannot be undone). The case
  is preCICE's flow-over-heated-plate tutorial at Vynnycky et al. 1998's
  Fig. 8(a) conditions (Pr = 1e-2, lambda = 0.25, Re = 500, k = 1), on the
  comparison domain step 0 measured, with one change to the tutorial's meshes:
  the solid's interface cells made the fluid's 161, so the two conform (Gate:
  an example that fails its own conservation check every window is not
  shipped). `examples/engines/cht_study.json` runs it through the app, and
  `tests/check_cht_published.py` compares it with the paper. **Checked
  against** the paper, every comparison made (the measured budget sums to at
  most 0.0128 at every x, under the 0.016 set on 10 October) and read as it
  falls (11 October 2026, 20:32-21:28, through the app, saved as version 3 and
  read back - 4.06 MB of `run.json` with its 10,000 windows, 5.80 MB of
  `fields.vtkhdf`):
  - theta_b against Fig. 8(a)'s k = 1 curve: 17 of 41 x inside 0.016 - all of
    x = -0.025 to 0.3, and -0.175, -0.125 and -0.075 - the run below the curve
    by 0.010 to 0.016 there. DISAGREEMENTS: the leading edge -0.098 at its
    first face (0.3666 against 0.4646), -0.062 to -0.016 from x = -0.475 to
    -0.05, -0.0165 to -0.030 from 0.325 to 0.475, the trailing edge -0.041.
    Steady: 5.8e-6 over the last 10 s.
  - The balance - the heat out of the solid against the heat into the fluid,
    each its solver's own: -1.5e-7 at the end (624.58 W each); as set, every
    window: 717 start-up windows above 1e-4, the last at 10.6 s - a
    DISAGREEMENT, inside it after.
  - Table 1, the fluid alone: C_d Re^1/2 1.642 against 1.482 (+10.8 %),
    Nu-bar/(Re Pr)^1/2 1.133 against 1.035 (+9.5 %) - DISAGREEMENTS (with
    the paper's far-field inlet +10.0 % / +9.2 %: not the cause). Ours, not
    the paper's: its non-conjugate plate is isothermal, and its Theoretical
    row's 1.128 is the isothermal Pr -> 0 value, beside which 1.133 sits.
  - Fig. 12(a): Nu-bar 1.561 against 1.498 +- 0.143 - a coarse pass, inside
    its digitising error. Eq. (91), the thin-slab limit, shown beside: no
    tolerance, the slab is not thin.
  - The bridge reads a participant's cells as hexahedra holding OpenFOAM's
    own volumes, a fixedGradient patch's value as OpenFOAM evaluates it (the
    fluid's interface temperature, equal to what it sent preCICE to 5e-10 K),
    and the coupling's own history; `run.json` version 3 keeps it by engine
    (`Result.windows`), and versions 1 and 2 read with none.
  - Measured before the check was read (step 0; the settlements on Gate's
    rulings): the window 0.01 s (0.1 diverges); the domain 2 b (5 b moves
    theta_b 0.0015); the fluid's mesh band 0.0024; the paper's far-field
    inlet moves theta_b <= 0.0008 and Table 1 by -0.8 % / -0.2 %; the fluid's
    cells at the leading edge halved move its theta_b 0.003; the balance
    closes to -1.5e-7 on conforming interfaces, against -1.75e-3 every window
    on the tutorial's own 161 and 32 faces mapped nearest-neighbour and
    consistently (the cause, by measurement - and why the shipped case
    conforms); the tutorial's solid made to conform moves theta_b 0.0165 at
    the first face; the conforming solid refined again - its depth doubled,
    and its interface cells doubled with the fluid's - moves it <= 0.0004
    inside and 0.0038 at the ends: the solid's band (counted beside step 0's
    fluid band, so the fluid twice - conservative). A 322-against-161
    refinement was non-conforming (+3.05e-2) and is not the band. Aitken's
    relaxation factor is in no log preCICE writes at its default level: not
    recorded.
  - Gap 21 is held by a rule, not closed: nothing reads a mesh read back
    before `Mesh.from_dict` consumes it, a spy over every reader (the
    structural close measured and rejected on its cost). And the runners
    refuse an argument they do not take.
  - Not in this commit: g4fem as the solid (its installs are Casper's word);
    k = 5 and k = 20 are the check's `--beside`.

  Review 1 (Reviewer's review 20, 13 October) held the milestone and found
  three items, mended on Gate's ruling. Z1: `run_all.py --engines` handed
  the tier an argument it refuses only after every group had run; the
  tier's refusal (`run_engines.refused`) is now asked first and nothing
  runs. Z2: a saved run's coupling windows were carried as read - text,
  true/false or a fraction where a whole number or a number stands; each
  window is now read as written, never converted, and a row not so is
  refused by name. Z3: HANDOFF's gap 25 says which column sits on the
  paper's Theoretical row (Nu 1.133 by 1.128; C_d's 1.642 against 1.328
  does not).

  C5, measured late (M6, 17 October; Gate's ruling 27): the bridge's own
  cell reader (`read_foam_neighbour`, `foam_hexahedra`), written in M2
  without the adopted readers measured first, was checked on the shipped
  case against two adopted readers, VTK 9.7.1's `vtkOpenFOAMReader` and
  OpenFOAM's `foamToVTK`. Both agree with it on every cell's corners, every
  interface face and every field value, to float32's rounding (39,969
  cells, 322 faces). Neither hands back doubles as configured: VTK's reader
  returns float32 for this ASCII case with its 64-bit option on, and
  `foamToVTK` writes Float32. So each fails the sealed volume term, at
  1.3e-5, and the reader stays, with its check against OpenFOAM's own cell
  volumes. Reading through either would be a second process after the
  participants end (a .venv-vtk process; 5.1 / 0.8 s for VTK's reader,
  0.35 + 1.8 / 0.05 + 0.24 s for foamToVTK and its read, fluid / solid),
  bringing float32 where the bridge reads doubles - stage 8's plan
  question. Said and not used: the sealed 1e-12 was tighter than OpenFOAM's
  12 printed digits of a volume, and 1e-6 too tight for float32 points
  (`C:/dev/stage7b_measurements/m6/A/A_RESULT.md`).
- **Your own materials, defined once (M5a, the catalog's backend; 14
  October, on Gate's rulings on M5's plan and his four conditions).** A
  material is kept in the person's catalog on this computer
  (`g4materials`: "Geant4app materials/catalog.json" in the home folder,
  proven the one view the app and Casper's own shell share - his shell
  listed Frontend's marker, 13 October) and named by the studies that use
  it. A study keeps its own copy of each material it names - one table,
  `model.materials`, each body's matter `{"material": name}` resolved at
  load - and runs on it: the catalog never changes a study, and where it
  holds a material otherwise, or not at all, that is said and not applied.
  Two copies differ exactly when their digests do, by a rule written down
  (canonical JSON of name, mixture and molecules). Two writers never
  overwrite each other unseen. A file naming no material is written as
  before, and the 28 studies, the 56 engine examples and the export are
  byte-identical. The window - the catalog's page, the badges, "Keep it in
  my catalog" and "take the catalog's version" with Undo - is M5b's,
  Frontend's, branching from this commit.
  Its first review (25) found that two writers at the very same moment
  could still lose one's entry, or meet a bare error: now one writer at a
  time holds the operating system's lock, each writes a file of its own,
  and what cannot go ahead is said, nothing written - two processes are
  measured keeping at once. A rename to a blank name, a catalog holding text
  that is not UTF-8 or nested beyond reading, are refused by name, and a
  study naming a material still opens on its copy. A body's matter changes
  only through doors - a mixture of its own (`Region.set_matter`, which the
  body panel and the drafter use), a material of the study's table
  (`name_material`), a material put in the table (`put_material`) - so a
  fill is never lost to a name, and M5b's window calls them without
  knowing the fields. With it, a saved run's numbers are held to one rule
  (review 24). Its second review (26) found a repeat put on a body named by
  a material leaving each instance a mixture of its own: each instance now
  names what its body named, or carries its refusal. **Done: b7672ee, its
  resolutions d2d2bd2 and d525041; review closed 15 October.**
- **The materials window (M5b, Frontend's; 15-16 October).** A part is named
  first, and what fills it comes from the person's catalog, the library, or
  is defined by the person and kept in the catalog for every study - drawn
  with its bar, its lit periodic table and its numbers, each number's tier
  beside it. The window changes a study only through the backend's doors,
  and what the real window showed at its own size was driven, mended and
  driven again. Its first review (27) held; its known edges were resolved
  in a second commit: a pick brings its card into view, a body whose
  catalog copy differs is marked in the list and opens where that is said,
  a catalog changed elsewhere is said rather than overwritten, and Undo
  goes back through a backend door that says again what reading refused.
  **Done: merged f9ec13f; review-1 resolution 0c96995 (the door) and
  bb40e9a; review closed 16 October.** Known edge, not mended (Gate's
  ruling 16): the list's "differs" mark is drawn when the list is
  refreshed, so a catalog changed by another window while this one stands
  open is marked at the next refresh; the panel says it when the body is
  selected.
- **The network scale: a loop that circulates because one leg is hot, from a
  model nobody here wrote (M3, 16 October).** The loop is a Modelica.Fluid
  model exported by OpenModelica as an FMI 2.0 Model Exchange FMU, adopted
  through FMPy as a domain of its own (`flow_network.fmu`): its 40 states are
  the model's, stepped by the app's integrator, so a rejected step is taken
  back as any state is - measured to re-take within 1.3e-13 of never having
  been taken. Its heater power comes from another domain of the study (a heat
  load ramping 0 to 100 W), and on the steady stretch the flow is the
  circulation rate that buoyancy against the library's own laminar friction
  gives, to 6.5e-6. What could not be adopted is refused by name: a
  co-simulation FMU (none exported here can restore its state), an FMU with
  events, whatever it declares - the block handles no events, so a valve that
  closes or a heater that trips would never switch (review 29 found an FMU
  declaring its state admitted and its heater never tripped); event handling
  is a build of its own with its own sealed check, not in 7b. So the IF97
  water case, whose medium carries phase variables, is refused rather than
  forced (the reach limit's first real case) - and so is one whose
  derivative depends on its history, as the loop's own first export did until
  its steady mass dynamics were chosen by measurement. FMPy lives in the
  engines' environment; the app reaches it through a worker that lives for a
  run and no longer, held equal to the in-process path. **Done: 472cfa5 and
  1ec3f3e; review-1 resolution 6b7877d and ee569dc; review closed 17
  October.**
- **The close's debts (M6, 17 October; Gate's rulings 24-29).** What the plan
  and Gate's conditions still owed after the milestones, each measured or
  decided, every measured condition sealed before its run
  (`C:/dev/stage7b_measurements/m6/`):
  - C5, the OpenFOAM cell reader measured late: in M2's entry above.
  - Plan 2(d), `series_for` as a keyed lookup: counted by a rule sealed
    first, compile only, over 53 study files - no (quantity, body) that two
    producers answer, 0 of 119 goal questions and 0 of 899 recorded. M2
    needed none: its two participants are one engine use. Carried to stage
    8 by name.
  - Section 9, `g4volmesh.extremes` (ruling 28): it stays a log note in the
    CalculiX worker (`g4native.py:2959`). 7b touched that adapter only on its
    record side (M1a's body reads), never the worker's field path, so "when
    this stage touches that bridge" never came due. The fold into
    `g4meshfield.extreme` is named for the first stage-8 commit that touches
    `solve_meshfem`. On a tie the note will then name the first node by
    mesh order and the tie's box, where today it names the last tag;
    `extremes` and test_volmesh's two tests go then, in the open.
  - C9 measured (M6, 17 October; Gate's ruling 29): the tier and the
    scenarios ran side by side on 8d65ff3, 37 of 37 rows and all 22
    scenarios identical to the serial reference; from the next hard line
    either form is valid, timed rows from a run alone; the one visible
    window was the desktop screenlock, named, not the run's.
  - The sweep and its self-test grew at M3's row: the sweep from about 7
    to 16 minutes, its self-test from 31-46 to 94-101 minutes, with the same
    56 caught, in one step at the commit that added
    `examples/engines/natural_loop_study.json`. A hypothesis, not measured:
    that row runs its 4000 s study through the FMU worker, one call per
    derivative, in several columns, and the self-test pays for it again for
    each planted breakage. Measuring the row alone is stage 8's, if the wait
    matters.
  - The three questions placed at the stage's start are each closed where
    they were placed, above (ruling 25).
  - What 7b hands on, by name: HANDOFF's gaps 18, 19, 21, 22, 23, 24 and 25
    (open); FMU event handling (ruling 22: a build of its own); per_step
    windows for a fixed-step study (stage 8's plan question); M5b's
    "differs" mark drawn at a list refresh (ruling 16); the census of every
    worker runtime's NumPy (moot while Way 2 stays out); the parent's own
    meshes and pickled ones checked whole (M1b); the million-point check's
    bimodal timing, still unexplained.
  - Dropped by measurement: MOOSE (FMI held, M3). Evaluated and used by no
    domain: CoolProp (`properties/README.md`).
  - For Casper (Gate carries): study 29 is NOT shipped - whether M2's
    `cht_study.json` or M3's `natural_loop_study.json` becomes shipped study
    29 waits on his answer; g4fem as the CHT solid and the check's k = 5 /
    k = 20 runs are undone pending it too; and the window's "Network model
    (FMU)" door.

### Stage 8 — The flagship scenario

One scenario carried to full depth is worth more than the other twenty-six put
together. The old roadmap named the right one and never built it: **an
irradiated component with cooling, chemistry and mechanical response.** A fuel
pin, or a first-wall tile.

OpenMC for transport and depletion; the finite-element backend for temperature
in 3-D; CalculiX for thermomechanics; a coolant channel, computed by whichever
of stage 7b's two scales the scenario needs and not by a stated film
coefficient; all on one clock, with the conservation ledger closing across
every interface. It grows out of stage 5c's study rather than beside it.

**Choose stage 9's experiment before fixing this scenario** *(added 19
September 2026)*. A flagship built first and validated afterwards gets compared
with whatever data happens to exist, at conditions it was not built for. Which
measured dataset this scenario will be plotted against, and that we can obtain
it, is settled first, and the scenario is built to its geometry and conditions.

**The experiment chosen, and with it the flagship** *(17 October 2026; stage
8's plan and Gate's answer, condition C8; Casper may overturn it)*: **the
KRUSTY heat-pipe microreactor's warm-critical experiments** (NCERC, 2017-18),
the heat-pipe microreactor named at stage 6's audit. A UMo core cooled by
sodium heat pipes in a BeO reflector; reactivity is set by lifting the radial
reflector; in the 15-cent "free run" a measured insertion is made and nothing
is moved after it, and the fission power and the fuel's thermocouples are
recorded as the fuel heats, expands and turns the power over. Its two papers
were obtained on 17 October 2026, open access: Poston, Gibson, McClure and
Sanchez, "Results of the KRUSTY Warm Critical Experiments", Nucl. Technol. 206
(2020), doi 10.1080/00295450.2020.1727287 (the measured data); and Poston,
Gibson, Godfroy and McClure, "KRUSTY Reactor Design", same issue, doi
10.1080/00295450.2020.1725382 (the geometry, and the design's own feedback
calculation). The design paper puts fuel heating at about 95 % of the net
feedback, and thermal expansion at about 90 % of that, so the piece this stage
opens with is the experiment's main physics. The ICSBEP evaluation
HEU-MET-FAST-101 (NEA) would replace this stage's assumptions list with its
own; it is optional, and Casper's to reach.

What this flagship does not exercise, said plainly: **no coolant channel** -
the warm criticals lose their heat passively, and the heat-pipe loop (7b's
network scale) is named for the nuclear system test *(29 November 2026, on
Casper's word: it was stage 9's M3, in a boundary form, and its loop form is
stage 9b)*; **no chemistry and no
depletion** - they stay with study 28 and the breadth track. A fuel pin against
FUMEX was considered and set aside, for the access its data needs and because
its main feedback is not the displacement piece. The "Done when" below is
unchanged.

How it grows out of stage 5c's study: it reuses study 28's OpenMC carry - each
cell's temperature from a mesh field by volume, the two-way loop of OpenMC with
the finite-element backend - and PointKinetics fed by OpenMC's own
coefficients, as the criticality check does. What it replaces is the fixed
transport geometry: pin_loop's model "does not expand as it heats". Here the
transport geometry is described from the app's own and follows the
displacement. Its milestones: M0 the model-beam refusal and the baselines; M1
the geometry following the displacement; M2 the KRUSTY core from the open
papers, untuned; M3 the 15-cent free run on one clock. The comparison against
the measured curves is stage 9's opening, run on the parameters frozen at
stage 8's close. *(1 November 2026: stage 9 opened with M1, a live OpenMC
on the clock, on Casper's answer of 25 October; the comparison is its M2.)*

**The transport geometry follows a displacement field** *(moved here from
stage 6's sixth bullet on 20 September 2026, and this stage opens with it)*.
Stage 6 records the relationship between a body's two descriptions - the
volumes agree, or by how much they do not. That relationship has to survive
the body *changing*: a displacement field from a mechanics solve - thermal
expansion - moves the mesh, and the transport model must follow it, at first
as each region's dimensions and density changed together so that its mass is
kept, and checked. No stage carried this before; in a small fast core it is
most of the reactivity feedback, so this stage and any reactor study after it
stand on it. It sits here because its only consumer is this scenario, because
it needs the OpenMC case to become parametric, and because the experiment
chosen below decides what has to move.

Stage 6b's milestone 3b hands one thing to that work: **a placed body under a
transport engine waits for it.** A body is meshed and solved where its `pos`
and `rotation` put it, but a transport connection's cells are wherever its
model file puts them and nothing tells that file where the app placed the
body - so an OpenMC connection refuses a body whose absolute placement is not
the identity, by name, rather than carrying a field between two geometries
that do not overlap. It is refused until the transport geometry is described
from the app's own, which is this stage's own question and what DAGMC, measured
in 6b and not adopted, would answer.

This is also the first time the app's two halves meet. Today: zero of 27 studies
use an engine, and one of 14 engine examples uses a domain.

> **Done when** a single study file drives three external solvers *and* the
> internal domains simultaneously, and its result is a field you can probe.

- **A study's source is its engine use's (M0, 17 October; Gate's ruling 25,
  C1).** The compile refuses a model's beam that is on, by name: it acts only
  in the spatial page's model, which a study's compile never calls, so a study
  with one ran without it in silence. None of the 53 shipped studies (86 JSON
  files under studies/ and examples/, the other 33 engine connections) turns
  one on. M0's line, on a clean export of its tree, gave stage 8's baselines.
- **The transport geometry follows a displacement field (M1, 17 October;
  Gate's ruling 3, M1-1 to M1-12).** In three pieces, each failing first and
  each measured against a statement sealed before its run
  (`C:\dev\stage8_measurements\m1\`):
  - **M1a.** CalculiX's displacement as three components
    (`displacement_vector`, its magnitude still `displacement` for every
    reader it had - one answer, two readers, equal at every node). A free
    thermal expansion of a body the app meshes itself: meshfem's CalculiX
    deck gains the elastic and expansion cards and the solved temperature,
    and the body is held against rigid motion only, at three nodes chosen so
    a uniform dilatation meets every hold. Its constants are stated on the
    connection as the conductivity is (no engine reads a material property
    of a body). On an app sphere at a uniform rise: the closed form
    u = alpha dT (x - x_A) at all 1,222 nodes, to 8.3e-7 of the largest -
    the .frd's own six digits. The small-strain number there 0.025.
  - **M1b.** The OpenMC model built from the app's own bodies by CSG
    (`g4openmc_app`), a connection's `"geometry": "app"`: placed bodies are
    followed, turned ones, parts and meshes refused by name, and a nuclide
    the library lacks refused before anything runs. Godiva built from an app
    sphere is the hand-written model's k to every digit (0.999435 +/-
    0.000465 both); OpenMC's own volume of the built cell agrees with the
    sphere's (-0.051 %). Until review 33 (M2-0), a child in a hollow mother's
    bore was held by its own cell and the void, and a child sticking out of
    its mother was built whole: a body's cell is cut by every body below it
    and the void by every body now, and a child leaving its mother is
    refused by name.
  - **M1c.** The dimensions follow the displacement (`g4follow`): face pairs'
    mean displacement for half-lengths, the radial change fitted with the
    rigid translation for radii; the centre not followed in M1; density =
    mass / followed volume, the mass kept. Godiva expanded freely by 1 %
    under CalculiX: its radius followed to 3.3e-7 of the change, its density
    to 1e-8, and OpenMC's k on the followed sphere is the k of the sphere
    written out at the closed-form dimensions (0.983339 both), while the
    unexpanded sphere's k (0.999435) stands 26.9 sigma apart - the negative
    control. Found on the way: taking the body's mean displacement as its
    translation was 1.8e-3 short, because a gmsh sphere's nodes crowd to one
    side - the translation is fitted out now. Carried to M2 by name: the
    face mean's approximation on KRUSTY's non-uniform field, measured as a
    number.
- **KRUSTY from the open papers, untuned (M2, 18-19 October; Gate's
  GATE_M2_ANSWER_8, M2-1 to M2-16).** The core built from three open papers
  and the documents they name (on Casper's grant): 49 bodies, nineteen
  numbered assumptions (`examples/engines/krusty/PROVENANCE.md`), no number
  from memory, nothing tuned. Every k ran under a statement sealed before its
  first run (`C:\dev\stage8_measurements\m2\`). Every comparison with the
  authors' own calculations is two calculations compared, never validation;
  cents are under our own IFP beta_eff, 0.006835 +/- 0.000098.
  - **S1.** The platen closed (14 in): k 1.025669 +/- 0.000225 with BeO's
    S(alpha,beta), 1.024456 +/- 0.000213 with free gas - the difference
    +0.001213 +/- 0.000310, within the sealed free-gas bound 0.001833.
  - **S2.** k against platen height: our model crosses 1 at 11.924 in, beside
    Fig. 8's 11.892 - the height at which our untuned model crosses 1, not a
    measurement. Within 2u of Fig. 8 from 6 in up, beyond it at 0-4 in (ours
    lower; assumption 12, no surroundings). Generation time 5.017e-6 s.
  - **S2b.** Against measured critical configurations (Grove et al. 2020,
    Table II rows 1, 2 and 40, +/- 1 cent), the shim pan at the twelve-inch
    mark: +27.4 +/- 3.6, +26.3 +/- 3.4 and -21.1 +/- 3.3 cents, the measured
    slope reproduced (0.26u); on the platen +152, +174, +12 cents, the slope
    missed (4.7u). No document places the shim pan, and fitting k would be
    tuning.
  - **S3, S3b.** Eighteen assumptions bounded by what a document says of
    them: twelve resolved (the largest the B4C stack, -545 cents, and BeO's
    density, +208), six below our sigma. One against its expectation: the
    sodium at 0.055 moves k up (+23.9 +/- 4.7 cents), so it bounds the
    one-pool convention.
  - **S4.** The fuel's feedback at 1093 K, the expansion followed by
    `g4follow` at each uniform temperature to the closed form (largest
    relative 2e-8): -123.9 +/- 4.6 cents with the pipes fixed and -137.8 +/-
    4.9 with them following, beside Table II's -148.1 (MCNP). Fig. 10 within
    2u at all four temperatures; the expansion carries 0.93 +/- 0.05 of it.
    The pipes' part, -14.0 +/- 4.4 cents, is over the sealed threshold, so a
    code rule follows, as a later piece. The small-strain number has the
    rigid motion removed now (`g4follow.small_strain`, M2-7).
  - **The builder** (`g4openmc_app`), each piece failing first on its parent:
    the transport helper reads each nuclide where the xml says; the
    temperature method stated and a temperature the library cannot serve
    refused; an element's nuclides and fractions recorded; beta_eff and the
    generation time by OpenMC's IFP; a solid tube cut out of a tube; S(alpha,
    beta) per body; void bodies; overlapping bodies in one mother refused by
    name. Its negative control found two hairline S3 models (2-3e-7 cm); their
    k's stand, with the clamp-bore fix.
  - **M2-14, the example.** `examples/engines/krusty_study.json` is h14, byte
    for byte. Run the way the app runs a saved study, it found two defects
    LATENT IN MAIN, each fixed failing first:
    - the bodies an engine did not answer for were handed to OpenMC at the
      builder's 1 g/cm3 stand-in density, since M1b (af48690): route 1's k
      0.72173 with forty bodies stood in;
    - a use's `where` was ignored by the compile for four bridges (Analytic,
      Table, Command, Geant4), since the initial commit (28049d6): an
      analytic use for Core put its 7 W on Shell.
    Two smaller faults were mended on the way: a stated density handed back
    an ulp off (seventeen of forty-one bodies), and an empty `where` read as
    no body by the resolver and as every body by the compile, now refused in
    words. Route 1 FAILED, route 2 FAILED, and route 3 FAILED on its line 4
    alone (k as a double). M2-14f shows why: OpenMC 0.16.0 at 32 threads,
    given S1's own model.xml twice more, does not reproduce its own k as a
    double (all within 1.0e-13 relative). Route 3's model.xml is S1's to the
    byte. THE RULE: no seal says "equal as doubles" for an OpenMC k at 32
    threads - the printed digits, or a bound stated before the run.
  - **A gap of M2's own.** M2-14's three test files (`test_krusty_example`,
    `test_engine_where`, `test_stated_density`) were not run_all groups at
    a3b5d17, so the first whole line (out_a3b5d17) ran them only by hand.
    They are registered now, with a self-check that every `tests/test_*.py`
    is a group (`test_run_all_groups`), and the whole line on that tip ran
    them.
  - **For Casper:** whether `krusty_study.json` ships.
  - **Carried by name:**
    - the pipes-follow rule;
    - the generator's summary print constant (17.34);
    - the 'thirteen' test name, and the fifth hard-coded count in
      test_model_beam;
    - a mother and its child (the app asks for the touching face);
    - CommandAdapter is opaque;
    - HEAT_INCLUDES_DOSE, traced, not measured;
    - the solver settings read by `spec.solver.update` share review 31's
      AH3 flaw;
    - the shim pan's place;
    - M1c's face mean on a non-uniform field. S4's fields were uniform, so it
      is still not measured.
    - g4fmu's finalizer joins the pump thread it runs on (`Worker._release`,
      7b code since ee569dc): the fmu group passes and prints an ignored
      "cannot join current thread"; seen in 2 of 5 run_all logs; read, not
      measured.
    - a builder used outside a study's compile accepts a child crossing its
      mother's bore wall: `g4openmc_app.within` checks the mother's outer
      surface only (review 34; the compile's cut refuses it by name, so no
      study reaches the builder with it);
    - a cutter that moves: the live copy's cut is the one computed at sync,
      while the builder cuts by `geometry_at(t)`; no shipped study moves a
      cutter (review 35). Named for whoever first moves one, with a
      measurement then.

- **The 15-cent free run on one clock (M3, 19-24 October; Gate's
  GATE_M3_LINE_ANSWER_8, M3-0 to M3-7).** One study file,
  `examples/engines/krusty_free_run_study.json`, runs KRUSTY's free run for 60
  minutes of model time: the paper's 15.7 cents inserted as a step from a
  balanced start at 1 W, nothing moved after it. Every piece failed first on
  its parent and every run ran under a statement sealed before it
  (`C:\dev\stage8_measurements\m3\`). Nothing was read off Figs. 6, 7 or 9.
  - **M3-0.** OpenMC on the clock - a full eigenvalue every macro step - was
    measured before it was chosen, and is out: over the sealed 8 hours for the
    run. OpenMC therefore answers before the run, by files.
  - **M3-1.** PointKinetics reads OpenMC's own kinetics as coefficients: six
    delayed groups or refused by name, the start rebalanced on the handed
    constants after the first exchange. Godiva's inhour period is the inhour
    root (tier row `openmc_kinetics_groups`).
  - **M3-2.** The feedback is OpenMC's sensitivities on h14 - per unit change
    of each followed dimension and per kelvin - summed linearly; the sum
    reproduces S4's direct k at all four temperatures within 2u. Shipped as a
    stated input by path and sha256.
  - **M3-3, M3-4.** g4fem steps the heat transiently - one backward-Euler step
    a macro step, the nodal temperatures carried - with INL's c and k tables,
    and the passive loss is a film stated by the paper's ~30 W at 473 K
    (bounded by 0 and 60 W). The film the CalculiX deck never wrote is written
    now. Found by measuring: CalculiX's tetrahedral heat step lumps capacity
    and film at one point each; the cross-check compares g4fem built the same
    way (tier row `meshfem_transient`).
  - **M3-5.** CalculiX's free expansion every second step, followed by
    `g4follow` into the feedback's dimensions with the mass kept, on ONE mesh
    of the fuel with its eight slots cut, its fingerprint stamped on every
    call (tier row `follow_cut_fuel`).
  - **M3-6.** PointKinetics hands the fission power as heat through OpenMC's
    heating shape on the fuel mesh, precomputed and fingerprinted; the ledger
    - in = stored + lost - is closed by the worker and read again by the
    check; the compile refuses three start temperatures that differ. Found on
    the way, each mended failing first: the published reactivity read the
    start's inputs while the dynamics read the engine's (F5), a compiled
    study's Doppler read the start temperature (F6), a carried state was
    re-bound (F7), the request's density in g/cm3 was read as kg/m3 (F8), and
    five guards were fed by no hand run (G1-G5). The tier row
    `one_clock_cut_fuel` runs the whole chain for 12 s.
  - **M3-7, the run.** Run 0 gave KRUSTY's own six beta_i and lambda_i and the
    generation time (OpenMC on h14 by IFP; the sum 0.0068346 against S2's
    0.006835), shipped as `krusty/kinetics_groups.json`. R01, the run of
    record: the peak 4,331.72 W at 460 s, the fuel's maximum 547.35 K, the mid
    probe 273.02 C, the period at 60 s 46.83 s against the inhour root's 47.31
    s - beside the paper's words (~3.75 kW, ~220 C, ~50 s): the peak 15.5 %
    above, the mid probe 53 C above, the period 6 % under. Untuned; stage 9
    compares. Sixteen bounds, each R01 but one thing, peak against R01's: the
    expansion coefficient's two ends -6.78 / +2.78 %, the insertion in our own
    beta +11.70 %, expanding every call -3.00 %, c +/-2.24 %, half the step
    -1.61 %, the loss +/-0.24 %, the conductivity +/-0.01 %, the uniform shape
    -0.19 % (the fuel's maximum -5.44 K), P0 a pure time shift, T0 +/-5 K
    +/-0.18 % (the temperatures a near-pure shift). M1c's carry is measured:
    the face mean's largest departure over the run is 2.78 times the followed
    change, at rmin. Every run's clock arithmetic judged - the wire, the one
    start, the stamp, the ledger at every call, the reactivity, the kinetics
    in force, the worker's code - FAIL 0 in all seventeen.
  - **Found by running it:** the free run's driver keeps about 28 MB a call
    and 8 GB more at its end (24 GB each at 720 calls); two runs at once need
    about 50 GB of commit. Not mended here - stage 9's first run of record
    waits on it.
    *(1 November 2026: mended at M1-1, `14f5635`; ROADMAP "Stage 9", M1.)*
    And a long run inside a Claude Code session needs that
    session's memory-pressure reaper off: two attempts of one pair were stopped
    by it (said in `M3_REPORT.md`, not among the records).
  - **Review 37 (round 1).** The saved run's transient samples are one
    step early: a per_step answer is recorded at its step's start, and the
    transient engine answers its state at the step's end, so the sample at
    t is the state at t + dt - R01's mid probe peaks at 910 s in the saved
    run and at 915 s in the record, whose reader reads each call at its
    end. The saved run says so now; recording at the step's end, or
    comparing by the calls' times, is stage 9's decision before its first
    run of record. Mended failing first, each refused by name: a feedback
    block naming no body of the study, one body's loss on several bodies,
    the delayed constants out of their ranges, a loss face listed twice, a
    negative shape fraction. The kinetics table's bytes are pinned by a
    test.
  - **For Casper:** whether `krusty_free_run_study.json` ships; the kept
    call folders (QE); the pagefile's reset.
  - **Carried by name** (the whole list in `M3_REPORT.md`):
    - the driver's memory, above - stage 9's first run waits on it;
      *(1 November 2026: mended at M1-1, `14f5635`; ROADMAP "Stage 9", M1.)*
    - CalculiX's tetrahedral heat step lumps capacity and film at one point;
      the request's density is g/cm3 (a static check still hands 7850.0,
      unread);
    - an interface silences an overlap (M3-5), measured, not raised;
    - KRUSTY's sixteen pools and vapours and two MLIs are refused by the
      compiled study;
    - the refusal admits an interface's name that a primitive's mesh never
      has (wider than the mesh, never silent);
    - a conduction or contact domain on the MLI, beside an engine solving the
      fuel, would open a second path (a guard named, not built);
    - G1-G5's lesson: run test_go_back, test_native_engines, test_repeat,
      test_model_beam and test_engine_reads on every commit that adds a
      raise, a produced quantity, a by-body read, a shipped JSON or a body
      read. CL1's lesson, from the close line: a new engine example moves two
      more counts (test_coupled_study, test_seeded_defaults), found only by a
      whole run_all. CL2's, from the close line again on the mended tip: review
      37's AK5(1) added three raises that its pair did not list in test_go_back
      - the lesson above, not run on the pairs;
    - preCICE's linear-cell map is not bit-reproducible at the boundary; the
      shape is the repeat's;
    - the schedule's output_every is read by no code of the run;
      g4mapping.available() says True when a backend was set;
    - the one_clock row's check pins its own T0 since the shipped file moved
      (its record of record unchanged);
    - the transient samples' time, above - stage 9 decides how it records
      them;
    - the kinetics table's use takes no sha256, while the block and the
      shape do, and the saved run keeps neither the table's hash nor its
      groups (its bytes pinned by a test; the door is stage 9's);
    - `follow` is not in the one rule for a name: a misspelt body is refused
      late, at PointKinetics' first read, or not followed where nothing
      reads it; a carried state that lost its temperatures restarts from
      the uniform start;
    - M2's carries, unchanged, but M1c's face mean, which is measured now.

**Stage 8's "Done when" - Casper's answer** *(25 October 2026)*.
Met (Gate's audit on 0b8d097, GATE_AUDIT_8.md): a single study file; the internal domains
(PointKinetics, the ledger); a result that is a field you can probe (every
sample's mesh field saved, probed at the thermocouples' places); the ledger
closed to a bound set before the run. **Not met as written: "three external
solvers ... simultaneously".** On the clock run CalculiX and the
finite-element backend; OpenMC answers before the run, by three files - the
kinetics table, the heating shape and the feedback block. OpenMC on the clock
was measured out (M3-0): one eigenvalue at a 5 s step, to 1 cent, costs
2,587.8 s (1.170 s an inactive batch, 1.407 s an active one), so the run's 720
steps take 517.57 h against 8 h. **Casper's answer: stage 8 closes so, OpenMC
answering by files.** Carrying it live now would need new coupling code, and
reopen the stage's loop of fixes, review and close line. **A live OpenMC on
the clock is stage 9's first named milestone**, its cost probed first. After
the probe it chooses between two reduced forms: OpenMC live for the heating
shape every ~60 s of model time, about 60 calls at about 200 s each, with
reactivity still on the sensitivities; or live check points, k at about six
times in the run, to 1 cent (about 43 min each), against the sensitivities'
prediction.

| | Measured |
|---|---|
| The run of record (R01) | peak 4,331.72 W at 460 s; the fuel's maximum 547.35 K at 930 s; the mid probe 273.02 C; the period at 60 s 46.83 s (the inhour root's 47.31 s) |
| The bounds (peak against R01's) | alpha +2.78 / -6.78 %; the insertion in our beta +11.70 %; expanding every call -3.00 %; c +/-2.24 %; dt/2 -1.61 %; the loss +/-0.24 %; the uniform shape -0.19 % (fuel max -5.44 K); P0 a time shift (+/-110 s); the conductivity +/-0.01 %; T0 +/-5 K +/-0.18 % |
| The clock's arithmetic | R01 2,176 judged, FAIL 0; each bound 1,455 (R11 2,895), FAIL 0 |
| Suites | the close line on b2d529c: scenarios 22 / 153, the tier 47 / 47, studies 27 / 28 (28's last digits, OpenMC at 32 threads), domains 21 / 21, the sweep 0 of 1,108 checks not `same`, the three rows direct; and run_all on a7345bb 112 / 112 (the guards rerun after CL1's mend). The close line again on cbc568f (review 37's mends): the same, but run_all's go_back (CL2, mended in 8d62599); and run_all on 8d62599 112 / 112 (the guards rerun after CL2's mend) |
| Indicators | unmoved: 2,502 unknowns solved (study 28; 41 the old way) and 1 of 28 shipped studies with an external solver (`tests/indicators.py` at a7345bb, byte-equal to its output at b2d529c). Engine examples that also use an internal domain: **3 of 27** - `pellet_study.json`, `slab_too_hot_study.json` and the free run (stage 8 opened at 2 of 25, `pellet_study.json` and `slab_too_hot_study.json`, at a237812~1 - 2 of 26 at 9e6875a; M3 added the free run). Counted by a non-empty "domains" list, whether or not the file names an engine: 6 of 27. The set is `examples/engines/*study*.json`, the 27 `test_coupled_study` counts; both engine-example figures by `C:\dev\stage8_measurements\m3\docs\count_engine_examples.py`, a measurement script outside the tree, run at a7345bb |

Corrections to the plan, found by doing it:
- OpenMC per step was the plan's first route and is out by measure; the
  sensitivities replaced it.
- The FE heat was steady only; CalculiX's transient heat lumps capacity and
  film at one point, so the cross-check builds g4fem that way.
- The slots are cut in the one mesh both solvers share; my "latent mesher
  finding" was wrong (the touching rule refuses it).
- OpenMC's heating shape through preCICE is not bit-reproducible at the
  boundary; the shape of record is the repeat compared.
- The driver's memory and the session's reaper, above.

What it does not do: no coolant channel; no chemistry and no depletion; no
decay heat (below the handbook's ~7 % of the peak, said); no comparison with
the measured curves - stage 9 opens on these parameters, frozen here.
*(1 November 2026: stage 9 opened with M1, a live OpenMC on the clock, on
Casper's answer of 25 October; the comparison is its M2.)*

### Stage 9 — Validation against measured data *(done 29 November 2026, on Casper's word)*

Verification is saturated; validation is at zero. The old roadmap called this
"a data problem", which is true and also solvable — the data is public.

IAEA FUMEX and CRP fuel-performance benchmarks; OECD/NEA thermal-hydraulic
benchmarks; ICSBEP (Godiva is already in `check_openmc_criticality.py`); NIST
thermophysical property data; the Sandia validation challenge problems. Pick the
one that matches stage 8 and report against it in ASME V&V 20 language, with the
four error sources kept apart the way `g4qualify` already keeps them.

**The dataset, chosen at stage 8's plan** *(17 October 2026, condition C8)*:
KRUSTY's warm criticals (Poston et al. 2020, doi 10.1080/00295450.2020.1727287,
open access) - the 15-cent free run's fission power, the normalised neutron
detector's reading, and its fuel thermocouples against time, then the 30-cent
and 60-cent runs. The paper's own caveats go into the validation uncertainty,
not into a fit: the thermocouples lag, and in the 15-cent run only one was
well bonded; the experiment "was not specifically designed to be a highly
precise benchmarking experiment"; and the power axis is normalised by an
adiabatic-heatup argument, which is re-derived here from the model's own heat
capacity. First, stage 8's answer: a live OpenMC on the clock, its cost probed
first (Stage 8's Done when, Casper's answer); then the comparison. **The
comparison** (stage 8's M4 as planned):
the figures digitised with a stated digitising uncertainty into a measurement
file outside the tree, and the model run on the parameters frozen at stage
8's close hash, so nothing is tuned to the curve. The heat-pipe loop for the
nuclear system test was this stage's M3, in a boundary form, and its loop
form is stage 9b *(29 November 2026, on Casper's word)*.

- **A live OpenMC on the clock (M1, 25 October - 1 November; Gate's ruling
  on the probe, GATE_M1_0_RULING_9.md; closed on Casper's word, 1
  November).** Stage 8's "simultaneously", as this stage defines it (taken
  26 October, `EXTERNAL_REVIEW_26OCT_GATE_NOTES.md`): "simultaneously =
  OpenMC's live heating shape on the clock (Form 1), with the live k checks
  as its validation (Form 2)". Each piece's code failed first on its parent
  (its re-seals, reader and tests-only mends aside), and the runs of record
  ran under statements sealed before them
  (`C:\dev\stage9_measurements\m1\`). Nothing was tuned.
  - **M1-0, the cost probe** (no code). OpenMC alone on the frozen h14 state,
    restarted from a source: Form 1, the heating shape, 166.1 s a call (60
    calls, 2.77 h); Form 2, k to 1 cent, 1,236.7 s = 20.6 min a point (6
    points, 2.06 h) - on 25 October's machine, which ran M3-0's own input at
    0.58 / 0.50 of its batch times; plans budget at M3-0's rates.
  - **M1-1, the driver's memory** (`bd83021` to `3f1de46`; the mend
    `14f5635`): a run keeps one mesh, not one a sample - 0.604 MiB a call
    at R01's mesh and +11.7 MiB at the end, where it kept about 28 MB a call
    and about 8 GB at the end.
  - **M1-2, OpenMC as an engine every N steps** (`c8ccb51` to `6346526`):
    called at its use's cadence and holding its answer between; restarted
    from the last call's source by content-addressed banks; its cells take
    the followed dimensions with the mass kept; a lagged wire said as
    lagged; the live heating shape - its number from the model, its shape
    from one engine's mesh, built over the body's own cell each call. The
    tier row `openmc_live_cut_fuel` (`dcb4d3a`). Found on the way: M1-F4 and
    M1-F5, each failing first; M1-F1, M1-F2 and M1-F6 in one commit each (a
    reader guard, a tests-only stand-in, a test's door).
  - **M1-3, the k check points** (`cbad0b4` to `b5177b6`): a per_step engine
    called at named times; `k_live` its own quantity, read by nothing; the
    check's rule - the feedback block at the handed state, rho_live against
    it, k_0 against S4 first; a seed per call; each call's source
    convergence by the entropy on a stated mesh.
  - **M1-4, the run of record** (`897dfaf` to `4228c1d`): the free run's
    LIVE variant and its reader, R01 untouched; the run in segments, each
    resumed from the last and stitched into the one run. **The first run of
    record found K9 beyond its bound** at calls 3 to 7 - at call 6 (t 900
    s) a miss of -94.98 pcm against 33.63 (`m1_4\rec\LIVE_reader.txt`).
  - **M1-5, the cause and the mend** (`045bcd7`): `g4compile._live_snapshots`
    copied each region shallowly, so a moved body's live volume subtracted
    the start's cut - the live cut never moved, and the transport mass fell
    (the fuel x 0.99774 at call 6). A moved body is handed its cell's volume
    at the geometry it is handed. The mend's effect was predicted and sealed
    before the new run (`m1_5\step4\M1_4_ADDENDUM_A1.md` 79304d5e,
    `ADDENDUM_ARITH.txt` 4a5b8169): the shrink of call 6's miss
    S6 = +87.4 +/- 15.0 pcm.
  - **The run of record** (`m1_5\step4\rec\`, code `045bcd7`, its export
    e5be0d4d): whole in 6 segments of 600 s, 1,892 ok and 0 FAIL in its
    reader. Segment 5 was lost once, to an outside memory fall (the run's
    trip at 22:07 on 28 October); the run resumed from segment 4's record on
    Gate's word, with the 14 h clock restated for the resume sitting. K9
    holds at all six points: misses +4.608, +4.851, +13.37, +13.99, +1.846
    and +0.1457 pcm against bounds of 26.58 to 33.81. S6 = +96.826 pcm, case
    (a): inside the predicted band, the branch "as predicted". The transport
    mass is conserved at all seven k calls; call 1's model is M1-4's byte
    for byte. Nothing is claimed bit-equal between the runs; the remainder
    E = +10.3 +/- 8.5 pcm is carried, unresolved; the six misses share one
    sign and one k_0 - said, not judged. Beside R01: the peak 4,331.74 W at
    460 s (R01's 4,331.72 W), the fuel's maximum 547.23 K at 935 s (R01's
    547.35 K at 930 s), the mid probe 272.86 C (R01's 273.02 C), the period
    at 60 s 46.83 s (R01's 46.83 s).
  - **The record set:** `RUN_RECORD.txt` 960c319c79df979b, its reader
    `LIVE_reader.txt` af3154d2aed59dc6, the addendum 79304d5e, and the three
    post-run checks `W4_MASS` 13463238, `W4_MODEL1` 9c628054 and `W4_S6`
    f27c3bdc; Gate's close note `m1_5\GATE_M1_CLOSE_MSG.txt`.
  - **Carried by name:** S-c - `tests/run_engines.run_script` keeps one
    summary line, so it drops the judged lines of a check that ends
    "RESULT: PASS"; the heat-pipe holes keep r 0.635 cm and fixed centres;
    the reader does not judge density x volume against the mass (W4's mass
    check does, outside it); segment 5's 78 orphan call folders and 6 banks,
    on disk and read by nothing; M1-F3 - with Cantera present,
    `CanteraKinetics.claim` raises a SystemError that refuses reopen_sweep's
    `+goal` row for `cantera_study.json`, a stage 9 defect with its own
    pair, after M1.
- **The comparison (M2; closed on Casper's word, 17 November 2026; Gate's
  close record `GATE_M2_CLOSE_RECORD_v3.txt` 36b455c1).** One scenario,
  KRUSTY's 15-cent free run. S, the model's answer, is M1's run of record,
  not rerun. D, the experiment's data, is Figs. 6, 7 and 9 of Poston et al.
  (2020) - the detector current, the power and the thermocouples - read off
  the images by our own digitiser, every read value with its u (some power
  points have none). E = S - D is set against 2 u_val (u_val from u_num,
  u_input and u_D); a yes or a no is a statement about the model's form,
  never a pass or a fail. The 8 November read ran under the second seal
  (v5); the third seal (`M2_STATEMENT_v6.md` 6701452d, `M2_SEAL_3.sha256`
  5ecbd116, 150 lines) was made after that read was seen and before the
  second read (17 November) ran. The record is outside the tree, in
  `C:\dev\stage9_measurements\m2`.
  - **The table** (the second read, `krusty_warm_r2\`, with its addendum's
    terms; E against 2 u_val). Rule A is the paper's clock as written (the
    lift at the paper's -4 min is the model's t = 0). The peak's time on
    Rule A: -302.39 s against 162.13 s, no. The period 60 s after the lift:
    -10.26 s against 13.82 s, yes - a circular row, since the authors took
    their 15.7 cents from this same period. The good thermocouple's
    maximum: +55.45 C against 45.05 C, no. That maximum's time on Rule A:
    -509.98 s against 211.44 s, no. Peak power and energy have no E: the
    lift (paper time -4 min) is not on a figure that carries the power, and
    Fig. 7's power has no value at 0.0-4.8 and 11.8-13.6 min (68 of 301
    points). The two Rule B rows (Rule A shifted for the experiment's power
    at the lift) are NOT JUDGED: the common clock check (Fig. 6 against
    Fig. 7) STOPS on the second read, and Casper's word was "Run, mark not
    judged". The other thermocouples' band is plotted only. One plot,
    `plot_m2.png`, draws S against D; Gate and the Reviewer looked at it
    once before the close, and what they saw changes no number (close
    record sec.3).
    *(17 November 2026, after the close: the statement's MUST 6 term
    u_input,rho was found missing from the table's rows (it is not added
    on Q3), and was made good by `m4\must6` - script
    `must6_addendum_v2.py` d8b75e8c, outputs `E_TABLE_ADDENDUM_2.md`
    baad004d and `.json` 302ac1e4. No judged yes / no of the second read
    changed; the three 2 u_val above include the term. Its three open
    choices were fixed after the reads were seen, not blind. Mend 16's
    numbers below are the closed record's, without the term. With
    it, that 8 November row's 2 u_val in v6's form becomes 101.51 s
    (50.98 s with the IC term; 101.51 s with both) against the same |E|
    88.09 s: v6's "no" there was a "no" on numbers without the term, on a
    superseded read - reported, not judged.)*
  - **Its limits, in the record's words:** the second read is not a blind
    read - its digitiser (v2.13) and its two anchor boxes were made after
    the 8 November read's failures were seen. The mesh is UNMEASURED. The
    basis of Rule B's shift outside R03/R04's decade is UNSIZED. What the
    good thermocouple reads (spring-loaded, not bonded) cannot be sized
    from the paper and is said as unsized, inside model form. The term
    u_input,rho rests on a one-sided slope (R02 against R01, 5.25 pcm)
    used beyond its span (u_rho 7.68 pcm). Mend 16
    (Casper's "drop it") changed a sealed yes / no after the real figures
    were read: on the 8 November read Q2 on Rule B was "yes" under v5
    (2 u_val 136.8617 s) and "no" under v6 (50.9685 s) against |E|
    88.0874 s on that read; on the second read the row is not judged.
    Gate calls this stage's Done when neither met nor not met.
  - **What ships:** the measurement file and the figure stay outside the
    tree (the plan's option (a)). The paper's licence is CC BY-NC-ND 4.0;
    whether digitised values fall under it is not settled.
  - **The record set:** the close record 36b455c1; Gate's summary for
    Casper `GATE_M2_SUMMARY_FOR_CASPER_v2.txt` a88d5075; the mend round's
    record `GATE_M2_MEND_ROUND_RECORD_v2.txt` f16b90df; the statement and
    the seal above; the second read's 54 files by `STEP_P6_3C.manifest`
    20281c6c, among them `E_TABLE.md` dc4dbf08, `E_TABLE_ADDENDUM.md`
    a8c3c42c and `plot_m2.png` f445f917; the errata
    `GATE_M2_ERRATA_1_MUST6_v3.txt` 30f63709 and `m4\must6`'s
    `E_TABLE_ADDENDUM_2.md` baad004d.
  - **Carried, open** (close record sec.5, C-1 to C-8, not mended and not
    traced): the common clock's STOP, whose slope's source is not traced;
    peak power and energy without E; the second read's flags not traced;
    the anchor join on a peak top, never trialled; the mesh, Rule B's basis
    and the thermocouple's "what"; the three differences outside 2 u_val,
    statements about the model's form for later work; `e_table_v3.py`'s
    sentences fixed on the 8 November read, an errata note beside its
    output; and the open points the record cites. Casper decided on no
    further mend round (17 November).
- **The heat-pipe piece (M3; closed 22 November 2026, by its fix line's own
  rule (the S-4b record l.31); Gate's records
  `GATE_M3_SC2_RESULT_RECORD.txt` 6a228032, `GATE_M3_S4B_RESULT_RECORD.txt`
  5ac752ba and `GATE_M3_HP7_SET_ASIDE_RECORD.txt` b80ab74c).** KRUSTY's
  nuclear system test (Ref. 4), from its text only, with the eight heat
  pipes as boundary faces of the fuel (option A, Casper's direction):
  nothing inside a pipe is modelled. SC-2, the sink step: ROW 2 ABOVE (the
  undershoot U 580.0 W against the text's 150 W) and ROW 5a ABOVE (the
  excursion 33.0 K against "about 16 C"), each a statement about this model
  form, not a pass or a fail; why both are larger is not said, and no cause
  is claimed. S-4b (SC2_A2 at 0.004 m): the mesh is not the fix, and the
  undershoot's gap, U* 657 W against the text's 150 W, stands as a finding
  of the model's form against the text; ROW 5a there is WITHIN (e5
  23.50980072282664 K). HP-7, the read of Ref. 4's Fig. 19,
  was set aside on Casper's "A" (19 November); no figure of Ref. 4 was
  opened. Four closed run folders (SC2_SR, R01_H4, R01_RHO, R01_RHO_P0)
  were removed on Casper's word of 28 November with no copy kept
  (`GATE_M3_SC2_RUNS_DELETE_RECORD.txt` 51842728): their raw fields are
  gone and their numbers stand in the records; SC2's own folder (M3's
  base) is kept. The record is outside the tree, in
  `C:\dev\stage9_measurements\m3`.
- **The three differences (M4; closed 25 November 2026 on Casper's
  delegation of 22 November; Gate's close record `GATE_M4_CLOSE_RECORD.txt`
  702eadda with its ERRATA_1 e2456c5e and ERRATA_2 02f01af0).** M2's
  three differences outside 2 u_val for the run of record R01 (Q2-time
  -302.4 s, Q4-max +55.4 C, Q4-time -510.0 s, against the post-MUST-6
  2 u_val 162.13 s, 45.05 C and 211.44 s), tested in named variants, no
  cause claimed in any. The mesh
  is not what separates the model's Q2 and Q4 from the text's (T-8 at
  0.004 m, with M3's S-4b). With the insertion read from D's period
  (rho_D 89.5235 pcm, T-2), Q4-max closes to within 2 u_val (T-6); with
  the experiment's P0 as well, all three close to within 2 u_val (T-5).
  M4's answer: two experiment-side input changes, each on its own axis,
  together close all three. Its limits: named variants, the run of record
  R01 unchanged; rho_D is circular for Q3 (the period); P0_exp's own u is
  not in u_val; a within-2-u_val test does not show the gap is those
  changes. Not run: T-3, T-4 and T-7. Its three runs' folders (R01_H4,
  R01_RHO, R01_RHO_P0) removed 28 November, their numbers in the records.
  The record is outside the tree, in `C:\dev\stage9_measurements\m4`.
- **The 30-cent and 60-cent runs (M5; closed 29 November 2026 on Casper's
  delegation of that day; Gate's close record `GATE_M5_CLOSE_RECORD.txt`
  2dfc3a55 with its ERRATA_1 b52c75f2).** Four 60-cent runs, loss law a or
  b with the block's expansion or the U8Mo table, and the plan's rows as
  they end. F-1 (the free part's time) NOT JUDGED: no caption or text line
  gives Figs. 10 and 12 a time zero. F-2 (the free peak's height) REPORTED,
  no E. L-1 (the 60-cent period, D 74 min) JUDGED ONCE, on R60_LAW (loss
  law b, the block's expansion): E = D_model - D = +508.586938 s
  (+8.476449 min), u_num,mesh and u_input NOT SIZED, no "within" sentence;
  NOT JUDGED on R60_PATH (one max-to-max interval 245.18 min, arithmetic
  beside, NOT L-1); REPORTED on R60_U8MO (one min-to-min interval
  161.01 min) and R60_LAW_U8MO (5 intervals, mean 79.769576 min). L-2 (the
  settled power) REPORTED, never judged: it is loss law b's own input. L-3
  (the 446 C peak TC) NOT MADE: the model has no clamp body. The 30-cent
  run whole NOT RUN. Law a to law b moved the period with both tables
  (245.18 to 82.476449 min; 161.01 to 79.769576 min). The table moved the
  crossing temperatures under both laws (505.14-507.27 C to
  395.41-396.25 C). Under law a it also moved the one interval (245.18 to
  161.01 min; one interval each, not of one kind). No cause claimed. On
  both law-b runs the model's period shortens through the run, where the
  text says it "was constant at 74 min up until the ~295-min point": a
  difference of form, not a row. Why it closed is Gate's judgement, not a
  measurement. The record is outside the tree, in
  `C:\dev\stage9_measurements\m5`.

**Stage 9 is closed on M2-M5** *(29 November 2026, on Casper's word)*. As
`GATE_STAGE9_NEXT_DECISION_v2.txt` D-4 said of the close, Gate does not
call the Done when below met: the stage closes on Casper's word, as
milestone 2 did. What M3 left - the heat pipes as a loop, and the
model-form gaps - is stage 9b, below; stage 10 stays as written, blast;
only its head now names 9b.

**Do not write reference values from memory.** This has bitten before.

> **Done when** one scenario's answer is plotted against measured data with a
> stated validation uncertainty — against an experiment, not against another
> calculation.

### Stage 9b — The heat-pipe loop and the model-form gaps *(closed 2 December 2026, on Casper's word)*

*(Added 29 November 2026, on Casper's word: stage 9 closed on M2-M5, and
what its M3 left takes a stage of its own before stage 10.)* Stage 9's M3
modelled KRUSTY's eight heat pipes as boundary faces of the fuel (option
A): nothing inside a pipe was modelled, and a heat pipe modelled inside
was not tested (M3's statement `M3_HP5_STATEMENT_SEAL_v4.md` sec. 1 item
1; the S-4b record sec. 5). This stage models the pipes and the sink as a
loop. It runs under the rules stage 9 ran under: nothing fitted to the
curve; the model's parameters frozen per run of record and named; S, D, E
and u_val kept apart; a yes or a no is a statement about the model's
form, never a pass or a fail.

**Scope.** The eight heat pipes and the sink modelled as a loop, in place
of M3's boundary faces. The standing gap of record is the undershoot:
U* 657 W against the text's 150 W (the S-4b record, sec. 3). ROW 5a's
excursion was ABOVE on SC-2's run (e5 33.0 K against "about 16 C") and
WITHIN on S-4b's run SC2_A2_H4 (e5 23.50980072282664 K). The SC-2 record
lists five suspects the statement named as acting on the same excursion,
not tested there: the missing reflector / vacuum-can feedback, T-A1's
BELOW, the step's time law, the mesh (UNMEASURED) and the constant k
("WHAT THIS DOES NOT SAY"); S-4b has since measured the mesh, and the
mesh is not the fix. Beside them, the S-4b record says "no untested
suspect named in the text or the code reaches U's gap". The first
question is then what form change outside the named suspects (a heat
pipe modelled inside, the loop) reaches the gap, as M3's own record
leaves it. Carried from M5 as candidates only, where the same change of
form reaches them, and not promised: the model's period
shortening against the text's constant 74 min; the clamp body (L-3); the
operator's rule (Q-2 b).

**What it adopts.** Stage 7b's network scale for the loop. Its dataset is
Ref. 4, Poston et al. (2020), "Results of the KRUSTY Nuclear System
Test", Nucl. Technol. 206:sup1, S89-S117, doi
10.1080/00295450.2020.1730673. Its text is held; its figures are not
opened (the HP-7 record: the rule stands), and reading any figure is
Casper's go, as at M5.

> **Done when** the loop's answer for one of Ref. 4's transients is plotted
> against its measured data with a stated validation uncertainty — against
> the experiment, not against another calculation.

**Stage 9b is closed** *(2 December 2026, on Casper's word)*. Its records
are Gate's, under `C:\dev\stage9_measurements\s9b`. Suspect 1, the
reflector (`GATE_S9B_REFL_RESULT_RECORD.txt` 799992f7): the bound term in
its sign run moved U by +45.27 W, away from the text's 150 W; it is not
carried further (R-106); the opposite sign was NOT RUN; the can is NOT
GIVEN. Node B, the converters' lumped mass (Ref. 4's ~9.0 kJ/C behind
Ref. 3's 190 C drop; `GATE_S9B_NODEB_RESULT_RECORD.txt` 7eafdc97):
SC2_NODEB, Form B', moved U from 579.99 W to 203.01 W. The model of
record is Form B'', the 9.0 kJ/C split by Ref. 2's Haynes 230 pipe mass
at L_r 0 (`GATE_S9B_NODEBB_RESULT_RECORD.txt` f1ae501f): U 233.63 W,
P(i*) 1183.56 W at 700 s, P_end 1417.20 W (NOT SETTLED, node B storing
98.67 W), e5 20.23 K; beside the texts as its L-3 prints them, U +83.63 W
(0.788 of SC-2's u2), P(i*) -16.44 W, P_end +67.20 W, e5 - 16 C +4.23 K
(0.811 of SC-2's u5); the L_r 25 end is carried, not run (its L-5). N1
Fig. 10, read on Casper's go (`GATE_S9B_FIG10_READ_RECORD.txt` 5824b06e):
N1's 14 C is the core average's rise (13.99 +/- 0.20 C at 467 s), e5
+6.23 K beside it (1.20 of u5); the RAP reading is NOT SETTLED at the
plot's edge; the figure gives no watt. As stage 9 did, Gate does not call
the Done when met. The loop was NOT built: the pipes stay M3's boundary
faces (option A); what moved the gap was node B, a lumped form. Suspects
(2) T-A1's BELOW, (3) the step's time law and (5) the constant k: NOT
TESTED. No cause of any size is claimed. Stage 9b closes on Casper's
word.

### Stage 10 — Structural fragmentation under blast loading *(planned)*

Extend the app to assess the response and breakup of a structural component
under a documented blast-pressure history, for structural protection and
accidental-load assessment. This stage follows stages 0–9 and 9b and has its own
verification and experimental validation gates. Earlier thermal or static
stress validation does not qualify dynamic fracture.

**Scope.** Start with one structural material, one component class and an
independently documented pressure-time loading dataset. Include large
deformation, rate-dependent material response where supported by data,
fracture/separation and contact between separated parts. The first release
uses prescribed loading; coupled blast-fluid/structure interaction is a
separate extension if the target experiment requires it. Load generation,
explosive chemistry and source design are outside this stage.

**Adopt the solver.** Evaluate an established explicit-dynamics backend;
OpenRadioss is a candidate, not a selected dependency. Confirm the required
material, fracture, contact, restart and output capabilities in the exact
version before choosing it. The existing CalculiX bridge and scalar damage
models do not establish these capabilities. Do not write an explicit
integrator, fracture formulation or contact solver in the app. This is an
evidence-driven extension after the stage-8 bridge freeze has ended.

OpenRadioss identifies nonlinear structural and multiphysics simulation as
its scope; suitability for this particular workflow still needs evaluation.
[OpenRadioss project](https://openradioss.org/)

Implement in the following order; each item must pass before using it as
evidence for the next:

1. **Define the assessment and obtain data.** Select a documented structural
   experiment with measured loading, supports, material properties and
   uncertainty, including evidence of actual separation. Register data rights,
   calibration/evaluation separation, outputs and acceptance criteria before
   examining predictions. If suitable data are unavailable, the stage remains
   unvalidated rather than substituting an animation or another code's answer.
2. **Verify the dynamic adapter.** Test units, load application, coordinate
   frames, boundary conditions and output interpretation on elastic dynamic
   and contact verification cases before introducing failure. The external
   solver owns its stable internal time steps; the orchestrator owns exchange
   windows. Check restart and, where coupling retries are used, restoration of
   every history-dependent material/contact state before accepting a step.
   Refuse a coupling mode whose backend cannot support that contract.
3. **Carry changing geometry and topology explicitly.** Save time-stamped
   configurations, active connectivity, stable entity identities and fragment
   membership. Keep stress, displacement, velocity and material state on the
   configuration they belong to. Invalidate mappings when geometry/topology
   changes; mark probes whose supporting material disappears as unavailable.
   Do not interpret deactivated elements alone as validated physical fragments.
4. **Assess the fracture model.** Record calibration data, applicable strain
   rates and model limitations. Examine mesh dependence and the backend's
   regularization or characteristic-length treatment. Distinguish physical
   separation from numerical element deletion. Include pre-failure,
   failure-onset and post-separation checks with independent evaluation data.
5. **Audit the complete calculation.** Track applied work/impulse, reactions,
   mass, momentum and energy with all relevant physical and numerical terms.
   Report artificial/hourglass energy, contact treatment, any added mass and
   the accounting consequences of deleted elements where applicable. Refining
   the time step, mesh, output sampling and numerical controls must demonstrate
   stability of the selected quantities; a small total balance residual alone
   is insufficient. Set justified tolerances per benchmark, not one universal
   percentage. Do not assume smooth-field Richardson/GCI applies to evolving
   fracture patterns; use justified integral or statistical comparisons.
6. **Deliver and independently reproduce the study.** One saved study must
   generate/run the selected backend and present deformation, separation and
   field histories through the app. Compare measured response histories,
   separation timing and supported post-failure observations with stated
   uncertainty. A reviewer reproduces the result from versioned inputs and
   raw solver outputs; animation is a view of the evidence, not the evidence.

**Validation framework.** Use ASME V&V 10 for the computational solid-mechanics
assessment, with a documented edition and clause-applicability review before
claiming conformity. Its role differs from structural design-code acceptance.
If a later scope adds fluid loading prediction, assess that model separately
under the appropriate fluid V&V framework. [ASME VVUQ publications](https://www.asme.org/codes-standards/publications-information/verification-validation-uncertainty)

Numerical energy and mass checks must follow the selected backend's actual
definitions. Radioss documentation, for example, identifies computation checks
and the effect of added mass on kinetic energy; these are reasons to record
such controls, not evidence that a fragmentation model is validated.
[Radioss computation checks](https://2025.help.altair.com/2025/hwsolvers/rad/topics/solvers/rad/computation_checks_r.htm),
[Radioss added-mass behaviour](https://2025.help.altair.com/2025.1/hwsolvers/rad/topics/solvers/rad/increase_in_mass_interface_r.htm)

> **Done when** a single reopenable study drives an adopted dynamic solver
> through deformation, fracture and separation under documented blast loading;
> records evolving geometry, fields and complete balance diagnostics; and
> passes predefined numerical and independent experimental assessment criteria
> for the selected component/material/loading range. Required checks cannot be
> skipped, and a competent independent reviewer can reproduce the assessment.

**Delivered claim:** assessed structural response and fragmentation for that
documented range. General blast prediction, arbitrary material failure,
unrestricted fluid-structure interaction and nuclear safety qualification are
not established by this stage. New ranges require new applicability evidence.

---

## The breadth track — after stage 8 ships *(added 19 September 2026)*

The aim of the app is to simulate as much of engineering as can be simulated
credibly, in as much detail as the solvers allow. On this road that sentence
has a precise meaning: **breadth is the number of physics for which the answer
to "who computes it?" is a real solver behind a typed, field-carrying bridge** -
not the number of catalogue methods. Stages 0 to 8 build one bridge pattern and
prove it at depth. This track repeats it across the map.

The map, as it stands. *Evaluate* means what it meant for preCICE and
scikit-fem: measured on this machine against a case with a known answer before
anything is adopted, with the alternatives named.

| Physics | Who computes it today | To evaluate |
|---|---|---|
| Particle and radiation transport, activation, depletion | Geant4, OpenMC | - |
| Heat conduction, diffusion, potential, in 1-D and 3-D | `g4fem` (scikit-fem), CalculiX | DOLFINx at stage 7's measured ceiling |
| Solid mechanics: static, thermal stress | CalculiX, linear tetrahedra only | the rest of CalculiX first - quadratic elements, plasticity, creep, contact, modal and buckling steps - which is deepening, not a new bridge |
| Solid mechanics: impact, fracture, fragmentation | nothing | stage 10 |
| Flow and conjugate heat transfer | OpenFOAM, patches only | stage 7b; then turbulence, free surface and multiphase cases through the same bridge |
| Fluid and thermal networks, plant-scale loops | hand-written films and correlations | stage 7b |
| Any system model from another tool | nothing | FMI, from stage 7b: once adopted, every exported FMU is a block |
| Chemistry, combustion, kinetics | Cantera | - |
| Phase equilibria | pycalphad | - |
| Electromagnetics: magnetostatics, eddy currents, induction heating, electrostatics | lumped Joule heating | **B1** - Elmer FEM, GetDP; openEMS where waves matter |
| Electrical networks and power electronics | lumped blocks | **B2** - ngspice; or Modelica's electrical libraries, if stage 7b adopted FMI and they are enough |
| Multibody dynamics, mechanisms, contact, granular flow | nothing | **B3** - Project Chrono |
| Fluid-structure interaction | nothing | **B4** - no new solver: OpenFOAM and CalculiX under stage 7b's preCICE loop, with a moving interface, which is what stage 3's "a moving body is not re-meshed" has been waiting for |
| Acoustics and vibro-acoustics | nothing | with B1's solver if it is Elmer, otherwise later |
| Uncertainty, sensitivity, optimisation - a study-type axis, not a physics | the study types' own sweeps and `converge` | **B5** - OpenTURNS or SALib for sampling and sensitivity indices, SciPy or NLopt for optimisation, as engines *of the study types*, so that every bridge above inherits them at once |
| Batteries and electrochemical cells | nothing | **B6** - PyBaMM: in process, `pip install`, and it needs a temperature and gives heat, which is a coupling the thermal domains already speak |
| Wind turbines: aeroelastic loads, and wakes across a farm | six shipped wind-farm studies on hand-written physics | **B7** - FLORIS for wakes, OpenFAST for one turbine's loads. The only row that puts a real solver *under studies that already ship* |
| Electrical grids: load flow, faults | nothing | **B8** - pandapower, OpenDSS; pairs with B7 and B6 into one energy-system scenario |
| Orbits and spacecraft environment | nothing | REBOUND, Basilisk, GMAT - when a scenario asks; a reactor in space has a thermal environment an orbit sets |
| Photonics and wave optics | nothing | Meep, beside B1's openEMS |
| Semiconductor devices | nothing | DEVSIM; pairs with Geant4 for radiation effects in electronics |
| Groundwater, porous media, geomechanics | nothing | FloPy with MODFLOW, OpenGeoSys, PFLOTRAN |
| Process plants and flowsheets | nothing | DWSIM, IDAES - after stage 7b, and only if FMI does not already reach them |
| Buildings and their plant | nothing | EnergyPlus, which exports through FMI - so stage 7b may cover it with no bridge |
| Tissue, muscle and bone; neurons | lumped gating-variable models | FEBio, OpenSim; NEURON, Brian2 |
| Plasma | nothing | not on a desktop: particle-in-cell codes such as WarpX need a cluster. OpenMC already covers a fusion device's neutronics; the plasma itself is said to be out of reach |
| Atomistic and mesoscale materials | nothing | last, and only as a producer of properties for `properties/`: LAMMPS, OpenMM, PySCF |

Rows without a B-number are on the map so that the answer to "can it do X" is
written down; they get a number when a scenario asks for them. Every solver
named above was listed from general knowledge on 19 September 2026 and none has
been installed or measured here - *evaluate* is the first step of each row, and
a row may end with "not adopted, and why".

**What no bridge will fix.** Some things are not missing from the app; they are
missing from the solvers, and the app should say so rather than draw a
confident picture: the exact course of a chaotic system - one fracture pattern,
one turbulent eddy, weather past its horizon - where only statistics are
predictable; phenomena computed from fitted correlations and valid only inside
their fit - turbulence closures, boiling and critical heat flux, friction, wear,
corrosion, ageing; the chain from atoms to a component, which every code hands
across by fitted parameters; and anything with no measurement to validate
against.

What is deliberately not on the map: anything whose only route is to write the
solver here. If no credible open solver exists for a physics, the app does not
offer it, and says so.

**The admission rule for a bridge.** The freeze on bridges ends when stage 8
ships, and is replaced by this. A bridge is admitted when it arrives with all
of:

1. where the solver computes a field, that field on `mesh_field` ports on the
   solver's own mesh, nothing reduced in the bridge, and its numbers named by
   `g4reduce`; a solver of networks or cells, which has no mesh, declares typed
   scalar and profile ports with units from its own model description;
2. its checkpoint, restore and commit honouring invariant 1, or a refusal by
   name of the coupling modes it cannot support;
3. whatever the solver conserves published as a catalogued residual into
   `Result.balances`;
4. a `check_*.py` in `run_engines.py` against a closed-form or published
   solution, skipping cleanly where the solver is absent;
5. **one shipped study that uses it coupled to something else.** A bridge with
   no study is how the app reached 0 of 27.

Order: B5 first, because it multiplies every bridge that exists rather than
adding one; then B4, which needs no new solver; then B7, because it replaces
hand-written physics under studies that already ship, with B6 and B8 beside it
as the cheap in-process ones; then B1, B3, B2. Each is a stage
with its own done-when written when it starts, in this file, in the form the
stages above use.

---

## Side track L — the local model that drafts a study

*(Added 3 October 2026, on Casper's word; done-when approved by him the same day.)*
A paragraph in, a study out, is how a person first meets the app, and it has
been checked with the real model on three scenarios only. Every stage since has
added vocabulary the model has never been tried on. This track runs beside the
stages, not inside one: its own session ("LLM"), its own clone and branch
(`llm-track`), the model's files only (`g4llm`, `g4autofill`, `g4modeldraft`,
`g4llmui` and their tests). It never writes in the main tree; a change it needs
in shared code goes through Gate to Coder; it merges through Coder at a stage
boundary, under the hard line.

The model does not wire anything. The resolver and the compiler do, as stages 6
and 7 built them. The model maps prose onto the catalogue's vocabulary, and
nothing it invents reaches a study - that rule is the track's first measure,
not its assumption.

The work: measure first (which of the eleven defects of
`LLM_ENTEGRASYON_DEGERLENDIRME_RAPORU.md` still reproduce; what stages 6-7
added that autofill has never met); a fixed evaluation set, English and
Turkish, including studies on given 3-D parts; the checks around the model,
each fix pinned by a failing test; then the real model's baseline and whatever
the table shows is weak. The machine is shared: a real-model run is announced,
and the solver runs have priority.

> **Done when**, on the fixed evaluation set, with the local model, three runs
> a case: nothing invented reaches a study in any run; each of F1-F11 is fixed
> with a regression test, or stated as not done with the reason; the measures
> (goal right, body right, numbers carried, events covered, blocking questions
> left, time) are tabled before and after; a field question of stage 7 and a
> study on given 3-D parts can each be reached from a paragraph, or the draft
> says by name what it could not place; and the branch merges through the hard
> line with no shipped number moved.

> **Closed 5 October 2026**, merged through Coder at stage 7's boundary after track S (merge commit:
> the one that brings this paragraph; branch head ec4f465 on 6a911ac). On the fixed set of 34 paragraphs, 3 runs each, with the real
> model: runs with anything invented other than an unstated sample count 29 -> 9 of 102 (scoring version 6, equal to version 5 on every recorded run; the
> baseline's 29 is the same under version 3, the measure when the runs were made; the code first merged, at ea30c62,
> scores 10, not 9 - one goal moment no words state). Counting an unstated sample count too, 71 -> 9 of 102 (version
> 6): the difference is the model's unstated sample count, always 100, the study's default, which changed no study.
> Stated numbers carried 0.61 -> 0.88; a draft shown complete
> while a required question is open: 0. On wording it had not seen, each set run once (scoring version 3, not re-taken): held-out 1, 9 of 22 sentences
> got a draft that did something it must never do; held-out 2, after general mends, 4 of 22. The mends after
> held-out 2 are not measured on unseen wording. On wording it has not seen, a draft still does something it must
> never do in about one sentence in five. So drafting ships switched on (Casper's choice), and every draft opens with
> a banner saying it is a draft and that each line must be checked. At the merge, the real window was driven with the
> model in Multiphysics and pictured. It showed that the drafting window's review pane had been hidden behind its own
> pane frame since 297634e (12 September): no person had read a draft, a warning or the banner there. That was mended
> on the branch (127848e, the rebase of 1b32cb1). Until then every check and dry drive had read the widget, not the
> screen. What autofill does not do is listed in HANDOFF under the autofill gaps, with its evidence in
> `C:/dev/llm_measurements/DOES_NOT_DO.txt`. Report: `C:/dev/llm_measurements/FINAL_REPORT.txt`.
> The first hard line on the merged tree (5 October) found a reader around `g4placement` in the track's code -
> `g4autofill.body_faces` read a geometry's volume list itself, which stage 6b's accessor rule forbids, and the track's
> own checks never ran that group; mended on the branch before the merge (ec4f465: through `g4placement.described`,
> an instance's description looked up in `g4placement.instance_table()`), failing first with `tests/test_placement.py`.
> The mended window was SEEN on screen on 5 October (17:31-17:32), in a second recorded pass on ec4f465 on Casper's
> word: the real Multiphysics window and model, one paragraph (frozen P06) on one study (the slab heated by a ramp), 17
> asserts, 0 failed, no retry. The draft stood in its pane with the banner as its first two lines, and Title, Rigor and
> Clock each said "not applied"; the picture assert read the pane's ink at 2,687 px empty and 39,296 px with the draft,
> 14.6 times (the bar: at least 2,000 px and more than 10 times). One paragraph, one study, one screen - no more than
> that. Evidence: `C:/dev/llm_measurements/drive/recorded_ec4f465.log` and `drive/shots_ec4f465/` (outside the repository).
> Review round 1 of the merge (Reviewer, L1) found a method answer's number kept when its quote states another one.
> Until then the eval counted a number as invented only when its quote was missing from the paragraph. Asked for the
> whole class, the track listed every place a model's number is kept on a quote (`C:/dev/llm_measurements/l1/CLASS_TABLE.md`)
> and tied each to what a quote, or the paragraph, states (branch head 3586059, merged as the round's resolution).
> Re-scored under version 6 with no model run, the drafts of the code merged at ea30c62 held 7 goals whose moment no
> words state, 108 sample counts nobody wrote (all 100) and no method answer of that kind; the mended code holds none,
> and its runs with anything invented are 9, 9 and 7 on the frozen and two held-out sets (version 6).
> Later work: a model operation's numbers (a body's sizes, position, density, temperature) are not tied to the words.
> They are staged, shown before and after, and applied only by the person (HANDOFF, autofill gaps, item 19).
> After the commits (records placed by stage 7b's first commit): run_all run serially on the merge `ea30c62`
> against its hard line's parallel run - 76 groups identical or identical but for times and temporary folders, and
> `autofill_checks` differing only in its stand-in servers' stderr tracebacks (which socket error Windows raises,
> and the ports). The review-1 resolution `9b6cf20` was given an ECONOMY, by Gate's ruling: the 31 groups the
> resolution's code reaches (scan A on `g4autofill.py`) run serially against its hard line's parallel run, the same
> 31 of 31 holding on the same terms, and `ea30c62`'s whole serial run standing for the other 46, which the
> resolution does not reach. Round 2 of review (on `9b6cf20`, the last) held, with three observations for the
> track (M1-M3), mended on its branch (f148ba6: a full stop ending a sentence closes the number before it - a
> defect of main; a refusal says what its quote does state; scoring version 6 reads an answer's number only in a unit
> that fits the question) and merged in stage 7b's first commit.

---

## Side track S — two programs from one window

*(Confirmed by Casper on 3 October 2026; merged through Coder at stage 7's
boundary, its merge commit the one that brings this section.)* One app became two programs: **Multiphysics**, the System
flow, and **Radiation Tools**, the Geant4 project and the NAA workspace the
simulator grew out of. Its own session ("Frontend"), its own clone and branch
(`split`), the windows, launchers and dialogs only; it merges through Coder
under the hard line, as track L does.

> **Done when** the programs start from their launchers and each real window
> was driven; every regression group passes with its changed assertions
> listed; no shipped number or file moved; what the piece does NOT do is
> written down; the text for HANDOFF / README / ROADMAP is handed to Coder;
> Casper has seen it.

Its last part, as it happened: Casper looked at Multiphysics on 4 October in a
preview copy of the branch and found the 3-D view of the bodies gone ("ability
to see the objects in 3d is gone" - the preview had no room at the default
size), which mend 4 mended; after it, "yea yea 3d view is back" (his words, as
Gate reported them). His other wish, materials and system creation "a lot
better", is Frontend's next piece, with its own plan to Gate, not this one.

What it did, in twelve commits, each classed as a move, a behaviour change or
an addition (`C:/dev/split_measurements/TRACK_S_REPORT.md`): the dialogs and
the window shell moved out of `app.py` unchanged (`g4dialogs.py`, `g4shell.py`,
checked token for token); two programs from one shell (`multiphysics.py`,
`Multiphysics.pyw`, `launcher.py`; `app.py` is Radiation Tools); each program
checks at start what it uses, so Radiation Tools no longer imports seventeen
engine modules on start; Multiphysics sets what it hands Geant4 - a materials
list and a Geant4 settings dialog writing only the keys Radiation Tools'
Generate writes; and five defects of main mended, each failing first - a
material renamed to a name already taken, NAA's measured response curves that
raised NameError, Multiphysics' status bar that did not refresh, the geometry
preview that lost its room at small sizes, and a window that could be made
narrower than its widest step. Eight run_all groups are new (`two_programs`,
`custom_materials`, `geant4_settings`, `multiphysics_notes`,
`response_curves`, `multiphysics_status`, `geometry_preview_room`,
`multiphysics_min_size`).

**Review 1 of the merge** (Reviewer, `problems_trackS.md`) did not hold: the
single window's Source page had set the particle the System's Geant4 engine
fires, and Multiphysics could neither set nor see it (S1, blocking); two test
groups put a window on the desktop at every run (S2); and four smaller
findings. Mended on the track's branch `split-r1`, each failing first, and
merged as the round's resolution: the particle in the Geant4 settings dialog,
from the Source page's own list, said on the review step and in the run
dialog; a window built withdrawn and shown only by `run()` - a defect of main
the desktop watch found, since every test that built a window flashed it
(S2b, with `built_withdrawn`), and two older tests that showed one on purpose
(S2c); the settings' Save filling a missing key from the defaults and saying
so (S3); the materials list keeping its grab (S4); start-up naming the program
it is in (S5); Multiphysics checked against what Radiation Tools is measured
to load (S6). Every key the System's Geant4 engines read was tabled against
its door (`C:/dev/split_measurements/r1_s1_keys_table.md`): the particle was
the only lost door.

A fact for the record, measured by the track: before the split, the Geant4
project, source, physics and run-control pages reached the shared
configuration only when Generate was pressed; volumes and custom materials
were shared live. So the coupling the split removed was weaker than "one
geometry, two views" made it sound.

What it does not do: change any page's look or layout (the restyle is its own
piece, with a plan to Gate) - but for two mends of a defect: mend 4 changed the
geometry panel's layout (the preview packed first, the button rows wrap) and
mend 5 the window's minimum size; change the file format, a study file, the
catalogue, a bridge or engine code; share geometry between the programs; make
the five Geant4 settings parameters of an engine's use (a stage 8 design
question); change Multiphysics' header words; run `create_shortcut.ps1` or
`build_exe.ps1`, which are changed and parse-checked, never exercised.

After the commits (records placed by stage 7b's first commit). The merge
`68e9f75`, run_all run serially on it against its hard line's parallel run:
identical 16, identical but for times and temporary folders 59, DIFFER 0. The
review-1 resolution `6a911ac`, the same: identical 16, times 60, DIFFER 0, with a
window watch beside it that saw no window in 2,761 polls. Round 2 of review (on
`6a911ac`, the last) held; its one finding, T1 - the review step's "Geant4
fires" named the model's beam, which no engine fires - is mended in stage 7b's
first commit, failing first, with the review's files and their resolution.

---

## Frozen until stage 8 ships

*(19 September 2026: two exceptions are now written into the stages - one
study file at stage 5c, and the fluid bridges of stage 7b. The catalogue has
none, and the breadth track above does not thaw it: breadth comes from bridges.)*

- **The catalogue.** 50 capabilities, 82 methods. No new ones. Every added
  correlation lowers the average credibility of the list and adds surface area
  to carry through the port change. If a scenario needs physics we lack, that is
  an argument for stage 5, not for method 83.
- **New study files.** 27 is already six more than the distinct-scenario count
  (`21`–`26` are the same wind farm six times). Depth, not breadth.
- **New engine bridges.** Six is enough to prove the pattern. Deepen the ones we
  have — stage 4 — before adding a seventh.

## Invariants to carry through the change

These are the things that are *right* and that a careless refactor would break.
The longer list is in `HANDOFF.md`; these are the ones stages 1–4 threaten
directly.

1. **No advance a block makes is kept unless the step is committed.** Checkpoint
   before the first attempt, restore before every attempt after it, commit once
   accepted. Sparse Jacobians and typed ports must not open a path around this.
2. **One writer per body for shared material state**, claimed before the run. A
   body nobody wrote reads as *unknown*, never as *unchanged*.
3. **A distribution of an amount is `total` and sums; of a value is `local` and
   averages.** `MeshField` inherits this contract; getting it wrong once took a
   body to 10578 K instead of 460.
4. **An ambiguous connection is refused at compile time, not reduced.** Stage 2
   strengthens this rule; it must never weaken it.
5. **A converged answer and a closed one travel together.** Every quantity the
   catalog marks a residual still lands on `Result.balances`.

## How to tell this is working

The leading indicator is not stages closed. It is this number, from the table at
the top:

> **Degrees of freedom the solver advances, in the most capable shipped study.**

It is 41 today. If it has not moved after a stage, that stage did not advance
the product — whatever else it produced.

The second indicator is the ratio of external-solver studies to total studies.
It is 0/27.

*(19 September 2026.)* The first indicator counts the model's own states, so it
cannot see a field an engine solved; stage 5c restates it as the unknowns solved
in the most capable shipped study, engines' meshes included, and keeps the old
count beside it. **After stage 5c: 2,502 unknowns in study 28 (the old count,
states only, 41 in `20_ev_crash`), and 1 of 28 shipped studies uses an external
solver.** `python tests/indicators.py` re-derives both; a Monte Carlo tally's
bins are listed beside the count and never in it, since they are estimates and
not unknowns a solve found. And the breadth track adds a third: **the number of rows in its
map whose "who computes it" is a real solver with a shipped coupled study.**

---

## Appendix — re-deriving the baseline

```bash
# the indicators as stage 5c restated them: unknowns solved, and studies with
# an external solver
python tests/indicators.py

# what the app gives back of every shipped study and example: stage 5d's
# starting point
python tests/reopen_sweep.py

# DOF per shipped study, and whether it uses an engine
python - <<'PY'
import json, glob, g4blocks, g4study, g4compile, g4regions
for p in sorted(glob.glob('studies/*.json')):
    d = json.load(open(p, encoding='utf-8'))
    plan = g4compile.compile_study(g4study.Study.from_dict(d),
                                   g4regions.SystemSpec.from_dict(d['model']))
    plan.model._layout_state()
    print(p, len(plan.model._initial_state()), len(d.get('engines', [])))
PY

# catalog size and engine attribution
python -c "import g4catalog as c; ms=[m for cap in c.CAPABILITIES for m in cap.methods]; \
print(len(c.CAPABILITIES),'capabilities',len(ms),'methods', \
sum(1 for m in ms if not getattr(m,'engine','')),'with no engine')"

# the pure-Python half (43 checks, ~21 min)
python tests/run_all.py

# the engine half, which no runner touches yet — stage 0 fixes this
.venv-engines/Scripts/python.exe tests/check_cantera_integration.py
.venv-engines/Scripts/python.exe tests/check_calculix_integration.py
python tests/check_meshed_heat.py
python tests/check_qualified_studies.py 27 6
```

Environment notes — WSL distribution, nuclear data, `.venv-engines`, CalculiX
and Geant4 locations — are in `HANDOFF.md` under *The machine, as it was left*.
