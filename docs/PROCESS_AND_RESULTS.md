# Process and results

This page is the history of the work so far: how it was done, where it
started, what each stage set out to do, what was built and measured, and what
is still open. Directions the project may take next are in
[Future plans](FUTURE_PLANS.md). Every number here is traced to a record, as
written there or rounded from it; its source is named beside it, and
[About the records](#about-the-records) says what those names point to.

## How the work was done: a multi-agent workflow

- **Multi-agent orchestration.** By stage 8, three AI agents with separated
  duties: orchestration, implementation, independent verification. The
  earlier stages were built as the workflow grew, with review added stage by
  stage.
- **Human direction.** The project owner set the direction, and made the
  decision wherever a stage closed short of its Done when.
- **Message-bus coordination.** From mid-October 2026, in stage 7b's last
  week, and so from stage 8 on, the agents worked through a file-based
  message bus; every decision and result was written to a record.
- **Pre-registered runs.** From stage 8 on, each run of record's statement was
  sealed by its sha256 hash before the run.
- **Independent review, added stage by stage.** Review began at stage 2, on
  or after a stage's close; from stage 6 to stage 7b each milestone was
  reviewed before its stage closed, and stage 8 closed after two review
  rounds; reviews also re-made results on their own.
- **Test-first engine changes.** From stage 8 on, the code a run of record
  stands on first failed a test on its parent's code, then passed.
- **No fitting.** From stage 8 on, nothing was fitted to the measured curve; a
  comparison gives a yes or a no about the model's form, never a pass or a
  fail.

Each point is stated in full, with its sources, in the paragraph below.

The project was built under the project owner's direction and grew into a
multi-agent AI workflow. By stage 8 it ran as three AI agents with separated
duties - an orchestrating agent that set each piece's scope and conditions
and recorded each decision, an implementation agent that built and ran each
piece, and an independent verification agent that reviewed it -
coordinating through a file-based message bus, with every decision and
result written to a record. The bus's message archive begins in mid-October,
in stage 7b's last week (the workflow's message archive; notes l.4093-4111,
l.4249, l.3649). Before it, the notes name a deciding role in stage 0's
section and a reviewing role from stage 5d (notes l.155; l.1341, l.1431), and
review was added stage by stage: it began at stage 2 and, to stage 5, came on
or after a stage's close (notes l.366-367, l.501-502, l.647-648, l.802-803,
l.853-855); the first review before a result was read is stage 5d's (notes
l.1430-1432); from stage 6 to stage 7b each milestone was reviewed before its
stage closed (notes l.1649-1655, l.2366, l.2395, l.2806, l.3079, l.3419,
l.3488, l.3861-4189). Stage 8 closed after the verification agent's two
review rounds (`GATE_STAGE8_CLOSED_8.md`), and stage 9b's G-6 result was
recorded after its review (`GATE_S9B_G6_RESULT_RECORD_MSG.txt`); reviews
also re-made results on their own (for example, notes l.853-855, l.1341,
l.2270-2272, l.3302-3306). The project owner set the direction; where a stage
below closed by a decision rather than by its Done when as written, the
decision was the owner's. From stage 8 on, every run whose numbers enter the
record (a run of record) followed a pre-registered protocol: its statement -
what will be run, what will be read and what each answer will mean - was
sealed by its sha256 hash before the run; nothing was fitted to the measured
curve, and the model's parameters were frozen per run of record and named;
the code a run stands on was changed test-first: it first failed a test on
its parent's code, then passed; the model's answer (S), the experiment's
data (D), their difference (E = S - D) and the validation uncertainty
(u_val) were kept apart; and a comparison gives a yes or a no about the
model's form, never a pass or a fail (notes l.4435-4437, l.4989-4992; notes
l.4761-4764, l.4831-4838). Three test tiers ran at each stage's close:
`tests/run_all.py` (the regression groups), `scenarios/run_all.py` (the
scenarios), and `tests/run_engines.py` (the checks that drive the real
solvers).

## Where it started

Measured on the working tree when the work began; the notes in brackets are
the later readings the same table carried.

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

(The table is notes l.34-45, copied as written.)

The app was a lumped-parameter system simulator. The four layers that would
have to change to carry a field were the scalar port, the 1-D field, the
pure-Python dense core, and the bridges that reduce a finite-element result
to a single number on the way out (notes l.47-52). The direction taken: keep
the orchestrator, the catalogue and the study types; replace the exchange bus
so it can carry mesh fields; and let real solvers own every PDE - a
temperature field in a 3-D body is computed by an external solver or an
adopted finite-element library, never by code written here (notes l.58-67).

## The work so far, stage by stage

Each stage below says what it set out to do (its "Done when"), what was
measured at its close, and what it left open. Where a stage's close is not
its Done when as written, that is said.

### Stage 0 - Clear the desk (done 14 September 2026)

**Done when** one command reports the state of all six bridges; the first
screen is the System workspace; and the qualification table tells "resolved"
from "nothing to resolve" and names the governing assumption (notes
l.169-172). **Done**: all three hold (notes l.174).

- `python tests/run_engines.py` runs the 20 `check_*.py` files, each under
  the interpreter that has its solver; on the machine of record 15 of 15
  solver checks passed (notes l.178). A check is skipped only when what it
  needs is not there; a check whose solver is there and fails is a failure,
  and the runner exits 1 (notes l.179).
- The sweep over the shipped studies says per file whether it was refined: 1
  refined, the plate, and 26 lumped, whose bands are time-step error limited
  by the lumped-body assumption (notes l.181).
- Suites: `run_all.py` 46 of 46; 22 scenarios with 153 checks; 27 of 27
  qualified study files (notes l.182).
- Beyond the plan: the side channel stopped publishing false shapes; the 19
  recorded "profiles" that went were laid out along a depth that is not there
  (notes l.186-193).

### Stage 1 - NumPy and SciPy in the core (done 14 September 2026)

**Done when** the 320-cell sweep that took 24.8 s finishes under 1 s, a
10,000-cell 1-D problem runs at all, and `test_equiv.py` still says
`EQUIVALENT` (notes l.216-218). **Done** (notes l.220).

- The 320-cell plate, 200 s simulated: 24.8 s before, 0.60 s after, with the
  same 798 / 5 accepted and rejected steps; the worst relative difference in
  any cell against the code before, 9.4e-14 (notes l.224-226).
- The 10,000-cell plate: refused before (capped at 400 cells); 14.9 s after
  (notes l.227). `run_all.py` 42 of 42 before, 43 of 43 after (notes l.229).
- Left open: a Jacobian's structure is used only where every domain in a
  model declares one; at 10,000 cells, `CoupledModel.outputs` takes 23 of 42
  seconds (notes l.273-282). The indicator did not move: the most capable
  shipped study still advanced 41 states (notes l.266-269).

### Stage 2 - Make the port polymorphic (done 14 September 2026)

**Done when** a block can declare a temperature field output and another
block consumes it with no reduction in between, and all 27 shipped studies
produce the same numbers (notes l.297-299). **Done** (notes l.301).

- The cooled plate publishes its wall's 20 cells on a profile port, received
  bit for bit by a block wired to it (notes l.305); all 27 studies identical
  in every final number, recorded field, sample count and step count (notes
  l.306); the OpenMC coupled loop closes through a declared profile wire in
  the same 5 sweeps (notes l.307).
- Cost: 380.1 s against 373.6 s for all 27 studies, +1.7 % (notes l.308).
- A later check of the stage found four contracts declared and not enforced;
  all four were enforced, and `run_all.py` passed 46 of 46 and
  `run_engines.py` 20 of 20 (notes l.366-383).
- Left open: the side channel stayed as a fallback, and a profile is still
  one line through one body (notes l.358-362).

### Stage 3 - Give fields a geometry (done 15 September 2026)

**Done when** two solvers holding different meshes of one body exchange a heat
flux and the integrated power balances to solver tolerance (notes l.398-400).
**Done**, in `tests/check_mesh_exchange.py` (notes l.402).

- OpenMC 0.16 tallies heating over a cylindrical mesh of 1,280 bins through
  the 40 cm fuel pin; CalculiX 2.23 solves conduction on gmsh tetrahedra of
  the same pin, 7,975 nodes and 30,714 elements (notes l.406).
- OpenMC's 14.9679566 W, carried by preCICE 3.4.0 with
  `scaled-consistent:rbf`, arrive as loads on all 7,975 nodes summing to
  14.9679566 W (notes l.407). The carry's balance is at rounding (0.0 or
  1.2e-16), CalculiX's own `energy_balance` 1.35e-9, and the interpolation's
  integral was 0.537 % low before it was scaled (notes l.408).
- preCICE was evaluated before anything was written, and adopted (notes
  l.413-417). Conservative mapping put 26 % to 65 % RMS error on the density
  at interior nodes and, carried into CalculiX, a peak temperature rise of
  3.4 K against 1.4 K - lumps of heat, not physics - so a third constraint,
  `scaled-consistent`, was added (notes l.459-467).
- Suites: `run_all.py` 47 of 47; `run_engines.py` 21 of 21; all 27 studies
  identical (notes l.410-411).
- Left open: heat went one way only; a moving body is not re-meshed (notes
  l.490-495).

### Stage 4 - Stop reducing in the bridges (done 16 September 2026)

**Done when** a CalculiX run's von Mises field can be probed at a location,
and asking for its maximum is visibly a choice recorded in the study file
(notes l.537-538). **Done**, in `tests/check_calculix_field.py` (notes
l.540).

- A quarter of a thick-walled tube under 100 MPa, 53,180 tetrahedra on
  10,542 nodes, comes back as the stress tensor, the von Mises stress and the
  displacement at every node (notes l.544). The probe mid-wall gives
  1.07364e8 Pa against Lamé's 1.07917e8, -0.51 % (notes l.545); the maximum,
  named `"reduce": "max"` in the study file, is 2.37291e8 Pa, +1.70 % against
  Lamé at the bore (notes l.546); the displacement is within 0.49 % at every
  node, and the mean stress over the bore 4.67 % low (notes l.547).
- OpenFOAM: Couette flow's mass flow from the outlet patch's face fluxes,
  0.005 kg/s against the exact value to 2.7e-13 (notes l.548). OpenMC: the
  pin's heating now carries the deviation of a tally over the whole body,
  0.0722 W, where the old quadrature sum said 0.0783 W (notes l.550); a
  temperature on 3,973 tetrahedra reaches the pin's 8 transport cells within
  0.21 K of a linear field's exact slice means (notes l.551).
- Suites: `run_all.py` 48 of 48; `run_engines.py` 23 of 23 (notes l.552).
- Left open: the side channel was not retired; OpenFOAM's cell fields are
  not read; quadratic CalculiX elements are refused (notes l.630-643).

### Stage 5 - Adopt one general finite-element backend (done 17 September 2026)

**Done when** the three spatial domains (heat, species transport, current) are
one assembly, their regression numbers are unchanged, and the same code runs
at ndim = 3 (notes l.695-696). **Done** (notes l.698).

- `scikit-fem` 12.0.2, adopted as `g4fem.py`; DOLFINx and MFEM were not
  reached (notes l.703).
- At ndim = 3, a held slab is a straight line at every vertex to 2.8e-12 K
  across 300 K (notes l.706); against CalculiX on one gmsh mesh of a tube,
  5,158 nodes and 23,545 tetrahedra, the two agree at every node to 5.0e-5 K
  at 700 K (notes l.707). It is slower, and said so (notes l.708).
- Two old answers changed, each to the closed form: a current through a
  tube's wall had put its resistance 28 % low (0.116 Ohm against 0.161)
  (notes l.748-753).
- Linear elasticity was not collapsed into the backend; it stays with
  CalculiX (notes l.772-775, l.845-848).
- Lines of code went up, not down: `g4fem.py` was 795 lines at the stage's
  end, 1,057 after the later repairs; what went down is the number of places
  that write a discretisation, from three to one (notes l.794-798).
- The DOLFINx trigger, measured later: a steady solve took 5.4 s at 27,435
  points and 102 s at 98,328 (notes l.683-686).
- Suites after the later repairs: `run_all.py` 51 of 51; `run_engines.py`
  25 of 25 (notes l.900-902).

### Stage 5b - Retire the side channel (done 18 September 2026)

**Done when** the side channel's three uses move to declared ports and nothing
in production reads it, and every engine-coupled check runs with its loops,
relaxation, rollback, restart and ledger unchanged (notes l.922-935). **Done**, in `tests/test_explicit_shapes.py` (notes
l.937).

- A test reads every module of the app and finds no reader of the side
  channel (notes l.946). Of 21 engine checks compared line by line against
  the code before, 17 were identical; two differ in the last digits of a
  residual, as two runs of the old code do, and two differ by what they
  print or by their own run-to-run scatter (notes l.948).
- Suites: `run_all.py` 51 of 51, the new group's 21 tests of which 15 fail on
  the code before; `run_engines.py` 25 of 25; the 27 studies and the 21
  domain cases identical (notes l.949-950).
- Left open: a shape that moves between two engine calls needs the engine
  called more often (notes l.1007-1010).

### Stage 5c - Ship the first coupled study (done 19 September 2026)

**Done when** study 28 runs from the app with OpenMC and a finite-element
solve closing a two-way loop, its balances are recorded, the 27 older
studies are identical, and the indicators move (notes l.1041-1044).
**Done**; the indicators moved for the first time (notes l.1046-1049).

- `studies/28_coupled_pin.json`: a 40 cm UO2 pin, 4.9 % enriched, radius
  0.41 cm; OpenMC's heating on 1,280 bins, carried by preCICE onto 7,975 nodes
  (notes l.1053). OpenMC's 4,027.98 W arrive whole (notes l.1055).
- The loop closes in 3 sweeps, residual 0.0105 against 0.02 (notes l.1056).
  The return leg shows in k - -368 to -550 pcm between a uniform 900 K and
  the solved field, 4 to 7 sigma - and not in the heating's shape, which
  moved by less than its noise (notes l.1058).
- The carry's scale was 1.0054: the interpolation left the integral 0.54 %
  low before it was corrected (notes l.1059). Goals: mean 1,020.83 K, hottest
  node 1,288.24 K, k 1.17615 (notes l.1060).
- Indicators: 2,502 unknowns solved in study 28 (41 counted the old way);
  1 of 28 shipped studies uses an external solver (notes l.1064).
- Suites: `run_all.py` 53 of 53; `run_engines.py` 27 of 27 (notes l.1065).
- Left open: the accepted answer is one Monte Carlo realisation; a goal on k,
  a quantity no body owns, is accepted and never answered; the shipped mesh
  gives 1,020.83 K where the ladder extrapolates to 1,031.8 K (notes
  l.1167-1191). The pin's two descriptions are 1.64 % apart in volume (notes
  l.1062).

### Stage 5d - A saved study reopens as the study that was saved (done 20 September 2026)

At its start, 14 of the 16 engine examples reopened as a different study, and
4 of them stopped compiling (notes l.1270-1271). **Done when**, for every
shipped study and engine example, open-resolve-save gives the same file,
resolving twice equals resolving once, and the reopened plan equals the saved
one (notes l.1319-1323). **Done** (notes l.1328).

- Over 44 files: one re-resolve gives the same study for 17 at the start and
  44 now; open-resolve-save keeps every stated value for 1 and 44 (notes
  l.1334). A file the app itself would write: 12 of 44 before the last fix,
  44 of 44 after (notes l.1336). The sweep was shown to fail on 29 breakages
  put into the code (notes l.1340).
- Study 28 is within its own run-to-run scatter: two runs of the old code
  differ by 8.7e-15 of k (notes l.1342).
- Suites: `run_all.py` 55 of 55; `run_engines.py` 27 of 27 (notes l.1343).
- Left open: the recommender could still pick methods the compiler refuses
  (13 known cases, carried to stage 6) (notes l.1506-1509).

### Stage 6 - Close the geometry-to-solver loop for real bodies (done 21 September 2026, as its Done when is written)

**Done when** a user imports a real CAD part, paints a boundary condition on a
face and runs it, with no solver case written by hand; and a two-body
assembly runs with its interface named once and used by both sides (notes
l.1606-1608). **Done as its first part**; three of its bullets moved to
stage 6b (notes l.1610-1618).

- A STEP part with nine faces, two named and held at 310 K and 300 K, 150 W
  inside: 1,466 nodes, hottest node 319.8 K (notes l.1622). A hollow cylinder
  from a STEP file: every one of 6,257 nodes within 2.49 K (1.25 % of the
  span) of the closed form (notes l.1623).
- Two slabs sharing one face: the shared face 312.107 K against the closed
  form's 312.121 (notes l.1629); the linear body's own balance is the closed
  form's 14.55 W to 0.31 % (notes l.1630).
- Suites: `run_all.py` 58 of 58; `run_engines.py` 29 passed (notes l.1637).
- Left open: two solvers iterating across an interface (stage 7b); no part
  from another CAD system has been through the importer (notes l.1724-1744).

### Stage 6b - The rest of the geometry loop (done 24 September 2026)

Three pieces stage 6 did not need; the stage had no Done when of its own
(notes l.2468-2470). One paragraph per milestone:

- **The recommender goes back** (M1): all 15 cases where it picked a method
  the compiler refuses now go back (notes l.2474).
- **Seeded zeros** (M1b): every door's seeded zero or blank read as the
  catalogue says; study 07 no longer publishes a NaN margin (notes
  l.2475-2476).
- **Two descriptions of one body** (M2): study 28's slices by OpenMC's own
  volume, 21.1101 ± 0.011 cm3 against 21.1241, -0.066 %, 1.3 sigma. DAGMC was
  measured and not adopted: -137 ± 62 pcm at 1.5 mm and +5 ± 64 at 0.75 mm
  against an equal-volume CSG cylinder, 3.8-4.1x slower (notes l.2477-2478).
- **A part's place** (M3a, M3b): every reader of a geometry's volume list
  goes through one module - 62 readers in 13 modules; a body is solved where
  it is drawn (notes l.2479-2480).
- **Repeated geometry** (M3c): a body written once and placed by a rule; one
  rule for every name a study states, 474 names in 49 files (notes l.2481).
- Suites: `run_all.py` 64 of 64; `run_engines.py` 31 of 31 (notes l.2485).
- Left open: DAGMC's adoption was left to the project owner; a body placed
  away from its own origin under a transport engine is refused (notes
  l.2566-2569).

### Stage 7 - Field-aware results, goals and criteria (done 4 October 2026)

**Done when** a study can ask "where did the maximum occur", "how much
material exceeded the limit" and "how long was this surface too hot", the
`converge` study type can refine a spatial knob, and the size at which each of
wire, mapping, backend and store stops being practical is measured (notes
l.2618-2622). **Done**, each clause held by something that is run (notes
l.3496-3500).

- **A goal on a field** (M1): put as field questions, 8,911 of the 10,551
  goals a person could add to a shipped file were refused where the compile
  wires a goal to its field; a go-back mended none that answers. What is left
  is a question to the user that names what would answer (notes
  l.2693-2697, l.3533).
- **The questions a field is for** (M2): study 28 publishes where its
  maximum is, 1288.24 K on the axis at z = -10.7 mm (notes l.3506); the time
  a face stood too hot, within 0.37 s of the closed form (notes l.3516); a
  mesh ladder, 1433.96 ± 11.22 K against the closed form's 1426.31 K (notes
  l.3519-3520).
- **Fields at a size that matters** (M3): VTKHDF was chosen after four
  candidates were measured (notes l.3536). At 1e6 points: the wire as JSON
  64.6 s, with its file 52.1 s; the mapping's first carry 132 s; `g4fem`'s
  `spsolve` already 95.5 s at 98,328 points; a store of five snapshots 64.5 s
  (notes l.3537). Corrected later: the mesh's validation time at 1e6 points
  is bimodal on the machine of record, so "the file's wire under a minute at
  1e6" holds in the fast mode only (notes l.3543-3551).
- Suites: `run_all.py` 67 of 67; `run_engines.py` 33 of 33 (notes l.3540).
  An audit of the Done when held on a clean export, and the stage was closed
  (notes l.3634-3639).
- Left open: no saved run (stage 7b's); no comparison of two runs at a place;
  no DOLFINx; no transient 3-D solver of the app's own (notes l.3608-3621).

### Stage 7b - Fluids that are a field, and fluids that are a network (closed 17 October 2026)

**Done when** (field) a heated solid in a channel flow runs as one saved
study with OpenFOAM and a solid solver coupled implicitly at a named
interface, the two heats agree in the balances, and the interface
temperature is checked against a published case; and (network) a closed loop
with a heated and a cooled leg reaches the circulation rate the closed form
gives, from a model nobody here wrote the equations of, with a rejected step
rolled back (notes l.3762-3769). **Met, both halves** (notes l.3771). At the
close, on a clean export: the solver tier 37 of 37, `run_all.py` 95 of 95
(notes l.3651-3653).

- **The field half** (M2): two OpenFOAM participants, coupled implicitly by
  preCICE, on preCICE's flow-over-heated-plate tutorial at Vynnycky et al.
  1998's Fig. 8(a) conditions (notes l.4125-4132). Against the paper: the
  interface temperature theta_b inside 0.016 at 17 of 41 x, with
  disagreements named, the largest at the leading edge, -0.098 (notes
  l.4143-4147); the heat out of the solid against the heat into the fluid,
  -1.5e-7 at the end (624.58 W each), with 717 start-up windows above 1e-4
  (notes l.4149-4152); Table 1, the fluid alone, C_d Re^1/2 1.642 against
  1.482 (+10.8 %) and Nu-bar/(Re Pr)^1/2 1.133 against 1.035 (+9.5 %),
  disagreements (notes l.4153-4155).
- **The network half** (M3): a Modelica.Fluid loop exported by OpenModelica
  as an FMU and adopted through FMPy, 40 states stepped by the app's
  integrator; a rejected step re-taken within 1.3e-13 of never having been
  taken; on the steady stretch the flow is the circulation rate buoyancy
  against the library's laminar friction gives, to 6.5e-6 (notes
  l.4267-4276).
- Left open: an FMU with events is refused (a valve that closes would never
  switch), and so is a two-phase water case (notes l.4276-4285); whether
  either example becomes a shipped study is left to the project owner (notes
  l.4332-4336).

### Stage 8 - The flagship scenario (closed 25 October 2026 by the project owner's decision; its Done when was not met as written)

The experiment was chosen before the scenario was built: the KRUSTY
heat-pipe microreactor's warm-critical experiments (NCERC, 2017-18), whose
15-cent free run records the fission power and the fuel's thermocouples as
the fuel heats, expands and turns the power over (notes l.4357-4364). The
papers: Poston, Gibson, McClure and Sanchez, "Results of the KRUSTY Warm
Critical Experiments", Nucl. Technol. 206 (2020), doi
10.1080/00295450.2020.1727287; and Poston, Gibson, Godfroy and McClure,
"KRUSTY Reactor Design", same issue, doi 10.1080/00295450.2020.1725382 (notes
l.4365-4370). **Done when** a single study file drives three external
solvers and the internal domains simultaneously, and its result is a field you
can probe (notes l.4425-4426).

- **The transport geometry follows a displacement** (M1): CalculiX's free
  thermal expansion of a sphere matches the closed form at all 1,222 nodes to
  8.3e-7 of the largest (notes l.4446-4448); Godiva built from the app's own
  sphere gives the hand-written model's k, 0.999435 +/- 0.000465 both (notes
  l.4452-4454); expanded freely by 1 %, the followed sphere's k equals the k
  of the sphere written at the closed-form dimensions (0.983339 both), and
  the unexpanded sphere stands 26.9 sigma apart (notes l.4463-4468).
- **KRUSTY from the open papers, untuned** (M2): 49 bodies, nineteen numbered
  assumptions, nothing tuned (notes l.4475-4477); a comparison with the
  authors' own calculations is two calculations compared, never validation
  (notes l.4478-4480). The platen closed: k 1.025669 +/- 0.000225 (notes
  l.4481). The model crosses 1 at 11.924 in, beside Fig. 8's 11.892 (notes
  l.4484-4485). Against measured critical configurations, the shim pan at
  the twelve-inch mark: +27.4 +/- 3.6, +26.3 +/- 3.4 and -21.1 +/- 3.3 cents,
  the measured slope reproduced; on the platen, the slope missed (4.7u)
  (notes l.4488-4492). The fuel's feedback at 1093 K: -123.9 +/- 4.6 cents
  with the pipes fixed and -137.8 +/- 4.9 with them following, beside the
  design paper's -148.1 (MCNP); the expansion carries 0.93 +/- 0.05 of it
  (notes l.4499-4503). Running the example found two defects latent in the
  main code, each fixed failing first (notes l.4515-4523); and OpenMC at 32
  threads does not reproduce its own k as a double, so no statement says
  "equal as doubles" for such a k (notes l.4527-4532).
- **The 15-cent free run on one clock** (M3): 60 minutes of model time, the
  paper's 15.7 cents inserted as a step from a balanced start at 1 W
  (notes l.4566-4571). The run of record, R01: the peak 4,331.72 W at 460 s,
  the fuel's maximum 547.35 K, the mid probe 273.02 C, the period at 60 s
  46.83 s against the inhour root's 47.31 s; beside the paper's words (~3.75
  kW, ~220 C, ~50 s): the peak 15.5 % above, the mid probe 53 C above, the
  period 6 % under (notes l.4607-4611). Its bounds, each one input changed:
  the expansion coefficient +2.78 / -6.78 %, the insertion in our own beta
  +11.70 %, and smaller (notes l.4705). The clock's arithmetic: 2,176
  judged, FAIL 0 (notes l.4706).
- **The close**: met - a single study file, the internal domains, a field
  you can probe, the ledger closed to a bound set before the run. Not met as
  written: "three external solvers ... simultaneously". On the clock ran
  CalculiX and the finite-element backend; OpenMC answered before the run,
  by three files. OpenMC on the clock was measured out: one eigenvalue at a
  5 s step costs 2,587.8 s, so the run's 720 steps take 517.57 h against 8 h
  (notes l.4683-4692). A live OpenMC on the clock became stage 9's first
  milestone (notes l.4694-4697).
- Suites at the close: `run_all.py` 112 / 112; the solver tier 47 / 47
  (notes l.4707). Engine examples that also use an internal domain: 3 of 27
  (notes l.4708).
- Left open: no coolant channel; no chemistry and no depletion; no decay
  heat (notes l.4721-4723).

### Stage 9 - Validation against measured data (closed 29 November 2026 by the project owner's decision; its Done when was not met as written)

**Done when** one scenario's answer is plotted against measured data with a
stated validation uncertainty - against an experiment, not against another
calculation (notes l.4977-4978). The dataset: KRUSTY's 15-cent free run in
Poston et al. (2020), with the paper's own caveats carried into the
validation uncertainty, not into a fit: the thermocouples lag, only one was
well bonded in the 15-cent run, and the experiment was not designed as a
precise benchmark (notes l.4738-4746).

- **A live OpenMC on the clock** (M1; closed 1 November by the project
  owner's decision). "Simultaneously" was defined as OpenMC's live heating
  shape on the clock (Form 1), with live k checks as its validation (Form 2)
  (notes l.4758-4761). The cost probe: Form 1 166.1 s a call; Form 2, k to 1
  cent, 1,236.7 s a point (notes l.4765-4768). The first run of record found
  a k check beyond its bound: at call 6, a miss of -94.98 pcm against 33.63
  (notes l.4789-4792). The cause was a shallow copy that held a moved body's
  cut still, so the transport mass fell (the fuel x 0.99774 at call 6)
  (notes l.4793-4796); the mend's effect was predicted and sealed before the
  new run, S6 = +87.4 +/- 15.0 pcm (notes l.4797-4800). The run of record:
  6 segments of 600 s, 1,892 ok and 0 FAIL in its reader; the k check holds
  at all six points, misses +4.608, +4.851, +13.37, +13.99, +1.846 and
  +0.1457 pcm against bounds of 26.58 to 33.81; S6 = +96.826 pcm, inside the
  predicted band; a remainder E = +10.3 +/- 8.5 pcm is carried, unresolved.
  Beside R01: the peak 4,331.74 W at 460 s, the fuel's maximum 547.23 K, the
  period at 60 s 46.83 s (notes l.4801-4815).
- **The comparison** (M2; closed 17 November 2026 by the project owner's
  decision; record `GATE_M2_CLOSE_RECORD_v3.txt`) (notes l.4829-4830). S is
  M1's run of record; D is Figs. 6, 7 and 9 of the paper read off the images
  by our own digitiser, every read value with its u; E = S - D is set
  against 2 u_val (notes l.4831-4836). On the paper's clock as written (Rule
  A): the peak's time -302.39 s against 162.13 s, no; the period 60 s after
  the lift -10.26 s against 13.82 s, yes - a circular row, since the authors
  took their 15.7 cents from this same period; the good thermocouple's
  maximum +55.45 C against 45.05 C, no; that maximum's time -509.98 s
  against 211.44 s, no (notes l.4843-4849). Peak power and energy have no E:
  the lift is not on a figure that carries the power, and Fig. 7's power has
  no value over 68 of 301 points (notes l.4849-4852). The two rows on a
  shifted clock (Rule B) are not judged (notes l.4852-4855). Its limits, in
  the record's words: the second read is not a blind read; the mesh is
  unmeasured; Rule B's basis outside its decade is unsized; what the good
  thermocouple reads cannot be sized from the paper; and one sealed yes / no
  was changed after the real figures were read (on the first read; on the
  second the row is not judged) (notes l.4871-4882). The close record calls
  this stage's Done when neither met nor not met (`GATE_M2_CLOSE_RECORD_v3.txt`
  sec.4).
- **The heat-pipe piece** (M3; closed 22 November 2026): the eight heat pipes
  as boundary faces of the fuel, from the nuclear-system-test paper's text
  only. The sink step: the undershoot U 580.0 W against the text's 150 W, and
  the excursion 33.0 K against "about 16 C", each a statement about this
  model form; at a mesh of 0.004 m the mesh is not the fix, U* 657 W against
  150 W stands, and the excursion is within (e5 23.50980072282664 K) (notes
  l.4904-4917; `GATE_M3_SC2_RESULT_RECORD.txt`,
  `GATE_M3_S4B_RESULT_RECORD.txt`).
- **The three differences** (M4; closed 25 November 2026; record
  `GATE_M4_CLOSE_RECORD.txt` with `_ERRATA_1` and `_ERRATA_2`). M2's three
  differences outside 2 u_val for the run of record R01 - the peak's time
  -302.4 s, the thermocouple's maximum +55.4 C, its time -510.0 s, against
  2 u_val of 162.13 s, 45.05 C and 211.44 s - were tested in named variants
  (`GATE_M4_CLOSE_RECORD.txt` sec.1). The mesh is not what separates them;
  with the insertion read from the data's period (rho_D 89.5235 pcm) the
  maximum closes to within 2 u_val; with the experiment's starting power as
  well, all three close (`GATE_M4_CLOSE_RECORD.txt` sec.2). Its answer: two
  experiment-side input changes, each on its own axis, together close all
  three. Its limits: named variants, the run of record unchanged - on R01 the
  thermocouple's +55 C stands (`_ERRATA_1` E-1); rho_D is circular for the
  period; the starting power's own u is not in u_val; a within-2-u_val test
  does not show the gap is those changes (`GATE_M4_CLOSE_RECORD.txt` sec.4).
  No cause is claimed in any test (`GATE_M4_CLOSE_RECORD.txt` sec.2).
- **The 30-cent and 60-cent runs** (M5; closed 29 November 2026; record
  `GATE_M5_CLOSE_RECORD.txt` with `_ERRATA_1`). The 60-cent period (the
  text's 74 min) judged once, on one run: E = +508.586938 s (+8.476449 min),
  with two of its u terms not sized, so no "within" sentence; the free part's
  time not judged (no figure gives a time zero); the 446 C peak thermocouple
  not made (the model has no clamp body); the 30-cent run whole not run. On
  both runs of the second loss law the model's period shortens through the
  run, where the text says it was constant at 74 min: a difference of form.
  No cause claimed (notes l.4945-4966).
- The stage closed on M2-M5; its Done when is not called met (notes
  l.4968-4971). What M3 left - the heat pipes as a loop, and the model-form
  gaps - became stage 9b (notes l.4971-4972).

### Stage 9b - The heat-pipe loop and the model-form gaps (closed 2 December 2026 by the project owner's decision; its Done when was not met as written; the gaps work after it closed 7 December 2026)

It set out to model KRUSTY's eight heat pipes and the sink as a loop, in
place of stage 9's boundary faces, against the standing gap of record: the
undershoot U* 657 W against the text's 150 W (notes l.4994-4996). Its
dataset is Poston et al. (2020), "Results of the KRUSTY Nuclear System Test",
Nucl. Technol. 206:sup1, S89-S117, doi 10.1080/00295450.2020.1730673 (notes
l.5012-5015). **Done when** the loop's answer for one of that paper's
transients is plotted against its measured data with a stated validation
uncertainty (notes l.5019-5021).

- **What moved the gap.** A bound on the reflector's feedback moved U by
  +45.27 W, away from the text's 150 W (`GATE_S9B_REFL_RESULT_RECORD.txt`;
  notes l.5025-5026). A lumped mass for the converters (node B) moved U from
  579.99 W to 203.01 W (`GATE_S9B_NODEB_RESULT_RECORD.txt`; notes
  l.5028-5031). The model of record until 6 December 2026 split that mass by
  the pipes' own mass, at a ring length L_r of 0, without decay heat: U
  233.63 W, the minimum P(i*) 1183.56 W at 700 s, the end power P_end
  1417.20 W, not settled (node B still storing 98.67 W), the excursion e5
  20.23 K (`GATE_S9B_NODEBB_RESULT_RECORD.txt`; notes l.5031-5034).
- **The decay heat.** The paper's decay power (with 0.94 of the fission power
  deposited in the fuel: a source's input, not fitted to Fig. 19) entered the
  model of record on the project owner's decision of 6 December 2026
  (`GATE_S9B_DECAY_HEAT_DECISION_MSG.txt`): from the sink's step at
  7200 s the fuel is heated by 0.94 of the fission power plus the decay
  power. With it, U is 259.06 W, the minimum P(i*) 1149.56 W at 710 s, P_end
  1408.61 W (`GATE_S9B_PI_RESULT_RECORD_MSG.txt` PI-3). The code's own decay
  curve, run beside it as a second case, gives U 249.82 W and P(i*) 1160.97 W
  at 700 s (`GATE_S9B_PI_WW_RESULT_RECORD_MSG.txt` PW-3). The form is rough,
  all of the decay power is placed in the fuel, and the history before the
  step is one level of operation (`GATE_S9B_PI_RESULT_RECORD_MSG.txt` PI-7).
- **The loop was not built.** The pipes stay boundary faces; what moved the
  gap was node B, a lumped form; no cause of any size is claimed (notes
  l.5041-5044).
- **The undershoot beside both of the paper's values.** The text's words
  ("dropped from 2.75 kW to a minimum of 1.2 kW and started to settle at
  1.35 kW") give U = 150 +/- 55 W by half-units of the printed digits; the
  paper's Fig. 19, read twice, gives an undershoot of about 258.6 W (u about
  27 W), its minimum 1137.0 +/- 18.9 W at 708 +/- 50 s, its last 10 minutes
  not settled (`GATE_S9B_FIGS_READ_RECORD.txt` FR-3, FR-4). The model of
  record's U, 259.06 W, is 0.46 W over the figure's 258.6 W, and its
  minimum P(i*) is 12.56 W over the figure's minimum, 0.66 of its 18.9 W
  (`GATE_S9B_PI_RESULT_RECORD_MSG.txt` PI-6); U is 109.06 W over the words'
  150 W, outside their +/- 55 W. With the ring length at its other end,
  25 cm, and the decay heat, U is 266.91 W and P(i*) 32.69 W under the
  figure's minimum, 1.73 of its u (`GATE_S9B_L25DH_RESULT_RECORD_MSG.txt`
  L25-6): over the bracket the minimum runs from 12.56 W over the figure's
  to 32.69 W under it. In the earlier form, without the decay heat, U was
  233.63 W, 25.0 W under the figure's 258.6 W, within the read's u, and
  83.6 W over the words' 150 W, outside their +/- 55 W
  (`GATE_S9B_FIGS_READ_RECORD.txt` FR-4); with the ring length at 25 cm, U
  was 247.77 W: 10.83 W under the figure's read (0.40 of its u), and
  +97.77 W over the words (1.78 of their +/- 55 W)
  (`GATE_S9B_NODEBB25_RESULT_RECORD_MSG.txt` N-1, N-3). The record says this
  does not make the figure the truth and the words not, and does not close
  the gap (`GATE_S9B_FIGS_READ_RECORD.txt` FR-4).
- **The gaps as they stand** (`GATE_S9B_GAPS_STANDING_MSG.txt` with its
  `_ERRATUM`):
  - G-1, the reflector's other sign and the vacuum can: the other sign not
    run; the can's coefficient held, its temperature not given by any held
    line, so not runnable on held data.
  - G-2, a thermocouple offset that came out below its band: no held film
    coefficient or place; not sized.
  - G-3, the time law of the sink's step: answered as far as held data
    reach, as a sensitivity; no ramp chosen.
  - G-4, the mesh: run on the model of record's form without decay heat:
    0.004 m against 0.005 m moves U by -1.08 W, P(i*) by +0.41 W, e5 by
    +0.088 K; one mesh step, a size, not an order; the move with decay heat
    not run (`GATE_S9B_G4_RESULT_RECORD_MSG.txt` G4-4, G4-5;
    `GATE_S9B_GAPS_STANDING_MSG.txt` G-1 to G-4).
  - G-5, the constant fuel conductivity: answered as one step's sensitivity
    - k from 37.5 to 38.5 W/m-K moves U by -0.42 W and e5 by -0.028 K
    (`GATE_S9B_K385_RESULT_RECORD_MSG.txt` KS-1); the held values at
    800-820 C span 34.0-38.9 W/m-K, about 13 % of 37.5
    (`GATE_S9B_K_RECORD_ERRATUM_MSG.txt` E-1); no value of k for the
    delivered alloy above 50 C was found open-access.
  - G-6, the end power not settled: answered at L_r 0 by a run, as the
    model's approach to its own settle, not as a test against the plant.
    The model of record was run on to 21000 s instead of 10910 s, and every
    row it printed up to 10910 s equals the shorter run's. Node B's storing
    falls under 10 W from 16210 s and stays there; at 21000 s it is 1.26 W,
    not yet under 1 W. P at 21000 s is 1288.76 W, 17.38 W under the inputs'
    steady arithmetic of 1306.14 W (a fraction 0.0133 of it), and from
    14400 s each 600-s point is lower than the one before. This does not say
    that P has settled, and says nothing of the plant after the scram; the
    settle at L_r 25 cm was not run, nor the settle with the decay heat
    (`GATE_S9B_G6_RESULT_RECORD_MSG.txt` G6-1 to G6-4).
  - G-7, the ring length: answered as a bracket, U 233.63 to 247.77 W over
    L_r 0 to 25 cm and, with the decay heat, U 259.06 to 266.91 W
    (`GATE_S9B_L25DH_RESULT_RECORD_MSG.txt` L25-3, L25-5); the length is not
    stated, none chosen.
  - G-8, the loop: not built; its inputs are not given in any held text.
  - G-9, the edge of the earlier figure: answered by Fig. 19's read, above
    (`GATE_S9B_GAPS_STANDING_MSG.txt` G-6 to G-9).
- The stage closed; its Done when is not called met (notes l.5040-5041).
  The gaps work after it closed 7 December 2026, after its last engine run
  on held data (`GATE_S9B_L25DH_RESULT_RECORD_MSG.txt`); G-1 and G-2
  stand on data not held, and G-8 is not built.

### Stage 10 - Structural fragmentation under blast loading (open)

It sets out to assess how a structural part responds to, and breaks up
under, a documented blast-pressure history, with its own verification and
validation gates; earlier thermal or static validation does not qualify
dynamic fracture. The explicit-dynamics solver is not written in the app.
The candidate first named, OpenRadioss, had its public site and repositories
withdrawn by their owner in 2026; this stage uses OpenCourant, a public fork
of its code (AGPL-3.0-or-later), pinned to the build latest-20261011 (commit
cb760c2), as one of the catalogue's eight engines,
`opencourant` ("explicit dynamics of structures"). The build runs on the
developer's machine and is not shipped; the smoke check holds the hash of
the build's zip and of each QA file it reads.

- **Piece 1, the pinned build.** The solver's own smoke test runs on the
  pinned build and is judged by the solver's own QA rule; its time fits under
  the engines tier's limit (bb4ca22, 700eb91).
- **Piece 2, an elastic plate.** The app's bridge writes and reads a square
  plate under a pressure step; the period, the first peak and its time match
  the simply supported plate's answer within 1 to 2 percent, converged in the
  mesh (c444570, 7a4935f).
- **Piece 3, contact and restart.** Two equal bars meet end to end; the
  contact force's plateau, the contact time, the impulse and the exchanged
  velocities match the one-dimensional answer (Goldsmith, Impact, 1960)
  within 2 percent, and a run stopped and continued matches the whole run
  to one single-precision unit in the columns compared (07b84de).
- **Piece 4, the engine's own output.** The engine's result files are read
  as configurations with their ids, deleted elements and fragments, checked
  against the build's own converter, and a facet whose corners repeat is
  refused (a0efa1d, e2be80d).
- **Piece 5, plasticity and failure.** The bridge writes a hardening,
  rate- and temperature-dependent plastic law with the Cockcroft-Latham
  failure criterion for an aluminium alloy, as a published slit-plate blast
  study gives them (Granum et al., EPJ Web of Conferences 183, 2018). One
  brick pulled at a constant strain rate follows the law's stress and
  adiabatic temperature row by row and is deleted where the criterion's
  work reaches its critical value (dafe89d to 6364290). A quarter of that
  study's slit plate under its blast pressure is run at 1.5, 0.75 and
  0.5 mm elements (3355c31 to 4bedd0e): at 1.5 mm nothing fails; at the
  finer sizes cracks start at the slit's inner ends, earlier as the mesh
  is refined. At 0.5 mm, the study's own size, each crack is 2.5 mm long at
  0.75 ms, where the study's images of its simulation, at a scale the
  study does not state, show none, and the cracks stop at 8.5 mm as the
  plate comes nearly to rest, so the centre is not torn out as in that
  simulation; the cause is being tested.
- Suites at c952fcc: `run_all.py` 165 of 165; `run_engines.py` 55 of 55.
  At 4bedd0e, with piece 5: 167 of 167; 57 of 57.

## What is not shown

- **The undershoot is not reconciled.** The model of record's U, 259.06 W,
  sits beside two values from one paper that do not agree with each other:
  the text's 150 +/- 55 W and Fig. 19's read of about 258.6 W (u about 27 W)
  (`GATE_S9B_FIGS_READ_RECORD.txt` FR-4). Which the experiment's undershoot
  is, is not stated.
- **The decay power's form is rough.** The model of record takes the
  source's decay power as stated, all of it placed in the fuel, after one
  level of operation; a residual that moves beside Fig. 19's read does not
  show that the plant's decay power followed this form
  (`GATE_S9B_PI_RESULT_RECORD_MSG.txt` PI-7).
- **The heat-pipe loop is not built.** The pipes are boundary faces of the
  fuel; nothing inside a pipe is modelled (notes l.5041-5043).
- **G-1 and G-2 stand on data not held**: the vacuum can's temperature, and
  a film coefficient and place for the thermocouple offset that came out
  below its band (`GATE_S9B_GAPS_STANDING_MSG.txt`).
- **OpenMC is live at a cadence, not every step**: the heating shape about
  every 60 s of model time (Form 1), and k at named points (Form 2) (notes
  l.4695-4700, l.4758-4761).
- **Three differences stand for the run of record**: the peak's time, the
  good thermocouple's maximum and its time are outside 2 u_val; two
  experiment-side input changes close them only in named variants
  (`GATE_M4_CLOSE_RECORD.txt` sec.1, sec.4).
- **Stages 8, 9 and 9b closed with their Done when not met as written**,
  each by the project owner's decision (above).
- **The measured data are not in the repository**: the digitised measurement
  files and figures stay outside the tree; the paper's licence is CC
  BY-NC-ND 4.0, and whether digitised values fall under it is not settled
  (notes l.4884-4886).
- **Stage 10 is open.** Its checks compare the solver with textbook
  answers (a plate, two bars) and one brick with its failure law; the slit
  plate is set beside one study's simulation, not against its measurements,
  and at that study's element size it does not tear out as the simulation
  does (piece 5, above). The solver is a dated build of a fork with
  no formal release yet, kept on the developer's machine; its checks do not
  run on a fresh clone without it.

## About the records

The records named on this page are kept outside this repository: a cited
name (a `GATE_*.txt` record, a measurement folder such as
`stage9_measurements/m2`) is a pointer to the project's record set, not a file
in this tree. The workflow's message archive - the agents' messages, one
file each, named by their UTC time - is kept with the records too, not in
this repository. "(notes l.N)" points to line N of the stage notes file as it
stood at commit 6540e22; that file has left the tree, and the history keeps
it. The KRUSTY record tests read records kept outside the repository and do
not run on a fresh clone. Where such a record is absent,
`tests/test_openmc_followed_stack.py` skips and says so;
`tests/test_autofill_checks.py` prints a SKIP line for its N3 check, and its
F2b check on the frozen evaluation set is left out without a line.
