# Review of roadmap stages 1–6 and remaining multiphysics gaps

Review date: 9 September 2026

## Verdict and scope

The implementation is substantially better than the version reviewed on 8 September. The seven previously reported issues now have targeted regressions, and all 42 tests in `tests/test_review_stage5.py` passed in this review. Those old findings should not simply be carried forward as unfixed.

**However, “stages 1–6 are done” is too broad.** Stage 6 provides useful reduced models, but this review reproduced cooling conservation errors, incorrect handling of a stopped stream, an unsupported hollow-body stress calculation, inconsistent scalar/field stresses, and a spatial metadata incompatibility. Local chemistry evaluates local temperature but still evolves body-wide composition. That last limitation is explicitly documented; it is a capability boundary rather than a concealed implementation defect.

This report covers the current working tree, including uncommitted work. Application source was not edited. Reproductions used existing test builders with modified inputs and direct calls to production methods; they were not installed as permanent tests. References identify the reviewed functions and approximate current lines.

| Stage | Current assessment |
|---|---|
| 1 — Physical contracts | Previous unit/catalog fixes are present. Coordinate metadata and mechanical scalar/field consistency still need work. |
| 2 — Spatial 1D coupling | Strong foundation, including radial heat, local thermal-property expressions and field histories. Newly added cooling does not preserve the energy contract for all exposed settings. |
| 3 — Geometry, meshes and boundaries | Existing primitive-body/steady-conduction scope remains supported by the earlier review. This review does not establish arbitrary-geometry or transient 3D multiphysics support. |
| 4 — Spatial engine pairing | The native direction guard is repaired, but internal temperature fields use a generic direction that cannot pass that guard for a physically radial pairing. |
| 5 — Stateful strong coupling | The previous seven findings have passing regressions. Shared nuclides now reach engine requests; that does not make molecular chemistry, density and material properties one fully coupled material state. |
| 6 — Cooling, mechanics and chemistry | Demonstrated for selected reduced-model scenarios; not yet complete across the configurations currently accepted. See defects 1–7 and capability gaps 8–11. |

## Reproduced defects

### 1. [P1] A different wetted area breaks conservation while the reported balance remains zero

**Code:** `g4domain.py`, `ConvectionWallFilm._surface`, `_state`, and `publish` (around 1955–2098); `g4blocks.py`, `ThermalBar._boundary_flux` (around 1330–1356).

The stream calculation accepts its own `area` parameter, but the thermal boundary uses the stack's geometric face area. Only the coefficient and fluid temperature cross the interface. The reported residual reconstructs both powers using the stream's resistance instead of reading the actual wall boundary power.

**Reproduction:** Using `wall_study(nodes=6, stress=False)`, setting all wall cells to 600 K, and changing the convection area from 0.01 to 0.005 m²:

| Convection area | Stream gain | Actual wall loss | Reported interface_balance |
|---|---:|---:|---:|
| 0.01 m² | 5918.31 W | 5918.31 W | approximately 1.5e-16 |
| 0.005 m² | 3575.31 W | 6256.79 W | 0 |

This is a reproduced energy-accounting defect, not a convergence-tolerance issue.

**Fix:** Make one interface own wetted area, resistance and exchanged power. Either transmit a consistent boundary conductance/power or reject an area that the thermal boundary cannot represent. Model partial wetting explicitly if supported. Compute the diagnostic from the actual two participants, not two reconstructions inside one participant.

**Acceptance:** Repeat the test with equal, smaller and larger areas; the real wall loss and fluid gain must agree, or the unsupported configuration must fail before integration.

### 2. [P1] A supplied zero flow falls back to the nonzero default

**Code:** `g4domain.py`, `ConvectionWallFilm._state`, around 2025–2027.

The method treats a nonpositive live flow as missing and falls back to its parameter. The catalog says the parameter is used where nothing supplies a flow; an explicitly supplied zero is different.

**Reproduction:** With the standard wall helper's 0.02 kg/s parameter and live input `mass_flow@Wall = 0`, the production method still returns flow 0.02 kg/s.

**Impact:** A pump-stop input can leave forced stream cooling active. Negative input can also be masked by the fallback even though reverse flow is outside the documented model.

**Fix:** Distinguish an absent connection/value from a present zero. Use the default only when the input is absent. Reject unsupported reverse flow rather than substituting forward flow.

**Acceptance:** Drive positive → zero → positive flow through a connected source, with a nonzero fallback configured. The forced-stream heat removal must go to zero during the stopped interval. A model of stagnant-fluid thermal storage would be a separate extension.

### 3. [P1] Wall-film cooling on a lumped body reports heat removal without removing it

**Code:** `g4domain.py`, `ConvectionWallFilm.check`, `_surface`, `sources`; `HeatLumped.derivatives`.

The wall-film implementation explicitly has a lumped-body fallback and does not reject it. It contributes `htc` and `coolant_temperature`, but the lumped heat model does not consume those quantities and no negative heat-source contribution is supplied.

**Reproduction:** Replace the heat domain in the wall helper with `HeatLumped`, configure it, and set the body to 600 K. With no external source in the evaluated derivative, the film reports 7562.78 W carried away, while the body's temperature derivative is exactly zero.

**Fix:** For lumped heat, contribute the negative of the same interface power to its heat balance. Alternatively, reject this combination with a clear supported alternative. Avoid applying both boundary and volumetric cooling to a stack.

**Acceptance:** For an isolated lumped body, verify stored-energy loss equals the integrated stream gain. Test both permitted thermal owners.

### 4. [P1] Solid-cylinder formulas are silently applied to hollow cylinders

**Code:** `g4mech.py`, `ThermalStressGradient.check`, `_mean_inside`, and `_stress_cells`, around 277–380.

The method checks that a temperature stack exists, but does not reject an inner radius greater than zero. Its radial integral uses the solid-body formula without the terms required to satisfy a hollow body's inner free boundary.

**Reproduction:** A hollow cylinder spanning 0.01–0.02 m, with temperature decreasing linearly from 600 to 400 K and coefficient E*alpha/(1−nu) = 1e6 Pa/K, gives the following innermost radial stress:

| Cells | Innermost radial stress |
|---|---:|
| 20 | −53.0417 MPa |
| 200 | −55.3054 MPa |
| 2000 | −55.5306 MPa |

As the cell approaches the free inner surface, the stress approaches a nonzero value instead of zero. Refinement does not repair it. The code also has no corresponding hollow-sphere restriction; that branch was inspected but not separately reproduced.

**Fix:** Immediately reject unsupported hollow geometries. Then implement annular-cylinder and spherical-shell solutions with both boundary conditions, or solve the radial displacement equilibrium equation. Make the axial constraint assumption explicit.

**Acceptance:** Check traction at both free surfaces, equilibrium, uniform-temperature expansion, and refinement against an independent shell reference. Retain the solid-cylinder tests.

### 5. [P1] Applied and thermal stresses are combined as magnitudes, and scalar/field outputs disagree

**Code:** `g4mech.py`, `ThermalStressGradient._terms`, `sources`, `publish`, and `_publish_fields`, around 419–498.

The scalar stress contribution is `abs(thermal_peak) + abs(applied)`. The published fields contain only gradient stress. This loses direction and sign before combining loads and cannot represent reinforcement or cancellation at individual cells.

**Reproduction:** On a six-cell wall with a prescribed nonuniform temperature:

| Applied stress | Scalar stress_vm | Maximum of stress_vm field |
|---|---:|---:|
| 0 | 124.9905 MPa | 124.9905 MPa |
| +100 MPa | 224.9905 MPa | 124.9905 MPa |
| −100 MPa | 224.9905 MPa | 124.9905 MPa |

The discrepancy is directly reproduced. The current input does not specify enough directional information to determine a unique combined tensor. The catalog's suggestion that gradient and constrained methods can simply be added needs the same correction.

**Fix:** Specify the applied load direction or tensor; combine signed stress components at each location, then compute von Mises and reductions. Derive scalar outputs from the same combined field. Until that exists, label magnitude sums as conservative screening bounds and do not present them as resolved combined stress.

**Acceptance:** Test reinforcing and opposing directional loads, scalar/field consistency, and combined gradient/restraint cases. MOOSE's thermal-expansion formulation provides a reference for retaining thermal eigenstrain as a tensor in the mechanics solve: [official documentation](https://mooseframework.inl.gov/releases/moose/v1.0.0/source/materials/ComputeThermalExpansionEigenstrain.html).

### 6. [P1] Internal temperature fields do not identify their physical direction

**Code:** `g4domain.py`, `_profile_field`, around 54–75, and `CoupledModel.outputs`, around 3050; `g4native.py`, `incoming_field`, around 744–781.

The native consumer now correctly rejects incompatible axes. However, internal temperature profiles are stamped `axis="depth"` even for cylindrical stacks. The mechanics domain independently stamps radial stress fields as `r`.

**Reproduction:** The cylindrical vessel helper publishes its temperature field with axis `depth`. Passing that field to the native input reader configured along `r` raises a direction-mismatch error.

**Impact:** The native guard is fixed, but an internal radial heat profile cannot take the intended physical direction through the standard interface. Relabeling transport as generic “depth” would lose the protection.

**Fix:** Have the spatial owner publish one authoritative support description: physical axis/frame, bounds, body identity and cell measures. Temperature, chemistry and stress should inherit it. Require explicit orientation for equivalent planar slabs and explicit mappings where representations differ.

**Acceptance:** Compile and run an internal radial-heat → native radial-consumer → heat loop without manual relabeling, while retaining rejection of axial/radial mismatches.

### 7. [P2] rate_ratio is clipped and its “always at least one” claim is false

**Code:** `g4domain.py`, `ChemistryLocal._work`, around 485–514; `g4physics.py`, `Reaction.rate_constant`, around 112–119; associated chemistry tests and benchmark text.

The reported maximum starts at 1, so ratios below 1 are hidden. The code and benchmark invoke Jensen's inequality as if all permitted Arrhenius laws were convex in temperature.

For the simple permitted form k(T)=A*exp(−a/T), where a=Ea/R:

`k''(T) = k(T) * a * (a − 2T) / T^4`.

For positive activation energy, curvature changes sign at T=a/2. Additional supported temperature exponents further change this behavior.

**Reproduction:** In a two-cell cylindrical vessel, using temperatures 400 and 800 K and Ea=1 kJ/mol, the true volume-weighted ratio is 0.98605567; `ChemistryLocal._work` reports 1.0. An equal-volume calculation gives 0.97801124.

**Fix:** Publish unclipped per-reaction ratios, optionally with min/max or absolute departure from one. Handle denominator underflow explicitly. Qualify the convexity claim to the actual rate law and temperature interval.

**Acceptance:** Cover ratios below, equal to and above one, nonzero temperature exponents, and extremely small rates.

## Documented limitations and larger gaps

### 8. Uniform species inventory cannot model local depletion or finite mixing

**Status:** Explicitly documented capability restriction; it is not solved by cell-local temperature evaluation.

**Code:** `g4domain.py`, `SpeciesInventory` around 242; `ChemistryLocal._work` around 461–517 and `derivatives` around 518–547; `SpeciesProfile1D` around 1838.

Each cell uses the same concentrations, computed from body-wide moles divided by body volume. The rate and heat differ by cell temperature, but the consumed material comes from a shared inventory. The existing separate diffusion-profile wrapper does not make that inventory a reactive per-cell species system.

The restriction matters for immobilized species, reacting solids, weakly mixed liquids, diffusion-limited reactions, and depletion fronts. A hot cell can continue reacting using material implicitly supplied from colder cells. That supply is appropriate only within an explicitly justified mixing model.

**Near-term fix:** Keep this model as a named well-mixed-composition approximation. State the assumption in study setup and result metadata, and make unsupported nonmixing scenarios distinguishable.

**Implementation path:**

1. Add per-cell species amounts, with one owner for each body/species/spatial support. Start on the thermal stack's mesh.
2. Evaluate each reaction from that cell's concentrations and temperature. Apply the same reaction extent to stoichiometric changes and heat release.
3. Add conservative species fluxes across faces, beginning with diffusion; add advection and external boundary fluxes where the scenario needs them.
4. Use consistent units. Existing chemistry uses litres for concentration; a spatial transport equation commonly uses m³.
5. Preserve nonnegativity without silently destroying mass/element balances. Checkpoint and restore all cells and transport state.
6. Publish local concentration, reaction-rate and heat fields, plus body integrals.

A suitable starting conservation equation is `∂c_s/∂t + ∇·(u*c_s − D_s∇c_s) = Σ_j ν_sj*r_j`, with the constitutive model chosen for the mixture regime. This follows the diffusion/convection/reaction structure in [COMSOL's official mass-balance documentation](https://doc.comsol.com/6.2/doc/com.comsol.help.chem/chem_ug_chemsptrans.08.007.html); dilute-species transport should not be assumed valid for every concentrated mixture.

**Acceptance:** With zero diffusion and no flow, hot cells exhaust their own reactant and stop. With increasing mixing, the solution approaches the current uniform-composition model. Closed systems conserve the appropriate stoichiometric invariants, and integrated reaction heat matches reaction extent. Require mesh/time refinement and restart equivalence.

### 9. rate_ratio is not a test of whether uniform composition is valid

**Status:** Diagnostic-design gap, distinct from the clipping bug in problem 7.

It measures the difference between averaging rate constants and evaluating at mean temperature. It contains no diffusivity, velocity, mixing time, or reaction-consumption timescale. Multiplying the pre-exponential factor A by a million leaves this ratio unchanged while making reaction a million times faster.

Mixing faster than heat spreads is insufficient by itself: mixing must also compete successfully with local consumption and other species sources/sinks. A large ratio can occur in a slowly reacting, well-mixed case; a ratio near one can coexist with transport-limited chemistry.

**Fix:** Preserve the ratio as a temperature-sensitivity diagnostic. Separately estimate or accept a mixing timescale, compare it with local species-consumption timescales, and report a mixing/reaction ratio with its assumptions. If transport information is absent, report validity as unassessed. Do not invent a universal safe cutoff.

**Acceptance:** Change A while holding the temperature profile fixed: the temperature ratio should remain unchanged, but the mixing/reaction warning should change. Verify it against finite-transport solutions before using it as a qualification criterion.

### 10. Material properties remain disconnected from evolving local composition

**Status:** Explicitly acknowledged limitation, also broader than merely lacking cells.

**Code:** `g4regions.py`, `heat_capacity`, `conductivity`, `material_property`, around 306–319; `g4domain.py`, `material_value` and `HeatStack1D._from_region`; `g4mech.py`, `ThermalStressGradient._profile`.

Property lookup still uses the region's mixture. Stack defaults are constructed from that mixture, with optional temperature expressions. Mechanics evaluates properties at the mean temperature. Evolving molecular amounts and shared depleted nuclides do not automatically become a live local constitutive state.

A temperature-dependent conductivity expression is useful but does not represent a reaction turning one material into another, changing density, heat capacity, stiffness or thermal expansion.

**Fix:** Define a material-state view that exposes composition, temperature, phase and damage at a requested location. Make constitutive laws consume that view, with provenance and applicability ranges. Introduce supported mixture laws and composition conversions explicitly; do not infer molecular chemistry from nuclide inventories without a conversion model. Invalidate property caches when accepted state changes.

When composition and heat capacity change, formulate energy consistently using internal energy or enthalpy and reaction thermochemistry. Simply updating cp while adding an unrelated constant reaction heat can introduce thermodynamic inconsistency.

**Acceptance:** Use a documented two-species transformation with known property laws. Check local property changes, energy balance, correct constant-property limits, and independent effects of temperature versus composition.

### 11. Gap closure is still a free-expansion thermal approximation, not mechanical contact

**Status:** Reduced-model boundary and validation gap.

**Code:** `g4domain.py`, `face_movement`, `HeatStack1D._live_gap` (around 1215 and 1518–1595), and `face_movement_of`; `g4mech.py`, `ThermalStressGradient._profile`.

The gap follows free expansion and conductance is gas conductivity divided by a floored width. Reaching the floor does not introduce contact pressure or alter the stress/displacement solution. A numerical width floor prevents a singular conductance but does not solve post-contact mechanics. Mean-expansion displacement is also not a general hollow-shell displacement solution.

The thermal and mechanical callers share a helper but accept independently configured expansion coefficients and reference temperatures. Their displacements are not guaranteed identical merely because the helper is shared; differing reference states need an explicit interpretation.

**Fix:** State the supported pre-contact regime and publish when the floor activates. For continued post-contact simulation, solve displacement compatibility/contact pressure, include its traction in stress, and use a supported contact-conductance law. Share constitutive expansion data; distinguish assembly and stress-free reference configurations.

**Acceptance:** Test pre-contact expansion, contact onset, loading/unloading and heat-transfer changes. A floored gap must not silently be presented as a resolved contact solution.

## Prioritized completion roadmap

| Order | Work | Completion evidence |
|---|---|---|
| A — Repair accepted configurations | Fix real interface balance, live-zero flow and lumped cooling (1–3). Reject unsupported hollow mechanics (4). | Independent energy accounting, pump-stop and free-surface tests pass. |
| B — Unify spatial mechanics and field contracts | Combine stress components before reductions (5); publish authoritative spatial metadata (6). | Scalar extrema agree with fields; physically compatible internal/native pairing works; incompatible mappings fail. |
| C — Make chemistry claims accurate | Fix ratio reporting (7), expose uniform-composition assumptions and separate validity diagnostics (8–9). | Ratios cover all supported laws; missing mixing evidence is visible in study results. |
| D — Add local material evolution | Implement conservative cell inventories and transport, then local composition-dependent constitutive laws (8, 10). | Zero-transport/local-exhaustion and rapid-mixing limits, species/energy balances, refinement and restart all agree. |
| E — Extend mechanics and qualify integrated workflows | Add shell/contact mechanics where needed (4, 11), then combined end-to-end validation. | A spatially heated, cooled, reacting and deforming component passes mesh, timestep and coupling refinement, plus uninterrupted/restarted equivalence. |

For larger cell/species counts, assess the dense Jacobian and ROS2 linear solve in `g4system.py` (`_jacobian` around 2283 and `_integrate_ros2` around 2300). Local inventories multiply state size; conservation and correctness should come first, followed by sparse assembly/solves and measured scaling.

An interface identity, a rate quadrature, and a scalar restart test each verify something useful. They do not together prove that the combined model conserves energy and species or that all input combinations satisfy its physical assumptions.

## Implementation plan: remove the uniform-composition limitation

This is a proposed implementation plan for problems 8–10, not a claim that the features below already exist. Start with the existing 1D thermal mesh. Keep the current body-wide inventory as an explicitly selected well-mixed approximation.

### Step 1 — Introduce one authoritative cell inventory

Extend the inventory ownership contract used by `SpeciesInventory` and `CoupledModel` in `g4domain.py`. Store amounts in moles for each body, cell and species, together with cell volumes and stable spatial identifiers. Derive concentration from amount divided by cell volume; do not maintain independently evolving copies of both.

Initialize existing body-wide inventories by distributing their amounts in proportion to cell volumes. Also support explicitly specified nonuniform initial concentrations. Body-wide moles become a sum over cells, not a second state that chemistry can advance independently. Validate that the thermal and species meshes describe the same physical volume; do not silently reconcile inconsistent geometry by scaling chemistry alone.

**Done when:** initialization and serialization preserve total species amounts, scalar outputs equal cell sums, and ownership checks reject two writers for the same inventory.

### Step 2 — Make reactions consume local material and release local heat

Add a spatial chemistry method alongside the existing `ChemistryLocal` approximation. For each cell, evaluate the rate law using its own temperature and concentrations. Compute one reaction extent and use it for both stoichiometric species changes and reaction heat. Initially use fixed cell volumes and the same mesh as heat, avoiding an unnecessary remapping layer.

Route cell heat through a supported thermal-source interface instead of depending on private thermal-block state offsets. Preserve simultaneous integration of reaction and thermal feedback. Use unit conversions explicitly: existing reaction concentrations use mol/L, whereas spatial volumes are in m³.

Do not repair negative inventories by clipping accepted values independently: that can break both species and energy balances. Use appropriate step rejection, positivity-preserving integration or bounded reaction extents consistent with the reaction network.

**Done when:** with transport disabled, a hot cell exhausts its own reactant and stops reacting while a cold cell retains its material. Integrated reaction heat agrees with reaction extent, and closed-system stoichiometric invariants are conserved.

### Step 3 — Add conservative diffusion, then advection

Begin with a finite-volume diffusion operator using the thermal mesh's face areas, cell volumes and distances for planar, cylindrical and spherical geometry. Evaluate each internal face transfer once and apply equal and opposite species amounts to its neighboring cells. Include explicit no-flux, concentration and prescribed-flux boundary conditions.

Next add flow-driven species transport for supported fluid scenarios, using a conservative scheme and a defined velocity or face-flow input. A scalar stream mass-flow rate alone does not specify an arbitrary internal velocity field. Add mixing models only with explicit assumptions and parameters. Select diffusion/mixture laws appropriate to the concentration regime.

**Done when:** zero transport reproduces independent local reactions; increasing diffusion approaches the existing well-mixed composition result; finite transport produces a convergent depletion front. Boundary fluxes account for every change in total inventory.

### Step 4 — Connect properties to local material state

Introduce a material-state reader that returns composition and temperature at a requested cell. Have thermal and mechanical constitutive laws consume that reader, rather than relying only on the region's initial mixture. Begin with documented two-species mixture laws for conductivity and heat capacity, then extend to density, expansion and stiffness where suitable data exist.

Treat energy consistently when properties change: choose an internal-energy or enthalpy formulation with compatible reaction thermochemistry so chemical energy is not counted twice. Initially keep volume and density assumptions explicit. Variable density or reaction-driven swelling requires an additional mass/volume/geometry model; it should not be enabled merely by substituting a new density value.

The current closed-form gradient-stress solver is not automatically valid with spatially varying elastic properties. Either retain its explicit constant-property restriction or add an equilibrium solve that supports local stiffness and thermal strain.

**Done when:** local conversion changes supported properties in the reacting cells, the unchanged-composition limit reproduces current behavior, and species/energy balances remain correct.

### Step 5 — Carry the spatial state through coupling, restart and results

Extend `g4system.py` checkpoint/rewind/commit and `g4engine.py` exchange contracts to cover cell inventories, spatial support and any transport history. A rejected coupling iteration must restore all of them together. Define molecular-species versus nuclide representations explicitly before connecting local chemistry to depletion or transport engines.

Publish concentration, reaction-rate and reaction-heat fields with their meshes and times. Keep `rate_ratio` as a temperature-sensitivity metric, fix its clipping, and report mixing validity separately. Expose the selected composition model and transport assumptions in study setup and result metadata.

**Done when:** uninterrupted and restarted spatial runs agree; rejected iterations consume no extra material; downstream consumers receive the accepted local state; plots and body totals describe the same inventory.

### Step 6 — Qualify the integrated model and measure scaling

Add permanent regressions and benchmarks for:

- Independent two-cell depletion with no transport.
- Diffusion without reaction, checked against an independent reference.
- The rapid-mixing limit compared with the existing body-wide model.
- A diffusion-limited reacting front with local heating.
- Exothermic and endothermic cases with integrated species and energy accounting.
- Composition-dependent property feedback and restart equivalence.
- Separate mesh, timestep and coupling-iteration refinement.

Measure memory and runtime as cells and species increase. The existing dense Jacobian becomes a scaling concern; introduce sparse assembly and linear solves as the supported problem size grows. A model that only runs a two-cell example does not establish useful spatial capacity.

**Completion criterion:** the app can predict where reactant is depleted, how transport replenishes it, where reaction heat is released, and how supported local properties respond, with verified conservation and refinement. This removes the uniform-composition restriction for the qualified 1D scenarios; extending it to arbitrary 3D meshes is a subsequent stage.

## Verification record

- Fresh prior-review regression suite: **42 tests passed**.
- Fresh `tests/check_cooled_component.py`: **passed** its solid-cylinder stress, cooled-wall, free-expansion gap and high-activation-energy chemistry cases. Its blanket “ratio never below one” explanatory claim is contradicted by problem 7.
- Fresh full `tests/run_all.py`: **32 of 33 groups passed; GUI-path validation failed during Tk initialization**. The completed unittest groups contain **485 passing tests**, alongside the runner's scenario checks. This is not an all-green run.
- Fresh standalone thermomechanics suite: **45 tests passed**. Fresh standalone local-chemistry suite: **28 tests passed**. These are also covered by the full runner and should not be counted twice.
- The GUI error was `_tkinter.TclError: Can't find a usable init.tcl`. Retrying with explicit installed Tcl/Tk library paths produced the same initialization error, before widget assertions ran. This is an environment/verification blocker, not evidence that the GUI assertions passed or that a particular widget is defective. Repair the runtime and rerun this group before claiming GUI qualification.
- Study-file scenarios reported **157 checks over 26 files**; engine-example checks reported **54 checks across 14 studies**. Example compilation is not proof of native execution: the environment probe could not access several WSL solvers.
- Native OpenMC transport/depletion and the native meshed-heat benchmark were **not rerun** in this review. Their earlier successful results remain historical evidence, not new measurements.
- No interactive GUI inspection was performed.

Evidence logs: [full runner](review_stage16_tests.log), [cooled-component benchmark](review_stage16_benchmark.log), [previous-finding regressions](review_stage16_prior_fixes.log), [thermomechanics](review_stage16_mechanics.log), [local chemistry](review_stage16_chemistry.log), and [GUI retry](review_stage16_gui_retry.log).
