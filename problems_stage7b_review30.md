# Stage 7b, M3 - review, round 2 (the last): ee569dc

- **Commits reviewed:** 1ec3f3e..ee569dc: 6b7877d (failing first) and ee569dc (the code and words), on Gate's ruling 22 and its addendum. The resolution of review 29 (AG1).
- **Reviewer:** 17 October 2026, 00:01-00:07. The MACHINE line read FREE since 23:53. I held it myself from 00:01 to 00:07 (HELD/FREE lines in stage7 NOTES.txt) for the runs below, on my own export. **No timings are claimed.**
- **Export:** a clean `git archive ee569dc` in `C:/dev/reviewer_stage7b/ex_ee569dc`, with junctions to `.venv-engines` and `.venv-vtk`, and a copy of `tools/solvers/calculix`.
- **My files as left:**
  - `tests/repro_stage7b_review29.py`: byte-identical to keep's.
  - `tests/fmu/TimeStepHeater.mo`: byte-identical to keep's `m3_r1_work/omc/` copy.
  - `problems_stage7b_review29.md`: keep's bytes (line endings normalised) followed only by the Resolution.
- **Verdict:** **holds. AG1 is mended; nothing new.** No repro this round: nothing failed.

## AG1, as mended (ruling 22 (a))

**Events, whatever is declared.** `g4fmu_worker.Core` refuses every FMU with event indicators or any discrete variable; the declared `canGetAndSetFMUstate` no longer enters. The words say the block handles no events, and that declaring the FMU state does not change that.

**Time events.** A time event the initialisation's event iteration schedules (`nextEventTimeDefined`) is refused after the instance is terminated, freed and its folder removed.

**Re-measured on ee569dc:**
- **repro 29:** OK in the app's Python, through the worker (`repro29_ee569dc.txt`); it FAILED on 1ec3f3e. The flag-true trip heater is now refused by name.
- **my events probe** (`m3_r2_events_probe.txt`, under `.venv-engines`): the shipped trip heater and the flag-true copy are both refused, in the new words, naming tooHot.y and power.u. The probe stops at the refusal, as it should.
- **my own TimeStepHeater export** (`keep/m3_r1_work/omc/TimeStepHeater_me.fmu`, made at round 1, not Coder's): refused by name, "1 event indicator(s) and 0 discrete variable(s)". Coder's own export of the same model is held by test_fmu.

**The time-event branch.** No export here reaches it alone: OpenModelica makes a time relation an event indicator, as I found at round 1. test_fmu holds it with FMPy's `newDiscreteStates` answering a time event at 7 s. I read the branch: it reads the last answer of the iteration, refuses with the time said, and frees first.

**The words.** I grepped the export's .py and .md files for the old reach-limit wording ("and no FMU state", "no FMU state to set", "with events is carried"). None is left outside the review pair, which quotes it. g4fmu's docstring and g4catalog's method text now say "the block handles none, whatever the FMU declares". HANDOFF, ROADMAP, properties/README.md and both PROVENANCE.md files change by the commit's stat.

**The check's "None for t":** mended. The response table now prints 0, 100, 250, 500, 1000, 2000, 3000 and 4000 s.

## The rest, re-measured

**check_natural_loop under the seal r3** (`m3_r2_check_natural_loop.txt`): 8 of 8 ok, every number as at round 1:
- B: +6.524e-6;
- dT: -7.99e-5 K;
- balance: +6.91e-4 W;
- rollback: 1.34e-13 / 2.27e-11;
- purity: 0;
- worker = in-process: 0.0;
- ramp end: +6.524e-6;
- item 8 in its new words: the water loop "has events this importer does not handle: 41 event indicator(s) and 218 discrete variable(s)".

**test_fmu:** 17 OK in the app's Python (`m3_r2_test_fmu.txt`), against 13 at round 1.

My round-1 note on purity (asked at one point) stands as ruled by 19.

## Not run

- `run_all` whole, the reopen sweep, the solver tier with natural_loop's row, the snapshot, the scenarios and the byte-identity. I take these from Coder's line (`stage7b_measurements/m3/r1/hl`, `m3/r1/hardline_summary.txt`); not re-measured.
- Coder's failing-first file was not re-derived beyond repro 29, which failed on 1ec3f3e.
