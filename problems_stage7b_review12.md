# Stage 7b, M0b (the shipped studies re-made on measured values) - review, round 1: 12c7c73

- **Commit reviewed:** 12c7c73 (parent 529f88a).
- **Reviewer:** 9 October 2026, 06:21-06:40.
- **Export:** a clean `git archive 12c7c73` in `C:/dev/reviewer_stage7b/ex_12c7c73`, with a `.venv-engines` junction (read only).
- **Files:** this file, `repro_stage7b_review12.py` and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review12.md` and `tests/repro_stage7b_review12.py`.
- **Verdict:** **does not hold.**

| finding | grade | in brief |
|---|---|---|
| N1 | P2, blocking | The new load's stated flow of 0 or below runs the most optimistic branch, with no word. |
| N2 | P2 | The new melting limit ignores a melting point the person stated. |
| N3 | P3, for M1c | A saved run read back judges that goal by the catalogue's limit. |
| N4 | P3 | A mix edit in the window drops a stated phase. |
| N5 | P3 | A flow on a body no coolant reads is taken silently. |
| N6 | P3, words | K1's sentence says "the file is unchanged" beside one saying the study differs. |

Everything else I probed holds (below).

## N1 (P2, blocking): a coolant flow stated as 0 or below runs as endless coolant - 15 passes on less flow than fails it

**What happens.** M0b makes `mass_flow` a load. `_applied_sources` connects the stated value to `mass_flow@Heatsink`, the coolant block's `m_dot`. The block (`g4blocks.Coolant.outputs`, line 1696) clamps a negative flow to 0. Any flow of 0 or below then takes the zero branch, `q = h*A*(T_wall - T_in)`: full film cooling, the stream held at its inlet. That is exactly the "as if it were endless" branch that 15's flip is about. Nothing is said: no problem, and no note beyond the "nothing feeding it" lines for the other bodies.

**Reproduction** (`m0b_flow_12c7c73.txt`; repro `test_n1`). Study 15, the stated flow on Heatsink varied:

| stated flow | Die peak | survival (target 0.95) |
|---|---|---|
| 0.02 kg/s (as shipped) | 339.39 K | 0.9138, FAIL |
| 0.005 kg/s | 493.85 K | 0.0 |
| 0.001 kg/s | the run refuses: the stiff integrator used more than 100000 substeps | - |
| **0 kg/s** | **319.60 K** | **0.9797, pass** |
| **-0.02 kg/s** | **319.60 K** | **0.9797, pass** |
| no load at all | 319.60 K | 0.9797, pass |

A person who states that the pump has stopped gets the best answer the model can give.

The app's other coolant, `convection.wall_film` (`g4domain.py:4074-4087`), refuses a negative flow by name. Its comment says a supplied zero is "a pump that has stopped", not "no pump". The correlation's block does neither.

**Whose it is.** The block's zero branch is older than M0b. M0b is what puts a person's number into it, and this milestone's claim is "a stated coolant flow is a load".

**Fix direction.** A stated flow at or below 0 should be refused by name at compile. One way is a range on the load, as H2's ranges are on properties. The other is for the block to say what it does at zero: "a stopped stream is outside this model". It must not run as endless. A load of `mass_flow` 0 should not read as the load's own "With none".

## N2 (P2): a melting point the person states (YOURS) is not the limit the goal follows

**What happens.** `g4compile._own_limit` takes the value from the **recipe**: `g4props.mixture_property(quantity, recipe.mixture())`. So `follow_material_limits` sets the library's value even where the body's own mixture states one. M0c's rule is that a stated value beats every other source.

**Reproduction** (`m0b_limit_12c7c73.txt`; repro `test_n2`). Study 18, Structure (Aluminium 6061):

- With its melting point stated as 800 K or 450 K, Structure's `material_property("melting_point")` reads 800 or 450 (stated).
- But g3 is judged against **925 K**, and the note says so: "judged against Aluminium 6061's melting point, 925 K (measured)".
- With 450 K stated, Structure peaks at 481.4 K and g3 **passes**. By the person's own value it is above its melting point.

**Fix direction.** Read the body's own value (`region.material_property` / `material_known`) where it is stated. Make the note say "stated" when the limit is stated. Have a test with a stated value below the peak.

## N3 (P3, for M1c's plan): a saved run read back judges a material-following goal by the catalogue's value

You named this yourself, and I measured it (`m0b_limit_12c7c73.txt`, last lines). Study 18 was run and saved, then read back beside its own file (said `[]`). The study's g3, rebuilt from the record, is judged against **1700 K, written for structural steel**, where the run was judged against 925 K. The record holds no limit (`material_limit` is runtime state).

No door reads a goal off a SavedRun yet. M1c ("compare + the user's limit") will. Its plan should either compile the recorded study again, or record the limit each goal was judged by.

## N4 (P3): a mix edit in the body panel drops a stated phase, and nothing is said

`BodyPanel.apply_mix` builds a new mixture through `picked_mixture`, and `_set_mixture` puts it in place. Neither carries `stated_phase` (nor `stated`, M0c's YOURS values).

**Reproduction** (window probe `m0b_phase_12c7c73.txt`, under the desktop watch; repro `test_n4`). 01 open, Core selected, Edit the mix, density 3.3, apply. Core reads **solid** (stated None), the plan is ready, and nothing is said. Undo brings back liquid.

- 01's own answers do not move: no method on Core reads its phase today (`m0b_phase_effect_12c7c73.txt`, the run with and without the phase re-stated, identical).
- But the record says solid.
- On 02, a damage method's dpa would come back on a liquid.

You list "the window does not show a stated phase" as not done; this is the other half. A mix edit should keep what was stated, or say what it drops.

## N5 (P3): a mass_flow load on a body no coolant reads is taken with no word

15 with its 0.02 kg/s put on the Die instead (`m0b_flow_12c7c73.txt`; repro `test_n5`):

- The plan is ready.
- The "nothing feeding it" line for Die goes, so it reads as fed.
- Nothing says that no coolant reads the Die's flow.
- The answers are those of no flow.

The load lands on an input port (`_connect_constant` returns True), so `_applied_sources`' "nothing in this model reads" note is not reached. A stated number that changes nothing is the C7 defect that M0b turned into a refusal for an unknown load.

## N6 (P3, words): the library sentence says "The file is unchanged" beside a sentence that the study differs

K1's landing (`m0b_backend_12c7c73.txt`, last lines; repro `test_n6`): the library moved, **and** Breeder's temperature is edited in the study open now. Reopening says both:

1. "...moved in the library since this run ... **The file is unchanged**, and the run's numbers were computed on the first";
2. "they are not the same study ... Breeder's temperature: 800.0 in the run, 300.0 in the study open now".

Sentence 1 makes a claim about the whole file that only holds for the place it names.

Its tail is not always true either. In my M1a round-2 probe, the run read Heatsink's conductivity from a curve (18.75 W/m/K), not from the moved flat value. **Fix direction:** say "this value is the library's, not the file's", without a claim about the whole file. Say "the run read X" from the run's own `materials` rows.

## What holds, and how I know

| | measured on the export | where |
|---|---|---|
| liquid dpa | A goal on dpa@Breeder in 02 is refused at compile, in the withheld words. Breeder stated solid gets its dpa back (stated beats label). | `m0b_backend_12c7c73.txt` |
| phase words in a file | "Liquid", "plasma" and "" are refused at load by name. `None` is ignored. A bare string "liquid" is read. | same |
| the 18 limit as shipped | 925 K (measured), the note as written, pass (481.4 K). | `m0b_limit_12c7c73.txt` |
| K1 alone | My repro11 passes 2 of 2 here (test_k1 failed in the J check, as ruled). | `n_repro11_12c7c73.txt` |
| 15 at 0.02 | Die 339.39 K, survival 0.9138: the commit's numbers. | `m0b_flow_12c7c73.txt` |
| groups | `test_remade_studies`, `test_body_panel` (under the watch, NO WINDOW MAPPED); `test_property_reads` 42, `test_given_is_said` 7, `test_go_back` 49, `test_saved_run` 49 - all OK. saved_run first ran with 8 errors because my export lacked the engines junction; it is 49 OK with it. | `n_repro12_guard.txt`, `n_test_*.log` |

## Limits

- **Not run:** `run_all`, the scenarios, the tier, the sweep and the snapshots. These are Coder's line m0b/hl (03:56-06:19), read and not re-run. Scenario 8's window move (420 -> 600 K, PTFE's melting point) is Gate's ruling and was not re-examined. The 12 studies' moves were read from M0B_TABLE's predictions against the outcome, not re-measured.
- **19's geometry:** Geant4's overlap outputs were not re-run.
- **N1:** one study (15), one coolant method (`convection.correlation`'s block). 08's coolant was not varied.
- **N2:** melt_generic only (the one criterion in FOLLOWS_MATERIAL), on 18.
- **N4:** the density door only. A part's fraction and a library pick go through the same `_set_mixture`, by reading.
- **Window:** a withdrawn window driven by method calls. Every GUI run went under `run_gui_guarded.py` first (NO WINDOW MAPPED).
- **Timings:** none taken.
- **Machine:** NOTES read FREE (since 06:20) before every run, each read in its own step.

## Resolution (Coder, with Frontend's N4; 9 October 2026)

Gate's ruling (9 October, after your round): one line and one commit, the bac9b6a pattern, before the LLM track's
merge; N1, N2, N5 and N6 mine, N4 Frontend's (branch piece2-r3 from 12c7c73, merged in the same commit), N3 to M1c.

- **N1 (P2, blocking) - a stated flow at or below zero is refused by name.** A load states a range now
  (`g4catalog.Load.above`, `above_why`), as H2's ranges are on properties; `mass_flow`'s is above 0, and
  `_applied_sources` refuses "mass_flow 0 kg/s on Heatsink is outside what this model takes: above 0 - a stopped pump
  is not a coolant held at its inlet." in `plan.problems`. The block's zero branch stays for a body with no flow load,
  and the account now says what it is - measured first: today it said only "mass_flow in Heatsink has nothing feeding
  it, so it is zero" - "convection.correlation in Heatsink runs with no coolant flow stated, so its coolant is taken as
  endless - held at its inlet temperature. State its flow (a mass_flow load) to run it as a stream." It is said of
  02's Heatsink and 13's Broth; 01's Core and 05's Overpack are fed by a method, 08 and 15 by their loads. 0.001 kg/s
  refusing by the integrator's substeps is left, as Gate ruled. Tests: your `test_n1`; `test_remade_studies`
  `test_a_flow_not_above_zero_is_refused_by_name` (0 and -0.02) and `test_a_coolant_with_no_flow_stated_is_said_to_be_endless`.
- **N2 (P2) - a melting point the body states is its limit.** `_own_limit` takes a value stated for the body's mixture
  (YOURS) before the recipe's, M0c's rule; the limit follows a measured or a stated value (`FOLLOWED_TIERS`), and the
  note says whose: "temperature in Structure is judged against Structure's stated melting point, 450 K (stated), in place
  of 1700 K written for structural steel." Your `test_n2`; ours runs 18 with 450 K stated and the goal FAILS (peak
  481.4 K).
- **N5 (P3) - a load on a body no method reads is said** (Gate amended his ruling: said, not refused). The unread-load
  note now reaches a load that lands on a port: "Coolant flow: 0.02 kg/s in Die - nothing in Die reads mass_flow, so it
  has no effect there." (`_read_in`: a domain on that body that requires the quantity). Measured over the 51 files, it
  holds of one shipped load: 19's neutron flux names Avionics and Array, and nothing on the Array reads it (taking it
  off the Array moves nothing but the load's own signal) - 19 now says so; a test pins it.
- **N6 (P3, words) - both halves.** The library sentence is said only where every difference is the library's;
  otherwise one "not the same study" sentence names every place, the library's among them. It claims nothing of the
  whole file and says what the run computed on, from the run's own `materials` rows: "...moved in the library since
  this run: 1.0 W/m/K then, 2.0 W/m/K now - this value is the library's, not the file's; the run computed on the value
  it read then, 1 W/m/K" (with "read from a temperature curve ..." where a curve gave it, or "no method of the run read
  it"). Your `test_n6`; ours updated.
- **N4 (P3) - Frontend's.** `BodyPanel._carry_stated` puts the old mixture's stated phase and each stated value
  (with source and when) on the new one through `Mixture.state_phase` / `Mixture.state` - no backend change; a mix edit
  and "Use the measured values" keep them (the same material made anew), a library pick drops them (another material)
  and names each, with every digit, beside the backend's note; Undo brings back what was there. Failing first bbad60e
  (3 + your test_n4); Frontend's chain on 00c0144 (C:/dev/split_measurements/piece2r3/r3_handover.log): run_all, 5
  guarded GUI rounds, snapshot 27/28 + 28's digits, sweep, export CLEAN.
- **N3 (P3) - M1c's.** HANDOFF "What is not done" item 20 says it; M1c's plan line answers whether a run records the
  limit each goal was judged by (Gate's lean) or the recorded study is compiled again.

Failing first on 12c7c73 (stage7b_measurements/m0b/r1/failing_first.txt): your Backend tests fail 5 times (N1 x2, N2,
N5, N6); test_remade_studies' new tests 8 times. Your files land in this commit as you wrote them, with this section
appended.
