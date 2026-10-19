# Stage 8, M0 - review, round 2 (the last): 03d5da4

- **Commits reviewed:** 2bc1df3..03d5da4: cb05a00 (failing first) and 03d5da4 (the mends), the resolution of review 31 (AH1-AH3), riding in M1's range by Gate's ruling 4.
- **Reviewer:** 18 October 2026, 05:09-05:11. The MACHINE line read FREE since 05:00. Light, in-process runs on my own export (`C:/dev/reviewer_stage7b/ex_03d5da4`, with the junctions and the calculix copy). **No timings are claimed.**
- **My files as left:** `problems_stage8_review31.md` and `tests/repro_stage8_review31.py` are byte-identical to keep's.
- **Verdict:** **holds. AH1-AH3 are mended; nothing new.** No repro this round.

## As mended, re-measured (`s8_m0r2_probe.txt`: my round-1 probe on 03d5da4)

- **AH1.** `_build` appends the material refusals, asks the beam, and only then returns. A study with a material refused and its beam constant now says both (2 problems).
- **AH2.** Only "constant" and "geant4", the two the build fires, are "the model's beam is on (<mode>)". "OFF", "Off", "on", "none", True and 1 are each refused as "the model's beam mode is '<mode>', which is none of the app's (off, constant or geant4) ...". 0, False, None and "" compile ready, as before.
- **AH3.** A beam written null, as a string or as a list is a SystemError by name out of `Study.spec()` ("the model's beam is null, not its settings: write it as an object ..."). A beam with no mode key compiles ready, as off.

**Repros and groups:** repro 31 gives 3 OK (it FAILED on d447b09). `test_model_beam` gives 8 OK.

## Named, not mended (Gate's word, 05:06)

`spec.solver.update(data.get("solver", {}))`, the line after AH3's in `SystemSpec.from_dict`, has AH3's flaw for the solver's settings. It is carried on my list and HANDOFF's gaps, beside ruling 4's `check_openmc_depletion.py:135`.

## Not run

M1's whole line covers these two commits (`stage8_measurements/m1/line/out_1197f62/line.log`), and repro 31 is among its probes. I re-ran neither the line nor `run_all`.
