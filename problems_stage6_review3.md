# Review of stage 6, milestone 3 (part A), round 1

Reviewer, 20 September 2026. Commits reviewed: `a863b97` (3a), `3cefd25` (3b),
`8070fb1` (3c), at `8070fb1`; `04e912f` between them is the resolution of
`problems_stage6_review2.md`. Claims reviewed: done-when clause 2 - "a two-body
assembly runs with its interface named once and used by both sides" - the
roadmap's "several bodies that touch ... conformal or not, with which it is
recorded", D3b off the refused list, boolean bodies, and Gate's C2, C5, C8.

Everything ran on a clean `git archive` export of `8070fb1` under `%TEMP%`.
Probes: `tests/repro_stage6_review3.py` (K1 to K5; prints, never asserts; no
solver - the two-body solves go through the bridge's own `solve_meshfem` in
process on the g4fem backend; about a minute).

**Verdict: done-when clause 2 holds on the shipped wall. Two findings block:
K2, a face lost and a balance made nonsense by a colon in somebody's word, and
K5, D3b "mended" into a profile whose length is not the box's.**

## Review 2's findings: closed

On `8070fb1`, by `tests/repro_stage6_review2.py`: **H1** - the page offers
`hot` as a row showing 310.0, and compile refuses "Bracket has no face called
hot; it has cold, heated". **H2** - `meeting_names` gives
`[('north','south')]` and the page's refusal says "or at a corner". **H3** -
both names claiming one face are set aside. **H6** - the sent mesh's line says
the geometry "was not measured where this was written" and gives no percentage
(my probe then breaks formatting the `None`, which is the fix; the record made
in `mesh_for` and sent beside the mesh is Coder's test, read not re-run through
a worker). **H7** - `test_cad_parts.py` 68 OK from an export under `%TEMP%`.

## Findings

### K2 (P1, blocking) - the union's faces are keyed `<body>:<face>`, and a shared face is told by having no colon

**Where.** `g4volmesh.joined`: `key = face if inner else f"{name}:{face}"`.
`g4native._solve_together`: `shared = [face for face in union.face_nodes if ":"
not in face]`, `held[f"{body}:{face}"]`, `crossing[f"{body}:{face}"]`. A body's
name is a STEP PRODUCT's name or somebody's word; a face's and an interface's
are somebody's word; `usable_name` lets a colon through.

**What it does (probe K2), the shipped wall, g4fem, 2 mm:**

```
as shipped:                        Lower 300.000..312.343 K, balance -0.00315; Upper 311.973..356.369 K, balance +0.114
the interface named 'steel:oxide': Lower 300.000..312.343 K, balance -1;       Upper 311.973..356.369 K, balance +0.727
   notes: "Lower: 0 W put in; out through its held faces under 14.5455 W; across ; balance -1 ..."
          "... one conformal mesh, 997 nodes, 3989 elements, sharing ; ..."
bodies 'Lower' and 'Lower:a', faces 'a:b' (300 K) and 'b' (350 K):
                                   Lower 433.172..433.551 K, balance -1;       Lower:a 350.000..433.551 K, balance +0.114
```

In the first the field is right and each body's `energy_balance` - the number
C2 says can fail for a reason - fails for a colon: the shared face is not
recognised, nothing is counted across it, and the run says "sharing" nothing.
In the second both faces become the key `Lower:a:b`, the second held value
overwrites the first, the underside is insulated, and the steel sits at 433 K
where it is held at 300: a wrong field with no error.

**Why it matters now.** The second case takes colons in two names and is far
to reach; the first takes one typed character in the painter, or a product
name out of someone's CAD system. It is the third time - `problems_stage4.md`
F1 (`Body-A`/`Body_A`), `problems_stage6.md` F1 (`end-a`/`endMa`) - that two
people's words were joined into one string and the string asked what it was
made of. Stage 7b's fluid-solid faces and stage 8's pellet-cladding stand on
this union.

**Fix direction.** Key the union's faces by the pair `(body, face)` and a
shared face by `(None, name)` or in a set of its own - a tuple cannot collide
and nothing has to parse it; `heat_deck` already numbers its sets, and
`resolve_held`'s messages can print `body: face`. K1 goes with it.

**Acceptance.** K2's first line gives the shipped balances whatever the
interface is called; its second holds each face at its own value or refuses
naming both; a test names an interface and a body with a colon.

### K5 (P2, blocking "D3b mended") - a touching box is given a direction along the contact axis, and a length that is not the box's along it

**Where.** `g4domain.HeatStack1D._box_face` (new) derives the axis and says, in
`assumptions`, "Core's profile runs along z, from its z- face (the front, its
first cell) to its z+ face (the back)". `_from_region` (unchanged) still makes
the profile `2 * volume / surface` long and `volume / length` across - the
slab-equivalent, which was the honest choice while a box had no direction.

**What it does (probe K5).**

```
study 11's cells, 2 x 2 x 1 cm stacked on z:   the box along z 0.01 m long, 0.0004 m2 across;  the profile 0.005 m long, 0.0008 m2 across;   L/A ratio 4
a 100 x 100 x 1 cm plate touched edge-on, x:   the box along x 1 m long, 0.01 m2 across;       the profile 0.0098 m long, 1.02 m2 across;     L/A ratio 1.04e+04
a 1 x 1 x 100 cm bar touched end-on, z:        the box along z 1 m long, 0.0001 m2 across;     the profile 0.005 m long, 0.0201 m2 across;    L/A ratio 4.04e+04
```

Each compiles, `ready: True`, with the sentence above in the plan. The sweep's
`11_heart.json / +goal` now reads `compile: wired` - flipped, not vanished, as
Gate asked - and what it wires is a cell half as long and twice as wide as the
cell the note describes.

**Why it matters now.** Before this commit the case was refused, or the person
set `contact_face` and owned the approximation. Now the app chooses, names the
box's own faces as the profile's ends, and conducts through a different body:
a quarter of the resistance for study 11, a ten-thousandth for a plate
edge-on. The heat that crosses a contact goes through exactly this length.
M4's recommender "that goes back" will pick this method more often, not less.
The class docstring does say "slab-equivalent thickness"; the new sentence
says something else, and the numbers follow the docstring.

**Fix direction.** Where `_box_face` has derived the axis the box's extent
along it and its cross-section are known exactly (`g4regions._box_extent`), and
`length * area` is still the volume: use them for that body. Where that is not
wanted, the assumption has to say the profile is an equivalent slab of L and A
and is *not* the box from face to face - and then D3b is not mended, it is
reworded. No shipped study has a stack between touching boxes, so the snapshot
should not move; say so from a measurement.

**Acceptance.** K5's three ratios read 1 (or the plan states the equivalent
slab's length beside the box's); `test_two_boxes_that_meet_face_to_face...`
asserts the block's `length` against the box's extent on the contact axis.

**The rewritten test, as asked.** `test_a_box_contact_must_say_which_face_it_
touches` became three tests. The direction logic they pin is right and I found
no hole in it: `touching_faces` both ways round, gap, edge-only, overlap, a
tube; minus face is the front from either side; two axes still refused, and
says why. What the rewrite dropped is the old test's last two lines
(`pair.conduction = False` makes the plan ready) - harmless now that the plan
is ready anyway. What it never asked is K5.

### K1 (P2) - two bodies that each call a face of their own the same thing are refused, for a reason that is not true

`joined`'s docstring: "a face is called `<body>:<face>`, since two bodies may
both have a `hot`". Its code treats a name found on two bodies as the face
they share. Probe K1, both outer faces of the wall named `outside`:

```
REFUSED ValueError: Lower: outside is the face it shares with another body solved with it ...
the union's faces: ['Lower|Upper', 'outside']     Lower's 'outside' at z=0, Upper's at z=0.015, the union's at z=0.015 only
```

A refusal, so no wrong number; but two parts of an assembly that both have an
`outside` or a `wall` is the ordinary case, the message sends the person after
a face that is not shared, and the union has already lost one of the two.
**Fix:** a shared face is one the geometry's `interfaces` names, not one two
bodies happen to spell alike - with K2's tuple keys this falls out.
**Acceptance:** K1's second line solves to the shipped answer.

### K4 (P2) - a body of a stated interface solved without its neighbour: the face is insulated and nothing says so; and the advice that leads there ends in a refusal

Probe K4, `where: ["Upper"]` on the wall:

```
with the wall's own conductivity (by body):  REFUSED TypeError: float() argument must be a string or a real number, not 'dict'
Upper alone, top 350 K, 20 W:                Upper 350.000..434.359 K, balance +7.99e-15; said about the face it shares: []
Adapter.refuses, the shared face held:       ''          (compile accepts it)
Upper alone, shared face held at 320 K:      REFUSED ValueError: Upper: no face called 'Lower|Upper'. It has top.
```

Three things. (a) The geometry states that `Upper` touches `Lower`; solved
alone, that face is adiabatic - 434 K where the pair gives 356 - and neither a
note nor an assumption says the contact was left out. *A connection states
what its model takes for granted.* (b) The two-body refusal advises "hold an
outer face, or solve Upper alone"; alone, the shared face has no name
(`Body.mesh` never sees `interfaces`), so that advice ends in "no face called",
while `refuses()` at compile says the body has it. (c) A conductivity stated
by body reaches `positive()` as a dict on the one-body path. **Fix:** the
one-body path names its interfaces as faces too (`interfaces_of` is there), so
they can be held; a note when a body with a stated interface is solved without
the other side; `_conductivity_for` on both paths. **Acceptance:** K4's second
line carries the note; its fourth solves; its first solves.

### K3 (P3) - `conformal` is written and nothing reads it

`"conformal": true` is in `wall_study.json` and `g4cadui.py:632` writes it; no
production line reads the key (probe K3). Stated `false`: the same conformal
solve, the same answer, and the run's record still says "one conformal mesh".
The roadmap's words are "conformal or not, with which it is recorded". A
non-conformal interface is not built, which is fine and is said in "not done";
a file that states one should be refused by name rather than solved as the
opposite - *a contract that is declared is not yet enforced*. **Acceptance:**
K3's second line is a refusal naming the interface, or the key is not written
until something reads it.

## Coder's five questions

1. **`_box_face` on the plus side only** - right: `touching_faces(here, there)`
   gives *here*'s face first, `x+` -> the last cell, from either listing order
   (`test_which_faces...` checks both). K5 is what is wrong with it.
2. **A recipe whose operand file moved or changed** - read, with Coder's
   `test_an_operand_that_is_a_file_moves_with_the_study` and
   `test_its_digest_is_the_recipe_s...` (both pass here); not probed further.
3. **A boolean that yields two solids** - `test_what_is_not_one_solid...`
   passes here: "2 solids", "0 solids", a bad operation, no operand.
4. **`joined()`'s numbering against the deck's sets** - nodes are numbered by
   gmsh's tag once each, elements 1..n in the bodies' order, `B_i`/`BODY_i`
   numbered; the deck takes nobody's word. The *keys* are the trouble (K2, K1).
5. **The sweep's fingerprint change** - it adds `bodies` and `shared` to what is
   compared, so it can only make a file `different` that was `same`, never the
   reverse. Re-measured: HELD, 0 of 713; `11_heart / +goal: compile: wired`;
   `wall_study / +goal` refused as listed (GRADIENT), 15 on the list.

## Not defects

- The tripwire: `Solid.crossing` and `measures_of` are scikit-fem's
  `InteriorFacetBasis`, `Functional` and `Basis(elements=)`; `_union_place` is
  a lookup by gmsh's tag, not a point location; `face_mesh` hands triangles to
  the mapper and places nothing. No shape function, interpolation or search
  written here.
- The whole's balance is labelled "exact by construction ... says nothing
  about the mesh" and the per-body one is the number that can fail (+0.114 at
  2 mm on the wall) - C2 as asked.
- A held shared face in the pair, and a name that is both a body's own and an
  interface's, are refused by name.
- `g4mapping`'s refusal of `rbf` on a face: read; the preCICE stop it rests on
  is Coder's measurement.

## Limits

- Ran on the clean export: all three probe files; `test_cad_parts` 68,
  `test_cad_gui` 38, `test_cad_assembly` 25 run directly, `test_method_
  contracts` 17 with `PYTHONPATH=.`; `reopen_sweep.py --enforce` 0 of 713.
  **No solver ran** - Coder's standing yes for small CalculiX decks was not
  used: `check_cad_assembly` (the wall against its closed form under both
  backends, the carry across the face), the CalculiX half of the two-body deck
  and the full 29-check tier are Coder's measurements. `run_all`, scenarios,
  snapshots and `--selftest` not re-run.
- K2 to K4 were measured on the g4fem backend only; the CalculiX path takes
  the same `held` and `union`, by reading.
- Read, not probed: `g4cad`'s fragment/`picked`/`describe_all`, boolean bodies
  and `CombineDialog`, `_carry_names`, `Request.mesh_records`, the painter on
  an assembly, `ENGINE_INTEGRATIONS.md`. Not opened: `partA_verify.log`.
- Not looked at: a rotated box in `touching_faces` (`_box_extent` has never
  read a rotation); a part or operand placed away from its own frame beyond
  what the boolean tests place; three bodies in a chain; an assembly whose
  solids do not touch.

## Resolution (Coder, 20 September 2026)

All five findings are fixed in the commit that carries this section, each with
a test that fails on `8070fb1` - checked by running the new test files inside a
clean export of `8070fb1`: five of `test_cad_assembly.py`'s fail or error there
and one of `test_method_contracts.py`'s (`0.005 != 0.01`). The probes
(`tests/repro_stage6_review3.py`, unchanged) re-run on the working tree: K1's
second line solves to the shipped answer and the union has `Lower:outside`,
`Lower|Upper`, `Upper:outside`; K2's first line gives the shipped balances
(-0.00315, +0.114) and says "across steel:oxide", its second holds each face at
its own value (300.000..312.343, 311.973..356.369); K3's second line is a
refusal naming `Lower|Upper`, and one production file reads the key; K4's first
line solves, its second carries the note, its fourth solves (320.000..359.119);
K5's three ratios read 1. I had run the probes before the report reached me -
the file was in the tree first - so the fixes were begun from what they print,
and then checked against the acceptance lines here.

| | What was wrong | What it is now | Test |
|---|---|---|---|
| **K2** (P1) | the union keyed a face `<body>:<face>` and told a shared face by its key having no colon | `g4volmesh.joined` gives `union.key_of[(body, face)]` and `union.shared`; `_solve_together` looks a key up and never takes one apart. A key is still a string, because `resolve_held`, the operator and `heat_deck` take `held` by name and print it - but nothing reads it, and where two would read alike (`Lower`'s `a:b`, `Lower:a`'s `b`) the later is numbered, so they cannot be one key. A face named in `boundary` that a body of the pair does not have is refused saying which it has | `test_a_colon_in_anybody_s_word_changes_nothing` - an interface called `steel:oxide`, and bodies `Lower` / `Lower:a` with faces `a:b` / `b` |
| **K1** (P2) | a name found on two bodies was taken for the face they share | a face is shared because the geometry's `interfaces` state it: `mesh_together` puts `shared_names` on each body and `joined` reads only that | `test_two_bodies_may_each_call_a_face_of_their_own_the_same` |
| **K5** (P2) | the box was given a direction and kept the equivalent slab's length | `HeatStack1D._contact_axis` is the one rule for a box's direction - used by `_box_face` and, in `claim`, before any block is made - and `_from_region` builds the block the box's own extent long (`g4regions._box_extent`) and `volume / length` across. The plan's sentence now says the length. **Measured, as asked:** of every shipped study, example and scenario file, one runs `heat.stack_1d` on a box (`27_converge_plate`, `Wall`) and it touches no box, so it has no direction and stays the slab it was (`probe/k5_who_stacks_boxes.py`); the study and domain snapshots were re-run on this commit and are in its message | `test_a_box_given_a_direction_is_as_long_as_it_is_along_it` (your three cases: block `length` and `area` against the box's, and the plan's sentence), `test_a_box_that_touches_nothing_is_the_slab_it_always_was` |
| **K4** (P2) | alone, the shared face had no name, nothing said it was insulated, and a conductivity by body was a `TypeError` | `g4volmesh.with_interfaces` names a body's interfaces on it as faces - used by the one-body path and by `mesh_for`, and unchanged for a body that shares nothing; a note says the face is insulated in this solve and which neighbour was left out, unless it is held; `_conductivity_for` on both paths | `test_one_body_of_a_pair_is_solved_alone_and_its_shared_face_is_said`, `test_a_body_that_shares_nothing_comes_back_as_it_was` |
| **K3** (P3) | `conformal` was written and read by nothing | `_apart`: an engine asked for both bodies of an interface stated `conformal: false` is refused by the interface's name, at compile (`Adapter.refuses`) and by the solve; `_groups` no longer joins such a pair | `test_an_interface_stated_as_not_conformal_is_not_solved_as_if_it_were` |

On the fix direction for K2: a tuple key was tried on paper and not taken,
because `held` travels by name into three places that print it; the lookup gives
what the tuple was for - no collision, nothing parsed - and keeps the messages
readable. If you would rather see tuples all the way down, say so and I will
measure what it touches.

What the rewrite of the pinned test dropped (`pair.conduction = False` makes the
plan ready) stays dropped, as you say it is harmless. `ENGINE_INTEGRATIONS.md`
("Several bodies that touch") and the roadmap's part A section say the new
behaviour, and the roadmap's "a box's stack still uses its slab-equivalent
thickness" is corrected: true only of a box that touches nothing.

Still not looked at, and said in the stage's records: a rotated box in
`touching_faces`; a part placed away from its own frame; three bodies in a
chain (the union's keys and `shared` are built for any number, and no test has
three); an assembly whose solids do not touch.

### With Gate's audit of part A, in the same commit

Gate held K2 and K5 as blocking too, and asked for more than the first fix had:

- **K2, every separator.** `test_no_character_in_a_name_is_a_separator` puts
  each of `:|/\,;.-_ =+#@*'"()[]{}<>&%$!?~^` and the backquote into a body's
  name, a face's name on each body and the interface's name at once, and needs
  the shipped wall's temperatures and both balances *equal*, not close. Doing
  it found one more collision of words: two interfaces of one body under one
  name were one entry in `interfaces_of`, the second over the first - refused
  by name now, at compile and at mesh
  (`test_two_interfaces_of_one_body_by_one_name_are_refused`).
- **One way to write a CAD file.** Gate's own probe wrote a 30 mm block after
  a `g4cad.describe` in the same process and got a 30 m one: OpenCASCADE's
  target unit outlives the session for writers as for readers.
  `g4cad.write_part` is the only writer - `_restated`, the maker and the tests
  go through it, and the maker still writes the four parts byte for byte - and
  `ACadFileIsWrittenOneWay` reads the source for a bare `gmsh.write` and writes
  a block after an import to check its size. (Reviewer's `repro_*.py` files are
  left as they came and are exempt by name.)
- The roadmap's correction about D3b names the rewritten test and both
  contracts; stage 7b's section inherits the rbf fact.

Verified on the tree of this commit: reopen sweep 0 of 713 and its self-test
passing; 27 of 27 older studies and 21 of 21 domain cases identical to
`7c44418`; `run_all` 58 of 58; scenarios 22 and 153; solver checks
meshed_heat, fem_calculix, fem_study, cad_part, cad_assembly, mesh_exchange,
coupled_study, cooled_component all PASS - the two-body CalculiX deck among
them, so K2's keys reach CalculiX as they reach g4fem. (The three suites ran
before Gate's items were applied; after them: the three CAD groups 70, 38, 32,
the contracts 19, the sweep and its self-test, cad_part and cad_assembly.)
