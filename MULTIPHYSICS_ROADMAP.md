# Implementation verification update — 12 September 2026

Stages below refer to the numbered **Implementation roadmap**, not the two earlier assessment sections. The original assessment is retained as historical context. The reproduced stages 1–7 review defects are repaired; `problems.md` maps the seven original findings to regression evidence.

- Contracts and spatial coupling: regional providers and dependency ordering, enthalpy-conserving local reaction/transport, temperature-dependent capacity integration, and outgoing OpenMC mesh direction checks.
- Stateful coupling: composition residuals and iteration estimates, coefficient/provenance restoration, full rejected-step rollback, and geometry-sensitive restart fingerprints.
- Mechanical feedback: spherical hydrostatic stress, signed restraint/gradient combination, common expansion settings, contact compression displacement, and consistent roughness/contact closure on both sides.
- Qualification: incomplete/refused ladders and missing requested restart evidence cannot yield a qualified result.
- Application path: saved scenarios retain their selected physics; Run stays visible and clock settings scroll. All 27 supplied files pass the loading callback regression, all 368 catalog settings pass real-widget checks, and the cooled-plate convergence scenario was run through the desktop UI with its original 4000 s clock and its result graph inspected.

Validation performed during this repair pass:

| Check | Result |
|---|---|
| Contract/review/stateful/energy/repair test batch | 229 passed |
| Composition/contact/stage 5–6/stateful/restart batch | 239 passed |
| Fields/geometry/meshes/implicit/qualification/burn/Joule batch | 241 passed |
| Native adapter suite, outside the Tk/runtime sandbox restrictions | 57 passed |
| Final repair/contact/gap-reporting batch | 44 passed, including all 15 new repair regressions |
| `tests/test_gui_path.py` after the loading fix | Passed; 368 settings and viewport/scroll checks |
| `tests/check_qualified_studies.py` | 27/27 passed, shortened verification runs; no unresolved/skipped/restart/balance failures |
| `tests/check_manufactured.py` | Passed; spatial orders 1.997 / 1.994 / 2.001, held-engine temporal order 0.990 |
| Live desktop cooled-plate run | 7 runs; finest spatial peak 725.271 K, extrapolated 725.353 +/- 0.102 K; interface residual 7.96e-16 |

Batches overlap and are not a count of unique tests. The complete `tests/run_all.py` runner was not rerun. Shortened scenario qualification is numerical regression evidence, not full-duration validation of every scenario.

**Remaining scope:** no experimental validation dataset has been supplied. General 3D vector/tensor exchange and mesh contact/FSI, general charge/momentum ledgers, arbitrary covariance propagation, branching flow networks and sparse large-mesh integration are not established by these checks. Per-cell temperature feedback through depletion also remains unvalidated. Thus the implementation table's Done labels apply to its documented supported workflows, not to all broader ambitions in the historical assessment.

---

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
| Solid heat ↔ coolant flow | **Done in stage 6.** `convection.wall_film` drives the wall's own convective face rather than its mean temperature, and the fluid temperature it hands over is defined as the one that makes the wall's loss and the stream's gain equal — so the balance is an identity, reported as a residual at rounding rather than checked against a tolerance. | First |
| Heat ↔ mechanics | **Done in stage 6.** `thermal_stress.gradient_1d` integrates a body's temperature profile into the self-equilibrating stress it causes, in the closed forms for a slab, a cylinder and a sphere; `gap_width` on `heat.stack_1d` lets a contact narrow as the metal grows into it, with the conductance following. Both read the same `face_movement`, so a growing body and a narrowing gap cannot disagree about one expansion. Past first touch `contact.elastic_1d` solves the interference fit: the pressure that makes the two bodies fit, its Lamé traction added to both stress fields with its sign, and Cooper–Mikic–Yovanovich conduction through the asperities in parallel with the gas. | Done |
| Heat ↔ chemistry/species | **Done in stage 6.** `chemistry.local_kinetics` evaluates the rate law at each cell's own temperature and sums it, which matters because an Arrhenius rate is exponential: over a 600 K spread at Ea = 150 kJ/mol the body reacts 190× faster than its mean temperature says. `dH=` on a step states its enthalpy — reaction heat did not exist at all before — and the local method puts it in the cell that released it. Composition is local too: `species_field.cell_inventory` holds an amount per species *per cell* on the heat method's own mesh, `chemistry.cell_kinetics` consumes what is in front of it — so a hot cell exhausts itself and stops — `species_field.transport_1d` moves material between cells as conservative face fluxes (diffusion, then upwind advection, with closed, stated-concentration or stated-flux surfaces), and `material_state.local_mixture` lets conductivity and heat capacity follow what each cell now holds. The body-wide answer is recovered by raising the diffusivity, which is the check: with no transport a test body stops with 43 % of its reactant still sitting in cells too cold to use it, while the well-mixed inventory consumes all of it — and raising the diffusivity walks monotonically from one answer to the other. | Done |
| Depletion ↔ transport ↔ heat | **Done in stage 8, for inventory and power.** `power_from` makes a burn fission at the power the study is running at instead of a constant in its connection file, so the heat balance and the depletion are driven by one number. A pin burned at 250 W, at 500 W and through a load-follow that shuts down destroys 3.7617e10 U-235 atoms per joule at every burning step to within 0.08%, none on the shut-down day, and 1.205 per fission the energy requires. Getting there found that a carried burn had never survived its second transport: the fuel holds every fission product the chain made and the library has data for five, so it stopped on hydrogen-2. Chain-only nuclides now stay out of every transport, as OpenMC's own depletion keeps them. Per-cell temperatures reach transport (stage 4) but have not been run through a burn | Done |
| Electrical conduction ↔ heat | **Done in stage 8.** `joule_heating.spatial_1d` solves the current on the heat method's own cells, each at its own temperature, running *along* the conductor (cells in parallel - the current avoids the hot core) or *through* it (cells in series - the heat goes where it is already hot), under a stated current or a stated voltage. The feedback is checked against its closed forms: a thin strap lands on `theta = I^2 R0 / (h A - alpha I^2 R0)` to within its Biot number at half and four-fifths of the critical current, runs away past it and says so, and settles under any voltage. Through a resistive ceramic with a real gradient it runs 16.7 K hotter than one resistance at the mean temperature - the hot spot the lumped method's own limits said it could not see | Done |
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

**Done in stage 7.** `conservation.ledger` owns one state per body - the net power crossing its boundary, integrated by the same solver over the same accepted steps - and compares it against what the body is *holding*, computed from the state rather than from the derivative. Computed from the derivative it would be an identity, since `sum(C dT/dt)` is what the heat block divides by to get that derivative; computed from the state it measures the integration, and loosening the integrator by eight decades grows the residual by three while the answer does not move. Atoms get the same treatment on an invariant that holds exactly: for each element the total in a closed body cannot change, so any drift is the integrator, the positivity handling, or a network that does not balance - and the third is separated from the other two at compile time and named element by element. Every quantity the catalog marks a residual is collected onto `Result.balances`, so a converged answer and a closed one travel together.

Still local rather than global: charge and momentum have no ledger, and a body whose surfaces are open has its element check declined rather than given a boundary term. An interface still does not independently invent two estimates of the same transferred quantity - that part was already true and is what `interface_balance` reports.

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
| **6. Add cooling and mechanical feedback** *(done, including the review's items D and E)* | Solid–fluid heat transfer, spatial thermoelasticity, gap/contact updates; then local chemistry — then the review's two remaining items: an inventory per cell with conservative transport and composition-dependent properties, and contact mechanics past first touch | A heated, cooled component predicts temperature and deformation together while satisfying interface balances — done, and checked as one body doing all of it at once: heated, cooled, reacting cell by cell, moving material between cells, changing its own properties and deforming, with the interface residual still at zero and the species accounting still closing |
| **7. Qualify and expand supported scenarios** *(done for verification; validation against experiment remains a data problem)* | Automated validation studies, provenance, uncertainty, performance. `converge` refines a study's own settings and quotes a GCI band; the four error sources are kept apart and correlated inputs induced by rank; every bridge records its solver, version and data library; `conservation.ledger` integrates the boundary against what each body holds, on energy and on every element. All 27 shipped study files are resolved, carry their assumptions, reproduce after a restart, and close every residual they report. **Benchmark evidence is manufactured** rather than waited for: `tests/check_manufactured.py` chooses an exact field, derives the source that produces it, and measures the true error - order 1.997 planar, 1.994 cylindrical, 2.001 spherical, and order 1 in time, which is a held engine response and not the integrator. What remains is validation: no study here is compared against an experiment | Every advertised workflow has documented assumptions, benchmark evidence, numerical convergence, and reproducible results |
| **8. Close the pairings marked Next** *(done)* | The two couplings this roadmap's own pairing table marked Next. **Electrical conduction with heat**: current solved on the heat method's cells with a temperature-dependent resistivity, along the conductor or through it, under current or voltage drive; lands on the runaway closed form to within the Biot number and finds a 16.7 K hot spot one resistance cannot. **Depletion with transport and heat**: a burn told its power by the study rather than its config, with the shared inventory carried through real transport steps | A heated conductor finds its own hot spot and its own critical current against a closed form; a burning pin fissions exactly the fuel its study's power history requires, including a shut-down no constant could describe |

The first development target should be a **spatially heated multilayer component with face contacts, temperature-dependent properties, and local result queries**. It is small enough to finish, exposes the current coupling weaknesses, and provides the foundation needed for radiation, coolant, chemistry, and mechanics to interact meaningfully.
