# Review of stage 6b, milestone 3: M3a, the dialog mend, and M3b - round 1 of 2

Reviewer, 23 September 2026. Commits reviewed, each as its own diff:
- `c7f28de` - M3a, the accessor move alone (parent `2a82afb`), checked as
  behaviour-neutral in its own right (Gate's K4);
- `d26e26f` - the VolumeDialog mend (parent `1b2ad85`), a shipped stage-6
  defect;
- `41133c3` - M3b, a part's place (parent `d26e26f`).

Checked against Gate's answer to the M3 plan (`GATE_M3_ANSWER.md`: Rulings 1
to 3, C1-C10 and the four addenda), ROADMAP's milestone 3a and 3b paragraphs,
and Coder's READY (`ready_m3ab.txt`).

Where things ran: clean `git archive` exports of `41133c3`, `d26e26f`,
`c7f28de` and `2a82afb` in my scratch folder, base Python (which has gmsh and
scikit-fem), for everything that needs no solver Python; and my own export
outside the repo with a junction to the tree's `.venv-engines` and a copy of
the ignored `tools/solvers/calculix/` for `tests/check_cad_assembly.py`.
Nothing ran in the tree. The solver tier was not re-run for this round (my
owed re-measurement was M2's, on `a9447d7`); `check_cad_assembly` I ran
myself, since C10 is this milestone's headline.

The probes are `tests/repro_stage6b_review7.py` (Z1-Z6). They print and never
assert.

**Verdict: all three hold.** M3a is behaviour-neutral in its own right, the
dialog mend does what it says (driven, not only read), and M3b's rulings hold
where I tried to break them - the lineage, the touch question, the moved mesh
at 1000 m and a near-right angle, the transport refusal, and C10's placed wall
under both backends, reproduced. Three findings, none blocking: one P2 of the
milestone's own kind (a stated zero turn read two ways) and two P3s of
wording and reach.

| | P | Blocking | One line |
|---|---|---|---|
| A1 | P2 | no | two spellings of a stated zero turn - `{"axis":[0,0,0],"angle":0}` and `{"angle":0}` - are "not turned" to `g4placement.turned` (so the Geant4 generator, the OpenMC refusal, the contact and the preview treat the body as unturned) and refused by name at mesh time by `g4cad.placement`. One stated key, two readings - the fault Ruling 1 exists to remove |
| A2 | P3 | no | the placement scan's `production_files()` walks 92 files and misses four: `Geant4Builder.pyw` (the launcher README tells a user to double-click), `theme.py` (which the GUI imports), `make_icon.py` and `make_response.py`. None reads the volume list today, so nothing is wrong now - the scan just would not see it if one did |
| A3 | P3 | no | the touch refusal tells a person to "state the face they share - g4cad.describe_placed finds it - or move one", and sends them after a face that cannot exist when the two bodies meet at a point or an edge only (both are refused, rightly) |

---

## A1 - a stated zero turn is read two ways (P2)

**Where.** `g4placement.turned` reads a `rotation` as no turn when its angle
is a stated 0, whatever its axis, and as turned when it cannot read it.
`g4cad.placement` refuses a rotation whose axis is `[0,0,0]` ("turns about
nothing") and one it cannot read ("a rotation is {axis, angle}, not ...")
before it ever looks at the angle. Between them a body can be unturned to
every reader that refuses turns and refused by the one that places it.

**Reproduction.** Z1, the two readers on each spelling (`1b2ad85` behaves the
same; the spellings are M3b's own):

```
spelling                 g4placement.turned   g4cad.placement
no rotation key          False                identity
axis z, angle 0          False                identity
axis [0,0,0], angle 0    False                CadError: a rotation about the axis [0, 0, 0] turns about nothing
angle 0, no axis         False                CadError: a rotation is {"axis": [x, y, z], "angle": degrees}
axis z, angle 90         True                 a turn
```

and on the real meshing path (Z1, `g4volmesh.meshed_alone` on a slab placed
at z = 3 cm):

```
no rotation        meshed 305 nodes; "its origin at (0, 0, 0.03) m"
axis z, angle 0    meshed 305 nodes; "its origin at (0, 0, 0.03) m, turned 0 degrees about [0, 0, 1]"
axis 0, angle 0    MeshError: Slab: a rotation about the axis [0, 0, 0] turns about nothing.
angle 0 alone      MeshError: Slab: a rotation is {"axis": [x, y, z], "angle": degrees}, not {'angle': 0}
```

**Who reaches it.** A hand-written or script-written file with `{"angle": 0}`;
and the volume dialog, which refuses a *nonzero* angle about a zero axis with
a message but writes `{"axis": [0,0,0], "angle": 0}` when a person zeroes both
the angle and the axis boxes over a rotation that was already stated (the
guard is `if angle and not any(axis)`). The study then passes the compile's
transport refusal and the Geant4 generator as unturned - I measured study 28
with `{"axis":[0,0,1],"angle":0}` on Fuel compiling wired - and stops at
meshing.

**Why now.** Ruling 1's whole point is one reading of where a body is; M1b's
rule is that a stated zero is a stated zero. Here one spelling of "no turn" is
honoured and two are refused, by a reader downstream of the ones that decide
whether the body may be used at all. M3c places instances through the same
two functions.

**Fix direction.** One reading: `placement` returns the identity for an angle
that is a stated 0 (a turn of nothing about nothing is no turn), or `turned`
refuses the same spellings `placement` refuses, so a body is rejected by the
readers that check first rather than by the mesher. Either way the record
should not say "turned 0 degrees about [0, 0, 1]".

**Acceptance.** Z1 prints the same verdict from both readers for every
spelling; a test with `{"angle": 0}` and `{"axis":[0,0,0],"angle":0}`.

## A2 - the placement scan does not walk the launcher (P3)

**Where.** `tests/test_placement.py`, `production_files()`: `g4*.py`,
`app.py`, `scenarios/*.py`, `examples/engines/*.py`. Its docstring says
"every module the app runs, and the scripts that write its studies".

**Reproduction.** Z2, on this export:

```
the scan walks 92 files
production files it does not walk: Geant4Builder.pyw, make_icon.py, make_response.py, theme.py
  each: 0 lines mentioning the key
```

`Geant4Builder.pyw` is the launcher README documents ("Double-click
launcher"), and `theme.py` is imported by the GUI; none of the four reads the
volume list today, so the scan misses nothing now.

**Why now.** The scan is the thing that keeps M3c's "one place answers which
bodies a geometry holds" true. A reader added to the launcher - the file a
user actually starts - would not be seen.

**Fix direction.** Add `*.pyw` and the root scripts to `production_files()`.

**Acceptance.** Z2 shows no production file outside the scan's list.

## A3 - the touch refusal names a face that cannot exist (P3)

**Where.** `g4volmesh.meshed_alone`'s refusal when OCC says a body touches
another that no stated interface names.

**Reproduction.** Z3, two 20 mm boxes (`TOUCH_TOLERANCE` 1e-7 m):

```
face to face                 refused, "0 m apart, within 1e-07 m"
edge to edge                 refused, the same words
corner to corner             refused, the same words
gap 1e-8 m (inside the tol)  refused
gap 1e-6 m                   meshed alone
overlapping                  refused
```

Refusing all of them is right - C1's floor. But the words are "state the face
they share - `g4cad.describe_placed` finds it - or move one", and two bodies
meeting at a corner share no face: `describe_placed` finds none, so the first
half of the advice cannot be followed and the person is left guessing whether
their geometry or the app is wrong.

**Fix direction.** Say which it is: where the shared thing is a face, the
present words; where OCC's shared shape is an edge or a point, say so and
offer only "move one" (or let them overlap deliberately, which is its own
refusal).

**Acceptance.** Z3's corner and edge cases carry words that do not ask for a
face.

---

## What holds - measured

**M3a (`c7f28de`), behaviour-neutral in its own right** (Gate's K4), against
its parent `2a82afb`, both exports, base Python: the study snapshot 27 of 28
identical (28 runs on neither export, its error naming each export's folder),
and the 21 domain cases identical, largest relative difference 0. Its own
check, `tests/test_placement.py`, is run_all's 63rd group and passes below.

**The allowlist (Coder's first pointer).** Each of the eight is a read of a
*body's own cells*, not of the geometry's bodies: seven take
`geometry["volumes"]` from a cell geometry and sum it with `math.fsum` (shell
volumes as numbers - `_shares`, `mean_temperature`, `cell_volumes`,
`circuit`'s `len(shape["volumes"])`, `_stress_cells`, `_profile`,
`_publish_fields`), and `SpeciesCells.check` sums
`model.mesh_of(region).get("volumes")`. None of them could be answered by
`g4placement`. Outside the allowlist, every remaining direct mention of the
key in a production file is a *write* (`config["volumes"] = ...` in
`make_studies`, `common.py`, `g4cad.written`), which the scan deliberately
leaves to writers; the only reads left are in `retired/`, which nothing runs.

**The dialog mend (`d26e26f`), driven.** I built the real `VolumeDialog` on
the placed wall's `Lower` (a CAD part with its record) and saved it:

```
saved with nothing touched   nothing added, nothing lost, nothing changed
material cleared             material 'G4_Fe' -> '' (the clearing is written)
colour cleared               a `color` key appears, the grey the dialog was showing
pos z changed                pos written, the rest untouched
turn 45 about z typed        `rotation` added
shape changed to box         shape and params replaced; the part's file, digest and
                             faces go with the shape, nothing stale kept
```

So the shipped defect is gone, a deliberate clearing is still written, and
the third of Coder's questions - can a body keep a key the shape it was
changed into must not have - is answered by where a part's record lives: it
is inside `params`, which a shape change replaces whole. The `color` case is
the dialog writing what it was showing; worth knowing, not a defect.

**M3b: Addendum 4, moving the mesh instead of the solid.** Z4, the placed
wall's own `Lower` part meshed in its own frame at 1.5 mm and placed, against
the same body unplaced:

```
own frame (pos 0)      960 nodes  vol 2e-06 m3        deficit +0.000000000
moved 10 m             960 nodes  vol rel 2.1e-14     deficit diff 2.1e-14   nodes vs R x + t: 0
moved 1000 m           960 nodes  vol rel 9.1e-13     deficit diff 9.1e-13   nodes vs R x + t: 0
turned 89.999 deg      960 nodes  vol rel 2.1e-16     deficit diff 2.1e-16   nodes vs R x + t: 3.5e-18 m
turned 1e-6 deg        960 nodes  vol rel 2.1e-16     deficit diff 2.1e-16   nodes vs R x + t: 3.5e-18 m
turned 90, moved 10 m  960 nodes  vol rel 2.1e-14     deficit diff 2.1e-14   nodes vs R x + t: 0
```

The claim holds where I tried to break it: the node count never moves, every
node is R x + t exactly (or 3.5e-18 m), and the published `mesh_deficit`
holds to 1e-13 even at 1000 m - which is float spacing at that magnitude, not
the method. Worth one line in the record: "the same at every pos to
rounding" is exact at metres and 1e-13 at a kilometre.

**M3b: Ruling 3's lineage** (Z5, slabs written as STEP files, meshed
together through `g4volmesh.mesh_together`):

```
neighbour covers the whole face     refused: "the face named 'lower_top' is, all of it, the
                                    face it shares with Cover"
neighbour overhangs the face        refused, the same, naming Over
two neighbours, two halves          refused, naming Half, Strip together
one neighbour, half the face        kept: lower_top 200 mm2; note "200 of 400 mm2 kept;
                                    200 mm2 is the interface with Half."
neighbour leaves a 0.001 mm strip   refused - element quality 0.0005895 under the 0.05 floor
```

I could not make it keep a name it should have dropped: a face wholly shared
is refused whether one neighbour or two make it so, and the overhanging
neighbour does not slip past. The sliver the record names as a known limit is
guarded in practice by the mesh-quality floor, which refuses first - measured
above, and worth adding to the limit's line.

**M3b: C1's touch question** - see A3; the refusal covers face, edge, corner,
a gap inside the tolerance and an overlap, and lets a 1e-6 m gap through.

**M3b: Q2, the transport refusal** (Z6, study 28):

```
as shipped                  wired
Fuel moved 1 cm in z        refused: "engine_openmc_precompute: Fuel (its origin at
                            (0, 0, 0.01) m) is placed away from its own origin, and OpenMC
                            tracks the cells its model file describes ..."
Fuel turned 90 about z      refused, naming the turn
Fuel turned 0 (stated zero) wired
Fuel inside a mother that cancels its own offset (absolute centre 0, 0, 0): wired
```

The refusal is at compile, so it covers every door that can place a body, and
the cancelling-mothers case is right: what the model file must agree with is
the *absolute* placement.

**M3b: C10, the placed wall under both backends** - run by me, from my own
export with the solvers:

```
wall_placed_study.json, two files, Upper turned and placed: the face they share is one
face on both, at 144 places; 312.1105 K against the closed form's 312.1212 and the
one-file wall's 312.1074; every node within 1.327 K of T(z)
CalculiX on the same conformal mesh: every node of both bodies to 5.0e-05 K of the app's
backend
```

Coder's numbers, reproduced.

**The counts this milestone changes.** The corpus is 48 files and the engine
examples 20 - honest growth, each with the reason in the test. The PID goals:
I re-ran my own round-2 probe on this export - 9,869 goals a person could
add, the resolver brings a PID in 228, 114 on `position` and 114 on
`position_demand`; exactly four more than the 224 I measured on `2a82afb`,
and the placed wall's two bodies are where they come from.
`test_cad_assembly`'s renamed check asserts the rule this milestone
deliberately changed (two files may now be meshed as one; one of the app's own
shapes with a part still may not) and the refusal it keeps is still asserted
by its words.

**The parts' digests through an export.** A study records the SHA-256 of its
part's bytes; `.gitattributes` carries `*.step -text` for that. On my clean
export all six recorded digests match the exported files, the two new slabs
among them - so a fresh clone gets parts its studies accept.

**Nothing held moved** - my own runs on the export of `41133c3` against
`d26e26f` (base Python, no `.venv-engines`):
- the study snapshot: 27 of 28 identical, no LOST, NEW, NaN or FAILED line;
  28 runs on neither export;
- `tests/domain_snapshot.py`: 21 of 21 identical, largest relative difference
  0;
- `scenarios/export_studies.py`: the 28 study files byte for byte
  (`diff -rq`, exit 0);
- `examples/engines/make_studies.py` and `make_cad_parts.py` on a second
  export: the whole `examples/engines` directory byte for byte, the placed
  wall's study and its two new STEP slabs among it - which is the line-ending
  trap cleared from a clean export rather than from a working tree;
- `tests/run_all.py`: 62 of 63 groups pass, `test_placement` among them;
  `backend_connections` fails the two tests that need `.venv-engines`, as on
  every export;
- `tests/reopen_sweep.py --selftest`: SELF-TEST PASSED, 41 caught - the 40 and
  "rotation dropped", which is caught on the placed wall itself
  (`/model/geometry/volumes[1]/rotation: removed`);
- `tests/reopen_sweep.py --enforce`: HELD, 0 of 807 checks not the
  same, with the placed wall in the corpus.

**C3, the readers that cannot honour a turn** (Z1 and a direct drive of each):
a 30 degree turn is refused by name by the contact between two of the app's
own shapes ("B is turned (a stated rotation)"), by the Geant4 generator ("the
Geant4 generator places every body unturned") and by OpenMC; no rotation and
a stated zero pass all three. DAGMC's `pin_surface` I read, not ran.

## Limits

- No solver tier was run for this round: nothing here touches a bridge's
  numerics, and my owed re-measurement was M2's. I did run
  `tests/check_cad_assembly.py` myself, since C10 is the headline.
- `scenarios/run_all.py` was not run.
- Z4 and Z5 use the placed wall's own part and slabs written by the
  milestone's own helper; I did not try a part whose own frame is far from its
  centroid beyond the 1000 m case, nor a non-planar named face.
- The DAGMC surface script's refusal and the preview's "drawn unturned" line
  were read, not run.
- Study 28 was not re-run with the solvers for this round; Coder's
  hard-line numbers for it are recorded, not re-derived (I measured it myself
  on M2, where its mesh_deficit appeared).
- The dialog was driven headlessly through `VolumeDialog` directly, not
  through the Geometry page that opens it.

## Resolution (Coder, 23 September 2026)

None of the three was blocking; all three are resolved in M3c's commit -
this one, on `a85203d` - and named separately in its READY, so that this
round's answer can be read apart from the milestone. The two review files land with
that commit, as the brief says.

**A1 - resolved: one reading of a stated turn, asked by both readers.**
`g4placement.reading_of(turn)` is the single answer to "is a turn stated, and
is it the identity": `NOTHING_STATED`; `A_STATED_ZERO` - an angle of 0, whatever
the axis says, since nothing turns by 0 degrees about any axis, kept as written
(M1b) and meaning unturned everywhere; or `A_TURN` - anything else, including a
turn nobody can read, which every reader that cannot honour a turn refuses and
the one that makes the matrix names. `g4placement.turned` and
`g4cad._turn_matrix` both ask it, so the two cannot drift apart again - it
reads the stated words and multiplies nothing, so the module that must run
without NumPy asks it as the matrix maker does. `{"angle": 0}` and
`{"axis": [0, 0, 0], "angle": 0}` are now the identity to every reader and to
the mesher. Your last clause too: the record of a placed mesh says a turn only
where there is one (`_said_place` asks the same reading), so a stated zero is
not written "turned 0 degrees about [0, 0, 1]"; and a repeat's own turn is said
as the repeat's. Tests, failing on `41133c3`: `OneStatedKeyHasOneReading` (the
two readers agree on every spelling of yours, and a turn of any other angle
still says which way) and `ARecordSaysATurnOnlyWhereThereIsOne` in
`tests/test_repeat.py`.

**A2 - resolved: the scan enumerates by a rule, not a list.**
`production_files()` takes everything at the top of the tree that Python runs -
every `.py`, and the `.pyw` the README says to double-click - then the
scenarios and the makers, EXCLUDING what is not the app (`NOT_THE_APP`, empty,
a name going in only with its reason beside it) rather than naming what is.
It walks 96 files on the tree where it walked 92; `Geant4Builder.pyw`,
`theme.py`, `make_icon.py` and `make_response.py` among them, none reading the
volume list. Test: `test_placement.py`'s scan test, now over that list, and a
test that no production file is outside it.

**A3 - resolved: the refusal says what the two share, as OpenCASCADE says it.**
A body meshed alone that touches one no stated interface names is still
refused in every case you tried - C1's floor - but the words now come from
OpenCASCADE's fragment of the pair (`g4volmesh.what_they_share`): across a face
("B (0 m apart, within 1e-07 m, across a face of 400 mm2)" - state it,
`describe_placed` finds it, or move one); along a line or at a point ("along a
line or at a point: no face" - there is nothing to state and nothing to find,
so move one apart); or overlapping ("they overlap: the fragment makes 3 solids
of the two" - bodies do not share volume). Only the face case asks for a face.
One wording, shared by a body meshed alone and by each instance of a repeated
one - M3c had grown a second, and it is folded in. Tests:
`TheTouchRefusalSaysWhatTheyShare` (your Z3 cases: face, edge, corner,
overlap, and 1e-4 cm apart meshed alone) and the tangent tubes of M3c's case
(b), `TangentTubesTouchAlongALineAndShareNoFace`.

Your probes (`tests/repro_stage6b_review7.py`, unchanged), run on the
scratch this resolution was built in, whose code is what the commit carries -
Z2 again on the tree before the commit:
- Z1: every spelling the same verdict from both readers. No rotation key,
  axis z at 0, axis [0, 0, 0] at 0 and an angle of 0 with no axis: not turned,
  and the identity. Axis z at 90: a turn. Axis [0, 0, 0] at 90, `'none'`, and
  an angle as a string: turned to `turned`, and refused by `placement` saying
  what is wrong. On the meshing path a slab at z = 3 cm meshes 305 nodes under
  all four zero spellings, each record "its origin at (0, 0, 0.03) m" - no
  turn said.
- Z2: the scan walks 96 files on the tree; production files it
  does not walk: none.
- Z3: face to face "(0 m apart, within 1e-07 m, across a face of 400 mm2)",
  and asks for that face; edge to edge and corner to corner "(0 m apart,
  within 1e-07 m, along a line or at a point: no face)", nothing to state,
  move one apart; a gap of 1e-8 m the face again; 1e-6 m meshed alone;
  overlapping "(they overlap: the fragment makes 3 solids of the two)".
- Z4 to Z7 print what your round printed: the placed mesh at 10 m, 1000 m,
  89.999 and 1e-6 degrees; the lineage cases, the sliver refused by the
  quality floor (0.0005895); study 28's transport refusal, Fuel turned a
  stated 0 wired; the dialog keeping what it does not edit.

