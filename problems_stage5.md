# Stage 5 review and readiness for stage 6

Reviewed 2026-09-17 against the uncommitted stage 5 working tree based on
`868df83`. This review adds this report and `tests/repro_stage5_review.py`;
it does not implement repairs or change the roadmap.

## Verdict

The main architectural work is real: heat conduction, species diffusion and
through-body electric current use `g4fem.Operator`, assembled by scikit-fem.
The same operator solves tetrahedral problems in 3-D. The supplied FEM tests
and the independent CalculiX comparison pass. Representative old domain
results are preserved to rounding.

Do not start building the CAD/painted-boundary workflow on this implementation
without first repairing the two boundary defects below. The narrow stage 5
demonstration works, but its 3-D boundary contract is not yet reliable enough
for stage 6. The unassigned side-channel migration and lack of a study route
to `Solid` also need an explicit integration plan, rather than another silent
deferral. Linear elasticity can remain with CalculiX.

## F1 — P1: Face flows omit conduction directly between held nodes

Location: `g4fem.py`, `Operator._split` around lines 254–267 and
`Operator.face_flows` around lines 360–374.

The held-face accounting selects only pairs whose other endpoint is a free
state. A conductive edge joining two held boundaries therefore contributes
to the element stiffness and dissipation, but not to either reported face
flow. Such edges occur in a coarse mesh with one element layer across a body.

Reproduction: a unit cube divided into six linear tetrahedra, k=1 W/(m K),
x-minus held at 600 K and x-plus at 300 K. The exact linear temperature field
is represented by these elements. The expected inward flows are +300 W and
-300 W. All eight vertices are held, so the operator has zero free states.

```text
F1 expected face flows: {'x-': 300, 'x+': -300}; actual: {'x-': 0.0, 'x+': 0.0}
F1 states: 0 integral k|grad T|^2: 90000.0
```

The last diagnostic is the mathematical integral, not additional generated
heat. It confirms the operator contains a nonzero gradient even though both
reported boundary flows vanish. The same defect affects inferred electrical
current/resistance and diffusive boundary transport. A net balance of zero
cannot detect two omitted equal-and-opposite flows.

Fix: recover boundary reactions from the full assembled operator, including
held-to-held contributions. Define how shared boundary nodes are assigned to
faces and how applied boundary loads enter reaction accounting. Do not rely
only on edges reaching free states.

Acceptance: the one-layer slab has the correct individual face flows; the
result stays correct after refinement; electrical boundary power agrees with
element dissipation; existing fixed/film/flux and conservation tests pass.
Include a mixed mesh with free states and direct held-to-held edges as well.

## F2 — P2: Conflicting held faces silently overwrite shared-node values

Location: `g4fem.py`, `Operator._values` around lines 270–281 and
`Solid.operator` around lines 789–823.

Different named faces may share vertices. Their held values are assigned in
face iteration order without checking compatibility. Reversing the same set
of boundary declarations therefore changes the solved problem.

Reproduction: a 3-by-3-by-3 subdivided box sheared by x := x + 0.2*y, with its
existing face names preserved. Hold x-minus at 600 K and y-minus at 300 K.
Their shared vertices cannot simultaneously satisfy both conditions. The
operator accepts both orderings:

```text
F2 expected: refuse conflicting held values on shared nodes
F2 shared vertex temperature, forward/reverse face order: 300.0 600.0
F2 largest change at a free vertex: 20.93353512199525
```

This is directly relevant to painting adjacent CAD faces. A user should not
get a different physical answer by changing the order in which faces are
selected.

Fix: validate prescribed values at shared nodes on every evaluation, since
values may change with time. Accept matching constraints; reject incompatible
ones with the involved faces/nodes identified, unless an explicit and saved
conflict-resolution policy is introduced. Do not silently use last-write-wins.

Acceptance: compatible faces are order-independent, incompatible ones are
refused, and a time-varying conflict is detected when it arises. Include a
skewed mesh so that the regression exercises interior values as well as the
overwritten boundary nodes.

## What to do before stage 6

1. **Repair F1 and F2 and pin them with regression tests.** These are prerequisites
   for a dependable painted-boundary workflow. Also exercise mixed held/film/flux
   surfaces sharing nodes when validating the boundary accounting.

2. **Retire the implicit field side channel in a bounded integration pass.**
   The handoff previously assigned it to stage 5; leaving it without a stage
   makes it easy to build more dependencies on it. Keep the new FEM arithmetic
   stable while replacing the routing:
   - Feed the bar's heating distribution through declared profile/mesh ports
     and named reductions, with an explicit source.
   - Wire engine profiles through the compiler, including the surrogate path.
     Specify how an approximated scalar and its spatial distribution remain
     consistent; do not recover a shape from whichever provider happens to be
     available.
   - Move the earlier review regression fixtures to those public ports while
     preserving their original assertions about conservation, direction,
     missing values and convergence.
   - Remove production dependence on `field_out`, `field_in` and implicit
     provider lookup for this transport path. A temporary compatibility reader
     for old saved input must translate into the explicit graph.
   - Validate engine-to-model and model-to-engine loops, Picard relaxation,
     rejected-step rollback, restart and the conservation ledger. Run the full
     regression and solver tiers after this wiring change; it changes graph
     dependencies even though it does not change constitutive equations.

   This is an integration-readiness recommendation, not a claim that the narrow
   stage 5 done-when explicitly requires side-channel removal. If deliberately
   postponed, assign it to a named stage with an exit test before proceeding;
   do not leave it unassigned or build the new 3-D route on it.

3. **Prove one saved-study route into the 3-D backend before starting CAD UI work.**
   Use a primitive body first: study -> named mesh and boundary conditions ->
   `g4fem.Solid` -> `MeshField` -> explicit goal reduction and balance. Save,
   reopen, compile and run it through the application path. A test fixture or
   an existing engine example is sufficient; no new flagship study is needed.

   Prefer a backend selection behind the existing meshfem integration rather
   than adding a new bridge or catalogue method. The freeze on new methods and
   bridges need not prohibit improving an existing integration. If that route
   needs a formal exception, record the narrow exception explicitly. Waiting
   until stage 8 to decide how a study reaches this backend leaves stage 6's
   "import, paint, run" goal without its execution path. An alternative is to
   make this the first blocking milestone of stage 6, before CAD import or
   painting begins.

4. **Keep elasticity with CalculiX and record that ownership.** Do not add an
   in-process elasticity implementation merely to make the wording of stage 5
   uniform. The scalar diffusion operator is not a vector elasticity solver.
   Stage 8 already names CalculiX for thermomechanics. Preserve the temperature
   field transfer and stress/displacement result contract. Reconsider an
   in-process vector backend only when a concrete scenario requires it.

5. **Then begin stage 6's geometry work.** Import a CAD part, retain stable face
   identities across remeshing, report mesh quality, and pass those named faces
   into the already-tested execution path. Its acceptance test must run from a
   saved study without a handwritten solver case and verify both the field and
   its balance.

The decision on each of the three reported deferrals is therefore: schedule
and preferably finish side-channel retirement now; keep elasticity in
CalculiX; bring forward the minimal 3-D study integration instead of waiting
for stage 8. None requires expanding the physics catalogue.

## Fresh verification and limits

- `tests/test_fem_backend.py`: 25 tests passed, including the shared-operator
  checks, analytical 3-D cases, transient film cooling and geometry meshing.
- `tests/run_engines.py fem_calculix`: 1 real solver check passed, no skips.
  The new backend agrees with CalculiX on the same mesh for held faces,
  uniform heating and node-by-node heating.
- `tests/test_sparse_jacobian.py`: 25 tests passed, including 10,000 cells.
- `tests/test_physical_contract.py`: 16 tests passed with the repository on
  `PYTHONPATH`, as in the suite runner.
- `tests/test_joule_spatial.py`: 19 tests passed. Together with the three
  groups above, 85 targeted tests passed.
- A clean `git archive` of `868df83` was compared with the working tree using
  `tests/domain_snapshot.py`: `steady_blocks`, `slab_diffusion`,
  `joule_through_current` and `joule_along_current`. These expand into six
  results, including planar/cylindrical/spherical heat. Every difference was
  rounding, at most 7.11e-15 of the signal scale; sample and step counts did
  not change. This independently checks a subset, not all 21 claimed cases.
- Both stage 4 probes now give the correct results: 300/900 K for separately
  named bodies and x=12 for the final OpenFOAM outlet location.

The full 49-group regression tier, all 24 solver checks and all shipped-study
snapshots were not rerun for this review. Their roadmap counts are author
evidence, not fresh independent results here. The two new probes use synthetic
meshes and the real scikit-fem backend; they do not mock the assembly or solve.

Run the independent probes from the repository root:

```powershell
& .\.venv-engines\Scripts\python.exe tests/repro_stage5_review.py
```

The probes print observations rather than act as a passing regression gate.

## Resolution — 17 September 2026

Both findings are fixed, and each probe is now a set of regression tests in
section 5 of `tests/test_fem_backend.py` - 11 tests. Run with the old behaviour
patched back in (a held face counting only the pairs that reach a free state,
and held values written in face order unchecked), 9 of them fail; the other two
pin behaviour that was already right and stay as guards - a stack's surface,
which reaches exactly one cell, and two faces that agree. Against the fixed
code `test_fem_backend.py` passes 36 of 36, and `tests/repro_stage5_review.py`
prints `{'x-': 300.0, 'x+': -300.0}` for F1 and stops on F2 with the refusal
the fix introduces, naming both faces, the node and the two values.

**F1 - fixed, by taking the reaction from the whole row.** What crosses a held
face is now the operator's row at each of its nodes - every pair touching it,
whether the other end is a free state, another node of the same face (which
cancels, as it should) or a node of another held face - less whatever a film or
a stated flux already applied there. The review's cube reads +300 W and -300 W;
its `int k |grad T|^2` is that flow times the 300 K drop across it; a current
across it gives `rho L / A` to 1e-15 and dissipates exactly what it carries;
matter across it is the same number with a diffusivity. Two more cases cover
what the finding asked for beyond the cube: a gmsh mesh of a thin plate, where
some elements span the body and some do not and free vertices exist alongside
held-to-held edges, whose faces are exact to 1e-9; and a film face sharing its
nodes with two held faces, where the body still balances to 1e-12 - the heat a
film puts at a held node is taken off that face's reaction rather than lost.
The rates a stack hands its cells did not change: its surface reaches one cell,
and the panel of 21 domain cases below is unmoved.

**F2 - fixed, by refusing a node held twice at two values.** Every pair of held
faces that share nodes is worked out when the operator is built, and their
stated values are compared at every call - because a held value may be a number
the model is producing, so two faces can agree at one time and not at the next.
Equal values are accepted and the answer no longer depends on the order the
faces were named in; different ones raise, naming both faces, how many nodes
they meet at, one of them, and the two values. A held face may still share
nodes with a film or flux face: that is not a conflict, and the balance above
is what holds it. The tests cover the review's sheared box in both orders, a
compatible pair giving identical answers either way round, a disagreement that
only appears at the second call, and the held-and-film case.

**The three deferrals, answered rather than repeated.**

- *A study route into the 3-D backend* now exists, as item 3 asked and by the
  means it suggested: a `backend` option on the existing `meshfem` bridge -
  `calculix`, as before, or `g4fem` in process - rather than a seventh bridge
  or a catalogue method. `examples/engines/meshfem_fem.json` and
  `examples/engines/meshfem_fem_study.json` are the connection and the saved
  study; `tests/check_fem_study.py` opens the file the way the app does,
  compiles and runs it, and checks the route (a field at all 1,116 nodes on the
  mesh that was solved, with the body's faces named on it), the numbers the
  goals name (the hottest node and the mean by volume, recomputed here), the
  physics (+0.54 % and -0.39 % against the closed form, no node further than
  2.4 % of the 526 K rise), the balance, and - where CalculiX is installed - the
  same study through it, 5.0e-4 K apart at any node. That route carries its
  field on mesh-field ports; it does not use the side channel.
- *The side channel* is now **stage 5b** in `ROADMAP.md`, before stage 6, with
  an exit test of its own, rather than an unassigned deferral. The review's
  five sub-tasks are its content, and the reason it is a stage and not a
  rewiring is the one the review names: an engine publishes a shape at macro
  boundaries while a surrogate interpolates a number between them, and what
  keeps those one answer has to be decided and stated.
- *Linear elasticity stays with CalculiX*, as item 4 recommends, and
  `HANDOFF.md` and `ROADMAP.md` now say so where they used to leave it open.

**Verified afterwards, on the fixed code.**

- `tests/run_all.py`: all 49 groups, with `test_fem_backend.py` at 36 tests.
- `scenarios/run_all.py`: 22 scenarios, 153 checks.
- `tests/run_engines.py`: 25 of 25, nothing skipped - every CalculiX,
  OpenFOAM, OpenMC, meshfem, preCICE, Cantera, pycalphad and Geant4 check
  among them, with `check_fem_study.py` new. One run of the tier, taken while
  the regression tier and the scenarios were running beside it, timed
  `check_cooled_component` out at the runner's ten minutes; it passes in 35 s
  on the same code with the machine to itself, which is what that timeout was.
- The 27 shipped studies: 26 identical to a clean export of `868df83` in every
  final number, recorded field, sample count and step count. The cooled plate,
  the only one with a stack, is within 4.6e-16 of itself on the same 995
  accepted and 3 rejected steps.
- The 21 cases of `tests/domain_snapshot.py` against that export: 18 agree to
  rounding with every step count held, and the three that moved are the two
  curved-body results this stage corrected and nothing else - the same three,
  by the same amounts, as before these two findings were fixed, so neither fix
  moved a domain's numbers.

**Recommendation 2 carried out, 18 September 2026 (stage 5b).** Each of its
sub-tasks, in the order the review listed them:

- The bar's heating distribution arrives on a declared profile port,
  `q_in.profile`, with an explicit source: the block that sends `q_in`.
- Engine profiles are wired by the compiler, including the surrogate path, from
  the engine whose surrogate the model asks - one engine for the number and the
  shape. What keeps them consistent is stated: between calls the shape is
  scaled to the surrogate's number. Doing it found them coming from different
  engines when two produced one quantity in a body, 2.03 K at a hot face.
- `test_review_findings`, `test_review_stage5` and `test_review_stage6` hand
  their shapes to that port, with their assertions as they were.
- No production module reads `field_out`, `field_in` or the provider lookup; a
  test reads the source to say so. The compatibility the review asked for is a
  wire, not a reader: a system saved before the change gets the profile wire
  beside each number when it is checked, and never writes it back.
- The engine-coupled checks, the regression tier, the scenarios and the 27
  studies were run against a clean export of the code before; see stage 5b in
  `ROADMAP.md` for what was measured.
