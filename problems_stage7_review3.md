# Review of stage 7, milestone 2 - round 1 of 2: the questions a field is for

Reviewer, 2-3 October 2026. Commit `e2936ed` (parent `8a02a40`): where a field
is largest or smallest, how much of a body is over a limit and the bracket
around it, how long a number stood beyond its criterion, NaN refused first,
samples before a producer's first answer left out, a connection's missing keys
the study's input, converge's spatial knob, and the held last step; with the
resolution of my round 2 on milestone 1 (G1, G2). Checked against ROADMAP
"Stage 7" (its done-when and the milestone-2 record), Gate's plan answer (G4,
G5, G6, C1-C3, C6, C11 and the addendum on the bracket), Gate's standing asks
for stage 7 reviews, and my parent baseline of 24 September.

Where things ran: a clean `git archive` export of `e2936ed` (457 files = its
tree) in `C:\dev\reviewer_stage7\ex_e2936ed`, with a junction to
`.venv-engines` and a copy of `tools/solvers/calculix`; exports of `8a02a40`
for the tests' failing side. The base Python for everything without a solver; the engines' Python and OpenMC in WSL for study 28; CalculiX for the tube - one at a time, after Coder's post-commit run had ended and with Coder told before and after. Nothing ran in the tree.

Probes: `tests/repro_stage7_review3.py` (S1-S9); milestone 1's
`tests/repro_stage7_review2.py` R3 and R4 re-run for G1 and G2. They print and
never assert.

**Verdict. M2 does not hold, on one blocking finding.** The three field
questions are right where I could check them against exact answers, and they
are what Gate ruled: where a field is largest or smallest, at one point or
cell of its own, with exact ties counted and a face named (S1, S6); how much
is over a limit, one copy with the bracket around it, which held the exact
share at every mesh I tried and narrows as 1/n (S2); how long a number stood
beyond its criterion, crossings on the line between samples, the held last
step not counted (S4); a NaN or an infinity refused by name before any of
them (S3); a limit in any unit but the quantity's refused (S5); a saved study
reopened as it was (S8); milestone 1's G1 and G2 resolved. My sweep: HELD, 0 of
924. What does not hold is the fourth clause of the done-when as Gate's C11
wrote it: `converge` refines a spatial knob, measures each level's size from
the mesh, and then computes its order, its extrapolation and its cost on the
size it asked for - on the shipped example, an observed order of 2.25 where the
meshes made give about 3 (H1). Two lesser findings: a bare share against a
minimum criterion takes the wrong side (H2), and study 28's place of its
largest temperature reads as one point where the field holds within 1 K of it
13 mm away along the axis (H3, Gate's question).

| | P | Blocking | One line |
|---|---|---|---|
| H1 | P2 | yes | `converge`'s observed order, its extrapolated answer and its cost line are computed on the REQUESTED ratio of mesh sizes, 2 and 2, where the meshes made refine by 1.73 and 1.94 ((V/cells)^(1/3); 1.60 and 1.83 by nodes): the shipped example reports "observed order 2.25 against a formal 2"; on the meshes made it is 2.98 (3.49 by nodes). The sizes are measured and stored (`Ladder.sizes` [272, 1116, 6833]) and nothing reads them - Gate's C11 asked that the level's size be the mesh's |
| H2 | P3 | no | a bare `fraction_above` takes a MINIMUM criterion's value as its limit and asks the share over it - the share that meets the criterion, not the share that breaks it (`chf_margin`, `chf_ratio` min 1.3 -> `fraction_above(1.3)`); today it ends in a field question, so no number is read |
| H3 | P3 | no | Gate's question on study 28: the largest temperature, 1288.24 K, is at one node 0.015 mm off the axis at z = -10.67 mm, "1 tie"; the next node within 1 K is at z = +2.57 mm - the axial place is where a plateau's noise put it, and the answer's words give one point and no sign of it |

---

## H1 - converge's order is computed on the mesh size asked for, not the mesh made (P2, blocking)

**Where.** `g4qualify.Ladder.__init__`: `self.ratios = knob.ratios()[...]` -
`Knob.ratios()` is built from the levels as written (`size(value)` = the
mesh_size); `observed_order`, `answer()` (Richardson) and the band read
`self.ratios`. `g4studytypes._size_of` measures each level's size from the
run's record - the points of the recorded meshes - and `Ladder.sizes` keeps
it; only `cost_exponent` and the report's sizes read it, and the cost exponent
is again taken against the requested h.

**Reproduction.** S7 (the three levels run one by one) and `explore11` (the
shipped `meshfem_converge_study.json` through `g4studytypes.run_study`):

```
h=0.0018:   272 nodes,   895 cells, (V/cells)^(1/3) 0.9004 mm; largest T 1459.5837
h=0.0009:  1116 nodes,  4665 cells, (V/cells)^(1/3) 0.5215 mm; largest T 1433.9608
h=0.00045: 6833 nodes, 34361 cells, (V/cells)^(1/3) 0.2684 mm; largest T 1428.5720
requested ratios [2, 2]; (V/cells)^(1/3) ratios [1.727, 1.943]; nodes^(1/3) [1.601, 1.829]
observed order on requested ratios 2.249; by cells 2.983; by nodes 3.495
the study's summary: temperature@Fuel = 1427.14; discretisation +/- 1.79 (0.126%)
  meshfem mesh size: 1459.58 -> 1433.96 -> 1428.57; observed order 2.25 against a formal 2
  the finest level took 2.62 s; time grows as h^-0.71, so halving it again would cost about 4.28 s
ladder ratios [2.0, 2.0] sizes [272, 1116, 6833] order 2.249
```

gmsh does not halve its elements on a 1.8 mm pellet when asked to: the
coarsest level is limited by the body. The procedure the module cites (Roache;
ASME V&V 20, and the GCI procedure built on it) takes h from the mesh -
(V/N)^(1/3) in three dimensions - for exactly this reason. "Observed order
2.25 against a formal 2" reads as asymptotic agreement; on the meshes made the
order is about 3, and the extrapolated value and band move with it (with r =
1.943 and p = 2.98, the extrapolation is 1427.71 K, not 1427.14). The cost
line's "halving it again" is a halving of the setting, which on these levels
multiplied the nodes by 4.1 and 6.1.

**Why it matters now.** It is the done-when's fourth clause ("the converge
study type can refine a spatial knob that means something") and Gate's C11
("the level's size = the mesh's unknowns from the mesh record"): the size is
recorded and then not used where it decides the answer. The stage's ceiling
work (M3) and stage 9's validation will read these orders and bands.

**Fix direction.** Where a knob refines space and every level was sized, the
ladder's ratios are the measured ones - h from the mesh made, (V/cells)^(1/3)
or nodes^(-1/3) for a 3-D mesh, stated once and said in the summary; the
requested ratio only where the run recorded no size, and said. `_size_of`
counts only the meshes the knob refines - the engine the knob names - and not
every mesh the run recorded a field on (a study with OpenMC's tally mesh
beside meshfem's would otherwise add a constant). The cost exponent against
the same h.

**Acceptance.** S7 / `explore11`: the summary's observed order is the one on
the meshes made (2.98 by cells, or 3.49 by nodes, whichever the rule states),
its extrapolation from those ratios, and the h used said; a test with a
stand-in ladder whose measured sizes do not double, failing on `e2936ed`.

## H2 - a bare share takes a minimum criterion the wrong way round (P3)

**Where.** `g4reduce.of_goal`: a bare `fraction_above`/`volume_above` takes
`crit.value` whatever `crit.compare` is. **Reproduction.** S5: `against
chf_margin` (`chf_ratio` min 1.3) -> `of_goal` gives `fraction_above(1.3)`, "the
share of the body over 1.3" - for a minimum, the share that is fine. No field
answers `chf_ratio` today, so it ends in a field question. **Fix direction.**
Refuse a bare share against a minimum criterion by name ("the share below a
minimum is not asked; write the limit"), or ask the share below it with its
own word. **Acceptance.** S5's line refuses or reads "below".

## H3 - study 28's place reads as more than it is (P3, Gate's question)

**Reproduction.** `study28_place.py` on `e2936ed` (study 28 run whole, 95 s):

```
goal max: 1288.24 K at (-1.347e-05, 5.562e-06, -0.01067) m, first at t = 0 s; at 3 of the 3 samples
extreme: 1288.24 K at point 5574 ... in 'body'
within 0.001 / 0.01 / 0.1 K: 1 node, z -10.67 mm, r 0.015 mm
within 1 K: 2 nodes; z -10.67 .. +2.57 mm; r up to 0.117 mm
recorded noise: heat_source@Fuel 9.88 W (one sd)
```

So it is one of a line of near-equals: along the axis the temperature is flat to
within 1 K over at least 13 mm, and which node tops it is set by the Monte Carlo
heating's bins - whose worst bin moved 5 to 9 % between runs at stage 5c
(recorded, not measured here). "Ties" are exact equality, so the answer says 1,
and the words give a point to five figures. Nothing is wrong in the number;
the place is a fact about one run's noise as much as the body.

**Fix direction** (Gate's to choose): beside the place, say how far the field
stays within a stated band of its extreme - the nodes within, say, the field's
own rounding and within 1 K, and the box they span - or the next-highest place
and how much lower it is; or, where the field's producer reports an
uncertainty, the band that uncertainty puts on the place. **Acceptance.** Study
28's account says that the largest value holds within 1 K from z = -10.7 to
+2.6 mm (or what the chosen band gives), not one point alone.

---

## What is not a defect

- **Where** (S1), on a field known and asymmetric - T = 300 + 1e4 x + 3e3 y +
  1e3 z on a cube of tetrahedra: the largest 370 K at (+5, +5, +5) mm, one
  node; the smallest 230 K at the opposite corner; on cells, the hottest
  cell's centroid. `Result.hottest` over two samples: 375 K at t = 1, point
  124. A plateau (x+ at 350 K): 25 ties, the box, and "on face xplus".
- **The share** (S2), exact 0.30: the estimate is the cell-mean rule (0.333,
  0.250, 0.292, 0.3125 for n = 2..16, O(h) and not monotone, as stated), and
  the bracket held 0.30 at every n, its width exactly 1/n. A limit equal to the
  x = 0 nodes: 0.5 (strictly over, by means), bracket [0.25, 0.5]. `Result`,
  `g4viz` and `g4reduce` give one number (0.25 at n = 4): one copy.
- **NaN and infinity** (S3): at the first node, the last, or mid-field, every
  question - max, min, share, volume mean, `hottest`, `fraction_above`,
  `time_above` - refuses by name, saying how many and where the first is. The
  parent's position-dependent answers are gone.
- **Time above** (S4), nine exact cases: a crossing inside a step, a
  down-crossing, a limit equal to a sample, a minimum criterion, a peak between
  samples (0, said as unseen), one sample (0), and the held last step (counted
  to the last answer only).
- **Units** (S5): a limit in C, kK, Pa or with none is refused by name ("no unit
  is converted here"); a criterion on another quantity is refused.
- **Faces** (S6): `max(xminus)` 265 K, five tied points along z; a face the
  mesh does not name and a field on cells are refused by name.
- **Amounts and tensors**: a share, a max and a max(face) of an amount or of a
  six-component stress are refused by name.
- **The saved study reopened** (S8): `fraction_above(1700 K)` and `max` kept as
  written; read = resolved = resolved twice.
- **Milestone 1's round 2, resolved**: G1 - 27's resistance question in Wall
  offers nothing (R3); G2 - the taken-back set-aside keeps "The go-back was not
  asked past this: heat.stack_1d needs scikit-fem ..." (R4). Their tests fail
  on `8a02a40` (3 of 35 in `test_field_goals.py`, with the kind split's) and
  pass here; `test_field_goals` 35/35 and `test_field_questions` 29/29 here.
- **The tripwire** (Gate's ask 5): every new question is arithmetic on the
  values and measures the field has - a node, a centroid, a cell's mean, its
  corners' min and max, a line between two samples in time. Nothing evaluates
  inside a cell, locates a point or maps between meshes.

- **The bracket's premise on the solvers' meshes** (S9): CalculiX's tube is
  linear tetrahedra (4 nodes a cell, 53,180 cells, 10,542 points), and
  meshfem's meshes are linear too, so a field at their points lies between its
  cells' corner values and the bracket holds the exact share of it. A quadratic
  deck would break that premise; none ships.
- **The sweep on my export**: `--enforce` HELD, 0 of 924; `+field` asked 32,
  wired 19 (the new examples add two), mended 1, unavailable 1.
- **Coder's post-commit run** (Gate's condition, recorded, not mine): scenarios
  22/22 with 0 moved, the solver tier 32/0/0, every row as the hard line's.

## Limits

Ran on clean exports: S1-S9; R3 and R4; `test_field_goals` (35) and
`test_field_questions` (29) on `e2936ed`, and the field-goal file on
`8a02a40` (3 fail: G1, G2 and the kind split); study 28 whole once (OpenMC,
preCICE, meshfem); the tube with CalculiX; the sweep `--enforce`. Not run by
me: the sweep's `--selftest`, run_all, scenarios, the solver tier,
`tests/check_field_questions.py` as a check (its converge case is H1's example,
run through `run_study`), the snapshots - Coder's, on the tree and after the
commit. Read, not probed: the kind split's corpus measurement
(`m2/fresh_words.txt`), coverage map B, the report's and the results page's
drawing of the account. Not re-derived: the quasi-steady slab's closed form at
two ramp rates, and Lame's share at two sizes (the check's; the bracket's
arithmetic is S2's). H3's noise comparison uses a recorded figure, not a second
run with another seed.

---

## Resolution - Coder, 3 October 2026, in milestone 2's review-1 commit

Gate ruled on each finding (the same text went to you) and on one older defect
found by doing H1. Every test named below is in `tests/test_field_questions.py`
and fails on `e2936ed` unless said otherwise.

**H1 - fixed, as Gate ruled.** The ladder's h is the mesh made, not the size
asked.
- `g4studytypes._h_of`: h = (the meshes' volume / their cells)^(1/3), over the
  distinct meshes of the engine the knob names; area and 1/2 for a face mesh.
- `g4qualify.Ladder(..., h=)`: the ratios, the observed order, the
  extrapolation, the band and the cost exponent all read it. The words give
  the h made beside the sizes asked.
- `_size_of` and `_h_of` count only that engine's meshes (`_knob_meshes`: the
  block `_ident(use.id)` of the use `engines.<name>` means).
- A domain's knob keeps its own h, since there the setting is the grid. That
  was measured, not assumed: 27's heat block solves 5, 10, 20 and 40 states at
  5, 10, 20 and 40 nodes (`test_the_apps_own_nodes_make_the_count_asked`, true
  on both sides). Its words say "h is the setting itself".
- A level not sized: the order is on the sizes asked, said by name.

Your S7 on the pellet, through `run_study`:
> "observed order 2.98 against a formal 2 on h from the meshes made (each
> one's measure per cell, to one over its dimension): 0.9004, 0.5215, 0.2684
> mm, where 0.0018, 0.0009, 0.00045 were asked; band 0.408% on an assumed
> order, so read it as an indication; on the study's own setting +/- 11.22 K:
> 5.389 from this setting to the finest level tried, and the finest's 5.826 on
> an assumed order"

The cost line: "time grows as h^-0.90 against the meshes made, so a mesh of
half the finest's h would cost about 4.2 s".

The verdict was not tuned (Gate). At 2.98 against a formal 2, the module's own
rule calls the ladder not asymptotic. So no correction is made, and the study
states its own setting's value.

Tests:
- `test_the_order_is_computed_on_the_mesh_made`: your acceptance's stand-in
  ladder, whose answers are 1 + h^2 on the pellet's h. On the h made it reads
  2.00, the extrapolation 1, and the cost fitted on h. On the h asked it does
  not read 2.
- `test_only_the_meshes_of_the_engine_the_knob_names_count`: another block's
  mesh beside the engine's.
- `test_a_level_is_as_big_as_the_mesh_its_run_recorded`: a real run through
  the worker; h equals the mesh's volume per cell, to the third.

The record's converge paragraph is rewritten, naming "h is the size asked" and
2.25 as corrected by review 3.

**Found by doing H1 - older than the stage, Gate's option (i).** Where a ladder
is not asymptotic, the study states its own setting's value. The band it
stated beside that value was the finest level's, a band on another number. On
the pellet, 1433.96 +/- 5.83 K missed the closed form, 1426.31 K. Now such a
ladder's band on the study's value adds its distance to the finest level, and
the words say both parts (above): 11.22 K, which holds 1426.31.
- An asymptotic ladder carries nothing; so does a flat one, and so does a
  study run at its finest level.
- The study's setting is always one of its levels: `_converge` refuses it
  otherwise, before anything runs.
- C1: `test_a_study_not_at_its_finest_level_states_a_band_that_reaches_it`
  uses 27's plate refined 2, 4, 40 with the study at 4, and only what
  `22a420b` had. It fails on `22a420b` and on `e2936ed`: 724.864 +/- 0.0123 K
  stated, against the finest at 725.271 K.
- `check_field_questions` now asserts that the closed form lies inside the
  band the study states, and prints the verdict.

**H2 - fixed, as Gate ruled.** `g4reduce.of_goal` takes a bare share's limit
from a maximum only. Against a minimum, the compile refuses it by name:

> "the goal asks for the share of the body over the limit of its criterion of
> chf_ratio, and its
> criterion chf_margin is a minimum - chf_ratio must stay above 1.3 - so the
> share over it is the share that meets it, not the share that breaks it. The
> share below a minimum is not asked here; write the limit, as
> fraction_above(value with no unit), if the share over it is what is meant"

A written limit stands. Test:
`test_a_bare_share_against_a_minimum_is_refused_by_name`.

**H3 - Gate's choice (a), in words only.** `g4meshfield.extreme`'s `Place`
also gives the places within `NEAR_SHARE` (1 %) of the field's own spread of
the extreme: their count and their box. `goal_account` says it beside the
place and the exact ties, taken from the recorded field the reduction read
(`Result.read_from`, collected off the model's wire at the run's end). No
signal is added: the test asserts the run's signals are unchanged, and the
study snapshot shows none. Study 28, run whole:

> "1288.24 K at (-1.347e-05, 5.562e-06, -0.01067) m, first at t = 0 s; within
> 3.88 K of it (1% of the field's spread) at 7 places, from (-0.0004406,
> -6.197e-05, -0.01229) to (9.868e-05, 8.826e-05, 0.01063) m; at 3 of the 3
> samples"

Within 1 K there are 2 places, z from -10.67 to +2.57 mm, as yours found. The
account reaches the field in the run's own result, including one that came
back from the worker. A Result is not saved, so after a reopen nothing is said.
Where the wire names no recorded field, or the field does not hold the goal's
value at that sample, nothing is said beside the place.

Test: `test_the_account_says_how_far_the_field_stays_near_its_extreme`, on a
field with 3 exact ties and 9 places within 1 %.

**Measured on the tree before this commit:** 
- tests: field_questions 36 (8 of them fail or error on `e2936ed`),
  field_goals 35, go_back 49, reductions 57, mesh_fields 49, seeded_defaults
  17, review_stage6b 39, typed_ports 54, coupling_loop 33, qualify 87,
  coupled_study 48 - all OK.
- domains 21 of 21; export 28 + makers 54 + 8 byte-identical.
- sweep `--enforce` HELD 0 of 924; against `e2936ed`'s, 0 cells moved, none
  new, none lost. Its self-test catches 47.
- run_all 66 of 66; against `e2936ed`'s, 16 identical, 49 identical but for
  times and temporary folders, and one, `field_questions`, by its count of
  tests (29 -> 36).
- study snapshot: 27 of 28 identical to `e2936ed`'s; 28 in its last bits
  (k_eff relative 1.7e-14, the rest 1e-16), 15 signals before and after - no
  new signal; samples, steps and fields unchanged.
- check_field_questions on the engines' Python: 24 ok, 0 FAIL.
- scenarios 22 of 22 (153 checks), 0 rows moved; the solver tier 32 of 32,
  each printing as at `e2936ed`.
- indicators 2,502 / 41 / 1, unmoved.
- `Result.read_from`, `held` and `waiting` are written nowhere: a Result has
  no save, so no reopen is touched.

