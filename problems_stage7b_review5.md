# Stage 7b, a4feaad - review: the cut's round 3 (Gate's extension, E1 and E2 only)

- **Commit reviewed:** a4feaad, parent 748bffc.
- **Reviewer:** 7 October 2026, 00:06 onward.
- **Export:** a clean `git archive` export, in `C:/dev/reviewer_stage7b/ex_a4feaad`.
- **Probes:** no new repro file; `tests/repro_stage7b_review4.py` on this commit is `keep/r3_repro_review4_a4feaad.txt`. The working probes are `keep/r3_*` in `C:/dev/reviewer_stage7b`.

**Verdict: holds.** E1 and E2 are resolved as accepted. Nothing new is found.

## E1 and E2 on a4feaad

**Landed as left.** `problems_stage7b_review4.md` is my text followed by the resolution; `tests/repro_stage7b_review4.py` is byte-identical.

**E1.** Every line of the repro prints its truth:

- sphere r1 at z=7 in a hollow sphere (5..10): inside, cut 4.18879 cm3, one note;
- box at z=8: inside, cut 8 cm3;
- across the inner surface (z=5): refused;
- outside the mother (z=20): refused;
- at the centre: bore 0;
- a tube child past a hollow tube's end: refused.

**E2.**

- The hollow tube (3..4) coaxial in the hollow tube (2..10) is inside, cut 439.823 cm3.
- The sphere in a sibling tube's hollow: `_overlap` False, no refusal.

## Beyond the acceptance

**Point-sampling fuzz** (`keep/r2_containment_fuzz.py`, 8000 random pairs of each kind, hollows included; `keep/r3_containment_fuzz_a4feaad.txt`):

- 0 wrong cuts, 0 wrong bores, 0 missed overlaps.
- The fuzz flags 14 "likely false refusals" and 29 "likely false overlaps". I checked the printed ones that involve a hollow exactly, and each is a sliver the sampler missed, so the code is right. Examples:
  - a sphere child reaching 8.224 against a mother of 8.221;
  - a box's corner at 6.788 from the axis against 6.779;
  - a hollow tube's rim at 9.713 against 9.693;
  - a hollow sphere child at 8.697 against a box's 8.67;
  - a hollow sibling's shell at 5.729 within 5.753;
  - two shells at 2.444 within 2.45.
- Two flags are "box + box", whose rule is pure interval arithmetic: the sampler's own blind spot.

**A ring and its length together** (`keep/r3_ring_z.txt`). A sphere r1 beside a ring tube (4..6, half_z 2), at seven places. Among them is (x 3.5, z 2.9), where the sphere's whole radial range and z range each meet the ring's, but never together. All seven agree with the exact answer computed within the tube's length.

**Groups on the export:** saved_substance 45 OK, placement 36 OK.

## Limits

**Run on the export:**

- the repro;
- the fuzz;
- the ring probe;
- two groups.

Run light, beside Frontend's M3 chain in its clone. No timings were taken.

**Not run by me:**

- run_all;
- the tier;
- the sweep;
- the snapshot (27/28 as Coder recorded, 28's scatter).

**Not probed:** a turned body (still "cannot tell"); a moving child, whose cut is set once at `sync_regions`.
