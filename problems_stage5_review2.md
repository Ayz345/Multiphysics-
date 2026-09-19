# Stage 5, reviewed again: is it done, and is it ready for stage 6

Reviewed 2026-09-19 against `a9cc8a1`, a clean tree: stage 5 (`8f96893`), the
first review's repairs, and stage 5b on top. Everything was run on clean
`git archive` exports of `868df83` (before stage 5), `8f96893` (stage 5) and
`a9cc8a1` (now), never on the working tree. This review adds this report and
`tests/repro_stage5_review2.py`. It changes no code and does not edit the
roadmap.

## Verdict

**Stage 5 is done.** All three parts of its done-when were reproduced here
independently, and they match what `ROADMAP.md` records to the digit:

- **The three domains are one assembly.** The conduction bar, species diffusion
  and the current through a body all run on `g4fem.Operator`, on the stack the
  temperature is solved on. I checked this by reading the call path, not only
  by looking at results. The current *along* a body is still a closed-form sum
  of cells in parallel. The roadmap says so, and in 1-D that is the exact
  solution rather than a discretisation.
- **Their regression numbers are unchanged.** 18 of the 21 domain cases agree
  to rounding, and the other 3 are the corrections the roadmap describes. 26
  of 27 studies are identical, and the 27th differs only in its last bits.
- **The same code runs at ndim = 3.** It agrees with CalculiX on a
  23,545-tetrahedron mesh to the seven figures CalculiX prints.

The first review's two findings are closed and their tests hold. Stage 5b
changed none of the 21 domain cases or the 27 studies.

This review found **six new problems**. None of them reopens the done-when:

- **F1** is a live inconsistency. A user can reach it today from the engine
  page's held-faces form.
- **F2 and F3** cannot be reached by any caller today. But they sit on the call
  that stage 6's painted faces and imported parts will make first, and both
  fail silently or with an unhelpful error.
- **F4 to F6** are minor.

Fix F1 to F3 before stage 6 starts painting faces. The usual rule applies: fix
each one, add tests that fail on the old code, and append a resolution here.

The leading indicator did not move, as the roadmap says: 41 states, and 0 of
27 shipped studies use an external solver.

## What was measured again, fresh

| Claim | Measured here |
|---|---|
| The spatial domains match the code before stage 5, `tests/domain_snapshot.py` `868df83` against `8f96893` | 1 identical and 17 equal to rounding. The largest difference is 2.95e-12 (`slab_local_mixture`); the largest in any heat case is 1.34e-13 (`fuel_rod`); no step count changed. 3 moved: `joule_tube_through_voltage` 28.2 % (steps 353 to 320), `vessel_activated_diffusion` 2.67 % (3306 to 3293), `vessel_transport` 0.82 % (2310 to 2308). This is exactly the roadmap's record |
| Stage 5b left the domains alone, `8f96893` against `a9cc8a1` | 21 of 21 cases identical, bit for bit |
| The 27 studies, `tests/study_snapshot.py` | `868df83` against `8f96893`, and against `a9cc8a1`: 26 identical. `27_converge_plate` has the same 41 samples and the same 995 accepted and 3 rejected steps; its interface balance moved from 1.1e-16 W to -3.4e-16 W and nothing else moved beyond its last bits |
| Stage 5's own tests | `test_fem_backend.py` 36 of 36; `test_explicit_shapes.py` 21 of 21 |
| Against CalculiX | `check_fem_calculix.py`: at most 5.0e-5 K apart at any node (2.2e-8 K beyond the printed figures) with held faces, a uniform source and nodal loads. `check_fem_study.py`: the saved study agrees with CalculiX to 5.0e-4 K. `calculix_integration`, `calculix_field` and `meshed_heat` also pass: 5 of 5, nothing skipped |
| No expected number was changed to fit | Stage 5 edited two existing tests. `test_physical_contract` sets a zero area another way, because the backend refuses one at build. `test_sparse_jacobian` compares a scalar coefficient with a per-element one, because the face-by-face copy it used to compare against is gone. Neither changed an expected number |
| Speed, current through a body, old tree then new | 10 cells 5.1 s then 9.9 s; 60 cells 17.9 s then 30.5 s; 120 cells 41.8 s then 95.2 s; 240 cells 121 s then 249 s. Both were timed while the other suites ran, so only the ratio counts: about 1.7 to 2.3 times, in line with the roadmap's 1.8, and it does not grow with the number of cells past the dense-solve limit of 64 |
| Regression tier, scenarios, full solver tier | See *Fresh verification and limits* below |

## F1 - P2: meshfem's two backends disagree about two held faces that meet

**Where:** `g4volmesh.Body.heat_deck` (`g4volmesh.py:456-458` writes
`*BOUNDARY` in `sorted(boundary.items())` order), `g4native.solve_meshfem`,
`MeshedHeatAdapter.check`; compare `g4fem.Operator._agree`.

The first review's F2 established a rule: a node held by two faces at two
values is refused, because the answer must not depend on which face is named
last. `g4fem` follows that rule. The CalculiX path through the same bridge does
not. It writes one `*BOUNDARY` line per face in alphabetical order of the face
names, and CalculiX silently lets the last line win at the shared nodes.

**Reproduction.** A gmsh box, with `x-` held at 600 K and `y-` at 300 K. The
two faces share 7 nodes.

```text
g4fem: refused - Block: the x- and y- faces meet at 7 nodes - node 230 among them - and hold 600 ...
CalculiX, faces x- 600 K and y- 300 K: ran; the 7 shared nodes held at [300.0] K; centre 449.710 K
CalculiX, the same two faces with y- renamed 'a-cold': ran; the shared nodes held at [600.0] K; centre 450.000 K
```

With CalculiX, renaming a face changes the answer: the edge value and every
temperature near it. With `g4fem`, the same saved boundary is refused.

**Why it matters now.** A user reaches this from the engine page. The page
lists every face of the body under "Held faces" and lets you fill in any of
them. Beside the "Solved by" choice it says "The same mesh either way".
Holding a pellet's side at one temperature and an end at another answers
under CalculiX, which is the default, with whichever face name sorts last
winning the rim. Under the app's backend, the same study is refused. That
refusal comes only at run time, from the worker, because `check()` does not
compare the values. Stage 6 is where people start naming faces themselves.

Refusing also means `g4fem` cannot run the classic textbook case at all: two
adjacent faces held at different temperatures. The first review allowed an
alternative to refusal: "an explicit and saved conflict-resolution policy".

**Fix.** Give both backends one contract, enforced in the bridge before
either of them runs:

- Compare the values of held faces that share nodes (`body.face_nodes`).
  Compare stated numbers in `check()` and quantity-valued ones at solve time.
- Either refuse in both backends, or apply a policy the study saves (for
  example, which face owns a shared edge) in both. For CalculiX, that means
  writing each shared node once, with the chosen value, rather than relying
  on the order of `*BOUNDARY` lines.

**Acceptance.**

- One saved study with two adjacent held faces at different values gives the
  same outcome under either backend: both refuse, or both give the same field
  to CalculiX's printed figures.
- Renaming a face does not change the answer.
- `check()` rejects stated conflicting numbers before anything is meshed.

## F2 - P2: a steady problem with no answer returns a large finite answer

**Where:** `g4fem.Operator.solve` (`g4fem.py:507-561`).

A body with no held face, and nothing else that fixes its temperature level,
has no steady state. `solve` hands one back anyway, with no warning:

```text
27 nodes, dense, 10 W/m2 in through x-, nothing held: returned -6.321e+15 to -6.321e+15; warnings: none
27 nodes, dense, a source and a film whose h is 0: returned -1.707e+16 to -1.707e+16; warnings: none
216 nodes, sparse, 10 W/m2 in through x-, nothing held: returned -7.381e+14 to -7.381e+14; warnings: none
216 nodes, sparse, a source and a film whose h is 0: returned -1.594e+16 to -1.594e+16; warnings: none
a stack's potential with neither face held: raised LinAlgError: Singular matrix
```

A matrix that is singular only to rounding gives a finite, confident-looking
number. One that is exactly singular raises numpy's `LinAlgError`, not a
`FemError`. Either way, this breaks the module's own promise that a condition
it cannot assemble is "said in words", and section 4 of `test_fem_backend.py`
("What it will not assemble, it says").

**Why it matters now.** No caller reaches this today: `meshfem` requires a
held face, and the Joule operator always holds its left face. But a face
painted with only a film or a flux is exactly what stage 6 adds. A film
coefficient that is a model quantity can pass through zero at run time. The
conduction bar never solves for a steady state, so a zero film there just
means an insulated face. A steady solve on a solid has no such way out.

**Fix.** Check the structure before solving. Every connected part of the mesh
needs at least one held node, or a film face with h > 0 at this call. If not,
raise a `FemError` that names the faces and says what is missing. A residual
check after the solve (`|Ku - f| / |f|`) would also catch near-singular
systems the structure check lets through.

**Acceptance.** Each line above raises a `FemError` that names the problem,
and every existing test passes unchanged.

## F3 - P3: a mesh point that no element uses crashes the backend, or makes every value NaN

**Where:** `g4meshfield.Mesh.problems` / `usable`, and `g4fem.Solid.operator`
(`g4fem.py:881`).

`Mesh.usable` accepts a mesh with a point that no tetrahedron uses. scikit-fem
then numbers its degrees of freedom without that point, and the backend
fails:

```text
Mesh.usable accepts it: 217 points
the spare point last, x- and x+ held: raised IndexError: index 216 is out of bounds for axis 0 with size 216
the spare point first, x- and x+ held: returned 145 of 217 values not finite; warnings: MatrixRankWarning
```

**Why it matters now.** `g4volmesh.Body._read` takes
`gmsh.model.mesh.getNodes()`, which is every node of every entity. For the
three built-in shapes, every node belongs to a tetrahedron. An imported STEP
part with several volumes or embedded points, or a mesh read from a file, is
where unused nodes appear. That is stage 6's first deliverable. The second
outcome is the worse one: a field of NaN, with only a SciPy warning.

**Fix.** Make `g4meshfield` refuse unused points, in words. Make
`g4volmesh._read` keep only the nodes its tetrahedra use, and carry the
renumbering through `face_nodes` and `face_facets`. The F2 connectivity check
would catch this too, but the mesh is the right place to refuse it.

**Acceptance.** Both probe meshes are refused before assembly with a message
that names the point. A gmsh mesh of an imported part with an embedded point
solves.

## F4 - P3: which face gets the heat at a shared edge depends on the order the faces are named

**Where:** `g4fem.Operator._split` (`g4fem.py:254-273`). A node that two held
faces share counts only for the face named first.

The first review's resolution says that when faces agree, "order stops
mattering". That is true of the temperatures, but not of what each face
reports crossing it. On a gmsh cube, `x-` and `y-` are both held at 300 K. The
cube is symmetric about x = y, so the two faces carry the same heat. Each
report credits the edge to whichever face was named first:

```text
named x- first: x- -415.186 W, y- -413.740 W, together -828.925 W
named y- first: x- -413.854 W, y- -415.071 W, together -828.925 W
```

That is a 0.3 % gap, and it shrinks as the mesh is refined: 0.12 % and 0.07 %
on finer meshes. On a structured tensor mesh it is exactly zero, because there
the edge nodes couple only to held neighbours. That is why none of the
existing tests shows it.

**Why it matters.** Stage 6 will let a user ask for the heat through a face
they painted, and stage 7 makes such numbers goals. A number that depends on
the order faces were listed should not reach a goal.

**Fix.** Split a shared node's reaction between the faces that meet there, by
a rule that does not depend on order. One option is each face's own area
weight at that node, which `Solid.face` already computes. Another is to report
the edge separately.

**Acceptance.** Both faces of the symmetric cube report equal flows,
whichever is named first, and the sum is unchanged.

## F5 - P3: the operator accepts any coefficient

**Where:** `g4fem.Operator._scaled` (`g4fem.py:330-338`).

```text
k = 1.0: returned 300 to 444.3
k = -1.0: returned 205.6 to 371.3; warnings: none
k = 0.0: raised LinAlgError: Singular matrix
k = nan: returned 48 of 64 values not finite; warnings: none
```

A body that is heated, and held or cooled to 300 K on its faces, comes back
colder than 300 K when its conductivity is negative. Today every caller checks
first: the bar's `k_of_T`, `meshfem`'s `positive()`, and the species method
skipping a diffusivity of zero or below. The backend is the last line of
defence, and stage 6 adds callers that pass per-element coefficients through.

**Fix.** Refuse non-finite and negative coefficients in `_scaled`, with a
`FemError`. Allow zero in the rate calls, where the species method uses it
beside a stated flux, and refuse it in `solve`.

**Acceptance.** The last three lines above raise `FemError`s that name the
coefficient, and nothing in the suites changes.

## F6 - P3: the roadmap's stage 5 section still says things it later reverses

`ROADMAP.md:749-762`, under "What it does not do", still says:

- "No study can reach the backend at ndim = 3";
- the side channel "has no stage yet";
- `g4fem.py` "is 795 lines".

The review paragraphs below them reverse the first two: there is `meshfem`'s
`backend` option, and there is stage 5b. The file is now 885 lines. A reader
who stops at "What it does not do" gets the wrong idea about the path stage 6
is told to build on. Mark those lines as superseded, and point to the
corrections below them.

## Observations, not defects

- **The g4fem energy balance cannot fail.** In `meshfem` with
  `backend: g4fem`, the balance is the reaction, meaning the row sums of the
  operator, compared with the load. The log says so, but `check_fem_study.py`
  still asserts it is below 1e-9, and it cannot be otherwise. What actually
  checks that solve is the CalculiX comparison. A balance that can fail would
  compute the heat through each held face a second way: `k grad T . n`
  integrated over the face's triangles from the element gradients. How far
  that is from the reaction is also a useful measure of mesh quality for
  stage 6.
- **Boundary values are one number per face.** A held face takes one value
  (`u[surface.nodes] = float(held[name])`), and a film takes one `(h, T)` per
  face. That is enough for painted faces in stage 6. It is not enough for
  stage 8, where a wall temperature or film arrives from another solver as a
  value per node. When that is added, use scikit-fem's
  `condense`/`enforce` for the nodal values rather than extending the
  hand-written condensation in `solve`.
- **The tripwire.** `g4fem` writes no element matrix, shape function or
  preconditioner. It does do its own global assembly, pair decomposition,
  Dirichlet elimination and reaction recovery, in 885 lines. CalculiX checks
  that code on a real mesh, so it is verified. But it is the part that would
  grow if each new boundary condition were written by hand.
- **The stage 5 commit is not self-contained.** `8f96893` does not import:
  `g4interview.py` needs `g4viewui`, which arrived in `5541841`. `HANDOFF.md`
  already says this. A `git bisect` across stage 5 has to skip that commit.

## What to do before stage 6

1. **F1.** Decide the contract at a shared edge, refuse or a saved policy, and
   make both backends keep it, with the check at `check()` time where the
   values are numbers.
2. **F2 and F3.** These are the first two ways painted faces and imported
   parts will fail. Make both fail in words.
3. **F4 to F6**, at any time before stage 7 turns per-face numbers into goals.
   F6 is a two-line edit.

## Fresh verification and limits

All of these are fresh runs on this machine, on 18-19 September 2026:

- **Regression tier.** `tests/run_all.py` on a clean export of `a9cc8a1`:
  **all 51 groups passed**, including `fem_backend` (36 tests) and
  `explicit_shapes` (21).
- **Scenarios.** `scenarios/run_all.py` on the same export: **22 scenarios,
  153 checks, all passed**, in 904 s.
- **Solver tier, the stage 5 part.** `tests/run_engines.py` for
  `fem_calculix`, `fem_study`, `calculix_integration`, `calculix_field` and
  `meshed_heat`: **5 of 5 passed**, nothing skipped.
- **Solver tier, in full.** `tests/run_engines.py`, run from the repository
  at `a9cc8a1` with nothing else running: **25 of 25 passed, nothing
  skipped**. That covers every Cantera, pycalphad, CalculiX, meshfem,
  OpenFOAM, OpenMC, preCICE and Geant4 check, and the app-numerics checks up
  to `qualified` (1,105 s). It ran from the repository rather than an export
  because WSL may not see this session's temporary folder.
  - The 23 checks up to `qualified_studies` finished before 00:52, on an
    unchanged `a9cc8a1`.
  - At 00:56 another session began repairing this review's findings in the
    same tree (`g4fem`, `g4volmesh`, `g4native`, `g4meshfield`, tests).
    `manufactured` was running when that began, and `qualified` ran entirely
    during it, so those two passes are not clean evidence for `a9cc8a1`.
    They were re-run on the clean export, with nothing else running: both
    passed, `manufactured` in 597 s and `qualified` in 1,149 s. So all 25
    checks have passed on `a9cc8a1`.
- **Snapshots.** `tests/domain_snapshot.py` and `tests/study_snapshot.py` were
  taken on the three exports; the results are in the table at the top.
- **The first review's probes** (`tests/repro_stage5_review.py`) behave as its
  resolution says. F1 prints `{'x-': 300.0, 'x+': -300.0}`. F2 stops at the
  refusal, which names both faces, the node and both values.

Limits:

- The speed figures were taken with the other suites running, so they are
  ratios, not timings.
- I did not re-derive the stage 5 claim that 20 discretisation formulas became
  10, nor the speed of the cooled plate.
- Stage 5b was checked only as far as stage 5's numbers depend on it: its
  tests, the source scan, and identical domain cases and studies. Its
  scale-between-calls rule was read, not probed.

Run the probes from the repository root. F1 and F4 need gmsh, and F1 also
needs `tools/solvers/calculix/ccx_static.exe`; each says so and skips when
they are absent.

```powershell
python tests/repro_stage5_review2.py
```

The probes print what the code does rather than asserting it, so they run to
the end on the code as it is.

## Resolution, 19 September 2026

All six are closed. Each is pinned in section 6 of `tests/test_fem_backend.py`
(19 tests; 16 of them fail on `a9cc8a1`, and the other 3 pin what must not
change), with the engine page's control in `tests/test_backend_connections.py`
and the two backends held to each other in `tests/check_fem_calculix.py`.

**F1 - one contract at an edge, in both backends.** The contract is refusal,
with a saved way out: two held faces that meet at different values are
refused unless the connection says which face keeps the edge -
`edge_precedence`, a list of faces in the order they keep one, or a map of such
lists by body, like `boundary`. Where it names a face, the first listed face
that holds a node keeps it, in both backends.

- The rule is written once for each side of the bridge and kept the same:
  `g4volmesh.resolve_held` for the deck and the bridge, and
  `g4fem.Operator._agree` / `_applied_order` for the backend, where a held value
  can change between calls. The bridge applies it on the mesh's own nodes
  (`body.face_nodes`) before either backend runs, so a quantity-valued face is
  checked at every solve.
- `check()` refuses two stated numbers on faces that meet before anything is
  meshed. Which faces of a primitive body meet follows from their names
  (`g4volmesh.faces_meet`: every pair except the two ends of an axis and a
  shell's bore and skin); a face name this module did not give is left to the
  mesh.
- Where a precedence settles a shared node, the CalculiX deck writes each held
  node once, with its one value, rather than one `*BOUNDARY` line per face in
  sorted order. Where every face agrees with its neighbours there is no last
  line to win, and the deck keeps one line per face - so every deck the app
  wrote before is written the same, byte for byte, and
  `check_fem_calculix.py`'s three existing cases read 2.1e-8, 0.0 and 2.2e-8 K
  beyond CalculiX's printed figures, as before.
- The engine page has the precedence in a box under the held faces - *the edge
  takes the first of* - and checks the faces as they are typed, so a clash is
  reported there before anything is saved.

Acceptance, measured:

- *The same outcome under either backend.* The review's probe box: both refuse
  (`repro_stage5_review2.py` now stops at the deck's refusal, naming both faces
  and `edge_precedence`). A tube in `check_fem_calculix.py` with an end held at
  450 K meeting a 700 K bore and a 300 K skin: both refuse without a
  precedence; with `("inner", "outer", "z-")`, both hold the 103 shared nodes
  at the same values and agree node by node 1.6e-8 K beyond CalculiX's printed
  figures.
- *Renaming a face does not change the answer.* The deck's held nodes and
  values are identical with `y-` renamed `a-cold` (and the precedence renamed
  with it) - `test_renaming_a_face_does_not_move_its_edge`.
- *`check()` rejects stated conflicting numbers before anything is meshed* -
  `test_check_refuses_stated_values_before_anything_is_meshed`, and at run
  time for a value that is a quantity -
  `test_the_bridge_refuses_a_conflict_that_appears_at_run_time`, in both
  backends, before either runs.

**F2 - a steady problem with no answer says so.** `Operator.solve` checks, before
solving, that every connected part of the body has a held node or a film whose
coefficient is above zero at that call, and refuses otherwise with a
`FemError` naming the held faces and the films that exchange nothing; after
solving, it refuses an answer that misses its own equations by more than 1e-6
of what drives them, and turns numpy's `LinAlgError` into a `FemError`. All
five of the review's lines raise it (`nothing fixing its level`), and a film of
1e-300 - past the structure check, singular to rounding - is caught by the
residual. Every existing test passes unchanged.

**F3 - a point no element uses.** `g4meshfield.Mesh` refuses it, naming the
point and its coordinates, after the checks that already existed so that an
earlier, more specific fault is still the one reported. `g4volmesh._read` keeps
only the nodes its tetrahedra use and renumbers from 1 through the faces and
their triangles, because a deck states its node set as a run. Both probe
meshes are refused with the point named (216, and 0); a gmsh model with a stray
vertex outside the body and an embedded one inside it meshes to one node fewer
than gmsh returned, keeps the embedded point, and solves between its held
300 and 400 K to 1e-9 K.

**F4 - who carries the heat at a shared edge.** A node two held faces share is
split between them by each face's lumped area there (`Solid.face` already
integrated it; held faces now keep it). The review's cube now reads x- -414.520
W and y- -414.405 W whichever face is named first - each the mean of the two
orders it used to give - with the sum unchanged at -828.925 W. The remaining
0.03 % between them is the gmsh mesh's own asymmetry about x = y: the test is
therefore a mirror, the x- face of a mesh against the y- face of the same mesh
with x and y exchanged, which agree to 1e-9 and did not under the old rule.

**F5 - coefficients.** `_scaled` refuses a negative or non-finite coefficient,
scalar or per element, naming the value and the element; `solve` refuses zero;
a rate still takes zero. The review's three lines raise, and nothing in the
suites changed.

**F6.** The three lines of stage 5's "What it does not do" that the later
sections reversed are marked as superseded and point at what replaced them;
the line count is given as it was and as it is (1,057).

**The observations.** None was changed. The g4fem balance in `meshfem` is still
the identity the log says it is; an independent one - `k grad T . n` over each
held face's triangles against the reaction - is the better check and a
mesh-quality measure, and is left for stage 6, where painted faces make it
worth having. Boundary values stay one per face. The tripwire note is right
and is why F1's rule lives in two small functions rather than in the solve.

**Verified afterwards.**

- Against a clean export of `a9cc8a1`: the 27 shipped studies identical in
  every final number, recorded field, sample count and step count, and the 21
  cases of `tests/domain_snapshot.py` identical, bit for bit.
- `tests/run_all.py`: all 51 groups, with `fem_backend` at 55 tests.
- `scenarios/run_all.py`: 22 scenarios, 153 checks.
- `tests/run_engines.py`: 25 of 25, nothing skipped. Every check's output was
  kept and compared line by line with the stage 5b run: the CalculiX and
  meshfem checks print what they printed, apart from the shared-edge case
  that is new and the backend's version number.

**And one correction this turned up in stage 5b.** Comparing the solver tier
line by line found `check_coupled_burn` printing the uranium a step destroys
0.05 % apart from the stage 5b run. Stage 5b had attributed exactly that
difference to its new rule - a shape scaled to its surrogate's number between
calls - on one run of each version. Run again, the check scatters by that much
between runs of the same code: one run in six of the code before stage 5b,
and some runs of `a9cc8a1` and of this code. And a trace shows it never reaches
the rule: `CoupledModel.shape_of` is called in none of the solver checks. The
review's limit that the rule "was read, not probed" is therefore right, and
stronger than it says - nothing in the solver tier probes it; only the tests
in `test_explicit_shapes.py` do. `ROADMAP.md`, `SCIENTIFIC_VALIDATION.md` and
`HANDOFF.md` are corrected. Why the burn scatters is not established here; its
assertions hold on every run.
