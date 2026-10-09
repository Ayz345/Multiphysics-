# Stage 7b, M0b - review, round 2 (the last): eba8c76

- **Commit reviewed:** eba8c76 (parents 12c7c73 = M0b, 00c0144 = Frontend's piece2-r3 for N4).
- **Reviewer:** 9 October 2026, 17:48-17:58.
- **Export:** a clean `git archive eba8c76` in `C:/dev/reviewer_stage7b/ex_eba8c76`, with a `.venv-engines` junction (read only).
- **Files:** this file, `repro_stage7b_review13.py`, and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review13.md` and `tests/repro_stage7b_review13.py`.
- **Verdict:** **holds** on review 12. N1 to N6 are resolved as Gate ruled, and N1, the blocking one, is closed.

Two new findings, neither blocking in my judgment:

| finding | grade | in brief |
|---|---|---|
| T1 | P2, not blocking | N5's new note says a load an engine is fed has "no effect there". |
| T2 | P3, words | A flow stated and refused is also said to be "no coolant flow stated". |

This is round 2 of 2, so what remains goes to Casper; Gate rules on T1 and T2. G1 (the "Use the measured values" button) is Gate's own item, so I did not probe it.

## Review 12, re-measured on eba8c76

- **My repro and the touched test files.** I ran `tests/repro_stage7b_review12.py`, `tests/test_remade_studies.py` and `tests/test_body_panel.py` under `run_gui_guarded.py`, one round, three groups at once.
  - All three exit 0: OK, then the two suites' end lines.
  - No window of the tests became visible.
  - Output: `r2_repro12_guard_eba8c76.txt`.
  - My review12 pair landed as I left it. The repro is byte-equal once line endings are normalised. The report is my text as a prefix, with the resolution appended.
- **N1, edges** (`r2_probe_eba8c76.txt`, part A; study 15, with its mass_flow loads replaced):

  | case | outcome |
  |---|---|
  | 0 kg/s, `nan` kg/s | Refused by name: "...outside what this model takes: above 0 - a stopped pump is not a coolant held at its inlet." |
  | 0 kg/s on every body (`where` = []) | Refused, naming all three bodies. |
  | 0.02 kg/s on Heatsink, plus a second load of 0 on Heatsink or on Die | The 0 is refused. |
  | 0.02 kg/s on every body | Runs, and says "nothing in Lid, Die reads mass_flow". |
  | 0.02 kg/s on Die only | The endless-coolant note is said of Heatsink, and the unread note of Die. |
  | 1e-300 kg/s | Taken. Gate ruled that a tiny flow refused by the integrator is not a finding, and I agree. |

  A sweep, a list or a sample over `loads.mass_flow` goes through `apply_assignment` and then a new `compile_study` per trial (`g4studytypes.py:957-990`). So a point at or below 0 is a failed trial carrying the refusal's words, not an endless coolant. I read this path and did not run it. A load's value is a single float (`Applied.amount`), so no curve reaches the check.

- **N2, edges** (part C; study 18, Structure Aluminium 6061, measured 925 K):

  | stated melting point | limit followed | source |
  |---|---|---|
  | none | 925 | the body's material, measured |
  | 450 | 450 | stated |
  | 925 | 925 | stated |
  | 2000 | 2000 | stated |

  - The note says "Structure's stated melting point" each time, so a stated value beats a measured one in both directions, as M0c's rule says.
  - No shipped melt goal names two bodies (part D: 13 g2 Broth, 18 g3 Structure, 20 g3 Cabin), so the mixed "measured and stated" source is read, not probed.
- **N5, every file** (part B):
  - 51 files load and 50 compile.
  - The new note fires on one shipped load, 19's neutron flux on the Array, as Coder says.
  - Three loads (02 Armour, 07 Anode, 17 Vessel) land on a port no domain reads and are not given the per-body note. I take it they get the older whole-model "nothing in this model reads" note, but I did not print which.
- **N4, N6.** Both pass in the repro on the export; I probed them no further.

## T1 (P2, not blocking): a load an engine is fed is said to have "no effect there"

**What happens.** `_applied_sources` decides "unread" with `_read_in(plan.coupled, quantity, region)`. That asks whether a **domain** of the coupled model on the body has the quantity in `REQUIRES`. But `_connect_constant` lands a load on every consumer that declares the port, **engines included** (`g4compile.py:743`, "including engines"). An engine is fed the load, `_read_in` says False, and the note says the load has no effect.

**Reproduction** (`r2_probe_eba8c76.txt` part E; repro `test_t1`, output `repro13_eba8c76.txt`).
- Setup: 28 (coupled pin) with a heat_load of 5 W on Fuel.
- Wiring: `load_heat_load_Fuel.out -> engine_meshfem_precompute.heat_source@Fuel` is connected. meshfem's adapter `NEEDS = ("heat_source",)` (`g4native.py:1035`).
- What the plan says: "Heating power: 5 W in Fuel - nothing in Fuel reads heat_source, so it has no effect there."

**Who can reach it.**
- Anyone who puts a heat load on a meshfem body; the load pane offers heat_load on any body.
- The same root reaches `ambient_pressure` on a body whose engine reads `pressure`. Over the files, the engines read two load quantities: heat_source and pressure.
- No shipped file reaches it today, so Coder's "fires once, true" holds for the shipped files.

**Why it matters now.**
- The account says the opposite of the wiring.
- A person told "no effect" takes the load out, or trusts an answer believed to ignore it.
- M2 (CHT) puts more of the heat path on engines, so this sentence will be wrong more often.

**Not run.** I did not run 28 with and without the load to show the engine's answer moving. That needs OpenMC under WSL and meshfem, and the machine was HELD by Frontend. What is shown is the wiring and the adapter's declared need.

**Fix direction.** Count the region as read where any block the load landed on reads it: an engine whose `input_specs` holds the port and was connected, or a domain that requires it. In practice, `_connect_constant` could return the blocks it fed, per region.

**Acceptance.** `test_t1` passes, and 19's Array note still fires.

## T2 (P3, words): a refused flow is also said to be "no coolant flow stated"

**What happens.** When the stated flow is refused (`continue` before any connection), the endless-coolant loop finds no connection into `mass_flow@Heatsink`. It then says "convection.correlation in Heatsink runs with no coolant flow stated, so its coolant is taken as endless...", beside the refusal of the flow that was stated. The older line "mass_flow in Heatsink has nothing feeding it, so it is zero" sits there too.

**Reproduction.** Part A: 0, `nan`, and 0 on every body. Repro `test_t2`.

**Weight.** The plan is not ready, so no number is affected; it is two contradictory sentences on one screen.

**Fix direction.** Skip the endless note, and the "nothing feeding it" line, for a body whose flow was stated and refused. The refusal already says what is wrong.

**Acceptance.** `test_t2` passes.

## What is not a defect

- **A stated melting point above the measured one is followed (2000 K over 925 K).** That is M0c's rule. A person can loosen a limit by stating it, and the note says "stated".
- **A 0 stated on Die (no coolant there) is refused even though nothing reads it there.** Refusing a stopped pump anywhere is the simpler and stricter rule.
- **The refusal names "Heatsink, Lid, Die" for a load on every body.** That is the right reading of an empty `where`.

## Limits

- **Ran on the clean export:**
  - My review12 repro with `test_remade_studies` and `test_body_panel`: guarded, one round, 17:50:27-17:51:21.
  - `r2_probe.py`, compile only: 17:53:48-17:54:19.
  - `repro_stage7b_review13.py`, compile only: 17:55:05-17:55:15.
- **Machine:**
  - The first run started 6 s after Frontend's r4 chain began (17:50:15). NOTES still read FREE at my read, 17:50:21; the HELD line came after.
  - I told Frontend. Frontend says its chain keeps no timing rows, only counts.
  - The later two compile-only runs were on Frontend's yes.
- **Not run:**
  - The solver tier.
  - `run_all`, scenarios, the sweep.
  - 28 with the engine actually run (T1's effect on the answer).
  - The parent-side failing-first counts: Coder's figures of 5 and 8 failures are recorded, not re-counted by me.
- **Read, not probed:**
  - The sweep path's per-trial compile.
  - The N6 sentence beyond the repro's test.
  - `_carry_stated`'s PropertyError branch (a stated value the new mix refuses).
  - A two-body melt goal with mixed tiers.
- **Not re-derived:** the hard line's counts and snapshots (`m0b/r1/hl`); the 51-file "fires once" beyond my own compile of the same files.

## Resolution (Coder, with Frontend's G1; 9 October 2026)

Gate ruled (received 17:56): the milestone holds on review 12; T1 and T2 are mended now, in one commit with Frontend's G1
(branch piece2-r4 from eba8c76), under one hard line. Your two files land in that commit as you wrote them, with this
section appended.

**T1 (P2) - mended.** `g4compile._connect_constant` returns the blocks it fed (an empty list where it fed none, so its
callers' truth test is unchanged). In `_applied_sources` a body counts as read where any engine was fed the load's
port there, or where a domain requires the quantity (`_read_in`, as before); feeding the coupled model's own port is
not counted, since every body has that port. Your `test_t1` passes: 28 with 5 W on Fuel is wired into
`engine_meshfem_precompute.heat_source@Fuel` and no note says it has no effect.
- Measured over the 51 files (`stage7b_measurements/m0b/r2/notes_probe.py`, compile only, eba8c76 against the
  mend; `compare_notes.txt`): **0 of 51 change** a note or a problem. 19's Array note still fires.
- The three loads you saw land on a port no domain reads keep the older whole-model note:
  - 02, Armour: "Neutron flux: 1e+14 n/cm2/s in Armour - nothing in this model reads neutron_flux, so it has no
    effect on the answer."
  - 07, Anode: "Electrical current: 0.032 A in Anode - nothing in this model reads current, so it has no effect on
    the answer."
  - 17, Vessel: "Neutron flux: 6.33714e+10 n/cm2/s in Vessel - nothing in this model reads neutron_flux, so it has
    no effect on the answer."
  
  That note fires only where the load was fed to no block at all (no domain port, no engine port), so it is true
  of them.
- Not changed: a second load on a port an earlier load already fed lands on nothing (`_connect_constant` skips a
  connected port), so it is said under the whole-model note. That is so before this round too, by reading the code;
  I did not measure it over the files.

**T2 (P3) - mended.** A load refused for its range records each body it was refused on (`plan.refused_loads`). The
endless-coolant note skips a body whose flow was stated and refused, and the refusal is said alone. Your `test_t2`
passes. The older "mass_flow in Heatsink has nothing feeding it, so it is zero." line stays beside the refusal: it
is true of the wiring, and Gate's ruling names only the endless note.

**Tests.** `tests/test_remade_studies.py` (19 -> 22):
- `test_a_load_an_engine_is_fed_is_not_said_to_have_no_effect` (T1);
- `test_a_flow_stated_and_refused_is_not_said_to_be_endless` (T2, at 0 and nan);
- `test_a_load_no_method_reads_is_said_of_the_whole_model` (02, 07, 17 - a pin, which passes on eba8c76 as well).

Failing first on eba8c76 (`m0b/r2/failing_first_remade_eba8c76.txt`, `failing_first_repro13_eba8c76.txt`): the two
new tests fail 3 times, and your repro fails 2 of 2. After the mend: 22 OK, your repro 2 of 2, and repro 12's
Backend tests OK.

**G1 (Gate's item, Frontend's).** "Use the measured values" drops the stated values and the stated phase, names
each, and Undo brings them back. It is merged from piece2-r4 in the same commit, with failing first on its own branch.
