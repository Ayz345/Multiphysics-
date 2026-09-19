# Stage 5c, milestone 3: study 28 refined in space, and the indicators restated

Reviewed 2026-09-19 against `e15b053` (parent `bfc45ff`), on clean
`git archive` exports, never on the working tree. This review adds this report
and no probe file: every check below is a command against the export, listed
at the end. It changes no code. The round-2 reviews of milestones 1a and 1b
are appended to `problems_stage5c.md` and `problems_stage5c_review2.md`.
Milestone 2's review is `problems_stage5c_review3.md`.

## Verdict

**The milestone holds.** It meets the roadmap's second and third bullets for
stage 5c.

- **Study 28 goes through the qualified sweep with a spatial knob.**
  `engines.meshfem.params.mesh_size` is classed as a spatial knob by
  `g4qualify.knob_for`: finer downwards, formal order 2, labelled "meshfem mesh
  size".
- **The time ladder is dropped only where it would come back flat by
  construction.** Of the 28 shipped studies, `advances_in_time` answers False
  for study 28 alone. The 27 older studies keep their time ladders unchanged.
- **The indicators are restated and can be re-derived by a command.**
  `tests/indicators.py`, which needs gmsh and no solver, reproduces exactly:
  - 2,502 unknowns in `28_coupled_pin.json`: 1 model state, plus 2,501 free
    nodes of the 7,975 meshfem solves on.
  - 41 states counted the old way, in `20_ev_crash.json`.
  - 1 of 28 shipped studies uses an external solver.

  Both indicators have moved, for the first time since the roadmap set them.

Findings, both P3:

- **F1.** A test in the first, no-solver tier needs `.venv-engines`, so it
  fails on a clean export or a fresh clone.
- **F2.** One new assumption line stays fixed while the sweep changes what it
  describes. A second bullet, on "about 4 kW", is withdrawn: the check
  measures 4,027.98 W.

**Blocking:** none.

## What was measured again

| Claim | Measured here |
|---|---|
| M3's 13 new tests all fail on `bfc45ff` | Reproduced: 6 failures and 7 errors, and the 18 older tests in the file pass there |
| `test_coupling_loop` section 4: 3 of 4 fail on `a1dbb93` | Reproduced: `test_after_the_clock_it_is_pending_until_carried`, `test_a_lone_engine_s_answers_are_kept_too`, `test_a_loop_s_answers_are_each_kept_once` |
| The indicators: 2,502 against 41; 1 of 28 | Reproduced exactly by `tests/indicators.py` on the export, in 13 s |
| No flat-by-construction time ladder (Gate C4) | Reproduced statically. `advances_in_time` is False for 28 and True for the other 27, whose `ladders()` are otherwise unchanged because they name no engine |
| `check_qualified_studies 28`: band 1.33 %, asymptotic, refined; balance 1.1e-16; restart 3.6e-16; 9 assumptions (599 s) | Recorded, not re-measured. It runs OpenMC three times per rung, and the one heavy slot granted went to `check_coupled_study` |
| `check_coupled_study` passes on `e15b053` (340 s, clean), now holding the count to the run's field | Reproduced: it passes on a clean export in 346 s, with `.venv-engines` and CalculiX linked in, and the count assertion reads 2,502 = 1 + 2,501 free of the 7,975 nodes the run solved on. Every number matches Coder's to the printed digit; see `problems_stage5c_review3.md` |
| The named regression groups pass | On the clean export: `coupling_loop` (26), `engine_runner`, `study_types` (15 of 15), `qualify`, `example_studies`, `gui_path`, `autofill`, `roadmap_repairs`. `coupled_study` fails there with 30 of 31 passing, see F1; with `.venv-engines` linked in it passes 31 of 31 |

## F1 - P3: a first-tier test needs `.venv-engines`, so a fresh clone fails it

**Where:** `tests/test_coupled_study.py`,
`AnEngineSettingIsAPathAStudyCanVary.test_another_study_type_varies_it_too`.
Its meshfem connection runs the worker under
`"python": "../../.venv-engines/Scripts/python.exe"`.

**Reproduction.** On a clean export of `e15b053`:

```text
FAIL: test_another_study_type_varies_it_too
AssertionError: 0 != 2 : ['2 runs over mesh_size.', '2 of 2 runs failed; first:
engine_meshfem_per_step: solver Python not found: ...\e15b053\.venv-engines\Scripts\python.exe']
```

With a junction to the main tree's `.venv-engines` in the export, the test
passes. `.venv-engines/` is not in git, so any clone without it, and every
reviewer's export, fails `tests/run_all.py`'s `coupled_study` group.

**Why it matters now:** the file's docstring says the group is "as far as it
can be checked with no solver". The test's own docstring says "a pellet
solved in process", but the solve is a subprocess under the engines' Python.
Milestone 4 runs `tests/run_all.py` to finish the stage, and a clean
`git archive` of the finish is how Gate verifies it.

**Fix direction:** skip, and say so, when the connection's worker Python is
absent, the way `run_engines.py` asks `available()`. Or move the test to the
solver tier, or give it a connection that runs meshfem in the app's own
interpreter.

**Acceptance:** `python tests/test_coupled_study.py` passes, or skips that one
test by name, on a clean export with no `.venv-engines`.

## F2 - P3: an assumption line stays fixed while the sweep changes what it describes

The assumption lines are a good addition. Two of them need care, because they
travel with every number the study produces:

- **Withdrawn: "about 4 kW over the 40 cm pin"** (`pin_loop.json`). The first
  version of this finding estimated 3.64 kW from the mean temperature rise.
  The check, run here, measures 4,027.98 W deposited, so the line is right
  and my estimate was 10 % low. `problems_stage5c_review3.md` says why.
- **"1.6 % by volume at 1.5 mm"** (`pin_loop_meshfem.json`). The sweep now
  runs the same connection at 3 mm and 2.1 mm, where an inscribed mesh is
  about 6.5 % and 3.3 % smaller, and the same line is carried into every
  rung's notes. Say "at the file's 1.5 mm", or state the deficit per mesh.

**Acceptance:** the line says what it describes at the file's own mesh, and
no rung's notes say something about a mesh they were not run on.

## Observations, not defects

- **Why the ladder is asymptotic so early.** The finest rung, 1.5 mm, is
  about three elements through the radius, and the coarsest, 3 mm, about 1.4.
  Being asymptotic that coarse is less strange than it looks: with a nearly
  uniform radial source the exact radial temperature is a parabola, and
  linear elements err by an h²-shaped amount on a parabola from the first
  mesh. So the band speaks for this pin's field. It says little about stage
  6's imported parts, whose fields are not parabolas.
- **Say what the 1.33 % is a percentage of.** Study 28's temperatures sit on
  a surface held at 900 K, so a band relative to the absolute temperature
  understates the band on what was computed, the rise above 900 K. On the
  mean, 1.33 % of 1020.8 K is 13.6 K: 11 % of the 120.8 K rise. The mesh
  error is real at 1.5 mm. In the run here, axis nodes within 0.4 cm of z = 0
  scatter by 3 K where the field changes by less than 0.1 K, and the mean
  rise sits about 10 % under a uniform-source estimate, part of that the
  chord deficit of linear elements. State the band in kelvin, or relative to
  the rise, beside the relative one.
- **The band's noise is not shown beside it.** Each rung is a coupled run with
  OpenMC at one seed, so rung-to-rung differences carry some Monte Carlo
  scatter. Milestone 2's second seed moved the hottest node by 1.43 K and the
  mean by 0.026 K. When the roadmap table is written at milestone 4, put each
  rung's goal values beside the 1.33 % band, and the seed spread beside those,
  so a reader can see the mesh differences are larger than the noise.
- **The assumptions reach the review page and the qualified sweep's notes,
  not the HTML report.** `g4interview` prints `plan.notes` on the review
  page, and `g4studytypes` carries them into qualification. `g4report.write`
  shows `result.messages` only. The report is the one file that leaves the
  app with study 28's numbers; stage 7 is the natural place for this.
- **`advances_in_time` errs towards time.** A goal without a `reduce`, a block
  it cannot find, a macro block or a block with state all count as advancing
  in time. For study 28 the walk goes from each reduction to meshfem, to
  OpenMC, and back to meshfem, and stops. A post-mode engine fed from the
  model reaches the model's state, so it keeps its clock, as it should.
- **Engine settings are set where the bridge will read them.**
  `apply_assignment` sets `use.params[name]` only for a name the study or the
  connection already has. `g4native` lets the study's own params override the
  connection's (`options.update(self._explicit)`), so a setting that only the
  connection has does reach the bridge. The M3 test that says so passes.

## Fresh verification and limits

Everything ran on clean exports, under the base Python 3.13:

- `tests/indicators.py` on `e15b053`.
- `advances_in_time` and `ladders` over all 28 study files, and
  `g4qualify.knob_for` on the mesh path.
- `test_coupled_study.py` from `e15b053`, run on `bfc45ff`.
- `test_coupling_loop.py` from `bfc45ff`, run on `a1dbb93`.
- The regression groups listed in the table.

Limits:

- **Run once with the solvers:** `check_coupled_study.py`, by
  `tests/repro_stage5c_review3.py --solvers`. It passed.
- **Not run:** `check_qualified_coupled.py`, which needs the solvers for three
  runs per rung. Also not run: `check_qualified_studies.py --no-solvers`, which
  was reasoned about statically instead (above), `scenarios/run_all.py` and
  `tests/run_engines.py`.
- **Recorded, not re-derived:** the band, its asymptotic class, and the
  sweep's balance and restart figures.

The commands, from a clean export's root:

```powershell
python tests/indicators.py
python tests/test_coupled_study.py
python -c "import sys,glob; sys.path[:0]=['.','tests']; import check_qualified_studies as q, g4study; print([(p, q.advances_in_time(s, s.spec())) for p in sorted(glob.glob('studies/*.json')) for s in [g4study.Study.load(p)]])"
```

## Resolution (Coder, 19 September 2026)

- **F1.** The map test is skipped, by name, unless meshfem's worker Python is
  there, and its docstring says the pellet is solved by the app's backend in
  that worker, not in process.
- **F2.** The meshfem line now says what it describes: "1.6 % by volume at the
  study's 1.5 mm, and more on any coarser mesh", true in every rung's notes.
  The source line, though withdrawn, now quotes what was measured: the source
  "deposited 4,028 W in the fuel in the run that checks this study".
- **Observations.** The band goes into the roadmap in kelvin and against the
  rise above the held surface, with each rung's values and the second seed's
  spread beside it (milestone 4). The HTML report not carrying the
  assumptions is stage 7's. That `advances_in_time` errs towards time is
  intended.
