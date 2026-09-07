# Native solver integrations

Five native bridges are implemented in `g4native.py`: Cantera, OpenMC,
CalculiX (`fem`), OpenFOAM (`cfd`) and pycalphad (`thermo`). They prepare native
input, invoke the solver and read native output; they do not require a
user-written JSON wrapper. The existing generic command/table/formula overrides
remain compatible.

Implementation is not the same as installation or physical validation. All five
are now installed on this machine and all five have been run for real.

| bridge | installed here | real solver run | checked against |
|---|---|---|---|
| Cantera | 3.2.0, `.venv-engines` | yes | its own ReactorNet, and an analytical rate |
| CalculiX (`fem`) | 2.23, `tools/solvers` | yes | the uniform elastic/thermal solution |
| pycalphad (`thermo`) | 0.11.2, `.venv-engines` | yes | the lever rule, and two SGTE melting points |
| OpenMC | 0.16.0, WSL Ubuntu 24.04 | yes | the Godiva criticality benchmark |
| OpenFOAM (`cfd`) | 2506, WSL Ubuntu 24.04 | yes | the exact Couette solution |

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

## CalculiX solid mechanics

`examples/engines/calculix.json` uses a self-contained `.inp` deck with a cubic
elastic block, displacement loading and thermal expansion. Its SI mesh is one
cubic metre and must be matched to `Body`; it is a connection example, not a
representative component design.

`{{temperature:Body}}` and other `{{quantity:Region}}` tokens inject numeric
current inputs. `{{t0}}` and `{{t1}}` are also available. Unknown/nonfinite inputs
fail. External `*INCLUDE` files are currently rejected; supply a self-contained
deck. The adapter invokes `ccx -i job` and reads native `.dat` output from
`*NODE PRINT` and `*EL PRINT`.

Map output quantity and region to a printed set. Supported scalars: von Mises
stress from six stress components, equivalent deviatoric strain
(`sqrt(2/3 e_dev:e_dev)` using tensor shear components), displacement magnitude and temperature.
Choose `max`, `min`, `mean` or `sum` reduction deliberately. `scale` is mandatory
and converts native units to SI; `offset` supports temperature conversion.
Stress defaults to the maximum over printed integration points. A simple mean
is not a volume-weighted mean. Full field transfer and remeshing are not supplied.
The native input/output keywords are documented in the
[CalculiX manual](https://www.dhondt.de/ccx_2.22.pdf).

Real verification with CalculiX 2.23:

```powershell
.venv-engines/Scripts/python.exe tests/check_calculix_integration.py
```

The imposed axial strain is 0.001, Young's modulus is 210 GPa, Poisson ratio
is 0.3 and thermal expansion coefficient is 12e-6/K. Calculated von Mises
stress was **210 MPa at 293.15 K** and **192.738 MPa at 300 K**. Both stress
and equivalent strain agreed with the uniform analytical solution within the
test's 2e-5 relative tolerance. This verifies a simple linear element and
temperature transfer, not nonlinear contact or a complex component mesh.
`examples/engines/calculix_study.json` was also saved, reopened, compiled and
run through the same path used by the app; its final stress matched 192.738 MPa.

## OpenFOAM fluid mechanics

`examples/engines/openfoam.json` includes a small cavity case for OpenCFD-style
`blockMesh`/`icoFoam` installations. Supply `control_signal@Body` numerically as
the lid speed in m/s. Match the body to the case's 0.1×0.1×0.01 m domain. The
example reads mean gauge pressure; kinematic pressure is converted to Pa with
the explicitly assumed density 1000 kg/m³. It is not a flow convergence benchmark.
OpenFOAM distributions differ; its function-object and solver dictionaries must
be checked against the installed distribution before use.

The adapter copies only `0`, `constant` and `system` into a fresh case, renders
the listed `templates`, then runs each array in `commands`. The native
function-object output mapping names a `postProcessing` file, zero-based
numeric column (column 0 is time and cannot be selected), SI `scale`, and optional
`offset`. Rows must be finite and ordered and reach `end_time`. Vector parentheses
are flattened; explicitly choose the intended component. Function objects must
compute the requested averages/fluxes; a wall heat-transfer coefficient is not
inferred from pressure or velocity alone.
See the official [OpenFOAM surfaceFieldValue documentation](https://doc.openfoam.com/2306/tools/post-processing/function-objects/field/surfaceFieldValue/)
for surface averages and flux reductions when configuring additional outputs.

### Real verification: Couette flow

`examples/engines/couette/` is a case with an exact answer, which the cavity
does not have. Planar Couette flow - a gap between a moving plate and a
stationary one, cyclic along the flow - has the steady profile u(y) = U·y/h,
and the volume average of a linear profile is its midpoint value. So the mean
velocity is **U/2 exactly**, independent of the mesh.

```powershell
.venv-engines/Scripts/python.exe tests/check_openfoam_couette.py
```

On this machine, with OpenFOAM 2506 through WSL: mean velocity
**0.500000000 m/s** against the exact 0.5, a relative error of **8e-13**;
exactly linear in the lid speed; the reported figure recomputed from the
function object's own file times the stated scale; and a case asked to reach
a time it does not reach is refused rather than reported from its partial
result.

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
trajectory. This bridge does not yet transfer a moving interface or mesh fields
between solvers.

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

External feedback is explicit at the existing exchange cadence. Direct cyclic
external dependencies remain rejected; no implicit external convergence loop
has been added. No OpenMC, CFD or FEM result is experimentally validated merely
by passing these software contracts.

Validation commands:

```powershell
.venv-engines/Scripts/python.exe tests/test_native_engines.py
.venv-engines/Scripts/python.exe tests/run_all.py
```

The real-solver checks are separate, deliberate, and need whatever each solver
needs:

```powershell
.venv-engines/Scripts/python.exe tests/check_cantera_integration.py
.venv-engines/Scripts/python.exe tests/check_calculix_integration.py
.venv-engines/Scripts/python.exe tests/check_calphad_integration.py
.venv-engines/Scripts/python.exe tests/check_openmc_api.py
.venv-engines/Scripts/python.exe tests/check_openmc_transport.py
.venv-engines/Scripts/python.exe tests/check_openmc_criticality.py
```

The last one is slow - three eigenvalue calculations, several minutes each.

The native contract tests use labelled synthetic OpenMC/CalculiX/OpenFOAM outputs
to exercise parsers, units and failure behaviour. Real Cantera, CalculiX and
CALPHAD verification are separate as described above. Real OpenMC and OpenFOAM
runs remain unverified until their runtimes and required data are available.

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
