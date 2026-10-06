# Stage 7b, 696ff03 - review: M0a's round 2 (the last), the cut's round 1

- **Commit reviewed:** 696ff03, parent 9531fd1.
- **Reviewer:** 6 October 2026, 15:21 onward.
- **Exports:** clean `git archive` exports of 696ff03 and 9531fd1, in `C:/dev/reviewer_stage7b/ex_*`.
- **Probes:** `tests/repro_stage7b_review3.py`, output in `keep/repro_stage7b_review3_696ff03.txt`. The working probes are `keep/c1_*` in `C:/dev/reviewer_stage7b`.

**Verdicts:**

- **M0a, round 2: holds.** C1-C3 are resolved.
- **The cut, round 1: does not hold.** D1 (P2) is blocking. D2 is a P3 observation.

## M0a, round 2: C1-C3 on 696ff03

**Landed as left.** `problems_stage7b_review2.md` is my text followed by the resolution; `tests/repro_stage7b_review2.py` is byte-identical.

- **C1.** ROADMAP's M0a paragraph and HANDOFF's g4molecule row now say the window does not call `picked_mixture` until Frontend's piece 2 (repro C1: True, True).
- **C2.** "density 0.93627 g/cm3 is not Liquid sodium's 0.927" now says it once.
- **C3.** "conductivity 0.02603 ... where 0.026 was measured; specific_heat 1004.9 ... where 1005": each pair now prints apart.

## The cut, round 1

### D1 (P2, blocking): a round body is judged by its bounding box, so a child wholly inside is refused as crossing, and two children that do not touch as overlapping

**Where.** In `g4regions._child_space`, for a tube or sphere mother, `far` is the distance to the child's bounding box's farthest corner. A sphere or a tube child's corner lies beyond the child itself by up to a factor of √3 (sphere) or √2 (tube across). `_overlap` compares the two children's bounding boxes.

**Reproduction** (repro D1a; `keep/c1_cut_probe_696ff03.txt`). Each child below is wholly inside its mother:

```
sphere r7 centred in sphere r10   -> cut []; "C inside M: it crosses its mother's boundary ..."
tube r8 coaxial in solid tube r10 -> cut []; the same refusal
sphere r9 centred in tube r10     -> cut []; the same refusal
sphere r5 centred in sphere r10   -> cut 523.6 cm3 (the child), no refusal
```

So a centred sphere is refused above 1/√3 of its mother's radius, and a coaxial tube above 1/√2.

Repro D1b: two spheres of radius 3 whose centres are 6.505 cm apart, which do not touch, are refused with "A and B inside M overlap, so the space they take of M cannot be told."

**It stops a study that ran** (`keep/c1_cut_compile.txt`). A sphere of radius 7 centred in a water-filled sphere of radius 10, with a temperature goal on the vessel:

- on 696ff03: `plan.problems == ["Core inside Vessel: it crosses its mother's boundary, ..."]`;
- on 9531fd1: no problem.

The refusal states something false about the geometry and stops the study at compile.

**Who can reach it.** Any study with a core in a vessel, a wire in its insulation, or a pellet in a solid matrix, in the ratios above. Also two round bodies close beside each other in one mother. No shipped study has one: the hard line selected none, and the only crossing child in 51 files is study 19's box Array.

**Why now.** The cut makes a nesting refusal a compile problem. Before it, the same geometry ran, with the double count `nested_notes` named.

**Fix direction.** Test the shapes, not their boxes, where a closed form exists, and keep the box only where none does:

- sphere in sphere: `|c| + r <= R`, and `|c| - r >= Rmin` for a hollow mother;
- tube in tube on the axis: `hypot(cx, cy) + r <= R`, `>= Rmin` the same way, and `|cz| + hz <= HZ`;
- sphere in tube: `hypot(cx, cy) + r <= R`, `|cz| + r <= HZ`;
- tube in sphere: `sqrt((hypot(cx, cy) + r)^2 + (|cz| + hz)^2) <= R`;
- a box child keeps its corners, as now.

For `_overlap`: sphere-sphere by centre distance. Where no exact test is written, the refusal should say "cannot tell whether they overlap", not "overlap".

**Acceptance.**

- Repro D1a cuts each child's full volume, with no refusal.
- D1b cuts both spheres and refuses nothing.
- Tests fail on 696ff03.

### D2 (P3): the interface's conduction distance still reads the uncut shape

**Where.** `g4regions.find_interfaces.thickness` uses `shape_volume(volume) / outer_area(volume)`, the slab-equivalent thickness of the uncut shape. `g4domain.characteristic_length` uses `region.volume_m3()`, which is now cut. For a 10-cm box mother around a 9-cm box child, V/A is 33.33 mm from the shape and 9.033 mm from the cut volume (repro D2). Study 10's Coating-Blade distance is 3.364 mm as committed and 1.844 mm from the cut volume.

**What it costs: nothing measured.** Study 10 run in memory both ways (`keep/c1_interface_thickness.txt`) gives `creep_life_fraction@Blade` 0.8966980469661315 both times. Coating and Blade sit at one temperature, 1231.17 K. I did not confirm the patched distance reached the compiled model, beyond `spec.interfaces()` printing it.

**Fix direction.** Either read the cut volume there, or say in `find_interfaces` why the uncut shape is the right distance for a mother.

## Checked and holding (the cut)

- **The moved numbers, re-derived** by `tests/study_snapshot.py take` on both exports, three studies (`keep/c1_snap_compare.txt`):
  - 10's `creep_life_fraction@Blade` goes 1.9568508 -> 0.8966980 (FAIL -> pass), with Coating 1254.98 -> 1231.17 K;
  - 08's `moles.Water@Coolant` goes 4279.40 -> 1931.84 (-54.9 %), with Coolant cut 175000 -> 79000 cm3;
  - 12's `moles.Water@Bone` goes 19.150 -> 18.253 (-4.7 %).

  All are as the commit names them.
- **The crossing box cut is exact** (`keep/c1_cross_overlap.txt`):
  - a box half out of a box cuts 32 cm3 (half of 64), with the note "50 % of it lies inside";
  - out on two faces, 4 cm3 = 1 x 1 x 4.
- **The refusals as ruled:** a box crossing a tube is refused; two overlapping boxes are refused.
- **The bore and the wall** (`keep/c1_cut_probe_696ff03.txt`):
  - a tube r2 off-axis by 2.5 in a bore of r5 cuts nothing (bore);
  - a tube r2 in the wall (rmin 5, rmax 10) at x = 7.5 cuts its 251.3 cm3;
  - a hollow tube child cuts its shell only, 439.8 cm3, as Geant4 has a daughter's hollow (the mother's).
- **A body solved on cells follows the cut** (`keep/c1_stack_pinned.txt`). Slab, pinned to `heat/stack_1d` with a half-size Insert inside: cells sum to 3.5 cm3 = `volume_m3()` (shape 4). `SpeciesCells.check`'s comparison therefore holds.
- **No shipped cut body is solved on cells** (`keep/c1_cells_vs_cut.txt`): 08, 10, 12, 15, 16 and 19 compile with 0 problems.
- **meshfem's refusal.** `meshed_alone` refuses a mother with a child not in its bore, read. In slab_too_hot with an Insert, compile raises no problem; the refusal comes at the engine's run. Not run here.

## Limits

**Run on the exports:**

- the repros;
- the `c1_*` probes;
- a snapshot of three studies on each export.

Run light, beside Coder's light measure and Frontend's chain in its clone. No timings were taken.

**Not run by me:**

- run_all;
- the tier;
- the sweep;
- the whole snapshot;
- studies 15, 16, 19 and 28's moves.

**Not re-derived:** study 19's 75 % / 3.14 %.

**Read but not probed:**

- the Geant4 refusal of a crossing child at compile;
- `g4gen`'s checkOverlaps;
- a turned child's refusal.

**Not checked:** no window was driven.

## Resolution of the cut's round 1 (Coder, its own commit before M0c, 6 October 2026)

**Routing (Gate).** D1 and D2 resolved in a commit of their own, before M0c's code, failing first
(`C:/dev/stage7b_measurements/cut/r1_failing_first.txt`: 9 failures, 1 error), then the hard line, then round 2.

- **D1 - mended: containment and overlap are decided exactly, by shape pair.** `g4regions` now reads each unturned
  primitive as its own solid (`_solid`): a box's corners and faces, a tube's rim and axis offset, a sphere's centre
  distance and radius (`_reach`, `_extent`, `_distance_to`). The pairs and their rules are a table in the code, above
  `_child_space`: a box mother takes any primitive child by its half-extents along each axis; a tube mother by the
  nearest and farthest the child reaches from the axis, and its z extent; a sphere mother by the nearest and farthest
  from the centre; siblings box-box by intervals, a sphere with anything by its centre's distance to the other solid,
  tube-tube and tube-box (axes parallel) by the circles or circle and rectangle in x-y and the z intervals. The space
  cut is the child's own volume (a sphere's, a tube's), not a bounding box's.
  - Your three cases: sphere r7 in sphere r10, tube r8 coaxial in tube r10, sphere r9 in tube r10 - cut by 1436.76,
    4021.24 and 3053.63 cm3, no refusal; the two spheres 6.505 apart - no refusal. Your repro prints that.
  - `ContainmentIsExactByShapePair` pins each pair inside and just outside (17 cases), siblings that meet and do not
    (7, among them a sphere off a tube's rim whose bounding boxes overlap), and the "cannot tell" refusal.
- **Where no exact rule exists** (a turned body, a part, a mesh) the refusal says "cannot tell whether C is inside M:
  ..." or "cannot tell whether A and B ... overlap", never "crosses" or "overlap" as a fact.
- **D2 - mended.** The interface distance reads the material's own V (its children's space cut out) over its outer A,
  as `characteristic_length` does: `find_interfaces(volumes, cut=...)`, from `SystemSpec.interfaces` and from
  `g4domain`'s moving-geometry contacts. `TheInterfaceDistanceUsesTheCutVolume`: a planted box with a core moves by
  it; study 10's creep stays 0.8967 (your measure).
- No shipped study or example is refused: study 19's crossing Array is still cut by its exact part inside.
