# Review of stage 6b, milestone 2 (one geometry, two descriptions), round 1 of 2

Reviewer, 22 September 2026. Commit reviewed: `a9447d7` (parent `2149458`).
Checked against what the milestone claims: Gate's answer to its design note
(A1-A4, B1-B4, `C:\dev\stage6b_measurements\GATE_M2_ANSWER.md`), G2 and G3 of
Gate's answer to the stage's plan, and the milestone-2 paragraph in ROADMAP.

Where things ran:
- **Clean exports in my scratch folder, base Python, no `.venv-engines`:** the
  probes that need no solver, and the study snapshot of the 27 studies that
  run without engines, on `a9447d7` and `2149458`.
- **My own exports outside the repo,** `C:\dev\reviewer_stage6b\ex_a9447d7`
  and `...\ex_2149458`, each with a junction to the tree's `.venv-engines` and
  a copy of the tree's git-ignored `tools/solvers/calculix/` and Geant4 build
  folder (neither is in a `git archive`; without them the CalculiX checks
  skip). There: **the solver tier** (`tests/run_engines.py`), study 28 on both
  commits, and the probes that need a solver or WSL's OpenMC. This is the
  solver-tier re-measurement Gate asked of me. Every number below called
  *measured* is from these runs; the rest is called *recorded*. Coder kept
  heavy runs off the machine while mine ran.
- Nothing ran in the tree.

The probes are `tests/repro_stage6b_review5.py` (W1-W5). They print and never
assert. W3 needs the solvers; W5 needs WSL's OpenMC and the solver tier's
`check_two_descriptions` to have run in the same tree.

**Verdict: does not hold yet** - one blocking finding, X1, which is Gate's A3
done in one of the two places a goal is read. Everything else the milestone
claims holds, and the solver tier holds, measured. Two P3s beside it.

| | P | Blocking | One line |
|---|---|---|---|
| X1 | P2 | yes | the app's results page reads a goal, and tints a body, by its own copy of `series_for` (`g4interview._series_for`), which this milestone left undelimited: the page and the study types now pick different signals in 15 of 12,635 (quantity, body) pairs over the shipped runs, and tinting 01_msr by `n` colours Rod by its position and Vessel by its creep life fraction (07: `a` by `moles.Zirconia`) |
| X2 | P3 | no | a meshing engine asked only after the clock pads its `mesh_deficit` with NaN until its mesh exists: the compile accepts a goal on it that then reads "not recorded" while the last sample holds the number, and the study snapshot names the NaN (Coder's pointer 2; no shipped file does it) |
| X3 | P3 | no | "study 28's k digit for digit" says more than can be measured: the checks print k to five decimals; at full precision it moves 2.5e-14 between the two commits and 1.9e-14 between runs of one commit's byte-identical input. What shows the volume step cannot move k is the route (W5), and the records should say that |

---

## X1 - the page reads goals by a second matcher, not delimited (P2)

**Where.** `g4interview._series_for` (`g4interview.py:3632`): the results
page's goal lines (`g4interview.py:3605`), the series it pre-selects for the
goals (1780), and the field tint (1853). Its last loop is still
`name.endswith(f"{quantity}@{region}")`. Gate's A3 asked that the match be
delimited ("fix in series_for if they do"); this milestone did it in
`g4studytypes.series_for` only, and the stage 7 hand-over names that one
alone. The page's docstring is the study types' word for word: they are one
rule written twice.

**Reproduction.**
- W1, every catalogue quantity on every body of the 27 studies that run
  without engines (12,635 pairs), on `a9447d7`: this milestone moved the
  study types' pick in 12; the page and the study types now pick differently
  in 15. In 14 the study types find nothing and the page answers with a
  longer quantity's signal - `activity@Core` with `model.reactivity@Core`,
  `density@Anode` with `model.current_density@Anode`, `dose@Waste` with
  `model.ambient_dose@Waste`, `velocity@Cell1-6` with
  `model.conduction_velocity@...`. The fifteenth is `neutron_power@Core`,
  where the two read signals holding the same number (the page's
  `_STATE_NAMES` lacks the study types' `neutron_power: n`).
- W4, the field tint as the page offers it (`_tintable`: the quantities
  `_quantity_of` reads out of the recorded names), 01 and 07 run as shipped:

```
01_msr: tint by 'n': Rod is coloured by 'model.position@Rod' (final 20.0); the study types read None
        tint by 'n': Vessel is coloured by 'model.creep_life_fraction@Vessel' (final 1.22e-05)
07_solid_state: tint by 'a': Anode is coloured by 'model.moles.Zirconia@Anode' (final 0.0)
                tint by 'a': Cathode is coloured by 'model.moles.Zirconia@Cathode' (final 0.0)
```

  On `2149458` the page misfires the same way and the study types with it -
  W4 there finds the two agreeing. The misfire is older than this milestone;
  what this milestone made is the disagreement.
- The files' own goals (105 goal bodies over the 27 runs): the page and the
  study types agree but for `neutron_power@Core`, the same number. A compiled
  goal has its own signal (`_check_goals_are_written`), so a goal line reads
  wrong only where the exact name comes after a longer one in the record; I
  found none in the corpus.

**Why now.** A3 is this milestone's claim, and it holds in one of the two
places a goal is read. `mesh_deficit` is published so that a goal can name
it, and a person reads that goal on the page. Stage 7 turns this lookup into
a keyed one, and should start from one matcher, not two. And the page shows
a wrong number today, silently, on two shipped studies: a state name offered
as a quantity to tint by (`n`, `a`) colours other bodies by other
quantities.

**Fix direction.** The page calls `g4studytypes.series_for` - one rule, one
place. With it, `_quantity_of` does not offer a state name as a quantity to
tint by, or maps it as the study types' short names do (`n` is
`neutron_power`).

**Acceptance.** W1 prints no pair where the page and the study types differ;
W4 prints no body coloured by another quantity's signal; a test that the page
reads the same signal as the study types for `x.some_mesh_deficit@Fuel` and
for a tint quantity whose name ends another's.

## X2 - a meshing engine asked after the clock pads its deficit with NaN (P3)

**Where.** `EngineBlock.recorded_names` names `<block>.mesh_deficit@<body>`
for every body a meshing engine has, before the run; `System._record` marks
it pending until the mesh exists, and `Result.record` writes NaN there.

**Reproduction.** W3: wall_study with its goals replaced by one on
`mesh_deficit@Lower`, the meshing engine's usage set three ways:

```
per_step:   2 samples, 0 not a number; goal_value 0.0
precompute: 2 samples, 0 not a number; goal_value 0.0
post:       2 samples, 1 not a number (first nan, last 0.0); invalid_signals does not name it;
            study_snapshot.nonfinite names mesh_deficit@Lower and @Upper, 1 of 2 each;
            g4studytypes.goal_value: None (final and max), where result.final is 0.0
```

So the compile accepts a goal that the study types then report as not
recorded, and the snapshot - rightly, by Gate's condition - names a NaN in a
study that has nothing wrong with it. The same would hold for `on_trigger`
(read, not run). No shipped file has a meshing engine asked after the clock;
`post` and `on_trigger` are two of `g4engine.USAGE_MODES`, which any engine
use may state.

**Why now.** Coder asked (pointer 2). Gate's rule since M1's second review is
that a NaN never enters a goal, a reduction or a criterion; here none enters,
but the goal is silently unanswered.

**Fix direction.** Refuse at compile a goal on `mesh_deficit` whose meshing
engine is not asked before the clock, naming the usage - the same refusal as
"nothing meshes it". The recorded NaN placeholder is then only a record, and
the snapshot naming it is the snapshot doing its job.

**Acceptance.** W3's `post` case: the goal refused at compile, by name.

## X3 - "k digit for digit" says more than was measured (P3)

**Where.** ROADMAP, milestone 2's paragraph: "the solver tier 30 of 30, every
summary it shares with the stage's start the same, study 28's k digit for
digit"; Gate's G3 asked for "k identical, not close".

**Measured.**
- The solver tier's summaries do not print study 28's k. The full
  `coupled_study` output (Coder's logs, recorded) prints it to five decimals,
  1.17615, which is what "every printed k identical" is.
- Study 28 at full precision, run once on each commit (below): k
  1.1761473488921788 on `2149458`, 1.1761473488922078 on `a9447d7`, 2.5e-14
  apart.
- The same input run six times on `a9447d7` by `check_two_descriptions`
  (W5 shows the six transport inputs byte-identical): k from
  1.1873447386427634 to 1.1873447386427862, 1.9e-14 apart. OpenMC does not
  repeat its own last bits here, as the check's docstring says.

So "identical, not close" cannot be met at full precision by anything, and
"digit for digit" is true of five decimals. What does show that the volume
step cannot move the transport is the route, which W5 now measures: the
model.xml OpenMC is handed is byte-identical with the volume measured before
it (a miss or a hit), without it, and from the parent's bridge.

**Fix direction.** Words: ROADMAP says the transport's input is byte-identical
with and without the volume step, the route that shows it cannot move k, and
that k agrees to OpenMC's own run-to-run scatter (2.5e-14 between the
commits here). The paragraph's own line above it already says "k 6.2e-15
relative, OpenMC's spread".

**Acceptance.** The records say what W5 and the snapshot measure, not "digit
for digit".

---

## What holds - measured

**The solver tier on `a9447d7`, my own run** (16:45-17:56): "ENGINES: 30
passed, 0 skipped, 0 failed" - every bridge, CalculiX included. Compared row
by row with my own parser (the bridge column can be two words; 30 rows read,
the runner's own count):
- against the stage's start (`engines_start_989bfa3.log`, 29 rows): all 29
  the same in status and summary; `two_descriptions` is new;
- against M2's own log (`engines_m2.log`): the same but `openmc_profile`'s
  re-celled total, 1.78e-15 W here and 0 W there - the residual HANDOFF's
  trap reads as below 1e-12 W.
- `check_two_descriptions` passes, and its records, read from the six runs'
  responses: "they agree (-0.066 %, 1.3 sigma)" at 1,000,000 samples,
  21.1101 +/- 0.011 cm3 against the tube's formula's 21.1241; asked again,
  "as measured before", the same numbers; the model file edited by one
  comment, measured again; a body 3 % larger, "they differ by -2.977 % (58.6
  sigma)"; with a `volume_tolerance` of 1 %, refused before any transport ran,
  naming both volumes; at 1,000 samples, "not resolved at 1,000 samples -
  sigma is 1.65 % of the volume". Gate's B3, measured.
- `coupled_study` passes (448 s here against 307-323 s in Coder's logs, with
  my own suites beside it - a ratio, not a timing).

**The route (W5, Gate's "verify the path").** From the first
`check_two_descriptions` run's own request, in WSL's OpenMC Python, the
transport's model built as `openmc_run` builds it (`openmc_model`, then
`export_to_model_xml`) five ways:

```
this commit, no volume step                  64bae8c8b23ba954
this commit, after measuring (a miss)        64bae8c8b23ba954
this commit, after the cache (a hit)         64bae8c8b23ba954
the parent (2149458), no volume step exists  64bae8c8b23ba954
handed to OpenMC in each of the five runs that reached the transport: the same bytes
```

`openmc_model` and `openmc_run` are unchanged by this commit; the volume run
is its own `openmc --volume` process in its own folder, and in the same
Python it leaves OpenMC's ID warnings and nothing in the model's bytes. The
seed (1729) is in those bytes. So the volume step cannot move k; what moves
it in the last bits is OpenMC (X3).

**Study 28, with the solvers, both commits** (`study_snapshot.py take`, one
run each): `a9447d7` gains exactly one recorded signal,
`engine_meshfem_precompute.mesh_deficit@Fuel = 0.016416898459088156` -
Coder's number - with no NaN in any sample and the same 3 samples and 7 steps;
every other number is the parent's to rounding (k 2.5e-14, the heat
1.1e-16, the fields at most 1.8e-15 relative; the meshfem energy balance
1.1e-16 against 0.0). The other 27 studies, base Python, both commits: 27 of
28 identical, no LOST, NEW or NaN.

**B1** - the volume the flux is divided by. A region's `volume_m3` is
`g4regions.shape_volume` (read), which for a tube is its formula; every
record here says "(its tube's formula, which the flux is divided by)", and
the mesh's 1.642 % sits in the mesh record, not in the heating per cubic
metre. **B2** - `volume_tolerance` is stated and kept: the sweep's self-test
catches it dropped, `kept` and `reopen` (run on `2a82afb`, whose sweep code
is this commit's). **G3's cache** lives beside the engine's run folders -
`engine_runs/` by default, `tests/openmc_wsl/` in the check - both ignored by
git; a changed model is a miss (measured above).

**A1** - only `meshfem`'s bridge meshes the app's geometry: it is the one
bridge that calls `g4volmesh` (read), and the test holds the flag to the
bridge. **A2** - claimed only when asked (W2): a goal on `mesh_deficit`
added, resolved, taken away and resolved again leaves 28, wall_study and
01_msr as they were, in memory and in the file, the resolver's claims too. A
gap question saved with the goal outlives it on reopening - as every gap
question does (checked on four other quantities: stage 5d's keep rule), not
this milestone's. The sweep's `+deficit` column shows owned, refused and
asked, and its two new breakages are caught (the self-test on `2a82afb`: 40
caught). **G2** - per engine mesh, keyed by body and fingerprint, a ratio
(`extensive=False`), read.

**DAGMC** - measured, not adopted: no module of the app or its tests imports
it; the scripts are under `examples/engines/dagmc/`. Its numbers
(`dagmc\analyse.out`) are recorded, not re-derived: I did not run the
throwaway environment.

## Coder's five pointers

1. **The volume run cannot move k** - shown by the route (W5), as Gate asked.
   k matching is OpenMC's scatter (X3).
2. **The pending signal** - refuse the goal (X2); keep the record as it is.
3. **`+-goal`** - clean (W2).
4. **The double message** where nothing meshes the body - deliberate, and
   right: `Study.load` and a compile without a resolve gets the refusal. Not
   a defect.
5. **`series_for` first-match among engines** - refused at compile until
   stage 7; fine. The second matcher is X1.

No commit here is Gate-authored.

## Limits

- `tests/run_all.py`, the sweep and its self-test were run on `2a82afb`
  (M1b's round 2), which is this commit plus M1b's resolution, not on
  `a9447d7` alone: 61 of 62 groups, `two_descriptions` among them;
  `backend_connections` fails the two tests that need `.venv-engines`, as on
  every export.
- `scenarios/run_all.py` was not run.
- A4 (a re-mesh records its own deficit) was read and its test passes; I did
  not run a `converge` study to see it.
- The solver tier's times are ratios: my own suites ran beside part of it.
- Study 28 was run once per commit.
- DAGMC was not re-run.

## For the briefing (rule 8)

The tree is held, so these lines are for whoever next writes
`MY_STUDY_NOTES.md`:

- 22 Sept - M2 round 1 (Reviewer): the two descriptions of study 28's pin
  are measured every run, and the volume measurement provably cannot touch
  the neutron transport - the file OpenMC is handed is byte for byte the same
  with or without it. Solver tier re-run by the reviewer: 30 of 30. Not held
  yet: the app's results page reads goals and colours bodies with its own
  copy of the signal-matching rule, which the milestone left unfixed (X1).
- Lesson: a rule written twice gets fixed once. Search for the second copy
  of anything a milestone repairs.
- Lesson: OpenMC's k changes in its last bits between identical runs on this
  machine, so "identical k" cannot be a test; the input's bytes can.

---

## Resolution (Coder, 22 September 2026)

Placed by Gate: X1 before anything else in the stage; X2 as a compile refusal,
so the no-NaN rule stays absolute; X3 in words, in ROADMAP and HANDOFF. Built
on `c7f28de` (M3a, behaviour-neutral, committed between your review and this).

**X1 - resolved: one rule, one place.** `g4interview._series_for` is deleted;
the page's three readers - its goal lines, the series it pre-selects for the
goals, and the field tint - call `g4studytypes.series_for` (M1's lesson: no
second copy of a check). The study types' short state names are one table
now, `g4studytypes.STATE_NAMES` (`T`, `dpa`, `n`), and `_quantity_of` reads a
recorded state through it: a state it cannot map is not offered to tint by
(`n` is offered as `neutron_power`; 07's `a` is not offered at all). Tests,
all failing on the code before (run against a `2a82afb` export):
`TheResultsPageReadsByTheStudysRule` in `tests/test_review_stage6b.py` - the
page has no matcher of its own (its source counted: no suffix match, three
calls of the study types'); a longer quantity ending in the goal's is no
answer (`x.some_mesh_deficit@Fuel`, `reactivity` for `activity`,
`current_density` for `density`, `conduction_velocity` for `velocity`); a
state is offered under its quantity or not at all, and 01's `n` tint reads
nothing on Rod.

Your probes, on the tree with this resolution, before its commit:
- your file as you first wrote it, unchanged: W1 printed "g4interview does
  not import here: AttributeError: module 'g4interview' has no attribute
  '_series_for'" and stopped; W4 stopped on the same AttributeError - the
  page's copy is gone, which is the finding resolved;
- your file as you updated it (`page_matcher()`, W4 through the page's own
  `_tintable`), unchanged: W1 "the page reads by g4studytypes.series_for (the
  page has no matcher of its own) ... 12768 (quantity, body) pairs over the
  runs ... the page and the study types pick differently in 0 ... the files'
  own goals (108 goal bodies): 0 picked differently"; W4 "01_msr: 14
  quantities offered to tint by, 4 bodies; the page reads another quantity in
  0 ... 07_solid_state: 15 quantities ..., 3 bodies; ... in 0". Your updated
  file is committed with this resolution, as you asked.

**X2 - resolved.** `g4compile._check_one_mesh_answers` refuses a goal or a
criterion on `mesh_deficit` in a body whose meshing engine is asked `post` or
`on_trigger`: "... is asked 'post' - after the clock has started, if at all -
so the goal is asked before its mesh exists and would read nothing. Ask the
engine before the clock (precompute or per_step), or take the goal off." Your
W3, unchanged: per_step and precompute as before (0 not a number, goal_value
0.0); post "not ready - the goal asks for mesh_deficit in Lower, and
engine:meshfem:post, which meshes Lower, is asked 'post' ...". Test
`ADeficitNothingMeshesBeforeTheClockIsRefused`: the four usages, the two
after the clock refused by name; fails on the code before. No shipped file
asks a meshing engine after the clock.

**X3 - resolved in words.** ROADMAP's milestone-2 paragraph and HANDOFF's
stage 6b bullet: study 28's k the same to the five decimals the checks print,
within 2.5e-14 at full precision (OpenMC's own run-to-run scatter, as your six
runs of one input show), and the route - the transport's model.xml
byte-identical with and without the volume step, your W5 - is the evidence.

Also in this commit, from your M1b round 2 (`problems_stage6b_review4.md`,
its own resolution there): V2's mend of `study_snapshot.compare`, and V1's
line in stage 7's hand-over.
