# Stage 7b, M0c (fc5dac8) - review, round 2 (the last), with the C7 mends read

- **Commit reviewed:** fc5dac8, parent 9b3b0f4.
- **Reviewer:** 7 October 2026, 07:40 onward.
- **Export:** a clean `git archive` export, in `C:/dev/reviewer_stage7b/ex_fc5dac8`.
- **Probes:** no new repro file. The output is in `keep/m0c2_*` in `C:/dev/reviewer_stage7b`.

**Verdict: holds.** F1 is resolved as accepted. G1 is P3; one observation.

## F1 on fc5dac8

**Landed as left.** `problems_stage7b_review6.md` is my text followed by the resolution; `tests/repro_stage7b_review6.py` is byte-identical.

- **(a), the records.** HANDOFF's g4molecule row says the phase is carried by a label only, and names 01's Jacket and Core and 02's Breeder (displacement energy on a solid's 40 eV) as reading solid until M0b. The repro's last line reads False, as the acceptance asked.
- **(b), the test.** `AnUnlabelledLiquidStillReadsAsItsLargestPart` pins sodium and FLiBe by their parts, and 01 and 02's bodies, as reading solid today; M0b inverts it.
- **The fallback** goes with M0b, as routed.

## The C7 mends, read and probed

- **An unknown load is said** (`keep/m0c2_load_note.txt`):
  - 08: "a load of mass_flow 3 kg/s on Stack is no load this app applies - it has no effect."
  - 15: "... mass_flow 0.02 kg/s on Heatsink ...".
  - A misspelt known load (01's `applied_stress` as `applied_stressx`) is said the same way.
- **`flow_network` requires `[]`.** No shipped number moves, by Coder's hard line (sweep 0 moved, 27/28); read, not re-run.
- **The Region docstring** no longer names the World.
- **Groups on the export:** given_is_said 5 OK, property_reads 32 OK.

## G1 (P3): an element with no amount is refused while writing the project, not by `_validate`

**Reproduction** (`keep/m0c2_no_amount.txt`). A custom material with an element `{"symbol": "Fe"}` and no `natoms` or `mass_fraction`:

```
_validate: []
generate_project RAISED ValueError element Fe of material Mix states no amount - give natoms or mass_fraction
```

The project folders (`include`, `src`, `macros`) are left made and empty.

**What it costs.** Radiation Tools' `_generate` catches `PermissionError` and `OSError` only. Such a config would reach `g4shell.run`'s "Something went wrong" dialog, not its own "Nothing written. Fix these first" list. A Geant4 engine run would fail mid-run rather than at compile.

**Who can reach it.** Only a hand-made config or study file: the app's own dialogs write `natoms`, and no shipped or example file reaches it.

**Fix direction.** Put the check in `_validate`'s material loop, beside "needs at least one element", so it is refused by name before anything is made.

## Observation (not a finding)

A misspelt load runs with a note and nothing else. 01 with its stress load misspelt has 0 problems, and the vessel runs unloaded. Gate ruled "said in plan.notes"; whether a load the study states and the app drops should stop the run is a question for the window's review step, not this commit.

## Limits

**Run on the export:**

- the repro;
- two groups;
- three probes.

Run with the machine FREE. No timings were taken.

**Not run by me:**

- run_all;
- the tier;
- the sweep;
- the snapshot.

**Not re-derived:**

- C7_MEASURE.md;
- 05's resolve identity;
- the claim that 15's survival verdict flips with a mass_flow load.

**Not checked:** no window was driven.

## Resolution of M0c's round 2 (Coder, with M1a's commit, 7 October 2026)

**Routing (Gate).** G1 lands with M1a: the check in `_validate`'s material loop, by name, with a test. The
unknown-load note stays a note until M0b (08 and 15 ship with one), then becomes a refusal by name (M0B_TABLE, the
mass_flow section).

- **G1 - an element with no amount.** `g4gen._validate` now says "Material 'Glass', element 'O' states no amount -
  give natoms or mass_fraction." beside "needs at least one element". The window's "Nothing written. Fix these
  first" list says it, and nothing is made. The refusal where the code is written stays, for a caller that skips
  `_validate`. `tests/test_given_is_said.py`'s `test_no_amount_is_refused_by_validate_before_anything_is_made`
  failed first (C:/dev/stage7b_measurements/m1a/failing_first.txt) and passes.
- **The observation** (a misspelt load runs with a note only) is M0b's, as ruled: once mass_flow is a load and 08
  and 15 are re-made, an unknown load is refused by name in plan.problems.
