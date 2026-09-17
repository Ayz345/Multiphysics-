# Stage 4 independent review

Reviewed 2026-09-17 against the working tree based on commit `28a32bd`.
Stage 4 implementation was uncommitted at review time. This report and
`tests/repro_stage4_review.py` are review artifacts, not implementation fixes.

## Verdict

The roadmap's central demonstration works: CalculiX returns a spatial stress
field, preCICE probes it, and the saved study explicitly chooses maximum,
probe and surface mean. The real OpenFOAM and OpenMC field checks also pass.
However, stage 4 should not be closed without correcting the two silent-result
defects below. Stage 5 can build on this architecture, but these should be
resolved before treating the field/reduction interface as dependable.

## F1 — P1: Different bodies can share one reduction and report the wrong answer

Locations: `g4reduce.py` (`_ident`, `block_name`), `g4compile.py`
(`_wire_goal_reductions`), and `g4studytypes.py` (`series_for`).

The generated block name sanitizes the body name, while its hash includes only
the reduction rule. `Body-A` and `Body_A` therefore generate exactly the same
name for their temperature maximum. The compiler interprets the second block
as an already-built equivalent reduction and skips it. The result reader also
generates that same name, so both goals read the first body's answer.

Independent reproduction through the actual goal-wiring compiler and graph:

```text
F1 compiler problems: []
F1 expected goal maxima: [300, 900]; actual: [300.0, 300.0]
F1 reduction blocks: ['reduce_temperature_max_Body_A_0706025b']
```

This can hide the hottest body in a multi-body study without an error. It
requires colliding sanitized names; ordinary names in the supplied examples
do not expose it.

Fix: build the stable identity from an unambiguous encoding of the original
quantity, original region name, and canonical rule. Keep the sanitized name
only for readability. Deduplicate by that complete identity.

Acceptance: two independently published body fields with colliding sanitized
names produce separate signals and the correct separate goal values. Also
verify saved/reopened studies and a goal spanning both bodies; identical
goals for the same body should still share a reduction.

## F2 — P2: OpenFOAM final fields can be attached to stale mesh coordinates

Locations: `g4native.py` (`read_foam_mesh`, `solve_openfoam`).

The bridge selects the final output time for field values, but always reads
coordinates, topology and patch membership from `constant/polyMesh`. It neither
resolves time-dependent mesh files nor refuses a case containing them. When
a solver writes updated mesh points, the returned field silently describes
different locations from those where the solver computed it.

Independent reproduction uses explicitly mocked ASCII OpenFOAM output: the
original outlet is at x=2; final-time `2/polyMesh/points` translates the mesh
by +10 m. The bridge accepts the response without errors and reports x=2:

```text
F2 response errors: []
F2 expected final outlet centre: (12, 0.5, 0.5); actual: (2.0, 0.5, 0.5)
```

This is a parser/bridge reproduction, not a real moving-mesh solver validation.
The real static Couette case passes and is unaffected. Mesh motion or changes
can invalidate probes and transfers; changing face areas also invalidates
area-weighted reductions, and topology changes can misassociate values.

Fix: either resolve the effective mesh for the selected time using OpenFOAM's
mesh-instance rules, or explicitly reject moving/topology-changing cases for
now. Refusing unsupported geometry is sufficient to close this finding; a
full moving-mesh feature is not required for stage 4.

Acceptance: a static mesh still works; updated points produce the correct
final coordinates or a clear unsupported-case error. Include an update at an
earlier time inherited by the final field and a topology-change case.

## Verification

Run the independent probes from the repository root:

```powershell
& .\.venv-engines\Scripts\python.exe tests/repro_stage4_review.py
```

These probes print observed behavior rather than act as a pass/fail gate.
Their synthetic fields and mocked solver output are explicitly identified.

Fresh checks during this review:

- `tests/test_reductions.py`: 45 tests passed.
- `tests/run_engines.py calculix_field openfoam_couette openmc_fields`:
  3 passed, 0 skipped, 0 failed. This reruns selected stage 4 integrations,
  not all 23 solver checks.
- CalculiX's real tube check passed saved/reopened goal selection and
  interpolation; its volume mean agrees with the analytical solution within
  0.25%, and displacement at all 10,542 nodes within 0.49%.
- OpenFOAM's real static patch check passed, including incomplete-run refusal.
- OpenMC's real field/uncertainty/temperature-feedback check passed.
- `tests/repro_stage3_review.py`: different measures are distinguished;
  in-place field mutation is refused; a new 300 W field maps to 300 W without
  stale cache reuse; cancelling signed scaled-consistent mapping is refused.

- `tests/run_all.py`: all 48 checks passed, exit code 0. This includes
  49 mesh-field tests, 54 typed-port tests, 163 checks opening/compiling/running
  27 saved study files, and 58 checks across 15 engine example studies.
  The existing suite does not exercise the two independent reproductions above.

## Scope and documented limitations

This review does not require stage 5's general finite-element backend, stage
7's field-aware criteria, or stage 8's replacement of shipped studies.
The roadmap explicitly defers those. Quadratic CalculiX elements, OpenFOAM
cell fields and per-bin Monte Carlo uncertainty remain outside the stated
stage 4 support.

Probe containment is deliberately approximate: a nearby point outside the
body can receive a nearest-cell answer. The implementation and roadmap
disclose this, so it is not counted here as a new undisclosed defect. Do not
interpret the existing far-outside refusal test as proof of exact containment
or use it to qualify probes near holes and boundaries.

The audit covers source, compiler/graph behavior and solver integrations;
it does not certify every GUI flow or every solver input format.

## Resolution — 17 September 2026

Both findings are fixed, and each probe is now a set of regression tests in
section 6 of `tests/test_reductions.py` - 12 tests. Run with the old behaviour
patched back in (a block name hashing only the rule, the mesh always read from
`constant`, a constant block reused by its name), 9 of them fail; the other 3
pin behaviour that was already right and stay as guards - a static mesh is
`constant`'s, one number asked twice is one block, and a name holding a
different number is refused. Against the fixed code `test_reductions.py`
passes 57 of 57, and `tests/repro_stage4_review.py` now prints `[300.0, 900.0]`
and an outlet centre of `(12.0, 0.5, 0.5)`.

**F1 — fixed.** `g4reduce.identity` encodes the quantity, the body and the
canonical rule as written, as a JSON list, so no two different triples encode
alike; `block_name` keeps the stripped names as a readable label and appends a
digest of that identity. The compiler shares a block only when the one already
under the name has the same identity - quantity, body (now a parameter of the
`Reduction` block) and rule - and refuses the goal otherwise, rather than
reading one answer as two. `series_for` derives the same name, so both goals
read their own block. The tests cover the review's two bodies through the goal
wiring and graph, a goal spanning both (900 K), the same number asked twice in
two spellings (one block), a forced name clash (refused), and a study with two
walls named `Wall-A` and `Wall_A` saved, reopened, compiled and run, each goal
equal to its own wall's hottest node.

Writing that last test found a second fault of the same kind, older than stage
4 and not in the review: stated inputs are wired from Constant blocks named
`stated_<quantity>_<body>` with the body's name made safe, and the second wall
was wired from the first wall's constant - 2 kW for both where 2 kW and 20 kW
were stated. `g4compile._constant_named` now reuses a Constant under a name only
when it holds the same value, and otherwise takes the next numbered name; the
initial-temperature constants go through it too. A study with no clash keeps
exactly the names it had, so no shipped study's signals change.

**F2 — fixed by resolving the mesh, not only refusing it.**
`g4native.mesh_instance` applies OpenFOAM's rule: a polyMesh file written into a
time directory holds from that time on, and `constant/polyMesh` holds before any
was. `read_foam_mesh(case, time)` reads points from the latest instance at or
before the final time that wrote points, and faces, owners and patches from the
latest that wrote faces; a face naming a point the points do not have is
refused, and so is a compressed mesh. The bridge's log names the instance when
it is not `constant`. The tests cover a static mesh, points moved at the final
time (outlet at x = 12), a move at an earlier time inherited while a later one
is ignored, a topology change whose own boundary renames a patch, a compressed
mesh refused, and the review's case through `solve_openfoam`. As the review
says, this is parser behaviour against mocked output, not a moving-mesh solver
validated; the real Couette case has a static mesh.

**Verified afterwards, on the fixed code.** `tests/run_all.py` passes all 48
groups; `scenarios/run_all.py` 22 scenarios with 153 checks; `tests/run_engines.py`
23 of 23, nothing skipped - every real CalculiX, OpenFOAM, OpenMC, meshfem and
preCICE check among them, since the compiler change touches every compiled
study. All 27 shipped studies are identical to `28a32bd` in every final number,
recorded field, sample count and step count, compared exactly with
`tests/study_snapshot.py`.
