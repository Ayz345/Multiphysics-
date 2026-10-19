# Stage 8, M1 - review, round 2 (the last): 30add0c / 3c7e01a (on main e310ceb)

- **Commits reviewed:** 03d5da4..3c7e01a: 30add0c (failing first, with review 33's pair) and 3c7e01a (`g4openmc_app.build_model`), M2-0 of Gate's ruling 5a. They ride M2's chain and lines. Main is e310ceb.
- **Reviewer:** 19 October 2026, 14:18-14:20. The MACHINE line read FREE since 13:59. I held it myself 14:18-14:20 (HELD/FREE in stage7 NOTES.txt) for the runs below, on my own export (`C:/dev/reviewer_stage7b/ex_e310ceb`, with the junctions and the calculix copy). **No timings are claimed.**
- **My files as left:** `problems_stage8_review33.md` and `tests/repro_stage8_review33.py` are byte-identical to keep's.
- **Verdict:** **holds. AI1 and AI2 are mended; nothing new.** One note, not a finding. No repro this round.

## As mended

**AI1** (ruling 5a (a)). A body's cell is cut by every body below it (`_below`: every body whose chain of mothers passes through it), and the void is cut by every body.

**AI2** (ruling 5a (b)). `within` holds a child inside its mother's outer surface:
- exact for each pair of box, tube and sphere (for a tube in a sphere, the end rim's far point);
- a child that leaves it is refused by name, naming both bodies.

**Re-measured on e310ceb:**
- repro 33: 2 OK, through WSL (`repro33_e310ceb.txt`); it FAILED on 03d5da4.
- `test_openmc_app`: 48 OK (`s8_m1r2_test_openmc_app.txt`).
- `check_openmc_app_bores` (sealed `M1_R33_STATEMENT_r2.md`; `s8_m1r2_check_bores.txt`): PASS.
  - OpenMC's own geometry_debug reports no overlap in 3 × 1000 histories on three built models: a rod in a tube's bore, a ball in a hollow sphere, and a rod in the bore of a tube inside a box.
  - The nested rod's k is 0.92027, the unnested rod's 0.92027 (0.00 σ, each σ 0.00161 under its bound 0.002).

**The negative control** (ruling 5a (d)) is judged in Coder's failing-first record (`m1/r33/FAILING_FIRST_1197f62.txt`). On the parent's builder all three models stop on "Overlapping cells detected", and the rod gives 0.90094 ± 0.00147 against 0.92027 ± 0.00161: more than 3 σ apart, as I measured at round 1.

## Note, not a finding: the builder accepts what the compile refuses

`within` checks the mother's OUTER surface only. A rod wider than its mother's bore, crossing the bore wall (r 1.5 cm in a bore of 1.0 cm), passes the builder. OpenMC's Fuel cell is then the annulus less the rod (1429.42 cm³), while the stated annulus is 1507.96 cm³ (`s8_m1r2_bore_wall_probe.txt`).

The compile's cut refuses this case by name ("Rod inside Fuel: it crosses its mother's boundary"), so no study reaches the builder with it. I note it for a builder used outside a study's compile. It is not a finding.

## Not run

M2's two lines cover these commits (`stage8_measurements/m2/line/out_a3b5d17`, `out_a85fdfa`: probes 27, repro_stage8_review33 exit 0, the tier row openmc_app_bores PASS). I re-ran neither line.
