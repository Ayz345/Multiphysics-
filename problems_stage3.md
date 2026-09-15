# Stage 3 review — 15 September 2026

Reviewed the uncommitted stage 3 implementation on top of `81ba67a`. The application source was not edited by this review. This report concerns stage 3 only; `problems.md` records the earlier stage 2 review, whose fixes now have passing regression tests.

## Assessment

Mesh-backed fields, rank dispatch, explicit mapping contracts and preCICE integration are implemented. The targeted suites pass: `tests/test_mesh_fields.py` **30/30**, `tests/test_typed_ports.py` **54/54**, including the four stage 2 repair areas. Three independent probes nevertheless reproduce gaps in the new contracts. Repair F1 and F2 before calling the general mesh-transfer foundation complete; F3 also needs a defined signed-field policy.

The full 47-group runner and all 27 study comparisons were not rerun in this review. Earlier results reported in ROADMAP.md should not be read as fresh verification here. The stage 3 changes remain uncommitted.

The real `tests/check_mesh_exchange.py` was rerun successfully using `.venv-engines/Scripts/python.exe`: OpenMC deposited **14.9679566 W** in **1,280 bins**, preCICE carried it to **7,975 CalculiX nodes / 30,714 tetrahedra**, and the actual solver deck contained the same power. Transfer residual: **1.187e-16**; solver energy residual: **1.354e-9**. The conservative alternative also passed with a solver residual of approximately **2.3e-9**. Thus the documented volumetric demonstration works on this checkout; these findings concern cases that demonstration does not exercise.

Reproduce with:

```powershell
& 'C:\Users\Casper\AppData\Local\Programs\Python\Python313\python.exe' tests/repro_stage3_review.py
```

The script prints observed behavior; it is not a passing regression gate. Mapping probes use the existing deterministic test backend to isolate application-side contract defects from preCICE interpolation. They do not imply that preCICE itself is defective.

## F1 — P1: mesh identity omits physical measures

**Locations:** `g4meshfield.py:254` (`Mesh.fingerprint`), `g4meshfield.py:268` (`Mesh.same`), `g4system.py:462` (`mesh_field_step`), `MeshFieldRank.through`.

Two distinct, valid vertex meshes have identical coordinates and connectivity, but measures `[1, 1]` and `[1, 9]`. Vertex measures cannot be recovered from their coordinates: they describe the physical volume represented by each tally point. Nevertheless `Mesh.same` returns true because the fingerprint excludes measures.

With local values `[300, 600]`, the weighted means differ, but convergence reports zero:

```text
F1 same mesh: True means: 450.0 570.0 residual: 0.0
F1 sink expected measures: [1.0, 9.0] received: [1.0, 1.0]
```

The second line comes from a complete `System.run`: a consumer declares the second mesh through `input_mesh`, yet receives the first mesh unchanged, without a mapping. The identity check bypasses the mapping/refusal path. This is not a mutation issue: both meshes were independently constructed.

**Fix:** include physical measures in mesh identity, at least wherever they are independently supplied; distinguish geometric equivalence from equality of the complete discretisation contract if both concepts are needed. Boundary sets/areas should also have an explicit identity policy. A changed measure must not yield a zero mesh-field residual or silently satisfy `input_mesh`. Add both direct comparison and complete-wire regressions using vertex meshes.

## F2 — P1: identity-based mapping cache returns stale watts

**Location:** `g4mapping.py:121–123`, cache lookup in `map_field`.

The cache checks the source Python object identity, target fingerprint and mapping name. `MeshField.values` is a public mutable list, so a producer can update an existing field object between evaluations. No version or content check detects this.

The probe maps `[10, 20]`, updates the same field to `[100, 200]`, then calls the same wire again:

```text
F2 changed source: 300.0 received: 30.0 same cached result: True reported residual: 0.0
```

The map returns the old answer and its old zero balance residual. A current source change is therefore omitted, while the diagnostic appears closed. This was reproduced directly at the production `map_field` API; a wrong result in a shipped scenario was not claimed.

**Fix:** either enforce immutable field snapshots (including values) or use an explicit revision/content-based cache key and invalidate on changes. Do not rely on an unenforced convention. Also define mutation protection for the returned cached result. Add a repeated-map test in which values change while object identity remains the same, verifying both new totals and fresh transfer metadata.

## F3 — P2: signed zero-integral fields crash scaled-consistent mapping

**Location:** `g4mapping.py`, scaled-consistent rescaling and provenance formatting at line 203.

Signed values are currently valid mesh-field inputs. A total field `[-1, 1]` has zero net integral. Mapping it onto two target points nearest the positive source point gives a nonzero unscaled integral. The wrapper computes a scale of zero, then divides by that scale while formatting provenance:

```text
F3 signed zero-integral mapping: ZeroDivisionError float division by zero
```

This is a valid case under the current declared input contract, relevant to signed transfers and vector/tensor components. Avoiding the formatting exception alone is insufficient: multiplying by zero erases the spatial positive/negative structure while preserving its zero sum.

**Fix:** define the admissible domain of scaled-consistent mapping. For zero or ill-conditioned signed integrals, either reject with `MappingError` and recommend an appropriate alternative, or adopt a tested policy that preserves the intended distribution. Handle zero scales explicitly in diagnostics. Test zero, near-zero, opposite-sign, and vector-component integrals.

## What is not a new defect here

Stage 3 deliberately demonstrates one-way volumetric heat deposition between OpenMC and CalculiX; temperature feedback and broader bridge outputs are deferred to stage 4. The roadmap explicitly discloses that surface exchange has not been verified. Those limits should stay visible rather than be mistaken for general surface heat-flux or fluid–structure coupling validation.

Stage 2's original four findings are covered by the freshly passing 54-test typed-port suite. F1 above is a similar physical-measure issue introduced in the new mesh rank, not evidence that the repaired profile path is still broken.

## Resolution — 15 September 2026

All three findings are fixed, in `g4meshfield.py` and `g4mapping.py`; `g4system.py`
did not need to change. Each probe is now a set of regression tests in section 5 of
`tests/test_mesh_fields.py` - 19 tests. Run against the code this review read, 17 of
them fail: 15 on the defects themselves, and 2 only because a field's values are now a
tuple rather than a list. The other 2 pin behaviour that was already right - a
one-signed field is scaled exactly, and new values in a new object are carried again -
and stay as guards. Against the fixed code all 49 mesh-field tests pass.
`tests/repro_stage3_review.py` still runs, and now prints a refusal or the current
answer for each finding where it printed a wrong one.

**F1 — fixed.** A mesh's identity is everything a value on it depends on: geometry,
frame, support, cell type, points, cells, every stated measure, and the named faces
with their areas, compared as sets. Only `name`, a label, is left out. Stated measures
are in because a cloud's cannot be recovered from its coordinates; a tetrahedron's
stated measure counts even inside the tolerance it is checked to, because it is the
measure that weights the values. There is one identity rather than two: every current
use - a reader's own mesh, the iterates of a coupling, the mesh an engine was sent -
needs the whole contract, and a geometry-only equivalence would have had no caller. So
the probe's two clouds are two meshes: an iterate that moves from one to the other is
refused as a different mesh, and a reader holding the second is refused the first
without a mapping, and handed its own mesh and measures with one. Tests:
`AMeshIsEverythingAValueOnItDependsOn`.

**F2 — fixed, twice over.** Meshes and mesh fields are values in fact now: points,
cells, measures and values are tuples, faces and face areas are read-only mappings,
neither class accepts an attribute being set, and a carried field's `transfer` is
read-only too. And the mapping cache no longer relies on that: it is keyed on the
field's digest - its mesh's identity, its kind, location, components, body and every
value - computed from the contents at each carry, so even numbers changed behind the
class with `object.__setattr__` are carried again with fresh metadata. The same values
on the same wire are still carried once. A value copies as itself and pickles as what
it is. Tests: `ACarryIsOfTheValuesNotOfTheObject`.

**F3 — fixed, by a stated domain.** `scaled-consistent` scales by the ratio of two
integrals, so each component has to have one worth scaling by. It is refused with a
`MappingError` that names the component and points to `conservative` or `consistent`
when the component's net integral is under `SCALED_CONDITIONING` - a tenth - of its
absolute integral: the scale inherits the interpolation's error divided by that
fraction, so below a tenth the correction is more than ten times as uncertain as the
interpolation it corrects, and at zero there is no scale at all. It is also refused
when the interpolated integral is zero or of the other sign, where a scale would be
infinite or would turn the distribution inside out. A field of zeros carries zeros
with a scale of one, a one-signed field is scaled as before, and `conservative` and
`consistent` still carry signed fields. The diagnostics never divide by a zero scale.
Tests: `AScaledCarryNeedsAnIntegralToScaleBy` - zero, near-zero, opposite-sign, and a
vector whose y component cancels.

**What was verified afterwards.** The mesh-field suite passes 49 of 49, and the
typed-port (54), volume-mesh (26), native-engine (57), engine-state (18) and field (42)
suites pass beside it. `tests/run_all.py` passes all 47 groups. The real
`tests/check_mesh_exchange.py` passes again on the fixed code: 14.9679566 W from 1,280
OpenMC bins onto 7,975 CalculiX nodes, a transfer residual of 1.187e-16 - the figure
this review saw, and 0.0 in other runs, as preCICE's RBF solve varies in its last bit -
a solver balance of 1.354e-9, and the interpolation 0.537 % low on the integral before
scaling. All 27 shipped studies are identical to `81ba67a` in every final number,
recorded field, sample count and step count, compared exactly with
`tests/study_snapshot.py`; `g4system.py` and the bridges were not touched by these
fixes, so that is a measurement of nothing moving rather than of a repair. The
scenarios and the rest of the engine tier were not rerun after these fixes, because
nothing they exercise changed: they passed on stage 3 before the review, 22 scenarios
with 153 checks and 21 of 21 engine checks. The stage 3 work remains uncommitted.
