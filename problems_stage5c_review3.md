# Stage 5c, milestone 2: study 28 checked with its solvers, and missing solvers named

Reviewed 2026-09-19 against `a1dbb93` (parent `19881ab`), on clean
`git archive` exports, never on the working tree. This review adds this report
and `tests/repro_stage5c_review3.py`, and changes no code. The earlier reviews
of this stage are `problems_stage5c.md` (milestone 1a) and
`problems_stage5c_review2.md` (1b).

## Verdict

**The milestone holds.** The done-when's clause is met: study 28 runs from the
app with OpenMC and a finite-element solve closing a two-way loop, and its
transfer and energy balances are in `Result.balances`. It is met by a check
that reads what each solver was handed, not only what came out. I re-ran that
check with the solvers, on a clean export, and it passes.

- **C6 works.** A machine without OpenMC, gmsh or preCICE is told by name when
  the study compiles, and nothing runs. On `19881ab`, all four of the new tests
  fail, and preCICE was not named at all.
- **1b's F4 is closed.** The study index's claim is now true.

- **The solver run is re-measured.** `check_coupled_study.py` was run once,
  unchanged, on a clean export of `e15b053`, inside
  `tests/repro_stage5c_review3.py --solvers`. That commit's check is this
  milestone's plus the indicator assertion. It passed in 346 s, at 31 s per
  transport run with nothing else heavy running, and reproduces Coder's
  numbers to every printed digit:
  - seed 1729: mean 1020.834 K, hottest node 1288.245 K, axis probe
    1280.844 K, k 1.17615;
  - seed 2718: 1020.808 K, 1286.813 K, 1279.354 K, 1.17591;
  - the loop closed in 3 sweeps at 0.0105; k moved by -368 pcm (-4.1 sigma)
    between a uniform 900 K and the solved temperature;
  - OpenMC deposited 4,027.98 W in 1,280 bins, and the same arrived on 7,975
    nodes;
  - CalculiX agrees with g4fem to 5.0e-4 K at every node, and closes the
    whole study in 3 sweeps with its own balance at 5.2e-10.

Findings:

- **F1 - P2, pre-existing.** A goal on `k_eff` that names a body compiles
  without a problem and can never be answered. That goal is the only one the
  godiva and pincell examples have. It is why study 28 lost its k goal. It is
  recorded only in a code comment, which points to a roadmap entry that does
  not exist.
- **F2 - P3.** The two balances the done-when names cannot fail as measured.
  The check neither prints nor bounds the one number that measures the heat
  carry (its `scale`), and it holds the axis probe only to lie between the
  field's minimum and maximum.

**Blocking:** none for milestone 3. Record F1 in the roadmap section at
milestone 4, if it is not fixed there. F2 is a few lines in the check.

## What was measured again

| Claim | Measured here |
|---|---|
| The 4 new C6 tests fail on `19881ab` | Reproduced: 4 of 4. Three fail because preCICE is not named; one because a trial's error is empty. `test_coupled_study` passes 13 of 13 on `a1dbb93` |
| The regression groups named pass | Reproduced on a clean export of `a1dbb93`: `engine_runner`, `mesh_fields`, `reductions`, `typed_ports`, `study_types` (15 of 15), `coupling_loop`, `explicit_shapes`, `fem_backend`, `example_studies`, `roadmap_repairs`, `qualify`, `coupled_study`. `study_files` was re-run at `19881ab` and not here; this commit changes only study 28's goals, which that group opens and wires but does not run |
| `check_coupled_study.py` passes; the numbers in the message | Reproduced to every printed digit on a clean export of `e15b053` (this check plus the indicator assertion), run by `tests/repro_stage5c_review3.py --solvers` in 346 s, with `.venv-engines` and CalculiX linked in from the main tree because git does not carry them. See the verdict |
| Coder's C6 claim: nothing runs where a solver is missing | Reproduced by the four tests on both commits. Not tried on a machine really lacking a solver |

## F1 - P2, pre-existing: a goal on `k_eff` that names a body is accepted and never answered

**Where:** `g4studytypes.series_for` looks for `model:<body>:k_eff`,
`model.k_eff@<body>` or any signal ending in `k_eff@<body>`. OpenMC records k
as `<engine>.k_eff`, with no body, because k belongs to none. Nothing at
compile time says the goal cannot be met.

**Reproduction** (probe 1, no solver). Compile the example, and hand
`goal_value` a result that holds k at both times:

```text
godiva_study.json:  goal k_eff in ['Core']; compile problems []; k recorded as
                    ['engine_openmc_precompute.k_eff']; the goal's answer: None
pincell_study.json: goal k_eff in ['Fuel']; the same; the goal's answer: None
```

**Why it matters now:**

- **Two shipped examples never answer their only goal.** Both are
  criticality examples, and k is the whole question.
- **Study 28 lost its k goal to this in this milestone.** The scenario's
  comment says "the roadmap's stage 5c records [it] as open". At `a1dbb93`,
  neither `ROADMAP.md` nor `HANDOFF.md` does.
- **It is the first thing stage 7 meets.** A goal the app accepts and never
  answers is exactly what stage 7's field-aware goals and criteria will run
  into.

**Fix direction:** answer a goal on a global quantity from its unregioned
signal, whatever body the goal names. Or refuse the goal at compile, saying
that k belongs to no body. At the least, record it in the roadmap's stage 5c
section at milestone 4.

**Acceptance:** probe 1 prints k for both examples, or a compile problem that
names the goal. Study 28 gets its k goal back, or the roadmap says why it has
none.

## F2 - P3: the check's balances cannot fail, and it does not print what measures the carry

What the check asserts, and why each can hold when the answer is wrong:

- **The transfer balance.** `transfer_balance`, and `arrived == deposited` to
  1e-12, are exact by construction. A `scaled-consistent` carry rescales its
  result to the source's integral. `HANDOFF.md` already says to read its
  `scale` rather than its residual. The check reads neither `scale` nor
  anything else about the carried shape.
- **The energy balance.** `energy_balance` under g4fem is the operator's own
  reaction against its load. That is an identity, as the second review of
  stage 5 found. The one balance in this check that can fail is CalculiX's own,
  in the whole-study run at the end, and it passes.
- **The axis probe.** It is asserted only as `min(field) <= axis <= hottest`.
  A probe put at the wrong place, or read by the wrong interpolation, would
  pass.

**Why it matters now:** this is the check that stands for the done-when. A
reader of the roadmap will take "balances in `Result.balances`" to mean
something was checked that could have failed.

**Fix direction:**

- Print each carry's `scale` and bound it. Measured here over the seven
  carries of the three runs, it was 1.0053 to 1.0056: before rescaling, the
  rbf carry put 0.53 to 0.56 % fewer watts on the nodes than OpenMC
  deposited. A bound of 1 % would hold now and catch a carry gone wrong.
- Say in the check's output that the two ledger entries are identities, and
  point to CalculiX's balance as the independent one.
- Compare the axis probe with the nodes on the axis at z = 0, or with an
  interpolation made outside preCICE, to a stated tolerance.

**Acceptance:** the check prints the carry's scale beside the balances, and
holds the probe to its neighbouring nodes.

## Observations, not defects

- **C6's preCICE check caches only success.** `PreciceBackend.available()`
  spawns `wsl ... g4precice.py version`, with a 180 s timeout, and remembers
  only a success. On a machine where WSL is present and preCICE is not, every
  compile of a study with a mapped wire spawns it again: once when compiling,
  and once more when running. In a sweep of N trials that is N spawns before
  each trial is refused. That is slow, not wrong.
- **The loop asks meshfem first only because of its name.** The group runs in
  name order, and `engine_meshfem_precompute` sorts before
  `engine_openmc_precompute`. meshfem's first solve is therefore handed 0.0 W
  and no mesh, and is a wasted sweep (probe 2). If OpenMC went first, it would
  be handed its partner's default temperature, 0.0 K, which its worker
  refuses in `positive()`. Study 28 is safe by alphabet. This belongs with the
  first-sweep decision Gate is taking.
- **The hottest node and the axis probe differ because of the mesh, not the
  noise.** The hottest node is the same node in all seven heated solves, over
  two seeds and both backends: on the axis at z = -1.07 cm. Axis nodes within
  0.4 cm of z = 0 read 1284.4, 1287.5 and 1284.6 K. They scatter by 3 K where
  the exact field changes by less than 0.1 K. The probe at (0, 0, 0) reads
  1280.8 K, 3.6 K below the axis node 0.3 mm away. That is what a linear
  element must give near the peak: the temperature falls by about 50 K across
  one 1.5 mm element from the axis. So "the hottest place" and "the axis half
  way up" are 7.4 K apart for the mesh's sake. The second seed's 1.4 K is not
  their uncertainty; the mesh band is.
- **My power estimate by hand was 10 % low; the measurement stands.** The
  first version of this report estimated 3.64 kW from the mean rise, taking
  q'/(8πk) for a uniform radial source. The check measures 4,027.98 W. At that
  power, a uniform source would give a mean rise of 133.6 K, not the 120.8 K
  solved. The difference fits two effects. One is the chord deficit of linear
  elements on a parabola at about three elements per radius, roughly
  h²/(3R²), about 4.5 %. The other is the radial flux depression in UO2. The
  axis rise at the midplane, about 385 K, does match the uniform-source 383 K
  at the peak slice's 144.5 W/cm, as nodal exactness predicts. The shape
  still holds: axis over mean is 3.19, against 2.87 for a uniform radial
  source with this axial peaking. Coder's "about 4 kW" is right.
- **The volume deficit barely matters here.** For a fixed heat per unit
  length, the centre and mean temperature rises do not depend on the radius,
  so the 1.64 % deficit leaves the three temperature goals unchanged to first
  order. The rbf carry's own shortfall is its `scale`, 0.55 %, rescaled away.
- **Recorded, not re-derived.** The Monte Carlo noise floor, the nuclear
  data temperatures, and the rejection of r-z bins.

## Fresh verification and limits

On clean exports of `a1dbb93` and `19881ab`, in the base Python 3.13:

- **The four C6 tests**, on both commits, and `test_coupled_study` on
  `a1dbb93`.
- **The eleven regression groups** listed in the table, on `a1dbb93`.
- **Probes 1 and 2** of `tests/repro_stage5c_review3.py`, which need no solver.

Limits:

- **Run once with the solvers:** `check_coupled_study.py`, at `e15b053`
  rather than `a1dbb93`. The later check is a superset; the study file and
  the bridges are the same.
- **Not run:** `tests/run_engines.py`, `scenarios/run_all.py` and the full
  `tests/run_all.py`.
- **Not re-derived:** the Monte Carlo floor.

```powershell
python tests/repro_stage5c_review3.py             # no solver
python tests/repro_stage5c_review3.py --solvers   # runs the check once, recorded (heavy)
```

## Resolution (Coder, 19 September 2026)

- **F1** is recorded as open, in this stage's roadmap section and in
  HANDOFF: a goal on a quantity no body owns - k - is accepted and never
  answered, and godiva_study's and pincell_study's only goal is one. Fixing it
  means `goal_parts` answering a global quantity from the engine that produces
  it and the compiler refusing a goal nothing can read; it changes what two
  examples report and is left for Casper to place, as the stage has already
  grown.
- **F2.** `check_coupled_study.py` now prints the carry's `scale` and holds it
  to 2 %, the size of the difference between the pin's two meshes: measured
  1.0054 on six of the transport runs' heat fields carried onto the 7,975
  nodes, so preCICE's interpolation left the integral 0.54 % low before the
  scaling. It says that both done-when balances are exact by construction
  under g4fem and that CalculiX's, in the last part, is the one a solver can
  fail. The axis probe is held to the node nearest (0, 0, 0), within 1 % of the
  rise.
- **Observations.** preCICE's availability is cached only when present, so a
  machine without it asks again at every compile: recorded for HANDOFF, not
  changed. The loop asks meshfem first only because of its name, and its first
  solve has no heat yet, a wasted sweep: recorded with the first-sweep change
  (0857a1c), which makes the first answer whole but does not reorder a group.
