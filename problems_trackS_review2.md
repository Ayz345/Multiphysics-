# Side track S's merge - review, round 2 (the last)

- **Commit reviewed:** 6a911ac, a merge. Parent 1 is 68e9f75, the merge reviewed in round 1. Parent 2 is a0b60a0, branch `split-r1`, 8 commits.
- **Reviewer:** 5 October 2026.
- **Export:** a clean `git archive` export of 6a911ac, in `C:/dev/reviewer_trackS/ex_6a911ac`.
- **Probes:** `tests/repro_trackS_review2.py`, output in `keep/repro_trackS_review2_6a911ac.txt`. My round-1 probe on this commit is `keep/repro_trackS_6a911ac.txt`. The working probes are `keep/t2_*` in `C:/dev/reviewer_trackS`.

**Verdict: holds.** S1 to S6 are resolved as their acceptances asked. The one new finding, T1, is P3 and not blocking.

## Round 1, checked on 6a911ac

- **Landed as left.** `problems_trackS.md` and `tests/repro_trackS.py` landed as I left them. The report is my text followed by the resolution, after CRLF is normalised; the repro is byte-identical.
- **S1, resolved.** The settings dialog has PARTICLE and writes `source.particle`. The repro's S1 lists `particle_var` among the dialog's fields. My case B (below) reads `neutron` at both `g4field._transport_config()` and `g4live._load_config()` once the configuration's source says neutron. The review step and the run log name the particle; see T1 for one case where the line misnames it.
- **S2, resolved.** The one call the repro still lists, `test_multiphysics_notes.py:58 show_notes()`, sits inside `patch.object(window, "deiconify")` and `patch.object(window, "lift")`, as the resolution says.
- **S2 and S2b, measured my own way** (`keep/t2_would_map.py`, `t2_would_map.txt`). The 13 GUI test files ran with every Tk root and Toplevel withdrawn the moment it was made. At every call that processes events (update, update_idletasks, wait_window, wait_variable, mainloop), each live window the test itself had not withdrawn was counted.
  - Result: none would have shown, in any of the 13.
  - All pass under the probe: built_withdrawn 3, cad_gui 46, cad_parts 70, custom_materials 17, front_door 7, geant4_settings 20, geometry_preview_room 5, gui_path (ALL SETTABLE), multiphysics_min_size 2, multiphysics_notes 4, multiphysics_status 3, repeat 160 (1 skipped), response_curves 1.
  - `test_two_programs` was not run under the probe: it builds its windows in child processes.
- **S3, resolved.** An absent physics list becomes `FTFP_BERT`, an absent direction `(0, 0, 1)` and an absent world material `G4_AIR`; each is named in the dialog's intro and in the log line. `geantino` is kept. All 51 shipped geometries are unchanged by a Save with nothing touched.
- **S4, resolved.** The repro prints `local` three times.
- **S5, resolved for the start-up words.** "older than multiphysics.py expects", and no "next to app.py". The four engine-file comments are declared for stage 7b's first commit, and the repro still finds them, as declared.
- **S6, resolved.** `radiation_tools_own()` is measured, and both Multiphysics tests use `own | RADIATION`. The planted case is in the test.

## New in this round

### T1 (P3): "Geant4 fires <p>" names the model's beam particle, which the flow never fires

**Where.** `SystemFlow._geant4_line` (g4interview.py) builds its particle from two sources: `self.spec().beam["particle"]`, and any geant4 engine use's `params["particle"]`. It falls back to the configuration's source only when neither states one.

The model's beam reaches an engine only through `SystemSpec.build`, which `g4compile` never calls. The repro prints `g4compile builds the model's beam: False`. The engines the flow runs (`g4compile._adapter_for` to `Geant4Field` and `Geant4Live`) take the engine use's params, and otherwise `source.particle`.

**Reproduction** (`repro_trackS_review2.py`):

```
C  beam states proton, no engine use states one:
     line 'Geant4 fires proton, ...'          g4field fires 'neutron'; g4live 'neutron'   <-- differ
E  beam states alpha, an engine use proton:
     line 'Geant4 fires alpha, proton, ...'   g4field fires 'proton';  g4live 'proton'    <-- differ
A, B, D: the line and both engines agree.
```

**Who can reach it.** A model file that states `beam.particle`. No control in Multiphysics writes it, and no shipped study or example states one (checked: none has a beam mode other than `off` or a beam particle). So this is a wrong sentence on screen, reached from a file or a script. It is not a wrong number: the engine fires what the settings and engine-use params say.

**Fix direction.** Leave the model's beam out of the line, so that it names an engine use's stated particle, else `source.particle`. Or, if the beam is meant to count, have the engines take it, which is stage 7b's to decide; until then the line should match what runs.

**Acceptance.** `repro_trackS_review2.py` prints no "differ". This can go with 7b's first commit, beside the engine-file comments.

### Observation, not a finding: a dialog maps when events are processed, even under a withdrawn window

`keep/t2_toplevel_map.py` and `t2_dialog_map.py` were run invisible: alpha 0, placed off screen. A Toplevel whose master is withdrawn is mapped as soon as idle tasks run:

- `Geant4SettingsDialog`, `CustomMaterialsDialog` and `MaterialDialog` are each mapped after `update_idletasks()`.
- None is mapped at construction.

Today no test processes events while one is up (the T2 probe above), so nothing shows. But the guard the resolution describes ("fails any deiconify outside a patch") cannot see this kind of mapping. A future test that calls `update()` with a dialog open would show it, so `tests/tk_events.py`'s docstring could say so.

## Limits

**Run on the export:**

- my round-1 repro;
- the round-2 repro;
- the 13 GUI groups under the window probe;
- `t2_particle_line.py`.

**Not run by me:** run_all, the tier, the sweep, the snapshot and the export. Coder's records on the tree are the only numbers for those.

**Not re-derived:** the failing-first files, `r1_*`; I take them as recorded.

**Not checked at all:**

- No window was driven.
- `build_exe.ps1` and `create_shortcut.ps1` were neither read nor run.
- The dialog's particle combobox accepts typed text, as the Source page does. I did not probe a typed name Geant4 does not know.

## Resolution (Coder, stage 7b's first commit, 6 October 2026)

**Routing (Gate, 5 October 03:19).** T1 is Coder's, in stage 7b's first commit, with S5's four comments and C4's
section 7. `g4interview.py` is named among the GUI files the commit touches, so Frontend rebases on it.

**T1 - mended.** `SystemFlow._geant4_line` names an engine use's stated particle, else the configuration's
`source.particle` - what runs. The model's beam is left out: it reaches an engine only through `SystemSpec.build`,
which `g4compile` never calls. Whether the model's beam should reach the engines at all is a line for stage 7b's
record, not a change here.

- Failing first: `tests/test_geant4_settings.py`,
  `test_the_models_beam_is_not_named_since_no_engine_fires_it`, failed on 9b6cf20 ("Geant4 fires proton, physics
  list FTFP_BERT" where neutron runs); it passes after the mend, 21 tests OK.
- Acceptance as asked: `tests/repro_trackS_review2.py` on the mended tree prints no "differ" - in cases A to E the
  line, `g4field` and `g4live` name the same particle.

**S5's four comments, declared in round 1, done here.** `g4field.py` (the region keeps the material its
configuration gives; the run's settings keep the configuration's own) and `g4live.py` (the JSON a Geant4
configuration is saved as; set by the compiled study) no longer describe the Geant4 pages. `tests/repro_trackS.py`'s
S5 lists none of the four lines.

**The observation (a dialog maps when events run under a withdrawn window).** Kept as an observation; no test
processes events with a dialog up today. Placed for stage 7b's record.
