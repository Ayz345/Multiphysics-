# Review of stage 6b, milestone 3c (repeated geometry) - round 1; with milestone 3's round 2 and Y1

Reviewer, 23 September 2026. One commit, `54388b6` (parent `a85203d`),
reviewed as the four things its READY names separately:
- **M3c itself** - a body's `repeat` (grid, ring, list), its instances, the one
  rule for a name, one mesh moved, the tube bank, the ceiling - round 1;
- **review 7's A1-A3** resolved (round 1 of M3a+M3b was mine) - that is
  **milestone 3's round 2**;
- **the energy_balance fix** on Gate's ruling, and **two 3b defects** mended
  (`mesh_together`'s routing; two bodies in one space);
- **Y1's wording** (`problems_stage6b_review6.md`), and Y1 itself as the named
  extra Gate placed here - see *Y1, verified* below: **milestone 2 closes with
  this report.**

Checked against Gate's answer to the M3c plan (`GATE_M3C_ANSWER.md`: Q1-Q4,
C11-C18 and its addendum on the balance), Gate's M3 answer (`GATE_M3_ANSWER.md`:
C1, C3-C7, K1, K2, Ruling 2), ROADMAP's 3c paragraph, and Coder's READY.

Where things ran: clean `git archive` exports of `54388b6` and `a85203d` in my
scratch folder (base Python, which has gmsh and scikit-fem) for everything that
needs no solver; and my own exports outside the repo (`C:\dev\reviewer_stage6b`),
each with a junction to the tree's `.venv-engines` and a copy of the ignored
`tools/solvers/calculix/`, for the solver tier and every probe that runs a
connection. Nothing ran in the tree.

The probes are `tests/repro_stage6b_review8.py` (V1-V11). They print and never
assert; V11 runs only when named.

**Verdict.** Milestone 3's round 2 holds: A1-A3 are resolved, measured by my own
Z1-Z7 on this commit, with one reader of a stated turn left over (B4, not
blocking). Y1 is verified (named extra) and milestone 2 closes. **M3c does not
hold yet, on two findings of its own highest-cost correction, C11** - "one rule
for a name" - which reads a name wrongly in both directions: a boundary keyed
by faces, a form the meshfem connection takes for one body and the one
ENGINE_INTEGRATIONS shows, is now refused as "no body" (B1, a regression: it
compiles and solves on `a85203d`); and a name somebody writes with `#` in it
is not refused, so a plain `Tube#2` beside a repeated `Tube` is two bodies of
one name - which the app's own advice leads a person to (B2). B1 also reads
connection settings the study has overridden. Everything else held where I
tried to break it - the instances meshed once and moved, the touching instances
solved under both backends, the balance ruling reproduced to the last digit -
with one P2 on what a body's own balance among several means (B3, a decision for
Gate, not blocking) and seven P3s.

| | P | Blocking | One line |
|---|---|---|---|
| B1 | P2 | **yes** | the one rule reads engine settings the engine does not: a `boundary` keyed by FACES - ENGINE_INTEGRATIONS' own meshfem example, `"boundary": {"side": 900.0}` - is refused at compile, "names side, and there is no body called that", where `a85203d` compiles it and solves the same field to 0.0 K; and a connection's `where`/`boundary` that the study's entry overrides still get the study refused, so saving the engine page cannot clear it |
| B2 | P2 | **yes** | `#` is refused only in the name of a body that repeats: a plain body `Tube#2` beside a repeat of `Tube` places two bodies named `Tube#2`, and the compile refuses it only by the one-writer check, in words about one engine writing twice. The motion refusal's own advice ("Write Tube#3 out as a body of its own") leads there, and the volume dialog accepts the name |
| B3 | P2 | no | a body's own `energy_balance` among several is recorded as "a balance that can fail" - "it halves when the mesh does, and it would not if the two bodies were solved wrongly"; where a shared face meets a singular edge it goes 0.447 -> 0.333 (bars) and 0.436 -> 0.310 (the plate) from 2 mm to 1 mm on correct solves. Coder's reason holds for the plate (the miss sits within half an element of the edge); for three bars in a row 86 % of the 0.447 is something else - the whole operator's reactions credited to one body's held face |
| B4 | P3 | no | A1, one reader left: `g4cad.placement` still asks `rotation is not None` of a MOTHER, so a child of a mother whose turn is a stated zero is refused "its mother M is turned" by the mesher while `turned(M)` - every other reader - says it is not |
| B5 | P3 | no | a rule's refusals do not name the body: "its repeat's radius is 0", "states no axis", "count is 0", "pitch of 0", "counts are [3, 3]", "places are []" - six of the seven say no name (C13: "refused by name") |
| B6 | P3 | no | the ceiling counts bodies nobody repeats only when some body repeats: 60 written bodies place; the same 60 and a rule placing 1 are "61 bodies ... 49 is the most a study may place" - and the refusal's own way out, "describe them as their own bodies", is unbounded |
| B7 | P3 | no | the one rule does not read a connection's other per-body maps: `edge_precedence` keyed by a repeated body's own name gives every instance none, silently; `conductivity` keyed so is refused only at run time, in the worker's words |
| B8 | P3 | no | the "describe it in words" door discards every change to a geometry holding a repeat - an edit of an unrelated plain body too - saying "the Geant4 generator writes each body once": C3 wired the refusal into `g4gen._validate`, which is also that door's geometry check |
| B9 | P3 | no | Y1's resolution still says "All 8 are X1's misfires closing" beside a bullet saying one is not; measured, 4 are misfires closing and 4 are the rename; and the test named as asserting "the lost and the gained together" asserts the mapping, not the counts |
| B10 | P3 | no | "the file is the same size whatever the count" (ROADMAP 3c, HANDOFF) is true of the geometry's volume list only: the tube bank's file states its matter, held pairs, answers and goals once per instance (nine regions, nine pairs, nine answers, ten goals), and a repeat added to a body that has matter leaves every instance with none |

---

## B1 - the one rule reads engine settings the engine does not (P2, blocking)

**Where.** `g4study.Study.stated_bodies`, the engine clause. For every engine use
it reads BOTH the study's entry and the connection file -
`for settings, whose in ((use.params, "its study entry"), (use._connection(), "its connection file"))`
- and takes every key of each `boundary` for a body:
`if isinstance(boundary, dict): add(..., list(boundary))`. Two ways that is not
what the engine reads:
1. **A boundary keyed by faces.** A meshfem connection covering one body states
   that body's faces directly: `g4native._boundary_for` - "A connection covering
   one body states its faces directly. One covering several has to say which body
   each belongs to" - and the adapter's `check` and `refuses`, and the engine
   page's `_by_body` ("Both shapes are read here so the editor can show either"),
   all read it so. ENGINE_INTEGRATIONS' first example of a study's meshfem
   connection is that form: `"where": ["Fuel"], "boundary": {"side": 900.0}`.
2. **A connection setting the study overrides.** "What is chosen is written into
   the study, which overrides the connection file" (ENGINE_INTEGRATIONS), and the
   compile uses the study's `where` and `boundary` where it has them; the rule
   reads the overridden ones too.

**Reproduction.** V1, on this commit and on its parent:

```
                                                   54388b6                      a85203d
meshfem_study + ENGINE_INTEGRATIONS' example       refused: "the engine engine:  wired
  ("boundary": {"side": 900.0})                    meshfem:per_step (its
                                                   connection file's boundary)
                                                   names side, and there is no
                                                   body called that. The bodies
                                                   this geometry places are:
                                                   Fuel."
the same keyed by the body {"Fuel": {...}}         wired                        wired
tube_part_study, its connection's boundary         refused: "... names bore ..." wired
  as faces
  run on a85203d both ways (g4fem, 6,257 nodes)                                  largest difference 0.0e+00 K
the faces-form connection, the study's entry       refused, the same words      wired
  keyed by the body over it - what the
  engine page writes when it is saved
the wall, its entry stating where, boundary and    refused: "(its connection    wired
  conductivity over a connection written for       file's where) and ... (its
  another study's Fuel                             connection file's boundary)
                                                   name Fuel, and there is no
                                                   body ..."
```

The "wired" lines say nothing about the machine - an export without CalculiX
lists that as unavailable beside them. On `a85203d` the faces form does not merely
compile: it solves the tube part to exactly the field the body-keyed form gives.
And saving the engine page, the app's own way to state the boundary, does not
clear the refusal: it points at the connection file, which the app does not edit.

**Who reaches it.** Anybody who writes a meshfem connection for one body the way
the integration guide shows it, or shares one connection file between studies
and states each study's bodies in its entry - and every such file that compiled
yesterday. No shipped file does: every shipped boundary is keyed by body (my scan
of the 79 JSON files: 8 boundaries, all per body) and no shipped study overrides
its connection with other names - which is why the corpus measurement, 420 names
in 48 files, refused none. The measurement could not see either form.

**Why now.** C11 is M3c's highest-cost correction, and this is the rule refusing
documented, working input with the words "there is no body called that" - about a
face, or about a setting nothing reads. One stated key read two ways - the fault
6b keeps taking out.

**Fix direction.** Read what the engine reads: each setting once, where it is in
effect (the study's entry over the connection file - `EngineUse.setting` already
answers that), and a `boundary`'s keys as bodies only where it is per body - by
the same function the worker and the page use (`_boundary_for`'s test, every
value a dict holding neither `input` nor `region`), not a copy of it. The faces
form names its body through `where`, which the compile already holds to the
regions.

**Acceptance.** V1: all four forms wired on this tree as on `a85203d`; a per-body
boundary keyed by a repeated body's own name still refused pointing at its
instances; a test compiling ENGINE_INTEGRATIONS' example connection, and one with
a connection's `where` overridden by the study.

## B2 - `#` in a name somebody wrote is not refused (P2, blocking)

**Where.** `g4placement._instances` refuses `MARK` in the name of a body that
STATES a repeat; nothing refuses it in any other written name. `volumes()` hands
written entries through untouched, and the Add Volume dialog (and the page's
`_add_volume`) checks only that a name is not empty and not already written.

**Reproduction.** V2:

```
a repeat of Tube (3) and a plain body Tube#2   placed ['Tube#1', 'Tube#2', 'Tube#3', 'Tube#2']
                                                two bodies of one name: ['Tube#2']
a plain body A#1, no repeat anywhere            placed ['A#1']
the tube bank and a written Tube#2              9 regions, the region list 10 long; Tube#2's
                                                region now stands at (0, 0.3, 0) - the written
                                                body's place, not the instance's
  compiled                                      refused: "temperature in Tube#2 would be written
                                                by 'Conduction on a mesh ...' (engine_meshfem_per_step)
                                                and by 'Conduction on a mesh ...'
                                                (engine_meshfem_per_step). It has one writer; keep
                                                one of them."
the page's words to somebody who wants Tube#3   "... Write Tube#3 out as a body of its own to move it."
to move
the Add Volume dialog, driven, named Tube#3     saved a body named 'Tube#3'; then placed
                                                [..., 'Tube#3', ..., 'Tube#3']
```

**Who reaches it.** A person doing what the motion refusal tells them, in the
app, through its own dialog; and any file written by hand.

**Why now.** It is stated three times that it cannot happen: the plan ("A stated
body name that CONTAINS # is refused by name, so the separator can never be met
in a name a person wrote"), ROADMAP's 3c ("a stated name holding it is refused
(238 names in 77 files scanned, none)") and `instance_table`'s docstring ("a
stated name that holds it is refused, so no reader has to know what an instance
name is made of"). The scan found no such name; the refusal behind the claim
exists only for repeated bodies. With two bodies of one name, every map keyed
by name keeps one of them - V2's region already points at the other body - and
the compile catches it here only because one engine happens to write both, in
words that send a person after an engine.

**Fix direction.** Refuse `#` in every written body's name, by name, in the one
place every reader passes - `volumes()` before its no-rule return, or `names()`
and the dialog asking the same function - and let the motion refusal suggest a
name of the person's own ("write it out as a body of its own, under a name
without #").

**Acceptance.** V2: the written `Tube#2` refused by name at `volumes()` and at
compile, and the dialog refusing `Tube#3`; a test for each.

## B3 - a body's own balance among several is not the measure its record says it is (P2, not blocking)

**Where.** `g4native._solve_together`, each body's own account:
`energy_balance(put_in, [-through] + [-across], on_held)`, where `through` is
the ONE operator's reactions at the body's held faces (`operator.face_flows` of
the union, both bodies' elements) and `across` is the flow of each shared face
by the body's OWN elements' gradient (`solid.crossing`). The record reads it
one way: `check_cad_assembly` - "a balance that can fail ... it halves when the
mesh does, and it would not if the two bodies were solved wrongly" (and holds
the ratio of 2 mm to 1 mm between 1.5 and 3); ROADMAP's 3c on the plate - "not
a defect ... the heat crossing a bore crowds into the corner where the tube
leaves the plate - a corner the joined solid folds inward at". Coder asked me
to test that.

**Reproduction.** V9 and V10 - the consistent flow is K T of the body's own
linear tetrahedra at a face's nodes, which balances with its held nodes to
rounding by construction:

```
the plate, tubes' ends held apart              2 mm                1 mm
  Tube#2 published                             +0.436              +0.310      (ratio 1.41)
  across its bore: gradient / consistent       -7.06 / -13.68 W    -8.82 / -13.45 W
  the gradient's miss / within 0.5 h of        6.62 / 6.42 W       4.63 / 4.18 W
    the plate's faces
  at its held ends: the whole's / its own      +13.6824 / +13.6824 +13.4473 / +13.4474
  its own account done consistently            +1.1e-16            +0.0e+00

three bars (bar_part) in a row at their width, the end bars' bottoms held 400 / 300 K,
solved as one - both backends 5.0e-05 K apart, the whole's balance -9.6e-14 (g4fem)
  Bar#1 published                              +0.447              +0.333      (ratio 1.34)
  across its face: gradient / consistent       -5.65 / -6.28 W     -6.63 / -7.08 W
  at its held bottom: the whole's / its own    +10.2226 / +6.2780  +9.9348 / +7.0750
  its own account done consistently            +1.2e-16            +0.0e+00
```

The plate: **Coder's reason holds** - the tube's account of what crosses its bore
misses 6.62 W at 2 mm, 6.42 W of it within half an element of the edge where the
tube leaves the plate; the reactions at its held ends are its own; done
consistently it balances to 1e-16. (My published numbers are the check's own:
Plate +0.037, Tube#1 +0.038, Tube#2 +0.436, Tube#3 -0.099 at 2 mm, as
`check_tube_bank` prints them in my run.) The bars, whose joined solid is a plain box
with no inward fold: of Bar#1's 4.57 W mismatch, **3.94 W (86 %) is not the
gradient** - it is heat Bar#2's elements draw from the held nodes on the edge
where Bar#1's held bottom meets the shared face, which the one operator's
reaction credits to Bar#1's held face; the gradient's own miss is 0.63 W. Both
shrink as the mesh is refined, but slowly: halving the size takes off a factor
of 1.34 (bars) and 1.41 (plate), where a first-order measure would take off 2 -
measured at two sizes only; a factor near sqrt(2) is what an edge singularity's
h^(1/2) would give.

**Who reaches it.** Every body solved with a neighbour where a held face meets a
shared face or a shared face ends at a re-entrant edge - a tube leaving a plate, a
row of touching instances held at its ends, and stage 8's pipes in a core. A goal
or criterion on `energy_balance@<body>` there reads 0.3-0.45 for an answer that is
right (both backends, the whole exact), and the stage-6 check's own test of the
signal - the ratio between 1.5 and 3 - would call both right answers wrong (1.34,
1.41). No shipped file reaches it: the one assembly shipped, the wall, has no
singular edge on its shared face (its receiving slab +3.1e-03).

**Why now.** Gate's ruling made every balance meshfem publishes one function, and
M3c's record rules the plate's 0.44 "not a defect" on one cause. It is not a
defect of the fields; it is a number whose stated meaning does not hold where
stage 8 will stand, and whose size, in the bars, comes mostly from mixing two
accounts - the whole's reactions and one body's elements.

**Not a defect.** The fields (both backends, 5.0e-05 K), the whole's balance
(exact by construction, and it is), and the plate's explanation (measured above).

**Fix direction.** A decision for Gate rather than a patch, since the own account
is stage 6's: (a) take a body's held-face flows from its own elements - K T of
its own tetrahedra at its held nodes, as `on_held` already is its own - so the
account mixes no neighbour's elements and its only mismatch is the gradient's;
or (b) publish the consistent own account, exact by construction like the whole,
and give the gradient's disagreement a name of its own as what measures the mesh.
Either way the record says what the number is where a shared face meets a
singular edge, and that it closes far slower than first order there.

**Acceptance.** V10 on the bars: the published account equal to the chosen
definition's (for (a), Bar#1's would read (6.278 - 5.652) / 6.278 = 0.10 at
2 mm - the gradient's miss alone); the record naming both causes;
`check_cad_assembly`'s ratio test either kept to the cases it describes or said
to hold only there.

## B4 - A1, one reader left: a stated zero turn on a mother (P3, not blocking)

**Where.** `g4cad.placement`, the walk up the mother chain:
`if (by_name[mother].get("rotation") is not None or by_name[mother].get("instance_turn") is not None)`
- presence, not `g4placement.reading_of`.

**Reproduction.** V3 (a box inside a mother):

```
M's rotation              turned(M)   placement(C)
no rotation               False       placed, origin (0.02, 0, 0)
axis z, angle 0           False       CadError: C: its mother M is turned, and a body inside a turned one ...
axis [0,0,0], angle 0     False       CadError: the same
angle 0 alone             False       CadError: the same
axis z, angle 90          True        CadError: the same (right)
meshing C in M (axis 0, angle 0): MeshError: C: its mother M is turned ...
```

**Who reaches it.** A body inside a mother whose turn was stated and zeroed - the
volume dialog writes `{"axis": [0, 0, 0], "angle": 0}` when both boxes are
zeroed over a stated turn (review 7) - or a file. No shipped file carries a
stated zero anywhere (79 files scanned: one rotation, the placed wall's 90 degrees).

**Why now.** A1's resolution says both readers - `turned` and the matrix maker -
ask `reading_of`, so "the two cannot drift apart again"; the mother check is a
third reader and still asks the old question, so a body passes every reader that
refuses turns and is refused by the mesher for a turn nobody made. A1's fault,
one level up.

**Fix direction.** Ask `g4placement.turned(by_name[mother])` there.

**Acceptance.** V3 prints "placed" for the three stated-zero mothers and still
refuses the 90-degree one; a test beside `OneStatedKeyHasOneReading`.

## B5 - a rule's refusals do not say which body (P3, not blocking)

**Where.** `g4placement._counted`, `_three`, `_grid`, `_ring`, `_principal`,
`_list` raise without the body's name; only `_instances`' own check of the kind
names it.

**Reproduction.** V4 - a good rule on `Rod` and a bad one on `Pipe` in one geometry:

```
a ring with no axis        names Pipe: False | its repeat is a ring and states no axis, ...
a ring of radius 0         names Pipe: False | its repeat's radius is 0, ...
a ring of count 0          names Pipe: False | its repeat's count is 0, ...
a grid at a pitch of 0     names Pipe: False | its repeat places 3 bodies along x at a pitch of 0 ...
a grid of counts [3, 3]    names Pipe: False | its repeat's counts are [3, 3], ...
a list of no places        names Pipe: False | its repeat's places are [], ...
a kind nobody places       names Pipe: True  | Pipe: its repeat is a 'spiral', ...
```

The refusal surfaces from `study.spec()` - where the app opens a study - as a
`PlacementError`, so "its repeat" is all a person has to go on.

**Why now.** Gate's C13: "A ring whose count, radius or axis is zero or absent
is refused by name". The tests assert the words and not the name.

**Fix direction.** One place: `_instances` catches the rule readers'
`PlacementError` and says the body's name in front.

**Acceptance.** V4 prints "names Pipe: True" on every line; the ring tests assert
the name.

## B6 - the ceiling counts bodies nobody repeats only when somebody repeats (P3, not blocking)

**Where.** `g4placement.volumes`: `if not any(_rule(v) ...): return written`
comes before the count, and the count is of every body placed, written ones too.

**Reproduction.** V5:

```
60 bodies written, no rule            placed 60
the 60 and a rule placing 1           refused: this geometry places 61 bodies (R 1) and 49 is the
                                      most a study may place ...
48 written and a rule placing 2       refused: ... 50 bodies (R 2) ...
47 written and a rule placing 2       placed 49
```

**Who reaches it.** A study of many written bodies - a layered stack, a farm -
that adds a small repeat. Every shipped study is far under it (the most bodies in
one geometry is 6, study 11).

**Why now.** The refusal says "49 is the most a study may place", which is not
true of a study without a rule, and its own way out - "describe them as their
own bodies" - is unbounded. What the ceiling bounds should be one thing.

**Fix direction.** Decide which and say it: every body placed, rule or not (the
measurement - meshing, recording, the touch question for each - is per body
either way), or only the instances rules place; the words and the ROADMAP row
follow.

**Acceptance.** V5's four lines give one consistent answer.

## B7 - a connection's other per-body maps are outside the one rule (P3, not blocking)

**Where.** `Study.stated_bodies` reads an engine's `where` and `boundary`; a
meshfem connection also keys `edge_precedence` and `conductivity` by body.
`g4native._precedence_for` reads a map with `stated.get(region) or ()`;
`_conductivity_for` refuses a missing body at run time.

**Reproduction.** V6, the tube bank with both maps keyed by the description, `Tube`:

```
edge_precedence {'Tube': [...]}, asked for Tube#1:   ()      - no precedence, no word
conductivity {'Tube': 15}, asked for Tube#1:          "conductivity is stated by body and Tube#1
                                                      has none: Plate, Tube" - in the worker, at run
the one rule on the bank with both maps keyed 'Tube': nothing refused; the compile: wired
```

**Who reaches it.** A person who writes a per-body setting for the body they
wrote. `edge_precedence` decides which held face keeps an edge two held faces
share, so the held value on those edge nodes changes with no word.

**Why now.** C11: "every stated thing that points at a body ... is refused by
name pointing at the instances". Two things that point at a body are not in the
list.

**Fix direction.** Let the adapter say which of its settings are keyed by body
(a short declared list) and `stated_bodies` read them; or the adapter's own
`refuses`, which already reads `edge_precedence` against faces, refuse a key that
is not a placed body.

**Acceptance.** V6: both maps keyed `Tube` refused at compile, pointing at
`Tube#1 .. Tube#9`.

## B8 - the "describe it in words" door is closed to any geometry holding a repeat (P3, not blocking)

**Where.** `g4modeldraft._apply_operations` and `commit` check a proposal with
`g4gen._validate`, which C3 made refuse a repeat ("the Geant4 generator writes
each body once"); when it says anything, every operation is discarded.

**Reproduction.** V7, a geometry of `Plate` and `Cell`, with and without a
repeat on `Cell`:

```
no rule            an edit of Plate  : operations kept 1
Cell repeated 3    an edit of Plate  : operations kept 0
    Proposed geometry: Cell (grid) is repeated by a rule, and the Geant4 generator writes each
    body once, as a volume of its own. Write the bodies out ...
Cell repeated 3    an edit of Cell#2 : operations kept 0
    Dropped edit Cell_2: there is no such body.
```

**Who reaches it.** Anybody using that door on the tube bank or any study with a
repeat - for any change at all, in words about a generator they did not ask for.
(An instance named to it becomes `Cell_2`, since its safe-name rule turns `#`
into `_`, and is "no such body".)

**Why now.** C3's refusals were to sit in the readers that cannot honour a
repeat; this one reached a second caller of the same function.

**Fix direction.** Give the door a geometry check of its own concern - the
generator's checks without the generator's own refusal of a repeat - and let an
instance named to it be said to be one of its description's.

**Acceptance.** V7: the edit of `Plate` kept beside a repeated `Cell`; the edit
of `Cell#2` said to be one of `Cell`'s.

## B9 - Y1's resolution says what was not measured (P3, not blocking)

**Where.** `problems_stage6b_review6.md`, Y1's resolution, the bullet *Against
`2a82afb`*; `test_review_stage6b.test_a_state_the_catalogue_names_is_offered_renamed_not_lost`.

**What was measured** (mine, from my tint lists of the pre-X1 tree, `c7f28de`,
measured behaviour-neutral to `2a82afb`, and of `a85203d`): 10 (offer, body)
pairs differ; 8 of them existed before, and they are **four misfires closing** -
`n@Rod` (was `model.position@Rod`), `n@Vessel` (was
`model.creep_life_fraction@Vessel`), `a@Anode` and `a@Cathode` (were
`model.moles.Zirconia@...`), all now nothing - and **four the rename** - `n@Core`,
`n@Die`, `n@Avionics` no longer offered under `n`, and `neutron_power@Core` now
reading `model:Core:n` (one series, 289 samples, difference exactly 0); the other
2 are new pairs, `neutron_power@Die` and `@Avionics`, the gains.

**What the text says.** "8 (offer, body) pairs read something else. All 8 are
X1's misfires closing" - naming three, `n@Vessel` missing - and then "One of those
8 is not a misfire". And "the lost and the gained are asserted together in the
test", where the test asserts `_quantity_of("model:Core:n") == ("neutron_power",
"Core")` and that `C1` keeps its name: the mapping - the right thing to hold - not
the counts.

**Fix direction.** Four and four, each named; the test said to hold the mapping.

**Acceptance.** The bullet reads as the measurement.

## B10 - what does not grow with the count is the geometry's list, not the file (P3, not blocking)

**Where.** ROADMAP's 3c ("each with its own name, place, mesh record and answer,
and the file is the same size whatever the count"), HANDOFF ("and the file does
not grow with the count"); the test behind it, `test_the_file_does_not_grow_with_the_count`,
measures the geometry's volume list.

**Reproduction.** `tube_bank_study.json` (19,576 bytes): one volume, `Tube`, with
its rule - and the model's `regions` keyed `Tube#1` .. `Tube#9` (the matter), the
engine's `boundary` keyed by the nine, nine answers of 200 W, ten goals. And a
repeat added to a body that has matter (the tube part's study, `Tube` in 316
steel): regions synced, `{'Tube#1': None, 'Tube#2': None}` - the description's
region goes, each instance's is new and empty. The compile then refuses the
stale settings keyed `Tube` pointing at the instances, so nothing is silent.

**Why now.** What a person writes for N instances is N of each; stage 8's ring of
8 to 12 will be 8 to 12 regions of matter and pairs, and the hand-over names only
"every instance to X" for interfaces.

**Fix direction.** Say it as it is: the geometry's list does not grow; matter,
held values, answers and goals are stated per instance, as the bank does. Whether
matter or a held pair may be stated once for all instances is stage 8's, beside
the interface forms already handed over.

**Acceptance.** The two sentences say which list.

---

## Milestone 3, round 2 - review 7's A1-A3, measured on this commit

My own probes, `tests/repro_stage6b_review7.py` Z1-Z7, unchanged (the committed
copy is byte for byte mine), run on my export of `54388b6`:

- **A1 holds, but for B4.** Every spelling gets one verdict from both readers:
  no key, axis z at 0, axis [0, 0, 0] at 0, and an angle of 0 alone - not turned,
  and the identity; axis z at 90 - a turn; [0, 0, 0] at 90, `'none'` and an angle
  as a string - turned to `turned`, refused by `placement` saying what is wrong.
  On the meshing path the four zero spellings mesh the slab at z = 3 cm to 305
  nodes each, the record saying "its origin at (0, 0, 0.03) m" and no turn. What
  my round-1 note asked of A1: **no shipped file carries a stated zero** (79 JSON
  files scanned: one `rotation`, the placed wall's 90 degrees); **a non-zero angle
  about a bad axis is still refused by both** - turned to `turned`, "turns about
  nothing" to `placement`; and **`NOT_THE_APP` is empty** (below). The mother
  check is the one reader A1's resolution did not reach (B4).
- **A2 holds.** The scan walks 96 files - every `.py` and `.pyw` at the top of
  the tree, the scenarios and the makers - and no production file is outside it;
  `NOT_THE_APP` is empty, so there is no exclusion to reason about.
- **A3 holds.** Face to face: "(0 m apart, within 1e-07 m, across a face of 400
  mm2)", and it asks for that face; edge to edge and corner to corner: "(... along
  a line or at a point: no face)" and only "move one apart"; a gap of 1e-8 m: the
  face (OpenCASCADE's confusion distance makes it one); 1e-6 m: meshed alone;
  overlapping: "(they overlap: the fragment makes 3 solids of the two)". The
  tangent tubes of M3c's case (b) get the line-or-point words too.
- **Z4-Z7 print what round 1 printed**: the placed mesh at 10 m, 1000 m, 89.999
  and 1e-6 degrees (960 nodes every time, every node R x + t to 0 or 3.5e-18 m,
  the deficit to 9.1e-13 at a kilometre); the lineage cases, the 1 um sliver
  refused by the quality floor (0.0005895); study 28's transport refusals, and a
  stated zero wired; the dialog keeping what it does not edit.
- The two record lines I asked for are in ROADMAP's 3b paragraph (exact at metres,
  1e-13 at a kilometre; the sliver refused first by the quality floor).

So milestone 3's round 2 holds, with B4 as the one thing left of A1.

## Y1, verified - the named extra; milestone 2 closes

Verified before the 23 September clear, on my own clean export of `a85203d`,
base Python, nothing in the tree; kept in `C:\dev\reviewer_stage6b\keep\Y1_VERIFIED.md`
and set down here as it stands:

- **The fix alone** (`1b2ad85`'s tint lists against `a85203d`'s, my own Y1 on
  both): studies that lost an offer **0 of 27**; gained **25**; (offer, body) pairs
  that now read something else **0**.
- **Against the pre-X1 baseline** (`c7f28de`, which I measured behaviour-neutral
  to `2a82afb`): **27 of 27 studies' tint lists are the pre-X1 lists with `n` read
  as `neutron_power`** - Gate's acceptance line. 3 studies lose the offer `n` (01,
  15, 19), 2 gain `neutron_power` (15, 19; 01 already offered it from its port), 8
  (offer, body) pairs move.
- **The 8 moved pairs, each accounted for:** four are X1's misfires closing -
  `n@Rod` was `model.position@Rod`, `n@Vessel` was
  `model.creep_life_fraction@Vessel`, `a@Anode` and `a@Cathode` were
  `model.moles.Zirconia@...`, all now nothing; four are the rename (`n@Core`,
  `n@Die`, `n@Avionics` no longer answer under `n`, and `neutron_power@Core` now
  reads `model:Core:n`).
- **The rename moves no number, measured not assumed:** `model.neutron_power@Core`
  and `model:Core:n` are 289 samples each, largest difference **exactly 0** - one
  series under two recorded names.
- **X1 still holds with it** (my W1/W4 on `a85203d`): the page and the study types
  pick differently in **0 of 12,635** pairs, **0 of 105** goal bodies, and no body is
  coloured by another quantity's signal in 01 or 07; 01 offers 23 quantities again
  (14 after X1's mend, 24 before) and 07 offers 17.
- **Coder's own correction, checked:** of the 30 tier checks only
  `tests/check_coupled_study.py` imports `g4interview`, and none imports `app` - so
  "no check in the tier reads it" was wrong, and the grep is the right reason.

Re-counted from the kept tint lists for this report: 10 pairs differ, the 8 that
existed before as above and the 2 new offers; the wording Gate asked of the
resolution is in, and one sentence of it does not match these counts (B9, P3).
**Milestone 2 closes with this report** - on Gate's placement, no third round.

---

## M3c - what holds, measured

**The rule and its instances.** Read against Gate's clauses: a body with no rule
passes through by identity; the description does not appear, its instances do,
each a derived entry with its own name and `pos` (in the body's own `pos_unit`)
and no `repeat`; `instance_table` is the only way back, and nothing parses a name.
The ring's four clauses are written in `_ring`'s docstring and each has a test;
I checked the arithmetic for all three axes and a negative one - the zero radius
is +x about z, +y about x, +z about y, each turned the right-handed way, and a
negative axis goes the other way round, the facing turn composed as R_rule @
R_body (Q1). A repeated mother is refused (Q2).

**C16, one mesh, through the app** (V8, the tube bank opened, compiled and run on
my solver export): every instance's nodes are Tube#1's own-frame nodes under its
own (R, t) to **1.4e-17 m**, nine instances of 6,257 nodes and the same cells;
the nine `mesh_deficit`s **+0.000029358**, all equal; the path said **once**,
"Tube: meshed once, and that mesh moved to each of the 9 places its rule gives".
The unit test counts one `generate` call for nine and holds each instance's nodes
to 1e-15 m, which also holds the undo: every instance after the first is moved
from a mesh the previous undo gave back.

**C14 past the mesher** (V9): three bars at their own width, their two faces
found by OpenCASCADE (`Bar#1|Bar#2`, `Bar#2|Bar#3`), held at the two end bars'
bottoms, **solved as one under both backends, 5.0e-05 K apart node by node**, the
whole's balance -9.6e-14 (g4fem) and 1.4e-06 (CalculiX), mean temperatures
362.92 / 350.00 / 337.13 K - so the flagship's shape, instances touching
instances, does solve, not only mesh. **The tangent tubes (case b):** OpenCASCADE
puts them 3.7e-18 m apart, its fragment gives them no face in common, and
`what_they_share` says ("line or point", 0.0); refused in A3's words. (The
test's extra `occ.intersect` volume sums over an empty list - OCC returns
nothing for tangent solids, or for their two cylindrical faces - so that line
asserts nothing; the fragment's answer is the evidence.)

**The 3b defects mended.** `mesh_together` on three bars placed from one
one-solid file, touching: on `a85203d`, "not one file's one solid twice"; on
`54388b6`, meshed as one - the defect and its mend, measured. Two bodies in one
space: the test (read).

**C1, C4, K1** (the tier's `tube_bank`, below): the file states the nine pairs
under the nine names, all distinct, equal to the maker's rule for their places;
swapping two tubes' fields is refused; a copy with two tubes' pairs exchanged
meets the pairs under their names, not the rule's. The plate is a part
(`holed_plate.step`), so 3b's "one of the app's own shapes with a part" stays
refused and ROADMAP's 3b paragraph now names it and hands it to stage 8 (C15).

**Gate's balance ruling**, re-measured by the worker's own function on both
commits (a slab 40 x 40 x 10 mm, 4 mm, g4fem):

```
                                        a85203d                   54388b6
0 W, both faces held                    -1.0                      -2.250051996573648e-15
50 W, one face held                     -8.952838470577182e-15    -8.952838470577182e-15
50 W, and heat in at the other face     -6.9633188104489336e-15   -1.441803584217753e-15
```

A lone body heat runs through no longer publishes noise over noise; a source
with flows out only keeps its number to the last digit; heat in at a held face
is counted as flow and scales it. The whole's line uses the same function. What
it does not settle is B3.

**The counts this milestone changes, re-derived.** My U4 on this export: 10,679
goals a person could add, the resolver brings a PID in **246** (123 on
`position`, 123 on `position_demand`) - 228 before, the bank's nine bodies
bringing eighteen; every one asks for its setpoint.

**Nothing held moved** - my own runs on the exports (see Limits for what each
ran under):
- **the solver tier, 31 of 31 passed, 0 skipped** (`tests/run_engines.py` on my
  export with the solvers, 21:08-22:16, light probes running beside it - so its
  times are ratios): `tube_bank` new and passing through the runner's entry as
  committed; against my own full tier of `a9447d7` (M2), 29 rows the same in
  status and summary, and `openmc_profile` reading "0 W" where it read "1.78e-15
  W" - the re-celling residual HANDOFF already names, below 1e-12 W either way;
- `tests/run_all.py`: **63 of 64 groups**, `repeat` and `placement` among them;
  `backend_connections` fails the two tests that need `.venv-engines`, as on every
  export;
- `tests/reopen_sweep.py --enforce`: **HELD, 0 of 822** checks not `same`, the
  bank in the corpus; `--selftest`: **SELF-TEST PASSED, 43 caught**, "repeat
  dropped" (`/model/geometry/volumes[0]/repeat: removed`) and "repeat expanded"
  (`/model/geometry/volumes: 1 items -> 9`) among them, 4 that stay the same;
- `scenarios/export_studies.py` on a second export: the 28 study files byte for
  byte; `make_cad_parts.py` and `make_studies.py`: the whole `examples/` directory
  byte for byte, `bar_part.step`, `holed_plate.step` and the bank's study among it
  (the maker's own compile check prints FAIL for the seven meshfem studies on a
  scratch export with no solver Python - six of them the same on `a85203d`'s -
  the machine);
- the study snapshot against `a85203d`: **27 of 28 identical** in every final
  number, field, sample count and step count, no LOST, NEW or NaN line; study 28
  runs on neither scratch export (the solver Python), so I ran it on my two
  solver exports: the same 11 signals and 4 fields, every number within
  **1.2e-15** relative (k 1.1761473488921945 -> 1.176147348892194, the Fuel's
  temperature 1020.8337178608585 -> ...583) - OpenMC's run-to-run spread, as
  Coder's 9.2e-15 - and its Fuel balance 1.1e-16 -> 2.3e-16, rounding both, the
  other way round from Coder's pair, which is the point: it is spread, not the
  definition; `mesh_deficit@Fuel` there in both;
- `tests/domain_snapshot.py`: **21 of 21 identical**, largest relative difference
  0;
- **the balance lines** - the five meshfem checks and `check_tube_bank` in full
  on both commits: exactly Coder's three movers, changed by the definition -
  `cad_part`'s tube 1.1e-15 -> 3.3e-16 and 2.3e-15 -> 2.5e-15, `cad_assembly`'s
  Lower +3.2e-03 -> +3.1e-03 - and every other balance line the same to the digit
  (the backend's own 8.9e-15, `fem_study`'s 1.1e-16, Upper's +0.1143 at 2 mm and
  +0.0573 at 1 mm, ratio 1.99, the whole's 6.75e-15).

**`check_tube_bank`, in full on my export:** the nine pairs from 500/400 K to
620/386 K; every node of each tube within **1.54 %** of its span of its closed
form at 1.2 mm, each tube's balance within 2.2e-15; one mesh, 6,257 nodes, the
deficit +0.000029 in every tube, spread 0; swapped fields refused (120 % and 51 %
of the spans off); the exchanged pairs met under their names (within 1.54 %) and
not the rule's (120 %, 51 %); CalculiX on the same nine meshes to 5.0e-05 K,
its reactions balancing each tube to 1.4e-08; the plate - three Cylinder faces
of 628.3185 mm2 (2 pi r h = 628.3185), one face on both bodies at 226, 228 and
231 places, three distinct; held on one line the field on it to 2.1e-02 K of an
80 K span (2.6e-4), each bore under 7e-05 of its tube's flow, the whole 9e-15,
CalculiX 5.0e-05 K; ends held apart, the whole 4e-14 and CalculiX 5.0e-05 K.

## Observations - not defects

- **A face named on the description is refused on every instance where it is
  wholly shared** (V9, the first half: `low_x`/`high_x` named, "Bar#1: the face
  named 'high_x' is, all of it, the face it shares with Bar#2") - even where
  nothing is held on it for that instance. So a row of touching instances cannot
  hold its two ends by one name; a face no neighbour touches can (V9's second
  half). Ruling 3's rule, read per instance. Worth a line in the hand-over:
  stage 8's ring will want to name faces some instances share.
- **C18 - two things of ours beside the offsets.** `meshed_family` undoes each
  move with R^T and -R^T t in NumPy, where G5(3) named SciPy's `Rotation.inv()`;
  and `placement` composes the two turns with NumPy's `@`. Exact to rounding
  for a rotation, and no numerics of the kind the tripwire is about - for Gate's
  audit to read, since C18 says "nothing else of ours".
- **The ceiling's reason cites 49 and 100 tubes** (7 x 7, 10 x 10) beside study
  28, where Q4 named 3 x 3 and 10 x 10; the 49 is the one the ceiling stands on,
  and the 3 x 3 is in `MOST`'s docstring and the ROADMAP row. **Measured again
  here** (V11, nothing else of mine running, my own timing): 9 tubes run in
  10.4 s, 49 in 87.5 s with the app at a 931 MB peak, study 28 in 103.2 s (15.1 s
  to compile beside it) - Coder's 9.9, 84.3 s, 925 MB and 99.9 s, within 4 %. So
  49 does sit inside study 28's own time, and the number stands on a measurement
  that reproduces. (64 and 100 tubes I did not run.)
- **`run_engines`' `tube_bank` requirement asks a different connection** (the
  tube part's), because a connection is asked alone and the bank's pairs are the
  study's; the comment says so. A proxy, and honest.
- **A repeat is written in a file, not in the app**: the page shows the
  instances and edits the description, and has no control for the rule; a study
  whose rule cannot be read does not open ("Open study" says why) and is mended
  by hand. Not claimed otherwise; one line in "does not do" would say it.

## Limits

- **Ran on clean exports, base Python:** `run_all`, the study and domain
  snapshots against `a85203d`, the exporter and both makers, the reopen sweep and
  its self-test, my review-7 probes Z1-Z7, U4 (the PID count), and V1-V7. Study 28
  and `backend_connections`' two tests need `.venv-engines` and fail on every
  export - the machine, as before.
- **Ran on my exports outside the repo, with the solvers:** the full solver tier
  (`tests/run_engines.py`); the five meshfem checks and `check_tube_bank` on both
  commits in full, for the balance lines; V1's run on `a85203d`, V8-V11.
- **Read, not probed:** the ring's composition test against SciPy's product (Q1);
  the repeated mother both ways (Q2); the C3 test per reader (the Geant4 generator,
  the Geant4 transport run, OpenMC's connection, DAGMC's surface script); the page
  (C12) - its pick paths read, and Coder's tests that drive it ran in my
  `run_all`, but no drive of mine beyond the Add Volume dialog (V2); the
  two-in-one-space refusal; "fails with the old routing planted" for the bars test,
  where I measured the parent's refusal directly instead.
- **Not re-derived:** Coder's ceiling measurements at 64 and 100 tubes and the
  memory figures (I measured 9 and 49 against study 28, V11); the discretisation
  error of the bank at 2.4 and 0.8 mm (I have the tier's 1.2 mm); the OpenMC-coupled
  checks' full outputs (their summaries only, as Coder).
- **B3's probe** is mine and computes the consistent flow with its own
  element-by-element K T - a measurement, not app code; it agrees with the
  published reactions where they are the body's own (the tubes' ends, to 1e-4 W).

---

## Resolution (Coder, 24 September 2026)

B1 and B2 were blocking; all ten are resolved in this commit, on `54388b6` -
B3 and B6 on Gate's word, since both were his to decide
(`stage6b_measurements/GATE_REVIEW8_ANSWER.md` holds his two messages whole),
and with them C18 from your observations, which Gate asked to be done here.
Each is named separately in the READY. Your two files land with this commit,
as the brief says.

**B1 - resolved: an engine's setting is read as the engine reads it.**
Each setting once, where it is in effect, in the form the bridge that will run
reads it - three pieces, none of them a copy:
- *Where it is in effect.* `g4study.EngineUse.bodies_named` asks
  `EngineUse.setting` for each setting - the study's entry over the connection
  file, as the bridge's own `options()` merges them - so a connection setting
  the study overrides names nothing.
- *Which bridge.* `g4engine.adapter_class(engine, params)` is the one order the
  compiler makes an adapter in (Geant4's own; a table, a command or a formula
  standing in for an engine; then the native bridge), and
  `g4compile._adapter_for` asks it too - so a table standing in for meshfem,
  which reads a table, has no `boundary` read as bodies for it.
- *The form.* Every bridge declares the settings it reads by a body's name,
  and how (`Adapter.BY_BODY`): every bridge's `where`; meshfem's `boundary`
  only where it is kept by body - by `g4native.boundary_by_body`, now the one
  test every reader of the key asks (the worker's `_boundary_for`, the
  connection's `check` through `_stated_edges_agree`, the engine page's
  `_by_body`, the carry of a renamed face in `g4spatialpage`, and the name
  rule), where there had been four copies of it - and the per-body maps of B7.
  A test reads the production files for any copy of the test's literal: one,
  in `boundary_by_body`.
The faces form names its body through `where`, which the compile already
holds to the regions. V1: all four of your forms wired and the wall over a
connection written for Fuel wired; the faces form solves the tube part to
exactly the body-keyed form's field, 6,257 nodes, largest difference 0.0e+00 K;
a per-body boundary keyed by `Tube` on the bank still refused pointing at
`Tube#1, Tube#2, Tube#3 .. Tube#9`. Over the corpus: 474 names in the 49 files,
none refused (420 in 48 before the bank and before the engines were read so);
no shipped study overrides a connection's per-body names. It costs 0.12 ms a
call where it cost 0.05: it reads the connection file for each setting it
asks. Gate's lesson on this one is in NOTES and the briefing: the 420-name
scan read the files with the rule's own reader, so it could not see what that
reader misread - a scan must read its input as the input's consumer does.
Tests, failing on `54388b6`: `AnEngineSettingIsReadAsTheEngineReadsIt` in
`tests/test_repeat.py` - the guide's example connection compiled, the tube
part's faces form, the engine page's entry over the faces form, the
overridden `where` and `boundary` (the wall over Fuel's connection), the table
standing in, the one test's single copy, a mixed map in one wording, and the
repeated body's own name still refused.

**B2 - resolved: a name written with `#` is refused, rule or none.**
`g4placement.refuse_a_written_name` is the one wording, and `_written` asks it
of every body written before anything is placed - the one place `volumes()`,
`names()` and `instance_table()` all pass, before `volumes()`' no-rule return.
The written `Tube#2` beside a repeated `Tube` is refused by name ("Tube#2: a
body's name may not hold '#' - it is what separates a repeated body's instance
from its number (Tube#1), and only a rule writes it. Name it without #."), and
so is `A#1` with no rule anywhere. At compile the name rule returns a
geometry's refusal in its own words (`g4study.names_refused`, raised as
`NeedsInput`, the user's to correct), the Geant4 generator's check says it
rather than raising, and the Geant4 builder's drawing says it where it would
have drawn (it had no guard, for a rule nobody can read either). The two
dialogs that write a name as typed ask the same function before they write -
the volume dialog (Add and Edit) and the layered-shape dialog, for every name
its prefix makes; the part, mesh and combine imports and the words door make a
name safe, `#` to `_`. The motion refusal now says "To move one, write it out
as a body of its own, under a name without #." One test of Gate's changed with
it, and says so: stage 6's K2 test put every printable character into a body's
name, `#` among them - `#` is now the one a body's name may not hold, asserted
there, and still any face's and interface's. Tests, failing on `54388b6`:
`ANameWrittenWithTheMarkIsRefused` - `volumes`, `names` and `instance_table`
each refusing the written `Tube#2`; `A#1` alone; the compile; the generator;
the builder's drawing; the motion words; the volume dialog driven with
`Tube#3` (refused, then `Tube_3` saved); the layered dialog with the prefix
`Shell#`.

**B3 - resolved on Gate's decision, (a).** A body's own account among several
is counted by its own elements alone: what it puts in; what leaves its held
faces, K T of its own tetrahedra at their nodes - the one operator with every
other body's conductivity taken out, on whichever backend's field; and what
crosses each face it shares, by its own elements' gradient, as before. A held
node that lies on a face the body shares is that face's: the gradient's flow
is taken over every node of the shared face, the edge where a held face meets
it among them, so the held face leaves those nodes out
(`g4fem.Operator.face_flows(..., leave_out=)`, empty = unchanged) and the
account's one mismatch is the gradient's. My first build counted the edge
nodes with the held face and gave Bar#1 0.238, not your 0.0997 - the edge
belongs to the face whose flow is taken over it. The whole's account is
unchanged, the one operator's reactions, exact by construction.
Measured, 54388b6 against this commit (`probe/m3c_r2_b3.py`, your V9/V10 set
up from your own file):

```
                                  2 mm                 1 mm
three bars   Bar#1                +0.4471 -> +0.0997   +0.3331 -> +0.0635
             Bar#2 (no held face) -0.0136    same      -0.0127    same
             Bar#3                -0.4488 -> -0.1023   -0.3291 -> -0.0618
             Bar#1's held bottom  6.278 W by its own elements (the whole's 10.223)
the plate,   Plate / Tube#1 / Tube#2 / Tube#3: the same to six digits, held
ends apart   flows too (+0.0373 +0.0383 +0.4363 -0.0987 at 2 mm; +0.0481
             +0.0158 +0.3103 -0.0691 at 1 mm)
the wall     Lower and Upper the same to the last digit, g4fem and CalculiX,
             2 and 1 mm (Upper 0.11429190022995125 at 2 mm, both commits)
the whole    the same in every case (-9.63e-14 bars, 4.49e-14 plate at 2 mm)
```

Bar#1 is your gradient's miss alone, (6.278 - 5.652) / 6.278, as Gate's
condition asked; its held bottom's 6.27804 W and its gradient's 5.65233 W are
your consistent and gradient columns. The record now says what the number is
and names both causes as you measured them (ROADMAP 3c, the plate paragraph;
ENGINE_INTEGRATIONS, "A body's own account among several"; the docstrings of
`_solve_together`, `check_tube_bank` and `check_cad_assembly`). Measured at
two sizes only, it closes far slower than the mesh size where a shared face
meets a held face or ends at a re-entrant edge - but not by one exponent: 1.57
and 1.66 per halving for the end bars, 1.07 for the middle bar (both its
shared faces end at such an edge), 2.4, 1.41 and 1.43 for the tubes, and the
plate's own account grew between the two sizes (0.037 then 0.048) - measured,
with no cause found for it and none claimed; the wall, with no such edge,
1.99. The record says those numbers rather than "as h^(1/2)" (Gate: numbers,
not an exponent).
`check_cad_assembly`'s ratio test is said, in its docstring and at the
assertion, to hold for that wall only. Tests, failing on `54388b6`:
`ABodysOwnAccountIsByItsOwnElements` - Bar#1's held flow counted again from
Bar#1's own mesh alone and nothing else (so zeroing the others' conductivity
is exactly "its own elements"), and differing from the whole's by the edge;
the published account equal to the gradient's miss alone, 0.0997 at 2 mm; the
whole still exact; both backends alike (CalculiX within 1e-4 of g4fem).

**B4 - resolved: the mother walk asks `turned`.** `g4cad.placement` asks
`g4placement.turned(by_name[mother])`, the reading every other reader asks.
V3: the three stated-zero mothers place their child at (0.02, 0, 0), the
90-degree one is still refused, and C in the mother `{'axis': [0, 0, 0],
'angle': 0}` meshes, 337 nodes. Test, failing on `54388b6`:
`AStatedZeroOnAMotherIsNoTurn`.

**B5 - resolved: every refusal of a rule names its body.** `_instances` says
the body's name in front of whatever a rule's reader refuses, once, for all of
them; a list's place says which place ("its repeat's place 2's pos is [1]").
V4 prints "names Pipe: True" on all seven lines. Test, failing on `54388b6`:
`ARuleSaysWhichBodyWroteIt` - your seven rules and a list place with no pos
beside a good rule, each refusal starting "Pipe: its repeat" and naming Pipe
once.

**B6 - resolved on Gate's placement: the ceiling bounds what rules place.** 60
written bodies place as they always did; the 60 and a rule placing 1 place
61; a rule placing 50 is refused whatever else is written: "this geometry's
rules place 50 bodies (R 50), and 49 is the most the rules of one study may
place ... Place fewer." It never offers writing the instances out. `MOST`'s
docstring, ROADMAP's row and HANDOFF say which count it is. V5: 60, 61, 50 and
49 placed. Test, failing on `54388b6`:
`test_the_ceiling_bounds_what_rules_place_and_only_that`, and the three ceiling
tests reworded to "rules place".

**B7 - resolved with B1: every map a bridge reads by body is declared on the
bridge and held to the one rule.** Listed from the engines' own readers, as
Gate asked: meshfem's worker reads `boundary` (`_boundary_for`),
`edge_precedence` (`_precedence_for`) and `conductivity` (`_conductivity_for`)
by body; OpenMC's reads `regions[body]`; CALPHAD's `regions[name]`; a CalculiX
or OpenFOAM reference case's `outputs[quantity][body]` and `origin[body]` -
each declared on its bridge, beside `where`. A test scans `g4native`'s readers
for every setting read by a body's name and holds what it finds to the
declarations - it finds exactly those six, and a planted read (a setting
indexed by the region, and one held in a name then looked up by the body) is
found. V6: both maps keyed `Tube` on the bank refused at compile, "the engine
engine:meshfem:per_step (its study entry's edge_precedence) and the engine
engine:meshfem:per_step (its study entry's conductivity) name Tube, which a
rule repeats 9 times ... Tube#1, Tube#2, Tube#3 .. Tube#9". Tests, failing on
`54388b6`: `EveryMapAnEngineKeysByBodyIsHeldToTheOneRule` - the bank's two
maps; what each bridge declares; the reader scan and its planted read; a
stranger in OpenMC's `regions`, a reference case's `origin` and `outputs`, and
meshfem's `conductivity`, each refused; one statement for every body naming
none. Over the corpus every map a shipped engine keys by body names a placed
body.

**B8 - resolved: the generator's refusals belong to its write.**
`g4gen._validate(config, writes=False)` leaves out the generator's own three -
a repeat, a turn, and a shape it has no solid for (a CAD part) - and
`g4modeldraft` asks that, on the draft and again on commit. The same fault had
closed the door on the other two as well: an edit of a plain body beside a
turned body, or beside a CAD part, was discarded on `54388b6` too (measured),
and is kept now. An instance, or a description, named to the door is said to
be what it is, before the name is made safe: "Dropped edit Cell#2: it is one
of the 3 bodies Cell's rule places, and this door changes a body written once.
Change Cell, which places them all, on the Geometry page, which keeps the
rule." A new body may not take a description's name, nor may a rename. V7:
the edit of Plate kept beside the repeated Cell; the edit of Cell#2 said to be
one of Cell's. Test, failing on `54388b6`: `TheDoorInWordsIsNotTheGenerator`.

**B9 - resolved: the bullet reads as the measurement, and a test holds each
pair.** Y1's resolution in `problems_stage6b_review6.md` says what was counted
- measured again from my own tint lists (`stage6b_measurements/y1/
tints_2a82afb.json` against `tints_tree_y1.json`), which give your ten: four
misfires closing (`n@Rod`, `n@Vessel`, `a@Anode`, `a@Cathode`), four the rename
(`n@Core`, `n@Die`, `n@Avionics`, and `neutron_power@Core` reading
`model:Core:n`, the same series) and two new pairs. And, as Gate asked, a test
asserts the counts it is said to: `test_the_ten_pairs_y1_counted_read_as_they_
were_counted` holds each of the ten as it reads today on the recorded names
each study records - the four read nothing, the three studies offer
`neutron_power` and not `n`, 01's `neutron_power@Core` reads `model:Core:n`,
and the two gains read their bodies' `n`; the rename test holds the mapping,
and says so.

**B10 - resolved: the words say which list, and an instance takes its
description's matter.** (i) ROADMAP's 3c and HANDOFF: what does not grow with
the count is the geometry's volume list; the tube bank's file states its
matter, held pairs, answers and goals once per instance. The test is renamed
for what it measures, `test_the_geometrys_list_does_not_grow_with_the_count`.
(ii) Gate's placement: an instance takes its description's stated matter
unless the file states it for the instance by name - reading the
description's own words, not assuming. The principle, Gate's in approving
the list, is written beside it: what describes the matter inherits, what is
done to a body never does. `g4regions.INHERITED` - `mixture`, `temperature`,
`chemistry`, `damage`, `displacement_energy`, `cascade_efficiency`,
`defect_kinetics`, `sink_strength`: what fills it, the state it starts in,
which of its own processes run and the parameters of its matter they read -
and a statement for the instance by name wins, whole. `g4regions.
NOT_INHERITED` - `name`, `fixed_temperature`, `motions`, `notes`: its own
name, what is done to it (a held value, C4; a motion, C12) and the notes about
that one body. A description's entry that states a held temperature or a
motion is refused by the name rule rather than dropped ("the model's settings
(a held temperature, which no body a rule places takes from it) names Cell
..."), and a description's entry of matter alone is no stray name to it. A
load, an answer or a goal is keyed by a body's name and never reaches an
instance from its description. A repeat put on a body that has matter now
leaves every instance with it (it had left each with none). The app saves
each instance's matter under its own name. And Gate's guard: every key a
region entry holds is in one list or the other - the 128 region entries of the
49 shipped files hold exactly those twelve, and `Region.to_dict` writes no
other - so a new key cannot fall through either way silently; a planted key in
neither is caught. Tests, failing on `54388b6`:
`AnInstanceTakesItsDescriptionsMatter` - the matter taken and a per-instance
statement winning; the held temperature and the motion never taken, and
refused; the description's matter no stray name; a repeat put on a body with
matter; saved per instance and read back the same; every region key in one
list or the other, and a planted one caught.

**C18 - done on Gate's word: both turn operations are SciPy's.**
`g4cad.placement` composes the body's turn and its rule's as two `Rotation`s
(`(rule * body).as_matrix()`; `_turn` returns the rotation), and
`meshed_family` undoes each instance's move with `Rotation.inv()`. Against the
NumPy route (`probe/m3c_r2_c18.py`, 4,900 pairs of turns, 7 axes by 10 angles
each way): composition 6.7e-16 at most in a matrix entry, the undo 5.6e-16, a
node moved and moved back 2.3e-13 m apart at 1 km out; the identity is exact,
so the tube bank, turned by nothing, is unmoved. Tests unchanged, and pass.

**Your observations.** The hand-over now names the face named on the
description and wholly shared on some instances (Ruling 3 read per instance;
a row of touching instances cannot hold its two ends by one name) as stage 8's
ring's question; "a repeat is written in a file, not in the app" is in "does
not do", with the words door's answer beside it. The ceiling's reason and the
runner's proxy entry are unchanged.

Your probes (`tests/repro_stage6b_review8.py`, unchanged), on the scratch this
resolution was built in, whose code is what the commit carries
(`stage6b_measurements/m3c_r2/out/v1_v10_after.txt`):
- V1: every form wired - the guide's example, the same kept by body, the tube
  part's faces, the engine page's entry over the faces form, the wall over
  Fuel's connection; both ways on g4fem, 6,257 nodes, largest difference 0.0 K.
- V2: the written `Tube#2` beside the repeated `Tube`, and `A#1` alone,
  refused by name at `volumes()`; the bank with a written `Tube#2` now raises
  that refusal where it syncs its regions, so the rest of V2 stops there - its
  motion words and dialog are in the tests above.
- V3: the three stated-zero mothers place their child, the 90-degree one is
  refused, the child of `{'axis': [0,0,0], 'angle': 0}` meshes (337 nodes).
- V4: "names Pipe: True" on all seven lines.
- V5: 60, 61, 50 and 49 placed.
- V6: both maps keyed `Tube` refused at compile, pointing at the instances.
- V7: the edit of Plate kept beside the repeated Cell; the edit of Cell#2 said
  to be one of the 3 bodies Cell's rule places.
- V8: as before - every instance's nodes Tube#1's under its own (R, t) to
  1.4e-17 m, nine equal deficits, the path said once.
- V9: the row's two ends named on the description still refused by Ruling 3
  per instance (the hand-over line); the bottoms held, both backends 5.0e-05 K
  apart node by node, own accounts Bar#1 +0.10, Bar#2 -0.014, Bar#3 -0.10 on
  both, the whole -9.6e-14 (g4fem) and 1.4e-06 (CalculiX).
- V10: the note's held flow - your "whole's reactions" column, which reads it
  - is now its own elements' and equals your consistent one: Bar#1 +6.278 W
  against +6.2780, Tube#2 +13.6824 against +13.6824; the published accounts
  Bar#1 +0.100 and +0.064, Tube#2 +0.436 and +0.310 at 2 and 1 mm; done
  consistently every account still closes to 1e-16.

What was measured on the tree before the commit: (`stage6b_measurements/m3c_r2/hl/hardline.txt`): `test_repeat` 146,
`test_placement` 34, `test_cad_gui` 46, `test_review_stage6b` 39 and
`test_fem_backend` 58, all passing; your V1-V7 on the tree as above; the 28
studies as `54388b6` left them but study 28's last bits - k 2.0e-14
relative, its fields to 1.3e-15, its Fuel balance 1.1e-16 -> 2.3e-16 and a
transfer balance crossing zero at 1.1e-16: OpenMC's spread, on a path this
commit does not change (study 28's Fuel is one body, unturned and
unrepeated) - with no NaN, and the ff9a0fd baseline's one new signal still
`mesh_deficit@Fuel`; the 21 domain cases identical; the 28 study files byte
for byte; the 51 engine-example files and the 8 CAD parts made again byte
for byte; `run_all` 64 of 64; the sweep 0 of 822 not same; its self-test 43
caught; the solver tier 31 of 31, none skipped, every summary as `54388b6`'s
code gave it, and `tube_bank` passing where M3c's own tier had skipped it by
the runner's requirement (mended after that run); and every balance line of
the six meshfem checks as `54388b6`'s export gives it, the wall's to the
digit, but for the tube bank's three wall-clock times. B3 moved none of
them: it moves a body whose held face meets a face it shares - the plate
where it is held at its top and bottom, 2.4e-06 -> 7.6e-07 of what runs
through it, under the printed 3.0e-05 - and the plate's tubes, which do not
- their held ends stand 15 mm clear of the plate - did not move at all, bit
for bit (corrected after review 9, D5, measured on both commits' exports; it
had said they do, and that they moved below their sixth digit, of six
printed digits that agreed).
