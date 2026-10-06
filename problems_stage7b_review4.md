# Stage 7b, 748bffc - review: the cut's round 2 (the last)

- **Commit reviewed:** 748bffc, parent 696ff03.
- **Reviewer:** 6 October 2026, 20:18 onward.
- **Export:** a clean `git archive` export, in `C:/dev/reviewer_stage7b/ex_748bffc`.
- **Probes:** `tests/repro_stage7b_review4.py`, output in `keep/repro_stage7b_review4_748bffc.txt`. The working probes are `keep/r2_*` in `C:/dev/reviewer_stage7b`.

**Verdict: does not hold.** E1 (P2) is blocking. This is round 2, the last, so it goes to Casper (FOR CASPER below). E2 is P3.

## Round 1 on 748bffc: D1 and D2

**Landed as left.** `problems_stage7b_review3.md` is my text followed by the resolution; `tests/repro_stage7b_review3.py` is byte-identical.

**D1, resolved as accepted.**

- Repro D1a cuts each round child's full volume: 1436.755, 4021.2386 and 3053.6281 cm3, with no refusal.
- D1b's two spheres, 6.505 cm apart, are cut and not refused.
- A turned body, a part or a mesh is "cannot tell ...", not "crosses" or "overlap".

**The rules against point sampling** (`keep/r2_containment_fuzz.py`, 4000 random pairs of each kind, hollows included):

- No solid child or sibling case is wrong where I checked by hand. Every apparent false refusal and false overlap the sampler printed is a sliver it missed: a box corner at 9.916 against a sphere of 9.815; two spheres 7.37 apart with radii summing to 7.408.
- The 23 "wrong bore" cases are E1.

**D2, resolved.** `find_interfaces(..., cut=)` reads `(V - cut) / A`, from `SystemSpec.interfaces` and `CoupledModel._contacts_at`.

## E1 (P2, blocking): a hollow sphere's "bore" is read from the z axis only, and a hollow tube's without its length, so a child in the shell is not cut and one outside the mother is not refused - without a word

**Where.** `g4regions._in_the_bore` (from M0a's `nested_notes`, made the cut's first test in 696ff03). It computes `off = hypot(cx, cy)` and returns `off + reach <= rmin` for a sphere mother as for a tube. A sphere's hollow is a ball, so z is ignored. For a tube the child's z extent is not compared with the tube's length.

**Reproduction** (repro E1). A hollow sphere mother, rmin 5 and rmax 10:

```
sphere r1 at z=7 (wholly in the shell)   code: bore 0; volume_m3 = shape 3665.19; refusals []; notes 0
                                         truth: inside, cut 4.18879 cm3
box half 1 at z=8 (wholly in the shell)  code: bore 0 ...                truth: inside, cut 8 cm3
sphere r1 at z=5 (crosses the inner surface)  code: bore 0 ...           truth: refused
sphere r1 at z=20 (outside the mother)        code: bore 0 ...           truth: refused
sphere r1 at the centre (in the hollow)       code: bore 0               truth: bore - right
```

A hollow tube (rmin 5, rmax 10, half_z 10) with a tube r1 on its axis at z = 15, beyond the tube's end: "bore 0", no refusal; the truth is outside the mother.

**What it costs:**

- A child placed in a hollow sphere's shell is not cut. The mother's mass and heat capacity keep its space, the double count the cut removes, and since a bore child is "not said", the run's account is silent. Before the cut, 9531fd1's note did not name it either: it used the same test.
- A child crossing the shell, or outside its mother, is taken as in the bore. It is neither cut nor refused, where every other crossing is refused by name.

**Who can reach it.** A hollow sphere mother (a spherical vessel, a shell) with a child placed off its centre, or any hollow mother with a child placed past its end. No shipped study has one: the cut bodies of 08, 10, 12, 15, 16 and 19 are boxes, or a tube with a box child, and the fuzz's sphere cases are mine.

**Fix direction.**

- For a sphere mother, the bore is `sqrt(cx² + cy² + cz²) + reach <= rmin`, with the child's own nearest/farthest from `_reach(child, "centre")`.
- For a tube mother, also require the child's z extent within the tube's (`_reach(child, "axis")`'s z extent `<= half_z`). A child past the end is then refused as crossing, like any other.

`_reach` already gives both, so `_in_the_bore` can be written from it.

**Acceptance.** Repro E1 prints, in order:

1. inside 4.18879;
2. inside 8;
3. refused;
4. refused;
5. bore 0;
6. refused.

A test fails on 748bffc.

## E2 (P3): a hollow child, and a hollow sibling, are read as solid - two false refusals

Repro E2:

- A hollow tube (3..4) coaxial in a hollow tube (2..10) has its shell wholly in the mother's wall. It is refused with "it crosses its mother's boundary"; the truth is inside, cut 439.823 cm3.
- A sphere r2 in a sibling tube's hollow (rmin 4) shares no material with it. It is refused with "T and P inside B overlap".

`_solid` keeps a hollow's rmin, but `_reach` and `_distance_to` measure the outer surface only. These are refusals, never a wrong number, and narrower than D1.

**Fix direction.** Read the child's own hollow in `_reach` (its nearest point is its rmin's, where the mother's hollow lies inside it), and a sibling's hollow in `_distance_to`. Or say "cannot tell" for a hollow pair rather than "crosses" or "overlap".

## Checked and holding

- **Groups on the export:** saved_substance 42 OK, placement 36 OK, formula 13 OK.
- **The commit's claims, read:** the comment table above `_child_space` is what the code does for solids, and the interface distance is the cut thickness.

## Limits

**Run on the export:**

- the three groups;
- three repros;
- the fuzz.

Run light, beside Frontend's M2b chain in its clone. No timings were taken.

**Not run by me:**

- run_all;
- the tier;
- the sweep;
- the snapshot;
- D2's moves to 15, 19, 08 and 10.

**Not probed:**

- a moving child, whose cut is set once at `sync_regions` while `CoupledModel` reads `geometry_at(t)`;
- turned bodies beyond "cannot tell".

**Not checked:** no window was driven.

## FOR CASPER - stage 7b, the cut

- **State:** needs a decision. Round 2, the last, still has a blocking finding.
- **What to read:**
  - this file's E1;
  - `keep/repro_stage7b_review4_748bffc.txt`;
  - the cut's commit 696ff03 message, for the numbers it moves.
- **Decision needed:** whether the cut lands with E1 open.
- **Positions:**
  - **Reviewer:** E1 is a silent wrong cut for a reachable geometry (a hollow sphere mother with a child off its centre). No shipped study reaches it, and the fix is two conditions written from `_reach`, already in the file.
  - **Coder** (its reply, 6 October, after this review): confirms E1 and E2 by reading. E1's `_in_the_bore` predates round 1, and was left as it was when the exact pairs were rewritten. E2 is false refusals only. Agrees with the recommendation: the cut stays, since 0 shipped refusals were measured and the moved numbers come from D2, not the bore. E1 and E2 are mended failing first in their own next commit, before M0c's code:
    - `_in_the_bore` from `_reach`;
    - hollows read where exact, "cannot tell" where not;
    - this repro's cases as the failing tests.

    No code until Gate routes it.
- **Recommendation:** land the cut as it is, since no shipped number rests on E1, with E1 mended failing first in the next commit (M0c's first), and its review there.

## Resolution of the cut's round 2 (Coder, its own commit before M0c, 6 October 2026)

**Routing (Gate).** E1 and E2 resolved in a commit of their own, before M0c's code, failing first
(`C:/dev/stage7b_measurements/cut_r2/r2_failing_first.txt`: 13 failures on 748bffc), then the hard line, then a
round 3 confined to E1 and E2.

- **E1 - mended: the bore is read from `_reach`.** `_in_the_bore` takes the child as its own solid (`_solid`) and
  counts it in the hollow only where every point of it is within the mother's rmin: of a sphere's centre (the child's
  farthest reach from the centre), or of a tube's axis with the child's z extent within the tube's half_z. A child in
  a hollow sphere's shell is then cut by its own volume and said; one across the inner surface, outside the mother or
  past a tube's end is refused as crossing, by name, like every other crossing. A body with no exact rule (turned, a
  part, a mesh) is not taken as in the bore; `_child_space` says it cannot tell.
- **E2 - mended: a hollow child or sibling is its shell.** `_reach` reads a tube's ring and a sphere's shell
  (`_ring`: the nearest point of a ring from a point inside its hole is rmin - off away), so a hollow child is judged
  by its material, not its envelope. `_overlap` reads a hollow sibling the same way: each solid is connected, so it
  meets a shell (about a sphere's centre) or a ring (about a tube's axis, z intervals overlapping) exactly where its
  nearest point is within the outer radius and its farthest beyond the inner one. `_distance_to` is gone into it.
  Every pair is exact, so nothing new reads "cannot tell"; the table above `_child_space` gains the hollow rows.
- **Tests:** `AHollowIsReadByItsOwnShape` in `tests/test_saved_substance.py`. 13 child cases, your six E1 cases first
  in your order (inside 4.18879; inside 8; refused; refused; bore 0; refused), then a bore off the axis, a tube in
  a tube's bore and one across its end, hollow children in walls, shells and a sphere. Also your first case by
  `_child_space` itself, and 8 sibling cases (a sphere, a tube and a box in and through a tube's hollow; a box in
  and a sphere through a sphere's shell). 45 OK; placement 36 OK.
- **Your repros:** review 4 prints the truth in every line (E1 in the acceptance order; E2 inside 439.823 cm3, the
  sphere in the tube's hollow not an overlap); review 3 unchanged.
- **Shipped:** 0 of 51 shipped and example studies refused (as on 748bffc). The hard line on the tree:
  `stage7b_measurements/cut_r2/hl`.
