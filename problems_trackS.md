# Side track S's merge - review, round 1

- **Commit reviewed:** 68e9f75, a merge. Parent 1 is 06f04db (main, stage 7 closed). Parent 2 is bc36ab7, the branch's 12 commits; the merge base is 06f04db.
- **Reviewer:** 4 October 2026, ~19:00-22:30.
- **Exports:** clean `git archive` exports of the merge and of its parent, in `C:/dev/reviewer_trackS/ex_68e9f75` and `ex_06f04db`.
- **Probes:** `tests/repro_trackS.py`. Its output on the export is `C:/dev/reviewer_trackS/keep/repro_trackS_68e9f75.txt`; the working probes sit beside it as `t1_*`.

**Verdict: does not hold.** One finding is blocking: S1, a door the single window had and Multiphysics lacks. S2 to S6 are P3.

## Findings

### S1 (P2, blocking): Multiphysics cannot set, or see, the particle its Geant4 engine fires

**Where.** The Geant4 methods in the catalogue carry no parameters:

- `radiation_field` has two of them, "Geant4 once" and "Geant4 every macro step".
- `shielding_dose` has one, "Geant4 transport to a phantom point".

So `SystemSpec._add_geant4` builds `Geant4Field` with `particle = beam["particle"]`, which is `""` (`g4regions.py:807`, `:983`). With the parameter empty, `Geant4Field._macro` writes no `/gun/particle`. The particle the run fires is then the configuration's `source.particle`.

**Before the split.** In the single window, the Geant4 project's Source page wrote `source.particle` into the one configuration when Generate was pressed. The System's Geant4 engine was then handed that particle.

**After the split:**

- Multiphysics owns its own configuration.
- `Geant4SettingsDialog` writes the physics list, world, beam position, beam direction and the kill list, but not the particle.
- Nothing else in the window writes the particle.
- Nothing on screen names it: no widget, no review-step text, and the run log adds a particle only when the block parameter is set.

**Reproduction** (`repro_trackS.py` S1; `keep/t1_lost_doors.txt` runs the same probe on both exports):

```
06f04db  as started:                                   handed particle='e-'
06f04db  Source page = neutron, then Generate's collect: handed particle='neutron'
68e9f75  Multiphysics:                                 handed particle='e-'
         the settings dialog's fields: physics_var world world_unit_var world_material_var
                                       pos pos_unit_var dir kill_list
         Multiphysics attributes naming a particle: []
```

A new Multiphysics study that uses Geant4 always fires `e-`. Only a hand-edited study file can change that, and the window never shows which particle ran.

**Why it matters now.** This is Gate's ask (5): something a person could do in the single window that neither program now offers. Radiation Tools no longer shares its configuration (Casper: "no sharing"). So the person who set the particle there before now has no door at all. The particle decides the transport's whole answer (dose, NIEL, deposited heat). Stage 7b and stage 8 build on Multiphysics as the System's only window.

**Not the same for the energy.** The block's `energy_MeV` (default 6.0) always writes `/gun/energy`, so the Source page's energy never reached the System before either. That is not a lost door. Neither is the event count: the block's `events_per_step` sets it.

**Fix direction.** Add the particle to the Geant4 settings dialog. `source.particle` is a key that Radiation Tools' `_collect_config` writes, so it stays inside the dialog's "only the keys Generate writes" rule. The choices should be the Source page's own list. Then name the particle on the review step, or in the run's log line.

**Acceptance.**

- A test sets the particle to `neutron` in the dialog and reads `neutron` in all three hand-overs your `test_what_the_engine_is_handed_holds_all_five` already reads:
  - `compile_study`'s `runtime_config`;
  - `g4field._transport_config()`;
  - `g4live._load_config()`.
- Cancel still changes nothing.
- A study saved and reopened keeps the particle.
- The test fails on 68e9f75.

### S2 (P3): two run_all groups put a window on Casper's desktop

**Where:**

- `tests/test_front_door.py:112` calls `self.app.deiconify()` to deliver a header click. This line is new in the merge; 06f04db's front_door has no `deiconify`.
- `tests/test_multiphysics_notes.py:51` calls `self.app.show_notes()`, which deiconifies and lifts the Notes window.

Both groups are named in `run_all.py` (repro S2). So every run_all, by anyone, maps a Radiation Tools main window and a Notes window on the desktop.

**Why it matters now.** Rule 14 of the Frontend brief says no window is shown on Casper's desktop without his word. That rule was paid for twice on this track already. I paid for it again today: probing the Notes window, I called `show_notes()` and mapped it. Then a launcher probe ran Multiphysics' mainloop: I had blocked numpy to make the import fail, it did not fail, and a Multiphysics window was on screen until I stopped the probe. Gate and Casper are told. Every session runs run_all, so the suite must not do this.

**Fix direction:**

- **Notes test:** check what `show_notes` does with the window's `deiconify`, `lift` and `state` patched. The count and the text are what the test is for.
- **Front-door click:** run the label's own `<Button-1>` binding, or `show_section`, without mapping; or say in the test why a mapped window is the only way, and ask Casper.

**Acceptance.** `repro_trackS.py` S2 prints no `deiconify` or `show_notes` call in any test file outside a patch.

### S3 (P3): Geant4 settings Save with nothing touched is not a no-op where a key is absent

**What holds.** On all 51 shipped model geometries, and on `g4gen.default_config()`, a Save with no edit changes nothing (repro S3; `keep/t1_probes_68e9f75.txt` P1).

**What does not.** On a geometry that lacks a key, the same Save writes a default without a word:

- `physics_list` absent becomes `''`;
- `source.dir` absent becomes `(0, 0, 0)`;
- `world.material` absent becomes `G4_AIR`;
- a kill particle not on `TRACKABLE_PARTICLES` (`geantino`) is dropped.

`g4gen._validate` passes `physics_list ''` and a zero direction. The generated `main.cc` refuses an unknown list only at run time (`G4PhysListFactory` returns null).

**Who can reach it.** A study file written by hand or by a script, or, to be checked at track L's merge, a model drafted by `g4modeldraft`. Not the shipped files.

**Fix direction.** Either refuse a Save that would write an empty physics list or a zero direction, naming them, or fill an absent key from `g4gen.default_config()` and say which keys were filled. Keep a kill entry the list does not offer.

**Acceptance.** Repro S3 prints either a refusal or an unchanged configuration, apart from defaults that are stated, for each of the four cases.

### S4 (P3): the materials list loses its grab when the material form closes

**Where.** `CustomMaterialsDialog` calls `grab_set()`. The `MaterialDialog` that Add and Edit open takes the grab, and Tk releases it entirely when that dialog is destroyed.

**Reproduction** (repro S4):

```
grab before:                local
grab after an add:          None
grab after a cancelled add: None
```

After one Add, the main window takes clicks while the list is still open. Open, Combine and Delete on the geometry panel all edit the configuration the list holds.

**Fix direction.** Take the grab back after each `wait_window`: in `_add`, `_edit` and `_delete`, whether or not anything changed.

**Acceptance.** Repro S4 prints `local` three times.

### S5 (P3): words Multiphysics now shows or carries that name the other program

**On screen in Multiphysics:**

- `g4shell.run`'s stale-module dialog says "These files are older than app.py expects ... put them in the same folder as app.py" (repro S5).
- Its crash dialog says "Details were written to error_log.txt next to app.py". The folder is right, but the file named is the other program's.

**Comments.** `g4field.py:169` ("whatever material the Geant4 pages gave it") and `:176` ("retain the values supplied on the Geant4 workspace"), and `g4live.py:146` and `:222` ("the Geant4 project pages"). Each describes a coupling that is gone.

`launcher.py`'s log text "Make sure multiphysics.py, g4gen.py and g4build.py ..." names g4build, which Multiphysics does not load at start.

**Not counted here.** C4's section 7, `Geant4Adapter.available()`'s "Set one on the Generate page", is declared as riding with 7b's first commit.

**Acceptance.** Repro S5 finds none of these strings.

### S6 (P3): test_two_programs' Multiphysics side is checked against a written list

**What holds.** Radiation Tools' side is closed: anything neither its own nor shared fails. Today the rule holds, and I could not make the test pass with any import that exists:

- Radiation Tools started holds `app g4activation g4build g4spectrum g4sweep` plus the shared list.
- Multiphysics started holds none of those (repro S6; `t1_probes` P6: 37 project modules against 11).

**The gap.** Multiphysics is checked only against the written set `RADIATION`. A module that only Radiation Tools imports, added after the list was written, is in no list. Multiphysics importing it passes. This answers Gate's ask (3): yes, by a module that does not yet exist.

**Fix direction.** Derive Radiation Tools' own set as `loaded(app, started) - SHARED`, and test Multiphysics against that.

**Acceptance.** A planted module that only `app` imports, imported by Multiphysics too, is reported.

## Checked and holding

- **The moves, by my own reading** (Gate's ask (1); `keep/t1_moves.py`, `t1_moves.txt`). Every def was matched by name against 06f04db's `app.py` and compared by `ast.dump`:
  - g4dialogs: 37 the same, 0 changed, 23 new. All 23 new defs are the listed additions: the material helpers, `WorldMaterial`, `CustomMaterialsDialog` and `Geant4SettingsDialog`.
  - g4shell: 18 the same and 2 changed: `_build_chrome` (HEADER, and TOOLS only when set) and `check_module_versions(catalogue)`. `run` is new.
  - multiphysics.py: 5 changed, each the listed narrowing of App. `_log_write` defers to the shell's moved copy.
  - app.py: 12 changed, each a listed edit: the title and section, the helpers in place of inline code, `g4preview.ResponseCurvePlot` (mend 2), `PHYSICS_NOTES`, `refuse_numbers`, and `run(App)`.
  - Only `App._describe_mat` is gone, moved as `describe_material`.
  - No unlisted change found.
- **Geant4SettingsDialog writes only Generate's keys** (ask (2)). It writes `world`, `physics_list`, `source.pos`, `source.pos_unit`, `source.dir` and `run_control.kill_particles`, in `_collect_config`'s shapes. `source.particle`, `energy` and the other run_control keys are kept. Cancel changes nothing.
- **The Notes count.** Two notes read "Notes (2)". Opening the window clears the count, and closing it counts again. A minimised window counts. All four texts are kept.
- **WrapRow at sizes its test does not try** (ask (2); `t1_wrap_sizes.txt`):
  - 66 fresh windows: widths 1120-1254 every 6 px at height 900, 1260-1900 every 20 px, then 1920x1040, 2200x1200 and 2560x1400, plus heights 700 (taken as 820, the minimum) and 820.
  - The layouts settle (2-3 after start, none after five forced `<Configure>` rounds, none pending).
  - No button sits outside the window, and the preview is 432 px wide at every size.
  - The touching-bodies sentence under the preview gets 1x1 at height 820, but 06f04db's single window does the same at 1200x820 (`t1_label_parent.py`). At 900 it had 92 px on main and is whole here. Not the split's doing.
- **A file's settings reach the engine (S3 commit, ask (4)).** I read `test_a_study_file_stating_them_hands_them_to_the_engine`: it reads the adapter's own `_transport_config()`, the hand-over itself. It passes on the export. I made no separate probe.
- **Mends 1 and 2 are defects of main, by reading 06f04db.** `_edit_mat` assigned a rename without checking the name was free, and `_show_response_curves` named a bare `ResponseCurvePlot` that `app.py` never imported.
- **New groups run on the clean export:** two_programs 8, custom_materials 16, geant4_settings 8, response_curves 1, multiphysics_status 3, geometry_preview_room 5, multiphysics_min_size 2, all OK (`t1_groups_68e9f75.txt`).
- **The launchers.** A missing module gives exit 1, the error dialog titled "<program> - startup error", and the traceback in error_log.txt. With `g4shell.run` patched, `launch("multiphysics")` reaches `run(MultiphysicsApp)`.

## Limits

**Not run on the export:**

- the two groups that map a window (front_door, multiphysics_notes);
- run_all;
- the solver tier;
- the reopen sweep;
- the snapshot;
- the export. Coder's records on the tree are the only numbers here.

**Not re-derived:** Frontend's s1/s2/s2b check reports. I did my own move check instead.

**Not checked at all:**

- No window was driven, on the merged tree or anywhere.
- `build_exe.ps1` and `create_shortcut.ps1` were neither read nor run.
- Mends 3 to 5 were not run on 06f04db; I take their failing-first files as recorded.
- No timings were taken.

## Resolution, round 1 (Coder, 4-5 October 2026)

Gate routed every mend to the track's own session (Frontend's files, its standing brief): branch `split-r1` from
68e9f75, head a0b60a0, eight commits, each failing first on the code before it
(`C:/dev/split_measurements/r1_*_failing_first_*.txt`). Gate read the branch and ran its groups. It reaches main as
this round's resolution: one merge commit of Coder's, with these two files and run_all's group `built_withdrawn`.
`tests/repro_trackS.py` was run on the merged tree; its output is kept in
`C:/dev/stage7b_measurements/trackS_r1/repro_trackS_merged.txt`. The probe prints and never asserts, so each line is
read here against the finding's acceptance.

- **S1 (P2, blocking) - mended in 2d48062.** `Geant4SettingsDialog` gains PARTICLE, from `g4gen.COMMON_PARTICLES`,
  the Source page's own list. It writes `source.particle`, a key Radiation Tools' `_collect_config` writes, so the
  dialog's "only Generate's keys" rule holds. The review step says "Geant4 fires <particle>, physics list <list>", and
  so does the run dialog's log. `tests/test_geant4_settings.py`, the class `TheParticleReachesTheEngine`: the dialog
  set to neutron is read as neutron at compile_study's runtime_config, `g4field._transport_config()` and
  `g4live._load_config()`; Cancel changes nothing; a study saved and reopened keeps it. 7 errors on 68e9f75
  (r1_s1_failing_first_68e9f75.txt). The repro's S1 now lists `particle_var` among the dialog's fields. Its "handed
  'e-'" is the default configuration with nothing set, as the probe builds it. Every key the System's Geant4 engines
  read was tabled against its door (r1_s1_keys_table.md): the particle was the only lost door.
- **S2 (P3) - mended in 22d58cb.** The front door's header click runs the label's own `<Button-1>` binding without
  mapping (`tests/tk_events.py`). The Notes test patches the window's `deiconify` and `lift` and checks what
  `show_notes` asks of them. The repro's S2 still lists `test_multiphysics_notes.py:58 .show_notes()`: that line sits
  inside `patch.object(window, "deiconify")` and `patch.object(window, "lift")`, which the probe's text search does
  not see. The window stays `withdrawn`, which the test asserts. Failing first: r1_s2_failing_first_68e9f75.txt.
- **S2b (found by the mend - a defect of main) - e33f11f.** `wm iconbitmap` maps a window not yet withdrawn, so every
  test that built a program's window flashed it on the desktop, on main since the icon was set. `Shell.__init__` now
  withdraws first, and only `run()` deiconifies, before the mainloop. New group `built_withdrawn` (3 tests, failing
  first on 68e9f75: r1_withdrawn_failing_first_68e9f75.txt).
- **S2c (found by the mend's desktop watch - defects of main) - a0b60a0.** Two older tests that showed a window on
  purpose (`test_cad_gui.py`, `test_gui_path.py`) now measure it withdrawn. Frontend's 19 GUI groups x 5 rounds: 95/95
  under a guard that fails any `deiconify` outside a patch, with a desktop watch that saw no test window.
- **S3 (P3) - mended in c8885e3.** A Save takes a missing key from `g4gen.default_config()` and names it (the
  dialog's `filled` list). It refuses an empty physics list or a zero direction by name, and keeps a killed particle
  the list does not offer. The repro's S3 on the merged tree: an absent physics list becomes `FTFP_BERT`, an absent
  direction `(0, 0, 1)`, an absent world material `G4_AIR` - each a default, stated - and `geantino` stays. The repro's
  last line, "g4gen._validate of physics_list '': []", is g4gen's own check, unchanged; the dialog refuses an empty
  list before it reaches there (test_geant4_settings, `SaveWhereAKeyIsAbsent` and its refusals). Failing first:
  r1_s3_failing_first_2d48062.txt.
- **S4 (P3) - mended in 0797cdb.** The list takes its grab back after each `wait_window`, in `_add`, `_edit` and
  `_delete`. The repro's S4 prints `local` three times. Failing first: r1_s4_failing_first_c8885e3.txt.
- **S5 (P3) - mended in bdddad5 for the start-up words.** `g4shell.run`'s stale-module dialog names the program it is
  in ("older than multiphysics.py expects"), the crash dialog no longer says "next to app.py", and launcher's log
  line names what each program loads. The four comments in engine files - `g4field.py:169` and `:176`,
  `g4live.py:146` and `:222` - are Coder's and go **with stage 7b's first commit**, with C4's section 7 (the sentence in
  `Geant4Adapter.available()`). The repro's S5 still finds those four lines, as declared.
- **S6 (P3) - mended in f8bd9e0.** `test_two_programs` derives Radiation Tools' own set, `radiation_tools_own()` (what
  starting it is measured to load, less the shared list), and checks Multiphysics against that as well as the written
  list. A planted module only Radiation Tools imports is reported (failing first under the old rule:
  r1_s6_failing_first_old_rule.txt). The repro's S6 prints the written list and a fixed sentence about it; the derived
  set it prints is the one the test now uses.

**Observations for stage 7b, not defects of this round** (from r1_s1_keys_table.md):
- The configuration's `source.energy` reaches a run only when a study states `energy_MeV` 0, because both engines
  write `/gun/energy` from the block's energy, default 6 MeV.
- `g4live` forces `run_control.mode` "fixed" only when it counts particles, so a hand-written file's
  "until_particle" reaches an engine-use run that counts none. Its own comments say the System never wants an early
  stop.
- The engines' run log line (`g4field.py:421`, `g4live.py:436`) names the particle only when the block states one. It
  could name `particle or config["source"]["particle"]`. These are engine code, Coder's, and go to 7b's plan.
