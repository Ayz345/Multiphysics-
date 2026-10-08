# Stage 7b, piece 2's merge (8b77b32) - review, round 1

- **Commit reviewed:** 8b77b32, a merge: parent 1 fc5dac8 (main after M0c's review), parent 2 dda0228 (Frontend's `piece2-m2`, 11 commits).
- **Reviewer:** 7 October 2026, from 11:45.
- **Export:** a clean `git archive` export, in `C:/dev/reviewer_stage7b/ex_8b77b32`.
- **Read:** Coder's `p2merge/ready_r1.txt`; Gate's C1-C17 (`GATE_PLAN_ANSWER_PIECE2.md`); `MERGE_REPORT.md`; the whole diff against fc5dac8 in main's own files (`g4interview.py`, `multiphysics.py`, `HANDOFF.md`, `tests/run_all.py`, `tests/test_placement.py`, `tests/tk_events.py`, and the changed `test_geometry_preview_room` and `test_repeat`); `BodyPanel` in `g4spatialpage.py` whole; `LayersDialog`'s save; the outside row's functions.
- **Probes:** `tests/repro_stage7b_review8.py` (new). Output and probe scripts are in `C:/dev/reviewer_stage7b/keep/p2m_*`.

**Verdict: does not hold.** H1 is P2 and blocking: the panel writes a value typed for one body into another body, silently. H2 is P2; its mend is the backend's, not the window's. H3 and H4 are P3.

## H1 (P2, blocking): a value typed for one body is written into the next body selected

**What happens.** A field in the body panel applies 600 ms after typing stops (`BodyPanel._soon`, `g4spatialpage.py:418`). That waiting commit is a closure over the field's variable. It calls `commit(key, var.get())`, and `commit` acts on whatever body is selected **when it fires** (`_target()` reads `self.current`).

Two places lose track of the waiting commit:
- `show()` throws the queue away (`self._pending = {}`, line 378) without `after_cancel`;
- `commit()` pops its key (line 1111) without cancelling it.

So a person who types into a field and clicks another body's row within 600 ms gets the typed value written into the second body.

**Reproduction** (`keep/p2m_probe_8b77b32.txt`; the repro's `test_h1`). Study 02, Armour selected, a value typed, Heatsink's row selected at once, then 0.9 s of events:

| typed for Armour | with no focus-out (only the queued commit) | with focus-out first (as a click on the row does) |
|---|---|---|
| Centre x `7` | Heatsink moved to x = 7; Armour unchanged | both moved to x = 7 |
| Length x `20` | Heatsink's `half_x` 10; Armour unchanged | both `half_x` 10 |
| Temperature `612` | Heatsink at 612 K; Armour unchanged | both at 612 K |

Nothing is said. The second body's panel just shows the new value as if it had always been there. It is one Undo step, but nobody knows to take it.

Any field common to both bodies carries over: the name, the centre, the temperature, and every size the two shapes share. A name collision is refused ("is taken"), and only once the first rename has applied.

**Coder's observation is the same cause.** The Tcl lines on stderr (`invalid command name "...commit_outside"`, 78 lines in `outside`; the progress bar's once in `body_panel`) are queued commits firing after the panel or root that queued them is gone. They are not harmless test noise: in a live window the queued commit fires on whatever is current.

**Fix direction.**
- `show()` and `commit()` cancel what they drop, and so does `destroy()`.
- Better still, the queued commit names the body it was typed for and does nothing if that body is no longer the panel's.
- A test like `test_h1`, failing first, and the Tcl lines gone from the three groups' stderr.

## H2 (P2): a stated property no material can have is taken, planned ready, and runs to a meaningless number

**What happens.** The panel's new State row (`state_property`, line 686) checks only that the text is a finite number. It hands the value to `Mixture.state` (M0c's), which takes any float.

**Reproduction** (`keep/p2m_probe_8b77b32.txt`, case D; `keep/p2m_stated_run_8b77b32.txt`; the repro's `test_h2`):
- On Armour in 02, the panel shows a stated conductivity of -5 as `-5 W/m/K YOURS`, and 0 as `0 W/m/K YOURS`. Displacement energy -5 eV and expansion -5 1/K are taken the same way. Nothing is said.
- With either value, `plan.ready()` is True with 0 problems.
- Run, 02 takes 310-324 s instead of 4 s (53,252 steps, 49,346 rejected) and ends with **Armour at 1.02e9 K**. There is no invalid signal, no stiff warning, and no message. With nothing stated, Armour ends at 950 K.

**Whose it is.** The door is new with this merge: before it, `Mixture.state` was reachable only from a script or a hand-made file. The missing check is the backend's. By Gate's C9 and C14 the refusal belongs in the backend and the window shows it. A check made only in the panel would leave a script free to run on a conductivity of 0.

It is also a miss of mine in M0c's review: I probed `state`'s round trip, not its range.

**Fix direction (routed by Gate).**
- Each property in `g4props` states its range: above 0 for conductivity, specific heat, the moduli, the displacement energy and the strengths; Poisson's ratio between -1 and 0.5; expansion of either sign, since negative expansion is real.
- `Mixture.state`, or `_validate` / compile, refuses a value outside it by name.
- The panel says the backend's words in its `state` message.

## H3 (P3): one Undo after Delete undoes two things

`_delete_volume` (unchanged by piece 2) pushes no Undo step, and neither do `_import_mesh`, `_import_part` or `_combine`. Piece 2's Undo restores the whole configuration as it was before the last *panel* edit.

So: edit Armour's temperature to 444, delete Breeder, Undo. Breeder comes back, and Armour's 444 is silently lost (repro `test_h3`; case C in the probe output).

Gate's C5 asks that "one step back from each kind of edit gives back the same bytes". Each of these adders and removers should either be a step of its own (as `_add_body` and `_add_layered` already are) or empty the Undo stack.

## H4 (P3, records): a fresh start's Target is now filled, and HANDOFF does not say so

`multiphysics.py:82-89` fills the fresh start's Target with the library's light water through `picked_mixture`. On fc5dac8 the Target had no mixture: it was G4_WATER for Geant4, an empty body for the system model. A run from a fresh start now has matter in the Target and runs on measured water.

This was routed by Gate on 6 October and is tested (`test_body_panel`, line 594). But the merge's HANDOFF paragraph, which lists what piece 2 does and does not do, does not name it. One sentence there.

## Held

- **Main's own files.** `g4interview` gains only the empty-body line (C6) in the review step and the run dialog's `said`. My probe: '' on a fresh start; on 02 with an added box, "Empty: Body 1 ... Geant4 transports through Body 1 as vacuum." `multiphysics.py` gains only H4's lines. `run_all.py` gains exactly the three groups. `tk_events.py` is a docstring only.
- **`test_placement.py`.** It loses the six named exceptions (five adders and `_edit_shape`); `_delete_volume` stays named, as HANDOFF says. The contract test passes on the export (below), so the five adders go through `add_described` and the panel's edits through `replace_described`.
- **The changed tests say old -> new in the open.** `test_geometry_preview_room` drops from 16 controls to 10 outside the panel and adds a scroll test of the panel; `test_repeat` changes Edit shape's dialog to the panel's `_target`.
- **Undo does not reach across an open.** Opening a study rebuilds the panel with an empty stack (case B), so an Undo after Open cannot bring back another study's model. Note: the stack also goes whenever the geometry step is re-rendered.
- **Ideal-gas range (Gate's P2).** It is a second virial coefficient by Pitzer with Abbott's B0/B1, 1% of ideal. It warns for CO2 near its critical point and for air near 80 K by its formula. Read, not driven.
- **No window.** Both probe runs and the group run were under `run_gui_guarded.py`; 0 windows of the tests became visible.

## Groups on the export (`keep/p2m_groups_8b77b32.txt`)

Twelve groups at once, one round, each under `guard_wrap`, with the desktop watched every 10 ms. **All twelve exit 0**:
- the three new groups: `body_panel`, `substance_editor`, `outside`;
- the three touched: `placement`, `repeat`, `geometry_preview_room`;
- Radiation Tools' and the window's own (C13): `front_door`, `two_programs`, `custom_materials`, `geant4_settings`, `built_withdrawn`, `multiphysics_min_size`.

0 windows of the tests became visible.

The repro, under the same watch (`keep/p2m_repro_guard.txt`), fails 6 times on 8b77b32, as written:
- H1 three times (`pos_x`, `half_x`, `temperature`);
- H2 twice (0 and -5);
- H3 once.

## Limits

**Run on the export:**
- two probe runs (`p2m_probe.py`);
- 02 three times, headless (`p2m_stated_run.py`), about 11 minutes in all;
- the groups above, once;
- the repro, under the watch.

Run with the machine FREE (NOTES 11:38). No timings beyond H2's wall times, which were taken beside nothing heavy.

**Not run by me:**
- the whole `run_all`, the sweep, the 28-study snapshot, the scenarios and the solver tier (Coder's hard line; read, not repeated);
- Frontend's 22 groups by 5 rounds;
- C1's 51-file byte identity, which I read in `test_body_panel` and did not re-derive;
- the substance editor and the layers dialog, which I read but did not drive;
- C11 (what `g4modeldraft` makes, shown in the panel).

## Resolution of the merge's round 1 (one commit: Frontend's mend merged, Coder's H2 and H4; 7 October 2026)

**Routing (Gate).** H1 and H3 are the window's (Frontend, branch `piece2-r1`, c9ea35c from 8b77b32, merged here with
`--no-ff`). H2's refusal is the backend's (Coder), and its window part is Frontend's. H4 is a records line (Coder).
M1a (e8f206d) went first, on its own line. Report: C:/dev/split_measurements/piece2/R1_REPORT.md.

- **H1 (P2) - a value typed for one body stays with it.** Each field's commit belongs to the body it was built for.
  A value still waiting when another body is shown is applied to the body it was typed for, never to the next.
  Every drop of the queue cancels Tk's job (show, commit, commit_outside, commit_world, undo, destroy), and Undo
  takes a waiting value back. The Tcl "invalid command name" lines are gone: 0 in body_panel, outside and
  substance_editor (78 in outside before). Coder's observation was this cause.
- **H3 (P3) - every change outside the panel is an Undo step of its own.** Delete, Import CAD, Import part and
  Combine each push one (`SpatialWorkspace._undo_step`).
- **H2 (P2) - a value no material has is refused by the backend, by name.** Each property in `g4props` states
  its range (`RANGES`):
  - above 0 for conductivity, specific heat, melting point, Young's modulus, yield strength, resistivity,
    viscosity and displacement energy;
  - Poisson's ratio between -1 and 0.5;
  - emissivity between 0 and 1;
  - expansion any finite value, of either sign.

  It was measured first: every value the library, a recipe and the 51 shipped files hold is inside
  (C:/dev/stage7b_measurements/h2/measure_ranges.out), so no shipped file changes. `g4props.range_refusal` gives
  the window's sentence, "conductivity -5 W/m/K is outside what any material has: above 0".
  - `Mixture.state` raises `PropertyError` with it, and the State row shows it (Frontend's part).
  - A file that states such a value still opens: `Mixture.from_dict` keeps it as written.
  - The compile then refuses it by name, as NeedsInput in plan.problems, body by body
    (`g4study.properties_out_of_range`, asked at `_model_step`). It does the same for a mixture's own
    conductivity or specific heat.
  - A value a method states is refused in `Domain.check_reads` ("thermal_stress.gradient_1d in Tank:
    youngs_modulus -2e+11 Pa is outside ...").

  `tests/test_property_reads.py`, `AValueNoMaterialHasIsRefused`: 8 tests, 7 failing first
  (C:/dev/stage7b_measurements/p2r1/h2_failing_first.txt).
- **H4 (P3) - records.** HANDOFF's piece 2 paragraph now says it: a fresh start's Target is filled with the
  library's light water through `picked_mixture`, where before it was an empty body for the system model and
  G4_WATER for Geant4, so a run from a fresh start now runs on measured water. g4props's row names the ranges.

Your repro on the merged tree: 3 of 3 pass (test_h1, test_h2, test_h3; C:/dev/stage7b_measurements/p2r1/
repro_review8.txt). Under the window guard with body_panel, outside and substance_editor: NO WINDOW MAPPED
(p2r1/guarded_once.txt). Your files land in this commit as you wrote them, with this section appended.
