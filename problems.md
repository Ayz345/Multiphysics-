# Stage 2 review — 15 September 2026

Reviewed HEAD: `73727c6`, including stage 2 (`178eb2a`) and subsequent stage 0 changes. Application code was not modified during this review.

## Verdict

Stage 2 demonstrably transfers profiles without reduction, but its runtime contracts and convergence checks have four reproducible gaps. Repair these before treating the typed field interface as a dependable foundation for stage 3. This does not require replacing the stage 2 design.

The existing `tests/test_typed_ports.py` passes **31/31** on the installed Python 3.13 interpreter. Independent probes in `tests/repro_stage2_review.py` reproduce the findings below on the same checkout. The probe script reports current behavior; it is not a passing regression gate and is deliberately not added to `run_all.py`.

Run from the repository root:

```powershell
& 'C:\Users\Casper\AppData\Local\Programs\Python\Python313\python.exe' tests/test_typed_ports.py
& 'C:\Users\Casper\AppData\Local\Programs\Python\Python313\python.exe' tests/repro_stage2_review.py
```

The full regression suite, native solvers, and all 27 study comparisons were not rerun in this review. Their earlier results in ROADMAP.md are historical evidence, not fresh verification. Subsequent stage 0 changes deliberately removed false recorded profiles from nine studies; the stage 2 claim of identical recorded fields is therefore specific to its original comparison.

## F1 — P1: payload direction is not checked against the port declaration

**Code:** `g4system.py:1707` (`_shape_problems`), `g4system.py:336` (`ProfileRank`), `g4system.py:1814` (`_gather_inputs`).

Both connected ports declare `frame="depth"`. The producer returns a valid `Field` with `axis="r"`. Validation returns no errors and the consumer receives the radial field on its depth-declared input:

```text
F1 declared depth, actual axis: r errors: []
```

Static checking compares the two port declarations. Runtime checking calls `Field.problems()`, which checks numerical structure but not consistency with either port's frame. `Rank.problems(value, label)` is not given the port specification, so it cannot enforce this contract. A reader can interpret radial cells as a thickness profile despite declaring its expected direction.

**Fix:** validate payload metadata against declared output and input metadata when values are published or transferred. Define how unspecified metadata behaves; preserve compatibility for unspecified legacy ports. Refuse a known conflicting axis before the consumer runs. Add a test with matching declarations but a conflicting actual field, including an engine-produced value.

## F2 — P2: a connected required profile can be absent without an error

**Code:** `g4system.py:336` (`ProfileRank.problems`), `g4system.py:1814` (`_gather_inputs`), `System.validate`.

A sink declares `required=True`. Its wire exists, but the source emits `None`. The simulation completes, the sink receives `None`, and validation reports no errors:

```text
F2 required connected profile: None result: -999.0 errors: []
```

The `-999` value is the probe sink's explicit missing-data sentinel, not an application-generated value. It demonstrates that consumer execution continued with absent required data. Today `required` checks only wire existence, while missing output keys and `None` both become the optional profile default. This makes an absent engine answer indistinguishable from an intentionally unwired optional input.

**Fix:** retain `None` for optional profiles, but refuse an absent value on a required input once its producer should have been evaluated. Account explicitly for algebraic-loop initialization so an initial seed is not mistaken for a completed producer response. Test both a returned `None` and an omitted output key, with ordinary and macro producers.

## F3 — P1: profile convergence ignores measures and incompatible spatial identity

**Code:** `g4system.py:259` (`field_step`), `g4system.py:336` (`ProfileRank.change`/`relax`), coupling consumers at `g4system.py:2319` and `g4system.py:2424`, algebraic-loop consumer at `g4system.py:2664`.

Two local fields have identical edges and values `[300, 600]`, but their cell measures change from `[1, 1]` to `[1, 9]`. The physically weighted mean changes from 450 to 570 while the convergence residual is zero. Changing the axis and body also reports zero:

```text
F3 changed weighted mean: 450.0 570.0 reported change: 0.0
F3 incompatible axis/body change: 0.0
```

`field_step` compares only values (remapping when edges differ) and copies the new measures, axis and body without checking compatibility. These residuals feed both iterative engine coupling and algebraic loops. Consequently the machinery can declare convergence while the meaning of the field changes. The probe establishes the incorrect residual directly; it does not claim to have reproduced a wrong result in a shipped study.

**Fix:** reject incompatible body/axis/kind changes unless a deliberate mapping operation handles them. Require stable physical support within an iteration, or include supported measure changes in convergence criteria and conservative relaxation. Use `Field.compatible` where appropriate, but note that it does not check measures. Add convergence and relaxation tests for changing measures, spatial identity, and compatible regridding.

## F4 — P1: an explicit reduction bypasses field validation

**Code:** `g4system.py:384` (`_reduced`), scalar branch of `g4system.py:1814` (`_gather_inputs`), ordinary output publication in `_evaluate`.

A normal block returns a profile with decreasing edges `[0, 1, 0.5]`. `Field.problems()` correctly rejects it. Connecting that output to a scalar input with `reduce="max"` nevertheless completes and returns 600:

```text
F4 invalid field: ['cell edges must increase: [0.0, 1.0, 0.5]'] accepted reduction: 600.0
```

The profile-input branch validates the field, but the scalar reduction branch only checks the resulting scalar. `_reduced` checks the Python class and calls `Field.reduced`, without first checking whether the field is valid. Ordinary outputs are not validated centrally before this reduction. Thus adding an explicit reduction removes validation of the source data.

**Fix:** validate the original profile, including its port contract, before any reduction or scaling; retain the check on the resulting scalar too. Add regression cases for malformed edges, inconsistent value counts, invalid measures and nonfinite source values on reduction wires.

## Completion recommendation

Keep the achieved work: unreduced transport, explicit reductions, rank dispatch, profile recording, restart support and compiler wiring. Deferring `mesh_field` to stage 3 and retaining the documented legacy side channel are not new defects in this review.

Before closing these findings, turn the probes into tests asserting refusal or a meaningful residual, rerun the typed-port and field/coupling/restart suites, and verify scalar-study compatibility. The new runtime checks must preserve optional profile inputs and intentional reductions while rejecting the cases above.

## Resolution — 15 September 2026

All four findings are fixed in `g4system.py`, and each probe is now a set of
regression tests in section 4 of `tests/test_typed_ports.py` - 23 tests that
assert a refusal or a meaningful residual. Run against the commit this review
read, those tests fail in 29 places; against the fixed code all 54 typed-port
tests pass. `tests/repro_stage2_review.py` still runs, and now prints a refusal
or a nonzero change for each finding where it printed an accepted value.

**F1 — fixed.** A field is held to the port it travels on, not only the two
ports to each other. `ProfileRank.problems` takes the port, and a field whose
`axis` contradicts the port's declared `frame` is refused. The value is checked
where it is consumed - against the producer's output declaration and then the
reader's input declaration, before any wire scales or reduces it - where an
engine's answer is received, and where a profile port is recorded, so a field
that nothing reads is still checked. Unstated metadata is not checked: a port
with no `frame`, or a field with no `axis`, behaves exactly as before. Tests:
`AFieldIsWhatItsPortSaysItIs`, including a radial field sent by an engine.

**F2 — fixed.** A wired required input that arrives empty is refused once its
producer has been asked - a returned `None` and an omitted output key alike.
"Asked" is tracked rather than inferred. An ordinary block is evaluated before
its readers. An engine counts once it has been called in this run, or once its
answer has been restored from a restart record. A member of an algebraic loop
counts once it has been evaluated in the current solve, so the first sweep's
seed is not taken for an answer. Optional profile inputs still read `None`.
Tests: `ARequiredProfileHasToArrive`, with ordinary and macro producers, a loop
seed, and a loop member that answers nothing.

**F3 — fixed.** `field_step` is the one comparison every iterating path uses:
the engine coupling loop, the implicit macro step, the side channel's
relaxation and the algebraic loop. It now refuses two iterates that disagree
about kind, axis or body, and iterates whose cells gain or lose measures. A
change of a cell's measure counts in the residual, and where measures move the
relaxation blends what the cells hold - the measure, and the measure-weighted
value - instead of the values alone. Where no measure moves, the arithmetic is
unchanged to the bit, and a field on new cells is still compared by remapping.
Tests: `ConvergenceSeesWhatTheCellsMean`, including an algebraic loop whose
field turns direction between sweeps.

**F4 — fixed.** Before a wire reduces or scales a profile, the field is checked
against its producer's declaration, and `_reduced` checks the field it is given
as well; the check on the resulting scalar is kept. Tests:
`AReductionChecksTheFieldItReduces` - decreasing edges, a value count that does
not fit, the wrong number of measures, a zero measure, a NaN, and a direction
that contradicts the producer, each on `max` and `mean` wires.

**What was verified afterwards.** No shipped study uses a profile port, and all
27 give the same final numbers, recorded fields, sample counts and step counts
as the reviewed commit, compared exactly with `tests/study_snapshot.py`.
The typed-port suite passes 54 of 54, `tests/run_all.py` 46 of 46,
`scenarios/run_all.py` all 22 scenarios and 153 checks, and
`tests/run_engines.py` 20 of 20 - Cantera, pycalphad, CalculiX, meshfem,
OpenFOAM, OpenMC, Geant4 and the numerics checks, among them every check
that moves a profile or iterates a coupling.
