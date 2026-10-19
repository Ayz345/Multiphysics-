# Stage 8, M1 (a free thermal expansion on the app's mesh; OpenMC from the app's bodies; the geometry following) - review, round 1: 2bc1df3

- **Commits reviewed:** d447b09..2bc1df3, eight commits:
  - M1a: 16c470c / ce5146d;
  - M1b: dba28b7 / af48690;
  - M1c: 9e32074 / 3784beb;
  - M1a's mend: 93a92b2 / 2bc1df3.

  Read against Gate's ruling 3 (GATE_M1_ANSWER_8.md, M1-1 to M1-12). Main is 03d5da4, which also holds M0's mends (review 32); I reviewed on an export of 03d5da4.
- **Reviewer:** 18 October 2026, 05:09-05:15. The MACHINE line read FREE since 05:00. I held it myself twice, with HELD/FREE lines in stage7 NOTES.txt: 05:12 for three OpenMC runs in WSL, and 05:13-05:14 for the groups and the three sealed checks. Everything ran on my own export and in my own work folders. **No timings are claimed.**
- **Export:** a clean `git archive 03d5da4` in `C:/dev/reviewer_stage7b/ex_03d5da4`, with junctions to `.venv-engines` and `.venv-vtk`, and a copy of `tools/solvers/calculix`.
- **Files:** this file, `repro_stage8_review33.py`, and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage8_review33.md` and `tests/repro_stage8_review33.py`.
- **Verdict:** **does not hold.** AI1 (P1, a silent wrong k) is blocking in my judgement. AI2 is P2, of the same cause. Everything M1's three sealed checks state holds as I measured it.

| finding | grade | in brief |
|---|---|---|
| AI1 | P1, blocking | A child in its hollow mother's bore is held by its own cell and by the void. OpenMC's geometry_debug stops on it, and in transport an HEU rod in a can's bore lost 1933 pcm (about 9 sigma) with nothing said. KRUSTY's rod and heat pipes sit in such bores. |
| AI2 | P2 | A box child sticking out of its box mother, which the compile allows (and the Geant4 engine refuses), is built whole: its part outside the mother is held by its cell and by the void. |

## AI1 - P1, blocking: a child in its mother's bore overlaps the void

`g4openmc_app.build_model`:
- cuts each body's direct children out of its region (`region & ~regions[child]`);
- builds the void as the bounding box less the regions of the bodies whose mother is the World (`if mother is None: void = void & ~regions[name]`).

A bored tube's region (and a hollow sphere's) does not hold its bore. So a child placed in the bore, which stage 7b's cut accepts ("a child in a hollow mother's bore takes none"), lies in no region the void is cut by. The void holds it too.

**Measured, cells only** (`s8_m1_r1_csg_probe.py` → `s8_m1_r1_csg_probe.txt`, in WSL with OpenMC 0.16):
- a tube Fuel (rmin 1, rmax 5 cm) with a Rod (rmax 0.8 cm) in its bore, the Rod's mother Fuel: the rod's centre is held by `['Rod', 'void']`;
- the same rod with the World as its mother: `['Rod']` alone;
- a child wholly inside a solid mother (the control): one cell.

**Measured, in transport** (`s8_m1_r1_csg_transport.py` → `s8_m1_r1_csg_transport.txt`; the five-nuclide library, seed 1729, 60 batches with 20 inactive, 4000 particles). An HEU rod (rmax 6 cm) inside a U-238 can (rmin 7, rmax 7.5 cm), both 18.7 g/cm³:

| the rod's mother | k_eff |
|---|---|
| the World (no overlap) | 0.92027 ± 0.00161 |
| the Can, the rod in its bore | 0.90094 ± 0.00147 |

That is 1933 pcm, about 9 combined sigma, with nothing said. OpenMC's own `geometry_debug` on the second model stops: "Overlapping cells detected: 3, 2 on universe 3", the void and the rod. Where a particle's search starts from the void, OpenMC's neighbour lists keep it in the void, so part of the rod is not transported as the rod.

**Why blocking:** M1b's purpose is to carry the app's geometry to OpenMC for M2. KRUSTY's B4C rod sits in the fuel's central bore, and its heat pipes in the fuel's channels: children in a hollow mother's bore. A k the model gets wrong by a body it half-loses, with no word, is the class this project refuses. M1b's check (Godiva, one sphere) cannot see it, and test_openmc_app's nested case is a child in a solid mother.

**What would close it (Coder's choice):**
- the void cut by every body's region, not only the top-level ones, so the bore's child is out of the void;
- or a refusal by name of a child in a bore, until it is cut.

Then a failing-first test on point containment, or OpenMC's `geometry_debug` on a built model with a bored mother and its child, and the transport comparison above, sealed.

## AI2 - P2: a child sticking out of its mother is built whole

The compile accepts a box sticking out of a box ("cut by its exact part inside and said, and a Geant4 engine refuses it", stage 7b). The builder gives the child its whole region, so the part outside the mother is in the child's cell and the void (`s8_m1_r1_csg_probe.txt` case B: a point there in `['Sticks', 'void']`).

**What would close it:** the builder refuses it by name, as the Geant4 engine does, or clips the child to its mother. Either way, failing first.

**Reach:** the stage 7b cut said this case for the lumped model only; for transport it is an overlap.

## What holds

**M1a, free expansion (M1-2, M1-3).** `check_free_expansion` under `.venv-engines` (`s8_m1_check_free_expansion.txt`): PASS, Coder's numbers:
- the vector's length is the magnitude at 8 nodes (difference 0.0);
- one node held in all three directions;
- the closed form at 1222 nodes, worst 8.34e-11 m, which is 8.3e-7 of the largest (tolerance 1e-6);
- the small-strain number 2.541e-2 (bound 0.1);
- a body without its expansion refused by name.

I read `Body.rigid_holds`: A held in x y z, B (A's x and y) in x y, C (A's y) in y. That holds the six rigid motions and nothing else, so a uniform dilatation about A meets each hold exactly. The deck writes `ZERO` and the initial temperature from one reference, at 12 digits.

**M1b, Godiva from the app's sphere (M1-4).** `check_openmc_app` (`s8_m1_check_openmc_app.txt`): PASS.
- k 0.999435 ± 0.000465 from the built model, the hand model's to every digit (the same CSG and seed).
- σ under its bound (0.001).
- OpenMC's own cell volume 2795.8 ± 2.7 cm³ against the app's 2797.22 cm³.
- Both models kept side by side.
- A nuclide the library lacks refused by name (C2(d)).

**M1c, the follow (M1-5, M1-6, M1-7).** `check_follow` (`s8_m1_check_follow.txt`): PASS.
- The followed radius is the closed form to 2.9e-8 cm (tolerance 1e-6 relative).
- Mass kept exactly (0.000e+00).
- The density is ρ0/(1 + α dT)³ to 9.8e-9.
- k followed against hand-built: Δk 0.000000.
- The negative control is 26.9 σ apart.

The rule for every dimension is written in g4follow's docstring. The radial change is fitted together with the translation by least squares. The centre is not followed, said with why; a mesh or CAD part is refused.

**Groups** (app Python): `test_displacement_vector` 15 OK, `test_openmc_app` 11 OK, `test_follow` 11 OK.

## On my list, carried

From Gate's ruling 4:
- `check_openmc_transport.macroscopic_total` reads nuclide files beside the xml;
- `check_openmc_depletion.py:135`'s k fall of about one σ.

From review 32: `SystemSpec.from_dict`'s `solver.update` shape.

For M2's build line (Gate's word, 05:06):
- the small-strain number with the rigid motion removed;
- the record of a material given as elements;
- the face mean's approximation on a non-uniform field.

## Repro

`repro_stage8_review33.py`: 2 tests, both FAIL on 03d5da4 (`repro33_03d5da4.txt`). From Windows it runs itself in WSL (Ubuntu-24.04, `/opt/conda/envs/omc/bin/python`, as `openmc_wsl.json` names), and asks the built cells which hold a point. Nothing is transported.

## Not run

- `run_all` whole, the reopen sweep, the solver tier (40 rows), the snapshot, the scenarios and the byte-identity. I take these from Coder's line (`stage8_measurements/m1/line/out_1197f62/line.log` and its redo); not re-measured.
- The failing-first files were not re-derived.
