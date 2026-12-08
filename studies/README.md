# Twenty-two systems, and seven other ways to ask

Each file carries a study *and* the system it is about - the
geometry, what fills every body, the reaction set, any motions, and
every constant set on every method. Nothing has to be re-entered.

**To run one:** open **Multiphysics**, choose **Open**, pick a file,
then walk forward to the contract page and press Run. The geometry
arrives with it.

Regenerate them all with `python scenarios/export_studies.py`.

| | File | System |
|---|---|---|
| 1 | `01_msr.json` | Molten salt reactor on load-follow |
| 2 | `02_fusion.json` | Fusion divertor and breeding blanket |
| 3 | `03_repository.json` | Geological repository, 100 000 years |
| 4 | `04_proton_therapy.json` | Proton therapy, 30 x 2 Gy |
| 5 | `05_dry_cask.json` | Spent fuel dry cask, 100 years |
| 6 | `06_battery_runaway.json` | Battery pack runaway, 3 mm barrier |
| 7 | `07_solid_state.json` | Solid-state cell at 20 A/m2 |
| 8 | `08_electrolyzer.json` | PEM electrolyser, ten years |
| 9 | `09_wind_farm.json` | Wind farm at 4 diameters |
| 10 | `10_gas_turbine.json` | Gas turbine hot section at 1750 K |
| 11 | `11_heart.json` | Cardiac conduction, 2 uM blocker |
| 12 | `12_implant.json` | Hip implant, fifteen years |
| 13 | `13_bioreactor.json` | Fed-batch bioreactor |
| 14 | `14_lpbf.json` | Laser powder bed fusion, 90 W |
| 15 | `15_chip.json` | Advanced-node chip, five years |
| 16 | `16_quantum.json` | Cosmic ray on a quantum processor |
| 17 | `17_pressure_vessel.json` | Pressure vessel, forty years |
| 18 | `18_hypersonic.json` | Reentry heat shield |
| 19 | `19_satellite.json` | Satellite, eight-year mission |
| 20 | `20_ev_crash.json` | Electric vehicle, crash to fire |
| 21 | `21_lifetime_farm.json` | Wind farm: how long do the blades last |
| 22 | `22_map_wind.json` | Wind farm: fatigue across the wind range |
| 23 | `23_sensitivity_farm.json` | Wind farm: what moves the answer |
| 24 | `24_uncertainty_farm.json` | Wind farm: how sure is the life |
| 25 | `25_bound_farm.json` | Wind farm: the worst corner |
| 26 | `26_optimise_farm.json` | Wind farm: the gentlest duty that works |
| 27 | `27_converge_plate.json` | Cooled plate: physics answer or mesh answer |
| 28 | `28_coupled_pin.json` | Fuel pin: Monte Carlo heating and finite-element temperature, both ways |
| 29 | `29_uncertainty_pin.json` | Fuel pin: its heating and its temperature, sampled over its power and its conductivity |

## What these are, and are not

Each is one representative case. The scenario scripts in
`scenarios/` sweep them - over barrier thickness, firing temperature,
drug concentration, laser power - and print the comparison, which is
where the interesting answer usually is. A study file holds one run
because that is what the app opens.

The constants are handbook and textbook values, chosen to put each
mechanism in its right regime rather than to describe any particular
alloy, cell, patient or machine. They are all editable: double-click
any method on the review screen and its settings are there, with
units and ranges.

Some of these clocks are long. The repository runs a hundred thousand
years and takes a few minutes; the pack runaway and the crash solve a
stiff exotherm and take longer still. The shorter ones - the wind
farm, the turbine, the chip, the vessel - finish in seconds.

The fuel pin, 28, is computed by solvers the app drives rather than
by its own methods: OpenMC in WSL, preCICE, gmsh and scikit-fem. It
opens anywhere, and runs where those are installed - the app names
whichever is missing before anything starts. ENGINE_INTEGRATIONS.md
says how each is installed.
