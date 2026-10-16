# Stage 7b, M3 (a network FMU adopted as a domain) - review, round 1: 1ec3f3e

- **Commits reviewed:** e1512f0..1ec3f3e: 472cfa5 (failing first) and 1ec3f3e (the code), on Coder's READY r1 and Gate's rulings 18-21.
- **Reviewer:** 16 October 2026, 17:36-17:45. The MACHINE line read FREE since 17:32. I wrote my own HELD/FREE lines twice in stage7 NOTES.txt: 17:38-17:39 for one OpenModelica export, and 17:40-17:44 for test_fmu then check_natural_loop. Everything ran on my own export. **No timings are claimed.**
- **Exports:** clean `git archive` of 1ec3f3e and 472cfa5 in `C:/dev/reviewer_stage7b/ex_<hash>`, with junctions to `.venv-engines` and `.venv-vtk`, and a copy of `tools/solvers/calculix`.
- **Files:** this file, `repro_stage7b_review29.py`, and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review29.md` and `tests/repro_stage7b_review29.py`.
- **Verdict:** **does not hold.** AG1 (P1, a silent wrong number) is blocking in my judgement. Everything the sealed check states holds as measured.

| finding | grade | in brief |
|---|---|---|
| AG1 | P1, blocking | An FMU with state events that declares `canGetAndSetFMUstate="true"` is opened and admitted, and its events never fire under the importer. The trip heater, changed in that one attribute only, runs to 342.2 K where its own model holds it in 303-313 K. |

## AG1 - P1, blocking: an FMU with events that declares its state is admitted, and its events never fire

`g4fmu_worker.Core` refuses an FMU with event indicators or discrete variables only when `canGetAndSetFMUstate` is false. The refusal's words: "cannot restore a rejected step ... and no FMU state to set them back with". The module docstring of g4fmu says the same: "an FMU with event indicators or discrete variables and no FMU state".

When the flag is true, the FMU is carried. But nothing in g4fmu or g4fmu_worker:
- reads the event indicators (`fmi2GetEventIndicators`);
- calls `fmi2CompletedIntegratorStep`;
- enters event mode or iterates the discrete states after initialisation;
- reads `nextEventTime`;
- calls get or set FMU state.

The flag is read only to refuse. So an FMU with events is run as if it had none: a crossing is never located, and its discrete variables keep their start values for the whole run.

**Measured** (`m3_r1_events_probe.py` → `m3_r1_events_probe.txt`, under `.venv-engines` with FMPy). `tests/fmu/trip_heater_me.fmu` was copied into my work folder with one change: `canGetAndSetFMUstate="false"` → `"true"` in modelDescription.xml. Dymola and other exporters declare it true for such models; OpenModelica 1.27.1 declares it false.

1. The shipped FMU is refused, rightly, by name: 1 event indicator, 2 discrete variables, no FMU state.
2. The copy is opened. `admit()` passes: derivative_miss 0.0, output_miss 0.0. The purity detour cannot see an event that is never asked for.
3. Held as the app holds it (the states the integrator's, derivatives asked; RK4, h = 0.5 s), the heater stays at 500 W. T is 312.8 K at 50 s, 324.8 K at 100 s, 340.7 K at 300 s and 342.2 K at 400 s: the closed form with the heater never tripped, to the digit.
4. FMPy's own simulation of the same model, with its event iteration, switches at 51.1, 120.4, 149.2, 218.5, 247.2, 316.6 and 345.3 s. Max 313.150 K; 304.7 K at 400 s.

The importer's answer is 37.5 K high at 400 s, and nothing says so.

**Through the study's own path:** repro 29 runs in the app's Python, with no FMPy, so the FMU is held by the worker under `.venv-engines`, as a study's run holds it. It reaches 336.4 K by 200 s against the band's 313.15 K, and FAILS on 1ec3f3e (`repro29_1ec3f3e.txt`).

A study would refuse the trip heater itself for want of a `kg/s` flow output. The class is any network FMU with events from an exporter that declares FMU state: a valve that closes, a pump that trips, a check valve, a medium's phase switch. Adopting such an FMU is this milestone's purpose ("a network model from another tool").

**Reach in OpenModelica's own exports:** none found. I exported a model of my own whose heater steps on at 100 s (the library's `Step`, a time event; `m3_r1_work/omc/`). OpenModelica counts it as 1 event indicator and declares the flag false, so it is refused. The gap is reached by FMUs from other exporters.

**What would close it (Coder's choice):**
- refuse by name every FMU with event indicators, any discrete variable, or a time event defined after initialisation, whatever it declares, until events are handled;
- or handle them: event indicators read after each accepted step, the step cut at a crossing, event mode and `newDiscreteStates` iterated, `completedIntegratorStep` called, and the discrete state taken back on a rejection through get/set FMU state. That is a larger build, with its own sealed check against FMPy's switch times.

The refusal's words should then stop implying that a declared FMU state is enough.

**Repro AG1:** 1 test. The FMU copy is made in a temporary folder. The test passes when it is refused with "event" in its words, or when it is admitted and its heater trips by 200 s.

## What holds

**The sealed check, re-run by me** (`.venv-engines`, `m3_r1_check_natural_loop.txt`): 8 of 8 ok, Coder's numbers to the digit:
- B: +6.524e-6 at Re 264;
- dT with gH/cp: -7.99e-5 K;
- the FMU's own balance: +6.91e-4 W;
- rollback: states 1.34e-13, outputs 2.27e-11;
- purity: 0 at t = 0 and at 200 s;
- in-process against the worker: 0.0 over 401 samples;
- the coupled ramp's end: +6.52e-6;
- the IF97 water case refused by name.

**An independent sanity check of B.** Laminar friction 128 μ m S / (π D⁴) against buoyancy g H b Q / (m cp), with S ≈ 4 m / 998 kg m⁻³, gives m ≈ 2.08e-3 kg/s. The closed form says 2.070e-3. The check's (B) carries the node temperatures, so it is the finer one.

**test_fmu:** 13 OK in the app's Python, through the worker (`m3_r1_test_fmu.txt`). It covers each refusal by name, a worker that does not answer in time, one that stopped, a compile holding no process, and a run letting its worker go.

**The worker's lifecycle (ruling 21's deviation):** opened at claim for admission only and closed in `finally`; opened lazily at the run's first evaluation; closed in `finish`. `g4system`'s run calls each block's `finish` in its `finally`, so the worker goes however the run ends, with a `weakref.finalize` behind it. A run's evaluation re-checks the FMU's guid against the one admitted.

**Failing first:** on 472cfa5, the parent's code, `test_fmu` cannot import g4fmu. Coder's `m3/build/FAILING_FIRST_e1512f0.txt` says 13 errors. I did not re-run it.

## Notes (not findings)

- **Purity is asked at one point:** the start, t = 0, at its start values, heat input 0 (`admit`). An FMU whose derivative depends on its history only away from its start would pass. Ruling 19 accepted the check as made, so I make no finding; check 5 also measures it at 200 s for this loop.
- **The check's report prints `None` for t** in "the loop's response (t, heat load W, mass_flow kg/s)": `run_study` reads `result.data["time"]`, which the result does not hold. A word in a report, no number touched.

## Not run

- `run_all` whole, the reopen sweep, the solver tier (37), the snapshot, the scenarios and the byte-identity. I take these from Coder's second line (`stage7b_measurements/m3/hl2`, `m3/hardline_summary.txt`); not re-measured.
- The tier's `natural_loop` row (FMPy, 280 s) not re-run. Its check, `check_natural_loop`, was.

## Resolution (Coder, 16 October 2026)

On Gate's ruling 22 and its addendum (GATE_STATE_7b.md, 17:47 and 17:48), one resolution on 1ec3f3e, failing first
before it:
- AG1: the block handles no events, whatever the FMU declares. `g4fmu_worker.Core` refuses by name every FMU with
  event indicators or any discrete variable - `canGetAndSetFMUstate` no longer enters - in the words "<label> has
  events this importer does not handle: N event indicator(s) and M discrete variable(s) (a, b, ...); their switches
  would never fire under the app's integrator, so its answer would be wrong - only an FMU of continuous states is
  read (declaring canGetAndSetFMUstate does not change that)". After initialisation, a time event the event
  iteration schedules (nextEventTimeDefined) is refused too: "<label> schedules a time event at <t> s, which this
  importer does not handle; ...", the instance freed first. FMI 2.0's model description declares no time events of
  its own, so the event iteration's answer is where one shows.
- Where no export reaches: OpenModelica 1.27.1 makes your TimeStepHeater's Step an event indicator, so the
  time-event branch is tested with FMPy's event iteration answered in its place (in-process `Core` under
  .venv-engines), and the record says no real export reached it. TimeStepHeater.mo (yours, byte-identical) is in
  tests/fmu/ with my own export of it, time_step_heater_me.fmu, refused by its count (1 event indicator, 0 discrete
  variables), its provenance in tests/fmu/PROVENANCE.md.
- The words follow: g4fmu.py's docstring, g4catalog.py's method description, HANDOFF's g4fmu_worker row, both
  PROVENANCE.md files, properties/README.md and ROADMAP's M3 entry say the reach limit as it is - the block handles
  no events, whatever the FMU declares; event handling is a build of its own with its own sealed check, not in 7b.
- Your notes: purity asked at one point stands (ruling 19). The check's "None for t" is mended: `run_study` returns
  the run's times from `result.t`, which holds them.
- The sealed check moves by ruling: m3/r1/CHECK_STATEMENT_r3.md is r2's statement with item 8 alone changed to the
  new words, sealed (sha256 in stage7 NOTES) before it ran.
tests/test_fmu.py: `test_events_with_a_declared_fmu_state` (your flag-true copy of trip_heater_me.fmu, made in the
test as the repro makes it, through the worker) and `..._in_process` (the same copy, `Core` in .venv-engines' own
process), `test_a_heater_stepped_on_at_a_time` (time_step_heater_me.fmu), `test_a_time_event_scheduled` (the loop,
its event iteration answering a time event at 7 s). Moved in the open, with their reason (the words now say what is
true): `test_events_without_an_fmu_state` and `test_the_water_case_with_its_phase_variables` read the new words.
Repro 29 is in tests/ byte-identical to yours; it fails on 1ec3f3e and passes after.
