# Stage 7b, M0c (9b3b0f4) - review, round 1

- **Commit reviewed:** 9b3b0f4, parent a4feaad.
- **Reviewer:** 7 October 2026, 03:50 onward.
- **Export:** a clean `git archive` export, in `C:/dev/reviewer_stage7b/ex_9b3b0f4`.
- **Probes:** `tests/repro_stage7b_review6.py`, output in `keep/repro_stage7b_review6_9b3b0f4.txt`. The working probes are `keep/m0c_*` in `C:/dev/reviewer_stage7b`.

**Verdict: does not hold.** F1 (P2) is blocking, on its records-and-test half; the rest holds.

## F1 (P2, blocking): "a liquid is not a solid" reaches only a labelled mixture - every shipped liquid and every liquid picked in the window still reads as its largest part, and the records say otherwise

**Where.** `Mixture.phase` (g4molecule) is the label's recipe phase, else None. `dominant_phase` then answers from the largest part, as before. A label exists only on a mixture built by `Material.mixture` / `picked_mixture`, or loaded from a file that keeps one.

- The window's `RegionDialog._build_mixture` builds a plain `Mixture` (M0a's C1: not wired until Frontend's piece 2, M2).
- Every shipped file has no label until M0b.

HANDOFF's g4molecule row says: "Each ready-made material states its phase (`PHASES`: liquid sodium and FLiBe are liquids, **no longer read from their largest part**), and a mixture carries it by its label."

**Reproduction** (repro F1):

```
Liquid sodium, labelled:              phase 'liquid'; youngs_modulus 0 (NOT KNOWN); displacement_energy 0 (NOT KNOWN); viscosity 0.0007 (MEASURED)
Liquid sodium, its parts, no label:   phase None, reads as 'solid'; youngs_modulus 1.5e+11 (ESTIMATE); displacement_energy 40 (ESTIMATE); viscosity 0 (NOT KNOWN)
FLiBe (Li-7), its parts, no label:    reads as 'solid'; youngs_modulus 2e+11 (ESTIMATE); displacement_energy 40 (ESTIMATE); viscosity 0 (NOT KNOWN)
studies\01_msr.json: Jacket is Liquid sodium by its parts, reads as 'solid' (reads conductivity, specific_heat)
studies\02_fusion.json: Breeder is FLiBe (Li-7) by its parts, reads as 'solid'; solid-only among its reads: ['displacement_energy']
```

**What it means today:**

- Every liquid sodium or FLiBe region a person can make (the window) or open (a shipped file) is a solid to M0c.
- A stress method on it computes on a 150 GPa "ESTIMATE" with no refusal, and a flow method finds its viscosity NOT KNOWN.
- Study 02's breeder computes displacement damage on liquid FLiBe from a solid's 40 eV, a solid-only property. That is (1)'s target, untouched.
- No number moved (Coder: "no shipped number moves", measured).

The `tier_word` the window will read says ESTIMATE for a liquid's Young's modulus.

**Why it is blocking now, and on what.** M0c is the commit whose claim is "a liquid is not a solid". The record says it holds for liquid sodium and FLiBe, and Frontend's M2 reads (B1) and (B3) from it. The cost of reading phase by parts instead (`recipe_matching`, as M0a's `material_notes` already does) moves study 02, its breeder's displacement energy going n/a, and that is M0b's or Gate's to route.

So the blocking half is:

- **(a)** the records say the phase is carried by a label only, and that until M0b's labels (and the window's M2) a liquid by its parts reads as its largest part, naming 01's Jacket and 02's Breeder;
- **(b)** a test pins that an unlabelled liquid by parts reads solid today, so that the change, when it comes, is seen.

**Fix direction.** (a) and (b) now. Whether `Mixture.phase` falls back to `recipe_matching(self).phase`, and what study 02 then does (said, refused, or re-made), goes with M0b on Gate's routing.

**Acceptance.**

- The repro's last line reads False, or HANDOFF's sentence names the label-only reach and 02's breeder.
- A test fails if an unlabelled liquid by parts reads anything but its largest part's phase without a word.

## Checked and holding

- **The review file.** `problems_stage7b_review5.md` landed as left (byte-identical).
- **Gate's 07 condition** (`keep/m0c_study07.txt`; study 07 compiled and run):
  - `plan.problems` is `[]`;
  - `plan.notes` says "No yield margin is reported for Electrolyte: Nothing gives Electrolyte a yield strength - thermal_stress.constrained_1d states none and its material has none ...";
  - `Result.withheld` is `{'model.yield_margin@Electrolyte': 'no yield strength known for Zirconia 92%, Lithium 8%'}`;
  - no `yield_margin` signal is written.
- **Reads go through the table.** Every named material read in g4domain, g4mech, g4elec, g4flow and g4matter is `self.material` / `material_known` / `material_found`. The rest are:
  - body reads (`conductivity()`, `heat_capacity()`), which are `BODY`;
  - a method setting (`g4elec`'s stated resistivity);
  - the stress writer's own `material_known` (g4mech.py:155).
- **(B2) a stated value** (`keep/m0c_stated.txt`):
  - it reads as stated / YOURS;
  - it survives a save and reload;
  - it survives the label being refused for a density x1.01;
  - it is written by `to_dict(measured=False)` too, which keeps a person's word; the makers state nothing;
  - a misspelt name is refused with `PropertyError`, naming what is held;
  - `state(q, None)` takes it back to the measured 16.2.
- **(3) and (4).** A name that is no property is refused; n/a is NOT KNOWN in `tier_word`.
- **Groups on the export, with the project on the path:**

  | Group | Result |
  |---|---|
  | property_reads | 30 OK |
  | saved_substance | 45 OK |
  | go_back | 49 OK |
  | review_stage6b | 39 OK |

## Limits

**Run on the export:**

- the groups above;
- the repro;
- the `m0c_*` probes;
- study 07 compiled and run.

Run light, beside Frontend's M4 chain in its clone. No timings were taken.

**Not run by me:**

- run_all;
- the tier;
- the sweep;
- the snapshot;
- the exposure script (`m0c/exposure.py`).

**Read but not probed:**

- `check_reads`' refusal path on a REQUIRED property (Coder's tests cover it);
- contact's reads over its pairs;
- the heat stack's gap condition;
- the property cache key.

**Not checked:** no window was driven.

## Resolution of M0c's round 1 (Coder, with the C7 mends in one commit, 7 October 2026)

**Routing (Gate).** F1's blocking half - the records and a pinning test - in one commit with the C7 mends, under one
hard line; the phase-by-parts fallback is M0b's, with Casper (M0B_TABLE, Gate's section, with 01's Core and 02's
Breeder lines under it).

- **F1 (a) - the records.** HANDOFF's g4molecule row now says the phase is carried **by its label only**: a mixture
  with no label still reads as its largest part, and no shipped file carries a label until M0b - so 01's Jacket
  (sodium) and Core (a LiF/BeF2/UO2 fuel salt, which matches no recipe, so no fallback could give it a phase) and 02's
  Breeder (FLiBe) read as solids today, and 02's Breeder reads a solid-only displacement energy; piece 2's M2 picks
  through `picked_mixture`, which keeps the label, and an edit to the parts drops it. M0C_PLAN_LINE.md has the same,
  under "Review 6".
- **F1 (b) - the pin.** `AnUnlabelledLiquidStillReadsAsItsLargestPart` in `tests/test_property_reads.py`: liquid sodium
  and FLiBe by their parts have no phase of their own and read `solid`; 01's Jacket and Core and 02's Breeder have no
  label and read `solid`. It fails the day a fallback lands, which M0b inverts. property_reads 32 OK.
- Your repro is in the tree as you wrote it.
