# Current repair status — 12 September 2026

The seven findings in the 8 September review below are repaired in the working tree. The historical report is retained for its reproductions; its statements about remaining defects describe that earlier version.

| Historical finding | Current evidence |
|---|---|
| 1. Shared inventory consumers | `test_review_stage5.ASharedInventoryReachesTheNextEngine`; `test_roadmap_repairs.CouplingAndRestart` also checks a reader ordered before its writer. |
| 2. Field iteration rollback | `test_review_stage5.ARewindKeepsTheAnswerItIsConverging`; shared composition now participates in convergence and survives iteration rewind, while abandoned steps restore it. |
| 3. Precompute restart | `test_review_stage5.ARestartDoesNotReInitialise`; precomputed coefficients and provenance are restored too, with a JSON restart regression. |
| 4. Delay history | `test_review_stage5.BuiltInHistorySurvives`. |
| 5. OpenMC profile direction | `test_review_stage5.AProfileIsCheckedBeforeItIsRemapped`; outgoing mesh direction is also checked by `test_roadmap_repairs.OpenMCProfileDirection`. |
| 6. Heating plus cooling | `test_review_stage5.HeatingCombinesWithCooling`; local source ordering is tested in both domain orders. |
| 7. Advertised outputs | `test_review_stage5.WhatIsAdvertisedIsProduced` and method/physical contract suites. |

Additional stages 1–7 repairs cover regional input ownership, reaction and transported sensible enthalpy (including temperature-dependent heat capacity and zero reference reaction heat), spherical contact stress, signed combined restraint stress, consistent gap/contact roughness and displacement, geometry-sensitive restart, and qualification that rejects incomplete refinement or missing requested restart evidence. Fifteen regressions are in `tests/test_roadmap_repairs.py`; qualification regressions are in `tests/test_qualify.py`.

Application verification found and repaired two separate defects: clock settings pushed Run outside the viewport; opening a saved study re-derived its physics and silently removed cooling. Opening now preserves saved methods, parameters and coupling configuration, clears stale results, and opens the model review. All 27 shipped files are checked through the loading callback; actual Tk widgets expose all 368 catalog settings and remain reachable at 1000x620.

A live desktop run of `studies/27_converge_plate.json`, opened using System model > Open > Next > Run, completed all seven refinement runs at the saved 4000 s duration. The displayed base result was 724.932 K, finest spatial result 725.271 K, extrapolation 725.353 K with a 0.102 K band, and worst interface balance 7.96e-16. The results graph was inspected after closing the run dialog.

Verification evidence and scope are recorded at the top of `MULTIPHYSICS_ROADMAP.md`. This closes the reproduced defects, not every broader physics ambition: experimental validation and general multidimensional multiphysics extensions remain outside the verified workflows.

---

## Historical review (8 September 2026)

# Review of roadmap stages 1–5

Review date: 8 September 2026

This supersedes the earlier stages 1–3 report. The earlier fixes are present, but stages 1–5 are not all complete. Stage 5 still has reproducible correctness gaps involving shared composition, field iteration, and restart. This records the latest review of the working tree, including uncommitted changes. No application code was edited. Code line numbers refer to the reviewed version and may move.

## Stage assessments

| Stage | Assessment |
|---|---|
| 1 — Physical contracts | Mostly repaired. Catalog inconsistencies and an unchecked field direction remain. |
| 2 — Spatial 1D coupling | Substantially implemented, including temperature-dependent heat capacity. Combining spatial heating with cooling still fails. |
| 3 — Geometry and meshing | Verified for the documented primitive-body, steady-conduction scope. Previous mapping and boundary fixes are present; full nodal results export to VTK. |
| 4 — Spatial engine pairing | Demonstrated with real OpenMC and a per-slice thermal-resistance model. The direction check needs strengthening. |
| 5 — Stateful strong coupling | Incomplete: shared composition, rollback of fields, and restart handling still have reproducible problems. |

## Remaining problems

### 1. [P1] Shared inventory does not reach production consumers

**Stage:** 5. **Code:** `g4compile.py`, `_live_snapshots`, approximately lines 425–440; engine requests in `g4engine.py`, around line 1740; material construction in `g4native.py`, around line 798.

The MaterialState registry receives depleted inventories, but production snapshots still read the original region mixture or internal molecular inventory. Engine requests do not carry the shared registry, and OpenMC still rebuilds nuclides from connection settings.

**Evidence:** A carrying burner published `{'atom_densities': {'U235': 96.03}}`, while a reader request retained fresh composition `{'fresh_fuel': 1.0}` and had no shared material-state payload. Production-code inspection confirms the missing consumption path. Publishing inventory alone does not establish shared state.

**Fix:** Wire accepted material inventories into production snapshots and native consumers, with explicit units, conversions, ownership, and precedence over initial definitions. Prevent rejected iterations from publishing accepted composition.

**Acceptance:** Verify actual downstream engine inputs change after depletion, including across rollback and restart.

### 2. [P1] Rewinding a carrying engine breaks field convergence

**Stage:** 5. **Code:** `g4system.py`, `_converge_exchange`, approximately lines 1668–1674.

Each sweep restores `field_out` to the beginning-of-step checkpoint before capturing the field used for residual calculation and relaxation. The comparison is against the previous timestep rather than the previous coupling iteration.

**Evidence:** A carrying burner emitting a two-cell heat-source field `[0.4 * value, 0.6 * value]` converged for a one-step run. Extending it to two steps failed at time 1 after 20 sweeps, with residual about 0.0102 against tolerance 0.0001.

**Fix:** Keep iterative field estimates separate from physical state checkpoints. Rewind physical state for each trial while retaining the previous iteration's estimate for relaxation and convergence checks.

**Acceptance:** A carrying spatial-field case must converge over multiple macro timesteps, advance physical state exactly once per accepted step, and agree with a reference solution.

### 3. [P1] Restart reruns precompute engines

**Stage:** 5. **Code:** `g4system.py`, approximately lines 2552–2555, where the first loop index selects `initial_groups`.

A resumed run selects initialization groups again and reevaluates precompute engines at the restart time instead of preserving their original responses.

**Evidence:** A precompute source returning `1 + request.t0`, connected to an integrator, produced 4 over an uninterrupted run from time 0 to 4. Splitting at time 2 and resuming produced 8 because the source changed from 1 to 3.

**Fix:** Restore precomputed outputs, fields, and coefficients. Distinguish fresh initialization from restart and skip precompute on resume unless explicitly reinitializing.

**Acceptance:** Uninterrupted and serialized split runs must agree for a time-sensitive precompute adapter, including field outputs.

### 4. [P1] Restart omits built-in delay history

**Stage:** 5. **Code:** `g4blocks.py`, `Delay.configure` and `Delay.advance`, approximately lines 784–790.

Delay stores history in private `_buffer`, inherits `carries_state = False`, and resets its buffer during configuration. Its history is therefore absent from restart state.

**Evidence:** Clock → Delay(steps=2) → Integrator produced 6 over an uninterrupted run from time 0 to 6. Splitting at time 3 and resuming produced 3.

**Fix:** Checkpoint and restore the delay buffer and position. Audit other built-in blocks for private history and random-generator state. Explicitly identify blocks whose state cannot be restored.

**Acceptance:** Require uninterrupted/split equivalence at several checkpoint times, including before and after the buffer fills.

### 5. [P1] OpenMC accepts a temperature profile along the wrong direction

**Stages:** 1 and 4. **Code:** `g4native.py`, temperature-feedback remapping, approximately lines 824–827.

The consumer remaps the incoming field without checking its axis against the configured partition axis. Basic field validity does not establish spatial compatibility.

**Evidence:** With `examples/engines/segmented_model.xml` configured along z, a radial temperature field was accepted and its eight temperatures, 600–1300 K, were assigned to axial cells 100–107. This was reproduced during native model construction; a transport solve was unnecessary.

**Fix:** Validate axis, body identity, and partition compatibility before assigning temperatures. Require an explicit supported transformation when coordinate systems differ.

**Acceptance:** Compatible fields map correctly; mismatched axes, bodies, and partitions fail clearly.

### 6. [P1] Spatial heating rejects legitimate cooling contributions

**Stage:** 2. **Code:** `g4blocks.py`, `ThermalBar.heating`, approximately lines 1326–1332.

The earlier lost-positive-source issue is fixed, but the new check rejects a negative remainder between net scalar heat input and a spatial heating profile. That remainder can be legitimate cooling from convection or ambient radiation.

**Evidence:** A 10 W spatial profile `[3, 7]` plus −2 W cooling gives net input 8 W. The block raises an error because the profile carries 10 W while the scalar input is 8 W.

**Fix:** Represent signed heating and cooling contributions with defined spatial allocation. Validate source normalization separately from the net energy balance.

**Acceptance:** Positive spatial heating must combine with negative scalar and spatial sinks and produce the expected net power and temperature response. Truly inconsistent mappings must still be rejected.

### 7. [P2] Catalog output contracts remain inconsistent

**Stage:** 1. **Code:** `g4catalog.py`, embrittlement around lines 760–764 and defect kinetics around line 926; `tests/test_method_contracts.py`, `test_no_capability_advertises_what_nothing_produces`.

The existing contract test fails with these advertised-versus-produced quantities:

| Capability | Advertised quantity | Produced quantities reported by the test |
|---|---|---|
| defect_kinetics | swelling | defect_conc |
| embrittlement | dbtt_shift | swelling, yield_strength |

A goal can resolve to a method that cannot produce the requested output.

**Fix:** Correct capability declarations or implement the missing outputs, maintaining consistent physical meaning and names.

**Acceptance:** Pass the existing test and verify goal resolution returns a method that actually produces the requested quantity.

## Verification results

Fresh focused unit tests: **302 run, 301 passed, 1 failed**.

| Test group | Passed | Failed |
|---|---:|---:|
| test_stateful_coupling.py | 45 | 0 |
| test_review_findings.py | 17 | 0 |
| test_thermal_geometry.py | 36 | 0 |
| test_volmesh.py | 26 | 0 |
| test_fields.py | 42 | 0 |
| test_implicit_coupling.py | 30 | 0 |
| test_engine_state.py | 18 | 0 |
| test_method_contracts.py | 14 | 1 |
| test_physical_contract.py | 16 | 0 |
| test_native_engines.py | 57 | 0 |

Additional benchmarks:

- **Meshed heat:** `tests/check_meshed_heat.py` passed. Worst temperature error decreased from 28.07 K to 15.25 K to 8.08 K as mesh size decreased from 1.60 mm to 1.10 mm to 0.80 mm. The 1D and 3D mean temperature rises agreed within 1.83%.
- **Spatial transport feedback:** `tests/check_coupled_transport.py` passed with real OpenMC. Multiplication factors were 1.186314 at 600 K and 1.167308 at 1500 K, a statistically resolved difference. Eight power slices summed to 4034 W; the feedback loop converged in five sweeps with residual 0.0134 against tolerance 0.02. The thermal partner is the analytic per-slice relation `T = 580 + 0.52 * heat_source`, not a native CFD or full thermal-PDE solver.
- **Native continuation:** `tests/check_openmc_carry.py` passed. Five carried two-year steps agreed with one ten-year schedule, with final activity 7.66839059e13 Bq. This verifies explicit per-step continuation, not stateful implicit spatial coupling.
- **Synthetic restart:** `tests/check_stateful_restart.py` passed for an analytic scalar decay adapter, including JSON restart. This does not cover the failing field, precompute, or Delay cases above.

Additional in-memory reproductions exposed the remaining issues; they were not added as permanent test files. No GUI verification was rerun in this review.

## Roadmap to close stages 1–5

1. **Complete shared material-state consumption (problem 1).** Establish an accepted composition path from state-producing engines to snapshots and native consumers. Check actual engine inputs, including units and conversions.
2. **Repair stateful iteration and restart (problems 2–4).** Separate iterative estimates from physical rollback, preserve precompute results, and serialize built-in history. Add multi-step field convergence and uninterrupted/split equivalence checks.
3. **Close spatial-contract and energy-composition gaps (problems 5–6).** Enforce coordinate compatibility and support signed heating/cooling with an explicit energy balance.
4. **Resolve the catalog failure (problem 7).** Align requested, advertised, and produced quantities and rerun the contract checks.
5. **Validate the features together before marking all stages complete.** Exercise evolving inventory, spatial feedback, strong coupling, cooling, and restart in combined cases. Retain the successful native and meshed benchmarks, and add a real stateful spatial integration case. Separate scalar and single-feature examples do not cover the reproduced failures.

Stage 3's documented scope has supporting numerical evidence. Stages 1, 2, and 4 need the targeted corrections above. Stage 5 needs end-to-end correctness work before its completion claim is supported.
