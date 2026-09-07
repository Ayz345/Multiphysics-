# Simulation and backend review — 6 September 2026

## First follow-up fixes

The review below records the initial audit. The first implementation pass now
reports **62 buildable methods**, up from 58:

- Geant4 precompute/live radiation and OpenMC transport have explicit supported
  output contracts. OpenMC transport no longer claims lumped neutron power.
- CalculiX reference-case temperature declares only temperature, with an explicit
  statement that the case supplies its own mesh and boundary conditions. This
  does not add automatic meshing or app-to-CalculiX heat-load translation.
- Re-resolving a study preserves connection parameters for retained engine/mode
  pairs, reattaches pinned engine methods, and resolves pinned dependencies.
- Compilation verifies requested method outputs and rejects post-run outputs
  feeding transient consumers. Native OpenMC depletion is restricted to post
  mode until persistent inventory evolution is implemented.
- Thermal stacks now preserve body volume and thermal capacity. Zero face
  temperatures mean insulated, matching the GUI. Negative/non-finite face
  temperatures fail. Automatic stack contacts fail with a face-mapping diagnostic,
  including contacts created by motion; automatic selection avoids these cases.
- Cantera's closed-gas method is offered only for gas without conduction or motion.

Thirteen focused regression checks cover these paths, including isolated-stack
energy balance and a stationary linear profile between fixed-temperature faces.
Face-aware contact heat transfer, persistent engine restart/state, and implicit
iterative coupling remain future implementation work; rejecting unsupported
contacts does not implement that physics.

## Second follow-up: iterated coupling, and runnable examples

Two of the recommendations below have been acted on since. Recorded here so
the audit is not read as current where it no longer is.

**Recommendation 1 (complete the method-to-engine contracts, and validate each
route from a saved study rather than a direct adapter call).** Every verified
engine case now exists as a saved study under `examples/engines`, written and
checked by `make_studies.py`, with `tests/test_example_studies.py` in the
regression suite. That check found two real defects on its first run: bodies
whose shape parameters the geometry does not recognise compiled anyway, because
nothing had asked the body how big it was; and a pin cell whose body volume
disagreed with the volume its own depletion normalises over. The Couette study
was run end to end through the app path and reproduces the exact solution to
8e-13.

Compilation now separates *wrong* from *not installed here*. `RunPlan.wired()`
is the study's own soundness and `RunPlan.unavailable` is what this machine
lacks; `g4system.Unavailable` carries the distinction, typed rather than
matched out of message text. The review's request that the GUI distinguish
implemented, configured and runnable is met for the last two.

**Recommendation 3, in part (implicit iterative coupling).** A feedback loop
between two engines is no longer refused outright. `coupling="picard"` repeats
the macro step, Gauss-Seidel over the engines in the loop, until the exchanged
values agree to `coupling_tol`, and reports the residual it converged to.
Explicit coupling remains the default and still refuses a cycle. Only a block
that answers `repeatable()` may be iterated, so a bridge carrying state forward
is rejected by name instead of silently advancing several steps and reporting
them as one. `tests/test_implicit_coupling.py` checks the converged answers
against closed-form fixed points.

The rest of recommendation 3 stands unmet: no checkpoint/restart of external
solvers, no depleted inventory carried forward, and no rollback of the
continuous state across a coupling iteration. Recommendation 2 (field coupling)
is untouched, and is now the largest gap — two engines can agree about a
scalar per body, which is not conjugate heat transfer.

## Original audit

The app is a working desktop simulation framework, not yet a general spatial
multiphysics solver. Its strengths are shared geometry/material descriptions,
coupled ordinary differential equations, automated studies, Geant4 project
generation, and specialist solver adapters. It can support realistic simulations
within a method's assumptions. It cannot establish that an arbitrary complex
system has been represented adequately simply because its study runs.

This review examined the current working tree, including existing uncommitted
engine integration work. Changes from that work were preserved.

## Connections repaired in this review

| Defect | Result after the fix | Verification |
|---|---|---|
| The interview compiled with the app's runtime settings, but `RunDialog._work` restarted the study executor with `runtime=None`. | The run plan retains a copy of the selected runtime configuration and passes it to the executor, including multi-run studies. | Worker dispatch regression verifies that the selected configuration survives and is isolated from subsequent mutation. |
| Applied loads, stated methods and numerical interview answers only connected to internal model inputs. An external engine needing the same quantity could fail to compile or receive an initial-temperature fallback. | Explicit boundary values connect to every declared consumer, including external engines. Region and global ports retain their scope. Explicit zero is connected; non-finite values stop compilation. | Tests execute formula-backed engines with loads, answers, global inputs and stated methods. These test wiring without relying on an installed solver. |
| `BlockDomain.claim` suppressed exceptions constructing a wrapped block. A selected method could disappear. | Invalid construction stops compilation with the method, body and underlying error. | Invalid thermal-stack configuration must fail before running. |

No new physical law or general-purpose spatial solver was added by these fixes.
They make existing backend capabilities receive the inputs the app promises.

## What is implemented, and where detail is insufficient

The catalog contains **46 capabilities and 72 methods**; the current registry
reports **58 methods buildable**. This is a software-assembly count, not a
validation score or a count of installed solvers. The registry currently does
not count engine-only methods as buildable, even though the compiler can accept
some of them when an appropriate `EngineUse` is supplied.

| Area | Current implementation | Consequence for a real study |
|---|---|---|
| Geometry/materials | Shared bodies, molecular mixtures, isotopes, primitive solids, imported surface meshes and prescribed motion. | Imported surface geometry does not automatically create a volume mesh or native solver boundary conditions. Arbitrary sibling-mesh contacts are not resolved. |
| Heat/species | Lumped heat and reaction/diffusion couplings; separate 1D thermal and species profiles. | A body generally has no resolved internal field. `HeatStack1D` exposes its first node as body temperature; contact conduction is not mapped to the actual stack face and cell capacity. Do not treat a touching multi-body stack as a validated conjugate-heat model. |
| Chemistry | Mass-action kinetics, radiolysis yields, and a native Cantera gas-domain implementation. | Mechanisms, reaction enthalpies, material phases and timescale assumptions must match the system. The gas-domain path is not spatial reacting CFD. Cantera explicitly distinguishes its zero-dimensional reactor formulations in its [reactor documentation](https://www.cantera.org/3.2/python/zerodim.html). |
| Mechanical/material ageing | Thermal stress, creep, fatigue, crack growth, corrosion, phase change and other reduced models; a CalculiX bridge for reference cases. | Scalar/empirical models cannot resolve arbitrary stress concentrations, multiaxial cyclic loading, large deformation or evolving contact. Reference-case outputs are not an automatic mesh solve of every imported CAD body. |
| Flow | Networks and correlations plus an OpenFOAM reference-case bridge. | A successful bridge run does not provide arbitrary turbulent, multiphase or reacting flow in the app geometry. Boundary mappings and field transfer must be specified. |
| Nuclear | Geant4 transport, point kinetics, activation/decay, OpenMC transport and depletion bridge paths. | Few-group spatial neutronics is absent. Native depletion does not retain and feed evolving inventory back through successive coupled app macro steps. OpenMC itself supports repeated transport/composition updates; the missing app lifecycle is distinct from the solver's capability. See [OpenMC depletion](https://docs.openmc.org/en/stable/usersguide/depletion.html). |
| External coupling | Engines exchange scalar quantities and coefficients at macro boundaries, with surrogate support. | No general implicit iteration with rollback and a convergence residual across engines. Strong feedback needs exchange-step convergence checks. |
| Study algorithms | Transient, steady-state, thresholds, parameter maps, uncertainty, sensitivity, comparison, optimisation/calibration and regression. | Nested studies and correlated uncertainty inputs are missing. Search and sampled event results have algorithmic limits; a sampled maximum need not be the true maximum. |

## Method-level gaps still requiring implementation

The registry currently reports these 14 methods unavailable:

- `heat.fem`, `thermal_stress.fem`, `convection.cfd`: existing native adapters
  need explicit reference-case/mesh mappings and method-specific output and
  boundary contracts. Do not enable them merely by changing a readiness flag.
- `chemistry.equilibrium`, `combustion.detailed`: the thermo bridge provides
  phase/melt fractions, not arbitrary equilibrium species inventories; the
  Cantera rate adapter is not itself a persistent chemistry state integrator.
  The separately implemented `chemistry.cantera` domain is the working gas path.
- `radiation_field.geant4_table`, `radiation_field.geant4_live`,
  `neutronics.monte_carlo`: bridges exist, but method selection/readiness and
  declared outputs still need reconciliation. For example, the neutronics
  capability includes lumped `neutron_power`, which is not simply an OpenMC
  transport output.
- `depletion.mc_depletion`: its catalog method defaults to per-step usage,
  whereas the implemented native depletion schedule is a post-run answer.
  It must not be advertised as evolving inventory coupled back into the app.
- `shielding_dose.geant4_dose`: deposited dose and ambient/equivalent dose
  require different scoring/conversion contracts; the current Geant4 adapter
  does not supply every quantity implied by this method.
- `radiative_exchange.view_factors`, `neutronics.few_group`, `cost.itemised`,
  `waste.inventory_based`: dedicated implementations remain absent.

The adoption code also requests capability-wide outputs in
`Study._adopt_engine`, while `_claim` already prefers method-specific outputs.
That asymmetry should be resolved together with the method contracts, rather
than assuming that every bridge supplies every quantity listed for a capability.

## Recommended implementation order

1. **Complete the existing method-to-engine contracts.** Declare exact outputs,
   supported usage modes, required region/material/boundary mappings and
   configuration requirements per method. Make the GUI distinguish implemented,
   configured and runnable. Validate each route using a saved study opened in
   the app, not just a direct adapter call.
2. **Make field coupling explicit.** Add face-aware 1D contacts first, followed
   by conservative mesh-to-mesh heat/species transfer, boundary-condition editors
   and field results. Check integrated energy/mass balance and spatial refinement
   against independent solutions before enabling broad CAD-based coupling.
3. **Add persistent solver state and iterative coupling.** Checkpoint/restart
   external engines, carry depleted inventories forward, implement rollback and
   coupling residuals, and expose convergence failures. An independent scheduled
   solve cannot substitute for a stateful transient engine.
4. **Add a reusable validation study.** Run timestep, exchange-step and mesh
   refinements; compare selected observables; record conservation residuals,
   solver/data versions, inputs, seeds and benchmark discrepancies. Tolerances
   should be attached to the engineering question and relevant state scales.
5. **Extend breadth on that foundation.** Spatial neutronics, enclosure
   radiation, load-history fatigue, correlated uncertainty and nested studies
   are useful next additions. Each needs an independent reference test and
   explicit applicability limits alongside its implementation.

## Verification performed for this review

- Seven new backend-connection regression tests pass.
- The existing 19-group baseline passed 18 groups in the sandbox; the GUI group
  could not initialize Tcl/Tk there. The full existing GUI widget test passes
  when run outside that restriction, ending with `ALL SETTABLE`.
- The expanded 20-group suite was run after the connection changes: all 19
  non-GUI groups pass; the GUI group has the same sandbox restriction and passes
  separately outside it. No physics regression failures were reported.
- The real Cantera test passes: analytical relative error `1.45e-9`, hydrogen
  conservation, a ReactorNet temperature difference of `1.54e-6 K`, and a real
  worker invocation.
- The real CalculiX test passes at 293.15 K and 300 K, including a saved study
  reopened, compiled, wired and executed through the app's study path.
- Prior OpenMC, OpenFOAM, CALPHAD and Geant4 verification is documented in
  `ENGINE_INTEGRATIONS.md` and `SCIENTIFIC_VALIDATION.md`; those expensive native
  cases were not re-run as part of this review. Their previous results must not
  be interpreted as fresh verification here.

For an existing native-engine study, launch `launch_with_engines.ps1`, open the
study in **System model**, and double-click its engine on the method review to
select the **Solver connection JSON**. Use **Check**, review the run plan, then
run. This configures a solver case; it does not automatically translate arbitrary
app geometry into that solver's native case.
