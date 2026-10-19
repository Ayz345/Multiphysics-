# Stage 8, M2 (KRUSTY from the open papers, untuned; the builder's pieces; the example) - review, round 1: e310ceb

- **Commits reviewed:** 3c7e01a..e310ceb, M2's 40 commits, read against Gate's ruling 5 (GATE_M2_ANSWER_8.md, M2-1 to M2-16), its addendum 5a, and the rulings on S2b, S4 and S4's mend. Coder's ONE report is `m2/M2_REPORT.md`.
- **Reviewer:** 19 October 2026, 14:20-14:33. The MACHINE line read FREE since 14:20. I held it myself 14:21-14:32 (HELD lines at 14:21 and 14:29, FREE at 14:32, in stage7 NOTES.txt) for the groups, the three OpenMC checks and one KRUSTY transport, on my own export and in my own folders. **No timings are claimed.**
- **Export:** a clean `git archive e310ceb` in `C:/dev/reviewer_stage7b/ex_e310ceb`, with junctions to `.venv-engines` and `.venv-vtk`, and a copy of `tools/solvers/calculix`.
- **Files:** this file and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings this file into the tree at a FREE line, as `problems_stage8_review35.md`. There is no repro file: the one finding is a sentence.
- **Verdict:** **holds.** One P3 observation, AJ1 (words). Nothing blocking.

| finding | grade | in brief |
|---|---|---|
| AJ1 | P3 | `examples/engines/krusty/PROVENANCE.md` says the model "is within 0.002 in k of all three" measured rows at the twelve-inch mark. It drops the word Gate's S2b ruling gives the number (our model's BIAS), the cents, and that every row lies beyond the sealed 2u. |

## What I checked against the documents myself

**The papers, by line** (`stage8_measurements/papers/krusty_reactor_design.txt`):
- fuel U-7.65Mo, 32.2 kg, OD 11 cm, ID 4 cm, 25 cm (667-669, 767-772);
- density 17.34 g/cm³, "conserving mass is most important" (835, 856-857);
- B4C pucks 96 % 10B at 2.15 g/cm³ (1050-1053);
- BeO rings 14.5 cm ID (1068);
- 12 + 2 rings (1093-1095);
- the feedback split ~95/~90/~10 (1442-1446);
- MCNP's beta 0.00688 (1465-1466);
- Table II's fuel row: 1093 K, −148.1 cents, −0.1844 cents/K (1528-1531).

Each says what VALUES_READ.md and the report cite it for.

**The heat pipes' place, recomputed.** The annulus π(5.5² − 2²)·25 = 2061.670 cm³. The fuel is 32200 / 17.34 = 1856.978 cm³. That leaves 204.692 cm³ of slots, 1.02346 cm² per pipe. Solving the lens of a 0.635 cm circle with the 5.5 cm circle for that area by bisection gives a centre radius d = 5.16926 cm and a reach of 5.80426 cm: Coder's numbers to the digit.

## What I re-measured (my export; OpenMC in WSL, Ubuntu-24.04, 0.16)

**S1, reproduced independently** (`s8_m2_s1_reproduce.py` → `s8_m2_s1_reproduce.txt`). S1's own model.xml (`m2/s1run/work_h14/openmc_zw89d3sf/`), copied and never edited in place, with another seed and fewer histories (seed 4242, 50,000 × 120, 30 inactive; hdf5_krusty, as the model names it):

| | k | σ | settings |
|---|---|---|---|
| reproduced | 1.025714 | 0.000372 | seed 4242, 50,000 × 120, 30 inactive |
| S1 | 1.025669 | 0.000225 | seed 1729, 100,000 × 200, 50 inactive |

The difference is +0.10 combined σ. S1's number is not its seed's.

**The checks** (`.venv-engines`):
- `check_openmc_app_cuts`: PASS. Eight pipes cut out of the fuel, with no overlap in OpenMC's geometry_debug (3 × 1000). OpenMC's fuel cell is 1848.810 cm³ against the app's exact 1849.468 (1.11 σ). A pipe's cell is its whole tube. The negative control (the uncut annulus) is 360 σ away.
- `check_openmc_kinetics`: PASS. IFP's beta_eff for Godiva, 0.006478 ± 0.000058, is the prompt method's 0.006620 ± 0.000158 (0.84 σ).
- `check_openmc_transport`: six PASS. Since M2-5 it reads each nuclide where the xml says.

**The groups (app Python):**

| group | tests |
|---|---|
| test_cuts | 9 |
| test_engine_where | 6 |
| test_follow | 14 |
| test_krusty_example | 7 |
| test_model_beam | 8 |
| test_run_all_groups | 4 |
| test_stated_density | 4 |
| test_transport_contract (with the project on the path, as run_all runs it) | 15 |
| test_transport_helper | 6 |
| test_coupled_study | 48 |
| test_go_back | 49 |
| test_seeded_defaults | 17 |

All OK. Repro 33 and test_openmc_app were OK at review 34.

## What I read

- **`g4placement.tube_cut_volume`:** exact for vertical tubes. The cutter's lens with the target's outer circle, less that with its bore, times the shared length. It agrees with the lens I computed above.
- **`_engine_block` (M2-14d):** `where` is read by `EngineUse.regions` for every bridge; an empty `where` is refused in words; an unset one is every body, as before. `bodies_handed` keeps "what it answers for" apart from "what it is handed": every body for Geant4 and for the app-geometry OpenMC bridge, its `where` for the others.
- **`_held` (M2-14e):** a body nothing moved is handed its stated mass and density, as doubles. The comparison `volume == region.volume_m3()` is the shape less its cuts on both sides (the live copy carries `cut`).
- **S2b's sealed statement and Gate's S2b ruling:** both placements were run, and neither was chosen by its k. ROADMAP's M2 row words S2b as Gate ruled it: the biases in cents for both placements, the slope agreeing at P1, the shim pan's place open.
- **S4's pipes rule:** over its sealed threshold (−14.0 ± 4.4 cents, 3.2 σ). By Gate's S4 ruling it is a later piece, named in the carries. Not a finding.

## AJ1 - P3: the example's provenance words S2b as an agreement

`examples/engines/krusty/PROVENANCE.md:41` reads: "At the twelve-inch mark it is within 0.002 in k of all three and reproduces the measured reflector slope; on the platen it is not."

S2b's sealed statement defines agreement as |Δk| ≤ 2u, with u = √(σ² + 0.000065²) ≈ 0.00023. Gate's S2b ruling counts all six beyond 2u (7.67, 47.46, 7.74, 53.47, 6.33 and 4.21 u), and words P1's numbers as "our model's bias against the measurement ... +27.4 ± 3.6, +26.3 ± 3.4 and −21.1 ± 3.3 cents ... within 0.002 in k".

The provenance file keeps the 0.002 and drops the "bias", the cents, and the fact that each row is beyond the sealed band. Read alone, as an example's provenance is, it says the model agrees with three measurements. It also says the twelve-inch mark is where the model agrees, which is close to the choosing-by-k the statement forbids.

**What would close it:** the provenance sentence in Gate's ruled words. P1's bias in cents, beyond the sealed 2u, P2's beside it, and neither placement chosen.

## Notes, not findings (read, not measured)

- **A cutter that moves.** `_live_snapshots` gives the live copy its moved shape but keeps the `cut` computed at sync on the stated geometry, while `g4openmc_app` builds the cells from `geometry_at(t)`. A study whose cutting body moves by a motion would be handed a density for one cut and transported in another. No shipped study moves a cutter, and S4's expansions were made by its own generator under the mass rule. Named for whoever first moves a cutter, with a measurement then.
- **On my list, carried by name:** fmu's finalizer joining its own pump thread (7b); M1c's face mean on a non-uniform field; the pipes-follow rule; the generator's 17.34 print; the 'thirteen' test name; a mother and its child's touching face; CommandAdapter opaque; HEAT_INCLUDES_DOSE; `solver.update`'s shape (review 32); the shim pan's place. Also `check_openmc_depletion.py:135` (ruling 4), which M2 did not touch.

## Not run

- `run_all` whole, the reopen sweep, the solver tier (43 rows), the snapshot, the scenarios and the byte-identity. I take these from Coder's two lines (`m2/line/out_a3b5d17`, `out_a85fdfa`); not re-measured.
- S2, S2b, S3, S3b and S4's transports. Only S1 was reproduced.
- The three study routes and M2-14f's double-precision runs.
- The failing-first files were not re-derived.
- `krusty_study.json` through `run_study`.
