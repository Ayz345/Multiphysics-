# Native solver integrations

Four native bridges are implemented in `g4native.py`: Cantera, OpenMC,
CalculiX (`fem`) and OpenFOAM (`cfd`). They prepare native input, invoke the
solver and read native output; they do not require a user-written JSON wrapper.
The existing generic command/table/formula overrides remain compatible.

Implementation is not the same as installation or physical validation. In this
workspace, Cantera 3.2.0 is installed in `.venv-engines` and has been tested with
real calculations. CalculiX 2.23 has also been installed locally under
`tools/solvers/calculix` and passed real elastic/thermal comparisons. OpenMC and
OpenFOAM transport/flow runs still require a working native or Docker runtime;
their format/conversion tests alone are not real-solver verification. Serpent
and CALPHAD are not implemented by these changes.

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

This bridge does not implement depletion, isotope feedback from chemical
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

Each invocation solves a fresh **reference case**. It does not continue a CFD
checkpoint across global time steps. Use it for independent response solves or
precomputation; do not interpret repeated runs as a continuous transient CFD
trajectory. This bridge does not yet transfer a moving interface or mesh fields
between solvers.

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

Real OpenMC/OpenFOAM Docker solver runs remain **unverified**. Their image pulls
failed with EOF at `production.cloudfront.docker.com`; fetching the same image
metadata URL directly from Windows also returned a connection reset. Docker
login did not resolve the earlier download failure. The passing `hello-world`
test establishes basic runtime operation, not solver availability or scientific
validation. No new WSL distribution or Windows feature was installed.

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

The native contract tests use labelled synthetic OpenMC/CalculiX/OpenFOAM outputs
to exercise parsers, units and failure behaviour. The full suite passed all 18
groups; the added GUI configuration checks also passed. Real Cantera verification
and CalculiX verification are separate as described above. Real OpenMC and
OpenFOAM runs remain unverified until their runtimes and required data are available.
The final targeted native suite has 14 passing tests, including container mount
isolation, engine-only studies and external-temperature coupling into internal
domains. Cantera, CalculiX and the OpenMC Python API were rechecked after the
container transport changes.
