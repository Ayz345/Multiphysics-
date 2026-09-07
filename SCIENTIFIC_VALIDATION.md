# Numerical accuracy and scientific validation

The system workspace combines specialist transport with reduced physical models.
It cannot represent every complex system. Passing the checks below verifies
specific equations and software contracts; it does not establish experimental
validity for an arbitrary study. Catalogue method tiers describe implementation
and assumptions, not an accuracy certificate.
New specialist connections and their distinct installation/verification status
are documented in [Engine integrations](ENGINE_INTEGRATIONS.md).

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

Run from the repository root with Python and the project's dependencies:

```powershell
$env:PYTHONPATH=(Get-Location).Path
python tests/run_all.py
python scenarios/run_all.py
python tests/check_geant4_transport.py tests/transport_validation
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
```

`check_openmc_api.py` deliberately stops before the transport executable;
`check_openmc_transport.py` runs it, through a WSL distribution, and checks the
normalization against two physical bounds — deposited power against injected
power, and the reported flux against the uncollided flux implied by the same
data library. `check_openmc_criticality.py` compares Godiva against its ICSBEP
benchmark eigenvalue and measures a Doppler coefficient on an LEU pin cell;
`check_openfoam_couette.py` compares a shear flow against its exact solution.

`check_openmc_depletion.py` burns a pin cell and decays a caesium sample. Only
the decay half has a closed form; the burnup half is checked against a balance
— the uranium destroyed against the fissions the released energy requires —
which is a consistency argument, not a benchmark.

All five bridges now have a real solver run. What each establishes is that the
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

- Many domains are lumped or empirical. Spatial resolution, constitutive laws,
  material provenance, boundary conditions and calibration must fit the intended
  application. Live transport snapshots do not create a general reacting-flow,
  deforming-solid or continuum multiphysics solver.
- External coupling holds exchanged values between updates. There is no implicit
  iterative external coupling or demonstrated global order for every combination.
  Perform exchange-step convergence studies for strongly coupled problems.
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
