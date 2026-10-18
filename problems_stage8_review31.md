# Stage 8, M0 (a model's beam that is on is refused; the baselines) - review, round 1: d447b09

- **Commits reviewed:** 96676f7..d447b09: a237812 (failing first) and d447b09 (the refusal), on Coder's READY r1 and Gate's C1 (GATE_PLAN_ANSWER_8.md).
- **Reviewer:** 17 October 2026, 20:33-21:26. 20:33-21:25: reading only, from git, while Coder held the machine (its C2(c) OpenMC re-run; I waited for its FREE line, as it asked). 21:25 on: light, in-process runs on my own exports, MACHINE FREE. **No timings are claimed.**
- **Exports:** clean `git archive` of d447b09 and a237812 in `C:/dev/reviewer_stage7b/ex_<hash>`, with junctions to `.venv-engines` and `.venv-vtk`, and a copy of `tools/solvers/calculix`.
- **Files:** this file, `repro_stage8_review31.py`, and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage8_review31.md` and `tests/repro_stage8_review31.py`.
- **Verdict:** **holds.** Three P3 observations, none blocking: AH1 and AH2 are the new refusal's words; AH3 is older than M0.

| finding | grade | in brief |
|---|---|---|
| AH1 | P3 | A study whose material is refused and whose beam is on is told the material refusal alone: `_build` returns at the material refusals, before the beam is asked. |
| AH2 | P3 | A beam written "OFF", "Off" or "none" is refused as "the model's beam is on (OFF)". Refusing it is safe; the sentence is not true. |
| AH3 | P3, older | A file whose beam is null, a string or a list raises a bare TypeError or ValueError out of `Study.spec()`. |

## What holds

- **The refusal (C1 (a)).** `g4compile._build` refuses a `SystemSpec.beam` whose mode is anything but off, by name, with the words C1 asks ("a study's source is its engine use's"). In my probe (`s8_m0_r1_probe.py` → `s8_m0_r1_probe.txt`) on 01_msr, constant, geant4, "on", True and 1 are each refused. Off, None, "", 0 and False compile ready. A beam with no mode key compiles ready, as off.
- **Reach.** No window writes a beam mode: in g4spatialpage, g4interview, multiphysics, app, g4sysui and g4dialogs, only `g4spatialpage.py:3601` reads it, to say a model carries one. So a beam that is on comes from a file or a script. The build fires only "constant" and "geant4" (`g4regions.py:1395-1399`).
- **The count.** `test_model_beam` holds the count at 86 files, 53 studies and 33 engine connection files, with every beam off. That reconciles Gate's 86 with stage 7b's 53, as C1 asked.
- **Failing first.** `test_model_beam` gives 4 OK on d447b09 and 2 F of 4 on a237812 (the parent's code), as the commit says (`s8_m0_model_beam_<hash>.txt`).

## AH1 - P3: a beam that is on is not said beside a material refused

`_build` checks the material refusals first and returns when there are any; the beam check comes after. The commit says the refusal "appends rather than returns, so the whole list of problems is still said". That holds for what comes after it, but not for the material refusals before it.

**Repro AH1:** 01_msr with a body naming a material the table lacks, and its beam constant. The plan's problems are the material refusal alone. The person mends the material and only then learns of the beam.

**What would close it:** the beam asked before the material return, or the material refusals appended instead of returned.

## AH2 - P3: "OFF" is said to be on

The check is `mode != "off"`, so "OFF", "Off" and "none" are refused as "the model's beam is on (OFF)". The build never fires them either: it fires only "constant" and "geant4". So the study is refused for a beam that would not have acted, in words that say it is on.

**Repro AH2:** for each of the three spellings, the refusal does not say "on (<mode>)". Coder's choice: read the spelling as off, or refuse it as a mode the app does not know, by name.

## AH3 - P3, older than M0: a beam of another shape is a bare error

`SystemSpec.from_dict` does `spec.beam.update(data.get("beam", {}))`:
- a beam written `null` raises TypeError ("'NoneType' object is not iterable");
- a beam written as a string or a list raises ValueError ("dictionary update sequence ...").

Both come out of `Study.spec()`, not as a refusal by name. On a237812 the same three fail (`repro31_a237812.txt`): the line is older than this range. It is the class of AB1 and AC1. M0 asks the beam a new question, so this is where a refusal by name would sit.

## Repro

`repro_stage8_review31.py`: 3 tests, all FAIL on d447b09 (7 failures across subtests, `repro31_d447b09.txt`). On the parent's code, AH1 and AH3 fail and AH2 passes, since there was no refusal to word.

## Not run

- `run_all` whole, the reopen sweep, the solver tier, the snapshot, the scenarios, and the byte-identity of exports, examples and CAD.
- The baselines (C1 (c)): I take them from Coder's line `stage8_measurements/m0/out_28f69ba/line.log` and its run_all redo. I did not re-measure them, and I did not compare its script `line_m0.sh` against Gate's `audit7b.sh`.
- Coder's failing-first file was not re-derived beyond `test_model_beam` on a237812.
