# Multiphysics capability report and roadmap

Date: 7 September 2026

The app has a useful multiphysics foundation, but it does not yet preserve enough physical detail across a complete simulation. Adding engines will help; the larger requirement is making geometry, spatial fields, material state, and solver time agree throughout the model.

This report is based on inspection of the current code and existing reviews. Native simulations were not rerun for this assessment. Findings come from implementation inspection; the roadmap is a recommendation.

Some existing documentation is already behind the code: limited 1D field exchange, carried depletion inventories, Picard iteration, and end-of-step implicit coupling now exist. Their remaining limitations matter more than simply marking them “missing.”

## Stage 1: Specific gaps and smaller additions

### 1. Temperature resolution exists, but most consumers still receive one temperature per body

`HeatStack1D` computes several temperatures, but the shared model reads its **first node** as the body temperature. Chemistry, material properties, and other domains can therefore use one end’s temperature even when a gradient exists.

Meanwhile, external `Field` objects travel between engines, but internal domains do not generally consume or publish them through that mechanism. A spatial heating profile cannot currently flow seamlessly into the built-in thermal stack and then into spatial chemistry.

**Fix:** make the thermal stack publish a temperature field and consume cell heating. Require consumers to request a local value, surface value, volume average, or maximum explicitly. Extend this to `T(x,y,z,t)` when a multidimensional solver is introduced.

Evidence: `g4domain.py`, `HeatStack1D` and `CoupledModel.temperature`; `g4compile.py`, `_wire_engine_fields`.

### 2. There is a concrete heat-flow unit mismatch

`ThermalBar.q_right` is power in **W**, but `HeatStack1D` publishes it as `heat_flux`, which the catalog defines in **W/m²**, without dividing by face area.

This can produce a believable but incorrectly scaled answer.

**Fix:** distinguish integrated face power from heat-flux density, convert using the actual face area, and check this with a non-unit-area slab. This deserves attention before broader thermal features.

Evidence: `g4blocks.py`, `ThermalBar.OUTPUTS`; `g4domain.py`, `HeatStack1D.OUTPUTS` and `BlockDomain.publish`; `g4catalog.py`, thermal quantity definitions.

### 3. Even the existing 1D temperature model needs more physical detail

It uses an equivalent planar slab, with conductivity and heat capacity selected when the block is constructed. It does not generally evaluate those properties at every cell’s evolving temperature.

A radial fuel pellet, spherical particle, and planar wall need different geometry factors. Preserving total body volume does not make their temperature profiles equivalent.

**Fix:** add explicit planar, cylindrical, and spherical discretizations; cell-local properties; and spatial initial conditions. Keep the lumped model available where its assumptions are appropriate.

### 4. Contacts are not yet usable as general spatial interfaces

Automatic conduction involving a thermal stack is explicitly rejected. Imported sibling surface meshes also lack general contact resolution.

Consequently, resolving a gradient within each component does not yet let you reliably connect those components.

**Fix:** start with named left/right faces for 1D stacks, then add interface area, orientation, contact resistance, gap conductance, and conservative exchange. Later extend to arbitrary mesh surfaces.

Evidence: `g4domain.py`, `CoupledModel._check_stack_contacts`; `g4regions.py`, `_sibling_contact`.

### 5. Fields do not yet identify where their values physically belong

The current `Field` is a sequence of cells over a normalized coordinate from 0 to 1. It has no physical axis, position, mesh connectivity, face normals, or cell volumes.

Two engines could interpret that sequence as different directions. Its length-weighted averages also cannot generally represent volume-weighted averages in radial or variable-area geometries.

**Fix:** attach coordinates, coordinate frames, geometry identifiers, cell measures, and scalar/vector/tensor type. Keep the existing normalized line as a supported special case.

Evidence: `g4engine.py`, `Field`.

### 6. Coupling can converge in averages while spatial patterns are still changing

Picard convergence checks scalar port values. Field values are stored separately and are not included in that residual. Field updates also do not follow the scalar relaxation operation.

For example, profiles `[300, 500]` and `[500, 300]` have the same mean, although the hot end has reversed.

**Fix:** include field residuals and interface balances in convergence checks. Relax fields and their reductions consistently. Use quantity-specific absolute and relative tolerances.

Evidence: `g4system.py`, `System._converge_exchange`; `g4engine.py`, `EngineBlock._invoke`.

### 7. Existing native adapters discard much of their solvers’ detail

CalculiX reduces temperatures, stresses, strains, and displacements to scalar summaries. OpenFOAM returns selected final output columns. Neither bridge currently provides a general spatial interface for coupled heat transfer or fluid–structure interaction.

**Fix:** retain coordinates and full field components, support spatial boundary inputs, and make scalar reductions an explicit reporting choice. These engines already exist; deepening their adapters is more valuable than installing another equivalent solver.

Evidence: `g4native.py`, `solve_calculix` and `solve_openfoam`.

### 8. OpenMC profiles need stronger spatial checks and feedback

The profile reader flattens tally bins and interprets them as equal cells along the body. It does not establish that arbitrary supplied tally filters actually represent that partition.

Conversely, the model builder still assigns one temperature per mapped material. A returned power profile therefore does not establish spatial temperature feedback into transport.

**Fix:** validate tally dimensions, ordering, bounds, and occupied volumes; then support temperature and composition by transport cell. Audit uncertainty aggregation as well: the current sum of bin variances omits covariance.

Evidence: `g4native.py`, `solve_openmc` and `openmc_model`.

### 9. Several relatively contained physics additions would unlock useful scenarios

| Addition | What it would enable | Sensible first implementation |
|---|---|---|
| Enclosure thermal radiation | Heat exchange between hot components inside an enclosure | Diffuse-grey surface patches with view-factor balance checks |
| Branched hydraulic networks | Parallel coolant channels, bypasses, and flow redistribution | Junction mass balance, pressure losses, pump curves, and transported enthalpy |
| Load-history fatigue | Damage under irregular thermal or mechanical cycles | Rainflow counting and explicit mean-stress treatment |
| Coupled species transport | Temperature-dependent permeation and reacting walls | Multiple species with local diffusion, reaction, and boundary fluxes |
| Spatial electric conduction | Current crowding and resistive hot spots | Electric potential coupled to local conductivity and Joule heating |

The current hydraulic model explicitly reduces flow to a single loop; fatigue uses prescribed cycle information; electrical heating uses one resistance per body. These are useful reduced models, with clear expansion paths.

Evidence: `g4flow.py`, `FlowResistance`; `g4mech.py`, `FatigueMiner`; `g4elec.py`, `JouleHeating`.

### 10. Depletion state persists privately, but it is not yet a shared material state

The new `carry_state` path carries nuclide densities between depletion calls. However, that inventory belongs to the engine. It does not automatically become the composition read by separate transport, chemistry, material-property, or geometry participants.

Depletion power/source settings also need an explicit connection to the evolving coupled study, rather than remaining connection constants.

**Fix:** establish a shared material-state update contract, with nuclide inventories, density, composition conversions, and agreed update times.

**Done in stage 5**, for the inventory half. `System.materials` holds each body's composition with the time it describes and the block that wrote it; a depletion publishes there rather than only into its own carried state, and anything else reads from there - on each region snapshot as `nuclides`, and on the request as `materials` for a bridge that sees only JSON, with the OpenMC model builder preferring it over the connection's own fractions. (Publishing landed first and consuming did not, so for a while the registry was written and never read; a review caught it.) One writer per body, claimed before the run, because two engines burning the same body is a study that counts the same burn twice. A body nobody wrote reads as unknown rather than unchanged. Density and composition *conversions* are not done: what is published is the shape the engine reported, since deciding what a composition is does not belong in the registry.

Evidence: `g4system.py`, `MaterialState`; `g4engine.py`, `EngineBlock._publish_composition`; `g4native.py`, `deplete_openmc`.

### 11. Results and engineering criteria still emphasize scalar histories

The general result container records named scalar time series. External fields are held on engine blocks, rather than forming a general field history available to study goals.

Thus, computing a spatial field does not automatically let a user ask: “Where did the maximum occur?”, “How much material exceeded the limit?”, or “How long was this surface too hot?”

**Fix:** store field snapshots with their meshes and times; support probes, spatial extrema, integrals, threshold volumes, and location-aware comparisons.

Evidence: `g4system.py`, `Result`; `g4studytypes.py`, `series_for`.

### Missing or incomplete physics pairings

Here, “incomplete” means the app does not yet provide a general, validated spatial workflow—not that no scalar connection exists.

| Pairing | Missing exchange or feedback | Priority |
|---|---|---|
| Radiation ↔ heat | Spatial deposition → local temperature → transport material update | First |
| Solid heat ↔ coolant flow | Wall temperature ↔ interface heat flow, with fluid energy balance | First |
| Heat ↔ mechanics | Temperature field → displacement/stress → changed gaps and contact conductance | Next |
| Heat ↔ chemistry/species | Local reaction rates, reaction heat, composition, and properties | Next |
| Depletion ↔ transport ↔ heat | Shared nuclide inventory, local temperatures, and consistent power normalization | Next |
| Electrical conduction ↔ heat | Potential/current field ↔ temperature-dependent conductivity | Next |
| Flow ↔ deforming solids | Surface traction ↔ displacement/velocity, with mesh motion | Later |
| Phase change ↔ heat/flow | Latent heat, phase-dependent properties, and moving phase boundaries | Later |

## Stage 2: Larger barriers

### The physical contract is too weak

A quantity name and unit are not enough to establish compatibility. “Temperature” could mean a cell value, surface value, first node, mean, or maximum. “Stress” needs tensor components and a coordinate frame for general mechanics; equivalent stresses cannot generally be added as independent loads.

The compiler should check dimensions, spatial support, time meaning, aggregation rules, and ownership. Existing quantity/unit checks help, but some mismatches currently produce warnings rather than prevent an invalid physical connection.

Evidence: `g4system.py`, `System.validate`.

### There is no complete geometry-to-solver workflow

A shared visual body and a separately configured solver case can describe different physical systems. Surface import alone does not supply volume elements, boundary patches, material regions, and valid interface mappings.

The app needs stable geometry identifiers, volume meshing, named boundaries, mesh-quality checks, and traceable translation into each solver. One shared geometry can have several solver-specific meshes, provided their relationship is explicit.

### Solver continuation and implicit coupling are not yet compatible in general

**Done in stage 5.** The lifecycle is now `checkpoint` before the first attempt at a step, `restore` before every attempt after it and if the step is abandoned, and `commit(t0, t1)` once it is accepted — with the rule that no advance a block makes is kept unless the step is committed. A state-carrying engine is iterated by being put back rather than by being re-asked, so a thrown-away sweep leaves no trace in the inventory, the shared composition, the step counter that decides when an engine next fires, or the surrogate fitted between calls.

What is still refused is an engine holding something outside this process — a case directory it will reopen, a restart file already written. Such a bridge answers `False` to `Adapter.recoverable()` and stays out of iterated steps, because restoring the block would leave the file it wrote still saying otherwise. Reproducible random state is not yet part of a checkpoint; a bridge whose answer depends on a seed it advances itself is in that same excluded class.

Evidence: `g4system.py`, `Block.checkpoint`/`rewind`/`restore`/`commit`, `System._snapshot_blocks`, `System._macro_step`; `tests/test_stateful_coupling.py`, `tests/test_review_stage5.py`.

### Conservation needs to become a system-wide contract

There are useful local conservation checks already, including 1D remapping and deposited-heat accounting. A general model also needs to account for all external inputs, stored quantities, transfers, and losses.

Every accepted step should be able to explain its energy, mass/species, and relevant charge or momentum balances. An interface should not independently invent two estimates of the same transferred quantity.

### The internal numerical engine cannot simply grow into a large mesh solver

Its stiff integration path constructs a dense numerical Jacobian and uses dense linear algebra. That can serve small coupled models, but spatial systems need sparse assembly, preconditioning, scalable linear/nonlinear solvers, and often algebraic constraints.

Keep the current solver for reduced models. Use an established spatial numerical backend, with coordinated timesteps and eventually different update rates for fast and slow physics.

Evidence: `g4system.py`, `System._jacobian` and `System._integrate_ros2`.

### Scientific validity needs to be attached to each supported workflow

The property system already records provenance and confidence tiers, and the repository contains analytical checks. The missing general workflow is connecting those to the complete coupled result.

Each supported scenario needs mesh, timestep, and exchange-step refinement; conservation checks; independent benchmarks; material applicability checks; and recorded solver/data versions. Monte Carlo noise, uncertain parameters, discretization error, and omitted physics should remain distinguishable.

### Breadth needs a deliberate scope

There are 46 catalog capabilities, but that count does not measure how many complete engineering problems can be solved reliably. More isolated empirical models will increase breadth faster than credibility.

Make **irradiated components with cooling, chemistry, and mechanical response** the first thoroughly supported family. It uses the app’s existing strengths and forces the essential coupling infrastructure into place.

## Additional engines and infrastructure

| Candidate | Purpose | Recommendation |
|---|---|---|
| Gmsh | Volume meshing and geometry preparation | Evaluate early; it supplies the missing meshing layer. [Official documentation](https://gmsh.info/) |
| One general spatial backend, such as FEniCSx/DOLFINx | Heat, diffusion, electric potential, and custom PDEs | Evaluate alongside extending CalculiX; choose one initial route. DOLFINx provides finite-element and PETSc interfaces. [Documentation](https://docs.fenicsproject.org/dolfinx/main/python/generated/dolfinx.fem.petsc.html) |
| preCICE | Mesh mappings and coupled-solver coordination | Evaluate before building a large custom coupling subsystem. It provides mapping and implicit coupling facilities; adapters still need the physical contracts. [Mappings](https://precice.org/configuration-mapping), [coupling schemes](https://precice.org/configuration-coupling) |
| Spatial neutronics | Flux redistribution beyond point kinetics | Add after spatial thermal feedback and material mapping work reliably |
| Electrochemistry, porous media, acoustics, or electromagnetics beyond conduction | Additional application families | Add when a specific target scenario requires them |

## Implementation roadmap

Implement the roadmap in this order. Each stage has an observable completion condition.

| Stage | Work | Completion condition |
|---|---|---|
| **1. Repair physical ambiguities** *(done)* | Fix heat-flow units; make temperature reductions explicit; validate profile geometry; include fields in coupling residuals; reconcile catalog and documentation | Non-unit-area and changing-profile examples cannot silently report incorrect units or convergence |
| **2. Complete spatial 1D coupling** *(done)* | Connect internal domains to fields; add face contacts, local properties, radial geometry, and field histories | A multilayer heated wall or cylindrical pellet conserves energy and converges to an independent reference under refinement |
| **3. Establish geometry, meshes, and boundaries** *(done)* | Introduce stable region/face IDs, a volume-mesh workflow, boundary editors, and a spatial heat backend | A user-defined 2D/3D body runs without separately hand-maintaining a mismatched solver geometry; its temperature field passes refinement checks |
| **4. Complete one spatial engine pairing** *(done)* | Couple deposited radiation power to heat, including temperature feedback where supported | Spatial power and temperature survive every transfer; integrated power balances and coupled observables converge |
| **5. Support stateful strong coupling** *(done)* | Add checkpoint/restore/commit, shared material updates, consistent solver clocks, and recoverable step rejection | Rejected iterations do not advance inventories; restart matches uninterrupted execution; depletion participates without duplicate advancement |
| **6. Add cooling and mechanical feedback** | Solid–fluid heat transfer, spatial thermoelasticity, gap/contact updates; then local chemistry | A heated, cooled component predicts temperature and deformation together while satisfying interface balances |
| **7. Qualify and expand supported scenarios** | Automated validation studies, provenance, uncertainty, performance, and targeted new physics | Every advertised workflow has documented assumptions, benchmark evidence, numerical convergence, and reproducible results |

The first development target should be a **spatially heated multilayer component with face contacts, temperature-dependent properties, and local result queries**. It is small enough to finish, exposes the current coupling weaknesses, and provides the foundation needed for radiation, coolant, chemistry, and mechanics to interact meaningfully.
